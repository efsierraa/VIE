"""Medición con Google Tag Manager solo en páginas públicas anónimas (#381)."""
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit

import pytest
from conftest import login


class _Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "script":
            self.scripts.append(dict(attrs))


def _scripts(html: str) -> list[dict]:
    parser = _Scripts()
    parser.feed(html)
    return parser.scripts


def _nonce_csp(resp) -> str:
    csp = resp.headers["content-security-policy"]
    coincidencia = re.search(r"script-src 'nonce-([^']+)' 'strict-dynamic'", csp)
    assert coincidencia, csp
    return coincidencia.group(1)


def _assert_medicion(resp):
    assert resp.status_code == 200
    html = resp.text
    assert "medicion.js?v=" in html
    assert "data-medicion-aviso" in html
    assert "data-medicion-preferencias" in html
    nonce = _nonce_csp(resp)
    csp = resp.headers["content-security-policy"]
    origenes = [
        token
        for directiva in csp.split(";")
        for token in directiva.split()
        if token.startswith("https://")
    ]
    assert any(urlsplit(token).hostname == "www.googletagmanager.com" for token in origenes)
    assert "'unsafe-inline'" not in csp
    assert "'unsafe-eval'" not in csp
    assert 'data-gtm-contenedor="GTM-M8SMKDRH"' in html
    assert 'data-medicion-cookie="vie_medicion"' in html
    scripts = _scripts(html)
    assert scripts, "la página no tiene scripts"
    for script in scripts:
        assert script.get("nonce") == nonce, script
        assert script.get("src"), f"script inline inesperado: {script}"
    return html


def _assert_sin_medicion(resp, status_code=200):
    assert resp.status_code == status_code
    assert "medicion.js" not in resp.text
    assert "data-medicion-aviso" not in resp.text
    csp = resp.headers["content-security-policy"]
    assert "script-src 'self'" in csp
    assert "googletagmanager" not in csp
    assert 'nonce="' not in resp.text


@pytest.mark.parametrize("ruta", ["/", "/suscribirse", "/acerca", "/condiciones"])
def test_paginas_publicas_anonimas_cargan_medicion_con_nonce(client, ruta):
    _assert_medicion(client.get(ruta))


def test_medicion_presente_en_error_de_suscripcion(client):
    r = client.post("/suscribirse", data={})
    assert r.status_code == 403
    html = r.text
    assert "medicion.js?v=" in html
    assert "data-medicion-aviso" in html
    _nonce_csp(r)


def test_login_no_carga_medicion(client):
    _assert_sin_medicion(client.get("/login"))


def test_pagina_con_token_no_carga_medicion(client):
    r = client.get("/suscripcion/estado/token-inexistente")
    assert r.status_code in (200, 404)
    assert "medicion.js" not in r.text
    assert "googletagmanager" not in r.headers["content-security-policy"]


def test_usuario_autenticado_no_carga_medicion(client):
    login(client, "admin1")
    for ruta in ("/acerca", "/condiciones"):
        _assert_sin_medicion(client.get(ruta))


def test_condiciones_explica_la_medicion(client):
    html = client.get("/condiciones").text
    assert 'id="medicion"' in html
    assert "GTM-M8SMKDRH" in html
    assert "No enviamos a Google datos de residentes" in html


def test_banner_traducido_cuando_cambia_el_idioma(client):
    client.cookies.set("vie_idioma", "en")
    try:
        html = client.get("/").text
        assert "Visit measurement" in html
        assert "Accept measurement" in html
        assert "No enviamos datos de residentes" not in html
    finally:
        client.cookies.delete("vie_idioma")
