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
const formGuia = document.getElementById("guia-form");
const btnSubmitGuia = formGuia ? formGuia.querySelector('button[type="submit"]') : null;
const resumenGuia = document.getElementById("pkg-guia-resumen");
const resumenGuiaLive = document.getElementById("pkg-guia-resumen-live");
const escanerAcciones = document.getElementById("escaner-acciones");
const escanerGuiaTexto = document.getElementById("escaner-guia-texto");
const escanerMensaje = document.getElementById("escaner-mensaje");
const btnGuiaRegistrarError = document.getElementById("btn-guia-registrar-error");
const MAX_GUIA = pkgGuia.hasAttribute("maxlength") && pkgGuia.maxLength > 0 ? pkgGuia.maxLength : 40;
// Contrato con la plantilla: data-ir debe ser uno de estos valores.
const ACCION_REGISTRAR = "registrar";
const ACCION_ENTREGAR = "entregar";
const MSG_ESCANER_INVALIDA = "Respuesta inválida del servidor";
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
let guiaEscanerQr = null;
let guiaCierreQr = null;
let guiaGeneracion = 0;
let guiaTimer = null;
let guiaIniciando = false;
const indicadorGuia = document.getElementById("indicador-guia");
const indicadorGuiaTexto = document.getElementById("indicador-guia-texto");
const vistaCamaraGuia = document.getElementById("vista-camara-guia");
const TEXTOS_INDICADOR_GUIA = { rojo: "Apunta al código", verde: "Mantén quieto" };
const MOTIVO_LECTOR_OCUPADO = "ocupado";

function escribirEstadoIndicador(estado) {
  if (indicadorGuia && indicadorGuia.dataset.estado !== estado) indicadorGuia.dataset.estado = estado;
  if (vistaCamaraGuia && vistaCamaraGuia.dataset.estado !== estado) vistaCamaraGuia.dataset.estado = estado;
}

function fijarIndicadorGuia(estado) {
  if (!indicadorGuia || (!guiaStream && !guiaEscanerQr)) return;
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
  document.getElementById("btn-cam-guia").disabled = true;
  document.getElementById("btn-cam-guia").setAttribute("aria-expanded", "true");
  document.getElementById("btn-detener-camara-guia").classList.remove("hidden");
  fijarIndicadorGuia("rojo");
}

function detenerCamaraGuia() {
  guiaGeneracion += 1;
  ocultarZoomCamara("#reader-guia");
  ocultarAvisoCamara();
  ocultarIndicadorGuia();
  if (guiaTimer) { clearInterval(guiaTimer); guiaTimer = null; }
  if (guiaLector) {
    try {
      guiaLector.liberar();
    } catch (err) {
      console.error("liberar escáner de guía:", err);
    }
  }
  guiaLector = null;
  const qr = guiaEscanerQr;
  guiaEscanerQr = null;
  const streamGuia = guiaStream;
  if (qr) {
    // El escáner QR de html5-qrcode detiene la cámara y limpia el contenedor.
    // Se guarda la promesa para que un inicio inmediato espere a que termine.
    let cierre = null;
    cierre = cerrarEscaner(qr, {
      btnDetener: "#btn-detener-camara-guia",
      btnAbrir: "#btn-cam-guia",
      contenedor: "#reader-guia",
    }).catch(err => {
      console.error("detener escáner QR de guía:", err);
    }).finally(() => {
      if (streamGuia && typeof streamGuia.getTracks === "function") {
        try {
          streamGuia.getTracks().forEach(track => {
            if (track.readyState !== "ended") track.stop();
          });
        } catch (errorPista) {
          console.error("detener pistas del escáner QR de guía:", errorPista);
        }
      }
      const cont = document.getElementById("reader-guia");
      if (cont) cont.replaceChildren();
      if (guiaCierreQr === cierre) guiaCierreQr = null;
    }).catch(() => {});
    guiaCierreQr = cierre;
  } else if (streamGuia && typeof streamGuia.getTracks === "function") {
    streamGuia.getTracks().forEach(track => track.stop());
  }
  guiaStream = null;
  const cont = document.getElementById("reader-guia");
  if (cont && !qr) cont.innerHTML = "";
  document.getElementById("btn-detener-camara-guia").classList.add("hidden");
  document.getElementById("btn-cam-guia").disabled = false;
  document.getElementById("btn-cam-guia").setAttribute("aria-expanded", "false");
  restaurarAyudaGuia();
}

