// Red de seguridad para los textos de la interfaz: se carga antes que el
// catálogo dinámico `/i18n/<idioma>.js` y antes que app.js. Si el catálogo no
// llega, `window.t` devuelve la clave y los módulos de la página no revientan.
(function () {
  function tBase(clave) {
    return clave;
  }

  window.tSeguro = function (clave, parametros) {
    if (
      typeof window.t === "function" &&
      window.t !== tBase &&
      window.t !== window.tSeguro
    ) {
      return window.t(clave, parametros);
    }
    return clave;
  };

  // Sincronizar con `IDIOMAS` y `LANG_HTML` de `app/i18n.py` al agregar idiomas.
  const LOCALES = { es: "es-CO", en: "en-US", pt: "pt-BR", fr: "fr-CA" };

  // Acepta un código de catálogo (`es`, `en`, `pt`, `fr`) o un locale BCP-47 como el
  // `lang` del documento (`pt-BR`); toma los dos primeros caracteres y cae a
  // `es-CO` si no está en la tabla.
  window.localeDeIdioma = function (codigo) {
    const fuente =
      typeof codigo === "string" && codigo.trim()
        ? codigo.trim()
        : (typeof window.VIE_IDIOMA === "string" && window.VIE_IDIOMA) ||
          (document.documentElement &&
          typeof document.documentElement.lang === "string"
            ? document.documentElement.lang
            : "es");
    const idioma = String(fuente).toLowerCase().slice(0, 2);
    return LOCALES[idioma] || "es-CO";
  };

  window.t = window.t || tBase;
})();
