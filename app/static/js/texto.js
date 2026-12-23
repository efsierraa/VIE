// Recortes de texto compartidos por los scripts de la interfaz.
// Corta por unidades UTF-16 como String.prototype.slice, pero si el límite cae
// entre el surrogado alto y el bajo de un emoji, retrocede una unidad para no
// dejar un par sustituto partido.
(function (root) {
  "use strict";

  function recortarTexto(valor, maximo) {
    if (typeof valor !== "string") return "";
    const limite = Math.max(0, Math.floor(Number(maximo) || 0));
    if (valor.length <= limite) return valor;
    let corte = limite;
    if (corte > 0) {
      const codigo = valor.charCodeAt(corte - 1);
      const siguiente = valor.charCodeAt(corte);
      if (
        codigo >= 0xd800 && codigo <= 0xdbff
        && siguiente >= 0xdc00 && siguiente <= 0xdfff
      ) {
        corte -= 1;
      }
    }
    return valor.slice(0, corte);
  }

  root.recortarTexto = recortarTexto;
})(typeof window !== "undefined" ? window : globalThis);
