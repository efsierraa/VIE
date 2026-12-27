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
const focoDisparador = process.argv[2] === 'disparador';
const ctx = vm.createContext({console, setTimeout, clearTimeout, setInterval, clearInterval, URL, Blob: class {}, FormData: class {}});
vm.runInContext(`
class FakeElement {
  constructor(id){
    this.id = id || '';
    this.tagName = String(id || 'div').toUpperCase();
    this.dataset = {}; this.style = {}; this.children = []; this.rows = []; this.options = [];
    this.value = ''; this.checked = false; this.disabled = false; this.hidden = false;
    this.textContent = ''; this.listeners = {}; this.attrs = {}; this.isConnected = true;
    this.open = false; this.focused = false; this.parentNode = null;
    this.classList = {add(){}, remove(){}, toggle(){}, contains(){return false;}};
  }
  addEventListener(t, fn){ (this.listeners[t] ||= []).push(fn); }
  removeEventListener(t, fn){ if (this.listeners[t]) this.listeners[t] = this.listeners[t].filter(f => f !== fn); }
  setAttribute(k, v){ this.attrs[k] = String(v); }
  getAttribute(k){ return this.attrs[k] ?? null; }
  removeAttribute(k){ delete this.attrs[k]; }
  appendChild(c){ this.children.push(c); if (c) c.parentNode = this; if (this.options) this.options.push(c); return c; }
  append(...nodos){ for (const c of nodos) this.appendChild(c); }
  replaceChildren(...nodos){ this.children = []; if (this.options) this.options = []; for (const c of nodos) this.appendChild(c); }
  insertBefore(c){ this.children.push(c); if (this.options) this.options.push(c); return c; }
  add(c){ if (c) { this.children.push(c); if (this.options) this.options.push(c); } }
  remove(){ this.isConnected = false; }
  querySelector(){ return null; }
  querySelectorAll(){ return []; }
  closest(){ return null; }
  contains(nodo){ return nodo === this || this.children.includes(nodo); }
  focus(){ this.focused = true; }
  showModal(){ this.open = true; }
  show(){ this.open = true; }
  close(){ this.open = false; for (const fn of (this.listeners.close || [])) fn({}); }
  getBoundingClientRect(){ return {left:0,right:100,top:0,bottom:100}; }
  getClientRects(){ return this.isConnected ? [{}] : []; }
}
globalThis.FakeElement = FakeElement;
function FakeOption(texto, valor){ const opcion = new FakeElement('option'); opcion.textContent = texto || ''; opcion.value = valor || ''; return opcion; }
globalThis.Option = FakeOption;
const elementos = new Map();
function el(id){ if(!elementos.has(id)) elementos.set(id, new FakeElement(id)); return elementos.get(id); }
['dialogo-config-camara','config-camara-cerrar','config-camara-cancelar','config-camara-form','config-camara-select','config-camara-permitir','config-camara-guardar','config-camara-estabilizacion','config-camara-estabilizacion-sin-modulo','config-camara-restauracion-ia','config-camara-restauracion-ayuda','config-camara-aviso','config-camara-estado','menu-toggle','estado-restauracion'].forEach(el);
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
  head: new FakeElement('head'),
  documentElement: new FakeElement('html'),
  readyState: 'complete',
  activeElement: null,
};
const almacen = new Map();
const localStorage = {getItem(k){ return almacen.has(k) ? almacen.get(k) : null; }, setItem(k,v){ almacen.set(k,String(v)); }, removeItem(k){ almacen.delete(k); }};
function cerrarMenuFlotante(){ globalThis.menuCerrado = true; }
const t = (k) => k;
const tSeguro = (k) => k;
const window = {
  addEventListener(){}, localStorage, t, tSeguro,
  location: { origin: 'http://localhost' },
  matchMedia(){ return {matches:false, addEventListener(){}}; },
  EstabilizacionImagen:{CLAVE_ESTABILIZACION:'vie_estabilizacion_imagen', estabilizacionActiva(){ return false; }, guardarEstabilizacion(v){ globalThis.estGuardada = v; return true; }},
  RestauracionBarras:{CLAVE_RESTAURACION_IA:'vie_restauracion_ia', restauracionIaActiva(){ return false; }, guardarRestauracionIa(v){ globalThis.restGuardada = v; return true; }, textoRestauracionDesactivada(){ return 'restauracion'; }, liberarModelosCargados(){}, forzarRestauracionIa(v){ globalThis.restForzada = v; }},
  CamaraDispositivo:{leerCamaraGuardada(){ return ''; }, guardarCamaraSeleccionada(v){ globalThis.camGuardada = v; return true; }, restriccionesVideoCamara(o){ return o; }, esErrorCamaraNoDisponible(){ return false; }},
  cerrarMenuFlotante,
};
const navigator = {mediaDevices:{enumerateDevices: async () => [{kind:'videoinput', deviceId:'cam-a', label:'Cam A'}], getUserMedia: async () => ({getTracks(){ return [{stop(){}}]; }}), addEventListener(){}}};
globalThis.window = window; globalThis.document = document; globalThis.localStorage = localStorage; globalThis.navigator = navigator; globalThis.Element = FakeElement; globalThis.HTMLElement = FakeElement; globalThis.cerrarMenuFlotante = cerrarMenuFlotante; globalThis.t = t; globalThis.tSeguro = tSeguro;
`, ctx);
vm.runInContext(codigo, ctx);
const api = ctx.window.ConfiguracionCamara;
const dialog = ctx.document.getElementById('dialogo-config-camara');
const toggle = ctx.document.getElementById('menu-toggle');
const disparador = new ctx.FakeElement('menu-cam');
disparador.closest = (sel) => sel === '[data-abrir-config-camara]' ? disparador : null;
if (!focoDisparador) disparador.getClientRects = () => [];
for (const fn of ctx.document.listeners.click || []) fn({target: disparador});
setTimeout(() => {
  const select = ctx.document.getElementById('config-camara-select');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const form = ctx.document.getElementById('config-camara-form');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const salida = {
    api_completa: Boolean(api && typeof api.inicializar === 'function' && typeof api.abrir === 'function' && typeof api.cerrar === 'function'),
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
    salida.submit_error = String(err && err.stack || err);
  }
  salida.cerrado = !dialog.open;
  salida.camara_guardada = ctx.camGuardada;
  salida.estabilizacion_guardada = ctx.estGuardada;
  salida.foco_toggle = Boolean(toggle.focused);
  salida.foco_disparador = Boolean(disparador.focused);
  console.log(JSON.stringify(salida));
}, 60);
"""

SIN_CONTROLES_SCRIPT = r"""
const fs = require('fs');
const vm = require('vm');
const codigo = fs.readFileSync(process.argv[1], 'utf8');
const noop = () => {};
function nodo(){
  return {
    style:{}, dataset:{}, children:[],
    classList:{add:noop, remove:noop, toggle:noop, contains:() => false},
    addEventListener:noop, removeEventListener:noop,
    setAttribute:noop, getAttribute:() => null, removeAttribute:noop,
    appendChild:noop, append:noop, replaceChildren:noop, remove:noop,
    querySelector:() => null, querySelectorAll:() => [], closest:() => null,
    focus:noop, showModal:noop, close:noop, contains:() => false,
    getClientRects:() => [], getBoundingClientRect:() => ({left:0,right:0,top:0,bottom:0}),
  };
}
const document = {
  getElementById:() => null, querySelector:() => null, querySelectorAll:() => [],
  addEventListener:noop, removeEventListener:noop, createElement:nodo,
  body:nodo(), head:nodo(), documentElement:nodo(), readyState:'complete', activeElement:null,
};
const localStorage = {getItem:() => null, setItem:noop, removeItem:noop};
const t = (k) => k;
const tSeguro = (k) => k;
const window = {
  addEventListener:noop, removeEventListener:noop, localStorage, t, tSeguro,
  location:{origin:'http://localhost'}, matchMedia:() => ({matches:false, addEventListener:noop}),
  EstabilizacionImagen:{CLAVE_ESTABILIZACION:'vie_estabilizacion_imagen', estabilizacionActiva:() => false, guardarEstabilizacion:() => true},
  CamaraDispositivo:{leerCamaraGuardada:() => '', guardarCamaraSeleccionada:() => true, restriccionesVideoCamara:(o) => o, esErrorCamaraNoDisponible:() => false},
};
const navigator = {mediaDevices:{enumerateDevices:async () => [], addEventListener:noop, getUserMedia:async () => ({getTracks:() => []})}};
const ctx = vm.createContext({window, document, navigator, localStorage, t, tSeguro, console, setTimeout, clearTimeout, setInterval, clearInterval, URL, Element:function(){}, HTMLElement:function(){}});
let error = null;
try { vm.runInContext(codigo, ctx); } catch (err) { error = String(err && err.stack || err); }
const api = ctx.window.ConfiguracionCamara;
const salida = {
  auto_sin_error: error === null,
  error,
  api_completa: Boolean(api && typeof api.inicializar === 'function' && typeof api.abrir === 'function' && typeof api.cerrar === 'function'),
};
if (!error && api) {
  try {
    api.inicializar();
    api.abrir();
    api.cerrar();
    salida.acciones_sin_error = true;
  } catch (err) {
    salida.acciones_error = String(err && err.stack || err);
  }
}
console.log(JSON.stringify(salida));
"""


def _ejecutar_dialogo(modo=None):
    args = ["node", "-e", DIALOGO_SCRIPT, "app/static/js/configuracion_camara.js"]
    if modo:
        args.append(modo)
    r = subprocess.run(args, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_dialogo_camara_guarda_cierra_y_devuelve_foco_al_menu():
    datos = _ejecutar_dialogo()
    assert datos == {
        "api_completa": True,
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
        "foco_disparador": False,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_dialogo_camara_devuelve_foco_al_disparador():
    datos = _ejecutar_dialogo("disparador")
    assert datos["abierto"] is True
    assert datos["menu_cerrado"] is True
    assert datos["submit_sin_error"] is True
    assert datos["cerrado"] is True
    assert datos["camara_guardada"] == "cam-a"
    assert datos["estabilizacion_guardada"] is True
    assert datos["foco_disparador"] is True
    assert datos["foco_toggle"] is False


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_configuracion_camara_auto_inicializa_sin_dialogo_ni_controles():
    r = subprocess.run(
        ["node", "-e", SIN_CONTROLES_SCRIPT, "app/static/js/configuracion_camara.js"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "auto_sin_error": True,
        "error": None,
        "api_completa": True,
        "acciones_sin_error": True,
    }


def test_admin_historial_incluye_menu_y_dialogo_con_estabilizacion_sin_restauracion(client):
    login(client, "admin1")
    page = client.get("/admin/historial").text
    _assert_config_en_menu(page)
    assert 'id="dialogo-config-camara"' in page
    assert 'id="config-camara-select"' in page
    assert 'id="config-camara-estabilizacion"' in page
    assert 'id="config-camara-estabilizacion-ayuda"' in page
    assert 'id="config-camara-estabilizacion-sin-modulo"' in page
    assert "/static/js/configuracion_camara.js" in page
    assert "/static/js/estabilizacion_imagen.js" in page
    assert 'id="config-camara-restauracion-ia"' not in page
    assert 'id="config-camara-restauracion-ayuda"' not in page
    assert "Restauración experimental con IA" not in page


def test_foto_camara_compartida_carga_antes_y_conserva_capture(client):
    base = open("app/templates/base.html", encoding="utf-8").read()
    assert base.index("/static/js/texto.js") < base.index("/static/js/camara_dispositivo.js")
    assert base.index("/static/js/camara_dispositivo.js") < base.index("/static/js/zoom_camara.js")
    assert base.index("/static/js/zoom_camara.js") < base.index("/static/js/foto_camara.js")
    assert base.index("/static/js/camara_dispositivo.js") < base.index("{% block scripts %}")
    assert base.index("/static/js/foto_camara.js") < base.index("{% block scripts %}")
    assert base.index("/static/js/foto_camara.js") < base.index("/static/js/configuracion_camara.js")
    assert base.index("/static/js/configuracion_camara.js") < base.index("{% block scripts %}")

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
    assert soporte.index("/static/js/configuracion_camara.js") < soporte.index("/static/js/soporte.js")
    assert guarda.index("/static/js/configuracion_camara.js") < guarda.index("/static/js/porteria.js")
    assert paquetes.index("/static/js/configuracion_camara.js") < paquetes.index("/static/js/porteria.js")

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
    assert historial.index("/static/js/configuracion_camara.js") < historial.index("/static/js/identificacion.js")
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
