// Soporte: formulario de reportes con adjuntos, cámara y grabación de pantalla.
// El formulario siempre se envía como multipart: los archivos viven en la lista
// local y se agregan al FormData al enviar, sin depender de input.files.
(() => {
  const form = document.getElementById("soporte-form");
  if (!form) return;
  // Con JS, el formulario usa los mensajes de #soporte-error y no los globos
  // del navegador. Sin JS, el <noscript> de la plantilla lo explica.
  form.noValidate = true;

  const MAX_ARCHIVOS = 4;
  // 2 MB de foto codificados en base64 (~MAX_BYTES_FOTO * 4/3 + margen).
  const MAX_BASE64_HANDOFF = 2796208;
  const PESO_COMPRESION = 5 * 1024 * 1024;
  const LADO_MAXIMO = 1600;
  const MAX_SEGUNDOS_GRABACION = 30;

  const campoPagina = form.querySelector("input[name=page_url]");
  const campoConsentimiento = form.querySelector("input[name=consentimiento]");
  const entradaArchivos = document.getElementById("soporte-archivos");
  const entradaFoto = document.getElementById("soporte-foto");
  const botonFoto = document.getElementById("soporte-tomar-foto");
  const lista = document.getElementById("soporte-adjuntos");
  const cajaError = document.getElementById("soporte-error");
  const cajaEnviado = document.getElementById("soporte-enviado");
  const avisoHandoff = document.getElementById("soporte-handoff-aviso");
  const botonEnviar = document.getElementById("soporte-enviar");
  const botonGrabar = document.getElementById("soporte-grabar");
  const botonCancelar = document.getElementById("soporte-cancelar-grabacion");
  const avisoGrabacion = document.getElementById("soporte-grabacion-aviso");

  const adjuntos = [];
  const LOCALE_TAMANO =
    typeof window.localeDeIdioma === "function"
      ? window.localeDeIdioma()
      : "es-CO";
  const FORMATO_TAMANO =
    typeof Intl === "object" && typeof Intl.NumberFormat === "function"
      ? new Intl.NumberFormat(LOCALE_TAMANO, {
          minimumFractionDigits: 1,
          maximumFractionDigits: 1,
        })
      : null;

  function formatearTamano(bytes) {
    const numero = Number(bytes) || 0;
    const formatear = (valor) =>
      FORMATO_TAMANO ? FORMATO_TAMANO.format(valor) : valor.toFixed(1);
    if (numero < 1024) return numero + " B";
    if (numero < 1024 * 1024) return formatear(numero / 1024) + " KB";
    return formatear(numero / (1024 * 1024)) + " MB";
  }

  function mostrarError(problemas) {
    cajaError.textContent = problemas.join("\n");
    cajaError.hidden = false;
  }

  function limpiarError() {
    cajaError.hidden = true;
    cajaError.textContent = "";
  }

  function limpiarEnviado() {
    cajaEnviado.hidden = true;
    cajaEnviado.textContent = "";
  }

  function dataUrlAFile(dataUrl, nombre) {
    if (typeof dataUrl !== "string" || !dataUrl.startsWith("data:"))
      return null;
    const coma = dataUrl.indexOf(",");
    if (coma < 0) return null;
    const coincidencia = /^data:(image\/(?:jpeg|png|webp));base64$/i.exec(
      dataUrl.slice(0, coma),
    );
    if (!coincidencia) return null;
    const base64 = dataUrl.slice(coma + 1);
    if (base64.length > MAX_BASE64_HANDOFF) return null;
    let binario;
    try {
      binario = atob(base64);
    } catch {
      return null;
    }
    const bytes = new Uint8Array(binario.length);
    for (let i = 0; i < binario.length; i += 1)
      bytes[i] = binario.charCodeAt(i);
    return new File(
      [bytes],
      window.recortarTexto(String(nombre || "foto"), 120),
      {
        type: coincidencia[1].toLowerCase(),
      },
    );
  }

  function aplicarHandoff() {
    if (!window.VieHandoff || form.dataset.handoffAplicado === "1") return;
    const datos = window.VieHandoff.leer();
    if (!datos) return;
    form.dataset.handoffAplicado = "1";
    const borrador = window.VieHandoff.describir(datos, window.tSeguro);
    const campoTitulo = form.querySelector("input[name=title]");
    const campoDescripcion = form.querySelector("textarea[name=description]");
    if (campoTitulo && !campoTitulo.value.trim())
      campoTitulo.value = borrador.titulo;
    if (campoDescripcion && !campoDescripcion.value.trim()) {
      campoDescripcion.value = borrador.descripcion;
    }
    const fotos = Array.isArray(datos.fotos) ? datos.fotos : [];
    for (const foto of fotos.slice(0, MAX_ARCHIVOS)) {
      if (!foto || typeof foto !== "object") continue;
      const archivo = dataUrlAFile(foto.data_url, foto.nombre);
      if (archivo) agregarArchivos([archivo]);
    }
    if (avisoHandoff) {
      const mensajes = [window.tSeguro("soporte.handoff_ayuda")];
      if (datos.fotos_omitidas) {
        mensajes.push(window.tSeguro("js.soporte.handoff_fotos_omitidas"));
      }
      avisoHandoff.textContent = mensajes.join(" ");
      avisoHandoff.hidden = false;
    }
    window.VieHandoff.limpiar();
  }

  function crearAdjunto(entrada) {
    const item = document.createElement("li");
    item.className = "soporte-adjunto";

    if (entrada.archivo.type.startsWith("image/")) {
      const miniatura = document.createElement("img");
      miniatura.className = "soporte-miniatura";
      miniatura.src = entrada.url;
      miniatura.alt = window.tSeguro("js.soporte.vista_previa", {
        nombre: entrada.archivo.name,
      });
      miniatura.loading = "lazy";
      item.append(miniatura);
    } else if (entrada.archivo.type.startsWith("video/")) {
      const video = document.createElement("video");
      video.className = "soporte-video";
      video.src = entrada.url;
      video.controls = true;
      video.preload = "metadata";
      // La CSP actual bloquea blob: en media; si el navegador no puede
      // previsualizar, el archivo se envía igual y se ofrece descargarlo.
      video.addEventListener("error", () => {
        const info = item.querySelector(".soporte-adjunto-info");
        if (!info || info.querySelector(".soporte-sin-vista")) return;
        const aviso = document.createElement("small");
        aviso.className = "soporte-sin-vista";
        const enlace = document.createElement("a");
        enlace.href = entrada.url;
        enlace.download = entrada.archivo.name;
        enlace.textContent = window.tSeguro("js.soporte.descargar_video");
        aviso.append(window.tSeguro("js.soporte.sin_vista"), enlace);
        info.append(aviso);
      });
      item.append(video);
    }

    const info = document.createElement("div");
    info.className = "soporte-adjunto-info";
    const nombre = document.createElement("strong");
    nombre.textContent = entrada.archivo.name;
    const tamano = document.createElement("small");
    tamano.textContent = formatearTamano(entrada.archivo.size);
    info.append(nombre, tamano);
    item.append(info);

    const quitar = document.createElement("button");
    quitar.type = "button";
    quitar.className = "small danger";
    quitar.textContent = window.tSeguro("js.soporte.quitar");
    quitar.addEventListener("click", () => quitarAdjunto(entrada));
    item.append(quitar);

    return item;
  }

  function quitarAdjunto(entrada) {
    const indice = adjuntos.indexOf(entrada);
    if (indice >= 0) adjuntos.splice(indice, 1);
    if (entrada.nodo && entrada.nodo.parentNode)
      entrada.nodo.parentNode.removeChild(entrada.nodo);
    if (entrada.url) URL.revokeObjectURL(entrada.url);
    if (!adjuntos.length) limpiarError();
  }

  function vaciarAdjuntos() {
    while (adjuntos.length) quitarAdjunto(adjuntos[adjuntos.length - 1]);
  }

  function agregarArchivos(nuevos) {
    const rechazados = [];
    for (const archivo of nuevos) {
      const duplicado = adjuntos.some(
        (entrada) =>
          entrada.archivo.name === archivo.name &&
          entrada.archivo.size === archivo.size &&
          entrada.archivo.type === archivo.type,
      );
      if (duplicado) continue;
      if (adjuntos.length >= MAX_ARCHIVOS) {
        rechazados.push(archivo.name);
        continue;
      }
      // createObjectURL solo devuelve URLs blob: generadas por el navegador.
      // CodeQL las marca como texto del DOM en img.src/video.src/a.href
      // (js/xss-through-dom); es un falso positivo y la alerta se descarta
      // en GitHub, no se silencia con un comentario.
      const entrada = {
        archivo,
        url: URL.createObjectURL(archivo),
        nodo: null,
      };
      entrada.nodo = crearAdjunto(entrada);
      adjuntos.push(entrada);
      lista.append(entrada.nodo);
    }
    if (rechazados.length) {
      mostrarError([
        window.tSeguro("js.soporte.max_archivos", {
          maximo: MAX_ARCHIVOS,
          nombres: rechazados.join(", "),
        }),
      ]);
    }
  }

  function alElegirArchivos(evento) {
    const elegidos = Array.from(evento.target.files || []);
    if (elegidos.length) agregarArchivos(elegidos);
    evento.target.value = "";
  }

  if (entradaArchivos)
    entradaArchivos.addEventListener("change", alElegirArchivos);
  if (entradaFoto) entradaFoto.addEventListener("change", alElegirArchivos);
  if (botonFoto && entradaFoto) {
    if (window.FotoCamara && typeof window.FotoCamara.activar === "function") {
      window.FotoCamara.activar({
        boton: botonFoto,
        inputCamara: entradaFoto,
        inputArchivo: entradaFoto,
        alCapturar: (archivo) => agregarArchivos([archivo]),
        titulo: () => window.tSeguro("js.foto_camara.titulo_soporte"),
        ayuda: () => window.tSeguro("js.foto_camara.ayuda"),
      });
    } else {
      botonFoto.addEventListener("click", () => entradaFoto.click());
    }
  }

  // Una imagen de más de 5 MB se reduce en el navegador; si algo falla se
  // envía la original para no perder la evidencia.
  async function comprimirImagen(archivo) {
    const mapa = await createImageBitmap(archivo);
    const escala = Math.min(1, LADO_MAXIMO / Math.max(mapa.width, mapa.height));
    const ancho = Math.max(1, Math.round(mapa.width * escala));
    const alto = Math.max(1, Math.round(mapa.height * escala));
    const lienzo = document.createElement("canvas");
    lienzo.width = ancho;
    lienzo.height = alto;
    const contexto = lienzo.getContext("2d");
    if (!contexto) {
      if (typeof mapa.close === "function") mapa.close();
      return archivo;
    }
    contexto.fillStyle = "#fff";
    contexto.fillRect(0, 0, ancho, alto);
    contexto.drawImage(mapa, 0, 0, ancho, alto);
    if (typeof mapa.close === "function") mapa.close();
    const reducido = await new Promise((resolver) =>
      lienzo.toBlob(resolver, "image/jpeg", 0.85),
    );
    if (!reducido) return archivo;
    const nombre = archivo.name.replace(/\.[^.]+$/, "") + ".jpg";
    return new File([reducido], nombre, {
      type: "image/jpeg",
      lastModified: Date.now(),
    });
  }

  async function archivoPreparado(archivo) {
    if (!archivo.type.startsWith("image/") || archivo.size <= PESO_COMPRESION)
      return archivo;
    try {
      return await comprimirImagen(archivo);
    } catch {
      return archivo;
    }
  }

  function mostrarEnviado(datos) {
    limpiarEnviado();
    const mensaje = document.createElement("span");
    mensaje.textContent =
      datos.estado === "enviado"
        ? window.tSeguro("js.soporte.reporte_enviado")
        : window.tSeguro("js.soporte.reporte_guardado");
    cajaEnviado.append(mensaje);
    if (datos.issue_url) {
      cajaEnviado.append(document.createTextNode(" "));
      const enlace = document.createElement("a");
      enlace.href = datos.issue_url;
      enlace.target = "_blank";
      enlace.rel = "noopener";
      enlace.textContent = window.tSeguro("js.soporte.ver_issue");
      cajaEnviado.append(enlace);
    }
    cajaEnviado.hidden = false;
    irAlResultado(cajaEnviado);
  }

  // --- Grabación de pantalla ------------------------------------------------

  const puedeGrabar = !!(
    navigator.mediaDevices &&
    navigator.mediaDevices.getDisplayMedia &&
    window.MediaRecorder
  );
  if (puedeGrabar && botonGrabar) botonGrabar.hidden = false;

  let grabador = null;
  let flujoPantalla = null;
  let trozos = [];
  let temporizador = null;
  let segundos = 0;
  let descartarGrabacion = false;

  function tipoGrabacion() {
    const tipos = [
      "video/webm;codecs=vp9",
      "video/webm;codecs=vp8",
      "video/webm",
    ];
    return (
      tipos.find((tipo) => window.MediaRecorder.isTypeSupported(tipo)) || ""
    );
  }

  function detenerFlujo() {
    if (flujoPantalla)
      flujoPantalla.getTracks().forEach((pista) => pista.stop());
    flujoPantalla = null;
  }

  function actualizarAvisoGrabacion() {
    if (grabador && grabador.state === "recording") {
      avisoGrabacion.hidden = false;
      avisoGrabacion.textContent = window.tSeguro("js.soporte.grabando", {
        segundos,
        maximo: MAX_SEGUNDOS_GRABACION,
      });
    }
  }

  function pararGrabacion() {
    if (grabador && grabador.state !== "inactive") grabador.stop();
  }

  function restaurarBotonGrabar() {
    botonGrabar.textContent = window.tSeguro("js.soporte.grabar_pantalla");
    botonGrabar.disabled = false;
    botonCancelar.hidden = true;
  }

  async function iniciarGrabacion() {
    if (!window.confirm(window.tSeguro("js.soporte.confirmar_grabar"))) return;
    avisoGrabacion.hidden = true;
    avisoGrabacion.textContent = "";
    try {
      flujoPantalla = await navigator.mediaDevices.getDisplayMedia({
        video: true,
        audio: false,
      });
    } catch {
      avisoGrabacion.hidden = false;
      avisoGrabacion.textContent = window.tSeguro(
        "js.soporte.sin_permiso_pantalla",
      );
      return;
    }

    trozos = [];
    descartarGrabacion = false;
    try {
      const tipo = tipoGrabacion();
      grabador = new MediaRecorder(
        flujoPantalla,
        tipo ? { mimeType: tipo } : undefined,
      );
    } catch {
      detenerFlujo();
      grabador = null;
      avisoGrabacion.hidden = false;
      avisoGrabacion.textContent = window.tSeguro("js.soporte.no_grabar");
      return;
    }

    grabador.addEventListener("dataavailable", (evento) => {
      if (evento.data && evento.data.size) trozos.push(evento.data);
    });
    grabador.addEventListener("stop", () => {
      clearInterval(temporizador);
      temporizador = null;
      detenerFlujo();
      const tipoSalida =
        grabador && grabador.mimeType
          ? grabador.mimeType.split(";")[0]
          : "video/webm";
      const grabacion = new Blob(trozos, { type: tipoSalida });
      trozos = [];
      grabador = null;
      avisoGrabacion.hidden = true;
      avisoGrabacion.textContent = "";
      restaurarBotonGrabar();
      if (!descartarGrabacion && grabacion.size) {
        const marca = new Date().toISOString().replace(/[:.]/g, "-");
        agregarArchivos([
          new File([grabacion], "pantalla-" + marca + ".webm", {
            type: "video/webm",
            lastModified: Date.now(),
          }),
        ]);
      }
      descartarGrabacion = false;
    });
    flujoPantalla
      .getVideoTracks()
      .forEach((pista) => pista.addEventListener("ended", pararGrabacion));

    grabador.start(1000);
    segundos = 0;
    botonGrabar.textContent = window.tSeguro("js.soporte.detener_adjuntar");
    botonCancelar.hidden = false;
    actualizarAvisoGrabacion();
    temporizador = setInterval(() => {
      segundos += 1;
      if (segundos >= MAX_SEGUNDOS_GRABACION) {
        pararGrabacion();
        return;
      }
      actualizarAvisoGrabacion();
    }, 1000);
  }

  aplicarHandoff();

  if (puedeGrabar && botonGrabar && botonCancelar && avisoGrabacion) {
    botonGrabar.addEventListener("click", () => {
      if (grabador && grabador.state !== "inactive") {
        pararGrabacion();
        return;
      }
      iniciarGrabacion().catch(() => {
        clearInterval(temporizador);
        temporizador = null;
        trozos = [];
        detenerFlujo();
        grabador = null;
        restaurarBotonGrabar();
        avisoGrabacion.hidden = false;
        avisoGrabacion.textContent = window.tSeguro(
          "js.soporte.no_iniciar_grabacion",
        );
      });
    });
    botonCancelar.addEventListener("click", () => {
      descartarGrabacion = true;
      pararGrabacion();
    });
  }

  // --- Envío ----------------------------------------------------------------

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    limpiarEnviado();

    if (grabador && grabador.state !== "inactive") {
      mostrarError([window.tSeguro("js.soporte.detener_antes_enviar")]);
      return;
    }

    const titulo = form.querySelector("input[name=title]").value.trim();
    const descripcion = form
      .querySelector("textarea[name=description]")
      .value.trim();
    const problemas = [];
    if (titulo.length < 5)
      problemas.push(window.tSeguro("js.soporte.titulo_corto"));
    if (titulo.length > 160)
      problemas.push(window.tSeguro("js.soporte.titulo_largo"));
    if (descripcion.length < 20)
      problemas.push(window.tSeguro("js.soporte.descripcion_corta"));
    if (descripcion.length > 6000)
      problemas.push(window.tSeguro("js.soporte.descripcion_larga"));
    if (!campoConsentimiento.checked)
      problemas.push(window.tSeguro("js.soporte.consentimiento"));
    if (problemas.length) {
      mostrarError(problemas);
      return;
    }
    limpiarError();

    campoPagina.value = location.pathname + location.search;
    const etiquetaEnviar = botonEnviar.textContent;
    botonEnviar.disabled = true;
    botonEnviar.textContent = window.tSeguro("js.soporte.enviando");
    try {
      const datos = new FormData();
      datos.append("kind", form.querySelector("select[name=kind]").value);
      datos.append("title", titulo);
      datos.append("description", descripcion);
      datos.append("page_url", campoPagina.value);
      datos.append("consentimiento", "1");
      for (const entrada of adjuntos) {
        const archivo = await archivoPreparado(entrada.archivo);
        datos.append("archivos", archivo, archivo.name);
      }

      const respuesta = await fetch("/api/feedback", {
        method: "POST",
        body: datos,
      });
      const cuerpo = await leerJson(respuesta);
      if (!respuesta.ok || !cuerpo.ok) {
        mostrarError([cuerpo.detail || window.tSeguro("js.soporte.no_enviar")]);
        return;
      }
      form.reset();
      vaciarAdjuntos();
      if (window.VieHandoff) window.VieHandoff.limpiar();
      delete form.dataset.handoffAplicado;
      if (avisoHandoff) {
        avisoHandoff.hidden = true;
        avisoHandoff.textContent = "";
      }
      mostrarEnviado(cuerpo);
    } catch {
      mostrarError([
        window.tSeguro("js.soporte.no_enviar_red", {
          conexion: AVISO_SIN_CONEXION,
        }),
      ]);
    } finally {
      botonEnviar.disabled = false;
      botonEnviar.textContent = etiquetaEnviar;
    }
  });
})();
