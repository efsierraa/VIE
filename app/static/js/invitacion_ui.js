// Caja compartida de invitación: plataforma y cuentas de administración.
// El token vive solo en sessionStorage mientras se recarga para actualizar la
// tabla; al mostrarlo se consume. El enlace manual usa la URL pública guardada
// o, si aún no existe, el origen actual del navegador.

const CLAVE_INVITACION = "vie_invitacion";
const DESTINO_INVITACION = "#invitacion-box";

function rutaPropia(ruta) {
  return (
    typeof ruta === "string" && /^\/invitacion\/[A-Za-z0-9_-]+$/.test(ruta)
  );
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

function normalizarInvitacion(datos) {
  if (typeof datos === "string") datos = { ruta: datos };
  if (!datos || typeof datos !== "object") return null;
  const contacto =
    datos.contacto && typeof datos.contacto === "object"
      ? {
          email: String(datos.contacto.email || ""),
          whatsapp: String(datos.contacto.whatsapp || ""),
        }
      : { email: "", whatsapp: "" };
  const conjunto =
    datos.conjunto && typeof datos.conjunto === "object"
      ? {
          nombre: String(datos.conjunto.nombre || ""),
          codigo: String(datos.conjunto.codigo || ""),
        }
      : null;
  const envio =
    datos.envio && typeof datos.envio === "object"
      ? {
          estado: String(datos.envio.estado || ""),
          canal: datos.envio.canal || null,
          detalle: String(datos.envio.detalle || ""),
        }
      : { estado: "", canal: null, detalle: "" };
  return {
    ruta: typeof datos.ruta === "string" ? datos.ruta : "",
    url_publica: typeof datos.url_publica === "string" ? datos.url_publica : "",
    contacto,
    username: String(datos.username || ""),
    conjunto,
    envio,
  };
}

function datosInvitacion(respuesta) {
  if (!respuesta || typeof respuesta !== "object") return null;
  const datos = normalizarInvitacion({
    ruta: respuesta.invitacion_url,
    url_publica: respuesta.url_publica,
    contacto: respuesta.contacto,
    username: respuesta.username,
    conjunto: respuesta.conjunto,
    envio: respuesta.envio,
  });
  return datos && rutaPropia(datos.ruta) ? datos : null;
}

function urlInvitacionAbsoluta(datos) {
  if (!datos || !rutaPropia(datos.ruta)) return "";
  const guardada =
    typeof datos.url_publica === "string"
      ? datos.url_publica.replace(/\/+$/, "")
      : "";
  const base = /^https?:\/\//i.test(guardada) ? guardada : location.origin;
  return base + datos.ruta;
}

function textoInvitacionManual(datos) {
  const url = urlInvitacionAbsoluta(datos);
  const partes = [];
  if (datos.conjunto && datos.conjunto.nombre) {
    partes.push(
      datos.conjunto.nombre +
        (datos.conjunto.codigo
          ? window.t("js.invitacion.codigo_sufijo", {
              codigo: datos.conjunto.codigo,
            })
          : ""),
    );
  }
  if (datos.username)
    partes.push(window.t("js.invitacion.usuario", { usuario: datos.username }));
  const identidad = partes.length
    ? window.t("js.invitacion.para", { partes: partes.join(" · ") })
    : "";
  return window.t("js.invitacion.hola", { identidad, url });
}

function textoEnvioInvitacion(envio) {
  if (!envio) return "";
  if (envio.estado === "enviado") {
    const porCanal = {
      email: window.t("js.invitacion.enviada_correo"),
      whatsapp: window.t("js.invitacion.enviada_whatsapp"),
    };
    return porCanal[envio.canal] || window.t("js.invitacion.enviada");
  }
  const detalle = envio.detalle
    ? envio.detalle.replace(/[.]+$/, "") + ". "
    : "";
  return window.t("js.invitacion.no_enviada", { detalle });
}

function mostrarInvitacion(datos) {
  datos = normalizarInvitacion(datos);
  if (!datos || !rutaPropia(datos.ruta)) return false;
  const caja = document.getElementById("invitacion-box");
  const enlace = document.getElementById("invitacion-url");
  if (!caja || !enlace) return false;
  const url = urlInvitacionAbsoluta(datos);
  ocultarEstadoInvitacion();
  const ancla = document.createElement("a");
  ancla.className = "link-largo";
  ancla.href = url;
  ancla.textContent = url;
  caja.hidden = false;
  enlace.replaceChildren(ancla);

  const destinoEl = document.getElementById("invitacion-destino");
  if (destinoEl) {
    const partes = [];
    if (datos.username)
      partes.push(
        window.t("js.invitacion.usuario", { usuario: datos.username }),
      );
    if (datos.conjunto && datos.conjunto.nombre) {
      partes.push(
        window.t("js.invitacion.conjunto", { nombre: datos.conjunto.nombre }) +
          (datos.conjunto.codigo
            ? window.t("js.invitacion.codigo_sufijo", {
                codigo: datos.conjunto.codigo,
              })
            : ""),
      );
    }
    destinoEl.textContent = partes.length
      ? window.t("js.invitacion.para_destino", { partes: partes.join(" · ") })
      : "";
    destinoEl.hidden = !partes.length;
  }

  const envioTexto = textoEnvioInvitacion(datos.envio);
  const envioEl = document.getElementById("invitacion-envio");
  if (envioEl) {
    const estadoEnvio = datos.envio.estado;
    let claseEnvio = "alert alerta";
    if (estadoEnvio === "enviado") claseEnvio = "alert ok";
    else if (estadoEnvio === "error") claseEnvio = "alert error";
    envioEl.className = claseEnvio;
    const avisoLocal = !datos.url_publica
      ? window.t("js.invitacion.aviso_origen")
      : "";
    envioEl.textContent = envioTexto + avisoLocal;
  }

  const texto = textoInvitacionManual(datos);
  const wa = document.getElementById("compartir-whatsapp");
  if (wa) {
    const numero = String(datos.contacto.whatsapp || "").replace(/\D/g, "");
    if (numero) {
      wa.href =
        "https://wa.me/" + numero + "?text=" + encodeURIComponent(texto);
      wa.hidden = false;
    } else {
      wa.removeAttribute("href");
      wa.hidden = true;
    }
  }
  const correo = document.getElementById("compartir-email");
  if (correo) {
    const email = String(datos.contacto.email || "").trim();
    const separador = email.lastIndexOf("@");
    if (separador > 0 && email.indexOf("@") === separador) {
      const asunto = window.t("js.invitacion.asunto");
      const destino =
        encodeURIComponent(email.slice(0, separador)) +
        "@" +
        encodeURIComponent(email.slice(separador + 1));
      correo.href =
        "mailto:" +
        destino +
        "?subject=" +
        encodeURIComponent(asunto) +
        "&body=" +
        encodeURIComponent(texto);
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
    // Sin sessionStorage no hay nada que limpiar.
  }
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
    if (datos && rutaPropia(datos.ruta)) return datos;
    olvidarPendiente();
    return null;
  } catch (error) {
    olvidarPendiente();
    return null;
  }
}

function enfocarBotonCopiar() {
  const boton = document.getElementById("copiar-invitacion");
  if (boton) boton.focus({ preventScroll: true });
}

// alFallar permite al llamador persistir destino/aviso (sessionStorage) antes
// de la recarga; no debe devolver estado en memoria que la recarga descarte.
function entregarInvitacion(datos, alFallar) {
  const payload = normalizarInvitacion(datos);
  if (!payload || !rutaPropia(payload.ruta)) {
    alert(window.t("js.invitacion.invalido"));
    if (typeof alFallar === "function") alFallar();
    location.reload();
    return;
  }
  try {
    sessionStorage.setItem(CLAVE_INVITACION, JSON.stringify(payload));
  } catch (error) {
    olvidarPendiente();
    if (!mostrarInvitacion(payload)) {
      alert(window.t("js.invitacion.no_mostrar"));
      if (typeof alFallar === "function") alFallar();
      location.reload();
      return;
    }
    mostrarEstadoInvitacion(window.t("js.invitacion.copia_ahora"), "error");
    irAlResultado(DESTINO_INVITACION, { enfocar: false });
    enfocarBotonCopiar();
    return;
  }
  recordarDestino(DESTINO_INVITACION);
  location.reload();
}

function procesarInvitacion(respuesta, mensajeSinEnlace, alFallar) {
  const datos = datosInvitacion(respuesta);
  if (!datos) {
    alert(mensajeSinEnlace);
    if (typeof alFallar === "function") alFallar();
    location.reload();
    return;
  }
  entregarInvitacion(datos, alFallar);
}

const pendienteInvitacion = leerPendiente();
if (pendienteInvitacion) {
  olvidarPendiente();
  if (!mostrarInvitacion(pendienteInvitacion)) {
    alert(window.t("js.invitacion.guardado_no_mostrar"));
  }
}

document.addEventListener("vie-destino-listo", (evento) => {
  if (!evento.detail || evento.detail.destino !== DESTINO_INVITACION) return;
  evento.preventDefault();
  enfocarBotonCopiar();
});

const botonCopiarInvitacion = document.getElementById("copiar-invitacion");
if (botonCopiarInvitacion) {
  botonCopiarInvitacion.addEventListener("click", async () => {
    const ancla = document.querySelector("#invitacion-url a");
    const url = ancla ? ancla.href : "";
    if (!url) {
      alert(window.t("js.invitacion.no_hay_enlace"));
      return;
    }
    if (
      !navigator.clipboard ||
      typeof navigator.clipboard.writeText !== "function"
    ) {
      alert(window.t("js.invitacion.no_copiar"));
      return;
    }
    try {
      await navigator.clipboard.writeText(url);
    } catch (error) {
      alert(window.t("js.invitacion.no_copiar"));
      return;
    }
    const estado = mostrarEstadoInvitacion(
      window.tSeguro("js.invitacion.enlace_copiado"),
      "ok",
    );
    if (estado) irAlResultado(estado, { enfocar: false });
  });
}
