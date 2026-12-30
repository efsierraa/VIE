// Estadísticas web en /plataforma (#363). La tarjeta #estadisticas-web vive en
// la página de superadministración; el estado de la ventana se guarda en la URL
// y el DOM. Solo se consulta la API al abrir la tarjeta o cambiar la ventana.

const API_ESTADISTICAS_WEB = "/api/plataforma/estadisticas-web";
const API_ESTADISTICAS_WEB_CONFIG = "/api/plataforma/estadisticas-web/config";
const VENTANAS_WEB = ["diario", "semanal", "mensual", "anual"];
// Sincronizar con estadisticas_web.VENTANA_DEFECTO (el backend sirve el select).
const VENTANA_DEFECTO_WEB = "mensual";
const NS_SVG_WEB = "http://www.w3.org/2000/svg";
const ANCHO_MINIMO_WEB = 280;
const ANCHO_MAXIMO_WEB = 720;
const ALTO_SERIE_WEB = 170;
const SELECTOR_ENLACES_ESTADO_WEB =
  "#estadisticas-web a[data-suscripcion-estado]";
const SELECTOR_ENLACES_TRAFICO_WEB = "#estadisticas-web a[data-web-destino]";
const ANCLA_PANEL_SUSCRIPCIONES_WEB = "suscripciones-config";
const ANCLA_FILTRO_SUSCRIPCIONES_WEB = "suscripciones-filtro";

const tarjetaWeb = document.getElementById("estadisticas-web");
const selectorVentanaWeb = document.getElementById("estadisticas-web-ventana");
const chipWeb = document.getElementById("estadisticas-web-chip");
const rangoWeb = document.getElementById("estadisticas-web-rango");
const estadoWeb = document.getElementById("estadisticas-web-estado");
const errorWeb = document.getElementById("estadisticas-web-error");
const errorTextoWeb = document.getElementById("estadisticas-web-error-texto");
const reintentarWeb = document.getElementById("estadisticas-web-reintentar");
const totalWeb = document.getElementById("estadisticas-web-total");
const ciudadesWeb = document.getElementById("estadisticas-web-ciudades");
const suscripcionesWeb = document.getElementById(
  "estadisticas-web-suscripciones",
);
const pruebasWeb = document.getElementById("estadisticas-web-pruebas");
const pruebasPorVencerWeb = document.getElementById(
  "estadisticas-web-pruebas-por-vencer",
);
const graciaWeb = document.getElementById("estadisticas-web-gracia");
const vencidasWeb = document.getElementById(
  "estadisticas-web-suscripciones-vencidas",
);
const canceladasWeb = document.getElementById(
  "estadisticas-web-suscripciones-canceladas",
);
const pendientesWeb = document.getElementById(
  "estadisticas-web-suscripciones-pendientes",
);
const pruebasVencidasWeb = document.getElementById(
  "estadisticas-web-pruebas-vencidas",
);
const exentasWeb = document.getElementById("estadisticas-web-exentas");
const usuariosRegistradosWeb = document.getElementById(
  "estadisticas-web-usuarios-registrados",
);
const usuariosHabilitadosWeb = document.getElementById(
  "estadisticas-web-usuarios-habilitados",
);
const usuariosInactivosWeb = document.getElementById(
  "estadisticas-web-usuarios-inactivos",
);
const estadoCorteWeb = document.getElementById("estadisticas-web-estado-corte");
const promedioWeb = document.getElementById("estadisticas-web-promedio");
const promedioLabelWeb = document.getElementById(
  "estadisticas-web-promedio-label",
);
const picoWeb = document.getElementById("estadisticas-web-pico");
const picoLabelWeb = document.getElementById("estadisticas-web-pico-label");
const variacionWeb = document.getElementById("estadisticas-web-variacion");
const ubicacionWeb = document.getElementById("estadisticas-web-ubicacion");

const serieSubtituloWeb = document.getElementById(
  "estadisticas-web-serie-subtitulo",
);
const vacioWeb = document.getElementById("estadisticas-web-vacio");
const serieWeb = document.getElementById("estadisticas-web-serie");
const serieDatosWeb = document.getElementById("estadisticas-web-serie-datos");
const serieCuerpoWeb = document.getElementById("estadisticas-web-serie-cuerpo");
const ciudadesWrapWeb = document.getElementById(
  "estadisticas-web-ciudades-wrap",
);
const ciudadesCuerpoWeb = document.getElementById(
  "estadisticas-web-ciudades-cuerpo",
);
const sinGeoWeb = document.getElementById("estadisticas-web-sin-geo");
const formPortadaWeb = document.getElementById("estadisticas-web-portada-form");
const checkboxPortadaWeb = document.getElementById("estadisticas-web-portada");
const botonPortadaWeb = document.getElementById(
  "estadisticas-web-portada-guardar",
);
const estadoPortadaWeb = document.getElementById(
  "estadisticas-web-portada-estado",
);
const errorPortadaWeb = document.getElementById(
  "estadisticas-web-portada-error",
);

let solicitudWeb = 0;
let datosWeb = null;
let ultimoAnchoSerieWeb = 0;
let ventanaActualWeb = VENTANA_DEFECTO_WEB;
let observadorSerieWeb = null;
let cargaCompletadaWeb = false;
let cargaEnCursoWeb = false;
let temporizadorResizeWeb = null;
let portadaGuardadaWeb = Boolean(
  checkboxPortadaWeb && checkboxPortadaWeb.checked,
);
let ultimaUrlEnlacesWeb = null;