function ocultarAvisoGuia() {
  const aviso = document.getElementById("pkg-guia-aviso");
  if (!aviso) return;
  aviso.classList.add("hidden");
  aviso.textContent = "";  // que aria-describedby no anuncie un error anterior
}

let modoGuiaActivo = "barras";

function escribirAyudaGuia(modo) {
  const nodo = document.getElementById("pkg-guia-ayuda");
  if (!nodo) return;
  const texto = modo === "qr"
    ? (nodo.dataset.textoAyudaQr || nodo.dataset.textoAyuda || "")
    : (nodo.dataset.textoAyuda || "");
  if (texto) nodo.textContent = texto;
}

function aplicarAyudaGuiaModo(modo) {
  modoGuiaActivo = modo;
  if (vistaCamaraGuia && vistaCamaraGuia.dataset) vistaCamaraGuia.dataset.modoCodigo = modo;
  escribirAyudaGuia(modo);
}

function restaurarAyudaGuia() {
  escribirAyudaGuia(modoGuiaActivo);
}

function errorGuia(nombre, mensaje) {
  const err = new Error(mensaje);
  err.name = nombre;
  return err;
}

function mensajeErrorInicioGuia(err) {
  if (err && err.name === "LectorBarrasError") {
    return "No se pudo activar el lector de códigos. Digita el número de guía.";
  }
  if (err && err.name === "EscanerQrError") {
    return "No se pudo iniciar el escáner QR. Digita el número de guía.";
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
    irAlResultado(pkgGuia);
    pkgGuia.select();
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
  if (box) box.innerHTML = "";  // el resultado anterior era de otra guía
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
  const detalle = String(err);
  if (detalle.includes("NotAllowedError")) return "Chrome bloqueó el permiso de cámara para este sitio.";
  if (detalle.includes("NotFoundError")) return "No se encontró una cámara.";
  if (detalle.includes("NotReadableError")) return "Otra aplicación está usando la cámara.";
  if (detalle.includes("SecurityError")) return "La cámara requiere HTTPS o localhost.";
  if (detalle.includes("OverconstrainedError")) return "La cámara no admite la configuración solicitada.";
  return "No se pudo iniciar la cámara.";
}

async function iniciarCamaraGuia() {
  if (guiaIniciando || guiaStream || guiaEscanerQr) return;
  guiaIniciando = true;
  try {
    // cerrarEscaner ya acota su espera a MS_ESPERA_STOP (1 s) y libera el video;
    // esperar la promesa evita abrir getUserMedia mientras la pista vieja vive.
    if (guiaCierreQr) await guiaCierreQr;
    if (guiaStream || guiaEscanerQr) return;
    await iniciarCamaraGuiaInterna();
  } finally {
    guiaIniciando = false;
  }
}

function iniciarBucleGuia(video, detector) {
  if (guiaTimer) { clearInterval(guiaTimer); guiaTimer = null; }
  if (guiaLector) {
    try { guiaLector.liberar(); } catch (err) { console.error("liberar lector de guías:", err); }
    guiaLector = null;
  }
  const crearLector = window.EscaneoBarras && window.EscaneoBarras.crearLector;
  if (typeof crearLector !== "function") {
    throw errorGuia("LectorBarrasError", "No se pudo cargar el lector de códigos de barras");
  }
  guiaLector = crearLector({video, detector});
  if (!guiaLector || typeof guiaLector.detectar !== "function") {
    throw errorGuia("LectorBarrasError", "El lector de guías no devolvió la interfaz esperada");
  }
  let errorMejoraMostrado = false;
  let errorInesperado = false;
  let erroresConsecutivos = 0;
  let enVuelo = false;
  guiaTimer = setInterval(async () => {
    const lector = guiaLector;
    if (!lector || enVuelo || video.readyState < 2) return;
    enVuelo = true;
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
      }
      return;
    } finally {
      enVuelo = false;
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
    if (resultado.valor) {
      // Si el lector entrega un valor inválido, la cámara sigue abierta y el
      // indicador vuelve a rojo; si se muestra, mostrarOpcionesGuia la detiene.
      if (!mostrarOpcionesGuia(resultado.valor, {desdeCamara: true})) fijarIndicadorGuia("rojo");
    } else if (resultado.ejecutado) {
      // Solo una vuelta de búsqueda con candidato pendiente pinta verde; un
      // error o video-no-listo deja «Apunta al código» junto al aviso.
      const confirmando = resultado.motivo === "sin-lectura" && resultado.confirmando === true;
      fijarIndicadorGuia(confirmando ? "verde" : "rojo");
    } else if (resultado.motivo !== MOTIVO_LECTOR_OCUPADO) {
      // Una vuelta ocupada conserva el estado para no parpadear durante el
      // sostenimiento; una cancelada o inválida vuelve a rojo.
      fijarIndicadorGuia("rojo");
    }
  }, 150);
}

