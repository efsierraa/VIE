"""Lector USB HID (teclado) como método predeterminado de portería."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import login

RAIZ = Path(__file__).resolve().parent.parent


SCRIPT_CAPTURADOR = r"""
const fs = require("fs");
const vm = require("vm");

global.window = {};
let ahora = 10000;
Date.now = () => ahora;

function crearDocumento() {
  const doc = {
    activeElement: null,
    keydown: null,
    dialogoAbierto: false,
    addEventListener(tipo, fn) {
      if (tipo === "keydown") this.keydown = fn;
    },
    removeEventListener() {},
    querySelector(selector) {
      return selector === "dialog[open]" && this.dialogoAbierto ? {} : null;
    },
  };
  return doc;
}

function evento(key) {
  return {
    key,
    ctrlKey: false,
    altKey: false,
    metaKey: false,
    isComposing: false,
    repeat: false,
    defaultPrevented: false,
    preventDefault() { this.defaultPrevented = true; },
    stopPropagation() {},
  };
}

function escribir(doc, texto, {desde = 0, terminal = "Enter"} = {}) {
  ahora = desde || ahora;
  const eventos = [];
  for (const caracter of texto) {
    ahora += 5;
    const e = evento(caracter);
    eventos.push(e);
    doc.keydown(e);
  }
  ahora += 5;
  const fin = evento(terminal);
  eventos.push(fin);
  doc.keydown(fin);
  return eventos;
}

vm.runInThisContext(fs.readFileSync("app/static/js/lector_usb.js", "utf8"));
const LectorUSB = window.LectorUSB;

const resultados = {};

// 1. Ráfaga rápida + Enter entrega el texto y evita el submit nativo.
{
  const doc = crearDocumento();
  const lecturas = [];
  LectorUSB.crearCapturador({documento: doc, alEscanear: texto => lecturas.push(texto)});
  const eventos = escribir(doc, "JTC000282490061");
  resultados.rafaga = {
    lecturas,
    enterPrevenido: eventos[eventos.length - 1].defaultPrevented,
  };
}

// 2. Escritura humana lenta no se confunde con el lector.
{
  const doc = crearDocumento();
  const lecturas = [];
  LectorUSB.crearCapturador({documento: doc, alEscanear: texto => lecturas.push(texto)});
  const inicio = ahora;
  ahora = inicio + 5000;
  const eventos = [];
  for (const caracter of "ABCD") {
    ahora += 180;
    const e = evento(caracter);
    eventos.push(e);
    doc.keydown(e);
  }
  ahora += 180;
  const fin = evento("Enter");
  eventos.push(fin);
  doc.keydown(fin);
  resultados.humano = {
    lecturas,
    enterPrevenido: fin.defaultPrevented,
  };
}

// 3. Un diálogo modal abierto ignora la ráfaga y su Enter final.
{
  const doc = crearDocumento();
  doc.dialogoAbierto = true;
  const lecturas = [];
  LectorUSB.crearCapturador({documento: doc, alEscanear: texto => lecturas.push(texto)});
  const eventos = escribir(doc, "JTC000282490061");
  resultados.dialogo = {
    lecturas,
    terminalPrevenido: eventos[eventos.length - 1].defaultPrevented,
  };
}

// 3b. Un diálogo abierto con el foco en un campo de escaneo sí recibe la ráfaga
// (p. ej. el número del documento al cotejarlo desde su diálogo).
{
  const doc = crearDocumento();
  doc.dialogoAbierto = true;
  doc.activeElement = {
    value: "",
    isConnected: true,
    matches(selector) { return selector === "[data-lector-usb]"; },
    closest(selector) { return selector === "dialog[open][data-lector-usb-dialogo]" ? {} : null; },
  };
  const lecturas = [];
  LectorUSB.crearCapturador({
    documento: doc,
    alEscanear: (texto, contexto) => lecturas.push({texto, dentroCampo: contexto.dentroCampo}),
  });
  const eventos = escribir(doc, "1150940755");
  resultados.dialogoCampoEscaneo = {
    lecturas,
    terminalPrevenido: eventos[eventos.length - 1].defaultPrevented,
  };
}

// 3c. Un campo de escaneo fuera del diálogo abierto no recibe la ráfaga.
{
  const doc = crearDocumento();
  doc.dialogoAbierto = true;
  doc.activeElement = {
    value: "",
    isConnected: true,
    matches(selector) { return selector === "[data-lector-usb]"; },
    closest() { return null; },
  };
  const lecturas = [];
  LectorUSB.crearCapturador({documento: doc, alEscanear: texto => lecturas.push(texto)});
  escribir(doc, "1150940755");
  resultados.dialogoCampoFuera = {lecturas};
}

// 4. Con foco en una búsqueda, restaura el valor y no deja el código escrito.
{
  const doc = crearDocumento();
  const campo = {
    value: "Pérez",
    selectionStart: 5,
    selectionEnd: 5,
    isConnected: true,
    matches(selector) { return selector === "input, textarea, select"; },
    setSelectionRange(inicio, fin) { this.selectionStart = inicio; this.selectionEnd = fin; },
  };
  doc.activeElement = campo;
  const lecturas = [];
  LectorUSB.crearCapturador({documento: doc, alEscanear: texto => lecturas.push(texto)});
  const eventos = escribir(doc, "JTC000282490061");
  resultados.campoAjeno = {
    lecturas,
    valor: campo.value,
    algunPrevenido: eventos.some(e => e.defaultPrevented),
  };
}

