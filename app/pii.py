"""Política común de PII: cifrado reversible, HMAC ciego y redacción.

Cifrado en reposo
-----------------
Cada valor reversible se guarda como texto ASCII con el prefijo versionado
``enc:v1:`` seguido del token Fernet (AES-128-CBC + HMAC-SHA-256). El prefijo
evita cifrar dos veces un valor ya cifrado y permite detectar valores legados en
texto plano durante la migración. Los bytes (foto de paquete) usan el mismo
formato sobre bytes.

Clave
-----
La clave recomendada es ``VIE_PII_KEY``. Si no está definida, se deriva de
``VIE_SECRET`` con separación de dominio y se registra un aviso una sola vez;
así una instalación existente sigue funcionando sin configurar una variable
nueva, pero la política recomienda la clave dedicada. ``VIE_PII_KEY_PREVIA``
permite descifrar tokens de la clave anterior durante una rotación; los valores
se re-cifran con la clave actual en la migración o con
``scripts/rotar_clave_pii.py``. Una clave incorrecta o ausente nunca se traduce
en un valor incorrecto: el descifrado levanta ``PiiDescifradoError``.

HMAC ciego
----------
Los campos que la aplicación iguala, ordena por duplicado o busca exactamente
tienen una columna auxiliar ``*_hash`` con HMAC-SHA-256 de la clave separada
``vie-pii-hmac-v1`` y el valor normalizado. Nunca se guarda un hash plano sin
clave. Las comparaciones ORM ``campo == valor`` / ``campo.in_(valores)`` sobre
los campos con columna hash se traducen automáticamente al índice ciego.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import re
import unicodedata
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import LargeBinary, Text, false, true
from sqlalchemy.types import TypeDecorator

log = logging.getLogger("vie")

PREFIJO_CIFRADO = "enc:v1:"
PREFIJO_CIFRADO_BYTES = b"enc:v1:"
PREFIJO_HMAC = "hmac:v1:"
SECRETO_DEV = "dev-secret-change-me"

_avisado_secreto = False


class PiiDescifradoError(RuntimeError):
    """El token cifrado no se pudo descifrar con la clave configurada."""


def _secreto_actual() -> str:
    global _avisado_secreto
    dedicado = (os.environ.get("VIE_PII_KEY") or "").strip()
    if dedicado:
        return dedicado
    base = (os.environ.get("VIE_SECRET") or "").strip()
    if not base:
        base = SECRETO_DEV
    if not _avisado_secreto:
        _avisado_secreto = True
        log.warning("pii_clave_derivada_de_secreto: define VIE_PII_KEY en producción")
    return base


def _secreto_previo() -> str | None:
    if not (os.environ.get("VIE_PII_KEY") or "").strip():
        return None
    previo = (os.environ.get("VIE_PII_KEY_PREVIA") or "").strip()
    return previo or None


@lru_cache(maxsize=16)
def _fernet_de(secreto: str) -> Fernet:
    material = hashlib.sha256(f"vie-pii-cifrado-v1:{secreto}".encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(material))


@lru_cache(maxsize=16)
def _clave_hmac_de(secreto: str) -> bytes:
    return hashlib.sha256(f"vie-pii-hmac-v1:{secreto}".encode("utf-8")).digest()


def _fernet_actual() -> Fernet:
    return _fernet_de(_secreto_actual())


def _fernets() -> list[Fernet]:
    actual = _secreto_actual()
    claves = [_fernet_de(actual)]
    previo = _secreto_previo()
    if previo and previo != actual:
        claves.append(_fernet_de(previo))
    return claves


def _clave_hmac_actual() -> bytes:
    return _clave_hmac_de(_secreto_actual())


def cifrar_texto(valor: str | None) -> str | None:
    if valor is None:
        return None
    texto = str(valor)
    if texto == "":
        return ""
    if texto.startswith(PREFIJO_CIFRADO):
        return texto
    return PREFIJO_CIFRADO + _fernet_actual().encrypt(texto.encode("utf-8")).decode("ascii")


def _descifrar_token(texto: str) -> str:
    token = texto[len(PREFIJO_CIFRADO):].encode("ascii")
    for llave in _fernets():
        try:
            return llave.decrypt(token).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError):
            continue
    raise PiiDescifradoError("No se pudo descifrar el valor PII con la clave configurada")


def descifrar_texto(valor: str | None) -> str | None:
    """Descifra un token ``enc:v1:``; un valor sin prefijo es legado y se devuelve tal cual."""
    if valor is None:
        return None
    texto = str(valor)
    if not texto.startswith(PREFIJO_CIFRADO):
        return texto
    return _descifrar_token(texto)


def recifrar_texto(valor: str | None) -> str | None:
    """Normaliza un valor para la migración: cifra legado y rota si hace falta.

    Si el token ya abre con la clave actual se conserva byte a byte para que la
    migración sea idempotente. Si abre con la clave previa se re-cifra con la
    actual. Si no abre con ninguna, levanta error explícito.
    """
    if valor is None:
        return None
    texto = str(valor)
    if texto == "":
        return ""
    if not texto.startswith(PREFIJO_CIFRADO):
        return cifrar_texto(texto)
    token = texto[len(PREFIJO_CIFRADO):].encode("ascii")
    try:
        _fernet_actual().decrypt(token)
        return texto
    except InvalidToken:
        plano = _descifrar_token(texto)
        return cifrar_texto(plano)


def cifrar_bytes(valor: bytes | bytearray | memoryview | None) -> bytes | None:
    if valor is None:
        return None
    crudo = bytes(valor)
    if not crudo:
        return crudo
    if crudo.startswith(PREFIJO_CIFRADO_BYTES):
        return crudo
    return PREFIJO_CIFRADO_BYTES + _fernet_actual().encrypt(crudo)


def descifrar_bytes(valor: bytes | bytearray | memoryview | None) -> bytes | None:
    if valor is None:
        return None
    crudo = bytes(valor)
    if not crudo:
        return crudo
    if not crudo.startswith(PREFIJO_CIFRADO_BYTES):
        return crudo
    token = crudo[len(PREFIJO_CIFRADO_BYTES):]
    for llave in _fernets():
        try:
            return llave.decrypt(token)
        except InvalidToken:
            continue
    raise PiiDescifradoError("No se pudo descifrar el binario PII con la clave configurada")


def recifrar_bytes(valor) -> bytes | None:
    if valor is None:
        return None
    crudo = bytes(valor)
    if not crudo:
        return crudo
    if not crudo.startswith(PREFIJO_CIFRADO_BYTES):
        return cifrar_bytes(crudo)
    token = crudo[len(PREFIJO_CIFRADO_BYTES):]
    try:
        _fernet_actual().decrypt(token)
        return crudo
    except InvalidToken:
        plano = descifrar_bytes(crudo)
        return cifrar_bytes(plano)


def _normalizar_texto(valor) -> str:
    texto = " ".join(str(valor).split()).casefold()
    return "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )


def normalizar_para_hmac(campo: str, valor) -> str | None:
    if valor is None:
        return None
    texto = str(valor)
    if campo in ("username", "email"):
        return texto.strip().lower()
    if campo in ("celular",):
        return "".join(ch for ch in texto if ch.isdigit())
    if campo in ("documento", "cedula", "id_number"):
        return re.sub(r"[^0-9A-Za-z]", "", texto).upper()
    if campo == "token":
        return texto
    if campo in ("tower", "apartment"):
        return texto.strip().upper()
    return _normalizar_texto(texto)


def hmac_campo(campo: str, valor) -> str | None:
    normalizado = normalizar_para_hmac(campo, valor)
    if normalizado is None or normalizado == "":
        return None
    mensaje = f"{campo}\x00{normalizado}".encode("utf-8")
    return hmac.new(_clave_hmac_actual(), mensaje, hashlib.sha256).hexdigest()


def hmac_token(token: str) -> str:
    digest = hmac_campo("token", token or "")
    return PREFIJO_HMAC + (digest or "")


def redactar_pii(texto: str | None) -> str:
    """Quita PII reconocible de logs y mensajes: correos, teléfonos/documentos y valores clave."""
    if not texto:
        return ""
    salida = str(texto)
    salida = re.sub(
        r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", "***@***", salida
    )
    salida = re.sub(
        r"(?<![0-9A-Za-z])(?:\+?\d[\d\s().-]{5,}\d)(?![0-9A-Za-z])", "***", salida
    )
    # Valores etiquetados que suelen contener nombres, usuarios o textos libres.
    claves = (
        "usuario|username|residente|destinatario|nombre|nombres|apellidos|celular|email|"
        "cedula|documento|por|admin|destino|padrino|acompanante|editor|invitado|"
        "ninos|grupo|padre|nombre_tercero|descripcion|ip|peer|adulto|con"
    )

    def _seudonimo(match):
        valor = match.group(2).strip("\"'")
        if valor.startswith("pii:"):
            return match.group(0)
        digest = hmac_campo("log", valor) or ""
        return f"{match.group(1)}=pii:{digest[:12]}"

    salida = re.sub(
        rf"(?i)\b({claves})=(\"[^\"]*\"|'[^']*'|[^\n]*?)(?=\s+[a-zA-Z_][a-zA-Z0-9_]*=|$)",
        _seudonimo,
        salida,
    )
    salida = re.sub(r"(?i)\bcambios=.*$", "cambios=***", salida)
    return salida


class _HashComparator(TypeDecorator.Comparator):
    """Comparador que traduce igualdad a la columna HMAC ciega."""

    campo = "texto"
    hash_col = ""

    def _columna(self):
        return self.expr.table.c[self.hash_col]

    def __eq__(self, other):
        if other is None:
            return self.expr.is_(None)
        if isinstance(other, str):
            digest = hmac_campo(self.campo, other)
            if digest is None:
                return false()
            return self._columna() == digest
        return self.expr == other

    def __ne__(self, other):
        if other is None:
            return self.expr.isnot(None)
        if isinstance(other, str):
            digest = hmac_campo(self.campo, other)
            if digest is None:
                return self.expr.isnot(None)
            return self._columna() != digest
        return self.expr != other

    def in_(self, other):
        try:
            valores = list(other)
        except TypeError:
            return self.expr.in_(other)
        hashes = [hmac_campo(self.campo, v) for v in valores if isinstance(v, str)]
        hashes = [h for h in hashes if h]
        if not hashes:
            return false()
        return self._columna().in_(hashes)

    def notin_(self, other):
        try:
            valores = list(other)
        except TypeError:
            return self.expr.notin_(other)
        hashes = [hmac_campo(self.campo, v) for v in valores if isinstance(v, str)]
        hashes = [h for h in hashes if h]
        if not hashes:
            return true()
        return self._columna().notin_(hashes)


class PiiText(TypeDecorator):
    """Columna TEXT cifrada de forma reversible con ``enc:v1:``."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, str) and value.startswith(PREFIJO_CIFRADO):
            return value
        return cifrar_texto(value)

    def process_result_value(self, value, dialect):
        return descifrar_texto(value)


