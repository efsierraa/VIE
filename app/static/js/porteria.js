// Común de portería: funciones compartidas por Ingresos y Paquetes.
// Usa esc, textoDestino, textoDialogo, resolverElemento, irAlResultado,
// recordarDestino y selectorAtributo de app.js, y el control de zoom compartido
// de zoom_camara.js (activarZoomCamara/ocultarZoomCamara), que base.html carga
// antes de este archivo.

// Nombre completo en texto plano traducido; el marcado vive aquí, no en el catálogo.
function htmlNombrePersona(nombres, apellidos, nombreCompleto) {
  if (!nombres) return '<strong>' + esc(nombreCompleto || "—") + '</strong>';
  return esc(window.tSeguro("js.porteria.nombres")) + ': ' + esc(nombres)
    + ' · <strong>' + esc(window.tSeguro("js.porteria.apellidos")) + ': '
    + esc(apellidos || "—") + '</strong>';
}
const MSG_RESPUESTA_INVALIDA = window.tSeguro("js.porteria.respuesta_invalida");
const TEXTOS_LECTOR_USB = Object.freeze({
  entrada: window.tSeguro("guarda.lector_usb_estado_entrada"),
  salida: window.tSeguro("guarda.lector_usb_estado_salida"),
  guia: window.tSeguro("paquetes.lector_estado_guia"),
  entrega: window.tSeguro("paquetes.lector_estado_entrega"),
});
const TEXTO_LECTOR_USB_PROCESANDO = window.tSeguro("js.porteria.lector_procesando");
const TEXTO_LECTOR_USB_LISTO = window.tSeguro("js.porteria.lector_listo");
const TEXTO_LECTOR_USB_OCUPADO = window.tSeguro("js.porteria.lector_ocupado");
const TEXTO_LECTOR_USB_RECHAZADO = window.tSeguro("js.porteria.lector_rechazado");
const TEXTO_LECTOR_USB_LARGO = window.tSeguro("js.porteria.lector_largo");
const TEXTO_LECTOR_USB_GUIA_PREFIJO = window.tSeguro("js.porteria.lector_guia_prefijo");
const TEXTO_LECTOR_USB_GUIA_ACCIONES = window.tSeguro("js.porteria.lector_guia_acciones");
const TEXTO_LECTOR_USB_ENTREGA_REVISAR = window.tSeguro("js.porteria.lector_entrega_revisar");
// Contratos globales consumidos por guarda_ingresos.js y guarda_paquetes.js
// (scripts clásicos cargados después de porteria.js).
const TEXTO_ERROR_ESCANEO_CAMARA = window.tSeguro("js.porteria.escaneo_error_camara");
const TEXTO_ERROR_ESCANEO_MANUAL = window.tSeguro("js.porteria.escaneo_error_manual");
const TEXTO_ERROR_ESCANEO_PAQUETE = window.tSeguro("js.porteria.escaneo_error_paquete");
const TEXTO_ERROR_ESCANEO_GUIA = window.tSeguro("js.porteria.escaneo_error_guia");
const TEXTO_ERROR_LECTOR_GUIA = window.tSeguro("js.porteria.lector_guia_error");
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
  return window.tSeguro("js.comun.error");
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
const AVISO_CAMARA_AUTOMATICA = window.tSeguro("js.porteria.camara_automatica_aviso");
const ETIQUETA_CAMARA_AUTOMATICA = window.tSeguro("config_camara.automatica");
let generacionCamaras = 0;
let ultimoDisparadorCamara = null;

// Fallback local si falta camara_dispositivo.js; ver camara_dispositivo.js.
function leerCamaraGuardada() {
  const modulo = window.CamaraDispositivo;
  if (modulo && typeof modulo.leerCamaraGuardada === "function") {
    return modulo.leerCamaraGuardada();
  }
  try {
    return localStorage.getItem(CLAVE_CAMARA_PORTERIA) || "";
  } catch (err) {
    console.error("leer preferencia de cámara:", err);
    return "";
  }
}

