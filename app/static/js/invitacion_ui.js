// Caja compartida de invitación: plataforma y cuentas de administración.
// El token vive solo en sessionStorage mientras se recarga para actualizar la
// tabla; al mostrarlo se consume. El enlace manual usa la URL pública guardada
// o, si aún no existe, el origen actual del navegador.

const CLAVE_INVITACION = "vie_invitacion";
const DESTINO_INVITACION = "#invitacion-box";
const MENSAJE_ENLACE_COPIADO = "Enlace copiado. Si se pierde, genera uno nuevo.";
const AVISO_ENLACE_PENDIENTE = "Hay un enlace de invitación sin copiar; se perderá. ¿Continuar?";

function rutaPropia(ruta) {
  return typeof ruta === "string" && /^\/invitacion\/[A-Za-z0-9_-]+$/.test(ruta);
}

function mostrarEstadoInvitacion(texto, tipo) {
  const estado = document.getElementById("invitacion-estado");
  if (!estado) return null;
  estado.className = "alert " + tipo;
  estado.hidden = false;
  estado.textContent = texto;
  return estado;
}

function ocultarEstadoInvitacion() {
  const estado = document.getElementById("invitacion-estado");
  if (!estado) return;
  estado.className = "alert ok";
  estado.hidden = true;
  estado.textContent = "";
}

function datosInvitacion(respuesta) {
  if (!respuesta || !rutaPropia(respuesta.invitacion_url)) return null;
  const contacto = respuesta.contacto && typeof respuesta.contacto === "object"
    ? {email: String(respuesta.contacto.email || ""), whatsapp: String(respuesta.contacto.whatsapp || "")}
    : {email: "", whatsapp: ""};
  const conjunto = respuesta.conjunto && typeof respuesta.conjunto === "object"
    ? {nombre: String(respuesta.conjunto.nombre || ""), codigo: String(respuesta.conjunto.codigo || "")}
    : null;
  const envio = respuesta.envio && typeof respuesta.envio === "object"
    ? {estado: String(respuesta.envio.estado || ""), canal: respuesta.envio.canal || null, detalle: String(respuesta.envio.detalle || "")}
    : {estado: "", canal: null, detalle: ""};
  return {
    ruta: respuesta.invitacion_url,
    url_publica: typeof respuesta.url_publica === "string" ? respuesta.url_publica : "",
    contacto,
    username: String(respuesta.username || ""),
    conjunto,
    envio,
  };
}

function urlInvitacionAbsoluta(datos) {
  if (!datos || !rutaPropia(datos.ruta)) return "";
  const base = datos.url_publica ? datos.url_publica.replace(/\/+$/, "") : location.origin;
  return base + datos.ruta;
}

function textoInvitacionManual(datos) {
  const url = urlInvitacionAbsoluta(datos);
  const partes = [];
  if (datos.conjunto && datos.conjunto.nombre) {
    partes.push(datos.conjunto.nombre + (datos.conjunto.codigo ? " (código " + datos.conjunto.codigo + ")" : ""));
  }
  if (datos.username) partes.push("usuario " + datos.username);
  const identidad = partes.length ? " para " + partes.join(" · ") : "";
  return "Hola, define tu clave en VIE" + identidad + ": " + url + ". El enlace vence en 72 horas y sirve una sola vez.";
}

function textoEnvioInvitacion(envio) {
  if (!envio) return "";
  if (envio.estado === "enviado") {
    return envio.canal === "email"
      ? "Invitación enviada por correo."
      : envio.canal === "whatsapp"
        ? "Invitación enviada por WhatsApp."
        : "Invitación enviada.";
  }
  const detalle = envio.detalle ? envio.detalle.replace(/[.]+$/, "") + ". " : "";
  return "No se envió automáticamente: " + detalle + "Usa el enlace manual.";
}

