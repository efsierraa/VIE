if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/static/sw.js").catch(() => {});
  });
}

// Respaldo mínimo solo si texto.js no pudo cargarse; el helper seguro vive en
// texto.js y los scripts de página usan este global.
if (typeof window.recortarTexto !== "function") {
  // Respaldo mínimo: slice normaliza el límite; el recorte seguro vive en texto.js.
  window.recortarTexto = function recortarTextoRespaldo(valor, maximo) {
    if (typeof valor !== "string") return "";
    return valor.slice(0, Math.max(0, maximo));
  };
}

// Escapa texto antes de insertarlo en innerHTML. Lo usan todas las páginas
// (base.html carga app.js antes que los scripts de cada página).
const MAPA_ESC = Object.freeze({
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
});

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => MAPA_ESC[c]);
}

// Valida y normaliza un correo opcional de formulario; devuelve "" si está
// vacío, el valor recortado si es válido o null tras avisar y enfocar el campo.
function validarEmailOpcional(input) {
  if (!input) return "";
  const valor = input.value.trim();
  input.value = valor;
  if (valor && input.type === "email" && input.validity.typeMismatch) {
    alert(window.tSeguro("error.email_invalido"));
    input.focus();
    return null;
  }
  return valor;
}

// Un proxy, una sesión vencida o una respuesta HTML pueden romper r.json():
// el llamador recibe {} y muestra su error en lugar de dejar una promesa rechazada.
async function leerJson(r) {
  try {
    return await r.json();
  } catch {
    return {};
  }
}

// Código estable que el backend envía en X-Vie-Error cuando otra sesión
// reemplazó a la de este navegador. Const de módulo compartida por los scripts
// clásicos cargados después de app.js.
const CODIGO_SESION_REEMPLAZADA = "sesion_reemplazada";
Object.defineProperty(window, "CODIGO_SESION_REEMPLAZADA", {
  value: CODIGO_SESION_REEMPLAZADA,
  writable: false,
  configurable: false,
});

function detalleServidor(datos) {
  return datos && typeof datos.detail === "string" ? datos.detail.trim() : "";
}

// Mensaje de un 401 de sesión: solo toma el detalle traducido del servidor
// cuando X-Vie-Error marca la sesión reemplazada; si falta, usa la clave del
// catálogo. Cualquier otro 401 conserva la clave de respaldo de la pantalla.
function mensajeSesionReemplazada(respuesta, datos, claveRespaldo) {
  const codigo =
    respuesta && respuesta.headers
      ? respuesta.headers.get("X-Vie-Error") || ""
      : "";
  if (
    respuesta &&
    respuesta.status === 401 &&
    codigo === CODIGO_SESION_REEMPLAZADA
  ) {
    return (
      detalleServidor(datos) || window.tSeguro("error.api.sesion_reemplazada")
    );
  }
  return window.tSeguro(claveRespaldo);
}
window.mensajeSesionReemplazada = mensajeSesionReemplazada;
window.detalleServidor = detalleServidor;

// Misma frase cuando falla la red, para que el copy no se separe entre páginas.
const AVISO_SIN_CONEXION = window.tSeguro("app.sin_conexion");
const ZONA_HORARIA_RESPALDO = "America/Bogota";

// El servidor sirve el perfil del país del conjunto en data-perfil-pais
// (base.html). Estas funciones son el único lector/fallback de textos de
// perfil en el cliente; identificacion.js mantiene su propia normalización
// para el campo de documento. El perfil es estático por página: se cachea
// por valor crudo del atributo y se invalida si cambia.
let perfilPaginaCache = undefined;
let perfilPaginaCacheCrudo = null;
let perfilPaginaCacheRaiz = null;
let perfilPaginaRaiz = null;

function perfilDePagina() {
  if (typeof document === "undefined") return null;
  if (!perfilPaginaRaiz || !perfilPaginaRaiz.isConnected) {
    perfilPaginaRaiz = document.querySelector("[data-perfil-pais]");
  }
  const raiz = perfilPaginaRaiz;
  if (!raiz) return null;
  const crudo = raiz.dataset ? raiz.dataset.perfilPais : "";
  if (
    perfilPaginaCache !== undefined &&
    perfilPaginaCacheRaiz === raiz &&
    perfilPaginaCacheCrudo === crudo
  ) {
    return perfilPaginaCache;
  }
  let perfil = null;
  if (crudo) {
    try {
      perfil = JSON.parse(crudo);
    } catch (err) {
      console.warn(
        "perfil de país inválido; se usa el respaldo de página:",
        err,
      );
      perfil = null;
    }
  }
  perfilPaginaCache = perfil;
  perfilPaginaCacheRaiz = raiz;
  perfilPaginaCacheCrudo = crudo;
  return perfil;
}

// Respaldo documentado solo para páginas sin data-perfil-pais o con JSON
// inválido (las vistas con usuario sirven el atributo desde base.html). Usa
// texto genérico de documento, sin afirmar reglas específicas de un país.
const TEXTOS_PERFIL_RESPALDO = {
  texto_reclamo_documento: window.tSeguro("js.perfil.texto_reclamo_documento"),
  texto_cotejo_nombre: window.tSeguro("js.perfil.texto_cotejo_nombre"),
  texto_cotejo_nombre_apellidos: window.tSeguro(
    "js.perfil.texto_cotejo_nombre_apellidos",
  ),
};

const CAMPOS_PERFIL_AVISADOS = new Set();

function textoPerfilDePagina(campo) {
  const perfil = perfilDePagina();
  if (perfil && perfil[campo]) return perfil[campo];
  const respaldo = TEXTOS_PERFIL_RESPALDO[campo] || "";
  if (!respaldo && !CAMPOS_PERFIL_AVISADOS.has(campo)) {
    CAMPOS_PERFIL_AVISADOS.add(campo);
    console.warn("perfil sin texto para " + campo);
  }
  return respaldo;
}

let zonaHorariaCache = undefined;
let zonaHorariaCachePerfil = null;
let zonaHorariaCacheCrudo = null;

function zonaHorariaDePagina() {
  const perfil = perfilDePagina();
  const crudoZona =
    perfil && perfil.zona_horaria ? String(perfil.zona_horaria) : "";
  if (
    zonaHorariaCache !== undefined &&
    zonaHorariaCachePerfil === perfil &&
    zonaHorariaCacheCrudo === crudoZona
  ) {
    return zonaHorariaCache;
  }
  const candidata = (perfil && perfil.zona_horaria) || "";
  // Respaldo explícito al país por defecto del servidor (CO). Las vistas con
  // perfil siempre traen zona_horaria; si falta o es inválida, se avisa.
  let valida = ZONA_HORARIA_RESPALDO;
  if (!candidata) {
    console.warn("perfil sin zona_horaria; se usa " + ZONA_HORARIA_RESPALDO);
  } else {
    try {
      if (
        typeof Intl === "undefined" ||
        typeof Intl.DateTimeFormat !== "function"
      ) {
        throw new Error("Intl no disponible");
      }
      const formato = new Intl.DateTimeFormat(undefined, {
        timeZone: candidata,
      });
      if (!formato.resolvedOptions || !formato.resolvedOptions().timeZone) {
        throw new Error("zona sin resolver");
      }
      valida = candidata;
    } catch (err) {
      console.warn(
        "zona horaria de perfil no válida; se usa " +
          ZONA_HORARIA_RESPALDO +
          ":",
        candidata,
      );
    }
  }
  zonaHorariaCache = valida;
  zonaHorariaCachePerfil = perfil;
  zonaHorariaCacheCrudo = crudoZona;
  return valida;
}

function etiquetaTipoDePagina(tipo) {
  const generico = window.tSeguro("doc.documento_generico");
  const perfil = perfilDePagina();
  let clave = String(tipo || "").toUpperCase();
  if (!clave)
    clave = String((perfil && perfil.tipo_defecto) || "").toUpperCase();
  if (!clave) return generico;
  const etiquetasRaw = perfil && perfil.etiquetas_tipo;
  const etiquetas =
    etiquetasRaw &&
    typeof etiquetasRaw === "object" &&
    !Array.isArray(etiquetasRaw)
      ? etiquetasRaw
      : {};
  const claveEtiqueta = Object.keys(etiquetas).find(
    (item) => String(item).toUpperCase() === clave,
  );
  if (claveEtiqueta) {
    const valor = etiquetas[claveEtiqueta];
    if (typeof valor === "string" && valor) return valor;
  }
  const tipos = perfil && Array.isArray(perfil.tipos) ? perfil.tipos : [];
  const info = tipos.find(
    (item) => String((item && item.valor) || "").toUpperCase() === clave,
  );
  if (info) {
    const etiqueta = info.etiqueta_corta || info.etiqueta;
    if (typeof etiqueta === "string" && etiqueta) return etiqueta;
  }
  if (/^[A-Z0-9_]{1,8}$/.test(clave)) {
    const claveDoc = "doc.etiqueta." + clave;
    const etiquetaDoc = window.tSeguro(claveDoc);
    if (
      typeof etiquetaDoc === "string" &&
      etiquetaDoc &&
      etiquetaDoc !== claveDoc
    ) {
      return etiquetaDoc;
    }
  }
  return typeof generico === "string" &&
    generico &&
    generico !== "doc.documento_generico"
    ? generico
    : "";
}

