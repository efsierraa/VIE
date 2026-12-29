"""Publicación de reportes de soporte como issues de GitHub.

Sin dependencias nuevas: `urllib.request` de la biblioteca estándar. El reporte
ya está guardado antes de llamar aquí, así que un fallo de GitHub nunca pierde
datos ni cambia la respuesta al usuario.

Regla de robustez: un release o un asset que falle no impide crear el issue; se
crea igual, con una nota en el cuerpo. Solo un issue que no se pudo crear deja
el reporte en `error` para que administración lo reintente.
"""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import Conjunto, Feedback

TIMEOUT = 20
TAG_ADJUNTOS = "feedback-media"
REPO_POR_DEFECTO = "mapacho314/VIE"
API_POR_DEFECTO = "https://api.github.com"
UPLOADS_POR_DEFECTO = "https://uploads.github.com"
MAX_ERROR = 2000


class GithubNoConfigurado(Exception):
    """Falta el token: el reporte queda pendiente y se puede reintentar."""

    def __init__(self, mensaje: str):
        super().__init__(mensaje)
        self.mensaje = mensaje


class GithubError(Exception):
    """GitHub rechazó una petición o no fue posible hablar con él."""

    def __init__(self, mensaje: str, status: int | None = None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.status = status


def directorio_adjuntos() -> Path:
    """Carpeta de los adjuntos, resuelta en cada llamada.

    Es la misma ruta que usa la API para guardar y descargar: el módulo de
    soporte y la publicación leen `VIE_FEEDBACK_DIR` del entorno actual, para
    que un test o un cambio de configuración no quede atado a un import."""
    return Path(os.environ.get("VIE_FEEDBACK_DIR") or "data/feedback").expanduser().resolve()


def truncar_error(mensaje: str) -> str:
    """El detalle guardado no supera `MAX_ERROR`; el token nunca entra aquí."""
    return (mensaje or "").strip()[:MAX_ERROR]


def _entorno(nombre: str, defecto: str = "") -> str:
    return (os.environ.get(nombre) or "").strip() or defecto


def _configuracion() -> tuple[str, str, str, str]:
    token = _entorno("VIE_GITHUB_TOKEN")
    if not token:
        raise GithubNoConfigurado(
            "Falta VIE_GITHUB_TOKEN: define un token con permisos issues:write y "
            "contents:write para publicar el reporte (ver docs/soporte.md)."
        )
    api = _entorno("VIE_GITHUB_API_URL", API_POR_DEFECTO).rstrip("/")
    uploads = _entorno("VIE_GITHUB_UPLOADS_URL", UPLOADS_POR_DEFECTO).rstrip("/")
    repo = _entorno("VIE_GITHUB_REPO", REPO_POR_DEFECTO).strip("/")
    return token, api, uploads, repo


def _cabeceras(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "VIE-soporte",
    }


def _ruta(url: str) -> str:
    """Solo la ruta en los mensajes: la URL base la configura el operador."""
    return urllib.parse.urlsplit(url).path


def _peticion(
    metodo: str,
    url: str,
    token: str,
    cuerpo: bytes | None = None,
    content_type: str | None = None,
    permitir_404: bool = False,
) -> tuple[int, bytes]:
    """Una petición a GitHub; cualquier fallo se traduce a `GithubError`.

    `permitir_404` devuelve (404, b"") en vez de levantar, para reutilizar el
    release: su ausencia es parte del flujo normal."""
    cabeceras = _cabeceras(token)
    if cuerpo is not None and content_type:
        cabeceras["Content-Type"] = content_type
    solicitud = urllib.request.Request(url, data=cuerpo, headers=cabeceras, method=metodo)
    try:
        with urllib.request.urlopen(solicitud, timeout=TIMEOUT) as respuesta:
            return respuesta.status, respuesta.read()
    except urllib.error.HTTPError as error:
        detalle = error.read().decode("utf-8", errors="replace")[:500]
        if permitir_404 and error.code == 404:
            return 404, b""
        raise GithubError(
            f"GitHub {metodo} {_ruta(url)} respondió {error.code}: {detalle}",
            status=error.code,
        ) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        motivo = getattr(error, "reason", error)
        raise GithubError(
            f"No se pudo conectar con GitHub ({_ruta(url)}): {motivo}"
        ) from error


def _json(respuesta: bytes, contexto: str) -> dict:
    try:
        datos = json.loads(respuesta or b"{}")
    except ValueError as error:
        raise GithubError(f"Respuesta inválida de GitHub al {contexto}") from error
    if not isinstance(datos, dict):
        raise GithubError(f"Respuesta inesperada de GitHub al {contexto}")
    return datos


def _release(token: str, api: str, repo: str) -> int:
    """Id del release `feedback-media`; lo crea si todavía no existe."""
    status, cuerpo = _peticion(
        "GET",
        f"{api}/repos/{repo}/releases/tags/{TAG_ADJUNTOS}",
        token,
        permitir_404=True,
    )
    if status == 404:
        try:
            _, cuerpo = _peticion(
                "POST",
                f"{api}/repos/{repo}/releases",
                token,
                json.dumps(
                    {
                        "tag_name": TAG_ADJUNTOS,
                        "name": "Adjuntos de soporte",
                        "body": "Capturas y videos de reportes.",
                        "prerelease": True,
                    }
                ).encode(),
                "application/json",
            )
            release = _json(cuerpo, "crear el release de adjuntos")
        except GithubError as error:
            if error.status != 422:
                raise
            # Otra petición creó el release entre el GET y el POST.
            status, cuerpo = _peticion(
                "GET",
                f"{api}/repos/{repo}/releases/tags/{TAG_ADJUNTOS}",
                token,
                permitir_404=True,
            )
            if status == 404:
                raise
            release = _json(cuerpo, "consultar el release de adjuntos")
    else:
        release = _json(cuerpo, "consultar el release de adjuntos")
    identificador = release.get("id")
    if not isinstance(identificador, int):
        raise GithubError("GitHub no devolvió el id del release de adjuntos")
    return identificador


def _nombre_asset(adjunto) -> str:
    """Nombre ASCII para el asset: GitHub rechaza nombres problemáticos.

    Conserva puntos, guiones y guiones bajos; cualquier otro carácter (espacios,
    acentos, emojis) se vuelve `_`. El prefijo del uuid evita colisiones entre
    dos archivos con el mismo nombre original."""
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", adjunto.filename[-200:]).strip("._-")
    return f"{adjunto.uuid[:8]}-{base or 'adjunto'}"


def _subir_asset(
    token: str, uploads: str, repo: str, release_id: int, adjunto
) -> str:
    """Sube un adjunto y devuelve su URL pública."""
    base = directorio_adjuntos()
    ruta = (base / adjunto.storage_key).resolve()
    if ruta.parent != base:
        raise GithubError(f"Ruta de adjunto inválida para «{adjunto.filename}»")
    try:
        contenido = ruta.read_bytes()
    except OSError as error:
        raise GithubError(
            f"No se pudo leer el adjunto guardado «{adjunto.filename}»"
        ) from error
    nombre = _nombre_asset(adjunto)
    url = (
        f"{uploads}/repos/{repo}/releases/{release_id}/assets"
        f"?name={urllib.parse.quote(nombre, safe='')}"
    )
    _, cuerpo = _peticion("POST", url, token, contenido, adjunto.mime)
    datos = _json(cuerpo, "subir un adjunto")
    public_url = datos.get("browser_download_url")
    if not public_url:
        raise GithubError("GitHub subió el adjunto pero no devolvió su URL pública")
    return str(public_url)


def _escapar_markdown(texto: str) -> str:
    return (texto or "").replace("[", "\\[").replace("]", "\\]")


def _neutralizar(texto: str) -> str:
    """Reemplaza `@` por `@` + espacio de ancho cero: evita menciones en GitHub."""
    return (texto or "").replace("@", "@\u200b")


def _cuerpo(db: Session, feedback: Feedback, notas: list[str]) -> str:
    conjunto = db.get(Conjunto, feedback.conjunto_id) if feedback.conjunto_id else None
    lineas = [
        f"**Tipo:** {feedback.kind}",
        f"**Conjunto:** {conjunto.name if conjunto else '—'}",
        f"**Rol / usuario:** {feedback.role} / {feedback.username}",
        f"**Pantalla:** {feedback.page_url or '—'}",
        f"**Versión:** {feedback.app_version or '—'}",
        f"**Navegador:** {feedback.user_agent or '—'}",
        f"**Fecha (UTC):** {feedback.created_at.isoformat() if feedback.created_at else '—'}",
        "",
        "---",
        "",
        feedback.description,
    ]
    if notas:
        lineas.extend(["", "### Notas de los adjuntos", ""])
        lineas.extend(f"- {nota}" for nota in notas)
    if feedback.attachments:
        lineas.extend(["", "### Adjuntos", ""])
        for adjunto in feedback.attachments:
            nombre = _neutralizar(_escapar_markdown(adjunto.filename))
            if not adjunto.public_url:
                lineas.append(f"- {nombre}: no se pudo publicar")
            elif adjunto.mime.startswith("image/"):
                lineas.append(f"![{nombre}]({adjunto.public_url})")
            else:
                lineas.append(f"[{nombre}]({adjunto.public_url})")
    return _neutralizar("\n".join(lineas))


def crear_issue(db: Session, feedback: Feedback) -> tuple[int, str]:
    """Crea el issue del reporte y devuelve `(número, URL)`.

    Los adjuntos ya publicados se reutilizan (`public_url`), así un reintento no
    duplica assets. Si el release o un asset fallan, el issue se crea igual y la
    nota queda en el cuerpo. Un fallo al crear el issue levanta `GithubError`;
    la API decide el estado y guarda el mensaje.

    Se espera una sesión con `expire_on_commit = False`: el bucle de assets
    hace commit por archivo y no debe recargar el reporte después de cada uno."""
    token, api, uploads, repo = _configuracion()
    notas: list[str] = []
    pendientes = [adjunto for adjunto in feedback.attachments if not adjunto.public_url]

    release_id = None
    if pendientes:
        try:
            release_id = _release(token, api, repo)
        except GithubError as error:
            notas.append(f"No se pudieron subir los adjuntos: {error}")

    if release_id is not None:
        for adjunto in pendientes:
            nombre = adjunto.filename
            try:
                adjunto.public_url = _subir_asset(token, uploads, repo, release_id, adjunto)
            except GithubError as error:
                notas.append(f"No se pudo subir «{nombre}»: {error}")
                continue
            try:
                db.commit()  # el asset ya es público: un reintento no lo repite
            except Exception:
                # El issue se crea igual. Se revierte el valor en memoria para
                # que el cuerpo refleje lo que quedó en la base; la nota avisa
                # de que el archivo sí llegó al release.
                db.rollback()
                adjunto.public_url = None
                notas.append(
                    f"El adjunto «{nombre}» se subió, pero no se pudo guardar su URL"
                )

    cuerpo = _cuerpo(db, feedback, notas)
    titulo = _neutralizar(f"[Soporte] {feedback.title}")
    _, respuesta = _peticion(
        "POST",
        f"{api}/repos/{repo}/issues",
        token,
        json.dumps({"title": titulo, "body": cuerpo}).encode(),
        "application/json",
    )
    datos = _json(respuesta, "crear el issue")
    numero = datos.get("number")
    url = datos.get("html_url")
    if not isinstance(numero, int) or not url:
        raise GithubError("GitHub creó el issue pero no devolvió número y URL")

    feedback.status = "enviado"
    feedback.issue_number = numero
    feedback.issue_url = str(url)
    feedback.error = None
    return numero, str(url)
