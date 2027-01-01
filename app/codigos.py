"""Generación de pases en QR o Code128 y lectura del código de barras corto.

El formato efectivo es la configuración del conjunto (`conjuntos.formato_codigo`);
la administración lo elige y aplica a todos los roles del conjunto. El valor por
defecto es código de barras Code128 con el código corto y una marca de tiempo
base36. El QR lleva el token firmado. Al escanear se separa el código corto del
timestamp y se valida que corresponda a la vida del registro.
"""
import base64
import io
import logging
import os
import re
from datetime import timezone
from functools import lru_cache

import qrcode
from PIL import Image, ImageDraw, ImageFont

from app import i18n
from app.models import ROLE_ORG_ADMIN, ROLE_SUPERADMIN, Conjunto, User
from app.paises import perfil_seguro, zona_horaria_de, zona_horaria_efectiva

FORMATOS_CODIGO = ("qr", "barras")
FORMATO_DEFECTO = "barras"
_MARGEN_TIMESTAMP_MS = 300_000
_PATRON_CODIGO_CORTO = re.compile(r"^[A-Z0-9]{4,12}$")
log = logging.getLogger("vie")

# Anchos de barra/espacio (6 dígitos por símbolo, 106 símbolos) de Code128.
_PATRONES_TEXTO = (
    "212222222122222221121223121322131222122213122312132212221213221312231212112232122132122231113222"
    "123122123221223211221132221231213212223112312131311222321122321221312212322112322211212123212321"
    "232121111323131123131321112313132113132311211313231113231311112133112331132131113123113321133121"
    "313121211331231131213113213311213131311123311321331121312113312311332111314111221411431111111224"
    "111422121124121421141122141221112214112412122114122411142112142211241211221114413111241112134111"
    "111242121142121241114212124112124211411212421112421211212141214121412121111143111341131141114113"
    "114311411113411311113141114131311141411131211412211214211232"
)
_PATRONES = [tuple(int(c) for c in _PATRONES_TEXTO[i * 6:(i + 1) * 6]) for i in range(106)]
_STOP = (2, 3, 3, 1, 1, 1, 2)


def formato_codigo_valido(valor) -> bool:
    return valor in FORMATOS_CODIGO


def formato_efectivo(usuario: User | Conjunto) -> str:
    """Formato con el que se generan los códigos del conjunto de `usuario`.

    Acepta un `User` ligado a la sesión (lee `usuario.conjunto`) o directamente
    un `Conjunto`. Un User desconectado propaga `DetachedInstanceError` al leer
    la relación, en lugar de asumir un formato. Un usuario sin conjunto
    (superadministración o huérfano) usa `FORMATO_DEFECTO`; la elección es del
    conjunto y aplica a todos sus roles.
    """
    if isinstance(usuario, Conjunto):
        conjunto = usuario
    elif getattr(usuario, "role", None) == ROLE_ORG_ADMIN:
        conjunto = getattr(usuario, "_conjunto_activo", None)
    elif hasattr(usuario, "conjunto"):
        conjunto = usuario.conjunto
        if conjunto is None and getattr(usuario, "role", None) != ROLE_SUPERADMIN:
            log.debug(
                "formato_efectivo_usuario_sin_conjunto tipo=%s",
                type(usuario).__name__,
            )
    else:
        log.warning("formato_efectivo_sin_conjunto tipo=%s", type(usuario).__name__)
        conjunto = None
    formato = str(getattr(conjunto, "formato_codigo", None) or FORMATO_DEFECTO).strip().lower()
    if not formato_codigo_valido(formato):
        log.warning("formato_codigo desconocido %r; se usa %s", formato, FORMATO_DEFECTO)
        return FORMATO_DEFECTO
    return formato


def base36(numero: int) -> str:
    digitos = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    if numero == 0:
        return "0"
    salida = []
    while numero:
        numero, resto = divmod(numero, 36)
        salida.append(digitos[resto])
    return "".join(reversed(salida))


def milisegundos_utc(momento) -> int:
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return int(momento.timestamp() * 1000)


def codigo_barras_unico(short_code: str, momento) -> str:
    return f"{short_code.strip().upper()}-{base36(milisegundos_utc(momento))}"


_PATRON_CODIGO_BARRAS = re.compile(r"^([A-Z0-9]{4,12})-([0-9A-Z]{1,12})$")


