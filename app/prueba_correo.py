"""Correo de verificación de la prueba gratuita (#308).

La prueba solo nace al confirmar el enlace enviado por SMTP. El envío es
fail-closed: sin SMTP configurado o si el envío falla, no se deja un alta
pendiente ni se promete un correo. En desarrollo (VIE_DEV=1) se acepta la URL
local de la petición cuando no hay URL pública configurada.
"""

from __future__ import annotations

import asyncio
import logging
import os
from urllib.parse import quote, urlsplit

from app import i18n, integraciones, recordatorios

log = logging.getLogger("vie")


class CorreoNoDisponible(RuntimeError):
    """No hay SMTP utilizable o el envío falló."""


def base_url_publica(db, request=None) -> str:
    """URL base para los enlaces del correo, sin confiar en Host en producción."""
    reg = integraciones.obtener(db, crear=False)
    base_peticion = str(request.base_url).rstrip("/") if request is not None else None
    base, _origen = integraciones.resolver_url_publica(
        reg, base_peticion=base_peticion
    )
    if base:
        return base
    if request is not None and os.environ.get("VIE_DEV") == "1":
        try:
            partes = urlsplit(str(request.base_url))
        except ValueError:
            return ""
        if (
            partes.scheme in ("http", "https")
            and partes.hostname in ("localhost", "127.0.0.1", "testserver")
        ):
            return f"{partes.scheme}://{partes.netloc}"
    return ""


def _enviar_sync(
    destinatario: str,
    asunto: str,
    texto: str,
    adaptadores=None,
) -> None:
    """Envía correo síncrono; las rutas async deben usar ``asyncio.to_thread``."""
    canales = (
        adaptadores if adaptadores is not None else recordatorios.adaptadores_actuales()
    )
    email = canales.get(recordatorios.CANAL_EMAIL)
    if (
        email is None
        or not getattr(email, "configurado", False)
        or not getattr(email, "habilitado_global", True)
    ):
        raise CorreoNoDisponible("smtp_no_configurado")
    try:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            asyncio.run(email.enviar(destinatario, asunto, texto))
        else:
            enviar_sync = getattr(email, "_enviar_sync", None)
            if not callable(enviar_sync):
                raise RuntimeError(
                    "prueba_correo: envío síncrono invocado dentro de un bucle activo"
                )
            enviar_sync(destinatario, asunto, texto)
    except CorreoNoDisponible:
        raise
    except RuntimeError:
        raise
    except Exception as exc:
        log.warning("prueba_correo_error tipo=%s", type(exc).__name__)
        raise CorreoNoDisponible("envio_fallido") from exc


def enviar_verificacion(
    db,
    request,
    *,
    destinatario: str,
    organizacion: str,
    conjunto: str,
    dias: int,
    horas: int,
    token: str,
    idioma: str,
    email_soporte: str,
    limite: int = 25,
    codigo_organizacion: str | None = None,
    adaptadores=None,
) -> None:
    base = base_url_publica(db, request)
    if not base:
        raise CorreoNoDisponible("sin_url_publica")
    enlace = f"{base}/suscribirse/verificar/{quote(token, safe='')}"
    asunto = i18n.traducir(
        idioma, "suscripcion.prueba.correo_verificacion_asunto", dias=dias
    )
    texto = i18n.traducir(
        idioma,
        "suscripcion.prueba.correo_verificacion_texto",
        organizacion=organizacion,
        conjunto=conjunto,
        dias=dias,
        horas=horas,
        enlace=enlace,
        email_soporte=email_soporte,
        limite=limite,
    )
    if codigo_organizacion:
        nota_org = i18n.traducir(
            idioma,
            "suscripcion.prueba.correo_verificacion_codigo_org",
            codigo_org=codigo_organizacion,
        )
        texto = f"{texto}\n\n{nota_org}"
    _enviar_sync(destinatario, asunto, texto, adaptadores=adaptadores)


def enviar_recordatorio(
    db,
    *,
    destinatario: str,
    conjunto: str,
    dias: int,
    fecha: str,
    idioma: str,
    email_soporte: str,
    final: bool = False,
    adaptadores=None,
) -> None:
    sufijo = "_final" if final else ""
    asunto = i18n.traducir(
        idioma,
        f"suscripcion.prueba.correo_recordatorio{sufijo}_asunto",
        conjunto=conjunto,
        dias=dias,
    )
    texto = i18n.traducir(
        idioma,
        f"suscripcion.prueba.correo_recordatorio{sufijo}_texto",
        conjunto=conjunto,
        dias=dias,
        fecha=fecha,
        email_soporte=email_soporte,
    )
    _enviar_sync(destinatario, asunto, texto, adaptadores=adaptadores)
