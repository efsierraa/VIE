"""Lectura y validación de capturas de ``/developer`` para ingesta local o por correo.

El módulo separa la parte pura (correo, adjuntos, staging y configuración IMAP)
de la escritura en ``developer_captures`` que vive en el CLI
``scripts/ingerir_capturas_developer.py``. El correo se trata como datos: solo
se aceptan remitentes permitidos, la cabecera ``X-Vie-Capture-UUID``, el
asunto exacto y los adjuntos ``captura-<uuid>.json`` + video; el cuerpo no se
interpreta ni se guarda.
"""
from __future__ import annotations

import contextlib
import hashlib
import imaplib
import json
import logging
import os
import re
import ssl
import tempfile
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from pathlib import Path
from uuid import UUID

log = logging.getLogger("vie")

ROOT = Path(__file__).resolve().parents[1]
REMITENTE_CAPTURA_DEFECTO = "notificaciones@vie-app.co"
STAGING_DEFECTO = ROOT / "ignored" / "ingesta-correo"
MAX_CORREO_BYTES = 26 * 1024 * 1024
STAGING_MAX_BYTES_DEFECTO = 512 * 1024 * 1024
MAX_ASUNTO = 200
PATRON_CAPTURA_JSON = re.compile(r"^captura-([0-9a-f-]{36})\.json$")
PATRON_MESSAGE_ID = re.compile(r"^<[\x21-\x3b\x3d\x3f-\x7e]{1,198}>$")
PATRON_FALLO_AUTENTICACION = re.compile(
    r"\b(?:spf|dkim|dmarc)=(?:fail|softfail|permerror|temperror|reject)\b",
    re.IGNORECASE,
)


class ConfiguracionInvalida(RuntimeError):
    """Falta configuración o hay un dato de entorno inválido."""


class CorreoInvalido(ValueError):
    """El mensaje no es una captura válida y no debe procesarse."""

    def __init__(self, codigo: str, detalle: str = ""):
        super().__init__(codigo)
        self.codigo = codigo
        self.detalle = detalle


MENSAJES_CORREO = {
    "mensaje_grande": "El correo supera el tamaño máximo permitido.",
    "remitente_no_permitido": "El remitente no está permitido para capturas developer.",
    "autenticacion_rechazada": "El correo trae un resultado de autenticación fallido.",
    "autenticacion_no_verificada": "El correo no prueba un dominio autenticado para el remitente permitido.",
    "etiqueta_no_pendiente": "El sidecar no está pendiente de confirmación o su origen no es humano.",
    "cabecera_uuid_faltante": "Falta la cabecera X-Vie-Capture-UUID o hay más de una.",
    "cabecera_uuid_invalida": "La cabecera X-Vie-Capture-UUID no contiene un UUID válido.",
    "message_id_faltante": "El correo no tiene un Message-ID válido.",
    "asunto_invalido": "El asunto no corresponde a una captura de /developer.",
    "adjuntos_faltantes": "El correo no adjunta el sidecar JSON esperado.",
    "adjunto_inesperado": "El correo incluye un adjunto que no corresponde a la captura.",
    "adjunto_duplicado": "El correo repite un adjunto de la captura.",
    "adjunto_demasiado_grande": "Un adjunto supera el tamaño máximo permitido.",
    "uuid_no_coincide": "El UUID del correo, del sidecar o de los adjuntos no coincide.",
    "video_no_adjunto": "El sidecar declara un video que no llegó adjunto.",
    "message_id_no_coincide": "El Message-ID del correo no coincide con el registrado en developer_captures.",
    "staging_conflicto": "El staging ya contiene esa captura con contenido distinto.",
    "staging_cuota": "El staging local alcanzó el tamaño máximo configurado.",
}


def texto_error_correo(exc: CorreoInvalido) -> str:
    mensaje = MENSAJES_CORREO.get(exc.codigo, "Correo de captura inválido.")
    return f"{mensaje} ({exc.codigo})" if exc.codigo else mensaje


def _normalizar_email(valor: str) -> str:
    return (parseaddr(valor or "")[1] or "").strip().lower()


