// Worker de restauración de códigos con IA: ejecuta inferencia y
// decodificación fuera del hilo principal para repartir el trabajo entre los
// núcleos del CPU. Los módulos se cargan con URL versionadas que entrega el
// hilo principal; así el worker usa exactamente los mismos archivos que la app.
"use strict";

const RUTA_ESCANEO = "/static/js/escaneo_barras.js";
const RUTA_MODULO = "/static/js/restauracion_barras.js";

let RB = null;
let util = null;
let cargadoEscaneo = false;
let cargadoModulo = false;
const modelos = new Map();

function responderError(id, err) {
  const texto = err && err.message ? err.message : String(err);
  self.postMessage({
    tipo: "error",
    id,
    ok: false,
    error: texto,
    codigo: err && err.codigo ? err.codigo : "",
  });
}

function urlModuloVersionada(valor, rutaEsperada) {
  if (typeof valor !== "string" || !valor) return "";
  try {
    const destino = new URL(valor, self.location.origin);
    if (destino.origin !== self.location.origin) return "";
    if (destino.pathname !== rutaEsperada) return "";
    const version = destino.searchParams.get("v");
    if (version !== null && !/^[0-9a-f]{10}$/.test(version)) return "";
    return rutaEsperada + (version !== null ? "?v=" + version : "");
  } catch (err) {
    return "";
  }
}

function cargarModulos(mensaje) {
  if (RB && util) return;
  // Los dos módulos son scripts clásicos que publican su API en window; en
  // este worker dedicado window es el propio global y no hace falta restaurarlo.
  self.window = self;
  try {
    if (!cargadoEscaneo) {
      const urlEscaneo = urlModuloVersionada(mensaje.urlEscaneo, RUTA_ESCANEO);
      if (!urlEscaneo) throw new Error("URL versionada de escaneo inválida");
      importScripts(urlEscaneo);
      cargadoEscaneo = true;
    }
    if (!cargadoModulo) {
      const urlModulo = urlModuloVersionada(mensaje.urlModulo, RUTA_MODULO);
      if (!urlModulo)
        throw new Error("URL versionada de restauración inválida");
      importScripts(urlModulo);
      cargadoModulo = true;
    }
  } catch (err) {
    const error = new Error(
      "No se pudieron cargar los módulos de restauración: " +
        (err && err.message ? err.message : err),
    );
    error.codigo = "modulo-no-carga";
    throw error;
  }
  RB = self.RestauracionBarras;
  util = self.EscaneoBarras && self.EscaneoBarras.utilidades;
  if (!RB || !util)
    throw new Error("Los módulos de restauración no se cargaron en el worker");
  if (
    typeof RB._privado.restaurarPerfilNormalizado !== "function" ||
    typeof RB.decodificarPerfilCompleto !== "function"
  ) {
    throw new Error("La API del worker de restauración está incompleta");
  }
}

function crearModeloWorker(mensaje) {
  const existente = modelos.get(mensaje.clave);
  if (existente) return existente;
  if (!mensaje.meta || !mensaje.pesos) {
    throw new Error(
      "Faltan los pesos del modelo " + mensaje.clave + " en el worker",
    );
  }
  const red = RB._privado.leerPesos(mensaje.meta, mensaje.pesos);
  const modelo = { meta: mensaje.meta, red };
  // La memoria de modelos vive lo mismo que el pool: liberarAceleracion termina
  // estos workers y el siguiente pool empieza con el mapa vacío.
  modelos.set(mensaje.clave, modelo);
  return modelo;
}

function restaurar(mensaje) {
  const modelo = crearModeloWorker(mensaje);
  const perfil =
    mensaje.perfil instanceof Float32Array
      ? mensaje.perfil
      : Float32Array.from(mensaje.perfil || []);
  const restaurado = RB._privado.restaurarPerfilNormalizado(modelo, perfil);
  return { restaurado, transferir: [restaurado.buffer] };
}

function decodificar(mensaje) {
  const restaurado =
    mensaje.restaurado instanceof Float32Array
      ? mensaje.restaurado
      : Float32Array.from(mensaje.restaurado || []);
  if (mensaje.modo === "legado") {
    return {
      resultado: RB.decodificarPerfilLegado(restaurado, {
        api: util,
        patron: mensaje.patron,
        patronFlags: mensaje.patronFlags,
      }),
    };
  }
  const resultado = RB.decodificarPerfilCompleto(restaurado, {
    umbral: mensaje.umbral,
    patron: mensaje.patron,
    patronFlags: mensaje.patronFlags,
    longitudAutomatica: mensaje.longitudAutomatica !== false,
    api: util,
  });
  return { resultado };
}

self.onmessage = (evento) => {
  const mensaje = evento.data;
  if (!mensaje || typeof mensaje !== "object") return;
  const id = mensaje.id;
  try {
    if (mensaje.tipo === "init") {
      cargarModulos(mensaje);
      self.postMessage({ tipo: "listo", id, ok: true });
      return;
    }
    if (!RB || !util) throw new Error("El worker no recibió la inicialización");
    if (mensaje.tipo === "restaurar") {
      const salida = restaurar(mensaje);
      self.postMessage(
        { tipo: "resultado", id, ok: true, restaurado: salida.restaurado },
        salida.transferir,
      );
      return;
    }
    if (mensaje.tipo === "decodificar") {
      const salida = decodificar(mensaje);
      self.postMessage({
        tipo: "resultado",
        id,
        ok: true,
        resultado: salida.resultado,
      });
      return;
    }
    if (mensaje.tipo === "liberar") {
      modelos.clear();
      self.postMessage({ tipo: "resultado", id, ok: true });
      return;
    }
    throw new Error("Mensaje desconocido para el worker: " + mensaje.tipo);
  } catch (err) {
    responderError(id, err);
  }
};
