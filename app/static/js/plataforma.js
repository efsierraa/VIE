// Plataforma: organizaciones, conjuntos y administradores por invitación.
// Cada formulario y botón declara su acción en data-accion; el estado vive en
// el DOM/URL, sin variables globales compartidas.

const CLAVE_INVITACION = "vie_invitacion";
const DESTINO_INVITACION = "#invitacion-box";
const MENSAJE_ENLACE_COPIADO = "Enlace copiado. Si se pierde, genera uno nuevo.";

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

function idValido(valor) {
  const numero = Number(valor);
  return Number.isInteger(numero) && numero > 0 ? numero : null;
}

function idObligatorio(valor) {
  const id = idValido(valor);
  if (!id) alert("No se pudo identificar el registro. Recarga la página.");
  return id;
}

function rutaPropia(ruta) {
  return typeof ruta === "string" && /^\/invitacion\/[A-Za-z0-9_-]+$/.test(ruta);
}

const AVISO_ENLACE_PENDIENTE = "Hay un enlace de invitación sin copiar; se perderá. ¿Continuar?";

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
  if (respuesta.status === 401) {
    // Sesión vencida: no hay forma de continuar sin volver a entrar.
    alert("Tu sesión expiró. Vuelve a iniciar sesión.");
    location.reload();
    return null;
  }
  const crudo = await respuesta.json().catch(() => ({}));
  const datos = crudo && typeof crudo === "object" ? crudo : {};
  if (respuesta.status === 403) {
    alert("No tienes permisos para esta operación.");
    return null;
  }
  if (!respuesta.ok) {
    const detalle = typeof datos.detail === "string" ? datos.detail : "";
    alert(detalle || "No se pudo completar la operación");
    return null;
  }
  return datos;
}

// Guarda y recarga con el resultado a la vista. `destino` puede ser un selector
// fijo o una función que lo calcule con la respuesta (los ids nuevos).
async function guardar(url, metodo, cuerpo, destino) {
  const datos = await pedir(url, metodo, cuerpo);
  if (!datos) return null;
  let valor = null;
  if (typeof destino === "function") {
    try {
      valor = destino(datos);
    } catch (error) {
      valor = null;  // la recarga sigue aunque falle el selector
    }
  } else {
    valor = destino;
  }
  if (valor) recordarDestino(valor);
  // Un filtro de búsqueda activo podría ocultar el resultado: se limpia.
  const actual = new URL(location.href);
  if (actual.searchParams.has("q")) {
    actual.searchParams.delete("q");
    history.replaceState(null, "", actual);
  }
  location.reload();
  return datos;
}

function mostrarInvitacion(ruta) {
  // Solo rutas relativas propias: nada de esquemas ni hosts externos.
  if (!rutaPropia(ruta)) return false;
  const caja = document.getElementById("invitacion-box");
  const enlace = document.getElementById("invitacion-url");
  if (!caja || !enlace) return false;
  ocultarEstadoInvitacion();
  const ancla = document.createElement("a");
  ancla.className = "link-largo";
  ancla.href = ruta;
  ancla.textContent = location.origin + ruta;
  // Visible antes de insertar el enlace para que aria-live lo anuncie.
  caja.hidden = false;
  enlace.replaceChildren(ancla);
  caja.dataset.ruta = ruta;
  // Sin scroll aquí: tras la recarga lo mueve el helper en load. En los flujos
  // sin recarga, quien llama hace irAlResultado().
  return true;
}

function olvidarPendiente() {
  try {
    sessionStorage.removeItem(CLAVE_INVITACION);
  } catch (error) {
    return false;
  }
  return true;
}

// Tras crear o renovar la invitación se recarga para que la tabla de admins
// refleje el estado pendiente; el enlace sobrevive a la recarga en sessionStorage.
function entregarInvitacion(ruta) {
  if (!rutaPropia(ruta)) {
    alert("No se recibió un enlace de invitación válido; genera uno nuevo.");
    return;
  }
  try {
    sessionStorage.setItem(CLAVE_INVITACION, ruta);
  } catch (error) {
    olvidarPendiente();
    if (!mostrarInvitacion(ruta)) {
      alert("No se pudo mostrar el enlace de invitación; genera uno nuevo.");
      return;
    }
    mostrarEstadoInvitacion("Copia el enlace ahora: no se conservará al recargar la página.", "error");
    irAlResultado(DESTINO_INVITACION, {enfocar: false});
    const boton = document.getElementById("copiar-invitacion");
    if (boton) boton.focus({preventScroll: true});
    return;
  }
  recordarDestino(DESTINO_INVITACION);
  location.reload();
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
    return sessionStorage.getItem(CLAVE_INVITACION);
  } catch (error) {
    return null;
  }
}

