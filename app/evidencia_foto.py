"""Cifrado en reposo de las fotos de soporte de documentos de identidad.

La foto se valida y re-codifica antes de llegar aquí; esta capa solo cifra el
JPEG normalizado con una clave derivada de VIE_SECRET. El texto cifrado es lo
único que se guarda en la base y en los respaldos.
"""
from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.security import SECRET


class FotoDocumentoInvalida(ValueError):
    """La foto cifrada no se pudo descifrar o el contenido no es válido."""


def _clave_fernet() -> bytes:
    digest = hashlib.sha256(f"{SECRET}:vie-documento-foto".encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def cifrar_foto_documento(jpeg: bytes) -> bytes:
    if not jpeg:
        raise ValueError("La foto del documento está vacía")
    return Fernet(_clave_fernet()).encrypt(jpeg)


def descifrar_foto_documento(cifrada: bytes | None) -> bytes | None:
    if not cifrada:
        return None
    try:
        return Fernet(_clave_fernet()).decrypt(bytes(cifrada))
    except InvalidToken as exc:
        raise FotoDocumentoInvalida("La foto de soporte no se pudo descifrar") from exc
