// Diálogo compartido de configuración de cámara: portería, paquetes, developer,
// soporte e historial usan este controlador y el mismo partial de plantilla.
// La preferencia de cámara y las de estabilización/restauración son del
// dispositivo/navegador; el diálogo solo toca las casillas que estén presentes.
(function () {
  "use strict";

  var CLAVE_CAMARA = "vie_camara_id";
  var CLAVE_RESTAURACION_IA = "vie_restauracion_ia";
  var CLAVE_ESTABILIZACION = "vie_estabilizacion_imagen";
  var RUTA_MODULO_RESTAURACION = "/static/js/restauracion_barras.js";
  var MS_CARGA_SCRIPT = 10000;

  var generacionCamaras = 0;
  var ultimoDisparador = null;
  var delegacionInstalada = false;
  var globalesInstaladas = false;
  var textoRestauracionInicial = "";
  var textoRestauracionCapturado = false;
  var promesaRestauracion = null;
  var falloRestauracion = false;

  function elemento(id) {
    if (typeof document === "undefined" || typeof document.getElementById !== "function") return null;
    return document.getElementById(id);
  }

  // tSeguro puede faltar en contextos de prueba; se evita romper el diálogo.
  function texto(clave, datos) {
    try {
      if (window && typeof window.tSeguro === "function") {
        var valor = window.tSeguro(clave, datos);
        if (valor !== undefined && valor !== null) return String(valor);
      }
    } catch (err) {
      console.debug("tSeguro:", err);
    }
    try {
      if (window && typeof window.t === "function") {
        var alterno = window.t(clave, datos);
        if (alterno !== undefined && alterno !== null) return String(alterno);
      }
    } catch (err) {
      console.debug("t:", err);
    }
    return clave;
  }

  function almacenLocal() {
    try {
      if (typeof window !== "undefined" && window.localStorage) return window.localStorage;
    } catch (err) { /* almacenamiento bloqueado */ }
    try {
      if (typeof localStorage !== "undefined") return localStorage;
    } catch (err) { /* almacenamiento bloqueado */ }
    return null;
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
    var modulo = window.CamaraDispositivo;
    if (modulo && typeof modulo.leerCamaraGuardada === "function") {
      return modulo.leerCamaraGuardada();
    }
    try {
      var almacen = almacenLocal();
      return almacen ? (almacen.getItem(CLAVE_CAMARA) || "") : "";
    } catch (err) {
      console.error("leer preferencia de cámara:", err);
      return "";
    }
  }

  function guardarCamaraSeleccionada(deviceId) {
    var valor = deviceId === null || deviceId === undefined ? "" : String(deviceId);
    var modulo = window.CamaraDispositivo;
    if (modulo && typeof modulo.guardarCamaraSeleccionada === "function") {
      return Boolean(modulo.guardarCamaraSeleccionada(valor));
    }
    try {
      var almacen = almacenLocal();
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
    var api = window.EstabilizacionImagen;
    if (api && typeof api.estabilizacionActiva === "function"
      && typeof api.guardarEstabilizacion === "function") {
      return api;
    }
    return null;
  }

  function claveEstabilizacionActual() {
    var api = apiEstabilizacion();
    if (api && typeof api.CLAVE_ESTABILIZACION === "string" && api.CLAVE_ESTABILIZACION) {
      return api.CLAVE_ESTABILIZACION;
    }
    return CLAVE_ESTABILIZACION;
  }

  function preferenciaEstabilizacionActiva() {
    var api = apiEstabilizacion();
    if (!api) return false;
    try {
      return Boolean(api.estabilizacionActiva());
    } catch (err) {
      console.error("leer preferencia de estabilización:", err);
      return false;
    }
  }

  function guardarPreferenciaEstabilizacion(activa) {
    var api = apiEstabilizacion();
    if (!api) return false;
    try {
      return Boolean(api.guardarEstabilizacion(Boolean(activa)));
    } catch (err) {
      console.error("guardar preferencia de estabilización:", err);
      return false;
    }
  }

  // --- Restauración experimental con IA ---
  function apiRestauracion() {
    var api = window.RestauracionBarras;
    if (!api) return null;
    var tieneLectura = typeof api.restauracionIaActiva === "function";
    var tieneGuardado = typeof api.guardarRestauracionIa === "function";
    var tieneClave = typeof api.CLAVE_RESTAURACION_IA === "string";
    var tieneTexto = typeof api.textoRestauracionDesactivada === "function"
      || typeof api.TEXTO_RESTAURACION_DESACTIVADA === "string";
    var tieneLiberacion = typeof api.liberarModelosCargados === "function";
    return tieneLectura && tieneGuardado && tieneClave && tieneTexto && tieneLiberacion ? api : null;
  }

  function claveRestauracionActual() {
    var api = apiRestauracion();
    return api && typeof api.CLAVE_RESTAURACION_IA === "string" && api.CLAVE_RESTAURACION_IA
      ? api.CLAVE_RESTAURACION_IA
      : CLAVE_RESTAURACION_IA;
  }

  function preferenciaRestauracionActiva() {
    var api = apiRestauracion();
    if (api) {
      try {
        return Boolean(api.restauracionIaActiva());
      } catch (err) {
        console.error("leer preferencia de restauración:", err);
        return false;
      }
    }
    try {
      var almacen = almacenLocal();
      return Boolean(almacen && almacen.getItem(claveRestauracionActual()) === "1");
    } catch (err) {
      return false;
    }
  }

  function guardarPreferenciaRestauracion(activa) {
    var api = apiRestauracion();
    if (!api) {
      console.error("guardar preferencia de restauración: módulo no disponible");
      return false;
    }
    var escrito = false;
    try {
      escrito = Boolean(api.guardarRestauracionIa(Boolean(activa)));
    } catch (err) {
      console.error("guardar preferencia de restauración:", err);
      return false;
    }
    if (!escrito) return false;
    if (!activa && typeof api.liberarModelosCargados === "function") {
      try {
        api.liberarModelosCargados();
      } catch (err) {
        console.debug("liberar modelos de restauración:", err);
      }
    }
    actualizarEstadoRestauracion();
    return true;
  }

  function capturarTextoRestauracion() {
    if (textoRestauracionCapturado) return;
    var estado = elemento("estado-restauracion");
    if (!estado) return;
    textoRestauracionCapturado = true;
    textoRestauracionInicial = String(estado.textContent || "").trim();
  }

  function urlModuloRestauracionValida(url) {
    if (!url || typeof url !== "string") return "";
    try {
      if (typeof URL === "function") {
        var base = "http://localhost";
        try {
          if (window.location && window.location.origin) base = window.location.origin;
        } catch (err) { /* origen por defecto */ }
        var destino = new URL(url, base + "/");
        if (destino.origin !== base) return "";
        if (destino.pathname !== RUTA_MODULO_RESTAURACION) return "";
        return destino.pathname + destino.search;
      }
    } catch (err) {
      return "";
    }
    if (url.indexOf(RUTA_MODULO_RESTAURACION) === 0) return url;
    return "";
  }

  function cargarScript(url, opciones) {
    opciones = opciones || {};
    var validar = typeof opciones.validar === "function" ? opciones.validar : null;
    var errorInvalido = opciones.errorInvalido || texto("js.porteria.script_no_disponible");
    return new Promise(function (resolver, rechazar) {
      var script = document.createElement("script");
      var terminado = false;
      var temporizador = null;
      function limpiar() {
        if (temporizador !== null && typeof clearTimeout === "function") clearTimeout(temporizador);
        script.onload = null;
        script.onerror = null;
      }
      function retirar() {
        if (typeof script.remove === "function") script.remove();
        else if (script.parentNode && typeof script.parentNode.removeChild === "function") {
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
      var contenedor = document.head || document.body || document.documentElement;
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

  function cargarModuloRestauracion() {
    var api = apiRestauracion();
    if (api) return Promise.resolve(api);
    if (promesaRestauracion) return promesaRestauracion;
    var estado = elemento("estado-restauracion");
    var url = urlModuloRestauracionValida(
      estado && estado.dataset ? estado.dataset.moduloRestauracion : ""
    );
    if (!url) {
      falloRestauracion = true;
      actualizarEstadoRestauracion();
      return Promise.reject(new Error(texto("js.porteria.modulo_url_invalida")));
    }
    promesaRestauracion = cargarScript(url, {
      validar: function () { return Boolean(apiRestauracion()); },
      errorInvalido: texto("js.porteria.modulo_no_disponible"),
    }).then(function () {
      falloRestauracion = false;
      return apiRestauracion();
    }).catch(function (err) {
      promesaRestauracion = null;
      falloRestauracion = true;
      actualizarEstadoRestauracion();
      throw err;
    });
    return promesaRestauracion;
  }

  function cargarRestauracionSiActiva() {
    if (!preferenciaRestauracionActiva()) return Promise.resolve("");
    return cargarModuloRestauracion().then(function () {
      actualizarEstadoRestauracion();
      return "";
    }).catch(function (err) {
      console.error("cargar restauración:", err);
      actualizarEstadoRestauracion();
      return texto("js.porteria.restauracion_no_disponible");
    });
  }

  function actualizarEstadoRestauracion() {
    var checkbox = elemento("config-camara-restauracion-ia");
    if (!checkbox) return;
    var estado = elemento("estado-restauracion");
    if (!estado) return;
    capturarTextoRestauracion();
    var api = apiRestauracion();
    var activa = preferenciaRestauracionActiva();
    if (api) falloRestauracion = false;
    if (falloRestauracion && activa) {
      estado.hidden = false;
      estado.textContent = texto("js.porteria.restauracion_no_disponible");
      return;
    }
    var textoApi = api && typeof api.textoRestauracionDesactivada === "function"
      ? api.textoRestauracionDesactivada()
      : (api && typeof api.TEXTO_RESTAURACION_DESACTIVADA === "string"
        ? api.TEXTO_RESTAURACION_DESACTIVADA
        : "");
    var base = textoApi || textoRestauracionInicial;
    estado.textContent = base;
    estado.hidden = activa || !base;
  }

  // --- Sincronización de controles (solo donde existen) ---
  function sincronizarRestauracion() {
    var checkbox = elemento("config-camara-restauracion-ia");
    if (!checkbox) return;
    var api = apiRestauracion();
    checkbox.disabled = !api;
    checkbox.checked = preferenciaRestauracionActiva();
    if (checkbox.dataset) delete checkbox.dataset.editado;
  }

  function sincronizarEstabilizacion() {
    var checkbox = elemento("config-camara-estabilizacion");
    if (!checkbox) return;
    var api = apiEstabilizacion();
    checkbox.disabled = !api;
    checkbox.checked = api ? preferenciaEstabilizacionActiva() : false;
    if (checkbox.dataset) delete checkbox.dataset.editado;
    var aviso = elemento("config-camara-estabilizacion-sin-modulo");
    if (aviso) aviso.hidden = Boolean(api);
  }

  function sincronizarPreferencias() {
    sincronizarRestauracion();
    sincronizarEstabilizacion();
  }

  function hayCasillaRestauracion() {
    var checkbox = elemento("config-camara-restauracion-ia");
    return Boolean(checkbox && !checkbox.disabled && apiRestauracion());
  }

  function hayCasillaEstabilizacion() {
    var checkbox = elemento("config-camara-estabilizacion");
    return Boolean(checkbox && !checkbox.disabled && apiEstabilizacion());
  }

  function hayCasillaPreferencias() {
    return hayCasillaRestauracion() || hayCasillaEstabilizacion();
  }

  // --- Estados y avisos del diálogo ---
  function estadoCamara(textoEstado) {
    var estado = elemento("config-camara-estado");
    if (estado) estado.textContent = textoEstado || "";
  }

  function avisoCamara(mensaje, esError) {
    var aviso = elemento("config-camara-aviso");
    if (!aviso) return;
    var contenido = mensaje || "";
    aviso.textContent = contenido;
    aviso.hidden = !contenido;
    if (aviso.classList && typeof aviso.classList.toggle === "function") {
      aviso.classList.toggle("error", Boolean(contenido && esError));
      aviso.classList.toggle("alerta", Boolean(contenido && !esError));
    }
  }

  function agregarOpcion(select, valor, etiqueta) {
    var opcion = document.createElement("option");
    opcion.value = valor;
    opcion.textContent = etiqueta;
    select.appendChild(opcion);
  }

  function pintarListaCamaras(camaras) {
    var select = elemento("config-camara-select");
    if (!select) return { hayDispositivos: false, hayEtiquetasVacias: false };
    select.replaceChildren();
    agregarOpcion(select, "", texto("config_camara.automatica"));
    var guardada = leerCamaraGuardada();
    var encontrada = !guardada;
    var hayEtiquetasVacias = false;
    camaras.forEach(function (camara, indice) {
      if (!camara || !camara.deviceId) return;
      if (!camara.label) hayEtiquetasVacias = true;
      agregarOpcion(
        select,
        camara.deviceId,
        camara.label || texto("js.porteria.camara_n", { indice: indice + 1 })
      );
      if (camara.deviceId === guardada) encontrada = true;
    });
    var hayDispositivos = select.options ? select.options.length > 1 : false;
    if (guardada && !encontrada) {
      select.value = "";
      if (select.dataset) select.dataset.camaraGuardadaFaltante = "1";
      avisoCamara(texto("js.porteria.camara_guardada_no_disponible"));
    } else {
      if (select.dataset) delete select.dataset.camaraGuardadaFaltante;
      select.value = encontrada ? guardada : "";
    }
    select.disabled = !hayDispositivos;
    return { hayDispositivos: hayDispositivos, hayEtiquetasVacias: hayEtiquetasVacias };
  }

  function finalizarCarga(form, guardar, puedeGuardar) {
    if (form && typeof form.setAttribute === "function") form.setAttribute("aria-busy", "false");
    if (guardar) guardar.disabled = !puedeGuardar;
  }

  function enfocarInicial(dialogo) {
    if (!dialogo || !dialogo.open) return;
    var select = elemento("config-camara-select");
    var permitir = elemento("config-camara-permitir");
    var cerrar = elemento("config-camara-cerrar");
    var foco = select && !select.disabled
      ? select
      : ((permitir && !permitir.hidden) ? permitir : cerrar);
    var activo = typeof document !== "undefined" ? document.activeElement : null;
    var dentro = Boolean(
      activo
      && typeof document !== "undefined"
      && activo !== document.body
      && typeof dialogo.contains === "function"
      && dialogo.contains(activo)
    );
    if (dialogo.dataset && dialogo.dataset.focoListo === "1" && dentro) return;
    if (dialogo.dataset) dialogo.dataset.focoListo = "1";
    enfocar(foco);
  }

  async function cargarCamaras(trasPermiso) {
    var dialogo = elemento("dialogo-config-camara");
    if (!dialogo || !dialogo.open) return;
    var generacion = ++generacionCamaras;
    var form = elemento("config-camara-form");
    var select = elemento("config-camara-select");
    var permitir = elemento("config-camara-permitir");
    var guardar = elemento("config-camara-guardar");
    if (form && typeof form.setAttribute === "function") form.setAttribute("aria-busy", "true");
    if (select) {
      select.replaceChildren();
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
    if (typeof navigator === "undefined" || !navigator.mediaDevices
      || typeof navigator.mediaDevices.enumerateDevices !== "function") {
      sincronizarPreferencias();
      estadoCamara(texto("js.porteria.camara_requiere_https")
        + (hayCasillaPreferencias() ? texto("js.porteria.guardar_solo_preferencias") : ""));
      finalizarCarga(form, guardar, hayCasillaPreferencias());
      return;
    }
    var camaras;
    try {
      camaras = (await navigator.mediaDevices.enumerateDevices()).filter(function (dispositivo) {
        return dispositivo && dispositivo.kind === "videoinput";
      });
    } catch (err) {
      console.error("enumerar cámaras:", err);
      if (generacion !== generacionCamaras || !dialogo.open) return;
      sincronizarPreferencias();
      estadoCamara(texto("js.porteria.no_acceder_camara")
        + (hayCasillaPreferencias() ? texto("js.porteria.guardar_solo_preferencias") : ""));
      if (permitir) {
        permitir.textContent = texto("js.porteria.reintentar");
        if (permitir.dataset) permitir.dataset.accion = "reintentar";
        permitir.hidden = false;
      }
      finalizarCarga(form, guardar, hayCasillaPreferencias());
      return;
    }
    if (generacion !== generacionCamaras || !dialogo.open) return;
    var info = pintarListaCamaras(camaras);
    var faltaPermiso = !info.hayDispositivos || info.hayEtiquetasVacias;
    if (permitir) {
      if (trasPermiso && !info.hayDispositivos) {
        permitir.textContent = texto("js.porteria.reintentar");
        if (permitir.dataset) permitir.dataset.accion = "reintentar";
        permitir.hidden = false;
      } else if (faltaPermiso) {
        permitir.hidden = false;
      }
    }
    if (!info.hayDispositivos) {
      estadoCamara(trasPermiso
        ? texto("js.porteria.ninguna_camara")
        : texto("js.porteria.permite_ver_camaras"));
    } else if (info.hayEtiquetasVacias) {
      var totalConNombres = select && select.options ? select.options.length - 1 : 0;
      estadoCamara(totalConNombres === 1
        ? texto("js.porteria.una_camara_con_nombre")
        : texto("js.porteria.varias_camaras_con_nombres", { total: totalConNombres }));
    } else {
      var total = select && select.options ? select.options.length - 1 : 0;
      estadoCamara(total === 1
        ? texto("js.porteria.una_camara")
        : texto("js.porteria.varias_camaras", { total: total }));
    }
    finalizarCarga(
      form,
      guardar,
      info.hayDispositivos || Boolean(leerCamaraGuardada()) || hayCasillaPreferencias()
    );
    enfocarInicial(dialogo);
  }

  // --- Permiso de cámara ---
  function detenerPistas(stream) {
    if (!stream || typeof stream.getTracks !== "function") return;
    try {
      stream.getTracks().forEach(function (pista) {
        try {
          pista.stop();
        } catch (err) { /* pista ya cerrada */ }
      });
    } catch (err) {
      console.debug("detener pistas de cámara:", err);
    }
  }

  async function manejarPermiso(dialogo, permitir, select, guardar, cerrar) {
    if (!permitir || permitir.disabled) return;
    if (permitir.dataset && permitir.dataset.accion === "reintentar") {
      cargarCamaras().catch(function (err) { console.error("cargar cámaras:", err); });
      return;
    }
    var generacion = generacionCamaras;
    if (dialogo.dataset) dialogo.dataset.permisoEnCurso = "1";
    permitir.disabled = true;
    estadoCamara(texto("js.porteria.permitiendo_camara"));
    avisoCamara("");
    try {
      if (typeof navigator === "undefined" || !navigator.mediaDevices
        || typeof navigator.mediaDevices.getUserMedia !== "function") {
        estadoCamara(texto("js.porteria.no_acceder_camara"));
        permitir.disabled = false;
        return;
      }
      var stream = await navigator.mediaDevices.getUserMedia({ video: true });
      if (generacion !== generacionCamaras || !dialogo.open) {
        detenerPistas(stream);
        if (dialogo.open) {
          permitir.disabled = false;
          estadoCamara(texto("js.porteria.comprobando_camaras"));
        }
        return;
      }
      detenerPistas(stream);
      permitir.disabled = false;
      await cargarCamaras(true);
    } catch (err) {
      if (generacion !== generacionCamaras || !dialogo.open) return;
      console.error("permiso de cámara:", err);
      var nombre = err && err.name ? err.name : "";
      if (nombre === "NotAllowedError" || nombre === "SecurityError") {
        estadoCamara(texto("js.porteria.sin_permiso_camara"));
      } else if (nombre === "NotFoundError") {
        sincronizarPreferencias();
        estadoCamara(texto("js.porteria.ninguna_camara")
          + (hayCasillaPreferencias() ? texto("js.porteria.guardar_solo_preferencias") : ""));
        permitir.hidden = true;
        if (select) select.disabled = true;
        if (guardar) guardar.disabled = !hayCasillaPreferencias();
        enfocar(cerrar);
      } else {
        estadoCamara(texto("js.porteria.no_acceder_camara"));
      }
      permitir.disabled = false;
    } finally {
      if (dialogo.dataset) delete dialogo.dataset.permisoEnCurso;
    }
  }

  // --- Guardar y cerrar ---
  function manejarEnvio(dialogo, form) {
    var guardar = elemento("config-camara-guardar");
    if ((guardar && guardar.disabled)
      || (form && typeof form.getAttribute === "function"
        && form.getAttribute("aria-busy") === "true")) return;
    var restauracion = elemento("config-camara-restauracion-ia");
    var estabilizacion = elemento("config-camara-estabilizacion");
    var select = elemento("config-camara-select");
    var preferenciaActual = restauracion ? preferenciaRestauracionActiva() : false;
    var preferenciaEstActual = preferenciaEstabilizacionActiva();
    if (restauracion && restauracion.disabled && restauracion.checked !== preferenciaActual) {
      avisoCamara(texto("js.porteria.restauracion_no_cambiar"), true);
      return;
    }
    if (estabilizacion && estabilizacion.disabled && estabilizacion.checked !== preferenciaEstActual) {
      avisoCamara(texto("js.porteria.estabilizacion_no_cambiar"), true);
      return;
    }
    var estabilizacionGuardada = false;
    var restauracionGuardada = false;
    if (estabilizacion && !estabilizacion.disabled
      && estabilizacion.checked !== preferenciaEstActual) {
      if (!guardarPreferenciaEstabilizacion(estabilizacion.checked)) {
        avisoCamara(texto("js.porteria.no_guardar_estabilizacion"), true);
        return;
      }
      estabilizacionGuardada = true;
    }
    if (restauracion && !restauracion.disabled
      && restauracion.checked !== preferenciaActual) {
      if (!guardarPreferenciaRestauracion(restauracion.checked)) {
        if (estabilizacionGuardada) guardarPreferenciaEstabilizacion(preferenciaEstActual);
        sincronizarPreferencias();
        avisoCamara(texto("js.porteria.no_guardar_restauracion"), true);
        return;
      }
      restauracionGuardada = true;
    }
    var camaraDisponible = Boolean(select && !select.disabled);
    // Con la cámara guardada desaparecida se conserva la preferencia hasta que
    // la persona elija otra cámara; Automática (valor vacío) no la sobrescribe.
    var preferenciaFaltante = Boolean(
      select && select.dataset && select.dataset.camaraGuardadaFaltante === "1"
      && !select.value
    );
    if (camaraDisponible && !preferenciaFaltante
      && select.value !== leerCamaraGuardada()
      && !guardarCamaraSeleccionada(select.value)) {
      if (estabilizacionGuardada) guardarPreferenciaEstabilizacion(preferenciaEstActual);
      if (restauracionGuardada) guardarPreferenciaRestauracion(preferenciaActual);
      sincronizarPreferencias();
      avisoCamara(texto("js.porteria.no_guardar_preferencia"), true);
      return;
    }
    if (restauracion && restauracion.dataset) delete restauracion.dataset.editado;
    if (estabilizacion && estabilizacion.dataset) delete estabilizacion.dataset.editado;
    sincronizarPreferencias();
    actualizarEstadoRestauracion();
    cerrarDialogo(dialogo);
  }

  function alCerrarDialogo(dialogo) {
    generacionCamaras += 1;
    if (dialogo && dialogo.dataset) {
      dialogo.dataset.focoListo = "0";
      delete dialogo.dataset.permisoEnCurso;
    }
    var form = elemento("config-camara-form");
    if (form && typeof form.setAttribute === "function") form.setAttribute("aria-busy", "false");
    var restauracion = elemento("config-camara-restauracion-ia");
    if (restauracion && restauracion.dataset) delete restauracion.dataset.editado;
    var estabilizacion = elemento("config-camara-estabilizacion");
    if (estabilizacion && estabilizacion.dataset) delete estabilizacion.dataset.editado;
    sincronizarPreferencias();
    var disparador = ultimoDisparador;
    ultimoDisparador = null;
    if (disparador && disparador.isConnected) {
      var visible = true;
      if (typeof disparador.getClientRects === "function") {
        try { visible = disparador.getClientRects().length > 0; } catch (err) { visible = false; }
      }
      if (visible && enfocar(disparador)) return;
    }
    var toggle = elemento("menu-toggle");
    if (enfocar(toggle)) return;
    enfocar(elemento("config-camara-cerrar"));
  }

  function cerrarDialogo(dialogo) {
    if (!dialogo) return;
    if (typeof dialogo.close === "function") {
      try {
        dialogo.close();
        return;
      } catch (err) {
        console.debug("cerrar diálogo:", err);
      }
    }
    if (dialogo.open) {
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
    var cerrado = false;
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
      var menu = typeof document.querySelector === "function"
        ? document.querySelector(".menu-flotante.abierto")
        : null;
      if (!menu) return;
      if (menu.classList && typeof menu.classList.remove === "function") {
        menu.classList.remove("abierto");
      }
      var toggle = typeof menu.querySelector === "function" ? menu.querySelector("#menu-toggle") : null;
      if (toggle && typeof toggle.setAttribute === "function") {
        toggle.setAttribute("aria-expanded", "false");
      }
    } catch (err) {
      console.debug("cerrar menú flotante:", err);
    }
  }

  // --- Apertura ---
  function abrirDialogo() {
    var dialogo = elemento("dialogo-config-camara");
    if (!dialogo || dialogo.open) return;
    cerrarMenuFlotanteSeguro();
    capturarTextoRestauracion();
    avisoCamara("");
    if (dialogo.dataset) dialogo.dataset.focoListo = "0";
    mostrarModal(dialogo);
    var restauracion = elemento("config-camara-restauracion-ia");
    if (!restauracion) {
      sincronizarPreferencias();
      cargarCamaras().catch(function (err) { console.error("cargar cámaras:", err); });
      return;
    }
    sincronizarPreferencias();
    if (apiRestauracion()) {
      actualizarEstadoRestauracion();
      cargarCamaras().catch(function (err) { console.error("cargar cámaras:", err); });
      return;
    }
    // El módulo de restauración se descarga al abrir el diálogo solo cuando
    // existe la casilla de restauración; /developer no la muestra.
    cargarModuloRestauracion()
      .catch(function (err) { console.error("cargar restauración:", err); })
      .then(function () {
        if (!dialogo.open) return;
        actualizarEstadoRestauracion();
        sincronizarPreferencias();
        return cargarCamaras();
      })
      .catch(function (err) { console.error("cargar cámaras:", err); });
  }

  function abrir() {
    ultimoDisparador = null;
    abrirDialogo();
  }

  function cerrar() {
    var dialogo = elemento("dialogo-config-camara");
    if (!dialogo) return;
    cerrarDialogo(dialogo);
  }

  // --- Eventos globales ---
  function manejarStorage(evento) {
    var e = evento || {};
    try {
      var almacen = almacenLocal();
      if (e.storageArea && almacen && e.storageArea !== almacen) return;
    } catch (err) {
      return;
    }
    var restauracion = elemento("config-camara-restauracion-ia");
    var estabilizacion = elemento("config-camara-estabilizacion");
    if (!restauracion && !estabilizacion) return;
    var claveEst = claveEstabilizacionActual();
    var esRestauracion = e.key === null || e.key === claveRestauracionActual();
    var esEstabilizacion = e.key === null || (Boolean(claveEst) && e.key === claveEst);
    if (!esRestauracion && !esEstabilizacion) return;
    var dialogo = elemento("dialogo-config-camara");
    var abierto = Boolean(dialogo && dialogo.open);
    if (restauracion && esRestauracion) {
      actualizarEstadoRestauracion();
      if (!abierto || !restauracion.dataset || !restauracion.dataset.editado) {
        sincronizarRestauracion();
      }
      if (preferenciaRestauracionActiva()) {
        cargarRestauracionSiActiva();
      } else {
        var api = apiRestauracion();
        if (api && typeof api.liberarModelosCargados === "function") {
          try {
            api.liberarModelosCargados();
          } catch (err) {
            console.debug("liberar modelos de restauración:", err);
          }
        }
      }
    }
    if (estabilizacion && esEstabilizacion) {
      if (!abierto || !estabilizacion.dataset || !estabilizacion.dataset.editado) {
        sincronizarEstabilizacion();
      }
    }
  }

  function manejarDeviceChange() {
    var dialogo = elemento("dialogo-config-camara");
    if (!dialogo || !dialogo.open) return;
    if (dialogo.dataset && dialogo.dataset.permisoEnCurso === "1") return;
    var form = elemento("config-camara-form");
    if (form && typeof form.getAttribute === "function"
      && form.getAttribute("aria-busy") === "true") return;
    cargarCamaras().catch(function (err) { console.error("recargar cámaras:", err); });
  }

  function instalarGlobales() {
    if (globalesInstaladas) return;
    globalesInstaladas = true;
    if (typeof window === "undefined" || typeof window.addEventListener !== "function") return;
    window.addEventListener("storage", manejarStorage);
    try {
      if (typeof navigator !== "undefined" && navigator.mediaDevices
        && typeof navigator.mediaDevices.addEventListener === "function") {
        navigator.mediaDevices.addEventListener("devicechange", manejarDeviceChange);
      }
    } catch (err) {
      console.debug("devicechange:", err);
    }
  }

  function instalarDelegacion() {
    if (delegacionInstalada) return;
    if (typeof document === "undefined" || typeof document.addEventListener !== "function") return;
    delegacionInstalada = true;
    document.addEventListener("click", function (evento) {
      var objetivo = evento ? evento.target : null;
      var boton = null;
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
    document.addEventListener("keydown", function (evento) {
      if (!evento || (evento.key !== "Escape" && evento.key !== "Esc")) return;
      var dialogo = elemento("dialogo-config-camara");
      if (!dialogo || !dialogo.open) return;
      if (typeof evento.preventDefault === "function") evento.preventDefault();
      cerrarDialogo(dialogo);
    });
  }

  function prepararDialogo(dialogo) {
    if (!dialogo) return;
    if (dialogo.dataset && dialogo.dataset.configCamaraInicializada === "1") return;
    if (dialogo.dataset) dialogo.dataset.configCamaraInicializada = "1";
    var cerrarBoton = elemento("config-camara-cerrar");
    var cancelar = elemento("config-camara-cancelar");
    var form = elemento("config-camara-form");
    var select = elemento("config-camara-select");
    var permitir = elemento("config-camara-permitir");
    var restauracion = elemento("config-camara-restauracion-ia");
    var estabilizacion = elemento("config-camara-estabilizacion");
    if (restauracion && typeof restauracion.addEventListener === "function") {
      restauracion.addEventListener("change", function () {
        if (restauracion.dataset) restauracion.dataset.editado = "1";
      });
    }
    if (estabilizacion && typeof estabilizacion.addEventListener === "function") {
      estabilizacion.addEventListener("change", function () {
        if (estabilizacion.dataset) estabilizacion.dataset.editado = "1";
      });
    }
    if (cerrarBoton && typeof cerrarBoton.addEventListener === "function") {
      cerrarBoton.addEventListener("click", function () { cerrarDialogo(dialogo); });
    }
    if (cancelar && typeof cancelar.addEventListener === "function") {
      cancelar.addEventListener("click", function () { cerrarDialogo(dialogo); });
    }
    if (select && typeof select.addEventListener === "function") {
      select.addEventListener("change", function () {
        // Elegir otra cámara (o Automática) habilita guardar la preferencia.
        if (select.dataset) delete select.dataset.camaraGuardadaFaltante;
        avisoCamara("");
      });
    }
    if (form && typeof form.addEventListener === "function") {
      form.addEventListener("submit", function (evento) {
        if (evento && typeof evento.preventDefault === "function") evento.preventDefault();
        manejarEnvio(dialogo, form);
      });
    }
    if (permitir && typeof permitir.addEventListener === "function") {
      permitir.addEventListener("click", function () {
        manejarPermiso(dialogo, permitir, select, elemento("config-camara-guardar"),
          cerrarBoton).catch(function (err) {
          console.error("permiso de cámara:", err);
        });
      });
    }
    if (typeof dialogo.addEventListener === "function") {
      dialogo.addEventListener("click", function (evento) {
        if (!evento || evento.target !== dialogo) return;
        var rect = typeof dialogo.getBoundingClientRect === "function"
          ? dialogo.getBoundingClientRect()
          : { left: 0, right: 0, top: 0, bottom: 0 };
        var fuera = evento.clientX < rect.left || evento.clientX > rect.right
          || evento.clientY < rect.top || evento.clientY > rect.bottom;
        if (fuera) cerrarDialogo(dialogo);
      });
      dialogo.addEventListener("keydown", function (evento) {
        if (!evento || (evento.key !== "Escape" && evento.key !== "Esc")) return;
        if (!dialogo.open) return;
        if (typeof evento.preventDefault === "function") evento.preventDefault();
        cerrarDialogo(dialogo);
      });
      dialogo.addEventListener("cancel", function (evento) {
        if (evento && typeof evento.preventDefault === "function") evento.preventDefault();
        cerrarDialogo(dialogo);
      });
      dialogo.addEventListener("close", function () { alCerrarDialogo(dialogo); });
    }
  }

  function inicializar() {
    capturarTextoRestauracion();
    instalarDelegacion();
    instalarGlobales();
    var dialogo = elemento("dialogo-config-camara");
    if (dialogo) prepararDialogo(dialogo);
    sincronizarPreferencias();
    actualizarEstadoRestauracion();
  }

  window.ConfiguracionCamara = {
    inicializar: inicializar,
    abrir: abrir,
    cerrar: cerrar,
  };

  // Auto-inicialización idempotente tras el DOM listo: los scripts de página
  // diferidos ya corrieron cuando se dispara DOMContentLoaded.
  if (typeof document !== "undefined" && document.readyState === "loading"
    && typeof document.addEventListener === "function") {
    document.addEventListener("DOMContentLoaded", function () { inicializar(); });
  } else {
    inicializar();
  }
})();
