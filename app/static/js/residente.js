// Requiere app.js (base.html lo carga antes): usa esc() y los helpers comunes.
if (typeof esc !== "function" || typeof textoPaseVisita !== "function") {
  throw new Error("residente.js requiere cargar app.js antes");
}
const form = document.getElementById("visit-form");
const result = document.getElementById("result");
const rolSelect = document.getElementById("rol-visita");
const ayudaDomiciliario = document.getElementById(
  "residente-domiciliario-ayuda",
);
const estadoRol = document.getElementById("residente-rol-estado");
const contactoForm = document.getElementById("visit-contacto-form");
const vigenciaSelect = form ? form.querySelector('[name="hours"]') : null;
let vigenciaModificada = false;

function vigenciaPorDefecto() {
  if (!vigenciaSelect) return "12";
  const opcion = Array.from(vigenciaSelect.options).find(
    (o) => o.defaultSelected,
  );
  return opcion ? opcion.value : "12";
}

if (vigenciaSelect) {
  vigenciaSelect.addEventListener("change", () => {
    vigenciaModificada = true;
  });
}

function esRolDomiciliario(rol) {
  return rol === "domiciliario";
}

function aplicarContactoPorRol(formulario, rol) {
  if (!formulario) return;
  const rolActivo = esRolDomiciliario(rol) ? "domiciliario" : "otro";
  formulario.querySelectorAll("[data-marca-opcional]").forEach((marca) => {
    marca.hidden = rolActivo !== "domiciliario";
  });
  formulario.querySelectorAll("[data-ayuda-rol]").forEach((ayuda) => {
    ayuda.hidden = ayuda.dataset.ayudaRol !== rolActivo;
  });
  const ayudasRol = new Set(
    [...formulario.querySelectorAll("[data-ayuda-rol]")]
      .map((ayuda) => ayuda.id)
      .filter(Boolean),
  );
  formulario.querySelectorAll("[data-campo-contacto]").forEach((campo) => {
    const ayudaActiva =
      campo
        .closest(".campo")
        ?.querySelector(`[data-ayuda-rol="${rolActivo}"]`) ||
      formulario.querySelector(
        `[data-ayuda-contacto][data-ayuda-rol="${rolActivo}"]`,
      );
    if (!ayudaActiva || !ayudaActiva.id) return;
    // Conserva descripciones ajenas a la ayuda de rol si el campo las añade
    // en data-descripcion-base; las ayudas de rol se sustituyen por la activa.
    const base = (
      campo.dataset.descripcionBase ??
      campo.getAttribute("aria-describedby") ??
      ""
    )
      .split(/\s+/)
      .filter((id) => id && !ayudasRol.has(id));
    if (base.length) campo.dataset.descripcionBase = base.join(" ");
    else delete campo.dataset.descripcionBase;
    campo.setAttribute("aria-describedby", [...base, ayudaActiva.id].join(" "));
  });
}

function actualizarAyudaDomiciliario({ anunciar = false } = {}) {
  if (!rolSelect) return;
  const esDomiciliario = esRolDomiciliario(rolSelect.value);
  if (ayudaDomiciliario) ayudaDomiciliario.hidden = !esDomiciliario;
  aplicarContactoPorRol(form, rolSelect.value);
  if (vigenciaSelect && !vigenciaModificada) {
    vigenciaSelect.value = esDomiciliario ? "2" : vigenciaPorDefecto();
  }
  if (!estadoRol) return;
  if (!anunciar) {
    estadoRol.textContent = "";
    estadoRol.hidden = true;
    return;
  }
  const clave = esDomiciliario
    ? "js.residente.rol_domiciliario_anuncio"
    : "js.residente.rol_contacto_obligatorio_anuncio";
  estadoRol.textContent =
    typeof window.tSeguro === "function" ? window.tSeguro(clave) : clave;
  estadoRol.hidden = false;
}

if (rolSelect) {
  rolSelect.addEventListener("change", () =>
    actualizarAyudaDomiciliario({ anunciar: true }),
  );
  actualizarAyudaDomiciliario();
}

