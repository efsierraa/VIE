"""Preferencia compartida de cámara (issue #328).

Pruebas deterministas en Node/VM: el módulo camara_dispositivo.js, el diálogo
de foto de escritorio de foto_camara.js con DOM y getUserMedia simulados, y el
respaldo de identificacion.js con el módulo compartido. No usan red ni cámara
física. La comprobación estática de identificacion.js cubre además que ningún
localStorage.removeItem borre la clave de cámara.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
MODULO_CAMARA = RAIZ / "app" / "static" / "js" / "camara_dispositivo.js"
MODULO_FOTO = RAIZ / "app" / "static" / "js" / "foto_camara.js"
IDENTIFICACION = RAIZ / "app" / "static" / "js" / "identificacion.js"
PORTERIA = RAIZ / "app" / "static" / "js" / "porteria.js"
CONFIGURACION_CAMARA = RAIZ / "app" / "static" / "js" / "configuracion_camara.js"

SCRIPT = r"""
const fs = require('fs');
const vm = require('vm');
const codigoModulo = fs.readFileSync(process.argv[1], 'utf8');
const codigoFoto = fs.readFileSync(process.argv[2], 'utf8');
const codigoIdentificacion = fs.readFileSync(process.argv[3], 'utf8');
const codigoPorteria = fs.readFileSync(process.argv[4], 'utf8');

function almacenar(items) {
  const datos = new Map(Object.entries(items || {}));
  return {
    getItem(k) { return datos.has(k) ? datos.get(k) : null; },
    setItem(k, v) { datos.set(k, String(v)); },
    removeItem(k) { datos.delete(k); },
  };
}

function probarModulo() {
  const datos = almacenar({ "vie_camara_id": "cam-a" });
  const contexto = vm.createContext({ window: {}, localStorage: datos, console });
  vm.runInContext(codigoModulo, contexto);
  const api = contexto.window.CamaraDispositivo;
  const salida = {
    leida: api.leerCamaraGuardada(),
    guardadaOk: api.guardarCamaraSeleccionada("cam-b"),
    trasGuardar: datos.getItem("vie_camara_id"),
    borradoOk: api.guardarCamaraSeleccionada(""),
    trasBorrar: datos.getItem("vie_camara_id"),
    guardarCero: api.guardarCamaraSeleccionada(0),
    trasGuardarCero: datos.getItem("vie_camara_id"),
    guardarNulo: api.guardarCamaraSeleccionada(null),
    trasGuardarNulo: datos.getItem("vie_camara_id"),
    guardarIndefinido: api.guardarCamaraSeleccionada(undefined),
    trasGuardarIndefinido: datos.getItem("vie_camara_id"),
    restriccionConId: api.restriccionesVideoCamara({ width: { ideal: 1920 } }, false, "cam-x"),
    restriccionAutomatica: api.restriccionesVideoCamara({ width: { ideal: 1920 } }, true, "cam-x"),
    restriccionSinId: api.restriccionesVideoCamara(),
    restriccionFacingLlamador: api.restriccionesVideoCamara({ facingMode: { exact: "user" } }, true, "cam-x"),
    restriccionFacingAuto: api.restriccionesVideoCamara({ facingMode: { exact: "environment" } }, false, ""),
  };
  datos.setItem("vie_camara_id", "cam-a");
  salida.restriccionDesdeAlmacen = api.restriccionesVideoCamara({}, false, null);
  salida.restriccionUndefined = api.restriccionesVideoCamara({}, false, undefined);
  salida.errores = {
    overName: api.esErrorCamaraNoDisponible({ name: "OverconstrainedError" }),
    notFoundName: api.esErrorCamaraNoDisponible({ name: "NotFoundError" }),
    overTexto: api.esErrorCamaraNoDisponible("Html5Qrcode: OverconstrainedError: no"),
    notFoundTexto: api.esErrorCamaraNoDisponible({ message: "NotFoundError: no" }),
    notAllowed: api.esErrorCamaraNoDisponible({ name: "NotAllowedError" }),
    notAllowedNotFound: api.esErrorCamaraNoDisponible({ name: "NotAllowedError", message: "NotFoundError: hidden" }),
    notAllowedOver: api.esErrorCamaraNoDisponible({ name: "NotAllowedError", message: "OverconstrainedError: hidden" }),
    notReadable: api.esErrorCamaraNoDisponible({ name: "NotReadableError" }),
    security: api.esErrorCamaraNoDisponible({ name: "SecurityError" }),
  };

  const bloqueado = {
    getItem() { throw new Error("bloqueado"); },
    setItem() { throw new Error("bloqueado"); },
    removeItem() { throw new Error("bloqueado"); },
  };
  const ctxBloqueado = vm.createContext({ window: {}, localStorage: bloqueado, console });
  vm.runInContext(codigoModulo, ctxBloqueado);
  salida.bloqueadoLeida = ctxBloqueado.window.CamaraDispositivo.leerCamaraGuardada();
  salida.bloqueadoGuardar = ctxBloqueado.window.CamaraDispositivo.guardarCamaraSeleccionada("cam-z");

  const existente = { marca: "existente" };
  const ctxDoble = vm.createContext({
    window: { CamaraDispositivo: existente },
    localStorage: almacenar(),
    console,
  });
  vm.runInContext(codigoModulo, ctxDoble);
  salida.dobleCarga = ctxDoble.window.CamaraDispositivo === existente;
  return salida;
}

