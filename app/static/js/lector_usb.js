// Captura un lector de códigos de barras USB en modo teclado (USB-KB).
// El lector escribe el código rápidamente y termina con Enter (CR) o Tab.
// No se puede enumerar un HID de teclado desde el navegador; este módulo
// reconoce la ráfaga al recibirla y la entrega a la página, que decide a qué
// destino pertenece. La cámara queda como respaldo.
(function () {
  "use strict";

  const MIN_LECTURA = 6;
  const MAX_LECTURA = 512;
  const MS_HUECO_MAX = 90;
  const MS_PROMEDIO_MAX = 50;
  const MS_DEDUPE = 700;
  const MS_IGNORAR_TERMINAL = 150;
  const MS_SILENCIO_SIN_SUFIJO = 120;
  const MODIFICADORES = new Set(["Shift", "CapsLock", "AltGraph"]);
  // Cuántos capturadores activos tiene cada documento; las páginas consultan
  // si ya hay uno instalado antes de crear otro.
  const capturadoresPorDocumento = new WeakMap();

  function esTerminal(e) {
    return e.key === "Enter" || e.key === "Tab";
  }

  function esImprimible(e) {
    return typeof e.key === "string" && e.key.length === 1;
  }

  // Los diálogos propios del proyecto son <dialog open>. confirm()/alert nativos
  // bloquean el hilo de la página y no se pueden detectar desde JavaScript.
  function hayDialogoAbierto(documento) {
    try {
      return Boolean(documento.querySelector("dialog[open]"));
    } catch (err) {
      console.error("revisar diálogos abiertos:", err);
      return false;
    }
  }

  function esCampoEscaneo(elemento) {
    try {
      return Boolean(
        elemento &&
        typeof elemento.matches === "function" &&
        elemento.matches("[data-lector-usb]"),
      );
    } catch (err) {
      return false;
    }
  }

  function esCampoEditable(elemento) {
    try {
      return Boolean(
        elemento &&
        typeof elemento.matches === "function" &&
        elemento.matches("input, textarea, select"),
      );
    } catch (err) {
      return false;
    }
  }

  function guardarControlesFormulario(elemento) {
    const controles = [];
    const agregar = (campo) => {
      if (!campo || campo.type === "file") return;
      if (controles.some((control) => control.elemento === campo)) return;
      controles.push({
        elemento: campo,
        valor: campo.value,
        checked: Boolean(campo.checked),
        disabled: Boolean(campo.disabled),
      });
    };
    try {
      if (
        elemento.form &&
        typeof elemento.form.querySelectorAll === "function"
      ) {
        for (const campo of elemento.form.querySelectorAll(
          'input[type="hidden"]',
        )) {
          agregar(campo);
        }
      }
      // El selector de rol controla el campo «Otro»; si el typeahead lo toca,
      // hay que restaurarlo junto con el select activo.
      const otroId = elemento.dataset ? elemento.dataset.rolOtroCampo : "";
      if (
        otroId &&
        elemento.ownerDocument &&
        typeof elemento.ownerDocument.getElementById === "function"
      ) {
        const contenedorOtro = elemento.ownerDocument.getElementById(otroId);
        let campoOtro = contenedorOtro;
        if (
          contenedorOtro &&
          typeof contenedorOtro.querySelector === "function"
        ) {
          campoOtro = contenedorOtro.querySelector("input");
        }
        agregar(campoOtro && campoOtro.tagName === "INPUT" ? campoOtro : null);
      }
      agregar(elemento);
    } catch (err) {
      console.error("guardar controles del formulario:", err);
    }
    return controles;
  }

  // Solo se invoca cuando el foco está fuera de un campo [data-lector-usb].
  // Guarda el campo activo, los hidden del formulario y el campo «Otro»
  // dependiente del selector de rol, sin tocar otros controles visibles.
  function guardarEstadoCampo(elemento) {
    if (!esCampoEditable(elemento)) return null;
    const estado = {
      elemento,
      valor: elemento.value,
      inicio: null,
      fin: null,
      controles: guardarControlesFormulario(elemento),
    };
    if (typeof elemento.selectionStart === "number") {
      estado.inicio = elemento.selectionStart;
      estado.fin = elemento.selectionEnd;
    }
    return estado;
  }

  function restaurarEstadoCampo(estado) {
    if (!estado || !estado.elemento || !estado.elemento.isConnected) return;
    try {
      for (const control of estado.controles || []) {
        if (!control.elemento || !control.elemento.isConnected) continue;
        control.elemento.value = control.valor;
        if (
          control.elemento.type === "checkbox" ||
          control.elemento.type === "radio"
        ) {
          control.elemento.checked = control.checked;
        }
        control.elemento.disabled = control.disabled;
      }
      estado.elemento.value = estado.valor;
      if (
        estado.inicio !== null &&
        typeof estado.elemento.setSelectionRange === "function"
      ) {
        estado.elemento.setSelectionRange(estado.inicio, estado.fin);
      }
      // El typeahead de un <select> puede disparar change; al restaurar el valor
      // hay que volver a sincronizar los campos que dependen de él.
      if (estado.elemento.tagName === "SELECT") {
        estado.elemento.dispatchEvent(new Event("change", { bubbles: true }));
      }
    } catch (err) {
      console.error("restaurar campo tras lectura USB:", err);
    }
  }

  function crearCapturador({
    documento = typeof document !== "undefined" ? document : null,
    alEscanear,
    alActividad = null,
  } = {}) {
    if (!documento || typeof documento.addEventListener !== "function") {
      throw new Error("El capturador necesita un documento válido");
    }
    if (typeof alEscanear !== "function") {
      throw new Error("El capturador necesita alEscanear");
    }
    capturadoresPorDocumento.set(
      documento,
      (capturadoresPorDocumento.get(documento) || 0) + 1,
    );

    let pausado = false;
    let destruido = false;
    let buffer = "";
    let inicio = 0;
    let ultimo = 0;
    let huecoMax = 0;
    let snapshot = null;
    let ignorarHasta = 0;
    let ultimoTexto = "";
    let ultimoTextoMs = 0;
    let temporizadorSufijo = null;

    function reiniciar() {
      if (temporizadorSufijo) {
        clearTimeout(temporizadorSufijo);
        temporizadorSufijo = null;
      }
      buffer = "";
      inicio = 0;
      ultimo = 0;
      huecoMax = 0;
      snapshot = null;
    }

    function promedio() {
      if (buffer.length < 2) return Infinity;
      return (ultimo - inicio) / (buffer.length - 1);
    }

    function rafagaValida() {
      if (buffer.length < MIN_LECTURA) return false;
      return huecoMax <= MS_HUECO_MAX && promedio() <= MS_PROMEDIO_MAX;
    }

    function rafagaEnCurso() {
      // Se espera un carácter más de lo mínimo para no suprimir tecleo humano
      // rápido en un campo ajeno; la entrega final sí exige MIN_LECTURA.
      if (buffer.length < MIN_LECTURA + 1) return false;
      return huecoMax <= MS_HUECO_MAX && promedio() <= MS_PROMEDIO_MAX;
    }

    function notificarActividad(datos) {
      if (typeof alActividad !== "function") return;
      try {
        alActividad(datos);
      } catch (err) {
        console.error("actividad del lector USB:", err);
      }
    }

    function tomarSnapshot() {
      const activo = documento.activeElement;
      if (esCampoEscaneo(activo)) return null;
      return guardarEstadoCampo(activo);
    }

    function entregar(texto, terminal) {
      if (destruido || pausado) {
        reiniciar();
        return;
      }
      const ahora = Date.now();
      const activo = documento.activeElement;
      const dialogoAbierto = hayDialogoAbierto(documento);
      const enDialogo = Boolean(
        activo &&
        typeof activo.closest === "function" &&
        activo.closest("dialog[open]"),
      );
      const dentroCampo =
        esCampoEscaneo(activo) && (!dialogoAbierto || enDialogo);
      if (dialogoAbierto && !dentroCampo) {
        // La ráfaga se dirigía a un diálogo modal sin un campo de escaneo
        // enfocado: no se entrega ni activa el botón o control enfocado; se
        // restaura el estado del formulario. Un campo [data-lector-usb] dentro
        // del diálogo (p. ej. el número del documento a cotejar) sí la recibe.
        const restauracion = snapshot;
        reiniciar();
        ignorarHasta = ahora + MS_IGNORAR_TERMINAL;
        if (restauracion) restaurarEstadoCampo(restauracion);
        return;
      }
      const restauracion = snapshot;
      reiniciar();
      ignorarHasta = ahora + MS_IGNORAR_TERMINAL;
      if (texto === ultimoTexto && ahora - ultimoTextoMs < MS_DEDUPE) return;
      ultimoTexto = texto;
      ultimoTextoMs = ahora;
      if (restauracion) restaurarEstadoCampo(restauracion);
      notificarActividad({ texto, tipo: "lectura", terminal });
      try {
        const retorno = alEscanear(texto, { dentroCampo, terminal });
        if (retorno && typeof retorno.catch === "function") {
          retorno.catch((err) => console.error("procesar lectura USB:", err));
        }
      } catch (err) {
        console.error("procesar lectura USB:", err);
      }
    }

    function programarSufijo() {
      clearTimeout(temporizadorSufijo);
      temporizadorSufijo = null;
      // Sin sufijo solo se entrega dentro del campo de escaneo; fuera de él se
      // exige Enter/Tab para no confundir tecleo rápido del operador.
      if (!rafagaValida() || !esCampoEscaneo(documento.activeElement)) return;
      temporizadorSufijo = setTimeout(() => {
        temporizadorSufijo = null;
        if (destruido || pausado) return;
        if (!rafagaValida() || !esCampoEscaneo(documento.activeElement)) {
          reiniciar();
          return;
        }
        entregar(buffer, "silencio");
      }, MS_SILENCIO_SIN_SUFIJO);
    }

    function alPulsar(e) {
      if (destruido || pausado) return;
      const altGraph =
        typeof e.getModifierState === "function" &&
        e.getModifierState("AltGraph");
      if (e.isComposing || e.ctrlKey || e.metaKey || (e.altKey && !altGraph)) {
        reiniciar();
        return;
      }
      if (MODIFICADORES.has(e.key) || e.repeat) return;
      const ahora = Date.now();
      if (esTerminal(e)) {
        if (ahora < ignorarHasta) {
          e.preventDefault();
          reiniciar();
          return;
        }
        if (rafagaValida()) {
          const texto = buffer;
          e.preventDefault();
          entregar(texto, e.key);
          return;
        }
        reiniciar();
        return;
      }
      if (!esImprimible(e)) {
        const tecla = typeof e.key === "string" ? e.key : "";
        if (
          tecla === "Backspace" ||
          tecla === "Delete" ||
          tecla === "Escape" ||
          tecla.startsWith("Arrow")
        ) {
          reiniciar();
        }
        return;
      }
      if (buffer.length === 0) {
        buffer = e.key;
        inicio = ahora;
        ultimo = ahora;
        huecoMax = 0;
        snapshot = tomarSnapshot();
        return;
      }
      const hueco = ahora - ultimo;
      if (buffer.length >= MAX_LECTURA) {
        const restauracion = snapshot;
        reiniciar();
        ignorarHasta = ahora + MS_IGNORAR_TERMINAL;
        if (restauracion) restaurarEstadoCampo(restauracion);
        notificarActividad({ texto: "", tipo: "overflow" });
        return;
      }
      if (hueco > MS_HUECO_MAX) {
        clearTimeout(temporizadorSufijo);
        temporizadorSufijo = null;
        buffer = e.key;
        inicio = ahora;
        ultimo = ahora;
        huecoMax = 0;
        snapshot = tomarSnapshot();
        return;
      }
      buffer += e.key;
      huecoMax = Math.max(huecoMax, hueco);
      ultimo = ahora;
      if (rafagaEnCurso() && !esCampoEscaneo(documento.activeElement)) {
        // Ya es una ráfaga de lector y el foco no está en un campo de escaneo:
        // evita que los caracteres restantes ensucien una búsqueda o un select.
        e.preventDefault();
        if (snapshot) {
          restaurarEstadoCampo(snapshot);
          snapshot = null;
        }
      }
      programarSufijo();
    }

    documento.addEventListener("keydown", alPulsar, true);

    return {
      pausar() {
        pausado = true;
        reiniciar();
      },
      reanudar() {
        pausado = false;
      },
      destruir() {
        if (destruido) return;
        destruido = true;
        reiniciar();
        documento.removeEventListener("keydown", alPulsar, true);
        const restantes = (capturadoresPorDocumento.get(documento) || 1) - 1;
        if (restantes > 0) capturadoresPorDocumento.set(documento, restantes);
        else capturadoresPorDocumento.delete(documento);
      },
      reiniciarDedupe() {
        ultimoTexto = "";
        ultimoTextoMs = 0;
      },
      get pausado() {
        return pausado;
      },
    };
  }

  function tieneCapturador(
    documento = typeof document !== "undefined" ? document : null,
  ) {
    return Boolean(
      documento && (capturadoresPorDocumento.get(documento) || 0) > 0,
    );
  }

  if (typeof window !== "undefined")
    window.LectorUSB = { crearCapturador, tieneCapturador };
})();