function mostrarInvitacion(datos) {
  if (typeof datos === "string") datos = {ruta: datos, url_publica: "", contacto: {email: "", whatsapp: ""}, envio: {estado: ""}};
  if (!datos || !rutaPropia(datos.ruta)) return false;
  const caja = document.getElementById("invitacion-box");
  const enlace = document.getElementById("invitacion-url");
  if (!caja || !enlace) return false;
  const url = urlInvitacionAbsoluta(datos);
  if (!url) return false;
  ocultarEstadoInvitacion();
  const ancla = document.createElement("a");
  ancla.className = "link-largo";
  ancla.href = url;
  ancla.textContent = url;
  caja.hidden = false;
  enlace.replaceChildren(ancla);
  caja.dataset.invitacion = JSON.stringify(datos);

  const destinoEl = document.getElementById("invitacion-destino");
  if (destinoEl) {
    const partes = [];
    if (datos.username) partes.push("usuario " + datos.username);
    if (datos.conjunto && datos.conjunto.nombre) {
      partes.push("conjunto " + datos.conjunto.nombre + (datos.conjunto.codigo ? " (código " + datos.conjunto.codigo + ")" : ""));
    }
    destinoEl.textContent = partes.length ? "Invitación para " + partes.join(" · ") + "." : "";
    destinoEl.hidden = !partes.length;
  }

  const envioTexto = textoEnvioInvitacion(datos.envio);
  const envioEl = document.getElementById("invitacion-envio");
  if (envioEl) {
    const estadoEnvio = datos.envio && datos.envio.estado;
    envioEl.className = estadoEnvio === "enviado"
      ? "alert ok"
      : (estadoEnvio === "error" ? "alert error" : "alert alerta");
    const avisoLocal = !datos.url_publica && location.protocol !== "https:"
      ? " El enlace manual usa una dirección local o HTTP; el destinatario debe poder abrirla."
      : "";
    envioEl.textContent = envioTexto + avisoLocal;
  }

  const texto = textoInvitacionManual(datos);
  const wa = document.getElementById("compartir-whatsapp");
  if (wa) {
    if (datos.contacto && datos.contacto.whatsapp) {
      wa.href = "https://wa.me/" + encodeURIComponent(datos.contacto.whatsapp) + "?text=" + encodeURIComponent(texto);
      wa.hidden = false;
    } else {
      wa.removeAttribute("href");
      wa.hidden = true;
    }
  }
  const correo = document.getElementById("compartir-email");
  if (correo) {
    if (datos.contacto && datos.contacto.email) {
      const asunto = "Define tu clave en VIE";
      correo.href = "mailto:" + datos.contacto.email + "?subject=" + encodeURIComponent(asunto) + "&body=" + encodeURIComponent(texto);
      correo.hidden = false;
    } else {
      correo.removeAttribute("href");
      correo.hidden = true;
    }
  }
  return true;
}

function olvidarPendiente() {
  try {
    sessionStorage.removeItem(CLAVE_INVITACION);
  } catch (error) {
    return false;
  }
  return true;
}

function hayPendiente() {
  try {
    return Boolean(sessionStorage.getItem(CLAVE_INVITACION));
  } catch (error) {
    return false;
  }
}

function leerPendiente() {
  try {
    const crudo = sessionStorage.getItem(CLAVE_INVITACION);
    if (!crudo) return null;
    const datos = JSON.parse(crudo);
    return datos && rutaPropia(datos.ruta) ? datos : null;
  } catch (error) {
    return null;
  }
}

function entregarInvitacion(datos) {
  const payload = typeof datos === "string" ? {ruta: datos, url_publica: "", contacto: {email: "", whatsapp: ""}, envio: {estado: ""}} : datos;
  if (!payload || !rutaPropia(payload.ruta)) {
    alert("No se recibió un enlace de invitación válido; genera uno nuevo.");
    return;
  }
  try {
    sessionStorage.setItem(CLAVE_INVITACION, JSON.stringify(payload));
  } catch (error) {
    olvidarPendiente();
    if (!mostrarInvitacion(payload)) {
      alert("No se pudo mostrar el enlace de invitación; genera uno nuevo.");
      return;
    }
    mostrarEstadoInvitacion("Copia el enlace ahora: no se conservará al recargar la página.", "error");
    irAlResultado(DESTINO_INVITACION, {enfocar: false});
    const boton = document.getElementById("copiar-invitacion");
    if (boton) boton.focus({preventScroll: true});
    return;
  }
  recordarDestino(DESTINO_INVITACION);
  location.reload();
}

function procesarInvitacion(respuesta, mensajeSinEnlace) {
  const datos = datosInvitacion(respuesta);
  if (!datos) {
    alert(mensajeSinEnlace);
    location.reload();
    return;
  }
  entregarInvitacion(datos);
}

const pendienteInvitacion = leerPendiente();
if (pendienteInvitacion) {
  olvidarPendiente();
  if (!mostrarInvitacion(pendienteInvitacion)) {
    alert("No se pudo mostrar el enlace de invitación guardado; genera uno nuevo.");
  }
}

document.addEventListener("vie-destino-listo", evento => {
  if (!evento.detail || evento.detail.destino !== DESTINO_INVITACION) return;
  evento.preventDefault();
  const boton = document.getElementById("copiar-invitacion");
  if (boton) boton.focus({preventScroll: true});
});

const botonCopiarInvitacion = document.getElementById("copiar-invitacion");
if (botonCopiarInvitacion) {
  botonCopiarInvitacion.addEventListener("click", async () => {
    const caja = document.getElementById("invitacion-box");
    if (!caja || !caja.dataset.invitacion) {
      alert("No hay un enlace para copiar.");
      return;
    }
    let datos;
    try {
      datos = JSON.parse(caja.dataset.invitacion);
    } catch (error) {
      alert("No hay un enlace para copiar.");
      return;
    }
    const url = urlInvitacionAbsoluta(datos);
    if (!url) {
      alert("No hay un enlace para copiar.");
      return;
    }
    try {
      await navigator.clipboard.writeText(url);
    } catch (error) {
      alert("No se pudo copiar; selecciona el enlace a mano.");
      return;
    }
    const estado = mostrarEstadoInvitacion(MENSAJE_ENLACE_COPIADO, "ok");
    if (estado) irAlResultado(estado, {enfocar: false});
  });
}
