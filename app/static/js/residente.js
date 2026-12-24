// Requiere app.js (base.html lo carga antes): usa esc() y los helpers comunes.
if (typeof esc !== "function" || typeof textoPaseVisita !== "function") {
  throw new Error("residente.js requiere cargar app.js antes");
}
const form = document.getElementById("visit-form");
const result = document.getElementById("result");

function pintarEstadoCorreoResidente(aviso, tieneEmail) {
  const estado = document.getElementById("result-correo-estado");
  if (!estado) return;
  const datos = aviso && typeof aviso === "object" ? aviso : {};
  const emailEstado = typeof datos.email === "string" ? datos.email : "";
  const mostrar = Boolean(tieneEmail) || (emailEstado && emailEstado !== "sin_contacto");
  const lineas = mostrar ? lineasAvisos(datos) : [];
  estado.textContent = lineas.join(" ");
  estado.hidden = lineas.length === 0;
}

function rellenarContactoResidente(v) {
  if (!v) return;
  const email = document.getElementById("visit-contacto-email");
  const celular = document.getElementById("visit-contacto-celular");
  if (email && Object.prototype.hasOwnProperty.call(v, "visitor_email")) {
    email.value = v.visitor_email || "";
  }
  if (celular && Object.prototype.hasOwnProperty.call(v, "visitor_celular")) {
    celular.value = v.visitor_celular || "";
  }
}

function pintarBotonCorreoResidente(puedeReenviar, tieneEmail, aviso) {
  const btn = document.getElementById("btn-correo");
  if (!btn) return;
  const datos = aviso && typeof aviso === "object" ? aviso : {};
  const mostrar = Boolean(puedeReenviar && tieneEmail && datos.email === "programado");
  btn.hidden = !mostrar;
  if (!mostrar) {
    btn.onclick = null;
    return;
  }
  btn.onclick = async () => {
    const uuid = result && result.dataset ? result.dataset.visitUuid : "";
    if (!uuid || btn.disabled) return;
    btn.disabled = true;
    try {
      const r = await fetch("/api/visits/" + encodeURIComponent(uuid) + "/enviar-correo", {method: "POST"});
      const j = await leerJson(r);
      if (r.ok && j.ok) {
        const avisoNuevo = j.aviso && typeof j.aviso === "object" ? j.aviso : {email: "programado"};
        pintarEstadoCorreoResidente(avisoNuevo, true);
      } else {
        alert(j.detail || window.tSeguro("js.comun.error_reenviar_correo"));
      }
    } catch (error) {
      console.error("reenviar correo:", error);
      alert(window.tSeguro("js.comun.error_reenviar_correo") + " " + AVISO_SIN_CONEXION);
    } finally {
      btn.disabled = false;
    }
  };
}

function mostrarPase(j, {puedeReenviar = false} = {}) {
  if (!result) {
    alert(window.tSeguro("js.residente.no_mostrar_pase_actualiza"));
    return;
  }
  if (!j || !j.visit || typeof j.qr_data_uri !== "string" || typeof j.token !== "string") {
    alert(window.tSeguro("js.residente.no_mostrar_pase"));
    return;
  }
  const v = j.visit;
  result.dataset.visitUuid = v.uuid || "";
  result.dataset.puedeReenviar = puedeReenviar ? "1" : "0";
  const codigoBase = v.short_code || "";
  const codigo = codigoBase || window.tSeguro("js.residente.sin_codigo");
  const archivoCodigo = codigoBase || "pase";
  const aviso = ocultarAviso("result-aviso");
  // Visible antes de cambiar el contenido para que aria-live lo anuncie.
  result.classList.remove("hidden");
  if (aviso) {
    aviso.textContent = codigoBase
      ? window.tSeguro("js.residente.pase_generado_codigo", {codigo: codigoBase})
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
  const wa = document.getElementById("btn-wa");
  if (wa) {
    wa.onclick = () => enviarPaseWhatsapp(j.qr_data_uri, text, "pase-vie-" + archivoCodigo + ".png");
  }
  const dl = document.getElementById("btn-download");
  if (dl) {
    dl.href = j.qr_data_uri;
    dl.download = "pase-vie-" + archivoCodigo + ".png";
  }
  pintarEstadoCorreoResidente(j.aviso, j.tiene_email);
  pintarBotonCorreoResidente(puedeReenviar, j.tiene_email, j.aviso);
  rellenarContactoResidente(v);
  irAlResultado(result);
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(form).entries());
  if (!String(data.visitor_celular || "").trim() && !String(data.visitor_email || "").trim()) {
    alert(window.tSeguro("error.api.contacto_visita_obligatorio"));
    return;
  }
  let docVisita = null;
  try {
    docVisita = window.Identificacion ? Identificacion.leer(form) : null;
  } catch (err) {
    console.error("leer identificación:", err);
    alert(window.tSeguro("js.comun.error_leer_id"));
    return;
  }
  if (docVisita) {
    const usaDocumento = Boolean(
      docVisita.numero || docVisita.foto || docVisita.firma || docVisita.contenido
    );
    if (usaDocumento && !docVisita.numero) {
      Identificacion.marcarError(form, window.tSeguro("error.doc.numero_requerido"));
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
    alert(window.tSeguro("js.residente.no_crear_visita", {conexion: AVISO_SIN_CONEXION}));
    return;
  }
  if (!r.ok || !j.ok) { alert(j.detail || window.tSeguro("js.residente.error_crear_visita")); return; }
  mostrarPase(j, {puedeReenviar: false});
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
    alert(window.tSeguro("js.residente.no_abrir_pase", {conexion: AVISO_SIN_CONEXION}));
    return;
  }
  if (r.ok && j.ok) mostrarPase(j, {puedeReenviar: true});
  else alert(j.detail || window.tSeguro("js.residente.no_abrir_pase_generico"));
}));

