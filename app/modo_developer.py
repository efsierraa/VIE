"""Modo developer: captura de video, logs y etiqueta del restaurador experimental.

El laboratorio vive en ``/developer`` y solo está disponible para cuentas con
``users.developer_mode``. Los archivos se guardan fuera de ``app/static`` en
``VIE_DEVELOPER_MATERIAL_DIR`` (por defecto ``ignored/test_material``) con un
sidecar JSON que reúne metadatos y logs; la base conserva la trazabilidad y
los estados de confirmación futura. Este módulo no modifica el dataset curado
de ``datasets/escaneo-guias/``: las capturas quedan pendientes de curaduría y
de la confirmación agéntica que se definirá en el TBD de ingesta de correos.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import os
import re
import secrets
from datetime import timedelta, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import integraciones, recordatorios
from app.contactos import ContactoInvalido, normalizar_email
from app.models import DeveloperCapture, User
from app.utils import utcnow

log = logging.getLogger("vie")

RAIZ = Path(__file__).resolve().parents[1]
MATERIAL_DIR_DEFECTO = RAIZ / "ignored" / "test_material"
EMAIL_DESARROLLADORES_DEFECTO = "soporte@vie-app.co"
PATRON_ETIQUETA = re.compile(r"^[A-Za-z0-9-]{6,40}$")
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
BLOQUE = 64 * 1024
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


def _raiz_permitida() -> Path:
    valor = (os.environ.get("VIE_DEVELOPER_ALLOWED_ROOT") or "").strip()
    base = Path(valor).expanduser() if valor else RAIZ / "ignored"
    return base.resolve()


def _ruta_protegida() -> Path:
    return (RAIZ / "app" / "static").resolve()


def _resolver_directorio(valor: str) -> Path:
    base = Path(valor).expanduser() if valor else MATERIAL_DIR_DEFECTO
    if not base.is_absolute():
        base = RAIZ / base
    ruta_texto = os.path.realpath(str(base))
    raiz_texto = os.path.realpath(str(_raiz_permitida()))
    protegida_texto = os.path.realpath(str(_ruta_protegida()))
    try:
        dentro_raiz = os.path.commonpath([ruta_texto, raiz_texto]) == raiz_texto
        dentro_protegida = os.path.commonpath([ruta_texto, protegida_texto]) == protegida_texto
    except ValueError as exc:
        raise CapturaInvalida("error.api.developer_directorio_invalido") from exc
    if not dentro_raiz or dentro_protegida:
        raise CapturaInvalida("error.api.developer_directorio_invalido")
    return Path(ruta_texto)


def directorio_material(db: Session | None = None) -> Path:
    """Directorio efectivo: ajuste de /plataforma, entorno o valor por defecto."""
    configurado = ""
    if db is not None:
        try:
            reg = integraciones.obtener(db, crear=False)
            configurado = (getattr(reg, "developer_material_dir", "") or "").strip()
        except Exception:
            log.exception("developer_directorio_lectura_error")
    valor = configurado or (os.environ.get("VIE_DEVELOPER_MATERIAL_DIR") or "").strip()
    return _resolver_directorio(valor)


def info_directorio(db: Session | None = None) -> dict:
    configurado = ""
    if db is not None:
        try:
            reg = integraciones.obtener(db, crear=False)
            configurado = (getattr(reg, "developer_material_dir", "") or "").strip()
        except Exception:
            log.exception("developer_directorio_lectura_error")
    env = (os.environ.get("VIE_DEVELOPER_MATERIAL_DIR") or "").strip()
    error = ""
    try:
        efectivo = str(directorio_material(db))
    except CapturaInvalida as exc:
        efectivo = ""
        error = exc.clave
    return {
        "configurado": configurado,
        "entorno": env,
        "efectivo": efectivo,
        "defecto": str(MATERIAL_DIR_DEFECTO),
        "origen": "plataforma" if configurado else ("entorno" if env else "defecto"),
        "error": error,
    }


def configurar_directorio(db: Session, valor: str, actor: str | None = None) -> dict:
    """Guarda la carpeta editable (vacía vuelve al entorno/defecto).

    Valida texto y además resuelve la ruta real contra la raíz permitida
    (siguiendo enlaces simbólicos) antes de persistirla, excluyendo
    ``app/static``.
    """
    texto = (valor or "").strip()
    if len(texto) > 500 or any(ord(ch) < 32 or ord(ch) == 127 for ch in texto):
        raise CapturaInvalida("error.api.developer_directorio_invalido")
    if texto:
        normalizado = texto.replace("\\", "/")
        partes = [parte for parte in normalizado.split("/") if parte]
        if any(parte in (".", "..") for parte in partes):
            raise CapturaInvalida("error.api.developer_directorio_invalido")
        minusculas = [parte.lower() for parte in partes]
        for indice in range(len(minusculas) - 1):
            if minusculas[indice] == "app" and minusculas[indice + 1] == "static":
                raise CapturaInvalida("error.api.developer_directorio_invalido")
        _resolver_directorio(normalizado)
    else:
        normalizado = ""
    reg = integraciones.obtener(db, crear=True)
    reg.developer_material_dir = normalizado
    reg.actualizado_por = actor
    reg.actualizado_at = utcnow()
    db.commit()
    env = (os.environ.get("VIE_DEVELOPER_MATERIAL_DIR") or "").strip()
    if normalizado:
        efectivo = str(_resolver_directorio(normalizado))
        origen = "plataforma"
    elif env:
        efectivo = str(_resolver_directorio(env))
        origen = "entorno"
    else:
        efectivo = str(_resolver_directorio(""))
        origen = "defecto"
    return {
        "configurado": normalizado,
        "entorno": env,
        "efectivo": efectivo,
        "defecto": str(MATERIAL_DIR_DEFECTO),
        "origen": origen,
    }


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


def validar_metadata(raw: str | None, duracion_ms: int | None = None) -> dict:
    if raw is None or not str(raw).strip():
        return {"session_id": "", "backend": "", "modelos": [], "umbrales": {}, "ancho": 0, "alto": 0}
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
    }


def _escribir_atomico(ruta: Path, datos: bytes) -> None:
    temporal = ruta.with_name(f".{ruta.name}.{secrets.token_hex(6)}.tmp")
    try:
        temporal.write_bytes(datos)
        os.replace(temporal, ruta)
    except Exception:
        try:
            temporal.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _ruta_segura(base: Path, clave: str) -> Path:
    if not clave or clave != Path(clave).name or clave in (".", ".."):
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    base_resuelta = base.resolve()
    cruda = base_resuelta / clave
    if cruda.is_symlink():
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    ruta = cruda.resolve()
    if ruta == base_resuelta or not ruta.is_relative_to(base_resuelta):
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    return ruta


def _fecha_iso(valor) -> str:
    if valor is None:
        return ""
    momento = valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)
    return momento.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def construir_sidecar(
    captura: DeveloperCapture,
    *,
    logs: list[dict],
    metadata: dict,
    username: str,
    role: str,
    conjunto_codigo: str,
    video_archivo: str | None,
) -> dict:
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
                "username": username,
                "role": role,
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
            "metadata": metadata,
            "video": (
                {
                    "file": video_archivo,
                    "mime": captura.video_mime,
                    "bytes": captura.video_size,
                    "sha256": captura.sha256,
                }
                if captura.video_key
                else None
            ),
            "ingested_from": captura.ingested_from,
            "dataset_version": captura.dataset_version,
        },
        "logs": logs,
    }


def guardar_captura(
    db: Session,
    user: User,
    *,
    label: str,
    video_bytes: bytes | None,
    video_mime: str | None,
    duracion_ms: int | str | None,
    metadata_raw: str | None,
    logs_raw: str | None,
    consentimiento: str | None,
    confirmacion_etiqueta: str | None = None,
    notas_etiqueta: str | None = None,
    confianza_etiqueta: str | None = None,
) -> tuple[DeveloperCapture, bool]:
    """Valida y guarda una captura; devuelve (captura, creada)."""
    etiqueta = normalizar_etiqueta(label)
    validar_consentimiento(consentimiento)
    validar_confirmacion_etiqueta(confirmacion_etiqueta)
    notas = normalizar_notas_etiqueta(notas_etiqueta)
    confianza = normalizar_confianza_etiqueta(confianza_etiqueta)
    duracion = normalizar_duracion(duracion_ms)
    metadata = validar_metadata(metadata_raw, duracion)
    logs = validar_logs(logs_raw)

    video_mime_real = None
    extension = ""
    sha = None
    if video_bytes:
        video_mime_real, extension = detectar_mime_video(video_bytes, video_mime)
        sha = hashlib.sha256(video_bytes).hexdigest()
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
    stem = f"{ahora:%Y-%m-%d %H-%M-%S}-{etiqueta}-{uuid[:8]}"
    video_key = f"{stem}{extension}" if sha else None
    sidecar_key = f"{stem}.json"
    conjunto = getattr(user, "conjunto", None)
    conjunto_codigo = getattr(conjunto, "code", "") or ""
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
        video_key=video_key,
        sidecar_key=sidecar_key,
        video_mime=video_mime_real,
        video_size=len(video_bytes) if video_bytes else 0,
        sha256=sha,
        duration_ms=duracion,
        recorte_inicio_ms=(metadata.get("recorte") or {}).get("inicio_ms"),
        recorte_fin_ms=(metadata.get("recorte") or {}).get("fin_ms"),
        app_version=version_app(),
        backend=metadata["backend"],
        modelos_json=json.dumps(metadata["modelos"], ensure_ascii=False),
        umbrales_json=json.dumps(metadata["umbrales"], ensure_ascii=False),
        consentimiento_at=ahora,
        email_status="no_enviado",
        ingested_from="app",
        created_at=ahora,
        updated_at=ahora,
    )
    sidecar = construir_sidecar(
        captura,
        logs=logs,
        metadata=metadata,
        username=user.username,
        role=user.role,
        conjunto_codigo=conjunto_codigo,
        video_archivo=video_key,
    )
    sidecar_datos = json.dumps(sidecar, ensure_ascii=False, indent=2).encode("utf-8")
    if len(sidecar_datos) > MAX_SIDECAR_BYTES:
        raise CapturaInvalida("error.api.developer_logs_invalidos")

    base = directorio_material(db)
    escritos: list[Path] = []
    try:
        base.mkdir(parents=True, exist_ok=True)
        if video_key:
            ruta_video = _ruta_segura(base, video_key)
            _escribir_atomico(ruta_video, video_bytes or b"")
            escritos.append(ruta_video)
        ruta_sidecar = _ruta_segura(base, sidecar_key)
        _escribir_atomico(ruta_sidecar, sidecar_datos)
        escritos.append(ruta_sidecar)
        db.add(captura)
        db.commit()
        db.refresh(captura)
        return captura, True
    except IntegrityError as exc:
        db.rollback()
        for ruta in escritos:
            try:
                ruta.unlink(missing_ok=True)
            except OSError:
                pass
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
    except Exception as exc:
        db.rollback()
        for ruta in escritos:
            try:
                ruta.unlink(missing_ok=True)
            except OSError:
                pass
        if isinstance(exc, OSError):
            log.warning(
                "developer_captura_escritura_error tipo=%s", type(exc).__name__
            )
            raise CapturaInvalida("error.api.developer_directorio_invalido") from exc
        raise


def captura_de_usuario(db: Session, uuid: str, user: User) -> DeveloperCapture | None:
    return (
        db.query(DeveloperCapture)
        .filter(DeveloperCapture.uuid == uuid, DeveloperCapture.user_id == user.id)
        .first()
    )


def ruta_archivo(captura: DeveloperCapture, tipo: str, db: Session | None = None) -> Path:
    if tipo == "video":
        clave = captura.video_key
    elif tipo == "sidecar":
        clave = captura.sidecar_key
    else:
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    if not clave:
        raise CapturaInvalida("error.api.developer_archivo_no_encontrado")
    base = directorio_material(db)
    ruta = _ruta_segura(base, clave)
    if not ruta.is_file():
        raise CapturaInvalida("error.api.developer_archivo_no_encontrado")
    return ruta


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
        "sha256": captura.sha256,
        "backend": captura.backend,
        "app_version": captura.app_version,
        "has_video": bool(captura.video_key),
        "dataset_version": captura.dataset_version,
    }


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
        f"Video: {'sí' if captura.video_key else 'no'} · {captura.video_size} bytes · {captura.video_mime or '—'}",
        f"SHA-256 del video: {captura.sha256 or '—'}",
        f"Logs: {logs_count} eventos",
        f"Estado de etiqueta: {captura.label_status} ({captura.label_source})",
        "",
        "El video y su sidecar JSON (logs + metadatos) van adjuntos.",
        "Esta captura queda pendiente de confirmación agéntica/curaduría antes de entrar al dataset versionado.",
    ]
    return "\n".join(lineas)


def _preparar_adjuntos(captura: DeveloperCapture, base: Path) -> tuple[list[dict], int]:
    """Lee video/sidecar fuera del event loop y arma los adjuntos del correo."""
    adjuntos: list[dict] = []
    if captura.video_key:
        ruta_video = _ruta_segura(base, captura.video_key)
        if not ruta_video.is_file() or ruta_video.is_symlink():
            raise CapturaInvalida("error.api.developer_archivo_no_encontrado")
        if ruta_video.stat().st_size > MAX_VIDEO_BYTES:
            raise CapturaInvalida(
                "error.api.developer_video_grande",
                estado_http=413,
                max=MAX_VIDEO_BYTES // (1024 * 1024),
            )
        datos_video = ruta_video.read_bytes()
        if len(datos_video) > MAX_VIDEO_BYTES:
            raise CapturaInvalida(
                "error.api.developer_video_grande",
                estado_http=413,
                max=MAX_VIDEO_BYTES // (1024 * 1024),
            )
        mime = captura.video_mime or "video/webm"
        maintype, _, subtype = mime.partition("/")
        adjuntos.append(
            {
                "bytes": datos_video,
                "filename": f"captura-{captura.uuid[:8]}{ruta_video.suffix}",
                "maintype": maintype or "video",
                "subtype": subtype or "webm",
            }
        )
    ruta_sidecar = _ruta_segura(base, captura.sidecar_key)
    if not ruta_sidecar.is_file() or ruta_sidecar.is_symlink():
        raise CapturaInvalida("error.api.developer_archivo_no_encontrado")
    if ruta_sidecar.stat().st_size > MAX_SIDECAR_BYTES:
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    datos_sidecar = ruta_sidecar.read_bytes()
    if len(datos_sidecar) > MAX_SIDECAR_BYTES:
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    try:
        sidecar = _json_estricto(datos_sidecar.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CapturaInvalida("error.api.developer_archivo_invalido") from exc
    if not isinstance(sidecar, dict):
        raise CapturaInvalida("error.api.developer_archivo_invalido")
    adjuntos.append(
        {
            "bytes": datos_sidecar,
            "filename": f"captura-{captura.uuid[:8]}.json",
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
    return adjuntos, len(sidecar.get("logs") or [])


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
    *,
    username: str,
    role: str,
    conjunto_codigo: str,
) -> dict:
    if captura.email_status == "enviado":
        return {
            "ok": True,
            "email_status": "enviado",
            "ya_enviado": True,
            "message_id": captura.email_message_id or "",
        }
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
        base = directorio_material(db)
        adjuntos, logs_count = await asyncio.to_thread(
            _preparar_adjuntos, captura, base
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


async def leer_video(archivo) -> bytes:
    """Lee el UploadFile por bloques y corta al superar el máximo."""
    bloques = []
    total = 0
    while True:
        bloque = await archivo.read(BLOQUE)
        if not bloque:
            return b"".join(bloques)
        total += len(bloque)
        if total > MAX_VIDEO_BYTES:
            raise CapturaInvalida(
                "error.api.developer_video_grande",
                estado_http=413,
                max=MAX_VIDEO_BYTES // (1024 * 1024),
            )
        bloques.append(bloque)
