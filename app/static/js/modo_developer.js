// Modo developer: laboratorio de captura del restaurador experimental con IA.
// Reutiliza EscaneoBarras.crearLector y RestauracionBarras; graba el stream de
// cámara con MediaRecorder, conserva logs acotados, permite revisar y marcar un
// tramo sin recodificar el video y envía la captura solo tras consentimiento y
// confirmación explícita de la etiqueta. El estado visible vive en el DOM y el
// diálogo de cámara de /developer lo atiende configuracion_camara.js.
(() => {
  "use strict";

  // Contrato: en /developer (y en /developer/, aceptada por normalización de
  // ruta) activa la restauración con IA solo en memoria mediante
  // RestauracionBarras.forzarRestauracionIa, sin guardar la preferencia
  // compartida. La sobrescritura se reaplica al iniciar,
  // al usar la cámara, al completar una carga pendiente y al volver desde la
  // caché de retroceso del navegador; pagehide la limpia para no filtrarla a
  // otras rutas. Si RestauracionBarras aún no cargó, se espera su
  // evento `vie-restauracion-barras-lista` y se reintenta en DOMContentLoaded,
  // load, cámara y pageshow sin duplicar listeners al reevaluar el módulo.
  // RestauracionBarras publica el nombre en EVENTO_API_RESTAURACION_LISTA; se
  // lee de la API cuando está disponible y el literal queda como respaldo.
  // Si la API ya está presente pero forzarRestauracionIa lanza, el fallo es de
  // un solo intento: se registra con console.warn, se retira la espera y no se
  // reinstala para no reintentar en bucle desde cada evento; los caminos
  // explícitos (pageshow, cámara) pueden volver a intentarlo.
  const EVENTO_API_RESTAURACION_LISTA_FALLBACK =
    "vie-restauracion-barras-lista";
  const ESPACIO_GLOBAL_DEVELOPER = "__vieModoDeveloper";
  const ESPACIO_GLOBAL_DEVELOPER_RESPALDO = "__vieModoDeveloperRespaldo";
  const TIPOS_MANEJADORES_DEVELOPER = Object.freeze(["pageshow", "pagehide"]);
  // Opciones explícitas compartidas entre alta y retiro de listeners para que
  // removeEventListener coincida con addEventListener.
  const OPCIONES_LISTENER = Object.freeze({ capture: false });
  // Contrato de sincronización de rutas: el enrutador de la app define
  // `/developer` y base.html lo publica en
  // <body data-rutas-developer="/developer /developer/">; la variante con barra
  // final se conserva por compatibilidad hacia atrás y no exige coincidencia
  // exacta: todas las comparaciones normalizan query/hash, barras duplicadas y
  // barra final, de modo que `/developer` y `/developer/` se aceptan por
  // igual. La API de restauración es la fuente prioritaria (rutaEsDeveloper
  // y/o RUTAS_DEVELOPER); antes de que cargue se lee el body y se normaliza
  // igual. Si cambia la ruta, actualizar a la vez el enrutador, base.html y
  // restauracion_barras.js.
  const RUTAS_DEVELOPER_FALLBACK = Object.freeze(["/developer", "/developer/"]);
  function eventoApiRestauracionLista() {
    try {
      const api = window.RestauracionBarras;
      if (
        api &&
        typeof api.EVENTO_API_RESTAURACION_LISTA === "string" &&
        api.EVENTO_API_RESTAURACION_LISTA
      ) {
        return api.EVENTO_API_RESTAURACION_LISTA;
      }
    } catch (err) {
      console.debug("leer evento API restauración:", err);
    }
    return EVENTO_API_RESTAURACION_LISTA_FALLBACK;
  }
  function rutasDeveloperFallback() {
    try {
      const api = window.RestauracionBarras;
      if (api && typeof api.rutasDeveloperFallback === "function") {
        const rutas = api.rutasDeveloperFallback();
        if (rutas && typeof rutas.includes === "function") return rutas;
      }
    } catch (err) {
      console.debug("leer fallback rutas developer:", err);
    }
    return RUTAS_DEVELOPER_FALLBACK;
  }
  function normalizarRutaDeveloper(ruta) {
    if (typeof ruta !== "string") return "";
    let normalizada = ruta.trim();
    if (!normalizada) return "";
    const corte = normalizada.search(/[?#]/);
    if (corte >= 0) normalizada = normalizada.slice(0, corte);
    if (!normalizada) return "";
    normalizada = normalizada.replace(/\/{2,}/g, "/");
    if (!normalizada.startsWith("/")) normalizada = "/" + normalizada;
    if (normalizada.length > 1) normalizada = normalizada.replace(/\/+$/, "");
    return normalizada || "/";
  }
  function rutaCoincideListaDeveloper(ruta, rutas) {
    const objetivo = normalizarRutaDeveloper(ruta);
    if (!objetivo || !rutas) return false;
    let iterable = null;
    if (Array.isArray(rutas)) {
      iterable = rutas;
    } else {
      try {
        if (typeof rutas[Symbol.iterator] === "function") iterable = rutas;
      } catch (err) {
        iterable = null;
      }
    }
    if (iterable) {
      for (const candidata of iterable) {
        if (normalizarRutaDeveloper(candidata) === objetivo) return true;
      }
      return false;
    }
    if (typeof rutas.includes === "function") {
      return Boolean(rutas.includes(objetivo));
    }
    return false;
  }
  function rutasDeveloperUtilizables(rutas) {
    if (!rutas) return false;
    if (Array.isArray(rutas)) return true;
    try {
      if (typeof rutas[Symbol.iterator] === "function") return true;
    } catch (err) {
      return false;
    }
    return typeof rutas.includes === "function";
  }
  function leerRutasDeveloperDom() {
    try {
      if (typeof document === "undefined" || !document || !document.body) {
        return null;
      }
      const body = document.body;
      const candidatos = [
        body.dataset && typeof body.dataset.rutasDeveloper === "string"
          ? body.dataset.rutasDeveloper
          : null,
        typeof body.getAttribute === "function"
          ? body.getAttribute("data-rutas-developer")
          : null,
      ];
      for (const valor of candidatos) {
        if (typeof valor !== "string") continue;
        const rutas = valor.split(/\s+/).filter(Boolean);
        if (rutas.length > 0) return rutas;
      }
    } catch (err) {
      // Sin acceso al body se usa el fallback conservador.
      console.debug("leer rutas developer del body:", err);
    }
    return null;
  }
  // Espacio único de estado entre evaluaciones del módulo: refs de manejadores
  // de ciclo de vida, pendientes de retiro/alta y el registro de espera de la
  // API. Se reutiliza el mismo objeto (mutando sus campos) para que una
  // propiedad no configurable o un borrado fallido no impidan re-registrar.
  // El espacio expone `manejadores`, `pendientes` y `esperaApi`; los tests de
  // UI/Node pueden inspeccionarlo sin claves globales sueltas por manejador.
  function crearEspacioDeveloper() {
    return {
      manejadores: { pageshow: null, pagehide: null },
      pendientes: { pageshow: [], pagehide: [] },
      pendientesInciertos: { pageshow: [], pagehide: [] },
      esperaApi: null,
    };
  }
  function normalizarListaManejadores(valor) {
    const base = Array.isArray(valor)
      ? valor
      : typeof valor === "function"
        ? [valor]
        : [];
    const lista = [];
    for (const manejador of base) {
      if (typeof manejador === "function" && lista.indexOf(manejador) < 0) {
        lista.push(manejador);
      }
    }
    return lista;
  }
  function normalizarEspacioDeveloper(espacio) {
    if (!espacio || typeof espacio !== "object") return;
    try {
      if (!espacio.manejadores || typeof espacio.manejadores !== "object") {
        espacio.manejadores = {};
      }
    } catch (err) {
      console.debug("preparar manejadores developer:", err);
    }
    let manejadores;
    try {
      manejadores = espacio.manejadores;
    } catch (err) {
      manejadores = null;
    }
    if (manejadores && typeof manejadores === "object") {
      for (const tipo of TIPOS_MANEJADORES_DEVELOPER) {
        try {
          if (typeof manejadores[tipo] !== "function") manejadores[tipo] = null;
        } catch (err) {
          console.debug("preparar ref manejador developer:", err);
        }
      }
    }
    try {
      if (!espacio.pendientes || typeof espacio.pendientes !== "object") {
        espacio.pendientes = {};
      }
    } catch (err) {
      console.debug("preparar pendientes developer:", err);
    }
    let pendientes;
    try {
      pendientes = espacio.pendientes;
    } catch (err) {
      pendientes = null;
    }
    if (pendientes && typeof pendientes === "object") {
      let claves;
      try {
        claves = Object.keys(pendientes);
      } catch (err) {
        claves = [];
      }
      for (const tipo of claves) {
        const lista = normalizarListaManejadores(pendientes[tipo]);
        if (lista.length === 0) {
          try {
            delete pendientes[tipo];
          } catch (err) {
            console.debug("limpiar pendiente developer:", err);
            try {
              pendientes[tipo] = [];
            } catch (err2) {
              console.debug("vaciar pendiente developer:", err2);
            }
          }
        } else {
          try {
            pendientes[tipo] = lista;
          } catch (err) {
            console.debug("normalizar pendiente developer:", err);
          }
        }
      }
    }
    try {
      if (espacio.esperaApi && typeof espacio.esperaApi !== "object") {
        espacio.esperaApi = null;
      }
    } catch (err) {
      console.debug("preparar espera API developer:", err);
    }
  }
  function obtenerEspacioDeveloper() {
    try {
      if (typeof window !== "undefined" && window) {
        try {
          const primero = window[ESPACIO_GLOBAL_DEVELOPER];
          if (primero && typeof primero === "object") {
            const segundo = window[ESPACIO_GLOBAL_DEVELOPER];
            if (segundo === primero) {
              normalizarEspacioDeveloper(primero);
              return primero;
            }
          }
        } catch (err) {
          console.debug("leer espacio developer:", err);
        }
        const nuevo = crearEspacioDeveloper();
        try {
          window[ESPACIO_GLOBAL_DEVELOPER] = nuevo;
        } catch (err) {
          console.debug("crear espacio developer:", err);
        }
        try {
          const instalado = window[ESPACIO_GLOBAL_DEVELOPER];
          if (instalado && typeof instalado === "object") {
            const segundo = window[ESPACIO_GLOBAL_DEVELOPER];
            if (segundo === instalado) {
              normalizarEspacioDeveloper(instalado);
              return instalado;
            }
          }
        } catch (err) {
          console.debug("verificar espacio developer:", err);
        }
        try {
          let respaldo = window[ESPACIO_GLOBAL_DEVELOPER_RESPALDO];
          if (!respaldo || typeof respaldo !== "object") {
            window[ESPACIO_GLOBAL_DEVELOPER_RESPALDO] = nuevo;
            respaldo = window[ESPACIO_GLOBAL_DEVELOPER_RESPALDO];
          }
          if (respaldo && typeof respaldo === "object") {
            normalizarEspacioDeveloper(respaldo);
            return respaldo;
          }
        } catch (err) {
          console.debug("respaldo espacio developer:", err);
        }
      }
    } catch (err) {
      console.debug("iniciar espacio developer:", err);
    }
    const espacio = crearEspacioDeveloper();
    normalizarEspacioDeveloper(espacio);
    return espacio;
  }
  const espacioDeveloper = obtenerEspacioDeveloper();
  let forzadoPendiente = false;
  let esperaApiInstalada = false;

  function manejadoresDeveloper() {
    try {
      const manejadores = espacioDeveloper.manejadores;
      if (manejadores && typeof manejadores === "object") return manejadores;
    } catch (err) {
      console.debug("leer manejadores developer:", err);
    }
    return null;
  }

  function leerManejadorDeveloper(tipo) {
    const manejadores = manejadoresDeveloper();
    if (!manejadores) return null;
    try {
      return typeof manejadores[tipo] === "function" ? manejadores[tipo] : null;
    } catch (err) {
      console.debug("leer manejador " + tipo + " developer:", err);
      return null;
    }
  }

  function guardarManejadorDeveloper(tipo, manejador) {
    const manejadores = manejadoresDeveloper();
    if (!manejadores) return false;
    try {
      manejadores[tipo] = typeof manejador === "function" ? manejador : null;
      return true;
    } catch (err) {
      console.debug("guardar manejador " + tipo + " developer:", err);
      return false;
    }
  }

  function pendientesDeveloperDeTipo(tipo) {
    try {
      const pendientes = espacioDeveloper.pendientes;
      if (!pendientes || typeof pendientes !== "object") return [];
      return normalizarListaManejadores(pendientes[tipo]);
    } catch (err) {
      console.debug("leer pendiente " + tipo + " developer:", err);
      return [];
    }
  }

  function guardarPendientesDeveloperDeTipo(tipo, valor) {
    try {
      if (
        !espacioDeveloper.pendientes ||
        typeof espacioDeveloper.pendientes !== "object"
      ) {
        espacioDeveloper.pendientes = {};
      }
      const pendientes = espacioDeveloper.pendientes;
      const lista = normalizarListaManejadores(valor);
      if (lista.length === 0) {
        if (Object.prototype.hasOwnProperty.call(pendientes, tipo)) {
          try {
            delete pendientes[tipo];
          } catch (err) {
            console.debug("limpiar pendiente " + tipo + " developer:", err);
            try {
              pendientes[tipo] = [];
            } catch (err2) {
              console.debug("vaciar pendiente " + tipo + " developer:", err2);
              return false;
            }
          }
        }
        return true;
      }
      pendientes[tipo] = lista;
      return true;
    } catch (err) {
      console.debug("guardar pendiente " + tipo + " developer:", err);
      return false;
    }
  }

  function pendientesInciertosDeveloper() {
    try {
      if (
        !espacioDeveloper.pendientesInciertos ||
        typeof espacioDeveloper.pendientesInciertos !== "object"
      ) {
        espacioDeveloper.pendientesInciertos = {};
      }
      return espacioDeveloper.pendientesInciertos;
    } catch (err) {
      console.debug("leer pendientes inciertos developer:", err);
      return null;
    }
  }

  function marcarPendienteInciertoDeveloper(tipo, manejador) {
    const inciertos = pendientesInciertosDeveloper();
    if (!inciertos || typeof manejador !== "function") return false;
    try {
      const lista = normalizarListaManejadores(inciertos[tipo]);
      if (lista.indexOf(manejador) < 0) lista.push(manejador);
      inciertos[tipo] = lista;
      return true;
    } catch (err) {
      console.debug("marcar pendiente incierto developer:", err);
      return false;
    }
  }

  function esPendienteInciertoDeveloper(tipo, manejador) {
    try {
      const inciertos = espacioDeveloper.pendientesInciertos;
      if (!inciertos || typeof inciertos !== "object") return false;
      return (
        normalizarListaManejadores(inciertos[tipo]).indexOf(manejador) >= 0
      );
    } catch (err) {
      return false;
    }
  }

  function limpiarPendientesInciertosDeveloper(tipo) {
    try {
      const inciertos = espacioDeveloper.pendientesInciertos;
      if (!inciertos || typeof inciertos !== "object") return;
      if (Object.prototype.hasOwnProperty.call(inciertos, tipo)) {
        delete inciertos[tipo];
      }
    } catch (err) {
      console.debug("limpiar pendiente incierto developer:", err);
      try {
        const inciertos = espacioDeveloper.pendientesInciertos;
        if (inciertos && typeof inciertos === "object") inciertos[tipo] = [];
      } catch (err2) {
        console.debug("vaciar pendiente incierto developer:", err2);
      }
    }
  }

  function agregarManejadorPendienteDeveloper(tipo, manejador) {
    if (typeof manejador !== "function") return false;
    const lista = pendientesDeveloperDeTipo(tipo);
    if (lista.indexOf(manejador) >= 0) return true;
    lista.push(manejador);
    return guardarPendientesDeveloperDeTipo(tipo, lista);
  }

  function quitarManejadorPendienteDeveloper(tipo, manejador) {
    const lista = pendientesDeveloperDeTipo(tipo);
    const indice = lista.indexOf(manejador);
    if (indice < 0) return true;
    lista.splice(indice, 1);
    return guardarPendientesDeveloperDeTipo(tipo, lista);
  }

  function leerRegistroEsperaApi() {
    try {
      const registro = espacioDeveloper.esperaApi;
      if (registro && typeof registro === "object") return registro;
    } catch (err) {
      console.debug("leer espera RestauracionBarras:", err);
    }
    return null;
  }

  function guardarRegistroEsperaApi(registro) {
    try {
      espacioDeveloper.esperaApi = registro;
      return true;
    } catch (err) {
      console.debug("guardar espera RestauracionBarras:", err);
      return false;
    }
  }

  function limpiarRegistroEsperaApi() {
    try {
      delete espacioDeveloper.esperaApi;
    } catch (err) {
      // Propiedad no configurable: se conserva el registro inactivo sin
      // sobrescribirlo con null para no perder referencias ya retiradas.
      console.debug("limpiar espera RestauracionBarras:", err);
    }
  }

  const $ = (id) => document.getElementById(id);
  const video = $("developer-video");
  const videoWrap = $("developer-video-wrap");
  const previa = $("developer-previa");
  const revision = $("developer-revision");
  const estadoEl = $("developer-estado");
  const avisoEl = $("developer-aviso");
  const errorEl = $("developer-error");
  const grabacionEl = $("developer-grabacion");
  const logsWrap = $("developer-logs-wrap");
  const logsLista = $("developer-logs");
  const logsVacio = $("developer-logs-vacio");
  const logsContador = $("developer-logs-contador");
  const etiquetaInput = $("developer-etiqueta");
  const etiquetaEstadoEl = $("developer-etiqueta-estado");
  const consentimientoCheck = $("developer-consentimiento");
  const confirmacionCheck = $("developer-confirmacion");
  const notasInput = $("developer-notas");
  const confianzaSelect = $("developer-confianza");
  const sinGrabadoraEl = $("developer-sin-grabadora");
  const lecturaEl = $("developer-lectura");
  const recorte = $("developer-recorte");
  const recorteInicio = $("developer-recorte-inicio");
  const recorteFin = $("developer-recorte-fin");
  const recorteInicioValor = $("developer-recorte-inicio-valor");
  const recorteFinValor = $("developer-recorte-fin-valor");
  const recorteEstado = $("developer-recorte-estado");
  const tablaCapturas = $("developer-capturas-tabla");
  const cuerpoCapturas = $("developer-capturas-cuerpo");
  const vacioCapturas = $("developer-capturas-vacio");
  const localEstadoEl = $("developer-local-estado");
  const localAyudaEl = $("developer-local-ayuda");
  const botonElegirCarpeta = $("developer-elegir-carpeta");
  if (
    !video ||
    !videoWrap ||
    !revision ||
    !etiquetaInput ||
    !consentimientoCheck ||
    !cuerpoCapturas
  ) {
    // Sin el DOM del laboratorio no se registra nada ni queda estado pendiente:
    // se retiran listeners de una evaluación anterior. Aunque una limpieza
    // falle y conserve referencias pendientes en el namespace para reintentar,
    // el estado local de esta evaluación se reinicia explícitamente.
    limpiarEsperaRestauracionBarras();
    retirarPageshowDeveloper();
    retirarPagehideDeveloper();
    forzadoPendiente = false;
    esperaApiInstalada = false;
    return;
  }

  function rutaEsDeveloper() {
    try {
      const loc = window.location;
      const pathname = loc && loc.pathname;
      if (typeof pathname !== "string") return false;
      if (!normalizarRutaDeveloper(pathname)) return false;
      const api = window.RestauracionBarras;
      if (api) {
        if (typeof api.rutaEsDeveloper === "function") {
          return Boolean(api.rutaEsDeveloper(pathname));
        }
        const rutas = api.RUTAS_DEVELOPER;
        if (rutasDeveloperUtilizables(rutas)) {
          return rutaCoincideListaDeveloper(pathname, rutas);
        }
      }
      const rutasDom = leerRutasDeveloperDom();
      if (rutasDom) return rutaCoincideListaDeveloper(pathname, rutasDom);
      return rutaCoincideListaDeveloper(pathname, rutasDeveloperFallback());
    } catch (err) {
      return false;
    }
  }

  function registroEsperaApiActivo() {
    try {
      if (typeof window === "undefined" || !window) return null;
      const registro = leerRegistroEsperaApi();
      if (registro && registro.activa === true) return registro;
    } catch (err) {
      // Sin acceso al registro se trata como ausente.
    }
    return null;
  }

  function apiRestauracionForzable() {
    try {
      const api = window.RestauracionBarras;
      if (api && typeof api.forzarRestauracionIa === "function") return api;
    } catch (err) {
      console.debug("leer restauración en developer:", err);
    }
    return null;
  }

  function esperaListenerDebeRetirarse(registro, campo) {
    if (
      registro &&
      registro.instalados &&
      typeof registro.instalados === "object"
    ) {
      return registro.instalados[campo] === true;
    }
    return typeof registro[campo] === "function";
  }

  function marcarEsperaListenerRetirado(registro, campo) {
    if (
      registro &&
      registro.instalados &&
      typeof registro.instalados === "object"
    ) {
      try {
        registro.instalados[campo] = false;
      } catch (err) {
        /* sellado */
      }
    }
  }

  function retirarEsperaApiRestauracion() {
    try {
      if (typeof window === "undefined" || !window) {
        esperaApiInstalada = false;
        return true;
      }
    } catch (err) {
      esperaApiInstalada = false;
      return false;
    }
    let registro;
    try {
      registro = leerRegistroEsperaApi();
    } catch (err) {
      console.debug("retirar espera RestauracionBarras:", err);
      esperaApiInstalada = false;
      return false;
    }
    if (!registro || typeof registro !== "object") {
      esperaApiInstalada = false;
      return true;
    }
    let fallo = false;
    const retirarListener = (destino, tipo, campo) => {
      if (!esperaListenerDebeRetirarse(registro, campo)) return;
      if (!destino || typeof destino.removeEventListener !== "function") {
        fallo = true;
        return;
      }
      try {
        destino.removeEventListener(tipo, registro[campo], OPCIONES_LISTENER);
        marcarEsperaListenerRetirado(registro, campo);
      } catch (err) {
        fallo = true;
        console.debug("retirar espera RestauracionBarras:", err);
      }
    };
    const eventoApi =
      typeof registro.eventoApi === "string" && registro.eventoApi
        ? registro.eventoApi
        : eventoApiRestauracionLista();
    retirarListener(window, eventoApi, "apiLista");
    retirarListener(window, "load", "load");
    if (typeof document !== "undefined" && document) {
      retirarListener(document, "DOMContentLoaded", "domContentLoaded");
    } else if (esperaListenerDebeRetirarse(registro, "domContentLoaded")) {
      fallo = true;
    }
    if (fallo) {
      // Conserva el registro en window para reintentar la retirada sin perder
      // las referencias de los listeners.
      esperaApiInstalada = Boolean(registroEsperaApiActivo());
      return false;
    }
    try {
      registro.activa = false;
    } catch (err) {
      console.debug("marcar espera RestauracionBarras:", err);
    }
    limpiarRegistroEsperaApi();
    esperaApiInstalada = false;
    return true;
  }

  function limpiarEsperaRestauracionBarras() {
    const retirado = retirarEsperaApiRestauracion();
    forzadoPendiente = !retirado;
  }

  function reintentarForzarPendiente() {
    if (!forzadoPendiente) return;
    if (!rutaEsDeveloper()) {
      limpiarEsperaRestauracionBarras();
      return;
    }
    forzarRestauracionDeveloper();
  }

  // Indica si el documento ya terminó su carga normal: solo entonces carece
  // de sentido depender de DOMContentLoaded/load y la espera se limita al
  // evento de API lista. Antes de cargar (o con readyState desconocido en
  // entornos mínimos) se permiten también load/DOMContentLoaded.
  function documentoYaCargadoParaEspera() {
    try {
      if (typeof document === "undefined" || !document) return true;
      const estado = document.readyState;
      if (typeof estado !== "string" || !estado) return true;
      return estado === "complete";
    } catch (err) {
      return true;
    }
  }

  // Instala en `registro` los listeners de espera que aún no estén activos;
  // los ya instalados se conservan para no duplicarlos. Devuelve false si no
  // pudo dejar un camino completo de reintento.
  function instalarListenersEsperaApi(registro, soloEventoApi, reintentar) {
    if (!registro || typeof registro !== "object") return false;
    const instalar = (destino, tipo, campo) => {
      if (esperaListenerDebeRetirarse(registro, campo)) return true;
      const anterior = registro[campo];
      try {
        registro[campo] = reintentar;
      } catch (err) {
        console.debug("preparar listener espera RestauracionBarras:", err);
        return false;
      }
      try {
        destino.addEventListener(tipo, reintentar, OPCIONES_LISTENER);
      } catch (err) {
        console.debug("esperar RestauracionBarras:", err);
        try {
          registro[campo] = typeof anterior === "function" ? anterior : null;
        } catch (err2) {
          console.debug("revertir listener espera RestauracionBarras:", err2);
        }
        return false;
      }
      if (registro.instalados && typeof registro.instalados === "object") {
        try {
          registro.instalados[campo] = true;
        } catch (err) {
          console.debug("marcar listener espera RestauracionBarras:", err);
          try {
            destino.removeEventListener(tipo, reintentar, OPCIONES_LISTENER);
          } catch (err2) {
            console.debug("revertir alta espera RestauracionBarras:", err2);
          }
          try {
            registro[campo] = typeof anterior === "function" ? anterior : null;
          } catch (err3) {
            console.debug("revertir ref espera RestauracionBarras:", err3);
          }
          return false;
        }
      }
      return true;
    };
    try {
      if (
        typeof window === "undefined" ||
        !window ||
        typeof window.addEventListener !== "function"
      )
        return false;
      let instalado = instalar(
        window,
        registro.eventoApi || eventoApiRestauracionLista(),
        "apiLista",
      );
      if (instalado && !soloEventoApi) {
        instalado = instalar(window, "load", "load");
      }
      if (
        instalado &&
        !soloEventoApi &&
        typeof document !== "undefined" &&
        document &&
        typeof document.addEventListener === "function"
      ) {
        instalado = instalar(document, "DOMContentLoaded", "domContentLoaded");
      }
      return instalado;
    } catch (err) {
      console.debug("esperar RestauracionBarras:", err);
      return false;
    }
  }

  function instalarEsperaRestauracionBarras(opciones = {}) {
    const soloEventoApi = Boolean(opciones && opciones.soloEventoApi);
    try {
      if (typeof window === "undefined" || !window) return;
    } catch (err) {
      return;
    }
    let existente;
    try {
      existente = leerRegistroEsperaApi();
    } catch (err) {
      existente = null;
    }
    esperaApiInstalada = Boolean(
      existente && typeof existente === "object" && existente.activa === true,
    );
    const reintentar = () => reintentarForzarPendiente();
    if (esperaApiInstalada) {
      // Reevaluación o reintento con la espera ya activa: si la API ya está
      // disponible se intenta forzar antes de conservar la espera; solo se
      // mantiene la espera mientras la API siga ausente. Si una retirada
      // parcial dejó listeners marcados como retirados, se completan los
      // faltantes sin duplicar los que siguen activos.
      forzadoPendiente = true;
      if (apiRestauracionForzable()) {
        forzarRestauracionDeveloper(opciones);
        return;
      }
      const activo = registroEsperaApiActivo();
      if (
        activo &&
        !instalarListenersEsperaApi(activo, soloEventoApi, reintentar)
      ) {
        esperaApiInstalada = Boolean(registroEsperaApiActivo());
      }
      return;
    }
    if (!retirarEsperaApiRestauracion()) {
      // Retirada parcial: no se puede rearmar todo sin riesgo de duplicar los
      // listeners que siguen activos. Se reutiliza el registro conservado y se
      // instalan solo los listeners faltantes para no perder el reintento.
      const parcial = leerRegistroEsperaApi();
      if (!parcial || typeof parcial !== "object") return;
      forzadoPendiente = true;
      const completo = instalarListenersEsperaApi(
        parcial,
        soloEventoApi,
        reintentar,
      );
      if (completo) {
        try {
          parcial.activa = true;
        } catch (err) {
          console.debug("activar espera RestauracionBarras:", err);
        }
        esperaApiInstalada = true;
      } else {
        esperaApiInstalada = Boolean(registroEsperaApiActivo());
      }
      if (apiRestauracionForzable()) forzarRestauracionDeveloper(opciones);
      return;
    }
    const registro = {
      eventoApi: eventoApiRestauracionLista(),
      apiLista: reintentar,
      load: reintentar,
      domContentLoaded: reintentar,
      instalados: { apiLista: false, load: false, domContentLoaded: false },
      activa: false,
    };
    if (!guardarRegistroEsperaApi(registro)) {
      console.debug(
        "esperar RestauracionBarras: no se pudo guardar el registro",
      );
      return;
    }
    if (!instalarListenersEsperaApi(registro, soloEventoApi, reintentar)) {
      // Alta fallida: solo se conservan referencias de lo realmente agregado
      // para poder retirarlo, y el registro queda inactivo (no bloquea).
      retirarEsperaApiRestauracion();
      esperaApiInstalada = false;
      return;
    }
    registro.activa = true;
    esperaApiInstalada = true;
  }

  function forzarRestauracionDeveloper(opciones = {}) {
    if (!rutaEsDeveloper()) {
      limpiarEsperaRestauracionBarras();
      return false;
    }
    const api = apiRestauracionForzable();
    if (!api) {
      forzadoPendiente = true;
      instalarEsperaRestauracionBarras(opciones);
      return false;
    }
    try {
      if (
        typeof api.restauracionForzadaActiva === "function" &&
        api.restauracionForzadaActiva()
      ) {
        limpiarEsperaRestauracionBarras();
        return true;
      }
      const aplicado = Boolean(api.forzarRestauracionIa(true));
      if (
        aplicado ||
        (typeof api.restauracionForzadaActiva === "function" &&
          api.restauracionForzadaActiva())
      ) {
        limpiarEsperaRestauracionBarras();
        return true;
      }
      forzadoPendiente = true;
      // Si ya hay una espera activa, instalarEsperaRestauracionBarras la
      // conserva sin rearmar listeners y solo reintenta el forzado una vez;
      // así la reevaluación reintenta y la cámara no duplica la espera.
      if (!esperaApiInstalada) instalarEsperaRestauracionBarras(opciones);
      return false;
    } catch (err) {
      // Fallo de un solo intento: la API está presente pero su invocación
      // lanzó. Se registra con warn para diagnóstico, se distingue de la API
      // ausente, se limpia la espera y no se reinstala para no reintentar en
      // bucle desde cada evento con una API rota; páginas/cámara pueden
      // volver a intentarlo de forma explícita.
      console.warn(
        "forzar restauración en developer (fallo único, sin reintento en espera):",
        err,
      );
      forzadoPendiente = false;
      retirarEsperaApiRestauracion();
      return false;
    }
  }

  function reintentarForzarAlUsarCamara() {
    if (!rutaEsDeveloper()) {
      limpiarEsperaRestauracionBarras();
      return;
    }
    // Solo se limita al evento de API lista si el documento ya terminó su
    // carga; al abrir la cámara antes de load/DOMContentLoaded hay que dejar
    // también esos listeners para no perder el reintento.
    const opciones = { soloEventoApi: documentoYaCargadoParaEspera() };
    if (apiRestauracionForzable()) {
      forzarRestauracionDeveloper(opciones);
      return;
    }
    // API ausente: se conserva la espera activa y se completan listeners
    // faltantes si los hubiera; si no existe, se instala según el estado del
    // documento.
    forzadoPendiente = true;
    instalarEsperaRestauracionBarras(opciones);
  }

  function retirarManejadorDeveloper(tipo) {
    let hayVentana;
    try {
      hayVentana = typeof window !== "undefined" && Boolean(window);
    } catch (err) {
      hayVentana = false;
    }
    if (!hayVentana) return true;
    const candidatos = [];
    const agregar = (manejador) => {
      if (
        typeof manejador === "function" &&
        candidatos.indexOf(manejador) < 0
      ) {
        candidatos.push(manejador);
      }
    };
    agregar(leerManejadorDeveloper(tipo));
    for (const pendiente of pendientesDeveloperDeTipo(tipo)) agregar(pendiente);
    if (candidatos.length === 0) {
      guardarPendientesDeveloperDeTipo(tipo, []);
      limpiarPendientesInciertosDeveloper(tipo);
      return true;
    }
    if (typeof window.removeEventListener !== "function") {
      for (const candidato of candidatos) {
        agregarManejadorPendienteDeveloper(tipo, candidato);
      }
      return false;
    }
    let fallo = false;
    for (const candidato of candidatos) {
      const incierto = esPendienteInciertoDeveloper(tipo, candidato);
      try {
        window.removeEventListener(tipo, candidato, OPCIONES_LISTENER);
        if (leerManejadorDeveloper(tipo) === candidato) {
          guardarManejadorDeveloper(tipo, null);
        }
        // Una referencia incierta (alta que pudo quedar registrada antes de
        // lanzar) no se descarta solo porque removeEventListener no lance:
        // se conserva hasta que un alta posterior confirme el reemplazo.
        if (!incierto) quitarManejadorPendienteDeveloper(tipo, candidato);
      } catch (err) {
        // Se conserva la referencia anterior (como pendiente) para reintentar
        // la retirada sin agregar un listener duplicado.
        fallo = true;
        agregarManejadorPendienteDeveloper(tipo, candidato);
        if (incierto) marcarPendienteInciertoDeveloper(tipo, candidato);
        console.debug("retirar " + tipo + " developer:", err);
      }
    }
    if (!fallo) {
      const vigente = leerManejadorDeveloper(tipo);
      if (typeof vigente === "function" && candidatos.indexOf(vigente) >= 0) {
        guardarManejadorDeveloper(tipo, null);
      }
      const restantes = [];
      for (const pendiente of pendientesDeveloperDeTipo(tipo)) {
        if (esPendienteInciertoDeveloper(tipo, pendiente)) {
          restantes.push(pendiente);
        }
      }
      if (restantes.length === 0) {
        guardarPendientesDeveloperDeTipo(tipo, []);
        limpiarPendientesInciertosDeveloper(tipo);
      } else {
        guardarPendientesDeveloperDeTipo(tipo, restantes);
      }
    }
    return !fallo;
  }

  function registrarManejadorDeveloper(tipo, manejador) {
    if (typeof manejador !== "function") return false;
    if (!retirarManejadorDeveloper(tipo)) {
      // No se pudo retirar el manejador anterior: no se agrega otro para no
      // duplicar listeners.
      return false;
    }
    try {
      if (
        typeof window === "undefined" ||
        !window ||
        typeof window.addEventListener !== "function"
      )
        return false;
    } catch (err) {
      return false;
    }
    // Se guarda la referencia en el namespace antes de registrar; no se borra
    // ninguna propiedad global, solo se reemplaza el campo, de modo que una
    // propiedad no configurable/borrado fallido no impide re-registrar. Si el
    // alta falla se revierte la referencia y se retira el alta parcial.
    if (!guardarManejadorDeveloper(tipo, manejador)) return false;
    try {
      window.addEventListener(tipo, manejador, OPCIONES_LISTENER);
    } catch (err) {
      console.debug("registrar " + tipo + " developer:", err);
      try {
        if (typeof window.removeEventListener === "function") {
          window.removeEventListener(tipo, manejador, OPCIONES_LISTENER);
        }
      } catch (errRetiro) {
        console.debug("revertir " + tipo + " developer:", errRetiro);
      }
      if (leerManejadorDeveloper(tipo) === manejador) {
        guardarManejadorDeveloper(tipo, null);
      }
      // El alta pudo quedar registrada antes de lanzar y el retiro inmediato
      // no confirma si realmente se retiró: la referencia queda pendiente e
      // incierta hasta un alta posterior.
      agregarManejadorPendienteDeveloper(tipo, manejador);
      marcarPendienteInciertoDeveloper(tipo, manejador);
      return false;
    }
    // Alta confirmada: los pendientes de este tipo ya se intentaron retirar
    // antes de registrar; se limpian también los inciertos.
    guardarPendientesDeveloperDeTipo(tipo, []);
    limpiarPendientesInciertosDeveloper(tipo);
    return true;
  }

  function retirarPageshowDeveloper() {
    return retirarManejadorDeveloper("pageshow");
  }

  function registrarPageshowDeveloper() {
    if (!rutaEsDeveloper()) {
      retirarPageshowDeveloper();
      return;
    }
    const manejador = (evento) => {
      if (!rutaEsDeveloper()) {
        limpiarEsperaRestauracionBarras();
        return;
      }
      // Contrato: pagehide limpia la sobrescritura al abandonar la página. Al
      // volver desde la caché de retroceso (persisted === true) hay que
      // reaplicarla; en una carga normal (persisted === false) ya la aplicó el
      // arranque del módulo, así que se omite para no duplicar trabajo. Un
      // pageshow sintético sin persisted se reaplica de forma conservadora.
      if (evento && evento.persisted === false) return;
      forzarRestauracionDeveloper();
      actualizarBotones();
      detenerLectorEtiqueta();
      iniciarLectorEtiqueta();
    };
    registrarManejadorDeveloper("pageshow", manejador);
  }

  function retirarPagehideDeveloper() {
    return retirarManejadorDeveloper("pagehide");
  }

  function registrarPagehideDeveloper(manejador) {
    const registrado = registrarManejadorDeveloper("pagehide", manejador);
    if (!registrado) {
      console.warn("no se pudo registrar el manejador pagehide de developer");
    }
    return registrado;
  }

  // Solo se fuerza cuando la página del laboratorio está disponible; así un
  // script cargado en otro contexto no altera RestauracionBarras globalmente.
  forzarRestauracionDeveloper();
  registrarPageshowDeveloper();

  const botones = {
    iniciar: $("developer-camara-iniciar"),
    detener: $("developer-camara-detener"),
    grabar: $("developer-grabar"),
    parar: $("developer-detener-grabacion"),
    descartar: $("developer-descartar"),
    guardar: $("developer-guardar"),
    guardarEnviar: $("developer-guardar-enviar"),
    enviar: $("developer-enviar"),
    soloLogs: $("developer-guardar-solo-logs"),
    limpiarLogs: $("developer-logs-limpiar"),
    recorteReproducir: $("developer-reproducir-seleccion"),
    recorteRestablecer: $("developer-recorte-restablecer"),
  };

  const MIN_ETIQUETA = 6;
  const MAX_ETIQUETA = 40;
  let PATRON_ETIQUETA = new RegExp(
    `^[A-Za-z0-9-]{${MIN_ETIQUETA},${MAX_ETIQUETA}}$`,
  );
  try {
    let fuente =
      etiquetaInput.getAttribute("pattern") ||
      `^[A-Za-z0-9-]{${MIN_ETIQUETA},${MAX_ETIQUETA}}$`;
    if (!fuente.startsWith("^")) fuente = "^" + fuente;
    if (!fuente.endsWith("$")) fuente += "$";
    const patron = new RegExp(fuente);
    // Sin flags g/y para que test() no dependa de lastIndex al repetirse.
    PATRON_ETIQUETA = new RegExp(
      patron.source,
      patron.flags.replace(/[gy]/g, ""),
    );
  } catch (err) {
    console.warn(
      "patrón de etiqueta inválido; se usa el patrón por defecto:",
      err,
    );
  }

  function etiquetaCumplePatron(valor) {
    return PATRON_ETIQUETA.test(valor);
  }

  function mostrarEstadoEtiquetaLector(claveI18n) {
    if (!etiquetaEstadoEl) return;
    const mensaje = claveI18n ? texto(claveI18n) : "";
    etiquetaEstadoEl.textContent = mensaje;
    etiquetaEstadoEl.hidden = !mensaje;
  }

  function enfocarEtiquetaAlFinal() {
    if (!etiquetaInput || etiquetaInput.disabled) return;
    if (hayDialogoAbiertoQueBloqueaEtiqueta()) return;
    try {
      const activo = document.activeElement;
      if (
        activo &&
        activo !== etiquetaInput &&
        typeof activo.matches === "function" &&
        activo.matches("input, textarea, select")
      )
        return;
      etiquetaInput.focus();
      const fin = etiquetaInput.value.length;
      if (typeof etiquetaInput.setSelectionRange === "function") {
        etiquetaInput.setSelectionRange(fin, fin);
      }
    } catch (err) {
      console.debug("enfocar etiqueta del lector USB:", err);
    }
  }

  // El lector USB o Bluetooth en modo teclado llena la etiqueta desde cualquier
  // foco de la página y la deja editable; si la lectura cambia el valor, se
  // desmarca la confirmación para que la persona vuelva a confirmar la etiqueta.
  let capturadorLectorEtiqueta = null;

  function hayDialogoAbiertoQueBloqueaEtiqueta() {
    try {
      const abiertos = document.querySelectorAll
        ? document.querySelectorAll("dialog[open]")
        : [];
      if (!abiertos || !abiertos.length) return false;
      if (!etiquetaInput || typeof etiquetaInput.closest !== "function")
        return false;
      return !etiquetaInput.closest("dialog[open]");
    } catch (err) {
      return false;
    }
  }

  function aplicarLecturaLectorEtiqueta(lectura) {
    try {
      if (!etiquetaInput) return;
      if (hayDialogoAbiertoQueBloqueaEtiqueta()) {
        mostrarEstadoEtiquetaLector("developer.lector_etiqueta_bloqueada");
        return;
      }
      const valor = String(lectura || "").trim();
      if (!valor) {
        mostrarEstadoEtiquetaLector("");
        return;
      }
      if (etiquetaInput.disabled) {
        mostrarEstadoEtiquetaLector("developer.lector_etiqueta_bloqueada");
        return;
      }
      const maxAttr = Number(etiquetaInput.getAttribute("maxlength"));
      const minAttr = Number(etiquetaInput.getAttribute("minlength"));
      const maximo =
        Number.isFinite(maxAttr) && maxAttr > 0 ? maxAttr : MAX_ETIQUETA;
      const minimo =
        Number.isFinite(minAttr) && minAttr > 0 ? minAttr : MIN_ETIQUETA;
      if (
        valor.length > maximo ||
        valor.length < minimo ||
        !etiquetaCumplePatron(valor)
      ) {
        mostrarEstadoEtiquetaLector("developer.lector_etiqueta_invalida");
        return;
      }
      const valorAnterior = etiquetaInput.value;
      etiquetaInput.value = valor;
      if (typeof etiquetaInput.setCustomValidity === "function")
        etiquetaInput.setCustomValidity("");
      if (valorAnterior !== valor) {
        if (confirmacionCheck) confirmacionCheck.checked = false;
        actualizarBotones();
      }
      etiquetaInput.dispatchEvent(new Event("input", { bubbles: true }));
      // El listener de input limpia el aviso del lector; se escribe después para conservarlo.
      mostrarEstadoEtiquetaLector("developer.lector_etiqueta_aplicada");
      enfocarEtiquetaAlFinal();
    } catch (err) {
      console.debug("aplicar lectura USB a la etiqueta:", err);
    }
  }

  function iniciarLectorEtiqueta() {
    if (!etiquetaInput || capturadorLectorEtiqueta) return;
    const api = window.LectorUSB;
    if (!api || typeof api.crearCapturador !== "function") return;
    // En /developer no hay otro capturador; si algún módulo ya instaló uno en
    // este documento no se duplican listeners globales (mismo criterio que
    // verificacion_documento.js).
    if (
      typeof api.tieneCapturador === "function" &&
      api.tieneCapturador(document)
    )
      return;
    try {
      capturadorLectorEtiqueta = api.crearCapturador({
        alEscanear: aplicarLecturaLectorEtiqueta,
        alActividad: (info) => {
          if (!info || info.tipo !== "overflow") return;
          const clave =
            etiquetaInput && etiquetaInput.disabled
              ? "developer.lector_etiqueta_bloqueada"
              : "developer.lector_etiqueta_larga";
          mostrarEstadoEtiquetaLector(clave);
        },
      });
    } catch (err) {
      capturadorLectorEtiqueta = null;
      console.error("iniciar lector USB de la etiqueta:", err);
    }
  }

  function detenerLectorEtiqueta() {
    if (!capturadorLectorEtiqueta) return;
    try {
      capturadorLectorEtiqueta.destruir();
      capturadorLectorEtiqueta = null;
    } catch (err) {
      console.error("detener lector USB de la etiqueta:", err);
    }
  }

  const labIa = $("lab-ia");
  const MAX_VIDEO_BYTES =
    Number(labIa && labIa.dataset.maxVideoBytes) || 15 * 1024 * 1024;
  const MAX_DURACION_MS = Number(labIa && labIa.dataset.maxDuracionMs) || 60000;
  const INTERVALO_LECTURA_MS = 150;
  const MAX_LOGS_VISIBLES = 80;
  const URL_REVOKE_DELAY_MS = 30000;
  const descargasActivas = new Set();
  const CLAVES_ETIQUETA = Object.freeze({
    pendiente_confirmacion: "developer.etiqueta_estado_pendiente_confirmacion",
    confirmada: "developer.etiqueta_estado_confirmada",
    rechazada: "developer.etiqueta_estado_rechazada",
  });
  const CLAVES_ENVIO = Object.freeze({
    no_enviado: "developer.envio_estado_no_enviado",
    enviando: "developer.envio_estado_enviando",
    enviado: "developer.envio_estado_enviado",
    error: "developer.envio_estado_error",
    no_configurado: "developer.envio_estado_no_configurado",
  });
  const CLAVES_INGESTA = Object.freeze({
    pendiente: "developer.ingesta_estado_pendiente",
    manual: "developer.ingesta_estado_manual",
    subida: "developer.ingesta_estado_subida",
  });

  const estado = {
    camara: false,
    grabando: false,
    enviando: false,
    sinGrabadora: false,
    stream: null,
    reader: null,
    bucle: null,
    detector: null,
    recorder: null,
    chunks: [],
    blob: null,
    previewUrl: "",
    mime: "",
    durationMs: 0,
    trimStartMs: 0,
    trimEndMs: 0,
    inicioGrabacion: 0,
    sesionEventosDesde: 0,
    logsSnapshot: null,
    guardadaUuid: null,
    intervaloIndicador: null,
    detectando: false,
    sobreLimite: false,
    finalizandoGrabacion: false,
    listenerTramo: null,
    bytesGrabados: 0,
    guardando: false,
    grabacionIncompleta: false,
    capturaPendienteLocal: null,
    camaraInfo: null,
    anchoPx: 0,
    altoPx: 0,
  };
  const enviosEnCurso = new Set();

  // El video vive en el equipo de la persona: se escribe en la carpeta local
  // elegida (File System Access API) y se guarda en IndexedDB hasta enviarlo.
  // El servidor solo recibe el video de forma transitoria al mandar el correo.
  const soportaCarpetaLocal = typeof window.showDirectoryPicker === "function";
  const DB_LOCAL = "vie_developer_local";
  const ALMACEN_LOCAL = "archivos";
  let carpetaLocal = null;

  function abrirDbLocal() {
    return new Promise((resolve, reject) => {
      if (!window.indexedDB) {
        reject(new Error("sin indexedDB"));
        return;
      }
      const solicitud = window.indexedDB.open(DB_LOCAL, 1);
      solicitud.onupgradeneeded = () => {
        const db = solicitud.result;
        if (!db.objectStoreNames.contains(ALMACEN_LOCAL))
          db.createObjectStore(ALMACEN_LOCAL);
      };
      solicitud.onsuccess = () => resolve(solicitud.result);
      solicitud.onerror = () =>
        reject(solicitud.error || new Error("indexedDB"));
    });
  }

  async function leerAlmacenLocal(clave) {
    const db = await abrirDbLocal();
    try {
      return await new Promise((resolve, reject) => {
        const tx = db.transaction(ALMACEN_LOCAL, "readonly");
        const peticion = tx.objectStore(ALMACEN_LOCAL).get(clave);
        peticion.onsuccess = () => resolve(peticion.result ?? null);
        peticion.onerror = () =>
          reject(peticion.error || new Error("indexedDB"));
      });
    } finally {
      db.close();
    }
  }

  async function guardarAlmacenLocal(clave, valor) {
    const db = await abrirDbLocal();
    try {
      await new Promise((resolve, reject) => {
        const tx = db.transaction(ALMACEN_LOCAL, "readwrite");
        tx.objectStore(ALMACEN_LOCAL).put(valor, clave);
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error || new Error("indexedDB"));
        tx.onabort = () => reject(tx.error || new Error("indexedDB"));
      });
    } finally {
      db.close();
    }
  }

  async function borrarAlmacenLocal(clave) {
    const db = await abrirDbLocal();
    try {
      await new Promise((resolve, reject) => {
        const tx = db.transaction(ALMACEN_LOCAL, "readwrite");
        tx.objectStore(ALMACEN_LOCAL).delete(clave);
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error || new Error("indexedDB"));
        tx.onabort = () => reject(tx.error || new Error("indexedDB"));
      });
    } finally {
      db.close();
    }
  }

  function extensionDeMime(mime) {
    const base = String(mime || "")
      .split(";")[0]
      .trim()
      .toLowerCase();
    if (base === "video/mp4") return ".mp4";
    if (base === "video/quicktime") return ".mov";
    return ".webm";
  }

  function claveVideoLocal(uuid) {
    return "captura:" + uuid;
  }

  function nombreVideoDe(uuid, mime) {
    return "captura-" + String(uuid || "") + extensionDeMime(mime);
  }

  function nombreJsonDe(uuid) {
    return "captura-" + String(uuid || "") + ".json";
  }

  function mostrarEstadoCarpetaLocal(clave, datos) {
    if (localEstadoEl) localEstadoEl.textContent = texto(clave, datos || {});
  }

  function actualizarBotonCarpeta() {
    if (localAyudaEl) {
      localAyudaEl.hidden = !soportaCarpetaLocal;
    }
    const ayudaVisible =
      soportaCarpetaLocal &&
      Boolean(localAyudaEl && localAyudaEl.id && !localAyudaEl.hidden);
    if (botonElegirCarpeta) {
      botonElegirCarpeta.textContent = texto(
        carpetaLocal ? "developer.cambiar_carpeta" : "developer.elegir_carpeta",
      );
      botonElegirCarpeta.hidden = !soportaCarpetaLocal;
      if (ayudaVisible) {
        botonElegirCarpeta.setAttribute("aria-describedby", localAyudaEl.id);
      } else {
        botonElegirCarpeta.removeAttribute("aria-describedby");
      }
    }
  }

  async function permisoCarpeta(handle, interactivo) {
    if (!handle) return false;
    try {
      if (typeof handle.queryPermission !== "function") return true;
      let permiso = await handle.queryPermission({ mode: "readwrite" });
      if (permiso === "granted") return true;
      if (!interactivo || typeof handle.requestPermission !== "function")
        return false;
      permiso = await handle.requestPermission({ mode: "readwrite" });
      return permiso === "granted";
    } catch (err) {
      console.debug("permiso carpeta local:", err);
      return false;
    }
  }

  async function cargarCarpetaLocal() {
    try {
      if (!soportaCarpetaLocal) {
        mostrarEstadoCarpetaLocal("developer.local_sin_soporte");
        return;
      }
      const guardada = await leerAlmacenLocal("carpeta");
      if (carpetaLocal) return;
      if (!guardada) {
        mostrarEstadoCarpetaLocal("developer.local_estado_inicial");
        return;
      }
      // Se restaura el manejador guardado en IndexedDB aunque el permiso
      // esté pendiente: Guardar lo pide sobre la misma carpeta sin abrir el
      // selector, y el botón permite cambiar de dirección.
      carpetaLocal = guardada;
      if (await permisoCarpeta(guardada, false)) {
        mostrarEstadoCarpetaLocal("developer.local_carpeta", {
          carpeta: guardada.name || "",
        });
      } else {
        mostrarEstadoCarpetaLocal("developer.local_carpeta_permiso", {
          carpeta: guardada.name || "",
        });
      }
    } catch (err) {
      console.debug("cargar carpeta local:", err);
      mostrarEstadoCarpetaLocal("developer.local_estado_inicial");
    } finally {
      actualizarBotonCarpeta();
    }
  }

  async function elegirCarpetaLocal() {
    if (!soportaCarpetaLocal) {
      mostrarError("developer.local_sin_soporte");
      return null;
    }
    const teniaCarpeta = Boolean(carpetaLocal);
    try {
      const handle = await window.showDirectoryPicker({
        id: "vie-developer-capturas",
        mode: "readwrite",
      });
      if (!(await permisoCarpeta(handle, true))) {
        mostrarError("developer.carpeta_permiso");
        return null;
      }
      carpetaLocal = handle;
      actualizarBotonCarpeta();
      try {
        await guardarAlmacenLocal("carpeta", handle);
      } catch (err) {
        console.debug("guardar carpeta local:", err);
      }
      mostrarEstadoCarpetaLocal("developer.local_carpeta", {
        carpeta: handle.name || "",
      });
      return handle;
    } catch (err) {
      if (err && err.name === "AbortError") {
        if (teniaCarpeta) {
          mostrarEstadoCarpetaLocal("developer.local_carpeta", {
            carpeta: carpetaLocal.name || "",
          });
        } else {
          mostrarError("developer.carpeta_requerida");
        }
      } else {
        console.error("elegir carpeta local:", err);
        mostrarError("developer.local_error");
      }
      return null;
    }
  }

  async function carpetaListaParaGuardar() {
    if (!soportaCarpetaLocal) return null;
    // Sin await previo cuando no hay carpeta en memoria: showDirectoryPicker
    // necesita la activación transitoria del clic de Guardar.
    if (!carpetaLocal) return elegirCarpetaLocal();
    if (await permisoCarpeta(carpetaLocal, true)) return carpetaLocal;
    // No se abre el selector después de un await: se conserva la carpeta
    // guardada para reintentar o cambiarla con el botón dedicado.
    mostrarEstadoCarpetaLocal("developer.local_carpeta_permiso", {
      carpeta: carpetaLocal.name || "",
    });
    mostrarError("developer.carpeta_permiso");
    return null;
  }

  async function escribirArchivoLocal(carpeta, nombre, contenido) {
    let existia = true;
    try {
      await carpeta.getFileHandle(nombre);
    } catch (err) {
      existia = false;
    }
    let archivo = null;
    let escritor = null;
    try {
      archivo = await carpeta.getFileHandle(nombre, { create: true });
      escritor = await archivo.createWritable();
      await escritor.write(contenido);
      await escritor.close();
      escritor = null;
    } catch (err) {
      if (escritor) {
        try {
          await escritor.abort();
        } catch (abortErr) {
          console.debug("abortar archivo local:", abortErr);
        }
      }
      err.archivoTocado = Boolean(archivo) && !existia;
      throw err;
    }
  }

  function descargarLocal(nombre, contenido, tipo) {
    const blob =
      contenido instanceof Blob
        ? contenido
        : new Blob([contenido], { type: tipo || "application/octet-stream" });
    const url = URL.createObjectURL(blob);
    descargasActivas.add(url);
    const enlace = document.createElement("a");
    enlace.href = url;
    enlace.download = nombre;
    enlace.rel = "noopener";
    document.body.appendChild(enlace);
    enlace.click();
    enlace.remove();
    setTimeout(() => {
      descargasActivas.delete(url);
      try {
        URL.revokeObjectURL(url);
      } catch {
        /* sin URL */
      }
    }, URL_REVOKE_DELAY_MS);
  }

  async function sha256Hex(blob) {
    if (
      !window.crypto ||
      !window.crypto.subtle ||
      typeof blob.arrayBuffer !== "function"
    ) {
      return "";
    }
    const buffer = await blob.arrayBuffer();
    const digest = await window.crypto.subtle.digest("SHA-256", buffer);
    return Array.from(new Uint8Array(digest))
      .map((byte) => byte.toString(16).padStart(2, "0"))
      .join("");
  }

  async function persistirCapturaLocal(captura, blobVideo, sidecar, conVideo) {
    if (!captura || !captura.uuid) return false;
    const nombreJson = captura.json_archivo || nombreJsonDe(captura.uuid);
    const nombreVideo =
      captura.video_archivo ||
      nombreVideoDe(captura.uuid, captura.video_mime || estado.mime);
    const json = JSON.stringify(sidecar || {}, null, 2);
    if (soportaCarpetaLocal) {
      if (!carpetaLocal || !(await permisoCarpeta(carpetaLocal, false)))
        return false;
    }
    const clave = claveVideoLocal(captura.uuid);
    // Primero el blob de IndexedDB: si falla la cuota no quedan archivos sueltos.
    if (conVideo && blobVideo) {
      try {
        await guardarAlmacenLocal(clave, blobVideo);
      } catch (err) {
        console.error("guardar video local:", err);
        return false;
      }
    }
    const tocados = [];
    try {
      if (soportaCarpetaLocal) {
        if (conVideo && blobVideo) {
          try {
            await escribirArchivoLocal(carpetaLocal, nombreVideo, blobVideo);
            tocados.push(nombreVideo);
          } catch (err) {
            if (err.archivoTocado) tocados.push(nombreVideo);
            throw err;
          }
        }
        try {
          await escribirArchivoLocal(
            carpetaLocal,
            nombreJson,
            new Blob([json], { type: "application/json" }),
          );
          tocados.push(nombreJson);
        } catch (err) {
          if (err.archivoTocado) tocados.push(nombreJson);
          throw err;
        }
      } else if (conVideo && blobVideo) {
        // El JSON queda disponible en la acción Descargar JSON de la fila.
        descargarLocal(nombreVideo, blobVideo, blobVideo.type);
      }
    } catch (err) {
      console.error("escribir archivo local:", err);
      if (conVideo && blobVideo) {
        try {
          await borrarAlmacenLocal(clave);
        } catch (borradoErr) {
          console.debug("borrar video local:", borradoErr);
        }
      }
      if (
        soportaCarpetaLocal &&
        typeof carpetaLocal.removeEntry === "function"
      ) {
        for (const nombre of tocados) {
          try {
            await carpetaLocal.removeEntry(nombre);
          } catch (borradoErr) {
            console.debug("limpiar archivo local:", borradoErr);
          }
        }
      }
      return false;
    }
    return true;
  }

  function flujoOcupado() {
    return Boolean(
      estado.guardando || estado.enviando || enviosEnCurso.size > 0,
    );
  }
  let desuscribirRegistroIA = null;

  function texto(clave, datos) {
    try {
      if (typeof window.t === "function") return window.t(clave, datos || {});
    } catch (err) {
      /* cae a la clave */
    }
    return clave;
  }

  let localeResuelto = "";
  const formatosNumero = new Map();

  function localeActual() {
    if (localeResuelto) return localeResuelto;
    try {
      if (typeof window.localeDeIdioma === "function") {
        localeResuelto = window.localeDeIdioma();
        return localeResuelto;
      }
    } catch (err) {
      /* usa el locale del documento */
    }
    localeResuelto = document.documentElement.lang || "es-CO";
    return localeResuelto;
  }

  function formatearNumero(valor, decimales = 1) {
    const numero = Number(valor) || 0;
    try {
      let formato = formatosNumero.get(decimales);
      if (!formato) {
        formato = new Intl.NumberFormat(localeActual(), {
          minimumFractionDigits: decimales,
          maximumFractionDigits: decimales,
        });
        formatosNumero.set(decimales, formato);
      }
      return formato.format(numero);
    } catch (err) {
      return numero.toFixed(decimales);
    }
  }

  function formatearSegundos(ms) {
    return formatearNumero((Number(ms) || 0) / 1000, 1) + " s";
  }

  function formatearTamano(bytes) {
    const numero = Number(bytes) || 0;
    if (numero >= 1024 * 1024)
      return formatearNumero(numero / (1024 * 1024), 2) + " MB";
    return Math.round(numero / 1024) + " KB";
  }

  function mostrarEstado(clave, datos) {
    if (estadoEl) estadoEl.textContent = texto(clave, datos);
  }

  function limpiarAvisos() {
    if (avisoEl) {
      avisoEl.hidden = true;
      avisoEl.textContent = "";
    }
    if (errorEl) {
      errorEl.hidden = true;
      errorEl.textContent = "";
    }
  }

  function mostrarAviso(clave, datos) {
    if (!avisoEl) return;
    avisoEl.textContent = texto(clave, datos);
    avisoEl.hidden = false;
    if (errorEl) {
      errorEl.hidden = true;
      errorEl.textContent = "";
    }
  }

  function mostrarError(claveOTexto, directo = false) {
    if (!errorEl) return;
    errorEl.textContent = directo ? String(claveOTexto) : texto(claveOTexto);
    errorEl.hidden = false;
    if (avisoEl) {
      avisoEl.hidden = true;
      avisoEl.textContent = "";
    }
  }

  function detalleError(datos) {
    if (datos && typeof datos.detail === "string" && datos.detail.trim())
      return datos.detail;
    return texto("developer.error_generico");
  }

  function etiquetaValida() {
    const valor = String(etiquetaInput.value || "").trim();
    return etiquetaCumplePatron(valor) ? valor : "";
  }

  function hayConsentimiento() {
    return Boolean(consentimientoCheck && consentimientoCheck.checked);
  }

  function hayConfirmacion() {
    return Boolean(confirmacionCheck && confirmacionCheck.checked);
  }

  function hayTrabajoSinGuardar() {
    return (
      estado.grabando ||
      Boolean((estado.blob || estado.logsSnapshot) && !estado.guardadaUuid)
    );
  }

  function formatearTramo() {
    return texto("developer.recorte_tramo", {
      inicio: formatearSegundos(estado.trimStartMs),
      fin: formatearSegundos(estado.trimEndMs),
      duracion: formatearSegundos(estado.durationMs),
    });
  }

  function actualizarControlesRecorte() {
    if (!recorte) return;
    const hayBlob = Boolean(estado.blob && estado.durationMs > 200);
    recorte.hidden = !hayBlob;
    const bloqueado = Boolean(
      estado.grabando || estado.enviando || estado.guardadaUuid,
    );
    if (recorteInicio && recorteFin) {
      const maximo = Math.max(0.1, estado.durationMs / 1000);
      recorteInicio.max = String(maximo);
      recorteFin.max = String(maximo);
      if (document.activeElement !== recorteInicio) {
        recorteInicio.value = String((estado.trimStartMs / 1000).toFixed(1));
      }
      if (document.activeElement !== recorteFin) {
        recorteFin.value = String((estado.trimEndMs / 1000).toFixed(1));
      }
      recorteInicio.disabled = bloqueado;
      recorteFin.disabled = bloqueado;
    }
    if (recorteInicioValor)
      recorteInicioValor.textContent = formatearSegundos(estado.trimStartMs);
    if (recorteFinValor)
      recorteFinValor.textContent = formatearSegundos(estado.trimEndMs);
    if (recorteEstado && hayBlob) recorteEstado.textContent = formatearTramo();
    if (botones.recorteReproducir)
      botones.recorteReproducir.disabled = bloqueado || !hayBlob;
    if (botones.recorteRestablecer)
      botones.recorteRestablecer.disabled = bloqueado || !hayBlob;
  }

  function actualizarBotones() {
    const conEtiqueta = Boolean(etiquetaValida());
    const consentimiento = hayConsentimiento();
    const confirmado = hayConfirmacion();
    const grabadora = typeof window.MediaRecorder !== "undefined";
    const guardada = Boolean(estado.guardadaUuid);
    const ocupado = flujoOcupado();
    if (botones.iniciar) {
      botones.iniciar.disabled = estado.camara || ocupado;
      botones.iniciar.hidden = estado.camara;
    }
    if (botones.detener) {
      botones.detener.hidden = !estado.camara;
      botones.detener.disabled = estado.grabando || ocupado;
    }
    if (botones.grabar) {
      botones.grabar.disabled =
        !estado.camara ||
        estado.grabando ||
        ocupado ||
        !grabadora ||
        !consentimiento;
    }
    if (botones.parar) botones.parar.disabled = !estado.grabando;
    if (botones.descartar) {
      botones.descartar.hidden = !estado.blob && !guardada;
      botones.descartar.disabled = estado.grabando || ocupado;
    }
    if (botones.guardar) {
      botones.guardar.disabled =
        estado.grabando ||
        ocupado ||
        !conEtiqueta ||
        !confirmado ||
        !consentimiento ||
        (!estado.blob && !estado.logsSnapshot) ||
        guardada;
    }
    if (botones.guardarEnviar) {
      botones.guardarEnviar.disabled =
        estado.grabando ||
        ocupado ||
        !conEtiqueta ||
        !confirmado ||
        !consentimiento ||
        (!estado.blob && !estado.logsSnapshot) ||
        guardada;
    }
    if (botones.enviar) {
      botones.enviar.disabled = ocupado;
      botones.enviar.hidden = !guardada;
    }
    if (botonElegirCarpeta) botonElegirCarpeta.disabled = ocupado;
    if (botones.soloLogs) {
      botones.soloLogs.hidden = !estado.sinGrabadora || !estado.camara;
      botones.soloLogs.disabled =
        ocupado || !conEtiqueta || !confirmado || !consentimiento || guardada;
    }
    if (sinGrabadoraEl) sinGrabadoraEl.hidden = !estado.sinGrabadora;
    if (etiquetaInput) etiquetaInput.disabled = guardada || ocupado;
    if (confirmacionCheck) confirmacionCheck.disabled = guardada || ocupado;
    if (notasInput) notasInput.disabled = guardada || ocupado;
    if (confianzaSelect) confianzaSelect.disabled = guardada || ocupado;
    actualizarControlesRecorte();
  }

  function fijarPreview(url, visible = true) {
    if (!previa) return;
    previa.src = url;
    previa.hidden = !visible;
    previa.load();
  }

  function limpiarListenerTramo() {
    if (!estado.listenerTramo) return;
    const { parar, limpiar } = estado.listenerTramo;
    if (previa) {
      previa.removeEventListener("timeupdate", parar);
      previa.removeEventListener("ended", limpiar);
      previa.removeEventListener("pause", limpiar);
    }
    estado.listenerTramo = null;
  }

  function liberarPreview() {
    limpiarListenerTramo();
    if (estado.previewUrl) {
      try {
        URL.revokeObjectURL(estado.previewUrl);
      } catch (err) {
        /* sin URL */
      }
    }
    estado.previewUrl = "";
    if (previa) {
      previa.pause();
      previa.removeAttribute("src");
      previa.load();
      previa.hidden = true;
    }
  }

  function reiniciarRevision() {
    clearInterval(estado.intervaloIndicador);
    estado.intervaloIndicador = null;
    limpiarListenerTramo();
    liberarPreview();
    estado.blob = null;
    estado.mime = "";
    estado.durationMs = 0;
    estado.trimStartMs = 0;
    estado.trimEndMs = 0;
    estado.logsSnapshot = null;
    estado.guardadaUuid = null;
    estado.capturaPendienteLocal = null;
    estado.bytesGrabados = 0;
    estado.sobreLimite = false;
    estado.grabacionIncompleta = false;
    estado.anchoPx = 0;
    estado.altoPx = 0;
    if (revision) revision.hidden = true;
    if (recorte) recorte.hidden = true;
    if (recorteEstado) recorteEstado.textContent = "";
    if (grabacionEl) {
      grabacionEl.hidden = true;
      grabacionEl.textContent = "";
    }
    actualizarBotones();
  }

  function elegirMime() {
    if (typeof window.MediaRecorder === "undefined") return "";
    const candidatos = [
      "video/webm;codecs=vp8",
      "video/webm;codecs=vp9",
      "video/webm",
      "video/mp4",
    ];
    for (const tipo of candidatos) {
      try {
        if (window.MediaRecorder.isTypeSupported(tipo)) return tipo;
      } catch (err) {
        /* sigue con el siguiente */
      }
    }
    return "";
  }

  function crearDetector() {
    if (typeof window.BarcodeDetector !== "function")
      return Promise.resolve(null);
    const util = window.EscaneoBarras && window.EscaneoBarras.utilidades;
    const formatos =
      util && Array.isArray(util.formatosBarras)
        ? util.formatosBarras.slice()
        : [];
    return window.BarcodeDetector.getSupportedFormats()
      .then((soportados) => {
        const filtrados = formatos.filter((formato) =>
          soportados.includes(formato),
        );
        return filtrados.length
          ? new window.BarcodeDetector({ formats: filtrados })
          : null;
      })
      .catch(() => null);
  }

  function mostrarLectura(valor) {
    if (!lecturaEl) return;
    const esperada = etiquetaValida();
    if (!esperada) {
      lecturaEl.textContent = texto("developer.lectura_sin_etiqueta", {
        texto: valor,
      });
      return;
    }
    if (valor === esperada) {
      lecturaEl.textContent = texto("developer.lectura_esperada", {
        texto: valor,
      });
    } else {
      lecturaEl.textContent = texto("developer.lectura_distinta", {
        texto: valor,
        esperada,
      });
    }
  }

  function programarTick() {
    clearTimeout(estado.bucle);
    if (!estado.camara) return;
    estado.bucle = setTimeout(async () => {
      if (!estado.camara || !estado.reader) return;
      if (!estado.detectando) {
        estado.detectando = true;
        try {
          const resultado = await estado.reader.detectar();
          if (estado.camara && resultado && resultado.valor)
            mostrarLectura(resultado.valor);
        } catch (err) {
          console.debug("lector developer:", err);
        } finally {
          estado.detectando = false;
        }
      }
      programarTick();
    }, INTERVALO_LECTURA_MS);
  }

  const CLAVE_CAMARA_ID = "vie_camara_id";

  // Fallbacks mínimos, alineados con camara_dispositivo.js, por si el script
  // compartido no cargó desde caché de assets (mismo patrón de porteria.js).
  function leerCamaraGuardadaDev() {
    const modulo = window.CamaraDispositivo;
    if (modulo && typeof modulo.leerCamaraGuardada === "function") {
      return modulo.leerCamaraGuardada();
    }
    try {
      return localStorage.getItem(CLAVE_CAMARA_ID) || "";
    } catch (err) {
      console.error("leer preferencia de cámara:", err);
      return "";
    }
  }

  function restriccionesCamaraDev(base, automatica, idCamara) {
    const modulo = window.CamaraDispositivo;
    if (modulo && typeof modulo.restriccionesVideoCamara === "function") {
      return modulo.restriccionesVideoCamara(base, automatica, idCamara);
    }
    if (automatica || !idCamara)
      return { ...base, facingMode: { ideal: "environment" } };
    return { ...base, deviceId: { exact: String(idCamara) } };
  }

  function esCamaraNoDisponibleDev(err) {
    const modulo = window.CamaraDispositivo;
    if (modulo && typeof modulo.esErrorCamaraNoDisponible === "function") {
      return Boolean(modulo.esErrorCamaraNoDisponible(err));
    }
    const nombre = err && err.name ? String(err.name) : "";
    return nombre === "OverconstrainedError" || nombre === "NotFoundError";
  }

  function leerInfoCamara(stream) {
    const pista =
      stream && typeof stream.getVideoTracks === "function"
        ? stream.getVideoTracks()[0]
        : null;
    if (!pista) return null;
    const ajustes =
      typeof pista.getSettings === "function" ? pista.getSettings() || {} : {};
    let capacidadesCrudas = {};
    if (typeof pista.getCapabilities === "function") {
      try {
        capacidadesCrudas = pista.getCapabilities() || {};
      } catch (err) {
        console.debug("capacidades de cámara:", err);
      }
    }
    const rango = (valor) => {
      if (!valor || typeof valor !== "object") return null;
      const minimo = Number(valor.min);
      const maximo = Number(valor.max);
      if (!Number.isFinite(minimo) || !Number.isFinite(maximo)) return null;
      return { min: Math.max(0, minimo), max: Math.max(0, maximo) };
    };
    const lista = (valor, maximo) =>
      Array.isArray(valor)
        ? valor
            .slice(0, maximo)
            .map((item) => String(item))
            .filter(Boolean)
        : [];
    const capacidades = {};
    const rangos = {
      ancho: "width",
      alto: "height",
      fps: "frameRate",
      zoom: "zoom",
    };
    for (const [clave, origen] of Object.entries(rangos)) {
      const valor = rango(capacidadesCrudas[origen]);
      if (valor) capacidades[clave] = valor;
    }
    const listas = {
      facing_modes: ["facingMode", 8],
      enfoque: ["focusMode", 8],
      exposicion: ["exposureMode", 8],
      balance_blancos: ["whiteBalanceMode", 8],
    };
    for (const [clave, [origen, maximo]] of Object.entries(listas)) {
      const valor = lista(capacidadesCrudas[origen], maximo);
      if (valor.length) capacidades[clave] = valor;
    }
    const aNumero = (valor) => {
      const numero = Number(valor);
      return Number.isFinite(numero) && numero > 0 ? numero : 0;
    };
    const ancho = aNumero(ajustes.width) || video.videoWidth || 0;
    const alto = aNumero(ajustes.height) || video.videoHeight || 0;
    const fps = aNumero(ajustes.frameRate);
    const relacion = aNumero(ajustes.aspectRatio);
    return {
      device_id: String(ajustes.deviceId || pista.id || "").slice(0, 128),
      etiqueta: String(pista.label || "").slice(0, 120),
      facing_mode: String(ajustes.facingMode || "").slice(0, 24),
      ancho_px: Math.round(ancho),
      alto_px: Math.round(alto),
      fps: Math.round(fps * 100) / 100,
      relacion_aspecto: Math.round(relacion * 1000) / 1000,
      capacidades,
    };
  }

  async function iniciarCamara() {
    limpiarAvisos();
    if (!hayConsentimiento()) {
      mostrarError("developer.consentimiento_requerido");
      return;
    }
    if (estado.camara) return;
    if (
      !navigator.mediaDevices ||
      typeof navigator.mediaDevices.getUserMedia !== "function"
    ) {
      mostrarError("developer.camara_no_disponible");
      return;
    }
    if (
      !window.EscaneoBarras ||
      typeof window.EscaneoBarras.crearLector !== "function"
    ) {
      mostrarError("developer.lector_no_disponible");
      return;
    }
    // Primer intento antes de pedir la cámara y reevaluación tras obtener el
    // permiso/stream con el estado real de la API y del documento en ese
    // momento; así una API que aparece, cambia o queda lista durante la espera
    // se reintenta una sola vez de forma determinista.
    reintentarForzarAlUsarCamara();
    mostrarEstado("developer.estado_abriendo_camara");
    actualizarBotones();
    try {
      estado.camaraInfo = null;
      const base = { width: { ideal: 640 }, height: { ideal: 480 } };
      const camaraGuardada = leerCamaraGuardadaDev();
      const pedirCamara = (automatica, id) =>
        navigator.mediaDevices.getUserMedia({
          video: restriccionesCamaraDev(base, automatica, id),
          audio: false,
        });
      let stream;
      try {
        stream = await pedirCamara(false, camaraGuardada);
      } catch (err) {
        if (!camaraGuardada || !esCamaraNoDisponibleDev(err)) throw err;
        stream = await pedirCamara(true, "");
      }
      // Reevaluación determinista tras el await: si la API aparece, cambia o
      // queda lista durante la espera se reintenta; si sigue ausente, se
      // conserva/completa la espera sin duplicar listeners.
      reintentarForzarAlUsarCamara();
      estado.stream = stream;
      video.srcObject = stream;
      videoWrap.hidden = false;
      await video.play();
      estado.camaraInfo = leerInfoCamara(stream);
      estado.detector = await crearDetector();
      estado.reader = window.EscaneoBarras.crearLector({
        video,
        detector: estado.detector,
        validarTexto: (valor) => etiquetaCumplePatron(valor),
      });
      estado.camara = true;
      estado.sinGrabadora = !elegirMime();
      if (
        window.RegistroIA &&
        typeof window.RegistroIA.iniciar === "function"
      ) {
        window.RegistroIA.iniciar();
      }
      prepararPanelLogs();
      programarTick();
      mostrarEstado(
        estado.sinGrabadora
          ? "developer.estado_sin_grabadora"
          : "developer.estado_camara_lista",
      );
      if (
        window.RestauracionBarras &&
        typeof window.RestauracionBarras.cargarModelos === "function"
      ) {
        window.RestauracionBarras.cargarModelos().catch((err) => {
          console.warn("modelos de restauración:", err);
        });
      }
      actualizarBotones();
    } catch (err) {
      console.error("cámara developer:", err);
      detenerStream();
      mostrarError("developer.camara_error");
      actualizarBotones();
    }
  }

  function detenerStream() {
    if (estado.stream && typeof estado.stream.getTracks === "function") {
      for (const track of estado.stream.getTracks()) {
        try {
          track.stop();
        } catch (err) {
          /* pista ya cerrada */
        }
      }
    }
    estado.stream = null;
    video.srcObject = null;
    videoWrap.hidden = true;
  }

  function detenerCamara() {
    if (estado.grabando) return;
    clearTimeout(estado.bucle);
    estado.bucle = null;
    clearInterval(estado.intervaloIndicador);
    estado.intervaloIndicador = null;
    estado.camara = false;
    if (estado.reader && typeof estado.reader.liberar === "function") {
      try {
        estado.reader.liberar();
      } catch (err) {
        console.debug("liberar lector:", err);
      }
    }
    estado.reader = null;
    detenerStream();
    if (window.RegistroIA && typeof window.RegistroIA.detener === "function") {
      window.RegistroIA.detener();
    }
    mostrarEstado(
      estado.blob ? "developer.estado_revision" : "developer.estado_detenida",
    );
    actualizarBotones();
  }

  function prepararPanelLogs() {
    if (!logsWrap || !logsLista) return;
    logsWrap.hidden = false;
    logsLista.replaceChildren();
    if (logsVacio) logsVacio.hidden = false;
    if (logsContador) logsContador.textContent = "0";
  }

  function resumenEvento(evento) {
    if (!evento || typeof evento !== "object") return "";
    const tipo = String(evento.tipo || "evento");
    const t = Number.isFinite(evento.t) ? Math.round(evento.t) + " ms" : "";
    if (tipo === "restauracion") {
      const cands = Array.isArray(evento.candidatos)
        ? evento.candidatos
            .map((c) => c.texto)
            .filter(Boolean)
            .slice(0, 2)
            .join(", ")
        : "";
      return [
        t,
        tipo,
        `perfiles=${evento.perfiles || 0}`,
        `ok=${evento.ok ? "sí" : "no"}`,
        cands ? `candidatos=${cands}` : "",
        evento.error ? `error=${evento.error}` : "",
      ]
        .filter(Boolean)
        .join(" · ");
    }
    if (tipo === "lectura") {
      return [
        t,
        tipo,
        evento.origen || "",
        evento.texto || "",
        Number.isFinite(evento.calidad)
          ? `calidad=${formatearNumero(evento.calidad, 3)}`
          : "",
      ]
        .filter(Boolean)
        .join(" · ");
    }
    if (tipo === "modelos_cargados") {
      return [
        t,
        tipo,
        evento.backend || "",
        Number.isFinite(evento.workers) ? `workers=${evento.workers}` : "",
      ]
        .filter(Boolean)
        .join(" · ");
    }
    if (tipo === "modelo_error") {
      return [t, tipo, evento.error || ""].filter(Boolean).join(" · ");
    }
    return [t, tipo].filter(Boolean).join(" · ");
  }

  function agregarLog(evento) {
    if (
      !logsLista ||
      !evento ||
      evento.tipo === "sesion_iniciada" ||
      evento.tipo === "sesion_limpiada" ||
      evento.tipo === "sesion_detenida"
    )
      return;
    if (logsVacio) logsVacio.hidden = true;
    const item = document.createElement("li");
    item.textContent = resumenEvento(evento);
    logsLista.appendChild(item);
    while (logsLista.children.length > MAX_LOGS_VISIBLES)
      logsLista.removeChild(logsLista.firstElementChild);
    logsLista.scrollTop = logsLista.scrollHeight;
    if (logsContador)
      logsContador.textContent = String(logsLista.children.length);
  }

  function actualizarIndicadorGrabacion() {
    if (!grabacionEl || !estado.grabando) return;
    const transcurrido = Date.now() - estado.inicioGrabacion;
    grabacionEl.textContent = texto("developer.grabando_estado", {
      segundos: formatearNumero(transcurrido / 1000, 1),
      mb: formatearNumero(estado.bytesGrabados / (1024 * 1024), 2),
    });
  }

  function iniciarGrabacion() {
    limpiarAvisos();
    if (flujoOcupado()) return;
    if (!hayConsentimiento()) {
      mostrarError("developer.consentimiento_requerido");
      return;
    }
    if (!estado.camara || !estado.stream) {
      mostrarError("developer.camara_no_lista");
      return;
    }
    const mime = elegirMime();
    if (!mime) {
      mostrarError("developer.sin_grabadora");
      return;
    }
    if (
      (estado.blob || estado.logsSnapshot) &&
      !estado.guardadaUuid &&
      !confirm(texto("developer.confirmar_reemplazar"))
    )
      return;
    let recorder;
    try {
      recorder = new window.MediaRecorder(estado.stream, {
        mimeType: mime,
        videoBitsPerSecond: 700000,
      });
    } catch (err) {
      console.error("MediaRecorder:", err);
      mostrarError("developer.sin_grabadora");
      return;
    }
    if (estado.blob || estado.logsSnapshot) {
      estado.guardadaUuid = null;
      reiniciarRevision();
    }
    prepararPanelLogs();
    estado.chunks = [];
    estado.bytesGrabados = 0;
    estado.sobreLimite = false;
    estado.grabacionIncompleta = false;
    estado.finalizandoGrabacion = false;
    estado.anchoPx = video.videoWidth || 0;
    estado.altoPx = video.videoHeight || 0;
    estado.mime = mime;
    estado.inicioGrabacion = Date.now();
    estado.durationMs = 0;
    estado.sesionEventosDesde = window.RegistroIA
      ? window.RegistroIA.cantidad()
      : 0;
    estado.recorder = recorder;
    recorder.ondataavailable = (evento) => {
      if (!evento.data || !evento.data.size) return;
      estado.chunks.push(evento.data);
      estado.bytesGrabados += evento.data.size;
      if (estado.bytesGrabados > MAX_VIDEO_BYTES) {
        estado.sobreLimite = true;
        estado.chunks = [];
        detenerGrabacion();
        return;
      }
      actualizarIndicadorGrabacion();
    };
    recorder.onerror = (evento) => {
      console.error("MediaRecorder error:", evento && evento.error);
      estado.grabacionIncompleta = true;
      mostrarError("developer.grabacion_incompleta");
      finalizarGrabacion();
    };
    recorder.onstop = finalizarGrabacion;
    try {
      recorder.start(1000);
    } catch (err) {
      console.error("iniciar grabación:", err);
      mostrarError("developer.grabacion_error");
      estado.recorder = null;
      return;
    }
    estado.grabando = true;
    if (grabacionEl) {
      grabacionEl.hidden = false;
      actualizarIndicadorGrabacion();
    }
    mostrarEstado("developer.estado_grabando");
    estado.intervaloIndicador = setInterval(() => {
      actualizarIndicadorGrabacion();
      if (
        estado.grabando &&
        Date.now() - estado.inicioGrabacion >= MAX_DURACION_MS
      ) {
        mostrarError("developer.limite_duracion");
        detenerGrabacion();
      }
    }, 250);
    actualizarBotones();
  }

  function detenerGrabacion() {
    if (!estado.grabando || !estado.recorder || estado.finalizandoGrabacion)
      return;
    try {
      estado.recorder.stop();
    } catch (err) {
      console.error("detener grabación:", err);
      finalizarGrabacion();
    }
  }

  function finalizarGrabacion() {
    if (estado.finalizandoGrabacion) return;
    if (!estado.grabando && !estado.recorder) return;
    estado.finalizandoGrabacion = true;
    const recorder = estado.recorder;
    estado.recorder = null;
    estado.grabando = false;
    clearInterval(estado.intervaloIndicador);
    estado.intervaloIndicador = null;
    estado.durationMs = Math.min(
      MAX_DURACION_MS,
      Math.max(0, Date.now() - estado.inicioGrabacion),
    );
    estado.inicioGrabacion = 0;
    estado.anchoPx = video.videoWidth || estado.anchoPx;
    estado.altoPx = video.videoHeight || estado.altoPx;
    if (estado.sobreLimite) {
      estado.chunks = [];
      estado.bytesGrabados = 0;
      reiniciarRevision();
      mostrarError("developer.limite_tamano");
      mostrarEstado("developer.estado_error");
      estado.finalizandoGrabacion = false;
      return;
    }
    const mimeBase = (
      recorder && recorder.mimeType
        ? recorder.mimeType
        : estado.mime || "video/webm"
    ).split(";")[0];
    const blob = new Blob(estado.chunks, { type: mimeBase });
    estado.chunks = [];
    estado.bytesGrabados = 0;
    if (estado.grabacionIncompleta) {
      reiniciarRevision();
      mostrarError("developer.grabacion_incompleta");
      estado.finalizandoGrabacion = false;
      return;
    }
    if (!blob.size) {
      mostrarError("developer.grabacion_vacia");
      reiniciarRevision();
      estado.finalizandoGrabacion = false;
      return;
    }
    estado.blob = blob;
    estado.mime = mimeBase;
    estado.trimStartMs = 0;
    estado.trimEndMs = estado.durationMs;
    estado.logsSnapshot =
      window.RegistroIA && typeof window.RegistroIA.exportar === "function"
        ? window.RegistroIA.exportar(estado.sesionEventosDesde)
        : {
            schema_version: "1.0",
            session_id: "",
            started_at: null,
            ended_at: new Date().toISOString(),
            truncado: false,
            total: 0,
            eventos: [],
          };
    if (estado.previewUrl) {
      try {
        URL.revokeObjectURL(estado.previewUrl);
      } catch (err) {
        /* sin URL */
      }
    }
    estado.previewUrl = URL.createObjectURL(blob);
    fijarPreview(estado.previewUrl, true);
    if (grabacionEl) {
      grabacionEl.textContent = texto("developer.grabacion_lista", {
        segundos: formatearNumero(estado.durationMs / 1000, 1),
        mb: formatearNumero(blob.size / (1024 * 1024), 2),
      });
      grabacionEl.hidden = false;
    }
    if (revision) revision.hidden = false;
    if (recorteEstado) recorteEstado.textContent = formatearTramo();
    estado.guardadaUuid = null;
    estado.finalizandoGrabacion = false;
    mostrarEstado("developer.estado_revision");
    actualizarBotones();
  }

  function leerRecorteSliders() {
    if (!recorteInicio || !recorteFin) return;
    let inicio = Math.max(
      0,
      Math.min(
        estado.durationMs,
        Math.round(Number(recorteInicio.value) * 1000),
      ),
    );
    let fin = Math.max(
      0,
      Math.min(estado.durationMs, Math.round(Number(recorteFin.value) * 1000)),
    );
    if (fin < 100) {
      inicio = 0;
      fin = Math.min(estado.durationMs, 100);
    }
    if (inicio > fin - 100) {
      if (document.activeElement === recorteInicio) {
        inicio = Math.max(0, fin - 100);
        recorteInicio.value = String((inicio / 1000).toFixed(1));
      } else {
        fin = Math.min(estado.durationMs, inicio + 100);
        recorteFin.value = String((fin / 1000).toFixed(1));
      }
    }
    inicio = Math.max(0, Math.min(inicio, estado.durationMs));
    fin = Math.max(0, Math.min(fin, estado.durationMs));
    if (inicio >= fin) inicio = Math.max(0, fin - 100);
    estado.trimStartMs = inicio;
    estado.trimEndMs = fin;
    if (recorteInicioValor)
      recorteInicioValor.textContent = formatearSegundos(inicio);
    if (recorteFinValor) recorteFinValor.textContent = formatearSegundos(fin);
    if (recorteEstado) recorteEstado.textContent = formatearTramo();
  }

  function restablecerTramo() {
    if (!estado.blob) return;
    limpiarListenerTramo();
    estado.trimStartMs = 0;
    estado.trimEndMs = estado.durationMs;
    if (recorteInicio) recorteInicio.value = "0";
    if (recorteFin) recorteFin.value = (estado.durationMs / 1000).toFixed(1);
    if (recorteInicioValor)
      recorteInicioValor.textContent = formatearSegundos(0);
    if (recorteFinValor)
      recorteFinValor.textContent = formatearSegundos(estado.durationMs);
    if (recorteEstado) recorteEstado.textContent = formatearTramo();
    if (previa) {
      try {
        previa.currentTime = 0;
      } catch (err) {
        /* sin búsqueda */
      }
    }
  }

  function reproducirTramo() {
    if (!previa || !estado.blob) return;
    if (!Number.isFinite(previa.duration) || previa.duration <= 0) {
      previa.addEventListener("loadedmetadata", () => reproducirTramo(), {
        once: true,
      });
      try {
        previa.load();
      } catch (err) {
        /* sin recarga */
      }
      return;
    }
    limpiarListenerTramo();
    const inicio = estado.trimStartMs;
    let fin = Math.max(inicio + 100, estado.trimEndMs);
    fin = Math.min(fin, Math.round(previa.duration * 1000));
    if (fin <= inicio + 100) fin = inicio + 100;
    try {
      previa.currentTime = Math.max(0, inicio / 1000);
    } catch (err) {
      /* sin búsqueda: reproduce desde el inicio */
    }
    const limpiar = () => limpiarListenerTramo();
    const parar = () => {
      if (previa.currentTime * 1000 >= fin || previa.ended) {
        previa.pause();
        limpiarListenerTramo();
      }
    };
    estado.listenerTramo = { parar, limpiar };
    previa.addEventListener("timeupdate", parar);
    previa.addEventListener("ended", limpiar);
    previa.addEventListener("pause", limpiar);
    previa.play().catch((err) => console.debug("reproducir tramo:", err));
  }

  function datosMetadata(incluirVideo = true) {
    const info =
      window.RestauracionBarras &&
      typeof window.RestauracionBarras.informacionAceleracion === "function"
        ? window.RestauracionBarras.informacionAceleracion()
        : {};
    let modelos = [];
    const eventos =
      estado.logsSnapshot && Array.isArray(estado.logsSnapshot.eventos)
        ? estado.logsSnapshot.eventos
        : [];
    for (let i = eventos.length - 1; i >= 0; i -= 1) {
      if (
        eventos[i] &&
        eventos[i].tipo === "modelos_cargados" &&
        Array.isArray(eventos[i].modelos)
      ) {
        modelos = eventos[i].modelos;
        break;
      }
    }
    return {
      session_id: estado.logsSnapshot
        ? estado.logsSnapshot.session_id || ""
        : "",
      backend: info.backend || "",
      modelos,
      umbrales: window.RestauracionBarras
        ? window.RestauracionBarras.umbralesResiduo || {}
        : {},
      ancho: estado.anchoPx || video.videoWidth || 0,
      alto: estado.altoPx || video.videoHeight || 0,
      recorte:
        incluirVideo &&
        estado.blob &&
        estado.durationMs > 0 &&
        estado.trimEndMs > estado.trimStartMs
          ? {
              inicio_ms: estado.trimStartMs,
              fin_ms: estado.trimEndMs,
              origen: "humano_seleccion",
              aplicado: false,
              conserva_original: true,
            }
          : null,
      camara: estado.camaraInfo || null,
    };
  }

  function asegurarLogsSnapshot() {
    if (
      !estado.logsSnapshot &&
      window.RegistroIA &&
      typeof window.RegistroIA.exportar === "function"
    ) {
      estado.logsSnapshot = window.RegistroIA.exportar(
        estado.sesionEventosDesde,
      );
    }
    return (
      estado.logsSnapshot || {
        schema_version: "1.0",
        session_id: "",
        started_at: null,
        ended_at: new Date().toISOString(),
        truncado: false,
        total: 0,
        eventos: [],
      }
    );
  }

  async function guardarCaptura(enviarDespues, incluirVideo = true) {
    limpiarAvisos();
    if (estado.grabando) {
      mostrarError("developer.camara_no_lista");
      return;
    }
    if (flujoOcupado()) return;
    const etiqueta = etiquetaValida();
    if (!etiqueta) {
      mostrarError("developer.etiqueta_invalida");
      return;
    }
    if (!hayConsentimiento()) {
      mostrarError("developer.consentimiento_requerido");
      return;
    }
    if (!hayConfirmacion()) {
      mostrarError("developer.confirmacion_requerida");
      return;
    }
    const conVideo = Boolean(incluirVideo && estado.blob);
    const snapshot = asegurarLogsSnapshot();
    const eventosSnapshot =
      snapshot && Array.isArray(snapshot.eventos) ? snapshot.eventos.length : 0;
    if (!conVideo && eventosSnapshot === 0) {
      mostrarError("developer.nada_para_guardar");
      return;
    }
    estado.guardando = true;
    estado.enviando = true;
    actualizarBotones();
    mostrarEstado("developer.estado_guardando");
    let uuidParaEnviar = null;
    try {
      // La carpeta local se resuelve dentro del gesto del botón, antes de la red.
      if (soportaCarpetaLocal && !(await carpetaListaParaGuardar())) {
        mostrarEstado(
          estado.blob
            ? "developer.estado_revision"
            : "developer.estado_detenida",
        );
        return;
      }
      const pendiente = estado.capturaPendienteLocal;
      const blobPendiente = conVideo ? estado.blob : null;
      const reutilizarPendiente = Boolean(
        pendiente &&
        pendiente.captura &&
        pendiente.captura.label === etiqueta &&
        Boolean(pendiente.conVideo) === conVideo &&
        pendiente.blob === blobPendiente,
      );
      let captura;
      let sidecar = null;
      if (reutilizarPendiente) {
        captura = pendiente.captura;
        sidecar = pendiente.sidecar || null;
      } else {
        estado.capturaPendienteLocal = null;
        let videoSha = "";
        if (conVideo) {
          try {
            videoSha = await sha256Hex(estado.blob);
          } catch (err) {
            console.error("hash local del video:", err);
            videoSha = "";
          }
          if (!videoSha) {
            mostrarError("developer.hash_error");
            mostrarEstado("developer.estado_error");
            return;
          }
        }
        const form = new FormData();
        form.append("label", etiqueta);
        form.append("consentimiento", "1");
        form.append("confirmacion_etiqueta", "1");
        form.append(
          "notas_etiqueta",
          String(notasInput ? notasInput.value || "" : "").trim(),
        );
        form.append(
          "confianza_etiqueta",
          String(confianzaSelect ? confianzaSelect.value || "" : ""),
        );
        form.append("duracion_ms", String(conVideo ? estado.durationMs : 0));
        form.append("metadata", JSON.stringify(datosMetadata(conVideo)));
        form.append("logs", JSON.stringify(snapshot.eventos || []));
        form.append("video_sha256", videoSha);
        form.append(
          "video_mime",
          conVideo
            ? String(estado.mime || "video/webm")
                .split(";")[0]
                .trim()
            : "",
        );
        form.append("video_size", conVideo ? String(estado.blob.size) : "");
        const respuesta = await fetch("/api/developer/capturas", {
          method: "POST",
          body: form,
        });
        const datos = await respuesta.json().catch(() => ({}));
        if (!respuesta.ok) {
          mostrarError(detalleError(datos), true);
          mostrarEstado("developer.estado_error");
          return;
        }
        captura = datos.captura || {};
        if (!captura.uuid) {
          mostrarError("developer.error_generico");
          mostrarEstado("developer.estado_error");
          return;
        }
        sidecar = datos.sidecar || null;
        // Si falla la persistencia local, el siguiente Guardar reintenta solo
        // esta parte con el mismo UUID y sin volver a crear la captura.
        estado.capturaPendienteLocal = {
          captura,
          sidecar,
          conVideo,
          blob: blobPendiente,
        };
      }
      const guardadoLocal = await persistirCapturaLocal(
        captura,
        conVideo ? estado.blob : null,
        sidecar,
        conVideo,
      );
      if (!guardadoLocal) {
        mostrarError("developer.local_error");
        mostrarEstado("developer.estado_error");
        return;
      }
      estado.capturaPendienteLocal = null;
      estado.guardadaUuid = captura.uuid;
      agregarFilaCaptura(captura);
      revisarVideosLocales().catch((err) =>
        console.debug("revisar videos locales:", err),
      );
      if (!soportaCarpetaLocal && conVideo) {
        mostrarAviso("developer.video_descargado_aviso");
      } else {
        mostrarAviso("developer.guardado_ok");
      }
      mostrarEstado("developer.estado_guardada");
      if (enviarDespues) uuidParaEnviar = estado.guardadaUuid;
    } catch (err) {
      console.error("guardar captura:", err);
      mostrarError("developer.error_red");
      mostrarEstado("developer.estado_error");
    } finally {
      estado.guardando = false;
      estado.enviando = Boolean(uuidParaEnviar) || enviosEnCurso.size > 0;
      actualizarBotones();
    }
    if (uuidParaEnviar) await enviarCaptura(uuidParaEnviar, true);
  }

  async function guardarSoloLogs() {
    const snapshot = asegurarLogsSnapshot();
    if (!snapshot) {
      mostrarError("developer.nada_para_guardar");
      return;
    }
    estado.logsSnapshot = snapshot;
    await guardarCaptura(false, false);
  }

  function vaciarTablaSiVacia() {
    if (!cuerpoCapturas) return;
    const hay = cuerpoCapturas.children.length > 0;
    if (vacioCapturas) vacioCapturas.hidden = hay;
    if (tablaCapturas) tablaCapturas.hidden = !hay;
  }

  function filaDeCaptura(uuid) {
    if (!cuerpoCapturas || !uuid) return null;
    return (
      Array.from(cuerpoCapturas.rows).find(
        (fila) => fila.dataset.captura === uuid,
      ) || null
    );
  }

  function textoEstadoEtiqueta(valor) {
    return texto(
      CLAVES_ETIQUETA[valor] || CLAVES_ETIQUETA.pendiente_confirmacion,
    );
  }

  function textoEstadoEnvio(valor) {
    return texto(CLAVES_ENVIO[valor] || CLAVES_ENVIO.no_enviado);
  }

  function estadoIngestaDe(captura) {
    if (
      !captura ||
      captura.ingestado_at === null ||
      captura.ingestado_at === undefined
    )
      return "pendiente";
    if (captura.ingested_from === "manual") return "manual";
    return captura.ingested_from === "app" ? "subida" : "pendiente";
  }

  function textoEstadoIngesta(estado) {
    return texto(CLAVES_INGESTA[estado] || CLAVES_INGESTA.pendiente);
  }

  function agregarFilaCaptura(captura) {
    if (!captura || !captura.uuid || !cuerpoCapturas) return;
    const existente = filaDeCaptura(captura.uuid);
    if (existente) {
      actualizarFilaCaptura(existente, captura);
      return;
    }
    const fila = document.createElement("tr");
    fila.dataset.captura = captura.uuid;
    fila.dataset.tieneVideo = captura.has_video ? "1" : "0";
    fila.dataset.emailStatus = captura.email_status || "no_enviado";
    const celdas = [];
    const etiqueta = document.createElement("td");
    etiqueta.appendChild(document.createTextNode(captura.label || ""));
    etiqueta.appendChild(document.createElement("br"));
    const chipEtiqueta = document.createElement("span");
    chipEtiqueta.className = "chip";
    chipEtiqueta.dataset.estadoEtiqueta =
      captura.label_status || "pendiente_confirmacion";
    chipEtiqueta.textContent = textoEstadoEtiqueta(captura.label_status);
    etiqueta.appendChild(chipEtiqueta);
    celdas.push(etiqueta);
    const fecha = document.createElement("td");
    fecha.textContent = captura.created_at
      ? captura.created_at.replace("T", " ").slice(0, 16) + " UTC"
      : "—";
    celdas.push(fecha);
    const duracion = document.createElement("td");
    duracion.textContent =
      formatearNumero((Number(captura.duration_ms) || 0) / 1000, 1) + " s";
    celdas.push(duracion);
    const tamano = document.createElement("td");
    tamano.textContent = formatearTamano(captura.video_size);
    celdas.push(tamano);
    const estadoEnvio = document.createElement("td");
    const chipEnvio = document.createElement("span");
    chipEnvio.className = "chip";
    chipEnvio.dataset.estadoEnvio = captura.email_status || "no_enviado";
    chipEnvio.textContent = textoEstadoEnvio(captura.email_status);
    estadoEnvio.appendChild(chipEnvio);
    celdas.push(estadoEnvio);
    const ingestaEstado = estadoIngestaDe(captura);
    const estadoIngesta = document.createElement("td");
    const chipIngesta = document.createElement("span");
    chipIngesta.className = "chip";
    chipIngesta.dataset.estadoIngesta = ingestaEstado;
    chipIngesta.textContent = textoEstadoIngesta(ingestaEstado);
    estadoIngesta.appendChild(chipIngesta);
    celdas.push(estadoIngesta);
    const acciones = document.createElement("td");
    acciones.className = "developer-acciones";
    const enlaceJson = document.createElement("a");
    enlaceJson.className = "small";
    enlaceJson.href =
      "/api/developer/capturas/" + encodeURIComponent(captura.uuid) + "/json";
    enlaceJson.textContent = texto("developer.descargar_json");
    acciones.appendChild(enlaceJson);
    if (
      captura.email_status !== "enviado" &&
      captura.email_status !== "enviando"
    ) {
      const boton = document.createElement("button");
      boton.type = "button";
      boton.className = "small";
      boton.dataset.enviarCaptura = captura.uuid;
      boton.textContent = texto("developer.reenviar");
      acciones.appendChild(boton);
    }
    celdas.push(acciones);
    for (const celda of celdas) fila.appendChild(celda);
    cuerpoCapturas.insertBefore(fila, cuerpoCapturas.firstChild);
    vaciarTablaSiVacia();
  }

  function actualizarFilaCaptura(fila, captura) {
    if (!fila || !captura) return;
    fila.dataset.emailStatus = captura.email_status || "no_enviado";
    if (captura.has_video !== undefined) {
      fila.dataset.tieneVideo = captura.has_video ? "1" : "0";
    }
    const chipEtiqueta = fila.querySelector("[data-estado-etiqueta]");
    if (chipEtiqueta) {
      chipEtiqueta.dataset.estadoEtiqueta =
        captura.label_status || "pendiente_confirmacion";
      chipEtiqueta.textContent = textoEstadoEtiqueta(captura.label_status);
    }
    const chipEnvio = fila.querySelector("[data-estado-envio]");
    if (chipEnvio) {
      chipEnvio.dataset.estadoEnvio = captura.email_status || "no_enviado";
      chipEnvio.textContent = textoEstadoEnvio(captura.email_status);
    }
    const chipIngesta = fila.querySelector("[data-estado-ingesta]");
    if (chipIngesta) {
      const ingestaEstado = estadoIngestaDe(captura);
      chipIngesta.dataset.estadoIngesta = ingestaEstado;
      chipIngesta.textContent = textoEstadoIngesta(ingestaEstado);
    }
    const etiquetaCelda = fila.querySelector("td");
    if (etiquetaCelda && etiquetaCelda.firstChild && captura.label) {
      etiquetaCelda.firstChild.textContent = captura.label;
    }
    const acciones = fila.querySelector(".developer-acciones");
    const boton = acciones
      ? acciones.querySelector("[data-enviar-captura]")
      : null;
    if (captura.email_status === "enviado" && boton) boton.remove();
  }

  function actualizarEstadoEnvioFila(uuid, estadoEnvio) {
    const fila = filaDeCaptura(uuid);
    if (!fila) return;
    const chip = fila.querySelector("[data-estado-envio]");
    if (chip) {
      chip.dataset.estadoEnvio = estadoEnvio;
      chip.textContent = textoEstadoEnvio(estadoEnvio);
    }
    if (estadoEnvio === "enviado") {
      const boton = fila.querySelector("[data-enviar-captura]");
      if (boton) boton.remove();
    }
  }

  async function enviarCaptura(uuid, desdeGuardado = false) {
    if (!uuid || enviosEnCurso.has(uuid)) return;
    if (!desdeGuardado && flujoOcupado()) return;
    enviosEnCurso.add(uuid);
    limpiarAvisos();
    estado.enviando = true;
    actualizarBotones();
    mostrarEstado("developer.estado_enviando");
    actualizarEstadoEnvioFila(uuid, "enviando");
    try {
      const filaOrigen = filaDeCaptura(uuid);
      const necesitaVideo = Boolean(
        filaOrigen && filaOrigen.dataset.tieneVideo === "1",
      );
      let cuerpo = null;
      const cabeceras = {};
      if (necesitaVideo) {
        let blob = null;
        try {
          blob = await leerAlmacenLocal(claveVideoLocal(uuid));
        } catch (err) {
          console.debug("leer video local:", err);
        }
        if (!(blob instanceof Blob)) {
          actualizarEstadoEnvioFila(uuid, "error");
          mostrarError("developer.video_local_faltante");
          mostrarEstado("developer.estado_error_envio");
          return;
        }
        if (blob.size > MAX_VIDEO_BYTES) {
          actualizarEstadoEnvioFila(uuid, "error");
          try {
            await borrarAlmacenLocal(claveVideoLocal(uuid));
          } catch (err) {
            console.debug("borrar video sobredimensionado:", err);
          }
          mostrarError(
            texto("error.api.developer_video_grande", {
              max: Math.round(MAX_VIDEO_BYTES / (1024 * 1024)),
            }),
            true,
          );
          mostrarEstado("developer.estado_error_envio");
          return;
        }
        cuerpo = blob;
        cabeceras["Content-Type"] =
          String(blob.type || "video/webm")
            .split(";")[0]
            .trim()
            .toLowerCase() || "video/webm";
      }
      const respuesta = await fetch(
        "/api/developer/capturas/" + encodeURIComponent(uuid) + "/enviar",
        {
          method: "POST",
          headers: cabeceras,
          body: cuerpo,
        },
      );
      const datos = await respuesta.json().catch(() => ({}));
      if (!respuesta.ok) {
        const estadoEnvio =
          respuesta.status === 503
            ? "no_configurado"
            : respuesta.status === 409
              ? "enviando"
              : "error";
        actualizarEstadoEnvioFila(uuid, estadoEnvio);
        mostrarError(detalleError(datos), true);
        mostrarEstado("developer.estado_error_envio");
        return;
      }
      if (datos.email_status !== "enviado") {
        actualizarEstadoEnvioFila(uuid, "error");
        mostrarError("developer.error_red");
        mostrarEstado("developer.estado_error_envio");
        return;
      }
      if (datos.captura) {
        const fila = filaDeCaptura(uuid);
        actualizarFilaCaptura(fila, datos.captura);
        if (fila) {
          const boton = fila.querySelector("[data-enviar-captura]");
          if (boton) boton.remove();
        }
      } else {
        actualizarEstadoEnvioFila(uuid, "error");
        mostrarError("developer.error_red");
        mostrarEstado("developer.estado_error_envio");
        return;
      }
      if (estado.guardadaUuid === uuid) mostrarAviso("developer.enviado_ok");
      mostrarEstado("developer.estado_enviado");
      await ofrecerBorrarArchivosLocales(
        datos.captura || {},
        uuid,
        necesitaVideo,
      );
    } catch (err) {
      console.error("enviar captura:", err);
      actualizarEstadoEnvioFila(uuid, "error");
      mostrarError("developer.error_red");
      mostrarEstado("developer.estado_error_envio");
    } finally {
      enviosEnCurso.delete(uuid);
      estado.enviando = enviosEnCurso.size > 0;
      const fila = filaDeCaptura(uuid);
      const boton = fila ? fila.querySelector("[data-enviar-captura]") : null;
      if (boton) boton.disabled = false;
      actualizarBotones();
    }
  }

  async function borrarBlobEnviado(uuid, necesitaVideo) {
    if (!necesitaVideo || !uuid) return;
    try {
      await borrarAlmacenLocal(claveVideoLocal(uuid));
    } catch (err) {
      console.debug("borrar video local:", err);
    }
  }

  async function ofrecerBorrarArchivosLocales(captura, uuid, necesitaVideo) {
    if (
      !captura ||
      !carpetaLocal ||
      typeof carpetaLocal.removeEntry !== "function"
    ) {
      await borrarBlobEnviado(uuid, necesitaVideo);
      return;
    }
    const archivos = [captura.video_archivo, captura.json_archivo].filter(
      Boolean,
    );
    if (!archivos.length) {
      await borrarBlobEnviado(uuid, necesitaVideo);
      return;
    }
    if (!confirm(texto("developer.confirmar_borrar_local"))) {
      mostrarAviso("developer.local_conservado_ok");
      return;
    }
    let borrados = 0;
    for (const nombre of archivos) {
      try {
        await carpetaLocal.removeEntry(nombre);
        borrados += 1;
      } catch (err) {
        console.debug("borrar archivo local:", err);
      }
    }
    await borrarBlobEnviado(uuid, necesitaVideo);
    if (borrados) mostrarAviso("developer.local_borrado_ok");
    else mostrarError("developer.borrar_local_error");
  }

  async function limpiarBlobsEnviados() {
    if (!cuerpoCapturas) return;
    const tareas = Array.from(cuerpoCapturas.rows)
      .filter((fila) => fila.dataset.emailStatus === "enviado")
      .map((fila) =>
        borrarAlmacenLocal(claveVideoLocal(fila.dataset.captura)).catch((err) =>
          console.debug("limpiar blob enviado:", err),
        ),
      );
    await Promise.all(tareas);
  }

  async function revisarVideosLocales() {
    if (!cuerpoCapturas) return;
    const tareas = Array.from(cuerpoCapturas.rows)
      .filter((fila) => fila.dataset.tieneVideo === "1")
      .map(async (fila) => {
        const boton = fila.querySelector("[data-enviar-captura]");
        if (!boton || boton.dataset.revisado === "1") return;
        let blob = null;
        let lecturaFallida = false;
        try {
          blob = await leerAlmacenLocal(claveVideoLocal(fila.dataset.captura));
        } catch (err) {
          lecturaFallida = true;
          console.debug("leer video local:", err);
        }
        if (lecturaFallida) return;
        boton.dataset.revisado = "1";
        if (blob instanceof Blob) return;
        const aviso = document.createElement("span");
        aviso.className = "small";
        aviso.textContent = texto("developer.video_no_disponible");
        boton.replaceWith(aviso);
      });
    await Promise.all(tareas);
  }

  function descartarCaptura() {
    if (estado.grabando || estado.enviando || estado.guardando) return;
    if (!estado.blob && !estado.guardadaUuid) return;
    const soloLimpiarGuardada = Boolean(estado.guardadaUuid);
    const claveConfirmacion = soloLimpiarGuardada
      ? "developer.confirmar_limpiar_guardada"
      : "developer.confirmar_descartar";
    if (!confirm(texto(claveConfirmacion))) return;
    if (soloLimpiarGuardada) estado.guardadaUuid = null;
    estado.capturaPendienteLocal = null;
    if (confirmacionCheck) confirmacionCheck.checked = false;
    reiniciarRevision();
    mostrarEstado(
      estado.camara
        ? estado.sinGrabadora
          ? "developer.estado_sin_grabadora"
          : "developer.estado_camara_lista"
        : "developer.estado_detenida",
    );
    actualizarBotones();
  }

  if (botones.iniciar) botones.iniciar.addEventListener("click", iniciarCamara);
  if (botones.detener) botones.detener.addEventListener("click", detenerCamara);
  if (botones.grabar)
    botones.grabar.addEventListener("click", iniciarGrabacion);
  if (botones.parar) botones.parar.addEventListener("click", detenerGrabacion);
  if (botones.descartar)
    botones.descartar.addEventListener("click", descartarCaptura);
  if (botones.guardar)
    botones.guardar.addEventListener("click", () => guardarCaptura(false));
  if (botones.guardarEnviar)
    botones.guardarEnviar.addEventListener("click", () => guardarCaptura(true));
  if (botones.enviar)
    botones.enviar.addEventListener("click", () => {
      if (estado.guardadaUuid) enviarCaptura(estado.guardadaUuid);
    });
  actualizarBotonCarpeta();
  if (botonElegirCarpeta)
    botonElegirCarpeta.addEventListener("click", async () => {
      limpiarAvisos();
      estado.guardando = true;
      actualizarBotones();
      try {
        await elegirCarpetaLocal();
      } finally {
        estado.guardando = false;
        actualizarBotones();
      }
    });
  if (botones.soloLogs)
    botones.soloLogs.addEventListener("click", () => {
      guardarSoloLogs().catch((err) => {
        console.error("guardar solo logs:", err);
        mostrarError("developer.error_generico");
      });
    });
  if (botones.limpiarLogs)
    botones.limpiarLogs.addEventListener("click", () => {
      prepararPanelLogs();
      if (window.RegistroIA && typeof window.RegistroIA.limpiar === "function")
        window.RegistroIA.limpiar();
      estado.sesionEventosDesde = window.RegistroIA
        ? window.RegistroIA.cantidad()
        : 0;
      estado.logsSnapshot = null;
    });
  if (recorteInicio)
    recorteInicio.addEventListener("input", leerRecorteSliders);
  if (recorteFin) recorteFin.addEventListener("input", leerRecorteSliders);
  if (botones.recorteReproducir)
    botones.recorteReproducir.addEventListener("click", reproducirTramo);
  if (botones.recorteRestablecer)
    botones.recorteRestablecer.addEventListener("click", restablecerTramo);
  if (etiquetaInput && etiquetaInput.dataset.lectorEtiqueta !== "1") {
    etiquetaInput.dataset.lectorEtiqueta = "1";
    etiquetaInput.addEventListener("input", () => {
      mostrarEstadoEtiquetaLector("");
      actualizarBotones();
    });
    etiquetaInput.addEventListener("blur", () => {
      if (etiquetaInput.disabled) return;
      mostrarEstadoEtiquetaLector("");
    });
  }
  consentimientoCheck.addEventListener("change", actualizarBotones);
  if (confirmacionCheck)
    confirmacionCheck.addEventListener("change", actualizarBotones);
  if (notasInput) notasInput.addEventListener("input", actualizarBotones);
  if (confianzaSelect)
    confianzaSelect.addEventListener("change", actualizarBotones);
  if (cuerpoCapturas) {
    cuerpoCapturas.addEventListener("click", (evento) => {
      const origen = evento.target instanceof Element ? evento.target : null;
      const boton = origen ? origen.closest("[data-enviar-captura]") : null;
      if (!boton || boton.disabled) return;
      enviarCaptura(boton.dataset.enviarCaptura);
    });
  }
  if (window.RegistroIA && typeof window.RegistroIA.suscribir === "function") {
    desuscribirRegistroIA = window.RegistroIA.suscribir(agregarLog);
  }
  window.addEventListener("beforeunload", (evento) => {
    if (!hayTrabajoSinGuardar()) return;
    evento.preventDefault();
    evento.returnValue = "";
  });
  registrarPagehideDeveloper(() => {
    limpiarEsperaRestauracionBarras();
    clearInterval(estado.intervaloIndicador);
    clearTimeout(estado.bucle);
    for (const url of descargasActivas) {
      try {
        URL.revokeObjectURL(url);
      } catch {
        /* sin URL */
      }
    }
    descargasActivas.clear();
    if (estado.recorder) {
      try {
        estado.recorder.onstop = null;
        estado.recorder.ondataavailable = null;
        estado.recorder.onerror = null;
      } catch (err) {
        /* sin grabadora */
      }
      try {
        if (estado.recorder.state !== "inactive") estado.recorder.stop();
      } catch (err) {
        /* ya detenida */
      }
    }
    estado.recorder = null;
    estado.grabando = false;
    estado.camara = false;
    estado.reader = null;
    detenerLectorEtiqueta();
    estado.chunks = [];
    liberarPreview();
    detenerStream();
    if (typeof desuscribirRegistroIA === "function") {
      desuscribirRegistroIA();
      desuscribirRegistroIA = null;
    }
    if (window.RegistroIA && typeof window.RegistroIA.detener === "function")
      window.RegistroIA.detener();
  });

  vaciarTablaSiVacia();
  cargarCarpetaLocal().catch((err) =>
    console.debug("cargar carpeta local:", err),
  );
  limpiarBlobsEnviados().catch((err) =>
    console.debug("limpiar blobs enviados:", err),
  );
  revisarVideosLocales().catch((err) =>
    console.debug("revisar videos locales:", err),
  );
  actualizarBotones();
  iniciarLectorEtiqueta();
})();
