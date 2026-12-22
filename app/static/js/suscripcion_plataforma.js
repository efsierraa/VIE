// Acciones de suscripciones en /plataforma: configuración y activación manual.
// Reutiliza `pedir` de plataforma.js para el manejo común de errores y sesión.

(() => {
  const traducir = clave =>
    typeof window.tSeguro === "function" ? window.tSeguro(clave) : clave;

  const pedirSeguro = async (url, metodo, datos) => {
    if (typeof window.pedir !== "function") {
      alert(traducir("js.comun.error"));
      return null;
    }
    return window.pedir(url, metodo, datos);
  };

  const avisar = texto => {
    if (typeof window.avisarEnPagina === "function") {
      window.avisarEnPagina("suscripciones-aviso", texto);
    } else {
      alert(texto);
    }
  };

  const enteroValido = campo => {
    if (!campo) return null;
    const texto = campo.value.trim();
    if (!/^\d+$/.test(texto)) return null;
    const valor = Number(texto);
    if (!Number.isInteger(valor)) return null;
    const minimo = campo.min === "" ? -Infinity : Number(campo.min);
    const maximo = campo.max === "" ? Infinity : Number(campo.max);
    const lo = Number.isFinite(minimo) ? minimo : -Infinity;
    const hi = Number.isFinite(maximo) ? maximo : Infinity;
    return valor >= lo && valor <= hi ? valor : null;
  };

  const formSuscripciones = document.getElementById("suscripciones-config-form");
  if (formSuscripciones) {
    formSuscripciones.addEventListener("submit", async evento => {
      evento.preventDefault();
      const boton = formSuscripciones.querySelector("button[type=submit]");
      if (boton) boton.disabled = true;
      try {
        const precio = enteroValido(formSuscripciones.elements.precio_cop);
        if (precio === null) {
          avisar(traducir("suscripcion.error.precio_invalido"));
          return;
        }
        const limite = enteroValido(formSuscripciones.elements.limite_usuarios);
        if (limite === null) {
          avisar(traducir("suscripcion.error.limite_invalido"));
          return;
        }
        const diasGracia = enteroValido(formSuscripciones.elements.dias_gracia);
        if (diasGracia === null) {
          avisar(traducir("suscripcion.error.gracia_invalida"));
          return;
        }
        const email = formSuscripciones.elements.email_ventas.value.trim();
        if (!email) {
          avisar(traducir("suscripcion.error.email_invalido"));
          return;
        }
        const respuesta = await pedirSeguro(
          "/api/plataforma/suscripciones/config",
          "PATCH",
          {
            precio_cop: precio,
            limite_usuarios: limite,
            dias_gracia: diasGracia,
            email_ventas: email
          }
        );
        if (respuesta) avisar(traducir("js.suscripcion.config_guardada"));
      } catch (error) {
        avisar(traducir("js.comun.error"));
      } finally {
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
    history.replaceState(null, "", "#suscripciones-config");
    location.reload();
  };

  document.addEventListener("click", async evento => {
    const origen = evento.target instanceof Element ? evento.target : null;
    const boton = origen ? origen.closest("button[data-suscripcion-accion]") : null;
    if (!boton || boton.disabled) return;
    const accion = boton.dataset.suscripcionAccion;
    const solicitudId = Number(boton.dataset.solicitudId);
    if (!Number.isInteger(solicitudId) || solicitudId <= 0) return;
    boton.disabled = true;
    try {
      if (accion === "solicitud-descartar") {
        if (!confirm(traducir("js.suscripcion.confirmar_descartar"))) return;
        const respuesta = await pedirSeguro(
          `/api/plataforma/suscripciones/solicitudes/${solicitudId}/descartar`, "POST", {}
        );
        if (respuesta) recargarSuscripciones();
        return;
      }
      if (accion !== "solicitud-activar") return;
      const referencia = prompt(traducir("js.suscripcion.referencia_prompt"));
      if (referencia === null) return;
      if (!confirm(traducir("js.suscripcion.confirmar_activar"))) return;
      const url = `/api/plataforma/suscripciones/solicitudes/${solicitudId}/activar`;
      const respuesta = await pedirSeguro(
        url, "POST", {referencia: referencia.trim().slice(0, 500) || null}
      );
      if (respuesta) recargarSuscripciones();
    } catch (error) {
      avisar(traducir("js.comun.error"));
    } finally {
      boton.disabled = false;
    }
  });
})();
