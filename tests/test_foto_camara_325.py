"""El módulo compartido conserva el gesto móvil y la ruta nativa del input."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
MODULO = RAIZ / "app" / "static" / "js" / "foto_camara.js"

SCRIPT = r"""
const fs = require('fs');
const vm = require('vm');
const codigo = fs.readFileSync(process.argv[1], 'utf8');

function ejecutar(conMatchMedia) {
  const orden = [];
  const window = {
    tSeguro: (clave) => clave,
    addEventListener() {},
  };
  if (conMatchMedia) {
    window.matchMedia = (consulta) => ({matches: consulta === '(pointer: coarse)'});
  }
  const contexto = vm.createContext({window, console});
  vm.runInContext(codigo, contexto);
  const boton = {listeners: {}, addEventListener(tipo, fn) { this.listeners[tipo] = fn; }};
  const inputCamara = {click() { orden.push('input'); }, addEventListener() {}};
  window.FotoCamara.activar({
    boton,
    inputCamara,
    detenerEscaner() { orden.push('detener'); },
  });
  boton.listeners.click();
  return {orden, nativa: window.FotoCamara.usarCamaraNativa()};
}

const coarse = ejecutar(true);
const sinMatchMedia = ejecutar(false);
console.log(JSON.stringify({coarse, sinMatchMedia}));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_movil_dispara_input_antes_de_detener_y_sin_matchmedia_va_a_nativa():
    r = subprocess.run(
        ["node", "-e", SCRIPT, str(MODULO)],
        capture_output=True,
        text=True,
        check=True,
    )
    datos = json.loads(r.stdout)
    assert datos["coarse"] == {"orden": ["input", "detener"], "nativa": True}
    assert datos["sinMatchMedia"] == {"orden": ["input", "detener"], "nativa": True}
