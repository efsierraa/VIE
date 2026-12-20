// Paquetes: registrar (residente o no registrado) y entregar
let pkgFotoB64 = null;
const pkgInput = document.getElementById("pkg-residente");
const pkgResultados = document.getElementById("pkg-resultados");
const pkgResidentId = document.getElementById("pkg-resident-id");
const pkgPreview = document.getElementById("pkg-preview");
const pkgPreviewBoton = document.getElementById("pkg-preview-boton");
const pkgEsTercero = document.getElementById("pkg-es-tercero");
const pkgBloqueResidente = document.getElementById("pkg-bloque-residente");
const pkgBloqueTercero = document.getElementById("pkg-bloque-tercero");
const pkgGuia = document.getElementById("pkg-guia");
const pkgCode = document.getElementById("pkg-code");
const formGuia = document.getElementById("guia-form");
const btnSubmitGuia = formGuia ? formGuia.querySelector('button[type="submit"]') : null;
const resumenGuia = document.getElementById("pkg-guia-resumen");
const resumenGuiaLive = document.getElementById("pkg-guia-resumen-live");
const escanerAcciones = document.getElementById("escaner-acciones");
const escanerGuiaTexto = document.getElementById("escaner-guia-texto");
const escanerMensaje = document.getElementById("escaner-mensaje");
const btnGuiaRegistrarError = document.getElementById("btn-guia-registrar-error");
const botonesDestinoLector = document.querySelectorAll("[data-destino-lector]");
const bloquesLector = document.querySelectorAll("[data-bloque-lector]");
let destinoLector = "guia";
let procesandoLectorUsb = false;
let consultaPaqueteEnCurso = false;
let capturadorLectorUsb = null;

function esPunteroFino() {
  return typeof window.matchMedia === "function" && window.matchMedia("(pointer: fine)").matches;
}

function textoLectorUsbDestino(destino = destinoLector) {
  return destino === "entrega" ? TEXTOS_LECTOR_USB.entrega : TEXTOS_LECTOR_USB.guia;
}

function activarDestinoLector(destino, {anunciar = true, enfocar = false} = {}) {
  if (destino !== "guia" && destino !== "entrega") return;
  const cambio = destino !== destinoLector;
  destinoLector = destino;
  if (cambio) {
    turnoConsultaEntrega += 1;  // invalida una búsqueda de entrega en vuelo
    if (capturadorLectorUsb && typeof capturadorLectorUsb.reiniciarDedupe === "function") {
      capturadorLectorUsb.reiniciarDedupe();
    }
  }
  if (destino === "entrega") detenerCamaraGuia();
  else detenerCamaraPkg().catch(err => console.error("cerrar escáner de entrega:", err));
  botonesDestinoLector.forEach(btn => {
    const activo = btn.dataset.destinoLector === destino;
    btn.classList.toggle("active", activo);
    btn.setAttribute("aria-pressed", String(activo));
  });
  bloquesLector.forEach(bloque => {
    bloque.classList.toggle("hidden", bloque.dataset.bloqueLector !== destino);
  });
  if (anunciar) actualizarEstadoLectorUsb(textoLectorUsbDestino());
  if (enfocar) {
    const campo = destino === "entrega" ? pkgCode : pkgGuia;
    if (campo) {
      irAlResultado(campo);
      campo.focus({preventScroll: true});
    }
  }
}
const MAX_GUIA = pkgGuia.hasAttribute("maxlength") && pkgGuia.maxLength > 0 ? pkgGuia.maxLength : 40;
// Contrato con la plantilla: data-ir debe ser uno de estos valores.
const ACCION_REGISTRAR = "registrar";
const ACCION_ENTREGAR = "entregar";
const MSG_ESCANER_INVALIDA = "Respuesta inválida del servidor";
const LECTOR_BARRAS_ERROR = "LectorBarrasError";
const TEXTO_RECLAMO_DOCUMENTO = "Presenta este código y tu cédula o documento para reclamarlo.";
let debounceId = null;
let turnoConsultaEntrega = 0;  // invalida consultas de entrega de un estado anterior
let consultandoEntrega = false;  // un doble clic no repite POST /api/packages/scan

// Los campos ocultos del tercero llevan `required`: `disabled` los saca de la
// validación nativa para que no bloqueen el envío de un paquete de residente.
function aplicarBloqueTercero() {
  const tercero = pkgEsTercero.checked;
  pkgBloqueResidente.classList.toggle("hidden", tercero);
  pkgBloqueTercero.classList.toggle("hidden", !tercero);
  pkgBloqueTercero.querySelectorAll("input").forEach(input => { input.disabled = !tercero; });
}
pkgEsTercero.addEventListener("change", aplicarBloqueTercero);
aplicarBloqueTercero();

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

// La vista previa es un disparador del visor; se oculta con su botón para no
// dejar un control enfocable sin imagen.
function alternarVistaPrevia(visible) {
  if (pkgPreviewBoton) pkgPreviewBoton.hidden = !visible;
}

async function cargarFoto(input, setter) {
  const file = input.files[0];
  if (!file) return;
  setter(null);
  alternarVistaPrevia(false);
  try {
    const b64 = await comprimirFoto(file);
    setter(b64);
    if (pkgPreview) pkgPreview.src = b64;
    alternarVistaPrevia(true);
  } catch (err) { alert(err.message); }
}

const pkgFotoInput = document.getElementById("pkg-foto");
const pkgFotoCamara = document.getElementById("pkg-foto-camara");
function alCambiarFotoPaquete(e) {
  const input = e.target;
  cargarFoto(input, b64 => { pkgFotoB64 = b64; })
    .finally(() => { input.value = ""; });
}
if (pkgFotoInput) pkgFotoInput.addEventListener("change", alCambiarFotoPaquete);
if (pkgFotoCamara) {
  pkgFotoCamara.addEventListener("change", alCambiarFotoPaquete);
  document.getElementById("btn-foto-paquete").addEventListener("click", () => pkgFotoCamara.click());
  document.getElementById("btn-galeria-paquete").addEventListener("click", () => pkgFotoInput.click());
}

// Lector de códigos de barras en tiempo real con la cámara trasera.
// La lista de formatos lineales vive en `EscaneoBarras.utilidades.formatosBarras`
// y se consulta con `formatosBarrasDetector()` de porteria.js.
let guiaStream = null;
let guiaLector = null;
let guiaTimer = null;
let guiaIniciando = false;
const indicadorGuia = document.getElementById("indicador-guia");
const indicadorGuiaTexto = document.getElementById("indicador-guia-texto");
const vistaCamaraGuia = document.getElementById("vista-camara-guia");
const TEXTOS_INDICADOR_GUIA = {
  rojo: "Apunta al código",
  amarillo: "Sostén, acerca o aleja",
  verde: "Mantén quieto",
};
const MOTIVO_LECTOR_OCUPADO = "ocupado";

