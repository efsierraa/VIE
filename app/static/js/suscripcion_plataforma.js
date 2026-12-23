// Acciones de suscripciones en /plataforma: configuración y activación manual.
// Reutiliza `pedir` de plataforma.js para el manejo común de errores y sesión.

(() => {
  const traducir = (clave, parametros) => {
    if (typeof window.tSeguro === "function") return window.tSeguro(clave, parametros);
    if (typeof window.t === "function") return window.t(clave, parametros);
    return clave;
  };

  const obtenerPedir = () => {
    if (typeof pedir === "function") return pedir;
    if (typeof window.pedir === "function") return window.pedir;
    return null;
  };

  const pedirSeguro = async (url, metodo, datos) => {
    const funcionPedir = obtenerPedir();
    if (!funcionPedir) {
      alert(traducir("js.comun.error"));
      return null;
    }
    return funcionPedir(url, metodo, datos);
  };

  const avisar = texto => {
    if (typeof avisarEnPagina === "function") {
      avisarEnPagina("suscripciones-aviso", texto);
      return;
    }
    if (typeof window.avisarEnPagina === "function") {
      window.avisarEnPagina("suscripciones-aviso", texto);
      return;
    }
    alert(texto);
  };

  const avisarError = texto => {
    if (typeof mostrarErrorEnPagina === "function") {
      mostrarErrorEnPagina("suscripciones-aviso", texto);
      return;
    }
    if (typeof window.mostrarErrorEnPagina === "function") {
      window.mostrarErrorEnPagina("suscripciones-aviso", texto);
      return;
    }
    alert(texto);
  };

  // Los límites de los inputs replican el contrato del servidor, que siempre
  // revalida en `suscripciones.actualizar_config` al recibir el PATCH.
  const enteroValido = campo => {
    if (!campo) return null;
    const texto = campo.value.trim();
    if (!/^\d+$/.test(texto)) return null;
    const valor = Number(texto);
    if (!Number.isInteger(valor)) return null;
    const minimo =
      campo.hasAttribute("min") && campo.min !== "" ? Number(campo.min) : -Infinity;
    const maximo =
      campo.hasAttribute("max") && campo.max !== "" ? Number(campo.max) : Infinity;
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

  const actualizarResumen = config => {
    if (!config) return;
    const panel = document.getElementById("suscripciones-config");
    if (!panel) return;
    const idioma = String(
      window.VIE_IDIOMA || (document.documentElement && document.documentElement.lang) || "es"
    ).toLowerCase().slice(0, 2);
    const separador =
      {es: ".", en: ",", pt: ".", fr: "\u00a0"}[idioma] || ".";
    const entero = valor => {
      if (valor === null || valor === undefined || valor === "") return null;
      const numero = Number(valor);
      if (!Number.isFinite(numero)) return null;
      return String(Math.round(numero)).replace(/\B(?=(\d{3})+(?!\d))/g, separador);
    };
    const chipDe = clave => panel.querySelector(`[data-resumen="${clave}"]`);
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
      cambiarTraducido("limite", "plataforma.suscripciones_chip_limite", { limite });
    }
    const maximo = entero(config.max_conjuntos_organizacion);
    if (maximo !== null) {
      cambiarTraducido("max", "plataforma.suscripciones_chip_max_conjuntos", { maximo });
    }
    cambiarTraducido(
      "pagos",
      config.pagos_habilitados
        ? "plataforma.suscripciones_chip_pagos_on"
        : "plataforma.suscripciones_chip_pagos_off"
    );
    cambiarEstado("pagos", Boolean(config.pagos_habilitados));
    cambiarTraducido(
      "prueba",
      config.prueba_habilitada
        ? "plataforma.suscripciones_chip_prueba_on"
        : "plataforma.suscripciones_chip_prueba_off"
    );
    cambiarEstado("prueba", Boolean(config.prueba_habilitada));
  };

  const RUTA_SUSCRIPCIONES_SOLICITUD = "/api/plataforma/suscripciones/solicitudes";
  let enviandoConfig = false;
  const formSuscripciones = document.getElementById("suscripciones-config-form");
  if (formSuscripciones) {
    formSuscripciones.addEventListener("submit", async evento => {
      evento.preventDefault();
      if (enviandoConfig) return;
      enviandoConfig = true;
      const boton = formSuscripciones.querySelector("button[type=submit]");
      if (boton) boton.disabled = true;
      try {
        const precio = validarEntero(
          formSuscripciones.elements.precio_cop,
          "suscripcion.error.precio_invalido"
        );
        if (precio === null) return;
        const limite = validarEntero(
          formSuscripciones.elements.limite_usuarios,
          "suscripcion.error.limite_invalido"
        );
        if (limite === null) return;
        const maxConjuntos = validarEntero(
          formSuscripciones.elements.max_conjuntos_organizacion,
          "suscripcion.error.max_conjuntos_invalido"
        );
        if (maxConjuntos === null) return;
        const diasGracia = validarEntero(
          formSuscripciones.elements.dias_gracia,
          "suscripcion.error.gracia_invalida"
        );
        if (diasGracia === null) return;
        const campoEmailSoporte = formSuscripciones.elements.email_soporte;
        const emailSoporte = campoEmailSoporte ? campoEmailSoporte.value.trim() : "";
        if (
          !campoEmailSoporte ||
          !emailSoporte ||
          !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(emailSoporte)
        ) {
          if (campoEmailSoporte && typeof campoEmailSoporte.focus === "function") {
            campoEmailSoporte.focus();
          }
          avisarError(traducir("suscripcion.error.email_soporte_invalido"));
          return;
        }
        const campoPagosHabilitados = formSuscripciones.elements.pagos_habilitados;
        const pagosHabilitados = campoPagosHabilitados
          ? campoPagosHabilitados.checked
          : true;
        const pruebaDias = validarEntero(
          formSuscripciones.elements.prueba_dias,
          "suscripcion.error.prueba_dias_invalido"
        );
        if (pruebaDias === null) return;
        const pruebaLimite = validarEntero(
          formSuscripciones.elements.prueba_limite_usuarios,
          "suscripcion.error.prueba_limite_invalido"
        );
        if (pruebaLimite === null) return;
        const pruebaDiasAviso = validarEntero(
          formSuscripciones.elements.prueba_dias_aviso,
          "suscripcion.error.prueba_dias_aviso_invalido"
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
        const campoPruebaHabilitada = formSuscripciones.elements.prueba_habilitada;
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
            prueba_dias_aviso: pruebaDiasAviso
          }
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
    if (location.hash !== "#suscripciones-config") return;
    const panel = document.getElementById("suscripciones-config");
    if (panel) panel.open = true;
  };

  if (document.readyState === "complete") abrirPanelSuscripciones();
  else window.addEventListener("load", abrirPanelSuscripciones);
  window.addEventListener("hashchange", abrirPanelSuscripciones);

  const recargarSuscripciones = () => {
    if (typeof window.recordarDestino === "function") {
      window.recordarDestino("#suscripciones-config");
    }
    location.reload();
  };

  document.addEventListener("click", async evento => {
    const panelSuscripciones = document.getElementById("suscripciones-config");
    if (!panelSuscripciones) return;
    const origen = evento.target instanceof Element ? evento.target : null;
    if (!origen || !panelSuscripciones.contains(origen)) return;
    const boton = origen.closest("button[data-suscripcion-accion]");
    if (!boton || boton.disabled) return;
    const accion = boton.dataset.suscripcionAccion;
    const solicitudId = Number(boton.dataset.solicitudId);
    if (!Number.isInteger(solicitudId) || solicitudId <= 0) {
      console.warn("suscripcion_accion_id_invalido", boton.dataset.solicitudId);
      return;
    }
    if (accion !== "solicitud-descartar" && accion !== "solicitud-activar") return;
    const botones = Array.from(
      new Set([
        boton,
        ...panelSuscripciones.querySelectorAll(
          `button[data-solicitud-id="${String(solicitudId)}"]`
        )
      ])
    );
    if (botones.some(elemento => elemento.disabled)) return;
    let referencia = null;
    if (accion === "solicitud-descartar") {
      if (!confirm(traducir("js.suscripcion.confirmar_descartar"))) return;
    } else {
      referencia = prompt(traducir("js.suscripcion.referencia_prompt"));
      if (typeof referencia !== "string") return;
      referencia = referencia.trim();
      if (referencia.length > 500) {
        avisarError(traducir("js.suscripcion.referencia_larga"));
        return;
      }
      if (!confirm(traducir("js.suscripcion.confirmar_activar"))) return;
    }
    botones.forEach(elemento => { elemento.disabled = true; });
    let exito = false;
    try {
      if (accion === "solicitud-descartar") {
        const respuesta = await pedirSeguro(
          `${RUTA_SUSCRIPCIONES_SOLICITUD}/${solicitudId}/descartar`, "POST", {}
        );
        if (respuesta && respuesta.ok === true) {
          exito = true;
          recargarSuscripciones();
        }
        return;
      }
      const url = `${RUTA_SUSCRIPCIONES_SOLICITUD}/${solicitudId}/activar`;
      const respuesta = await pedirSeguro(
        url, "POST", {referencia: referencia || null}
      );
      if (respuesta && respuesta.ok === true) {
        exito = true;
        recargarSuscripciones();
      }
    } catch (error) {
      console.error("suscripcion_accion_error", accion, error);
      avisarError(traducir("js.comun.error"));
    } finally {
      if (!exito) botones.forEach(elemento => { elemento.disabled = false; });
    }
  });
})();
