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
const pkgTerceroEmail = document.getElementById("pkg-tercero-email");
const pkgResidenteCorreoEstado = document.getElementById(
  "pkg-residente-correo-estado",
);
const pkgGuia = document.getElementById("pkg-guia");
const pkgCode = document.getElementById("pkg-code");
const formGuia = document.getElementById("guia-form");
const btnSubmitGuia = formGuia
  ? formGuia.querySelector('button[type="submit"]')
  : null;
const resumenGuia = document.getElementById("pkg-guia-resumen");
const resumenGuiaLive = document.getElementById("pkg-guia-resumen-live");
const escanerAcciones = document.getElementById("escaner-acciones");
const escanerGuiaTexto = document.getElementById("escaner-guia-texto");
const escanerMensaje = document.getElementById("escaner-mensaje");
const btnGuiaRegistrarError = document.getElementById(
  "btn-guia-registrar-error",
);
const botonesDestinoLector = document.querySelectorAll("[data-destino-lector]");
const bloquesLector = document.querySelectorAll("[data-bloque-lector]");
let destinoLector = "guia";
let procesandoLectorUsb = false;
let consultaPaqueteEnCurso = false;
let capturadorLectorUsb = null;

function esPunteroFino() {
  return (
    typeof window.matchMedia === "function" &&
    window.matchMedia("(pointer: fine)").matches
  );
}

function textoLectorUsbDestino(destino = destinoLector) {
  return destino === "entrega"
    ? TEXTOS_LECTOR_USB.entrega
    : TEXTOS_LECTOR_USB.guia;
}

function activarDestinoLector(
  destino,
  { anunciar = true, enfocar = false } = {},
) {
  if (destino !== "guia" && destino !== "entrega") return;
  const cambio = destino !== destinoLector;
  destinoLector = destino;
  if (cambio) {
    turnoConsultaEntrega += 1; // invalida una búsqueda de entrega en vuelo
    if (
      capturadorLectorUsb &&
      typeof capturadorLectorUsb.reiniciarDedupe === "function"
    ) {
      capturadorLectorUsb.reiniciarDedupe();
    }
  }
  if (destino === "entrega") detenerCamaraGuia();
  else
    detenerCamaraPkg().catch((err) =>
      console.error("cerrar escáner de entrega:", err),
    );
  botonesDestinoLector.forEach((btn) => {
    const activo = btn.dataset.destinoLector === destino;
    btn.classList.toggle("active", activo);
    btn.setAttribute("aria-pressed", String(activo));
  });
  bloquesLector.forEach((bloque) => {
    bloque.classList.toggle("hidden", bloque.dataset.bloqueLector !== destino);
  });
  if (anunciar) actualizarEstadoLectorUsb(textoLectorUsbDestino());
  if (enfocar) {
    const campo = destino === "entrega" ? pkgCode : pkgGuia;
    if (campo) {
      irAlResultado(campo);
      campo.focus({ preventScroll: true });
    }
  }
}
const MAX_GUIA =
  pkgGuia.hasAttribute("maxlength") && pkgGuia.maxLength > 0
    ? pkgGuia.maxLength
    : 40;
// Contrato con la plantilla: data-ir debe ser uno de estos valores.
const ACCION_REGISTRAR = "registrar";
const ACCION_ENTREGAR = "entregar";
const MSG_ESCANER_INVALIDA = window.tSeguro("js.porteria.respuesta_invalida");
const CLAVE_RECLAMO_DOCUMENTO = "js.paquetes.reclamo_documento";
function textoPerfilSeguro(campo) {
  if (typeof window.textoPerfilDePagina !== "function") return "";
  const valor = window.textoPerfilDePagina(campo);
  return typeof valor === "string" ? valor : "";
}
// Respaldo si app.js no está disponible; el perfil del país manda cuando existe.
function textoReclamoDocumento() {
  return (
    textoPerfilSeguro("texto_reclamo_documento") ||
    (typeof window.t === "function"
      ? window.t(CLAVE_RECLAMO_DOCUMENTO)
      : window.tSeguro(CLAVE_RECLAMO_DOCUMENTO))
  );
}
let debounceId = null;
let turnoBusquedaResidentes = 0; // invalida respuestas viejas de /api/residentes
let turnoConsultaEntrega = 0; // invalida consultas de entrega de un estado anterior
let consultandoEntrega = false; // un doble clic no repite POST /api/packages/scan

// Los campos ocultos del tercero llevan `required`: `disabled` los saca de la
// validación nativa para que no bloqueen el envío de un paquete de residente.
function aplicarBloqueTercero() {
  const tercero = pkgEsTercero.checked;
  pkgBloqueResidente.classList.toggle("hidden", tercero);
  pkgBloqueTercero.classList.toggle("hidden", !tercero);
  pkgBloqueTercero.querySelectorAll("input").forEach((input) => {
    input.disabled = !tercero;
  });
}
pkgEsTercero.addEventListener("change", aplicarBloqueTercero);
aplicarBloqueTercero();

// La cuenta del residente solo se anuncia como "con correo" o "sin correo";
// la dirección nunca viaja al DOM. `/api/residentes` entrega `tiene_email`.
function actualizarCorreoResidente(tieneEmail) {
  if (!pkgResidenteCorreoEstado) return;
  if (tieneEmail === null) {
    pkgResidenteCorreoEstado.hidden = true;
    pkgResidenteCorreoEstado.textContent = "";
    return;
  }
  pkgResidenteCorreoEstado.hidden = false;
  pkgResidenteCorreoEstado.textContent = window.t(
    tieneEmail
      ? "paquetes.residente_con_correo"
      : "paquetes.residente_sin_correo",
  );
}

function comprimirFoto(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      const max = 1000;
      let w = img.width,
        h = img.height;
      if (w > h && w > max) {
        h = Math.round((h * max) / w);
        w = max;
      } else if (h > max) {
        w = Math.round((w * max) / h);
        h = max;
      }
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      canvas.getContext("2d").drawImage(img, 0, 0, w, h);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL("image/jpeg", 0.7));
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error(window.t("js.paquetes.error_foto_lectura")));
    };
    img.src = url;
  });
}

// La vista previa es un disparador del visor; se oculta con su botón para no
// dejar un control enfocable sin imagen.
function alternarVistaPrevia(visible) {
  if (pkgPreviewBoton) pkgPreviewBoton.hidden = !visible;
}

async function cargarFoto(file, setter) {
  if (!file) return;
  try {
    const b64 = await comprimirFoto(file);
    setter(b64);
    if (pkgPreview) pkgPreview.src = b64;
    alternarVistaPrevia(true);
  } catch (err) {
    alert(err.message);
  }
}

