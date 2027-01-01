// Selector rápido de conjunto para `org_admin` (#467) y protección multi-pestaña.
(() => {
  const dialogo = document.getElementById("dialogo-cambiar-conjunto");
  const botonAbrir = document.getElementById("org-switcher-abrir");
  const botonCerrar = document.getElementById("org-switcher-cerrar");
  const entrada = document.getElementById("org-switcher-entrada");
  const lista = document.getElementById("org-switcher-lista");
  const estado = document.getElementById("org-switcher-estado");
  const avisoMas = document.getElementById("org-switcher-mas");
  const bannerConflicto = document.getElementById("org-conflicto-pestana");
  const botonRecargar = document.getElementById("org-conflicto-recargar");

  const t = (clave, vars) =>
    typeof window.t === "function" ? window.t(clave, vars) : clave;

  const conjuntoActivoInicial = document.body.dataset.conjuntoActivo || "";

  // Protección multi-pestaña: adjunta X-Vie-Conjunto-Id en mutaciones del mismo origen
  // y muestra un aviso claro con recarga si otra pestaña cambió el conjunto activo (409).
  if (conjuntoActivoInicial && typeof window.fetch === "function") {
    const fetchOriginal = window.fetch.bind(window);
    window.fetch = async (recurso, opciones = {}) => {
      const urlStr =
        typeof recurso === "string"
          ? recurso
          : recurso instanceof URL
            ? recurso.href
            : recurso && typeof recurso.url === "string"
              ? recurso.url
              : "";
      const metodo = String(
        opciones.method ||
          (recurso && typeof recurso === "object" && "method" in recurso
            ? recurso.method
            : "GET") ||
          "GET",
      ).toUpperCase();
      let mismoOrigen;
      let ruta = "";
      try {
        const parsed = new URL(urlStr, window.location.origin);
        mismoOrigen = parsed.origin === window.location.origin;
        ruta = parsed.pathname;
      } catch {
        mismoOrigen = false;
      }
      const esMutacion =
        mismoOrigen &&
        ruta !== "/org/cambiar-conjunto" &&
        ["POST", "PUT", "PATCH", "DELETE"].includes(metodo);
      let opts = opciones;
      if (esMutacion) {
        const headers = new Headers(
          opciones.headers ||
            (recurso && typeof recurso === "object" && "headers" in recurso
              ? recurso.headers
              : undefined),
        );
        if (!headers.has("X-Vie-Conjunto-Id")) {
          headers.set("X-Vie-Conjunto-Id", conjuntoActivoInicial);
        }
        opts = { ...opciones, headers };
      }
      const resp = await fetchOriginal(recurso, opts);
      if (
        esMutacion &&
        resp.status === 409 &&
        resp.headers.get("X-Vie-Error") === "conjunto_cambiado" &&
        bannerConflicto
      ) {
        bannerConflicto.hidden = false;
        bannerConflicto.scrollIntoView({
          behavior: "smooth",
          block: "nearest",
        });
      }
      return resp;
    };
  }

  if (botonRecargar) {
    botonRecargar.addEventListener("click", () => window.location.reload());
  }

  if (!dialogo || !botonAbrir || !entrada || !lista || !estado) return;

  let temporizador = null;
  let controlador = null;
  let indiceActivo = -1;
  let opcionesActuales = [];

  function abrirDialogo() {
    if (typeof dialogo.showModal === "function") {
      dialogo.showModal();
    } else {
      dialogo.setAttribute("open", "");
    }
    entrada.value = "";
    entrada.setAttribute("aria-expanded", "true");
    entrada.focus();
    cargar("");
  }

  function cerrarDialogo() {
    entrada.setAttribute("aria-expanded", "false");
    entrada.setAttribute("aria-activedescendant", "");
    if (typeof dialogo.close === "function") {
      dialogo.close();
    } else {
      dialogo.removeAttribute("open");
    }
    botonAbrir.focus();
  }

  function marcarActivo(nuevoIndice) {
    const items = lista.querySelectorAll('li[role="option"]');
    if (!items.length) {
      indiceActivo = -1;
      entrada.setAttribute("aria-activedescendant", "");
      return;
    }
    indiceActivo = Math.max(0, Math.min(items.length - 1, nuevoIndice));
    items.forEach((el, idx) => {
      const activo = idx === indiceActivo;
      el.classList.toggle("activa", activo);
      el.setAttribute("aria-selected", activo ? "true" : "false");
      if (activo) {
        entrada.setAttribute("aria-activedescendant", el.id);
        el.scrollIntoView({ block: "nearest" });
      }
    });
  }

  async function seleccionarConjunto(item) {
    if (!item || !item.id) return;
    lista.setAttribute("aria-busy", "true");
    estado.textContent = t("org.switcher_cambiando");
    try {
      const form = new URLSearchParams();
      form.set("conjunto_id", String(item.id));
      form.set("siguiente", window.location.pathname || "/admin");
      const resp = await fetch("/org/cambiar-conjunto", {
        method: "POST",
        headers: {
          "Content-Type": "application/x-www-form-urlencoded",
          Accept: "application/json",
        },
        body: form.toString(),
      });
      if (!resp.ok) {
        estado.textContent = t("org.switcher_error");
        return;
      }
      const datos = await resp.json();
      window.location.assign(datos.redirect || "/admin");
    } catch {
      estado.textContent = t("org.switcher_error");
    } finally {
      lista.setAttribute("aria-busy", "false");
    }
  }

  function renderizar(datos) {
    opcionesActuales = Array.isArray(datos.items) ? datos.items : [];
    lista.textContent = "";
    indiceActivo = -1;
    entrada.setAttribute("aria-activedescendant", "");

    if (!opcionesActuales.length) {
      estado.textContent = t("org.switcher_sin_resultados");
      if (avisoMas) avisoMas.hidden = true;
      return;
    }

    opcionesActuales.forEach((item, idx) => {
      const li = document.createElement("li");
      li.id = `org-switcher-op-${item.id}`;
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", item.es_activo ? "true" : "false");
      li.className = "org-switcher-opcion" + (item.es_activo ? " actual" : "");

      const linea = document.createElement("span");
      linea.className = "org-switcher-nombre";
      linea.textContent = item.name;
      li.appendChild(linea);

      const meta = document.createElement("span");
      meta.className = "org-switcher-meta";
      const cod = document.createElement("code");
      cod.textContent = item.code;
      meta.appendChild(cod);
      if (item.es_activo) {
        const chip = document.createElement("span");
        chip.className = "chip estado-activo";
        chip.textContent = t("org.switcher_actual");
        meta.appendChild(chip);
      } else if (!item.suscripcion_activa) {
        const chip = document.createElement("span");
        chip.className = "chip pendiente";
        chip.textContent = t("estado.vencida");
        meta.appendChild(chip);
      }
      li.appendChild(meta);

      li.addEventListener("click", () => seleccionarConjunto(item));
      li.addEventListener("mouseenter", () => marcarActivo(idx));
      lista.appendChild(li);
    });

    if (avisoMas) {
      if (datos.has_more) {
        avisoMas.textContent = t("org.switcher_mas_resultados");
        avisoMas.hidden = false;
      } else {
        avisoMas.hidden = true;
      }
    }
    estado.textContent = t("org.switcher_resultados", {
      n: opcionesActuales.length,
    });
    marcarActivo(0);
  }

  async function cargar(q) {
    if (controlador) controlador.abort();
    controlador = new AbortController();
    lista.setAttribute("aria-busy", "true");
    estado.textContent = t("org.switcher_buscando");
    try {
      const url = `/api/org/conjuntos/buscar?limit=20&q=${encodeURIComponent(q)}`;
      const resp = await fetch(url, {
        headers: { Accept: "application/json" },
        signal: controlador.signal,
      });
      if (!resp.ok) {
        estado.textContent = t("org.switcher_error");
        return;
      }
      const datos = await resp.json();
      renderizar(datos);
    } catch (err) {
      if (err && err.name === "AbortError") return;
      estado.textContent = t("org.switcher_error");
    } finally {
      lista.setAttribute("aria-busy", "false");
    }
  }

  botonAbrir.addEventListener("click", abrirDialogo);
  if (botonCerrar) botonCerrar.addEventListener("click", cerrarDialogo);
  dialogo.addEventListener("cancel", (e) => {
    e.preventDefault();
    cerrarDialogo();
  });
  dialogo.addEventListener("close", () => {
    entrada.setAttribute("aria-expanded", "false");
    entrada.setAttribute("aria-activedescendant", "");
  });

  entrada.addEventListener("input", () => {
    if (temporizador) clearTimeout(temporizador);
    const texto = entrada.value.trim();
    temporizador = setTimeout(() => cargar(texto), 150);
  });

  entrada.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      marcarActivo(indiceActivo + 1);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      marcarActivo(indiceActivo - 1);
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (indiceActivo >= 0 && opcionesActuales[indiceActivo]) {
        seleccionarConjunto(opcionesActuales[indiceActivo]);
      }
    } else if (e.key === "Escape") {
      e.preventDefault();
      cerrarDialogo();
    }
  });
})();
