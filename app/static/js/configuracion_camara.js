// Diálogo compartido de configuración de cámara: portería, paquetes, developer,
// soporte e historial usan este controlador y el mismo partial de plantilla.
// La preferencia de cámara y las de estabilización/restauración son del
// dispositivo/navegador; el diálogo solo toca las casillas que estén presentes.
(function () {
  "use strict";

  // Si el script se incluye dos veces en la misma página, la primera carga ya
  // expuso la API e instaló delegación y listeners globales: no se repiten ni
  // se sobrescribe window.ConfiguracionCamara.
  if (typeof window !== "undefined" && window.ConfiguracionCamara) return;

  const CLAVE_CAMARA = "vie_camara_id";
  const CLAVE_RESTAURACION_IA = "vie_restauracion_ia";
  const CLAVE_ESTABILIZACION = "vie_estabilizacion_imagen";
  const RUTA_MODULO_RESTAURACION = "/static/js/restauracion_barras.js";
  const RUTA_SCRIPT_CONFIGURACION = "/static/js/configuracion_camara.js";
  const MS_CARGA_SCRIPT = 10000;
  const MS_DEVICECHANGE = 30;

  let generacionCamaras = 0;
  let temporizadorDeviceChange = null;
  let generacionRestauracion = 0;
  let generacionPermiso = 0;
  let ultimoDisparador = null;
  let delegacionInstalada = false;
  let globalesInstaladas = false;
  let textoRestauracionInicial = "";
  let textoRestauracionCapturado = false;
  let promesaRestauracion = null;
  let falloRestauracion = false;
  // Acción diferida ("cargar" o "liberar") cuando la pestaña está oculta; se
  // resuelve al volver visible solo si el diálogo sigue abierto y la
  // preferencia efectiva aún coincide con la acción pendiente.
  let restauracionPendienteVisibilidad = "";
  // Eventos storage recibidos mientras el diálogo está ocupado (permiso o
  // carga/guardado en curso): se recuerdan por clave para reaplicarlos cuando
  // el flujo termine, sin tocar DOM ni cargar/liberar módulos mientras tanto.
  let storagePendienteCamara = false;
  let storagePendienteRestauracion = false;
  let storagePendienteEstabilizacion = false;
  // Último estado efectivo aplicado por eventos storage; permite ignorar
  // repeticiones del mismo cambio entre pestañas y se refresca al sincronizar
  // o guardar preferencias.
  let ultimoEstadoRestauracionStorage = "";
  let ultimoEstadoEstabilizacionStorage = "";

  function leerNonceScript(script) {
    if (!script) return "";
    let nonce = "";
    try {
      if (typeof script.nonce === "string") nonce = script.nonce;
    } catch (err) {
      nonce = "";
    }
    if (!nonce && typeof script.getAttribute === "function") {
      try {
        const atributo = script.getAttribute("nonce");
        if (typeof atributo === "string") nonce = atributo;
      } catch (err) {
        /* sin atributo nonce */
      }
    }
    return nonce;
  }

  // Valida que la URL apunte al mismo origen y a la ruta exacta indicada.
  // Rechaza codificaciones (%), barras invertidas, URLs protocolo-relativas y
  // rutas que no coincidan tal cual (sin dejar que el navegador normalice
  // segmentos como ".."). Devuelve la ruta normalizada con su consulta (sin
  // fragmento) o "" si no es válida.
  function validarUrlMismoOrigen(url, rutaEsperada) {
    if (!url || typeof url !== "string" || !rutaEsperada) return "";
    if (url.indexOf("%") !== -1 || url.indexOf("\\") !== -1) return "";
    if (url.charAt(0) === "/" && url.charAt(1) === "/") return "";
    let base = "http://localhost";
    try {
      if (window.location && window.location.origin)
        base = window.location.origin;
    } catch (err) {
      /* origen por defecto */
    }
    const indiceQuery = url.indexOf("?");
    const indiceHash = url.indexOf("#");
    let finRuta = url.length;
    if (indiceQuery !== -1 && indiceQuery < finRuta) finRuta = indiceQuery;
    if (indiceHash !== -1 && indiceHash < finRuta) finRuta = indiceHash;
    let ruta = url.slice(0, finRuta);
    const absoluta = /^(https?):\/\/([^/?#]+)(\/.*)$/i.exec(ruta);
    let hostAbsoluto = "";
    if (absoluta) {
      hostAbsoluto = absoluta[2];
      ruta = absoluta[3];
    } else if (ruta.indexOf("://") !== -1) {
      return "";
    } else if (ruta.charAt(0) !== "/") {
      ruta = "/" + ruta;
    }
    if (ruta !== rutaEsperada) return "";
    if (typeof URL === "function") {
      let baseUrl = base + "/";
      try {
        if (
          window.location &&
          typeof window.location.href === "string" &&
          window.location.href
        )
          baseUrl = window.location.href;
      } catch (err) {
        baseUrl = base + "/";
      }
      try {
        const destino = new URL(url, baseUrl);
        if (destino.origin !== base) return "";
        if (destino.pathname !== rutaEsperada) return "";
      } catch (err) {
        return "";
      }
    } else if (absoluta) {
      let origenActual = base;
      try {
        if (
          window.location &&
          window.location.protocol &&
          window.location.host
        ) {
          origenActual = String(
            window.location.protocol + "//" + window.location.host,
          );
        } else if (window.location && window.location.origin) {
          origenActual = String(window.location.origin);
        }
      } catch (err) {
        origenActual = base;
      }
      const origenAbsoluto =
        absoluta[1].toLowerCase() + "://" + hostAbsoluto.toLowerCase();
      if (origenAbsoluto !== origenActual.toLowerCase()) return "";
    }
    let consulta = "";
    if (
      indiceQuery !== -1 &&
      !(indiceHash !== -1 && indiceHash < indiceQuery)
    ) {
      const finConsulta = indiceHash === -1 ? url.length : indiceHash;
      consulta = url.slice(indiceQuery, finConsulta);
    }
    return ruta + consulta;
  }

  function rutaScriptConfiguracionValida(url) {
    return Boolean(validarUrlMismoOrigen(url, RUTA_SCRIPT_CONFIGURACION));
  }

  const scriptPropio =
    typeof document !== "undefined" ? document.currentScript : null;
  let noncePropio = leerNonceScript(scriptPropio);
  if (
    !noncePropio &&
    typeof document !== "undefined" &&
    typeof document.querySelectorAll === "function"
  ) {
    try {
      const scripts = document.querySelectorAll("script[src]");
      for (let i = 0; i < scripts.length; i += 1) {
        const candidato = scripts[i];
        if (!candidato) continue;
        const src =
          typeof candidato.getAttribute === "function"
            ? candidato.getAttribute("src")
            : candidato.src;
        if (!rutaScriptConfiguracionValida(src)) continue;
        noncePropio = leerNonceScript(candidato);
        if (noncePropio) break;
      }
    } catch (err) {
      console.debug("nonce script:", err);
    }
  }

  function elemento(id) {
    if (
      typeof document === "undefined" ||
      typeof document.getElementById !== "function"
    )
      return null;
    return document.getElementById(id);
  }

  function formularioOcupado(form) {
    return Boolean(
      form &&
      typeof form.getAttribute === "function" &&
      form.getAttribute("aria-busy") === "true",
    );
  }

  // Las claves "js.porteria.*" usadas aquí son un contrato compartido con
  // app/static/js/porteria.js: no deben eliminarse al limpiar ese archivo
  // mientras el diálogo compartido las siga consumiendo.
  // tSeguro puede faltar en contextos de prueba; se evita romper el diálogo.
  function texto(clave, datos) {
    try {
      if (window && typeof window.tSeguro === "function") {
        const valor = window.tSeguro(clave, datos);
        if (valor !== undefined && valor !== null) return String(valor);
      }
    } catch (err) {
      console.debug("tSeguro:", err);
    }
    try {
      if (window && typeof window.t === "function") {
        const alterno = window.t(clave, datos);
        if (alterno !== undefined && alterno !== null) return String(alterno);
      }
    } catch (err) {
      console.debug("t:", err);
    }
    return clave;
  }

  function mensajeCompuesto() {
    const partes = [];
    for (let i = 0; i < arguments.length; i += 1) {
      const parte = arguments[i];
      if (typeof parte !== "string") continue;
      const limpia = parte.trim();
      if (limpia) partes.push(limpia);
    }
    return partes.join(" ");
  }

  function almacenLocal() {
    try {
      if (typeof window !== "undefined" && window.localStorage)
        return window.localStorage;
    } catch (err) {
      /* almacenamiento bloqueado */
    }
    try {
      if (typeof localStorage !== "undefined") return localStorage;
    } catch (err) {
      /* almacenamiento bloqueado */
    }
    return null;
  }

  function almacenLocalSeguro() {
    try {
      return almacenLocal();
    } catch (err) {
      return null;
    }
  }

  function enfocar(el) {
    if (!el || typeof el.focus !== "function") return false;
    try {
      el.focus();
      return true;
    } catch (err) {
      return false;
    }
  }

  // --- Cámara guardada ---
  function leerCamaraGuardada() {
    const modulo = window.CamaraDispositivo;
    if (modulo && typeof modulo.leerCamaraGuardada === "function") {
      return modulo.leerCamaraGuardada();
    }
    try {
      const almacen = almacenLocal();
      return almacen ? almacen.getItem(CLAVE_CAMARA) || "" : "";
    } catch (err) {
      console.error("leer preferencia de cámara:", err);
      return "";
    }
  }

  function guardarCamaraSeleccionada(deviceId) {
    const valor =
      deviceId === null || deviceId === undefined ? "" : String(deviceId);
    const modulo = window.CamaraDispositivo;
    if (modulo && typeof modulo.guardarCamaraSeleccionada === "function") {
      return Boolean(modulo.guardarCamaraSeleccionada(valor));
    }
    try {
      const almacen = almacenLocal();
      if (!almacen) return false;
      if (valor) almacen.setItem(CLAVE_CAMARA, valor);
      else almacen.removeItem(CLAVE_CAMARA);
      return true;
    } catch (err) {
      console.error("guardar preferencia de cámara:", err);
      return false;
    }
  }

  // --- Estabilización por ráfaga ---
  function apiEstabilizacion() {
    const api = window.EstabilizacionImagen;
    if (
      api &&
      typeof api.estabilizacionActiva === "function" &&
      typeof api.guardarEstabilizacion === "function"
    ) {
      return api;
    }
    return null;
  }

  function claveEstabilizacionActual() {
    const api = apiEstabilizacion();
    if (
      api &&
      typeof api.CLAVE_ESTABILIZACION === "string" &&
      api.CLAVE_ESTABILIZACION
    ) {
      return api.CLAVE_ESTABILIZACION;
    }
    return CLAVE_ESTABILIZACION;
  }

  function preferenciaEstabilizacionActiva() {
    const api = apiEstabilizacion();
    if (!api) return false;
    try {
      return Boolean(api.estabilizacionActiva());
    } catch (err) {
      console.error("leer preferencia de estabilización:", err);
      return false;
    }
  }

  function guardarPreferenciaEstabilizacion(activa) {
    const api = apiEstabilizacion();
    if (!api) return false;
    try {
      const escrito = Boolean(api.guardarEstabilizacion(Boolean(activa)));
      if (escrito) actualizarMarcaEstabilizacionStorage();
      return escrito;
    } catch (err) {
      console.error("guardar preferencia de estabilización:", err);
      return false;
    }
  }

  // Cada marca refleja el último estado cuyo efecto ya se aplicó (DOM y carga
  // o liberación de modelos); así un cambio reflejado por otro flujo no hace
  // que el primer evento storage real se descarte.
  function actualizarMarcaRestauracionStorage() {
    ultimoEstadoRestauracionStorage = preferenciaRestauracionActiva()
      ? "1"
      : "0";
  }

  function actualizarMarcaEstabilizacionStorage() {
    ultimoEstadoEstabilizacionStorage = preferenciaEstabilizacionActiva()
      ? "1"
      : "0";
  }

  function actualizarMarcasStorage() {
    actualizarMarcaRestauracionStorage();
    actualizarMarcaEstabilizacionStorage();
  }

  function liberarModelosRestauracion() {
    const api = apiRestauracion();
    if (!api || typeof api.liberarModelosCargados !== "function") return;
    try {
      api.liberarModelosCargados();
    } catch (err) {
      console.debug("liberar modelos de restauración:", err);
    }
  }

  // --- Restauración experimental con IA ---
  function apiRestauracion() {
    const api = window.RestauracionBarras;
    if (!api) return null;
    const tieneLectura = typeof api.restauracionIaActiva === "function";
    const tieneGuardado = typeof api.guardarRestauracionIa === "function";
    const tieneClave = typeof api.CLAVE_RESTAURACION_IA === "string";
    const tieneTexto =
      typeof api.textoRestauracionDesactivada === "function" ||
      typeof api.TEXTO_RESTAURACION_DESACTIVADA === "string";
    const tieneLiberacion = typeof api.liberarModelosCargados === "function";
    return tieneLectura &&
      tieneGuardado &&
      tieneClave &&
      tieneTexto &&
      tieneLiberacion
      ? api
      : null;
  }

  function claveRestauracionActual() {
    const api = apiRestauracion();
    return api &&
      typeof api.CLAVE_RESTAURACION_IA === "string" &&
      api.CLAVE_RESTAURACION_IA
      ? api.CLAVE_RESTAURACION_IA
      : CLAVE_RESTAURACION_IA;
  }

  function preferenciaRestauracionActiva() {
    const api = apiRestauracion();
    if (api) {
      try {
        return Boolean(api.restauracionIaActiva());
      } catch (err) {
        console.error("leer preferencia de restauración:", err);
        return false;
      }
    }
    try {
      const almacen = almacenLocal();
      return Boolean(
        almacen && almacen.getItem(claveRestauracionActual()) === "1",
      );
    } catch (err) {
      return false;
    }
  }

  function esRechazoRestauracionForzada(api, resultado) {
    if (api && typeof api.esRechazoRestauracionForzada === "function") {
      try {
        return Boolean(api.esRechazoRestauracionForzada(resultado));
      } catch (err) {
        console.error("comprobar rechazo de restauración forzada:", err);
      }
    }
    return resultado === null;
  }

  function guardarPreferenciaRestauracion(activa) {
    const api = apiRestauracion();
    if (!api) {
      console.error(
        "guardar preferencia de restauración: módulo no disponible",
      );
      return false;
    }
    let resultado;
    try {
      resultado = api.guardarRestauracionIa(Boolean(activa));
    } catch (err) {
      console.error("guardar preferencia de restauración:", err);
      return false;
    }
    if (esRechazoRestauracionForzada(api, resultado)) {
      // Rechazo esperado de solo lectura (restauración forzada activa): no
      // hubo escritura ni es un fallo de almacenamiento. Se refresca el
      // estado efectivo sin liberar modelos ni avisar como error. Se conserva
      // el valor devuelto por el módulo para que manejarEnvio lo reconozca.
      restauracionPendienteVisibilidad = "";
      actualizarMarcaRestauracionStorage();
      actualizarEstadoRestauracion();
      return resultado;
    }
    if (!resultado) return false;
    restauracionPendienteVisibilidad = "";
    actualizarMarcaRestauracionStorage();
    if (!activa) liberarModelosRestauracion();
    actualizarEstadoRestauracion();
    return true;
  }

  function capturarTextoRestauracion() {
    if (textoRestauracionCapturado) return;
    const estado = elemento("estado-restauracion");
    if (!estado) return;
    textoRestauracionCapturado = true;
    textoRestauracionInicial = String(estado.textContent || "").trim();
  }

  function urlModuloRestauracionValida(url) {
    return validarUrlMismoOrigen(url, RUTA_MODULO_RESTAURACION);
  }

  function cargarScript(url, opciones) {
    opciones = opciones || {};
    const validar =
      typeof opciones.validar === "function" ? opciones.validar : null;
    const errorInvalido =
      opciones.errorInvalido || texto("js.porteria.script_no_disponible");
    return new Promise(function (resolver, rechazar) {
      const script = document.createElement("script");
      let terminado = false;
      let temporizador = null;
      function limpiar() {
        if (temporizador !== null && typeof clearTimeout === "function")
          clearTimeout(temporizador);
        script.onload = null;
        script.onerror = null;
      }
      function retirar() {
        if (typeof script.remove === "function") script.remove();
        else if (
          script.parentNode &&
          typeof script.parentNode.removeChild === "function"
        ) {
          script.parentNode.removeChild(script);
        }
      }
      function fallar(mensaje) {
        if (terminado) return;
        terminado = true;
        limpiar();
        retirar();
        rechazar(new Error(mensaje));
      }
      script.src = url;
      if (noncePropio) {
        script.nonce = noncePropio;
        if (typeof script.setAttribute === "function")
          script.setAttribute("nonce", noncePropio);
      }
      script.onload = function () {
        if (terminado) return;
        if (validar && !validar()) {
          fallar(errorInvalido);
          return;
        }
        terminado = true;
        limpiar();
        retirar();
        resolver();
      };
      script.onerror = function () {
        console.warn("No se pudo cargar script", url);
        fallar(texto("js.porteria.script_no_cargado"));
      };
      const contenedor =
        document.head || document.body || document.documentElement;
      if (!contenedor || typeof contenedor.appendChild !== "function") {
        fallar(texto("js.porteria.script_no_disponible"));
        return;
      }
      temporizador = setTimeout(function () {
        console.warn("Tiempo de espera agotado al cargar script", url);
        fallar(texto("js.porteria.script_timeout"));
      }, MS_CARGA_SCRIPT);
      contenedor.appendChild(script);
    });
  }

  function capturarEstadoRestauracionPrevio() {
    const estado = { propia: false, descriptor: null, valor: undefined };
    try {
      estado.propia = Object.prototype.hasOwnProperty.call(
        window,
        "RestauracionBarras",
      );
      estado.valor = window.RestauracionBarras;
      if (
        estado.propia &&
        typeof Object.getOwnPropertyDescriptor === "function"
      ) {
        estado.descriptor =
          Object.getOwnPropertyDescriptor(window, "RestauracionBarras") || null;
      }
    } catch (err) {
      /* estado no inspeccionable */
    }
    return estado;
  }

  function limpiarRestauracionParcial(estadoPrevio, objetoCargado) {
    if (!objetoCargado || apiRestauracion()) return;
    let actual;
    try {
      actual = window.RestauracionBarras;
    } catch (err) {
      return;
    }
    if (actual !== objetoCargado) return;
    if (estadoPrevio && actual === estadoPrevio.valor) return;
    try {
      if (estadoPrevio && estadoPrevio.propia && estadoPrevio.descriptor) {
        Object.defineProperty(
          window,
          "RestauracionBarras",
          estadoPrevio.descriptor,
        );
      } else if (estadoPrevio && estadoPrevio.propia) {
        window.RestauracionBarras = estadoPrevio.valor;
      } else {
        delete window.RestauracionBarras;
      }
    } catch (err) {
      console.debug("limpiar restauración parcial:", err);
    }
  }

  function invalidarRestauracion(limpiarFallo) {
    generacionRestauracion += 1;
    promesaRestauracion = null;
    // Abrir o cerrar el diálogo, o retirar la casilla, descarta cualquier
    // acción diferida a visibilitychange para que no se ejecute sobre un
    // estado que ya no corresponde.
    restauracionPendienteVisibilidad = "";
    if (limpiarFallo) falloRestauracion = false;
  }

  function registrarFalloRestauracion() {
    falloRestauracion = true;
    actualizarEstadoRestauracion();
  }

  function cargarModuloRestauracion() {
    const api = apiRestauracion();
    if (api) {
      promesaRestauracion = null;
      return Promise.resolve(api);
    }
    if (!elemento("config-camara-restauracion-ia")) {
      generacionRestauracion += 1;
      promesaRestauracion = null;
      registrarFalloRestauracion();
      return Promise.reject(
        new Error(texto("js.porteria.modulo_no_disponible")),
      );
    }
    if (promesaRestauracion) return promesaRestauracion;
    const estado = elemento("estado-restauracion");
    const atributoModulo =
      estado && estado.dataset ? estado.dataset.moduloRestauracion : "";
    // Sin atributo (p. ej. plantillas que no renderizan #estado-restauracion) o
    // vacío se usa la ruta fija; el atributo se conserva si viene versionado.
    // Ambas entradas pasan por el mismo validador estricto.
    const url = urlModuloRestauracionValida(
      typeof atributoModulo === "string" && atributoModulo
        ? atributoModulo
        : RUTA_MODULO_RESTAURACION,
    );
    if (!url) {
      // Sin carga de script en este intento: se descarta solo un objeto
      // parcial inválido que haya quedado de un intento previo y se invalidan
      // generación, promesa y pendiente de visibilidad como en otros fallos.
      let parcial;
      try {
        parcial = window.RestauracionBarras || null;
      } catch (err) {
        parcial = null;
      }
      limpiarRestauracionParcial(null, parcial);
      invalidarRestauracion(false);
      registrarFalloRestauracion();
      return Promise.reject(
        new Error(texto("js.porteria.modulo_url_invalida")),
      );
    }
    const generacion = ++generacionRestauracion;
    const estadoPrevio = capturarEstadoRestauracionPrevio();
    let objetoCargado = null;
    const promesa = cargarScript(url, {
      validar: function () {
        if (apiRestauracion()) return true;
        try {
          objetoCargado = window.RestauracionBarras || null;
        } catch (err) {
          objetoCargado = null;
        }
        return false;
      },
      errorInvalido: texto("js.porteria.modulo_no_disponible"),
    })
      .then(function () {
        if (generacion !== generacionRestauracion) return null;
        const cargada = apiRestauracion();
        if (!cargada) {
          if (promesaRestauracion === promesa) promesaRestauracion = null;
          registrarFalloRestauracion();
          throw new Error(texto("js.porteria.modulo_no_disponible"));
        }
        if (promesaRestauracion === promesa) promesaRestauracion = null;
        falloRestauracion = false;
        return cargada;
      })
      .catch(function (err) {
        limpiarRestauracionParcial(estadoPrevio, objetoCargado);
        if (generacion === generacionRestauracion) {
          if (promesaRestauracion === promesa) promesaRestauracion = null;
          registrarFalloRestauracion();
        }
        throw err;
      });
    promesaRestauracion = promesa;
    return promesa;
  }

  function cargarRestauracionSiActiva() {
    if (!preferenciaRestauracionActiva()) return Promise.resolve("");
    const promesa = cargarModuloRestauracion();
    const generacion = generacionRestauracion;
    return promesa
      .then(function (api) {
        if (api && generacion === generacionRestauracion)
          actualizarEstadoRestauracion();
        return "";
      })
      .catch(function (err) {
        if (generacion === generacionRestauracion) {
          console.error("cargar restauración:", err);
          actualizarEstadoRestauracion();
        }
        return texto("js.porteria.restauracion_no_disponible");
      });
  }

  function textoRestauracionDelApi(api) {
    if (!api) return "";
    if (typeof api.textoRestauracionDesactivada === "function") {
      return api.textoRestauracionDesactivada();
    }
    if (typeof api.TEXTO_RESTAURACION_DESACTIVADA === "string") {
      return api.TEXTO_RESTAURACION_DESACTIVADA;
    }
    return "";
  }

  function actualizarEstadoRestauracion() {
    const checkbox = elemento("config-camara-restauracion-ia");
    if (!checkbox) {
      invalidarRestauracion(true);
      return;
    }
    const estado = elemento("estado-restauracion");
    if (!estado) return;
    capturarTextoRestauracion();
    const api = apiRestauracion();
    const activa = preferenciaRestauracionActiva();
    // Con la preferencia activa, un fallo de carga manda sobre el texto
    // capturado de la plantilla o del API: el estado no debe aparentar que la
    // restauración funciona. Sin preferencia activa se conserva la
    // descripción del estado desactivado.
    if (falloRestauracion && activa) {
      estado.hidden = false;
      estado.textContent = texto("js.porteria.restauracion_no_disponible");
      return;
    }
    if (api) falloRestauracion = false;
    const textoApi = textoRestauracionDelApi(api);
    const base = textoApi || textoRestauracionInicial;
    estado.textContent = base;
    estado.hidden = activa || !base;
  }

  // --- Sincronización de controles (solo donde existen) ---
  function sincronizarRestauracion() {
    const checkbox = elemento("config-camara-restauracion-ia");
    if (!checkbox) return;
    const api = apiRestauracion();
    checkbox.disabled = !api;
    checkbox.checked = preferenciaRestauracionActiva();
    if (checkbox.dataset) delete checkbox.dataset.editado;
  }

  function sincronizarEstabilizacion() {
    const checkbox = elemento("config-camara-estabilizacion");
    if (!checkbox) return;
    const api = apiEstabilizacion();
    checkbox.disabled = !api;
    checkbox.checked = api ? preferenciaEstabilizacionActiva() : false;
    if (checkbox.dataset) delete checkbox.dataset.editado;
    const aviso = elemento("config-camara-estabilizacion-sin-modulo");
    if (aviso) aviso.hidden = Boolean(api);
  }

  function sincronizarPreferencias() {
    sincronizarRestauracion();
    sincronizarEstabilizacion();
  }

  function hayCasillaRestauracion() {
    const checkbox = elemento("config-camara-restauracion-ia");
    return Boolean(checkbox && !checkbox.disabled && apiRestauracion());
  }

  function hayCasillaEstabilizacion() {
    const checkbox = elemento("config-camara-estabilizacion");
    return Boolean(checkbox && !checkbox.disabled && apiEstabilizacion());
  }

  function hayCasillaPreferencias() {
    return hayCasillaRestauracion() || hayCasillaEstabilizacion();
  }

  function seleccionCamaraCambiada(select) {
    if (
      !select ||
      select.disabled ||
      !select.options ||
      select.options.length <= 1
    )
      return false;
    const faltante = Boolean(
      select.dataset && select.dataset.camaraGuardadaFaltante === "1",
    );
    if (faltante && !select.value) return false;
    if (select.value && !opcionCamaraPresente(select, select.value))
      return false;
    return select.value !== leerCamaraGuardada();
  }

  function preferenciaRestauracionCambiada() {
    const checkbox = elemento("config-camara-restauracion-ia");
    if (!checkbox || checkbox.disabled || restauracionForzadaActiva())
      return false;
    return checkbox.checked !== preferenciaRestauracionActiva();
  }

  function preferenciaEstabilizacionCambiada() {
    const checkbox = elemento("config-camara-estabilizacion");
    if (!checkbox || checkbox.disabled) return false;
    return checkbox.checked !== preferenciaEstabilizacionActiva();
  }

  function puedeGuardarConfiguracion(select) {
    return (
      seleccionCamaraCambiada(select) ||
      preferenciaRestauracionCambiada() ||
      preferenciaEstabilizacionCambiada()
    );
  }

  function actualizarBotonGuardar() {
    const guardar = elemento("config-camara-guardar");
    if (!guardar) return;
    const dialogo = elemento("dialogo-config-camara");
    const form = elemento("config-camara-form");
    const abierto = Boolean(dialogo && dialogo.open);
    const ocupadoFormulario = formularioOcupado(form);
    // Se recalcula siempre, incluso con permiso en curso o formulario ocupado:
    // así un cambio de storage/casilla no deja el botón desfasado.
    guardar.disabled =
      !abierto ||
      ocupadoFormulario ||
      permisoEnCurso(dialogo) ||
      !puedeGuardarConfiguracion(elemento("config-camara-select"));
  }

  // --- Estados y avisos del diálogo ---
  function estadoCamara(textoEstado) {
    const estado = elemento("config-camara-estado");
    if (estado) estado.textContent = textoEstado || "";
  }

  function avisoCamara(mensaje, esError) {
    const aviso = elemento("config-camara-aviso");
    if (!aviso) return;
    const contenido = mensaje || "";
    aviso.textContent = contenido;
    aviso.hidden = !contenido;
    if (aviso.classList && typeof aviso.classList.toggle === "function") {
      aviso.classList.toggle("error", Boolean(contenido && esError));
      aviso.classList.toggle("alerta", Boolean(contenido && !esError));
    }
  }

  function agregarOpcion(select, valor, etiqueta) {
    const opcion = document.createElement("option");
    opcion.value = valor;
    opcion.textContent = etiqueta;
    select.appendChild(opcion);
  }

  function vaciarElemento(el) {
    if (!el) return;
    if (typeof el.replaceChildren === "function") {
      el.replaceChildren();
      return;
    }
    if (typeof el.removeChild === "function") {
      let maxIntentos = 8;
      try {
        const contenedor =
          el.childNodes && typeof el.childNodes.length === "number"
            ? el.childNodes
            : el.children;
        if (contenedor && typeof contenedor.length === "number") {
          maxIntentos = Math.max(1, contenedor.length) * 2 + 1;
        }
      } catch (err) {
        maxIntentos = 8;
      }
      try {
        let intentos = 0;
        while (el.firstChild && intentos < maxIntentos) {
          intentos += 1;
          el.removeChild(el.firstChild);
        }
        if (!el.firstChild) return;
      } catch (err) {
        console.debug("vaciar elemento:", err);
      }
    }
    el.textContent = "";
  }

  function marcarCamaraGuardadaFaltante(select, faltante) {
    if (!select || !select.dataset) return;
    if (faltante) select.dataset.camaraGuardadaFaltante = "1";
    else delete select.dataset.camaraGuardadaFaltante;
  }

  // Restablece el estado de edición del formulario: quita las marcas
  // "editado" de select y casillas y conserva el marcador de cámara guardada
  // faltante cuando la preferencia sigue ausente y no hay selección visible.
  function restablecerEdicionFormulario() {
    const select = elemento("config-camara-select");
    if (select) {
      if (select.dataset) delete select.dataset.editado;
      let guardada;
      try {
        guardada = leerCamaraGuardada();
      } catch (err) {
        guardada = "";
      }
      const hayOpciones = Boolean(select.options && select.options.length > 1);
      const guardadaPresente = Boolean(
        guardada && hayOpciones && opcionCamaraPresente(select, guardada),
      );
      if (!guardada || select.value || guardadaPresente) {
        marcarCamaraGuardadaFaltante(select, false);
      }
    }
    const restauracion = elemento("config-camara-restauracion-ia");
    if (restauracion && restauracion.dataset)
      delete restauracion.dataset.editado;
    const estabilizacion = elemento("config-camara-estabilizacion");
    if (estabilizacion && estabilizacion.dataset)
      delete estabilizacion.dataset.editado;
  }

  function pintarListaCamaras(camaras) {
    const select = elemento("config-camara-select");
    if (!select) return { hayDispositivos: false, hayEtiquetasVacias: false };
    vaciarElemento(select);
    agregarOpcion(select, "", texto("config_camara.automatica"));
    const guardada = leerCamaraGuardada();
    let encontrada = !guardada;
    let hayEtiquetasVacias = false;
    camaras.forEach(function (camara, indice) {
      if (!camara || !camara.deviceId) return;
      if (!camara.label) hayEtiquetasVacias = true;
      agregarOpcion(
        select,
        camara.deviceId,
        camara.label || texto("js.porteria.camara_n", { indice: indice + 1 }),
      );
      if (camara.deviceId === guardada) encontrada = true;
    });
    const hayDispositivos = select.options ? select.options.length > 1 : false;
    if (guardada && !encontrada) {
      select.value = "";
      marcarCamaraGuardadaFaltante(select, true);
      avisoCamara(texto("js.porteria.camara_guardada_no_disponible"));
    } else {
      marcarCamaraGuardadaFaltante(select, false);
      select.value = encontrada ? guardada : "";
    }
    if (select.dataset) delete select.dataset.editado;
    select.disabled = !hayDispositivos;
    return {
      hayDispositivos: hayDispositivos,
      hayEtiquetasVacias: hayEtiquetasVacias,
    };
  }

  function opcionCamaraPresente(select, valor) {
    if (!select || !valor || !select.options) return false;
    for (let i = 0; i < select.options.length; i += 1) {
      if (select.options[i] && select.options[i].value === valor) return true;
    }
    return false;
  }

  function aplicarSeleccionCamara(
    select,
    guardada,
    mostrarAvisos,
    teniaFaltante,
  ) {
    if (guardada && !opcionCamaraPresente(select, guardada)) {
      select.value = "";
      marcarCamaraGuardadaFaltante(select, true);
      if (mostrarAvisos)
        avisoCamara(texto("js.porteria.camara_guardada_no_disponible"));
    } else {
      marcarCamaraGuardadaFaltante(select, false);
      select.value = guardada || "";
      if (mostrarAvisos && teniaFaltante) avisoCamara("");
    }
    if (select.dataset) delete select.dataset.editado;
  }

  function sincronizarCamaraDesdeAlmacen() {
    const dialogo = elemento("dialogo-config-camara");
    const select = elemento("config-camara-select");
    if (!dialogo || !dialogo.open || !select || select.disabled) return false;
    if (select.dataset && select.dataset.editado) return false;
    const guardada = leerCamaraGuardada();
    const teniaFaltante = Boolean(
      select.dataset && select.dataset.camaraGuardadaFaltante === "1",
    );
    aplicarSeleccionCamara(select, guardada, true, teniaFaltante);
    return true;
  }

  function restaurarSeleccionCamaraDesdeAlmacen() {
    const select = elemento("config-camara-select");
    if (!select) return false;
    aplicarSeleccionCamara(select, leerCamaraGuardada(), false, false);
    return true;
  }

  function finalizarCarga(form, guardar, puedeGuardar) {
    if (form && typeof form.setAttribute === "function")
      form.setAttribute("aria-busy", "false");
    if (guardar) {
      // Durante el flujo de permiso el token sigue activo aunque la carga de
      // cámaras haya terminado; no se habilita Guardar hasta salir de finally.
      guardar.disabled =
        !puedeGuardar || permisoEnCurso(elemento("dialogo-config-camara"));
    }
    procesarStoragePendiente();
  }

  function enfocarInicial(dialogo) {
    if (!dialogo || !dialogo.open) return;
    const select = elemento("config-camara-select");
    const permitir = elemento("config-camara-permitir");
    const cerrar = elemento("config-camara-cerrar");
    let foco = cerrar;
    if (select && !select.disabled) foco = select;
    else if (permitir && !permitir.hidden) foco = permitir;
    let activo;
    try {
      activo = typeof document !== "undefined" ? document.activeElement : null;
    } catch (err) {
      activo = null;
    }
    let dentro = false;
    if (activo && typeof document !== "undefined" && activo !== document.body) {
      try {
        dentro =
          typeof dialogo.contains === "function" &&
          Boolean(dialogo.contains(activo));
      } catch (err) {
        dentro = false;
      }
    }
    const focoListo = Boolean(
      dialogo.dataset && dialogo.dataset.focoListo === "1",
    );
    if (focoListo && dentro) return;
    if (dialogo.dataset) dialogo.dataset.focoListo = "1";
    enfocar(foco);
  }

  function cargaCamarasVigente(dialogo, generacion) {
    return generacion === generacionCamaras && Boolean(dialogo && dialogo.open);
  }

  async function cargarCamaras(trasPermiso) {
    const dialogo = elemento("dialogo-config-camara");
    if (!dialogo || !dialogo.open) return;
    cancelarRecargaCamarasDiferida();
    if (!trasPermiso && dialogo.dataset) delete dialogo.dataset.permisoEnCurso;
    const generacion = ++generacionCamaras;
    const form = elemento("config-camara-form");
    const select = elemento("config-camara-select");
    const permitir = elemento("config-camara-permitir");
    const guardar = elemento("config-camara-guardar");
    if (form && typeof form.setAttribute === "function")
      form.setAttribute("aria-busy", "true");
    if (select) {
      vaciarElemento(select);
      agregarOpcion(select, "", texto("config_camara.automatica"));
      select.disabled = true;
    }
    if (guardar) guardar.disabled = true;
    if (permitir) {
      permitir.hidden = true;
      permitir.disabled = false;
      permitir.textContent = texto("config_camara.permitir");
      if (permitir.dataset) delete permitir.dataset.accion;
    }
    avisoCamara("");
    estadoCamara(texto("js.porteria.comprobando_camaras"));
    if (!cargaCamarasVigente(dialogo, generacion)) return;
    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices ||
      typeof navigator.mediaDevices.enumerateDevices !== "function"
    ) {
      if (!cargaCamarasVigente(dialogo, generacion)) return;
      sincronizarPreferencias();
      const preferencias = hayCasillaPreferencias();
      estadoCamara(
        mensajeCompuesto(
          texto("js.porteria.camara_requiere_https"),
          preferencias ? texto("js.porteria.guardar_solo_preferencias") : "",
        ),
      );
      finalizarCarga(form, guardar, puedeGuardarConfiguracion(select));
      return;
    }
    if (!cargaCamarasVigente(dialogo, generacion)) return;
    let camaras;
    try {
      const dispositivos = await navigator.mediaDevices.enumerateDevices();
      if (!cargaCamarasVigente(dialogo, generacion)) return;
      camaras = dispositivos.filter(function (dispositivo) {
        return dispositivo && dispositivo.kind === "videoinput";
      });
    } catch (err) {
      console.error("enumerar cámaras:", err);
      if (!cargaCamarasVigente(dialogo, generacion)) return;
      sincronizarPreferencias();
      const preferencias = hayCasillaPreferencias();
      estadoCamara(
        mensajeCompuesto(
          texto("js.porteria.no_acceder_camara"),
          preferencias ? texto("js.porteria.guardar_solo_preferencias") : "",
        ),
      );
      if (permitir) {
        permitir.textContent = texto("js.porteria.reintentar");
        if (permitir.dataset) permitir.dataset.accion = "reintentar";
        permitir.hidden = false;
      }
      finalizarCarga(form, guardar, puedeGuardarConfiguracion(select));
      return;
    }
    if (!cargaCamarasVigente(dialogo, generacion)) return;
    // La Permissions API distingue prompt/denied de etiquetas vacías por otras
    // causas (listas parciales, navegadores que no exponen nombres). Sin ella
    // solo queda la heurística de etiquetas vacías/lista vacía, que únicamente
    // decide el aviso y el botón; la solicitud real sigue siendo getUserMedia.
    const permiso = await consultarPermisoCamara();
    if (!cargaCamarasVigente(dialogo, generacion)) return;
    const info = pintarListaCamaras(camaras);
    const permisoConcedido = Boolean(trasPermiso) || permiso === "granted";
    const permisoDenegado = !permisoConcedido && permiso === "denied";
    const necesitaPermiso =
      !permisoConcedido && (!info.hayDispositivos || info.hayEtiquetasVacias);
    if (permitir) {
      if (trasPermiso && !info.hayDispositivos) {
        permitir.textContent = texto("js.porteria.reintentar");
        if (permitir.dataset) permitir.dataset.accion = "reintentar";
        permitir.hidden = false;
      } else if (necesitaPermiso) {
        permitir.hidden = false;
      }
    }
    if (!info.hayDispositivos) {
      if (trasPermiso) {
        estadoCamara(texto("js.porteria.ninguna_camara"));
      } else if (permisoDenegado) {
        estadoCamara(texto("js.porteria.sin_permiso_camara"));
      } else if (necesitaPermiso) {
        estadoCamara(texto("js.porteria.permite_ver_camaras"));
      } else {
        estadoCamara(texto("js.porteria.ninguna_camara"));
      }
    } else if (info.hayEtiquetasVacias) {
      const total = select && select.options ? select.options.length - 1 : 0;
      if (permisoDenegado) {
        estadoCamara(texto("js.porteria.sin_permiso_camara"));
      } else if (necesitaPermiso) {
        estadoCamara(
          total === 1
            ? texto("js.porteria.una_camara_con_nombre")
            : texto("js.porteria.varias_camaras_con_nombres", { total: total }),
        );
      } else {
        estadoCamara(
          total === 1
            ? texto("js.porteria.una_camara")
            : texto("js.porteria.varias_camaras", { total: total }),
        );
      }
    } else {
      const total = select && select.options ? select.options.length - 1 : 0;
      estadoCamara(
        total === 1
          ? texto("js.porteria.una_camara")
          : texto("js.porteria.varias_camaras", { total: total }),
      );
    }
    finalizarCarga(form, guardar, puedeGuardarConfiguracion(select));
    enfocarInicial(dialogo);
  }

  // --- Permiso de cámara ---
  function consultarPermisoCamara() {
    // Devuelve "granted"/"denied"/"prompt" o "" si la Permissions API no existe
    // o rechaza la consulta (p. ej. navegadores sin permiso "camera").
    try {
      if (
        typeof navigator === "undefined" ||
        !navigator.permissions ||
        typeof navigator.permissions.query !== "function"
      )
        return Promise.resolve("");
      return navigator.permissions
        .query({ name: "camera" })
        .then(function (estado) {
          return estado && typeof estado.state === "string" ? estado.state : "";
        })
        .catch(function () {
          return "";
        });
    } catch (err) {
      return Promise.resolve("");
    }
  }

  function detenerPistas(stream) {
    if (!stream || typeof stream.getTracks !== "function") return;
    try {
      stream.getTracks().forEach(function (pista) {
        try {
          pista.stop();
        } catch (err) {
          /* pista ya cerrada */
        }
      });
    } catch (err) {
      console.debug("detener pistas de cámara:", err);
    }
  }

  function permisoEnCurso(dialogo) {
    return Boolean(
      dialogo && dialogo.dataset && dialogo.dataset.permisoEnCurso,
    );
  }

  function flujoPermisoVigente(dialogo, generacion, token) {
    return Boolean(
      generacion === generacionCamaras &&
      dialogo &&
      dialogo.open &&
      dialogo.dataset &&
      dialogo.dataset.permisoEnCurso === token,
    );
  }

  async function manejarPermiso(dialogo, permitir, select, guardar, cerrar) {
    if (!permitir || permitir.disabled) return;
    if (permitir.dataset && permitir.dataset.accion === "reintentar") {
      cargarCamaras().catch(function (err) {
        console.error("cargar cámaras:", err);
      });
      return;
    }
    let generacionVigente = generacionCamaras;
    const tokenPermiso = String(++generacionPermiso);
    const form = elemento("config-camara-form");
    if (dialogo.dataset) dialogo.dataset.permisoEnCurso = tokenPermiso;
    permitir.disabled = true;
    if (form && typeof form.setAttribute === "function")
      form.setAttribute("aria-busy", "true");
    if (guardar) guardar.disabled = true;
    estadoCamara(texto("js.porteria.permitiendo_camara"));
    avisoCamara("");
    try {
      if (
        typeof navigator === "undefined" ||
        !navigator.mediaDevices ||
        typeof navigator.mediaDevices.getUserMedia !== "function"
      ) {
        estadoCamara(texto("js.porteria.no_acceder_camara"));
        return;
      }
      const stream = await navigator.mediaDevices.getUserMedia({ video: true });
      if (!flujoPermisoVigente(dialogo, generacionVigente, tokenPermiso)) {
        detenerPistas(stream);
        if (
          dialogo.open &&
          generacionVigente === generacionCamaras &&
          dialogo.dataset &&
          dialogo.dataset.permisoEnCurso === tokenPermiso
        ) {
          estadoCamara(texto("js.porteria.comprobando_camaras"));
        }
        return;
      }
      detenerPistas(stream);
      const promesaCarga = cargarCamaras(true);
      // cargarCamaras incrementa generacionCamaras de forma síncrona; si otra
      // carga la reemplaza después, el finally no debe pisar su estado.
      generacionVigente = generacionCamaras;
      await promesaCarga;
    } catch (err) {
      if (!flujoPermisoVigente(dialogo, generacionVigente, tokenPermiso))
        return;
      console.error("permiso de cámara:", err);
      const nombre = err && err.name ? err.name : "";
      if (nombre === "NotAllowedError" || nombre === "SecurityError") {
        estadoCamara(texto("js.porteria.sin_permiso_camara"));
      } else if (nombre === "NotFoundError") {
        sincronizarPreferencias();
        const preferencias = hayCasillaPreferencias();
        estadoCamara(
          mensajeCompuesto(
            texto("js.porteria.ninguna_camara"),
            preferencias ? texto("js.porteria.guardar_solo_preferencias") : "",
          ),
        );
        permitir.hidden = true;
        if (select) select.disabled = true;
        finalizarCarga(form, guardar, puedeGuardarConfiguracion(select));
        enfocar(cerrar);
      } else {
        // OverconstrainedError, AbortError y fallos de dispositivo no implican
        // falta de permiso: se informa el error genérico y se permite reintentar.
        estadoCamara(texto("js.porteria.no_acceder_camara"));
      }
    } finally {
      // Solo este flujo puede retirar su propio token: uno viejo nunca debe
      // limpiar el token de un flujo nuevo tras cerrar y reabrir el diálogo.
      const esTokenDeEsteFlujo = Boolean(
        dialogo &&
        dialogo.dataset &&
        dialogo.dataset.permisoEnCurso === tokenPermiso,
      );
      const esFlujoVigente =
        esTokenDeEsteFlujo &&
        flujoPermisoVigente(dialogo, generacionVigente, tokenPermiso);
      if (esTokenDeEsteFlujo) delete dialogo.dataset.permisoEnCurso;
      if (esFlujoVigente) {
        if (permitir) permitir.disabled = false;
        if (form && typeof form.setAttribute === "function")
          form.setAttribute("aria-busy", "false");
        actualizarBotonGuardar();
      }
      procesarStoragePendiente();
    }
  }

  // --- Guardar y cerrar ---
  function crearTransaccionPreferencias() {
    const revertirLista = [];
    return {
      aplicar: function (revertir) {
        if (typeof revertir === "function") revertirLista.push(revertir);
      },
      revertir: function () {
        let fallidas = 0;
        const aplicadas = revertirLista.length;
        while (revertirLista.length) {
          const revertirPreferencia = revertirLista.pop();
          let revertida;
          try {
            revertida = revertirPreferencia() !== false;
          } catch (err) {
            console.debug("revertir preferencia:", err);
            revertida = false;
          }
          if (!revertida) fallidas += 1;
        }
        return {
          completa: fallidas === 0,
          fallidas: fallidas,
          aplicadas: aplicadas,
        };
      },
    };
  }

  function resincronizarTrasFallo() {
    restaurarSeleccionCamaraDesdeAlmacen();
    sincronizarPreferencias();
    restablecerEdicionFormulario();
    const restauracion = elemento("config-camara-restauracion-ia");
    if (restauracion) actualizarEstadoRestauracion();
    // Solo se actualiza la marca de restauración cuando su estado efectivo se
    // aplica aquí; si otra preferencia cambió mientras tanto, conserva su
    // marca para que el siguiente evento storage haga carga o liberación.
    // Tras una reversión incompleta las marcas quedan igualmente alineadas
    // con el almacenamiento efectivo; el aviso de reversión incompleta sigue
    // visible y un evento storage posterior reconcilia UI y marcas si el valor
    // efectivo vuelve a cambiar.
    const estadoRestauracion = preferenciaRestauracionActiva() ? "1" : "0";
    if (!restauracion) {
      ultimoEstadoRestauracionStorage = estadoRestauracion;
      restauracionPendienteVisibilidad = "";
    } else if (estadoRestauracion !== ultimoEstadoRestauracionStorage) {
      ultimoEstadoRestauracionStorage = estadoRestauracion;
      if (pestanaOculta()) {
        restauracionPendienteVisibilidad =
          estadoRestauracion === "1" ? "cargar" : "liberar";
      } else {
        restauracionPendienteVisibilidad = "";
        if (estadoRestauracion === "1") {
          cargarRestauracionSiActiva();
        } else {
          liberarModelosRestauracion();
        }
      }
    }
    actualizarMarcaEstabilizacionStorage();
    actualizarBotonGuardar();
  }

  function restauracionForzadaActiva() {
    const api = apiRestauracion();
    if (!api || typeof api.restauracionForzadaActiva !== "function")
      return false;
    try {
      return Boolean(api.restauracionForzadaActiva());
    } catch (err) {
      console.error("leer restauración forzada:", err);
      return false;
    }
  }

  function casillaDeshabilitadaCambiada(casilla, preferenciaActual, ignorar) {
    if (!casilla || ignorar || !casilla.disabled) return false;
    return casilla.checked !== preferenciaActual;
  }

  function manejarEnvio(dialogo, form) {
    const guardar = elemento("config-camara-guardar");
    if (
      permisoEnCurso(dialogo) ||
      (guardar && guardar.disabled) ||
      formularioOcupado(form)
    )
      return;
    const restauracion = elemento("config-camara-restauracion-ia");
    const estabilizacion = elemento("config-camara-estabilizacion");
    const select = elemento("config-camara-select");
    const restauracionForzada = restauracionForzadaActiva();
    const preferenciaActual = restauracion
      ? preferenciaRestauracionActiva()
      : false;
    const preferenciaEstActual = preferenciaEstabilizacionActiva();
    // Una casilla deshabilitada no puede persistirse: si su estado visible
    // difiere del efectivo se avisa y no se cierra el diálogo. La restauración
    // forzada es la única excepción porque su valor no lo gobierna la casilla.
    if (
      casillaDeshabilitadaCambiada(
        restauracion,
        preferenciaActual,
        restauracionForzada,
      )
    ) {
      restablecerEdicionFormulario();
      avisoCamara(texto("js.porteria.restauracion_no_cambiar"), true);
      return;
    }
    if (casillaDeshabilitadaCambiada(estabilizacion, preferenciaEstActual)) {
      restablecerEdicionFormulario();
      avisoCamara(texto("js.porteria.estabilizacion_no_cambiar"), true);
      return;
    }
    const transaccion = crearTransaccionPreferencias();
    if (
      estabilizacion &&
      !estabilizacion.disabled &&
      estabilizacion.checked !== preferenciaEstActual
    ) {
      if (!guardarPreferenciaEstabilizacion(estabilizacion.checked)) {
        const resultado = transaccion.revertir();
        resincronizarTrasFallo();
        avisoCamara(
          texto(
            resultado.completa
              ? "js.porteria.no_guardar_estabilizacion"
              : "js.porteria.reversion_incompleta",
          ),
          true,
        );
        return;
      }
      transaccion.aplicar(function () {
        return guardarPreferenciaEstabilizacion(preferenciaEstActual);
      });
    }
    if (
      restauracion &&
      !restauracionForzada &&
      !restauracion.disabled &&
      restauracion.checked !== preferenciaActual
    ) {
      const resultadoRestauracion = guardarPreferenciaRestauracion(
        restauracion.checked,
      );
      if (resultadoRestauracion === false) {
        const resultado = transaccion.revertir();
        resincronizarTrasFallo();
        avisoCamara(
          texto(
            resultado.completa
              ? "js.porteria.no_guardar_restauracion"
              : "js.porteria.reversion_incompleta",
          ),
          true,
        );
        return;
      }
      if (
        resultadoRestauracion &&
        !esRechazoRestauracionForzada(apiRestauracion(), resultadoRestauracion)
      ) {
        transaccion.aplicar(function () {
          return guardarPreferenciaRestauracion(preferenciaActual);
        });
      }
    }
    const camaraDisponible = Boolean(select && !select.disabled);
    // Con la cámara guardada desaparecida se conserva la preferencia hasta que
    // la persona elija otra cámara; Automática (valor vacío) no la sobrescribe.
    const preferenciaFaltante = Boolean(
      select &&
      select.dataset &&
      select.dataset.camaraGuardadaFaltante === "1" &&
      !select.value,
    );
    // La cámara previa se toma siempre del almacenamiento real (incluida una
    // cámara guardada desaparecida) para que una reversión nunca escriba vacío.
    const camaraPrevia = camaraDisponible ? leerCamaraGuardada() : "";
    if (
      camaraDisponible &&
      !preferenciaFaltante &&
      select.value !== camaraPrevia
    ) {
      if (!guardarCamaraSeleccionada(select.value)) {
        const resultado = transaccion.revertir();
        resincronizarTrasFallo();
        avisoCamara(
          texto(
            resultado.completa
              ? "js.porteria.no_guardar_preferencia"
              : "js.porteria.reversion_incompleta",
          ),
          true,
        );
        return;
      }
      transaccion.aplicar(function () {
        return guardarCamaraSeleccionada(camaraPrevia);
      });
    }
    restablecerEdicionFormulario();
    sincronizarPreferencias();
    actualizarBotonGuardar();
    actualizarEstadoRestauracion();
    cerrarDialogo(dialogo);
  }

  function alCerrarDialogo(dialogo) {
    cancelarRecargaCamarasDiferida();
    generacionCamaras += 1;
    invalidarRestauracion(true);
    limpiarStoragePendiente();
    if (dialogo && dialogo.dataset) {
      dialogo.dataset.focoListo = "0";
      delete dialogo.dataset.permisoEnCurso;
    }
    const form = elemento("config-camara-form");
    if (form && typeof form.setAttribute === "function")
      form.setAttribute("aria-busy", "false");
    restablecerEdicionFormulario();
    sincronizarPreferencias();
    const disparador = ultimoDisparador;
    ultimoDisparador = null;
    if (disparador && disparador.isConnected) {
      let visible = true;
      if (typeof disparador.getClientRects === "function") {
        try {
          visible = disparador.getClientRects().length > 0;
        } catch (err) {
          visible = false;
        }
      }
      if (visible && enfocar(disparador)) return;
    }
    const toggle = elemento("menu-toggle");
    if (enfocar(toggle)) return;
    enfocar(elemento("config-camara-cerrar"));
  }

  function cerrarDialogo(dialogo) {
    if (!dialogo) return;
    cancelarRecargaCamarasDiferida();
    const estabaAbierto = Boolean(dialogo.open);
    if (estabaAbierto) {
      generacionCamaras += 1;
      invalidarRestauracion(true);
      limpiarStoragePendiente();
    }
    if (typeof dialogo.close === "function") {
      try {
        dialogo.close();
        return;
      } catch (err) {
        console.debug("cerrar diálogo:", err);
      }
    }
    if (estabaAbierto || dialogo.open) {
      dialogo.open = false;
      alCerrarDialogo(dialogo);
    }
  }

  function mostrarModal(dialogo) {
    if (typeof dialogo.showModal === "function") {
      try {
        dialogo.showModal();
        return;
      } catch (err) {
        if (dialogo.open) return;
        console.debug("showModal:", err);
      }
    }
    dialogo.open = true;
  }

  function cerrarMenuFlotanteSeguro() {
    let cerrado = false;
    try {
      if (window && typeof window.cerrarMenuFlotante === "function") {
        window.cerrarMenuFlotante();
        cerrado = true;
      }
    } catch (err) {
      console.debug("cerrar menú flotante:", err);
    }
    if (!cerrado) {
      try {
        if (typeof cerrarMenuFlotante === "function") {
          cerrarMenuFlotante();
          cerrado = true;
        }
      } catch (err) {
        console.debug("cerrar menú flotante:", err);
      }
    }
    if (cerrado) return;
    try {
      const menu =
        typeof document.querySelector === "function"
          ? document.querySelector(".menu-flotante.abierto")
          : null;
      if (!menu) return;
      if (menu.classList && typeof menu.classList.remove === "function") {
        menu.classList.remove("abierto");
      }
      const toggle =
        typeof menu.querySelector === "function"
          ? menu.querySelector("#menu-toggle")
          : null;
      if (toggle && typeof toggle.setAttribute === "function") {
        toggle.setAttribute("aria-expanded", "false");
      }
    } catch (err) {
      console.debug("cerrar menú flotante:", err);
    }
  }

  // --- Apertura ---
  function abrirDialogo() {
    const dialogo = elemento("dialogo-config-camara");
    if (!dialogo || dialogo.open) return;
    cancelarRecargaCamarasDiferida();
    prepararDialogo(dialogo);
    invalidarRestauracion(true);
    limpiarStoragePendiente();
    actualizarMarcasStorage();
    cerrarMenuFlotanteSeguro();
    capturarTextoRestauracion();
    avisoCamara("");
    if (dialogo.dataset) {
      dialogo.dataset.focoListo = "0";
      delete dialogo.dataset.permisoEnCurso;
    }
    restablecerEdicionFormulario();
    mostrarModal(dialogo);
    const guardar = elemento("config-camara-guardar");
    if (guardar) guardar.disabled = true;
    const restauracion = elemento("config-camara-restauracion-ia");
    if (!restauracion) {
      sincronizarPreferencias();
      cargarCamaras().catch(function (err) {
        console.error("cargar cámaras:", err);
      });
      return;
    }
    sincronizarPreferencias();
    if (apiRestauracion()) {
      actualizarEstadoRestauracion();
      cargarCamaras().catch(function (err) {
        console.error("cargar cámaras:", err);
      });
      return;
    }
    // El módulo de restauración se descarga al abrir el diálogo solo cuando
    // existe la casilla de restauración; /developer no la muestra.
    const promesa = cargarModuloRestauracion();
    const generacionApertura = generacionRestauracion;
    const continuarApertura = function () {
      if (!dialogo.open || generacionApertura !== generacionRestauracion)
        return;
      actualizarEstadoRestauracion();
      sincronizarPreferencias();
      return cargarCamaras();
    };
    promesa
      .then(
        function (api) {
          if (!api) return;
          return continuarApertura();
        },
        function (err) {
          console.error("cargar restauración:", err);
          return continuarApertura();
        },
      )
      .catch(function (err) {
        console.error("cargar cámaras:", err);
      });
  }

  function abrir() {
    abrirDialogo();
  }

  function cerrar() {
    const dialogo = elemento("dialogo-config-camara");
    if (!dialogo) return;
    cerrarDialogo(dialogo);
  }

  // --- Eventos globales ---
  function pestanaOculta() {
    try {
      if (typeof document === "undefined") return false;
      if (typeof document.hidden === "boolean" && document.hidden) return true;
      return document.visibilityState === "hidden";
    } catch (err) {
      return false;
    }
  }

  function reanudarRestauracionAlVisible() {
    if (pestanaOculta()) return;
    if (!restauracionPendienteVisibilidad) return;
    const pendiente = restauracionPendienteVisibilidad;
    restauracionPendienteVisibilidad = "";
    const dialogo = elemento("dialogo-config-camara");
    const abierto = Boolean(dialogo && dialogo.open);
    // La acción diferida pertenece al diálogo abierto que la programó; si se
    // cerró o reabrió mientras la pestaña estaba oculta ya no aplica.
    if (!abierto) return;
    const restauracion = elemento("config-camara-restauracion-ia");
    if (!restauracion) return;
    const activa = preferenciaRestauracionActiva();
    const esperada = activa ? "cargar" : "liberar";
    // Si la preferencia efectiva cambió después de diferir la acción, no se
    // ejecuta una carga o liberación obsoleta; solo se refresca el estado.
    if (pendiente !== esperada) {
      actualizarEstadoRestauracion();
      actualizarBotonGuardar();
      return;
    }
    if (activa) {
      cargarRestauracionSiActiva();
    } else {
      liberarModelosRestauracion();
      actualizarEstadoRestauracion();
    }
    actualizarBotonGuardar();
  }

  function limpiarStoragePendiente() {
    storagePendienteCamara = false;
    storagePendienteRestauracion = false;
    storagePendienteEstabilizacion = false;
  }

  function hayStoragePendiente() {
    return (
      storagePendienteCamara ||
      storagePendienteRestauracion ||
      storagePendienteEstabilizacion
    );
  }

  function aplicarCambiosStorage(
    dialogo,
    esCamara,
    esRestauracion,
    esEstabilizacion,
  ) {
    const restauracion = elemento("config-camara-restauracion-ia");
    const estabilizacion = elemento("config-camara-estabilizacion");
    const abierto = Boolean(dialogo && dialogo.open);
    if (esCamara) sincronizarCamaraDesdeAlmacen();
    // Con el diálogo cerrado no se toca el DOM, no se inyecta el módulo y no
    // se liberan modelos; se refrescan las marcas desde el estado efectivo
    // para que el primer evento al reabrir no compare contra valores viejos.
    if (!abierto) {
      restauracionPendienteVisibilidad = "";
      actualizarMarcasStorage();
      return;
    }
    if (!restauracion) restauracionPendienteVisibilidad = "";
    if (!restauracion && !estabilizacion) {
      // Sin casillas no hay DOM que resincronizar, pero las marcas deben quedar
      // al día para que un cambio posterior en esta misma pestaña no se omita.
      actualizarMarcasStorage();
      actualizarBotonGuardar();
      return;
    }
    if (restauracion && esRestauracion) {
      const activa = preferenciaRestauracionActiva();
      const estado = activa ? "1" : "0";
      if (estado !== ultimoEstadoRestauracionStorage) {
        ultimoEstadoRestauracionStorage = estado;
        actualizarEstadoRestauracion();
        if (!restauracion.dataset || !restauracion.dataset.editado) {
          sincronizarRestauracion();
        }
        if (pestanaOculta()) {
          // En pestaña oculta solo se actualizan marcas y etiquetas; la carga
          // pesada o liberación de modelos se difiere a visibilitychange.
          restauracionPendienteVisibilidad = activa ? "cargar" : "liberar";
        } else {
          restauracionPendienteVisibilidad = "";
          if (activa) {
            cargarRestauracionSiActiva();
          } else {
            liberarModelosRestauracion();
          }
        }
      }
    }
    if (estabilizacion && esEstabilizacion) {
      const activaEst = preferenciaEstabilizacionActiva();
      const estadoEst = activaEst ? "1" : "0";
      if (estadoEst !== ultimoEstadoEstabilizacionStorage) {
        ultimoEstadoEstabilizacionStorage = estadoEst;
        if (!estabilizacion.dataset || !estabilizacion.dataset.editado) {
          sincronizarEstabilizacion();
        }
      }
    }
    actualizarBotonGuardar();
  }

  function procesarStoragePendiente() {
    if (!hayStoragePendiente()) return;
    const dialogo = elemento("dialogo-config-camara");
    if (!dialogo || !dialogo.open) {
      limpiarStoragePendiente();
      return;
    }
    const form = elemento("config-camara-form");
    const ocupadoFormulario = formularioOcupado(form);
    if (permisoEnCurso(dialogo) || ocupadoFormulario) return;
    const esCamara = storagePendienteCamara;
    const esRestauracion = storagePendienteRestauracion;
    const esEstabilizacion = storagePendienteEstabilizacion;
    limpiarStoragePendiente();
    aplicarCambiosStorage(dialogo, esCamara, esRestauracion, esEstabilizacion);
  }

  function manejarStorage(evento) {
    const e = evento || {};
    const almacen = almacenLocalSeguro();
    // Sin almacenamiento local accesible no se puede comparar el origen del
    // evento; se evita aplicar cambios de DOM o cargar/liberar módulos.
    if (!almacen) return;
    try {
      if (e.storageArea && e.storageArea !== almacen) return;
    } catch (err) {
      return;
    }
    const claveEst = claveEstabilizacionActual();
    const esLimpieza = e.key === null;
    let esCamara = esLimpieza || e.key === CLAVE_CAMARA;
    let esRestauracion = esLimpieza || e.key === claveRestauracionActual();
    let esEstabilizacion =
      esLimpieza || (Boolean(claveEst) && e.key === claveEst);
    const dialogo = elemento("dialogo-config-camara");
    const abierto = Boolean(dialogo && dialogo.open);
    if (!esCamara && !esRestauracion && !esEstabilizacion) {
      if (!abierto) {
        limpiarStoragePendiente();
        return;
      }
      // Un evento de otra clave no descarta cambios relevantes ya diferidos:
      // si el diálogo sigue ocupado se conservan y, si ya está libre, se
      // aplican ahora junto con el resto de pendientes.
      if (!hayStoragePendiente()) return;
    }
    if (abierto) {
      const form = elemento("config-camara-form");
      // Mientras hay un permiso o una carga/guardado en curso no se toca el
      // DOM del diálogo ni se cargan/liberan módulos; se recuerda el cambio
      // por clave para reaplicarlo al terminar el flujo en curso.
      if (permisoEnCurso(dialogo) || formularioOcupado(form)) {
        if (esCamara) storagePendienteCamara = true;
        if (esRestauracion) storagePendienteRestauracion = true;
        if (esEstabilizacion) storagePendienteEstabilizacion = true;
        return;
      }
      esCamara = esCamara || storagePendienteCamara;
      esRestauracion = esRestauracion || storagePendienteRestauracion;
      esEstabilizacion = esEstabilizacion || storagePendienteEstabilizacion;
    }
    limpiarStoragePendiente();
    aplicarCambiosStorage(dialogo, esCamara, esRestauracion, esEstabilizacion);
  }

  function cancelarRecargaCamarasDiferida() {
    if (temporizadorDeviceChange === null) return;
    if (typeof clearTimeout === "function")
      clearTimeout(temporizadorDeviceChange);
    temporizadorDeviceChange = null;
  }

  function manejarDeviceChange() {
    const dialogo = elemento("dialogo-config-camara");
    if (!dialogo || !dialogo.open) {
      cancelarRecargaCamarasDiferida();
      return;
    }
    if (permisoEnCurso(dialogo)) return;
    const form = elemento("config-camara-form");
    if (formularioOcupado(form)) return;
    // Agrupa ráfagas de devicechange en una sola recarga; captura la
    // generación para descartar el aviso si el diálogo se cierra o ya hubo
    // otra carga de cámaras vigente.
    if (
      temporizadorDeviceChange !== null &&
      typeof clearTimeout === "function"
    ) {
      clearTimeout(temporizadorDeviceChange);
    }
    const generacion = generacionCamaras;
    temporizadorDeviceChange = setTimeout(function () {
      temporizadorDeviceChange = null;
      const actual = elemento("dialogo-config-camara");
      if (!actual || !actual.open || generacion !== generacionCamaras) return;
      if (permisoEnCurso(actual)) return;
      const formActual = elemento("config-camara-form");
      if (formularioOcupado(formActual)) return;
      cargarCamaras().catch(function (err) {
        console.error("recargar cámaras:", err);
      });
    }, MS_DEVICECHANGE);
  }

  function instalarGlobales() {
    if (globalesInstaladas) return;
    globalesInstaladas = true;
    if (
      typeof window === "undefined" ||
      typeof window.addEventListener !== "function"
    )
      return;
    window.addEventListener("storage", manejarStorage);
    try {
      if (
        typeof document !== "undefined" &&
        typeof document.addEventListener === "function"
      ) {
        document.addEventListener("visibilitychange", function () {
          reanudarRestauracionAlVisible();
        });
      }
    } catch (err) {
      console.debug("visibilitychange:", err);
    }
    try {
      if (
        typeof navigator !== "undefined" &&
        navigator.mediaDevices &&
        typeof navigator.mediaDevices.addEventListener === "function"
      ) {
        navigator.mediaDevices.addEventListener(
          "devicechange",
          manejarDeviceChange,
        );
      }
    } catch (err) {
      console.debug("devicechange:", err);
    }
  }

  function instalarDelegacion() {
    if (delegacionInstalada) return;
    if (
      typeof document === "undefined" ||
      typeof document.addEventListener !== "function"
    )
      return;
    delegacionInstalada = true;
    document.addEventListener("click", function (evento) {
      const objetivo = evento ? evento.target : null;
      let boton = null;
      if (objetivo && typeof objetivo.closest === "function") {
        try {
          boton = objetivo.closest("[data-abrir-config-camara]");
        } catch (err) {
          boton = null;
        }
      }
      if (!boton) return;
      ultimoDisparador = boton;
      abrirDialogo();
    });
  }

  function prepararDialogo(dialogo) {
    if (!dialogo) return;
    if (dialogo.dataset && dialogo.dataset.configCamaraInicializada === "1")
      return;
    if (dialogo.dataset) dialogo.dataset.configCamaraInicializada = "1";
    const cerrarBoton = elemento("config-camara-cerrar");
    const cancelar = elemento("config-camara-cancelar");
    const form = elemento("config-camara-form");
    const select = elemento("config-camara-select");
    const permitir = elemento("config-camara-permitir");
    const restauracion = elemento("config-camara-restauracion-ia");
    const estabilizacion = elemento("config-camara-estabilizacion");
    if (restauracion && typeof restauracion.addEventListener === "function") {
      restauracion.addEventListener("change", function () {
        if (restauracion.dataset) restauracion.dataset.editado = "1";
        actualizarBotonGuardar();
      });
    }
    if (
      estabilizacion &&
      typeof estabilizacion.addEventListener === "function"
    ) {
      estabilizacion.addEventListener("change", function () {
        if (estabilizacion.dataset) estabilizacion.dataset.editado = "1";
        actualizarBotonGuardar();
      });
    }
    if (cerrarBoton && typeof cerrarBoton.addEventListener === "function") {
      cerrarBoton.addEventListener("click", function () {
        cerrarDialogo(dialogo);
      });
    }
    if (cancelar && typeof cancelar.addEventListener === "function") {
      cancelar.addEventListener("click", function () {
        cerrarDialogo(dialogo);
      });
    }
    if (select && typeof select.addEventListener === "function") {
      select.addEventListener("change", function () {
        // Elegir otra cámara (o Automática) habilita guardar la preferencia.
        if (select.dataset) {
          select.dataset.editado = "1";
          delete select.dataset.camaraGuardadaFaltante;
        }
        avisoCamara("");
        actualizarBotonGuardar();
      });
    }
    if (form && typeof form.addEventListener === "function") {
      form.addEventListener("submit", function (evento) {
        if (evento && typeof evento.preventDefault === "function")
          evento.preventDefault();
        manejarEnvio(dialogo, form);
      });
    }
    if (permitir && typeof permitir.addEventListener === "function") {
      permitir.addEventListener("click", function () {
        manejarPermiso(
          dialogo,
          permitir,
          select,
          elemento("config-camara-guardar"),
          cerrarBoton,
        ).catch(function (err) {
          console.error("permiso de cámara:", err);
        });
      });
    }
    if (typeof dialogo.addEventListener === "function") {
      dialogo.addEventListener("click", function (evento) {
        // Cierre de fondo (backdrop): solo si el clic apunta al propio <dialog>
        // y cae fuera de un rectángulo medible; así no se cierra con clics
        // internos ni cuando el navegador no expone coordenadas/medidas.
        if (!evento || evento.target !== dialogo) return;
        if (typeof dialogo.getBoundingClientRect !== "function") return;
        let rect;
        try {
          rect = dialogo.getBoundingClientRect();
        } catch (err) {
          return;
        }
        if (!rect || !(rect.right > rect.left) || !(rect.bottom > rect.top))
          return;
        if (
          typeof evento.clientX !== "number" ||
          typeof evento.clientY !== "number"
        )
          return;
        const fuera =
          evento.clientX < rect.left ||
          evento.clientX > rect.right ||
          evento.clientY < rect.top ||
          evento.clientY > rect.bottom;
        if (fuera) cerrarDialogo(dialogo);
      });
      // Escape lo gestiona el evento nativo cancel de <dialog>; el listener
      // close devuelve el foco al disparador visible o al menú.
      dialogo.addEventListener("cancel", function (evento) {
        if (evento && typeof evento.preventDefault === "function")
          evento.preventDefault();
        cerrarDialogo(dialogo);
      });
      dialogo.addEventListener("close", function () {
        alCerrarDialogo(dialogo);
      });
    }
  }

  function inicializar() {
    capturarTextoRestauracion();
    actualizarMarcasStorage();
    instalarDelegacion();
    instalarGlobales();
    const dialogo = elemento("dialogo-config-camara");
    if (dialogo) prepararDialogo(dialogo);
    sincronizarPreferencias();
    actualizarEstadoRestauracion();
  }

  window.ConfiguracionCamara = {
    inicializar: inicializar,
    abrir: abrir,
    cerrar: cerrar,
  };

  // Los listeners globales y la delegación de apertura se instalan al cargar
  // el script (idempotentes) para que un clic antes de DOMContentLoaded abra
  // el diálogo con sus listeners de envío/cierre ya preparados.
  instalarDelegacion();
  instalarGlobales();

  // Auto-inicialización idempotente tras el DOM listo: los scripts de página
  // diferidos ya corrieron cuando se dispara DOMContentLoaded.
  if (
    typeof document !== "undefined" &&
    document.readyState === "loading" &&
    typeof document.addEventListener === "function"
  ) {
    document.addEventListener("DOMContentLoaded", function () {
      inicializar();
    });
  } else {
    inicializar();
  }
})();
