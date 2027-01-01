// Combobox remoto accesible para seleccionar organizaciones o conjuntos en
// /plataforma sin volcar cientos o miles de <option> en el HTML (#460).
(function () {
  const DEBOUNCE_MS = 250;
  let secuenciaLista = 0;
  const instancias = [];
  let clickGlobalRegistrado = false;

  function textoI18n(clave, vars) {
    if (typeof window.tSeguro === "function")
      return window.tSeguro(clave, vars);
    if (typeof window.t === "function") return window.t(clave, vars);
    return clave;
  }

  function idPositivo(valor) {
    const numero = Number(valor);
    return Number.isInteger(numero) && numero > 0 ? numero : null;
  }

  function etiquetaOpcion(item, tipo) {
    if (!item || typeof item !== "object") return "";
    if (tipo === "conjunto") {
      const partes = [String(item.name || "")];
      if (item.code) partes.push(`(${item.code})`);
      if (item.organization_name) partes.push(`· ${item.organization_name}`);
      return partes.filter(Boolean).join(" ").trim();
    }
    return String(item.name || "").trim();
  }

  function registrarClickGlobal() {
    if (clickGlobalRegistrado) return;
    clickGlobalRegistrado = true;
    document.addEventListener("click", (ev) => {
      const objetivo = ev.target instanceof Node ? ev.target : null;
      instancias.forEach((inst) => {
        if (!objetivo || !inst.contenedor.contains(objetivo)) {
          inst.alSalir();
        }
      });
    });
  }

  function configurarCombobox(contenedor) {
    if (!contenedor || contenedor.dataset.comboboxListo === "1") return;
    const urlBase = contenedor.dataset.comboboxUrl || "";
    const tipo = contenedor.dataset.comboboxTipo || "organizacion";
    const opcional = contenedor.dataset.comboboxOpcional === "1";
    const valorInput = contenedor.querySelector("[data-combobox-valor]");
    const entrada = contenedor.querySelector("[data-combobox-entrada]");
    const lista = contenedor.querySelector("[data-combobox-lista]");
    const vacioNodo = contenedor.querySelector("[data-combobox-vacio]");
    const masNodo = contenedor.querySelector("[data-combobox-mas]");
    const estado = contenedor.querySelector("[data-combobox-estado]");
    const btnLimpiar = contenedor.querySelector("[data-combobox-limpiar]");
    if (
      !urlBase ||
      !(valorInput instanceof HTMLInputElement) ||
      !(entrada instanceof HTMLInputElement) ||
      !(lista instanceof HTMLElement)
    ) {
      return;
    }
    contenedor.dataset.comboboxListo = "1";
    if (!lista.id) {
      secuenciaLista += 1;
      lista.id = `combobox-lista-${secuenciaLista}`;
      entrada.setAttribute("aria-controls", lista.id);
    }

    let opciones = [];
    let indiceActivo = -1;
    let temporizador = null;
    let controlador = null;
    let pedidoActual = 0;

    function anunciar(mensaje) {
      if (estado) estado.textContent = mensaje || "";
    }

    function actualizarLimpiar() {
      if (!btnLimpiar) return;
      btnLimpiar.hidden = !(valorInput.value || entrada.value.trim());
    }

    function cerrarLista() {
      lista.hidden = true;
      if (vacioNodo) {
        vacioNodo.hidden = true;
        vacioNodo.textContent = "";
      }
      if (masNodo) {
        masNodo.hidden = true;
        masNodo.textContent = "";
      }
      entrada.setAttribute("aria-expanded", "false");
      entrada.setAttribute("aria-activedescendant", "");
      indiceActivo = -1;
    }

    function emitirCambioValor() {
      valorInput.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function seleccionar(item) {
      const id = item ? idPositivo(item.id) : null;
      if (!id) return;
      const etiqueta = etiquetaOpcion(item, tipo);
      valorInput.value = String(id);
      entrada.value = etiqueta;
      entrada.dataset.etiquetaSeleccionada = etiqueta;
      actualizarLimpiar();
      cerrarLista();
      emitirCambioValor();
    }

    function limpiarSeleccion() {
      valorInput.value = "";
      entrada.value = "";
      entrada.dataset.etiquetaSeleccionada = "";
      actualizarLimpiar();
      cerrarLista();
      emitirCambioValor();
    }

    function marcarActivo(nuevoIndice) {
      const nodos = lista.querySelectorAll('[role="option"]');
      if (!nodos.length) {
        indiceActivo = -1;
        entrada.setAttribute("aria-activedescendant", "");
        return;
      }
      const acotado =
        ((nuevoIndice % nodos.length) + nodos.length) % nodos.length;
      indiceActivo = acotado;
      nodos.forEach((nodo, idx) => {
        const activo = idx === acotado;
        nodo.setAttribute("aria-selected", activo ? "true" : "false");
        nodo.classList.toggle("activo", activo);
        if (activo) {
          entrada.setAttribute("aria-activedescendant", nodo.id);
          if (typeof nodo.scrollIntoView === "function") {
            nodo.scrollIntoView({ block: "nearest" });
          }
        }
      });
    }

    function pintarOpciones(items, hasMore = false) {
      opciones = Array.isArray(items)
        ? items.filter((it) => it && idPositivo(it.id) !== null)
        : [];
      lista.textContent = "";
      indiceActivo = -1;
      entrada.setAttribute("aria-activedescendant", "");
      if (!opciones.length) {
        lista.hidden = true;
        if (masNodo) {
          masNodo.hidden = true;
          masNodo.textContent = "";
        }
        if (vacioNodo) {
          vacioNodo.textContent = textoI18n(
            "plataforma.combobox_sin_resultados",
          );
          vacioNodo.hidden = false;
        }
        entrada.setAttribute("aria-expanded", "false");
        anunciar(textoI18n("plataforma.combobox_sin_resultados"));
        return;
      }
      if (vacioNodo) {
        vacioNodo.hidden = true;
        vacioNodo.textContent = "";
      }
      const baseId = lista.id;
      opciones.forEach((item, idx) => {
        const li = document.createElement("li");
        li.setAttribute("role", "option");
        li.setAttribute("aria-selected", "false");
        li.id = `${baseId}-op-${idx}`;
        li.className = "combobox-opcion";
        li.textContent = etiquetaOpcion(item, tipo);
        li.addEventListener("mousedown", (ev) => {
          ev.preventDefault();
        });
        li.addEventListener("click", () => seleccionar(item));
        lista.appendChild(li);
      });
      lista.hidden = false;
      entrada.setAttribute("aria-expanded", "true");
      const avisoMas = hasMore
        ? textoI18n("plataforma.combobox_mas_resultados", {
            n: opciones.length,
          })
        : "";
      if (masNodo) {
        masNodo.textContent = avisoMas;
        masNodo.hidden = !avisoMas;
      }
      anunciar(
        avisoMas ||
          textoI18n("plataforma.combobox_resultados", { n: opciones.length }),
      );
    }

    async function consultar(texto) {
      pedidoActual += 1;
      const turno = pedidoActual;
      if (controlador) controlador.abort();
      controlador =
        typeof AbortController === "function" ? new AbortController() : null;
      const url = `${urlBase}?q=${encodeURIComponent(texto)}`;
      entrada.setAttribute("aria-busy", "true");
      anunciar(textoI18n("plataforma.combobox_buscando"));
      try {
        const respuesta = await fetch(url, {
          credentials: "same-origin",
          signal: controlador ? controlador.signal : undefined,
        });
        if (turno !== pedidoActual) return;
        if (!respuesta.ok) {
          cerrarLista();
          anunciar(textoI18n("plataforma.combobox_error"));
          return;
        }
        const datos = await respuesta.json().catch(() => null);
        if (turno !== pedidoActual) return;
        pintarOpciones(
          datos && Array.isArray(datos.items) ? datos.items : [],
          Boolean(datos && datos.has_more),
        );
      } catch (err) {
        if (err && err.name === "AbortError") return;
        if (turno !== pedidoActual) return;
        cerrarLista();
        anunciar(textoI18n("plataforma.combobox_error"));
      } finally {
        if (
          turno === pedidoActual &&
          typeof entrada.removeAttribute === "function"
        ) {
          entrada.removeAttribute("aria-busy");
        } else if (turno === pedidoActual) {
          entrada.setAttribute("aria-busy", "false");
        }
      }
    }

    function programarConsulta(texto) {
      clearTimeout(temporizador);
      temporizador = setTimeout(() => {
        void consultar(texto);
      }, DEBOUNCE_MS);
    }

    function alSalir() {
      cerrarLista();
      if (opcional && !valorInput.value && entrada.value.trim()) {
        entrada.value = "";
        actualizarLimpiar();
      }
    }

    entrada.addEventListener("focus", () => {
      const texto =
        entrada.value === (entrada.dataset.etiquetaSeleccionada || "")
          ? ""
          : entrada.value.trim();
      void consultar(texto);
    });

    entrada.addEventListener("input", () => {
      const texto = entrada.value;
      const previa = entrada.dataset.etiquetaSeleccionada || "";
      if (texto !== previa && valorInput.value) {
        // Evita enviar un id anterior cuando la persona escribe otra búsqueda.
        valorInput.value = "";
        entrada.dataset.etiquetaSeleccionada = "";
        emitirCambioValor();
      }
      actualizarLimpiar();
      programarConsulta(texto.trim());
    });

    entrada.addEventListener("keydown", (ev) => {
      if (ev.key === "ArrowDown") {
        ev.preventDefault();
        if (lista.hidden) {
          void consultar(entrada.value.trim());
          return;
        }
        marcarActivo(indiceActivo + 1);
        return;
      }
      if (ev.key === "ArrowUp") {
        ev.preventDefault();
        if (!lista.hidden) marcarActivo(indiceActivo - 1);
        return;
      }
      if (ev.key === "Enter" && !lista.hidden) {
        const elegido =
          indiceActivo >= 0
            ? opciones[indiceActivo]
            : opciones.length === 1
              ? opciones[0]
              : null;
        if (elegido) {
          ev.preventDefault();
          seleccionar(elegido);
        }
        return;
      }
      if (
        ev.key === "Escape" &&
        (!lista.hidden || (vacioNodo && !vacioNodo.hidden))
      ) {
        ev.preventDefault();
        cerrarLista();
      }
    });

    contenedor.addEventListener("focusout", (ev) => {
      const siguiente =
        ev.relatedTarget instanceof Node ? ev.relatedTarget : null;
      if (!siguiente || !contenedor.contains(siguiente)) {
        alSalir();
      }
    });

    if (btnLimpiar) {
      btnLimpiar.addEventListener("click", () => {
        limpiarSeleccion();
        entrada.focus();
      });
    }

    instancias.push({ contenedor, alSalir });
    registrarClickGlobal();
    actualizarLimpiar();
  }

  function inicializarComboboxPlataforma(raiz = document) {
    raiz.querySelectorAll("[data-combobox-url]").forEach(configurarCombobox);
  }

  if (typeof window !== "undefined") {
    window.inicializarComboboxPlataforma = inicializarComboboxPlataforma;
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () =>
      inicializarComboboxPlataforma(document),
    );
  } else {
    inicializarComboboxPlataforma(document);
  }
})();