const CLAVES_METODO_RESPALDO = {
  manual: "doc.metodo.manual",
  pdf417: "doc.metodo.pdf417",
  qr: "doc.metodo.qr",
  mrz: "doc.metodo.mrz",
  foto: "doc.metodo.foto",
};

function etiquetaMetodoDePagina(metodo) {
  const clave = String(metodo || "")
    .trim()
    .toLowerCase();
  if (!clave) return window.tSeguro(CLAVES_METODO_RESPALDO.manual);
  if (
    window.Identificacion &&
    typeof window.Identificacion.etiquetaMetodo === "function"
  ) {
    return window.Identificacion.etiquetaMetodo(clave);
  }
  const claveCatalogo = CLAVES_METODO_RESPALDO[clave];
  return window.tSeguro(claveCatalogo || "doc.metodo.no_reconocido");
}

function tipoPorDefectoDocumento() {
  const perfil = perfilDePagina();
  if (perfil) {
    const tipos = Array.isArray(perfil.tipos) ? perfil.tipos : [];
    const tipo = String(
      perfil.tipo_defecto || (tipos[0] && tipos[0].valor) || "",
    ).toUpperCase();
    if (tipo) return tipo;
  }
  if (
    window.Identificacion &&
    typeof window.Identificacion.tipoPorDefecto === "function"
  ) {
    const tipo = window.Identificacion.tipoPorDefecto();
    if (tipo) return tipo;
  }
  return "";
}

function campoTipoEdicion(form) {
  const contenedor =
    form && form.querySelector
      ? form.querySelector("[data-identificacion]")
      : null;
  return (
    (form && form.querySelector
      ? form.querySelector("[data-id-tipo], select[name=id_tipo]")
      : null) ||
    (contenedor && contenedor.querySelector
      ? contenedor.querySelector("select")
      : null)
  );
}

function aplicarTipoEdicion(form, tipoOriginal) {
  const select = campoTipoEdicion(form);
  const tipo = String(
    tipoOriginal ||
      (select &&
        select.options &&
        select.options[0] &&
        select.options[0].value) ||
      tipoPorDefectoDocumento() ||
      "",
  ).toUpperCase();
  if (select && tipo) {
    Array.from(select.options).forEach((opcion) => {
      if (opcion.dataset.historicoEdicion !== "1") return;
      if (opcion.value !== tipo) {
        opcion.remove();
        return;
      }
      delete opcion.dataset.historicoEdicion;
      delete opcion.dataset.historico;
    });
    const existe = Array.from(select.options).some(
      (opcion) => opcion.value === tipo,
    );
    if (existe) {
      select.value = tipo;
    } else {
      const opcion = document.createElement("option");
      opcion.value = tipo;
      opcion.textContent = window.tSeguro("doc.documento_generico");
      opcion.dataset.historico = "1";
      opcion.dataset.historicoEdicion = "1";
      select.append(opcion);
      select.value = tipo;
    }
  }
  return tipo;
}

function campoNumeroEdicion(form) {
  if (!form || !form.querySelector) return null;
  const contenedor = form.querySelector("[data-identificacion]");
  const numeroId =
    contenedor && contenedor.dataset ? contenedor.dataset.numeroId : "";
  const porId =
    numeroId && form.ownerDocument
      ? (() => {
          const candidato = form.ownerDocument.getElementById(numeroId);
          return candidato &&
            typeof form.contains === "function" &&
            form.contains(candidato)
            ? candidato
            : null;
        })()
      : null;
  return (
    form.querySelector("[data-id-numero], input[name=id_number]") ||
    porId ||
    form.querySelector("#edit-v-id")
  );
}

// Lectura del documento en formularios de edición. Si identificacion.js no
// está disponible, usa el tipo original guardado en el dataset del formulario
// (o el select montado) para no enviar un id_tipo vacío.
function documentoEdicionVisita(form) {
  if (
    window.Identificacion &&
    typeof window.Identificacion.leer === "function"
  ) {
    const doc = window.Identificacion.leer(form);
    if (!doc || typeof doc !== "object") {
      return {
        numero: "",
        tipo: "",
        metodo: "",
        firma: "",
        sinDocumento: true,
      };
    }
    const tieneDatos = Boolean(
      doc.numero ||
      doc.metodo ||
      doc.firma ||
      doc.contenido ||
      doc.foto ||
      doc.evidenciaPrevia,
    );
    return tieneDatos
      ? { ...doc, sinDocumento: false }
      : {
          numero: "",
          tipo: "",
          metodo: "",
          firma: "",
          sinDocumento: true,
        };
  }
  // Estos selectores deben mantenerse alineados con `campo_identificacion`
  // y con los campos que monta `identificacion.js` en los formularios de edición.
  const input = campoNumeroEdicion(form);
  const select = campoTipoEdicion(form);
  const metodoInput =
    form && form.querySelector
      ? form.querySelector("[data-id-metodo], input[name=id_metodo]")
      : null;
  const firmaInput =
    form && form.querySelector
      ? form.querySelector("[data-id-firma], input[name=id_firma]")
      : null;
  const contenedor =
    form && form.querySelector
      ? form.querySelector("[data-identificacion]")
      : null;
  const oculto = Boolean(
    contenedor &&
    (contenedor.hidden ||
      (contenedor.classList && contenedor.classList.contains("hidden")) ||
      (contenedor.closest && contenedor.closest("[hidden]"))),
  );
  const hayNumero = Boolean(
    input && input.type !== "hidden" && !input.disabled && !input.readOnly,
  );
  if (!contenedor || oculto || !hayNumero) {
    // Sin el campo visible del número no hay documento editable que leer;
    // editar otros datos no debe pisar la evidencia guardada con vacíos.
    if (contenedor && !oculto && !hayNumero) {
      console.warn("contenedor de identificación sin campo de número visible");
    }
    return { numero: "", tipo: "", metodo: "", firma: "", sinDocumento: true };
  }
  const numero = input ? input.value.trim() : "";
  const metodo = metodoInput ? metodoInput.value : "";
  const firma = firmaInput ? firmaInput.value : "";
  if (!numero || (!metodo && !firma)) {
    return { numero: "", tipo: "", metodo: "", firma: "", sinDocumento: true };
  }
  const tipo = String(
    (form && form.dataset && form.dataset.tipoOriginal) ||
      (select && select.value) ||
      tipoPorDefectoDocumento() ||
      "",
  ).toUpperCase();
  return {
    numero,
    tipo,
    metodo,
    firma,
    sinDocumento: false,
  };
}

// Texto plano para diálogos nativos: sin controles, una sola línea.
function textoDialogo(texto) {
  return (
    String(texto ?? "")
      // eslint-disable-next-line no-control-regex -- sustituye controles por espacio
      .replace(/[\u0000-\u001f\u007f]+/g, " ")
      .replace(/\s+/g, " ")
      .trim()
  );
}

// Contexto breve para los confirm de disputas: una línea, sin controles ni
// saltos. Solo se muestra con textContent/confirm, nunca se inserta como HTML;
// el atributo de origen lo escapa Jinja con el autoescape de HTML.
function normalizarContextoConfirmacion(texto) {
  const limpio = textoDialogo(texto);
  if (!limpio) return "";
  if (limpio.length <= 300) return "\n\n" + limpio;
  const recorte = window.recortarTexto(limpio, 299);
  const espacio = recorte.lastIndexOf(" ");
  return "\n\n" + (espacio > 80 ? recorte.slice(0, espacio) : recorte) + "…";
}

// Normaliza un valor booleano de configuración; ausente o vacío usa el default.
function booleanoConfig(valor, porDefecto = true) {
  if (valor === undefined || valor === null || String(valor).trim() === "")
    return porDefecto;
  const texto = String(valor).trim().toLowerCase();
  if (texto === "false" || texto === "0" || texto === "no" || texto === "off")
    return false;
  if (
    texto === "true" ||
    texto === "1" ||
    texto === "si" ||
    texto === "sí" ||
    texto === "on"
  )
    return true;
  console.warn("configuracion_conjunto_booleano_desconocido", valor);
  return porDefecto;
}

// Configuración de residencia del conjunto, expuesta en <body data-...>.
// base.html publica los tres atributos y app.js se carga al final del body;
// si un documento no viene de base.html, se conserva el comportamiento
// histórico (torre activa) de forma explícita. El dataset no cambia durante la
// vida de la página: se cachea para no releerlo ni convertirlo en cada render.
let configuracionCache = null;

