// Los avisos de alta, borrado y CSV se pintan al cargar sin mover el scroll:
// el destino ya lleva la vista a la fila o a la sección de cuentas. En la
// configuración del conjunto no hay fila destino: el aviso queda al final de
// la tarjeta y se lleva la vista a él.
function recordarDestinoCuenta(usuario) {
  recordarDestino(selectorFilaUsuario(usuario) || "#cuentas", "#cuentas");
}

function mostrarAvisoPendiente() {
  const texto = consumirAviso();
  if (!texto) return;
  const enConfiguracion = Boolean(
    document.getElementById("configuracion-conjunto"),
  );
  const idsAviso = enConfiguracion
    ? ["configuracion-aviso", "cuentas-aviso"]
    : ["cuentas-aviso", "configuracion-aviso"];
  const aviso =
    idsAviso.map((id) => document.getElementById(id)).find(Boolean) || null;
  if (!aviso) {
    console.warn("aviso_pendiente_sin_contenedor", texto);
    const contenedor = document.querySelector("main") || document.body;
    if (contenedor) {
      let nodo = document.getElementById("aviso-pendiente");
      if (!nodo) {
        nodo = document.createElement("p");
        nodo.id = "aviso-pendiente";
        nodo.setAttribute("role", "status");
        nodo.setAttribute("aria-live", "polite");
        contenedor.prepend(nodo);
      }
      nodo.className = "alert ok";
      nodo.textContent = texto;
      nodo.hidden = false;
    }
    return;
  }
  if (enConfiguracion) {
    avisarEnPagina("configuracion-aviso", texto);
    return;
  }
  aviso.classList.remove("error");
  aviso.classList.add("ok");
  aviso.hidden = false;
  aviso.textContent = texto;
}
if (document.readyState === "complete") mostrarAvisoPendiente();
else window.addEventListener("load", mostrarAvisoPendiente);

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

function bloquearBoton(btn) {
  if (!btn) return;
  btn.disabled = true;
  btn.setAttribute("aria-busy", "true");
}

function liberarBoton(btn) {
  if (!btn) return;
  btn.disabled = false;
  btn.removeAttribute("aria-busy");
}

if (form) {
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(form).entries());
    if (
      !String(data.email || "").trim() &&
      !String(data.celular || "").trim()
    ) {
      alert(window.t("js.admin.contacto_requerido"));
      return;
    }
    if (
      typeof hayPendiente === "function" &&
      hayPendiente() &&
      !confirm(window.tSeguro("js.invitacion.enlace_pendiente"))
    )
      return;
    const boton = form.querySelector("button[type=submit]");
    bloquearBoton(boton);
    let exito = false;
    try {
      const r = await fetch("/api/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
      const j = await leerJson(r);
      if (r.ok && j.ok) {
        exito = true;
        if (typeof procesarInvitacion === "function") {
          const resultado = procesarInvitacion(
            j,
            window.t("js.admin.pendiente_sin_enlace"),
          );
          if (!resultado) location.reload();
        } else {
          const usuario = String(data.username || "")
            .trim()
            .toLowerCase();
          recordarDestinoCuenta(usuario);
          recordarAviso(
            usuario
              ? window.t("js.admin.cuenta_pendiente_usuario", { usuario })
              : window.t("js.admin.cuenta_pendiente"),
          );
          location.reload();
        }
      } else alert(j.detail || window.t("js.admin.error_crear_cuenta"));
    } catch (error) {
      alert(window.t("js.admin.error_red_crear_cuenta"));
    } finally {
      if (!exito) liberarBoton(boton);
    }
  });
}

document.querySelectorAll("[data-reenviar-invitacion]").forEach((btn) =>
  btn.addEventListener("click", async (e) => {
    e.preventDefault();
    if (
      typeof hayPendiente === "function" &&
      hayPendiente() &&
      !confirm(window.tSeguro("js.invitacion.enlace_pendiente"))
    )
      return;
    if (
      !confirm(
        window.t("js.admin.confirmar_reenvio", {
          nombre: btn.dataset.nombre || window.t("js.admin.esta_cuenta"),
        }),
      )
    )
      return;
    bloquearBoton(btn);
    let exito = false;
    try {
      const r = await fetch(
        "/api/users/" + btn.dataset.reenviarInvitacion + "/invitacion",
        { method: "POST" },
      );
      const j = await leerJson(r);
      if (!r.ok || !j.ok) {
        alert(j.detail || window.t("js.admin.error_regenerar"));
        return;
      }
      exito = true;
      if (typeof procesarInvitacion === "function") {
        const resultado = procesarInvitacion(
          j,
          window.t("js.admin.invitacion_regenerada_sin_enlace"),
        );
        if (!resultado) location.reload();
      } else {
        alert(window.t("js.admin.invitacion_regenerada_sin_enlace"));
        location.reload();
      }
    } catch (error) {
      alert(window.t("js.admin.error_red_regenerar"));
      location.reload();
      exito = true;
    } finally {
      if (!exito) liberarBoton(btn);
    }
  }),
);