function localeWeb() {
  return typeof window.localeDeIdioma === "function"
    ? window.localeDeIdioma()
    : "es-CO";
}

function textoWeb(clave, parametros) {
  if (typeof window.tSeguro !== "function") return clave;
  return parametros === undefined
    ? window.tSeguro(clave)
    : window.tSeguro(clave, parametros);
}

function formatearEnteroWeb(valor) {
  const numero = Number(valor);
  return new Intl.NumberFormat(localeWeb(), {
    maximumFractionDigits: 0,
  }).format(Number.isFinite(numero) ? numero : 0);
}

function formatearPorcentajeWeb(valor) {
  const numero = Number(valor);
  if (!Number.isFinite(numero)) return "0 %";
  return new Intl.NumberFormat(localeWeb(), {
    style: "percent",
    maximumFractionDigits: 1,
  }).format(numero / 100);
}

function formatearPromedioWeb(valor) {
  const numero = Number(valor);
  if (!Number.isFinite(numero)) return sinDatoWeb();
  return new Intl.NumberFormat(localeWeb(), {
    maximumFractionDigits: 2,
  }).format(numero);
}

function sinDatoWeb() {
  return textoWeb("comun.sin_dato");
}

function unidadSerieWeb() {
  const unidad =
    datosWeb && typeof datosWeb.granularidad === "string"
      ? datosWeb.granularidad
      : "dia";
  return ["hora", "dia", "mes"].includes(unidad) ? unidad : "dia";
}

function pintarConteoEstadoWeb(nodo, valor) {
  if (!nodo) return;
  const numero =
    valor === null || valor === undefined || valor === "" ? NaN : Number(valor);
  nodo.textContent = Number.isFinite(numero)
    ? formatearEnteroWeb(numero)
    : sinDatoWeb();
}

function limpiarEstadoUsuariosWeb() {
  const vacio = sinDatoWeb();
  [
    suscripcionesWeb,
    graciaWeb,
    pruebasWeb,
    pruebasPorVencerWeb,
    vencidasWeb,
    canceladasWeb,
    pendientesWeb,
    pruebasVencidasWeb,
    exentasWeb,
    usuariosRegistradosWeb,
    usuariosHabilitadosWeb,
    usuariosInactivosWeb,
  ].forEach((nodo) => {
    if (nodo) nodo.textContent = vacio;
  });
  if (estadoCorteWeb) {
    estadoCorteWeb.textContent = "";
    estadoCorteWeb.hidden = true;
  }
}

function fechaUtcWeb(texto) {
  if (!texto) return null;
  const fecha = new Date(texto);
  return Number.isNaN(fecha.getTime()) ? null : fecha;
}

function formatearRangoWeb(texto) {
  const fecha = fechaUtcWeb(texto);
  if (!fecha) return String(texto || sinDatoWeb());
  try {
    return new Intl.DateTimeFormat(localeWeb(), {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: "UTC",
    }).format(fecha);
  } catch (error) {
    return fecha.toISOString();
  }
}

// Claves del backend por ventana: ISO con Z (diario), YYYY-MM-DD (semanal/mensual)
// y YYYY-MM (anual). Todas se interpretan en UTC.
function formatearPeriodoWeb(clave, corto = false) {
  const ventana = (datosWeb && datosWeb.ventana) || ventanaActualWeb;
  if (ventana === "anual") {
    const [anio, mes] = String(clave).split("-").map(Number);
    if (!anio || !mes) return String(clave);
    const fecha = new Date(Date.UTC(anio, mes - 1, 1));
    try {
      return new Intl.DateTimeFormat(localeWeb(), {
        month: corto ? "short" : "long",
        year: corto ? "2-digit" : "numeric",
        timeZone: "UTC",
      }).format(fecha);
    } catch (error) {
      return String(clave);
    }
  }
  const fecha = new Date(String(clave));
  if (Number.isNaN(fecha.getTime())) return String(clave);
  try {
    if (ventana === "diario") {
      return new Intl.DateTimeFormat(localeWeb(), {
        hour: "2-digit",
        minute: "2-digit",
        timeZone: "UTC",
      }).format(fecha);
    }
    return new Intl.DateTimeFormat(localeWeb(), {
      day: "2-digit",
      month: "short",
      ...(corto ? {} : { year: "numeric" }),
      timeZone: "UTC",
    }).format(fecha);
  } catch (error) {
    return String(clave);
  }
}

function nombrePaisWeb(codigo) {
  const iso = String(codigo || "")
    .trim()
    .toUpperCase();
  if (!/^[A-Z]{2}$/.test(iso) || iso === "XX") return sinDatoWeb();
  try {
    if (typeof Intl.DisplayNames === "function") {
      const nombre = new Intl.DisplayNames([localeWeb()], {
        type: "region",
      }).of(iso);
      if (nombre) return nombre;
    }
  } catch (error) {
    // Fallback al código ISO.
  }
  return iso;
}

function crearElementoWeb(etiqueta, atributos, texto) {
  const elemento = document.createElement(etiqueta);
  if (atributos) {
    Object.entries(atributos).forEach(([clave, valor]) => {
      if (valor !== undefined && valor !== null)
        elemento.setAttribute(clave, String(valor));
    });
  }
  if (texto !== undefined) elemento.textContent = texto;
  return elemento;
}

