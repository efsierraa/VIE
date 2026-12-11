// Plataforma: organizaciones, conjuntos y administradores por invitación.
// Cada formulario y botón declara su acción en data-accion; el estado vive en
// el DOM/URL, sin variables globales compartidas.

const CLAVE_INVITACION = "vie_invitacion";

function esc(texto) {
  const mapa = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"};
  return String(texto).replace(/[&<>"']/g, c => mapa[c]);
}

function idValido(valor) {
  const numero = Number(valor);
  return Number.isInteger(numero) && numero > 0 ? numero : null;
}

async function pedir(url, metodo, cuerpo) {
  let respuesta;
  try {
    respuesta = await fetch(url, {
      method: metodo,
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(cuerpo || {})
    });
  } catch (error) {
    alert("No se pudo conectar con el servidor");
    return null;
  }
  const datos = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    alert(datos.detail || "No se pudo completar la operación");
    return null;
  }
  return datos;
}

async function guardar(url, metodo, cuerpo) {
  const datos = await pedir(url, metodo, cuerpo);
  if (datos) location.reload();
  return datos;
}

function mostrarInvitacion(ruta) {
  if (!ruta) return;
  const caja = document.getElementById("invitacion-box");
  const enlace = document.getElementById("invitacion-url");
  if (!caja || !enlace) return;
  caja.dataset.ruta = ruta;
  caja.hidden = false;
  enlace.innerHTML = `<a class="link-largo" href="${esc(ruta)}">${esc(location.origin + ruta)}</a>`;
  caja.scrollIntoView({block: "center"});
}

// Tras crear o renovar la invitación se recarga para que la tabla de admins
// refleje el estado pendiente; el enlace sobrevive a la recarga en sessionStorage.
function entregarInvitacion(ruta) {
  if (!ruta) return;
  try {
    sessionStorage.setItem(CLAVE_INVITACION, ruta);
    location.reload();
  } catch (error) {
    mostrarInvitacion(ruta);
  }
}

function tomarPendiente() {
  try {
    const ruta = sessionStorage.getItem(CLAVE_INVITACION);
    sessionStorage.removeItem(CLAVE_INVITACION);
    return ruta;
  } catch (error) {
    return null;
  }
}

const pendiente = tomarPendiente();
if (pendiente) mostrarInvitacion(pendiente);

document.addEventListener("submit", async evento => {
  const form = evento.target.closest("form[data-accion]");
  if (!form) return;
  evento.preventDefault();
  const datos = Object.fromEntries(new FormData(form).entries());

  if (form.dataset.accion === "organizacion") {
    await guardar("/api/plataforma/organizaciones", "POST", {nombre: datos.nombre});
    return;
  }

  if (form.dataset.accion === "conjunto") {
    const orgId = idValido(form.dataset.org);
    if (!orgId) return;
    await guardar("/api/plataforma/conjuntos", "POST", {
      organization_id: orgId,
      nombre: datos.nombre,
      codigo: datos.codigo
    });
    return;
  }

  if (form.dataset.accion === "editar-conjunto") {
    const conjuntoId = idValido(form.dataset.id);
    if (!conjuntoId) return;
    await guardar(`/api/plataforma/conjuntos/${conjuntoId}`, "PATCH", {
      nombre: datos.nombre,
      codigo: datos.codigo,
      activo: datos.activo === "on"
    });
    return;
  }

  if (form.dataset.accion === "admin") {
    const conjuntoId = idValido(form.dataset.conjunto);
    if (!conjuntoId) return;
    const respuesta = await pedir(`/api/plataforma/conjuntos/${conjuntoId}/admins`, "POST", {
      nombres: datos.nombres,
      apellidos: datos.apellidos,
      username: datos.username
    });
    if (!respuesta) return;
    entregarInvitacion(respuesta.invitacion_url);
  }
});

document.addEventListener("click", async evento => {
  const boton = evento.target.closest("button[data-accion]");
  if (!boton) return;
  const registroId = idValido(boton.dataset.id);

  if (boton.dataset.accion === "estado-conjunto") {
    if (!registroId) return;
    const activar = boton.dataset.activo === "1";
    const pregunta = activar
      ? "¿Activar este conjunto? Sus usuarios podrán entrar de nuevo."
      : "¿Desactivar este conjunto? Bloquea el login y las sesiones abiertas de sus usuarios; los datos quedan intactos.";
    if (!confirm(pregunta)) return;
    await guardar(`/api/plataforma/conjuntos/${registroId}`, "PATCH", {activo: activar});
    return;
  }

  if (boton.dataset.accion === "estado-admin") {
    if (!registroId) return;
    const activar = boton.dataset.activo === "1";
    if (!activar && !confirm("¿Desactivar esta cuenta de administración? Su enlace pendiente queda revocado.")) return;
    await guardar(`/api/plataforma/admins/${registroId}/estado`, "PATCH", {activo: activar});
    return;
  }

  if (boton.dataset.accion === "invitar") {
    if (!registroId) return;
    if (!confirm("Se invalida el enlace anterior y la cuenta vuelve a estado pendiente. ¿Continuar?")) return;
    const respuesta = await pedir(`/api/plataforma/admins/${registroId}/invitacion`, "POST", {});
    if (respuesta) entregarInvitacion(respuesta.invitacion_url);
  }
});

const botonCopiar = document.getElementById("copiar-invitacion");
if (botonCopiar) {
  botonCopiar.addEventListener("click", async () => {
    const caja = document.getElementById("invitacion-box");
    const ruta = caja ? caja.dataset.ruta : "";
    if (!ruta) {
      alert("No hay un enlace para copiar.");
      return;
    }
    try {
      await navigator.clipboard.writeText(location.origin + ruta);
      alert("Enlace copiado.");
    } catch (error) {
      alert("No se pudo copiar; selecciona el enlace a mano.");
    }
  });
}
