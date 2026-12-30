// Decodifica un lote de perfiles restaurados con el decodificador real de la app.
// Uso: bun decode_batch.js entrada.json salida.json
const fs = require("fs");
const path = require("path");

global.window = global.window || {};
require(path.join(__dirname, "../../app/static/js/escaneo_barras.js"));
const RB = require(
  path.join(__dirname, "../../app/static/js/restauracion_barras.js"),
);

function asegurarApi() {
  const api =
    global.window.EscaneoBarras && global.window.EscaneoBarras.utilidades;
  if (!api)
    throw new Error(
      "escaneo_barras.js no publicó window.EscaneoBarras.utilidades",
    );
  if (typeof api.transcribir !== "function") {
    throw new Error("window.EscaneoBarras.utilidades no expone transcribir");
  }
  if (typeof api.patronesCode128 !== "string") {
    throw new Error(
      "window.EscaneoBarras.utilidades no expone patronesCode128",
    );
  }
  if (!RB.patronGuia || typeof RB.patronGuia.test !== "function") {
    throw new Error("restauracion_barras.js no exportó patronGuia");
  }
  if (typeof RB.decodificarPerfilGram !== "function") {
    throw new Error("restauracion_barras.js no exportó decodificarPerfilGram");
  }
  return api;
}

function perfilInvalido(item) {
  if (!item || !Array.isArray(item.perfil) || item.perfil.length < 80) {
    return true;
  }
  return item.perfil.some((v) => typeof v !== "number" || !Number.isFinite(v));
}

function decodificarLote(entrada) {
  const api = asegurarApi();
  const validador = (texto) => RB.patronGuia.test(texto);
  if (!entrada || !Array.isArray(entrada.items)) {
    throw new Error('La entrada debe tener un array "items"');
  }
  const resultados = [];
  entrada.items.forEach((item, indice) => {
    const id = item && item.id !== undefined ? item.id : indice;
    try {
      // estimarGeometrias exige al menos 80 muestras para un perfil válido.
      if (perfilInvalido(item)) {
        resultados.push({
          id,
          texto: null,
          resid: null,
          costo: null,
          error: "perfil inválido",
        });
        return;
      }
      const perfil = Float64Array.from(item.perfil);
      const r = RB.decodificarPerfilGram(perfil, api, validador);
      resultados.push({
        id,
        texto: r ? r.texto : null,
        resid: r && Number.isFinite(r.resid) ? r.resid : null,
        costo: r && Number.isFinite(r.costo) ? r.costo : null,
        error: r ? null : "sin lectura",
      });
    } catch (err) {
      resultados.push({
        id,
        texto: null,
        resid: null,
        costo: null,
        error: err.message,
      });
    }
  });
  return resultados;
}

function main() {
  try {
    if (process.argv.length < 4) {
      console.error("Uso: bun decode_batch.js entrada.json salida.json");
      return 2;
    }
    const entrada = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
    const salida = process.argv[3];
    const t0 = Date.now();
    const results = decodificarLote(entrada);
    const ms = Date.now() - t0;
    fs.writeFileSync(salida, JSON.stringify({ ms, results }));
    console.error("decoded", results.length, "ms", ms);
    return 0;
  } catch (err) {
    console.error("decode_batch:", err.message);
    return 1;
  }
}

if (require.main === module) process.exitCode = main();
module.exports = { decodificarLote, main };
