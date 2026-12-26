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
      const maximo = clave === "error" ? 120 : 300;
      return valor.length > maximo ? valor.slice(0, maximo) + "…" : valor;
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
    // Respaldo sin Web Crypto: entropía no criptográfica, solo para
    // correlación local; no se usa como identificador de auditoría.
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
    inicioBuffer = 0;
    truncado = false;
    activo = true;
    notificar({ tipo: "sesion_iniciada", t: 0, session_id: sessionId });
    return sessionId;
  }

  function detener() {
    activo = false;
  }

  function eventosEnOrden() {
    if (eventos.length < MAX_EVENTOS || inicioBuffer === 0) return eventos;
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
    const inicioLista = Math.max(0, Math.min(lista.length, Number(desde) || 0));
    return {
      schema_version: "1.0",
      session_id: sessionId,
      started_at: inicio ? new Date(inicio).toISOString() : null,
      ended_at: new Date().toISOString(),
      truncado,
      total: lista.length,
      eventos: lista.slice(inicioLista),
    };
  }

  function limpiar() {
    eventos = [];
    inicioBuffer = 0;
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
