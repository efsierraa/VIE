// Suscripciones por CSV en /plataforma (#346): vista previa, importación
// atómica y enlaces públicos de cobro. Sin diálogos nativos; el estado vive
// en el DOM y las respuestas del servidor se pintan con createElement/textContent.
(() => {
  const traducir = (clave, parametros) => {
    if (typeof window.tSeguro === "function")
      return window.tSeguro(clave, parametros);
    if (typeof window.t === "function") return window.t(clave, parametros);
    return clave;
  };
  const texto = (clave, parametros) => traducir(clave, parametros);
  // base.html carga app.js antes que este archivo; si cambia el orden, este
  // fallback mantiene el manejo de respuestas no JSON.
  const leerJsonRespuesta = async (respuesta) => {
    if (typeof leerJson === "function") return leerJson(respuesta);
    try {
      return await respuesta.json();
    } catch {
      return {};
    }
  };
  const urlOrg = (orgId, sufijo = "") => {
    const id = Number(orgId);
    return Number.isInteger(id) && id > 0
      ? `/api/plataforma/organizaciones/${id}/suscripciones${sufijo}`
      : "";
  };
  const origenValido = (valor) => {
    try {
      const url = new URL(String(valor || ""));
      return url.protocol === "http:" || url.protocol === "https:"
        ? url.origin
        : "";
    } catch {
      return "";
    }
  };
  const urlSegura = (valor, origenPermitido) => {
    if (!valor) return "";
    try {
      const permitido = origenValido(origenPermitido);
      if (!permitido) return "";
      const url = new URL(valor, permitido);
      if (url.origin !== permitido) return "";
      return url.protocol === "http:" || url.protocol === "https:"
        ? url.href
        : "";
    } catch {
      return "";
    }
  };
  async function peticionJson(url, opciones, claveError, mensajeLog) {
    let respuesta;
    try {
      respuesta = await fetch(url, opciones);
    } catch (error) {
      console.warn(mensajeLog, error);
      return {
        ok: false,
        status: 0,
        detail: texto("plataforma.suscripciones_csv_error_red"),
      };
    }
    try {
      return await leerRespuestaSesion(respuesta, claveError);
    } catch (error) {
      console.warn(`${mensajeLog}_respuesta`, error);
      return { ok: false, status: respuesta.status, detail: texto(claveError) };
    }
  }
  // Contrato: un 401 devuelve {ok:false, status:401, recargando:true} con un
  // detail de respaldo por si la recarga no ocurre; los consumidores salen al
  // ver recargando y /login muestra el aviso del servidor.
  async function leerRespuestaSesion(respuesta, claveError) {
    if (respuesta.status === 401) {
      // La recarga lleva a /login, donde el servidor decide si muestra el aviso
      // de sesión reemplazada o el login normal de una sesión expirada.
      try {
        window.location.reload();
      } catch {
        window.location.assign(window.location.href);
      }
      return {
        ok: false,
        status: 401,
        recargando: true,
        detail: texto("plataforma.suscripciones_csv_error_sesion"),
      };
    }
    const tipo = (respuesta.headers.get("content-type") || "").toLowerCase();
    const datos = await leerJsonRespuesta(respuesta);
    if (respuesta.redirected || !tipo.includes("application/json")) {
      return {
        ok: false,
        status: respuesta.status,
        detail: texto("plataforma.suscripciones_csv_error_sesion"),
      };
    }
    if (!respuesta.ok) {
      const detalle =
        datos && typeof datos.detail === "string" && datos.detail.trim()
          ? datos.detail.trim()
          : texto(claveError);
      return {
        ok: false,
        status: respuesta.status,
        detail: detalle,
        data: datos,
      };
    }
    return { ok: true, data: datos };
  }

  const ETIQUETAS_ESTADO = {
    crear: "plataforma.suscripciones_csv_estado_crear",
    creado: "plataforma.suscripciones_csv_estado_creado",
    convertido: "plataforma.suscripciones_csv_estado_convertido",
    duplicado: "plataforma.suscripciones_csv_estado_duplicado",
    exento: "plataforma.suscripciones_csv_estado_exento",
    omitido: "plataforma.suscripciones_csv_estado_omitido",
    error: "plataforma.suscripciones_csv_estado_error",
  };
  const ESTADOS_SUSCRIPCION = {
    exenta: "chip-suscripcion-exenta",
    pendiente: "chip-suscripcion-pendiente",
    activa: "chip-suscripcion-activa",
    gracia: "chip-suscripcion-gracia",
    prueba: "chip-suscripcion-prueba",
    prueba_vencida: "chip-suscripcion-prueba_vencida",
    vencida: "chip-suscripcion-vencida",
    cancelada: "chip-suscripcion-cancelada",
    cancelada_al_final: "chip-suscripcion-cancelada_al_final",
    desconocido: "chip-suscripcion-desconocido",
  };
  const CLASES_ESTADO = {
    crear: "chip estado-csv-crear",
    creado: "chip estado-csv-creado",
    convertido: "chip estado-csv-convertido",
    duplicado: "chip estado-csv-duplicado",
    exento: "chip estado-csv-exento",
    omitido: "chip estado-csv-omitido",
    error: "chip estado-csv-error",
  };

  const form = document.getElementById("suscripciones-csv-form");
  const selectOrg = form ? form.querySelector("[name=organization_id]") : null;
  const enfocarOrg = () => {
    if (!selectOrg) return;
    if (selectOrg instanceof HTMLInputElement && selectOrg.type === "hidden") {
      const entrada = form
        ? form.querySelector("[data-combobox-entrada]")
        : null;
      if (entrada instanceof HTMLElement) {
        entrada.focus();
        return;
      }
    }
    selectOrg.focus();
  };
  const inputFile = form ? form.querySelector("input[name=file]") : null;
  const checkExentos = form
    ? form.querySelector("input[name=convertir_exentos]")
    : null;
  const btnPreview = document.getElementById("suscripciones-csv-previsualizar");
  const btnConfirm = document.getElementById("suscripciones-csv-confirmar");
  const estadoNodo = document.getElementById("suscripciones-csv-estado");
  const errorNodo = document.getElementById("suscripciones-csv-error");
  const vista = document.getElementById("suscripciones-csv-vista");
  const resumenNodo = document.getElementById("suscripciones-csv-resumen");
  const filasNodo = document.getElementById("suscripciones-csv-filas");
  const resultado = document.getElementById("suscripciones-csv-resultado");
  const resultadoResumen = document.getElementById(
    "suscripciones-csv-resultado-resumen",
  );
  const enlacesFilas = document.getElementById(
    "suscripciones-csv-enlaces-filas",
  );
  const enlacesVacio = document.getElementById(
    "suscripciones-csv-enlaces-vacio",
  );
  const descargarEnlaces = document.getElementById(
    "suscripciones-csv-descargar-enlaces",
  );
  const vistaFiltros = document.getElementById(
    "suscripciones-csv-vista-filtros",
  );
  const vistaPaginador = document.getElementById(
    "suscripciones-csv-vista-paginador",
  );
  const vistaAnterior = document.getElementById(
    "suscripciones-csv-vista-anterior",
  );
  const vistaSiguiente = document.getElementById(
    "suscripciones-csv-vista-siguiente",
  );
  const vistaPaginaTexto = document.getElementById(
    "suscripciones-csv-vista-pagina",
  );
  const vistaSalto = document.getElementById("suscripciones-csv-vista-salto");
  const vistaIr = document.getElementById("suscripciones-csv-vista-ir");
  const resultadoPaginador = document.getElementById(
    "suscripciones-csv-resultado-paginador",
  );
  const resultadoAnterior = document.getElementById(
    "suscripciones-csv-resultado-anterior",
  );
  const resultadoSiguiente = document.getElementById(
    "suscripciones-csv-resultado-siguiente",
  );
  const resultadoPaginaTexto = document.getElementById(
    "suscripciones-csv-resultado-pagina",
  );
  const resultadoSalto = document.getElementById(
    "suscripciones-csv-resultado-salto",
  );
  const resultadoIr = document.getElementById("suscripciones-csv-resultado-ir");
  const dialogo = document.getElementById("dialogo-enlaces-organizacion");
  const dialogoResumen = document.getElementById(
    "dialogo-enlaces-organizacion-resumen",
  );
  const dialogoFiltros = document.getElementById(
    "dialogo-enlaces-organizacion-filtros",
  );
  const dialogoBuscar = document.getElementById(
    "dialogo-enlaces-organizacion-buscar",
  );
  const dialogoEstadoSelect = document.getElementById(
    "dialogo-enlaces-organizacion-estado",
  );
  const dialogoEstado = document.getElementById(
    "dialogo-enlaces-organizacion-estado-live",
  );
  const dialogoError = document.getElementById(
    "dialogo-enlaces-organizacion-error",
  );
  const dialogoFilas = document.getElementById(
    "dialogo-enlaces-organizacion-filas",
  );
  const dialogoVacio = document.getElementById(
    "dialogo-enlaces-organizacion-vacio",
  );
  const dialogoPaginador = document.getElementById(
    "dialogo-enlaces-organizacion-paginador",
  );
  const dialogoAnterior = document.getElementById(
    "dialogo-enlaces-organizacion-anterior",
  );
  const dialogoSiguiente = document.getElementById(
    "dialogo-enlaces-organizacion-siguiente",
  );
  const dialogoPaginaTexto = document.getElementById(
    "dialogo-enlaces-organizacion-pagina",
  );
  const dialogoSalto = document.getElementById(
    "dialogo-enlaces-organizacion-salto",
  );
  const dialogoIr = document.getElementById("dialogo-enlaces-organizacion-ir");
  const dialogoDescargar = document.getElementById(
    "dialogo-enlaces-organizacion-descargar",
  );
  const dialogoCerrar = document.getElementById(
    "dialogo-enlaces-organizacion-cerrar",
  );
  const dialogoCancelar = document.getElementById(
    "dialogo-enlaces-organizacion-cancelar",
  );

  const CSV_FILAS_POR_PAGINA = 25;
  let vistaValida = false;
  let vistaPrevia = null;
  let previewFilas = [];
  let previewFiltro = "todos";
  let previewPagina = 1;
  let resultadoEnlaces = [];
  let resultadoOrigen = "";
  let resultadoPagina = 1;
  let enviandoPreview = false;
  let enviandoImportacion = false;
  let peticionEnlaces = 0;
  let enlacesOrgId = 0;
  let enlacesOrgNombre = "";
  let enlacesPagina = 1;
  let enlacesTotalPaginas = 1;
  let enlacesTemporizador = null;
  let botonEnlaces = null;
  let cierreProcesado = false;
  const temporizadoresCopiado = new Map();
  const firmaArchivo = async (archivo) => {
    if (!archivo) return "";
    if (
      window.crypto &&
      window.crypto.subtle &&
      typeof archivo.arrayBuffer === "function"
    ) {
      try {
        const resumen = await window.crypto.subtle.digest(
          "SHA-256",
          await archivo.arrayBuffer(),
        );
        return Array.from(new Uint8Array(resumen))
          .map((byte) => byte.toString(16).padStart(2, "0"))
          .join("");
      } catch {
        // Si el navegador no permite digest, cae a la firma básica.
      }
    }
    return `${archivo.name}:${archivo.size}:${archivo.lastModified}`;
  };
  const precioTexto = (valor) => {
    if (valor === null || valor === undefined || valor === "") return "—";
    const numero = Number(valor);
    if (!Number.isFinite(numero)) return String(valor);
    const idioma =
      window.VIE_IDIOMA || document.documentElement.lang || "es-CO";
    return `${numero.toLocaleString(idioma, { maximumFractionDigits: 0 })} COP`;
  };
  const etiquetaEstado = (estado) =>
    texto(
      ETIQUETAS_ESTADO[estado] || "plataforma.suscripciones_csv_estado_error",
    );
  const claseEstado = (estado) => CLASES_ESTADO[estado] || CLASES_ESTADO.error;
  const estadoSuscripcion = (estado) => {
    const clave = `suscripcion.estado.${estado}`;
    const traducido = texto(clave);
    return traducido && traducido !== clave ? traducido : estado || "—";
  };

  function crearCelda(contenido, etiqueta) {
    const td = document.createElement("td");
    if (etiqueta) td.dataset.etiqueta = etiqueta;
    if (contenido instanceof Node) td.appendChild(contenido);
    else if (contenido !== null && contenido !== undefined)
      td.textContent = String(contenido);
    return td;
  }

  function crearChipEstado(estado) {
    const chip = document.createElement("span");
    chip.className = claseEstado(estado);
    chip.textContent = etiquetaEstado(estado);
    return chip;
  }

  function crearChipSuscripcion(estado) {
    const clave = Object.prototype.hasOwnProperty.call(
      ESTADOS_SUSCRIPCION,
      estado,
    )
      ? estado
      : "desconocido";
    const chip = document.createElement("span");
    chip.className = `chip ${ESTADOS_SUSCRIPCION[clave]}`;
    chip.textContent = estadoSuscripcion(clave);
    return chip;
  }

  function mostrarEstado(nodo, mensaje) {
    if (!nodo) return;
    nodo.textContent = mensaje || "";
    nodo.hidden = !mensaje;
  }

  function mostrarError(mensaje, nodo = errorNodo) {
    if (!nodo) return;
    nodo.textContent = mensaje || "";
    nodo.hidden = !mensaje;
  }

  function bloquear(boton, activo) {
    if (!boton) return;
    if (activo) {
      boton.disabled = true;
      boton.setAttribute("aria-busy", "true");
    } else {
      boton.disabled = false;
      boton.removeAttribute("aria-busy");
    }
  }

  function invalidarVistaPrevia() {
    vistaValida = false;
    vistaPrevia = null;
    previewFilas = [];
    previewFiltro = "todos";
    previewPagina = 1;
    if (btnConfirm) btnConfirm.disabled = true;
    if (vista) vista.hidden = true;
    if (vistaFiltros) vistaFiltros.hidden = true;
    if (vistaPaginador) vistaPaginador.hidden = true;
    if (filasNodo) filasNodo.replaceChildren();
    if (resumenNodo) resumenNodo.textContent = "";
    if (inputFile) inputFile.disabled = false;
  }
  // `leerRespuestaSesion` centraliza el contrato de error de ambos fetch.

  async function enviarCsv(url, archivo, convertirExentos, claveError) {
    const cuerpo = new FormData();
    cuerpo.append("file", archivo, archivo.name);
    cuerpo.append("convertir_exentos", convertirExentos ? "true" : "false");
    return peticionJson(
      url,
      {
        method: "POST",
        body: cuerpo,
        headers: { Accept: "application/json" },
        credentials: "same-origin",
      },
      claveError,
      "suscripciones_csv_red",
    );
  }

  function pintarFilaPreview(fila) {
    const tr = document.createElement("tr");
    tr.appendChild(
      crearCelda(fila.linea, texto("plataforma.suscripciones_csv_col_linea")),
    );
    tr.appendChild(
      crearCelda(
        fila.conjunto || "—",
        texto("plataforma.suscripciones_csv_col_conjunto"),
      ),
    );
    tr.appendChild(
      crearCelda(
        fila.codigo || "—",
        texto("plataforma.suscripciones_csv_col_codigo"),
      ),
    );
    tr.appendChild(
      crearCelda(
        fila.pais || "—",
        texto("plataforma.suscripciones_csv_col_pais"),
      ),
    );
    tr.appendChild(
      crearCelda(
        precioTexto(fila.precio),
        texto("plataforma.suscripciones_csv_col_precio"),
      ),
    );
    tr.appendChild(
      crearCelda(
        fila.email_pago || "—",
        texto("plataforma.suscripciones_csv_col_email_pago"),
      ),
    );
    tr.appendChild(
      crearCelda(
        crearChipEstado(fila.estado),
        texto("plataforma.suscripciones_csv_col_estado"),
      ),
    );
    tr.appendChild(
      crearCelda(
        fila.motivo || "—",
        texto("plataforma.suscripciones_csv_col_motivo"),
      ),
    );
    return tr;
  }

  function actualizarPaginadorLocal(
    contenedor,
    btnAnt,
    btnSig,
    textoNodo,
    pagina,
    totalPaginas,
    campoSalto = null,
    botonIr = null,
  ) {
    if (!contenedor) return;
    const totalSeguro = Math.max(1, Number(totalPaginas) || 1);
    if (campoSalto) {
      campoSalto.max = String(totalSeguro);
      campoSalto.value = String(Math.min(Math.max(1, pagina), totalSeguro));
    }
    if (botonIr) botonIr.disabled = totalSeguro <= 1;
    const bloqueSalto = contenedor.querySelector(".paginador-salto");
    if (bloqueSalto) bloqueSalto.hidden = totalSeguro <= 2;
    if (totalSeguro <= 1) {
      contenedor.hidden = true;
      return;
    }
    contenedor.hidden = false;
    if (textoNodo) {
      textoNodo.textContent = texto("comun.pagina_de", {
        pagina,
        total: totalSeguro,
      });
    }
    if (btnAnt) btnAnt.disabled = pagina <= 1;
    if (btnSig) btnSig.disabled = pagina >= totalSeguro;
  }

  function conectarSaltoLocal(
    campo,
    boton,
    obtenerPaginas,
    ir,
    obtenerPagina = null,
  ) {
    if (!campo || !boton) return;
    const intentar = () => {
      const escrito = campo.value.trim();
      if (!escrito) {
        campo.value = String(obtenerPagina ? obtenerPagina() : 1);
        return;
      }
      const bruto = Number(escrito);
      if (!Number.isFinite(bruto) || !Number.isInteger(bruto) || bruto < 1) {
        campo.value = String(obtenerPagina ? obtenerPagina() : 1);
        return;
      }
      const paginas = Math.max(1, Number(obtenerPaginas()) || 1);
      const valor = Math.min(bruto, paginas);
      campo.value = String(valor);
      ir(valor);
    };
    boton.addEventListener("click", intentar);
    campo.addEventListener("keydown", (evento) => {
      if (evento.key !== "Enter") return;
      evento.preventDefault();
      intentar();
    });
  }

  function filasPreviewFiltradas() {
    if (previewFiltro === "errores") {
      return previewFilas.filter((f) => f && f.estado === "error");
    }
    if (previewFiltro === "listos") {
      return previewFilas.filter((f) => f && f.estado !== "error");
    }
    return previewFilas;
  }

  function pintarPaginaPreview() {
    if (!filasNodo) return;
    const filtradas = filasPreviewFiltradas();
    const totalPaginas = Math.max(
      1,
      Math.ceil(filtradas.length / CSV_FILAS_POR_PAGINA),
    );
    previewPagina = Math.min(Math.max(1, previewPagina), totalPaginas);
    const inicio = (previewPagina - 1) * CSV_FILAS_POR_PAGINA;
    const lote = filtradas.slice(inicio, inicio + CSV_FILAS_POR_PAGINA);
    const fragmento = document.createDocumentFragment();
    for (const fila of lote) fragmento.appendChild(pintarFilaPreview(fila));
    filasNodo.replaceChildren(fragmento);
    actualizarPaginadorLocal(
      vistaPaginador,
      vistaAnterior,
      vistaSiguiente,
      vistaPaginaTexto,
      previewPagina,
      totalPaginas,
      vistaSalto,
      vistaIr,
    );
  }

  function actualizarBotonesFiltroPreview() {
    if (!vistaFiltros) return;
    const total = previewFilas.length;
    const errores = previewFilas.filter(
      (f) => f && f.estado === "error",
    ).length;
    const listos = total - errores;
    const mostrar = total > CSV_FILAS_POR_PAGINA || errores > 0;
    vistaFiltros.hidden = !mostrar;
    const etiquetas = {
      todos: texto("plataforma.suscripciones_csv_filtro_todos", { n: total }),
      errores: texto("plataforma.suscripciones_csv_filtro_errores", {
        n: errores,
      }),
      listos: texto("plataforma.suscripciones_csv_filtro_listos", {
        n: listos,
      }),
    };
    vistaFiltros.querySelectorAll("[data-csv-filtro]").forEach((btn) => {
      const clave = btn.dataset.csvFiltro || "todos";
      if (etiquetas[clave]) btn.textContent = etiquetas[clave];
      btn.setAttribute(
        "aria-pressed",
        clave === previewFiltro ? "true" : "false",
      );
    });
  }

  function renderPreview(datos) {
    if (!vista || !filasNodo || !resumenNodo) return;
    previewFilas = Array.isArray(datos.filas) ? datos.filas : [];
    previewFiltro = "todos";
    previewPagina = 1;
    actualizarBotonesFiltroPreview();
    pintarPaginaPreview();
    const resumen = datos.resumen || {};
    resumenNodo.textContent = texto(
      "plataforma.suscripciones_csv_resumen_preview",
      {
        total: resumen.total ?? previewFilas.length,
        crear: resumen.crear ?? 0,
        duplicados: resumen.duplicados ?? 0,
        exentos: resumen.exentos ?? 0,
        errores: resumen.errores ?? 0,
      },
    );
    vista.hidden = false;
    const errores = Array.isArray(datos.errores) ? datos.errores : [];
    if (errores.length) mostrarError(errores.join(" · "));
    else mostrarError("");
  }

  async function copiarConSeleccion(valor) {
    const area = document.createElement("textarea");
    area.value = valor;
    area.className = "copia-temporaria";
    area.setAttribute("readonly", "");
    area.setAttribute(
      "aria-label",
      texto("plataforma.suscripciones_csv_copiar"),
    );
    area.tabIndex = -1;
    document.body.appendChild(area);
    area.focus();
    area.select();
    try {
      if (
        typeof document.execCommand !== "function" ||
        !document.execCommand("copy")
      ) {
        throw new Error("copy");
      }
    } finally {
      area.remove();
    }
  }

  function limpiarTemporizadoresCopiado() {
    for (const [boton, temporizador] of temporizadoresCopiado) {
      clearTimeout(temporizador);
      if (boton && boton.isConnected) {
        boton.textContent =
          boton.dataset.etiquetaOriginal ||
          texto("plataforma.suscripciones_csv_copiar");
      }
    }
    temporizadoresCopiado.clear();
  }

  function marcarCopiado(boton) {
    if (!boton) return;
    if (!boton.dataset.etiquetaOriginal) {
      boton.dataset.etiquetaOriginal = boton.textContent;
    }
    boton.textContent = texto("plataforma.suscripciones_csv_copiado");
    const previo = temporizadoresCopiado.get(boton);
    clearTimeout(previo);
    const temporizador = setTimeout(() => {
      temporizadoresCopiado.delete(boton);
      if (boton.isConnected) {
        boton.textContent =
          boton.dataset.etiquetaOriginal ||
          texto("plataforma.suscripciones_csv_copiar");
      }
    }, 2000);
    temporizadoresCopiado.set(boton, temporizador);
  }

  async function copiarEnlace(valor, boton, errorId) {
    const errorNodoDestino = document.getElementById(errorId);
    try {
      try {
        if (
          !navigator.clipboard ||
          typeof navigator.clipboard.writeText !== "function"
        ) {
          throw new Error("sin-clipboard");
        }
        await navigator.clipboard.writeText(valor);
      } catch {
        await copiarConSeleccion(valor);
      }
      marcarCopiado(boton);
      mostrarError("", errorNodoDestino);
    } catch (error) {
      mostrarError(
        texto("plataforma.suscripciones_csv_copiar_error"),
        errorNodoDestino,
      );
    }
  }

  function crearBotonCopiar(enlace, errorId) {
    const boton = document.createElement("button");
    boton.type = "button";
    boton.className = "small";
    boton.textContent = texto("plataforma.suscripciones_csv_copiar");
    boton.addEventListener("click", () => copiarEnlace(enlace, boton, errorId));
    return boton;
  }

  function pintarFilaEnlace(fila, opciones) {
    const tr = document.createElement("tr");
    tr.appendChild(
      crearCelda(
        fila.conjunto || "—",
        texto("plataforma.suscripciones_csv_col_conjunto"),
      ),
    );
    tr.appendChild(
      crearCelda(
        fila.codigo || "—",
        texto("plataforma.suscripciones_csv_col_codigo"),
      ),
    );
    const estadoCsv = Object.prototype.hasOwnProperty.call(
      ETIQUETAS_ESTADO,
      fila.estado,
    );
    const estado =
      opciones.tipoEstado === "suscripcion" || !estadoCsv
        ? crearChipSuscripcion(fila.estado)
        : crearChipEstado(fila.estado);
    tr.appendChild(
      crearCelda(estado, texto("plataforma.suscripciones_csv_col_estado")),
    );
    if (opciones.conPrecio) {
      tr.appendChild(
        crearCelda(
          fila.precio || "—",
          texto("plataforma.suscripciones_csv_col_precio"),
        ),
      );
    }
    const destino = urlSegura(fila.enlace, opciones.origenPublico);
    const celdaEnlace = document.createElement("td");
    celdaEnlace.dataset.etiqueta = texto(
      "plataforma.suscripciones_csv_col_enlace",
    );
    if (destino) {
      const enlace = document.createElement("a");
      enlace.className = "enlace-cobro";
      enlace.href = destino;
      enlace.target = "_blank";
      enlace.rel = "noopener";
      enlace.textContent = destino;
      celdaEnlace.appendChild(enlace);
    } else {
      celdaEnlace.textContent = texto(
        "plataforma.suscripciones_csv_sin_enlace",
      );
    }
    tr.appendChild(celdaEnlace);
    const celdaAccion = document.createElement("td");
    celdaAccion.dataset.etiqueta = texto(
      "plataforma.suscripciones_csv_col_accion",
    );
    if (destino)
      celdaAccion.appendChild(crearBotonCopiar(destino, opciones.errorId));
    else celdaAccion.textContent = "—";
    tr.appendChild(celdaAccion);
    return tr;
  }

  function configurarDescargaEnlaces(nodo, orgId, cantidad) {
    if (!nodo) return;
    const id = Number(orgId);
    const total = Number(cantidad || 0);
    if (Number.isInteger(id) && id > 0 && total > 0) {
      nodo.href = urlOrg(id, "/enlaces.csv");
      nodo.hidden = false;
    } else {
      nodo.removeAttribute("href");
      nodo.hidden = true;
    }
  }

  function pintarPaginaResultado() {
    if (!enlacesFilas) return;
    limpiarTemporizadoresCopiado();
    const totalPaginas = Math.max(
      1,
      Math.ceil(resultadoEnlaces.length / CSV_FILAS_POR_PAGINA),
    );
    resultadoPagina = Math.min(Math.max(1, resultadoPagina), totalPaginas);
    const inicio = (resultadoPagina - 1) * CSV_FILAS_POR_PAGINA;
    const lote = resultadoEnlaces.slice(inicio, inicio + CSV_FILAS_POR_PAGINA);
    const fragmento = document.createDocumentFragment();
    for (const item of lote) {
      fragmento.appendChild(
        pintarFilaEnlace(
          {
            conjunto: item.conjunto,
            codigo: item.codigo,
            estado: item.estado,
            enlace: item.enlace,
          },
          {
            tipoEstado: "csv",
            conPrecio: false,
            errorId: "suscripciones-csv-copia-error",
            origenPublico: resultadoOrigen,
          },
        ),
      );
    }
    enlacesFilas.replaceChildren(fragmento);
    actualizarPaginadorLocal(
      resultadoPaginador,
      resultadoAnterior,
      resultadoSiguiente,
      resultadoPaginaTexto,
      resultadoPagina,
      totalPaginas,
      resultadoSalto,
      resultadoIr,
    );
  }

  function renderResultado(datos) {
    if (!resultado || !enlacesFilas || !resultadoResumen) return;
    resultadoEnlaces = Array.isArray(datos.enlaces) ? datos.enlaces : [];
    resultadoOrigen = datos.origen_publico || "";
    resultadoPagina = 1;
    pintarPaginaResultado();
    if (enlacesVacio) enlacesVacio.hidden = resultadoEnlaces.length > 0;
    const resumen = datos.resumen || {};
    resultadoResumen.textContent = texto(
      "plataforma.suscripciones_csv_resumen_import",
      {
        total: resumen.total ?? 0,
        creados: resumen.creados ?? 0,
        convertidos: resumen.convertidos ?? 0,
        duplicados: resumen.duplicados ?? 0,
        omitidos: resumen.omitidos ?? 0,
        errores: resumen.errores ?? 0,
      },
    );
    const org = datos.organizacion || {};
    configurarDescargaEnlaces(
      descargarEnlaces,
      org.id,
      resultadoEnlaces.length,
    );
    resultado.hidden = false;
  }

  if (vistaFiltros) {
    vistaFiltros.addEventListener("click", (evento) => {
      const origen = evento.target instanceof Element ? evento.target : null;
      const btn = origen ? origen.closest("[data-csv-filtro]") : null;
      if (!btn) return;
      previewFiltro = btn.dataset.csvFiltro || "todos";
      previewPagina = 1;
      actualizarBotonesFiltroPreview();
      pintarPaginaPreview();
    });
  }
  if (vistaAnterior) {
    vistaAnterior.addEventListener("click", () => {
      if (previewPagina > 1) {
        previewPagina -= 1;
        pintarPaginaPreview();
      }
    });
  }
  if (vistaSiguiente) {
    vistaSiguiente.addEventListener("click", () => {
      const totalPaginas = Math.max(
        1,
        Math.ceil(filasPreviewFiltradas().length / CSV_FILAS_POR_PAGINA),
      );
      if (previewPagina < totalPaginas) {
        previewPagina += 1;
        pintarPaginaPreview();
      }
    });
  }
  if (resultadoAnterior) {
    resultadoAnterior.addEventListener("click", () => {
      if (resultadoPagina > 1) {
        resultadoPagina -= 1;
        pintarPaginaResultado();
      }
    });
  }
  if (resultadoSiguiente) {
    resultadoSiguiente.addEventListener("click", () => {
      const totalPaginas = Math.max(
        1,
        Math.ceil(resultadoEnlaces.length / CSV_FILAS_POR_PAGINA),
      );
      if (resultadoPagina < totalPaginas) {
        resultadoPagina += 1;
        pintarPaginaResultado();
      }
    });
  }
  conectarSaltoLocal(
    vistaSalto,
    vistaIr,
    () => Math.ceil(filasPreviewFiltradas().length / CSV_FILAS_POR_PAGINA),
    (pagina) => {
      if (pagina === previewPagina) return;
      previewPagina = pagina;
      pintarPaginaPreview();
    },
    () => previewPagina,
  );
  conectarSaltoLocal(
    resultadoSalto,
    resultadoIr,
    () => Math.ceil(resultadoEnlaces.length / CSV_FILAS_POR_PAGINA),
    (pagina) => {
      if (pagina === resultadoPagina) return;
      resultadoPagina = pagina;
      pintarPaginaResultado();
    },
    () => resultadoPagina,
  );

  if (form && selectOrg && inputFile && btnPreview && btnConfirm) {
    [selectOrg, inputFile, checkExentos].forEach((campo) => {
      if (!campo) return;
      campo.addEventListener("change", () => {
        invalidarVistaPrevia();
        mostrarError("");
        mostrarEstado(estadoNodo, "");
      });
    });

    form.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      if (enviandoPreview || enviandoImportacion) return;
      const orgId = Number(selectOrg.value);
      const archivo =
        inputFile.files && inputFile.files[0] ? inputFile.files[0] : null;
      if (!Number.isInteger(orgId) || orgId <= 0) {
        mostrarError(texto("plataforma.suscripciones_csv_elige_organizacion"));
        enfocarOrg();
        return;
      }
      if (!archivo) {
        mostrarError(texto("plataforma.suscripciones_csv_elige_archivo"));
        inputFile.focus();
        return;
      }
      const convertirExentos = Boolean(checkExentos && checkExentos.checked);
      enviandoPreview = true;
      bloquear(btnPreview, true);
      mostrarError("");
      mostrarEstado(
        estadoNodo,
        texto("plataforma.suscripciones_csv_revisando"),
      );
      try {
        const respuesta = await enviarCsv(
          urlOrg(orgId, "/csv/preview"),
          archivo,
          convertirExentos,
          "plataforma.suscripciones_csv_error_revision",
        );
        if (respuesta.recargando) {
          invalidarVistaPrevia();
          return;
        }
        if (!respuesta.ok) {
          invalidarVistaPrevia();
          mostrarError(respuesta.detail);
          mostrarEstado(estadoNodo, "");
          return;
        }
        const datos = respuesta.data || {};
        renderPreview(datos);
        vistaPrevia = {
          orgId,
          convertir: convertirExentos,
          archivo: await firmaArchivo(archivo),
        };
        vistaValida = Boolean(datos.puede_importar);
        btnConfirm.disabled = !vistaValida;
        mostrarEstado(estadoNodo, "");
        const tituloVista = document.getElementById(
          "suscripciones-csv-vista-titulo",
        );
        if (typeof irAlResultado === "function")
          irAlResultado(tituloVista || vista, { enfocar: true });
      } finally {
        enviandoPreview = false;
        bloquear(btnPreview, false);
      }
    });

    btnConfirm.addEventListener("click", async () => {
      if (enviandoPreview || enviandoImportacion) return;
      const orgId = Number(selectOrg.value);
      const archivo =
        inputFile.files && inputFile.files[0] ? inputFile.files[0] : null;
      if (!Number.isInteger(orgId) || orgId <= 0 || !archivo) {
        invalidarVistaPrevia();
        mostrarError(texto("plataforma.suscripciones_csv_elige_archivo"));
        return;
      }
      const convertirExentos = Boolean(checkExentos && checkExentos.checked);
      enviandoImportacion = true;
      bloquear(btnConfirm, true);
      bloquear(btnPreview, true);
      inputFile.disabled = true;
      mostrarError("");
      mostrarEstado(
        estadoNodo,
        texto("plataforma.suscripciones_csv_importando"),
      );
      try {
        const firmaActual = await firmaArchivo(archivo);
        if (
          !vistaValida ||
          !vistaPrevia ||
          vistaPrevia.orgId !== orgId ||
          vistaPrevia.convertir !== convertirExentos ||
          vistaPrevia.archivo !== firmaActual
        ) {
          invalidarVistaPrevia();
          mostrarError(texto("plataforma.suscripciones_csv_revisar_primero"));
          return;
        }
        const respuesta = await enviarCsv(
          urlOrg(orgId, "/csv/importar"),
          archivo,
          convertirExentos,
          "plataforma.suscripciones_csv_error_importar",
        );
        if (respuesta.recargando) {
          invalidarVistaPrevia();
          return;
        }
        if (!respuesta.ok) {
          invalidarVistaPrevia();
          mostrarError(respuesta.detail);
          mostrarEstado(estadoNodo, "");
          return;
        }
        const datos = respuesta.data || {};
        renderResultado(datos);
        vistaValida = false;
        btnConfirm.disabled = true;
        if (vista) vista.hidden = true;
        mostrarEstado(estadoNodo, "");
        const tituloResultado = document.getElementById(
          "suscripciones-csv-resultado-titulo",
        );
        if (typeof irAlResultado === "function")
          irAlResultado(tituloResultado || resultado, { enfocar: true });
      } finally {
        enviandoImportacion = false;
        bloquear(btnPreview, false);
        inputFile.disabled = false;
        btnConfirm.disabled = !vistaValida;
      }
    });
  }

  const dialogoAbierto = () =>
    Boolean(
      dialogo &&
      (typeof dialogo.open === "boolean"
        ? dialogo.open
        : dialogo.hasAttribute("open")),
    );

  function actualizarDescargaDialogo(orgId, total) {
    configurarDescargaEnlaces(dialogoDescargar, orgId, total);
  }

  async function cargarEnlacesOrganizacion(orgId, orgNombre, opciones = {}) {
    if (!dialogo) return;
    const peticion = ++peticionEnlaces;
    const pagina = Math.max(1, Number(opciones.pagina || 1));
    const q = String(
      opciones.q !== undefined
        ? opciones.q
        : dialogoBuscar
          ? dialogoBuscar.value
          : "",
    ).trim();
    const estado = String(
      opciones.estado !== undefined
        ? opciones.estado
        : dialogoEstadoSelect
          ? dialogoEstadoSelect.value
          : "",
    ).trim();
    enlacesOrgId = Number(orgId);
    enlacesOrgNombre = orgNombre || enlacesOrgNombre;
    enlacesPagina = pagina;

    limpiarTemporizadoresCopiado();
    if (dialogoResumen) dialogoResumen.textContent = enlacesOrgNombre || "";
    mostrarError("", dialogoError);
    if (dialogoVacio) dialogoVacio.hidden = true;
    if (dialogoFilas) dialogoFilas.replaceChildren();
    if (dialogoPaginador) dialogoPaginador.hidden = true;
    mostrarEstado(
      dialogoEstado,
      texto("plataforma.suscripciones_csv_enlaces_cargando"),
    );

    const endpoint = urlOrg(orgId, "/enlaces");
    if (!endpoint) return;
    const params = new URLSearchParams();
    params.set("pagina", String(pagina));
    params.set("por_pagina", String(CSV_FILAS_POR_PAGINA));
    if (q) params.set("q", q);
    if (estado) params.set("estado", estado);

    const lectura = await peticionJson(
      `${endpoint}?${params.toString()}`,
      { headers: { Accept: "application/json" }, credentials: "same-origin" },
      "plataforma.suscripciones_csv_enlaces_error",
      "suscripciones_csv_enlaces_red",
    );
    if (peticion !== peticionEnlaces || !dialogoAbierto()) return;
    if (lectura.recargando) {
      mostrarEstado(dialogoEstado, "");
      return;
    }
    if (!lectura.ok) {
      mostrarEstado(dialogoEstado, "");
      mostrarError(lectura.detail, dialogoError);
      return;
    }
    const datos = lectura.data || {};
    mostrarEstado(dialogoEstado, "");
    const enlaces = Array.isArray(datos.enlaces) ? datos.enlaces : [];
    const origenPublico = datos.origen_publico || "";
    const totalOrg = Number(datos.total ?? enlaces.length);
    const totalFiltrados = Number(datos.total_filtrados ?? enlaces.length);
    enlacesPagina = Math.max(1, Number(datos.pagina || pagina));
    enlacesTotalPaginas = Math.max(1, Number(datos.total_paginas || 1));

    if (dialogoResumen) {
      dialogoResumen.textContent =
        q || estado || totalOrg > CSV_FILAS_POR_PAGINA
          ? texto("plataforma.suscripciones_csv_enlaces_resumen_total", {
              organizacion: enlacesOrgNombre,
              filtrados: totalFiltrados,
              total: totalOrg,
            })
          : enlacesOrgNombre;
    }
    if (dialogoFilas) {
      const fragmento = document.createDocumentFragment();
      for (const item of enlaces) {
        fragmento.appendChild(
          pintarFilaEnlace(item, {
            tipoEstado: "suscripcion",
            conPrecio: true,
            errorId: "dialogo-enlaces-organizacion-error",
            origenPublico,
          }),
        );
      }
      dialogoFilas.replaceChildren(fragmento);
    }
    actualizarDescargaDialogo(Number(orgId), totalOrg);
    if (dialogoVacio) {
      dialogoVacio.textContent =
        q || estado
          ? texto("plataforma.suscripciones_csv_enlaces_sin_filtro")
          : texto("plataforma.suscripciones_csv_enlaces_vacio");
      dialogoVacio.hidden = enlaces.length > 0;
    }
    actualizarPaginadorLocal(
      dialogoPaginador,
      dialogoAnterior,
      dialogoSiguiente,
      dialogoPaginaTexto,
      enlacesPagina,
      enlacesTotalPaginas,
      dialogoSalto,
      dialogoIr,
    );
  }

  function alCerrarDialogo() {
    if (cierreProcesado) return;
    cierreProcesado = true;
    peticionEnlaces += 1;
    clearTimeout(enlacesTemporizador);
    limpiarTemporizadoresCopiado();
    const destino = botonEnlaces;
    botonEnlaces = null;
    if (destino && destino.isConnected) destino.focus({ preventScroll: true });
  }

  function cerrarDialogo() {
    if (!dialogo) return;
    if (typeof dialogo.close === "function" && dialogoAbierto()) {
      dialogo.close();
    } else {
      dialogo.removeAttribute("open");
      alCerrarDialogo();
    }
  }

  if (dialogo) dialogo.addEventListener("close", alCerrarDialogo);
  if (dialogoCerrar) dialogoCerrar.addEventListener("click", cerrarDialogo);
  if (dialogoCancelar) dialogoCancelar.addEventListener("click", cerrarDialogo);
  if (dialogoFiltros) {
    dialogoFiltros.addEventListener("submit", (evento) => {
      evento.preventDefault();
      if (!enlacesOrgId) return;
      void cargarEnlacesOrganizacion(enlacesOrgId, enlacesOrgNombre, {
        pagina: 1,
      });
    });
  }
  if (dialogoBuscar) {
    dialogoBuscar.addEventListener("input", () => {
      clearTimeout(enlacesTemporizador);
      enlacesTemporizador = setTimeout(() => {
        if (!enlacesOrgId || !dialogoAbierto()) return;
        void cargarEnlacesOrganizacion(enlacesOrgId, enlacesOrgNombre, {
          pagina: 1,
        });
      }, 250);
    });
  }
  if (dialogoEstadoSelect) {
    dialogoEstadoSelect.addEventListener("change", () => {
      if (!enlacesOrgId || !dialogoAbierto()) return;
      void cargarEnlacesOrganizacion(enlacesOrgId, enlacesOrgNombre, {
        pagina: 1,
      });
    });
  }
  if (dialogoAnterior) {
    dialogoAnterior.addEventListener("click", () => {
      if (!enlacesOrgId || enlacesPagina <= 1) return;
      void cargarEnlacesOrganizacion(enlacesOrgId, enlacesOrgNombre, {
        pagina: enlacesPagina - 1,
      });
    });
  }
  if (dialogoSiguiente) {
    dialogoSiguiente.addEventListener("click", () => {
      if (!enlacesOrgId || enlacesPagina >= enlacesTotalPaginas) return;
      void cargarEnlacesOrganizacion(enlacesOrgId, enlacesOrgNombre, {
        pagina: enlacesPagina + 1,
      });
    });
  }
  conectarSaltoLocal(
    dialogoSalto,
    dialogoIr,
    () => enlacesTotalPaginas,
    (pagina) => {
      if (!enlacesOrgId || pagina === enlacesPagina) return;
      void cargarEnlacesOrganizacion(enlacesOrgId, enlacesOrgNombre, {
        pagina,
      });
    },
    () => enlacesPagina,
  );

  document.addEventListener("click", async (evento) => {
    const origenEvento =
      evento.target instanceof Element ? evento.target : null;
    const boton = origenEvento
      ? origenEvento.closest(
          'button[data-suscripcion-csv-accion="enlaces-organizacion"]',
        )
      : null;
    if (!boton || !dialogo) return;
    const orgId = Number(boton.dataset.orgId);
    if (!Number.isInteger(orgId) || orgId <= 0) return;
    botonEnlaces = boton;
    cierreProcesado = false;
    clearTimeout(enlacesTemporizador);
    if (dialogoBuscar) dialogoBuscar.value = "";
    if (dialogoEstadoSelect) dialogoEstadoSelect.value = "";
    actualizarDescargaDialogo(orgId, 0);
    if (typeof dialogo.showModal === "function") {
      if (!dialogoAbierto()) dialogo.showModal();
    } else {
      dialogo.setAttribute("open", "");
    }
    if (dialogoCerrar) dialogoCerrar.focus();
    await cargarEnlacesOrganizacion(orgId, boton.dataset.orgNombre || "", {
      pagina: 1,
      q: "",
      estado: "",
    });
  });
})();
