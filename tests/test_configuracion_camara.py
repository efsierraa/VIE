"""Pruebas de presencia del menú de configuración de cámara en portería."""
import json
import re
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
  for (const fn of select.listeners.change || []) fn({});
  estab.checked = true;
  for (const fn of estab.listeners.change || []) fn({});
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
        "guardar_deshabilitado": True,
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

FAKE_DOM_JS = r"""
const config = globalThis.__config || {};
class FakeElement {
  constructor(id){
    this.id = id || '';
    this.tagName = String(id || 'div').toUpperCase();
    this.dataset = {}; this.style = {}; this.children = []; this.rows = []; this.options = [];
    this.value = ''; this.checked = false; this.disabled = false; this.hidden = false;
    this.textContent = ''; this.listeners = {}; this.attrs = {}; this.isConnected = true;
    this.open = false; this.focused = false; this.parentNode = null; this.nonce = '';
    this.classList = {add(){}, remove(){}, toggle(){}, contains(){return false;}};
  }
  addEventListener(t, fn){ (this.listeners[t] ||= []).push(fn); }
  removeEventListener(t, fn){ if (this.listeners[t]) this.listeners[t] = this.listeners[t].filter(f => f !== fn); }
  setAttribute(k, v){ this.attrs[k] = String(v); if (k === 'nonce') this.nonce = String(v); }
  getAttribute(k){ return this.attrs[k] ?? null; }
  removeAttribute(k){ delete this.attrs[k]; }
  appendChild(c){ this.children.push(c); if (c) c.parentNode = this; if (this.options) this.options.push(c); return c; }
  append(...nodos){ for (const c of nodos) this.appendChild(c); }
  replaceChildren(...nodos){ this.children = []; if (this.options) this.options = []; for (const c of nodos) this.appendChild(c); }
  insertBefore(c){ this.children.push(c); if (this.options) this.options.push(c); return c; }
  add(c){ if (c) { this.children.push(c); if (this.options) this.options.push(c); } }
  remove(){
    this.isConnected = false;
    if (this.parentNode && this.parentNode.children) {
      this.parentNode.children = this.parentNode.children.filter(c => c !== this);
    }
    if (this.parentNode && this.parentNode.options) {
      this.parentNode.options = this.parentNode.options.filter(c => c !== this);
    }
  }
  querySelector(){ return null; }
  querySelectorAll(){ return []; }
  closest(){ return null; }
  contains(nodo){ return nodo === this || this.children.includes(nodo); }
  focus(){
    if (config.focusLanza && this.id === config.focusLanza) throw new Error('focus');
    this.focused = true;
  }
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
if (config.sinRestauracion) elementos.delete('config-camara-restauracion-ia');
if (config.sinEstabilizacion) elementos.delete('config-camara-estabilizacion');
el('config-camara-form').setAttribute('aria-busy','false');
el('config-camara-guardar').disabled = Boolean(config.guardarInicialDeshabilitado);
if (config.estadoTextoInicial) el('estado-restauracion').textContent = config.estadoTextoInicial;
globalThis.__elementos = elementos;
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
  readyState: config.readyState || 'complete',
  activeElement: null,
  currentScript: null,
};
if (config.currentScriptNonce) {
  const propio = new FakeElement('script');
  if (config.currentScriptNonce.soloAtributo) propio.attrs.nonce = config.currentScriptNonce.valor;
  else propio.nonce = config.currentScriptNonce.valor;
  document.currentScript = propio;
}
if (config.scriptsSrc) {
  const scripts = config.scriptsSrc.map(entrada => {
    const nodo = new FakeElement('script');
    if (entrada.src !== undefined) nodo.setAttribute('src', entrada.src);
    if (entrada.nonce !== undefined) {
      if (entrada.soloAtributo) nodo.attrs.nonce = entrada.nonce;
      else nodo.nonce = entrada.nonce;
    }
    return nodo;
  });
  document.querySelectorAll = (selector) => selector === 'script[src]' ? scripts : [];
}
const almacen = new Map(Object.entries(config.localStorage || {}));
const almacenLocalFalso = {
  getItem(k){ return almacen.has(k) ? almacen.get(k) : null; },
  setItem(k,v){ almacen.set(k,String(v)); },
  removeItem(k){ almacen.delete(k); },
};
function objetoAlmacenLocal() {
  if (config.localStorageBloqueado === 'lanza') throw new Error('localStorage bloqueado');
  if (config.localStorageBloqueado === 'null') return null;
  return almacenLocalFalso;
}
globalThis.__almacen = almacen;
function cerrarMenuFlotante(){ globalThis.menuCerrado = true; }
const t = (k) => k;
const tSeguro = (k) => k;
const window = {
  addEventListener(t, fn){ (this.listeners[t] ||= []).push(fn); },
  listeners: {},
  get localStorage(){ return objetoAlmacenLocal(); }, t, tSeguro,
  location: { origin: 'http://localhost' },
  matchMedia(){ return {matches:false, addEventListener(){}}; },
  CamaraDispositivo:{
    leerCamaraGuardada(){ return almacen.get('vie_camara_id') || ''; },
    guardarCamaraSeleccionada(v){
      if (config.fallarGuardarCamara) return false;
      if (config.fallarReversionCamara) {
        globalThis.__llamadasGuardarCamara = (globalThis.__llamadasGuardarCamara || 0) + 1;
        if (globalThis.__llamadasGuardarCamara > 1) return false;
      }
      if (v) almacen.set('vie_camara_id', String(v)); else almacen.delete('vie_camara_id');
      globalThis.camGuardada = v;
      return true;
    },
    restriccionesVideoCamara(o){ return o; },
    esErrorCamaraNoDisponible(){ return false; },
  },
  cerrarMenuFlotante,
};
if (config.sinCamaraDispositivo) delete window.CamaraDispositivo;
if (!config.sinEstabilizacionModulo) {
  window.EstabilizacionImagen = {
    CLAVE_ESTABILIZACION:'vie_estabilizacion_imagen',
    estabilizacionActiva(){ return almacen.get('vie_estabilizacion_imagen') === '1'; },
    guardarEstabilizacion(v){
      if (config.fallarGuardarEstabilizacion) return false;
      if (config.fallarReversionEstabilizacion && !v) return false;
      if (config.lanzarReversionEstabilizacion && !v) throw new Error('reversion estabilizacion');
      almacen.set('vie_estabilizacion_imagen', v ? '1' : '0'); globalThis.estGuardada = v; return true;
    },
  };
}
if (!config.sinRestauracionModulo) {
  window.RestauracionBarras = {
    CLAVE_RESTAURACION_IA:'vie_restauracion_ia',
    restauracionForzadaActiva(){ return Boolean(config.restauracionForzada); },
    restauracionIaActiva(){
      if (config.restauracionForzada) return true;
      return almacen.get('vie_restauracion_ia') === '1';
    },
    guardarRestauracionIa(v){
      if (config.restauracionForzada) {
        globalThis.guardadosRestauracion = (globalThis.guardadosRestauracion || 0) + 1;
        return Boolean(v);
      }
      if (config.guardarRestauracionNulo) {
        globalThis.guardadosRestauracionNulo = (globalThis.guardadosRestauracionNulo || 0) + 1;
        return null;
      }
      if (config.guardarRestauracionCentinela) {
        globalThis.guardadosRestauracionCentinela = (globalThis.guardadosRestauracionCentinela || 0) + 1;
        if (!globalThis.__centinelaRestauracion) {
          globalThis.__centinelaRestauracion = Object.freeze({rechazo: true});
        }
        return globalThis.__centinelaRestauracion;
      }
      if (config.fallarGuardarRestauracion) return false;
      if (config.fallarGuardarRestauracionTrasEscribir) {
        almacen.set('vie_restauracion_ia', v ? '1' : '0'); globalThis.restGuardada = v; return false;
      }
      if (config.fallarReversionRestauracion && !v) return false;
      if (config.lanzarReversionRestauracion && !v) throw new Error('reversion restauracion');
      if (config.lanzarReversionRestauracionTrasEscribir && !v) {
        almacen.set('vie_restauracion_ia', '0'); globalThis.restGuardada = v;
        throw new Error('reversion restauracion');
      }
      almacen.set('vie_restauracion_ia', v ? '1' : '0'); globalThis.restGuardada = v; return true;
    },
    textoRestauracionDesactivada(){ return 'restauracion'; },
    liberarModelosCargados(){ globalThis.liberaciones = (globalThis.liberaciones || 0) + 1; },
  };
  if (config.guardarRestauracionCentinela) {
    window.RestauracionBarras.esRechazoRestauracionForzada = function (resultado) {
      globalThis.consultasRechazoRestauracion = (globalThis.consultasRechazoRestauracion || 0) + 1;
      return resultado === globalThis.__centinelaRestauracion;
    };
  }
}
const enumerar = config.dispositivos || [{kind:'videoinput', deviceId:'cam-a', label:'Cam A'}];
const enumerateDevices = config.enumerarPendiente
  ? () => new Promise((res, rej) => {
      globalThis.__enumeracionesPendientes ||= [];
      globalThis.__enumeracionesPendientes.push({res, rej});
    })
  : async () => enumerar;
const navigator = {
  mediaDevices:{
    enumerateDevices,
    getUserMedia: config.errorPermiso
      ? async () => {
          const err = new Error(config.errorPermiso);
          err.name = config.errorPermiso;
          throw err;
        }
      : config.getUserMediaPendiente
        ? () => new Promise((res, rej) => { globalThis.__resolverPermiso = res; globalThis.__rechazarPermiso = rej; })
        : async () => ({getTracks(){ return [{stop(){}}]; }}),
    addEventListener(t, fn){
      this.listeners ||= {};
      (this.listeners[t] ||= []).push(fn);
    },
  }
};
if (config.permisosCamara !== undefined) {
  navigator.permissions = {
    query(){
      if (config.permisosCamara === 'error') return Promise.reject(new Error('permissions'));
      return Promise.resolve({state: config.permisosCamara});
    },
  };
}
globalThis.window = window; globalThis.document = document;
Object.defineProperty(globalThis, 'localStorage', {
  configurable: true,
  get(){ return objetoAlmacenLocal(); },
});
globalThis.navigator = navigator; globalThis.Element = FakeElement; globalThis.HTMLElement = FakeElement;
globalThis.cerrarMenuFlotante = cerrarMenuFlotante; globalThis.t = t; globalThis.tSeguro = tSeguro;
"""


def _script_node(cuerpo: str, config: dict | None = None) -> str:
    config_json = json.dumps(config or {})
    setup = FAKE_DOM_JS.replace("globalThis.__config || {}", config_json)
    return (
        "const fs = require('fs');\n"
        "const vm = require('vm');\n"
        "const codigo = fs.readFileSync(process.argv[1], 'utf8');\n"
        f"const config = {config_json};\n"
        "const ctx = vm.createContext({console, setTimeout, clearTimeout, setInterval, clearInterval, Blob: class {}, FormData: class {}});\n"
        "if (config.sinURL) { ctx.URL = undefined; } else { ctx.URL = URL; }\n"
        f"vm.runInContext({json.dumps(setup)}, ctx);\n"
        "vm.runInContext(codigo, ctx);\n"
        + cuerpo
    )