function configuracionConjunto() {
  if (configuracionCache) return configuracionCache;
  if (!document.body) {
    return {
      usaTorre: true,
      etiquetaTorre: window.tSeguro("comun.torre"),
      etiquetaApartamento: window.tSeguro("comun.apartamento"),
      usaFormatoCompacto: true,
      maxLargoEtiqueta: 40,
    };
  }
  const datos = document.body.dataset || {};
  const etiquetaTorre =
    String(datos.etiquetaTorre || window.tSeguro("comun.torre")).trim() ||
    window.tSeguro("comun.torre");
  const etiquetaApartamento =
    String(
      datos.etiquetaApartamento || window.tSeguro("comun.apartamento"),
    ).trim() || window.tSeguro("comun.apartamento");
  configuracionCache = {
    usaTorre: booleanoConfig(datos.usaTorre, true),
    etiquetaTorre,
    etiquetaApartamento,
    usaFormatoCompacto: booleanoConfig(
      datos.formatoCompacto,
      etiquetaTorre.toLowerCase() === "torre",
    ),
    maxLargoEtiqueta: Number(datos.maxLargoEtiqueta) || 40,
  };
  return configuracionCache;
}

// Texto del destino para mensajes, tarjetas y resultados. Con `conEtiquetas`
// incluye las etiquetas configuradas; sin ellas usa el formato compacto de las
// tablas (por ejemplo T4 · 1005 con los valores por defecto). Si el registro
// conserva una torre, se muestra aunque el conjunto ya no la capture.
function textoDestino(tower, apartment, opciones = {}) {
  const cfg = configuracionConjunto();
  const torre = String(tower ?? "").trim();
  const apartamento = String(apartment ?? "").trim();
  const conEtiquetas = Boolean(opciones.conEtiquetas);
  const partes = [];
  if (torre) {
    if (conEtiquetas || !cfg.usaFormatoCompacto)
      partes.push(cfg.etiquetaTorre + " " + torre);
    else partes.push("T" + torre);
  }
  if (apartamento) {
    if (conEtiquetas) partes.push(cfg.etiquetaApartamento + " " + apartamento);
    else partes.push(apartamento);
  }
  return partes.join(" · ");
}

// Frase de campos de ubicación con las etiquetas configuradas.
function camposUbicacion(cfg = configuracionConjunto(), minusculas = false) {
  const adaptar = (texto) =>
    minusculas ? String(texto).toLowerCase() : String(texto);
  if (!cfg.usaTorre) return adaptar(cfg.etiquetaApartamento);
  return window.t("ubicacion.campos_con_torre", {
    torre: adaptar(cfg.etiquetaTorre),
    apartamento: adaptar(cfg.etiquetaApartamento),
  });
}

// Lee un campo aunque la plantilla lo haya omitido según la configuración.
function valorCampo(id) {
  const campo = document.getElementById(id);
  return campo ? campo.value : "";
}

// Asigna un valor solo si el campo está presente en la plantilla actual.
function asignarCampo(id, valor) {
  const campo = document.getElementById(id);
  if (campo) campo.value = valor ?? "";
}

// Agrega `tower` al payload solo cuando el conjunto usa torre y el campo existe
// en la plantilla. Se usa en altas y ediciones porque la UI no muestra el campo
// cuando está desactivado; el backend conserva el dato histórico si existe.
function conTorreConfigurada(datos, campoId) {
  const resultado = { ...datos };
  const campo = document.getElementById(campoId);
  const usaTorre = configuracionConjunto().usaTorre;
  if (usaTorre && campo) resultado.tower = campo.value;
  else if (usaTorre && !campo) {
    console.warn("campo_torre_no_encontrado", campoId);
  }
  return resultado;
}

// Campos de documento que viajan en un PATCH de visita; sin contenido si no se
// escaneó un código nuevo (el backend conserva la evidencia anterior).
function datosDocumentoVisita(doc) {
  if (!doc || doc.sinDocumento) return {};
  const datos = {
    id_number: doc.numero,
    id_tipo: doc.tipo,
    id_metodo: doc.metodo,
    id_firma: doc.firma,
  };
  if (doc.contenido) datos.id_contenido = doc.contenido;
  if (doc.foto) datos.id_foto_b64 = doc.foto;
  return datos;
}

// Fecha y hora local de un instante UTC que llega como ISO sin zona.
function formatearFechaHora(iso) {
  if (!iso) return "";
  const texto = String(iso).trim().replace(" ", "T");
  const fecha = new Date(
    /[zZ]|[+-]\d\d:?\d\d$/.test(texto) ? texto : texto + "Z",
  );
  if (Number.isNaN(fecha.getTime())) return "";
  try {
    const zona = zonaHorariaDePagina();
    const locale =
      typeof window.localeDeIdioma === "function"
        ? window.localeDeIdioma()
        : "es-CO";
    const opciones = {
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
      timeZone: zona,
    };
    try {
      return new Intl.DateTimeFormat(locale, opciones).format(fecha);
    } catch (err) {
      try {
        return new Intl.DateTimeFormat(locale, {
          ...opciones,
          timeZone: ZONA_HORARIA_RESPALDO,
        }).format(fecha);
      } catch (errRespaldo) {
        return window.tSeguro("app.fecha_utc_respaldo", {
          fecha: fecha.toISOString().slice(0, 16).replace("T", " "),
        });
      }
    }
  } catch (err) {
    return window.tSeguro("app.fecha_utc_respaldo", {
      fecha: fecha.toISOString().slice(0, 16).replace("T", " "),
    });
  }
}

// Fecha segura para el texto del pase: usa el mismo formateo localizado que la
// página y nunca lanza con un valor ausente o inválido.
function formatearFechaHoraPase(iso) {
  if (!iso) return "";
  try {
    return formatearFechaHora(iso) || "";
  } catch (err) {
    console.warn("fecha de vigencia inválida para el pase:", iso, err);
    return "";
  }
}

// --- Rol de visitante: «Otro» muestra un campo de texto obligatorio ---
function sincronizarRolVisitante(select, campoOtro) {
  if (!select || !campoOtro) return;
  const input = campoOtro.querySelector("input");
  const esOtro = select.value === "otro";
  campoOtro.classList.toggle("hidden", !esOtro);
  if (!input) return;
  input.disabled = !esOtro;
  input.required = esOtro;
  if (!esOtro) input.value = "";
}

function configurarRolVisitante(select, campoOtro) {
  if (!select || !campoOtro) return;
  select.addEventListener("change", () =>
    sincronizarRolVisitante(select, campoOtro),
  );
  sincronizarRolVisitante(select, campoOtro);
}

document.querySelectorAll("[data-rol-otro-campo]").forEach((select) => {
  configurarRolVisitante(
    select,
    document.getElementById(select.dataset.rolOtroCampo),
  );
});

// Los scripts de cada pantalla comprueban estas funciones en window.
window.zonaHorariaDePagina = zonaHorariaDePagina;
window.textoPerfilDePagina = textoPerfilDePagina;
window.etiquetaTipoDePagina = etiquetaTipoDePagina;
window.etiquetaMetodoDePagina = etiquetaMetodoDePagina;
window.tipoPorDefectoDocumento = tipoPorDefectoDocumento;
window.campoNumeroEdicion = campoNumeroEdicion;
window.aplicarTipoEdicion = aplicarTipoEdicion;
window.documentoEdicionVisita = documentoEdicionVisita;

// --- Llevar al resultado después de una acción ---
// Un solo lugar mueve la vista y el foco. Tras una recarga, la página guarda
// un selector con recordarDestino() y aquí se consume en load, cuando el
// navegador ya no puede devolver la vista al punto anterior.
const CLAVE_DESTINO = "vie_destino";
const CLAVE_DESTINO_RESPALDO = "vie_destino_respaldo";
const CLAVE_AVISO = "vie_aviso";

// Un elemento por referencia o por selector; null si no existe
function resolverElemento(destino) {
  if (!destino) return null;
  if (typeof destino !== "string")
    return destino instanceof HTMLElement ? destino : null;
  try {
    return document.querySelector(destino);
  } catch (error) {
    return null; // un selector inválido no rompe la inicialización
  }
}

