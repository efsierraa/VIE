// Registro acotado de eventos del restaurador experimental para el modo
// developer. Vive en memoria del navegador: no guarda cookies, tokens ni PII
// y solo se adjunta a una captura cuando la persona lo autoriza.
(() => {
  "use strict";

  if (typeof window === "undefined" || window.RegistroIA) return;

  const MAX_EVENTOS = 2000;
  const CLAVES_PERMITIDAS = new Set([
    "t", "tipo", "session_id", "backend", "gpu", "workers", "umbrales", "modelos",
    "arch", "c", "total", "ms", "perfiles", "candidatos", "sueltos",
    "texto", "calidad", "error", "ok", "veces", "resid",
    "origen", "fila", "ampliar", "enfoque", "abortado",
  ]);
  const TIPOS_PERMITIDOS = new Set([
    "lectura", "restauracion", "modelos_cargados", "modelo_error",
  ]);
  let eventos = [];
  let inicioBuffer = 0;
  let totalEmitidos = 0;
  let inicio = 0;
  let sessionId = "";
  let activo = false;
  let truncado = false;
  const suscriptores = new Map();

  // Allowlist estricta: cualquier clave no listada o valor no soportado se
  // descarta (null) a propósito para no persistir PII ni campos desconocidos.
  function sanear(valor, profundidad = 0, clave = "") {
    if (valor === null || valor === undefined) return null;
    if (clave === "texto") {
      const textoSeguro = typeof valor === "string" ? valor : String(valor);
      return "len:" + textoSeguro.length;
    }
    if (typeof valor === "string") {
      const maximo = clave === "error" ? 120 : 300;
      return valor.length > maximo ? valor.slice(0, maximo - 1) + "…" : valor;
    }
    if (typeof valor === "number") return Number.isFinite(valor) ? valor : null;
    if (typeof valor === "boolean") return valor;
    if (profundidad >= 3) return "[objeto]";
    if (Array.isArray(valor)) {
      return valor.slice(0, 10).map((item) => sanear(item, profundidad + 1, ""));
    }
    if (typeof valor === "object") {
      const salida = {};
      for (const [subclave, item] of Object.entries(valor).slice(0, 12)) {
        if (!CLAVES_PERMITIDAS.has(subclave)) continue;
        salida[subclave] = sanear(item, profundidad + 1, subclave);
      }
      return salida;
    }
    return null;
  }

  let secuenciaSesion = 0;

  function nuevoSessionId() {
    try {
      if (window.crypto && typeof window.crypto.randomUUID === "function") {
        return window.crypto.randomUUID();
      }
      if (window.crypto && typeof window.crypto.getRandomValues === "function") {
        const bytes = new Uint8Array(8);
        window.crypto.getRandomValues(bytes);
        return "sesion-" + Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
      }
    } catch (err) { /* sin crypto se usa marca de tiempo */ }
    // Respaldo sin Web Crypto: entropía no criptográfica, solo para
    // correlación local; no se usa como identificador de auditoría.
    secuenciaSesion += 1;
    const azar = Math.random().toString(36).slice(2, 10);
    return "sesion-" + Date.now().toString(36) + "-" + secuenciaSesion.toString(36) + "-" + azar;
  }

  function notificar(evento) {
    for (const fn of suscriptores.keys()) {
      try {
        fn(evento);
      } catch (err) {
        console.error("registro IA:", err);
      }
    }
  }

  function iniciar() {
    sessionId = nuevoSessionId();
    inicio = Date.now();
    eventos = [];
    inicioBuffer = 0;
    totalEmitidos = 0;
    truncado = false;
    activo = true;
    notificar({ tipo: "sesion_iniciada", t: 0, session_id: sessionId });
    return sessionId;
  }

  function detener() {
    activo = false;
    notificar({
      tipo: "sesion_detenida",
      t: Math.max(0, Date.now() - inicio),
      session_id: sessionId,
    });
  }

  function eventosEnOrden() {
    if (eventos.length < MAX_EVENTOS) return eventos;
    return eventos.slice(inicioBuffer).concat(eventos.slice(0, inicioBuffer));
  }

  function registrar(tipo, datos = {}) {
    if (!activo) return;
    const tipoTexto = String(tipo || "");
    const evento = {
      t: Math.max(0, Date.now() - inicio),
      tipo: TIPOS_PERMITIDOS.has(tipoTexto) ? tipoTexto : "evento",
    };
    if (datos && typeof datos === "object") {
      for (const [clave, valor] of Object.entries(datos)) {
        if (!CLAVES_PERMITIDAS.has(clave)) continue;
        evento[clave] = sanear(valor, 0, clave);
      }
    }
    totalEmitidos += 1;
    if (eventos.length < MAX_EVENTOS) {
      eventos.push(evento);
    } else {
      eventos[inicioBuffer] = evento;
      inicioBuffer = (inicioBuffer + 1) % MAX_EVENTOS;
      truncado = true;
    }
    notificar(evento);
  }

  function exportar(desde = 0) {
    const lista = eventosEnOrden();
    // totalEmitidos se reinicia con el buffer (iniciar/limpiar); tras desbordar,
    // el evento más antiguo retenido tiene índice totalEmitidos - MAX_EVENTOS.
    const primerIndice = Math.max(0, totalEmitidos - lista.length);
    const desdeSolicitado = Number.isFinite(Number(desde)) ? Math.max(0, Number(desde)) : 0;
    const offset = Math.max(0, desdeSolicitado - primerIndice);
    return {
      schema_version: "1.0",
      session_id: sessionId,
      started_at: inicio ? new Date(inicio).toISOString() : null,
      ended_at: new Date().toISOString(),
      truncado,
      total: lista.length,
      eventos: lista.slice(offset),
    };
  }

  function limpiar() {
    eventos = [];
    inicioBuffer = 0;
    totalEmitidos = 0;
    truncado = false;
    inicio = Date.now();
    sessionId = nuevoSessionId();
    notificar({ tipo: "sesion_limpiada", t: 0, session_id: sessionId });
  }

  window.RegistroIA = Object.freeze({
    iniciar,
    detener,
    activo: () => activo,
    registrar,
    exportar,
    limpiar,
    cantidad: () => totalEmitidos,
    suscribir(fn) {
      if (typeof fn !== "function") return () => {};
      suscriptores.set(fn, (suscriptores.get(fn) || 0) + 1);
      let desuscrito = false;
      return () => {
        if (desuscrito) return;
        desuscrito = true;
        const cuenta = suscriptores.get(fn) || 0;
        if (cuenta <= 1) suscriptores.delete(fn);
        else suscriptores.set(fn, cuenta - 1);
      };
    },
  });
})();