def _ejecutar_node(script: str, *args: str, timeout: int = 30) -> dict:
    r = subprocess.run(
        ["node", "-e", script, "app/static/js/configuracion_camara.js", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_configuracion_camara_sin_var_y_apis_modernos_incompatibles():
    codigo = Path("app/static/js/configuracion_camara.js").read_text(encoding="utf-8")
    assert not re.search(r"\bvar\b", codigo)
    assert not re.search(r"\?\.|\?\?", codigo)
    base = Path("app/templates/base.html").read_text(encoding="utf-8")
    linea = next(linea for linea in base.splitlines() if "/static/js/configuracion_camara.js" in linea)
    assert '{% if medicion %} nonce="{{ csp_nonce|e }}"{% endif %}' in linea


FALLBACK_URL_SCRIPT = """
const api = ctx.window.ConfiguracionCamara;
const estado = ctx.document.getElementById('estado-restauracion');
estado.dataset.moduloRestauracion = process.argv[2];
api.abrir();
const head = ctx.document.head;
const primero = head.children[0];
const salida = {scripts: head.children.length, src: primero ? primero.src : null};
if (primero && typeof primero.onerror === 'function') primero.onerror();
console.log(JSON.stringify(salida));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        ("/static/js/restauracion_barras.js?v=123", "/static/js/restauracion_barras.js?v=123"),
        ("/static/js/restauracion_barras.js?v=123#frag", "/static/js/restauracion_barras.js?v=123"),
        ("/static/js/restauracion_barras.js", "/static/js/restauracion_barras.js"),
        ("/static/js/restauracion_barras.js?config=1", "/static/js/restauracion_barras.js?config=1"),
        ("//evil.example/static/js/restauracion_barras.js", None),
        ("/static/js/restauracion_barras.js.extra", None),
        ("/static/js/restauracion_barras.js/../otro.js", None),
        ("/static/js/../static/js/restauracion_barras.js", None),
        ("/otra/static/js/restauracion_barras.js", None),
        ("https://evil.example/static/js/restauracion_barras.js", None),
        ("/static/js/restauracion_barras.js%2e%2e", None),
        ("/static/js/%2e%2e/static/js/restauracion_barras.js", None),
        ("/static/js/restauracion_barras.js%2f..%2fotro.js", None),
        ("/static/js/restauracion_barras.js\\..\\otro.js", None),
        ("/static/js\\restauracion_barras.js", None),
        ("/static/js/restauracion_barras.js?v=1%202", None),
    ],
)
def test_url_modulo_restauracion_fallback_estricta(url, esperado):
    config = {"sinURL": True, "sinRestauracionModulo": True}
    datos = _ejecutar_node(_script_node(FALLBACK_URL_SCRIPT, config), url)
    if esperado is None:
        assert datos["scripts"] == 0
    else:
        assert datos == {"scripts": 1, "src": esperado}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize("modo_atributo", ["ausente", "vacio"])
def test_url_modulo_restauracion_usa_ruta_fija_sin_atributo(modo_atributo):
    cuerpo = """
const api = ctx.window.ConfiguracionCamara;
const estado = ctx.document.getElementById('estado-restauracion');
if (process.argv[2] === 'vacio') estado.dataset.moduloRestauracion = '';
api.abrir();
const head = ctx.document.head;
const script = head.children[0];
const salida = {
  scripts: head.children.length,
  src: script ? script.src : null,
  nonce: script ? script.nonce : null,
  attr: script ? script.getAttribute('nonce') : null,
};
if (script && typeof script.onerror === 'function') script.onerror();
console.log(JSON.stringify(salida));
"""
    config = {
        "sinURL": True,
        "sinRestauracionModulo": True,
        "currentScriptNonce": {"valor": "nonce-fijo", "soloAtributo": False},
    }
    datos = _ejecutar_node(_script_node(cuerpo, config), modo_atributo)
    assert datos == {
        "scripts": 1,
        "src": "/static/js/restauracion_barras.js",
        "nonce": "nonce-fijo",
        "attr": "nonce-fijo",
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_estado_restauracion_modulo_no_disponible_prioriza_fallo():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const estado = ctx.document.getElementById('estado-restauracion');
  const emitir = (key) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, storageArea: ctx.window.localStorage});
    }
  };
  api.abrir();
  const script = ctx.document.head.children[0];
  if (script && typeof script.onerror === 'function') script.onerror();
  await new Promise(r => setTimeout(r, 20));
  const activo = {texto: estado.textContent, oculto: estado.hidden};
  ctx.__almacen.set('vie_restauracion_ia', '0');
  emitir('vie_restauracion_ia');
  const inactivo = {texto: estado.textContent, oculto: estado.hidden};
  console.log(JSON.stringify({activo, inactivo}));
})();
"""
    config = {
        "sinRestauracionModulo": True,
        "estadoTextoInicial": "base",
        "localStorage": {"vie_restauracion_ia": "1"},
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["activo"] == {
        "texto": "js.porteria.restauracion_no_disponible",
        "oculto": False,
    }
    assert datos["inactivo"] == {"texto": "base", "oculto": False}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize("modo", ["sin_global", "parcial"])
def test_carga_restauracion_invalida_marca_fallo_en_estado(modo):
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const estado = ctx.document.getElementById('estado-restauracion');
  api.abrir();
  const script = ctx.document.head.children[0];
  if (process.argv[2] === 'parcial') {
    ctx.window.RestauracionBarras = { restauracionIaActiva(){ return true; } };
  }
  if (script && typeof script.onload === 'function') script.onload();
  await new Promise(r => setTimeout(r, 20));
  const trasCarga = { texto: estado.textContent, oculto: estado.hidden };
  api.inicializar();
  const trasInicializar = { texto: estado.textContent, oculto: estado.hidden };
  console.log(JSON.stringify({
    sinRestos: !Object.prototype.hasOwnProperty.call(ctx.window, 'RestauracionBarras'),
    trasCarga,
    trasInicializar,
  }));
})();
"""
    config = {
        "sinRestauracionModulo": True,
        "estadoTextoInicial": "base",
        "localStorage": {"vie_restauracion_ia": "1"},
    }
    datos = _ejecutar_node(_script_node(cuerpo, config), modo)
    assert datos == {
        "sinRestos": True,
        "trasCarga": {
            "texto": "js.porteria.restauracion_no_disponible",
            "oculto": False,
        },
        "trasInicializar": {
            "texto": "js.porteria.restauracion_no_disponible",
            "oculto": False,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_estado_restauracion_fallo_prioriza_sobre_texto_del_api():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const estado = ctx.document.getElementById('estado-restauracion');
  api.abrir();
  const script = ctx.document.head.children[0];
  if (script && typeof script.onerror === 'function') script.onerror();
  await new Promise(r => setTimeout(r, 20));
  ctx.window.RestauracionBarras = {
    CLAVE_RESTAURACION_IA: 'vie_restauracion_ia',
    restauracionIaActiva(){ return true; },
    guardarRestauracionIa(){ return true; },
    textoRestauracionDesactivada(){ return 'texto-api'; },
    liberarModelosCargados(){},
  };
  api.inicializar();
  console.log(JSON.stringify({
    texto: estado.textContent,
    oculto: estado.hidden,
  }));
})();
"""
    config = {
        "sinRestauracionModulo": True,
        "estadoTextoInicial": "base",
        "localStorage": {"vie_restauracion_ia": "1"},
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos == {
        "texto": "js.porteria.restauracion_no_disponible",
        "oculto": False,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize("solo_atributo", [False, True])
def test_configuracion_camara_propaga_nonce_al_script_dinamico(solo_atributo):
    config = {
        "sinRestauracionModulo": True,
        "currentScriptNonce": {"valor": "nonce-prueba", "soloAtributo": solo_atributo},
    }
    cuerpo = """
const api = ctx.window.ConfiguracionCamara;
const estado = ctx.document.getElementById('estado-restauracion');
estado.dataset.moduloRestauracion = process.argv[2];
api.abrir();
const head = ctx.document.head;
const script = head.children[0];
const salida = {
  scripts: head.children.length,
  src: script ? script.src : null,
  nonce: script ? script.nonce : null,
  attr: script ? script.getAttribute('nonce') : null,
};
if (script && typeof script.onerror === 'function') script.onerror();
console.log(JSON.stringify(salida));
"""
    datos = _ejecutar_node(
        _script_node(cuerpo, config),
        "/static/js/restauracion_barras.js?v=9",
    )
    assert datos == {
        "scripts": 1,
        "src": "/static/js/restauracion_barras.js?v=9",
        "nonce": "nonce-prueba",
        "attr": "nonce-prueba",
    }


def test_carga_pendiente_de_restauracion_ignorada_tras_cerrar():
    cuerpo = """
const api = ctx.window.ConfiguracionCamara;
const dialogo = ctx.document.getElementById('dialogo-config-camara');
const estado = ctx.document.getElementById('estado-restauracion');
estado.textContent = 'inicial';
estado.hidden = true;
estado.dataset.moduloRestauracion = '/static/js/restauracion_barras.js?v=1';
api.abrir();
const script = ctx.document.head.children[0];
const antes = {abierto: dialogo.open, script: Boolean(script), texto: estado.textContent, oculto: estado.hidden};
api.cerrar();
ctx.window.RestauracionBarras = {
  CLAVE_RESTAURACION_IA:'vie_restauracion_ia',
  restauracionIaActiva(){ return true; },
  guardarRestauracionIa(){ return true; },
  textoRestauracionDesactivada(){ return 'api'; },
  liberarModelosCargados(){},
};
if (script && typeof script.onload === 'function') script.onload();
setTimeout(() => {
  const despues = {cerrado: !dialogo.open, texto: estado.textContent, oculto: estado.hidden};
  api.abrir();
  const reabierto = {abierto: dialogo.open, texto: estado.textContent, oculto: estado.hidden};
  api.cerrar();
  console.log(JSON.stringify({antes, despues, reabierto}));
}, 20);
"""
    config = {
        "sinRestauracionModulo": True,
        "localStorage": {"vie_restauracion_ia": "1"},
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["antes"] == {
        "abierto": True,
        "script": True,
        "texto": "inicial",
        "oculto": True,
    }
    assert datos["despues"] == {"cerrado": True, "texto": "inicial", "oculto": True}
    assert datos["reabierto"] == {"abierto": True, "texto": "api", "oculto": True}


def test_fallo_restauracion_se_resetea_al_cerrar_y_sin_casilla():
    cuerpo = """
const api = ctx.window.ConfiguracionCamara;
const estado = ctx.document.getElementById('estado-restauracion');
estado.dataset.moduloRestauracion = '/otro/modulo.js';
api.abrir();
const fallo = {texto: estado.textContent, oculto: estado.hidden};
api.cerrar();
api.inicializar();
const trasCierre = {texto: estado.textContent, oculto: estado.hidden};
api.abrir();
const checkbox = ctx.document.getElementById('config-camara-restauracion-ia');
ctx.__elementos.delete('config-camara-restauracion-ia');
api.inicializar();
ctx.__elementos.set('config-camara-restauracion-ia', checkbox);
api.inicializar();
const trasSinCasilla = {texto: estado.textContent, oculto: estado.hidden};
console.log(JSON.stringify({fallo, trasCierre, trasSinCasilla}));
"""
    config = {
        "sinRestauracionModulo": True,
        "estadoTextoInicial": "base",
        "localStorage": {"vie_restauracion_ia": "1"},
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["fallo"] == {"texto": "js.porteria.restauracion_no_disponible", "oculto": False}
    assert datos["trasCierre"] == {"texto": "base", "oculto": True}
    assert datos["trasSinCasilla"] == {"texto": "base", "oculto": True}


def test_permiso_en_curso_bloquea_guardar_y_restaura_estado():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const form = ctx.document.getElementById('config-camara-form');
  const permitir = ctx.document.getElementById('config-camara-permitir');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const listo = {opciones: select.options.length, guardarDeshabilitado: guardar.disabled};
  select.value = 'cam-a';
  for (const fn of select.listeners.change || []) fn({});
  for (const fn of permitir.listeners.click || []) fn({});
  const durante = {guardarDeshabilitado: guardar.disabled, busy: form.getAttribute('aria-busy')};
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  const trasSubmit = {abierto: dialogo.open, camara: ctx.camGuardada ?? null};
  ctx.__resolverPermiso({getTracks(){ return [{stop(){}}]; }});
  await new Promise(r => setTimeout(r, 20));
  const trasPermiso = {
    abierto: dialogo.open,
    guardarDeshabilitado: guardar.disabled,
    busy: form.getAttribute('aria-busy'),
    opciones: select.options.length,
  };
  select.value = 'cam-a';
  for (const fn of select.listeners.change || []) fn({});
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  const trasGuardar = {abierto: dialogo.open, camara: ctx.camGuardada ?? null};
  console.log(JSON.stringify({listo, durante, trasSubmit, trasPermiso, trasGuardar}));
})();
"""
    config = {"getUserMediaPendiente": True}
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["listo"] == {"opciones": 2, "guardarDeshabilitado": True}
    assert datos["durante"] == {"guardarDeshabilitado": True, "busy": "true"}
    assert datos["trasSubmit"] == {"abierto": True, "camara": None}
    assert datos["trasPermiso"] == {
        "abierto": True,
        "guardarDeshabilitado": True,
        "busy": "false",
        "opciones": 2,
    }
    assert datos["trasGuardar"] == {"abierto": False, "camara": "cam-a"}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_manejar_permiso_sin_elemento_permitir_completa_flujo():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const form = ctx.document.getElementById('config-camara-form');
  const select = ctx.document.getElementById('config-camara-select');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const permitir = ctx.document.getElementById('config-camara-permitir');
  ctx.__elementos.delete('config-camara-permitir');
  for (const fn of permitir.listeners.click || []) fn({});
  const durante = {
    ausente: ctx.document.getElementById('config-camara-permitir') === null,
    token: dialogo.dataset.permisoEnCurso || '',
    busy: form.getAttribute('aria-busy'),
  };
  ctx.__resolverPermiso({getTracks(){ return [{stop(){}}]; }});
  await new Promise(r => setTimeout(r, 20));
  const tras = {
    ausente: ctx.document.getElementById('config-camara-permitir') === null,
    token: dialogo.dataset.permisoEnCurso || '',
    busy: form.getAttribute('aria-busy'),
    guardarDeshabilitado: guardar.disabled,
    opciones: select.options.length,
  };
  console.log(JSON.stringify({durante, tras}));
})();
"""
    config = {"getUserMediaPendiente": True}
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["durante"] == {"ausente": True, "token": "1", "busy": "true"}
    assert datos["tras"] == {
        "ausente": True,
        "token": "",
        "busy": "false",
        "guardarDeshabilitado": True,
        "opciones": 2,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_cambios_y_storage_durante_permiso_recalculan_guardar_sin_habilitarlo():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const permitir = ctx.document.getElementById('config-camara-permitir');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const form = ctx.document.getElementById('config-camara-form');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const emitir = (key) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, storageArea: ctx.window.localStorage});
    }
  };
  const registro = [];
  let valorDisabled = guardar.disabled;
  Object.defineProperty(guardar, 'disabled', {
    get(){ return valorDisabled; },
    set(v){
      valorDisabled = Boolean(v);
      registro.push({
        valor: valorDisabled,
        token: dialogo.dataset.permisoEnCurso || '',
        busy: form.getAttribute('aria-busy') || '',
      });
    },
  });
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  for (const fn of permitir.listeners.click || []) fn({});
  const duranteInicio = {
    guardar: guardar.disabled,
    token: dialogo.dataset.permisoEnCurso || '',
    busy: form.getAttribute('aria-busy'),
  };
  ctx.__almacen.set('vie_restauracion_ia', '1');
  emitir('vie_restauracion_ia');
  estab.checked = true;
  for (const fn of estab.listeners.change || []) fn({});
  const durante = {
    guardar: guardar.disabled,
    token: dialogo.dataset.permisoEnCurso || '',
    busy: form.getAttribute('aria-busy'),
    restauracion: rest.checked,
  };
  ctx.__resolverPermiso({getTracks(){ return [{stop(){}}]; }});
  await new Promise(r => setTimeout(r, 20));
  const tras = {
    guardar: guardar.disabled,
    token: dialogo.dataset.permisoEnCurso || '',
    busy: form.getAttribute('aria-busy'),
    restauracion: rest.checked,
    estabilizacion: estab.checked,
    opciones: select.options.length,
  };
  const habilitadoConToken = registro.some(r => r.valor === false && r.token !== '');
  console.log(JSON.stringify({
    duranteInicio,
    durante,
    tras,
    habilitadoConToken,
  }));
})();
"""
    config = {
        "getUserMediaPendiente": True,
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "0",
            "vie_estabilizacion_imagen": "0",
        },
        "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"}],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["duranteInicio"] == {
        "guardar": True,
        "token": "1",
        "busy": "true",
    }
    assert datos["durante"] == {
        "guardar": True,
        "token": "1",
        "busy": "true",
        "restauracion": False,
    }
    assert datos["tras"] == {
        "guardar": False,
        "token": "",
        "busy": "false",
        "restauracion": True,
        "estabilizacion": True,
        "opciones": 2,
    }
    assert datos["habilitadoConToken"] is False


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_storage_durante_permiso_no_resincroniza_dom_ni_carga_ni_libera():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const estado = ctx.document.getElementById('estado-restauracion');
  const form = ctx.document.getElementById('config-camara-form');
  const permitir = ctx.document.getElementById('config-camara-permitir');
  const head = ctx.document.head;
  let inyecciones = 0;
  const appendOriginal = head.appendChild.bind(head);
  head.appendChild = function (nodo) {
    inyecciones += 1;
    return appendOriginal(nodo);
  };
  const emitir = (key) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, storageArea: ctx.window.localStorage});
    }
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {
    rest: rest.checked,
    estab: estab.checked,
    camara: select.value,
    opciones: select.options.length,
    oculto: estado.hidden,
  };
  for (const fn of permitir.listeners.click || []) fn({});
  ctx.__almacen.set('vie_restauracion_ia', '0');
  ctx.__almacen.set('vie_estabilizacion_imagen', '1');
  ctx.__almacen.set('vie_camara_id', 'cam-x');
  emitir(null);
  const durante = {
    rest: rest.checked,
    estab: estab.checked,
    camara: select.value,
    opciones: select.options.length,
    faltante: select.dataset.camaraGuardadaFaltante || null,
    oculto: estado.hidden,
    inyecciones,
    liberaciones: ctx.liberaciones || 0,
    busy: form.getAttribute('aria-busy'),
    token: dialogo.dataset.permisoEnCurso || '',
    guardarDeshabilitado: ctx.document.getElementById('config-camara-guardar').disabled,
  };
  ctx.__resolverPermiso({getTracks(){ return [{stop(){}}]; }});
  await new Promise(r => setTimeout(r, 20));
  console.log(JSON.stringify({inicial, durante}));
})();
"""
    config = {
        "getUserMediaPendiente": True,
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "1",
            "vie_estabilizacion_imagen": "0",
        },
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {
        "rest": True,
        "estab": False,
        "camara": "cam-a",
        "opciones": 3,
        "oculto": True,
    }
    assert datos["durante"] == {
        "rest": True,
        "estab": False,
        "camara": "cam-a",
        "opciones": 3,
        "faltante": None,
        "oculto": True,
        "inyecciones": 0,
        "liberaciones": 0,
        "busy": "true",
        "token": "1",
        "guardarDeshabilitado": True,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_envio_sincrono_durante_permiso_no_sobrescribe_preferencias():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const form = ctx.document.getElementById('config-camara-form');
  const permitir = ctx.document.getElementById('config-camara-permitir');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const preferencias = () => ({
    abierto: dialogo.open,
    camara: ctx.__almacen.get('vie_camara_id') || '',
    restauracion: ctx.__almacen.get('vie_restauracion_ia'),
    estabilizacion: ctx.__almacen.get('vie_estabilizacion_imagen'),
    permiso: dialogo.dataset.permisoEnCurso || '',
  });
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = preferencias();
  select.value = 'cam-b';
  rest.checked = true;
  estab.checked = true;
  for (const fn of permitir.listeners.click || []) fn({});
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  const durante = preferencias();
  guardar.disabled = false;
  form.setAttribute('aria-busy', 'false');
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  const sinControles = preferencias();
  ctx.__resolverPermiso({getTracks(){ return [{stop(){}}]; }});
  await new Promise(r => setTimeout(r, 20));
  console.log(JSON.stringify({inicial, durante, sinControles}));
})();
"""
    config = {
        "getUserMediaPendiente": True,
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "0",
            "vie_estabilizacion_imagen": "0",
        },
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {
        "abierto": True,
        "camara": "cam-a",
        "restauracion": "0",
        "estabilizacion": "0",
        "permiso": "",
    }
    assert datos["durante"] == {
        "abierto": True,
        "camara": "cam-a",
        "restauracion": "0",
        "estabilizacion": "0",
        "permiso": "1",
    }
    assert datos["sinControles"] == {
        "abierto": True,
        "camara": "cam-a",
        "restauracion": "0",
        "estabilizacion": "0",
        "permiso": "1",
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_flujo_permiso_viejo_no_pisa_estado_tras_cerrar_y_reabrir():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const permitir = ctx.document.getElementById('config-camara-permitir');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const form = ctx.document.getElementById('config-camara-form');
  const estado = () => ({
    abierto: dialogo.open,
    permitirDeshabilitado: permitir.disabled,
    busy: form.getAttribute('aria-busy'),
    guardarDeshabilitado: guardar.disabled,
    token: dialogo.dataset.permisoEnCurso || '',
  });
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  for (const fn of permitir.listeners.click || []) fn({});
  const resolverViejo = ctx.__resolverPermiso;
  const tokenViejo = dialogo.dataset.permisoEnCurso || '';
  api.cerrar();
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  for (const fn of permitir.listeners.click || []) fn({});
  const resolverNuevo = ctx.__resolverPermiso;
  const tokenNuevo = dialogo.dataset.permisoEnCurso || '';
  const antesViejo = estado();
  resolverViejo({getTracks(){ return [{stop(){}}]; }});
  await new Promise(r => setTimeout(r, 20));
  const trasViejo = estado();
  resolverNuevo({getTracks(){ return [{stop(){}}]; }});
  await new Promise(r => setTimeout(r, 20));
  const trasNuevo = estado();
  console.log(JSON.stringify({
    tokenViejo,
    tokenNuevo,
    antesViejo,
    trasViejo,
    trasNuevo,
  }));
})();
"""
    config = {
        "getUserMediaPendiente": True,
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["tokenViejo"] == "1"
    assert datos["tokenNuevo"] == "2"
    assert datos["antesViejo"] == {
        "abierto": True,
        "permitirDeshabilitado": True,
        "busy": "true",
        "guardarDeshabilitado": True,
        "token": "2",
    }
    assert datos["trasViejo"] == {
        "abierto": True,
        "permitirDeshabilitado": True,
        "busy": "true",
        "guardarDeshabilitado": True,
        "token": "2",
    }
    assert datos["trasNuevo"] == {
        "abierto": True,
        "permitirDeshabilitado": False,
        "busy": "false",
        "guardarDeshabilitado": True,
        "token": "",
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_permiso_viejo_rechazado_no_borra_token_nuevo_ni_restaura_controles():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const permitir = ctx.document.getElementById('config-camara-permitir');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const form = ctx.document.getElementById('config-camara-form');
  const estado = () => ({
    abierto: dialogo.open,
    token: dialogo.dataset.permisoEnCurso || '',
    permitirDeshabilitado: permitir.disabled,
    guardarDeshabilitado: guardar.disabled,
    busy: form.getAttribute('aria-busy'),
  });
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  for (const fn of permitir.listeners.click || []) fn({});
  const tokenViejo = dialogo.dataset.permisoEnCurso || '';
  const rechazarViejo = ctx.__rechazarPermiso;
  api.cerrar();
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  for (const fn of permitir.listeners.click || []) fn({});
  const tokenNuevo = dialogo.dataset.permisoEnCurso || '';
  const resolverNuevo = ctx.__resolverPermiso;
  rechazarViejo(new Error('AbortError'));
  await new Promise(r => setTimeout(r, 20));
  const trasViejo = estado();
  resolverNuevo({getTracks(){ return [{stop(){}}]; }});
  await new Promise(r => setTimeout(r, 20));
  const trasNuevo = estado();
  console.log(JSON.stringify({tokenViejo, tokenNuevo, trasViejo, trasNuevo}));
})();
"""
    config = {
        "getUserMediaPendiente": True,
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["tokenViejo"] == "1"
    assert datos["tokenNuevo"] == "2"
    assert datos["trasViejo"] == {
        "abierto": True,
        "token": "2",
        "permitirDeshabilitado": True,
        "guardarDeshabilitado": True,
        "busy": "true",
    }
    assert datos["trasNuevo"] == {
        "abierto": True,
        "token": "",
        "permitirDeshabilitado": False,
        "guardarDeshabilitado": True,
        "busy": "false",
    }


def test_storage_resincroniza_camara_salvo_seleccion_editada():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  const listeners = ctx.window.listeners.storage || [];
  const emitir = () => { for (const fn of listeners) fn({key: 'vie_camara_id', storageArea: ctx.window.localStorage}); };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {valor: select.value, opciones: select.options.length};
  ctx.__almacen.set('vie_camara_id', 'cam-b');
  emitir();
  const externo = {valor: select.value, editado: select.dataset.editado || null};
  select.value = 'cam-a';
  for (const fn of select.listeners.change || []) fn({});
  emitir();
  const editado = {valor: select.value, editado: select.dataset.editado || null};
  api.cerrar();
  ctx.__almacen.set('vie_camara_id', 'no-existe');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const faltante = {
    valor: select.value,
    faltante: select.dataset.camaraGuardadaFaltante || null,
    aviso: aviso.hidden ? '' : aviso.textContent,
  };
  ctx.__almacen.set('vie_camara_id', 'cam-b');
  emitir();
  const recuperado = {
    valor: select.value,
    faltante: select.dataset.camaraGuardadaFaltante || null,
    avisoOculto: aviso.hidden,
    abierto: dialogo.open,
  };
  console.log(JSON.stringify({inicial, externo, editado, faltante, recuperado}));
})();
"""
    config = {
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ]
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {"valor": "", "opciones": 3}
    assert datos["externo"] == {"valor": "cam-b", "editado": None}
    assert datos["editado"] == {"valor": "cam-a", "editado": "1"}
    assert datos["faltante"] == {
        "valor": "",
        "faltante": "1",
        "aviso": "js.porteria.camara_guardada_no_disponible",
    }
    assert datos["recuperado"] == {
        "valor": "cam-b",
        "faltante": None,
        "avisoOculto": True,
        "abierto": True,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize(
    ("config", "esperado"),
    [
        (
            {
                "permisosCamara": "granted",
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": ""}],
            },
            {
                "opciones": 2,
                "select_deshabilitado": False,
                "permitir_oculto": True,
                "guardar_deshabilitado": True,
                "estado": "js.porteria.una_camara",
            },
        ),
        (
            {
                "permisosCamara": "prompt",
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": ""}],
            },
            {
                "opciones": 2,
                "select_deshabilitado": False,
                "permitir_oculto": False,
                "guardar_deshabilitado": True,
                "estado": "js.porteria.una_camara_con_nombre",
            },
        ),
        (
            {
                "permisosCamara": "denied",
                "dispositivos": [],
            },
            {
                "opciones": 1,
                "select_deshabilitado": True,
                "permitir_oculto": False,
                "guardar_deshabilitado": True,
                "estado": "js.porteria.sin_permiso_camara",
            },
        ),
        (
            {
                "permisosCamara": "granted",
                "dispositivos": [],
            },
            {
                "opciones": 1,
                "select_deshabilitado": True,
                "permitir_oculto": True,
                "guardar_deshabilitado": True,
                "estado": "js.porteria.ninguna_camara",
            },
        ),
        (
            {
                "permisosCamara": "error",
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": ""}],
            },
            {
                "opciones": 2,
                "select_deshabilitado": False,
                "permitir_oculto": False,
                "guardar_deshabilitado": True,
                "estado": "js.porteria.una_camara_con_nombre",
            },
        ),
    ],
)
def test_etiquetas_vacias_distingue_estado_de_permiso(config, esperado):
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const permitir = ctx.document.getElementById('config-camara-permitir');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const estado = ctx.document.getElementById('config-camara-estado');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  console.log(JSON.stringify({
    abierto: dialogo.open,
    opciones: select.options.length,
    select_deshabilitado: select.disabled,
    permitir_oculto: permitir.hidden,
    guardar_deshabilitado: guardar.disabled,
    estado: estado.textContent,
  }));
})();
"""
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["abierto"] is True
    datos.pop("abierto")
    assert datos == esperado


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize(
    ("config", "esperado"),
    [
        (
            {
                "errorPermiso": "NotFoundError",
                "focusLanza": "config-camara-cerrar",
                "sinRestauracion": True,
                "sinEstabilizacion": True,
                "dispositivos": [],
            },
            {
                "abierto": True,
                "permitir_deshabilitado": False,
                "permitir_oculto": True,
                "busy": "false",
                "guardar_deshabilitado": True,
                "estado": "js.porteria.ninguna_camara",
            },
        ),
        (
            {
                "errorPermiso": "NotAllowedError",
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": ""}],
            },
            {
                "abierto": True,
                "permitir_deshabilitado": False,
                "permitir_oculto": False,
                "busy": "false",
                "guardar_deshabilitado": True,
                "estado": "js.porteria.sin_permiso_camara",
            },
        ),
        (
            {
                "errorPermiso": "OverconstrainedError",
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": ""}],
            },
            {
                "abierto": True,
                "permitir_deshabilitado": False,
                "permitir_oculto": False,
                "busy": "false",
                "guardar_deshabilitado": True,
                "estado": "js.porteria.no_acceder_camara",
            },
        ),
        (
            {
                "errorPermiso": "AbortError",
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": ""}],
            },
            {
                "abierto": True,
                "permitir_deshabilitado": False,
                "permitir_oculto": False,
                "busy": "false",
                "guardar_deshabilitado": True,
                "estado": "js.porteria.no_acceder_camara",
            },
        ),
    ],
)
def test_manejar_permiso_limpia_estado_en_finally(config, esperado):
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const permitir = ctx.document.getElementById('config-camara-permitir');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const form = ctx.document.getElementById('config-camara-form');
  const estado = ctx.document.getElementById('config-camara-estado');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  for (const fn of permitir.listeners.click || []) fn({});
  await new Promise(r => setTimeout(r, 20));
  console.log(JSON.stringify({
    abierto: dialogo.open,
    permitir_deshabilitado: permitir.disabled,
    permitir_oculto: permitir.hidden,
    busy: form.getAttribute('aria-busy'),
    guardar_deshabilitado: guardar.disabled,
    estado: estado.textContent,
  }));
})();
"""
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos == esperado


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize(
    ("config", "esperado"),
    [
        (
            {
                "errorPermiso": "NotAllowedError",
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"}],
            },
            {
                "abierto": True,
                "permitir_deshabilitado": False,
                "busy": "false",
                "guardar_deshabilitado": True,
                "token": "",
                "estado": "js.porteria.sin_permiso_camara",
            },
        ),
        (
            {
                "errorPermiso": "SecurityError",
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"}],
            },
            {
                "abierto": True,
                "permitir_deshabilitado": False,
                "busy": "false",
                "guardar_deshabilitado": True,
                "token": "",
                "estado": "js.porteria.sin_permiso_camara",
            },
        ),
        (
            {
                "errorPermiso": "AbortError",
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"}],
            },
            {
                "abierto": True,
                "permitir_deshabilitado": False,
                "busy": "false",
                "guardar_deshabilitado": True,
                "token": "",
                "estado": "js.porteria.no_acceder_camara",
            },
        ),
        (
            {
                "errorPermiso": "OverconstrainedError",
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"}],
            },
            {
                "abierto": True,
                "permitir_deshabilitado": False,
                "busy": "false",
                "guardar_deshabilitado": True,
                "token": "",
                "estado": "js.porteria.no_acceder_camara",
            },
        ),
        (
            {
                "errorPermiso": "NotAllowedError",
                "dispositivos": [],
                "localStorage": {"vie_restauracion_ia": "1"},
            },
            {
                "abierto": True,
                "permitir_deshabilitado": False,
                "busy": "false",
                "guardar_deshabilitado": True,
                "token": "",
                "estado": "js.porteria.sin_permiso_camara",
            },
        ),
        (
            {
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"}],
            },
            {
                "abierto": True,
                "permitir_deshabilitado": False,
                "busy": "false",
                "guardar_deshabilitado": True,
                "token": "",
                "estado": "js.porteria.una_camara",
            },
        ),
    ],
)
def test_manejar_permiso_recalcula_guardar_tras_error_o_exito(config, esperado):
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const permitir = ctx.document.getElementById('config-camara-permitir');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const form = ctx.document.getElementById('config-camara-form');
  const estado = ctx.document.getElementById('config-camara-estado');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  guardar.disabled = true;
  for (const fn of permitir.listeners.click || []) fn({});
  await new Promise(r => setTimeout(r, 20));
  console.log(JSON.stringify({
    abierto: dialogo.open,
    permitir_deshabilitado: permitir.disabled,
    busy: form.getAttribute('aria-busy'),
    guardar_deshabilitado: guardar.disabled,
    token: dialogo.dataset.permisoEnCurso || '',
    estado: estado.textContent,
  }));
})();
"""
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos == esperado


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize(
    ("config", "esperado"),
    [
        (
            {"fallarGuardarEstabilizacion": True},
            {
                "abierto": True,
                "camara": "cam-a",
                "estabilizacion": "0",
                "restauracion": "0",
                "estab_checked": False,
                "rest_checked": False,
                "aviso": "js.porteria.no_guardar_estabilizacion",
                "liberaciones": 0,
            },
        ),
        (
            {"fallarGuardarRestauracion": True},
            {
                "abierto": True,
                "camara": "cam-a",
                "estabilizacion": "0",
                "restauracion": "0",
                "estab_checked": False,
                "rest_checked": False,
                "aviso": "js.porteria.no_guardar_restauracion",
                "liberaciones": 0,
            },
        ),
        (
            {"fallarGuardarCamara": True},
            {
                "abierto": True,
                "camara": "cam-a",
                "estabilizacion": "0",
                "restauracion": "0",
                "estab_checked": False,
                "rest_checked": False,
                "aviso": "js.porteria.no_guardar_preferencia",
                "liberaciones": 1,
            },
        ),
        (
            {},
            {
                "abierto": False,
                "camara": "cam-b",
                "estabilizacion": "1",
                "restauracion": "1",
                "estab_checked": True,
                "rest_checked": True,
                "aviso": "",
                "liberaciones": 0,
            },
        ),
    ],
)
def test_envio_revierte_todas_las_preferencias_aplicadas(config, esperado):
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const form = ctx.document.getElementById('config-camara-form');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  estab.checked = true;
  for (const fn of estab.listeners.change || []) fn({});
  rest.checked = true;
  for (const fn of rest.listeners.change || []) fn({});
  select.value = 'cam-b';
  for (const fn of select.listeners.change || []) fn({});
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  console.log(JSON.stringify({
    abierto: dialogo.open,
    camara: ctx.__almacen.get('vie_camara_id') || '',
    estabilizacion: ctx.__almacen.get('vie_estabilizacion_imagen'),
    restauracion: ctx.__almacen.get('vie_restauracion_ia'),
    estab_checked: estab.checked,
    rest_checked: rest.checked,
    aviso: aviso.hidden ? '' : aviso.textContent,
    liberaciones: ctx.liberaciones || 0,
  }));
})();
"""
    config_con_previas = {
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_estabilizacion_imagen": "0",
            "vie_restauracion_ia": "0",
        },
    }
    config_con_previas.update(config)
    datos = _ejecutar_node(_script_node(cuerpo, config_con_previas))
    assert datos == esperado


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize(
    ("config", "esperado"),
    [
        (
            {
                "fallarGuardarRestauracion": True,
                "fallarReversionEstabilizacion": True,
            },
            {
                "abierto": True,
                "camara": "cam-a",
                "estabilizacion": "1",
                "restauracion": "0",
                "estab_checked": True,
                "rest_checked": False,
                "aviso": "js.porteria.reversion_incompleta",
            },
        ),
        (
            {
                "fallarGuardarCamara": True,
                "fallarReversionRestauracion": True,
            },
            {
                "abierto": True,
                "camara": "cam-a",
                "estabilizacion": "0",
                "restauracion": "1",
                "estab_checked": False,
                "rest_checked": True,
                "aviso": "js.porteria.reversion_incompleta",
            },
        ),
    ],
)
def test_envio_avisa_cuando_falla_la_reversion(config, esperado):
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const form = ctx.document.getElementById('config-camara-form');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  estab.checked = true;
  for (const fn of estab.listeners.change || []) fn({});
  rest.checked = true;
  for (const fn of rest.listeners.change || []) fn({});
  select.value = 'cam-b';
  for (const fn of select.listeners.change || []) fn({});
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  console.log(JSON.stringify({
    abierto: dialogo.open,
    camara: ctx.__almacen.get('vie_camara_id') || '',
    estabilizacion: ctx.__almacen.get('vie_estabilizacion_imagen'),
    restauracion: ctx.__almacen.get('vie_restauracion_ia'),
    estab_checked: estab.checked,
    rest_checked: rest.checked,
    aviso: aviso.hidden ? '' : aviso.textContent,
  }));
})();
"""
    config_con_previas = {
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_estabilizacion_imagen": "0",
            "vie_restauracion_ia": "0",
        },
    }
    config_con_previas.update(config)
    datos = _ejecutar_node(_script_node(cuerpo, config_con_previas))
    assert datos == esperado


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize(
    ("caso", "config_extra", "esperado"),
    [
        (
            "estabilizacion",
            {},
            {
                "abierto": True,
                "camara": "cam-a",
                "restauracion": "0",
                "estabilizacion": "0",
                "rest_checked": False,
                "estab_checked": True,
                "aviso": "js.porteria.estabilizacion_no_cambiar",
            },
        ),
        (
            "restauracion",
            {},
            {
                "abierto": True,
                "camara": "cam-a",
                "restauracion": "0",
                "estabilizacion": "0",
                "rest_checked": True,
                "estab_checked": False,
                "aviso": "js.porteria.restauracion_no_cambiar",
            },
        ),
        (
            "forzada",
            {"restauracionForzada": True},
            {
                "abierto": False,
                "camara": "cam-b",
                "restauracion": "0",
                "estabilizacion": "0",
                "rest_checked": True,
                "estab_checked": False,
                "aviso": "",
            },
        ),
    ],
)
def test_envio_valida_casillas_deshabilitadas_con_diferencia(caso, config_extra, esperado):
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const form = ctx.document.getElementById('config-camara-form');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  select.value = 'cam-b';
  for (const fn of select.listeners.change || []) fn({});
  if (process.argv[2] === 'estabilizacion') {
    estab.disabled = true;
    estab.checked = true;
  } else if (process.argv[2] === 'restauracion') {
    rest.disabled = true;
    rest.checked = true;
  } else if (process.argv[2] === 'forzada') {
    rest.disabled = true;
    rest.checked = false;
  }
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  console.log(JSON.stringify({
    abierto: dialogo.open,
    camara: ctx.__almacen.get('vie_camara_id') || '',
    restauracion: ctx.__almacen.get('vie_restauracion_ia'),
    estabilizacion: ctx.__almacen.get('vie_estabilizacion_imagen'),
    rest_checked: rest.checked,
    estab_checked: estab.checked,
    aviso: aviso.hidden ? '' : aviso.textContent,
  }));
})();
"""
    config = {
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "0",
            "vie_estabilizacion_imagen": "0",
        },
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    config.update(config_extra)
    datos = _ejecutar_node(_script_node(cuerpo, config), caso)
    assert datos == esperado


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_envio_con_restauracion_forzada_no_guarda_ni_avisa():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const form = ctx.document.getElementById('config-camara-form');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  rest.checked = false;
  for (const fn of rest.listeners.change || []) fn({});
  guardar.disabled = false;
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  console.log(JSON.stringify({
    abierto: dialogo.open,
    aviso: aviso.hidden ? '' : aviso.textContent,
    guardados: ctx.guardadosRestauracion || 0,
    restauracion: ctx.__almacen.get('vie_restauracion_ia'),
    forzada: ctx.window.RestauracionBarras.restauracionForzadaActiva(),
    rest_checked: rest.checked,
  }));
})();
"""
    config = {
        "restauracionForzada": True,
        "localStorage": {"vie_restauracion_ia": "0"},
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos == {
        "abierto": False,
        "aviso": "",
        "guardados": 0,
        "restauracion": "0",
        "forzada": True,
        "rest_checked": True,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_envio_con_rechazo_de_solo_lectura_no_avisa_fallo_de_almacenamiento():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const form = ctx.document.getElementById('config-camara-form');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {abierto: dialogo.open, rest: rest.checked};
  rest.checked = false;
  for (const fn of rest.listeners.change || []) fn({});
  select.value = 'cam-b';
  for (const fn of select.listeners.change || []) fn({});
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  console.log(JSON.stringify({
    inicial,
    abierto: dialogo.open,
    camara: ctx.__almacen.get('vie_camara_id') || '',
    restauracion: ctx.__almacen.get('vie_restauracion_ia'),
    rest_checked: rest.checked,
    aviso: aviso.hidden ? '' : aviso.textContent,
    guardadosNulo: ctx.guardadosRestauracionNulo || 0,
    guardados: ctx.guardadosRestauracion || 0,
    liberaciones: ctx.liberaciones || 0,
  }));
})();
"""
    config = {
        "guardarRestauracionNulo": True,
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "1",
            "vie_estabilizacion_imagen": "0",
        },
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos == {
        "inicial": {"abierto": True, "rest": True},
        "abierto": False,
        "camara": "cam-b",
        "restauracion": "1",
        "rest_checked": True,
        "aviso": "",
        "guardadosNulo": 1,
        "guardados": 0,
        "liberaciones": 0,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_envio_con_centinela_de_restauracion_forzada_no_avisa_fallo_de_almacenamiento():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const form = ctx.document.getElementById('config-camara-form');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {abierto: dialogo.open, rest: rest.checked};
  rest.checked = false;
  for (const fn of rest.listeners.change || []) fn({});
  select.value = 'cam-b';
  for (const fn of select.listeners.change || []) fn({});
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  console.log(JSON.stringify({
    inicial,
    abierto: dialogo.open,
    camara: ctx.__almacen.get('vie_camara_id') || '',
    restauracion: ctx.__almacen.get('vie_restauracion_ia'),
    rest_checked: rest.checked,
    aviso: aviso.hidden ? '' : aviso.textContent,
    guardadosCentinela: ctx.guardadosRestauracionCentinela || 0,
    guardados: ctx.guardadosRestauracion || 0,
    liberaciones: ctx.liberaciones || 0,
    consultado: (ctx.consultasRechazoRestauracion || 0) > 0,
  }));
})();
"""
    config = {
        "guardarRestauracionCentinela": True,
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "1",
            "vie_estabilizacion_imagen": "0",
        },
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos == {
        "inicial": {"abierto": True, "rest": True},
        "abierto": False,
        "camara": "cam-b",
        "restauracion": "1",
        "rest_checked": True,
        "aviso": "",
        "guardadosCentinela": 1,
        "guardados": 0,
        "liberaciones": 0,
        "consultado": True,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_soporte_solo_camara_guarda_camara_sin_controles_de_preferencias():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const form = ctx.document.getElementById('config-camara-form');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {
    abierto: dialogo.open,
    guardarDeshabilitado: guardar.disabled,
    seleccionada: select.value,
    sinRestauracion: ctx.document.getElementById('config-camara-restauracion-ia') === null,
    sinEstabilizacion: ctx.document.getElementById('config-camara-estabilizacion') === null,
  };
  select.value = 'cam-b';
  for (const fn of select.listeners.change || []) fn({});
  const trasSeleccion = {guardarDeshabilitado: guardar.disabled};
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  console.log(JSON.stringify({
    inicial,
    trasSeleccion,
    abierto: dialogo.open,
    camara: ctx.__almacen.get('vie_camara_id') || '',
    restauracion: ctx.__almacen.get('vie_restauracion_ia'),
    estabilizacion: ctx.__almacen.get('vie_estabilizacion_imagen'),
    aviso: aviso.hidden ? '' : aviso.textContent,
  }));
})();
"""
    config = {
        "sinRestauracion": True,
        "sinEstabilizacion": True,
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "1",
            "vie_estabilizacion_imagen": "1",
        },
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos == {
        "inicial": {
            "abierto": True,
            "guardarDeshabilitado": True,
            "seleccionada": "cam-a",
            "sinRestauracion": True,
            "sinEstabilizacion": True,
        },
        "trasSeleccion": {"guardarDeshabilitado": False},
        "abierto": False,
        "camara": "cam-b",
        "restauracion": "1",
        "estabilizacion": "1",
        "aviso": "",
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_carga_doble_del_controlador_es_idempotente():
    cuerpo = """
const api = ctx.window.ConfiguracionCamara;
const contar = () => ({
  mismaApi: ctx.window.ConfiguracionCamara === api,
  click: (ctx.document.listeners.click || []).length,
  storage: (ctx.window.listeners.storage || []).length,
  devicechange: ((ctx.navigator.mediaDevices.listeners || {}).devicechange || []).length,
});
const antes = contar();
vm.runInContext(codigo, ctx);
const despues = contar();
const dialogo = ctx.document.getElementById('dialogo-config-camara');
const disparador = new ctx.FakeElement('menu-cam');
disparador.closest = (sel) => sel === '[data-abrir-config-camara]' ? disparador : null;
for (const fn of ctx.document.listeners.click || []) fn({target: disparador});
console.log(JSON.stringify({antes, despues, abierto: dialogo.open}));
"""
    datos = _ejecutar_node(_script_node(cuerpo, {}))
    assert datos == {
        "antes": {"mismaApi": True, "click": 1, "storage": 1, "devicechange": 1},
        "despues": {"mismaApi": True, "click": 1, "storage": 1, "devicechange": 1},
        "abierto": True,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_storage_sin_casillas_actualiza_marcas_para_cambios_posteriores():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const estado = ctx.document.getElementById('estado-restauracion');
  const emitir = (key, newValue) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, newValue, storageArea: ctx.window.localStorage});
    }
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  ctx.__almacen.set('vie_restauracion_ia', '1');
  ctx.__almacen.set('vie_estabilizacion_imagen', '1');
  emitir('vie_restauracion_ia', '1');
  emitir('vie_estabilizacion_imagen', '1');
  const rest = new ctx.FakeElement('config-camara-restauracion-ia');
  const estab = new ctx.FakeElement('config-camara-estabilizacion');
  rest.checked = true;
  estab.checked = true;
  ctx.__elementos.set('config-camara-restauracion-ia', rest);
  ctx.__elementos.set('config-camara-estabilizacion', estab);
  estado.hidden = true;
  ctx.__almacen.set('vie_restauracion_ia', '0');
  ctx.__almacen.set('vie_estabilizacion_imagen', '0');
  emitir('vie_restauracion_ia', '0');
  emitir('vie_estabilizacion_imagen', '0');
  console.log(JSON.stringify({
    abierto: dialogo.open,
    restCheck: rest.checked,
    estabCheck: estab.checked,
    estadoOculto: estado.hidden,
    liberaciones: ctx.liberaciones || 0,
  }));
})();
"""
    config = {
        "sinRestauracion": True,
        "sinEstabilizacion": True,
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "0",
            "vie_estabilizacion_imagen": "0",
        },
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos == {
        "abierto": True,
        "restCheck": False,
        "estabCheck": False,
        "estadoOculto": False,
        "liberaciones": 1,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_storage_tras_error_de_enumeracion_no_descarta_cambio_externo_de_restauracion():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const estado = ctx.document.getElementById('estado-restauracion');
  const emitir = (key, newValue) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, newValue, storageArea: ctx.window.localStorage});
    }
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {
    abierto: dialogo.open,
    rest: rest.checked,
    estadoOculto: estado.hidden,
    liberaciones: ctx.liberaciones || 0,
  };
  ctx.__almacen.set('vie_restauracion_ia', '0');
  ctx.__enumeracionesPendientes[0].rej(new Error('sin camaras'));
  await new Promise(r => setTimeout(r, 20));
  const trasFallo = {
    rest: rest.checked,
    estadoOculto: estado.hidden,
    liberaciones: ctx.liberaciones || 0,
  };
  emitir('vie_restauracion_ia', '0');
  const trasEvento = {
    rest: rest.checked,
    estadoOculto: estado.hidden,
    estado: estado.textContent,
    liberaciones: ctx.liberaciones || 0,
  };
  console.log(JSON.stringify({inicial, trasFallo, trasEvento}));
})();
"""
    config = {
        "enumerarPendiente": True,
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "1",
            "vie_estabilizacion_imagen": "0",
        },
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {
        "abierto": True,
        "rest": True,
        "estadoOculto": True,
        "liberaciones": 0,
    }
    assert datos["trasFallo"] == {
        "rest": False,
        "estadoOculto": True,
        "liberaciones": 0,
    }
    assert datos["trasEvento"] == {
        "rest": False,
        "estadoOculto": False,
        "estado": "restauracion",
        "liberaciones": 1,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_storage_durante_carga_en_curso_se_aplica_al_terminar():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const estado = ctx.document.getElementById('estado-restauracion');
  const form = ctx.document.getElementById('config-camara-form');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const emitir = (key) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, storageArea: ctx.window.localStorage});
    }
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const duranteInicial = {
    busy: form.getAttribute('aria-busy'),
    rest: rest.checked,
    oculto: estado.hidden,
    liberaciones: ctx.liberaciones || 0,
  };
  ctx.__almacen.set('vie_restauracion_ia', '0');
  ctx.__almacen.set('vie_estabilizacion_imagen', '1');
  emitir(null);
  const durante = {
    busy: form.getAttribute('aria-busy'),
    rest: rest.checked,
    estab: estab.checked,
    oculto: estado.hidden,
    liberaciones: ctx.liberaciones || 0,
    opciones: select.options.length,
  };
  ctx.__enumeracionesPendientes[0].res([
    {kind: 'videoinput', deviceId: 'cam-a', label: 'Cam A'},
  ]);
  await new Promise(r => setTimeout(r, 20));
  const tras = {
    busy: form.getAttribute('aria-busy'),
    rest: rest.checked,
    estab: estab.checked,
    oculto: estado.hidden,
    texto: estado.textContent,
    liberaciones: ctx.liberaciones || 0,
    opciones: select.options.length,
    guardarDeshabilitado: guardar.disabled,
    abierto: dialogo.open,
  };
  emitir(null);
  const repetido = {
    liberaciones: ctx.liberaciones || 0,
    rest: rest.checked,
    estab: estab.checked,
  };
  console.log(JSON.stringify({duranteInicial, durante, tras, repetido}));
})();
"""
    config = {
        "enumerarPendiente": True,
        "estadoTextoInicial": "base",
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "1",
            "vie_estabilizacion_imagen": "0",
        },
        "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"}],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["duranteInicial"] == {
        "busy": "true",
        "rest": True,
        "oculto": True,
        "liberaciones": 0,
    }
    assert datos["durante"] == {
        "busy": "true",
        "rest": True,
        "estab": False,
        "oculto": True,
        "liberaciones": 0,
        "opciones": 1,
    }
    assert datos["tras"] == {
        "busy": "false",
        "rest": False,
        "estab": True,
        "oculto": False,
        "texto": "restauracion",
        "liberaciones": 1,
        "opciones": 2,
        "guardarDeshabilitado": True,
        "abierto": True,
    }
    assert datos["repetido"] == {"liberaciones": 1, "rest": False, "estab": True}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_storage_pendiente_no_se_pierde_ante_evento_de_clave_ajena():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const estado = ctx.document.getElementById('estado-restauracion');
  const form = ctx.document.getElementById('config-camara-form');
  const emitir = (key) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, storageArea: ctx.window.localStorage});
    }
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {
    rest: rest.checked,
    oculto: estado.hidden,
    busy: form.getAttribute('aria-busy'),
    liberaciones: ctx.liberaciones || 0,
  };
  ctx.__almacen.set('vie_restauracion_ia', '0');
  emitir('vie_restauracion_ia');
  emitir('otra_clave');
  const durante = {
    rest: rest.checked,
    oculto: estado.hidden,
    busy: form.getAttribute('aria-busy'),
    liberaciones: ctx.liberaciones || 0,
  };
  form.setAttribute('aria-busy', 'false');
  emitir('otra_clave');
  const trasAjena = {
    rest: rest.checked,
    oculto: estado.hidden,
    busy: form.getAttribute('aria-busy'),
    liberaciones: ctx.liberaciones || 0,
  };
  console.log(JSON.stringify({inicial, durante, trasAjena}));
})();
"""
    config = {
        "enumerarPendiente": True,
        "estadoTextoInicial": "base",
        "localStorage": {"vie_camara_id": "cam-a", "vie_restauracion_ia": "1"},
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {
        "rest": True,
        "oculto": True,
        "busy": "true",
        "liberaciones": 0,
    }
    assert datos["durante"] == {
        "rest": True,
        "oculto": True,
        "busy": "true",
        "liberaciones": 0,
    }
    assert datos["trasAjena"] == {
        "rest": False,
        "oculto": False,
        "busy": "false",
        "liberaciones": 1,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_storage_con_dialogo_cerrado_no_toca_dom_ni_carga_modulos():
    cuerpo = """
const api = ctx.window.ConfiguracionCamara;
const dialogo = ctx.document.getElementById('dialogo-config-camara');
const estado = ctx.document.getElementById('estado-restauracion');
const checkbox = ctx.document.getElementById('config-camara-restauracion-ia');
const select = ctx.document.getElementById('config-camara-select');
const head = ctx.document.head;
let inyecciones = 0;
const appendOriginal = head.appendChild.bind(head);
head.appendChild = function (nodo) { inyecciones += 1; return appendOriginal(nodo); };
const emitir = (key) => {
  for (const fn of ctx.window.listeners.storage || []) {
    fn({key, storageArea: ctx.window.localStorage});
  }
};
const antes = {
  abierto: dialogo.open,
  estado: estado.textContent,
  oculto: estado.hidden,
  checked: checkbox.checked,
};
ctx.__almacen.set('vie_restauracion_ia', '1');
ctx.__almacen.set('vie_camara_id', 'cam-b');
emitir('vie_restauracion_ia');
emitir(null);
const despues = {
  abierto: dialogo.open,
  estado: estado.textContent,
  oculto: estado.hidden,
  checked: checkbox.checked,
  opciones: select.options.length,
  inyecciones,
  liberaciones: ctx.liberaciones || 0,
};
console.log(JSON.stringify({antes, despues}));
"""
    config = {
        "sinRestauracionModulo": True,
        "estadoTextoInicial": "base",
        "localStorage": {"vie_restauracion_ia": "0", "vie_camara_id": "cam-a"},
        "dispositivos": [{"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"}],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["antes"] == {
        "abierto": False,
        "estado": "base",
        "oculto": False,
        "checked": False,
    }
    assert datos["despues"] == {
        "abierto": False,
        "estado": "base",
        "oculto": False,
        "checked": False,
        "opciones": 0,
        "inyecciones": 0,
        "liberaciones": 0,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_storage_repetido_con_dialogo_abierto_es_idempotente():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const estado = ctx.document.getElementById('estado-restauracion');
  const checkbox = ctx.document.getElementById('config-camara-restauracion-ia');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const emitir = (key) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, storageArea: ctx.window.localStorage});
    }
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {abierto: dialogo.open, check: checkbox.checked, liberaciones: ctx.liberaciones || 0};
  ctx.__almacen.set('vie_restauracion_ia', '1');
  emitir('vie_restauracion_ia');
  emitir('vie_restauracion_ia');
  const activa = {
    check: checkbox.checked,
    oculto: estado.hidden,
    liberaciones: ctx.liberaciones || 0,
  };
  checkbox.dataset.editado = '1';
  ctx.__almacen.set('vie_restauracion_ia', '0');
  emitir('vie_restauracion_ia');
  emitir('vie_restauracion_ia');
  const inactiva = {
    check: checkbox.checked,
    editado: checkbox.dataset.editado || null,
    oculto: estado.hidden,
    liberaciones: ctx.liberaciones || 0,
  };
  ctx.__almacen.set('vie_estabilizacion_imagen', '1');
  emitir('vie_estabilizacion_imagen');
  emitir('vie_estabilizacion_imagen');
  const estabActiva = {check: estab.checked};
  estab.dataset.editado = '1';
  ctx.__almacen.set('vie_estabilizacion_imagen', '0');
  emitir('vie_estabilizacion_imagen');
  const estabEditada = {check: estab.checked, editado: estab.dataset.editado || null};
  console.log(JSON.stringify({inicial, activa, inactiva, estabActiva, estabEditada}));
})();
"""
    config = {
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "0",
            "vie_estabilizacion_imagen": "0",
        }
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {"abierto": True, "check": False, "liberaciones": 0}
    assert datos["activa"] == {"check": True, "oculto": True, "liberaciones": 0}
    assert datos["inactiva"] == {
        "check": True,
        "editado": "1",
        "oculto": False,
        "liberaciones": 1,
    }
    assert datos["estabActiva"] == {"check": True}
    assert datos["estabEditada"] == {"check": True, "editado": "1"}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_storage_clear_resincroniza_y_es_idempotente():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const estado = ctx.document.getElementById('estado-restauracion');
  const checkbox = ctx.document.getElementById('config-camara-restauracion-ia');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const select = ctx.document.getElementById('config-camara-select');
  const emitir = (key) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, storageArea: ctx.window.localStorage});
    }
  };
  const instantanea = () => ({
    abierto: dialogo.open,
    camara: select.value,
    restCheck: checkbox.checked,
    restOculto: estado.hidden,
    restTexto: estado.textContent,
    estabCheck: estab.checked,
    liberaciones: ctx.liberaciones || 0,
  });
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = instantanea();
  ctx.__almacen.delete('vie_camara_id');
  ctx.__almacen.delete('vie_restauracion_ia');
  ctx.__almacen.delete('vie_estabilizacion_imagen');
  emitir(null);
  const trasClear = instantanea();
  emitir(null);
  const repetido = instantanea();
  console.log(JSON.stringify({inicial, trasClear, repetido}));
})();
"""
    config = {
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "1",
            "vie_estabilizacion_imagen": "1",
        },
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {
        "abierto": True,
        "camara": "cam-a",
        "restCheck": True,
        "restOculto": True,
        "restTexto": "restauracion",
        "estabCheck": True,
        "liberaciones": 0,
    }
    assert datos["trasClear"] == {
        "abierto": True,
        "camara": "",
        "restCheck": False,
        "restOculto": False,
        "restTexto": "restauracion",
        "estabCheck": False,
        "liberaciones": 1,
    }
    assert datos["repetido"] == datos["trasClear"]


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_storage_primer_evento_tras_reabrir_no_resincroniza_ni_libera():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const estado = ctx.document.getElementById('estado-restauracion');
  const checkbox = ctx.document.getElementById('config-camara-restauracion-ia');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const emitir = (key) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, storageArea: ctx.window.localStorage});
    }
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {
    restCheck: checkbox.checked,
    estabCheck: estab.checked,
    liberaciones: ctx.liberaciones || 0,
  };
  api.cerrar();
  ctx.__almacen.set('vie_restauracion_ia', '0');
  ctx.__almacen.set('vie_estabilizacion_imagen', '0');
  emitir('vie_restauracion_ia');
  emitir('vie_estabilizacion_imagen');
  const cerrado = {
    abierto: dialogo.open,
    liberaciones: ctx.liberaciones || 0,
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const reabierto = {
    restCheck: checkbox.checked,
    estabCheck: estab.checked,
    restOculto: estado.hidden,
    liberaciones: ctx.liberaciones || 0,
  };
  checkbox.checked = true;
  estab.checked = true;
  estado.hidden = true;
  emitir('vie_restauracion_ia');
  emitir('vie_estabilizacion_imagen');
  const trasPrimerEvento = {
    restCheck: checkbox.checked,
    estabCheck: estab.checked,
    restOculto: estado.hidden,
    liberaciones: ctx.liberaciones || 0,
  };
  console.log(JSON.stringify({
    inicial,
    cerrado,
    reabierto,
    trasPrimerEvento,
  }));
})();
"""
    config = {
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "1",
            "vie_estabilizacion_imagen": "1",
        },
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {
        "restCheck": True,
        "estabCheck": True,
        "liberaciones": 0,
    }
    assert datos["cerrado"] == {"abierto": False, "liberaciones": 0}
    assert datos["reabierto"] == {
        "restCheck": False,
        "estabCheck": False,
        "restOculto": False,
        "liberaciones": 0,
    }
    assert datos["trasPrimerEvento"] == {
        "restCheck": True,
        "estabCheck": True,
        "restOculto": True,
        "liberaciones": 0,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_storage_en_pestana_oculta_difiere_carga_hasta_ser_visible():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const estado = ctx.document.getElementById('estado-restauracion');
  const checkbox = ctx.document.getElementById('config-camara-restauracion-ia');
  const head = ctx.document.head;
  const emitir = (key) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, storageArea: ctx.window.localStorage});
    }
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const primero = head.children[0];
  if (primero && typeof primero.onerror === 'function') primero.onerror();
  await new Promise(r => setTimeout(r, 20));
  const trasFallo = {
    scripts: head.children.length,
    texto: estado.textContent,
    oculto: estado.hidden,
  };
  ctx.document.hidden = true;
  ctx.document.visibilityState = 'hidden';
  ctx.__almacen.set('vie_restauracion_ia', '1');
  emitir('vie_restauracion_ia');
  const oculta = {
    scripts: head.children.length,
    check: checkbox.checked,
    texto: estado.textContent,
    oculto: estado.hidden,
    abierto: dialogo.open,
  };
  ctx.document.hidden = false;
  ctx.document.visibilityState = 'visible';
  for (const fn of ctx.document.listeners.visibilitychange || []) fn({});
  await new Promise(r => setTimeout(r, 20));
  const visibleScript = head.children[0];
  const visible = {
    scripts: head.children.length,
    src: head.children[0] ? head.children[0].src : null,
    check: checkbox.checked,
  };
  if (typeof visibleScript.onerror === 'function') visibleScript.onerror();
  console.log(JSON.stringify({trasFallo, oculta, visible}));
})();
"""
    config = {
        "sinRestauracionModulo": True,
        "estadoTextoInicial": "base",
        "localStorage": {"vie_camara_id": "cam-a", "vie_restauracion_ia": "0"},
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["trasFallo"] == {
        "scripts": 0,
        "texto": "base",
        "oculto": False,
    }
    assert datos["oculta"] == {
        "scripts": 0,
        "check": True,
        "texto": "js.porteria.restauracion_no_disponible",
        "oculto": False,
        "abierto": True,
    }
    assert datos["visible"] == {
        "scripts": 1,
        "src": "/static/js/restauracion_barras.js",
        "check": True,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_storage_en_pestana_oculta_difiere_liberacion_hasta_ser_visible():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const estado = ctx.document.getElementById('estado-restauracion');
  const checkbox = ctx.document.getElementById('config-camara-restauracion-ia');
  const emitir = (key) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, storageArea: ctx.window.localStorage});
    }
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {check: checkbox.checked, liberaciones: ctx.liberaciones || 0};
  ctx.document.hidden = true;
  ctx.document.visibilityState = 'hidden';
  ctx.__almacen.set('vie_restauracion_ia', '0');
  emitir('vie_restauracion_ia');
  const oculta = {
    check: checkbox.checked,
    liberaciones: ctx.liberaciones || 0,
    texto: estado.textContent,
    oculto: estado.hidden,
  };
  ctx.document.hidden = false;
  ctx.document.visibilityState = 'visible';
  for (const fn of ctx.document.listeners.visibilitychange || []) fn({});
  const visible = {
    liberaciones: ctx.liberaciones || 0,
    texto: estado.textContent,
    oculto: estado.hidden,
  };
  console.log(JSON.stringify({inicial, oculta, visible}));
})();
"""
    config = {
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "1",
            "vie_estabilizacion_imagen": "0",
        },
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {"check": True, "liberaciones": 0}
    assert datos["oculta"] == {
        "check": False,
        "liberaciones": 0,
        "texto": "restauracion",
        "oculto": False,
    }
    assert datos["visible"] == {
        "liberaciones": 1,
        "texto": "restauracion",
        "oculto": False,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_pendiente_oculta_se_descarta_al_cerrar_y_reabrir():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const estado = ctx.document.getElementById('estado-restauracion');
  const checkbox = ctx.document.getElementById('config-camara-restauracion-ia');
  const emitir = (key) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, storageArea: ctx.window.localStorage});
    }
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  ctx.document.hidden = true;
  ctx.document.visibilityState = 'hidden';
  ctx.__almacen.set('vie_restauracion_ia', '0');
  emitir('vie_restauracion_ia');
  const oculta = {
    check: checkbox.checked,
    liberaciones: ctx.liberaciones || 0,
    texto: estado.textContent,
    oculto: estado.hidden,
  };
  api.cerrar();
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  ctx.document.hidden = false;
  ctx.document.visibilityState = 'visible';
  for (const fn of ctx.document.listeners.visibilitychange || []) fn({});
  await new Promise(r => setTimeout(r, 20));
  const visible = {
    abierto: dialogo.open,
    check: checkbox.checked,
    liberaciones: ctx.liberaciones || 0,
    texto: estado.textContent,
    oculto: estado.hidden,
  };
  console.log(JSON.stringify({oculta, visible}));
})();
"""
    config = {
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "1",
            "vie_estabilizacion_imagen": "0",
        },
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["oculta"] == {
        "check": False,
        "liberaciones": 0,
        "texto": "restauracion",
        "oculto": False,
    }
    assert datos["visible"] == {
        "abierto": True,
        "check": False,
        "liberaciones": 0,
        "texto": "restauracion",
        "oculto": False,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_dialogo_camara_cancel_nativo_cierra_y_devuelve_foco():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const toggle = ctx.document.getElementById('menu-toggle');
  const disparador = new ctx.FakeElement('menu-cam');
  disparador.closest = (sel) => sel === '[data-abrir-config-camara]' ? disparador : null;
  for (const fn of ctx.document.listeners.click || []) fn({target: disparador});
  await new Promise(r => setTimeout(r, 20));
  const abierto = dialogo.open;
  const keydownDocumento = (ctx.document.listeners.keydown || []).length;
  const keydownDialogo = (dialogo.listeners.keydown || []).length;
  let prevenido = false;
  for (const fn of dialogo.listeners.cancel || []) fn({preventDefault(){ prevenido = true; }});
  console.log(JSON.stringify({
    abierto,
    cerrado: !dialogo.open,
    prevenido,
    foco_disparador: Boolean(disparador.focused),
    foco_toggle: Boolean(toggle.focused),
    keydown_documento: keydownDocumento,
    keydown_dialogo: keydownDialogo,
  }));
})();
"""
    datos = _ejecutar_node(_script_node(cuerpo))
    assert datos == {
        "abierto": True,
        "cerrado": True,
        "prevenido": True,
        "foco_disparador": True,
        "foco_toggle": False,
        "keydown_documento": 0,
        "keydown_dialogo": 0,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_dialogo_camara_clic_fondo_solo_cierra_fuera_de_rectangulo():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const emitirClick = (x, y, target) => {
    for (const fn of dialogo.listeners.click || []) fn({target, clientX: x, clientY: y});
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  emitirClick(50, 50, dialogo);
  const dentro = dialogo.open;
  emitirClick(150, 150, dialogo);
  const fuera = dialogo.open;
  api.abrir();
  const rectOriginal = dialogo.getBoundingClientRect;
  dialogo.getBoundingClientRect = () => ({left: 0, right: 0, top: 0, bottom: 0});
  emitirClick(150, 150, dialogo);
  const sinRect = dialogo.open;
  dialogo.getBoundingClientRect = rectOriginal;
  emitirClick(150, 150, new ctx.FakeElement('span'));
  const hijo = dialogo.open;
  console.log(JSON.stringify({dentro, fuera, sinRect, hijo}));
})();
"""
    datos = _ejecutar_node(_script_node(cuerpo))
    assert datos == {"dentro": True, "fuera": False, "sinRect": True, "hijo": True}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_camara_usa_localstorage_si_falta_camara_dispositivo():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const form = ctx.document.getElementById('config-camara-form');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {valor: select.value, opciones: select.options.length};
  select.value = 'cam-b';
  for (const fn of select.listeners.change || []) fn({});
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  const guardada = {cerrado: !dialogo.open, valor: ctx.__almacen.get('vie_camara_id') || null};
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const reabierta = {valor: select.value};
  select.value = '';
  for (const fn of select.listeners.change || []) fn({});
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  const automatica = {
    cerrado: !dialogo.open,
    tiene: ctx.__almacen.has('vie_camara_id'),
    valor: select.value,
  };
  console.log(JSON.stringify({inicial, guardada, reabierta, automatica}));
})();
"""
    config = {
        "sinCamaraDispositivo": True,
        "localStorage": {"vie_camara_id": "cam-a"},
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {"valor": "cam-a", "opciones": 3}
    assert datos["guardada"] == {"cerrado": True, "valor": "cam-b"}
    assert datos["reabierta"] == {"valor": "cam-b"}
    assert datos["automatica"] == {"cerrado": True, "tiene": False, "valor": ""}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize(
    ("config", "casilla"),
    [
        (
            {
                "sinRestauracion": True,
                "sinEstabilizacion": True,
                "localStorage": {"vie_camara_id": "cam-x"},
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"}],
            },
            None,
        ),
        (
            {
                "sinRestauracion": True,
                "localStorage": {"vie_camara_id": "cam-x"},
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"}],
            },
            "estabilizacion",
        ),
        (
            {
                "sinEstabilizacion": True,
                "localStorage": {"vie_camara_id": "cam-x"},
                "dispositivos": [{"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"}],
            },
            "restauracion",
        ),
    ],
)
def test_camara_guardada_faltante_guardar_refleja_cambios_persistibles(config, casilla):
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const form = ctx.document.getElementById('config-camara-form');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {
    opciones: select.options.length,
    valor: select.value,
    faltante: select.dataset.camaraGuardadaFaltante || null,
    guardarDeshabilitado: guardar.disabled,
  };
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  const trasSubmitSinCambios = {
    abierto: dialogo.open,
    camara: ctx.__almacen.get('vie_camara_id') || '',
    restauracion: ctx.__almacen.get('vie_restauracion_ia') || null,
    estabilizacion: ctx.__almacen.get('vie_estabilizacion_imagen') || null,
  };
  let trasCambio = null;
  let trasGuardar = null;
  if (config.casilla === 'estabilizacion') {
    estab.checked = true;
    for (const fn of estab.listeners.change || []) fn({});
    trasCambio = {guardarDeshabilitado: guardar.disabled};
    for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
    trasGuardar = {
      abierto: dialogo.open,
      camara: ctx.__almacen.get('vie_camara_id') || '',
      restauracion: ctx.__almacen.get('vie_restauracion_ia') || null,
      estabilizacion: ctx.__almacen.get('vie_estabilizacion_imagen') || null,
    };
  } else if (config.casilla === 'restauracion') {
    rest.checked = true;
    for (const fn of rest.listeners.change || []) fn({});
    trasCambio = {guardarDeshabilitado: guardar.disabled};
    for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
    trasGuardar = {
      abierto: dialogo.open,
      camara: ctx.__almacen.get('vie_camara_id') || '',
      restauracion: ctx.__almacen.get('vie_restauracion_ia') || null,
      estabilizacion: ctx.__almacen.get('vie_estabilizacion_imagen') || null,
    };
  } else {
    select.value = 'cam-a';
    for (const fn of select.listeners.change || []) fn({});
    trasCambio = {guardarDeshabilitado: guardar.disabled};
    for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
    trasGuardar = {
      abierto: dialogo.open,
      camara: ctx.__almacen.get('vie_camara_id') || '',
      restauracion: ctx.__almacen.get('vie_restauracion_ia') || null,
      estabilizacion: ctx.__almacen.get('vie_estabilizacion_imagen') || null,
    };
  }
  console.log(JSON.stringify({inicial, trasSubmitSinCambios, trasCambio, trasGuardar}));
})();
"""
    config_caso = dict(config)
    config_caso["casilla"] = casilla
    datos = _ejecutar_node(_script_node(cuerpo, config_caso))
    assert datos["inicial"] == {
        "opciones": 2,
        "valor": "",
        "faltante": "1",
        "guardarDeshabilitado": True,
    }
    assert datos["trasSubmitSinCambios"] == {
        "abierto": True,
        "camara": "cam-x",
        "restauracion": None,
        "estabilizacion": None,
    }
    assert datos["trasCambio"] == {"guardarDeshabilitado": False}
    esperado = {
        "abierto": False,
        "camara": "cam-x",
        "restauracion": None,
        "estabilizacion": None,
    }
    if casilla == "estabilizacion":
        esperado["estabilizacion"] = "1"
    elif casilla == "restauracion":
        esperado["restauracion"] = "1"
    else:
        esperado["camara"] = "cam-a"
    assert datos["trasGuardar"] == esperado


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize(
    ("config_extra", "esperado"),
    [
        (
            {},
            {
                "restauracion": "0",
                "rest_checked": False,
                "aviso": "js.porteria.no_guardar_preferencia",
            },
        ),
        (
            {"fallarReversionRestauracion": True},
            {
                "restauracion": "1",
                "rest_checked": True,
                "aviso": "js.porteria.reversion_incompleta",
            },
        ),
    ],
)
def test_envio_falla_camara_tras_restauracion_con_camara_guardada_faltante(config_extra, esperado):
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const form = ctx.document.getElementById('config-camara-form');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {
    camara: select.value,
    faltante: select.dataset.camaraGuardadaFaltante || null,
    rest: rest.checked,
    opciones: select.options.length,
  };
  rest.checked = true;
  for (const fn of rest.listeners.change || []) fn({});
  select.value = 'cam-b';
  for (const fn of select.listeners.change || []) fn({});
  const antesEnvio = {
    faltante: select.dataset.camaraGuardadaFaltante || null,
    editado: select.dataset.editado || null,
    guardarDeshabilitado: guardar.disabled,
  };
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  console.log(JSON.stringify({
    inicial,
    antesEnvio,
    abierto: dialogo.open,
    camara: ctx.__almacen.get('vie_camara_id') || '',
    restauracion: ctx.__almacen.get('vie_restauracion_ia') || '',
    select_valor: select.value,
    faltante: select.dataset.camaraGuardadaFaltante || null,
    editado: select.dataset.editado || null,
    rest_checked: rest.checked,
    aviso: aviso.hidden ? '' : aviso.textContent,
    guardarDeshabilitado: guardar.disabled,
  }));
})();
"""
    config = {
        "localStorage": {"vie_camara_id": "cam-x", "vie_restauracion_ia": "0"},
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
        "fallarGuardarCamara": True,
    }
    config.update(config_extra)
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {
        "camara": "",
        "faltante": "1",
        "rest": False,
        "opciones": 3,
    }
    assert datos["antesEnvio"] == {
        "faltante": None,
        "editado": "1",
        "guardarDeshabilitado": False,
    }
    assert datos["abierto"] is True
    assert datos["camara"] == "cam-x"
    assert datos["restauracion"] == esperado["restauracion"]
    assert datos["select_valor"] == ""
    assert datos["faltante"] == "1"
    assert datos["editado"] is None
    assert datos["rest_checked"] is esperado["rest_checked"]
    assert datos["aviso"] == esperado["aviso"]
    assert datos["guardarDeshabilitado"] is True


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_abrir_por_delegacion_antes_de_inicializar_prepara_dialogo():
    cuerpo = """