async function iniciarCamaraGuiaConQr(modo) {
  const generacion = guiaGeneracion;
  const detector = modo === "ambos" ? await crearDetectorCodigo(formatosBarrasDetector()) : null;
  if (guiaGeneracion !== generacion) return;
  const alEscanearQr = (texto) => {
    if (!guiaEscanerQr) return;
    if (!mostrarOpcionesGuia(texto, {desdeCamara: true})) fijarIndicadorGuia("rojo");
  };
  let escanerCancelado = null;
  let inicio;
  try {
    inicio = await iniciarEscanerQrAltaResolucion(
      "reader-guia",
      {fps: 10},
      alEscanearQr,
      (nuevo) => {
        if (guiaGeneracion !== generacion) {
          escanerCancelado = nuevo;
          return;
        }
        guiaEscanerQr = nuevo;
      }
    );
  } catch (err) {
    if (escanerCancelado && typeof escanerCancelado.stop === "function") {
      try { await escanerCancelado.stop(); } catch (errorDetener) {
        console.error("detener escáner QR cancelado:", errorDetener);
      }
    }
    throw err;
  }
  if (guiaGeneracion !== generacion) {
    if (escanerCancelado && typeof escanerCancelado.stop === "function") {
      try { await escanerCancelado.stop(); } catch (err) {
        console.error("detener escáner QR cancelado:", err);
      }
    }
    if (guiaEscanerQr) detenerCamaraGuia();
    return;
  }
  if (!guiaEscanerQr) throw errorGuia("EscanerQrError", "No se pudo iniciar el escáner QR de la guía");
  if (inicio.aviso) mostrarAvisoCamara(inicio.aviso);
  const video = document.querySelector("#reader-guia video");
  if (!video) throw errorGuia("EscanerQrError", "El escáner QR de guía no creó su video");
  guiaStream = video.srcObject || null;
  aplicarControlesCamaraDeVideo(video);
  activarZoomCamara("#reader-guia");
  mostrarControlesGuiaActivos();
  if (modo === "ambos") {
    try {
      iniciarBucleGuia(video, detector);
    } catch (err) {
      console.error("bucle de barras en guía:", err);
      mostrarAvisoCamara("No se pudo activar la lectura de códigos de barras; solo se leerán QR.");
    }
  }
}

async function iniciarCamaraGuiaInterna() {
  if (guiaStream || guiaEscanerQr) return;
  ocultarAvisoGuia();
  ocultarAvisoCamara();
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    alert("La cámara requiere HTTPS o localhost. Digita el número de guía.");
    return;
  }
  const modo = typeof leerTipoCodigo === "function" ? leerTipoCodigo() : "barras";
  aplicarAyudaGuiaModo(modo);
  if (modo !== "qr") {
    const crearLector = window.EscaneoBarras && window.EscaneoBarras.crearLector;
    if (typeof crearLector !== "function") {
      alert("No se pudo cargar el lector de códigos de barras. Digita el número de guía.");
      return;
    }
  }
  if (modo !== "barras") {
    try {
      await iniciarCamaraGuiaConQr(modo);
    } catch (err) {
      console.error("cámara de guía:", err);
      detenerCamaraGuia();
      alert(mensajeErrorInicioGuia(err));
    }
    return;
  }
  try {
    const detector = await crearDetectorCodigo(formatosBarrasDetector());
    const inicio = await iniciarConCamaraSeleccionada(
      restricciones => navigator.mediaDevices.getUserMedia({ video: restricciones, audio: false }),
      {width: {ideal: 1920}, height: {ideal: 1080}}
    );
    guiaStream = inicio.resultado;
    if (!guiaStream) throw new Error("No se pudo obtener el stream de la cámara");
    if (inicio.aviso) mostrarAvisoCamara(inicio.aviso);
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
  } catch (err) {
    console.error("cámara de guía:", err);
    detenerCamaraGuia();
    alert(mensajeErrorInicioGuia(err));
  }
}

