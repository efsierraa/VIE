"""Pruebas del restaurador 1D de códigos borrosos con perfiles reales."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
FIXTURES = RAIZ / "tests" / "fixtures" / "restauracion"

SCRIPT_NODE = r"""
const fs = require("fs");
global.window = {};
global.document = {};
require("./app/static/js/escaneo_barras.js");
const api = require("./app/static/js/restauracion_barras.js");
function cargar(nombre) {
  const meta = JSON.parse(fs.readFileSync("app/static/" + nombre + ".json", "utf8"));
  const pesos = fs.readFileSync("app/static/" + nombre + ".bin");
  const buffer = pesos.buffer.slice(pesos.byteOffset, pesos.byteOffset + pesos.byteLength);
  return { meta, red: api._privado.leerPesos(meta, buffer) };
}
const modelos = [cargar("modelo_restauracion_v22"), cargar("modelo_restauracion_v21"), cargar("modelo_restauracion"), cargar("modelo_restauracion_v11"), cargar("modelo_restauracion_v9")];
const restaurador = api.crearRestauradorMultiple(modelos);
const manifest = JSON.parse(fs.readFileSync("tests/fixtures/restauracion/perfiles.json", "utf8"));
const bruto = fs.readFileSync("tests/fixtures/restauracion/perfiles.f32");
const datos = new Float32Array(bruto.buffer.slice(bruto.byteOffset, bruto.byteOffset + bruto.byteLength));
const salidas = [];
manifest.forEach((caso, i) => {
  const perfil = datos.slice(i * 640, (i + 1) * 640);
  const salida = restaurador.cargarPerfil(perfil);
  salidas.push({ texto: caso.texto, leido: salida.candidatos.some((c) => c.texto === caso.texto) });
});
const nuevo = JSON.parse(fs.readFileSync("tests/fixtures/restauracion/perfil_v3.json", "utf8"));
const brutoV3 = fs.readFileSync("tests/fixtures/restauracion/perfil_v3.f32");
const perfilV3 = new Float32Array(brutoV3.buffer.slice(brutoV3.byteOffset, brutoV3.byteOffset + brutoV3.byteLength));
const salidaV3 = restaurador.cargarPerfil(perfilV3);
salidas.push({ texto: nuevo.texto, leido: salidaV3.candidatos.some((c) => c.texto === nuevo.texto) });
const principal = JSON.parse(fs.readFileSync("tests/fixtures/restauracion/perfiles_principal.json", "utf8"));
const brutoPrincipal = fs.readFileSync("tests/fixtures/restauracion/perfiles_principal.f32");
const datosPrincipal = new Float32Array(brutoPrincipal.buffer.slice(brutoPrincipal.byteOffset, brutoPrincipal.byteOffset + brutoPrincipal.byteLength));
principal.forEach((caso, i) => {
  const perfil = datosPrincipal.slice(i * 640, (i + 1) * 640);
  const salida = restaurador.cargarPerfil(perfil);
  salidas.push({ texto: caso.texto, leido: salida.candidatos.some((c) => c.texto === caso.texto) });
});
const v5 = JSON.parse(fs.readFileSync("tests/fixtures/restauracion/perfiles_v5.json", "utf8"));
const brutoV5 = fs.readFileSync("tests/fixtures/restauracion/perfiles_v5.f32");
const datosV5 = new Float32Array(brutoV5.buffer.slice(brutoV5.byteOffset, brutoV5.byteOffset + brutoV5.byteLength));
v5.forEach((caso, i) => {
  const perfil = datosV5.slice(i * 640, (i + 1) * 640);
  const salida = restaurador.cargarPerfil(perfil);
  salidas.push({ texto: caso.texto, leido: salida.candidatos.some((c) => c.texto === caso.texto) });
});
const v7 = JSON.parse(fs.readFileSync("tests/fixtures/restauracion/perfiles_v7.json", "utf8"));
const brutoV7 = fs.readFileSync("tests/fixtures/restauracion/perfiles_v7.f32");
const datosV7 = new Float32Array(brutoV7.buffer.slice(brutoV7.byteOffset, brutoV7.byteOffset + brutoV7.byteLength));
v7.forEach((caso, i) => {
  const perfil = datosV7.slice(i * 640, (i + 1) * 640);
  const salida = restaurador.cargarPerfil(perfil);
  salidas.push({ texto: caso.texto, leido: salida.candidatos.some((c) => c.texto === caso.texto) });
});
console.log(JSON.stringify(salidas));
if (salidas.some((s) => !s.leido)) process.exit(1);
"""


def test_activos_del_modelo_presentes():
    assert (RAIZ / "app" / "static" / "js" / "restauracion_barras.js").is_file()
    assert (RAIZ / "app" / "static" / "js" / "restauracion_worker.js").is_file()
    for nombre in ("modelo_restauracion", "modelo_restauracion_v11", "modelo_restauracion_v12", "modelo_restauracion_v17", "modelo_restauracion_v19", "modelo_restauracion_v21", "modelo_restauracion_v22"):
        assert (RAIZ / "app" / "static" / f"{nombre}.json").is_file()
        assert (RAIZ / "app" / "static" / f"{nombre}.bin").stat().st_size > 100_000


def test_modelo_v21_exporta_32_canales():
    for nombre in ("modelo_restauracion_v21", "modelo_restauracion_v22"):
        meta = json.loads((RAIZ / "app" / "static" / f"{nombre}.json").read_text(encoding="utf-8"))
        assert meta["arch"] == "Restaurador1D"
        assert meta["c"] == 32
        assert meta["in_ch"] == 1
        assert meta["dil_bot"] == 2
        assert meta["total"] == 918_465


def test_paginas_declaran_restaurador_diferido_antes_del_lector():
    for nombre in ("guarda.html", "guarda_paquetes.html"):
        html = (RAIZ / "app" / "templates" / nombre).read_text(encoding="utf-8")
        assert 'data-modulo-restauracion="{{ estatico(\'/static/js/restauracion_barras.js\') }}"' in html
        assert 'data-worker-restauracion="{{ estatico(\'/static/js/restauracion_worker.js\') }}"' in html
        assert '<script src="{{ estatico(\'/static/js/restauracion_barras.js\') }}"' not in html
        pos_rest = html.find("estatico('/static/js/restauracion_barras.js')")
        pos_lector = html.find("estatico('/static/js/escaneo_barras.js')")
        assert 0 <= pos_rest < pos_lector


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_perfiles_reales_de_los_dos_videos_se_restauran_y_decodifican():
    manifest = json.loads((FIXTURES / "perfiles.json").read_text(encoding="utf-8"))
    nuevo = json.loads((FIXTURES / "perfil_v3.json").read_text(encoding="utf-8"))
    principal = json.loads((FIXTURES / "perfiles_principal.json").read_text(encoding="utf-8"))
    v5 = json.loads((FIXTURES / "perfiles_v5.json").read_text(encoding="utf-8"))
    v7 = json.loads((FIXTURES / "perfiles_v7.json").read_text(encoding="utf-8"))
    esperados = ({caso["texto"] for caso in manifest} | {nuevo["texto"]}
                  | {caso["texto"] for caso in principal} | {caso["texto"] for caso in v5}
                  | {caso["texto"] for caso in v7})
    assert esperados == {"48751783997", "JTC000272949224", "JTC000282490061"}
    resultado = subprocess.run(
        ["node", "-e", SCRIPT_NODE],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert resultado.returncode == 0, resultado.stderr + resultado.stdout
    salidas = json.loads(resultado.stdout.strip().splitlines()[-1])
    assert len(salidas) == 13 and all(salida["leido"] for salida in salidas)




@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_perfiles_nuevos_v9_con_longitud_automatica():
    resultado = subprocess.run(
        ["node", "-e", r"""
