"""Recortes de texto en JavaScript sin partir pares sustitutos (#316).

Ejecuta los módulos reales en Node con un DOM mínimo. Todo texto es sintético.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEXTO_JS = ROOT / "app" / "static" / "js" / "texto.js"
HANDOFF_JS = ROOT / "app" / "static" / "js" / "asistente_handoff.js"
CSV_JS = ROOT / "app" / "static" / "js" / "admin_paquetes_csv.js"
VERIFICACION_JS = ROOT / "app" / "static" / "js" / "verificacion_documento.js"
SOPORTE_JS = ROOT / "app" / "static" / "js" / "soporte.js"

SIN_SURROGADOS = r"""
function textoRoto(texto) {
  if (typeof texto !== "string") return false;
  for (let i = 0; i < texto.length; i += 1) {
    const codigo = texto.charCodeAt(i);
    if (codigo >= 0xD800 && codigo <= 0xDBFF) {
      const siguiente = texto.charCodeAt(i + 1);
      if (!(siguiente >= 0xDC00 && siguiente <= 0xDFFF)) return true;
      i += 1;
    } else if (codigo >= 0xDC00 && codigo <= 0xDFFF) {
      return true;
    }
  }
  return Buffer.from(texto, "utf8").toString("utf8").includes("\uFFFD");
}
"""


def _node(script, entrada):
    r = subprocess.run(
        ["node", "-e", script],
        input=json.dumps(entrada),
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )
    assert r.returncode == 0, r.stderr or r.stdout
    return json.loads(r.stdout)


def _assert_texto_seguro(texto):
    assert all(not (0xD800 <= ord(c) <= 0xDFFF) for c in texto), repr(texto)
    assert "\ufffd" not in texto
    assert "\ufffd" not in texto.encode("utf-8", "surrogatepass").decode("utf-8")


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_recorte_seguro_no_parte_emoji_en_el_limite():
    casos = [
        ["a" * 499 + "😀", 500],
        ["a" * 119 + "😀", 120],
        ["a" * 299 + "😀", 300],
        ["a😀b", 0],
        ["a😀b", 1],
        ["a😀b", 2],
        ["a😀b", 3],
        ["a😀b", 4],
        ["abc😀def", 6],
        ["😀", 1],
        ["😀", 2],
        [123, 5],
    ]
    script = r"""
const fs = require('fs');
const vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
""" + SIN_SURROGADOS + r"""
const sandbox = {window: {}};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(input.helper, 'utf8'), sandbox);
const recortar = sandbox.window.recortarTexto;
const salidas = input.casos.map(([texto, maximo]) => {
  const resultado = recortar(texto, maximo);
  return {resultado, roto: textoRoto(resultado)};
});
const sueltoIntacto = recortar("abc\uD83Dd", 4) === "abc\uD83D";
console.log(JSON.stringify({salidas, sueltoIntacto}));
"""
    datos = _node(script, {"helper": str(TEXTO_JS), "casos": casos})
    salidas = [item["resultado"] for item in datos["salidas"]]
    esperados = [
        "a" * 499,
        "a" * 119,
        "a" * 299,
        "",
        "a",
        "a",
        "a😀",
        "a😀b",
        "abc😀d",
        "",
        "😀",
        "",
    ]
    assert salidas == esperados
    assert not any(item["roto"] for item in datos["salidas"])
    assert datos["sueltoIntacto"] is True
    for texto in salidas:
        _assert_texto_seguro(texto)


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_contexto_confirmacion_recorta_sin_partir_emoji():
    script = r"""