// Edición de cuentas: nombres, celular, correo, torre y apto (el usuario y el rol no se tocan)
const editCuentaCard = document.getElementById("edit-cuenta-card");
const editCuentaForm = document.getElementById("edit-cuenta-form");
if (editCuentaCard && editCuentaForm) {
  const editCel = document.getElementById("edit-c-cel");
  const placeholderCelularBase = editCel ? editCel.placeholder : "";
  document.querySelectorAll("[data-editar-cuenta]").forEach((btn) =>
    btn.addEventListener("click", () => {
      editCuentaForm.dataset.id = btn.dataset.editarCuenta;
      editCuentaForm.dataset.usuario = String(btn.dataset.usuario || "")
        .trim()
        .toLowerCase();
      document.getElementById("edit-c-usuario").textContent =
        btn.dataset.usuario;
      document.getElementById("edit-c-nombres").value =
        btn.dataset.nombres || "";
      document.getElementById("edit-c-apellidos").value =
        btn.dataset.apellidos || "";
      if (editCel) {
        editCel.value = btn.dataset.cel || "";
        editCel.placeholder =
          btn.dataset.placeholderCelular || placeholderCelularBase;
      }
      document.getElementById("edit-c-email").value = btn.dataset.email || "";
      asignarCampo("edit-c-torre", btn.dataset.torre || "");
      document.getElementById("edit-c-apto").value = btn.dataset.apto || "";
      editCuentaCard.classList.remove("hidden");
      editCuentaCard.scrollIntoView({ behavior: "smooth" });
    }),
  );
  editCuentaForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const datos = conTorreConfigurada(
      {
        nombres: document.getElementById("edit-c-nombres").value.trim(),
        apellidos: document.getElementById("edit-c-apellidos").value.trim(),
        celular: document.getElementById("edit-c-cel").value,
        email: document.getElementById("edit-c-email").value,
        apartment: document.getElementById("edit-c-apto").value,
      },
      "edit-c-torre",
    );
    const r = await fetch(
      "/api/users/" + editCuentaForm.dataset.id + "/editar",
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(datos),
      },
    );
    const j = await leerJson(r);
    if (r.ok && j.ok) {
      recordarDestinoCuenta(editCuentaForm.dataset.usuario);
      location.reload();
    } else alert(j.detail || window.t("js.admin.error_editar_cuenta"));
  });
}

document.querySelectorAll("[data-toggle]").forEach((btn) =>
  btn.addEventListener("click", async (e) => {
    e.preventDefault();
    const fila = btn.closest("tr");
    const nombre =
      fila && fila.querySelectorAll("td")[1]
        ? fila.querySelectorAll("td")[1].textContent.trim()
        : window.t("js.admin.esta_cuenta");
    const desactivando =
      btn.dataset.activo === "1" || btn.dataset.activo === "true";
    if (
      !confirm(
        window.t("js.admin.confirmar_cambio_cuenta", {
          accion: desactivando
            ? window.t("js.admin.desactivar")
            : window.t("js.admin.activar"),
          nombre,
        }),
      )
    )
      return;
    const r = await fetch("/api/users/" + btn.dataset.toggle + "/toggle", {
      method: "POST",
    });
    if (r.ok) {
      recordarDestinoCuenta(fila ? fila.dataset.usuario : "");
      location.reload();
    } else {
      const j = await leerJson(r);
      alert(j.detail || window.t("js.comun.error"));
    }
  }),
);

document.querySelectorAll("[data-reset]").forEach((btn) =>
  btn.addEventListener("click", async (e) => {
    e.preventDefault();
    ocultarAviso("cuentas-aviso");
    const nueva = prompt(
      window.t("js.admin.nueva_clave_prompt", { nombre: btn.dataset.nombre }),
    );
    if (nueva === null) return;
    if (nueva.length < 8) {
      alert(window.t("js.admin.minimo_8"));
      return;
    }
    const r = await fetch("/api/users/" + btn.dataset.reset + "/password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ nueva }),
    });
    if (r.ok)
      avisarEnPagina(
        "cuentas-aviso",
        window.t("js.admin.clave_asignada", { nombre: btn.dataset.nombre }),
      );
    else {
      const j = await leerJson(r);
      alert(j.detail || window.t("js.comun.error"));
    }
  }),
);