function coincide(nodo, selector) {
  if (selector.startsWith(".")) return nodo.className.split(/\s+/).includes(selector.slice(1));
  if (selector.startsWith("#")) return nodo.attributes.id === selector.slice(1);
  return nodo.tagName.toLowerCase() === selector.toLowerCase();
}

class Nodo {
  constructor(etiqueta) {
    this.tagName = etiqueta.toUpperCase();
    this.attributes = {};
    this.children = [];
    this.listeners = {};
    this.className = "";
    this.textContent = "";
    this.hidden = false;
    this.disabled = false;
    this.open = false;
    this.parentNode = null;
    this.isConnected = false;
  }
  setAttribute(nombre, valor) {
    if (nombre === "class") this.className = String(valor);
    else this.attributes[nombre] = String(valor);
  }
  getAttribute(nombre) {
    if (nombre === "class") return this.className;
    return this.attributes[nombre] === undefined ? null : this.attributes[nombre];
  }
  removeAttribute(nombre) {
    delete this.attributes[nombre];
  }
  addEventListener(tipo, fn) {
    (this.listeners[tipo] = this.listeners[tipo] || []).push(fn);
  }
  removeEventListener(tipo, fn) {
    if (!this.listeners[tipo]) return;
    this.listeners[tipo] = this.listeners[tipo].filter((f) => f !== fn);
  }
  append(...nodos) {
    for (const nodo of nodos) {
      nodo.parentNode = this;
      nodo.isConnected = true;
      this.children.push(nodo);
    }
  }
  replaceChildren(...nodos) {
    this.children = [];
    this.append(...nodos);
  }
  querySelector(selector) {
    for (const hijo of this.children) {
      if (coincide(hijo, selector)) return hijo;
      const dentro = hijo.querySelector(selector);
      if (dentro) return dentro;
    }
    return null;
  }
  showModal() { this.open = true; }
  close() { this.open = false; }
  getBoundingClientRect() { return { left: 0, right: 0, top: 0, bottom: 0 }; }
  focus() {}
  click() {
    for (const fn of this.listeners.click || []) fn({ target: this });
  }
}

function crearVideo() {
  const video = new Nodo("video");
  video.readyState = 2;
  video.videoWidth = 640;
  video.videoHeight = 480;
  video.srcObject = null;
  video.muted = false;
  video.playsInline = false;
  video.play = () => Promise.resolve();
  video.pause = () => {};
  return video;
}

function crearStream() {
  const track = {
    readyState: "live",
    stopped: false,
    addEventListener() {},
    stop() {
      this.stopped = true;
      this.readyState = "ended";
    },
  };
  return {
    getTracks() { return [track]; },
    getVideoTracks() { return [track]; },
    track,
  };
}

async function probarIdentificacion() {
  const marcador = "  window.Identificacion = {";
  if (!codigoIdentificacion.includes(marcador)) {
    throw new Error("no se encontró el export de Identificacion");
  }
  const fuente = codigoIdentificacion.replace(
    marcador,
    "  window.__pruebaIdentificacion = { abrirStreamDocumento, camaraGuardada, esErrorCamaraNoDisponible };\n" + marcador
  );
  async function escenario(opciones) {
    const datos = almacenar(opciones.guardada ? { "vie_camara_id": opciones.guardada } : {});
    const llamadas = [];
    const navigator = {
      mediaDevices: {
        getUserMedia(restricciones) {
          llamadas.push(JSON.parse(JSON.stringify(restricciones)));
          const respuesta = (opciones.respuestas || [])[llamadas.length - 1];
          if (respuesta && respuesta.error) {
            const err = new Error(respuesta.message || respuesta.error);
            err.name = respuesta.error;
            return Promise.reject(err);
          }
          return Promise.resolve(crearStream());
        },
      },
    };
    const window = { tSeguro: (clave) => clave };
    const contexto = vm.createContext({
      window, navigator, localStorage: datos, console, setTimeout, clearTimeout, Promise,
    });
    if (!opciones.sinModulo) vm.runInContext(codigoModulo, contexto);
    vm.runInContext(fuente, contexto);
    const api = window.__pruebaIdentificacion;
    let resultado = null;
    let error = null;
    try {
      resultado = await api.abrirStreamDocumento();
      resultado.stream.getTracks().forEach((track) => track.stop());
    } catch (err) {
      error = err && err.name ? String(err.name) : String(err);
    }
    return {
      llamadas,
      respaldo: resultado ? resultado.respaldo : null,
      error,
      camaraLeida: api.camaraGuardada(),
      reconocidaNoDisponible: api.esErrorCamaraNoDisponible({ name: "NotReadableError" }),
      reconocidaNotFound: api.esErrorCamaraNoDisponible({ name: "NotFoundError" }),
      guardada: datos.getItem("vie_camara_id"),
    };
  }
  return {
    exito: await escenario({ guardada: "cam-doc" }),
    respaldoNotFound: await escenario({
      guardada: "cam-doc",
      respuestas: [{ error: "NotFoundError" }],
    }),
    sinLectura: await escenario({
      guardada: "cam-doc",
      respuestas: [{ error: "NotReadableError" }],
    }),
    sinPreferenciaNotFound: await escenario({
      guardada: "",
      respuestas: [{ error: "NotFoundError" }],
    }),
    sinModulo: await escenario({ guardada: "cam-doc", sinModulo: true }),
    sinModuloRespaldoNotFound: await escenario({
      guardada: "cam-doc",
      sinModulo: true,
      respuestas: [{ error: "NotFoundError" }],
    }),
    sinPermisoMensajeNotFound: await escenario({
      guardada: "cam-doc",
      respuestas: [{ error: "NotAllowedError", message: "NotFoundError: hidden" }],
    }),
    sinModuloSinPermisoMensajeNotFound: await escenario({
      guardada: "cam-doc",
      sinModulo: true,
      respuestas: [{ error: "NotAllowedError", message: "NotFoundError: hidden" }],
    }),
  };
}