const pkgFotoInput = document.getElementById("pkg-foto");
const pkgFotoCamara = document.getElementById("pkg-foto-camara");
const btnFotoPaquete = document.getElementById("btn-foto-paquete");
const btnGaleriaPaquete = document.getElementById("btn-galeria-paquete");
function alCambiarFotoPaquete(e) {
  const input = e.target;
  cargarFoto(input.files && input.files[0], (b64) => {
    pkgFotoB64 = b64;
  }).finally(() => {
    input.value = "";
  });
}
if (pkgFotoInput) pkgFotoInput.addEventListener("change", alCambiarFotoPaquete);
if (pkgFotoCamara)
  pkgFotoCamara.addEventListener("change", alCambiarFotoPaquete);
if (btnGaleriaPaquete && pkgFotoInput) {
  btnGaleriaPaquete.addEventListener("click", () => pkgFotoInput.click());
}
if (btnFotoPaquete && pkgFotoCamara && pkgFotoInput) {
  if (window.FotoCamara && typeof window.FotoCamara.activar === "function") {
    window.FotoCamara.activar({
      boton: btnFotoPaquete,
      inputCamara: pkgFotoCamara,
      inputArchivo: pkgFotoInput,
      alCapturar: (file) =>
        cargarFoto(file, (b64) => {
          pkgFotoB64 = b64;
        }),
      titulo: () => window.tSeguro("js.foto_camara.titulo_paquete"),
      ayuda: () => window.tSeguro("js.foto_camara.ayuda"),
      detenerEscaner: async () => {
        detenerCamaraGuia();
        await detenerCamaraPkg();
      },
    });
  } else {
    btnFotoPaquete.addEventListener("click", async () => {
      try {
        pkgFotoCamara.click();
      } catch (err) {
        console.error("abrir selector de foto:", err);
        return;
      }
      try {
        detenerCamaraGuia();
        await detenerCamaraPkg();
      } catch (err) {
        console.error("cerrar escáner tras foto:", err);
      }
    });
  }
}

// Visor de guía: usa el mismo motor de cámara, lector y semáforo que
// `#reader` y `#reader-pkg` (ver `iniciarEscanerAmbos` en porteria.js).
let escanerGuia = null;
let guiaIniciando = false;
let cierreGuiaPendiente = Promise.resolve();

function mostrarControlesGuiaActivos() {
  const abrir = document.getElementById("btn-cam-guia");
  const detener = document.getElementById("btn-detener-camara-guia");
  if (abrir) {
    abrir.disabled = true;
    abrir.setAttribute("aria-expanded", "true");
  }
  if (detener) detener.classList.remove("hidden");
  fijarIndicadorCamara("#reader-guia", "rojo");
}

function limpiarControlesGuia() {
  const detener = document.getElementById("btn-detener-camara-guia");
  const abrir = document.getElementById("btn-cam-guia");
  if (detener) detener.classList.add("hidden");
  if (abrir) {
    abrir.disabled = false;
    abrir.setAttribute("aria-expanded", "false");
  }
}

function vaciarVisorGuia() {
  const cont = document.getElementById("reader-guia");
  if (cont) cont.replaceChildren();
}

function detenerCamaraGuia() {
  const escaner = escanerGuia;
  if (!escaner && !guiaIniciando) {
    escanerGuia = null;
    limpiarControlesGuia();
    restaurarAyudaGuia();
    return;
  }
  ocultarZoomCamara("#reader-guia");
  ocultarAvisoCamara();
  ocultarIndicadorCamara("#reader-guia");
  escanerGuia = null;
  limpiarControlesGuia();
  if (escaner) {
    const cadena = cierreGuiaPendiente
      .then(() =>
        cerrarEscaner(escaner, {
          btnDetener: "#btn-detener-camara-guia",
          btnAbrir: "#btn-cam-guia",
          contenedor: "#reader-guia",
        }),
      )
      .catch((err) => console.error("cerrar escáner de guía:", err))
      .finally(() => {
        if (!escanerGuia) vaciarVisorGuia();
      });
    cierreGuiaPendiente = cadena;
    cadena
      .finally(() => {
        if (cierreGuiaPendiente === cadena)
          cierreGuiaPendiente = Promise.resolve();
      })
      .catch((err) => console.error("limpiar cierre de guía:", err));
  } else {
    vaciarVisorGuia();
  }
  restaurarAyudaGuia();
}

function ocultarAvisoGuia() {
  const aviso = document.getElementById("pkg-guia-aviso");
  if (!aviso) return;
  aviso.classList.add("hidden");
  aviso.textContent = ""; // que aria-describedby no anuncie un error anterior
}

function restaurarAyudaGuia() {
  const nodo = document.getElementById("pkg-guia-ayuda");
  if (nodo && nodo.dataset.textoAyuda)
    nodo.textContent = nodo.dataset.textoAyuda;
}

function mensajeErrorInicioGuia(err) {
  if (typeof esErrorLectorBarras === "function" && esErrorLectorBarras(err)) {
    return typeof TEXTO_ERROR_LECTOR_GUIA === "string"
      ? TEXTO_ERROR_LECTOR_GUIA
      : window.t("js.paquetes.lector_barras_error");
  }
  return window.t("js.paquetes.error_camara_guia", {
    detalle: mensajeErrorCamara(err),
  });
}

function mostrarErrorMejoraGuia() {
  const nodo = document.getElementById("pkg-guia-ayuda");
  if (!nodo) return;
  if (!nodo.dataset.textoAyuda) nodo.dataset.textoAyuda = nodo.textContent;
  nodo.textContent = window.t("js.paquetes.error_mejora_guia");
}

function mostrarAvisoGuia(texto) {
  const aviso = document.getElementById("pkg-guia-aviso");
  if (!aviso) return;
  const repetido =
    !aviso.classList.contains("hidden") && aviso.textContent === texto;
  aviso.classList.remove("hidden");
  aviso.textContent = texto;
  if (!repetido) irAlResultado(aviso); // un aviso nuevo lleva la vista; los rescaneos no la mueven
}

function normalizarGuia(texto) {
  return String(texto ?? "")
    .trim()
    .toUpperCase()
    .replace(/[^A-Z0-9-]/g, "");
}

function guiaEscaneadaValida(texto) {
  const valor = String(texto ?? "");
  if (valor.length > MAX_GUIA * 3) return false;
  const normalizada = normalizarGuia(valor);
  // Mínimo 6 para no aceptar lecturas parciales o ruido; si la etiqueta real es
  // más corta, el campo manual y el servidor admiten desde 1 carácter.
  return normalizada.length >= 6 && normalizada.length <= MAX_GUIA;
}

// El submit es la acción manual y el fallback de teclado; mientras el panel
// ofrece Registrar/Entregar, se oculta para no competir con esas acciones.
function mostrarSubmitGuia(visible) {
  if (btnSubmitGuia) btnSubmitGuia.classList.toggle("hidden", !visible);
}

