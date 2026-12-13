// Común de portería: funciones compartidas por Ingresos y Paquetes.
// Usa resolverElemento, irAlResultado, recordarDestino y selectorAtributo de
// app.js, que base.html carga antes de este archivo en las dos páginas.
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const MSG_RESPUESTA_INVALIDA = "Respuesta inválida del servidor";
const MS_REINTENTO_CAMARA = 1500;
const MS_ESPERA_STOP = 1000;
const resultCard = document.getElementById("result");
const resultBody = document.getElementById("result-body");
let recargaPorteria = null;

// Una sola recarga diferida: cualquier acción nueva cancela la anterior.
function recargarPorteria() {
  clearTimeout(recargaPorteria);
  recargaPorteria = setTimeout(() => location.reload(), 2500);
}

// FastAPI puede devolver detail como objeto en un 422; solo se pinta texto plano
function mensajeError(j) {
  if (j && typeof j.detail === "string") return j.detail;
  if (j && Array.isArray(j.detail)) {
    const mensajes = j.detail.map(d => typeof d === "string" ? d : d && typeof d.msg === "string" ? d.msg : null).filter(Boolean);
    if (mensajes.length) return mensajes.join("; ");
  }
  if (j && j.detail && typeof j.detail === "object" && typeof j.detail.msg === "string") return j.detail.msg;
  return "Error";
}

// Suelta el stream cuando stop() no resuelve: detiene tracks, reemplaza por clon y el llamador hace clear() del nodo viejo en try/catch.
function liberarVideo(destino) {
  const cont = resolverElemento(destino);
  if (!cont) return;
  const video = cont.querySelector("video");
  if (video && video.srcObject && typeof video.srcObject.getTracks === "function") {
    try {
      video.srcObject.getTracks().forEach(track => track.stop());
      video.srcObject = null;
    } catch (err) { console.error("liberar stream:", err); }
  }
  cont.replaceWith(cont.cloneNode(false));
}

// Cierra la cámara tras un acierto: oculta la ✕ y rehabilita «Abrir cámara».
// El llamador deja su estado de escáner en null. stop() puede quedarse pendiente si
// el escáner estaba pausado: se espera un segundo y, si no resolvió, se libera el video.
async function cerrarEscaner(scanner, {btnDetener, btnAbrir, contenedor} = {}) {
  const detener = resolverElemento(btnDetener);
  const abrir = resolverElemento(btnAbrir);
  if (detener) detener.classList.add("hidden");
  if (abrir) abrir.disabled = false;
  if (!scanner) return;
  let detenido = false;
  let temporizador;
  try {
    detenido = await Promise.race([
      scanner.stop().then(() => true).catch(err => { console.error("detener escáner (tardío):", err); return false; }),
      new Promise(resolve => { temporizador = setTimeout(() => resolve(false), MS_ESPERA_STOP); }),
    ]).finally(() => clearTimeout(temporizador));
  } catch (err) { console.error("detener escáner:", err); }
  if (detenido) {
    try { scanner.clear(); } catch (err) { console.error("limpiar escáner:", err); }
  } else {
    liberarVideo(contenedor);
    try { scanner.clear(); } catch (err) { console.error("limpiar escáner (timeout):", err); }
  }
}

function show(html) {
  if (!resultBody || !resultCard) return;
  // Primero visible: la región aria-live solo anuncia lo que cambia a la vista.
  resultCard.classList.remove("hidden");
  resultBody.innerHTML = html;
  guiarA(resultCard, Boolean(resultBody.querySelector(".alert.ok")));
}

// Guía al usuario hacia el resultado: en éxito, scroll suave + foco + destello
// + vibración; en error solo destella, sin mover la vista ni robar el foco.
function guiarA(card, exito) {
  if (!card) return;
  if (exito) {
    irAlResultado(card);
    if (navigator.vibrate) navigator.vibrate(50);
  }
  card.classList.remove("destello");
  requestAnimationFrame(() => card.classList.add("destello"));
  setTimeout(() => card.classList.remove("destello"), 1200);
}

