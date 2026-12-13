const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));

// Un proxy o una sesión vencida pueden devolver HTML: sin esto, r.json() deja
// una promesa rechazada sin mensaje para el usuario.
async function leerJson(r) {
  try {
    return await r.json();
  } catch {
    return {};
  }
}

// Los avisos de alta, borrado y CSV se pintan al cargar sin mover el scroll:
// el destino ya lleva la vista a la fila o a la sección de cuentas.
function recordarDestinoCuenta(usuario) {
  recordarDestino(selectorFilaUsuario(usuario) || "#cuentas", "#cuentas");
}

function mostrarAvisoPendiente() {
  const aviso = document.getElementById("cuentas-aviso");
  if (!aviso) return;
  const texto = consumirAviso();
  if (!texto) return;
  aviso.hidden = false;
  aviso.textContent = texto;
}
window.addEventListener("load", mostrarAvisoPendiente);

const form = document.getElementById("user-form");
const roleSelect = document.getElementById("role-select");
const aptFields = document.getElementById("apt-fields");

// admin.js también se carga en el dashboard (/admin), donde faltan estos campos.
if (roleSelect && aptFields) {
  const toggleApt = () => {
    aptFields.style.display = roleSelect.value === "residente" ? "" : "none";
  };
  roleSelect.addEventListener("change", toggleApt);
  toggleApt();
}

if (form) {
  form.addEventListener("submit", async e => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(form).entries());
    const r = await fetch("/api/users", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)});
    const j = await leerJson(r);
    if (r.ok && j.ok) {
      // validar_usuario() del backend normaliza a minúsculas; replicarlo evita
      // perder la fila si el formulario llegara con mayúsculas.
      const usuario = String(data.username || "").trim().toLowerCase();
      recordarDestinoCuenta(usuario);
      recordarAviso(usuario ? "Cuenta creada: " + usuario + "." : "Cuenta creada.");
      location.reload();
    } else alert(j.detail || "Error creando la cuenta");
  });
}

// Edición de cuentas: nombres, celular, correo, torre y apto (el usuario y el rol no se tocan)
const editCuentaCard = document.getElementById("edit-cuenta-card");
const editCuentaForm = document.getElementById("edit-cuenta-form");
if (editCuentaCard && editCuentaForm) {
  document.querySelectorAll("[data-editar-cuenta]").forEach(btn => btn.addEventListener("click", () => {
    editCuentaForm.dataset.id = btn.dataset.editarCuenta;
    editCuentaForm.dataset.usuario = String(btn.dataset.usuario || "").trim().toLowerCase();
    document.getElementById("edit-c-usuario").textContent = btn.dataset.usuario;
    document.getElementById("edit-c-nombres").value = btn.dataset.nombres || "";
    document.getElementById("edit-c-apellidos").value = btn.dataset.apellidos || "";
    document.getElementById("edit-c-cel").value = btn.dataset.cel || "";
    document.getElementById("edit-c-email").value = btn.dataset.email || "";
    document.getElementById("edit-c-torre").value = btn.dataset.torre || "";
    document.getElementById("edit-c-apto").value = btn.dataset.apto || "";
    editCuentaCard.classList.remove("hidden");
    editCuentaCard.scrollIntoView({behavior: "smooth"});
  }));
  editCuentaForm.addEventListener("submit", async e => {
    e.preventDefault();
    const r = await fetch("/api/users/" + editCuentaForm.dataset.id + "/editar", {method: "PATCH", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
      nombres: document.getElementById("edit-c-nombres").value.trim(),
      apellidos: document.getElementById("edit-c-apellidos").value.trim(),
      celular: document.getElementById("edit-c-cel").value,
      email: document.getElementById("edit-c-email").value,
      tower: document.getElementById("edit-c-torre").value,
      apartment: document.getElementById("edit-c-apto").value,
    })});
    const j = await leerJson(r);
    if (r.ok && j.ok) {
      recordarDestinoCuenta(editCuentaForm.dataset.usuario);
      location.reload();
    } else alert(j.detail || "Error editando la cuenta");
  });
}

document.querySelectorAll("[data-toggle]").forEach(btn => btn.addEventListener("click", async e => {
  e.preventDefault();
  const fila = btn.closest("tr");
  const nombre = fila && fila.querySelectorAll("td")[1] ? fila.querySelectorAll("td")[1].textContent.trim() : "esta cuenta";
  const desactivando = btn.textContent.trim() === "Desactivar";
  if (!confirm("¿Seguro que quieres " + (desactivando ? "desactivar" : "activar") + " la cuenta de " + nombre + "?")) return;
  const r = await fetch("/api/users/" + btn.dataset.toggle + "/toggle", {method: "POST"});
  if (r.ok) {
    recordarDestinoCuenta(fila ? fila.dataset.usuario : "");
    location.reload();
  } else { const j = await leerJson(r); alert(j.detail || "Error"); }
}));