function estadoVisibleGuia(resultado, guiaMostrada) {
  if (guiaMostrada) return null;
  if (!resultado.ejecutado || resultado.valor || resultado.motivo === "error") return "rojo";
  const foco = resultado.estadoFoco;
  return Object.prototype.hasOwnProperty.call(TEXTOS_INDICADOR_GUIA, foco) ? foco : "rojo";
}

function escribirEstadoIndicador(estado) {
  if (indicadorGuia && indicadorGuia.dataset.estado !== estado) indicadorGuia.dataset.estado = estado;
  if (vistaCamaraGuia && vistaCamaraGuia.dataset.estado !== estado) vistaCamaraGuia.dataset.estado = estado;
}

function fijarIndicadorGuia(estado) {
  if (!indicadorGuia || !guiaStream) return;
  const valido = Object.prototype.hasOwnProperty.call(TEXTOS_INDICADOR_GUIA, estado) ? estado : "rojo";
  escribirEstadoIndicador(valido);
  if (indicadorGuia.classList.contains("hidden")) indicadorGuia.classList.remove("hidden");
  const texto = TEXTOS_INDICADOR_GUIA[valido];
  if (indicadorGuiaTexto && indicadorGuiaTexto.textContent !== texto) indicadorGuiaTexto.textContent = texto;
}

function ocultarIndicadorGuia() {
  if (!indicadorGuia) return;
  indicadorGuia.classList.add("hidden");
  escribirEstadoIndicador("inactivo");
  if (indicadorGuiaTexto) indicadorGuiaTexto.textContent = "";
}

function mostrarControlesGuiaActivos() {
  const abrir = document.getElementById("btn-cam-guia");
  const detener = document.getElementById("btn-detener-camara-guia");
  if (abrir) {
    abrir.disabled = true;
    abrir.setAttribute("aria-expanded", "true");
  }
  if (detener) detener.classList.remove("hidden");
  fijarIndicadorGuia("rojo");
}

function detenerCamaraGuia() {
  ocultarZoomCamara("#reader-guia");
  ocultarAvisoCamara();
  ocultarIndicadorGuia();
  if (guiaTimer) { clearTimeout(guiaTimer); guiaTimer = null; }
  if (guiaLector) {
    try {
      guiaLector.liberar();
    } catch (err) {
      console.error("liberar escáner de guía:", err);
    }
  }
  guiaLector = null;
  if (guiaStream) {
    if (typeof guiaStream.getTracks === "function") {
      guiaStream.getTracks().forEach(track => track.stop());
    }
    guiaStream = null;
  }
  const cont = document.getElementById("reader-guia");
  if (cont) cont.innerHTML = "";
  const detener = document.getElementById("btn-detener-camara-guia");
  const abrir = document.getElementById("btn-cam-guia");
  if (detener) detener.classList.add("hidden");
  if (abrir) {
    abrir.disabled = false;
    abrir.setAttribute("aria-expanded", "false");
  }
  restaurarAyudaGuia();
}

function ocultarAvisoGuia() {
  const aviso = document.getElementById("pkg-guia-aviso");
  if (!aviso) return;
  aviso.classList.add("hidden");
  aviso.textContent = "";  // que aria-describedby no anuncie un error anterior
}

function restaurarAyudaGuia() {
  const nodo = document.getElementById("pkg-guia-ayuda");
  if (nodo && nodo.dataset.textoAyuda) nodo.textContent = nodo.dataset.textoAyuda;
}

function errorGuia(nombre, mensaje) {
  const err = new Error(mensaje);
  err.name = nombre;
  return err;
}

function mensajeErrorInicioGuia(err) {
  if (err && err.name === LECTOR_BARRAS_ERROR) {
    return "No se pudo activar el lector de códigos. Digita el número de guía.";
  }
  return mensajeErrorCamara(err) + " Digita el número de guía.";
}

function mostrarErrorMejoraGuia() {
  const nodo = document.getElementById("pkg-guia-ayuda");
  if (!nodo) return;
  if (!nodo.dataset.textoAyuda) nodo.dataset.textoAyuda = nodo.textContent;
  nodo.textContent =
    "El escáner tuvo un problema al procesar la imagen. Si el código no se lee, digita la guía y pulsa Continuar.";
}

function mostrarAvisoGuia(texto) {
  const aviso = document.getElementById("pkg-guia-aviso");
  if (!aviso) return;
  const repetido = !aviso.classList.contains("hidden") && aviso.textContent === texto;
  aviso.classList.remove("hidden");
  aviso.textContent = texto;
  if (!repetido) irAlResultado(aviso);  // un aviso nuevo lleva la vista; los rescaneos no la mueven
}

function normalizarGuia(texto) {
  return String(texto ?? "").trim().toUpperCase().replace(/[^A-Z0-9-]/g, "");
}

// El submit es la acción manual y el fallback de teclado; mientras el panel
// ofrece Registrar/Entregar, se oculta para no competir con esas acciones.
function mostrarSubmitGuia(visible) {
  if (btnSubmitGuia) btnSubmitGuia.classList.toggle("hidden", !visible);
}

// La fuente de verdad es #pkg-guia; este resumen solo la refleja en la tarjeta
// de registro. La región viva empieza vacía para no anunciar la carga inicial.
function refrescarResumenGuia({anunciar = true} = {}) {
  if (!resumenGuia || !pkgGuia) return;
  const guia = pkgGuia.value.trim();
  // El copy vive en la plantilla; el resumen solo elige la variante.
  const textoSinGuia = resumenGuia.dataset.textoSinGuia || "";
  const textoSinGuiaLive = resumenGuia.dataset.textoSinGuiaLive || "";
  const textoConGuia = resumenGuia.dataset.textoConGuia || "";
  const textoConGuiaLive = resumenGuia.dataset.textoConGuiaLive || "";
  const enlaceCambiar = resumenGuia.dataset.enlaceCambiar || "";
  const enlaceCapturar = resumenGuia.dataset.enlaceCapturar || "";
  const contenido = document.createDocumentFragment();
  contenido.append(guia ? textoConGuia + " " : textoSinGuia);
  if (guia) {
    const valor = document.createElement("strong");
    valor.textContent = guia;
    contenido.append(valor);
  }
  contenido.append(" ");
  const enlace = document.createElement("a");
  enlace.href = formGuia ? "#" + formGuia.id : "#pkg-guia";
  enlace.dataset.guiaCambiar = "";
  enlace.textContent = guia ? enlaceCambiar : enlaceCapturar;
  contenido.append(enlace);
  resumenGuia.replaceChildren(contenido);
  if (anunciar && resumenGuiaLive) {
    const texto = guia ? textoConGuiaLive.replace("{guia}", guia) : textoSinGuiaLive;
    if (resumenGuiaLive.textContent !== texto) resumenGuiaLive.textContent = texto;
  }
}

