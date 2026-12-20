// Común de portería: funciones compartidas por Ingresos y Paquetes.
// Usa resolverElemento, irAlResultado, recordarDestino y selectorAtributo de
// app.js, que base.html carga antes de este archivo en las dos páginas.
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const MSG_RESPUESTA_INVALIDA = "Respuesta inválida del servidor";
const TEXTOS_LECTOR_USB = Object.freeze({
  entrada: "Lector USB predeterminado · Destino: Entrada. Dispara sobre el código; si no responde, usa la cámara o escríbelo.",
  salida: "Lector USB predeterminado · Destino: Salida. Dispara sobre el código; si no responde, usa la cámara o escríbelo.",
  guia: "Destino: Guía del paquete. Dispara el lector sobre la etiqueta o escríbela y pulsa Continuar.",
  entrega: "Destino: Código de entrega. Dispara el lector sobre el código del residente o escríbelo y pulsa Buscar.",
});
const TEXTO_LECTOR_USB_PROCESANDO = "Código recibido. Procesando…";
const TEXTO_LECTOR_USB_LISTO = "Lectura procesada. Puedes escanear el siguiente código.";
const TEXTO_LECTOR_USB_OCUPADO = "Hay una lectura en curso. Espera el resultado.";
const TEXTO_LECTOR_USB_RECHAZADO = "Lectura rechazada. Revisa el mensaje.";
const TEXTO_LECTOR_USB_LARGO = "El código es demasiado largo. Inténtalo de nuevo.";
const TEXTO_LECTOR_USB_GUIA_PREFIJO = "Guía leída: ";
const TEXTO_LECTOR_USB_GUIA_ACCIONES = ". Elige Registrar paquete o Entregar paquete. Para el código de entrega, pulsa Código de entrega.";
const TEXTO_LECTOR_USB_ENTREGA_REVISAR = "Destino: Código de entrega. Revisa el paquete y confirma la entrega.";
const MS_REINTENTO_CAMARA = 1500;

function actualizarEstadoLectorUsb(texto) {
  const estado = document.getElementById("lector-usb-estado");
  if (estado) estado.textContent = texto;
}

function crearCapturadorLectorUsb(alEscanear) {
  if (!window.LectorUSB || typeof window.LectorUSB.crearCapturador !== "function") return null;
  return window.LectorUSB.crearCapturador({
    alEscanear,
    alActividad: info => {
      if (info && info.tipo === "overflow") actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_LARGO);
    },
  });
}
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

// --- Configuración de cámara ---
// La preferencia es del dispositivo/navegador, no de la cuenta. Se guarda solo
// el deviceId; nunca se envían nombres de dispositivos al servidor.
const CLAVE_CAMARA_PORTERIA = "vie_camara_id";
const AVISO_CAMARA_AUTOMATICA = "La cámara guardada no está disponible. Se usó la cámara automática.";
const ETIQUETA_CAMARA_AUTOMATICA = "Automática (la que elija el navegador)";
let generacionCamaras = 0;
let ultimoDisparadorCamara = null;

function leerCamaraGuardada() {
  try {
    return localStorage.getItem(CLAVE_CAMARA_PORTERIA) || "";
  } catch (err) {
    console.error("leer preferencia de cámara:", err);
    return "";
  }
}

function guardarCamaraSeleccionada(deviceId) {
  try {
    if (deviceId) localStorage.setItem(CLAVE_CAMARA_PORTERIA, String(deviceId));
    else localStorage.removeItem(CLAVE_CAMARA_PORTERIA);
    return true;
  } catch (err) {
    console.error("guardar preferencia de cámara:", err);
    return false;
  }
}

// La restauración experimental con IA es también una preferencia del
// dispositivo/navegador: comparte la clave con restauracion_barras.js.
const CLAVE_RESTAURACION_IA = "vie_restauracion_ia";
const RUTA_MODULO_RESTAURACION = "/static/js/restauracion_barras.js";
const TEXTO_SCRIPT_NO_DISPONIBLE = "El script no quedó disponible";
const MENSAJE_SCRIPT_NO_CARGADO = "No se pudo cargar el script";
const MENSAJE_SCRIPT_TIEMPO_AGOTADO = "Tiempo de espera agotado al cargar el script";
let promesaRestauracionBarras = null;
let falloRestauracion = false;
let textoRestauracionDesactivada = "";
const estadoInicialRestauracion = document.getElementById("estado-restauracion");
if (estadoInicialRestauracion) textoRestauracionDesactivada = estadoInicialRestauracion.textContent.trim();

function apiRestauracionBarras() {
  const api = window.RestauracionBarras;
  if (!api) return null;
  const tieneLectura = typeof api.restauracionIaActiva === "function";
  const tieneGuardado = typeof api.guardarRestauracionIa === "function";
  const tieneClave = typeof api.CLAVE_RESTAURACION_IA === "string";
  const tieneTexto = typeof api.TEXTO_RESTAURACION_DESACTIVADA === "string";
  const tieneLiberacion = typeof api.liberarModelosCargados === "function";
  return tieneLectura && tieneGuardado && tieneClave && tieneTexto && tieneLiberacion ? api : null;
}

function claveRestauracionIa() {
  const api = apiRestauracionBarras();
  return api ? api.CLAVE_RESTAURACION_IA : CLAVE_RESTAURACION_IA;
}

function preferenciaRestauracionIaActiva() {
  const api = apiRestauracionBarras();
  if (api) return Boolean(api.restauracionIaActiva());
  try {
    return localStorage.getItem(claveRestauracionIa()) === "1";
  } catch (err) {
    return false;
  }
}

// La librería de restauración pesa y está apagada por defecto: solo se descarga
// al abrir la cámara con la preferencia activa o al abrir la configuración.
const MS_CARGA_SCRIPT = 10000;

function urlModuloRestauracionValida(url) {
  if (!url || typeof url !== "string") return "";
  try {
    const destino = new URL(url, window.location.origin);
    if (destino.origin !== window.location.origin) return "";
    if (destino.pathname !== RUTA_MODULO_RESTAURACION) return "";
    return destino.pathname + destino.search;
  } catch (err) {
    return "";
  }
}

function cargarScript(url, { integrity = "", crossOrigin = "", validar = null, errorInvalido = TEXTO_SCRIPT_NO_DISPONIBLE } = {}) {
  return new Promise((resolver, rechazar) => {
    const script = document.createElement("script");
    let terminado = false;
    let temporizador = null;
    const limpiar = () => {
      clearTimeout(temporizador);
      script.onload = null;
      script.onerror = null;
    };
    const fallar = (mensaje) => {
      if (terminado) return;
      terminado = true;
      limpiar();
      script.remove();
      rechazar(new Error(mensaje));
    };
    script.src = url;
    if (integrity) script.integrity = integrity;
    if (crossOrigin) script.crossOrigin = crossOrigin;
    script.onload = () => {
      if (terminado) return;
      if (validar && !validar()) {
        fallar(errorInvalido);
        return;
      }
      terminado = true;
      limpiar();
      script.remove();
      resolver();
    };
    script.onerror = () => {
      console.warn("No se pudo cargar script", url);
      fallar(MENSAJE_SCRIPT_NO_CARGADO);
    };
    temporizador = setTimeout(() => {
      console.warn("Tiempo de espera agotado al cargar script", url);
      fallar(MENSAJE_SCRIPT_TIEMPO_AGOTADO);
    }, MS_CARGA_SCRIPT);
    document.head.appendChild(script);
  });
}

function cargarRestauracionBarras() {
  const api = apiRestauracionBarras();
  if (api) return Promise.resolve(api);
  if (promesaRestauracionBarras) return promesaRestauracionBarras;
  const estado = document.getElementById("estado-restauracion");
  const url = urlModuloRestauracionValida(estado ? estado.dataset.moduloRestauracion : "");
  if (!url) {
    falloRestauracion = true;
    promesaRestauracionBarras = null;
    actualizarEstadoRestauracion();
    return Promise.reject(new Error("URL del módulo de restauración no válida"));
  }
  promesaRestauracionBarras = cargarScript(url, {
    validar: () => Boolean(apiRestauracionBarras()),
    errorInvalido: "El módulo de restauración no quedó disponible",
  }).then(() => {
    falloRestauracion = false;
    return apiRestauracionBarras();
  }).catch((err) => {
    promesaRestauracionBarras = null;
    falloRestauracion = true;
    actualizarEstadoRestauracion();
    throw err;
  });
  return promesaRestauracionBarras;
}

const TEXTO_GUARDAR_SOLO_RESTAURACION = " Puedes guardar solo la preferencia de restauración.";
const TEXTO_RESTAURACION_NO_DISPONIBLE = "No se pudo cargar el módulo de restauración; el lector usa solo procesamiento de imágenes.";

async function cargarRestauracionBarrasSiActiva() {
  if (!preferenciaRestauracionIaActiva()) return "";
  try {
    await cargarRestauracionBarras();
    actualizarEstadoRestauracion();
    return "";
  } catch (err) {
    console.error("cargar restauración:", err);
    actualizarEstadoRestauracion();
    return TEXTO_RESTAURACION_NO_DISPONIBLE;
  }
}

function estadoRestauracionIa() {
  const api = apiRestauracionBarras();
  return { api, activa: preferenciaRestauracionIaActiva() };
}

function guardarPreferenciaRestauracionIa(activa) {
  const api = apiRestauracionBarras();
  if (!api) {
    console.error("guardar preferencia de restauración: módulo no disponible");
    return false;
  }
  const escrito = api.guardarRestauracionIa(activa);
  if (!escrito) return false;
  if (!activa && typeof api.liberarModelosCargados === "function") api.liberarModelosCargados();
  actualizarEstadoRestauracion();
  return true;
}

function actualizarEstadoRestauracion() {
  const estado = document.getElementById("estado-restauracion");
  if (!estado) return;
  const api = apiRestauracionBarras();
  const activa = preferenciaRestauracionIaActiva();
  if (api) falloRestauracion = false;
  if (falloRestauracion && activa) {
    estado.hidden = false;
    estado.textContent = TEXTO_RESTAURACION_NO_DISPONIBLE;
    return;
  }
  estado.hidden = activa;
  if (activa) return;
  estado.textContent = api ? api.TEXTO_RESTAURACION_DESACTIVADA : textoRestauracionDesactivada;
}

