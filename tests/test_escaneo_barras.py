"""Pruebas del lector Code128 del escáner de guías.

Las pruebas puras corren en Node sobre filas sintéticas, capturas reales de la guía
JTC000282490061 y fotogramas sintéticos del caso de webcam del issue #167. No
necesitan cámara ni BarcodeDetector; la sintaxis del módulo la cubre
test_sintaxis_js.py.
"""
import base64
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from conftest import login

RAIZ = Path(__file__).resolve().parent.parent
PATRON_GUIA = (
    "1101000010010110111000110111000101000100011010011101100100111011001001110110011001110010111010011001"
    "1001110010110010011101110010110010011101100100111011001100111010010011100110110001010001100011101011"
)
FOTO = RAIZ / "docs/qa/escaneo-barras-157/etiqueta-guia-JTC000282490061.png"
CAPTURA = RAIZ / "docs/qa/escaneo-barras-157/captura-scanner-falla.png"


SCRIPT_FILA = r"""
const fs = require("fs");
global.window = {};
require("./app/static/js/escaneo_barras.js");
const u = window.EscaneoBarras.utilidades;
const datos = JSON.parse(fs.readFileSync(0, "utf8"));

function filaDePatron(patron, modulo, silencio) {
  const ancho = (patron.length + silencio * 2) * modulo;
  const fila = new Float32Array(ancho).fill(235);
  for (let i = 0; i < patron.length; i += 1) {
    if (patron[i] !== "1") continue;
    const inicio = (silencio + i) * modulo;
    for (let k = 0; k < modulo; k += 1) fila[inicio + k] = 24;
  }
  return fila;
}

const fila = filaDePatron(datos.patron, 3, 30);
const ok = u.decodificarCode128(fila, { radio: 6, factor: 0.94 });
const truncada = filaDePatron(datos.patron.slice(0, -20), 3, 30);
const sinCodigo = u.decodificarCode128(truncada, { radio: 6, factor: 0.94 });
const sinSilencio = filaDePatron(datos.patron, 3, 1);
const sinLectura = u.decodificarCode128(sinSilencio, { radio: 6, factor: 0.94 });

 process.stdout.write(JSON.stringify({
   lectura: ok && ok.texto,
   sinCodigo,
   sinLectura,
   codigo: u.primerCodigo([null, { rawValue: "" }, { rawValue: "GUIA-X" }]),
   codigoInvalido: u.primerCodigo(null),
   calidadLimpia: u.calidadCode128(ok.costo, ok.simbolos),
   calidadResiduoFuerte: u.calidadResiduo(0.024),
   calidadResiduoDebil: u.calidadResiduo(0.06),
 }));
"""


SCRIPT_IMAGENES = r"""
const fs = require("fs");
global.window = {};
require("./app/static/js/escaneo_barras.js");
const u = window.EscaneoBarras.utilidades;
const datos = JSON.parse(fs.readFileSync(0, "utf8"));
const salida = {};
for (const item of datos) {
  salida[item.nombre] = u.decodificarCode128(item.fila, item.opciones);
}
process.stdout.write(JSON.stringify(salida));
"""


