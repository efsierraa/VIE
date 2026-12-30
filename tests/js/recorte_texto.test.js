// Recortes de texto en JavaScript sin partir pares sustitutos (#316).
// Ejecuta los módulos reales en un contexto VM con un DOM mínimo. Todo texto
// es sintético.
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { expect, test } = require("bun:test");

const RAIZ = path.resolve(__dirname, "..", "..");
const TEXTO_JS = path.join(RAIZ, "app", "static", "js", "texto.js");
const APP_JS = path.join(RAIZ, "app", "static", "app.js");
const HANDOFF_JS = path.join(
  RAIZ,
  "app",
  "static",
  "js",
  "asistente_handoff.js",
);
const CSV_JS = path.join(RAIZ, "app", "static", "js", "admin_paquetes_csv.js");
const VERIFICACION_JS = path.join(
  RAIZ,
  "app",
  "static",
  "js",
  "verificacion_documento.js",
);
const SOPORTE_JS = path.join(RAIZ, "app", "static", "js", "soporte.js");

function textoRoto(texto) {
  if (typeof texto !== "string") return false;
  for (let i = 0; i < texto.length; i += 1) {
    const codigo = texto.charCodeAt(i);
    if (codigo >= 0xd800 && codigo <= 0xdbff) {
      const siguiente = texto.charCodeAt(i + 1);
      if (!(siguiente >= 0xdc00 && siguiente <= 0xdfff)) return true;
      i += 1;
    } else if (codigo >= 0xdc00 && codigo <= 0xdfff) {
      return true;
    }
  }
  return Buffer.from(texto, "utf8").toString("utf8").includes("\uFFFD");
}

function assertTextoSeguro(texto) {
  expect(texto).not.toContain("\uFFFD");
  expect(Buffer.from(texto, "utf8").toString("utf8")).not.toContain("\uFFFD");
  expect(textoRoto(texto)).toBe(false);
}

function cargar(ctx, archivo) {
  vm.runInContext(fs.readFileSync(archivo, "utf8"), ctx);
}

test("recorte seguro no parte emoji en el límite", () => {
  const casos = [
    ["a".repeat(499) + "😀", 500],
    ["a".repeat(119) + "😀", 120],
    ["a".repeat(299) + "😀", 300],
    ["a😀b", 0],
    ["a😀b", 1],
    ["a😀b", 2],
    ["a😀b", 3],
    ["a😀b", 4],
    ["abc😀def", 6],
    ["😀", 1],
    ["😀", 2],
    [123, 5],
  ];
  const ctx = vm.createContext({ window: {}, console });
  cargar(ctx, TEXTO_JS);
  const recortar = ctx.window.recortarTexto;
  const salidas = casos.map(([texto, maximo]) => recortar(texto, maximo));
  expect(salidas).toEqual([
    "a".repeat(499),
    "a".repeat(119),
    "a".repeat(299),
    "",
    "a",
    "a",
    "a😀",
    "a😀b",
    "abc😀d",
    "",
    "😀",
    "",
  ]);
  for (const texto of salidas) {
    expect(textoRoto(texto)).toBe(false);
    assertTextoSeguro(texto);
  }
  expect(recortar("abc\uD83Dd", 4)).toBe("abc\uD83D");
});

