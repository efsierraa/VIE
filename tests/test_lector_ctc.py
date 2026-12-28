"""Pruebas del lector directo CTC 1D (brazos B y D, política de acuerdo)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
FIXTURES = RAIZ / "tests" / "fixtures" / "restauracion"


def test_activos_del_lector_ctc_presentes():
    assert (RAIZ / "app" / "static" / "js" / "lector_ctc.js").is_file()
    esperados = {"b": 406_140, "d": 409_693}
    for clave, total in esperados.items():
        meta_path = RAIZ / "app" / "static" / f"modelo_lector_ctc_{clave}.json"
        bin_path = RAIZ / "app" / "static" / f"modelo_lector_ctc_{clave}.bin"
        assert meta_path.is_file() and bin_path.is_file()
        assert bin_path.stat().st_size > 100_000
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        assert meta["arch"] == "LectorCTC1D"
        assert meta["c"] == 48
        assert meta["classes"] == 108
        assert meta["T"] == 320
        assert meta["total"] == total
        assert meta["layers"][0]["name"] == "stem.0.weight"


def test_plantillas_cargan_el_lector_ctc_junto_al_lector():
    parcial = (RAIZ / "app" / "templates" / "_lector_ctc_script.html").read_text(encoding="utf-8")
    assert "estatico('/static/js/lector_ctc.js')" in parcial
    for nombre in ("b", "d"):
        assert f"estatico('/static/modelo_lector_ctc_{nombre}.json')" in parcial
        assert f"estatico('/static/modelo_lector_ctc_{nombre}.bin')" in parcial
    for nombre in ("guarda.html", "guarda_paquetes.html", "developer.html"):
        html = (RAIZ / "app" / "templates" / nombre).read_text(encoding="utf-8")
        assert '{% include "_lector_ctc_script.html" %}' in html
        assert html.find("estatico('/static/js/escaneo_barras.js')") < \
            html.find('{% include "_lector_ctc_script.html" %}')


NODE_SCRIPT = r"""
const fs = require("fs");
const L = require("./app/static/js/lector_ctc.js");
const P = L._privado;
global.fetch = async (url) => {
  const ruta = "app" + url;
  if (url.endsWith(".json")) {
    return { ok: true, json: async () => JSON.parse(fs.readFileSync(ruta, "utf8")) };
  }
  const b = fs.readFileSync(ruta);
  return { ok: true, arrayBuffer: async () => b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength) };
};
(async () => {
  const esperados = [];
  const manifest = JSON.parse(fs.readFileSync("tests/fixtures/restauracion/perfiles_principal.json", "utf8"));
  const bruto = fs.readFileSync("tests/fixtures/restauracion/perfiles_principal.f32");
  const datos = new Float32Array(bruto.buffer.slice(bruto.byteOffset, bruto.byteOffset + bruto.byteLength));
  for (let i = 0; i < manifest.length; i += 1) {
    const perfil = datos.slice(i * 640, (i + 1) * 640);
    const res = await L.leerPerfilAsync(perfil);
    esperados.push({ esperado: manifest[i].texto, leido: res ? res.texto : null });
  }
  // Sin modelos cargados leerPerfil devuelve null.
  L.liberar();
  const trasLiberar = L.leerPerfil(new Float32Array(640));
  console.log(JSON.stringify({ esperados, trasLiberar }));
  process.exit(0);
})().catch((err) => { console.error(err); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_lector_ctc_lee_perfiles_reales_y_respeta_liberar():
    resultado = subprocess.run(
        ["node", "-e", NODE_SCRIPT], cwd=RAIZ, capture_output=True,
        text=True, timeout=120,
    )
    assert resultado.returncode == 0, resultado.stderr
    datos = json.loads(resultado.stdout)
    assert datos["trasLiberar"] is None
    for caso in datos["esperados"]:
        assert caso["leido"] == caso["esperado"]


NODE_POLITICA = r"""
const L = require("./app/static/js/lector_ctc.js");
const P = L._privado;
const r = (texto, puntaje) => ({ texto, puntaje });
const casos = {
  acuerdo: P.politica(r("JTC000282490061", -0.40), r("JTC000282490061", -0.30), -0.316),
  umbralB: P.politica(r("48751783997", -0.20), r("JTC000282490061", -0.50), -0.316),
  umbralD: P.politica(r("48751783997", -0.50), r("JTC000282490061", -0.25), -0.316),
  sinAcuerdoNiUmbral: P.politica(r("48751783997", -0.45), r("JTC000282490061", -0.50), -0.316),
  desacuerdoAmbosAltos: P.politica(r("48751783997", -0.20), r("JTC000282490061", -0.25), -0.316),
};
console.log(JSON.stringify(casos));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_politica_de_acuerdo_y_umbral():
    resultado = subprocess.run(
        ["node", "-e", NODE_POLITICA], cwd=RAIZ, capture_output=True,
        text=True, timeout=60,
    )
    assert resultado.returncode == 0, resultado.stderr
    casos = json.loads(resultado.stdout)
    assert casos["acuerdo"]["texto"] == "JTC000282490061"
    assert casos["acuerdo"]["acuerdo"] is True
    assert casos["umbralB"]["texto"] == "48751783997"
    assert casos["umbralD"]["texto"] == "JTC000282490061"
    assert casos["sinAcuerdoNiUmbral"] is None
    assert casos["desacuerdoAmbosAltos"]["texto"] == "48751783997"


NODE_INTEGRACION = r"""
global.window = {};
const ACTIVA = process.env.VIE_IA === "1";
const store = new Map([["vie_restauracion_ia", ACTIVA ? "1" : "0"]]);
global.localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
};
function crearContexto() {
  return {
    imageSmoothingEnabled: false,
    imageSmoothingQuality: "",
    drawImage() {},
    getImageData(x, y, w, h) {
      const d = new Uint8ClampedArray(w * h * 4);
      for (let i = 0; i < w * h; i += 1) {
        d[i * 4] = 240; d[i * 4 + 1] = 240; d[i * 4 + 2] = 240; d[i * 4 + 3] = 255;
      }
      return { width: w, height: h, data: d };
    },
  };
}
global.document = { createElement() { return { width: 0, height: 0, getContext() { return crearContexto(); } }; } };
window.RestauracionBarras = {
  restauracionIaActiva: () => ACTIVA,
  normalizarPatron: () => /^[A-Za-z0-9-]{6,40}$/,
  patronGuia: /^[A-Za-z0-9-]{6,40}$/,
  procesarCuadro: () => ({}),
  reducirCuadroGris: () => ({ datos: new Uint8Array(640 * 480).fill(200), ancho: 640, alto: 480 }),
  puntajeFilas: () => [240],
  perfilDeBanda: () => new Float32Array(640).fill(0.5),
};
const llamadas = { cargar: 0, leer: 0, liberar: 0 };
window.LectorCTC = {
  cargar: async () => { llamadas.cargar += 1; return {}; },
  leerPerfilAsync: async () => { llamadas.leer += 1; return { texto: "JTC000282490061", puntaje: -0.1, acuerdo: true }; },
  liberar: () => { llamadas.liberar += 1; },
};
require("./app/static/js/escaneo_barras.js");
const video = { videoWidth: 800, videoHeight: 600, readyState: 4 };
(async () => {
  let reloj = 1000000;
  Date.now = () => reloj;
  const lector = window.EscaneoBarras.crearLector({ video, detector: null });
  const out = [];
  for (let i = 0; i < 4; i += 1) {
    const r = await lector.detectar();
    out.push({ valor: r.valor, motivo: r.motivo });
    reloj += 650;
  }
  lector.liberar();
  console.log(JSON.stringify({ out, llamadas }));
})();
"""


def _correr_integracion(activa):
    import os
    entorno = dict(os.environ)
    entorno["VIE_IA"] = "1" if activa else "0"
    r = subprocess.run(
        ["node", "-e", NODE_INTEGRACION], cwd=RAIZ, capture_output=True,
        text=True, timeout=120, env=entorno,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_escaneo_usa_lector_ctc_solo_con_la_casilla_activa():
    activo = _correr_integracion(True)
    assert activo["llamadas"]["cargar"] == 1
    assert activo["llamadas"]["leer"] >= 1
    assert activo["llamadas"]["liberar"] == 1
    assert activo["out"][0]["valor"] is None
    assert any(paso["valor"] == "JTC000282490061" and paso["motivo"] == "lectura"
               for paso in activo["out"])
    apagado = _correr_integracion(False)
    assert apagado["llamadas"]["cargar"] == 0
    assert apagado["llamadas"]["leer"] == 0
    assert all(paso["valor"] is None for paso in apagado["out"])
