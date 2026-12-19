const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const form = document.getElementById("visit-form");
const result = document.getElementById("result");

function mostrarPase(j) {
  if (!result) {
    alert("No se pudo mostrar el pase. Actualiza la página e inténtalo de nuevo.");
    return;
  }
  if (!j || !j.visit || typeof j.qr_data_uri !== "string" || typeof j.token !== "string") {
    alert("No se pudo mostrar el pase. Inténtalo de nuevo.");
    return;
  }
  const v = j.visit;
  const codigoBase = v.short_code || "";
  const codigo = codigoBase || "(sin código)";
  const archivoCodigo = codigoBase || "pase";
  const aviso = ocultarAviso("result-aviso");
  // Visible antes de cambiar el contenido para que aria-live lo anuncie.
  result.classList.remove("hidden");
  if (aviso) {
    aviso.textContent = codigoBase
      ? "Pase generado. Código para portería: " + codigoBase + "."
      : "Pase generado.";
    aviso.hidden = false;
  }
  const qr = document.getElementById("qr-img");
  if (qr) {
    qr.src = j.qr_data_uri;
    aplicarFormatoCodigoImg(qr, j.formato_codigo);
  }
  const token = document.getElementById("token");
  if (token) token.textContent = j.token;
  const corto = document.getElementById("short-code");
  if (corto) corto.textContent = codigo;
  const nota = document.getElementById("pase-nota");
  if (nota) {
    if (v.status === "dentro") {
      nota.textContent = "La visita ya ingresó. El código sigue sirviendo para marcar la salida, y puedes compartir el pase para mostrar la información en portería.";
      nota.classList.remove("hidden");
    } else {
      nota.textContent = "";
      nota.classList.add("hidden");
    }
  }
  const text = "Pase de ingreso VIE\n" +
    "Visitante: " + v.visitor_name + "\n" +
    "Asunto: " + v.subject + "\n" +
    "Torre " + v.tower + " — Apto " + v.apartment + "\n" +
    (codigoBase ? "Código para portería: " + codigoBase + "\n" : "") +
    "Un solo uso.";
  const wa = document.getElementById("btn-wa");
  if (wa) {
    wa.onclick = () => enviarPaseWhatsapp(j.qr_data_uri, text, "pase-vie-" + archivoCodigo + ".png");
  }
  const dl = document.getElementById("btn-download");
  if (dl) {
    dl.href = j.qr_data_uri;
    dl.download = "pase-vie-" + archivoCodigo + ".png";
  }
  irAlResultado(result);
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(form).entries());
  let docVisita = null;
  try {
    docVisita = window.Identificacion ? Identificacion.leer(form) : null;
  } catch (err) {
    console.error("leer identificación:", err);
    alert("No se pudo leer la identificación del formulario. Inténtalo de nuevo.");
    return;
  }
  if (docVisita) {
    const usaDocumento = Boolean(
      docVisita.numero || docVisita.foto || docVisita.firma || docVisita.contenido
    );
    const evidenciaNueva = Boolean(docVisita.foto || docVisita.contenido);
    if (usaDocumento && (!docVisita.numero || !evidenciaNueva)) {
      Identificacion.marcarError(
        form,
        !docVisita.numero
          ? "Escribe el número del documento."
          : "Falta evidencia: escanea el código del documento o toma una foto de soporte."
      );
      return;
    }
    data.id_tipo = docVisita.tipo;
    data.id_number = docVisita.numero;
    data.id_metodo = docVisita.metodo;
    data.id_firma = docVisita.firma;
    if (docVisita.contenido) data.id_contenido = docVisita.contenido;
    else delete data.id_contenido;
    if (docVisita.foto) data.id_foto_b64 = docVisita.foto;
    else delete data.id_foto_b64;
  }
  data.hours = parseInt(data.hours, 10);
  let r;
  let j;
  try {
    r = await fetch("/api/visits", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)});
    j = await leerJson(r);
  } catch (error) {
    console.error("crear visita:", error);
    alert("No se pudo crear la visita. " + AVISO_SIN_CONEXION);
    return;
  }
  if (!r.ok || !j.ok) { alert(j.detail || "Error creando la visita"); return; }
  mostrarPase(j);
  form.reset();
  if (window.Identificacion) Identificacion.reiniciar(form);
  sincronizarRolVisitante(document.getElementById("rol-visita"), document.getElementById("rol-visita-otro-campo"));
});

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
  if (r.ok && j.ok) mostrarPase(j);
  else alert(j.detail || "No se pudo abrir el pase");
}));

document.querySelectorAll("[data-pkgqr]").forEach(btn => btn.addEventListener("click", () => {
  const img = document.getElementById("pkgqr-" + btn.dataset.pkgqr);
  if (img) img.classList.toggle("hidden");
}));

document.querySelectorAll("[data-confirmar]").forEach(btn => btn.addEventListener("click", async () => {
  const fila = btn.closest("tr");
  const codigo = fila && fila.querySelector("strong") ? fila.querySelector("strong").textContent.trim() : "";
  if (!confirm("¿Confirmas que recibiste el paquete " + codigo + "? Esta acción no se puede deshacer.")) return;
  const r = await fetch("/api/packages/" + btn.dataset.confirmar + "/confirmar", {method: "POST"});
  if (r.ok) location.reload();
  else { const j = await r.json(); alert(j.detail || "Error"); }
}));

document.querySelectorAll("[data-disputar]").forEach(btn => btn.addEventListener("click", async () => {
  if (!confirm("¿Confirmas que NO recibiste este paquete? Administración revisará el documento de quien reclamó y la verificación de portería; podrás dar tu versión al resolver la disputa.")) return;
  const r = await fetch("/api/packages/" + btn.dataset.disputar + "/disputar", {method: "POST"});
  if (r.ok) location.reload();
  else { const j = await r.json(); alert(j.detail || "Error"); }
}));

document.querySelectorAll("[data-resolver]").forEach(btn => btn.addEventListener("click", async () => {
  if (!confirm("Al aceptar, el paquete quedará como recibido cuando portería también confirme. Si aún no lo recibiste, no aceptes y contacta administración. ¿Aceptas y confirmas la recepción?")) return;
  const r = await fetch("/api/packages/" + btn.dataset.resolver + "/resolver", {method: "POST"});
  const j = await r.json();
  if (r.ok && j.ok) {
    alert(j.resuelta ? "Disputa resuelta: el paquete quedó confirmado como recibido." : "Tu acuerdo quedó registrado; falta que portería confirme.");
    location.reload();
  } else {
    alert(j.detail || "Error resolviendo la disputa");
  }
}));

document.querySelectorAll("[data-cancel]").forEach(btn => btn.addEventListener("click", async () => {
  const fila = btn.closest("tr");
  const codigo = fila && fila.querySelector("strong") ? fila.querySelector("strong").textContent.trim() : "";
  if (!confirm("¿Cancelar la visita con código " + codigo + "? El código dejará de funcionar y no se puede recuperar.")) return;
  const r = await fetch("/api/visits/" + btn.dataset.cancel + "/cancel", {method: "POST"});
  if (r.ok) location.reload();
  else { const j = await r.json(); alert(j.detail || "No se pudo cancelar"); }
}));