test("contexto confirmación recorta sin partir emoji", () => {
  function cargarApp(conHelper) {
    const document = {
      readyState: "complete",
      body: { dataset: {} },
      activeElement: null,
      querySelectorAll: () => [],
      querySelector: () => null,
      getElementById: () => null,
      addEventListener() {},
      createElement: () => ({
        style: {},
        dataset: {},
        setAttribute() {},
        addEventListener() {},
        appendChild() {},
        append() {},
      }),
      dispatchEvent() {},
    };
    const window = {
      tSeguro: (clave) => clave,
      addEventListener() {},
      matchMedia: () => ({ matches: false }),
    };
    const almacen = { getItem: () => null, setItem() {}, removeItem() {} };
    const ctx = vm.createContext({
      window,
      document,
      navigator: {},
      location: { reload() {}, pathname: "/", search: "", hash: "" },
      history: { replaceState() {}, pushState() {} },
      localStorage: almacen,
      sessionStorage: almacen,
      setTimeout: () => 0,
      clearTimeout() {},
      requestAnimationFrame() {},
      CustomEvent: class {},
      console,
    });
    if (conHelper) cargar(ctx, TEXTO_JS);
    cargar(ctx, APP_JS);
    const normalizar = vm.runInContext("normalizarContextoConfirmacion", ctx);
    return casos.map((texto) => {
      const resultado = normalizar(texto);
      return { resultado, roto: textoRoto(resultado) };
    });
  }

  const casos = [
    "a".repeat(298) + "😀" + " texto restante",
    "a".repeat(250) + "😀" + " b".repeat(40),
    "😀 ".repeat(200),
    "palabra ".repeat(50),
  ];
  const conHelper = cargarApp(true);
  const sinHelper = cargarApp(false);
  const resultados = conHelper.map((item) => item.resultado);
  expect(resultados[0]).toBe("\n\n" + "a".repeat(298) + "…");
  expect(conHelper.every((item) => !item.roto)).toBe(true);
  expect(conHelper.at(-1).resultado).toBe(sinHelper.at(-1).resultado);
  expect(sinHelper.every((item) => typeof item.resultado === "string")).toBe(
    true,
  );
  for (const resultado of resultados) {
    assertTextoSeguro(resultado);
  }
});

test("handoff recorta campos y líneas sin partir emoji", () => {
  const ctx = vm.createContext({ window: {}, console });
  cargar(ctx, TEXTO_JS);
  cargar(ctx, HANDOFF_JS);
  const api = ctx.window.VieHandoff;
  const entrada = {
    idioma: "es",
    pregunta: "a".repeat(499) + "😀",
    respuesta: "a".repeat(3999) + "😀",
    referencias: [{ titulo: "a".repeat(159) + "😀", url: "" }],
    fotos: [
      {
        nombre: "a".repeat(119) + "😀",
        data_url: "data:image/png;base64,AAAA",
      },
    ],
  };
  const payload = api.construirPayload(entrada);
  const tLinea = (clave) => {
    if (clave === "js.soporte.handoff_pregunta") return "x".repeat(5999) + "😀";
    if (clave === "js.soporte.handoff_titulo") return "Titulo";
    return "y";
  };
  const borradorLinea = api.describir({ pregunta: "p" }, tLinea);
  const tAyuda = (clave) => {
    if (clave === "soporte.handoff_ayuda") return "z".repeat(5999) + "😀";
    if (clave === "js.soporte.handoff_idioma") return "";
    if (clave === "js.soporte.handoff_titulo") return "Titulo";
    return "";
  };
  const borradorAyuda = api.describir({}, tAyuda);
  const tAyudaConTexto = (clave) => {
    if (clave === "js.soporte.handoff_pregunta") return "p";
    if (clave === "soporte.handoff_ayuda") return "z".repeat(6000);
    if (clave === "js.soporte.handoff_idioma") return "";
    if (clave === "js.soporte.handoff_titulo") return "Titulo";
    return "";
  };
  const borradorAyudaConTexto = api.describir(
    { pregunta: "p" },
    tAyudaConTexto,
  );
  expect(payload.pregunta).toBe("a".repeat(499));
  expect(payload.respuesta).toBe("a".repeat(3999));
  expect(payload.referencias[0].titulo).toBe("a".repeat(159));
  expect(payload.fotos[0].nombre).toBe("a".repeat(119));
  expect(borradorLinea.descripcion).toBe("x".repeat(5999));
  expect(borradorAyuda.descripcion).toBe("z".repeat(5999));
  expect(borradorAyudaConTexto.descripcion).toBe("p\n" + "z".repeat(5998));
  const textos = [
    payload.pregunta,
    payload.respuesta,
    payload.referencias[0].titulo,
    payload.fotos[0].nombre,
    borradorLinea.descripcion,
    borradorAyuda.descripcion,
    borradorAyudaConTexto.descripcion,
  ];
  expect(textos.map(textoRoto)).toEqual(new Array(textos.length).fill(false));
  for (const texto of textos) {
    assertTextoSeguro(texto);
  }
});