function pintarCorreoResidente(aviso, tieneEmail, puedeReenviar) {
  configurarReenvioPaseCorreo({
    aviso,
    tieneEmail: tieneEmail === true,
    estadoEl: document.getElementById("result-correo-estado"),
    boton: document.getElementById("btn-correo"),
    tipo: "visita",
    uuid: result && result.dataset ? result.dataset.visitUuid : "",
    permitirReenvio: Boolean(puedeReenviar),
  });
}

function rellenarContactoResidente(v) {
  if (!v) return;
  const email = document.getElementById("visit-contacto-email");
  const celular = document.getElementById("visit-contacto-celular");
  if (email && Object.prototype.hasOwnProperty.call(v, "visitor_email")) {
    email.value = String(v.visitor_email || "").trim();
    email.dataset.original = email.value.toLowerCase();
  }
  if (celular && Object.prototype.hasOwnProperty.call(v, "visitor_celular")) {
    celular.value = String(v.visitor_celular || "").trim();
    celular.dataset.original = celular.value;
  }
}

function mostrarPase(j, { puedeReenviar = false } = {}) {
  if (!result) {
    alert(window.tSeguro("js.residente.no_mostrar_pase_actualiza"));
    return;
  }
  if (
    !j ||
    !j.visit ||
    typeof j.qr_data_uri !== "string" ||
    typeof j.token !== "string"
  ) {
    alert(window.tSeguro("js.residente.no_mostrar_pase"));
    return;
  }
  const v = j.visit;
  result.dataset.visitUuid = v.uuid || "";
  result.dataset.visitRole = v.visitor_role || "";
  result.dataset.puedeReenviar = puedeReenviar ? "1" : "0";
  if (contactoForm) {
    aplicarContactoPorRol(contactoForm, v.visitor_role || "");
    contactoForm.hidden = !v.uuid;
  }
  if (!v.uuid) console.warn("pase sin uuid; no se puede reenviar");
  const codigoBase = v.short_code || "";
  const codigo = codigoBase || window.tSeguro("js.residente.sin_codigo");
  const archivoCodigo = codigoBase || "pase";
  const aviso = ocultarAviso("result-aviso");
  // Visible antes de cambiar el contenido para que aria-live lo anuncie.
  result.classList.remove("hidden");
  if (aviso) {
    aviso.textContent = codigoBase
      ? window.tSeguro("js.residente.pase_generado_codigo", {
          codigo: codigoBase,
        })
      : window.tSeguro("js.residente.pase_generado");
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
      nota.textContent = window.tSeguro("js.residente.visita_ya_ingreso_nota");
      nota.classList.remove("hidden");
    } else {
      nota.textContent = "";
      nota.classList.add("hidden");
    }
  }
  const text = textoPaseVisita(v, {
    codigo: codigoBase,
    pie: window.tSeguro("guarda.pase_un_solo_uso"),
  });
  configurarAccionesPase({
    botonDescargar: document.getElementById("btn-download"),
    botonCompartir: document.getElementById("btn-wa"),
    botonCopiar: document.getElementById("btn-copiar-codigo"),
    estadoEl: document.getElementById("result-accion-estado"),
    urlDescarga: urlDescargaPaseVisita(v.uuid),
    dataUri: j.qr_data_uri,
    texto: text,
    codigo: codigoBase,
    nombreArchivo: "pase-vie-" + archivoCodigo + ".png",
  });
  pintarCorreoResidente(j.aviso, j.tiene_email, puedeReenviar);
  rellenarContactoResidente(v);
  irAlResultado(result);
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(form).entries());
  const emailInputAlta = form.querySelector('[name="visitor_email"]');
  if (emailInputAlta) {
    const emailAlta = validarEmailOpcional(emailInputAlta);
    if (emailAlta === null) return;
    data.visitor_email = emailAlta;
  }
  if (
    !exigirContactoVisita(data.visitor_celular, data.visitor_email, {
      rol: data.visitor_role || "",
      permitirDomiciliarioSinContacto: true,
    })
  ) {
    return;
  }
  let docVisita = null;
  try {
    if (window.Identificacion) {
      if (typeof Identificacion.leer !== "function") {
        alert(window.tSeguro("js.comun.error_leer_id"));
        return;
      }
      docVisita = Identificacion.leer(form);
    }
  } catch (err) {
    console.error("leer identificación:", err);
    alert(window.tSeguro("js.comun.error_leer_id"));
    return;
  }
  if (docVisita) {
    const usaDocumento = Boolean(
      docVisita.numero ||
      docVisita.foto ||
      docVisita.firma ||
      docVisita.contenido,
    );
    if (usaDocumento && !docVisita.numero) {
      const mensajeError = window.tSeguro("error.doc.numero_requerido");
      if (
        window.Identificacion &&
        typeof Identificacion.marcarError === "function"
      ) {
        Identificacion.marcarError(form, mensajeError);
      } else {
        alert(mensajeError);
      }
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
    r = await fetch("/api/visits", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    j = await leerJson(r);
  } catch (error) {
    console.error("crear visita:", error);
    alert(
      window.tSeguro("js.residente.no_crear_visita", {
        conexion: AVISO_SIN_CONEXION,
      }),
    );
    return;
  }
  if (!r.ok || !j || !j.ok) {
    alert((j && j.detail) || window.tSeguro("js.residente.error_crear_visita"));
    return;
  }
  mostrarPase(j, { puedeReenviar: false });
  form.reset();
  vigenciaModificada = false;
  if (window.Identificacion) Identificacion.reiniciar(form);
  sincronizarRolVisitante(
    document.getElementById("rol-visita"),
    document.getElementById("rol-visita-otro-campo"),
  );
  actualizarAyudaDomiciliario();
});

