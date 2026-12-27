"""Pruebas de presencia del menú de configuración de cámara en portería."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import login


def _assert_config_en_menu(html: str) -> None:
    assert html.count("data-abrir-config-camara") == 1
    menu = html.split('id="menu-panel"', 1)[1].split("</nav>", 1)[0]
    assert 'class="menu-accion" data-abrir-config-camara' in menu
    assert 'aria-haspopup="dialog"' in menu
    assert 'aria-controls="dialogo-config-camara"' in menu
    assert menu.index("menu-separador") < menu.index("data-abrir-config-camara")


def test_paginas_de_porteria_incluyen_menu_y_dialogo_de_camara(client):
    login(client, "guarda1")
    for ruta in ("/guarda", "/guarda/paquetes"):
        page = client.get(ruta).text
        _assert_config_en_menu(page)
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


DIALOGO_SCRIPT = r"""
const fs = require('fs');
const vm = require('vm');
const codigo = fs.readFileSync(process.argv[1], 'utf8');
const ctx = vm.createContext({console, setTimeout, clearTimeout, setInterval, clearInterval, URL, Blob: class {}, FormData: class {}});
vm.runInContext(`
class FakeElement {
  constructor(id){ this.id=id||''; this.dataset={}; this.style={}; this.children=[]; this.rows=[]; this.options=[]; this.value=''; this.checked=false; this.disabled=false; this.hidden=false; this.textContent=''; this.listeners={}; this.attrs={}; this.isConnected=true; this.open=false; this.classList={add(){},remove(){},toggle(){},contains(){return false;}}; }
  addEventListener(t,fn){ (this.listeners[t] ||= []).push(fn); }
  removeEventListener(){}
  setAttribute(k,v){ this.attrs[k]=String(v); }
  getAttribute(k){ return this.attrs[k] ?? null; }
  appendChild(c){ this.children.push(c); if(this.options) this.options.push(c); return c; }
  replaceChildren(){ this.children=[]; if(this.options) this.options=[]; }
  insertBefore(){}
  remove(){ this.isConnected=false; }
  querySelector(){ return null; }
  querySelectorAll(){ return []; }
  closest(){ return null; }
  focus(){ this.focused=true; }
  showModal(){ this.open=true; }
  close(){ this.open=false; for(const fn of (this.listeners.close||[])) fn({}); }
  getBoundingClientRect(){ return {left:0,right:100,top:0,bottom:100}; }
  getClientRects(){ return this.isConnected ? [{}] : []; }
}
globalThis.FakeElement = FakeElement;
const elementos = new Map();
function el(id){ if(!elementos.has(id)) elementos.set(id,new FakeElement(id)); return elementos.get(id); }
['developer-video','developer-video-wrap','developer-revision','developer-etiqueta','developer-consentimiento','developer-capturas-cuerpo','developer-capturas-tabla','developer-local-estado','developer-elegir-carpeta','developer-estado','developer-aviso','developer-error','developer-grabacion','developer-logs-wrap','developer-logs','developer-logs-vacio','developer-logs-contador','developer-notas','developer-confianza','developer-sin-grabadora','developer-lectura','developer-recorte','developer-recorte-inicio','developer-recorte-fin','developer-recorte-inicio-valor','developer-recorte-fin-valor','developer-recorte-estado','developer-confirmacion','developer-previa','lab-ia','dialogo-config-camara','config-camara-cerrar','config-camara-cancelar','config-camara-form','config-camara-select','config-camara-permitir','config-camara-guardar','config-camara-estabilizacion','config-camara-estabilizacion-sin-modulo','config-camara-aviso','config-camara-estado','menu-toggle'].forEach(el);
el('config-camara-form').setAttribute('aria-busy','false');
el('config-camara-guardar').disabled=false;
const document = {
  getElementById(id){ return elementos.get(id) || null; },
  querySelector(){ return null; },
  querySelectorAll(){ return []; },
  addEventListener(t,fn){ (this.listeners[t] ||= []).push(fn); },
  listeners: {},
  createElement(tag){ return new FakeElement(tag); },
  body: new FakeElement('body'),
};
const almacen = new Map();
const localStorage = {getItem(k){ return almacen.has(k) ? almacen.get(k) : null; }, setItem(k,v){ almacen.set(k,String(v)); }, removeItem(k){ almacen.delete(k); }};
function cerrarMenuFlotante(){ globalThis.menuCerrado = true; }
const window = {
  addEventListener(){}, localStorage, t:(k)=>k,
  EstabilizacionImagen:{estabilizacionActiva(){ return false; }, guardarEstabilizacion(v){ globalThis.estGuardada = v; return true; }},
  CamaraDispositivo:{leerCamaraGuardada(){ return ''; }, guardarCamaraSeleccionada(v){ globalThis.camGuardada = v; return true; }, restriccionesVideoCamara(o){ return o; }, esErrorCamaraNoDisponible(){ return false; }},
};
const navigator = {mediaDevices:{enumerateDevices: async () => [{kind:'videoinput', deviceId:'cam-a', label:'Cam A'}], addEventListener(){}}};
globalThis.window = window; globalThis.document = document; globalThis.localStorage = localStorage; globalThis.navigator = navigator; globalThis.Element = FakeElement; globalThis.cerrarMenuFlotante = cerrarMenuFlotante;
`, ctx);
vm.runInContext(codigo, ctx);
const dialog = ctx.document.getElementById('dialogo-config-camara');
const toggle = ctx.document.getElementById('menu-toggle');
const disparador = new ctx.FakeElement('menu-cam');
disparador.closest = (sel) => sel === '[data-abrir-config-camara]' ? disparador : null;
disparador.getClientRects = () => [];
for (const fn of ctx.document.listeners.click || []) fn({target: disparador});
setTimeout(() => {
  const select = ctx.document.getElementById('config-camara-select');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const form = ctx.document.getElementById('config-camara-form');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const salida = {
    abierto: dialog.open,
    menu_cerrado: Boolean(ctx.menuCerrado),
    opciones: select.options.length,
    select_deshabilitado: select.disabled,
    guardar_deshabilitado: guardar.disabled,
  };
  select.value = 'cam-a';
  estab.checked = true;
  try {
    for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
    salida.submit_sin_error = true;
  } catch (err) {
    salida.submit_error = String(err);
  }
  salida.cerrado = !dialog.open;
  salida.camara_guardada = ctx.camGuardada;
  salida.estabilizacion_guardada = ctx.estGuardada;
  salida.foco_toggle = Boolean(toggle.focused);
  console.log(JSON.stringify(salida));
}, 30);
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_dialogo_camara_guarda_cierra_y_devuelve_foco_al_menu():
    r = subprocess.run(
        ["node", "-e", DIALOGO_SCRIPT, str(Path("app/static/js/modo_developer.js"))],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "abierto": True,
        "menu_cerrado": True,
        "opciones": 2,
        "select_deshabilitado": False,
        "guardar_deshabilitado": False,
        "submit_sin_error": True,
        "cerrado": True,
        "camara_guardada": "cam-a",
        "estabilizacion_guardada": True,
        "foco_toggle": True,
    }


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
