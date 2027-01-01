"""Wiki de usuario: páginas fuente, enlaces, regla de publicación y sincronización."""
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WIKI_DIR = ROOT / "docs" / "wiki"
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")
IMAGE_FILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.(?:png|jpe?g|webp)$", re.IGNORECASE)
MAX_BYTES_IMAGEN_WIKI = 4 * 1024 * 1024
IDIOMAS_WIKI = {"": "es", "-en": "en", "-pt": "pt", "-fr": "fr"}

REQUIRED_PAGES = {
    "Home.md",
    "_Sidebar.md",
    "guarda.md",
    "administracion.md",
    "multi-conjunto.md",
    "residente.md",
    "empresa-de-seguridad.md",
    "visitas.md",
    "paquetes.md",
    "piscina.md",
    "cuentas.md",
    "soporte.md",
    "asistente-de-soporte.md",
    "documentos-de-identidad.md",
}

PAGINAS_USUARIO = {
    "Home",
    "guarda",
    "administracion",
    "multi-conjunto",
    "residente",
    "empresa-de-seguridad",
    "visitas",
    "paquetes",
    "piscina",
    "cuentas",
    "soporte",
    "asistente-de-soporte",
    "documentos-de-identidad",
}

GUIA_USUARIO_BILINGUE = {
    "2fa-admin",
    "centro-disputas-admin",
    "codigos-generados",
    "configuracion-camara",
    "configuracion-conjunto",
    "contingencia-paquetes-csv",
    "documentos-identidad",
    "entrega-qr",
    "paquetes-confirmacion",
    "pii",
    "piscina",
    "paises",
    "roles-visitante",
    "sesion-unica",
    "soporte",
}


def _links(page: Path) -> list[str]:
    return LINK_RE.findall(page.read_text(encoding="utf-8"))


def test_paginas_de_la_wiki_existen():
    presentes = {p.name for p in WIKI_DIR.glob("*.md")}
    assert REQUIRED_PAGES <= presentes


def test_paginas_en_ingles_de_la_wiki_existen():
    faltantes = []
    for nombre in sorted(PAGINAS_USUARIO):
        if not (WIKI_DIR / f"{nombre}-en.md").is_file():
            faltantes.append(f"{nombre}-en.md")
    assert not faltantes, "Faltan páginas en inglés: " + ", ".join(faltantes)


def test_paginas_en_portugues_de_la_wiki_existen():
    faltantes = []
    for nombre in sorted(PAGINAS_USUARIO):
        if not (WIKI_DIR / f"{nombre}-pt.md").is_file():
            faltantes.append(f"{nombre}-pt.md")
    assert not faltantes, "Faltan páginas en portugués: " + ", ".join(faltantes)


def test_paginas_en_frances_de_la_wiki_existen():
    faltantes = []
    for nombre in sorted(PAGINAS_USUARIO):
        if not (WIKI_DIR / f"{nombre}-fr.md").is_file():
            faltantes.append(f"{nombre}-fr.md")
    assert not faltantes, "Faltan páginas en francés: " + ", ".join(faltantes)