document.querySelectorAll("[data-verqr]").forEach((btn) =>
  btn.addEventListener("click", async () => {
    let r;
    let j;
    try {
      r = await fetch(
        "/api/visits/" + encodeURIComponent(btn.dataset.verqr) + "/pass",
      );
      j = await leerJson(r);
    } catch (error) {
      console.error("abrir pase:", error);
      alert(
        window.tSeguro("js.residente.no_abrir_pase", {
          conexion: AVISO_SIN_CONEXION,
        }),
      );
      return;
    }
    if (r.ok && j && j.ok) mostrarPase(j, { puedeReenviar: true });
    else
      alert(
        (j && j.detail) ||
          window.tSeguro("js.residente.no_abrir_pase_generico"),
      );
  }),
);

if (contactoForm) {
  contactoForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const uuid = result && result.dataset ? result.dataset.visitUuid : "";
    if (!uuid) {
      alert(window.tSeguro("js.residente.no_mostrar_pase"));
      return;
    }
    const emailInput = document.getElementById("visit-contacto-email");
    const celularInput = document.getElementById("visit-contacto-celular");
    const email = emailInput ? validarEmailOpcional(emailInput) : "";
    if (email === null) return;
    const celular = celularInput ? celularInput.value.trim() : "";
    if (
      !exigirContactoVisita(celular, email, {
        rol: (result && result.dataset && result.dataset.visitRole) || "",
        permitirDomiciliarioSinContacto: true,
      })
    ) {
      return;
    }
    const datos = {};
    if (
      emailInput &&
      email.toLowerCase() !== (emailInput.dataset.original || "")
    ) {
      datos.visitor_email = email;
    }
    if (celularInput && celular !== (celularInput.dataset.original || "")) {
      datos.visitor_celular = celular;
    }
    if (!Object.keys(datos).length) {
      alert(window.tSeguro("error.api.sin_cambios"));
      return;
    }
    let r;
    let j;
    try {
      r = await fetch("/api/visits/" + encodeURIComponent(uuid) + "/contacto", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(datos),
      });
      j = await leerJson(r);
    } catch (error) {
      console.error("guardar contacto:", error);
      alert(
        window.tSeguro("js.comun.error_guardar_contacto") +
          " " +
          AVISO_SIN_CONEXION,
      );
      return;
    }
    if (!(r.ok && j && j.ok)) {
      alert(
        (j && j.detail) || window.tSeguro("js.comun.error_guardar_contacto"),
      );
      return;
    }
    if (j.visit) {
      if (j.visit.uuid) result.dataset.visitUuid = j.visit.uuid;
      if (j.visit.visitor_role) {
        result.dataset.visitRole = j.visit.visitor_role;
      }
      aplicarContactoPorRol(
        contactoForm,
        (result && result.dataset && result.dataset.visitRole) || "",
      );
      rellenarContactoResidente(j.visit);
    }
    pintarCorreoResidente(
      j.aviso,
      j.tiene_email,
      j.tiene_email === true && result.dataset.puedeReenviar === "1",
    );
    const aviso = document.getElementById("result-aviso");
    if (aviso) {
      aviso.textContent =
        j.message || window.tSeguro("js.comun.contacto_actualizado");
      aviso.hidden = false;
      if (typeof enfocarResultado === "function") enfocarResultado(aviso);
    }
  });
}