// Escapa un valor para un selector CSS entre comillas dobles. Los valores que
// usan las páginas (usuario y uuid) ya vienen validados; se escapan igual.
function selectorAtributo(atributo, valor) {
  if (typeof CSS !== "undefined" && typeof CSS.escape === "function") {
    return "[" + atributo + '="' + CSS.escape(String(valor)) + '"]';
  }
  const escapado = String(valor).replace(/\\/g, "\\\\").replace(/"/g, '\\"');
  return "[" + atributo + '="' + escapado + '"]';
}

// Misma fila de cuenta en administración y plataforma.
function selectorFilaUsuario(username) {
  return username ? "tr" + selectorAtributo("data-usuario", username) : null;
}

// Enfoca el resultado. Un contenedor recibe tabindex=-1 mientras dura la guía;
// el atributo se retira al perder el foco o si el foco no llegó a entrar.
function enfocarResultado(el) {
  if (!el || typeof el.focus !== "function" || el === document.activeElement)
    return;
  let quitarTabindex = null;
  if (
    typeof el.matches === "function" &&
    !el.matches("button, input, select, textarea, a[href], [tabindex]")
  ) {
    const previo = el.getAttribute("tabindex");
    el.tabIndex = -1;
    const alPerderFoco = () => {
      if (quitarTabindex) quitarTabindex();
    };
    el.addEventListener("blur", alPerderFoco, { once: true });
    quitarTabindex = () => {
      el.removeEventListener("blur", alPerderFoco);
      if (previo === null) el.removeAttribute("tabindex");
      else el.setAttribute("tabindex", previo);
      quitarTabindex = null;
    };
  }
  try {
    el.focus({ preventScroll: true });
  } catch (error) {
    // Si el foco falla, no dejar el tabindex colgando.
  }
  if (quitarTabindex && !el.contains(document.activeElement)) quitarTabindex();
}

function prefiereMovimientoReducido() {
  try {
    return (
      typeof window.matchMedia === "function" &&
      Boolean(window.matchMedia("(prefers-reduced-motion: reduce)").matches)
    );
  } catch (error) {
    return false;
  }
}

// Desplaza el resultado a la vista y, si toca, lo enfoca. Un <details> cerrado
// escondería el destino: se abre el propio y sus ancestros antes de desplazar.
function irAlResultado(destino, { enfocar = true } = {}) {
  const el = resolverElemento(destino);
  if (!el) return null;
  if (el.tagName === "DETAILS") el.open = true;
  for (let padre = el.parentElement; padre; padre = padre.parentElement) {
    if (padre.tagName === "DETAILS") padre.open = true;
  }
  const sinMovimiento = prefiereMovimientoReducido();
  if (typeof el.scrollIntoView === "function") {
    el.scrollIntoView({
      behavior: sinMovimiento ? "auto" : "smooth",
      block: "center",
    });
  }
  if (enfocar) enfocarResultado(el);
  return el;
}

function pintarAviso(id, texto, clase) {
  const aviso = document.getElementById(id);
  if (!aviso) return null;
  aviso.classList.remove("ok", "error");
  aviso.classList.add(clase);
  aviso.hidden = false;
  aviso.textContent = texto;
  return aviso;
}

// Muestra una confirmación en la página y lleva al aviso.
function avisarEnPagina(id, texto) {
  const aviso = pintarAviso(id, texto, "ok");
  return aviso ? irAlResultado(aviso) : null;
}

// Muestra un error en el aviso de la página sin mover la vista ni el foco.
function mostrarErrorEnPagina(id, texto) {
  return pintarAviso(id, texto, "error");
}

// Contrato: oculta y limpia el aviso antes de una nueva acción; devuelve el nodo.
function ocultarAviso(id) {
  const aviso = document.getElementById(id);
  if (!aviso) return null;
  aviso.hidden = true;
  aviso.textContent = "";
  return aviso;
}

// Un aviso que debe verse después de una recarga viaja igual que el destino.
// El texto es plano: quien lo consuma debe pintarlo con textContent.
function recordarAviso(texto) {
  if (!texto) return false;
  try {
    sessionStorage.setItem(CLAVE_AVISO, String(texto));
  } catch (error) {
    return false;
  }
  return true;
}

function consumirAviso() {
  try {
    const texto = sessionStorage.getItem(CLAVE_AVISO);
    if (texto) sessionStorage.removeItem(CLAVE_AVISO);
    return texto;
  } catch (error) {
    return null;
  }
}

// Guarda el destino de la próxima carga y desactiva la restauración automática
// del scroll, que es justo la que competía con la caja de la invitación.
// `respaldo` se usa si el selector principal no existe tras la recarga.
function recordarDestino(destino, respaldo = null) {
  if (typeof destino !== "string" || !destino) return false;
  try {
    sessionStorage.setItem(CLAVE_DESTINO, destino);
    if (typeof respaldo === "string" && respaldo)
      sessionStorage.setItem(CLAVE_DESTINO_RESPALDO, respaldo);
    else sessionStorage.removeItem(CLAVE_DESTINO_RESPALDO);
  } catch (error) {
    return false;
  }
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";
  return true;
}

// Lee y borra el destino pendiente: se consume una sola vez.
function consumirDestino() {
  try {
    const destino = sessionStorage.getItem(CLAVE_DESTINO);
    if (destino) sessionStorage.removeItem(CLAVE_DESTINO);
    return destino;
  } catch (error) {
    return null;
  }
}

function consumirRespaldoDestino() {
  try {
    const destino = sessionStorage.getItem(CLAVE_DESTINO_RESPALDO);
    if (destino) sessionStorage.removeItem(CLAVE_DESTINO_RESPALDO);
    return destino;
  } catch (error) {
    return null;
  }
}

let destinoProcesado = false;
function procesarDestinoPendiente() {
  if (destinoProcesado) return;
  destinoProcesado = true;
  const destino = consumirDestino();
  if (!destino) {
    consumirRespaldoDestino();
    // Un destino que no llegó a consumirse no debe dejar la entrada en manual.
    if (
      "scrollRestoration" in history &&
      history.scrollRestoration === "manual"
    ) {
      history.scrollRestoration = "auto";
    }
    return;
  }
  let elemento = null;
  try {
    elemento = irAlResultado(destino, { enfocar: false });
  } catch (error) {
    console.error("ir al destino:", error);
  }
  const respaldo = consumirRespaldoDestino();
  if (!elemento && respaldo) {
    try {
      elemento = irAlResultado(respaldo, { enfocar: false });
    } catch (error) {
      console.error("ir al destino de respaldo:", error);
    }
  }
  if (!elemento && "scrollRestoration" in history) {
    history.scrollRestoration = "auto";
  }
  if (elemento) {
    // La página que necesita un foco más preciso (p. ej. un botón dentro del
    // resultado) cancela el evento y mueve el foco por su cuenta.
    const evento = new CustomEvent("vie-destino-listo", {
      detail: { destino, elemento },
      cancelable: true,
    });
    document.dispatchEvent(evento);
    if (!evento.defaultPrevented) enfocarResultado(elemento);
  }
  // Se restaura cuando el destino ya está a la vista (o tras ~1 s si es más alto
  // que la pantalla). Hacerlo antes podía devolver la vista al punto anterior.
  let restaurado = false;
  let intentos = 0;
  let frame = null;
  const restaurarScroll = () => {
    if (restaurado) return;
    restaurado = true;
    if (frame) cancelAnimationFrame(frame);
    if ("scrollRestoration" in history) history.scrollRestoration = "auto";
  };
  // Respaldo por tiempo: si la pestaña está en segundo plano, rAF no corre.
  const respaldoTiempo = setTimeout(restaurarScroll, 1000);
  const esperarDestino = () => {
    if (restaurado) return;
    const caja = elemento ? elemento.getBoundingClientRect() : null;
    // Basta una intersección: un destino más alto que la pantalla nunca cabe entero.
    const visible = caja && caja.top < window.innerHeight && caja.bottom > 0;
    if (visible || !caja || ++intentos >= 60) {
      clearTimeout(respaldoTiempo);
      restaurarScroll();
      return;
    }
    frame = requestAnimationFrame(esperarDestino);
  };
  frame = requestAnimationFrame(esperarDestino);
}

if (document.readyState === "loading")
  window.addEventListener("load", procesarDestinoPendiente, { once: true });
else procesarDestinoPendiente();

// Menú flotante: el botón hamburguesa alterna el panel; se cierra al tocar fuera.
// Cerrar depende de app.js; porteria.js la invoca antes de abrir el diálogo de cámara.
function cerrarMenuFlotante(menu) {
  menu = menu || document.querySelector(".menu-flotante.abierto");
  if (!menu) return;
  const activo = document.activeElement;
  const panel = menu.querySelector(".menu-panel");
  const focoEnPanel = Boolean(panel && activo && panel.contains(activo));
  menu.classList.remove("abierto");
  const toggle = menu.querySelector("#menu-toggle");
  if (toggle) {
    toggle.setAttribute("aria-expanded", "false");
    if (focoEnPanel) toggle.focus();
  }
}

document.addEventListener("click", (e) => {
  const toggle =
    e.target instanceof Element ? e.target.closest("#menu-toggle") : null;
  if (toggle) {
    const menu = toggle.closest(".menu-flotante");
    if (!menu) return;
    if (menu.classList.contains("abierto")) {
      cerrarMenuFlotante(menu);
      return;
    }
    menu.classList.add("abierto");
    toggle.setAttribute("aria-expanded", "true");
    return;
  }
  const menu = document.querySelector(".menu-flotante");
  if (menu && !menu.contains(e.target)) cerrarMenuFlotante(menu);
});

// Cerrar tarjetas: botón ✕ (esquina superior derecha) y tecla Esc
function cerrarTarjeta(card) {
  if (!card) return;
  card.classList.add("desvaneciendo");
  setTimeout(() => {
    card.classList.add("hidden");
    card.classList.remove("desvaneciendo");
  }, 150);
}

document.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-cerrar]");
  if (!btn) return;
  if (btn.hasAttribute("data-recargar")) {
    location.reload();
    return;
  }
  cerrarTarjeta(document.getElementById(btn.dataset.cerrar));
});