// La fuente de verdad es #pkg-guia; este resumen solo la refleja en la tarjeta
// de registro. La región viva empieza vacía para no anunciar la carga inicial.
function refrescarResumenGuia({ anunciar = true } = {}) {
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
    const texto = guia
      ? textoConGuiaLive.replace("{guia}", guia)
      : textoSinGuiaLive;
    if (resumenGuiaLive.textContent !== texto)
      resumenGuiaLive.textContent = texto;
  }
}

if (resumenGuia) {
  resumenGuia.addEventListener("click", (e) => {
    const enlace =
      e.target instanceof Element
        ? e.target.closest("[data-guia-cambiar]")
        : null;
    if (!enlace) return;
    e.preventDefault();
    ocultarOpcionesGuia(); // editar la guía invalida el panel que la mostraba
    activarDestinoLector("guia", { anunciar: false });
    irAlResultado(pkgGuia);
    pkgGuia.select();
  });
}
botonesDestinoLector.forEach((btn) => {
  btn.addEventListener("click", () =>
    activarDestinoLector(btn.dataset.destinoLector, {
      enfocar: esPunteroFino(),
    }),
  );
});
if (pkgGuia) {
  pkgGuia.addEventListener("focus", () => {
    if (destinoLector !== "guia")
      activarDestinoLector("guia", { anunciar: false });
  });
}
if (pkgCode) {
  pkgCode.addEventListener("focus", () => {
    if (destinoLector !== "entrega")
      activarDestinoLector("entrega", { anunciar: false });
  });
}
refrescarResumenGuia({ anunciar: false });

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
  if (btnGuiaRegistrarError)
    btnGuiaRegistrarError.classList.toggle("hidden", !ofrecerRegistro);
  mostrarSubmitGuia(true); // ante un error vuelve la acción manual
}

// Deja la guía normalizada en el campo, muestra las acciones y detiene la cámara.
// Devuelve true si la guía quedó lista; el submit lo usa para devolver el foco al campo.
// `desdeCamara` evita mover la vista cuando el detector repite el mismo código y
// `enfocarAccion` deja el foco en «Registrar paquete» al confirmar la guía ya visible.
function mostrarOpcionesGuia(
  texto,
  { desdeCamara = false, enfocarAccion = false } = {},
) {
  if (!escanerAcciones) return false;
  const guia = normalizarGuia(texto);
  // Invalida la consulta en vuelo aunque la guía no cambie; las ramas de reset
  // la invalidan otra vez a través de ocultarOpcionesGuia().
  turnoConsultaEntrega += 1;
  if (!guia) {
    ocultarOpcionesGuia();
    mostrarAvisoGuia(window.t("js.paquetes.digita_guia"));
    return false;
  }
  if (guia.length > MAX_GUIA) {
    ocultarOpcionesGuia();
    mostrarAvisoGuia(window.t("js.paquetes.guia_larga", { max: MAX_GUIA }));
    return false;
  }
  const mostrada = String(escanerAcciones.dataset.guia ?? "");
  const mismoValor =
    !escanerAcciones.classList.contains("hidden") && guia === mostrada;
  pkgGuia.value = guia; // lo mostrado y lo que se envía quedan iguales
  refrescarResumenGuia();
  ocultarAvisoGuia();
  limpiarMensajeEscaner();
  mostrarSubmitGuia(false); // justo antes de mostrar el panel
  if (mismoValor) {
    detenerCamaraGuia(); // un escaneo nuevo siempre cierra la cámara
    if (!desdeCamara) {
      const accion = enfocarAccion
        ? escanerAcciones.querySelector('[data-ir="' + ACCION_REGISTRAR + '"]')
        : null;
      irAlResultado(accion || escanerAcciones);
    }
    return true; // los callbacks en vuelo no repiten scroll ni foco
  }
  const box = document.getElementById("pkg-entrega");
  if (box) {
    if (window.Identificacion) Identificacion.destruir(box);
    box.replaceChildren(); // el resultado anterior era de otra guía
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
  refrescarResumenGuia({ anunciar: false }); // el lector ya sigue el campo; no repetir cada tecla
  if (!escanerAcciones || escanerAcciones.classList.contains("hidden")) {
    mostrarSubmitGuia(true);
    return;
  }
  if (
    normalizarGuia(pkgGuia.value) !== String(escanerAcciones.dataset.guia ?? "")
  )
    ocultarOpcionesGuia();
});

if (formGuia)
  formGuia.addEventListener("submit", (e) => {
    e.preventDefault();
    if (!mostrarOpcionesGuia(pkgGuia.value, { enfocarAccion: true }))
      pkgGuia.focus({ preventScroll: true });
  });

if (escanerAcciones)
  escanerAcciones.addEventListener("click", (e) => {
    const boton =
      e.target instanceof Element ? e.target.closest("[data-ir]") : null;
    if (!boton) return;
    if (boton.dataset.ir === ACCION_REGISTRAR) irARegistrar();
    else if (boton.dataset.ir === ACCION_ENTREGAR) irAEntregar();
  });

function mensajeErrorCamara(err) {
  if (err && err.name === "LectorQrError") {
    return window.t("js.paquetes.error_camara_lector_qr");
  }
  const detalle = String(err);
  if (detalle.includes("NotAllowedError"))
    return window.t("js.paquetes.error_camara_permiso");
  if (detalle.includes("NotFoundError"))
    return window.t("js.paquetes.error_camara_ninguna");
  if (detalle.includes("NotReadableError"))
    return window.t("js.paquetes.error_camara_ocupada");
  if (detalle.includes("SecurityError"))
    return window.t("js.paquetes.error_camara_https");
  if (detalle.includes("OverconstrainedError"))
    return window.t("js.paquetes.error_camara_config");
  return window.t("js.paquetes.error_camara_iniciar");
}

async function iniciarCamaraGuia() {
  if (escanerGuia || guiaIniciando) return;
  guiaIniciando = true;
  try {
    if (cierreGuiaPendiente) await cierreGuiaPendiente;
    if (escanerGuia) return;
    ocultarAvisoGuia();
    ocultarAvisoCamara();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      limpiarControlesGuia();
      mostrarAvisoGuia(window.t("js.paquetes.camara_https_digita"));
      return;
    }
    if (
      typeof iniciarEscanerAmbos !== "function" ||
      typeof crearManejadorErroresEscaneo !== "function" ||
      typeof TEXTO_ERROR_ESCANEO_GUIA !== "string"
    ) {
      limpiarControlesGuia();
      mostrarAvisoGuia(window.t("js.paquetes.lector_camara_no_cargar"));
      return;
    }
    const reporteErrores = crearManejadorErroresEscaneo({
      etiqueta: "guía",
      alErrorResultado: () => mostrarErrorMejoraGuia(),
      alRecuperar: () => restaurarAyudaGuia(),
      alSuperarLimite: () => {
        detenerCamaraGuia();
        mostrarAvisoGuia(TEXTO_ERROR_ESCANEO_GUIA);
      },
    });
    try {
      const inicio = await iniciarEscanerAmbos(
        "reader-guia",
        { fps: 10, qrbox: 250 },
        (texto) => mostrarOpcionesGuia(texto, { desdeCamara: true }),
        (nuevo) => {
          escanerGuia = nuevo;
        },
        {
          validarTexto: guiaEscaneadaValida,
          qrRequerido: false,
          alResultado: reporteErrores.alResultado,
          alError: reporteErrores.alError,
        },
      );
      if (!inicio || !inicio.escaner) {
        const fallido = escanerGuia;
        escanerGuia = null;
        ocultarIndicadorCamara("#reader-guia");
        limpiarControlesGuia();
        if (fallido) {
          try {
            await cerrarEscaner(fallido, {
              btnDetener: "#btn-detener-camara-guia",
              btnAbrir: "#btn-cam-guia",
              contenedor: "#reader-guia",
            });
          } catch (cerrarErr) {
            console.error("cerrar escáner de guía:", cerrarErr);
          }
        }
        vaciarVisorGuia();
        return;
      }
      if (escanerGuia !== inicio.escaner) return;
      if (inicio.aviso) mostrarAvisoCamara(inicio.aviso);
      mostrarControlesGuiaActivos();
    } catch (err) {
      console.error("cámara de guía:", err);
      detenerCamaraGuia();
      mostrarAvisoGuia(mensajeErrorInicioGuia(err));
    }
  } finally {
    guiaIniciando = false;
  }
}

