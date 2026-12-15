"""Pruebas de las funciones de mejora de imagen del escáner de guías.

Se ejecutan en Node sobre píxeles sintéticos: no dependen de una cámara ni de
BarcodeDetector. La sintaxis del módulo la cubre test_sintaxis_js.py.
"""
import json
import shutil
import subprocess

import pytest

from conftest import login

SCRIPT = r"""
global.window = {};
require('./app/static/js/escaneo_barras.js');
const api = window.EscaneoBarras;
const u = api.utilidades;

const grises = Array.from(u.aGrises({
  data: new Uint8ClampedArray([255, 255, 255, 255, 0, 0, 0, 255]),
  width: 2,
  height: 1,
}, new Uint8Array(2)));
const contraste = Array.from(u.estirarContraste(
  Uint8Array.from([100, 110, 120, 130]),
  new Uint8Array(4),
));
const uniforme = Array.from(u.estirarContraste(
  Uint8Array.from([100, 100, 100]),
  new Uint8Array(3),
));

const ancho = 64;
const alto = 32;
const imagen = new Uint8Array(ancho * alto);
for (let y = 0; y < alto; y += 1) {
  for (let x = 0; x < ancho; x += 1) {
    let valor = 180 + Math.floor(x * 40 / 63);
    if ((x >= 10 && x <= 13) || (x >= 20 && x <= 23)) valor = 20;
    imagen[y * ancho + x] = valor;
  }
}
const adaptativa = u.umbralAdaptativo(
  imagen,
  ancho,
  alto,
  new Uint8Array(ancho * alto),
  new Int32Array((ancho + 1) * (alto + 1)),
);
const otsu = Array.from(u.umbralOtsu(
  Uint8Array.from([20, 20, 20, 200, 200, 200]),
  new Uint8Array(6),
));
const centro = new Uint8Array(9);
centro[4] = 100;
const enfoque = Array.from(u.enfocar(centro, 3, 3, new Uint8Array(9)));
const suavizado = Array.from(u.suavizarVertical(
  Uint8Array.from([0, 100, 0]),
  1,
  3,
  new Uint8Array(3),
));
const rgba = Array.from(u.canalAImagenData(Uint8Array.from([10, 20]), new Uint8ClampedArray(8)));
const codigo = u.primerCodigo([null, {rawValue: ""}, {rawValue: "GUIA-X"}]);
const codigoInvalido = u.primerCodigo(null);

process.stdout.write(JSON.stringify({
  crearLector: typeof api.crearLector,
  grises,
  contraste,
  uniforme,
  barra: adaptativa[16 * ancho + 11],
  fondo: adaptativa[16 * ancho + 50],
  otsu,
  enfoque,
  suavizado,
  rgba,
  codigo,
  codigoInvalido,
}));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_mejora_de_imagen_para_codigos_de_barras():
    r = subprocess.run(
        ["node", "-e", SCRIPT],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout)

    assert datos["crearLector"] == "function"
    assert datos["grises"] == [255, 0]
    assert datos["contraste"][0] == 0
    assert datos["contraste"][-1] == 255
    assert datos["contraste"] == sorted(datos["contraste"])
    assert datos["uniforme"] == [100, 100, 100]

    # El umbral adaptativo separa las barras oscuras del fondo con degradado.
    assert datos["barra"] == 0
    assert datos["fondo"] == 255
    assert datos["otsu"] == [0, 0, 0, 255, 255, 255]

    # El enfoque aumenta el contraste del centro y no desborda los bordes.
    assert datos["enfoque"][4] == 255
    assert datos["enfoque"][0] == 0
    assert datos["suavizado"] == [25, 50, 25]
    assert datos["rgba"] == [10, 10, 10, 255, 20, 20, 20, 255]
    assert datos["codigo"] == "GUIA-X"
    assert datos["codigoInvalido"] is None


SCRIPT_LECTOR = r"""
global.window = {};
let dibujos = 0;
let puts = 0;
let detectCanvas = 0;
let creaciones = 0;
const contexto = {
  imageSmoothingEnabled: false,
  imageSmoothingQuality: "",
  createImageData(ancho, alto) {
    return {width: ancho, height: alto, data: new Uint8ClampedArray(ancho * alto * 4)};
  },
  drawImage() { dibujos += 1; },
  getImageData(anchoY, altoY, ancho, alto) {
    return {width: ancho, height: alto, data: new Uint8ClampedArray(ancho * alto * 4)};
  },
  putImageData() { puts += 1; },
};
const canvas = {width: 0, height: 0, getContext() { return contexto; }};
global.document = {createElement() { creaciones += 1; return canvas; }};
require('./app/static/js/escaneo_barras.js');
const video = {videoWidth: 640, videoHeight: 480};
const detectorMejora = {
  async detect(fuente) {
    if (fuente === video) return [];
    detectCanvas += 1;
    return [{rawValue: "GUIA-MEJORADA"}];
  },
};
const detectorCrudo = {
  async detect() { return [{rawValue: "GUIA-CRUDO"}]; },
};
(async () => {
  const lector = window.EscaneoBarras.crearLector({
    video,
    detector: detectorMejora,
    msEntreMejoras: 0,
  });
  const resultadoMejorada = await lector.detectar();
  const inicial = lector.diagnostico();
  video.videoWidth = 1280;
  video.videoHeight = 720;
  const resultadoSegunda = await lector.detectar();
  const resultadoCrudo = await window.EscaneoBarras.crearLector({
    video,
    detector: detectorCrudo,
  }).detectar();
  const final = lector.diagnostico();
  lector.liberar();
  const liberado = lector.diagnostico();
  process.stdout.write(JSON.stringify({
    mejorada: resultadoMejorada.valor,
    ejecutada: resultadoMejorada.ejecutado,
    segunda: resultadoSegunda.valor,
    crudo: resultadoCrudo.valor,
    dibujos,
    puts,
    detectCanvas,
    creaciones,
    ancho: canvas.width,
    alto: canvas.height,
    anchoInicial: inicial.ancho,
    altoInicial: inicial.alto,
    canvasListo: final.canvasListo,
    aciertos: final.aciertosMejorados,
    intentos: final.intentosMejorados,
    liberadoAncho: liberado.ancho,
    liberadoAlto: liberado.alto,
    liberadoOcupado: liberado.ocupado,
    liberadoCanvas: liberado.canvasListo,
  }));
})();
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_lector_usa_cuadro_crudo_y_cae_a_variantes_mejoradas():
    r = subprocess.run(["node", "-e", SCRIPT_LECTOR], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout)
    assert datos["crudo"] == "GUIA-CRUDO"
    assert datos["mejorada"] == "GUIA-MEJORADA"
    assert datos["ejecutada"] is True
    assert datos["segunda"] == "GUIA-MEJORADA"
    assert datos["dibujos"] == 2
    assert datos["puts"] == 2
    assert datos["detectCanvas"] == 2
    assert datos["creaciones"] == 1
    assert datos["ancho"] == 1280
    assert datos["alto"] == 720
    assert datos["anchoInicial"] == 1280
    assert datos["altoInicial"] == 960
    assert datos["canvasListo"] is True
    assert datos["aciertos"] == 2
    assert datos["intentos"] == 2
    assert datos["liberadoAncho"] == 0
    assert datos["liberadoAlto"] == 0
    assert datos["liberadoOcupado"] is False
    assert datos["liberadoCanvas"] is False


