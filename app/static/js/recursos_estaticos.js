// Resuelve URLs versionadas con estatico() que las plantillas exponen en <meta>.
// Se mantiene en un solo lugar para que identificacion.js y porteria.js no
// dupliquen la validación de mismo origen ni expongan un global accidental.
(function () {
  "use strict";

  function urlMeta(nombreMeta) {
    if (
      typeof document === "undefined" ||
      typeof document.querySelector !== "function"
    )
      return "";
    const meta = document.querySelector(`meta[name="${nombreMeta}"]`);
    if (!meta || typeof meta.getAttribute !== "function") return "";
    const valor = meta.getAttribute("content") || "";
    if (!valor) return "";
    try {
      const origen =
        typeof window !== "undefined" && window.location
          ? window.location.origin
          : "";
      if (!origen) return "";
      const destino = new URL(valor, origen);
      if (destino.origin !== origen) return "";
      if (!destino.pathname.startsWith("/static/")) return "";
      return destino.pathname + destino.search;
    } catch (err) {
      return "";
    }
  }

  window.RecursoEstatico = Object.freeze({ urlMeta });
})();