function crearSvgWeb(etiqueta, atributos) {
  const elemento = document.createElementNS(NS_SVG_WEB, etiqueta);
  if (atributos) {
    Object.entries(atributos).forEach(([clave, valor]) => {
      if (valor !== undefined && valor !== null)
        elemento.setAttribute(clave, String(valor));
    });
  }
  return elemento;
}

function anchoMedidoWeb() {
  if (!serieWeb) return ANCHO_MINIMO_WEB;
  const ancho = Math.round(
    serieWeb.getBoundingClientRect().width || serieWeb.clientWidth || 0,
  );
  if (!ancho) return ANCHO_MINIMO_WEB;
  return Math.max(ANCHO_MINIMO_WEB, Math.min(ANCHO_MAXIMO_WEB, ancho));
}

function indicesEjeWeb(total, ancho) {
  if (total <= 0) return [];
  if (total === 1) return [0];
  const anchoEtiqueta = ventanaActualWeb === "diario" ? 38 : 52;
  const separacion = anchoEtiqueta + 8;
  const util = Math.max(1, ancho - 24);
  const espacio = util / total;
  const paso = Math.max(1, Math.ceil(separacion / espacio));
  const tramos = Math.max(
    1,
    Math.min(total - 1, Math.floor((total - 1) / paso)),
  );
  const indices = [];
  for (let j = 0; j <= tramos; j += 1) {
    const indice = Math.round((j * (total - 1)) / tramos);
    if (!indices.length || indice > indices[indices.length - 1])
      indices.push(indice);
  }
  return indices;
}

function pintarSerieWeb() {
  if (!serieWeb || !datosWeb || !Array.isArray(datosWeb.serie)) return;
  serieWeb.replaceChildren();
  const serie = datosWeb.serie;
  if (!serie.length || !datosWeb.hay_datos) return;

  const ancho = anchoMedidoWeb();
  ultimoAnchoSerieWeb = ancho;
  const alto = ALTO_SERIE_WEB;
  const margen = 12;
  const techo = 12;
  const piso = 26;
  const altoTrazado = alto - techo - piso;
  const base = alto - piso;
  const visitasDeFila = (fila) => {
    const valor = Number(fila.visitas);
    return Number.isFinite(valor) ? valor : 0;
  };
  const maximo = serie.reduce(
    (mayor, fila) => Math.max(mayor, visitasDeFila(fila)),
    0,
  );
  if (maximo <= 0) return;
  const espacio = (ancho - margen * 2) / serie.length;
  const anchoBarra = Math.max(1, Math.min(22, espacio * 0.72));
  const indices = new Set(indicesEjeWeb(serie.length, ancho));

  const idTitulo = "estadisticas-web-svg-titulo";
  const idDesc = "estadisticas-web-svg-desc";
  const svg = crearSvgWeb("svg", {
    viewBox: `0 0 ${ancho} ${alto}`,
    width: "100%",
    role: "img",
    class: "web-serie-svg",
    "aria-labelledby": idTitulo,
    "aria-describedby": idDesc,
  });
  const titulo = crearSvgWeb("title", { id: idTitulo });
  titulo.textContent = textoWeb("plataforma.web_series_subtitulo", {
    unidad: textoWeb(`plataforma.web_unidad_${unidadSerieWeb()}`),
  });
  const descripcion = crearSvgWeb("desc", { id: idDesc });
  const filaPico =
    maximo > 0 ? serie.find((fila) => visitasDeFila(fila) === maximo) : null;
  descripcion.textContent = textoWeb("plataforma.web_series_desc", {
    total: formatearEnteroWeb(datosWeb.total),
    maximo: formatearEnteroWeb(maximo),
    fecha: formatearPeriodoWeb((filaPico || serie[0]).clave),
  });
  svg.appendChild(titulo);
  svg.appendChild(descripcion);

  serie.forEach((fila, indice) => {
    const visitas = visitasDeFila(fila);
    let altura = maximo > 0 ? (visitas / maximo) * altoTrazado : 0;
    if (visitas > 0 && altura < 1) altura = 1;
    const x = margen + espacio * indice + (espacio - anchoBarra) / 2;
    const y = base - altura;
    const barra = crearSvgWeb("rect", {
      x: x.toFixed(2),
      y: y.toFixed(2),
      width: anchoBarra.toFixed(2),
      height: Math.max(0, altura).toFixed(2),
      class: "web-serie-barra",
    });
    if (visitas > 0) {
      const rotulo = crearSvgWeb("title");
      rotulo.textContent = textoWeb("plataforma.web_series_barra", {
        periodo: formatearPeriodoWeb(fila.clave),
        visitas: formatearEnteroWeb(visitas),
      });
      barra.appendChild(rotulo);
    }
    svg.appendChild(barra);
    if (indices.has(indice)) {
      const etiqueta = crearSvgWeb("text", {
        x: (margen + espacio * indice + espacio / 2).toFixed(2),
        y: String(alto - 7),
        "text-anchor": "middle",
        class: "web-eje-fecha",
      });
      etiqueta.textContent = formatearPeriodoWeb(fila.clave, true);
      svg.appendChild(etiqueta);
    }
  });
  serieWeb.appendChild(svg);
}

