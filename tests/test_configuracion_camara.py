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


def test_otras_paginas_no_muestran_configuracion_de_camara(client):
    login(client, "admin1")
    page = client.get("/admin").text
    assert "data-abrir-config-camara" not in page
    assert "dialogo-config-camara" not in page