function procesarInvitacion(respuesta, mensajeSinEnlace) {
  if (!rutaPropia(respuesta.invitacion_url)) {
    alert(mensajeSinEnlace);
    return;
  }
  entregarInvitacion(respuesta.invitacion_url);
}

const pendiente = leerPendiente();
if (pendiente) {
  if (rutaPropia(pendiente) && mostrarInvitacion(pendiente)) {
    olvidarPendiente();
  } else {
    alert("No se pudo mostrar el enlace de invitación guardado; genera uno nuevo.");
  }
}

// app.js ya hizo irAlResultado(..., {enfocar:false}); se cancela para que el
// foco caiga en el botón que resuelve el resultado.
document.addEventListener("vie-destino-listo", evento => {
  if (!evento.detail || evento.detail.destino !== DESTINO_INVITACION) return;
  evento.preventDefault();
  const boton = document.getElementById("copiar-invitacion");
  if (boton) boton.focus({preventScroll: true});
});

// El catálogo se filtra en el cliente, sin paginación en el servidor. El techo
// previsto son ~200 conjuntos; por encima de eso habrá que paginar (otro issue).
// Los textos ya vienen normalizados del servidor: aquí solo se compara.
// Misma normalización que _texto_busqueda() en web.py: NFKD y minúsculas.
function normalizarBusqueda(texto) {
  return texto.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/\s+/g, " ").trim();
}

function plural(cantidad, singular, plural) {
  return `${cantidad} ${cantidad === 1 ? singular : plural}`;
}

const entradaBusqueda = document.getElementById("plataforma-busqueda");
const filtroPendientes = document.getElementById("plataforma-solo-pendientes");
const contadores = document.getElementById("plataforma-contadores");
const vacio = document.getElementById("plataforma-vacio");
const vacioTexto = document.getElementById("plataforma-vacio-texto");

function aplicarFiltroPlataforma() {
  if (!entradaBusqueda) return;
  const consulta = normalizarBusqueda(entradaBusqueda.value);
  const soloPendientes = Boolean(filtroPendientes && filtroPendientes.checked);
  let nOrgs = 0;
  let nConjuntos = 0;
  let nPendientes = 0;

  document.querySelectorAll("details.org").forEach(org => {
    const coincideOrg = consulta !== "" && (org.dataset.buscar || "").includes(consulta);
    const mostrarTodos = consulta === "" || coincideOrg;
    let conjuntosVisibles = 0;
    let pendientesOrg = 0;

    org.querySelectorAll(".conjunto").forEach(conjunto => {
      const coincideConjunto = consulta !== "" && (conjunto.dataset.buscar || "").includes(consulta);
      const pendientesConjunto = Number(conjunto.dataset.pendientes || "0");
      const visible = (mostrarTodos || coincideConjunto) && (!soloPendientes || pendientesConjunto > 0);
      conjunto.hidden = !visible;
      // El resaltado solo marca conjuntos que coinciden por nombre, código o
      // admin; una organización encontrada por su nombre muestra todo sin ruido.
      conjunto.dataset.coincide = consulta !== "" && coincideConjunto ? "1" : "";
      if (!visible) return;
      conjuntosVisibles += 1;
      nConjuntos += 1;
      pendientesOrg += pendientesConjunto;
      nPendientes += pendientesConjunto;
    });

    // Con el filtro de pendientes, una organización sin conjuntos nunca tiene
    // pendientes y queda fuera aunque su nombre coincida.
    const visible = soloPendientes
      ? pendientesOrg > 0
      : (mostrarTodos || conjuntosVisibles > 0);
    org.hidden = !visible;
    if (visible) nOrgs += 1;
  });

  // Buscar abre lo encontrado, pero solo cuando el resultado es corto: abrir
  // cincuenta organizaciones porque todas comparten el prefijo sería un muro.
  // Un código exacto produce una sola organización y siempre la abre.
  if (consulta !== "" && nOrgs > 0 && nOrgs <= 3) {
    document.querySelectorAll("details.org:not([hidden])").forEach(org => {
      org.open = true;
    });
  }

  if (contadores) {
    contadores.textContent = [
      plural(nOrgs, "organización", "organizaciones"),
      plural(nConjuntos, "conjunto", "conjuntos"),
      plural(nPendientes, "invitación pendiente", "invitaciones pendientes")
    ].join(" · ");
  }

  if (vacio && vacioTexto) {
    vacio.hidden = !((consulta !== "" || soloPendientes) && nOrgs === 0);
    if (vacio.hidden) return;
    const texto = entradaBusqueda.value.trim();
    if (consulta === "") {
      vacioTexto.textContent = "No hay organizaciones con invitaciones pendientes.";
    } else if (soloPendientes) {
      vacioTexto.textContent = `Ningún conjunto coincide con «${texto}» y tiene invitaciones pendientes.`;
    } else {
      vacioTexto.textContent = `Ningún conjunto coincide con «${texto}».`;
    }
  }
}

