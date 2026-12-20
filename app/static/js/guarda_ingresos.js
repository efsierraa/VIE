// Ingresos: escáner, modos y entrada manual
let mode = "entrada";
let scanner = null;
let procesandoCamara = false;
let reintentoCamara = null;
let tokenFallido = null;
let procesandoLectorUsb = false;
let capturadorLectorUsb = null;

function textoLectorUsb() {
  return mode === "entrada" ? TEXTOS_LECTOR_USB.entrada : TEXTOS_LECTOR_USB.salida;
}

function reiniciarEstadoCamara() {
  clearTimeout(reintentoCamara);
  reintentoCamara = null;
  procesandoCamara = false;
  tokenFallido = null;
}

function setMode(m) {
  mode = m;
  const entrada = document.getElementById("mode-entrada");
  const salida = document.getElementById("mode-salida");
  if (entrada) {
    entrada.classList.toggle("active", m === "entrada");
    entrada.setAttribute("aria-pressed", String(m === "entrada"));
  }
  if (salida) {
    salida.classList.toggle("active", m === "salida");
    salida.setAttribute("aria-pressed", String(m === "salida"));
  }
  actualizarEstadoLectorUsb(textoLectorUsb());
}
const botonModoEntrada = document.getElementById("mode-entrada");
const botonModoSalida = document.getElementById("mode-salida");
if (botonModoEntrada) botonModoEntrada.onclick = () => setMode("entrada");
if (botonModoSalida) botonModoSalida.onclick = () => setMode("salida");

async function detenerCamaraVisitante(aviso = "") {
  if (!scanner) {
    reiniciarEstadoCamara();
    if (aviso) mostrarAvisoCamara(aviso);
    return;
  }
  const detector = scanner;
  scanner = null;
  reiniciarEstadoCamara();
  try {
    await cerrarEscaner(detector, {btnDetener: "#btn-detener-camara", btnAbrir: "#btn-cam", contenedor: "#reader"});
  } catch (err) {
    console.error("cerrar escáner:", err);
  }
  if (aviso) mostrarAvisoCamara(aviso);
}

async function procesarLecturaLectorUsb(texto) {
  const limpio = String(texto || "").trim();
  if (!limpio || procesandoLectorUsb) return;
  // Un lector 2D puede enviar el PDF417/QR de una cédula al campo de identificación enfocado.
  if (window.Identificacion && Identificacion.recibirLectura(limpio)) return;
  const input = document.getElementById("token-input");
  procesandoLectorUsb = true;
  try {
    await detenerCamaraVisitante();
    actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_PROCESANDO);
    const resultado = await procesarCodigoPorteria(limpio);
    if (resultado === true) {
      if (input) input.value = "";
      actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_LISTO);
    } else if (resultado === "ocupado") {
      if (capturadorLectorUsb && typeof capturadorLectorUsb.reiniciarDedupe === "function") {
        capturadorLectorUsb.reiniciarDedupe();
      }
      actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_OCUPADO);
    } else if (resultado === "terminal") {
      actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_RECHAZADO);
    } else {
      actualizarEstadoLectorUsb(textoLectorUsb());
    }
  } catch (err) {
    console.error("procesar lectura USB de pases:", err);
    actualizarEstadoLectorUsb(textoLectorUsb());
  } finally {
    procesandoLectorUsb = false;
  }
}

document.getElementById("token-form").addEventListener("submit", async e => {
  e.preventDefault();
  if (procesandoLectorUsb) {
    actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_OCUPADO);
    return;
  }
  const input = document.getElementById("token-input");
  if (!input) return;
  const raw = input.value.trim();
  if (!raw) return;
  procesandoLectorUsb = true;
  actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_PROCESANDO);
  let resultado = "reintentar";
  try {
    resultado = await procesarCodigoPorteria(raw);
  } catch (err) {
    console.error("procesar código de pase:", err);
    show('<p class="alert error">No se pudo procesar el código. Intenta de nuevo.</p>');
  } finally {
    procesandoLectorUsb = false;
  }
  if (resultado === true) {
    input.value = "";
    actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_LISTO);
  } else if (resultado === "ocupado") {
    if (capturadorLectorUsb && typeof capturadorLectorUsb.reiniciarDedupe === "function") {
      capturadorLectorUsb.reiniciarDedupe();
    }
    actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_OCUPADO);
  } else if (resultado === "terminal") {
    actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_RECHAZADO);
  } else {
    actualizarEstadoLectorUsb(textoLectorUsb());
  }
});

