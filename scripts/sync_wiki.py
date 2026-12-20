#!/usr/bin/env python3
"""Publica las páginas de docs/wiki en el repositorio Git de la wiki de GitHub.

Uso normal (lo mismo que hace el workflow al integrar en main):

    python scripts/sync_wiki.py --source docs/wiki --remote <url>

El remoto también se puede pasar en la variable de entorno VIE_WIKI_REMOTE. El
script espeja la carpeta: copia todos los archivos, actualiza los existentes y
elimina de la wiki las páginas que ya no estén en el origen. No imprime tokens
ni URLs con credenciales.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CREDENTIALS_RE = re.compile(r"://[^/\s@]+@")


def _sanitize(text: str) -> str:
    return CREDENTIALS_RE.sub("://***@", text)


def _run(cmd: list[str], cwd: Path | None = None) -> str:
    result = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        detalle = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"Falló '{_sanitize(' '.join(cmd))}': {_sanitize(detalle)}")
    return result.stdout.strip()


def sync(source: Path, remote: str, branch: str, message: str, dry_run: bool = False) -> bool:
    source = source.resolve()
    if not source.is_dir():
        raise RuntimeError(f"No existe el directorio de origen: {source}")
    home = source / "Home.md"
    if not home.is_file():
        raise RuntimeError(f"Falta la página de inicio: {home}")

    files = sorted(p for p in source.iterdir() if p.is_file())

    with tempfile.TemporaryDirectory(prefix="vie-wiki-") as tmp:
        clone = Path(tmp) / "wiki"
        _run(["git", "clone", "--quiet", "--branch", branch, "--single-branch", remote, str(clone)])
        _run(["git", "config", "core.autocrlf", "false"], cwd=clone)

        for entry in clone.iterdir():
            if entry.name == ".git":
                continue
            if entry.is_dir():
                shutil.rmtree(entry)
            else:
                entry.unlink()

        for archivo in files:
            shutil.copy2(archivo, clone / archivo.name)

        _run(["git", "add", "--all"], cwd=clone)
        cambios = _run(["git", "status", "--porcelain"], cwd=clone)
        if not cambios:
            print("Wiki sin cambios.")
            return False
        if dry_run:
            print(cambios)
            return True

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
                message,
            ],
            cwd=clone,
        )
        _run(["git", "push", "--quiet", "origin", f"HEAD:{branch}"], cwd=clone)
        print(f"Wiki actualizada: {len(files)} archivos en {branch}.")
        return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="docs/wiki", help="Carpeta con las páginas (por defecto docs/wiki).")
    parser.add_argument("--remote", default=os.environ.get("VIE_WIKI_REMOTE", ""), help="URL del repositorio .wiki.git.")
    parser.add_argument("--branch", default="master", help="Rama de la wiki que se actualiza (por defecto master).")
    parser.add_argument("--message", default="docs(wiki): publica docs/wiki", help="Mensaje del commit en la wiki.")
    parser.add_argument("--dry-run", action="store_true", help="Muestra los cambios sin hacer commit ni push.")
    args = parser.parse_args()

    if not args.remote:
        parser.error("Falta --remote o la variable de entorno VIE_WIKI_REMOTE.")

    try:
        sync(Path(args.source), args.remote, args.branch, args.message, args.dry_run)
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