document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  // Escape lo consume el diálogo abierto; las tarjetas del fondo no se tocan.
  if (document.querySelector("dialog[open]")) return;
  const menu = document.querySelector(".menu-flotante.abierto");
  if (menu) {
    cerrarMenuFlotante(menu);
    return;
  }
  document.querySelectorAll(".card:not(.hidden)").forEach((card) => {
    if (card.querySelector("[data-cerrar]")) cerrarTarjeta(card);
  });
});

// --- Visor único de imágenes ---
// Cualquier [data-ampliar-imagen] abre la foto en el diálogo de base.html.
// La URL sale del href (enlace con respaldo sin JS) o del <img> interior;
// el data URI nunca se copia a otro atributo.
const visorImagen = document.getElementById("visor-imagen");
const visorImagenImg = document.getElementById("visor-imagen-img");
const cerrarVisorImagen = visorImagen
  ? visorImagen.querySelector("[data-cerrar-imagen]")
  : null;
const zoomVisorImagen = visorImagen
  ? visorImagen.querySelector("#visor-imagen-zoom")
  : null;
const marcoVisorImagen = visorImagen
  ? visorImagen.querySelector(".visor-foto-marco")
  : null;
const ayudaVisorImagen = visorImagen
  ? visorImagen.querySelector("#visor-imagen-ayuda")
  : null;
const lienzoVisorImagen = visorImagen
  ? visorImagen.querySelector("#visor-imagen-lienzo")
  : null;
const VALOR_IMAGEN_ZOOM = "1";
let disparadorImagen = null;
let visorPermiteZoomImagen = false;

function fijarZoomVisor(activo) {
  if (!visorImagen || !marcoVisorImagen) return;
  visorImagen.classList.toggle("zoom", activo);
  marcoVisorImagen.classList.toggle("zoom", activo);
  if (lienzoVisorImagen) {
    lienzoVisorImagen.scrollLeft = 0;
    lienzoVisorImagen.scrollTop = 0;
    if (activo)
      lienzoVisorImagen.setAttribute("aria-describedby", "visor-imagen-ayuda");
    else lienzoVisorImagen.removeAttribute("aria-describedby");
  }
  if (ayudaVisorImagen) ayudaVisorImagen.hidden = !activo;
  if (!zoomVisorImagen) return;
  const etiqueta = activo
    ? traducirAviso("base.reducir_imagen")
    : traducirAviso("base.ampliar_imagen");
  zoomVisorImagen.textContent = activo ? "−" : "＋";
  zoomVisorImagen.setAttribute("aria-pressed", activo ? "true" : "false");
  zoomVisorImagen.setAttribute("aria-label", etiqueta);
  zoomVisorImagen.setAttribute("title", etiqueta);
}

function alternarZoomVisor() {
  if (!visorImagen || !visorImagen.open || !visorPermiteZoomImagen) return;
  fijarZoomVisor(!visorImagen.classList.contains("zoom"));
}

function desplazarVisorImagen(lienzo, tecla) {
  const paso = 60;
  const pagina = Math.max(lienzo.clientHeight * 0.8, paso);
  if (tecla === "ArrowRight") lienzo.scrollLeft += paso;
  else if (tecla === "ArrowLeft") lienzo.scrollLeft -= paso;
  else if (tecla === "ArrowDown") lienzo.scrollTop += paso;
  else if (tecla === "ArrowUp") lienzo.scrollTop -= paso;
  else if (tecla === "PageDown") lienzo.scrollTop += pagina;
  else if (tecla === "PageUp") lienzo.scrollTop -= pagina;
  else if (tecla === "Home") {
    lienzo.scrollLeft = 0;
    lienzo.scrollTop = 0;
  } else if (tecla === "End") {
    lienzo.scrollLeft = Math.max(lienzo.scrollWidth - lienzo.clientWidth, 0);
    lienzo.scrollTop = Math.max(lienzo.scrollHeight - lienzo.clientHeight, 0);
  } else {
    return false;
  }
  return true;
}

function urlDeImagen(disparador) {
  const href = disparador.getAttribute("href");
  if (href) return href;
  const img = disparador.querySelector("img");
  return img ? img.getAttribute("src") || "" : "";
}

if (visorImagen && visorImagenImg) {
  document.addEventListener("click", (e) => {
    const disparador =
      e.target instanceof Element
        ? e.target.closest("[data-ampliar-imagen]")
        : null;
    if (!disparador) return;
    const origen = urlDeImagen(disparador);
    if (!origen) return;
    e.preventDefault();
    disparadorImagen = disparador;
    visorPermiteZoomImagen =
      disparador.dataset.imagenZoom === VALOR_IMAGEN_ZOOM;
    visorImagen.classList.toggle("permite-zoom", visorPermiteZoomImagen);
    visorImagenImg.src = origen;
    visorImagenImg.alt =
      disparador.dataset.imagenAlt || traducirAviso("base.imagen_ampliada");
    if (zoomVisorImagen) zoomVisorImagen.hidden = !visorPermiteZoomImagen;
    fijarZoomVisor(visorPermiteZoomImagen);
    if (!visorImagen.open) visorImagen.showModal();
    if (visorPermiteZoomImagen && lienzoVisorImagen) lienzoVisorImagen.focus();
    else if (cerrarVisorImagen) cerrarVisorImagen.focus();
  });
  if (cerrarVisorImagen)
    cerrarVisorImagen.addEventListener("click", () => visorImagen.close());
  if (zoomVisorImagen)
    zoomVisorImagen.addEventListener("click", alternarZoomVisor);
  visorImagenImg.addEventListener("click", () => {
    if (visorPermiteZoomImagen) alternarZoomVisor();
  });
  if (lienzoVisorImagen) {
    lienzoVisorImagen.addEventListener("keydown", (e) => {
      if (!visorImagen.classList.contains("zoom")) return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (!desplazarVisorImagen(lienzoVisorImagen, e.key)) return;
      e.preventDefault();
    });
  }
  // Una foto borrada o inaccesible no deja un modal vacío.
  visorImagenImg.addEventListener("error", () => {
    if (!visorImagen.open) return;
    visorImagen.close();
    alert(traducirAviso("app.imagen_no_carga"));
  });
  // `closedby="any"` cierra al pulsar fuera; el fallback cubre navegadores sin la propiedad.
  if (
    typeof HTMLDialogElement === "undefined" ||
    !("closedBy" in HTMLDialogElement.prototype)
  ) {
    const fueraDelVisor = (evento) => {
      if (evento.clientX === 0 && evento.clientY === 0) return false;
      const rect = (marcoVisorImagen || visorImagen).getBoundingClientRect();
      return (
        evento.clientX < rect.left ||
        evento.clientX > rect.right ||
        evento.clientY < rect.top ||
        evento.clientY > rect.bottom
      );
    };
    let punteroFuera = null;
    visorImagen.addEventListener("pointerdown", (evento) => {
      punteroFuera = fueraDelVisor(evento) ? evento.pointerId : null;
    });
    visorImagen.addEventListener("pointercancel", () => {
      punteroFuera = null;
    });
    visorImagen.addEventListener("pointerup", (evento) => {
      if (punteroFuera === null || evento.pointerId !== punteroFuera) return;
      punteroFuera = null;
      if (!fueraDelVisor(evento)) return;
      if (visorImagen.open) visorImagen.close();
    });
    // Un clic sintético o de teclado (detail 0) no pasa por pointerdown/pointerup.
    visorImagen.addEventListener("click", (evento) => {
      if (evento.detail !== 0 || evento.target !== visorImagen) return;
      if (visorImagen.open) visorImagen.close();
    });
  }
  visorImagen.addEventListener("close", () => {
    visorImagenImg.removeAttribute("src");
    visorImagenImg.alt = "";
    fijarZoomVisor(false);
    visorImagen.classList.remove("permite-zoom");
    visorPermiteZoomImagen = false;
    const disparador = disparadorImagen;
    disparadorImagen = null;
    if (disparador && disparador.isConnected)
      disparador.focus({ preventScroll: true });
  });
}

// Volver a la página desde donde se vino (Acerca de, etc.); si no hay historial, al inicio
document.addEventListener("click", (e) => {
  if (!e.target.closest("[data-volver]")) return;
  if (history.length > 1) history.back();
  else location.href = "/";
});

// Ojo dentro del campo para mostrar/ocultar la clave
const OJO =
  '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z"/><circle cx="12" cy="12" r="3"/></svg>';
const OJO_TACHADO =
  '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';