const fs = require("fs");
global.window = {}; global.document = {};
require("./app/static/js/escaneo_barras.js");
const api = require("./app/static/js/restauracion_barras.js");
const meta = JSON.parse(fs.readFileSync("app/static/modelo_restauracion_v17.json", "utf8"));
const pesos = fs.readFileSync("app/static/modelo_restauracion_v17.bin");
const buffer = pesos.buffer.slice(pesos.byteOffset, pesos.byteOffset + pesos.byteLength);
const modelo = { meta, red: api._privado.leerPesos(meta, buffer) };
const manifest = JSON.parse(fs.readFileSync("tests/fixtures/restauracion/perfiles_v9.json", "utf8"));
const bruto = fs.readFileSync("tests/fixtures/restauracion/perfiles_v9.f32");
const datos = new Float32Array(bruto.buffer.slice(bruto.byteOffset, bruto.byteOffset + bruto.byteLength));
const util = window.EscaneoBarras.utilidades;
const validador = (t) => /^[A-Za-z0-9-]{6,40}$/.test(t);
const salidas = manifest.map((caso, i) => {
  const perfil = datos.slice(i * 640, (i + 1) * 640);
  const restaurado = api.restaurarPerfil(modelo, perfil);
  const d = api.decodificarLongitudAutomatica(restaurado, util, validador, { umbral: 0.075 });
  return { esperado: caso.texto, leido: d ? d.texto : null, ok: Boolean(d && d.texto === caso.texto) };
});
console.log(JSON.stringify(salidas));
if (salidas.some((s) => !s.ok)) process.exit(1);
"""],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert resultado.returncode == 0, resultado.stderr + resultado.stdout
    salidas = json.loads(resultado.stdout.strip().splitlines()[-1])
    assert len(salidas) == 3 and all(salida["ok"] for salida in salidas)


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_preferencia_restauracion_ia_desactivada_por_defecto_y_bloqueo_de_modelos():
    script = r"""