const fs = require('fs');
const vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
""" + SIN_SURROGADOS + r"""
function cargar(conHelper) {
  const document = {
    readyState: "complete",
    body: {dataset: {}},
    activeElement: null,
    querySelectorAll: () => [],
    querySelector: () => null,
    getElementById: () => null,
    addEventListener() {},
    createElement: () => ({
      style: {},
      dataset: {},
      setAttribute() {},
      addEventListener() {},
      appendChild() {},
      append() {},
    }),
    dispatchEvent() {},
  };
  const window = {
    tSeguro: (clave) => clave,
    addEventListener() {},
    matchMedia: () => ({matches: false}),
  };
  const almacen = {getItem: () => null, setItem() {}, removeItem() {}};
  const ctx = vm.createContext({
    window,
    document,
    navigator: {},
    location: {reload() {}, pathname: "/", search: "", hash: ""},
    history: {replaceState() {}, pushState() {}},
    localStorage: almacen,
    sessionStorage: almacen,
    setTimeout: () => 0,
    clearTimeout() {},
    requestAnimationFrame() {},
    CustomEvent: class {},
    console,
  });
  if (conHelper) vm.runInContext(fs.readFileSync(input.helper, 'utf8'), ctx);
  vm.runInContext(fs.readFileSync(input.app, 'utf8'), ctx);
  const normalizar = vm.runInContext("normalizarContextoConfirmacion", ctx);
  return input.casos.map((texto) => {
    const resultado = normalizar(texto);
    return {resultado, roto: textoRoto(resultado)};
  });
}
const conHelper = cargar(true);
const sinHelper = cargar(false);
console.log(JSON.stringify({conHelper, sinHelper}));
"""
    casos = [
        "a" * 298 + "😀" + " texto restante",
        "a" * 250 + "😀" + " b" * 40,
        "😀 " * 200,
        "palabra " * 50,
    ]
    datos = _node(
        script,
        {"helper": str(TEXTO_JS), "app": str(ROOT / "app" / "static" / "app.js"), "casos": casos},
    )
    resultados = [item["resultado"] for item in datos["conHelper"]]
    assert resultados[0] == "\n\n" + "a" * 298 + "…"
    assert all(not item["roto"] for item in datos["conHelper"])
    assert datos["conHelper"][-1] == datos["sinHelper"][-1]
    assert all(isinstance(item["resultado"], str) for item in datos["sinHelper"])
    for resultado in resultados:
        _assert_texto_seguro(resultado)


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_handoff_recorta_campos_y_lineas_sin_partir_emoji():
    script = r"""
const fs = require('fs');
const vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
""" + SIN_SURROGADOS + r"""
const window = {};
const ctx = vm.createContext({window, console});
vm.runInContext(fs.readFileSync(input.helper, 'utf8'), ctx);
vm.runInContext(fs.readFileSync(input.modulo, 'utf8'), ctx);
const api = window.VieHandoff;
const payload = api.construirPayload(input.entrada);
const tLinea = (clave) => {
  if (clave === "js.soporte.handoff_pregunta") return "x".repeat(5999) + "😀";
  if (clave === "js.soporte.handoff_titulo") return "Titulo";
  return "y";
};
const borradorLinea = api.describir({pregunta: "p"}, tLinea);
const tAyuda = (clave) => {
  if (clave === "soporte.handoff_ayuda") return "z".repeat(5999) + "😀";
  if (clave === "js.soporte.handoff_idioma") return "";
  if (clave === "js.soporte.handoff_titulo") return "Titulo";
  return "";
};
const borradorAyuda = api.describir({}, tAyuda);
const tAyudaConTexto = (clave) => {
  if (clave === "js.soporte.handoff_pregunta") return "p";
  if (clave === "soporte.handoff_ayuda") return "z".repeat(6000);
  if (clave === "js.soporte.handoff_idioma") return "";
  if (clave === "js.soporte.handoff_titulo") return "Titulo";
  return "";
};
const borradorAyudaConTexto = api.describir({pregunta: "p"}, tAyudaConTexto);
const textos = [
  payload.pregunta,
  payload.respuesta,
  payload.referencias[0].titulo,
  payload.fotos[0].nombre,
  borradorLinea.descripcion,
  borradorAyuda.descripcion,
  borradorAyudaConTexto.descripcion,
];
console.log(JSON.stringify({
  payload,
  borradorLinea,
  borradorAyuda,
  borradorAyudaConTexto,
  rotos: textos.map(textoRoto),
}));
"""
    entrada = {
        "idioma": "es",
        "pregunta": "a" * 499 + "😀",
        "respuesta": "a" * 3999 + "😀",
        "referencias": [{"titulo": "a" * 159 + "😀", "url": ""}],
        "fotos": [{"nombre": "a" * 119 + "😀", "data_url": "data:image/png;base64,AAAA"}],
    }
    datos = _node(
        script,
        {"helper": str(TEXTO_JS), "modulo": str(HANDOFF_JS), "entrada": entrada},
    )
    payload = datos["payload"]
    assert payload["pregunta"] == "a" * 499
    assert payload["respuesta"] == "a" * 3999
    assert payload["referencias"][0]["titulo"] == "a" * 159
    assert payload["fotos"][0]["nombre"] == "a" * 119
    assert datos["borradorLinea"]["descripcion"] == "x" * 5999
    assert datos["borradorAyuda"]["descripcion"] == "z" * 5999
    assert datos["borradorAyudaConTexto"]["descripcion"] == "p\n" + "z" * 5998
    assert not any(datos["rotos"])
    for texto in (
        payload["pregunta"],
        payload["respuesta"],
        payload["referencias"][0]["titulo"],
        payload["fotos"][0]["nombre"],
        datos["borradorLinea"]["descripcion"],
        datos["borradorAyuda"]["descripcion"],
        datos["borradorAyudaConTexto"]["descripcion"],
    ):
        _assert_texto_seguro(texto)


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_verificacion_normaliza_textos_sin_partir_emoji():
    script = r"""
