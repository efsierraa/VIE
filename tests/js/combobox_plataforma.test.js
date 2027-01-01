// Pruebas unitarias del combobox remoto accesible de /plataforma (#460).
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { expect, test } = require("bun:test");

const RAIZ = path.resolve(__dirname, "..", "..");
const COMBOBOX_JS = path.join(
  RAIZ,
  "app",
  "static",
  "js",
  "combobox_plataforma.js",
);

class NodoFalso {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.id = "";
    this.className = "";
    this.hidden = false;
    this.value = "";
    this.type = "";
    this.dataset = {};
    this.attrs = {};
    this.children = [];
    this.listeners = {};
    this._textContent = "";
    this.classList = {
      toggle: (clase, activo) => {
        const actuales = new Set(this.className.split(/\s+/).filter(Boolean));
        if (activo) actuales.add(clase);
        else actuales.delete(clase);
        this.className = Array.from(actuales).join(" ");
      },
    };
  }
  get textContent() {
    return this._textContent;
  }
  set textContent(valor) {
    this._textContent = String(valor ?? "");
    if (this._textContent === "") this.children = [];
  }
  setAttribute(k, v) {
    this.attrs[k] = String(v);
  }
  removeAttribute(k) {
    delete this.attrs[k];
  }
  getAttribute(k) {
    return this.attrs[k] ?? null;
  }
  appendChild(hijo) {
    this.children.push(hijo);
    return hijo;
  }
  addEventListener(tipo, fn) {
    if (!this.listeners[tipo]) this.listeners[tipo] = [];
    this.listeners[tipo].push(fn);
  }
  dispatchEvent(ev) {
    (this.listeners[ev.type] || []).forEach((fn) => fn(ev));
  }
  querySelectorAll(sel) {
    if (sel === '[role="option"]') {
      return this.children.filter((h) => h.attrs.role === "option");
    }
    return [];
  }
  focus() {
    this.enfocado = true;
  }
  contains(otro) {
    return otro === this || this.children.includes(otro);
  }
}

class InputFalso extends NodoFalso {
  constructor() {
    super("input");
  }
}

function crearEntorno({ fetchFn, tipo = "organizacion", opcional = false }) {
  const valorInput = new InputFalso();
  valorInput.type = "hidden";
  valorInput.value = "10";
  const entrada = new InputFalso();
  entrada.type = "search";
  entrada.value = "Org Inicial";
  entrada.dataset.etiquetaSeleccionada = "Org Inicial";
  const lista = new NodoFalso("ul");
  lista.id = "cb-lista";
  lista.hidden = true;
  const vacioNodo = new NodoFalso("p");
  vacioNodo.hidden = true;
  const masNodo = new NodoFalso("p");
  masNodo.hidden = true;
  const estado = new NodoFalso("span");
  const limpiar = opcional ? new NodoFalso("button") : null;
  const contenedor = new NodoFalso("div");
  contenedor.dataset = {
    comboboxUrl: "/api/plataforma/organizaciones/buscar",
    comboboxTipo: tipo,
    comboboxOpcional: opcional ? "1" : "0",
  };
  contenedor.querySelector = (sel) => {
    if (sel === "[data-combobox-valor]") return valorInput;
    if (sel === "[data-combobox-entrada]") return entrada;
    if (sel === "[data-combobox-lista]") return lista;
    if (sel === "[data-combobox-vacio]") return vacioNodo;
    if (sel === "[data-combobox-mas]") return masNodo;
    if (sel === "[data-combobox-estado]") return estado;
    if (sel === "[data-combobox-limpiar]") return limpiar;
    return null;
  };
  const docListeners = {};
  const document = {
    readyState: "complete",
    querySelectorAll: (sel) =>
      sel === "[data-combobox-url]" ? [contenedor] : [],
    createElement: (tag) => new NodoFalso(tag),
    addEventListener(tipoEv, fn) {
      if (!docListeners[tipoEv]) docListeners[tipoEv] = [];
      docListeners[tipoEv].push(fn);
    },
  };
  const window = {
    tSeguro: (clave, vars) =>
      vars && vars.n !== undefined ? `${clave}:${vars.n}` : clave,
  };
  const cambiosValor = [];
  valorInput.addEventListener("change", () =>
    cambiosValor.push(valorInput.value),
  );

  const ctx = vm.createContext({
    window,
    document,
    fetch: fetchFn,
    Event: class {
      constructor(type) {
        this.type = type;
      }
    },
    Node: NodoFalso,
    HTMLElement: NodoFalso,
    HTMLInputElement: InputFalso,
    AbortController: class {
      constructor() {
        this.signal = {};
      }
      abort() {}
    },
    setTimeout: (fn) => {
      fn();
      return 1;
    },
    clearTimeout() {},
    encodeURIComponent,
    console,
  });
  vm.runInContext(fs.readFileSync(COMBOBOX_JS, "utf8"), ctx);
  return {
    contenedor,
    valorInput,
    entrada,
    lista,
    vacioNodo,
    masNodo,
    estado,
    limpiar,
    cambiosValor,
  };
}