function probarPorteria() {
  function crear(conModulo, almacen, modulo) {
    const window = {
      tSeguro: (clave) => clave,
      addEventListener() {},
    };
    if (modulo) window.CamaraDispositivo = modulo;
    const document = {
      getElementById() { return null; },
      addEventListener() {},
      querySelectorAll() { return []; },
      querySelector() { return null; },
    };
    const contexto = vm.createContext({
      window, document, navigator: {}, localStorage: almacen, console, setTimeout, clearTimeout,
    });
    if (conModulo) vm.runInContext(codigoModulo, contexto);
    vm.runInContext(codigoPorteria, contexto);
    return { contexto, window };
  }
  const almacenSinModulo = almacenar({ "vie_camara_id": "cam-p" });
  const sinModulo = crear(false, almacenSinModulo);
  const faltante = {
    leer: sinModulo.contexto.leerCamaraGuardada(),
    restriccionesDesdeAlmacen: sinModulo.contexto.restriccionesVideoCamara({}, false, null),
    restriccionesUndefined: sinModulo.contexto.restriccionesVideoCamara({}, false, undefined),
    restriccionesConId: sinModulo.contexto.restriccionesVideoCamara({ width: { ideal: 1920 } }, false, "cam-p"),
    restriccionesNumerico: sinModulo.contexto.restriccionesVideoCamara({}, false, 123),
    restriccionesCero: sinModulo.contexto.restriccionesVideoCamara({}, false, 0),
    restriccionesAutomatica: sinModulo.contexto.restriccionesVideoCamara({}, true, "cam-p"),
    restriccionesFacingLlamador: sinModulo.contexto.restriccionesVideoCamara({ facingMode: { exact: "user" } }, true, "cam-p"),
    errorNotFound: sinModulo.contexto.esErrorCamaraNoDisponible({ name: "NotFoundError" }),
    errorTexto: sinModulo.contexto.esErrorCamaraNoDisponible({ message: "OverconstrainedError: no" }),
    errorPermiso: sinModulo.contexto.esErrorCamaraNoDisponible({ name: "NotAllowedError" }),
    errorPermisoMensajeNotFound: sinModulo.contexto.esErrorCamaraNoDisponible({ name: "NotAllowedError", message: "NotFoundError: hidden" }),
    guardar: sinModulo.contexto.guardarCamaraSeleccionada("cam-x"),
    trasGuardar: almacenSinModulo.getItem("vie_camara_id"),
    borrar: sinModulo.contexto.guardarCamaraSeleccionada(""),
    trasBorrar: almacenSinModulo.getItem("vie_camara_id"),
    guardarCero: sinModulo.contexto.guardarCamaraSeleccionada(0),
    trasGuardarCero: almacenSinModulo.getItem("vie_camara_id"),
    guardarNulo: sinModulo.contexto.guardarCamaraSeleccionada(null),
    trasGuardarNulo: almacenSinModulo.getItem("vie_camara_id"),
    guardarIndefinido: sinModulo.contexto.guardarCamaraSeleccionada(undefined),
    trasGuardarIndefinido: almacenSinModulo.getItem("vie_camara_id"),
  };
  const llamadas = [];
  const conStub = crear(false, almacenar({}), {
    guardarCamaraSeleccionada(deviceId) { llamadas.push(deviceId); return true; },
  });
  const normalizado = {
    numero: conStub.contexto.guardarCamaraSeleccionada(123),
    cero: conStub.contexto.guardarCamaraSeleccionada(0),
    nulo: conStub.contexto.guardarCamaraSeleccionada(null),
    indefinido: conStub.contexto.guardarCamaraSeleccionada(undefined),
    vacio: conStub.contexto.guardarCamaraSeleccionada(""),
    argumentos: llamadas,
  };
  const almacenModulo = almacenar({ "vie_camara_id": "cam-p" });
  const conModulo = crear(true, almacenModulo);
  const normal = {
    leida: conModulo.contexto.leerCamaraGuardada(),
    restricciones: conModulo.contexto.restriccionesVideoCamara({}, true, "cam-p"),
    error: conModulo.contexto.esErrorCamaraNoDisponible({ name: "NotFoundError" }),
  };
  return { faltante, normalizado, normal };
}

