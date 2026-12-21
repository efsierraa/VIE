// Red de seguridad para los textos de la interfaz: se carga antes que el
// catálogo dinámico `/i18n/<idioma>.js` y antes que app.js. Si el catálogo no
// llega, `window.t` devuelve la clave y los módulos de la página no revientan.
(function () {
  function tBase(clave) {
    return clave;
  }

  window.tSeguro = function (clave, parametros) {
    if (typeof window.t === "function" && window.t !== tBase && window.t !== window.tSeguro) {
      return window.t(clave, parametros);
    }
    return clave;
  };

  const LOCALES = {es: "es-CO", en: "en-US", pt: "pt-BR"};

  window.localeDeIdioma = function (codigo) {
    const fuente = codigo
      || window.VIE_IDIOMA
      || (document.documentElement && document.documentElement.lang)
      || "es";
    const idioma = String(fuente).toLowerCase().slice(0, 2);
    return LOCALES[idioma] || "es-CO";
  };

  window.t = window.t || tBase;
})();
