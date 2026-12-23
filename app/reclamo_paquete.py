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


def url_pagina_absoluta(base_publica: str | None, token: str) -> str | None:
    base = (base_publica or "").strip().rstrip("/")
    return base + url_pagina(token) if base else None


def url_codigo_absoluta(base_publica: str | None, token: str) -> str | None:
    base = (base_publica or "").strip().rstrip("/")
    return base + url_codigo(token) if base else None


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
        _, b64 = data_uri.split(",", 1)
        return base64.b64decode(b64, validate=True)
    except (ValueError, binascii.Error) as exc:
        log.warning("reclamo_imagen_data_uri_invalida tipo=%s", type(exc).__name__)
        return b""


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


def imagenes_paquete(paquete: Package, conjunto: Conjunto) -> list[dict]:
    """Imágenes PNG del reclamo, en el orden que debe mostrarlas el aviso.

    - Residente registrado: QR firmado siempre; si el conjunto usa `barras`,
      se añade también Code128 con el código corto. Así el correo conserva la
      entrega segura aunque la configuración del conjunto sea código de barras.
    - No registrado: el formato efectivo del conjunto (su QR no exonera). Si
      un paquete histórico sin código corto usa `barras`, no hay Code128
      posible y se usa el QR firmado como alternativa válida.

    Cada elemento trae `bytes`, `mime`, `filename` y `alt`.
    """
    token = token_de_paquete(paquete)
    lineas = _lineas_codigo(paquete, conjunto)
    codigo = str(paquete.short_code or "").strip()
    salida = []
    if not paquete.tercero:
        nombre = f"paquete-vie-{codigo or paquete.uuid[:8]}.png"
        salida.append(
            {
                "bytes": _bytes_data_uri(codigos.qr_pase_data_uri(token, lineas)),
                "mime": "image/png",
                "filename": nombre,
                "alt": f"QR de reclamo del paquete {codigo}",
            }
        )
        if codigos.formato_efectivo(conjunto) == "barras" and codigo:
            momento = paquete.created_at or utcnow()
            contenido = codigos.codigo_barras_unico(codigo, momento)
            salida.append(
                {
                    "bytes": _bytes_data_uri(
                        codigos.barcode_pase_data_uri(contenido, lineas)
                    ),
                    "mime": "image/png",
                    "filename": f"paquete-vie-{codigo}-barras.png",
                    "alt": f"Código de barras de reclamo del paquete {codigo}",
                }
            )
        return salida

    # No registrado: formato efectivo; sin código corto no hay barcode posible.
    try:
        data_uri, _formato = codigos.codigo_pase_data_uri(
            conjunto,
            token,
            codigo or None,
            lineas,
            momento=paquete.created_at,
        )
        salida.append(
            {
                "bytes": _bytes_data_uri(data_uri),
                "mime": "image/png",
                "filename": f"paquete-vie-{codigo or paquete.uuid[:8]}.png",
                "alt": f"Código de reclamo del paquete {codigo}",
            }
        )
    except codigos.CodigoCortoRequerido:
        # Excepción histórica: sin código corto no hay barras que generar; el
        # QR firmado sigue siendo un código de reclamo válido para un tercero.
        salida.append(
            {
                "bytes": _bytes_data_uri(codigos.qr_pase_data_uri(token, lineas)),
                "mime": "image/png",
                "filename": f"paquete-vie-{codigo or paquete.uuid[:8]}.png",
                "alt": f"QR de reclamo del paquete {codigo}",
            }
        )
    return salida


def primera_imagen_bytes(paquete: Package, conjunto: Conjunto) -> bytes:
    imagenes = imagenes_paquete(paquete, conjunto)
    return imagenes[0]["bytes"] if imagenes else b""
