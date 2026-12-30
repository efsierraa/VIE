// Acciones de suscripciones en /plataforma: configuración y activación manual.
// Reutiliza `pedir` de plataforma.js para el manejo común de errores y sesión.

(() => {
  const CODIGO_SOLICITUD_ATENDIDA = "suscripcion.error.solicitud_atendida";
  const CODIGO_SOLICITUD_NO_ENCONTRADA =
    "suscripcion.error.solicitud_no_encontrada";

  const traducir = (clave, parametros) => {
    if (typeof window.tSeguro === "function")
      return window.tSeguro(clave, parametros);
    if (typeof window.t === "function") return window.t(clave, parametros);
    return clave;
  };

  const obtenerPedir = () => {
    if (typeof pedir === "function") return pedir;
    if (typeof window.pedir === "function") return window.pedir;
    return null;
  };

  const pintarAvisoLocal = (id, texto, clase) => {
    const nodo = document.getElementById(id);
    if (!nodo) return null;
    nodo.classList.remove("ok", "error");
    nodo.classList.add(clase);
    nodo.textContent = texto;
    nodo.hidden = false;
    return nodo;
  };
  const pintarAviso = (id, texto, clase) =>
    typeof window.pintarAviso === "function"
      ? window.pintarAviso(id, texto, clase)
      : pintarAvisoLocal(id, texto, clase);

  const pedirSeguro = async (url, metodo, datos, alError = null) => {
    const funcionPedir = obtenerPedir();
    if (!funcionPedir) {
      const mensaje = traducir("js.comun.error");
      if (typeof alError === "function") {
        alError({ status: 0, detail: mensaje, data: {} });
        return null;
      }
      avisarError(mensaje);
      return null;
    }
    return funcionPedir(url, metodo, datos, alError);
  };

  const avisar = (texto) => {
    if (typeof avisarEnPagina === "function") {
      avisarEnPagina("suscripciones-aviso", texto);
      return;
    }
    if (typeof window.avisarEnPagina === "function") {
      window.avisarEnPagina("suscripciones-aviso", texto);
      return;
    }
    pintarAviso("suscripciones-aviso", texto, "ok");
  };

  const avisarError = (texto) => {
    if (typeof mostrarErrorEnPagina === "function") {
      mostrarErrorEnPagina("suscripciones-aviso", texto);
      return;
    }
    if (typeof window.mostrarErrorEnPagina === "function") {
      window.mostrarErrorEnPagina("suscripciones-aviso", texto);
      return;
    }
    pintarAviso("suscripciones-aviso", texto, "error");
  };

  // Los límites de los inputs replican el contrato del servidor, que siempre
  // revalida en `suscripciones.actualizar_config` al recibir el PATCH.
  const enteroValido = (campo) => {
    if (!campo) return null;
    const texto = campo.value.trim();
    if (!/^\d+$/.test(texto)) return null;
    const valor = Number(texto);
    if (!Number.isInteger(valor)) return null;
    const minimo =
      campo.hasAttribute("min") && campo.min !== ""
        ? Number(campo.min)
        : -Infinity;
    const maximo =
      campo.hasAttribute("max") && campo.max !== ""
        ? Number(campo.max)
        : Infinity;
    const lo = Number.isFinite(minimo) ? minimo : -Infinity;
    const hi = Number.isFinite(maximo) ? maximo : Infinity;
    return valor >= lo && valor <= hi ? valor : null;
  };

  const validarEntero = (campo, claveError) => {
    const valor = enteroValido(campo);
    if (valor === null) {
      if (campo) {
        campo.setAttribute("aria-invalid", "true");
        if (typeof campo.focus === "function") campo.focus();
      }
      avisarError(traducir(claveError));
      return null;
    }
    if (campo) campo.removeAttribute("aria-invalid");
    return valor;
  };

  const actualizarResumen = (config) => {
    if (!config) return;
    const panel = document.getElementById("suscripciones-config");
    if (!panel) return;
    const idioma = String(
      window.VIE_IDIOMA ||
        (document.documentElement && document.documentElement.lang) ||
        "es",
    )
      .toLowerCase()
      .slice(0, 2);
    const separador =
      { es: ".", en: ",", pt: ".", fr: "\u00a0" }[idioma] || ".";
    const entero = (valor) => {
      if (valor === null || valor === undefined || valor === "") return null;
      const numero = Number(valor);
      if (!Number.isFinite(numero)) return null;
      return String(Math.round(numero)).replace(
        /\B(?=(\d{3})+(?!\d))/g,
        separador,
      );
    };
    const chipDe = (clave) => panel.querySelector(`[data-resumen="${clave}"]`);
    const cambiarTexto = (clave, texto) => {
      const chip = chipDe(clave);
      if (chip && texto) chip.textContent = texto;
    };
    const cambiarTraducido = (clave, claveI18n, parametros) => {
      const texto = traducir(claveI18n, parametros);
      if (texto && texto !== claveI18n && !/\{[a-zA-Z_]+\}/.test(texto)) {
        cambiarTexto(clave, texto);
        return;
      }
      console.warn("suscripciones_config_i18n_faltante", claveI18n);
    };
    const cambiarEstado = (clave, activo) => {
      const chip = chipDe(clave);
      if (!chip) return;
      chip.classList.toggle("estado-activo", activo);
      chip.classList.toggle("pendiente", !activo);
    };
    const precio = entero(config.precio_cop);
    if (precio !== null) cambiarTexto("precio", `${precio} COP`);
    const limite = entero(config.limite_usuarios);
    if (limite !== null) {
      cambiarTraducido("limite", "plataforma.suscripciones_chip_limite", {
        limite,
      });
    }
    const maximo = entero(config.max_conjuntos_organizacion);
    if (maximo !== null) {
      cambiarTraducido("max", "plataforma.suscripciones_chip_max_conjuntos", {
        maximo,
      });
    }
    cambiarTraducido(
      "pagos",
      config.pagos_habilitados
        ? "plataforma.suscripciones_chip_pagos_on"
        : "plataforma.suscripciones_chip_pagos_off",
    );
    cambiarEstado("pagos", Boolean(config.pagos_habilitados));
    cambiarTraducido(
      "prueba",
      config.prueba_habilitada
        ? "plataforma.suscripciones_chip_prueba_on"
        : "plataforma.suscripciones_chip_prueba_off",
    );
    cambiarEstado("prueba", Boolean(config.prueba_habilitada));
  };

  const RUTA_SUSCRIPCIONES_SOLICITUD =
    "/api/plataforma/suscripciones/solicitudes";
  let enviandoConfig = false;
  const formSuscripciones = document.getElementById(
    "suscripciones-config-form",
  );
  if (formSuscripciones) {
    formSuscripciones.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      if (enviandoConfig) return;
      enviandoConfig = true;
      const boton = formSuscripciones.querySelector("button[type=submit]");
      if (boton) boton.disabled = true;
      try {
        const precio = validarEntero(
          formSuscripciones.elements.precio_cop,
          "suscripcion.error.precio_invalido",
        );
        if (precio === null) return;
        const limite = validarEntero(
          formSuscripciones.elements.limite_usuarios,
          "suscripcion.error.limite_invalido",
        );
        if (limite === null) return;
        const maxConjuntos = validarEntero(
          formSuscripciones.elements.max_conjuntos_organizacion,
          "suscripcion.error.max_conjuntos_invalido",
        );
        if (maxConjuntos === null) return;
        const diasGracia = validarEntero(
          formSuscripciones.elements.dias_gracia,
          "suscripcion.error.gracia_invalida",
        );
        if (diasGracia === null) return;
        const campoEmailSoporte = formSuscripciones.elements.email_soporte;
        const emailSoporte = campoEmailSoporte
          ? campoEmailSoporte.value.trim()
          : "";
        if (
          !campoEmailSoporte ||
          !emailSoporte ||
          !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(emailSoporte)
        ) {
          if (
            campoEmailSoporte &&
            typeof campoEmailSoporte.focus === "function"
          ) {
            campoEmailSoporte.focus();
          }
          avisarError(traducir("suscripcion.error.email_soporte_invalido"));
          return;
        }
        const campoPagosHabilitados =
          formSuscripciones.elements.pagos_habilitados;
        const pagosHabilitados = campoPagosHabilitados
          ? campoPagosHabilitados.checked
          : true;
        const pruebaDias = validarEntero(
          formSuscripciones.elements.prueba_dias,
          "suscripcion.error.prueba_dias_invalido",
        );
        if (pruebaDias === null) return;
        const pruebaLimite = validarEntero(
          formSuscripciones.elements.prueba_limite_usuarios,
          "suscripcion.error.prueba_limite_invalido",
        );
        if (pruebaLimite === null) return;
        const pruebaDiasAviso = validarEntero(
          formSuscripciones.elements.prueba_dias_aviso,
          "suscripcion.error.prueba_dias_aviso_invalido",
        );
        if (pruebaDiasAviso === null) return;
        if (pruebaDiasAviso < 1 || pruebaDiasAviso > pruebaDias) {
          const campoAviso = formSuscripciones.elements.prueba_dias_aviso;
          if (campoAviso) {
            campoAviso.setAttribute("aria-invalid", "true");
            if (typeof campoAviso.focus === "function") campoAviso.focus();
          }
          avisarError(traducir("suscripcion.error.prueba_dias_aviso_invalido"));
          return;
        }
        const campoAvisoValido = formSuscripciones.elements.prueba_dias_aviso;
        if (campoAvisoValido) campoAvisoValido.removeAttribute("aria-invalid");
        const campoPruebaHabilitada =
          formSuscripciones.elements.prueba_habilitada;
        const pruebaHabilitada = campoPruebaHabilitada
          ? campoPruebaHabilitada.checked
          : false;
        const respuesta = await pedirSeguro(
          "/api/plataforma/suscripciones/config",
          "PATCH",
          {
            precio_cop: precio,
            limite_usuarios: limite,
            max_conjuntos_organizacion: maxConjuntos,
            dias_gracia: diasGracia,
            email_soporte: emailSoporte,
            pagos_habilitados: pagosHabilitados,
            prueba_habilitada: pruebaHabilitada,
            prueba_dias: pruebaDias,
            prueba_limite_usuarios: pruebaLimite,
            prueba_dias_aviso: pruebaDiasAviso,
          },
        );
        if (respuesta && respuesta.ok === true && respuesta.config) {
          actualizarResumen(respuesta.config);
          avisar(traducir("js.suscripcion.config_guardada"));
        } else if (respuesta && respuesta.ok === true) {
          console.warn("suscripciones_config_sin_resumen");
        }
      } catch (error) {
        console.error("suscripciones_config_error", error);
        avisarError(traducir("js.comun.error"));
      } finally {
        enviandoConfig = false;
        if (boton) boton.disabled = false;
      }
    });
  }

  const abrirPanelSuscripciones = () => {
    const panel = document.getElementById("suscripciones-config");
    if (!panel) return;
    let idAncla = "";
    if (location.hash.length > 1) {
      try {
        idAncla = decodeURIComponent(location.hash.slice(1)).trim();
      } catch (error) {
        idAncla = location.hash.slice(1).trim();
      }
    }
    const ancla = idAncla ? document.getElementById(idAncla) : null;
    const dentro = Boolean(ancla && (ancla === panel || panel.contains(ancla)));
    if (location.hash === `#${panel.id}` || dentro) panel.open = true;
  };

  if (document.readyState === "complete") abrirPanelSuscripciones();
  else window.addEventListener("load", abrirPanelSuscripciones);
  window.addEventListener("hashchange", abrirPanelSuscripciones);

  const formatearMontoCop = (valor) => {
    const numero = Number(valor);
    if (!Number.isFinite(numero)) return `${valor} COP`;
    const locale =
      typeof window.localeDeIdioma === "function"
        ? window.localeDeIdioma()
        : "es-CO";
    try {
      return (
        new Intl.NumberFormat(locale, { maximumFractionDigits: 0 }).format(
          numero,
        ) + " COP"
      );
    } catch (error) {
      return `${Math.round(numero)} COP`;
    }
  };

  const mostrarErrorDialogo = (nodo, texto) => {
    if (!nodo) return;
    nodo.textContent = texto || traducir("js.comun.error");
    nodo.hidden = false;
  };

  const ocultarErrorDialogo = (nodo) => {
    if (!nodo) return;
    nodo.hidden = true;
    nodo.textContent = "";
  };

  const cerrarDialogo = (dialogo) => {
    if (!dialogo) return;
    if (typeof dialogo.close === "function") {
      if (dialogo.open) dialogo.close();
      return;
    }
    dialogo.removeAttribute("open");
    dialogo.dispatchEvent(new Event("close"));
  };

  const leerDatosSolicitud = (boton) => {
    const solicitudId = Number(boton.dataset.solicitudId);
    if (!Number.isInteger(solicitudId) || solicitudId <= 0) {
      console.warn("suscripcion_accion_id_invalido", boton.dataset.solicitudId);
      return null;
    }
    const precioCrudo = boton.dataset.precio;
    let precio = null;
    if (precioCrudo !== undefined && precioCrudo !== "") {
      const numero = Number(precioCrudo);
      if (Number.isFinite(numero)) precio = numero;
      else console.warn("suscripcion_precio_invalido", precioCrudo);
    }
    return {
      id: solicitudId,
      organizacion: boton.dataset.organizacion || traducir("comun.sin_dato"),
      conjunto: boton.dataset.conjunto || traducir("comun.sin_dato"),
      codigo: boton.dataset.codigo || "",
      admin: boton.dataset.admin || traducir("comun.sin_dato"),
      precio,
      precioTexto: boton.dataset.precioTexto || traducir("comun.sin_dato"),
      nota: boton.dataset.nota || "",
    };
  };

  const avisoConNota = (texto, nota) => {
    if (!nota) return texto;
    return `${texto} · ${traducir("plataforma.pagos_manuales_col_nota")}: ${nota}`;
  };

  const avisarYRecargar = (texto) => {
    if (typeof window.recordarAviso === "function") window.recordarAviso(texto);
    if (typeof window.recordarDestino === "function") {
      window.recordarDestino("#pagos-manuales");
    }
    location.reload();
  };

  const mostrarAvisoPendiente = () => {
    if (typeof window.consumirAviso !== "function") return;
    const texto = window.consumirAviso();
    if (!texto) return;
    if (typeof window.avisarEnPagina === "function") {
      window.avisarEnPagina("pagos-manuales-aviso", texto);
      return;
    }
    const aviso = pintarAviso("pagos-manuales-aviso", texto, "ok");
    if (!aviso) {
      console.warn("pagos_manuales_aviso_sin_nodo");
      return;
    }
    if (typeof window.irAlResultado === "function") {
      window.irAlResultado(aviso);
    }
  };

  if (document.readyState === "complete") mostrarAvisoPendiente();
  else window.addEventListener("load", mostrarAvisoPendiente, { once: true });

  const dialogoActivar = document.getElementById("dialogo-activar-pago-manual");
  const maxReferenciaManualCrudo = Number(
    dialogoActivar && dialogoActivar.dataset.maxReferencia,
  );
  const maxReferenciaManual =
    Number.isFinite(maxReferenciaManualCrudo) && maxReferenciaManualCrudo > 0
      ? maxReferenciaManualCrudo
      : 500;
  const formActivar = document.getElementById(
    "dialogo-activar-pago-manual-form",
  );
  const tituloActivar = document.getElementById(
    "dialogo-activar-pago-manual-titulo",
  );
  const resumenActivar = document.getElementById(
    "dialogo-activar-pago-manual-resumen",
  );
  const solicitudIdActivar = document.getElementById(
    "dialogo-activar-pago-manual-solicitud-id",
  );
  const referenciaActivar = document.getElementById(
    "dialogo-activar-pago-manual-referencia",
  );
  const montoActivar = document.getElementById(
    "dialogo-activar-pago-manual-monto",
  );
  const avisoMonto = document.getElementById(
    "dialogo-activar-pago-manual-monto-aviso",
  );
  const errorActivar = document.getElementById(
    "dialogo-activar-pago-manual-error",
  );
  const cancelarActivar = document.getElementById(
    "dialogo-activar-pago-manual-cancelar",
  );
  const cerrarActivar = document.getElementById(
    "dialogo-activar-pago-manual-cerrar",
  );
  const confirmarActivar = document.getElementById(
    "dialogo-activar-pago-manual-confirmar",
  );
  const botonesActivar = [
    confirmarActivar,
    cancelarActivar,
    cerrarActivar,
  ].filter(Boolean);
  let disparadorActivar = null;
  let datosActivar = null;
  let enviandoActivar = false;
  let recargandoActivar = false;

  const bloquearActivar = (bloquear) => {
    botonesActivar.forEach((boton) => {
      boton.disabled = bloquear;
    });
  };

  const ocultarAvisoMonto = () => {
    if (!avisoMonto) return;
    avisoMonto.hidden = true;
    avisoMonto.textContent = "";
  };

  const actualizarAvisoMonto = () => {
    if (!avisoMonto || !montoActivar || !datosActivar) return;
    const valor = enteroValido(montoActivar);
    if (valor === null) {
      ocultarAvisoMonto();
      return;
    }
    if (datosActivar.precio === null) {
      avisoMonto.textContent = traducir(
        "plataforma.pagos_manuales_precio_desconocido",
      );
      avisoMonto.hidden = false;
      return;
    }
    if (valor === datosActivar.precio) {
      ocultarAvisoMonto();
      return;
    }
    avisoMonto.textContent = traducir(
      "plataforma.pagos_manuales_monto_distinto",
      {
        monto: formatearMontoCop(valor),
        precio: datosActivar.precioTexto,
      },
    );
    avisoMonto.hidden = false;
  };

  const abrirActivar = (boton, datos) => {
    if (!dialogoActivar || !formActivar) {
      console.warn("pagos_manuales_dialogo_activar_ausente");
      pintarAviso("pagos-manuales-aviso", traducir("js.comun.error"), "error");
      return;
    }
    if (dialogoActivar.open) return;
    disparadorActivar = boton;
    datosActivar = datos;
    recargandoActivar = false;
    if (tituloActivar) {
      tituloActivar.textContent = traducir(
        "plataforma.pagos_manuales_activar_titulo_conjunto",
        { conjunto: datos.conjunto },
      );
    }
    if (resumenActivar) {
      const base = traducir("plataforma.pagos_manuales_activar_resumen", {
        organizacion: datos.organizacion,
        conjunto: datos.conjunto,
        codigo: datos.codigo,
        admin: datos.admin,
        precio: datos.precioTexto,
      });
      resumenActivar.textContent = avisoConNota(base, datos.nota);
    }
    if (solicitudIdActivar) solicitudIdActivar.value = String(datos.id);
    if (referenciaActivar) {
      referenciaActivar.value = "";
      referenciaActivar.removeAttribute("aria-invalid");
    }
    if (montoActivar) {
      montoActivar.value =
        datos.precio !== null && datos.precio > 0 ? String(datos.precio) : "";
      montoActivar.removeAttribute("aria-invalid");
    }
    ocultarErrorDialogo(errorActivar);
    actualizarAvisoMonto();
    if (typeof dialogoActivar.showModal === "function") {
      dialogoActivar.showModal();
    } else {
      dialogoActivar.setAttribute("open", "");
    }
    if (referenciaActivar) referenciaActivar.focus();
  };

  const dialogoDescartar = document.getElementById(
    "dialogo-descartar-solicitud",
  );
  const contextoDescartar = document.getElementById(
    "dialogo-descartar-solicitud-contexto",
  );
  const errorDescartar = document.getElementById(
    "dialogo-descartar-solicitud-error",
  );
  const cancelarDescartar = document.getElementById(
    "dialogo-descartar-solicitud-cancelar",
  );
  const cerrarDescartar = document.getElementById(
    "dialogo-descartar-solicitud-cerrar",
  );
  const confirmarDescartar = document.getElementById(
    "dialogo-descartar-solicitud-confirmar",
  );
  const botonesDescartar = [
    confirmarDescartar,
    cancelarDescartar,
    cerrarDescartar,
  ].filter(Boolean);
  let disparadorDescartar = null;
  let datosDescartar = null;
  let enviandoDescartar = false;
  let recargandoDescartar = false;

  const bloquearDescartar = (bloquear) => {
    botonesDescartar.forEach((boton) => {
      boton.disabled = bloquear;
    });
  };

  const abrirDescartar = (boton, datos) => {
    if (!dialogoDescartar) {
      console.warn("pagos_manuales_dialogo_descartar_ausente");
      pintarAviso("pagos-manuales-aviso", traducir("js.comun.error"), "error");
      return;
    }
    if (dialogoDescartar.open) return;
    disparadorDescartar = boton;
    datosDescartar = datos;
    recargandoDescartar = false;
    if (contextoDescartar) {
      const base = traducir("plataforma.pagos_manuales_descartar_contexto", {
        organizacion: datos.organizacion,
        conjunto: datos.conjunto,
        codigo: datos.codigo,
        admin: datos.admin,
      });
      contextoDescartar.textContent = avisoConNota(base, datos.nota);
    }
    ocultarErrorDialogo(errorDescartar);
    if (typeof dialogoDescartar.showModal === "function") {
      dialogoDescartar.showModal();
    } else {
      dialogoDescartar.setAttribute("open", "");
    }
    if (cancelarDescartar) cancelarDescartar.focus();
  };

  // Contrato con app/routers/suscripciones_api.py: _http_error y _error_suscripcion
  // envían X-Vie-Error con la clave i18n; pedir la adjunta en error.data.codigo.
  const esSolicitudYaAtendida = (error) => {
    const status = error && Number.isInteger(error.status) ? error.status : 0;
    const codigo =
      error && error.data && typeof error.data.codigo === "string"
        ? error.data.codigo
        : "";
    return (
      (status === 400 && codigo === CODIGO_SOLICITUD_ATENDIDA) ||
      (status === 404 && codigo === CODIGO_SOLICITUD_NO_ENCONTRADA)
    );
  };

  if (dialogoActivar) {
    dialogoActivar.addEventListener("cancel", (evento) => {
      if (enviandoActivar) evento.preventDefault();
    });
    dialogoActivar.addEventListener("close", () => {
      if (
        !recargandoActivar &&
        disparadorActivar &&
        typeof disparadorActivar.focus === "function"
      ) {
        disparadorActivar.focus();
      }
      const seguiaEnviando = enviandoActivar;
      disparadorActivar = null;
      datosActivar = null;
      if (!seguiaEnviando) {
        enviandoActivar = false;
        bloquearActivar(false);
      }
    });
  }
  if (cancelarActivar) {
    cancelarActivar.addEventListener("click", () => {
      if (!enviandoActivar) cerrarDialogo(dialogoActivar);
    });
  }
  if (cerrarActivar) {
    cerrarActivar.addEventListener("click", () => {
      if (!enviandoActivar) cerrarDialogo(dialogoActivar);
    });
  }
  if (referenciaActivar) {
    referenciaActivar.addEventListener("input", () =>
      referenciaActivar.removeAttribute("aria-invalid"),
    );
  }
  if (montoActivar) {
    montoActivar.addEventListener("input", () => {
      montoActivar.removeAttribute("aria-invalid");
      actualizarAvisoMonto();
    });
  }

  if (formActivar) {
    formActivar.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      if (enviandoActivar || !datosActivar) return;
      ocultarErrorDialogo(errorActivar);
      const referencia = referenciaActivar
        ? referenciaActivar.value.trim()
        : "";
      if (
        Number.isFinite(maxReferenciaManual) &&
        maxReferenciaManual > 0 &&
        referencia.length > maxReferenciaManual
      ) {
        if (referenciaActivar) {
          referenciaActivar.setAttribute("aria-invalid", "true");
          referenciaActivar.focus();
        }
        mostrarErrorDialogo(
          errorActivar,
          traducir("plataforma.pagos_manuales_referencia_larga", {
            maximo: maxReferenciaManual,
          }),
        );
        return;
      }
      if (referenciaActivar) referenciaActivar.removeAttribute("aria-invalid");
      const monto = enteroValido(montoActivar);
      if (monto === null) {
        if (montoActivar) {
          montoActivar.setAttribute("aria-invalid", "true");
          montoActivar.focus();
        }
        const minimo = montoActivar ? montoActivar.min : "";
        const maximo = montoActivar ? montoActivar.max : "";
        mostrarErrorDialogo(
          errorActivar,
          traducir("plataforma.pagos_manuales_monto_invalido", {
            minimo,
            maximo,
          }),
        );
        return;
      }
      if (montoActivar) montoActivar.removeAttribute("aria-invalid");
      const datosSolicitud = datosActivar;
      enviandoActivar = true;
      bloquearActivar(true);
      try {
        const url = `${RUTA_SUSCRIPCIONES_SOLICITUD}/${datosSolicitud.id}/activar`;
        const respuesta = await pedirSeguro(
          url,
          "POST",
          { referencia: referencia || null, monto },
          (error) => {
            const detalle =
              error && typeof error.detail === "string" ? error.detail : "";
            const yaAtendida = esSolicitudYaAtendida(error);
            if (yaAtendida) {
              recargandoActivar = true;
              cerrarDialogo(dialogoActivar);
              avisarYRecargar(
                traducir("plataforma.pagos_manuales_aviso_solicitud_cambiada"),
              );
              return;
            }
            mostrarErrorDialogo(
              errorActivar,
              detalle || traducir("js.comun.error"),
            );
          },
        );
        if (respuesta && respuesta.ok === true) {
          const vigencia =
            respuesta.periodo_fin && typeof formatearFechaHora === "function"
              ? formatearFechaHora(respuesta.periodo_fin)
              : "";
          const aviso = traducir("plataforma.pagos_manuales_aviso_activado", {
            conjunto: datosSolicitud.conjunto,
            codigo: datosSolicitud.codigo,
            vigencia: vigencia || traducir("comun.sin_dato"),
          });
          recargandoActivar = true;
          cerrarDialogo(dialogoActivar);
          avisarYRecargar(aviso);
        }
      } catch (error) {
        console.error("suscripcion_activar_error", error);
        mostrarErrorDialogo(errorActivar, traducir("js.comun.error"));
      } finally {
        if (!recargandoActivar) {
          enviandoActivar = false;
          bloquearActivar(false);
        }
      }
    });
  }

  if (dialogoDescartar) {
    dialogoDescartar.addEventListener("cancel", (evento) => {
      if (enviandoDescartar) evento.preventDefault();
    });
    dialogoDescartar.addEventListener("close", () => {
      if (
        !recargandoDescartar &&
        disparadorDescartar &&
        typeof disparadorDescartar.focus === "function"
      ) {
        disparadorDescartar.focus();
      }
      const seguiaEnviando = enviandoDescartar;
      disparadorDescartar = null;
      datosDescartar = null;
      if (!seguiaEnviando) {
        enviandoDescartar = false;
        bloquearDescartar(false);
      }
    });
  }
  if (cancelarDescartar) {
    cancelarDescartar.addEventListener("click", () => {
      if (!enviandoDescartar) cerrarDialogo(dialogoDescartar);
    });
  }
  if (cerrarDescartar) {
    cerrarDescartar.addEventListener("click", () => {
      if (!enviandoDescartar) cerrarDialogo(dialogoDescartar);
    });
  }

  if (confirmarDescartar) {
    confirmarDescartar.addEventListener("click", async () => {
      if (enviandoDescartar || !datosDescartar) return;
      ocultarErrorDialogo(errorDescartar);
      const datosSolicitud = datosDescartar;
      enviandoDescartar = true;
      bloquearDescartar(true);
      try {
        const url = `${RUTA_SUSCRIPCIONES_SOLICITUD}/${datosSolicitud.id}/descartar`;
        const respuesta = await pedirSeguro(url, "POST", {}, (error) => {
          const detalle =
            error && typeof error.detail === "string" ? error.detail : "";
          const yaAtendida = esSolicitudYaAtendida(error);
          if (yaAtendida) {
            recargandoDescartar = true;
            cerrarDialogo(dialogoDescartar);
            avisarYRecargar(
              traducir("plataforma.pagos_manuales_aviso_solicitud_cambiada"),
            );
            return;
          }
          mostrarErrorDialogo(
            errorDescartar,
            detalle || traducir("js.comun.error"),
          );
        });
        if (respuesta && respuesta.ok === true) {
          const aviso = traducir("plataforma.pagos_manuales_aviso_descartado", {
            conjunto: datosSolicitud.conjunto,
            codigo: datosSolicitud.codigo,
          });
          recargandoDescartar = true;
          cerrarDialogo(dialogoDescartar);
          avisarYRecargar(aviso);
        }
      } catch (error) {
        console.error("suscripcion_descartar_error", error);
        mostrarErrorDialogo(errorDescartar, traducir("js.comun.error"));
      } finally {
        if (!recargandoDescartar) {
          enviandoDescartar = false;
          bloquearDescartar(false);
        }
      }
    });
  }

  document.addEventListener("click", (evento) => {
    const origen = evento.target instanceof Element ? evento.target : null;
    if (!origen) return;
    const panel = origen.closest("#pagos-manuales, #suscripciones-config");
    if (!panel) return;
    const boton = origen.closest("button[data-suscripcion-accion]");
    if (!boton || boton.disabled) return;
    const accion = boton.dataset.suscripcionAccion;
    if (accion !== "solicitud-activar" && accion !== "solicitud-descartar")
      return;
    const datos = leerDatosSolicitud(boton);
    if (!datos) return;
    const dialogo =
      accion === "solicitud-activar" ? dialogoActivar : dialogoDescartar;
    if (!dialogo) {
      pintarAviso("pagos-manuales-aviso", traducir("js.comun.error"), "error");
      return;
    }
    evento.preventDefault();
    if (accion === "solicitud-activar") abrirActivar(boton, datos);
    else abrirDescartar(boton, datos);
  });
})();