async function submitScan(payload) {
  let r;
  let j;
  try {
    r = await fetch("/api/scan", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({...payload, action: mode})});
  } catch (err) {
    console.error("enviar escaneo:", err);
    show('<p class="alert error">' + esc("Error de conexión") + '</p>');
    return;
  }
  try {
    j = await r.json();
  } catch (err) {
    console.error("respuesta inválida:", r.status, err);
    show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
    return;
  }
  if (!j || typeof j !== "object" || Array.isArray(j)) {
    console.error("cuerpo no objeto:", r.status, j);
    show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
    return;
  }
  if (r.ok && j.ok) {
    const v = j.visit;
    if (!v) {
      show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
      return;
    }
    const quien = v.visitor_nombres
      ? 'Nombres: ' + esc(v.visitor_nombres) + ' · <strong>Apellidos: ' + esc(v.visitor_apellidos) + '</strong> (' + esc(v.visitor_role) + ')'
      : '<strong>' + esc(v.visitor_name) + '</strong> (' + esc(v.visitor_role) + ')';
    show('<p class="alert ok">' + esc(j.message) + '</p>' +
      '<p>' + quien + '<br>' +
      esc(v.subject) + '<br>Torre ' + esc(v.tower) + ' · Apto ' + esc(v.apartment) +
      (v.id_number ? '<br>ID: ' + esc(v.id_number) : '') + '</p>');
    recargarPorteria();
  } else {
    show('<p class="alert error">' + esc(mensajeError(j)) + '</p>');
  }
}

// La cámara no sabe si el QR es de visita o de paquete: lo resuelve el servidor por la firma.
// true: acierto en pantalla; "terminal": repetir no cambia; "reintentar": vale otro intento.
const ESTADOS_TERMINALES = new Set([400, 404, 410, 422, 429]);
async function enviarCamara(token) {
  let r;
  let j;
  try {
    r = await fetch("/api/scan/qr", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({token, action: mode})});
  } catch (err) {
    console.error("enviar cámara:", err);
    show('<p class="alert error">' + esc("Error de conexión") + '</p>');
    return "reintentar";
  }
  try {
    j = await r.json();
  } catch (err) {
    console.error("respuesta inválida:", r.status, err);
    show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
    return "reintentar";
  }
  if (!j || typeof j !== "object" || Array.isArray(j)) {
    console.error("cuerpo no objeto:", r.status, j);
    show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
    return "reintentar";
  }
  if (!r.ok || !j.ok) {
    show('<p class="alert error">' + esc(mensajeError(j)) + '</p>');
    // 4xx es estable: repetir el mismo QR no cambia el resultado.
    return ESTADOS_TERMINALES.has(r.status) ? "terminal" : "reintentar";
  }
  if (j.tipo === "paquete") {
    if (!j.package) {
      show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
      return "terminal";
    }
    if (j.package.tercero) {
      renderTercero(j.package, resultBody, token);  // reclamo con cédula: la foto ayuda a cotejar
    } else {
      if (!j.residente) {
        show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
        return "terminal";
      }
      renderPaquete(j, resultBody, token);
    }
    resultCard.classList.remove("hidden");
    guiarA(resultCard, true);
  } else {
    const v = j.visit;
    if (!v) {
      show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
      return "terminal";
    }
    const quien = v.visitor_nombres
      ? 'Nombres: ' + esc(v.visitor_nombres) + ' · <strong>Apellidos: ' + esc(v.visitor_apellidos) + '</strong> (' + esc(v.visitor_role) + ')'
      : '<strong>' + esc(v.visitor_name) + '</strong> (' + esc(v.visitor_role) + ')';
    show('<p class="alert ok">' + esc(j.message) + '</p>' +
      '<p>' + quien + '<br>' +
      esc(v.subject) + '<br>Torre ' + esc(v.tower) + ' · Apto ' + esc(v.apartment) +
      (v.id_number ? '<br>ID: ' + esc(v.id_number) : '') + '</p>');
    recargarPorteria();
  }
  return true;
}

