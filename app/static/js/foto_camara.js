// Tomar foto desde el formulario: en escritorio abre un diálogo modal con
// vista previa de cámara (getUserMedia) y entrega un File JPEG del cuadro
// capturado al procesamiento de cada pantalla; en móvil conserva el input con
// capture y dispara su click() de forma síncrona dentro del mismo gesto.
(function () {
  "use strict";

  if (typeof window === "undefined") return;

  if (window.FotoCamara && typeof window.FotoCamara.activar === "function")
    return;

  function texto(clave) {
    if (typeof window.tSeguro === "function") return window.tSeguro(clave);
    if (typeof window.t === "function") return window.t(clave);
    return clave;
  }

  const CLAVE_CAMARA = "vie_camara_id";

  // Fallback local si falta camara_dispositivo.js; ver camara_dispositivo.js.
  function leerCamaraGuardada() {
    const modulo = window.CamaraDispositivo;
    if (modulo && typeof modulo.leerCamaraGuardada === "function") {
      return modulo.leerCamaraGuardada();
    }
    try {
      return localStorage.getItem(CLAVE_CAMARA) || "";
    } catch (err) {
      return "";
    }
  }

  function restriccionesVideoCamara(
    opciones = {},
    usarAutomatica = false,
    idCamara = null,
  ) {
    const modulo = window.CamaraDispositivo;
    if (modulo && typeof modulo.restriccionesVideoCamara === "function") {
      return modulo.restriccionesVideoCamara(
        opciones,
        usarAutomatica,
        idCamara,
      );
    }
    const id = usarAutomatica
      ? ""
      : idCamara === null || idCamara === undefined
        ? leerCamaraGuardada()
        : idCamara;
    if (id) return { ...opciones, deviceId: { exact: String(id) } };
    if (opciones && opciones.facingMode !== undefined) return { ...opciones };
    return { ...opciones, facingMode: { ideal: "environment" } };
  }

  function esErrorCamaraNoDisponible(err) {
    const modulo = window.CamaraDispositivo;
    if (modulo && typeof modulo.esErrorCamaraNoDisponible === "function") {
      return modulo.esErrorCamaraNoDisponible(err);
    }
    const nombre = err && err.name ? String(err.name) : "";
    if (nombre) {
      return nombre === "OverconstrainedError" || nombre === "NotFoundError";
    }
    const mensaje = String(err && err.message ? err.message : err || "");
    return (
      mensaje.includes("OverconstrainedError") ||
      mensaje.includes("NotFoundError")
    );
  }

  // Coarse, none o sin matchMedia usan la cámara nativa del input; solo un
  // puntero fino abre el diálogo con getUserMedia.
  function usarCamaraNativa() {
    if (typeof window.matchMedia !== "function") return true;
    try {
      const coarse = window.matchMedia("(pointer: coarse)").matches;
      const fine = window.matchMedia("(pointer: fine)").matches;
      return coarse || !fine;
    } catch (err) {
      return true;
    }
  }

  const estado = {
    dialogo: null,
    abierto: false,
    disparador: null,
    opciones: null,
    stream: null,
    generacion: 0,
    aperturaEnCurso: false,
    cancelarVista: null,
  };

  function crearNodo(etiqueta, atributos, contenido) {
    const nodo = document.createElement(etiqueta);
    if (atributos) {
      for (const nombre of Object.keys(atributos)) {
        const valor = atributos[nombre];
        if (valor === null || valor === undefined || valor === false) continue;
        if (nombre === "class") nodo.className = valor;
        else if (nombre === "hidden") nodo.hidden = Boolean(valor);
        else if (nombre === "disabled") nodo.disabled = Boolean(valor);
        else nodo.setAttribute(nombre, String(valor));
      }
    }
    if (contenido !== null && contenido !== undefined)
      nodo.textContent = contenido;
    return nodo;
  }

  function detenerStream(stream) {
    if (!stream || typeof stream.getTracks !== "function") return;
    let pistas;
    try {
      pistas = stream.getTracks();
    } catch (err) {
      console.error("leer pistas de cámara para foto:", err);
      return;
    }
    for (const pista of pistas) {
      try {
        pista.stop();
      } catch (err) {
        console.error("detener pista de cámara para foto:", err);
      }
    }
  }

  function detenerPistas() {
    if (typeof estado.cancelarVista === "function") {
      const cancelar = estado.cancelarVista;
      estado.cancelarVista = null;
      cancelar();
    }
    const stream = estado.stream;
    estado.stream = null;
    detenerStream(stream);
    const video = estado.dialogo
      ? estado.dialogo.querySelector(".foto-camara-video")
      : null;
    if (video) {
      try {
        video.pause();
      } catch (err) {
        // La vista previa pudo no haber empezado a reproducir.
      }
      video.srcObject = null;
    }
  }

  function botonDialogo(selector) {
    return estado.dialogo ? estado.dialogo.querySelector(selector) : null;
  }

  function ocultarEstado() {
    const salida = botonDialogo(".foto-camara-estado");
    if (!salida) return;
    salida.hidden = true;
    salida.textContent = "";
  }

  function mostrarEstado(clave) {
    const salida = botonDialogo(".foto-camara-estado");
    if (!salida) return;
    salida.textContent = texto(clave);
    salida.hidden = false;
  }

  function limpiarAviso() {
    const caja = botonDialogo(".foto-camara-aviso");
    if (!caja) return;
    caja.hidden = true;
    caja.textContent = "";
  }

  function mostrarAviso(clave) {
    limpiarError();
    ocultarEstado();
    const caja = botonDialogo(".foto-camara-aviso");
    if (!caja) return;
    caja.textContent = texto(clave);
    caja.hidden = false;
  }

  function mostrarError(clave, { detener = true } = {}) {
    if (detener) detenerPistas();
    ocultarEstado();
    limpiarAviso();
    const caja = botonDialogo(".foto-camara-error");
    if (caja) {
      caja.textContent = texto(clave);
      caja.hidden = false;
    }
  }

  function limpiarError() {
    const caja = botonDialogo(".foto-camara-error");
    if (!caja) return;
    caja.hidden = true;
    caja.textContent = "";
  }

  function mensajeErrorCamara(err) {
    const nombre = err && err.name ? String(err.name) : "";
    if (nombre === "NotAllowedError" || nombre === "PermissionDeniedError") {
      return "js.foto_camara.permiso_denegado";
    }
    if (
      nombre === "NotFoundError" ||
      nombre === "DevicesNotFoundError" ||
      nombre === "OverconstrainedError"
    ) {
      return "js.foto_camara.sin_camara";
    }
    if (
      nombre === "NotReadableError" ||
      nombre === "TrackStartError" ||
      nombre === "AbortError"
    ) {
      return "js.foto_camara.camara_ocupada";
    }
    if (nombre === "SecurityError") return "js.foto_camara.sin_api";
    return "js.foto_camara.error_abrir";
  }

  function crearDialogo() {
    const dialogo = crearNodo("dialog", {
      class: "dialogo-camara dialogo-foto-camara",
      "aria-labelledby": "foto-camara-titulo",
      "aria-describedby": "foto-camara-ayuda",
    });
    const cabecera = crearNodo("div", { class: "dialogo-camara-cabecera" });
    const titulo = crearNodo(
      "h2",
      { id: "foto-camara-titulo" },
      texto("js.foto_camara.titulo_generico"),
    );
    const cerrar = crearNodo(
      "button",
      {
        type: "button",
        class: "cerrar-tarjeta foto-camara-cerrar",
        "aria-label": texto("js.foto_camara.cerrar"),
      },
      "✕",
    );
    cabecera.append(titulo, cerrar);

    const ayuda = crearNodo(
      "p",
      { id: "foto-camara-ayuda", class: "hint" },
      texto("js.foto_camara.ayuda"),
    );

    const marco = crearNodo("div", { class: "foto-camara-marco" });
    const video = crearNodo("video", {
      class: "foto-camara-video",
      playsinline: "",
      autoplay: "",
      muted: "",
      "aria-label": texto("js.foto_camara.video_etiqueta"),
    });
    video.muted = true;
    video.playsInline = true;
    const salida = crearNodo("p", {
      class: "foto-camara-estado hint",
      role: "status",
      "aria-live": "polite",
      hidden: true,
    });
    marco.append(video, salida);

    const error = crearNodo("p", {
      class: "foto-camara-error alert error",
      role: "alert",
      hidden: true,
    });
    const aviso = crearNodo("p", {
      class: "foto-camara-aviso alert alerta",
      role: "status",
      "aria-live": "polite",
      hidden: true,
    });

    const acciones = crearNodo("div", { class: "row foto-camara-acciones" });
    const tomar = crearNodo(
      "button",
      {
        type: "button",
        class: "foto-camara-tomar",
        disabled: true,
      },
      texto("js.foto_camara.capturar"),
    );
    const archivo = crearNodo(
      "button",
      {
        type: "button",
        class: "secundario foto-camara-archivo",
      },
      texto("js.foto_camara.elegir_archivo"),
    );
    const cancelar = crearNodo(
      "button",
      {
        type: "button",
        class: "secundario foto-camara-cancelar",
      },
      texto("js.foto_camara.cancelar"),
    );
    acciones.append(tomar, archivo, cancelar);

    dialogo.append(cabecera, ayuda, marco, error, aviso, acciones);

    cerrar.addEventListener("click", () => cerrarDialogo());
    cancelar.addEventListener("click", () => cerrarDialogo());
    dialogo.addEventListener("cancel", (evento) => {
      evento.preventDefault();
      cerrarDialogo();
    });
    dialogo.addEventListener("close", () => {
      if (estado.abierto) cerrarDialogo();
    });
    tomar.addEventListener("click", capturar);
    archivo.addEventListener("click", elegirArchivo);
    dialogo.addEventListener("click", (evento) => {
      if (evento.target !== dialogo) return;
      const rect = dialogo.getBoundingClientRect();
      const fuera =
        evento.clientX < rect.left ||
        evento.clientX > rect.right ||
        evento.clientY < rect.top ||
        evento.clientY > rect.bottom;
      if (fuera) cerrarDialogo();
    });

    document.body.append(dialogo);
    estado.dialogo = dialogo;
    return dialogo;
  }

  function obtenerDialogo() {
    if (!estado.dialogo || !estado.dialogo.isConnected) {
      estado.dialogo = null;
      return crearDialogo();
    }
    return estado.dialogo;
  }

  function devolverFoco(disparador) {
    if (!disparador || typeof disparador.focus !== "function") return;
    if (disparador.isConnected === false) return;
    if (
      typeof disparador.getClientRects === "function" &&
      disparador.getClientRects().length === 0
    ) {
      return;
    }
    try {
      disparador.focus({ preventScroll: true });
    } catch (err) {
      disparador.focus();
    }
  }

  function cerrarDialogo({ devolverAlDisparador = true } = {}) {
    const disparador = estado.disparador;
    estado.generacion += 1;
    estado.abierto = false;
    estado.disparador = null;
    estado.opciones = null;
    detenerPistas();
    limpiarAviso();
    const dialogo = estado.dialogo;
    if (dialogo) {
      if (typeof dialogo.close === "function" && dialogo.open) {
        dialogo.close();
      } else if (typeof dialogo.removeAttribute === "function") {
        dialogo.removeAttribute("open");
      }
    }
    if (devolverAlDisparador) devolverFoco(disparador);
  }

  function elegirArchivo() {
    if (!estado.abierto || !estado.opciones) return;
    const entrada = estado.opciones.inputArchivo || estado.opciones.inputCamara;
    if (!entrada || typeof entrada.click !== "function") return;
    try {
      entrada.click();
    } catch (err) {
      console.error("abrir selector de foto:", err);
    } finally {
      cerrarDialogo();
    }
  }

  function capturar() {
    const generacion = estado.generacion;
    const opciones = estado.opciones;
    if (!estado.abierto || !opciones) return;
    const video = botonDialogo(".foto-camara-video");
    if (
      !video ||
      video.readyState < 2 ||
      !video.videoWidth ||
      !video.videoHeight
    ) {
      mostrarError("js.foto_camara.error_captura", { detener: false });
      return;
    }
    const lienzo = document.createElement("canvas");
    lienzo.width = video.videoWidth;
    lienzo.height = video.videoHeight;
    const contexto = lienzo.getContext("2d");
    if (!contexto) {
      mostrarError("js.foto_camara.error_captura", { detener: false });
      return;
    }
    contexto.drawImage(video, 0, 0, lienzo.width, lienzo.height);
    const nombre = "foto-" + Date.now() + ".jpg";
    const alCodificar = (blob) => {
      if (!estado.abierto || generacion !== estado.generacion) return;
      if (!blob) {
        mostrarError("js.foto_camara.error_captura", { detener: false });
        return;
      }
      const archivo = new File([blob], nombre, {
        type: "image/jpeg",
        lastModified: Date.now(),
      });
      cerrarDialogo();
      if (typeof opciones.alCapturar === "function") {
        try {
          const resultado = opciones.alCapturar(archivo);
          if (resultado && typeof resultado.catch === "function") {
            resultado.catch((err) =>
              console.error("procesar foto capturada:", err),
            );
          }
        } catch (err) {
          console.error("procesar foto capturada:", err);
        }
      }
    };
    if (typeof lienzo.toBlob !== "function") {
      mostrarError("js.foto_camara.error_captura", { detener: false });
      return;
    }
    try {
      lienzo.toBlob(alCodificar, "image/jpeg", 0.9);
    } catch (err) {
      mostrarError("js.foto_camara.error_captura", { detener: false });
    }
  }

  function esperarVideoListo(video) {
    if (video.readyState >= 2) return Promise.resolve(true);
    return new Promise((resolve) => {
      let terminado = false;
      let temporizador = null;
      const terminar = (listo) => {
        if (terminado) return;
        terminado = true;
        if (temporizador !== null) {
          clearTimeout(temporizador);
          temporizador = null;
        }
        video.removeEventListener("loadeddata", alCargar);
        video.removeEventListener("error", alFallar);
        if (estado.cancelarVista === cancelar) estado.cancelarVista = null;
        resolve(listo);
      };
      const alCargar = () => terminar(true);
      const alFallar = () => terminar(false);
      const cancelar = () => terminar(false);
      estado.cancelarVista = cancelar;
      video.addEventListener("loadeddata", alCargar);
      video.addEventListener("error", alFallar);
      temporizador = setTimeout(() => terminar(false), 8000);
      if (video.readyState >= 2) terminar(true);
    });
  }

  async function iniciarCamara(generacion) {
    limpiarAviso();
    const media = navigator && navigator.mediaDevices;
    if (
      !media ||
      typeof media.getUserMedia !== "function" ||
      window.isSecureContext === false
    ) {
      mostrarError("js.foto_camara.sin_api");
      return;
    }
    const id = leerCamaraGuardada();
    let stream;
    let respaldo = false;
    try {
      stream = await media.getUserMedia({
        video: restriccionesVideoCamara({}, false, id),
        audio: false,
      });
    } catch (err) {
      if (generacion !== estado.generacion || !estado.abierto) return;
      if (!id || !esErrorCamaraNoDisponible(err)) {
        mostrarError(mensajeErrorCamara(err));
        return;
      }
      try {
        stream = await media.getUserMedia({
          video: restriccionesVideoCamara({}, true, id),
          audio: false,
        });
        respaldo = true;
      } catch (err2) {
        if (generacion !== estado.generacion || !estado.abierto) return;
        mostrarError(mensajeErrorCamara(err2));
        return;
      }
    }
    if (generacion !== estado.generacion || !estado.abierto) {
      detenerStream(stream);
      return;
    }
    estado.stream = stream;
    const video = botonDialogo(".foto-camara-video");
    if (!video) {
      mostrarError("js.foto_camara.error_abrir");
      return;
    }
    video.srcObject = stream;
    try {
      await video.play();
    } catch (err) {
      if (
        generacion !== estado.generacion ||
        !estado.abierto ||
        estado.stream !== stream
      ) {
        detenerStream(stream);
        return;
      }
      mostrarError("js.foto_camara.error_abrir");
      return;
    }
    if (
      generacion !== estado.generacion ||
      !estado.abierto ||
      estado.stream !== stream
    ) {
      detenerStream(stream);
      return;
    }
    const vistaLista = await esperarVideoListo(video);
    if (
      generacion !== estado.generacion ||
      !estado.abierto ||
      estado.stream !== stream
    )
      return;
    if (!vistaLista) {
      mostrarError("js.foto_camara.error_abrir");
      return;
    }
    const pista =
      typeof stream.getVideoTracks === "function"
        ? stream.getVideoTracks()[0]
        : null;
    if (!pista || pista.readyState === "ended") {
      mostrarError("js.foto_camara.sin_camara");
      return;
    }
    pista.addEventListener(
      "ended",
      () => {
        if (generacion !== estado.generacion || !estado.abierto) return;
        mostrarError("js.foto_camara.camara_detenida");
      },
      { once: true },
    );
    if (respaldo) mostrarAviso("js.foto_camara.camara_automatica_aviso");
    else mostrarEstado("js.foto_camara.estado_lista");
    const tomar = botonDialogo(".foto-camara-tomar");
    if (tomar) tomar.disabled = false;
    const cancelar = botonDialogo(".foto-camara-cancelar");
    if (tomar && cancelar && document.activeElement === cancelar) {
      try {
        tomar.focus({ preventScroll: true });
      } catch (err) {
        tomar.focus();
      }
    }
  }

  function textoDe(opcion, respaldo) {
    const valor = typeof opcion === "function" ? opcion() : opcion;
    const limpio =
      valor === null || valor === undefined ? "" : String(valor).trim();
    return limpio || respaldo;
  }

  function abrirDialogo(opciones, disparador) {
    if (estado.abierto) return;
    const dialogo = obtenerDialogo();
    if (!dialogo) return;
    const generacion = ++estado.generacion;
    estado.abierto = true;
    estado.disparador = disparador;
    estado.opciones = opciones;
    const titulo = dialogo.querySelector("#foto-camara-titulo");
    if (titulo) {
      titulo.textContent = textoDe(
        opciones.titulo,
        texto("js.foto_camara.titulo_generico"),
      );
    }
    const ayuda = dialogo.querySelector("#foto-camara-ayuda");
    if (ayuda) {
      ayuda.textContent = textoDe(
        opciones.ayuda,
        texto("js.foto_camara.ayuda"),
      );
    }
    limpiarError();
    limpiarAviso();
    const video = botonDialogo(".foto-camara-video");
    if (video) video.srcObject = null;
    const tomar = botonDialogo(".foto-camara-tomar");
    if (tomar) tomar.disabled = true;
    mostrarEstado("js.foto_camara.estado_permiso");
    try {
      if (dialogo.open) {
        if (typeof dialogo.close === "function") dialogo.close();
        else dialogo.removeAttribute("open");
      }
      if (typeof dialogo.showModal === "function") dialogo.showModal();
      else dialogo.setAttribute("open", "");
    } catch (err) {
      console.error("abrir diálogo de foto:", err);
      estado.abierto = false;
      estado.disparador = null;
      estado.opciones = null;
      estado.generacion += 1;
      detenerPistas();
      devolverFoco(disparador);
      if (typeof window.alert === "function")
        window.alert(texto("js.foto_camara.error_abrir"));
      return;
    }
    const cancelar = botonDialogo(".foto-camara-cancelar");
    if (cancelar && typeof cancelar.focus === "function") {
      try {
        cancelar.focus({ preventScroll: true });
      } catch (err) {
        cancelar.focus();
      }
    }
    void iniciarCamara(generacion).catch((err) => {
      console.error("iniciar cámara para foto:", err);
      if (estado.abierto && generacion === estado.generacion)
        mostrarError("js.foto_camara.error_abrir");
    });
  }

  async function abrirEnEscritorio(opciones, disparador) {
    if (estado.abierto || estado.aperturaEnCurso) return;
    estado.aperturaEnCurso = true;
    try {
      if (typeof opciones.detenerEscaner === "function") {
        let temporizador = null;
        try {
          const escanerDetenido = Promise.resolve(opciones.detenerEscaner());
          const vencido = {};
          const limite = new Promise((resolve) => {
            temporizador = setTimeout(() => resolve(vencido), 3000);
          });
          const resultado = await Promise.race([escanerDetenido, limite]);
          if (resultado === vencido) {
            console.error(
              "tiempo de espera agotado al cerrar escáner antes de la foto",
            );
          }
        } catch (err) {
          console.error("cerrar escáner antes de la foto:", err);
        } finally {
          if (temporizador !== null) {
            clearTimeout(temporizador);
            temporizador = null;
          }
        }
      }
      abrirDialogo(opciones, disparador);
    } finally {
      estado.aperturaEnCurso = false;
    }
  }

  function activar(opciones) {
    const boton = opciones && opciones.boton;
    const inputCamara = opciones && opciones.inputCamara;
    if (!boton || !inputCamara) return null;
    const inputArchivo = opciones.inputArchivo || inputCamara;
    const alCapturar = opciones.alCapturar;
    const detenerEscaner = opciones.detenerEscaner;
    const titulo = opciones.titulo;
    const ayuda = opciones.ayuda;

    const alHacerClic = () => {
      if (estado.abierto || boton.disabled) return;
      if (usarCamaraNativa()) {
        // En móvil la cámara nativa se abre primero y de forma síncrona; el
        // cierre del escáner ocurre después, dentro del mismo gesto. Quien
        // implementa `detenerEscaner` no debe tocar el input ni remontar el DOM
        // del disparador: solo detener cámaras.
        inputCamara.click();
        if (typeof detenerEscaner === "function") {
          try {
            const resultado = detenerEscaner();
            if (resultado && typeof resultado.catch === "function") {
              resultado.catch((err) =>
                console.error("cerrar escáner tras foto:", err),
              );
            }
          } catch (err) {
            console.error("cerrar escáner tras foto:", err);
          }
        }
        return;
      }
      void abrirEnEscritorio(
        {
          inputCamara,
          inputArchivo,
          alCapturar,
          detenerEscaner,
          titulo,
          ayuda,
        },
        boton,
      );
    };
    boton.addEventListener("click", alHacerClic);

    const alElegirArchivo = () => {
      if (estado.abierto && estado.disparador === boton) cerrarDialogo();
    };
    inputArchivo.addEventListener("change", alElegirArchivo);
    if (inputCamara !== inputArchivo)
      inputCamara.addEventListener("change", alElegirArchivo);

    return {
      cerrar() {
        if (estado.abierto && estado.disparador === boton) cerrarDialogo();
      },
      destruir() {
        boton.removeEventListener("click", alHacerClic);
        inputArchivo.removeEventListener("change", alElegirArchivo);
        if (inputCamara !== inputArchivo) {
          inputCamara.removeEventListener("change", alElegirArchivo);
        }
      },
    };
  }

  if (typeof window.addEventListener === "function") {
    window.addEventListener("pagehide", () => {
      if (estado.abierto) {
        cerrarDialogo({ devolverAlDisparador: false });
      } else {
        detenerPistas();
      }
    });
  }

  window.FotoCamara = {
    usarCamaraNativa,
    activar,
    cerrar() {
      if (estado.abierto) cerrarDialogo();
    },
  };
})();