def separar_codigo_barras(valor: str):
    """Devuelve (codigo_corto, timestamp_milisegundos|None) de un texto escaneado.

    Un código corto digitado sin sufijo conserva timestamp None; un texto con
    guion cuyo sufijo no cumple el patrón se rechaza completo (None, None).
    """
    texto = str(valor or "").strip().upper()
    coincide = _PATRON_CODIGO_BARRAS.fullmatch(texto)
    if coincide:
        try:
            return coincide.group(1), int(coincide.group(2), 36)
        except ValueError:
            return None, None
    if "-" in texto:
        return None, None
    return texto, None


def timestamp_codigo_valido(timestamp, desde, ahora=None, margen: int = _MARGEN_TIMESTAMP_MS) -> bool:
    """Valida la marca de tiempo del código de barras.

    El margen de 5 minutos cubre el desfase de reloj entre la emisión y el
    escaneo; no amplía la vigencia del pase ni del paquete, que se controla con
    `expires_at` y el estado del registro.
    """
    if timestamp is None:
        return True
    if ahora is None:
        from app.utils import utcnow
        ahora = utcnow()
    if milisegundos_utc(desde) - margen > timestamp:
        return False
    return timestamp <= milisegundos_utc(ahora) + margen


def qr_data_uri(text: str) -> str:
    img = qrcode.make(text, box_size=6, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


_FUENTE_LEYENDA_EMPAQUETADA = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "static",
    "fonts",
    "DejaVuSans-Bold.ttf",
)


@lru_cache(maxsize=4)
def _fuente_leyenda():
    """Fuente de la leyenda: DejaVu Sans Bold empaquetada, luego el sistema."""
    try:
        return ImageFont.truetype(_FUENTE_LEYENDA_EMPAQUETADA, 19)
    except OSError:
        pass
    for nombre in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(nombre, 19)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=19)
    except TypeError:
        return ImageFont.load_default()