// 4b. Restaura campos ocultos del formulario tocados por listeners de la página.
{
  const doc = crearDocumento();
  const oculto = {value: "42", type: "hidden", disabled: false, isConnected: true};
  const archivo = {type: "file", disabled: false, isConnected: true};
  Object.defineProperty(archivo, "value", {
    get() { return "C:\\fakepath\\foto.jpg"; },
    set() { throw new Error("el navegador no permite asignar value a un input file"); },
  });
  const campo = {
    value: "Pérez",
    selectionStart: 5,
    selectionEnd: 5,
    isConnected: true,
    matches(selector) { return selector === "input, textarea, select"; },
    setSelectionRange() {},
    form: { querySelectorAll() { return [campo, oculto, archivo]; } },
  };
  doc.activeElement = campo;
  const lecturas = [];
  LectorUSB.crearCapturador({documento: doc, alEscanear: texto => lecturas.push(texto)});
  ahora += 1000;
  ahora += 5;
  const primero = evento("J");
  doc.keydown(primero);
  oculto.value = "";  // el listener de input del campo limpia el residente seleccionado
  for (const caracter of "TC000282490061") {
    ahora += 5;
    doc.keydown(evento(caracter));
  }
  ahora += 5;
  doc.keydown(evento("Enter"));
  resultados.formulario = {lecturas, valor: campo.value, oculto: oculto.value};
}

// 4c. Un <select> restaurado vuelve a disparar change para sincronizar dependientes.
{
  const doc = crearDocumento();
  let cambios = 0;
  const select = {
    value: "otro",
    tagName: "SELECT",
    type: "select-one",
    disabled: false,
    isConnected: true,
    matches(selector) { return selector === "input, textarea, select"; },
    dispatchEvent(evento) { if (evento.type === "change") cambios += 1; },
    form: { querySelectorAll() { return [select]; } },
  };
  doc.activeElement = select;
  LectorUSB.crearCapturador({documento: doc, alEscanear: () => {}});
  ahora += 1000;
  escribir(doc, "ABCDEF");
  resultados.select = {valor: select.value, cambios};
}

// 5. Con foco en el campo de escaneo informa dentroCampo y usa Tab como sufijo.
{
  const doc = crearDocumento();
  const campo = {
    value: "",
    isConnected: true,
    matches(selector) { return selector === "[data-lector-usb]"; },
  };
  doc.activeElement = campo;
  const lecturas = [];
  LectorUSB.crearCapturador({
    documento: doc,
    alEscanear: (texto, contexto) => lecturas.push({texto, dentroCampo: contexto.dentroCampo, terminal: contexto.terminal}),
  });
  escribir(doc, "K7M2PA-ABC123", {terminal: "Tab"});
  resultados.campoEscaneo = {lecturas};
}

// 6. Deduplica la misma lectura y descarta el Enter repetido del sufijo CRLF.
{
  const doc = crearDocumento();
  let lecturas = 0;
  LectorUSB.crearCapturador({documento: doc, alEscanear: () => { lecturas += 1; }});
  escribir(doc, "K7M2PA");
  ahora += 200;
  const segundo = escribir(doc, "K7M2PA");
  const repetido = evento("Enter");
  doc.keydown(repetido);
  resultados.dedupe = {
    lecturas,
    segundoEnterPrevenido: segundo[segundo.length - 1].defaultPrevented,
    repetidoPrevenido: repetido.defaultPrevented,
  };
}

// 6b. Una ráfaga mayor que MAX_LECTURA se descarta con aviso, sin entrega parcial.
{
  const doc = crearDocumento();
  const lecturas = [];
  const actividad = [];
  LectorUSB.crearCapturador({
    documento: doc,
    alEscanear: texto => lecturas.push(texto),
    alActividad: info => actividad.push(info.tipo),
  });
  ahora += 1000;
  for (let i = 0; i < 513; i += 1) {
    ahora += 5;
    doc.keydown(evento("A"));
  }
  resultados.overflow = {lecturas: lecturas.length, actividad};
}