const btnCamGuia = document.getElementById("btn-cam-guia");
if (btnCamGuia) {
  btnCamGuia.addEventListener("click", iniciarCamaraGuia);
  document
    .getElementById("btn-detener-camara-guia")
    .addEventListener("click", detenerCamaraGuia);
  window.addEventListener("pagehide", detenerCamaraGuia);
}

// Lleva al formulario de registro y enfoca el primer campo que falta.
function irARegistrar() {
  turnoConsultaEntrega += 1;
  const guia = escanerAcciones
    ? String(escanerAcciones.dataset.guia ?? "")
    : "";
  if (guia) pkgGuia.value = guia; // el formulario envía la guía que el panel tiene a la vista
  ocultarOpcionesGuia(); // el panel ya cumplió: la guía sigue en el campo y en el resumen
  const esTercero = pkgEsTercero.checked;
  aplicarBloqueTercero();
  const contenedor = esTercero ? pkgBloqueTercero : pkgBloqueResidente;
  const campo = esTercero
    ? document.getElementById("pkg-tercero-nombres")
    : pkgInput;
  irAlResultado(contenedor, { enfocar: false });
  if (campo) campo.focus({ preventScroll: true });
}

function limpiarGuia() {
  pkgGuia.value = "";
  ocultarOpcionesGuia(); // también incrementa turnoConsultaEntrega e invalida búsquedas en vuelo
  ocultarAvisoGuia();
  refrescarResumenGuia({ anunciar: false }); // el resultado del registro ya se anuncia aparte
}

pkgInput.addEventListener("input", () => {
  pkgResidentId.value = "";
  turnoBusquedaResidentes += 1;
  const turno = turnoBusquedaResidentes;
  actualizarCorreoResidente(null);
  clearTimeout(debounceId);
  debounceId = setTimeout(async () => {
    if (turno !== turnoBusquedaResidentes) return;
    const q = pkgInput.value.trim();
    if (q.length < 2) {
      pkgResultados.replaceChildren();
      return;
    }
    let r;
    let j;
    try {
      r = await fetch("/api/residentes?q=" + encodeURIComponent(q));
      if (!r.ok) throw new Error("respuesta");
      j = await r.json();
    } catch (err) {
      if (turno !== turnoBusquedaResidentes) return;
      console.error("buscar residentes:", err);
      pkgResultados.innerHTML =
        '<p class="alert error">' +
        esc(window.t("js.paquetes.error_buscar_residente")) +
        "</p>";
      return;
    }
    // `/api/residentes` solo envía `tiene_email` a guarda/admin; si falta,
    // el botón deja el dato vacío para no afirmar «sin correo».
    if (turno !== turnoBusquedaResidentes || pkgResidentId.value) return;
    pkgResultados.innerHTML = j.residentes.length
      ? j.residentes
          .map((r) => {
            const destino = textoDestino(r.tower, r.apartment, {
              conEtiquetas: true,
            });
            const atributoEmail =
              r.tiene_email === true
                ? ' data-tiene-email="1"'
                : r.tiene_email === false
                  ? ' data-tiene-email="0"'
                  : "";
            return (
              '<button type="button" class="small" data-id="' +
              esc(r.id) +
              '" data-nombre="' +
              esc(r.nombre) +
              '" data-destino="' +
              esc(destino) +
              '"' +
              atributoEmail +
              ">" +
              esc(r.nombre) +
              " (" +
              esc(r.username) +
              ") · " +
              esc(destino || "—") +
              "</button>"
            );
          })
          .join("")
      : '<p class="hint">' +
        esc(window.t("js.paquetes.sin_resultados")) +
        "</p>";
  }, 300);
});

pkgResultados.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-id]");
  if (!btn) return;
  turnoBusquedaResidentes += 1;
  clearTimeout(debounceId);
  pkgResidentId.value = btn.dataset.id;
  pkgInput.value = btn.dataset.nombre + " · " + btn.dataset.destino;
  pkgResultados.replaceChildren();
  const datoEmail = btn.dataset.tieneEmail;
  actualizarCorreoResidente(
    datoEmail === "1" ? true : datoEmail === "0" ? false : null,
  );
});

