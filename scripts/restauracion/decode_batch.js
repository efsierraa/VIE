// Decodifica un lote de perfiles restaurados con el decodificador real de la app.
// Uso: node decode_batch.js entrada.json salida.json [modo]
// modo: "gram" (decodificador blando DP, por defecto) o "full" (ruta completa).
const fs = require('fs');
const path = require('path');
global.window = {};
require(path.join(__dirname, '../../app/static/js/escaneo_barras.js'));
const api = window.EscaneoBarras.utilidades;
const RB = require(path.join(__dirname, '../../app/static/js/restauracion_barras.js'));
const entrada = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const salida = process.argv[3];
const modo = process.argv[4] || 'gram';
const patron = /^[A-Za-z0-9-]{6,40}$/;
const validador = (t) => patron.test(t);
const t0 = Date.now();
const res = [];
for (const item of entrada.items) {
  const perfil = Float64Array.from(item.perfil);
  let r = null;
  if (modo === 'full') {
    const restaurador = RB.crearRestaurador({ red: null });
    // crearRestaurador necesita un modelo; usamos decodificarPerfilRestaurado indirectamente
    // no disponible sin red. En su lugar usamos la ruta soft + hard.
    r = RB.decodificarPerfilGram(perfil, api, validador);
  } else {
    r = RB.decodificarPerfilGram(perfil, api, validador);
  }
  res.push({
    id: item.id,
    texto: r ? r.texto : null,
    resid: r && Number.isFinite(r.resid) ? r.resid : null,
    costo: r && Number.isFinite(r.costo) ? r.costo : null,
  });
}
fs.writeFileSync(salida, JSON.stringify({ ms: Date.now() - t0, results: res }));
console.log('decoded', res.length, 'ms', Date.now() - t0);
