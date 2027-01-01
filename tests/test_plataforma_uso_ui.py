"""UI del dashboard de uso del asistente en /plataforma (#265)."""

import json
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.auth import hash_password
from app.database import SessionLocal
from app.i18n import IDIOMAS
from app.main import app
from app.models import CODIGO_PLATAFORMA, ROLE_SUPERADMIN, User
from conftest import login

RAIZ = Path(__file__).resolve().parents[1]
JS_USO = RAIZ / "app" / "static" / "js" / "asistente_uso.js"
JS_SUSCRIPCION = RAIZ / "app" / "static" / "js" / "suscripcion_plataforma.js"
CSS = RAIZ / "app" / "static" / "style.css"
PLANTILLA = RAIZ / "app" / "templates" / "plataforma.html"
PATRON_CLAVE_USO = re.compile(r"(plataforma\.uso_[A-Za-z0-9_]+)")


def _catalogos() -> dict[str, dict[str, str]]:
    return {
        idioma: json.loads((RAIZ / "app" / "i18n" / f"{idioma}.json").read_text(encoding="utf-8"))
        for idioma in IDIOMAS
    }


def _marcadores(texto: str) -> set[str]:
    return set(re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", texto))


@pytest.fixture
def cliente_superadmin():
    sufijo = uuid4().hex[:8]
    username = f"jefeuso{sufijo}"
    with SessionLocal() as db:
        cuenta = User(
            username=username,
            password_hash=hash_password("claveSuper1"),
            nombres="Súper",
            apellidos="Uso",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add(cuenta)
        db.commit()
        usuario_id = cuenta.id
    cliente = TestClient(app)
    try:
        login(cliente, username, password="claveSuper1", conjunto=CODIGO_PLATAFORMA)
        cliente.username_superadmin_uso = username
        yield cliente
    finally:
        with SessionLocal() as db:
            db.query(User).filter(User.id == usuario_id).delete()
            db.commit()


def test_tarjeta_uso_en_plataforma_plegada_y_ordenada(cliente_superadmin):
    panel = cliente_superadmin.get("/plataforma").text
    assert 'id="asistente-config"' in panel
    assert 'id="asistente-uso"' in panel
    assert (
        panel.index('id="catalogo-organizaciones"')
        < panel.index('id="asistente-config"')
        < panel.index('id="asistente-uso"')
    )

    etiqueta = re.search(r'<details[^>]*id="asistente-uso"[^>]*>', panel).group(0)
    assert " open" not in etiqueta

    assert 'id="asistente-uso-limites-dialogo"' in panel
    assert 'aria-modal="true"' not in panel
    assert 'aria-labelledby="asistente-uso-limites-titulo"' in panel
    assert 'id="asistente-uso-actualizado"' not in panel
    assert '<progress' in panel
    assert 'role="status"' in panel
    assert 'role="alert"' in panel
    assert 'scope="col"' in panel
    assert 'class="tabla-cartas' in panel
    assert 'id="asistente-uso-token-nuevo" hidden' in panel
    assert "asistente_uso.js?v=" in panel


class _HtmlSinInline(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts_inline = 0
        self.eventos_inline = []

    def handle_starttag(self, tag, attrs):
        atributos = dict(attrs)
        if tag.lower() == "script" and not atributos.get("src"):
            self.scripts_inline += 1
        for nombre, _valor in attrs:
            if nombre.lower().startswith("on"):
                self.eventos_inline.append(f"{tag}:{nombre}")


def test_plantilla_uso_respeta_csp_sin_estilos_ni_scripts_inline(cliente_superadmin):
    panel = cliente_superadmin.get("/plataforma").text
    assert "style=" not in panel
    parser = _HtmlSinInline()
    parser.feed(panel)
    assert parser.scripts_inline == 0
    assert not parser.eventos_inline


def test_ids_del_dashboard_existen_en_la_plantilla(cliente_superadmin):
    js = JS_USO.read_text(encoding="utf-8")
    panel = cliente_superadmin.get("/plataforma").text
    ids = set(re.findall(r'getElementById\("([^"]+)"\)', js))
    assert ids
    faltantes = sorted(ident for ident in ids if f'id="{ident}"' not in panel)
    assert not faltantes, "IDs usados por asistente_uso.js sin nodo en la plantilla: " + ", ".join(faltantes)


def test_claves_de_uso_existen_en_los_cuatro_catalogos():
    catalogos = _catalogos()
    js = JS_USO.read_text(encoding="utf-8")
    plantilla = PLANTILLA.read_text(encoding="utf-8")
    claves = set(PATRON_CLAVE_USO.findall(plantilla)) | set(PATRON_CLAVE_USO.findall(js))
    assert claves, "no se encontraron claves plataforma.uso_*"
    faltantes = []
    for clave in sorted(claves):
        for idioma, catalogo in catalogos.items():
            valor = catalogo.get(clave)
            if not valor:
                faltantes.append(f"{idioma}:{clave}")
                continue
            if _marcadores(valor) != _marcadores(catalogos["es"].get(clave, "")):
                faltantes.append(f"{idioma}:{clave} (marcadores)")
    assert not faltantes, "Claves incompletas o con marcadores distintos: " + ", ".join(faltantes)


def test_catalogo_uso_sin_claves_sin_uso():
    catalogo = _catalogos()["es"]
    js = JS_USO.read_text(encoding="utf-8")
    plantilla = PLANTILLA.read_text(encoding="utf-8")
    sin_uso = sorted(
        clave
        for clave in catalogo
        if clave.startswith("plataforma.uso_") and clave not in js and clave not in plantilla
    )
    assert not sin_uso, "Claves de uso sin referencia en plantilla/JS: " + ", ".join(sin_uso)


def test_catalogo_uso_sin_claves_huerfanas_entre_idiomas():
    catalogos = _catalogos()
    conjuntos = [
        {clave for clave in catalogo if clave.startswith("plataforma.uso_")}
        for catalogo in catalogos.values()
    ]
    assert all(conjunto == conjuntos[0] for conjunto in conjuntos[1:])
    assert len(conjuntos[0]) > 100


def test_curl_de_ejemplo_no_expone_el_token_real():
    for idioma, catalogo in _catalogos().items():
        assert "<tu-token>" in catalogo["plataforma.uso_curl_comando"], idioma


@pytest.mark.parametrize(
    "codigo, texto",
    [
        ("es", "Uso y presupuesto del asistente"),
        ("en", "Assistant usage and budget"),
        ("pt", "Uso e orçamento do assistente"),
    ],
)
def test_tarjeta_uso_traducida(cliente_superadmin, codigo, texto):
    cliente_superadmin.cookies.set("vie_idioma", codigo)
    panel = cliente_superadmin.get("/plataforma").text
    assert texto in panel


def test_js_uso_usa_dom_seguro_y_no_guarda_secretos():
    js = JS_USO.read_text(encoding="utf-8")
    assert "innerHTML" not in js
    assert "localStorage" not in js
    assert "sessionStorage" not in js
    assert "document.cookie" not in js
    assert "Authorization" not in js
    assert "Bearer" not in js
    assert "eval(" not in js
    assert "createElementNS" in js and "textContent" in js and "createElement" in js
    assert "showModal" in js
    assert "versionesUso = new Map()" in js
    assert "dataset.version" not in js
    for ruta in ("/resumen?", "/usuarios?", "/presupuesto", "/export-token", "/export-token/estado", "/exportar?"):
        assert ruta in js, ruta


@pytest.mark.skipif(shutil.which("bun") is None, reason="bun no está instalado")
def test_sintaxis_js_del_dashboard():
    r = subprocess.run(
        ["bun", "check", "--no-script", "--no-follow-imports", str(JS_USO)],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, f"Error de sintaxis en {JS_USO}:\n{r.stdout}{r.stderr}"


def _indices_eje_serie_uso(totales):
    script = """
global.window = {};
global.document = {getElementById: () => null};
const {indicesEjeSerieUso} = require("./app/static/js/asistente_uso.js");
const totales = %s;
const salida = {};
for (const total of totales) {
  salida[total] = indicesEjeSerieUso(total, 262 / total);
}
process.stdout.write(JSON.stringify(salida));
""" % json.dumps(totales)
    r = subprocess.run(
        ["bun", "-e", script],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(r.stdout)


@pytest.mark.skipif(shutil.which("bun") is None, reason="bun no está instalado")
def test_eje_serie_uso_selecciona_ticks_sin_solape():
    totales = [1, 2, 7, 9, 10, 13, 14, 24, 30, 52, 53, 60, 61, 90, 365]
    datos = _indices_eje_serie_uso(totales)
    for total in totales:
        indices = datos[str(total)]
        assert indices == sorted(set(indices)), (total, indices)
        assert indices[0] == 0 and indices[-1] == total - 1
        hueco = 262 / total
        centros = [29 + hueco * indice + hueco / 2 for indice in indices]
        for izquierdo, derecho in zip(centros, centros[1:]):
            assert derecho - izquierdo >= 58 - 1e-9, (total, indices)
        for centro in centros:
            assert centro - 25.85 >= 0, (total, centro)
            assert centro + 25.85 <= 320, (total, centro)
    # El patrón anterior de 24 días dejaba etiquetas a menos de 58 unidades.
    assert len(datos["24"]) < 24


def test_panel_pagos_manuales_accesible_y_sin_prompt_ni_confirm(cliente_superadmin):
    panel = cliente_superadmin.get("/plataforma").text
    assert 'id="pagos-manuales"' in panel
    assert 'aria-labelledby="pagos-manuales-titulo"' in panel
    assert 'id="dialogo-activar-pago-manual"' in panel
    assert 'id="dialogo-descartar-solicitud"' in panel
    assert panel.count('aria-modal="true"') == 0
    assert 'aria-describedby="dialogo-activar-pago-manual-resumen"' in panel
    assert 'role="alert"' in panel
    assert 'role="status"' in panel
    assert 'scope="col"' in panel
    dialogo_activar = panel.split('id="dialogo-activar-pago-manual"', 1)[1].split("</dialog>", 1)[0]
    assert 'name="referencia"' in dialogo_activar
    assert "maxlength=" not in dialogo_activar

    js = JS_SUSCRIPCION.read_text(encoding="utf-8")
    assert "prompt(" not in js
    assert "confirm(" not in js
    assert "alert(" not in js
    assert "innerHTML" not in js
    assert "showModal" in js
    assert "textContent" in js
    assert "dataset.precio" in js


def test_ids_de_suscripcion_existen_en_la_plantilla(cliente_superadmin):
    js = JS_SUSCRIPCION.read_text(encoding="utf-8")
    panel = cliente_superadmin.get("/plataforma").text
    ids = set(re.findall(r'getElementById\("([^"]+)"\)', js))
    assert ids
    faltantes = sorted(ident for ident in ids if f'id="{ident}"' not in panel)
    assert not faltantes, "IDs usados por suscripcion_plataforma.js sin nodo: " + ", ".join(faltantes)


def test_campos_alineados_en_plan_y_dialogo_con_regla_acotada(cliente_superadmin):
    panel = cliente_superadmin.get("/plataforma").text
    formulario = panel.split('id="suscripciones-config-form"', 1)[1].split("</form>", 1)[0]
    assert formulario.count('class="row campos-alineados"') == 2
    dialogo = panel.split('id="dialogo-activar-pago-manual"', 1)[1].split("</dialog>", 1)[0]
    assert 'class="row campos-alineados"' in dialogo
    assert 'data-max-referencia="500"' in dialogo

    css = CSS.read_text(encoding="utf-8")
    assert ".row.campos-alineados { align-items: flex-end; }" in css
    assert ".row.campos-alineados > label {" in css
    assert "@media (max-width: 560px) {" in css
    assert ".row { display: flex; gap: 0.6rem; flex-wrap: wrap; align-items: center; }" in css


@pytest.mark.skipif(shutil.which("bun") is None, reason="bun no está instalado")
def test_sintaxis_js_de_suscripciones():
    r = subprocess.run(
        ["bun", "check", "--no-script", "--no-follow-imports", str(JS_SUSCRIPCION)],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, f"Error de sintaxis en {JS_SUSCRIPCION}:\n{r.stdout}{r.stderr}"