def test_enlaces_de_idioma_apuntan_a_la_pagina_correcta():
    errores = []
    for nombre in sorted(PAGINAS_USUARIO):
        espanol = (WIKI_DIR / f"{nombre}.md").read_text(encoding="utf-8")
        ingles = (WIKI_DIR / f"{nombre}-en.md").read_text(encoding="utf-8")
        portugues = (WIKI_DIR / f"{nombre}-pt.md").read_text(encoding="utf-8")
        frances = (WIKI_DIR / f"{nombre}-fr.md").read_text(encoding="utf-8")
        if f"[English]({nombre}-en)" not in espanol:
            errores.append(f"{nombre}.md no enlaza {nombre}-en")
        if f"[Português]({nombre}-pt)" not in espanol:
            errores.append(f"{nombre}.md no enlaza {nombre}-pt")
        if f"[Français]({nombre}-fr)" not in espanol:
            errores.append(f"{nombre}.md no enlaza {nombre}-fr")
        if f"[Español]({nombre})" not in ingles:
            errores.append(f"{nombre}-en.md no enlaza {nombre}")
        if f"[Português]({nombre}-pt)" not in ingles:
            errores.append(f"{nombre}-en.md no enlaza {nombre}-pt")
        if f"[Français]({nombre}-fr)" not in ingles:
            errores.append(f"{nombre}-en.md no enlaza {nombre}-fr")
        if f"[Español]({nombre})" not in portugues:
            errores.append(f"{nombre}-pt.md no enlaza {nombre}")
        if f"[English]({nombre}-en)" not in portugues:
            errores.append(f"{nombre}-pt.md no enlaza {nombre}-en")
        if f"[Français]({nombre}-fr)" not in portugues:
            errores.append(f"{nombre}-pt.md no enlaza {nombre}-fr")
        if f"[Español]({nombre})" not in frances:
            errores.append(f"{nombre}-fr.md no enlaza {nombre}")
        if f"[English]({nombre}-en)" not in frances:
            errores.append(f"{nombre}-fr.md no enlaza {nombre}-en")
        if f"[Português]({nombre}-pt)" not in frances:
            errores.append(f"{nombre}-fr.md no enlaza {nombre}-pt")
        for pagina, texto, etiqueta in (
            (f"{nombre}.md", espanol, "Idioma / Language"),
            (f"{nombre}-en.md", ingles, "Idioma / Language"),
            (f"{nombre}-pt.md", portugues, "Idioma / Language"),
            (f"{nombre}-fr.md", frances, "Langue / Language"),
        ):
            encabezado = " ".join(texto.splitlines()[:4])
            if etiqueta not in encabezado:
                errores.append(f"{pagina} no tiene enlace de idioma en la cabecera")
    sidebar = (WIKI_DIR / "_Sidebar.md").read_text(encoding="utf-8")
    for nombre in sorted(PAGINAS_USUARIO):
        for sufijo in ("", "-en", "-pt", "-fr"):
            if f"]({nombre}{sufijo})" not in sidebar:
                errores.append(f"_Sidebar.md no enlaza {nombre}{sufijo}")
    assert not errores, "Enlaces de idioma incorrectos: " + ", ".join(errores)


def test_home_en_indexa_las_paginas_en_ingles():
    texto = (WIKI_DIR / "Home-en.md").read_text(encoding="utf-8")
    for nombre in sorted(PAGINAS_USUARIO - {"Home"}):
        assert f"]({nombre}-en)" in texto


def test_home_pt_indexa_las_paginas_en_portugues():
    texto = (WIKI_DIR / "Home-pt.md").read_text(encoding="utf-8")
    for nombre in sorted(PAGINAS_USUARIO - {"Home"}):
        assert f"]({nombre}-pt)" in texto


def test_home_fr_indexa_las_paginas_en_frances():
    texto = (WIKI_DIR / "Home-fr.md").read_text(encoding="utf-8")
    for nombre in sorted(PAGINAS_USUARIO - {"Home"}):
        assert f"]({nombre}-fr)" in texto


def test_guias_mencionan_canada_y_pid_en_los_cuatro_idiomas():
    for archivo in ("paises.md", "paises-en.md", "paises-pt.md", "paises-fr.md"):
        texto = (ROOT / "docs" / archivo).read_text(encoding="utf-8")
        assert "CA" in texto and "PID" in texto, archivo
    for sufijo in ("", "-en", "-pt", "-fr"):
        texto = (WIKI_DIR / f"documentos-de-identidad{sufijo}.md").read_text(
            encoding="utf-8"
        )
        assert "CA" in texto and "PID" in texto, f"documentos-de-identidad{sufijo}.md"


def _imagenes(page: Path) -> list[tuple[str, str]]:
    return IMAGE_RE.findall(page.read_text(encoding="utf-8"))


def test_paginas_de_la_wiki_incluyen_capturas_de_ejemplo_en_su_idioma():
    errores = []
    for nombre in sorted(PAGINAS_USUARIO):
        for sufijo, idioma in IDIOMAS_WIKI.items():
            page = WIKI_DIR / f"{nombre}{sufijo}.md"
            imagenes = _imagenes(page)
            if not imagenes:
                errores.append(f"{page.name} no tiene capturas de ejemplo")
                continue
            if not any(f"-{idioma}." in destino for _, destino in imagenes):
                errores.append(f"{page.name} no referencia capturas en {idioma}")
            for alt, destino in imagenes:
                if not alt.strip():
                    errores.append(f"{page.name} tiene una imagen sin texto alternativo: {destino}")
                if not IMAGE_FILE_RE.fullmatch(destino):
                    errores.append(f"{page.name} referencia un archivo con nombre no válido: {destino}")
                    continue
                if not (WIKI_DIR / destino).is_file():
                    errores.append(f"{page.name} referencia una imagen inexistente: {destino}")
                    continue
                sufijo_imagen = re.search(r"-(es|en|pt|fr)\.(?:png|jpe?g|webp)$", destino, re.IGNORECASE)
                if sufijo_imagen and sufijo_imagen.group(1).lower() != idioma:
                    errores.append(f"{page.name} usa una captura de otro idioma: {destino}")
    assert not errores, "Capturas de ejemplo incorrectas: " + "; ".join(errores)


