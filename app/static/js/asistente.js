// Asistente de soporte: se abre desde el botón del menú flotante.
// El estado visible vive en data-* del diálogo y en el DOM; el servidor es la
// única fuente del cupo diario y de las referencias válidas de la wiki.

const dialogoAsistente = document.getElementById("dialogo-asistente");
const URL_ESTADO_ASISTENTE = "/api/asistente/estado";
const URL_PREGUNTA_ASISTENTE = "/api/asistente/pregunta";
const CABECERAS_JSON = {"Content-Type": "application/json"};
function textoSinCobertura() {
  return window.tSeguro("js.asistente.no_cobertura");
}

function textoNoDisponible() {
  return window.tSeguro("js.asistente.no_disponible");
}

function textoDesactivado() {
  return window.tSeguro("js.asistente.desactivado");
}

function textoCupoAgotado() {
  return window.tSeguro("js.asistente.cupo_agotado");
}

function textoAyudaSoporte() {
  return window.tSeguro("js.asistente.ayuda_soporte");
}

function avisoRed() {
  return window.tSeguro("app.sin_conexion");
}

function esPantallaTactil() {
  return Boolean(window.matchMedia && window.matchMedia("(pointer: coarse)").matches);
}

function objetoJson(valor) {
  return valor && typeof valor === "object" && !Array.isArray(valor) ? valor : {};
}

async function leerJsonRespuesta(respuesta) {
  try {
    return await respuesta.json();
  } catch {
    return {};
  }
}

function urlWikiSegura(valor, base) {
  if (typeof valor !== "string" || typeof base !== "string") return "";
  const prefijo = base.trim().replace(/\/+$/, "");
  if (!prefijo) return "";
  try {
    const url = new URL(valor);
    const baseUrl = new URL(prefijo + "/");
    if (url.username || url.password) return "";
    if (url.protocol !== baseUrl.protocol || url.origin !== baseUrl.origin) return "";
    const rutaBase = baseUrl.pathname.replace(/\/+$/, "") + "/";
    if (!url.pathname.startsWith(rutaBase)) return "";
    let segmentos;
    try {
      segmentos = url.pathname.split("/").filter(Boolean).map((parte) => {
        let actual = parte;
        for (let i = 0; i < 2; i += 1) {
          let siguiente;
          try {
            siguiente = decodeURIComponent(actual);
          } catch {
            if (i === 0) throw new Error("segmento");
            break;
          }
          actual = siguiente;
          if (
            actual === "." ||
            actual === ".." ||
            actual.includes("/") ||
            actual.includes("\\")
          ) {
            throw new Error("segmento");
          }
        }
        return actual;
      });
    } catch {
      return "";
    }
    if (segmentos.some((segmento) => segmento === "." || segmento === "..")) return "";
    return url.href;
  } catch {
    return "";
  }
}

function crearMensaje(lista, rol, texto) {
  const nodo = document.createElement("div");
  nodo.className = `asistente-mensaje asistente-mensaje-${rol}`;
  const parrafo = document.createElement("p");
  parrafo.textContent = texto;
  nodo.appendChild(parrafo);
  lista.appendChild(nodo);
  return nodo;
}

function anexarEnlaceSoporte(nodo, texto) {
  nodo.appendChild(document.createTextNode(texto + " "));
  const enlace = document.createElement("a");
  enlace.href = "/soporte";
  enlace.textContent = window.tSeguro("js.asistente.soporte_enlace");
  nodo.appendChild(enlace);
  nodo.appendChild(document.createTextNode("."));
}

function llenarTextoConSoporte(nodo, texto, conEnlace) {
  nodo.textContent = "";
  if (conEnlace) anexarEnlaceSoporte(nodo, texto);
  else nodo.appendChild(document.createTextNode(texto));
}

function crearAvisoSoporte(texto) {
  const aviso = document.createElement("p");
  aviso.className = "asistente-sin-cobertura";
  llenarTextoConSoporte(aviso, texto, true);
  return aviso;
}

function textoEstadoNoDisponible(motivo) {
  if (motivo === "desactivado") return textoDesactivado();
  if (motivo === "cupo_agotado") return textoCupoAgotado();
  return textoNoDisponible();
}