SCRIPT_CANCELAR = r"""
global.window = {};
const contexto = {
  imageSmoothingEnabled: false,
  imageSmoothingQuality: "",
  createImageData(ancho, alto) {
    return {width: ancho, height: alto, data: new Uint8ClampedArray(ancho * alto * 4)};
  },
  drawImage() {},
  getImageData(anchoY, altoY, ancho, alto) {
    return {width: ancho, height: alto, data: new Uint8ClampedArray(ancho * alto * 4)};
  },
  putImageData() {},
};
const canvas = {width: 0, height: 0, getContext() { return contexto; }};
global.document = {createElement() { return canvas; }};
require('./app/static/js/escaneo_barras.js');
const video = {videoWidth: 640, videoHeight: 480};
let resolver = null;
const detector = {
  async detect(fuente) {
    if (fuente === video) return [];
    return new Promise((resolve) => { resolver = resolve; });
  },
};
(async () => {
  const lector = window.EscaneoBarras.crearLector({
    video,
    detector,
    msEntreMejoras: 0,
  });
  const promesa = lector.detectar();
  await new Promise((resolve) => setTimeout(resolve, 10));
  lector.liberar();
  resolver([{rawValue: "GUIA-TARDE"}]);
  const resultado = await promesa;
  process.stdout.write(JSON.stringify({
    resultado,
    canvasListo: lector.diagnostico().canvasListo,
  }));
})();
"""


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
    }
    assert datos["canvasListo"] is False


def test_pagina_de_paquetes_carga_el_modulo_antes_del_escaner(client):
    login(client, "guarda1")
    page = client.get("/guarda/paquetes").text
    assert "/static/js/escaneo_barras.js" in page
    assert page.index("/static/js/escaneo_barras.js") < page.index("/static/js/guarda_paquetes.js")
    js = open("app/static/js/guarda_paquetes.js", encoding="utf-8").read()
    assert "EscaneoBarras.crearLector" in js
    assert "lector.detectar()" in js
    assert "guiaLector.liberar()" in js