// Deja la página de paquetes en la primera página; `quitarQ` limpia el filtro.
function prepararPaginaPaquetes(quitarQ = true) {
  const actual = new URL(location.href);
  if (quitarQ) actual.searchParams.delete("q");
  actual.searchParams.set("pagina", "1");
  actual.searchParams.set("pagina_e", "1");
  history.replaceState(null, "", actual.href);
}

// Diálogo accesible para una entrega sin QR. Devuelve true solo con «Acepto la entrega»;
// Escape, el clic fuera y «No acepto» resuelven false y no envían nada.
let dialogoEntregaSinQr = null;
let resolverEntregaSinQr = null;
let focoAntesEntregaSinQr = null;
const TEXTO_ENTREGA_SIN_QR = "Esta entrega no tiene evidencia verificable. Queda registrada como alternativa y no exonera igual en una disputa. ¿Aceptas entregar sin QR?";
const TEXTO_TERCERO_CON_QR = "El QR de un paquete registrado manualmente es una alternativa, no una entrega segura: no exonera al celador. Coteja la cédula con la persona y confirma la entrega.";
const TITULO_ENTREGA_SIN_QR = "Entrega sin QR";
const TITULO_TERCERO_CON_QR = "Entrega con QR de no registrado";

function restaurarFocoEntregaSinQr() {
  const foco = focoAntesEntregaSinQr;
  focoAntesEntregaSinQr = null;
  if (foco && typeof foco.focus === "function") requestAnimationFrame(() => foco.focus());
}

function crearDialogoEntregaSinQr() {
  if (dialogoEntregaSinQr && dialogoEntregaSinQr.isConnected === false) {
    // El nodo cacheado salió del DOM: resuelve el pendiente y crea otro.
    const pendiente = resolverEntregaSinQr;
    resolverEntregaSinQr = null;
    restaurarFocoEntregaSinQr();
    dialogoEntregaSinQr = null;
    if (pendiente) pendiente(false);
  }
  if (dialogoEntregaSinQr) return dialogoEntregaSinQr;
  const dialogo = document.createElement("dialog");
  dialogo.id = "dialogo-entrega-sin-qr";
  dialogo.className = "dialogo-entrega";
  dialogo.setAttribute("aria-labelledby", "dialogo-entrega-titulo");
  dialogo.setAttribute("aria-describedby", "dialogo-entrega-texto");
  const titulo = document.createElement("h2");
  titulo.id = "dialogo-entrega-titulo";
  titulo.textContent = TITULO_ENTREGA_SIN_QR;
  const texto = document.createElement("p");
  texto.id = "dialogo-entrega-texto";
  texto.textContent = TEXTO_ENTREGA_SIN_QR;
  const acciones = document.createElement("div");
  acciones.className = "row";
  const no = document.createElement("button");
  no.type = "button";
  no.className = "secundario";
  no.dataset.dialogoNo = "";
  no.textContent = "No acepto";
  const si = document.createElement("button");
  si.type = "button";
  si.textContent = "Acepto la entrega";
  acciones.append(no, si);
  dialogo.append(titulo, texto, acciones);
  const terminar = (acepta) => {
    if (!dialogo.open) {
      const pendiente = resolverEntregaSinQr;
      resolverEntregaSinQr = null;
      if (pendiente) pendiente(false);
      return;
    }
    const resolver = resolverEntregaSinQr;
    resolverEntregaSinQr = null;  // antes de close(): el evento close no debe resolver otra vez
    dialogo.close();
    restaurarFocoEntregaSinQr();
    if (resolver) resolver(acepta);
  };
  no.addEventListener("click", () => terminar(false));
  si.addEventListener("click", () => terminar(true));
  dialogo.addEventListener("cancel", (event) => {
    event.preventDefault();
    terminar(false);
  });
  dialogo.addEventListener("close", () => {
    // Cierre externo: resuelve false en lugar de dejar la promesa pendiente.
    if (!resolverEntregaSinQr) return;
    const resolver = resolverEntregaSinQr;
    resolverEntregaSinQr = null;
    restaurarFocoEntregaSinQr();
    resolver(false);
  });
  dialogo.addEventListener("click", (event) => {
    if (event.target !== dialogo) return;
    // Solo el fondo: un clic dentro del relleno del diálogo no debe cancelarlo.
    const caja = dialogo.getBoundingClientRect();
    const fuera = event.clientX < caja.left || event.clientX > caja.right || event.clientY < caja.top || event.clientY > caja.bottom;
    if (fuera) terminar(false);
  });
  document.body.append(dialogo);
  dialogoEntregaSinQr = dialogo;
  return dialogo;
}

