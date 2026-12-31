// Pruebas unitarias JS de descarga, copiado y compartido de pases de visita (#456).
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { expect, test } = require("bun:test");

const RAIZ = path.resolve(__dirname, "..", "..");
const TEXTO_JS = path.join(RAIZ, "app", "static", "js", "texto.js");
const APP_JS = path.join(RAIZ, "app", "static", "app.js");

function crearContextoApp({
  userAgent = "Mozilla/5.0 (Linux; Android 14)",
  platform = "Linux",
  maxTouchPoints = 0,
  canShare = null,
  share = null,
  clipboardWrite = null,
  fetchFn = null,
} = {}) {
  const clics = [];
  const alertas = [];
  const revocados = [];
  const document = {
    readyState: "complete",
    body: {
      dataset: {},
      appendChild(nodo) {
        return nodo;
      },
    },
    activeElement: null,
    querySelectorAll: () => [],
    querySelector: () => null,
    getElementById: () => null,
    addEventListener() {},
    createElement(tag) {
      return {
        tag,
        style: {},
        dataset: {},
        href: "",
        download: "",
        value: "",
        setAttribute() {},
        addEventListener() {},
        appendChild() {},
        append() {},
        select() {},
        click() {
          clics.push({ href: this.href, download: this.download });
        },
        remove() {},
      };
    },
    dispatchEvent() {},
    execCommand: () => false,
  };
  const window = {
    t: (clave) => clave,
    tSeguro: (clave) => clave,
    addEventListener() {},
    matchMedia: () => ({ matches: false }),
  };
  const navigator = {
    userAgent,
    platform,
    maxTouchPoints,
    ...(canShare ? { canShare } : {}),
    ...(share ? { share } : {}),
    ...(clipboardWrite ? { clipboard: { writeText: clipboardWrite } } : {}),
  };
  class Archivo {
    constructor(partes, nombre, opciones) {
      this.partes = partes;
      this.name = nombre;
      this.type = opciones && opciones.type ? opciones.type : "";
    }
  }
  const almacen = { getItem: () => null, setItem() {}, removeItem() {} };
  const ctx = vm.createContext({
    window,
    document,
    navigator,
    alert: (msg) => alertas.push(msg),
    fetch: fetchFn,
    File: Archivo,
    URL: {
      createObjectURL: () => "blob:pase-test",
      revokeObjectURL: (u) => revocados.push(u),
    },
    atob: (b64) => Buffer.from(b64, "base64").toString("binary"),
    location: { reload() {}, pathname: "/", search: "", hash: "" },
    history: { replaceState() {}, pushState() {} },
    localStorage: almacen,
    sessionStorage: almacen,
    setTimeout: (fn) => {
      void fn;
      return 1;
    },
    clearTimeout() {},
    requestAnimationFrame: (fn) => fn(),
    CustomEvent: class {},
    console,
  });
  vm.runInContext(fs.readFileSync(TEXTO_JS, "utf8"), ctx);
  vm.runInContext(fs.readFileSync(APP_JS, "utf8"), ctx);
  return { ctx, clics, alertas, revocados };
}

test("urlDescargaPaseVisita valida UUID estricto", () => {
  const { ctx } = crearContextoApp();
  const fn = vm.runInContext("urlDescargaPaseVisita", ctx);
  expect(fn("123e4567-e89b-12d3-a456-426614174000")).toBe(
    "/api/visits/123e4567-e89b-12d3-a456-426614174000/pass/imagen",
  );
  expect(fn("../escape")).toBe("");
  expect(fn("")).toBe("");
});

test("exigirContactoVisita permite domiciliario sin contacto solo con permiso", () => {
  const { ctx, alertas } = crearContextoApp();
  const fn = vm.runInContext("exigirContactoVisita", ctx);
  expect(
    fn("", "", {
      rol: "domiciliario",
      permitirDomiciliarioSinContacto: true,
    }),
  ).toBe(true);
  expect(alertas.length).toBe(0);

  expect(
    fn("", "", {
      rol: "domiciliario",
      permitirDomiciliarioSinContacto: false,
    }),
  ).toBe(false);
  expect(alertas.length).toBe(1);

  expect(
    fn("", "", {
      rol: "visitante",
      permitirDomiciliarioSinContacto: true,
    }),
  ).toBe(false);
  expect(alertas.length).toBe(2);
});

