// Historial: asignar paquetes de no registrados a residentes
document.querySelectorAll("[data-asignar]").forEach((btn) =>
  btn.addEventListener("click", async (e) => {
    e.preventDefault();
    const username = prompt(
      window.t("js.historial.asignar_prompt", { nombre: btn.dataset.nombre }),
    );
    if (!username) return;
    const r = await fetch("/api/packages/" + btn.dataset.asignar + "/asignar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: username.trim() }),
    });
    const j = await r.json();
    if (r.ok && j.ok) alert(window.t("js.historial.paquete_asignado"));
    else alert(j.detail || window.t("js.historial.error_asignar"));
  }),
);

// Edición de ingresos manuales y paquetes de tercero (administración, a voluntad)
function leerDocumentoLegado(form) {
  if (!form || !form.querySelector) return null;
  const input = form.querySelector(
    "[data-id-numero], input[name=id_number], #edit-v-id",
  );
  if (!input) return null;
  const select = form.querySelector("[data-id-tipo], select[name=id_tipo]");
  const metodoInput = form.querySelector(
    "[data-id-metodo], input[name=id_metodo]",
  );
  const firmaInput = form.querySelector(
    "[data-id-firma], input[name=id_firma]",
  );
  const numero = String(input.value || "").trim();
  const metodo = metodoInput ? metodoInput.value : "";
  const firma = firmaInput ? firmaInput.value : "";
  if (!numero || (!metodo && !firma)) {
    return { numero: "", tipo: "", metodo: "", firma: "", sinDocumento: true };
  }
  return {
    numero,
    tipo: String(
      (select && select.value) ||
        (form.dataset && form.dataset.tipoOriginal) ||
        "",
    ).toUpperCase(),
    metodo,
    firma,
    sinDocumento: false,
  };
}

function textoPerfilHistorial(clave) {
  return typeof window.textoPerfilDePagina === "function"
    ? String(window.textoPerfilDePagina(clave) || "").trim()
    : "";
}
function llenarVisita(btn) {
  const form = document.getElementById("edit-visita-form");
  form.dataset.uuid = btn.dataset.editarVisita;
  document.getElementById("edit-v-nombres").value = btn.dataset.nombres || "";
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
      : "");
  form.dataset.tipoOriginal = tipoOriginal;
  if (window.Identificacion) {
    Identificacion.establecer(form, {
      tipo: tipoOriginal,
      numero: btn.dataset.idnum || "",
      evidenciaPrevia: btn.dataset.idmetodo || "",
      fotoUrl: btn.dataset.fotoUrl || "",
    });
  } else {
    const idInput =
      typeof window.campoNumeroEdicion === "function"
        ? window.campoNumeroEdicion(form)
        : form.querySelector(
            "[data-id-numero], input[name=id_number], #edit-v-id",
          );
    if (idInput) idInput.value = btn.dataset.idnum || "";
    if (typeof window.aplicarTipoEdicion === "function") {
      window.aplicarTipoEdicion(form, tipoOriginal);
    } else {
      const tipoSel = form.querySelector(
        "[data-id-tipo], select[name=id_tipo]",
      );
      if (tipoSel && tipoOriginal) tipoSel.value = tipoOriginal;
    }
  }
  const editCel = document.getElementById("edit-v-cel");
  editCel.value = btn.dataset.cel || "";
  const editEmail = document.getElementById("edit-v-email");
  if (editEmail) editEmail.value = btn.dataset.email || "";
  form.dataset.emailOriginal = btn.dataset.email || "";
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
  const card = document.getElementById("edit-visita-card");
  card.classList.remove("hidden");
  card.scrollIntoView({ behavior: "smooth" });
}
function llenarPaquete(btn) {
  const form = document.getElementById("edit-paquete-form");
  form.dataset.uuid = btn.dataset.editarPaquete;
  document.getElementById("edit-p-nombres").value = btn.dataset.nombres || "";
  document.getElementById("edit-p-apellidos").value =
    btn.dataset.apellidos || "";
  asignarCampo("edit-p-torre", btn.dataset.torre || "");
  document.getElementById("edit-p-apto").value = btn.dataset.apto || "";
  document.getElementById("edit-p-desc").value = btn.dataset.desc || "";
  document.getElementById("edit-p-guia").value = btn.dataset.guia || "";
  document.getElementById("edit-p-cel").value = btn.dataset.cel || "";
  const editEmail = document.getElementById("edit-p-email");
  if (editEmail) editEmail.value = btn.dataset.email || "";
  const card = document.getElementById("edit-paquete-card");
  card.classList.remove("hidden");
  card.scrollIntoView({ behavior: "smooth" });
}
document
  .querySelectorAll("[data-editar-visita]")
  .forEach((btn) => btn.addEventListener("click", () => llenarVisita(btn)));
