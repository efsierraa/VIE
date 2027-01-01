// Administración de soporte: lista los reportes con sus adjuntos y reintenta
// la publicación en GitHub cuando quedó pendiente o falló.
(() => {
  const lista = document.getElementById("admin-soporte-lista");
  if (!lista) return;

  const cajaEstado = document.getElementById("admin-soporte-estado");

  function anunciar(texto) {
    if (cajaEstado) cajaEstado.textContent = texto;
  }

  const CLAVE_ESTADO = {
    pendiente: "js.soporte.estado_pendiente",
    enviado: "js.soporte.estado_enviado",
    error: "js.soporte.estado_error",
  };
  const CLAVE_TIPO = {
    error: "js.soporte.tipo_error",
    sugerencia: "js.soporte.tipo_sugerencia",
    otro: "js.soporte.tipo_otro",
  };
  function etiquetaEstado(estado) {
    const clave = CLAVE_ESTADO[estado];
    return clave ? window.tSeguro(clave) : estado || "—";
  }
  function etiquetaTipo(kind) {
    const clave = CLAVE_TIPO[kind];
    return clave ? window.tSeguro(clave) : kind || "—";
  }

  const LOCALE =
    typeof window.localeDeIdioma === "function"
      ? window.localeDeIdioma()
      : "es-CO";
  const FORMATO_ENTERO = new Intl.NumberFormat(LOCALE, {
    maximumFractionDigits: 0,
    useGrouping: false,
  });
  const FORMATO_NUMERO = new Intl.NumberFormat(LOCALE, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
    useGrouping: false,
  });
  const ZONA_RESPALDO = "America/Bogota";
  let zonaSolicitadaCache = "";
  let formatoFechaCache = null;
  let avisadoSinZona = false;
  let avisadoZonaInvalida = false;

  function crearFormato(zona) {
    try {
      return new Intl.DateTimeFormat(LOCALE, {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
        timeZone: zona,
      });
    } catch (err) {
      return null;
    }
  }

  function formatoFecha() {
    const zona =
      typeof window.zonaHorariaDePagina === "function"
        ? window.zonaHorariaDePagina()
        : "";
    let efectiva = zona || ZONA_RESPALDO;
    if (!zona && !avisadoSinZona) {
      avisadoSinZona = true;
      console.warn("zona horaria de página no disponible; se usa " + efectiva);
    }
    if (formatoFechaCache && zonaSolicitadaCache === efectiva)
      return formatoFechaCache;
    let formato = crearFormato(efectiva);
    if (!formato) {
      if (!avisadoZonaInvalida) {
        avisadoZonaInvalida = true;
        console.warn(
          "zona horaria no válida en soporte; se usa " + ZONA_RESPALDO,
        );
      }
      efectiva = ZONA_RESPALDO;
      formato = crearFormato(efectiva);
    }
    formatoFechaCache = formato;
    zonaSolicitadaCache = zona || efectiva;
    return formatoFechaCache;
  }

  function formatearFecha(valor) {
    if (!valor) return "—";
    const texto = /(?:z|[+-]\d{2}:?\d{2})$/i.test(valor) ? valor : valor + "Z";
    const fecha = new Date(texto);
    if (Number.isNaN(fecha.getTime())) return valor;
    const formato = formatoFecha();
    return formato ? formato.format(fecha) : valor;
  }

  function formatearTamano(bytes) {
    const numero = Number(bytes) || 0;
    if (numero < 1024) return FORMATO_ENTERO.format(numero) + " B";
    if (numero < 1024 * 1024)
      return FORMATO_NUMERO.format(numero / 1024) + " KB";
    return FORMATO_NUMERO.format(numero / (1024 * 1024)) + " MB";
  }

  function crearChip(texto, clase) {
    const chip = document.createElement("span");
    chip.className = "chip " + clase;
    chip.textContent = texto;
    return chip;
  }

  function crearEnlaceIssue(url) {
    const enlace = document.createElement("a");
    enlace.className = "button secundario soporte-issue";
    enlace.href = url;
    enlace.target = "_blank";
    enlace.rel = "noopener";
    enlace.textContent = window.tSeguro("js.soporte.ver_issue");
    return enlace;
  }

  function crearAdjunto(adjunto) {
    const figura = document.createElement("figure");
    figura.className = "soporte-adjunto";
    const url = typeof adjunto.url === "string" ? adjunto.url : "";
    const mime = typeof adjunto.mime === "string" ? adjunto.mime : "";
    const nombre =
      adjunto.filename || window.tSeguro("js.soporte.adjunto_nombre");

    if (url && mime.startsWith("image/")) {
      const enlace = document.createElement("a");
      enlace.href = url;
      enlace.dataset.ampliarImagen = "";
      enlace.dataset.imagenAlt = nombre;
      const imagen = document.createElement("img");
      imagen.className = "soporte-miniatura";
      imagen.src = url;
      imagen.alt = nombre;
      imagen.loading = "lazy";
      enlace.append(imagen);
      figura.append(enlace);
    } else if (url && mime.startsWith("video/")) {
      const video = document.createElement("video");
      video.className = "soporte-video";
      video.controls = true;
      video.preload = "metadata";
      video.src = url;
      figura.append(video);
    }

    const pie = document.createElement("figcaption");
    if (url) {
      const descarga = document.createElement("a");
      descarga.href = url;
      descarga.download = nombre;
      descarga.textContent = nombre;
      pie.append(descarga);
    } else {
      pie.textContent = nombre;
    }
    const tamano = document.createElement("small");
    tamano.textContent = " · " + formatearTamano(adjunto.size);
    pie.append(tamano);
    figura.append(pie);
    return figura;
  }

  function crearReporte(reporte) {
    const articulo = document.createElement("article");
    articulo.className = "card soporte-reporte";
    articulo.dataset.uuid = reporte.uuid || "";

    const cabecera = document.createElement("div");
    cabecera.className = "soporte-reporte-cabecera";
    const chipEstado = crearChip(
      etiquetaEstado(reporte.status),
      "status-" + (reporte.status || ""),
    );
    chipEstado.classList.add("soporte-estado");
    cabecera.append(
      chipEstado,
      crearChip(etiquetaTipo(reporte.kind), "tipo-" + (reporte.kind || "")),
    );
    articulo.append(cabecera);

    const titulo = document.createElement("h2");
    titulo.textContent =
      reporte.title || window.tSeguro("js.soporte.sin_titulo");
    articulo.append(titulo);

    const meta = document.createElement("p");
    meta.className = "soporte-meta";
    const partes = [];
    const autor = document.createElement("span");
    autor.textContent =
      (reporte.username || "—") + " · " + (reporte.role || "—");
    partes.push(autor);
    const conjunto = document.createElement("span");
    conjunto.textContent =
      reporte.conjunto || window.tSeguro("js.soporte.sin_conjunto");
    partes.push(conjunto);
    const tiempo = document.createElement("time");
    if (reporte.created_at) tiempo.dateTime = reporte.created_at;
    tiempo.textContent = formatearFecha(reporte.created_at);
    partes.push(tiempo);
    const pantalla = document.createElement("span");
    pantalla.textContent =
      window.tSeguro("js.soporte.pantalla") + (reporte.page_url || "—");
    partes.push(pantalla);
    const version = document.createElement("span");
    version.textContent =
      window.tSeguro("js.soporte.version") + (reporte.app_version || "—");
    partes.push(version);
    partes.forEach((parte, indice) => {
      if (indice) meta.append(" · ");
      meta.append(parte);
    });
    articulo.append(meta);

    const descripcion = document.createElement("p");
    descripcion.className = "soporte-descripcion";
    descripcion.textContent = reporte.description || "";
    articulo.append(descripcion);

    if (reporte.error) {
      const fallo = document.createElement("p");
      fallo.className = "soporte-fallo";
      fallo.textContent =
        window.tSeguro("js.soporte.ultimo_fallo") + reporte.error;
      articulo.append(fallo);
    }

    const adjuntos = Array.isArray(reporte.adjuntos) ? reporte.adjuntos : [];
    if (adjuntos.length) {
      const galeria = document.createElement("div");
      galeria.className = "soporte-adjuntos";
      adjuntos.forEach((adjunto) => galeria.append(crearAdjunto(adjunto)));
      articulo.append(galeria);
    }

    const acciones = document.createElement("div");
    acciones.className = "soporte-acciones";
    if (reporte.issue_url) acciones.append(crearEnlaceIssue(reporte.issue_url));
    if (reporte.status === "pendiente" || reporte.status === "error") {
      const boton = document.createElement("button");
      boton.type = "button";
      boton.className = "secundario soporte-reintentar";
      boton.textContent = window.tSeguro("js.soporte.reintentar");
      boton.addEventListener("click", () =>
        reintentar(reporte.uuid, articulo, boton),
      );
      acciones.append(boton);
    }
    articulo.append(acciones);

    return articulo;
  }

  const REPORTES_POR_PAGINA = 20;
  let reportesTodos = [];
  let paginaReportes = 1;
  const paginador = document.getElementById("admin-soporte-paginador");
  const botonAnterior = document.getElementById("admin-soporte-anterior");
  const botonSiguiente = document.getElementById("admin-soporte-siguiente");
  const paginaTexto = document.getElementById("admin-soporte-pagina");
  const bloqueSalto = document.getElementById("admin-soporte-salto-bloque");
  const campoSalto = document.getElementById("admin-soporte-salto");
  const botonIr = document.getElementById("admin-soporte-ir");

  function totalPaginasReportes() {
    return Math.max(1, Math.ceil(reportesTodos.length / REPORTES_POR_PAGINA));
  }

  function pintarPaginaReportes() {
    const paginas = totalPaginasReportes();
    paginaReportes = Math.min(Math.max(1, paginaReportes), paginas);
    lista.textContent = "";
    if (!reportesTodos.length) {
      const vacio = document.createElement("p");
      vacio.className = "hint";
      vacio.textContent = window.tSeguro("js.soporte.sin_reportes");
      lista.append(vacio);
    } else {
      const inicio = (paginaReportes - 1) * REPORTES_POR_PAGINA;
      for (const reporte of reportesTodos.slice(
        inicio,
        inicio + REPORTES_POR_PAGINA,
      )) {
        lista.append(crearReporte(reporte));
      }
    }
    if (!paginador) return;
    paginador.hidden = paginas <= 1;
    if (bloqueSalto) bloqueSalto.hidden = paginas <= 2;
    if (paginaTexto) {
      paginaTexto.textContent = window.tSeguro("comun.pagina_de", {
        pagina: paginaReportes,
        total: paginas,
      });
    }
    if (botonAnterior) botonAnterior.disabled = paginaReportes <= 1;
    if (botonSiguiente) botonSiguiente.disabled = paginaReportes >= paginas;
    if (campoSalto) {
      campoSalto.max = String(paginas);
      if (document.activeElement !== campoSalto) {
        campoSalto.value = String(paginaReportes);
      }
      campoSalto.disabled = paginas <= 1;
    }
    if (botonIr) botonIr.disabled = paginas <= 1;
  }

  function pintarReportes(reportes) {
    reportesTodos = Array.isArray(reportes) ? reportes : [];
    paginaReportes = 1;
    pintarPaginaReportes();
  }

  function irAPaginaReportes() {
    if (!campoSalto) return;
    const texto = campoSalto.value.trim();
    if (!texto) {
      campoSalto.value = String(paginaReportes);
      return;
    }
    const bruto = Number(texto);
    if (!Number.isFinite(bruto) || !Number.isInteger(bruto) || bruto < 1) {
      campoSalto.value = String(paginaReportes);
      return;
    }
    const destino = Math.min(bruto, totalPaginasReportes());
    campoSalto.value = String(destino);
    if (destino === paginaReportes) return;
    paginaReportes = destino;
    pintarPaginaReportes();
  }

  function conectarSalto(campo, boton, ir) {
    if (!campo || !boton) return;
    boton.addEventListener("click", ir);
    campo.addEventListener("keydown", (evento) => {
      if (evento.key !== "Enter") return;
      evento.preventDefault();
      ir();
    });
  }

  if (botonAnterior) {
    botonAnterior.addEventListener("click", () => {
      if (paginaReportes <= 1) return;
      paginaReportes -= 1;
      pintarPaginaReportes();
    });
  }
  if (botonSiguiente) {
    botonSiguiente.addEventListener("click", () => {
      if (paginaReportes >= totalPaginasReportes()) return;
      paginaReportes += 1;
      pintarPaginaReportes();
    });
  }
  conectarSalto(campoSalto, botonIr, irAPaginaReportes);

  function actualizarReporte(articulo, datos) {
    const estado = datos.estado || datos.status;
    const reporte = reportesTodos.find(
      (item) => item.uuid === articulo.dataset.uuid,
    );
    if (reporte) {
      if (estado) reporte.status = estado;
      if (datos.issue_url) reporte.issue_url = datos.issue_url;
      if (datos.error !== undefined) reporte.error = datos.error;
    }
    if (estado) {
      const chip = articulo.querySelector(".soporte-estado");
      if (chip) {
        chip.textContent = etiquetaEstado(estado);
        chip.className = "chip soporte-estado status-" + estado;
      }
    }

    if (datos.issue_url) {
      let enlace = articulo.querySelector(".soporte-issue");
      if (enlace) {
        enlace.href = datos.issue_url;
      } else {
        enlace = crearEnlaceIssue(datos.issue_url);
        let acciones = articulo.querySelector(".soporte-acciones");
        if (!acciones) {
          acciones = document.createElement("div");
          acciones.className = "soporte-acciones";
          articulo.append(acciones);
        }
        acciones.prepend(enlace);
      }
    }

    let fallo = articulo.querySelector(".soporte-fallo");
    if (datos.error) {
      if (!fallo) {
        fallo = document.createElement("p");
        fallo.className = "soporte-fallo";
        const acciones = articulo.querySelector(".soporte-acciones");
        if (acciones) articulo.insertBefore(fallo, acciones);
        else articulo.append(fallo);
      }
      fallo.textContent =
        window.tSeguro("js.soporte.ultimo_fallo") + datos.error;
    } else if (fallo) {
      fallo.remove();
    }

    const boton = articulo.querySelector(".soporte-reintentar");
    if (boton && estado === "enviado") boton.remove();
    anunciar(window.tSeguro("js.soporte.actualizado"));
  }

  async function reintentar(uuid, articulo, boton) {
    if (!uuid) return;
    const etiqueta = boton.textContent;
    boton.disabled = true;
    boton.textContent = window.tSeguro("js.soporte.reintentando");
    try {
      const respuesta = await fetch(
        "/api/admin/feedback/" + encodeURIComponent(uuid) + "/reintentar",
        { method: "POST" },
      );
      const cuerpo = await leerJson(respuesta);
      if (!respuesta.ok || !cuerpo.ok) {
        alert(cuerpo.detail || window.tSeguro("js.soporte.no_reintentar"));
        return;
      }
      actualizarReporte(articulo, cuerpo);
    } catch {
      alert(
        window.tSeguro("js.soporte.no_reintentar_red", {
          conexion: AVISO_SIN_CONEXION,
        }),
      );
    } finally {
      if (boton.isConnected) {
        boton.disabled = false;
        boton.textContent = etiqueta;
      }
    }
  }

  async function cargarReportes() {
    anunciar(window.tSeguro("admin_soporte.cargando"));
    try {
      const respuesta = await fetch("/api/admin/feedback");
      const cuerpo = await leerJson(respuesta);
      if (!respuesta.ok || !cuerpo.ok) {
        anunciar("");
        alert(cuerpo.detail || window.tSeguro("js.soporte.no_cargar"));
        return;
      }
      const reportes = Array.isArray(cuerpo.reportes) ? cuerpo.reportes : [];
      pintarReportes(reportes);
      const total = reportes.length;
      anunciar(
        total
          ? window.tSeguro(
              total === 1 ? "js.soporte.total_1" : "js.soporte.total_n",
              { n: FORMATO_ENTERO.format(total) },
            )
          : "",
      );
    } catch {
      anunciar("");
      alert(
        window.tSeguro("js.soporte.no_cargar_red", {
          conexion: AVISO_SIN_CONEXION,
        }),
      );
    }
  }

  cargarReportes();
})();
