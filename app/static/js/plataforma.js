// Plataforma: organizaciones, conjuntos y administradores por invitación.
// Cada formulario y botón declara su acción en data-accion; el estado vive en
// el DOM/URL, sin variables globales compartidas.

function idValido(valor) {
  const numero = Number(valor);
  return Number.isInteger(numero) && numero > 0 ? numero : null;
}

function idObligatorio(valor) {
  const id = idValido(valor);
  if (!id) alert("No se pudo identificar el registro. Recarga la página.");
  return id;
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

function entregarRespuestaInvitacion(respuesta, mensajeSinEnlace) {
  if (typeof procesarInvitacion === "function") {
    procesarInvitacion(respuesta, mensajeSinEnlace);
    return;
  }
  const ruta = respuesta && typeof respuesta.invitacion_url === "string" && /^\/invitacion\/[A-Za-z0-9_-]+$/.test(respuesta.invitacion_url)
    ? respuesta.invitacion_url
    : "";
  if (ruta) {
    const guardada = respuesta && typeof respuesta.url_publica === "string"
      ? respuesta.url_publica.replace(/\/+$/, "")
      : "";
    const base = /^https?:\/\//i.test(guardada) ? guardada : location.origin;
    prompt("No se pudo mostrar la caja de invitación. Copia el enlace:", base + ruta);
  } else {
    alert(mensajeSinEnlace);
  }
  location.reload();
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
  const submitter = evento.submitter instanceof Element ? evento.submitter : null;
  const botonEnvio = submitter || form.querySelector("button[type=submit]");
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
      if (typeof hayPendiente === "function" && hayPendiente() && !confirm(AVISO_ENLACE_PENDIENTE)) return;
      const respuesta = await pedir(`/api/plataforma/conjuntos/${conjuntoId}/admins`, "POST", {
        nombres: datos.nombres,
        apellidos: datos.apellidos,
        username: datos.username,
        celular: datos.celular || "",
        email: datos.email || ""
      });
      if (!respuesta) return;
      entregarRespuestaInvitacion(respuesta, "La cuenta quedó pendiente, pero no se recibió el enlace. Genera una nueva invitación.");
      return;
    }

    if (form.dataset.accion === "url-publica") {
      await guardar("/api/plataforma/integraciones", "PATCH", {public_url: datos.public_url || ""}, "#integraciones");
      return;
    }

    if (form.dataset.accion === "smtp") {
      const puerto = Number(datos.smtp_port);
      if (!Number.isInteger(puerto) || puerto < 1 || puerto > 65535) {
        alert("El puerto SMTP debe ser un número entre 1 y 65535.");
        return;
      }
      const cuerpo = {
        smtp_host: datos.smtp_host || "",
        smtp_port: puerto,
        smtp_user: datos.smtp_user || "",
        smtp_from: datos.smtp_from || "",
        smtp_tls: Boolean(form.querySelector("input[name=smtp_tls]") && form.querySelector("input[name=smtp_tls]").checked),
      };
      if (datos.smtp_password) cuerpo.smtp_password = datos.smtp_password;
      const maestro = form.querySelector("input[name=email_maestro_habilitado]");
      if (maestro && !maestro.disabled) cuerpo.email_maestro_habilitado = maestro.checked;
      await guardar("/api/plataforma/integraciones", "PATCH", cuerpo, "#integraciones");
      return;
    }

    if (form.dataset.accion === "whatsapp") {
      const cuerpo = {
        whatsapp_sid: datos.whatsapp_sid || "",
        whatsapp_from: datos.whatsapp_from || "",
        whatsapp_modo: datos.whatsapp_modo || "sandbox",
        plantilla_invitacion_sid: datos.plantilla_invitacion_sid || "",
        plantilla_paquete_sid: datos.plantilla_paquete_sid || "",
      };
      if (datos.whatsapp_token) cuerpo.whatsapp_token = datos.whatsapp_token;
      const maestro = form.querySelector("input[name=whatsapp_maestro_habilitado]");
      if (maestro && !maestro.disabled) cuerpo.whatsapp_maestro_habilitado = maestro.checked;
      await guardar("/api/plataforma/integraciones", "PATCH", cuerpo, "#integraciones");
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
      entregarRespuestaInvitacion(respuesta, "La invitación se regeneró, pero no se recibió el enlace. Vuelve a intentarlo.");
      return;
    }

    alert("Acción no reconocida. Recarga la página.");
  } finally {
    boton.disabled = false;
  }
});

document.addEventListener("click", async evento => {
  const origen = evento.target instanceof Element ? evento.target : null;
  const boton = origen ? origen.closest("button[data-probar-integracion]") : null;
  if (!boton || boton.disabled) return;
  const etiquetasCanal = {email: "correo", whatsapp: "WhatsApp"};
  boton.disabled = true;
  ocultarAviso("integraciones-aviso");
  try {
    const canal = boton.dataset.probarIntegracion;
    const respuesta = await pedir("/api/plataforma/integraciones/probar", "POST", {canal});
    if (!respuesta) return;
    if (!respuesta.ok) {
      alert("La prueba de conexión no respondió correctamente; revisa la configuración guardada.");
      return;
    }
    const etiqueta = etiquetasCanal[canal] || canal;
    avisarEnPagina("integraciones-aviso", "Conexión de " + etiqueta + " correcta.");
  } catch (error) {
    avisarEnPagina("integraciones-aviso", "No se pudo completar la prueba de conexión.");
  } finally {
    boton.disabled = false;
  }
});