function confirmarEntregaSinQr(texto = TEXTO_ENTREGA_SIN_QR, tituloTexto = TITULO_ENTREGA_SIN_QR) {
  const dialogo = crearDialogoEntregaSinQr();
  if (dialogo.open) return Promise.resolve(false);  // un segundo clic no duplica el diálogo
  const encabezado = dialogo.querySelector("#dialogo-entrega-titulo");
  if (encabezado) encabezado.textContent = tituloTexto;
  const parrafo = dialogo.querySelector("#dialogo-entrega-texto");
  if (parrafo) parrafo.textContent = texto;
  return new Promise((resolve) => {
    resolverEntregaSinQr = resolve;
    focoAntesEntregaSinQr = document.activeElement;
    try {
      dialogo.showModal();
    } catch (err) {
      console.error("abrir diálogo de entrega:", err);
      resolverEntregaSinQr = null;
      focoAntesEntregaSinQr = null;
      if (dialogo.open) {
        try { dialogo.close(); } catch (cerrarErr) { console.error("cerrar diálogo de entrega:", cerrarErr); }
      }
      dialogo.remove();
      dialogoEntregaSinQr = null;
      resolve(false);
      return;
    }
    const no = dialogo.querySelector("[data-dialogo-no]");
    if (no) no.focus();
  });
}

// Aviso de error dentro de la tarjeta: no borra el formulario ni el botón.
function mostrarErrorEntrega(contenedor, texto) {
  let aviso = contenedor.querySelector(".aviso-entrega");
  if (!aviso) {
    aviso = document.createElement("p");
    aviso.className = "alert error aviso-entrega";
    aviso.setAttribute("role", "alert");
    contenedor.prepend(aviso);
  }
  aviso.textContent = texto;
}

// Envía la entrega una sola vez: deshabilita el botón, captura red/JSON y
// muestra el error en la misma caja sin dejar la promesa colgada.
async function enviarEntrega(uuid, box, opciones, mensajeOk) {
  const contenedor = resolverElemento(box);
  if (!contenedor) return;
  const avisoPrevio = contenedor.querySelector(".aviso-entrega");
  if (avisoPrevio) avisoPrevio.remove();
  const boton = contenedor.querySelector("#btn-entregar");
  if (boton) boton.disabled = true;
  let entregado = false;
  try {
    let r2;
    try {
      r2 = await fetch("/api/packages/" + uuid + "/entregar", opciones);
    } catch (err) {
      console.error("entregar paquete:", err);
      mostrarErrorEntrega(contenedor, "Error de conexión. Intenta de nuevo.");
      return;
    }
    let j2;
    try {
      j2 = await r2.json();
    } catch (err) {
      console.error("respuesta inválida:", r2.status, err);
      mostrarErrorEntrega(contenedor, MSG_RESPUESTA_INVALIDA);
      return;
    }
    if (!r2.ok || !j2 || typeof j2 !== "object" || Array.isArray(j2) || !j2.ok) {
      mostrarErrorEntrega(contenedor, mensajeError(j2));
      return;
    }
    confirmarEntrega(contenedor, mensajeOk, uuid);
    entregado = true;
  } finally {
    if (boton && !entregado) boton.disabled = false;
  }
}

// Cierra una entrega: mensaje, foco y fila del paquete cuando la página recargue.
function confirmarEntrega(box, texto, uuid) {
  const cuerpo = resolverElemento(box);
  if (cuerpo) {
    // En portería el resultado vive en la tarjeta #result; en paquetes, en su caja,
    // que ya está visible y solo cambia de contenido.
    const card = cuerpo.closest("#result") || cuerpo;
    cuerpo.innerHTML = '<p class="alert ok">' + esc(texto) + '</p>';
    card.classList.remove("hidden");
    guiarA(card, true);
  }
  // La sección de entregados solo existe en la página de paquetes.
  const hayTabla = Boolean(document.getElementById("entregados-hoy"));
  if (hayTabla) {
    // El filtro y la paginación podrían dejar la fila fuera de la página 1.
    prepararPaginaPaquetes();
    if (uuid) recordarDestino("tr" + selectorAtributo("data-paquete-entregado", uuid), "#entregados-hoy");
    else recordarDestino("#entregados-hoy");
  }
  recargarPorteria();
}