global.window = {}; global.document = {};
const store = new Map();
global.localStorage = {
  getItem(clave) { return store.has(clave) ? store.get(clave) : null; },
  setItem(clave, valor) { store.set(clave, String(valor)); },
};
let fetchCount = 0;
global.fetch = async () => { fetchCount += 1; throw new Error("no debe descargar modelos"); };
const api = require("./app/static/js/restauracion_barras.js");
(async () => {
  const inicial = api.restauracionIaActiva();
  const guardadoOff = api.guardarRestauracionIa(false);
  const valorOff = store.get(api.CLAVE_RESTAURACION_IA);
  const apagada = api.restauracionIaActiva();
  const modeloApagado = await api.cargarModelo();
  const modelosApagados = await api.cargarModelos();
  const fetchApagada = fetchCount;
  const guardadoOn = api.guardarRestauracionIa(true);
  const valorOn = store.get(api.CLAVE_RESTAURACION_IA);
  const gris = new Uint8Array(64 * 64);
  for (let i = 0; i < gris.length; i += 1) gris[i] = i % 256;
  const mejorado = api.mejorarCuadroGris(gris, 64, 64);
  const mejorarOk = mejorado.length === gris.length && mejorado !== gris;
  process.stdout.write(JSON.stringify({
    inicial, guardadoOff, valorOff, apagada, modeloApagado, modelosApagados,
    fetchApagada, guardadoOn, valorOn, activa: api.restauracionIaActiva(), mejorarOk,
  }));
})();
"""
    resultado = subprocess.run(
        ["node", "-e", script], cwd=RAIZ, capture_output=True, text=True, timeout=60
    )
    assert resultado.returncode == 0, resultado.stderr
    datos = json.loads(resultado.stdout.strip().splitlines()[-1])
    assert datos["inicial"] is False
    assert datos["guardadoOff"] is True
    assert datos["valorOff"] == "0"
    assert datos["apagada"] is False
    assert datos["modeloApagado"] is None
    assert datos["modelosApagados"] is None
    assert datos["fetchApagada"] == 0
    assert datos["guardadoOn"] is True
    assert datos["valorOn"] == "1"
    assert datos["activa"] is True
    assert datos["mejorarOk"] is True


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_aceleracion_sin_gpu_ni_workers_conserva_el_resultado_sincrono():
    script = r"""
