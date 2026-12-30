// Control de zoom para los visores de cámara de VIE (guías, paquetes y
// documentos de identidad). Usa el zoom nativo de la pista si existe o un
// zoom digital por recorte central; el lector de cada visor aplica el mismo
// recorte cuando decodifica (ver docs/zoom-camara.md).
(function () {
  "use strict";

  // --- Zoom de cámara compartido ---
  // Los visores de portería, paquetes e identificación comparten la píldora
  // − valor + (template _zoom_camara.html o DOM de identificacion.js).
  // El estado preciso vive en data-* del control y de la caja; el gesto táctil
  // espera dos pointerup cercanos (<= 320 ms y <= 30 px) y el ratón usa dblclick.
  const MS_DOBLE_TOQUE_ZOOM = 320;
  const PX_DOBLE_TOQUE_ZOOM = 30;
  const MS_IGNORAR_DBLCLICK_ZOOM = 600;
  const MS_ESPERA_ZOOM = 3000;
  // Niveles digitales hasta 10×. El recorte central crece con el zoom; el lector
  // de guías (`app/static/js/escaneo_barras.js`, `realzarFila`) aplica el mismo
  // encuadre y realza la fila antes de binarizarla.
  const NIVELES_ZOOM_DIGITAL = Object.freeze([
    1, 1.5, 2, 3, 4, 5, 6, 7, 8, 9, 10,
  ]);
  const NIVELES_ZOOM_DIGITAL_TEXTO = JSON.stringify(NIVELES_ZOOM_DIGITAL);
  // Una sola lista de factores relativos alimenta niveles digitales y nativos:
  // si se cambia el tope o un nivel, ambos mecanismos quedan sincronizados.
  const ZOOM_MAXIMO_RELATIVO = Math.max(...NIVELES_ZOOM_DIGITAL);
  const MULTIPLICADORES_ZOOM_NATIVO = Object.freeze(
    NIVELES_ZOOM_DIGITAL.slice(1),
  );
  const NIVEL_BASE_ZOOM_DIGITAL = NIVELES_ZOOM_DIGITAL[0];
  const EPS_ZOOM = 1e-6;

  function textoZoom(clave) {
    if (typeof window.tSeguro === "function") return window.tSeguro(clave);
    if (typeof window.t === "function") return window.t(clave);
    return clave;
  }

  function esNumeroFinitoZoom(valor) {
    return typeof valor === "number" && Number.isFinite(valor);
  }

  function nivelDigitalSuperaBase(nivel) {
    return (
      esNumeroFinitoZoom(nivel) && nivel > NIVEL_BASE_ZOOM_DIGITAL + EPS_ZOOM
    );
  }

  // El nivel base es el menor de la lista: calcularNivelesZoom siempre agrega
  // `base` y ordena, y el arreglo digital empieza en NIVEL_BASE_ZOOM_DIGITAL.
  function nivelSuperaBase(niveles, indice) {
    if (
      !Array.isArray(niveles) ||
      niveles.length === 0 ||
      !Number.isInteger(indice)
    )
      return false;
    if (indice < 0 || indice >= niveles.length) return false;
    if (!niveles.every(esNumeroFinitoZoom)) return false;
    return niveles[indice] > Math.min(...niveles) + EPS_ZOOM;
  }

  function cajaZoomDe(visor) {
    const el = resolverElemento(visor);
    return el ? el.closest(".camara-contenedor") : null;
  }

  function controlZoomDe(visor) {
    const caja = cajaZoomDe(visor);
    return caja ? caja.querySelector("[data-zoom-camara]") : null;
  }

  function zoomCamaraVisible(control) {
    return (
      Boolean(control) &&
      !control.hidden &&
      !control.classList.contains("hidden")
    );
  }

  function zoomPuedeCambiar(control) {
    return (
      zoomCamaraVisible(control) &&
      control.dataset.aplicando !== "1" &&
      control.dataset.error !== "1"
    );
  }

  function leerNivelesZoom(control) {
    try {
      const niveles = JSON.parse(control.dataset.niveles || "[]");
      return Array.isArray(niveles) ? niveles.filter(esNumeroFinitoZoom) : [];
    } catch (err) {
      console.error("niveles de zoom:", err);
      return [];
    }
  }

  function formatearNivelZoom(valor) {
    const redondeado = Math.round(valor * 100) / 100;
    return String(redondeado).replace(".", ",") + "×";
  }

  function indiceZoom(control) {
    const valor = Number(control.dataset.indice);
    return Number.isInteger(valor) && valor >= 0 ? valor : 0;
  }

  // La pista confiable es la del <video> del visor; sirve igual para html5-qrcode
  // y para la cámara de guía, que también monta su propio <video>.
  function videoZoomDe(visor) {
    const el = resolverElemento(visor);
    if (!el) return null;
    return el.matches("video") ? el : el.querySelector("video");
  }

  function pistaZoomDe(visor) {
    const video = videoZoomDe(visor);
    const stream = video && video.srcObject;
    if (!stream || typeof stream.getVideoTracks !== "function") return null;
    return stream.getVideoTracks()[0] || null;
  }

  // La mejora visual de la píldora se activa en cuanto el encuadre se acerca más
  // allá del nivel base; el CSS la aplica sobre el video de la caja.
  function aplicarMejoraZoomCaja(caja, activa) {
    if (!caja) return;
    if (activa) caja.dataset.zoomMejora = "1";
    else delete caja.dataset.zoomMejora;
  }

  // Estado de zoom digital en el DOM: la caja marca el modo/nivel y cada video
  // expone su nivel para que los decodificadores recorten el mismo encuadre.
  function aplicarZoomDigitalCaja(caja, valor) {
    if (!caja) return;
    const nivel = nivelDigitalSuperaBase(valor)
      ? valor
      : NIVEL_BASE_ZOOM_DIGITAL;
    if (
      caja.dataset.zoomModo === "digital" &&
      Number(caja.dataset.zoomNivel) === nivel &&
      caja.dataset.zoomNiveles === NIVELES_ZOOM_DIGITAL_TEXTO &&
      (caja.dataset.zoomMejora === "1") === nivelDigitalSuperaBase(nivel)
    )
      return;
    // En modo digital con 1× se conservan data-zoom-nivel y --zoom-digital en 1
    // para distinguir «digital en 1×» de «sin zoom» y no heredar una escala previa.
    // En digital el base es fijo (NIVEL_BASE_ZOOM_DIGITAL), por eso el criterio
    // `nivel > base` coincide con `nivelSuperaBase` del modo nativo.
    caja.dataset.zoomModo = "digital";
    caja.dataset.zoomNivel = String(nivel);
    caja.dataset.zoomNiveles = NIVELES_ZOOM_DIGITAL_TEXTO;
    caja.style.setProperty("--zoom-digital", String(nivel));
    aplicarMejoraZoomCaja(caja, nivelDigitalSuperaBase(nivel));
  }

  function limpiarZoomDigitalCaja(caja) {
    if (!caja) return;
    delete caja.dataset.zoomModo;
    delete caja.dataset.zoomNivel;
    delete caja.dataset.zoomNiveles;
    caja.style.removeProperty("--zoom-digital");
    aplicarMejoraZoomCaja(caja, false);
  }

  // Niveles discretos desde el nivel base; alinea a step cuando la cámara lo
  // publica, deduplica, ordena y usa el mayor nivel alineado hasta el tope si no
  // hay otro.
  function calcularNivelesZoom(cap, base) {
    const max = cap.max;
    if (!esNumeroFinitoZoom(max) || max <= base) return [];
    const maxRelativo = base * ZOOM_MAXIMO_RELATIVO;
    const tope = Math.min(max, maxRelativo);
    const min = esNumeroFinitoZoom(cap.min) ? cap.min : base;
    const paso = esNumeroFinitoZoom(cap.step) && cap.step > 0 ? cap.step : null;
    const alinear = (valor, haciaAbajo = false) => {
      if (!paso) return Math.round(valor * 100) / 100;
      const pasos = (haciaAbajo ? Math.floor : Math.round)(
        (valor - min) / paso,
      );
      return Number((min + pasos * paso).toFixed(6));
    };
    const niveles = [];
    const agregar = (valor) => {
      if (
        !esNumeroFinitoZoom(valor) ||
        valor < base - EPS_ZOOM ||
        valor > tope + EPS_ZOOM
      )
        return;
      if (niveles.some((n) => Math.abs(n - valor) < EPS_ZOOM)) return;
      niveles.push(valor);
    };
    agregar(base);
    for (const multiplicador of MULTIPLICADORES_ZOOM_NATIVO) {
      const ideal = base * multiplicador;
      if (ideal <= tope + EPS_ZOOM) agregar(alinear(ideal));
    }
    // Respaldo si los multiplicadores no produjeron segundo nivel: primero el
    // mayor valor alineado; si el paso no deja ninguno y no recortamos `max`
    // (tope === max), se conserva el máximo informado por la cámara, que la
    // pista puede redondear o rechazar con ErrorZoom. Si el tope es base × 10,
    // no se inventa un nivel fuera de la retícula: el visor usa el digital.
    if (niveles.length < 2) {
      const maxAlineado = paso ? alinear(tope, true) : tope;
      if (maxAlineado > base + EPS_ZOOM) agregar(maxAlineado);
      else if (Math.abs(tope - max) <= EPS_ZOOM && max > base + EPS_ZOOM)
        agregar(max);
    }
    niveles.sort((a, b) => a - b);
    return niveles.length > 1 ? niveles : [];
  }

  function mostrarValorZoom(control, valor) {
    const salida = control.querySelector(".zoom-valor");
    if (!salida) return;
    const texto = formatearNivelZoom(valor);
    if (salida.textContent !== texto) salida.textContent = texto;
  }

  function mostrarEstadoZoom(control, texto) {
    const estado = control.querySelector(".zoom-estado");
    if (!estado) return;
    estado.textContent = texto;
    estado.classList.toggle("hidden", !texto);
  }

  function actualizarBotonesZoom(control) {
    const niveles = leerNivelesZoom(control);
    const indice = indiceZoom(control);
    const bloqueado =
      control.dataset.aplicando === "1" || control.dataset.error === "1";
    const menos = control.querySelector('[data-zoom="menos"]');
    const mas = control.querySelector('[data-zoom="mas"]');
    if (menos) menos.disabled = bloqueado || !niveles.length || !(indice > 0);
    if (mas)
      mas.disabled =
        bloqueado || !niveles.length || indice >= niveles.length - 1;
  }

  function limpiarToqueZoom(caja) {
    if (!caja) return;
    delete caja.dataset.zoomToqueMs;
    delete caja.dataset.zoomToqueX;
    delete caja.dataset.zoomToqueY;
    delete caja.dataset.zoomIgnorarDblclick;
  }

  function actualizarEtiquetasZoom(control, digital) {
    control.setAttribute(
      "aria-label",
      digital
        ? window.tSeguro("zoom.digital_etiqueta")
        : window.tSeguro("zoom.etiqueta"),
    );
    const menos = control.querySelector('[data-zoom="menos"]');
    const mas = control.querySelector('[data-zoom="mas"]');
    if (menos)
      menos.setAttribute(
        "aria-label",
        digital ? textoZoom("zoom.digital_alejar") : textoZoom("zoom.alejar"),
      );
    if (mas)
      mas.setAttribute(
        "aria-label",
        digital
          ? window.tSeguro("zoom.digital_acercar")
          : window.tSeguro("zoom.acercar"),
      );
  }

  function ocultarControlZoom(control) {
    if (!control) return;
    const caja = control.closest(".camara-contenedor");
    control.hidden = true;
    control.classList.add("hidden");
    delete control.dataset.niveles;
    delete control.dataset.indice;
    delete control.dataset.aplicando;
    delete control.dataset.error;
    delete control.dataset.sesion;
    delete control.dataset.modo;
    actualizarEtiquetasZoom(control, false);
    limpiarZoomDigitalCaja(caja);
    mostrarValorZoom(control, 1);
    mostrarEstadoZoom(control, "");
    control.querySelectorAll(".zoom-btn").forEach((boton) => {
      boton.disabled = true;
    });
    limpiarToqueZoom(caja);
  }

  // Oculta y limpia el control del visor: acepta el selector o elemento del
  // .reader o de su .camara-contenedor; si el visor no vive bajo un
  // .camara-contenedor, es un no-op.
  function ocultarZoomCamara(visor) {
    ocultarControlZoom(controlZoomDe(visor));
  }

  function mostrarControlZoom(
    control,
    caja,
    modo,
    niveles,
    nivelInicialNativo = null,
  ) {
    if (!Array.isArray(niveles) || !niveles.length) return;
    let nivelInicial = niveles[0];
    if (modo === "digital") {
      nivelInicial = niveles.includes(NIVEL_BASE_ZOOM_DIGITAL)
        ? NIVEL_BASE_ZOOM_DIGITAL
        : niveles[0];
    } else if (niveles.includes(nivelInicialNativo)) {
      nivelInicial = nivelInicialNativo;
    }
    const indiceInicial = Math.max(0, niveles.indexOf(nivelInicial));
    control.dataset.modo = modo;
    control.dataset.niveles = JSON.stringify(niveles);
    control.dataset.indice = String(indiceInicial);
    control.dataset.sesion =
      Date.now() + "-" + Math.random().toString(36).slice(2, 8);
    delete control.dataset.aplicando;
    delete control.dataset.error;
    actualizarEtiquetasZoom(control, modo === "digital");
    if (modo === "digital") aplicarZoomDigitalCaja(caja, nivelInicial);
    else {
      limpiarZoomDigitalCaja(caja);
      aplicarMejoraZoomCaja(caja, nivelSuperaBase(niveles, indiceInicial));
    }
    mostrarValorZoom(control, nivelInicial);
    mostrarEstadoZoom(control, "");
    control.hidden = false;
    control.classList.remove("hidden");
    actualizarBotonesZoom(control);
    limpiarToqueZoom(caja);
  }

  // Usa el zoom nativo si la pista activa reporta un rango utilizable; si no,
  // activa el zoom digital como recorte central.
  function activarZoomCamara(visor) {
    const caja = cajaZoomDe(visor);
    const control = caja ? caja.querySelector("[data-zoom-camara]") : null;
    if (!caja || !control) return;
    const pista = pistaZoomDe(visor);
    if (
      pista &&
      typeof pista.getCapabilities === "function" &&
      typeof pista.applyConstraints === "function"
    ) {
      let capacidades;
      let ajustes = {};
      try {
        capacidades = pista.getCapabilities();
        if (typeof pista.getSettings === "function")
          ajustes = pista.getSettings() || {};
      } catch (err) {
        // Una pista que no permite consultar sus capacidades se trata como sin
        // zoom nativo: el visor conserva el zoom digital en vez de quedarse mudo.
        console.warn("capacidades de zoom de la cámara:", err);
      }
      const zoom = capacidades && capacidades.zoom;
      if (zoom && typeof zoom === "object" && esNumeroFinitoZoom(zoom.max)) {
        let base = 1;
        if (esNumeroFinitoZoom(ajustes.zoom)) base = ajustes.zoom;
        else if (esNumeroFinitoZoom(zoom.min)) base = zoom.min;
        if (zoom.max > base) {
          const niveles = calcularNivelesZoom(zoom, base);
          if (niveles.length >= 2) {
            mostrarControlZoom(control, caja, "nativo", niveles, base);
            return;
          }
        }
      }
    }
    if (!videoZoomDe(visor)) {
      ocultarControlZoom(control);
      return;
    }
    mostrarControlZoom(control, caja, "digital", NIVELES_ZOOM_DIGITAL.slice());
  }

  async function aplicarNivelZoom(control, indice) {
    if (!zoomPuedeCambiar(control)) return;
    const niveles = leerNivelesZoom(control);
    const indiceAnterior = indiceZoom(control);
    if (!Number.isInteger(indice) || indice < 0 || indice >= niveles.length)
      return;
    if (indice === indiceAnterior) return;
    const caja = control.closest(".camara-contenedor");
    if (control.dataset.modo === "digital") {
      const sesion = control.dataset.sesion;
      if (!sesion || !zoomCamaraVisible(control) || !caja || !videoZoomDe(caja))
        return;
      aplicarZoomDigitalCaja(caja, niveles[indice]);
      control.dataset.indice = String(indice);
      delete control.dataset.error;
      mostrarValorZoom(control, niveles[indice]);
      mostrarEstadoZoom(control, "");
      actualizarBotonesZoom(control);
      limpiarToqueZoom(caja);
      return;
    }
    const pista = pistaZoomDe(caja);
    if (!pista || typeof pista.applyConstraints !== "function") return;
    const sesion = control.dataset.sesion;
    if (!sesion) return;
    control.dataset.aplicando = "1";
    actualizarBotonesZoom(control);
    let aplicado = false;
    let temporizadorZoom;
    try {
      await Promise.race([
        pista.applyConstraints({ advanced: [{ zoom: niveles[indice] }] }),
        new Promise((_, rechazar) => {
          temporizadorZoom = setTimeout(
            () =>
              rechazar(new Error("Tiempo de espera agotado al aplicar zoom")),
            MS_ESPERA_ZOOM,
          );
        }),
      ]);
      aplicado = true;
    } catch (err) {
      console.error("aplicar zoom de cámara:", err);
    } finally {
      clearTimeout(temporizadorZoom);
    }
    // Si la cámara se cerró o se reactivó mientras la promesa estaba pendiente,
    // el estado vigente es el nuevo: no resucitar el control ni pisar su sesión.
    if (
      !zoomCamaraVisible(control) ||
      !control.dataset.sesion ||
      control.dataset.sesion !== sesion
    )
      return;
    if (pistaZoomDe(caja) !== pista) {
      delete control.dataset.aplicando;
      control.dataset.indice = String(indiceAnterior);
      mostrarValorZoom(control, niveles[indiceAnterior]);
      aplicarMejoraZoomCaja(caja, nivelSuperaBase(niveles, indiceAnterior));
      actualizarBotonesZoom(control);
      return;
    }
    delete control.dataset.aplicando;
    if (aplicado) {
      control.dataset.indice = String(indice);
      mostrarValorZoom(control, niveles[indice]);
      delete control.dataset.error;
      mostrarEstadoZoom(control, "");
      aplicarMejoraZoomCaja(caja, nivelSuperaBase(niveles, indice));
    } else {
      control.dataset.indice = String(indiceAnterior);
      mostrarValorZoom(control, niveles[indiceAnterior]);
      control.dataset.error = "1";
      mostrarEstadoZoom(control, textoZoom("zoom.sin_zoom"));
      aplicarMejoraZoomCaja(caja, nivelSuperaBase(niveles, indiceAnterior));
    }
    actualizarBotonesZoom(control);
  }

  function alternarZoomCamara(control) {
    if (!zoomPuedeCambiar(control)) return;
    const niveles = leerNivelesZoom(control);
    if (niveles.length < 2) return;
    const indice = indiceZoom(control);
    aplicarNivelZoom(control, indice === 0 ? 1 : 0);
  }

  function manejarClicZoom(event) {
    const boton =
      event.target instanceof Element
        ? event.target.closest("[data-zoom]")
        : null;
    if (!boton || boton.disabled) return;
    const control = boton.closest("[data-zoom-camara]");
    const caja = control ? control.closest(".camara-contenedor") : null;
    if (!caja || !zoomCamaraVisible(control)) return;
    const actual = indiceZoom(control);
    const destino = boton.dataset.zoom === "menos" ? actual - 1 : actual + 1;
    aplicarNivelZoom(control, destino);
  }

  function eventoIgnoradoZoom(event) {
    return (
      event.target instanceof Element &&
      Boolean(
        event.target.closest(
          "button, a, input, select, textarea, .zoom-camara, .cerrar-camara",
        ),
      )
    );
  }

  function hayZoomVisible() {
    return Boolean(
      document.querySelector(
        ".camara-contenedor [data-zoom-camara]:not(.hidden):not([hidden])",
      ),
    );
  }

  function manejarCancelacionToqueZoom(event) {
    const caja =
      event.target instanceof Element
        ? event.target.closest(".camara-contenedor")
        : null;
    if (caja) limpiarToqueZoom(caja);
  }

  function manejarPointerUpZoom(event) {
    if (
      event.pointerType === "mouse" ||
      event.isPrimary === false ||
      !hayZoomVisible()
    )
      return;
    const caja =
      event.target instanceof Element
        ? event.target.closest(".camara-contenedor")
        : null;
    if (!caja) return;
    const control = caja.querySelector("[data-zoom-camara]");
    if (!control) return;
    if (eventoIgnoradoZoom(event) || !zoomPuedeCambiar(control)) {
      limpiarToqueZoom(caja);
      return;
    }
    const ahora = Date.now();
    const anterior = Number(caja.dataset.zoomToqueMs || "0");
    const x = Number(caja.dataset.zoomToqueX || "0");
    const y = Number(caja.dataset.zoomToqueY || "0");
    const doble =
      anterior > 0 &&
      ahora - anterior <= MS_DOBLE_TOQUE_ZOOM &&
      Math.hypot(event.clientX - x, event.clientY - y) <= PX_DOBLE_TOQUE_ZOOM;
    if (!doble) {
      caja.dataset.zoomToqueMs = String(ahora);
      caja.dataset.zoomToqueX = String(event.clientX);
      caja.dataset.zoomToqueY = String(event.clientY);
      return;
    }
    limpiarToqueZoom(caja);
    event.preventDefault();
    // limpiarToqueZoom borra la marca anterior; se fija después para que el
    // dblclick sintetizado por el navegador no aplique el zoom dos veces.
    caja.dataset.zoomIgnorarDblclick = String(ahora);
    alternarZoomCamara(control);
  }

  function manejarDblclickZoom(event) {
    if (!hayZoomVisible()) return;
    const caja =
      event.target instanceof Element
        ? event.target.closest(".camara-contenedor")
        : null;
    if (!caja) return;
    const control = caja.querySelector("[data-zoom-camara]");
    if (!control || eventoIgnoradoZoom(event) || !zoomPuedeCambiar(control))
      return;
    const ignorarHasta = Number(caja.dataset.zoomIgnorarDblclick || "0");
    if (
      ignorarHasta > 0 &&
      Date.now() - ignorarHasta <= MS_IGNORAR_DBLCLICK_ZOOM
    ) {
      delete caja.dataset.zoomIgnorarDblclick;
      event.preventDefault();
      return;
    }
    alternarZoomCamara(control);
  }

  // El cableado es único y por delegación: un control o una caja reemplazados
  // siguen respondiendo sin depender de atributos copiables por cloneNode.
  document.addEventListener("click", manejarClicZoom);
  document.addEventListener("pointerup", manejarPointerUpZoom);
  document.addEventListener("pointercancel", manejarCancelacionToqueZoom);
  document.addEventListener("dblclick", manejarDblclickZoom);

  window.activarZoomCamara = activarZoomCamara;
  window.ocultarZoomCamara = ocultarZoomCamara;
})();
