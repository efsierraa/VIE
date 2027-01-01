(() => {
  "use strict";

  // Evita congelar el navegador si max_conjuntos_organizacion es alto (#466).
  const MAX_FILAS_INTERACTIVAS = 50;

  const sincronizarFilas = (
    selector,
    contenedor,
    plantilla,
    { minimoDefecto, offset = 0, aviso = null },
  ) => {
    const minimo = Number(selector.min) || minimoDefecto;
    const maximoServidor = Number(selector.max) || Infinity;
    const limiteDom = Math.min(maximoServidor, MAX_FILAS_INTERACTIVAS);
    const crudo = Number(selector.value);
    const solicitado = Number.isFinite(crudo)
      ? Math.max(minimo, Math.trunc(crudo))
      : minimo;
    const total = Math.min(limiteDom, solicitado);
    const deseadas = Math.max(0, total - offset);

    if (aviso) {
      aviso.hidden = !(
        solicitado > MAX_FILAS_INTERACTIVAS &&
        maximoServidor > MAX_FILAS_INTERACTIVAS
      );
    }

    const clonarFila = () => {
      const modelo =
        plantilla && plantilla.content
          ? plantilla.content.firstElementChild
          : null;
      return modelo ? modelo.cloneNode(true) : null;
    };

    // Conserva filas existentes para no perder texto escrito al aumentar.
    while (contenedor.children.length > deseadas) {
      contenedor.lastElementChild.remove();
    }
    const fragmento = document.createDocumentFragment();
    for (let i = contenedor.children.length; i < deseadas; i += 1) {
      const fila = clonarFila();
      if (!fila) break;
      fragmento.appendChild(fila);
    }
    if (fragmento.childNodes.length) contenedor.appendChild(fragmento);
  };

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
    const avisoLote = formularioPlan.querySelector("[data-cantidad-aviso]");
    const campoOrg = formularioPlan.querySelector('input[name="organizacion"]');
    const campoCodigoOrg = formularioPlan.querySelector(
      "[data-codigo-organizacion]",
    );

    const sugerirCodigoOrg = (nombre) => {
      // `CODIGO_ORG_RE` exige `org-` (4) + 2..36 caracteres = 6..40 en total.
      const slug = String(nombre || "")
        .normalize("NFKD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-+|-+$/g, "")
        .slice(0, 36)
        .replace(/-+$/g, "");
      return slug.length >= 2 ? `org-${slug}` : "";
    };

    let editadoManual = Boolean(campoCodigoOrg && campoCodigoOrg.value.trim());

    const sincronizarCodigoOrg = () => {
      if (!campoOrg || !campoCodigoOrg || editadoManual) return;
      campoCodigoOrg.value = sugerirCodigoOrg(campoOrg.value);
    };

    if (campoCodigoOrg) {
      campoCodigoOrg.addEventListener("input", () => {
        const valorActual = campoCodigoOrg.value.trim();
        const sugeridoActual = campoOrg ? sugerirCodigoOrg(campoOrg.value) : "";
        editadoManual = Boolean(valorActual) && valorActual !== sugeridoActual;
      });
    }
    if (campoOrg && campoCodigoOrg) {
      campoOrg.addEventListener("input", sincronizarCodigoOrg);
    }

    const sincronizarExtra = () => {
      if (!selectorCantidad || !contenedorExtra || !plantillaExtra) return;
      sincronizarFilas(selectorCantidad, contenedorExtra, plantillaExtra, {
        minimoDefecto: 2,
        offset: 1,
        aviso: avisoLote,
      });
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
      if (esOrganizacion) {
        if (selectorCantidad && Number(selectorCantidad.value) < 2) {
          selectorCantidad.value = "2";
        }
        sincronizarExtra();
        sincronizarCodigoOrg();
      }
    };

    window.addEventListener("pageshow", actualizarPlan);
    radios.forEach((radio) => radio.addEventListener("change", actualizarPlan));
    if (selectorCantidad) {
      selectorCantidad.addEventListener("change", sincronizarExtra);
      selectorCantidad.addEventListener("input", sincronizarExtra);
    }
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
    const avisoLote = formularioOrganizacion.querySelector(
      "[data-cantidad-aviso]",
    );
    if (selector && contenedor && plantilla) {
      const sincronizar = () => {
        sincronizarFilas(selector, contenedor, plantilla, {
          minimoDefecto: 1,
          offset: 0,
          aviso: avisoLote,
        });
      };
      selector.addEventListener("change", sincronizar);
      selector.addEventListener("input", sincronizar);
      sincronizar();
    }
  }
})();
