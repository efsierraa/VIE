"""Marca visual de Organización y Conjunto: temas curados y logo validado.

La resolución es de solo lectura: override del Conjunto → base de Organización →
VIE. La base de Organización aplica a todos sus Conjuntos (pasados, presentes y
futuros) mientras el Conjunto no tenga override propio.

El logo se re-codifica siempre a PNG en el servidor: se rechazan SVG, HTML,
imágenes animadas y metadatos; se acotan bytes, píxeles y dimensiones. El blob
vive en `marca_logos` (diferido) y las filas de Organización/Conjunto solo
guardan el hash con el que se construye la URL versionada.
"""

from __future__ import annotations

import hashlib
import io
import logging
import warnings
from dataclasses import dataclass
from urllib.parse import quote

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session

from app import almacenamiento, i18n
from app.models import (
    AuditoriaMarcaOrganizacion,
    Conjunto,
    MarcaLogo,
    Organization,
    User,
)

log = logging.getLogger("vie")

TEMA_DEFECTO = "vie"
TEMA_HEREDAR = "__heredar__"

# Catálogo cerrado de presets. El color es el fondo de cabecera y `theme-color`
# del navegador; las paletas viven en app/static/style.css con [data-tema].
TEMAS: dict[str, dict[str, str]] = {
    "vie": {"color": "#2e7d32"},
    "azul": {"color": "#1565c0"},
    "petroleo": {"color": "#00695c"},
    "granate": {"color": "#8e1b3a"},
}

MAX_LOGO_BYTES = 2 * 1024 * 1024
MAX_LOGO_PIXELES = 4_000_000
MAX_LOGO_LADO = 512
MAX_LOGO_SALIDA_BYTES = 256 * 1024

SIN_CAMBIO = object()


class MarcaInvalida(ValueError):
    """Error de validación de marca con mensaje traducido."""


def validar_conflicto_logo(tiene_logo: bool, quitar_logo: bool) -> None:
    """Rechaza reemplazar y quitar el logo en la misma petición."""
    if tiene_logo and quitar_logo:
        raise MarcaInvalida(i18n.t("error.marca.ambos_logo"))


class LogoInvalido(MarcaInvalida):
    """Error de validación de logo con mensaje ya traducido."""


def opciones_tema() -> list[dict[str, str]]:
    """Opciones traducidas para los formularios de marca."""
    return [
        {
            "slug": slug,
            "nombre": i18n.t(f"marca.tema.{slug}"),
            "color": datos["color"],
        }
        for slug, datos in TEMAS.items()
    ]


def nombre_tema(slug: str | None) -> str:
    slug = slug if slug in TEMAS else TEMA_DEFECTO
    return i18n.t(f"marca.tema.{slug}")


def color_tema(slug: str | None) -> str:
    return TEMAS.get(slug or TEMA_DEFECTO, TEMAS[TEMA_DEFECTO])["color"]


def normalizar_tema(valor: str | None, *, permitir_vacio: bool = True) -> str | None:
    """Slug de tema válido; vacío se convierte en None si se permite."""
    if valor is None:
        return None
    slug = str(valor).strip().lower()
    if slug in ("", TEMA_HEREDAR):
        if permitir_vacio:
            return None
        raise MarcaInvalida(i18n.t("error.marca.tema_invalido"))
    if slug not in TEMAS:
        raise MarcaInvalida(i18n.t("error.marca.tema_invalido"))
    return slug


def _tema_seguro(valor: str | None) -> str | None:
    return valor if valor in TEMAS else None


@dataclass(frozen=True)
class _Efectivo:
    tema: str
    tema_origen: str
    logo_sha256: str | None
    logo_origen: str | None