(async () => {
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const form = ctx.document.getElementById('config-camara-form');
  const disparador = new ctx.FakeElement('menu-cam');
  disparador.closest = (sel) => sel === '[data-abrir-config-camara]' ? disparador : null;
  const readyState = ctx.document.readyState;
  const clickListeners = (ctx.document.listeners.click || []).length;
  for (const fn of ctx.document.listeners.click || []) fn({target: disparador});
  const abierto = dialogo.open;
  const listeners = {
    submit: (form.listeners.submit || []).length,
    close: (dialogo.listeners.close || []).length,
    cancel: (dialogo.listeners.cancel || []).length,
  };
  await new Promise(r => setTimeout(r, 20));
  select.value = 'cam-b';
  for (const fn of select.listeners.change || []) fn({});
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  console.log(JSON.stringify({
    readyState,
    clickListeners,
    abierto,
    listeners,
    cerrado: !dialogo.open,
    camara: ctx.camGuardada || '',
  }));
})();
"""
    config = {
        "readyState": "loading",
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["readyState"] == "loading"
    assert datos["clickListeners"] == 1
    assert datos["abierto"] is True
    assert datos["listeners"]["submit"] >= 1
    assert datos["listeners"]["close"] >= 1
    assert datos["listeners"]["cancel"] >= 1
    assert datos["cerrado"] is True
    assert datos["camara"] == "cam-b"


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_carga_camaras_pendiente_vieja_ignorada_tras_cerrar_y_reabrir():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const select = ctx.document.getElementById('config-camara-select');
  const estado = ctx.document.getElementById('config-camara-estado');
  const form = ctx.document.getElementById('config-camara-form');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const md = ctx.navigator.mediaDevices;
  const emitirDeviceChange = () => {
    for (const fn of (md.listeners && md.listeners.devicechange) || []) fn({});
  };
  api.abrir();
  const primera = ctx.__enumeracionesPendientes[0];
  emitirDeviceChange();
  const trasDeviceChange = {
    pendientes: ctx.__enumeracionesPendientes.length,
    estado: estado.textContent,
    busy: form.getAttribute('aria-busy'),
  };
  api.cerrar();
  api.abrir();
  const segunda = ctx.__enumeracionesPendientes[1];
  segunda.res([{kind: 'videoinput', deviceId: 'cam-nueva', label: 'Nueva'}]);
  await new Promise(r => setTimeout(r, 20));
  const trasNueva = {
    valores: select.options.map(o => o.value),
    estado: estado.textContent,
    busy: form.getAttribute('aria-busy'),
    guardarDeshabilitado: guardar.disabled,
  };
  primera.res([{kind: 'videoinput', deviceId: 'cam-vieja', label: 'Vieja'}]);
  await new Promise(r => setTimeout(r, 20));
  const trasVieja = {
    valores: select.options.map(o => o.value),
    estado: estado.textContent,
    busy: form.getAttribute('aria-busy'),
    guardarDeshabilitado: guardar.disabled,
  };
  console.log(JSON.stringify({trasDeviceChange, trasNueva, trasVieja}));
})();
"""
    datos = _ejecutar_node(_script_node(cuerpo, {"enumerarPendiente": True}))
    assert datos["trasDeviceChange"] == {
        "pendientes": 1,
        "estado": "js.porteria.comprobando_camaras",
        "busy": "true",
    }
    assert datos["trasNueva"] == {
        "valores": ["", "cam-nueva"],
        "estado": "js.porteria.una_camara",
        "busy": "false",
        "guardarDeshabilitado": True,
    }
    assert datos["trasVieja"] == datos["trasNueva"]


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_devicechange_durante_carga_vieja_no_pisa_la_nueva():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const estado = ctx.document.getElementById('config-camara-estado');
  const md = ctx.navigator.mediaDevices;
  const emitirDeviceChange = () => {
    for (const fn of (md.listeners && md.listeners.devicechange) || []) fn({});
  };
  ctx.__elementos.delete('config-camara-form');
  api.abrir();
  const primera = ctx.__enumeracionesPendientes[0];
  emitirDeviceChange();
  emitirDeviceChange();
  await new Promise(r => setTimeout(r, 70));
  const trasDeviceChange = {pendientes: ctx.__enumeracionesPendientes.length};
  const segunda = ctx.__enumeracionesPendientes[1];
  segunda.res([{kind: 'videoinput', deviceId: 'cam-nueva', label: 'Nueva'}]);
  await new Promise(r => setTimeout(r, 20));
  const trasNueva = {
    valores: select.options.map(o => o.value),
    estado: estado.textContent,
  };
  primera.res([{kind: 'videoinput', deviceId: 'cam-vieja', label: 'Vieja'}]);
  await new Promise(r => setTimeout(r, 20));
  const trasVieja = {
    valores: select.options.map(o => o.value),
    estado: estado.textContent,
    abierto: dialogo.open,
  };
  console.log(JSON.stringify({trasDeviceChange, trasNueva, trasVieja}));
})();
"""
    datos = _ejecutar_node(_script_node(cuerpo, {"enumerarPendiente": True}))
    assert datos["trasDeviceChange"] == {"pendientes": 2}
    assert datos["trasNueva"] == {
        "valores": ["", "cam-nueva"],
        "estado": "js.porteria.una_camara",
    }
    assert datos["trasVieja"] == {
        "valores": ["", "cam-nueva"],
        "estado": "js.porteria.una_camara",
        "abierto": True,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_devicechange_coalesce_rafagas_y_cancela_al_cerrar():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const md = ctx.navigator.mediaDevices;
  const original = md.enumerateDevices;
  let enumeraciones = 0;
  md.enumerateDevices = function () {
    enumeraciones += 1;
    return original.apply(this, arguments);
  };
  const emitir = () => {
    for (const fn of (md.listeners && md.listeners.devicechange) || []) fn({});
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const trasAbrir = enumeraciones;
  emitir();
  emitir();
  emitir();
  await new Promise(r => setTimeout(r, 70));
  const trasRafaga = enumeraciones;
  emitir();
  await new Promise(r => setTimeout(r, 70));
  const trasSegunda = enumeraciones;
  emitir();
  api.cerrar();
  api.abrir();
  await new Promise(r => setTimeout(r, 70));
  const trasCerrarYReabrir = enumeraciones;
  console.log(JSON.stringify({trasAbrir, trasRafaga, trasSegunda, trasCerrarYReabrir}));
})();
"""
    datos = _ejecutar_node(_script_node(cuerpo, {}))
    assert datos == {
        "trasAbrir": 1,
        "trasRafaga": 2,
        "trasSegunda": 3,
        "trasCerrarYReabrir": 4,
    }