def _lienzo_con_leyenda(imagen: Image.Image, lineas: list[str]) -> Image.Image:
    """Centra la imagen (QR o barras) y agrega las líneas de leyenda debajo."""
    qr = imagen.convert("RGB")
    fuente = _fuente_leyenda()
    medida = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    anchos = []
    for linea in lineas:
        caja = medida.textbbox((0, 0), linea, font=fuente)
        anchos.append(caja[2] - caja[0] + 32)
    ancho = max([qr.width] + anchos)
    margen_superior = 8
    alto_leyenda = 34 * len(lineas) + 16
    lienzo = Image.new(
        "RGB",
        (ancho, margen_superior + qr.height + alto_leyenda),
        "white",
    )
    lienzo.paste(qr, ((ancho - qr.width) // 2, margen_superior))
    dibujo = ImageDraw.Draw(lienzo)
    y = margen_superior + qr.height + 12
    for linea in lineas:
        caja = dibujo.textbbox((0, 0), linea, font=fuente)
        dibujo.text(((ancho - (caja[2] - caja[0])) // 2, y), linea, fill="black", font=fuente)
        y += 34
    return lienzo


def _png_bytes(imagen: Image.Image) -> bytes:
    buf = io.BytesIO()
    imagen.save(buf, format="PNG")
    return buf.getvalue()


def _data_uri_png(imagen: Image.Image) -> str:
    return "data:image/png;base64," + base64.b64encode(_png_bytes(imagen)).decode()


def nombre_archivo_pase(short_code: str | None, prefijo: str = "pase-vie") -> str:
    """Nombre de archivo PNG seguro para Content-Disposition."""
    codigo = str(short_code or "").strip().upper()
    if _PATRON_CODIGO_CORTO.fullmatch(codigo):
        return f"{prefijo}-{codigo}.png"
    return f"{prefijo}.png"


def _conjunto_de(usuario_o_conjunto) -> Conjunto | None:
    if isinstance(usuario_o_conjunto, Conjunto):
        return usuario_o_conjunto
    return getattr(usuario_o_conjunto, "conjunto", None)


def _vigencia_pase_local(visit, conjunto: Conjunto | None) -> str:
    valor = getattr(visit, "expires_at", None)
    if valor is None:
        return ""
    zona = (
        zona_horaria_efectiva(conjunto)
        if conjunto is not None
        else zona_horaria_de(perfil_seguro(None))
    )
    momento = valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)
    return momento.astimezone(zona).strftime("%d/%m/%Y %H:%M")


def lineas_leyenda_visita(
    visit,
    usuario_o_conjunto,
    *,
    destino: str = "",
    idioma: str | None = None,
) -> list[str]:
    """Leyenda mínima sin PII para imágenes de pases de visita.

    Incluye únicamente código corto, destino y vigencia en la zona horaria
    efectiva del conjunto; nunca nombre, documento, contacto, asunto ni rol
    libre, porque la imagen puede compartirse en apps de terceros.
    """
    traducir = (
        (lambda clave: i18n.traducir(idioma, clave))
        if idioma
        else i18n.t
    )
    lineas: list[str] = []
    short_code = getattr(visit, "short_code", None)
    if short_code:
        lineas.append(f"{traducir('comun.codigo')}: {short_code}")
    if destino:
        lineas.append(destino)
    vigencia = _vigencia_pase_local(visit, _conjunto_de(usuario_o_conjunto))
    if vigencia:
        lineas.append(f"{traducir('guarda.pase_vigencia')}: {vigencia}")
    return lineas


def qr_pase_png_bytes(token: str, lineas: list[str]) -> bytes:
    """Bytes PNG del QR del pase con quiet zone de 4 módulos y leyenda."""
    qr = qrcode.make(token, box_size=8, border=4).convert("RGB")
    return _png_bytes(_lienzo_con_leyenda(qr, lineas))


def qr_pase_data_uri(token: str, lineas: list[str]) -> str:
    """QR del pase con leyenda incrustada debajo: la imagen sola identifica el pase."""
    return "data:image/png;base64," + base64.b64encode(
        qr_pase_png_bytes(token, lineas)
    ).decode()


def _bits_code128_b(texto: str) -> list[int]:
    if any(ord(c) < 32 or ord(c) > 126 for c in texto):
        raise ValueError("El texto del código de barras debe ser ASCII imprimible")
    valores = [104] + [ord(c) - 32 for c in texto]
    chequeo = (valores[0] + sum(i * v for i, v in enumerate(valores) if i > 0)) % 103
    valores.append(chequeo)
    bits: list[int] = []
    for valor in valores:
        for k, ancho in enumerate(_PATRONES[valor]):
            bits.extend([1 if k % 2 == 0 else 0] * ancho)
    for k, ancho in enumerate(_STOP):
        bits.extend([1 if k % 2 == 0 else 0] * ancho)
    return bits


def barcode_pase_png_bytes(texto: str, lineas: list[str]) -> bytes:
    """Bytes PNG de Code128B con módulo 3 px, zona de silencio y leyenda."""
    bits = _bits_code128_b(texto)
    modulo = 3
    alto_barras = 120
    margen_modulos = 12
    ancho = (len(bits) + 2 * margen_modulos) * modulo
    alto = alto_barras + 28
    imagen = Image.new("RGB", (ancho, alto), "white")
    dibujo = ImageDraw.Draw(imagen)
    x0 = margen_modulos * modulo
    for i, bit in enumerate(bits):
        if bit:
            dibujo.rectangle([x0 + i * modulo, 14, x0 + (i + 1) * modulo - 1, 14 + alto_barras], fill="black")
    return _png_bytes(_lienzo_con_leyenda(imagen, lineas))


def barcode_pase_data_uri(texto: str, lineas: list[str]) -> str:
    """Code128B del texto con zona de silencio y leyenda, para pases y reclamos."""
    return "data:image/png;base64," + base64.b64encode(
        barcode_pase_png_bytes(texto, lineas)
    ).decode()


class CodigoCortoRequerido(Exception):
    """El formato barras necesita un código corto para generar el pase.

    Los routers que generan pases deben capturarla y mapearla a un 409
    (`imagen_codigo_pase`); no debe confundirse con errores `ValueError`
    internos de Code128.
    """


def codigo_pase_png_bytes(
    usuario,
    token: str,
    short_code: str | None,
    lineas: list[str],
    momento=None,
) -> tuple[bytes, str]:
    """Bytes PNG del pase según el formato efectivo del conjunto.

    Devuelve `(png_bytes, formato)`. En modo `barras` el contenido es el código
    corto con marca de tiempo (base36); si falta el código corto se levanta
    `CodigoCortoRequerido` en lugar de generar un QR que contradiga la
    configuración.
    """
    formato = formato_efectivo(usuario)
    if formato == "barras":
        codigo = str(short_code or "").strip()
        if not codigo:
            raise CodigoCortoRequerido("No se puede generar un código de barras sin código corto")
        if momento is None:
            from app.utils import utcnow
            momento = utcnow()
        contenido = codigo_barras_unico(codigo, momento)
        return barcode_pase_png_bytes(contenido, lineas), "barras"
    return qr_pase_png_bytes(token, lineas), "qr"


def codigo_pase_data_uri(usuario, token: str, short_code: str | None, lineas: list[str], momento=None):
    """Imagen del pase en data URI según el formato efectivo del conjunto."""
    png_bytes, formato = codigo_pase_png_bytes(
        usuario, token, short_code, lineas, momento=momento
    )
    return "data:image/png;base64," + base64.b64encode(png_bytes).decode(), formato