const fs = require('fs');
const vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
""" + SIN_SURROGADOS + r"""
function elemento(extra) {
  return Object.assign({
    dataset: {},
    textContent: "",
    hidden: false,
    disabled: false,
    value: "",
    className: "",
    open: false,
    addEventListener() {},
    querySelector() { return null; },
    replaceChildren() {},
    closest() { return null; },
    showModal() { this.open = true; },
    close() { this.open = false; },
  }, extra || {});
}
const dialogo = elemento({dataset: {autoridad: input.autoridad}});
const resumen = elemento();
const contenedor = elemento();
const resultado = elemento();
const textarea = elemento();
const compararTexto = elemento();
const nodos = {
  "dialogo-verificar-documento": dialogo,
  "verificar-resumen": resumen,
  "verificar-id": contenedor,
  "verificar-resultado": resultado,
  "verificar-cerrar": elemento(),
  "verificar-cerrar-abajo": elemento(),
  "verificar-contenido": textarea,
  "verificar-comparar-texto": compararTexto,
};
const listeners = {};
const document = {
  readyState: "complete",
  getElementById: (id) => nodos[id] || null,
  addEventListener: (tipo, fn) => { listeners[tipo] = fn; },
};
const llamadas = [];
const window = {
  tSeguro: (clave, params) => {
    llamadas.push({clave, params: params || {}});
    return clave;
  },
  Identificacion: {
    montar() {},
    establecer() {},
    destruir() {},
    tipoPorDefecto: () => "CC",
    perfil: () => null,
    etiquetaMetodo: () => "Manual",
    minimoLecturaDocumento: 16,
  },
  etiquetaMetodoDePagina: () => "Manual",
  leerJson: async () => ({}),
};
const ctx = vm.createContext({
  window,
  document,
  console,
  Identificacion: window.Identificacion,
  requestAnimationFrame() {},
});
vm.runInContext(fs.readFileSync(input.helper, 'utf8'), ctx);
vm.runInContext(fs.readFileSync(input.modulo, 'utf8'), ctx);
const btn = {
  dataset: {
    verificarDocumento: "uuid-1",
    tipo: "CC",
    documento: input.documento,
    contexto: input.contexto,
    metodo: "",
  },
  closest(selector) {
    return selector === "[data-verificar-documento]" ? btn : null;
  },
  isConnected: true,
  focus() {},
};
listeners.click({target: btn, preventDefault() {}});
const llamadaResumen = llamadas.filter((item) => item.clave === "js.verif.resumen").at(-1);
console.log(JSON.stringify({
  resumen: resumen.textContent,
  params: llamadaResumen ? llamadaResumen.params : null,
  rotoResumen: textoRoto(resumen.textContent),
}));
"""
    datos = _node(
        script,
        {
            "helper": str(TEXTO_JS),
            "modulo": str(VERIFICACION_JS),
            "documento": "a" * 159 + "😀",
            "contexto": "b" * 299 + "😀",
            "autoridad": "c" * 119 + "😀",
        },
    )
    assert not datos["rotoResumen"]
    assert datos["resumen"].startswith("b" * 299 + ". ")
    assert datos["params"]["documento"] == "a" * 159
    assert datos["params"]["autoridad"] == "c" * 119
    _assert_texto_seguro(datos["resumen"])


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_soporte_recorta_nombre_de_foto_handoff_sin_partir_emoji():
    script = r"""