def test_capturas_localizadas_existen_y_cumplen_limites_del_asistente():
    errores = []
    for sufijo, idioma in IDIOMAS_WIKI.items():
        referenciadas = set()
        for nombre in sorted(PAGINAS_USUARIO):
            for _, destino in _imagenes(WIKI_DIR / f"{nombre}{sufijo}.md"):
                referenciadas.add(destino)
        archivos = {p.name for p in WIKI_DIR.glob(f"*-{idioma}.webp")}
        sin_referencia = archivos - referenciadas
        if sin_referencia:
            errores.append(f"capturas {idioma} sin uso en la wiki: {sorted(sin_referencia)[:5]}")
        for nombre in sorted(archivos):
            if not IMAGE_FILE_RE.fullmatch(nombre):
                errores.append(f"nombre de captura no válido: {nombre}")
                continue
            datos = (WIKI_DIR / nombre).read_bytes()
            if not datos or len(datos) > MAX_BYTES_IMAGEN_WIKI:
                errores.append(f"tamaño de captura fuera de límite: {nombre}")
            if not (datos[:4] == b"RIFF" and datos[8:12] == b"WEBP"):
                errores.append(f"la captura no es WebP: {nombre}")
    assert not errores, "Capturas de la wiki incorrectas: " + "; ".join(errores)


def test_enlaces_internos_de_la_wiki_resuelven():
    rotos = []
    for page in sorted(WIKI_DIR.glob("*.md")):
        for destino in _links(page):
            if destino.startswith(("http://", "https://", "#")):
                continue
            nombre = destino.split("#", 1)[0]
            if not nombre.endswith(".md") and (WIKI_DIR / nombre).is_file():
                continue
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
        "multi-conjunto",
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
    assert "https://github.com/mapacho314/VIE/wiki" in readme
    assert "docs/wiki-publicacion.md" in readme
    assert "docs/wiki/" in readme
    assert "README.en.md" in readme
    assert "README.pt.md" in readme
    readme_en = (ROOT / "README.en.md").read_text(encoding="utf-8")
    assert "README.md" in readme_en
    assert "README.pt.md" in readme_en
    assert "README.fr.md" in readme_en
    assert "docs/wiki/" in readme_en
    readme_pt = (ROOT / "README.pt.md").read_text(encoding="utf-8")
    assert "README.md" in readme_pt
    assert "README.en.md" in readme_pt
    assert "README.fr.md" in readme_pt
    assert "docs/wiki/" in readme_pt
    readme_fr = (ROOT / "README.fr.md").read_text(encoding="utf-8")
    assert "README.md" in readme_fr
    assert "README.en.md" in readme_fr
    assert "README.pt.md" in readme_fr
    assert "docs/wiki/" in readme_fr
    assert "README.fr.md" in readme
    for archivo in sorted(GUIA_USUARIO_BILINGUE):
        espanol = ROOT / "docs" / f"{archivo}.md"
        ingles = ROOT / "docs" / f"{archivo}-en.md"
        portugues = ROOT / "docs" / f"{archivo}-pt.md"
        frances = ROOT / "docs" / f"{archivo}-fr.md"
        assert espanol.is_file(), f"Falta {espanol}"
        assert ingles.is_file(), f"Falta {ingles}"
        assert portugues.is_file(), f"Falta {portugues}"
        assert frances.is_file(), f"Falta {frances}"
        texto_es = espanol.read_text(encoding="utf-8")
        texto_en = ingles.read_text(encoding="utf-8")
        texto_pt = portugues.read_text(encoding="utf-8")
        texto_fr = frances.read_text(encoding="utf-8")
        assert f"[English]({archivo}-en.md)" in texto_es
        assert f"[Português]({archivo}-pt.md)" in texto_es
        assert f"[Français]({archivo}-fr.md)" in texto_es
        assert f"[Español]({archivo}.md)" in texto_en
        assert f"[Português]({archivo}-pt.md)" in texto_en
        assert f"[Français]({archivo}-fr.md)" in texto_en
        assert f"[Español]({archivo}.md)" in texto_pt
        assert f"[English]({archivo}-en.md)" in texto_pt
        assert f"[Français]({archivo}-fr.md)" in texto_pt
        assert f"[Español]({archivo}.md)" in texto_fr
        assert f"[English]({archivo}-en.md)" in texto_fr
        assert f"[Português]({archivo}-pt.md)" in texto_fr
    for nombre in sorted(PAGINAS_USUARIO):
        assert (WIKI_DIR / f"{nombre}-en.md").is_file()
        assert (WIKI_DIR / f"{nombre}-pt.md").is_file()
        assert (WIKI_DIR / f"{nombre}-fr.md").is_file()
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "docs/wiki/" in agents
    assert "scripts/sync_wiki.py" in agents
    assert "docs/wiki-publicacion.md" in agents
    assert "UX/UI" in agents
    assert "toda PR que tenga un cambio que lo amerite" in agents
    publicacion = (ROOT / "docs" / "wiki-publicacion.md").read_text(encoding="utf-8")
    assert "UX/UI" in publicacion
    assert "toda PR que tenga un cambio que lo amerite" in publicacion
    assert "*-en.md" not in publicacion or "<pagina>-en.md" in publicacion
    assert "README.en.md" in publicacion
    assert "README.pt.md" in publicacion
    assert "README.fr.md" in publicacion
    idiomas = (ROOT / "docs" / "idiomas.md").read_text(encoding="utf-8")
    assert "Documentación de usuario en todos los idiomas" in idiomas
    assert "README.en.md" in idiomas
    assert "README.pt.md" in idiomas
    assert "README.fr.md" in idiomas
    assert "#212" in idiomas


