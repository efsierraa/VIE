// Diálogo para volver a verificar el documento de quien reclamó un paquete de
// no registrado. Reutiliza el componente de identificación para escanear el
// código y compara el resultado en el servidor con la firma guardada.
(function () {
  "use strict";

  const dialogo = document.getElementById("dialogo-verificar-documento");
  if (!dialogo) return;
  const resumen = document.getElementById("verificar-resumen");
  const contenedor = document.getElementById("verificar-id");
  const resultado = document.getElementById("verificar-resultado");
  const cerrarArriba = document.getElementById("verificar-cerrar");
  const cerrarAbajo = document.getElementById("verificar-cerrar-abajo");
  const textarea = document.getElementById("verificar-contenido");
  const compararTexto = document.getElementById("verificar-comparar-texto");
  const ETIQUETAS_METODO = {
    pdf417: "código de la cédula",
    qr: "QR (evidencia)",
    mrz: "franja del documento",
    manual: "digitado a mano",
  };

  let uuidActual = null;
  let uuidVerificado = null;
  let tipoStored = "CC";
  let abridor = null;
  let huboVerificacion = false;
  let capturadorUsbCotejo = null;

  function leerRespuesta(r) {
    if (typeof window.leerJson === "function") return window.leerJson(r);
    return r.json().catch(() => ({}));
  }

  function mensajeError(j) {
    if (j && typeof j.detail === "string") return j.detail;
    if (j && Array.isArray(j.detail) && j.detail.length && j.detail[0] && j.detail[0].msg) return j.detail[0].msg;
    return "No se pudo verificar el documento";
  }

  function mostrarResultado(clase, texto) {
    resultado.className = "alert" + (clase ? " " + clase : "");
    resultado.textContent = texto || "";
    resultado.hidden = !texto;
  }

  function limpiarEstadoComponente() {
    if (window.Identificacion && typeof Identificacion.fijarEstado === "function") {
      Identificacion.fijarEstado(contenedor, "", "");
    }
  }

  function limpiar() {
    if (capturadorUsbCotejo) capturadorUsbCotejo.pausar();
    if (window.Identificacion) Identificacion.destruir(contenedor);
    contenedor.replaceChildren();
    if (textarea) textarea.value = "";
    resultado.hidden = true;
    resultado.textContent = "";
    uuidVerificado = null;
    uuidActual = null;
  }

  function etiquetaTipoCorta(tipo) {
    if (tipo === "CE") return "C.E.";
    if (tipo === "PAS") return "Pasaporte";
    return "C.C.";
  }

  function textoResultado(j) {
    let texto = j.mensaje || (j.coincide
      ? "El código escaneado coincide con la evidencia de la entrega."
      : "El código escaneado NO coincide con la evidencia de la entrega.");
    if (!j.coincide && j.verificable !== false) {
      const partes = [];
      if (j.numero) partes.push(etiquetaTipoCorta(j.tipo) + " " + j.numero);
      if (j.nombre_completo) partes.push(j.nombre_completo);
      if (partes.length) texto += " Documento presentado: " + partes.join(" · ") + ".";
    }
    return texto;
  }

  async function comparar(uuid, tipo, contenido) {
    const valor = String(contenido || "");
    if (!valor.trim()) {
      limpiarEstadoComponente();
      mostrarResultado("error", "No se recibió el contenido del documento.");
      return;
    }
    mostrarResultado("alerta", "Comparando con la evidencia…");
    let r;
    let j;
    try {
      r = await fetch("/api/packages/" + encodeURIComponent(uuid) + "/verificar-documento", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tipo: tipoStored || tipo, contenido: valor }),
      });
      j = await leerRespuesta(r);
    } catch (err) {
      console.error("cotejar documento:", err);
      if (!dialogo.open) return;
      limpiarEstadoComponente();
      mostrarResultado("error", "No se pudo cotejar el documento. Revisa tu conexión e inténtalo de nuevo.");
      return;
    }
    if (!dialogo.open) return;
    limpiarEstadoComponente();
    if (!r.ok || !j.ok) {
      mostrarResultado("error", mensajeError(j));
      return;
    }
    huboVerificacion = true;
    uuidVerificado = uuid;
    if (j.verificable === false) {
      mostrarResultado("alerta", j.mensaje || "Esta entrega no tiene firma de código para cotejar de nuevo.");
    } else if (j.coincide) {
      mostrarResultado("ok", textoResultado(j));
    } else {
      mostrarResultado("error", textoResultado(j));
    }
    const numeroInput = contenedor.querySelector("[data-id-numero]");
    if (numeroInput && j.numero) numeroInput.value = j.numero;
  }

  function abrir(btn) {
    if (!window.Identificacion) {
      alert("No se pudo cargar el escáner de documentos. Recarga la página e inténtalo de nuevo.");
      return;
    }
    limpiar();
    huboVerificacion = false;
    abridor = btn;
    uuidActual = btn.dataset.verificarDocumento || "";
    tipoStored = (btn.dataset.tipo || "CC").toUpperCase();
    const documento = btn.dataset.documento || "documento registrado";
    const metodo = btn.dataset.metodo || "";
    const contexto = (btn.dataset.contexto || "").trim();
    resumen.textContent = (contexto ? contexto + ". " : "") +
      "Evidencia de la entrega: " + documento +
      (metodo ? " · " + (ETIQUETAS_METODO[metodo] || metodo) : "") +
      ". Se compara el documento presentado con esa evidencia; no valida la identidad ni consulta a la Registraduría o Migración.";
    if (!dialogo.open) dialogo.showModal();
    if (capturadorUsbCotejo) {
      capturadorUsbCotejo.reanudar();
      if (typeof capturadorUsbCotejo.reiniciarDedupe === "function") capturadorUsbCotejo.reiniciarDedupe();
    }
    Identificacion.montar(contenedor, {
      campos: {
        numero: "verificar_numero",
        tipo: "verificar_tipo",
        metodo: "verificar_metodo",
        firma: "verificar_firma",
      },
      etiqueta: "Documento presentado para comparar",
      obligatorio: true,
      conEscaneo: true,
      numeroId: "verificar-numero",
      ayuda: "Escanea el documento de quien reclamó. La app analiza el código y lo compara con la evidencia guardada; puedes usar la cámara o un lector 2D con el foco en el campo Número leído.",
      ayudaEscanear: "Escanear documento",
      modoVerificacion: true,
      alCapturar: (captura) => comparar(uuidActual, tipoStored, captura.contenido),
    });
    Identificacion.establecer(contenedor, { tipo: tipoStored, numero: "", metodo: "", firma: "" });
    requestAnimationFrame(() => {
      const numero = document.getElementById("verificar-numero");
      if (numero && dialogo.open) numero.focus({ preventScroll: true });
    });
  }

  function cerrar() {
    if (dialogo.open) dialogo.close();
  }

  document.addEventListener("click", (event) => {
    const btn = event.target.closest && event.target.closest("[data-verificar-documento]");
    if (!btn) return;
    event.preventDefault();
    abrir(btn);
  });

  cerrarArriba.addEventListener("click", cerrar);
  cerrarAbajo.addEventListener("click", cerrar);
  compararTexto.addEventListener("click", () => {
    comparar(uuidActual, tipoStored, textarea ? textarea.value : "");
  });

  dialogo.addEventListener("close", () => {
    const verificado = huboVerificacion;
    const uuid = uuidVerificado;
    limpiar();
    if (verificado) {
      try {
        if (uuid && typeof recordarDestino === "function" && typeof selectorAtributo === "function") {
          recordarDestino("tr" + selectorAtributo("data-paquete-fila", uuid));
        }
      } catch (err) {
        console.error("recordar fila tras cotejar:", err);
      }
      location.reload();
      return;
    }
    if (abridor && abridor.isConnected) requestAnimationFrame(() => abridor.focus({ preventScroll: true }));
    abridor = null;
  });

  // En páginas sin el lector USB de portería (p. ej. administración), el
  // diálogo de cotejo instala su propio capturador para aceptar la ráfaga del
  // lector 2D cuando el foco está en Número.
  function instalarLectorUsb() {
    if (!window.LectorUSB || document.querySelector("[data-destino-lector]")) return;
    try {
      capturadorUsbCotejo = LectorUSB.crearCapturador({
        alEscanear: (texto) => {
          if (!dialogo.open) return;
          const limpio = String(texto || "").trim();
          if (limpio && window.Identificacion) Identificacion.recibirLectura(limpio);
        },
      });
      capturadorUsbCotejo.pausar();
    } catch (err) {
      console.error("iniciar lector USB de cotejo:", err);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", instalarLectorUsb, { once: true });
  } else {
    instalarLectorUsb();
  }
})();
