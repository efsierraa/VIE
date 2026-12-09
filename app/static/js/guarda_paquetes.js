// Paquetes: registrar (residente o no registrado) y entregar
let pkgFotoB64 = null;
const pkgInput = document.getElementById("pkg-residente");
const pkgResultados = document.getElementById("pkg-resultados");
const pkgResidentId = document.getElementById("pkg-resident-id");
const pkgPreview = document.getElementById("pkg-preview");
const pkgEsTercero = document.getElementById("pkg-es-tercero");
const pkgBloqueResidente = document.getElementById("pkg-bloque-residente");
const pkgBloqueTercero = document.getElementById("pkg-bloque-tercero");
const pkgGuia = document.getElementById("pkg-guia");
let debounceId = null;

pkgEsTercero.addEventListener("change", () => {
  const tercero = pkgEsTercero.checked;
  pkgBloqueResidente.classList.toggle("hidden", tercero);
  pkgBloqueTercero.classList.toggle("hidden", !tercero);
});

function comprimirFoto(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      const max = 1000;
      let w = img.width, h = img.height;
      if (w > h && w > max) { h = Math.round(h * max / w); w = max; }
      else if (h > max) { w = Math.round(w * max / h); h = max; }
      const canvas = document.createElement("canvas");
      canvas.width = w; canvas.height = h;
      canvas.getContext("2d").drawImage(img, 0, 0, w, h);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL("image/jpeg", 0.7));
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("El navegador no pudo leer la foto. Si tu cámara guarda en HEIC, elige la opción Cámara y configura formato JPEG, o selecciona una foto de la galería."));
    };
    img.src = url;
  });
}

async function cargarFoto(input, preview, setter) {
  const file = input.files[0];
  if (!file) return;
  setter(null);
  preview.classList.add("hidden");
  try {
    const b64 = await comprimirFoto(file);
    setter(b64);
    preview.src = b64;
    preview.classList.remove("hidden");
  } catch (err) { alert(err.message); }
}

const pkgFotoInput = document.getElementById("pkg-foto");
const pkgFotoCamara = document.getElementById("pkg-foto-camara");
function alCambiarFotoPaquete(e) {
  const input = e.target;
  cargarFoto(input, pkgPreview, b64 => { pkgFotoB64 = b64; })
    .finally(() => { input.value = ""; });
}
if (pkgFotoInput) pkgFotoInput.addEventListener("change", alCambiarFotoPaquete);
if (pkgFotoCamara) {
  pkgFotoCamara.addEventListener("change", alCambiarFotoPaquete);
  document.getElementById("btn-foto-paquete").addEventListener("click", () => pkgFotoCamara.click());
  document.getElementById("btn-galeria-paquete").addEventListener("click", () => pkgFotoInput.click());
}

// Cámara para el código de barras de la etiqueta: llena el número de guía
let escanerGuia = null;
let guiaDetector = null;
let guiaDetectorTimer = null;
const FORMATOS_GUIA = typeof Html5QrcodeSupportedFormats === "undefined" ? [] : [
  Html5QrcodeSupportedFormats.CODE_128,
  Html5QrcodeSupportedFormats.CODE_39,
  Html5QrcodeSupportedFormats.CODE_93,
  Html5QrcodeSupportedFormats.EAN_13,
  Html5QrcodeSupportedFormats.EAN_8,
  Html5QrcodeSupportedFormats.UPC_A,
  Html5QrcodeSupportedFormats.UPC_E,
  Html5QrcodeSupportedFormats.ITF,
  Html5QrcodeSupportedFormats.QR_CODE,
];
const FORMATOS_NATIVOS = ["code_128", "code_39", "code_93", "ean_13", "ean_8", "upc_a", "upc_e", "itf", "qr_code"];

function usarCodigoGuia(texto) {
  pkgGuia.value = texto.trim().toUpperCase().replace(/[^A-Z0-9-]/g, "").slice(0, 40);
  detenerCamaraGuia();
}