def _efectivo(conjunto: Conjunto | None) -> _Efectivo:
    org = getattr(conjunto, "organization", None) if conjunto is not None else None
    tema_propio = _tema_seguro(getattr(conjunto, "tema", None)) if conjunto is not None else None
    tema_base = _tema_seguro(getattr(org, "tema", None)) if org is not None else None
    if tema_propio is not None:
        tema = tema_propio
        tema_origen = "conjunto"
    elif tema_base is not None:
        tema = tema_base
        tema_origen = "organizacion"
    else:
        tema = TEMA_DEFECTO
        tema_origen = "vie"
    logo_propio = (getattr(conjunto, "logo_sha256", None) or None) if conjunto is not None else None
    logo_base = (getattr(org, "logo_sha256", None) or None) if org is not None else None
    if logo_propio:
        logo, logo_origen = logo_propio, "conjunto"
    elif logo_base:
        logo, logo_origen = logo_base, "organizacion"
    else:
        logo, logo_origen = None, None
    return _Efectivo(tema, tema_origen, logo, logo_origen)


def _texto_hash(sha: str | None) -> str:
    return sha[:12] if sha else "sin logo"


def url_logo_conjunto(sha: str | None) -> str:
    return f"/marca/logo?v={sha}" if sha else ""


def url_logo_organizacion(org_id: int, sha: str | None) -> str:
    return f"/plataforma/organizaciones/{org_id}/logo?v={sha}" if sha else ""


def url_logo_heredado(sha: str | None) -> str:
    return f"/marca/logo/organizacion?v={sha}" if sha else ""


def url_logo_reclamo(token: str, sha: str | None) -> str:
    return f"/reclamo/{quote(token, safe='')}/logo?v={sha}" if sha else ""


def marca_publica(conjunto: Conjunto | None, *, logo_url_base: str | None = None) -> dict:
    """Marca efectiva para la plantilla base (cabecera, tema y theme-color)."""
    datos = _efectivo(conjunto)
    logo_url = ""
    if datos.logo_sha256:
        if logo_url_base:
            logo_url = f"{logo_url_base}?v={datos.logo_sha256}"
        else:
            logo_url = url_logo_conjunto(datos.logo_sha256)
    return {
        "tema": datos.tema,
        "color": color_tema(datos.tema),
        "logo_url": logo_url,
        "logo_sha256": datos.logo_sha256 or "",
        "logo_origen": datos.logo_origen,
        "tema_origen": datos.tema_origen,
    }


def estado_conjunto(conjunto: Conjunto | None) -> dict:
    """Estado completo de la marca para la tarjeta de administración."""
    org = getattr(conjunto, "organization", None)
    efectivo = _efectivo(conjunto)
    tema_propio = _tema_seguro(getattr(conjunto, "tema", None))
    tema_org = _tema_seguro(getattr(org, "tema", None)) if org is not None else None
    logo_propio = bool(getattr(conjunto, "logo_sha256", None)) if conjunto is not None else False
    logo_org_sha = getattr(org, "logo_sha256", None) if org is not None else None
    logo_org = bool(logo_org_sha)
    return {
        "tema": efectivo.tema,
        "tema_nombre": nombre_tema(efectivo.tema),
        "color": color_tema(efectivo.tema),
        "tema_propio": tema_propio or "",
        "tema_organizacion": tema_org or TEMA_DEFECTO,
        "tema_organizacion_nombre": nombre_tema(tema_org or TEMA_DEFECTO),
        "tema_origen": efectivo.tema_origen,
        "logo_url": url_logo_conjunto(efectivo.logo_sha256),
        "logo_sha256": efectivo.logo_sha256 or "",
        "logo_propio": logo_propio,
        "logo_organizacion": logo_org,
        "logo_origen": efectivo.logo_origen,
        "logo_heredado_url": url_logo_heredado(logo_org_sha),
        "temas": opciones_tema(),
    }


def estado_organizacion(org: Organization) -> dict:
    """Estado completo de la marca para la tarjeta de plataforma."""
    tema_propio = _tema_seguro(getattr(org, "tema", None))
    tema = tema_propio or TEMA_DEFECTO
    sha = getattr(org, "logo_sha256", None) or None
    return {
        "tema": tema,
        "tema_nombre": nombre_tema(tema),
        "color": color_tema(tema),
        "tema_propio": tema_propio or "",
        "tema_organizacion": tema_propio or TEMA_DEFECTO,
        "tema_organizacion_nombre": nombre_tema(tema_propio or TEMA_DEFECTO),
        "tema_origen": "organizacion" if tema_propio else "vie",
        "logo_url": url_logo_organizacion(org.id, sha),
        "logo_sha256": sha or "",
        "logo_propio": bool(sha),
        "logo_organizacion": bool(sha),
        "logo_origen": "organizacion" if sha else None,
        "logo_heredado_url": "",
        "temas": opciones_tema(),
    }