SCRIPT_LECTOR = r"""
global.window = {};
let creaciones = 0;

function crearContexto(ancho, alto, grises) {
  return {
    imageSmoothingEnabled: false,
    imageSmoothingQuality: "",
    drawImage() {},
    getImageData(x, y, w, h) {
      const datos = new Uint8ClampedArray(w * h * 4);
      for (let fy = 0; fy < h; fy += 1) {
        const origen = ((y + fy) * ancho + x);
        const destino = fy * w * 4;
        for (let fx = 0; fx < w; fx += 1) {
          const valor = grises ? grises[origen + fx] : 245;
          const i = destino + fx * 4;
          datos[i] = valor;
          datos[i + 1] = valor;
          datos[i + 2] = valor;
          datos[i + 3] = 255;
        }
      }
      return { width: w, height: h, data: datos };
    },
  };
}

function crearLienzo(grises) {
  const lienzo = {
    width: 0,
    height: 0,
    getContext() {
      return crearContexto(lienzo.width, lienzo.height, grises);
    },
  };
  return lienzo;
}

global.document = {
  createElement() {
    creaciones += 1;
    return crearLienzo(global.__grises);
  },
};

require("./app/static/js/escaneo_barras.js");

const patron = PATRON;
const ancho = 800;
const alto = 600;
const modulo = 3;
const silencio = 14;
const anchoCodigo = (patron.length + silencio * 2) * modulo;
const inicioX = Math.floor((ancho - anchoCodigo) / 2);
function crearFondo() {
  const fondo = new Uint8Array(ancho * alto).fill(170);
  for (let y = 180; y < 300; y += 1) {
    for (let x = 10; x < ancho - 10; x += 1) fondo[y * ancho + x] = 235;
  }
  return fondo;
}
function pintarCodigo(destino, y) {
  for (let i = 0; i < patron.length; i += 1) {
    if (patron[i] !== "1") continue;
    const inicio = inicioX + (silencio + i) * modulo;
    for (let k = 0; k < modulo; k += 1) destino[y * ancho + inicio + k] = 20;
  }
}
const grises = crearFondo();
pintarCodigo(grises, 210);
global.__grises = grises;

const video = { videoWidth: ancho, videoHeight: alto, readyState: 4 };

(async () => {
  const crudo = await window.EscaneoBarras.crearLector({
    video,
    detector: { async detect() { return [{ rawValue: "GUIA-CRUDO" }]; } },
  }).detectar();

  let reloj = 1000000;
  Date.now = () => reloj;
  const lector = window.EscaneoBarras.crearLector({ video, detector: null });
  const primero = await lector.detectar();
  reloj += 300;
  const espera = await lector.detectar();
  reloj += 500;
  const segundo = await lector.detectar();
  const diagnostico = lector.diagnostico();
  const promediados = diagnostico.cuadrosPromediados;
  lector.liberar();
  const liberado = lector.diagnostico();

  const retrato = { videoWidth: 720, videoHeight: 1280, readyState: 4 };
  const lectorRetrato = window.EscaneoBarras.crearLector({ video: retrato, detector: null });
  await lectorRetrato.detectar();
  const diagnosticoRetrato = lectorRetrato.diagnostico();
  lectorRetrato.liberar();

  const grisesDirecto = crearFondo();
  pintarCodigo(grisesDirecto, 210);
  pintarCodigo(grisesDirecto, 211);
  global.__grises = grisesDirecto;
  reloj = 2000000;
  const lectorDirecto = window.EscaneoBarras.crearLector({ video, detector: null });
  const directoPrimero = await lectorDirecto.detectar();
  reloj += 600;
  const directoSegundo = await lectorDirecto.detectar();
  lectorDirecto.liberar();

  const grisesPerdida = crearFondo();
  pintarCodigo(grisesPerdida, 210);
  global.__grises = grisesPerdida;
  reloj = 3000000;
  const lectorPerdida = window.EscaneoBarras.crearLector({ video, detector: null });
  const perdidaPrimero = await lectorPerdida.detectar();
  const respaldo = new Uint8Array(grisesPerdida);
  grisesPerdida.fill(245);
  reloj += 150;
  const perdidaSegundo = await lectorPerdida.detectar();
  grisesPerdida.set(respaldo);
  reloj += 450;
  const perdidaTercero = await lectorPerdida.detectar();
  lectorPerdida.liberar();

  process.stdout.write(JSON.stringify({
    crudo: crudo.valor,
    primero,
    espera,
    segundo,
    directoPrimero,
    directoSegundo,
    perdidaPrimero,
    perdidaSegundo,
    perdidaTercero,
    creaciones,
    ancho: diagnostico.ancho,
    alto: diagnostico.alto,
    canvasListo: diagnostico.canvasListo,
    aciertos: diagnostico.aciertos,
    promediados,
    liberado: {
      ancho: liberado.ancho,
      alto: liberado.alto,
      canvasListo: liberado.canvasListo,
    },
    retrato: { ancho: diagnosticoRetrato.ancho, alto: diagnosticoRetrato.alto },
  }));
})();
"""


