// Plataforma: organizaciones, conjuntos y administradores por invitación.
// Cada formulario y botón declara su acción en data-accion; el estado vive en
// el DOM/URL, sin variables globales compartidas.

function idValido(valor) {
  const numero = Number(valor);
  return Number.isInteger(numero) && numero > 0 ? numero : null;
}

function paisOpcionNormalizada(select, valor) {
  const normalizado = String(valor || "")
    .trim()
    .toUpperCase();
  const opcion =
    normalizado && select
      ? Array.from(select.options).find(
          (item) => item.value.trim().toUpperCase() === normalizado,
        )
      : null;
  return { normalizado, opcion };
}

function paisEsValido(form, valor, permitirLegado = "") {
  const select =
    form && form.querySelector ? form.querySelector("select[name=pais]") : null;
  if (!select) return true;
  const { normalizado, opcion } = paisOpcionNormalizada(select, valor);
  if (!opcion) return false;
  const legado = String(permitirLegado || "")
    .trim()
    .toUpperCase();
  if (opcion.dataset.habilitado === "1") return true;
  return opcion.dataset.legado === "1" && normalizado === legado;
}

const AVISO_RESPUESTA_ERROR = "plataforma_respuesta_error";

function idObligatorio(valor) {
  const id = idValido(valor);
  if (!id) alert(window.t("js.plataforma.id_invalido"));
  return id;
}

function notificarErrorPedir(error, alError = null) {
  const detalle =
    error && typeof error.detail === "string" && error.detail.trim()
      ? error.detail
      : window.t("js.plataforma.operacion_incompleta");
  if (typeof alError === "function") {
    alError({ ...error, detail: detalle });
    return null;
  }
  alert(detalle);
  return null;
}

async function pedir(url, metodo, cuerpo, alError = null) {
  let respuesta;
  try {
    respuesta = await fetch(url, {
      method: metodo,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cuerpo || {}),
    });
  } catch (error) {
    console.warn(AVISO_RESPUESTA_ERROR, { status: 0, codigo: "" });
    return notificarErrorPedir(
      {
        status: 0,
        detail: window.t("js.plataforma.sin_conectar"),
        data: { codigo: "" },
      },
      alError,
    );
  }
  const codigoError = respuesta.headers.get("X-Vie-Error") || "";
  if (respuesta.status === 401) {
    console.warn(AVISO_RESPUESTA_ERROR, { status: 401, codigo: codigoError });
    // Sesión reemplazada: el reload lleva a /login con el aviso del servidor;
    // no se anuncia como "sesión expirada".
    if (codigoError !== window.CODIGO_SESION_REEMPLAZADA) {
      alert(window.t("js.plataforma.sesion_expirada"));
    }
    location.reload();
    return null;
  }
  const crudo = await respuesta.json().catch(() => ({}));
  const datos = crudo && typeof crudo === "object" ? crudo : {};
  const detalleCrudo = datos.detail;
  const detalle = typeof detalleCrudo === "string" ? detalleCrudo.trim() : "";
  if (respuesta.status === 403) {
    console.warn(AVISO_RESPUESTA_ERROR, { status: 403, codigo: codigoError });
    return notificarErrorPedir(
      {
        status: 403,
        detail:
          (codigoError ? detalle : "") ||
          window.t("js.plataforma.sin_permisos"),
        data: { ...datos, codigo: codigoError },
      },
      alError,
    );
  }
  if (!respuesta.ok) {
    console.warn(AVISO_RESPUESTA_ERROR, {
      status: respuesta.status,
      codigo: codigoError,
    });
    return notificarErrorPedir(
      {
        status: respuesta.status,
        detail: detalle || window.t("js.plataforma.operacion_incompleta"),
        data: { ...datos, codigo: codigoError },
      },
      alError,
    );
  }
  return datos;
}

function entregarRespuestaInvitacion(respuesta, mensajeSinEnlace) {
  if (typeof procesarInvitacion === "function") {
    procesarInvitacion(respuesta, mensajeSinEnlace);
    return;
  }
  const ruta =
    respuesta &&
    typeof respuesta.invitacion_url === "string" &&
    /^\/invitacion\/[A-Za-z0-9_-]+$/.test(respuesta.invitacion_url)
      ? respuesta.invitacion_url
      : "";
  if (ruta) {
    const guardada =
      respuesta && typeof respuesta.url_publica === "string"
        ? respuesta.url_publica.replace(/\/+$/, "")
        : "";
    const base = /^https?:\/\//i.test(guardada) ? guardada : location.origin;
    prompt(window.t("js.plataforma.no_mostrar_caja"), base + ruta);
  } else {
    alert(mensajeSinEnlace);
  }
  location.reload();
}