def test_workflow_wiki_publica_al_cambiar_docs_wiki():
    workflow = (ROOT / ".github" / "workflows" / "wiki-sync.yml").read_text(encoding="utf-8")
    assert "docs/wiki/**" in workflow
    assert "contents: read" in workflow
    assert "contents: write" in workflow
    assert "scripts/sync_wiki.py" in workflow
    assert ".github/workflows/wiki-sync.yml" in workflow
    assert "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1" in workflow
    assert "astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2" in workflow
    assert 'version: "0.14.0"' in workflow
    assert "enable-cache: true" in workflow
    assert "VIE_WIKI_TOKEN: ${{ github.token }}" in workflow
    assert "VIE_WIKI_REMOTE: https://github.com/${{ github.repository }}.wiki.git" in workflow
    assert "persist-credentials: false" in workflow
    assert "uv sync --frozen" in workflow
    assert "uv run --frozen python -m pytest --noconftest tests/test_wiki.py -q" in workflow
    assert "requirements-wiki.txt" not in workflow
    assert not (ROOT / "requirements-wiki.txt").exists()
    assert "dry_run:" in workflow
    assert "VIE_WIKI_DRY_RUN: \"false\"" not in workflow
    assert "x-access-token" not in workflow
    assert "VIE_WIKI_SHA: ${{ github.sha }}" in workflow
    assert "VIE_WIKI_BRANCH: master" in workflow
    assert "github.ref == 'refs/heads/main' && (github.event_name == 'push' || github.event_name == 'workflow_dispatch')" in workflow
    assert "needs.validate.result == 'success'" in workflow
    assert "github.ref == 'refs/heads/main' && needs.validate.result == 'success' && (github.event_name == 'push' || (github.event_name == 'workflow_dispatch' && inputs.dry_run == false))" in workflow
    assert "Simular sincronización (dry-run)" in workflow
    assert 'VIE_WIKI_DRY_RUN: "true"' in workflow
    assert "group: wiki-sync-validate-${{ github.ref }}" in workflow
    assert "group: wiki-sync-publish-${{ github.ref }}" in workflow
    assert "cancel-in-progress: true" in workflow
    assert "cancel-in-progress: false" in workflow
    assert "shell: bash" in workflow
    assert "needs: validate" in workflow
    assert "  validate:" in workflow
    assert "ref: ${{ github.event_name == 'workflow_dispatch' && 'main' || github.sha }}" in workflow
    assert '"AGENTS.md"' in workflow
    publish_section = workflow.split("Publicar páginas de docs/wiki en la wiki", 1)[1]
    run_block = publish_section.split("run:", 1)[1].splitlines()[:3]
    run_text = " ".join(line.strip() for line in run_block if line.strip())
    assert "${{" not in run_text
    assert "scripts/sync_wiki.py --source docs/wiki" in run_text
    assert "--message" not in run_text
    assert "echo \"Modo dry-run" not in workflow