document.getElementById("pkg-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const okBox = document.getElementById("pkg-registro-ok");
  if (pkgEsTercero.checked) {
    const cfg = configuracionConjunto();
    const nombres = document.getElementById("pkg-tercero-nombres").value.trim();
    const apellidos = document
      .getElementById("pkg-tercero-apellidos")
      .value.trim();
    const celular = document.getElementById("pkg-tercero-celular").value.trim();
    const email = validarEmailOpcional(pkgTerceroEmail);
    if (email === null) return;
    const torre = valorCampo("pkg-tercero-torre").trim().toUpperCase();
    const apto = valorCampo("pkg-tercero-apto").trim();
    if (!nombres || !apellidos) {
      alert(window.t("js.paquetes.digita_nombres_destinatario"));
      return;
    }
    if (!apto || (cfg.usaTorre && !torre)) {
      const mensaje = cfg.usaTorre
        ? window.t("js.paquetes.campos_obligatorios_etiqueta", {
            campos: camposUbicacion(cfg, true),
          })
        : window.t("js.paquetes.apartamento_obligatorio_etiqueta", {
            apartamento: cfg.etiquetaApartamento.toLowerCase(),
          });
      alert(mensaje);
      return;
    }
    if (!celular) {
      alert(window.t("js.paquetes.celular_obligatorio"));
      return;
    }
    if (!pkgFotoB64) {
      alert(window.t("js.paquetes.toma_foto"));
      return;
    }
    const datosPaquete = conTorreConfigurada(
      {
        nombres,
        apellidos,
        apartment: apto,
        celular,
        email,
        description: document.getElementById("pkg-desc").value,
        numero_guia: normalizarGuia(pkgGuia.value),
        photo_b64: pkgFotoB64,
      },
      "pkg-tercero-torre",
    );
    const r = await fetch("/api/packages/manual", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(datosPaquete),
    });
    const j = await leerJson(r);
    if (r.ok && j.ok) {
      const destino = textoDestino(j.package.tower, j.package.apartment, {
        conEtiquetas: true,
      });
      // textoPerfilSeguro devuelve "" si app.js no se cargó; la clave cubre ese caso.
      const textoCotejo =
        textoPerfilSeguro("texto_cotejo_nombre_apellidos") ||
        (typeof window.t === "function"
          ? window.t("js.paquetes.registrado_tercero_cotejo")
          : window.tSeguro("js.paquetes.registrado_tercero_cotejo"));
      const avisos = parrafoAvisos(
        lineasAvisos(j.aviso, { correoIndicado: Boolean(email) }),
      );
      okBox.innerHTML =
        '<p class="alert ok">' +
        esc(window.t("js.paquetes.registrado_para")) +
        " <strong>" +
        esc(j.package.nombre_tercero) +
        "</strong>" +
        (destino ? " · " + esc(destino) : "") +
        ". " +
        esc(textoCotejo) +
        " " +
        esc(window.t("js.paquetes.registrado_admin_alerta")) +
        "</p>" +
        avisos;
      const texto =
        window.t("js.historial.paquete_texto_titulo") +
        window.t("js.historial.paquete_texto_destinatario") +
        j.package.nombre_tercero +
        "\n" +
        (destino ? destino + "\n" : "") +
        window.t("js.historial.paquete_texto_codigo") +
        j.package.short_code +
        "\n" +
        textoReclamoDocumento();
      const btnWa =
        '<button type="button" class="button" id="btn-wa-tercero">' +
        esc(window.t("comun.enviar_whatsapp")) +
        "</button>";
      const claseFormato =
        j.formato_codigo === "barras" ? ' class="formato-barras"' : "";
      okBox.innerHTML +=
        '<div class="qr-box"><img src="' +
        j.qr_data_uri +
        '" alt="' +
        esc(window.t("comun.codigo_paquete")) +
        '"' +
        claseFormato +
        '></div><div class="row">' +
        btnWa +
        '<a class="button" download="paquete-vie-' +
        esc(j.package.short_code) +
        '.png" href="' +
        j.qr_data_uri +
        '">' +
        esc(window.t("comun.descargar_codigo")) +
        "</a></div>";
      e.target.reset();
      pkgFotoB64 = null;
      alternarVistaPrevia(false);
      pkgResidentId.value = "";
      pkgInput.value = "";
      turnoBusquedaResidentes += 1;
      actualizarCorreoResidente(null);
      pkgEsTercero.checked = false;
      pkgEsTercero.dispatchEvent(new Event("change"));
      limpiarGuia();
      guiarA(okBox, true);
      document
        .getElementById("btn-wa-tercero")
        .addEventListener("click", () =>
          enviarPaseWhatsapp(
            j.qr_data_uri,
            texto,
            "paquete-vie-" + j.package.short_code + ".png",
          ),
        );
    } else {
      okBox.innerHTML =
        '<p class="alert error">' +
        esc(j.detail || window.t("js.paquetes.error_registrar")) +
        "</p>";
      guiarA(okBox, false);
    }
    return;
  }

  if (!pkgResidentId.value) {
    alert(window.t("js.paquetes.selecciona_residente"));
    return;
  }
  if (!pkgFotoB64) {
    alert(window.t("js.paquetes.toma_foto"));
    return;
  }
  const r = await fetch("/api/packages", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      resident_id: parseInt(pkgResidentId.value, 10),
      description: document.getElementById("pkg-desc").value,
      numero_guia: normalizarGuia(pkgGuia.value),
      photo_b64: pkgFotoB64,
    }),
  });
  const j = await r.json();
  if (r.ok && j.ok) {
    const avisos = parrafoAvisos(lineasAvisos(j.aviso));
    okBox.innerHTML =
      '<p class="alert ok">' +
      esc(
        window.t("js.paquetes.registrado_codigo", {
          codigo: j.package.short_code,
        }),
      ) +
      "</p>" +
      avisos;
    e.target.reset();
    pkgFotoB64 = null;
    alternarVistaPrevia(false);
    pkgResidentId.value = "";
    pkgInput.value = "";
    turnoBusquedaResidentes += 1;
    actualizarCorreoResidente(null);
    limpiarGuia();
    guiarA(okBox, true);
  } else {
    okBox.innerHTML =
      '<p class="alert error">' +
      esc(j.detail || window.t("js.paquetes.error_registrar")) +
      "</p>";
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
      esCodigoCortoEscaneado(raw)
        ? { code: raw.toUpperCase() }
        : { token: raw },
    );
  } finally {
    consultaPaqueteEnCurso = false;
  }
}

document
  .getElementById("pkg-scan-form")
  .addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = pkgCode;
    if (!input) return;
    const raw = input.value.trim();
    if (!raw) return;
    const resultado = await procesarCodigoEntrega(raw);
    // «ocupado» conserva el valor para que el operador no pierda el código; en éxito se limpia.
    if (resultado !== "ocupado" && input.value.trim() === raw) input.value = "";
    if (resultado === "ok" && destinoLector === "entrega")
      enfocarSiguienteEntrega();
  });

// "ok" deja el paquete en pantalla; "terminal" no cambia al reintentar el mismo código;
// "reintentar" conserva la cámara solo para un error de red o un 5xx.
function esFalloTerminal(r) {
  return r.status >= 400 && r.status < 500; // incluye 400, 404, 410, 422 y 429
}

