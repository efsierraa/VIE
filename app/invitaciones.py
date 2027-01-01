"""Invitaciones de un solo uso: enlace para definir la clave de una cuenta nueva.

El token crudo solo se devuelve al administrador que acaba de crearlo; en la
base se guarda un HMAC-SHA-256 con clave (`hmac:v1:`). Los enlaces activos
anteriores a #263 conservan su SHA-256 legado y se siguen verificando hasta que
se regeneren. La invitación vence a las 72 horas, se reclama una sola vez y
reenviarla invalida la anterior.
"""

from __future__ import annotations

import logging
import secrets
from datetime import timedelta
from types import SimpleNamespace

from sqlalchemy.orm import Session

from app import i18n, integraciones, pii, recordatorios
from app.contactos import ContactoInvalido, celular_para_whatsapp, normalizar_email
from app.models import HORAS_INVITACION, ROLE_ORG_ADMIN, Conjunto, Invitation, Organization, User
from app.paises import perfil_seguro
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
        raise ValueError(i18n.t("error.api.cuenta_ya_activa"))
    es_org_admin = user.role == ROLE_ORG_ADMIN and user.organization_id is not None
    if user.conjunto_id is None and not es_org_admin:
        raise ValueError(i18n.t("error.invitacion.cuenta_no_conjunto"))
    token = secrets.token_urlsafe(32)
    ahora = utcnow()
    token_hash = pii.hmac_token(token)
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


def datos_mensaje(
    user: User, conjunto: Conjunto, url: str
) -> tuple[str, str, dict[str, str]]:
    """Asunto, texto libre y variables posicionales de la plantilla de WhatsApp.

    Usa la preferencia guardada del usuario invitado; si no existe, el idioma
    del contexto de quien envía; si tampoco, español.
    """
    codigo = i18n.idioma_de_destinatario(
        getattr(user, "idioma", None), i18n.idioma_contexto_bruto()
    )
    nombre = (user.nombres or user.username).strip()
    horas = i18n.traducir(codigo, "invitacion.aviso_horas", horas=HORAS_INVITACION)
    asunto = i18n.traducir(codigo, "invitacion.aviso_asunto", conjunto=conjunto.name)
    lineas = [
        i18n.traducir(codigo, "invitacion.aviso_saludo", nombre=nombre),
        "",
        i18n.traducir(
            codigo,
            "invitacion.aviso_cuenta",
            usuario=user.username,
            conjunto=conjunto.name,
            codigo=conjunto.code,
        ),
        i18n.traducir(codigo, "invitacion.aviso_enlace"),
        url,
        "",
        i18n.traducir(codigo, "invitacion.aviso_vencimiento", horas=horas),
        i18n.traducir(codigo, "invitacion.aviso_ignorar"),
    ]
    variables = {
        "1": conjunto.name,
        "2": conjunto.code,
        "3": user.username,
        "4": url,
        "5": horas,
    }
    return asunto, "\n".join(lineas), variables


def contacto_manual(user: User, pais: str | None = None) -> dict[str, str]:
    """Contacto visible de la invitación; el llamador pasa el país del conjunto."""
    try:
        whatsapp = celular_para_whatsapp(user.celular, perfil_seguro(pais)) or ""
    except ContactoInvalido:
        whatsapp = ""
    return {"email": user.email or "", "whatsapp": whatsapp}


def _resultado(user: User, token: str, reg, conjunto: Conjunto | None) -> dict:
    return {
        "invitacion_url": url_relativa(token),
        "url_publica": (reg.public_url if reg is not None else "") or "",
        "contacto": contacto_manual(user, conjunto.pais if conjunto is not None else None),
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
    if user.role == ROLE_ORG_ADMIN and user.organization_id is not None:
        org = user.organization or db.get(Organization, user.organization_id)
        if org is None:
            conjunto = None
        else:
            conjunto = SimpleNamespace(
                name=org.name,
                code=org.code or f"org-{org.id}",
                pais=None,
                active=True,
                organization=org,
            )
    else:
        conjunto = user.conjunto or db.get(Conjunto, user.conjunto_id)
    resultado = _resultado(user, token, reg, conjunto)
    envio = resultado["envio"]
    base, _origen = integraciones.resolver_url_publica(reg, base_peticion=base_peticion)
    resultado["url_publica"] = base
    if conjunto is None or not conjunto.active:
        envio["estado"] = ESTADO_ERROR
        envio["detalle"] = i18n.t("error.invitacion.conjunto_inactivo")
        return resultado

    if not base:
        envio["estado"] = ESTADO_SIN_URL
        envio["detalle"] = i18n.t("error.invitacion.sin_url")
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
    if (
        email
        and email_adapter is not None
        and getattr(conjunto, "email_habilitado", True)
        and getattr(email_adapter, "habilitado_global", True)
    ):
        if not getattr(email_adapter, "configurado", False):
            _agregar_intento(
                resultado,
                recordatorios.CANAL_EMAIL,
                ESTADO_NO_CONFIGURADO,
                i18n.t("error.invitacion.smtp_no_configurado"),
            )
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

    pais = conjunto.pais if conjunto is not None else None
    try:
        whatsapp = celular_para_whatsapp(user.celular, perfil_seguro(pais))
    except ContactoInvalido:
        whatsapp = None
    if (
        whatsapp
        and whatsapp_adapter is not None
        and getattr(conjunto, "whatsapp_habilitado", False)
        and getattr(whatsapp_adapter, "habilitado_global", True)
    ):
        configurado = getattr(
            whatsapp_adapter,
            "configurado_invitacion",
            getattr(whatsapp_adapter, "configurado", False),
        )
        if not configurado:
            _agregar_intento(
                resultado,
                recordatorios.CANAL_WHATSAPP,
                ESTADO_NO_CONFIGURADO,
                i18n.t("error.invitacion.whatsapp_no_configurado"),
            )
        else:
            try:
                await whatsapp_adapter.enviar_invitacion(
                    whatsapp, asunto, texto, variables=variables
                )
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
            envio["detalle"] = i18n.t("error.invitacion.sin_contacto")
        else:
            envio["estado"] = ESTADO_NO_CONFIGURADO
            envio["detalle"] = i18n.t("error.invitacion.sin_canal")
        return resultado

    errores = [i["detalle"] for i in intentos if i["estado"] == ESTADO_ERROR and i["detalle"]]
    sin_config = [i["detalle"] for i in intentos if i["estado"] == ESTADO_NO_CONFIGURADO and i["detalle"]]
    if errores:
        envio["estado"] = ESTADO_ERROR
        envio["detalle"] = " · ".join(dict.fromkeys(errores))
    else:
        envio["estado"] = ESTADO_NO_CONFIGURADO
        envio["detalle"] = " · ".join(dict.fromkeys(sin_config)) or i18n.t("error.invitacion.ningun_canal")
    log.info(
        "invitacion_no_enviada usuario=%s estado=%s intentos=%s",
        user.username,
        envio["estado"],
        len(intentos),
    )
    return resultado