def remitentes_permitidos(env: dict[str, str] | None = None) -> set[str]:
    env = os.environ if env is None else env
    crudo = (env.get("VIE_CORREO_REMITENTES_PERMITIDOS") or "").strip()
    if not crudo:
        crudo = REMITENTE_CAPTURA_DEFECTO
    salida: set[str] = set()
    for parte in crudo.split(","):
        correo = _normalizar_email(parte)
        if not correo or "@" not in correo or any(c in correo for c in " \t\r\n"):
            raise ConfiguracionInvalida(
                "VIE_CORREO_REMITENTES_PERMITIDOS contiene una dirección inválida."
            )
        salida.add(correo)
    if not salida:
        raise ConfiguracionInvalida("VIE_CORREO_REMITENTES_PERMITIDOS está vacío.")
    return salida


def _leer_cabecera_unica(mensaje, nombre: str) -> str | None:
    valores = mensaje.get_all(nombre) or []
    if len(valores) != 1:
        return None
    return str(valores[0]).strip()


def _parsear_fecha_correo(mensaje) -> datetime | None:
    crudo = mensaje.get("Date")
    if not crudo:
        return None
    try:
        fecha = parsedate_to_datetime(str(crudo))
    except (TypeError, ValueError, OverflowError):
        return None
    if fecha is None:
        return None
    if fecha.tzinfo is None:
        return fecha.replace(tzinfo=timezone.utc).astimezone(timezone.utc).replace(tzinfo=None)
    return fecha.astimezone(timezone.utc).replace(tzinfo=None)


def _normalizar_message_id(valor: str | None) -> str:
    return (valor or "").strip()


def _resultado_autenticacion(
    mensaje,
    remitente: str,
    buzon_usuario: str | None,
    authserv_id: str | None,
    permitidos: set[str] | None = None,
) -> str:
    """Exige remitente permitido y una prueba positiva o el buzón propio.

    Los fallos explícitos de SPF/DKIM/DMARC se rechazan siempre. Si el mensaje
    se lee desde el buzón del propio remitente permitido (por ejemplo su
    carpeta de enviados), la procedencia del buzón basta; si viene de otro
    buzón, debe traer un resultado positivo y alineado con su dominio, emitido
    por el ``authserv-id`` confiable configurado. Se usa la primera cabecera
    ``Authentication-Results`` de ese servidor: una cabecera inyectada por el
    remitente debajo de la del receptor no puede aportar el veredicto.
    """
    cabeceras = [
        str(valor) for valor in (mensaje.get_all("Authentication-Results") or [])
    ]
    auth_texto = " ".join(cabeceras).lower()
    if PATRON_FALLO_AUTENTICACION.search(auth_texto):
        raise CorreoInvalido("autenticacion_rechazada")
    for valor in mensaje.get_all("Received-SPF") or []:
        estado = str(valor).strip().split(" ", 1)[0].strip().lower()
        if estado in ("fail", "softfail", "permerror", "temperror"):
            raise CorreoInvalido("autenticacion_rechazada")
    propio = _normalizar_email(str(mensaje.get("From", "")))
    if (
        buzon_usuario
        and propio
        and propio == _normalizar_email(buzon_usuario)
        and propio in permitidos
    ):
        return "buzon_propio"
    auth_confiable = ""
    servidor = ""
    if authserv_id:
        partes = authserv_id.strip().lower().split()
        servidor = partes[0] if partes else ""
    if servidor and cabeceras:
        primera = cabeceras[0]
        identificador = primera.split(";", 1)[0].strip().lower().split()
        if identificador and identificador[0] == servidor:
            auth_confiable = primera.lower()
    if not auth_confiable:
        raise CorreoInvalido("autenticacion_no_verificada")
    dominio = remitente.rsplit("@", 1)[-1]
    dominio_re = re.escape(dominio)
    alineacion = rf"header\.(?:from|d|i)=@?(?:[^;\s()]*\.)?{dominio_re}(?![a-z0-9.-])"
    if re.search(r"\bdmarc=pass\b", auth_confiable) and re.search(
        alineacion, auth_confiable
    ):
        return "dmarc_pass"
    if re.search(r"\bdkim=pass\b", auth_confiable) and re.search(
        rf"header\.[di]=@?(?:[^;\s()]*\.)?{dominio_re}(?![a-z0-9.-])", auth_confiable
    ):
        return "dkim_alineado"
    raise CorreoInvalido("autenticacion_no_verificada")