if (resumenGuia) {
  resumenGuia.addEventListener("click", e => {
    const enlace = e.target instanceof Element ? e.target.closest("[data-guia-cambiar]") : null;
    if (!enlace) return;
    e.preventDefault();
    ocultarOpcionesGuia();  // editar la guía invalida el panel que la mostraba
    activarDestinoLector("guia", {anunciar: false});
    irAlResultado(pkgGuia);
    pkgGuia.select();
  });
}
botonesDestinoLector.forEach(btn => {
  btn.addEventListener("click", () => activarDestinoLector(btn.dataset.destinoLector, {enfocar: esPunteroFino()}));
});
if (pkgGuia) {
  pkgGuia.addEventListener("focus", () => {
    if (destinoLector !== "guia") activarDestinoLector("guia", {anunciar: false});
  });
}
if (pkgCode) {
  pkgCode.addEventListener("focus", () => {
    if (destinoLector !== "entrega") activarDestinoLector("entrega", {anunciar: false});
  });
}
refrescarResumenGuia({anunciar: false});

function limpiarMensajeEscaner() {
  if (escanerMensaje) {
    escanerMensaje.textContent = "";
    escanerMensaje.classList.add("hidden");
  }
  if (btnGuiaRegistrarError) btnGuiaRegistrarError.classList.add("hidden");
}

// Único punto de reset del panel; también invalida las consultas de entrega en vuelo.
function ocultarOpcionesGuia() {
  turnoConsultaEntrega += 1;
  if (escanerAcciones) {
    escanerAcciones.classList.add("hidden");
    delete escanerAcciones.dataset.guia;
  }
  if (escanerGuiaTexto) escanerGuiaTexto.textContent = "";
  limpiarMensajeEscaner();
  mostrarSubmitGuia(true);
}

function mostrarMensajeEscaner(texto, ofrecerRegistro) {
  if (!escanerMensaje) return;
  escanerMensaje.classList.remove("hidden");
  escanerMensaje.textContent = texto;
  if (btnGuiaRegistrarError) btnGuiaRegistrarError.classList.toggle("hidden", !ofrecerRegistro);
  mostrarSubmitGuia(true);  // ante un error vuelve la acción manual
}

// Deja la guía normalizada en el campo, muestra las acciones y detiene la cámara.
// Devuelve true si la guía quedó lista; el submit lo usa para devolver el foco al campo.
// `desdeCamara` evita mover la vista cuando el detector repite el mismo código y
// `enfocarAccion` deja el foco en «Registrar paquete» al confirmar la guía ya visible.
function mostrarOpcionesGuia(texto, {desdeCamara = false, enfocarAccion = false} = {}) {
  if (!escanerAcciones) return false;
  const guia = normalizarGuia(texto);
  // Invalida la consulta en vuelo aunque la guía no cambie; las ramas de reset
  // la invalidan otra vez a través de ocultarOpcionesGuia().
  turnoConsultaEntrega += 1;
  if (!guia) {
    ocultarOpcionesGuia();
    mostrarAvisoGuia("Digita o escanea el número de guía.");
    return false;
  }
  if (guia.length > MAX_GUIA) {
    ocultarOpcionesGuia();
    mostrarAvisoGuia("La guía supera los " + MAX_GUIA + " caracteres. Revisa la etiqueta y digítala.");
    return false;
  }
  const mostrada = String(escanerAcciones.dataset.guia ?? "");
  const mismoValor = !escanerAcciones.classList.contains("hidden") && guia === mostrada;
  pkgGuia.value = guia;  // lo mostrado y lo que se envía quedan iguales
  refrescarResumenGuia();
  ocultarAvisoGuia();
  limpiarMensajeEscaner();
  mostrarSubmitGuia(false);  // justo antes de mostrar el panel
  if (mismoValor) {
    if (guiaTimer || guiaStream) detenerCamaraGuia();  // un escaneo nuevo siempre cierra la cámara
    if (!desdeCamara) {
      const accion = enfocarAccion ? escanerAcciones.querySelector('[data-ir="' + ACCION_REGISTRAR + '"]') : null;
      irAlResultado(accion || escanerAcciones);
    }
    return true;  // los callbacks en vuelo no repiten scroll ni foco
  }
  const box = document.getElementById("pkg-entrega");
  if (box) {
    if (window.Identificacion) Identificacion.destruir(box);
    box.innerHTML = "";  // el resultado anterior era de otra guía
  }
  escanerAcciones.classList.remove("hidden");
  if (escanerGuiaTexto) escanerGuiaTexto.textContent = guia;
  escanerAcciones.dataset.guia = guia;
  detenerCamaraGuia();
  irAlResultado(escanerAcciones);
  return true;
}

pkgGuia.addEventListener("input", () => {
  ocultarAvisoGuia();
  refrescarResumenGuia({anunciar: false});  // el lector ya sigue el campo; no repetir cada tecla
  if (!escanerAcciones || escanerAcciones.classList.contains("hidden")) {
    mostrarSubmitGuia(true);
    return;
  }
  if (normalizarGuia(pkgGuia.value) !== String(escanerAcciones.dataset.guia ?? "")) ocultarOpcionesGuia();
});

if (formGuia) formGuia.addEventListener("submit", e => {
  e.preventDefault();
  if (!mostrarOpcionesGuia(pkgGuia.value, {enfocarAccion: true})) pkgGuia.focus({preventScroll: true});
});

if (escanerAcciones) escanerAcciones.addEventListener("click", e => {
  const boton = e.target instanceof Element ? e.target.closest("[data-ir]") : null;
  if (!boton) return;
  if (boton.dataset.ir === ACCION_REGISTRAR) irARegistrar();
  else if (boton.dataset.ir === ACCION_ENTREGAR) irAEntregar();
});