function sincronizarBusquedaEnUrl() {
  if (!entradaBusqueda) return;
  const url = new URL(location.href);
  const texto = entradaBusqueda.value.trim();
  if (texto) url.searchParams.set("q", texto);
  else url.searchParams.delete("q");
  history.replaceState(null, "", url);
}

if (entradaBusqueda) {
  const consultaInicial = new URLSearchParams(location.search).get("q");
  if (consultaInicial) entradaBusqueda.value = consultaInicial;
  aplicarFiltroPlataforma();
  entradaBusqueda.addEventListener("input", () => {
    aplicarFiltroPlataforma();
    sincronizarBusquedaEnUrl();
  });
  if (filtroPendientes) filtroPendientes.addEventListener("change", aplicarFiltroPlataforma);
  window.addEventListener("popstate", () => {
    entradaBusqueda.value = new URLSearchParams(location.search).get("q") || "";
    aplicarFiltroPlataforma();
  });
}

document.addEventListener("submit", async evento => {
  const form = evento.target instanceof Element ? evento.target : null;
  if (!form || !form.matches("form[data-accion]")) return;
  evento.preventDefault();
  const datos = Object.fromEntries(new FormData(form).entries());
  const botonEnvio = form.querySelector("button[type=submit]");
  if (botonEnvio) botonEnvio.disabled = true;  // un doble envío crearía dos cuentas
  try {
    if (form.dataset.accion === "organizacion") {
      if (!datos.nombre || !datos.nombre.trim()) {
        alert("Escribe el nombre de la organización.");
        return;
      }
      await guardar("/api/plataforma/organizaciones", "POST", {nombre: datos.nombre},
        respuesta => respuesta.organization ? "details.org" + selectorAtributo("data-org", respuesta.organization.id) : null);
      return;
    }

    if (form.dataset.accion === "editar-organizacion") {
      const orgId = idObligatorio(form.dataset.id);
      if (!orgId) return;
      if (!datos.nombre) {
        alert("Escribe el nombre de la organización.");
        return;
      }
      await guardar(`/api/plataforma/organizaciones/${orgId}`, "PATCH", {nombre: datos.nombre},
        "details.org" + selectorAtributo("data-org", orgId));
      return;
    }

    if (form.dataset.accion === "conjunto") {
      const orgId = idObligatorio(datos.organization_id);
      if (!orgId) return;
      if (!datos.nombre || !datos.nombre.trim() || !datos.codigo || !datos.codigo.trim()) {
        alert("Completa el nombre y el código del conjunto.");
        return;
      }
      await guardar("/api/plataforma/conjuntos", "POST", {
        organization_id: orgId,
        nombre: datos.nombre,
        codigo: datos.codigo
      }, respuesta => respuesta.conjunto ? ".conjunto" + selectorAtributo("data-conjunto", respuesta.conjunto.id) : null);
      return;
    }

    if (form.dataset.accion === "editar-conjunto") {
      const conjuntoId = idObligatorio(form.dataset.id);
      if (!conjuntoId) return;
      const estabaActivo = form.dataset.activoActual === "1";
      const casilla = form.querySelector("input[name=activo]");
      if (!datos.nombre || !datos.codigo) {
        alert("Completa el nombre y el código del conjunto.");
        if (casilla) casilla.checked = estabaActivo;
        return;
      }
      const quedaActivo = "activo" in datos;
      if (estabaActivo && !quedaActivo &&
          !confirm("Desmarcar «Activo» desactiva el conjunto y corta el acceso de todos sus usuarios. ¿Guardar igual?")) {
        if (casilla) casilla.checked = estabaActivo;  // la vista vuelve al estado real
        return;
      }
      // El estado solo viaja si cambió: editar el nombre no desactiva nada.
      const cuerpo = {nombre: datos.nombre, codigo: datos.codigo};
      if (estabaActivo !== quedaActivo) cuerpo.activo = quedaActivo;
      await guardar(`/api/plataforma/conjuntos/${conjuntoId}`, "PATCH", cuerpo,
        ".conjunto" + selectorAtributo("data-conjunto", conjuntoId));
      return;
    }

    if (form.dataset.accion === "admin") {
      const conjuntoId = idObligatorio(form.dataset.conjunto);
      if (!conjuntoId) return;
      if (hayPendiente() && !confirm(AVISO_ENLACE_PENDIENTE)) return;
      const respuesta = await pedir(`/api/plataforma/conjuntos/${conjuntoId}/admins`, "POST", {
        nombres: datos.nombres,
        apellidos: datos.apellidos,
        username: datos.username
      });
      if (!respuesta) return;
      procesarInvitacion(respuesta, "La cuenta quedó pendiente, pero no se recibió el enlace. Genera una nueva invitación.");
      return;
    }

    alert("Acción no reconocida. Recarga la página.");
  } finally {
    if (botonEnvio) botonEnvio.disabled = false;
  }
});

