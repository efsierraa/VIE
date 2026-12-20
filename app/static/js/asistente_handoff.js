// Handoff del asistente a /soporte: payload y borrador en sessionStorage.
// Los datos solo se pre-carga en el formulario; el envío requiere el
// consentimiento explícito de la persona en /soporte.
(function (root) {
  "use strict";

  const CLAVE_SOPORTE = "vie_asistente_handoff";
  const MAX_REFERENCIAS = 8;
  const MAX_FOTOS = 3;
  const EXPIRA_MS = 30 * 60 * 1000;

  function recortar(valor, maximo) {
    return typeof valor === "string" ? valor.trim().slice(0, maximo) : "";
  }

  function storage() {
    try {
      return root.sessionStorage || null;
    } catch {
      return null;
    }
  }

  function construirPayload(entrada) {
    const datos = entrada && typeof entrada === "object" ? entrada : {};
    const idioma = String(datos.idioma || "es").toLowerCase().startsWith("en") ? "en" : "es";
    const pregunta = recortar(datos.pregunta, 500);
    const respuesta = recortar(datos.respuesta, 4000);
    const referencias = (Array.isArray(datos.referencias) ? datos.referencias : [])
      .map((item) => {
        if (!item || typeof item !== "object") return null;
        const titulo = recortar(item.titulo, 160);
        const url = recortar(item.url, 500);
        if (!titulo && !url) return null;
        return {titulo, url};
      })
      .filter(Boolean)
      .slice(0, MAX_REFERENCIAS);
    const fotos = (Array.isArray(datos.fotos) ? datos.fotos : [])
      .map((item) => {
        if (!item || typeof item !== "object") return null;
        const dataUrl = typeof item.data_url === "string" ? item.data_url : "";
        if (!/^data:image\/(?:jpeg|png|webp);base64,/i.test(dataUrl)) return null;
        return {nombre: recortar(item.nombre, 120) || "foto", data_url: dataUrl};
      })
      .filter(Boolean)
      .slice(0, MAX_FOTOS);
    if (!pregunta && !respuesta && !referencias.length && !fotos.length) return null;
    return {
      version: 1,
      creado_en: Date.now(),
      idioma,
      pregunta,
      respuesta,
      referencias,
      fotos
    };
  }

  function guardar(payload) {
    const almacen = storage();
    if (!almacen || !payload || typeof payload !== "object") return "error";
    const intentar = (objeto) => {
      try {
        almacen.setItem(CLAVE_SOPORTE, JSON.stringify(objeto));
        return true;
      } catch {
        return false;
      }
    };
    if (intentar(payload)) return "completo";
    if (Array.isArray(payload.fotos) && payload.fotos.length) {
      const sinFotos = Object.assign({}, payload, {fotos: [], fotos_omitidas: true});
      if (intentar(sinFotos)) return "sin_fotos";
    }
    return "error";
  }

  function leer() {
    const almacen = storage();
    if (!almacen) return null;
    try {
      const crudo = almacen.getItem(CLAVE_SOPORTE);
      if (!crudo) return null;
      const datos = JSON.parse(crudo);
      if (!datos || typeof datos !== "object" || Array.isArray(datos)) return null;
      const creado = Number(datos.creado_en);
      if (
        !Number.isFinite(creado) ||
        creado > Date.now() + 60000 ||
        Date.now() - creado > EXPIRA_MS
      ) {
        try {
          almacen.removeItem(CLAVE_SOPORTE);
        } catch {
          // Sin almacenamiento no hay copia que invalidar.
        }
        return null;
      }
      return datos;
    } catch {
      return null;
    }
  }

  function limpiar() {
    const almacen = storage();
    if (!almacen) return;
    try {
      almacen.removeItem(CLAVE_SOPORTE);
    } catch {
      // Sin sessionStorage no hay borrador que limpiar.
    }
  }

  function describir(datos, traducir) {
    const t = typeof traducir === "function" ? traducir : (clave) => clave;
    const idioma = String(datos && datos.idioma || "es").toLowerCase().startsWith("en") ? "en" : "es";
    const pregunta = recortar(datos && datos.pregunta, 500);
    const respuesta = recortar(datos && datos.respuesta, 4000);
    const referencias = (Array.isArray(datos && datos.referencias) ? datos.referencias : [])
      .map((item) => {
        if (!item || typeof item !== "object") return null;
        const titulo = recortar(item.titulo, 160);
        const url = recortar(item.url, 500);
        if (!titulo && !url) return null;
        return {titulo, url};
      })
      .filter(Boolean)
      .slice(0, MAX_REFERENCIAS);
    const fotos = (Array.isArray(datos && datos.fotos) ? datos.fotos : []).slice(0, MAX_FOTOS);
    const lineas = [];
    if (pregunta) lineas.push(t("js.soporte.handoff_pregunta", {texto: pregunta}));
    if (respuesta) lineas.push(t("js.soporte.handoff_respuesta", {texto: respuesta}));
    if (referencias.length) {
      const lista = referencias
        .map((item) => item.url ? `${item.titulo || item.url} (${item.url})` : item.titulo)
        .join("; ");
      lineas.push(t("js.soporte.handoff_referencias", {lista}));
    }
    if (fotos.length) lineas.push(t("js.soporte.handoff_fotos", {n: fotos.length}));
    if (datos && datos.fotos_omitidas) {
      lineas.push(t("js.soporte.handoff_fotos_omitidas"));
    }
    lineas.push(t("js.soporte.handoff_idioma", {idioma: idioma === "en" ? "English" : "Español"}));
    const titulo = t("js.soporte.handoff_titulo", {
      pregunta: pregunta || t("js.soporte.handoff_sin_pregunta")
    }).trim().slice(0, 160);
    let descripcion = lineas.join("\n").trim().slice(0, 6000);
    if (descripcion.length < 20) {
      descripcion = `${descripcion}\n${t("soporte.handoff_ayuda")}`.trim().slice(0, 6000);
    }
    return {titulo, descripcion};
  }

  root.VieHandoff = {
    clave: CLAVE_SOPORTE,
    construirPayload,
    guardar,
    leer,
    limpiar,
    describir
  };
})(typeof window !== "undefined" ? window : globalThis);