function mensajeErrorCamara(err) {
  if (err && err.name === "LectorQrError") {
    return "No se pudo cargar el lector QR. Revisa tu conexión e inténtalo de nuevo.";
  }
  const detalle = String(err);
  if (detalle.includes("NotAllowedError")) return "Chrome bloqueó el permiso de cámara para este sitio.";
  if (detalle.includes("NotFoundError")) return "No se encontró una cámara.";
  if (detalle.includes("NotReadableError")) return "Otra aplicación está usando la cámara.";
  if (detalle.includes("SecurityError")) return "La cámara requiere HTTPS o localhost.";
  if (detalle.includes("OverconstrainedError")) return "La cámara no admite la configuración solicitada.";
  return "No se pudo iniciar la cámara.";
}

async function iniciarCamaraGuia() {
  if (guiaStream || guiaIniciando) return;
  guiaIniciando = true;
  try {
    await iniciarCamaraGuiaInterna();
  } finally {
    guiaIniciando = false;
  }
}

function iniciarBucleGuia(video, detector) {
  if (guiaTimer) { clearTimeout(guiaTimer); guiaTimer = null; }
  if (guiaLector) {
    try { guiaLector.liberar(); } catch (err) { console.error("liberar lector de guías:", err); }
    guiaLector = null;
  }
  const crearLector = window.EscaneoBarras && window.EscaneoBarras.crearLector;
  if (typeof crearLector !== "function") {
    throw errorGuia(LECTOR_BARRAS_ERROR, "No se pudo cargar el lector de códigos de barras");
  }
  try {
    guiaLector = crearLector({video, detector});
  } catch (err) {
    console.error("crear lector de guías:", err);
    throw errorGuia(LECTOR_BARRAS_ERROR, "El lector de guías no se pudo crear");
  }
  if (!guiaLector || typeof guiaLector.detectar !== "function") {
    throw errorGuia(LECTOR_BARRAS_ERROR, "El lector de guías no devolvió la interfaz esperada");
  }
  const lector = guiaLector;
  let errorMejoraMostrado = false;
  let errorInesperado = false;
  let erroresConsecutivos = 0;

  function programar() {
    if (guiaLector !== lector) return;
    guiaTimer = setTimeout(vuelta, 150);
  }

  async function vuelta() {
    if (guiaLector !== lector || video.readyState < 2) {
      if (guiaLector === lector) programar();
      return;
    }
    let resultado;
    try {
      resultado = await lector.detectar();
      erroresConsecutivos = 0;
    } catch (err) {
      erroresConsecutivos += 1;
      if (!errorInesperado) {
        errorInesperado = true;
        console.error("escaneo de guía:", err);
      }
      if (erroresConsecutivos >= 3) {
        detenerCamaraGuia();
        mostrarErrorMejoraGuia();
      } else {
        programar();
      }
      return;
    }
    if (guiaLector !== lector) return;
    if (resultado.error) {
      if (!errorMejoraMostrado) {
        errorMejoraMostrado = true;
        mostrarErrorMejoraGuia();
      }
    } else if (errorMejoraMostrado) {
      errorMejoraMostrado = false;
      restaurarAyudaGuia();
    }
    const guiaMostrada = Boolean(
      resultado.valor && mostrarOpcionesGuia(resultado.valor, {desdeCamara: true})
    );
    if (resultado.motivo !== MOTIVO_LECTOR_OCUPADO) {
      // Una vuelta cancelada, un valor inválido o un error dejan el semáforo
      // en rojo; una vuelta ocupada conserva el estado.
      const estadoVisible = estadoVisibleGuia(resultado, guiaMostrada);
      if (estadoVisible) fijarIndicadorGuia(estadoVisible);
    }
    if (guiaLector === lector) programar();
  }

  programar();
}


async function iniciarCamaraGuiaInterna() {
  if (guiaStream) return;
  ocultarAvisoGuia();
  ocultarAvisoCamara();
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    alert("La cámara requiere HTTPS o localhost. Digita el número de guía.");
    return;
  }
  const crearLector = window.EscaneoBarras && window.EscaneoBarras.crearLector;
  if (typeof crearLector !== "function") {
    alert("No se pudo cargar el lector de códigos de barras. Digita el número de guía.");
    return;
  }
  try {
    const promesaRestauracion = cargarRestauracionBarrasSiActiva();
    const formatosGuia = [...formatosBarrasDetector(), "qr_code"];
    const detector = await crearDetectorCodigo(formatosGuia);
    const inicio = await iniciarConCamaraSeleccionada(
      restricciones => navigator.mediaDevices.getUserMedia({ video: restricciones, audio: false }),
      {width: {ideal: 1920}, height: {ideal: 1080}}
    );
    guiaStream = inicio.resultado;
    if (!guiaStream) throw new Error("No se pudo obtener el stream de la cámara");
    const streamInicial = guiaStream;
    const avisoGuia = inicio.aviso;
    if (avisoGuia) mostrarAvisoCamara(avisoGuia);
    const video = document.createElement("video");
    video.playsInline = true;
    video.muted = true;
    video.srcObject = guiaStream;
    const cont = document.getElementById("reader-guia");
    cont.innerHTML = "";
    cont.appendChild(video);
    await video.play();
    if (guiaStream !== video.srcObject || !video.isConnected) return;  // se detuvo durante el await; detenerCamaraGuia ya detuvo la pista
    aplicarControlesCamaraDeVideo(video);
    activarZoomCamara("#reader-guia");
    mostrarControlesGuiaActivos();
    iniciarBucleGuia(video, detector);
    promesaRestauracion
      .then((avisoRestauracion) => {
        if (!avisoRestauracion || guiaStream !== streamInicial) return;
        mostrarAvisoCamara([avisoRestauracion, avisoGuia].filter(Boolean).join(" "));
      })
      .catch((err) => console.error("aviso restauración:", err));
  } catch (err) {
    console.error("cámara de guía:", err);
    detenerCamaraGuia();
    alert(mensajeErrorInicioGuia(err));
  }
}


const btnCamGuia = document.getElementById("btn-cam-guia");
if (btnCamGuia) {
  btnCamGuia.addEventListener("click", iniciarCamaraGuia);
  document.getElementById("btn-detener-camara-guia").addEventListener("click", detenerCamaraGuia);
  window.addEventListener("pagehide", detenerCamaraGuia);
}

