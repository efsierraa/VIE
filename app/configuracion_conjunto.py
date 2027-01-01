"""Configuración de torre y apartamento por conjunto.

Cada conjunto decide si usa torre y cómo se llaman los campos de torre y
apartamento. Las etiquetas son solo de presentación: los valores guardados en
`tower` y `apartment` no cambian al renombrar los campos.
"""

import re

from app import i18n
from app.models import Conjunto

DEFAULT_ETIQUETA_TORRE = "Torre"
DEFAULT_ETIQUETA_APARTAMENTO = "Apartamento"
MAX_LARGO_ETIQUETA = 40
ETIQUETA_UBICACION_RE = re.compile(
    r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+(?: [A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)*$"
)


def validar_etiqueta_ubicacion(valor: str) -> str:
    """Valida una etiqueta visible de torre o apartamento.

    Las etiquetas se muestran en HTML, atributos data-* y mensajes: se admiten
    solo letras (incluidas tildes y ñ) separadas por un espacio simple, para
    que no inyecten marcado ni caracteres de control.
    """
    etiqueta = re.sub(r"\s+", " ", (valor or "").strip())
    if not etiqueta:
        raise ValueError(i18n.t("ubicacion.etiqueta_vacia"))
    if len(etiqueta) > MAX_LARGO_ETIQUETA:
        raise ValueError(i18n.t("ubicacion.etiqueta_larga", maximo=MAX_LARGO_ETIQUETA))
    if not ETIQUETA_UBICACION_RE.fullmatch(etiqueta):
        raise ValueError(i18n.t("ubicacion.etiqueta_caracteres"))
    return etiqueta


def _conjunto_de(obj):
    """Acepta un `Conjunto` real, un usuario con conjunto activo (`org_admin`) o `conjunto`, o None."""
    if obj is None or isinstance(obj, Conjunto):
        return obj
    activo = getattr(obj, "_conjunto_activo", None)
    if activo is not None:
        return activo
    return getattr(obj, "conjunto", None)


def _etiqueta_efectiva(valor, por_defecto_es: str, clave_i18n: str) -> str:
    """Valida una etiqueta guardada y cae al valor por defecto traducido."""
    traducida = i18n.t(clave_i18n)
    texto = str(valor or "").strip()
    if not texto or texto in (por_defecto_es, traducida):
        return traducida
    try:
        return validar_etiqueta_ubicacion(texto)
    except ValueError:
        return traducida


def configuracion_ubicacion(obj) -> dict:
    """Configuración efectiva de torre/apartamento para un conjunto o usuario."""
    conjunto = _conjunto_de(obj)
    # Un conjunto sin persistir puede traer usa_torre=None; se trata como el
    # valor por defecto histórico (torre activa) y no como booleano falso.
    valor_torre = getattr(conjunto, "usa_torre", True) if conjunto is not None else True
    if isinstance(valor_torre, str):
        usa_torre = valor_torre.strip().lower() not in (
            "false", "0", "no", "", "off", "falso", "f", "n",
        )
    else:
        usa_torre = True if valor_torre is None else bool(valor_torre)
    etiqueta_torre_guardada = (
        getattr(conjunto, "etiqueta_torre", "") if conjunto is not None else ""
    )
    etiqueta_apartamento_guardada = (
        getattr(conjunto, "etiqueta_apartamento", "") if conjunto is not None else ""
    )
    etiqueta_torre = _etiqueta_efectiva(
        etiqueta_torre_guardada,
        DEFAULT_ETIQUETA_TORRE,
        "comun.torre",
    )
    etiqueta_apartamento = _etiqueta_efectiva(
        etiqueta_apartamento_guardada,
        DEFAULT_ETIQUETA_APARTAMENTO,
        "comun.apartamento",
    )
    return {
        "usa_torre": usa_torre,
        "etiqueta_torre": etiqueta_torre,
        "etiqueta_apartamento": etiqueta_apartamento,
        "usa_formato_compacto": etiqueta_torre.strip().lower()
        == i18n.t("comun.torre").strip().lower(),
        "max_largo_etiqueta": MAX_LARGO_ETIQUETA,
    }


def normalizar_ubicacion(obj, tower, apartment) -> tuple[str | None, str | None]:
    """Normaliza torre y apartamento según la configuración del conjunto.

    Con torre desactivada la torre se ignora (None); el apartamento conserva
    mayúsculas y formato porque es una cadena libre (A1, 101-A, PH...).
    """
    cfg = configuracion_ubicacion(obj)
    apartamento = (apartment or "").strip() or None
    if not cfg["usa_torre"]:
        return None, apartamento
    torre = (tower or "").strip().upper() or None
    return torre, apartamento


def normalizar_ubicacion_manual(_obj, tower, apartment) -> tuple[str | None, str | None]:
    """Normaliza un destino escrito a mano en visitas o paquetes de tercero.

    No lee la configuración del objeto: siempre conserva la torre si viene
    (también como dato histórico cuando el conjunto no usa torre); el llamador
    decide con `falta_ubicacion` si la exige. `_obj` mantiene la firma común.
    """
    return (tower or "").strip().upper() or None, (apartment or "").strip() or None


def falta_ubicacion(obj, tower, apartment) -> bool:
    """Indica si faltan los campos de residencia obligatorios para el conjunto."""
    cfg = configuracion_ubicacion(obj)
    if cfg["usa_torre"]:
        return not (tower and apartment)
    return not apartment


def normalizar_destino_visita(obj, tower, apartment) -> tuple[str, str | None]:
    """Normaliza un destino para `Visit`.

    `visits.tower` es NOT NULL por diseño histórico; la cadena vacía es el
    valor estable para «sin torre». Las tablas con `tower` nullable (usuarios,
    paquetes y piscina) siguen usando `None`. El apartamento es el mismo en
    ambos casos.
    """
    torre, apartamento = normalizar_ubicacion(obj, tower, apartment)
    return torre or "", apartamento


def _texto_torre(etiqueta: str, torre: str, formato_compacto: bool = False) -> str:
    """Formato compacto histórico ``T4`` para la etiqueta por defecto."""
    if formato_compacto:
        return f"T{torre}"
    return f"{etiqueta} {torre}"


def texto_destino(obj, tower, apartment, *, mostrar_torre: bool | None = None) -> str:
    """Texto compacto del destino para tablas, pases y mensajes.

    `mostrar_torre=None` muestra la torre guardada si el registro la tiene,
    aunque el conjunto haya dejado de capturarla; `False` la oculta.
    """
    cfg = configuracion_ubicacion(obj)
    torre = (tower or "").strip()
    apartamento = (apartment or "").strip()
    muestra_torre = True if mostrar_torre is None else bool(mostrar_torre)
    partes = []
    if muestra_torre and torre:
        partes.append(
            _texto_torre(cfg["etiqueta_torre"], torre, cfg["usa_formato_compacto"])
        )
    if apartamento:
        partes.append(apartamento)
    return " · ".join(partes)


def _campos_ubicacion(cfg: dict) -> str:
    apartamento = cfg["etiqueta_apartamento"].lower()
    if not cfg["usa_torre"]:
        return apartamento
    return i18n.t(
        "ubicacion.campos_con_torre",
        torre=cfg["etiqueta_torre"].lower(),
        apartamento=apartamento,
    )


def mensaje_ubicacion_faltante(obj, *, contexto: str = "residente") -> str:
    """Mensaje visible cuando faltan campos de ubicación obligatorios."""
    claves = {
        "residente": "ubicacion.requiere_residente",
        "cuenta": "ubicacion.cuenta_sin_ubicacion",
        "residente_registrado": "ubicacion.residente_sin_ubicacion",
    }
    return i18n.t(claves.get(contexto, "ubicacion.requiere_residente"), campos=_campos_ubicacion(configuracion_ubicacion(obj)))


def mensaje_ubicacion_obligatoria(obj) -> str:
    """Etiquetas de ubicación obligatorias en frase completa."""
    cfg = configuracion_ubicacion(obj)
    clave = "ubicacion.obligatoria" if cfg["usa_torre"] else "ubicacion.obligatoria_sin_torre"
    return i18n.t(clave, campos=_campos_ubicacion(cfg))


def mensaje_ubicacion_larga(obj) -> str:
    cfg = configuracion_ubicacion(obj)
    clave = "ubicacion.larga" if cfg["usa_torre"] else "ubicacion.larga_sin_torre"
    return i18n.t(clave, campos=_campos_ubicacion(cfg))
