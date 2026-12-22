"""Configuración global de mensajería: URL pública, SMTP y Twilio.

Las credenciales se guardan cifradas en la base con `VIE_CREDENTIALS_KEY`.
El panel del superadministrador es la única fuente después de importar una vez
las variables heredadas `VIE_SMTP_*` y `VIE_WHATSAPP_*`; esas variables no se
leen en cada envío.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import IntegrationSetting
from app.utils import utcnow

log = logging.getLogger("vie")

ID_INTEGRACION = 1
MAX_URL_PUBLICA = 300
MAX_SMTP_HOST = 200
MAX_SMTP_REMITENTE = 320
MAX_SMTP_USUARIO = 200
MAX_SMTP_PASSWORD = 500
MAX_TWILIO_TOKEN = 500
MAX_PLANTILLA_SID = 100
SMTP_PUERTO_DEFECTO = 587
WHATSAPP_MODOS = ("sandbox", "produccion")


class IntegracionInvalida(ValueError):
    """Dato de integración que no se puede guardar."""


def _clave_fernet() -> Fernet | None:
    secreto = (os.environ.get("VIE_CREDENTIALS_KEY") or "").strip()
    if not secreto:
        return None
    material = base64.urlsafe_b64encode(hashlib.sha256(secreto.encode()).digest())
    return Fernet(material)


def cifrar(datos: dict) -> str:
    llave = _clave_fernet()
    if llave is None:
        raise IntegracionInvalida(
            "Falta VIE_CREDENTIALS_KEY: no se pueden guardar credenciales cifradas"
        )
    contenido = json.dumps(datos, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return llave.encrypt(contenido).decode("ascii")


def cifrado_configurado() -> bool:
    """Indica si `VIE_CREDENTIALS_KEY` permite cifrar y descifrar credenciales."""
    return _clave_fernet() is not None


def descifrar(token: str | None) -> dict | None:
    if not token:
        return None
    llave = _clave_fernet()
    if llave is None:
        log.warning("credenciales_sin_clave")
        return None
    try:
        crudo = llave.decrypt(token.encode("ascii"))
        datos = json.loads(crudo.decode("utf-8"))
    except (InvalidToken, ValueError, TypeError, UnicodeError):
        log.warning("credenciales_no_descifrables")
        return None
    return datos if isinstance(datos, dict) else None


def obtener(
    db: Session, *, crear: bool = True, commit: bool = True
) -> IntegrationSetting:
    """Fila única de configuración; la crea si falta y se puede escribir."""
    reg = db.get(IntegrationSetting, ID_INTEGRACION)
    if reg is not None or not crear:
        return reg
    reg = IntegrationSetting(id=ID_INTEGRACION)
    db.add(reg)
    if not commit:
        db.flush()
        return reg
    try:
        db.commit()
        db.refresh(reg)
        return reg
    except IntegrityError:
        db.rollback()
        reg = db.get(IntegrationSetting, ID_INTEGRACION)
        if reg is None:
            raise
        return reg


def _marcar(reg: IntegrationSetting, por: str | None) -> None:
    reg.actualizado_por = (por or "").strip()[:50] or None
    reg.actualizado_at = utcnow()


def validar_url_publica(valor: str | None) -> str:
    """URL base https sin ruta, credenciales ni query; vacío significa sin URL."""
    texto = (valor or "").strip()
    if not texto:
        return ""
    if len(texto) > MAX_URL_PUBLICA or any(ch.isspace() for ch in texto):
        raise IntegracionInvalida("La URL pública no es válida")
    try:
        partes = urlsplit(texto)
        _ = partes.port
    except ValueError as exc:
        raise IntegracionInvalida("La URL pública no es válida") from exc
    if (
        partes.scheme.lower() != "https"
        or not partes.netloc
        or not partes.hostname
        or partes.username is not None
        or partes.password is not None
        or partes.query
        or partes.fragment
        or partes.path not in ("", "/")
    ):
        raise IntegracionInvalida(
            "La URL pública debe empezar por https:// y no incluir ruta ni parámetros"
        )
    return f"https://{partes.netloc}"


def _url_publica_railway() -> str:
    """Dominio público de Railway, con esquema HTTPS.

    Railway expone `RAILWAY_PUBLIC_DOMAIN` sin esquema (por ejemplo
    `vie-production.up.railway.app`). Si ya trae esquema, se valida tal cual.
    """
    dominio = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()
    if not dominio:
        return ""
    if "://" not in dominio:
        dominio = f"https://{dominio}"
    return dominio


def url_publica_sugerida() -> str:
    """Valor inicial que propone Railway; no se guarda hasta que lo confirmen."""
    try:
        return validar_url_publica(_url_publica_railway())
    except IntegracionInvalida:
        return ""


def resolver_url_publica(
    reg: IntegrationSetting | None,
    *,
    base_peticion: str | None = None,
) -> tuple[str, str]:
    """URL pública efectiva y su origen, sin persistir candidatos de entorno o petición.

    Prioridad: guardada en la base, dominio público de Railway
    (`RAILWAY_PUBLIC_DOMAIN`) y, por último, el origen HTTPS de la petición
    actual. Un candidato inválido se ignora y se pasa al siguiente."""
    candidatos = (
        ("guardada", getattr(reg, "public_url", None) if reg is not None else None),
        ("railway", _url_publica_railway()),
        ("peticion", base_peticion),
    )
    for origen, candidato in candidatos:
        if not (candidato or "").strip():
            continue
        try:
            url = validar_url_publica(candidato)
        except IntegracionInvalida:
            continue
        if url:
            return url, origen
    return "", ""


def url_publica_efectiva(
    reg: IntegrationSetting | None,
    *,
    base_peticion: str | None = None,
) -> str:
    return resolver_url_publica(reg, base_peticion=base_peticion)[0]


def _entero_entorno(nombre: str, defecto: int) -> int:
    try:
        return int(os.environ.get(nombre, str(defecto)))
    except (TypeError, ValueError):
        return defecto


def smtp_desde_entorno() -> dict:
    """Credenciales SMTP heredadas, con las mismas reglas de antes del panel."""
    usuario = os.environ.get("VIE_SMTP_USER", "").strip()
    return {
        "host": os.environ.get("VIE_SMTP_HOST", "").strip(),
        "puerto": _entero_entorno("VIE_SMTP_PORT", SMTP_PUERTO_DEFECTO),
        "usuario": usuario,
        "password": os.environ.get("VIE_SMTP_PASSWORD", ""),
        "remitente": os.environ.get("VIE_SMTP_FROM", "").strip() or usuario,
        "tls": os.environ.get("VIE_SMTP_TLS", "1").strip().lower()
        not in ("0", "false", ""),
    }


def twilio_desde_entorno() -> dict:
    """Credenciales Twilio heredadas; `MODO` solo etiqueta sandbox/producción."""
    modo = (os.environ.get("VIE_WHATSAPP_MODO") or "sandbox").strip().lower() or "sandbox"
    if modo not in WHATSAPP_MODOS:
        modo = "sandbox"
    return {
        "sid": os.environ.get("VIE_WHATSAPP_SID", "").strip(),
        "token": os.environ.get("VIE_WHATSAPP_TOKEN", "").strip(),
        "remitente": os.environ.get("VIE_WHATSAPP_FROM", "").strip(),
        "modo": modo,
    }


def smtp_guardado(reg: IntegrationSetting | None) -> dict | None:
    if reg is None:
        return None
    datos = descifrar(reg.smtp_cifrado)
    if not datos:
        return None
    try:
        puerto = int(datos.get("puerto") or SMTP_PUERTO_DEFECTO)
    except (TypeError, ValueError):
        puerto = SMTP_PUERTO_DEFECTO
    return {
        "host": str(datos.get("host") or ""),
        "puerto": puerto,
        "usuario": str(datos.get("usuario") or ""),
        "password": str(datos.get("password") or ""),
        "remitente": str(datos.get("remitente") or ""),
        "tls": bool(datos.get("tls", True)),
    }


def twilio_guardado(reg: IntegrationSetting | None) -> dict | None:
    if reg is None:
        return None
    datos = descifrar(reg.twilio_cifrado)
    if not datos:
        return None
    modo = str(datos.get("modo") or reg.whatsapp_modo or "sandbox").lower()
    if modo not in WHATSAPP_MODOS:
        modo = "sandbox"
    return {
        "sid": str(datos.get("sid") or ""),
        "token": str(datos.get("token") or ""),
        "remitente": str(datos.get("remitente") or ""),
        "modo": modo,
    }


def _smtp_configurado(cfg: dict | None) -> bool:
    return bool(cfg and cfg.get("host") and cfg.get("remitente"))


def _twilio_credenciales_ok(cfg: dict | None) -> bool:
    return bool(cfg and cfg.get("sid") and cfg.get("token") and cfg.get("remitente"))


def _twilio_configurado(reg: IntegrationSetting, cfg: dict | None) -> bool:
    if not _twilio_credenciales_ok(cfg):
        return False
    if cfg.get("modo") == "produccion":
        return bool(reg.plantilla_invitacion_sid and reg.plantilla_paquete_sid)
    return True


def smtp_publico(reg: IntegrationSetting | None) -> dict:
    cfg = smtp_guardado(reg)
    return {
        "configurado": _smtp_configurado(cfg),
        "ilegible": bool(reg and reg.smtp_cifrado and cfg is None),
        "host": (cfg or {}).get("host", ""),
        "puerto": (cfg or {}).get("puerto", SMTP_PUERTO_DEFECTO),
        "usuario": (cfg or {}).get("usuario", ""),
        "remitente": (cfg or {}).get("remitente", ""),
        "tls": (cfg or {}).get("tls", True),
        "tiene_password": bool((cfg or {}).get("password")),
        "heredado": bool(reg and reg.smtp_heredado),
    }


def twilio_publico(reg: IntegrationSetting | None) -> dict:
    cfg = twilio_guardado(reg)
    modo = (cfg or {}).get("modo") or (reg.whatsapp_modo if reg else "sandbox") or "sandbox"
    return {
        "configurado": _twilio_configurado(reg, cfg) if reg else False,
        "ilegible": bool(reg and reg.twilio_cifrado and cfg is None),
        "credenciales_ok": _twilio_credenciales_ok(cfg),
        "sid": (cfg or {}).get("sid", ""),
        "remitente": (cfg or {}).get("remitente", ""),
        "modo": modo,
        "tiene_token": bool((cfg or {}).get("token")),
        "heredado": bool(reg and reg.twilio_heredado),
        "plantilla_invitacion_sid": (reg.plantilla_invitacion_sid if reg else "") or "",
        "plantilla_paquete_sid": (reg.plantilla_paquete_sid if reg else "") or "",
    }


def contexto_ui(db: Session, *, base_peticion: str | None = None) -> dict:
    """Datos públicos para `/plataforma` y `/admin`; nunca devuelve secretos."""
    reg = obtener(db, crear=True)
    smtp = smtp_publico(reg)
    twilio = twilio_publico(reg)
    public_url_efectiva, public_url_origen = resolver_url_publica(
        reg, base_peticion=base_peticion
    )
    faltan_plantillas = twilio["modo"] == "produccion" and twilio["credenciales_ok"]
    return {
        "public_url": reg.public_url,
        "public_url_efectiva": public_url_efectiva,
        "public_url_origen": public_url_origen,
        "public_url_sugerida": url_publica_sugerida(),
        "cifrado_configurado": _clave_fernet() is not None,
        "credenciales_ilegibles": bool(smtp["ilegible"] or twilio["ilegible"]),
        "email_maestro_habilitado": bool(reg.email_maestro_habilitado),
        "email_configurado": smtp["configurado"],
        "email_efectivo": bool(reg.email_maestro_habilitado and smtp["configurado"]),
        "whatsapp_maestro_habilitado": bool(reg.whatsapp_maestro_habilitado),
        "whatsapp_configurado": twilio["configurado"],
        "whatsapp_efectivo": bool(reg.whatsapp_maestro_habilitado and twilio["configurado"]),
        "smtp": smtp,
        "twilio": twilio,
        "whatsapp_falta_plantilla_invitacion": bool(
            faltan_plantillas and not reg.plantilla_invitacion_sid
        ),
        "whatsapp_falta_plantilla_paquete": bool(
            faltan_plantillas and not reg.plantilla_paquete_sid
        ),
        "actualizado_por": reg.actualizado_por,
        "actualizado_at": reg.actualizado_at,
    }


def estado_admin(db: Session) -> dict:
    """Resumen mínimo que /admin usa para explicar y deshabilitar interruptores."""
    datos = contexto_ui(db)
    return {
        "email_configurado": datos["email_configurado"],
        "email_maestro_habilitado": datos["email_maestro_habilitado"],
        "whatsapp_configurado": datos["whatsapp_configurado"],
        "whatsapp_maestro_habilitado": datos["whatsapp_maestro_habilitado"],
    }


def guardar_publica(
    db: Session, valor: str | None, *, por: str, commit: bool = True
) -> IntegrationSetting:
    reg = obtener(db, commit=commit)
    reg.public_url = validar_url_publica(valor)
    _marcar(reg, por)
    if commit:
        db.commit()
        db.refresh(reg)
        log.info("integracion_url_publica_actualizada por=%s", por)
    return reg


def guardar_smtp(
    db: Session,
    *,
    host: str | None,
    puerto: int | None,
    usuario: str | None,
    password: str | None,
    remitente: str | None,
    tls: bool | None,
    habilitado: bool | None,
    por: str,
    commit: bool = True,
) -> IntegrationSetting:
    reg = obtener(db, commit=commit)
    actual = descifrar(reg.smtp_cifrado) or {}
    tenia_smtp = _smtp_configurado(actual)
    host_limpio = (host or "").strip()
    remitente_limpio = (remitente or "").strip()
    if not host_limpio or not remitente_limpio:
        raise IntegracionInvalida("El servidor SMTP y el remitente son obligatorios")
    try:
        puerto_limpio = int(puerto if puerto is not None else SMTP_PUERTO_DEFECTO)
    except (TypeError, ValueError) as exc:
        raise IntegracionInvalida("El puerto SMTP no es válido") from exc
    if not 1 <= puerto_limpio <= 65535:
        raise IntegracionInvalida("El puerto SMTP no es válido")
    if (
        len(host_limpio) > MAX_SMTP_HOST
        or len(remitente_limpio) > MAX_SMTP_REMITENTE
        or len((usuario or "").strip()) > MAX_SMTP_USUARIO
    ):
        raise IntegracionInvalida("Los datos SMTP son demasiado largos")
    clave_actual = str(actual.get("password") or "")
    clave_nueva = clave_actual if not (password or "").strip() else password
    if len(clave_nueva) > MAX_SMTP_PASSWORD:
        raise IntegracionInvalida("La contraseña SMTP es demasiado larga")
    datos = {
        "host": host_limpio,
        "puerto": puerto_limpio,
        "usuario": (usuario or "").strip(),
        "password": clave_nueva or "",
        "remitente": remitente_limpio,
        "tls": bool(actual.get("tls", True) if tls is None else tls),
    }
    reg.smtp_cifrado = cifrar(datos)
    reg.smtp_heredado = False
    if habilitado is not None:
        reg.email_maestro_habilitado = bool(habilitado)
    elif not tenia_smtp and _smtp_configurado(datos):
        reg.email_maestro_habilitado = True
    _marcar(reg, por)
    if commit:
        db.commit()
        db.refresh(reg)
        log.info("integracion_smtp_actualizada por=%s", por)
    return reg


def normalizar_remitente_whatsapp(valor: str | None) -> str:
    """Remitente Twilio normalizado (`whatsapp:+...`) o vacío si no sirve."""
    crudo = (valor or "").strip()
    if crudo.lower().startswith("whatsapp:"):
        crudo = crudo[len("whatsapp:") :].strip()
    con_mas = crudo.startswith("+")
    digitos = "".join(ch for ch in crudo if ch.isdigit())
    if not 8 <= len(digitos) <= 15 or (len(digitos) < 11 and not con_mas):
        return ""
    return f"whatsapp:+{digitos}"


def _normalizar_remitente_guardado(valor: str | None) -> str:
    normalizado = normalizar_remitente_whatsapp(valor)
    if not normalizado:
        raise IntegracionInvalida(
            "El remitente de WhatsApp debe incluir indicativo (por ejemplo whatsapp:+14155238886)"
        )
    return normalizado


def guardar_whatsapp(
    db: Session,
    *,
    sid: str | None,
    token: str | None,
    remitente: str | None,
    modo: str | None,
    plantilla_invitacion_sid: str | None,
    plantilla_paquete_sid: str | None,
    habilitado: bool | None,
    por: str,
    commit: bool = True,
) -> IntegrationSetting:
    reg = obtener(db, commit=commit)
    actual = descifrar(reg.twilio_cifrado) or {}
    sid_limpio = (sid if sid is not None else str(actual.get("sid") or "")).strip()
    if not sid_limpio:
        raise IntegracionInvalida("El Account SID de Twilio es obligatorio")
    token_actual = str(actual.get("token") or "")
    token_nuevo = token_actual if not (token or "").strip() else token.strip()
    if not token_nuevo:
        raise IntegracionInvalida("El Auth Token de Twilio es obligatorio")
    if len(token_nuevo) > MAX_TWILIO_TOKEN:
        raise IntegracionInvalida("El Auth Token de Twilio es demasiado largo")
    if remitente is None:
        remitente_limpio = str(actual.get("remitente") or "").strip()
        if not remitente_limpio:
            raise IntegracionInvalida("El remitente de WhatsApp es obligatorio")
    else:
        remitente_limpio = _normalizar_remitente_guardado(remitente)
    modo_limpio = (modo if modo is not None else (reg.whatsapp_modo or "sandbox")).strip().lower()
    if modo_limpio not in WHATSAPP_MODOS:
        raise IntegracionInvalida("El modo de WhatsApp debe ser sandbox o produccion")
    inv = (
        plantilla_invitacion_sid
        if plantilla_invitacion_sid is not None
        else reg.plantilla_invitacion_sid
    )
    paq = (
        plantilla_paquete_sid
        if plantilla_paquete_sid is not None
        else reg.plantilla_paquete_sid
    )
    inv = (inv or "").strip()
    paq = (paq or "").strip()
    if len(inv) > MAX_PLANTILLA_SID or len(paq) > MAX_PLANTILLA_SID:
        raise IntegracionInvalida("El SID de plantilla es demasiado largo")
    datos = {
        "sid": sid_limpio,
        "token": token_nuevo,
        "remitente": remitente_limpio,
        "modo": modo_limpio,
    }
    reg.twilio_cifrado = cifrar(datos)
    reg.twilio_heredado = False
    reg.whatsapp_modo = modo_limpio
    reg.plantilla_invitacion_sid = inv
    reg.plantilla_paquete_sid = paq
    if habilitado is not None:
        reg.whatsapp_maestro_habilitado = bool(habilitado)
    _marcar(reg, por)
    if commit:
        db.commit()
        db.refresh(reg)
        log.info("integracion_whatsapp_actualizada por=%s modo=%s", por, modo_limpio)
    return reg


def importar_credenciales_heredadas(db: Session | None = None) -> bool:
    """Importa una vez las variables de entorno cuando la base aún no tiene
    credenciales cifradas. Se requiere `VIE_CREDENTIALS_KEY`."""
    propia = db is None
    if propia:
        db = SessionLocal()
    try:
        reg = obtener(db, crear=True)
        smtp = smtp_desde_entorno()
        twilio = twilio_desde_entorno()
        hay_smtp = bool(smtp.get("host") and smtp.get("remitente"))
        hay_twilio = bool(
            twilio.get("sid") and twilio.get("token") and twilio.get("remitente")
        )
        if not reg.smtp_cifrado and not hay_smtp and not reg.twilio_cifrado and not hay_twilio:
            return False
        if _clave_fernet() is None:
            if (not reg.smtp_cifrado and hay_smtp) or (
                not reg.twilio_cifrado and hay_twilio
            ):
                log.warning("credenciales_heredadas_sin_clave: no se importaron")
            return False
        # La importación es solo inicial: si la clave de cifrado cambia o falta,
        # el panel pide reingresar las credenciales; no se reimportan variables
        # heredadas sobre un cifrado existente para no resucitar valores viejos.
        cambiado = False
        if not reg.smtp_cifrado and hay_smtp:
            reg.smtp_cifrado = cifrar(smtp)
            reg.smtp_heredado = True
            cambiado = True
        if not reg.twilio_cifrado and hay_twilio:
            reg.twilio_cifrado = cifrar(twilio)
            reg.twilio_heredado = True
            reg.whatsapp_modo = twilio["modo"]
            cambiado = True
        if not cambiado:
            if (reg.smtp_cifrado and hay_smtp) or (reg.twilio_cifrado and hay_twilio):
                log.warning(
                    "credenciales_heredadas_no_importadas: hay cifrado existente"
                )
            return False
        smtp_heredado = bool(reg.smtp_heredado)
        twilio_heredado = bool(reg.twilio_heredado)
        _marcar(reg, "sistema")
        db.commit()
        log.info(
            "credenciales_heredadas_importadas smtp=%s whatsapp=%s",
            smtp_heredado,
            twilio_heredado,
        )
        return True
    finally:
        if propia:
            db.close()