document.querySelectorAll("[data-pkgqr]").forEach((btn) =>
  btn.addEventListener("click", () => {
    const img = document.getElementById("pkgqr-" + btn.dataset.pkgqr);
    if (img) img.classList.toggle("hidden");
  }),
);

document.querySelectorAll("[data-confirmar]").forEach((btn) =>
  btn.addEventListener("click", async () => {
    const fila = btn.closest("tr");
    const codigo =
      fila && fila.querySelector("strong")
        ? fila.querySelector("strong").textContent.trim()
        : "";
    if (!confirm(window.tSeguro("js.residente.confirmar_recibido", { codigo })))
      return;
    let r;
    let j;
    try {
      r = await fetch("/api/packages/" + btn.dataset.confirmar + "/confirmar", {
        method: "POST",
      });
      j = (await leerJson(r)) || {};
    } catch (error) {
      console.error("confirmar paquete:", error);
      alert(window.tSeguro("js.comun.error"));
      return;
    }
    if (r.ok) location.reload();
    else alert(j.detail || window.tSeguro("js.comun.error"));
  }),
);

document.querySelectorAll("[data-disputar]").forEach((btn) =>
  btn.addEventListener("click", async () => {
    if (!confirm(window.tSeguro("js.residente.confirmar_no_recibido"))) return;
    let r;
    let j;
    try {
      r = await fetch("/api/packages/" + btn.dataset.disputar + "/disputar", {
        method: "POST",
      });
      j = (await leerJson(r)) || {};
    } catch (error) {
      console.error("disputar paquete:", error);
      alert(window.tSeguro("js.comun.error"));
      return;
    }
    if (r.ok) location.reload();
    else alert(j.detail || window.tSeguro("js.comun.error"));
  }),
);

document.querySelectorAll("[data-resolver]").forEach((btn) =>
  btn.addEventListener("click", async () => {
    if (!confirm(window.tSeguro("js.residente.confirmar_resolver"))) return;
    let r;
    let j;
    try {
      r = await fetch("/api/packages/" + btn.dataset.resolver + "/resolver", {
        method: "POST",
      });
      j = (await leerJson(r)) || {};
    } catch (error) {
      console.error("resolver disputa:", error);
      alert(window.tSeguro("js.residente.error_resolver_disputa"));
      return;
    }
    if (r.ok && j.ok) {
      alert(
        j.resuelta
          ? window.tSeguro("js.residente.disputa_resuelta")
          : window.tSeguro("js.residente.acuerdo_registrado_porteria"),
      );
      location.reload();
    } else {
      alert(j.detail || window.tSeguro("js.residente.error_resolver_disputa"));
    }
  }),
);

document.querySelectorAll("[data-cancel]").forEach((btn) =>
  btn.addEventListener("click", async () => {
    const fila = btn.closest("tr");
    const codigo =
      fila && fila.querySelector("strong")
        ? fila.querySelector("strong").textContent.trim()
        : "";
    if (!confirm(window.tSeguro("js.residente.confirmar_cancelar", { codigo })))
      return;
    let r;
    let j;
    try {
      r = await fetch("/api/visits/" + btn.dataset.cancel + "/cancel", {
        method: "POST",
      });
      j = (await leerJson(r)) || {};
    } catch (error) {
      console.error("cancelar visita:", error);
      alert(window.tSeguro("js.residente.no_cancelar"));
      return;
    }
    if (r.ok) location.reload();
    else alert(j.detail || window.tSeguro("js.residente.no_cancelar"));
  }),
);