// Lleva al formulario de registro y enfoca el primer campo que falta.
function irARegistrar() {
  turnoConsultaEntrega += 1;
  const guia = escanerAcciones ? String(escanerAcciones.dataset.guia ?? "") : "";
  if (guia) pkgGuia.value = guia;  // el formulario envía la guía que el panel tiene a la vista
  ocultarOpcionesGuia();  // el panel ya cumplió: la guía sigue en el campo y en el resumen
  const esTercero = pkgEsTercero.checked;
  aplicarBloqueTercero();
  const contenedor = esTercero ? pkgBloqueTercero : pkgBloqueResidente;
  const campo = esTercero ? document.getElementById("pkg-tercero-nombres") : pkgInput;
  irAlResultado(contenedor, {enfocar: false});
  if (campo) campo.focus({preventScroll: true});
}

function limpiarGuia() {
  pkgGuia.value = "";
  ocultarOpcionesGuia();  // también incrementa turnoConsultaEntrega e invalida búsquedas en vuelo
  ocultarAvisoGuia();
  refrescarResumenGuia({anunciar: false});  // el resultado del registro ya se anuncia aparte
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
    const celular = document.getElementById("pkg-tercero-celular").value.trim();
    const torre = document.getElementById("pkg-tercero-torre").value.trim().toUpperCase();
    const apto = document.getElementById("pkg-tercero-apto").value.trim();
    if (!nombres || !apellidos) { alert("Digita nombres y apellidos del destinatario en campos separados (como en la etiqueta)"); return; }
    if (!torre || !apto) { alert("Torre y apartamento son obligatorios: vienen en la etiqueta del paquete"); return; }
    if (!celular) { alert("El celular del destinatario es obligatorio para enviarle el código por WhatsApp"); return; }
    if (!pkgFotoB64) { alert("Toma la foto del paquete"); return; }
    const r = await fetch("/api/packages/manual", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
      nombres,
      apellidos,
      tower: document.getElementById("pkg-tercero-torre").value.trim(), apartment: document.getElementById("pkg-tercero-apto").value.trim(),
      celular,
      description: document.getElementById("pkg-desc").value,
      numero_guia: normalizarGuia(pkgGuia.value),
      photo_b64: pkgFotoB64,
    })});
    const j = await r.json();
    if (r.ok && j.ok) {
      okBox.innerHTML = '<p class="alert ok">Paquete registrado para <strong>' + esc(j.package.nombre_tercero) + '</strong> · T' + esc(j.package.tower) + ' · ' + esc(j.package.apartment) + '. Al reclamar se coteja el nombre con la cédula. Administración recibió la alerta.</p>';
      const texto = "Tienes un paquete en portería (VIE)\n" +
        "Destinatario: " + j.package.nombre_tercero + "\n" +
        "Código: " + j.package.short_code + "\n" +
        TEXTO_RECLAMO_DOCUMENTO;
      const btnWa = '<button type="button" class="button" id="btn-wa-tercero">Enviar por WhatsApp</button>';
      const claseFormato = j.formato_codigo === "barras" ? ' class="formato-barras"' : "";
      okBox.innerHTML += '<div class="qr-box"><img src="' + j.qr_data_uri + '" alt="Código de reclamo"' + claseFormato + '></div><div class="row">' + btnWa + '<a class="button" download="paquete-vie-' + esc(j.package.short_code) + '.png" href="' + j.qr_data_uri + '">Descargar código</a></div>';
      e.target.reset();
      pkgFotoB64 = null;
      alternarVistaPrevia(false);
      pkgResidentId.value = "";
      pkgInput.value = "";
      pkgEsTercero.checked = false;
      pkgEsTercero.dispatchEvent(new Event("change"));
      limpiarGuia();
      guiarA(okBox, true);
      document.getElementById("btn-wa-tercero").addEventListener("click", () => enviarPaseWhatsapp(j.qr_data_uri, texto, "paquete-vie-" + j.package.short_code + ".png"));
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
    numero_guia: normalizarGuia(pkgGuia.value),
    photo_b64: pkgFotoB64,
  })});
  const j = await r.json();
  if (r.ok && j.ok) {
    okBox.innerHTML = '<p class="alert ok">Paquete registrado con código <strong>' + esc(j.package.short_code) + '</strong>. El residente ya lo ve en su app.</p>';
    e.target.reset();
    pkgFotoB64 = null;
    alternarVistaPrevia(false);
    pkgResidentId.value = "";
    pkgInput.value = "";
    limpiarGuia();
    guiarA(okBox, true);
  } else {
    okBox.innerHTML = '<p class="alert error">' + esc(j.detail || "Error registrando el paquete") + '</p>';
    guiarA(okBox, false);
  }
});

// Código corto o de barras (sin puntos) se manda como código; el resto, como
// QR firmado. La cámara, el lector USB y el campo manual entran por aquí.
async function procesarCodigoEntrega(texto) {
  const raw = String(texto || "").trim();
  if (!raw) return "vacio";
  if (consultaPaqueteEnCurso) return "ocupado";
  consultaPaqueteEnCurso = true;
  try {
    return await buscarPaquete(
      esCodigoCortoEscaneado(raw) ? {code: raw.toUpperCase()} : {token: raw}
    );
  } finally {
    consultaPaqueteEnCurso = false;
  }
}

document.getElementById("pkg-scan-form").addEventListener("submit", async e => {
  e.preventDefault();
  const input = pkgCode;
  if (!input) return;
  const raw = input.value.trim();
  if (!raw) return;
  const resultado = await procesarCodigoEntrega(raw);
  // «ocupado» conserva el valor para que el operador no pierda el código; en éxito se limpia.
  if (resultado !== "ocupado" && input.value.trim() === raw) input.value = "";
  if (resultado === "ok" && destinoLector === "entrega") enfocarSiguienteEntrega();
});

// "ok" deja el paquete en pantalla; "terminal" no cambia al reintentar el mismo código;
// "reintentar" conserva la cámara solo para un error de red o un 5xx.
function esFalloTerminal(r) {
  return r.status >= 400 && r.status < 500;  // incluye 400, 404, 410, 422 y 429
}

// Consulta /api/packages/scan sin tocar el DOM: devuelve el estado y el mensaje
// o los datos, para que cada llamador elija dónde pintarlo.
async function consultarPaquete(payload) {
  let r;
  let j;
  try {
    r = await fetch("/api/packages/scan", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)});
  } catch (err) {
    return {estado: "reintentar", mensaje: "Error de conexión"};
  }
  try {
    j = await r.json();
  } catch (err) {
    console.error("respuesta inválida:", r.status, err);
    return {estado: esFalloTerminal(r) ? "terminal" : "reintentar", mensaje: MSG_ESCANER_INVALIDA};
  }
  if (!j || typeof j !== "object" || Array.isArray(j)) {
    console.error("cuerpo no objeto:", r.status, j);
    return {estado: esFalloTerminal(r) ? "terminal" : "reintentar", mensaje: MSG_ESCANER_INVALIDA};
  }
  if (!r.ok || !j.ok) {
    return {estado: esFalloTerminal(r) ? "terminal" : "reintentar", mensaje: mensajeError(j)};
  }
  if (!j.package) {
    return {estado: "reintentar", mensaje: MSG_ESCANER_INVALIDA};
  }
  return {estado: "ok", datos: j};
}