// Consulta /api/packages/scan sin tocar el DOM: devuelve el estado y el mensaje
// o los datos, para que cada llamador elija dónde pintarlo.
async function consultarPaquete(payload) {
  let r;
  let j;
  try {
    r = await fetch("/api/packages/scan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch (err) {
    return {
      estado: "reintentar",
      mensaje: window.t("js.paquetes.error_conexion"),
    };
  }
  try {
    j = await r.json();
  } catch (err) {
    console.error("respuesta inválida:", r.status, err);
    return {
      estado: esFalloTerminal(r) ? "terminal" : "reintentar",
      mensaje: MSG_ESCANER_INVALIDA,
    };
  }
  if (!j || typeof j !== "object" || Array.isArray(j)) {
    console.error("cuerpo no objeto:", r.status, j);
    return {
      estado: esFalloTerminal(r) ? "terminal" : "reintentar",
      mensaje: MSG_ESCANER_INVALIDA,
    };
  }
  if (!r.ok || !j.ok) {
    return {
      estado: esFalloTerminal(r) ? "terminal" : "reintentar",
      mensaje: mensajeError(j),
    };
  }
  if (!j.package) {
    return { estado: "reintentar", mensaje: MSG_ESCANER_INVALIDA };
  }
  return { estado: "ok", datos: j };
}

// Pinta el resultado de una consulta en la caja de entrega; devuelve el estado.
function limpiarResultadoHermano(box) {
  const id = box && box.id;
  const otro =
    id === "pkg-entrega"
      ? document.getElementById("tercero-resultados")
      : id === "tercero-resultados"
        ? document.getElementById("pkg-entrega")
        : null;
  if (!otro) return;
  if (window.Identificacion) Identificacion.destruir(otro);
  otro.replaceChildren();
}

function mostrarConsulta(consulta, box, token) {
  limpiarResultadoHermano(box);
  if (window.Identificacion) Identificacion.destruir(box);
  if (consulta.estado !== "ok") {
    box.innerHTML = '<p class="alert error">' + esc(consulta.mensaje) + "</p>";
    return consulta.estado;
  }
  try {
    if (consulta.datos.package.tercero) {
      renderTercero(consulta.datos.package, box, token); // reclamo con cédula: la foto ayuda a cotejar
    } else {
      renderPaquete(consulta.datos, box, token);
    }
  } catch (err) {
    console.error("mostrar paquete:", err);
    box.innerHTML =
      '<p class="alert error">' +
      esc(window.t("js.paquetes.no_mostrar_paquete")) +
      "</p>";
    return "reintentar";
  }
  return "ok";
}

async function buscarPaquete(payload) {
  const turno = ++turnoConsultaEntrega; // la búsqueda por código/QR toma el control de #pkg-entrega
  const box = document.getElementById("pkg-entrega");
  const consulta = await consultarPaquete(payload);
  if (turno !== turnoConsultaEntrega) return "ocupado";
  return mostrarConsulta(consulta, box, payload.token || null); // el reclamo firmado viaja a la entrega como evidencia
}

// Busca la guía y deja lista la entrega; si falla, ofrece registrarla sin perderla.
async function irAEntregar() {
  if (consultandoEntrega) return; // un segundo clic no lanza otra consulta
  const guia = escanerAcciones
    ? String(escanerAcciones.dataset.guia ?? "")
    : ""; // la guía que muestra el panel
  if (!guia) {
    mostrarOpcionesGuia("");
    return;
  }
  const turno = ++turnoConsultaEntrega;
  const box = document.getElementById("pkg-entrega");
  if (!box) return;
  consultandoEntrega = true;
  try {
    const consulta = await consultarPaquete({ guia });
    if (turno !== turnoConsultaEntrega) return; // otra acción tomó el control mientras esperaba
    if (!escanerAcciones || String(escanerAcciones.dataset.guia ?? "") !== guia)
      return; // la guía mostrada ya no es esta
    limpiarMensajeEscaner(); // el aviso anterior solo se retira cuando la respuesta es la vigente
    if (window.Identificacion) Identificacion.destruir(box);
    box.replaceChildren(); // recién cuando la respuesta es la vigente se toca la caja compartida
    if (consulta.estado === "ok") {
      // La guía no trae el token del reclamo firmado; el paquete de tercero se
      // muestra sin ese sello y la entrega se confirma con cédula.
      if (mostrarConsulta(consulta, box, null) === "ok") {
        activarDestinoLector("entrega", { anunciar: false });
        actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_ENTREGA_REVISAR);
        ocultarOpcionesGuia(); // el panel ya cumplió; la guía sigue en el campo y en el resumen
        enfocarSiguienteEntrega();
      }
      return;
    }
    const texto =
      consulta.estado === "reintentar"
        ? consulta.mensaje + window.t("js.paquetes.reintentar_entregar_sufijo")
        : consulta.mensaje;
    mostrarMensajeEscaner(texto, consulta.estado === "terminal");
  } catch (err) {
    console.error("entregar paquete:", err);
    mostrarMensajeEscaner(
      window.t("js.paquetes.no_mostrar_paquete_reintentar"),
      false,
    );
  } finally {
    consultandoEntrega = false;
  }
}

// Lleva el foco a la acción siguiente una vez que el resultado ya está en el DOM
function enfocarSiguienteEntrega() {
  const box = document.getElementById("pkg-entrega");
  const resultados = document.getElementById("tercero-resultados");
  const selectores =
    "[data-id-numero], [data-id-escanear]:not([hidden]), #tercero-cedula, #btn-entregar";
  const activo =
    resultados && resultados.querySelector(selectores) ? resultados : box;
  const destino =
    activo &&
    (activo.querySelector("[data-id-numero]") ||
      activo.querySelector("[data-id-escanear]:not([hidden])") ||
      activo.querySelector("#tercero-cedula") ||
      activo.querySelector("#btn-entregar"));
  if (!destino) return;
  requestAnimationFrame(() => {
    const activo = document.activeElement;
    if (activo && activo.matches("input, textarea, select")) {
      if (String(activo.value ?? "").trim()) return; // el operador ya está escribiendo
    }
    irAlResultado(destino);
  });
}

// Cámara dedicada a los QR de paquetes de esta sección
let escanerPkg = null;
let procesandoCamaraPkg = false;
let reintentoCamaraPkg = null;
let tokenFallidoPkg = null;

