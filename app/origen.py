"""Validación de origen para peticiones que cambian estado.

Comprueba `Origin`, `Referer` y `Sec-Fetch-Site` contra los orígenes públicos
configurados para la aplicación. La comparten los POST de suscripciones y el
selector de idioma.
"""
from __future__ import annotations

import logging
import os
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app import i18n, integraciones
from app.database import SessionLocal
from app.utils import en_produccion

log = logging.getLogger("vie")


def tupla_origen(valor: str | None) -> tuple[str, str, int] | None:
    if not valor:
        return None
    try:
        partes = urlsplit(valor if "://" in valor else f"//{valor}")
        esquema = (partes.scheme or "").lower()
        if esquema not in ("http", "https"):
            return None
        host = (partes.hostname or "").lower()
        if not host:
            return None
        puerto = partes.port or (443 if esquema == "https" else 80)
    except ValueError:
        return None
    return esquema, host, puerto


def host_local_o_prueba(host: str) -> bool:
    if host in ("localhost", "testserver", "::1") or host.startswith("127."):
        return True
    if host.startswith(("192.168.", "10.", "169.254.")):
        return True
    if host.startswith("172."):
        try:
            return 16 <= int(host.split(".")[1]) <= 31
        except (IndexError, ValueError):
            return False
    return host.startswith(("fc", "fd"))


def origenes_permitidos(request: Request, db: Session) -> set[tuple[str, str, int]]:
    cacheados = getattr(request.state, "origenes_permitidos", None)
    if cacheados is not None:
        return cacheados
    permitidos: set[tuple[str, str, int]] = set()
    en_prod = en_produccion(os.environ)
    reg = None
    try:
        reg = integraciones.obtener(db, crear=False)
    except Exception:
        log.exception("origen_integraciones_error")
    publica = ""
    try:
        # En producción solo vale la URL pública guardada o la de Railway; el
        # Host de la petición no puede fijar el origen permitido.
        publica = integraciones.url_publica_efectiva(
            reg,
            base_peticion=None if en_prod else str(request.base_url),
        )
    except Exception:
        log.exception("origen_url_publica_error")
    tupla_publica = tupla_origen(publica) if publica else None
    if tupla_publica:
        permitidos.add(tupla_publica)
    elif not en_prod:
        tupla = tupla_origen(str(request.base_url))
        if tupla and host_local_o_prueba(tupla[1]):
            permitidos.add(tupla)
    request.state.origenes_permitidos = permitidos
    return permitidos


def exigir_origen(
    request: Request,
    db: Session | None = None,
    *,
    requerido: bool = False,
    clave_error: str = "suscripcion.error.origen_invalido",
) -> None:
    origen = request.headers.get("origin") or request.headers.get("referer")
    sec_fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
    if sec_fetch_site == "cross-site":
        raise HTTPException(403, i18n.t(clave_error))
    if not origen:
        if requerido and sec_fetch_site not in ("same-origin", "same-site"):
            raise HTTPException(403, i18n.t(clave_error))
        return
    tupla = tupla_origen(origen)
    if tupla is None:
        raise HTTPException(403, i18n.t(clave_error))
    if db is None:
        with SessionLocal() as sesion:
            permitidos = origenes_permitidos(request, sesion)
    else:
        permitidos = origenes_permitidos(request, db)
    if tupla not in permitidos:
        raise HTTPException(403, i18n.t(clave_error))