function detenerDetectorNativoGuia() {
  if (guiaDetectorTimer) { clearInterval(guiaDetectorTimer); guiaDetectorTimer = null; }
  guiaDetector = null;
}

// El lector de la librería decodifica el recuadro a su tamaño en pantalla. En
// Android, BarcodeDetector lee el frame completo de la cámara (más resolución
// para códigos 1D); si no existe, el escáner de la librería sigue funcionando.
async function iniciarDetectorNativoGuia() {
  if (!("BarcodeDetector" in window)) return;
  try {
    const soportados = await BarcodeDetector.getSupportedFormats();
    const formatos = FORMATOS_NATIVOS.filter(f => soportados.includes(f));
    if (!formatos.length) return;
    const video = document.querySelector("#reader-guia video");
    if (!video) return;
    guiaDetector = new BarcodeDetector({formats: formatos});
    guiaDetectorTimer = setInterval(async () => {
      if (!guiaDetector) return;
      try {
        const codigos = await guiaDetector.detect(video);
        if (codigos.length && codigos[0].rawValue) usarCodigoGuia(codigos[0].rawValue);
      } catch (err) {}
    }, 200);
  } catch (err) {
    detenerDetectorNativoGuia();
  }
}

async function detenerCamaraGuia() {
  detenerDetectorNativoGuia();
  if (!escanerGuia) return;
  const escaner = escanerGuia;
  escanerGuia = null;
  try { await escaner.stop(); escaner.clear(); } catch (err) {}
  document.getElementById("btn-detener-camara-guia").classList.add("hidden");
  document.getElementById("btn-cam-guia").disabled = false;
}

const btnCamGuia = document.getElementById("btn-cam-guia");
if (btnCamGuia) {
  btnCamGuia.addEventListener("click", async () => {
    if (escanerGuia) return;
    try {
      escanerGuia = new Html5Qrcode("reader-guia", {
        formatsToSupport: FORMATOS_GUIA,
      });
      await escanerGuia.start(
        {facingMode: "environment", width: {ideal: 1920}, height: {ideal: 1080}},
        {fps: 10, qrbox: {width: 320, height: 160}},
        texto => usarCodigoGuia(texto)
      );
      btnCamGuia.disabled = true;
      document.getElementById("btn-detener-camara-guia").classList.remove("hidden");
      iniciarDetectorNativoGuia();
    } catch (err) {
      escanerGuia = null;
      btnCamGuia.disabled = false;
      console.error("cámara de guía:", err);
      const detalle = String(err);
      let mensaje = "No se pudo iniciar la cámara.";
      if (detalle.includes("NotAllowedError")) mensaje = "Chrome bloqueó el permiso de cámara para este sitio.";
      else if (detalle.includes("NotFoundError")) mensaje = "No se encontró una cámara.";
      else if (detalle.includes("NotReadableError")) mensaje = "Otra aplicación está usando la cámara.";
      else if (detalle.includes("SecurityError") || detalle.includes("not supported")) mensaje = "Chrome exige HTTPS confiable para usar la cámara.";
      else if (detalle.includes("OverconstrainedError")) mensaje = "La cámara no admite la resolución solicitada.";
      alert(mensaje + " Digita el número de guía o toma una foto del código.");
    }
  });
  document.getElementById("btn-detener-camara-guia").addEventListener("click", detenerCamaraGuia);
}

// Respaldo cuando el navegador no da la cámara en vivo: foto a resolución completa
async function reducirFotoGuia(bitmap, max = 1600) {
  const escala = Math.min(1, max / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(bitmap.width * escala));
  canvas.height = Math.max(1, Math.round(bitmap.height * escala));
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", 0.92));
  return blob ? new File([blob], "guia.jpg", {type: "image/jpeg"}) : null;
}