function pintarTablaSerieWeb() {
  if (!serieCuerpoWeb) return;
  serieCuerpoWeb.replaceChildren();
  if (!datosWeb || !Array.isArray(datosWeb.serie)) return;
  datosWeb.serie.forEach((fila) => {
    const tr = crearElementoWeb("tr");
    tr.appendChild(
      crearElementoWeb("td", null, formatearPeriodoWeb(fila.clave)),
    );
    tr.appendChild(
      crearElementoWeb("td", null, formatearEnteroWeb(fila.visitas)),
    );
    serieCuerpoWeb.appendChild(tr);
  });
}

function agregarFilaCiudadWeb(ciudad, pais, visitas, porcentaje, especial) {
  if (!ciudadesCuerpoWeb) return;
  const tr = document.createElement("tr");
  if (especial) tr.className = "web-fila-especial";
  const celdas = [
    [textoWeb("plataforma.web_col_ciudad"), ciudad],
    [textoWeb("plataforma.web_col_pais"), pais],
    [textoWeb("plataforma.web_col_paginas"), formatearEnteroWeb(visitas)],
    [
      textoWeb("plataforma.web_col_porcentaje"),
      formatearPorcentajeWeb(porcentaje),
    ],
  ];
  celdas.forEach(([etiqueta, valor]) => {
    const td = crearElementoWeb("td", { "data-etiqueta": etiqueta }, valor);
    tr.appendChild(td);
  });
  ciudadesCuerpoWeb.appendChild(tr);
}

function pintarCiudadesWeb() {
  if (!ciudadesCuerpoWeb) return;
  ciudadesCuerpoWeb.replaceChildren();
  if (!datosWeb || !datosWeb.hay_datos) return;
  (Array.isArray(datosWeb.ciudades) ? datosWeb.ciudades : []).forEach(
    (fila) => {
      agregarFilaCiudadWeb(
        fila.ciudad || textoWeb("plataforma.web_sin_ciudad"),
        nombrePaisWeb(fila.pais),
        fila.visitas,
        fila.porcentaje,
        false,
      );
    },
  );
  if (datosWeb.otras_ciudades) {
    agregarFilaCiudadWeb(
      textoWeb("plataforma.web_otras_ciudades", {
        n: formatearEnteroWeb(datosWeb.otras_ciudades.ciudades),
      }),
      sinDatoWeb(),
      datosWeb.otras_ciudades.visitas,
      datosWeb.otras_ciudades.porcentaje,
      true,
    );
  }
  if (datosWeb.sin_ciudad) {
    agregarFilaCiudadWeb(
      textoWeb("plataforma.web_sin_ciudad"),
      sinDatoWeb(),
      datosWeb.sin_ciudad.visitas,
      datosWeb.sin_ciudad.porcentaje,
      true,
    );
  }
  if (ciudadesWrapWeb) {
    ciudadesWrapWeb.hidden = ciudadesCuerpoWeb.childElementCount === 0;
  }
}

function limpiarDatosWeb() {
  const vacio = sinDatoWeb();
  limpiarEstadoUsuariosWeb();
  if (totalWeb) totalWeb.textContent = vacio;
  if (ciudadesWeb) ciudadesWeb.textContent = vacio;
  if (promedioWeb) promedioWeb.textContent = vacio;
  if (picoWeb) picoWeb.textContent = vacio;
  if (variacionWeb) variacionWeb.textContent = vacio;
  if (ubicacionWeb) ubicacionWeb.textContent = vacio;
  if (promedioLabelWeb) {
    promedioLabelWeb.textContent = textoWeb("plataforma.web_stat_promedio", {
      unidad: textoWeb("plataforma.web_unidad_dia"),
    });
  }
  if (picoLabelWeb)
    picoLabelWeb.textContent = textoWeb("plataforma.web_stat_pico");
  if (serieWeb) serieWeb.replaceChildren();
  if (serieCuerpoWeb) serieCuerpoWeb.replaceChildren();
  if (ciudadesCuerpoWeb) ciudadesCuerpoWeb.replaceChildren();
  if (serieDatosWeb) serieDatosWeb.hidden = true;
  if (ciudadesWrapWeb) ciudadesWrapWeb.hidden = true;
  if (vacioWeb) vacioWeb.hidden = true;
  if (rangoWeb) rangoWeb.hidden = true;
  if (sinGeoWeb) sinGeoWeb.hidden = true;
  if (serieSubtituloWeb) serieSubtituloWeb.hidden = true;
  actualizarEnlacesTraficoWeb(false);
}

