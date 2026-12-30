// Framework de restauración de perfiles Code128 borrosos (1D U-Net pequeña).
// Carga los pesos del modelo desde /static/modelo_restauracion.{json,bin} y aplica
// la red en JS puro para no depender de GPU ni de bibliotecas externas.
(() => {
  "use strict";

  // Umbrales del decodificador blando. Contrato que consume el indicador:
  // `aceptable` (límite de consenso), `fuerte` (puntaje 0,5) y `objetivo`
  // (puntaje 1). `segundaPasada` es el corte interno de la pasada baja, que
  // también bloquea el respaldo cuando el residuo es menor.
  const UMBRALES_RESIDUO = Object.freeze({
    aceptable: 0.075,
    fuerte: 0.048,
    segundaPasada: 0.03,
    objetivo: 0.04,
  });

  const PATRON_GUIA = /^[A-Za-z0-9-]{6,40}$/;
  const DILATACIONES_TCN = [1, 2, 4, 8, 16, 32, 64, 1];
  // Ventana de 17 px (radio 8), contrato compartido con
  // modelos_candidatos.alta_frecuencia; si se cambia, actualizar ambos. Para
  // perfiles de 640 px coincide con el entrenamiento; si L no es múltiplo de 8,
  // el relleno a Lp se hace después de calcular el canal de alta frecuencia.
  const RADIO_ALTA_FRECUENCIA = 8;

  let modeloCargado = null;
  let promesaCarga = null;
  let modelosCargados = null;
  let promesaModelos = null;
  let generacionModelos = 0;

  // URL versionada del script cuando corre en un navegador; el worker la
  // necesita para importar este mismo módulo con el hash correcto.
  const URL_MODULO_ACTUAL = (() => {
    try {
      if (
        typeof document !== "undefined" &&
        document.currentScript &&
        typeof document.currentScript.src === "string"
      ) {
        return document.currentScript.src;
      }
    } catch (err) {
      // Sin document (Node o worker) no hay URL que capturar.
    }
    return "";
  })();

  // Preferencia del dispositivo/navegador: la restauración experimental con IA
  // está desactivada por defecto y solo se activa con el valor explícito "1".
  const CLAVE_RESTAURACION_IA = "vie_restauracion_ia";
  // Contrato de sincronización de la ruta del laboratorio: el enrutador de la
  // app define `/developer` (sin prefijo de idioma); base.html la publica en
  // <body data-rutas-developer="/developer /developer/">. La variante con barra
  // final se conserva por compatibilidad hacia atrás y no implica coincidencia
  // exacta: rutaEsDeveloper normaliza barras finales/duplicadas y query/hash
  // antes de comparar, así que `/developer` y `/developer/` se aceptan como
  // equivalentes. Si cambia la ruta en el enrutador, actualizar a la vez
  // base.html y este único fallback, que la API expone con
  // rutasDeveloperFallback() para modo_developer.js.
  // El módulo puede evaluarse antes de que exista el body (carga
  // diferida/dinámica), así que las rutas se resuelven perezosamente en el
  // primer uso y se cachean en cuanto el atributo aparece; si el valor crudo
  // del atributo cambia o desaparece, la caché se invalida al comparar. El
  // fallback conservador solo cubre entornos sin DOM/body o plantillas sin el
  // atributo (por ejemplo Node/VM); no se cachea para permitir que un body
  // posterior aporte las rutas reales. La API pública expone `RUTAS_DEVELOPER`
  // con esta misma resolución perezosa.
  const RUTAS_DEVELOPER_FALLBACK = Object.freeze(["/developer", "/developer/"]);
  function rutasDeveloperFallback() {
    return RUTAS_DEVELOPER_FALLBACK;
  }
  let rutasDeveloperDomCache = null;
  let rutasDeveloperDomCrudo = null;
  function leerRutasDeveloperDom() {
    try {
      if (typeof document === "undefined" || !document || !document.body) {
        rutasDeveloperDomCache = null;
        rutasDeveloperDomCrudo = null;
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
        if (typeof valor !== "string" || !valor.trim()) continue;
        // La caché se valida contra el valor crudo del atributo: si cambia
        // (o desaparece) se recalcula; si no, se evita volver a dividir.
        if (rutasDeveloperDomCache && valor === rutasDeveloperDomCrudo) {
          return rutasDeveloperDomCache;
        }
        const rutas = valor.split(/\s+/).filter(Boolean);
        if (rutas.length > 0) {
          rutasDeveloperDomCrudo = valor;
          rutasDeveloperDomCache = Object.freeze(rutas);
          return rutasDeveloperDomCache;
        }
      }
    } catch (err) {
      // Sin acceso al body se usa el fallback conservador.
      console.debug("leer rutas developer del DOM:", err);
    }
    rutasDeveloperDomCache = null;
    rutasDeveloperDomCrudo = null;
    return null;
  }
  function rutasDeveloperVigentes() {
    const rutasDom = leerRutasDeveloperDom();
    if (rutasDom) return rutasDom;
    return rutasDeveloperFallback();
  }
  // Un único espacio con nombre propio agrupa el estado compartido entre
  // evaluaciones del módulo y el registro de manejadores de ciclo de vida; no
  // hay registro paralelo en Symbol ni claves globales sueltas. Reemplazar
  // `window.__vieRestauracionBarras` retira los listeners del namespace
  // anterior y conserva como pendientes los que no se pudieron retirar (o las
  // altas que fallaron después de poder haberse registrado), para reintentar su
  // retiro en la próxima evaluación.
  const ESPACIO_GLOBAL_RESTAURACION = "__vieRestauracionBarras";
  // Evento que avisa que window.RestauracionBarras ya quedó instalada; los
  // consumidores pueden escucharlo sin parchear la propiedad global.
  const EVENTO_API_RESTAURACION_LISTA = "vie-restauracion-barras-lista";
  // Opciones explícitas compartidas entre alta y retiro de listeners de ciclo
  // de vida para que removeEventListener coincida con addEventListener.
  const OPCIONES_MANEJADOR = Object.freeze({ capture: false });
  const TIPOS_MANEJADORES = Object.freeze([
    "pagehide",
    "pageshow",
    "popstate",
    "hashchange",
    "visibilitychange",
  ]);
  const CAMPOS_MANEJADORES = Object.freeze({
    pagehide: "manejadorPagehide",
    pageshow: "manejadorPageshow",
    popstate: "manejadorPopstate",
    hashchange: "manejadorHashchange",
    visibilitychange: "manejadorVisibilitychange",
  });

  // Sobrescritura en memoria para el laboratorio /developer: activa la
  // restauración sin escribir la preferencia del navegador. Solo vale dentro
  // de la ruta /developer; se descarta en pagehide, al salir de /developer
  // (pageshow, popstate, hashchange, visibilitychange) y al aplicar
  // forzarRestauracionIa fuera de /developer. La consulta
  // restauracionForzadaActiva es pura y no limpia estado; los consumidores de
  // ruta (restauracionIaActiva y guardarRestauracionIa) realizan la limpieza
  // explícita si el evento no llegó. En una carga normal de /developer no se
  // limpia un forzado legítimo.
  // El estado compartido en window evita que una reevaluación del módulo deje
  // manejadores de ciclo de vida duplicados o banderas desincronizadas.
  function crearEspacioRestauracion() {
    return {
      estado: { restauracionForzada: false },
      manejadorPagehide: null,
      manejadorPageshow: null,
      manejadorPopstate: null,
      manejadorHashchange: null,
      manejadorVisibilitychange: null,
      manejadoresPendientes: {},
    };
  }

  function espacioRestauracionValido(espacio) {
    return Boolean(
      espacio &&
      typeof espacio === "object" &&
      espacio.estado &&
      typeof espacio.estado === "object",
    );
  }

  function eliminarPendienteDeTipo(coleccion, tipo) {
    if (!coleccion || typeof coleccion !== "object") return true;
    if (!Object.prototype.hasOwnProperty.call(coleccion, tipo)) return true;
    try {
      delete coleccion[tipo];
      return true;
    } catch (err) {
      console.debug("limpiar pendiente restauración:", err);
    }
    try {
      coleccion[tipo] = [];
      return true;
    } catch (err) {
      console.debug("vaciar pendiente restauración:", err);
      return false;
    }
  }

  function asegurarCamposEspacio(espacio) {
    if (!espacio || typeof espacio !== "object") return;
    for (const tipo of TIPOS_MANEJADORES) {
      const campo = CAMPOS_MANEJADORES[tipo];
      if (typeof espacio[campo] === "undefined") {
        try {
          espacio[campo] = null;
        } catch (err) {
          console.debug("preparar campo manejador restauración:", err);
        }
      }
    }
    try {
      if (
        !espacio.manejadoresPendientes ||
        typeof espacio.manejadoresPendientes !== "object"
      ) {
        espacio.manejadoresPendientes = {};
      }
      const coleccion = espacio.manejadoresPendientes;
      for (const tipo of Object.keys(coleccion)) {
        let valor;
        try {
          valor = coleccion[tipo];
        } catch (err) {
          console.debug("leer pendiente restauración:", err);
          continue;
        }
        const lista = normalizarPendientes(valor);
        if (lista.length === 0) {
          eliminarPendienteDeTipo(coleccion, tipo);
          continue;
        }
        const limpio =
          Array.isArray(valor) &&
          valor.length === lista.length &&
          valor.every((manejador, indice) => manejador === lista[indice]);
        if (limpio) continue;
        try {
          coleccion[tipo] = lista;
        } catch (err) {
          console.debug("normalizar pendiente restauración:", err);
        }
      }
    } catch (err) {
      console.debug("preparar pendientes restauración:", err);
    }
  }

  function normalizarPendientes(valor) {
    const lista = [];
    let base;
    try {
      base = Array.isArray(valor)
        ? valor
        : typeof valor === "function"
          ? [valor]
          : [];
    } catch (err) {
      console.debug("normalizar pendientes restauración:", err);
      return lista;
    }
    try {
      for (const manejador of base) {
        if (typeof manejador === "function" && lista.indexOf(manejador) < 0) {
          lista.push(manejador);
        }
      }
    } catch (err) {
      console.debug("recorrer pendientes restauración:", err);
    }
    return lista;
  }

  function coleccionPendientesEspacio(espacio) {
    if (!espacio || typeof espacio !== "object") return null;
    try {
      if (
        !espacio.manejadoresPendientes ||
        typeof espacio.manejadoresPendientes !== "object"
      ) {
        espacio.manejadoresPendientes = {};
      }
      return espacio.manejadoresPendientes;
    } catch (err) {
      console.debug("leer pendientes restauración:", err);
      return null;
    }
  }

  function guardarPendientesDeTipo(espacio, tipo, valor) {
    const coleccion = coleccionPendientesEspacio(espacio);
    if (!coleccion) return false;
    const lista = normalizarPendientes(valor);
    if (lista.length === 0) return eliminarPendienteDeTipo(coleccion, tipo);
    try {
      coleccion[tipo] = lista;
      return true;
    } catch (err) {
      console.debug("guardar pendiente restauración:", err);
      return false;
    }
  }

  function manejadoresPendientesDeTipo(espacio, tipo) {
    // Lectura pura: normaliza la vista devuelta pero no reescribe la
    // colección; las escrituras viven en agregar/quitar/guardar. Así las
    // lecturas repetidas no fallan ni parecen mutar espacios sellados.
    const coleccion = coleccionPendientesEspacio(espacio);
    if (!coleccion) return [];
    let valor;
    try {
      valor = coleccion[tipo];
    } catch (err) {
      console.debug("leer pendiente restauración:", err);
      return [];
    }
    if (typeof valor === "undefined") return [];
    return normalizarPendientes(valor);
  }

  function actualizarPendientesDeTipo(espacio, tipo, mutar) {
    const coleccion = coleccionPendientesEspacio(espacio);
    if (!coleccion) return false;
    if (typeof mutar !== "function") return false;
    let valor;
    try {
      valor = coleccion[tipo];
    } catch (err) {
      console.debug("leer pendiente restauración:", err);
      return false;
    }
    // Se parte siempre de un arreglo nuevo construido a partir de la lista
    // actual y la mutación se aplica solo a esa copia; la referencia
    // persistida nunca se modifica directamente. Si el guardado falla, la
    // lista previa queda intacta sin necesidad de revertir mutaciones
    // parciales, y el resultado refleja si se pudo persistir.
    const nueva = normalizarPendientes(valor);
    let aplicada;
    try {
      aplicada = mutar(nueva);
    } catch (err) {
      console.debug("mutar pendiente restauración:", err);
      return false;
    }
    // El callback también puede rechazar la mutación (elemento ausente): no
    // hay cambio que persistir y se informa éxito.
    if (aplicada === false) return true;
    return guardarPendientesDeTipo(espacio, tipo, nueva);
  }

  function agregarManejadorPendiente(espacio, tipo, manejador) {
    if (
      !espacioRestauracionValido(espacio) ||
      typeof manejador !== "function"
    ) {
      return false;
    }
    const lista = manejadoresPendientesDeTipo(espacio, tipo);
    if (lista.indexOf(manejador) >= 0) return true;
    return actualizarPendientesDeTipo(espacio, tipo, (destino) => {
      destino.push(manejador);
      return true;
    });
  }

  function quitarManejadorPendiente(espacio, tipo, manejador) {
    const lista = manejadoresPendientesDeTipo(espacio, tipo);
    if (lista.indexOf(manejador) < 0) return true;
    return actualizarPendientesDeTipo(espacio, tipo, (destino) => {
      const indice = destino.indexOf(manejador);
      if (indice < 0) return false;
      destino.splice(indice, 1);
      return true;
    });
  }

  function capturarReferenciasManejadores(espacio) {
    // Lectura tolerante: también se usa para recuperar referencias de un
    // espacio previo que falló al inicializarse, aunque su estado no sea
    // válido o alguna propiedad lance al leerse. Cada tipo se captura por
    // separado para no perder los ya recuperados.
    if (!espacio || typeof espacio !== "object") return null;
    const referencias = {};
    for (const tipo of TIPOS_MANEJADORES) {
      const campo = CAMPOS_MANEJADORES[tipo];
      let actual = null;
      try {
        if (typeof espacio[campo] === "function") actual = espacio[campo];
      } catch (err) {
        console.debug("leer manejador previo restauración:", err);
      }
      const pendientes = manejadoresPendientesDeTipo(espacio, tipo);
      if (actual || pendientes.length > 0) {
        referencias[tipo] = { actual, pendientes };
      }
    }
    return referencias;
  }

  function trasladarReferenciasManejadores(espacio, referencias) {
    if (!espacioRestauracionValido(espacio) || !referencias) return;
    asegurarCamposEspacio(espacio);
    for (const tipo of TIPOS_MANEJADORES) {
      const ref = referencias[tipo];
      if (!ref) continue;
      const campo = CAMPOS_MANEJADORES[tipo];
      if (typeof ref.actual === "function") {
        if (typeof espacio[campo] !== "function") {
          try {
            espacio[campo] = ref.actual;
          } catch (err) {
            console.debug("conservar manejador previo restauración:", err);
          }
        } else if (espacio[campo] !== ref.actual) {
          agregarManejadorPendiente(espacio, tipo, ref.actual);
        }
      }
      for (const pendiente of ref.pendientes || []) {
        agregarManejadorPendiente(espacio, tipo, pendiente);
      }
    }
  }

  const ESPACIO_GLOBAL_RESPALDO_RESTAURACION =
    "__vieRestauracionBarrasRespaldo";
  let usoEspacioRespaldo = false;
  function leerEspacioRespaldoRestauracion() {
    try {
      if (typeof window === "undefined" || !window) return null;
      const valor = window[ESPACIO_GLOBAL_RESPALDO_RESTAURACION];
      return espacioRestauracionValido(valor) ? valor : null;
    } catch (err) {
      console.debug("leer respaldo espacio restauración:", err);
      return null;
    }
  }
  function guardarEspacioRespaldoRestauracion(espacio) {
    try {
      if (typeof window === "undefined" || !window) return null;
      try {
        window[ESPACIO_GLOBAL_RESPALDO_RESTAURACION] = espacio;
      } catch (err) {
        console.debug("guardar respaldo espacio restauración:", err);
      }
      const efectivo = window[ESPACIO_GLOBAL_RESPALDO_RESTAURACION];
      return espacioRestauracionValido(efectivo) ? efectivo : null;
    } catch (err) {
      console.debug("verificar respaldo espacio restauración:", err);
      return null;
    }
  }
  // Las referencias recuperadas de un espacio previo que no terminó de
  // inicializarse se tratan como inciertas: se conservan en el respaldo
  // compartido y en su colección de pendientes para que la limpieza pueda
  // reintentarse más tarde.
  function trasladarReferenciasInciertasRestauracion(espacio, referencias) {
    if (!espacioRestauracionValido(espacio) || !referencias) return;
    const inciertas = {};
    for (const tipo of TIPOS_MANEJADORES) {
      const ref = referencias[tipo];
      if (!ref) continue;
      const pendientes = [];
      if (typeof ref.actual === "function") pendientes.push(ref.actual);
      for (const pendiente of ref.pendientes || []) {
        if (
          typeof pendiente === "function" &&
          pendientes.indexOf(pendiente) < 0
        ) {
          pendientes.push(pendiente);
        }
      }
      if (pendientes.length === 0) continue;
      inciertas[tipo] = {
        actual: typeof ref.actual === "function" ? ref.actual : null,
        pendientes,
      };
    }
    trasladarReferenciasManejadores(espacio, inciertas);
  }
  function conservarReferenciasRespaldoRestauracion(
    candidatos,
    referenciasPrevias,
  ) {
    let respaldo = leerEspacioRespaldoRestauracion();
    if (!respaldo) respaldo = crearEspacioRestauracion();
    try {
      asegurarCamposEspacio(respaldo);
    } catch (err) {
      console.debug("preparar respaldo restauración:", err);
    }
    const fuentes = [];
    if (referenciasPrevias) fuentes.push(referenciasPrevias);
    const vistos = [];
    for (const candidato of candidatos) {
      if (
        !candidato ||
        typeof candidato !== "object" ||
        candidato === respaldo
      ) {
        continue;
      }
      if (vistos.indexOf(candidato) >= 0) continue;
      vistos.push(candidato);
      const refs = capturarReferenciasManejadores(candidato);
      if (refs) fuentes.push(refs);
    }
    for (const refs of fuentes) {
      try {
        trasladarReferenciasInciertasRestauracion(respaldo, refs);
      } catch (err) {
        console.debug("conservar refs en respaldo restauración:", err);
      }
    }
    try {
      const guardado = guardarEspacioRespaldoRestauracion(respaldo);
      if (espacioRestauracionValido(guardado)) return guardado;
    } catch (err) {
      console.debug("guardar respaldo de restauración:", err);
    }
    return respaldo;
  }
  const espacioRestauracion = (() => {
    if (typeof window === "undefined" || !window)
      return crearEspacioRestauracion();
    let valorPrevio;
    let respaldoPrevio = null;
    let actual = null;
    let referenciasPrevias = null;
    try {
      let descriptor = null;
      try {
        descriptor = Object.getOwnPropertyDescriptor(
          window,
          ESPACIO_GLOBAL_RESTAURACION,
        );
      } catch (err) {
        console.debug("leer descriptor espacio restauración:", err);
      }
      try {
        if (descriptor && typeof descriptor.get === "function") {
          valorPrevio = descriptor.get.call(window);
          if (descriptor.configurable === false) {
            // Un accesor no configurable que devuelve objetos nuevos en cada
            // lectura no sirve para conservar refs entre evaluaciones.
            try {
              const segunda = descriptor.get.call(window);
              if (segunda !== valorPrevio) {
                console.debug(
                  "espacio restauración inestable; se usa respaldo",
                );
                valorPrevio = undefined;
              }
            } catch (err) {
              console.debug("releer espacio restauración:", err);
              valorPrevio = undefined;
            }
          }
        } else if (descriptor) {
          valorPrevio = descriptor.value;
        } else {
          valorPrevio = window[ESPACIO_GLOBAL_RESTAURACION];
        }
      } catch (err) {
        console.debug("leer espacio restauración previo:", err);
      }
      const accesorNoConfigurable = Boolean(
        descriptor &&
        descriptor.configurable === false &&
        typeof descriptor.get === "function",
      );
      respaldoPrevio = leerEspacioRespaldoRestauracion();
      actual = valorPrevio;
      let creado = false;
      let usarRespaldo = false;
      if (accesorNoConfigurable && espacioRestauracionValido(respaldoPrevio)) {
        // Se prefiere el respaldo guardado para no quedar atado a un accesor
        // que puede devolver otro objeto en lecturas posteriores.
        actual = respaldoPrevio;
        usarRespaldo = true;
      } else if (!espacioRestauracionValido(actual)) {
        if (espacioRestauracionValido(respaldoPrevio)) {
          actual = respaldoPrevio;
          usarRespaldo = true;
        } else {
          actual = crearEspacioRestauracion();
          creado = true;
        }
      }
      const fuenteReferencias = espacioRestauracionValido(valorPrevio)
        ? valorPrevio
        : usarRespaldo
          ? actual
          : null;
      referenciasPrevias = capturarReferenciasManejadores(fuenteReferencias);
      const referenciasRespaldo =
        !usarRespaldo && respaldoPrevio && respaldoPrevio !== actual
          ? capturarReferenciasManejadores(respaldoPrevio)
          : null;
      asegurarCamposEspacio(actual);
      trasladarReferenciasManejadores(actual, referenciasPrevias);
      if (referenciasRespaldo) {
        trasladarReferenciasManejadores(actual, referenciasRespaldo);
      }
      if (usarRespaldo) {
        usoEspacioRespaldo = true;
        return actual;
      }
      if (accesorNoConfigurable) {
        // El espacio efectivo debe ser el mismo que se instala/consulta: se
        // fija en la colección de respaldo y se usa siempre esa referencia.
        let respaldo = guardarEspacioRespaldoRestauracion(actual);
        if (!espacioRestauracionValido(respaldo)) respaldo = actual;
        usoEspacioRespaldo = true;
        if (respaldo !== actual) {
          const refsActual = capturarReferenciasManejadores(actual);
          asegurarCamposEspacio(respaldo);
          trasladarReferenciasManejadores(respaldo, refsActual);
        }
        return respaldo;
      }
      const configurable = !descriptor || descriptor.configurable !== false;
      if (configurable) {
        try {
          Object.defineProperty(window, ESPACIO_GLOBAL_RESTAURACION, {
            configurable: true,
            enumerable: true,
            get() {
              return actual;
            },
            set(nuevo) {
              if (nuevo === actual) return;
              const anterior = actual;
              actual = nuevo;
              trasladarManejadoresPendientes(anterior, nuevo);
            },
          });
          return actual;
        } catch (err) {
          console.debug("accesor espacio restauración:", err);
        }
      }
      if (!creado) {
        // Propiedad no configurable o ajena con un espacio válido: se conserva
        // tal cual y sus manejadores y pendientes ya quedaron capturados.
        return actual;
      }
      // Propiedad no configurable o sin acceso: se intenta una asignación
      // simple sin lanzar y se usa el espacio efectivo solo si es estable.
      try {
        window[ESPACIO_GLOBAL_RESTAURACION] = actual;
      } catch (err) {
        console.debug("asignar espacio restauración:", err);
      }
      let efectivo = null;
      try {
        const primero = window[ESPACIO_GLOBAL_RESTAURACION];
        if (espacioRestauracionValido(primero)) {
          const segundo = window[ESPACIO_GLOBAL_RESTAURACION];
          if (espacioRestauracionValido(segundo) && segundo === primero) {
            efectivo = primero;
          }
        }
      } catch (err) {
        efectivo = null;
        console.debug("leer espacio restauración efectivo:", err);
      }
      if (espacioRestauracionValido(efectivo)) {
        asegurarCamposEspacio(efectivo);
        trasladarReferenciasManejadores(efectivo, referenciasPrevias);
        return efectivo;
      }
      // No se pudo fijar un espacio estable en la propiedad global: se usa
      // una colección de respaldo compartida entre evaluaciones para que las
      // refs de listeners no queden en un objeto que no se vuelve a leer.
      let respaldo = guardarEspacioRespaldoRestauracion(actual);
      if (!espacioRestauracionValido(respaldo)) respaldo = actual;
      usoEspacioRespaldo = true;
      asegurarCamposEspacio(respaldo);
      trasladarReferenciasManejadores(respaldo, referenciasPrevias);
      return respaldo;
    } catch (err) {
      console.debug("iniciar espacio restauración:", err);
      const respaldo = conservarReferenciasRespaldoRestauracion(
        [actual, valorPrevio, respaldoPrevio],
        referenciasPrevias,
      );
      usoEspacioRespaldo = true;
      return respaldo;
    }
  })();

  const estadoRestauracion = espacioRestauracion.estado;

  // El espacio compartido en window puede cambiar al reevaluar el módulo o al
  // reemplazarse el namespace; el estado efectivo se resuelve en cada uso y no
  // se captura solo en la evaluación que instaló los listeners. Cuando la
  // propiedad global no permite un espacio estable se usa el respaldo local.
  function espacioRestauracionVigente() {
    if (usoEspacioRespaldo) return espacioRestauracion;
    if (typeof window !== "undefined" && window) {
      try {
        const actual = window[ESPACIO_GLOBAL_RESTAURACION];
        if (espacioRestauracionValido(actual)) return actual;
      } catch (err) {
        console.debug("leer espacio restauración:", err);
      }
    }
    return espacioRestauracion;
  }

  function estadoRestauracionVigente() {
    const espacio = espacioRestauracionVigente();
    return espacio && espacio.estado ? espacio.estado : estadoRestauracion;
  }

  function normalizarRutaComparacion(ruta) {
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

  function rutaEsDeveloper(ruta) {
    const normalizada = normalizarRutaComparacion(ruta);
    if (!normalizada) return false;
    for (const candidata of rutasDeveloperVigentes()) {
      if (normalizarRutaComparacion(candidata) === normalizada) return true;
    }
    return false;
  }

  function rutaActualEsDeveloper() {
    try {
      const loc =
        (typeof window !== "undefined" && window.location) ||
        (typeof location !== "undefined" ? location : null);
      if (!loc) return false;
      return rutaEsDeveloper(loc.pathname);
    } catch (err) {
      return false;
    }
  }

  function estadoDeEspacioRestauracion(espacio) {
    if (espacio && espacio.estado && typeof espacio.estado === "object") {
      return espacio.estado;
    }
    return estadoRestauracion;
  }

  function restauracionForzadaActivaEnEspacio(espacio) {
    const estado = estadoDeEspacioRestauracion(espacio);
    return (
      Boolean(estado && estado.restauracionForzada) && rutaActualEsDeveloper()
    );
  }

  function restauracionForzadaActiva() {
    // Predicado puro: consulta el estado y la ruta vigentes sin mutar la
    // bandera. La limpieza explícita vive en pagehide, en pageshow/popstate/
    // hashchange/visibilitychange fuera de /developer, en forzarRestauracionIa
    // y en los consumidores de ruta (restauracionIaActiva y
    // guardarRestauracionIa), para que consultas repetidas de este predicado no
    // alteren el estado compartido.
    return restauracionForzadaActivaEnEspacio(espacioRestauracionVigente());
  }

  function limpiarRestauracionForzadaFueraDeDeveloperEnEspacio(espacio) {
    const estado = estadoDeEspacioRestauracion(espacio);
    if (!estado || !estado.restauracionForzada) return;
    if (!rutaActualEsDeveloper()) estado.restauracionForzada = false;
  }

  function limpiarRestauracionForzadaFueraDeDeveloper() {
    limpiarRestauracionForzadaFueraDeDeveloperEnEspacio(
      espacioRestauracionVigente(),
    );
  }

  function forzarRestauracionIa(activa) {
    // Solo se acepta en /developer; en cualquier otra ruta se limpia para que
    // el modo forzado no afecte el comportamiento gobernado por la preferencia.
    // Se exporta en la API porque modo_developer.js (script del mismo origen y
    // con los mismos privilegios de página) lo usa para activar la
    // sobrescritura en memoria; no concede privilegios adicionales y mantener
    // el contrato público evita romper consumidores y pruebas. En VIE no hay
    // navegación SPA: cada ruta es una carga de página completa, así que la
    // sobrescritura solo se aplica/reaplica en /developer al iniciar, al abrir
    // la cámara, al completar una carga pendiente y en pageshow (bfcache).
    const estado = estadoRestauracionVigente();
    estado.restauracionForzada = Boolean(activa) && rutaActualEsDeveloper();
    return estado.restauracionForzada;
  }

  function retirarManejador(tipo, manejador) {
    if (typeof manejador !== "function") return true;
    if (typeof window === "undefined" || !window) return true;
    if (typeof window.removeEventListener !== "function") return false;
    try {
      window.removeEventListener(tipo, manejador, OPCIONES_MANEJADOR);
      return true;
    } catch (err) {
      console.debug("retirar manejador " + tipo + " restauración:", err);
      return false;
    }
  }

  function retirarManejadoresDeEspacio(espacio) {
    if (!espacioRestauracionValido(espacio)) return {};
    const fallidos = {};
    for (const tipo of TIPOS_MANEJADORES) {
      const campo = CAMPOS_MANEJADORES[tipo];
      const candidatos = [];
      const agregar = (manejador) => {
        if (
          typeof manejador === "function" &&
          candidatos.indexOf(manejador) < 0
        ) {
          candidatos.push(manejador);
        }
      };
      agregar(espacio[campo]);
      for (const pendiente of manejadoresPendientesDeTipo(espacio, tipo)) {
        agregar(pendiente);
      }
      for (const candidato of candidatos) {
        if (retirarManejador(tipo, candidato)) {
          quitarManejadorPendiente(espacio, tipo, candidato);
        } else {
          if (!fallidos[tipo]) fallidos[tipo] = [];
          fallidos[tipo].push(candidato);
        }
      }
    }
    return fallidos;
  }

  function trasladarManejadoresPendientes(anterior, nuevo) {
    const fallidos = retirarManejadoresDeEspacio(anterior);
    if (!espacioRestauracionValido(nuevo)) {
      // Sin un espacio válido de destino, las referencias no retiradas se
      // conservan en el espacio anterior para no perderlas.
      for (const tipo of TIPOS_MANEJADORES) {
        for (const fallido of fallidos[tipo] || []) {
          agregarManejadorPendiente(anterior, tipo, fallido);
        }
      }
      return;
    }
    asegurarCamposEspacio(nuevo);
    for (const tipo of TIPOS_MANEJADORES) {
      const listaFallidos = fallidos[tipo] || [];
      if (listaFallidos.length === 0) continue;
      const campo = CAMPOS_MANEJADORES[tipo];
      for (const fallido of listaFallidos) {
        if (typeof fallido !== "function") continue;
        agregarManejadorPendiente(nuevo, tipo, fallido);
        if (typeof nuevo[campo] !== "function") {
          try {
            nuevo[campo] = fallido;
          } catch (err) {
            console.debug("guardar referencia pendiente restauración:", err);
          }
        }
      }
    }
  }

  function crearManejadorPagehide() {
    return () => {
      // Resuelve el namespace vigente en el evento: si el módulo se reevaluó
      // o el espacio cambió, limpia el estado activo y no uno huérfano.
      const vigente = espacioRestauracionVigente();
      if (vigente && vigente.estado && typeof vigente.estado === "object") {
        vigente.estado.restauracionForzada = false;
      }
    };
  }

  function crearManejadorLimpiezaRuta() {
    return () => {
      // Un único manejador para pageshow, popstate, hashchange y
      // visibilitychange: limpia solo cuando la ruta vigente ya no es
      // /developer; dentro del laboratorio conserva el forzado legítimo (en
      // pageshow persistido, modo_developer lo vuelve a forzar).
      limpiarRestauracionForzadaFueraDeDeveloper();
    };
  }

  function crearManejadorParaTipo(tipo) {
    if (tipo === "pagehide") return crearManejadorPagehide();
    return crearManejadorLimpiezaRuta();
  }

  function instalarManejadoresRestauracion() {
    if (
      typeof window === "undefined" ||
      !window ||
      typeof window.addEventListener !== "function"
    )
      return;
    const espacio = espacioRestauracionVigente();
    asegurarCamposEspacio(espacio);
    for (const tipo of TIPOS_MANEJADORES) {
      const campo = CAMPOS_MANEJADORES[tipo];
      const actual = espacio[campo];
      const pendientesTipo = manejadoresPendientesDeTipo(espacio, tipo);
      if (pendientesTipo.length > 0) {
        let falloRetiro = false;
        for (const pendiente of pendientesTipo) {
          if (retirarManejador(tipo, pendiente)) continue;
          falloRetiro = true;
          // No se pudo retirar el manejador anterior: se conserva su
          // referencia y se evita duplicar el listener hasta poder retirarlo.
          if (typeof espacio[campo] !== "function") {
            try {
              espacio[campo] = pendiente;
            } catch (err) {
              console.debug("conservar manejador pendiente restauración:", err);
            }
          }
        }
        if (falloRetiro) continue;
        if (
          typeof actual === "function" &&
          pendientesTipo.indexOf(actual) < 0
        ) {
          // El campo apunta a un manejador vigente ajeno a las referencias
          // retiradas: se reutiliza sin duplicar listeners.
          guardarPendientesDeTipo(espacio, tipo, []);
          continue;
        }
      } else if (typeof actual === "function") {
        // Ya está registrado para este namespace: se conserva sin duplicar.
        continue;
      }
      const manejador = crearManejadorParaTipo(tipo);
      let registrado = false;
      try {
        window.addEventListener(tipo, manejador, OPCIONES_MANEJADOR);
        registrado = true;
      } catch (err) {
        console.debug("registrar manejador " + tipo + " restauración:", err);
      }
      if (registrado) {
        try {
          espacio[campo] = manejador;
        } catch (err) {
          console.debug("guardar manejador restauración:", err);
        }
        // Referencias previas ya retiradas: se limpia la colección sin dejar
        // marcadores null huérfanos.
        guardarPendientesDeTipo(espacio, tipo, []);
        continue;
      }
      // Alta fallida: el navegador pudo haber registrado el listener antes de
      // lanzar; se intenta revertir, pero como removeEventListener no confirma
      // si realmente lo retiró, la referencia se conserva como pendiente para
      // reintentar la limpieza en la próxima evaluación. Cada referencia
      // pendiente se guarda una sola vez en la colección única.
      try {
        if (typeof window.removeEventListener === "function") {
          window.removeEventListener(tipo, manejador, OPCIONES_MANEJADOR);
        }
      } catch (errRetiro) {
        console.debug(
          "revertir manejador " + tipo + " restauración:",
          errRetiro,
        );
      }
      agregarManejadorPendiente(espacio, tipo, manejador);
    }
  }

  instalarManejadoresRestauracion();

  function textoRestauracionDesactivada() {
    if (typeof window !== "undefined" && typeof window.tSeguro === "function") {
      return window.tSeguro("guarda.estado_restauracion");
    }
    if (
      typeof document !== "undefined" &&
      typeof document.getElementById === "function"
    ) {
      const estado = document.getElementById("estado-restauracion");
      return estado ? estado.textContent.trim() : "";
    }
    return "";
  }

  function restauracionIaActiva() {
    // Consumidor de ruta: si un evento de ciclo de vida no llegó a limpiar la
    // sobrescritura al salir de /developer, se limpia aquí antes de consultar.
    // Se toma un único espacio por operación para no mezclar namespaces si la
    // propiedad global se reemplaza entre consultas.
    const espacio = espacioRestauracionVigente();
    limpiarRestauracionForzadaFueraDeDeveloperEnEspacio(espacio);
    if (restauracionForzadaActivaEnEspacio(espacio)) return true;
    try {
      if (typeof localStorage === "undefined") return false;
      return localStorage.getItem(CLAVE_RESTAURACION_IA) === "1";
    } catch (err) {
      return false;
    }
  }

  // Persiste la preferencia compartida del navegador en localStorage.
  // Contrato de `guardarRestauracionIa(activa)`:
  // - Mientras el modo forzado esté activo (/developer con sobrescritura en
  //   memoria), la preferencia compartida es de solo lectura: nunca se escribe
  //   localStorage y no cambia el estado. El retorno distingue la solicitud:
  //   activa=true devuelve true (la restauración ya está activa en memoria);
  //   activa=false devuelve RECHAZO_RESTAURACION_FORZADA (objeto centinela
  //   congelado `{ rechazo: "restauracion_forzada" }`, consultable con
  //   esRechazoRestauracionForzada; no es un fallo de almacenamiento y no debe
  //   tratarse como null/false, pero el forzado no puede desactivarse por esta
  //   vía). Los llamadores deben consultar `restauracionForzadaActiva()` antes
  //   de guardar y omitir la escritura en ese caso; esta rama queda como red
  //   de seguridad.
  // - Sin forzado activo (por ejemplo fuera de /developer o tras
  //   forzarRestauracionIa(false)) se guarda con normalidad y devuelve true si
  //   persistió o false solo ante un fallo real de localStorage (ausente o
  //   setItem lanza), para que el diálogo avise y no cierre como si hubiera
  //   guardado.
  // El estado efectivo se consulta con restauracionIaActiva().
  function guardarRestauracionIa(activa) {
    // Snapshot único del espacio para que la limpieza y el chequeo de forzado
    // no resuelvan namespaces distintos si la propiedad global cambia.
    const espacio = espacioRestauracionVigente();
    limpiarRestauracionForzadaFueraDeDeveloperEnEspacio(espacio);
    if (restauracionForzadaActivaEnEspacio(espacio)) {
      // Solo lectura en memoria: no se toca localStorage. `false` solicitado
      // devuelve RECHAZO_RESTAURACION_FORZADA (centinela congelado), distinto
      // de un fallo de almacenamiento real (false).
      return activa ? true : RECHAZO_RESTAURACION_FORZADA;
    }
    try {
      // Sin localStorage no hay persistencia entre sesiones; se devuelve false
      // para que el diálogo avise y no cierre como si se hubiera guardado.
      if (typeof localStorage === "undefined") return false;
      localStorage.setItem(CLAVE_RESTAURACION_IA, activa ? "1" : "0");
      return true;
    } catch (err) {
      console.error("guardar preferencia de restauración:", err);
      return false;
    }
  }

  function liberarModelosCargados() {
    // Suelta los cachés y desreferencia promesas en vuelo: si la preferencia
    // sigue apagada no se guardan y, al reactivarla, se recarga desde cero.
    generacionModelos += 1;
    modeloCargado = null;
    modelosCargados = null;
    promesaCarga = null;
    promesaModelos = null;
    liberarAceleracion();
  }

  function erf(x) {
    const signo = x < 0 ? -1 : 1;
    const ax = Math.abs(x);
    const t = 1 / (1 + 0.3275911 * ax);
    const y =
      1 -
      ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) *
        t +
        0.254829592) *
        t *
        Math.exp(-ax * ax);
    return signo * y;
  }

  function geluEnSitio(a) {
    for (let i = 0; i < a.length; i += 1) {
      const x = a[i];
      a[i] = 0.5 * x * (1 + erf(x * 0.7071067811865475));
    }
  }

  function conv1d(t, pesos, sesgo, salidaCanales, k, dilatacion) {
    const inCanales = t.canales;
    const L = t.largo;
    const out = new Float32Array(salidaCanales * L);
    const pad = dilatacion * ((k - 1) >> 1);
    for (let oc = 0; oc < salidaCanales; oc += 1) {
      const offOut = oc * L;
      const b = sesgo[oc];
      for (let x = 0; x < L; x += 1) out[offOut + x] = b;
      for (let ic = 0; ic < inCanales; ic += 1) {
        const offIn = ic * L;
        const baseW = (oc * inCanales + ic) * k;
        for (let kk = 0; kk < k; kk += 1) {
          const w = pesos[baseW + kk];
          if (w === 0) continue;
          const desplazamiento = kk * dilatacion - pad;
          const inicio = Math.max(0, -desplazamiento);
          const fin = Math.min(L, L - desplazamiento);
          for (let x = inicio; x < fin; x += 1) {
            out[offOut + x] += w * t.datos[offIn + x + desplazamiento];
          }
        }
      }
    }
    return { datos: out, canales: salidaCanales, largo: L };
  }

  function bloque(red, nombre, t, salidaCanales, k, dilatacion = 1) {
    const c1 = red[nombre + ".conv1"];
    const c2 = red[nombre + ".conv2"];
    const a = conv1d(t, c1.peso, c1.sesgo, salidaCanales, k, dilatacion);
    geluEnSitio(a.datos);
    const b = conv1d(a, c2.peso, c2.sesgo, salidaCanales, 3, 1);
    geluEnSitio(b.datos);
    return b;
  }

  function maxPool2(t) {
    const L = t.largo >> 1;
    const out = new Float32Array(t.canales * L);
    for (let c = 0; c < t.canales; c += 1) {
      const oi = c * t.largo;
      const oo = c * L;
      for (let x = 0; x < L; x += 1) {
        const a = t.datos[oi + 2 * x];
        const b = t.datos[oi + 2 * x + 1];
        out[oo + x] = a > b ? a : b;
      }
    }
    return { datos: out, canales: t.canales, largo: L };
  }

  function up2(t) {
    const L = t.largo * 2;
    const out = new Float32Array(t.canales * L);
    for (let c = 0; c < t.canales; c += 1) {
      const oi = c * t.largo;
      const oo = c * L;
      for (let x = 0; x < t.largo; x += 1) {
        out[oo + 2 * x] = t.datos[oi + x];
        out[oo + 2 * x + 1] = t.datos[oi + x];
      }
    }
    return { datos: out, canales: t.canales, largo: L };
  }

  function concatenar(a, b) {
    const out = new Float32Array((a.canales + b.canales) * a.largo);
    out.set(a.datos, 0);
    out.set(b.datos, a.datos.length);
    return { datos: out, canales: a.canales + b.canales, largo: a.largo };
  }

  function leerPesos(meta, buffer) {
    if (
      !meta ||
      !Array.isArray(meta.layers) ||
      meta.layers.some((l) => !l || !Array.isArray(l.shape))
    ) {
      throw new Error("Modelo inválido: falta meta.layers o shape");
    }
    const esperados = meta.layers.reduce(
      (suma, capa) => suma + capa.shape.reduce((a, b) => a * b, 1),
      0,
    );
    if (buffer.byteLength !== esperados * 4) {
      throw new Error("Tamaño de pesos no coincide con el modelo");
    }
    const flotantes = new Float32Array(buffer);
    let pos = 0;
    const red = {};
    for (const capa of meta.layers) {
      const total = capa.shape.reduce((a, b) => a * b, 1);
      const datos = flotantes.slice(pos, pos + total);
      pos += total;
      const coincide = /\.(weight|bias)$/.exec(capa.name);
      if (!coincide)
        throw new Error("Capa desconocida en el modelo: " + capa.name);
      const nombre = capa.name.slice(0, -coincide[0].length);
      if (!red[nombre]) red[nombre] = {};
      if (coincide[1] === "weight") red[nombre].peso = datos;
      else red[nombre].sesgo = datos;
    }
    if (pos !== flotantes.length)
      throw new Error("Tamaño de pesos no coincide con el modelo");
    const arch = meta.arch || "Restaurador1D";
    meta.arch = arch;
    if (arch === "TCN1D") {
      const ent = meta.layers.find((l) => l.name === "ent.weight");
      const sal = meta.layers.find((l) => l.name === "sal.weight");
      if (
        !ent ||
        !sal ||
        ent.shape.length !== 3 ||
        sal.shape.length !== 3 ||
        !red["ent"] ||
        !red["sal"]
      )
        throw new Error("Modelo TCN1D incompleto");
      const ch = ent.shape[0];
      const inCh = ent.shape[1];
      if (inCh !== 1 && inCh !== 2)
        throw new Error("in_ch no soportado: " + inCh);
      if (meta.ch && meta.ch !== ch)
        throw new Error("meta.ch no coincide con ent.weight");
      if (meta.in_ch && meta.in_ch !== inCh)
        throw new Error("meta.in_ch no coincide con ent.weight");
      if (sal.shape[1] !== ch || sal.shape[2] !== 3)
        throw new Error("sal.weight no coincide con ent.weight");
      const k = meta.k || ent.shape[2] || 5;
      if (ent.shape[2] !== k)
        throw new Error("meta.k no coincide con ent.weight");
      const bloquesConClave = Object.keys(red).filter((clave) =>
        /^bloques\.\d+\.conv1$/.test(clave),
      );
      const bloques = bloquesConClave
        .map((clave) => Number(clave.split(".")[1]))
        .sort((a, b) => a - b);
      if (!bloques.length) throw new Error("Modelo TCN1D sin bloques");
      if (bloques.some((indice, i) => indice !== i)) {
        throw new Error(
          "Modelo TCN inconsistente: índices de bloques no contiguos",
        );
      }
      for (const indice of bloques) {
        if (
          !red["bloques." + indice + ".conv1"] ||
          !red["bloques." + indice + ".conv2"]
        ) {
          throw new Error(
            `Modelo TCN inconsistente: bloque ${indice} incompleto`,
          );
        }
      }
      if (
        !Array.isArray(meta.dilations) ||
        meta.dilations.length !== bloques.length
      ) {
        throw new Error(
          "meta.dilations no coincide con los bloques exportados",
        );
      }
      const biasEnt = meta.layers.find((l) => l.name === "ent.bias");
      const biasSal = meta.layers.find((l) => l.name === "sal.bias");
      if (
        !biasEnt ||
        biasEnt.shape[0] !== ch ||
        !biasSal ||
        biasSal.shape[0] !== 1
      ) {
        throw new Error("Sesgos de ent/sal inesperados en TCN1D");
      }
      for (const indice of bloques) {
        const c1 = meta.layers.find(
          (l) => l.name === `bloques.${indice}.conv1.weight`,
        );
        const c2 = meta.layers.find(
          (l) => l.name === `bloques.${indice}.conv2.weight`,
        );
        const b1 = meta.layers.find(
          (l) => l.name === `bloques.${indice}.conv1.bias`,
        );
        const b2 = meta.layers.find(
          (l) => l.name === `bloques.${indice}.conv2.bias`,
        );
        if (
          !c1 ||
          !c2 ||
          !b1 ||
          !b2 ||
          c1.shape[0] !== ch ||
          c1.shape[1] !== ch ||
          c1.shape[2] !== k ||
          c2.shape[0] !== ch ||
          c2.shape[1] !== ch ||
          c2.shape[2] !== 3 ||
          b1.shape[0] !== ch ||
          b2.shape[0] !== ch
        ) {
          throw new Error(`Forma inesperada en bloques.${indice}`);
        }
      }
      meta.ch = ch;
      meta.in_ch = inCh;
      meta.k = k;
    } else if (arch === "Restaurador1D") {
      const e1 = meta.layers.find((l) => l.name === "e1.conv1.weight");
      const out = meta.layers.find((l) => l.name === "out.weight");
      if (
        !e1 ||
        !out ||
        e1.shape.length !== 3 ||
        out.shape.length !== 3 ||
        !red["e1.conv1"] ||
        !red["out"]
      )
        throw new Error("Modelo Restaurador1D incompleto");
      const c = e1.shape[0];
      const inCh = e1.shape[1];
      if (inCh !== 1 && inCh !== 2)
        throw new Error("in_ch no soportado: " + inCh);
      if (meta.c && meta.c !== c)
        throw new Error("meta.c no coincide con e1.conv1.weight");
      if (meta.in_ch && meta.in_ch !== inCh)
        throw new Error("meta.in_ch no coincide con e1.conv1.weight");
      if (out.shape[1] !== c)
        throw new Error("out.weight no coincide con e1.conv1.weight");
      const esperadas = [
        ["e1.conv1.weight", [c, inCh, 7]],
        ["e2.conv1.weight", [2 * c, c, 5]],
        ["e3.conv1.weight", [4 * c, 2 * c, 5]],
        ["e4.conv1.weight", [6 * c, 4 * c, 5]],
        ["bot.conv1.weight", [6 * c, 6 * c, 3]],
        ["d3.conv1.weight", [4 * c, 10 * c, 5]],
        ["d2.conv1.weight", [2 * c, 6 * c, 5]],
        ["d1.conv1.weight", [c, 3 * c, 5]],
        ["out.weight", [1, c, 3]],
      ];
      for (const [nombre, salida] of [
        ["e1", c],
        ["e2", 2 * c],
        ["e3", 4 * c],
        ["e4", 6 * c],
        ["bot", 6 * c],
        ["d3", 4 * c],
        ["d2", 2 * c],
        ["d1", c],
      ]) {
        esperadas.push([nombre + ".conv2.weight", [salida, salida, 3]]);
        esperadas.push([nombre + ".conv1.bias", [salida]]);
        esperadas.push([nombre + ".conv2.bias", [salida]]);
      }
      esperadas.push(["out.bias", [1]]);
      for (const [nombre, forma] of esperadas) {
        const capa = meta.layers.find((l) => l.name === nombre);
        if (!capa || JSON.stringify(capa.shape) !== JSON.stringify(forma)) {
          throw new Error("Forma inesperada en " + nombre);
        }
      }
      if (
        meta.dil_bot !== undefined &&
        (!Number.isInteger(meta.dil_bot) || meta.dil_bot < 1)
      ) {
        throw new Error("meta.dil_bot inválido: " + meta.dil_bot);
      }
      meta.c = c;
      meta.in_ch = inCh;
      meta.dil_bot = meta.dil_bot || 2;
    } else {
      throw new Error("Arquitectura desconocida en el modelo: " + arch);
    }
    return red;
  }

  function percentiles(valores) {
    const copia = Array.from(valores).sort((a, b) => a - b);
    const p2 = copia[Math.max(0, Math.floor(copia.length * 0.02))];
    const p98 =
      copia[Math.min(copia.length - 1, Math.floor(copia.length * 0.98))];
    return [p2, p98];
  }

  function normalizar(perfil) {
    const [lo, hi] = percentiles(perfil);
    const rango = hi - lo + 1e-6;
    const out = new Float32Array(perfil.length);
    for (let i = 0; i < perfil.length; i += 1) {
      out[i] = Math.max(0, Math.min(1.3, (perfil[i] - lo) / rango));
    }
    return out;
  }

  function altaFrecuencia(entrada) {
    // Mismo canal auxiliar que el entrenamiento: x menos su media móvil de 17 px
    // con replicación en los bordes.
    const L = entrada.length;
    const out = new Float32Array(L);
    const radio = RADIO_ALTA_FRECUENCIA;
    const ancho = 2 * radio + 1;
    for (let i = 0; i < L; i += 1) {
      let suma = 0;
      for (let k = -radio; k <= radio; k += 1) {
        const j = Math.max(0, Math.min(L - 1, i + k));
        suma += entrada[j];
      }
      out[i] = entrada[i] - suma / ancho;
    }
    return out;
  }

  function inferir(red, perfilNormalizado, opciones = {}) {
    const L = perfilNormalizado.length;
    const Lp = Math.ceil(L / 8) * 8;
    const c = opciones.c || 24;
    const inCh = opciones.in_ch || 1;
    const dilBot = opciones.dil_bot || 2;
    const entrada = new Float32Array(Lp);
    entrada.set(perfilNormalizado);
    let t = { datos: entrada, canales: 1, largo: Lp };
    if (inCh === 2) {
      const hp = altaFrecuencia(perfilNormalizado);
      const datos = new Float32Array(2 * Lp);
      datos.set(entrada, 0);
      datos.set(hp, Lp);
      t = { datos, canales: 2, largo: Lp };
    }
    const e1 = bloque(red, "e1", t, c, 7);
    const e2 = bloque(red, "e2", maxPool2(e1), c * 2, 5);
    const e3 = bloque(red, "e3", maxPool2(e2), c * 4, 5);
    const e4 = bloque(red, "e4", maxPool2(e3), c * 6, 5);
    const b = bloque(red, "bot", e4, c * 6, 3, dilBot);
    const d3 = bloque(red, "d3", concatenar(up2(b), e3), c * 4, 5);
    const d2 = bloque(red, "d2", concatenar(up2(d3), e2), c * 2, 5);
    const d1 = bloque(red, "d1", concatenar(up2(d2), e1), c, 5);
    const salida = conv1d(d1, red["out"].peso, red["out"].sesgo, 1, 3, 1);
    const out = new Float32Array(L);
    for (let i = 0; i < L; i += 1) {
      const x = salida.datos[i];
      out[i] = 1 / (1 + Math.exp(-Math.max(-40, Math.min(40, x))));
    }
    return out;
  }

  function sumarResidual(a, b) {
    const datos = new Float32Array(a.datos.length);
    for (let i = 0; i < datos.length; i += 1)
      datos[i] = a.datos[i] + b.datos[i];
    return { datos, canales: a.canales, largo: a.largo };
  }

  function inferirTCN(red, perfilNormalizado, opciones = {}) {
    const L = perfilNormalizado.length;
    const Lp = Math.ceil(L / 8) * 8;
    const ch = opciones.ch || 64;
    const inCh = opciones.in_ch || 1;
    const k = opciones.k || 5;
    const dilaciones = opciones.dilations || DILATACIONES_TCN;
    const bloques = Object.keys(red)
      .filter((clave) => /^bloques\.\d+\.conv1$/.test(clave))
      .map((clave) => Number(clave.split(".")[1]))
      .sort((a, b) => a - b);
    if (bloques.length !== dilaciones.length) {
      throw new Error(
        "Modelo TCN inconsistente: bloques y dilations no coinciden",
      );
    }
    if (bloques.some((indice, i) => indice !== i)) {
      throw new Error(
        "Modelo TCN inconsistente: índices de bloques no contiguos",
      );
    }
    for (const indice of bloques) {
      if (
        !red["bloques." + indice + ".conv1"] ||
        !red["bloques." + indice + ".conv2"]
      ) {
        throw new Error(
          `Modelo TCN inconsistente: bloque ${indice} incompleto`,
        );
      }
    }
    const entrada = new Float32Array(Lp);
    entrada.set(perfilNormalizado);
    let t = { datos: entrada, canales: 1, largo: Lp };
    if (inCh === 2) {
      const hp = altaFrecuencia(perfilNormalizado);
      const datos = new Float32Array(2 * Lp);
      datos.set(entrada, 0);
      datos.set(hp, Lp);
      t = { datos, canales: 2, largo: Lp };
    }
    const ent = red["ent"];
    const h = conv1d(t, ent.peso, ent.sesgo, ch, k, 1);
    geluEnSitio(h.datos);
    let actual = h;
    for (let i = 0; i < bloques.length; i += 1) {
      const nombre = "bloques." + bloques[i];
      const c1 = red[nombre + ".conv1"];
      const c2 = red[nombre + ".conv2"];
      const a = conv1d(actual, c1.peso, c1.sesgo, ch, k, dilaciones[i]);
      geluEnSitio(a.datos);
      const b = conv1d(a, c2.peso, c2.sesgo, ch, 3, 1);
      geluEnSitio(b.datos);
      actual = sumarResidual(actual, b);
    }
    const sal = red["sal"];
    const salida = conv1d(actual, sal.peso, sal.sesgo, 1, 3, 1);
    const out = new Float32Array(L);
    for (let i = 0; i < L; i += 1) {
      const x = salida.datos[i];
      out[i] = 1 / (1 + Math.exp(-Math.max(-40, Math.min(40, x))));
    }
    return out;
  }

  // --- Aceleración por hardware (WebGPU y workers de CPU) ---
  // La inferencia síncrona de arriba sigue siendo el respaldo exacto. En el
  // navegador se usa WebGPU cuando existe y, si no, un pool de workers que
  // reparte las bandas entre los núcleos del CPU. El decodificador blando se
  // ejecuta en workers aunque la inferencia vaya por GPU, para usar CPU y GPU
  // a la vez y devolver el hilo principal cuanto antes.

  const WGSL_RESTAURACION = `
struct Parametros {
  in_c: u32,
  out_c: u32,
  len: u32,
  in_len: u32,
  k: u32,
  dil: u32,
  pad: u32,
  modo: u32,
};

@group(0) @binding(0) var<storage, read> entrada: array<f32>;
@group(0) @binding(1) var<storage, read_write> salida: array<f32>;
@group(0) @binding(2) var<storage, read> pesos: array<f32>;
@group(0) @binding(3) var<storage, read> sesgo: array<f32>;
@group(0) @binding(4) var<uniform> p: Parametros;
@group(0) @binding(5) var<storage, read> residual: array<f32>;

fn erfAprox(x: f32) -> f32 {
  let signo = select(-1.0, 1.0, x >= 0.0);
  let ax = abs(x);
  let t = 1.0 / (1.0 + 0.3275911 * ax);
  let y = 1.0 - (((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t) * exp(-ax * ax);
  return signo * y;
}

fn gelu(v: f32) -> f32 {
  return 0.5 * v * (1.0 + erfAprox(v * 0.7071067811865475));
}

@compute @workgroup_size(64)
fn conv(@builtin(global_invocation_id) gid: vec3<u32>) {
  let x = gid.x;
  let oc = gid.y;
  if (x >= p.len || oc >= p.out_c) { return; }
  var suma = sesgo[oc];
  let in_c = p.in_c;
  let k = p.k;
  let dil = p.dil;
  let pad = i32(p.pad);
  let len_in = i32(p.in_len);
  let xi = i32(x);
  for (var ic: u32 = 0u; ic < in_c; ic = ic + 1u) {
    let base_entrada = ic * p.in_len;
    let base_peso = (oc * in_c + ic) * k;
    for (var kk: u32 = 0u; kk < k; kk = kk + 1u) {
      let ix = xi + i32(kk * dil) - pad;
      if (ix >= 0 && ix < len_in) {
        suma = suma + entrada[base_entrada + u32(ix)] * pesos[base_peso + kk];
      }
    }
  }
  var v = suma;
  if (p.modo == 1u) {
    v = gelu(v);
  } else if (p.modo == 2u) {
    v = 1.0 / (1.0 + exp(-clamp(v, -40.0, 40.0)));
  } else if (p.modo == 3u) {
    v = gelu(v) + residual[oc * p.len + x];
  }
  salida[oc * p.len + x] = v;
}

@compute @workgroup_size(64)
fn pool(@builtin(global_invocation_id) gid: vec3<u32>) {
  let x = gid.x;
  let c = gid.y;
  if (x >= p.len || c >= p.out_c) { return; }
  let base = c * p.in_len;
  let a = entrada[base + x * 2u];
  let b = entrada[base + x * 2u + 1u];
  salida[c * p.len + x] = select(b, a, a >= b);
}

@compute @workgroup_size(64)
fn concat_up(@builtin(global_invocation_id) gid: vec3<u32>) {
  let x = gid.x;
  let oc = gid.y;
  if (x >= p.len || oc >= p.out_c) { return; }
  if (oc < p.in_c) {
    salida[oc * p.len + x] = entrada[oc * p.in_len + (x >> 1u)];
  } else {
    let cs = oc - p.in_c;
    salida[oc * p.len + x] = residual[cs * p.len + x];
  }
}
`;

  const TIMEOUT_WORKER_MS = 15000;
  const TIMEOUT_WORKER_CARGA_MS = 30000;
  const TIMEOUT_WORKER_LEGADO_MS = 30000;
  const MAX_WORKERS_RESTAURACION = 4;
  const MAX_WORKERS_MEMORIA_BAJA = 2;
  const MEMORIA_BAJA_GB = 2;

  function errorCancelacionAceleracion() {
    const error = new Error("aceleración liberada");
    error.liberada = true;
    return error;
  }

  const estadoAceleracion = {
    gpu: {
      probado: false,
      disponible: false,
      inicializando: null,
      device: null,
      layout: null,
      pipelines: null,
      dummy: null,
      roto: false,
      razon: "",
      adaptador: null,
      reintentoEn: 0,
      cola: Promise.resolve(),
      pesos: new WeakMap(),
      grafos: new WeakMap(),
      espacios: new Map(),
      buffersPesos: new Set(),
      listaGrafos: new Set(),
      modelosFallidos: new WeakSet(),
    },
    generacion: 0,
    workers: {
      probado: false,
      disponibles: false,
      inicializando: null,
      lista: [],
      urls: null,
      tareas: new Map(),
      siguienteId: 1,
      rotacion: 0,
      cachePorWorker: [],
      pendientesPorWorker: [],
      razon: "",
      reintentoEn: 0,
    },
    opciones: {},
    info: {
      backend: "js",
      gpu: false,
      workers: 0,
      razon: "",
      razonWorkers: "",
      gpuInfo: null,
    },
  };
  const idsModelo = new WeakMap();
  let siguienteIdModelo = 1;
  const pesosEmpaquetados = new WeakMap();

  function urlModuloSegura(valor, rutaEsperada) {
    if (!valor || typeof valor !== "string") return "";
    try {
      if (
        typeof window === "undefined" ||
        !window.location ||
        !window.location.origin
      )
        return "";
      const destino = new URL(valor, window.location.origin);
      if (destino.origin !== window.location.origin) return "";
      if (destino.pathname !== rutaEsperada) return "";
      const version = destino.searchParams.get("v");
      if (version !== null && !/^[0-9a-f]{10}$/.test(version)) return "";
      return rutaEsperada + (version !== null ? "?v=" + version : "");
    } catch (err) {
      return "";
    }
  }

  function baseScriptsRestauracion() {
    try {
      if (
        typeof window !== "undefined" &&
        window.location &&
        window.location.origin &&
        URL_MODULO_ACTUAL
      ) {
        const actual = new URL(URL_MODULO_ACTUAL, window.location.origin);
        if (actual.origin === window.location.origin) {
          return actual.pathname.replace(/\/[^/]*$/, "");
        }
      }
    } catch (err) {
      // Sin URL del módulo se conserva la ruta de montaje habitual.
    }
    return "/static/js";
  }

  function buscarUrlScript(nombreArchivo) {
    if (
      typeof document === "undefined" ||
      typeof document.querySelectorAll !== "function"
    )
      return "";
    let nodos;
    try {
      nodos = Array.from(document.querySelectorAll("script[src]"));
    } catch (err) {
      return "";
    }
    for (const nodo of nodos) {
      const crudo =
        nodo.src ||
        (typeof nodo.getAttribute === "function"
          ? nodo.getAttribute("src")
          : "");
      const segura = urlModuloSegura(crudo, nombreArchivo);
      if (segura) return segura;
    }
    return "";
  }

  function obtenerUrlsAceleracion(opciones = {}) {
    const base = baseScriptsRestauracion();
    let urlWorker = opciones.urlWorker || "";
    let urlModulo = opciones.urlModulo || URL_MODULO_ACTUAL || "";
    let urlEscaneo = opciones.urlEscaneo || "";
    if (typeof document !== "undefined") {
      if (!urlWorker && typeof document.getElementById === "function") {
        const estado = document.getElementById("estado-restauracion");
        if (estado) {
          if (estado.dataset && estado.dataset.workerRestauracion) {
            urlWorker = estado.dataset.workerRestauracion;
          } else if (typeof estado.getAttribute === "function") {
            urlWorker = estado.getAttribute("data-worker-restauracion") || "";
          }
        }
      }
      if (!urlEscaneo)
        urlEscaneo = buscarUrlScript(base + "/escaneo_barras.js");
      if (!urlModulo)
        urlModulo = buscarUrlScript(base + "/restauracion_barras.js");
    }
    return {
      urlWorker: urlModuloSegura(urlWorker, base + "/restauracion_worker.js"),
      urlModulo: urlModuloSegura(urlModulo, base + "/restauracion_barras.js"),
      urlEscaneo: urlModuloSegura(urlEscaneo, base + "/escaneo_barras.js"),
    };
  }

  function crearPipelineGpu(device, layout, modulo, entryPoint) {
    const descripcion = {
      layout,
      compute: { module: modulo, entryPoint },
      label: "restauracion:" + entryPoint,
    };
    if (typeof device.createComputePipelineAsync === "function") {
      return device.createComputePipelineAsync(descripcion);
    }
    return Promise.resolve(device.createComputePipeline(descripcion));
  }

  async function iniciarWebGPU() {
    const g = estadoAceleracion.gpu;
    if (g.inicializando) return g.inicializando;
    if (g.probado && (!g.reintentoEn || Date.now() < g.reintentoEn))
      return g.disponible;
    if (g.probado && g.reintentoEn && Date.now() >= g.reintentoEn) {
      g.probado = false;
      g.reintentoEn = 0;
      g.disponible = false;
      g.roto = false;
    }
    const generacion = estadoAceleracion.generacion;
    g.inicializando = (async () => {
      let definitivo = false;
      try {
        if (typeof navigator === "undefined" || !navigator.gpu) {
          g.razon = "sin-navigator-gpu";
          definitivo = true;
          return false;
        }
        let adapter = null;
        try {
          adapter = await navigator.gpu.requestAdapter({
            powerPreference: "high-performance",
          });
        } catch (err) {
          adapter = null;
        }
        if (!adapter) {
          try {
            adapter = await navigator.gpu.requestAdapter();
          } catch (err) {
            adapter = null;
          }
        }
        if (generacion !== estadoAceleracion.generacion) return false;
        if (!adapter) {
          g.razon = "sin-adaptador";
          return false;
        }
        let infoAdaptador = null;
        try {
          if (adapter.info) {
            infoAdaptador = {
              vendor: adapter.info.vendor || "",
              architecture: adapter.info.architecture || "",
              device: adapter.info.device || "",
              description: adapter.info.description || "",
            };
          } else if (typeof adapter.requestAdapterInfo === "function") {
            const info = await adapter.requestAdapterInfo();
            infoAdaptador = {
              vendor: info.vendor || "",
              architecture: info.architecture || "",
              device: info.device || "",
              description: info.description || "",
            };
          }
        } catch (err) {
          infoAdaptador = null;
        }
        const device = await adapter.requestDevice();
        if (!device) {
          g.razon = "sin-dispositivo";
          return false;
        }
        if (generacion !== estadoAceleracion.generacion) {
          try {
            device.destroy();
          } catch (err) {
            /* inicialización descartada */
          }
          return false;
        }
        const modulo = device.createShaderModule({
          code: WGSL_RESTAURACION,
          label: "restauracion-1d",
        });
        if (typeof modulo.getCompilationInfo === "function") {
          const informacion = await modulo.getCompilationInfo();
          const errores = (informacion.messages || []).filter(
            (m) => m.type === "error",
          );
          if (errores.length) {
            throw new Error(
              "WGSL inválido: " + errores.map((m) => m.message).join("; "),
            );
          }
        }
        const layout = device.createBindGroupLayout({
          label: "restauracion-layout",
          entries: [
            {
              binding: 0,
              visibility: GPUShaderStage.COMPUTE,
              buffer: { type: "read-only-storage" },
            },
            {
              binding: 1,
              visibility: GPUShaderStage.COMPUTE,
              buffer: { type: "storage" },
            },
            {
              binding: 2,
              visibility: GPUShaderStage.COMPUTE,
              buffer: { type: "read-only-storage" },
            },
            {
              binding: 3,
              visibility: GPUShaderStage.COMPUTE,
              buffer: { type: "read-only-storage" },
            },
            {
              binding: 4,
              visibility: GPUShaderStage.COMPUTE,
              buffer: { type: "uniform", minBindingSize: 32 },
            },
            {
              binding: 5,
              visibility: GPUShaderStage.COMPUTE,
              buffer: { type: "read-only-storage" },
            },
          ],
        });
        const pipelineLayout = device.createPipelineLayout({
          bindGroupLayouts: [layout],
        });
        const [conv, pool, concat] = await Promise.all([
          crearPipelineGpu(device, pipelineLayout, modulo, "conv"),
          crearPipelineGpu(device, pipelineLayout, modulo, "pool"),
          crearPipelineGpu(device, pipelineLayout, modulo, "concat_up"),
        ]);
        if (generacion !== estadoAceleracion.generacion) {
          try {
            device.destroy();
          } catch (err) {
            /* inicialización descartada */
          }
          return false;
        }
        device.lost
          .then((info) => {
            if (g.device !== device) return;
            g.roto = true;
            g.disponible = false;
            g.device = null;
            g.pipelines = null;
            g.razon =
              "dispositivo-perdido" +
              (info && info.message ? ": " + info.message : "");
            g.reintentoEn = Date.now() + 30000;
          })
          .catch(() => {});
        g.device = device;
        g.layout = layout;
        g.pipelines = { conv, pool, concat };
        g.dummy = device.createBuffer({
          size: 16,
          usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST,
          label: "restauracion-dummy",
        });
        g.disponible = true;
        g.roto = false;
        g.razon = "";
        g.adaptador = infoAdaptador;
        return true;
      } catch (err) {
        console.warn("WebGPU no disponible para restauración:", err);
        if (generacion === estadoAceleracion.generacion) {
          g.razon = String(err && err.message ? err.message : err);
          g.disponible = false;
        }
        return false;
      } finally {
        if (generacion === estadoAceleracion.generacion) {
          g.probado = true;
          g.inicializando = null;
          if (g.disponible) g.reintentoEn = 0;
          else if (!definitivo) g.reintentoEn = Date.now() + 30000;
        }
      }
    })();
    return g.inicializando;
  }

  function destruirBufferGpu(buffer) {
    if (buffer && typeof buffer.destroy === "function") {
      try {
        buffer.destroy();
      } catch (err) {
        /* buffer ya liberado */
      }
    }
  }

  function destruirEspacioGpu(espacio) {
    if (!espacio) return;
    if (espacio.buffers) {
      for (const buffer of espacio.buffers.values()) destruirBufferGpu(buffer);
    }
    destruirBufferGpu(espacio.staging);
  }

  function invalidarGrafosGpu(espacio = null) {
    const g = estadoAceleracion.gpu;
    if (!espacio) {
      for (const grafo of g.listaGrafos) destruirBufferGpu(grafo.paramsBuffer);
      g.listaGrafos = new Set();
      g.grafos = new WeakMap();
      return;
    }
    // La cola de GPU serializa las inferencias: solo los grafos del espacio
    // desalojado quedan inválidos y se reconstruyen en la siguiente inferencia.
    for (const grafo of Array.from(g.listaGrafos)) {
      if (grafo.espacio !== espacio) continue;
      destruirBufferGpu(grafo.paramsBuffer);
      grafo.invalido = true;
      g.listaGrafos.delete(grafo);
    }
  }

  function destruirRecursosGpu() {
    const g = estadoAceleracion.gpu;
    invalidarGrafosGpu();
    for (const espacio of g.espacios.values()) destruirEspacioGpu(espacio);
    for (const buffer of g.buffersPesos) destruirBufferGpu(buffer);
    destruirBufferGpu(g.dummy);
    if (g.device) {
      try {
        g.device.destroy();
      } catch (err) {
        /* dispositivo ya cerrado */
      }
    }
    g.espacios = new Map();
    g.buffersPesos = new Set();
    g.listaGrafos = new Set();
    g.pesos = new WeakMap();
    g.grafos = new WeakMap();
    g.modelosFallidos = new WeakSet();
    g.dummy = null;
    g.device = null;
    g.layout = null;
    g.pipelines = null;
  }

  function marcarGpuFallida(err) {
    const g = estadoAceleracion.gpu;
    destruirRecursosGpu();
    g.disponible = false;
    g.roto = true;
    g.razon = String(err && err.message ? err.message : err);
    g.reintentoEn = Date.now() + 30000;
  }

  function esperarConLimite(promesa, ms, mensaje) {
    let temporizador = null;
    Promise.resolve(promesa).catch(() => {});
    const limite = new Promise((resolve, reject) => {
      temporizador = setTimeout(() => reject(new Error(mensaje)), ms);
    });
    return Promise.race([promesa, limite]).finally(() => {
      clearTimeout(temporizador);
    });
  }

  function encolarGpu(tarea) {
    const g = estadoAceleracion.gpu;
    const siguiente = g.cola.then(tarea, tarea);
    g.cola = siguiente.catch(() => {});
    return siguiente;
  }

  function subirBufferGpu(device, datos, etiqueta) {
    const bytes = Math.max(4, datos.byteLength || datos.length * 4);
    const buffer = device.createBuffer({
      size: (bytes + 3) & ~3,
      usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST,
      label: "restauracion:" + etiqueta,
    });
    device.queue.writeBuffer(buffer, 0, datos);
    return buffer;
  }

  function obtenerPesosGpu(device, red) {
    const cache = estadoAceleracion.gpu.pesos;
    let mapa = cache.get(red);
    if (mapa) return mapa;
    const g = estadoAceleracion.gpu;
    mapa = new Map();
    for (const nombre of Object.keys(red)) {
      const capa = red[nombre];
      if (!capa || !capa.peso || !capa.sesgo) continue;
      const peso = subirBufferGpu(device, capa.peso, nombre + ".peso");
      const sesgo = subirBufferGpu(device, capa.sesgo, nombre + ".sesgo");
      g.buffersPesos.add(peso);
      g.buffersPesos.add(sesgo);
      mapa.set(nombre, {
        peso,
        sesgo,
        out_c: capa.sesgo.length,
      });
    }
    cache.set(red, mapa);
    return mapa;
  }

  function obtenerEspacioGpu(device, clave, tamanos) {
    const g = estadoAceleracion.gpu;
    const cache = g.espacios;
    let espacio = cache.get(clave);
    if (espacio) {
      cache.delete(clave);
      cache.set(clave, espacio);
      return espacio;
    }
    if (cache.size >= 4) {
      const [claveVieja, espacioViejo] = cache.entries().next().value;
      cache.delete(claveVieja);
      invalidarGrafosGpu(espacioViejo);
      destruirEspacioGpu(espacioViejo);
    }
    const uso =
      GPUBufferUsage.STORAGE |
      GPUBufferUsage.COPY_DST |
      GPUBufferUsage.COPY_SRC;
    espacio = { buffers: new Map(), staging: null };
    for (const [nombre, elementos] of Object.entries(tamanos)) {
      espacio.buffers.set(
        nombre,
        device.createBuffer({
          size: Math.max(4, elementos * 4),
          usage: uso,
          label: "restauracion:" + nombre,
        }),
      );
    }
    const maxLargo = Math.max(1, ...Object.values(tamanos));
    espacio.staging = device.createBuffer({
      size: Math.max(256, maxLargo * 4),
      usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST,
      label: "restauracion:staging",
    });
    cache.set(clave, espacio);
    return espacio;
  }

  function construirPeticionesGpu(device, layout, dummy, ops, espacio) {
    const paramsBuffer = device.createBuffer({
      size: Math.max(256, ops.length * 256),
      usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST,
      label: "restauracion:params",
    });
    const relleno = new ArrayBuffer(ops.length * 256);
    const palabras = new Uint32Array(relleno);
    ops.forEach((op, indice) => {
      palabras.set(op.params, indice * 64);
    });
    device.queue.writeBuffer(paramsBuffer, 0, relleno);
    const entradas = ops.map((op, indice) =>
      device.createBindGroup({
        layout,
        label: "restauracion:op-" + indice,
        entries: [
          { binding: 0, resource: { buffer: espacio.buffers.get(op.entrada) } },
          { binding: 1, resource: { buffer: espacio.buffers.get(op.salida) } },
          {
            binding: 2,
            resource: { buffer: op.capa ? op.capa.peso : dummy },
          },
          {
            binding: 3,
            resource: { buffer: op.capa ? op.capa.sesgo : dummy },
          },
          {
            binding: 4,
            resource: { buffer: paramsBuffer, offset: indice * 256, size: 32 },
          },
          {
            binding: 5,
            resource: {
              buffer: op.residual ? espacio.buffers.get(op.residual) : dummy,
            },
          },
        ],
      }),
    );
    return {
      peticiones: ops.map((op, indice) => ({
        pipeline: op.pipeline,
        bindGroup: entradas[indice],
        len: op.len,
        out_c: op.out_c,
      })),
      paramsBuffer,
    };
  }

  function errorModeloGpu(mensaje) {
    const error = new Error(mensaje);
    error.modelo = true;
    return error;
  }

  function crearGrafoUnetGpu(device, modelo, Lp) {
    const g = estadoAceleracion.gpu;
    const meta = modelo.meta;
    const red = modelo.red;
    const c = meta.c;
    const inCh = meta.in_ch || 1;
    const dilBot = meta.dil_bot || 2;
    const la = Lp;
    const lb = Lp >> 1;
    const lc = Lp >> 2;
    const ld = Lp >> 3;
    const largos = {
      entrada: la,
      e1: la,
      e1a: la,
      e2in: lb,
      e2: lb,
      e2a: lb,
      e3in: lc,
      e3: lc,
      e3a: lc,
      e4in: ld,
      e4: ld,
      e4a: ld,
      bot: ld,
      bota: ld,
      d3in: lc,
      d3: lc,
      d3a: lc,
      d2in: lb,
      d2: lb,
      d2a: lb,
      d1in: la,
      d1: la,
      d1a: la,
      salida: la,
    };
    const tamanos = {};
    for (const [nombre, largo] of Object.entries(largos)) {
      const canales = {
        entrada: inCh,
        e1: c,
        e1a: c,
        e2in: c,
        e2: 2 * c,
        e2a: 2 * c,
        e3in: 2 * c,
        e3: 4 * c,
        e3a: 4 * c,
        e4in: 4 * c,
        e4: 6 * c,
        e4a: 6 * c,
        bot: 6 * c,
        bota: 6 * c,
        d3in: 10 * c,
        d3: 4 * c,
        d3a: 4 * c,
        d2in: 6 * c,
        d2: 2 * c,
        d2a: 2 * c,
        d1in: 3 * c,
        d1: c,
        d1a: c,
        salida: 1,
      }[nombre];
      tamanos[nombre] = canales * largo;
    }
    const espacio = obtenerEspacioGpu(
      device,
      `unet:${c}:${inCh}:${dilBot}:${Lp}`,
      tamanos,
    );
    const pesos = obtenerPesosGpu(device, red);
    const ops = [];
    const canalesDe = (nombre) => tamanos[nombre] / largos[nombre];
    const agregarConv = (
      entrada,
      salida,
      nombreCapa,
      k,
      dil,
      modo,
      residual,
    ) => {
      const capa = pesos.get(nombreCapa);
      if (!capa) throw errorModeloGpu("Falta la capa GPU " + nombreCapa);
      const outC = capa.out_c;
      const largo = largos[salida];
      ops.push({
        pipeline: "conv",
        entrada,
        salida,
        capa,
        residual: residual || null,
        len: largo,
        out_c: outC,
        params: [
          canalesDe(entrada),
          outC,
          largo,
          largos[entrada],
          k,
          dil,
          dil * ((k - 1) >> 1),
          modo,
        ],
      });
    };
    const agregarPool = (entrada, salida) => {
      ops.push({
        pipeline: "pool",
        entrada,
        salida,
        capa: null,
        residual: null,
        len: largos[salida],
        out_c: canalesDe(salida),
        params: [
          0,
          canalesDe(salida),
          largos[salida],
          largos[entrada],
          0,
          0,
          0,
          0,
        ],
      });
    };
    const agregarConcat = (baja, salto, salida) => {
      const cBaja = canalesDe(baja);
      const cAlta = canalesDe(salto);
      ops.push({
        pipeline: "concat",
        entrada: baja,
        salida,
        capa: null,
        residual: salto,
        len: largos[salida],
        out_c: cBaja + cAlta,
        params: [
          cBaja,
          cBaja + cAlta,
          largos[salida],
          largos[baja],
          0,
          0,
          0,
          0,
        ],
      });
    };
    agregarConv("entrada", "e1a", "e1.conv1", 7, 1, 1);
    agregarConv("e1a", "e1", "e1.conv2", 3, 1, 1);
    agregarPool("e1", "e2in");
    agregarConv("e2in", "e2a", "e2.conv1", 5, 1, 1);
    agregarConv("e2a", "e2", "e2.conv2", 3, 1, 1);
    agregarPool("e2", "e3in");
    agregarConv("e3in", "e3a", "e3.conv1", 5, 1, 1);
    agregarConv("e3a", "e3", "e3.conv2", 3, 1, 1);
    agregarPool("e3", "e4in");
    agregarConv("e4in", "e4a", "e4.conv1", 5, 1, 1);
    agregarConv("e4a", "e4", "e4.conv2", 3, 1, 1);
    agregarConv("e4", "bota", "bot.conv1", 3, dilBot, 1);
    agregarConv("bota", "bot", "bot.conv2", 3, 1, 1);
    agregarConcat("bot", "e3", "d3in");
    agregarConv("d3in", "d3a", "d3.conv1", 5, 1, 1);
    agregarConv("d3a", "d3", "d3.conv2", 3, 1, 1);
    agregarConcat("d3", "e2", "d2in");
    agregarConv("d2in", "d2a", "d2.conv1", 5, 1, 1);
    agregarConv("d2a", "d2", "d2.conv2", 3, 1, 1);
    agregarConcat("d2", "e1", "d1in");
    agregarConv("d1in", "d1a", "d1.conv1", 5, 1, 1);
    agregarConv("d1a", "d1", "d1.conv2", 3, 1, 1);
    agregarConv("d1", "salida", "out", 3, 1, 2);
    const { peticiones, paramsBuffer } = construirPeticionesGpu(
      device,
      g.layout,
      g.dummy,
      ops,
      espacio,
    );
    return { ops: peticiones, espacio, Lp, paramsBuffer };
  }

  function crearGrafoTcnGpu(device, modelo, Lp) {
    const g = estadoAceleracion.gpu;
    const meta = modelo.meta;
    const red = modelo.red;
    const ch = meta.ch || 64;
    const inCh = meta.in_ch || 1;
    const k = meta.k || 5;
    const dilaciones = meta.dilations || DILATACIONES_TCN;
    const bloques = Object.keys(red)
      .filter((clave) => /^bloques\.\d+\.conv1$/.test(clave))
      .map((clave) => Number(clave.split(".")[1]))
      .sort((a, b) => a - b);
    if (bloques.length !== dilaciones.length) {
      throw errorModeloGpu(
        "Modelo TCN inconsistente: bloques y dilations no coinciden",
      );
    }
    const largos = { entrada: Lp, h0: Lp, h1: Lp, a: Lp, salida: Lp };
    const tamanos = {
      entrada: inCh * Lp,
      h0: ch * Lp,
      h1: ch * Lp,
      a: ch * Lp,
      salida: Lp,
    };
    const espacio = obtenerEspacioGpu(
      device,
      `tcn:${ch}:${inCh}:${k}:${Lp}`,
      tamanos,
    );
    const pesos = obtenerPesosGpu(device, red);
    const ops = [];
    const agregarConv = (
      entrada,
      salida,
      nombreCapa,
      kernel,
      dil,
      modo,
      residual,
    ) => {
      const capa = pesos.get(nombreCapa);
      if (!capa) throw errorModeloGpu("Falta la capa GPU " + nombreCapa);
      const outC = capa.out_c;
      const inC = tamanos[entrada] / largos[entrada];
      ops.push({
        pipeline: "conv",
        entrada,
        salida,
        capa,
        residual: residual || null,
        len: largos[salida],
        out_c: outC,
        params: [
          inC,
          outC,
          largos[salida],
          largos[entrada],
          kernel,
          dil,
          dil * ((kernel - 1) >> 1),
          modo,
        ],
      });
    };
    agregarConv("entrada", "h0", "ent", k, 1, 1);
    let actual = "h0";
    let siguiente = "h1";
    for (let i = 0; i < bloques.length; i += 1) {
      const nombre = "bloques." + bloques[i];
      agregarConv(actual, "a", nombre + ".conv1", k, dilaciones[i], 1);
      agregarConv("a", siguiente, nombre + ".conv2", 3, 1, 3, actual);
      const temporal = actual;
      actual = siguiente;
      siguiente = temporal;
    }
    agregarConv(actual, "salida", "sal", 3, 1, 2);
    const { peticiones, paramsBuffer } = construirPeticionesGpu(
      device,
      g.layout,
      g.dummy,
      ops,
      espacio,
    );
    return { ops: peticiones, espacio, Lp, paramsBuffer };
  }

  function obtenerGrafoGpu(device, modelo, Lp) {
    const g = estadoAceleracion.gpu;
    let porModelo = g.grafos.get(modelo);
    if (!porModelo) {
      porModelo = new Map();
      g.grafos.set(modelo, porModelo);
    }
    const meta = modelo.meta || {};
    const arch = meta.arch || "Restaurador1D";
    const clave =
      arch === "TCN1D"
        ? `tcn:${Lp}`
        : `unet:${meta.c}:${meta.in_ch || 1}:${meta.dil_bot || 2}:${Lp}`;
    let grafo = porModelo.get(clave);
    if (grafo && !grafo.invalido) return grafo;
    if (!Number.isInteger(Lp) || Lp < 8 || Lp % 8 !== 0) {
      throw new Error("Lp inválido para WebGPU: " + Lp);
    }
    if (arch === "TCN1D") grafo = crearGrafoTcnGpu(device, modelo, Lp);
    else if (arch === "Restaurador1D" && meta.c)
      grafo = crearGrafoUnetGpu(device, modelo, Lp);
    else
      throw errorModeloGpu(
        "Modelo sin arquitectura/canales normalizados: " + arch,
      );
    grafo.invalido = false;
    g.listaGrafos.add(grafo);
    porModelo.set(clave, grafo);
    return grafo;
  }

  async function inferirGpu(modelo, perfilNormalizado) {
    const g = estadoAceleracion.gpu;
    if (!g.disponible || !g.device || g.roto)
      throw new Error("WebGPU no disponible");
    const device = g.device;
    const meta = modelo.meta || {};
    const L = perfilNormalizado.length;
    if (!Number.isFinite(L) || L < 8) {
      const error = new Error("Perfil demasiado corto para WebGPU: " + L);
      error.perfil = true;
      throw error;
    }
    const Lp = Math.ceil(L / 8) * 8;
    const inCh = meta.in_ch || 1;
    const entrada = new Float32Array(inCh * Lp);
    entrada.set(perfilNormalizado);
    if (inCh === 2) {
      const hp = altaFrecuencia(perfilNormalizado);
      entrada.set(hp, Lp);
    }
    const grafo = obtenerGrafoGpu(device, modelo, Lp);
    const espacio = grafo.espacio;
    let fallo = null;
    let errorScope = null;
    let scopeAbierto = false;
    try {
      device.pushErrorScope("validation");
      scopeAbierto = true;
      device.queue.writeBuffer(espacio.buffers.get("entrada"), 0, entrada);
      const encoder = device.createCommandEncoder({ label: "restauracion" });
      // Un pase por operación: la siguiente lee lo que escribió la anterior.
      for (const op of grafo.ops) {
        const pass = encoder.beginComputePass();
        pass.setPipeline(g.pipelines[op.pipeline]);
        pass.setBindGroup(0, op.bindGroup);
        pass.dispatchWorkgroups(Math.ceil(op.len / 64), op.out_c, 1);
        pass.end();
      }
      encoder.copyBufferToBuffer(
        espacio.buffers.get("salida"),
        0,
        espacio.staging,
        0,
        L * 4,
      );
      device.queue.submit([encoder.finish()]);
    } finally {
      if (scopeAbierto) {
        try {
          fallo = await esperarConLimite(
            device.popErrorScope().catch(() => null),
            5000,
            "tiempo agotado al cerrar el scope de WebGPU",
          );
        } catch (err) {
          errorScope = err;
        }
      }
    }
    if (errorScope) throw errorScope;
    if (fallo) {
      const error = new Error("Error de validación WebGPU: " + fallo.message);
      error.validacion = true;
      throw error;
    }
    let mapeado = false;
    try {
      await esperarConLimite(
        espacio.staging.mapAsync(GPUMapMode.READ),
        10000,
        "tiempo agotado al leer el resultado de WebGPU",
      );
      mapeado = true;
      return new Float32Array(
        espacio.staging.getMappedRange(0, L * 4).slice(0),
      );
    } finally {
      if (mapeado) {
        try {
          espacio.staging.unmap();
        } catch (err) {
          /* ya desmapeado */
        }
      }
    }
  }

  function idNumericoModelo(modelo) {
    if (!modelo || typeof modelo !== "object") return 0;
    let id = idsModelo.get(modelo);
    if (!id) {
      id = siguienteIdModelo;
      siguienteIdModelo += 1;
      idsModelo.set(modelo, id);
    }
    return id;
  }

  // El ArrayBuffer que devuelve esta función queda cacheado en
  // `pesosEmpaquetados`; no debe transferirse en postMessage (solo clonarse)
  // mientras siga en la caché.
  function empaquetarPesos(modelo) {
    if (!modelo || !modelo.meta || !modelo.red)
      throw new Error("Modelo incompleto para el worker");
    const cache = pesosEmpaquetados.get(modelo);
    if (cache) return cache;
    const meta = modelo.meta;
    if (!Array.isArray(meta.layers)) throw new Error("Modelo sin meta.layers");
    const total = meta.layers.reduce(
      (suma, capa) => suma + capa.shape.reduce((a, b) => a * b, 1),
      0,
    );
    const salida = new Float32Array(total);
    let pos = 0;
    for (const capa of meta.layers) {
      const coincide = /^(.*)\.(weight|bias)$/.exec(capa.name);
      if (!coincide)
        throw new Error("Capa desconocida en el modelo: " + capa.name);
      const datos = modelo.red[coincide[1]];
      const arreglo =
        datos && (coincide[2] === "weight" ? datos.peso : datos.sesgo);
      if (!arreglo)
        throw new Error("Falta la capa " + coincide[1] + " en el modelo");
      salida.set(arreglo, pos);
      pos += arreglo.length;
    }
    const buffer = salida.buffer;
    pesosEmpaquetados.set(modelo, buffer);
    return buffer;
  }

  function rechazarTareasWorker(w, err, filtro = null) {
    for (const [id, tarea] of w.tareas) {
      if (filtro && !filtro(tarea)) continue;
      w.tareas.delete(id);
      clearTimeout(tarea.temporizador);
      try {
        tarea.reject(err);
      } catch (error) {
        /* ya rechazada */
      }
    }
  }

  function manejarMensajeWorker(indice, mensaje) {
    const w = estadoAceleracion.workers;
    if (!mensaje || typeof mensaje !== "object") return;
    const tarea = w.tareas.get(mensaje.id);
    if (!tarea || tarea.indice !== indice) return;
    w.tareas.delete(mensaje.id);
    clearTimeout(tarea.temporizador);
    if (mensaje.ok === false || mensaje.tipo === "error") {
      const error = new Error(
        mensaje.error || "El worker de restauración falló",
      );
      if (mensaje.codigo) error.codigo = mensaje.codigo;
      tarea.reject(error);
      return;
    }
    tarea.resolve(mensaje);
  }

  function fallarWorker(indice, err) {
    const w = estadoAceleracion.workers;
    rechazarTareasWorker(w, err, (tarea) => tarea.indice === indice);
  }

  function enviarMensajeWorker(
    indice,
    mensaje,
    listaOverride = null,
    timeoutMs = TIMEOUT_WORKER_MS,
  ) {
    const w = estadoAceleracion.workers;
    const id = w.siguienteId;
    w.siguienteId += 1;
    return new Promise((resolve, reject) => {
      const worker = (listaOverride || w.lista)[indice];
      if (!worker) {
        reject(new Error("Worker de restauración no disponible"));
        return;
      }
      const temporizador = setTimeout(() => {
        const tarea = w.tareas.get(id);
        if (!tarea) return;
        w.tareas.delete(id);
        const error = new Error(
          "tiempo agotado esperando al worker de restauración",
        );
        error.transitorio = true;
        tarea.reject(error);
      }, timeoutMs);
      w.tareas.set(id, { resolve, reject, indice, temporizador });
      try {
        worker.postMessage({ ...mensaje, id });
      } catch (err) {
        w.tareas.delete(id);
        clearTimeout(temporizador);
        reject(err);
      }
    });
  }

  async function iniciarWorkers(opciones = {}) {
    const w = estadoAceleracion.workers;
    const opc = { ...estadoAceleracion.opciones, ...opciones };
    estadoAceleracion.opciones = opc;
    if (w.inicializando) return w.inicializando;
    if (w.probado && (!w.reintentoEn || Date.now() < w.reintentoEn))
      return w.disponibles;
    if (w.probado && w.reintentoEn && Date.now() >= w.reintentoEn) {
      for (const worker of w.lista) {
        try {
          worker.terminate();
        } catch (err) {
          /* worker ya terminado */
        }
      }
      rechazarTareasWorker(w, new Error("worker pool reiniciado"));
      w.lista = [];
      w.cachePorWorker = [];
      w.pendientesPorWorker = [];
      w.disponibles = false;
      w.probado = false;
      w.reintentoEn = 0;
    }
    const generacion = estadoAceleracion.generacion;
    w.inicializando = (async () => {
      let lista = [];
      let cachePorWorker = [];
      let pendientesPorWorker = [];
      try {
        if (typeof Worker === "undefined") {
          w.razon = "sin-Worker";
          return false;
        }
        const urls = obtenerUrlsAceleracion(opc);
        if (!urls.urlWorker || !urls.urlModulo || !urls.urlEscaneo) {
          w.razon = "urls-incompletas";
          console.warn(
            "No se pudo inicializar la aceleración por workers: URLs versionadas incompletas",
          );
          return false;
        }
        const cores =
          typeof navigator !== "undefined" &&
          Number.isFinite(navigator.hardwareConcurrency)
            ? navigator.hardwareConcurrency
            : 2;
        const memoria =
          typeof navigator !== "undefined" &&
          Number.isFinite(navigator.deviceMemory)
            ? navigator.deviceMemory
            : null;
        let cuantos = Math.max(1, Math.min(MAX_WORKERS_RESTAURACION, cores));
        if (memoria !== null && memoria <= MEMORIA_BAJA_GB) {
          cuantos = Math.min(cuantos, MAX_WORKERS_MEMORIA_BAJA);
        }
        if (Number.isFinite(opc.maxWorkers) && opc.maxWorkers > 0) {
          cuantos = Math.min(cuantos, Math.floor(opc.maxWorkers));
        }
        for (let i = 0; i < cuantos; i += 1) {
          const worker = new Worker(urls.urlWorker);
          worker.onmessage = (evento) => manejarMensajeWorker(i, evento.data);
          worker.onerror = (evento) => {
            const texto =
              evento && evento.message ? evento.message : "error de worker";
            console.warn("Worker de restauración falló:", texto);
            fallarWorker(i, new Error(texto));
            w.disponibles = false;
            w.razon = texto;
            w.reintentoEn = Date.now() + 30000;
          };
          worker.onmessageerror = () => {
            fallarWorker(i, new Error("mensaje inválido del worker"));
          };
          lista.push(worker);
          cachePorWorker.push(new Set());
          pendientesPorWorker.push(new Set());
        }
        await Promise.all(
          lista.map((_, indice) =>
            enviarMensajeWorker(
              indice,
              {
                tipo: "init",
                urlEscaneo: urls.urlEscaneo,
                urlModulo: urls.urlModulo,
              },
              lista,
            ),
          ),
        );
        if (generacion !== estadoAceleracion.generacion) {
          for (const worker of lista) {
            try {
              worker.terminate();
            } catch (err) {
              /* inicialización descartada */
            }
          }
          return false;
        }
        w.urls = urls;
        w.lista = lista;
        w.cachePorWorker = cachePorWorker;
        w.pendientesPorWorker = pendientesPorWorker;
        w.disponibles = true;
        w.razon = "";
        return true;
      } catch (err) {
        for (const worker of lista) {
          try {
            worker.terminate();
          } catch (error) {
            /* ya terminado */
          }
        }
        rechazarTareasWorker(w, err);
        if (generacion === estadoAceleracion.generacion) {
          w.lista = [];
          w.cachePorWorker = [];
          w.pendientesPorWorker = [];
          w.disponibles = false;
          w.razon =
            err && err.codigo === "modulo-no-carga"
              ? "modulo-no-carga"
              : String(err && err.message ? err.message : err);
        }
        return false;
      } finally {
        if (generacion === estadoAceleracion.generacion) {
          w.probado = true;
          w.inicializando = null;
          if (w.disponibles) w.reintentoEn = 0;
          else w.reintentoEn = Date.now() + 30000;
        }
      }
    })();
    return w.inicializando;
  }

  async function restaurarEnWorkers(modelo, perfiles) {
    await iniciarWorkers();
    const w = estadoAceleracion.workers;
    if (!w.disponibles || !w.lista.length) return null;
    const clave = idNumericoModelo(modelo);
    let pesos = null;
    const tareas = perfiles.map((perfil, indice) => {
      const indiceWorker = (w.rotacion + indice) % w.lista.length;
      // `perfil` ya llega normalizado; el worker no vuelve a normalizar.
      const mensaje = { tipo: "restaurar", clave, perfil };
      const cache = w.cachePorWorker[indiceWorker];
      const pendiente = w.pendientesPorWorker[indiceWorker];
      const yaEnviado = Boolean(cache && cache.has(clave));
      const enPendiente = Boolean(pendiente && pendiente.has(clave));
      const enviarPesos = !yaEnviado && !enPendiente;
      if (enviarPesos) {
        if (!pesos) pesos = empaquetarPesos(modelo);
        // Los pesos se envían una sola vez por worker y modelo: el clon
        // estructurado ocurre al cargar el modelo, no en cada cuadro. Se manda
        // una copia para que una futura transferencia no detache la caché.
        mensaje.meta = modelo.meta;
        mensaje.pesos = pesos.slice(0);
        if (pendiente) pendiente.add(clave);
      }
      const espera = enviarPesos ? TIMEOUT_WORKER_CARGA_MS : TIMEOUT_WORKER_MS;
      return enviarMensajeWorker(indiceWorker, mensaje, null, espera).then(
        (respuesta) => {
          let restaurado;
          if (respuesta.restaurado instanceof Float32Array)
            restaurado = respuesta.restaurado;
          else if (respuesta.restaurado instanceof ArrayBuffer)
            restaurado = new Float32Array(respuesta.restaurado);
          else restaurado = new Float32Array(respuesta.restaurado || []);
          if (restaurado.length !== perfil.length) {
            if (enviarPesos && pendiente) pendiente.delete(clave);
            throw new Error("El worker devolvió un perfil restaurado inválido");
          }
          if (enviarPesos) {
            if (pendiente) pendiente.delete(clave);
            if (cache) cache.add(clave);
          }
          return restaurado;
        },
        (err) => {
          if (enviarPesos && pendiente) pendiente.delete(clave);
          throw err;
        },
      );
    });
    w.rotacion = (w.rotacion + perfiles.length) % w.lista.length;
    return Promise.all(tareas);
  }

  function marcarWorkersFallidos(err) {
    const w = estadoAceleracion.workers;
    w.disponibles = false;
    w.razon = String(err && err.message ? err.message : err);
    w.reintentoEn = Date.now() + 30000;
  }

  async function decodificarEnWorkers(mensaje) {
    await iniciarWorkers();
    const w = estadoAceleracion.workers;
    if (!w.disponibles || !w.lista.length) {
      const error = new Error("workers no disponibles");
      error.sinWorkers = true;
      throw error;
    }
    const indice = w.rotacion;
    w.rotacion = (w.rotacion + 1) % w.lista.length;
    const espera =
      mensaje.modo === "legado" ? TIMEOUT_WORKER_LEGADO_MS : TIMEOUT_WORKER_MS;
    const respuesta = await enviarMensajeWorker(indice, mensaje, null, espera);
    return respuesta.resultado === undefined ? null : respuesta.resultado;
  }

  function normalizarPatron(valor) {
    let fuente = PATRON_GUIA.source;
    let flags = PATRON_GUIA.flags.replace(/[gy]/g, "");
    if (valor instanceof RegExp) {
      fuente = valor.source;
      flags = valor.flags.replace(/[gy]/g, "");
    } else if (typeof valor === "string" && valor) {
      fuente = valor;
      flags = "";
    }
    try {
      return new RegExp(fuente, flags);
    } catch (err) {
      console.warn("Patrón de restauración inválido; se usa PATRON_GUIA:", err);
      return new RegExp(
        PATRON_GUIA.source,
        PATRON_GUIA.flags.replace(/[gy]/g, ""),
      );
    }
  }

  function crearValidadorPatron(opciones = {}) {
    if (typeof opciones.validador === "function") return opciones.validador;
    let patron = normalizarPatron(PATRON_GUIA);
    if (typeof opciones.patron === "string" && opciones.patron) {
      const flags =
        typeof opciones.patronFlags === "string"
          ? opciones.patronFlags.replace(/[gy]/g, "")
          : "";
      try {
        patron = normalizarPatron(new RegExp(opciones.patron, flags));
      } catch (err) {
        console.warn(
          "Patrón de restauración inválido; se usa PATRON_GUIA:",
          err,
        );
        patron = normalizarPatron(PATRON_GUIA);
      }
    }
    return (texto) => patron.test(texto);
  }

  // `opciones.patron` (source) y `opciones.patronFlags` (sin `g`) permiten que el
  // worker use el mismo patrón que el hilo principal; `opciones.validador` tiene
  // prioridad cuando se decodifica en el hilo principal.
  function decodificarPerfilCompleto(restaurado, opciones = {}) {
    const api =
      opciones.api ||
      (typeof window !== "undefined" && window.EscaneoBarras
        ? window.EscaneoBarras.utilidades
        : null);
    if (!api) return null;
    const validador = crearValidadorPatron(opciones);
    const umbral = opciones.umbral ?? UMBRALES_RESIDUO.aceptable;
    let blando = decodificarPerfilGram(restaurado, api, validador, { umbral });
    if (opciones.longitudAutomatica !== false) {
      const porLongitud = decodificarLongitudAutomatica(
        restaurado,
        api,
        validador,
        { umbral },
      );
      if (porLongitud && (!blando || porLongitud.resid < blando.resid))
        blando = porLongitud;
    }
    if (!blando || !blando.texto) return null;
    return { texto: blando.texto, costo: blando.costo, resid: blando.resid };
  }

  function decodificarPerfilLegado(restaurado, opciones = {}) {
    // Alias de la API pública que usan el worker y restaurarCadenaAsync; el
    // trabajo real es el mismo decodificador síncrono del restaurador legado.
    return decodificarPerfilRestaurado(restaurado, opciones);
  }

  async function prepararAceleracion(opciones = {}) {
    const g = estadoAceleracion.gpu;
    const w = estadoAceleracion.workers;
    const hayWorkers = estadoAceleracion.info.workers > 0;
    if (
      g.probado &&
      w.probado &&
      (!g.reintentoEn || Date.now() < g.reintentoEn) &&
      (!w.reintentoEn || Date.now() < w.reintentoEn) &&
      estadoAceleracion.info.gpu === g.disponible &&
      estadoAceleracion.info.workers === w.lista.length &&
      hayWorkers === w.disponibles
    ) {
      return { ...estadoAceleracion.info };
    }
    const gpu = await esperarConLimite(
      iniciarWebGPU(),
      8000,
      "tiempo agotado inicializando WebGPU",
    ).catch(() => false);
    const workers = await esperarConLimite(
      iniciarWorkers(opciones),
      8000,
      "tiempo agotado inicializando workers",
    ).catch(() => false);
    estadoAceleracion.info = {
      backend: gpu ? "webgpu" : workers ? "workers" : "js",
      gpu,
      workers: workers ? estadoAceleracion.workers.lista.length : 0,
      razon: gpu ? "" : estadoAceleracion.gpu.razon,
      razonWorkers: workers ? "" : estadoAceleracion.workers.razon,
      gpuInfo: gpu ? estadoAceleracion.gpu.adaptador : null,
    };
    return { ...estadoAceleracion.info };
  }

  function informacionAceleracion() {
    return { ...estadoAceleracion.info };
  }

  function verificarLoteRestaurado(resultados, lista) {
    if (!Array.isArray(resultados) || resultados.length !== lista.length) {
      throw new Error("La restauración devolvió un lote de tamaño inesperado");
    }
    return resultados.map((restaurado, indice) => {
      if (
        !(restaurado instanceof Float32Array) ||
        restaurado.length !== lista[indice].length
      ) {
        throw new Error(
          "Perfil restaurado con longitud inesperada en el índice " + indice,
        );
      }
      return restaurado;
    });
  }

  // Devuelve null si la generación cambió o la aceleración fue liberada; los
  // llamadores tratan null como cancelación y no como lectura válida.
  async function restaurarPerfilesAsync(modelo, perfiles, opciones = {}) {
    const lista = Array.isArray(perfiles) ? perfiles : [perfiles];
    if (!modelo) return null;
    if (!lista.length) return [];
    if (
      lista.some(
        (perfil) =>
          !perfil || typeof perfil.length !== "number" || !perfil.length,
      )
    ) {
      throw new Error("Perfil vacío en el lote de restauración");
    }
    const generacion = estadoAceleracion.generacion;
    await prepararAceleracion(opciones);
    if (generacion !== estadoAceleracion.generacion) return null;
    const normalizados = lista.map((perfil) => normalizar(perfil));
    const g = estadoAceleracion.gpu;
    if (g.disponible && !g.roto && !g.modelosFallidos.has(modelo)) {
      try {
        const tareas = normalizados.map((normalizado) =>
          encolarGpu(() => inferirGpu(modelo, normalizado)),
        );
        return verificarLoteRestaurado(await Promise.all(tareas), lista);
      } catch (err) {
        if (err && err.modelo) {
          g.modelosFallidos.add(modelo);
          console.warn("Modelo sin soporte WebGPU; se usa el respaldo:", err);
        } else if (err && err.perfil) {
          console.warn(
            "Perfil no válido para WebGPU; se usa el respaldo:",
            err,
          );
        } else if (err && err.validacion) {
          console.warn(
            "Error de validación WebGPU; se usa el respaldo para este lote:",
            err,
          );
        } else {
          console.warn("Inferencia WebGPU falló; se usa el respaldo:", err);
          marcarGpuFallida(err);
        }
      }
    }
    if (estadoAceleracion.workers.disponibles) {
      try {
        const salida = await restaurarEnWorkers(modelo, normalizados);
        if (salida) return verificarLoteRestaurado(salida, lista);
      } catch (err) {
        if (err && err.liberada) return null;
        if (!(err && err.transitorio)) marcarWorkersFallidos(err);
        console.warn("Workers de restauración fallaron; se usa JS:", err);
      }
    }
    if (generacion !== estadoAceleracion.generacion) return null;
    const salida = normalizados.map((normalizado) =>
      restaurarPerfilNormalizado(modelo, normalizado),
    );
    return verificarLoteRestaurado(salida, lista);
  }

  async function intentarDecodificarEnWorkers(mensaje, etiqueta) {
    if (!estadoAceleracion.workers.disponibles)
      return { intentado: false, cancelado: false };
    try {
      return {
        intentado: true,
        cancelado: false,
        valor: await decodificarEnWorkers(mensaje),
      };
    } catch (err) {
      if (err && err.liberada) return { intentado: true, cancelado: true };
      if (!err || !err.sinWorkers) {
        if (!(err && err.transitorio)) marcarWorkersFallidos(err);
        console.warn(etiqueta, err);
      }
      return { intentado: false, cancelado: false };
    }
  }

  // Devuelve null si no hay lectura; lanza un error con `liberada` si la
  // generación cambió o la aceleración fue liberada.
  async function decodificarBlandoAsync(restaurado, opciones = {}) {
    const generacion = estadoAceleracion.generacion;
    if (!(restaurado instanceof Float32Array) || !restaurado.length)
      return null;
    await prepararAceleracion(opciones);
    if (generacion !== estadoAceleracion.generacion)
      throw errorCancelacionAceleracion();
    const validadorPropio = typeof opciones.validador === "function";
    if (!validadorPropio) {
      const intento = await intentarDecodificarEnWorkers(
        {
          tipo: "decodificar",
          modo: "blando",
          restaurado: new Float32Array(restaurado),
          umbral: opciones.umbral ?? UMBRALES_RESIDUO.aceptable,
          patron: opciones.patron,
          patronFlags: opciones.patronFlags,
          longitudAutomatica: opciones.longitudAutomatica !== false,
        },
        "Decodificación en worker falló; se usa el hilo principal:",
      );
      if (intento.cancelado) throw errorCancelacionAceleracion();
      if (intento.intentado) return intento.valor;
    }
    const hayUtil =
      opciones.api ||
      (typeof window !== "undefined" && window.EscaneoBarras
        ? window.EscaneoBarras.utilidades
        : null);
    if (!hayUtil) {
      throw new Error(
        "Utilidades de escaneo no disponibles para decodificar la restauración",
      );
    }
    return decodificarPerfilCompleto(restaurado, opciones);
  }

  // Devuelve null si la generación cambió o la aceleración fue liberada; ese
  // caso es cancelación y el llamador debe comprobar la generación antes de
  // interpretarlo como ausencia de lectura.
  async function decodificarLegadoAsync(restaurado, opciones = {}) {
    const generacion = estadoAceleracion.generacion;
    if (!(restaurado instanceof Float32Array) || !restaurado.length) return [];
    await prepararAceleracion(opciones);
    if (generacion !== estadoAceleracion.generacion) return null;
    const intento = await intentarDecodificarEnWorkers(
      {
        tipo: "decodificar",
        modo: "legado",
        restaurado: new Float32Array(restaurado),
        patron: opciones.patron,
        patronFlags: opciones.patronFlags,
      },
      "Decodificación legado en worker falló; se usa el hilo principal:",
    );
    if (intento.cancelado) return null;
    if (intento.intentado) return intento.valor;
    return decodificarPerfilLegado(restaurado, opciones);
  }

  async function restaurarCadenaAsync(modelos, perfil, opciones = {}) {
    const lista = (Array.isArray(modelos) ? modelos : [modelos]).filter(
      Boolean,
    );
    const generacion = estadoAceleracion.generacion;
    const vacio = () => ({
      restaurado: null,
      candidatos: [],
      restauradoAcumulador: null,
    });
    if (!lista.length) return vacio();
    await prepararAceleracion(opciones);
    if (generacion !== estadoAceleracion.generacion) return null;
    let primero = null;
    let respaldo = null;
    let restauradoAcumulador = null;
    for (let i = 0; i < lista.length; i += 1) {
      if (generacion !== estadoAceleracion.generacion) return null;
      const lote = await restaurarPerfilesAsync(lista[i], [perfil], opciones);
      if (generacion !== estadoAceleracion.generacion) return null;
      if (lote === null) return null;
      const restaurado = Array.isArray(lote) ? lote[0] : null;
      if (!restaurado)
        throw new Error("La restauración en cadena no devolvió perfil");
      if (i === 1) restauradoAcumulador = restaurado;
      const candidatos = await decodificarLegadoAsync(restaurado, opciones);
      if (generacion !== estadoAceleracion.generacion) return null;
      if (candidatos === null) return null;
      const salida = {
        restaurado,
        candidatos: Array.isArray(candidatos) ? candidatos : [],
      };
      if (!primero) primero = salida;
      if (salida.candidatos.some(esCandidatoFuerte))
        return { ...salida, restauradoAcumulador };
      if (!respaldo && salida.candidatos.length) respaldo = salida;
    }
    if (respaldo) return { ...respaldo, restauradoAcumulador };
    const base = primero || vacio();
    return { ...base, restauradoAcumulador };
  }

  function liberarAceleracion() {
    estadoAceleracion.generacion += 1;
    const g = estadoAceleracion.gpu;
    destruirRecursosGpu();
    g.probado = false;
    g.disponible = false;
    g.inicializando = null;
    g.roto = false;
    g.razon = "";
    g.adaptador = null;
    g.reintentoEn = 0;
    g.cola = Promise.resolve();

    const w = estadoAceleracion.workers;
    for (const worker of w.lista) {
      try {
        worker.terminate();
      } catch (err) {
        /* worker ya terminado */
      }
    }
    rechazarTareasWorker(w, errorCancelacionAceleracion());
    w.probado = false;
    w.disponibles = false;
    w.inicializando = null;
    w.lista = [];
    w.urls = null;
    w.rotacion = 0;
    w.cachePorWorker = [];
    w.pendientesPorWorker = [];
    w.razon = "";
    w.reintentoEn = 0;
    estadoAceleracion.opciones = {};
    estadoAceleracion.info = {
      backend: "js",
      gpu: false,
      workers: 0,
      razon: "",
      razonWorkers: "",
      gpuInfo: null,
    };
  }

  async function cargarModelo(opciones = {}) {
    if (!restauracionIaActiva()) {
      modeloCargado = null;
      promesaCarga = null;
      return null;
    }
    if (modeloCargado) return modeloCargado;
    if (promesaCarga) return promesaCarga;
    const generacion = generacionModelos;
    let promesa;
    promesa = (async () => {
      let meta = opciones.meta;
      let buffer = opciones.buffer;
      if (!meta || !buffer) {
        const urlMeta = opciones.urlMeta || "/static/modelo_restauracion.json";
        const urlBin = opciones.urlBin || "/static/modelo_restauracion.bin";
        const [rm, rb] = await Promise.all([fetch(urlMeta), fetch(urlBin)]);
        if (!rm.ok || !rb.ok)
          throw new Error("No se pudo cargar el modelo de restauración");
        meta = await rm.json();
        buffer = await rb.arrayBuffer();
      }
      const red = leerPesos(meta, buffer);
      if (!restauracionIaActiva() || generacion !== generacionModelos)
        return null;
      return { meta, red };
    })()
      .then((modelo) => {
        if (
          !modelo ||
          !restauracionIaActiva() ||
          generacion !== generacionModelos
        ) {
          if (promesaCarga === promesa) promesaCarga = null;
          return null;
        }
        modeloCargado = modelo;
        prepararAceleracion().catch(() => {});
        return modelo;
      })
      .catch((err) => {
        if (promesaCarga === promesa) promesaCarga = null;
        throw err;
      });
    promesaCarga = promesa;
    return promesa;
  }

  async function cargarModelos(opciones = {}) {
    if (!restauracionIaActiva()) {
      modelosCargados = null;
      promesaModelos = null;
      return null;
    }
    if (modelosCargados) return modelosCargados;
    if (promesaModelos) return promesaModelos;
    const generacion = generacionModelos;
    const urls = opciones.urls || [
      {
        urlMeta: "/static/modelo_restauracion_v22.json",
        urlBin: "/static/modelo_restauracion_v22.bin",
      },
      {
        urlMeta: "/static/modelo_restauracion_v21.json",
        urlBin: "/static/modelo_restauracion_v21.bin",
      },
      {
        urlMeta: "/static/modelo_restauracion.json",
        urlBin: "/static/modelo_restauracion.bin",
      },
      {
        urlMeta: "/static/modelo_restauracion_v19.json",
        urlBin: "/static/modelo_restauracion_v19.bin",
      },
      {
        urlMeta: "/static/modelo_restauracion_v17.json",
        urlBin: "/static/modelo_restauracion_v17.bin",
      },
      {
        urlMeta: "/static/modelo_restauracion_v12.json",
        urlBin: "/static/modelo_restauracion_v12.bin",
      },
      {
        urlMeta: "/static/modelo_restauracion_v11.json",
        urlBin: "/static/modelo_restauracion_v11.bin",
      },
      {
        urlMeta: "/static/modelo_restauracion_v9.json",
        urlBin: "/static/modelo_restauracion_v9.bin",
      },
    ];
    let promesa;
    promesa = Promise.all(
      urls.map(async (u) => {
        if (!restauracionIaActiva() || generacion !== generacionModelos)
          return null;
        const r = await Promise.all([fetch(u.urlMeta), fetch(u.urlBin)]);
        if (!r[0].ok || !r[1].ok)
          throw new Error(
            "No se pudo cargar el modelo de restauración: " + u.urlMeta,
          );
        const meta = await r[0].json();
        const buffer = await r[1].arrayBuffer();
        if (!restauracionIaActiva() || generacion !== generacionModelos)
          return null;
        return { meta, red: leerPesos(meta, buffer) };
      }),
    )
      .then((modelos) => {
        if (
          !restauracionIaActiva() ||
          generacion !== generacionModelos ||
          !modelos ||
          modelos.some((m) => !m || !m.red)
        ) {
          if (promesaModelos === promesa) {
            promesaModelos = null;
            modelosCargados = null;
          }
          return null;
        }
        modelosCargados = modelos;
        prepararAceleracion().catch(() => {});
        return modelos;
      })
      .catch((err) => {
        if (promesaModelos === promesa) promesaModelos = null;
        throw err;
      });
    promesaModelos = promesa;
    return promesa;
  }

  function esCandidatoFuerte(c) {
    return Boolean(
      c &&
      (c.veces >= 20 ||
        (c.resid !== undefined && c.resid < UMBRALES_RESIDUO.segundaPasada)),
    );
  }

  function crearRestauradorMultiple(modelos) {
    const lista = Array.isArray(modelos) ? modelos : [modelos];
    const restauradores = lista.map((m) => crearRestaurador(m));
    return {
      cargarPerfil(perfil) {
        let primero = null;
        let respaldo = null;
        let restauradoAcumulador = null;
        for (let i = 0; i < restauradores.length; i += 1) {
          const out = restauradores[i].cargarPerfil(perfil);
          if (i === 1) restauradoAcumulador = out.restaurado;
          if (!primero) primero = out;
          if (out.candidatos.some(esCandidatoFuerte))
            return { ...out, restauradoAcumulador };
          if (!respaldo && out.candidatos.length) respaldo = out;
        }
        if (respaldo) return { ...respaldo, restauradoAcumulador };
        const base = primero || {
          restaurado: new Float32Array(perfil.length),
          candidatos: [],
          ranking: [],
        };
        return { ...base, restauradoAcumulador };
      },
      reiniciar() {
        for (const r of restauradores) r.reiniciar();
      },
    };
  }

  function restaurarPerfilNormalizado(modelo, normalizado) {
    const meta = modelo && modelo.meta ? modelo.meta : {};
    if (meta.arch === "TCN1D") {
      return inferirTCN(modelo.red, normalizado, {
        ch: meta.ch || 64,
        in_ch: meta.in_ch || 1,
        k: meta.k || 5,
        dilations: meta.dilations || DILATACIONES_TCN,
      });
    }
    if (meta.arch !== "Restaurador1D" || !meta.c) {
      throw new Error(
        "Modelo sin arquitectura/canales normalizados: " + meta.arch,
      );
    }
    return inferir(modelo.red, normalizado, {
      c: meta.c,
      in_ch: meta.in_ch || 1,
      dil_bot: meta.dil_bot || 2,
    });
  }

  function restaurarPerfil(modelo, perfil) {
    return restaurarPerfilNormalizado(modelo, normalizar(perfil));
  }

  // --- Decodificación soft por máxima verosimilitud (Code128) ---
  // Trata la salida restaurada como probabilidad de barra por píxel, ajusta la
  // rejilla de módulos y decodifica con DP sobre el checksum módulo 103.
  let bitsCode128Cache = null;
  function bitsCode128(api) {
    if (bitsCode128Cache) return bitsCode128Cache;
    const texto = api.patronesCode128;
    if (typeof texto !== "string" || texto.length < 106 * 6) return null;
    const simbolos = [];
    for (let v = 0; v < 106; v += 1) {
      const bits = new Uint8Array(11);
      let pos = 0;
      for (let k = 0; k < 6; k += 1) {
        const ancho = texto.charCodeAt(v * 6 + k) - 48;
        if (k % 2 === 0) for (let j = 0; j < ancho; j += 1) bits[pos + j] = 1;
        pos += ancho;
      }
      simbolos.push(bits);
    }
    const parada = new Uint8Array(13);
    const anchosParada = [2, 3, 3, 1, 1, 1, 2];
    let pos = 0;
    for (let k = 0; k < 7; k += 1) {
      if (k % 2 === 0)
        for (let j = 0; j < anchosParada[k]; j += 1) parada[pos + j] = 1;
      pos += anchosParada[k];
    }
    const guia = [];
    for (const ch of "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-")
      guia.push(ch.charCodeAt(0) - 32);
    guia.sort((a, b) => a - b);
    bitsCode128Cache = { simbolos, parada, guia };
    return bitsCode128Cache;
  }

  const SIGMA_BASE_LECTURA = 0.8;
  function tablaCostesSimbolo(
    r,
    xst,
    w,
    L,
    bitsLista,
    sigma = SIGMA_BASE_LECTURA,
  ) {
    const i0 = Math.max(0, Math.floor(xst));
    const i1 = Math.min(r.length, Math.ceil(xst + L * w));
    const pLen = i1 - i0;
    if (pLen < Math.max(4, Math.floor(w))) return null;
    const obs = new Float32Array(pLen);
    let obs2 = 0;
    for (let p = 0; p < pLen; p += 1) {
      const v = r[i0 + p];
      obs[p] = v;
      obs2 += v * v;
    }
    const mods = new Float32Array(L * pLen);
    const dots = new Float32Array(L);
    const gram = new Float32Array(L * L);
    const invRaiz = 1 / (Math.SQRT2 * sigma);
    for (let m = 0; m < L; m += 1) {
      const l = xst + m * w;
      const rr = l + w;
      let dot = 0;
      for (let p = 0; p < pLen; p += 1) {
        const x = i0 + p + 0.5;
        const v = 0.5 * (erf((rr - x) * invRaiz) - erf((l - x) * invRaiz));
        mods[m * pLen + p] = v;
        dot += v * obs[p];
      }
      dots[m] = dot;
      for (let k = 0; k <= m; k += 1) {
        let g = 0;
        const offM = m * pLen;
        const offK = k * pLen;
        for (let p = 0; p < pLen; p += 1) g += mods[offM + p] * mods[offK + p];
        gram[m * L + k] = g;
        gram[k * L + m] = g;
      }
    }
    if (!bitsLista || !bitsLista.length) return { obs2, dots, gram, L };
    const costes = new Float32Array(bitsLista.length);
    for (let v = 0; v < bitsLista.length; v += 1) {
      const bits = bitsLista[v];
      let lineal = 0;
      let cuadratico = 0;
      for (let m = 0; m < L; m += 1) {
        if (!bits[m]) continue;
        lineal += dots[m];
        for (let k = 0; k < L; k += 1) {
          if (bits[k]) cuadratico += gram[m * L + k];
        }
      }
      costes[v] = obs2 - 2 * lineal + cuadratico;
    }
    return { costes };
  }

  function costoParada(r, xst, w, bitsParada, sigma = SIGMA_BASE_LECTURA) {
    const L = 13;
    const base = tablaCostesSimbolo(r, xst, w, L, null, sigma);
    if (!base) return Infinity;
    let lineal = 0;
    let cuadratico = 0;
    for (let m = 0; m < L; m += 1) {
      if (!bitsParada[m]) continue;
      lineal += base.dots[m];
      for (let k = 0; k < L; k += 1)
        if (bitsParada[k]) cuadratico += base.gram[m * L + k];
    }
    return base.obs2 - 2 * lineal + cuadratico;
  }

  function costoSlot(r, xst, w, bitsLista, sigma = SIGMA_BASE_LECTURA) {
    const tabla = tablaCostesSimbolo(r, xst, w, 11, bitsLista, sigma);
    return tabla ? tabla.costes : null;
  }

  function transcribirYValidar(api, vals, validador) {
    try {
      const texto = api.transcribir(vals, validador);
      return texto || null;
    } catch (err) {
      return null;
    }
  }

  function decodificarConGeometria(
    r,
    x0,
    w,
    nData,
    bits,
    api,
    validador,
    opciones = {},
  ) {
    const wMin = opciones.wMin ?? 0.5;
    if (!(w >= wMin) || !(nData >= 1)) return null;
    const totalMods = 11 * (nData + 2) + 13;
    if (x0 < -1 || x0 + totalMods * w > r.length + 3) return null;
    const sigma = opciones.sigma ?? SIGMA_BASE_LECTURA;
    const tablas = [];
    for (let j = 0; j < nData + 2; j += 1) {
      const xst = x0 + j * 11 * w;
      const t = costoSlot(r, xst, w, bits.simbolos, sigma);
      if (!t) return null;
      tablas.push(t);
    }
    const stopCost = costoParada(
      r,
      x0 + (nData + 2) * 11 * w,
      w,
      bits.parada,
      sigma,
    );
    if (!isFinite(stopCost)) return null;
    const simbolos = opciones.simbolos || null;
    const inicios = opciones.inicios || [103, 104, 105];
    let mejor = null;
    for (const inicio of inicios) {
      let coste = new Float64Array(103).fill(Infinity);
      const parentV = new Int16Array(nData * 103).fill(-1);
      const parentA = new Int16Array(nData * 103).fill(-1);
      coste[inicio % 103] = tablas[0][inicio];
      for (let i = 0; i < nData; i += 1) {
        const cs = tablas[1 + i];
        const siguiente = new Float64Array(103).fill(Infinity);
        const base = i * 103;
        for (let acc = 0; acc < 103; acc += 1) {
          const c = coste[acc];
          if (!isFinite(c)) continue;
          if (simbolos) {
            for (let k = 0; k < simbolos.length; k += 1) {
              const v = simbolos[k];
              const na = (acc + (i + 1) * v) % 103;
              const nc = c + cs[v];
              if (nc < siguiente[na]) {
                siguiente[na] = nc;
                parentV[base + na] = v;
                parentA[base + na] = acc;
              }
            }
          } else {
            for (let v = 0; v < 103; v += 1) {
              const na = (acc + (i + 1) * v) % 103;
              const nc = c + cs[v];
              if (nc < siguiente[na]) {
                siguiente[na] = nc;
                parentV[base + na] = v;
                parentA[base + na] = acc;
              }
            }
          }
        }
        coste = siguiente;
      }
      const check = tablas[nData + 1];
      for (let acc = 0; acc < 103; acc += 1) {
        const c = coste[acc];
        if (!isFinite(c)) continue;
        const total = c + check[acc] + stopCost;
        if (mejor && total >= mejor.costo) continue;
        const hist = new Array(nData);
        let actual = acc;
        let completo = true;
        for (let i = nData - 1; i >= 0; i -= 1) {
          const v = parentV[i * 103 + actual];
          if (v < 0) {
            completo = false;
            break;
          }
          hist[i] = v;
          actual = parentA[i * 103 + actual];
        }
        if (!completo) continue;
        const vals = [inicio, ...hist, acc];
        const texto = transcribirYValidar(api, vals, validador);
        if (texto && (!mejor || total < mejor.costo))
          mejor = { texto, costo: total };
      }
    }
    return mejor;
  }

  function bordesPerfil(r) {
    const e = [];
    for (let x = 1; x < r.length; x += 1) {
      const a = r[x - 1];
      const b = r[x];
      const aActivo = a >= 0.5;
      const bActivo = b >= 0.5;
      if (aActivo !== bActivo) {
        const den = b - a;
        const t = Math.abs(den) > 1e-6 ? (0.5 - a) / den : 0.5;
        e.push(x - 1 + t);
      }
    }
    return e;
  }

  function costeInicio(r, x0, w, bits) {
    let mejor = Infinity;
    const L = 11;
    const i0 = Math.max(0, Math.floor(x0 - 2));
    const i1 = Math.min(r.length, Math.ceil(x0 + L * w + 2));
    // tablaCostesSimbolo calcula sus propias observaciones y energía; aquí solo
    // se exige que la ventana de inicio tenga al menos 5 muestras.
    const pLen = i1 - i0;
    if (pLen < 5) return Infinity;
    let base;
    for (const v of [103, 104, 105]) {
      const t = tablaCostesSimbolo(r, x0, w, L, null);
      if (!t) return Infinity;
      base = t;
      // evaluar solo este patrón con la base ya calculada
      let lineal = 0,
        cuadratico = 0;
      const pattern = bits.simbolos[v];
      for (let m = 0; m < L; m += 1) {
        if (!pattern[m]) continue;
        lineal += base.dots[m];
        for (let k = 0; k < L; k += 1)
          if (pattern[k]) cuadratico += base.gram[m * L + k];
      }
      const c = Math.max(0, base.obs2 - 2 * lineal + cuadratico);
      if (c < mejor) mejor = c;
    }
    return mejor;
  }

  function estimarGeometrias(r, bits, nCandidatos = 2, opciones = {}) {
    if (!r || r.length < 80) return null;
    const wMin = opciones.wMin ?? 1.15;
    const wMax = opciones.wMax ?? 3.2;
    const altos = [];
    for (let i = 0; i < r.length; i += 1) if (r[i] > 0.25) altos.push(i);
    if (altos.length < 10) return null;
    const clusters = [];
    let ini = altos[0];
    let prev = altos[0];
    for (let k = 1; k < altos.length; k += 1) {
      const x = altos[k];
      if (x - prev > 24) {
        clusters.push([ini, prev]);
        ini = x;
      }
      prev = x;
    }
    clusters.push([ini, prev]);
    let cluster = clusters[0];
    let mejorConteo = -1;
    for (const cl of clusters) {
      let n = 0;
      for (let x = cl[0]; x <= cl[1]; x += 1) if (r[x] > 0.4) n += 1;
      if (n > mejorConteo) {
        mejorConteo = n;
        cluster = cl;
      }
    }
    const a = cluster[0];
    const b = cluster[1];
    const edges = bordesPerfil(r).filter((x) => x >= a - 2 && x <= b + 3);
    if (edges.length < 10) return null;
    const concentracion = (w) => {
      let c = 0,
        s = 0;
      const k = (2 * Math.PI) / w;
      for (const e of edges) {
        c += Math.cos(k * e);
        s += Math.sin(k * e);
      }
      return { rho: Math.hypot(c, s) / edges.length, ang: Math.atan2(s, c) };
    };
    let mejorW = 1.8;
    let mejorRho = -1;
    for (let w = wMin; w <= wMax; w += 0.004) {
      const { rho } = concentracion(w);
      if (rho > mejorRho) {
        mejorRho = rho;
        mejorW = w;
      }
    }
    const centro = mejorW;
    const wFin = Math.min(wMax, centro + 0.01);
    for (let w = Math.max(wMin, centro - 0.01); w <= wFin; w += 0.00025) {
      const { rho } = concentracion(w);
      if (rho > mejorRho) {
        mejorRho = rho;
        mejorW = w;
      }
    }
    const { ang } = concentracion(mejorW);
    let frac = ang / (2 * Math.PI);
    frac -= Math.floor(frac);
    let fase = frac * mejorW;
    let k0 = Math.round((edges[0] - fase) / mejorW);
    let xFase = fase + k0 * mejorW;
    // Refinar x0 con el patrón de inicio, dentro de ±1.8 px del primer borde.
    let x0 = xFase;
    let mejorInicio = Infinity;
    for (let dx = -1.8; dx <= 1.8 + 1e-9; dx += 0.06) {
      const cand = edges[0] + dx;
      if (cand < -1 || cand >= r.length) continue;
      const c = costeInicio(r, cand, mejorW, bits);
      if (c < mejorInicio) {
        mejorInicio = c;
        x0 = cand;
      }
    }
    const ultimo = edges[edges.length - 1];
    const nEst = (ultimo - x0) / mejorW;
    const candidatosN = [];
    for (let nData = 1; nData <= 45; nData += 1) {
      const N = 11 * (nData + 2) + 13;
      candidatosN.push({ nData, N, dist: Math.abs(N - nEst) });
    }
    candidatosN.sort((p, q) => p.dist - q.dist);
    return {
      x0,
      w: mejorW,
      rho: mejorRho,
      candidatos: candidatosN.slice(0, nCandidatos),
      a,
      b,
      edges,
    };
  }

  function afinarYDecodificar(r, geom, bits, api, validador, opciones = {}) {
    const nData = geom.nData;
    const evaluar = (xx, ww) => {
      const res = decodificarConGeometria(
        r,
        xx,
        ww,
        nData,
        bits,
        api,
        validador,
        opciones,
      );
      if (!res) return null;
      return { ...res, x0: xx, w: ww, nData };
    };
    let actual = evaluar(geom.x0, geom.w);
    if (!actual) return null;
    // Búsqueda gruesa de x0: el primer borde restaurado puede estar corrido
    // varios píxeles si la red no reconstruyó bien la primera barra.
    let mejorX = actual;
    for (let dx = -2.5; dx <= 2.51; dx += 0.5) {
      if (Math.abs(dx) < 1e-6) continue;
      const cand = evaluar(geom.x0 + dx, geom.w);
      if (cand && cand.costo < mejorX.costo - 1e-6) mejorX = cand;
    }
    actual = mejorX;
    // Búsqueda de anchura de módulo alrededor de la estimación por fases.
    let mejorW = actual;
    for (const dw of [-0.006, -0.003, 0.003, 0.006]) {
      const cand = evaluar(actual.x0, geom.w + dw);
      if (cand && cand.costo < mejorW.costo - 1e-6) mejorW = cand;
    }
    actual = mejorW;
    let x0 = actual.x0;
    let w = actual.w;
    let pasoX = 0.34;
    let pasoW = 0.0025;
    for (let ronda = 0; ronda < 3; ronda += 1) {
      let mejorVecino = actual;
      const vecinos = [
        [x0 + pasoX, w],
        [x0 - pasoX, w],
        [x0, w + pasoW],
        [x0, w - pasoW],
      ];
      for (const [xx, ww] of vecinos) {
        const cand = evaluar(xx, ww);
        if (cand && cand.costo < mejorVecino.costo - 1e-6) mejorVecino = cand;
      }
      if (mejorVecino.costo < actual.costo - 1e-6) {
        actual = mejorVecino;
        x0 = actual.x0;
        w = actual.w;
      } else {
        pasoX /= 2;
        pasoW /= 2;
      }
    }
    return actual;
  }

  function aplicarMejorDuro(destino, costo, simbolos) {
    if (!Number.isFinite(costo)) return;
    const mejoraCosto =
      !Number.isFinite(destino.costo) || costo < destino.costo;
    const mismaCostoMasSimbolos =
      costo === destino.costo &&
      Number.isFinite(simbolos) &&
      simbolos > (Number.isFinite(destino.simbolos) ? destino.simbolos : 0);
    if (!mejoraCosto && !mismaCostoMasSimbolos) return;
    destino.costo = costo;
    destino.simbolos = Number.isFinite(simbolos) ? simbolos : 0;
  }

  function decodificarPerfilGram(restaurado, api, validador, opciones = {}) {
    if (!api || typeof api.transcribir !== "function") return null;
    const bits = bitsCode128(api);
    if (!bits) return null;
    const geom = estimarGeometrias(
      restaurado,
      bits,
      opciones.candidatosN || 2,
      opciones,
    );
    if (!geom) return null;
    const candidatos = opciones.largo
      ? [{ nData: opciones.largo }]
      : geom.candidatos;
    if (!candidatos.length) return null;
    // `umbral` es el corte de aceptación tras el DP; no se propaga a
    // decodificarConGeometria, que solo recibe `wMin`/`sigma`/`simbolos`/`inicios`.
    const umbral = opciones.umbral ?? UMBRALES_RESIDUO.fuerte;
    const intentar = (opcionesDp) => {
      let encontrado = null;
      for (const c of candidatos) {
        const res = afinarYDecodificar(
          restaurado,
          {
            x0: geom.x0,
            w: geom.w,
            nData: c.nData,
          },
          bits,
          api,
          validador,
          opcionesDp,
        );
        if (!res) continue;
        const N = 11 * (c.nData + 2) + 13;
        const resid = res.costo / (N * res.w);
        if (!encontrado || resid < encontrado.resid) {
          encontrado = { ...res, resid, N };
        }
        if (resid <= UMBRALES_RESIDUO.objetivo) break;
      }
      return encontrado;
    };
    const extraDp = { wMin: opciones.wMin ?? 0.5 };
    if (opciones.sigma) extraDp.sigma = opciones.sigma;
    let mejor = intentar({ simbolos: bits.guia, inicios: [104], ...extraDp });
    if (!mejor || mejor.resid > umbral) {
      const general = intentar({ ...extraDp });
      if (general && (!mejor || general.resid < mejor.resid)) mejor = general;
    }
    if (!mejor) return null;
    // Un texto soft solo se acepta si la reconstrucción es muy buena.
    if (mejor.resid > umbral) return null;
    return mejor;
  }

  // Estima la longitud probable del código usando los patrones de inicio y
  // parada, y decodifica el perfil con la geometría ya estimada. Sirve para
  // etiquetas muy borrosas donde el estimador de fases confunde la longitud.
  function decodificarLongitudAutomatica(
    restaurado,
    api,
    validador,
    opciones = {},
  ) {
    const bits = bitsCode128(api);
    if (!bits) return null;
    const geom = estimarGeometrias(
      restaurado,
      bits,
      opciones.candidatosN || 2,
      opciones,
    );
    if (!geom) return null;
    const x0 = geom.x0,
      w = geom.w;
    const ci = costeInicio(restaurado, x0, w, bits);
    if (!isFinite(ci)) return null;
    const maxN = opciones.maxLargo || 45;
    let mejorLargo = 0;
    let mejorCoste = Infinity;
    for (let nData = 3; nData <= maxN; nData += 1) {
      const xstop = x0 + 11 * (nData + 2) * w;
      const N = 11 * (nData + 2) + 13;
      if (x0 + N * w > restaurado.length + 3) break;
      const cp = costoParada(restaurado, xstop, w, bits.parada);
      if (!isFinite(cp)) continue;
      const coste = ci / (11 * w) + cp / (13 * w);
      if (coste < mejorCoste) {
        mejorCoste = coste;
        mejorLargo = nData;
      }
    }
    if (!mejorLargo) return null;
    const res = decodificarPerfilGram(restaurado, api, validador, {
      ...opciones,
      largo: mejorLargo,
    });
    if (!res) return null;
    return { ...res, largo: mejorLargo };
  }

  function decodificarPerfilRestaurado(restaurado, opciones = {}) {
    const api =
      opciones.api ||
      (typeof window !== "undefined" && window.EscaneoBarras
        ? window.EscaneoBarras.utilidades
        : null);
    if (!api || typeof api.decodificarCode128 !== "function") return [];
    const validador = crearValidadorPatron(opciones);
    const radios = [2, 3, 4, 6, 8, 10, 12, 16, 20, 24, 30];
    const factores = [0.85, 0.9, 0.94, 0.97, 0.99];
    const ampliaciones = [1, 2, 4];
    const gris = new Float64Array(restaurado.length);
    for (let i = 0; i < restaurado.length; i += 1) {
      gris[i] = 255 * (1 - Math.max(0, Math.min(1, restaurado[i])));
    }
    const encontrados = new Map();
    for (const ampliar of ampliaciones) {
      for (const subpixel of [true, false]) {
        for (const radio of radios) {
          for (const factor of factores) {
            const r = api.decodificarCode128(gris, {
              radio,
              factor,
              ampliar,
              subpixel,
              validarTexto: (texto) => validador(texto),
            });
            if (r && r.texto && validador(r.texto)) {
              const previo = encontrados.get(r.texto) || {
                texto: r.texto,
                veces: 0,
                costo: Infinity,
                simbolos: 0,
              };
              previo.veces += 1;
              aplicarMejorDuro(previo, r.costo, r.simbolos);
              encontrados.set(r.texto, previo);
            }
          }
        }
      }
    }
    let blando = decodificarPerfilGram(restaurado, api, validador);
    if (
      !blando ||
      (Number.isFinite(blando.resid) &&
        blando.resid > UMBRALES_RESIDUO.segundaPasada)
    ) {
      // Segunda pasada solo para la zona no explorada de módulos < 1,15 px,
      // con umbral de residuo estricto para no introducir falsos positivos.
      const bajo = decodificarPerfilGram(restaurado, api, validador, {
        wMin: 0.7,
        wMax: 1.15,
        umbral: UMBRALES_RESIDUO.segundaPasada,
      });
      if (
        bajo &&
        (!blando || !Number.isFinite(blando.resid) || bajo.resid < blando.resid)
      ) {
        blando = bajo;
      }
    }
    if (blando && blando.texto && validador(blando.texto)) {
      const previo = encontrados.get(blando.texto) || {
        texto: blando.texto,
        veces: 0,
        costo: Infinity,
        simbolos: 0,
      };
      previo.veces = Math.max(previo.veces, 6);
      if (Number.isFinite(blando.resid)) {
        previo.resid = Math.min(
          Number.isFinite(previo.resid) ? previo.resid : Infinity,
          blando.resid,
        );
      }
      encontrados.set(blando.texto, previo);
    }
    return Array.from(encontrados.values());
  }

  function crearRestaurador(modelo) {
    const votos = new Map();
    function registrar(candidatos) {
      for (const c of candidatos) {
        const actual = votos.get(c.texto) || {
          texto: c.texto,
          veces: 0,
          costo: Infinity,
          simbolos: 0,
        };
        actual.veces += 1;
        aplicarMejorDuro(actual, c.costo, c.simbolos);
        if (Number.isFinite(c.resid)) {
          actual.resid = Math.min(
            Number.isFinite(actual.resid) ? actual.resid : Infinity,
            c.resid,
          );
        }
        votos.set(c.texto, actual);
      }
      const ordenCosto = (c) =>
        Number.isFinite(c.costo)
          ? c.costo
          : Number.isFinite(c.resid)
            ? c.resid
            : Infinity;
      return Array.from(votos.values()).sort(
        (a, b) =>
          b.veces - a.veces ||
          ordenCosto(a) - ordenCosto(b) ||
          String(a.texto).localeCompare(String(b.texto)),
      );
    }
    return {
      cargarPerfil(perfil) {
        const restaurado = restaurarPerfil(modelo, perfil);
        const candidatos = decodificarPerfilRestaurado(restaurado);
        return { restaurado, candidatos, ranking: registrar(candidatos) };
      },
      decodificarRestaurado(restaurado) {
        return decodificarPerfilRestaurado(restaurado);
      },
      votos,
      reiniciar() {
        votos.clear();
      },
    };
  }

  // --- Extracción de perfil desde un cuadro gris (W x H) ---
  function suavizarBox(fila, L, radio) {
    const out = new Float32Array(L);
    const pref = new Float64Array(L + 1);
    for (let i = 0; i < L; i += 1) pref[i + 1] = pref[i] + fila[i];
    for (let x = 0; x < L; x += 1) {
      const a = Math.max(0, x - radio);
      const b = Math.min(L, x + radio + 1);
      out[x] = (pref[b] - pref[a]) / (b - a);
    }
    return out;
  }

  function gaussKernel(sigma) {
    const radio = Math.max(1, Math.ceil(4 * sigma));
    const k = new Float32Array(2 * radio + 1);
    let suma = 0;
    for (let i = -radio; i <= radio; i += 1) {
      const v = Math.exp(-0.5 * (i / sigma) * (i / sigma));
      k[i + radio] = v;
      suma += v;
    }
    for (let i = 0; i < k.length; i += 1) k[i] /= suma;
    return { k, radio };
  }

  function indiceReflect(j, L) {
    if (L <= 1) return 0;
    while (j < 0 || j >= L) {
      if (j < 0) j = -j - 1;
      if (j >= L) j = 2 * L - j - 1;
    }
    return j;
  }

  function suavizarGauss(fila, L, g) {
    const out = new Float32Array(L);
    const { k, radio } = g;
    for (let x = 0; x < L; x += 1) {
      let suma = 0;
      for (let i = -radio; i <= radio; i += 1)
        suma += fila[indiceReflect(x + i, L)] * k[i + radio];
      out[x] = suma;
    }
    return out;
  }

  function puntajeFilas(gris, W, H) {
    const x1 = W;
    const y0 = Math.max(0, Math.floor((H * 70) / 480));
    const y1 = Math.min(H, Math.floor((H * 420) / 480));
    const radio = Math.max(4, Math.round((20 * W) / 640));
    const fila = new Float32Array(x1);
    const suaveFila = new Float32Array(x1);
    const puntajes = new Float32Array(H);
    const g = gaussKernel((1.2 * W) / 640);
    for (let y = y0; y < y1; y += 1) {
      const off = y * W;
      for (let x = 0; x < x1; x += 1) fila[x] = gris[off + x];
      const s = suavizarGauss(fila, x1, g);
      suaveFila.set(s);
      const base = suavizarBox(suaveFila, x1, radio);
      let anterior = false,
        tr = 0;
      for (let x = 0; x < x1; x += 1) {
        const oscuro = suaveFila[x] < base[x] * 0.985;
        if (x > 0 && oscuro !== anterior) tr += 1;
        anterior = oscuro;
      }
      puntajes[y] = tr;
    }
    const ventana = Math.max(5, Math.round((15 * H) / 480));
    const sum = new Float64Array(H + 1);
    for (let y = 0; y < H; y += 1) sum[y + 1] = sum[y] + puntajes[y];
    const suave = new Float32Array(H);
    for (let y = y0; y < y1; y += 1) {
      const a = Math.max(y0, y - (ventana >> 1));
      const b = Math.min(y1, y + (ventana >> 1) + 1);
      suave[y] = (sum[b] - sum[a]) / (b - a);
    }
    const separacion = Math.max(8, Math.round((25 * H) / 480));
    const candidatos = [];
    for (let y = y0 + 1; y < y1 - 1; y += 1) {
      if (suave[y] >= suave[y - 1] && suave[y] >= suave[y + 1] && suave[y] > 0)
        candidatos.push(y);
    }
    candidatos.sort((a, b) => suave[b] - suave[a]);
    const elegidos = [];
    for (const y of candidatos) {
      if (elegidos.every((e) => Math.abs(e - y) >= separacion))
        elegidos.push(y);
      if (elegidos.length >= 6) break;
    }
    return elegidos;
  }

  function perfilDeBanda(gris, W, H, yc, opciones = {}) {
    const detX0 = opciones.detX0 ?? 0;
    const detX1 = opciones.detX1 ?? W;
    const detW = detX1 - detX0;
    const rf = Math.max(4, Math.round((16 * H) / 480));
    const gauss = gaussKernel(Math.max(2, (30 * W) / 640));
    const filaRef = new Float32Array(detW);
    const offRef = yc * W;
    for (let x = 0; x < detW; x += 1) filaRef[x] = gris[offRef + detX0 + x];
    const mediaRef = suavizarGauss(filaRef, detW, gauss);
    const refHP = new Float32Array(detW);
    let mediaRefSum = 0;
    for (let x = 0; x < detW; x += 1) {
      refHP[x] = filaRef[x] - mediaRef[x];
      mediaRefSum += refHP[x];
    }
    mediaRefSum /= detW;
    let normaRef = 0;
    for (let x = 0; x < detW; x += 1) {
      refHP[x] -= mediaRefSum;
      normaRef += refHP[x] * refHP[x];
    }
    normaRef = Math.sqrt(normaRef) + 1e-9;
    const roiX0 = Math.max(0, opciones.roiX0 ?? 0);
    const roiX1 = Math.min(W - 1, opciones.roiX1 ?? W - 1);
    const anchoRoi = Math.max(1, roiX1 - roiX0);
    const acumulado = new Float64Array(640);
    let usados = 0;
    const maxShift = Math.max(4, Math.round((24 * W) / 640));
    const indice = (x) => Math.max(0, Math.min(W - 1, x));
    for (let y = Math.max(0, yc - rf); y <= Math.min(H - 1, yc + rf); y += 1) {
      const off = y * W;
      const fila = new Float32Array(detW);
      for (let x = 0; x < detW; x += 1) fila[x] = gris[off + detX0 + x];
      const media = suavizarGauss(fila, detW, gauss);
      const hp = new Float32Array(detW);
      let suma = 0;
      for (let x = 0; x < detW; x += 1) {
        hp[x] = fila[x] - media[x];
        suma += hp[x];
      }
      suma /= detW;
      let norma = 0;
      for (let x = 0; x < detW; x += 1) {
        hp[x] -= suma;
        norma += hp[x] * hp[x];
      }
      norma = Math.sqrt(norma) + 1e-9;
      let mejor = -9,
        mejorShift = 0;
      const correlaciones = new Float32Array(2 * maxShift + 1);
      for (let sh = -maxShift; sh <= maxShift; sh += 1) {
        let dot = 0;
        for (let x = Math.max(0, -sh); x < Math.min(detW, detW - sh); x += 1)
          dot += hp[x + sh] * refHP[x];
        const corr = dot / (norma * normaRef);
        correlaciones[sh + maxShift] = corr;
        if (corr > mejor) {
          mejor = corr;
          mejorShift = sh;
        }
      }
      if (mejor < 0.8) continue;
      let shift = mejorShift;
      if (mejorShift > -maxShift && mejorShift < maxShift) {
        const a = correlaciones[mejorShift - 1 + maxShift];
        const b = correlaciones[mejorShift + maxShift];
        const c = correlaciones[mejorShift + 1 + maxShift];
        const den = a - 2 * b + c;
        if (Math.abs(den) > 1e-9) shift += (0.5 * (a - c)) / den;
      }
      // Muestrear la ROI (o el ancho completo) a 640 con la fila desplazada.
      for (let x = 0; x < 640; x += 1) {
        const mx = roiX0 + (x * anchoRoi) / 639 + shift;
        const i0 = Math.floor(mx);
        const frac = mx - i0;
        const v0 = gris[off + indice(i0)];
        const v1 = gris[off + indice(i0 + 1)];
        acumulado[x] += 255 - (v0 * (1 - frac) + v1 * frac);
      }
      usados += 1;
    }
    const perfil = new Float32Array(640);
    if (!usados) {
      for (let x = 0; x < 640; x += 1) {
        const mx = roiX0 + (x * anchoRoi) / 639;
        const i0 = Math.floor(mx),
          frac = mx - i0;
        const v0 = 255 - gris[offRef + indice(i0)];
        const v1 = 255 - gris[offRef + indice(i0 + 1)];
        perfil[x] = v0 * (1 - frac) + v1 * frac;
      }
      return perfil;
    }
    for (let x = 0; x < 640; x += 1) perfil[x] = acumulado[x] / usados;
    return perfil;
  }

  // Mejora de cuadro en tiempo real para cámara: normaliza iluminación local
  // (Retinex-lite), adapta el contraste por varianza local y aplica unsharp
  // suave. Trabaja sobre el recorte reducido (640 px) para no cargar el video.
  function mejorarCuadroGris(gris, W, H, opciones = {}) {
    const L = W * H;
    if (!L) return gris;
    const S = W + 1;
    const I = new Float64Array((H + 1) * S);
    const I2 = new Float64Array((H + 1) * S);
    for (let y = 0; y < H; y += 1) {
      let rs = 0,
        rq = 0;
      const off = y * W;
      const prev = y * S;
      const cur = (y + 1) * S;
      for (let x = 0; x < W; x += 1) {
        const v = gris[off + x];
        rs += v;
        rq += v * v;
        I[cur + x + 1] = I[prev + x + 1] + rs;
        I2[cur + x + 1] = I2[prev + x + 1] + rq;
      }
    }
    const radio = Math.max(6, Math.round(((opciones.radio ?? 18) * W) / 640));
    const objetivo = opciones.objetivo ?? 22;
    const fuerza = opciones.fuerza ?? 0.9;
    const tmp = new Float32Array(L);
    for (let y = 0; y < H; y += 1) {
      const y0 = Math.max(0, y - radio),
        y1 = Math.min(H - 1, y + radio);
      const r0 = y0 * S,
        r1 = (y1 + 1) * S;
      for (let x = 0; x < W; x += 1) {
        const x0 = Math.max(0, x - radio),
          x1 = Math.min(W - 1, x + radio);
        const n = (x1 - x0 + 1) * (y1 - y0 + 1);
        const suma = I[r1 + x1 + 1] - I[r0 + x1 + 1] - I[r1 + x0] + I[r0 + x0];
        const suma2 =
          I2[r1 + x1 + 1] - I2[r0 + x1 + 1] - I2[r1 + x0] + I2[r0 + x0];
        const media = suma / n;
        const varianza = Math.max(0, suma2 / n - media * media);
        const desvio = Math.sqrt(varianza);
        const ganancia = Math.max(1, Math.min(2.4, objetivo / (desvio + 6)));
        const diff = gris[y * W + x] - media;
        tmp[y * W + x] = 128 + diff * ganancia * fuerza;
      }
    }
    // Unsharp suave con núcleo 3x3 (caja) y estirado global por percentiles.
    const hist = new Uint32Array(256);
    const out = new Uint8Array(L);
    for (let y = 0; y < H; y += 1) {
      const yu = Math.max(0, y - 1) * W,
        yd = Math.min(H - 1, y + 1) * W,
        yc = y * W;
      for (let x = 0; x < W; x += 1) {
        const xl = Math.max(0, x - 1),
          xr = Math.min(W - 1, x + 1);
        const media =
          (tmp[yu + xl] +
            tmp[yu + x] +
            tmp[yu + xr] +
            tmp[yc + xl] +
            tmp[yc + x] +
            tmp[yc + xr] +
            tmp[yd + xl] +
            tmp[yd + x] +
            tmp[yd + xr]) /
          9;
        const v = Math.max(
          0,
          Math.min(255, tmp[yc + x] + 0.45 * (tmp[yc + x] - media)),
        );
        out[yc + x] = Math.round(v);
        hist[out[yc + x]] += 1;
      }
    }
    const p2 = Math.floor(L * 0.02),
      p98 = Math.floor(L * 0.98);
    let acc = 0,
      lo = 0,
      hi = 255;
    for (let i = 0; i < 256; i += 1) {
      acc += hist[i];
      if (acc >= p2) {
        lo = i;
        break;
      }
    }
    acc = 0;
    for (let i = 0; i < 256; i += 1) {
      acc += hist[i];
      if (acc >= p98) {
        hi = i;
        break;
      }
    }
    if (hi - lo > 24) {
      const factor = 244 / (hi - lo);
      for (let i = 0; i < L; i += 1) {
        out[i] = Math.max(
          0,
          Math.min(255, Math.round((out[i] - lo) * factor + 6)),
        );
      }
    }
    return out;
  }

  function reducirCuadroGris(gris, W, H, anchoObjetivo = 640) {
    if (W <= anchoObjetivo) return { datos: gris, ancho: W, alto: H };
    const H2 = Math.max(1, Math.round((H * anchoObjetivo) / W));
    const out = new Uint8Array(anchoObjetivo * H2);
    for (let y = 0; y < H2; y += 1) {
      const sy = ((y + 0.5) * H) / H2 - 0.5;
      const y0 = Math.max(0, Math.min(H - 1, Math.floor(sy)));
      const y1 = Math.min(H - 1, y0 + 1);
      const fy = Math.max(0, Math.min(1, sy - y0));
      for (let x = 0; x < anchoObjetivo; x += 1) {
        const sx = ((x + 0.5) * W) / anchoObjetivo - 0.5;
        const x0 = Math.max(0, Math.min(W - 1, Math.floor(sx)));
        const x1 = Math.min(W - 1, x0 + 1);
        const fx = Math.max(0, Math.min(1, sx - x0));
        const a = gris[y0 * W + x0] * (1 - fx) + gris[y0 * W + x1] * fx;
        const b = gris[y1 * W + x0] * (1 - fx) + gris[y1 * W + x1] * fx;
        out[y * anchoObjetivo + x] = Math.round(a * (1 - fy) + b * fy);
      }
    }
    return { datos: out, ancho: anchoObjetivo, alto: H2 };
  }

  function bandasConDesplazamiento(gris, W, H, opciones = {}) {
    const top = opciones.maxBandas ?? 2;
    const offsets = opciones.desplazamientos ?? [0, -6, 6, -12, 12];
    const bandas = puntajeFilas(gris, W, H).slice(0, top);
    const out = [];
    for (const b of bandas) {
      for (const off of offsets) {
        const y = Math.max(0, Math.min(H - 1, b + off));
        if (!out.includes(y)) out.push(y);
      }
    }
    return out;
  }

  function procesarCuadro(modelo, gris, W, H, opciones = {}) {
    const restaurador = opciones.restaurador || crearRestaurador(modelo);
    const maxBandas = opciones.maxBandas || 3;
    const detX1 = opciones.detX1 ?? Math.min(W, Math.round(W * 0.78));
    const bandas =
      opciones.bandas ||
      (opciones.conDesplazamiento
        ? bandasConDesplazamiento(gris, W, H, {
            maxBandas,
            desplazamientos: opciones.desplazamientos,
          })
        : puntajeFilas(gris, W, H).slice(0, maxBandas));
    const salidas = [];
    for (const yc of bandas) {
      const perfil = perfilDeBanda(gris, W, H, yc, { detX0: 0, detX1 });
      const res = restaurador.cargarPerfil(perfil);
      salidas.push({ yc, ...res });
    }
    const ranking = Array.from(restaurador.votos.values()).sort(
      (a, b) => b.veces - a.veces || a.costo - b.costo,
    );
    return { bandas, salidas, ranking };
  }

  // Contrato de la API pública que consume el controlador de preferencias:
  // al instalarse en window se dispara `vie-restauracion-barras-lista` (si el
  // entorno permite eventos) para consumidores que esperan la carga diferida;
  // `RUTAS_DEVELOPER` es un getter perezoso de las rutas del laboratorio
  // (resuelve el DOM en el primer uso y cachea el valor crudo del atributo,
  // recalculando si el atributo cambia o desaparece; el fallback conservador
  // aplica solo sin DOM/body o sin el atributo) y
  // `rutaEsDeveloper` normaliza barras finales/duplicadas y query/hash antes
  // de comparar, de modo que acepta tanto `/developer` como `/developer/` (la
  // variante con barra se conserva por compatibilidad hacia atrás y no exige
  // coincidencia exacta); `restauracionForzadaActiva()` es un predicado puro
  // que indica cuándo la preferencia es de solo lectura en /developer (sin
  // persistencia) y los llamadores deben consultarlo antes de guardar; en modo
  // forzado `guardarRestauracionIa(valor)` no escribe localStorage: devuelve
  // true si valor=true coincide con el estado efectivo forzado, o
  // RECHAZO_RESTAURACION_FORZADA (centinela congelado, ver
  // esRechazoRestauracionForzada) si valor=false (el forzado no puede
  // desactivarse por esta vía; el centinela no es un fallo de almacenamiento);
  // sin forzado, devuelve true si persistió y false solo ante un fallo real de
  // localStorage (los únicos resultados falsos de almacenamiento son `false`
  // o el centinela, que se detecta por identidad).
  // `restauracionIaActiva()` y `guardarRestauracionIa()` limpian de forma
  // explícita el forzado si la ruta vigente ya no es /developer.
  // `forzarRestauracionIa` se mantiene público para modo_developer.js (mismo
  // origen y privilegios de página) y pruebas.
  const RECHAZO_RESTAURACION_FORZADA = Object.freeze({
    rechazo: "restauracion_forzada",
  });
  // Valor de retorno explícito de `guardarRestauracionIa(false)` cuando la
  // preferencia es de solo lectura por el forzado en memoria: se compara por
  // identidad contra el objeto centinela congelado y es distinto de `false`
  // (fallo real de localStorage) y de `null` para que los consumidores puedan
  // decidir sin confundir ambos casos. Se expone para comparar sin literales.
  function esRechazoRestauracionForzada(resultado) {
    return resultado === RECHAZO_RESTAURACION_FORZADA;
  }
  const api = {
    CLAVE_RESTAURACION_IA,
    EVENTO_API_RESTAURACION_LISTA,
    RECHAZO_RESTAURACION_FORZADA,
    esRechazoRestauracionForzada,
    get RUTAS_DEVELOPER() {
      return rutasDeveloperVigentes();
    },
    rutasDeveloperFallback,
    rutaEsDeveloper,
    textoRestauracionDesactivada,
    forzarRestauracionIa,
    restauracionForzadaActiva,
    restauracionIaActiva,
    guardarRestauracionIa,
    liberarModelosCargados,
    cargarModelo,
    cargarModelos,
    restaurarPerfil,
    crearRestaurador,
    crearRestauradorMultiple,
    inferir,
    inferirTCN,
    normalizar,
    puntajeFilas,
    perfilDeBanda,
    procesarCuadro,
    patronGuia: PATRON_GUIA,
    umbralesResiduo: UMBRALES_RESIDUO,
    reducirCuadroGris,
    mejorarCuadroGris,
    bandasConDesplazamiento,
    decodificarPerfilGram,
    decodificarLongitudAutomatica,
    decodificarPerfilCompleto,
    decodificarPerfilLegado,
    normalizarPatron,
    restaurarPerfilesAsync,
    decodificarBlandoAsync,
    decodificarLegadoAsync,
    restaurarCadenaAsync,
    prepararAceleracion,
    informacionAceleracion,
    liberarAceleracion,
    estimarGeometrias,
    _privado: {
      leerPesos,
      erf,
      geluEnSitio,
      conv1d,
      maxPool2,
      up2,
      concatenar,
      bitsCode128,
      decodificarConGeometria,
      costeInicio,
      costoParada,
      WGSL_RESTAURACION,
      restaurarPerfilNormalizado,
    },
  };
  function avisarApiRestauracionLista() {
    try {
      if (typeof window === "undefined" || !window) return;
      if (
        typeof window.Event !== "function" ||
        typeof window.dispatchEvent !== "function"
      )
        return;
      window.dispatchEvent(new window.Event(EVENTO_API_RESTAURACION_LISTA));
    } catch (err) {
      // Sin eventos disponibles, los consumidores reintentan por sus otros
      // caminos (DOMContentLoaded/load/pageshow/cámara).
      console.debug("avisar API restauración:", err);
    }
  }

  if (typeof window !== "undefined") {
    window.RestauracionBarras = api;
    avisarApiRestauracionLista();
  }
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
