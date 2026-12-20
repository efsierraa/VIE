#!/usr/bin/env python3
"""Publica las páginas de docs/wiki en el repositorio Git de la wiki de GitHub.

Uso normal (lo mismo que hace el workflow al integrar en main):

    python scripts/sync_wiki.py --source docs/wiki --remote <url>

El remoto también se puede pasar en la variable de entorno VIE_WIKI_REMOTE y la
rama en VIE_WIKI_BRANCH (por defecto master). Para HTTPS con token, pasa el
token por VIE_WIKI_TOKEN y deja la URL sin credenciales. El script espeja la
carpeta: copia todos los archivos de primer nivel, actualiza los existentes y
elimina de la wiki las páginas que ya no estén en el origen. No admite
subdirectorios en el origen. No imprime tokens ni URLs con credenciales.

Código de salida: 0 si la wiki queda sincronizada (con o sin cambios) y 1 si hay error.
Si está definida VIE_WIKI_SHA, el mensaje de commit por defecto la incluye.
Con --dry-run o VIE_WIKI_DRY_RUN=1/true/yes muestra los cambios detectados en una
copia temporal del clon, sin hacer commit ni push.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit

URL_CREDENTIALS_RE = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*://)[^\s/]*@")
QUERY_TOKEN_RE = re.compile(r"([?&](?:token|access_token|private_token)=)[^&\s'\"]+", re.IGNORECASE)
RAMA_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
USUARIO_RE = re.compile(r"^[A-Za-z0-9._-]+$")
MAX_INTENTOS_PUSH = 3
MARCAS_RECHAZO_PUSH = ("non-fast-forward", "fetch first")
ASKPASS_TOKEN_VAR = "VIE_WIKI_ASKPASS_TOKEN"


def _sanitize(text: str, secreto: str | None = None) -> str:
    texto = URL_CREDENTIALS_RE.sub(r"\1***@", text)
    texto = QUERY_TOKEN_RE.sub(r"\1***", texto)
    if secreto is None:
        secreto = os.environ.get("VIE_WIKI_TOKEN") or os.environ.get(ASKPASS_TOKEN_VAR)
    if secreto:
        texto = texto.replace(secreto, "***")
    return texto


def _run(cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    env_efectivo = env if env is not None else _entorno_base()
    secreto = env_efectivo.get(ASKPASS_TOKEN_VAR) or env_efectivo.get("VIE_WIKI_TOKEN")
    try:
        result = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            env=env_efectivo,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(
            f"No se pudo ejecutar '{_sanitize(' '.join(cmd), secreto)}': {_sanitize(str(exc), secreto)}"
        ) from None
    if result.returncode != 0:
        detalle = ((result.stderr or "") + "\n" + (result.stdout or "")).strip()
        raise RuntimeError(f"Falló '{_sanitize(' '.join(cmd), secreto)}': {_sanitize(detalle, secreto)}")
    return result.stdout.strip()


def _sin_credenciales(remote: str) -> tuple[str, str | None, str | None]:
    if "://" not in remote:
        raise RuntimeError(
            "El remoto debe ser una URL con esquema https:// o file://; "
            "no se admiten rutas locales ni direcciones SCP/SSH."
        )
    try:
        partes = urlsplit(remote)
        usuario = unquote(partes.username) if partes.username is not None else None
        clave = unquote(partes.password) if partes.password else None
    except ValueError:
        raise RuntimeError("URL de remoto inválida; revisa el formato.") from None
    if usuario and not USUARIO_RE.fullmatch(usuario):
        raise RuntimeError(
            "El usuario del remoto solo puede contener letras, números, punto, guion y guion bajo."
        )
    if partes.scheme == "http":
        raise RuntimeError("El remoto usa http://; usa https:// para no enviar credenciales en texto plano.")
    if partes.scheme not in {"https", "file"}:
        raise RuntimeError(
            f"Esquema de remoto no soportado: {partes.scheme!r}. Usa https:// o file://."
        )
    if partes.scheme == "https":
        if usuario is not None and clave is None:
            raise RuntimeError(
                "La URL del remoto trae usuario sin clave; usa VIE_WIKI_TOKEN o la forma "
                "https://x-access-token:<token>@host."
            )
        if clave is not None and not usuario:
            raise RuntimeError(
                "La URL del remoto trae clave sin usuario; usa VIE_WIKI_TOKEN o la forma "
                "https://x-access-token:<token>@host."
            )
    consulta = partes.query
    token_query = None
    if consulta:
        filtrados = []
        for par in consulta.split("&"):
            nombre, separador, valor = par.partition("=")
            if separador and nombre.lower() in {"token", "access_token", "private_token"}:
                valor_decodificado = unquote(valor)
                if not valor_decodificado:
                    raise RuntimeError(
                        "El parámetro de token en la URL está vacío; quita el parámetro o usa VIE_WIKI_TOKEN."
                    )
                token_query = valor_decodificado
            else:
                filtrados.append(par)
        if token_query is not None:
            consulta = "&".join(filtrados)
    if token_query:
        if clave and clave != token_query:
            raise RuntimeError(
                "El remoto combina una clave en la URL con un parámetro token distinto; "
                "usa una sola fuente (usuario:token@ sin ?token=, o VIE_WIKI_TOKEN)."
            )
        clave = token_query
    if partes.scheme == "file" and (usuario is not None or clave is not None):
        raise RuntimeError("El esquema file:// no admite credenciales ni token en la URL.")
    netloc = partes.netloc.rsplit("@", 1)[-1]
    limpio = urlunsplit((partes.scheme, netloc, partes.path, consulta, ""))
    return limpio, usuario, clave


def _entorno_base() -> dict[str, str]:
    entorno = dict(os.environ)
    entorno["GIT_TERMINAL_PROMPT"] = "0"
    entorno["LC_ALL"] = "C"
    entorno["LC_MESSAGES"] = "C"
    entorno.pop("GIT_ASKPASS", None)
    entorno.pop("GIT_CONFIG_PARAMETERS", None)
    entorno.pop("VIE_WIKI_TOKEN", None)
    entorno.pop(ASKPASS_TOKEN_VAR, None)
    return entorno


def _entorno_git(tmp: Path, usuario: str, token: str | None) -> dict[str, str]:
    entorno = _entorno_base()
    fd, ruta = tempfile.mkstemp(prefix="askpass-", suffix=".sh", dir=tmp)
    askpass = Path(ruta)
    try:
        try:
            askpass.chmod(0o700)
        except OSError:
            if os.name != "nt":
                raise
        archivo = os.fdopen(fd, "w", encoding="utf-8")
    except OSError:
        try:
            os.close(fd)
        except OSError:
            pass
        askpass.unlink(missing_ok=True)
        raise
    try:
        with archivo:
            if token:
                archivo.write(
                    "#!/bin/sh\n"
                    'case "$1" in\n'
                    "  Username*) printf '%s\\n' \"$VIE_WIKI_USER\" ;;\n"
                    f"  *assword*) printf '%s\\n' \"${ASKPASS_TOKEN_VAR}\" ;;\n"
                    "  *) exit 1 ;;\n"
                    "esac\n"
                )
            else:
                archivo.write("#!/bin/sh\nexit 1\n")
    except OSError:
        askpass.unlink(missing_ok=True)
        raise
    indices = [
        int(clave.rsplit("_", 1)[-1])
        for clave in entorno
        if clave.startswith("GIT_CONFIG_KEY_") and clave.rsplit("_", 1)[-1].isdigit()
    ]
    try:
        count = int(entorno.get("GIT_CONFIG_COUNT", "0"))
    except ValueError:
        count = 0
    count = max([count, *(indice + 1 for indice in indices)])
    entorno["GIT_CONFIG_COUNT"] = str(count + 1)
    entorno[f"GIT_CONFIG_KEY_{count}"] = "credential.helper"
    entorno[f"GIT_CONFIG_VALUE_{count}"] = ""
    entorno.update(
        {
            "GIT_ASKPASS": str(askpass),
            "VIE_WIKI_USER": usuario,
        }
    )
    if token:
        entorno[ASKPASS_TOKEN_VAR] = token
    return entorno


def _validar_rama(branch: str) -> None:
    """Rechaza globs (`*`, `?`, `[`) de forma deliberada porque `ls-remote` los expande."""
    if any(caracter in branch for caracter in "*?["):
        raise RuntimeError(
            f"Nombre de rama inválido: {branch!r} contiene caracteres glob no permitidos (*, ?, [)."
        )
    if (
        not branch
        or not RAMA_RE.fullmatch(branch)
        or ".." in branch
        or "//" in branch
        or branch.endswith("/")
    ):
        raise RuntimeError(f"Nombre de rama inválido: {branch!r}. Usa un nombre como master o main.")
    try:
        _run(["git", "check-ref-format", f"refs/heads/{branch}"])
    except RuntimeError as exc:
        raise RuntimeError(
            f"Nombre de rama inválido: {branch!r}. Detalle: {_sanitize(str(exc))}"
        ) from None


def _verificar_rama_remota(remote: str, branch: str, env: dict[str, str] | None = None) -> None:
    secreto = (env or {}).get(ASKPASS_TOKEN_VAR) or (env or {}).get("VIE_WIKI_TOKEN")
    try:
        refs = _run(["git", "ls-remote", "--heads", remote, f"refs/heads/{branch}"], env=env)
    except RuntimeError as exc:
        raise RuntimeError(
            f"No se pudo acceder al remoto de la wiki para consultar la rama '{branch}'. "
            f"Revisa la URL, los permisos del token, que la Wiki del repositorio exista y esté habilitada, "
            f"y la conexión. Detalle: {_sanitize(str(exc), secreto)}"
        ) from None
    if not refs:
        raise RuntimeError(
            f"El remoto de la wiki respondió, pero la rama '{branch}' no existe. "
            "Usa --branch o VIE_WIKI_BRANCH con la rama de la wiki (habitualmente master o main)."
        )


def _es_rechazo_push(mensaje: str) -> bool:
    # Git corre con LC_ALL=C; las dos marcas pueden venir en líneas distintas
    # (por ejemplo, una línea con "non-fast-forward" y otra con "failed to push").
    texto = mensaje.lower().replace("_", "-")
    return any(marca in texto for marca in MARCAS_RECHAZO_PUSH)


def _limpiar_control(nombre: str) -> str:
    return "".join(
        caracter
        if not (
            ord(caracter) < 32
            or 127 <= ord(caracter) <= 159
            or ord(caracter) in {0x2028, 0x2029}
        )
        else (f"\\u{ord(caracter):04x}" if ord(caracter) >= 0x100 else f"\\x{ord(caracter):02x}")
        for caracter in nombre
    )


def _resumir_nombres(nombres: list[str], limite: int = 10) -> str:
    limpios = sorted(set(_limpiar_control(nombre) for nombre in nombres))
    if len(limpios) > limite:
        return ", ".join(limpios[:limite]) + f" y {len(limpios) - limite} más"
    return ", ".join(limpios)


def _formatear_eliminados(eliminados: list[str]) -> str:
    return ", ".join(sorted(set(_limpiar_control(nombre) for nombre in eliminados))) or "ninguna"


def _aplicar_espejo(clone: Path, files: list[Path]) -> list[str]:
    nombres_por_cf: dict[str, str] = {}
    for archivo in files:
        clave = archivo.name.casefold()
        if clave in nombres_por_cf:
            raise RuntimeError(
                "docs/wiki contiene nombres que solo difieren en mayúsculas/minúsculas: "
                f"{nombres_por_cf[clave]} y {archivo.name}"
            )
        nombres_por_cf[clave] = archivo.name

    entradas_wiki: dict[str, str] = {}
    colisiones: list[str] = []
    for entry in clone.iterdir():
        if entry.name == ".git":
            continue
        clave = entry.name.casefold()
        if clave in entradas_wiki:
            raise RuntimeError(
                "La wiki contiene entradas que solo difieren en mayúsculas/minúsculas: "
                f"{entradas_wiki[clave]} y {entry.name}"
            )
        entradas_wiki[clave] = entry.name
        if entry.is_symlink() and clave in nombres_por_cf:
            raise RuntimeError(
                f"La wiki contiene un enlace simbólico con el mismo nombre que un archivo de docs/wiki: {entry.name}."
            )
        if clave not in nombres_por_cf:
            continue
        if entry.is_dir():
            colisiones.append(entry.name)
            continue
        if entry.name != nombres_por_cf[clave]:
            raise RuntimeError(
                f"La wiki contiene '{entry.name}', que colisiona por mayúsculas/minúsculas con "
                f"'{nombres_por_cf[clave]}' de docs/wiki."
            )
    if colisiones:
        raise RuntimeError(
            "La wiki contiene directorios con el mismo nombre que archivos de docs/wiki: "
            + _resumir_nombres(colisiones)
        )

    eliminados: list[str] = []
    for entry in clone.iterdir():
        if entry.name == ".git" or entry.name.casefold() in nombres_por_cf:
            continue
        if entry.is_symlink():
            eliminados.append(entry.name)
            entry.unlink()
        elif entry.is_dir():
            rutas: list[str] = []
            enlaces_en_directorio: list[str] = []
            for raiz, directorios, archivos in os.walk(entry, followlinks=False):
                base = Path(raiz)
                for nombre in directorios + archivos:
                    ruta = base / nombre
                    if ruta.is_symlink():
                        enlaces_en_directorio.append(ruta.relative_to(clone).as_posix())
                    elif ruta.is_file():
                        rutas.append(ruta.relative_to(clone).as_posix())
            if enlaces_en_directorio:
                raise RuntimeError(
                    "La wiki contiene enlaces simbólicos dentro del directorio a eliminar: "
                    + _resumir_nombres(enlaces_en_directorio)
                )
            eliminados.extend(sorted(rutas) or [entry.name + "/"])
            shutil.rmtree(entry)
        else:
            eliminados.append(entry.name)
            entry.unlink()

    for archivo in files:
        destino = clone / archivo.name
        if destino.is_symlink():
            raise RuntimeError(
                f"El clon de la wiki contiene un enlace simbólico en '{_limpiar_control(archivo.name)}'."
            )
        if destino.exists() and destino.samefile(archivo):
            raise RuntimeError(
                f"El origen y el clon comparten el archivo '{_limpiar_control(archivo.name)}'."
            )
        shutil.copyfile(archivo, destino)
    return eliminados


def sync(source: Path, remote: str, branch: str, message: str, dry_run: bool = False) -> bool:
    """Sincroniza docs/wiki con la wiki.

    Devuelve True si publicó cambios (o si dry_run encontró cambios para mostrar)
    y False si no había nada que publicar.
    """
    source = source.resolve()
    if not source.is_dir():
        raise RuntimeError(f"No existe el directorio de origen: {source}")
    home = source / "Home.md"
    if not home.is_file():
        raise RuntimeError(f"Falta la página de inicio: {home}")

    entradas = sorted(source.iterdir())
    enlaces = [p.name for p in entradas if p.is_symlink()]
    if enlaces:
        raise RuntimeError(
            "docs/wiki no admite enlaces simbólicos: " + _resumir_nombres(enlaces)
        )
    subdirectorios = [p.name for p in entradas if p.is_dir()]
    if subdirectorios:
        raise RuntimeError(
            "docs/wiki solo admite archivos planos; encontré subdirectorios: "
            + _resumir_nombres(subdirectorios)
        )
    files = [p for p in entradas if p.is_file()]
    if any(archivo.name.casefold() == ".git" for archivo in files):
        raise RuntimeError("docs/wiki no puede contener un archivo llamado .git.")
    if any("\n" in archivo.name or "\r" in archivo.name for archivo in files):
        raise RuntimeError("docs/wiki no puede contener nombres de archivo con saltos de línea.")
    if not message or not message.strip():
        raise RuntimeError("El mensaje de commit de la wiki no puede estar vacío.")
    if any(
        (ord(caracter) < 32 and caracter != "\n")
        or 127 <= ord(caracter) <= 159
        or ord(caracter) in {0x2028, 0x2029}
        for caracter in message
    ):
        raise RuntimeError("El mensaje de commit contiene caracteres de control inválidos.")

    _validar_rama(branch)
    remote_limpio, usuario_remoto, clave_remota = _sin_credenciales(remote)
    usuario = usuario_remoto or os.environ.get("VIE_WIKI_USER") or "x-access-token"
    if not USUARIO_RE.fullmatch(usuario):
        raise RuntimeError(
            "El usuario del remoto solo puede contener letras, números, punto, guion y guion bajo."
        )
    token_env = os.environ.get("VIE_WIKI_TOKEN")
    if clave_remota and token_env and clave_remota != token_env:
        raise RuntimeError(
            "El remoto incluye una clave y VIE_WIKI_TOKEN tiene otro valor; "
            "deja una sola fuente de credenciales."
        )
    token = token_env or clave_remota
    message = _sanitize(message, token)

    with tempfile.TemporaryDirectory(prefix="vie-wiki-") as tmp:
        tmp_path = Path(tmp)
        if os.name != "nt":
            tmp_path.chmod(0o700)
        env_base = _entorno_base()
        env_remoto = _entorno_git(tmp_path, usuario, token)
        _verificar_rama_remota(remote_limpio, branch, env=env_remoto)
        clone = tmp_path / "wiki"
        _run(
            ["git", "clone", "--quiet", "--branch", branch, "--single-branch", remote_limpio, str(clone)],
            env=env_remoto,
        )
        _run(["git", "config", "core.autocrlf", "false"], cwd=clone, env=env_base)
        base_remoto = _run(["git", "rev-parse", "HEAD"], cwd=clone, env=env_base)
        if dry_run:
            clon_simulacion = tmp_path / "wiki-dry"
            shutil.copytree(clone, clon_simulacion, symlinks=True)
            clone = clon_simulacion

        intentos = 1 if dry_run else MAX_INTENTOS_PUSH
        for intento in range(1, intentos + 1):
            eliminados = _aplicar_espejo(clone, files)

            _run(["git", "add", "--all"], cwd=clone, env=env_base)
            cambios = _run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=clone, env=env_base)
            if not cambios:
                if intento > 1:
                    print("Wiki ya sincronizada: el contenido remoto coincide con docs/wiki.")
                    return False
                print("Wiki sin cambios.")
                return False
            if dry_run:
                print("Estado de cambios detectados (sin commit ni push):")
                for linea in cambios.splitlines():
                    print(_sanitize(_limpiar_control(linea), token))
                return True

            mensaje_commit = message
            if eliminados:
                mensaje_commit = (
                    f"{message}\n\nElimina de la wiki entradas ausentes en docs/wiki: "
                    + _sanitize(_formatear_eliminados(eliminados), token)
                )

            actor = os.environ.get("GITHUB_ACTOR", "").strip()
            nombre_autor = actor or "github-actions[bot]"
            email_autor = (
                f"{actor}@users.noreply.github.com"
                if actor
                else "41898282+github-actions[bot]@users.noreply.github.com"
            )
            _run(
                [
                    "git",
                    "-c",
                    f"user.name={nombre_autor}",
                    "-c",
                    f"user.email={email_autor}",
                    "commit",
                    "--quiet",
                    "--cleanup=verbatim",
                    "-m",
                    mensaje_commit,
                ],
                cwd=clone,
                env=env_base,
            )

            try:
                _run(
                    ["git", "push", "--quiet", "--no-verify", "origin", f"HEAD:{branch}"],
                    cwd=clone,
                    env=env_remoto,
                )
            except RuntimeError as exc:
                if not _es_rechazo_push(str(exc)):
                    raise
                if intento >= intentos:
                    raise RuntimeError(
                        f"El push de la wiki fue rechazado por fast-forward tras {intentos} intentos; "
                        f"eliminaciones de la última pasada: "
                        f"{_sanitize(_formatear_eliminados(eliminados), token)}. "
                        f"Último rechazo: {_sanitize(str(exc), token)}"
                    ) from None
                print(
                    f"Aviso: push de la wiki rechazado (intento {intento}/{intentos}); "
                    f"se verifica la rama '{branch}', se actualiza y se reaplica el espejo. "
                    f"Detalle: {_sanitize(str(exc), token)}",
                    file=sys.stderr,
                )
                try:
                    _verificar_rama_remota(remote_limpio, branch, env=env_remoto)
                    _run(["git", "fetch", "--quiet", "origin", branch], cwd=clone, env=env_remoto)
                    cambios_remotos = _run(
                        ["git", "diff", "--name-only", base_remoto, "FETCH_HEAD"],
                        cwd=clone,
                        env=env_base,
                    )
                except RuntimeError as exc_reintento:
                    raise RuntimeError(
                        f"El push fue rechazado y no se pudo consultar la rama '{branch}' para reintentar: "
                        f"{_sanitize(str(exc_reintento), token)}. "
                        f"Rechazo anterior: {_sanitize(str(exc), token)}"
                    ) from None
                if cambios_remotos:
                    raise RuntimeError(
                        "La wiki cambió durante la sincronización; rutas concurrentes: "
                        + _sanitize(cambios_remotos.replace("\n", ", "), token)
                        + ". No se reintenta automáticamente para no sobrescribir cambios ajenos."
                    )
                try:
                    _run(["git", "reset", "--hard", "--quiet", "FETCH_HEAD"], cwd=clone, env=env_base)
                    _run(["git", "clean", "-fd", "--quiet"], cwd=clone, env=env_base)
                    estado_reset = _run(
                        ["git", "status", "--porcelain", "--untracked-files=all"],
                        cwd=clone,
                        env=env_base,
                    )
                    if estado_reset:
                        raise RuntimeError(
                            "El clon de la wiki no quedó limpio tras actualizar la rama remota; no se reintenta."
                        )
                    base_remoto = _run(["git", "rev-parse", "HEAD"], cwd=clone, env=env_base)
                except RuntimeError as exc_reintento:
                    raise RuntimeError(
                        f"El push fue rechazado y no se pudo actualizar el clon para reintentar: "
                        f"{_sanitize(str(exc_reintento), token)}. "
                        f"Rechazo anterior: {_sanitize(str(exc), token)}"
                    ) from None
                continue

            print(f"Wiki actualizada: {len(files)} archivos en {branch}.")
            return True
    return False


def _mensaje_por_defecto() -> str:
    sha = os.environ.get("VIE_WIKI_SHA", "").strip()
    if sha:
        return f"docs(wiki): sincroniza docs/wiki ({sha})"
    return "docs(wiki): publica docs/wiki"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="docs/wiki", help="Carpeta con las páginas (por defecto docs/wiki).")
    parser.add_argument("--remote", default=os.environ.get("VIE_WIKI_REMOTE", ""), help="URL del repositorio .wiki.git.")
    parser.add_argument(
        "--branch",
        default=os.environ.get("VIE_WIKI_BRANCH", "").strip() or "master",
        help="Rama de la wiki que se actualiza (por defecto VIE_WIKI_BRANCH o master).",
    )
    parser.add_argument(
        "--message",
        default=_mensaje_por_defecto(),
        help="Mensaje del commit en la wiki; no puede estar vacío y por defecto incluye VIE_WIKI_SHA si existe.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Muestra los cambios detectados en una copia temporal sin hacer commit ni push; "
            "requiere clonar el remoto. También se activa con VIE_WIKI_DRY_RUN=1/true/yes."
        ),
    )
    args = parser.parse_args()

    if not args.remote:
        parser.error("Falta --remote o la variable de entorno VIE_WIKI_REMOTE.")

    dry_run = args.dry_run or os.environ.get("VIE_WIKI_DRY_RUN", "").strip().lower() in {"1", "true", "yes"}
    secreto = os.environ.get("VIE_WIKI_TOKEN")
    try:
        _, _, clave = _sin_credenciales(args.remote)
        secreto = secreto or clave
    except RuntimeError as exc:
        print(f"Error: {_sanitize(str(exc), secreto)}", file=sys.stderr)
        return 1
    try:
        sync(Path(args.source), args.remote, args.branch, args.message, dry_run)
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(f"Error: {_sanitize(str(exc), secreto)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