document
  .querySelectorAll("[data-editar-paquete]")
  .forEach((btn) => btn.addEventListener("click", () => llenarPaquete(btn)));
const editVForm = document.getElementById("edit-visita-form");
if (editVForm) {
  editVForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    let docEdit = null;
    let errorLectura = false;
    try {
      if (typeof window.documentoEdicionVisita === "function") {
        docEdit = window.documentoEdicionVisita(editVForm);
      } else if (
        window.Identificacion &&
        typeof window.Identificacion.leer === "function"
      ) {
        docEdit = window.Identificacion.leer(editVForm);
      }
    } catch (err) {
      console.error("leer identificación:", err);
      errorLectura = true;
    }
    if (errorLectura) {
      alert(window.tSeguro("js.comun.error_leer_id"));
      return;
    }
    if (!docEdit || typeof docEdit !== "object") {
      docEdit = leerDocumentoLegado(editVForm);
    }
    if (!docEdit || typeof docEdit !== "object") {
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
    const emailOriginal = (editVForm.dataset.emailOriginal || "").toLowerCase();
    const datos = conTorreConfigurada(
      {
        visitor_nombres: document.getElementById("edit-v-nombres").value.trim(),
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
    let r;
    try {
      r = await fetch(
        "/api/visits/" + encodeURIComponent(editVForm.dataset.uuid) + "/editar",
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(datos),
        },
      );
    } catch (error) {
      console.error("editar visita:", error);
      alert(
        window.t("js.historial.error_editar_visita") + " " + AVISO_SIN_CONEXION,
      );
      return;
    }
    const j = await leerJson(r);
    if (r.ok && j.ok) location.reload();
    else alert(j.detail || window.t("js.historial.error_editar_visita"));
  });
}
const editPForm = document.getElementById("edit-paquete-form");
if (editPForm) {
  editPForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const celular = document.getElementById("edit-p-cel").value.trim();
    if (!celular) {
      alert(window.t("js.historial.celular_obligatorio"));
      return;
    }
    const email = validarEmailOpcional(document.getElementById("edit-p-email"));
    if (email === null) return;
    const datos = conTorreConfigurada(
      {
        nombres: document.getElementById("edit-p-nombres").value.trim(),
        apellidos: document.getElementById("edit-p-apellidos").value.trim(),
        apartment: document.getElementById("edit-p-apto").value,
        numero_guia: document.getElementById("edit-p-guia").value,
        description: document.getElementById("edit-p-desc").value,
        celular,
        email,
      },
      "edit-p-torre",
    );
    let r;
    try {
      r = await fetch("/api/packages/" + editPForm.dataset.uuid + "/editar", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(datos),
      });
    } catch (error) {
      console.error("editar paquete:", error);
      alert(
        window.t("js.historial.error_editar_paquete") +
          " " +
          AVISO_SIN_CONEXION,
      );
      return;
    }
    const j = await leerJson(r);
    if (r.ok && j.ok) location.reload();
    else alert(j.detail || window.t("js.historial.error_editar_paquete"));
  });
}

// Resolución de disputas a dos partes (lado portería/administración)
document.querySelectorAll("[data-resolver]").forEach((btn) =>
  btn.addEventListener("click", async () => {
    const contexto = normalizarContextoConfirmacion(btn.dataset.contexto);
    if (!confirm(window.t("paquetes.confirmar_resuelta") + contexto)) return;
    const r = await fetch(
      "/api/packages/" + btn.dataset.resolver + "/resolver",
      { method: "POST" },
    );
    const j = await r.json();
    if (r.ok && j.ok) {
      alert(
        j.resuelta
          ? window.t("paquetes.disputa_resuelta")
          : window.t("paquetes.acuerdo_registrado"),
      );
      location.reload();
    } else {
      alert(j.detail || window.t("js.historial.error_resolver_disputa"));
    }
  }),
);