// 7. Lector configurado sin sufijo: entrega tras 120 ms de silencio.
{
  const doc = crearDocumento();
  doc.activeElement = {matches(selector) { return selector === "[data-lector-usb]"; }};
  const lecturas = [];
  LectorUSB.crearCapturador({documento: doc, alEscanear: texto => lecturas.push(texto)});
  ahora += 1000;
  for (const caracter of "K7M2PA") {
    ahora += 5;
    doc.keydown(evento(caracter));
  }
  setTimeout(() => {
    resultados.sinSufijo = {lecturas};
    console.log(JSON.stringify(resultados));
  }, 180);
}
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_capturador_usb_detecta_rafaga_y_no_ensucia_otros_campos():
    r = subprocess.run(
        ["node", "-e", SCRIPT_CAPTURADOR],
        cwd=RAIZ,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout)
    assert datos["rafaga"] == {
        "lecturas": ["JTC000282490061"],
        "enterPrevenido": True,
    }
    assert datos["humano"] == {"lecturas": [], "enterPrevenido": False}
    assert datos["dialogo"] == {"lecturas": [], "terminalPrevenido": True}
    assert datos["dialogoCampoEscaneo"] == {
        "lecturas": [{"texto": "1150940755", "dentroCampo": True}],
        "terminalPrevenido": True,
    }
    assert datos["dialogoCampoFuera"] == {"lecturas": []}
    assert datos["campoAjeno"]["lecturas"] == ["JTC000282490061"]
    assert datos["campoAjeno"]["valor"] == "Pérez"
    assert datos["campoAjeno"]["algunPrevenido"] is True
    assert datos["formulario"] == {"lecturas": ["JTC000282490061"], "valor": "Pérez", "oculto": "42"}
    assert datos["select"] == {"valor": "otro", "cambios": 1}
    assert datos["campoEscaneo"]["lecturas"] == [
        {"texto": "K7M2PA-ABC123", "dentroCampo": True, "terminal": "Tab"}
    ]
    assert datos["dedupe"] == {
        "lecturas": 1,
        "segundoEnterPrevenido": True,
        "repetidoPrevenido": True,
    }
    assert datos["sinSufijo"] == {"lecturas": ["K7M2PA"]}
    assert datos["overflow"] == {"lecturas": 0, "actividad": ["overflow"]}


def test_pagina_de_ingresos_declara_lector_usb_predeterminado(client):
    login(client, "guarda1")
    page = client.get("/guarda").text
    assert 'id="lector-usb-estado"' in page
    assert 'data-lector-usb' in page
    assert "Lector USB" in page
    assert "método predeterminado" in page
    assert 'aria-pressed="true"' in page
    assert 'id="btn-cam" type="button" class="secundario"' in page
    assert page.index('id="lector-usb-estado"') < page.index('id="btn-cam"')
    assert "/static/js/lector_usb.js" in page
    assert page.index("/static/js/porteria.js") < page.index("/static/js/lector_usb.js")
    assert page.index("/static/js/lector_usb.js") < page.index("/static/js/guarda_ingresos.js")


def test_pagina_de_paquetes_separa_destinos_de_lector_usb(client):
    login(client, "guarda1")
    page = client.get("/guarda/paquetes").text
    assert 'id="destino-guia"' in page
    assert 'id="destino-entrega"' in page
    assert page.count("data-destino-lector=") == 2
    assert 'data-bloque-lector="guia"' in page
    assert 'data-bloque-lector="entrega"' in page
    assert page.count('id="pkg-guia"') == 1
    assert page.count('id="pkg-code"') == 1
    assert page.count('id="pkg-entrega"') == 1
    assert page.count('id="btn-cam-guia"') == 1
    assert page.count('id="btn-cam-pkg"') == 1
    assert "Destino: Guía del paquete" in page
    assert "Código de entrega" in page
    # La entrega y el resultado viven en el mismo bloque que el campo de código.
    bloque = page.split('data-bloque-lector="entrega"', 1)[1].split("</section>", 1)[0]
    assert 'id="pkg-scan-form"' in bloque
    assert 'id="pkg-code"' in bloque
    assert 'id="pkg-entrega"' in bloque
    assert 'id="reader-pkg"' in bloque
    assert 'id="pkg-scan-form"' not in page.split('id="escaner-guia"', 1)[0]
    # Las cámaras conservan su propio visor y quedan como respaldo.
    assert "La cámara es el respaldo" in page
    assert "Iniciar cámara" in page
    assert page.index("/static/js/porteria.js") < page.index("/static/js/lector_usb.js")
    assert page.index("/static/js/lector_usb.js") < page.index("/static/js/guarda_paquetes.js")


def test_porteria_usa_el_mismo_flujo_para_camara_y_lector_usb():
    porteria = (RAIZ / "app/static/js/porteria.js").read_text(encoding="utf-8")
    assert "async function procesarCodigoPorteria(texto)" in porteria
    assert "async function enviarCamara" not in porteria
    assert "async function submitScan" not in porteria
    assert "/api/scan/qr" in porteria
    assert "LectorUSB.crearCapturador" in porteria
    assert "function crearCapturadorLectorUsb" in porteria

    ingresos = (RAIZ / "app/static/js/guarda_ingresos.js").read_text(encoding="utf-8")
    assert "procesarCodigoPorteria" in ingresos
    assert "procesarLecturaLectorUsb" in ingresos
    assert "crearCapturadorLectorUsb" in ingresos
    assert "detenerCamaraVisitante" in ingresos

    paquetes = (RAIZ / "app/static/js/guarda_paquetes.js").read_text(encoding="utf-8")
    assert "activarDestinoLector" in paquetes
    assert "procesarLecturaLectorUsb" in paquetes
    assert "procesarCodigoEntrega" in paquetes
    assert "crearCapturadorLectorUsb" in paquetes
    assert "detenerCamaraPkg" in paquetes
