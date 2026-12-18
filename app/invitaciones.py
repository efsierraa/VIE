"""Invitaciones de un solo uso: enlace para definir la clave de una cuenta nueva.

El token crudo solo se devuelve al administrador que acaba de crearlo; en la
base se guarda su SHA-256. La invitación vence a las 72 horas, se reclama una
sola vez y reenviarla invalida la anterior.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import timedelta

from sqlalchemy.orm import Session

from app import integraciones, recordatorios
from app.contactos import ContactoInvalido, celular_para_whatsapp, normalizar_email
from app.models import HORAS_INVITACION, Conjunto, Invitation, User
from app.utils import utcnow

log = logging.getLogger("vie")

ESTADO_ENVIADO = "enviado"
ESTADO_ERROR = "error"
ESTADO_NO_CONFIGURADO = "no_configurado"
ESTADO_SIN_URL = "sin_url"
ESTADO_SIN_CONTACTO = "sin_contacto"


def nueva_invitacion(db: Session, user: User) -> str:
    """Crea o regenera el token; devuelve el crudo y deja el cambio sin commit."""
    if user.active:
        raise ValueError("La cuenta ya está activa: no necesita invitación")
    if user.conjunto_id is None:
        raise ValueError("La cuenta no pertenece a un conjunto")
    token = secrets.token_urlsafe(32)
    ahora = utcnow()
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    inv = db.query(Invitation).filter(Invitation.user_id == user.id).first()
    if inv is None:
        db.add(
            Invitation(
                user_id=user.id,
                token_hash=token_hash,
                created_at=ahora,
                expires_at=ahora + timedelta(hours=HORAS_INVITACION),
            )
        )
    else:
        inv.token_hash = token_hash
        inv.created_at = ahora
        inv.expires_at = ahora + timedelta(hours=HORAS_INVITACION)
        inv.used_at = None
        inv.revoked_at = None
    return token


def url_relativa(token: str) -> str:
    return f"/invitacion/{token}"


def datos_mensaje(user: User, conjunto: Conjunto, url: str) -> tuple[str, str, dict[str, str]]:
    """Asunto, texto libre y variables posicionales de la plantilla de WhatsApp."""
    nombre = (user.nombres or user.username).strip()
    horas = f"{HORAS_INVITACION} horas"
    asunto = f"Define tu clave en VIE — {conjunto.name}"
    lineas = [
        f"Hola {nombre},",
        "",
        f"Tu cuenta {user.username} en {conjunto.name} (código {conjunto.code}) está lista.",
        "Define tu clave con este enlace:",
        url,
        "",
        f"El enlace vence en {horas} y sirve una sola vez.",
        "Si no esperabas este mensaje, ignóralo.",
    ]
    variables = {
        "1": conjunto.name,
        "2": conjunto.code,
        "3": user.username,
        "4": url,
        "5": horas,
    }
    return asunto, "\n".join(lineas), variables


def contacto_manual(user: User) -> dict[str, str]:
    return {
        "email": user.email or "",
        "whatsapp": celular_para_whatsapp(user.celular) or "",
    }


def _resultado(user: User, token: str, reg, conjunto: Conjunto | None) -> dict:
    return {
        "invitacion_url": url_relativa(token),
        "url_publica": (reg.public_url if reg is not None else "") or "",
        "contacto": contacto_manual(user),
        "username": user.username,
        "conjunto": (
            {"nombre": conjunto.name, "codigo": conjunto.code}
            if conjunto is not None
            else None
        ),
        "envio": {
            "estado": ESTADO_NO_CONFIGURADO,
            "canal": None,
            "detalle": "",
            "intentos": [],
        },
    }


def _agregar_intento(resultado: dict, canal: str, estado: str, detalle: str = "") -> None:
    resultado["envio"]["intentos"].append(
        {"canal": canal, "estado": estado, "detalle": detalle}
    )


def _detalle(exc: Exception) -> str:
    return recordatorios.detalle_error(exc)


async def enviar_invitacion(
    db: Session,
    user: User,
    token: str,
    *,
    adaptadores: dict | None = None,
    base_peticion: str | None = None,
) -> dict:
    """Intenta correo primero y WhatsApp como respaldo; nunca ambos si el primero gana.

    No lanza por fallos de red: devuelve el resultado del intento y el enlace
    relativo para que la interfaz ofrezca el envío manual.
    """
    reg = integraciones.obtener(db, crear=True)
    conjunto = user.conjunto or db.get(Conjunto, user.conjunto_id)
    resultado = _resultado(user, token, reg, conjunto)
    envio = resultado["envio"]
    base, _origen = integraciones.resolver_url_publica(reg, base_peticion=base_peticion)
    resultado["url_publica"] = base
    if conjunto is None or not conjunto.active:
        envio["estado"] = ESTADO_ERROR
        envio["detalle"] = "El conjunto no está activo"
        return resultado

    if not base:
        envio["estado"] = ESTADO_SIN_URL
        envio["detalle"] = "No hay URL pública HTTPS: guarda una en Plataforma o abre la app por HTTPS"
        return resultado

    url = base.rstrip("/") + url_relativa(token)
    asunto, texto, variables = datos_mensaje(user, conjunto, url)
    canales = adaptadores if adaptadores is not None else recordatorios.adaptadores_actuales()
    email_adapter = canales.get(recordatorios.CANAL_EMAIL)
    whatsapp_adapter = canales.get(recordatorios.CANAL_WHATSAPP)

    try:
        email = normalizar_email(user.email) if user.email else None
    except ContactoInvalido:
        email = None
    if email and getattr(conjunto, "email_habilitado", True) and getattr(
        email_adapter, "habilitado_global", True
    ):
        if email_adapter is not None:
            if not getattr(email_adapter, "configurado", False):
                _agregar_intento(resultado, recordatorios.CANAL_EMAIL, ESTADO_NO_CONFIGURADO, "SMTP no configurado")
            else:
                try:
                    await email_adapter.enviar(email, asunto, texto)
                except Exception as exc:
                    _agregar_intento(resultado, recordatorios.CANAL_EMAIL, ESTADO_ERROR, _detalle(exc))
                else:
                    _agregar_intento(resultado, recordatorios.CANAL_EMAIL, ESTADO_ENVIADO)
                    envio.update({"estado": ESTADO_ENVIADO, "canal": recordatorios.CANAL_EMAIL, "detalle": ""})
                    log.info("invitacion_enviada canal=%s usuario=%s", recordatorios.CANAL_EMAIL, user.username)
                    return resultado

    try:
        whatsapp = celular_para_whatsapp(user.celular)
    except ContactoInvalido:
        whatsapp = None
    if whatsapp and getattr(conjunto, "whatsapp_habilitado", False) and getattr(
        whatsapp_adapter, "habilitado_global", True
    ):
        if whatsapp_adapter is not None:
            if not getattr(whatsapp_adapter, "configurado", False):
                _agregar_intento(resultado, recordatorios.CANAL_WHATSAPP, ESTADO_NO_CONFIGURADO, "WhatsApp no configurado")
            else:
                try:
                    if hasattr(whatsapp_adapter, "enviar_invitacion"):
                        await whatsapp_adapter.enviar_invitacion(
                            whatsapp, asunto, texto, variables=variables
                        )
                    else:
                        await whatsapp_adapter.enviar(whatsapp, asunto, texto)
                except Exception as exc:
                    _agregar_intento(resultado, recordatorios.CANAL_WHATSAPP, ESTADO_ERROR, _detalle(exc))
                else:
                    _agregar_intento(resultado, recordatorios.CANAL_WHATSAPP, ESTADO_ENVIADO)
                    envio.update({"estado": ESTADO_ENVIADO, "canal": recordatorios.CANAL_WHATSAPP, "detalle": ""})
                    log.info("invitacion_enviada canal=%s usuario=%s", recordatorios.CANAL_WHATSAPP, user.username)
                    return resultado

    intentos = envio["intentos"]
    if not intentos:
        if not email and not whatsapp:
            envio["estado"] = ESTADO_SIN_CONTACTO
            envio["detalle"] = "La cuenta no tiene correo ni celular válido para WhatsApp"
        elif not email and not getattr(conjunto, "whatsapp_habilitado", False):
            envio["estado"] = ESTADO_NO_CONFIGURADO
            envio["detalle"] = "No hay un canal habilitado para enviar la invitación"
        elif email and not getattr(conjunto, "email_habilitado", True):
            envio["estado"] = ESTADO_NO_CONFIGURADO
            envio["detalle"] = "Los canales de envío están apagados para este conjunto"
        else:
            envio["estado"] = ESTADO_NO_CONFIGURADO
            envio["detalle"] = "No hay un canal configurado para enviar la invitación"
        return resultado

    errores = [i["detalle"] for i in intentos if i["estado"] == ESTADO_ERROR and i["detalle"]]
    sin_config = [i["detalle"] for i in intentos if i["estado"] == ESTADO_NO_CONFIGURADO and i["detalle"]]
    if errores:
        envio["estado"] = ESTADO_ERROR
        envio["detalle"] = " · ".join(dict.fromkeys(errores))
    else:
        envio["estado"] = ESTADO_NO_CONFIGURADO
        envio["detalle"] = " · ".join(dict.fromkeys(sin_config)) or "Ningún canal pudo enviar la invitación"
    log.info(
        "invitacion_no_enviada usuario=%s estado=%s intentos=%s",
        user.username,
        envio["estado"],
        len(intentos),
    )
    return resultado