function sincronizarConfigRestauracion() {
  const checkbox = document.getElementById("config-camara-restauracion-ia");
  if (!checkbox) return;
  const { api, activa } = estadoRestauracionIa();
  checkbox.disabled = !api;
  checkbox.checked = activa;
  delete checkbox.dataset.editado;
}

const RESOLUCION_IDEAL_CAMARA = Object.freeze({
  width: { ideal: 1920 },
  height: { ideal: 1080 },
});
const INTERVALO_LECTURA_MS = 150;
const DEDUPE_LECTURA_MS = 1500;
const TIEMPO_MAX_DETECTAR_MS = 2000;
const AVISO_BARRAS_PARCIAL = "No se pudo activar la lectura de códigos de barras; solo se leerán QR.";

function formatosBarrasDetector() {
  const utilidades = window.EscaneoBarras && window.EscaneoBarras.utilidades;
  return utilidades && Array.isArray(utilidades.formatosBarras)
    ? utilidades.formatosBarras.slice()
    : [];
}

// Semáforo de foco/calidad compartido por todos los visores de cámara.
// Mide la imagen del marco con el lector propio (EscaneoBarras) y no depende
// de que ya haya una lectura decodificada.
const TEXTOS_INDICADOR_CAMARA = Object.freeze({
  rojo: "Apunta al código",
  amarillo: "Sostén, acerca o aleja",
  verde: "Mantén quieto",
});

function elementosIndicadorCamara(visor) {
  const raiz = resolverElemento(visor);
  const vista = raiz && typeof raiz.closest === "function"
    ? raiz.closest(".camara-vista")
    : null;
  if (!vista) return null;
  return {
    vista,
    indicador: vista.querySelector("[data-indicador-camara]"),
    texto: vista.querySelector("[data-indicador-texto]"),
  };
}

function escribirEstadoIndicadorCamara(visor, estado) {
  const elementos = elementosIndicadorCamara(visor);
  if (!elementos) return;
  if (elementos.vista.dataset.estado !== estado) elementos.vista.dataset.estado = estado;
  if (elementos.indicador && elementos.indicador.dataset.estado !== estado) {
    elementos.indicador.dataset.estado = estado;
  }
}

function estadoIndicadorCamara(resultado) {
  if (!resultado || !resultado.ejecutado || resultado.error || resultado.motivo === "error") return "rojo";
  if (resultado.valor) return "rojo";
  const foco = resultado.estadoFoco;
  return Object.prototype.hasOwnProperty.call(TEXTOS_INDICADOR_CAMARA, foco) ? foco : "rojo";
}

function fijarIndicadorCamara(visor, estado) {
  const elementos = elementosIndicadorCamara(visor);
  if (!elementos) return;
  const valido = Object.prototype.hasOwnProperty.call(TEXTOS_INDICADOR_CAMARA, estado) ? estado : "rojo";
  escribirEstadoIndicadorCamara(elementos.vista, valido);
  if (elementos.indicador && elementos.indicador.classList.contains("hidden")) {
    elementos.indicador.classList.remove("hidden");
  }
  const texto = TEXTOS_INDICADOR_CAMARA[valido];
  if (elementos.texto && elementos.texto.textContent !== texto) elementos.texto.textContent = texto;
}

function ocultarIndicadorCamara(visor) {
  const elementos = elementosIndicadorCamara(visor);
  if (!elementos) return;
  if (elementos.indicador) elementos.indicador.classList.add("hidden");
  escribirEstadoIndicadorCamara(elementos.vista, "inactivo");
  if (elementos.texto) elementos.texto.textContent = "";
}

function actualizarIndicadorCamaraResultado(visor, resultado) {
  if (!visor || !resultado || resultado.motivo === "ocupado") return;
  fijarIndicadorCamara(visor, estadoIndicadorCamara(resultado));
}

function validadorTextoLibre() {
  const utilidades = window.EscaneoBarras && window.EscaneoBarras.utilidades;
  return utilidades && typeof utilidades.textoLibreValido === "function"
    ? utilidades.textoLibreValido
    : null;
}

async function soportaQrNativo() {
  if (typeof BarcodeDetector !== "function") return false;
  try {
    const formatos = await BarcodeDetector.getSupportedFormats();
    return Array.isArray(formatos) && formatos.includes("qr_code");
  } catch (err) {
    console.error("formatos de BarcodeDetector:", err);
    return false;
  }
}

// El código corto generado tiene 6 caracteres; el código de barras añade
// `-timestamp` base36. Un token firmado siempre lleva puntos y se envía como
// `token`.
function esCodigoCortoEscaneado(texto) {
  const valor = String(texto || "").trim();
  if (valor.includes(".") || valor.length > 26) return false;
  return /^[A-Za-z0-9]{4,12}(?:-[0-9A-Za-z]{1,12})?$/.test(valor);
}

function videoDeContenedor(contenedorId) {
  const cont = document.getElementById(contenedorId);
  return cont ? cont.querySelector("video") : null;
}

// Aplica enfoque, exposición y balance de blancos continuos cuando la pista
// los expone; una cámara que no los trae sigue funcionando igual.
function aplicarControlesCamara(pista) {
  if (!pista || typeof pista.getCapabilities !== "function" || typeof pista.applyConstraints !== "function") return;
  let capacidades;
  try {
    capacidades = pista.getCapabilities();
  } catch (err) {
    console.debug("capacidades de cámara:", err);
    return;
  }
  const modosContinuos = [];
  for (const [clave, valor] of [
    ["focusMode", "continuous"],
    ["exposureMode", "continuous"],
    ["whiteBalanceMode", "continuous"],
  ]) {
    const modos = capacidades && capacidades[clave];
    if (Array.isArray(modos) && modos.includes(valor)) modosContinuos.push([clave, valor]);
  }
  if (!modosContinuos.length) return;
  (async () => {
    for (const [clave, valor] of modosContinuos) {
      try {
        await pista.applyConstraints({ advanced: [{ [clave]: valor }] });
      } catch (err) {
        console.warn("control de cámara no aplicado:", clave, err);
      }
    }
  })();
}

function aplicarControlesCamaraDeVideo(video) {
  if (!video || !video.srcObject || typeof video.srcObject.getVideoTracks !== "function") return;
  aplicarControlesCamara(video.srcObject.getVideoTracks()[0] ?? null);
}

async function crearDetectorCodigo(formatos) {
  if (typeof BarcodeDetector !== "function") return null;
  try {
    const soportados = await BarcodeDetector.getSupportedFormats();
    const filtrados = formatos.filter((formato) => soportados.includes(formato));
    if (!filtrados.length) return null;
    return new BarcodeDetector({ formats: filtrados });
  } catch (err) {
    console.error("detector de códigos de barras:", err);
    return null;
  }
}

// Bucle compartido por los tres visores: lee sobre el <video> que ya está
// reproduciendo la cámara, mide el foco en cada vuelta y actualiza el mismo
// semáforo cuando se le pasa el visor.
function crearBucleLectorBarras(video, opciones = {}) {
  if (!window.EscaneoBarras || typeof window.EscaneoBarras.crearLector !== "function") {
    throw new Error("No se cargó el lector de códigos de barras");
  }
  const {
    detector = null,
    validarTexto = null,
    alResultado = null,
    alValor = null,
    alError = null,
    intervalo = INTERVALO_LECTURA_MS,
    visor = null,
  } = opciones;
  const lector = window.EscaneoBarras.crearLector({ video, detector, validarTexto });
  let pausado = false;
  let detenido = false;
  let enVuelo = false;
  let deteccionPendiente = null;
  let timer = null;
  let ultimoValor = null;
  let ultimoValorMs = 0;
  function notificarError(err) {
    if (typeof alError !== "function") return;
    try {
      alError(err);
    } catch (callbackErr) {
      console.error("error del lector de barras:", callbackErr);
    }
  }
  function detectarConLimite() {
    let temporizador = null;
    const promesa = Promise.resolve().then(() => lector.detectar());
    deteccionPendiente = promesa;
    promesa.finally(() => { if (deteccionPendiente === promesa) deteccionPendiente = null; }).catch(() => {});
    return Promise.race([
      promesa,
      new Promise((_, rechazar) => {
        temporizador = setTimeout(
          () => {
            if (deteccionPendiente === promesa) deteccionPendiente = null;
            rechazar(new Error("Tiempo de espera agotado en el lector de barras"));
          },
          TIEMPO_MAX_DETECTAR_MS
        );
      }),
    ]).finally(() => clearTimeout(temporizador));
  }
  async function ejecutarTick() {
    timer = null;
    if (detenido) return;
    const oculto = typeof document !== "undefined" && document.hidden;
    if (!pausado && !enVuelo && !deteccionPendiente && !oculto && !(typeof video.readyState === "number" && video.readyState < 2)) {
      enVuelo = true;
      let resultado = null;
      try {
        resultado = await detectarConLimite();
      } catch (err) {
        console.error("lector de códigos de barras:", err);
        notificarError(err);
      } finally {
        enVuelo = false;
      }
      // La pausa pudo ocurrir durante la espera (por ejemplo, al procesar otro
      // código o al leer un QR en paralelo): no entregar una lectura tardía.
      if (!detenido && !pausado && resultado) {
        if (alResultado) {
          try {
            alResultado(resultado);
          } catch (err) {
            console.error("resultado del lector de barras:", err);
          }
        }
        let valorAtendido = false;
        if (resultado.valor && alValor && !pausado && !detenido) {
          const texto = String(resultado.valor);
          const ahora = Date.now();
          const repetido = texto === ultimoValor && ahora - ultimoValorMs < DEDUPE_LECTURA_MS;
          if (!repetido) {
            ultimoValor = texto;
            ultimoValorMs = ahora;
            try {
              const retorno = alValor(texto);
              valorAtendido = Boolean(retorno);
              if (retorno && typeof retorno.then === "function") {
                retorno.catch(err => console.error("procesar lectura de barras:", err));
              }
            } catch (err) {
              console.error("procesar lectura de barras:", err);
            }
          } else {
            valorAtendido = true;
          }
        }
        if (visor && !detenido && !pausado && !valorAtendido) {
          actualizarIndicadorCamaraResultado(visor, resultado);
        }
      }
    }
    if (!detenido) timer = setTimeout(ejecutarTick, intervalo);
  }
  return {
    lector,
    iniciar() {
      if (!timer && !detenido) timer = setTimeout(ejecutarTick, intervalo);
    },
    pausar() {
      pausado = true;
    },
    reanudar() {
      pausado = false;
    },
    detener() {
      if (detenido) return;
      detenido = true;
      if (timer) {
        clearTimeout(timer);
        timer = null;
      }
      try {
        lector.liberar();
      } catch (err) {
        console.error("liberar lector de barras:", err);
      }
    },
    get detenido() {
      return detenido;
    },
  };
}