function guardarCamaraSeleccionada(deviceId) {
  const valor = deviceId === null || deviceId === undefined ? "" : String(deviceId);
  const modulo = window.CamaraDispositivo;
  if (modulo && typeof modulo.guardarCamaraSeleccionada === "function") {
    return modulo.guardarCamaraSeleccionada(valor);
  }
  try {
    if (valor) localStorage.setItem(CLAVE_CAMARA_PORTERIA, valor);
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
const TEXTO_SCRIPT_NO_DISPONIBLE = window.tSeguro("js.porteria.script_no_disponible");
const MENSAJE_SCRIPT_NO_CARGADO = window.tSeguro("js.porteria.script_no_cargado");
const MENSAJE_SCRIPT_TIEMPO_AGOTADO = window.tSeguro("js.porteria.script_timeout");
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
  const tieneTexto = typeof api.textoRestauracionDesactivada === "function"
    || typeof api.TEXTO_RESTAURACION_DESACTIVADA === "string";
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

function cargarScript(url, { validar = null, errorInvalido = TEXTO_SCRIPT_NO_DISPONIBLE } = {}) {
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
    return Promise.reject(new Error(window.tSeguro("js.porteria.modulo_url_invalida")));
  }
  promesaRestauracionBarras = cargarScript(url, {
    validar: () => Boolean(apiRestauracionBarras()),
    errorInvalido: window.tSeguro("js.porteria.modulo_no_disponible"),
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

const TEXTO_GUARDAR_SOLO_PREFERENCIAS = window.tSeguro("js.porteria.guardar_solo_preferencias");
const TEXTO_RESTAURACION_NO_DISPONIBLE = window.tSeguro("js.porteria.restauracion_no_disponible");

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
  const textoApi = api && typeof api.textoRestauracionDesactivada === "function"
    ? api.textoRestauracionDesactivada()
    : (api && typeof api.TEXTO_RESTAURACION_DESACTIVADA === "string" ? api.TEXTO_RESTAURACION_DESACTIVADA : "");
  const texto = textoApi || textoRestauracionDesactivada;
  estado.textContent = texto;
  estado.hidden = activa || !texto;
  if (activa || !texto) return;
}

function sincronizarConfigRestauracion() {
  const checkbox = document.getElementById("config-camara-restauracion-ia");
  if (!checkbox) return;
  const { api, activa } = estadoRestauracionIa();
  checkbox.disabled = !api;
  checkbox.checked = activa;
  delete checkbox.dataset.editado;
}

function apiEstabilizacionImagen() {
  const api = window.EstabilizacionImagen;
  if (!api) return null;
  const tieneLectura = typeof api.estabilizacionActiva === "function";
  const tieneGuardado = typeof api.guardarEstabilizacion === "function";
  const tieneClave = typeof api.CLAVE_ESTABILIZACION === "string";
  return tieneLectura && tieneGuardado && tieneClave ? api : null;
}

function claveEstabilizacionImagen() {
  const api = apiEstabilizacionImagen();
  return api ? api.CLAVE_ESTABILIZACION : "";
}

function preferenciaEstabilizacionActiva() {
  const api = apiEstabilizacionImagen();
  return api ? Boolean(api.estabilizacionActiva()) : false;
}

function guardarPreferenciaEstabilizacion(activa) {
  const api = apiEstabilizacionImagen();
  return api ? Boolean(api.guardarEstabilizacion(activa)) : false;
}

function sincronizarConfigEstabilizacion() {
  const checkbox = document.getElementById("config-camara-estabilizacion");
  if (!checkbox) return;
  const api = apiEstabilizacionImagen();
  checkbox.disabled = !api;
  checkbox.checked = api ? Boolean(api.estabilizacionActiva()) : false;
  delete checkbox.dataset.editado;
  const aviso = document.getElementById("config-camara-estabilizacion-sin-modulo");
  if (aviso) aviso.hidden = Boolean(api);
}

function sincronizarConfigPreferencias() {
  sincronizarConfigRestauracion();
  sincronizarConfigEstabilizacion();
}

const RESOLUCION_IDEAL_CAMARA = Object.freeze({
  width: { ideal: 1920 },
  height: { ideal: 1080 },
});
const INTERVALO_LECTURA_MS = 150;
const DEDUPE_LECTURA_MS = 1500;
const TIEMPO_MAX_DETECTAR_MS = 2000;
const AVISO_BARRAS_PARCIAL = window.tSeguro("js.porteria.barras_parcial");
const AVISO_QR_PARCIAL = window.tSeguro("js.porteria.qr_parcial");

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
  rojo: window.tSeguro("scanner.indicador_rojo"),
  amarillo: window.tSeguro("scanner.indicador_amarillo"),
  verde: window.tSeguro("scanner.indicador_verde"),
});

const visoresSinVistaAvisados = new Set();
const cacheIndicadorCamara = new Map();

// El visor se resuelve una vez por selector y se reutiliza mientras siga en el
// DOM; así el bucle de 150 ms no repite tres consultas por vuelta.
function elementosIndicadorCamara(visor) {
  const clave = typeof visor === "string" ? visor : null;
  if (clave) {
    const guardado = cacheIndicadorCamara.get(clave);
    if (guardado && guardado.vista.isConnected
      && guardado.indicador && guardado.indicador.isConnected
      && guardado.texto && guardado.texto.isConnected) {
      return guardado;
    }
    cacheIndicadorCamara.delete(clave);
  }
  const raiz = resolverElemento(visor);
  const vista = raiz && typeof raiz.closest === "function"
    ? (raiz.closest("[data-vista-camara]") || raiz.closest(".camara-vista"))
    : null;
  if (!vista) {
    const claveAviso = typeof visor === "string" ? visor : visor;
    if (!visoresSinVistaAvisados.has(claveAviso)) {
      visoresSinVistaAvisados.add(claveAviso);
      console.warn("No se encontró .camara-vista para el semáforo de cámara:", visor);
    }
    return null;
  }
  const elementos = {
    vista,
    indicador: vista.querySelector("[data-indicador-camara]"),
    texto: vista.querySelector("[data-indicador-texto]"),
  };
  if (clave) cacheIndicadorCamara.set(clave, elementos);
  return elementos;
}

function aplicarEstadoIndicadorCamara(elementos, estado) {
  if (!elementos) return;
  if (elementos.vista.dataset.estado !== estado) elementos.vista.dataset.estado = estado;
  if (elementos.indicador && elementos.indicador.dataset.estado !== estado) {
    elementos.indicador.dataset.estado = estado;
  }
}

function estadoIndicadorValido(estado) {
  return Object.prototype.hasOwnProperty.call(TEXTOS_INDICADOR_CAMARA, estado);
}

function estadoIndicadorCamara(resultado) {
  if (!resultado || !resultado.ejecutado || resultado.error || resultado.motivo === "error") return "rojo";
  if (resultado.valor) return "rojo";
  return estadoIndicadorValido(resultado.estadoFoco) ? resultado.estadoFoco : "rojo";
}

function fijarIndicadorCamara(visor, estado) {
  const elementos = elementosIndicadorCamara(visor);
  if (!elementos) return;
  const valido = estadoIndicadorValido(estado) ? estado : "rojo";
  aplicarEstadoIndicadorCamara(elementos, valido);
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
  aplicarEstadoIndicadorCamara(elementos, "inactivo");
  if (elementos.texto) elementos.texto.textContent = "";
  if (typeof visor === "string") cacheIndicadorCamara.delete(visor);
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

let promesaSoporteQrNativo = null;

// Cachea la consulta de la sesión. La ausencia de BarcodeDetector también se
// cachea: un polyfill cargado más tarde no cambia el soporte del navegador
// durante esta sesión. Un fallo de la API libera la caché para reintentar.
function soportaQrNativo() {
  if (!promesaSoporteQrNativo) {
    let intento;
    intento = (async () => {
      if (typeof BarcodeDetector !== "function") return false;
      const formatos = await BarcodeDetector.getSupportedFormats();
      return Array.isArray(formatos) && formatos.includes("qr_code");
    })().catch((err) => {
      console.error("formatos de BarcodeDetector:", err);
      if (promesaSoporteQrNativo === intento) promesaSoporteQrNativo = null;
      return false;
    });
    promesaSoporteQrNativo = intento;
  }
  return promesaSoporteQrNativo;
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

function errorLectorBarras(mensaje, causa) {
  const err = new Error(mensaje);
  err.name = "LectorBarrasError";
  if (causa !== undefined) err.cause = causa;
  return err;
}

// Contrato compartido con guarda_paquetes.js para mapear el fallo del lector a
// un mensaje específico (mensajeErrorInicioGuia).
function esErrorLectorBarras(err) {
  return Boolean(err && err.name === "LectorBarrasError");
}

// Cuenta fallos consecutivos del lector para los visores de portería. Un
// resultado normal reinicia la cuenta; al llegar al límite una sola vez se
// avisa al llamador y se reinicia para no repetir el cierre en cada error.
function crearManejadorErroresEscaneo({
  etiqueta = "cámara",
  maxErrores = 3,
  alErrorResultado = null,
  alRecuperar = null,
  alSuperarLimite = null,
} = {}) {
  let erroresConsecutivos = 0;
  let errorResultadoMostrado = false;
  return {
    alResultado(resultado) {
      erroresConsecutivos = 0;
      if (resultado && resultado.error) {
        if (!errorResultadoMostrado) {
          errorResultadoMostrado = true;
          if (alErrorResultado) alErrorResultado(resultado);
        }
      } else if (errorResultadoMostrado) {
        errorResultadoMostrado = false;
        if (alRecuperar) alRecuperar();
      }
    },
    alError(err) {
      console.error("escaneo de " + etiqueta + ":", err);
      erroresConsecutivos += 1;
      if (erroresConsecutivos >= maxErrores) {
        erroresConsecutivos = 0;
        errorResultadoMostrado = false;
        if (alSuperarLimite) alSuperarLimite(err);
      }
    },
  };
}

// Bucle compartido por los tres visores: lee sobre el <video> que ya está
// reproduciendo la cámara, mide el foco en cada vuelta y actualiza el mismo
// semáforo cuando se le pasa el visor.
function crearBucleLectorBarras(video, opciones = {}) {
  if (!window.EscaneoBarras || typeof window.EscaneoBarras.crearLector !== "function") {
    throw errorLectorBarras(window.tSeguro("js.porteria.lector_barras_no_cargado"));
  }
  const {
    detector = null,
    validarTexto = null,
    alResultado = null,
    alValor = null,
    alError = null,
    intervalo = INTERVALO_LECTURA_MS,
    visor = null,
    decodificarQr = null,
  } = opciones;
  let lector;
  try {
    lector = window.EscaneoBarras.crearLector({ video, detector, validarTexto, decodificarQr });
  } catch (err) {
    throw errorLectorBarras(window.tSeguro("js.porteria.lector_barras_no_crear"), err);
  }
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
            rechazar(new Error(window.tSeguro("js.porteria.lector_barras_timeout")));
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
        if (resultado.valor && alValor && !pausado && !detenido) {
          const texto = String(resultado.valor);
          const ahora = Date.now();
          const repetido = texto === ultimoValor && ahora - ultimoValorMs < DEDUPE_LECTURA_MS;
          if (!repetido) {
            ultimoValor = texto;
            ultimoValorMs = ahora;
            try {
              const retorno = alValor(texto);
              if (retorno && typeof retorno.then === "function") {
                retorno.catch(err => console.error("procesar lectura de barras:", err));
              }
            } catch (err) {
              console.error("procesar lectura de barras:", err);
            }
          }
        }
        if (visor && !detenido && !pausado) {
          if (resultado.valor) {
            // Espera a que un posible cierre o pausa se aplique antes de repintar;
            // si el visor sigue activo, el semáforo vuelve a rojo aunque estuviera oculto.
            Promise.resolve().then(() => {
              if (!detenido && !pausado) fijarIndicadorCamara(visor, "rojo");
            });
          } else if (resultado.motivo !== "ocupado") {
            actualizarIndicadorCamaraResultado(visor, resultado);
          }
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

// Fallback local si falta camara_dispositivo.js; ver camara_dispositivo.js.
function restriccionesVideoCamara(opciones = {}, usarAutomatica = false, idCamara = null) {
  const modulo = window.CamaraDispositivo;
  if (modulo && typeof modulo.restriccionesVideoCamara === "function") {
    return modulo.restriccionesVideoCamara(opciones, usarAutomatica, idCamara);
  }
  const id = usarAutomatica
    ? ""
    : (idCamara === null || idCamara === undefined ? leerCamaraGuardada() : idCamara);
  if (id) return { ...opciones, deviceId: { exact: String(id) } };
  if (opciones && opciones.facingMode !== undefined) return { ...opciones };
  return { ...opciones, facingMode: { ideal: "environment" } };
}

function esErrorCamaraNoDisponible(err) {
  const modulo = window.CamaraDispositivo;
  if (modulo && typeof modulo.esErrorCamaraNoDisponible === "function") {
    return modulo.esErrorCamaraNoDisponible(err);
  }
  const nombre = err && err.name ? String(err.name) : "";
  if (nombre) {
    return nombre === "OverconstrainedError" || nombre === "NotFoundError";
  }
  const texto = String(err && err.message ? err.message : err || "");
  return texto.includes("OverconstrainedError") || texto.includes("NotFoundError");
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

function urlHtml5Qrcode() {
  return window.RecursoEstatico
    && typeof window.RecursoEstatico.urlMeta === "function"
    ? window.RecursoEstatico.urlMeta("vie-html5-qrcode")
    : "";
}
let promesaHtml5Qrcode = null;

// La librería QR pesa más que el resto de la página: se carga como recurso local
// versionado desde <meta> al abrir la cámara, no al cargar portería. Un fallo deja
// reintentar en el próximo clic.
function cargarHtml5Qrcode() {
  if (typeof Html5Qrcode === "function") return Promise.resolve();
  if (promesaHtml5Qrcode) return promesaHtml5Qrcode;
  const url = urlHtml5Qrcode();
  if (!url) {
    const error = new Error(window.tSeguro("js.porteria.lector_qr_no_cargar"));
    error.name = "LectorQrError";
    return Promise.reject(error);
  }
  promesaHtml5Qrcode = cargarScript(url, {
    validar: () => typeof Html5Qrcode === "function",
    errorInvalido: window.tSeguro("js.porteria.lector_qr_no_disponible"),
  }).catch((err) => {
    promesaHtml5Qrcode = null;
    console.error("cargar lector QR:", err);
    const error = new Error(window.tSeguro("js.porteria.lector_qr_no_cargar"));
    error.name = "LectorQrError";
    throw error;
  });
  return promesaHtml5Qrcode;
}

let promesaJsQr = null;

function urlJsQr() {
  return window.RecursoEstatico
    && typeof window.RecursoEstatico.urlMeta === "function"
    ? window.RecursoEstatico.urlMeta("vie-jsqr")
    : "";
}

function cargarJsQr() {
  if (typeof window.jsQR === "function") return Promise.resolve();
  if (promesaJsQr) return promesaJsQr;
  const url = urlJsQr();
  if (!url) {
    const error = new Error(window.tSeguro("js.porteria.lector_qr_no_cargar"));
    error.name = "LectorQrError";
    return Promise.reject(error);
  }
  promesaJsQr = cargarScript(url, {
    validar: () => typeof window.jsQR === "function",
    errorInvalido: window.tSeguro("js.porteria.lector_qr_no_disponible"),
  }).catch((err) => {
    promesaJsQr = null;
    console.error("cargar lector QR jsQR:", err);
    throw err;
  });
  return promesaJsQr;
}

function textoQrDeResultado(qr) {
  if (!qr) return "";
  // Los QR de los visores son texto; `data` conserva UTF-8. El respaldo binario
  // mantiene cada byte como Latin-1; la cámara de documentos comparte este helper.
  const api = window.Identificacion;
  if (api && typeof api.textoQrDeVisor === "function") return api.textoQrDeVisor(qr);
  if (typeof qr.data === "string" && qr.data) return qr.data;
  const bytes = qr.binaryData;
  if (bytes && typeof bytes.length === "number" && bytes.length) {
    let texto = "";
    for (let i = 0; i < bytes.length; i += 4096) {
      const trozo = Array.prototype.slice.call(bytes, i, i + 4096);
      texto += String.fromCharCode.apply(null, trozo);
    }
    return texto;
  }
  return "";
}

const MS_ENTRE_QR_ESTABILIZADO = 300;

// Decodifica QR sobre el cuadro estabilizado cuando no hay BarcodeDetector nativo
// de QR (donde html5-qrcode lee el vídeo directo). Solo actúa con el modo activo
// y como máximo una vez cada 300 ms por lector para no competir con el principal.
// `memoria` es un objeto por bucle de escaneo: `{ ultima }`.
async function decodificarQrEstabilizado(canvas, memoria = null) {
  if (!canvas || typeof canvas.width !== "number" || !canvas.width) return "";
  const api = window.EstabilizacionImagen;
  if (!api || typeof api.estabilizacionActiva !== "function" || !api.estabilizacionActiva()) return "";
  const registro = memoria && typeof memoria === "object" ? memoria : { ultima: 0 };
  const ahora = Date.now();
  if (ahora - (registro.ultima || 0) < MS_ENTRE_QR_ESTABILIZADO) return "";
  try {
    if (window.Identificacion && typeof window.Identificacion.cargarJsQR === "function") {
      await window.Identificacion.cargarJsQR();
    } else {
      await cargarJsQr();
    }
  } catch (err) {
    console.warn("cargar jsQR para QR estabilizado:", err);
    return "";
  }
  if (typeof window.jsQR !== "function") return "";
  // El limitador cubre también los fallos de contexto/lectura del canvas una
  // vez cargado jsQR, para no reintentar en cada pasada del bucle.
  registro.ultima = Date.now();
  let contexto = null;
  try {
    contexto = canvas.getContext("2d", { willReadFrequently: true });
  } catch (err) {
    contexto = null;
  }
  if (!contexto) return "";
  let imagen = null;
  try {
    imagen = contexto.getImageData(0, 0, canvas.width, canvas.height);
  } catch (err) {
    return "";
  }
  try {
    const qr = window.jsQR(imagen.data, canvas.width, canvas.height, { inversionAttempts: "dontInvert" });
    return textoQrDeResultado(qr);
  } catch (err) {
    console.debug("jsQR sobre cuadro estabilizado:", err);
    return "";
  }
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
  // Devuelve true si la entrega se inició (aunque alEscanear sea async) y false
  // si se ignoró por cierre, pausa, vacío o duplicado dentro del dedupe.
  function entregarLectura(texto) {
    if (detenido || pausaPendiente) return false;
    const limpio = String(texto || "").trim();
    if (!limpio) return false;
    const ahora = Date.now();
    if (limpio === ultimaLectura && ahora - ultimaLecturaMs < DEDUPE_LECTURA_MS) return false;
    ultimaLectura = limpio;
    ultimaLecturaMs = ahora;
    let retorno;
    try {
      retorno = alEscanear(limpio);
    } catch (err) {
      console.error("procesar lectura de cámara:", err);
      return false;
    }
    if (retorno && typeof retorno.then === "function") {
      retorno.catch(err => console.error("procesar lectura de cámara:", err));
    }
    return retorno !== false;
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
  function limpiarVisor() {
    const cont = document.getElementById(contenedorId);
    if (cont) cont.replaceChildren();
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
    if (!cont) return;
    cont.querySelectorAll("video").forEach((video) => {
      if (video.srcObject === stream) {
        try { video.pause(); } catch (err) { /* el video pudo ser reemplazado */ }
        video.srcObject = null;
      }
    });
    limpiarVisor();
  }
  function abortarArranqueDirecto() {
    if (bucle) {
      bucle.detener();
      bucle = null;
    }
    detenerStreamDirecto();
    limpiarVisor();
    asignarEscaner(null);
    ocultarIndicadorCamara(visor);
  }
  const lector = {
    async pause(pausarVideo = true) {
      pausaPendiente = true;
      if (bucle) bucle.pausar();
      ocultarIndicadorCamara(visor);
      if (qr && typeof qr.pause === "function") return qr.pause(pausarVideo);
    },
    async resume() {
      pausaPendiente = false;
      if (qr && typeof qr.resume === "function") await qr.resume();
      if (bucle) bucle.reanudar();
      if (bucle && !detenido) fijarIndicadorCamara(visor, "rojo");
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
  async function prepararLecturaCamara(video) {
    try {
      aplicarControlesCamaraDeVideo(video);
      activarZoomCamara(visor);
    } catch (err) {
      console.error("preparar controles de cámara:", err);
    }
    fijarIndicadorCamara(visor, "rojo");
    return crearDetectorCodigo([...formatosBarrasDetector(), "qr_code"]);
  }
  // Lanza si no se puede crear el lector. La rama directa propaga el error para
  // abortar el arranque; la rama html5-qrcode lo captura y conserva su lector QR.
  function iniciarBucleCamara(video, detector, extras = {}) {
    bucle = crearBucleLectorBarras(video, {
      detector,
      validarTexto,
      alResultado,
      alError,
      visor,
      decodificarQr: extras.decodificarQr || null,
      alValor: (texto) => entregarLectura(texto),
    });
    if (pausaPendiente) bucle.pausar();
    bucle.iniciar();
  }
  let aviso = "";
  if (!window.EscaneoBarras || typeof window.EscaneoBarras.crearLector !== "function") {
    throw errorLectorBarras(window.tSeguro("js.porteria.lector_barras_no_cargado"));
  }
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
        throw new Error(window.tSeguro("js.porteria.camara_https_o_localhost"));
      }
      const inicio = await iniciarConCamaraSeleccionada(
        restricciones => navigator.mediaDevices.getUserMedia({ video: restricciones, audio: false }),
        RESOLUCION_IDEAL_CAMARA
      );
      streamDirecto = inicio.resultado;
      if (!streamDirecto) throw new Error(window.tSeguro("js.porteria.camara_stream_no_obtener"));
      const streamInicial = streamDirecto;
      if (detenido) {
        abortarArranqueDirecto();
        return { escaner: null, aviso: "" };
      }
      const video = document.createElement("video");
      video.playsInline = true;
      video.muted = true;
      video.srcObject = streamDirecto;
      const cont = document.getElementById(contenedorId);
      if (!cont) throw new Error(window.tSeguro("js.porteria.camara_visor_no_encontrado"));
      cont.replaceChildren(video);
      let errorPlay = null;
      try {
        await video.play();
      } catch (err) {
        errorPlay = err;
      }
      if (detenido || errorPlay || streamDirecto !== streamInicial || !video.isConnected) {
        if (streamDirecto === streamInicial) detenerStreamDirecto();
        else if (streamInicial && typeof streamInicial.getTracks === "function") {
          streamInicial.getTracks().forEach(track => track.stop());
        }
        if (video.isConnected) limpiarVisor();
        asignarEscaner(null);
        ocultarIndicadorCamara(visor);
        if (!detenido && errorPlay && errorPlay.name !== "AbortError") throw errorPlay;
        return { escaner: null, aviso: "" };
      }
      const detector = await prepararLecturaCamara(video);
      if (detenido) {
        abortarArranqueDirecto();
        return { escaner: null, aviso: "" };
      }
      if (!detector && qrRequerido) aviso = AVISO_QR_PARCIAL;
      // EscaneoBarras.crearLector acepta detector null y sigue con su lector Code128.
      // La rama directa no tiene un motor QR independiente: si el bucle no se
      // crea, se aborta el arranque para avisar al llamador en lugar de dejar la
      // cámara abierta sin lector. La rama html5 puede seguir solo con su QR.
      iniciarBucleCamara(video, detector);
      const avisoRestauracion = await promesaRestauracion;
      if (detenido) {
        abortarArranqueDirecto();
        return { escaner: null, aviso: "" };
      }
      aviso = [inicio.aviso, aviso, avisoRestauracion].filter(Boolean).join(" ");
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
    if (video) {
      try {
        const detector = await prepararLecturaCamara(video);
        if (detenido) {
          asignarEscaner(null);
          await cerrarQrActivo();
          return { escaner: null, aviso: "" };
        }
        if (!detector && qrRequerido) aviso = [aviso, AVISO_QR_PARCIAL].filter(Boolean).join(" ");
        const memoriaQr = { ultima: 0 };
        iniciarBucleCamara(video, detector, {
          decodificarQr: (canvas) => decodificarQrEstabilizado(canvas, memoriaQr),
        });
      } catch (err) {
        if (bucle) {
          bucle.detener();
          bucle = null;
        }
        console.error("lector de barras en visor:", err);
        aviso = [aviso, AVISO_BARRAS_PARCIAL].filter(Boolean).join(" ");
      }
    } else {
      aviso = [aviso, AVISO_BARRAS_PARCIAL].filter(Boolean).join(" ");
    }
    return { escaner: lector, aviso };
  } catch (err) {
    // Si el visor se cerró mientras el arranque estaba en curso, no dejar la
    // cámara ni el lector fantasma registrados en el llamador.
    await cerrarQrActivo();
    abortarArranqueDirecto();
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
    agregarOpcionCamara(select, camara.deviceId, camara.label || window.tSeguro("js.porteria.camara_n", {indice: indice + 1}));
    if (camara.deviceId === guardada) encontrada = true;
  });
  const hayDispositivos = select.options.length > 1;
  if (guardada && !encontrada) {
    select.value = "";
    avisoConfigCamara(window.tSeguro("js.porteria.camara_guardada_no_disponible"));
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

function hayCasillaEstabilizacion() {
  const casilla = document.getElementById("config-camara-estabilizacion");
  return Boolean(casilla && !casilla.disabled && apiEstabilizacionImagen());
}

function hayCasillaPreferencias() {
  return hayCasillaRestauracion() || hayCasillaEstabilizacion();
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
    permitir.textContent = window.tSeguro("config_camara.permitir");
    delete permitir.dataset.accion;
  }
  avisoConfigCamara("");
  estadoConfigCamara(window.tSeguro("js.porteria.comprobando_camaras"));
  if (!navigator.mediaDevices || typeof navigator.mediaDevices.enumerateDevices !== "function") {
    sincronizarConfigPreferencias();
    estadoConfigCamara(window.tSeguro("js.porteria.camara_requiere_https")
      + (hayCasillaPreferencias() ? TEXTO_GUARDAR_SOLO_PREFERENCIAS : ""));
    finalizarCargaCamaras(form, guardar, hayCasillaPreferencias());
    return;
  }
  let camaras;
  try {
    camaras = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "videoinput");
  } catch (err) {
    console.error("enumerar cámaras:", err);
    if (generacion !== generacionCamaras || !dialogo.open) return;
    sincronizarConfigPreferencias();
    estadoConfigCamara(window.tSeguro("js.porteria.no_acceder_camara")
      + (hayCasillaPreferencias() ? TEXTO_GUARDAR_SOLO_PREFERENCIAS : ""));
    if (permitir) {
      permitir.textContent = window.tSeguro("js.porteria.reintentar");
      permitir.dataset.accion = "reintentar";
      permitir.hidden = false;
    }
    finalizarCargaCamaras(form, guardar, hayCasillaPreferencias());
    return;
  }
  if (generacion !== generacionCamaras || !dialogo.open) return;
  const info = pintarListaCamaras(camaras);
  const faltaPermiso = !info.hayDispositivos || info.hayEtiquetasVacias;
  if (permitir) {
    if (trasPermiso && !info.hayDispositivos) {
      permitir.textContent = window.tSeguro("js.porteria.reintentar");
      permitir.dataset.accion = "reintentar";
      permitir.hidden = false;
    } else if (faltaPermiso) {
      permitir.hidden = false;
    }
  }
  if (!info.hayDispositivos) {
    estadoConfigCamara(trasPermiso
      ? window.tSeguro("js.porteria.ninguna_camara")
      : window.tSeguro("js.porteria.permite_ver_camaras"));
  } else if (info.hayEtiquetasVacias) {
    const total = select ? select.options.length - 1 : 0;
    estadoConfigCamara(total === 1
      ? window.tSeguro("js.porteria.una_camara_con_nombre")
      : window.tSeguro("js.porteria.varias_camaras_con_nombres", {total}));
  } else {
    const total = select ? select.options.length - 1 : 0;
    estadoConfigCamara(total === 1 ? window.tSeguro("js.porteria.una_camara") : window.tSeguro("js.porteria.varias_camaras", {total}));
  }
  // Habilitar Guardar si hay cámara o alguna casilla de preferencias para cambiarla.
  finalizarCargaCamaras(form, guardar, info.hayDispositivos || Boolean(leerCamaraGuardada()) || hayCasillaPreferencias());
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
    sincronizarConfigPreferencias();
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
      sincronizarConfigPreferencias();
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
    const estabilizacion = document.getElementById("config-camara-estabilizacion");
    if (restauracionIa) {
      restauracionIa.addEventListener("change", () => {
        restauracionIa.dataset.editado = "1";
      });
    }
    if (estabilizacion) {
      estabilizacion.addEventListener("change", () => {
        estabilizacion.dataset.editado = "1";
      });
    }
    if (cerrar) cerrar.addEventListener("click", () => dialogo.close());
    if (cancelar) cancelar.addEventListener("click", () => dialogo.close());
    if (select) select.addEventListener("change", () => avisoConfigCamara(""));
    if (form) {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        if ((guardar && guardar.disabled) || form.getAttribute("aria-busy") === "true") return;
        // Guardar sigue disponible sin cámara para aplicar los cambios de las
        // preferencias; si el selector está deshabilitado no se toca la cámara.
        const preferenciaActual = estadoRestauracionIa().activa;
        const preferenciaEstActual = preferenciaEstabilizacionActiva();
        if (restauracionIa && restauracionIa.disabled
          && restauracionIa.checked !== preferenciaActual) {
          avisoConfigCamara(window.tSeguro("js.porteria.restauracion_no_cambiar"), true);
          return;
        }
        if (estabilizacion && estabilizacion.disabled
          && estabilizacion.checked !== preferenciaEstActual) {
          avisoConfigCamara(window.tSeguro("js.porteria.estabilizacion_no_cambiar"), true);
          return;
        }
        if (restauracionIa && !restauracionIa.disabled
          && restauracionIa.checked !== preferenciaActual
          && !guardarPreferenciaRestauracionIa(restauracionIa.checked)) {
          avisoConfigCamara(window.tSeguro("js.porteria.no_guardar_restauracion"), true);
          return;
        }
        if (estabilizacion && !estabilizacion.disabled
          && estabilizacion.checked !== preferenciaEstActual
          && !guardarPreferenciaEstabilizacion(estabilizacion.checked)) {
          avisoConfigCamara(window.tSeguro("js.porteria.no_guardar_estabilizacion"), true);
          return;
        }
        const camaraDisponible = Boolean(select && !select.disabled);
        if (camaraDisponible && select.value !== leerCamaraGuardada()
          && !guardarCamaraSeleccionada(select.value)) {
          avisoConfigCamara(window.tSeguro("js.porteria.no_guardar_preferencia"), true);
          return;
        }
        if (restauracionIa) delete restauracionIa.dataset.editado;
        if (estabilizacion) delete estabilizacion.dataset.editado;
        sincronizarConfigEstabilizacion();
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
        estadoConfigCamara(window.tSeguro("js.porteria.permitiendo_camara"));
        avisoConfigCamara("");
        try {
          const stream = await navigator.mediaDevices.getUserMedia({ video: true });
          if (generacion !== generacionCamaras || !dialogo.open) {
            stream.getTracks().forEach(track => track.stop());
            if (dialogo.open) {
              permitir.disabled = false;
              estadoConfigCamara(window.tSeguro("js.porteria.comprobando_camaras"));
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
            estadoConfigCamara(window.tSeguro("js.porteria.sin_permiso_camara"));
          } else if (nombre === "NotFoundError") {
            sincronizarConfigPreferencias();
            estadoConfigCamara(window.tSeguro("js.porteria.ninguna_camara")
              + (hayCasillaPreferencias() ? TEXTO_GUARDAR_SOLO_PREFERENCIAS : ""));
            permitir.hidden = true;
            if (select) select.disabled = true;
            if (guardar) guardar.disabled = !hayCasillaPreferencias();
            if (cerrar) cerrar.focus();
          } else {
            estadoConfigCamara(window.tSeguro("js.porteria.no_acceder_camara"));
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
      if (estabilizacion) delete estabilizacion.dataset.editado;
      sincronizarConfigPreferencias();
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
      const claveEst = claveEstabilizacionImagen();
      const esRestauracion = e.key === null || e.key === claveRestauracionIa();
      const esEstabilizacion = e.key === null || (Boolean(claveEst) && e.key === claveEst);
      if (!esRestauracion && !esEstabilizacion) return;
      if (esRestauracion) {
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
      }
      if (esEstabilizacion) {
        const casilla = document.getElementById("config-camara-estabilizacion");
        if (!dialogo.open || !casilla || !casilla.dataset.editado) {
          sincronizarConfigEstabilizacion();
        }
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
    if (err && err.name === "AbortError") return window.tSeguro("js.porteria.tiempo_espera") + AVISO_SIN_CONEXION;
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
    if (!j.package || !j.package.uuid) {
      show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
      return "terminal";
    }
    if (j.package.tercero) {
      if (!renderTercero(j.package, resultBody, tokenFirmado)) {  // reclamo con cédula: la foto ayuda a cotejar
        show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
        return "terminal";
      }
    } else {
      if (!renderPaquete(j, resultBody, tokenFirmado)) {
        show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
        return "terminal";
      }
    }
    resultCard.classList.remove("hidden");
    guiarA(resultCard, true);
  } else {
    const v = j.visit;
    if (!v) {
      show('<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>');
      return "terminal";
    }
    const personaLegible = htmlNombrePersona(v.visitor_nombres, v.visitor_apellidos, v.visitor_name);
    const quien = personaLegible + ' (' + esc(v.visitor_role_label || v.visitor_role) + ')';
    const destino = textoDestino(v.tower, v.apartment, {conEtiquetas: true});
    show('<p class="alert ok">' + esc(j.message) + '</p>' +
      '<p>' + quien + '<br>' +
      esc(v.subject) + (destino ? '<br>' + esc(destino) : '') +
      (v.id_number ? '<br>' + esc(window.tSeguro("js.porteria.id")) + ': ' + esc(etiquetaTipoDocumento(v.id_tipo)) + ' ' + esc(v.id_number) : '') + '</p>');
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
const TEXTO_ENTREGA_SIN_QR = window.tSeguro("js.porteria.entrega_sin_qr_texto");
const TEXTO_TERCERO_CON_QR = window.tSeguro("js.porteria.tercero_con_qr_texto");
const TITULO_ENTREGA_SIN_QR = window.tSeguro("js.porteria.entrega_sin_qr_titulo");
const TITULO_TERCERO_CON_QR = window.tSeguro("js.porteria.tercero_con_qr_titulo");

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
  no.textContent = window.tSeguro("js.porteria.no_acepto");
  const si = document.createElement("button");
  si.type = "button";
  si.textContent = window.tSeguro("js.porteria.acepto_entrega");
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
      mostrarErrorEntrega(contenedor, window.tSeguro("js.porteria.error_conexion"));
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

function htmlFotoPaquete(p) {
  return p.photo_data_uri
    ? '<button type="button" class="pkg-preview-boton" data-ampliar-imagen data-imagen-alt="' + esc(window.tSeguro("js.porteria.foto_paquete_alt")) + '" aria-label="' + esc(window.tSeguro("js.porteria.ampliar_foto_paquete_alt")) + '">' +
      '<img src="' + esc(p.photo_data_uri) + '" class="pkg-preview" alt="">' +
      '</button>'
    : '<p class="hint">' + esc(window.tSeguro("js.porteria.sin_foto_paquete")) + '</p>';
}

function htmlCodigoPaquete(p, notaHtml = "") {
  const partes = [];
  if (p.short_code) partes.push('<span class="mono">' + esc(p.short_code) + '</span>');
  if (p.numero_guia) partes.push(esc(window.tSeguro("paquetes.guia_label")) + ' ' + esc(p.numero_guia));
  if (notaHtml) partes.push(notaHtml);
  return partes.length ? '<p class="pkg-datos pkg-datos-codigo">' + partes.join(' · ') + '</p>' : '';
}

function renderPaquete(j, box, token) {
  if (!box) return false;
  const p = j.package || {};
  if (!p.uuid) {
    box.innerHTML = '<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>';
    return false;
  }
  const foto = htmlFotoPaquete(p);
  const codigo = htmlCodigoPaquete(p);
  const recibido = formatearFechaHora(p.created_at);
  if (!j.residente || typeof j.residente !== "object" || Array.isArray(j.residente)) {
    box.innerHTML = '<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>';
    return false;
  }
  const residente = j.residente;
  const cfg = configuracionConjunto();
  const nombreResidente = String(residente.nombre ?? "").trim();
  const faltaDestino = String(residente.apartment ?? "").trim() === ""
    || (cfg.usaTorre && String(residente.tower ?? "").trim() === "");
  if (!nombreResidente || faltaDestino) {
    box.innerHTML = '<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>';
    return false;
  }
  const destino = textoDestino(residente.tower, residente.apartment, {conEtiquetas: true});
  // confirm() es texto plano: se quitan controles y se colapsan espacios, sin
  // escapar entidades HTML.
  const destinoConfirmacion = textoDialogo(destino);
  const nombreConfirmacion = textoDialogo(nombreResidente);
  box.innerHTML =
    codigo +
    '<p class="pkg-datos"><strong>' + esc(nombreResidente) + '</strong>' + (destino ? ' · ' + esc(destino) : '') +
    (p.description ? '<br>' + esc(p.description) : '') + '</p>' +
    (recibido ? '<p class="pkg-datos pkg-datos-meta">' + esc(window.tSeguro("residente.recibido")) + ': ' + esc(recibido) + '</p>' : '') +
    foto +
    (token ? '<p class="hint">' + esc(window.tSeguro("js.porteria.reclamo_qr_evidencia")) + '</p>' : '') +
    '<button id="btn-entregar" type="button">' + esc(window.tSeguro("js.porteria.marcar_entregado")) + '</button>';
  enlazarEntregar(
    p.uuid,
    box,
    window.tSeguro("js.porteria.paquete_entregado_confirmar"),
    window.tSeguro("js.porteria.confirmar_entrega_qr", {
      nombre: nombreConfirmacion,
      destino: destinoConfirmacion ? " (" + destinoConfirmacion + ")" : "",
    }),
    token
  );
  return true;
}

function tipoDocumentoPorDefecto() {
  if (typeof window.tipoPorDefectoDocumento === "function") {
    const tipo = window.tipoPorDefectoDocumento();
    if (tipo) return tipo;
  }
  if (window.Identificacion && typeof window.Identificacion.tipoPorDefecto === "function") {
    return window.Identificacion.tipoPorDefecto();
  }
  return "";
}

function etiquetaTipoDocumento(tipo) {
  const tSeguro = (clave) => (
    typeof window.tSeguro === "function" ? window.tSeguro(clave) : ""
  );
  if (typeof window.etiquetaTipoDePagina === "function") {
    const etiqueta = window.etiquetaTipoDePagina(tipo);
    if (etiqueta) return etiqueta;
  }
  if (window.Identificacion && typeof window.Identificacion.etiquetaTipo === "function") {
    const etiqueta = window.Identificacion.etiquetaTipo(tipo);
    if (etiqueta) return etiqueta;
  }
  const codigo = String(tipo || "").trim().toUpperCase();
  if (/^[A-Z0-9_]{1,8}$/.test(codigo)) {
    const clave = "doc.etiqueta." + codigo;
    const etiqueta = tSeguro(clave);
    if (typeof etiqueta === "string" && etiqueta && etiqueta !== clave) {
      return etiqueta;
    }
  }
  const generico = tSeguro("doc.documento_generico");
  return typeof generico === "string" && generico && generico !== "doc.documento_generico"
    ? generico
    : "";
}

function textoMetodoDocumento(metodo) {
  const clave = String(metodo || "").trim().toLowerCase();
  const tSeguro = (claveTexto) => (
    typeof window.tSeguro === "function" ? window.tSeguro(claveTexto) : ""
  );
  if (typeof window.etiquetaMetodoDePagina === "function") {
    const etiqueta = window.etiquetaMetodoDePagina(clave);
    if (typeof etiqueta === "string" && etiqueta.trim()) return etiqueta;
  }
  if (window.Identificacion && typeof Identificacion.etiquetaMetodo === "function") {
    const etiqueta = Identificacion.etiquetaMetodo(clave);
    if (typeof etiqueta === "string" && etiqueta.trim()) return etiqueta;
  }
  if (clave === "pdf417") return tSeguro("doc.metodo.pdf417");
  if (clave === "qr") return tSeguro("doc.metodo.qr");
  if (clave === "mrz") return tSeguro("doc.metodo.mrz");
  if (clave === "foto") return tSeguro("doc.metodo.foto");
  if (clave === "manual") return tSeguro("doc.metodo.manual");
  return tSeguro("doc.metodo.no_reconocido");
}

function renderTercero(p, box, token) {
  if (!box) return false;
  if (window.Identificacion) Identificacion.destruir(box);
  if (!p || !p.uuid) {
    box.innerHTML = '<p class="alert error">' + esc(MSG_RESPUESTA_INVALIDA) + '</p>';
    return false;
  }
  const quien = htmlNombrePersona(p.tercero_nombres, p.tercero_apellidos, p.nombre_tercero);
  const foto = htmlFotoPaquete(p);
  const codigo = htmlCodigoPaquete(p, '<span class="chip manual">' + esc(window.tSeguro("paquetes.no_registrado")) + '</span>');
  const destinoTexto = textoDestino(p.tower, p.apartment, {conEtiquetas: true});
  const destino = destinoTexto ? '<br>' + esc(destinoTexto) : '';
  const meta = [];
  if (p.tercero_celular) meta.push(esc(window.tSeguro("js.porteria.celular")) + ': ' + esc(p.tercero_celular));
  const recibido = formatearFechaHora(p.created_at);
  if (recibido) meta.push(esc(window.tSeguro("residente.recibido")) + ': ' + esc(recibido));
  const metaHtml = meta.length
    ? '<p class="pkg-datos pkg-datos-meta">' + meta.join(' · ') + '</p>'
    : '';
  box.innerHTML =
    codigo +
    '<p class="pkg-datos">' + quien + destino +
    (p.description ? '<br>' + esc(p.description) : '') + '</p>' + metaHtml + foto +
    (token ? '<p class="hint">' + esc(window.tSeguro("js.porteria.qr_manual_ayuda")) + '</p>' : '') +
    '<div data-id-tercero></div>' +
    '<button id="btn-entregar" type="button">' + esc(window.tSeguro("js.porteria.marcar_entregado")) + '</button>';
  const contenedorId = box.querySelector("[data-id-tercero]");
  const botonEntregar = box.querySelector("#btn-entregar");
  if (!contenedorId || !botonEntregar) return false;
  if (window.Identificacion) {
    Identificacion.montar(contenedorId, {
      campos: {
        numero: "cedula",
        tipo: "tipo_documento",
        metodo: "metodo_documento",
        firma: "firma_documento",
        foto: "foto_documento_b64",
      },
      etiqueta: window.tSeguro("js.porteria.documento_reclama"),
      obligatorio: true,
      conFoto: true,
      numeroId: "tercero-cedula",
      compararCon: {
        nombres: p.tercero_nombres || p.nombre_tercero || "",
        apellidos: p.tercero_apellidos || "",
      },
    });
  } else {
    contenedorId.innerHTML = '<div class="form"><label>' + esc(window.tSeguro("js.porteria.documento_reclama")) +
      '<input id="tercero-cedula" maxlength="30" autocomplete="off"></label></div>';
  }
  botonEntregar.addEventListener("click", async () => {
    let doc = null;
    try {
      doc = window.Identificacion
        ? Identificacion.leer(box)
        : {tipo: tipoDocumentoPorDefecto() || "CC", numero: (box.querySelector("#tercero-cedula") || {}).value || "", metodo: "manual", firma: "", contenido: ""};
    } catch (err) {
      console.error("leer identificación:", err);
    }
    if (!doc) {
      alert(window.tSeguro("js.comun.error_leer_id"));
      return;
    }
    const numero = String((doc && doc.numero) || "").trim();
    if (!numero) {
      if (window.Identificacion) Identificacion.marcarError(box, window.tSeguro("js.porteria.falta_numero_reclama"));
      else alert(window.tSeguro("js.porteria.digita_numero_reclama"));
      return;
    }
    const evidenciaOk = window.Identificacion
      ? Identificacion.evidenciaPresente(doc)
      : Boolean(doc.firma && doc.metodo && doc.metodo !== "manual");
    if (!evidenciaOk) {
      if (window.Identificacion) {
        Identificacion.marcarError(box, window.tSeguro("js.guarda.falta_evidencia"));
      } else {
        alert(window.tSeguro("js.guarda.falta_evidencia"));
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
        titulo = window.tSeguro("js.porteria.entrega_doc_titulo");
        mensaje = window.tSeguro("js.porteria.entrega_doc_codigo_msg", {
          metodo: textoMetodoDocumento(doc.metodo),
          tipo: etiquetaTipoDocumento(doc.tipo),
          numero,
        });
      } else if (porFoto) {
        titulo = window.tSeguro("js.porteria.entrega_doc_foto_titulo");
        mensaje = window.tSeguro("js.porteria.entrega_doc_foto_msg", {
          tipo: etiquetaTipoDocumento(doc.tipo),
          numero,
        });
      } else {
        alert(window.tSeguro("js.guarda.falta_evidencia"));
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
      window.tSeguro("js.porteria.entrega_doc_ok")
    );
  });
  return true;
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