// Guarda y recarga con el resultado a la vista. `destino` puede ser un selector
// fijo o una función que lo calcule con la respuesta (los ids nuevos).
// `navegarA` permite redirigir a una URL explícita (p. ej. abrir la org recién creada).
async function guardar(url, metodo, cuerpo, destino, navegarA = null) {
  const datos = await pedir(url, metodo, cuerpo);
  if (!datos) return null;
  let valor;
  if (typeof destino === "function") {
    try {
      valor = destino(datos);
    } catch (error) {
      valor = null; // la recarga sigue aunque falle el selector
    }
  } else {
    valor = destino;
  }
  if (valor) recordarDestino(valor);
  let urlDestino = "";
  if (typeof navegarA === "function") {
    try {
      urlDestino = String(navegarA(datos) || "");
    } catch {
      urlDestino = "";
    }
  } else if (typeof navegarA === "string") {
    urlDestino = navegarA;
  }
  if (urlDestino) {
    try {
      const destinoSeguro = new URL(urlDestino, location.origin);
      if (destinoSeguro.origin === location.origin) {
        location.assign(
          destinoSeguro.pathname + destinoSeguro.search + destinoSeguro.hash,
        );
        return datos;
      }
    } catch {
      /* URL malformada: cae a reload */
    }
  }
  location.reload();
  return datos;
}

