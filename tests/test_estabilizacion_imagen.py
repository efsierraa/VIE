"""Pruebas del módulo de estabilización de imagen del lector de códigos.

Las pruebas puras corren en Node sobre cuadros sintéticos y un localStorage
simulado. La integración usa el lector EscaneoBarras con vídeo y canvas
falsos; no requieren cámara ni navegador.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
PATRON_GUIA = Path("tests/test_escaneo_barras.py").read_text(encoding="utf-8").split("PATRON_GUIA = (", 1)[1].split(")", 1)[0]
PATRON_GUIA = "".join(parte.strip().strip('"') for parte in PATRON_GUIA.splitlines() if parte.strip())


def _node(script: str) -> dict:
    r = subprocess.run(
        ["node", "-e", script],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, f"node falló:\nSTDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}"
    salida = r.stdout.strip().splitlines()
    return json.loads(salida[-1] if salida else "{}")


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modulo_estabilizacion_preferencia_nitidez_registro_y_espera():
    script = r"""
global.window = {};
const almacen = new Map();
global.localStorage = {
  getItem(clave) { return almacen.has(clave) ? almacen.get(clave) : null; },
  setItem(clave, valor) { almacen.set(clave, String(valor)); },
  removeItem(clave) { almacen.delete(clave); },
};
require("./app/static/js/estabilizacion_imagen.js");
const api = window.EstabilizacionImagen;
const salida = {};

function textura(W, H, dx, dy, suave = false) {
  const f = new Uint8Array(W * H);
  for (let y = 0; y < H; y += 1) {
    for (let x = 0; x < W; x += 1) {
      const sx = x - dx;
      const sy = y - dy;
      let v = 140;
      if (sx >= 0 && sy >= 0 && sx < W && sy < H) {
        if (suave) {
          v = Math.round(140 + 20 * Math.sin(sx / 30 + sy / 40));
        } else {
          v = Math.round(128 + 55 * Math.sin(sx / 7 + sy / 11) + 30 * Math.cos(sy / 9 - sx / 13));
        }
      }
      f[y * W + x] = Math.max(0, Math.min(255, v));
    }
  }
  return f;
}

salida.activa_por_defecto = api.estabilizacionActiva();
salida.guardar_true = api.guardarEstabilizacion(true);
salida.activa_true = api.estabilizacionActiva();
salida.valor_guardado = almacen.get(api.CLAVE_ESTABILIZACION);
salida.guardar_false = api.guardarEstabilizacion(false);
salida.activa_false = api.estabilizacionActiva();

const W = 192;
const H = 144;
const nitido = textura(W, H, 0, 0, false);
const borroso = textura(W, H, 0, 0, true);
salida.nitidez_nitido = api.evaluarNitidez(nitido, W, H);
salida.nitidez_borroso = api.evaluarNitidez(borroso, W, H);
const soloIzquierda = new Uint8Array(nitido);
for (let y = 0; y < H; y += 1) {
  for (let x = W / 2; x < W; x += 1) soloIzquierda[y * W + x] = 128;
}
salida.nitidez_mitad_izq = api.evaluarNitidez(soloIzquierda, W, H, { roi: { x0: 0, y0: 0, x1: W / 2, y1: H } });
salida.nitidez_mitad_der = api.evaluarNitidez(soloIzquierda, W, H, { roi: { x0: W / 2, y0: 0, x1: W, y1: H } });

const f0 = textura(W, H, 0, 0);
const f1 = textura(W, H, 5, 2);
const f2 = textura(W, H, -3, 4);
const r = api.estabilizarRafaga([f0, f1, f2], W, H);
salida.rafaga_metodo = r.metodo;
salida.rafaga_indice = r.indice;
salida.rafaga_longitud = r.cuadro.length;
salida.rafaga_desplazamientos = r.desplazamientos.map(([dx, dy]) => [Math.round(dx * 100) / 100, Math.round(dy * 100) / 100]);
salida.rafaga_referencia = r.indiceNitido;
const uno = api.estabilizarRafaga([f0], W, H);
salida.unico_metodo = uno.metodo;
salida.unico_mismo = uno.cuadro instanceof Uint8Array && uno.cuadro.length === f0.length && uno.cuadro.every((v, i) => v === f0[i]);
let errorVacio = "";
try { api.estabilizarRafaga([], W, H); } catch (err) { errorVacio = String(err.message || err); }
salida.error_vacio = errorVacio.includes("faltan cuadros");

