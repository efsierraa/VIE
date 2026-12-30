// Diálogo para volver a verificar el documento de quien reclamó un paquete de
// no registrado. Reutiliza el componente de identificación para escanear el
// código y compara el resultado en el servidor con la firma guardada.
(function () {
  "use strict";

  const dialogo = document.getElementById("dialogo-verificar-documento");
  const resumen = document.getElementById("verificar-resumen");
  const contenedor = document.getElementById("verificar-id");
  const resultado = document.getElementById("verificar-resultado");
  const cerrarArriba = document.getElementById("verificar-cerrar");
  const cerrarAbajo = document.getElementById("verificar-cerrar-abajo");
  const textarea = document.getElementById("verificar-contenido");
  const compararTexto = document.getElementById("verificar-comparar-texto");
  if (
    !dialogo ||
    !resumen ||
    !contenedor ||
    !resultado ||
    !cerrarArriba ||
    !cerrarAbajo ||
    !textarea ||
    !compararTexto
  ) {
    return;
  }
  const TIPO_GENERICO_PERFIL = "DOC";
  const CLAVES_METODO_FALLBACK = {
    manual: "doc.metodo.manual",
    pdf417: "doc.metodo.pdf417",
    qr: "doc.metodo.qr",
    mrz: "doc.metodo.mrz",
    foto: "doc.metodo.foto",
  };

  function etiquetaMetodo(metodo) {
    const clave = String(metodo || "")
      .trim()
      .toLowerCase();
    if (typeof window.etiquetaMetodoDePagina === "function") {
      const etiqueta = window.etiquetaMetodoDePagina(clave);
      if (typeof etiqueta === "string" && etiqueta.trim()) return etiqueta;
    }
    if (
      window.Identificacion &&
      typeof window.Identificacion.etiquetaMetodo === "function"
    ) {
      const etiqueta = window.Identificacion.etiquetaMetodo(clave);
      if (etiqueta) return etiqueta;
    }
    const claveCatalogo = CLAVES_METODO_FALLBACK[clave];
    return claveCatalogo
      ? window.tSeguro(claveCatalogo)
      : window.tSeguro("doc.metodo.no_reconocido");
  }

  let uuidActual = null;
  let uuidVerificado = null;
  let tipoStored = "";
  let abridor = null;
  let huboVerificacion = false;
  let capturadorUsbCotejo = null;
  let tokenComparacion = 0;
  let seccionOrigen = "";

  function leerRespuesta(r) {
    if (typeof window.leerJson === "function") return window.leerJson(r);
    return r.json().catch(() => ({}));
  }

  function mensajeError(j) {
    if (j && typeof j.detail === "string") return j.detail;
    if (
      j &&
      Array.isArray(j.detail) &&
      j.detail.length &&
      j.detail[0] &&
      j.detail[0].msg
    )
      return j.detail[0].msg;
    return window.tSeguro("js.verif.error_generico");
  }

  function mostrarResultado(clase, texto) {
    resultado.className = "alert" + (clase ? " " + clase : "");
    resultado.textContent = texto || "";
    resultado.hidden = !texto;
  }

  function normalizarTexto(texto, maximo) {
    return window.recortarTexto(
      String(texto || "")
        .replace(/\s+/g, " ")
        .trim(),
      maximo,
    );
  }

  function limpiarEstadoComponente() {
    if (
      window.Identificacion &&
      typeof Identificacion.fijarEstado === "function"
    ) {
      Identificacion.fijarEstado(contenedor, "", "");
    }
  }

  function limpiar() {
    tokenComparacion += 1;
    if (capturadorUsbCotejo) capturadorUsbCotejo.pausar();
    if (window.Identificacion) Identificacion.destruir(contenedor);
    contenedor.replaceChildren();
    if (textarea) textarea.value = "";
    if (compararTexto) compararTexto.disabled = false;
    resultado.hidden = true;
    resultado.textContent = "";
    uuidVerificado = null;
    uuidActual = null;
    abridor = null;
  }

  function etiquetaTipoCorta(tipo) {
    const generico = window.tSeguro("doc.documento_generico");
    if (
      window.Identificacion &&
      typeof window.Identificacion.etiquetaTipoCorta === "function"
    ) {
      const etiqueta = window.Identificacion.etiquetaTipoCorta(tipo, dialogo);
      if (etiqueta) return etiqueta;
    }
    if (
      window.Identificacion &&
      typeof window.Identificacion.etiquetaTipo === "function"
    ) {
      const etiqueta = window.Identificacion.etiquetaTipo(tipo, dialogo);
      if (etiqueta) return etiqueta;
    }
    if (typeof window.etiquetaTipoDePagina === "function") {
      const etiqueta = window.etiquetaTipoDePagina(tipo);
      if (etiqueta) return etiqueta;
    }
    return generico;
  }

  function textoResultado(j) {
    let texto =
      j.mensaje ||
      (j.coincide
        ? window.tSeguro("js.verif.coincide")
        : window.tSeguro("js.verif.no_coincide"));
    if (!j.coincide && j.verificable !== false) {
      const partes = [];
      if (j.numero) {
        const etiqueta = etiquetaTipoCorta(j.tipo);
        partes.push((etiqueta ? etiqueta + " " : "") + j.numero);
      }
      if (j.nombre_completo) partes.push(j.nombre_completo);
      if (partes.length)
        texto += window.tSeguro("js.verif.documento_presentado", {
          partes: partes.join(" · "),
        });
    }
    return texto;
  }

  async function comparar(uuid, contenido, numero = "") {
    const valor = String(contenido || "");
    const token = ++tokenComparacion;
    if (!dialogo.open || uuid !== uuidActual) return;
    if (compararTexto) compararTexto.disabled = true;
    if (!valor.trim()) {
      if (compararTexto) compararTexto.disabled = false;
      limpiarEstadoComponente();
      mostrarResultado("error", window.tSeguro("js.verif.sin_contenido"));
      return;
    }
    const minimoLectura =
      (window.Identificacion && window.Identificacion.minimoLecturaDocumento) ||
      16;
    if (valor.trim().length < minimoLectura) {
      if (compararTexto) compararTexto.disabled = false;
      limpiarEstadoComponente();
      mostrarResultado("error", window.tSeguro("js.verif.lectura_corta"));
      return;
    }
    mostrarResultado("alerta", window.tSeguro("js.verif.comparando"));
    let r;
    let j;
    try {
      r = await fetch(
        "/api/packages/" + encodeURIComponent(uuid) + "/verificar-documento",
        {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            ...(tipoStored ? { tipo: tipoStored } : {}),
            contenido: valor,
            numero: String(numero || ""),
          }),
        },
      );
      j = await leerRespuesta(r);
    } catch (err) {
      console.error("cotejar documento:", err);
      if (!dialogo.open || token !== tokenComparacion || uuid !== uuidActual)
        return;
      if (compararTexto) compararTexto.disabled = false;
      limpiarEstadoComponente();
      mostrarResultado("error", window.tSeguro("js.verif.no_cotejar_red"));
      return;
    }
    if (!dialogo.open || token !== tokenComparacion || uuid !== uuidActual)
      return;
    if (compararTexto) compararTexto.disabled = false;
    limpiarEstadoComponente();
    if (!r.ok || !j.ok) {
      mostrarResultado("error", mensajeError(j));
      return;
    }
    if (j.verificable === false) {
      mostrarResultado(
        "alerta",
        j.mensaje || window.tSeguro("js.verif.sin_firma"),
      );
    } else if (j.requiere_numero) {
      mostrarResultado(
        "alerta",
        j.mensaje || window.tSeguro("js.verif.requiere_numero"),
      );
      const numero = contenedor.querySelector("[data-id-numero]");
      if (numero) numero.focus({ preventScroll: true });
    } else {
      huboVerificacion = true;
      uuidVerificado = uuid;
      if (j.coincide) {
        mostrarResultado("ok", textoResultado(j));
      } else {
        mostrarResultado("error", textoResultado(j));
      }
    }
    const numeroInput = contenedor.querySelector("[data-id-numero]");
    if (numeroInput && j.numero) numeroInput.value = j.numero;
  }

  function abrir(btn) {
    if (!window.Identificacion) {
      alert(window.tSeguro("js.verif.no_cargar_escaner"));
      return;
    }
    const uuid = btn.dataset.verificarDocumento || "";
    if (!uuid) {
      alert(window.tSeguro("js.verif.no_identificar"));
      return;
    }
    const perfil =
      window.Identificacion &&
      typeof window.Identificacion.perfil === "function"
        ? window.Identificacion.perfil(dialogo)
        : null;
    const tipoDefecto =
      window.Identificacion &&
      typeof window.Identificacion.tipoPorDefecto === "function"
        ? window.Identificacion.tipoPorDefecto(dialogo)
        : "";
    const tipoPerfil = String(tipoDefecto || "")
      .trim()
      .toUpperCase();
    const tipoCandidato = String(
      btn.dataset.tipo ||
        (tipoPerfil && tipoPerfil !== TIPO_GENERICO_PERFIL ? tipoPerfil : ""),
    )
      .trim()
      .toUpperCase();
    limpiar();
    huboVerificacion = false;
    abridor = btn;
    seccionOrigen = btn.closest("section[id]")
      ? btn.closest("section[id]").id
      : "";
    uuidActual = uuid;
    tipoStored = tipoCandidato;
    const documento =
      normalizarTexto(btn.dataset.documento, 160) ||
      window.tSeguro("js.verif.documento_registrado");
    const metodo = btn.dataset.metodo || "";
    const contexto = normalizarTexto(btn.dataset.contexto, 300);
    const autoridad =
      normalizarTexto(dialogo.dataset ? dialogo.dataset.autoridad : "", 120) ||
      (perfil && perfil.autoridad_documento) ||
      window.tSeguro("js.verif.autoridad_generica");
    const detallesPegado = dialogo.querySelector(".verificar-texto");
    if (detallesPegado)
      detallesPegado.open = Boolean(
        metodo && metodo !== "manual" && metodo !== "foto",
      );
    const claveResumen = metodo
      ? "js.verif.resumen_con_metodo"
      : "js.verif.resumen";
    const parametrosResumen = metodo
      ? { documento, metodo: etiquetaMetodo(metodo) }
      : { documento };
    resumen.textContent =
      (contexto ? contexto + ". " : "") +
      window.tSeguro(claveResumen, { ...parametrosResumen, autoridad });
    if (!dialogo.open) dialogo.showModal();
    if (capturadorUsbCotejo) {
      capturadorUsbCotejo.reanudar();
      if (typeof capturadorUsbCotejo.reiniciarDedupe === "function")
        capturadorUsbCotejo.reiniciarDedupe();
    }
    Identificacion.montar(contenedor, {
      campos: {
        numero: "verificar_numero",
        tipo: "verificar_tipo",
        metodo: "verificar_metodo",
        firma: "verificar_firma",
      },
      etiqueta: window.tSeguro("js.verif.etiqueta"),
      obligatorio: true,
      conEscaneo: true,
      numeroId: "verificar-numero",
      ayuda: window.tSeguro("js.verif.ayuda"),
      ayudaEscanear: window.tSeguro("js.verif.ayuda_escanear"),
      modoVerificacion: true,
      conFoto: false,
      alCapturar: (captura) => {
        comparar(uuidActual, captura.contenido, captura.numero).catch((err) => {
          console.error("cotejar captura:", err);
          if (!dialogo.open) return;
          tokenComparacion += 1;
          if (compararTexto) compararTexto.disabled = false;
          mostrarResultado("error", window.tSeguro("js.verif.no_cotejar_red"));
        });
      },
      alIniciarCaptura: () => {
        if (!dialogo.open) return;
        tokenComparacion += 1;
        if (compararTexto) compararTexto.disabled = true;
        mostrarResultado("alerta", window.tSeguro("js.verif.analizando"));
      },
      alErrorLectura: (mensaje) => {
        if (!dialogo.open) return;
        tokenComparacion += 1;
        if (compararTexto) compararTexto.disabled = false;
        mostrarResultado(
          "error",
          window.tSeguro("js.verif.lectura_error", {
            mensaje: mensaje || window.tSeguro("js.verif.no_leer_codigo"),
          }),
        );
      },
    });
    Identificacion.establecer(contenedor, {
      tipo: tipoStored,
      numero: "",
      metodo: "",
      firma: "",
    });
    requestAnimationFrame(() => {
      const numero = document.getElementById("verificar-numero");
      if (numero && dialogo.open) numero.focus({ preventScroll: true });
    });
  }

  function cerrar() {
    if (dialogo.open) dialogo.close();
  }

  document.addEventListener("click", (event) => {
    const btn =
      event.target.closest &&
      event.target.closest("[data-verificar-documento]");
    if (!btn) return;
    event.preventDefault();
    abrir(btn);
  });

  cerrarArriba.addEventListener("click", cerrar);
  cerrarAbajo.addEventListener("click", cerrar);
  compararTexto.addEventListener("click", () => {
    comparar(uuidActual, textarea ? textarea.value : "");
  });

  dialogo.addEventListener("close", () => {
    const verificado = huboVerificacion;
    const uuid = uuidVerificado;
    const volverA = abridor;
    const seccion = seccionOrigen;
    limpiar();
    if (verificado) {
      try {
        if (
          uuid &&
          typeof window.recordarDestino === "function" &&
          typeof window.selectorAtributo === "function"
        ) {
          const fila =
            "tr" + window.selectorAtributo("data-paquete-fila", uuid);
          window.recordarDestino(
            seccion ? "#" + seccion + " " + fila : fila,
            "main",
          );
        }
      } catch (err) {
        console.error("recordar fila tras cotejar:", err);
      }
      location.reload();
      return;
    }
    if (volverA && volverA.isConnected) {
      requestAnimationFrame(() => volverA.focus({ preventScroll: true }));
    }
  });

  // En páginas sin el lector USB de portería (p. ej. administración), el
  // diálogo de cotejo instala su propio capturador para aceptar la ráfaga del
  // lector 2D cuando el foco está en Número.
  function instalarLectorUsb() {
    if (!window.LectorUSB || LectorUSB.tieneCapturador(document)) return;
    try {
      capturadorUsbCotejo = LectorUSB.crearCapturador({
        alEscanear: (texto) => {
          if (!dialogo.open) return;
          const limpio = String(texto || "").trim();
          if (limpio && window.Identificacion)
            Identificacion.recibirLectura(limpio);
        },
      });
      if (capturadorUsbCotejo) {
        capturadorUsbCotejo.pausar();
        window.addEventListener(
          "pagehide",
          () => {
            if (capturadorUsbCotejo) capturadorUsbCotejo.destruir();
            capturadorUsbCotejo = null;
          },
          { once: true },
        );
      }
    } catch (err) {
      console.error("iniciar lector USB de cotejo:", err);
    }
  }

  if (document.readyState === "complete") {
    instalarLectorUsb();
  } else {
    document.addEventListener("DOMContentLoaded", instalarLectorUsb, {
      once: true,
    });
  }
})();