class PiiBinary(TypeDecorator):
    """Columna binaria cifrada de forma reversible con ``enc:v1:``."""

    impl = LargeBinary
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return cifrar_bytes(value)

    def process_result_value(self, value, dialect):
        return descifrar_bytes(value)


def _tipo_con_hash(nombre: str, campo: str, hash_col: str) -> type[PiiText]:
    class Comparador(_HashComparator):
        pass

    Comparador.campo = campo
    Comparador.hash_col = hash_col
    Comparador.__name__ = f"Comparador{nombre}"

    class Tipo(PiiText):
        comparator_factory = Comparador
        cache_ok = True

    Tipo.__name__ = f"Pii{nombre}"
    return Tipo


PiiUsername = _tipo_con_hash("Username", "username", "username_hash")
PiiEmail = _tipo_con_hash("Email", "email", "email_hash")
PiiCelular = _tipo_con_hash("Celular", "celular", "celular_hash")
PiiNombres = _tipo_con_hash("Nombres", "nombre", "nombres_hash")
PiiApellidos = _tipo_con_hash("Apellidos", "apellidos", "apellidos_hash")
PiiVisitanteNombre = _tipo_con_hash("VisitanteNombre", "nombre", "visitor_name_hash")
PiiVisitanteCelular = _tipo_con_hash("VisitanteCelular", "celular", "visitor_celular_hash")
PiiDocumento = _tipo_con_hash("Documento", "documento", "id_number_hash")
PiiDescripcion = _tipo_con_hash("Descripcion", "description", "description_hash")
PiiNombreTercero = _tipo_con_hash("NombreTercero", "nombre", "nombre_tercero_hash")
PiiTerceroCelular = _tipo_con_hash("TerceroCelular", "celular", "tercero_celular_hash")
PiiCedulaTercero = _tipo_con_hash("CedulaTercero", "documento", "cedula_tercero_hash")
PiiMenorNombre = _tipo_con_hash("MenorNombre", "nombre", "menor_nombre_hash")
PiiInvitadoNombre = _tipo_con_hash("InvitadoNombre", "nombre", "invitado_nombre_hash")


def normalizar_busqueda(texto: str | None) -> str:
    """Normaliza para búsquedas en memoria igual que la búsqueda antigua sin acentos."""
    return _normalizar_texto(texto or "")


def coincide_tokens(valores: list[str | None], tokens: list[str]) -> bool:
    """True si cada token aparece en al menos uno de los valores (AND entre tokens)."""
    campos = [normalizar_busqueda(v) for v in valores if v]
    for token in tokens:
        buscado = normalizar_busqueda(token)
        if not buscado:
            continue
        if not any(buscado in campo for campo in campos):
            return False
    return True


def contiene_token(valor: str | None, token: str) -> bool:
    return normalizar_busqueda(token) in normalizar_busqueda(valor)
