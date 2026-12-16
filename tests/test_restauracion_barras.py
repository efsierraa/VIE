"""Pruebas del restaurador 1D de códigos borrosos con perfiles reales del video."""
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
const meta = JSON.parse(fs.readFileSync("app/static/modelo_restauracion.json", "utf8"));
const pesos = fs.readFileSync("app/static/modelo_restauracion.bin");
const buffer = pesos.buffer.slice(pesos.byteOffset, pesos.byteOffset + pesos.byteLength);
const modelo = { meta, red: api._privado.leerPesos(meta, buffer) };
const manifest = JSON.parse(fs.readFileSync("tests/fixtures/restauracion/perfiles.json", "utf8"));
const bruto = fs.readFileSync("tests/fixtures/restauracion/perfiles.f32");
const datos = new Float32Array(bruto.buffer.slice(bruto.byteOffset, bruto.byteOffset + bruto.byteLength));
const restaurador = api.crearRestaurador(modelo);
const salidas = [];
manifest.forEach((caso, i) => {
  const perfil = datos.slice(i * 640, (i + 1) * 640);
  const salida = restaurador.cargarPerfil(perfil);
  const leido = salida.candidatos.some((c) => c.texto === caso.texto);
  salidas.push({ texto: caso.texto, leido, candidatos: salida.candidatos.slice(0, 3) });
});
console.log(JSON.stringify(salidas));
if (salidas.some((s) => !s.leido)) process.exit(1);
"""


def test_activos_del_modelo_presentes():
    assert (RAIZ / "app" / "static" / "js" / "restauracion_barras.js").is_file()
    assert (RAIZ / "app" / "static" / "modelo_restauracion.json").is_file()
    assert (RAIZ / "app" / "static" / "modelo_restauracion.bin").stat().st_size > 100_000


def test_paginas_cargan_restaurador_antes_del_lector():
    for nombre in ("guarda.html", "guarda_paquetes.html"):
        html = (RAIZ / "app" / "templates" / nombre).read_text(encoding="utf-8")
        pos_rest = html.find("estatico('/static/js/restauracion_barras.js')")
        pos_lector = html.find("estatico('/static/js/escaneo_barras.js')")
        assert 0 <= pos_rest < pos_lector


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_perfiles_reales_del_video_se_restauran_y_decodifican():
    manifest = json.loads((FIXTURES / "perfiles.json").read_text(encoding="utf-8"))
    assert {caso["texto"] for caso in manifest} == {
        "48751783997",
        "JTC000272949224",
        "JTC000282490061",
    }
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
    assert all(salida["leido"] for salida in salidas)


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