def test_claves_compartidas_porteria_en_catalogos():
    codigo = Path("app/static/js/configuracion_camara.js").read_text(encoding="utf-8")
    claves = sorted(set(re.findall(r'texto\("(js\.porteria\.[A-Za-z0-9_]+)"', codigo)))
    assert "js.porteria.restauracion_no_disponible" in claves
    for idioma in ("es", "en", "pt", "fr"):
        catalogo = json.loads(Path(f"app/i18n/{idioma}.json").read_text(encoding="utf-8"))
        for clave in claves:
            valor = catalogo.get(clave)
            assert isinstance(valor, str) and valor.strip(), (idioma, clave)


def test_plantillas_consumidoras_incluyen_dialogo_camara_servidor():
    for plantilla in (
        "admin_historial.html",
        "developer.html",
        "guarda.html",
        "guarda_paquetes.html",
        "soporte.html",
    ):
        html = Path(f"app/templates/{plantilla}").read_text(encoding="utf-8")
        assert '{% include "_configuracion_camara.html" %}' in html, plantilla
    codigo = Path("app/static/js/configuracion_camara.js").read_text(encoding="utf-8")
    assert 'document.readyState === "loading"' in codigo
    assert 'document.addEventListener("DOMContentLoaded"' in codigo


def test_ayuda_solo_camara_definida_en_catalogos():
    plantilla = Path("app/templates/soporte.html").read_text(encoding="utf-8")
    assert "ayuda_config_camara_clave = 'config_camara.ayuda_solo_camara'" in plantilla
    for idioma in ("es", "en", "pt", "fr"):
        datos = json.loads(Path(f"app/i18n/{idioma}.json").read_text(encoding="utf-8"))
        valor = datos.get("config_camara.ayuda_solo_camara")
        assert isinstance(valor, str) and valor.strip(), idioma


