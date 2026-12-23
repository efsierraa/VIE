"""Código de reclamo público de un paquete (página, imagen y URL firmada).

La URL pública lleva el mismo token firmado del QR de reclamo. Es un portador
equivalente al QR: solo sirve mientras el paquete siga `en_porteria`, se
resuelve por el uuid firmado y no incluye nombre, documento, correo ni la foto
del destinatario. La usan el correo (como enlace de respaldo) y WhatsApp
(variable de plantilla o `MediaUrl` en sandbox).
"""

from __future__ import annotations

import base64
import binascii
import logging
from urllib.parse import quote

from sqlalchemy.orm import Session

from app import codigos, i18n
from app.configuracion_conjunto import texto_destino
from app.models import Conjunto, Package
from app.security import decode_package_token, sign_package, token_within_validity
from app.utils import utcnow

log = logging.getLogger("vie")


def url_pagina(token: str) -> str:
    return "/reclamo/" + quote(token, safe="")


def url_codigo(token: str) -> str:
    return url_pagina(token) + "/codigo.png"


def url_barras(token: str) -> str:
    return url_pagina(token) + "/barras.png"


def url_pagina_absoluta(base_publica: str | None, token: str) -> str | None:
    base = (base_publica or "").strip().rstrip("/")
    return base + url_pagina(token) if base else None


def url_codigo_absoluta(base_publica: str | None, token: str) -> str | None:
    base = (base_publica or "").strip().rstrip("/")
    return base + url_codigo(token) if base else None


def url_barras_absoluta(base_publica: str | None, token: str) -> str | None:
    base = (base_publica or "").strip().rstrip("/")
    return base + url_barras(token) if base else None


def token_de_paquete(paquete: Package) -> str:
    return sign_package(paquete.uuid)


def resolver_paquete_por_token(db: Session, token: str) -> Package | None:
    """Paquete `en_porteria` para el token firmado; cualquier otro caso es None."""
    decodificado = decode_package_token(token)
    if decodificado is None:
        return None
    paquete = db.query(Package).filter(Package.uuid == decodificado.uuid).first()
    if paquete is None or paquete.status != "en_porteria":
        return None
    if not token_within_validity(decodificado, since=paquete.created_at):
        return None
    return paquete


def _bytes_data_uri(data_uri: str) -> bytes:
    try:
        cabecera, b64 = data_uri.split(",", 1)
        if not cabecera.startswith("data:image/png;base64"):
            log.warning("reclamo_imagen_data_uri_formato_inesperado")
            return b""
        return base64.b64decode(b64, validate=True)
    except (ValueError, binascii.Error) as exc:
        log.warning("reclamo_imagen_data_uri_invalida tipo=%s", type(exc).__name__)
        return b""


def _imagen_desde_data_uri(
    data_uri: str, filename: str, alt: str
) -> dict | None:
    datos = _bytes_data_uri(data_uri)
    if not datos:
        return None
    return {
        "bytes": datos,
        "mime": "image/png",
        "filename": filename,
        "alt": alt,
    }


def _lineas_codigo(paquete: Package, conjunto: Conjunto) -> list[str]:
    lineas = []
    if paquete.short_code:
        lineas.append(f"{i18n.t('comun.codigo')}: {paquete.short_code}")
    destino = texto_destino(
        conjunto, paquete.tower, paquete.apartment, mostrar_torre=True
    )
    if destino:
        lineas.append(destino)
    return lineas


def requiere_barras(paquete: Package, conjunto: Conjunto) -> bool:
    """¿El conjunto usa `barras` y el paquete tiene código corto para Code128?"""
    return bool(
        str(paquete.short_code or "").strip()
        and codigos.formato_efectivo(conjunto) == "barras"
    )


def _imagen_qr(
    paquete: Package, conjunto: Conjunto, lineas: list[str], codigo: str
) -> dict | None:
    nombre = f"paquete-vie-{codigo or paquete.uuid[:8]}.png"
    return _imagen_desde_data_uri(
        codigos.qr_pase_data_uri(token_de_paquete(paquete), lineas),
        nombre,
        f"QR de reclamo del paquete {codigo}",
    )


def _imagen_barras(
    paquete: Package, conjunto: Conjunto, lineas: list[str], codigo: str
) -> dict | None:
    if not requiere_barras(paquete, conjunto):
        return None
    try:
        momento = paquete.created_at or utcnow()
        contenido = codigos.codigo_barras_unico(codigo, momento)
        data_uri = codigos.barcode_pase_data_uri(contenido, lineas)
    except Exception:  # noqa: BLE001 - el QR firmado sigue siendo válido
        log.warning("reclamo_barras_invalidó uuid=%s", paquete.uuid, exc_info=True)
        return None
    return _imagen_desde_data_uri(
        data_uri,
        f"paquete-vie-{codigo}-barras.png",
        f"Código de barras de reclamo del paquete {codigo}",
    )


def imagenes_paquete(
    paquete: Package, conjunto: Conjunto, *, solo_primera: bool = False
) -> list[dict]:
    """Imágenes PNG del reclamo, en el orden que debe mostrarlas el aviso.

    Las líneas son leyenda visual dentro de la imagen; el contenido escaneable
    del QR es solo el token firmado (lo que espera `/api/packages/scan`).

    Todo paquete (residencial o no registrado) incluye siempre el QR firmado.
    Si el conjunto usa `barras` y hay código corto, se añade además el Code128
    para los lectores de código de barras. El QR de un no registrado es una
    alternativa: la entrega exige documento de identidad y no exonera. Si un
    paquete histórico sin código corto usa `barras`, no hay Code128 posible y
    queda el QR firmado como alternativa válida.

    Cada elemento trae `bytes`, `mime`, `filename` y `alt`. Las imágenes que no
    se puedan decodificar se omiten para no adjuntar adjuntos vacíos.
    """
    lineas = _lineas_codigo(paquete, conjunto)
    codigo = str(paquete.short_code or "").strip()
    salida: list[dict] = []
    imagen = _imagen_qr(paquete, conjunto, lineas, codigo)
    if imagen:
        salida.append(imagen)
    if solo_primera:
        return salida
    imagen = _imagen_barras(paquete, conjunto, lineas, codigo)
    if imagen:
        salida.append(imagen)
    return salida


def imagen_por_indice(
    paquete: Package, conjunto: Conjunto, indice: int
) -> dict | None:
    """Genera solo la imagen solicitada (0=QR, 1=Code128) para no duplicar CPU."""
    if indice not in (0, 1):
        return None
    if indice == 1 and not requiere_barras(paquete, conjunto):
        return None
    lineas = _lineas_codigo(paquete, conjunto)
    codigo = str(paquete.short_code or "").strip()
    if indice == 0:
        return _imagen_qr(paquete, conjunto, lineas, codigo)
    return _imagen_barras(paquete, conjunto, lineas, codigo)


def primera_imagen_bytes(paquete: Package, conjunto: Conjunto) -> bytes:
    imagen = imagen_por_indice(paquete, conjunto, 0)
    return imagen["bytes"] if imagen else b""