async function leerFotoGuia(file) {
  let bitmap = null;
  try {
    try { bitmap = await createImageBitmap(file); } catch (err) { console.warn("foto de guía:", err); }

  // BarcodeDetector sobre la imagen original (Android); evita el reescalado del lector.
  if (bitmap && "BarcodeDetector" in window) {
    try {
      const soportados = await BarcodeDetector.getSupportedFormats();
      const formatos = FORMATOS_NATIVOS.filter(f => soportados.includes(f));
      if (formatos.length) {
        const codigos = await new BarcodeDetector({formats: formatos}).detect(bitmap);
        if (codigos.length && codigos[0].rawValue) return codigos[0].rawValue;
      }
    } catch (err) {
      console.warn("BarcodeDetector en foto:", err);
    }
  }

  const archivos = [];
  if (bitmap) {
    try {
      const reducida = await reducirFotoGuia(bitmap);
      if (reducida) archivos.push(reducida);
    } catch (err) {
      console.warn("reducir foto de guía:", err);
    }
  }
  archivos.push(file);

  for (const archivo of archivos) {
    let lector = null;
    try {
      lector = new Html5Qrcode("reader-guia-archivo", {formatsToSupport: FORMATOS_GUIA});
      return await lector.scanFile(archivo, false);
    } catch (err) {
      console.warn("scanFile de guía:", err);
    } finally {
      if (lector) { try { lector.clear(); } catch (err) {} }
    }
  }
    throw new Error("No se pudo leer el código en la foto");
  } finally {
    if (bitmap) { try { bitmap.close(); } catch (err) {} }
  }
}

const guiaFotoInput = document.getElementById("pkg-guia-foto");
const btnFotoGuia = document.getElementById("btn-foto-guia");
if (btnFotoGuia && guiaFotoInput) {
  btnFotoGuia.addEventListener("click", () => guiaFotoInput.click());
}
if (guiaFotoInput) {
  guiaFotoInput.addEventListener("change", async e => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    try {
      usarCodigoGuia(await leerFotoGuia(file));
    } catch (err) {
      console.error("lectura de guía en foto:", err);
      alert("No se pudo leer el código en la foto. Acércate más o digítalo.");
    }
  });
}

pkgInput.addEventListener("input", () => {
  pkgResidentId.value = "";
  clearTimeout(debounceId);
  debounceId = setTimeout(async () => {
    const q = pkgInput.value.trim();
    if (q.length < 2) { pkgResultados.innerHTML = ""; return; }
    const r = await fetch("/api/residentes?q=" + encodeURIComponent(q));
    if (!r.ok) return;
    const j = await r.json();
    pkgResultados.innerHTML = j.residentes.length
      ? j.residentes.map(r => '<button type="button" class="small" data-id="' + r.id + '" data-nombre="' + esc(r.nombre) + '" data-destino="' + esc("T" + (r.tower || "?") + " · " + (r.apartment || "?")) + '">' + esc(r.nombre) + " (" + esc(r.username) + ") · T" + esc(r.tower || "?") + " · " + esc(r.apartment || "?") + "</button>").join("")
      : '<p class="hint">Sin resultados. Pide a administración que registre al residente.</p>';
  }, 300);
});

pkgResultados.addEventListener("click", e => {
  const btn = e.target.closest("[data-id]");
  if (!btn) return;
  pkgResidentId.value = btn.dataset.id;
  pkgInput.value = btn.dataset.nombre + " · " + btn.dataset.destino;
  pkgResultados.innerHTML = "";
});

