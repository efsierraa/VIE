"""Almacenamiento de objetos compatible con S3/R2 sobre httpx con AWS SigV4 (#467).

Separa binarios (`Package.photo`, `DocumentEvidencePhoto.image`, `MarcaLogo.imagen`)
de PostgreSQL sin añadir `boto3` ni dependencias transitivas nuevas:
- `VIE_STORAGE_BACKEND=db` (por defecto): guarda binarios en base de datos,
  100 % retrocompatible con despliegues single-node.
- `VIE_STORAGE_BACKEND=s3`: sube binarios a un bucket S3/Cloudflare R2/MinIO
  mediante AWS SigV4 sobre `httpx` (`follow_redirects=False`, SHA-256 real del
  cuerpo) y guarda `storage_key` en la fila correspondiente.

Reglas de seguridad innegociables:
1. **PII siempre cifrada antes de subir:** `Package.photo` (`enc:v1:`) y
   `DocumentEvidencePhoto.image` (token Fernet `gAAAAA...`) pasan por un guard
   en runtime que rechaza explícitamente magic bytes de imagen en claro.
2. **Lectura dual:** si `storage_key` está presente se lee del objeto remoto;
   si no, se lee la columna `bytea` de la base de datos.
3. **Borrado transaccional reintentable:** los borrados de objetos se encolan
   en `storage_delete_queue` dentro de la misma transacción SQL y se procesan
   con reintentos en el mantenimiento periódico (nunca se pierde una clave PII
   por un fallo transitorio de red).
4. **CDN solo para logos públicos/marca:** `VIE_STORAGE_CDN_URL` nunca se usa
   para PII y se valida como origen HTTPS estricto antes de incluirse en CSP.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable
from urllib.parse import quote, urlparse

import httpx
from sqlalchemy.orm import Session

from app import pii
from app.utils import en_produccion, utcnow

_log = logging.getLogger("vie")

_KEY_SEGURA_RE = re.compile(r"^(?:[a-z0-9_-]{1,40}/)?(?:pkg|doc|logo)/[a-zA-Z0-9/_.-]{3,210}$")
_ORIGEN_HTTPS_RE = re.compile(r"^https://[a-zA-Z0-9.-]+(?::[0-9]{1,5})?$")
_MAGIC_IMAGENES = (
    b"\xff\xd8\xff",  # JPEG
    b"\x89PNG\r\n\x1a\n",  # PNG
    b"RIFF",  # WebP / AVI
    b"GIF87a",
    b"GIF89a",
    b"BM",
)

_cliente_http_inyectado: Any = None


class AlmacenamientoError(RuntimeError):
    """Error al leer, escribir o borrar un objeto en el almacén externo."""


class AlmacenamientoPiiEnClaroError(AlmacenamientoError):
    """Se intentó subir PII sin cifrar (o con cabecera de imagen en claro)."""


def _backend_entorno(env=None) -> str:
    fuente = os.environ if env is None else env
    valor = str(fuente.get("VIE_STORAGE_BACKEND", "db")).strip().lower()
    return "s3" if valor == "s3" else "db"


def _timeout_seg_entorno(env=None) -> float:
    fuente = os.environ if env is None else env
    try:
        ms = int(str(fuente.get("VIE_S3_TIMEOUT_MS", "5000")).strip())
    except (TypeError, ValueError):
        ms = 5000
    return max(500, min(30_000, ms)) / 1000.0


def _prefijo_entorno(env=None) -> str:
    fuente = os.environ if env is None else env
    bruto = str(fuente.get("VIE_S3_PREFIX", "")).strip().strip("/")
    if not bruto:
        return ""
    if not re.fullmatch(r"[a-z0-9_-]{1,40}", bruto):
        raise ValueError("VIE_S3_PREFIX solo admite letras minúsculas, dígitos, '_' y '-' (máx 40)")
    return bruto


def origen_cdn_logos(env=None) -> str:
    """Origen HTTPS validado de `VIE_STORAGE_CDN_URL` (solo logos) o cadena vacía."""
    fuente = os.environ if env is None else env
    valor = str(fuente.get("VIE_STORAGE_CDN_URL", "")).strip().rstrip("/")
    if not valor:
        return ""
    if not _ORIGEN_HTTPS_RE.fullmatch(valor):
        return ""
    return valor


def usa_storage_s3(env=None) -> bool:
    """True cuando las escrituras nuevas deben enviarse a S3/R2."""
    return _backend_entorno(env) == "s3"


def s3_configurado(env=None) -> bool:
    """True cuando las credenciales mínimas de S3/R2 están presentes (permite lectura dual)."""
    fuente = os.environ if env is None else env
    return bool(
        str(fuente.get("VIE_S3_ENDPOINT", "")).strip()
        and str(fuente.get("VIE_S3_BUCKET", "")).strip()
        and str(fuente.get("VIE_S3_ACCESS_KEY_ID", "")).strip()
        and str(fuente.get("VIE_S3_SECRET_ACCESS_KEY", "")).strip()
    )


def validar_configuracion_storage(env=None) -> None:
    """Valida variables de almacenamiento al arrancar (TLS en producción, CDN y prefijo)."""
    fuente = os.environ if env is None else env
    cdn_bruto = str(fuente.get("VIE_STORAGE_CDN_URL", "")).strip().rstrip("/")
    if cdn_bruto and not _ORIGEN_HTTPS_RE.fullmatch(cdn_bruto):
        raise RuntimeError(
            "VIE_STORAGE_CDN_URL debe ser un origen HTTPS puro sin rutas ni espacios "
            "(ej. https://cdn.ejemplo.com)."
        )
    if str(fuente.get("VIE_S3_PREFIX", "")).strip():
        _prefijo_entorno(fuente)
    if not usa_storage_s3(fuente) and not s3_configurado(fuente):
        return
    if usa_storage_s3(fuente) and not s3_configurado(fuente):
        raise RuntimeError(
            "VIE_STORAGE_BACKEND=s3 exige definir VIE_S3_ENDPOINT, VIE_S3_BUCKET, "
            "VIE_S3_ACCESS_KEY_ID y VIE_S3_SECRET_ACCESS_KEY."
        )
    endpoint = str(fuente.get("VIE_S3_ENDPOINT", "")).strip()
    parsed = urlparse(endpoint)
    esquema = (parsed.scheme or "").lower()
    if (
        esquema not in ("https", "http")
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path.strip("/")
    ):
        raise RuntimeError(
            "VIE_S3_ENDPOINT debe ser un origen http(s) puro sin credenciales, ruta, query ni fragmento."
        )
    if en_produccion(fuente) and esquema != "https":
        raise RuntimeError("En producción VIE_S3_ENDPOINT debe usar HTTPS.")
    _log.info(
        "almacenamiento_configurado backend=%s endpoint=%s bucket=%s cdn=%s",
        _backend_entorno(fuente),
        f"{esquema}://{parsed.netloc}",
        str(fuente.get("VIE_S3_BUCKET", "")).strip(),
        bool(origen_cdn_logos(fuente)),
    )


def configurar_cliente_http_pruebas(cliente: Any | None) -> None:
    """Inyecta un cliente/transporte httpx en pruebas (None restaura el por defecto)."""
    global _cliente_http_inyectado
    _cliente_http_inyectado = cliente


def validar_storage_key(clave: str) -> str:
    """Verifica que una `storage_key` sea segura (sin `..`, sin `/` inicial, prefijo válido)."""
    texto = (clave or "").strip()
    if not texto or len(texto) > 255 or ".." in texto or "\\" in texto:
        raise AlmacenamientoError("Clave de almacenamiento inválida")
    if not _KEY_SEGURA_RE.fullmatch(texto):
        raise AlmacenamientoError("Clave de almacenamiento fuera de formato")
    return texto


def _con_prefijo(ruta: str, env=None) -> str:
    pref = _prefijo_entorno(env)
    return validar_storage_key(f"{pref}/{ruta}" if pref else ruta)


def clave_foto_paquete(conjunto_id: int, pkg_uuid: str, env=None) -> str:
    return _con_prefijo(f"pkg/{int(conjunto_id)}/{pkg_uuid}.enc", env)


def clave_foto_documento(
    conjunto_id: int,
    entity_type: str,
    entity_uuid: str,
    env=None,
    *,
    version: str | None = None,
) -> str:
    if entity_type not in ("visita", "paquete"):
        raise AlmacenamientoError("Tipo de entidad inválido para foto de documento")
    sufijo = version if version is not None else secrets.token_hex(4)
    return _con_prefijo(
        f"doc/{int(conjunto_id)}/{entity_type}/{entity_uuid}-{sufijo}.enc", env
    )


def clave_logo(
    *,
    organization_id: int | None = None,
    conjunto_id: int | None = None,
    sha256: str,
    env=None,
) -> str:
    if (organization_id is None) == (conjunto_id is None):
        raise AlmacenamientoError("Ámbito de logo inválido")
    if organization_id is not None:
        return _con_prefijo(f"logo/org/{int(organization_id)}/{sha256}.png", env)
    return _con_prefijo(f"logo/conj/{int(conjunto_id)}/{sha256}.png", env)


def verificar_cifrado_pii_obligatorio(datos: bytes, *, tipo: str) -> None:
    """Bloquea en runtime cualquier intento de subir imágenes o PII en claro a S3."""
    if not datos or not isinstance(datos, (bytes, bytearray)):
        raise AlmacenamientoPiiEnClaroError("El contenido PII cifrado está vacío")
    crudo = bytes(datos)
    for firma in _MAGIC_IMAGENES:
        if crudo.startswith(firma):
            raise AlmacenamientoPiiEnClaroError(
                f"Bloqueado intento de subir imagen en claro en ruta PII ({tipo})"
            )
    if tipo == "pkg":
        if not crudo.startswith(b"enc:v1:"):
            raise AlmacenamientoPiiEnClaroError(
                "Package.photo debe cifrarse con pii.cifrar_bytes (enc:v1:) antes de subir"
            )
    elif tipo == "doc":
        if not crudo.startswith(b"gAAAAA"):
            raise AlmacenamientoPiiEnClaroError(
                "DocumentEvidencePhoto debe cifrarse con Fernet antes de subir"
            )
    else:
        raise AlmacenamientoPiiEnClaroError(f"Tipo PII desconocido: {tipo}")


# --- AWS Signature Version 4 (path-style, SHA-256 real del payload) ---


def _hmac_sha256(clave: bytes, mensaje: str) -> bytes:
    return hmac.new(clave, mensaje.encode("utf-8"), hashlib.sha256).digest()


def _clave_firma_sigv4(secret_key: str, fecha_ymd: str, region: str, servicio: str = "s3") -> bytes:
    k_date = _hmac_sha256(f"AWS4{secret_key}".encode("utf-8"), fecha_ymd)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, servicio)
    return _hmac_sha256(k_service, "aws4_request")


def firmar_sigv4(
    *,
    method: str,
    url: str,
    payload: bytes = b"",
    access_key: str,
    secret_key: str,
    region: str = "auto",
    servicio: str = "s3",
    cabeceras_extra: dict[str, str] | None = None,
    ahora: datetime | None = None,
) -> dict[str, str]:
    """Genera las cabeceras de firma AWS SigV4 con SHA-256 real del payload."""
    momento = (ahora or datetime.now(timezone.utc)).astimezone(timezone.utc)
    amz_date = momento.strftime("%Y%m%dT%H%M%SZ")
    fecha_ymd = momento.strftime("%Y%m%d")

    parsed = urlparse(url)
    host = parsed.netloc
    canonical_uri = quote(parsed.path or "/", safe="/-_.~")

    # Canonical query string ordenada por clave y valor (RFC 3986).
    pares_query: list[tuple[str, str]] = []
    if parsed.query:
        for trozo in parsed.query.split("&"):
            if not trozo:
                continue
            if "=" in trozo:
                k, v = trozo.split("=", 1)
            else:
                k, v = trozo, ""
            pares_query.append((quote(k, safe="-_.~"), quote(v, safe="-_.~")))
        pares_query.sort()
    canonical_querystring = "&".join(f"{k}={v}" for k, v in pares_query)

    payload_hash = hashlib.sha256(payload).hexdigest()
    cabeceras_canon: dict[str, str] = {
        "host": host,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }
    if cabeceras_extra:
        for k, v in cabeceras_extra.items():
            clave_l = k.strip().lower()
            if clave_l in ("content-type", "cache-control") or clave_l.startswith("x-amz-"):
                cabeceras_canon[clave_l] = " ".join(str(v).strip().split())

    ordenadas = sorted(cabeceras_canon.items())
    canonical_headers = "".join(f"{k}:{v}\n" for k, v in ordenadas)
    signed_headers = ";".join(k for k, _ in ordenadas)

    canonical_request = "\n".join(
        [
            method.upper(),
            canonical_uri,
            canonical_querystring,
            canonical_headers,
            signed_headers,
            payload_hash,
        ]
    )
    scope = f"{fecha_ymd}/{region}/{servicio}/aws4_request"
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )
    clave_firma = _clave_firma_sigv4(secret_key, fecha_ymd, region, servicio)
    firma = hmac.new(clave_firma, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    cabeceras_salida = {
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
        "Authorization": (
            f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={firma}"
        ),
    }
    if cabeceras_extra:
        cabeceras_salida.update(cabeceras_extra)
    return cabeceras_salida


def _datos_s3(env=None) -> tuple[str, str, str, str, str, float]:
    fuente = os.environ if env is None else env
    endpoint = str(fuente.get("VIE_S3_ENDPOINT", "")).strip().rstrip("/")
    bucket = str(fuente.get("VIE_S3_BUCKET", "")).strip().strip("/")
    region = str(fuente.get("VIE_S3_REGION", "auto")).strip() or "auto"
    access_key = str(fuente.get("VIE_S3_ACCESS_KEY_ID", "")).strip()
    secret_key = str(fuente.get("VIE_S3_SECRET_ACCESS_KEY", "")).strip()
    if not (endpoint and bucket and access_key and secret_key):
        raise AlmacenamientoError("Almacenamiento S3/R2 no configurado completamente")
    return endpoint, bucket, region, access_key, secret_key, _timeout_seg_entorno(fuente)


def _url_objeto(endpoint: str, bucket: str, storage_key: str) -> str:
    clave = validar_storage_key(storage_key)
    return f"{endpoint}/{bucket}/{clave}"


def _ejecutar_s3(
    method: str,
    storage_key: str,
    *,
    payload: bytes = b"",
    cabeceras_extra: dict[str, str] | None = None,
    env=None,
) -> httpx.Response:
    endpoint, bucket, region, access_key, secret_key, timeout_seg = _datos_s3(env)
    url = _url_objeto(endpoint, bucket, storage_key)
    headers = firmar_sigv4(
        method=method,
        url=url,
        payload=payload,
        access_key=access_key,
        secret_key=secret_key,
        region=region,
        cabeceras_extra=cabeceras_extra,
    )
    if _cliente_http_inyectado is not None:
        return _cliente_http_inyectado.request(
            method, url, content=payload if payload else None, headers=headers
        )
    with httpx.Client(follow_redirects=False, timeout=timeout_seg) as cliente:
        return cliente.request(
            method, url, content=payload if payload else None, headers=headers
        )


def subir_objeto(
    storage_key: str,
    datos: bytes,
    *,
    content_type: str = "application/octet-stream",
    cache_control: str | None = None,
    env=None,
) -> str:
    clave = validar_storage_key(storage_key)
    extras = {"Content-Type": content_type}
    if cache_control:
        extras["Cache-Control"] = cache_control
    try:
        resp = _ejecutar_s3("PUT", clave, payload=datos, cabeceras_extra=extras, env=env)
    except httpx.HTTPError as exc:
        raise AlmacenamientoError(f"Error de red subiendo objeto: {type(exc).__name__}") from exc
    if resp.status_code not in (200, 201, 204):
        raise AlmacenamientoError(f"Error S3 PUT status={resp.status_code}")
    return clave


def descargar_objeto(storage_key: str, *, env=None) -> bytes | None:
    clave = validar_storage_key(storage_key)
    try:
        resp = _ejecutar_s3("GET", clave, env=env)
    except httpx.HTTPError as exc:
        raise AlmacenamientoError(f"Error de red leyendo objeto: {type(exc).__name__}") from exc
    if resp.status_code == 404:
        return None
    if resp.status_code != 200:
        raise AlmacenamientoError(f"Error S3 GET status={resp.status_code}")
    return resp.content


def borrar_objeto(storage_key: str, *, env=None) -> bool:
    clave = validar_storage_key(storage_key)
    try:
        resp = _ejecutar_s3("DELETE", clave, env=env)
    except httpx.HTTPError as exc:
        raise AlmacenamientoError(f"Error de red borrando objeto: {type(exc).__name__}") from exc
    if resp.status_code in (200, 204, 404):
        return True
    raise AlmacenamientoError(f"Error S3 DELETE status={resp.status_code}")


# --- Helpers de alto nivel con lectura dual y cifrado PII verificado ---


def guardar_foto_paquete(
    conjunto_id: int, pkg_uuid: str, foto_claro: bytes | None, *, env=None
) -> tuple[bytes | None, str | None]:
    """Guarda foto de paquete en BD o en S3 (cifrada previamente con `pii.cifrar_bytes`)."""
    if not foto_claro:
        return None, None
    if not usa_storage_s3(env):
        return bytes(foto_claro), None
    cifrada = pii.cifrar_bytes(bytes(foto_claro))
    verificar_cifrado_pii_obligatorio(cifrada, tipo="pkg")
    clave = clave_foto_paquete(conjunto_id, pkg_uuid, env)
    subir_objeto(clave, cifrada, content_type="application/octet-stream", env=env)
    return None, clave


def leer_foto_paquete_por_clave(
    clave_s3: str | None, foto_bd: bytes | None, *, env=None
) -> bytes | None:
    """Lectura dual de foto de paquete a partir de `(photo_storage_key, photo)`."""
    if clave_s3:
        cifrada = descargar_objeto(clave_s3, env=env)
        if cifrada:
            verificar_cifrado_pii_obligatorio(cifrada, tipo="pkg")
            return pii.descifrar_bytes(cifrada)
    if isinstance(foto_bd, (bytes, bytearray)) and foto_bd:
        return bytes(foto_bd)
    return None


def leer_foto_paquete(pkg, *, env=None) -> bytes | None:
    """Lectura dual de foto de paquete: `photo_storage_key` → fallback `pkg.photo`.

    Comprueba también en lectura que el objeto remoto comience por `enc:v1:`
    para impedir servir PII en claro por un error de configuración del bucket.
    """
    return leer_foto_paquete_por_clave(
        getattr(pkg, "photo_storage_key", None),
        getattr(pkg, "photo", None),
        env=env,
    )


def guardar_foto_documento(
    conjunto_id: int,
    entity_type: str,
    entity_uuid: str,
    foto_fernet: bytes,
    *,
    env=None,
) -> tuple[bytes, str | None]:
    """Guarda foto de documento ya cifrada con Fernet en BD o en S3.

    En modo S3 devuelve `b""` para la columna `image` (0 bytes, compatible con
    esquemas SQLite legados donde `image` tiene `NOT NULL`) y la `storage_key`.
    """
    verificar_cifrado_pii_obligatorio(foto_fernet, tipo="doc")
    if not usa_storage_s3(env):
        return bytes(foto_fernet), None
    clave = clave_foto_documento(conjunto_id, entity_type, entity_uuid, env)
    subir_objeto(clave, bytes(foto_fernet), content_type="application/octet-stream", env=env)
    return b"", clave


def leer_foto_documento_cifrada(fila, *, env=None) -> bytes | None:
    """Lectura dual del blob Fernet de documento: `storage_key` → fallback `fila.image`.

    Valida también en lectura que el objeto remoto sea un token Fernet cifrado
    (nunca una imagen en claro) y cae a `fila.image` si S3 devuelve 404.
    """
    clave = getattr(fila, "storage_key", None)
    if clave:
        cifrada = descargar_objeto(clave, env=env)
        if cifrada:
            verificar_cifrado_pii_obligatorio(cifrada, tipo="doc")
            return cifrada
    img = getattr(fila, "image", None)
    if isinstance(img, (bytes, bytearray)) and img:
        return bytes(img)
    return None


def guardar_logo(
    *,
    organization_id: int | None = None,
    conjunto_id: int | None = None,
    sha256: str,
    png_bytes: bytes,
    env=None,
) -> tuple[bytes, str | None]:
    """Guarda logo PNG en BD o en S3 (no-PII, cacheable por hash inmutable)."""
    if not usa_storage_s3(env):
        return bytes(png_bytes), None
    clave = clave_logo(
        organization_id=organization_id,
        conjunto_id=conjunto_id,
        sha256=sha256,
        env=env,
    )
    subir_objeto(
        clave,
        bytes(png_bytes),
        content_type="image/png",
        cache_control="public, max-age=31536000, immutable",
        env=env,
    )
    return b"", clave


def leer_logo(storage_key: str | None, imagen_db: bytes | None, *, env=None) -> bytes | None:
    """Lectura dual de logo PNG: `storage_key` → fallback `imagen_db`."""
    if storage_key:
        return descargar_objeto(storage_key, env=env)
    if isinstance(imagen_db, (bytes, bytearray)) and imagen_db:
        return bytes(imagen_db)
    return None


# --- Cola transaccional de borrado en S3 (tombstone/outbox) ---


def encolar_borrado_storage(db: Session, claves: Iterable[str | None]) -> int:
    """Registra claves S3 a borrar dentro de la transacción actual de BD."""
    from app.models import StorageDeleteQueue

    unicas: list[str] = []
    vistas: set[str] = set()
    for c in claves:
        if not c:
            continue
        texto = str(c).strip()
        if not texto or texto in vistas:
            continue
        try:
            valida = validar_storage_key(texto)
        except AlmacenamientoError:
            continue
        vistas.add(valida)
        unicas.append(valida)
    if not unicas:
        return 0
    ahora = utcnow()
    for clave in unicas:
        db.add(
            StorageDeleteQueue(
                storage_key=clave,
                intentos=0,
                creado_at=ahora,
                proximo_intento_at=ahora,
            )
        )
    return len(unicas)


def procesar_cola_borrado_storage(db: Session, *, limite: int = 200, env=None) -> int:
    """Procesa borrados pendientes en S3 con backoff exponencial en caso de fallo."""
    from app.models import StorageDeleteQueue

    if not s3_configurado(env) and _cliente_http_inyectado is None:
        return 0
    ahora = utcnow()
    pendientes = (
        db.query(StorageDeleteQueue)
        .filter(StorageDeleteQueue.proximo_intento_at <= ahora)
        .order_by(StorageDeleteQueue.id)
        .limit(limite)
        .all()
    )
    if not pendientes:
        return 0
    borrados = 0
    for item in pendientes:
        try:
            validar_storage_key(item.storage_key)
        except AlmacenamientoError:
            _log.warning("storage_delete_clave_invalida_descartada id=%s", item.id)
            db.delete(item)
            db.commit()
            continue
        error = None
        try:
            borrar_objeto(item.storage_key, env=env)
        except (AlmacenamientoError, httpx.HTTPError) as exc:
            error = exc
        if error is None:
            db.delete(item)
            db.commit()
            borrados += 1
            continue
        item.intentos = int(item.intentos or 0) + 1
        item.ultimo_error = f"{type(error).__name__}: {str(error)}"[:200]
        espera_seg = min(24 * 3600, 60 * (2 ** min(item.intentos, 12)))
        item.proximo_intento_at = ahora + timedelta(seconds=espera_seg)
        db.commit()
        _log.warning(
            "storage_delete_reintento id=%s intentos=%s tipo=%s",
            item.id,
            item.intentos,
            type(error).__name__,
        )
    if borrados:
        _log.info("storage_objetos_purgados=%s", borrados)
    return borrados
