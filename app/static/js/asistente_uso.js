// Dashboard de uso, costos y presupuesto del asistente (#265).
// La tarjeta #asistente-uso vive en /plataforma. El estado del periodo y de la
// paginación se guarda en la URL y en data-* del DOM; los secretos (token de
// exportación) solo viven en el <code> visible mientras no se cierre la vista.

const API_USO = "/api/plataforma/asistente";
const USO_POR_PAGINA = 20;
const NS_SVG = "http://www.w3.org/2000/svg";
const PERIODOS_USO = ["mes", "7d", "30d", "personalizado"];
const USO_VIDA_BLOB_MS = 60000;
const USO_TIMEOUT_EXPORTAR_MS = 60000;
const USO_MAX_EXPORT_BYTES = 25 * 1024 * 1024;
const tarjetaUso = document.getElementById("asistente-uso");
const versionesUso = new Map();
let abridorLimitesUso = null;
let contadorSeriesUso = 0;

function localeUso() {
  return typeof window.localeDeIdioma === "function"
    ? window.localeDeIdioma()
    : "es-CO";
}

function numeroUso(valor) {
  if (valor === null || valor === undefined || valor === "") return null;
  const numero =
    typeof valor === "number" ? valor : Number(String(valor).trim());
  return Number.isFinite(numero) ? numero : null;
}

function formatearEnteroUso(valor) {
  const numero = numeroUso(valor);
  if (numero === null) return window.tSeguro("comun.sin_dato");
  return new Intl.NumberFormat(localeUso(), {
    maximumFractionDigits: 0,
  }).format(numero);
}

function formatearPorcentajeUso(valor) {
  const numero = numeroUso(valor);
  if (numero === null) return window.tSeguro("comun.sin_dato");
  return new Intl.NumberFormat(localeUso(), {
    maximumFractionDigits: 1,
  }).format(numero);
}