function configurarAsistente(dialogo) {
  const botonAbrir = document.querySelector('button[aria-controls="dialogo-asistente"]');
  const cerrarX = dialogo.querySelector("#asistente-cerrar-x");
  const cerrarPie = dialogo.querySelector("#asistente-cerrar");
  const form = dialogo.querySelector("#asistente-form");
  const campo = dialogo.querySelector("#asistente-pregunta");
  const enviar = dialogo.querySelector("#asistente-enviar");
  const lista = dialogo.querySelector("#asistente-mensajes");
  const estado = dialogo.querySelector("#asistente-estado");
  const error = dialogo.querySelector("#asistente-error");
  const botonVoz = dialogo.querySelector("#asistente-voz");
  const estadoVoz = dialogo.querySelector("#asistente-voz-estado");
  const entradaFotos = dialogo.querySelector("#asistente-fotos");
  const estadoFotos = dialogo.querySelector("#asistente-fotos-estado");
  const listaFotos = dialogo.querySelector("#asistente-fotos-lista");
  const ayudaFotos = dialogo.querySelector("#asistente-fotos-ayuda");
  const avisoFotos = dialogo.querySelector("#asistente-fotos-aviso");
  if (!botonAbrir || !form || !campo || !enviar || !lista || !estado || !error) return;

  let maxFotos = 0;
  let maxBytesFoto = 0;
  let maxBytesFotos = 0;
  let visionDisponible = false;
  let generacionEstado = 0;
  let agregandoFotos = false;
  let fotosSeleccionadas = [];
  let ultimasFotos = [];
  let ultimaPregunta = "";
  let ultimaRespuesta = "";
  let ultimoAviso = "";
  let ultimasReferencias = [];
  let reconocimiento = null;
  let dictando = false;
  let textoBaseVoz = "";

  function enfocarCierre() {
    const objetivo = cerrarX || cerrarPie;
    if (objetivo) objetivo.focus({preventScroll: true});
  }

  function mostrarEstado(texto, conEnlace) {
    llenarTextoConSoporte(estado, texto, conEnlace);
    estado.hidden = false;
  }

  function ocultarEstado() {
    estado.textContent = "";
    estado.hidden = true;
  }

  function mostrarError(texto) {
    ultimoAviso = texto;
    error.textContent = texto;
    error.hidden = false;
  }

  function ocultarError() {
    error.textContent = "";
    error.hidden = true;
  }

  function mensajeDeRespuesta(datos, respaldo) {
    if (typeof datos.mensaje === "string" && datos.mensaje.trim()) return datos.mensaje.trim();
    if (typeof datos.detail === "string" && datos.detail.trim()) return datos.detail.trim();
    return respaldo;
  }

  function aplicarCompositor(visible, readOnly, habilitarEnvio) {
    form.hidden = !visible;
    campo.disabled = !visible;
    campo.readOnly = Boolean(readOnly);
    enviar.disabled = !habilitarEnvio;
  }

  function bloquearSesionVencida(enfocar) {
    dialogo.dataset.estado = "error";
    aplicarCompositor(false, true, false);
    mostrarError(window.tSeguro("js.asistente.sesion_expirada"));
    if (enfocar) enfocarCierre();
  }

  function mostrarErrorTemporal(mensaje) {
    dialogo.dataset.estado = "listo";
    aplicarCompositor(true, false, true);
    mostrarError(mensaje);
  }

  // --- Fotos adjuntas -----------------------------------------------------

  function formatoMb(bytes) {
    const mb = bytes / (1024 * 1024);
    if (Number.isInteger(mb)) return String(mb);
    const locale = typeof window.localeDeIdioma === "function"
      ? window.localeDeIdioma()
      : "es-CO";
    try {
      return new Intl.NumberFormat(locale, {
        minimumFractionDigits: 1,
        maximumFractionDigits: 1,
      }).format(mb);
    } catch {
      const separador = locale.startsWith("en") ? "." : ",";
      return mb.toFixed(1).replace(".", separador);
    }
  }

  function actualizarAyudaFotos() {
    if (!ayudaFotos) return;
    if (!maxFotos || !maxBytesFoto) {
      ayudaFotos.textContent = "";
      return;
    }
    ayudaFotos.textContent = window.tSeguro("asistente.fotos_ayuda", {
      max: maxFotos,
      max_mb: formatoMb(maxBytesFoto)
    });
    if (avisoFotos) avisoFotos.hidden = visionDisponible;
  }

  function mostrarEstadoFotos(texto) {
    if (!estadoFotos) return;
    estadoFotos.textContent = texto || "";
    estadoFotos.hidden = !texto;
  }

  function renderFotos() {
    if (!listaFotos) return;
    listaFotos.textContent = "";
    listaFotos.hidden = !fotosSeleccionadas.length;
    fotosSeleccionadas.forEach((foto, indice) => {
      const item = document.createElement("li");
      item.className = "asistente-foto";
      const imagen = document.createElement("img");
      imagen.src = foto.data_url;
      imagen.alt = window.tSeguro("asistente.fotos_vista_previa", {nombre: foto.nombre});
      imagen.loading = "lazy";
      const nombre = document.createElement("span");
      nombre.className = "asistente-foto-nombre";
      nombre.textContent = foto.nombre;
      const quitar = document.createElement("button");
      quitar.type = "button";
      quitar.className = "small danger";
      quitar.textContent = window.tSeguro("asistente.fotos_quitar");
      quitar.setAttribute(
        "aria-label",
        window.tSeguro("asistente.fotos_quitar_aria", {nombre: foto.nombre})
      );
      quitar.addEventListener("click", () => {
        fotosSeleccionadas.splice(indice, 1);
        mostrarEstadoFotos("");
        renderFotos();
      });
      item.append(imagen, nombre, quitar);
      listaFotos.appendChild(item);
    });
  }

  function limpiarFotosSeleccionadas() {
    fotosSeleccionadas = [];
    mostrarEstadoFotos("");
    renderFotos();
  }

  function leerDataUrl(archivo) {
    return new Promise((resolve, reject) => {
      const lector = new FileReader();
      lector.onload = () => resolve(String(lector.result || ""));
      lector.onerror = () => reject(new Error("lectura"));
      lector.readAsDataURL(archivo);
    });
  }

  async function agregarFotos(archivos) {
    if (!archivos || !archivos.length) return;
    if (agregandoFotos) {
      mostrarEstadoFotos(window.tSeguro("asistente.fotos_espera"));
      return;
    }
    if (!maxFotos || !maxBytesFoto) {
      mostrarEstadoFotos(window.tSeguro("asistente.fotos_invalida"));
      return;
    }
    agregandoFotos = true;
    mostrarEstadoFotos("");
    const tipos = new Set(["image/jpeg", "image/png", "image/webp"]);
    try {
      const candidatos = [];
      let totalCandidatos = fotosSeleccionadas.reduce(
        (suma, foto) => suma + (Number(foto.size) || 0),
        0
      );
      for (const archivo of archivos) {
        if (fotosSeleccionadas.length + candidatos.length >= maxFotos) {
          mostrarEstadoFotos(window.tSeguro("asistente.fotos_maximo", {max: maxFotos}));
          break;
        }
        if (!tipos.has(archivo.type)) {
          mostrarEstadoFotos(window.tSeguro("asistente.fotos_tipo"));
          continue;
        }
        if (archivo.size > maxBytesFoto) {
          mostrarEstadoFotos(
            window.tSeguro("asistente.fotos_tamano", {max_mb: formatoMb(maxBytesFoto)})
          );
          continue;
        }
        if (maxBytesFotos > 0 && totalCandidatos + archivo.size > maxBytesFotos) {
          mostrarEstadoFotos(
            window.tSeguro("asistente.fotos_total", {max_mb: formatoMb(maxBytesFotos)})
          );
          break;
        }
        candidatos.push(archivo);
        totalCandidatos += archivo.size;
      }
      const lecturas = await Promise.all(
        candidatos.map(async (archivo) => {
          try {
            return {archivo, dataUrl: await leerDataUrl(archivo), error: false};
          } catch {
            return {archivo, dataUrl: "", error: true};
          }
        })
      );
      for (const lectura of lecturas) {
        const {archivo, dataUrl, error} = lectura;
        if (error || !/^data:image\/(?:jpeg|png|webp);base64,/i.test(dataUrl)) {
          mostrarEstadoFotos(window.tSeguro("asistente.fotos_invalida"));
          continue;
        }
        fotosSeleccionadas.push({
          nombre: archivo.name || `foto-${fotosSeleccionadas.length + 1}`,
          mime: archivo.type,
          size: archivo.size,
          data_url: dataUrl
        });
        renderFotos();
      }
    } finally {
      agregandoFotos = false;
    }
  }

  // --- Entrada por voz (Web Speech API) ----------------------------------

  function mostrarEstadoVoz(texto) {
    if (!estadoVoz) return;
    estadoVoz.textContent = texto || "";
    estadoVoz.hidden = !texto;
  }

  function actualizarBotonVoz(activo) {
    if (!botonVoz) return;
    const etiqueta = window.tSeguro(activo ? "asistente.voz_detener" : "asistente.voz_activar");
    botonVoz.textContent = etiqueta;
    botonVoz.setAttribute("aria-label", etiqueta);
    botonVoz.title = etiqueta;
    botonVoz.setAttribute("aria-pressed", activo ? "true" : "false");
  }

  function detenerDictado(mostrarMensaje) {
    if (reconocimiento && dictando) {
      try {
        reconocimiento.stop();
      } catch {
        // El navegador puede haber terminado el reconocimiento por su cuenta.
      }
    }
    dictando = false;
    actualizarBotonVoz(false);
    if (mostrarMensaje) mostrarEstadoVoz(window.tSeguro("asistente.voz_detenido"));
  }

  function configurarVoz() {
    if (!botonVoz) return;
    const Reconocimiento = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Reconocimiento) {
      botonVoz.disabled = true;
      const mensaje = window.tSeguro("asistente.voz_no_disponible");
      botonVoz.setAttribute("aria-label", mensaje);
      botonVoz.title = mensaje;
      mostrarEstadoVoz(mensaje);
      return;
    }
    botonVoz.addEventListener("click", () => {
      if (dictando) {
        detenerDictado(true);
        return;
      }
      if (!reconocimiento) {
        reconocimiento = new Reconocimiento();
        reconocimiento.continuous = true;
        reconocimiento.interimResults = false;
        reconocimiento.onstart = () => {
          dictando = true;
          actualizarBotonVoz(true);
          mostrarEstadoVoz(window.tSeguro("asistente.voz_escuchando"));
        };
        reconocimiento.onresult = (evento) => {
          let dictado = "";
          for (let i = 0; i < evento.results.length; i += 1) {
            if (evento.results[i].isFinal) dictado += evento.results[i][0].transcript;
          }
          dictado = dictado.trim();
          if (!dictado) return;
          const base = textoBaseVoz;
          const unido = [base, dictado].filter(Boolean).join(" ");
          campo.value = campo.maxLength > 0 ? unido.slice(0, campo.maxLength) : unido;
          mostrarEstadoVoz(window.tSeguro("asistente.voz_listo"));
        };
        reconocimiento.onerror = (evento) => {
          dictando = false;
          actualizarBotonVoz(false);
          const codigo = evento && typeof evento.error === "string" ? evento.error : "";
          if (codigo === "not-allowed" || codigo === "service-not-allowed") {
            mostrarEstadoVoz(window.tSeguro("asistente.voz_denegado"));
          } else {
            mostrarEstadoVoz(window.tSeguro("asistente.voz_error"));
          }
        };
        reconocimiento.onend = () => {
          dictando = false;
          actualizarBotonVoz(false);
        };
      }
      textoBaseVoz = campo.value.trim();
      // El locale de voz coincide hoy con LOCALES; si cambia la variante
      // regional de la interfaz, ajustar este mapeo junto con i18n_base.js.
      reconocimiento.lang = typeof window.localeDeIdioma === "function"
        ? window.localeDeIdioma()
        : "es-CO";
      try {
        reconocimiento.start();
      } catch {
        dictando = false;
        actualizarBotonVoz(false);
        mostrarEstadoVoz(window.tSeguro("asistente.voz_error"));
      }
    });
  }

  // --- Estado y respuestas ------------------------------------------------

  function aplicarEstado(datos, opciones = {}) {
    ocultarError();
    const motivo = typeof datos.motivo === "string" ? datos.motivo : "";
    const disponible = Boolean(datos.disponible);
    if (typeof datos.wiki_url_base === "string" && datos.wiki_url_base.trim()) {
      dialogo.dataset.wikiUrlBase = datos.wiki_url_base.trim();
    }
    if (Number.isInteger(datos.max_pregunta) && datos.max_pregunta > 0) {
      campo.maxLength = datos.max_pregunta;
    }
    if (Number.isInteger(datos.max_fotos) && datos.max_fotos > 0) {
      maxFotos = datos.max_fotos;
    }
    if (Number.isInteger(datos.max_bytes_foto) && datos.max_bytes_foto > 0) {
      maxBytesFoto = datos.max_bytes_foto;
    }
    if (Number.isInteger(datos.max_bytes_fotos) && datos.max_bytes_fotos > 0) {
      maxBytesFotos = datos.max_bytes_fotos;
    }
    visionDisponible = Boolean(datos.vision_disponible);
    actualizarAyudaFotos();
    dialogo.dataset.estado = disponible ? "listo" : (motivo || "no_disponible");
    const enfocar = opciones.enfocar !== false;
    if (!disponible) {
      const texto = textoEstadoNoDisponible(motivo);
      ultimoAviso = texto;
      const conservar = opciones.conservarCompositor === true || motivo === "cupo_agotado";
      aplicarCompositor(conservar, true, false);
      mostrarEstado(texto, true);
      if (enfocar) enfocarCierre();
      return;
    }
    ultimoAviso = "";
    aplicarCompositor(true, false, true);
    ocultarEstado();
    if (enfocar) {
      if (esPantallaTactil()) enfocarCierre();
      else campo.focus({preventScroll: true});
    }
  }

  async function cargarEstado() {
    const generacion = ++generacionEstado;
    dialogo.dataset.estado = "cargando";
    ocultarEstado();
    ocultarError();
    let respuesta;
    try {
      respuesta = await fetch(URL_ESTADO_ASISTENTE);
    } catch {
      if (generacion !== generacionEstado) return;
      dialogo.dataset.estado = "error";
      aplicarCompositor(false, true, false);
      mostrarError(avisoRed());
      enfocarCierre();
      return;
    }
    const datos = objetoJson(await leerJsonRespuesta(respuesta));
    if (generacion !== generacionEstado) return;
    if (respuesta.status === 401) {
      bloquearSesionVencida(true);
      return;
    }
    if (!respuesta.ok) {
      dialogo.dataset.estado = "error";
      aplicarCompositor(false, true, false);
      mostrarError(mensajeDeRespuesta(datos, window.tSeguro("js.asistente.estado_error")));
      enfocarCierre();
      return;
    }
    aplicarEstado(datos);
  }

  function agregarAvisoFotos(nodo, datos) {
    if (typeof datos.aviso_fotos !== "string" || !datos.aviso_fotos.trim()) return;
    const aviso = document.createElement("p");
    aviso.className = "hint";
    aviso.textContent = datos.aviso_fotos.trim();
    nodo.appendChild(aviso);
  }

  function agregarRespuesta(respuesta) {
    const datos = objetoJson(respuesta);
    const referencias = Array.isArray(datos.referencias) ? datos.referencias : [];
    const baseWiki = dialogo.dataset.wikiUrlBase || "";
    const validas = [];
    referencias.forEach((referencia) => {
      if (!referencia || typeof referencia !== "object") return;
      const titulo = typeof referencia.titulo === "string" && referencia.titulo.trim()
        ? referencia.titulo.trim()
        : (typeof referencia.slug === "string" ? referencia.slug.trim() : "");
      if (!titulo) return;
      if (!baseWiki) {
        validas.push({url: "", titulo});
        return;
      }
      const url = urlWikiSegura(referencia.url, baseWiki);
      if (url) validas.push({url, titulo});
    });
    const sinCobertura = Boolean(datos.sin_cobertura);
    const texto = typeof datos.texto === "string" && datos.texto.trim() ? datos.texto.trim() : "";
    const textoFinal = sinCobertura ? textoSinCobertura() : (texto || textoSinCobertura());
    const nodo = crearMensaje(lista, "asistente", textoFinal);
    if (sinCobertura) {
      nodo.appendChild(crearAvisoSoporte(textoAyudaSoporte()));
      agregarAvisoFotos(nodo, datos);
      return nodo;
    }
    agregarAvisoFotos(nodo, datos);
    if (!validas.length) return nodo;
    const ul = document.createElement("ul");
    ul.className = "asistente-referencias";
    ul.setAttribute("aria-label", window.tSeguro("js.asistente.referencias_aria"));
    validas.forEach((referencia) => {
      const item = document.createElement("li");
      if (referencia.url) {
        const enlace = document.createElement("a");
        enlace.href = referencia.url;
        enlace.target = "_blank";
        enlace.rel = "noopener noreferrer";
        enlace.textContent = referencia.titulo;
        item.appendChild(enlace);
      } else {
        item.textContent = referencia.titulo;
      }
      ul.appendChild(item);
    });
    nodo.appendChild(ul);
    return nodo;
  }

  function llevarRespuestaAVista(nodo) {
    if (!nodo) return;
    const destino = Math.max(
      lista.scrollTop + nodo.getBoundingClientRect().top - lista.getBoundingClientRect().top,
      0
    );
    const reducido = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (typeof lista.scrollTo === "function") {
      lista.scrollTo({top: destino, behavior: reducido ? "auto" : "smooth"});
    } else {
      lista.scrollTop = destino;
    }
  }

  function terminarEnvio() {
    dialogo.dataset.enviando = "0";
    form.removeAttribute("aria-busy");
  }

  function bloquearPorCupo() {
    aplicarEstado(
      {disponible: false, motivo: "cupo_agotado"},
      {conservarCompositor: true, enfocar: false}
    );
  }

  function prepararHandoff(payload) {
    const pregunta = campo.value.trim() || ultimaPregunta;
    const errorVisible = !error.hidden ? error.textContent.trim() : "";
    const estadoVisible = !estado.hidden ? estado.textContent.trim() : "";
    const respuesta = errorVisible || ultimoAviso || estadoVisible || ultimaRespuesta;
    const fotos = fotosSeleccionadas.length ? fotosSeleccionadas : ultimasFotos;
    if (!window.VieHandoff) return null;
    return window.VieHandoff.construirPayload({
      idioma: window.VIE_IDIOMA || document.documentElement.lang || "es",
      pregunta: payload && payload.pregunta ? payload.pregunta : pregunta,
      respuesta: payload && payload.respuesta ? payload.respuesta : respuesta,
      referencias: payload && payload.referencias ? payload.referencias : ultimasReferencias,
      fotos
    });
  }

  function abrir() {
    if (typeof cerrarMenuFlotante === "function") cerrarMenuFlotante();
    if (!dialogo.open) dialogo.showModal();
    enfocarCierre();
    cargarEstado();
  }

  botonAbrir.addEventListener("click", abrir);
  if (cerrarX) cerrarX.addEventListener("click", () => dialogo.close());
  if (cerrarPie) cerrarPie.addEventListener("click", () => dialogo.close());
  dialogo.addEventListener("close", () => {
    detenerDictado(false);
    const toggle = document.getElementById("menu-toggle");
    const destino = toggle && toggle.isConnected ? toggle : botonAbrir;
    if (destino && destino.isConnected) destino.focus({preventScroll: true});
  });
  dialogo.addEventListener("click", (evento) => {
    if (!evento.target || typeof evento.target.closest !== "function") return;
    const enlace = evento.target.closest('a[href="/soporte"]');
    if (!enlace || !dialogo.contains(enlace)) return;
    if (evento.defaultPrevented || evento.button !== 0 || evento.metaKey || evento.ctrlKey || evento.shiftKey || evento.altKey) return;
    if (!window.VieHandoff) return;
    const payload = prepararHandoff(null);
    if (!payload) return;
    const resultado = window.VieHandoff.guardar(payload);
    if (resultado === "error") {
      mostrarError(window.tSeguro("js.asistente.handoff_error"));
    }
  });

  if (entradaFotos) {
    entradaFotos.addEventListener("change", async (evento) => {
      const archivos = Array.from(evento.target.files || []);
      evento.target.value = "";
      await agregarFotos(archivos);
    });
  }
  configurarVoz();

  campo.addEventListener("keydown", (evento) => {
    if (
      evento.key !== "Enter" ||
      evento.shiftKey ||
      evento.isComposing ||
      evento.keyCode === 229
    ) {
      return;
    }
    evento.preventDefault();
    if (typeof form.requestSubmit === "function") form.requestSubmit();
    else form.dispatchEvent(new Event("submit", {cancelable: true, bubbles: true}));
  });

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (dialogo.dataset.enviando === "1") return;
    if (dialogo.dataset.estado !== "listo") {
      if (
        ["error", "cargando", "cupo_agotado", "desactivado", "no_disponible"].includes(
          dialogo.dataset.estado
        )
      ) {
        await cargarEstado();
      }
      return;
    }
    const pregunta = campo.value.trim();
    if (!pregunta) {
      campo.focus();
      return;
    }
    if (campo.maxLength > 0 && pregunta.length > campo.maxLength) {
      mostrarError(window.tSeguro("js.asistente.pregunta_larga", {max: campo.maxLength}));
      return;
    }
    ocultarError();
    const fotosEnviadas = fotosSeleccionadas.slice();
    ultimaPregunta = pregunta;
    ultimaRespuesta = "";
    ultimasReferencias = [];
    ultimasFotos = fotosEnviadas.slice();
    ultimoAviso = "";
    dialogo.dataset.enviando = "1";
    form.setAttribute("aria-busy", "true");
    enviar.disabled = true;
    crearMensaje(lista, "usuario", pregunta);
    let respuesta;
    try {
      respuesta = await fetch(URL_PREGUNTA_ASISTENTE, {
        method: "POST",
        headers: CABECERAS_JSON,
        body: JSON.stringify({
          pregunta,
          fotos: fotosEnviadas.map((foto) => ({
            data_url: foto.data_url,
            nombre: foto.nombre
          }))
        })
      });
    } catch {
      terminarEnvio();
      mostrarErrorTemporal(avisoRed());
      return;
    }
    const datos = objetoJson(await leerJsonRespuesta(respuesta));
    terminarEnvio();
    if (respuesta.status === 401) {
      bloquearSesionVencida(false);
      return;
    }
    if (!respuesta.ok) {
      const motivo = typeof datos.motivo === "string" ? datos.motivo : "";
      const mensaje = mensajeDeRespuesta(datos, window.tSeguro("js.asistente.envio_error"));
      if (motivo === "cupo_agotado" || (respuesta.status === 429 && !motivo)) {
        bloquearPorCupo();
        return;
      }
      if (motivo === "desactivado" || motivo === "sin_api_key") {
        const actual = objetoJson(datos.estado);
        aplicarEstado(Object.keys(actual).length ? actual : {disponible: false, motivo}, {enfocar: false});
        return;
      }
      mostrarErrorTemporal(mensaje);
      return;
    }
    const respuestaObj = objetoJson(datos.respuesta);
    if (typeof respuestaObj.texto !== "string" && typeof respuestaObj.sin_cobertura !== "boolean") {
      mostrarErrorTemporal(window.tSeguro("js.asistente.respuesta_incompleta"));
      return;
    }
    ultimaRespuesta = typeof respuestaObj.texto === "string" ? respuestaObj.texto.trim() : "";
    ultimasReferencias = Array.isArray(respuestaObj.referencias) ? respuestaObj.referencias : [];
    ultimoAviso = "";
    const respuestaNueva = agregarRespuesta(respuestaObj);
    campo.value = "";
    limpiarFotosSeleccionadas();
    const estadoNuevo = objetoJson(datos.estado);
    if (estadoNuevo.disponible === false) {
      aplicarEstado(estadoNuevo, {enfocar: false});
      if (typeof datos.mensaje === "string" && datos.mensaje.trim()) {
        mostrarError(datos.mensaje.trim());
      }
    } else {
      dialogo.dataset.estado = "listo";
      aplicarCompositor(true, false, true);
    }
    llevarRespuestaAVista(respuestaNueva);
  });
}

if (dialogoAsistente) configurarAsistente(dialogoAsistente);