def _cargar_sync_wiki():
    spec = importlib.util.spec_from_file_location("sync_wiki", ROOT / "scripts" / "sync_wiki.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_sanitize_oculta_credenciales():
    modulo = _cargar_sync_wiki()
    assert modulo._sanitize("https://x-access-token:secreto@github.com/a/b") == "https://***@github.com/a/b"
    assert "secreto" not in modulo._sanitize("https://x-access-token:sec@reto@github.com/a/b")
    assert "secreto" not in modulo._sanitize("https://x-access-token:secreto@github.com/ruta@v2")
    assert modulo._sanitize("https://github.com/ruta@v2") == "https://github.com/ruta@v2"
    assert modulo._sanitize("fallo con token secreto", secreto="secreto") == "fallo con token ***"
    assert modulo._sanitize("error github.com/x-access-token:secreto@host", secreto="secreto") == "error github.com/x-access-token:***@host"
    assert modulo._sanitize("https://github.com/a/b?token=secreto&x=1") == "https://github.com/a/b?token=***&x=1"
    assert modulo._formatear_eliminados(["\x80malo"]) == "\\x80malo"
    assert modulo._formatear_eliminados(["\u2028malo"]) == "\\u2028malo"


def test_mensaje_por_defecto_usa_sha(monkeypatch):
    modulo = _cargar_sync_wiki()
    monkeypatch.delenv("VIE_WIKI_SHA", raising=False)
    assert modulo._mensaje_por_defecto() == "docs(wiki): publica docs/wiki"
    monkeypatch.setenv("VIE_WIKI_SHA", "abc123")
    assert modulo._mensaje_por_defecto() == "docs(wiki): sincroniza docs/wiki (abc123)"


def test_separa_credenciales_del_remoto():
    modulo = _cargar_sync_wiki()
    limpio, usuario, clave = modulo._sin_credenciales("https://x-access-token:secreto@github.com/mapacho314/VIE.wiki.git")
    assert limpio == "https://github.com/mapacho314/VIE.wiki.git"
    assert usuario == "x-access-token"
    assert clave == "secreto"
    limpio, usuario, clave = modulo._sin_credenciales("https://usuario:p@ss@github.com/a@v2")
    assert limpio == "https://github.com/a@v2"
    assert usuario == "usuario"
    assert clave == "p@ss"
    assert modulo._sin_credenciales("https://github.com/a@v2") == ("https://github.com/a@v2", None, None)
    with pytest.raises(RuntimeError, match="URL con esquema"):
        modulo._sin_credenciales("repo.wiki.git")
    with pytest.raises(RuntimeError, match="URL con esquema"):
        modulo._sin_credenciales("git@github.com:mapacho314/VIE.wiki.git")
    with pytest.raises(RuntimeError, match="no soportado"):
        modulo._sin_credenciales("ssh://git@github.com/mapacho314/VIE.wiki.git")
    with pytest.raises(RuntimeError, match="usa https://"):
        modulo._sin_credenciales("http://github.com/mapacho314/VIE.wiki.git")
    with pytest.raises(RuntimeError, match="usuario sin clave"):
        modulo._sin_credenciales("https://TOKEN@github.com/mapacho314/VIE.wiki.git")
    with pytest.raises(RuntimeError, match="clave sin usuario"):
        modulo._sin_credenciales("https://:TOKEN@github.com/mapacho314/VIE.wiki.git")
    with pytest.raises(RuntimeError, match="usuario del remoto"):
        modulo._sin_credenciales("https://%22%24%28id%29:TOKEN@github.com/mapacho314/VIE.wiki.git")
    with pytest.raises(RuntimeError, match="usuario sin clave"):
        modulo._sin_credenciales("https://otro@github.com/mapacho314/VIE.wiki.git?token=SECRETO")
    with pytest.raises(RuntimeError, match="token en la URL está vacío"):
        modulo._sin_credenciales("https://github.com/mapacho314/VIE.wiki.git?token=")
    with pytest.raises(RuntimeError, match="file:// no admite credenciales"):
        modulo._sin_credenciales("file:///tmp/repo.git?token=SECRETO")
    assert modulo._sin_credenciales("https://github.com/a/b#frag") == ("https://github.com/a/b", None, None)
    limpio, usuario, clave = modulo._sin_credenciales("https://github.com/mapacho314/VIE.wiki.git?token=secreto&x=1")
    assert limpio == "https://github.com/mapacho314/VIE.wiki.git?x=1"
    assert usuario is None
    assert clave == "secreto"


def test_aplicar_espejo_rechaza_colision_por_mayusculas(tmp_path, monkeypatch):
    origen = tmp_path / "origen"
    origen.mkdir()
    archivo = origen / "Home.md"
    archivo.write_text("# VIE\n", encoding="utf-8")
    clone = tmp_path / "clone"
    clone.mkdir()
    (clone / "home.md").write_text("# Otro\n", encoding="utf-8")
    modulo = _cargar_sync_wiki()
    with pytest.raises(RuntimeError, match="mayúsculas"):
        modulo._aplicar_espejo(clone, [archivo])

    class EntradaFalsa:
        def __init__(self, nombre):
            self.name = nombre

        def is_symlink(self):
            return False

    clone_wiki = tmp_path / "clone_wiki"
    clone_wiki.mkdir()
    original = Path.iterdir
    monkeypatch.setattr(
        Path,
        "iterdir",
        lambda self: iter([EntradaFalsa("Guia.md"), EntradaFalsa("guia.md")]) if self == clone_wiki else original(self),
    )
    with pytest.raises(RuntimeError, match="entradas que solo difieren"):
        modulo._aplicar_espejo(clone_wiki, [archivo])


def test_sync_wiki_rechaza_credenciales_en_url_y_token_distintos(tmp_path, monkeypatch):
    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "Home.md").write_text("# VIE\n", encoding="utf-8")
    monkeypatch.setenv("VIE_WIKI_TOKEN", "token-env")
    modulo = _cargar_sync_wiki()
    with pytest.raises(RuntimeError, match="VIE_WIKI_TOKEN"):
        modulo.sync(origen, "https://usuario:token-url@github.com/a/b.wiki.git", "master", "msg")