document.getElementById("pkg-form").addEventListener("submit", async e => {
  e.preventDefault();
  const okBox = document.getElementById("pkg-registro-ok");
  if (pkgEsTercero.checked) {
    const nombres = document.getElementById("pkg-tercero-nombres").value.trim();
    const apellidos = document.getElementById("pkg-tercero-apellidos").value.trim();
    const torre = document.getElementById("pkg-tercero-torre").value.trim().toUpperCase();
    const apto = document.getElementById("pkg-tercero-apto").value.trim();
    if (!nombres || !apellidos) { alert("Digita nombres y apellidos del destinatario en campos separados (como en la etiqueta)"); return; }
    if (!torre || !apto) { alert("Torre y apartamento son obligatorios: vienen en la etiqueta del paquete"); return; }
    if (!pkgFotoB64) { alert("Toma la foto del paquete"); return; }
    const r = await fetch("/api/packages/manual", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
      nombres,
      apellidos,
      tower: document.getElementById("pkg-tercero-torre").value.trim(), apartment: document.getElementById("pkg-tercero-apto").value.trim(),
      celular: document.getElementById("pkg-tercero-celular").value.trim(),
      description: document.getElementById("pkg-desc").value,
      numero_guia: pkgGuia.value,
      photo_b64: pkgFotoB64,
    })});
    const j = await r.json();
    if (r.ok && j.ok) {
      okBox.innerHTML = '<p class="alert ok">Paquete registrado para <strong>' + esc(j.package.nombre_tercero) + '</strong> · T' + esc(j.package.tower) + ' · ' + esc(j.package.apartment) + '. Al reclamar se coteja el nombre con la cédula. Administración recibió la alerta.</p>';
      const texto = "Tienes un paquete en portería (VIE)\n" +
        "Destinatario: " + j.package.nombre_tercero + "\n" +
        "Código: " + j.package.short_code + "\n" +
        "Presenta este QR y tu cédula para reclamarlo.";
      let btnWa = "";
      if (j.package.tercero_celular) {
        btnWa = '<button type="button" class="button" id="btn-wa-tercero">Enviar por WhatsApp</button>';
      }
      okBox.innerHTML += '<div class="qr-box"><img src="' + j.qr_data_uri + '" alt="QR de reclamo"></div><div class="row">' + btnWa + '<a class="button" download="paquete-vie-' + esc(j.package.short_code) + '.png" href="' + j.qr_data_uri + '">Descargar QR</a></div>';
      e.target.reset();
      pkgFotoB64 = null;
      pkgPreview.classList.add("hidden");
      pkgResidentId.value = "";
      pkgInput.value = "";
      pkgEsTercero.checked = false;
      pkgEsTercero.dispatchEvent(new Event("change"));
      guiarA(okBox, true);
      if (j.package.tercero_celular) {
        document.getElementById("btn-wa-tercero").addEventListener("click", () => enviarPaseWhatsapp(j.qr_data_uri, texto, "paquete-vie-" + j.package.short_code + ".png"));
      }
    } else {
      okBox.innerHTML = '<p class="alert error">' + esc(j.detail || "Error registrando el paquete") + '</p>';
      guiarA(okBox, false);
    }
    return;
  }

  if (!pkgResidentId.value) { alert("Selecciona el residente de la lista"); return; }
  if (!pkgFotoB64) { alert("Toma la foto del paquete"); return; }
  const r = await fetch("/api/packages", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
    resident_id: parseInt(pkgResidentId.value, 10),
    description: document.getElementById("pkg-desc").value,
    numero_guia: pkgGuia.value,
    photo_b64: pkgFotoB64,
  })});
  const j = await r.json();
  if (r.ok && j.ok) {
    okBox.innerHTML = '<p class="alert ok">Paquete registrado con código <strong>' + esc(j.package.short_code) + '</strong>. El residente ya lo ve en su app.</p>';
    e.target.reset();
    pkgFotoB64 = null;
    pkgPreview.classList.add("hidden");
    pkgResidentId.value = "";
    pkgInput.value = "";
    guiarA(okBox, true);
  } else {
    okBox.innerHTML = '<p class="alert error">' + esc(j.detail || "Error registrando el paquete") + '</p>';
    guiarA(okBox, false);
  }
});

document.getElementById("pkg-scan-form").addEventListener("submit", e => {
  e.preventDefault();
  const raw = document.getElementById("pkg-code").value.trim();
  // corto (≤8 caracteres, sin puntos) se manda como código; el resto, como QR firmado
  const esCorto = raw.length <= 8 && !raw.includes(".");
  buscarPaquete(esCorto ? {code: raw.toUpperCase()} : {token: raw});
  document.getElementById("pkg-code").value = "";
});