const contactoForm = document.getElementById("visit-contacto-form");
if (contactoForm) {
  contactoForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const uuid = result && result.dataset ? result.dataset.visitUuid : "";
    if (!uuid) return;
    const emailInput = document.getElementById("visit-contacto-email");
    const celularInput = document.getElementById("visit-contacto-celular");
    const datos = {
      visitor_email: emailInput ? emailInput.value.trim() : "",
      visitor_celular: celularInput ? celularInput.value.trim() : "",
    };
    if (!datos.visitor_email && !datos.visitor_celular) {
      alert(window.tSeguro("error.api.contacto_visita_obligatorio"));
      return;
    }
    let r;
    let j;
    try {
      r = await fetch("/api/visits/" + encodeURIComponent(uuid) + "/contacto", {
        method: "PATCH",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(datos),
      });
      j = await leerJson(r);
    } catch (error) {
      console.error("guardar contacto:", error);
      alert(window.tSeguro("js.comun.error_guardar_contacto") + " " + AVISO_SIN_CONEXION);
      return;
    }
    if (!(r.ok && j.ok)) {
      alert(j.detail || window.tSeguro("js.comun.error_guardar_contacto"));
      return;
    }
    if (j.visit) {
      if (j.visit.uuid) result.dataset.visitUuid = j.visit.uuid;
      rellenarContactoResidente(j.visit);
    }
    pintarEstadoCorreoResidente(j.aviso, j.tiene_email);
    pintarBotonCorreoResidente(result.dataset.puedeReenviar === "1", j.tiene_email, j.aviso);
    const aviso = document.getElementById("result-aviso");
    if (aviso) {
      aviso.textContent = j.message || window.tSeguro("js.comun.contacto_actualizado");
      aviso.hidden = false;
      if (typeof enfocarResultado === "function") enfocarResultado(aviso);
    }
  });
}

document.querySelectorAll("[data-pkgqr]").forEach(btn => btn.addEventListener("click", () => {
  const img = document.getElementById("pkgqr-" + btn.dataset.pkgqr);
  if (img) img.classList.toggle("hidden");
}));

document.querySelectorAll("[data-confirmar]").forEach(btn => btn.addEventListener("click", async () => {
  const fila = btn.closest("tr");
  const codigo = fila && fila.querySelector("strong") ? fila.querySelector("strong").textContent.trim() : "";
  if (!confirm(window.tSeguro("js.residente.confirmar_recibido", {codigo}))) return;
  const r = await fetch("/api/packages/" + btn.dataset.confirmar + "/confirmar", {method: "POST"});
  if (r.ok) location.reload();
  else { const j = await r.json(); alert(j.detail || window.tSeguro("js.comun.error")); }
}));

document.querySelectorAll("[data-disputar]").forEach(btn => btn.addEventListener("click", async () => {
  if (!confirm(window.tSeguro("js.residente.confirmar_no_recibido"))) return;
  const r = await fetch("/api/packages/" + btn.dataset.disputar + "/disputar", {method: "POST"});
  if (r.ok) location.reload();
  else { const j = await r.json(); alert(j.detail || window.tSeguro("js.comun.error")); }
}));

document.querySelectorAll("[data-resolver]").forEach(btn => btn.addEventListener("click", async () => {
  if (!confirm(window.tSeguro("js.residente.confirmar_resolver"))) return;
  const r = await fetch("/api/packages/" + btn.dataset.resolver + "/resolver", {method: "POST"});
  const j = await r.json();
  if (r.ok && j.ok) {
    alert(j.resuelta ? window.tSeguro("js.residente.disputa_resuelta") : window.tSeguro("js.residente.acuerdo_registrado_porteria"));
    location.reload();
  } else {
    alert(j.detail || window.tSeguro("js.residente.error_resolver_disputa"));
  }
}));

document.querySelectorAll("[data-cancel]").forEach(btn => btn.addEventListener("click", async () => {
  const fila = btn.closest("tr");
  const codigo = fila && fila.querySelector("strong") ? fila.querySelector("strong").textContent.trim() : "";
  if (!confirm(window.tSeguro("js.residente.confirmar_cancelar", {codigo}))) return;
  const r = await fetch("/api/visits/" + btn.dataset.cancel + "/cancel", {method: "POST"});
  if (r.ok) location.reload();
  else { const j = await r.json(); alert(j.detail || window.tSeguro("js.residente.no_cancelar")); }
}));