// Estados de los avisos que devuelve el servidor por canal. "programado" no
// se anuncia como enviado: el envío ocurre en el backend.
function traducirAviso(clave, parametros) {
  if (typeof window.t === "function") return window.t(clave, parametros);
  if (typeof window.tSeguro === "function")
    return window.tSeguro(clave, parametros);
  return clave;
}

function textoAvisoCanal(canal, estado) {
  const estadoSeguro = typeof estado === "string" ? estado : "";
  const claveEstado =
    {
      programado: "paquetes.aviso_estado_programado",
      desactivado: "paquetes.aviso_estado_desactivado",
      sin_configurar: "paquetes.aviso_estado_sin_configurar",
      sin_contacto: "paquetes.aviso_estado_sin_contacto",
      limitado: "paquetes.aviso_estado_limitado",
    }[estadoSeguro] || "js.paquetes.aviso_estado_desconocido";
  const clavesCanal = {
    email: "paquetes.aviso_canal_correo",
    whatsapp: "paquetes.aviso_canal_whatsapp",
  };
  const claveCanal = clavesCanal[canal];
  if (!claveCanal) return "";
  return traducirAviso(claveCanal, { estado: traducirAviso(claveEstado) });
}

// `j.aviso` es {email: estado, whatsapp: estado}; muestra solo los canales
// presentes. `correoIndicado` es tri-estado: false = no se indicó correo,
// true = se indicó pero falta confirmación, undefined = no aplica.
function lineasAvisos(aviso, { correoIndicado } = {}) {
  const datos = aviso && typeof aviso === "object" ? aviso : {};
  const lineas = [];
  if (correoIndicado === false)
    lineas.push(traducirAviso("paquetes.aviso_sin_correo"));
  if (!Object.keys(datos).length) return lineas;
  const tieneEmail = "email" in datos;
  if (correoIndicado === true && !tieneEmail) {
    lineas.push(traducirAviso("js.paquetes.aviso_correo_sin_confirmar"));
  } else if (tieneEmail) {
    const linea = textoAvisoCanal("email", datos.email);
    if (linea) lineas.push(linea);
  }
  if ("whatsapp" in datos) {
    const linea = textoAvisoCanal("whatsapp", datos.whatsapp);
    if (linea) lineas.push(linea);
  }
  for (const canal of Object.keys(datos)) {
    if (
      canal !== "email" &&
      canal !== "whatsapp" &&
      !canalesAvisoAdvertidos.has(canal)
    ) {
      canalesAvisoAdvertidos.add(canal);
      console.warn("aviso con canal desconocido:", canal);
    }
  }
  return lineas;
}

function parrafoAvisos(lineas) {
  if (!lineas.length) return "";
  return (
    '<p class="hint">' + lineas.map((linea) => esc(linea)).join(" ") + "</p>"
  );
}

const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// Valida que quede al menos un contacto de visita y avisa con el texto del
// backend; devuelve true si el formulario puede enviarse. Para domiciliarios
// en alta o edición de residente, celular y correo son opcionales.
function exigirContactoVisita(
  celular,
  email,
  { rol = "", permitirDomiciliarioSinContacto = false } = {},
) {
  if (permitirDomiciliarioSinContacto && rol === "domiciliario") return true;
  if (String(celular || "").trim() || String(email || "").trim()) return true;
  alert(traducirAviso("error.api.contacto_visita_obligatorio"));
  return false;
}

const canalesAvisoAdvertidos = new Set();
const uuidsAvisoAdvertidos = new Set();

// URL única para reenviar el pase de una visita o un paquete al contacto guardado.
function urlReenvioPaseCorreo(tipo, uuid) {
  const recurso = { visita: "visits", paquete: "packages" }[tipo];
  if (!recurso) return "";
  const valor = String(uuid || "");
  if (!UUID_RE.test(valor)) {
    const marca = tipo + ":" + valor.slice(0, 40);
    if (valor && !uuidsAvisoAdvertidos.has(marca)) {
      uuidsAvisoAdvertidos.add(marca);
      console.warn("uuid de pase inválido para reenvío:", tipo);
    }
    return "";
  }
  return "/api/" + recurso + "/" + encodeURIComponent(valor) + "/enviar-correo";
}

function pintarEstadoAvisoCorreo(estadoEl, aviso) {
  if (!estadoEl) return;
  const datos = aviso && typeof aviso === "object" ? aviso : {};
  const lineas = lineasAvisos(datos);
  estadoEl.textContent = lineas.join(" ");
  estadoEl.hidden = lineas.length === 0;
}

function limpiarReenvioPaseCorreo(estadoEl, boton) {
  if (estadoEl) {
    estadoEl.textContent = "";
    estadoEl.hidden = true;
  }
  if (!boton) return;
  boton.hidden = true;
  boton.disabled = false;
  boton.onclick = null;
  boton.dataset.correoToken = String(
    (Number(boton.dataset.correoToken) || 0) + 1,
  );
}

function configurarReenvioPaseCorreo({
  aviso,
  tieneEmail,
  estadoEl,
  boton,
  tipo,
  uuid,
  permitirReenvio = true,
}) {
  pintarEstadoAvisoCorreo(estadoEl, aviso);
  if (!boton) return;
  const datos = aviso && typeof aviso === "object" ? aviso : {};
  const emailEstado = typeof datos.email === "string" ? datos.email : "";
  const endpoint = urlReenvioPaseCorreo(tipo, uuid);
  const puede = Boolean(
    permitirReenvio &&
    endpoint &&
    tieneEmail === true &&
    emailEstado === "programado",
  );
  boton.hidden = !puede;
  boton.disabled = false;
  if (!puede) {
    boton.onclick = null;
    boton.dataset.correoToken = String(
      (Number(boton.dataset.correoToken) || 0) + 1,
    );
    return;
  }
  // El token cambia al volver a pintar u ocultar la tarjeta: una respuesta
  // vieja no puede tocar el botón del pase que ahora ocupa la tarjeta.
  const token = String((Number(boton.dataset.correoToken) || 0) + 1);
  boton.dataset.correoToken = token;
  let enviando = false;
  boton.onclick = async () => {
    if (enviando || boton.disabled || boton.dataset.correoToken !== token)
      return;
    enviando = true;
    boton.disabled = true;
    try {
      const r = await fetch(endpoint, { method: "POST" });
      const j = await leerJson(r);
      if (!(r.ok && j.ok)) {
        alert(j.detail || window.tSeguro("js.comun.error_reenviar_correo"));
        return;
      }
      if (boton.dataset.correoToken !== token) return;
      const avisoNuevo =
        j.aviso && typeof j.aviso === "object"
          ? j.aviso
          : { email: "programado" };
      pintarEstadoAvisoCorreo(estadoEl, avisoNuevo);
      if (estadoEl && !estadoEl.hidden) {
        estadoEl.textContent +=
          " " + window.tSeguro("js.comun.reenvio_solicitado");
        estadoEl.hidden = false;
      }
      if (boton.dataset.correoToken === token) boton.hidden = true;
    } catch (error) {
      console.error("reenviar correo:", error);
      alert(
        window.tSeguro("js.comun.error_reenviar_correo") +
          " " +
          AVISO_SIN_CONEXION,
      );
    } finally {
      enviando = false;
      if (boton.dataset.correoToken === token) boton.disabled = false;
    }
  };
}

// --- Descarga, copiado y envío del pase (apps de domicilios y mensajería) ---
// Un solo helper gobierna las cuatro superficies de pase: residente, guarda
// (tarjeta e ingreso manual) e historial de administración.
function dataUriToFile(dataUri, filename) {
  const [meta, b64] = dataUri.split(",");
  const mime = meta.match(/data:(.*?);/)[1];
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new File([bytes], filename, { type: mime });
}

function urlDescargaPaseVisita(uuid) {
  const valor = String(uuid || "");
  if (!UUID_RE.test(valor)) return "";
  return "/api/visits/" + encodeURIComponent(valor) + "/pass/imagen";
}

function esDispositivoIOS() {
  if (typeof navigator === "undefined") return false;
  const ua = String(navigator.userAgent || "");
  if (/iPad|iPhone|iPod/.test(ua)) return true;
  if (
    "userAgentData" in navigator &&
    navigator.userAgentData &&
    typeof navigator.userAgentData === "object" &&
    "platform" in navigator.userAgentData &&
    String(navigator.userAgentData.platform || "") === "iOS"
  ) {
    return true;
  }
  return (
    navigator.platform === "MacIntel" &&
    typeof navigator.maxTouchPoints === "number" &&
    navigator.maxTouchPoints > 1
  );
}

const ultimoAnuncioPorElemento = new WeakMap();
const temporizadoresEstadoPase = new WeakMap();