function formatearUsdUso(valor) {
  const numero = numeroUso(valor);
  if (numero === null) return window.tSeguro("comun.sin_dato");
  if (numero > 0 && numero < 0.01) {
    const centavo = new Intl.NumberFormat(localeUso(), {
      style: "currency",
      currency: "USD",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(0.01);
    return window.tSeguro("plataforma.uso_menor_que", { monto: centavo });
  }
  return new Intl.NumberFormat(localeUso(), {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  }).format(numero);
}

function fechaDesdeValorUso(valor) {
  if (!valor) return null;
  const texto = String(valor);
  if (/^\d{4}-\d{2}-\d{2}$/.test(texto)) {
    const fecha = new Date(`${texto}T00:00:00Z`);
    return Number.isNaN(fecha.getTime()) ? null : fecha;
  }
  const fecha = new Date(texto);
  return Number.isNaN(fecha.getTime()) ? null : fecha;
}

function formatearFechaUso(iso, conHora = false) {
  if (!iso) return window.tSeguro("comun.sin_dato");
  const fecha = fechaDesdeValorUso(iso);
  if (!fecha) return String(iso);
  try {
    if (conHora) {
      return new Intl.DateTimeFormat(localeUso(), {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(fecha);
    }
    return new Intl.DateTimeFormat(localeUso(), {
      day: "numeric",
      month: "short",
      timeZone: "UTC",
    }).format(fecha);
  } catch (error) {
    return fecha.toISOString();
  }
}

function formatearFechaHoraUso(iso) {
  return formatearFechaUso(iso, true);
}

function formatearFechaCortaUso(iso) {
  const fecha = fechaDesdeValorUso(iso);
  if (!fecha) return String(iso || window.tSeguro("comun.sin_dato"));
  try {
    return new Intl.DateTimeFormat(localeUso(), {
      day: "numeric",
      month: "short",
      timeZone: "UTC",
    }).format(fecha);
  } catch (error) {
    return String(iso);
  }
}

function fechaIsoUtc(fecha) {
  const anio = fecha.getUTCFullYear();
  const mes = String(fecha.getUTCMonth() + 1).padStart(2, "0");
  const dia = String(fecha.getUTCDate()).padStart(2, "0");
  return `${anio}-${mes}-${dia}`;
}

function hoyIsoUso() {
  return fechaIsoUtc(new Date());
}

function sumarDiasUso(iso, dias) {
  const fecha = new Date(`${iso}T00:00:00Z`);
  fecha.setUTCDate(fecha.getUTCDate() + dias);
  return fechaIsoUtc(fecha);
}

function normalizarFechaUso(valor) {
  if (!valor || !/^\d{4}-\d{2}-\d{2}$/.test(valor)) return "";
  const fecha = new Date(`${valor}T00:00:00Z`);
  if (Number.isNaN(fecha.getTime()) || fechaIsoUtc(fecha) !== valor) return "";
  return valor;
}

function palabraSolicitudesUso(cantidad) {
  return cantidad === 1
    ? window.tSeguro("plataforma.uso_solicitud_singular")
    : window.tSeguro("plataforma.uso_solicitud_plural");
}

function textoSolicitudesUso(cantidad) {
  const numero = numeroUso(cantidad) ?? 0;
  return `${formatearEnteroUso(numero)} ${palabraSolicitudesUso(numero)}`;
}

function limpiarHijosUso(nodo) {
  if (typeof nodo.replaceChildren === "function") {
    nodo.replaceChildren();
    return;
  }
  nodo.textContent = "";
}

function crearSvgUso(etiqueta, atributos) {
  const elemento = document.createElementNS(NS_SVG, etiqueta);
  Object.entries(atributos || {}).forEach(([nombre, valor]) => {
    elemento.setAttribute(nombre, String(valor));
  });
  return elemento;
}

function crearChipUso(texto, clase) {
  const chip = document.createElement("span");
  chip.className = `chip ${clase || ""}`.trim();
  chip.textContent = texto;
  return chip;
}

function crearCeldaUso(etiqueta) {
  const celda = document.createElement("td");
  celda.dataset.etiqueta = etiqueta;
  return celda;
}

function etiquetaRolUso(rol) {
  if (!rol) return window.tSeguro("comun.sin_dato");
  const clave = `rol.${rol}`;
  const texto = window.tSeguro(clave);
  return texto === clave ? String(rol) : texto;
}

function fijarTextoUso(id, texto) {
  const elemento = document.getElementById(id);
  if (elemento) elemento.textContent = texto;
}

function normalizarUsuarioUso(valor) {
  return String(valor || "")
    .trim()
    .toLowerCase();
}

function periodoConFechasUso() {
  if (!tarjetaUso) return null;
  return calcularRangoUso(
    tarjetaUso.dataset.periodo || "mes",
    tarjetaUso.dataset.desde || "",
    tarjetaUso.dataset.hasta || "",
  );
}

function calcularRangoUso(periodo, desde, hasta) {
  if (periodo === "7d") {
    const hoy = hoyIsoUso();
    return { desde: sumarDiasUso(hoy, -6), hasta: hoy };
  }
  if (periodo === "30d") {
    const hoy = hoyIsoUso();
    return { desde: sumarDiasUso(hoy, -29), hasta: hoy };
  }
  if (periodo === "personalizado") {
    const inicio = normalizarFechaUso(desde);
    const fin = normalizarFechaUso(hasta);
    if (!inicio || !fin || inicio > fin) return null;
    return { desde: inicio, hasta: fin };
  }
  const hoy = hoyIsoUso();
  return { desde: `${hoy.slice(0, 7)}-01`, hasta: hoy };
}

function leerEstadoUrlUso() {
  const parametros = new URLSearchParams(location.search);
  const solicitado = parametros.get("uso_periodo");
  const periodo = PERIODOS_USO.includes(solicitado) ? solicitado : "mes";
  if (periodo === "personalizado") {
    const desde = normalizarFechaUso(parametros.get("uso_desde"));
    const hasta = normalizarFechaUso(parametros.get("uso_hasta"));
    if (desde && hasta && desde <= hasta) return { periodo, desde, hasta };
    return { periodo: "mes", desde: "", hasta: "" };
  }
  return { periodo, desde: "", hasta: "" };
}

function aplicarPeriodoUso(estado) {
  if (!tarjetaUso) return;
  const select = document.getElementById("asistente-uso-periodo");
  const desdeCampo = document.getElementById("asistente-uso-desde-campo");
  const hastaCampo = document.getElementById("asistente-uso-hasta-campo");
  const desdeInput = document.getElementById("asistente-uso-desde");
  const hastaInput = document.getElementById("asistente-uso-hasta");
  const personalizado = estado.periodo === "personalizado";
  if (select) select.value = estado.periodo;
  if (desdeCampo) desdeCampo.hidden = !personalizado;
  if (hastaCampo) hastaCampo.hidden = !personalizado;
  if (desdeInput) {
    desdeInput.disabled = !personalizado;
    if (estado.desde) desdeInput.value = estado.desde;
  }
  if (hastaInput) {
    hastaInput.disabled = !personalizado;
    if (estado.hasta) hastaInput.value = estado.hasta;
  }
  tarjetaUso.dataset.periodo = estado.periodo;
  tarjetaUso.dataset.desde = estado.desde || "";
  tarjetaUso.dataset.hasta = estado.hasta || "";
}

function sincronizarUrlUso(estado) {
  // replaceState no crea entradas de historial: el periodo no participa de
  // atrás/adelante a propósito, para no llenar el historial al filtrar.
  const url = new URL(location.href);
  if (estado.periodo === "mes") url.searchParams.delete("uso_periodo");
  else url.searchParams.set("uso_periodo", estado.periodo);
  if (estado.periodo === "personalizado") {
    url.searchParams.set("uso_desde", estado.desde);
    url.searchParams.set("uso_hasta", estado.hasta);
  } else {
    url.searchParams.delete("uso_desde");
    url.searchParams.delete("uso_hasta");
  }
  history.replaceState(null, "", url);
}

async function peticionUso(ruta, metodo = "GET", cuerpo = undefined) {
  const opciones = { method: metodo, cache: "no-store" };
  if (cuerpo !== undefined) {
    opciones.headers = { "Content-Type": "application/json" };
    opciones.body = JSON.stringify(cuerpo);
  }
  let respuesta;
  try {
    respuesta = await fetch(`${API_USO}${ruta}`, opciones);
  } catch (error) {
    return {
      ok: false,
      error: window.tSeguro("js.plataforma.sin_conectar"),
      status: 0,
    };
  }
  let datos = null;
  try {
    const tipo = respuesta.headers.get("content-type") || "";
    if (tipo.includes("application/json")) datos = await respuesta.json();
  } catch (error) {
    datos = null;
  }
  if (respuesta.status === 401) {
    return {
      ok: false,
      error: mensajeSesionReemplazada(
        respuesta,
        datos,
        "js.plataforma.sesion_expirada",
      ),
      status: 401,
    };
  }
  if (respuesta.status === 403) {
    const codigo = respuesta.headers.get("X-Vie-Error") || "";
    const detalle = codigo ? detalleServidor(datos) : "";
    return {
      ok: false,
      error: detalle || window.tSeguro("js.plataforma.sin_permisos"),
      status: 403,
    };
  }
  if (!respuesta.ok) {
    return {
      ok: false,
      error:
        detalleServidor(datos) ||
        window.tSeguro("js.plataforma.operacion_incompleta"),
      status: respuesta.status,
    };
  }
  return { ok: true, datos: datos || {}, status: respuesta.status };
}

function iniciarCargaUso() {
  if (!tarjetaUso) return;
  const cargas = Number(tarjetaUso.dataset.cargas || "0") + 1;
  tarjetaUso.dataset.cargas = String(cargas);
  tarjetaUso.setAttribute("aria-busy", "true");
  const estado = document.getElementById("asistente-uso-estado");
  if (estado) estado.textContent = window.tSeguro("plataforma.uso_cargando");
}

function terminarCargaUso() {
  if (!tarjetaUso) return;
  const cargas = Math.max(0, Number(tarjetaUso.dataset.cargas || "0") - 1);
  tarjetaUso.dataset.cargas = String(cargas);
  if (cargas > 0) return;
  tarjetaUso.setAttribute("aria-busy", "false");
  const estado = document.getElementById("asistente-uso-estado");
  if (estado) estado.textContent = "";
}

function nuevaVersionUso(clave) {
  const siguiente = (versionesUso.get(clave) || 0) + 1;
  versionesUso.set(clave, siguiente);
  return siguiente;
}

function versionVigenteUso(clave, version) {
  return versionesUso.get(clave) === version;
}

function mostrarErrorUso(idCaja, mensaje, idTexto = "") {
  const caja = document.getElementById(idCaja);
  if (!caja) return;
  if (idTexto) {
    const texto = document.getElementById(idTexto);
    if (texto) texto.textContent = mensaje;
  } else {
    caja.textContent = mensaje;
  }
  caja.hidden = false;
}

function ocultarErrorUso(idCaja) {
  const caja = document.getElementById(idCaja);
  if (caja) caja.hidden = true;
}

function mostrarErrorCargaUso(mensaje) {
  mostrarErrorUso("asistente-uso-error", mensaje, "asistente-uso-error-texto");
}

function ocultarErrorCargaUso() {
  ocultarErrorUso("asistente-uso-error");
}

function avisarUso(texto) {
  const aviso = document.getElementById("asistente-uso-aviso");
  if (!aviso) return;
  aviso.textContent = texto;
  aviso.hidden = false;
}

function limpiarAvisoUso() {
  const aviso = document.getElementById("asistente-uso-aviso");
  if (!aviso) return;
  aviso.textContent = "";
  aviso.hidden = true;
}

function mostrarErrorFiltroUso(mensaje) {
  mostrarErrorUso("asistente-uso-filtro-error", mensaje);
}

function ocultarErrorFiltroUso() {
  ocultarErrorUso("asistente-uso-filtro-error");
}

function textoProyeccionUso(proyeccion, esUsd) {
  if (proyeccion === null)
    return window.tSeguro("plataforma.uso_proyeccion_sin_datos");
  if (esUsd) return formatearUsdUso(proyeccion);
  return window.tSeguro("plataforma.uso_allowance_celda", {
    valor: formatearEnteroUso(proyeccion),
    unidad: window.tSeguro("plataforma.uso_unidad_tokens"),
  });
}

function textoMontoPresupuestoUso(valor, esUsd) {
  if (esUsd) return formatearUsdUso(valor);
  return window.tSeguro("plataforma.uso_allowance_celda", {
    valor: formatearEnteroUso(valor),
    unidad: window.tSeguro("plataforma.uso_unidad_tokens"),
  });
}

function pintarResumenUso(datos) {
  if (!tarjetaUso) return;
  const totales = datos && datos.totales ? datos.totales : {};
  const pres = datos && datos.presupuesto ? datos.presupuesto : {};
  const periodo = datos && datos.periodo ? datos.periodo : {};
  const rango = periodoConFechasUso();
  const rangoEl = document.getElementById("asistente-uso-rango");
  if (rangoEl && rango) {
    rangoEl.textContent = window.tSeguro("plataforma.uso_rango", {
      desde: periodo.desde || rango.desde,
      hasta: periodo.hasta || rango.hasta,
    });
    rangoEl.hidden = false;
  }

  const totalesSolicitudes = numeroUso(totales.solicitudes) ?? 0;
  const totalesTokens = numeroUso(totales.tokens_total) ?? 0;
  const costoMes =
    numeroUso(pres.costo_usd_mes) ?? numeroUso(totales.costo_usd) ?? 0;
  const tokensMes = numeroUso(pres.tokens_mes) ?? totalesTokens;
  const usdPres = numeroUso(pres.mensual_costo_usd);
  const tokPres = numeroUso(pres.mensual_tokens);
  const tieneUsd = usdPres !== null && usdPres > 0;
  const tieneTokens = tokPres !== null && tokPres > 0;
  let modo = "sin";
  if (tieneUsd && tieneTokens) {
    // Con ambos topes configurados, la barra y los chips muestran el que está
    // más cerca de agotarse; el backend aplica los dos.
    modo = costoMes / usdPres >= tokensMes / tokPres ? "usd" : "tokens";
  } else if (tieneUsd) {
    modo = "usd";
  } else if (tieneTokens) {
    modo = "tokens";
  }

  fijarTextoUso("asistente-uso-gasto", formatearUsdUso(totales.costo_usd ?? 0));
  fijarTextoUso("asistente-uso-tokens", formatearEnteroUso(totalesTokens));
  fijarTextoUso(
    "asistente-uso-solicitudes",
    formatearEnteroUso(totalesSolicitudes),
  );

  const chipEstado = document.getElementById("asistente-uso-chip-estado");
  const chipGasto = document.getElementById("asistente-uso-chip-gasto");
  const chipProyeccion = document.getElementById(
    "asistente-uso-chip-proyeccion",
  );
  const chipTokens = document.getElementById("asistente-uso-chip-tokens");
  const progreso = document.getElementById("asistente-uso-progreso");
  const progresoTexto = document.getElementById("asistente-uso-progreso-texto");
  const sinPresupuesto = document.getElementById(
    "asistente-uso-sin-presupuesto",
  );
  const proyDetalle = document.getElementById(
    "asistente-uso-proyeccion-detalle",
  );

  if (chipTokens) {
    chipTokens.hidden = false;
    chipTokens.className = "chip";
    chipTokens.textContent = window.tSeguro("plataforma.uso_chip_tokens", {
      tokens: formatearEnteroUso(tokensMes),
    });
  }

  if (modo === "sin") {
    if (chipEstado) chipEstado.hidden = true;
    if (chipGasto) {
      chipGasto.hidden = false;
      chipGasto.className = "chip";
      chipGasto.textContent = window.tSeguro("plataforma.uso_sin_presupuesto");
    }
    if (progreso) {
      progreso.hidden = true;
      progreso.value = 0;
    }
    if (progresoTexto) progresoTexto.hidden = true;
    if (sinPresupuesto) sinPresupuesto.hidden = false;
    if (proyDetalle) proyDetalle.hidden = true;
    fijarTextoUso("asistente-uso-restante", window.tSeguro("comun.sin_dato"));
    const proyeccionUsd = numeroUso(pres.proyeccion_costo_usd);
    fijarTextoUso(
      "asistente-uso-proyeccion",
      proyeccionUsd === null
        ? window.tSeguro("plataforma.uso_proyeccion_sin_datos")
        : formatearUsdUso(proyeccionUsd),
    );
    if (chipProyeccion) {
      if (proyeccionUsd === null) {
        chipProyeccion.hidden = true;
      } else {
        chipProyeccion.hidden = false;
        chipProyeccion.className = "chip";
        chipProyeccion.textContent = window.tSeguro(
          "plataforma.uso_chip_proyeccion",
          {
            monto: formatearUsdUso(proyeccionUsd),
          },
        );
      }
    }
  } else {
    const esUsd = modo === "usd";
    const presupuestoValor = esUsd ? usdPres : tokPres;
    const gastoValor = esUsd ? costoMes : tokensMes;
    const restanteCrudo = numeroUso(
      esUsd ? pres.restante_costo_usd : pres.restante_tokens,
    );
    const restanteValor =
      restanteCrudo === null ? presupuestoValor - gastoValor : restanteCrudo;
    const porcentaje =
      presupuestoValor > 0 ? (gastoValor / presupuestoValor) * 100 : 0;
    const gastoTxt = esUsd
      ? formatearUsdUso(gastoValor)
      : formatearEnteroUso(gastoValor);
    const presupuestoTxt = esUsd
      ? formatearUsdUso(presupuestoValor)
      : formatearEnteroUso(presupuestoValor);
    const restanteTxt = textoMontoPresupuestoUso(restanteValor, esUsd);
    const porcentajeTxt = formatearPorcentajeUso(porcentaje);

    if (chipGasto) {
      chipGasto.hidden = false;
      chipGasto.className = "chip";
      chipGasto.textContent = window.tSeguro(
        esUsd
          ? "plataforma.uso_chip_gasto"
          : "plataforma.uso_chip_gasto_tokens",
        {
          gasto: gastoTxt,
          presupuesto: presupuestoTxt,
          porcentaje: porcentajeTxt,
        },
      );
    }
    if (chipEstado) {
      chipEstado.hidden = false;
      if (porcentaje < 80) {
        chipEstado.className = "chip estado-activo";
        chipEstado.textContent = window.tSeguro("plataforma.uso_chip_dentro");
      } else if (porcentaje <= 100) {
        chipEstado.className = "chip pendiente";
        chipEstado.textContent = window.tSeguro("plataforma.uso_chip_cerca", {
          restante: restanteTxt,
        });
      } else {
        chipEstado.className = "chip estado-inactivo";
        chipEstado.textContent = window.tSeguro("plataforma.uso_chip_agotado");
      }
    }
    if (progreso) {
      progreso.hidden = false;
      progreso.value = Math.min(100, Math.max(0, porcentaje));
    }
    if (progresoTexto) {
      progresoTexto.hidden = false;
      progresoTexto.textContent = window.tSeguro(
        "plataforma.uso_progreso_texto",
        {
          porcentaje: porcentajeTxt,
          gasto: gastoTxt,
          presupuesto: presupuestoTxt,
        },
      );
    }
    if (sinPresupuesto) sinPresupuesto.hidden = true;
    fijarTextoUso("asistente-uso-restante", restanteTxt);

    const proyeccionCruda = esUsd
      ? pres.proyeccion_costo_usd
      : pres.proyeccion_tokens;
    const proyeccion = numeroUso(proyeccionCruda);
    fijarTextoUso(
      "asistente-uso-proyeccion",
      textoProyeccionUso(proyeccion, esUsd),
    );
    if (chipProyeccion) {
      if (proyeccion === null) {
        chipProyeccion.hidden = true;
      } else {
        chipProyeccion.hidden = false;
        chipProyeccion.className = "chip";
        if (esUsd) {
          chipProyeccion.textContent = window.tSeguro(
            "plataforma.uso_chip_proyeccion",
            {
              monto: formatearUsdUso(proyeccion),
            },
          );
        } else {
          chipProyeccion.textContent = window.tSeguro(
            "plataforma.uso_chip_proyeccion_tokens",
            {
              tokens: formatearEnteroUso(proyeccion),
            },
          );
        }
      }
    }
    if (proyDetalle) {
      proyDetalle.hidden = false;
      if (proyeccion === null) {
        proyDetalle.textContent = window.tSeguro(
          "plataforma.uso_proyeccion_sin_datos",
        );
      } else {
        const porcentajeProyeccion =
          presupuestoValor > 0 ? (proyeccion / presupuestoValor) * 100 : 0;
        proyDetalle.textContent = window.tSeguro(
          "plataforma.uso_proyeccion_generica",
          {
            monto: textoProyeccionUso(proyeccion, esUsd),
            porcentaje: formatearPorcentajeUso(porcentajeProyeccion),
          },
        );
      }
    }
  }

  pintarSerieUso(
    Array.isArray(datos.serie_diaria) ? datos.serie_diaria : [],
    periodo,
  );
  pintarTopUso(Array.isArray(datos.top_usuarios) ? datos.top_usuarios : []);
  pintarRolesUso(
    Array.isArray(datos.por_rol) ? datos.por_rol : [],
    totalesSolicitudes,
  );
  pintarEstadosUso(totales);
  pintarPresupuestoFormularioUso(pres);
  actualizarCurlUso();
}

function inicioSemanaIso(fecha) {
  if (!normalizarFechaUso(fecha)) return "";
  const valor = new Date(`${fecha}T00:00:00Z`);
  const dia = valor.getUTCDay();
  const desplazamiento = (dia + 6) % 7;
  valor.setUTCDate(valor.getUTCDate() - desplazamiento);
  return fechaIsoUtc(valor);
}

// Separación mínima de 58 u: «22 de dez.» en pt-BR a 11 u ocupa 51,7 u y deja
// 6,3 u de aire. En escritorio, 7,5 u cabe sobrado.
function indicesEjeSerieUso(total, hueco) {
  if (total <= 0) return [];
  if (total === 1) return [0];
  const paso = Math.max(1, Math.ceil(58 / hueco));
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

function pintarSerieUso(serie, periodo) {
  const contenedor = document.getElementById("asistente-uso-serie");
  const vacio = document.getElementById("asistente-uso-serie-vacio");
  const subtitulo = document.getElementById("asistente-uso-serie-subtitulo");
  const datosDetalle = document.getElementById("asistente-uso-serie-datos");
  const cuerpo = document.getElementById("asistente-uso-serie-cuerpo");
  if (!contenedor) return;
  limpiarHijosUso(contenedor);
  if (cuerpo) limpiarHijosUso(cuerpo);

  const items = serie
    .map((dia) => ({
      fecha: String(dia.fecha || ""),
      solicitudes: numeroUso(dia.solicitudes) ?? 0,
      tokens: numeroUso(dia.tokens_total) ?? 0,
      costo: numeroUso(dia.costo_usd) ?? 0,
    }))
    .filter((dia) => normalizarFechaUso(dia.fecha))
    .sort((a, b) => a.fecha.localeCompare(b.fecha));

  const hayConsumo = items.some(
    (dia) => dia.solicitudes > 0 || dia.tokens > 0 || dia.costo > 0,
  );
  if (!items.length || !hayConsumo) {
    if (vacio) vacio.hidden = false;
    if (subtitulo) subtitulo.hidden = true;
    if (datosDetalle) datosDetalle.hidden = true;
    return;
  }
  if (vacio) vacio.hidden = true;
  if (datosDetalle) datosDetalle.hidden = false;

  let datos = items;
  let desde = periodo && periodo.desde ? normalizarFechaUso(periodo.desde) : "";
  let hasta = periodo && periodo.hasta ? normalizarFechaUso(periodo.hasta) : "";
  if (!desde || !hasta) {
    const solicitado = periodoConFechasUso();
    if (solicitado) {
      desde = solicitado.desde;
      hasta = solicitado.hasta;
    }
  }
  if ((!desde || !hasta) && items.length) {
    desde = items[0].fecha;
    hasta = items[items.length - 1].fecha;
  }
  let diasPeriodo = 0;
  if (desde && hasta) {
    const milisegundos =
      new Date(`${hasta}T00:00:00Z`) - new Date(`${desde}T00:00:00Z`);
    if (Number.isFinite(milisegundos))
      diasPeriodo = Math.round(milisegundos / 86400000) + 1;
  }
  // Regla de agregación: si el rango solicitado o representado supera 60 días,
  // las barras y la tabla agrupan por semana UTC (lunes como inicio).
  if (diasPeriodo > 60) {
    const semanas = new Map();
    items.forEach((dia) => {
      const inicio = inicioSemanaIso(dia.fecha);
      if (!inicio) return;
      const acumulado = semanas.get(inicio) || {
        fecha: inicio,
        solicitudes: 0,
        tokens: 0,
        costo: 0,
      };
      acumulado.solicitudes += dia.solicitudes;
      acumulado.tokens += dia.tokens;
      acumulado.costo += dia.costo;
      semanas.set(inicio, acumulado);
    });
    datos = Array.from(semanas.values()).sort((a, b) =>
      a.fecha.localeCompare(b.fecha),
    );
    if (subtitulo) {
      subtitulo.textContent = window.tSeguro(
        "plataforma.uso_serie_subtitulo_semanal",
        {
          dias: formatearEnteroUso(diasPeriodo),
        },
      );
      subtitulo.hidden = false;
    }
  } else if (subtitulo) {
    subtitulo.hidden = true;
  }
  if (!datos.length) return;

  const totalSolicitudes = datos.reduce(
    (suma, dia) => suma + dia.solicitudes,
    0,
  );
  const totalCosto = datos.reduce((suma, dia) => suma + dia.costo, 0);
  const maxCosto = datos.reduce(
    (maximo, dia) => Math.max(maximo, dia.costo),
    0,
  );
  const maxSolicitudes = datos.reduce(
    (maximo, dia) => Math.max(maximo, dia.solicitudes),
    0,
  );
  const usarCosto = maxCosto > 0;
  const maxValor = usarCosto ? maxCosto : maxSolicitudes;
  const diaMayor = datos.reduce(
    (mejor, dia) => (dia.costo > mejor.costo ? dia : mejor),
    datos[0],
  );

  contadorSeriesUso += 1;
  const idTituloSerie = `asistente-uso-serie-svg-titulo-${contadorSeriesUso}`;
  const svg = crearSvgUso("svg", {
    viewBox: "0 0 320 140",
    width: "100%",
    role: "img",
    class: "uso-serie-svg",
    "aria-labelledby": idTituloSerie,
  });
  const titulo = crearSvgUso("title", { id: idTituloSerie });
  titulo.textContent = window.tSeguro("plataforma.uso_serie_svg_titulo");
  const descripcion = crearSvgUso("desc");
  descripcion.textContent = window.tSeguro("plataforma.uso_serie_svg_desc", {
    solicitudes: textoSolicitudesUso(totalSolicitudes),
    costo: formatearUsdUso(totalCosto),
    fecha: formatearFechaUso(diaMayor.fecha),
    costo_max: formatearUsdUso(diaMayor.costo),
  });
  svg.appendChild(titulo);
  svg.appendChild(descripcion);

  // Margen de 29 u = 25,85 u de media etiqueta + 3,15 u de aire.
  const margenEje = 29;
  const techo = 10;
  const piso = 24;
  const anchoTrazado = 320 - margenEje * 2;
  const altoTrazado = 140 - techo - piso;
  const base = techo + altoTrazado;
  const total = datos.length;
  const hueco = anchoTrazado / total;
  const anchoBarra = Math.max(1, Math.min(18, hueco * 0.72));
  const indicesEje = new Set(indicesEjeSerieUso(total, hueco));

  datos.forEach((dia, indice) => {
    const valor = usarCosto ? dia.costo : dia.solicitudes;
    let alto = maxValor > 0 ? (valor / maxValor) * altoTrazado : 0;
    if (valor > 0 && alto < 1) alto = 1;
    const x = margenEje + hueco * indice + (hueco - anchoBarra) / 2;
    const y = base - alto;
    const barra = crearSvgUso("rect", {
      x: x.toFixed(2),
      y: y.toFixed(2),
      width: anchoBarra.toFixed(2),
      height: Math.max(0, alto).toFixed(2),
      class: "uso-serie-barra",
    });
    if (alto > 0) {
      const rotulo = crearSvgUso("title");
      rotulo.textContent = window.tSeguro("plataforma.uso_serie_barra", {
        fecha: formatearFechaCortaUso(dia.fecha),
        resumen: textoSolicitudesUso(dia.solicitudes),
        costo: formatearUsdUso(dia.costo),
      });
      barra.appendChild(rotulo);
    }
    svg.appendChild(barra);
    if (indicesEje.has(indice)) {
      const etiqueta = crearSvgUso("text", {
        x: (margenEje + hueco * indice + hueco / 2).toFixed(2),
        y: "136",
        "text-anchor": "middle",
        class: "uso-eje-fecha",
      });
      etiqueta.textContent = formatearFechaCortaUso(dia.fecha);
      svg.appendChild(etiqueta);
    }
  });
  contenedor.appendChild(svg);

  if (cuerpo) {
    datos.forEach((dia) => {
      const fila = document.createElement("tr");
      [
        formatearFechaUso(dia.fecha),
        formatearEnteroUso(dia.solicitudes),
        formatearEnteroUso(dia.tokens),
        formatearUsdUso(dia.costo),
      ].forEach((texto) => {
        const celda = document.createElement("td");
        celda.textContent = texto;
        fila.appendChild(celda);
      });
      cuerpo.appendChild(fila);
    });
  }
}

function crearCeldaUsuarioUso(usuario) {
  const celda = crearCeldaUso(window.tSeguro("comun.usuario"));
  const nombre = document.createElement("strong");
  nombre.textContent =
    usuario.nombre || usuario.username || window.tSeguro("comun.sin_dato");
  celda.appendChild(nombre);
  if (usuario.nombre && usuario.username) {
    celda.appendChild(document.createElement("br"));
    const alias = document.createElement("small");
    alias.textContent = usuario.username;
    celda.appendChild(alias);
  }
  const chips = document.createElement("div");
  chips.className = "uso-chips";
  if (usuario.rol)
    chips.appendChild(
      crearChipUso(etiquetaRolUso(usuario.rol), `role-${usuario.rol}`),
    );
  if (usuario.conjunto)
    chips.appendChild(crearChipUso(usuario.conjunto, "conjunto"));
  if (chips.childElementCount) celda.appendChild(chips);
  return celda;
}

function pintarTopUso(top) {
  const cuerpo = document.getElementById("asistente-uso-top-cuerpo");
  const vacio = document.getElementById("asistente-uso-top-vacio");
  const contenedor = document.getElementById("asistente-uso-top-wrap");
  if (!cuerpo) return;
  limpiarHijosUso(cuerpo);
  if (!top.length) {
    if (vacio) vacio.hidden = false;
    if (contenedor) contenedor.hidden = true;
    return;
  }
  if (vacio) vacio.hidden = true;
  if (contenedor) contenedor.hidden = false;

  const maxCosto = top.reduce(
    (maximo, usuario) => Math.max(maximo, numeroUso(usuario.costo_usd) ?? 0),
    0,
  );
  const maxSolicitudes = top.reduce(
    (maximo, usuario) => Math.max(maximo, numeroUso(usuario.solicitudes) ?? 0),
    0,
  );
  const usarCosto = maxCosto > 0;
  const maxValor = usarCosto ? maxCosto : maxSolicitudes;

  top.forEach((usuario, indice) => {
    const fila = document.createElement("tr");
    fila.dataset.usuario = usuario.username || "";
    const puesto = crearCeldaUso(window.tSeguro("plataforma.uso_col_puesto"));
    puesto.textContent = String(indice + 1);
    fila.appendChild(puesto);

    fila.appendChild(crearCeldaUsuarioUso(usuario));

    const solicitudes = crearCeldaUso(
      window.tSeguro("plataforma.uso_col_solicitudes"),
    );
    solicitudes.textContent = formatearEnteroUso(usuario.solicitudes ?? 0);
    fila.appendChild(solicitudes);

    const tokens = crearCeldaUso(window.tSeguro("plataforma.uso_col_tokens"));
    tokens.textContent = formatearEnteroUso(usuario.tokens_total ?? 0);
    fila.appendChild(tokens);

    const costo = crearCeldaUso(window.tSeguro("plataforma.uso_col_costo"));
    costo.textContent = formatearUsdUso(usuario.costo_usd);
    fila.appendChild(costo);

    const barraCelda = crearCeldaUso("");
    const svg = crearSvgUso("svg", {
      viewBox: "0 0 100 10",
      width: "100%",
      height: "10",
      preserveAspectRatio: "none",
      "aria-hidden": "true",
      focusable: "false",
      class: "uso-barra",
    });
    svg.appendChild(
      crearSvgUso("rect", {
        x: "0",
        y: "0",
        width: "100",
        height: "10",
        rx: "2",
        class: "uso-barra-fondo",
      }),
    );
    const valor = usarCosto
      ? (numeroUso(usuario.costo_usd) ?? 0)
      : (numeroUso(usuario.solicitudes) ?? 0);
    const ancho =
      maxValor > 0 && valor > 0 ? Math.max(2, (valor / maxValor) * 100) : 0;
    if (ancho > 0) {
      svg.appendChild(
        crearSvgUso("rect", {
          x: "0",
          y: "0",
          width: String(ancho),
          height: "10",
          rx: "2",
          class: "uso-barra-valor",
        }),
      );
    }
    barraCelda.appendChild(svg);
    fila.appendChild(barraCelda);
    cuerpo.appendChild(fila);
  });
}

function pintarRolesUso(porRol, totalSolicitudes) {
  const cuerpo = document.getElementById("asistente-uso-roles-cuerpo");
  const vacio = document.getElementById("asistente-uso-roles-vacio");
  const contenedor = document.getElementById("asistente-uso-roles-wrap");
  if (!cuerpo) return;
  limpiarHijosUso(cuerpo);
  if (!porRol.length) {
    if (vacio) vacio.hidden = false;
    if (contenedor) contenedor.hidden = true;
    return;
  }
  if (vacio) vacio.hidden = true;
  if (contenedor) contenedor.hidden = false;

  const total =
    totalSolicitudes > 0
      ? totalSolicitudes
      : porRol.reduce(
          (suma, fila) => suma + (numeroUso(fila.solicitudes) ?? 0),
          0,
        );

  porRol.forEach((filaRol) => {
    const fila = document.createElement("tr");
    const celdaRol = document.createElement("td");
    celdaRol.appendChild(
      crearChipUso(
        etiquetaRolUso(filaRol.rol),
        filaRol.rol ? `role-${filaRol.rol}` : "",
      ),
    );
    fila.appendChild(celdaRol);

    const solicitudes = document.createElement("td");
    solicitudes.textContent = formatearEnteroUso(filaRol.solicitudes ?? 0);
    fila.appendChild(solicitudes);

    const tokens = document.createElement("td");
    tokens.textContent = formatearEnteroUso(filaRol.tokens_total ?? 0);
    fila.appendChild(tokens);

    const costo = document.createElement("td");
    costo.textContent = formatearUsdUso(filaRol.costo_usd);
    fila.appendChild(costo);

    const porcentaje = document.createElement("td");
    const proporcion =
      total > 0 ? ((numeroUso(filaRol.solicitudes) ?? 0) / total) * 100 : 0;
    porcentaje.textContent = window.tSeguro("plataforma.uso_porcentaje", {
      valor: formatearPorcentajeUso(proporcion),
    });
    fila.appendChild(porcentaje);
    cuerpo.appendChild(fila);
  });
}

function pintarEstadosUso(totales) {
  const elemento = document.getElementById("asistente-uso-estados");
  if (!elemento) return;
  const rechazadas = numeroUso(totales.rechazadas);
  const demoradas = numeroUso(totales.demoradas);
  const errores = numeroUso(totales.errores);
  if (rechazadas === null && demoradas === null && errores === null) {
    elemento.hidden = true;
    return;
  }
  elemento.hidden = false;
  elemento.textContent = window.tSeguro("plataforma.uso_estados_resumen", {
    rechazadas: formatearEnteroUso(rechazadas ?? 0),
    demoradas: formatearEnteroUso(demoradas ?? 0),
    errores: formatearEnteroUso(errores ?? 0),
  });
}

function leerFiltrosUsuariosUso() {
  const buscarEl = document.getElementById("asistente-uso-usuarios-buscar");
  return { buscar: buscarEl ? buscarEl.value.trim() : "" };
}

function consultaUsuariosUso(rango, pagina, filtros) {
  const parametros = new URLSearchParams({
    desde: rango.desde,
    hasta: rango.hasta,
    pagina: String(pagina),
    por_pagina: String(USO_POR_PAGINA),
  });
  if (filtros.buscar) parametros.set("buscar", filtros.buscar);
  return `/usuarios?${parametros.toString()}`;
}

function penalizacionVigenteUso(valor) {
  if (!valor) return false;
  const fecha = new Date(valor);
  return !Number.isNaN(fecha.getTime()) && fecha.getTime() > Date.now();
}

function crearFilaUsuarioUso(usuario) {
  const fila = document.createElement("tr");
  fila.dataset.usuario = usuario.username || "";
  fila.appendChild(crearCeldaUsuarioUso(usuario));

  const celdaUso = crearCeldaUso(window.tSeguro("plataforma.uso_col_uso"));
  celdaUso.textContent = window.tSeguro("plataforma.uso_uso_celda", {
    solicitudes: textoSolicitudesUso(usuario.solicitudes),
    tokens: formatearEnteroUso(usuario.tokens_total),
    costo: formatearUsdUso(usuario.costo_usd),
  });
  fila.appendChild(celdaUso);

  const allowanceManual = numeroUso(usuario.allowance_diaria);
  const allowanceEfectiva = numeroUso(usuario.allowance_efectiva);

  const celdaAllowance = crearCeldaUso(
    window.tSeguro("plataforma.uso_col_allowance"),
  );
  celdaAllowance.textContent =
    allowanceEfectiva === null
      ? window.tSeguro("comun.sin_dato")
      : formatearEnteroUso(allowanceEfectiva);
  fila.appendChild(celdaAllowance);

  const celdaEstado = crearCeldaUso(window.tSeguro("comun.estado"));
  const chipsEstado = document.createElement("div");
  chipsEstado.className = "uso-chips";
  chipsEstado.appendChild(
    crearChipUso(
      window.tSeguro(
        allowanceManual !== null
          ? "plataforma.uso_chip_manual"
          : "plataforma.uso_chip_dinamica",
      ),
      allowanceManual !== null ? "manual" : "estado-activo",
    ),
  );
  const demoradas = numeroUso(usuario.demoradas) ?? 0;
  const delay = numeroUso(usuario.delay_segundos) ?? 0;
  if (demoradas > 0 || delay > 0) {
    chipsEstado.appendChild(
      crearChipUso(window.tSeguro("plataforma.uso_chip_demorado"), "pendiente"),
    );
  }
  if (penalizacionVigenteUso(usuario.penalizacion_hasta)) {
    chipsEstado.appendChild(
      crearChipUso(
        window.tSeguro("plataforma.uso_chip_penalizado"),
        "estado-inactivo",
      ),
    );
  }
  celdaEstado.appendChild(chipsEstado);
  fila.appendChild(celdaEstado);

  const celdaAcciones = crearCeldaUso(window.tSeguro("comun.acciones"));
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "small";
  boton.dataset.ajustarUso = usuario.username || "";
  boton.dataset.nombre = usuario.nombre || "";
  boton.dataset.rol = usuario.rol || "";
  boton.dataset.conjunto = usuario.conjunto || "";
  boton.dataset.allowance =
    allowanceManual !== null ? String(allowanceManual) : "";
  boton.dataset.allowanceEfectiva =
    allowanceEfectiva !== null ? String(allowanceEfectiva) : "";
  boton.dataset.delay = String(delay);
  boton.dataset.penalizacion = usuario.penalizacion_hasta || "";
  boton.dataset.solicitudes = String(numeroUso(usuario.solicitudes) ?? 0);
  boton.dataset.tokens = String(numeroUso(usuario.tokens_total) ?? 0);
  boton.dataset.costo = String(usuario.costo_usd ?? "");
  boton.dataset.demoradas = String(demoradas);
  boton.dataset.rechazadas = String(numeroUso(usuario.rechazadas) ?? 0);
  boton.textContent = window.tSeguro("plataforma.uso_ajustar_limites");
  celdaAcciones.appendChild(boton);
  fila.appendChild(celdaAcciones);
  return fila;
}

function datosUsuarioDesdeBotonUso(boton) {
  const allowanceCruda = boton.dataset.allowance || "";
  const efectivaCruda = boton.dataset.allowanceEfectiva || "";
  return {
    username: boton.dataset.ajustarUso || "",
    nombre: boton.dataset.nombre || "",
    rol: boton.dataset.rol || "",
    conjunto: boton.dataset.conjunto || "",
    solicitudes: numeroUso(boton.dataset.solicitudes) ?? 0,
    tokens_total: numeroUso(boton.dataset.tokens) ?? 0,
    costo_usd: boton.dataset.costo || "0",
    allowance_diaria: allowanceCruda === "" ? null : numeroUso(allowanceCruda),
    allowance_efectiva: efectivaCruda === "" ? null : numeroUso(efectivaCruda),
    delay_segundos: numeroUso(boton.dataset.delay) ?? 0,
    penalizacion_hasta: boton.dataset.penalizacion || null,
    demoradas: numeroUso(boton.dataset.demoradas) ?? 0,
    rechazadas: numeroUso(boton.dataset.rechazadas) ?? 0,
  };
}

function aplicarUsuarioRespuestaUso(datos, usuario) {
  if (!usuario || typeof usuario !== "object") return datos;
  [
    "allowance_diaria",
    "allowance_efectiva",
    "delay_segundos",
    "penalizacion_hasta",
    "demoradas",
    "rechazadas",
    "solicitudes",
    "tokens_total",
    "costo_usd",
    "rol",
    "conjunto",
    "nombre",
  ].forEach((campo) => {
    if (Object.prototype.hasOwnProperty.call(usuario, campo))
      datos[campo] = usuario[campo];
  });
  return datos;
}

function buscarBotonAjusteUso(username) {
  const objetivo = String(username || "");
  if (!objetivo) return null;
  const normalizado = normalizarUsuarioUso(objetivo);
  const botones = document.querySelectorAll(
    "#asistente-uso-usuarios-cuerpo button[data-ajustar-uso]",
  );
  for (const boton of botones) {
    if (boton.dataset.ajustarUso === objetivo) return boton;
  }
  for (const boton of botones) {
    if (normalizarUsuarioUso(boton.dataset.ajustarUso) === normalizado)
      return boton;
  }
  return null;
}

function pintarUsuariosUso(datos, filtros) {
  const cuerpo = document.getElementById("asistente-uso-usuarios-cuerpo");
  const vacio = document.getElementById("asistente-uso-usuarios-vacio");
  const paginador = document.getElementById("asistente-uso-usuarios-paginador");
  const botonAnterior = document.getElementById(
    "asistente-uso-usuarios-anterior",
  );
  const botonSiguiente = document.getElementById(
    "asistente-uso-usuarios-siguiente",
  );
  if (!cuerpo) return;
  const contenedorTabla = cuerpo.closest(".table-wrap");
  const usuarios = Array.isArray(datos.usuarios) ? datos.usuarios : [];
  const pagina = Math.max(1, numeroUso(datos.pagina) ?? 1);
  const total = Math.max(0, numeroUso(datos.total) ?? 0);
  const porPagina = Math.max(1, numeroUso(datos.por_pagina) ?? USO_POR_PAGINA);
  const paginas = Math.max(1, Math.ceil(total / porPagina));
  tarjetaUso.dataset.pagina = String(pagina);
  tarjetaUso.dataset.paginas = String(paginas);

  limpiarHijosUso(cuerpo);
  const sinFiltros = !filtros.buscar;
  if (sinFiltros)
    fijarTextoUso("asistente-uso-usuarios-activos", formatearEnteroUso(total));

  if (!usuarios.length) {
    if (vacio) vacio.hidden = false;
    if (contenedorTabla) contenedorTabla.hidden = true;
  } else {
    if (vacio) vacio.hidden = true;
    if (contenedorTabla) contenedorTabla.hidden = false;
    usuarios.forEach((usuario) =>
      cuerpo.appendChild(crearFilaUsuarioUso(usuario)),
    );
  }

  if (paginador) paginador.hidden = paginas <= 1;
  if (botonAnterior) botonAnterior.disabled = pagina <= 1;
  if (botonSiguiente) botonSiguiente.disabled = pagina >= paginas;
  const bloqueSalto = document.getElementById(
    "asistente-uso-usuarios-salto-bloque",
  );
  const campoPagina = document.getElementById("asistente-uso-usuarios-salto");
  const botonIr = document.getElementById("asistente-uso-usuarios-ir");
  if (bloqueSalto) bloqueSalto.hidden = paginas <= 2;
  if (campoPagina) {
    campoPagina.max = String(paginas);
    if (document.activeElement !== campoPagina) {
      campoPagina.value = String(pagina);
    }
    campoPagina.disabled = paginas <= 1;
  }
  if (botonIr) botonIr.disabled = paginas <= 1;
  const info = document.getElementById("asistente-uso-usuarios-pagina");
  if (info) {
    info.textContent = window.tSeguro("plataforma.uso_pagina_info", {
      pagina,
      paginas,
    });
  }
}

async function cargarResumenUso() {
  if (!tarjetaUso) return false;
  const rango = periodoConFechasUso();
  if (!rango) return false;
  const version = nuevaVersionUso("versionResumen");
  ocultarErrorCargaUso();
  iniciarCargaUso();
  let res;
  try {
    res = await peticionUso(
      `/resumen?desde=${encodeURIComponent(rango.desde)}&hasta=${encodeURIComponent(rango.hasta)}`,
    );
  } finally {
    terminarCargaUso();
  }
  if (!versionVigenteUso("versionResumen", version)) return false;
  if (!res || !res.ok) {
    mostrarErrorCargaUso(
      (res && res.error) || window.tSeguro("plataforma.uso_error_carga"),
    );
    return false;
  }
  pintarResumenUso(res.datos || {});
  return true;
}

async function cargarUsuariosUso(opciones = {}) {
  if (!tarjetaUso) return false;
  const rango = periodoConFechasUso();
  if (!rango) return false;
  const paginaPrevia = tarjetaUso.dataset.pagina;
  if (opciones.reiniciarPagina) tarjetaUso.dataset.pagina = "1";
  const filtros = leerFiltrosUsuariosUso();
  const pagina = Math.max(1, numeroUso(tarjetaUso.dataset.pagina) ?? 1);
  const version = nuevaVersionUso("versionUsuarios");
  ocultarErrorCargaUso();
  iniciarCargaUso();
  let res;
  try {
    res = await peticionUso(consultaUsuariosUso(rango, pagina, filtros));
  } finally {
    terminarCargaUso();
  }
  if (!versionVigenteUso("versionUsuarios", version)) return false;
  if (!res || !res.ok) {
    if (paginaPrevia !== undefined) tarjetaUso.dataset.pagina = paginaPrevia;
    mostrarErrorCargaUso(
      (res && res.error) ||
        window.tSeguro("plataforma.uso_error_carga_usuarios"),
    );
    return false;
  }
  const datos = res.datos || {};
  const total = Math.max(0, numeroUso(datos.total) ?? 0);
  const porPagina = Math.max(1, numeroUso(datos.por_pagina) ?? USO_POR_PAGINA);
  const paginas = Math.max(1, Math.ceil(total / porPagina));
  if (total > 0 && pagina > paginas && !opciones.reintento) {
    if (!versionVigenteUso("versionUsuarios", version)) return false;
    tarjetaUso.dataset.pagina = String(paginas);
    return cargarUsuariosUso({ ...opciones, reintento: true });
  }
  pintarUsuariosUso(datos, filtros);
  return true;
}

async function cargarUsoCompleto(opciones = {}) {
  if (!tarjetaUso) return;
  if (
    !opciones.forzar &&
    Number(tarjetaUso.dataset.cargandoCompleto || "0") > 0
  )
    return;
  const rango = periodoConFechasUso();
  if (!rango) return;
  tarjetaUso.dataset.cargandoCompleto = String(
    Number(tarjetaUso.dataset.cargandoCompleto || "0") + 1,
  );
  const versionResumen = nuevaVersionUso("versionResumen");
  const versionUsuarios = nuevaVersionUso("versionUsuarios");
  limpiarAvisoUso();
  ocultarErrorCargaUso();
  iniciarCargaUso();
  const filtros = leerFiltrosUsuariosUso();
  const pagina = Math.max(1, numeroUso(tarjetaUso.dataset.pagina) ?? 1);
  let resResumen;
  let resUsuarios;
  try {
    [resResumen, resUsuarios] = await Promise.all([
      peticionUso(
        `/resumen?desde=${encodeURIComponent(rango.desde)}&hasta=${encodeURIComponent(rango.hasta)}`,
      ),
      peticionUso(consultaUsuariosUso(rango, pagina, filtros)),
    ]);
  } finally {
    terminarCargaUso();
    const restantes = Math.max(
      0,
      Number(tarjetaUso.dataset.cargandoCompleto || "0") - 1,
    );
    if (restantes === 0) delete tarjetaUso.dataset.cargandoCompleto;
    else tarjetaUso.dataset.cargandoCompleto = String(restantes);
  }
  const resumenVigente = versionVigenteUso("versionResumen", versionResumen);
  const usuariosVigente = versionVigenteUso("versionUsuarios", versionUsuarios);
  let fallo = "";
  if (resumenVigente) {
    if (resResumen && resResumen.ok) {
      pintarResumenUso(resResumen.datos || {});
    } else {
      fallo =
        (resResumen && resResumen.error) ||
        window.tSeguro("plataforma.uso_error_carga");
    }
  }
  if (usuariosVigente) {
    if (resUsuarios && resUsuarios.ok) {
      pintarUsuariosUso(resUsuarios.datos || {}, filtros);
    } else if (!fallo) {
      fallo =
        (resUsuarios && resUsuarios.error) ||
        window.tSeguro("plataforma.uso_error_carga_usuarios");
    }
  }
  if (fallo) mostrarErrorCargaUso(fallo);
  else if (resumenVigente && usuariosVigente) tarjetaUso.dataset.cargado = "1";
}

function actualizarCurlUso() {
  const rango = periodoConFechasUso();
  const codigo = document.getElementById("asistente-uso-curl");
  if (!rango || !codigo) return;
  const formatoEl = document.getElementById("asistente-uso-exportar-formato");
  const parametros = new URLSearchParams({
    desde: rango.desde,
    hasta: rango.hasta,
    formato: formatoEl ? formatoEl.value : "json",
  });
  const formExportar = document.getElementById("asistente-uso-exportar-form");
  if (formExportar) {
    const usuario = (
      formExportar.querySelector('[name="username"]')?.value || ""
    ).trim();
    const rol = formExportar.querySelector('[name="rol"]')?.value || "";
    const conjunto =
      formExportar.querySelector('[name="conjunto_id"]')?.value || "";
    if (usuario) parametros.set("username", usuario);
    if (rol) parametros.set("rol", rol);
    if (conjunto) parametros.set("conjunto_id", conjunto);
  }
  const url = `${location.origin}${API_USO}/exportar?${parametros.toString()}`;
  codigo.textContent = window.tSeguro("plataforma.uso_curl_comando", { url });
}

function mismoNumeroCampoUso(actual, original) {
  const actualTxt = String(actual || "").trim();
  const originalTxt = String(original || "").trim();
  if (actualTxt === "" && originalTxt === "") return true;
  if (actualTxt === "" || originalTxt === "") return false;
  const valorActual = numeroUso(actualTxt);
  const valorOriginal = numeroUso(originalTxt);
  return (
    valorActual !== null &&
    valorOriginal !== null &&
    valorActual === valorOriginal
  );
}

function textoCampoPresupuestoUso(valor) {
  const numero = numeroUso(valor);
  return numero === null || numero === 0 ? "" : String(numero);
}

function textoCampoOpcionalUso(valor) {
  const numero = numeroUso(valor);
  return numero === null ? "" : String(numero);
}

function marcarPresupuestoGuardadoUso(form) {
  if (!form) return;
  form.querySelectorAll("input").forEach((campo) => {
    if (campo.type === "checkbox") campo.defaultChecked = campo.checked;
    else campo.defaultValue = campo.value;
  });
  const contenedorPrecios = document.getElementById("asistente-uso-precios");
  if (contenedorPrecios) {
    const resultado = recogerPreciosUso();
    if (resultado.ok)
      contenedorPrecios.dataset.cargados = JSON.stringify(resultado.precios);
  }
}

function deshabilitarFormularioUso(form, deshabilitado) {
  if (!form) return;
  form.querySelectorAll("input, select, button").forEach((control) => {
    control.disabled = deshabilitado;
  });
}

function fijarCampoUso(form, nombre, valor) {
  const campo = form.querySelector(`[name="${nombre}"]`);
  if (!campo) return;
  if (campo.type === "checkbox") {
    campo.checked = Boolean(valor);
    campo.defaultChecked = Boolean(valor);
    return;
  }
  campo.defaultValue = valor;
  campo.value = valor;
}

function anadirFilaPrecioUso(precio, cargada = false) {
  const contenedor = document.getElementById("asistente-uso-precios");
  if (!contenedor) return;
  const fila = document.createElement("div");
  fila.className = "row uso-precio-fila";
  const definiciones = [
    { campo: "modelo", etiqueta: "plataforma.uso_precio_modelo", tipo: "text" },
    {
      campo: "entrada",
      etiqueta: "plataforma.uso_precio_entrada",
      tipo: "number",
    },
    {
      campo: "salida",
      etiqueta: "plataforma.uso_precio_salida",
      tipo: "number",
    },
  ];
  definiciones.forEach((definicion) => {
    const etiqueta = document.createElement("label");
    etiqueta.appendChild(
      document.createTextNode(window.tSeguro(definicion.etiqueta)),
    );
    const entrada = document.createElement("input");
    entrada.type = definicion.tipo;
    entrada.dataset.campo = definicion.campo;
    if (definicion.tipo === "number") {
      entrada.min = "0";
      entrada.step = "0.01";
      entrada.inputMode = "decimal";
    } else {
      entrada.autocomplete = "off";
      entrada.spellcheck = false;
    }
    let valor = "";
    if (precio && typeof precio === "object") {
      if (definicion.campo === "modelo") valor = String(precio.modelo || "");
      else if (definicion.campo === "entrada")
        valor = textoCampoOpcionalUso(precio.entrada_usd_millon);
      else valor = textoCampoOpcionalUso(precio.salida_usd_millon);
    }
    entrada.defaultValue = valor;
    entrada.value = valor;
    etiqueta.appendChild(entrada);
    fila.appendChild(etiqueta);
  });
  const quitar = document.createElement("button");
  quitar.type = "button";
  quitar.className = "small";
  quitar.dataset.quitarPrecio = "1";
  quitar.textContent = window.tSeguro("plataforma.uso_precio_quitar");
  fila.appendChild(quitar);
  if (cargada && precio && typeof precio === "object") {
    fila.dataset.modeloOriginal = String(precio.modelo || "");
  }
  contenedor.appendChild(fila);
}

function pintarPresupuestoFormularioUso(pres) {
  const form = document.getElementById("asistente-uso-presupuesto-form");
  if (!form) return;
  if (form.dataset.pendiente !== "1") {
    fijarCampoUso(
      form,
      "presupuesto_mensual_usd",
      textoCampoPresupuestoUso(pres.mensual_costo_usd),
    );
    fijarCampoUso(
      form,
      "presupuesto_mensual_tokens",
      textoCampoPresupuestoUso(pres.mensual_tokens),
    );
    if (Object.prototype.hasOwnProperty.call(pres, "margen_dinamico_pct")) {
      fijarCampoUso(
        form,
        "margen_dinamico_pct",
        textoCampoOpcionalUso(pres.margen_dinamico_pct),
      );
    }
    if (
      Object.prototype.hasOwnProperty.call(pres, "delay_umbral_solicitudes")
    ) {
      fijarCampoUso(
        form,
        "delay_umbral_solicitudes",
        textoCampoOpcionalUso(pres.delay_umbral_solicitudes),
      );
    }
    if (Object.prototype.hasOwnProperty.call(pres, "delay_segundos")) {
      fijarCampoUso(
        form,
        "delay_segundos",
        textoCampoOpcionalUso(pres.delay_segundos),
      );
    }
    fijarCampoUso(form, "allowance_dinamica", Boolean(pres.allowance_dinamica));
    fijarCampoUso(form, "presupuesto_duro", Boolean(pres.presupuesto_duro));

    const contenedorPrecios = document.getElementById("asistente-uso-precios");
    if (contenedorPrecios) {
      const precios = Array.isArray(pres.precios) ? pres.precios : null;
      if (precios) {
        limpiarHijosUso(contenedorPrecios);
        if (precios.length)
          precios.forEach((precio) => anadirFilaPrecioUso(precio, true));
        else anadirFilaPrecioUso(null, false);
        contenedorPrecios.dataset.cargados = JSON.stringify(
          precios.map((precio) => ({
            modelo: String(precio.modelo || ""),
            entrada_usd_millon: Number(precio.entrada_usd_millon ?? 0),
            salida_usd_millon: Number(precio.salida_usd_millon ?? 0),
          })),
        );
      } else if (!contenedorPrecios.querySelector(".uso-precio-fila")) {
        anadirFilaPrecioUso(null, false);
      }
    }
  }

  const resumen = document.getElementById("asistente-uso-presupuesto-resumen");
  if (resumen) {
    const usd = numeroUso(pres.mensual_costo_usd);
    const tokens = numeroUso(pres.mensual_tokens);
    const estado = pres.allowance_dinamica
      ? window.tSeguro("plataforma.uso_allowance_activa")
      : window.tSeguro("plataforma.uso_allowance_manual_estado");
    if (usd !== null && usd > 0) {
      resumen.textContent = window.tSeguro(
        "plataforma.uso_presupuesto_resumen",
        {
          valor: formatearUsdUso(usd),
          estado,
        },
      );
    } else if (tokens !== null && tokens > 0) {
      resumen.textContent = window.tSeguro(
        "plataforma.uso_presupuesto_resumen",
        {
          valor: window.tSeguro("plataforma.uso_allowance_celda", {
            valor: formatearEnteroUso(tokens),
            unidad: window.tSeguro("plataforma.uso_unidad_tokens"),
          }),
          estado,
        },
      );
    } else {
      resumen.textContent = window.tSeguro(
        "plataforma.uso_presupuesto_resumen_sin",
        { estado },
      );
    }
  }
}

function mostrarErrorPresupuestoUso(mensaje) {
  mostrarErrorUso("asistente-uso-presupuesto-error", mensaje);
}

function ocultarErrorPresupuestoUso() {
  ocultarErrorUso("asistente-uso-presupuesto-error");
}

function recogerPreciosUso() {
  const contenedor = document.getElementById("asistente-uso-precios");
  if (!contenedor) return { ok: true, precios: [] };
  const precios = [];
  const modelosVistos = new Set();
  for (const fila of contenedor.querySelectorAll(".uso-precio-fila")) {
    const modeloEl = fila.querySelector('[data-campo="modelo"]');
    const entradaEl = fila.querySelector('[data-campo="entrada"]');
    const salidaEl = fila.querySelector('[data-campo="salida"]');
    const modelo = modeloEl ? modeloEl.value.trim() : "";
    const entradaCruda = entradaEl ? entradaEl.value.trim() : "";
    const salidaCruda = salidaEl ? salidaEl.value.trim() : "";
    if (!modelo && !entradaCruda && !salidaCruda) continue;
    if (!modelo || !entradaCruda || !salidaCruda)
      return { ok: false, precios: [] };
    const claveModelo = modelo.toLowerCase();
    if (modelosVistos.has(claveModelo)) return { ok: false, precios: [] };
    modelosVistos.add(claveModelo);
    const entrada = numeroUso(entradaCruda);
    const salida = numeroUso(salidaCruda);
    if (entrada === null || salida === null || entrada < 0 || salida < 0) {
      return { ok: false, precios: [] };
    }
    precios.push({
      modelo,
      entrada_usd_millon: entrada,
      salida_usd_millon: salida,
    });
  }
  return { ok: true, precios };
}

async function guardarPresupuestoUso(evento) {
  evento.preventDefault();
  const form = evento.currentTarget;
  const boton = document.getElementById("asistente-uso-presupuesto-guardar");
  ocultarErrorPresupuestoUso();
  const campo = (nombre) => form.querySelector(`[name="${nombre}"]`);
  const usdCrudo = (campo("presupuesto_mensual_usd")?.value || "").trim();
  const tokensCrudo = (campo("presupuesto_mensual_tokens")?.value || "").trim();
  const margenCrudo = (campo("margen_dinamico_pct")?.value || "").trim();
  const umbralCrudo = (campo("delay_umbral_solicitudes")?.value || "").trim();
  const delayCrudo = (campo("delay_segundos")?.value || "").trim();

  let usd = 0;
  if (usdCrudo !== "") {
    if (!/^\d+(?:\.\d{1,6})?$/.test(usdCrudo)) {
      mostrarErrorPresupuestoUso(window.tSeguro("plataforma.uso_error_usd"));
      return;
    }
    usd = Number(usdCrudo);
    if (!Number.isFinite(usd) || usd < 0 || usd > 1000000) {
      mostrarErrorPresupuestoUso(window.tSeguro("plataforma.uso_error_usd"));
      return;
    }
  }
  let tokens = 0;
  if (tokensCrudo !== "") {
    const numeroTokens = Number(tokensCrudo);
    if (!/^\d+$/.test(tokensCrudo) || !Number.isSafeInteger(numeroTokens)) {
      mostrarErrorPresupuestoUso(
        window.tSeguro("plataforma.uso_error_entero_no_negativo", {
          campo: window.tSeguro("plataforma.uso_presupuesto_tokens"),
        }),
      );
      return;
    }
    tokens = numeroTokens;
  }
  if (margenCrudo !== "") {
    const margen = Number(margenCrudo);
    if (
      !/^\d+$/.test(margenCrudo) ||
      !Number.isSafeInteger(margen) ||
      margen < 0 ||
      margen > 100
    ) {
      mostrarErrorPresupuestoUso(
        window.tSeguro("plataforma.uso_error_porcentaje", {
          campo: window.tSeguro("plataforma.uso_margen_label"),
        }),
      );
      return;
    }
  }
  if (umbralCrudo !== "") {
    const umbral = Number(umbralCrudo);
    if (!/^\d+$/.test(umbralCrudo) || !Number.isSafeInteger(umbral)) {
      mostrarErrorPresupuestoUso(
        window.tSeguro("plataforma.uso_error_entero_no_negativo", {
          campo: window.tSeguro("plataforma.uso_umbral_delay_label"),
        }),
      );
      return;
    }
  }
  if (delayCrudo !== "") {
    const delay = Number(delayCrudo);
    if (!/^\d+$/.test(delayCrudo) || !Number.isSafeInteger(delay)) {
      mostrarErrorPresupuestoUso(
        window.tSeguro("plataforma.uso_error_entero_no_negativo", {
          campo: window.tSeguro("plataforma.uso_delay_global_label"),
        }),
      );
      return;
    }
  }
  const resultadoPrecios = recogerPreciosUso();
  if (!resultadoPrecios.ok) {
    mostrarErrorPresupuestoUso(window.tSeguro("plataforma.uso_error_precio"));
    return;
  }

  const campoUsd = campo("presupuesto_mensual_usd");
  const campoTokens = campo("presupuesto_mensual_tokens");
  const campoAllowance = campo("allowance_dinamica");
  const campoDuro = campo("presupuesto_duro");
  const campoMargen = campo("margen_dinamico_pct");
  const campoUmbral = campo("delay_umbral_solicitudes");
  const campoDelay = campo("delay_segundos");
  const contenedorPrecios = document.getElementById("asistente-uso-precios");
  const usdDefault = campoUsd ? campoUsd.defaultValue.trim() : "";
  const tokensDefault = campoTokens ? campoTokens.defaultValue.trim() : "";
  const quitaPresupuesto =
    ((numeroUso(usdDefault) ?? 0) > 0 && usd === 0) ||
    ((numeroUso(tokensDefault) ?? 0) > 0 && tokens === 0);
  if (
    quitaPresupuesto &&
    !confirm(window.tSeguro("plataforma.uso_confirmar_quitar_presupuesto"))
  ) {
    return;
  }
  const cuerpo = {};
  if (!mismoNumeroCampoUso(usdCrudo, usdDefault)) {
    cuerpo.presupuesto_mensual_usd = usd;
  }
  if (!mismoNumeroCampoUso(tokensCrudo, tokensDefault)) {
    cuerpo.presupuesto_mensual_tokens = tokens;
  }
  if (
    campoAllowance &&
    campoAllowance.checked !== campoAllowance.defaultChecked
  ) {
    cuerpo.allowance_dinamica = campoAllowance.checked;
  }
  if (campoDuro && campoDuro.checked !== campoDuro.defaultChecked) {
    cuerpo.presupuesto_duro = campoDuro.checked;
  }
  if (
    !mismoNumeroCampoUso(
      margenCrudo,
      campoMargen ? campoMargen.defaultValue : "",
    )
  ) {
    cuerpo.margen_dinamico_pct = margenCrudo === "" ? 0 : Number(margenCrudo);
  }
  if (
    !mismoNumeroCampoUso(
      umbralCrudo,
      campoUmbral ? campoUmbral.defaultValue : "",
    )
  ) {
    cuerpo.delay_umbral_solicitudes =
      umbralCrudo === "" ? 0 : Number(umbralCrudo);
  }
  if (
    !mismoNumeroCampoUso(delayCrudo, campoDelay ? campoDelay.defaultValue : "")
  ) {
    cuerpo.delay_segundos = delayCrudo === "" ? 0 : Number(delayCrudo);
  }
  const preciosCargados = contenedorPrecios
    ? contenedorPrecios.dataset.cargados || "[]"
    : "[]";
  if (JSON.stringify(resultadoPrecios.precios) !== preciosCargados) {
    cuerpo.precios = resultadoPrecios.precios;
  }
  if (!Object.keys(cuerpo).length) {
    form.dataset.pendiente = "0";
    avisarUso(window.tSeguro("plataforma.uso_sin_cambios"));
    return;
  }

  deshabilitarFormularioUso(form, true);
  if (boton) boton.disabled = true;
  try {
    const res = await peticionUso("/presupuesto", "PATCH", cuerpo);
    if (!res.ok) {
      mostrarErrorPresupuestoUso(
        res.error || window.tSeguro("plataforma.uso_error_guardar"),
      );
      return;
    }
    form.dataset.pendiente = "0";
    marcarPresupuestoGuardadoUso(form);
    avisarUso(window.tSeguro("plataforma.uso_presupuesto_guardado"));
    await cargarResumenUso();
  } finally {
    deshabilitarFormularioUso(form, false);
    if (boton) boton.disabled = false;
  }
}

function mostrarErrorLimitesUso(mensaje) {
  mostrarErrorUso("asistente-uso-limites-error", mensaje);
}

function ocultarErrorLimitesUso() {
  ocultarErrorUso("asistente-uso-limites-error");
}

function isoADatetimeLocalUso(iso) {
  if (!iso) return "";
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return "";
  const dos = (numero) => String(numero).padStart(2, "0");
  return `${fecha.getFullYear()}-${dos(fecha.getMonth() + 1)}-${dos(fecha.getDate())}T${dos(fecha.getHours())}:${dos(fecha.getMinutes())}`;
}

function datetimeLocalAIsoUso(valor) {
  if (!valor) return null;
  const fecha = new Date(valor);
  if (Number.isNaN(fecha.getTime())) return null;
  return fecha.toISOString();
}

function mismaFechaMinutoUso(a, b) {
  if (!a && !b) return true;
  if (!a || !b) return false;
  const primera = new Date(a);
  const segunda = new Date(b);
  if (Number.isNaN(primera.getTime()) || Number.isNaN(segunda.getTime())) {
    return String(a) === String(b);
  }
  return (
    Math.floor(primera.getTime() / 60000) ===
    Math.floor(segunda.getTime() / 60000)
  );
}

function debeConfirmarBajaAllowanceUso(allowance, original, efectiva) {
  if (allowance === null) return false;
  if (original !== null) return allowance < original;
  if (efectiva !== null) return allowance < efectiva;
  return false;
}

function actualizarPreviaLimitesUso() {
  const lista = document.getElementById("asistente-uso-limites-previa");
  const vacia = document.getElementById("asistente-uso-limites-previa-vacia");
  if (!lista) return;
  limpiarHijosUso(lista);
  const mensajes = [];
  const allowanceCruda = (
    document.getElementById("asistente-uso-limites-allowance")?.value || ""
  ).trim();
  const delayCrudo = (
    document.getElementById("asistente-uso-limites-delay")?.value || ""
  ).trim();
  const penalValor =
    document.getElementById("asistente-uso-limites-penalizacion")?.value || "";
  if (/^\d+$/.test(delayCrudo) && Number(delayCrudo) > 0) {
    mensajes.push(
      window.tSeguro("asistente.demora", {
        segundos: formatearEnteroUso(Number(delayCrudo)),
      }),
    );
  }
  if (/^\d+$/.test(allowanceCruda)) {
    mensajes.push(window.tSeguro("asistente.allowance_agotada"));
  }
  if (penalValor) {
    const fecha = new Date(penalValor);
    if (!Number.isNaN(fecha.getTime())) {
      const segundos = Math.max(
        0,
        Math.floor((fecha.getTime() - Date.now()) / 1000),
      );
      if (segundos > 0) {
        mensajes.push(
          window.tSeguro("asistente.penalizado", {
            segundos: formatearEnteroUso(segundos),
          }),
        );
      }
    }
  }
  mensajes.forEach((texto) => {
    const elemento = document.createElement("li");
    elemento.textContent = texto;
    lista.appendChild(elemento);
  });
  if (vacia) vacia.hidden = mensajes.length > 0;
}

function abrirDialogoLimitesUso(boton) {
  const dialogo = document.getElementById("asistente-uso-limites-dialogo");
  if (!dialogo || !boton) return;
  const username = boton.dataset.ajustarUso || "";
  abridorLimitesUso = boton;
  dialogo.dataset.username = username;
  dialogo.dataset.nombre = boton.dataset.nombre || username;
  dialogo.dataset.allowanceOriginal = boton.dataset.allowance || "";
  dialogo.dataset.allowanceEfectivaOriginal =
    boton.dataset.allowanceEfectiva || "";
  dialogo.dataset.delayOriginal = boton.dataset.delay || "0";
  dialogo.dataset.penalizacionOriginal = boton.dataset.penalizacion || "";

  const linea = document.getElementById("asistente-uso-limites-usuario");
  if (linea) {
    const partes = [username];
    if (boton.dataset.nombre && boton.dataset.nombre !== username)
      partes.push(boton.dataset.nombre);
    if (boton.dataset.rol) partes.push(etiquetaRolUso(boton.dataset.rol));
    if (boton.dataset.conjunto) partes.push(boton.dataset.conjunto);
    linea.textContent = partes.join(" · ");
  }
  dialogo.setAttribute("aria-describedby", "asistente-uso-limites-usuario");
  const unidad = document.getElementById(
    "asistente-uso-limites-allowance-unidad",
  );
  if (unidad)
    unidad.textContent = window.tSeguro("plataforma.uso_allowance_unidad");
  const campoAllowance = document.getElementById(
    "asistente-uso-limites-allowance",
  );
  const campoDelay = document.getElementById("asistente-uso-limites-delay");
  const campoPenal = document.getElementById(
    "asistente-uso-limites-penalizacion",
  );
  if (campoAllowance) campoAllowance.value = dialogo.dataset.allowanceOriginal;
  if (campoDelay) campoDelay.value = dialogo.dataset.delayOriginal;
  if (campoPenal)
    campoPenal.value = isoADatetimeLocalUso(
      dialogo.dataset.penalizacionOriginal,
    );
  ocultarErrorLimitesUso();
  actualizarPreviaLimitesUso();

  if (typeof dialogo.showModal === "function") {
    if (!dialogo.open) dialogo.showModal();
  } else {
    dialogo.setAttribute("open", "");
  }
  if (campoAllowance) campoAllowance.focus();
}

function cerrarDialogoLimitesUso() {
  const dialogo = document.getElementById("asistente-uso-limites-dialogo");
  if (!dialogo) return;
  if (typeof dialogo.close === "function") {
    if (dialogo.open) dialogo.close();
  } else {
    dialogo.removeAttribute("open");
  }
}

async function guardarLimitesUso(evento, quitar) {
  if (evento) evento.preventDefault();
  const dialogo = document.getElementById("asistente-uso-limites-dialogo");
  if (!dialogo || dialogo.dataset.enCurso === "1") return;
  dialogo.dataset.enCurso = "1";
  const botonGuardar = document.getElementById("asistente-uso-limites-guardar");
  const botonQuitar = document.getElementById("asistente-uso-limites-quitar");
  if (botonGuardar) botonGuardar.disabled = true;
  if (botonQuitar) botonQuitar.disabled = true;
  try {
    await procesarGuardarLimitesUso(dialogo, quitar);
  } finally {
    delete dialogo.dataset.enCurso;
    if (botonGuardar) botonGuardar.disabled = false;
    if (botonQuitar) botonQuitar.disabled = false;
  }
}

async function procesarGuardarLimitesUso(dialogo, quitar) {
  const username = dialogo.dataset.username || "";
  const nombre = dialogo.dataset.nombre || username;
  if (!username) return;
  const botonGuardar = document.getElementById("asistente-uso-limites-guardar");
  const botonQuitar = document.getElementById("asistente-uso-limites-quitar");
  ocultarErrorLimitesUso();

  let cuerpo;
  if (quitar) {
    cuerpo = {
      allowance_diaria: null,
      delay_segundos: 0,
      penalizacion_hasta: null,
    };
  } else {
    const allowanceCruda = (
      document.getElementById("asistente-uso-limites-allowance")?.value || ""
    ).trim();
    let allowance = null;
    if (allowanceCruda !== "") {
      if (
        !/^\d+$/.test(allowanceCruda) ||
        !Number.isSafeInteger(Number(allowanceCruda))
      ) {
        mostrarErrorLimitesUso(
          window.tSeguro("plataforma.uso_limites_error_allowance"),
        );
        return;
      }
      allowance = Number(allowanceCruda);
    }
    const delayCrudo = (
      document.getElementById("asistente-uso-limites-delay")?.value || ""
    ).trim();
    let delay = 0;
    if (delayCrudo !== "") {
      if (
        !/^\d+$/.test(delayCrudo) ||
        !Number.isSafeInteger(Number(delayCrudo))
      ) {
        mostrarErrorLimitesUso(
          window.tSeguro("plataforma.uso_limites_error_delay"),
        );
        return;
      }
      delay = Number(delayCrudo);
    }
    const penalValor =
      document.getElementById("asistente-uso-limites-penalizacion")?.value ||
      "";
    let penalizacion = null;
    if (penalValor) {
      penalizacion = datetimeLocalAIsoUso(penalValor);
      if (!penalizacion) {
        mostrarErrorLimitesUso(
          window.tSeguro("plataforma.uso_limites_error_fecha"),
        );
        return;
      }
    }
    const allowanceOriginalCruda = dialogo.dataset.allowanceOriginal || "";
    const allowanceOriginal =
      allowanceOriginalCruda === "" ? null : numeroUso(allowanceOriginalCruda);
    const efectivaOriginalCruda =
      dialogo.dataset.allowanceEfectivaOriginal || "";
    const efectivaOriginal =
      efectivaOriginalCruda === "" ? null : numeroUso(efectivaOriginalCruda);
    const penalizacionOriginal = dialogo.dataset.penalizacionOriginal || "";
    if (
      penalizacion !== null &&
      mismaFechaMinutoUso(penalizacionOriginal || null, penalizacion)
    ) {
      penalizacion = penalizacionOriginal || penalizacion;
    }
    const bajaAllowance = debeConfirmarBajaAllowanceUso(
      allowance,
      allowanceOriginal,
      efectivaOriginal,
    );
    if (bajaAllowance) {
      const valor = textoSolicitudesUso(allowance);
      if (
        !confirm(
          window.tSeguro("plataforma.uso_confirmar_bajar_allowance", {
            usuario: nombre,
            valor,
          }),
        )
      ) {
        return;
      }
    }
    const aplicaPenalizacion =
      penalizacion !== null &&
      !mismaFechaMinutoUso(penalizacionOriginal || null, penalizacion);
    if (aplicaPenalizacion) {
      const fecha = formatearFechaHoraUso(penalizacion);
      if (
        !confirm(
          window.tSeguro("plataforma.uso_confirmar_penalizacion", {
            usuario: nombre,
            fecha,
          }),
        )
      ) {
        return;
      }
    }
    cuerpo = {
      allowance_diaria: allowance,
      delay_segundos: delay,
      penalizacion_hasta: penalizacion,
    };
  }

  if (botonGuardar) botonGuardar.disabled = true;
  if (botonQuitar) botonQuitar.disabled = true;
  try {
    const res = await peticionUso(
      `/usuarios/${encodeURIComponent(username)}`,
      "PATCH",
      cuerpo,
    );
    if (!res.ok) {
      mostrarErrorLimitesUso(
        res.error || window.tSeguro("plataforma.uso_error_guardar"),
      );
      return;
    }
    const usuarioRespuesta =
      res.datos && res.datos.usuario ? res.datos.usuario : null;
    let actualizada = false;
    const boton = buscarBotonAjusteUso(username);
    if (
      boton &&
      usuarioRespuesta &&
      Object.prototype.hasOwnProperty.call(
        usuarioRespuesta,
        "allowance_efectiva",
      )
    ) {
      const fila = boton.closest("tr");
      const datosFila = aplicarUsuarioRespuestaUso(
        datosUsuarioDesdeBotonUso(boton),
        usuarioRespuesta,
      );
      if (
        !Object.prototype.hasOwnProperty.call(
          usuarioRespuesta,
          "allowance_diaria",
        )
      ) {
        datosFila.allowance_diaria = cuerpo.allowance_diaria;
      }
      if (
        !Object.prototype.hasOwnProperty.call(
          usuarioRespuesta,
          "delay_segundos",
        )
      ) {
        datosFila.delay_segundos = cuerpo.delay_segundos;
      }
      if (
        !Object.prototype.hasOwnProperty.call(
          usuarioRespuesta,
          "penalizacion_hasta",
        )
      ) {
        datosFila.penalizacion_hasta = cuerpo.penalizacion_hasta;
      }
      if (fila) {
        const nuevaFila = crearFilaUsuarioUso(datosFila);
        fila.replaceWith(nuevaFila);
        const nuevoBoton = nuevaFila.querySelector("button[data-ajustar-uso]");
        if (nuevoBoton) abridorLimitesUso = nuevoBoton;
        actualizada = true;
      }
    }
    let avisar = true;
    if (actualizada) {
      cerrarDialogoLimitesUso();
    } else {
      const recargada = await cargarUsuariosUso();
      avisar = Boolean(recargada);
      if (recargada) abridorLimitesUso = buscarBotonAjusteUso(username);
      cerrarDialogoLimitesUso();
    }
    if (avisar) {
      avisarUso(
        window.tSeguro(
          quitar
            ? "plataforma.uso_limites_quitados"
            : "plataforma.uso_limites_guardados",
          { usuario: nombre },
        ),
      );
    }
  } finally {
    if (botonGuardar) botonGuardar.disabled = false;
    if (botonQuitar) botonQuitar.disabled = false;
  }
}

function mostrarErrorExportarUso(mensaje) {
  mostrarErrorUso("asistente-uso-exportar-error", mensaje);
}

function ocultarErrorExportarUso() {
  ocultarErrorUso("asistente-uso-exportar-error");
}

function nombreArchivoExportacionUso(disposicion, rango, formato) {
  let nombre = "";
  if (disposicion) {
    const extendido = /filename\*\s*=\s*(?:UTF-8|utf-8)''([^;\r\n]+)/i.exec(
      disposicion,
    );
    if (extendido) {
      const valor = extendido[1].trim().replace(/^"|"$/g, "");
      try {
        nombre = decodeURIComponent(valor);
      } catch (error) {
        nombre = valor;
      }
    }
    if (!nombre) {
      const simple = /filename\s*=\s*(?:"((?:\\.|[^"\\])*)"|([^;\s]+))/i.exec(
        disposicion,
      );
      if (simple) {
        nombre = (simple[1] || simple[2] || "").replace(/\\(.)/g, "$1");
      }
    }
  }
  nombre = String(nombre || "")
    .split(/[\\/]/)
    .pop()
    // eslint-disable-next-line no-control-regex -- sustituye controles y caracteres inválidos
    .replace(/[\u0000-\u001f<>:"|?*]+/g, "_")
    .replace(/\.{2,}/g, ".")
    .replace(/^\.+/, "")
    .trim();
  const extension = formato === "json" ? ".json" : ".csv";
  if (!nombre.toLowerCase().endsWith(extension)) {
    nombre = `${nombre.replace(/[.]+$/, "")}${extension}`;
  }
  if (!nombre || nombre === extension) {
    nombre = `asistente-uso-${rango.desde}_${rango.hasta}${extension}`;
  }
  return nombre;
}

async function descargarExportacionUso(evento) {
  evento.preventDefault();
  const form = evento.currentTarget;
  const boton = document.getElementById("asistente-uso-exportar-descargar");
  ocultarErrorExportarUso();
  const rango = periodoConFechasUso();
  if (!rango) return;
  const formatoEl = document.getElementById("asistente-uso-exportar-formato");
  const formato = (formatoEl ? formatoEl.value : "csv").toLowerCase();
  const parametros = new URLSearchParams({
    desde: rango.desde,
    hasta: rango.hasta,
    formato,
  });
  const usuario = (form.querySelector('[name="username"]')?.value || "").trim();
  const rol = form.querySelector('[name="rol"]')?.value || "";
  const conjunto = form.querySelector('[name="conjunto_id"]')?.value || "";
  if (usuario) parametros.set("username", usuario);
  if (rol) parametros.set("rol", rol);
  if (conjunto) parametros.set("conjunto_id", conjunto);

  if (boton) boton.disabled = true;
  const controlador =
    typeof AbortController === "function" ? new AbortController() : null;
  const temporizador = controlador
    ? window.setTimeout(() => controlador.abort(), USO_TIMEOUT_EXPORTAR_MS)
    : null;
  try {
    let respuesta;
    try {
      const opcionesFetch = {
        method: "GET",
        headers: {
          Accept: formato === "csv" ? "text/csv" : "application/json",
        },
      };
      if (controlador) opcionesFetch.signal = controlador.signal;
      respuesta = await fetch(
        `${API_USO}/exportar?${parametros.toString()}`,
        opcionesFetch,
      );
    } catch (error) {
      const mensaje =
        error && error.name === "AbortError"
          ? window.tSeguro("plataforma.uso_exportacion_tiempo")
          : window.tSeguro("js.plataforma.sin_conectar");
      mostrarErrorExportarUso(mensaje);
      return;
    }
    if (!respuesta.ok) {
      let datos = null;
      const tipoError = (
        respuesta.headers.get("content-type") || ""
      ).toLowerCase();
      if (tipoError.includes("application/json")) {
        try {
          datos = await respuesta.json();
        } catch (error) {
          datos = null;
        }
      }
      const detalle = detalleServidor(datos);
      if (respuesta.status === 401) {
        mostrarErrorExportarUso(
          mensajeSesionReemplazada(
            respuesta,
            datos,
            "js.plataforma.sesion_expirada",
          ),
        );
        return;
      }
      if (respuesta.status === 403) {
        const codigo = respuesta.headers.get("X-Vie-Error") || "";
        mostrarErrorExportarUso(
          (codigo ? detalle : "") ||
            window.tSeguro("js.plataforma.sin_permisos"),
        );
        return;
      }
      mostrarErrorExportarUso(
        detalle || window.tSeguro("plataforma.uso_exportacion_error"),
      );
      return;
    }
    const tipo = (respuesta.headers.get("content-type") || "").toLowerCase();
    const tipoValido =
      formato === "csv"
        ? tipo.startsWith("text/csv")
        : tipo.includes("application/json");
    if (!tipoValido) {
      mostrarErrorExportarUso(
        window.tSeguro("plataforma.uso_exportacion_error"),
      );
      return;
    }
    const largoCabecera = Number(
      respuesta.headers.get("content-length") || "0",
    );
    if (
      Number.isFinite(largoCabecera) &&
      largoCabecera > USO_MAX_EXPORT_BYTES
    ) {
      mostrarErrorExportarUso(
        window.tSeguro("plataforma.uso_exportacion_grande"),
      );
      return;
    }
    const blob = await respuesta.blob();
    if (!blob.size) {
      mostrarErrorExportarUso(
        window.tSeguro("plataforma.uso_exportacion_error"),
      );
      return;
    }
    if (blob.size > USO_MAX_EXPORT_BYTES) {
      mostrarErrorExportarUso(
        window.tSeguro("plataforma.uso_exportacion_grande"),
      );
      return;
    }
    const nombre = nombreArchivoExportacionUso(
      respuesta.headers.get("Content-Disposition"),
      rango,
      formato,
    );
    const url = URL.createObjectURL(blob);
    const enlace = document.createElement("a");
    enlace.href = url;
    enlace.download = nombre;
    document.body.appendChild(enlace);
    enlace.click();
    enlace.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), USO_VIDA_BLOB_MS);
    avisarUso(window.tSeguro("plataforma.uso_exportacion_iniciada"));
  } finally {
    if (temporizador !== null) window.clearTimeout(temporizador);
    if (boton) boton.disabled = false;
  }
}

function mostrarErrorTokenUso(mensaje) {
  mostrarErrorUso("asistente-uso-token-error", mensaje);
}

function ocultarErrorTokenUso() {
  ocultarErrorUso("asistente-uso-token-error");
}

function limpiarTokenEnPantallaUso() {
  const valor = document.getElementById("asistente-uso-token-valor");
  const contenedor = document.getElementById("asistente-uso-token-nuevo");
  if (valor) valor.textContent = "";
  if (contenedor) contenedor.hidden = true;
}

async function cargarEstadoTokenUso() {
  const estadoEl = document.getElementById("asistente-uso-token-estado");
  const botonRevocar = document.getElementById("asistente-uso-token-revocar");
  if (!estadoEl || !tarjetaUso) return false;
  const version = nuevaVersionUso("versionToken");
  ocultarErrorTokenUso();
  const res = await peticionUso("/export-token/estado");
  if (!versionVigenteUso("versionToken", version)) return false;
  if (!res.ok) {
    mostrarErrorTokenUso(
      res.error || window.tSeguro("plataforma.uso_error_carga"),
    );
    return false;
  }
  const datos = res.datos || {};
  const activo = Boolean(datos.activo);
  tarjetaUso.dataset.tokenActivo = activo ? "1" : "0";
  if (botonRevocar) botonRevocar.hidden = !activo;
  if (!activo) {
    estadoEl.textContent = window.tSeguro("plataforma.uso_token_sin");
    return true;
  }
  const ultimo = datos.ultimo_uso_at || datos.ultimo_uso || "";
  estadoEl.textContent = window.tSeguro("plataforma.uso_token_activo", {
    creado: formatearFechaHoraUso(datos.creado_at),
    ultimo: ultimo
      ? formatearFechaHoraUso(ultimo)
      : window.tSeguro("plataforma.uso_token_nunca"),
  });
  return true;
}

async function generarTokenUso() {
  const boton = document.getElementById("asistente-uso-token-generar");
  const botonRevocar = document.getElementById("asistente-uso-token-revocar");
  const estadoEl = document.getElementById("asistente-uso-token-estado");
  const contenedor = document.getElementById("asistente-uso-token-nuevo");
  const valorEl = document.getElementById("asistente-uso-token-valor");
  if (!boton || !contenedor || !valorEl || !tarjetaUso) return;
  if (tarjetaUso.dataset.tokenEnCurso === "1") return;
  tarjetaUso.dataset.tokenEnCurso = "1";
  ocultarErrorTokenUso();
  boton.disabled = true;
  try {
    if (tarjetaUso.dataset.tokenActivo === undefined) {
      const estadoOk = await cargarEstadoTokenUso();
      if (!estadoOk) return;
    }
    if (
      tarjetaUso.dataset.tokenActivo === "1" &&
      !confirm(window.tSeguro("plataforma.uso_token_reemplazar"))
    ) {
      return;
    }
    const res = await peticionUso("/export-token", "POST", {});
    if (!res.ok) {
      mostrarErrorTokenUso(
        res.error || window.tSeguro("js.plataforma.operacion_incompleta"),
      );
      return;
    }
    const token =
      res.datos && typeof res.datos.token === "string" ? res.datos.token : "";
    if (!token) {
      mostrarErrorTokenUso(
        window.tSeguro("js.plataforma.operacion_incompleta"),
      );
      return;
    }
    nuevaVersionUso("versionToken");
    tarjetaUso.dataset.tokenActivo = "1";
    if (botonRevocar) botonRevocar.hidden = false;
    if (estadoEl) {
      estadoEl.textContent = window.tSeguro("plataforma.uso_token_activo", {
        creado: formatearFechaHoraUso(res.datos.creado_at),
        ultimo: window.tSeguro("plataforma.uso_token_nunca"),
      });
    }
    valorEl.textContent = token;
    contenedor.hidden = false;
    avisarUso(window.tSeguro("plataforma.uso_token_generado"));
    const copiar = document.getElementById("asistente-uso-token-copiar");
    if (copiar) copiar.focus();
  } finally {
    boton.disabled = false;
    delete tarjetaUso.dataset.tokenEnCurso;
  }
}

async function revocarTokenUso() {
  const boton = document.getElementById("asistente-uso-token-revocar");
  if (!boton || !tarjetaUso) return;
  if (tarjetaUso.dataset.tokenEnCurso === "1") return;
  tarjetaUso.dataset.tokenEnCurso = "1";
  try {
    if (!confirm(window.tSeguro("plataforma.uso_token_revocar_confirmar")))
      return;
    ocultarErrorTokenUso();
    boton.disabled = true;
    const res = await peticionUso("/export-token", "DELETE");
    if (!res.ok) {
      mostrarErrorTokenUso(
        res.error || window.tSeguro("js.plataforma.operacion_incompleta"),
      );
      return;
    }
    nuevaVersionUso("versionToken");
    tarjetaUso.dataset.tokenActivo = "0";
    boton.hidden = true;
    limpiarTokenEnPantallaUso();
    const estadoEl = document.getElementById("asistente-uso-token-estado");
    if (estadoEl)
      estadoEl.textContent = window.tSeguro("plataforma.uso_token_sin");
    avisarUso(window.tSeguro("plataforma.uso_token_revocado"));
  } finally {
    limpiarTokenEnPantallaUso();
    boton.disabled = false;
    delete tarjetaUso.dataset.tokenEnCurso;
  }
}

async function copiarTokenUso() {
  const valorEl = document.getElementById("asistente-uso-token-valor");
  if (!valorEl) return;
  const token = valorEl.textContent || "";
  if (!token) return;
  ocultarErrorTokenUso();
  let copiado = false;
  if (
    navigator.clipboard &&
    typeof navigator.clipboard.writeText === "function"
  ) {
    try {
      await navigator.clipboard.writeText(token);
      copiado = true;
    } catch (error) {
      copiado = false;
    }
  }
  if (!copiado) {
    try {
      const rango = document.createRange();
      rango.selectNodeContents(valorEl);
      const seleccion = window.getSelection();
      if (seleccion) {
        seleccion.removeAllRanges();
        seleccion.addRange(rango);
      }
      copiado = document.execCommand("copy");
    } catch (error) {
      copiado = false;
    }
  }
  if (copiado) avisarUso(window.tSeguro("plataforma.uso_token_copiado"));
  else
    mostrarErrorTokenUso(window.tSeguro("plataforma.uso_token_error_copiar"));
}

function enlazarEventosUso() {
  if (!tarjetaUso) return;
  const dialogoLimites = document.getElementById(
    "asistente-uso-limites-dialogo",
  );
  const formFiltros = document.getElementById("asistente-uso-filtros");
  const selectPeriodo = document.getElementById("asistente-uso-periodo");
  const reintentar = document.getElementById("asistente-uso-reintentar");
  const formUsuarios = document.getElementById(
    "asistente-uso-usuarios-filtros",
  );
  const botonAnterior = document.getElementById(
    "asistente-uso-usuarios-anterior",
  );
  const botonSiguiente = document.getElementById(
    "asistente-uso-usuarios-siguiente",
  );
  const formPresupuesto = document.getElementById(
    "asistente-uso-presupuesto-form",
  );
  const botonAnadirPrecio = document.getElementById(
    "asistente-uso-anadir-precio",
  );
  const contenedorPrecios = document.getElementById("asistente-uso-precios");
  const detallesExportacion = document.getElementById(
    "asistente-uso-exportacion",
  );
  const formExportar = document.getElementById("asistente-uso-exportar-form");
  const botonGenerarToken = document.getElementById(
    "asistente-uso-token-generar",
  );
  const botonRevocarToken = document.getElementById(
    "asistente-uso-token-revocar",
  );
  const botonCopiarToken = document.getElementById(
    "asistente-uso-token-copiar",
  );
  const botonOcultarToken = document.getElementById(
    "asistente-uso-token-ocultar",
  );

  if (formPresupuesto) formPresupuesto.dataset.pendiente = "0";
  const marcarPresupuestoPendienteUso = () => {
    if (formPresupuesto) formPresupuesto.dataset.pendiente = "1";
  };

  tarjetaUso.addEventListener("toggle", () => {
    if (tarjetaUso.open) {
      actualizarCurlUso();
      const detallesExportacionAbierto = document.getElementById(
        "asistente-uso-exportacion",
      );
      if (detallesExportacionAbierto && detallesExportacionAbierto.open) {
        limpiarTokenEnPantallaUso();
        ocultarErrorTokenUso();
        cargarEstadoTokenUso();
      }
      if (
        tarjetaUso.dataset.cargado !== "1" &&
        Number(tarjetaUso.dataset.cargandoCompleto || "0") === 0
      ) {
        cargarUsoCompleto();
      }
    } else {
      limpiarTokenEnPantallaUso();
      if (formPresupuesto && formPresupuesto.dataset.pendiente === "1") {
        formPresupuesto.dataset.pendiente = "0";
        tarjetaUso.dataset.cargado = "";
      }
    }
  });

  if (selectPeriodo) {
    selectPeriodo.addEventListener("change", () => {
      const personalizado = selectPeriodo.value === "personalizado";
      const desdeCampo = document.getElementById("asistente-uso-desde-campo");
      const hastaCampo = document.getElementById("asistente-uso-hasta-campo");
      if (desdeCampo) desdeCampo.hidden = !personalizado;
      if (hastaCampo) hastaCampo.hidden = !personalizado;
      const desdeInput = document.getElementById("asistente-uso-desde");
      const hastaInput = document.getElementById("asistente-uso-hasta");
      if (desdeInput) desdeInput.disabled = !personalizado;
      if (hastaInput) hastaInput.disabled = !personalizado;
      ocultarErrorFiltroUso();
      if (personalizado) {
        const rango = periodoConFechasUso() || calcularRangoUso("mes", "", "");
        if (desdeInput && !desdeInput.value) desdeInput.value = rango.desde;
        if (hastaInput && !hastaInput.value) hastaInput.value = rango.hasta;
        if (
          desdeInput &&
          hastaInput &&
          desdeInput.value &&
          hastaInput.value &&
          desdeInput.value > hastaInput.value
        ) {
          hastaInput.value = desdeInput.value;
        }
      }
    });
  }

  if (formFiltros) {
    formFiltros.addEventListener("submit", (evento) => {
      evento.preventDefault();
      const select = document.getElementById("asistente-uso-periodo");
      const periodo = select ? select.value : "mes";
      const desde = (
        document.getElementById("asistente-uso-desde")?.value || ""
      ).trim();
      const hasta = (
        document.getElementById("asistente-uso-hasta")?.value || ""
      ).trim();
      if (periodo === "personalizado") {
        if (!desde || !hasta) {
          mostrarErrorFiltroUso(
            window.tSeguro("plataforma.uso_error_filtro_fechas_falta"),
          );
          return;
        }
        if (
          !normalizarFechaUso(desde) ||
          !normalizarFechaUso(hasta) ||
          desde > hasta
        ) {
          mostrarErrorFiltroUso(
            window.tSeguro("plataforma.uso_error_filtro_fechas"),
          );
          return;
        }
      }
      ocultarErrorFiltroUso();
      const estado = {
        periodo,
        desde: periodo === "personalizado" ? desde : "",
        hasta: periodo === "personalizado" ? hasta : "",
      };
      aplicarPeriodoUso(estado);
      sincronizarUrlUso(estado);
      tarjetaUso.dataset.pagina = "1";
      tarjetaUso.dataset.cargado = "";
      actualizarCurlUso();
      cargarUsoCompleto({ forzar: true });
    });
  }

  if (reintentar) {
    reintentar.addEventListener("click", () => {
      if (tarjetaUso.open) cargarUsoCompleto({ forzar: true });
      else cargarResumenUso();
    });
  }

  if (formUsuarios) {
    formUsuarios.addEventListener("submit", (evento) => {
      evento.preventDefault();
      tarjetaUso.dataset.pagina = "1";
      cargarUsuariosUso({ reiniciarPagina: true });
    });
  }

  if (botonAnterior) {
    botonAnterior.addEventListener("click", () => {
      const pagina = Math.max(1, numeroUso(tarjetaUso.dataset.pagina) ?? 1);
      if (pagina <= 1) return;
      tarjetaUso.dataset.pagina = String(pagina - 1);
      cargarUsuariosUso();
    });
  }

  if (botonSiguiente) {
    botonSiguiente.addEventListener("click", () => {
      const pagina = Math.max(1, numeroUso(tarjetaUso.dataset.pagina) ?? 1);
      const paginas = Math.max(1, numeroUso(tarjetaUso.dataset.paginas) ?? 1);
      if (pagina >= paginas) return;
      tarjetaUso.dataset.pagina = String(pagina + 1);
      cargarUsuariosUso();
    });
  }
  const campoPaginaUsuarios = document.getElementById(
    "asistente-uso-usuarios-salto",
  );
  const botonIrUsuarios = document.getElementById("asistente-uso-usuarios-ir");
  const paginaActualUsuarios = () =>
    Math.max(1, numeroUso(tarjetaUso.dataset.pagina) ?? 1);
  const irAPaginaUsuarios = () => {
    if (!campoPaginaUsuarios) return;
    const texto = campoPaginaUsuarios.value.trim();
    if (!texto) {
      campoPaginaUsuarios.value = String(paginaActualUsuarios());
      return;
    }
    const bruto = Number(texto);
    if (!Number.isFinite(bruto) || !Number.isInteger(bruto) || bruto < 1) {
      campoPaginaUsuarios.value = String(paginaActualUsuarios());
      return;
    }
    const paginas = Math.max(1, numeroUso(tarjetaUso.dataset.paginas) ?? 1);
    const destino = Math.min(bruto, paginas);
    campoPaginaUsuarios.value = String(destino);
    const actual = paginaActualUsuarios();
    if (destino === actual) return;
    tarjetaUso.dataset.pagina = String(destino);
    cargarUsuariosUso();
  };
  if (botonIrUsuarios) {
    botonIrUsuarios.addEventListener("click", irAPaginaUsuarios);
  }
  if (campoPaginaUsuarios) {
    campoPaginaUsuarios.addEventListener("keydown", (evento) => {
      if (evento.key !== "Enter") return;
      evento.preventDefault();
      irAPaginaUsuarios();
    });
  }

  tarjetaUso.addEventListener("click", (evento) => {
    const origen = evento.target instanceof Element ? evento.target : null;
    const boton = origen ? origen.closest("button[data-ajustar-uso]") : null;
    if (!boton || boton.disabled) return;
    abrirDialogoLimitesUso(boton);
  });

  if (dialogoLimites) {
    dialogoLimites.addEventListener("close", () => {
      dialogoLimites.removeAttribute("aria-describedby");
      const username = dialogoLimites.dataset.username || "";
      if (abridorLimitesUso && document.contains(abridorLimitesUso)) {
        abridorLimitesUso.focus();
        abridorLimitesUso = null;
        return;
      }
      const boton = buscarBotonAjusteUso(username);
      if (boton) {
        boton.focus();
      } else {
        const respaldo = document.querySelector(
          "#asistente-uso-usuarios-filtros button[type=submit]",
        );
        if (respaldo) respaldo.focus();
      }
      abridorLimitesUso = null;
    });
    const cerrarX = document.getElementById("asistente-uso-limites-cerrar-x");
    if (cerrarX) cerrarX.addEventListener("click", cerrarDialogoLimitesUso);
    const cancelar = document.getElementById("asistente-uso-limites-cancelar");
    if (cancelar) cancelar.addEventListener("click", cerrarDialogoLimitesUso);
    const formLimites = document.getElementById("asistente-uso-limites-form");
    if (formLimites) {
      formLimites.addEventListener("submit", (evento) =>
        guardarLimitesUso(evento, false),
      );
    }
    const botonQuitar = document.getElementById("asistente-uso-limites-quitar");
    if (botonQuitar) {
      botonQuitar.addEventListener("click", (evento) =>
        guardarLimitesUso(evento, true),
      );
    }
    [
      "asistente-uso-limites-allowance",
      "asistente-uso-limites-delay",
      "asistente-uso-limites-penalizacion",
    ].forEach((id) => {
      const campo = document.getElementById(id);
      if (campo) campo.addEventListener("input", actualizarPreviaLimitesUso);
    });
  }

  if (formPresupuesto) {
    formPresupuesto.addEventListener("submit", guardarPresupuestoUso);
    formPresupuesto.addEventListener("input", marcarPresupuestoPendienteUso);
    formPresupuesto.addEventListener("change", marcarPresupuestoPendienteUso);
  }
  if (botonAnadirPrecio) {
    botonAnadirPrecio.addEventListener("click", () => {
      marcarPresupuestoPendienteUso();
      anadirFilaPrecioUso(null, false);
      const filas = document.querySelectorAll(
        "#asistente-uso-precios .uso-precio-fila",
      );
      const ultima = filas[filas.length - 1];
      const modelo = ultima
        ? ultima.querySelector('[data-campo="modelo"]')
        : null;
      if (modelo) modelo.focus();
    });
  }
  if (contenedorPrecios) {
    contenedorPrecios.addEventListener("click", (evento) => {
      const origen = evento.target instanceof Element ? evento.target : null;
      const boton = origen
        ? origen.closest("button[data-quitar-precio]")
        : null;
      if (!boton) return;
      const fila = boton.closest(".uso-precio-fila");
      if (fila) {
        fila.remove();
        marcarPresupuestoPendienteUso();
      }
    });
  }

  if (detallesExportacion) {
    detallesExportacion.addEventListener("toggle", () => {
      if (detallesExportacion.open) {
        actualizarCurlUso();
        limpiarTokenEnPantallaUso();
        ocultarErrorTokenUso();
        cargarEstadoTokenUso();
      } else {
        limpiarTokenEnPantallaUso();
      }
    });
  }
  if (formExportar) {
    formExportar.addEventListener("submit", descargarExportacionUso);
    formExportar.addEventListener("input", actualizarCurlUso);
    formExportar.addEventListener("change", actualizarCurlUso);
  }
  if (botonGenerarToken) {
    botonGenerarToken.addEventListener("click", generarTokenUso);
  }
  if (botonRevocarToken) {
    botonRevocarToken.addEventListener("click", revocarTokenUso);
  }
  if (botonCopiarToken) {
    botonCopiarToken.addEventListener("click", copiarTokenUso);
  }
  if (botonOcultarToken) {
    botonOcultarToken.addEventListener("click", () => {
      limpiarTokenEnPantallaUso();
      const generar = document.getElementById("asistente-uso-token-generar");
      if (generar) generar.focus();
    });
  }

  window.addEventListener("pagehide", limpiarTokenEnPantallaUso);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") limpiarTokenEnPantallaUso();
  });
  window.addEventListener("hashchange", () => {
    if (location.hash !== "#asistente-uso") return;
    if (!tarjetaUso.open) tarjetaUso.open = true;
    if (tarjetaUso.dataset.cargado !== "1") cargarUsoCompleto();
  });
}

if (tarjetaUso) {
  aplicarPeriodoUso(leerEstadoUrlUso());
  enlazarEventosUso();
  actualizarCurlUso();
  if (location.hash === "#asistente-uso") tarjetaUso.open = true;
  if (tarjetaUso.open) cargarUsoCompleto();
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { indicesEjeSerieUso };
}
