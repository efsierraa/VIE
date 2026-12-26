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
        assert "config-camara-tipo-codigo" not in page
        assert 'id="config-camara-restauracion-ia"' in page
        assert 'id="config-camara-restauracion-ayuda"' in page
        assert 'id="config-camara-estabilizacion"' in page
        assert 'id="config-camara-estabilizacion-ayuda"' in page
        assert 'id="config-camara-estabilizacion-sin-modulo"' in page
        assert "/static/js/estabilizacion_imagen.js" in page
        assert page.index("/static/js/estabilizacion_imagen.js") < page.index("/static/js/escaneo_barras.js")
        assert 'id="estado-restauracion"' in page
        assert "Restauración experimental con IA" in page
        assert "/static/js/escaneo_barras.js" in page
        assert 'data-modulo-restauracion="/static/js/restauracion_barras.js?v=' in page
        assert 'data-worker-restauracion="/static/js/restauracion_worker.js?v=' in page
        assert '<script src="/static/js/restauracion_barras.js' not in page
        assert page.index("data-modulo-restauracion") < page.index("/static/js/escaneo_barras.js")
        assert page.index("/static/js/escaneo_barras.js") < page.index("/static/js/porteria.js")
        if ruta == "/guarda/paquetes":
            assert page.index("/static/js/porteria.js") < page.index("/static/js/guarda_paquetes.js")


def test_foto_camara_compartida_carga_antes_y_conserva_capture(client):
    base = open("app/templates/base.html", encoding="utf-8").read()
    assert base.index("/static/js/texto.js") < base.index("/static/js/camara_dispositivo.js")
    assert base.index("/static/js/camara_dispositivo.js") < base.index("/static/js/zoom_camara.js")
    assert base.index("/static/js/zoom_camara.js") < base.index("/static/js/foto_camara.js")
    assert base.index("/static/js/camara_dispositivo.js") < base.index("{% block scripts %}")
    assert base.index("/static/js/foto_camara.js") < base.index("{% block scripts %}")

    login(client, "guarda1")
    guarda = client.get("/guarda").text
    paquetes = client.get("/guarda/paquetes").text
    soporte = client.get("/soporte").text
    assert guarda.index("/static/js/camara_dispositivo.js") < guarda.index("/static/js/foto_camara.js")
    assert paquetes.index("/static/js/camara_dispositivo.js") < paquetes.index("/static/js/foto_camara.js")
    assert soporte.index("/static/js/camara_dispositivo.js") < soporte.index("/static/js/foto_camara.js")
    assert guarda.index("/static/js/camara_dispositivo.js") < guarda.index("/static/js/porteria.js")
    assert paquetes.index("/static/js/camara_dispositivo.js") < paquetes.index("/static/js/porteria.js")
    assert guarda.index("/static/js/foto_camara.js") < guarda.index("/static/js/identificacion.js")
    assert paquetes.index("/static/js/foto_camara.js") < paquetes.index("/static/js/identificacion.js")
    assert paquetes.index("/static/js/foto_camara.js") < paquetes.index("/static/js/guarda_paquetes.js")
    assert soporte.index("/static/js/foto_camara.js") < soporte.index("/static/js/soporte.js")

    input_paquete = paquetes.split('id="pkg-foto-camara"')[1].split(">")[0]
    assert 'capture="environment"' in input_paquete
    input_soporte = soporte.split('id="soporte-foto"')[1].split(">")[0]
    assert 'capture="environment"' in input_soporte
    assert 'id="soporte-tomar-foto"' in soporte
    assert '<label class="button secundario" for="soporte-foto">' not in soporte

    login(client, "admin1")
    historial = client.get("/admin/historial").text
    assert historial.index("/static/js/camara_dispositivo.js") < historial.index("/static/js/foto_camara.js")
    assert historial.index("/static/js/camara_dispositivo.js") < historial.index("/static/js/verificacion_documento.js")
    assert historial.index("/static/js/foto_camara.js") < historial.index("/static/js/identificacion.js")
    disputas = client.get("/admin/disputas").text
    assert disputas.index("/static/js/camara_dispositivo.js") < disputas.index("/static/js/verificacion_documento.js")

    identificacion = open("app/static/js/identificacion.js", encoding="utf-8").read()
    assert 'capture: "environment"' in identificacion
    assert "window.FotoCamara.activar" in identificacion


def test_escaneo_acepta_qr_y_barras_y_perfil_elige_formato(client):
    porteria = open("app/static/js/porteria.js", encoding="utf-8").read()
    for texto in (
        "iniciarEscanerAmbos",
        "iniciarEscanerQrAltaResolucion",
        "aplicarControlesCamara",
        "focusMode",
        "exposureMode",
        "whiteBalanceMode",
        "textoLibreValido",
        "esCodigoCortoEscaneado",
    ):
        assert texto in porteria
    assert "vie_tipo_codigo" not in porteria
    assert "iniciarEscanerSegunModo" not in porteria
    assert "RestauracionBarras" in porteria
    assert "estado-restauracion" in porteria
    assert "actualizarEstadoRestauracion" in porteria
    for ruta in ("app/static/js/guarda_ingresos.js", "app/static/js/guarda_paquetes.js"):
        js = open(ruta, encoding="utf-8").read()
        assert "iniciarEscanerAmbos" in js
    app_js = open("app/static/app.js", encoding="utf-8").read()
    assert "function aplicarFormatoCodigoImg" in app_js
    assert "function aplicarFormatoCodigoImg" not in porteria
    guia = open("app/static/js/guarda_paquetes.js", encoding="utf-8").read()
    assert "iniciarEscanerAmbos" in guia
    assert "iniciarCamaraGuiaConQr" not in guia
    login(client, "residente1")
    cuenta = client.get("/cuenta").text
    assert 'id="formato-form"' not in cuenta
    login(client, "admin1")
    cuenta = client.get("/cuenta").text
    assert 'id="formato-form"' in cuenta
    assert 'class="config-opcion-bloque"' in cuenta
    assert 'name="formato-codigo" value="qr"' in cuenta
    assert 'name="formato-codigo" value="barras"' in cuenta
    cuenta_js = open("app/static/js/cuenta.js", encoding="utf-8").read()
    assert "formato_codigo" in cuenta_js


def test_zoom_compartido_y_camara_de_documentos():
    base = open("app/templates/base.html", encoding="utf-8").read()
    assert base.index("/static/js/texto.js") < base.index("/static/app.js") < base.index("/static/js/zoom_camara.js")
    zoom = open("app/static/js/zoom_camara.js", encoding="utf-8").read()
    for texto in ("activarZoomCamara", "ocultarZoomCamara", "zoom-camara", "data-zoom-camara", "dblclick"):
        assert texto in zoom
    identificacion = open("app/static/js/identificacion.js", encoding="utf-8").read()
    for texto in (
        "BarcodeDetector",
        "scanFileV2",
        "jsQR",
        "cargarJsQR",
        "textoQrDeResultado",
        "binaryData",
        "imagenContrasteDocumento",
        "medirCalidadDocumento",
        "TEXTOS_INDICADOR_DOCUMENTO",
        "data-id-indicador-documento",
        "data-zoom-camara",
        "activarZoomCamara",
        "aplicarControlesCamaraDocumento",
        "recortarDocumento",
        "abrirStreamDocumento",
    ):
        assert texto in identificacion
    porteria = open("app/static/js/porteria.js", encoding="utf-8").read()
    assert "function activarZoomCamara" not in porteria
    assert "ocultarZoomCamara(contenedorZoom)" in porteria