function pintarDatosWeb(datos) {
  datosWeb = datos;
  ventanaActualWeb = datos.ventana || ventanaActualWeb;
  if (selectorVentanaWeb && VENTANAS_WEB.includes(ventanaActualWeb)) {
    selectorVentanaWeb.value = ventanaActualWeb;
  }
  actualizarChipWeb();
  const total = Number(datos.total) || 0;
  const hayDatos = Boolean(datos.hay_datos) && total > 0;
  actualizarEnlacesTraficoWeb(hayDatos);
  const estadoActual =
    datos.estado_actual && typeof datos.estado_actual === "object"
      ? datos.estado_actual
      : null;
  pintarConteoEstadoWeb(
    suscripcionesWeb,
    estadoActual && estadoActual.suscripciones_activas,
  );
  pintarConteoEstadoWeb(graciaWeb, estadoActual && estadoActual.en_gracia);
  pintarConteoEstadoWeb(
    pruebasWeb,
    estadoActual && estadoActual.pruebas_activas,
  );
  pintarConteoEstadoWeb(
    pruebasPorVencerWeb,
    estadoActual && estadoActual.pruebas_por_vencer,
  );
  pintarConteoEstadoWeb(
    vencidasWeb,
    estadoActual && estadoActual.suscripciones_vencidas,
  );
  pintarConteoEstadoWeb(
    canceladasWeb,
    estadoActual && estadoActual.suscripciones_canceladas,
  );
  pintarConteoEstadoWeb(
    pendientesWeb,
    estadoActual && estadoActual.suscripciones_pendientes,
  );
  pintarConteoEstadoWeb(
    pruebasVencidasWeb,
    estadoActual && estadoActual.pruebas_vencidas,
  );
  pintarConteoEstadoWeb(exentasWeb, estadoActual && estadoActual.exentas);
  pintarConteoEstadoWeb(
    usuariosRegistradosWeb,
    estadoActual && estadoActual.usuarios_registrados,
  );
  pintarConteoEstadoWeb(
    usuariosHabilitadosWeb,
    estadoActual && estadoActual.usuarios_habilitados,
  );
  pintarConteoEstadoWeb(
    usuariosInactivosWeb,
    estadoActual && estadoActual.usuarios_inactivos,
  );
  if (estadoCorteWeb) {
    if (estadoActual && estadoActual.corte_utc) {
      estadoCorteWeb.textContent = textoWeb("plataforma.web_estado_corte", {
        fecha: formatearRangoWeb(estadoActual.corte_utc),
      });
      estadoCorteWeb.hidden = false;
    } else {
      estadoCorteWeb.textContent = "";
      estadoCorteWeb.hidden = true;
    }
  }
  if (totalWeb) totalWeb.textContent = formatearEnteroWeb(total);
  if (ciudadesWeb) {
    ciudadesWeb.textContent = formatearEnteroWeb(datos.ciudades_distintas || 0);
  }
  if (promedioWeb) {
    promedioWeb.textContent = hayDatos
      ? formatearPromedioWeb(datos.promedio)
      : sinDatoWeb();
  }
  if (promedioLabelWeb) {
    promedioLabelWeb.textContent = textoWeb("plataforma.web_stat_promedio", {
      unidad: textoWeb(`plataforma.web_unidad_${unidadSerieWeb()}`),
    });
  }
  const picoVisitas = Number(datos.pico && datos.pico.visitas);
  const picoValido =
    hayDatos && datos.pico && Number.isFinite(picoVisitas) && picoVisitas > 0;
  if (picoWeb) {
    picoWeb.textContent = picoValido
      ? formatearEnteroWeb(picoVisitas)
      : sinDatoWeb();
  }
  if (picoLabelWeb) {
    picoLabelWeb.textContent =
      picoValido && datos.pico.clave
        ? textoWeb("plataforma.web_pico_detalle", {
            periodo: formatearPeriodoWeb(datos.pico.clave, true),
          })
        : textoWeb("plataforma.web_stat_pico");
  }
  if (variacionWeb) {
    if (!hayDatos) {
      variacionWeb.textContent = sinDatoWeb();
    } else if ((Number(datos.total_periodo_anterior) || 0) <= 0) {
      variacionWeb.textContent = textoWeb("plataforma.web_variacion_nueva");
    } else {
      const variacion = Number(datos.variacion_porcentaje);
      variacionWeb.textContent = Number.isFinite(variacion)
        ? `${variacion > 0 ? "+" : ""}${formatearPorcentajeWeb(variacion)}`
        : sinDatoWeb();
    }
  }
  if (ubicacionWeb) {
    const conUbicacion = hayDatos && datos.geo_disponible && datos.con_ciudad;
    ubicacionWeb.textContent = conUbicacion
      ? formatearPorcentajeWeb(datos.con_ciudad.porcentaje)
      : sinDatoWeb();
  }
  if (rangoWeb) {
    rangoWeb.textContent = textoWeb("plataforma.web_rango", {
      desde: formatearRangoWeb(datos.desde),
      hasta: formatearRangoWeb(datos.hasta),
    });
    rangoWeb.hidden = false;
  }
  if (sinGeoWeb) sinGeoWeb.hidden = !hayDatos || Boolean(datos.geo_disponible);
  if (serieSubtituloWeb) {
    serieSubtituloWeb.textContent = textoWeb(
      "plataforma.web_series_subtitulo",
      {
        unidad: textoWeb(`plataforma.web_unidad_${unidadSerieWeb()}`),
      },
    );
    serieSubtituloWeb.hidden = !hayDatos;
  }
  if (vacioWeb) vacioWeb.hidden = hayDatos;
  if (serieWeb) serieWeb.hidden = !hayDatos;
  if (serieDatosWeb) serieDatosWeb.hidden = !hayDatos;
  if (ciudadesWrapWeb) ciudadesWrapWeb.hidden = !hayDatos;
  if (hayDatos) {
    pintarSerieWeb();
    pintarTablaSerieWeb();
    pintarCiudadesWeb();
  } else {
    if (serieWeb) serieWeb.replaceChildren();
    if (serieCuerpoWeb) serieCuerpoWeb.replaceChildren();
    if (ciudadesCuerpoWeb) ciudadesCuerpoWeb.replaceChildren();
  }
}