function anunciarEstadoPase(estadoEl, mensaje, { limpiarEnMs = 4000 } = {}) {
  if (!estadoEl) return;
  clearTimeout(temporizadoresEstadoPase.get(estadoEl));
  let texto = String(mensaje || "").trim();
  if (!texto) {
    estadoEl.textContent = "";
    return;
  }
  // VoiceOver omite anuncios idénticos consecutivos aunque la región se vacíe.
  if (texto === ultimoAnuncioPorElemento.get(estadoEl)) texto += "\u00A0";
  ultimoAnuncioPorElemento.set(estadoEl, texto);
  estadoEl.textContent = "";
  const escribir = () => {
    estadoEl.textContent = texto;
  };
  if (typeof requestAnimationFrame === "function")
    requestAnimationFrame(escribir);
  else escribir();
  if (limpiarEnMs > 0) {
    temporizadoresEstadoPase.set(
      estadoEl,
      setTimeout(() => {
        estadoEl.textContent = "";
      }, limpiarEnMs),
    );
  }
}

function copiarTextoRespaldo(texto) {
  if (typeof document === "undefined" || !document.body) return false;
  const focoPrevio = document.activeElement;
  const campo = document.createElement("textarea");
  campo.value = texto;
  campo.setAttribute("readonly", "");
  campo.setAttribute("aria-hidden", "true");
  campo.style.position = "fixed";
  campo.style.top = "0";
  campo.style.opacity = "0";
  campo.style.pointerEvents = "none";
  document.body.appendChild(campo);
  campo.select();
  try {
    return typeof document.execCommand === "function"
      ? Boolean(document.execCommand("copy"))
      : false;
  } finally {
    campo.remove();
    if (focoPrevio && typeof focoPrevio.focus === "function") {
      try {
        focoPrevio.focus({ preventScroll: true });
      } catch {
        /* sin foco restaurable */
      }
    }
  }
}

function puedeCompartirArchivoEnIOS() {
  return (
    esDispositivoIOS() &&
    typeof navigator !== "undefined" &&
    typeof navigator.canShare === "function" &&
    typeof navigator.share === "function"
  );
}

async function copiarAlPortapapeles(texto) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(texto);
      return true;
    }
  } catch {
    /* intenta respaldo */
  }
  return copiarTextoRespaldo(texto);
}

async function copiarCodigoPase(codigo, estadoEl) {
  const limpio = String(codigo || "").trim();
  if (!limpio) return false;
  const copiado = await copiarAlPortapapeles(limpio);
  anunciarEstadoPase(
    estadoEl,
    traducirAviso(copiado ? "app.codigo_copiado" : "app.error_copiar_codigo"),
  );
  return copiado;
}

const NOMBRE_ARCHIVO_PASE = "pase-vie.png";

function dispararDescargaUrl(url, nombreArchivo) {
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = nombreArchivo || NOMBRE_ARCHIVO_PASE;
  enlace.style.display = "none";
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
}

function dispararDescargaBlob(blob, nombreArchivo) {
  if (typeof URL === "undefined" || typeof URL.createObjectURL !== "function") {
    return false;
  }
  const objUrl = URL.createObjectURL(blob);
  dispararDescargaUrl(objUrl, nombreArchivo);
  setTimeout(() => URL.revokeObjectURL(objUrl), 60_000);
  return true;
}

async function obtenerArchivoPase({ urlDescarga, dataUri, nombreArchivo }) {
  const nombre = nombreArchivo || NOMBRE_ARCHIVO_PASE;
  if (urlDescarga && typeof fetch === "function") {
    try {
      const r = await fetch(urlDescarga, { credentials: "same-origin" });
      if (r.ok) {
        const blob = await r.blob();
        return {
          archivo: new File([blob], nombre, { type: blob.type || "image/png" }),
          rechazado: false,
        };
      }
      console.warn("descarga fresca del pase rechazada:", r.status);
      if (r.status >= 400 && r.status < 500) {
        return { archivo: null, rechazado: true };
      }
    } catch (err) {
      console.warn("descarga fresca del pase no disponible:", err);
    }
  }
  if (dataUri) {
    return { archivo: dataUriToFile(dataUri, nombre), rechazado: false };
  }
  return { archivo: null, rechazado: false };
}

async function descargarImagenPase({
  urlDescarga = "",
  dataUri = "",
  nombreArchivo = NOMBRE_ARCHIVO_PASE,
  estadoEl = null,
} = {}) {
  // En iPhone/iPad, compartir solo el archivo (sin text) habilita «Guardar imagen»
  // directo en Fotos, que es desde donde apps de domicilios como Rappi adjuntan.
  if (puedeCompartirArchivoEnIOS()) {
    const { archivo, rechazado } = await obtenerArchivoPase({
      urlDescarga,
      dataUri,
      nombreArchivo,
    });
    if (rechazado) {
      const errorMsg = traducirAviso("app.error_descargar_imagen");
      if (estadoEl) anunciarEstadoPase(estadoEl, errorMsg);
      else alert(errorMsg);
      return false;
    }
    if (archivo && navigator.canShare({ files: [archivo] })) {
      try {
        await navigator.share({ files: [archivo] });
        anunciarEstadoPase(estadoEl, traducirAviso("app.imagen_compartida"));
        return true;
      } catch (err) {
        // Cancelación intencional del usuario: no emitir aviso huérfano en aria-live.
        if (err && err.name === "AbortError") return false;
      }
    }
    if (archivo && dispararDescargaBlob(archivo, nombreArchivo)) {
      anunciarEstadoPase(estadoEl, traducirAviso("app.imagen_descargada"));
      return true;
    }
  }
  if (urlDescarga) {
    dispararDescargaUrl(urlDescarga, nombreArchivo);
    anunciarEstadoPase(estadoEl, traducirAviso("app.imagen_descargada"));
    return true;
  }
  if (dataUri) {
    const archivo = dataUriToFile(dataUri, nombreArchivo);
    if (!dispararDescargaBlob(archivo, nombreArchivo)) {
      dispararDescargaUrl(dataUri, nombreArchivo);
    }
    anunciarEstadoPase(estadoEl, traducirAviso("app.imagen_descargada"));
    return true;
  }
  const errorMsg = traducirAviso("app.error_descargar_imagen");
  if (estadoEl) anunciarEstadoPase(estadoEl, errorMsg);
  else alert(errorMsg);
  return false;
}

// Texto del pase de visita para compartir. Los separadores viven aquí, no en
// las traducciones, para que cambiar el copy no rompa el formato.
function lineaPase(valor) {
  return String(valor || "")
    .replace(/[\r\n]+/g, " ")
    .trim();
}

function textoPaseVisita(v, { codigo = "", pie = "" } = {}) {
  const lineas = [window.t("guarda.pase_ingreso_titulo")];
  if (lineaPase(v.visitor_name)) {
    lineas.push(
      window.t("guarda.pase_visitante") + ": " + lineaPase(v.visitor_name),
    );
  }
  if (lineaPase(v.visitor_role_label)) {
    lineas.push(
      window.t("guarda.pase_rol") + ": " + lineaPase(v.visitor_role_label),
    );
  }
  if (lineaPase(v.subject)) {
    lineas.push(window.t("guarda.pase_asunto") + ": " + lineaPase(v.subject));
  }
  const destino = textoDestino(v.tower, v.apartment, { conEtiquetas: true });
  if (destino) lineas.push(destino);
  const vigencia = formatearFechaHoraPase(v.expires_at);
  if (vigencia) {
    lineas.push(window.t("guarda.pase_vigencia") + ": " + vigencia);
  }
  if (codigo) lineas.push(window.t("guarda.pase_codigo") + ": " + codigo);
  if (pie) lineas.push(pie);
  return lineas.join("\n");
}

async function enviarPaseWhatsapp(
  qrDataUri,
  texto,
  nombreArchivo,
  { estadoEl = null, urlDescarga = "" } = {},
) {
  const { archivo, rechazado } = await obtenerArchivoPase({
    urlDescarga,
    dataUri: qrDataUri,
    nombreArchivo,
  });
  if (rechazado) {
    const errorMsg = traducirAviso("app.error_descargar_imagen");
    if (estadoEl) anunciarEstadoPase(estadoEl, errorMsg);
    else alert(errorMsg);
    return;
  }
  if (
    archivo &&
    typeof navigator !== "undefined" &&
    navigator.canShare &&
    navigator.canShare({ files: [archivo] })
  ) {
    try {
      await navigator.share({ files: [archivo], text: texto });
      return;
    } catch (err) {
      if (err && err.name === "AbortError") return;
    }
  }
  // Respaldo: descargar la imagen + copiar el texto; sin alert si hay región de estado.
  let descargado = false;
  if (urlDescarga) {
    dispararDescargaUrl(urlDescarga, nombreArchivo);
    descargado = true;
  } else if (archivo) {
    if (!dispararDescargaBlob(archivo, nombreArchivo)) {
      dispararDescargaUrl(qrDataUri, nombreArchivo);
    }
    descargado = true;
  }
  if (!descargado) {
    const errorMsg = traducirAviso("app.error_descargar_imagen");
    if (estadoEl) anunciarEstadoPase(estadoEl, errorMsg);
    else alert(errorMsg);
    return;
  }
  const copiado = await copiarAlPortapapeles(texto);
  const aviso = traducirAviso(
    copiado ? "app.compartir_respaldo" : "app.imagen_descargada",
  );
  if (estadoEl) anunciarEstadoPase(estadoEl, aviso, { limpiarEnMs: 6000 });
  else alert(aviso);
}