document.getElementById("pkg-guia-form").addEventListener("submit", e => {
  e.preventDefault();
  const guia = document.getElementById("pkg-guia-buscar").value.trim();
  if (!guia) return;
  buscarPaquete({guia});
  document.getElementById("pkg-guia-buscar").value = "";
});

function buscarPaquete(payload) {
  const box = document.getElementById("pkg-entrega");
  const token = payload.token || null;  // el reclamo firmado viaja a la entrega como evidencia
  fetch("/api/packages/scan", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)})
    .then(r => r.json())
    .then(j => {
      if (!j.ok) { box.innerHTML = '<p class="alert error">' + esc(j.detail || "Error") + '</p>'; return; }
      if (j.package.tercero) {
        renderTercero(j.package, box, token);  // reclamo con cédula: la foto ayuda a cotejar
      } else {
        renderPaquete(j, box, token);
      }
    })
    .catch(() => { box.innerHTML = '<p class="alert error">Error de conexión</p>'; });
}

// Cámara dedicada a los QR de paquetes de esta sección
let escanerPkg = null;
document.getElementById("btn-cam-pkg").addEventListener("click", async () => {
  if (escanerPkg) return;
  const box = document.getElementById("pkg-entrega");
  try {
    escanerPkg = new Html5Qrcode("reader-pkg");
    await escanerPkg.start({facingMode: "environment"}, {fps: 10, qrbox: 250}, text => {
      escanerPkg.pause(true);
      buscarPaquete({token: text.trim()});
      setTimeout(() => escanerPkg.resume(), 2500);
    });
    document.getElementById("btn-cam-pkg").disabled = true;
    document.getElementById("btn-detener-camara-pkg").classList.remove("hidden");
  } catch (err) {
    box.innerHTML = '<p class="alert error">No se pudo iniciar la cámara. Digita el código del paquete.</p>';
    escanerPkg = null;
  }
});

// Detener la cámara con la ✕ de la esquina
document.getElementById("btn-detener-camara-pkg").addEventListener("click", async () => {
  if (!escanerPkg) return;
  try { await escanerPkg.stop(); escanerPkg.clear(); } catch (err) {}
  escanerPkg = null;
  document.getElementById("btn-detener-camara-pkg").classList.add("hidden");
  document.getElementById("btn-cam-pkg").disabled = false;
});

document.getElementById("tercero-form").addEventListener("submit", async e => {
  e.preventDefault();
  const q = document.getElementById("tercero-q").value.trim();
  const resultados = document.getElementById("tercero-resultados");
  const r = await fetch("/api/packages/terceros?q=" + encodeURIComponent(q));
  const j = await r.json();
  if (!r.ok || !j.ok) { resultados.innerHTML = '<p class="alert error">' + esc(j.detail || "Error") + '</p>'; return; }
  if (!j.paquetes.length) {
    resultados.innerHTML = '<p class="hint">Sin paquetes de no registrados que coincidan.</p>';
    return;
  }
  resultados.innerHTML = j.paquetes.map(p =>
    '<button type="button" class="small" data-tercero="' + p.uuid + '">' + esc(p.nombre_tercero) + (p.description ? " · " + esc(p.description) : "") + "</button>"
  ).join("");
  resultados.querySelectorAll("[data-tercero]").forEach(btn => btn.addEventListener("click", () => {
    const p = j.paquetes.find(x => x.uuid === btn.dataset.tercero);
    renderTercero(p, resultados);
  }));
});