function actualizarChipWeb() {
  if (!chipWeb || !selectorVentanaWeb) return;
  const opcion = selectorVentanaWeb.options[selectorVentanaWeb.selectedIndex];
  if (opcion)
    chipWeb.textContent = opcion.dataset.chip || opcion.textContent || "";
}

function mostrarEstadoWeb(texto) {
  if (estadoWeb) estadoWeb.textContent = texto || "";
}

function ocultarErrorWeb() {
  if (errorWeb) errorWeb.hidden = true;
  if (errorTextoWeb) errorTextoWeb.textContent = "";
}

// Recibe un mensaje ya traducido (texto plano), no una clave i18n.
function mostrarMensajeErrorWeb(mensaje) {
  if (!errorWeb) return;
  if (errorTextoWeb) errorTextoWeb.textContent = mensaje;
  errorWeb.hidden = false;
}

function claveErrorHttpWeb(status) {
  if (status === 401) return "js.plataforma.sesion_expirada";
  if (status === 403) return "js.plataforma.sin_permisos";
  return "plataforma.web_error_carga";
}

function urlFiltroSuscripcionWeb(estado) {
  try {
    const url = new URL(location.href);
    if (estado === null) {
      url.searchParams.delete("suscripcion_estado");
    } else {
      url.searchParams.set("suscripcion_estado", estado);
    }
    url.hash = ANCLA_PANEL_SUSCRIPCIONES_WEB;
    return url.toString();
  } catch (error) {
    // Sin URL parseable el enlace conserva su href servido.
    return "";
  }
}

function actualizarEnlacesEstadoWeb() {
  const clave = `${location.pathname}${location.search}`;
  if (clave === ultimaUrlEnlacesWeb) return;
  ultimaUrlEnlacesWeb = clave;
  document.querySelectorAll(SELECTOR_ENLACES_ESTADO_WEB).forEach((enlace) => {
    const estado = enlace.dataset.suscripcionEstado;
    if (!estado) return;
    const destino = urlFiltroSuscripcionWeb(estado);
    if (destino) enlace.setAttribute("href", destino);
  });
}

function mismaQueryWeb(primera, segunda) {
  const izquierda = Array.from(primera.searchParams.entries()).sort();
  const derecha = Array.from(segunda.searchParams.entries()).sort();
  if (izquierda.length !== derecha.length) return false;
  return izquierda.every(
    ([clave, valor], indice) =>
      clave === derecha[indice][0] && valor === derecha[indice][1],
  );
}

function esClicPrimarioWeb(evento) {
  return (
    !evento.defaultPrevented &&
    evento.button === 0 &&
    !evento.metaKey &&
    !evento.ctrlKey &&
    !evento.shiftKey &&
    !evento.altKey
  );
}

function prepararEnlacesWeb() {
  tarjetaWeb.addEventListener("click", (evento) => {
    const origen = evento.target instanceof Element ? evento.target : null;
    if (!origen) return;
    const enlaceTrafico = origen.closest("a[data-web-destino]");
    if (enlaceTrafico && tarjetaWeb.contains(enlaceTrafico)) {
      if (enlaceTrafico.getAttribute("aria-disabled") === "true") {
        evento.preventDefault();
        return;
      }
      if (!esClicPrimarioWeb(evento)) return;
      const destino = enlaceTrafico.getAttribute("href") || "";
      if (!destino.startsWith("#")) return;
      if (typeof irAlResultado === "function") {
        evento.preventDefault();
        irAlResultado(destino);
      }
      return;
    }
    const enlace = origen.closest("a[data-suscripcion-estado]");
    if (!enlace || !tarjetaWeb.contains(enlace)) return;
    const estado = enlace.dataset.suscripcionEstado;
    if (!estado || !esClicPrimarioWeb(evento)) return;
    const destino = urlFiltroSuscripcionWeb(estado);
    if (!destino) return;
    const destinoUrl = new URL(destino, location.href);
    const actualUrl = new URL(location.href);
    // Solo es navegación interna si la URL actual ya trae esta misma query:
    // en ese caso el servidor ya renderizó la tabla y el panel de ese filtro.
    // Cualquier cambio de filtro deja navegar para que el servidor lo aplique.
    if (
      destinoUrl.pathname === actualUrl.pathname &&
      mismaQueryWeb(destinoUrl, actualUrl)
    ) {
      evento.preventDefault();
      const panel = document.getElementById(ANCLA_PANEL_SUSCRIPCIONES_WEB);
      if (panel) panel.open = true;
      const selectorFiltro = `#${ANCLA_FILTRO_SUSCRIPCIONES_WEB}`;
      const destinoFiltro = document.querySelector(selectorFiltro)
        ? selectorFiltro
        : `#${ANCLA_PANEL_SUSCRIPCIONES_WEB}`;
      if (typeof irAlResultado === "function") irAlResultado(destinoFiltro);
      return;
    }
    enlace.setAttribute("href", destino);
    if (
      typeof recordarDestino === "function" &&
      document.getElementById(ANCLA_PANEL_SUSCRIPCIONES_WEB)
    ) {
      recordarDestino(
        `#${ANCLA_FILTRO_SUSCRIPCIONES_WEB}`,
        `#${ANCLA_PANEL_SUSCRIPCIONES_WEB}`,
      );
    }
  });
}

