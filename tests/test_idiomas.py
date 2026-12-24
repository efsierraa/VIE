"""Catálogos multilingües y preferencia de idioma de la interfaz."""
import json
import re
from pathlib import Path

import pytest
from conftest import login
from markupsafe import escape

from app import i18n
from app.database import SessionLocal
from app.models import VISITOR_ROLES, User, etiqueta_rol_visitante
from app.i18n import html_catalogo


RAIZ = Path(__file__).resolve().parents[1]


def _catalogos():
    return {
        idioma: json.loads((RAIZ / "app" / "i18n" / f"{idioma}.json").read_text(encoding="utf-8"))
        for idioma in i18n.IDIOMAS
    }


def _marcadores(texto: str) -> set[str]:
    return set(re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", texto))


def test_catalogos_tienen_las_mismas_claves_y_marcadores():
    datos = _catalogos()
    referencia = datos["es"]
    for idioma, catalogo in datos.items():
        assert catalogo.keys() == referencia.keys()
        for clave, valor in referencia.items():
            assert isinstance(valor, str) and valor.strip(), f"es: {clave}"
            assert isinstance(catalogo[clave], str) and catalogo[clave].strip(), f"{idioma}: {clave}"
            assert _marcadores(catalogo[clave]) == _marcadores(valor), f"{idioma}: {clave}"
    i18n.validar_catalogos(datos)


def test_catalogos_incluyen_canada_pid_y_zonas_curadas():
    datos = _catalogos()
    nombres_ca = {"es": "Canadá", "en": "Canada", "pt": "Canadá", "fr": "Canada"}
    claves_nuevas = (
        "pais.CA.nombre",
        "pais.CA.placeholder_celular",
        "pais.CA.ayuda_whatsapp",
        "pais.CA.texto_movil_whatsapp",
        "pais.CA.documento_principal",
        "pais.CA.autoridad_documento",
        "pais.CA.texto_reclamo_documento",
        "pais.CA.texto_cotejo_nombre",
        "pais.CA.texto_cotejo_nombre_apellidos",
        "doc.tipo.PID",
        "doc.etiqueta.PID",
        "error.doc.pid_formato",
        "js.id.pista_pid",
        "js.id.ayuda_manual_pid",
        "js.id.foto_pid",
        "js.id.foto_pid_ayuda",
        "zona.lugar.America/Toronto",
        "zona.lugar.America/Vancouver",
        "zona.lugar.America/Edmonton",
        "zona.lugar.America/Winnipeg",
        "zona.lugar.America/Regina",
        "zona.lugar.America/Whitehorse",
        "zona.lugar.America/Yellowknife",
        "zona.lugar.America/Iqaluit",
        "zona.lugar.America/Moncton",
        "zona.lugar.America/Halifax",
        "zona.lugar.America/St_Johns",
        "zona.lugar.America/Goose_Bay",
        "zona.lugar.America/Cambridge_Bay",
        "zona.lugar.America/Rankin_Inlet",
    )
    for idioma in i18n.IDIOMAS:
        catalogo = datos[idioma]
        assert catalogo["pais.CA.nombre"] == nombres_ca[idioma]
        for clave in claves_nuevas:
            assert catalogo[clave].strip(), f"{idioma}: {clave}"


def test_catalogo_incompleto_falla():
    datos = _catalogos()
    faltante = next(iter(datos["es"]))
    del datos["en"][faltante]
    with pytest.raises(ValueError, match="faltan claves"):
        i18n.validar_catalogos(datos)


def test_idioma_de_scope_concatena_cabeceras_cookie():
    scope = {
        "headers": [
            (b"cookie", b"otra=1"),
            (b"cookie", b"vie_idioma=en"),
        ]
    }
    assert i18n.idioma_de_scope(scope) == "en"


def test_indice_es_omite_colisiones_ambiguas():
    i18n.recargar_catalogos()
    indice = i18n._indice_es()
    assert "Salir" not in indice  # base.salir y piscina.salir traducen distinto
    assert "Buscar" in indice


def test_contexto_plantilla_usa_el_idioma_del_contexto():
    anterior = i18n.idioma_contexto_bruto()
    token = i18n.establecer_idioma_contexto("en")
    try:
        contexto = i18n.contexto_plantilla(None)
        assert contexto["idioma"] == "en"
        assert contexto["lang_html"] == "en-US"
        assert contexto["t"]("login.titulo") == "Sign in"
    finally:
        i18n.restaurar_idioma_contexto(token, anterior)


def test_contexto_plantilla_expone_lang_html_para_portugues():
    anterior = i18n.idioma_contexto_bruto()
    token = i18n.establecer_idioma_contexto("pt")
    try:
        contexto = i18n.contexto_plantilla(None)
        assert contexto["idioma"] == "pt"
        assert contexto["lang_html"] == "pt-BR"
        assert contexto["t"]("login.titulo") == "Entrar"
    finally:
        i18n.restaurar_idioma_contexto(token, anterior)


def test_catalogo_sin_es_enumera_todos_los_problemas():
    datos = _catalogos()
    del datos["es"]
    datos["en"]["login.titulo"] = ""
    with pytest.raises(ValueError) as excinfo:
        i18n.validar_catalogos(datos)
    mensaje = str(excinfo.value)
    assert "falta el idioma por defecto 'es'" in mensaje
    assert "falta el catálogo 'es'" in mensaje
    assert "login.titulo" in mensaje and "está vacío" in mensaje


def test_parametros_interpolados_se_escapan_una_vez():
    texto = i18n.t(
        "chip.contexto_paquete",
        referencia='"<script>alert(1)</script>',
        destinatario='"><img src=x onerror=1>',
    )
    escapado = str(escape(texto))
    assert "<script>" not in escapado
    assert "<img" not in escapado
    assert "&lt;script&gt;" in escapado


def test_html_catalogo_permite_solo_marcado_seguro():
    seguro = str(html_catalogo(
        '<strong>Hola</strong> <a class="small" href="/soporte">Soporte</a> '
        '<script>alert(1)</script>'
    ))
    assert "<strong>Hola</strong>" in seguro
    assert '<a href="/soporte" class="small">Soporte</a>' in seguro
    assert "<script>" not in seguro
    malo = str(html_catalogo('<a href="javascript:alert(1)">x</a><img src=x onerror=1>'))
    assert "<a" not in malo
    assert "<img" not in malo
    assert "x" in malo


def test_html_catalogo_con_parametros_escapados_no_duplica_escape():
    valor = str(escape('Conjunto & "Norte" <script>'))
    texto = i18n.t(
        "invitacion.cuenta",
        username=valor,
        conjunto=valor,
        codigo=valor,
    )
    salida = str(html_catalogo(texto))
    assert "Conjunto &amp; &quot;Norte&quot; &lt;script&gt;" in salida
    assert "&amp;amp;" not in salida
    assert "<script>" not in salida


def test_espanol_es_el_idioma_por_defecto(client):
    client.cookies.clear()
    r = client.get("/login")
    assert r.status_code == 200
    assert '<html lang="es" dir="ltr">' in r.text
    assert "Ingresar" in r.text
    selector = _selector_idioma(r.text)
    assert 'action="/idioma"' in selector
    assert 'role="group" aria-label="Idioma"' in selector
    assert 'aria-label="Español (Latinoamérica)" aria-current="true"' in selector
    assert 'aria-label="Inglés (Estados Unidos)"' in selector
    assert 'aria-label="Portugués (Brasil)"' in selector
    assert 'aria-label="Francés (Canadá)"' in selector
    assert re.findall(r'name="idioma" value="([^"]+)"', selector) == ["es", "en", "pt", "fr"]
    assert selector.count('aria-current="true"') == 1
    assert "aria-pressed" not in selector


def test_cookie_invalida_cae_al_espanol(client):
    client.cookies.set("vie_idioma", "de")
    r = client.get("/login")
    assert '<html lang="es" dir="ltr">' in r.text
    client.cookies.clear()


def test_selector_guarda_cookie_y_cambia_pagina(client):
    client.cookies.clear()
    r = client.post("/idioma", data={"idioma": "en", "siguiente": "/login"}, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"
    assert "vie_idioma=en" in r.headers["set-cookie"]

    r = client.get("/login")
    assert r.status_code == 200
    assert '<html lang="en-US" dir="ltr">' in r.text
    assert "Sign in" in r.text
    selector = _selector_idioma(r.text)
    assert 'role="group" aria-label="Language"' in selector
    assert 'aria-label="Spanish (Latin America)"' in selector
    assert 'aria-label="English (United States)" aria-current="true"' in selector
    assert 'aria-label="Portuguese (Brazil)"' in selector
    assert 'aria-label="French (Canada)"' in selector
    assert selector.count('aria-current="true"') == 1
    assert "aria-pressed" not in selector
    assert "/i18n/en.js" in r.text


def test_selector_guarda_cookie_pt_y_declara_html_lang_pt_br(client):
    client.cookies.clear()
    r = client.post("/idioma", data={"idioma": "pt", "siguiente": "/login"}, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"
    assert "vie_idioma=pt" in r.headers["set-cookie"]

    r = client.get("/login")
    assert r.status_code == 200
    assert '<html lang="pt-BR" dir="ltr">' in r.text
    assert "Entrar" in r.text
    selector = _selector_idioma(r.text)
    assert 'role="group" aria-label="Idioma"' in selector
    assert 'aria-label="Português (Brasil)" aria-current="true"' in selector
    assert 'aria-label="Espanhol (América Latina)"' in selector
    assert 'aria-label="Inglês (Estados Unidos)"' in selector
    assert 'aria-label="Francês (Canadá)"' in selector
    assert selector.count('aria-current="true"') == 1
    assert "aria-pressed" not in selector
    assert "/i18n/pt.js" in r.text
    client.cookies.clear()


def test_selector_guarda_cookie_fr_y_declara_html_lang_fr_ca(client):
    client.cookies.clear()
    r = client.post("/idioma", data={"idioma": "fr", "siguiente": "/login"}, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"
    assert "vie_idioma=fr" in r.headers["set-cookie"]

    r = client.get("/login")
    assert r.status_code == 200
    assert '<html lang="fr-CA" dir="ltr">' in r.text
    assert "Connexion" in r.text
    selector = _selector_idioma(r.text)
    assert 'role="group" aria-label="Langue"' in selector
    assert 'aria-label="Français (Canada)" aria-current="true"' in selector
    assert 'aria-label="Espagnol (Amérique latine)"' in selector
    assert 'aria-label="Anglais (États-Unis)"' in selector
    assert 'aria-label="Portugais (Brésil)"' in selector
    assert selector.count('aria-current="true"') == 1
    assert "aria-pressed" not in selector
    assert "/i18n/fr.js" in r.text
    client.cookies.clear()


def test_selector_rechaza_origen_externo(client):
    client.cookies.clear()
    for cabeceras in (
        {"origin": "https://evil.example"},
        {"referer": "https://evil.example/login"},
        {"sec-fetch-site": "cross-site"},
    ):
        r = client.post(
            "/idioma",
            data={"idioma": "en", "siguiente": "/login"},
            headers=cabeceras,
            follow_redirects=False,
        )
        assert r.status_code == 403, cabeceras
        assert "set-cookie" not in r.headers

    for cabeceras in (
        {"origin": "http://testserver"},
        {"referer": "http://testserver/login"},
        {"sec-fetch-site": "same-origin"},
    ):
        r = client.post(
            "/idioma",
            data={"idioma": "en", "siguiente": "/login"},
            headers=cabeceras,
            follow_redirects=False,
        )
        assert r.status_code == 303, cabeceras
        assert "vie_idioma=en" in r.headers["set-cookie"]
    # La política previa aceptaba peticiones sin Origin/Referer/Sec-Fetch-Site
    # (TestClient y navegadores antiguos); se conserva y no es una relajación.
    client.cookies.clear()
    r = client.post(
        "/idioma",
        data={"idioma": "en", "siguiente": "/login"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    client.cookies.clear()


def test_selector_en_produccion_sin_url_publica_rechaza_origen(client, monkeypatch):
    from app import integraciones

    monkeypatch.setenv("VIE_ENV", "production")
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "")
    monkeypatch.setattr(integraciones, "obtener", lambda *args, **kwargs: None)
    client.cookies.clear()
    r = client.post(
        "/idioma",
        data={"idioma": "en", "siguiente": "/login"},
        headers={"origin": "http://testserver"},
        follow_redirects=False,
    )
    assert r.status_code == 403
    assert "set-cookie" not in r.headers


def test_selector_rechaza_origen_malformado_sin_consultar_origenes(client, monkeypatch):
    from app import origen

    def no_debe_consultar(*args, **kwargs):
        raise AssertionError("no debe consultar orígenes permitidos")

    monkeypatch.setattr(origen, "origenes_permitidos", no_debe_consultar)
    client.cookies.clear()
    r = client.post(
        "/idioma",
        data={"idioma": "en", "siguiente": "/login"},
        headers={"origin": "null"},
        follow_redirects=False,
    )
    assert r.status_code == 403
    assert "set-cookie" not in r.headers


def test_selector_permite_host_propio_si_falla_lectura_integraciones(client, monkeypatch):
    from app import integraciones

    def falla(*args, **kwargs):
        raise RuntimeError("lectura fallida")

    monkeypatch.setattr(integraciones, "obtener", falla)
    client.cookies.clear()
    r = client.post(
        "/idioma",
        data={"idioma": "en", "siguiente": "/login"},
        headers={"origin": "http://testserver"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "vie_idioma=en" in r.headers["set-cookie"]

    monkeypatch.setattr(integraciones, "url_publica_efectiva", falla)
    client.cookies.clear()
    r = client.post(
        "/idioma",
        data={"idioma": "pt", "siguiente": "/login"},
        headers={"origin": "http://testserver"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "vie_idioma=pt" in r.headers["set-cookie"]
    client.cookies.clear()


def test_error_de_api_usa_el_idioma_activo(client):
    client.cookies.clear()
    client.cookies.set("vie_idioma", "en")
    r = client.get("/api/me/2fa/status")
    assert r.status_code == 401
    assert r.json()["detail"] == "Not authenticated"
    client.cookies.clear()


def test_cambiar_idioma_con_sesion_guarda_preferencia_de_cuenta(client):
    client.cookies.clear()
    login(client, "residente1")
    with SessionLocal() as db:
        usuario = db.query(User).filter(User.username == "residente1").one()
        uid = usuario.id
        original = usuario.idioma
        usuario.idioma = None
        db.commit()
    try:
        r = client.post(
            "/idioma",
            data={"idioma": "en", "siguiente": "/residente"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert "vie_idioma=en" in r.headers["set-cookie"]
        with SessionLocal() as db:
            assert db.get(User, uid).idioma == "en"

        r = client.post(
            "/idioma",
            data={"idioma": "de", "siguiente": "/residente"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert "vie_idioma=es" in r.headers["set-cookie"]
        with SessionLocal() as db:
            assert db.get(User, uid).idioma == "es"

        client.cookies.clear()
        r = client.post(
            "/idioma",
            data={"idioma": "fr", "siguiente": "/login"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert "vie_idioma=fr" in r.headers["set-cookie"]
        with SessionLocal() as db:
            assert db.get(User, uid).idioma == "es"
    finally:
        with SessionLocal() as db:
            usuario = db.get(User, uid)
            usuario.idioma = original
            db.commit()
        client.cookies.clear()


def test_migracion_idioma_de_usuario_es_idempotente(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, inspect as sa_inspect

    from app import main

    motor = create_engine(f"sqlite:///{tmp_path / 'migracion.db'}")
    with motor.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(80))"
        )
        conn.exec_driver_sql("INSERT INTO users (username) VALUES ('viejo')")
    monkeypatch.setattr(main, "engine", motor)
    try:
        main._agregar_idioma_usuario()
        main._agregar_idioma_usuario()
        columnas = {c["name"]: c for c in sa_inspect(motor).get_columns("users")}
        assert "idioma" in columnas and columnas["idioma"]["nullable"]
        with motor.connect() as conn:
            assert (
                conn.exec_driver_sql(
                    "SELECT idioma FROM users WHERE username = 'viejo'"
                ).scalar()
                is None
            )
    finally:
        motor.dispose()


def _selector_idioma(pagina: str) -> str:
    coincidencia = re.search(r'<form class="selector-idioma".*?</form>', pagina, re.S)
    assert coincidencia, "la cabecera no contiene el selector de idioma"
    return coincidencia.group(0)


@pytest.mark.parametrize(
    "idioma, etiqueta, nombres",
    [
        ("es", "Idioma", {
            "es": "Español (Latinoamérica)",
            "en": "Inglés (Estados Unidos)",
            "pt": "Portugués (Brasil)",
            "fr": "Francés (Canadá)",
        }),
        ("en", "Language", {
            "es": "Spanish (Latin America)",
            "en": "English (United States)",
            "pt": "Portuguese (Brazil)",
            "fr": "French (Canada)",
        }),
        ("pt", "Idioma", {
            "es": "Espanhol (América Latina)",
            "en": "Inglês (Estados Unidos)",
            "pt": "Português (Brasil)",
            "fr": "Francês (Canadá)",
        }),
        ("fr", "Langue", {
            "es": "Espagnol (Amérique latine)",
            "en": "Anglais (États-Unis)",
            "pt": "Portugais (Brésil)",
            "fr": "Français (Canada)",
        }),
    ],
)
def test_selector_de_idioma_muestra_banderas_siglas_y_nombre_accesible(client, idioma, etiqueta, nombres):
    client.cookies.clear()
    client.cookies.set("vie_idioma", idioma)
    selector = _selector_idioma(client.get("/login").text)
    assert "<select" not in selector
    assert "Cambiar" not in selector
    assert 'method="post" action="/idioma"' in selector
    assert 'name="siguiente" value="/login"' in selector
    assert f'role="group" aria-label="{etiqueta}" title="{etiqueta}"' in selector
    assert "España" not in selector
    assert re.findall(r'name="idioma" value="([^"]+)"', selector) == ["es", "en", "pt", "fr"]
    opciones = (
        ("es", "ES", nombres["es"], "/static/bandera-es.svg"),
        ("en", "EN", nombres["en"], "/static/bandera-us.svg"),
        ("pt", "PT", nombres["pt"], "/static/bandera-br.svg"),
        ("fr", "FR", nombres["fr"], "/static/bandera-ca.svg"),
    )
    for codigo, sigla, nombre, bandera in opciones:
        assert f'name="idioma" value="{codigo}"' in selector
        assert f'aria-label="{nombre}"' in selector
        if codigo == idioma:
            assert f'aria-label="{nombre}" aria-current="true"' in selector
        else:
            assert f'aria-label="{nombre}" aria-current' not in selector
        assert f'src="{bandera}" alt="" aria-hidden="true" width="24" height="16"' in selector
        assert f'<span class="idioma-sigla" aria-hidden="true">{sigla}</span>' in selector
    assert selector.count('aria-current="true"') == 1
    assert "aria-pressed" not in selector
    client.cookies.clear()


@pytest.mark.parametrize(
    "bandera",
    ["bandera-es.svg", "bandera-co.svg", "bandera-us.svg", "bandera-br.svg", "bandera-ca.svg"],
)
def test_banderas_del_selector_son_assets_locales(client, bandera):
    r = client.get(f"/static/{bandera}")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/svg+xml")
    assert "<svg" in r.text


def test_banderas_cubren_todos_los_idiomas():
    assert set(i18n.BANDERAS_IDIOMA) == set(i18n.IDIOMAS)
    for ruta in i18n.BANDERAS_IDIOMA.values():
        assert (RAIZ / "app" / ruta.lstrip("/")).is_file()


def test_ingles_declara_variante_de_estados_unidos_y_conserva_codigo_en():
    assert i18n.LANG_HTML == {"es": "es", "en": "en-US", "pt": "pt-BR", "fr": "fr-CA"}
    assert i18n.BANDERAS_IDIOMA == {
        "es": "/static/bandera-es.svg",
        "en": "/static/bandera-us.svg",
        "pt": "/static/bandera-br.svg",
        "fr": "/static/bandera-ca.svg",
    }
    assert (RAIZ / "app" / "static" / "bandera-us.svg").is_file()
    assert not (RAIZ / "app" / "static" / "bandera-gb.svg").exists()


def test_bandera_es_es_hibrida_local_de_colombia_y_mexico(client):
    r = client.get("/static/bandera-es.svg")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/svg+xml")
    svg = r.text
    assert '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 40"' in svg
    assert "<text" not in svg
    assert "<script" not in svg
    assert "<image" not in svg
    assert "href=" not in svg
    # Colores de Colombia y de México; la composición se divide en diagonal.
    for color in ("#FCD116", "#003893", "#006847", "#CE1126"):
        assert color in svg
    assert "clip-path" in svg


def test_bandera_co_sigue_en_el_pie_y_en_acerca_como_pais(client):
    client.cookies.clear()
    pagina = client.get("/login").text
    selector = _selector_idioma(pagina)
    assert 'src="/static/bandera-es.svg"' in selector
    assert "bandera-co.svg" not in selector
    pie = re.search(r'<footer class="foot">.*?</footer>', pagina, re.S)
    assert pie and 'src="/static/bandera-co.svg"' in pie.group(0)
    acerca = client.get("/acerca").text
    assert 'src="/static/bandera-co.svg"' in acerca


@pytest.mark.parametrize(
    ("idioma", "texto"),
    [
        ("es", "VIE — software libre (MIT)"),
        ("en", "VIE — free software (MIT)"),
        ("pt", "VIE — software livre (MIT)"),
        ("fr", "VIE — logiciel libre (MIT)"),
    ],
)
def test_pie_traduce_software_libre(client, idioma, texto):
    client.cookies.set("vie_idioma", idioma)
    pie = re.search(r'<footer class="foot">.*?</footer>', client.get("/login").text, re.S)
    assert pie and texto in pie.group(0)
    client.cookies.clear()


def test_ingles_sirve_bandera_us_y_conserva_cookie_y_catalogo_js(client):
    client.cookies.clear()
    r = client.post(
        "/idioma",
        data={"idioma": "en", "siguiente": "/login"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "vie_idioma=en" in r.headers["set-cookie"]

    r = client.get("/login")
    assert r.status_code == 200
    assert '<html lang="en-US" dir="ltr">' in r.text
    selector = _selector_idioma(r.text)
    assert 'name="idioma" value="en"' in selector
    assert 'src="/static/bandera-us.svg"' in selector
    assert 'aria-label="English (United States)" aria-current="true"' in selector
    assert "/i18n/en.js" in r.text

    bandera = client.get("/static/bandera-us.svg")
    assert bandera.status_code == 200
    assert bandera.headers["content-type"].startswith("image/svg+xml")
    assert "<svg" in bandera.text
    client.cookies.clear()


def test_catalogo_no_conserva_claves_del_selector_anterior():
    datos = _catalogos()
    for idioma in i18n.IDIOMAS:
        assert "idioma.cambiar" not in datos[idioma]
        assert "idioma.etiqueta" in datos[idioma]
        assert "idioma.opcion" in datos[idioma]


def test_idioma_es_declara_variante_neutral_latinoamericana():
    datos = _catalogos()
    assert datos["es"]["idioma.nombre.es"] == "Español (Latinoamérica)"
    assert datos["en"]["idioma.nombre.es"] == "Spanish (Latin America)"
    assert datos["es"]["idioma.nombre.en"] == "Inglés (Estados Unidos)"
    assert datos["en"]["idioma.nombre.en"] == "English (United States)"
    assert datos["pt"]["idioma.nombre.en"] == "Inglês (Estados Unidos)"
    assert datos["es"]["idioma.nombre.pt"] == "Portugués (Brasil)"
    assert datos["en"]["idioma.nombre.pt"] == "Portuguese (Brazil)"
    assert datos["pt"]["idioma.nombre.pt"] == "Português (Brasil)"
    assert datos["es"]["idioma.nombre.fr"] == "Francés (Canadá)"
    assert datos["en"]["idioma.nombre.fr"] == "French (Canada)"
    assert datos["pt"]["idioma.nombre.fr"] == "Francês (Canadá)"
    assert datos["fr"]["idioma.nombre.fr"] == "Français (Canada)"
    assert datos["fr"]["idioma.nombre.es"] == "Espagnol (Amérique latine)"
    assert datos["fr"]["idioma.nombre.en"] == "Anglais (États-Unis)"
    assert datos["fr"]["idioma.nombre.pt"] == "Portugais (Brésil)"
    assert datos["pt"]["idioma.nombre.es"] == "Espanhol (América Latina)"
    assert datos["es"]["idioma.nombre.es"] not in ("Español de España", "Spanish (Spain)")
    assert datos["en"]["idioma.nombre.es"] not in ("Español de España", "Spanish (Spain)")
    for idioma in i18n.IDIOMAS:
        assert datos[idioma]["idioma.opcion"] == "{nombre}"
        for codigo in i18n.IDIOMAS:
            assert f"idioma.nombre.{codigo}" in datos[idioma]
    assert "español neutral de Latinoamérica (LATAM)" in (RAIZ / "docs" / "idiomas.md").read_text(encoding="utf-8")
    assert "español neutral de Latinoamérica (LATAM)" in (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "neutral Latin American Spanish (LATAM)" in (RAIZ / "README.en.md").read_text(encoding="utf-8")
    assert "espanhol neutro da América Latina (LATAM)" in (RAIZ / "README.pt.md").read_text(encoding="utf-8")
    assert "espagnol neutre d’Amérique latine (LATAM)" in (RAIZ / "README.fr.md").read_text(encoding="utf-8")
    for pagina, variante in (
        ("Home.md", "Estados Unidos"),
        ("Home-en.md", "United States"),
        ("Home-pt.md", "Estados Unidos"),
        ("Home-fr.md", "États-Unis"),
    ):
        wiki = (RAIZ / "docs" / "wiki" / pagina).read_text(encoding="utf-8")
        assert "LATAM" in wiki and "ES" in wiki and "EN" in wiki
        assert variante in wiki


def test_catalogo_js_del_idioma_activo(client):
    r = client.get("/i18n/en.js")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/javascript")
    assert 'window.VIE_IDIOMA = "en"' in r.text
    assert "window.t = function" in r.text
    assert '"js.id.digitar": "Enter number"' in r.text
    assert "<strong>" not in r.text
    assert "\\u003cstrong>" in r.text
    assert "\u2028" not in r.text and "\u2029" not in r.text

    r_pt = client.get("/i18n/pt.js")
    assert r_pt.status_code == 200
    assert 'window.VIE_IDIOMA = "pt"' in r_pt.text
    assert '"js.id.digitar": "Digitar número"' in r_pt.text

    r_fr = client.get("/i18n/fr.js")
    assert r_fr.status_code == 200
    assert 'window.VIE_IDIOMA = "fr"' in r_fr.text
    assert '"js.id.digitar": "Saisir le numéro"' in r_fr.text


def test_base_versiona_el_catalogo_sin_incrustar_la_query(client):
    page = client.get("/acerca?desde=ayer&pagina=2").text
    assert re.search(r'/i18n/es\.js\?v=[0-9a-f]{10}', page)
    assert 'name="siguiente" value="/acerca?desde=ayer&amp;pagina=2"' in page


@pytest.mark.parametrize(
    "destino",
    [
        "/login",
        "/admin/cuentas?q=abc&pagina=2",
        "/guarda/paquetes?pagina=1&pagina_e=2",
        "/guarda/paquetes?pagina=1#seccion",
    ],
)
def test_selector_conserva_rutas_locales(client, destino):
    client.cookies.clear()
    r = client.post(
        "/idioma",
        data={"idioma": "en", "siguiente": destino},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == destino


@pytest.mark.parametrize(
    "destino",
    [
        "https://example.com/robo",
        "//example.com/robo",
        "/\\evil.com",
        "/\t/evil.com",
        "/\n/evil.com",
        "javascript:alert(1)",
        "/foo/%2e%2e//evil.com",
        "/%2F%2Fevil.com",
        "/%0d%0aLocation:https://evil.com",
        "/a/../../b",
        "/a//b",
        "/a/./b",
        "/%2e%2e/%2e%2e/admin",
        "/%2F/evil.com",
        "/%5cevil",
    ],
)
def test_cambiar_idioma_rechaza_destinos_externos_o_ambiguos(client, destino):
    client.cookies.clear()
    r = client.post(
        "/idioma",
        data={"idioma": "en", "siguiente": destino},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == "/"


@pytest.mark.parametrize("valor", ["de", "en; Path=/", "en\r\nX: y"])
def test_cookie_de_idioma_solo_usa_valores_permitidos(client, valor):
    client.cookies.clear()
    r = client.post(
        "/idioma",
        data={"idioma": valor, "siguiente": "/login"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "vie_idioma=es" in r.headers["set-cookie"]
    assert "\r" not in r.headers["set-cookie"] and "\n" not in r.headers["set-cookie"]


@pytest.mark.parametrize("valor, esperado", [("EN", "en"), ("PT", "pt"), ("FR", "fr")])
def test_cookie_de_idioma_normaliza_mayusculas(client, valor, esperado):
    client.cookies.clear()
    r = client.post(
        "/idioma",
        data={"idioma": valor, "siguiente": "/login"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert f"vie_idioma={esperado}" in r.headers["set-cookie"]


def test_roles_de_visitante_tienen_etiqueta_traducida():
    catalogo = _catalogos()
    for rol in VISITOR_ROLES:
        assert f"visitante.rol.{rol}" in catalogo["es"]
        assert f"visitante.rol.{rol}" in catalogo["en"]
        assert etiqueta_rol_visitante(rol) not in ("", rol)


def test_base_carga_fallback_antes_del_catalogo(client):
    page = client.get("/login").text
    assert page.index("/static/js/i18n_base.js") < page.index("/i18n/es.js")
    assert page.index("/i18n/es.js") < page.index("/static/app.js")


def test_pagina_residente_en_ingles(client):
    client.cookies.clear()
    login(client, "residente1")
    client.cookies.set("vie_idioma", "en")
    r = client.get("/residente")
    assert r.status_code == 200
    assert '<html lang="en-US" dir="ltr">' in r.text
    assert "My residence" in r.text
    assert "New visit" in r.text
    client.cookies.clear()


def test_pagina_residente_en_portugues(client):
    client.cookies.clear()
    login(client, "residente1")
    client.cookies.set("vie_idioma", "pt")
    r = client.get("/residente")
    assert r.status_code == 200
    assert '<html lang="pt-BR" dir="ltr">' in r.text
    assert "Minha residência" in r.text
    assert "Nova visita" in r.text
    client.cookies.clear()


def test_pagina_residente_en_frances(client):
    client.cookies.clear()
    login(client, "residente1")
    client.cookies.set("vie_idioma", "fr")
    r = client.get("/residente")
    assert r.status_code == 200
    assert '<html lang="fr-CA" dir="ltr">' in r.text
    assert "Ma résidence" in r.text
    assert "Nouvelle visite" in r.text
    client.cookies.clear()


def test_claves_usadas_existen_en_todos_los_catalogos():
    datos = _catalogos()
    prefijos = {clave.split(".", 1)[0] for clave in datos["es"] if "." in clave}
    patron = re.compile(r'''(["'])([A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_-]+)+)\1''')
    archivos = [
        RAIZ / "app" / "main.py",
        *sorted((RAIZ / "app").glob("*.py")),
        *sorted((RAIZ / "app" / "routers").glob("*.py")),
        *sorted((RAIZ / "app" / "templates").glob("*.html")),
        RAIZ / "app" / "static" / "app.js",
        *sorted((RAIZ / "app" / "static" / "js").glob("*.js")),
    ]
    faltantes = []
    for archivo in archivos:
        texto = archivo.read_text(encoding="utf-8")
        for coincidencia in patron.finditer(texto):
            clave = coincidencia.group(2)
            if clave.endswith((".html", ".py", ".js", ".json", ".css", ".md")):
                continue
            if clave.split(".", 1)[0] not in prefijos:
                continue
            if clave not in datos["es"]:
                linea = texto.count("\n", 0, coincidencia.start()) + 1
                faltantes.append(f"{archivo.relative_to(RAIZ)}:{linea}: {clave}")
    assert not faltantes, "Claves usadas sin catálogo: " + ", ".join(faltantes)
