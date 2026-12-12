const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const form = document.getElementById("visit-form");
const result = document.getElementById("result");

function mostrarPase(j) {
  if (!result) {
    alert("No se pudo mostrar el pase. Actualiza la página e inténtalo de nuevo.");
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
  if (qr) qr.src = j.qr_data_uri;
  const token = document.getElementById("token");
  if (token) token.textContent = j.token;
  const corto = document.getElementById("short-code");
  if (corto) corto.textContent = codigo;
  const nota = document.getElementById("pase-nota");
  if (nota) {
    if (v.status === "dentro") {
      nota.textContent = "La visita ya ingresó. El QR sigue sirviendo para marcar la salida, y puedes compartir el pase para mostrar la información en portería.";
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
    if (v.visitor_celular) {
      wa.classList.remove("hidden");
      wa.onclick = () => enviarPaseWhatsapp(j.qr_data_uri, text, "pase-vie-" + archivoCodigo + ".png");
    } else {
      wa.classList.add("hidden");
    }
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
  data.hours = parseInt(data.hours, 10);
  const r = await fetch("/api/visits", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)});
  const j = await r.json();
  if (!r.ok) { alert(j.detail || "Error creando la visita"); return; }
  mostrarPase(j);
  form.reset();
});

document.querySelectorAll("[data-verqr]").forEach(btn => btn.addEventListener("click", async () => {
  const r = await fetch("/api/visits/" + btn.dataset.verqr + "/pass");
  const j = await r.json();
  if (r.ok && j.ok) mostrarPase(j);
  else alert(j.detail || "No se pudo abrir el pase");
}));

document.querySelectorAll("[data-pkgqr]").forEach(btn => btn.addEventListener("click", () => {
  const img = document.getElementById("pkgqr-" + btn.dataset.pkgqr);
  if (img) img.classList.toggle("hidden");
}));

// Visor de la foto del paquete: la miniatura ya trae la imagen en un data URI.
const visorFoto = document.getElementById("visor-foto");
const visorFotoImg = document.getElementById("visor-foto-img");
const btnCerrarFoto = visorFoto ? visorFoto.querySelector("[data-cerrar-foto]") : null;
let disparadorFoto = null;

// Delegado: también cubre miniaturas que se agreguen sin recargar la página.
document.addEventListener("click", e => {
  const btn = e.target instanceof Element ? e.target.closest("[data-ampliar-foto]") : null;
  if (!btn) return;
  const miniatura = btn.querySelector("img");
  const origen = miniatura ? miniatura.getAttribute("src") : "";
  if (!visorFoto || !visorFotoImg || !origen) return;
  disparadorFoto = btn;
  visorFotoImg.src = origen;
  visorFotoImg.alt = btn.dataset.fotoAlt || "Foto del paquete";
  if (!visorFoto.open) visorFoto.showModal();
  if (btnCerrarFoto) btnCerrarFoto.focus();
});

if (visorFoto) {
  if (btnCerrarFoto) btnCerrarFoto.addEventListener("click", () => visorFoto.close());
  // El fondo del diálogo también cierra; el marco interior no.
  visorFoto.addEventListener("click", e => { if (e.target === visorFoto) visorFoto.close(); });
  visorFoto.addEventListener("close", () => {
    if (visorFotoImg) {
      visorFotoImg.removeAttribute("src");
      visorFotoImg.alt = "";
    }
    if (disparadorFoto && disparadorFoto.isConnected) disparadorFoto.focus();
    disparadorFoto = null;
  });
}

document.querySelectorAll("[data-confirmar]").forEach(btn => btn.addEventListener("click", async () => {
  const fila = btn.closest("tr");
  const codigo = fila && fila.querySelector("strong") ? fila.querySelector("strong").textContent.trim() : "";
  if (!confirm("¿Confirmas que recibiste el paquete " + codigo + "? Esta acción no se puede deshacer.")) return;
  const r = await fetch("/api/packages/" + btn.dataset.confirmar + "/confirmar", {method: "POST"});
  if (r.ok) location.reload();
  else { const j = await r.json(); alert(j.detail || "Error"); }
}));

document.querySelectorAll("[data-disputar]").forEach(btn => btn.addEventListener("click", async () => {
  if (!confirm("¿Confirmas que NO recibiste este paquete? Administración lo revisará.")) return;
  const r = await fetch("/api/packages/" + btn.dataset.disputar + "/disputar", {method: "POST"});
  if (r.ok) location.reload();
  else { const j = await r.json(); alert(j.detail || "Error"); }
}));

document.querySelectorAll("[data-resolver]").forEach(btn => btn.addEventListener("click", async () => {
  if (!confirm("¿Confirmas que la disputa quedó resuelta? La otra parte también debe aceptar.")) return;
  const r = await fetch("/api/packages/" + btn.dataset.resolver + "/resolver", {method: "POST"});
  const j = await r.json();
  if (r.ok && j.ok) {
    alert(j.resuelta ? "Disputa resuelta: el paquete quedó confirmado." : "Tu acuerdo quedó registrado; falta que la otra parte confirme.");
    location.reload();
  } else {
    alert(j.detail || "Error resolviendo la disputa");
  }
}));

document.querySelectorAll("[data-cancel]").forEach(btn => btn.addEventListener("click", async () => {
  const fila = btn.closest("tr");
  const codigo = fila && fila.querySelector("strong") ? fila.querySelector("strong").textContent.trim() : "";
  if (!confirm("¿Cancelar la visita con código " + codigo + "? El QR dejará de funcionar y no se puede recuperar.")) return;
  const r = await fetch("/api/visits/" + btn.dataset.cancel + "/cancel", {method: "POST"});
  if (r.ok) location.reload();
  else { const j = await r.json(); alert(j.detail || "No se pudo cancelar"); }
}));