test("verificación normaliza textos sin partir emoji", () => {
  function elemento(extra) {
    return Object.assign(
      {
        dataset: {},
        textContent: "",
        hidden: false,
        disabled: false,
        value: "",
        className: "",
        open: false,
        addEventListener() {},
        querySelector() {
          return null;
        },
        replaceChildren() {},
        closest() {
          return null;
        },
        showModal() {
          this.open = true;
        },
        close() {
          this.open = false;
        },
      },
      extra || {},
    );
  }
  const dialogo = elemento({ dataset: { autoridad: "c".repeat(119) + "😀" } });
  const resumen = elemento();
  const contenedor = elemento();
  const resultado = elemento();
  const textarea = elemento();
  const compararTexto = elemento();
  const nodos = {
    "dialogo-verificar-documento": dialogo,
    "verificar-resumen": resumen,
    "verificar-id": contenedor,
    "verificar-resultado": resultado,
    "verificar-cerrar": elemento(),
    "verificar-cerrar-abajo": elemento(),
    "verificar-contenido": textarea,
    "verificar-comparar-texto": compararTexto,
  };
  const listeners = {};
  const document = {
    readyState: "complete",
    getElementById: (id) => nodos[id] || null,
    addEventListener: (tipo, fn) => {
      listeners[tipo] = fn;
    },
  };
  const llamadas = [];
  const window = {
    tSeguro: (clave, params) => {
      llamadas.push({ clave, params: params || {} });
      return clave;
    },
    Identificacion: {
      montar() {},
      establecer() {},
      destruir() {},
      tipoPorDefecto: () => "CC",
      perfil: () => null,
      etiquetaMetodo: () => "Manual",
      minimoLecturaDocumento: 16,
    },
    etiquetaMetodoDePagina: () => "Manual",
    leerJson: async () => ({}),
  };
  const ctx = vm.createContext({
    window,
    document,
    console,
    Identificacion: window.Identificacion,
    requestAnimationFrame() {},
  });
  cargar(ctx, TEXTO_JS);
  cargar(ctx, VERIFICACION_JS);
  const btn = {
    dataset: {
      verificarDocumento: "uuid-1",
      tipo: "CC",
      documento: "a".repeat(159) + "😀",
      contexto: "b".repeat(299) + "😀",
      metodo: "",
    },
    closest(selector) {
      return selector === "[data-verificar-documento]" ? btn : null;
    },
    isConnected: true,
    focus() {},
  };
  listeners.click({ target: btn, preventDefault() {} });
  const llamadaResumen = llamadas
    .filter((item) => item.clave === "js.verif.resumen")
    .at(-1);
  expect(textoRoto(resumen.textContent)).toBe(false);
  expect(resumen.textContent.startsWith("b".repeat(299) + ". ")).toBe(true);
  expect(llamadaResumen.params.documento).toBe("a".repeat(159));
  expect(llamadaResumen.params.autoridad).toBe("c".repeat(119));
  assertTextoSeguro(resumen.textContent);
});

