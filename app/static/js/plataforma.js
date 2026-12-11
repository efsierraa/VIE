// Plataforma: organizaciones, conjuntos y administradores por invitación.
// Cada formulario y botón declara su acción en data-accion; el estado vive en
// el DOM/URL, sin variables globales compartidas.

function esc(texto) {
  const mapa = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"};
  return String(texto).replace(/[&<>"']/g, c => mapa[c]);
}

async function pedir(url, metodo, cuerpo) {
  const r = await fetch(url, {
    method: metodo,
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(cuerpo || {})
  });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) {
    alert(j.detail || "No se pudo completar la operación");
    return null;
  }
  return j;
}

function mostrarInvitacion(ruta) {
  const caja = document.getElementById("invitacion-box");
  const url = location.origin + ruta;
  caja.dataset.ruta = ruta;
  caja.hidden = false;
  document.getElementById("invitacion-url").innerHTML =
    `<a class="link-largo" href="${esc(ruta)}">${esc(url)}</a>`;
  caja.scrollIntoView({block: "center"});
}

document.addEventListener("submit", async evento => {
  const form = evento.target.closest("form[data-accion]");
  if (!form) return;
  evento.preventDefault();
  const datos = Object.fromEntries(new FormData(form).entries());

  if (form.dataset.accion === "organizacion") {
    const j = await pedir("/api/plataforma/organizaciones", "POST", {nombre: datos.nombre});
    if (j) location.reload();
    return;
  }

  if (form.dataset.accion === "conjunto") {
    const j = await pedir("/api/plataforma/conjuntos", "POST", {
      organization_id: Number(form.dataset.org),
      nombre: datos.nombre,
      codigo: datos.codigo
    });
    if (j) location.reload();
    return;
  }

  if (form.dataset.accion === "editar-conjunto") {
    const j = await pedir(`/api/plataforma/conjuntos/${form.dataset.id}`, "PATCH", {
      nombre: datos.nombre,
      codigo: datos.codigo,
      activo: datos.activo === "on"
    });
    if (j) location.reload();
    return;
  }

  if (form.dataset.accion === "admin") {
    const j = await pedir(`/api/plataforma/conjuntos/${form.dataset.conjunto}/admins`, "POST", {
      nombres: datos.nombres,
      apellidos: datos.apellidos,
      username: datos.username
    });
    if (!j) return;
    mostrarInvitacion(j.invitacion_url);
    form.reset();
  }
});

document.addEventListener("click", async evento => {
  const boton = evento.target.closest("button[data-accion]");
  if (!boton) return;
  const id = boton.dataset.id;

  if (boton.dataset.accion === "estado-conjunto") {
    const activar = boton.dataset.activo === "1";
    const pregunta = activar
      ? "¿Activar este conjunto? Sus usuarios podrán entrar de nuevo."
      : "¿Desactivar este conjunto? Bloquea el login y las sesiones abiertas de sus usuarios; los datos quedan intactos.";
    if (!confirm(pregunta)) return;
    const j = await pedir(`/api/plataforma/conjuntos/${id}`, "PATCH", {activo: activar});
    if (j) location.reload();
    return;
  }

  if (boton.dataset.accion === "estado-admin") {
    const activar = boton.dataset.activo === "1";
    if (!activar && !confirm("¿Desactivar esta cuenta de administración?")) return;
    const j = await pedir(`/api/plataforma/admins/${id}/estado`, "PATCH", {activo: activar});
    if (j) location.reload();
    return;
  }

  if (boton.dataset.accion === "invitar") {
    if (!confirm("Se invalida el enlace anterior y la cuenta vuelve a estado pendiente. ¿Continuar?")) return;
    const j = await pedir(`/api/plataforma/admins/${id}/invitacion`, "POST", {});
    if (j) mostrarInvitacion(j.invitacion_url);
  }
});

document.getElementById("copiar-invitacion").addEventListener("click", async () => {
  const caja = document.getElementById("invitacion-box");
  const url = location.origin + caja.dataset.ruta;
  try {
    await navigator.clipboard.writeText(url);
    alert("Enlace copiado.");
  } catch (error) {
    alert("No se pudo copiar; selecciona el enlace a mano.");
  }
});