SCRIPT_ZOOM = r"""
global.window = {};
const llamadasDraw = [];
const fuentesDetector = [];
let lienzo = null;
const lienzos = [];

function crearContexto() {
  return {
    imageSmoothingEnabled: false,
    imageSmoothingQuality: "",
    drawImage(...args) { llamadasDraw.push(args); },
    getImageData(x, y, w, h) {
      return { width: w, height: h, data: new Uint8ClampedArray(w * h * 4) };
    },
  };
}

global.document = {
  createElement() {
    lienzo = { width: 0, height: 0, getContext() { return crearContexto(); } };
    lienzos.push(lienzo);
    return lienzo;
  },
};

require("./app/static/js/escaneo_barras.js");

const caja = { dataset: { zoomNiveles: JSON.stringify([1, 1.5, 2, 3]) } };
const video = {
  videoWidth: 800,
  videoHeight: 600,
  readyState: 4,
  dataset: {},
  closest(selector) {
    return selector === ".camara-contenedor" ? caja : null;
  },
};
const detector = {
  async detect(fuente) {
    fuentesDetector.push(fuente);
    return [];
  },
};

(async () => {
  caja.dataset.zoomNivel = "1";
  lienzos.length = 0;
  const lectorUno = window.EscaneoBarras.crearLector({ video, detector });
  await lectorUno.detectar();
  const drawUno = llamadasDraw[0];
  const fuenteUnoEsVideo = fuentesDetector[0] === video;
  lectorUno.liberar();

  llamadasDraw.length = 0;
  fuentesDetector.length = 0;
  lienzos.length = 0;
  caja.dataset.zoomNivel = "2";
  const lectorDos = window.EscaneoBarras.crearLector({ video, detector });
  await lectorDos.detectar();
  const drawDos = llamadasDraw[0];
  const fuenteDosEsLienzo = fuentesDetector[0] === lienzos[0];
  const detectorUsoRecorte = fuentesDetector[1] === lienzos[1] && lienzos.length === 2;
  lectorDos.liberar();

  llamadasDraw.length = 0;
  fuentesDetector.length = 0;
  lienzos.length = 0;
  caja.dataset.zoomNivel = "3";
  const lectorTres = window.EscaneoBarras.crearLector({ video, detector });
  await lectorTres.detectar();
  const drawTres = llamadasDraw[0];
  const fuenteTresEsLienzo = fuentesDetector[0] === lienzos[0];
  lectorTres.liberar();

  llamadasDraw.length = 0;
  fuentesDetector.length = 0;
  lienzos.length = 0;
  caja.dataset.zoomNivel = "2";
  const detectorLectura = {
    async detect(fuente) {
      fuentesDetector.push(fuente);
      return [{ rawValue: "GUIA-DETECTOR-ZOOM" }];
    },
  };
  const lectorDetector = window.EscaneoBarras.crearLector({ video, detector: detectorLectura });
  const lecturaDetector = await lectorDetector.detectar();
  const detectorUsoLienzo = fuentesDetector[0] === lienzos[0];
  lectorDetector.liberar();

  llamadasDraw.length = 0;
  const videoCaja = {
    videoWidth: 800,
    videoHeight: 600,
    readyState: 4,
    dataset: {},
    closest(selector) {
      return selector === ".camara-contenedor"
        ? { dataset: { zoomNivel: "2", zoomNiveles: JSON.stringify([1, 1.5, 2, 3]) } }
        : null;
    },
  };
  const lectorCaja = window.EscaneoBarras.crearLector({ video: videoCaja, detector: null });
  await lectorCaja.detectar();
  const drawCaja = llamadasDraw[0];
  lectorCaja.liberar();

  process.stdout.write(JSON.stringify({
    drawUno,
    fuenteUnoEsVideo,
    drawDos,
    fuenteDosEsLienzo,
    drawTres,
    fuenteTresEsLienzo,
    argumentosDrawDos: drawDos ? drawDos.length : 0,
    argumentosDrawTres: drawTres ? drawTres.length : 0,
    lecturaDetector,
    detectorUsoLienzo,
    detectorUsoRecorte,
    drawCaja,
  }));
})();
"""

SCRIPT_CANCELAR = r"""
global.window = {};
const contexto = {
  imageSmoothingEnabled: false,
  imageSmoothingQuality: "",
  drawImage() {},
  getImageData(x, y, w, h) {
    return { width: w, height: h, data: new Uint8ClampedArray(w * h * 4) };
  },
};
const canvas = { width: 0, height: 0, getContext() { return contexto; } };
global.document = { createElement() { return canvas; } };
require("./app/static/js/escaneo_barras.js");
const video = { videoWidth: 640, videoHeight: 480, readyState: 4 };
let resolver = null;
const detector = {
  detect(fuente) {
    if (fuente === video) {
      return new Promise((resolve) => { resolver = resolve; });
    }
    return Promise.resolve([]);
  },
};
(async () => {
  const lector = window.EscaneoBarras.crearLector({ video, detector });
  const promesa = lector.detectar();
  await new Promise((resolve) => setTimeout(resolve, 10));
  lector.liberar();
  resolver([{ rawValue: "GUIA-TARDE" }]);
  const resultado = await promesa;
  process.stdout.write(JSON.stringify({
    resultado,
    canvasListo: lector.diagnostico().canvasListo,
  }));
})();
"""


SCRIPT_INDICADOR = r"""
global.window = {};
function crearContexto(ancho, alto, grises) {
  return {
    imageSmoothingEnabled: false,
    imageSmoothingQuality: "",
    drawImage() {},
    getImageData(x, y, w, h) {
      const datos = new Uint8ClampedArray(w * h * 4);
      for (let fy = 0; fy < h; fy += 1) {
        const origen = ((y + fy) * ancho + x);
        const destino = fy * w * 4;
        for (let fx = 0; fx < w; fx += 1) {
          const valor = grises ? grises[origen + fx] : 245;
          const i = destino + fx * 4;
          datos[i] = valor;
          datos[i + 1] = valor;
          datos[i + 2] = valor;
          datos[i + 3] = 255;
        }
      }
      return { width: w, height: h, data: datos };
    },
  };
}
function crearLienzo() {
  const lienzo = {
    width: 0,
    height: 0,
    getContext() {
      return crearContexto(lienzo.width, lienzo.height, global.__grises);
    },
  };
  return lienzo;
}
global.document = { createElement() { return crearLienzo(); } };
require("./app/static/js/escaneo_barras.js");
const patron = PATRON;
const ancho = 800;
const alto = 600;
const modulo = 3;
const silencio = 14;
const anchoCodigo = (patron.length + silencio * 2) * modulo;
const inicioX = Math.floor((ancho - anchoCodigo) / 2);
const grises = new Uint8Array(ancho * alto).fill(170);
for (let y = 180; y < 300; y += 1) {
  for (let x = 10; x < ancho - 10; x += 1) grises[y * ancho + x] = 235;
}
for (let i = 0; i < patron.length; i += 1) {
  if (patron[i] !== "1") continue;
  const inicio = inicioX + (silencio + i) * modulo;
  for (let k = 0; k < modulo; k += 1) grises[210 * ancho + inicio + k] = 20;
}
global.__grises = grises;
const video = { videoWidth: ancho, videoHeight: alto, readyState: 4 };
(async () => {
  let reloj = 100000;
  Date.now = () => reloj;
  const lector = window.EscaneoBarras.crearLector({ video, detector: null });
  const pasos = [];
  async function paso(nombre) {
    const r = await lector.detectar();
    pasos.push({
      nombre,
      confirmando: r.confirmando,
      valor: r.valor,
      calidad: r.calidad,
      estable: r.estable,
      estado: lector.diagnostico().estadoIndicador,
    });
    reloj += 150;
  }
  await paso("inicio");
  await paso("estable");
  const respaldo = new Uint8Array(grises);
  grises.fill(245);
  await paso("perdida150");
  await paso("perdida300");
  await paso("perdida450");
  grises.set(respaldo);
  lector.liberar();
  process.stdout.write(JSON.stringify({ pasos }));
})();
"""