test("soporte recorta nombre de foto handoff sin partir emoji", () => {
  function nodo(tag) {
    return {
      tag,
      className: "",
      textContent: "",
      children: [],
      dataset: {},
      hidden: false,
      disabled: false,
      value: "",
      type: "",
      src: "",
      alt: "",
      loading: "",
      controls: false,
      preload: "",
      href: "",
      download: "",
      target: "",
      rel: "",
      append(...hijos) {
        this.children.push(...hijos);
      },
      appendChild(hijo) {
        this.children.push(hijo);
      },
      addEventListener() {},
      removeChild() {},
      querySelector() {
        return null;
      },
      replaceChildren() {},
      setAttribute() {},
      removeAttribute() {},
      focus() {},
      scrollIntoView() {},
    };
  }
  const form = nodo("form");
  form.noValidate = false;
  form.querySelector = (selector) => {
    if (selector === "input[name=title]") return nodo("input");
    if (selector === "textarea[name=description]") return nodo("textarea");
    return nodo("div");
  };
  const lista = nodo("ul");
  const nodos = {
    "soporte-form": form,
    "soporte-archivos": nodo("input"),
    "soporte-foto": nodo("input"),
    "soporte-adjuntos": lista,
    "soporte-error": nodo("div"),
    "soporte-enviado": nodo("div"),
    "soporte-handoff-aviso": nodo("p"),
    "soporte-enviar": nodo("button"),
    "soporte-grabar": nodo("button"),
    "soporte-cancelar-grabacion": nodo("button"),
    "soporte-grabacion-aviso": nodo("p"),
  };
  const document = {
    getElementById: (id) => nodos[id] || null,
    createElement: (tag) => nodo(tag),
    createTextNode: (texto) => ({ textContent: texto }),
  };
  const archivos = [];
  class Archivo {
    constructor(partes, nombre, opciones) {
      this.name = nombre;
      this.type = opciones && opciones.type ? opciones.type : "";
      this.size = partes.length;
      archivos.push(this);
    }
  }
  const URL = { createObjectURL: () => "blob:test", revokeObjectURL() {} };
  const window = {
    tSeguro: (clave) => clave,
    localeDeIdioma: () => "es-CO",
    VieHandoff: {
      leer: () => ({
        fotos: [
          {
            nombre: "a".repeat(119) + "😀",
            data_url: "data:image/jpeg;base64,AAAA",
          },
        ],
      }),
      describir: () => ({ titulo: "Titulo", descripcion: "Descripcion" }),
      limpiar() {},
    },
  };
  const ctx = vm.createContext({
    window,
    document,
    navigator: {},
    URL,
    File: Archivo,
    atob: () => "\x00\x00\x00",
    console,
  });
  cargar(ctx, TEXTO_JS);
  cargar(ctx, SOPORTE_JS);
  const nombres = archivos.map((archivo) => archivo.name);
  expect(nombres).toEqual(["a".repeat(119)]);
  expect(lista.children.length).toBe(1);
  expect(nombres.map(textoRoto)).toEqual([false]);
  assertTextoSeguro(nombres[0]);
});

test("csv recorta mensaje de error sin partir emoji", () => {
  function nodo(id) {
    return {
      id,
      dataset: {},
      textContent: "",
      hidden: false,
      disabled: false,
      value: "",
      classList: { add() {}, remove() {} },
      addEventListener() {},
      setAttribute() {},
      removeAttribute() {},
    };
  }
  const formCsv = nodo("paquetes-csv-form");
  formCsv.dataset = {
    previewUrl: "/api/admin/paquetes/csv/preview",
    importUrl: "/api/admin/paquetes/csv/importar",
    maxBytes: "0",
    maxMb: "5",
  };
  const errorCsv = nodo("paquetes-csv-error");
  const nodos = {
    "paquetes-csv-form": formCsv,
    "paquetes-csv-file": nodo("input"),
    "paquetes-csv-previsualizar": nodo("button"),
    "paquetes-csv-confirmar": nodo("button"),
    "paquetes-csv-estado": nodo("p"),
    "paquetes-csv-error": errorCsv,
    "paquetes-csv-vista": nodo("section"),
    "paquetes-csv-vista-titulo": nodo("h2"),
    "paquetes-csv-resumen": nodo("p"),
    "paquetes-csv-confirmar-ayuda": nodo("p"),
    "paquetes-csv-filas": nodo("tbody"),
  };
  const document = {
    getElementById: (id) => nodos[id] || null,
    querySelectorAll: () => [],
  };
  const window = {
    tSeguro: () => "m".repeat(299) + "😀",
    location: { origin: "https://vie.example" },
  };
  const ctx = vm.createContext({ window, document, console });
  cargar(ctx, TEXTO_JS);
  cargar(ctx, CSV_JS);
  expect(errorCsv.textContent).toBe("m".repeat(299) + "…");
  expect(errorCsv.hidden).toBe(false);
  expect(textoRoto(errorCsv.textContent)).toBe(false);
  assertTextoSeguro(errorCsv.textContent);
});