(async () => {
  const conApi = {
    requestVideoFrameCallback(cb) { setTimeout(() => cb(0, {}), 1); return 7; },
    cancelVideoFrameCallback() {},
  };
  salida.espera_api = await api.siguienteFotograma(conApi, { timeoutMs: 40 });
  const sinRespuesta = {
    requestVideoFrameCallback() { return 8; },
    cancelVideoFrameCallback() {},
  };
  salida.espera_timeout = await api.siguienteFotograma(sinRespuesta, { timeoutMs: 8 });
  salida.espera_fallback = await api.siguienteFotograma({}, { timeoutMs: 20 });
  process.stdout.write(JSON.stringify(salida));
})();
"""
    datos = _node(script)
    assert datos["activa_por_defecto"] is False
    assert datos["guardar_true"] is True
    assert datos["activa_true"] is True
    assert datos["valor_guardado"] == "1"
    assert datos["guardar_false"] is True
    assert datos["activa_false"] is False
    assert datos["nitidez_nitido"] > datos["nitidez_borroso"]
    assert datos["nitidez_mitad_izq"] > datos["nitidez_mitad_der"]
    assert datos["rafaga_longitud"] == 192 * 144
    assert datos["rafaga_referencia"] in (0, 1, 2)
    assert datos["rafaga_metodo"] in ("nitido", "fusion")
    assert datos["unico_metodo"] == "nitido"
    assert datos["unico_mismo"] is True
    assert datos["error_vacio"] is True
    assert datos["espera_api"] is True
    assert datos["espera_timeout"] is False
    assert datos["espera_fallback"] is False
    # El registro debe acercarse al desplazamiento real de cada cuadro.
    reales = [(0, 0), (5, 2), (-3, 4)]
    ref = datos["rafaga_referencia"]
    for i, (dx, dy) in enumerate(datos["rafaga_desplazamientos"]):
        esperado_x = reales[i][0] - reales[ref][0]
        esperado_y = reales[i][1] - reales[ref][1]
        assert abs(dx - esperado_x) < 2.5, (i, dx, esperado_x)
        assert abs(dy - esperado_y) < 2.5, (i, dy, esperado_y)


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_lector_usa_rafaga_si_la_preferencia_esta_activa_y_lee_codigo_y_qr():
    script = r"""
global.window = {};
const almacen = new Map([["vie_estabilizacion_imagen", "1"]]);
global.localStorage = {
  getItem(clave) { return almacen.has(clave) ? almacen.get(clave) : null; },
  setItem(clave, valor) { almacen.set(clave, String(valor)); },
};
require("./app/static/js/estabilizacion_imagen.js");
require("./app/static/js/escaneo_barras.js");
const PATRON = __PATRON__;
const W = 800;
const H = 600;

function cuadroConCodigo(desenfoque) {
  const f = new Uint8Array(W * H).fill(230);
  const modulo = 3;
  const silencio = 14;
  const inicioX = Math.floor((W - (PATRON.length + silencio * 2) * modulo) / 2);
  for (let i = 0; i < PATRON.length; i += 1) {
    if (PATRON[i] !== "1") continue;
    const x0 = inicioX + (silencio + i) * modulo;
    for (let y = 220; y < 330; y += 1) {
      for (let x = x0; x < x0 + modulo; x += 1) {
        for (let k = -desenfoque; k <= desenfoque; k += 1) {
          const xx = x + k;
          if (xx >= 0 && xx < W) f[y * W + xx] = 20;
        }
      }
    }
  }
  return f;
}

