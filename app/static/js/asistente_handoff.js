// Handoff del asistente a /soporte: payload y borrador en sessionStorage.
// Los datos solo se pre-carga en el formulario; el envío requiere el
// consentimiento explícito de la persona en /soporte.
(function (root) {
  "use strict";

  const CLAVE_SOPORTE = "vie_asistente_handoff";
  const MAX_REFERENCIAS = 8;
  const MAX_FOTOS = 3;
  const EXPIRA_MS = 30 * 60 * 1000;
  // Límites de textarea[name=description] en soporte.html.
  const MAX_DESCRIPCION = 6000;
  const MIN_DESCRIPCION = 20;

  function recortar(valor, maximo) {
    return typeof valor === "string"
      ? root.recortarTexto(valor.trim(), maximo)
      : "";
  }

  function normalizarIdioma(valor) {
    const idioma = String(valor || "es").toLowerCase();
    if (idioma.startsWith("pt")) return "pt";
    if (idioma.startsWith("en")) return "en";
    if (idioma.startsWith("fr")) return "fr";
    return "es";
  }

  function nombreIdioma(idioma, traducir) {
    const clave = `idioma.nombre.${idioma}`;
    const traducido = typeof traducir === "function" ? traducir(clave) : "";
    if (typeof traducido === "string" && traducido && traducido !== clave)
      return traducido;
    if (idioma === "pt") return "Português (Brasil)";
    if (idioma === "en") return "English (United States)";
    if (idioma === "fr") return "Français (Canada)";
    return "Español (Latinoamérica)";
  }

  function recortarTitulo(valor, maximo) {
    return recortar(valor, maximo)
      .replace(/[;\r\n]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function recortarUrl(valor) {
    return recortar(valor, 500).replace(/\s+/g, "").replace(/;/g, "%3B");
  }

  function storage() {
    try {
      return root.sessionStorage || null;
    } catch {
      return null;
    }
  }

  function normalizarPayload(entrada, creadoEn) {
    const datos = entrada && typeof entrada === "object" ? entrada : {};
    const idioma = normalizarIdioma(datos.idioma);
    const pregunta = recortar(datos.pregunta, 500);
    const respuesta = recortar(datos.respuesta, 4000);
    const referencias = (
      Array.isArray(datos.referencias) ? datos.referencias : []
    )
      .map((item) => {
        if (!item || typeof item !== "object") return null;
        const titulo = recortarTitulo(item.titulo, 160);
        let url = recortarUrl(item.url);
        if (url && !/^https?:\/\//i.test(url)) url = "";
        if (!titulo && !url) return null;
        return { titulo, url };
      })
      .filter(Boolean)
      .slice(0, MAX_REFERENCIAS);
    const fotos = (Array.isArray(datos.fotos) ? datos.fotos : [])
      .map((item) => {
        if (!item || typeof item !== "object") return null;
        const dataUrl = typeof item.data_url === "string" ? item.data_url : "";
        if (!/^data:image\/(?:jpeg|png|webp);base64,/i.test(dataUrl))
          return null;
        return {
          nombre: recortar(item.nombre, 120).replace(/[\r\n]+/g, " ") || "foto",
          data_url: dataUrl,
        };
      })
      .filter(Boolean)
      .slice(0, MAX_FOTOS);
    if (!pregunta && !respuesta && !referencias.length && !fotos.length)
      return null;
    const payload = {
      version: 1,
      creado_en: creadoEn,
      idioma,
      pregunta,
      respuesta,
      referencias,
      fotos,
    };
    if (datos.fotos_omitidas === true) payload.fotos_omitidas = true;
    return payload;
  }

  function construirPayload(entrada) {
    return normalizarPayload(entrada, Date.now());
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
      const sinFotos = Object.assign({}, payload, {
        fotos: [],
        fotos_omitidas: true,
      });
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
      if (!datos || typeof datos !== "object" || Array.isArray(datos))
        return null;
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
      const normalizado = normalizarPayload(datos, creado);
      if (!normalizado) {
        try {
          almacen.removeItem(CLAVE_SOPORTE);
        } catch {
          // Sin almacenamiento no hay copia que invalidar.
        }
      }
      return normalizado;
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
    const fuente = datos && typeof datos === "object" ? datos : {};
    const idioma = normalizarIdioma(fuente.idioma);
    const pregunta = recortar(fuente.pregunta, 500);
    const respuesta = recortar(fuente.respuesta, 4000);
    const referencias = (
      Array.isArray(fuente.referencias) ? fuente.referencias : []
    )
      .map((item) => {
        if (!item || typeof item !== "object") return null;
        const titulo = recortarTitulo(item.titulo, 160);
        let url = recortarUrl(item.url);
        if (url && !/^https?:\/\//i.test(url)) url = "";
        if (!titulo && !url) return null;
        return { titulo, url };
      })
      .filter(Boolean)
      .slice(0, MAX_REFERENCIAS);
    const fotos = (Array.isArray(fuente.fotos) ? fuente.fotos : []).slice(
      0,
      MAX_FOTOS,
    );
    const lineas = [];
    if (pregunta)
      lineas.push(t("js.soporte.handoff_pregunta", { texto: pregunta }));
    if (respuesta)
      lineas.push(t("js.soporte.handoff_respuesta", { texto: respuesta }));
    if (referencias.length) {
      const lista = referencias
        .map((item) =>
          item.url ? `${item.titulo || item.url} (${item.url})` : item.titulo,
        )
        .join("; ");
      lineas.push(t("js.soporte.handoff_referencias", { lista }));
    }
    if (fotos.length)
      lineas.push(t("js.soporte.handoff_fotos", { n: fotos.length }));
    if (fuente.fotos_omitidas) {
      lineas.push(t("js.soporte.handoff_fotos_omitidas"));
    }
    lineas.push(
      t("js.soporte.handoff_idioma", { idioma: nombreIdioma(idioma, t) }),
    );
    const titulo = root.recortarTexto(
      t("js.soporte.handoff_titulo", {
        pregunta: pregunta || t("js.soporte.handoff_sin_pregunta"),
      }).trim(),
      160,
    );
    const lineasFinales = [];
    let total = 0;
    for (const linea of lineas) {
      const separador = lineasFinales.length ? 1 : 0;
      const restante = MAX_DESCRIPCION - total - separador;
      if (restante <= 0) break;
      const parte =
        linea.length > restante
          ? root.recortarTexto(linea, restante).trimEnd()
          : linea;
      if (!parte) continue;
      lineasFinales.push(parte);
      total += parte.length + separador;
    }
    let descripcion = lineasFinales.join("\n").trim();
    if (descripcion.length < MIN_DESCRIPCION) {
      const ayuda = String(t("soporte.handoff_ayuda") || "");
      const restante = MAX_DESCRIPCION - descripcion.length - 1;
      if (restante > 0) {
        if (descripcion) {
          const parteAyuda = root.recortarTexto(ayuda, restante);
          if (parteAyuda) descripcion = `${descripcion}\n${parteAyuda}`;
        } else {
          descripcion = root.recortarTexto(ayuda, MAX_DESCRIPCION);
        }
      }
    }
    return { titulo, descripcion };
  }

  root.VieHandoff = {
    clave: CLAVE_SOPORTE,
    construirPayload,
    guardar,
    leer,
    limpiar,
    describir,
  };
})(typeof window !== "undefined" ? window : globalThis);