const fs = require("fs");
global.window = {}; global.document = {};
require("./app/static/js/escaneo_barras.js");
const api = require("./app/static/js/restauracion_barras.js");
const meta = JSON.parse(fs.readFileSync("app/static/modelo_restauracion_v22.json", "utf8"));
const pesos = fs.readFileSync("app/static/modelo_restauracion_v22.bin");
const buffer = pesos.buffer.slice(pesos.byteOffset, pesos.byteOffset + pesos.byteLength);
const modelo = { meta, red: api._privado.leerPesos(meta, buffer) };
const bruto = fs.readFileSync("tests/fixtures/restauracion/perfiles_principal.f32");
const datos = new Float32Array(bruto.buffer.slice(bruto.byteOffset, bruto.byteOffset + bruto.byteLength));
const perfil = datos.slice(0, 640);
(async () => {
  const info = await api.prepararAceleracion();
  const [acelerado] = await api.restaurarPerfilesAsync(modelo, [perfil]);
  const sincrono = api.restaurarPerfil(modelo, perfil);
  let maxDiff = 0;
  for (let i = 0; i < sincrono.length; i += 1) {
    maxDiff = Math.max(maxDiff, Math.abs(sincrono[i] - acelerado[i]));
  }
  const blando = await api.decodificarBlandoAsync(acelerado, { umbral: 0.075 });
  const blandoDirecto = api.decodificarPerfilCompleto(sincrono, { umbral: 0.075 });
  const cadena = await api.restaurarCadenaAsync([modelo], perfil);
  const caracter = api.crearRestaurador(modelo).cargarPerfil(perfil);
  process.stdout.write(JSON.stringify({
    info,
    maxDiff,
    texto: blando ? blando.texto : null,
    mismoTexto: Boolean(blando && blandoDirecto && blando.texto === blandoDirecto.texto),
    residIgual: Boolean(blando && blandoDirecto
      && Math.abs(blando.resid - blandoDirecto.resid) < 1e-9),
    cadenaTexto: cadena.candidatos.some((c) => c.texto === "48751783997"),
    sincronoTexto: caracter.candidatos.some((c) => c.texto === "48751783997"),
  }));
})();
"""
    resultado = subprocess.run(
        ["node", "-e", script],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert resultado.returncode == 0, resultado.stderr + resultado.stdout
    datos = json.loads(resultado.stdout.strip().splitlines()[-1])
    assert datos["info"]["backend"] == "js"
    assert datos["info"]["gpu"] is False
    assert datos["info"]["workers"] == 0
    assert datos["maxDiff"] == 0
    assert datos["texto"] == "48751783997"
    assert datos["mismoTexto"] is True
    assert datos["residIgual"] is True
    assert datos["cadenaTexto"] is True
    assert datos["sincronoTexto"] is True


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_reducir_cuadro_gris_conserva_dimensiones_proporcionales():
    script = r"""
const fs = require("fs");
global.window = {}; global.document = {};
const api = require("./app/static/js/restauracion_barras.js");
const gris = new Uint8Array(1920 * 1080);
for (let i = 0; i < gris.length; i += 1) gris[i] = i % 256;
const r = api.reducirCuadroGris(gris, 1920, 1080, 640);
console.log(JSON.stringify({ ancho: r.ancho, alto: r.alto, largo: r.datos.length }));
"""
    resultado = subprocess.run(
        ["node", "-e", script], cwd=RAIZ, capture_output=True, text=True, timeout=60
    )
    assert resultado.returncode == 0, resultado.stderr
    datos = json.loads(resultado.stdout.strip().splitlines()[-1])
    assert datos == {"ancho": 640, "alto": 360, "largo": 640 * 360}