def _leer_bytes_logo(archivo: UploadFile) -> bytes:
    try:
        datos = archivo.file.read(MAX_LOGO_BYTES + 1)
    except OSError as exc:
        raise LogoInvalido(i18n.t("error.marca.logo_lectura")) from exc
    if not datos:
        raise LogoInvalido(i18n.t("error.marca.logo_vacio"))
    if len(datos) > MAX_LOGO_BYTES:
        raise LogoInvalido(i18n.t("error.marca.logo_tamano"))
    return datos


def procesar_logo(archivo: UploadFile) -> dict:
    """Valida y re-codifica el logo a un PNG acotado, sin metadatos."""
    datos = _leer_bytes_logo(archivo)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(datos)) as imagen:
                if imagen.format not in ("JPEG", "PNG", "WEBP"):
                    raise LogoInvalido(i18n.t("error.marca.logo_tipo"))
                if getattr(imagen, "n_frames", 1) != 1 or getattr(imagen, "is_animated", False):
                    raise LogoInvalido(i18n.t("error.marca.logo_animado"))
                ancho, alto = imagen.size
                if ancho < 1 or alto < 1:
                    raise LogoInvalido(i18n.t("error.marca.logo_tipo"))
                if ancho * alto > MAX_LOGO_PIXELES:
                    raise LogoInvalido(i18n.t("error.marca.logo_pixeles"))
                # La conversión crea una imagen nueva: no arrastra EXIF/ICC/texto.
                con_alfa = (
                    imagen.mode in ("RGBA", "LA", "PA")
                    or "transparency" in getattr(imagen, "info", {})
                )
                imagen.load()
                ancho, alto = imagen.size
                if ancho * alto > MAX_LOGO_PIXELES:
                    raise LogoInvalido(i18n.t("error.marca.logo_pixeles"))
                convertida = imagen.convert("RGBA" if con_alfa else "RGB")
    except LogoInvalido:
        raise
    except Image.DecompressionBombWarning as exc:
        raise LogoInvalido(i18n.t("error.marca.logo_pixeles")) from exc
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise LogoInvalido(i18n.t("error.marca.logo_tipo")) from exc

    try:
        ancho, alto = convertida.size
        if max(ancho, alto) > MAX_LOGO_LADO:
            proporcion = MAX_LOGO_LADO / max(ancho, alto)
            nuevo = (
                max(1, round(ancho * proporcion)),
                max(1, round(alto * proporcion)),
            )
            convertida = convertida.resize(nuevo, Image.Resampling.LANCZOS)
            ancho, alto = nuevo
        salida = io.BytesIO()
        convertida.save(salida, format="PNG", optimize=True)
        bytes_salida = salida.getvalue()
    except (Image.DecompressionBombError, OSError, ValueError) as exc:
        raise LogoInvalido(i18n.t("error.marca.logo_tipo")) from exc
    if len(bytes_salida) > MAX_LOGO_SALIDA_BYTES:
        raise LogoInvalido(i18n.t("error.marca.logo_salida"))
    return {
        "bytes": bytes_salida,
        "sha256": hashlib.sha256(bytes_salida).hexdigest(),
        "ancho": ancho,
        "alto": alto,
        "tamano": len(bytes_salida),
        "mime": "image/png",
    }


def _borrar_logos(
    db: Session,
    *,
    organization_id: int | None = None,
    conjunto_id: int | None = None,
    conservar_clave: str | None = None,
) -> int:
    if (organization_id is None) == (conjunto_id is None):
        raise ValueError("Ámbito de logo no definido")
    consulta = db.query(MarcaLogo)
    if organization_id is not None:
        consulta = consulta.filter(MarcaLogo.organization_id == organization_id)
    else:
        consulta = consulta.filter(MarcaLogo.conjunto_id == conjunto_id)
    claves = [
        fila[0]
        for fila in consulta.with_entities(MarcaLogo.storage_key)
        .filter(MarcaLogo.storage_key.isnot(None))
        .all()
        if fila[0] and fila[0] != conservar_clave
    ]
    if claves:
        almacenamiento.encolar_borrado_storage(db, claves)
    return consulta.delete(synchronize_session="fetch")


