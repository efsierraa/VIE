// Historial: asignar paquetes de no registrados a residentes
document.querySelectorAll("[data-asignar]").forEach(btn => btn.addEventListener("click", async e => {
  e.preventDefault();
  const username = prompt("Usuario (username) del residente para asignarle el paquete de " + btn.dataset.nombre + ":");
  if (!username) return;
  const r = await fetch("/api/packages/" + btn.dataset.asignar + "/asignar", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({username: username.trim()})});
  const j = await r.json();
  if (r.ok && j.ok) alert("Paquete asignado: el residente ya lo ve con su código en la app.");
  else alert(j.detail || "Error asignando el paquete");
}));

// Edición de ingresos manuales y paquetes de tercero (administración, a voluntad)
function llenarVisita(btn) {
  const form = document.getElementById("edit-visita-form");
  form.dataset.uuid = btn.dataset.editarVisita;
  document.getElementById("edit-v-nombres").value = btn.dataset.nombres || "";
  document.getElementById("edit-v-apellidos").value = btn.dataset.apellidos || "";
  document.getElementById("edit-v-asunto").value = btn.dataset.asunto || "";
  if (window.Identificacion) {
    Identificacion.establecer(form, {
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
  const card = document.getElementById("edit-visita-card");
  card.classList.remove("hidden");
  card.scrollIntoView({behavior: "smooth"});
}
function llenarPaquete(btn) {
  const form = document.getElementById("edit-paquete-form");
  form.dataset.uuid = btn.dataset.editarPaquete;
  document.getElementById("edit-p-nombres").value = btn.dataset.nombres || "";
  document.getElementById("edit-p-apellidos").value = btn.dataset.apellidos || "";
  document.getElementById("edit-p-torre").value = btn.dataset.torre || "";
  document.getElementById("edit-p-apto").value = btn.dataset.apto || "";
  document.getElementById("edit-p-desc").value = btn.dataset.desc || "";
  document.getElementById("edit-p-guia").value = btn.dataset.guia || "";
  document.getElementById("edit-p-cel").value = btn.dataset.cel || "";
  const card = document.getElementById("edit-paquete-card");
  card.classList.remove("hidden");
  card.scrollIntoView({behavior: "smooth"});
}
document.querySelectorAll("[data-editar-visita]").forEach(btn => btn.addEventListener("click", () => llenarVisita(btn)));
document.querySelectorAll("[data-editar-paquete]").forEach(btn => btn.addEventListener("click", () => llenarPaquete(btn)));
const editVForm = document.getElementById("edit-visita-form");
if (editVForm) {
  editVForm.addEventListener("submit", async e => {
    e.preventDefault();
    let docEdit = null;
    try {
      docEdit = window.Identificacion
        ? Identificacion.leer(editVForm)
        : {numero: document.getElementById("edit-v-id").value, tipo: "CC", metodo: "", firma: ""};
    } catch (err) {
      console.error("leer identificación:", err);
    }
    if (!docEdit) {
      alert("No se pudo leer la identificación del formulario. Inténtalo de nuevo.");
      return;
    }
    const r = await fetch("/api/visits/" + editVForm.dataset.uuid + "/editar", {method: "PATCH", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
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
    const j = await r.json();
    if (r.ok && j.ok) location.reload();
    else alert(j.detail || "Error editando la visita");
  });
}
const editPForm = document.getElementById("edit-paquete-form");
if (editPForm) {
  editPForm.addEventListener("submit", async e => {
    e.preventDefault();
    const celular = document.getElementById("edit-p-cel").value.trim();
    if (!celular) { alert("El celular del destinatario es obligatorio para enviarle el código por WhatsApp"); return; }
    const r = await fetch("/api/packages/" + editPForm.dataset.uuid + "/editar", {method: "PATCH", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
      nombres: document.getElementById("edit-p-nombres").value.trim(),
      apellidos: document.getElementById("edit-p-apellidos").value.trim(),
      tower: document.getElementById("edit-p-torre").value,
      apartment: document.getElementById("edit-p-apto").value,
      numero_guia: document.getElementById("edit-p-guia").value,
      description: document.getElementById("edit-p-desc").value,
      celular,
    })});
    const j = await r.json();
    if (r.ok && j.ok) location.reload();
    else alert(j.detail || "Error editando el paquete");
  });
}

// Resolución de disputas a dos partes (lado portería/administración)
document.querySelectorAll("[data-resolver]").forEach(btn => btn.addEventListener("click", async () => {
  const contexto = normalizarContextoConfirmacion(btn.dataset.contexto);
  if (!confirm("¿Confirmas que la disputa quedó resuelta? El residente también debe confirmar la recepción." + contexto)) return;
  const r = await fetch("/api/packages/" + btn.dataset.resolver + "/resolver", {method: "POST"});
  const j = await r.json();
  if (r.ok && j.ok) {
    alert(j.resuelta ? "Disputa resuelta: el paquete quedó confirmado." : "Tu acuerdo quedó registrado; falta que el residente confirme.");
    location.reload();
  } else {
    alert(j.detail || "Error resolviendo la disputa");
  }
}));

// Ver y reenviar desde el historial el pase de una visita o el QR de un paquete.
// Una sola tarjeta compartida; el botón de WhatsApp no depende del celular.
const paseHistorialCard = document.getElementById("pase-historial-card");
if (paseHistorialCard) {
  const paseHistorialTitulo = document.getElementById("pase-historial-titulo");
  const paseHistorialImg = document.getElementById("pase-historial-img");
  const paseHistorialCodigo = document.getElementById("pase-historial-codigo");
  const paseHistorialNota = document.getElementById("pase-historial-nota");
  const paseHistorialTercero = document.getElementById("pase-historial-tercero");
  const paseHistorialWa = document.getElementById("pase-historial-wa");
  const paseHistorialDescargar = document.getElementById("pase-historial-descargar");
  let paseHistorialPedido = 0;

  // La tarjeta nunca comparte un pase viejo: se oculta y se limpia antes de pedir otro.
  function ocultarPaseHistorial() {
    paseHistorialCard.classList.add("hidden");
    paseHistorialWa.onclick = null;
    paseHistorialDescargar.removeAttribute("href");
    paseHistorialDescargar.removeAttribute("download");
    paseHistorialImg.removeAttribute("src");
    paseHistorialImg.alt = "";
    paseHistorialTitulo.textContent = "";
    paseHistorialCodigo.textContent = "";
    paseHistorialNota.textContent = "";
    paseHistorialTercero.classList.add("hidden");
  }

  async function pedirPaseHistorial(url) {
    let r;
    try {
      r = await fetch(url);
    } catch (error) {
      throw new Error("No se pudo conectar. Revisa la conexión e inténtalo de nuevo.");
    }
    const j = await r.json().catch(() => ({}));
    if (r.ok && j.ok) return j;
    throw new Error(j.detail || "No se pudo abrir el código");
  }

  function mostrarPaseHistorial(pase, pedido) {
    // El contenido va primero y la tarjeta se muestra al final, para que aria-live
    // anuncie el pase completo.
    paseHistorialTitulo.textContent = pase.titulo;
    paseHistorialImg.src = pase.qr;
    paseHistorialImg.alt = pase.titulo;
    aplicarFormatoCodigoImg(paseHistorialImg, pase.formato);
    paseHistorialCodigo.textContent = pase.codigo || "(sin código)";
    paseHistorialNota.textContent = pase.nota;
    paseHistorialTercero.classList.toggle("hidden", !pase.avisoTercero);
    paseHistorialDescargar.href = pase.qr;
    paseHistorialDescargar.download = pase.nombreArchivo;
    paseHistorialWa.onclick = () => enviarPaseWhatsapp(pase.qr, pase.texto, pase.nombreArchivo);
    paseHistorialCard.classList.remove("hidden");
    // El QR define el alto de la tarjeta: se lleva la vista cuando ya tiene tamaño,
    // solo si sigue siendo el mismo pase y la tarjeta está abierta.
    const alTerminarImagen = () => {
      const visible = !paseHistorialCard.classList.contains("hidden") && !paseHistorialCard.classList.contains("desvaneciendo");
      if (pedido === paseHistorialPedido && visible) irAlResultado(paseHistorialCard);
    };
    if (paseHistorialImg.decode) paseHistorialImg.decode().then(alTerminarImagen, alTerminarImagen);
    else alTerminarImagen();
  }

  async function abrirPaseHistorial(url, armarPase) {
    const pedido = ++paseHistorialPedido;
    ocultarPaseHistorial();
    try {
      const j = await pedirPaseHistorial(url);
      if (pedido !== paseHistorialPedido) return;
      const pase = armarPase(j);
      if (!pase || !pase.qr) throw new Error("El servidor no devolvió el código. Inténtalo de nuevo.");
      mostrarPaseHistorial(pase, pedido);
    } catch (error) {
      if (pedido !== paseHistorialPedido) return;
      alert(error.message || "No se pudo abrir el código");
    }
  }

  document.querySelectorAll("[data-verqr-hist-visita]").forEach(btn => btn.addEventListener("click", () => {
    abrirPaseHistorial("/api/visits/" + btn.dataset.verqrHistVisita + "/pass", j => {
      const v = j.visit;
      if (!v) throw new Error("El servidor no devolvió la visita. Inténtalo de nuevo.");
      const codigo = v.short_code || "";
      let texto = "Pase de ingreso VIE\n" +
        "Visitante: " + v.visitor_name + "\n" +
        "Asunto: " + v.subject + "\n" +
        "Torre " + v.tower + " — Apto " + v.apartment + "\n";
      if (codigo) texto += "Código para portería: " + codigo + "\n";
      texto += v.status === "dentro"
        ? "La visita ya ingresó; el código sirve para marcar la salida."
        : "Un solo uso.";
      return {
        titulo: "Pase de la visita",
        qr: j.qr_data_uri,
        formato: j.formato_codigo,
        codigo: codigo,
        nota: v.status === "dentro"
          ? "La visita ya ingresó: el código sigue sirviendo para marcar la salida."
          : "Muéstralo o reenvíalo al visitante mientras la visita esté activa.",
        nombreArchivo: "pase-vie-" + (codigo || "pase") + ".png",
        texto: texto,
      };
    });
  }));

  document.querySelectorAll("[data-verqr-hist-paquete]").forEach(btn => btn.addEventListener("click", () => {
    abrirPaseHistorial("/api/packages/" + btn.dataset.verqrHistPaquete + "/pass", j => {
      const p = j.package;
      if (!p) throw new Error("El servidor no devolvió el paquete. Inténtalo de nuevo.");
      const codigo = p.short_code || "";
      const destinatario = p.tercero ? (p.nombre_tercero || "").trim() : "";
      let texto = "Tienes un paquete en portería (VIE)\n";
      if (destinatario && destinatario !== "—") texto += "Destinatario: " + destinatario + "\n";
      if (p.tower && p.apartment) texto += "T" + p.tower + " · " + p.apartment + "\n";
      if (codigo) texto += "Código: " + codigo + "\n";
      texto += p.tercero
        ? "Presenta este código y tu cédula o documento para reclamarlo."
        : "Presenta este código en portería para reclamarlo.";
      let nota = "Muéstralo o reenvíalo al residente mientras el paquete esté en portería: este código QR es su evidencia de entrega.";
      if (p.tercero) nota = "Muéstralo o reenvíalo mientras el paquete esté en portería. Al reclamar se cotejan nombres y apellidos con la cédula o documento.";
      else if (j.formato_codigo === "barras") nota = "Muéstralo o reenvíalo al residente mientras el paquete esté en portería: el código de barras es una alternativa válida, aunque no es tan seguro como el QR y no reemplaza la evidencia firmada.";
      return {
        titulo: "Código de reclamo del paquete",
        qr: j.qr_data_uri,
        formato: j.formato_codigo,
        codigo: codigo,
        nota,
        avisoTercero: p.tercero,
        nombreArchivo: "paquete-vie-" + (codigo || "paquete") + ".png",
        texto: texto,
      };
    });
  }));
}