function actualizarEnlacesTraficoWeb(activos) {
  document.querySelectorAll(SELECTOR_ENLACES_TRAFICO_WEB).forEach((enlace) => {
    if (activos) {
      enlace.removeAttribute("aria-disabled");
      enlace.removeAttribute("tabindex");
      return;
    }
    enlace.setAttribute("aria-disabled", "true");
    enlace.setAttribute("tabindex", "-1");
  });
}

function actualizarUrlWeb(ventana) {
  const url = new URL(location.href);
  if (ventana === VENTANA_DEFECTO_WEB) {
    url.searchParams.delete("web_ventana");
  } else {
    url.searchParams.set("web_ventana", ventana);
  }
  try {
    history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
  } catch (error) {
    // Contextos restringidos siguen cargando datos sin sincronizar la URL.
  }
  actualizarEnlacesEstadoWeb();
}

function ventanaDeUrlWeb() {
  const url = new URL(location.href);
  const solicitada = url.searchParams.get("web_ventana");
  if (solicitada && VENTANAS_WEB.includes(solicitada)) return solicitada;
  return "";
}

function programarResizeWeb() {
  if (temporizadorResizeWeb !== null) return;
  temporizadorResizeWeb = window.requestAnimationFrame(() => {
    temporizadorResizeWeb = null;
    if (!datosWeb || !datosWeb.hay_datos) return;
    if (Math.abs(anchoMedidoWeb() - ultimoAnchoSerieWeb) < 8) return;
    pintarSerieWeb();
  });
}

async function cargarEstadisticasWeb(ventana) {
  const elegida = VENTANAS_WEB.includes(ventana)
    ? ventana
    : VENTANA_DEFECTO_WEB;
  const token = (solicitudWeb += 1);
  cargaEnCursoWeb = true;
  ocultarErrorWeb();
  actualizarEnlacesTraficoWeb(false);
  mostrarEstadoWeb(textoWeb("plataforma.web_estado_cargando"));
  limpiarEstadoUsuariosWeb();
  if (totalWeb) totalWeb.textContent = sinDatoWeb();
  if (ciudadesWeb) ciudadesWeb.textContent = sinDatoWeb();
  try {
    const respuesta = await fetch(
      `${API_ESTADISTICAS_WEB}?ventana=${encodeURIComponent(elegida)}`,
      { cache: "no-store", headers: { Accept: "application/json" } },
    );
    if (!respuesta.ok) {
      let datosError = {};
      const tipoError = (
        respuesta.headers.get("content-type") || ""
      ).toLowerCase();
      if (tipoError.includes("application/json")) {
        datosError = await leerJson(respuesta);
      }
      // En este panel el 401/403 se muestra inline con el detail del servidor
      // (reemplazo de sesión o error de permisos), sin recargar toda la página.
      const error = new Error(`HTTP ${respuesta.status}`);
      error.textoError = mensajeSesionReemplazada(
        respuesta,
        datosError,
        claveErrorHttpWeb(respuesta.status),
      );
      throw error;
    }
    const datos = await respuesta.json();
    if (token !== solicitudWeb) return;
    pintarDatosWeb(datos);
    cargaCompletadaWeb = true;
    mostrarEstadoWeb(textoWeb("plataforma.web_estado_actualizado"));
  } catch (error) {
    if (token !== solicitudWeb) return;
    cargaCompletadaWeb = false;
    limpiarDatosWeb();
    mostrarEstadoWeb("");
    // Fallo de red sin respuesta HTTP: mensaje genérico. Los HTTP no-ok ya
    // traen error.textoError con el mapeo de su status.
    mostrarMensajeErrorWeb(
      error && error.textoError
        ? error.textoError
        : textoWeb("plataforma.web_error_carga"),
    );
  } finally {
    if (token === solicitudWeb) cargaEnCursoWeb = false;
  }
}

function asegurarCargaWeb() {
  if (cargaCompletadaWeb || cargaEnCursoWeb) return;
  cargarEstadisticasWeb(ventanaActualWeb);
}

