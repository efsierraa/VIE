"""Modo developer: captura de video, logs y etiqueta del restaurador experimental.

El laboratorio vive en ``/developer`` y solo está disponible para cuentas con
``users.developer_mode``. El video no se guarda en el servidor ni en la base:
el navegador lo conserva en el equipo local de la persona, junto con el
sidecar JSON, y lo sube únicamente al enviarlo por correo a soporte. La base
conserva la trazabilidad liviana (metadatos, logs acotados, hashes y estados).
Este módulo no modifica el dataset curado de ``datasets/escaneo-guias/``: las
capturas quedan pendientes de curaduría y de la confirmación del mantenedor.
La ingesta desde carpeta local o desde el correo vive en
``scripts/ingerir_capturas_developer.py``.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import recordatorios
from app.contactos import ContactoInvalido, normalizar_email
from app.models import Conjunto, DeveloperCapture, User
from app.utils import utcnow

log = logging.getLogger("vie")

EMAIL_DESARROLLADORES_DEFECTO = "soporte@vie-app.co"
PATRON_ETIQUETA = re.compile(r"^[A-Za-z0-9-]{6,40}$")
PATRON_SHA256 = re.compile(r"^[0-9a-f]{64}$")
MAX_VIDEO_BYTES = 15 * 1024 * 1024
MAX_LOGS_BYTES = 1_000_000
MAX_CAPTURAS_POR_USUARIO = 100
MAX_SIDECAR_BYTES = 2 * 1024 * 1024
MAX_LOGS_EVENTOS = 2500
MAX_METADATA_BYTES = 20_000
MAX_DURACION_MS = 60_000
MAX_TOTAL_CORREO = 20 * 1024 * 1024
CONSENTIMIENTOS = ("1", "true", "on", "si", "sí")
CONFIRMACIONES_ETIQUETA = CONSENTIMIENTOS
CONFIANZAS_ETIQUETA = {"alta": 1.0, "media": 0.6, "baja": 0.3}
MAX_NOTAS_ETIQUETA = 500
CLAIM_ENVIO_MINUTOS = 15
# mime declarado: (extensión, familia de contenido)
MIMES_VIDEO = {
    "video/webm": (".webm", "webm"),
    "video/mp4": (".mp4", "mp4"),
    "video/quicktime": (".mov", "mp4"),
}
MIMES_OPCIONALES = ("", "application/octet-stream")


class CapturaInvalida(ValueError):
    """Error de validación de una captura; ``clave`` es la clave i18n."""

    def __init__(self, clave: str, *, estado_http: int = 400, **parametros):
        super().__init__(clave)
        self.clave = clave
        self.estado_http = estado_http
        self.parametros = parametros


class SMTPNoDisponible(RuntimeError):
    """La captura existe pero el SMTP global no está configurado/habilitado."""

    def __init__(self, clave: str = "error.api.developer_smtp_no_configurado"):
        super().__init__(clave)
        self.clave = clave


class EnvioFallido(RuntimeError):
    """El intento SMTP falló; el detalle saneado quedó en la captura."""

    def __init__(self, clave: str = "error.api.developer_envio_fallido"):
        super().__init__(clave)
        self.clave = clave


class EnvioEnCurso(RuntimeError):
    """Otra petición ya reclamó el envío de la captura."""

    def __init__(self, clave: str = "error.api.developer_envio_en_curso"):
        super().__init__(clave)
        self.clave = clave


def email_desarrolladores() -> str:
    """Destino del correo de capturas; no se controla desde el cliente."""
    valor = (os.environ.get("VIE_DEVELOPER_EMAIL") or "").strip() or EMAIL_DESARROLLADORES_DEFECTO
    try:
        correo = normalizar_email(valor) or EMAIL_DESARROLLADORES_DEFECTO
    except ContactoInvalido:
        log.warning("developer_email_invalido; se usa el destino por defecto")
        return EMAIL_DESARROLLADORES_DEFECTO
    dominio = correo.rsplit("@", 1)[-1] if "@" in correo else ""
    if dominio != "vie-app.co":
        log.warning("developer_email_fuera_dominio; se usa el destino por defecto")
        return EMAIL_DESARROLLADORES_DEFECTO
    return correo


def version_app() -> str:
    return (
        os.environ.get("VIE_APP_VERSION")
        or os.environ.get("RAILWAY_GIT_COMMIT_SHA")
        or "dev"
    ).strip()[:80] or "dev"


def normalizar_etiqueta(valor: str | None) -> str:
    etiqueta = (valor or "").strip()
    if not PATRON_ETIQUETA.fullmatch(etiqueta):
        raise CapturaInvalida("error.api.developer_etiqueta_invalida")
    return etiqueta


def validar_consentimiento(valor: str | None) -> None:
    if (valor or "").strip().lower() not in CONSENTIMIENTOS:
        raise CapturaInvalida("error.api.developer_consentimiento")


def validar_confirmacion_etiqueta(valor: str | None) -> None:
    if (valor or "").strip().lower() not in CONFIRMACIONES_ETIQUETA:
        raise CapturaInvalida("error.api.developer_confirmacion_etiqueta")


def normalizar_notas_etiqueta(valor: str | None) -> str | None:
    texto = (valor or "").strip()
    if not texto:
        return None
    if len(texto) > MAX_NOTAS_ETIQUETA or any(ord(ch) < 32 and ch not in "\n\t" for ch in texto):
        raise CapturaInvalida("error.api.developer_notas_invalidas")
    return texto


def normalizar_confianza_etiqueta(valor: str | None) -> float | None:
    clave = (valor or "").strip().lower()
    if not clave:
        return None
    if clave not in CONFIANZAS_ETIQUETA:
        raise CapturaInvalida("error.api.developer_confianza_invalida")
    return CONFIANZAS_ETIQUETA[clave]


def normalizar_duracion(valor: str | int | None) -> int:
    if valor is None or str(valor).strip() == "":
        return 0
    try:
        duracion = int(str(valor).strip())
    except (TypeError, ValueError) as exc:
        raise CapturaInvalida("error.api.developer_metadatos_invalidos") from exc
    if duracion < 0 or duracion > MAX_DURACION_MS:
        raise CapturaInvalida("error.api.developer_duracion_invalida")
    return duracion


def detectar_mime_video(datos: bytes, declarado: str | None = None) -> tuple[str, str]:
    """Valida el contenido real y devuelve (mime, extensión).

    La validación es de firma/estructura mínima: EBML con DocType ``webm`` en
    los primeros 4096 bytes o caja ``ftyp`` con brand de video explícito. Es
    una barrera de formato, no un decodificador de contenedor.
    """
    if not datos:
        raise CapturaInvalida("error.api.developer_archivo_vacio")
    if len(datos) > MAX_VIDEO_BYTES:
        raise CapturaInvalida(
            "error.api.developer_video_grande",
            estado_http=413,
            max=MAX_VIDEO_BYTES // (1024 * 1024),
        )
    claim = (declarado or "").split(";", 1)[0].strip().lower()
    if claim not in MIMES_VIDEO and claim not in MIMES_OPCIONALES:
        raise CapturaInvalida("error.api.developer_mime_invalido")
    if datos[:4] == b"\x1aE\xdf\xa3":
        # Cabecera EBML con DocType webm: descarta prefijos arbitrarios que
        # solo imitan los primeros cuatro bytes.
        if len(datos) < 32 or b"webm" not in datos[:4096]:
            raise CapturaInvalida("error.api.developer_mime_invalido")
        actual = "video/webm"
    elif len(datos) >= 16 and datos[4:8] == b"ftyp":
        tamano_caja = int.from_bytes(datos[:4], "big")
        if tamano_caja < 16 or tamano_caja > len(datos):
            raise CapturaInvalida("error.api.developer_mime_invalido")
        # El brand mayor distingue QuickTime (“qt  ”) de MP4/ISOBMFF. No se
        # toma el MIME declarado para decidir el contenido real.
        brand = datos[8:12]
        if brand == b"qt  ":
            actual = "video/quicktime"
        elif brand in (b"isom", b"iso2", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"M4V ", b"msnv", b"dash"):
            actual = "video/mp4"
        else:
            raise CapturaInvalida("error.api.developer_mime_invalido")
    else:
        raise CapturaInvalida("error.api.developer_mime_invalido")
    if claim not in MIMES_OPCIONALES and MIMES_VIDEO[claim][1] != MIMES_VIDEO[actual][1]:
        raise CapturaInvalida("error.api.developer_mime_invalido")
    # El contenedor detectado manda en la extensión, incluso si el cliente
    # declaró octet-stream o un MIME de la misma familia (mp4/quicktime).
    extension = MIMES_VIDEO[actual][0]
    return actual, extension


def _json_estricto(texto: str):
    """Rechaza NaN/Infinity, que Python acepta pero JSON no admite."""
    def constante_invalida(valor):
        raise ValueError(f"constante JSON no permitida: {valor}")
    return json.loads(texto, parse_constant=constante_invalida)


def validar_logs(raw: str | None) -> list[dict]:
    if raw is None or not str(raw).strip():
        return []
    texto = str(raw)
    if len(texto.encode("utf-8")) > MAX_LOGS_BYTES:
        raise CapturaInvalida("error.api.developer_logs_invalidos")
    try:
        datos = _json_estricto(texto)
    except ValueError as exc:
        raise CapturaInvalida("error.api.developer_logs_invalidos") from exc
    if isinstance(datos, dict) and isinstance(datos.get("eventos"), list):
        datos = datos["eventos"]
    if not isinstance(datos, list) or len(datos) > MAX_LOGS_EVENTOS:
        raise CapturaInvalida("error.api.developer_logs_invalidos")
    for evento in datos:
        if not isinstance(evento, dict):
            raise CapturaInvalida("error.api.developer_logs_invalidos")
    compacto = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(compacto) > MAX_LOGS_BYTES:
        raise CapturaInvalida("error.api.developer_logs_invalidos")
    return datos


def _texto_corto(valor, maximo: int) -> str:
    return str(valor or "").strip()[:maximo]


def _numero_camara(valor, maximo: float, decimales: int = 2) -> float:
    if isinstance(valor, bool):
        return 0
    if isinstance(valor, str):
        try:
            numero = float(valor.strip())
        except ValueError:
            return 0
    elif isinstance(valor, (int, float)):
        numero = float(valor)
    else:
        return 0
    if not math.isfinite(numero) or numero < 0 or numero > maximo:
        return 0
    return round(numero, decimales)


def _rango_camara(valor, maximo: float) -> dict | None:
    if not isinstance(valor, dict):
        return None
    return {
        "min": _numero_camara(valor.get("min"), maximo),
        "max": _numero_camara(valor.get("max"), maximo),
    }


def _lista_camara(valor, maximo: int = 8, largo: int = 24) -> list[str]:
    if not isinstance(valor, list):
        return []
    salida = []
    for item in valor[:maximo]:
        texto_item = _texto_corto(item, largo)
        if texto_item:
            salida.append(texto_item)
    return salida


def _validar_camara(camara_cruda) -> dict | None:
    """Guarda la referencia y especificaciones de la cámara que grabó."""
    if not isinstance(camara_cruda, dict):
        return None
    capacidades_crudas = camara_cruda.get("capacidades")
    capacidades = {}
    if isinstance(capacidades_crudas, dict):
        for clave_cap, maximo in (
            ("ancho", 20_000),
            ("alto", 20_000),
            ("fps", 240),
            ("zoom", 100),
        ):
            rango = _rango_camara(capacidades_crudas.get(clave_cap), maximo)
            if rango is not None:
                capacidades[clave_cap] = rango
        for clave_lista in ("facing_modes", "enfoque", "exposicion", "balance_blancos"):
            lista = _lista_camara(capacidades_crudas.get(clave_lista))
            if lista:
                capacidades[clave_lista] = lista
    camara = {
        "device_id": _texto_corto(camara_cruda.get("device_id"), 128),
        "etiqueta": _texto_corto(camara_cruda.get("etiqueta"), 120),
        "facing_mode": _texto_corto(camara_cruda.get("facing_mode"), 24),
        "ancho_px": int(_numero_camara(camara_cruda.get("ancho_px"), 20_000)),
        "alto_px": int(_numero_camara(camara_cruda.get("alto_px"), 20_000)),
        "fps": _numero_camara(camara_cruda.get("fps"), 240),
        "relacion_aspecto": _numero_camara(camara_cruda.get("relacion_aspecto"), 20),
        "capacidades": capacidades,
    }
    if not (
        camara["device_id"]
        or camara["etiqueta"]
        or camara["facing_mode"]
        or camara["ancho_px"]
        or camara["alto_px"]
        or camara["fps"]
        or camara["relacion_aspecto"]
        or capacidades
    ):
        return None
    return camara


def validar_metadata(raw: str | None, duracion_ms: int | None = None) -> dict:
    if raw is None or not str(raw).strip():
        return {
            "session_id": "",
            "backend": "",
            "modelos": [],
            "umbrales": {},
            "ancho": 0,
            "alto": 0,
            "recorte": None,
            "camara": None,
        }
    texto = str(raw)
    if len(texto.encode("utf-8")) > MAX_METADATA_BYTES:
        raise CapturaInvalida("error.api.developer_metadatos_invalidos")
    try:
        datos = _json_estricto(texto)
    except ValueError as exc:
        raise CapturaInvalida("error.api.developer_metadatos_invalidos") from exc
    if not isinstance(datos, dict):
        raise CapturaInvalida("error.api.developer_metadatos_invalidos")
    modelos_crudos = datos.get("modelos")
    if not isinstance(modelos_crudos, list):
        modelos_crudos = []
    modelos = []
    for item in modelos_crudos[:12]:
        if isinstance(item, dict):
            modelos.append(
                {
                    "arch": _texto_corto(item.get("arch"), 40),
                    "c": int(item.get("c") or 0) if str(item.get("c") or 0).isdigit() else 0,
                    "total": int(item.get("total") or 0) if str(item.get("total") or 0).isdigit() else 0,
                }
            )
        else:
            texto_item = _texto_corto(item, 80)
            if texto_item:
                modelos.append(texto_item)
    umbrales = datos.get("umbrales")
    if not isinstance(umbrales, dict):
        umbrales = {}
    umbrales = {
        _texto_corto(clave, 40): valor
        for clave, valor in list(umbrales.items())[:20]
        if (
            isinstance(valor, (int, float))
            and not isinstance(valor, bool)
            and math.isfinite(valor)
        )
    }
    def entero_positivo(valor) -> int:
        try:
            numero = int(valor)
        except (TypeError, ValueError):
            return 0
        return max(0, min(numero, 10_000))

    recorte = datos.get("recorte")
    recorte_limpio = None
    if isinstance(recorte, dict):
        try:
            inicio = int(recorte.get("inicio_ms") or 0)
            fin = int(recorte.get("fin_ms") or 0)
        except (TypeError, ValueError):
            inicio = fin = -1
        limite = MAX_DURACION_MS if duracion_ms is None else duracion_ms
        if limite > 0 and 0 <= inicio < fin <= limite:
            recorte_limpio = {
                "inicio_ms": inicio,
                "fin_ms": fin,
                "origen": "humano_seleccion",
                "aplicado": False,
            }

    return {
        "session_id": _texto_corto(datos.get("session_id"), 80),
        "backend": _texto_corto(datos.get("backend"), 40),
        "modelos": modelos,
        "umbrales": umbrales,
        "ancho": entero_positivo(datos.get("ancho")),
        "alto": entero_positivo(datos.get("alto")),
        "recorte": recorte_limpio,
        "camara": _validar_camara(datos.get("camara")),
    }


def normalizar_video_cliente(
    sha256_raw: str | None,
    mime_raw: str | None,
    size_raw: str | int | None,
) -> tuple[str | None, str | None, int]:
    """Valida la identidad declarada del video que el navegador guarda local.

    El contenido real se valida otra vez al enviar el correo; aquí solo se fija
    el par (sha256, etiqueta) del índice único y la ficha visible. Sin ningún
    dato de video, la captura es solo logs.
    """
    sha = (sha256_raw or "").strip().lower()
    mime = (mime_raw or "").split(";", 1)[0].strip().lower()
    size_txt = ("" if size_raw is None else str(size_raw)).strip()
    if not sha and not mime and not size_txt:
        return None, None, 0
    if (
        not PATRON_SHA256.fullmatch(sha)
        or mime not in MIMES_VIDEO
        or not size_txt.isdigit()
        or (len(size_txt) > 1 and size_txt.startswith("0"))
    ):
        raise CapturaInvalida("error.api.developer_video_invalido")
    tamano = int(size_txt)
    if tamano <= 0:
        raise CapturaInvalida("error.api.developer_video_invalido")
    if tamano > MAX_VIDEO_BYTES:
        raise CapturaInvalida(
            "error.api.developer_video_grande",
            estado_http=413,
            max=MAX_VIDEO_BYTES // (1024 * 1024),
        )
    return sha, mime, tamano


def extension_de_mime(mime: str | None) -> str:
    base = (mime or "").split(";", 1)[0].strip().lower()
    return MIMES_VIDEO.get(base, (".webm", "webm"))[0]


def nombre_archivo_video(captura: DeveloperCapture) -> str | None:
    if not (captura.sha256 or captura.video_key):
        return None
    return f"captura-{captura.uuid}{extension_de_mime(captura.video_mime)}"


def nombre_archivo_json(captura: DeveloperCapture) -> str:
    return f"captura-{captura.uuid}.json"


def _logs_de_captura(captura: DeveloperCapture) -> list[dict]:
    try:
        datos = json.loads(captura.logs_json or "[]")
    except Exception as exc:
        log.warning(
            "developer_captura_logs_ilegibles uuid=%s tipo=%s",
            getattr(captura, "uuid", ""),
            type(exc).__name__,
        )
        return []
    return datos if isinstance(datos, list) else []


def _metadata_de_captura(captura: DeveloperCapture) -> dict:
    try:
        datos = json.loads(captura.metadata_json or "{}")
    except Exception as exc:
        log.warning(
            "developer_captura_metadata_ilegible uuid=%s tipo=%s",
            getattr(captura, "uuid", ""),
            type(exc).__name__,
        )
        return {}
    return datos if isinstance(datos, dict) else {}


def _fecha_iso(valor) -> str:
    if valor is None:
        return ""
    momento = valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)
    return momento.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def conjunto_codigo_captura(db: Session, captura: DeveloperCapture) -> str:
    """Código del conjunto original de la captura, no el del usuario actual."""
    if not captura.conjunto_id:
        return ""
    conjunto = db.get(Conjunto, captura.conjunto_id)
    return getattr(conjunto, "code", "") or ""


def construir_sidecar(
    captura: DeveloperCapture,
    *,
    conjunto_codigo: str = "",
) -> dict:
    archivo_video = nombre_archivo_video(captura)
    return {
        "schema_version": "1.0",
        "capture": {
            "uuid": captura.uuid,
            "label": captura.label,
            "label_status": captura.label_status,
            "label_source": captura.label_source,
            "label_confidence": captura.label_confidence,
            "label_notes": captura.label_notes,
            "label_confirmed_at": _fecha_iso(captura.label_confirmed_at) if captura.label_confirmed_at else None,
            "created_at": _fecha_iso(captura.created_at),
            "app_version": captura.app_version,
            "account": {
                "id": captura.user_id,
                "username": captura.username,
                "role": captura.role,
                "conjunto_code": conjunto_codigo,
            },
            "duration_ms": captura.duration_ms,
            "recorte": (
                {
                    "inicio_ms": captura.recorte_inicio_ms,
                    "fin_ms": captura.recorte_fin_ms,
                }
                if captura.recorte_inicio_ms is not None and captura.recorte_fin_ms is not None
                else None
            ),
            "backend": captura.backend,
            "modelos": json.loads(captura.modelos_json or "[]"),
            "umbrales": json.loads(captura.umbrales_json or "{}"),
            "metadata": _metadata_de_captura(captura),
            "video": (
                {
                    "file": archivo_video,
                    "mime": captura.video_mime,
                    "bytes": captura.video_size,
                    "sha256": captura.sha256,
                }
                if archivo_video
                else None
            ),
            "ingested_from": captura.ingested_from,
            "ingestado_at": _fecha_iso(captura.ingestado_at) if captura.ingestado_at else None,
            "dataset_version": captura.dataset_version,
        },
        "logs": _logs_de_captura(captura),
    }


def sidecar_bytes(captura: DeveloperCapture, *, conjunto_codigo: str = "") -> bytes:
    """Serializa el sidecar y respeta el mismo tope que tenía el archivo."""
    datos = json.dumps(
        construir_sidecar(captura, conjunto_codigo=conjunto_codigo),
        ensure_ascii=False,
        indent=2,
    ).encode("utf-8")
    if len(datos) > MAX_SIDECAR_BYTES:
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    return datos


def guardar_captura(
    db: Session,
    user: User,
    *,
    label: str,
    video_sha256: str | None = None,
    video_mime: str | None = None,
    video_size: str | int | None = None,
    duracion_ms: int | str | None,
    metadata_raw: str | None,
    logs_raw: str | None,
    consentimiento: str | None,
    confirmacion_etiqueta: str | None = None,
    notas_etiqueta: str | None = None,
    confianza_etiqueta: str | None = None,
) -> tuple[DeveloperCapture, bool]:
    """Valida y guarda una captura liviana; devuelve (captura, creada).

    No recibe ni escribe el video: el navegador lo conserva en el equipo local
    y lo envía solo cuando la persona manda la captura por correo.
    """
    etiqueta = normalizar_etiqueta(label)
    validar_consentimiento(consentimiento)
    validar_confirmacion_etiqueta(confirmacion_etiqueta)
    notas = normalizar_notas_etiqueta(notas_etiqueta)
    confianza = normalizar_confianza_etiqueta(confianza_etiqueta)
    duracion = normalizar_duracion(duracion_ms)
    metadata = validar_metadata(metadata_raw, duracion)
    logs = validar_logs(logs_raw)
    sha, video_mime_declarado, tamano = normalizar_video_cliente(
        video_sha256, video_mime, video_size
    )

    if sha:
        existente = (
            db.query(DeveloperCapture)
            .filter(DeveloperCapture.sha256 == sha, DeveloperCapture.label == etiqueta)
            .first()
        )
        if existente is not None:
            if existente.user_id == user.id:
                return existente, False
            raise CapturaInvalida("error.api.developer_conflicto_guardado")
    total_usuario = (
        db.query(DeveloperCapture)
        .filter(DeveloperCapture.user_id == user.id)
        .count()
    )
    if total_usuario >= MAX_CAPTURAS_POR_USUARIO:
        raise CapturaInvalida("error.api.developer_cuota_capturas")

    ahora = utcnow()
    uuid = str(uuid4())
    captura = DeveloperCapture(
        uuid=uuid,
        user_id=user.id,
        username=user.username,
        role=user.role,
        conjunto_id=user.conjunto_id,
        label=etiqueta,
        label_status="pendiente_confirmacion",
        label_source="humano",
        label_confidence=confianza,
        label_notes=notas,
        label_confirmed_by_id=user.id,
        label_confirmed_at=ahora,
        video_key=None,
        sidecar_key="",
        video_mime=video_mime_declarado,
        video_size=tamano,
        sha256=sha,
        duration_ms=duracion,
        recorte_inicio_ms=(metadata.get("recorte") or {}).get("inicio_ms"),
        recorte_fin_ms=(metadata.get("recorte") or {}).get("fin_ms"),
        app_version=version_app(),
        backend=metadata["backend"],
        modelos_json=json.dumps(metadata["modelos"], ensure_ascii=False),
        umbrales_json=json.dumps(metadata["umbrales"], ensure_ascii=False),
        logs_json=json.dumps(logs, ensure_ascii=False),
        metadata_json=json.dumps(metadata, ensure_ascii=False),
        consentimiento_at=ahora,
        email_status="no_enviado",
        ingested_from="app",
        created_at=ahora,
        updated_at=ahora,
    )
    conjunto = getattr(user, "conjunto", None)
    sidecar_bytes(
        captura,
        conjunto_codigo=getattr(conjunto, "code", "") or "",
    )
    try:
        db.add(captura)
        db.commit()
        db.refresh(captura)
        return captura, True
    except IntegrityError as exc:
        db.rollback()
        if sha:
            existente = (
                db.query(DeveloperCapture)
                .filter(DeveloperCapture.sha256 == sha, DeveloperCapture.label == etiqueta)
                .first()
            )
            if existente is not None:
                if existente.user_id == user.id:
                    return existente, False
                raise CapturaInvalida("error.api.developer_conflicto_guardado") from exc
        raise CapturaInvalida("error.api.developer_conflicto_guardado") from exc
    except Exception:
        db.rollback()
        raise


def _leer_fecha_utc(valor, *, obligatoria: bool = False) -> datetime | None:
    if valor in (None, ""):
        if obligatoria:
            raise CapturaInvalida("error.api.developer_archivo_invalido")
        return None
    if not isinstance(valor, str):
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    texto_fecha = valor.strip()
    if not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})",
        texto_fecha,
    ):
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    try:
        momento = datetime.fromisoformat(texto_fecha.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CapturaInvalida("error.api.developer_archivo_invalido") from exc
    return momento.astimezone(timezone.utc).replace(tzinfo=None)


def _confianza_sidecar(valor) -> float | None:
    if valor in (None, ""):
        return None
    if isinstance(valor, bool):
        raise CapturaInvalida("error.api.developer_confianza_invalida")
    if isinstance(valor, (int, float)):
        numero = float(valor)
        if not math.isfinite(numero) or not 0 <= numero <= 1:
            raise CapturaInvalida("error.api.developer_confianza_invalida")
        return numero
    if isinstance(valor, str):
        return normalizar_confianza_etiqueta(valor)
    raise CapturaInvalida("error.api.developer_confianza_invalida")


def validar_version_ingesta(valor: str | None) -> str | None:
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise CapturaInvalida("error.api.developer_ingesta_version_invalida")
    texto = valor.strip()
    if not texto:
        return None
    if len(texto) > 40 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,39}", texto):
        raise CapturaInvalida("error.api.developer_ingesta_version_invalida")
    return texto


def _validar_video_sidecar(payload: dict, video_bytes: bytes | None) -> None:
    if not payload["video_sha256"]:
        if video_bytes is not None:
            raise CapturaInvalida("error.api.developer_video_no_coincide")
        return
    if video_bytes is None:
        raise CapturaInvalida("error.api.developer_video_requerido")
    if len(video_bytes) != payload["video_size"]:
        raise CapturaInvalida("error.api.developer_video_no_coincide")
    if hashlib.sha256(video_bytes).hexdigest() != payload["video_sha256"]:
        raise CapturaInvalida("error.api.developer_video_no_coincide")
    mime_real, _ = detectar_mime_video(video_bytes, payload["video_mime"])
    if mime_real != payload["video_mime"]:
        raise CapturaInvalida("error.api.developer_video_no_coincide")


def _payload_sidecar(contenido: bytes) -> dict:
    if len(contenido) > MAX_SIDECAR_BYTES:
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    try:
        datos = _json_estricto(contenido.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CapturaInvalida("error.api.developer_archivo_invalido") from exc
    if not isinstance(datos, dict) or datos.get("schema_version") != "1.0":
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    capture = datos.get("capture")
    if not isinstance(capture, dict):
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    uuid_crudo = capture.get("uuid")
    if not isinstance(uuid_crudo, str):
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    try:
        uuid_valido = str(UUID(uuid_crudo.strip()))
    except ValueError as exc:
        raise CapturaInvalida("error.api.developer_archivo_invalido") from exc
    if uuid_crudo.strip() != uuid_valido:
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    etiqueta_cruda = capture.get("label")
    if not isinstance(etiqueta_cruda, str):
        raise CapturaInvalida("error.api.developer_etiqueta_invalida")
    etiqueta = normalizar_etiqueta(etiqueta_cruda)
    label_status_crudo = capture.get("label_status")
    if label_status_crudo is None:
        label_status = "pendiente_confirmacion"
    elif isinstance(label_status_crudo, str) and label_status_crudo in (
        "pendiente_confirmacion", "confirmada", "rechazada"
    ):
        label_status = label_status_crudo
    else:
        raise CapturaInvalida("error.api.developer_metadatos_invalidos")
    label_source_crudo = capture.get("label_source")
    if label_source_crudo is None:
        label_source = "humano"
    elif isinstance(label_source_crudo, str) and re.fullmatch(
        r"[a-z][a-z0-9_]{0,15}", label_source_crudo
    ):
        label_source = label_source_crudo
    else:
        raise CapturaInvalida("error.api.developer_metadatos_invalidos")
    label_confidence = _confianza_sidecar(capture.get("label_confidence"))
    label_notes_crudo = capture.get("label_notes")
    if label_notes_crudo is not None and not isinstance(label_notes_crudo, str):
        raise CapturaInvalida("error.api.developer_notas_invalidas")
    label_notes = normalizar_notas_etiqueta(label_notes_crudo)
    label_confirmed_at = _leer_fecha_utc(capture.get("label_confirmed_at"))
    created_at = _leer_fecha_utc(capture.get("created_at"), obligatoria=True)
    if created_at > utcnow() + timedelta(minutes=5):
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    if label_confirmed_at is not None and label_confirmed_at < created_at:
        raise CapturaInvalida("error.api.developer_metadatos_invalidos")
    if label_status != "pendiente_confirmacion" and label_confirmed_at is None:
        raise CapturaInvalida("error.api.developer_metadatos_invalidos")
    duracion = normalizar_duracion(capture.get("duration_ms"))
    metadata_cruda = capture.get("metadata")
    if metadata_cruda is None:
        metadata_cruda = {}
    if not isinstance(metadata_cruda, dict):
        raise CapturaInvalida("error.api.developer_metadatos_invalidos")
    try:
        metadata_texto = json.dumps(metadata_cruda, ensure_ascii=False)
        metadata = validar_metadata(metadata_texto, duracion)
    except CapturaInvalida:
        raise
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise CapturaInvalida("error.api.developer_metadatos_invalidos") from exc
    backend_crudo = _texto_corto(capture.get("backend"), 40)
    if backend_crudo and metadata.get("backend") and backend_crudo != metadata["backend"]:
        raise CapturaInvalida("error.api.developer_metadatos_invalidos")
    backend = metadata.get("backend") or backend_crudo
    recorte_crudo = capture.get("recorte")
    recorte_meta = metadata.get("recorte")
    recorte = None
    if recorte_crudo is None:
        recorte = recorte_meta
    elif isinstance(recorte_crudo, dict):
        inicio = recorte_crudo.get("inicio_ms")
        fin = recorte_crudo.get("fin_ms")
        if (
            not isinstance(inicio, int)
            or isinstance(inicio, bool)
            or not isinstance(fin, int)
            or isinstance(fin, bool)
        ):
            raise CapturaInvalida("error.api.developer_metadatos_invalidos")
        if duracion <= 0 or not (0 <= inicio < fin <= duracion):
            raise CapturaInvalida("error.api.developer_metadatos_invalidos")
        if recorte_meta is not None and (
            recorte_meta["inicio_ms"] != inicio or recorte_meta["fin_ms"] != fin
        ):
            raise CapturaInvalida("error.api.developer_metadatos_invalidos")
        recorte = {"inicio_ms": inicio, "fin_ms": fin}
    else:
        raise CapturaInvalida("error.api.developer_metadatos_invalidos")
    if recorte is not None and duracion <= 0:
        raise CapturaInvalida("error.api.developer_metadatos_invalidos")
    logs_crudos = datos.get("logs", [])
    if not isinstance(logs_crudos, list):
        raise CapturaInvalida("error.api.developer_logs_invalidos")
    try:
        logs_texto = json.dumps(logs_crudos, ensure_ascii=False)
        logs = validar_logs(logs_texto)
    except CapturaInvalida:
        raise
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise CapturaInvalida("error.api.developer_logs_invalidos") from exc
    video_crudo = capture.get("video")
    video_sha256 = None
    video_mime = None
    video_size = 0
    video_archivo = None
    if video_crudo is not None:
        if not isinstance(video_crudo, dict):
            raise CapturaInvalida("error.api.developer_video_invalido")
        try:
            video_sha256, video_mime, video_size = normalizar_video_cliente(
                video_crudo.get("sha256"),
                video_crudo.get("mime"),
                video_crudo.get("bytes"),
            )
        except (AttributeError, TypeError) as exc:
            raise CapturaInvalida("error.api.developer_video_invalido") from exc
        if not video_sha256:
            raise CapturaInvalida("error.api.developer_video_invalido")
        video_archivo = f"captura-{uuid_valido}{extension_de_mime(video_mime)}"
        if video_crudo.get("file") != video_archivo:
            raise CapturaInvalida("error.api.developer_video_invalido")
    account = capture.get("account")
    if not isinstance(account, dict):
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    username = account.get("username")
    conjunto_code = account.get("conjunto_code")
    role = account.get("role") or ""
    account_id = account.get("id")
    if not isinstance(username, str) or not isinstance(conjunto_code, str) or not isinstance(role, str):
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    username = username.strip()
    conjunto_code = conjunto_code.strip()
    role = role.strip()
    if (
        not username
        or not conjunto_code
        or len(username) > 80
        or len(conjunto_code) > 40
        or len(role) > 20
        or (
            account_id is not None
            and (not isinstance(account_id, int) or isinstance(account_id, bool) or account_id <= 0)
        )
    ):
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    app_version = _texto_corto(capture.get("app_version"), 80) or "dev"
    return {
        "uuid": uuid_valido,
        "label": etiqueta,
        "label_status": label_status,
        "label_source": label_source,
        "label_confidence": label_confidence,
        "label_notes": label_notes,
        "label_confirmed_at": label_confirmed_at,
        "created_at": created_at,
        "app_version": app_version,
        "account_id": account_id,
        "account_username": username,
        "account_role": role,
        "account_conjunto_code": conjunto_code,
        "duration_ms": duracion,
        "recorte": recorte,
        "backend": backend,
        "modelos": metadata["modelos"],
        "umbrales": metadata["umbrales"],
        "metadata": metadata,
        "logs": logs,
        "video_sha256": video_sha256,
        "video_mime": video_mime,
        "video_size": video_size,
        "video_archivo": video_archivo,
    }


def validar_sidecar_manual(contenido: bytes, video_bytes: bytes | None = None) -> dict:
    payload = _payload_sidecar(contenido)
    _validar_video_sidecar(payload, video_bytes)
    return payload


def cargar_sidecar_manual(
    ruta_json: str | Path,
    ruta_video: str | Path | None = None,
) -> dict:
    ruta = Path(ruta_json).resolve()
    try:
        contenido = ruta.read_bytes()
    except OSError as exc:
        raise CapturaInvalida("error.api.developer_archivo_invalido") from exc
    payload = _payload_sidecar(contenido)
    if not payload["video_sha256"]:
        if ruta_video is not None:
            raise CapturaInvalida("error.api.developer_video_no_coincide")
        return payload
    if ruta_video is not None:
        ruta_v = Path(ruta_video)
    else:
        nombre = payload["video_archivo"]
        if Path(nombre).name != nombre or ".." in Path(nombre).parts:
            raise CapturaInvalida("error.api.developer_archivo_invalido")
        ruta_v = ruta.parent.joinpath(nombre)
        if ruta_v.parent.resolve() != ruta.parent:
            raise CapturaInvalida("error.api.developer_archivo_invalido")
    try:
        if not ruta_v.is_file():
            raise CapturaInvalida("error.api.developer_video_requerido")
        tamano = ruta_v.stat().st_size
    except OSError as exc:
        raise CapturaInvalida("error.api.developer_video_requerido") from exc
    if tamano > MAX_VIDEO_BYTES:
        raise CapturaInvalida(
            "error.api.developer_video_grande",
            max=MAX_VIDEO_BYTES // (1024 * 1024),
        )
    try:
        video_bytes = ruta_v.read_bytes()
    except OSError as exc:
        raise CapturaInvalida("error.api.developer_video_requerido") from exc
    _validar_video_sidecar(payload, video_bytes)
    return payload


def verificar_captura_manual(db: Session, captura: DeveloperCapture, payload: dict) -> None:
    if (
        captura.uuid != payload["uuid"]
        or captura.label != payload["label"]
        or (captura.username or "") != payload["account_username"]
        or (payload["account_role"] and captura.role != payload["account_role"])
        or (
            payload["account_id"] is not None
            and captura.user_id is not None
            and captura.user_id != payload["account_id"]
        )
        or (
            payload["account_conjunto_code"]
            and conjunto_codigo_captura(db, captura) != payload["account_conjunto_code"]
        )
    ):
        raise CapturaInvalida("error.api.developer_captura_conflicto")
    if (captura.duration_ms or 0) != payload["duration_ms"]:
        raise CapturaInvalida("error.api.developer_captura_conflicto")
    if captura.created_at != payload["created_at"]:
        raise CapturaInvalida("error.api.developer_captura_conflicto")
    recorte = payload["recorte"]
    if (
        captura.recorte_inicio_ms != (recorte["inicio_ms"] if recorte else None)
        or captura.recorte_fin_ms != (recorte["fin_ms"] if recorte else None)
    ):
        raise CapturaInvalida("error.api.developer_captura_conflicto")
    if (
        captura.sha256 != payload["video_sha256"]
        or (captura.video_mime or None) != payload["video_mime"]
        or (captura.video_size or 0) != payload["video_size"]
    ):
        raise CapturaInvalida("error.api.developer_video_no_coincide")


def resolver_cuenta_manual(db: Session, payload: dict) -> User:
    cuenta = (
        db.query(User)
        .join(Conjunto, User.conjunto_id == Conjunto.id)
        .filter(
            User.username == payload["account_username"],
            Conjunto.code == payload["account_conjunto_code"],
        )
        .first()
    )
    if cuenta is None or not cuenta.active or cuenta.conjunto is None or not cuenta.conjunto.active:
        raise CapturaInvalida("error.api.developer_cuenta_no_encontrada")
    if payload["account_id"] is not None and cuenta.id != payload["account_id"]:
        raise CapturaInvalida("error.api.developer_cuenta_no_encontrada")
    if payload["account_role"] and cuenta.role != payload["account_role"]:
        raise CapturaInvalida("error.api.developer_cuenta_no_encontrada")
    if not cuenta.developer_mode:
        raise CapturaInvalida("error.api.developer_cuenta_no_permitida")
    return cuenta


def registrar_captura_manual(
    db: Session,
    payload: dict,
    cuenta: User,
    *,
    dataset_version: str | None = None,
    aplicar: bool = True,
    email_status: str = "no_enviado",
    email_message_id: str | None = None,
    email_enviado_at: datetime | None = None,
) -> DeveloperCapture:
    """Crea la fila validada; con ``aplicar=False`` devuelve una instancia temporal no persistida."""
    version = validar_version_ingesta(dataset_version)
    if db.query(DeveloperCapture.id).filter(DeveloperCapture.uuid == payload["uuid"]).first():
        raise CapturaInvalida("error.api.developer_captura_duplicada")
    if payload["video_sha256"]:
        duplicada = (
            db.query(DeveloperCapture.id)
            .filter(
                DeveloperCapture.sha256 == payload["video_sha256"],
                DeveloperCapture.label == payload["label"],
            )
            .first()
        )
        if duplicada is not None:
            raise CapturaInvalida("error.api.developer_captura_duplicada")
    total_usuario = (
        db.query(DeveloperCapture)
        .filter(DeveloperCapture.user_id == cuenta.id)
        .count()
    )
    if total_usuario >= MAX_CAPTURAS_POR_USUARIO:
        raise CapturaInvalida("error.api.developer_cuota_capturas")
    if email_status not in ("no_enviado", "enviado"):
        raise CapturaInvalida("error.api.developer_correo_invalido")
    if email_enviado_at is not None and not isinstance(email_enviado_at, datetime):
        raise CapturaInvalida("error.api.developer_correo_invalido")
    if email_status == "enviado":
        if email_enviado_at is None or not (email_message_id or "").strip():
            raise CapturaInvalida("error.api.developer_correo_invalido")
    elif email_message_id or email_enviado_at is not None:
        raise CapturaInvalida("error.api.developer_correo_invalido")
    ahora = utcnow()
    recorte = payload["recorte"]
    captura = DeveloperCapture(
        uuid=payload["uuid"],
        user_id=cuenta.id,
        username=cuenta.username,
        role=cuenta.role,
        conjunto_id=cuenta.conjunto_id,
        label=payload["label"],
        label_status=payload["label_status"],
        label_source=payload["label_source"],
        label_confidence=payload["label_confidence"],
        label_notes=payload["label_notes"],
        label_confirmed_by_id=cuenta.id if payload["label_confirmed_at"] else None,
        label_confirmed_at=payload["label_confirmed_at"],
        video_key=None,
        sidecar_key="",
        video_mime=payload["video_mime"],
        video_size=payload["video_size"],
        sha256=payload["video_sha256"],
        duration_ms=payload["duration_ms"],
        recorte_inicio_ms=recorte["inicio_ms"] if recorte else None,
        recorte_fin_ms=recorte["fin_ms"] if recorte else None,
        app_version=payload["app_version"],
        backend=payload["backend"],
        modelos_json=json.dumps(payload["modelos"], ensure_ascii=False),
        umbrales_json=json.dumps(payload["umbrales"], ensure_ascii=False),
        logs_json=json.dumps(payload["logs"], ensure_ascii=False),
        metadata_json=json.dumps(payload["metadata"], ensure_ascii=False),
        consentimiento_at=payload["created_at"] or ahora,
        email_status=email_status,
        email_enviado_at=email_enviado_at,
        email_message_id=email_message_id,
        ingested_from="manual",
        ingestado_at=ahora,
        dataset_version=version,
        created_at=payload["created_at"] or ahora,
        updated_at=ahora,
    )
    if not aplicar:
        return captura
    try:
        db.add(captura)
        db.commit()
        db.refresh(captura)
        return captura
    except IntegrityError as exc:
        db.rollback()
        raise CapturaInvalida("error.api.developer_captura_duplicada") from exc
    except Exception as exc:
        db.rollback()
        raise CapturaInvalida("error.api.developer_conflicto_guardado") from exc


def marcar_ingesta_manual(
    db: Session,
    captura: DeveloperCapture,
    *,
    dataset_version: str | None = None,
    forzar: bool = False,
    aplicar: bool = True,
) -> bool:
    """Marca la captura como ingerida manualmente; no toca etiqueta ni correo.

    Devuelve True si la marca cambió (o cambiaría en dry-run). Solo
    ``ingestado_at`` distinto de NULL significa que la captura ya está marcada;
    ``dataset_version`` solo se llena cuando se indica explícitamente.
    """
    version = validar_version_ingesta(dataset_version)
    if captura.ingestado_at is not None:
        if version is None or version == captura.dataset_version:
            return False
        if not forzar:
            raise CapturaInvalida("error.api.developer_ingesta_conflicto")
        if not aplicar:
            return True
        filtro = [
            DeveloperCapture.id == captura.id,
            DeveloperCapture.ingestado_at.isnot(None),
            (
                DeveloperCapture.dataset_version == captura.dataset_version
                if captura.dataset_version is not None
                else DeveloperCapture.dataset_version.is_(None)
            ),
        ]
        ahora = utcnow()
        try:
            actualizadas = (
                db.query(DeveloperCapture)
                .filter(*filtro)
                .update(
                    {
                        "dataset_version": version,
                        "ingested_from": "manual",
                        "ingestado_at": ahora,
                        "updated_at": ahora,
                    },
                    synchronize_session=False,
                )
            )
            db.commit()
            db.refresh(captura)
        except Exception as exc:
            db.rollback()
            raise CapturaInvalida("error.api.developer_conflicto_guardado") from exc
        if not actualizadas:
            if captura.ingestado_at is not None and captura.dataset_version == version:
                return False
            raise CapturaInvalida("error.api.developer_ingesta_conflicto")
        return True
    if not aplicar:
        return True
    ahora = utcnow()
    cambios = {
        "ingestado_at": ahora,
        "ingested_from": "manual",
        "updated_at": ahora,
    }
    if version is not None:
        cambios["dataset_version"] = version
    try:
        actualizadas = (
            db.query(DeveloperCapture)
            .filter(
                DeveloperCapture.id == captura.id,
                DeveloperCapture.ingestado_at.is_(None),
            )
            .update(cambios, synchronize_session=False)
        )
        db.commit()
        db.refresh(captura)
    except Exception as exc:
        db.rollback()
        raise CapturaInvalida("error.api.developer_conflicto_guardado") from exc
    if not actualizadas:
        if captura.ingestado_at is not None and (
            version is None or version == captura.dataset_version
        ):
            return False
        raise CapturaInvalida("error.api.developer_ingesta_conflicto")
    return True


def captura_de_usuario(db: Session, uuid: str, user: User) -> DeveloperCapture | None:
    return (
        db.query(DeveloperCapture)
        .filter(DeveloperCapture.uuid == uuid, DeveloperCapture.user_id == user.id)
        .first()
    )


def captura_dict(captura: DeveloperCapture) -> dict:
    return {
        "uuid": captura.uuid,
        "label": captura.label,
        "label_status": captura.label_status,
        "label_source": captura.label_source,
        "label_confidence": captura.label_confidence,
        "label_notes": captura.label_notes or "",
        "label_confirmed_at": _fecha_iso(captura.label_confirmed_at) if captura.label_confirmed_at else None,
        "recorte": (
            {"inicio_ms": captura.recorte_inicio_ms, "fin_ms": captura.recorte_fin_ms}
            if captura.recorte_inicio_ms is not None and captura.recorte_fin_ms is not None
            else None
        ),
        "email_status": captura.email_status,
        "email_enviado_at": _fecha_iso(captura.email_enviado_at) if captura.email_enviado_at else None,
        "created_at": _fecha_iso(captura.created_at),
        "duration_ms": captura.duration_ms,
        "video_size": captura.video_size,
        "video_mime": captura.video_mime,
        "video_archivo": nombre_archivo_video(captura),
        "json_archivo": nombre_archivo_json(captura),
        "sha256": captura.sha256,
        "backend": captura.backend,
        "app_version": captura.app_version,
        "has_video": captura.tiene_video,
        "ingested_from": captura.ingested_from,
        "ingestado_at": _fecha_iso(captura.ingestado_at) if captura.ingestado_at else None,
        "dataset_version": captura.dataset_version,
    }


def _linea_camara(captura: DeveloperCapture) -> str:
    metadata = _metadata_de_captura(captura)
    camara = metadata.get("camara")
    if not isinstance(camara, dict):
        return "—"
    etiqueta = camara.get("etiqueta") or "sin nombre"
    device_id = camara.get("device_id") or "sin id"
    ancho = int(_numero_camara(camara.get("ancho_px"), 20_000))
    alto = int(_numero_camara(camara.get("alto_px"), 20_000))
    fps = _numero_camara(camara.get("fps"), 240)
    partes = [
        etiqueta,
        f"id {device_id}",
        f"{ancho}x{alto}" if (ancho and alto) else "resolución sin dato",
        f"{fps:g} fps" if fps else "fps sin dato",
    ]
    facing = camara.get("facing_mode")
    if facing:
        partes.append(f"facing {facing}")
    return " · ".join(partes)


def _cuerpo_correo(captura: DeveloperCapture, username: str, role: str, conjunto_codigo: str, logs_count: int) -> str:
    lineas = [
        "Captura del restaurador experimental con IA (modo developer).",
        "",
        f"UUID: {captura.uuid}",
        f"Etiqueta: {captura.label}",
        f"Fecha UTC: {_fecha_iso(captura.created_at)}",
        f"Cuenta: {username} ({role}) · conjunto: {conjunto_codigo or '—'}",
        f"Versión de la app: {captura.app_version}",
        f"Backend: {captura.backend or '—'}",
        f"Duración: {captura.duration_ms} ms",
        f"Recorte: {captura.recorte_inicio_ms if captura.recorte_inicio_ms is not None else '—'}–{captura.recorte_fin_ms if captura.recorte_fin_ms is not None else '—'} ms (rango no destructivo)",
        f"Etiqueta confirmada por la persona: {_fecha_iso(captura.label_confirmed_at) if captura.label_confirmed_at else '—'}",
        f"Confianza: {captura.label_confidence if captura.label_confidence is not None else '—'}",
        f"Notas: {captura.label_notes or '—'}",
        f"Cámara: {_linea_camara(captura)}",
        f"Video: {'sí' if (captura.sha256 or captura.video_key) else 'no'} · {captura.video_size} bytes · {captura.video_mime or '—'}",
        f"SHA-256 del video: {captura.sha256 or '—'}",
        f"Logs: {logs_count} eventos",
        f"Estado de etiqueta: {captura.label_status} ({captura.label_source})",
        "",
        "Se adjuntan el video (si existe) y el sidecar JSON (logs + metadatos).",
        "Esta captura queda pendiente de confirmación agéntica/curaduría antes de entrar al dataset versionado.",
    ]
    return "\n".join(lineas)


def validar_video_para_envio(
    captura: DeveloperCapture, video_bytes: bytes | None
) -> tuple[str, str]:
    """Comprueba que el video subido coincide con la ficha de la captura."""
    if not captura.sha256:
        if captura.tiene_video or video_bytes:
            raise CapturaInvalida("error.api.developer_video_no_coincide")
        return "", ""
    if not video_bytes:
        raise CapturaInvalida("error.api.developer_video_requerido")
    mime_real, extension = detectar_mime_video(video_bytes, None)
    if (
        (captura.video_mime and mime_real != captura.video_mime)
        or len(video_bytes) != captura.video_size
        or hashlib.sha256(video_bytes).hexdigest() != captura.sha256
    ):
        raise CapturaInvalida("error.api.developer_video_no_coincide")
    return mime_real, extension


def _preparar_adjuntos(
    captura: DeveloperCapture,
    video_bytes: bytes | None,
    *,
    conjunto_codigo: str,
    validacion_video: tuple[str, str],
) -> tuple[list[dict], int]:
    """Arma video + sidecar en memoria; nada se persiste en el servidor."""
    adjuntos: list[dict] = []
    mime_real, extension = validacion_video
    if mime_real:
        maintype, _, subtype = mime_real.partition("/")
        adjuntos.append(
            {
                "bytes": video_bytes,
                "filename": f"captura-{captura.uuid}{extension}",
                "maintype": maintype or "video",
                "subtype": subtype or "webm",
            }
        )
    datos_sidecar = sidecar_bytes(captura, conjunto_codigo=conjunto_codigo)
    adjuntos.append(
        {
            "bytes": datos_sidecar,
            "filename": nombre_archivo_json(captura),
            "maintype": "application",
            "subtype": "json",
        }
    )
    total = sum(len(item["bytes"]) for item in adjuntos)
    if total > MAX_TOTAL_CORREO:
        raise CapturaInvalida(
            "error.api.developer_adjuntos_grande",
            estado_http=413,
            max=MAX_TOTAL_CORREO // (1024 * 1024),
        )
    return adjuntos, len(_logs_de_captura(captura))


def _marcar_error_envio(db: Session, captura: DeveloperCapture, detalle: str) -> None:
    for intento in range(2):
        try:
            actualizada = (
                db.query(DeveloperCapture)
                .filter(
                    DeveloperCapture.id == captura.id,
                    DeveloperCapture.email_status == "enviando",
                )
                .update(
                    {
                        DeveloperCapture.email_status: "error",
                        DeveloperCapture.email_error: detalle[:300],
                    },
                    synchronize_session=False,
                )
            )
            db.commit()
            if actualizada or db.is_active:
                db.refresh(captura)
            return
        except Exception:
            log.exception(
                "developer_captura_marcar_error_fallo uuid=%s intento=%s",
                getattr(captura, "uuid", ""),
                intento + 1,
            )
            try:
                db.rollback()
            except Exception:
                pass


async def enviar_correo_captura(
    db: Session,
    captura: DeveloperCapture,
    video_bytes: bytes | None = None,
) -> dict:
    if captura.email_status == "enviado":
        return {
            "ok": True,
            "email_status": "enviado",
            "ya_enviado": True,
            "message_id": captura.email_message_id or "",
        }
    validacion_video = await asyncio.to_thread(
        validar_video_para_envio, captura, video_bytes or None
    )
    username = captura.username
    role = captura.role
    conjunto_codigo = conjunto_codigo_captura(db, captura)
    adaptadores = recordatorios.adaptadores_actuales(db)
    adaptador = adaptadores.get(recordatorios.CANAL_EMAIL)
    if (
        adaptador is None
        or not getattr(adaptador, "configurado", False)
        or not getattr(adaptador, "habilitado_global", True)
    ):
        db.query(DeveloperCapture).filter(
            DeveloperCapture.id == captura.id,
            ~DeveloperCapture.email_status.in_(("enviado", "enviando")),
        ).update(
            {"email_status": "no_configurado", "email_error": None},
            synchronize_session=False,
        )
        db.commit()
        db.expire_all()
        db.refresh(captura)
        if captura.email_status == "enviado":
            return {
                "ok": True,
                "email_status": "enviado",
                "ya_enviado": True,
                "message_id": captura.email_message_id or "",
            }
        if captura.email_status == "enviando":
            raise EnvioEnCurso()
        raise SMTPNoDisponible()

    # Reclamo atómico antes de abrir SMTP: dos pestañas no pueden duplicar el
    # correo. CLAIM_ENVIO_MINUTOS debe superar siempre el peor caso SMTP; el
    # timeout de red es 15 s, así que 15 min deja margen sin reclamar un envío
    # vivo y permite retomar uno abandonado por un proceso caído.
    ahora = utcnow()
    limite_viejo = ahora - timedelta(minutes=CLAIM_ENVIO_MINUTOS)
    reclamada = (
        db.query(DeveloperCapture)
        .filter(
            DeveloperCapture.id == captura.id,
            DeveloperCapture.user_id == captura.user_id,
            DeveloperCapture.email_status != "enviado",
            or_(
                DeveloperCapture.email_status != "enviando",
                DeveloperCapture.updated_at < limite_viejo,
            ),
        )
        .update(
            {"email_status": "enviando", "updated_at": ahora},
            synchronize_session=False,
        )
    )
    db.commit()
    db.expire_all()
    if not reclamada:
        db.refresh(captura)
        if captura.email_status == "enviado":
            return {
                "ok": True,
                "email_status": "enviado",
                "ya_enviado": True,
                "message_id": captura.email_message_id or "",
            }
        raise EnvioEnCurso()
    db.refresh(captura)

    # Todo el tramo posterior al reclamo garantiza salida de `enviando`,
    # incluso ante errores inesperados o cancelación del cliente.
    try:
        adjuntos, logs_count = await asyncio.to_thread(
            _preparar_adjuntos,
            captura,
            video_bytes or None,
            conjunto_codigo=conjunto_codigo,
            validacion_video=validacion_video,
        )
        asunto = f"[VIE Developer] Captura {captura.label} {captura.uuid[:8]}"
        cuerpo = _cuerpo_correo(captura, username, role, conjunto_codigo, logs_count)
        cabeceras = {"X-Vie-Capture-UUID": captura.uuid}
        try:
            message_id = await adaptador.enviar_con_adjuntos(
                email_desarrolladores(), asunto, cuerpo, adjuntos, cabeceras=cabeceras
            )
        except Exception as exc:
            detalle = recordatorios.detalle_error(exc)
            _marcar_error_envio(db, captura, detalle)
            log.warning(
                "developer_captura_envio_error uuid=%s tipo=%s detalle=%s",
                captura.uuid,
                type(exc).__name__,
                detalle,
            )
            raise EnvioFallido() from exc

        message_id = str(message_id or "")[:200]
        captura.email_status = "enviado"
        captura.email_enviado_at = utcnow()
        captura.email_message_id = message_id
        captura.email_error = None
        db.commit()
        log.info(
            "developer_captura_enviada uuid=%s etiqueta=%s message_id=%s",
            captura.uuid,
            captura.label,
            message_id,
        )
        return {
            "ok": True,
            "email_status": "enviado",
            "ya_enviado": False,
            "message_id": message_id,
        }
    except CapturaInvalida as exc:
        _marcar_error_envio(db, captura, exc.clave)
        raise
    except EnvioFallido:
        raise
    except BaseException as exc:
        if captura.email_status == "enviando":
            if isinstance(exc, asyncio.CancelledError):
                detalle = "envio_cancelado"
            else:
                detalle = recordatorios.detalle_error(exc)
            try:
                _marcar_error_envio(db, captura, detalle)
            except Exception:
                log.exception("developer_captura_estado_error_fallo uuid=%s", captura.uuid)
            if isinstance(exc, asyncio.CancelledError):
                raise
            log.warning(
                "developer_captura_envio_inesperado uuid=%s tipo=%s",
                captura.uuid,
                type(exc).__name__,
            )
            raise EnvioFallido() from exc
        raise


async def leer_cuerpo(request) -> bytes:
    """Lee el cuerpo binario del video por bloques; tope ``MAX_VIDEO_BYTES``.

    Si el cuerpo excede el tope, se limpian los bloques acumulados y se corta la
    lectura con 413 sin seguir consumiendo bytes. El middleware global de 32 MB
    es otra barrera para cuerpos chunked. No usa archivos temporales: el video
    vive en memoria el tiempo del envío y se descarta al responder. Un cuerpo
    vacío devuelve ``b""``.
    """
    bloques = []
    total = 0
    async for bloque in request.stream():
        if not bloque:
            continue
        total += len(bloque)
        if total > MAX_VIDEO_BYTES:
            bloques.clear()
            raise CapturaInvalida(
                "error.api.developer_video_grande",
                estado_http=413,
                max=MAX_VIDEO_BYTES // (1024 * 1024),
            )
        bloques.append(bloque)
    return b"".join(bloques)


async def drenar_cuerpo(request, maximo: int = MAX_VIDEO_BYTES) -> int:
    """Descarta el cuerpo por bloques (sin guardarlo) y devuelve sus bytes.

    Se usa para drenar cuerpos inesperados o de capturas ya enviadas sin
    retener el video en memoria; corta en cuanto supera ``maximo`` y el
    middleware global de 32 MB es otra barrera para chunked.
    """
    total = 0
    async for bloque in request.stream():
        if not bloque:
            continue
        total += len(bloque)
        if total > maximo:
            raise CapturaInvalida(
                "error.api.developer_video_grande",
                estado_http=413,
                max=maximo // (1024 * 1024),
            )
    return total