if (typeof leerTipoCodigo === "function") {
  aplicarAyudaGuiaModo(leerTipoCodigo());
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
  ocultarOpcionesGuia();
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
    if (!celular) { alert("El celular del destinatario es obligatorio para enviarle el QR por WhatsApp"); return; }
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
        "Presenta este QR y tu cédula para reclamarlo.";
      const btnWa = '<button type="button" class="button" id="btn-wa-tercero">Enviar por WhatsApp</button>';
      okBox.innerHTML += '<div class="qr-box"><img src="' + j.qr_data_uri + '" alt="QR de reclamo"></div><div class="row">' + btnWa + '<a class="button" download="paquete-vie-' + esc(j.package.short_code) + '.png" href="' + j.qr_data_uri + '">Descargar QR</a></div>';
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

document.getElementById("pkg-scan-form").addEventListener("submit", async e => {
  e.preventDefault();
  const input = document.getElementById("pkg-code");
  const raw = input.value.trim();
  if (!raw) return;
  // corto (≤8 caracteres, sin puntos) se manda como código; el resto, como QR firmado
  const esCorto = raw.length <= 8 && !raw.includes(".");
  const resultado = await buscarPaquete(esCorto ? {code: raw.toUpperCase()} : {token: raw});
  if (input.value.trim() === raw) input.value = "";  // no borra lo que se escribió mientras esperaba
  if (resultado === "ok") enfocarSiguienteEntrega();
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
function mostrarConsulta(consulta, box, token) {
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
  turnoConsultaEntrega += 1;  // la búsqueda por código/QR toma el control de #pkg-entrega
  const box = document.getElementById("pkg-entrega");
  const consulta = await consultarPaquete(payload);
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
    box.innerHTML = "";  // recién cuando la respuesta es la vigente se toca la caja compartida
    if (consulta.estado === "ok") {
      // La guía no trae el token del reclamo firmado; el paquete de tercero se
      // muestra sin ese sello y la entrega se confirma con cédula.
      if (mostrarConsulta(consulta, box, null) === "ok") {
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
  const destino = box && (box.querySelector("#tercero-cedula") || box.querySelector("#btn-entregar"));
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
      if (!escanerPkg || !token || procesandoCamaraPkg || token === tokenFallidoPkg) return;
      const lector = escanerPkg;
      procesandoCamaraPkg = true;
      try {
        await lector.pause(true);
      } catch (err) {
        console.error("pausar cámara:", err);
        procesandoCamaraPkg = false;
        return;
      }
      const resultado = await buscarPaquete({token});
      if (escanerPkg !== lector) return;  // el operador cerró el visor mientras esperaba
      // Solo un fallo transitorio conserva el visor y vuelve a leer a los 1,5 s.
      if (resultado === "reintentar") {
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
      // Un acierto o un error terminal cierran el visor; solo el acierto mueve el foco.
      await cerrarEscaner(lector, {btnDetener: "#btn-detener-camara-pkg", btnAbrir: "#btn-cam-pkg", contenedor: "#reader-pkg"});
      if (resultado === "ok") enfocarSiguienteEntrega();
    };
    const inicio = await iniciarEscanerSegunModo(
      "reader-pkg",
      {fps: 10, qrbox: 250},
      alEscanear,
      (nuevo) => { escanerPkg = nuevo; }
    );
    if (!escanerPkg) return;  // un acierto pudo cerrarla antes de que start() resolviera
    if (inicio.aviso) mostrarAvisoCamara(inicio.aviso);
    activarZoomCamara("#reader-pkg");
    document.getElementById("btn-cam-pkg").disabled = true;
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
  if (!escanerPkg) return;
  const detector = escanerPkg;
  escanerPkg = null;
  procesandoCamaraPkg = false;
  tokenFallidoPkg = null;
  clearTimeout(reintentoCamaraPkg);
  reintentoCamaraPkg = null;
  try {
    await cerrarEscaner(detector, {btnDetener: "#btn-detener-camara-pkg", btnAbrir: "#btn-cam-pkg", contenedor: "#reader-pkg"});
  } catch (err) {
    console.error("cerrar escáner:", err);
  }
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
    const celular = document.getElementById("edit-p-cel").value.trim();
    if (!celular) { alert("El celular del destinatario es obligatorio para enviarle el QR por WhatsApp"); return; }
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
    wa.onclick = () => enviarPaseWhatsapp(j.qr_data_uri, texto, "paquete-vie-" + p.short_code + ".png");
    pkgPaseCard.classList.remove("hidden");
    irAlResultado(pkgPaseCard);
  }));
}