async function detenerCamaraPkg(aviso = "") {
  clearTimeout(reintentoCamaraPkg);
  reintentoCamaraPkg = null;
  procesandoCamaraPkg = false;
  tokenFallidoPkg = null;
  if (!escanerPkg) {
    if (aviso) mostrarAvisoCamara(aviso);
    return;
  }
  const detector = escanerPkg;
  escanerPkg = null;
  try {
    await cerrarEscaner(detector, {
      btnDetener: "#btn-detener-camara-pkg",
      btnAbrir: "#btn-cam-pkg",
      contenedor: "#reader-pkg",
    });
  } catch (err) {
    console.error("cerrar escáner:", err);
  }
  if (aviso) mostrarAvisoCamara(aviso);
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
    const alEscanear = async (text) => {
      const token = text.trim();
      if (
        !escanerPkg ||
        !token ||
        procesandoCamaraPkg ||
        token === tokenFallidoPkg ||
        destinoLector !== "entrega"
      )
        return;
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
      if (escanerPkg !== lector || destinoLector !== "entrega") return; // el visor o el destino cambiaron mientras esperaba
      // Solo un fallo transitorio conserva el visor y vuelve a leer a los 1,5 s.
      if (resultado === "reintentar" || resultado === "ocupado") {
        if (resultado === "ocupado")
          actualizarEstadoLectorUsb(TEXTO_LECTOR_USB_OCUPADO);
        tokenFallidoPkg = token;
        clearTimeout(reintentoCamaraPkg);
        reintentoCamaraPkg = setTimeout(async () => {
          reintentoCamaraPkg = null;
          if (escanerPkg !== lector) return;
          try {
            await lector.resume();
          } catch (err) {
            console.error("reanudar cámara:", err);
          } finally {
            if (escanerPkg === lector) procesandoCamaraPkg = false;
          }
        }, MS_REINTENTO_CAMARA);
        return;
      }
      escanerPkg = null;
      procesandoCamaraPkg = false;
      tokenFallidoPkg = null;
      // Un acierto o un error terminal cierran el visor.
      await cerrarEscaner(lector, {
        btnDetener: "#btn-detener-camara-pkg",
        btnAbrir: "#btn-cam-pkg",
        contenedor: "#reader-pkg",
      });
      if (resultado === "ok" && destinoLector === "entrega")
        enfocarSiguienteEntrega();
    };
    const reporteErroresPkg = crearManejadorErroresEscaneo({
      etiqueta: "paquete",
      alErrorResultado: () => mostrarAvisoCamara(TEXTO_ERROR_ESCANEO_PAQUETE),
      alSuperarLimite: () => {
        void detenerCamaraPkg(TEXTO_ERROR_ESCANEO_PAQUETE);
      },
    });
    const inicio = await iniciarEscanerAmbos(
      "reader-pkg",
      { fps: 10, qrbox: 250 },
      alEscanear,
      (nuevo) => {
        escanerPkg = nuevo;
      },
      {
        alResultado: reporteErroresPkg.alResultado,
        alError: reporteErroresPkg.alError,
      },
    );
    if (!inicio || !inicio.escaner || !escanerPkg) {
      const fallido = escanerPkg;
      escanerPkg = null;
      procesandoCamaraPkg = false;
      tokenFallidoPkg = null;
      try {
        await cerrarEscaner(fallido, {
          btnDetener: "#btn-detener-camara-pkg",
          btnAbrir: "#btn-cam-pkg",
          contenedor: "#reader-pkg",
        });
      } catch (cerrarErr) {
        console.error("cerrar escáner:", cerrarErr);
      }
      box.innerHTML =
        '<p class="alert error">' +
        esc(
          window.t("js.paquetes.error_camara_codigo", {
            detalle: window.t("js.paquetes.error_camara_iniciar"),
          }),
        ) +
        "</p>";
      return;
    }
    if (inicio.aviso) mostrarAvisoCamara(inicio.aviso);
    document.getElementById("btn-cam-pkg").disabled = true;
    document
      .getElementById("btn-cam-pkg")
      .setAttribute("aria-expanded", "true");
    document
      .getElementById("btn-detener-camara-pkg")
      .classList.remove("hidden");
  } catch (err) {
    const fallido = escanerPkg;
    escanerPkg = null;
    procesandoCamaraPkg = false;
    tokenFallidoPkg = null;
    try {
      await cerrarEscaner(fallido, {
        btnDetener: "#btn-detener-camara-pkg",
        btnAbrir: "#btn-cam-pkg",
        contenedor: "#reader-pkg",
      });
    } catch (cerrarErr) {
      console.error("cerrar escáner:", cerrarErr);
    }
    box.innerHTML =
      '<p class="alert error">' +
      esc(
        window.t("js.paquetes.error_camara_codigo", {
          detalle: mensajeErrorCamara(err),
        }),
      ) +
      "</p>";
  }
});

// Detener la cámara con la ✕ de la esquina
document
  .getElementById("btn-detener-camara-pkg")
  .addEventListener("click", async () => {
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
  const codigo = p.short_code || window.t("js.paquetes.sin_codigo");
  const nombre = p.nombre_tercero || window.t("js.paquetes.sin_nombre");
  const destino = textoDestino(p.tower, p.apartment, { conEtiquetas: true });
  btn.setAttribute(
    "aria-label",
    window.t("js.paquetes.abrir_paquete_aria", {
      codigo,
      nombre,
      destino: destino ? ", " + destino : "",
    }),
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
  if (p.numero_guia)
    datos.push(window.t("paquetes.guia_label") + " " + p.numero_guia);
  if (p.tercero_celular)
    datos.push(
      window.t("js.paquetes.celular_label") + ": " + p.tercero_celular,
    );
  const fecha = formatearFechaHora(p.created_at);
  if (fecha) datos.push(window.t("residente.recibido") + ": " + fecha);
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
document
  .getElementById("tercero-form")
  .addEventListener("submit", async (e) => {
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
      mostrarMensajeTercero(
        resultados,
        window.t("js.paquetes.buscar_error_red"),
        "alert error",
      );
      return;
    }
    if (turno !== turnoBusquedaTerceros) return;
    if (buscando) buscando.hidden = true;
    if (!r.ok || !j.ok) {
      mostrarMensajeTercero(
        resultados,
        j.detail || window.t("js.paquetes.error_buscar"),
        "alert error",
      );
      return;
    }
    const paquetes = (Array.isArray(j.paquetes) ? j.paquetes : []).filter(
      (p) => p && typeof p === "object" && p.uuid,
    );
    if (!paquetes.length) {
      mostrarMensajeTercero(
        resultados,
        q
          ? window.t("js.paquetes.sin_resultados_busqueda")
          : window.t("js.paquetes.sin_no_registrados"),
        "hint",
      );
      return;
    }
    resultados.replaceChildren();
    const cantidad = document.createElement("p");
    cantidad.className = "hint tercero-cantidad";
    cantidad.setAttribute("role", "status");
    cantidad.setAttribute("aria-live", "polite");
    cantidad.textContent =
      paquetes.length === 1
        ? window.t("js.paquetes.paquete_encontrado")
        : window.t("js.paquetes.paquetes_encontrados", { n: paquetes.length });
    if (j.hay_mas)
      cantidad.textContent += window.t("js.paquetes.afina_busqueda");
    resultados.append(cantidad);
    paquetes.forEach((p) =>
      resultados.append(crearResultadoTercero(p, resultados)),
    );
  });

// Edición de paquetes de tercero (gracia de 1 hora)
const editPkgCard = document.getElementById("edit-paquete-card");
const editPkgForm = document.getElementById("edit-paquete-form");
if (editPkgCard && editPkgForm) {
  document.querySelectorAll("[data-editar-paquete]").forEach((btn) =>
    btn.addEventListener("click", () => {
      editPkgForm.dataset.uuid = btn.dataset.editarPaquete;
      document.getElementById("edit-p-nombres").value =
        btn.dataset.nombres || "";
      document.getElementById("edit-p-apellidos").value =
        btn.dataset.apellidos || "";
      document.getElementById("edit-p-cel").value = btn.dataset.cel || "";
      const editEmail = document.getElementById("edit-p-email");
      if (editEmail) editEmail.value = btn.dataset.email || "";
      document.getElementById("edit-p-guia").value = btn.dataset.guia || "";
      asignarCampo("edit-p-torre", btn.dataset.torre || "");
      document.getElementById("edit-p-apto").value = btn.dataset.apto || "";
      document.getElementById("edit-p-desc").value = btn.dataset.desc || "";
      editPkgCard.classList.remove("hidden");
      editPkgCard.scrollIntoView({ behavior: "smooth" });
    }),
  );
  editPkgForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const celular = document.getElementById("edit-p-cel").value.trim();
    if (!celular) {
      alert(window.t("js.paquetes.celular_obligatorio"));
      return;
    }
    const email = validarEmailOpcional(document.getElementById("edit-p-email"));
    if (email === null) return;
    const cfg = configuracionConjunto();
    const torre = valorCampo("edit-p-torre").trim().toUpperCase();
    const apto = document.getElementById("edit-p-apto").value.trim();
    if (!apto || (cfg.usaTorre && !torre)) {
      const mensaje = cfg.usaTorre
        ? window.t("js.paquetes.campos_obligatorios_etiqueta", {
            campos: camposUbicacion(cfg, true),
          })
        : window.t("js.paquetes.apartamento_obligatorio_etiqueta", {
            apartamento: cfg.etiquetaApartamento.toLowerCase(),
          });
      alert(mensaje);
      return;
    }
    const datos = conTorreConfigurada(
      {
        nombres: document.getElementById("edit-p-nombres").value.trim(),
        apellidos: document.getElementById("edit-p-apellidos").value.trim(),
        celular,
        email,
        apartment: document.getElementById("edit-p-apto").value,
        numero_guia: document.getElementById("edit-p-guia").value,
        description: document.getElementById("edit-p-desc").value,
      },
      "edit-p-torre",
    );
    let r;
    try {
      r = await fetch("/api/packages/" + editPkgForm.dataset.uuid + "/editar", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(datos),
      });
    } catch (error) {
      console.error("editar paquete:", error);
      alert(window.t("js.paquetes.error_conexion_editar_paquete"));
      return;
    }
    const j = await leerJson(r);
    if (r.ok && j.ok) {
      const uuid = editPkgForm.dataset.uuid;
      if (uuid)
        recordarDestino(
          "tr" + selectorAtributo("data-paquete", uuid),
          "#pendientes",
        );
      prepararPaginaPaquetes(false);
      location.reload();
    } else {
      const detalle = typeof j.detail === "string" ? j.detail.trim() : "";
      alert(detalle || window.t("js.paquetes.error_editar_paquete"));
    }
  });
}

