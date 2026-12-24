"""Estáticos a prueba de cachés: URLs versionadas por contenido (?v=hash) y
Cache-Control explícito, para que ningún navegador (ni celular) quede con JS viejo."""
import base64
import hashlib
import re

from conftest import login


def test_estaticos_con_cache_control(client):
    r = client.get("/static/js/piscina.js")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "public, max-age=86400"


def test_estaticos_versionados_son_inmutables(client):
    r = client.get("/static/js/piscina.js?v=abcdef0123")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "public, max-age=31536000, immutable"


def test_parametro_de_otra_clave_no_recibe_cache_inmutable(client):
    for query in ("av=abcdef0123", "dev=2", "v=nohex", "v=", "v=123456789"):
        r = client.get(f"/static/js/piscina.js?{query}")
        assert r.status_code == 200
        assert r.headers["cache-control"] == "public, max-age=86400", query


def test_paginas_con_urls_versionadas(client):
    """Las plantillas referencian JS/CSS con ?v=<hash>: cambia el archivo, cambia la URL."""
    page = client.get("/login").text
    assert "style.css?v=" in page
    assert "app.js?v=" in page
    assert 'href="/static/style.css"' not in page

    login(client, "admin1")
    page = client.get("/admin/cuentas").text
    assert "admin.js?v=" in page


def test_librerias_qr_locales_se_sirven_con_la_version_fijada(client):
    esperadas = {
        "/static/js/vendor/html5-qrcode.min.js": (
            "c9d8RFSL+u3exBOJ4Yp3HUJXS4znl9f+z66d1y54ig+ea249SpqR+w1wyvXz/lk+"
        ),
        "/static/js/vendor/jsQR.js": (
            "b5Ya4Bq3qCyz39m2ISh+4DxjAIljdeFwK/BsXLuj9gugaNwAcj/ia15fxNZL9Nlx"
        ),
    }
    for ruta, sri in esperadas.items():
        r = client.get(ruta)
        assert r.status_code == 200
        assert "javascript" in r.headers["content-type"]
        digest = base64.b64encode(hashlib.sha384(r.content).digest()).decode()
        assert digest == sri


def test_paginas_exponen_qr_locales_versionados_sin_cdn(client):
    login(client, "guarda1")
    for ruta in ("/guarda", "/guarda/paquetes"):
        page = client.get(ruta).text
        assert re.search(
            r'<meta name="vie-html5-qrcode" content="/static/js/vendor/html5-qrcode\.min\.js\?v=[0-9a-f]{10}">',
            page,
        )
        assert re.search(
            r'<meta name="vie-jsqr" content="/static/js/vendor/jsQR\.js\?v=[0-9a-f]{10}">',
            page,
        )
        assert "cdn.jsdelivr.net" not in page
        assert "/static/js/recursos_estaticos.js?v=" in page
    login(client, "residente1")
    assert 'name="vie-jsqr"' in client.get("/residente").text
    client.cookies.clear()
    publica = client.get("/login").text
    assert 'name="vie-html5-qrcode"' not in publica
    assert 'name="vie-jsqr"' not in publica
    metas = open("app/templates/_recursos_qr.html", encoding="utf-8").read()
    assert "/static/js/vendor/html5-qrcode.min.js" in metas
    assert "/static/js/vendor/jsQR.js" in metas
    for archivo in (
        "app/static/js/identificacion.js",
        "app/static/js/porteria.js",
    ):
        fuente = open(archivo, encoding="utf-8").read()
        assert "cdn.jsdelivr.net" not in fuente
        assert "/static/js/vendor/" not in fuente
        assert "RecursoEstatico" in fuente
        assert "integrity" not in fuente
        assert "crossOrigin" not in fuente
    comun = open("app/static/js/recursos_estaticos.js", encoding="utf-8").read()
    assert "function urlMeta" in comun
    assert "urlMeta" in comun
    assert "getAttribute" in comun