document.querySelectorAll("[data-2fa-reset]").forEach((btn) =>
  btn.addEventListener("click", async (e) => {
    e.preventDefault();
    ocultarAviso("cuentas-aviso");
    const motivo = prompt(
      window.t("js.admin.motivo_2fa_prompt", { nombre: btn.dataset.nombre }),
    );
    if (motivo === null) return;
    if (motivo.trim().length < 3) {
      alert(window.t("error.api.motivo_requerido"));
      return;
    }
    if (
      !confirm(
        window.t("js.admin.confirmar_borrar_2fa", {
          nombre: btn.dataset.nombre,
        }),
      )
    )
      return;
    const r = await fetch(
      "/api/users/" + btn.dataset["2faReset"] + "/2fa/reset",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ motivo: motivo.trim() }),
      },
    );
    const j = await leerJson(r);
    if (r.ok)
      avisarEnPagina(
        "cuentas-aviso",
        window.t("js.admin.segundo_factor_reiniciado", {
          nombre: btn.dataset.nombre,
        }),
      );
    else alert(j.detail || window.t("js.admin.error_reiniciar_2fa"));
  }),
);

document.querySelectorAll("[data-eliminar]").forEach((btn) =>
  btn.addEventListener("click", async (e) => {
    e.preventDefault();
    const usuario = btn.dataset.usuario;
    const escrito = prompt(
      window.t("js.admin.confirmar_borrar_cuenta", { usuario }),
    );
    if (escrito === null) return;
    if (escrito.trim() !== usuario) {
      alert(window.t("js.admin.no_coincide"));
      return;
    }
    const r = await fetch("/api/users/" + btn.dataset.eliminar, {
      method: "DELETE",
    });
    const j = await leerJson(r);
    if (r.ok && j.ok) {
      recordarDestino("#cuentas");
      recordarAviso(window.t("js.admin.cuenta_eliminada", { usuario }));
      location.reload();
    } else alert(j.detail || window.t("js.admin.error_borrar_cuenta"));
  }),
);

const MS_AVISO_CSV = 1200;
let recargaCsv = null;
const csvForm = document.getElementById("csv-form");
if (csvForm) {
  csvForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearTimeout(recargaCsv);
    const archivo = document.getElementById("csv-file").files[0];
    if (!archivo) return;
    const fd = new FormData();
    fd.append("file", archivo);
    const r = await fetch("/api/users/csv", { method: "POST", body: fd });
    const j = await leerJson(r);
    const div = document.getElementById("csv-result");
    if (r.ok && j.ok) {
      const creados = Number(j.creados) || 0;
      const errores = Array.isArray(j.errores) ? j.errores : [];
      if (creados > 0 && !errores.length) {
        recordarDestino("#cuentas");
        recordarAviso(window.t("js.admin.cuentas_creadas", { n: creados }));
        div.innerHTML =
          '<p class="alert ok">' +
          esc(window.t("js.admin.cuentas_creadas", { n: creados })) +
          "</p>";
        clearTimeout(recargaCsv);
        recargaCsv = setTimeout(() => location.reload(), MS_AVISO_CSV);
        return;
      }
      if (creados > 0) recordarDestino("#cuentas");
      div.innerHTML =
        '<p class="alert ok">' +
        esc(window.t("js.admin.cuentas_creadas", { n: creados })) +
        "</p>" +
        (errores.length
          ? '<p class="alert error">' + errores.map(esc).join("<br>") + "</p>"
          : "") +
        (creados > 0
          ? '<p class="hint">' +
            esc(window.t("js.admin.recarga_para_ver")) +
            "</p>"
          : "");
    } else {
      // Un error se muestra donde está el formulario: sin scroll ni foco.
      div.innerHTML =
        '<p class="alert error">' +
        esc(j.detail || window.t("js.admin.error_importar_csv")) +
        "</p>";
    }
  });
}

// Interruptores de canal del conjunto (dashboard de administración).
function configurarToggleCanal(input, url, nombre) {
  if (!input) return;
  input.addEventListener("change", async () => {
    const habilitado = input.checked;
    input.disabled = true;
    try {
      const r = await fetch(url, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ habilitado }),
      });
      const j = await leerJson(r);
      if (!r.ok || !j.ok || typeof j.habilitado !== "boolean") {
        input.checked = !habilitado;
        alert(
          j.detail || window.t("js.admin.no_guardar_interruptor", { nombre }),
        );
        return;
      }
      input.checked = j.habilitado;
    } catch (error) {
      input.checked = !habilitado;
      alert(window.t("js.admin.error_red_interruptor", { nombre }));
    } finally {
      input.disabled = false;
    }
  });
}

configurarToggleCanal(
  document.getElementById("whatsapp-toggle"),
  "/api/admin/whatsapp",
  "WhatsApp",
);
configurarToggleCanal(
  document.getElementById("email-toggle"),
  "/api/admin/email",
  window.t("js.admin.correo_canal"),
);