test("anunciarEstadoPase evita anuncios repetidos silenciosos por elemento en VoiceOver", () => {
  const { ctx } = crearContextoApp();
  const anunciar = vm.runInContext("anunciarEstadoPase", ctx);
  const estadoA = { textContent: "" };
  const estadoB = { textContent: "" };
  anunciar(estadoA, "Código copiado.");
  anunciar(estadoB, "Código copiado.");
  expect(estadoA.textContent).toBe("Código copiado.");
  expect(estadoB.textContent).toBe("Código copiado.");
  anunciar(estadoA, "Código copiado.");
  expect(estadoA.textContent).toBe("Código copiado.\u00A0");
});

test("configurarAccionesPase oculta y limpia el enlace si no hay fuente descargable", () => {
  const { ctx } = crearContextoApp();
  const configurar = vm.runInContext("configurarAccionesPase", ctx);
  const estado = { textContent: "" };
  const atributosEliminados = [];
  const boton = {
    href: "viejo",
    download: "viejo.png",
    hidden: false,
    onclick: () => {},
    removeAttribute(nombre) {
      atributosEliminados.push(nombre);
    },
  };
  const botonCompartir = {
    hidden: false,
    onclick: () => {},
  };
  configurar({
    botonDescargar: boton,
    botonCompartir,
    estadoEl: estado,
    urlDescarga: "",
    dataUri: "",
  });
  expect(boton.hidden).toBe(true);
  expect(boton.onclick).toBeNull();
  expect(botonCompartir.hidden).toBe(true);
  expect(botonCompartir.onclick).toBeNull();
  expect(atributosEliminados).toEqual(["href", "download"]);
});

test("copiarCodigoPase usa Clipboard API y anuncia sin alert", async () => {
  const escritos = [];
  const { ctx, alertas } = crearContextoApp({
    clipboardWrite: async (texto) => {
      escritos.push(texto);
    },
  });
  const copiar = vm.runInContext("copiarCodigoPase", ctx);
  const estado = { textContent: "" };
  const ok = await copiar("K7M2PA", estado);
  expect(ok).toBe(true);
  expect(escritos).toEqual(["K7M2PA"]);
  expect(estado.textContent).toBe("app.codigo_copiado");
  expect(alertas.length).toBe(0);
});

test("descargarImagenPase en iPhone comparte solo archivo sin texto para guardar en Fotos", async () => {
  const llamadasShare = [];
  const { ctx } = crearContextoApp({
    userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)",
    platform: "iPhone",
    maxTouchPoints: 5,
    canShare: ({ files }) => Array.isArray(files) && files.length === 1,
    share: async (payload) => {
      llamadasShare.push(payload);
    },
    fetchFn: async () => ({
      ok: true,
      blob: async () => ({ type: "image/png" }),
    }),
  });
  const descargar = vm.runInContext("descargarImagenPase", ctx);
  const estado = { textContent: "" };
  const ok = await descargar({
    urlDescarga: "/api/visits/123e4567-e89b-12d3-a456-426614174000/pass/imagen",
    nombreArchivo: "pase-vie-K7M2PA.png",
    estadoEl: estado,
  });
  expect(ok).toBe(true);
  expect(llamadasShare.length).toBe(1);
  expect(llamadasShare[0].files.length).toBe(1);
  expect(llamadasShare[0].files[0].name).toBe("pase-vie-K7M2PA.png");
  expect("text" in llamadasShare[0]).toBe(false);
  expect(estado.textContent).toBe("app.imagen_compartida");
});

test("descargarImagenPase no entrega dataUri vieja si el servidor rechaza el pase con 400", async () => {
  const advertencias = [];
  const origWarn = console.warn;
  console.warn = (...args) => advertencias.push(args.join(" "));
  try {
    const { ctx, clics } = crearContextoApp({
      userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)",
      platform: "iPhone",
      maxTouchPoints: 5,
      canShare: () => true,
      share: async () => {
        throw new Error("no debe compartir un pase rechazado");
      },
      fetchFn: async () => ({
        ok: false,
        status: 400,
      }),
    });
    const descargar = vm.runInContext("descargarImagenPase", ctx);
    const estado = { textContent: "" };
    const ok = await descargar({
      urlDescarga:
        "/api/visits/123e4567-e89b-12d3-a456-426614174000/pass/imagen",
      dataUri: "data:image/png;base64,iVBORw0KGgo=",
      nombreArchivo: "pase-vie-K7M2PA.png",
      estadoEl: estado,
    });
    expect(ok).toBe(false);
    expect(clics.length).toBe(0);
    expect(estado.textContent).toBe("app.error_descargar_imagen");
    expect(advertencias.some((m) => m.includes("400"))).toBe(true);
  } finally {
    console.warn = origWarn;
  }
});