// Edición de paquetes de tercero (gracia de 1 hora)
const editPkgCard = document.getElementById("edit-paquete-card");
const editPkgForm = document.getElementById("edit-paquete-form");
if (editPkgCard && editPkgForm) {
  document.querySelectorAll("[data-editar-paquete]").forEach(btn => btn.addEventListener("click", () => {
    editPkgForm.dataset.uuid = btn.dataset.editarPaquete;
    document.getElementById("edit-p-nombres").value = btn.dataset.nombres || "";
    document.getElementById("edit-p-apellidos").value = btn.dataset.apellidos || "";
    document.getElementById("edit-p-cel").value = btn.dataset.cel || "";
    document.getElementById("edit-p-guia").value = btn.dataset.guia || "";
    document.getElementById("edit-p-torre").value = btn.dataset.torre || "";
    document.getElementById("edit-p-apto").value = btn.dataset.apto || "";
    document.getElementById("edit-p-desc").value = btn.dataset.desc || "";
    editPkgCard.classList.remove("hidden");
    editPkgCard.scrollIntoView({behavior: "smooth"});
  }));
  editPkgForm.addEventListener("submit", async e => {
    e.preventDefault();
    const r = await fetch("/api/packages/" + editPkgForm.dataset.uuid + "/editar", {method: "PATCH", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
      nombres: document.getElementById("edit-p-nombres").value.trim(),
      apellidos: document.getElementById("edit-p-apellidos").value.trim(),
      celular: document.getElementById("edit-p-cel").value,
      tower: document.getElementById("edit-p-torre").value,
      apartment: document.getElementById("edit-p-apto").value,
      numero_guia: document.getElementById("edit-p-guia").value,
      description: document.getElementById("edit-p-desc").value,
    })});
    const j = await r.json();
    if (r.ok && j.ok) location.reload();
    else alert(j.detail || "Error editando el paquete");
  });
}

// Resolución de disputas a dos partes (lado portería/administración)
document.querySelectorAll("[data-resolver]").forEach(btn => btn.addEventListener("click", async () => {
  if (!confirm("¿Confirmas que la disputa quedó resuelta? El residente también debe aceptar.")) return;
  const r = await fetch("/api/packages/" + btn.dataset.resolver + "/resolver", {method: "POST"});
  const j = await r.json();
  if (r.ok && j.ok) {
    const nota = j.resuelta && j.exonera ? " Entrega verificada por QR: el celador queda exonerado." : "";
    alert((j.resuelta ? "Disputa resuelta: el paquete quedó confirmado." : "Tu acuerdo quedó registrado; falta que el residente confirme.") + nota);
    location.reload();
  } else {
    alert(j.detail || "Error resolviendo la disputa");
  }
}));

// Ver y reenviar el QR de reclamo de un paquete en portería
const pkgPaseCard = document.getElementById("pkg-pase-card");
if (pkgPaseCard) {
  document.querySelectorAll("[data-verqr-pkg]").forEach(btn => btn.addEventListener("click", async () => {
    const r = await fetch("/api/packages/" + btn.dataset.verqrPkg + "/pass");
    const j = await r.json();
    if (!(r.ok && j.ok)) { alert(j.detail || "No se pudo abrir el QR"); return; }
    const p = j.package;
    const texto = "Tienes un paquete en portería (VIE)\n" +
      "Destinatario: " + btn.dataset.nombre + "\n" +
      "Código: " + p.short_code + "\n" +
      "Presenta este QR y tu cédula para reclamarlo.";
    document.getElementById("pkg-pase-img").src = j.qr_data_uri;
    document.getElementById("pkg-pase-codigo").textContent = p.short_code;
    document.getElementById("pkg-pase-descargar").href = j.qr_data_uri;
    document.getElementById("pkg-pase-descargar").download = "paquete-vie-" + p.short_code + ".png";
    const wa = document.getElementById("pkg-pase-wa");
    if (btn.dataset.cel) {
      wa.classList.remove("hidden");
      wa.onclick = () => enviarPaseWhatsapp(j.qr_data_uri, texto, "paquete-vie-" + p.short_code + ".png");
    } else {
      wa.classList.add("hidden");
    }
    pkgPaseCard.classList.remove("hidden");
    pkgPaseCard.scrollIntoView({behavior: "smooth"});
  }));
}
