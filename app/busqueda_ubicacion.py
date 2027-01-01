"""Búsqueda por términos clave sobre datos de ubicación configurables.

Las etiquetas de torre y apartamento son solo presentación
(``configuracion_conjunto``). Aquí se arma la lista de campos buscables con los
valores guardados y la etiqueta efectiva, sin reescribir datos ni construir
expresiones regulares con la etiqueta del conjunto.
"""

import re

from app import pii

MIN_LARGO_BUSQUEDA = 2
MAX_TOKENS_BUSQUEDA = 10
_PALABRA_RE = re.compile(r"[^\W_]+")


def _es_palabra_o_fragmento_etiqueta(token: str, partes: set[str]) -> bool:
    """True si el token es una palabra de la etiqueta o un fragmento suyo de 2+ letras."""
    return token in partes or (
        len(token) >= 2 and any(token in parte for parte in partes)
    )


def preparar_consulta(cfg: dict, q: str) -> tuple[list[str], bool]:
    """Devuelve (tokens normalizados, usar_etiqueta_en_campos).

    La etiqueta de torre se trata como prefijo opcional. Si la consulta tiene
    otros términos junto a la etiqueta o a un fragmento suyo (por ejemplo
    «Bloque 4» o «Blo 4 1005»), los campos compuestos con la etiqueta se
    incluyen para que el término coincida. Si todos los términos son palabras o
    fragmentos de la etiqueta («Bloque», «Torre Principal», «Blo», «Tor»), no se
    incluye el campo compuesto: así la etiqueta o su fragmento solos no listan
    a todos los residentes con torre.
    """
    palabras = [p for p in (q or "").strip().split() if p][:MAX_TOKENS_BUSQUEDA]
    tokens = [pii.normalizar_busqueda(p) for p in palabras]
    tokens = [token for token in tokens if token]
    if not cfg.get("usa_torre") or not tokens:
        return tokens, True
    partes_etiqueta = {
        parte
        for parte in pii.normalizar_busqueda(cfg.get("etiqueta_torre") or "").split()
        if parte
    }
    if not partes_etiqueta:
        return tokens, True
    if all(_es_palabra_o_fragmento_etiqueta(token, partes_etiqueta) for token in tokens):
        return tokens, False
    return tokens, True


def campos_busqueda(
    cfg: dict,
    tower,
    apartment,
    extra=None,
    *,
    usar_etiqueta: bool = True,
) -> list[str]:
    """Campos literales buscables de un registro.

    Con torre desactivada se conserva el criterio histórico: solo el
    apartamento y los campos ``extra`` (sin torre histórica). Con torre activa
    se agregan la torre, el formato legado ``T<torre>`` y los destinos
    compuestos con la etiqueta efectiva.
    """
    campos = [valor for valor in (extra or []) if valor]
    apto = (apartment or "").strip()
    if not cfg.get("usa_torre"):
        if apto:
            campos.append(apto)
        return campos
    torre = (tower or "").strip()
    if torre:
        campos.append(torre)
        campos.append(f"T{torre}")
    if apto:
        campos.append(apto)
    if usar_etiqueta:
        etiqueta = (cfg.get("etiqueta_torre") or "").strip()
        if etiqueta and torre:
            campos.append(f"{etiqueta} {torre}")
            if apto:
                campos.append(f"{etiqueta} {torre} {apto}")
        if torre and apto:
            campos.append(f"T{torre} {apto}")
    return list(dict.fromkeys(campos))


def normalizar_campos(campos: list[str | None]) -> list[str]:
    """Normaliza cada campo no vacío con la misma regla que la búsqueda PII."""
    return [pii.normalizar_busqueda(valor) for valor in campos if valor]


def coincide(campos_norm: list[str], tokens: list[str]) -> bool:
    """True si cada término aparece en al menos un campo (AND entre términos).

    Sin términos no hay coincidencia: los llamadores ya validan la longitud
    mínima de la consulta. Los términos de una letra exigen coincidencia por
    palabra o exacta para que un dígito o letra suelto no coincida con casi
    cualquier nombre, etiqueta o destino compuesto; los demás conservan la
    coincidencia parcial.
    """
    if not tokens:
        return False
    for token in tokens:
        if not token:
            continue
        if len(token) == 1:
            if not any(
                token == campo or token in _PALABRA_RE.findall(campo)
                for campo in campos_norm
            ):
                return False
        elif not any(token in campo for campo in campos_norm):
            return False
    return True


def puntaje_exacto(valores, tokens: list[str]) -> int:
    """Cantidad de términos que coinciden exactamente con un valor del registro.

    Se usa para ordenar primero las coincidencias exactas de usuario, nombre,
    torre o apartamento antes de las parciales.
    """
    exactos = {pii.normalizar_busqueda(valor) for valor in valores if valor}
    return sum(1 for token in tokens if token in exactos)