// Resolución de disputas a dos partes (lado portería/administración)
document.querySelectorAll("[data-resolver]").forEach((btn) =>
  btn.addEventListener("click", async () => {
    const contexto = normalizarContextoConfirmacion(btn.dataset.contexto);
    if (!confirm(window.t("paquetes.confirmar_resuelta") + contexto)) return;
    const r = await fetch(
      "/api/packages/" + btn.dataset.resolver + "/resolver",
      { method: "POST" },
    );
    const j = await r.json();
    if (r.ok && j.ok) {
      const nota =
        j.resuelta && j.exonera
          ? window.t("js.paquetes.entrega_verificada_qr")
          : "";
      alert(
        (j.resuelta
          ? window.t("paquetes.disputa_resuelta")
          : window.t("paquetes.acuerdo_registrado")) + nota,
      );
      location.reload();
    } else {
      alert(j.detail || window.t("js.paquetes.error_resolver_disputa"));
    }
  }),
);

// Ver y reenviar el QR de reclamo de un paquete en portería
const pkgPaseCard = document.getElementById("pkg-pase-card");
if (pkgPaseCard) {
  const pkgPaseCorreoEstado = document.getElementById("pkg-pase-correo-estado");
  const pkgPaseCorreo = document.getElementById("pkg-pase-correo");

  function pintarCorreoPasePaquete(aviso, tieneEmail, uuid) {
    configurarReenvioPaseCorreo({
      aviso,
      tieneEmail: tieneEmail === true,
      estadoEl: pkgPaseCorreoEstado,
      boton: pkgPaseCorreo,
      tipo: "paquete",
      uuid,
    });
  }

  document.querySelectorAll("[data-verqr-pkg]").forEach((btn) =>
    btn.addEventListener("click", async () => {
      pkgPaseCard.classList.add("hidden");
      limpiarReenvioPaseCorreo(pkgPaseCorreoEstado, pkgPaseCorreo);
      let r;
      let j;
      try {
        r = await fetch(
          "/api/packages/" + encodeURIComponent(btn.dataset.verqrPkg) + "/pass",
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
      if (!(r.ok && j.ok)) {
        alert(j.detail || window.tSeguro("js.historial.no_abrir_codigo"));
        return;
      }
      const p = j.package;
      const texto =
        window.tSeguro("js.historial.paquete_texto_titulo") +
        window.tSeguro("js.historial.paquete_texto_destinatario") +
        btn.dataset.nombre +
        "\n" +
        window.tSeguro("js.historial.paquete_texto_codigo") +
        p.short_code +
        "\n" +
        textoReclamoDocumento();
      const pkgPaseImg = document.getElementById("pkg-pase-img");
      pkgPaseImg.src = j.qr_data_uri;
      aplicarFormatoCodigoImg(pkgPaseImg, j.formato_codigo);
      document.getElementById("pkg-pase-codigo").textContent = p.short_code;
      document.getElementById("pkg-pase-descargar").href = j.qr_data_uri;
      document.getElementById("pkg-pase-descargar").download =
        "paquete-vie-" + p.short_code + ".png";
      const wa = document.getElementById("pkg-pase-wa");
      wa.onclick = () =>
        enviarPaseWhatsapp(
          j.qr_data_uri,
          texto,
          "paquete-vie-" + p.short_code + ".png",
        );
      pintarCorreoPasePaquete(
        j.aviso,
        j.tiene_email,
        p.uuid || btn.dataset.verqrPkg,
      );
      pkgPaseCard.classList.remove("hidden");
      irAlResultado(pkgPaseCard);
    }),
  );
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
      const ok = mostrarOpcionesGuia(limpio, { enfocarAccion: false });
      if (ok)
        actualizarEstadoLectorUsb(
          TEXTO_LECTOR_USB_GUIA_PREFIJO +
            normalizarGuia(limpio) +
            TEXTO_LECTOR_USB_GUIA_ACCIONES,
        );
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
      if (
        capturadorLectorUsb &&
        typeof capturadorLectorUsb.reiniciarDedupe === "function"
      ) {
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
  activarDestinoLector("guia", { anunciar: false });
  actualizarEstadoLectorUsb(textoLectorUsbDestino());
  try {
    const capturador = crearCapturadorLectorUsb(procesarLecturaLectorUsb);
    if (capturador) {
      if (capturadorLectorUsb) capturadorLectorUsb.destruir();
      capturadorLectorUsb = capturador;
      if (esPunteroFino()) pkgGuia.focus({ preventScroll: true });
    }
  } catch (err) {
    console.error("iniciar lector USB:", err);
  }
}