document.getElementById("btn-cam").addEventListener("click", async () => {
  if (scanner) return;
  if (typeof iniciarEscanerAmbos !== "function"
    || typeof crearManejadorErroresEscaneo !== "function"
    || typeof TEXTO_ERROR_ESCANEO_MANUAL !== "string") {
    show('<p class="alert error">No se pudo cargar el lector de cámara. Recarga la página e inténtalo de nuevo.</p>');
    return;
  }
  reiniciarEstadoCamara();
  ocultarAvisoCamara();
  try {
    const alEscanear = async text => {
      const token = text.trim();
      if (!scanner || !token || procesandoCamara || token === tokenFallido) return;
      const lector = scanner;
      procesandoCamara = true;
      try {
        await lector.pause(true);
      } catch (err) {
        console.error("pausar cámara:", err);
        // Si la pausa falla, la cámara sigue leyendo este mismo QR: ignorarlo
        // hasta que el visitante se retire evita reintentos en cada frame.
        tokenFallido = token;
        procesandoCamara = false;
        return;
      }
      let resultado = "reintentar";
      try {
        resultado = await procesarCodigoPorteria(token);
      } catch (err) {
        console.error("procesar QR:", err);
        show('<p class="alert error">No se pudo procesar el código. Intenta de nuevo.</p>');
      }
      if (scanner !== lector) return;  // el operador cerró el visor mientras esperaba
      if (resultado === true) {
        // El acierto cierra el visor.
        scanner = null;
        reiniciarEstadoCamara();
        await cerrarEscaner(lector, {btnDetener: "#btn-detener-camara", btnAbrir: "#btn-cam", contenedor: "#reader"});
        return;
      }
      if (resultado === "terminal") {
        // Un 4xx no cambia al repetir: se cierra y la persona decide si digita
        // el código. El error no mueve el foco ni la vista.
        scanner = null;
        reiniciarEstadoCamara();
        await cerrarEscaner(lector, {btnDetener: "#btn-detener-camara", btnAbrir: "#btn-cam", contenedor: "#reader"});
        return;
      }
      // Un fallo transitorio no cierra el visor: el mismo QR se ignora hasta retirarlo.
      tokenFallido = token;
      clearTimeout(reintentoCamara);
      reintentoCamara = setTimeout(async () => {
        reintentoCamara = null;
        if (scanner !== lector) return;
        try { await lector.resume(); } catch (err) { console.error("reanudar cámara:", err); }
        finally { if (scanner === lector) procesandoCamara = false; }
      }, MS_REINTENTO_CAMARA);
    };
    // Depende de porteria.js (cargado antes en guarda.html): TEXTO_ERROR_* y
    // crearManejadorErroresEscaneo.
    const reporteErrores = crearManejadorErroresEscaneo({
      etiqueta: "ingresos",
      alErrorResultado: () => mostrarAvisoCamara(TEXTO_ERROR_ESCANEO_MANUAL),
      alSuperarLimite: () => {
        procesandoCamara = false;
        void detenerCamaraVisitante(TEXTO_ERROR_ESCANEO_MANUAL);
      },
    });
    const inicio = await iniciarEscanerAmbos(
      "reader",
      {fps: 10, qrbox: 250},
      alEscanear,
      (nuevo) => { scanner = nuevo; },
      {
        alResultado: reporteErrores.alResultado,
        alError: reporteErrores.alError,
      }
    );
    if (!inicio || !inicio.escaner || !scanner) {
      const fallido = scanner;
      scanner = null;
      reiniciarEstadoCamara();
      try {
        await cerrarEscaner(fallido, {btnDetener: "#btn-detener-camara", btnAbrir: "#btn-cam", contenedor: "#reader"});
      } catch (cerrarErr) { console.error("cerrar escáner:", cerrarErr); }
      show('<p class="alert error">No se pudo iniciar la cámara. Usa el código pegado o la entrada manual.</p>');
      return;
    }
    if (inicio.aviso) mostrarAvisoCamara(inicio.aviso);
    document.getElementById("btn-cam").disabled = true;
    document.getElementById("btn-cam").setAttribute("aria-expanded", "true");
    document.getElementById("btn-detener-camara").classList.remove("hidden");
  } catch (err) {
    const fallido = scanner;
    scanner = null;
    reiniciarEstadoCamara();
    try {
      await cerrarEscaner(fallido, {btnDetener: "#btn-detener-camara", btnAbrir: "#btn-cam", contenedor: "#reader"});
    } catch (cerrarErr) { console.error("cerrar escáner:", cerrarErr); }
    show('<p class="alert error">No se pudo iniciar la cámara. Usa el código pegado o la entrada manual.</p>');
  }
});

// Detener la cámara con la ✕ de la esquina
document.getElementById("btn-detener-camara").addEventListener("click", async () => {
  await detenerCamaraVisitante();
});