// Pinta el resultado de una consulta en la caja de entrega; devuelve el estado.
function limpiarResultadoHermano(box) {
  const id = box && box.id;
  const otro = id === "pkg-entrega"
    ? document.getElementById("tercero-resultados")
    : (id === "tercero-resultados" ? document.getElementById("pkg-entrega") : null);
  if (!otro) return;
  if (window.Identificacion) Identificacion.destruir(otro);
  otro.replaceChildren();
}

function mostrarConsulta(consulta, box, token) {
  limpiarResultadoHermano(box);
  if (window.Identificacion) Identificacion.destruir(box);
  if (consulta.estado !== "ok") {
    box.innerHTML = '<p class="alert error">' + esc(consulta.mensaje) + '</p>';
    return consulta.estado;
  }
  try {
    if (consulta.datos.package.tercero) {
      renderTercero(consulta.datos.package, box, token);  // reclamo con cédula: la foto ayuda a cotejar
    } else {
      renderPaquete(consulta.datos, box, token);
    }
  } catch (err) {
    console.error("mostrar paquete:", err);
    box.innerHTML = '<p class="alert error">No se pudo mostrar el paquete. Intenta de nuevo.</p>';
    return "reintentar";
  }
  return "ok";
}

async function buscarPaquete(payload) {
  const turno = ++turnoConsultaEntrega;  // la búsqueda por código/QR toma el control de #pkg-entrega
  const box = document.getElementById("pkg-entrega");
  const consulta = await consultarPaquete(payload);
  if (turno !== turnoConsultaEntrega) return "ocupado";
  return mostrarConsulta(consulta, box, payload.token || null);  // el reclamo firmado viaja a la entrega como evidencia
}

// Busca la guía y deja lista la entrega; si falla, ofrece registrarla sin perderla.
async function irAEntregar() {
  if (consultandoEntrega) return;  // un segundo clic no lanza otra consulta
  const guia = escanerAcciones ? String(escanerAcciones.dataset.guia ?? "") : "";  // la guía que muestra el panel
  if (!guia) {
    mostrarOpcionesGuia("");
    return;
  }
  const turno = ++turnoConsultaEntrega;
  const box = document.getElementById("pkg-entrega");
  if (!box) return;
  consultandoEntrega = true;
  try {
    const consulta = await consultarPaquete({guia});
    if (turno !== turnoConsultaEntrega) return;  // otra acción tomó el control mientras esperaba
    if (!escanerAcciones || String(escanerAcciones.dataset.guia ?? "") !== guia) return;  // la guía mostrada ya no es esta
    limpiarMensajeEscaner();  // el aviso anterior solo se retira cuando la respuesta es la vigente
    if (window.Identificacion) Identificacion.destruir(box);
    box.innerHTML = "";  // recién cuando la respuesta es la vigente se toca la caja compartida
    if (consulta.estado === "ok") {
      // La guía no trae el token del reclamo firmado; el paquete de tercero se
      // muestra sin ese sello y la entrega se confirma con cédula.
      if (mostrarConsulta(consulta, box, null) === "ok") {
        activarDestinoLector("entrega", {anunciar: false});
        actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_ENTREGA_REVISAR);
        ocultarOpcionesGuia();  // el panel ya cumplió; la guía sigue en el campo y en el resumen
        enfocarSiguienteEntrega();
      }
      return;
    }
    const texto = consulta.estado === "reintentar" ? consulta.mensaje + ". Pulsa Entregar paquete para intentar de nuevo." : consulta.mensaje;
    mostrarMensajeEscaner(texto, consulta.estado === "terminal");
  } catch (err) {
    console.error("entregar paquete:", err);
    mostrarMensajeEscaner("No se pudo mostrar el paquete. Pulsa Entregar paquete para intentar de nuevo.", false);
  } finally {
    consultandoEntrega = false;
  }
}

// Lleva el foco a la acción siguiente una vez que el resultado ya está en el DOM
function enfocarSiguienteEntrega() {
  const box = document.getElementById("pkg-entrega");
  const resultados = document.getElementById("tercero-resultados");
  const selectores = "[data-id-numero], [data-id-escanear]:not([hidden]), #tercero-cedula, #btn-entregar";
  const activo = resultados && resultados.querySelector(selectores)
    ? resultados
    : box;
  const destino = activo && (
    activo.querySelector("[data-id-numero]")
    || activo.querySelector("[data-id-escanear]:not([hidden])")
    || activo.querySelector("#tercero-cedula")
    || activo.querySelector("#btn-entregar")
  );
  if (!destino) return;
  requestAnimationFrame(() => {
    const activo = document.activeElement;
    if (activo && activo.matches("input, textarea, select")) {
      if (String(activo.value ?? "").trim()) return;  // el operador ya está escribiendo
    }
    irAlResultado(destino);
  });
}

// Cámara dedicada a los QR de paquetes de esta sección
let escanerPkg = null;
let procesandoCamaraPkg = false;
let reintentoCamaraPkg = null;
let tokenFallidoPkg = null;

async function detenerCamaraPkg() {
  clearTimeout(reintentoCamaraPkg);
  reintentoCamaraPkg = null;
  procesandoCamaraPkg = false;
  tokenFallidoPkg = null;
  if (!escanerPkg) return;
  const detector = escanerPkg;
  escanerPkg = null;
  try {
    await cerrarEscaner(detector, {btnDetener: "#btn-detener-camara-pkg", btnAbrir: "#btn-cam-pkg", contenedor: "#reader-pkg"});
  } catch (err) {
    console.error("cerrar escáner:", err);
  }
}