def _adjunto_valido(nombre: str, uuid: str) -> bool:
    if Path(nombre).name != nombre or "/" in nombre or "\\" in nombre or ".." in nombre:
        return False
    permitidos = {
        f"captura-{uuid}.json",
        f"captura-{uuid}.webm",
        f"captura-{uuid}.mp4",
        f"captura-{uuid}.mov",
    }
    return nombre in permitidos


def parsear_correo_captura(
    raw: bytes,
    *,
    remitentes: set[str] | None = None,
    buzon_usuario: str | None = None,
    authserv_id: str | None = None,
) -> dict:
    """Valida un mensaje RFC 822 y devuelve sidecar, video y metadatos de origen.

    No escribe en disco ni en la base. Lanza ``CorreoInvalido`` o
    ``CapturaInvalida`` (del validador compartido de sidecar/video).
    """
    from app import modo_developer

    permitidos = remitentes_permitidos() if remitentes is None else {
        _normalizar_email(c) for c in remitentes
    }
    if not raw or len(raw) > MAX_CORREO_BYTES:
        raise CorreoInvalido("mensaje_grande")
    try:
        mensaje = BytesParser(policy=policy.default).parsebytes(raw)
    except Exception as exc:
        raise CorreoInvalido("mensaje_grande" if isinstance(exc, MemoryError) else "adjunto_inesperado") from exc

    direcciones = [
        correo.lower()
        for _, correo in getaddresses([str(valor) for valor in (mensaje.get_all("From") or [])])
        if correo
    ]
    if len(direcciones) != 1 or direcciones[0] not in permitidos:
        raise CorreoInvalido("remitente_no_permitido")
    remitente = direcciones[0]
    if _normalizar_email(str(mensaje.get("From", ""))) != remitente:
        raise CorreoInvalido("remitente_no_permitido")
    autenticacion = _resultado_autenticacion(
        mensaje, remitente, buzon_usuario, authserv_id, permitidos
    )

    uuid_cabecera = _leer_cabecera_unica(mensaje, "X-Vie-Capture-UUID")
    if not uuid_cabecera:
        raise CorreoInvalido("cabecera_uuid_faltante")
    try:
        uuid = str(UUID(uuid_cabecera.strip()))
    except (ValueError, AttributeError) as exc:
        raise CorreoInvalido("cabecera_uuid_invalida") from exc
    if uuid_cabecera.strip().lower() != uuid:
        raise CorreoInvalido("cabecera_uuid_invalida")

    message_id = _normalizar_message_id(mensaje.get("Message-ID"))
    if not message_id or len(message_id) > 200 or not PATRON_MESSAGE_ID.fullmatch(message_id):
        raise CorreoInvalido("message_id_faltante")

    asunto = str(mensaje.get("Subject") or "").strip()
    if len(asunto) > MAX_ASUNTO or not asunto.startswith("[VIE Developer] Captura "):
        raise CorreoInvalido("asunto_invalido")

    partes_adjuntas: list[tuple[str, object]] = []
    nombres_vistos: set[str] = set()
    for parte in mensaje.walk():
        if parte.is_multipart():
            continue
        nombre = parte.get_filename()
        if not nombre:
            continue
        nombre = str(nombre).strip()
        if Path(nombre).name != nombre or not _adjunto_valido(nombre, uuid):
            raise CorreoInvalido("adjunto_inesperado")
        if nombre in nombres_vistos:
            raise CorreoInvalido("adjunto_duplicado")
        if len(partes_adjuntas) >= 2:
            raise CorreoInvalido("adjunto_inesperado")
        nombres_vistos.add(nombre)
        partes_adjuntas.append((nombre, parte))
    adjuntos: dict[str, bytes] = {}
    for nombre, parte in partes_adjuntas:
        datos = parte.get_payload(decode=True)
        if datos is None:
            raise CorreoInvalido("adjunto_inesperado")
        limite = (
            modo_developer.MAX_SIDECAR_BYTES
            if nombre.endswith(".json")
            else modo_developer.MAX_VIDEO_BYTES
        )
        if len(datos) > limite:
            raise CorreoInvalido("adjunto_demasiado_grande")
        adjuntos[nombre] = datos

    nombre_json = f"captura-{uuid}.json"
    if nombre_json not in adjuntos:
        raise CorreoInvalido("adjuntos_faltantes")
    sidecar_bytes = adjuntos[nombre_json]
    nombres_video = [
        nombre
        for nombre in adjuntos
        if nombre != nombre_json
    ]
    if len(nombres_video) > 1:
        raise CorreoInvalido("adjunto_inesperado")
    video_nombre = nombres_video[0] if nombres_video else None
    video_bytes = adjuntos[video_nombre] if video_nombre else None

    payload = modo_developer.validar_sidecar_manual(sidecar_bytes, video_bytes)
    if payload["uuid"] != uuid:
        raise CorreoInvalido("uuid_no_coincide")
    if payload["label_status"] != "pendiente_confirmacion" or payload["label_source"] != "humano":
        raise CorreoInvalido("etiqueta_no_pendiente")
    if payload["video_sha256"]:
        if video_bytes is None:
            raise CorreoInvalido("video_no_adjunto")
        if video_nombre != payload["video_archivo"]:
            raise CorreoInvalido("uuid_no_coincide")
    elif video_bytes is not None:
        raise CorreoInvalido("adjunto_inesperado")

    asunto_esperado = (
        f"[VIE Developer] Captura {payload['label']} {payload['uuid'][:8]}"
    )
    if asunto != asunto_esperado:
        raise CorreoInvalido("asunto_invalido")

    return {
        "uuid": uuid,
        "label": payload["label"],
        "message_id": message_id,
        "remitente": remitente,
        "asunto": asunto,
        "fecha_correo": _parsear_fecha_correo(mensaje),
        "sidecar_bytes": sidecar_bytes,
        "video_bytes": video_bytes,
        "json_nombre": nombre_json,
        "video_nombre": video_nombre,
        "payload": payload,
        "autenticacion": autenticacion,
    }