async function esperarResultadoFoto(document) {
  const limite = Date.now() + 1000;
  while (Date.now() < limite) {
    const dialogo = document.body.children.find((nodo) => nodo.tagName === "DIALOG");
    if (dialogo) {
      const aviso = dialogo.querySelector(".foto-camara-aviso");
      const error = dialogo.querySelector(".foto-camara-error");
      const tomar = dialogo.querySelector(".foto-camara-tomar");
      if ((aviso && !aviso.hidden) || (error && !error.hidden) || (tomar && !tomar.disabled)) {
        return;
      }
    }
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
  throw new Error("el diálogo de foto no quedó listo en 1 s");
}

async function escenarioFoto(opciones) {
  const almacen = almacenar(opciones.guardada ? { "vie_camara_id": opciones.guardada } : {});
  const document = {
    body: new Nodo("body"),
    activeElement: null,
    createElement(tag) { return tag === "video" ? crearVideo() : new Nodo(tag); },
    addEventListener() {},
  };
  document.body.isConnected = true;
  const window = {
    tSeguro: (clave) => clave,
    addEventListener() {},
    matchMedia: (consulta) => ({ matches: consulta === "(pointer: fine)" }),
    isSecureContext: true,
    alert() {},
  };
  const llamadas = [];
  const navigator = opciones.sinApi === "mediaDevices"
    ? {}
    : opciones.sinApi === "getUserMedia"
      ? { mediaDevices: {} }
      : {
        mediaDevices: {
          getUserMedia(restricciones) {
            llamadas.push(JSON.parse(JSON.stringify(restricciones)));
            const respuesta = (opciones.respuestas || [])[llamadas.length - 1];
            if (respuesta && respuesta.error) {
              const err = new Error(respuesta.message || respuesta.error);
              err.name = respuesta.error;
              if (respuesta.cerrarAntes) {
                return new Promise((resolve, reject) => {
                  setTimeout(() => {
                    window.FotoCamara.cerrar();
                    reject(err);
                  }, 10);
                });
              }
              return Promise.reject(err);
            }
            if (respuesta && respuesta.errorPrevio) {
              const dialogo = document.body.children.find((nodo) => nodo.tagName === "DIALOG");
              const cajaError = dialogo ? dialogo.querySelector(".foto-camara-error") : null;
              if (cajaError) {
                cajaError.textContent = "js.foto_camara.error_abrir";
                cajaError.hidden = false;
              }
            }
            if (respuesta && respuesta.estadoPrevio) {
              const dialogo = document.body.children.find((nodo) => nodo.tagName === "DIALOG");
              const cajaEstado = dialogo ? dialogo.querySelector(".foto-camara-estado") : null;
              if (cajaEstado) {
                cajaEstado.textContent = "js.foto_camara.estado_lista";
                cajaEstado.hidden = false;
              }
            }
            return Promise.resolve(crearStream());
          },
        },
      };
  const contexto = vm.createContext({
    window, document, navigator, localStorage: almacen, console,
    setTimeout, clearTimeout, File: class {}, Promise,
  });
  if (!opciones.sinModulo) vm.runInContext(codigoModulo, contexto);
  vm.runInContext(codigoFoto, contexto);
  const boton = new Nodo("button");
  const input = new Nodo("input");
  window.FotoCamara.activar({
    boton,
    inputCamara: input,
    inputArchivo: input,
    alCapturar() {},
    detenerEscaner() {},
  });
  boton.click();
  if (opciones.cerrarAlRechazar) {
    await new Promise((resolve) => setTimeout(resolve, 60));
  } else {
    await esperarResultadoFoto(document);
  }
  const dialogo = document.body.children.find((nodo) => nodo.tagName === "DIALOG");
  const aviso = dialogo ? dialogo.querySelector(".foto-camara-aviso") : null;
  const estado = dialogo ? dialogo.querySelector(".foto-camara-estado") : null;
  const error = dialogo ? dialogo.querySelector(".foto-camara-error") : null;
  const tomar = dialogo ? dialogo.querySelector(".foto-camara-tomar") : null;
  return {
    llamadas,
    estadoVisible: Boolean(estado && !estado.hidden),
    estadoTexto: estado ? estado.textContent : "",
    avisoVisible: Boolean(aviso && !aviso.hidden),
    avisoTexto: aviso ? aviso.textContent : "",
    avisoRole: aviso ? aviso.getAttribute("role") : null,
    avisoAriaLive: aviso ? aviso.getAttribute("aria-live") : null,
    errorVisible: Boolean(error && !error.hidden),
    errorTexto: error ? error.textContent : "",
    errorRole: error ? error.getAttribute("role") : null,
    tomarDisabled: tomar ? tomar.disabled : null,
    dialogoOpen: dialogo ? dialogo.open : null,
    guardada: almacen.getItem("vie_camara_id"),
  };
}

(async () => {
   const modulo = probarModulo();
   const identificacion = await probarIdentificacion();
   const porteria = probarPorteria();
   const foto = {
    exito: await escenarioFoto({ guardada: "cam-b" }),
    respaldoNotFound: await escenarioFoto({
      guardada: "cam-b",
      respuestas: [{ error: "NotFoundError" }],
    }),
    respaldoOverconstrained: await escenarioFoto({
      guardada: "cam-b",
      respuestas: [{ error: "OverconstrainedError" }],
    }),
    dobleOverconstrained: await escenarioFoto({
      guardada: "cam-b",
      respuestas: [{ error: "OverconstrainedError" }, { error: "OverconstrainedError" }],
    }),
    sinPermiso: await escenarioFoto({
      guardada: "cam-b",
      respuestas: [{ error: "NotAllowedError", message: "NotFoundError: hidden" }],
    }),
    sinLectura: await escenarioFoto({
      guardada: "cam-b",
      respuestas: [{ error: "NotReadableError" }],
    }),
    sinSeguridad: await escenarioFoto({
      guardada: "cam-b",
      respuestas: [{ error: "SecurityError" }],
    }),
    sinApiMediaDevices: await escenarioFoto({ guardada: "cam-b", sinApi: "mediaDevices" }),
    sinApiGetUserMedia: await escenarioFoto({ guardada: "cam-b", sinApi: "getUserMedia" }),
    respaldoNotFoundSinId: await escenarioFoto({
      guardada: "",
      respuestas: [{ error: "NotFoundError" }],
    }),
    automatica: await escenarioFoto({ guardada: "" }),
    sinModulo: await escenarioFoto({ guardada: "cam-b", sinModulo: true }),
    sinModuloRespaldo: await escenarioFoto({
      guardada: "cam-b",
      sinModulo: true,
      respuestas: [{ error: "NotFoundError" }],
    }),
    respaldoConErrorPrevio: await escenarioFoto({
      guardada: "cam-b",
      respuestas: [{ error: "NotFoundError" }, { errorPrevio: true }],
    }),
    respaldoConEstadoPrevio: await escenarioFoto({
      guardada: "cam-b",
      respuestas: [{ error: "NotFoundError" }, { estadoPrevio: true }],
    }),
    sinModuloSinPermiso: await escenarioFoto({
      guardada: "cam-b",
      sinModulo: true,
      respuestas: [{ error: "NotAllowedError", message: "NotFoundError: hidden" }],
    }),
    retryTrasCierre: await escenarioFoto({
      guardada: "cam-b",
      cerrarAlRechazar: true,
      respuestas: [{ error: "NotFoundError", cerrarAntes: true }],
    }),
  };
  console.log(JSON.stringify({ modulo, foto, identificacion, porteria }));
})();
"""


def _ejecutar_script():
    r = subprocess.run(
        ["node", "-e", SCRIPT, str(MODULO_CAMARA), str(MODULO_FOTO), str(IDENTIFICACION), str(PORTERIA)],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(r.stdout)


def _cuerpo_funcion(codigo, nombre):
    inicio = re.search(rf"function\s+{re.escape(nombre)}\s*\([^)]*\)\s*\{{", codigo)
    assert inicio, f"no se encontró la función {nombre}"
    i = inicio.end()
    profundidad = 1
    while i < len(codigo) and profundidad:
        if codigo[i] == "{":
            profundidad += 1
        elif codigo[i] == "}":
            profundidad -= 1
        i += 1
    assert profundidad == 0, f"llaves sin cerrar en {nombre}"
    return codigo[inicio.end():i - 1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modulo_compartido_leer_guardar_restricciones_y_errores():
    datos = _ejecutar_script()["modulo"]
    assert datos["leida"] == "cam-a"
    assert datos["guardadaOk"] is True
    assert datos["trasGuardar"] == "cam-b"
    assert datos["borradoOk"] is True
    assert datos["trasBorrar"] is None
    assert datos["guardarCero"] is True
    assert datos["trasGuardarCero"] == "0"
    assert datos["guardarNulo"] is True
    assert datos["trasGuardarNulo"] is None
    assert datos["guardarIndefinido"] is True
    assert datos["trasGuardarIndefinido"] is None
    assert datos["restriccionConId"] == {"width": {"ideal": 1920}, "deviceId": {"exact": "cam-x"}}
    assert datos["restriccionAutomatica"] == {"width": {"ideal": 1920}, "facingMode": {"ideal": "environment"}}
    assert datos["restriccionSinId"] == {"facingMode": {"ideal": "environment"}}
    assert datos["restriccionFacingLlamador"] == {"facingMode": {"exact": "user"}}
    assert datos["restriccionFacingAuto"] == {"facingMode": {"exact": "environment"}}
    assert datos["restriccionDesdeAlmacen"] == {"deviceId": {"exact": "cam-a"}}
    assert datos["restriccionUndefined"] == {"deviceId": {"exact": "cam-a"}}
    assert datos["errores"] == {
        "overName": True,
        "notFoundName": True,
        "overTexto": True,
        "notFoundTexto": True,
        "notAllowed": False,
        "notAllowedNotFound": False,
        "notAllowedOver": False,
        "notReadable": False,
        "security": False,
    }
    assert datos["bloqueadoLeida"] == ""
    assert datos["bloqueadoGuardar"] is False
    assert datos["dobleCarga"] is True


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_foto_camara_escritorio_usa_camara_guardada_y_respalda_con_aviso():
    foto = _ejecutar_script()["foto"]

    exito = foto["exito"]
    assert exito["llamadas"] == [
        {"video": {"deviceId": {"exact": "cam-b"}}, "audio": False}
    ]
    assert exito["avisoVisible"] is False
    assert exito["estadoVisible"] is True
    assert exito["estadoTexto"] == "js.foto_camara.estado_lista"
    assert exito["avisoRole"] == "status"
    assert exito["avisoAriaLive"] == "polite"
    assert exito["errorVisible"] is False
    assert exito["errorRole"] == "alert"
    assert exito["tomarDisabled"] is False
    assert exito["guardada"] == "cam-b"

    for nombre in ("respaldoNotFound", "respaldoOverconstrained"):
        respaldo = foto[nombre]
        assert respaldo["llamadas"] == [
            {"video": {"deviceId": {"exact": "cam-b"}}, "audio": False},
            {"video": {"facingMode": {"ideal": "environment"}}, "audio": False},
        ]
        assert respaldo["avisoVisible"] is True
        assert respaldo["avisoTexto"] == "js.foto_camara.camara_automatica_aviso"
        assert respaldo["avisoRole"] == "status"
        assert respaldo["avisoAriaLive"] == "polite"
        assert respaldo["errorVisible"] is False
        assert respaldo["errorRole"] == "alert"
        assert respaldo["estadoVisible"] is False
        assert respaldo["estadoTexto"] == ""
        assert respaldo["tomarDisabled"] is False
        assert respaldo["guardada"] == "cam-b"

    doble = foto["dobleOverconstrained"]
    assert len(doble["llamadas"]) == 2
    assert doble["avisoVisible"] is False
    assert doble["avisoRole"] == "status"
    assert doble["avisoAriaLive"] == "polite"
    assert doble["errorVisible"] is True
    assert doble["errorTexto"] == "js.foto_camara.sin_camara"
    assert doble["errorRole"] == "alert"

    sin_permiso = foto["sinPermiso"]
    assert len(sin_permiso["llamadas"]) == 1
    assert sin_permiso["avisoVisible"] is False
    assert sin_permiso["errorVisible"] is True
    assert sin_permiso["errorTexto"] == "js.foto_camara.permiso_denegado"
    assert sin_permiso["errorRole"] == "alert"
    assert sin_permiso["tomarDisabled"] is True
    assert sin_permiso["guardada"] == "cam-b"

    sin_lectura = foto["sinLectura"]
    assert sin_lectura["llamadas"] == [
        {"video": {"deviceId": {"exact": "cam-b"}}, "audio": False}
    ]
    assert sin_lectura["avisoVisible"] is False
    assert sin_lectura["errorVisible"] is True
    assert sin_lectura["errorTexto"] == "js.foto_camara.camara_ocupada"
    assert sin_lectura["errorRole"] == "alert"
    assert sin_lectura["tomarDisabled"] is True
    assert sin_lectura["guardada"] == "cam-b"

    sin_seguridad = foto["sinSeguridad"]
    assert sin_seguridad["llamadas"] == [
        {"video": {"deviceId": {"exact": "cam-b"}}, "audio": False}
    ]
    assert sin_seguridad["avisoVisible"] is False
    assert sin_seguridad["errorVisible"] is True
    assert sin_seguridad["errorTexto"] == "js.foto_camara.sin_api"
    assert sin_seguridad["errorRole"] == "alert"
    assert sin_seguridad["tomarDisabled"] is True
    assert sin_seguridad["guardada"] == "cam-b"

    for nombre in ("sinApiMediaDevices", "sinApiGetUserMedia"):
        sin_api = foto[nombre]
        assert sin_api["llamadas"] == []
        assert sin_api["avisoVisible"] is False
        assert sin_api["errorVisible"] is True
        assert sin_api["errorTexto"] == "js.foto_camara.sin_api"
        assert sin_api["errorRole"] == "alert"
        assert sin_api["tomarDisabled"] is True
        assert sin_api["guardada"] == "cam-b"

    sin_id = foto["respaldoNotFoundSinId"]
    assert sin_id["llamadas"] == [
        {"video": {"facingMode": {"ideal": "environment"}}, "audio": False}
    ]
    assert sin_id["avisoVisible"] is False
    assert sin_id["errorVisible"] is True
    assert sin_id["errorTexto"] == "js.foto_camara.sin_camara"
    assert sin_id["errorRole"] == "alert"
    assert sin_id["tomarDisabled"] is True
    assert sin_id["guardada"] is None

    automatica = foto["automatica"]
    assert automatica["llamadas"] == [
        {"video": {"facingMode": {"ideal": "environment"}}, "audio": False}
    ]
    assert automatica["avisoVisible"] is False
    assert automatica["estadoVisible"] is True
    assert automatica["estadoTexto"] == "js.foto_camara.estado_lista"
    assert automatica["errorVisible"] is False
    assert automatica["tomarDisabled"] is False

    sin_modulo = foto["sinModulo"]
    assert sin_modulo["llamadas"] == [
        {"video": {"deviceId": {"exact": "cam-b"}}, "audio": False}
    ]
    assert sin_modulo["avisoVisible"] is False
    assert sin_modulo["estadoVisible"] is True
    assert sin_modulo["errorVisible"] is False
    assert sin_modulo["tomarDisabled"] is False
    assert sin_modulo["guardada"] == "cam-b"

    sin_modulo_respaldo = foto["sinModuloRespaldo"]
    assert sin_modulo_respaldo["llamadas"] == [
        {"video": {"deviceId": {"exact": "cam-b"}}, "audio": False},
        {"video": {"facingMode": {"ideal": "environment"}}, "audio": False},
    ]
    assert sin_modulo_respaldo["avisoVisible"] is True
    assert sin_modulo_respaldo["avisoTexto"] == "js.foto_camara.camara_automatica_aviso"
    assert sin_modulo_respaldo["errorVisible"] is False
    assert sin_modulo_respaldo["estadoVisible"] is False
    assert sin_modulo_respaldo["tomarDisabled"] is False
    assert sin_modulo_respaldo["guardada"] == "cam-b"

    con_error_previo = foto["respaldoConErrorPrevio"]
    assert con_error_previo["avisoVisible"] is True
    assert con_error_previo["avisoTexto"] == "js.foto_camara.camara_automatica_aviso"
    assert con_error_previo["errorVisible"] is False
    assert con_error_previo["errorTexto"] == ""
    assert con_error_previo["tomarDisabled"] is False
    assert con_error_previo["guardada"] == "cam-b"

    con_estado_previo = foto["respaldoConEstadoPrevio"]
    assert con_estado_previo["avisoVisible"] is True
    assert con_estado_previo["estadoVisible"] is False
    assert con_estado_previo["estadoTexto"] == ""
    assert con_estado_previo["tomarDisabled"] is False
    assert con_estado_previo["guardada"] == "cam-b"

    sin_modulo_permiso = foto["sinModuloSinPermiso"]
    assert sin_modulo_permiso["llamadas"] == [
        {"video": {"deviceId": {"exact": "cam-b"}}, "audio": False}
    ]
    assert sin_modulo_permiso["avisoVisible"] is False
    assert sin_modulo_permiso["errorVisible"] is True
    assert sin_modulo_permiso["errorTexto"] == "js.foto_camara.permiso_denegado"
    assert sin_modulo_permiso["errorRole"] == "alert"
    assert sin_modulo_permiso["tomarDisabled"] is True
    assert sin_modulo_permiso["guardada"] == "cam-b"

    tras_cierre = foto["retryTrasCierre"]
    assert tras_cierre["llamadas"] == [
        {"video": {"deviceId": {"exact": "cam-b"}}, "audio": False}
    ]
    assert tras_cierre["dialogoOpen"] is False
    assert tras_cierre["avisoVisible"] is False
    assert tras_cierre["errorVisible"] is False
    assert tras_cierre["guardada"] == "cam-b"


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_identificacion_respaldo_js_vm_conserva_preferencia():
    ident = _ejecutar_script()["identificacion"]
    base = {"width": {"ideal": 1920}, "height": {"ideal": 1080}}
    con_guardada = {"audio": False, "video": {**base, "deviceId": {"exact": "cam-doc"}}}
    automatica = {"audio": False, "video": {**base, "facingMode": {"ideal": "environment"}}}

    exito = ident["exito"]
    assert exito["llamadas"] == [con_guardada]
    assert exito["respaldo"] is False
    assert exito["error"] is None
    assert exito["camaraLeida"] == "cam-doc"
    assert exito["reconocidaNoDisponible"] is False
    assert exito["guardada"] == "cam-doc"

    respaldo = ident["respaldoNotFound"]
    assert respaldo["llamadas"] == [con_guardada, automatica]
    assert respaldo["respaldo"] is True
    assert respaldo["error"] is None
    assert respaldo["camaraLeida"] == "cam-doc"
    assert respaldo["guardada"] == "cam-doc"

    sin_lectura = ident["sinLectura"]
    assert sin_lectura["llamadas"] == [con_guardada]
    assert sin_lectura["respaldo"] is None
    assert sin_lectura["error"] == "NotReadableError"
    assert sin_lectura["camaraLeida"] == "cam-doc"
    assert sin_lectura["guardada"] == "cam-doc"

    sin_preferencia = ident["sinPreferenciaNotFound"]
    assert sin_preferencia["llamadas"] == [automatica]
    assert sin_preferencia["error"] == "NotFoundError"
    assert sin_preferencia["camaraLeida"] == ""
    assert sin_preferencia["guardada"] is None

    sin_modulo = ident["sinModulo"]
    assert sin_modulo["llamadas"] == [con_guardada]
    assert sin_modulo["respaldo"] is False
    assert sin_modulo["error"] is None
    assert sin_modulo["camaraLeida"] == "cam-doc"
    assert sin_modulo["reconocidaNoDisponible"] is False
    assert sin_modulo["reconocidaNotFound"] is True
    assert sin_modulo["guardada"] == "cam-doc"

    sin_modulo_respaldo = ident["sinModuloRespaldoNotFound"]
    assert sin_modulo_respaldo["llamadas"] == [con_guardada, automatica]
    assert sin_modulo_respaldo["respaldo"] is True
    assert sin_modulo_respaldo["error"] is None
    assert sin_modulo_respaldo["camaraLeida"] == "cam-doc"
    assert sin_modulo_respaldo["reconocidaNotFound"] is True
    assert sin_modulo_respaldo["guardada"] == "cam-doc"

    for nombre in ("sinPermisoMensajeNotFound", "sinModuloSinPermisoMensajeNotFound"):
        sin_permiso = ident[nombre]
        assert sin_permiso["llamadas"] == [con_guardada]
        assert sin_permiso["respaldo"] is None
        assert sin_permiso["error"] == "NotAllowedError"
        assert sin_permiso["camaraLeida"] == "cam-doc"
        assert sin_permiso["guardada"] == "cam-doc"


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_porteria_guardas_sin_modulo_y_normaliza_device_id():
    porteria = _ejecutar_script()["porteria"]
    assert porteria["faltante"] == {
        "leer": "cam-p",
        "restriccionesDesdeAlmacen": {"deviceId": {"exact": "cam-p"}},
        "restriccionesUndefined": {"deviceId": {"exact": "cam-p"}},
        "restriccionesConId": {"width": {"ideal": 1920}, "deviceId": {"exact": "cam-p"}},
        "restriccionesNumerico": {"deviceId": {"exact": "123"}},
        "restriccionesCero": {"facingMode": {"ideal": "environment"}},
        "restriccionesAutomatica": {"facingMode": {"ideal": "environment"}},
        "restriccionesFacingLlamador": {"facingMode": {"exact": "user"}},
        "errorNotFound": True,
        "errorTexto": True,
        "errorPermiso": False,
        "errorPermisoMensajeNotFound": False,
        "guardar": True,
        "trasGuardar": "cam-x",
        "borrar": True,
        "trasBorrar": None,
        "guardarCero": True,
        "trasGuardarCero": "0",
        "guardarNulo": True,
        "trasGuardarNulo": None,
        "guardarIndefinido": True,
        "trasGuardarIndefinido": None,
    }
    assert porteria["normalizado"] == {
        "numero": True,
        "cero": True,
        "nulo": True,
        "indefinido": True,
        "vacio": True,
        "argumentos": ["123", "0", "", "", ""],
    }
    assert porteria["normal"] == {
        "leida": "cam-p",
        "restricciones": {"facingMode": {"ideal": "environment"}},
        "error": True,
    }


def test_configuracion_camara_es_duena_del_dialogo_y_porteria_conserva_helpers():
    controlador = CONFIGURACION_CAMARA.read_text(encoding="utf-8")
    assert "ConfiguracionCamara" in controlador
    for texto in (
        "inicializar",
        "abrir",
        "cerrar",
        "dialogo-config-camara",
        "data-abrir-config-camara",
    ):
        assert texto in controlador
    porteria = PORTERIA.read_text(encoding="utf-8")
    for helper in (
        "function leerCamaraGuardada(",
        "function guardarCamaraSeleccionada(",
        "function restriccionesVideoCamara(",
        "function esErrorCamaraNoDisponible(",
    ):
        assert helper in porteria
    assert "dialogo-config-camara" not in porteria


def test_identificacion_conserva_preferencia_y_delega_al_modulo_compartido():
    codigo = IDENTIFICACION.read_text(encoding="utf-8")
    llamadas = re.findall(
        r"localStorage\s*(?:\.\s*removeItem|\[\s*[\"']removeItem[\"']\s*\])\s*\(([^)]*)\)",
        codigo,
        flags=re.S,
    )
    for argumento in llamadas:
        assert not re.search(
            r"vie_camara_id|clave_camara|claveCamara|camara", argumento, re.I
        ), f"identificacion.js borra la clave de cámara: {argumento.strip()}"

    cuerpo_lectura = _cuerpo_funcion(codigo, "camaraGuardada")
    assert re.search(r"window\s*\.\s*CamaraDispositivo", cuerpo_lectura)
    assert re.search(r"\.\s*leerCamaraGuardada\s*\(", cuerpo_lectura)

    cuerpo_error = _cuerpo_funcion(codigo, "esErrorCamaraNoDisponible")
    assert re.search(r"window\s*\.\s*CamaraDispositivo", cuerpo_error)
    assert re.search(r"\.\s*esErrorCamaraNoDisponible\s*\(", cuerpo_error)

    cuerpo_stream = _cuerpo_funcion(codigo, "abrirStreamDocumento")
    assert "camaraGuardada(" in cuerpo_stream
    assert "esErrorCamaraNoDisponible(" in cuerpo_stream
    assert "restriccionesVideoCamara(" in cuerpo_stream
    assert "js.id.camara_guardada_respaldo" in codigo
