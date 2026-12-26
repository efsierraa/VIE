// Decodifica un lote de perfiles restaurados con el decodificador real de la app.
// Uso: node decode_batch.js entrada.json salida.json [gram|full]
const fs = require('fs');
const path = require('path');

global.window = global.window || {};
require(path.join(__dirname, '../../app/static/js/escaneo_barras.js'));
const RB = require(path.join(__dirname, '../../app/static/js/restauracion_barras.js'));
const api = global.window.EscaneoBarras && global.window.EscaneoBarras.utilidades;
if (!api) throw new Error('escaneo_barras.js no publicó window.EscaneoBarras.utilidades');
const patron = RB.patronGuia || /^[A-Za-z0-9-]{6,40}$/;
const validador = (texto) => patron.test(texto);

function decodificarLote(entrada, modo = 'gram') {
  if (!entrada || !Array.isArray(entrada.items)) {
    throw new Error('La entrada debe tener un array "items"');
  }
  if (modo !== 'gram' && modo !== 'full') {
    throw new Error(`modo no soportado: ${modo}`);
  }
  const resultados = [];
  for (const item of entrada.items) {
    if (!item || !Array.isArray(item.perfil)) {
      resultados.push({ id: item && item.id, texto: null, resid: null, costo: null, error: 'perfil inválido' });
      continue;
    }
    const perfil = Float64Array.from(item.perfil);
    // "full" requeriría un modelo cargado; el lote de perfiles ya viene restaurado.
    const r = RB.decodificarPerfilGram(perfil, api, validador);
    resultados.push({
      id: item.id,
      texto: r ? r.texto : null,
      resid: r && Number.isFinite(r.resid) ? r.resid : null,
      costo: r && Number.isFinite(r.costo) ? r.costo : null,
    });
  }
  return resultados;
}

function main() {
  if (process.argv.length < 4) {
    console.error('Uso: node decode_batch.js entrada.json salida.json [gram|full]');
    process.exit(1);
  }
  const entrada = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const salida = process.argv[3];
  const modo = process.argv[4] || 'gram';
  const t0 = Date.now();
  const results = decodificarLote(entrada, modo);
  const ms = Date.now() - t0;
  fs.writeFileSync(salida, JSON.stringify({ ms, results }));
  console.log('decoded', results.length, 'ms', ms);
}

if (require.main === module) main();
module.exports = { decodificarLote, main };