def _sha256_bytes(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _manifiesto_correo(correo: dict) -> dict:
    payload = correo["payload"]
    fecha = correo.get("fecha_correo")
    return {
        "schema_version": "1.0",
        "fuente": "correo",
        "message_id": correo["message_id"],
        "remitente": correo["remitente"],
        "asunto": correo["asunto"],
        "fecha_correo": fecha.isoformat() + "Z" if fecha else None,
        "uuid": correo["uuid"],
        "label": correo["label"],
        "video_sha256": payload["video_sha256"],
        "video_size": payload["video_size"],
        "video_mime": payload["video_mime"],
        "video_nombre": correo.get("video_nombre"),
        "sidecar_nombre": correo["json_nombre"],
        "sidecar_sha256": _sha256_bytes(correo["sidecar_bytes"]),
        "sidecar_size": len(correo["sidecar_bytes"]),
        "app_version": payload["app_version"],
        "backend": payload["backend"],
        "autenticacion": correo["autenticacion"],
    }


def staging_dir(staging_raiz: Path, uuid: str, message_id: str) -> Path:
    huella = hashlib.sha256(message_id.encode("utf-8")).hexdigest()[:16]
    return Path(staging_raiz).resolve() / uuid / huella


def _archivo_igual(ruta: Path, datos: bytes) -> bool:
    if not ruta.is_file():
        return False
    try:
        if ruta.stat().st_size != len(datos):
            return False
        digest = hashlib.sha256()
        with ruta.open("rb") as archivo:
            for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
                digest.update(bloque)
        return digest.digest() == hashlib.sha256(datos).digest()
    except OSError:
        return False


def _tamano_staging(raiz: Path) -> int:
    if not raiz.exists():
        return 0
    total = 0
    for ruta in raiz.rglob("*"):
        try:
            if ruta.is_file() and not ruta.is_symlink():
                total += ruta.stat().st_size
        except OSError:
            continue
    return total


def guardar_en_staging(
    staging_raiz: Path,
    correo: dict,
    *,
    max_bytes: int | None = None,
) -> tuple[Path, bool]:
    """Guarda la captura validada de forma atómica e idempotente.

    Devuelve ``(carpeta, ya_existia)``. Si la carpeta existe, exige que el
    manifiesto y los bytes coincidan; nunca sobrescribe un staging previo.
    """
    carpeta, ya_existia = validar_staging(
        staging_raiz, correo, max_bytes=max_bytes
    )
    if ya_existia:
        return carpeta, True
    _escribir_staging(correo, carpeta)
    return carpeta, False


def validar_staging(
    staging_raiz: Path,
    correo: dict,
    *,
    max_bytes: int | None = None,
) -> tuple[Path, bool]:
    """Valida el staging sin escribir: existencia idéntica o cupo disponible."""
    carpeta = staging_dir(staging_raiz, correo["uuid"], correo["message_id"])
    manifiesto = _manifiesto_correo(correo)
    if carpeta.exists():
        try:
            previo = json.loads((carpeta / "manifiesto.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise CorreoInvalido("staging_conflicto") from exc
        if previo != manifiesto:
            raise CorreoInvalido("staging_conflicto")
        esperados = {correo["json_nombre"]: correo["sidecar_bytes"]}
        if correo["video_nombre"]:
            esperados[correo["video_nombre"]] = correo["video_bytes"]
        for nombre, datos in esperados.items():
            if not _archivo_igual(carpeta / nombre, datos):
                raise CorreoInvalido("staging_conflicto")
        return carpeta, True
    limite = STAGING_MAX_BYTES_DEFECTO if max_bytes is None else max_bytes
    nuevos_bytes = (
        len(correo["sidecar_bytes"])
        + len(correo.get("video_bytes") or b"")
        + 2048
    )
    if _tamano_staging(Path(staging_raiz)) + nuevos_bytes > limite:
        raise CorreoInvalido("staging_cuota")
    return carpeta, False


def _escribir_staging(correo: dict, carpeta: Path) -> None:
    manifiesto = _manifiesto_correo(correo)
    padre = carpeta.parent
    padre.mkdir(parents=True, exist_ok=True)
    temporal = Path(tempfile.mkdtemp(prefix=f".{carpeta.name}.tmp-", dir=padre))
    try:
        (temporal / correo["json_nombre"]).write_bytes(correo["sidecar_bytes"])
        if correo["video_nombre"]:
            (temporal / correo["video_nombre"]).write_bytes(correo["video_bytes"])
        (temporal / "manifiesto.json").write_text(
            json.dumps(manifiesto, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        if carpeta.exists():
            raise CorreoInvalido("staging_conflicto")
        try:
            temporal.rename(carpeta)
        except FileExistsError as exc:
            raise CorreoInvalido("staging_conflicto") from exc
        except OSError as exc:
            if carpeta.exists():
                raise CorreoInvalido("staging_conflicto") from exc
            raise
    except Exception:
        for ruta in sorted(temporal.glob("*"), reverse=True):
            try:
                ruta.unlink()
            except OSError:
                pass
        try:
            temporal.rmdir()
        except OSError:
            pass
        raise


def descartar_staging(carpeta: Path, nombres: list[str]) -> None:
    """Elimina un staging recién creado si falló la escritura en la base."""
    ruta_carpeta = Path(carpeta)
    for nombre in nombres:
        if not nombre or Path(nombre).name != nombre:
            continue
        ruta = ruta_carpeta / nombre
        try:
            if ruta.is_file() and not ruta.is_symlink():
                ruta.unlink()
        except OSError:
            continue
    with contextlib.suppress(OSError):
        ruta_carpeta.rmdir()


def _host_imap_desde_smtp(host_smtp: str) -> str:
    host = (host_smtp or "").strip().lower()
    if host in ("smtp.gmail.com", "smtp.googlemail.com"):
        return "imap.gmail.com"
    if host.startswith("smtp."):
        return "imap." + host[5:]
    return ""


def _smtp_guardado_app() -> dict | None:
    """Lee las credenciales SMTP de la app solo como respaldo de la configuración IMAP."""
    try:
        from app import integraciones
        from app.database import SessionLocal

        with SessionLocal() as db:
            reg = integraciones.obtener(db, crear=False)
            return integraciones.smtp_guardado(reg) or integraciones.smtp_desde_entorno()
    except Exception as exc:  # noqa: BLE001 - el respaldo SMTP es opcional si no hay base
        log.warning("correo_smtp_respaldo_no_disponible tipo=%s", type(exc).__name__)
        return None


def _carpetas_imap(crudo: str) -> list[str]:
    carpetas = []
    for parte in (crudo or "").split(","):
        nombre = parte.strip().strip('"')
        if not nombre:
            continue
        if len(nombre) > 200 or any(ord(c) < 32 or ord(c) == 127 for c in nombre):
            raise ConfiguracionInvalida("VIE_CORREO_IMAP_CARPETAS contiene un nombre inválido.")
        if nombre not in carpetas:
            carpetas.append(nombre)
    if not carpetas:
        raise ConfiguracionInvalida("VIE_CORREO_IMAP_CARPETAS está vacío.")
    return carpetas


def configuracion_imap(env: dict[str, str] | None = None) -> dict:
    """Resuelve host, puerto, usuario, contraseña y carpetas de lectura.

    Las variables ``VIE_CORREO_IMAP_*`` tienen prioridad. Si faltan usuario,
    contraseña o host, usa las credenciales SMTP guardadas por la app en la
    base configurada (misma cuenta Gmail; el app password sirve para IMAP).
    """
    env = os.environ if env is None else env
    usuario = (env.get("VIE_CORREO_IMAP_USUARIO") or "").strip()
    password = env.get("VIE_CORREO_IMAP_PASSWORD") or ""
    host = (env.get("VIE_CORREO_IMAP_HOST") or "").strip()
    if not usuario or not password or not host:
        cfg = _smtp_guardado_app()
        if cfg:
            usuario = usuario or str(cfg.get("usuario") or "").strip()
            password = password or str(cfg.get("password") or "")
            host = host or _host_imap_desde_smtp(str(cfg.get("host") or ""))
    if not usuario or not password or not host:
        raise ConfiguracionInvalida(
            "Configura VIE_CORREO_IMAP_HOST, VIE_CORREO_IMAP_USUARIO y "
            "VIE_CORREO_IMAP_PASSWORD, o guarda el SMTP de la app con usuario y contraseña."
        )
    try:
        puerto = int((env.get("VIE_CORREO_IMAP_PUERTO") or "993").strip())
    except ValueError as exc:
        raise ConfiguracionInvalida("VIE_CORREO_IMAP_PUERTO no es un entero válido.") from exc
    if not 1 <= puerto <= 65535:
        raise ConfiguracionInvalida("VIE_CORREO_IMAP_PUERTO está fuera de rango.")
    carpetas = _carpetas_imap(env.get("VIE_CORREO_IMAP_CARPETAS") or "INBOX")
    staging = Path(
        (env.get("VIE_CORREO_STAGING_DIR") or "").strip() or STAGING_DEFECTO
    ).expanduser()
    try:
        staging_max = int(
            (env.get("VIE_CORREO_STAGING_MAX_BYTES") or str(STAGING_MAX_BYTES_DEFECTO)).strip()
        )
    except ValueError as exc:
        raise ConfiguracionInvalida(
            "VIE_CORREO_STAGING_MAX_BYTES no es un entero válido."
        ) from exc
    if staging_max <= 0:
        raise ConfiguracionInvalida("VIE_CORREO_STAGING_MAX_BYTES debe ser positivo.")
    authserv_id = (env.get("VIE_CORREO_AUTHSERV_ID") or "").strip()
    if not authserv_id and host.lower() in ("imap.gmail.com", "imap.googlemail.com"):
        authserv_id = "mx.google.com"
    return {
        "host": host,
        "puerto": puerto,
        "usuario": usuario,
        "password": password,
        "carpetas": carpetas,
        "remitentes": remitentes_permitidos(env),
        "staging": staging,
        "staging_max_bytes": staging_max,
        "authserv_id": authserv_id,
    }


def _citar_mailbox(nombre: str) -> str:
    return '"' + nombre.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _tamano_fetch(meta: list) -> int | None:
    for elemento in meta:
        if isinstance(elemento, bytes):
            match = re.search(rb"RFC822\.SIZE\s+(\d+)", elemento)
            if match:
                return int(match.group(1))
        elif isinstance(elemento, tuple):
            texto = elemento[0].decode("ascii", "replace") if isinstance(elemento[0], bytes) else str(elemento[0])
            match = re.search(r"RFC822\.SIZE\s+(\d+)", texto)
            if match:
                return int(match.group(1))
    return None


def leer_correos_imap(config: dict, *, limite: int = 20) -> list[dict]:
    """Devuelve mensajes candidatos del buzón sin marcarlos como leídos.

    Busca por asunto ``[VIE Developer]`` en cada carpeta configurada. Cada
    mensaje se devuelve como ``{carpeta, uid, raw}``; la validación estricta
    ocurre después en ``parsear_correo_captura``.
    """
    if limite <= 0:
        raise ConfiguracionInvalida("--limite debe ser mayor que cero.")
    salida: list[dict] = []
    restante = limite
    contexto = ssl.create_default_context()
    cliente = imaplib.IMAP4_SSL(
        config["host"],
        config["puerto"],
        ssl_context=contexto,
        timeout=20,
    )
    try:
        cliente.login(config["usuario"], config["password"])
        for carpeta in config["carpetas"]:
            if restante <= 0:
                break
            try:
                typ, _ = cliente.select(_citar_mailbox(carpeta), readonly=True)
            except imaplib.IMAP4.error:
                continue
            if typ != "OK":
                continue
            # El asunto lleva espacio y corchetes; la cadena IMAP va entre comillas.
            typ, datos = cliente.uid("SEARCH", None, "SUBJECT", '"[VIE Developer]"')
            if typ != "OK":
                continue
            uids = sorted(
                (datos[0] if datos else b"").split(),
                key=lambda valor: int(valor),
            )
            if not uids:
                continue
            for uid in reversed(uids[-restante:]):
                typ, meta = cliente.uid("FETCH", uid, "(RFC822.SIZE)")
                tamano = _tamano_fetch(list(meta or []))
                if tamano is not None and tamano > MAX_CORREO_BYTES:
                    salida.append({
                        "carpeta": carpeta,
                        "uid": uid.decode("ascii", "replace"),
                        "raw": None,
                        "error": "mensaje_grande",
                    })
                    restante -= 1
                    if restante <= 0:
                        break
                    continue
                typ, partes = cliente.uid(
                    "FETCH",
                    uid,
                    f"(BODY.PEEK[]<0.{MAX_CORREO_BYTES + 1}>)",
                )
                if typ != "OK":
                    continue
                raw = None
                for parte in partes or []:
                    if isinstance(parte, tuple) and len(parte) >= 2 and isinstance(parte[1], (bytes, bytearray)):
                        raw = bytes(parte[1])
                        break
                if raw is None:
                    continue
                if len(raw) > MAX_CORREO_BYTES:
                    salida.append({
                        "carpeta": carpeta,
                        "uid": uid.decode("ascii", "replace"),
                        "raw": None,
                        "error": "mensaje_grande",
                    })
                    restante -= 1
                    if restante <= 0:
                        break
                    continue
                salida.append({
                    "carpeta": carpeta,
                    "uid": uid.decode("ascii", "replace"),
                    "raw": raw,
                })
                restante -= 1
                if restante <= 0:
                    break
        return salida
    finally:
        with contextlib.suppress(Exception):
            cliente.logout()


def capturas_en_carpeta(carpeta: Path) -> list[Path]:
    ruta = Path(carpeta)
    if not ruta.is_dir():
        raise ConfiguracionInvalida(f"No existe la carpeta de capturas: {ruta}")
    encontrados = []
    for ruta_json in sorted(ruta.iterdir()):
        if ruta_json.is_file() and PATRON_CAPTURA_JSON.fullmatch(ruta_json.name):
            encontrados.append(ruta_json)
    return encontrados
