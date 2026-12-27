// Medición de campañas en las páginas públicas anónimas (#381).
// Carga el contenedor GTM-M8SMKDRH con Consent Mode v2 denegado por defecto:
// no activa cookies de publicidad ni analítica hasta que la persona acepta.
// No lee ni envía campos de formulario, datos de cuentas ni tokens.
(() => {
  "use strict";
  const scriptActual = document.currentScript || document.querySelector("script[data-gtm-contenedor]");
  if (!scriptActual) return;
  const datos = scriptActual.dataset || {};
  const ID_SCRIPT_GTM = "vie-gtm";
  const ES_HTTPS = window.location.protocol === "https:";
  const CONTENEDOR = datos.gtmContenedor || "";
  const COOKIE = datos.medicionCookie || "";
  const duracionTexto = String(datos.medicionDuracion || "");
  const DURACION_SEGUNDOS = /^\d+$/.test(duracionTexto) ? Number(duracionTexto) : NaN;
  // Chrome limita las cookies a ~400 días; el valor se expresa en segundos.
  const MAX_DURACION_COOKIE_SEGUNDOS = 400 * 24 * 60 * 60;
  const nonce = scriptActual.nonce || scriptActual.getAttribute("nonce") || "";
  const anuncioInicial = datos.medicionAnuncio || "";
  if (
    !/^GTM-[A-Z0-9]+$/.test(CONTENEDOR)
    || !/^[a-z0-9_]+$/.test(COOKIE)
    || !Number.isFinite(DURACION_SEGUNDOS)
    || DURACION_SEGUNDOS <= 0
    || DURACION_SEGUNDOS > MAX_DURACION_COOKIE_SEGUNDOS
  ) {
    console.warn("VIE: configuración de medición inválida; no se carga el contenedor.");
    return;
  }

  function nombreCookieDecision() {
    // __Host- obliga al navegador a cookies host-only, Path=/ y Secure: una
    // cookie de un dominio padre no puede escribir ni suplantar la decisión.
    return ES_HTTPS ? "__Host-" + COOKIE : COOKIE;
  }

  function leerDecision() {
    const nombre = nombreCookieDecision();
    const parte = document.cookie
      .split(";")
      .map((fragmento) => fragmento.trim())
      .find((fragmento) => fragmento.split("=")[0].trim() === nombre);
    if (!parte) return null;
    const valor = parte.slice(parte.indexOf("=") + 1).trim();
    return valor === "1" || valor === "0" ? valor : null;
  }

  function guardarDecision(valor) {
    const seguro = ES_HTTPS ? "; Secure" : "";
    document.cookie =
      nombreCookieDecision() + "=" + valor + "; Max-Age=" + DURACION_SEGUNDOS
      + "; Path=/; SameSite=Lax" + seguro;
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
    "_ga", "_gid", "_gat", "_gcl", "_gac",
    "__gads", "__gpi", "__eoi",
    "FPAU", "_fplc",
  ]);
  const PREFIJOS_COOKIE_GOOGLE = ["_ga_", "_gat_", "_gcl_", "_gac_", "__gads_", "__gpi_"];

  function esCookieGoogle(nombre) {
    return NOMBRES_COOKIE_GOOGLE.has(nombre)
      || PREFIJOS_COOKIE_GOOGLE.some((prefijo) => nombre.startsWith(prefijo));
  }

  const SUFIJOS_PUBLICOS = new Set([
    "com.co", "com.mx", "com.br", "com.ar", "com.pe", "com.cl",
    "com.ec", "com.ve", "com.pa", "com.do", "com.gt", "com.sv",
    "com.hn", "com.ni", "com.cr", "com.py", "com.uy", "com.bo",
    "org.co", "net.co", "edu.co", "gov.co", "co.uk",
  ]);

  function dominiosDeBorrado() {
    const host = window.location.hostname;
    if (!host) return [""];
    const esIp = /^[\d.]+$/.test(host) || host.includes(":");
    const dominios = [""];
    if (!esIp) {
      const etiquetas = host.split(".");
      for (let i = 0; i < etiquetas.length - 1; i++) {
        const dominio = etiquetas.slice(i).join(".");
        if (!SUFIJOS_PUBLICOS.has(dominio)) dominios.push("; domain=." + dominio);
      }
    }
    return dominios;
  }

  function borrarCookiesDeMedicion() {
    const dominios = dominiosDeBorrado();
    const seguro = ES_HTTPS ? "; Secure" : "";
    const nombres = new Set(
      document.cookie
        .split(";")
        .map((fragmento) => fragmento.split("=")[0].trim())
        .filter(esCookieGoogle)
    );
    nombres.forEach((nombre) => {
      dominios.forEach((dominio) => {
        document.cookie =
          nombre + "=; Max-Age=0; Path=/" + dominio + "; SameSite=Lax" + seguro;
      });
    });
  }

  function cargarContenedor() {
    if (document.getElementById(ID_SCRIPT_GTM)) return;
    const script = document.createElement("script");
    script.id = ID_SCRIPT_GTM;
    script.async = true;
    if (nonce) script.setAttribute("nonce", nonce);
    script.src = "https://www.googletagmanager.com/gtm.js?id=" + encodeURIComponent(CONTENEDOR);
    document.head.appendChild(script);
  }

  // El orden es deliberado: primero el consentimiento por defecto, después el
  // contenedor. GTM se carga siempre en modo restringido para que Google Ads
  // verifique la instalación; con el consentimiento denegado no guarda cookies.
  const decisionInicial = leerDecision();
  window.dataLayer = window.dataLayer || [];
  window.gtag = typeof window.gtag === "function"
    ? window.gtag
    : function () { window.dataLayer.push(arguments); };
  window.gtag("consent", "default", consentimiento(false));
  window.gtag("js", new Date());
  if (decisionInicial === "1") window.gtag("consent", "update", consentimiento(true));
  if (decisionInicial === "0") borrarCookiesDeMedicion();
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
    if (destino && typeof destino.focus === "function" && !destino.hidden) destino.focus();
    disparadorAviso = null;
  }

  function anunciar(texto) {
    if (estadoVivo) estadoVivo.textContent = texto;
  }

  function decidir(valor, texto) {
    guardarDecision(valor);
    const concedido = valor === "1";
    window.gtag("consent", "update", consentimiento(concedido));
    if (!concedido) borrarCookiesDeMedicion();
    ocultarAviso();
    anunciar(texto);
    devolverFoco();
  }

  if (leerDecision() === null) mostrarAviso(false);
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
  document.addEventListener("keydown", (evento) => {
    if (evento.key !== "Escape" || !aviso || aviso.hidden) return;
    if (!aviso.contains(document.activeElement)) return;
    evento.preventDefault();
    ocultarAviso();
    devolverFoco();
  });
})();