// Búsqueda y paginación corren en servidor (#460). En el cliente solo se
// resaltan los conjuntos coincidentes de la página actual y se envía el
// formulario al cambiar filtros rápidos (solo pendientes / orden).
function normalizarBusqueda(texto) {
  return texto
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

const formFiltrosPlataforma = document.getElementById(
  "plataforma-filtros-form",
);
const entradaBusqueda = document.getElementById("plataforma-busqueda");
const filtroPendientes = document.getElementById("plataforma-solo-pendientes");
const selectorOrden = document.getElementById("plataforma-orden");

function resaltarCoincidenciasPagina() {
  if (!entradaBusqueda) return;
  const consulta = normalizarBusqueda(entradaBusqueda.value);
  if (!consulta) return;
  document.querySelectorAll(".conjunto").forEach((conjunto) => {
    const coincide = (conjunto.dataset.buscar || "").includes(consulta);
    conjunto.dataset.coincide = coincide ? "1" : "";
  });
}

function abrirDetalleAncla(hash) {
  const destinoId = String(hash || "").replace(/^#/, "");
  if (!destinoId) return;
  const destino = document.getElementById(destinoId);
  if (!destino) return;
  if (destino instanceof HTMLDetailsElement) {
    destino.open = true;
    return;
  }
  const contenedor = destino.closest("details");
  if (contenedor instanceof HTMLDetailsElement) contenedor.open = true;
}

document.addEventListener("click", (ev) => {
  const enlace =
    ev.target instanceof Element
      ? ev.target.closest('main a[href^="#"]')
      : null;
  if (!enlace) return;
  abrirDetalleAncla(enlace.getAttribute("href"));
});

abrirDetalleAncla(window.location.hash);

if (formFiltrosPlataforma) {
  const enviarFiltros = () => {
    if (typeof formFiltrosPlataforma.requestSubmit === "function") {
      formFiltrosPlataforma.requestSubmit();
    } else {
      formFiltrosPlataforma.submit();
    }
  };
  if (filtroPendientes)
    filtroPendientes.addEventListener("change", enviarFiltros);
  if (selectorOrden) selectorOrden.addEventListener("change", enviarFiltros);
  const limpiarOcupadoFiltros = () => {
    formFiltrosPlataforma.removeAttribute("aria-busy");
    const botonEnviar = formFiltrosPlataforma.querySelector(
      'button[type="submit"]',
    );
    if (botonEnviar instanceof HTMLButtonElement) {
      botonEnviar.removeAttribute("aria-busy");
    }
  };
  formFiltrosPlataforma.addEventListener("submit", () => {
    formFiltrosPlataforma.setAttribute("aria-busy", "true");
    const botonEnviar = formFiltrosPlataforma.querySelector(
      'button[type="submit"]',
    );
    if (botonEnviar instanceof HTMLButtonElement) {
      botonEnviar.setAttribute("aria-busy", "true");
    }
  });
  window.addEventListener("pageshow", limpiarOcupadoFiltros);
  resaltarCoincidenciasPagina();
}

// Solo se envía la clave si la persona la escribió: un autocompletado del
// navegador no debe reemplazar la clave guardada al cambiar otro campo.
function campoAutocompletado(campo) {
  try {
    return campo.matches(":-webkit-autofill") || campo.matches(":autofill");
  } catch (error) {
    return false;
  }
}

function marcarApiKeyModificada(evento) {
  const campo =
    evento.target instanceof HTMLInputElement ? evento.target : null;
  if (!campo || campo.name !== "api_key") return;
  if (evento.type === "beforeinput") {
    if (
      evento.inputType &&
      !evento.inputType.startsWith("history") &&
      evento.inputType !== "insertReplacementText"
    ) {
      campo.dataset.modificado = "1";
    }
    return;
  }
  if (!campo.value.trim()) {
    campo.dataset.modificado = "0";
    return;
  }
  if (!campoAutocompletado(campo)) campo.dataset.modificado = "1";
}

const formAsistenteApi = document.querySelector(
  '#asistente-config form[data-accion="asistente"]',
);
if (formAsistenteApi) {
  formAsistenteApi.addEventListener("beforeinput", marcarApiKeyModificada);
  formAsistenteApi.addEventListener("input", marcarApiKeyModificada);
}

document.addEventListener("submit", async (evento) => {
  const form = evento.target instanceof Element ? evento.target : null;
  if (!form || !form.matches("form[data-accion]")) return;
  evento.preventDefault();
  const datos = Object.fromEntries(new FormData(form).entries());
  const submitter =
    evento.submitter instanceof Element ? evento.submitter : null;
  const botonEnvio = submitter || form.querySelector("button[type=submit]");
  if (botonEnvio) botonEnvio.disabled = true; // un doble envío crearía dos cuentas
  try {
    if (form.dataset.accion === "organizacion") {
      if (!datos.nombre || !datos.nombre.trim()) {
        alert(window.t("js.plataforma.nombre_org_requerido"));
        return;
      }
      await guardar(
        "/api/plataforma/organizaciones",
        "POST",
        { nombre: datos.nombre },
        null,
        (respuesta) =>
          respuesta.organization
            ? `/plataforma/organizaciones/${encodeURIComponent(String(respuesta.organization.id))}#nuevo-conjunto`
            : "",
      );
      return;
    }

    if (form.dataset.accion === "editar-organizacion") {
      const orgId = idObligatorio(form.dataset.id);
      if (!orgId) return;
      if (!datos.nombre) {
        alert(window.t("js.plataforma.nombre_org_requerido"));
        return;
      }
      await guardar(
        `/api/plataforma/organizaciones/${orgId}`,
        "PATCH",
        { nombre: datos.nombre },
        "#org-gestion-titulo",
      );
      return;
    }

    if (form.dataset.accion === "conjunto") {
      const orgId = idValido(datos.organization_id);
      if (!orgId) {
        alert(window.t("plataforma.combobox_elegir_valida"));
        const entradaOrg = form.querySelector("[data-combobox-entrada]");
        if (entradaOrg instanceof HTMLElement) entradaOrg.focus();
        return;
      }
      if (
        !datos.nombre ||
        !datos.nombre.trim() ||
        !datos.codigo ||
        !datos.codigo.trim()
      ) {
        alert(window.t("js.plataforma.nombre_codigo_conjunto_requerido"));
        return;
      }
      if (!paisEsValido(form, datos.pais)) {
        alert(window.t("pais.seleccion_requerida"));
        return;
      }
      const paisEnvio = String(datos.pais || "")
        .trim()
        .toUpperCase();
      const cuerpoAlta = {
        organization_id: orgId,
        nombre: datos.nombre,
        codigo: datos.codigo,
      };
      if (paisEnvio) cuerpoAlta.pais = paisEnvio;
      await guardar(
        "/api/plataforma/conjuntos",
        "POST",
        cuerpoAlta,
        (respuesta) =>
          respuesta.conjunto
            ? ".conjunto" +
              selectorAtributo("data-conjunto", respuesta.conjunto.id)
            : null,
        (respuesta) =>
          respuesta.conjunto
            ? `/plataforma/organizaciones/${encodeURIComponent(String(orgId))}?conjunto=${encodeURIComponent(String(respuesta.conjunto.id))}`
            : "",
      );
      return;
    }

    if (form.dataset.accion === "editar-conjunto") {
      const conjuntoId = idObligatorio(form.dataset.id);
      if (!conjuntoId) return;
      const estabaActivo = form.dataset.activoActual === "1";
      const paisActual = String(form.dataset.paisActual || "").trim();
      const paisSeleccionado = String(datos.pais || "").trim();
      const selectPais = form.querySelector("select[name=pais]");
      const paisInicial = selectPais ? selectPais.value : "";
      const paisInicialIndex = selectPais ? selectPais.selectedIndex : -1;
      const casilla = form.querySelector("input[name=activo]");
      const restaurar = () => {
        if (casilla) casilla.checked = estabaActivo;
        if (!selectPais) return;
        if (
          Array.from(selectPais.options).some(
            (opcion) => opcion.value === paisInicial,
          )
        ) {
          selectPais.value = paisInicial;
        } else if (
          paisInicialIndex >= 0 &&
          selectPais.options[paisInicialIndex]
        ) {
          selectPais.selectedIndex = paisInicialIndex;
        }
      };
      if (!datos.nombre || !datos.codigo) {
        alert(window.t("js.plataforma.nombre_codigo_conjunto_requerido"));
        restaurar();
        return;
      }
      if (!paisEsValido(form, paisSeleccionado, paisActual)) {
        alert(window.t("pais.seleccion_requerida"));
        restaurar();
        return;
      }
      const quedaActivo = "activo" in datos;
      if (
        estabaActivo &&
        !quedaActivo &&
        !confirm(window.t("js.plataforma.confirmar_desmarcar_activo"))
      ) {
        restaurar();
        return;
      }
      // Un conjunto sin país conserva el vacío si no se elige uno; si se elige
      // un país habilitado, sí es un cambio y se confirma como tal.
      const paisActualNorm = paisActual.toUpperCase();
      const paisSeleccionadoNorm = paisSeleccionado.toUpperCase();
      const { opcion: opcionPais } = paisOpcionNormalizada(
        selectPais,
        paisSeleccionado,
      );
      const paisLegadoActual = Boolean(
        opcionPais &&
        opcionPais.dataset.legado === "1" &&
        paisSeleccionadoNorm === paisActualNorm,
      );
      const paisCambio =
        Boolean(selectPais) &&
        !paisLegadoActual &&
        paisSeleccionadoNorm !== paisActualNorm;
      if (paisCambio && !confirm(window.t("pais.ayuda_cambio"))) {
        restaurar();
        return;
      }
      // El estado y el país solo viajan si cambiaron: editar el nombre no
      // desactiva nada ni reenvía un país legado que el backend no habilitaría.
      const cuerpo = { nombre: datos.nombre, codigo: datos.codigo };
      const orgContexto = idValido(form.dataset.orgId);
      if (orgContexto) cuerpo.organization_id = orgContexto;
      if (paisCambio) cuerpo.pais = paisSeleccionadoNorm;
      if (estabaActivo !== quedaActivo) cuerpo.activo = quedaActivo;
      await guardar(
        `/api/plataforma/conjuntos/${conjuntoId}`,
        "PATCH",
        cuerpo,
        ".conjunto" + selectorAtributo("data-conjunto", conjuntoId),
      );
      return;
    }

    if (form.dataset.accion === "admin") {
      const conjuntoId = idObligatorio(form.dataset.conjunto);
      if (!conjuntoId) return;
      if (
        typeof hayPendiente === "function" &&
        hayPendiente() &&
        !confirm(window.tSeguro("js.invitacion.enlace_pendiente"))
      )
        return;
      const cuerpoAdmin = {
        nombres: datos.nombres,
        apellidos: datos.apellidos,
        username: datos.username,
        celular: datos.celular || "",
        email: datos.email || "",
      };
      const orgAdmin = idValido(form.dataset.orgId);
      if (orgAdmin) cuerpoAdmin.organization_id = orgAdmin;
      const respuesta = await pedir(
        `/api/plataforma/conjuntos/${conjuntoId}/admins`,
        "POST",
        cuerpoAdmin,
      );
      if (!respuesta) return;
      entregarRespuestaInvitacion(
        respuesta,
        window.t("js.admin.pendiente_sin_enlace"),
      );
      return;
    }

    if (form.dataset.accion === "org-admin") {
      const orgId = idObligatorio(form.dataset.orgId);
      if (!orgId) return;
      const cuerpoOrgAdmin = {
        nombres: datos.nombres,
        apellidos: datos.apellidos,
        username: datos.username,
        celular: datos.celular || "",
        email: datos.email || "",
      };
      const respuesta = await pedir(
        `/api/plataforma/organizaciones/${orgId}/org-admins`,
        "POST",
        cuerpoOrgAdmin,
      );
      if (!respuesta) return;
      entregarRespuestaInvitacion(
        respuesta,
        window.t("js.admin.pendiente_sin_enlace"),
      );
      return;
    }

    if (form.dataset.accion === "developer-credenciales") {
      const campoUsuario = form.querySelector("input[name=username]");
      const campoCodigo = form.querySelector("input[name=conjunto_codigo]");
      if (!campoUsuario || !campoCodigo) return;
      const username = String(campoUsuario.value || "").trim();
      const conjuntoCodigo = String(campoCodigo.value || "").trim();
      const patronUsuario = form.dataset.usuarioPattern
        ? new RegExp("^(?:" + form.dataset.usuarioPattern + ")$")
        : /^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$/;
      const patronCodigo = form.dataset.codigoPattern
        ? new RegExp("^(?:" + form.dataset.codigoPattern + ")$")
        : /^[a-z0-9][a-z0-9-]{2,39}$/;
      const usuarioValido =
        patronUsuario.test(username) &&
        username.length >= 3 &&
        username.length <= 50;
      const codigoValido = patronCodigo.test(conjuntoCodigo);
      if (!usuarioValido || !codigoValido) {
        alert(window.t("js.plataforma.developer_credenciales_invalidas"));
        return;
      }
      if (
        !confirm(
          window.t("js.plataforma.confirmar_habilitar_developer", {
            usuario: username,
          }),
        )
      )
        return;
      campoCodigo.value = "";
      await guardar(
        "/api/plataforma/developer",
        "PATCH",
        {
          username,
          conjunto_codigo: conjuntoCodigo,
          habilitado: true,
        },
        "#modo-developer",
      );
      return;
    }

    if (form.dataset.accion === "url-publica") {
      await guardar(
        "/api/plataforma/integraciones",
        "PATCH",
        { public_url: datos.public_url || "" },
        "#integraciones",
      );
      return;
    }

    if (form.dataset.accion === "asistente") {
      const limiteCrudo = String(datos.limite_diario ?? "").trim();
      const campoLimite = form.querySelector("input[name=limite_diario]");
      const interruptor = form.querySelector("input[name=habilitado]");
      if (!interruptor || !campoLimite) {
        alert(window.t("js.asistente.interruptor_falta"));
        return;
      }
      if (interruptor.disabled || campoLimite.disabled) {
        alert(window.t("plataforma.asistente_estado_no_disponible"));
        return;
      }
      const maximoLimite = Number(campoLimite.max);
      if (limiteCrudo !== "") {
        const limiteNumero = Number(limiteCrudo);
        if (!/^\d+$/.test(limiteCrudo) || !Number.isSafeInteger(limiteNumero)) {
          alert(window.t("js.asistente.limite_entero"));
          return;
        }
        if (
          Number.isSafeInteger(maximoLimite) &&
          maximoLimite > 0 &&
          limiteNumero > maximoLimite
        ) {
          alert(window.t("js.asistente.limite_max", { max: maximoLimite }));
          return;
        }
      }
      // 0 es el centinela de «sin límite» que entiende PATCH /api/plataforma/asistente;
      // el servidor revalida el rango y el máximo.
      const cuerpo = {
        habilitado: Boolean(interruptor.checked),
        limite_diario: limiteCrudo === "" ? 0 : Number(limiteCrudo),
      };
      const campoApi = form.querySelector("input[name=api_key]");
      const valorApi = campoApi ? campoApi.value.trim() : "";
      if (campoApi && valorApi && campoApi.dataset.modificado !== "1") {
        alert(window.t("js.plataforma.confirmar_api_key"));
        return;
      }
      const apiKey =
        campoApi && campoApi.dataset.modificado === "1" ? valorApi : "";
      if (apiKey) cuerpo.api_key = apiKey;
      const respuesta = await guardar(
        "/api/plataforma/asistente",
        "PATCH",
        cuerpo,
        "#asistente-config",
      );
      if (respuesta && campoApi) {
        campoApi.value = "";
        campoApi.dataset.modificado = "0";
      }
      return;
    }

    if (form.dataset.accion === "smtp") {
      const puerto = Number(datos.smtp_port);
      if (!Number.isInteger(puerto) || puerto < 1 || puerto > 65535) {
        alert(window.t("js.plataforma.puerto_smtp_invalido"));
        return;
      }
      const cuerpo = {
        smtp_host: datos.smtp_host || "",
        smtp_port: puerto,
        smtp_user: datos.smtp_user || "",
        smtp_from: datos.smtp_from || "",
        smtp_tls: Boolean(
          form.querySelector("input[name=smtp_tls]") &&
          form.querySelector("input[name=smtp_tls]").checked,
        ),
      };
      if (datos.smtp_password) cuerpo.smtp_password = datos.smtp_password;
      const maestro = form.querySelector(
        "input[name=email_maestro_habilitado]",
      );
      if (maestro && !maestro.disabled)
        cuerpo.email_maestro_habilitado = maestro.checked;
      await guardar(
        "/api/plataforma/integraciones",
        "PATCH",
        cuerpo,
        "#integraciones",
      );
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
      const maestro = form.querySelector(
        "input[name=whatsapp_maestro_habilitado]",
      );
      if (maestro && !maestro.disabled)
        cuerpo.whatsapp_maestro_habilitado = maestro.checked;
      await guardar(
        "/api/plataforma/integraciones",
        "PATCH",
        cuerpo,
        "#integraciones",
      );
      return;
    }

    alert(window.t("js.plataforma.accion_no_reconocida"));
  } finally {
    if (botonEnvio) botonEnvio.disabled = false;
  }
});

document.addEventListener("click", async (evento) => {
  const origen = evento.target instanceof Element ? evento.target : null;
  const boton = origen ? origen.closest("button[data-accion]") : null;
  if (!boton || boton.form || boton.disabled) return; // los botones de un formulario los maneja submit

  // Un doble clic no dispara dos peticiones: invitar dos veces invalidaría el
  // enlace que se acaba de mostrar.
  boton.disabled = true;
  try {
    if (boton.dataset.accion === "estado-conjunto") {
      const conjuntoId = idObligatorio(boton.dataset.id);
      if (!conjuntoId) return;
      const activar = boton.dataset.activoDestino === "1";
      const pregunta = activar
        ? window.t("js.plataforma.confirmar_activar_conjunto")
        : window.t("js.plataforma.confirmar_desactivar_conjunto");
      if (!confirm(pregunta)) return;
      const cuerpoEstado = { activo: activar };
      const orgEstado = idValido(boton.dataset.orgId);
      if (orgEstado) cuerpoEstado.organization_id = orgEstado;
      await guardar(
        `/api/plataforma/conjuntos/${conjuntoId}`,
        "PATCH",
        cuerpoEstado,
        ".conjunto" + selectorAtributo("data-conjunto", conjuntoId),
      );
      return;
    }

    if (boton.dataset.accion === "developer-toggle") {
      const userId = idObligatorio(boton.dataset.id);
      if (!userId) return;
      const habilitar = boton.dataset.habilitadoDestino === "1";
      const pregunta = habilitar
        ? window.t("js.plataforma.confirmar_habilitar_developer_cuenta")
        : window.t("js.plataforma.confirmar_revocar_developer");
      if (!confirm(pregunta)) return;
      await guardar(
        "/api/plataforma/developer",
        "PATCH",
        {
          user_id: userId,
          habilitado: habilitar,
        },
        "#modo-developer",
      );
      return;
    }

    if (boton.dataset.accion === "invitar-org-admin") {
      const orgId = idObligatorio(boton.dataset.orgId);
      const userId = idObligatorio(boton.dataset.id);
      if (!orgId || !userId) return;
      const respuesta = await pedir(
        `/api/plataforma/organizaciones/${orgId}/org-admins/${userId}/invitar`,
        "POST",
      );
      if (!respuesta) return;
      entregarRespuestaInvitacion(
        respuesta,
        window.t("js.admin.pendiente_sin_enlace"),
      );
      return;
    }

    if (boton.dataset.accion === "toggle-org-admin") {
      const orgId = idObligatorio(boton.dataset.orgId);
      const userId = idObligatorio(boton.dataset.id);
      if (!orgId || !userId) return;
      const activar = boton.dataset.activoDestino === "1";
      if (
        !activar &&
        !confirm(window.t("js.plataforma.confirmar_desactivar_admin"))
      )
        return;
      await guardar(
        `/api/plataforma/organizaciones/${orgId}/org-admins/${userId}/toggle`,
        "POST",
        undefined,
        "tr" + selectorAtributo("data-org-admin-id", userId),
      );
      return;
    }

    if (boton.dataset.accion === "estado-admin") {
      const adminId = idObligatorio(boton.dataset.id);
      if (!adminId) return;
      const activar = boton.dataset.activoDestino === "1";
      if (
        !activar &&
        !confirm(window.t("js.plataforma.confirmar_desactivar_admin"))
      )
        return;
      await guardar(
        `/api/plataforma/admins/${adminId}/estado`,
        "PATCH",
        { activo: activar },
        "tr" + selectorAtributo("data-admin-id", adminId),
      );
      return;
    }

    if (boton.dataset.accion === "asistente-eliminar-key") {
      const tarjeta = boton.closest("#asistente-config");
      const formAsistente = tarjeta
        ? tarjeta.querySelector('form[data-accion="asistente"]')
        : null;
      const interruptor = formAsistente
        ? formAsistente.querySelector("input[name=habilitado]")
        : null;
      const campoLimite = formAsistente
        ? formAsistente.querySelector("input[name=limite_diario]")
        : null;
      const campoApi = formAsistente
        ? formAsistente.querySelector("input[name=api_key]")
        : null;
      if (
        !formAsistente ||
        !interruptor ||
        !campoLimite ||
        interruptor.disabled ||
        campoLimite.disabled
      ) {
        alert(window.t("plataforma.asistente_estado_no_disponible"));
        return;
      }
      const cambiosPendientes =
        interruptor.checked !== interruptor.defaultChecked ||
        campoLimite.value !== campoLimite.defaultValue ||
        Boolean(campoApi && campoApi.dataset.modificado === "1");
      const claveConfirmacion = cambiosPendientes
        ? "js.plataforma.confirmar_eliminar_api_key_cambios"
        : "js.plataforma.confirmar_eliminar_api_key";
      if (!confirm(window.t(claveConfirmacion))) return;
      await guardar(
        "/api/plataforma/asistente",
        "PATCH",
        { api_key: null },
        "#asistente-config",
      );
      return;
    }

    if (boton.dataset.accion === "invitar") {
      const adminId = idObligatorio(boton.dataset.id);
      if (!adminId) return;
      const aviso =
        boton.dataset.activoActual === "1"
          ? window.t("js.plataforma.confirmar_invitar_activo")
          : window.t("js.plataforma.confirmar_invitar");
      if (!confirm(aviso)) return;
      const respuesta = await pedir(
        `/api/plataforma/admins/${adminId}/invitacion`,
        "POST",
        {},
      );
      if (!respuesta) return;
      entregarRespuestaInvitacion(
        respuesta,
        window.t("js.admin.invitacion_regenerada_sin_enlace"),
      );
      return;
    }

    alert(window.t("js.plataforma.accion_no_reconocida"));
  } finally {
    boton.disabled = false;
  }
});

document.addEventListener("click", async (evento) => {
  const origen = evento.target instanceof Element ? evento.target : null;
  const boton = origen
    ? origen.closest("button[data-probar-integracion]")
    : null;
  if (!boton || boton.disabled) return;
  const etiquetasCanal = {
    email: window.t("js.plataforma.canal_correo"),
    whatsapp: window.t("js.plataforma.canal_whatsapp"),
  };
  boton.disabled = true;
  ocultarAviso("integraciones-aviso");
  try {
    const canal = boton.dataset.probarIntegracion;
    const respuesta = await pedir(
      "/api/plataforma/integraciones/probar",
      "POST",
      { canal },
    );
    if (!respuesta) return;
    if (!respuesta.ok) {
      alert(window.t("js.plataforma.prueba_no_ok"));
      return;
    }
    const etiqueta = etiquetasCanal[canal] || canal;
    avisarEnPagina(
      "integraciones-aviso",
      window.t("js.plataforma.conexion_correcta", { canal: etiqueta }),
    );
  } catch (error) {
    avisarEnPagina(
      "integraciones-aviso",
      window.t("js.plataforma.prueba_incompleta"),
    );
  } finally {
    boton.disabled = false;
  }
});
