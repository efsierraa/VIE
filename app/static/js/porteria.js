// Común de portería: funciones compartidas por Ingresos y Paquetes.
// Usa resolverElemento, irAlResultado, recordarDestino y selectorAtributo de
// app.js, que base.html carga antes de este archivo en las dos páginas.
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const MSG_RESPUESTA_INVALIDA = "Respuesta inválida del servidor";
const MS_REINTENTO_CAMARA = 1500;
const MS_ESPERA_STOP = 1000;
const resultCard = document.getElementById("result");
const resultBody = document.getElementById("result-body");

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
    setTimeout(() => location.reload(), 2500);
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
    setTimeout(() => location.reload(), 2500);
  }
  return true;
}

// Cierra una entrega: mensaje, foco y fila del paquete cuando la página recargue.
let recargaEntrega = null;
function confirmarEntrega(box, html, uuid) {
  const cuerpo = resolverElemento(box);
  if (!cuerpo) {
    // La entrega ya quedó registrada: refresca aunque falte la caja de mensaje.
    setTimeout(() => location.reload(), 2500);
    return;
  }
  // En portería el resultado vive en la tarjeta #result; en paquetes, en su caja.
  // `html` ya viene escapado por los llamadores (nombres, códigos y cédulas).
  const card = cuerpo.closest("#result") || cuerpo;
  cuerpo.innerHTML = html;
  card.classList.remove("hidden");
  guiarA(card, true);
  // La sección de entregados solo existe en la página de paquetes.
  const hayTabla = Boolean(document.getElementById("entregados-hoy"));
  if (hayTabla) {
    // El filtro y la paginación podrían dejar la fila fuera de la página 1.
    const actual = new URL(location.href);
    actual.searchParams.delete("q");
    actual.searchParams.set("pagina", "1");
    actual.searchParams.set("pagina_e", "1");
    history.replaceState(null, "", actual);
    if (uuid) recordarDestino("tr" + selectorAtributo("data-paquete-entregado", uuid), "#entregados-hoy");
    else recordarDestino("#entregados-hoy");
    clearTimeout(recargaEntrega);
    recargaEntrega = setTimeout(() => location.reload(), 2500);
  } else {
    // En portería no hay tabla que enfocar, pero el estado debe refrescarse.
    clearTimeout(recargaEntrega);
    recargaEntrega = setTimeout(() => location.reload(), 2500);
  }
}

function renderPaquete(j, box, token) {
  box.innerHTML =
    '<img src="' + j.package.photo_data_uri + '" class="pkg-preview" alt="Foto del paquete">' +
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
  const nombreCompleto = p.tercero_nombres ? p.tercero_nombres + " " + p.tercero_apellidos : p.nombre_tercero;
  box.innerHTML =
    '<img src="' + p.photo_data_uri + '" class="pkg-preview" alt="Foto del paquete">' +
    '<p>' + quien +
    (p.description ? '<br>' + esc(p.description) : '') + '</p>' +
    (token ? '<p class="hint">Reclamo verificado por QR.</p>' : '') +
    '<label>Cédula de quien reclama (se cotejan nombres y apellidos con la cédula física)' +
    '<input id="tercero-cedula" maxlength="30" inputmode="numeric" autocomplete="off"></label>' +
    '<button id="btn-entregar" type="button">Marcar entregado</button>';
  document.getElementById("btn-entregar").addEventListener("click", async () => {
    const cedula = document.getElementById("tercero-cedula").value.trim();
    if (!cedula) { alert("Digita el número de cédula de quien reclama"); return; }
    if (!confirm("¿Confirmas que entregaste el paquete a " + nombreCompleto + " (cédula " + cedula + ")?")) return;
    const r2 = await fetch("/api/packages/" + p.uuid + "/entregar", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({cedula, token})});
    const j2 = await r2.json();
    if (r2.ok && j2.ok) {
      confirmarEntrega(box, '<p class="alert ok">Paquete entregado. Cédula registrada como evidencia' + (token ? '; reclamo verificado por QR.' : '.') + '</p>', p.uuid);
    } else {
      box.innerHTML = '<p class="alert error">' + esc(j2.detail || "Error") + '</p>';
    }
  });
}

function enlazarEntregar(uuid, box, mensajeOk, confirmMsg, token) {
  document.getElementById("btn-entregar").addEventListener("click", async () => {
    if (confirmMsg && !confirm(confirmMsg)) return;
    const opciones = token
      ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({token})}
      : {method: "POST"};
    const r2 = await fetch("/api/packages/" + uuid + "/entregar", opciones);
    const j2 = await r2.json();
    if (r2.ok && j2.ok) {
      confirmarEntrega(box, '<p class="alert ok">' + esc(mensajeOk) + '</p>', uuid);
    } else {
      box.innerHTML = '<p class="alert error">' + esc(j2.detail || "Error") + '</p>';
    }
  });
}