function restriccionesVideoCamara(opciones = {}, usarAutomatica = false, idCamara = null) {
  const id = usarAutomatica ? "" : (idCamara === null ? leerCamaraGuardada() : idCamara);
  if (id) return { ...opciones, deviceId: { exact: id } };
  return { ...opciones, facingMode: "environment" };
}

function esErrorCamaraNoDisponible(err) {
  const nombre = err && err.name ? String(err.name) : "";
  const texto = String(err && err.message ? err.message : err || "");
  return nombre === "OverconstrainedError"
    || nombre === "NotFoundError"
    || texto.includes("OverconstrainedError")
    || texto.includes("NotFoundError");
}

async function iniciarConCamaraSeleccionada(iniciar, opciones = {}) {
  const id = leerCamaraGuardada();
  try {
    return { resultado: await iniciar(restriccionesVideoCamara(opciones, false, id)), aviso: "" };
  } catch (err) {
    if (!id || !esErrorCamaraNoDisponible(err)) throw err;
    console.warn("cámara seleccionada no disponible; se usa la automática:", err);
    return {
      resultado: await iniciar(restriccionesVideoCamara(opciones, true, id)),
      aviso: AVISO_CAMARA_AUTOMATICA,
    };
  }
}

function limpiarEscanerQr(escaner) {
  if (!escaner) return;
  try {
    escaner.clear();
  } catch (limpiarErr) {
    console.error("limpiar escáner fallido:", limpiarErr);
  }
}

const HTML5_QRCODE_URL = "https://cdn.jsdelivr.net/npm/html5-qrcode@2.3.8/html5-qrcode.min.js";
const HTML5_QRCODE_INTEGRITY = "sha384-c9d8RFSL+u3exBOJ4Yp3HUJXS4znl9f+z66d1y54ig+ea249SpqR+w1wyvXz/lk+";
let promesaHtml5Qrcode = null;

// La librería QR pesa más que el resto de la página: se descarga al abrir la
// cámara, no al cargar portería. Un fallo de red deja reintentar en el próximo clic.
function cargarHtml5Qrcode() {
  if (typeof Html5Qrcode === "function") return Promise.resolve();
  if (promesaHtml5Qrcode) return promesaHtml5Qrcode;
  promesaHtml5Qrcode = cargarScript(HTML5_QRCODE_URL, {
    integrity: HTML5_QRCODE_INTEGRITY,
    crossOrigin: "anonymous",
    validar: () => typeof Html5Qrcode === "function",
    errorInvalido: "El lector QR no quedó disponible",
  }).catch((err) => {
    promesaHtml5Qrcode = null;
    console.error("cargar lector QR:", err);
    const error = new Error("No se pudo cargar el lector QR");
    error.name = "LectorQrError";
    throw error;
  });
  return promesaHtml5Qrcode;
}

async function iniciarEscanerQrAltaResolucion(contenedorId, configuracion, alEscanear, asignarEscaner) {
  await cargarHtml5Qrcode();
  const id = leerCamaraGuardada();
  const crear = () => new Html5Qrcode(contenedorId);
  const iniciar = async (usarAutomatica) => {
    const restricciones = restriccionesVideoCamara(RESOLUCION_IDEAL_CAMARA, usarAutomatica, id);
    const escaner = crear();
    try {
      // html5-qrcode exige un primer argumento verdadero, pero solo admite un
      // `createVideoConstraints` de una clave; `videoConstraints` lleva a la vez
      // la cámara elegida y la resolución ideal.
      await escaner.start(restricciones, { ...configuracion, videoConstraints: restricciones }, alEscanear);
      return escaner;
    } catch (err) {
      limpiarEscanerQr(escaner);
      throw err;
    }
  };
  try {
    const escaner = await iniciar(false);
    asignarEscaner(escaner);
    aplicarControlesCamaraDeVideo(videoDeContenedor(contenedorId));
    return { escaner, aviso: "" };
  } catch (err) {
    if (!id || !esErrorCamaraNoDisponible(err)) {
      asignarEscaner(null);
      throw err;
    }
    console.warn("cámara seleccionada no disponible; se usa la automática:", err);
    try {
      const escaner = await iniciar(true);
      asignarEscaner(escaner);
      aplicarControlesCamaraDeVideo(videoDeContenedor(contenedorId));
      return { escaner, aviso: AVISO_CAMARA_AUTOMATICA };
    } catch (err2) {
      asignarEscaner(null);
      throw err2;
    }
  }
}

// Visor de cámara compartido por /guarda y /guarda/paquetes.
// - Si BarcodeDetector soporta QR, la cámara se abre directo y el lector
//   propio (EscaneoBarras) procesa la imagen y mide el foco de todo el cuadro
//   (QR y códigos de barras), igual que el visor de guías.
// - Si no hay QR nativo, html5-qrcode es dueño de la cámara para QR y el
//   mismo lector procesa códigos de barras y el semáforo sobre el <video>.
// Rechaza si la cámara o el lector no arrancan (los llamadores muestran el
// error); un fallo de restauración no bloquea: viaja en el aviso.
async function iniciarEscanerAmbos(contenedorId, configuracion, alEscanear, asignarEscaner, opciones = {}) {
  const {
    visor = "#" + contenedorId,
    validarTexto = validadorTextoLibre(),
    alResultado = null,
    alError = null,
    qrRequerido = true,
  } = opciones;
  let qr = null;
  let bucle = null;
  let streamDirecto = null;
  let detenido = false;
  let pausaPendiente = false;
  let ultimaLectura = null;
  let ultimaLecturaMs = 0;
  function entregarLectura(texto) {
    if (detenido || pausaPendiente) return false;
    const limpio = String(texto || "").trim();
    if (!limpio) return false;
    const ahora = Date.now();
    if (limpio === ultimaLectura && ahora - ultimaLecturaMs < DEDUPE_LECTURA_MS) return true;
    ultimaLectura = limpio;
    ultimaLecturaMs = ahora;
    return alEscanear(limpio);
  }
  async function cerrarQrActivo() {
    const actual = qr;
    qr = null;
    if (!actual || typeof actual.stop !== "function") return;
    try {
      await actual.stop();
    } catch (err) {
      console.error("detener escáner QR:", err);
    }
  }
  function detenerStreamDirecto() {
    const stream = streamDirecto;
    streamDirecto = null;
    if (!stream) return;
    try {
      if (typeof stream.getTracks === "function") {
        stream.getTracks().forEach(track => track.stop());
      }
    } catch (err) {
      console.error("detener cámara directa:", err);
    }
    const cont = document.getElementById(contenedorId);
    const video = cont ? cont.querySelector("video") : null;
    if (video && video.srcObject === stream) {
      try { video.pause(); } catch (err) { /* el video pudo ser reemplazado */ }
      video.srcObject = null;
    }
  }
  const lector = {
    async pause(pausarVideo = true) {
      pausaPendiente = true;
      if (bucle) bucle.pausar();
      if (qr && typeof qr.pause === "function") return qr.pause(pausarVideo);
    },
    async resume() {
      pausaPendiente = false;
      if (qr && typeof qr.resume === "function") await qr.resume();
      if (bucle) bucle.reanudar();
    },
    async stop() {
      if (detenido) return;
      detenido = true;
      ocultarIndicadorCamara(visor);
      if (bucle) {
        bucle.detener();
        bucle = null;
      }
      detenerStreamDirecto();
      await cerrarQrActivo();
    },
    clear() {
      ocultarIndicadorCamara(visor);
      if (qr && typeof qr.clear === "function") qr.clear();
      else {
        const cont = document.getElementById(contenedorId);
        if (cont) cont.replaceChildren();
      }
    },
  };
  let aviso = "";
  asignarEscaner(lector);
  const promesaRestauracion = cargarRestauracionBarrasSiActiva();
  try {
    const qrNativo = await soportaQrNativo();
    if (detenido) {
      asignarEscaner(null);
      return { escaner: null, aviso: "" };
    }
    if (qrNativo || !qrRequerido) {
      if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") {
        throw new Error("La cámara requiere HTTPS o localhost");
      }
      const inicio = await iniciarConCamaraSeleccionada(
        restricciones => navigator.mediaDevices.getUserMedia({ video: restricciones, audio: false }),
        RESOLUCION_IDEAL_CAMARA
      );
      streamDirecto = inicio.resultado;
      if (!streamDirecto) throw new Error("No se pudo obtener el stream de la cámara");
      const streamInicial = streamDirecto;
      if (detenido) {
        detenerStreamDirecto();
        asignarEscaner(null);
        return { escaner: null, aviso: "" };
      }
      const video = document.createElement("video");
      video.playsInline = true;
      video.muted = true;
      video.srcObject = streamDirecto;
      const cont = document.getElementById(contenedorId);
      if (!cont) throw new Error("No se encontró el visor de cámara");
      cont.replaceChildren(video);
      await video.play();
      if (detenido || streamDirecto !== streamInicial || !video.isConnected) {
        if (streamDirecto === streamInicial) detenerStreamDirecto();
        if (detenido) asignarEscaner(null);
        return { escaner: detenido ? null : lector, aviso };
      }
      aplicarControlesCamaraDeVideo(video);
      activarZoomCamara(visor);
      fijarIndicadorCamara(visor, "rojo");
      const detector = await crearDetectorCodigo([...formatosBarrasDetector(), "qr_code"]);
      if (detenido) {
        detenerStreamDirecto();
        asignarEscaner(null);
        return { escaner: null, aviso: "" };
      }
      bucle = crearBucleLectorBarras(video, {
        detector,
        validarTexto,
        alResultado,
        alError,
        visor,
        alValor: (texto) => entregarLectura(texto),
      });
      if (pausaPendiente) bucle.pausar();
      bucle.iniciar();
      const avisoRestauracion = await promesaRestauracion;
      if (detenido) {
        detenerStreamDirecto();
        bucle.detener();
        bucle = null;
        asignarEscaner(null);
        return { escaner: null, aviso: "" };
      }
      aviso = [inicio.aviso, avisoRestauracion].filter(Boolean).join(" ");
      return { escaner: lector, aviso };
    }
    const [avisoRestauracion] = await Promise.all([
      promesaRestauracion,
      cargarHtml5Qrcode(),
    ]);
    if (detenido) {
      asignarEscaner(null);
      await cerrarQrActivo();
      return { escaner: null, aviso: "" };
    }
    const inicio = await iniciarEscanerQrAltaResolucion(
      contenedorId,
      configuracion,
      (texto) => entregarLectura(texto),
      (nuevo) => {
        if (detenido) {
          if (nuevo && typeof nuevo.stop === "function") {
            Promise.resolve(nuevo.stop()).catch(() => {});
          }
          return;
        }
        qr = nuevo;
      },
    );
    aviso = [avisoRestauracion, inicio.aviso].filter(Boolean).join(" ");
    if (detenido) {
      asignarEscaner(null);
      await cerrarQrActivo();
      return { escaner: null, aviso: "" };
    }
    const video = videoDeContenedor(contenedorId);
    if (video && window.EscaneoBarras) {
      try {
        aplicarControlesCamaraDeVideo(video);
        activarZoomCamara(visor);
        fijarIndicadorCamara(visor, "rojo");
        const detector = await crearDetectorCodigo([...formatosBarrasDetector(), "qr_code"]);
        if (detenido) {
          asignarEscaner(null);
          await cerrarQrActivo();
          return { escaner: null, aviso: "" };
        }
        bucle = crearBucleLectorBarras(video, {
          detector,
          validarTexto,
          alResultado,
          alError,
          visor,
          alValor: (texto) => entregarLectura(texto),
        });
        if (detenido) {
          asignarEscaner(null);
          bucle.detener();
          bucle = null;
          await cerrarQrActivo();
          return { escaner: null, aviso: "" };
        }
        if (pausaPendiente) bucle.pausar();
        bucle.iniciar();
      } catch (err) {
        bucle = null;
        console.error("lector de barras en visor:", err);
        aviso = AVISO_BARRAS_PARCIAL;
      }
    } else if (window.EscaneoBarras) {
      aviso = AVISO_BARRAS_PARCIAL;
    }
    return { escaner: lector, aviso };
  } catch (err) {
    // Si el visor se cerró mientras el arranque estaba en curso, no dejar la
    // cámara ni el lector fantasma registrados en el llamador.
    asignarEscaner(null);
    await cerrarQrActivo();
    detenerStreamDirecto();
    const cont = document.getElementById(contenedorId);
    if (cont) cont.replaceChildren();
    ocultarIndicadorCamara(visor);
    throw err;
  }
}

