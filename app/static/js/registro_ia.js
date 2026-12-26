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
    "origen", "fila", "ampliar", "enfoque",
  ]);
  let eventos = [];
  let inicio = 0;
  let sessionId = "";
  let activo = false;
  let truncado = false;
  const suscriptores = new Set();

  function sanear(valor, profundidad = 0, clave = "") {
    if (valor === null || valor === undefined) return null;
    if (typeof valor === "string") {
      if (clave === "texto") {
        return /^len:\d+$/.test(valor) ? valor.slice(0, 40) : "len:" + valor.length;
      }
      return valor.slice(0, clave === "error" ? 120 : 300);
    }
    if (typeof valor === "number") return Number.isFinite(valor) ? valor : null;
    if (typeof valor === "boolean") return valor;
    if (profundidad >= 3) return "[objeto]";
    if (Array.isArray(valor)) {
      return valor.slice(0, 10).map((item) => sanear(item, profundidad + 1, clave));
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
    secuenciaSesion += 1;
    const azar = Math.random().toString(36).slice(2, 10);
    return "sesion-" + Date.now().toString(36) + "-" + secuenciaSesion.toString(36) + "-" + azar;
  }

  function notificar(evento) {
    for (const fn of suscriptores) {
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
    truncado = false;
    activo = true;
    notificar({ tipo: "sesion_iniciada", t: 0, session_id: sessionId });
    return sessionId;
  }

  function detener() {
    activo = false;
  }

  function registrar(tipo, datos = {}) {
    if (!activo) return;
    const evento = {
      t: Math.max(0, Date.now() - inicio),
      tipo: String(tipo || "evento").slice(0, 60),
    };
    if (datos && typeof datos === "object") {
      for (const [clave, valor] of Object.entries(datos)) {
        if (!CLAVES_PERMITIDAS.has(clave)) continue;
        evento[clave] = sanear(valor, 0, clave);
      }
    }
    if (eventos.length >= MAX_EVENTOS) {
      eventos.shift();
      truncado = true;
    }
    eventos.push(evento);
    notificar(evento);
  }

  function exportar(desde = 0) {
    const inicioLista = Math.max(0, Number(desde) || 0);
    return {
      schema_version: "1.0",
      session_id: sessionId,
      started_at: inicio ? new Date(inicio).toISOString() : null,
      ended_at: new Date().toISOString(),
      truncado,
      total: eventos.length,
      eventos: eventos.slice(inicioLista),
    };
  }

  function limpiar() {
    eventos = [];
    truncado = false;
    inicio = Date.now();
    notificar({ tipo: "sesion_limpiada", t: 0, session_id: sessionId });
  }

  window.RegistroIA = Object.freeze({
    iniciar,
    detener,
    activo: () => activo,
    registrar,
    exportar,
    limpiar,
    cantidad: () => eventos.length,
    suscribir(fn) {
      if (typeof fn !== "function") return () => {};
      suscriptores.add(fn);
      return () => suscriptores.delete(fn);
    },
  });
})();
