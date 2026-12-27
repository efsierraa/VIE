"""Catálogos de mensajes por idioma y helpers de traducción.

Cada idioma disponible tiene su archivo JSON en `app/i18n/<idioma>.json` con
claves estables y planas. `es` es el idioma por defecto y el respaldo cuando
falta una clave o llega un idioma no soportado.

Los textos pueden incluir marcadores con llaves (`{nombre}`) que se rellenan con
los parámetros que recibe `t()`. Las plantillas y el JavaScript usan las mismas
claves: el JavaScript las recibe desde `/i18n/<idioma>.js`.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import threading
from contextvars import ContextVar, Token
from html.parser import HTMLParser
from http.cookies import CookieError, SimpleCookie
from pathlib import Path

from markupsafe import Markup

# Códigos de dos letras: el selector de la cabecera muestra codigo.upper() como sigla.
IDIOMAS = ("es", "en", "pt", "fr")
IDIOMA_POR_DEFECTO = "es"
COOKIE_IDIOMA = "vie_idioma"
BANDERAS_IDIOMA = {
    "es": "/static/bandera-es.svg",
    "en": "/static/bandera-us.svg",
    "pt": "/static/bandera-br.svg",
    "fr": "/static/bandera-ca.svg",
}
LANG_HTML = {"es": "es", "en": "en-US", "pt": "pt-BR", "fr": "fr-CA"}
# `Intl.NumberFormat("fr-CA")` agrupa con U+00A0 (espacio duro), verificado con Node 24.
SEPARADORES_MILES = {"es": ".", "en": ",", "pt": ".", "fr": "\u00a0"}
if (
    set(BANDERAS_IDIOMA) != set(IDIOMAS)
    or set(LANG_HTML) != set(IDIOMAS)
    or set(SEPARADORES_MILES) != set(IDIOMAS)
):
    raise ValueError(
        "BANDERAS_IDIOMA, LANG_HTML y SEPARADORES_MILES deben cubrir exactamente IDIOMAS"
    )
MAX_EDAD_COOKIE_IDIOMA = 60 * 60 * 24 * 365

_DIRECTORIO = Path(__file__).with_name("i18n")
_PATRON_MARCADOR = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_idioma_contexto: ContextVar[str | None] = ContextVar("vie_idioma", default=None)

_cache_catalogos: dict[str, dict[str, str]] | None = None
_cache_indice_es: dict[str, str] | None = None
_cache_versiones: dict[str, str] = {}
_cache_js: dict[str, str] = {}
_cache_lock = threading.RLock()


def normalizar_idioma(valor: str | None) -> str:
    """Devuelve un idioma soportado; cualquier otro valor cae al predeterminado."""
    idioma = (valor or "").strip().lower()
    return idioma if idioma in IDIOMAS else IDIOMA_POR_DEFECTO


def idioma_de_destinatario(
    preferencia: str | None = None, contexto: str | None = None
) -> str:
    """Idioma de un aviso fuera de la interfaz (#315).

    Usa la preferencia guardada del destinatario si es un código soportado;
    si no la hay, el idioma del request o contexto cuando existe; si tampoco,
    español. `normalizar_idioma` no sirve aquí porque un valor inválido no debe
    tapar un contexto válido.
    """
    for valor in (preferencia, contexto):
        idioma = (valor or "").strip().lower()
        if idioma in IDIOMAS:
            return idioma
    return IDIOMA_POR_DEFECTO


def _cargar_desde_disco() -> dict[str, dict[str, str]]:
    catalogos: dict[str, dict[str, str]] = {}
    for idioma in IDIOMAS:
        ruta = _DIRECTORIO / f"{idioma}.json"
        with ruta.open(encoding="utf-8") as archivo:
            datos = json.load(archivo)
        if not isinstance(datos, dict):
            raise ValueError(f"El catálogo {ruta} debe ser un objeto JSON")
        catalogos[idioma] = {str(clave): str(valor) for clave, valor in datos.items()}
    validar_catalogos(catalogos)
    return catalogos


def catalogos() -> dict[str, dict[str, str]]:
    """Catálogos cargados una sola vez (todos los idiomas disponibles)."""
    global _cache_catalogos
    if _cache_catalogos is None:
        with _cache_lock:
            if _cache_catalogos is None:
                _cache_catalogos = _cargar_desde_disco()
    return _cache_catalogos


def recargar_catalogos() -> dict[str, dict[str, str]]:
    """Útil en pruebas de validación: olvida la caché y vuelve a leer el disco."""
    global _cache_catalogos, _cache_indice_es
    with _cache_lock:
        _cache_catalogos = None
        _cache_indice_es = None
        _cache_versiones.clear()
        _cache_js.clear()
    return catalogos()


def _marcadores(texto: str) -> set[str]:
    return set(_PATRON_MARCADOR.findall(texto))


def validar_catalogos(catalogos_validar: dict[str, dict[str, str]] | None = None) -> None:
    """Valida paridad de claves, valores no vacíos y marcadores consistentes.

    Falla con un `ValueError` que enumera las diferencias: una clave que exista
    en un idioma y falte en otro, un texto vacío o un marcador `{x}` que no
    coincida entre traducciones.
    """
    datos = catalogos_validar if catalogos_validar is not None else _cargar_desde_disco()
    problemas: list[str] = []
    tiene_referencia = IDIOMA_POR_DEFECTO in datos
    if not tiene_referencia:
        problemas.append(f"falta el idioma por defecto '{IDIOMA_POR_DEFECTO}'")
    referencia = datos.get(IDIOMA_POR_DEFECTO, {})
    presentes: list[str] = []
    for idioma in IDIOMAS:
        if idioma not in datos:
            problemas.append(f"falta el catálogo '{idioma}'")
            continue
        presentes.append(idioma)
        for clave, valor in datos[idioma].items():
            if not clave.strip():
                problemas.append(f"{idioma}: clave vacía")
            if not str(valor).strip():
                problemas.append(f"{idioma}: '{clave}' está vacío")
        if not tiene_referencia or idioma == IDIOMA_POR_DEFECTO:
            continue
        faltan = sorted(set(referencia) - set(datos[idioma]))
        sobran = sorted(set(datos[idioma]) - set(referencia))
        if faltan:
            problemas.append(f"{idioma}: faltan claves de es: {', '.join(faltan)}")
        if sobran:
            problemas.append(f"{idioma}: claves que no están en es: {', '.join(sobran)}")
    if tiene_referencia:
        for clave, valor_es in referencia.items():
            marcadores_es = _marcadores(valor_es)
            for idioma in presentes:
                if idioma == IDIOMA_POR_DEFECTO:
                    continue
                valor = datos[idioma].get(clave)
                if valor is None:
                    continue
                if _marcadores(valor) != marcadores_es:
                    problemas.append(
                        f"{idioma}: '{clave}' tiene marcadores {sorted(_marcadores(valor))} "
                        f"y en es se espera {sorted(marcadores_es)}"
                    )
    if problemas:
        raise ValueError("Catálogos inválidos: " + "; ".join(problemas))


def idioma_de_request(request) -> str:
    return normalizar_idioma(request.cookies.get(COOKIE_IDIOMA) if request is not None else None)


def idioma_de_scope(scope: dict) -> str:
    """Idioma desde una cookie en un scope ASGI (middleware antes de Request)."""
    cabeceras = scope.get("headers") or []
    valores = [valor for nombre, valor in cabeceras if nombre.lower() == b"cookie"]
    if not valores:
        return IDIOMA_POR_DEFECTO
    cookie = SimpleCookie()
    try:
        cookie.load(b"; ".join(valores).decode("latin-1"))
    except (CookieError, ValueError):
        return IDIOMA_POR_DEFECTO
    return normalizar_idioma(cookie.get(COOKIE_IDIOMA).value if COOKIE_IDIOMA in cookie else None)


def formatear_entero(valor: int | str | None, idioma: str | None = None) -> str:
    """Entero con separador de miles según el idioma activo o indicado.

    Acepta un entero o una cadena numérica; `None`, vacío o un valor no
    convertible devuelven cadena vacía para no mostrar un 0 engañoso.
    """
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return ""
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return ""
    codigo = normalizar_idioma(idioma) if idioma is not None else idioma_contexto()
    signo = "-" if numero < 0 else ""
    agrupado = f"{abs(numero):,}".split(",")
    return signo + SEPARADORES_MILES[codigo].join(agrupado)


def idioma_contexto() -> str:
    return normalizar_idioma(_idioma_contexto.get())


def establecer_idioma_contexto(idioma: str | None) -> Token:
    return _idioma_contexto.set(normalizar_idioma(idioma))


def idioma_contexto_bruto() -> str | None:
    return _idioma_contexto.get()


def restaurar_idioma_contexto(token: Token, idioma_anterior: str | None) -> None:
    """Restaura el valor anterior con el token del `ContextVar`.

    Si el handler corre en otra tarea (`BaseHTTPMiddleware`), `reset()` puede
    lanzar `ValueError`; en ese caso se recupera el valor crudo anterior.
    """
    try:
        _idioma_contexto.reset(token)
    except ValueError:
        _idioma_contexto.set(idioma_anterior)


def _interpolar(texto: str, parametros: dict) -> str:
    if not parametros:
        return texto
    return _PATRON_MARCADOR.sub(
        lambda coincidencia: str(parametros.get(coincidencia.group(1), coincidencia.group(0))),
        texto,
    )


def traducir(idioma: str | None, clave: str, **parametros) -> str:
    """Traduce una clave con fallback al idioma por defecto y a la propia clave."""
    idioma = normalizar_idioma(idioma)
    datos = catalogos()
    texto = datos.get(idioma, {}).get(clave)
    if texto is None:
        texto = datos.get(IDIOMA_POR_DEFECTO, {}).get(clave, clave)
    return _interpolar(texto, parametros)


def t(clave: str, **parametros) -> str:
    """Traducción en el idioma activo del request (contextvar)."""
    return traducir(idioma_contexto(), clave, **parametros)


def tr(request, clave: str, **parametros) -> str:
    """Traducción explícita para el request dado."""
    return traducir(idioma_de_request(request), clave, **parametros)


def clave_existe(clave: str, idioma: str | None = None) -> bool:
    if idioma is not None:
        return clave in catalogos().get(normalizar_idioma(idioma), {})
    return any(clave in datos for datos in catalogos().values())


def _indice_es() -> dict[str, str]:
    """Índice inverso del catálogo español para traducir detalles legados.

    Algunos errores del backend llegan como texto listo para mostrar; si ese
    texto es exactamente el valor español de una clave, se traduce igual que si
    el código hubiera usado la clave. Las claves nuevas deben usarse directo.
    """
    global _cache_indice_es
    if _cache_indice_es is None:
        with _cache_lock:
            if _cache_indice_es is None:
                datos = catalogos()
                otros = [idioma for idioma in IDIOMAS if idioma != IDIOMA_POR_DEFECTO]
                indice: dict[str, str] = {}
                ambiguos: set[str] = set()
                for clave, valor in datos.get(IDIOMA_POR_DEFECTO, {}).items():
                    if valor in indice:
                        previa = indice[valor]
                        if any(
                            datos.get(idioma, {}).get(previa) != datos.get(idioma, {}).get(clave)
                            for idioma in otros
                        ):
                            ambiguos.add(valor)
                        continue
                    indice[valor] = clave
                for valor in ambiguos:
                    indice.pop(valor, None)
                _cache_indice_es = indice
    return _cache_indice_es


def traducir_detalle(idioma: str | None, detalle):
    """Traduce una clave, un texto español del catálogo o deja el detalle igual."""
    if not isinstance(detalle, str):
        return detalle
    idioma = normalizar_idioma(idioma)
    if detalle in catalogos().get(IDIOMA_POR_DEFECTO, {}):
        return traducir(idioma, detalle)
    clave = _indice_es().get(detalle)
    if clave is not None:
        return traducir(idioma, clave)
    return detalle


def version_catalogo(idioma: str) -> str:
    """Hash corto del catálogo para invalidar el script en caché."""
    idioma = normalizar_idioma(idioma)
    if idioma not in _cache_versiones:
        with _cache_lock:
            if idioma not in _cache_versiones:
                datos = catalogos().get(idioma, {})
                serializado = json.dumps(datos, ensure_ascii=False, sort_keys=True)
                _cache_versiones[idioma] = hashlib.sha256(serializado.encode("utf-8")).hexdigest()[:10]
    return _cache_versiones[idioma]


def contexto_plantilla(request) -> dict:
    """Variables que reciben todas las plantillas: idioma, t y catálogo.

    El idioma sale del ContextVar que fija `idioma_activo`; así plantillas,
    JavaScript y Python comparten una única fuente de verdad por request.
    """
    idioma = idioma_contexto()
    datos = catalogos().get(idioma, {})
    estado = getattr(request, "state", None)
    csp_nonce = getattr(estado, "csp_nonce", "") or ""
    return {
        "idioma": idioma,
        "lang_html": LANG_HTML.get(idioma, idioma),
        "idiomas_disponibles": [
            (clave, traducir(idioma, f"idioma.nombre.{clave}")) for clave in IDIOMAS
        ],
        "banderas_idioma": BANDERAS_IDIOMA,
        "t": lambda clave, **parametros: traducir(idioma_contexto(), clave, **parametros),
        "catalogo_idioma": datos,
        "catalogo_version": version_catalogo(idioma),
        # La plantilla y el middleware comparten el contrato de la medición pública:
        # `csp_nonce` solo se genera en las rutas públicas y se copia al <script>.
        "medicion": bool(getattr(estado, "medicion", False)) and bool(csp_nonce),
        "csp_nonce": csp_nonce,
    }


_TAGS_CATALOGO = frozenset({"strong", "em", "code", "a", "br", "wbr"})


def _atributos_html_seguros(tag: str, attrs: list[tuple[str, str | None]]) -> list[tuple[str, str]] | None:
    valores = {nombre.lower(): (valor or "") for nombre, valor in attrs}
    if tag == "a":
        href = valores.get("href", "")
        if (
            not re.fullmatch(r"^/(?!/)[A-Za-z0-9/._~!$&'()*+,;=:@?%\[\]-]*$", href)
            or re.search(r"%2f|%5c|%2e%2e", href, re.IGNORECASE)
        ):
            return None
        validos = [("href", href)]
        if valores.get("class") == "small":
            validos.append(("class", "small"))
        descarga = valores.get("download", "")
        if re.fullmatch(r"[A-Za-z0-9._-]+", descarga):
            validos.append(("download", descarga))
        return validos
    if tag == "code" and valores.get("class") == "bloque":
        return [("class", "bloque")]
    return []


class _SanitizadorCatalogo(HTMLParser):
    """Permite solo el marcado editorial que usan los catálogos."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.partes: list[str] = []
        self.abiertas: list[str] = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag not in _TAGS_CATALOGO:
            return
        validos = _atributos_html_seguros(tag, attrs)
        if validos is None:
            return
        atributos = "".join(
            f' {nombre}="{html.escape(valor, quote=True)}"' for nombre, valor in validos
        )
        self.partes.append(f"<{tag}{atributos}>")
        if tag not in ("br", "wbr"):
            self.abiertas.append(tag)

    def handle_startendtag(self, tag, attrs):
        tag = tag.lower()
        self.handle_starttag(tag, attrs)
        if tag not in ("br", "wbr"):
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag not in self.abiertas:
            return
        while self.abiertas:
            ultimo = self.abiertas.pop()
            self.partes.append(f"</{ultimo}>")
            if ultimo == tag:
                break

    def handle_data(self, data):
        self.partes.append(html.escape(data, quote=True))

    def handle_comment(self, data):
        return

    def resultado(self) -> Markup:
        while self.abiertas:
            self.partes.append(f"</{self.abiertas.pop()}>")
        return Markup("".join(self.partes))


def html_catalogo(texto: str) -> Markup:
    """Sanitiza el HTML editorial de los catálogos (enlaces, negrillas, código).

    Solo debe usarse con claves estáticas o con parámetros ya escapados con
    `|e`; nunca con datos de usuario sin escape.
    """
    sanitizador = _SanitizadorCatalogo()
    sanitizador.feed(str(texto or ""))
    sanitizador.close()
    return sanitizador.resultado()


def catalogo_js(idioma: str) -> str:
    """Genera el script same-origin con el catálogo y el helper `t`."""
    idioma = normalizar_idioma(idioma)
    if idioma in _cache_js:
        return _cache_js[idioma]
    with _cache_lock:
        if idioma in _cache_js:
            return _cache_js[idioma]
        datos = catalogos().get(idioma, {})
    payload = (
        json.dumps(datos, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    script = (
        "(function () {\n"
        f"  window.VIE_IDIOMA = {json.dumps(idioma)};\n"
        f"  window.VIE_MENSAJES = {payload};\n"
        "  window.t = function (clave, parametros) {\n"
        "    var texto = window.VIE_MENSAJES[clave];\n"
        "    if (texto === undefined) texto = clave;\n"
        "    if (!parametros) return texto;\n"
        "    return texto.replace(/\\{([A-Za-z_][A-Za-z0-9_]*)\\}/g, function (coincidencia, nombre) {\n"
        "      return Object.prototype.hasOwnProperty.call(parametros, nombre)\n"
        "        ? String(parametros[nombre])\n"
        "        : coincidencia;\n"
        "    });\n"
        "  };\n"
        "})();\n"
    )
    with _cache_lock:
        _cache_js[idioma] = script
    return script