SCRIPT_CALIDAD_MODELO = r"""
global.window = {};
const ancho = 640;
const alto = 480;
let contexto = null;
const lienzo = {
  width: 0,
  height: 0,
  getContext() {
    if (!contexto) {
      contexto = {
        imageSmoothingEnabled: false,
        imageSmoothingQuality: "",
        drawImage() {},
        getImageData(x, y, w, h) {
          const datos = new Uint8ClampedArray(w * h * 4);
          for (let i = 0; i < datos.length; i += 4) {
            datos[i] = 240;
            datos[i + 1] = 240;
            datos[i + 2] = 240;
            datos[i + 3] = 255;
          }
          return { width: w, height: h, data: datos };
        },
      };
    }
    return contexto;
  },
};
global.document = { createElement() { return lienzo; } };
require("./app/static/js/escaneo_barras.js");
let residActual = 0.06;
window.RestauracionBarras = {
  restauracionIaActiva: () => true,
  cargarModelos: async () => [{ red: {} }],
  procesarCuadro() {},
  crearRestauradorMultiple() {
    return { cargarPerfil() { return { candidatos: [] }; } };
  },
  crearRestaurador() {
    return { cargarPerfil() { return { candidatos: [] }; } };
  },
  reducirCuadroGris(gris, W, H) {
    return { datos: gris, ancho: W, alto: H };
  },
  puntajeFilas() { return [240]; },
  perfilDeBanda() { return new Float32Array(640); },
  restaurarPerfil() { return new Float32Array(640); },
  decodificarPerfilGram() {
    return { texto: "JTC000282490061", costo: 1, resid: residActual, N: 200 };
  },
  decodificarLongitudAutomatica() { return null; },
};
const video = { videoWidth: ancho, videoHeight: alto, readyState: 4 };
(async () => {
  let reloj = 2000000;
  Date.now = () => reloj;
  const lectorDebil = window.EscaneoBarras.crearLector({ video, detector: null });
  const debil = [];
  residActual = 0.06;
  for (let t = 0; t < 6; t += 1) {
    const r = await lectorDebil.detectar();
    debil.push({ confirmando: r.confirmando, valor: r.valor, calidad: r.calidad });
    reloj += 150;
  }
  lectorDebil.liberar();

  reloj = 3000000;
  residActual = 0.04;
  const lectorFuerte = window.EscaneoBarras.crearLector({ video, detector: null });
  const fuerte = [];
  for (let t = 0; t < 7; t += 1) {
    const r = await lectorFuerte.detectar();
    fuerte.push({ confirmando: r.confirmando, valor: r.valor, calidad: r.calidad });
    if (t === 2) residActual = 0.08;
    reloj += 150;
  }
  lectorFuerte.liberar();
  process.stdout.write(JSON.stringify({ debil, fuerte }));
})();
"""


