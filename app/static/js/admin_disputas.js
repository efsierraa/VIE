// Centro de disputas de administración (#281): abre el expediente de un caso,
// carga su detalle por API y confirma el lado de portería con la lógica de
// resolución a dos partes. Construye el DOM con createElement/textContent.
(function () {
  "use strict";

  const drawer = document.getElementById("drawer-disputa");
  if (!drawer) return;

  const cuerpo = document.getElementById("drawer-cuerpo");
  const esqueleto = document.getElementById("drawer-esqueleto");
  const cargando = document.getElementById("drawer-cargando");
  const errorCaja = document.getElementById("drawer-error");
  const errorTexto = document.getElementById("drawer-error-texto");
  const reintentar = document.getElementById("drawer-reintentar");
  const accionError = document.getElementById("drawer-accion-error");
  const aviso = document.getElementById("drawer-aviso");
  const contenido = document.getElementById("drawer-contenido");
  const pie = document.getElementById("drawer-pie");
  const pieNota = document.getElementById("drawer-pie-nota");
  const tituloDrawer = document.getElementById("drawer-titulo");
  const tituloRef = document.getElementById("drawer-ref");
  const tituloDestino = document.getElementById("drawer-destino");
  const chipDrawer = document.getElementById("drawer-chip");
  const resumenDrawer = document.getElementById("drawer-resumen");
  const enlaceHistorial = document.getElementById("drawer-historial-enlace");
  const confirmarPorteria = document.getElementById("confirmar-porteria");
  const cerrarArriba = document.getElementById("cerrar-drawer");
  const cerrarAbajo = document.getElementById("cerrar-drawer-abajo");
  const dialogoConfirmar = document.getElementById("dialogo-confirmar-disputa");
  const confirmarCancelar = document.getElementById("confirmar-cancelar");
  const confirmarAceptar = document.getElementById("confirmar-aceptar");
  const confirmarContexto = document.getElementById(
    "confirmar-disputa-contexto",
  );
  const confirmarExonera = document.getElementById("confirmar-disputa-exonera");
  const anuncioPagina = document.getElementById("disputas-anuncio");
  if (!cuerpo || !esqueleto || !contenido || !pie) return;

  const NS_SVG = "http://www.w3.org/2000/svg";
  const URLS = {
    detalle: drawer.dataset.urlDetalle || "",
    resolver: drawer.dataset.urlResolver || "",
    foto: drawer.dataset.urlFoto || "",
    documentoFoto: drawer.dataset.urlDocumentoFoto || "",
    historial: drawer.dataset.urlHistorial || "",
  };

  function urlConUuid(plantilla, uuid) {
    return String(plantilla || "").replace("{uuid}", encodeURIComponent(uuid));
  }
  const ICONOS = {
    check: [{ tag: "path", attrs: { d: "M20 6 9 17l-5-5" } }],
    circulo: [{ tag: "circle", attrs: { cx: "12", cy: "12", r: "9" } }],
    reloj: [
      { tag: "circle", attrs: { cx: "12", cy: "12", r: "9" } },
      { tag: "path", attrs: { d: "M12 7v5l3 2" } },
    ],
    alerta: [
      { tag: "path", attrs: { d: "M12 3 2.5 20h19L12 3Z" } },
      { tag: "path", attrs: { d: "M12 9v5" } },
      { tag: "path", attrs: { d: "M12 17h.01" } },
    ],
    porteria: [
      { tag: "path", attrs: { d: "M3 21V8l9-5 9 5v13" } },
      { tag: "path", attrs: { d: "M9 21v-6h6v6" } },
    ],
    residente: [
      { tag: "circle", attrs: { cx: "12", cy: "8", r: "4" } },
      { tag: "path", attrs: { d: "M4 21c0-4 4-6 8-6s8 2 8 6" } },
    ],
    paquete: [
      { tag: "path", attrs: { d: "M21 8 12 3 3 8l9 5 9-5Z" } },
      { tag: "path", attrs: { d: "M3 8v8l9 5 9-5V8" } },
      { tag: "path", attrs: { d: "M12 13v8" } },
    ],
  };

  function icono(nombre) {
    const svg = document.createElementNS(NS_SVG, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const partes = ICONOS[nombre] || [];
    partes.forEach((parte) => {
      const nodo = document.createElementNS(NS_SVG, parte.tag);
      Object.keys(parte.attrs || {}).forEach((clave) => {
        nodo.setAttribute(clave, parte.attrs[clave]);
      });
      svg.appendChild(nodo);
    });
    return svg;
  }

  function texto(clave, parametros) {
    if (typeof window.tSeguro === "function")
      return window.tSeguro(clave, parametros);
    if (typeof window.t === "function") return window.t(clave, parametros);
    if (typeof console !== "undefined" && console.warn) {
      console.warn("i18n_sin_catalogo", clave);
    }
    return clave;
  }

  function crear(tag, clase, contenidoTexto) {
    const nodo = document.createElement(tag);
    if (clase) nodo.className = clase;
    if (contenidoTexto !== undefined && contenidoTexto !== null) {
      nodo.textContent = String(contenidoTexto);
    }
    return nodo;
  }

  function anadir(padre, ...hijos) {
    hijos.forEach((hijo) => {
      if (hijo === null || hijo === undefined) return;
      if (typeof hijo === "string")
        padre.appendChild(document.createTextNode(hijo));
      else padre.appendChild(hijo);
    });
    return padre;
  }

  function leerRespuesta(respuesta) {
    if (typeof window.leerJson === "function")
      return window.leerJson(respuesta);
    return respuesta.json().catch(() => ({}));
  }

  function detalleDeError(j) {
    return j && typeof j.detail === "string" ? j.detail.trim() : "";
  }

  const ESTADOS_CASO = {
    resuelta: "disputas.estado_resuelta",
    faltan_ambas: "disputas.estado_faltan_ambas",
    falta_porteria: "disputas.estado_falta_porteria",
    falta_residente: "disputas.estado_falta_residente",
    falta_cierre: "disputas.estado_falta_cierre",
  };

  function estadoCasoDe(caso) {
    if (caso.resuelta_at) return "resuelta";
    if (!caso.resuelta_porteria && !caso.resuelta_residente)
      return "faltan_ambas";
    if (!caso.resuelta_porteria) return "falta_porteria";
    if (!caso.resuelta_residente) return "falta_residente";
    return "falta_cierre";
  }

  function estadoVisibleDe(caso) {
    if (
      caso &&
      typeof caso.estado_caso === "string" &&
      ESTADOS_CASO[caso.estado_caso]
    ) {
      return caso.estado_caso;
    }
    return estadoCasoDe(caso || {});
  }

  const CHIP_METODO_ENTREGA = {
    qr: ["chip metodo-qr", "chip.entrega_qr"],
    codigo: ["chip metodo-alternativa", "chip.entrega_codigo"],
    busqueda: ["chip metodo-alternativa", "chip.entrega_busqueda"],
  };

  function chipMetodoEntrega(metodo) {
    const clave = String(metodo || "")
      .trim()
      .toLowerCase();
    const info = CHIP_METODO_ENTREGA[clave];
    if (info) return crear("span", info[0], texto(info[1]));
    if (!clave)
      return crear(
        "span",
        "chip metodo-sin-registro",
        texto("chip.entrega_sin_metodo"),
      );
    return crear(
      "span",
      "chip metodo-sin-registro",
      texto("chip.entrega_no_reconocido"),
    );
  }

  const CHIP_METODO_DOC = {
    pdf417: ["chip doc-codigo", "chip.doc_codigo"],
    qr: ["chip doc-codigo", "chip.doc_qr"],
    mrz: ["chip doc-codigo", "chip.doc_mrz"],
    foto: ["chip doc-foto", "chip.doc_foto"],
    manual: ["chip doc-manual", "chip.doc_manual"],
  };

  function chipMetodoDocumento(metodo) {
    const clave = String(metodo || "")
      .trim()
      .toLowerCase();
    if (!clave)
      return crear("span", "chip doc-manual", texto("chip.doc_sin_firma"));
    const info = CHIP_METODO_DOC[clave];
    if (info) return crear("span", info[0], texto(info[1]));
    return crear("span", "chip doc-manual", texto("chip.doc_no_reconocido"));
  }

  function referenciaDe(caso) {
    return caso.short_code || caso.destinatario || texto("disputas.sin_codigo");
  }

  function actualizarCabecera(caso) {
    if (tituloRef) tituloRef.textContent = referenciaDe(caso);
    if (tituloDestino) tituloDestino.textContent = caso.destino || "—";
    const estado = estadoVisibleDe(caso);
    let etiqueta;
    if (estado === "resuelta") {
      if (chipDrawer) chipDrawer.className = "chip status-confirmado";
      etiqueta = texto("disputas.resuelta_el", {
        fecha: caso.resuelta_at_label || "—",
      });
    } else {
      if (chipDrawer) chipDrawer.className = "chip status-disputa";
      const claveEstado = ESTADOS_CASO[estado] || ESTADOS_CASO.faltan_ambas;
      etiqueta = texto("disputas.estado_abierta") + " · " + texto(claveEstado);
    }
    if (chipDrawer) chipDrawer.textContent = etiqueta;
    if (resumenDrawer) resumenDrawer.textContent = etiqueta;
  }

  function actualizarEnlaceHistorial(caso) {
    if (!enlaceHistorial) return;
    if (!URLS.historial) {
      enlaceHistorial.href = "";
      return;
    }
    const busqueda = caso.short_code || caso.numero_guia || "";
    try {
      const url = new URL(URLS.historial, window.location.origin);
      if (busqueda) url.searchParams.set("q", busqueda);
      enlaceHistorial.href = url.pathname + url.search;
    } catch (error) {
      enlaceHistorial.href = URLS.historial;
    }
  }

  function bloqueEstadoParte(lado, confirmada) {
    const contenedor = crear("div", "parte-detalle");
    contenedor.dataset.lado = lado;
    contenedor.dataset.confirmada = confirmada ? "true" : "false";
    const nombre = crear("span", "parte-detalle-nombre");
    anadir(
      nombre,
      icono(lado === "porteria" ? "porteria" : "residente"),
      document.createTextNode(
        texto(
          lado === "porteria"
            ? "disputas.parte_porteria"
            : "disputas.parte_residente",
        ),
      ),
    );
    const estado = crear("span", "parte-detalle-estado");
    anadir(
      estado,
      icono(confirmada ? "check" : "circulo"),
      document.createTextNode(
        texto(confirmada ? "disputas.confirmo" : "disputas.pendiente"),
      ),
    );
    const ayuda = crear(
      "p",
      "hint",
      texto(
        lado === "porteria"
          ? "disputas.porteria_ayuda"
          : "disputas.residente_ayuda",
      ),
    );
    anadir(contenedor, nombre, estado, ayuda);
    return contenedor;
  }

  function seccionResolucion(caso) {
    const seccion = crear("section", "drawer-seccion");
    seccion.appendChild(crear("h3", "", texto("disputas.seccion_resolucion")));
    const partes = crear("div", "partes-detalle");
    anadir(
      partes,
      bloqueEstadoParte("porteria", Boolean(caso.resuelta_porteria)),
      bloqueEstadoParte("residente", Boolean(caso.resuelta_residente)),
    );
    anadir(
      seccion,
      partes,
      crear("p", "regla-dos-partes", texto("disputas.regla_dos_partes")),
    );
    return seccion;
  }

  function dato(etiqueta, valorNodo, ancho) {
    const envoltura = crear("div", ancho ? "ancho" : "");
    const dt = crear("dt", "", etiqueta);
    const dd = crear("dd");
    if (valorNodo instanceof Node) dd.appendChild(valorNodo);
    else dd.textContent = valorNodo;
    anadir(envoltura, dt, dd);
    return envoltura;
  }

  function seccionDatos(caso) {
    const seccion = crear("section", "drawer-seccion");
    seccion.appendChild(crear("h3", "", texto("disputas.seccion_entrega")));
    const dl = crear("dl", "datos-caso");
    const destinatario = crear("span", "", caso.destinatario || "—");
    if (caso.tercero) {
      destinatario.appendChild(document.createTextNode(" "));
      destinatario.appendChild(
        crear("span", "chip manual", texto("paquetes.no_registrado")),
      );
    }
    anadir(
      dl,
      dato(texto("disputas.dato_destinatario"), destinatario),
      dato(texto("disputas.dato_destino"), caso.destino || "—"),
      dato(texto("comun.guia"), caso.numero_guia || texto("disputas.sin_guia")),
      dato(texto("disputas.dato_telefono"), caso.celular || "—"),
      dato(texto("comun.descripcion"), caso.descripcion || "—", true),
      dato(texto("paquetes.entregado"), caso.entregado_el_label || "—"),
      dato(texto("paquetes.entrego"), caso.entrego || "—"),
    );
    seccion.appendChild(dl);
    return seccion;
  }

  function bloqueMetodo(caso) {
    const bloque = crear("div", "evidencia-bloque");
    const cabecera = crear("div", "evidencia-bloque-cabecera");
    anadir(
      cabecera,
      crear("strong", "", texto("disputas.metodo_entrega")),
      chipMetodoEntrega(caso.metodo_entrega),
    );
    anadir(
      bloque,
      cabecera,
      crear(
        "p",
        "",
        texto(caso.exonera ? "disputas.exonera_si" : "disputas.exonera_no"),
      ),
    );
    return bloque;
  }

  function bloqueDocumento(caso) {
    const bloque = crear("div", "evidencia-bloque");
    const cabecera = crear("div", "evidencia-bloque-cabecera");
    anadir(
      cabecera,
      crear("strong", "", texto("disputas.documento_reclamante")),
      chipMetodoDocumento(caso.metodo_doc),
    );
    anadir(bloque, cabecera);
    if (caso.documento) {
      anadir(
        bloque,
        crear(
          "p",
          "",
          texto("disputas.documento_evidencia", {
            documento: caso.documento,
            fecha: caso.entregado_el_label || "—",
          }),
        ),
      );
    } else {
      anadir(bloque, crear("p", "hint", texto("disputas.sin_documento")));
    }
    if (caso.doc_verificado_at) {
      const resultado = crear(
        "p",
        "cotejo-resultado" + (caso.doc_verificado_coincide ? " ok" : ""),
      );
      const valor = caso.doc_verificado_coincide
        ? texto("chip.cotejado_coincide")
        : texto("chip.cotejado_no_coincide");
      let linea = texto("disputas.cotejo_resultado", {
        fecha: caso.doc_verificado_at_label || "—",
        resultado: valor,
        formato: caso.doc_verificado_formato || "—",
        quien: caso.doc_verificado_por || "—",
      });
      if (caso.doc_verificaciones > 1) {
        linea += " " + texto("chip.veces", { veces: caso.doc_verificaciones });
      }
      const detalle = crear("span", "", linea);
      anadir(
        resultado,
        icono(caso.doc_verificado_coincide ? "check" : "alerta"),
        detalle,
      );
      bloque.appendChild(resultado);
    }
    let nota = "";
    if (caso.metodo_doc === "foto") nota = texto("chip.foto_soporte_nota");
    else if (caso.documento && !caso.doc_verificable)
      nota = texto("chip.sin_firma_nota");
    else if (caso.metodo_doc && !caso.doc_verificable)
      nota = texto("chip.evidencia_incompleta");
    if (nota) bloque.appendChild(crear("p", "hint", nota));

    const acciones = crear("div", "evidencia-acciones");
    const referencia = referenciaDe(caso);
    if (caso.foto_documento) {
      const enlace = crear("a", "small", texto("chip.ver_foto_documento"));
      enlace.href = urlConUuid(URLS.documentoFoto, caso.uuid);
      enlace.dataset.ampliarImagen = "";
      enlace.dataset.imagenAlt = texto("chip.foto_documento_alt", {
        referencia,
      });
      acciones.appendChild(enlace);
    }
    if (caso.doc_verificable) {
      const boton = crear("button", "small", texto("chip.cotejar_documento"));
      boton.type = "button";
      boton.dataset.verificarDocumento = caso.uuid;
      boton.dataset.documento = caso.documento || "";
      boton.dataset.tipo = caso.tipo_doc || "";
      boton.dataset.metodo = caso.metodo_doc || "";
      boton.dataset.contexto =
        texto("chip.contexto_paquete", {
          referencia,
          destinatario: caso.destinatario || "—",
        }) +
        (caso.destino ? " · " + caso.destino : "") +
        " · " +
        texto("chip.contexto_entregado", {
          fecha: caso.entregado_el_label || "—",
        });
      boton.setAttribute(
        "aria-label",
        texto("chip.cotejar_documento_alt", { referencia }),
      );
      acciones.appendChild(boton);
    }
    if (acciones.childElementCount) bloque.appendChild(acciones);
    return bloque;
  }

  function miniaturaVaciaPaquete() {
    const miniatura = crear("span", "foto-paquete-miniatura");
    miniatura.setAttribute("aria-hidden", "true");
    miniatura.appendChild(icono("paquete"));
    return miniatura;
  }

  function textoFotoVacia(caso) {
    return texto(
      caso.foto_expirada
        ? "paquetes.imagen_borrada"
        : "disputas.sin_foto_paquete",
    );
  }

  function mostrarFotoVacia(caso, fila, cuerpoFoto, piezas) {
    const boton = piezas && piezas.boton ? piezas.boton : null;
    const acciones = piezas && piezas.acciones ? piezas.acciones : null;
    const retencion = piezas && piezas.retencion ? piezas.retencion : null;
    const teniaFoco = Boolean(boton && document.activeElement === boton);
    if (boton) boton.remove();
    if (acciones) acciones.remove();
    const hint = retencion || crear("p", "hint");
    hint.textContent = textoFotoVacia(caso);
    if (!retencion) cuerpoFoto.appendChild(hint);
    fila.insertBefore(miniaturaVaciaPaquete(), cuerpoFoto);
    if (teniaFoco) {
      cuerpoFoto.tabIndex = -1;
      cuerpoFoto.focus({ preventScroll: true });
    }
  }

  function bloqueFoto(caso) {
    const bloque = crear("div", "evidencia-bloque");
    const fila = crear("div", "foto-paquete");
    const cuerpoFoto = crear("div", "foto-paquete-texto");
    cuerpoFoto.appendChild(crear("strong", "", texto("disputas.foto_paquete")));
    const urlFoto = caso.foto_disponible
      ? urlConUuid(URLS.foto, caso.uuid)
      : "";
    if (urlFoto) {
      const referencia = referenciaDe(caso);
      const alt = texto("paquetes.foto_paquete_alt", { referencia });
      const boton = crear("button", "foto-paquete-ampliar");
      boton.type = "button";
      boton.dataset.ampliarImagen = "";
      boton.dataset.imagenAlt = alt;
      boton.setAttribute(
        "aria-label",
        texto("disputas.ampliar_foto_alt", { referencia }),
      );
      const imagen = crear("img", "foto-paquete-img");
      imagen.alt = alt;
      boton.appendChild(imagen);
      const retencion = crear("p", "hint", texto("disputas.foto_retencion"));
      const acciones = crear("div", "evidencia-acciones");
      const enlace = crear("a", "small", texto("disputas.ver_foto"));
      enlace.href = urlFoto;
      enlace.dataset.ampliarImagen = "";
      enlace.dataset.imagenAlt = alt;
      acciones.appendChild(enlace);
      imagen.addEventListener(
        "error",
        () => {
          // Si el detalle ya se reemplazó, no toques DOM desconectado.
          if (!fila.isConnected) return;
          mostrarFotoVacia(caso, fila, cuerpoFoto, {
            boton,
            acciones,
            retencion,
          });
        },
        { once: true },
      );
      imagen.src = urlFoto;
      anadir(fila, boton, cuerpoFoto);
      anadir(cuerpoFoto, retencion, acciones);
    } else {
      anadir(fila, cuerpoFoto);
      mostrarFotoVacia(caso, fila, cuerpoFoto);
    }
    bloque.appendChild(fila);
    return bloque;
  }

  function seccionEvidencia(caso) {
    const seccion = crear("section", "drawer-seccion");
    seccion.appendChild(crear("h3", "", texto("disputas.seccion_evidencia")));
    seccion.appendChild(bloqueMetodo(caso));
    if (
      caso.tercero ||
      caso.documento ||
      caso.metodo_doc ||
      caso.doc_verificado_at ||
      caso.foto_documento
    ) {
      seccion.appendChild(bloqueDocumento(caso));
    }
    seccion.appendChild(bloqueFoto(caso));
    return seccion;
  }

  function seccionHistorial(caso) {
    const seccion = crear("section", "drawer-seccion");
    seccion.appendChild(crear("h3", "", texto("disputas.seccion_historial")));
    const detalles = crear("details", "historial-cambios");
    detalles.appendChild(crear("summary", "", texto("disputas.ver_cambios")));
    const logs = Array.isArray(caso.logs) ? caso.logs : [];
    if (logs.length) {
      const lista = crear("ul", "historial-lista");
      logs.forEach((log) => {
        const item = crear("li");
        const momento = crear("time", "", log.fecha_label || "");
        if (log.creado_at) momento.dateTime = log.creado_at;
        const autor = crear("strong", "", log.editor || "—");
        anadir(
          item,
          momento,
          autor,
          document.createTextNode(" · " + (log.cambios || "")),
        );
        lista.appendChild(item);
      });
      detalles.appendChild(lista);
    } else {
      detalles.appendChild(crear("p", "hint", texto("disputas.sin_cambios")));
    }
    anadir(
      seccion,
      detalles,
      crear("p", "hint", texto("disputas.historial_nota")),
    );
    return seccion;
  }

  function actualizarPie(caso) {
    if (pieNota) {
      pieNota.hidden = true;
      pieNota.textContent = "";
    }
    if (confirmarPorteria) {
      confirmarPorteria.hidden = true;
      confirmarPorteria.disabled = false;
      confirmarPorteria.textContent = texto("disputas.confirmar_porteria");
      confirmarPorteria.removeAttribute("aria-busy");
      confirmarPorteria.removeAttribute("aria-label");
    }
    const estado = estadoVisibleDe(caso);
    if (caso.status === "disputa" && !caso.resuelta_porteria) {
      if (confirmarPorteria) {
        confirmarPorteria.hidden = false;
        confirmarPorteria.dataset.uuid = caso.uuid;
        confirmarPorteria.setAttribute(
          "aria-label",
          texto("disputas.confirmar_porteria_aria", {
            referencia: referenciaDe(caso),
          }),
        );
      }
      return;
    }
    if (!pieNota) return;
    if (estado === "resuelta") {
      pieNota.textContent = texto("disputas.resuelta_el", {
        fecha: caso.resuelta_at_label || "—",
      });
    } else if (estado === "falta_cierre") {
      pieNota.textContent = texto("disputas.estado_falta_cierre");
    } else if (caso.resuelta_porteria && !caso.resuelta_residente) {
      pieNota.textContent = texto("disputas.porteria_ya_confirmo");
    }
    pieNota.hidden = !pieNota.textContent;
  }

  function renderDetalle(caso) {
    actualizarCabecera(caso);
    actualizarEnlaceHistorial(caso);
    contenido.textContent = "";
    anadir(
      contenido,
      seccionResolucion(caso),
      seccionDatos(caso),
      seccionEvidencia(caso),
      seccionHistorial(caso),
    );
    contenido.hidden = false;
    esqueleto.hidden = true;
    if (cargando) cargando.hidden = true;
    if (errorCaja) errorCaja.hidden = true;
    pie.hidden = false;
    cuerpo.setAttribute("aria-busy", "false");
    actualizarPie(caso);
  }

  let casoActual = null;
  let uuidActual = "";
  let ultimoAbridor = null;
  let reintentoUuid = "";
  let tokenDetalle = 0;
  let peticionDetalle = null;
  let guardando = false;
  let devolverFocoAlCerrar = true;
  let focoRespaldo = null;
  const cache = new Map();
  let abiertasGlobal = null;

  const seccionListaInicial = document.getElementById("disputas-lista");
  const casoInicialEl = document.getElementById("disputas-caso-inicial");
  const ESTADOS_FILTRO = ["abierta", "porteria", "residente", "resuelta"];
  const estadoServidor = seccionListaInicial
    ? seccionListaInicial.dataset.estadoFiltro || "abierta"
    : "abierta";
  const filtroEstado = ESTADOS_FILTRO.includes(estadoServidor)
    ? estadoServidor
    : "abierta";
  const totalEl = document.getElementById("disputas-total");
  let totalActual = totalEl ? parseInt(totalEl.dataset.total, 10) || 0 : 0;

  function conteoInicial(clave) {
    const enlace = document.querySelector('[data-pill-estado="' + clave + '"]');
    if (!enlace) return 0;
    return parseInt(enlace.dataset.conteo, 10) || 0;
  }

  const conteos = {
    abierta: conteoInicial("abierta"),
    porteria: conteoInicial("porteria"),
    residente: conteoInicial("residente"),
    resuelta: conteoInicial("resuelta"),
  };

  function textoTotal(n, filtro) {
    if (filtro === "resuelta") {
      return n === 1
        ? texto("disputas.resultados_resueltas_uno")
        : texto("disputas.resultados_resueltas_otros", { n });
    }
    return n === 1
      ? texto("disputas.resultados_uno")
      : texto("disputas.resultados_otros", { n });
  }

  function actualizarTotal(delta) {
    totalActual = Math.max(totalActual + delta, 0);
    if (!totalEl) return;
    totalEl.dataset.total = String(totalActual);
    totalEl.textContent = textoTotal(totalActual, filtroEstado);
  }

  function actualizarBadgeGlobal(delta) {
    if (!delta) return;
    const enlaceMenu = document.querySelector(
      '.menu-panel a[href="/admin/disputas"]',
    );
    if (!enlaceMenu) return;
    if (abiertasGlobal === null) {
      const actual = enlaceMenu.querySelector(".menu-contador");
      abiertasGlobal = actual ? parseInt(actual.textContent, 10) || 0 : 0;
    }
    abiertasGlobal = Math.max(abiertasGlobal + delta, 0);
    let insignia = enlaceMenu.querySelector(".menu-contador");
    if (abiertasGlobal > 0) {
      if (!insignia) {
        insignia = document.createElement("span");
        insignia.className = "menu-contador";
        insignia.setAttribute("aria-hidden", "true");
        enlaceMenu.appendChild(insignia);
      }
      insignia.textContent = String(abiertasGlobal);
      enlaceMenu.setAttribute(
        "aria-label",
        texto("nav.disputas") +
          ": " +
          texto("nav.disputas_abiertas", { n: abiertasGlobal }),
      );
    } else {
      if (insignia) insignia.remove();
      enlaceMenu.removeAttribute("aria-label");
    }
  }

  function actualizarContadores(deltas) {
    Object.keys(deltas).forEach((clave) => {
      if (typeof conteos[clave] === "number") {
        conteos[clave] = Math.max(conteos[clave] + deltas[clave], 0);
      }
    });
    const clavesPill = {
      abierta: "disputas.filtro_abiertas",
      porteria: "disputas.filtro_porteria",
      residente: "disputas.filtro_residente",
      resuelta: "disputas.filtro_resueltas",
    };
    document.querySelectorAll("[data-pill-estado]").forEach((enlace) => {
      const clave = enlace.dataset.pillEstado;
      const claveI18n = clavesPill[clave];
      if (!claveI18n || !Object.prototype.hasOwnProperty.call(conteos, clave)) {
        return;
      }
      enlace.dataset.conteo = String(conteos[clave]);
      enlace.textContent = texto(claveI18n, { n: conteos[clave] });
    });
    const kpiMap = {
      abierta: "abiertas",
      porteria: "porteria",
      residente: "residente",
      resuelta: "resueltas",
    };
    Object.keys(kpiMap).forEach((clave) => {
      const fuerte = document.querySelector(
        '[data-kpi="' + kpiMap[clave] + '"] strong',
      );
      if (fuerte) fuerte.textContent = String(conteos[clave]);
    });
  }

  function anunciarPagina(mensaje) {
    if (!anuncioPagina) return;
    anuncioPagina.textContent = "";
    window.setTimeout(() => {
      anuncioPagina.textContent = mensaje;
    }, 30);
  }

  function enfocarTituloPagina() {
    const titulo = document.querySelector(".cabecera-disputas h1");
    if (titulo) {
      titulo.tabIndex = -1;
      titulo.focus({ preventScroll: true });
    }
  }

  function enfocarTrasCerrar() {
    if (ultimoAbridor && ultimoAbridor.isConnected) {
      ultimoAbridor.focus({ preventScroll: true });
      return;
    }
    if (focoRespaldo && focoRespaldo.isConnected) {
      focoRespaldo.focus({ preventScroll: true });
      focoRespaldo = null;
      return;
    }
    enfocarTituloPagina();
  }

  function enfocarTitulo() {
    const enfocar = () => {
      if (!drawer.open) return;
      if (tituloDrawer) {
        tituloDrawer.focus({ preventScroll: true });
        if (document.activeElement !== tituloDrawer && cerrarArriba) {
          cerrarArriba.focus({ preventScroll: true });
        }
      } else if (cerrarArriba) {
        cerrarArriba.focus({ preventScroll: true });
      }
    };
    if (typeof window.requestAnimationFrame === "function") {
      window.requestAnimationFrame(enfocar);
    } else {
      enfocar();
    }
  }

  function mostrarErrorCarga(mensaje) {
    esqueleto.hidden = true;
    contenido.hidden = true;
    pie.hidden = true;
    if (cargando) cargando.hidden = true;
    if (errorTexto) errorTexto.textContent = mensaje;
    if (errorCaja) errorCaja.hidden = false;
    cuerpo.setAttribute("aria-busy", "false");
    if (reintentar) reintentar.focus({ preventScroll: true });
  }

  async function cargarDetalle(
    uuid,
    {
      mostrarCarga = true,
      conservarAviso = false,
      conservarError = false,
    } = {},
  ) {
    const token = ++tokenDetalle;
    if (peticionDetalle) peticionDetalle.abort();
    const controlador =
      typeof AbortController === "function" ? new AbortController() : null;
    peticionDetalle = controlador;
    reintentoUuid = uuid;
    if (mostrarCarga) {
      esqueleto.hidden = false;
      contenido.hidden = true;
      if (errorCaja) errorCaja.hidden = true;
      pie.hidden = true;
      if (cargando) cargando.hidden = false;
      cuerpo.setAttribute("aria-busy", "true");
    } else {
      esqueleto.hidden = true;
      if (cargando) cargando.hidden = true;
      cuerpo.setAttribute("aria-busy", "false");
    }
    if (!conservarAviso && aviso) {
      aviso.hidden = true;
      aviso.textContent = "";
    }
    if (!conservarError && accionError) {
      accionError.hidden = true;
      accionError.textContent = "";
    }
    let respuesta;
    let datos;
    try {
      respuesta = await fetch(urlConUuid(URLS.detalle, uuid), {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
        signal: controlador ? controlador.signal : undefined,
      });
      datos = await leerRespuesta(respuesta);
    } catch (error) {
      if (peticionDetalle === controlador) peticionDetalle = null;
      if (error && error.name === "AbortError") return;
      if (token !== tokenDetalle || uuid !== uuidActual) return;
      const mensajeRed =
        texto("disputas.error_caso") + " " + texto("js.disputas.error_red");
      if (!mostrarCarga) {
        mostrarErrorAccion(mensajeRed);
        return;
      }
      mostrarErrorCarga(mensajeRed);
      return;
    }
    if (peticionDetalle === controlador) peticionDetalle = null;
    if (token !== tokenDetalle || uuid !== uuidActual) return;
    if (!respuesta.ok || !datos || !datos.ok || !datos.caso) {
      const detalle = detalleDeError(datos);
      const mensajeError =
        texto("disputas.error_caso") + (detalle ? " " + detalle : "");
      if (!mostrarCarga) {
        mostrarErrorAccion(mensajeError);
        return;
      }
      mostrarErrorCarga(mensajeError);
      return;
    }
    cache.set(uuid, datos.caso);
    casoActual = datos.caso;
    renderDetalle(datos.caso);
  }

  function abrirCaso(uuid, boton) {
    if (!uuid) return;
    ultimoAbridor = boton || null;
    uuidActual = uuid;
    casoActual = cache.get(uuid) || null;
    devolverFocoAlCerrar = true;
    focoRespaldo = null;
    if (accionError) {
      accionError.hidden = true;
      accionError.textContent = "";
    }
    if (aviso) {
      aviso.hidden = true;
      aviso.textContent = "";
    }
    if (boton) {
      if (tituloRef) tituloRef.textContent = boton.dataset.casoRef || "";
      if (tituloDestino)
        tituloDestino.textContent = boton.dataset.casoDestino || "—";
    } else {
      if (tituloRef) tituloRef.textContent = "";
      if (tituloDestino) tituloDestino.textContent = "—";
    }
    if (!drawer.open) drawer.showModal();
    enfocarTitulo();
    if (casoActual) {
      renderDetalle(casoActual);
      cargarDetalle(uuid, { mostrarCarga: false, conservarAviso: true });
    } else {
      cargarDetalle(uuid, { mostrarCarga: true });
    }
  }

  function cerrarDrawer({ devolverFoco = true } = {}) {
    devolverFocoAlCerrar = devolverFoco;
    if (drawer.open) {
      drawer.close();
    } else {
      devolverFocoAlCerrar = true;
    }
  }

  drawer.addEventListener("click", (evento) => {
    if (evento.target === drawer) cerrarDrawer();
  });
  if (cerrarArriba)
    cerrarArriba.addEventListener("click", () => cerrarDrawer());
  if (cerrarAbajo) cerrarAbajo.addEventListener("click", () => cerrarDrawer());
  drawer.addEventListener("close", () => {
    if (!devolverFocoAlCerrar) {
      devolverFocoAlCerrar = true;
      return;
    }
    enfocarTrasCerrar();
  });

  if (reintentar) {
    reintentar.addEventListener("click", () => {
      if (reintentoUuid) cargarDetalle(reintentoUuid, { mostrarCarga: true });
    });
  }

  function buscarTarjeta(uuid) {
    return (
      Array.from(document.querySelectorAll(".disputa-caso")).find(
        (tarjeta) => tarjeta.dataset.caso === uuid,
      ) || null
    );
  }

  function actualizarTarjetaConfirmada(tarjeta) {
    if (!tarjeta) return;
    const parte = tarjeta.querySelector('.disputa-parte[data-lado="porteria"]');
    if (parte) {
      const yaConfirmada = parte.dataset.confirmada === "true";
      parte.dataset.confirmada = "true";
      parte.removeAttribute("data-accionable");
      if (!yaConfirmada) {
        parte.classList.add("recien-confirmada");
        const limpiarAnimacion = () =>
          parte.classList.remove("recien-confirmada");
        parte.addEventListener("animationend", limpiarAnimacion, {
          once: true,
        });
        window.setTimeout(limpiarAnimacion, 400);
      }
      const estado = parte.querySelector(".disputa-parte-estado");
      if (estado) {
        estado.textContent = "";
        anadir(
          estado,
          icono("check"),
          document.createTextNode(texto("disputas.confirmo")),
        );
      }
      const nota = parte.querySelector(".disputa-parte-nota");
      if (nota) nota.textContent = texto("disputas.parte_confirmada_nota");
    }
    const residente = tarjeta.querySelector(
      '.disputa-parte[data-lado="residente"]',
    );
    const residenteConfirmada =
      residente && residente.dataset.confirmada === "true";
    const conector = tarjeta.querySelector(".disputa-conector");
    if (conector) {
      conector.dataset.completo = residenteConfirmada ? "true" : "false";
    }
    tarjeta.dataset.estadoCaso = residenteConfirmada
      ? "falta_cierre"
      : "falta_residente";
  }

  function mostrarVacioSiHaceFalta() {
    const lista = document.getElementById("disputas-lista");
    if (lista && lista.querySelector(".disputa-caso")) return;
    const vacio = document.getElementById("disputas-vacio");
    if (lista) lista.hidden = true;
    if (vacio) vacio.hidden = false;
  }

  function quitarTarjeta(tarjeta, enfocar) {
    if (!tarjeta) return;
    const botones = Array.from(document.querySelectorAll("[data-abrir-caso]"));
    const botonActual = tarjeta.querySelector("[data-abrir-caso]");
    const indice = botones.indexOf(botonActual);
    let siguiente = null;
    if (indice >= 0)
      siguiente = botones[indice + 1] || botones[indice - 1] || null;
    if (siguiente && tarjeta.contains(siguiente)) siguiente = null;
    const quitar = () => {
      tarjeta.style.maxHeight = "";
      tarjeta.remove();
      actualizarTotal(-1);
      mostrarVacioSiHaceFalta();
      if (!enfocar) {
        focoRespaldo = siguiente && siguiente.isConnected ? siguiente : null;
        return;
      }
      focoRespaldo = null;
      if (siguiente && siguiente.isConnected)
        siguiente.focus({ preventScroll: true });
      else enfocarTituloPagina();
    };
    const reducido =
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reducido) {
      quitar();
      return;
    }
    // Debe coincidir con @supports not (interpolate-size: allow-keywords) en style.css.
    const admiteTamanoIntrinseco =
      typeof CSS !== "undefined" &&
      typeof CSS.supports === "function" &&
      CSS.supports("interpolate-size", "allow-keywords");
    const usarMaxHeight =
      !admiteTamanoIntrinseco &&
      typeof tarjeta.getBoundingClientRect === "function";
    if (usarMaxHeight) {
      const altura =
        typeof tarjeta.offsetHeight === "number" && tarjeta.offsetHeight > 0
          ? tarjeta.offsetHeight
          : Math.ceil(tarjeta.getBoundingClientRect().height);
      tarjeta.style.maxHeight = `${altura}px`;
      void tarjeta.offsetHeight;
    }
    if (
      enfocar &&
      document.activeElement &&
      tarjeta.contains(document.activeElement)
    ) {
      if (siguiente && siguiente.isConnected)
        siguiente.focus({ preventScroll: true });
      else enfocarTituloPagina();
    }
    tarjeta.inert = true;
    tarjeta.classList.add("disputa-caso-saliendo");
    if (usarMaxHeight) {
      void tarjeta.offsetHeight;
      tarjeta.style.maxHeight = "0px";
    }
    let hecho = false;
    let temporizador = null;
    const terminar = () => {
      if (hecho) return;
      hecho = true;
      if (temporizador !== null) window.clearTimeout(temporizador);
      tarjeta.removeEventListener("transitionend", terminar);
      quitar();
    };
    tarjeta.addEventListener("transitionend", terminar);
    temporizador = window.setTimeout(terminar, 220);
  }

  let focoDialogo = null;

  function abrirConfirmacion() {
    if (!casoActual || guardando || !dialogoConfirmar) return;
    const contexto = [
      referenciaDe(casoActual),
      casoActual.destinatario || "—",
      casoActual.destino || "",
    ]
      .filter(Boolean)
      .join(" · ");
    if (confirmarContexto) confirmarContexto.textContent = contexto;
    if (confirmarExonera) confirmarExonera.hidden = !casoActual.exonera;
    if (confirmarCancelar) confirmarCancelar.disabled = false;
    if (confirmarAceptar) {
      confirmarAceptar.disabled = false;
      confirmarAceptar.textContent = texto("disputas.confirmar_si");
      confirmarAceptar.removeAttribute("aria-busy");
    }
    if (!dialogoConfirmar.open) dialogoConfirmar.showModal();
    const enfocar = () => {
      if (!dialogoConfirmar.open || !confirmarCancelar) return;
      confirmarCancelar.focus({ preventScroll: true });
    };
    if (typeof window.requestAnimationFrame === "function")
      window.requestAnimationFrame(enfocar);
    else enfocar();
  }

  function restaurarConfirmacion() {
    if (confirmarCancelar) confirmarCancelar.disabled = false;
    if (confirmarAceptar) {
      confirmarAceptar.disabled = false;
      confirmarAceptar.textContent = texto("disputas.confirmar_si");
      confirmarAceptar.removeAttribute("aria-busy");
    }
    if (confirmarPorteria) confirmarPorteria.removeAttribute("aria-busy");
  }

  function cerrarDialogoConfirmacion(porExito) {
    if (!dialogoConfirmar || !dialogoConfirmar.open) return;
    focoDialogo = porExito ? "flujo" : "origen";
    dialogoConfirmar.close();
  }

  function mostrarErrorAccion(mensaje) {
    if (!accionError) return;
    accionError.textContent = mensaje;
    accionError.hidden = false;
  }

  function perteneceEstado(caso, estado) {
    const abierta = caso.status === "disputa" && !caso.resuelta_at;
    if (estado === "abierta") return abierta;
    if (estado === "porteria") return abierta && !caso.resuelta_porteria;
    if (estado === "residente") {
      return (
        abierta && Boolean(caso.resuelta_porteria) && !caso.resuelta_residente
      );
    }
    if (estado === "resuelta") return Boolean(caso.resuelta_at);
    return false;
  }

  function manejarConfirmacionExitosa(uuid, datos) {
    const paquete = datos.package || {};
    const previo = casoActual || cache.get(uuid) || {};
    const actualizado = Object.assign({}, previo, {
      resuelta_porteria: Boolean(paquete.resuelta_porteria),
      resuelta_residente: Boolean(paquete.resuelta_residente),
      status: paquete.status || previo.status || "disputa",
      resuelta_at: paquete.resuelta_at || datos.resuelta_at || null,
      resuelta_at_label:
        datos.resuelta_at_label || previo.resuelta_at_label || "",
      metodo_entrega: paquete.metodo_entrega || previo.metodo_entrega || null,
    });
    actualizado.estado_caso = datos.estado_caso || estadoCasoDe(actualizado);
    cache.delete(uuid);
    casoActual = actualizado;
    const tarjeta = buscarTarjeta(uuid);
    // Los deltas del servidor mantienen sincronizados KPI, pills e insignia
    // aunque el caso se haya abierto por enlace profundo fuera de la lista.
    const actualizarResumen = true;
    const aplicarDeltas = (deltas) => {
      if (Object.prototype.hasOwnProperty.call(deltas, "abierta")) {
        actualizarBadgeGlobal(deltas.abierta);
      }
      if (actualizarResumen) actualizarContadores(deltas);
    };
    const deltaTotalSinTarjeta = () => {
      if (tarjeta || !actualizarResumen) return 0;
      const antes = perteneceEstado(previo, filtroEstado) ? 1 : 0;
      const despues = perteneceEstado(actualizado, filtroEstado) ? 1 : 0;
      return despues - antes;
    };
    const notaExonera = datos.exonera ? " " + texto("disputas.exonera_si") : "";
    if (datos.resuelta) {
      const mensaje = texto("disputas.disputa_resuelta_anuncio") + notaExonera;
      const deltas = { abierta: -1, resuelta: 1 };
      if (!previo.resuelta_porteria) deltas.porteria = -1;
      if (previo.resuelta_porteria && !previo.resuelta_residente) {
        deltas.residente = -1;
      }
      aplicarDeltas(deltas);
      if (tarjeta) actualizarTarjetaConfirmada(tarjeta);
      const deltaTotal = deltaTotalSinTarjeta();
      if (deltaTotal) actualizarTotal(deltaTotal);
      anunciarPagina(mensaje);
      cerrarDrawer({ devolverFoco: false });
      if (tarjeta) quitarTarjeta(tarjeta, true);
      else enfocarTituloPagina();
      return;
    }
    const mensaje = texto("disputas.lado_confirmado") + notaExonera;
    const deltas = {};
    if (!previo.resuelta_porteria) deltas.porteria = -1;
    if (!previo.resuelta_residente) deltas.residente = 1;
    aplicarDeltas(deltas);
    if (tarjeta) actualizarTarjetaConfirmada(tarjeta);
    const deltaTotal = deltaTotalSinTarjeta();
    if (deltaTotal) actualizarTotal(deltaTotal);
    if (tarjeta && filtroEstado === "porteria") quitarTarjeta(tarjeta, false);
    renderDetalle(actualizado);
    if (aviso) {
      aviso.textContent = mensaje;
      aviso.hidden = false;
    }
    if (cerrarArriba) cerrarArriba.focus({ preventScroll: true });
    cargarDetalle(uuid, {
      mostrarCarga: false,
      conservarAviso: true,
      conservarError: true,
    });
  }

  async function confirmarLadoPorteria() {
    if (!casoActual || guardando) return;
    const uuid = casoActual.uuid;
    guardando = true;
    if (confirmarCancelar) confirmarCancelar.disabled = true;
    if (confirmarAceptar) {
      confirmarAceptar.disabled = true;
      confirmarAceptar.setAttribute("aria-busy", "true");
      confirmarAceptar.textContent = texto("disputas.guardando");
    }
    if (confirmarPorteria) confirmarPorteria.setAttribute("aria-busy", "true");
    let respuesta;
    let datos;
    // Sin token CSRF: la sesión usa cookie SameSite=Lax (app/auth.py) y este
    // POST no viaja entre sitios; el resto de mutaciones sigue el mismo patrón.
    try {
      respuesta = await fetch(urlConUuid(URLS.resolver, uuid), {
        method: "POST",
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      });
      datos = await leerRespuesta(respuesta);
    } catch (error) {
      guardando = false;
      restaurarConfirmacion();
      cerrarDialogoConfirmacion(false);
      mostrarErrorAccion(texto("js.disputas.error_red"));
      return;
    }
    guardando = false;
    restaurarConfirmacion();
    if (!respuesta.ok || !datos || !datos.ok) {
      const detalle = detalleDeError(datos);
      cerrarDialogoConfirmacion(false);
      mostrarErrorAccion(detalle || texto("js.disputas.error_resolver"));
      if (respuesta.status === 400 && uuidActual === uuid) {
        cache.delete(uuid);
        cargarDetalle(uuid, {
          mostrarCarga: false,
          conservarAviso: true,
          conservarError: true,
        });
      }
      return;
    }
    cerrarDialogoConfirmacion(true);
    manejarConfirmacionExitosa(uuid, datos);
  }

  if (confirmarPorteria) {
    confirmarPorteria.addEventListener("click", abrirConfirmacion);
  }
  if (dialogoConfirmar) {
    dialogoConfirmar.addEventListener("cancel", (evento) => {
      if (guardando) evento.preventDefault();
    });
    dialogoConfirmar.addEventListener("click", (evento) => {
      if (evento.target === dialogoConfirmar && !guardando)
        cerrarDialogoConfirmacion(false);
    });
    dialogoConfirmar.addEventListener("close", () => {
      const destino = focoDialogo;
      focoDialogo = null;
      if (destino === "flujo") return;
      if (
        confirmarPorteria &&
        !confirmarPorteria.hidden &&
        !confirmarPorteria.disabled
      ) {
        confirmarPorteria.focus({ preventScroll: true });
      }
    });
  }
  if (confirmarCancelar) {
    confirmarCancelar.addEventListener("click", () =>
      cerrarDialogoConfirmacion(false),
    );
  }
  if (confirmarAceptar) {
    confirmarAceptar.addEventListener("click", confirmarLadoPorteria);
  }

  document.querySelectorAll("[data-abrir-caso]").forEach((boton) => {
    boton.addEventListener("click", () => {
      abrirCaso(boton.dataset.abrirCaso, boton);
    });
  });

  if (casoInicialEl && casoInicialEl.dataset.casoInicial) {
    const inicial = casoInicialEl.dataset.casoInicial;
    const boton =
      Array.from(document.querySelectorAll("[data-abrir-caso]")).find(
        (nodo) => nodo.dataset.abrirCaso === inicial,
      ) || null;
    window.setTimeout(() => abrirCaso(inicial, boton), 0);
  }
})();