function ocultarAvisoCamara() {
  const aviso = document.getElementById("aviso-camara");
  if (!aviso) return;
  aviso.textContent = "";
  aviso.hidden = true;
}

function mostrarAvisoCamara(texto) {
  const aviso = document.getElementById("aviso-camara");
  if (!aviso || !texto) return;
  aviso.textContent = texto;
  aviso.hidden = false;
}

function estadoConfigCamara(texto) {
  const estado = document.getElementById("config-camara-estado");
  if (estado) estado.textContent = texto;
}

function avisoConfigCamara(texto, esError = false) {
  const aviso = document.getElementById("config-camara-aviso");
  if (!aviso) return;
  aviso.textContent = texto || "";
  aviso.hidden = !texto;
  aviso.classList.toggle("error", Boolean(texto && esError));
  aviso.classList.toggle("alerta", Boolean(texto && !esError));
}

function agregarOpcionCamara(select, valor, texto) {
  const opcion = document.createElement("option");
  opcion.value = valor;
  opcion.textContent = texto;
  select.appendChild(opcion);
}

function pintarListaCamaras(camaras) {
  const select = document.getElementById("config-camara-select");
  if (!select) return { hayDispositivos: false, hayEtiquetasVacias: false };
  select.replaceChildren();
  agregarOpcionCamara(select, "", ETIQUETA_CAMARA_AUTOMATICA);
  const guardada = leerCamaraGuardada();
  let encontrada = !guardada;
  let hayEtiquetasVacias = false;
  camaras.forEach((camara, indice) => {
    if (!camara.deviceId) return;
    if (!camara.label) hayEtiquetasVacias = true;
    agregarOpcionCamara(select, camara.deviceId, camara.label || `Cámara ${indice + 1}`);
    if (camara.deviceId === guardada) encontrada = true;
  });
  const hayDispositivos = select.options.length > 1;
  if (guardada && !encontrada) {
    select.value = "";
    avisoConfigCamara("La cámara guardada ya no está disponible. Elige otra o usa la automática.");
  } else {
    select.value = encontrada ? guardada : "";
  }
  select.disabled = !hayDispositivos;
  return { hayDispositivos, hayEtiquetasVacias };
}

function finalizarCargaCamaras(form, guardar, puedeGuardar = true) {
  if (form) form.setAttribute("aria-busy", "false");
  if (guardar) guardar.disabled = !puedeGuardar;
}

function hayCasillaRestauracion() {
  const casilla = document.getElementById("config-camara-restauracion-ia");
  return Boolean(casilla && !casilla.disabled && apiRestauracionBarras());
}

async function cargarCamarasConfig(trasPermiso = false) {
  const dialogo = document.getElementById("dialogo-config-camara");
  if (!dialogo || !dialogo.open) return;
  const generacion = ++generacionCamaras;
  const form = document.getElementById("config-camara-form");
  const select = document.getElementById("config-camara-select");
  const permitir = document.getElementById("config-camara-permitir");
  const guardar = document.getElementById("config-camara-guardar");
  if (form) form.setAttribute("aria-busy", "true");
  if (select) {
    select.replaceChildren();
    agregarOpcionCamara(select, "", ETIQUETA_CAMARA_AUTOMATICA);
    select.disabled = true;
  }
  if (guardar) guardar.disabled = true;
  if (permitir) {
    permitir.hidden = true;
    permitir.disabled = false;
    permitir.textContent = "Permitir cámara";
    delete permitir.dataset.accion;
  }
  avisoConfigCamara("");
  estadoConfigCamara("Comprobando cámaras…");
  if (!navigator.mediaDevices || typeof navigator.mediaDevices.enumerateDevices !== "function") {
    sincronizarConfigRestauracion();
    estadoConfigCamara("La cámara requiere conexión segura (HTTPS) o localhost."
      + (hayCasillaRestauracion() ? TEXTO_GUARDAR_SOLO_RESTAURACION : ""));
    finalizarCargaCamaras(form, guardar, hayCasillaRestauracion());
    return;
  }
  let camaras;
  try {
    camaras = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "videoinput");
  } catch (err) {
    console.error("enumerar cámaras:", err);
    if (generacion !== generacionCamaras || !dialogo.open) return;
    sincronizarConfigRestauracion();
    estadoConfigCamara("No se pudo acceder a la cámara. Intenta de nuevo."
      + (hayCasillaRestauracion() ? TEXTO_GUARDAR_SOLO_RESTAURACION : ""));
    if (permitir) {
      permitir.textContent = "Reintentar";
      permitir.dataset.accion = "reintentar";
      permitir.hidden = false;
    }
    finalizarCargaCamaras(form, guardar, hayCasillaRestauracion());
    return;
  }
  if (generacion !== generacionCamaras || !dialogo.open) return;
  const info = pintarListaCamaras(camaras);
  const faltaPermiso = !info.hayDispositivos || info.hayEtiquetasVacias;
  if (permitir) {
    if (trasPermiso && !info.hayDispositivos) {
      permitir.textContent = "Reintentar";
      permitir.dataset.accion = "reintentar";
      permitir.hidden = false;
    } else if (faltaPermiso) {
      permitir.hidden = false;
    }
  }
  if (!info.hayDispositivos) {
    estadoConfigCamara(trasPermiso
      ? "No se encontró ninguna cámara en este dispositivo."
      : "Permite el uso de la cámara para ver las cámaras disponibles.");
  } else if (info.hayEtiquetasVacias) {
    const total = select ? select.options.length - 1 : 0;
    estadoConfigCamara(total === 1
      ? "Se encontró 1 cámara. Permite el uso de la cámara para ver su nombre."
      : `Se encontraron ${total} cámaras. Permite el uso de la cámara para ver sus nombres.`);
  } else {
    const total = select ? select.options.length - 1 : 0;
    estadoConfigCamara(total === 1 ? "Se encontró 1 cámara." : `Se encontraron ${total} cámaras.`);
  }
  // Habilitar Guardar si hay cámara o si existe la casilla de restauración para cambiarla.
  finalizarCargaCamaras(form, guardar, info.hayDispositivos || Boolean(leerCamaraGuardada()) || hayCasillaRestauracion());
  if (dialogo.open) {
    const cerrar = document.getElementById("config-camara-cerrar");
    const foco = select && !select.disabled ? select : (permitir && !permitir.hidden ? permitir : cerrar);
    const activo = document.activeElement;
    const dentro = Boolean(activo && activo !== document.body && dialogo.contains(activo));
    if (dialogo.dataset.focoListo !== "1" || !dentro) {
      dialogo.dataset.focoListo = "1";
      if (foco) foco.focus();
    }
  }
}

