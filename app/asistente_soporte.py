"""Asistente de soporte basado en la wiki de GitHub de VIE.

La fuente única es la wiki real (`VIE.wiki.git`) o un directorio inyectable
`VIE_WIKI_DIR` (pruebas y operación local). No se usa `docs/wiki/` de forma
implícita en producción: si `VIE_WIKI_DIR` no está definido, se clona o
actualiza el repositorio git de la wiki en una caché local con TTL corto.

El modelo se invoca por HTTP con un endpoint compatible con OpenAI Chat
Completions (OpenCode Go por defecto). Solo se le envía la pregunta del usuario
y extractos de páginas de la wiki; nunca datos privados de residentes, visitas,
paquetes o cuentas.
"""

from __future__ import annotations

import base64
import binascii
import getpass
import hashlib
import io
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import unicodedata
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
try:
    import msvcrt
except ImportError:  # Linux/macOS
    msvcrt = None

import httpx
from PIL import Image, UnidentifiedImageError
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app import asistente_conjunto, asistente_presupuesto, i18n, integraciones
from app.database import SessionLocal
from app.models import AsistenteConfig, AsistenteUsoDiario, AsistenteUsoEvento
from app.utils import en_produccion, utcnow

log = logging.getLogger("vie")

WIKI_URL_BASE = "https://github.com/mapacho314/VIE/wiki"
WIKI_REMOTO_DEFECTO = "https://github.com/mapacho314/VIE.wiki.git"
WIKI_RAMA_DEFECTO = "master"
AGENTE_URL_DEFECTO = "https://opencode.ai/inference/go/openai/v1"
AGENTE_MODELO_DEFECTO = "deepseek-v4.1-flash"

# Límites documentados en docs/asistente-soporte.md.
MAX_PREGUNTA = 500
MAX_EXTRACTOS = 5
MAX_CHARS_EXTRACTO = 1800
MAX_CHARS_RESPUESTA = 4000
MAX_SLUGS = 8
MAX_LIMITE_DIARIO = 1_000_000
MAX_API_KEY = 500
MAX_FOTOS = 3
MAX_BYTES_FOTO = 2 * 1024 * 1024
MAX_BYTES_FOTOS = 6 * 1024 * 1024
MAX_PIXELES_FOTO = 12_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELES_FOTO
MAX_BYTES_MODELO = 200_000
MAX_CHARS_MODELO = 50_000
MIMES_FOTO = {
    "image/jpeg": ("JPEG", ".jpg"),
    "image/png": ("PNG", ".png"),
    "image/webp": ("WEBP", ".webp"),
}
_MIME_FOTO_RE = re.compile(r"^data:(image/(?:jpeg|png|webp));base64$", re.IGNORECASE)
_URL_WIKI_PREFIJO = WIKI_URL_BASE.rstrip("/") + "/"
_URL_HTTP_RE = re.compile(r"https?://[^\s<>\"'\]]+", re.IGNORECASE)
_MD_ENLACE_RE = re.compile(r"\[[^\]]*\]\(((?:[^()]|\([^)]*\))*)\)")
_MD_REF_RE = re.compile(r"\[[^\]]*\]\s*\[[^\]]*\]|^\s*\[[^\]]+\]:\s*\S+", re.MULTILINE)
_MD_IMAGEN_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_ARCHIVO_IMAGEN_RE = re.compile(
    r"^(?!.*\.\.)[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.(?:png|jpe?g|webp)$",
    re.IGNORECASE,
)
MAX_IMAGENES_RESPUESTA = 3
MAX_BYTES_IMAGEN_WIKI = 4 * 1024 * 1024


def _limpiar_destino_url(destino: str) -> str:
    """Quita puntuación final sin partir paréntesis balanceados de un slug."""
    limpio = destino.rstrip(".,;:!?")
    while limpio.endswith(")") and limpio.count(")") > limpio.count("("):
        limpio = limpio[:-1]
    return limpio


_ERRORES_IMAGEN = (
    UnidentifiedImageError,
    OSError,
    ValueError,
    SyntaxError,
    getattr(Image, "DecompressionBombError", OSError),
)
TTL_WIKI_SEGUNDOS = 60.0
TIMEOUT_GIT_SEGUNDOS = 20
TIMEOUT_MODELO_SEGUNDOS = 60
ID_CONFIG = 1

SIN_CAMBIOS = object()


def _idioma(idioma: str | None = None) -> str:
    """Idioma explícito o el activo del request; nunca queda fuera de los idiomas soportados."""
    if idioma is None:
        return i18n.idioma_contexto()
    return i18n.normalizar_idioma(idioma)


def texto_sin_cobertura(idioma: str | None = None) -> str:
    return i18n.traducir(_idioma(idioma), "asistente.no_cobertura")


def texto_sin_disponibilidad(idioma: str | None = None) -> str:
    return i18n.traducir(_idioma(idioma), "asistente.sin_disponibilidad")


@dataclass(frozen=True)
class FotoAsistente:
    nombre: str
    mime: str
    size: int
    data_url: str


def _nombre_foto(valor, indice: int, extension: str) -> str:
    nombre = re.sub(r"[\x00-\x1f\x7f/\\]+", "_", str(valor or "")).strip()[-120:]
    if not nombre:
        return f"foto-{indice}{extension}"
    base = re.sub(r"\.(?i:jpe?g|png|webp)$", "", nombre)
    return (base or f"foto-{indice}") + extension


