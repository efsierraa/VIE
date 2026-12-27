// Medición de campañas en las páginas públicas anónimas (#381).
// Carga el contenedor GTM-M8SMKDRH con Consent Mode v2 denegado por defecto:
// no activa cookies de publicidad ni analítica hasta que la persona acepta.
// No lee ni envía campos de formulario, datos de cuentas ni tokens.
(() => {
  "use strict";
  const CONTENEDOR = "GTM-M8SMKDRH";
  const COOKIE = "vie_medicion";
  const DURACION_SEGUNDOS = 180 * 24 * 60 * 60;
  const scriptActual = document.currentScript;
  const nonce = scriptActual && scriptActual.nonce ? scriptActual.nonce : "";

  function leerDecision() {
    const prefijo = COOKIE + "=";
    const parte = document.cookie
      .split(";")
      .map((fragmento) => fragmento.trim())
      .find((fragmento) => fragmento.startsWith(prefijo));
    if (!parte) return null;
    const valor = parte.slice(prefijo.length);
    return valor === "1" || valor === "0" ? valor : null;
  }

  function guardarDecision(valor) {
    const seguro = window.location.protocol === "https:" ? "; Secure" : "";
    document.cookie =
      COOKIE + "=" + valor + "; Max-Age=" + DURACION_SEGUNDOS + "; Path=/; SameSite=Lax" + seguro;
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

  function borrarCookiesDeMedicion() {
    const host = window.location.hostname;
    const dominios = ["", "; domain=" + host, "; domain=." + host];
    document.cookie.split(";").forEach((fragmento) => {
      const nombre = fragmento.split("=")[0].trim();
      if (!/^(_ga|_gid|_gat|_gcl|_gac|__gads|__gpi|__eoi|IDE$|NID$)/.test(nombre)) return;
      dominios.forEach((dominio) => {
        document.cookie =
          nombre + "=; Max-Age=0; Path=/" + dominio + "; SameSite=Lax" +
          (window.location.protocol === "https:" ? "; Secure" : "");
      });
    });
  }

  function cargarContenedor() {
    if (document.getElementById("vie-gtm")) return;
    const script = document.createElement("script");
    script.id = "vie-gtm";
    script.async = true;
    if (nonce) script.setAttribute("nonce", nonce);
    script.src = "https://www.googletagmanager.com/gtm.js?id=" + encodeURIComponent(CONTENEDOR);
    document.head.appendChild(script);
  }

  // GTM se carga siempre en modo restringido para que Google Ads pueda
  // verificar la instalación; con el consentimiento denegado no guarda cookies.
  window.dataLayer = window.dataLayer || [];
  window.gtag = typeof window.gtag === "function"
    ? window.gtag
    : function () { window.dataLayer.push(arguments); };
  window.gtag("consent", "default", consentimiento(leerDecision() === "1"));
  window.gtag("js", new Date());
  cargarContenedor();

  const aviso = document.querySelector("[data-medicion-aviso]");
  const estadoVivo = document.getElementById("medicion-estado");
  const aceptar = document.querySelector("[data-medicion-aceptar]");
  const rechazar = document.querySelector("[data-medicion-rechazar]");
  const preferencias = document.querySelector("[data-medicion-preferencias]");

  function mostrarAviso(enfocar) {
    if (!aviso) return;
    aviso.hidden = false;
    if (enfocar && aceptar) aceptar.focus();
  }

  function ocultarAviso() {
    if (aviso) aviso.hidden = true;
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
    preferencias.addEventListener("click", () => mostrarAviso(true));
  }
})();