function iniciarEstadisticasWeb() {
  if (!tarjetaWeb || tarjetaWeb.dataset.iniciadaWeb === "1") return;
  tarjetaWeb.dataset.iniciadaWeb = "1";
  prepararEnlacesWeb();
  actualizarEnlacesEstadoWeb();
  actualizarEnlacesTraficoWeb(false);
  // Los href se mantienen al día si la URL cambia sin recargar (historial o búsqueda).
  window.addEventListener("popstate", actualizarEnlacesEstadoWeb);
  const entradaBusquedaPlataforma = document.querySelector(
    "#plataforma-busqueda",
  );
  if (entradaBusquedaPlataforma) {
    entradaBusquedaPlataforma.addEventListener(
      "input",
      actualizarEnlacesEstadoWeb,
    );
  }
  const desdeUrl = ventanaDeUrlWeb();
  if (desdeUrl) {
    ventanaActualWeb = desdeUrl;
  } else if (
    selectorVentanaWeb &&
    VENTANAS_WEB.includes(selectorVentanaWeb.value)
  ) {
    ventanaActualWeb = selectorVentanaWeb.value;
  }
  if (selectorVentanaWeb) selectorVentanaWeb.value = ventanaActualWeb;
  actualizarChipWeb();
  if (desdeUrl || location.hash === "#estadisticas-web") tarjetaWeb.open = true;
  window.addEventListener("hashchange", () => {
    if (location.hash !== "#estadisticas-web") return;
    tarjetaWeb.open = true;
    asegurarCargaWeb();
  });
  if (reintentarWeb) {
    reintentarWeb.addEventListener("click", () => {
      cargarEstadisticasWeb(ventanaActualWeb);
    });
  }
  const formFiltros = document.getElementById("estadisticas-web-filtros");
  if (formFiltros) {
    formFiltros.addEventListener("submit", (evento) => {
      evento.preventDefault();
      if (selectorVentanaWeb) {
        ventanaActualWeb = selectorVentanaWeb.value;
        actualizarUrlWeb(ventanaActualWeb);
        cargarEstadisticasWeb(ventanaActualWeb);
      }
    });
  }
  if (selectorVentanaWeb) {
    selectorVentanaWeb.addEventListener("change", () => {
      ventanaActualWeb = VENTANAS_WEB.includes(selectorVentanaWeb.value)
        ? selectorVentanaWeb.value
        : VENTANA_DEFECTO_WEB;
      actualizarUrlWeb(ventanaActualWeb);
      cargarEstadisticasWeb(ventanaActualWeb);
    });
  }
  tarjetaWeb.addEventListener("toggle", () => {
    if (!tarjetaWeb.open) return;
    asegurarCargaWeb();
  });
  if (tarjetaWeb.open) {
    asegurarCargaWeb();
  }
  if (typeof ResizeObserver === "function" && serieWeb) {
    observadorSerieWeb = new ResizeObserver(() => {
      if (!datosWeb || !datosWeb.hay_datos) return;
      const ancho = anchoMedidoWeb();
      if (Math.abs(ancho - ultimoAnchoSerieWeb) < 8) return;
      pintarSerieWeb();
    });
    observadorSerieWeb.observe(serieWeb);
    window.addEventListener(
      "pagehide",
      () => {
        if (observadorSerieWeb) {
          observadorSerieWeb.disconnect();
          observadorSerieWeb = null;
        }
      },
      { once: true },
    );
  } else {
    window.addEventListener("resize", programarResizeWeb, { passive: true });
    window.addEventListener(
      "pagehide",
      () => {
        window.removeEventListener("resize", programarResizeWeb);
        if (temporizadorResizeWeb !== null) {
          window.cancelAnimationFrame(temporizadorResizeWeb);
          temporizadorResizeWeb = null;
        }
      },
      { once: true },
    );
  }
}

function mostrarPortadaErrorWeb(mensaje) {
  if (!errorPortadaWeb) return;
  errorPortadaWeb.textContent =
    mensaje || textoWeb("plataforma.web_portada_error");
  errorPortadaWeb.hidden = false;
}

function ocultarPortadaErrorWeb() {
  if (errorPortadaWeb) {
    errorPortadaWeb.hidden = true;
    errorPortadaWeb.textContent = "";
  }
}

async function guardarPortadaWeb(evento) {
  if (!checkboxPortadaWeb || !formPortadaWeb) return;
  evento.preventDefault();
  const deseado = checkboxPortadaWeb.checked;
  const anterior = portadaGuardadaWeb;
  ocultarPortadaErrorWeb();
  if (estadoPortadaWeb) estadoPortadaWeb.textContent = "";
  if (botonPortadaWeb) botonPortadaWeb.disabled = true;
  try {
    const respuesta = await fetch(API_ESTADISTICAS_WEB_CONFIG, {
      method: "PATCH",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ mostrar_en_landing: deseado }),
    });
    let datos = {};
    try {
      datos = await respuesta.json();
    } catch (error) {
      datos = {};
    }
    if (!respuesta.ok) {
      const detalle = detalleServidor(datos);
      if (respuesta.status === 401 || respuesta.status === 403) {
        throw new Error(
          mensajeSesionReemplazada(
            respuesta,
            datos,
            claveErrorHttpWeb(respuesta.status),
          ),
        );
      }
      throw new Error(detalle || textoWeb("plataforma.web_portada_error"));
    }
    const nuevoEstado = Boolean(
      datos && datos.config && datos.config.mostrar_en_landing !== undefined
        ? datos.config.mostrar_en_landing
        : deseado,
    );
    checkboxPortadaWeb.checked = nuevoEstado;
    portadaGuardadaWeb = nuevoEstado;
    if (estadoPortadaWeb) {
      estadoPortadaWeb.textContent = textoWeb(
        "plataforma.web_portada_guardado",
      );
    }
  } catch (error) {
    checkboxPortadaWeb.checked = anterior;
    const mensaje =
      error && error.name !== "TypeError" && error.message
        ? error.message
        : textoWeb("plataforma.web_portada_error");
    mostrarPortadaErrorWeb(mensaje);
  } finally {
    if (botonPortadaWeb) botonPortadaWeb.disabled = false;
  }
}

iniciarEstadisticasWeb();
if (formPortadaWeb) {
  formPortadaWeb.addEventListener("submit", guardarPortadaWeb);
}
