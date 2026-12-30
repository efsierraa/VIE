// Medición de campañas en las páginas públicas anónimas (#381).
// Carga el contenedor GTM-M8SMKDRH con Consent Mode v2 denegado por defecto:
// no activa cookies de publicidad ni analítica hasta que la persona acepta.
// No lee ni envía campos de formulario, datos de cuentas ni tokens.
(() => {
  "use strict";
  const scriptActual =
    document.currentScript ||
    document.querySelector("script[data-gtm-contenedor]");
  if (!scriptActual) return;
  const datos = scriptActual.dataset || {};
  const ID_SCRIPT_GTM = "vie-gtm";
  const ES_HTTPS = window.location.protocol === "https:";
  const CONTENEDOR = datos.gtmContenedor || "";
  const COOKIE = datos.medicionCookie || "";
  const duracionTexto = String(datos.medicionDuracion || "");
  const DURACION_SEGUNDOS = /^\d+$/.test(duracionTexto)
    ? Number(duracionTexto)
    : NaN;
  // Chrome limita las cookies a ~400 días; el valor se expresa en segundos.
  const MAX_DURACION_COOKIE_SEGUNDOS = 400 * 24 * 60 * 60;
  const nonce = scriptActual.nonce || scriptActual.getAttribute("nonce") || "";
  const anuncioInicial = datos.medicionAnuncio || "";
  if (
    !/^GTM-[A-Z0-9]+$/.test(CONTENEDOR) ||
    !/^[a-z0-9_]+$/.test(COOKIE) ||
    !Number.isFinite(DURACION_SEGUNDOS) ||
    DURACION_SEGUNDOS <= 0 ||
    DURACION_SEGUNDOS > MAX_DURACION_COOKIE_SEGUNDOS
  ) {
    console.warn(
      "VIE: configuración de medición inválida; no se carga el contenedor.",
      {
        contenedor: CONTENEDOR,
        cookie: COOKIE,
        duracion: duracionTexto,
      },
    );
    return;
  }

  // Conversión de compra (#386, #397): el servidor solo envía estos datos en la
  // confirmación pública `/suscripcion/confirmada`, sin token ni PII. La orden
  // de Google Ads se emite únicamente con consentimiento aceptado.
  function leerCompra() {
    // Valor entero en COP sin separadores; el servidor normaliza la moneda a
    // mayúsculas y solo emite los atributos en la confirmación pública.
    const valorCompraTexto = String(datos.compraValor || "");
    const monedaCompra = String(datos.compraMoneda || "");
    const transaccionCompra = String(datos.compraTransaccion || "");
    const destinoCompra = String(datos.compraDestino || "");
    if (
      !valorCompraTexto &&
      !monedaCompra &&
      !transaccionCompra &&
      !destinoCompra
    )
      return null;
    if (
      !valorCompraTexto ||
      !monedaCompra ||
      !transaccionCompra ||
      !destinoCompra
    ) {
      const faltan = [];
      if (!valorCompraTexto) faltan.push("valor");
      if (!monedaCompra) faltan.push("moneda");
      if (!transaccionCompra) faltan.push("transaccion");
      if (!destinoCompra) faltan.push("destino");
      console.warn(
        "VIE: datos de conversión de compra incompletos; no se emite la conversión.",
        {
          faltan,
        },
      );
      return null;
    }
    const valor = Number(valorCompraTexto);
    let campoInvalido = "";
    if (
      !/^\d+$/.test(valorCompraTexto) ||
      !Number.isFinite(valor) ||
      valor <= 0
    ) {
      campoInvalido = "valor";
    } else if (!/^[A-Z]{3}$/.test(monedaCompra)) {
      campoInvalido = "moneda";
    } else if (!/^[A-Za-z0-9_.:-]{1,64}$/.test(transaccionCompra)) {
      campoInvalido = "transaccion";
    } else if (!/^AW-\d+\/[A-Za-z0-9_-]+$/.test(destinoCompra)) {
      // Solo se acepta la etiqueta completa AW-<cuenta>/<etiqueta>.
      campoInvalido = "destino";
    }
    if (campoInvalido) {
      console.warn(
        "VIE: datos de conversión de compra inválidos; no se emite la conversión.",
        {
          campo: campoInvalido,
        },
      );
      return null;
    }
    return {
      destino: destinoCompra,
      valor: valor,
      moneda: monedaCompra,
      transaccion: transaccionCompra,
    };
  }

  // Se evalúa una sola vez por carga de página (IIFE sin reinicialización).
  const compra = leerCompra();

  function nombreCookieDecision() {
    // __Host- obliga al navegador a cookies host-only, Path=/ y Secure: una
    // cookie de un dominio padre no puede escribir ni suplantar la decisión.
    return ES_HTTPS ? "__Host-" + COOKIE : COOKIE;
  }

  function cookiesActuales() {
    const cookies = [];
    for (const fragmento of document.cookie.split(";")) {
      const limpio = fragmento.trim();
      const corte = limpio.indexOf("=");
      if (corte <= 0) continue;
      cookies.push({
        nombre: limpio.slice(0, corte).trim(),
        valor: limpio.slice(corte + 1).trim(),
      });
    }
    return cookies;
  }

  function leerDecision() {
    const cookie = cookiesActuales().find(
      (c) => c.nombre === nombreCookieDecision(),
    );
    if (!cookie) return null;
    return cookie.valor === "1" || cookie.valor === "0" ? cookie.valor : null;
  }

  function guardarDecision(valor) {
    const seguro = ES_HTTPS ? "; Secure" : "";
    document.cookie =
      nombreCookieDecision() +
      "=" +
      valor +
      "; Max-Age=" +
      DURACION_SEGUNDOS +
      "; Path=/; SameSite=Lax" +
      seguro;
    if (leerDecision() !== valor) {
      console.warn(
        "VIE: no se pudo guardar la preferencia de medición; aplica solo a esta página.",
      );
    }
  }

  function consentimiento(concedido) {
    const valor = concedido ? "granted" : "denied";
    return {
      ad_storage: valor,
      ad_user_data: valor,
      ad_personalization: valor,
      analytics_storage: valor,
    };
  }

  // Solo se pueden borrar las cookies de primer nivel visibles en document.cookie;
  // las HttpOnly y las de dominios de terceros no las expone este JavaScript.
  // No se tocan cookies globales de Google (CONSENT, SOCS, NID, IDE): las gestiona
  // el propio Consent Mode y no pertenecen a este origen.
  const NOMBRES_COOKIE_GOOGLE = new Set([
    "_ga",
    "_gid",
    "_gat",
    "_gcl",
    "_gac",
    "__gads",
    "__gpi",
    "__eoi",
    "FPAU",
    "_fplc",
  ]);
  const PREFIJOS_COOKIE_GOOGLE = [
    "_ga_",
    "_gat_",
    "_gcl_",
    "_gac_",
    "__gads_",
    "__gpi_",
  ];

  function esCookieGoogle(nombre) {
    return (
      NOMBRES_COOKIE_GOOGLE.has(nombre) ||
      PREFIJOS_COOKIE_GOOGLE.some((prefijo) => nombre.startsWith(prefijo))
    );
  }

  const SEGUNDOS_NIVEL = new Set([
    "com",
    "org",
    "net",
    "edu",
    "gov",
    "mil",
    "gob",
    "co",
    "ind",
    "nom",
    "nic",
  ]);

  function esIPv4(host) {
    const partes = host.split(".");
    return (
      partes.length === 4 &&
      partes.every((parte) => /^\d{1,3}$/.test(parte) && Number(parte) <= 255)
    );
  }

  function dominioRegistrable(host) {
    const etiquetas = host.split(".");
    if (etiquetas.length <= 2) return host;
    const ultima = etiquetas[etiquetas.length - 1];
    const penultima = etiquetas[etiquetas.length - 2];
    const tresNiveles = ultima.length === 2 && SEGUNDOS_NIVEL.has(penultima);
    return etiquetas.slice(tresNiveles ? -3 : -2).join(".");
  }

  function dominiosDeBorrado() {
    const host = window.location.hostname;
    if (!host) return [""];
    if (esIPv4(host) || host.includes(":")) return [""];
    const dominios = ["", "; domain=." + host];
    const registrable = dominioRegistrable(host);
    if (registrable !== host) dominios.push("; domain=." + registrable);
    return dominios;
  }

  function borrarCookiesDeMedicion() {
    const dominios = dominiosDeBorrado();
    const seguro = ES_HTTPS ? "; Secure" : "";
    const nombres = new Set(
      cookiesActuales()
        .map((c) => c.nombre)
        .filter(esCookieGoogle),
    );
    nombres.forEach((nombre) => {
      dominios.forEach((dominio) => {
        document.cookie =
          nombre + "=; Max-Age=0; Path=/" + dominio + "; SameSite=Lax" + seguro;
      });
    });
    if (
      nombres.size &&
      cookiesActuales().some((c) => esCookieGoogle(c.nombre))
    ) {
      console.warn(
        "VIE: no se pudieron borrar todas las cookies de medición visibles.",
      );
    }
  }

  function cargarContenedor() {
    if (scriptSolicitado) {
      publicarCompra();
      return;
    }
    if (document.getElementById(ID_SCRIPT_GTM)) {
      contenedorListo = true;
      publicarCompra();
      return;
    }
    scriptSolicitado = true;
    const script = document.createElement("script");
    script.id = ID_SCRIPT_GTM;
    script.async = true;
    if (nonce) script.setAttribute("nonce", nonce);
    script.onerror = () => {
      scriptSolicitado = false;
      if (script.parentNode) script.parentNode.removeChild(script);
      console.warn("VIE: no se pudo cargar el contenedor de medición.");
      if (compra && decisionEnMemoria === "1") {
        console.warn(
          "VIE: conversión de compra descartada; el contenedor no cargó.",
        );
      }
    };
    script.onload = () => {
      contenedorListo = true;
      publicarCompra();
    };
    script.src =
      "https://www.googletagmanager.com/gtm.js?id=" +
      encodeURIComponent(CONTENEDOR);
    document.head.appendChild(script);
  }

  // El orden es deliberado: primero el consentimiento por defecto, después el
  // contenedor. GTM se carga siempre en modo restringido para que Google Ads
  // verifique la instalación; con el consentimiento denegado no guarda cookies.
  let decisionEnMemoria = leerDecision();
  let compraPublicada = false;
  let contenedorListo = false;
  let scriptSolicitado = false;

  function publicarCompra() {
    if (
      !compra ||
      compraPublicada ||
      !contenedorListo ||
      decisionEnMemoria !== "1"
    )
      return;
    try {
      // El contenedor GTM del script incluye la etiqueta de Google que configura
      // la cuenta de Ads; por eso no se llama gtag("config") aquí. El destino es
      // la etiqueta completa AW-<cuenta>/<etiqueta> que entrega el servidor.
      window.gtag("event", "conversion", {
        send_to: compra.destino,
        value: compra.valor,
        currency: compra.moneda,
        transaction_id: compra.transaccion,
      });
    } catch (error) {
      console.warn("VIE: no se pudo emitir la conversión de compra.", {
        error: String(error),
      });
      return;
    }
    compraPublicada = true;
  }

  window.dataLayer = window.dataLayer || [];
  window.gtag =
    typeof window.gtag === "function"
      ? window.gtag
      : function () {
          window.dataLayer.push(arguments);
        };
  window.gtag("consent", "default", consentimiento(false));
  window.gtag("js", new Date());
  if (decisionEnMemoria === "1")
    window.gtag("consent", "update", consentimiento(true));
  if (decisionEnMemoria === "0") borrarCookiesDeMedicion();
  cargarContenedor();

  const aviso = document.querySelector("[data-medicion-aviso]");
  const estadoVivo = document.getElementById("medicion-estado");
  const aceptar = document.querySelector("[data-medicion-aceptar]");
  const rechazar = document.querySelector("[data-medicion-rechazar]");
  const preferencias = document.querySelector("[data-medicion-preferencias]");
  let disparadorAviso = null;

  function mostrarAviso(enfocar) {
    if (!aviso) return;
    aviso.hidden = false;
    if (enfocar) {
      disparadorAviso = document.activeElement;
      if (aceptar) aceptar.focus();
    } else if (anuncioInicial) {
      anunciar(anuncioInicial);
    }
  }

  function ocultarAviso() {
    if (aviso) aviso.hidden = true;
  }

  function devolverFoco() {
    const destino = disparadorAviso || preferencias;
    if (destino && typeof destino.focus === "function" && !destino.hidden)
      destino.focus();
    disparadorAviso = null;
  }

  function anunciar(texto) {
    if (estadoVivo) estadoVivo.textContent = texto;
  }

  function decidir(valor, texto) {
    decisionEnMemoria = valor;
    guardarDecision(valor);
    const concedido = valor === "1";
    window.gtag("consent", "update", consentimiento(concedido));
    if (!concedido) borrarCookiesDeMedicion();
    publicarCompra();
    ocultarAviso();
    anunciar(texto);
    devolverFoco();
  }

  if (decisionEnMemoria === null) mostrarAviso(false);
  else ocultarAviso();

  if (aceptar) {
    aceptar.addEventListener("click", () => {
      decidir("1", aviso ? aviso.dataset.msgAceptada : "");
    });
  }
  if (rechazar) {
    rechazar.addEventListener("click", () => {
      decidir("0", aviso ? aviso.dataset.msgRechazada : "");
    });
  }
  if (preferencias) {
    preferencias.hidden = false;
    preferencias.addEventListener("click", () => mostrarAviso(true));
  }
  // Escape solo cierra el aviso ya decidido y con el foco dentro; no inventa
  // consentimiento en la primera aparición ni interfiere con otros diálogos.
  function manejarEscape(evento) {
    if (evento.key !== "Escape" || !aviso || aviso.hidden) return;
    if (!aviso.contains(document.activeElement)) return;
    if (decisionEnMemoria === null) return;
    evento.preventDefault();
    ocultarAviso();
    devolverFoco();
  }
  document.addEventListener("keydown", manejarEscape);
})();