const fs = require('fs');
const vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
""" + SIN_SURROGADOS + r"""
function nodo(tag) {
  return {
    tag,
    className: "",
    textContent: "",
    children: [],
    dataset: {},
    hidden: false,
    disabled: false,
    value: "",
    type: "",
    src: "",
    alt: "",
    loading: "",
    controls: false,
    preload: "",
    href: "",
    download: "",
    target: "",
    rel: "",
    append(...hijos) { this.children.push(...hijos); },
    appendChild(hijo) { this.children.push(hijo); },
    addEventListener() {},
    removeChild() {},
    querySelector() { return null; },
    replaceChildren() {},
    setAttribute() {},
    removeAttribute() {},
    focus() {},
    scrollIntoView() {},
  };
}
const form = nodo("form");
form.noValidate = false;
form.querySelector = (selector) => {
  if (selector === "input[name=title]") return nodo("input");
  if (selector === "textarea[name=description]") return nodo("textarea");
  return nodo("div");
};
const lista = nodo("ul");
const nodos = {
  "soporte-form": form,
  "soporte-archivos": nodo("input"),
  "soporte-foto": nodo("input"),
  "soporte-adjuntos": lista,
  "soporte-error": nodo("div"),
  "soporte-enviado": nodo("div"),
  "soporte-handoff-aviso": nodo("p"),
  "soporte-enviar": nodo("button"),
  "soporte-grabar": nodo("button"),
  "soporte-cancelar-grabacion": nodo("button"),
  "soporte-grabacion-aviso": nodo("p"),
};
const document = {
  getElementById: (id) => nodos[id] || null,
  createElement: (tag) => nodo(tag),
  createTextNode: (texto) => ({textContent: texto}),
};
const archivos = [];
class Archivo {
  constructor(partes, nombre, opciones) {
    this.name = nombre;
    this.type = opciones && opciones.type ? opciones.type : "";
    this.size = partes.length;
    archivos.push(this);
  }
}
const URL = {createObjectURL: () => "blob:test", revokeObjectURL() {}};
const navigator = {};
const window = {
  tSeguro: (clave) => clave,
  localeDeIdioma: () => "es-CO",
  VieHandoff: {
    leer: () => input.datos,
    describir: () => ({titulo: "Titulo", descripcion: "Descripcion"}),
    limpiar() {},
  },
};
const ctx = vm.createContext({
  window,
  document,
  navigator,
  URL,
  File: Archivo,
  atob: () => "\x00\x00\x00",
  console,
});
vm.runInContext(fs.readFileSync(input.helper, 'utf8'), ctx);
vm.runInContext(fs.readFileSync(input.modulo, 'utf8'), ctx);
console.log(JSON.stringify({
  nombres: archivos.map((archivo) => archivo.name),
  adjuntos: lista.children.length,
  rotos: archivos.map((archivo) => textoRoto(archivo.name)),
}));
"""
    datos = _node(
        script,
        {
            "helper": str(TEXTO_JS),
            "modulo": str(SOPORTE_JS),
            "datos": {
                "fotos": [
                    {
                        "nombre": "a" * 119 + "😀",
                        "data_url": "data:image/jpeg;base64,AAAA",
                    }
                ]
            },
        },
    )
    assert datos["nombres"] == ["a" * 119]
    assert datos["adjuntos"] == 1
    assert not any(datos["rotos"])
    _assert_texto_seguro(datos["nombres"][0])


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_csv_recorta_mensaje_de_error_sin_partir_emoji():
    script = r"""
const fs = require('fs');
const vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
""" + SIN_SURROGADOS + r"""
function nodo(id) {
  return {
    id,
    dataset: {},
    textContent: "",
    hidden: false,
    disabled: false,
    value: "",
    classList: {add() {}, remove() {}},
    addEventListener() {},
    setAttribute() {},
    removeAttribute() {},
  };
}
const formCsv = nodo("paquetes-csv-form");
formCsv.dataset = {
  previewUrl: "/api/admin/paquetes/csv/preview",
  importUrl: "/api/admin/paquetes/csv/importar",
  maxBytes: "0",
  maxMb: "5",
};
const errorCsv = nodo("paquetes-csv-error");
const nodos = {
  "paquetes-csv-form": formCsv,
  "paquetes-csv-file": nodo("input"),
  "paquetes-csv-previsualizar": nodo("button"),
  "paquetes-csv-confirmar": nodo("button"),
  "paquetes-csv-estado": nodo("p"),
  "paquetes-csv-error": errorCsv,
  "paquetes-csv-vista": nodo("section"),
  "paquetes-csv-vista-titulo": nodo("h2"),
  "paquetes-csv-resumen": nodo("p"),
  "paquetes-csv-confirmar-ayuda": nodo("p"),
  "paquetes-csv-filas": nodo("tbody"),
};
const document = {
  getElementById: (id) => nodos[id] || null,
  querySelectorAll: () => [],
};
const window = {
  tSeguro: () => input.mensaje,
  location: {origin: "https://vie.example"},
};
const ctx = vm.createContext({window, document, console});
vm.runInContext(fs.readFileSync(input.helper, 'utf8'), ctx);
vm.runInContext(fs.readFileSync(input.modulo, 'utf8'), ctx);
console.log(JSON.stringify({
  texto: errorCsv.textContent,
  hidden: errorCsv.hidden,
  roto: textoRoto(errorCsv.textContent),
}));
"""
    datos = _node(
        script,
        {
            "helper": str(TEXTO_JS),
            "modulo": str(CSV_JS),
            "mensaje": "m" * 299 + "😀",
        },
    )
    assert datos["texto"] == "m" * 299 + "…"
    assert datos["hidden"] is False
    assert not datos["roto"]
    _assert_texto_seguro(datos["texto"])