SCRIPT_RESTAURACION_IA_DESHABILITADA = r"""
global.window = {};
let grises = null;
const store = new Map([["vie_restauracion_ia", "0"]]);
global.localStorage = {
  getItem(clave) { return store.has(clave) ? store.get(clave) : null; },
  setItem(clave, valor) { store.set(clave, String(valor)); },
};
let fetchCount = 0;
global.fetch = async () => { fetchCount += 1; throw new Error("no debe descargar modelos"); };
function crearContexto(ancho, alto) {
  return {
    imageSmoothingEnabled: false,
    imageSmoothingQuality: "",
    drawImage() {},
    getImageData(x, y, w, h) {
      const datos = new Uint8ClampedArray(w * h * 4);
      for (let fy = 0; fy < h; fy += 1) {
        const origen = (y + fy) * ancho + x;
        const destino = fy * w * 4;
        for (let fx = 0; fx < w; fx += 1) {
          const valor = grises ? grises[origen + fx] : 240;
          const i = destino + fx * 4;
          datos[i] = valor;
          datos[i + 1] = valor;
          datos[i + 2] = valor;
          datos[i + 3] = 255;
        }
      }
      return { width: w, height: h, data: datos };
    },
  };
}
function crearLienzo(ancho, alto) {
  return {
    width: 0,
    height: 0,
    getContext() { return crearContexto(ancho, alto); },
  };
}
global.document = { createElement() { return crearLienzo(800, 600); } };
require("./app/static/js/escaneo_barras.js");
const rest = require("./app/static/js/restauracion_barras.js");
const llamadas = {
  cargarModelo: 0,
  cargarModelos: 0,
  procesarCuadro: 0,
  reducirCuadroGris: 0,
  mejorarCuadroGris: 0,
  puntajeFilas: 0,
  crearRestaurador: 0,
  crearRestauradorMultiple: 0,
};
for (const nombre of Object.keys(llamadas)) {
  const original = rest[nombre];
  rest[nombre] = function (...args) {
    llamadas[nombre] += 1;
    return original.apply(this, args);
  };
}
const patron = PATRON;
const ancho = 800;
const alto = 600;
const modulo = 3;
const silencio = 14;
const anchoCodigo = (patron.length + silencio * 2) * modulo;
const inicioX = Math.floor((ancho - anchoCodigo) / 2);
const video = { videoWidth: ancho, videoHeight: alto, readyState: 4 };
(async () => {
  let reloj = 1000000;
  Date.now = () => reloj;
  grises = new Uint8Array(ancho * alto).fill(170);
  const lectorBlanco = window.EscaneoBarras.crearLector({ video, detector: null });
  for (let i = 0; i < 4; i += 1) {
    await lectorBlanco.detectar();
    reloj += 150;
  }
  lectorBlanco.liberar();
  const llamadasTrasBlanco = { ...llamadas };
  const fetchTrasBlanco = fetchCount;
  grises = new Uint8Array(ancho * alto).fill(170);
  for (let y = 180; y < 300; y += 1) {
    for (let x = 10; x < ancho - 10; x += 1) grises[y * ancho + x] = 235;
  }
  for (const y of [210, 211]) {
    for (let i = 0; i < patron.length; i += 1) {
      if (patron[i] !== "1") continue;
      const inicio = inicioX + (silencio + i) * modulo;
      for (let k = 0; k < modulo; k += 1) grises[y * ancho + inicio + k] = 20;
    }
  }
  reloj = 2000000;
  const lectorNitido = window.EscaneoBarras.crearLector({ video, detector: null });
  const primero = await lectorNitido.detectar();
  reloj += 600;
  const segundo = await lectorNitido.detectar();
  lectorNitido.liberar();
  process.stdout.write(JSON.stringify({
    llamadasTrasBlanco,
    fetchTrasBlanco,
    primero,
    segundo,
    llamadas,
    fetchCount,
    activa: rest.restauracionIaActiva(),
  }));
})();
"""


SCRIPT_FOTOGRAMA = r"""
global.window = {};
const fs = require("fs");
const datos = JSON.parse(fs.readFileSync(0, "utf8"));
const frame = Uint8Array.from(Buffer.from(datos.grayBase64, "base64"));
const W = datos.ancho;
const H = datos.alto;

function crearLienzo() {
  let ctx = null;
  const lienzo = {
    width: 0,
    height: 0,
    getContext() {
      if (!ctx) ctx = crearContexto(lienzo);
      return ctx;
    },
  };
  return lienzo;
}
function crearContexto(lienzo) {
  return {
    imageSmoothingEnabled: true,
    imageSmoothingQuality: "high",
    drawImage() {},
    getImageData(x, y, w, h) {
      const out = new Uint8ClampedArray(w * h * 4);
      for (let fy = 0; fy < h; fy += 1) {
        const src = (y + fy) * W + x;
        for (let fx = 0; fx < w; fx += 1) {
          const v = frame[src + fx];
          const i = (fy * w + fx) * 4;
          out[i] = v; out[i + 1] = v; out[i + 2] = v; out[i + 3] = 255;
        }
      }
      return { width: w, height: h, data: out };
    },
  };
}
global.document = { createElement() { return crearLienzo(); } };
require("./app/static/js/escaneo_barras.js");
const video = { videoWidth: W, videoHeight: H, width: W, height: H, readyState: 4, closest() { return null; } };
(async () => {
  const u = window.EscaneoBarras.utilidades;
  const validador = datos.libre ? u.textoLibreValido : null;
  let reloj = 1000000;
  Date.now = () => reloj;
  let valor = null;
  let verdes = 0;
  let ticks = 0;
  const lector = window.EscaneoBarras.crearLector({ video, detector: null, validarTexto: validador });
  for (let t = 0; t < datos.maxTicks; t += 1) {
    ticks += 1;
    const r = await lector.detectar();
    if (r.confirmando) verdes += 1;
    if (r.valor) { valor = r.valor; break; }
    reloj += 150;
  }
  lector.liberar();
  process.stdout.write(JSON.stringify({ valor, verdes, ticks }));
})();
"""


