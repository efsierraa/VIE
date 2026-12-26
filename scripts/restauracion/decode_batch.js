// Decodifica un lote de perfiles restaurados con el decodificador real de la app.
// Uso: node decode_batch.js entrada.json salida.json [modo=gram]
const fs = require('fs');
const path = require('path');

global.window = global.window || {};
require(path.join(__dirname, '../../app/static/js/escaneo_barras.js'));
const RB = require(path.join(__dirname, '../../app/static/js/restauracion_barras.js'));

function asegurarApi() {
  const api = global.window.EscaneoBarras && global.window.EscaneoBarras.utilidades;
  if (!api) throw new Error('escaneo_barras.js no publicó window.EscaneoBarras.utilidades');
  if (!RB.patronGuia) throw new Error('restauracion_barras.js no exportó patronGuia');
  if (typeof RB.decodificarPerfilGram !== 'function') {
    throw new Error('restauracion_barras.js no exportó decodificarPerfilGram');
  }
  return api;
}

const validador = (texto) => RB.patronGuia.test(texto);

function decodificarLote(entrada, modo = 'gram') {
  const api = asegurarApi();
  if (!entrada || !Array.isArray(entrada.items)) {
    throw new Error('La entrada debe tener un array "items"');
  }
  if (modo !== 'gram') {
    throw new Error(`modo no soportado: ${modo} (solo se admite "gram")`);
  }
  const resultados = [];
  for (const item of entrada.items) {
    try {
      // estimarGeometrias exige al menos 80 muestras para un perfil válido.
      const invalido = !item || !Array.isArray(item.perfil) || item.perfil.length < 80
        || item.perfil.some((v) => typeof v !== 'number' || !Number.isFinite(v));
      if (invalido) {
        resultados.push({ id: item && item.id, texto: null, resid: null, costo: null, error: 'perfil inválido' });
        continue;
      }
      const perfil = Float64Array.from(item.perfil);
      // El lote de perfiles ya viene restaurado; se usa el decodificador blando.
      const r = RB.decodificarPerfilGram(perfil, api, validador);
      resultados.push({
        id: item.id,
        texto: r ? r.texto : null,
        resid: r && Number.isFinite(r.resid) ? r.resid : null,
        costo: r && Number.isFinite(r.costo) ? r.costo : null,
        error: r ? undefined : 'sin lectura',
      });
    } catch (err) {
      resultados.push({ id: item && item.id, texto: null, resid: null, costo: null, error: err.message });
    }
  }
  return resultados;
}

function main() {
  try {
    if (process.argv.length < 4) {
      console.error('Uso: node decode_batch.js entrada.json salida.json [modo=gram]');
      return 1;
    }
    const entrada = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
    const salida = process.argv[3];
    const modo = process.argv[4] || 'gram';
    const t0 = Date.now();
    const results = decodificarLote(entrada, modo);
    const ms = Date.now() - t0;
    fs.writeFileSync(salida, JSON.stringify({ ms, results }));
    console.log('decoded', results.length, 'ms', ms);
    return 0;
  } catch (err) {
    console.error('decode_batch:', err.message);
    return 1;
  }
}

if (require.main === module) process.exitCode = main();
module.exports = { decodificarLote, main };
