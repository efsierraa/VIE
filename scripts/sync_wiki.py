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
"""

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
RAMA_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
MAX_INTENTOS_PUSH = 3
MARCAS_RECHAZO_PUSH = ("[rejected]", "non-fast-forward", "fetch first", "failed to push some refs")


def _sanitize(text: str, secreto: str | None = None) -> str:
    texto = URL_CREDENTIALS_RE.sub(r"\1***@", text)
    if secreto is None:
        secreto = os.environ.get("VIE_WIKI_TOKEN")
    if secreto:
        texto = texto.replace(secreto, "***")
    return texto


def _run(cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    secreto = (env or {}).get("VIE_WIKI_TOKEN")
    try:
        result = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            env=env,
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
        detalle = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"Falló '{_sanitize(' '.join(cmd), secreto)}': {_sanitize(detalle, secreto)}")
    return result.stdout.strip()


def _sin_credenciales(remote: str) -> tuple[str, str | None, str | None]:
    if "://" not in remote:
        return remote, None, None
    try:
        partes = urlsplit(remote)
    except ValueError as exc:
        raise RuntimeError(f"URL de remoto inválida: {_sanitize(str(exc))}") from None
    usuario = unquote(partes.username) if partes.username is not None else None
    clave = unquote(partes.password) if partes.password else None
    if usuario is None and clave is None:
        return remote, None, None
    netloc = partes.netloc.rsplit("@", 1)[-1]
    limpio = urlunsplit((partes.scheme, netloc, partes.path, partes.query, partes.fragment))
    return limpio, usuario, clave


def _entorno_git(tmp: Path, usuario: str, token: str | None) -> dict[str, str]:
    entorno = dict(os.environ)
    entorno["GIT_TERMINAL_PROMPT"] = "0"
    if not token:
        return entorno
    askpass = tmp / "askpass.sh"
    askpass.write_text(
        "#!/bin/sh\n"
        'case "$1" in\n'
        "  Username*) printf '%s\\n' \"$VIE_WIKI_USER\" ;;\n"
        "  *) printf '%s\\n' \"$VIE_WIKI_TOKEN\" ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    askpass.chmod(0o700)
    try:
        count = int(entorno.get("GIT_CONFIG_COUNT", "0"))
    except ValueError:
        count = 0
    entorno["GIT_CONFIG_COUNT"] = str(count + 1)
    entorno[f"GIT_CONFIG_KEY_{count}"] = "credential.helper"
    entorno[f"GIT_CONFIG_VALUE_{count}"] = ""
    entorno.update(
        {
            "GIT_ASKPASS": str(askpass),
            "VIE_WIKI_USER": usuario,
            "VIE_WIKI_TOKEN": token,
        }
    )
    return entorno


def _validar_rama(branch: str) -> None:
    """Rechaza globs (`*`, `?`, `[`) de forma deliberada porque `ls-remote` los expande."""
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
    secreto = (env or {}).get("VIE_WIKI_TOKEN")
    try:
        refs = _run(["git", "ls-remote", "--heads", remote, f"refs/heads/{branch}"], env=env)
    except RuntimeError as exc:
        raise RuntimeError(
            f"No se pudo acceder al remoto de la wiki para consultar la rama '{branch}'. "
            f"Revisa la URL, los permisos del token y la conexión. Detalle: {_sanitize(str(exc), secreto)}"
        ) from None
    if not refs:
        raise RuntimeError(
            f"El remoto de la wiki respondió, pero la rama '{branch}' no existe. "
            "Usa --branch o VIE_WIKI_BRANCH con la rama de la wiki (habitualmente master o main)."
        )


def _es_rechazo_push(mensaje: str) -> bool:
    texto = mensaje.lower()
    return any(marca in texto for marca in MARCAS_RECHAZO_PUSH)


def _aplicar_espejo(clone: Path, files: list[Path]) -> list[str]:
    nombres_origen = {archivo.name for archivo in files}
    colisiones = sorted(
        entry.name
        for entry in clone.iterdir()
        if entry.name != ".git" and entry.name in nombres_origen and entry.is_dir()
    )
    if colisiones:
        raise RuntimeError(
            "La wiki contiene directorios con el mismo nombre que archivos de docs/wiki: "
            + ", ".join(colisiones)
        )

    eliminados: list[str] = []
    for entry in clone.iterdir():
        if entry.name == ".git" or entry.name in nombres_origen:
            continue
        if entry.is_dir():
            rutas = sorted(
                ruta.relative_to(clone).as_posix()
                for ruta in entry.rglob("*")
                if ruta.is_file()
            )
            eliminados.extend(rutas or [entry.name + "/"])
            shutil.rmtree(entry)
        else:
            eliminados.append(entry.name)
            entry.unlink()

    for archivo in files:
        shutil.copyfile(archivo, clone / archivo.name)
    return eliminados


def sync(source: Path, remote: str, branch: str, message: str, dry_run: bool = False) -> bool:
    source = source.resolve()
    if not source.is_dir():
        raise RuntimeError(f"No existe el directorio de origen: {source}")
    home = source / "Home.md"
    if not home.is_file():
        raise RuntimeError(f"Falta la página de inicio: {home}")

    entradas = sorted(source.iterdir())
    subdirectorios = [p.name for p in entradas if p.is_dir()]
    if subdirectorios:
        raise RuntimeError(
            "docs/wiki solo admite archivos planos; encontré subdirectorios: "
            + ", ".join(subdirectorios)
        )
    files = [p for p in entradas if p.is_file()]
    if any(archivo.name == ".git" for archivo in files):
        raise RuntimeError("docs/wiki no puede contener un archivo llamado .git.")
    if not message or not message.strip():
        raise RuntimeError("El mensaje de commit de la wiki no puede estar vacío.")

    _validar_rama(branch)
    remote_limpio, usuario_remoto, clave_remota = _sin_credenciales(remote)
    usuario = usuario_remoto or os.environ.get("VIE_WIKI_USER") or "x-access-token"
    token_env = os.environ.get("VIE_WIKI_TOKEN")
    if clave_remota and token_env and clave_remota != token_env:
        raise RuntimeError(
            "El remoto incluye una clave y VIE_WIKI_TOKEN tiene otro valor; "
            "deja una sola fuente de credenciales."
        )
    token = token_env or clave_remota

    with tempfile.TemporaryDirectory(prefix="vie-wiki-") as tmp:
        tmp_path = Path(tmp)
        env_git = _entorno_git(tmp_path, usuario, token)
        _verificar_rama_remota(remote_limpio, branch, env=env_git)
        clone = tmp_path / "wiki"
        _run(
            ["git", "clone", "--quiet", "--branch", branch, "--single-branch", remote_limpio, str(clone)],
            env=env_git,
        )
        _run(["git", "config", "core.autocrlf", "false"], cwd=clone, env=env_git)

        intentos = 1 if dry_run else MAX_INTENTOS_PUSH
        for intento in range(1, intentos + 1):
            eliminados = set(_aplicar_espejo(clone, files))

            _run(["git", "add", "--all"], cwd=clone, env=env_git)
            cambios = _run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=clone, env=env_git)
            if not cambios:
                print("Wiki sin cambios.")
                return False
            if dry_run:
                print(_sanitize(cambios))
                return True

            mensaje_commit = message
            if eliminados:
                mensaje_commit = (
                    f"{message}\n\nElimina de la wiki entradas ausentes en docs/wiki: "
                    + ", ".join(sorted(eliminados))
                )

            _run(
                [
                    "git",
                    "-c",
                    "user.name=github-actions[bot]",
                    "-c",
                    "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                    "commit",
                    "--quiet",
                    "-m",
                    mensaje_commit,
                ],
                cwd=clone,
                env=env_git,
            )

            try:
                _run(
                    ["git", "push", "--quiet", "--no-verify", "origin", f"HEAD:{branch}"],
                    cwd=clone,
                    env=env_git,
                )
            except RuntimeError as exc:
                if not _es_rechazo_push(str(exc)):
                    raise
                if intento >= intentos:
                    raise RuntimeError(
                        f"El push de la wiki fue rechazado por fast-forward tras {intentos} intentos: "
                        f"{_sanitize(str(exc), token)}"
                    ) from None
                print(
                    f"Aviso: push de la wiki rechazado (intento {intento}/{intentos}); "
                    f"se verifica la rama '{branch}', se actualiza y se reaplica el espejo. "
                    f"Detalle: {_sanitize(str(exc), token)}",
                    file=sys.stderr,
                )
                _verificar_rama_remota(remote_limpio, branch, env=env_git)
                _run(["git", "fetch", "--quiet", "origin", branch], cwd=clone, env=env_git)
                _run(["git", "reset", "--hard", "--quiet", "FETCH_HEAD"], cwd=clone, env=env_git)
                continue

            print(f"Wiki actualizada: {len(files)} archivos en {branch}.")
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="docs/wiki", help="Carpeta con las páginas (por defecto docs/wiki).")
    parser.add_argument("--remote", default=os.environ.get("VIE_WIKI_REMOTE", ""), help="URL del repositorio .wiki.git.")
    parser.add_argument(
        "--branch",
        default=os.environ.get("VIE_WIKI_BRANCH", "master"),
        help="Rama de la wiki que se actualiza (por defecto VIE_WIKI_BRANCH o master).",
    )
    parser.add_argument("--message", default="docs(wiki): publica docs/wiki", help="Mensaje del commit en la wiki; no puede estar vacío.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Muestra los cambios detectados sin hacer commit ni push; requiere clonar el remoto.",
    )
    args = parser.parse_args()

    if not args.remote:
        parser.error("Falta --remote o la variable de entorno VIE_WIKI_REMOTE.")

    try:
        sync(Path(args.source), args.remote, args.branch, args.message, args.dry_run)
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(f"Error: {_sanitize(str(exc))}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
