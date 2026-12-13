"""Firma y verificación del contenido del QR.

El QR no se cifra: lleva el uuid del registro firmado con HMAC y la
marca de tiempo de emisión que agrega `TimestampSigner`. Cualquiera
puede leerlo, nadie puede alterarlo. La vigencia y el uso único se
controlan en la base de datos; la firma confirma que el servidor emitió
el código para ese registro y la marca de tiempo acota cuándo.
"""
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from itsdangerous import BadSignature, TimestampSigner

SECRET = os.environ.get("VIE_SECRET", "dev-secret-change-me")
if SECRET == "dev-secret-change-me":
    logging.getLogger("vie").warning(
        "VIE_SECRET sin configurar: se usa el valor por defecto. "
        "Solo aceptable en desarrollo; en producción las firmas quedan adivinables."
    )

SAL_VISITA = "vie-qr-v1"
SAL_PAQUETE = "vie-pkg-v1"

# Diferencia tolerable entre el reloj que emite y el que verifica.
MARGEN_RELOJ = timedelta(minutes=5)

_signer = TimestampSigner(SECRET, salt=SAL_VISITA)
_pkg_signer = TimestampSigner(SECRET, salt=SAL_PAQUETE)


@dataclass(frozen=True)
class QrToken:
    """Token con firma válida: uuid y momento de emisión (UTC con zona)."""

    uuid: str
    issued_at: datetime


def _decode(signer: TimestampSigner, token: str) -> QrToken | None:
    try:
        payload, issued_at = signer.unsign(token.strip().encode(), return_timestamp=True)
        uuid = payload.decode()
    except (BadSignature, UnicodeDecodeError):
        return None
    if not uuid:
        return None
    return QrToken(uuid=uuid, issued_at=issued_at)


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def token_within_validity(
    token: QrToken,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    now: datetime | None = None,
) -> bool:
    """¿Se emitió el token dentro de la vida del registro y del reloj actual?

    `since` y `until` son los extremos de la vigencia del registro, en UTC
    naive o con zona. Se tolera `MARGEN_RELOJ` en los tres bordes: un token
    emitido antes de que exista el registro o después de su vencimiento no
    sirve, y uno con fecha futura tampoco. `until=None` deja el fin abierto
    (por ejemplo, una visita que ya entró conserva su pase para la salida).
    """
    ahora = _utc(now) if now is not None else datetime.now(timezone.utc)
    emitido = token.issued_at
    if emitido > ahora + MARGEN_RELOJ:
        return False
    if since is not None and emitido < _utc(since) - MARGEN_RELOJ:
        return False
    if until is not None and emitido > _utc(until) + MARGEN_RELOJ:
        return False
    return True


def sign_visit(uuid: str) -> str:
    """Contenido del QR de visita (también el código de texto compartible)."""
    return _signer.sign(uuid.encode()).decode()


def sign_package(uuid: str) -> str:
    """Contenido del QR de paquete. Sal propia: un QR de visita no sirve como pase de paquete."""
    return _pkg_signer.sign(uuid.encode()).decode()


def decode_visit_token(token: str) -> QrToken | None:
    """Firma válida de visita → uuid y emisión; None si está alterado o no es de visita."""
    return _decode(_signer, token)


def decode_package_token(token: str) -> QrToken | None:
    """Firma válida de paquete → uuid y emisión; None si está alterado o no es de paquete."""
    return _decode(_pkg_signer, token)
