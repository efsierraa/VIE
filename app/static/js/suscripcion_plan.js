(() => {
  "use strict";

  const formularioPlan = document.querySelector("[data-plan-form]");
  if (formularioPlan) {
    const radios = Array.from(document.querySelectorAll('input[name="plan"]'));
    const opciones = Array.from(
      document.querySelectorAll(".suscripcion-plan-opcion"),
    );
    const bloqueOrganizacion = formularioPlan.querySelector(
      "[data-plan-organizacion]",
    );
    const selectorCantidad = formularioPlan.querySelector(
      "[data-cantidad-conjuntos]",
    );
    const contenedorExtra = formularioPlan.querySelector(
      '[data-conjuntos-extra][data-conjuntos-modo="extras"]',
    );
    const plantillaExtra = document.getElementById("plan-extra-plantilla");
    const avisoPrueba = document.querySelector("[data-plan-prueba-aviso]");

    const clonarFila = (plantilla) => {
      const modelo =
        plantilla && plantilla.content
          ? plantilla.content.firstElementChild
          : null;
      return modelo ? modelo.cloneNode(true) : null;
    };

    const sincronizarExtra = () => {
      if (!selectorCantidad || !contenedorExtra || !plantillaExtra) return;
      const minimo = Number(selectorCantidad.min) || 2;
      const maximo = Number(selectorCantidad.max) || Infinity;
      const total = Math.min(
        maximo,
        Math.max(minimo, Number(selectorCantidad.value) || minimo),
      );
      const deseadas = total - 1;
      while (contenedorExtra.children.length > deseadas) {
        contenedorExtra.lastElementChild.remove();
      }
      while (contenedorExtra.children.length < deseadas) {
        const fila = clonarFila(plantillaExtra);
        if (!fila) return;
        contenedorExtra.appendChild(fila);
      }
    };

    const actualizarPlan = () => {
      const elegido = radios.find((radio) => radio.checked);
      const esOrganizacion = Boolean(
        elegido && elegido.value === "organizacion",
      );
      if (bloqueOrganizacion) {
        bloqueOrganizacion.hidden = !esOrganizacion;
        bloqueOrganizacion
          .querySelectorAll("input, select")
          .forEach((campo) => {
            campo.disabled = !esOrganizacion;
          });
      }
      opciones.forEach((opcion) => {
        const radio = opcion.querySelector('input[name="plan"]');
        opcion.classList.toggle(
          "plan-seleccionado",
          Boolean(radio && radio.checked),
        );
      });
      if (avisoPrueba) avisoPrueba.hidden = !esOrganizacion;
      if (esOrganizacion) sincronizarExtra();
    };

    // Las tarjetas de plan viven junto al formulario y se asocian con el
    // atributo form; por eso los radios se buscan en el documento.
    window.addEventListener("pageshow", actualizarPlan);

    radios.forEach((radio) => radio.addEventListener("change", actualizarPlan));
    if (selectorCantidad)
      selectorCantidad.addEventListener("change", sincronizarExtra);
    actualizarPlan();
  }

  const formularioOrganizacion = document.querySelector(
    "[data-organizacion-form]",
  );
  if (formularioOrganizacion) {
    const selector = formularioOrganizacion.querySelector(
      "[data-cantidad-conjuntos]",
    );
    const contenedor = formularioOrganizacion.querySelector(
      '[data-conjuntos-extra][data-conjuntos-modo="total"]',
    );
    const plantilla = document.getElementById(
      "organizacion-conjunto-plantilla",
    );
    if (selector && contenedor && plantilla) {
      const clonarFilaOrganizacion = () => {
        const modelo = plantilla.content
          ? plantilla.content.firstElementChild
          : null;
        return modelo ? modelo.cloneNode(true) : null;
      };
      const sincronizar = () => {
        const minimo = Number(selector.min) || 1;
        const maximo = Number(selector.max) || Infinity;
        const total = Math.min(
          maximo,
          Math.max(minimo, Number(selector.value) || minimo),
        );
        // Se conservan las filas existentes: sólo se quitan las sobrantes o se
        // añaden al final, sin destruir los valores ya escritos al aumentar.
        while (contenedor.children.length > total) {
          contenedor.lastElementChild.remove();
        }
        while (contenedor.children.length < total) {
          const fila = clonarFilaOrganizacion();
          if (!fila) return;
          contenedor.appendChild(fila);
        }
      };
      selector.addEventListener("change", sincronizar);
      sincronizar();
    }
  }
})();