def _guardar_logo(
    db: Session,
    *,
    organization: Organization | None = None,
    conjunto: Conjunto | None = None,
    datos: dict,
    actor: User,
) -> None:
    if organization is not None:
        imagen_bd, storage_key = almacenamiento.guardar_logo(
            organization_id=organization.id,
            sha256=datos["sha256"],
            png_bytes=datos["bytes"],
        )
        _borrar_logos(
            db, organization_id=organization.id, conservar_clave=storage_key
        )
        # El DELETE de SQLAlchemy se emite al ejecutarlo; el flush deja
        # explícito el orden antes del INSERT del nuevo logo.
        db.flush()
        organization.logo_sha256 = datos["sha256"]
        db.add(
            MarcaLogo(
                organization_id=organization.id,
                sha256=datos["sha256"],
                mime=datos["mime"],
                ancho=datos["ancho"],
                alto=datos["alto"],
                tamano=datos["tamano"],
                imagen=imagen_bd,
                storage_key=storage_key,
                creado_por_id=actor.id,
            )
        )
    elif conjunto is not None:
        imagen_bd, storage_key = almacenamiento.guardar_logo(
            conjunto_id=conjunto.id,
            sha256=datos["sha256"],
            png_bytes=datos["bytes"],
        )
        _borrar_logos(
            db, conjunto_id=conjunto.id, conservar_clave=storage_key
        )
        db.flush()
        conjunto.logo_sha256 = datos["sha256"]
        db.add(
            MarcaLogo(
                conjunto_id=conjunto.id,
                sha256=datos["sha256"],
                mime=datos["mime"],
                ancho=datos["ancho"],
                alto=datos["alto"],
                tamano=datos["tamano"],
                imagen=imagen_bd,
                storage_key=storage_key,
                creado_por_id=actor.id,
            )
        )
    else:
        raise ValueError("Ámbito de logo no definido")


def _existe_logo(
    db: Session,
    *,
    organization_id: int | None = None,
    conjunto_id: int | None = None,
    sha256: str,
) -> bool:
    consulta = db.query(MarcaLogo.id)
    if organization_id is not None:
        consulta = consulta.filter(MarcaLogo.organization_id == organization_id)
    else:
        consulta = consulta.filter(MarcaLogo.conjunto_id == conjunto_id)
    return consulta.filter(MarcaLogo.sha256 == sha256).first() is not None


def obtener_logo_bytes(
    db: Session,
    *,
    organization_id: int | None = None,
    conjunto_id: int | None = None,
    sha256: str,
) -> bytes | None:
    """Bytes PNG del logo (lectura dual S3/R2 → BD); no une columnas de página."""
    if (organization_id is None) == (conjunto_id is None):
        raise ValueError("Ámbito de logo no definido")
    consulta = db.query(MarcaLogo.storage_key, MarcaLogo.imagen)
    if organization_id is not None:
        consulta = consulta.filter(
            MarcaLogo.organization_id == organization_id,
            MarcaLogo.sha256 == sha256,
        )
    else:
        consulta = consulta.filter(
            MarcaLogo.conjunto_id == conjunto_id,
            MarcaLogo.sha256 == sha256,
        )
    fila = consulta.first()
    if fila is None:
        return None
    try:
        datos = almacenamiento.leer_logo(fila[0], fila[1])
        if datos is not None:
            return datos
    except almacenamiento.AlmacenamientoError:
        log.warning("logo_lectura_storage_fallida key_presente=%s", bool(fila[0]))
    if isinstance(fila[1], (bytes, bytearray)) and fila[1]:
        return bytes(fila[1])
    return None