document.getElementById("btn-cam-pkg").addEventListener("click", async () => {
  if (escanerPkg) return;
  const box = document.getElementById("pkg-entrega");
  clearTimeout(reintentoCamaraPkg);
  reintentoCamaraPkg = null;
  procesandoCamaraPkg = false;
  tokenFallidoPkg = null;
  ocultarAvisoCamara();
  try {
    const alEscanear = async text => {
      const token = text.trim();
      if (!escanerPkg || !token || procesandoCamaraPkg || token === tokenFallidoPkg || destinoLector !== "entrega") return;
      const lector = escanerPkg;
      procesandoCamaraPkg = true;
      try {
        await lector.pause(true);
      } catch (err) {
        console.error("pausar cámara:", err);
        procesandoCamaraPkg = false;
        return;
      }
      const resultado = await procesarCodigoEntrega(token);
      if (escanerPkg !== lector || destinoLector !== "entrega") return;  // el visor o el destino cambiaron mientras esperaba
      // Solo un fallo transitorio conserva el visor y vuelve a leer a los 1,5 s.
      if (resultado === "reintentar" || resultado === "ocupado") {
        if (resultado === "ocupado") actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_OCUPADO);
        tokenFallidoPkg = token;
        clearTimeout(reintentoCamaraPkg);
        reintentoCamaraPkg = setTimeout(async () => {
          reintentoCamaraPkg = null;
          if (escanerPkg !== lector) return;
          try { await lector.resume(); } catch (err) { console.error("reanudar cámara:", err); }
          finally { if (escanerPkg === lector) procesandoCamaraPkg = false; }
        }, MS_REINTENTO_CAMARA);
        return;
      }
      escanerPkg = null;
      procesandoCamaraPkg = false;
      tokenFallidoPkg = null;
      // Un acierto o un error terminal cierran el visor.
      await cerrarEscaner(lector, {btnDetener: "#btn-detener-camara-pkg", btnAbrir: "#btn-cam-pkg", contenedor: "#reader-pkg"});
      if (resultado === "ok" && destinoLector === "entrega") enfocarSiguienteEntrega();
    };
    const inicio = await iniciarEscanerAmbos(
      "reader-pkg",
      {fps: 10, qrbox: 250},
      alEscanear,
      (nuevo) => { escanerPkg = nuevo; }
    );
    if (!escanerPkg) return;  // un acierto pudo cerrarla antes de que start() resolviera
    if (inicio.aviso) mostrarAvisoCamara(inicio.aviso);
    activarZoomCamara("#reader-pkg");
    document.getElementById("btn-cam-pkg").disabled = true;
    document.getElementById("btn-cam-pkg").setAttribute("aria-expanded", "true");
    document.getElementById("btn-detener-camara-pkg").classList.remove("hidden");
  } catch (err) {
    const fallido = escanerPkg;
    escanerPkg = null;
    procesandoCamaraPkg = false;
    tokenFallidoPkg = null;
    try {
      await cerrarEscaner(fallido, {btnDetener: "#btn-detener-camara-pkg", btnAbrir: "#btn-cam-pkg", contenedor: "#reader-pkg"});
    } catch (cerrarErr) { console.error("cerrar escáner:", cerrarErr); }
    box.innerHTML = '<p class="alert error">' + esc(mensajeErrorCamara(err)) + ' Digita el código del paquete.</p>';
  }
});

// Detener la cámara con la ✕ de la esquina
document.getElementById("btn-detener-camara-pkg").addEventListener("click", async () => {
  await detenerCamaraPkg();
});

function mostrarMensajeTercero(resultados, texto, clase) {
  const p = document.createElement("p");
  p.className = clase;
  p.textContent = texto;
  resultados.replaceChildren(p);
}

function crearResultadoTercero(p, resultados) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "tercero-resultado";
  const codigo = p.short_code || "Sin código";
  const nombre = p.nombre_tercero || "Sin nombre";
  const destino = p.tower || p.apartment
    ? "Torre " + (p.tower || "?") + " · Apartamento " + (p.apartment || "?")
    : "";
  btn.setAttribute(
    "aria-label",
    "Abrir paquete " + codigo + ", " + nombre + (destino ? ", " + destino : "")
  );
  if (p.photo_data_uri) {
    const img = document.createElement("img");
    img.className = "tercero-resultado-mini";
    img.src = p.photo_data_uri;
    img.alt = "";
    btn.append(img);
  }
  const texto = document.createElement("span");
  texto.className = "tercero-resultado-texto";
  const principal = document.createElement("span");
  principal.className = "tercero-resultado-principal";
  if (p.short_code) {
    const c = document.createElement("strong");
    c.className = "mono tercero-resultado-codigo";
    c.textContent = p.short_code;
    principal.append(c);
  }
  const n = document.createElement("span");
  n.className = "tercero-resultado-nombre";
  n.textContent = nombre;
  principal.append(n);
  texto.append(principal);

  const datos = [];
  if (destino) datos.push(destino);
  if (p.numero_guia) datos.push("Guía: " + p.numero_guia);
  if (p.tercero_celular) datos.push("Celular: " + p.tercero_celular);
  const fecha = formatearFechaHora(p.created_at);
  if (fecha) datos.push("Recibido: " + fecha);
  if (datos.length) {
    const meta = document.createElement("span");
    meta.className = "tercero-resultado-meta";
    meta.textContent = datos.join(" · ");
    texto.append(meta);
  }
  if (p.description) {
    const desc = document.createElement("span");
    desc.className = "tercero-resultado-desc";
    desc.textContent = p.description;
    texto.append(desc);
  }
  btn.append(texto);
  btn.addEventListener("click", () => {
    limpiarResultadoHermano(resultados);
    renderTercero(p, resultados);
    enfocarSiguienteEntrega();
  });
  return btn;
}