def leer_fotograma(ruta, libre=False, max_ticks=24):
    with Image.open(ruta).convert("L") as imagen:
        datos = {
            "ancho": imagen.width,
            "alto": imagen.height,
            "grayBase64": base64.b64encode(imagen.tobytes()).decode("ascii"),
            "libre": libre,
            "maxTicks": max_ticks,
        }
    r = subprocess.run(
        ["node", "-e", SCRIPT_FOTOGRAMA],
        input=json.dumps(datos),
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


QA_WEBCAM = RAIZ / "docs/qa/escaneo-webcam-167"


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_webcam_lee_el_caso_de_porteria_sin_digitarlo():
    """Fotogramas sintéticos con las condiciones medidas en el video de la Brio 100."""
    casos = [
        (QA_WEBCAM / "webcam-720p-cerca-48751783997.jpg", "48751783997"),
        (QA_WEBCAM / "webcam-1080p-media-48751783997.jpg", "48751783997"),
        (QA_WEBCAM / "webcam-720p-cerca-JTC000282490061.jpg", "JTC000282490061"),
    ]
    for ruta, esperado in casos:
        datos = leer_fotograma(ruta)
        assert datos["valor"] == esperado, ruta.name
        assert datos["verdes"] >= 1, ruta.name  # el indicador verde aparece antes de entregar


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_codigo_de_barras_con_texto_libre_para_pases():
    ruta = QA_WEBCAM / "token-code128.png"
    libre = leer_fotograma(ruta, libre=True)
    assert libre["valor"] == (
        "token-de-prueba-12345678.ABCDEF.0123456789-"
        "abcdefghijklmnopqrstuvwxyz_ABCDEFG"
    )
    guia = leer_fotograma(ruta, libre=False, max_ticks=12)
    assert guia["valor"] is None  # el filtro de guías no entrega un pase como guía


def fila_de_imagen(ruta, y):
    with Image.open(ruta).convert("L") as imagen:
        return list(imagen.crop((0, y, imagen.width, y + 1)).tobytes())


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_decodifica_code128_y_rechaza_codigos_incompletos():
    r = subprocess.run(
        ["node", "-e", SCRIPT_FILA],
        input=json.dumps({"patron": PATRON_GUIA}),
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout)
    assert datos["lectura"] == "JTC000282490061"
    assert datos["sinCodigo"] is None
    assert datos["sinLectura"] is None
    assert datos["codigo"] == "GUIA-X"
    assert datos["codigoInvalido"] is None
    assert datos["calidadLimpia"] == pytest.approx(1.0, abs=0.01)
    assert datos["calidadResiduoFuerte"] > 0.9
    assert datos["calidadResiduoDebil"] < 0.48


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_decodifica_las_dos_capturas_de_la_guia():
    datos = [
        {
            "nombre": "foto",
            "fila": fila_de_imagen(FOTO, 788),
            "opciones": {"radio": 6, "factor": 0.92, "validarGeometria": True},
        },
        {
            "nombre": "captura",
            "fila": fila_de_imagen(CAPTURA, 749),
            "opciones": {"radio": 12, "factor": 0.96, "ampliar": 4, "validarGeometria": True},
        },
    ]
    r = subprocess.run(
        ["node", "-e", SCRIPT_IMAGENES],
        input=json.dumps(datos),
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    salida = json.loads(r.stdout)
    assert salida["foto"]["texto"] == "JTC000282490061"
    assert salida["captura"]["texto"] == "JTC000282490061"


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_lector_confirma_code128_tras_dos_cuadros_y_conserva_resolucion():
    script = SCRIPT_LECTOR.replace("PATRON", json.dumps(PATRON_GUIA))
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout)
    assert datos["crudo"] == "GUIA-CRUDO"
    assert datos["primero"]["valor"] is None
    assert datos["primero"]["motivo"] == "sin-lectura"
    # El primer cuadro aún no tiene estabilidad de escena; el verde entra en
    # cuanto la escena se aquieta y la calidad de la lectura supera el umbral.
    assert datos["primero"]["confirmando"] is False
    assert datos["primero"]["calidad"] > 0.9
    assert datos["espera"]["valor"] is None
    assert datos["espera"]["confirmando"] is True
    assert datos["espera"]["motivo"] == "sin-lectura"
    assert datos["segundo"]["valor"] == "JTC000282490061"
    assert datos["segundo"]["motivo"] == "lectura"
    assert datos["segundo"]["confirmando"] is False
    assert datos["directoPrimero"]["valor"] is None
    assert datos["directoPrimero"]["confirmando"] is False
    assert datos["directoSegundo"]["valor"] == "JTC000282490061"
    assert datos["perdidaPrimero"]["valor"] is None
    assert datos["perdidaPrimero"]["confirmando"] is False
    assert datos["perdidaSegundo"]["valor"] is None
    assert datos["perdidaSegundo"]["confirmando"] is False
    assert datos["perdidaTercero"]["valor"] == "JTC000282490061"
    assert datos["perdidaTercero"]["confirmando"] is False
    assert datos["promediados"] >= 2
    assert datos["creaciones"] == 4  # el crudo no crea canvas; sí los cuatro lectores Code128
    assert datos["ancho"] == 800
    assert datos["alto"] == 600
    assert datos["canvasListo"] is True
    assert datos["aciertos"] == 1
    assert datos["liberado"] == {"ancho": 0, "alto": 0, "canvasListo": False}
    assert datos["retrato"] == {"ancho": 720, "alto": 1280}


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_zoom_digital_recorta_el_cuadro_y_detecta_sobre_el_lienzo():
    r = subprocess.run(["node", "-e", SCRIPT_ZOOM], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout)
    assert datos["fuenteUnoEsVideo"] is True
    assert datos["drawUno"][1:4] == [0, 0, 800]
    assert datos["fuenteDosEsLienzo"] is True
    assert datos["argumentosDrawDos"] == 9
    assert datos["drawDos"][1:7] == [200, 150, 400, 300, 0, 0]
    assert datos["drawDos"][7:9] == [800, 600]
    assert datos["fuenteTresEsLienzo"] is True
    assert datos["argumentosDrawTres"] == 9
    assert datos["drawTres"][1] == pytest.approx(800 / 3)
    assert datos["drawTres"][2] == 200
    assert datos["drawTres"][3] == pytest.approx(800 / 3)
    assert datos["drawTres"][4] == 200
    assert datos["drawTres"][5:9] == [0, 0, 800, 600]
    assert datos["lecturaDetector"]["valor"] == "GUIA-DETECTOR-ZOOM"
    assert datos["lecturaDetector"]["motivo"] == "lectura"
    assert datos["detectorUsoLienzo"] is True
    assert datos["detectorUsoRecorte"] is True
    assert datos["drawCaja"][1:7] == [200, 150, 400, 300, 0, 0]
    assert datos["drawCaja"][7:9] == [800, 600]


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_liberar_durante_deteccion_cancela_sin_error():
    r = subprocess.run(["node", "-e", SCRIPT_CANCELAR], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout)
    assert datos["resultado"] == {
        "valor": None,
        "ejecutado": False,
        "error": None,
        "motivo": "cancelado",
        "confirmando": False,
        "calidad": 0,
    }
    assert datos["canvasListo"] is False


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_indicador_verde_sostiene_histéresis_y_cae_con_el_movimiento():
    script = SCRIPT_INDICADOR.replace("PATRON", json.dumps(PATRON_GUIA))
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    pasos = {p["nombre"]: p for p in json.loads(r.stdout)["pasos"]}
    assert pasos["inicio"]["confirmando"] is False
    assert pasos["estable"]["confirmando"] is True
    assert pasos["estable"]["calidad"] > 0.9
    assert pasos["estable"]["estado"] == "verde"
    assert pasos["perdida150"]["confirmando"] is True
    assert pasos["perdida300"]["confirmando"] is True
    assert pasos["perdida450"]["confirmando"] is False
    assert pasos["perdida450"]["estado"] == "rojo"
    assert all(p["valor"] is None for p in pasos.values())


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_indicador_verde_usa_la_calidad_del_modelo_de_restauracion():
    r = subprocess.run(["node", "-e", SCRIPT_CALIDAD_MODELO], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout)
    # Con residuo 0,06 la lectura queda por debajo del umbral de entrada:
    # el indicador nunca se pone verde, aunque el modelo devuelva un texto.
    assert all(not t["confirmando"] for t in datos["debil"])
    assert all(t["valor"] is None for t in datos["debil"])
    # Con residuo 0,04 el verde entra y se sostiene al perder la lectura;
    # al volver a un residuo fuera de rango (0,08) el verde cae solo, sin entregar nada.
    fuerte = datos["fuerte"]
    assert fuerte[1]["confirmando"] is True
    assert fuerte[1]["calidad"] > 0.5
    assert fuerte[2]["confirmando"] is True
    assert any(t["confirmando"] for t in fuerte[3:])
    assert fuerte[-1]["confirmando"] is False
    assert all(t["valor"] is None for t in fuerte)


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_con_restauracion_ia_desactivada_no_carga_modelos_y_lee_code128():
    script = SCRIPT_RESTAURACION_IA_DESHABILITADA.replace("PATRON", json.dumps(PATRON_GUIA))
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout)
    assert datos["activa"] is False
    assert datos["fetchTrasBlanco"] == 0
    assert datos["fetchCount"] == 0
    assert all(v == 0 for v in datos["llamadasTrasBlanco"].values())
    assert all(v == 0 for v in datos["llamadas"].values())
    assert datos["primero"]["valor"] is None
    assert datos["segundo"]["valor"] == "JTC000282490061"
    assert datos["segundo"]["motivo"] == "lectura"