def test_ayuda_sin_restauracion_definida_y_usada_en_historial(client):
    historial = Path("app/templates/admin_historial.html").read_text(encoding="utf-8")
    assert "ayuda_config_camara_clave = 'config_camara.ayuda_sin_restauracion'" in historial
    soporte = Path("app/templates/soporte.html").read_text(encoding="utf-8")
    assert "ayuda_config_camara_clave = 'config_camara.ayuda_solo_camara'" in soporte
    for idioma in ("es", "en", "pt", "fr"):
        datos = json.loads(Path(f"app/i18n/{idioma}.json").read_text(encoding="utf-8"))
        for clave in ("config_camara.ayuda_sin_restauracion", "config_camara.ayuda_solo_camara"):
            valor = datos.get(clave)
            assert isinstance(valor, str) and valor.strip(), (idioma, clave)
    login(client, "admin1")
    page = client.get("/admin/historial").text
    catalogo = json.loads(Path("app/i18n/es.json").read_text(encoding="utf-8"))
    assert catalogo["config_camara.ayuda_sin_restauracion"] in page
    assert catalogo["config_camara.ayuda"] not in page


def test_dialogo_camara_respeta_banderas_por_pagina(client):
    login(client, "guarda1")
    for ruta in ("/guarda", "/guarda/paquetes"):
        pagina = client.get(ruta).text
        assert 'id="dialogo-config-camara"' in pagina
        assert 'id="config-camara-select"' in pagina
        assert 'id="config-camara-restauracion-ia"' in pagina
        assert 'id="config-camara-restauracion-ayuda"' in pagina
        assert 'id="config-camara-estabilizacion"' in pagina
        assert 'id="config-camara-estabilizacion-ayuda"' in pagina
    soporte = client.get("/soporte").text
    assert 'id="dialogo-config-camara"' in soporte
    assert 'id="config-camara-select"' in soporte
    assert 'id="config-camara-permitir"' in soporte
    assert 'id="config-camara-restauracion-ia"' not in soporte
    assert 'id="config-camara-restauracion-ayuda"' not in soporte
    assert 'id="config-camara-estabilizacion"' not in soporte
    assert 'id="config-camara-estabilizacion-ayuda"' not in soporte
    client.get("/logout")

    login(client, "admin1")
    historial = client.get("/admin/historial").text
    assert 'id="dialogo-config-camara"' in historial
    assert 'id="config-camara-select"' in historial
    assert 'id="config-camara-restauracion-ia"' not in historial
    assert 'id="config-camara-restauracion-ayuda"' not in historial
    assert 'id="config-camara-estabilizacion"' in historial
    assert 'id="config-camara-estabilizacion-ayuda"' in historial
    client.get("/logout")

    from app.database import SessionLocal
    from app.models import User

    with SessionLocal() as db:
        usuario = db.query(User).filter(User.username == "admin1").first()
        anterior = usuario.developer_mode
        usuario.developer_mode = True
        db.commit()
    try:
        login(client, "admin1")
        developer = client.get("/developer").text
        assert 'id="dialogo-config-camara"' in developer
        assert 'id="config-camara-select"' in developer
        assert 'id="config-camara-restauracion-ia"' not in developer
        assert 'id="config-camara-restauracion-ayuda"' not in developer
        assert 'id="config-camara-estabilizacion"' in developer
        assert 'id="config-camara-estabilizacion-ayuda"' in developer
    finally:
        with SessionLocal() as db:
            usuario = db.query(User).filter(User.username == "admin1").first()
            usuario.developer_mode = anterior
            db.commit()


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize(
    ("config_extra", "esperado"),
    [
        (
            {
                "scriptsSrc": [
                    {"src": "/static/js/otro_configuracion_camara.js", "nonce": "malo"},
                    {"src": "/static/js/configuracion_camara.js.extra", "nonce": "malo2"},
                    {"src": "/otra/static/js/configuracion_camara.js", "nonce": "malo3"},
                    {"src": "/static/js/configuracion_camara.js?v=123", "nonce": "nonce-query"},
                ],
            },
            "nonce-query",
        ),
        (
            {
                "scriptsSrc": [
                    {
                        "src": "/static/js/configuracion_camara.js?v=1#frag",
                        "nonce": "nonce-atributo",
                        "soloAtributo": True,
                    },
                ],
            },
            "nonce-atributo",
        ),
        (
            {
                "scriptsSrc": [
                    {"src": "http://localhost/static/js/configuracion_camara.js?v=2", "nonce": "nonce-absoluto"},
                ],
            },
            "nonce-absoluto",
        ),
        (
            {
                "scriptsSrc": [
                    {"src": "static/js/configuracion_camara.js?rel=1", "nonce": "nonce-relativo"},
                ],
            },
            "nonce-relativo",
        ),
        (
            {
                "scriptsSrc": [
                    {"src": "/static/js/falso_configuracion_camara.js", "nonce": "nonce-falso"},
                ],
            },
            "",
        ),
        (
            {
                "sinURL": True,
                "scriptsSrc": [
                    {"src": "/static/js/falso_configuracion_camara.js", "nonce": "no"},
                    {"src": "/static/js/configuracion_camara.js?x=1", "nonce": "nonce-fallback"},
                ],
            },
            "nonce-fallback",
        ),
        (
            {
                "sinURL": True,
                "scriptsSrc": [
                    {"src": "/otra/static/js/configuracion_camara.js", "nonce": "no"},
                    {"src": "https://evil.example/static/js/configuracion_camara.js", "nonce": "no2"},
                ],
            },
            "",
        ),
    ],
)
def test_nonce_desde_script_por_ruta_exacta(config_extra, esperado):
    cuerpo = r"""
const api = ctx.window.ConfiguracionCamara;
const estado = ctx.document.getElementById('estado-restauracion');
estado.dataset.moduloRestauracion = process.argv[2];
api.abrir();
const head = ctx.document.head;
const script = head.children[0];
const salida = {
  scripts: head.children.length,
  src: script ? script.src : null,
  nonce: script ? script.nonce : null,
  attr: script ? script.getAttribute('nonce') : null,
};
if (script && typeof script.onerror === 'function') script.onerror();
console.log(JSON.stringify(salida));
"""
    config = {"sinRestauracionModulo": True}
    config.update(config_extra)
    datos = _ejecutar_node(_script_node(cuerpo, config), "/static/js/restauracion_barras.js?v=9")
    assert datos["scripts"] == 1
    assert datos["src"] == "/static/js/restauracion_barras.js?v=9"
    assert datos["nonce"] == esperado
    assert datos["attr"] == (esperado or None)


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_url_modulo_invalida_limpia_parcial_e_invalida_promesa_previa():
    cuerpo = r"""
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const estado = ctx.document.getElementById('estado-restauracion');
  const head = ctx.document.head;
  estado.dataset.moduloRestauracion = '/static/js/restauracion_barras.js?v=1';
  api.abrir();
  const primerScript = head.children[0];
  ctx.window.RestauracionBarras = { restauracionIaActiva(){ return true; } };
  api.cerrar();
  estado.dataset.moduloRestauracion = '/otro/modulo.js';
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const trasInvalida = {
    abierto: dialogo.open,
    scripts: head.children.length,
    existeParcial: Object.prototype.hasOwnProperty.call(ctx.window, 'RestauracionBarras'),
    texto: estado.textContent,
    oculto: estado.hidden,
  };
  api.cerrar();
  estado.dataset.moduloRestauracion = '/static/js/restauracion_barras.js?v=2';
  api.abrir();
  const segundoScript = head.children[head.children.length - 1];
  const reintento = {
    scripts: head.children.length,
    src: segundoScript ? segundoScript.src : null,
  };
  if (primerScript && typeof primerScript.onerror === 'function') primerScript.onerror();
  if (segundoScript && typeof segundoScript.onerror === 'function') segundoScript.onerror();
  console.log(JSON.stringify({trasInvalida, reintento}));
})();
"""
    config = {
        "sinRestauracionModulo": True,
        "localStorage": {"vie_restauracion_ia": "1"},
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["trasInvalida"] == {
        "abierto": True,
        "scripts": 1,
        "existeParcial": False,
        "texto": "js.porteria.restauracion_no_disponible",
        "oculto": False,
    }
    assert datos["reintento"] == {
        "scripts": 2,
        "src": "/static/js/restauracion_barras.js?v=2",
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_carga_restauracion_parcial_limpia_y_permite_reintento():
    cuerpo = r"""
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const estado = ctx.document.getElementById('estado-restauracion');
  estado.dataset.moduloRestauracion = '/static/js/restauracion_barras.js?v=1';
  const head = ctx.document.head;
  api.abrir();
  const primerScript = head.children[0];
  ctx.window.RestauracionBarras = {
    restauracionIaActiva(){ return true; },
    textoRestauracionDesactivada(){ return 'parcial'; },
  };
  if (primerScript && typeof primerScript.onload === 'function') primerScript.onload();
  await new Promise(r => setTimeout(r, 20));
  const trasFallo = {
    existe: Object.prototype.hasOwnProperty.call(ctx.window, 'RestauracionBarras'),
    tipo: typeof ctx.window.RestauracionBarras,
    scripts: head.children.length,
    texto: estado.textContent,
    oculto: estado.hidden,
  };
  api.cerrar();
  api.abrir();
  const segundoScript = head.children[0];
  const reintento = {
    existeScript: Boolean(segundoScript),
    src: segundoScript ? segundoScript.src : null,
  };
  const apiValida = {
    CLAVE_RESTAURACION_IA: 'vie_restauracion_ia',
    restauracionIaActiva(){ return ctx.__almacen.get('vie_restauracion_ia') === '1'; },
    guardarRestauracionIa(){ return true; },
    textoRestauracionDesactivada(){ return 'api'; },
    liberarModelosCargados(){},
  };
  ctx.window.RestauracionBarras = apiValida;
  if (segundoScript && typeof segundoScript.onload === 'function') segundoScript.onload();
  await new Promise(r => setTimeout(r, 20));
  const final = {
    abierto: dialogo.open,
    apiValida: ctx.window.RestauracionBarras === apiValida,
    texto: estado.textContent,
    oculto: estado.hidden,
    scripts: head.children.length,
  };
  console.log(JSON.stringify({trasFallo, reintento, final}));
})();
"""
    config = {"sinRestauracionModulo": True, "localStorage": {"vie_restauracion_ia": "1"}}
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["trasFallo"] == {
        "existe": False,
        "tipo": "undefined",
        "scripts": 0,
        "texto": "js.porteria.restauracion_no_disponible",
        "oculto": False,
    }
    assert datos["reintento"] == {
        "existeScript": True,
        "src": "/static/js/restauracion_barras.js?v=1",
    }
    assert datos["final"] == {
        "abierto": True,
        "apiValida": True,
        "texto": "api",
        "oculto": True,
        "scripts": 0,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_carga_restauracion_parcial_restaura_objeto_previo():
    cuerpo = r"""
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const previo = { restauracionIaActiva(){ return false; } };
  ctx.window.RestauracionBarras = previo;
  api.abrir();
  const script = ctx.document.head.children[0];
  const parcial = {
    restauracionIaActiva(){ return true; },
    textoRestauracionDesactivada(){ return 'nuevo'; },
  };
  ctx.window.RestauracionBarras = parcial;
  if (script && typeof script.onload === 'function') script.onload();
  await new Promise(r => setTimeout(r, 20));
  console.log(JSON.stringify({
    restaurado: ctx.window.RestauracionBarras === previo,
    esParcial: ctx.window.RestauracionBarras === parcial,
  }));
})();
"""
    datos = _ejecutar_node(_script_node(cuerpo, {"sinRestauracionModulo": True}))
    assert datos == {"restaurado": True, "esParcial": False}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_carga_restauracion_parcial_conserva_api_valida_concurrente():
    cuerpo = r"""
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const estado = ctx.document.getElementById('estado-restauracion');
  estado.dataset.moduloRestauracion = '/static/js/restauracion_barras.js?v=1';
  api.abrir();
  const script = ctx.document.head.children[0];
  ctx.window.RestauracionBarras = { restauracionIaActiva(){ return true; } };
  if (script && typeof script.onload === 'function') script.onload();
  const valida = {
    CLAVE_RESTAURACION_IA: 'vie_restauracion_ia',
    restauracionIaActiva(){ return false; },
    guardarRestauracionIa(){ return true; },
    textoRestauracionDesactivada(){ return 'valida'; },
    liberarModelosCargados(){},
  };
  ctx.window.RestauracionBarras = valida;
  await new Promise(r => setTimeout(r, 20));
  console.log(JSON.stringify({
    conservada: ctx.window.RestauracionBarras === valida,
    texto: estado.textContent,
  }));
})();
"""
    datos = _ejecutar_node(_script_node(cuerpo, {"sinRestauracionModulo": True}))
    assert datos == {"conservada": True, "texto": "valida"}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize("modo", ["removeChild", "textContent"])
def test_select_sin_replace_children_limpia_lista(modo):
    cuerpo = r"""
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const select = ctx.document.getElementById('config-camara-select');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  const stale = ctx.document.createElement('option');
  stale.value = 'vieja';
  stale.textContent = 'Vieja';
  select.appendChild(stale);
  select.replaceChildren = undefined;
  if (process.argv[2] === 'removeChild') {
    Object.defineProperty(select, 'firstChild', {
      configurable: true,
      get(){ return select.options.length ? select.options[0] : null; },
    });
    select.removeChild = function (nodo) {
      select.options = select.options.filter(o => o !== nodo);
      select.children = select.children.filter(c => c !== nodo);
      return nodo;
    };
  } else {
    select.removeChild = undefined;
    Object.defineProperty(select, 'textContent', {
      configurable: true,
      get(){ return ''; },
      set(){ select.options = []; select.children = []; },
    });
  }
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  console.log(JSON.stringify({
    valores: select.options.map(o => o.value),
    opciones: select.options.length,
    deshabilitado: select.disabled,
    valor: select.value,
    aviso: aviso.hidden ? '' : aviso.textContent,
  }));
})();
"""
    config = {
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config), modo)
    assert datos == {
        "valores": ["", "cam-a", "cam-b"],
        "opciones": 3,
        "deshabilitado": False,
        "valor": "",
        "aviso": "",
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize("modo", ["ignora_primera", "ignora_siempre"])
def test_select_remove_child_ignorado_usa_bucle_acotado_y_fallback(modo):
    cuerpo = r"""
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const select = ctx.document.getElementById('config-camara-select');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  const stale = ctx.document.createElement('option');
  stale.value = 'vieja';
  stale.textContent = 'Vieja';
  select.appendChild(stale);
  select.replaceChildren = undefined;
  Object.defineProperty(select, 'firstChild', {
    configurable: true,
    get(){ return select.options.length ? select.options[0] : null; },
  });
  let llamadas = 0;
  select.removeChild = function (nodo) {
    llamadas += 1;
    if (process.argv[2] === 'ignora_siempre') return nodo;
    if (process.argv[2] === 'ignora_primera' && llamadas === 1) return nodo;
    select.options = select.options.filter(o => o !== nodo);
    select.children = select.children.filter(c => c !== nodo);
    return nodo;
  };
  if (process.argv[2] === 'ignora_siempre') {
    let contenido = '';
    Object.defineProperty(select, 'textContent', {
      configurable: true,
      get(){ return contenido; },
      set(valor){ contenido = valor; select.options = []; select.children = []; },
    });
  }
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  console.log(JSON.stringify({
    valores: select.options.map(o => o.value),
    opciones: select.options.length,
    deshabilitado: select.disabled,
    valor: select.value,
    aviso: aviso.hidden ? '' : aviso.textContent,
    llamadas,
  }));
})();
"""
    config = {
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config), modo)
    assert datos["valores"] == ["", "cam-a", "cam-b"]
    assert datos["opciones"] == 3
    assert datos["deshabilitado"] is False
    assert datos["valor"] == ""
    assert datos["aviso"] == ""
    assert datos["llamadas"] >= 2


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_permiso_viejo_limpia_token_si_la_generacion_cambio_o_se_cerro():
    cuerpo = r"""
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const permitir = ctx.document.getElementById('config-camara-permitir');
  const form = ctx.document.getElementById('config-camara-form');
  dialogo.close = function () { dialogo.open = false; };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  for (const fn of permitir.listeners.click || []) fn({});
  const tokenViejo = dialogo.dataset.permisoEnCurso || '';
  api.cerrar();
  const antesResolver = {
    abierto: dialogo.open,
    token: dialogo.dataset.permisoEnCurso || '',
  };
  ctx.__resolverPermiso({getTracks(){ return [{stop(){}}]; }});
  await new Promise(r => setTimeout(r, 20));
  const trasViejo = {
    abierto: dialogo.open,
    token: dialogo.dataset.permisoEnCurso || '',
    permitirDeshabilitado: permitir.disabled,
    busy: form.getAttribute('aria-busy'),
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  for (const fn of permitir.listeners.click || []) fn({});
  const tokenNuevo = dialogo.dataset.permisoEnCurso || '';
  ctx.__resolverPermiso({getTracks(){ return [{stop(){}}]; }});
  await new Promise(r => setTimeout(r, 20));
  const trasNuevo = {
    abierto: dialogo.open,
    token: dialogo.dataset.permisoEnCurso || '',
    permitirDeshabilitado: permitir.disabled,
    busy: form.getAttribute('aria-busy'),
  };
  console.log(JSON.stringify({tokenViejo, antesResolver, trasViejo, tokenNuevo, trasNuevo}));
})();
"""
    config = {"getUserMediaPendiente": True}
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["tokenViejo"] == "1"
    assert datos["antesResolver"] == {"abierto": False, "token": "1"}
    assert datos["trasViejo"] == {
        "abierto": False,
        "token": "",
        "permitirDeshabilitado": True,
        "busy": "true",
    }
    assert datos["tokenNuevo"] == "2"
    assert datos["trasNuevo"] == {
        "abierto": True,
        "token": "",
        "permitirDeshabilitado": False,
        "busy": "false",
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize(
    ("config_extra", "esperado"),
    [
        (
            {
                "fallarGuardarRestauracion": True,
                "lanzarReversionEstabilizacion": True,
            },
            {
                "abierto": True,
                "camara": "cam-a",
                "estabilizacion": "1",
                "restauracion": "0",
                "estab_checked": True,
                "rest_checked": False,
                "select_valor": "cam-a",
                "estado_rest_oculto": False,
                "aviso": "js.porteria.reversion_incompleta",
                "guardar_deshabilitado": True,
            },
        ),
        (
            {
                "fallarGuardarCamara": True,
                "lanzarReversionRestauracionTrasEscribir": True,
            },
            {
                "abierto": True,
                "camara": "cam-a",
                "estabilizacion": "0",
                "restauracion": "0",
                "estab_checked": False,
                "rest_checked": False,
                "select_valor": "cam-a",
                "estado_rest_oculto": False,
                "aviso": "js.porteria.reversion_incompleta",
                "guardar_deshabilitado": True,
            },
        ),
        (
            {"fallarGuardarRestauracionTrasEscribir": True},
            {
                "abierto": True,
                "camara": "cam-a",
                "estabilizacion": "0",
                "restauracion": "1",
                "estab_checked": False,
                "rest_checked": True,
                "select_valor": "cam-a",
                "estado_rest_oculto": True,
                "aviso": "js.porteria.no_guardar_restauracion",
                "guardar_deshabilitado": True,
            },
        ),
    ],
)
def test_envio_fallo_con_rollback_inconsistente_resincroniza_ui(config_extra, esperado):
    cuerpo = r"""
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const form = ctx.document.getElementById('config-camara-form');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  const estadoRest = ctx.document.getElementById('estado-restauracion');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  estab.checked = true;
  for (const fn of estab.listeners.change || []) fn({});
  rest.checked = true;
  for (const fn of rest.listeners.change || []) fn({});
  select.value = 'cam-b';
  for (const fn of select.listeners.change || []) fn({});
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  console.log(JSON.stringify({
    abierto: dialogo.open,
    camara: ctx.__almacen.get('vie_camara_id') || '',
    estabilizacion: ctx.__almacen.get('vie_estabilizacion_imagen'),
    restauracion: ctx.__almacen.get('vie_restauracion_ia'),
    estab_checked: estab.checked,
    rest_checked: rest.checked,
    select_valor: select.value,
    estado_rest_oculto: estadoRest.hidden,
    aviso: aviso.hidden ? '' : aviso.textContent,
    guardar_deshabilitado: guardar.disabled,
  }));
})();
"""
    config = {
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_estabilizacion_imagen": "0",
            "vie_restauracion_ia": "0",
        },
    }
    config.update(config_extra)
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos == esperado


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_rollback_incompleto_mantiene_aviso_y_eventos_storage_reconcilian_ui_y_marcas():
    cuerpo = r"""
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const form = ctx.document.getElementById('config-camara-form');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const estado = ctx.document.getElementById('estado-restauracion');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  const emitir = (key) => {
    for (const fn of ctx.window.listeners.storage || []) {
      fn({key, storageArea: ctx.window.localStorage});
    }
  };
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  estab.checked = true;
  for (const fn of estab.listeners.change || []) fn({});
  rest.checked = true;
  for (const fn of rest.listeners.change || []) fn({});
  select.value = 'cam-b';
  for (const fn of select.listeners.change || []) fn({});
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  const trasFallo = {
    abierto: dialogo.open,
    camara: ctx.__almacen.get('vie_camara_id') || '',
    restauracion: ctx.__almacen.get('vie_restauracion_ia'),
    estabilizacion: ctx.__almacen.get('vie_estabilizacion_imagen'),
    rest_checked: rest.checked,
    estab_checked: estab.checked,
    estado_oculto: estado.hidden,
    aviso: aviso.hidden ? '' : aviso.textContent,
    guardar_deshabilitado: guardar.disabled,
    liberaciones: ctx.liberaciones || 0,
  };
  ctx.__almacen.set('vie_restauracion_ia', '0');
  ctx.__almacen.set('vie_estabilizacion_imagen', '1');
  emitir('vie_restauracion_ia');
  emitir('vie_estabilizacion_imagen');
  const trasEvento = {
    rest_checked: rest.checked,
    estab_checked: estab.checked,
    estado_oculto: estado.hidden,
    liberaciones: ctx.liberaciones || 0,
    aviso: aviso.hidden ? '' : aviso.textContent,
  };
  ctx.__almacen.set('vie_restauracion_ia', '1');
  ctx.__almacen.set('vie_estabilizacion_imagen', '0');
  emitir('vie_restauracion_ia');
  emitir('vie_estabilizacion_imagen');
  const trasReversion = {
    rest_checked: rest.checked,
    estab_checked: estab.checked,
    estado_oculto: estado.hidden,
    liberaciones: ctx.liberaciones || 0,
  };
  console.log(JSON.stringify({trasFallo, trasEvento, trasReversion}));
})();
"""
    config = {
        "fallarGuardarCamara": True,
        "fallarReversionRestauracion": True,
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "0",
            "vie_estabilizacion_imagen": "0",
        },
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["trasFallo"] == {
        "abierto": True,
        "camara": "cam-a",
        "restauracion": "1",
        "estabilizacion": "0",
        "rest_checked": True,
        "estab_checked": False,
        "estado_oculto": True,
        "aviso": "js.porteria.reversion_incompleta",
        "guardar_deshabilitado": True,
        "liberaciones": 0,
    }
    assert datos["trasEvento"] == {
        "rest_checked": False,
        "estab_checked": True,
        "estado_oculto": False,
        "liberaciones": 1,
        "aviso": "js.porteria.reversion_incompleta",
    }
    assert datos["trasReversion"] == {
        "rest_checked": True,
        "estab_checked": False,
        "estado_oculto": True,
        "liberaciones": 1,
    }


def test_mensajes_compuestos_sin_espacios_principales_en_catalogos():
    claves = (
        "js.porteria.camara_requiere_https",
        "js.porteria.no_acceder_camara",
        "js.porteria.ninguna_camara",
        "js.porteria.guardar_solo_preferencias",
        "js.porteria.guardar_solo_restauracion",
    )
    for idioma in ("es", "en", "pt", "fr"):
        catalogo = json.loads(Path(f"app/i18n/{idioma}.json").read_text(encoding="utf-8"))
        for clave in claves:
            valor = catalogo.get(clave)
            assert isinstance(valor, str) and valor.strip(), (idioma, clave)
            assert valor == valor.strip(), (idioma, clave)

NONCE_CONFIGURACION_SCRIPT = r"""
const api = ctx.window.ConfiguracionCamara;
const estado = ctx.document.getElementById('estado-restauracion');
estado.dataset.moduloRestauracion = '/static/js/restauracion_barras.js';
api.abrir();
const head = ctx.document.head;
const script = head.children[0];
const salida = {
  scripts: head.children.length,
  nonce: script ? script.nonce : null,
  attr: script ? script.getAttribute('nonce') : null,
};
if (script && typeof script.onerror === 'function') script.onerror();
console.log(JSON.stringify(salida));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize("sin_url", [False, True])
@pytest.mark.parametrize(
    "url",
    [
        "/static/js/configuracion_camara.js",
        "/static/js/configuracion_camara.js?v=1",
        "/static/js/configuracion_camara.js?v=1#frag",
        "/static/js/configuracion_camara.js#frag",
        "http://localhost/static/js/configuracion_camara.js?x=1",
        "static/js/configuracion_camara.js?rel=1",
    ],
)
def test_nonce_script_configuracion_acepta_ruta_exacta_con_consulta_y_fragmento(url, sin_url):
    config = {
        "sinRestauracionModulo": True,
        "scriptsSrc": [{"src": url, "nonce": "nonce-bueno"}],
    }
    if sin_url:
        config["sinURL"] = True
    datos = _ejecutar_node(_script_node(NONCE_CONFIGURACION_SCRIPT, config))
    assert datos == {"scripts": 1, "nonce": "nonce-bueno", "attr": "nonce-bueno"}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize("sin_url", [False, True])
@pytest.mark.parametrize(
    "url",
    [
        "/static/js/configuracion_camara.js%20",
        "/static/js/%63onfiguracion_camara.js",
        "/static/js/configuracion_camara.js?v=1%202",
        "/static/js\\configuracion_camara.js",
        "//evil.example/static/js/configuracion_camara.js",
        "//localhost/static/js/configuracion_camara.js",
        "/static/js/../static/js/configuracion_camara.js",
        "/static/js/configuracion_camara.js.extra",
        "/otra/static/js/configuracion_camara.js",
        "https://evil.example/static/js/configuracion_camara.js",
        "https://localhost/static/js/configuracion_camara.js",
    ],
)
def test_nonce_script_configuracion_rechaza_urls_invalidas(url, sin_url):
    config = {
        "sinRestauracionModulo": True,
        "scriptsSrc": [{"src": url, "nonce": "nonce-malo"}],
    }
    if sin_url:
        config["sinURL"] = True
    datos = _ejecutar_node(_script_node(NONCE_CONFIGURACION_SCRIPT, config))
    assert datos == {"scripts": 1, "nonce": "", "attr": None}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize("sin_url", [False, True])
@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        ("/static/js/restauracion_barras.js", "/static/js/restauracion_barras.js"),
        ("/static/js/restauracion_barras.js?v=123", "/static/js/restauracion_barras.js?v=123"),
        ("/static/js/restauracion_barras.js?v=123#frag", "/static/js/restauracion_barras.js?v=123"),
        (
            "http://localhost/static/js/restauracion_barras.js?v=2",
            "/static/js/restauracion_barras.js?v=2",
        ),
        ("//evil.example/static/js/restauracion_barras.js", None),
        ("//localhost/static/js/restauracion_barras.js", None),
        ("/static/js/restauracion_barras.js%2e%2e", None),
        ("/static/js/restauracion_barras.js?v=1%202", None),
        ("/static/js\\restauracion_barras.js", None),
        ("/static/js/../static/js/restauracion_barras.js", None),
        ("/static/js/restauracion_barras.js.extra", None),
        ("/otra/static/js/restauracion_barras.js", None),
        ("https://evil.example/static/js/restauracion_barras.js", None),
        ("https://localhost/static/js/restauracion_barras.js", None),
    ],
)
def test_url_modulo_restauracion_valida_mismo_origen_y_rechaza_codificaciones(url, esperado, sin_url):
    config = {"sinRestauracionModulo": True}
    if sin_url:
        config["sinURL"] = True
    datos = _ejecutar_node(_script_node(FALLBACK_URL_SCRIPT, config), url)
    if esperado is None:
        assert datos["scripts"] == 0
    else:
        assert datos == {"scripts": 1, "src": esperado}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_enfocar_inicial_soporta_dialogo_sin_dataset_o_contains_invalido():
    cuerpo = """
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const permitir = ctx.document.getElementById('config-camara-permitir');
  dialogo.dataset = undefined;
  Object.defineProperty(ctx.document, 'activeElement', {
    configurable: true,
    get(){ return permitir; },
  });
  Object.defineProperty(dialogo, 'contains', {
    configurable: true,
    value(){ throw new Error('contains inválido'); },
  });
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  console.log(JSON.stringify({
    abierto: dialogo.open,
    selectEnfocado: select.focused,
    sinDataset: dialogo.dataset === undefined,
  }));
})();
"""
    datos = _ejecutar_node(_script_node(cuerpo))
    assert datos == {"abierto": True, "selectEnfocado": True, "sinDataset": True}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_error_validacion_restablece_edicion_y_conserva_marca_faltante():
    cuerpo = r"""
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const form = ctx.document.getElementById('config-camara-form');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const aviso = ctx.document.getElementById('config-camara-aviso');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {
    valor: select.value,
    faltante: select.dataset.camaraGuardadaFaltante || null,
    guardarDeshabilitado: guardar.disabled,
  };
  select.value = 'cam-b';
  for (const fn of select.listeners.change || []) fn({});
  rest.checked = true;
  rest.disabled = true;
  for (const fn of rest.listeners.change || []) fn({});
  const antes = {
    editadoSelect: select.dataset.editado || null,
    editadoRest: rest.dataset.editado || null,
    faltante: select.dataset.camaraGuardadaFaltante || null,
    guardarDeshabilitado: guardar.disabled,
  };
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  const trasError = {
    abierto: dialogo.open,
    editadoSelect: select.dataset.editado || null,
    editadoRest: rest.dataset.editado || null,
    editadoEstab: estab.dataset.editado || null,
    faltante: select.dataset.camaraGuardadaFaltante || null,
    aviso: aviso.hidden ? '' : aviso.textContent,
  };
  api.cerrar();
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const trasReabrir = {
    valor: select.value,
    faltante: select.dataset.camaraGuardadaFaltante || null,
    editadoSelect: select.dataset.editado || null,
    guardarDeshabilitado: guardar.disabled,
  };
  api.cerrar();
  const trasCerrarFaltante = select.dataset.camaraGuardadaFaltante || null;
  console.log(JSON.stringify({
    inicial,
    antes,
    trasError,
    trasReabrir,
    trasCerrarFaltante,
  }));
})();
"""
    config = {
        "localStorage": {
            "vie_camara_id": "cam-x",
            "vie_restauracion_ia": "0",
            "vie_estabilizacion_imagen": "0",
        },
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {
        "valor": "",
        "faltante": "1",
        "guardarDeshabilitado": True,
    }
    assert datos["antes"] == {
        "editadoSelect": "1",
        "editadoRest": "1",
        "faltante": None,
        "guardarDeshabilitado": False,
    }
    assert datos["trasError"] == {
        "abierto": True,
        "editadoSelect": None,
        "editadoRest": None,
        "editadoEstab": None,
        "faltante": None,
        "aviso": "js.porteria.restauracion_no_cambiar",
    }
    assert datos["trasReabrir"] == {
        "valor": "",
        "faltante": "1",
        "editadoSelect": None,
        "guardarDeshabilitado": True,
    }
    assert datos["trasCerrarFaltante"] == "1"


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_envio_exitoso_limpia_edicion_y_conserva_marca_faltante():
    cuerpo = r"""
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const form = ctx.document.getElementById('config-camara-form');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const estab = ctx.document.getElementById('config-camara-estabilizacion');
  const guardar = ctx.document.getElementById('config-camara-guardar');
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {valor: select.value, faltante: select.dataset.camaraGuardadaFaltante || null};
  rest.checked = true;
  for (const fn of rest.listeners.change || []) fn({});
  estab.checked = true;
  for (const fn of estab.listeners.change || []) fn({});
  const antes = {
    editadoRest: rest.dataset.editado || null,
    editadoEstab: estab.dataset.editado || null,
    guardarDeshabilitado: guardar.disabled,
  };
  for (const fn of form.listeners.submit || []) fn({preventDefault(){}});
  const trasGuardar = {
    abierto: dialogo.open,
    editadoSelect: select.dataset.editado || null,
    editadoRest: rest.dataset.editado || null,
    editadoEstab: estab.dataset.editado || null,
    faltante: select.dataset.camaraGuardadaFaltante || null,
    camara: ctx.__almacen.get('vie_camara_id') || '',
    restauracion: ctx.__almacen.get('vie_restauracion_ia'),
    estabilizacion: ctx.__almacen.get('vie_estabilizacion_imagen'),
  };
  console.log(JSON.stringify({inicial, antes, trasGuardar}));
})();
"""
    config = {
        "localStorage": {
            "vie_camara_id": "cam-x",
            "vie_restauracion_ia": "0",
            "vie_estabilizacion_imagen": "0",
        },
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {"valor": "", "faltante": "1"}
    assert datos["antes"] == {
        "editadoRest": "1",
        "editadoEstab": "1",
        "guardarDeshabilitado": False,
    }
    assert datos["trasGuardar"] == {
        "abierto": False,
        "editadoSelect": None,
        "editadoRest": None,
        "editadoEstab": None,
        "faltante": "1",
        "camara": "cam-x",
        "restauracion": "1",
        "estabilizacion": "1",
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
@pytest.mark.parametrize("modo", ["null", "lanza"])
def test_storage_sin_almacen_local_ignora_eventos_sin_tocar_dom_ni_modulos(modo):
    cuerpo = r"""