const borroso = cuadroConCodigo(2);
const nitido = cuadroConCodigo(0);
// Ventana de 30 fps: cada intento toma 3 cuadros consecutivos (avanza 2). El
// primero del intento siempre es borroso; los dos siguientes contienen el nítido.
const ventana = [
  borroso, nitido, nitido,
  borroso, nitido, nitido,
  borroso, nitido, nitido,
  borroso, nitido, nitido,
];
let indiceFrame = 0;
let framesServidos = 0;
const video = {
  videoWidth: W,
  videoHeight: H,
  width: W,
  height: H,
  readyState: 4,
  get cuadro() { return ventana[Math.min(indiceFrame, ventana.length - 1)]; },
  requestVideoFrameCallback(cb) {
    setTimeout(() => {
      framesServidos += 1;
      indiceFrame = Math.min(indiceFrame + 1, ventana.length - 1);
      cb(0, {});
    }, 0);
    return framesServidos;
  },
  cancelVideoFrameCallback() {},
};
let actual = borroso;
function crearContexto() {
  return {
    imageSmoothingEnabled: false,
    imageSmoothingQuality: "",
    drawImage(fuente) {
      if (fuente && fuente.cuadro) actual = fuente.cuadro;
    },
    getImageData(x, y, w, h) {
      const datos = new Uint8ClampedArray(w * h * 4);
      for (let fy = 0; fy < h; fy += 1) {
        for (let fx = 0; fx < w; fx += 1) {
          const v = actual[(y + fy) * W + (x + fx)] ?? 230;
          const i = (fy * w + fx) * 4;
          datos[i] = v; datos[i + 1] = v; datos[i + 2] = v; datos[i + 3] = 255;
        }
      }
      return { width: w, height: h, data: datos };
    },
    createImageData(w, h) {
      return { width: w, height: h, data: new Uint8ClampedArray(w * h * 4) };
    },
    putImageData() {},
  };
}
function crearLienzo() {
  return {
    width: 0,
    height: 0,
    getContext() { return crearContexto(); },
  };
}
global.document = { createElement() { return crearLienzo(); } };

(async () => {
  let reloj = 1000000;
  Date.now = () => reloj;
  let qrLlamadas = 0;
  const lectorQr = window.EscaneoBarras.crearLector({
    video,
    detector: null,
    decodificarQr: async () => {
      qrLlamadas += 1;
      return "TOKEN-QR-ESTABILIZADO";
    },
  });
  const qr = await lectorQr.detectar();
  const diagQr = lectorQr.diagnostico();
  lectorQr.liberar();

  // Sin callback QR: el lector debe leer Code128 del cuadro nítido de la ráfaga
  // y cumplir la estabilidad de 600 ms entre intentos.
  reloj = 2000000;
  const lector = window.EscaneoBarras.crearLector({ video, detector: null });
  const primero = await lector.detectar();
  reloj += 700;
  const segundo = await lector.detectar();
  const diag = lector.diagnostico();
  lector.liberar();
  process.stdout.write(JSON.stringify({
    qrMotivo: qr.motivo,
    qrValor: qr.valor,
    qrLlamadas,
    rafagasQr: diagQr.rafagas,
    cuadrosQr: diagQr.cuadrosRafaga,
    estabilizacionQr: diagQr.estabilizacion,
    metodoQr: diagQr.rafagaMetodo,
    primeroMotivo: primero.motivo,
    segundoValor: segundo.valor,
    segundoMotivo: segundo.motivo,
    rafagas: diag.rafagas,
    cuadrosRafaga: diag.cuadrosRafaga,
    metodo: diag.rafagaMetodo,
  }));
})();
"""
    script = script.replace("__PATRON__", json.dumps(PATRON_GUIA))
    datos = _node(script)
    assert datos["qrMotivo"] == "lectura"
    assert datos["qrValor"] == "TOKEN-QR-ESTABILIZADO"
    assert datos["qrLlamadas"] == 1
    assert datos["estabilizacionQr"] is True
    assert datos["rafagasQr"] == 1
    assert datos["cuadrosQr"] == 3
    assert datos["metodoQr"] in ("nitido", "fusion")
    assert datos["segundoValor"] == "JTC000282490061"
    assert datos["segundoMotivo"] == "lectura"
    assert datos["rafagas"] >= 2
    assert datos["cuadrosRafaga"] == 3
    assert datos["metodo"] in ("nitido", "fusion")


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_lector_sin_preferencia_no_arma_rafaga_ni_llama_qr():
    script = r"""