document.querySelectorAll("[data-reset]").forEach(btn => btn.addEventListener("click", async e => {
  e.preventDefault();
  ocultarAviso("cuentas-aviso");
  const nueva = prompt("Nueva clave para " + btn.dataset.nombre + " (mínimo 8 caracteres):");
  if (nueva === null) return;
  if (nueva.length < 8) { alert("Mínimo 8 caracteres"); return; }
  const r = await fetch("/api/users/" + btn.dataset.reset + "/password", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({nueva})});
  if (r.ok) avisarEnPagina("cuentas-aviso", "Clave asignada a " + btn.dataset.nombre + ".");
  else { const j = await leerJson(r); alert(j.detail || "Error"); }
}));

document.querySelectorAll("[data-2fa-reset]").forEach(btn => btn.addEventListener("click", async e => {
  e.preventDefault();
  ocultarAviso("cuentas-aviso");
  const motivo = prompt("Motivo del reinicio de 2FA para " + btn.dataset.nombre + " (queda auditado):");
  if (motivo === null) return;
  if (motivo.trim().length < 3) { alert("Indica el motivo (mínimo 3 caracteres)"); return; }
  if (!confirm("Se borra el segundo factor de " + btn.dataset.nombre + ". Tendrá que activarlo de nuevo. ¿Continuar?")) return;
  const r = await fetch("/api/users/" + btn.dataset["2faReset"] + "/2fa/reset", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({motivo: motivo.trim()})});
  const j = await leerJson(r);
  if (r.ok) avisarEnPagina("cuentas-aviso", "Segundo factor reiniciado para " + btn.dataset.nombre + ". Quedó en el control de ediciones.");
  else alert(j.detail || "Error reiniciando 2FA");
}));

document.querySelectorAll("[data-eliminar]").forEach(btn => btn.addEventListener("click", async e => {
  e.preventDefault();
  const usuario = btn.dataset.usuario;
  const escrito = prompt('Esto borra la cuenta "' + usuario + '" de forma permanente. Escribe "' + usuario + '" para confirmar:');
  if (escrito === null) return;
  if (escrito.trim() !== usuario) { alert("No coincide; no se borró nada"); return; }
  const r = await fetch("/api/users/" + btn.dataset.eliminar, {method: "DELETE"});
  const j = await leerJson(r);
  if (r.ok && j.ok) {
    recordarDestino("#cuentas");
    recordarAviso("Cuenta eliminada: " + usuario + ".");
    location.reload();
  } else alert(j.detail || "Error borrando la cuenta");
}));

const MS_AVISO_CSV = 1200;
let recargaCsv = null;
const csvForm = document.getElementById("csv-form");
if (csvForm) {
  csvForm.addEventListener("submit", async e => {
    e.preventDefault();
    clearTimeout(recargaCsv);
    const archivo = document.getElementById("csv-file").files[0];
    if (!archivo) return;
    const fd = new FormData();
    fd.append("file", archivo);
    const r = await fetch("/api/users/csv", {method: "POST", body: fd});
    const j = await leerJson(r);
    const div = document.getElementById("csv-result");
    if (r.ok && j.ok) {
      const creados = Number(j.creados) || 0;
      const errores = Array.isArray(j.errores) ? j.errores : [];
      if (creados > 0 && !errores.length) {
        recordarDestino("#cuentas");
        recordarAviso("Cuentas creadas: " + creados + ".");
        div.innerHTML = '<p class="alert ok">Cuentas creadas: ' + esc(creados) + '.</p>';
        clearTimeout(recargaCsv);
        recargaCsv = setTimeout(() => location.reload(), MS_AVISO_CSV);
        return;
      }
      if (creados > 0) recordarDestino("#cuentas");
      div.innerHTML = '<p class="alert ok">Cuentas creadas: ' + esc(creados) + '.</p>' +
        (errores.length ? '<p class="alert error">' + errores.map(esc).join("<br>") + '</p>' : '') +
        (creados > 0 ? '<p class="hint">Recarga para ver las cuentas creadas.</p>' : '');
    } else {
      // Un error se muestra donde está el formulario: sin scroll ni foco.
      div.innerHTML = '<p class="alert error">' + esc(j.detail || "Error importando el CSV") + '</p>';
    }
  });
}

// Interruptor del canal WhatsApp del conjunto (dashboard de administración).
const whatsappToggle = document.getElementById("whatsapp-toggle");
if (whatsappToggle) {
  whatsappToggle.addEventListener("change", async () => {
    const habilitado = whatsappToggle.checked;
    whatsappToggle.disabled = true;
    try {
      const r = await fetch("/api/admin/whatsapp", {
        method: "PATCH",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({habilitado}),
      });
      const j = await leerJson(r);
      if (!r.ok || !j.ok || typeof j.habilitado !== "boolean") {
        whatsappToggle.checked = !habilitado;
        alert(j.detail || "No se pudo guardar el interruptor de WhatsApp");
        return;
      }
      whatsappToggle.checked = j.habilitado;
    } catch (error) {
      whatsappToggle.checked = !habilitado;
      alert("Error de red al guardar el interruptor de WhatsApp");
    } finally {
      whatsappToggle.disabled = false;
    }
  });
}