document.getElementById("manual-form").addEventListener("submit", async e => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target).entries());
  let docManual = null;
  try {
    docManual = window.Identificacion ? Identificacion.leer(e.target) : null;
  } catch (err) {
    console.error("leer identificación:", err);
    show('<p class="alert error">No se pudo leer la identificación del formulario. Inténtalo de nuevo.</p>');
    return;
  }
  if (!docManual || !docManual.numero) {
    if (window.Identificacion) {
      Identificacion.marcarError(e.target, "Escribe el número del documento.");
    } else {
      show('<p class="alert error">Falta el número del documento.</p>');
    }
    return;
  }
  if (!window.Identificacion || !Identificacion.evidenciaPresente(docManual)) {
    if (window.Identificacion) {
      Identificacion.marcarError(e.target, "Falta evidencia: escanea el código del documento o toma una foto de soporte.");
    } else {
      show('<p class="alert error">Falta evidencia: escanea el código del documento o toma una foto de soporte.</p>');
    }
    return;
  }
  data.id_tipo = docManual.tipo;
  data.id_number = docManual.numero;
  data.id_metodo = docManual.metodo;
  data.id_firma = docManual.firma;
  if (docManual.contenido) data.id_contenido = docManual.contenido;
  else delete data.id_contenido;
  if (docManual.foto) data.id_foto_b64 = docManual.foto;
  else delete data.id_foto_b64;
  let r;
  let j;
  try {
    r = await fetch("/api/visits/manual", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)});
    j = await leerJson(r);
  } catch (error) {
    console.error("entrada manual:", error);
    show('<p class="alert error">No se pudo registrar la entrada. ' + AVISO_SIN_CONEXION + '</p>');
    return;
  }
  if (r.ok && j.ok && j.visit && typeof j.qr_data_uri === "string") {
    const v = j.visit;
    const texto = "Pase de ingreso VIE\n" +
      "Visitante: " + v.visitor_name + "\n" +
      "Asunto: " + v.subject + "\n" +
      "Torre " + v.tower + " — Apto " + v.apartment + "\n" +
      "Código para portería: " + v.short_code + "\n" +
      "Vigente 1 hora. Un solo uso.";
    const btnWa = '<button type="button" class="button" id="btn-wa-manual">Enviar por WhatsApp</button>';
    const claseFormato = j.formato_codigo === "barras" ? ' class="formato-barras"' : "";
    show('<p class="alert ok">' + esc(j.message) + '. Entrega el pase al visitante:</p>' +
      '<div class="qr-box"><img src="' + j.qr_data_uri + '" alt="Código del pase"' + claseFormato + '></div>' +
      '<p class="short-code">Código para portería: <strong>' + esc(v.short_code) + '</strong></p>' +
      '<p class="hint">El pase es válido por 1 hora: sirve para marcar la salida y, si nadie la marca, se marca sola al vencer. Para visitas más largas, un residente debe registrarlo.</p>' +
      '<div class="row">' + btnWa + '<a class="button" download="pase-vie-' + esc(v.short_code) + '.png" href="' + j.qr_data_uri + '">Descargar código</a></div>');
    e.target.reset();
    if (window.Identificacion) Identificacion.reiniciar(e.target);
    sincronizarRolVisitante(document.getElementById("rol-manual"), document.getElementById("rol-manual-otro-campo"));
    document.getElementById("btn-wa-manual").addEventListener("click", () => enviarPaseWhatsapp(j.qr_data_uri, texto, "pase-vie-" + v.short_code + ".png"));
  } else {
    const mensaje = j.detail || "No se pudo registrar la entrada. Inténtalo de nuevo.";
    show('<p class="alert error">' + esc(mensaje) + '</p>');
  }
});

// Ver y reenviar el pase de una visita activa (pendiente o dentro)
const paseCard = document.getElementById("pase-card");
if (paseCard) {
  document.querySelectorAll("[data-verqr]").forEach(btn => btn.addEventListener("click", async () => {
    let r;
    let j;
    try {
      r = await fetch("/api/visits/" + btn.dataset.verqr + "/pass");
      j = await leerJson(r);
    } catch (error) {
      console.error("abrir pase:", error);
      alert("No se pudo abrir el pase. " + AVISO_SIN_CONEXION);
      return;
    }
    if (!(r.ok && j.ok && j.visit && typeof j.qr_data_uri === "string")) {
      alert(j.detail || "No se pudo abrir el pase");
      return;
    }
    const v = j.visit;
    const paseImg = document.getElementById("pase-img");
    paseImg.src = j.qr_data_uri;
    aplicarFormatoCodigoImg(paseImg, j.formato_codigo);
    document.getElementById("pase-codigo").textContent = v.short_code;
    document.getElementById("pase-descargar").href = j.qr_data_uri;
    document.getElementById("pase-descargar").download = "pase-vie-" + v.short_code + ".png";
    const texto = "Pase de ingreso VIE\n" +
      "Visitante: " + v.visitor_name + "\n" +
      "Asunto: " + v.subject + "\n" +
      "Torre " + v.tower + " — Apto " + v.apartment + "\n" +
      "Código para portería: " + v.short_code + "\n" +
      "Un solo uso.";
    const wa = document.getElementById("pase-wa");
    wa.onclick = () => enviarPaseWhatsapp(j.qr_data_uri, texto, "pase-vie-" + v.short_code + ".png");
    paseCard.classList.remove("hidden");
    irAlResultado(paseCard);
  }));
}

