// Asistente de soporte: se abre desde el botón del menú flotante.
// El estado visible vive en data-* del diálogo y en el DOM; el servidor es la
// única fuente del cupo diario y de las referencias válidas de la wiki.

const dialogoAsistente = document.getElementById("dialogo-asistente");
const URL_ESTADO_ASISTENTE = "/api/asistente/estado";
const URL_PREGUNTA_ASISTENTE = "/api/asistente/pregunta";
const CABECERAS_JSON = {"Content-Type": "application/json"};
const TEXTO_SIN_COBERTURA = window.t("js.asistente.no_cobertura");
const TEXTO_NO_DISPONIBLE = window.t("js.asistente.no_disponible");
const TEXTO_DESACTIVADO = window.t("js.asistente.desactivado");
const TEXTO_CUPO_AGOTADO = window.t("js.asistente.cupo_agotado");
const TEXTO_AYUDA_SOPORTE = window.t("js.asistente.ayuda_soporte");

function esPantallaTactil() {
  return Boolean(window.matchMedia && window.matchMedia("(pointer: coarse)").matches);
}

function objetoJson(valor) {
  return valor && typeof valor === "object" && !Array.isArray(valor) ? valor : {};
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
      segmentos = url.pathname.split("/").map(decodeURIComponent);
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
  enlace.textContent = window.t("js.asistente.soporte_enlace");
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
  if (!botonAbrir || !form || !campo || !enviar || !lista || !estado || !error) return;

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

  function bloquearSesionVencida(enfocar) {
    dialogo.dataset.estado = "error";
    form.hidden = true;
    campo.readOnly = true;
    enviar.disabled = true;
    mostrarError(window.t("js.asistente.sesion_expirada"));
    if (enfocar) enfocarCierre();
  }

  function manejarErrorRespuesta(respuesta, datos, respaldo, opciones = {}) {
    if (respuesta.status === 401) {
      bloquearSesionVencida(opciones.enfocarCierre === true);
      return true;
    }
    if (opciones.soloSesion || respuesta.ok) return false;
    if (opciones.marcarEstado) {
      dialogo.dataset.estado = "error";
      form.hidden = true;
      campo.readOnly = true;
      enviar.disabled = true;
    }
    mostrarError(mensajeDeRespuesta(datos, respaldo));
    if (opciones.enfocarCierre) enfocarCierre();
    return true;
  }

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
    dialogo.dataset.estado = disponible ? "listo" : (motivo || "no_disponible");
    const enfocar = opciones.enfocar !== false;
    if (!disponible) {
      const texto = motivo === "desactivado"
        ? TEXTO_DESACTIVADO
        : (motivo === "cupo_agotado" ? TEXTO_CUPO_AGOTADO : TEXTO_NO_DISPONIBLE);
      const conservar = opciones.conservarCompositor === true || motivo === "cupo_agotado";
      form.hidden = !conservar;
      campo.disabled = false;
      campo.readOnly = conservar;
      enviar.disabled = conservar && motivo !== "cupo_agotado";
      mostrarEstado(texto, true);
      if (enfocar) enfocarCierre();
      return;
    }
    form.hidden = false;
    campo.disabled = false;
    campo.readOnly = false;
    enviar.disabled = false;
    ocultarEstado();
    if (enfocar) {
      if (esPantallaTactil()) enfocarCierre();
      else campo.focus({preventScroll: true});
    }
  }

  async function cargarEstado() {
    dialogo.dataset.estado = "cargando";
    ocultarEstado();
    ocultarError();
    let respuesta;
    try {
      respuesta = await fetch(URL_ESTADO_ASISTENTE);
    } catch {
      dialogo.dataset.estado = "error";
      form.hidden = true;
      campo.readOnly = true;
      enviar.disabled = true;
      mostrarError(AVISO_SIN_CONEXION);
      enfocarCierre();
      return;
    }
    const datos = objetoJson(await leerJson(respuesta));
    if (manejarErrorRespuesta(respuesta, datos, window.t("js.asistente.estado_error"), {
      enfocarCierre: true,
      marcarEstado: true
    })) return;
    aplicarEstado(datos);
  }

  function agregarRespuesta(respuesta) {
    const datos = objetoJson(respuesta);
    const referencias = Array.isArray(datos.referencias) ? datos.referencias : [];
    const baseWiki = dialogo.dataset.wikiUrlBase || "";
    const validas = [];
    referencias.forEach((referencia) => {
      if (!referencia || typeof referencia !== "object") return;
      const url = urlWikiSegura(referencia.url, baseWiki);
      if (!url) return;
      const titulo = typeof referencia.titulo === "string" && referencia.titulo.trim()
        ? referencia.titulo.trim()
        : (typeof referencia.slug === "string" ? referencia.slug.trim() : "");
      if (!titulo) return;
      validas.push({url, titulo});
    });
    const sinCobertura = Boolean(datos.sin_cobertura);
    const texto = typeof datos.texto === "string" && datos.texto.trim() ? datos.texto.trim() : "";
    const textoFinal = sinCobertura ? TEXTO_SIN_COBERTURA : (texto || TEXTO_SIN_COBERTURA);
    const nodo = crearMensaje(lista, "asistente", textoFinal);
    if (sinCobertura) {
      nodo.appendChild(crearAvisoSoporte(TEXTO_AYUDA_SOPORTE));
      return nodo;
    }
    if (!validas.length) return nodo;
    const ul = document.createElement("ul");
    ul.className = "asistente-referencias";
    ul.setAttribute("aria-label", window.t("js.asistente.referencias_aria"));
    validas.forEach((referencia) => {
      const item = document.createElement("li");
      const enlace = document.createElement("a");
      enlace.href = referencia.url;
      enlace.target = "_blank";
      enlace.rel = "noopener noreferrer";
      enlace.textContent = referencia.titulo;
      item.appendChild(enlace);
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

  function terminarEnvio(habilitar = false) {
    dialogo.dataset.enviando = "0";
    form.removeAttribute("aria-busy");
    enviar.disabled = !habilitar;
  }

  function bloquearPorCupo() {
    aplicarEstado(
      {disponible: false, motivo: "cupo_agotado"},
      {conservarCompositor: true, enfocar: false}
    );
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
    const toggle = document.getElementById("menu-toggle");
    if (toggle && toggle.isConnected) toggle.focus({preventScroll: true});
  });

  campo.addEventListener("keydown", (evento) => {
    if (evento.key !== "Enter" || evento.shiftKey || evento.isComposing) return;
    evento.preventDefault();
    if (typeof form.requestSubmit === "function") form.requestSubmit();
    else form.dispatchEvent(new Event("submit", {cancelable: true, bubbles: true}));
  });

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (dialogo.dataset.enviando === "1") return;
    if (dialogo.dataset.estado !== "listo") {
      if (["error", "cargando", "cupo_agotado"].includes(dialogo.dataset.estado)) {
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
      mostrarError(window.t("js.asistente.pregunta_larga", {max: campo.maxLength}));
      return;
    }
    ocultarError();
    dialogo.dataset.enviando = "1";
    form.setAttribute("aria-busy", "true");
    enviar.disabled = true;
    let respuesta;
    try {
      respuesta = await fetch(URL_PREGUNTA_ASISTENTE, {
        method: "POST",
        headers: CABECERAS_JSON,
        body: JSON.stringify({pregunta})
      });
    } catch {
      terminarEnvio(true);
      dialogo.dataset.estado = "error";
      campo.readOnly = true;
      mostrarError(AVISO_SIN_CONEXION);
      return;
    }
    const datos = objetoJson(await leerJson(respuesta));
    terminarEnvio(true);
    if (manejarErrorRespuesta(respuesta, datos, window.t("js.asistente.envio_error"), {
      marcarEstado: true,
      enfocarCierre: false,
      soloSesion: true
    })) return;
    if (datos.motivo === "cupo_agotado" || (respuesta.status === 429 && !datos.motivo)) {
      bloquearPorCupo();
      return;
    }
    if (!respuesta.ok) {
      const motivo = typeof datos.motivo === "string" ? datos.motivo : "";
      const mensaje = mensajeDeRespuesta(datos, window.t("js.asistente.envio_error"));
      if (motivo === "desactivado" || motivo === "sin_api_key") {
        const actual = objetoJson(datos.estado);
        aplicarEstado(Object.keys(actual).length ? actual : {disponible: false, motivo}, {enfocar: false});
        return;
      }
      if (motivo === "demasiados_intentos") {
        dialogo.dataset.estado = "listo";
        mostrarError(mensaje);
        return;
      }
      if (motivo === "fuente_no_disponible" || motivo === "modelo_error") {
        dialogo.dataset.estado = "error";
        form.hidden = false;
        campo.readOnly = false;
        mostrarError(mensaje || window.t("js.asistente.modelo_error"));
        return;
      }
      dialogo.dataset.estado = "error";
      mostrarError(mensaje);
      return;
    }
    const respuestaObj = objetoJson(datos.respuesta);
    if (typeof respuestaObj.texto !== "string" && typeof respuestaObj.sin_cobertura !== "boolean") {
      dialogo.dataset.estado = "listo";
      mostrarError(window.t("js.asistente.respuesta_incompleta"));
      return;
    }
    crearMensaje(lista, "usuario", pregunta);
    const respuestaNueva = agregarRespuesta(respuestaObj);
    campo.value = "";
    const estadoNuevo = objetoJson(datos.estado);
    if (estadoNuevo.cupo_agotado) bloquearPorCupo();
    llevarRespuestaAVista(respuestaNueva);
  });
}

if (dialogoAsistente) configurarAsistente(dialogoAsistente);
