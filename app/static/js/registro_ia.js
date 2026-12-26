// Registro acotado de eventos del restaurador experimental para el modo
// developer. Vive en memoria del navegador: no guarda cookies, tokens ni PII
// y solo se adjunta a una captura cuando la persona lo autoriza.
(() => {
  "use strict";

  if (typeof window === "undefined" || window.RegistroIA) return;

  const MAX_EVENTOS = 2000;
  let eventos = [];
  let inicio = 0;
  let sessionId = "";
  let activo = false;
  let truncado = false;
  const suscriptores = new Set();

  function sanear(valor, profundidad = 0) {
    if (valor === null || valor === undefined) return null;
    if (typeof valor === "string") return valor.slice(0, 300);
    if (typeof valor === "number") return Number.isFinite(valor) ? valor : null;
    if (typeof valor === "boolean") return valor;
    if (profundidad >= 3) return "[objeto]";
    if (Array.isArray(valor)) {
      return valor.slice(0, 10).map((item) => sanear(item, profundidad + 1));
    }
    if (typeof valor === "object") {
      const salida = {};
      for (const [clave, item] of Object.entries(valor).slice(0, 12)) {
        if (!/^[A-Za-z0-9_-]{1,40}$/.test(clave)) continue;
        salida[clave] = sanear(item, profundidad + 1);
      }
      return salida;
    }
    return null;
  }

  function nuevoSessionId() {
    try {
      if (window.crypto && typeof window.crypto.randomUUID === "function") {
        return window.crypto.randomUUID();
      }
    } catch (err) { /* sin crypto se usa marca de tiempo */ }
    return "sesion-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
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
        if (!/^[A-Za-z0-9_-]{1,40}$/.test(clave)) continue;
        evento[clave] = sanear(valor);
      }
    }
    if (eventos.length >= MAX_EVENTOS) {
      eventos.shift();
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
    notificar({ tipo: "sesion_limpiada", t: inicio ? Date.now() - inicio : 0 });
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