(async () => {
  const api = ctx.window.ConfiguracionCamara;
  const dialogo = ctx.document.getElementById('dialogo-config-camara');
  const select = ctx.document.getElementById('config-camara-select');
  const rest = ctx.document.getElementById('config-camara-restauracion-ia');
  const estado = ctx.document.getElementById('estado-restauracion');
  const listeners = ctx.window.listeners.storage || [];
  api.abrir();
  await new Promise(r => setTimeout(r, 20));
  const inicial = {
    abierto: dialogo.open,
    camara: select.value,
    rest: rest.checked,
    oculto: estado.hidden,
    liberaciones: ctx.liberaciones || 0,
  };
  ctx.__almacen.set('vie_camara_id', 'cam-b');
  ctx.__almacen.set('vie_restauracion_ia', '0');
  for (const fn of listeners) fn({key: null, storageArea: null});
  for (const fn of listeners) fn({key: 'vie_camara_id', storageArea: null});
  const trasEventos = {
    camara: select.value,
    rest: rest.checked,
    oculto: estado.hidden,
    liberaciones: ctx.liberaciones || 0,
    faltante: select.dataset.camaraGuardadaFaltante || null,
  };
  console.log(JSON.stringify({inicial, trasEventos}));
})();
"""
    config = {
        "localStorageBloqueado": modo,
        "localStorage": {
            "vie_camara_id": "cam-a",
            "vie_restauracion_ia": "1",
            "vie_estabilizacion_imagen": "0",
        },
        "dispositivos": [
            {"kind": "videoinput", "deviceId": "cam-a", "label": "Cam A"},
            {"kind": "videoinput", "deviceId": "cam-b", "label": "Cam B"},
        ],
    }
    datos = _ejecutar_node(_script_node(cuerpo, config))
    assert datos["inicial"] == {
        "abierto": True,
        "camara": "cam-a",
        "rest": True,
        "oculto": True,
        "liberaciones": 0,
    }
    assert datos["trasEventos"] == {
        "camara": "cam-a",
        "rest": True,
        "oculto": True,
        "liberaciones": 0,
        "faltante": None,
    }