def test_sync_wiki_rechaza_mensaje_con_control(tmp_path):
    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "Home.md").write_text("# VIE\n", encoding="utf-8")
    modulo = _cargar_sync_wiki()
    with pytest.raises(RuntimeError, match="caracteres de control"):
        modulo.sync(origen, (tmp_path / "remoto.git").as_uri(), "master", "mensaje\x00invalido")


def test_aplicar_espejo_elimina_symlink_de_la_wiki(tmp_path, monkeypatch):
    origen = tmp_path / "origen"
    origen.mkdir()
    archivo = origen / "Home.md"
    archivo.write_text("# VIE\n", encoding="utf-8")
    clone = tmp_path / "clone"
    clone.mkdir()
    (clone / "Home.md").write_text("# Viejo\n", encoding="utf-8")
    enlace = clone / "enlace.md"
    enlace.write_text("# Enlace\n", encoding="utf-8")
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda self: self == enlace or original(self))
    modulo = _cargar_sync_wiki()
    eliminados = modulo._aplicar_espejo(clone, [archivo])
    assert "enlace.md" in eliminados
    assert not enlace.exists()


def test_entorno_git_conserva_config_por_entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.sshCommand")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "ssh")
    monkeypatch.setenv("VIE_WIKI_TOKEN", "no-debe-heredarse")
    monkeypatch.setenv("GIT_ASKPASS", "/askpass-heredado")
    monkeypatch.setenv("LC_ALL", "es_ES.UTF-8")
    modulo = _cargar_sync_wiki()
    assert modulo._entorno_base()["LC_ALL"] == "C"
    assert modulo._entorno_base()["LC_MESSAGES"] == "C"
    entorno = modulo._entorno_git(tmp_path, "usuario", "secreto")
    assert entorno["GIT_CONFIG_COUNT"] == "2"
    assert entorno["GIT_CONFIG_KEY_0"] == "core.sshCommand"
    assert entorno["GIT_CONFIG_KEY_1"] == "credential.helper"
    assert entorno["GIT_CONFIG_VALUE_1"] == ""
    assert entorno["VIE_WIKI_ASKPASS_TOKEN"] == "secreto"
    assert "VIE_WIKI_TOKEN" not in entorno
    askpass = Path(entorno["GIT_ASKPASS"])
    assert "secreto" not in askpass.read_text(encoding="utf-8")
    assert "VIE_WIKI_ASKPASS_TOKEN" in askpass.read_text(encoding="utf-8")
    sin_token = modulo._entorno_git(tmp_path, "usuario", None)
    assert sin_token["GIT_TERMINAL_PROMPT"] == "0"
    assert "VIE_WIKI_TOKEN" not in sin_token
    assert "VIE_WIKI_ASKPASS_TOKEN" not in sin_token
    assert "GIT_ASKPASS" in sin_token
    assert "exit 1" in Path(sin_token["GIT_ASKPASS"]).read_text(encoding="utf-8")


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