// Zona horaria efectiva del conjunto: el hint cambia al elegir otra zona.
function actualizarZonaEfectiva() {
  const select = document.getElementById("config-zona-horaria");
  const salida = document.getElementById("config-zona-efectiva");
  if (!select || !salida) return;
  const zonaPais = select.dataset.zonaPais || "";
  const opcion = select.selectedOptions && select.selectedOptions[0];
  const historica = Boolean(opcion && opcion.dataset.historica);
  const personalizada = Boolean(select.value) && !historica;
  const zona = select.value || zonaPais;
  let clave = "admin.config_zona_efectiva_pais";
  if (historica) clave = "admin.config_zona_efectiva_historica";
  else if (personalizada) clave = "admin.config_zona_efectiva_personalizada";
  salida.textContent =
    typeof window.tSeguro === "function"
      ? window.tSeguro(clave, { zona })
      : clave;
}
const zonaHorariaSelect = document.getElementById("config-zona-horaria");
if (zonaHorariaSelect) {
  zonaHorariaSelect.addEventListener("change", actualizarZonaEfectiva);
  actualizarZonaEfectiva();
}

// Configuración de torre y etiquetas del conjunto (dashboard de administración).
const configuracionForm = document.getElementById("configuracion-form");
if (configuracionForm) {
  let configuracionEnviando = false;
  // Mantener en sincronía con ETIQUETA_UBICACION_RE de app/configuracion_conjunto.py
  // y con el pattern de admin.html.
  const patronEtiqueta =
    /^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+(?: [A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)*$/;
  configuracionForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (configuracionEnviando) return;
    configuracionEnviando = true;
    let boton = null;
    let bloqueado = false;
    let exito = false;
    try {
      ocultarAviso("configuracion-aviso");
      const toggle = document.getElementById("usa-torre-toggle");
      if (!toggle) {
        mostrarErrorEnPagina(
          "configuracion-aviso",
          window.t("js.config.torre_no_encontrada"),
        );
        return;
      }
      const usaTorre = toggle.checked;
      const etiquetaTorre = valorCampo("config-etiqueta-torre")
        .trim()
        .replace(/\s+/g, " ");
      const etiquetaApartamento = valorCampo("config-etiqueta-apartamento")
        .trim()
        .replace(/\s+/g, " ");
      if (!etiquetaTorre || !etiquetaApartamento) {
        mostrarErrorEnPagina(
          "configuracion-aviso",
          window.t("js.config.etiquetas_obligatorias"),
        );
        return;
      }
      const maximo = configuracionConjunto().maxLargoEtiqueta;
      if (
        etiquetaTorre.length > maximo ||
        etiquetaApartamento.length > maximo
      ) {
        mostrarErrorEnPagina(
          "configuracion-aviso",
          window.t("js.config.etiquetas_largas", { maximo }),
        );
        return;
      }
      if (
        !patronEtiqueta.test(etiquetaTorre) ||
        !patronEtiqueta.test(etiquetaApartamento)
      ) {
        mostrarErrorEnPagina(
          "configuracion-aviso",
          window.t("js.config.etiquetas_caracteres"),
        );
        return;
      }
      boton = configuracionForm.querySelector("button[type=submit]");
      bloquearBoton(boton);
      bloqueado = true;
      const r = await fetch("/api/admin/configuracion", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          usa_torre: usaTorre,
          etiqueta_torre: etiquetaTorre,
          etiqueta_apartamento: etiquetaApartamento,
          ...(() => {
            const selectZona = document.getElementById("config-zona-horaria");
            return selectZona ? { zona_horaria: selectZona.value } : {};
          })(),
        }),
      });
      const j = await leerJson(r);
      if (r.ok && j.ok) {
        exito = true;
        recordarDestino("#configuracion-conjunto");
        if (recordarAviso(window.t("js.config.guardada"))) {
          location.reload();
        } else {
          avisarEnPagina("configuracion-aviso", window.t("js.config.guardada"));
        }
      } else {
        const detalle = typeof j.detail === "string" ? j.detail.trim() : "";
        const mensajeError =
          detalle ||
          (r.ok
            ? window.t("js.config.sin_confirmar")
            : window.t("js.config.error_guardar"));
        mostrarErrorEnPagina("configuracion-aviso", mensajeError);
      }
    } catch (error) {
      console.error("guardar configuración del conjunto:", error);
      if (!exito) {
        mostrarErrorEnPagina(
          "configuracion-aviso",
          window.t("js.config.error_guardar") + " " + AVISO_SIN_CONEXION,
        );
      }
    } finally {
      configuracionEnviando = false;
      if (bloqueado) liberarBoton(boton);
    }
  });
}