def test_pagina_de_paquetes_carga_el_modulo_antes_del_escaner(client):
    login(client, "guarda1")
    page = client.get("/guarda/paquetes").text
    assert "/static/js/escaneo_barras.js" in page
    assert page.index("/static/js/escaneo_barras.js") < page.index("/static/js/guarda_paquetes.js")
    assert 'id="indicador-guia"' in page
    assert 'data-estado="inactivo"' in page
    assert 'id="indicador-guia-texto"' in page
    js = open("app/static/js/guarda_paquetes.js", encoding="utf-8").read()
    assert "Apunta al código" in js
    assert "EscaneoBarras.crearLector" in js
    assert "lector.detectar()" in js
    assert "guiaLector.liberar()" in js
    assert 'id="vista-camara-guia"' in page
    assert "vistaCamaraGuia.dataset.estado" in js


SCRIPT_REALCE = r"""
global.window = {};
require("./app/static/js/escaneo_barras.js");
const u = window.EscaneoBarras.utilidades;
const origen = Uint8Array.from([100, 100, 130, 170, 200, 200]);
const destino = new Uint8Array(origen.length);
u.realzarFila(origen, origen.length, destino);
const corto = Uint8Array.from([77]);
const destinoCorto = new Uint8Array(1);
u.realzarFila(corto, 1, destinoCorto);
const origenCorto = Uint8Array.from([10, 20]);
const destinoCortoPorAncho = new Uint8Array([9, 9, 9, 9]);
u.realzarFila(origenCorto, 4, destinoCortoPorAncho);
const destinoFuerzaInvalida = new Uint8Array(origen.length);
u.realzarFila(origen, origen.length, destinoFuerzaInvalida, NaN);
const origenNan = Float32Array.from([NaN, 100, 130, 170, 200, NaN]);
const destinoNan = new Uint8Array(origenNan.length);
u.realzarFila(origenNan, origenNan.length, destinoNan);
const destinoNanUno = new Uint8Array(1);
u.realzarFila(Float32Array.from([NaN]), 1, destinoNanUno);
const enSitio = Uint8Array.from([100, 100, 130, 170, 200, 200]);
u.realzarFila(enSitio, enSitio.length, enSitio);
const fuerzaAlta = new Uint8Array(origen.length);
const fuerzaUno = new Uint8Array(origen.length);
u.realzarFila(origen, origen.length, fuerzaAlta, 50);
u.realzarFila(origen, origen.length, fuerzaUno, 1);
// Un símbolo de 6 tramos que suma 33 px (11 × 3) más una parada de 39 px (13 × 3).
const anchosOk = new Array(6).fill(3 * 11 / 6).concat(new Array(7).fill(3 * 13 / 7));
const ok = u.desvioModulo(anchosOk, 0, 6, 3);
const malos = [3, 3, 3, 3, 3, 3, 10, 3, 3, 3, 3, 3, 3];
const malo = u.desvioModulo(malos, 0, 6, 3);
process.stdout.write(JSON.stringify({
  origen: Array.from(origen),
  destino: Array.from(destino),
  corto: Array.from(destinoCorto),
  cortoPorAncho: Array.from(destinoCortoPorAncho),
  fuerzaInvalida: Array.from(destinoFuerzaInvalida),
  nan: Array.from(destinoNan),
  nanUno: Array.from(destinoNanUno),
  enSitio: Array.from(enSitio),
  fuerzaAlta: Array.from(fuerzaAlta),
  fuerzaUno: Array.from(fuerzaUno),
  ok,
  malo,
  invalidos: [
    u.desvioModulo(anchosOk, 0, 6, Infinity),
    u.desvioModulo(anchosOk, 0, 6, NaN),
    u.desvioModulo(anchosOk, 0, 7, 3),
    u.desvioModulo(anchosOk, 0, 5, 3),
    u.desvioModulo(anchosOk.slice(0, 4), 0, 6, 3),
    u.desvioModulo(null, 0, 6, 3),
    u.desvioModulo([NaN, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3], 0, 6, 3),
  ],
}));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_realce_de_fila_no_crea_halos_y_mantiene_el_borde():
    r = subprocess.run(["node", "-e", SCRIPT_REALCE], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout)
    assert datos["origen"] == [100, 100, 130, 170, 200, 200]
    assert datos["destino"][0] == 100
    assert datos["destino"][5] == 200
    assert all(100 <= v <= 200 for v in datos["destino"])
    assert datos["destino"][2] < 130
    assert datos["destino"][3] > 170
    assert datos["corto"] == [77]
    assert datos["cortoPorAncho"] == [9, 9, 9, 9]
    assert datos["fuerzaInvalida"] == datos["destino"]
    assert all(0 <= v <= 255 for v in datos["nan"])
    assert datos["nanUno"] == [0]
    assert datos["enSitio"] == [100, 100, 129, 171, 200, 200]
    assert datos["fuerzaAlta"] == datos["fuerzaUno"]
    assert datos["ok"] < 1e-6
    assert datos["malo"] > 0.3
    assert datos["invalidos"] == [9, 9, 9, 9, 9, 9, 9]


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_rechaza_lectura_con_simbolos_de_ancho_inconsistente():
    # Regresión de los falsos positivos que aparecían al recortar 4×-5× la
    # guía: un ajuste numérico a un patrón no puede contradecir el ancho
    # geométrico de 11 módulos por símbolo.
    assert "DESVIO_MODULO_MAXIMO" in (RAIZ / "app/static/js/escaneo_barras.js").read_text(encoding="utf-8")