function configurarAccionesPase({
  botonDescargar = null,
  botonCompartir = null,
  botonCopiar = null,
  estadoEl = null,
  urlDescarga = "",
  dataUri = "",
  texto = "",
  codigo = "",
  nombreArchivo = NOMBRE_ARCHIVO_PASE,
} = {}) {
  if (estadoEl) anunciarEstadoPase(estadoEl, "");
  const tieneFuente = Boolean(urlDescarga || dataUri);
  if (botonDescargar) {
    botonDescargar.hidden = !tieneFuente;
    if (!tieneFuente) {
      botonDescargar.removeAttribute("href");
      botonDescargar.removeAttribute("download");
      botonDescargar.onclick = null;
    } else {
      botonDescargar.href = urlDescarga || dataUri;
      botonDescargar.download = nombreArchivo;
      botonDescargar.onclick = (e) => {
        if (puedeCompartirArchivoEnIOS() || !urlDescarga) {
          e.preventDefault();
          void descargarImagenPase({
            urlDescarga,
            dataUri,
            nombreArchivo,
            estadoEl,
          });
          return;
        }
        anunciarEstadoPase(estadoEl, traducirAviso("app.imagen_descargada"));
      };
    }
  }
  if (botonCompartir) {
    botonCompartir.hidden = !tieneFuente;
    botonCompartir.onclick = tieneFuente
      ? () =>
          void enviarPaseWhatsapp(dataUri, texto, nombreArchivo, {
            estadoEl,
            urlDescarga,
          })
      : null;
  }
  if (botonCopiar) {
    const codigoLimpio = String(codigo || "").trim();
    botonCopiar.hidden = !codigoLimpio;
    botonCopiar.onclick = codigoLimpio
      ? () => void copiarCodigoPase(codigoLimpio, estadoEl)
      : null;
  }
}

document.addEventListener("click", (e) => {
  const enlace =
    e.target instanceof Element
      ? e.target.closest("[data-descargar-pase]")
      : null;
  if (!enlace) return;
  const estadoEl = enlace.dataset.estado
    ? document.getElementById(enlace.dataset.estado)
    : null;
  if (!puedeCompartirArchivoEnIOS()) {
    if (estadoEl) {
      anunciarEstadoPase(estadoEl, traducirAviso("app.imagen_descargada"));
    }
    return;
  }
  const href = enlace.getAttribute("href") || "";
  if (!href) return;
  e.preventDefault();
  void descargarImagenPase({
    urlDescarga: href,
    nombreArchivo:
      enlace.dataset.archivo ||
      enlace.getAttribute("download") ||
      NOMBRE_ARCHIVO_PASE,
    estadoEl,
  });
});

document.querySelectorAll("input[type=password]").forEach((inp) => {
  const campo = document.createElement("span");
  campo.className = "pw-field";
  inp.replaceWith(campo);
  campo.appendChild(inp);

  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "pw-eye";
  btn.title = window.t("app.mostrar_clave");
  btn.setAttribute("aria-label", window.t("app.mostrar_clave"));
  btn.innerHTML = OJO_TACHADO; // oculta = ojo cerrado
  btn.addEventListener("click", () => {
    const oculta = inp.type === "password";
    inp.type = oculta ? "text" : "password";
    btn.innerHTML = oculta ? OJO : OJO_TACHADO; // visible = ojo abierto
    const texto = oculta
      ? window.t("app.ocultar_clave")
      : window.t("app.mostrar_clave");
    btn.title = texto;
    btn.setAttribute("aria-label", texto);
  });
  campo.appendChild(btn);
});

// Alterna el estilo ancho de los códigos de barras generados (los QR conservan su tamaño).
function aplicarFormatoCodigoImg(img, formato) {
  if (img) img.classList.toggle("formato-barras", formato === "barras");
}

// Al cambiar el idioma, conserva la ruta y los filtros actuales. La plantilla
// ya deja la ruta con query como respaldo sin JS; esta asignación es el único
// punto que la actualiza al enviar y el backend vuelve a validar que sea local.
const selectorIdioma = document.querySelector(".selector-idioma");
if (selectorIdioma) {
  selectorIdioma.addEventListener("submit", () => {
    const siguiente = selectorIdioma.querySelector('input[name="siguiente"]');
    if (siguiente)
      siguiente.value = location.pathname + location.search + location.hash;
  });
}

// Botón accesible de copia (Invoker Commands `--copy` con respaldo de clic).
(() => {
  const estadoCopiaPorBoton = new WeakMap();
  // Alterna con `\u00A0` cuando el texto anunciado se repite en la página para
  // forzar que lectores como VoiceOver vuelvan a leer el live region.
  let ultimoMensajeCopia = "";

  function copiaRespaldo(texto) {
    if (typeof document.execCommand !== "function") return false;
    const focoPrevio = document.activeElement;
    const campo = Object.assign(document.createElement("textarea"), {
      value: texto,
    });
    campo.setAttribute("readonly", "");
    campo.style.cssText =
      "position:fixed;inset-block-start:0;opacity:0;pointer-events:none";
    document.body.append(campo);
    campo.select();
    try {
      return Boolean(document.execCommand("copy"));
    } catch {
      return false;
    } finally {
      campo.remove();
      if (focoPrevio && typeof focoPrevio.focus === "function") {
        focoPrevio.focus({ preventScroll: true });
      }
    }
  }

  function resolverEstadoCopia(boton) {
    const hermano = boton.nextElementSibling;
    if (hermano instanceof Element && hermano.matches(".copiar-estado")) {
      return hermano;
    }
    const contenedor = boton.closest(".copiar-control");
    return contenedor ? contenedor.querySelector(".copiar-estado") : null;
  }

  function anunciarCopia(boton, ok) {
    const estado = resolverEstadoCopia(boton);
    const previo = estadoCopiaPorBoton.get(boton);
    if (previo) {
      clearTimeout(previo.timer);
      if (previo.raf) cancelAnimationFrame(previo.raf);
    }
    boton.removeAttribute("data-copied");
    boton.removeAttribute("data-failed");
    let mensaje = window.tSeguro(ok ? "comun.copiado" : "comun.copiar_error");
    if (mensaje === ultimoMensajeCopia) {
      mensaje += "\u00A0";
    }
    ultimoMensajeCopia = mensaje;
    if (estado) estado.textContent = "";
    boton.setAttribute(ok ? "data-copied" : "data-failed", "");
    let raf = 0;
    if (estado) {
      raf = requestAnimationFrame(() => {
        estado.textContent = mensaje;
      });
    }
    const timer = setTimeout(() => {
      boton.removeAttribute("data-copied");
      boton.removeAttribute("data-failed");
      if (estado) estado.textContent = "";
      estadoCopiaPorBoton.delete(boton);
    }, 2200);
    estadoCopiaPorBoton.set(boton, { timer, raf });
  }

  async function ejecutarCopia(boton, destino) {
    if (!(boton instanceof Element) || !(destino instanceof Element)) return;
    const texto = destino.matches("input, textarea")
      ? String(destino.value || "").trim()
      : String(destino.innerText || destino.textContent || "").trim();
    if (!texto) return;
    // Detecta Clipboard API antes de cualquier await; si falla (p. ej.
    // contexto sin TLS o permiso denegado), intenta respaldo `execCommand`.
    if (
      navigator.clipboard &&
      typeof navigator.clipboard.writeText === "function"
    ) {
      try {
        await navigator.clipboard.writeText(texto);
        anunciarCopia(boton, true);
      } catch {
        anunciarCopia(boton, copiaRespaldo(texto));
      }
      return;
    }
    anunciarCopia(boton, copiaRespaldo(texto));
  }

  if (
    typeof HTMLButtonElement === "function" &&
    Object.hasOwn(HTMLButtonElement.prototype, "commandForElement")
  ) {
    document.addEventListener(
      "command",
      (evento) => {
        if (
          evento.command === "--copy" &&
          evento.source instanceof Element &&
          evento.target instanceof Element
        ) {
          void ejecutarCopia(evento.source, evento.target);
        }
      },
      true,
    );
  } else {
    document.addEventListener("click", (evento) => {
      if (evento.defaultPrevented || !(evento.target instanceof Element))
        return;
      const boton = evento.target.closest('button[command^="--copy"]');
      if (!boton) return;
      const idDestino = boton.getAttribute("commandfor");
      const destino = idDestino ? document.getElementById(idDestino) : null;
      if (destino) void ejecutarCopia(boton, destino);
    });
  }
})();