test("combobox limpia id previo al editar texto y selecciona por teclado sin XSS", async () => {
  const urls = [];
  const { valorInput, entrada, lista, estado, cambiosValor } = crearEntorno({
    fetchFn: async (url) => {
      urls.push(url);
      return {
        ok: true,
        json: async () => ({
          ok: true,
          items: [
            { id: 42, name: "<img src=x onerror=alert(1)> Norte" },
            { id: 43, name: "Sur" },
          ],
        }),
      };
    },
  });

  entrada.value = "Norte";
  entrada.dispatchEvent({ type: "input" });
  await new Promise((r) => setTimeout(r, 0));

  // Al escribir texto distinto, se limpia inmediatamente el id anterior para evitar cross-tenant.
  expect(valorInput.value).toBe("");
  expect(urls[0]).toContain("?q=Norte");
  expect(lista.hidden).toBe(false);
  expect(lista.children.length).toBe(2);
  // El contenido va por textContent plano, nunca como HTML interpretado.
  expect(lista.children[0].textContent).toBe(
    "<img src=x onerror=alert(1)> Norte",
  );
  expect(estado.textContent).toBe("plataforma.combobox_resultados:2");

  // Navegación con ArrowDown + Enter selecciona el primer ítem.
  let prevenido = false;
  entrada.dispatchEvent({
    type: "keydown",
    key: "ArrowDown",
    preventDefault() {
      prevenido = true;
    },
  });
  expect(prevenido).toBe(true);
  expect(entrada.getAttribute("aria-activedescendant")).toBe("cb-lista-op-0");

  entrada.dispatchEvent({
    type: "keydown",
    key: "Enter",
    preventDefault() {},
  });
  expect(valorInput.value).toBe("42");
  expect(entrada.value).toBe("<img src=x onerror=alert(1)> Norte");
  expect(lista.hidden).toBe(true);
  expect(cambiosValor).toEqual(["", "42"]);
});

test("combobox de conjunto muestra código y organización y permite limpiar", async () => {
  const { valorInput, entrada, lista, limpiar } = crearEntorno({
    tipo: "conjunto",
    opcional: true,
    fetchFn: async () => ({
      ok: true,
      json: async () => ({
        ok: true,
        items: [
          {
            id: 7,
            name: "Torres Sol",
            code: "sol01",
            organization_name: "Grupo Alfa",
          },
        ],
      }),
    }),
  });

  entrada.dispatchEvent({ type: "focus" });
  await new Promise((r) => setTimeout(r, 0));

  expect(lista.children[0].textContent).toBe("Torres Sol (sol01) · Grupo Alfa");
  lista.children[0].dispatchEvent({ type: "click" });
  expect(valorInput.value).toBe("7");
  expect(limpiar.hidden).toBe(false);

  limpiar.dispatchEvent({ type: "click" });
  expect(valorInput.value).toBe("");
  expect(entrada.value).toBe("");
});

test("combobox descarta items sin id válido y muestra estado vacío fuera del listbox", async () => {
  const { entrada, lista, vacioNodo, estado } = crearEntorno({
    fetchFn: async () => ({
      ok: true,
      json: async () => ({
        ok: true,
        items: [{ name: "Sin id" }, { id: -1, name: "Negativo" }],
      }),
    }),
  });

  entrada.value = "Nada";
  entrada.dispatchEvent({ type: "input" });
  await new Promise((r) => setTimeout(r, 0));

  expect(lista.hidden).toBe(true);
  expect(lista.children.length).toBe(0);
  expect(vacioNodo.hidden).toBe(false);
  expect(vacioNodo.textContent).toBe("plataforma.combobox_sin_resultados");
  expect(estado.textContent).toBe("plataforma.combobox_sin_resultados");
});

test("combobox anuncia carga con aria-busy y muestra pista has_more fuera del listbox", async () => {
  let resolverFetch;
  const { entrada, lista, masNodo, estado } = crearEntorno({
    fetchFn: () =>
      new Promise((resolve) => {
        resolverFetch = resolve;
      }),
  });

  entrada.value = "Org";
  entrada.dispatchEvent({ type: "input" });
  expect(entrada.getAttribute("aria-busy")).toBe("true");
  expect(estado.textContent).toBe("plataforma.combobox_buscando");

  resolverFetch({
    ok: true,
    json: async () => ({
      ok: true,
      items: [
        { id: 1, name: "Org 1" },
        { id: 2, name: "Org 2" },
      ],
      has_more: true,
    }),
  });
  await new Promise((r) => setTimeout(r, 0));

  expect(entrada.getAttribute("aria-busy")).toBe(null);
  expect(lista.children.length).toBe(2);
  expect(masNodo.hidden).toBe(false);
  expect(masNodo.textContent).toBe("plataforma.combobox_mas_resultados:2");
  expect(estado.textContent).toBe("plataforma.combobox_mas_resultados:2");
});