function abrirConfiguracionCamara() {
  const dialogo = document.getElementById("dialogo-config-camara");
  if (!dialogo || dialogo.open) return;
  if (typeof cerrarMenuFlotante === "function") {
    cerrarMenuFlotante();
  } else {
    const menu = document.querySelector(".menu-flotante.abierto");
    if (menu) {
      menu.classList.remove("abierto");
      const toggle = menu.querySelector("#menu-toggle");
      if (toggle) toggle.setAttribute("aria-expanded", "false");
    }
  }
  avisoConfigCamara("");
  dialogo.dataset.focoListo = "0";
  dialogo.showModal();
  if (apiRestauracionBarras()) {
    sincronizarConfigRestauracion();
    cargarCamarasConfig();
    return;
  }
  // El módulo define la preferencia de restauración: se pide antes de habilitar
  // la casilla y de decidir si Guardar está disponible sin cámara.
  cargarRestauracionBarras()
    .catch((err) => console.error("cargar restauración:", err))
    .finally(() => {
      // actualizarEstadoRestauracion muestra el aviso si el módulo no cargó.
      if (!dialogo.open) return;
      actualizarEstadoRestauracion();
      sincronizarConfigRestauracion();
      cargarCamarasConfig();
    });
}

function inicializarConfiguracionCamara() {
  actualizarEstadoRestauracion();
  const dialogo = document.getElementById("dialogo-config-camara");
  if (dialogo) {
    const cerrar = document.getElementById("config-camara-cerrar");
    const cancelar = document.getElementById("config-camara-cancelar");
    const form = document.getElementById("config-camara-form");
    const select = document.getElementById("config-camara-select");
    const permitir = document.getElementById("config-camara-permitir");
    const guardar = document.getElementById("config-camara-guardar");
    const restauracionIa = document.getElementById("config-camara-restauracion-ia");
    if (restauracionIa) {
      restauracionIa.addEventListener("change", () => {
        restauracionIa.dataset.editado = "1";
      });
    }
    if (cerrar) cerrar.addEventListener("click", () => dialogo.close());
    if (cancelar) cancelar.addEventListener("click", () => dialogo.close());
    if (select) select.addEventListener("change", () => avisoConfigCamara(""));
    if (form) {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        if ((guardar && guardar.disabled) || form.getAttribute("aria-busy") === "true") return;
        // Guardar sigue disponible sin cámara para aplicar el cambio de restauración;
        // si el selector está deshabilitado no se toca la preferencia de cámara.
        const preferenciaActual = estadoRestauracionIa().activa;
        if (restauracionIa && restauracionIa.disabled
          && restauracionIa.checked !== preferenciaActual) {
          avisoConfigCamara("La restauración no se pudo cambiar en este navegador.", true);
          return;
        }
        if (restauracionIa && !restauracionIa.disabled
          && restauracionIa.checked !== preferenciaActual
          && !guardarPreferenciaRestauracionIa(restauracionIa.checked)) {
          avisoConfigCamara("No se pudo guardar la preferencia de restauración en este navegador.", true);
          return;
        }
        const camaraDisponible = Boolean(select && !select.disabled);
        if (camaraDisponible && select.value !== leerCamaraGuardada()
          && !guardarCamaraSeleccionada(select.value)) {
          avisoConfigCamara("No se pudo guardar la preferencia en este navegador.", true);
          return;
        }
        if (restauracionIa) delete restauracionIa.dataset.editado;
        actualizarEstadoRestauracion();
        dialogo.close();
      });
    }
    if (permitir) {
      permitir.addEventListener("click", async () => {
        if (permitir.disabled) return;
        if (permitir.dataset.accion === "reintentar") {
          cargarCamarasConfig();
          return;
        }
        const generacion = generacionCamaras;
        dialogo.dataset.permisoEnCurso = "1";
        permitir.disabled = true;
        estadoConfigCamara("Permitiendo acceso a la cámara…");
        avisoConfigCamara("");
        try {
          const stream = await navigator.mediaDevices.getUserMedia({ video: true });
          if (generacion !== generacionCamaras || !dialogo.open) {
            stream.getTracks().forEach(track => track.stop());
            if (dialogo.open) {
              permitir.disabled = false;
              estadoConfigCamara("Comprobando cámaras…");
            }
            return;
          }
          stream.getTracks().forEach(track => track.stop());
          await cargarCamarasConfig(true);
        } catch (err) {
          if (generacion !== generacionCamaras || !dialogo.open) return;
          console.error("permiso de cámara:", err);
          const nombre = err && err.name ? err.name : "";
          if (nombre === "NotAllowedError" || nombre === "SecurityError") {
            estadoConfigCamara("No hay permiso para usar la cámara. Actívalo en los ajustes del navegador y vuelve a intentar.");
          } else if (nombre === "NotFoundError") {
            sincronizarConfigRestauracion();
            estadoConfigCamara("No se encontró ninguna cámara en este dispositivo."
              + (hayCasillaRestauracion() ? TEXTO_GUARDAR_SOLO_RESTAURACION : ""));
            permitir.hidden = true;
            if (select) select.disabled = true;
            if (guardar) guardar.disabled = !hayCasillaRestauracion();
            if (cerrar) cerrar.focus();
          } else {
            estadoConfigCamara("No se pudo acceder a la cámara. Intenta de nuevo.");
          }
          permitir.disabled = false;
        } finally {
          delete dialogo.dataset.permisoEnCurso;
        }
      });
    }
    dialogo.addEventListener("click", (e) => {
      if (e.target !== dialogo) return;
      const rect = dialogo.getBoundingClientRect();
      const fuera = e.clientX < rect.left || e.clientX > rect.right || e.clientY < rect.top || e.clientY > rect.bottom;
      if (fuera) dialogo.close();
    });
    dialogo.addEventListener("close", () => {
      generacionCamaras += 1;
      dialogo.dataset.focoListo = "0";
      if (form) form.setAttribute("aria-busy", "false");
      if (restauracionIa) delete restauracionIa.dataset.editado;
      sincronizarConfigRestauracion();
      const disparador = ultimoDisparadorCamara;
      ultimoDisparadorCamara = null;
      if (disparador && disparador.isConnected && disparador.getClientRects().length > 0) {
        disparador.focus();
      } else {
        const toggle = document.getElementById("menu-toggle");
        if (toggle) toggle.focus();
      }
    });
  }
  document.addEventListener("click", (e) => {
    const boton = e.target instanceof Element ? e.target.closest("[data-abrir-config-camara]") : null;
    if (!boton) return;
    ultimoDisparadorCamara = boton;
    abrirConfiguracionCamara();
  });
  if (dialogo) {
    window.addEventListener("storage", (e) => {
      let esLocal = false;
      try {
        esLocal = !e.storageArea || e.storageArea === window.localStorage;
        if (!esLocal && e.storageArea === window.sessionStorage) return;
      } catch (err) {
        return;
      }
      if (!esLocal) return;
      // key === null corresponde a localStorage.clear() de otra pestaña.
      if (e.key !== null && e.key !== claveRestauracionIa()) return;
      actualizarEstadoRestauracion();
      const casilla = document.getElementById("config-camara-restauracion-ia");
      if (!dialogo.open || !casilla || !casilla.dataset.editado) {
        sincronizarConfigRestauracion();
      }
      if (preferenciaRestauracionIaActiva()) {
        cargarRestauracionBarrasSiActiva().catch((err) => console.error("cargar restauración:", err));
      } else {
        const api = apiRestauracionBarras();
        if (api && typeof api.liberarModelosCargados === "function") api.liberarModelosCargados();
      }
    });
  }
  if (dialogo && navigator.mediaDevices && typeof navigator.mediaDevices.addEventListener === "function") {
    navigator.mediaDevices.addEventListener("devicechange", () => {
      const dialogo = document.getElementById("dialogo-config-camara");
      const form = document.getElementById("config-camara-form");
      if (!dialogo || !dialogo.open) return;
      if (dialogo.dataset.permisoEnCurso === "1") return;
      if (form && form.getAttribute("aria-busy") === "true") return;
      cargarCamarasConfig().catch(err => console.error("recargar cámaras:", err));
    });
  }
}
inicializarConfiguracionCamara();

