"""Wiki de usuario: páginas fuente, enlaces, regla de publicación y sincronización."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIKI_DIR = ROOT / "docs" / "wiki"
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")

REQUIRED_PAGES = {
    "Home.md",
    "_Sidebar.md",
    "guarda.md",
    "administracion.md",
    "residente.md",
    "empresa-de-seguridad.md",
    "visitas.md",
    "paquetes.md",
    "piscina.md",
    "cuentas.md",
    "soporte.md",
    "documentos-de-identidad.md",
}


def _links(page: Path) -> list[str]:
    return LINK_RE.findall(page.read_text(encoding="utf-8"))


def test_paginas_de_la_wiki_existen():
    presentes = {p.name for p in WIKI_DIR.glob("*.md")}
    assert REQUIRED_PAGES <= presentes


def test_enlaces_internos_de_la_wiki_resuelven():
    rotos = []
    for page in sorted(WIKI_DIR.glob("*.md")):
        for destino in _links(page):
            if destino.startswith(("http://", "https://", "#")):
                continue
            nombre = destino.split("#", 1)[0]
            if not nombre.endswith(".md"):
                nombre += ".md"
            if not (WIKI_DIR / nombre).is_file():
                rotos.append(f"{page.name} -> {destino}")
    assert not rotos, "Enlaces internos rotos: " + ", ".join(rotos)


def test_home_indexa_roles_y_modulos():
    texto = (WIKI_DIR / "Home.md").read_text(encoding="utf-8")
    for destino in (
        "guarda",
        "administracion",
        "residente",
        "empresa-de-seguridad",
        "visitas",
        "paquetes",
        "piscina",
        "cuentas",
        "soporte",
    ):
        assert f"]({destino})" in texto


def test_readme_enlaza_a_la_wiki_y_a_la_regla():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "https://github.com/efsierraa/VIE/wiki" in readme
    assert "docs/wiki-publicacion.md" in readme
    assert "docs/wiki/" in readme


def test_workflow_wiki_publica_al_cambiar_docs_wiki():
    workflow = (ROOT / ".github" / "workflows" / "wiki-sync.yml").read_text(encoding="utf-8")
    assert "docs/wiki/**" in workflow
    assert "contents: write" in workflow
    assert "scripts/sync_wiki.py" in workflow
    assert ".github/workflows/wiki-sync.yml" in workflow


def _git(*args: str, cwd: Path | None = None) -> str:
    r = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert r.returncode == 0, r.stderr or r.stdout
    return r.stdout.strip()


def test_sync_wiki_espeja_actualiza_y_elimina(tmp_path):
    remoto = tmp_path / "remoto.git"
    _git("init", "--bare", "--initial-branch=master", str(remoto))
    semilla = tmp_path / "semilla"
    _git("clone", remoto.as_uri(), str(semilla))
    _git("config", "core.autocrlf", "false", cwd=semilla)
    _git("config", "user.name", "Prueba", cwd=semilla)
    _git("config", "user.email", "prueba@example.com", cwd=semilla)
    (semilla / "Home.md").write_text("# VIE\n\nContenido inicial.\n", encoding="utf-8")
    _git("add", "Home.md", cwd=semilla)
    _git("commit", "-m", "wiki inicial", cwd=semilla)
    _git("push", "origin", "HEAD:master", cwd=semilla)

    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "Home.md").write_text("# VIE\n\nContenido nuevo.\n", encoding="utf-8")
    (origen / "guarda.md").write_text("# Guarda\n\nPágina nueva.\n", encoding="utf-8")

    script = ROOT / "scripts" / "sync_wiki.py"

    def publicar():
        return subprocess.run(
            [sys.executable, str(script), "--source", str(origen), "--remote", remoto.as_uri()],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    r = publicar()
    assert r.returncode == 0, r.stderr or r.stdout
    _git("clone", remoto.as_uri(), str(tmp_path / "lectura"))
    lectura = tmp_path / "lectura"
    _git("config", "core.autocrlf", "false", cwd=lectura)
    assert (lectura / "Home.md").read_text(encoding="utf-8").strip() == "# VIE\n\nContenido nuevo."
    assert (lectura / "guarda.md").read_text(encoding="utf-8").strip() == "# Guarda\n\nPágina nueva."

    r = publicar()
    assert r.returncode == 0, r.stderr or r.stdout
    assert "Wiki sin cambios" in r.stdout

    (origen / "guarda.md").unlink()
    r = publicar()
    assert r.returncode == 0, r.stderr or r.stdout
    _git("pull", "origin", "master", cwd=lectura)
    assert not (lectura / "guarda.md").exists()
