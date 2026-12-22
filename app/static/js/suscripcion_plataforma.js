// Acciones de suscripciones en /plataforma: configuración y activación manual.
// Reutiliza `pedir` de plataforma.js para el manejo común de errores y sesión.

(() => {
  const traducir = (clave, parametros) => {
    if (typeof window.tSeguro === "function") return window.tSeguro(clave, parametros);
    if (typeof window.t === "function") return window.t(clave, parametros);
    return clave;
  };

  const formSuscripciones = document.getElementById("suscripciones-config-form");
  if (formSuscripciones) {
    formSuscripciones.addEventListener("submit", async evento => {
      evento.preventDefault();
      const boton = formSuscripciones.querySelector("button[type=submit]");
      if (boton) boton.disabled = true;
      try {
        const datos = {
          precio_cop: Number(formSuscripciones.elements.precio_cop.value),
          limite_usuarios: Number(formSuscripciones.elements.limite_usuarios.value),
          dias_gracia: Number(formSuscripciones.elements.dias_gracia.value),
          email_ventas: formSuscripciones.elements.email_ventas.value.trim()
        };
        const respuesta = await pedir("/api/plataforma/suscripciones/config", "PATCH", datos);
        if (respuesta) {
          avisarEnPagina("suscripciones-aviso", traducir("js.suscripcion.config_guardada"));
        }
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

  const recargarSuscripciones = () => {
    if (typeof recordarDestino === "function") recordarDestino("#suscripciones-config");
    history.replaceState(null, "", "#suscripciones-config");
    location.reload();
  };

  document.addEventListener("click", async evento => {
    const origen = evento.target instanceof Element ? evento.target : null;
    const boton = origen ? origen.closest("button[data-suscripcion-accion]") : null;
    if (!boton || boton.disabled) return;
    const accion = boton.dataset.suscripcionAccion;
    const id = Number(boton.dataset.id);
    if (!Number.isInteger(id) || id <= 0) return;
    boton.disabled = true;
    try {
      if (accion === "solicitud-descartar") {
        if (!confirm(traducir("js.suscripcion.confirmar_descartar"))) return;
        const respuesta = await pedir(
          `/api/plataforma/suscripciones/solicitudes/${id}/descartar`, "POST", {}
        );
        if (respuesta) recargarSuscripciones();
        return;
      }
      if (accion !== "solicitud-activar" && accion !== "activar") return;
      const referencia = prompt(traducir("js.suscripcion.referencia_prompt"));
      if (referencia === null) return;
      if (!confirm(traducir("js.suscripcion.confirmar_activar"))) return;
      const url = accion === "solicitud-activar"
        ? `/api/plataforma/suscripciones/solicitudes/${id}/activar`
        : `/api/plataforma/suscripciones/${id}/activar`;
      const respuesta = await pedir(url, "POST", {referencia: referencia.trim() || null});
      if (respuesta) recargarSuscripciones();
    } finally {
      boton.disabled = false;
    }
  });
})();