def _publicar(origen: Path, remoto: str, *extra: str):
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "sync_wiki.py"), "--source", str(origen), "--remote", remoto, *extra],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _repo_wiki_inicial(tmp_path: Path) -> Path:
    remoto = tmp_path / "remoto.git"
    _git("init", "--bare", "--initial-branch=master", str(remoto))
    semilla = tmp_path / "semilla"
    _git("clone", remoto.as_uri(), str(semilla))
    _git("config", "core.autocrlf", "false", cwd=semilla)
    _git("config", "user.name", "Prueba", cwd=semilla)
    _git("config", "user.email", "prueba@example.com", cwd=semilla)
    (semilla / "Home.md").write_text("# VIE\n\nContenido viejo.\n", encoding="utf-8")
    _git("add", "Home.md", cwd=semilla)
    _git("commit", "-m", "wiki inicial", cwd=semilla)
    _git("push", "origin", "HEAD:master", cwd=semilla)
    return remoto


def test_sync_wiki_espeja_actualiza_y_elimina(tmp_path):
    remoto = _repo_wiki_inicial(tmp_path)

    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "Home.md").write_text("# VIE\n\nContenido nuevo.\n", encoding="utf-8")
    os.utime(origen / "Home.md", (946684800, 946684800))
    (origen / "guarda.md").write_text("# Guarda\n\nPágina nueva.\n", encoding="utf-8")

    r = _publicar(origen, remoto.as_uri())
    assert r.returncode == 0, r.stderr or r.stdout
    _git("clone", remoto.as_uri(), str(tmp_path / "lectura"))
    lectura = tmp_path / "lectura"
    _git("config", "core.autocrlf", "false", cwd=lectura)
    assert (lectura / "Home.md").read_text(encoding="utf-8").strip() == "# VIE\n\nContenido nuevo."
    assert (lectura / "guarda.md").read_text(encoding="utf-8").strip() == "# Guarda\n\nPágina nueva."

    r = _publicar(origen, remoto.as_uri())
    assert r.returncode == 0, r.stderr or r.stdout
    assert "Wiki sin cambios" in r.stdout

    (origen / "guarda.md").unlink()
    r = _publicar(origen, remoto.as_uri())
    assert r.returncode == 0, r.stderr or r.stdout
    _git("pull", "origin", "master", cwd=lectura)
    assert not (lectura / "guarda.md").exists()
    assert "Elimina de la wiki entradas ausentes en docs/wiki: guarda.md" in _git("log", "-1", "--format=%B", cwd=lectura)


def test_sync_wiki_rechaza_enlaces_simbolicos(tmp_path, monkeypatch):
    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "Home.md").write_text("# VIE\n", encoding="utf-8")
    (origen / "enlace.md").write_text("# Enlace\n", encoding="utf-8")
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda self: self.name == "enlace.md" or original(self))
    modulo = _cargar_sync_wiki()
    with pytest.raises(RuntimeError, match="enlaces simbólicos"):
        modulo.sync(origen, str(tmp_path / "remoto.git"), "master", "msg")


def test_sync_wiki_rechaza_subdirectorios(tmp_path):
    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "Home.md").write_text("# VIE\n", encoding="utf-8")
    (origen / "sub").mkdir()

    r = _publicar(origen, (tmp_path / "remoto.git").as_uri())
    assert r.returncode != 0
    assert "subdirectorios" in r.stderr
    assert "sub" in r.stderr


def test_sync_wiki_diagnostica_rama_inexistente_y_fallo_de_acceso(tmp_path):
    remoto = _repo_wiki_inicial(tmp_path)
    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "Home.md").write_text("# VIE\n", encoding="utf-8")

    r = _publicar(origen, remoto.as_uri(), "--branch", "rama-que-no-existe")
    assert r.returncode != 0
    assert "no existe" in r.stderr

    r = _publicar(origen, remoto.as_uri(), "--branch=--upload-pack=malo")
    assert r.returncode != 0
    assert "Nombre de rama inválido" in r.stderr

    r = _publicar(origen, remoto.as_uri(), "--branch=foo..bar")
    assert r.returncode != 0
    assert "Nombre de rama inválido" in r.stderr

    r = _publicar(origen, remoto.as_uri(), "--branch=feature*")
    assert r.returncode != 0
    assert "caracteres glob" in r.stderr

    r = _publicar(origen, (tmp_path / "no-existe.git").as_uri())
    assert r.returncode != 0
    assert "No se pudo acceder" in r.stderr