def actualizar_marca_conjunto(
    db: Session,
    conjunto: Conjunto,
    *,
    actor: User,
    tema: str | None | object = SIN_CAMBIO,
    logo: dict | None = None,
    quitar_logo: bool = False,
) -> tuple[dict, list[str]]:
    """Aplica tema/logo al override del Conjunto; devuelve estado y cambios."""
    validar_conflicto_logo(logo is not None, quitar_logo)
    antes = _efectivo(conjunto)
    cambios: list[str] = []
    if tema is not SIN_CAMBIO:
        if tema is not None and not isinstance(tema, str):
            raise MarcaInvalida(i18n.t("error.marca.tema_invalido"))
        nuevo_tema = normalizar_tema(tema, permitir_vacio=True)
        if conjunto.tema != nuevo_tema:
            conjunto.tema = nuevo_tema
            despues = _efectivo(conjunto)
            cambios.append(
                f"tema: '{antes.tema} ({antes.tema_origen})' → "
                f"'{despues.tema} ({despues.tema_origen})'"
            )
    if logo is not None:
        sha_anterior = conjunto.logo_sha256
        if sha_anterior != logo["sha256"] or not _existe_logo(
            db, conjunto_id=conjunto.id, sha256=logo["sha256"]
        ):
            _guardar_logo(db, conjunto=conjunto, datos=logo, actor=actor)
            despues = _efectivo(conjunto)
            cambios.append(
                f"logo: '{_texto_hash(antes.logo_sha256)}' → '{_texto_hash(despues.logo_sha256)}'"
            )
    elif quitar_logo and conjunto.logo_sha256:
        _borrar_logos(db, conjunto_id=conjunto.id)
        db.flush()
        conjunto.logo_sha256 = None
        despues = _efectivo(conjunto)
        cambios.append(
            f"logo: '{_texto_hash(antes.logo_sha256)}' → '{_texto_hash(despues.logo_sha256)}'"
        )
    db.flush()
    return estado_conjunto(conjunto), cambios


def actualizar_marca_organizacion(
    db: Session,
    org: Organization,
    *,
    actor: User,
    tema: str | None | object = SIN_CAMBIO,
    logo: dict | None = None,
    quitar_logo: bool = False,
) -> tuple[dict, list[str]]:
    """Aplica tema/logo base de Organización y deja auditoría propia."""
    validar_conflicto_logo(logo is not None, quitar_logo)
    tema_anterior = org.tema
    logo_anterior = org.logo_sha256
    cambios: list[str] = []
    if tema is not SIN_CAMBIO:
        if tema is not None and not isinstance(tema, str):
            raise MarcaInvalida(i18n.t("error.marca.tema_invalido"))
        nuevo_tema = normalizar_tema(tema, permitir_vacio=True)
        if org.tema != nuevo_tema:
            org.tema = nuevo_tema
            cambios.append(
                f"tema: '{tema_anterior or TEMA_DEFECTO}' → '{org.tema or TEMA_DEFECTO}'"
            )
    if logo is not None:
        if org.logo_sha256 != logo["sha256"] or not _existe_logo(
            db, organization_id=org.id, sha256=logo["sha256"]
        ):
            _guardar_logo(db, organization=org, datos=logo, actor=actor)
            cambios.append(
                f"logo: '{_texto_hash(logo_anterior)}' → '{_texto_hash(org.logo_sha256)}'"
            )
    elif quitar_logo and org.logo_sha256:
        _borrar_logos(db, organization_id=org.id)
        db.flush()
        org.logo_sha256 = None
        cambios.append(
            f"logo: '{_texto_hash(logo_anterior)}' → '{_texto_hash(None)}'"
        )
    if cambios:
        tiene_tema = any(c.startswith("tema:") for c in cambios)
        tiene_logo = any(c.startswith("logo:") for c in cambios)
        accion = "tema_y_logo" if tiene_tema and tiene_logo else ("tema" if tiene_tema else "logo")
        db.add(
            AuditoriaMarcaOrganizacion(
                organization_id=org.id,
                actor_id=actor.id,
                actor_username=actor.username,
                accion=accion,
                tema_anterior=tema_anterior,
                tema_nuevo=org.tema,
                logo_anterior_sha=logo_anterior,
                logo_nuevo_sha=org.logo_sha256,
                detalle=" · ".join(cambios),
            )
        )
        log.info(
            "marca_organizacion_actualizada org=%s actor=%s cambios=%s",
            org.id,
            actor.username,
            " · ".join(cambios),
        )
    db.flush()
    return estado_organizacion(org), cambios