// Ver y reenviar desde el historial el pase de una visita o el QR de un paquete.
// Una sola tarjeta compartida; el botón de WhatsApp no depende del celular.
const paseHistorialCard = document.getElementById("pase-historial-card");
if (paseHistorialCard) {
  const paseHistorialTitulo = document.getElementById("pase-historial-titulo");
  const paseHistorialImg = document.getElementById("pase-historial-img");
  const paseHistorialCodigo = document.getElementById("pase-historial-codigo");
  const paseHistorialNota = document.getElementById("pase-historial-nota");
  const paseHistorialTercero = document.getElementById(
    "pase-historial-tercero",
  );
  const paseHistorialWa = document.getElementById("pase-historial-wa");
  const paseHistorialCopiar = document.getElementById("pase-historial-copiar");
  const paseHistorialDescargar = document.getElementById(
    "pase-historial-descargar",
  );
  const paseHistorialAccionEstado = document.getElementById(
    "pase-historial-accion-estado",
  );
  const paseHistorialCorreoEstado = document.getElementById(
    "pase-historial-correo-estado",
  );
  const paseHistorialCorreo = document.getElementById("pase-historial-correo");
  let paseHistorialPedido = 0;

  // La tarjeta nunca comparte un pase viejo: se oculta y se limpia antes de pedir otro.
  // El botón de copiar nace oculto y lo reactiva configurarAccionesPase solo si hay código.
  function ocultarPaseHistorial() {
    paseHistorialCard.classList.add("hidden");
    paseHistorialWa.onclick = null;
    if (paseHistorialCopiar) {
      paseHistorialCopiar.onclick = null;
      paseHistorialCopiar.hidden = true;
    }
    paseHistorialDescargar.onclick = null;
    paseHistorialDescargar.removeAttribute("href");
    paseHistorialDescargar.removeAttribute("download");
    if (paseHistorialAccionEstado) paseHistorialAccionEstado.textContent = "";
    paseHistorialImg.removeAttribute("src");
    paseHistorialImg.alt = "";
    paseHistorialTitulo.textContent = "";
    paseHistorialCodigo.textContent = "";
    paseHistorialNota.textContent = "";
    paseHistorialTercero.classList.add("hidden");
    limpiarReenvioPaseCorreo(paseHistorialCorreoEstado, paseHistorialCorreo);
  }

  async function pedirPaseHistorial(url) {
    let r;
    try {
      r = await fetch(url);
    } catch (error) {
      console.error("pedir pase historial:", error);
      const err = new Error(window.t("js.historial.no_conectar"));
      err.cause = error;
      throw err;
    }
    const j = await r.json().catch(() => ({}));
    if (r.ok && j.ok) return j;
    throw new Error(j.detail || window.t("js.historial.no_abrir_codigo"));
  }

  function mostrarPaseHistorial(pase, pedido) {
    // El contenido va primero y luego se muestra y enfoca la tarjeta (irAlResultado);
    // los avisos de descarga/copiado viven en #pase-historial-accion-estado (aria-live).
    configurarReenvioPaseCorreo({
      aviso: pase.aviso,
      tieneEmail: pase.tieneEmail === true,
      estadoEl: paseHistorialCorreoEstado,
      boton: paseHistorialCorreo,
      tipo: pase.tipo,
      uuid: pase.uuid,
    });
    paseHistorialTitulo.textContent = pase.titulo;
    paseHistorialImg.src = pase.qr;
    paseHistorialImg.alt = pase.titulo;
    aplicarFormatoCodigoImg(paseHistorialImg, pase.formato);
    paseHistorialCodigo.textContent =
      pase.codigo || window.t("js.residente.sin_codigo");
    paseHistorialNota.textContent = pase.nota;
    paseHistorialTercero.classList.toggle("hidden", !pase.avisoTercero);
    configurarAccionesPase({
      botonDescargar: paseHistorialDescargar,
      botonCompartir: paseHistorialWa,
      botonCopiar: paseHistorialCopiar,
      estadoEl: paseHistorialAccionEstado,
      urlDescarga:
        pase.tipo === "visita" ? urlDescargaPaseVisita(pase.uuid) : "",
      dataUri: pase.qr,
      texto: pase.texto,
      codigo: pase.codigo,
      nombreArchivo: pase.nombreArchivo,
    });
    paseHistorialCard.classList.remove("hidden");
    // El QR define el alto de la tarjeta: se lleva la vista cuando ya tiene tamaño,
    // solo si sigue siendo el mismo pase y la tarjeta está abierta.
    const alTerminarImagen = () => {
      const visible =
        !paseHistorialCard.classList.contains("hidden") &&
        !paseHistorialCard.classList.contains("desvaneciendo");
      if (pedido === paseHistorialPedido && visible)
        irAlResultado(paseHistorialCard);
    };
    if (paseHistorialImg.decode)
      paseHistorialImg.decode().then(alTerminarImagen, alTerminarImagen);
    else alTerminarImagen();
  }

  async function abrirPaseHistorial(url, armarPase) {
    const pedido = ++paseHistorialPedido;
    ocultarPaseHistorial();
    try {
      const j = await pedirPaseHistorial(url);
      if (pedido !== paseHistorialPedido) return;
      const pase = armarPase(j);
      if (!pase || !pase.qr)
        throw new Error(window.t("js.historial.sin_codigo_servidor"));
      mostrarPaseHistorial(pase, pedido);
    } catch (error) {
      if (pedido !== paseHistorialPedido) return;
      alert(error.message || window.t("js.historial.no_abrir_codigo"));
    }
  }

  document.querySelectorAll("[data-verqr-hist-visita]").forEach((btn) =>
    btn.addEventListener("click", () => {
      abrirPaseHistorial(
        "/api/visits/" +
          encodeURIComponent(btn.dataset.verqrHistVisita) +
          "/pass",
        (j) => {
          const v = j.visit;
          if (!v) throw new Error(window.t("js.historial.sin_visita_servidor"));
          const codigo = v.short_code || "";
          const texto = textoPaseVisita(v, {
            codigo,
            pie:
              v.status === "dentro"
                ? window.t("guarda.visita_ya_ingreso_pase")
                : window.t("guarda.pase_un_solo_uso"),
          });
          return {
            titulo: window.t("guarda.pase_visita"),
            qr: j.qr_data_uri,
            formato: j.formato_codigo,
            codigo: codigo,
            nota:
              v.status === "dentro"
                ? window.t("guarda.visita_ya_ingreso")
                : window.t("guarda.muestra_reenvia"),
            nombreArchivo:
              "pase-vie-" +
              (codigo || window.t("js.historial.archivo_pase")) +
              ".png",
            texto: texto,
            aviso: j.aviso,
            tieneEmail: j.tiene_email,
            tipo: "visita",
            uuid: v.uuid || btn.dataset.verqrHistVisita || "",
          };
        },
      );
    }),
  );

  document.querySelectorAll("[data-verqr-hist-paquete]").forEach((btn) =>
    btn.addEventListener("click", () => {
      abrirPaseHistorial(
        "/api/packages/" +
          encodeURIComponent(btn.dataset.verqrHistPaquete) +
          "/pass",
        (j) => {
          const p = j.package;
          if (!p)
            throw new Error(window.t("js.historial.sin_paquete_servidor"));
          const codigo = p.short_code || "";
          const destinatario = p.tercero ? (p.nombre_tercero || "").trim() : "";
          let texto = window.t("js.historial.paquete_texto_titulo");
          if (destinatario && destinatario !== "—")
            texto +=
              window.t("js.historial.paquete_texto_destinatario") +
              destinatario +
              "\n";
          const destino = textoDestino(p.tower, p.apartment, {
            conEtiquetas: true,
          });
          if (destino) texto += destino + "\n";
          if (codigo)
            texto +=
              window.t("js.historial.paquete_texto_codigo") + codigo + "\n";
          const textoReclamo = textoPerfilHistorial("texto_reclamo_documento");
          const textoCotejo = textoPerfilHistorial(
            "texto_cotejo_nombre_apellidos",
          );
          texto += p.tercero
            ? textoReclamo || window.t("js.historial.pase_tercero_texto")
            : window.t("js.historial.pase_residente_texto");
          // Precedencia: si el paquete es de tercero, la nota de cotejo
          // prevalece sobre la de código de barras.
          let nota = window.t("js.historial.nota_paquete_qr");
          if (p.tercero) {
            nota = textoCotejo
              ? window.t("js.historial.nota_paquete_tercero_base") +
                " " +
                textoCotejo
              : window.t("js.historial.nota_paquete_tercero");
          } else if (j.formato_codigo === "barras") {
            nota = window.t("js.historial.nota_paquete_barras");
          }
          return {
            titulo: window.t("paquetes.pase_titulo"),
            qr: j.qr_data_uri,
            formato: j.formato_codigo,
            codigo: codigo,
            nota,
            avisoTercero: p.tercero,
            nombreArchivo:
              "paquete-vie-" +
              (codigo || window.t("js.historial.archivo_paquete")) +
              ".png",
            texto: texto,
            aviso: j.aviso,
            tieneEmail: j.tiene_email,
            tipo: "paquete",
            uuid: p.uuid || btn.dataset.verqrHistPaquete || "",
          };
        },
      );
    }),
  );
}