document.addEventListener("click", async evento => {
  const origen = evento.target instanceof Element ? evento.target : null;
  const boton = origen ? origen.closest("button[data-accion]") : null;
  if (!boton || boton.form || boton.disabled) return;  // los botones de un formulario los maneja submit

  // Un doble clic no dispara dos peticiones: invitar dos veces invalidaría el
  // enlace que se acaba de mostrar.
  boton.disabled = true;
  try {
    if (boton.dataset.accion === "estado-conjunto") {
      const conjuntoId = idObligatorio(boton.dataset.id);
      if (!conjuntoId) return;
      const activar = boton.dataset.activoDestino === "1";
      const pregunta = activar
        ? "¿Activar este conjunto? Sus usuarios podrán entrar de nuevo."
        : "¿Desactivar este conjunto? Bloquea el login y las sesiones abiertas de sus usuarios; los datos quedan intactos.";
      if (!confirm(pregunta)) return;
      await guardar(`/api/plataforma/conjuntos/${conjuntoId}`, "PATCH", {activo: activar},
        ".conjunto" + selectorAtributo("data-conjunto", conjuntoId));
      return;
    }

    if (boton.dataset.accion === "estado-admin") {
      const adminId = idObligatorio(boton.dataset.id);
      if (!adminId) return;
      const activar = boton.dataset.activoDestino === "1";
      if (!activar && !confirm("¿Desactivar esta cuenta de administración? Su enlace pendiente queda revocado.")) return;
      const fila = boton.closest("tr");
      const usuario = fila ? fila.dataset.usuario : "";
      await guardar(`/api/plataforma/admins/${adminId}/estado`, "PATCH", {activo: activar},
        "tr" + selectorAtributo("data-admin-id", adminId));
      return;
    }

    if (boton.dataset.accion === "invitar") {
      const adminId = idObligatorio(boton.dataset.id);
      if (!adminId) return;
      const aviso = boton.dataset.activoActual === "1"
        ? "Se invalida el enlace anterior; la cuenta queda pendiente y pierde el segundo factor (2FA). ¿Continuar?"
        : "Se invalida el enlace anterior y se genera uno nuevo. ¿Continuar?";
      if (!confirm(aviso)) return;
      const respuesta = await pedir(`/api/plataforma/admins/${adminId}/invitacion`, "POST", {});
      if (!respuesta) return;
      procesarInvitacion(respuesta, "La invitación se regeneró, pero no se recibió el enlace. Vuelve a intentarlo.");
      return;
    }

    alert("Acción no reconocida. Recarga la página.");
  } finally {
    boton.disabled = false;
  }
});

const botonCopiar = document.getElementById("copiar-invitacion");
if (botonCopiar) {
  botonCopiar.addEventListener("click", async () => {
    const caja = document.getElementById("invitacion-box");
    const contenedor = document.getElementById("invitacion-url");
    const ruta = caja ? caja.dataset.ruta : "";
    if (!ruta) {
      alert("No hay un enlace para copiar.");
      return;
    }
    try {
      await navigator.clipboard.writeText(location.origin + ruta);
    } catch (error) {
      alert("No se pudo copiar; selecciona el enlace a mano.");
      return;
    }
    // Al copiar, el token se borra del DOM y de sessionStorage.
    if (caja) caja.dataset.ruta = "";
    if (contenedor) contenedor.textContent = "";
    olvidarPendiente();
    const estado = mostrarEstadoInvitacion(MENSAJE_ENLACE_COPIADO, "ok");
    if (estado) irAlResultado(estado, {enfocar: false});
  });
}