// Edición de ingresos manuales (gracia de 1 hora)
const editCard = document.getElementById("edit-visita-card");
const editForm = document.getElementById("edit-visita-form");
if (editCard && editForm) {
  document.querySelectorAll("[data-editar-visita]").forEach(btn => btn.addEventListener("click", () => {
    editForm.dataset.uuid = btn.dataset.editarVisita;
    document.getElementById("edit-v-nombres").value = btn.dataset.nombres || "";
    document.getElementById("edit-v-apellidos").value = btn.dataset.apellidos || "";
    document.getElementById("edit-v-asunto").value = btn.dataset.asunto || "";
    if (window.Identificacion) {
      Identificacion.establecer(editForm, {
        tipo: btn.dataset.idtipo || "CC",
        numero: btn.dataset.idnum || "",
        evidenciaPrevia: btn.dataset.idmetodo || "",
        fotoUrl: btn.dataset.fotoUrl || "",
      });
    } else {
      document.getElementById("edit-v-id").value = btn.dataset.idnum || "";
    }
    const editCel = document.getElementById("edit-v-cel");
    editCel.value = btn.dataset.cel || "";
    editCel.required = ["pendiente", "dentro"].includes(btn.dataset.estado || "pendiente");
    const rol = document.getElementById("edit-v-rol");
    const rolOtro = document.getElementById("edit-v-rol-otro");
    rol.value = btn.dataset.rol || "visitante";
    rolOtro.value = btn.dataset.rolOtro || "";
    sincronizarRolVisitante(rol, document.getElementById("edit-v-rol-otro-campo"));
    document.getElementById("edit-v-torre").value = btn.dataset.torre || "";
    document.getElementById("edit-v-apto").value = btn.dataset.apto || "";
    editCard.classList.remove("hidden");
    editCard.scrollIntoView({behavior: "smooth"});
  }));
  editForm.addEventListener("submit", async e => {
    e.preventDefault();
    let docEdit = null;
    try {
      docEdit = window.Identificacion
        ? Identificacion.leer(editForm)
        : {numero: document.getElementById("edit-v-id").value, tipo: "CC", metodo: "", firma: ""};
    } catch (err) {
      console.error("leer identificación:", err);
    }
    if (!docEdit) {
      alert("No se pudo leer la identificación del formulario. Inténtalo de nuevo.");
      return;
    }
    let r;
    let j;
    try {
      r = await fetch("/api/visits/" + editForm.dataset.uuid + "/editar", {method: "PATCH", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
        visitor_nombres: document.getElementById("edit-v-nombres").value.trim(),
        visitor_apellidos: document.getElementById("edit-v-apellidos").value.trim(),
        subject: document.getElementById("edit-v-asunto").value,
        ...(typeof datosDocumentoVisita === "function"
          ? datosDocumentoVisita(docEdit)
          : {id_number: docEdit.numero, id_tipo: docEdit.tipo, id_metodo: docEdit.metodo, id_firma: docEdit.firma}),
        visitor_celular: document.getElementById("edit-v-cel").value,
        visitor_role: document.getElementById("edit-v-rol").value,
        visitor_role_otro: document.getElementById("edit-v-rol-otro").value,
        tower: document.getElementById("edit-v-torre").value,
        apartment: document.getElementById("edit-v-apto").value,
      })});
      j = await leerJson(r);
    } catch (error) {
      console.error("editar visita:", error);
      alert("No se pudo editar la visita. " + AVISO_SIN_CONEXION);
      return;
    }
    if (r.ok && j.ok) location.reload();
    else alert(j.detail || "Error editando la visita");
  });
}

setMode("entrada");
try {
  const capturador = crearCapturadorLectorUsb(procesarLecturaLectorUsb);
  if (capturador) {
    if (capturadorLectorUsb) capturadorLectorUsb.destruir();
    capturadorLectorUsb = capturador;
    const tokenInput = document.getElementById("token-input");
    if (tokenInput && typeof window.matchMedia === "function" && window.matchMedia("(pointer: fine)").matches) {
      tokenInput.focus({preventScroll: true});
    }
  }
} catch (err) {
  console.error("iniciar lector USB:", err);
}