function renderPaquete(j, box, token) {
  box.innerHTML =
    '<button type="button" class="pkg-preview-boton" data-ampliar-imagen data-imagen-alt="Foto del paquete" aria-label="Ampliar foto del paquete">' +
    '<img src="' + esc(j.package.photo_data_uri) + '" class="pkg-preview" alt="">' +
    '</button>' +
    '<p><strong>' + esc(j.residente.nombre) + '</strong> · Torre ' + esc(j.residente.tower) + ' · ' + esc(j.residente.apartment) +
    (j.package.description ? '<br>' + esc(j.package.description) : '') + '</p>' +
    (token ? '<p class="hint">Reclamo verificado por QR: queda como evidencia de la entrega.</p>' : '') +
    '<button id="btn-entregar" type="button">Marcar entregado</button>';
  enlazarEntregar(
    j.package.uuid,
    box,
    "Paquete entregado. El residente debe confirmar en su app.",
    "¿Confirmas que entregaste el paquete a " + j.residente.nombre + " (Torre " + j.residente.tower + " · " + j.residente.apartment + ")?",
    token
  );
}

function renderTercero(p, box, token) {
  const quien = p.tercero_nombres
    ? 'Nombres: ' + esc(p.tercero_nombres) + ' · <strong>Apellidos: ' + esc(p.tercero_apellidos) + '</strong>'
    : '<strong>' + esc(p.nombre_tercero) + '</strong>';
  box.innerHTML =
    '<button type="button" class="pkg-preview-boton" data-ampliar-imagen data-imagen-alt="Foto del paquete" aria-label="Ampliar foto del paquete">' +
    '<img src="' + esc(p.photo_data_uri) + '" class="pkg-preview" alt="">' +
    '</button>' +
    '<p>' + quien +
    (p.description ? '<br>' + esc(p.description) : '') + '</p>' +
    (token ? '<p class="hint">QR de paquete registrado manualmente: alternativa, no entrega segura. Coteja la cédula.</p>' : '') +
    '<div class="form">' +
    '<label>Cédula de quien reclama (se cotejan nombres y apellidos con la cédula física)' +
    '<input id="tercero-cedula" maxlength="30" inputmode="numeric" autocomplete="off"></label>' +
    '</div>' +
    '<button id="btn-entregar" type="button">Marcar entregado</button>';
  const cedulaInput = box.querySelector("#tercero-cedula");
  const botonEntregar = box.querySelector("#btn-entregar");
  if (!cedulaInput || !botonEntregar) return;
  botonEntregar.addEventListener("click", async () => {
    const cedula = cedulaInput.value.trim();
    if (!cedula) { alert("Digita el número de cédula de quien reclama"); return; }
    const mensaje = token ? TEXTO_TERCERO_CON_QR : undefined;
    const titulo = token ? TITULO_TERCERO_CON_QR : undefined;
    if (!(await confirmarEntregaSinQr(mensaje, titulo))) return;
    await enviarEntrega(
      p.uuid,
      box,
      {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({cedula, token})},
      "Paquete entregado. Cédula registrada como evidencia."
    );
  });
}

function enlazarEntregar(uuid, box, mensajeOk, confirmMsg, token) {
  const boton = box.querySelector("#btn-entregar");
  if (!boton) return;
  boton.addEventListener("click", async () => {
    if (token) {
      if (confirmMsg && !confirm(confirmMsg)) return;
    } else if (!(await confirmarEntregaSinQr())) {
      return;
    }
    const opciones = token
      ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({token})}
      : {method: "POST"};
    await enviarEntrega(uuid, box, opciones, mensajeOk);
  });
}