// --- Zoom de cámara ---
// Los tres visores comparten la píldora − valor + del template _zoom_camara.html.
// El estado preciso vive en data-* del control y de la caja; el gesto táctil
// espera dos pointerup cercanos (<= 320 ms y <= 30 px) y el ratón usa dblclick.
const MS_DOBLE_TOQUE_ZOOM = 320;
const PX_DOBLE_TOQUE_ZOOM = 30;
const MS_IGNORAR_DBLCLICK_ZOOM = 600;
const MS_ESPERA_ZOOM = 3000;
// Niveles digitales hasta 10×. El recorte central crece con el zoom; el lector
// de guías (`app/static/js/escaneo_barras.js`, `realzarFila`) aplica el mismo
// encuadre y realza la fila antes de binarizarla.
const NIVELES_ZOOM_DIGITAL = Object.freeze([1, 1.5, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
const NIVELES_ZOOM_DIGITAL_TEXTO = JSON.stringify(NIVELES_ZOOM_DIGITAL);
// Una sola lista de factores relativos alimenta niveles digitales y nativos:
// si se cambia el tope o un nivel, ambos mecanismos quedan sincronizados.
const ZOOM_MAXIMO_RELATIVO = Math.max(...NIVELES_ZOOM_DIGITAL);
const MULTIPLICADORES_ZOOM_NATIVO = Object.freeze(NIVELES_ZOOM_DIGITAL.slice(1));
const NIVEL_BASE_ZOOM_DIGITAL = NIVELES_ZOOM_DIGITAL[0];
const EPS_ZOOM = 1e-6;

function esNumeroFinitoZoom(valor) {
  return typeof valor === "number" && Number.isFinite(valor);
}

function nivelDigitalSuperaBase(nivel) {
  return esNumeroFinitoZoom(nivel) && nivel > NIVEL_BASE_ZOOM_DIGITAL + EPS_ZOOM;
}

// El nivel base es el menor de la lista: calcularNivelesZoom siempre agrega
// `base` y ordena, y el arreglo digital empieza en NIVEL_BASE_ZOOM_DIGITAL.
function nivelSuperaBase(niveles, indice) {
  if (!Array.isArray(niveles) || niveles.length === 0 || !Number.isInteger(indice)) return false;
  if (indice < 0 || indice >= niveles.length) return false;
  if (!niveles.every(esNumeroFinitoZoom)) return false;
  return niveles[indice] > Math.min(...niveles) + EPS_ZOOM;
}

function cajaZoomDe(visor) {
  const el = resolverElemento(visor);
  return el ? el.closest(".camara-contenedor") : null;
}

function controlZoomDe(visor) {
  const caja = cajaZoomDe(visor);
  return caja ? caja.querySelector("[data-zoom-camara]") : null;
}

function zoomCamaraVisible(control) {
  return Boolean(control) && !control.hidden && !control.classList.contains("hidden");
}

function zoomPuedeCambiar(control) {
  return zoomCamaraVisible(control) && control.dataset.aplicando !== "1" && control.dataset.error !== "1";
}

function leerNivelesZoom(control) {
  try {
    const niveles = JSON.parse(control.dataset.niveles || "[]");
    return Array.isArray(niveles) ? niveles.filter(esNumeroFinitoZoom) : [];
  } catch (err) {
    console.error("niveles de zoom:", err);
    return [];
  }
}

function formatearNivelZoom(valor) {
  const redondeado = Math.round(valor * 100) / 100;
  return String(redondeado).replace(".", ",") + "×";
}

function indiceZoom(control) {
  const valor = Number(control.dataset.indice);
  return Number.isInteger(valor) && valor >= 0 ? valor : 0;
}

// La pista confiable es la del <video> del visor; sirve igual para html5-qrcode
// y para la cámara de guía, que también monta su propio <video>.
function videoZoomDe(visor) {
  const el = resolverElemento(visor);
  if (!el) return null;
  return el.matches("video") ? el : el.querySelector("video");
}

function pistaZoomDe(visor) {
  const video = videoZoomDe(visor);
  const stream = video && video.srcObject;
  if (!stream || typeof stream.getVideoTracks !== "function") return null;
  return stream.getVideoTracks()[0] || null;
}

// La mejora visual de la píldora se activa en cuanto el encuadre se acerca más
// allá del nivel base; el CSS la aplica sobre el video de la caja.
function aplicarMejoraZoomCaja(caja, activa) {
  if (!caja) return;
  if (activa) caja.dataset.zoomMejora = "1";
  else delete caja.dataset.zoomMejora;
}

// Estado de zoom digital en el DOM: la caja marca el modo/nivel y cada video
// expone su nivel para que los decodificadores recorten el mismo encuadre.
function aplicarZoomDigitalCaja(caja, valor) {
  if (!caja) return;
  const nivel = nivelDigitalSuperaBase(valor) ? valor : NIVEL_BASE_ZOOM_DIGITAL;
  if (caja.dataset.zoomModo === "digital"
    && Number(caja.dataset.zoomNivel) === nivel
    && caja.dataset.zoomNiveles === NIVELES_ZOOM_DIGITAL_TEXTO
    && (caja.dataset.zoomMejora === "1") === nivelDigitalSuperaBase(nivel)) return;
  // En modo digital con 1× se conservan data-zoom-nivel y --zoom-digital en 1
  // para distinguir «digital en 1×» de «sin zoom» y no heredar una escala previa.
  // En digital el base es fijo (NIVEL_BASE_ZOOM_DIGITAL), por eso el criterio
  // `nivel > base` coincide con `nivelSuperaBase` del modo nativo.
  caja.dataset.zoomModo = "digital";
  caja.dataset.zoomNivel = String(nivel);
  caja.dataset.zoomNiveles = NIVELES_ZOOM_DIGITAL_TEXTO;
  caja.style.setProperty("--zoom-digital", String(nivel));
  aplicarMejoraZoomCaja(caja, nivelDigitalSuperaBase(nivel));
}

function limpiarZoomDigitalCaja(caja) {
  if (!caja) return;
  delete caja.dataset.zoomModo;
  delete caja.dataset.zoomNivel;
  delete caja.dataset.zoomNiveles;
  caja.style.removeProperty("--zoom-digital");
  aplicarMejoraZoomCaja(caja, false);
}

// Niveles discretos desde el nivel base; alinea a step cuando la cámara lo
// publica, deduplica, ordena y usa el mayor nivel alineado hasta el tope si no
// hay otro.
function calcularNivelesZoom(cap, base) {
  const max = cap.max;
  if (!esNumeroFinitoZoom(max) || max <= base) return [];
  const maxRelativo = base * ZOOM_MAXIMO_RELATIVO;
  const tope = Math.min(max, maxRelativo);
  const min = esNumeroFinitoZoom(cap.min) ? cap.min : base;
  const paso = esNumeroFinitoZoom(cap.step) && cap.step > 0 ? cap.step : null;
  const alinear = (valor, haciaAbajo = false) => {
    if (!paso) return Math.round(valor * 100) / 100;
    const pasos = (haciaAbajo ? Math.floor : Math.round)((valor - min) / paso);
    return Number((min + pasos * paso).toFixed(6));
  };
  const niveles = [];
  const agregar = (valor) => {
    if (!esNumeroFinitoZoom(valor) || valor < base - EPS_ZOOM || valor > tope + EPS_ZOOM) return;
    if (niveles.some(n => Math.abs(n - valor) < EPS_ZOOM)) return;
    niveles.push(valor);
  };
  agregar(base);
  for (const multiplicador of MULTIPLICADORES_ZOOM_NATIVO) {
    const ideal = base * multiplicador;
    if (ideal <= tope + EPS_ZOOM) agregar(alinear(ideal));
  }
  // Respaldo si los multiplicadores no produjeron segundo nivel: primero el
  // mayor valor alineado; si el paso no deja ninguno y no recortamos `max`
  // (tope === max), se conserva el máximo informado por la cámara, que la
  // pista puede redondear o rechazar con ErrorZoom. Si el tope es base × 10,
  // no se inventa un nivel fuera de la retícula: el visor usa el digital.
  if (niveles.length < 2) {
    const maxAlineado = paso ? alinear(tope, true) : tope;
    if (maxAlineado > base + EPS_ZOOM) agregar(maxAlineado);
    else if (Math.abs(tope - max) <= EPS_ZOOM && max > base + EPS_ZOOM) agregar(max);
  }
  niveles.sort((a, b) => a - b);
  return niveles.length > 1 ? niveles : [];
}

function mostrarValorZoom(control, valor) {
  const salida = control.querySelector(".zoom-valor");
  if (!salida) return;
  const texto = formatearNivelZoom(valor);
  if (salida.textContent !== texto) salida.textContent = texto;
}

function mostrarEstadoZoom(control, texto) {
  const estado = control.querySelector(".zoom-estado");
  if (!estado) return;
  estado.textContent = texto;
  estado.classList.toggle("hidden", !texto);
}

function actualizarBotonesZoom(control) {
  const niveles = leerNivelesZoom(control);
  const indice = indiceZoom(control);
  const bloqueado = control.dataset.aplicando === "1" || control.dataset.error === "1";
  const menos = control.querySelector('[data-zoom="menos"]');
  const mas = control.querySelector('[data-zoom="mas"]');
  if (menos) menos.disabled = bloqueado || !niveles.length || !(indice > 0);
  if (mas) mas.disabled = bloqueado || !niveles.length || indice >= niveles.length - 1;
}

function limpiarToqueZoom(caja) {
  if (!caja) return;
  delete caja.dataset.zoomToqueMs;
  delete caja.dataset.zoomToqueX;
  delete caja.dataset.zoomToqueY;
  delete caja.dataset.zoomIgnorarDblclick;
}

function actualizarEtiquetasZoom(control, digital) {
  control.setAttribute("aria-label", digital ? "Zoom digital de la cámara" : "Zoom de la cámara");
  const menos = control.querySelector('[data-zoom="menos"]');
  const mas = control.querySelector('[data-zoom="mas"]');
  if (menos) menos.setAttribute("aria-label", digital ? "Alejar zoom digital" : "Alejar cámara");
  if (mas) mas.setAttribute("aria-label", digital ? "Acercar zoom digital" : "Acercar cámara");
}

function ocultarControlZoom(control) {
  if (!control) return;
  const caja = control.closest(".camara-contenedor");
  control.hidden = true;
  control.classList.add("hidden");
  delete control.dataset.niveles;
  delete control.dataset.indice;
  delete control.dataset.aplicando;
  delete control.dataset.error;
  delete control.dataset.sesion;
  delete control.dataset.modo;
  actualizarEtiquetasZoom(control, false);
  limpiarZoomDigitalCaja(caja);
  mostrarValorZoom(control, 1);
  mostrarEstadoZoom(control, "");
  control.querySelectorAll(".zoom-btn").forEach(boton => { boton.disabled = true; });
  limpiarToqueZoom(caja);
}

// Oculta y limpia el control del visor: acepta el selector o elemento del
// .reader o de su .camara-contenedor; si el visor no vive bajo un
// .camara-contenedor, es un no-op.
function ocultarZoomCamara(visor) {
  ocultarControlZoom(controlZoomDe(visor));
}

function mostrarControlZoom(control, caja, modo, niveles, nivelInicialNativo = null) {
  if (!Array.isArray(niveles) || !niveles.length) return;
  let nivelInicial = niveles[0];
  if (modo === "digital") {
    nivelInicial = niveles.includes(NIVEL_BASE_ZOOM_DIGITAL) ? NIVEL_BASE_ZOOM_DIGITAL : niveles[0];
  } else if (niveles.includes(nivelInicialNativo)) {
    nivelInicial = nivelInicialNativo;
  }
  const indiceInicial = Math.max(0, niveles.indexOf(nivelInicial));
  control.dataset.modo = modo;
  control.dataset.niveles = JSON.stringify(niveles);
  control.dataset.indice = String(indiceInicial);
  control.dataset.sesion = Date.now() + "-" + Math.random().toString(36).slice(2, 8);
  delete control.dataset.aplicando;
  delete control.dataset.error;
  actualizarEtiquetasZoom(control, modo === "digital");
  if (modo === "digital") aplicarZoomDigitalCaja(caja, nivelInicial);
  else {
    limpiarZoomDigitalCaja(caja);
    aplicarMejoraZoomCaja(caja, nivelSuperaBase(niveles, indiceInicial));
  }
  mostrarValorZoom(control, nivelInicial);
  mostrarEstadoZoom(control, "");
  control.hidden = false;
  control.classList.remove("hidden");
  actualizarBotonesZoom(control);
  limpiarToqueZoom(caja);
}

// Usa el zoom nativo si la pista activa reporta un rango utilizable; si no,
// activa el zoom digital como recorte central.
function activarZoomCamara(visor) {
  const caja = cajaZoomDe(visor);
  const control = caja ? caja.querySelector("[data-zoom-camara]") : null;
  if (!caja || !control) return;
  const pista = pistaZoomDe(visor);
  if (pista && typeof pista.getCapabilities === "function" && typeof pista.applyConstraints === "function") {
    let capacidades;
    let ajustes = {};
    try {
      capacidades = pista.getCapabilities();
      if (typeof pista.getSettings === "function") ajustes = pista.getSettings() || {};
    } catch (err) {
      // Una pista que no permite consultar sus capacidades se trata como sin
      // zoom nativo: el visor conserva el zoom digital en vez de quedarse mudo.
      console.warn("capacidades de zoom de la cámara:", err);
    }
    const zoom = capacidades && capacidades.zoom;
    if (zoom && typeof zoom === "object" && esNumeroFinitoZoom(zoom.max)) {
      let base = 1;
      if (esNumeroFinitoZoom(ajustes.zoom)) base = ajustes.zoom;
      else if (esNumeroFinitoZoom(zoom.min)) base = zoom.min;
      if (zoom.max > base) {
        const niveles = calcularNivelesZoom(zoom, base);
        if (niveles.length >= 2) {
          mostrarControlZoom(control, caja, "nativo", niveles, base);
          return;
        }
      }
    }
  }
  if (!videoZoomDe(visor)) {
    ocultarControlZoom(control);
    return;
  }
  mostrarControlZoom(control, caja, "digital", NIVELES_ZOOM_DIGITAL.slice());
}

async function aplicarNivelZoom(control, indice) {
  if (!zoomPuedeCambiar(control)) return;
  const niveles = leerNivelesZoom(control);
  const indiceAnterior = indiceZoom(control);
  if (!Number.isInteger(indice) || indice < 0 || indice >= niveles.length) return;
  if (indice === indiceAnterior) return;
  const caja = control.closest(".camara-contenedor");
  if (control.dataset.modo === "digital") {
    const sesion = control.dataset.sesion;
    if (!sesion || !zoomCamaraVisible(control) || !caja || !videoZoomDe(caja)) return;
    aplicarZoomDigitalCaja(caja, niveles[indice]);
    control.dataset.indice = String(indice);
    delete control.dataset.error;
    mostrarValorZoom(control, niveles[indice]);
    mostrarEstadoZoom(control, "");
    actualizarBotonesZoom(control);
    limpiarToqueZoom(caja);
    return;
  }
  const pista = pistaZoomDe(caja);
  if (!pista || typeof pista.applyConstraints !== "function") return;
  const sesion = control.dataset.sesion;
  if (!sesion) return;
  control.dataset.aplicando = "1";
  actualizarBotonesZoom(control);
  let aplicado = false;
  let temporizadorZoom;
  try {
    await Promise.race([
      pista.applyConstraints({advanced: [{zoom: niveles[indice]}]}),
      new Promise((_, rechazar) => {
        temporizadorZoom = setTimeout(
          () => rechazar(new Error("Tiempo de espera agotado al aplicar zoom")),
          MS_ESPERA_ZOOM
        );
      }),
    ]);
    aplicado = true;
  } catch (err) {
    console.error("aplicar zoom de cámara:", err);
  } finally {
    clearTimeout(temporizadorZoom);
  }
  // Si la cámara se cerró o se reactivó mientras la promesa estaba pendiente,
  // el estado vigente es el nuevo: no resucitar el control ni pisar su sesión.
  if (!zoomCamaraVisible(control) || !control.dataset.sesion || control.dataset.sesion !== sesion) return;
  if (pistaZoomDe(caja) !== pista) {
    delete control.dataset.aplicando;
    control.dataset.indice = String(indiceAnterior);
    mostrarValorZoom(control, niveles[indiceAnterior]);
    aplicarMejoraZoomCaja(caja, nivelSuperaBase(niveles, indiceAnterior));
    actualizarBotonesZoom(control);
    return;
  }
  delete control.dataset.aplicando;
  if (aplicado) {
    control.dataset.indice = String(indice);
    mostrarValorZoom(control, niveles[indice]);
    delete control.dataset.error;
    mostrarEstadoZoom(control, "");
    aplicarMejoraZoomCaja(caja, nivelSuperaBase(niveles, indice));
  } else {
    control.dataset.indice = String(indiceAnterior);
    mostrarValorZoom(control, niveles[indiceAnterior]);
    control.dataset.error = "1";
    mostrarEstadoZoom(control, "Sin zoom");
    aplicarMejoraZoomCaja(caja, nivelSuperaBase(niveles, indiceAnterior));
  }
  actualizarBotonesZoom(control);
}

function alternarZoomCamara(control) {
  if (!zoomPuedeCambiar(control)) return;
  const niveles = leerNivelesZoom(control);
  if (niveles.length < 2) return;
  const indice = indiceZoom(control);
  aplicarNivelZoom(control, indice === 0 ? 1 : 0);
}

function manejarClicZoom(event) {
  const boton = event.target instanceof Element ? event.target.closest("[data-zoom]") : null;
  if (!boton || boton.disabled) return;
  const control = boton.closest("[data-zoom-camara]");
  const caja = control ? control.closest(".camara-contenedor") : null;
  if (!caja || !zoomCamaraVisible(control)) return;
  const actual = indiceZoom(control);
  const destino = boton.dataset.zoom === "menos" ? actual - 1 : actual + 1;
  aplicarNivelZoom(control, destino);
}

function eventoIgnoradoZoom(event) {
  return event.target instanceof Element &&
    Boolean(event.target.closest("button, a, input, select, textarea, .zoom-camara, .cerrar-camara"));
}

function hayZoomVisible() {
  return Boolean(document.querySelector(".camara-contenedor [data-zoom-camara]:not(.hidden):not([hidden])"));
}

function manejarCancelacionToqueZoom(event) {
  const caja = event.target instanceof Element ? event.target.closest(".camara-contenedor") : null;
  if (caja) limpiarToqueZoom(caja);
}

function manejarPointerUpZoom(event) {
  if (event.pointerType === "mouse" || event.isPrimary === false || !hayZoomVisible()) return;
  const caja = event.target instanceof Element ? event.target.closest(".camara-contenedor") : null;
  if (!caja) return;
  const control = caja.querySelector("[data-zoom-camara]");
  if (!control) return;
  if (eventoIgnoradoZoom(event) || !zoomPuedeCambiar(control)) {
    limpiarToqueZoom(caja);
    return;
  }
  const ahora = Date.now();
  const anterior = Number(caja.dataset.zoomToqueMs || "0");
  const x = Number(caja.dataset.zoomToqueX || "0");
  const y = Number(caja.dataset.zoomToqueY || "0");
  const doble = anterior > 0 &&
    ahora - anterior <= MS_DOBLE_TOQUE_ZOOM &&
    Math.hypot(event.clientX - x, event.clientY - y) <= PX_DOBLE_TOQUE_ZOOM;
  if (!doble) {
    caja.dataset.zoomToqueMs = String(ahora);
    caja.dataset.zoomToqueX = String(event.clientX);
    caja.dataset.zoomToqueY = String(event.clientY);
    return;
  }
  limpiarToqueZoom(caja);
  event.preventDefault();
  // limpiarToqueZoom borra la marca anterior; se fija después para que el
  // dblclick sintetizado por el navegador no aplique el zoom dos veces.
  caja.dataset.zoomIgnorarDblclick = String(ahora);
  alternarZoomCamara(control);
}

function manejarDblclickZoom(event) {
  if (!hayZoomVisible()) return;
  const caja = event.target instanceof Element ? event.target.closest(".camara-contenedor") : null;
  if (!caja) return;
  const control = caja.querySelector("[data-zoom-camara]");
  if (!control || eventoIgnoradoZoom(event) || !zoomPuedeCambiar(control)) return;
  const ignorarHasta = Number(caja.dataset.zoomIgnorarDblclick || "0");
  if (ignorarHasta > 0 && Date.now() - ignorarHasta <= MS_IGNORAR_DBLCLICK_ZOOM) {
    delete caja.dataset.zoomIgnorarDblclick;
    event.preventDefault();
    return;
  }
  alternarZoomCamara(control);
}

// El cableado es único y por delegación: un control o una caja reemplazados
// siguen respondiendo sin depender de atributos copiables por cloneNode.
document.addEventListener("click", manejarClicZoom);
document.addEventListener("pointerup", manejarPointerUpZoom);
document.addEventListener("pointercancel", manejarCancelacionToqueZoom);
document.addEventListener("dblclick", manejarDblclickZoom);

// Cierra la cámara tras un acierto: oculta la ✕ y rehabilita «Abrir cámara».
// El llamador deja su estado de escáner en null. stop() puede quedarse pendiente si
// el escáner estaba pausado: se espera un segundo y, si no resolvió, se libera el video.
async function cerrarEscaner(scanner, {btnDetener, btnAbrir, contenedor} = {}) {
  const detener = resolverElemento(btnDetener);
  const abrir = resolverElemento(btnAbrir);
  const contenedorZoom = resolverElemento(contenedor) ||
    (detener ? detener.closest(".camara-contenedor") : null);
  if (contenedorZoom) ocultarZoomCamara(contenedorZoom);
  ocultarAvisoCamara();
  if (detener) detener.classList.add("hidden");
  if (abrir) {
    abrir.disabled = false;
    if (abrir.hasAttribute("aria-expanded")) abrir.setAttribute("aria-expanded", "false");
  }
  if (!scanner) return;
  let detenido = false;
  let temporizador;
  try {
    detenido = await Promise.race([
      Promise.resolve().then(() => scanner.stop()).then(() => true).catch(err => {
        const texto = String(err && err.message ? err.message : err || "");
        // Mensaje conocido de html5-qrcode al limpiar un escáner que no llegó a iniciar.
        if (/not running|not paused/i.test(texto)) console.debug("detener escáner omitido:", err);
        else console.error("detener escáner (tardío):", err);
        return false;
      }),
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

// La cámara y el lector USB no saben si el código es de visita o de paquete:
// lo resuelve el servidor por la firma o por el código corto con timestamp.
// true: acierto en pantalla; "terminal": repetir no cambia (4xx);
// "reintentar": vale otro intento; "vacio": no llegó código;
// "ocupado": ya hay otra lectura en curso.
// procesandoCodigoPorteria es una exclusión global de la página: cámara,
// formulario y lector USB compiten por el mismo endpoint /api/scan/qr.
const ESTADOS_TERMINALES = new Set([400, 404, 410, 422, 429]);
const MS_ESPERA_ESCANEO = 15000;
let procesandoCodigoPorteria = false;
async function procesarCodigoPorteria(texto) {
  const raw = String(texto || "").trim();
  if (!raw) return "vacio";
  if (procesandoCodigoPorteria) return "ocupado";
  procesandoCodigoPorteria = true;
  try {
    return await ejecutarCodigoPorteria(raw);
  } finally {
    procesandoCodigoPorteria = false;
  }
}

async function ejecutarCodigoPorteria(raw) {
  const esCodigo = esCodigoCortoEscaneado(raw);
  const cuerpo = esCodigo ? {code: raw.toUpperCase(), action: mode} : {token: raw, action: mode};
  const tokenFirmado = esCodigo ? null : raw;
  const control = typeof AbortController === "function" ? new AbortController() : null;
  const limite = control ? setTimeout(() => control.abort(), MS_ESPERA_ESCANEO) : null;
  const avisoRed = err => {
    if (err && err.name === "AbortError") return "Tiempo de espera agotado. " + AVISO_SIN_CONEXION;
    return AVISO_SIN_CONEXION;
  };
  let r;
  let j;
  try {
    r = await fetch("/api/scan/qr", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(cuerpo),
      ...(control ? {signal: control.signal} : {}),
    });
  } catch (err) {
    if (limite) clearTimeout(limite);
    console.error("procesar código de portería:", err);
    show('<p class="alert error">' + esc(avisoRed(err)) + '</p>');
    return "reintentar";
  }
  try {
    j = await r.json();
  } catch (err) {
    if (limite) clearTimeout(limite);
    console.error("respuesta inválida:", r.status, err);
    const texto = err && err.name === "AbortError" ? avisoRed(err) : MSG_RESPUESTA_INVALIDA;
    show('<p class="alert error">' + esc(texto) + '</p>');
    return "reintentar";
  }
  if (limite) clearTimeout(limite);
  if (!j || typeof j !== "object" || Array.isArray(j)) {
    console.error("cuerpo no objeto:", r.status, j);
    show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
    return "reintentar";
  }
  if (!r.ok || !j.ok) {
    show('<p class="alert error">' + esc(mensajeError(j)) + '</p>');
    // 4xx es estable: repetir el mismo código no cambia el resultado.
    return ESTADOS_TERMINALES.has(r.status) ? "terminal" : "reintentar";
  }
  if (j.tipo === "paquete") {
    if (!j.package) {
      show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
      return "terminal";
    }
    if (j.package.tercero) {
      renderTercero(j.package, resultBody, tokenFirmado);  // reclamo con cédula: la foto ayuda a cotejar
    } else {
      if (!j.residente) {
        show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
        return "terminal";
      }
      renderPaquete(j, resultBody, tokenFirmado);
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
      ? 'Nombres: ' + esc(v.visitor_nombres) + ' · <strong>Apellidos: ' + esc(v.visitor_apellidos) + '</strong> (' + esc(v.visitor_role_label || v.visitor_role) + ')'
      : '<strong>' + esc(v.visitor_name) + '</strong> (' + esc(v.visitor_role_label || v.visitor_role) + ')';
    show('<p class="alert ok">' + esc(j.message) + '</p>' +
      '<p>' + quien + '<br>' +
      esc(v.subject) + '<br>Torre ' + esc(v.tower) + ' · Apto ' + esc(v.apartment) +
      (v.id_number ? '<br>ID: ' + esc(etiquetaTipoDocumento(v.id_tipo)) + ' ' + esc(v.id_number) : '') + '</p>');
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
const TEXTO_TERCERO_CON_QR = "El QR de un paquete registrado manualmente es una alternativa, no una entrega segura: no exonera al celador. Coteja el documento de identidad con la persona y confirma la entrega.";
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
    if (uuid) recordarDestino("#entregados-hoy tr" + selectorAtributo("data-paquete-entregado", uuid), "#entregados-hoy");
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

function etiquetaTipoDocumento(tipo) {
  if (window.Identificacion && typeof Identificacion.etiquetaTipo === "function") {
    return Identificacion.etiquetaTipo(tipo);
  }
  if (tipo === "CE") return "C.E.";
  if (tipo === "PAS") return "Pasaporte";
  return "C.C.";
}

function textoMetodoDocumento(metodo) {
  if (window.Identificacion && typeof Identificacion.etiquetaMetodo === "function") {
    return Identificacion.etiquetaMetodo(metodo);
  }
  if (metodo === "pdf417") return "código de la cédula";
  if (metodo === "qr") return "QR (evidencia)";
  if (metodo === "mrz") return "franja del documento";
  if (metodo === "foto") return "foto del documento";
  if (metodo === "manual") return "digitado a mano";
  return "método no reconocido";
}

function renderTercero(p, box, token) {
  if (window.Identificacion) Identificacion.destruir(box);
  const quien = p.tercero_nombres
    ? 'Nombres: ' + esc(p.tercero_nombres) + ' · <strong>Apellidos: ' + esc(p.tercero_apellidos) + '</strong>'
    : '<strong>' + esc(p.nombre_tercero) + '</strong>';
  box.innerHTML =
    '<button type="button" class="pkg-preview-boton" data-ampliar-imagen data-imagen-alt="Foto del paquete" aria-label="Ampliar foto del paquete">' +
    '<img src="' + esc(p.photo_data_uri) + '" class="pkg-preview" alt="">' +
    '</button>' +
    '<p>' + quien +
    (p.description ? '<br>' + esc(p.description) : '') + '</p>' +
    (token ? '<p class="hint">QR de paquete registrado manualmente: alternativa, no entrega segura. Coteja el documento.</p>' : '') +
    '<div data-id-tercero></div>' +
    '<button id="btn-entregar" type="button">Marcar entregado</button>';
  const contenedorId = box.querySelector("[data-id-tercero]");
  const botonEntregar = box.querySelector("#btn-entregar");
  if (!contenedorId || !botonEntregar) return;
  if (window.Identificacion) {
    Identificacion.montar(contenedorId, {
      campos: {
        numero: "cedula",
        tipo: "tipo_documento",
        metodo: "metodo_documento",
        firma: "firma_documento",
        foto: "foto_documento_b64",
      },
      etiqueta: "Documento de quien reclama",
      obligatorio: true,
      conFoto: true,
      numeroId: "tercero-cedula",
      compararCon: {
        nombres: p.tercero_nombres || p.nombre_tercero || "",
        apellidos: p.tercero_apellidos || "",
      },
    });
  } else {
    contenedorId.innerHTML = '<div class="form"><label>Documento de quien reclama' +
      '<input id="tercero-cedula" maxlength="30" autocomplete="off"></label></div>';
  }
  botonEntregar.addEventListener("click", async () => {
    let doc = null;
    try {
      doc = window.Identificacion
        ? Identificacion.leer(box)
        : {tipo: "CC", numero: (box.querySelector("#tercero-cedula") || {}).value || "", metodo: "manual", firma: "", contenido: ""};
    } catch (err) {
      console.error("leer identificación:", err);
    }
    if (!doc) {
      alert("No se pudo leer la identificación del formulario. Inténtalo de nuevo.");
      return;
    }
    const numero = String((doc && doc.numero) || "").trim();
    if (!numero) {
      if (window.Identificacion) Identificacion.marcarError(box, "Escribe o escanea el número del documento de quien reclama.");
      else alert("Digita o escanea el número del documento de quien reclama");
      return;
    }
    const evidenciaOk = window.Identificacion
      ? Identificacion.evidenciaPresente(doc)
      : Boolean(doc.firma && doc.metodo && doc.metodo !== "manual");
    if (!evidenciaOk) {
      if (window.Identificacion) {
        Identificacion.marcarError(box, "Falta evidencia: escanea el código del documento o toma una foto de soporte.");
      } else {
        alert("Falta evidencia: escanea el código del documento o toma una foto de soporte.");
      }
      return;
    }
    const porCodigo = Boolean(doc.firma && (
      window.Identificacion && typeof Identificacion.esMetodoCodigo === "function"
        ? Identificacion.esMetodoCodigo(doc.metodo)
        : ["pdf417", "qr", "mrz"].includes(doc.metodo)
    ));
    const porFoto = !porCodigo && Boolean(doc.foto);
    let mensaje = token ? TEXTO_TERCERO_CON_QR : undefined;
    let titulo = token ? TITULO_TERCERO_CON_QR : undefined;
    if (!token) {
      if (porCodigo) {
        titulo = "Entrega con documento (alternativa)";
        mensaje = "Documento recibido por " + textoMetodoDocumento(doc.metodo) + ": " +
          etiquetaTipoDocumento(doc.tipo) + " " + numero + " (firma guardada como evidencia). " +
          "La entrega de un no registrado sigue siendo una alternativa y no exonera como el QR de un residente. ¿Confirmas la entrega?";
      } else if (porFoto) {
        titulo = "Entrega con documento (foto de soporte)";
        mensaje = "Documento recibido con foto de soporte: " + etiquetaTipoDocumento(doc.tipo) + " " + numero +
          ". La foto queda cifrada 12 meses y solo la ven guarda y administración. " +
          "La entrega de un no registrado sigue siendo una alternativa y no exonera como el QR de un residente. ¿Confirmas la entrega?";
      } else {
        alert("Falta evidencia: escanea el código del documento o toma una foto de soporte.");
        return;
      }
    }
    if (!(await confirmarEntregaSinQr(mensaje, titulo))) return;
    await enviarEntrega(
      p.uuid,
      box,
      {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
        cedula: numero,
        tipo_documento: doc.tipo,
        metodo_documento: doc.metodo,
        firma_documento: doc.firma,
        contenido_documento: doc.contenido || "",
        foto_documento_b64: doc.foto || "",
        token,
      })},
      "Paquete entregado. Documento registrado como evidencia."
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