def test_sync_wiki_lista_archivos_eliminados_en_subdirectorios(tmp_path):
    remoto = _repo_wiki_inicial(tmp_path)
    manual = tmp_path / "manual"
    _git("clone", remoto.as_uri(), str(manual))
    _git("config", "core.autocrlf", "false", cwd=manual)
    _git("config", "user.name", "Prueba", cwd=manual)
    _git("config", "user.email", "prueba@example.com", cwd=manual)
    (manual / "viejo").mkdir()
    (manual / "viejo" / "sub.md").write_text("# Viejo\n", encoding="utf-8")
    _git("add", "viejo", cwd=manual)
    _git("commit", "-m", "página manual", cwd=manual)
    _git("push", "origin", "HEAD:master", cwd=manual)

    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "Home.md").write_text("# VIE\n\nContenido nuevo.\n", encoding="utf-8")

    r = _publicar(origen, remoto.as_uri())
    assert r.returncode == 0, r.stderr or r.stdout
    _git("clone", remoto.as_uri(), str(tmp_path / "lectura2"))
    lectura = tmp_path / "lectura2"
    _git("config", "core.autocrlf", "false", cwd=lectura)
    assert not (lectura / "viejo").exists()
    mensaje = _git("log", "-1", "--format=%B", cwd=lectura)
    assert "viejo/sub.md" in mensaje


def test_sync_wiki_no_sobrescribe_cambios_concurrentes(tmp_path, monkeypatch):
    remoto = _repo_wiki_inicial(tmp_path)
    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "Home.md").write_text("# VIE\n\nContenido nuevo.\n", encoding="utf-8")

    modulo = _cargar_sync_wiki()
    original = modulo._run
    carrera = {"hecha": False}

    def run_con_carrera(cmd, cwd=None, env=None):
        if cmd[:2] == ["git", "push"] and not carrera["hecha"]:
            carrera["hecha"] = True
            manual = tmp_path / "manual2"
            _git("clone", remoto.as_uri(), str(manual))
            _git("config", "core.autocrlf", "false", cwd=manual)
            _git("config", "user.name", "Otra", cwd=manual)
            _git("config", "user.email", "otra@example.com", cwd=manual)
            (manual / "Home.md").write_text("# VIE\n\nCambio concurrente.\n", encoding="utf-8")
            (manual / "manual.md").write_text("# Manual\n", encoding="utf-8")
            _git("add", "-A", cwd=manual)
            _git("commit", "-m", "cambio concurrente", cwd=manual)
            _git("push", "origin", "HEAD:master", cwd=manual)
        return original(cmd, cwd=cwd, env=env)

    monkeypatch.setattr(modulo, "_run", run_con_carrera)
    with pytest.raises(RuntimeError, match="cambió durante la sincronización"):
        modulo.sync(origen, remoto.as_uri(), "master", "docs(wiki): prueba")
    assert carrera["hecha"]

    _git("clone", remoto.as_uri(), str(tmp_path / "lectura3"))
    lectura = tmp_path / "lectura3"
    _git("config", "core.autocrlf", "false", cwd=lectura)
    assert (lectura / "Home.md").read_text(encoding="utf-8").strip() == "# VIE\n\nCambio concurrente."
    assert (lectura / "manual.md").exists()


def test_sync_wiki_reintenta_push_rechazado_sin_cambios_en_arbol(tmp_path, monkeypatch):
    remoto = _repo_wiki_inicial(tmp_path)
    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "Home.md").write_text("# VIE\n\nContenido nuevo.\n", encoding="utf-8")

    modulo = _cargar_sync_wiki()
    original = modulo._run
    carrera = {"hecha": False}

    def run_con_carrera(cmd, cwd=None, env=None):
        if cmd[:2] == ["git", "push"] and not carrera["hecha"]:
            carrera["hecha"] = True
            manual = tmp_path / "manual3"
            _git("clone", remoto.as_uri(), str(manual))
            _git("config", "core.autocrlf", "false", cwd=manual)
            _git("config", "user.name", "Otra", cwd=manual)
            _git("config", "user.email", "otra@example.com", cwd=manual)
            _git("commit", "--allow-empty", "-m", "carrera sin cambios", cwd=manual)
            _git("push", "origin", "HEAD:master", cwd=manual)
        return original(cmd, cwd=cwd, env=env)

    monkeypatch.setattr(modulo, "_run", run_con_carrera)
    assert modulo.sync(origen, remoto.as_uri(), "master", "docs(wiki): prueba") is True
    assert carrera["hecha"]
    assert modulo.sync(origen, remoto.as_uri(), "master", "docs(wiki): prueba") is False

    _git("clone", remoto.as_uri(), str(tmp_path / "lectura4"))
    lectura = tmp_path / "lectura4"
    _git("config", "core.autocrlf", "false", cwd=lectura)
    assert (lectura / "Home.md").read_text(encoding="utf-8").strip() == "# VIE\n\nContenido nuevo."