def procesar_fotos(
    fotos, *, idioma: str | None = None
) -> tuple[list[FotoAsistente], tuple[str, dict] | None]:
    """Valida y normaliza fotos JPEG/PNG/WebP sin escribirlas a disco.

    Devuelve `(fotos, error)`; el error es una clave i18n y sus parámetros.
    Re-codifica con Pillow para verificar el contenido real y quitar metadatos.
    """
    if fotos is None:
        return [], None
    if not isinstance(fotos, list):
        return [], ("asistente.fotos_tipo", {})
    if len(fotos) > MAX_FOTOS:
        return [], ("asistente.fotos_maximo", {"max": MAX_FOTOS})
    resultado: list[FotoAsistente] = []
    total_crudo = 0
    total_salida = 0
    max_mb = max(1, MAX_BYTES_FOTO // (1024 * 1024))
    total_mb = max(1, MAX_BYTES_FOTOS // (1024 * 1024))
    for indice, item in enumerate(fotos, 1):
        if isinstance(item, dict):
            data_url = item.get("data_url")
            nombre = item.get("nombre")
        elif isinstance(item, str):
            data_url = item
            nombre = None
        else:
            return [], ("asistente.fotos_tipo", {})
        if not isinstance(data_url, str):
            return [], ("asistente.fotos_tipo", {})
        cabecera, separador, b64 = data_url.partition(",")
        coincidencia = _MIME_FOTO_RE.fullmatch(cabecera.strip()) if separador else None
        if coincidencia is None or not b64:
            return [], ("asistente.fotos_tipo", {})
        mime = coincidencia.group(1).lower()
        formato_esperado, extension = MIMES_FOTO[mime]
        if len(b64) > ((MAX_BYTES_FOTO + 2) // 3) * 4 + 4:
            return [], ("asistente.fotos_tamano", {"max_mb": max_mb})
        try:
            crudo = base64.b64decode(b64, validate=True)
        except (binascii.Error, ValueError):
            return [], ("asistente.fotos_invalida", {})
        if not crudo:
            return [], ("asistente.fotos_invalida", {})
        if len(crudo) > MAX_BYTES_FOTO:
            return [], ("asistente.fotos_tamano", {"max_mb": max_mb})
        total_crudo += len(crudo)
        if total_crudo > MAX_BYTES_FOTOS:
            return [], ("asistente.fotos_total", {"max_mb": total_mb})
        try:
            with Image.open(io.BytesIO(crudo)) as imagen:
                if imagen.format != formato_esperado:
                    return [], ("asistente.fotos_tipo", {})
                ancho, alto = imagen.size
                if ancho <= 0 or alto <= 0 or ancho * alto > MAX_PIXELES_FOTO:
                    return [], ("asistente.fotos_pixeles", {})
                imagen.verify()
            with Image.open(io.BytesIO(crudo)) as imagen:
                imagen.load()
                salida = io.BytesIO()
                if formato_esperado == "JPEG":
                    imagen.convert("RGB").save(salida, format="JPEG", quality=85)
                elif formato_esperado == "PNG":
                    imagen.save(salida, format="PNG")
                else:
                    if imagen.mode not in ("RGB", "RGBA"):
                        imagen = imagen.convert("RGBA" if "A" in imagen.getbands() else "RGB")
                    imagen.save(salida, format="WEBP", quality=85)
            datos_finales = salida.getvalue()
        except _ERRORES_IMAGEN:
            return [], ("asistente.fotos_invalida", {})
        if not datos_finales:
            return [], ("asistente.fotos_invalida", {})
        if len(datos_finales) > MAX_BYTES_FOTO:
            return [], ("asistente.fotos_tamano", {"max_mb": max_mb})
        total_salida += len(datos_finales)
        if total_salida > MAX_BYTES_FOTOS:
            return [], ("asistente.fotos_total", {"max_mb": total_mb})
        resultado.append(
            FotoAsistente(
                nombre=_nombre_foto(nombre, indice, extension),
                mime=mime,
                size=len(datos_finales),
                data_url=(
                    f"data:{mime};base64,"
                    + base64.b64encode(datos_finales).decode("ascii")
                ),
            )
        )
    return resultado, None


def idioma_de_pagina(pagina: "Pagina") -> str:
    """Las páginas `*-en.md` son inglés, `*-pt.md` portugués, `*-fr.md` francés y el resto español."""
    if pagina.slug.endswith("-en"):
        return "en"
    if pagina.slug.endswith("-pt"):
        return "pt"
    if pagina.slug.endswith("-fr"):
        return "fr"
    return "es"


def paginas_para_idioma(paginas: list["Pagina"], idioma: str | None = None) -> list["Pagina"]:
    """Filtra la wiki al idioma activo con fallback explícito.

    Si el idioma activo no tiene páginas propias, usa las páginas en español
    (idioma por defecto) y, si tampoco existen, cualquier página disponible.
    """
    objetivo = _idioma(idioma)
    preferidas = [pagina for pagina in paginas if idioma_de_pagina(pagina) == objetivo]
    if preferidas:
        return preferidas
    if objetivo != i18n.IDIOMA_POR_DEFECTO:
        base = [
            pagina
            for pagina in paginas
            if idioma_de_pagina(pagina) == i18n.IDIOMA_POR_DEFECTO
        ]
        if base:
            return base
    return list(paginas)


# Palabras vacías habituales en español, inglés, portugués y francés: no ayudan a recuperar páginas.
_PALABRAS_VACIAS = {
    "a", "al", "algo", "algun", "alguna", "algunas", "alguno", "algunos",
    "ante", "antes", "asi", "aun", "aunque", "bien", "cada", "casi", "como",
    "con", "cual", "cuales", "cuando", "cuanto", "de", "debe", "deben", "debo",
    "del", "desde", "donde", "dos", "el", "ella", "ellas", "ello", "ellos",
    "en", "entre", "era", "es", "esa", "esas", "ese", "eso", "esos", "esta",
    "estan", "estas", "este", "esto", "estos", "fue", "ha", "hace", "hacen",
    "hacer", "hago", "hasta", "hay", "la", "las", "le", "les", "lo", "los",
    "mas", "me", "mi", "mis", "muy", "no", "nos", "o", "otra", "otro", "para",
    "pero", "poco", "por", "porque", "puede", "pueden", "puedo", "que", "quien",
    "quienes", "se", "sea", "sin", "sino", "sobre", "su", "sus", "tambien",
    "te", "tiene", "tienen", "tengo", "todo", "todos", "tu", "tus", "un",
    "una", "unas", "uno", "unos", "y", "ya", "yo",
    "about", "after", "all", "also", "am", "an", "and", "any", "are", "as",
    "at", "be", "because", "before", "being", "between", "both", "but", "by",
    "can", "could", "did", "do", "does", "doing", "for", "from", "had", "has",
    "have", "he", "her", "here", "him", "his", "how", "i", "if", "in", "into",
    "is", "it", "its", "just", "me", "more", "most", "my", "no", "not", "of",
    "on", "or", "our", "out", "she", "should", "so", "some", "such", "than",
    "that", "the", "their", "them", "then", "there", "these", "they", "this",
    "those", "through", "to", "too", "under", "up", "very", "was", "we", "were",
    "what", "when", "where", "which", "while", "who", "why", "will", "with",
    "would", "you", "your",
    # Portugués (pt-BR), sin tildes tras `_normalizar`. Algunas palabras también
    # están en el bloque ES; se conservan las dos listas completas para que cada
    # idioma se pueda mantener por separado (el set deduplica).
    "ao", "aos", "aquela", "aquele", "aquilo", "as", "ate", "com", "como",
    "da", "das", "dela", "dele", "depois", "do", "dos", "ela", "elas", "ele",
    "eles", "em", "eram", "essa", "essas", "esse", "esses", "esta", "estao",
    "estas", "estes", "eu", "foi", "for", "foram", "ha", "isso", "isto", "ja",
    "la", "lhe", "lhes", "mas", "mesmo", "meu", "meus", "minha", "minhas",
    "muito", "na", "nao", "nas", "nem", "no", "nossa", "nossas", "nosso",
    "nossos", "num", "numa", "o", "os", "ou", "pela", "pelas", "pelo", "pelos",
    "pode", "podem", "por", "qual", "quais", "quando", "quem", "sem", "ser",
    "seu", "seus", "sua", "suas", "tambem", "te", "tem", "tendo", "tenho",
    "ter", "teu", "teus", "tua", "tuas", "um", "uma", "umas", "uns", "voce",
    "voces", "vos",
    # Francés (fr-CA), sin tildes ni acentos tras `_normalizar`. Se conserva la
    # lista completa del idioma aunque el set deduplique coincidencias.
    "au", "aux", "avec", "ce", "cela", "ces", "cet", "cette", "comme", "comment",
    "dans", "de", "des", "du", "elle", "elles", "en", "est", "et", "eux", "il",
    "ils", "je", "la", "le", "les", "leur", "leurs", "lui", "ma", "mais", "me",
    "mes", "moi", "mon", "ne", "nos", "notre", "nous", "on", "ou", "par", "pas",
    "peut", "peuvent", "pour", "pourquoi", "qu", "que", "quel", "quelle",
    "quelles", "quels", "qui", "sa", "sans", "se", "ses", "son", "sont", "sur",
    "ta", "te", "tes", "toi", "ton", "tu", "un", "une", "vos", "votre", "vous",
}


class AsistenteInvalido(ValueError):
    """Dato de entrada o de configuración inválido."""


class AsistenteDesactivado(RuntimeError):
    """El superadministrador apagó el asistente para toda la plataforma."""


class ModeloNoConfigurado(RuntimeError):
    """Falta la clave API del agente (guardada en el panel o en el entorno)."""


class ClavePropiaIlegible(RuntimeError):
    """La clave propia del conjunto no se puede descifrar con la clave actual."""


class CupoAgotado(RuntimeError):
    """Se alcanzó el límite diario global de solicitudes al modelo."""


class WikiNoDisponible(RuntimeError):
    """No se pudo leer la wiki y no hay una copia en caché utilizable."""


class ModeloError(RuntimeError):
    """El proveedor del modelo falló o devolvió una respuesta inválida."""


class LimiteAsistente(RuntimeError):
    """Un límite de usuario o presupuesto rechazó o demoró la solicitud (#265).

    Lleva el motivo estable, `Retry-After` y la allowance efectiva para que la
    API responda 429 sin dormir al worker ni llamar al modelo.
    """

    def __init__(
        self,
        *,
        estado_evento: str,
        motivo: str,
        retry_after: int | None,
        allowance_efectiva: int | None,
        clave_mensaje: str,
        parametros: dict | None = None,
        idioma: str | None = None,
    ):
        self.estado_evento = estado_evento
        self.motivo = motivo
        self.retry_after = retry_after
        self.allowance_efectiva = allowance_efectiva
        self.clave_mensaje = clave_mensaje
        self.parametros = parametros or {}
        super().__init__(
            i18n.traducir(_idioma(idioma), clave_mensaje, **self.parametros)
        )


@dataclass(frozen=True)
class ImagenWiki:
    archivo: str
    alt: str


def _imagenes_de_contenido(contenido: str) -> tuple[ImagenWiki, ...]:
    """Imágenes planas referenciadas por una página, sin rutas externas."""
    imagenes = []
    vistos = set()
    for alt, destino in _MD_IMAGEN_RE.findall(contenido or ""):
        archivo = destino.strip().strip("<>").split("#", 1)[0]
        if not _ARCHIVO_IMAGEN_RE.fullmatch(archivo) or archivo in vistos:
            continue
        vistos.add(archivo)
        alt_limpio = " ".join((alt or "").split())[:160] or archivo
        imagenes.append(ImagenWiki(archivo=archivo, alt=alt_limpio))
    return tuple(imagenes)


@dataclass(frozen=True)
class Pagina:
    slug: str
    titulo: str
    contenido: str
    url: str
    normalizado: str = field(init=False, repr=False, compare=False)
    titulo_normalizado: str = field(init=False, repr=False, compare=False)
    bloques: tuple[tuple[str, str], ...] = field(init=False, repr=False, compare=False)
    imagenes: tuple[ImagenWiki, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        object.__setattr__(self, "normalizado", _normalizar(self.contenido))
        object.__setattr__(
            self, "titulo_normalizado", _normalizar(f"{self.titulo} {self.slug}")
        )
        object.__setattr__(self, "imagenes", _imagenes_de_contenido(self.contenido))
        bloques = tuple(
            (bloque.strip(), _normalizar(bloque))
            for bloque in re.split(r"\n\s*\n", self.contenido.strip())
            if bloque.strip()
        )
        object.__setattr__(self, "bloques", bloques)


_cache_wiki: dict[str, tuple[float, tuple, list[Pagina]]] = {}
# `_WIKI_LOCK` protege la caché en memoria y la lectura/swap del directorio.
# `_WIKI_SYNC_LOCK` serializa la clonación remota sin bloquear a los lectores.
_WIKI_LOCK = threading.RLock()
_WIKI_SYNC_LOCK = threading.Lock()


def limpiar_cache_wiki() -> None:
    """Vacía la caché de páginas; las pruebas la usan tras cambiar la fuente."""
    with _WIKI_LOCK:
        _cache_wiki.clear()


# --- Fuente: wiki real ---


def _titulo_pagina(contenido: str, slug: str) -> str:
    for linea in contenido.splitlines():
        texto = linea.strip()
        if texto.startswith("# "):
            titulo = texto[2:].strip()
            if titulo:
                return titulo
    return slug.replace("-", " ").capitalize()


def _pagina_desde_archivo(archivo: Path) -> Pagina | None:
    if archivo.name.startswith("_"):
        return None
    slug = archivo.stem.strip()
    if not slug:
        return None
    try:
        contenido = archivo.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        log.warning("asistente_wiki_archivo_ilegible archivo=%s", archivo.name)
        return None
    return Pagina(
        slug=slug,
        titulo=_titulo_pagina(contenido, slug),
        contenido=contenido,
        url=f"{WIKI_URL_BASE}/{quote(slug, safe='-_.~')}",
    )


def _leer_directorio_wiki(directorio: Path) -> list[Pagina]:
    paginas = []
    for archivo in sorted(directorio.glob("*.md")):
        pagina = _pagina_desde_archivo(archivo)
        if pagina is not None:
            paginas.append(pagina)
    return paginas


def _firma_directorio(directorio: Path) -> tuple:
    firma = []
    for archivo in sorted(directorio.glob("*.md")):
        if archivo.name.startswith("_"):
            continue
        try:
            datos = archivo.stat()
        except OSError:
            continue
        firma.append((archivo.name, datos.st_mtime_ns, datos.st_size))
    return tuple(firma)


def _hay_paginas(directorio: Path) -> bool:
    if not directorio.is_dir():
        return False
    try:
        return any(
            archivo.is_file() and archivo.suffix == ".md" and not archivo.name.startswith("_")
            for archivo in directorio.iterdir()
        )
    except OSError:
        return False


def _directorio_cache_remoto() -> Path:
    configurado = (os.environ.get("VIE_WIKI_CACHE_DIR") or "").strip()
    if configurado:
        return Path(configurado)
    usuario = getpass.getuser() or str(os.getpid())
    sufijo = hashlib.sha256(usuario.encode("utf-8")).hexdigest()[:10]
    return Path(tempfile.gettempdir()) / f"vie-wiki-cache-{sufijo}"


def _directorio_wiki_activo() -> Path:
    """Directorio que respalda `obtener_paginas()` en la configuración actual."""
    configurado = (os.environ.get("VIE_WIKI_DIR") or "").strip()
    if configurado:
        return Path(configurado)
    return _directorio_cache_remoto()


def _mime_imagen_por_firma(datos: bytes) -> str | None:
    if datos.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if datos.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(datos) >= 12 and datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "image/webp"
    return None


@contextmanager
def _lock_archivo(ruta: Path, *, esperar: bool = False, timeout: float | None = None):
    """Lock de archivo entre procesos, con espera acotada opcional.

    El `yield False` queda fuera del bucle de adquisición para que una
    excepción del bloque `with` no se confunda con un fallo de lock. Si el
    cuerpo del `with` lanza una excepción cuando el lock no se adquirió, el
    generador no la captura y se propaga al llamador; los usos actuales
    consultan el booleano antes de ejecutar operaciones con efectos.
    """
    ruta.parent.mkdir(parents=True, exist_ok=True)
    limite = None
    if esperar and timeout is not None:
        limite = time.monotonic() + max(timeout, 0.0)
    flags_apertura = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(ruta, flags_apertura, 0o600)
    except OSError:
        log.warning("asistente_wiki_lock_archivo_no_disponible")
        yield False
        return
    with os.fdopen(descriptor, "r+b") as archivo:
        if fcntl is not None:
            adquirido = False
            while True:
                flags = fcntl.LOCK_EX | (0 if esperar else fcntl.LOCK_NB)
                try:
                    fcntl.flock(archivo.fileno(), flags)
                    adquirido = True
                    break
                except OSError:
                    if not esperar or (limite is not None and time.monotonic() >= limite):
                        break
                    time.sleep(0.2)
            if not adquirido:
                yield False
                return
            try:
                yield True
            finally:
                try:
                    fcntl.flock(archivo.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass
            return
        if msvcrt is not None:
            archivo.seek(0, os.SEEK_END)
            if archivo.tell() == 0:
                archivo.write(b"\0")
                archivo.flush()
            archivo.seek(0)
            adquirido = False
            while True:
                try:
                    msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
                    adquirido = True
                    break
                except OSError:
                    if not esperar or (limite is not None and time.monotonic() >= limite):
                        break
                    time.sleep(0.2)
            if not adquirido:
                yield False
                return
            try:
                yield True
            finally:
                try:
                    archivo.seek(0)
                    msvcrt.locking(archivo.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            return
        log.warning("asistente_wiki_lock_archivo_no_soportado")
        yield False


def _en_produccion() -> bool:
    return en_produccion(os.environ)


def _permite_wiki_local() -> bool:
    return not _en_produccion() and (
        os.environ.get("VIE_WIKI_ALLOW_LOCAL") or ""
    ).strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


def _validar_remoto(remoto: str) -> str:
    remoto = (remoto or "").strip()
    if not remoto:
        raise WikiNoDisponible("El remoto de la wiki está vacío")
    if "://" in remoto:
        partes = urlsplit(remoto)
        if partes.scheme not in {"https", "http", "file"}:
            raise WikiNoDisponible("Esquema de remoto no soportado")
        if partes.username is not None or partes.password is not None:
            raise WikiNoDisponible(
                "La URL de la wiki no puede incluir credenciales embebidas"
            )
        if partes.scheme != "https" and not _permite_wiki_local():
            raise WikiNoDisponible(
                "El remoto de la wiki debe usar HTTPS; habilita VIE_WIKI_ALLOW_LOCAL solo en pruebas"
            )
        if partes.scheme in {"https", "http"} and not partes.hostname:
            raise WikiNoDisponible("El remoto de la wiki no tiene host")
        if (
            partes.scheme == "https"
            and not _permite_wiki_local()
            and (partes.hostname or "").lower() not in {"github.com"}
        ):
            raise WikiNoDisponible("Host de remoto de wiki no permitido")
    elif not _permite_wiki_local():
        raise WikiNoDisponible(
            "El remoto de la wiki debe ser una URL HTTPS; habilita VIE_WIKI_ALLOW_LOCAL solo en pruebas"
        )
    elif remoto.startswith("ext::"):
        raise WikiNoDisponible("Esquema de remoto no soportado")
    elif not Path(remoto).is_absolute():
        raise WikiNoDisponible(
            "Esquema de remoto no soportado: usa https, http, file o una ruta local absoluta"
        )
    return remoto


def _rama_wiki() -> str:
    rama = (os.environ.get("VIE_WIKI_BRANCH") or WIKI_RAMA_DEFECTO).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", rama or ""):
        raise WikiNoDisponible("La rama configurada para la wiki no es válida")
    return rama


_VARIABLES_ENTORNO_GIT = {
    "PATH",
    "HOME",
    "USERPROFILE",
    "HOMEDRIVE",
    "HOMEPATH",
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "COMSPEC",
    "WINDIR",
    "PATHEXT",
    "OS",
    "PROCESSOR_ARCHITECTURE",
    "NUMBER_OF_PROCESSORS",
    "PROGRAMDATA",
    "PROGRAMFILES",
    "PROGRAMFILES(X86)",
    "COMMONPROGRAMFILES",
    "APPDATA",
    "LOCALAPPDATA",
    "TEMP",
    "TMP",
    "TMPDIR",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "REQUESTS_CA_BUNDLE",
    "CURL_CA_BUNDLE",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
    "no_proxy",
}


def _entorno_git() -> dict[str, str]:
    """Entorno mínimo para Git: sin GIT_* heredadas ni helpers no controlados."""
    entorno = {
        clave: valor
        for clave, valor in os.environ.items()
        if clave in _VARIABLES_ENTORNO_GIT or clave.startswith("LC_")
    }
    entorno["GIT_TERMINAL_PROMPT"] = "0"
    entorno["GIT_CONFIG_NOSYSTEM"] = "1"
    entorno["GIT_CONFIG_GLOBAL"] = os.devnull
    return entorno


def _ejecutar_git(argumentos: list[str]) -> subprocess.CompletedProcess:
    entorno = _entorno_git()
    return subprocess.run(
        ["git", *argumentos],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=TIMEOUT_GIT_SEGUNDOS,
        env=entorno,
    )


def _reemplazar_directorio(origen: Path, destino: Path) -> None:
    """Instala `origen` en `destino` sin borrar la copia previa antes de tiempo.

    Se ejecuta bajo `_WIKI_LOCK` y el lock de archivo de sincronización; los
    lectores de otros procesos reintentan la lectura del directorio si ven la
    ventana transitoria entre los dos `rename`.
    """
    if not destino.exists():
        origen.rename(destino)
        return
    respaldo = destino.with_name(f"{destino.name}.old-{uuid.uuid4().hex[:8]}")
    destino.rename(respaldo)
    try:
        origen.rename(destino)
    except OSError:
        if not destino.exists() and respaldo.exists():
            respaldo.rename(destino)
        elif respaldo.exists():
            shutil.rmtree(respaldo, ignore_errors=True)
        raise
    shutil.rmtree(respaldo, ignore_errors=True)


def _sincronizar_remoto(remoto: str, rama: str) -> Path:
    """Clona la wiki en la caché local y la instala de forma atómica.

    Si el remoto falla pero ya existe una copia con páginas, se usa la copia
    (caché) para no dejar al asistente sin fuente. Nunca se registra la URL del
    remoto porque puede incluir un token. La sección crítica se ejecuta bajo
    `_WIKI_LOCK` y sin modificar el directorio cacheado mientras se lee.
    """
    destino = _directorio_cache_remoto()
    temporal: Path | None = None
    try:
        padre = destino.parent
        padre.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            padre.chmod(0o700)
        except OSError:
            pass
        temporal = Path(tempfile.mkdtemp(prefix="vie-wiki-", dir=str(padre)))
        clon = _ejecutar_git(
            ["clone", "--depth", "1", "--branch", rama, "--", remoto, str(temporal)]
        )
        if clon.returncode != 0:
            linea_error = next(
                (linea.strip() for linea in (clon.stderr or "").splitlines() if linea.strip()),
                "",
            ).replace(remoto, "<remoto>")[:200]
            log.warning(
                "asistente_wiki_clone_fallido codigo=%s stderr=%s",
                clon.returncode,
                linea_error,
            )
            shutil.rmtree(temporal, ignore_errors=True)
            temporal = None
            if _hay_paginas(destino):
                return destino
            raise WikiNoDisponible("No se pudo acceder a la wiki de VIE")
        with _WIKI_LOCK:
            _reemplazar_directorio(temporal, destino)
            temporal = None
        return destino
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("asistente_wiki_git_error tipo=%s", type(exc).__name__)
        if temporal is not None:
            shutil.rmtree(temporal, ignore_errors=True)
        if _hay_paginas(destino):
            return destino
        raise WikiNoDisponible("No se pudo acceder a la wiki de VIE") from exc


def obtener_paginas(*, forzar: bool = False) -> list[Pagina]:
    """Enumera dinámicamente todos los .md de la wiki (sin índice fijo).

    Fuente:
    - `VIE_WIKI_DIR`: directorio local; la caché se invalida al cambiar el
      listado o la fecha de modificación de cualquier .md (efecto inmediato) y
      también por TTL.
    - Sin `VIE_WIKI_DIR`: repositorio `VIE_WIKI_REMOTE` (por defecto
      `https://github.com/mapacho314/VIE.wiki.git`), rama `VIE_WIKI_BRANCH`
      (por defecto `master`), clonado en `VIE_WIKI_CACHE_DIR` o en la carpeta
      temporal del sistema. El remoto se actualiza como máximo una vez cada
      `TTL_WIKI_SEGUNDOS` (60 s); si falla y hay caché, se usa la caché.
    """
    if (os.environ.get("VIE_WIKI_DIR") or "").strip():
        return _obtener_paginas_directorio(forzar=forzar)
    return _obtener_paginas_remoto(forzar=forzar)


def _obtener_paginas_directorio(*, forzar: bool = False) -> list[Pagina]:
    directorio = _directorio_wiki_activo()
    if not directorio.is_dir():
        raise WikiNoDisponible("El directorio de la wiki no está disponible")
    clave = f"dir:{directorio.resolve()}"
    firma = _firma_directorio(directorio)
    with _WIKI_LOCK:
        cacheado = _cache_wiki.get(clave)
        if (
            not forzar
            and cacheado is not None
            and cacheado[1] == firma
            and time.monotonic() - cacheado[0] < TTL_WIKI_SEGUNDOS
        ):
            return cacheado[2]
    paginas = _leer_directorio_wiki(directorio)
    if not paginas:
        raise WikiNoDisponible("La wiki no contiene páginas disponibles")
    with _WIKI_LOCK:
        _cache_wiki[clave] = (time.monotonic(), firma, paginas)
    return paginas


def _paginas_remotas_en_disco(
    destino: Path, clave: str | None = None
) -> list[Pagina] | None:
    # El swap de directorios bajo `_WIKI_LOCK` deja una ventana breve entre los
    # dos `rename`; se reintenta hasta ~1 s y se duerme fuera del lock global.
    for intento in range(20):
        with _WIKI_LOCK:
            if _hay_paginas(destino):
                paginas = _leer_directorio_wiki(destino)
                if paginas:
                    if clave is not None:
                        _cache_wiki[clave] = (time.monotonic(), (), paginas)
                    return paginas
        if intento < 19:
            time.sleep(0.05)
    return None


def _sincronizar_y_cachear(
    remoto: str, rama: str, destino: Path, clave: str
) -> list[Pagina]:
    directorio = _sincronizar_remoto(remoto, rama)
    with _WIKI_LOCK:
        paginas = _leer_directorio_wiki(directorio)
        if not paginas:
            raise WikiNoDisponible("La wiki no contiene páginas disponibles")
        _cache_wiki[clave] = (time.monotonic(), (), paginas)
        return paginas


def _obtener_paginas_remoto(*, forzar: bool = False) -> list[Pagina]:
    remoto = _validar_remoto(
        (os.environ.get("VIE_WIKI_REMOTE") or "").strip() or WIKI_REMOTO_DEFECTO
    )
    rama = _rama_wiki()
    destino = _directorio_cache_remoto()
    clave = f"git:{remoto}|{rama}|{destino}"
    ahora = time.monotonic()
    with _WIKI_LOCK:
        cacheado = _cache_wiki.get(clave)
        if not forzar and cacheado is not None and ahora - cacheado[0] < TTL_WIKI_SEGUNDOS:
            return cacheado[2]

    adquirido_sync = _WIKI_SYNC_LOCK.acquire(blocking=False)
    if not adquirido_sync:
        paginas = _paginas_remotas_en_disco(destino, clave)
        if paginas is not None:
            return paginas
        adquirido_sync = _WIKI_SYNC_LOCK.acquire(timeout=TIMEOUT_GIT_SEGUNDOS + 5)
        if not adquirido_sync:
            paginas = _paginas_remotas_en_disco(destino, clave)
            if paginas is not None:
                return paginas
            raise WikiNoDisponible("No se pudo acceder a la wiki de VIE")
    try:
        with _WIKI_LOCK:
            cacheado = _cache_wiki.get(clave)
            if (
                not forzar
                and cacheado is not None
                and time.monotonic() - cacheado[0] < TTL_WIKI_SEGUNDOS
            ):
                return cacheado[2]
        if fcntl is None and msvcrt is None:
            log.warning("asistente_wiki_sin_lock_multiproceso")
            return _sincronizar_y_cachear(remoto, rama, destino, clave)
        ruta_bloqueo = destino.parent / f"{destino.name}.lock"

        def cache_vigente():
            if forzar:
                return None
            with _WIKI_LOCK:
                cacheado = _cache_wiki.get(clave)
                if cacheado is not None and time.monotonic() - cacheado[0] < TTL_WIKI_SEGUNDOS:
                    return cacheado[2]
            return None

        with _lock_archivo(ruta_bloqueo, esperar=False) as lock_archivo:
            if lock_archivo:
                en_cache = cache_vigente()
                if en_cache is not None:
                    return en_cache
                return _sincronizar_y_cachear(remoto, rama, destino, clave)
        paginas = _paginas_remotas_en_disco(destino, clave)
        if paginas is not None:
            return paginas
        with _lock_archivo(
            ruta_bloqueo,
            esperar=True,
            timeout=TIMEOUT_GIT_SEGUNDOS + 5,
        ) as lock_archivo:
            if not lock_archivo:
                paginas = _paginas_remotas_en_disco(destino, clave)
                if paginas is not None:
                    return paginas
                raise WikiNoDisponible("No se pudo acceder a la wiki de VIE")
            en_cache = cache_vigente()
            if en_cache is not None:
                return en_cache
            if not forzar:
                paginas = _paginas_remotas_en_disco(destino, clave)
                if paginas is not None:
                    return paginas
            return _sincronizar_y_cachear(remoto, rama, destino, clave)
    finally:
        if adquirido_sync:
            _WIKI_SYNC_LOCK.release()


# --- Recuperación y prompt ---


def _normalizar(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto or "")
    sin_tildes = "".join(ch for ch in descompuesto if not unicodedata.combining(ch))
    return sin_tildes.lower()


def _tokens(texto: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]{2,}", _normalizar(texto))
    utiles = [token for token in tokens if token not in _PALABRAS_VACIAS]
    return utiles or tokens


def _recortar_extracto(texto: str, max_chars: int) -> str:
    if len(texto) <= max_chars:
        return texto
    if max_chars <= 1:
        return texto[:max_chars]
    return texto[: max_chars - 1].rstrip() + "…"


def _extracto(pagina: Pagina, tokens: list[str], max_chars: int = MAX_CHARS_EXTRACTO) -> str:
    contenido = pagina.contenido.strip()
    if len(contenido) <= max_chars:
        return contenido
    bloques = pagina.bloques
    if len(bloques) <= 1:
        return _recortar_extracto(contenido, max_chars)
    puntuados = []
    for indice, (bloque, normalizado) in enumerate(bloques):
        puntos = sum(normalizado.count(token) for token in tokens)
        puntuados.append((puntos, indice, bloque))
    elegidos: list[tuple[int, str]] = []
    total = 0
    for puntos, indice, bloque in sorted(puntuados, key=lambda item: (-item[0], item[1])):
        if puntos == 0 and elegidos:
            break
        if elegidos and total + len(bloque) + 2 > max_chars:
            continue
        elegidos.append((indice, bloque))
        total += len(bloque) + 2
        if total >= max_chars:
            break
    if not elegidos:
        return _recortar_extracto(contenido, max_chars)
    elegidos.sort()
    texto = "\n\n".join(bloque for _, bloque in elegidos)
    return _recortar_extracto(texto, max_chars)


def recuperar(pregunta: str, paginas: list[Pagina], limite: int = MAX_EXTRACTOS) -> list[tuple[Pagina, str]]:
    """Páginas relevantes con su extracto, ordenadas por coincidencia.

    Puntuación simple y determinista: el título y el slug pesan más que el
    cuerpo. Una página con 0 coincidencias no se envía al modelo.
    """
    tokens = _tokens(pregunta)
    if not tokens:
        return []
    puntuados = []
    for pagina in paginas:
        puntaje = 0
        for token in tokens:
            if token in pagina.titulo_normalizado:
                puntaje += 5
            apariciones = pagina.normalizado.count(token)
            if apariciones:
                puntaje += min(apariciones, 5)
        if puntaje > 0:
            puntuados.append((puntaje, pagina))
    puntuados.sort(key=lambda item: (-item[0], item[1].slug))
    return [
        (pagina, _extracto(pagina, tokens))
        for _, pagina in puntuados[: max(1, limite)]
    ]


def instrucciones_sistema(idioma: str | None = None) -> str:
    """Instrucciones del modelo en el idioma activo, con la no cobertura exacta."""
    return i18n.traducir(
        _idioma(idioma),
        "asistente.prompt_sistema",
        no_cobertura=texto_sin_cobertura(idioma),
    )


def leer_imagen_wiki(archivo: str) -> tuple[bytes, str] | None:
    """Lee una imagen plana de la wiki activa; rechaza rutas y formatos no permitidos.

    El archivo se resuelve recorriendo entradas reales del directorio y solo
    se sirve si coincide con una imagen referenciada por una página; el nombre
    recibido nunca se concatena como ruta.
    """
    if not isinstance(archivo, str) or not _ARCHIVO_IMAGEN_RE.fullmatch(archivo):
        return None
    try:
        paginas = obtener_paginas()
    except (WikiNoDisponible, OSError):
        return None
    permitidos = {
        imagen.archivo.casefold()
        for pagina in paginas
        for imagen in pagina.imagenes
    }
    clave_archivo = archivo.casefold()
    if clave_archivo not in permitidos:
        return None
    directorio = _directorio_wiki_activo()
    try:
        base = directorio.resolve()
        entrada_wiki = None
        for entrada in directorio.iterdir():
            if entrada.name.casefold() == clave_archivo:
                if not entrada.is_symlink() and entrada.is_file():
                    entrada_wiki = entrada
                break
        if entrada_wiki is None:
            return None
        candidata = entrada_wiki.resolve()
        if candidata.parent != base:
            return None
        nofollow = getattr(os, "O_NOFOLLOW", 0)
        banderas = os.O_RDONLY | getattr(os, "O_BINARY", 0) | nofollow
        soporta_dir_fd = (
            os.name != "nt"
            and hasattr(os, "O_DIRECTORY")
            and os.open in getattr(os, "supports_dir_fd", set())
        )
        if os.name != "nt" and not soporta_dir_fd:
            return None
        if soporta_dir_fd:
            fd_dir = os.open(str(base), os.O_RDONLY | os.O_DIRECTORY | nofollow)
            try:
                fd = os.open(entrada_wiki.name, banderas, dir_fd=fd_dir)
            finally:
                os.close(fd_dir)
        else:
            fd = os.open(str(candidata), banderas)
        try:
            abierto = os.fdopen(fd, "rb")
        except Exception:
            os.close(fd)
            raise
        with abierto:
            informacion = os.fstat(abierto.fileno())
            if not stat.S_ISREG(informacion.st_mode):
                return None
            if os.name == "nt":
                try:
                    estado_ruta = os.stat(candidata, follow_symlinks=False)
                except OSError:
                    return None
                if not stat.S_ISREG(estado_ruta.st_mode):
                    return None
                if (
                    estado_ruta.st_ino
                    and informacion.st_ino
                    and estado_ruta.st_ino != informacion.st_ino
                ):
                    return None
                if (
                    estado_ruta.st_dev
                    and informacion.st_dev
                    and estado_ruta.st_dev != informacion.st_dev
                ):
                    return None
            if informacion.st_size > MAX_BYTES_IMAGEN_WIKI:
                return None
            datos = abierto.read(MAX_BYTES_IMAGEN_WIKI + 1)
        if len(datos) > MAX_BYTES_IMAGEN_WIKI:
            return None
    except OSError as exc:
        log.warning(
            "asistente_imagen_wiki_lectura_fallida archivo=%s tipo=%s",
            archivo,
            type(exc).__name__,
        )
        return None
    mime = _mime_imagen_por_firma(datos)
    if mime is None:
        return None
    return datos, mime


def construir_mensajes(
    pregunta: str,
    resultados: list[tuple[Pagina, str]],
    *,
    idioma: str | None = None,
    fotos: list[FotoAsistente] | None = None,
    usar_vision: bool | None = None,
) -> list[dict]:
    """Mensajes para el modelo: instrucciones del idioma activo + pregunta y extractos.

    La pregunta viaja como campo dentro de un JSON; el prompt la declara no
    confiable. Las fotos solo se adjuntan al modelo si se indica (o detecta)
    soporte de visión; nunca se escriben a disco ni se registran.
    """
    idioma_actual = _idioma(idioma)
    paginas = []
    for pagina, extracto in resultados:
        entrada = {
            "slug": pagina.slug,
            "titulo": pagina.titulo,
            "extracto": extracto,
        }
        if pagina.imagenes:
            entrada["imagenes"] = [
                {"archivo": imagen.archivo, "alt": imagen.alt}
                for imagen in pagina.imagenes
            ]
        paginas.append(entrada)
    datos_usuario = {
        "pregunta": pregunta,
        "paginas": paginas,
        "idioma": idioma_actual,
    }
    incluir_fotos = bool(fotos) and (
        modelo_soporta_vision() if usar_vision is None else usar_vision
    )
    if incluir_fotos:
        datos_usuario["fotos_adjuntas"] = len(fotos)
    contenido_usuario = json.dumps(datos_usuario, ensure_ascii=False)
    sistema = instrucciones_sistema(idioma_actual)
    if any(pagina.imagenes for pagina, _ in resultados):
        sistema += "\n- " + i18n.traducir(idioma_actual, "asistente.regla_imagenes")
    if incluir_fotos:
        sistema += "\n- " + i18n.traducir(idioma_actual, "asistente.regla_fotos")
        contenido: str | list[dict] = [
            {"type": "text", "text": contenido_usuario},
            *[
                {"type": "image_url", "image_url": {"url": foto.data_url}}
                for foto in fotos or []
            ],
        ]
    else:
        contenido = contenido_usuario
    return [
        {"role": "system", "content": sistema},
        {"role": "user", "content": contenido},
    ]


# --- Modelo OpenCode Go / compatible OpenAI ---


def _clave_entorno() -> str:
    return (os.environ.get("VIE_AGENTE_API_KEY") or "").strip()


def _clave_guardada(reg: AsistenteConfig | None) -> str:
    """Descifra la clave guardada; nunca devuelve ni registra su valor en logs."""
    if reg is None or not reg.api_key_cifrada:
        return ""
    if not integraciones.cifrado_configurado():
        return ""
    try:
        datos = integraciones.descifrar(reg.api_key_cifrada)
    except Exception as exc:
        log.warning(
            "asistente_api_key_descifrado_inesperado tipo=%s", type(exc).__name__
        )
        return ""
    if not isinstance(datos, dict):
        log.warning("asistente_api_key_formato_invalido")
        return ""
    valor = datos.get("api_key")
    if not isinstance(valor, str):
        log.warning("asistente_api_key_formato_invalido")
        return ""
    return valor.strip()


def _configuracion_con_reg(reg: AsistenteConfig | None) -> dict:
    clave_guardada = _clave_guardada(reg)
    api_key = clave_guardada or _clave_entorno()
    return {
        "api_key": api_key,
        "configurado": bool(api_key),
        "origen": "guardada" if clave_guardada else ("entorno" if api_key else ""),
        "almacenada": bool(reg is not None and reg.api_key_cifrada),
        "guardada_ilegible": bool(
            reg is not None
            and reg.api_key_cifrada
            and integraciones.cifrado_configurado()
            and not clave_guardada
        ),
    }


def configuracion_modelo(
    db: Session | None = None, *, config: AsistenteConfig | None = None
) -> dict:
    """Prioridad: clave guardada cifrada en el panel > VIE_AGENTE_API_KEY."""
    reg = config
    if reg is None:
        try:
            if db is not None:
                reg = obtener_config(db, crear=False)
            else:
                with SessionLocal() as propia:
                    reg = obtener_config(propia, crear=False)
        except SQLAlchemyError:
            log.warning("asistente_config_lectura_fallida")
            reg = None
    datos = _configuracion_con_reg(reg)
    modelo = (os.environ.get("VIE_AGENTE_MODELO") or "").strip() or AGENTE_MODELO_DEFECTO
    url = (os.environ.get("VIE_AGENTE_URL") or "").strip().rstrip("/") or AGENTE_URL_DEFECTO
    return {
        **datos,
        "modelo": modelo,
        "url": url,
    }


def modelo_configurado(
    db: Session | None = None, *, config: AsistenteConfig | None = None
) -> bool:
    return bool(configuracion_modelo(db, config=config)["api_key"])


def modelo_soporta_vision() -> bool:
    """`VIE_AGENTE_VISION=1` habilita el envío de fotos al modelo multimodal."""
    return (os.environ.get("VIE_AGENTE_VISION") or "").strip().lower() in {
        "1",
        "true",
        "yes",
        "si",
        "sí",
        "on",
    }


def _validar_url_modelo(url: str) -> str:
    """Solo permite HTTPS, o HTTP en loopback para pruebas/QA local."""
    if not isinstance(url, str) or not url.strip() or any(
        caracter.isspace() or ord(caracter) < 32 for caracter in url
    ):
        raise ModeloError("La URL del modelo no es válida")
    partes = urlsplit(url)
    if partes.username is not None or partes.password is not None or not partes.hostname:
        raise ModeloError("La URL del modelo no es válida")
    if partes.scheme == "https":
        return url
    if partes.scheme == "http" and partes.hostname.lower() in {"localhost", "127.0.0.1", "::1"}:
        return url
    raise ModeloError("La URL del modelo debe usar https")


_uso_ultima_llamada: ContextVar[dict | None] = ContextVar(
    "vie_asistente_uso_llamada", default=None
)


def registrar_uso_llamada(uso: dict | None) -> None:
    """Fija el `usage` de la última llamada real al modelo en este contexto."""
    _uso_ultima_llamada.set(uso)


def consumir_uso_llamada() -> dict | None:
    """Devuelve y limpia el `usage` capturado; None si no hubo o es un mock."""
    uso = _uso_ultima_llamada.get()
    _uso_ultima_llamada.set(None)
    return uso


def llamar_modelo(mensajes: list[dict], *, url: str, api_key: str, modelo: str) -> str:
    """Llama a chat completions y devuelve el contenido de texto.

    Inyectable en pruebas: se parchea esta función para no abrir red.
    """
    url = _validar_url_modelo(url)
    endpoint = url if url.endswith("/chat/completions") else f"{url.rstrip('/')}/chat/completions"
    encabezados = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        # OpenCode Go exige un ID de sesión por conversación; cada pregunta
        # es una conversación independiente y se identifica con un UUID nuevo.
        "x-opencode-session": f"vie-asistente-{uuid.uuid4().hex[:16]}",
    }
    carga = {
        "model": modelo,
        "messages": mensajes,
        "temperature": 0.2,
        "max_tokens": 800,
    }
    try:
        with httpx.Client(
            timeout=TIMEOUT_MODELO_SEGUNDOS, follow_redirects=False
        ) as cliente:
            respuesta = cliente.post(endpoint, headers=encabezados, json=carga)
    except (httpx.HTTPError, OSError) as exc:
        log.warning("asistente_modelo_red_error tipo=%s", type(exc).__name__)
        raise ModeloError("No se pudo contactar al modelo") from exc
    if respuesta.status_code >= 400:
        log.warning("asistente_modelo_http_error status=%s", respuesta.status_code)
        raise ModeloError("El modelo respondió con error")
    contenido_respuesta = getattr(respuesta, "content", b"") or b""
    if len(contenido_respuesta) > MAX_BYTES_MODELO:
        raise ModeloError("La respuesta del modelo excede el máximo permitido")
    try:
        datos = respuesta.json()
    except ValueError as exc:
        raise ModeloError("Respuesta del modelo con formato inesperado") from exc
    registrar_uso_llamada(asistente_presupuesto.extraer_uso_respuesta(datos))
    try:
        contenido = datos["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ModeloError("Respuesta del modelo con formato inesperado") from exc
    if not isinstance(contenido, str) or not contenido.strip():
        raise ModeloError("Respuesta del modelo vacía")
    return contenido


def _extraer_json(texto: str) -> dict:
    limpio = (texto or "").strip()
    if len(limpio) > MAX_CHARS_MODELO:
        raise ModeloError("La respuesta del modelo excede el máximo permitido")
    if limpio.startswith("```"):
        limpio = re.sub(r"^```(?:json)?\s*", "", limpio)
        limpio = re.sub(r"\s*```$", "", limpio)
    try:
        datos = json.loads(limpio)
    except json.JSONDecodeError:
        inicio = limpio.find("{")
        fin = limpio.rfind("}")
        if inicio < 0 or fin <= inicio:
            raise ModeloError("El modelo no devolvió JSON válido")
        try:
            datos = json.loads(limpio[inicio : fin + 1])
        except json.JSONDecodeError as exc:
            raise ModeloError("El modelo no devolvió JSON válido") from exc
    if not isinstance(datos, dict):
        raise ModeloError("El modelo no devolvió un objeto JSON")
    return datos


def validar_respuesta_modelo(
    datos: dict, paginas_por_slug: dict[str, Pagina], *, idioma: str | None = None
) -> dict:
    """Convierte la salida del modelo en respuesta con referencias reales.

    Cualquier slug que no exista en la wiki se ignora. Si no queda ninguna
    referencia válida, se responde con el texto de no cobertura y enlace a
    Soporte, sin inventar contenido.
    """
    texto = datos.get("texto")
    if not isinstance(texto, str):
        raise ModeloError("El modelo no devolvió texto")
    texto_crudo = texto.strip()
    if not texto_crudo:
        raise ModeloError("El modelo devolvió texto vacío")
    if re.search(
        r"(?i)\b(?:javascript|data|vbscript|mailto|tel|file|ftp):", texto_crudo
    ):
        raise ModeloError("El modelo devolvió un enlace no permitido")
    if _MD_REF_RE.search(texto_crudo) or re.search(
        r"(?i)<\s*(?:[a-z][a-z0-9+.-]*:|//)", texto_crudo
    ):
        raise ModeloError("El modelo devolvió un enlace no permitido")
    for destino in _URL_HTTP_RE.findall(texto_crudo):
        limpio = _limpiar_destino_url(destino)
        if _slug_wiki_desde_url(limpio) is None:
            raise ModeloError("El modelo devolvió un enlace externo")
    for destino in _MD_ENLACE_RE.findall(texto_crudo):
        limpio = destino.strip().strip("<>")
        if not limpio or limpio.startswith("#"):
            continue
        if _slug_wiki_desde_url(limpio) is None:
            raise ModeloError("El modelo devolvió un enlace externo")
    texto = texto_crudo[:MAX_CHARS_RESPUESTA]
    crudos = datos.get("slugs")
    if not isinstance(crudos, list):
        crudos = []
    referencias = []
    vistos = set()
    for valor in crudos:
        if not isinstance(valor, str):
            continue
        slug = valor.strip()
        if not slug or slug in vistos:
            continue
        pagina = paginas_por_slug.get(slug)
        if pagina is None:
            continue
        vistos.add(slug)
        referencias.append(
            {"slug": pagina.slug, "titulo": pagina.titulo, "url": pagina.url}
        )
        if len(referencias) >= MAX_SLUGS:
            break
    if not referencias:
        return {
            "texto": texto_sin_cobertura(idioma),
            "referencias": [],
            "sin_cobertura": True,
            "imagenes": [],
        }
    imagenes_permitidas = {}
    for referencia in referencias:
        pagina = paginas_por_slug.get(referencia["slug"])
        if pagina is None:
            continue
        for imagen in pagina.imagenes:
            imagenes_permitidas.setdefault(imagen.archivo.casefold(), imagen.alt)
    imagenes = []
    vistas_imagenes = set()
    imagenes_crudas = datos.get("imagenes")
    if isinstance(imagenes_crudas, list):
        for item in imagenes_crudas:
            if isinstance(item, dict):
                archivo = item.get("archivo") or ""
            elif isinstance(item, str):
                archivo = item
            else:
                continue
            archivo = str(archivo).strip()
            clave_imagen = archivo.casefold()
            if clave_imagen not in imagenes_permitidas or clave_imagen in vistas_imagenes:
                continue
            vistas_imagenes.add(clave_imagen)
            alt_limpio = (
                " ".join((imagenes_permitidas.get(clave_imagen) or "").split())[:160]
                or archivo
            )
            imagenes.append(
                {
                    "archivo": archivo,
                    "alt": alt_limpio,
                    "url": f"/api/asistente/imagen/{quote(archivo, safe='')}",
                }
            )
            if len(imagenes) >= MAX_IMAGENES_RESPUESTA:
                break
    return {
        "texto": texto,
        "referencias": referencias,
        "sin_cobertura": False,
        "imagenes": imagenes,
    }


# --- Configuración, cupo diario y estado ---


def fecha_utc() -> str:
    """Fecha del cupo en UTC (`YYYY-MM-DD`); el reinicio es a medianoche UTC."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def obtener_config(
    db: Session, *, crear: bool = False, commit: bool = True
) -> AsistenteConfig | None:
    """Lee el singleton; solo crea la fila cuando `crear=True` explícitamente."""
    reg = db.get(AsistenteConfig, ID_CONFIG)
    if reg is not None or not crear:
        return reg
    reg = AsistenteConfig(id=ID_CONFIG)
    db.add(reg)
    if not commit:
        db.flush()
        return reg
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        reg = db.get(AsistenteConfig, ID_CONFIG)
        if reg is None:
            raise
        return reg
    db.refresh(reg)
    return reg


def normalizar_limite(valor, *, idioma: str | None = None) -> int:
    """Convierte el límite a entero entre 0 y MAX_LIMITE_DIARIO (0 = ilimitado)."""
    idioma_actual = _idioma(idioma)
    maximo = i18n.formatear_entero(MAX_LIMITE_DIARIO, idioma_actual)
    mensaje = i18n.traducir(
        idioma_actual, "asistente.config_limite_invalido", maximo=maximo
    )
    if valor is None:
        return 0
    if isinstance(valor, (bool, float)):
        raise AsistenteInvalido(mensaje)
    if isinstance(valor, int):
        if valor < 0 or valor > MAX_LIMITE_DIARIO:
            raise AsistenteInvalido(mensaje)
        return valor
    if isinstance(valor, str):
        texto = valor.strip()
        if texto == "":
            return 0
        if not texto.isascii() or not texto.isdigit():
            raise AsistenteInvalido(mensaje)
        numero = int(texto)
        if numero > MAX_LIMITE_DIARIO:
            raise AsistenteInvalido(mensaje)
        return numero
    raise AsistenteInvalido(mensaje)


def normalizar_api_key(valor, *, idioma: str | None = None) -> str:
    """Valida la clave del proveedor; vacío significa conservar la actual."""
    idioma_actual = _idioma(idioma)
    if not isinstance(valor, str):
        raise AsistenteInvalido(
            i18n.traducir(idioma_actual, "asistente.config_api_key_invalida")
        )
    clave = valor.strip()
    if not clave:
        return ""
    if len(clave) > MAX_API_KEY or not clave.isascii() or any(
        caracter.isspace() or not caracter.isprintable() for caracter in clave
    ):
        raise AsistenteInvalido(
            i18n.traducir(idioma_actual, "asistente.config_api_key_invalida")
        )
    return clave


def guardar_config(
    db: Session,
    *,
    habilitado=SIN_CAMBIOS,
    limite_diario=SIN_CAMBIOS,
    por: str,
    commit: bool = True,
) -> AsistenteConfig:
    """Actualiza la configuración global y registra el cambio en el log.

    No usa EditLog porque el superadministrador no pertenece a ningún conjunto
    y `edit_logs.conjunto_id` es obligatorio; el cambio queda en el log
    estructurado de la aplicación con autor y valores anterior/nuevo.
    """
    idioma_actual = _idioma()
    if habilitado is not SIN_CAMBIOS and not isinstance(habilitado, bool):
        raise AsistenteInvalido(
            i18n.traducir(idioma_actual, "asistente.config_habilitado_invalido")
        )
    nuevo_limite = SIN_CAMBIOS
    if limite_diario is not SIN_CAMBIOS:
        nuevo_limite = normalizar_limite(limite_diario, idioma=idioma_actual)
    reg = obtener_config(db, crear=True, commit=commit)
    if reg is None:
        raise AsistenteInvalido(
            i18n.traducir(idioma_actual, "asistente.config_no_disponible")
        )
    cambios = []
    if habilitado is not SIN_CAMBIOS:
        anterior = bool(reg.habilitado)
        if anterior != habilitado:
            cambios.append(f"habilitado: {anterior} → {habilitado}")
            reg.habilitado = habilitado
    if nuevo_limite is not SIN_CAMBIOS:
        anterior = int(reg.limite_diario or 0)
        if anterior != nuevo_limite:
            cambios.append(f"límite diario: {anterior} → {nuevo_limite}")
            reg.limite_diario = nuevo_limite
    if cambios:
        reg.actualizado_por = (por or "").strip()[:50] or None
        reg.actualizado_at = utcnow()
        try:
            if commit:
                db.commit()
                db.refresh(reg)
            else:
                db.flush()
        except IntegrityError:
            db.rollback()
            raise
        if commit:
            log.info(
                "asistente_config_actualizada por=%s cambios=%s",
                reg.actualizado_por or "?",
                "; ".join(cambios),
            )
    return reg


def guardar_api_key(
    db: Session,
    api_key,
    *,
    por: str,
    idioma: str | None = None,
    commit: bool = True,
) -> bool:
    """Guarda, reemplaza o elimina la clave API cifrada.

    Devuelve False si la cadena llega vacía (conservar). No registra la clave
    en logs; el endpoint registra el nombre del campo modificado.
    """
    idioma_actual = _idioma(idioma)
    if api_key is None:
        clave = None
    else:
        clave = normalizar_api_key(api_key, idioma=idioma_actual)
        if not clave:
            return False
        if not integraciones.cifrado_configurado():
            raise AsistenteInvalido(
                i18n.traducir(idioma_actual, "asistente.config_falta_clave_cifrado")
            )
    reg = obtener_config(db, crear=True, commit=commit)
    if reg is None:
        raise AsistenteInvalido(
            i18n.traducir(idioma_actual, "asistente.config_no_disponible")
        )
    if clave is None:
        reg.api_key_cifrada = None
    else:
        try:
            reg.api_key_cifrada = integraciones.cifrar({"api_key": clave})
        except integraciones.IntegracionInvalida as exc:
            raise AsistenteInvalido(
                i18n.traducir(idioma_actual, "asistente.config_falta_clave_cifrado")
            ) from exc
    autor = (por or "").strip()[:50] or None
    reg.actualizado_por = autor
    reg.actualizado_at = utcnow()
    try:
        if commit:
            db.commit()
            db.refresh(reg)
        else:
            db.flush()
    except IntegrityError:
        db.rollback()
        raise
    if commit:
        if clave is None:
            log.info("asistente_api_key_eliminada por=%s", autor or "?")
        else:
            log.info("asistente_api_key_guardada por=%s", autor or "?")
    return True


def _fila_uso(db: Session, fecha: str) -> AsistenteUsoDiario | None:
    return (
        db.query(AsistenteUsoDiario)
        .filter(AsistenteUsoDiario.fecha == fecha)
        .first()
    )


def estado_publico_seguro(db: Session, usuario=None) -> dict:
    """Estado para vistas y errores; una falla de BD devuelve el fallback."""
    try:
        if usuario is None:
            return estado_publico(db)
        return estado_publico(db, usuario=usuario)
    except Exception as exc:
        log.warning("asistente_estado_error tipo=%s", type(exc).__name__)
        try:
            db.rollback()
        except Exception as rollback_exc:
            log.warning(
                "asistente_estado_rollback_error tipo=%s",
                type(rollback_exc).__name__,
            )
    return {
        "fecha_utc": fecha_utc(),
        "habilitado": None,
        "modelo_configurado": None,
        "api_key_guardada": None,
        "api_key_almacenada": None,
        "api_key_guardada_ilegible": None,
        "api_key_entorno": None,
        "cifrado_configurado": None,
        "limite_diario": None,
        "usado": None,
        "restante": None,
        "cupo_agotado": None,
        "disponible": False,
        "motivo": "estado_no_disponible",
        "max_pregunta": MAX_PREGUNTA,
        "max_limite_diario": MAX_LIMITE_DIARIO,
        "max_fotos": MAX_FOTOS,
        "max_bytes_foto": MAX_BYTES_FOTO,
        "max_bytes_fotos": MAX_BYTES_FOTOS,
        "vision_disponible": modelo_soporta_vision(),
        "wiki_url_base": WIKI_URL_BASE,
    }


def _estado_desde_resolucion(
    db: Session, resolucion: asistente_conjunto.ResolucionAsistente
) -> dict:
    fecha = fecha_utc()
    limite = int(resolucion.limite_diario or 0)
    if resolucion.es_propia:
        usado = int(
            db.query(AsistenteUsoEvento)
            .filter(
                AsistenteUsoEvento.fecha_utc == fecha,
                AsistenteUsoEvento.conjunto_id == resolucion.conjunto_id,
                AsistenteUsoEvento.clave_origen == "propia",
                AsistenteUsoEvento.estado == "ok",
            )
            .count()
            or 0
        )
        cupo_agotado = False
        configurado = resolucion.modelo_configurado
        api_key_guardada = resolucion.origen_efectivo == "propia"
        api_key_almacenada = resolucion.clave_propia_almacenada
        api_key_ilegible = resolucion.clave_propia_ilegible
        api_key_entorno = False
    else:
        reg = resolucion.config_global
        fila = _fila_uso(db, fecha)
        usado = int(fila.solicitudes) if fila is not None else 0
        cupo_agotado = limite > 0 and usado >= limite
        config_modelo = _configuracion_con_reg(reg)
        configurado = bool(config_modelo["configurado"])
        api_key_guardada = config_modelo["origen"] == "guardada"
        api_key_almacenada = config_modelo["almacenada"]
        api_key_ilegible = config_modelo["guardada_ilegible"]
        api_key_entorno = config_modelo["origen"] == "entorno"
    if not resolucion.habilitado:
        motivo = "desactivado"
    elif resolucion.origen_efectivo == "ilegible":
        motivo = "api_key_ilegible"
    elif not configurado:
        motivo = "sin_api_key"
    elif cupo_agotado:
        motivo = "cupo_agotado"
    else:
        motivo = ""
    return {
        "fecha_utc": fecha,
        "habilitado": resolucion.habilitado,
        "modelo_configurado": configurado,
        "api_key_guardada": api_key_guardada,
        "api_key_almacenada": api_key_almacenada,
        "api_key_guardada_ilegible": api_key_ilegible,
        "api_key_entorno": api_key_entorno,
        "cifrado_configurado": integraciones.cifrado_configurado(),
        "limite_diario": limite,
        "usado": usado,
        "restante": None if limite == 0 else max(limite - usado, 0),
        "cupo_agotado": cupo_agotado,
        "disponible": not motivo,
        "motivo": motivo,
        "max_pregunta": MAX_PREGUNTA,
        "max_limite_diario": MAX_LIMITE_DIARIO,
        "max_fotos": MAX_FOTOS,
        "max_bytes_foto": MAX_BYTES_FOTO,
        "max_bytes_fotos": MAX_BYTES_FOTOS,
        "vision_disponible": modelo_soporta_vision(),
        "wiki_url_base": WIKI_URL_BASE,
    }


def estado_publico(
    db: Session,
    config: AsistenteConfig | None = None,
    *,
    resolucion: asistente_conjunto.ResolucionAsistente | None = None,
    usuario=None,
) -> dict:
    """Estado que consume el diálogo y el panel; nunca incluye la API key."""
    if resolucion is None and usuario is not None:
        resolucion = asistente_conjunto.resolver_para_usuario(db, usuario)
    if resolucion is not None:
        return _estado_desde_resolucion(db, resolucion)
    reg = config if config is not None else obtener_config(db, crear=False)
    habilitado = bool(reg.habilitado) if reg is not None else True
    limite = int(reg.limite_diario or 0) if reg is not None else 0
    fecha = fecha_utc()
    fila = _fila_uso(db, fecha)
    usado = int(fila.solicitudes) if fila is not None else 0
    config_modelo = _configuracion_con_reg(reg)
    configurado = config_modelo["configurado"]
    cupo_agotado = limite > 0 and usado >= limite
    if not habilitado:
        motivo = "desactivado"
    elif not configurado:
        motivo = "sin_api_key"
    elif cupo_agotado:
        motivo = "cupo_agotado"
    else:
        motivo = ""
    return {
        "fecha_utc": fecha,
        "habilitado": habilitado,
        "modelo_configurado": configurado,
        "api_key_guardada": config_modelo["origen"] == "guardada",
        "api_key_almacenada": config_modelo["almacenada"],
        "api_key_guardada_ilegible": config_modelo["guardada_ilegible"],
        "api_key_entorno": config_modelo["origen"] == "entorno",
        "cifrado_configurado": integraciones.cifrado_configurado(),
        "limite_diario": limite,
        "usado": usado,
        "restante": None if limite == 0 else max(limite - usado, 0),
        "cupo_agotado": cupo_agotado,
        "disponible": not motivo,
        "motivo": motivo,
        "max_pregunta": MAX_PREGUNTA,
        "max_limite_diario": MAX_LIMITE_DIARIO,
        "max_fotos": MAX_FOTOS,
        "max_bytes_foto": MAX_BYTES_FOTO,
        "max_bytes_fotos": MAX_BYTES_FOTOS,
        "vision_disponible": modelo_soporta_vision(),
        "wiki_url_base": WIKI_URL_BASE,
    }


def _asegurar_fila_uso(db: Session, fecha: str) -> None:
    """Inserta la fila del día si falta sin lanzar IntegrityError."""
    try:
        dialecto = db.get_bind().dialect.name
    except SQLAlchemyError:
        dialecto = ""
    if dialecto == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as dialecto_insert
    elif dialecto == "sqlite":
        from sqlalchemy.dialects.sqlite import insert as dialecto_insert
    else:
        dialecto_insert = None
    if dialecto_insert is not None:
        db.execute(
            dialecto_insert(AsistenteUsoDiario)
            .values(fecha=fecha, solicitudes=0)
            .on_conflict_do_nothing(index_elements=["fecha"])
        )
        return
    try:
        with db.begin_nested():
            db.add(AsistenteUsoDiario(fecha=fecha, solicitudes=0))
            db.flush()
    except IntegrityError:
        pass


def reservar_solicitud(
    db: Session, *, idioma: str | None = None, fecha: str | None = None
) -> bool:
    """Reserva un lugar del cupo global diario (UTC) de forma atómica.

    Relee la configuración justo antes de reservar para que un cambio
    concurrente de límite o de estado no use un límite obsoleto. Asegura la
    fila del día con upsert y aplica un UPDATE condicional en la misma
    transacción, sin commit intermedio. Devuelve False sin modificar el
    contador si el límite ya se alcanzó. La sesión no debe tener cambios
    pendientes: la reserva confirma su propia transacción sobre la fila del
    cupo diario. En SQLite `with_for_update` es no-op y un PATCH concurrente
    del límite puede no reflejarse hasta la siguiente reserva; el límite se
    vuelve a leer al comienzo de cada reserva.
    """
    reg = (
        db.query(AsistenteConfig)
        .filter(AsistenteConfig.id == ID_CONFIG)
        .populate_existing()
        .with_for_update()
        .first()
    )
    idioma_actual = _idioma(idioma)
    if reg is not None and not bool(reg.habilitado):
        raise AsistenteDesactivado(
            i18n.traducir(idioma_actual, "asistente.desactivado")
        )
    if not modelo_configurado(config=reg):
        raise ModeloNoConfigurado(texto_sin_disponibilidad(idioma_actual))
    limite_diario = int(reg.limite_diario or 0) if reg is not None else 0
    fecha_reserva = fecha or fecha_utc()
    condiciones = [AsistenteUsoDiario.fecha == fecha_reserva]
    if limite_diario > 0:
        condiciones.append(AsistenteUsoDiario.solicitudes < limite_diario)
    incremento = (
        update(AsistenteUsoDiario)
        .where(*condiciones)
        .values(solicitudes=AsistenteUsoDiario.solicitudes + 1)
    )
    try:
        _asegurar_fila_uso(db, fecha_reserva)
        resultado = db.execute(incremento)
        db.commit()
        return resultado.rowcount > 0
    except SQLAlchemyError:
        db.rollback()
        raise


def liberar_solicitud(
    db: Session, *, intentos: int = 2, fecha: str | None = None
) -> bool:
    """Devuelve el lugar reservado; reintenta y registra si no puede hacerlo."""
    fecha_liberacion = fecha or fecha_utc()
    intentos = max(1, intentos)
    for intento in range(1, intentos + 1):
        try:
            db.execute(
                update(AsistenteUsoDiario)
                .where(
                    AsistenteUsoDiario.fecha == fecha_liberacion,
                    AsistenteUsoDiario.solicitudes > 0,
                )
                .values(solicitudes=AsistenteUsoDiario.solicitudes - 1)
            )
            db.commit()
            return True
        except SQLAlchemyError:
            try:
                db.rollback()
            except SQLAlchemyError:
                pass
            if intento >= intentos:
                log.error(
                    "asistente_cupo_liberacion_perdida fecha=%s intentos=%s",
                    fecha_liberacion,
                    intento,
                )
                raise
    return False


def _fotos_de_respuesta(
    fotos: list[FotoAsistente],
    usar_vision: bool,
    idioma: str | None = None,
) -> dict:
    if not fotos:
        return {}
    datos = {
        "fotos": [
            {
                "nombre": foto.nombre,
                "mime": foto.mime,
                "size": foto.size,
                "enviada_al_modelo": usar_vision,
            }
            for foto in fotos
        ]
    }
    if not usar_vision:
        datos["aviso_fotos"] = i18n.traducir(
            _idioma(idioma), "asistente.fotos_sin_vision"
        )
    return datos


def _plataforma_habilitada_ahora() -> bool:
    """Lee el interruptor maestro en una sesión fresca justo antes del modelo."""
    with SessionLocal() as fresca:
        reg = fresca.get(AsistenteConfig, 1)
        return True if reg is None else bool(reg.habilitado)


def _snapshot_usuario(usuario) -> dict:
    """Snapshot estable para eventos y políticas; nunca incluye datos privados."""
    if usuario is None:
        return {
            "username": "anonimo",
            "user_id": None,
            "rol": "",
            "conjunto_id": None,
            "conjunto": "",
        }
    try:
        conjunto = getattr(usuario, "conjunto", None)
    except Exception:
        conjunto = None
    return {
        "username": ((getattr(usuario, "username", "") or "").strip()[:50]) or "anonimo",
        "user_id": getattr(usuario, "id", None),
        "rol": (getattr(usuario, "role", "") or "").strip()[:20],
        "conjunto_id": getattr(usuario, "conjunto_id", None),
        "conjunto": (getattr(conjunto, "name", "") or "").strip()[:120],
    }


def _registrar_evento_asistente(
    snapshot: dict,
    *,
    modelo: str,
    estado: str,
    motivo: str = "",
    tokens_entrada: int = 0,
    tokens_salida: int = 0,
    tokens_total: int | None = None,
    costo_usd=0,
    latencia_ms: int = 0,
    demorada: bool = False,
    allowance_efectiva: int | None = None,
    retry_after: int | None = None,
    ahora=None,
    clave_origen: str = "plataforma",
) -> None:
    asistente_presupuesto.registrar_evento_uso(
        username=snapshot["username"],
        rol=snapshot["rol"],
        user_id=snapshot["user_id"],
        conjunto_id=snapshot["conjunto_id"],
        conjunto=snapshot["conjunto"],
        modelo=modelo,
        estado=estado,
        motivo=motivo,
        tokens_entrada=tokens_entrada,
        tokens_salida=tokens_salida,
        tokens_total=tokens_total,
        costo_usd=costo_usd,
        latencia_ms=latencia_ms,
        demorada=demorada,
        allowance_efectiva=allowance_efectiva,
        retry_after=retry_after,
        ahora=ahora,
        clave_origen=clave_origen,
    )


def responder_pregunta(
    db: Session,
    pregunta: str,
    *,
    idioma: str | None = None,
    fotos: list[FotoAsistente] | None = None,
    usuario=None,
) -> dict:
    """Responde una pregunta: cupo, límites, wiki, recuperación y modelo.

    Las preguntas sin cobertura no llaman al modelo ni consumen cupo y no
    generan evento de uso. Cada llamada al modelo, rechazo, demora o error
    registra un evento con usuario/rol/conjunto, tokens, costo, latencia y
    estado; nunca guarda la pregunta ni la respuesta. Los límites por usuario
    y presupuesto responden con `LimiteAsistente` (429 con `Retry-After`) sin
    dormir al worker. Las fotos ya vienen validadas y nunca se persisten.
    La contabilidad del cupo usa sesiones cortas propias con `SessionLocal`
    para no confirmar ni descartar cambios ajenos en `db`.
    """
    idioma_actual = _idioma(idioma)
    pregunta = (pregunta or "").strip()
    if not pregunta:
        raise AsistenteInvalido(
            i18n.traducir(idioma_actual, "asistente.pregunta_requerida")
        )
    if len(pregunta) > MAX_PREGUNTA:
        raise AsistenteInvalido(
            i18n.traducir(
                idioma_actual,
                "asistente.pregunta_larga",
                max=MAX_PREGUNTA,
            )
        )
    resolucion = asistente_conjunto.resolver_para_usuario(db, usuario)
    estado = estado_publico(db, resolucion=resolucion)
    if not estado["habilitado"]:
        raise AsistenteDesactivado(
            i18n.traducir(idioma_actual, "asistente.desactivado")
        )
    if estado["motivo"] == "api_key_ilegible":
        raise ClavePropiaIlegible(
            i18n.traducir(idioma_actual, "asistente.clave_propia_ilegible")
        )
    if not estado["modelo_configurado"]:
        raise ModeloNoConfigurado(texto_sin_disponibilidad(idioma_actual))
    ahora = utcnow()
    snapshot = _snapshot_usuario(usuario)
    reg = resolucion.config
    config_modelo = resolucion.configuracion_modelo
    modelo_actual = config_modelo["modelo"]
    scope_conjunto_id = resolucion.scope_conjunto_id
    scope_clave_origen = resolucion.scope_clave_origen
    politica = asistente_presupuesto.obtener_politica(
        db, snapshot["username"], user_id=snapshot["user_id"]
    )
    contexto = asistente_presupuesto.construir_contexto(
        db,
        config=reg,
        ahora=ahora,
        conjunto_id=scope_conjunto_id,
        clave_origen=scope_clave_origen,
    )
    override = (
        int(politica.allowance_diaria)
        if politica is not None and politica.allowance_diaria is not None
        else None
    )
    allowance_efectiva = asistente_presupuesto.calcular_allowance_efectiva(
        reg, contexto, override
    )
    motivos_presupuesto = asistente_presupuesto.motivos_presupuesto_agotado(
        reg, contexto
    )
    presupuesto_duro = bool(getattr(reg, "presupuesto_duro", False))
    if motivos_presupuesto and not presupuesto_duro:
        log.warning(
            "asistente_presupuesto_suave_excedido usuario=%s motivos=%s tokens_mes=%s costo_mes=%s",
            snapshot["username"],
            ",".join(motivos_presupuesto),
            contexto.tokens_mes,
            asistente_presupuesto.formatear_usd(contexto.costo_mes),
        )
    conjunto_contar = (
        scope_conjunto_id
        if resolucion.es_propia
        else snapshot["conjunto_id"]
    )
    solicitudes_ok_hoy = asistente_presupuesto.contar_eventos_usuario(
        db,
        snapshot["username"],
        contexto.fecha_utc,
        estados=("ok",),
        conjunto_id=conjunto_contar,
        clave_origen=scope_clave_origen,
    )
    intentos_hoy = asistente_presupuesto.contar_eventos_usuario(
        db,
        snapshot["username"],
        contexto.fecha_utc,
        estados=("ok", "error"),
        conjunto_id=conjunto_contar,
        clave_origen=scope_clave_origen,
    )
    precios = asistente_presupuesto.precios_por_modelo(
        db,
        conjunto_id=(
            resolucion.conjunto_id if resolucion.es_propia else None
        ),
    )
    if estado["cupo_agotado"]:
        _registrar_evento_asistente(
            snapshot,
            modelo=modelo_actual,
            estado="rechazada",
            motivo="cupo_agotado",
            allowance_efectiva=allowance_efectiva,
            retry_after=asistente_presupuesto.segundos_hasta_medianoche(ahora),
            ahora=ahora,
            clave_origen=scope_clave_origen,
        )
        raise CupoAgotado(
            i18n.traducir(idioma_actual, "asistente.cupo_agotado")
        )
    decision = asistente_presupuesto.evaluar_limites(
        ahora=ahora,
        allowance_efectiva=allowance_efectiva,
        penalizacion_hasta=(
            politica.penalizacion_hasta if politica is not None else None
        ),
        delay_segundos_usuario=(
            int(politica.delay_segundos or 0) if politica is not None else 0
        ),
        solicitudes_ok_hoy=solicitudes_ok_hoy,
        intentos_hoy=intentos_hoy,
        delay_umbral_solicitudes=int(
            getattr(reg, "delay_umbral_solicitudes", 0) or 0
        ),
        delay_segundos_global=int(getattr(reg, "delay_segundos", 0) or 0),
        presupuesto_duro=presupuesto_duro,
        presupuesto_agotado=bool(motivos_presupuesto),
    )
    if not decision.permitido:
        _registrar_evento_asistente(
            snapshot,
            modelo=modelo_actual,
            estado=decision.estado_evento,
            motivo=decision.motivo,
            demorada=decision.estado_evento == "demorada",
            allowance_efectiva=allowance_efectiva,
            retry_after=decision.retry_after,
            ahora=ahora,
            clave_origen=scope_clave_origen,
        )
        raise LimiteAsistente(
            estado_evento=decision.estado_evento,
            motivo=decision.motivo,
            retry_after=decision.retry_after,
            allowance_efectiva=allowance_efectiva,
            clave_mensaje=decision.clave_mensaje,
            parametros=decision.parametros,
            idioma=idioma_actual,
        )

    paginas = obtener_paginas()
    preferidas = paginas_para_idioma(paginas, idioma_actual)
    resultados = recuperar(pregunta, preferidas)
    if not resultados and len(preferidas) < len(paginas):
        otras = [p for p in paginas if p not in preferidas]
        resultados = recuperar(pregunta, otras)
    vision = modelo_soporta_vision()
    fotos_actuales = fotos or []
    if not resultados:
        respuesta_sin = {
            "texto": texto_sin_cobertura(idioma_actual),
            "referencias": [],
            "sin_cobertura": True,
            "imagenes": [],
            **_fotos_de_respuesta(fotos_actuales, vision, idioma_actual),
        }
        return {
            "respuesta": respuesta_sin,
            "estado": estado_publico(db, usuario=usuario),
        }

    usa_cupo_plataforma = not resolucion.es_propia
    fecha_reserva = fecha_utc()
    # Desde aquí solo se usan valores planos ya cargados (config_modelo,
    # modelo_actual, precios, snapshot y scope) más una sesión nueva para los
    # eventos; no se tocan atributos ORM de la sesión cerrada.
    db.close()
    reservado = True
    if usa_cupo_plataforma:
        with SessionLocal() as cupo_db:
            reservado = reservar_solicitud(
                cupo_db, idioma=idioma_actual, fecha=fecha_reserva
            )
    if not reservado:
        _registrar_evento_asistente(
            snapshot,
            modelo=modelo_actual,
            estado="rechazada",
            motivo="cupo_agotado",
            allowance_efectiva=allowance_efectiva,
            retry_after=asistente_presupuesto.segundos_hasta_medianoche(ahora),
            ahora=ahora,
            clave_origen=scope_clave_origen,
        )
        raise CupoAgotado(
            i18n.traducir(idioma_actual, "asistente.cupo_agotado")
        )

    exito = False
    respuesta: dict | None = None
    inicio_llamada = time.perf_counter()
    uso = {"tokens_entrada": 0, "tokens_salida": 0, "tokens_total": 0}
    try:
        mensajes = construir_mensajes(
            pregunta,
            resultados,
            idioma=idioma_actual,
            fotos=fotos_actuales,
            usar_vision=vision,
        )
        _uso_ultima_llamada.set(None)
        if not _plataforma_habilitada_ahora():
            raise AsistenteDesactivado(
                i18n.traducir(idioma_actual, "asistente.desactivado")
            )
        contenido = llamar_modelo(
            mensajes,
            url=config_modelo["url"],
            api_key=config_modelo["api_key"],
            modelo=config_modelo["modelo"],
        )
        capturado = consumir_uso_llamada()
        if capturado:
            uso = capturado
        datos = _extraer_json(contenido)
        paginas_por_slug = {pagina.slug: pagina for pagina in paginas}
        respuesta = validar_respuesta_modelo(
            datos, paginas_por_slug, idioma=idioma_actual
        )
        respuesta.update(_fotos_de_respuesta(fotos_actuales, vision, idioma_actual))
        exito = True
    except AsistenteDesactivado:
        _registrar_evento_asistente(
            snapshot,
            modelo=modelo_actual,
            estado="rechazada",
            motivo="desactivado",
            allowance_efectiva=allowance_efectiva,
            ahora=ahora,
            clave_origen=scope_clave_origen,
        )
        raise
    except ModeloError:
        capturado = consumir_uso_llamada()
        if capturado:
            uso = capturado
        _registrar_evento_asistente(
            snapshot,
            modelo=modelo_actual,
            estado="error",
            motivo="modelo_error",
            tokens_entrada=uso.get("tokens_entrada", 0),
            tokens_salida=uso.get("tokens_salida", 0),
            tokens_total=uso.get("tokens_total", 0),
            costo_usd=asistente_presupuesto.calcular_costo_modelo(
                modelo_actual, uso, precios
            ),
            latencia_ms=int((time.perf_counter() - inicio_llamada) * 1000),
            allowance_efectiva=allowance_efectiva,
            ahora=ahora,
            clave_origen=scope_clave_origen,
        )
        raise
    except Exception:
        capturado = consumir_uso_llamada()
        if capturado:
            uso = capturado
        _registrar_evento_asistente(
            snapshot,
            modelo=modelo_actual,
            estado="error",
            motivo="error_interno",
            tokens_entrada=uso.get("tokens_entrada", 0),
            tokens_salida=uso.get("tokens_salida", 0),
            tokens_total=uso.get("tokens_total", 0),
            costo_usd=asistente_presupuesto.calcular_costo_modelo(
                modelo_actual, uso, precios
            ),
            latencia_ms=int((time.perf_counter() - inicio_llamada) * 1000),
            allowance_efectiva=allowance_efectiva,
            ahora=ahora,
            clave_origen=scope_clave_origen,
        )
        raise
    finally:
        if not exito and usa_cupo_plataforma:
            try:
                with SessionLocal() as cupo_db:
                    liberar_solicitud(cupo_db, fecha=fecha_reserva)
            except SQLAlchemyError as exc:
                log.warning(
                    "asistente_cupo_liberacion_fallida fecha=%s tipo=%s",
                    fecha_reserva,
                    type(exc).__name__,
                )

    if respuesta is None:
        raise ModeloError("No se pudo obtener la respuesta del asistente")
    _registrar_evento_asistente(
        snapshot,
        modelo=modelo_actual,
        estado="ok",
        tokens_entrada=uso.get("tokens_entrada", 0),
        tokens_salida=uso.get("tokens_salida", 0),
        tokens_total=uso.get("tokens_total", 0),
        costo_usd=asistente_presupuesto.calcular_costo_modelo(
            modelo_actual, uso, precios
        ),
        latencia_ms=int((time.perf_counter() - inicio_llamada) * 1000),
        allowance_efectiva=allowance_efectiva,
        ahora=ahora,
        clave_origen=scope_clave_origen,
    )
    log.info(
        "asistente_respuesta refs=%s sin_cobertura=%s",
        len(respuesta["referencias"]),
        respuesta["sin_cobertura"],
    )
    with SessionLocal() as estado_db:
        resolucion_final = asistente_conjunto.resolver_por_conjunto(
            estado_db, scope_conjunto_id
        )
        estado_final = estado_publico(estado_db, resolucion=resolucion_final)
    return {
        "respuesta": respuesta,
        "estado": estado_final,
    }


# --- Evaluador del conjunto de preguntas ---


def _slug_wiki_desde_url(destino: str) -> str | None:
    """Slug de una URL de la wiki; None si el enlace apunta fuera de ella."""
    if not destino.lower().startswith(_URL_WIKI_PREFIJO.lower()):
        return None
    resto = destino[len(_URL_WIKI_PREFIJO) :]
    slug = unquote(resto.split("#", 1)[0].split("?", 1)[0]).strip("/")
    return slug or None


def evaluar_respuesta(
    respuesta: dict,
    paginas_existentes: set[str],
    *,
    paginas_esperadas: list[str] | None = None,
    fuera_de_wiki: bool = False,
) -> tuple[bool, str]:
    """Utilidad de evaluación de QA contra la wiki real (no la ejecuta la API).

    - Falla si cita cualquier slug inexistente, enlace externo o URL maliciosa
      (referencia estructurada o enlace Markdown/URL en el texto).
    - En preguntas cubiertas, pasa si al menos una referencia es una página
      esperada existente y la respuesta no es de no cobertura.
    - En preguntas fuera de la wiki, pasa si no cita páginas, dice que no
      tiene la información y remite a `/soporte`.
    """
    if not isinstance(respuesta, dict):
        return False, "la respuesta no es un objeto"
    referencias = respuesta.get("referencias") or []
    slugs: list[str] = []
    if isinstance(referencias, list):
        for referencia in referencias:
            if isinstance(referencia, dict) and isinstance(referencia.get("slug"), str):
                slugs.append(referencia["slug"])
            elif isinstance(referencia, str):
                slugs.append(referencia)
    inventadas = sorted({slug for slug in slugs if slug not in paginas_existentes})
    if inventadas:
        return False, "referencias inexistentes: " + ", ".join(inventadas)

    texto = respuesta.get("texto") if isinstance(respuesta.get("texto"), str) else ""
    for destino in _MD_ENLACE_RE.findall(texto):
        limpio = destino.strip()
        slug = None
        if not limpio or limpio.startswith("#"):
            continue
        if "://" in limpio:
            slug = _slug_wiki_desde_url(limpio)
            if slug is None:
                return False, f"enlace externo no permitido en el texto: {limpio}"
        elif limpio.lower().startswith(("mailto:", "javascript:", "data:")):
            return False, f"enlace no permitido en el texto: {limpio}"
        else:
            slug = unquote(limpio.split("#", 1)[0].split("?", 1)[0])
            if slug.startswith("/wiki/"):
                slug = slug[len("/wiki/") :]
            elif slug.startswith("wiki/"):
                slug = slug[len("wiki/") :]
            if slug.endswith(".md"):
                slug = slug[:-3]
        if slug and slug not in paginas_existentes:
            return False, f"enlace inventado en el texto: {slug}"
    for destino in _URL_HTTP_RE.findall(texto):
        url = _limpiar_destino_url(destino)
        slug = _slug_wiki_desde_url(url)
        if slug is None:
            return False, f"enlace externo no permitido en el texto: {url}"
        if slug not in paginas_existentes:
            return False, f"enlace inventado en el texto: {slug}"

    if fuera_de_wiki:
        if slugs:
            return False, "una pregunta fuera de la wiki no debe citar páginas"
        normalizado = _normalizar(texto)
        if (
            "no tengo" not in normalizado
            and "i don't have" not in normalizado
            and "i do not have" not in normalizado
        ):
            return False, "debe indicar que no tiene la información"
        if "/soporte" not in texto:
            return False, "debe remitir a /soporte"
        return True, "ok"

    if not texto.strip():
        return False, "respuesta vacía"
    if respuesta.get("sin_cobertura"):
        return False, "respondió sin cobertura"
    esperadas = [
        slug for slug in (paginas_esperadas or []) if slug in paginas_existentes
    ]
    if not esperadas:
        return False, "el conjunto de preguntas no tiene una página esperada existente"
    if not any(slug in slugs for slug in esperadas):
        return False, "ninguna referencia coincide con la página esperada"
    return True, "ok"