let turnoBusquedaTerceros = 0;
document.getElementById("tercero-form").addEventListener("submit", async e => {
  e.preventDefault();
  const turno = ++turnoBusquedaTerceros;
  const q = document.getElementById("tercero-q").value.trim();
  const resultados = document.getElementById("tercero-resultados");
  const buscando = document.getElementById("tercero-buscando");
  if (buscando) buscando.hidden = false;
  let r;
  let j;
  try {
    r = await fetch("/api/packages/terceros?q=" + encodeURIComponent(q));
    j = await r.json().catch(() => ({}));
  } catch (err) {
    if (turno !== turnoBusquedaTerceros) return;
    if (buscando) buscando.hidden = true;
    console.error("buscar paquetes de no registrados:", err);
    mostrarMensajeTercero(resultados, "No se pudo buscar. Revisa la conexión e inténtalo de nuevo.", "alert error");
    return;
  }
  if (turno !== turnoBusquedaTerceros) return;
  if (buscando) buscando.hidden = true;
  if (!r.ok || !j.ok) {
    mostrarMensajeTercero(resultados, j.detail || "Error buscando paquetes de no registrados.", "alert error");
    return;
  }
  const paquetes = (Array.isArray(j.paquetes) ? j.paquetes : []).filter(
    (p) => p && typeof p === "object" && p.uuid
  );
  if (!paquetes.length) {
    mostrarMensajeTercero(
      resultados,
      q ? "Sin paquetes de no registrados que coincidan con la búsqueda." : "No hay paquetes de no registrados en portería.",
      "hint"
    );
    return;
  }
  resultados.replaceChildren();
  const cantidad = document.createElement("p");
  cantidad.className = "hint tercero-cantidad";
  cantidad.setAttribute("role", "status");
  cantidad.setAttribute("aria-live", "polite");
  cantidad.textContent = paquetes.length === 1
    ? "1 paquete encontrado."
    : paquetes.length + " paquetes encontrados.";
  if (j.hay_mas) cantidad.textContent += " Afina la búsqueda si no aparece.";
  resultados.append(cantidad);
  paquetes.forEach(p => resultados.append(crearResultadoTercero(p, resultados)));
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
    const celular = document.getElementById("edit-p-cel").value.trim();
    if (!celular) { alert("El celular del destinatario es obligatorio para enviarle el código por WhatsApp"); return; }
    try {
      const r = await fetch("/api/packages/" + editPkgForm.dataset.uuid + "/editar", {method: "PATCH", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
        nombres: document.getElementById("edit-p-nombres").value.trim(),
        apellidos: document.getElementById("edit-p-apellidos").value.trim(),
        celular,
        tower: document.getElementById("edit-p-torre").value,
        apartment: document.getElementById("edit-p-apto").value,
        numero_guia: document.getElementById("edit-p-guia").value,
        description: document.getElementById("edit-p-desc").value,
      })});
      const j = await r.json().catch(() => ({}));
      if (r.ok && j.ok) {
        const uuid = editPkgForm.dataset.uuid;
        if (uuid) recordarDestino("tr" + selectorAtributo("data-paquete", uuid), "#pendientes");
        prepararPaginaPaquetes(false);
        location.reload();
      } else alert(j.detail || "Error editando el paquete");
    } catch (error) {
      console.error("editar paquete:", error);
      alert("Error de conexión al editar el paquete");
    }
  });
}

// Resolución de disputas a dos partes (lado portería/administración)
document.querySelectorAll("[data-resolver]").forEach(btn => btn.addEventListener("click", async () => {
  const contexto = normalizarContextoConfirmacion(btn.dataset.contexto);
  if (!confirm("¿Confirmas que la disputa quedó resuelta? El residente también debe confirmar la recepción." + contexto)) return;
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
    if (!(r.ok && j.ok)) { alert(j.detail || "No se pudo abrir el código"); return; }
    const p = j.package;
    const texto = "Tienes un paquete en portería (VIE)\n" +
      "Destinatario: " + btn.dataset.nombre + "\n" +
      "Código: " + p.short_code + "\n" +
      TEXTO_RECLAMO_DOCUMENTO;
    const pkgPaseImg = document.getElementById("pkg-pase-img");
    pkgPaseImg.src = j.qr_data_uri;
    aplicarFormatoCodigoImg(pkgPaseImg, j.formato_codigo);
    document.getElementById("pkg-pase-codigo").textContent = p.short_code;
    document.getElementById("pkg-pase-descargar").href = j.qr_data_uri;
    document.getElementById("pkg-pase-descargar").download = "paquete-vie-" + p.short_code + ".png";
    const wa = document.getElementById("pkg-pase-wa");
    wa.onclick = () => enviarPaseWhatsapp(j.qr_data_uri, texto, "paquete-vie-" + p.short_code + ".png");
    pkgPaseCard.classList.remove("hidden");
    irAlResultado(pkgPaseCard);
  }));
}

async function procesarLecturaLectorUsb(texto) {
  const limpio = String(texto || "").trim();
  if (!limpio || procesandoLectorUsb) return;
  // Un lector 2D puede enviar el PDF417/QR de una cédula al campo de identificación enfocado.
  if (window.Identificacion && Identificacion.recibirLectura(limpio)) return;
  procesandoLectorUsb = true;
  try {
    if (destinoLector === "guia") {
      detenerCamaraGuia();
      await detenerCamaraPkg();
      if (destinoLector !== "guia") {
        actualizarEstadoLectorUsb(textoLectorUsbDestino());
        return;
      }
      limpiarGuia();
      actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_PROCESANDO);
      const ok = mostrarOpcionesGuia(limpio, {enfocarAccion: false});
      if (ok) actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_GUIA_PREFIJO + normalizarGuia(limpio) + TEXTO_LECTOR_USB_GUIA_ACCIONES);
      else actualizarEstadoLectorUsb(textoLectorUsbDestino("guia"));
      return;
    }
    detenerCamaraGuia();
    actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_PROCESANDO);
    await detenerCamaraPkg();
    if (destinoLector !== "entrega") {
      actualizarEstadoLectorUsb(textoLectorUsbDestino());
      return;
    }
    const resultado = await procesarCodigoEntrega(limpio);
    if (destinoLector !== "entrega") {
      actualizarEstadoLectorUsb(textoLectorUsbDestino());
      return;
    }
    if (resultado === "ok") {
      if (pkgCode) pkgCode.value = "";
      enfocarSiguienteEntrega();
      actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_LISTO);
    } else if (resultado === "ocupado") {
      if (capturadorLectorUsb && typeof capturadorLectorUsb.reiniciarDedupe === "function") {
        capturadorLectorUsb.reiniciarDedupe();
      }
      actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_OCUPADO);
    } else if (resultado === "terminal") {
      actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_RECHAZADO);
    } else {
      actualizarEstadoLectorUsb(textoLectorUsbDestino("entrega"));
    }
  } catch (err) {
    console.error("procesar lectura USB:", err);
    actualizarEstadoLectorUsb(textoLectorUsbDestino());
  } finally {
    procesandoLectorUsb = false;
  }
}

if (pkgGuia && document.querySelector("[data-destino-lector]")) {
  activarDestinoLector("guia", {anunciar: false});
  actualizarEstadoLectorUsb(textoLectorUsbDestino());
  try {
    const capturador = crearCapturadorLectorUsb(procesarLecturaLectorUsb);
    if (capturador) {
      if (capturadorLectorUsb) capturadorLectorUsb.destruir();
      capturadorLectorUsb = capturador;
      if (esPunteroFino()) pkgGuia.focus({preventScroll: true});
    }
  } catch (err) {
    console.error("iniciar lector USB:", err);
  }
}
