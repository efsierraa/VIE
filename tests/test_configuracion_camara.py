"""Pruebas de presencia del menú de configuración de cámara en portería."""
from conftest import login


def test_paginas_de_porteria_incluyen_menu_y_dialogo_de_camara(client):
    login(client, "guarda1")
    for ruta in ("/guarda", "/guarda/paquetes"):
        page = client.get(ruta).text
        assert "data-abrir-config-camara" in page
        assert 'id="dialogo-config-camara"' in page
        assert 'id="config-camara-select"' in page
        assert 'id="aviso-camara"' in page
        for valor in ("ambos", "barras", "qr"):
            assert f'name="config-camara-tipo-codigo" value="{valor}"' in page
        assert "Tipo de código para los visores" in page
        assert "/static/js/escaneo_barras.js" in page
        if ruta == "/guarda":
            assert page.index("/static/js/escaneo_barras.js") < page.index("/static/js/porteria.js")
        else:
            assert page.index("/static/js/escaneo_barras.js") < page.index("/static/js/guarda_paquetes.js")


def test_ajustes_de_codigo_y_camara_en_el_js():
    porteria = open("app/static/js/porteria.js", encoding="utf-8").read()
    for texto in (
        "vie_tipo_codigo",
        "iniciarEscanerSegunModo",
        "iniciarEscanerSoloBarras",
        "iniciarEscanerAmbos",
        "iniciarEscanerQrAltaResolucion",
        "aplicarControlesCamara",
        "focusMode",
        "exposureMode",
        "whiteBalanceMode",
        "textoLibreValido",
    ):
        assert texto in porteria
    for ruta in ("app/static/js/guarda_ingresos.js", "app/static/js/guarda_paquetes.js"):
        js = open(ruta, encoding="utf-8").read()
        assert "iniciarEscanerSegunModo" in js
    guia = open("app/static/js/guarda_paquetes.js", encoding="utf-8").read()
    assert "iniciarCamaraGuiaConQr" in guia
    assert "iniciarBucleGuia" in guia


def test_otras_paginas_no_muestran_configuracion_de_camara(client):
    login(client, "admin1")
    page = client.get("/admin").text
    assert "data-abrir-config-camara" not in page
    assert "dialogo-config-camara" not in page
