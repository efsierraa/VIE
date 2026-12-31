// Ingresos: escáner, modos y entrada manual
let mode = "entrada";
let scanner = null;
let procesandoCamara = false;
let reintentoCamara = null;
let tokenFallido = null;
let procesandoLectorUsb = false;
let capturadorLectorUsb = null;

function textoLectorUsb() {
  return mode === "entrada"
    ? TEXTOS_LECTOR_USB.entrada
    : TEXTOS_LECTOR_USB.salida;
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
    await cerrarEscaner(detector, {
      btnDetener: "#btn-detener-camara",
      btnAbrir: "#btn-cam",
      contenedor: "#reader",
    });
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
      if (
        capturadorLectorUsb &&
        typeof capturadorLectorUsb.reiniciarDedupe === "function"
      ) {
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

document.getElementById("token-form").addEventListener("submit", async (e) => {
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
    show(
      '<p class="alert error">' +
        esc(window.tSeguro("js.guarda.error_procesar_codigo")) +
        "</p>",
    );
  } finally {
    procesandoLectorUsb = false;
  }
  if (resultado === true) {
    input.value = "";
    actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_LISTO);
  } else if (resultado === "ocupado") {
    if (
      capturadorLectorUsb &&
      typeof capturadorLectorUsb.reiniciarDedupe === "function"
    ) {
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
  if (
    typeof iniciarEscanerAmbos !== "function" ||
    typeof crearManejadorErroresEscaneo !== "function" ||
    typeof TEXTO_ERROR_ESCANEO_MANUAL !== "string"
  ) {
    show(
      '<p class="alert error">' +
        esc(window.tSeguro("js.guarda.lector_camara_no_cargar")) +
        "</p>",
    );
    return;
  }
  reiniciarEstadoCamara();
  ocultarAvisoCamara();
  try {
    const alEscanear = async (text) => {
      const token = text.trim();
      if (!scanner || !token || procesandoCamara || token === tokenFallido)
        return;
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
        show(
          '<p class="alert error">' +
            esc(window.tSeguro("js.guarda.error_procesar_codigo")) +
            "</p>",
        );
      }
      if (scanner !== lector) return; // el operador cerró el visor mientras esperaba
      if (resultado === true) {
        // El acierto cierra el visor.
        scanner = null;
        reiniciarEstadoCamara();
        await cerrarEscaner(lector, {
          btnDetener: "#btn-detener-camara",
          btnAbrir: "#btn-cam",
          contenedor: "#reader",
        });
        return;
      }
      if (resultado === "terminal") {
        // Un 4xx no cambia al repetir: se cierra y la persona decide si digita
        // el código. El error no mueve el foco ni la vista.
        scanner = null;
        reiniciarEstadoCamara();
        await cerrarEscaner(lector, {
          btnDetener: "#btn-detener-camara",
          btnAbrir: "#btn-cam",
          contenedor: "#reader",
        });
        return;
      }
      // Un fallo transitorio no cierra el visor: el mismo QR se ignora hasta retirarlo.
      tokenFallido = token;
      clearTimeout(reintentoCamara);
      reintentoCamara = setTimeout(async () => {
        reintentoCamara = null;
        if (scanner !== lector) return;
        try {
          await lector.resume();
        } catch (err) {
          console.error("reanudar cámara:", err);
        } finally {
          if (scanner === lector) procesandoCamara = false;
        }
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
      { fps: 10, qrbox: 250 },
      alEscanear,
      (nuevo) => {
        scanner = nuevo;
      },
      {
        alResultado: reporteErrores.alResultado,
        alError: reporteErrores.alError,
      },
    );
    if (!inicio || !inicio.escaner || !scanner) {
      const fallido = scanner;
      scanner = null;
      reiniciarEstadoCamara();
      try {
        await cerrarEscaner(fallido, {
          btnDetener: "#btn-detener-camara",
          btnAbrir: "#btn-cam",
          contenedor: "#reader",
        });
      } catch (cerrarErr) {
        console.error("cerrar escáner:", cerrarErr);
      }
      show(
        '<p class="alert error">' +
          esc(window.tSeguro("js.guarda.error_iniciar_camara")) +
          "</p>",
      );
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
      await cerrarEscaner(fallido, {
        btnDetener: "#btn-detener-camara",
        btnAbrir: "#btn-cam",
        contenedor: "#reader",
      });
    } catch (cerrarErr) {
      console.error("cerrar escáner:", cerrarErr);
    }
    show(
      '<p class="alert error">' +
        esc(window.tSeguro("js.guarda.error_iniciar_camara")) +
        "</p>",
    );
  }
});

// Detener la cámara con la ✕ de la esquina
document
  .getElementById("btn-detener-camara")
  .addEventListener("click", async () => {
    await detenerCamaraVisitante();
  });

document.getElementById("manual-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target).entries());
  const emailInputManual = e.target.querySelector('[name="visitor_email"]');
  if (emailInputManual) {
    const emailManual = validarEmailOpcional(emailInputManual);
    if (emailManual === null) return;
    data.visitor_email = emailManual;
  }
  if (!exigirContactoVisita(data.visitor_celular, data.visitor_email)) return;
  let docManual = null;
  try {
    if (window.Identificacion && typeof Identificacion.leer === "function") {
      docManual = Identificacion.leer(e.target);
    }
  } catch (err) {
    console.error("leer identificación:", err);
    show(
      '<p class="alert error">' +
        esc(window.tSeguro("js.comun.error_leer_id")) +
        "</p>",
    );
    return;
  }
  if (!docManual || !docManual.numero) {
    if (window.Identificacion) {
      Identificacion.marcarError(
        e.target,
        window.tSeguro("error.doc.numero_requerido"),
      );
    } else {
      show(
        '<p class="alert error">' +
          esc(window.tSeguro("js.guarda.falta_numero_documento")) +
          "</p>",
      );
    }
    return;
  }
  if (!window.Identificacion || !Identificacion.evidenciaPresente(docManual)) {
    if (window.Identificacion) {
      Identificacion.marcarError(
        e.target,
        window.tSeguro("js.guarda.falta_evidencia"),
      );
    } else {
      show(
        '<p class="alert error">' +
          esc(window.tSeguro("js.guarda.falta_evidencia")) +
          "</p>",
      );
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
    r = await fetch("/api/visits/manual", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    j = await leerJson(r);
  } catch (error) {
    console.error("entrada manual:", error);
    show(
      '<p class="alert error">' +
        esc(
          window.tSeguro("js.guarda.no_registrar_entrada_red", {
            conexion: AVISO_SIN_CONEXION,
          }),
        ) +
        "</p>",
    );
    return;
  }
  if (r.ok && j.ok && j.visit && typeof j.qr_data_uri === "string") {
    const v = j.visit;
    const texto = textoPaseVisita(v, {
      codigo: v.short_code,
      pie: window.tSeguro("guarda.pase_vigente_1h"),
    });
    const btnWa =
      '<button type="button" class="secundario" id="btn-wa-manual">' +
      esc(window.tSeguro("comun.enviar_whatsapp")) +
      "</button>";
    const btnCopiar =
      '<button type="button" class="secundario" id="btn-copiar-manual">' +
      esc(window.tSeguro("comun.copiar_codigo")) +
      "</button>";
    const urlDescarga = urlDescargaPaseVisita(v.uuid);
    const claseFormato =
      j.formato_codigo === "barras" ? ' class="formato-barras"' : "";
    const avisos = parrafoAvisos(
      lineasAvisos(j.aviso, {
        correoIndicado: Boolean(String(data.visitor_email || "").trim()),
      }),
    );
    const correoVisitante =
      j.tiene_email === true && v.visitor_email
        ? '<p class="hint">' +
          esc(window.tSeguro("comun.correo_visitante")) +
          ": " +
          esc(v.visitor_email) +
          "</p>"
        : "";
    show(
      '<p class="alert ok">' +
        esc(j.message) +
        ". " +
        esc(window.tSeguro("js.guarda.entrega_el_pase")) +
        "</p>" +
        avisos +
        correoVisitante +
        '<div class="qr-box"><img src="' +
        j.qr_data_uri +
        '" alt="' +
        esc(window.tSeguro("js.guarda.codigo_pase_alt")) +
        '"' +
        claseFormato +
        "></div>" +
        '<p class="short-code">' +
        esc(window.tSeguro("comun.codigo_porteria")) +
        " <strong>" +
        esc(v.short_code) +
        "</strong></p>" +
        '<p class="hint">' +
        esc(window.tSeguro("js.guarda.pase_vigencia_ayuda")) +
        "</p>" +
        '<div class="row pase-acciones">' +
        '<a id="btn-descargar-manual" class="button" download="pase-vie-' +
        esc(v.short_code) +
        '.png" href="' +
        esc(urlDescarga || j.qr_data_uri) +
        '">' +
        esc(window.tSeguro("comun.descargar_codigo")) +
        "</a>" +
        btnWa +
        btnCopiar +
        '</div><p id="manual-accion-estado" class="hint pase-accion-estado" role="status" aria-live="polite" aria-atomic="true"></p>',
    );
    e.target.reset();
    if (window.Identificacion) Identificacion.reiniciar(e.target);
    sincronizarRolVisitante(
      document.getElementById("rol-manual"),
      document.getElementById("rol-manual-otro-campo"),
    );
    configurarAccionesPase({
      botonDescargar: document.getElementById("btn-descargar-manual"),
      botonCompartir: document.getElementById("btn-wa-manual"),
      botonCopiar: document.getElementById("btn-copiar-manual"),
      estadoEl: document.getElementById("manual-accion-estado"),
      urlDescarga,
      dataUri: j.qr_data_uri,
      texto,
      codigo: v.short_code,
      nombreArchivo: "pase-vie-" + v.short_code + ".png",
    });
  } else {
    const mensaje =
      j.detail || window.tSeguro("js.guarda.no_registrar_entrada");
    show('<p class="alert error">' + esc(mensaje) + "</p>");
  }
});

// Ver y reenviar el pase de una visita activa (pendiente o dentro)
const paseCard = document.getElementById("pase-card");
if (paseCard) {
  const paseCorreoEstado = document.getElementById("pase-correo-estado");
  const paseCorreoBtn = document.getElementById("pase-correo");

  function pintarCorreoPaseVisita(aviso, tieneEmail, uuid) {
    configurarReenvioPaseCorreo({
      aviso,
      tieneEmail: tieneEmail === true,
      estadoEl: paseCorreoEstado,
      boton: paseCorreoBtn,
      tipo: "visita",
      uuid,
    });
  }

  document.querySelectorAll("[data-verqr]").forEach((btn) =>
    btn.addEventListener("click", async () => {
      let r;
      let j;
      try {
        r = await fetch("/api/visits/" + btn.dataset.verqr + "/pass");
        j = await leerJson(r);
      } catch (error) {
        console.error("abrir pase:", error);
        alert(
          window.tSeguro("js.residente.no_abrir_pase", {
            conexion: AVISO_SIN_CONEXION,
          }),
        );
        return;
      }
      if (!(r.ok && j.ok && j.visit && typeof j.qr_data_uri === "string")) {
        alert(
          j.detail || window.tSeguro("js.residente.no_abrir_pase_generico"),
        );
        return;
      }
      const v = j.visit;
      const paseImg = document.getElementById("pase-img");
      paseImg.src = j.qr_data_uri;
      aplicarFormatoCodigoImg(paseImg, j.formato_codigo);
      document.getElementById("pase-codigo").textContent = v.short_code;
      const texto = textoPaseVisita(v, {
        codigo: v.short_code,
        pie: window.tSeguro("guarda.pase_un_solo_uso"),
      });
      const visitUuid = v.uuid || btn.dataset.verqr;
      configurarAccionesPase({
        botonDescargar: document.getElementById("pase-descargar"),
        botonCompartir: document.getElementById("pase-wa"),
        botonCopiar: document.getElementById("pase-copiar-codigo"),
        estadoEl: document.getElementById("pase-accion-estado"),
        urlDescarga: urlDescargaPaseVisita(visitUuid),
        dataUri: j.qr_data_uri,
        texto,
        codigo: v.short_code,
        nombreArchivo: "pase-vie-" + v.short_code + ".png",
      });
      pintarCorreoPaseVisita(j.aviso, j.tiene_email, visitUuid);
      paseCard.classList.remove("hidden");
      irAlResultado(paseCard);
    }),
  );
}

// Edición de ingresos manuales (gracia de 1 hora)
const editCard = document.getElementById("edit-visita-card");
const editForm = document.getElementById("edit-visita-form");
if (editCard && editForm) {
  document.querySelectorAll("[data-editar-visita]").forEach((btn) =>
    btn.addEventListener("click", () => {
      editForm.dataset.uuid = btn.dataset.editarVisita;
      document.getElementById("edit-v-nombres").value =
        btn.dataset.nombres || "";
      document.getElementById("edit-v-apellidos").value =
        btn.dataset.apellidos || "";
      document.getElementById("edit-v-asunto").value = btn.dataset.asunto || "";
      const tipoGuardado = String(btn.dataset.idtipo || "")
        .trim()
        .toUpperCase();
      const tipoOriginal =
        tipoGuardado ||
        (typeof window.tipoPorDefectoDocumento === "function"
          ? window.tipoPorDefectoDocumento()
          : "") ||
        "CC";
      editForm.dataset.tipoOriginal = tipoOriginal;
      if (window.Identificacion) {
        Identificacion.establecer(editForm, {
          tipo: tipoOriginal,
          numero: btn.dataset.idnum || "",
          evidenciaPrevia: btn.dataset.idmetodo || "",
          fotoUrl: btn.dataset.fotoUrl || "",
        });
      } else {
        const idInput =
          typeof window.campoNumeroEdicion === "function"
            ? window.campoNumeroEdicion(editForm)
            : editForm.querySelector(
                "[data-id-numero], input[name=id_number], #edit-v-id",
              );
        if (!idInput) {
          alert(window.tSeguro("js.comun.error_leer_id"));
          return;
        }
        idInput.value = btn.dataset.idnum || "";
        if (typeof window.aplicarTipoEdicion === "function") {
          window.aplicarTipoEdicion(editForm, tipoOriginal);
        } else {
          const tipoSel = editForm.querySelector(
            "[data-id-tipo], select[name=id_tipo]",
          );
          if (tipoSel && tipoOriginal) tipoSel.value = tipoOriginal;
        }
      }
      const editCel = document.getElementById("edit-v-cel");
      editCel.value = btn.dataset.cel || "";
      const editEmail = document.getElementById("edit-v-email");
      if (editEmail) editEmail.value = btn.dataset.email || "";
      editForm.dataset.emailOriginal = btn.dataset.email || "";
      const rol = document.getElementById("edit-v-rol");
      const rolOtro = document.getElementById("edit-v-rol-otro");
      rol.value = btn.dataset.rol || "visitante";
      rolOtro.value = btn.dataset.rolOtro || "";
      sincronizarRolVisitante(
        rol,
        document.getElementById("edit-v-rol-otro-campo"),
      );
      asignarCampo("edit-v-torre", btn.dataset.torre || "");
      document.getElementById("edit-v-apto").value = btn.dataset.apto || "";
      editCard.classList.remove("hidden");
      editCard.scrollIntoView({ behavior: "smooth" });
    }),
  );
  editForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    let docEdit = null;
    let errorLectura = false;
    try {
      if (typeof window.documentoEdicionVisita === "function") {
        docEdit = window.documentoEdicionVisita(editForm);
      } else if (
        window.Identificacion &&
        typeof window.Identificacion.leer === "function"
      ) {
        docEdit = window.Identificacion.leer(editForm);
      }
    } catch (err) {
      console.error("leer identificación:", err);
      errorLectura = true;
    }
    if (errorLectura) {
      alert(window.tSeguro("js.comun.error_leer_id"));
      return;
    }
    if (!docEdit) {
      alert(window.tSeguro("js.comun.error_leer_id"));
      return;
    }
    const celularEdit = document.getElementById("edit-v-cel").value.trim();
    const emailInputEdit = document.getElementById("edit-v-email");
    const emailEdit = emailInputEdit
      ? validarEmailOpcional(emailInputEdit)
      : "";
    if (emailEdit === null) return;
    if (!exigirContactoVisita(celularEdit, emailEdit)) return;
    const emailOriginal = (editForm.dataset.emailOriginal || "").toLowerCase();
    let r;
    let j;
    try {
      const datos = conTorreConfigurada(
        {
          visitor_nombres: document
            .getElementById("edit-v-nombres")
            .value.trim(),
          visitor_apellidos: document
            .getElementById("edit-v-apellidos")
            .value.trim(),
          subject: document.getElementById("edit-v-asunto").value,
          ...(docEdit.sinDocumento
            ? {}
            : typeof datosDocumentoVisita === "function"
              ? datosDocumentoVisita(docEdit)
              : {
                  id_number: docEdit.numero,
                  id_tipo: docEdit.tipo,
                  id_metodo: docEdit.metodo,
                  id_firma: docEdit.firma,
                }),
          visitor_celular: celularEdit,
          ...(emailEdit.toLowerCase() !== emailOriginal
            ? { visitor_email: emailEdit }
            : {}),
          visitor_role: document.getElementById("edit-v-rol").value,
          visitor_role_otro: document.getElementById("edit-v-rol-otro").value,
          apartment: document.getElementById("edit-v-apto").value,
        },
        "edit-v-torre",
      );
      r = await fetch("/api/visits/" + editForm.dataset.uuid + "/editar", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(datos),
      });
      j = await leerJson(r);
    } catch (error) {
      console.error("editar visita:", error);
      alert(
        window.tSeguro("js.guarda.no_editar_visita_red", {
          conexion: AVISO_SIN_CONEXION,
        }),
      );
      return;
    }
    if (r.ok && j.ok) location.reload();
    else alert(j.detail || window.tSeguro("js.historial.error_editar_visita"));
  });
}

setMode("entrada");
try {
  const capturador = crearCapturadorLectorUsb(procesarLecturaLectorUsb);
  if (capturador) {
    if (capturadorLectorUsb) capturadorLectorUsb.destruir();
    capturadorLectorUsb = capturador;
    const tokenInput = document.getElementById("token-input");
    if (
      tokenInput &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(pointer: fine)").matches
    ) {
      tokenInput.focus({ preventScroll: true });
    }
  }
} catch (err) {
  console.error("iniciar lector USB:", err);
}