global.window = {};
const almacen = new Map([["vie_estabilizacion_imagen", "0"]]);
global.localStorage = {
  getItem(clave) { return almacen.has(clave) ? almacen.get(clave) : null; },
  setItem(clave, valor) { almacen.set(clave, String(valor)); },
};
require("./app/static/js/estabilizacion_imagen.js");
require("./app/static/js/escaneo_barras.js");
const W = 640;
const H = 360;
const lienzo = {
  width: 0,
  height: 0,
  getContext() {
    return {
      imageSmoothingEnabled: false,
      imageSmoothingQuality: "",
      drawImage() {},
      getImageData(x, y, w, h) {
        const datos = new Uint8ClampedArray(w * h * 4);
        for (let i = 0; i < datos.length; i += 4) { datos[i] = 200; datos[i + 1] = 200; datos[i + 2] = 200; datos[i + 3] = 255; }
        return { width: w, height: h, data: datos };
      },
      createImageData(w, h) { return { width: w, height: h, data: new Uint8ClampedArray(w * h * 4) }; },
      putImageData() {},
    };
  },
};
global.document = { createElement() { return lienzo; } };
let llamadasRafc = 0;
const video = {
  videoWidth: W, videoHeight: H, width: W, height: H, readyState: 4,
  requestVideoFrameCallback() { llamadasRafc += 1; return 1; },
  cancelVideoFrameCallback() {},
};
(async () => {
  let qrLlamadas = 0;
  const lector = window.EscaneoBarras.crearLector({
    video,
    detector: null,
    decodificarQr: async () => { qrLlamadas += 1; return "NO-DEBE"; },
  });
  const r = await lector.detectar();
  const d = lector.diagnostico();
  lector.liberar();
  process.stdout.write(JSON.stringify({
    motivo: r.motivo,
    valor: r.valor,
    qrLlamadas,
    rafagas: d.rafagas,
    cuadrosRafaga: d.cuadrosRafaga,
    estable: d.estable,
    llamadasRafc,
  }));
})();
"""
    datos = _node(script)
    assert datos["motivo"] == "sin-lectura"
    assert datos["valor"] is None
    assert datos["qrLlamadas"] == 0
    assert datos["rafagas"] == 0
    assert datos["cuadrosRafaga"] == 0
    assert datos["llamadasRafc"] == 0


def test_estabilizacion_presente_en_todos_los_lectores_y_configuracion():
    base = Path("app/templates/base.html").read_text(encoding="utf-8")
    assert "/static/js/estabilizacion_imagen.js" in base
    assert base.index("/static/js/camara_dispositivo.js") < base.index("/static/js/estabilizacion_imagen.js")
    plantilla = Path("app/templates/_configuracion_camara.html").read_text(encoding="utf-8")
    assert 'id="config-camara-estabilizacion"' in plantilla
    assert 'id="config-camara-estabilizacion-ayuda"' in plantilla
    assert "mostrar_estabilizacion_camara" in plantilla
    controlador = Path("app/static/js/configuracion_camara.js").read_text(encoding="utf-8")
    for texto in (
        "EstabilizacionImagen",
        "estabilizacionActiva",
        "guardarEstabilizacion",
        "config-camara-estabilizacion",
        "config-camara-estabilizacion-sin-modulo",
    ):
        assert texto in controlador
    porteria = Path("app/static/js/porteria.js").read_text(encoding="utf-8")
    for texto in (
        "EstabilizacionImagen",
        "CLAVE_ESTABILIZACION",
        "decodificarQrEstabilizado",
        "cargarJsQR",
        "textoQrDeVisor",
    ):
        assert texto in porteria
    assert "config-camara-estabilizacion" not in porteria
    modulo = Path("app/static/js/estabilizacion_imagen.js").read_text(encoding="utf-8")
    assert 'vie_estabilizacion_imagen' in modulo
    assert 'CLAVE_ESTABILIZACION' in modulo
    escaneo = Path("app/static/js/escaneo_barras.js").read_text(encoding="utf-8")
    for texto in ("EstabilizacionImagen", "estabilizarRafaga", "decodificarQr", "capturarRafaga", "rafagas"):
        assert texto in escaneo
    identificacion = Path("app/static/js/identificacion.js").read_text(encoding="utf-8")
    for texto in ("EstabilizacionImagen", "estabilizarRafaga", "capturarRafagaDocumento"):
        assert texto in identificacion
