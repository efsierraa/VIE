// Pruebas unitarias de suscripcion_plan.js: tope de 50 filas interactivas (#466).
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { expect, test } = require("bun:test");

const RAIZ = path.resolve(__dirname, "..", "..");
const PLAN_JS = path.join(RAIZ, "app", "static", "js", "suscripcion_plan.js");

class NodoPlan {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.hidden = false;
    this.disabled = false;
    this.checked = false;
    this.value = "";
    this.min = "";
    this.max = "";
    this.children = [];
    this.listeners = {};
    this.classList = { toggle() {} };
  }
  get childNodes() {
    return this.children;
  }
  get firstElementChild() {
    return this.children[0] || null;
  }
  get lastElementChild() {
    return this.children[this.children.length - 1] || null;
  }
  appendChild(hijo) {
    if (hijo && hijo.tagName === "FRAGMENT") {
      hijo.children.forEach((c) => this.children.push(c));
      hijo.children = [];
      return hijo;
    }
    this.children.push(hijo);
    return hijo;
  }
  remove() {
    this.eliminado = true;
  }
  cloneNode() {
    const copia = new NodoPlan(this.tagName);
    copia.remove = () => {
      if (copia._padre) {
        const idx = copia._padre.children.indexOf(copia);
        if (idx >= 0) copia._padre.children.splice(idx, 1);
      }
    };
    return copia;
  }
  addEventListener(tipo, fn) {
    if (!this.listeners[tipo]) this.listeners[tipo] = [];
    this.listeners[tipo].push(fn);
  }
  dispatchEvent(ev) {
    (this.listeners[ev.type] || []).forEach((fn) => fn(ev));
  }
  querySelector() {
    return null;
  }
  querySelectorAll() {
    return [];
  }
}

test("suscripcion_plan limita filas DOM a 50 y muestra aviso para lotes mayores", () => {
  const selector = new NodoPlan("input");
  selector.min = "1";
  selector.max = "200";
  selector.value = "120";
  const contenedor = new NodoPlan("div");
  const aviso = new NodoPlan("p");
  aviso.hidden = true;
  const plantilla = new NodoPlan("template");
  plantilla.content = {
    firstElementChild: {
      cloneNode() {
        const f = new NodoPlan("div");
        f.remove = () => {
          const i = contenedor.children.indexOf(f);
          if (i >= 0) contenedor.children.splice(i, 1);
        };
        return f;
      },
    },
  };
  const formOrg = new NodoPlan("form");
  formOrg.querySelector = (sel) => {
    if (sel === "[data-cantidad-conjuntos]") return selector;
    if (sel === '[data-conjuntos-extra][data-conjuntos-modo="total"]')
      return contenedor;
    if (sel === "[data-cantidad-aviso]") return aviso;
    return null;
  };

  const document = {
    querySelector: (sel) =>
      sel === "[data-organizacion-form]" ? formOrg : null,
    querySelectorAll: () => [],
    getElementById: (id) =>
      id === "organizacion-conjunto-plantilla" ? plantilla : null,
    createDocumentFragment: () => new NodoPlan("fragment"),
  };
  const window = { addEventListener() {} };

  vm.runInContext(
    fs.readFileSync(PLAN_JS, "utf8"),
    vm.createContext({ window, document, Number, Math }),
  );

  // Aunque el usuario pida 120 (con max=200), solo se montan 50 filas DOM y se muestra el aviso.
  expect(contenedor.children.length).toBe(50);
  expect(aviso.hidden).toBe(false);

  // Al bajar a 3, reduce las filas y oculta el aviso.
  selector.value = "3";
  selector.dispatchEvent({ type: "input" });
  expect(contenedor.children.length).toBe(3);
  expect(aviso.hidden).toBe(true);
});
