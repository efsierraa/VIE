"""Modo developer: activación por superadmin, captura IA y envío a soporte."""

from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from app import modo_developer, recordatorios
from app.auth import hash_password
from app.database import SessionLocal
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    Conjunto,
    DeveloperAccessAudit,
    DeveloperCapture,
    Organization,
    User,
)
from app.utils import utcnow
from conftest import conjunto_test_id, login

WEBM = b"\x1aE\xdf\xa3" + b"\x00" * 8 + b"webm" + b"\x00" * 128
ETIQUETA = "JTC000282490061"


class AdaptadorFalso:
    def __init__(self):
        self.configurado = True
        self.habilitado_global = True
        self.envios = []
        self.error = None

    async def enviar_con_adjuntos(self, destinatario, asunto, texto, adjuntos, *, cabeceras=None):
        if self.error:
            raise self.error
        self.envios.append(
            {
                "destinatario": destinatario,
                "asunto": asunto,
                "texto": texto,
                "adjuntos": list(adjuntos),
                "cabeceras": dict(cabeceras or {}),
            }
        )
        return f"<mensaje-{len(self.envios)}@vie-app.co>"


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    monkeypatch.delenv("VIE_DEVELOPER_EMAIL", raising=False)
    monkeypatch.delenv("VIE_APP_VERSION", raising=False)
    monkeypatch.delenv("RAILWAY_GIT_COMMIT_SHA", raising=False)
    usuarios: list[str] = []
    conjuntos: list[int] = []
    organizaciones: list[int] = []

    def crear_usuario(sufijo: str, *, role: str = "guarda", conjunto_id: int | None = None) -> tuple[str, int]:
        username = f"dev{sufijo}{uuid4().hex[:6]}"
        with SessionLocal() as db:
            cuenta = User(
                username=username,
                password_hash=hash_password("clave123"),
                nombres="Developer",
                apellidos="Prueba",
                role=role,
                conjunto_id=conjunto_test_id() if conjunto_id is None else conjunto_id,
                active=True,
            )
            db.add(cuenta)
            db.commit()
            usuarios.append(username)
            return username, cuenta.id

    def crear_superadmin() -> tuple[str, int]:
        username = f"jefedev{uuid4().hex[:6]}"
        with SessionLocal() as db:
            cuenta = User(
                username=username,
                password_hash=hash_password("claveSuper1"),
                nombres="Súper",
                apellidos="Developer",
                role=ROLE_SUPERADMIN,
                conjunto_id=None,
                active=True,
            )
            db.add(cuenta)
            db.commit()
            usuarios.append(username)
            return username, cuenta.id

    def crear_conjunto() -> tuple[int, int]:
        with SessionLocal() as db:
            org = Organization(name=f"Org dev {uuid4().hex[:8]}")
            db.add(org)
            db.flush()
            conjunto = Conjunto(
                organization_id=org.id,
                name=f"Conjunto dev {uuid4().hex[:8]}",
                code=f"dev{uuid4().hex[:8]}",
                pais="CO",
                active=True,
            )
            db.add(conjunto)
            db.commit()
            organizaciones.append(org.id)
            conjuntos.append(conjunto.id)
            return org.id, conjunto.id

    yield {
        "dir": tmp_path,
        "crear_usuario": crear_usuario,
        "crear_superadmin": crear_superadmin,
        "crear_conjunto": crear_conjunto,
    }

    with SessionLocal() as db:
        nombres = usuarios
        if nombres:
            ids = [fila[0] for fila in db.query(User.id).filter(User.username.in_(nombres)).all()]
            if ids:
                db.query(DeveloperCapture).filter(DeveloperCapture.user_id.in_(ids)).delete(
                    synchronize_session=False
                )
                db.query(DeveloperAccessAudit).filter(
                    (DeveloperAccessAudit.target_user_id.in_(ids))
                    | (DeveloperAccessAudit.actor_id.in_(ids))
                ).delete(synchronize_session=False)
                db.query(User).filter(User.id.in_(ids)).delete(synchronize_session=False)
        if conjuntos:
            db.query(DeveloperCapture).filter(DeveloperCapture.conjunto_id.in_(conjuntos)).delete(
                synchronize_session=False
            )
            db.query(Conjunto).filter(Conjunto.id.in_(conjuntos)).delete(synchronize_session=False)
        if organizaciones:
            db.query(Organization).filter(Organization.id.in_(organizaciones)).delete(
                synchronize_session=False
            )
        db.commit()


@pytest.fixture
def correo(monkeypatch):
    falso = AdaptadorFalso()
    monkeypatch.setattr(
        recordatorios,
        "adaptadores_actuales",
        lambda *args, **kwargs: {recordatorios.CANAL_EMAIL: falso},
    )
    return falso


def _login_super(client, entorno):
    username, _ = entorno["crear_superadmin"]()
    login(client, username, "claveSuper1", CODIGO_PLATAFORMA)
    return username


def _enseñar(cliente_super, user_id: int, habilitado: bool = True):
    return cliente_super.patch(
        "/api/plataforma/developer",
        json={"user_id": user_id, "habilitado": habilitado},
    )


def _payload(**cambios):
    datos = {
        "label": ETIQUETA,
        "consentimiento": "1",
        "confirmacion_etiqueta": "1",
        "notas_etiqueta": "Guía sostenida frente a la cámara",
        "confianza_etiqueta": "alta",
        "duracion_ms": "1500",
        "video_sha256": hashlib.sha256(WEBM).hexdigest(),
        "video_mime": "video/webm",
        "video_size": str(len(WEBM)),
        "metadata": json.dumps(
            {
                "session_id": "sesion-prueba",
                "backend": "js",
                "modelos": [{"arch": "Restaurador1D", "c": 32, "total": 918465}],
                "umbrales": {"fuerte": 0.048, "aceptable": 0.075},
                "ancho": 640,
                "alto": 480,
                "recorte": {
                    "inicio_ms": 200,
                    "fin_ms": 1200,
                    "origen": "humano_seleccion",
                    "aplicado": False,
                },
                "camara": {
                    "device_id": "camara-qa-1",
                    "etiqueta": "Webcam QA",
                    "facing_mode": "environment",
                    "ancho_px": 640,
                    "alto_px": 480,
                    "fps": 30,
                    "relacion_aspecto": 1.333,
                    "capacidades": {
                        "ancho": {"min": 320, "max": 1920},
                        "alto": {"min": 240, "max": 1080},
                        "fps": {"min": 1, "max": 60},
                        "facing_modes": ["environment"],
                        "enfoque": ["continuous"],
                    },
                    "ignorado": "x",
                },
            }
        ),
        "logs": json.dumps(
            [{"t": 10, "tipo": "modelos_cargados", "backend": "js"}, {"t": 120, "tipo": "lectura", "texto": ETIQUETA}]
        ),
    }
    datos.update(cambios)
    return datos


def _sin_video(datos: dict) -> dict:
    return {**datos, "video_sha256": "", "video_mime": "", "video_size": ""}


def _enviar(client, uuid: str, datos_video: bytes | None = WEBM):
    if datos_video is None:
        return client.post(f"/api/developer/capturas/{uuid}/enviar")
    return client.post(
        f"/api/developer/capturas/{uuid}/enviar",
        content=datos_video,
        headers={"Content-Type": "video/webm"},
    )


def test_superadmin_activa_y_revoca_por_credenciales(client, entorno):
    username, user_id = entorno["crear_usuario"]("act")
    login(client, username)
    assert client.get("/developer").status_code == 403
    assert client.get("/api/developer/capturas").status_code == 403
    client.get("/logout")

    _login_super(client, entorno)
    r = client.patch(
        "/api/plataforma/developer",
        json={"username": username, "conjunto_codigo": "test", "habilitado": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["habilitado"] is True
    assert r.json()["cambiado"] is True

    with SessionLocal() as db:
        objetivo = db.get(User, user_id)
        assert objetivo.developer_mode is True
        auditoria = (
            db.query(DeveloperAccessAudit)
            .filter(DeveloperAccessAudit.target_user_id == user_id)
            .all()
        )
        assert len(auditoria) == 1
        assert auditoria[0].accion == "habilitado"
        assert auditoria[0].target_username == username

    plataforma = client.get("/plataforma").text
    assert 'id="modo-developer"' in plataforma
    assert username in plataforma
    assert 'data-accion="developer-toggle"' in plataforma
    assert 'data-accion="developer-credenciales"' in plataforma
    assert 'data-accion="developer-directorio"' not in plataforma
    assert 'name="material_dir"' not in plataforma
    assert "equipo local" in plataforma

    client.get("/logout")
    login(client, username)
    pagina = client.get("/developer")
    assert pagina.status_code == 200
    html = pagina.text
    assert "/static/js/registro_ia.js" in html
    assert "/static/js/escaneo_barras.js" in html
    assert "/static/js/restauracion_barras.js" in html
    assert "/static/js/lector_usb.js" in html
    assert "/static/js/configuracion_camara.js" in html
    assert "/static/js/modo_developer.js" in html
    assert html.index('<script src="/static/js/registro_ia.js') < html.index('<script src="/static/js/escaneo_barras.js')
    assert html.index('<script src="/static/js/escaneo_barras.js') < html.index('<script src="/static/js/restauracion_barras.js')
    assert html.index('/static/js/restauracion_barras.js') < html.index('/static/js/lector_usb.js')
    assert html.index("/static/js/lector_usb.js") < html.index("/static/js/modo_developer.js")
    assert html.index("/static/js/configuracion_camara.js") < html.index("/static/js/modo_developer.js")
    inicio_lector = html.index('<script src="/static/js/lector_usb.js')
    etiqueta_lector = html[inicio_lector:html.index(">", inicio_lector)]
    assert "defer" in etiqueta_lector
    inicio_input = html.index('id="developer-etiqueta"')
    bloque_input = html[inicio_input:html.index(">", inicio_input)]
    assert "data-lector-usb" in bloque_input
    assert 'aria-describedby="developer-etiqueta-ayuda"' in bloque_input
    assert html.index('id="developer-etiqueta"') < html.index('id="developer-etiqueta-estado"')
    assert html.index('id="developer-etiqueta-estado"') < html.index('id="developer-confirmacion"')
    inicio_config = html.index('<script src="/static/js/configuracion_camara.js')
    etiqueta_config = html[inicio_config:html.index(">", inicio_config)]
    assert "defer" not in etiqueta_config and "async" not in etiqueta_config
    inicio_dev = html.index('<script src="/static/js/modo_developer.js')
    etiqueta_dev = html[inicio_dev:html.index(">", inicio_dev)]
    assert "defer" in etiqueta_dev
    assert html.index('id="dialogo-config-camara"') < inicio_config
    assert html.index("data-abrir-config-camara") < inicio_config
    assert "media-src 'self' blob:" in pagina.headers["content-security-policy"]
    assert 'href="/developer"' in html
    assert 'id="developer-local-estado"' in html
    assert 'id="developer-local-ayuda"' in html
    assert "subcarpeta" in html
    assert 'id="developer-elegir-carpeta"' in html
    assert 'data-rutas-developer="/developer /developer/"' in html
    assert "/api/developer/capturas/" not in html
    assert html.count("data-abrir-config-camara") == 1
    menu = html.split('id="menu-panel"', 1)[1].split("</nav>", 1)[0]
    assert 'class="menu-accion" data-abrir-config-camara' in menu
    assert menu.index("menu-separador") < menu.index("data-abrir-config-camara")
    lab = html.split('id="lab-ia"', 1)[1].split("</section>", 1)[0]
    assert "data-abrir-config-camara" not in lab
    assert 'id="dialogo-config-camara"' in html
    assert 'id="config-camara-select"' in html
    assert 'id="config-camara-estabilizacion"' in html
    assert 'id="config-camara-estabilizacion-ayuda"' in html
    assert 'id="config-camara-restauracion-ia"' not in html
    assert 'id="config-camara-restauracion-ayuda"' not in html
    assert 'name="restauracion_ia"' not in html
    assert "config-camara-restauracion" not in html

    client.get("/logout")
    _login_super(client, entorno)
    r = _enseñar(client, user_id, False)
    assert r.status_code == 200
    assert r.json()["habilitado"] is False
    client.get("/logout")
    login(client, username)
    assert client.get("/developer").status_code == 403
    assert client.get("/api/developer/capturas").status_code == 403


def test_modo_developer_delega_dialogo_y_fuerza_restauracion_en_memoria():
    codigo = Path("app/static/js/modo_developer.js").read_text(encoding="utf-8")
    assert "forzarRestauracionIa(true)" in codigo
    assert "guardarRestauracionIa" not in codigo
    assert "vie_restauracion_ia" not in codigo
    assert "defineProperty" not in codigo
    assert "vie-restauracion-barras-lista" in codigo
    assert 'registrarManejadorDeveloper("pageshow"' in codigo
    assert codigo.index("if (!video") < codigo.index("forzarRestauracionDeveloper();")
    assert codigo.index("if (!video") < codigo.index("registrarPageshowDeveloper();")
    assert "dialogo-config-camara" not in codigo
    assert "config-camara-form" not in codigo
    assert "abrirConfigCamaraDev" not in codigo


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_ayuda_carpeta_solo_con_api_y_error_de_bloqueo():
    script = r"""
const ruta = require.resolve("./app/static/js/modo_developer.js");

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    checked: false,
    hidden: false,
    disabled: false,
    value: "",
    textContent: "",
    _listeners: {},
    _attrs: {},
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute(nombre) { return this._attrs[nombre] || ""; },
    setAttribute(nombre, valor) { this._attrs[nombre] = String(valor); },
    addEventListener(tipo, fn) {
      (this._listeners[tipo] = this._listeners[tipo] || []).push(fn);
    },
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
    setSelectionRange() {},
    replaceChildren() {},
    play() { return Promise.resolve(); },
    pause() {},
    load() {},
    removeAttribute(nombre) { delete this._attrs[nombre]; },
  };
}

function crearEntorno(conCarpeta) {
  const listeners = {};
  const documentListeners = {};
  const elementos = new Map();
  const documento = {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) {
        const elemento = crearElemento();
        elemento.id = id;
        elementos.set(id, elemento);
      }
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener() {},
  };
  const ventana = {
    location: { pathname: "/developer" },
    t(clave) { return clave; },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener() {},
    RestauracionBarras: {
      RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
      rutaEsDeveloper(ruta) { return this.RUTAS_DEVELOPER.includes(ruta); },
      forzarRestauracionIa() { return true; },
    },
  };
  if (conCarpeta) {
    ventana.showDirectoryPicker = () => Promise.reject(
      Object.assign(new Error("The user aborted a request."), { name: "AbortError" })
    );
  }
  global.document = documento;
  global.window = ventana;
  global.localStorage = {
    getItem() { return null; },
    setItem() {},
    removeItem() {},
  };
  delete require.cache[ruta];
  require(ruta);
  return { documento, ventana, listeners };
}

(async () => {
  const conApi = crearEntorno(true);
  await new Promise((resolver) => setTimeout(resolver, 0));
  const boton = conApi.documento.getElementById("developer-elegir-carpeta");
  const ayuda = conApi.documento.getElementById("developer-local-ayuda");
  const error = conApi.documento.getElementById("developer-error");
  const inicial = {
    botonOculto: boton.hidden,
    ayudaOculta: ayuda.hidden,
    descripcion: boton.getAttribute("aria-describedby"),
  };
  await boton._listeners.click[0]();
  const bloqueada = {
    ayudaOculta: ayuda.hidden,
    errorOculto: error.hidden,
    error: error.textContent,
  };

  const sinApi = crearEntorno(false);
  await new Promise((resolver) => setTimeout(resolver, 0));
  process.stdout.write(JSON.stringify({
    inicial,
    bloqueada,
    sinApi: {
      botonOculto: sinApi.documento.getElementById("developer-elegir-carpeta").hidden,
      ayudaOculta: sinApi.documento.getElementById("developer-local-ayuda").hidden,
      descripcion: sinApi.documento.getElementById("developer-elegir-carpeta").getAttribute("aria-describedby"),
      estado: sinApi.documento.getElementById("developer-local-estado").textContent,
    },
  }));
})();
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos["inicial"] == {
        "botonOculto": False,
        "ayudaOculta": False,
        "descripcion": "developer-local-ayuda",
    }
    assert datos["bloqueada"] == {
        "ayudaOculta": False,
        "errorOculto": False,
        "error": "developer.carpeta_requerida",
    }
    assert datos["sinApi"] == {
        "botonOculto": True,
        "ayudaOculta": True,
        "descripcion": "",
        "estado": "developer.local_sin_soporte",
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_lector_usb_llena_etiqueta_y_la_mantiene_editable():
    script = r"""
const ruta = require.resolve("./app/static/js/modo_developer.js");

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    checked: false,
    hidden: false,
    disabled: false,
    value: "",
    textContent: "",
    _listeners: {},
    _focus: 0,
    _selection: null,
    _eventos: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute(attr) {
      if (attr === "minlength") return "6";
      if (attr === "maxlength") return "40";
      return "";
    },
    setAttribute() {},
    addEventListener(tipo, fn) {
      (this._listeners[tipo] = this._listeners[tipo] || []).push(fn);
    },
    removeEventListener() {},
    dispatchEvent(evento) {
      const tipo = evento && evento.type;
      this._eventos.push(tipo);
      for (const fn of (this._listeners[tipo] || []).slice()) fn(evento);
      return true;
    },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() { this._focus += 1; },
    setSelectionRange(inicio, fin) { this._selection = [inicio, fin]; },
    replaceChildren() {},
    play() { return Promise.resolve(); },
    pause() {},
    load() {},
    removeAttribute() {},
  };
}

function crearEntorno(conLector) {
  const listeners = {};
  const documentListeners = {};
  const elementos = new Map();
  const capturador = { opciones: null, creado: 0, destruido: 0, activo: 0 };
  const documento = {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    querySelector(selector) {
      return selector === "dialog[open]" && this.dialogoAbierto ? {} : null;
    },
    querySelectorAll(selector) {
      return selector === "dialog[open]" && this.dialogoAbierto ? [{}] : [];
    },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener() {},
  };
  const ventana = {
    location: { pathname: "/developer" },
    t(clave) {
      const textos = {
        "developer.lector_etiqueta_aplicada": "Etiqueta llenada",
        "developer.lector_etiqueta_invalida": "Lectura inválida",
        "developer.lector_etiqueta_bloqueada": "Campo bloqueado",
      };
      return textos[clave] || clave;
    },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener() {},
    EscaneoBarras: {
      crearLector() {
        return { detectar() { return Promise.resolve(null); }, liberar() {} };
      },
    },
    RestauracionBarras: {
      RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
      rutaEsDeveloper(ruta) { return this.RUTAS_DEVELOPER.includes(ruta); },
      forzarRestauracionIa() { return true; },
    },
  };
  if (conLector) {
    ventana.LectorUSB = {
      crearCapturador(opciones) {
        capturador.creado += 1;
        capturador.activo = 1;
        capturador.opciones = opciones;
        return {
          destruir() {
            if (!capturador.activo) return;
            capturador.destruido += 1;
            capturador.activo = 0;
          },
          pausar() {},
          reanudar() {},
          reiniciarDedupe() {},
        };
      },
      tieneCapturador() { return capturador.activo > 0; },
    };
  }
  global.document = documento;
  global.window = ventana;
  global.localStorage = {
    getItem() { return null; },
    setItem() {},
    removeItem() {},
  };
  delete require.cache[ruta];
  require(ruta);
  return { documento, ventana, listeners, capturador };
}

const entorno = crearEntorno(true);
const etiqueta = entorno.documento.getElementById("developer-etiqueta");
const estado = entorno.documento.getElementById("developer-etiqueta-estado");
const confirmacion = entorno.documento.getElementById("developer-confirmacion");
etiqueta.disabled = false;
etiqueta.minLength = 6;
etiqueta.maxLength = 40;
confirmacion.checked = false;
estado.hidden = true;

entorno.documento.dialogoAbierto = true;
entorno.capturador.opciones.alEscanear("ABC12345", {dentroCampo: false, terminal: "Enter"});
const conDialogo = {
  valor: etiqueta.value,
  estado: estado.textContent,
  estadoOculto: estado.hidden,
  disabled: etiqueta.disabled,
  eventos: etiqueta._eventos.slice(),
};
entorno.documento.dialogoAbierto = false;

entorno.capturador.opciones.alEscanear(" JTC000282490061 ", {dentroCampo: false, terminal: "Enter"});
const valida = {
  creado: entorno.capturador.creado,
  valor: etiqueta.value,
  disabled: etiqueta.disabled,
  eventos: etiqueta._eventos.slice(),
  foco: etiqueta._focus,
  seleccion: etiqueta._selection,
  estado: estado.textContent,
  estadoOculto: estado.hidden,
  confirmacion: confirmacion.checked,
};

confirmacion.checked = true;
entorno.capturador.opciones.alEscanear("ABC12345", {dentroCampo: false, terminal: "Enter"});
const confirmacionLimpiada = {
  valor: etiqueta.value,
  confirmacion: confirmacion.checked,
};

etiqueta.value = "JTC000282490061";
const tOriginal = entorno.ventana.t;
entorno.ventana.t = (clave) => clave;
entorno.capturador.opciones.alEscanear("VALIDA-456", {dentroCampo: false, terminal: "Enter"});
const sinTraduccion = {
  valor: etiqueta.value,
  estado: estado.textContent,
  estadoOculto: estado.hidden,
};
entorno.ventana.t = tOriginal;
etiqueta.value = "JTC000282490061";

entorno.capturador.opciones.alEscanear("texto con espacios", {dentroCampo: false, terminal: "Enter"});
const invalida = {
  valor: etiqueta.value,
  estado: estado.textContent,
  estadoOculto: estado.hidden,
  foco: etiqueta._focus,
  disabled: etiqueta.disabled,
};

etiqueta.disabled = true;
entorno.capturador.opciones.alEscanear("ABC12345", {dentroCampo: false, terminal: "Enter"});
const deshabilitada = {
  valor: etiqueta.value,
  estado: estado.textContent,
  disabled: etiqueta.disabled,
};

etiqueta.disabled = false;
etiqueta.value = "MANUAL-123";
etiqueta.dispatchEvent(new Event("input", {bubbles: true}));
const manual = {
  valor: etiqueta.value,
  disabled: etiqueta.disabled,
  estado: estado.textContent,
  estadoOculto: estado.hidden,
};

for (const fn of (entorno.listeners.pagehide || []).slice()) fn({ persisted: true });
const pagehide = {
  creado: entorno.capturador.creado,
  destruido: entorno.capturador.destruido,
  activo: entorno.capturador.activo,
};
for (const fn of (entorno.listeners.pageshow || []).slice()) fn({ persisted: true });
const pageshow = {
  creado: entorno.capturador.creado,
  destruido: entorno.capturador.destruido,
  activo: entorno.capturador.activo,
};

// Sin LectorUSB disponible, la página sigue cargando y el campo queda manual.
const sinLector = crearEntorno(false);
const etiquetaSinLector = sinLector.documento.getElementById("developer-etiqueta");
etiquetaSinLector.value = "MANUAL-456";
etiquetaSinLector.dispatchEvent(new Event("input", {bubbles: true}));

process.stdout.write(JSON.stringify({
  conDialogo, valida, confirmacionLimpiada, sinTraduccion, invalida, deshabilitada, manual, pagehide, pageshow,
  sinLector: {
    creado: sinLector.capturador.creado,
    valor: etiquetaSinLector.value,
    disabled: etiquetaSinLector.disabled,
  },
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos["conDialogo"] == {
        "valor": "",
        "estado": "Campo bloqueado",
        "estadoOculto": False,
        "disabled": False,
        "eventos": [],
    }
    assert datos["valida"] == {
        "creado": 1,
        "valor": "JTC000282490061",
        "disabled": False,
        "eventos": ["input"],
        "foco": 1,
        "seleccion": [15, 15],
        "estado": "Etiqueta llenada",
        "estadoOculto": False,
        "confirmacion": False,
    }
    assert datos["confirmacionLimpiada"] == {
        "valor": "ABC12345",
        "confirmacion": False,
    }
    assert datos["sinTraduccion"] == {
        "valor": "VALIDA-456",
        "estado": "developer.lector_etiqueta_aplicada",
        "estadoOculto": False,
    }
    assert datos["invalida"] == {
        "valor": "JTC000282490061",
        "estado": "Lectura inválida",
        "estadoOculto": False,
        "foco": 3,
        "disabled": False,
    }
    assert datos["deshabilitada"] == {
        "valor": "JTC000282490061",
        "estado": "Campo bloqueado",
        "disabled": True,
    }
    assert datos["manual"] == {
        "valor": "MANUAL-123",
        "disabled": False,
        "estado": "",
        "estadoOculto": True,
    }
    assert datos["pagehide"] == {"creado": 1, "destruido": 1, "activo": 0}
    assert datos["pageshow"] == {"creado": 2, "destruido": 1, "activo": 1}
    assert datos["sinLector"] == {
        "creado": 0,
        "valor": "MANUAL-456",
        "disabled": False,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_pageshow_idempotente_y_limitado_a_developer():
    script = r"""
const listeners = {};
const llamadas = [];

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento(conLab) {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!conLab && id === "developer-video") return null;
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
  };
}

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
    RestauracionBarras: {
      forzarRestauracionIa(activo) {
        llamadas.push(activo);
        return true;
      },
    },
  };
}

const ruta = require.resolve("./app/static/js/modo_developer.js");
global.document = crearDocumento(false);
global.window = crearVentana();
require(ruta);
const sinLab = {
  pageshow: (listeners.pageshow || []).length,
  llamadas: llamadas.length,
};

delete require.cache[ruta];
global.document = crearDocumento(true);
global.window = crearVentana();
global.window.location.pathname = "/guarda";
require(ruta);
const fueraDeveloper = {
  pageshow: (listeners.pageshow || []).length,
  llamadas: llamadas.length,
};

delete require.cache[ruta];
global.window = crearVentana();
require(ruta);
const listenerInicial = (listeners.pageshow || []).length;
const llamadasIniciales = llamadas.length;

delete require.cache[ruta];
require(ruta);
const listenerTrasRecargar = (listeners.pageshow || []).length;
const llamadasTrasRecargar = llamadas.length;

const manejadores = listeners.pageshow || [];
for (const fn of manejadores) fn({ persisted: false });
const llamadasPersistedFalse = llamadas.length;
for (const fn of manejadores) fn({ persisted: true });
const llamadasPersistedTrue = llamadas.length;
for (const fn of manejadores) fn({ persisted: undefined });
const llamadasPersistedUndefined = llamadas.length;
global.window.location.pathname = "/guarda";
for (const fn of manejadores) fn({ persisted: true });
const llamadasFueraDeveloper = llamadas.length;
global.window.location.pathname = "/developer";
for (const fn of manejadores) fn({ persisted: true });
const llamadasVueltaDeveloper = llamadas.length;

process.stdout.write(JSON.stringify({
  sinLab, fueraDeveloper,
  listenerInicial, listenerTrasRecargar,
  llamadasIniciales, llamadasTrasRecargar,
  llamadasPersistedFalse, llamadasPersistedTrue,
  llamadasPersistedUndefined,
  llamadasFueraDeveloper, llamadasVueltaDeveloper,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "sinLab": {"pageshow": 0, "llamadas": 0},
        "fueraDeveloper": {"pageshow": 0, "llamadas": 0},
        "listenerInicial": 1,
        "listenerTrasRecargar": 1,
        "llamadasIniciales": 1,
        "llamadasTrasRecargar": 2,
        "llamadasPersistedFalse": 2,
        "llamadasPersistedTrue": 3,
        "llamadasPersistedUndefined": 4,
        "llamadasFueraDeveloper": 4,
        "llamadasVueltaDeveloper": 5,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_pagehide_fallido_avisa_y_conserva_pendiente():
    script = r"""
const listeners = {};
const advertencias = [];
console.warn = (...args) => advertencias.push(
  args.map((valor) => String(valor)).join(" ")
);

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
  };
}

global.document = crearDocumento();
global.window = {
  location: { pathname: "/developer" },
  addEventListener(tipo, fn) {
    if (tipo === "pagehide") throw new Error("pagehide bloqueado");
    (listeners[tipo] = listeners[tipo] || []).push(fn);
  },
  removeEventListener(tipo, fn) {
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
};
const ruta = require.resolve("./app/static/js/modo_developer.js");
delete require.cache[ruta];
require(ruta);
const espacio = global.window.__vieModoDeveloper;
const pendientesPagehide = espacio && espacio.pendientes
  ? espacio.pendientes.pagehide
  : null;
const inciertosPagehide = espacio && espacio.pendientesInciertos
  ? espacio.pendientesInciertos.pagehide
  : null;
process.stdout.write(JSON.stringify({
  advertenciasPagehide: advertencias.filter(
    (texto) => texto.includes("pagehide")
  ).length,
  avisoPagehide: advertencias.some((texto) => texto.includes("pagehide")),
  pageshow: (listeners.pageshow || []).length,
  pagehide: (listeners.pagehide || []).length,
  pendienteRegistrado: Boolean(
    Array.isArray(pendientesPagehide)
    && pendientesPagehide.length === 1
    && typeof pendientesPagehide[0] === "function"
  ),
  inciertoRegistrado: Boolean(
    Array.isArray(inciertosPagehide)
    && inciertosPagehide.length === 1
    && typeof inciertosPagehide[0] === "function"
  ),
  pageshowEnEspacio: Boolean(
    espacio && espacio.manejadores
    && typeof espacio.manejadores.pageshow === "function"
  ),
  pagehideEnEspacio: Boolean(
    espacio && espacio.manejadores && espacio.manejadores.pagehide
  ),
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "advertenciasPagehide": 1,
        "avisoPagehide": True,
        "pageshow": 1,
        "pagehide": 0,
        "pendienteRegistrado": True,
        "inciertoRegistrado": True,
        "pageshowEnEspacio": True,
        "pagehideEnEspacio": False,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_ruta_compartida_y_ubicacion_invalida():
    script = r"""
const listeners = {};
const llamadas = [];
let forzado = false;

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener() {},
  };
}

function crearApi(extra) {
  const base = {
    forzarRestauracionIa(activo) {
      llamadas.push(activo);
      forzado = Boolean(activo);
      return forzado;
    },
    restauracionForzadaActiva() { return forzado; },
  };
  return Object.assign(base, extra || {});
}

const ruta = require.resolve("./app/static/js/modo_developer.js");

function evaluar(location, api) {
  for (const tipo of Object.keys(listeners)) delete listeners[tipo];
  llamadas.length = 0;
  forzado = false;
  global.document = crearDocumento();
  const ventana = {
    location,
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
  if (api) ventana.RestauracionBarras = api;
  global.window = ventana;
  delete require.cache[ruta];
  require(ruta);
  return {
    llamadas: llamadas.length,
    pageshow: (listeners.pageshow || []).length,
    forzado,
  };
}

const rutasCompartidas = Object.freeze(["/developer", "/developer/"]);
const escenarios = {
  developer: evaluar(
    { pathname: "/developer" },
    crearApi({ RUTAS_DEVELOPER: rutasCompartidas })
  ),
  developerConBarra: evaluar(
    { pathname: "/developer/" },
    crearApi({ RUTAS_DEVELOPER: rutasCompartidas })
  ),
  subruta: evaluar(
    { pathname: "/developer/otra" },
    crearApi({ RUTAS_DEVELOPER: rutasCompartidas })
  ),
  guarda: evaluar(
    { pathname: "/guarda" },
    crearApi({ RUTAS_DEVELOPER: rutasCompartidas })
  ),
  fallbackDeveloper: evaluar({ pathname: "/developer" }, crearApi()),
  fallbackDeveloperConBarra: evaluar({ pathname: "/developer/" }, crearApi()),
  fallbackGuarda: evaluar({ pathname: "/guarda" }, crearApi()),
  contratoCompartido: evaluar(
    { pathname: "/solo-developer" },
    crearApi({ RUTAS_DEVELOPER: Object.freeze(["/solo-developer"]) })
  ),
  contratoCompartidoDeveloper: evaluar(
    { pathname: "/developer" },
    crearApi({ RUTAS_DEVELOPER: Object.freeze(["/solo-developer"]) })
  ),
  rutaApiPrioritaria: evaluar(
    { pathname: "/ruta-api" },
    crearApi({
      RUTAS_DEVELOPER: rutasCompartidas,
      rutaEsDeveloper(ruta) { return ruta === "/ruta-api"; },
    })
  ),
  rutaApiDeveloper: evaluar(
    { pathname: "/developer" },
    crearApi({
      RUTAS_DEVELOPER: rutasCompartidas,
      rutaEsDeveloper(ruta) { return ruta === "/ruta-api"; },
    })
  ),
  sinLocation: evaluar(undefined, crearApi()),
  locationNula: evaluar(null, crearApi()),
  pathnameInvalido: evaluar({ pathname: 42 }, crearApi()),
};
process.stdout.write(JSON.stringify(escenarios));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "developer": {"llamadas": 1, "pageshow": 1, "forzado": True},
        "developerConBarra": {"llamadas": 1, "pageshow": 1, "forzado": True},
        "subruta": {"llamadas": 0, "pageshow": 0, "forzado": False},
        "guarda": {"llamadas": 0, "pageshow": 0, "forzado": False},
        "fallbackDeveloper": {"llamadas": 1, "pageshow": 1, "forzado": True},
        "fallbackDeveloperConBarra": {"llamadas": 1, "pageshow": 1, "forzado": True},
        "fallbackGuarda": {"llamadas": 0, "pageshow": 0, "forzado": False},
        "contratoCompartido": {"llamadas": 1, "pageshow": 1, "forzado": True},
        "contratoCompartidoDeveloper": {"llamadas": 0, "pageshow": 0, "forzado": False},
        "rutaApiPrioritaria": {"llamadas": 1, "pageshow": 1, "forzado": True},
        "rutaApiDeveloper": {"llamadas": 0, "pageshow": 0, "forzado": False},
        "sinLocation": {"llamadas": 0, "pageshow": 0, "forzado": False},
        "locationNula": {"llamadas": 0, "pageshow": 0, "forzado": False},
        "pathnameInvalido": {"llamadas": 0, "pageshow": 0, "forzado": False},
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_reintenta_forzar_sin_api_y_no_repite():
    script = r"""
const listeners = {};
const documentListeners = {};
const llamadas = [];
const estado = { forzado: false };

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function apiCompleta(registro, estadoActual, ventana) {
  return {
    RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
    rutaEsDeveloper(ruta) { return this.RUTAS_DEVELOPER.includes(ruta); },
    restauracionForzadaActiva() { return estadoActual.forzado; },
    forzarRestauracionIa(activo) {
      registro.push(activo);
      estadoActual.forzado = Boolean(activo)
        && this.rutaEsDeveloper(ventana.location.pathname);
      return estadoActual.forzado;
    },
  };
}

function reiniciarEventos() {
  for (const tipo of Object.keys(listeners)) delete listeners[tipo];
  for (const tipo of Object.keys(documentListeners)) delete documentListeners[tipo];
}

function disparar(tipo) {
  for (const fn of (listeners[tipo] || []).slice()) fn({ type: tipo });
}

function dispararDoc(tipo) {
  for (const fn of (documentListeners[tipo] || []).slice()) fn({ type: tipo });
}

function conteo(tipo) {
  return (listeners[tipo] || []).length;
}

function conteoDoc(tipo) {
  return (documentListeners[tipo] || []).length;
}

function descriptorNormal(ventana, valor) {
  const descriptor = Object.getOwnPropertyDescriptor(ventana, "RestauracionBarras");
  return Boolean(
    descriptor
    && !descriptor.get && !descriptor.set
    && descriptor.writable === true
    && descriptor.value === valor
  );
}

function tieneAccesor(ventana) {
  const descriptor = Object.getOwnPropertyDescriptor(ventana, "RestauracionBarras");
  return Boolean(descriptor && typeof descriptor.get === "function"
    && typeof descriptor.set === "function");
}

const ruta = require.resolve("./app/static/js/modo_developer.js");

// Módulo cargado después de load: la espera no se rinde y el evento fuerza.
reiniciarEventos();
llamadas.length = 0;
estado.forzado = false;
global.document = crearDocumento();
const ventana1 = crearVentana();
global.window = ventana1;
delete require.cache[ruta];
require(ruta);
const cargaTardia = {
  llamadas: llamadas.length,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
  accesor: tieneAccesor(ventana1),
  descriptorSinApi: Object.getOwnPropertyDescriptor(ventana1, "RestauracionBarras") === undefined,
};
disparar("load");
dispararDoc("DOMContentLoaded");
disparar("pageshow");
const trasLoadSinApi = {
  llamadas: llamadas.length,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
};
const api1 = apiCompleta(llamadas, estado, ventana1);
ventana1.RestauracionBarras = api1;
const trasAsignarSinEvento = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  descriptorNormal: descriptorNormal(ventana1, api1),
  accesor: tieneAccesor(ventana1),
};
disparar("vie-restauracion-barras-lista");
const trasEventoApi = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
  descriptorNormal: descriptorNormal(ventana1, api1),
};
for (let i = 0; i < 3; i += 1) {
  disparar("vie-restauracion-barras-lista");
  disparar("load");
  dispararDoc("DOMContentLoaded");
  for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
}
const trasRepetir = { llamadas: llamadas.length, forzado: estado.forzado };

// Módulo nunca cargado: la espera permanece sin abandonar ni duplicar.
reiniciarEventos();
llamadas.length = 0;
estado.forzado = false;
global.document = crearDocumento();
const ventana2 = crearVentana();
Object.defineProperty(ventana2, "RestauracionBarras", {
  configurable: false,
  enumerable: true,
  writable: true,
  value: undefined,
});
global.window = ventana2;
delete require.cache[ruta];
require(ruta);
const pendienteSinApi = {
  llamadas: llamadas.length,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
};
for (let i = 0; i < 3; i += 1) {
  disparar("load");
  dispararDoc("DOMContentLoaded");
  for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
}
const descriptorPendiente = Object.getOwnPropertyDescriptor(ventana2, "RestauracionBarras");
const trasReintentosSinApi = {
  llamadas: llamadas.length,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  descriptorIntacto: Boolean(
    descriptorPendiente
    && descriptorPendiente.configurable === false
    && descriptorPendiente.value === undefined
    && !descriptorPendiente.get && !descriptorPendiente.set
  ),
};
const api2 = apiCompleta(llamadas, estado, ventana2);
ventana2.RestauracionBarras = api2;
disparar("vie-restauracion-barras-lista");
const descriptorTrasEvento = Object.getOwnPropertyDescriptor(ventana2, "RestauracionBarras");
const trasEventoApiTardia = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  descriptorNormal: descriptorNormal(ventana2, api2),
  descriptorConfigurable: Boolean(
    descriptorTrasEvento && descriptorTrasEvento.configurable === false
  ),
  eventoApi: conteo("vie-restauracion-barras-lista"),
};

// Cambio de ruta fuera de /developer: limpia la espera sin forzar.
reiniciarEventos();
llamadas.length = 0;
estado.forzado = false;
global.document = crearDocumento();
const ventana3 = crearVentana();
global.window = ventana3;
delete require.cache[ruta];
require(ruta);
const pendienteAntesDeSalir = {
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
};
ventana3.location.pathname = "/guarda";
disparar("vie-restauracion-barras-lista");
const trasSalir = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
};

process.stdout.write(JSON.stringify({
  cargaTardia, trasLoadSinApi, trasAsignarSinEvento, trasEventoApi,
  trasRepetir, pendienteSinApi, trasReintentosSinApi, trasEventoApiTardia,
  pendienteAntesDeSalir, trasSalir,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "cargaTardia": {
            "llamadas": 0,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "accesor": False,
            "descriptorSinApi": True,
        },
        "trasLoadSinApi": {
            "llamadas": 0,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
        },
        "trasAsignarSinEvento": {
            "llamadas": 0,
            "forzado": False,
            "descriptorNormal": True,
            "accesor": False,
        },
        "trasEventoApi": {
            "llamadas": 1,
            "forzado": True,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 1,
            "descriptorNormal": True,
        },
        "trasRepetir": {"llamadas": 1, "forzado": True},
        "pendienteSinApi": {
            "llamadas": 0,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
        },
        "trasReintentosSinApi": {
            "llamadas": 0,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "descriptorIntacto": True,
        },
        "trasEventoApiTardia": {
            "llamadas": 1,
            "forzado": True,
            "descriptorNormal": True,
            "descriptorConfigurable": True,
            "eventoApi": 0,
        },
        "pendienteAntesDeSalir": {
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
        },
        "trasSalir": {
            "llamadas": 0,
            "forzado": False,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 1,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_pageshow_reemplaza_manejador_obsoleto():
    script = r"""
const listeners = {};
const llamadas = [];
const estado = { forzado: false };

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener() {},
  };
}

const ventana = {
  location: { pathname: "/developer" },
  addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
  removeEventListener(tipo, fn) {
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
  RestauracionBarras: {
    RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
    rutaEsDeveloper(pathname) { return this.RUTAS_DEVELOPER.includes(pathname); },
    restauracionForzadaActiva() { return estado.forzado; },
    forzarRestauracionIa(activo) {
      llamadas.push(activo);
      estado.forzado = Boolean(activo) && this.rutaEsDeveloper(ventana.location.pathname);
      return estado.forzado;
    },
  },
};
const obsoleto = () => {};
ventana.__vieModoDeveloper = {
  manejadores: { pageshow: obsoleto, pagehide: null },
  pendientes: { pageshow: [], pagehide: [] },
  esperaApi: null,
};
const espacio = ventana.__vieModoDeveloper;
global.document = crearDocumento();
global.window = ventana;
const ruta = require.resolve("./app/static/js/modo_developer.js");
require(ruta);
const inicial = {
  pageshow: (listeners.pageshow || []).length,
  manejadorValido: (listeners.pageshow || []).length === 1
    && listeners.pageshow[0] === espacio.manejadores.pageshow
    && listeners.pageshow.indexOf(obsoleto) < 0,
  llamadas: llamadas.length,
};

ventana.removeEventListener("pageshow", espacio.manejadores.pageshow);
espacio.manejadores.pageshow = obsoleto;
delete require.cache[ruta];
require(ruta);
const trasReevalConClaveObsoleta = {
  pageshow: (listeners.pageshow || []).length,
  manejadorValido: (listeners.pageshow || []).length === 1
    && listeners.pageshow[0] === espacio.manejadores.pageshow
    && listeners.pageshow.indexOf(obsoleto) < 0,
  llamadas: llamadas.length,
};

estado.forzado = false;
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
const trasRestablecerForzado = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
};

const anterior = espacio.manejadores.pageshow;
delete require.cache[ruta];
require(ruta);
const trasReevaluacionDuplicada = {
  pageshow: (listeners.pageshow || []).length,
  manejadorVigente: (listeners.pageshow || []).length === 1
    && listeners.pageshow[0] === espacio.manejadores.pageshow
    && listeners.pageshow.indexOf(anterior) < 0,
  llamadas: llamadas.length,
  contieneAnterior: (listeners.pageshow || []).indexOf(anterior) >= 0,
};

ventana.location.pathname = "/guarda";
delete require.cache[ruta];
require(ruta);
const fueraDeveloper = {
  pageshow: (listeners.pageshow || []).length,
  claveEliminada: !espacio.manejadores.pageshow,
};

ventana.location.pathname = "/developer";
delete require.cache[ruta];
require(ruta);
const vueltaDeveloper = {
  pageshow: (listeners.pageshow || []).length,
  manejadorValido: (listeners.pageshow || []).length === 1
    && listeners.pageshow[0] === espacio.manejadores.pageshow,
};
process.stdout.write(JSON.stringify({
  inicial, trasReevalConClaveObsoleta, trasRestablecerForzado,
  trasReevaluacionDuplicada, fueraDeveloper, vueltaDeveloper,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "inicial": {"pageshow": 1, "manejadorValido": True, "llamadas": 1},
        "trasReevalConClaveObsoleta": {
            "pageshow": 1,
            "manejadorValido": True,
            "llamadas": 1,
        },
        "trasRestablecerForzado": {"llamadas": 2, "forzado": True},
        "trasReevaluacionDuplicada": {
            "pageshow": 1,
            "manejadorVigente": True,
            "llamadas": 2,
            "contieneAnterior": False,
        },
        "fueraDeveloper": {"pageshow": 0, "claveEliminada": True},
        "vueltaDeveloper": {"pageshow": 1, "manejadorValido": True},
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_pageshow_limpieza_transaccional():
    script = r"""
const ruta = require.resolve("./app/static/js/modo_developer.js");
let listeners = {};
let llamadas = 0;
let estadoForzado = false;

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
    replaceChildren() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener() {},
  };
}

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) {
      (listeners[tipo] = listeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
    RestauracionBarras: {
      restauracionForzadaActiva() { return estadoForzado; },
      forzarRestauracionIa(activo) {
        llamadas += 1;
        estadoForzado = Boolean(activo);
        return estadoForzado;
      },
    },
  };
}

function preparar() {
  listeners = {};
  llamadas = 0;
  estadoForzado = false;
  global.document = crearDocumento();
  const ventana = crearVentana();
  global.window = ventana;
  delete require.cache[ruta];
  return ventana;
}

function conteo(tipo) {
  return (listeners[tipo] || []).length;
}

function tiene(tipo, fn) {
  return (listeners[tipo] || []).indexOf(fn) >= 0;
}

// Alta que lanza: no deja listener huérfano ni propiedad; luego reintenta.
const ventanaA = preparar();
let fallarPageshow = true;
const addA = ventanaA.addEventListener;
ventanaA.addEventListener = function (tipo, fn) {
  if (tipo === "pageshow" && fallarPageshow) {
    throw new Error("add pageshow bloqueado");
  }
  return addA.call(this, tipo, fn);
};
require(ruta);
const espacioA = ventanaA.__vieModoDeveloper;
const trasAltaFallida = {
  pageshow: conteo("pageshow"),
  pagehide: conteo("pagehide"),
  sinPropiedadPageshow: !espacioA.manejadores.pageshow,
  pagehideRegistrado: typeof espacioA.manejadores.pagehide === "function",
};
fallarPageshow = false;
delete require.cache[ruta];
require(ruta);
const nuevoA = (listeners.pageshow || [])[0];
const trasReintentoAlta = {
  pageshow: conteo("pageshow"),
  propietario: espacioA.manejadores.pageshow === nuevoA,
  unico: conteo("pageshow") === 1,
};

// Retiro que lanza: conserva refs y listeners previos sin duplicar; al
// restaurar removeEventListener reemplaza de forma atómica.
const ventanaB = preparar();
require(ruta);
const espacioB = ventanaB.__vieModoDeveloper;
const oldBShow = espacioB.manejadores.pageshow;
const oldBHide = espacioB.manejadores.pagehide;
const removerOriginal = ventanaB.removeEventListener;
ventanaB.removeEventListener = function () {
  throw new Error("remove bloqueado");
};
delete require.cache[ruta];
require(ruta);
const trasRemoveFallido = {
  pageshow: conteo("pageshow"),
  pagehide: conteo("pagehide"),
  mismaPageshow: espacioB.manejadores.pageshow === oldBShow,
  mismaPagehide: espacioB.manejadores.pagehide === oldBHide,
  conservaViejos: tiene("pageshow", oldBShow) && tiene("pagehide", oldBHide),
};
ventanaB.removeEventListener = removerOriginal;
delete require.cache[ruta];
require(ruta);
const nuevoBShow = espacioB.manejadores.pageshow;
const nuevoBHide = espacioB.manejadores.pagehide;
const trasRecuperarRemove = {
  pageshow: conteo("pageshow"),
  pagehide: conteo("pagehide"),
  pageshowNuevo: nuevoBShow !== oldBShow
    && nuevoBShow === (listeners.pageshow || [])[0]
    && !tiene("pageshow", oldBShow),
  pagehideNuevo: nuevoBHide !== oldBHide
    && nuevoBHide === (listeners.pagehide || [])[0]
    && !tiene("pagehide", oldBHide),
};

// Propiedad no configurable (namespace y campo escribible): no se borra nada,
// se reemplaza el campo tras retirar el listener anterior, sin duplicar.
const ventanaC = preparar();
require(ruta);
const espacioC = ventanaC.__vieModoDeveloper;
const oldCShow = espacioC.manejadores.pageshow;
Object.defineProperty(ventanaC, "__vieModoDeveloper", {
  configurable: false,
  enumerable: true,
  writable: false,
  value: espacioC,
});
Object.defineProperty(espacioC.manejadores, "pageshow", {
  configurable: false,
  enumerable: true,
  writable: true,
  value: oldCShow,
});
delete require.cache[ruta];
require(ruta);
const nuevoCShow = espacioC.manejadores.pageshow;
const trasDeleteEscribible = {
  pageshow: conteo("pageshow"),
  propietario: espacioC.manejadores.pageshow === nuevoCShow,
  nuevo: nuevoCShow !== oldCShow,
  vigente: nuevoCShow === (listeners.pageshow || [])[0],
  viejoRemovido: !tiene("pageshow", oldCShow),
};

// Propiedad no escribible: conserva la ref anterior (no la anula) y no agrega
// listeners huérfanos.
const ventanaD = preparar();
require(ruta);
const espacioD = ventanaD.__vieModoDeveloper;
const oldDShow = espacioD.manejadores.pageshow;
Object.defineProperty(espacioD.manejadores, "pageshow", {
  configurable: false,
  enumerable: true,
  writable: false,
  value: oldDShow,
});
delete require.cache[ruta];
require(ruta);
const trasGuardarFallido = {
  pageshow: conteo("pageshow"),
  propietario: espacioD.manejadores.pageshow === oldDShow,
  noEsNull: espacioD.manejadores.pageshow !== null,
  viejoRemovido: !tiene("pageshow", oldDShow),
};

process.stdout.write(JSON.stringify({
  trasAltaFallida,
  trasReintentoAlta,
  trasRemoveFallido,
  trasRecuperarRemove,
  trasDeleteEscribible,
  trasGuardarFallido,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasAltaFallida": {
            "pageshow": 0,
            "pagehide": 1,
            "sinPropiedadPageshow": True,
            "pagehideRegistrado": True,
        },
        "trasReintentoAlta": {
            "pageshow": 1,
            "propietario": True,
            "unico": True,
        },
        "trasRemoveFallido": {
            "pageshow": 1,
            "pagehide": 1,
            "mismaPageshow": True,
            "mismaPagehide": True,
            "conservaViejos": True,
        },
        "trasRecuperarRemove": {
            "pageshow": 1,
            "pagehide": 1,
            "pageshowNuevo": True,
            "pagehideNuevo": True,
        },
        "trasDeleteEscribible": {
            "pageshow": 1,
            "propietario": True,
            "nuevo": True,
            "vigente": True,
            "viejoRemovido": True,
        },
        "trasGuardarFallido": {
            "pageshow": 0,
            "propietario": True,
            "noEsNull": True,
            "viejoRemovido": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_pageshow_limpia_fuera_developer_y_conserva_en_developer():
    script = r"""
const listeners = {};
const store = new Map([["vie_restauracion_ia", "0"]]);
const escrituras = [];
global.window = {
  location: { pathname: "/developer" },
  addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
  removeEventListener(tipo, fn) {
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
  __vieRestauracionBarras: {
    estado: { restauracionForzada: true },
    manejadorPagehide: null,
    manejadorPageshow: null,
  },
};
global.document = {};
global.localStorage = {
  getItem(clave) { return store.has(clave) ? store.get(clave) : null; },
  setItem(clave, valor) {
    escrituras.push([clave, String(valor)]);
    store.set(clave, String(valor));
  },
  removeItem(clave) {
    escrituras.push([clave, null]);
    store.delete(clave);
  },
};
const ruta = require.resolve("./app/static/js/restauracion_barras.js");
const api = require(ruta);
const cargaInicialDeveloper = {
  forzada: api.restauracionForzadaActiva(),
  activa: api.restauracionIaActiva(),
  pageshow: (listeners.pageshow || []).length,
  pagehide: (listeners.pagehide || []).length,
};
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: false });
const trasPageshowDeveloperNormal = api.restauracionForzadaActiva();
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
const trasPageshowDeveloperPersistido = api.restauracionForzadaActiva();

delete require.cache[ruta];
require(ruta);
const reevaluacion = {
  pageshow: (listeners.pageshow || []).length,
  pagehide: (listeners.pagehide || []).length,
  forzada: api.restauracionForzadaActiva(),
};

global.window.location.pathname = "/guarda";
const consultaFuera = {
  forzada: api.restauracionForzadaActiva(),
  flag: global.window.__vieRestauracionBarras.estado.restauracionForzada,
  activa: api.restauracionIaActiva(),
};
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: false });
const trasPageshowFuera = {
  forzada: api.restauracionForzadaActiva(),
  flag: global.window.__vieRestauracionBarras.estado.restauracionForzada,
  activa: api.restauracionIaActiva(),
};
global.window.location.pathname = "/developer";
const vuelveSinForzar = api.restauracionForzadaActiva();

const forzadoDeNuevo = api.forzarRestauracionIa(true);
global.window.location.pathname = "/guarda";
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
const trasPageshowFueraPersistido = {
  forzada: api.restauracionForzadaActiva(),
  flag: global.window.__vieRestauracionBarras.estado.restauracionForzada,
};

global.window.location.pathname = "/developer";
const forzadoParaPersistido = api.forzarRestauracionIa(true);
global.window.location.pathname = "/guarda";
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: false });
const trasPageshowFueraNormal = {
  forzada: api.restauracionForzadaActiva(),
  flag: global.window.__vieRestauracionBarras.estado.restauracionForzada,
};

global.window.location.pathname = "/developer";
const forzarParaBfcache = api.forzarRestauracionIa(true);
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
const trasPageshowDeveloperPersistidoBfcache = {
  forzada: api.restauracionForzadaActiva(),
  flag: global.window.__vieRestauracionBarras.estado.restauracionForzada,
};

// Consulta pura en /developer no altera el forzado y popstate dentro de la
// ruta del laboratorio tampoco lo limpia.
for (const fn of (listeners.popstate || []).slice()) fn({ type: "popstate" });
const trasPopstateDeveloper = {
  forzada: api.restauracionForzadaActiva(),
  flag: global.window.__vieRestauracionBarras.estado.restauracionForzada,
};

// Salir de /developer vía popstate/hashchange limpia explícitamente el flag.
global.window.location.pathname = "/guarda";
for (const fn of (listeners.popstate || []).slice()) fn({ type: "popstate" });
const trasPopstateFuera = {
  forzada: api.restauracionForzadaActiva(),
  flag: global.window.__vieRestauracionBarras.estado.restauracionForzada,
};
global.window.location.pathname = "/developer";
const forzarParaHash = api.forzarRestauracionIa(true);
global.window.location.pathname = "/guarda";
for (const fn of (listeners.hashchange || []).slice()) fn({ type: "hashchange" });
const trasHashchangeFuera = {
  forzada: api.restauracionForzadaActiva(),
  flag: global.window.__vieRestauracionBarras.estado.restauracionForzada,
};
global.window.location.pathname = "/developer";
api.forzarRestauracionIa(true);

for (const fn of (listeners.pagehide || []).slice()) fn();
const trasPagehide = {
  forzada: api.restauracionForzadaActiva(),
  flag: global.window.__vieRestauracionBarras.estado.restauracionForzada,
};
process.stdout.write(JSON.stringify({
  cargaInicialDeveloper,
  trasPageshowDeveloperNormal,
  trasPageshowDeveloperPersistido,
  reevaluacion,
  consultaFuera,
  vuelveSinForzar,
  forzadoDeNuevo,
  trasPageshowFuera,
  forzadoParaPersistido,
  trasPageshowFueraPersistido,
  trasPageshowFueraNormal,
  forzarParaBfcache,
  trasPageshowDeveloperPersistidoBfcache,
  trasPopstateDeveloper,
  trasPopstateFuera,
  forzarParaHash,
  trasHashchangeFuera,
  trasPagehide,
  pageshowFinal: (listeners.pageshow || []).length,
  pagehideFinal: (listeners.pagehide || []).length,
  escrituras,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "cargaInicialDeveloper": {
            "forzada": True,
            "activa": True,
            "pageshow": 1,
            "pagehide": 1,
        },
        "trasPageshowDeveloperNormal": True,
        "trasPageshowDeveloperPersistido": True,
        "reevaluacion": {"pageshow": 1, "pagehide": 1, "forzada": True},
        "consultaFuera": {"forzada": False, "flag": True, "activa": False},
        "vuelveSinForzar": False,
        "forzadoDeNuevo": True,
        "trasPageshowFuera": {"forzada": False, "flag": False, "activa": False},
        "forzadoParaPersistido": True,
        "trasPageshowFueraPersistido": {"forzada": False, "flag": False},
        "trasPageshowFueraNormal": {"forzada": False, "flag": False},
        "forzarParaBfcache": True,
        "trasPageshowDeveloperPersistidoBfcache": {"forzada": True, "flag": True},
        "trasPopstateDeveloper": {"forzada": True, "flag": True},
        "trasPopstateFuera": {"forzada": False, "flag": False},
        "forzarParaHash": True,
        "trasHashchangeFuera": {"forzada": False, "flag": False},
        "trasPagehide": {"forzada": False, "flag": False},
        "pageshowFinal": 1,
        "pagehideFinal": 1,
        "escrituras": [],
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_forzar_restauracion_ia_no_escribe_localstorage_y_se_aplica():
    script = r"""
const store = new Map([["vie_restauracion_ia", "0"]]);
const escrituras = [];
const listeners = {};
global.window = {
  location: { pathname: "/developer" },
  addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
  removeEventListener(tipo, fn) {
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
};
global.document = {};
global.localStorage = {
  getItem(clave) { return store.has(clave) ? store.get(clave) : null; },
  setItem(clave, valor) { escrituras.push([clave, String(valor)]); store.set(clave, String(valor)); },
  removeItem(clave) { escrituras.push([clave, null]); store.delete(clave); },
};
const ruta = require.resolve("./app/static/js/restauracion_barras.js");
const primeraApi = require(ruta);
const espacioPrimero = window.__vieRestauracionBarras;
delete require.cache[ruta];
const api = require(ruta);
const espacioCompartido = Boolean(espacioPrimero)
  && window.__vieRestauracionBarras === espacioPrimero;
const clavesSueltas = ["__vieRestauracionBarrasEstado", "__vieRestauracionBarrasPagehide"]
  .filter((clave) => Object.prototype.hasOwnProperty.call(window, clave));
const rutas = {
  developer: api.rutaEsDeveloper("/developer"),
  conBarra: api.rutaEsDeveloper("/developer/"),
  subruta: api.rutaEsDeveloper("/developer/otra"),
  guarda: api.rutaEsDeveloper("/guarda"),
  vacia: api.rutaEsDeveloper(""),
  nula: api.rutaEsDeveloper(null),
};
const rutasCentrales = Array.from(api.RUTAS_DEVELOPER);
const rutasCentralesCongeladas = Object.isFrozen(api.RUTAS_DEVELOPER);
const pagehideListeners = (listeners.pagehide || []).length;
const pageshowListeners = (listeners.pageshow || []).length;
const antes = api.restauracionIaActiva();
const forzado = api.forzarRestauracionIa(true);
const forzada = api.restauracionIaActiva();
const forzadaPura = api.restauracionForzadaActiva();
const forzadaPrimeraApi = primeraApi.restauracionIaActiva();
const trasForzar = store.get("vie_restauracion_ia");
const guardarForzadoTrue = api.guardarRestauracionIa(true);
const guardarForzadoFalse = api.guardarRestauracionIa(false);
const guardarForzadoFalseEsRechazo = api.esRechazoRestauracionForzada(guardarForzadoFalse);
const siguenForzada = api.restauracionIaActiva();
const trasGuardarForzado = store.get("vie_restauracion_ia");
const escriturasForzado = escrituras.length;
for (const fn of listeners.pagehide || []) fn();
const trasPagehide = api.restauracionIaActiva();
const forzadoDeNuevo = api.forzarRestauracionIa(true);
const activaDeNuevo = api.restauracionIaActiva();
const liberada = api.forzarRestauracionIa(false);
const trasLiberarApi = api.restauracionIaActiva();
const forzarParaRuta = api.forzarRestauracionIa(true);
window.location.pathname = "/guarda";
const fueraDeDeveloper = api.restauracionIaActiva();
const forzadaFuera = api.restauracionForzadaActiva();
const flagResidualTrasSalir = window.__vieRestauracionBarras.estado.restauracionForzada;
for (const fn of (listeners.pagehide || []).slice()) fn();
const flagTrasPagehideFuera = window.__vieRestauracionBarras.estado.restauracionForzada;
const forzadaTrasPagehideFuera = api.restauracionForzadaActiva();
window.location.pathname = "/developer";
const sigueForzadaTrasConsultar = api.restauracionIaActiva();
const forzarAntesDeSalir = api.forzarRestauracionIa(true);
window.location.pathname = "/guarda";
const forzarEnGuarda = api.forzarRestauracionIa(true);
const flagTrasForzarEnGuarda = window.__vieRestauracionBarras.estado.restauracionForzada;
window.location.pathname = "/developer";
const trasVolverDeveloper = api.restauracionIaActiva();
const guardarDeveloperSinForzar = api.guardarRestauracionIa(true);
const trasGuardarDeveloperSinForzar = store.get("vie_restauracion_ia");
const guardarDeveloperSinForzarFalse = api.guardarRestauracionIa(false);
const trasGuardarDeveloperSinForzarFalse = store.get("vie_restauracion_ia");
store.set("vie_restauracion_ia", "1");
window.location.pathname = "/guarda";
const guardaConPreferencia = api.restauracionIaActiva();
const guardarEnGuarda = api.guardarRestauracionIa(false);
const trasGuardarEnGuarda = store.get("vie_restauracion_ia");
process.stdout.write(JSON.stringify({
  rutas, rutasCentrales, rutasCentralesCongeladas,
  pagehideListeners, pageshowListeners, espacioCompartido, clavesSueltas,
  antes, forzado, forzada, forzadaPura, forzadaPrimeraApi, trasForzar,
  guardarForzadoTrue, guardarForzadoFalse, guardarForzadoFalseEsRechazo,
  siguenForzada, trasGuardarForzado, escriturasForzado,
  trasPagehide, forzadoDeNuevo, activaDeNuevo, liberada, trasLiberarApi, forzarParaRuta,
  fueraDeDeveloper, forzadaFuera, flagResidualTrasSalir,
  flagTrasPagehideFuera, forzadaTrasPagehideFuera,
  sigueForzadaTrasConsultar, forzarAntesDeSalir, forzarEnGuarda, flagTrasForzarEnGuarda,
  trasVolverDeveloper, guardarDeveloperSinForzar, trasGuardarDeveloperSinForzar,
  guardarDeveloperSinForzarFalse, trasGuardarDeveloperSinForzarFalse,
  guardaConPreferencia, guardarEnGuarda, trasGuardarEnGuarda,
  escrituras,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "rutas": {
            "developer": True,
            "conBarra": True,
            "subruta": False,
            "guarda": False,
            "vacia": False,
            "nula": False,
        },
        "rutasCentrales": ["/developer", "/developer/"],
        "rutasCentralesCongeladas": True,
        "pagehideListeners": 1,
        "pageshowListeners": 1,
        "espacioCompartido": True,
        "clavesSueltas": [],
        "antes": False,
        "forzado": True,
        "forzada": True,
        "forzadaPura": True,
        "forzadaPrimeraApi": True,
        "trasForzar": "0",
        "guardarForzadoTrue": True,
        "guardarForzadoFalse": {"rechazo": "restauracion_forzada"},
        "guardarForzadoFalseEsRechazo": True,
        "siguenForzada": True,
        "trasGuardarForzado": "0",
        "escriturasForzado": 0,
        "trasPagehide": False,
        "forzadoDeNuevo": True,
        "activaDeNuevo": True,
        "liberada": False,
        "trasLiberarApi": False,
        "forzarParaRuta": True,
        "fueraDeDeveloper": False,
        "forzadaFuera": False,
        "flagResidualTrasSalir": False,
        "flagTrasPagehideFuera": False,
        "forzadaTrasPagehideFuera": False,
        "sigueForzadaTrasConsultar": False,
        "forzarAntesDeSalir": True,
        "forzarEnGuarda": False,
        "flagTrasForzarEnGuarda": False,
        "trasVolverDeveloper": False,
        "guardarDeveloperSinForzar": True,
        "trasGuardarDeveloperSinForzar": "1",
        "guardarDeveloperSinForzarFalse": True,
        "trasGuardarDeveloperSinForzarFalse": "0",
        "guardaConPreferencia": True,
        "guardarEnGuarda": True,
        "trasGuardarEnGuarda": "0",
        "escrituras": [
            ["vie_restauracion_ia", "1"],
            ["vie_restauracion_ia", "0"],
            ["vie_restauracion_ia", "0"],
        ],
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_guardar_restauracion_ia_semantica_de_fallo_y_modo_forzado():
    script = r"""
const errores = [];
console.error = (...args) => errores.push(args.length);
const escrituras = [];
function storageQueFalla() {
  return {
    getItem() { return "0"; },
    setItem(clave, valor) {
      escrituras.push([clave, String(valor)]);
      throw new Error("cuota");
    },
    removeItem() {},
  };
}
const listeners = {};
global.window = {
  location: { pathname: "/developer" },
  addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
  removeEventListener(tipo, fn) {
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
};
global.document = {};
global.localStorage = storageQueFalla();
const api = require("./app/static/js/restauracion_barras.js");
const falloSetItemTrue = api.guardarRestauracionIa(true);
const falloSetItemFalse = api.guardarRestauracionIa(false);
const intentosConFallo = escrituras.length;
global.localStorage = undefined;
const sinStorageTrue = api.guardarRestauracionIa(true);
const sinStorageFalse = api.guardarRestauracionIa(false);
const forzado = api.forzarRestauracionIa(true);
escrituras.length = 0;
global.localStorage = storageQueFalla();
const forzadaAntesDeGuardar = api.restauracionForzadaActiva();
const forzadoTrue = api.guardarRestauracionIa(true);
const forzadoFalse = api.guardarRestauracionIa(false);
const forzadoFalseEsRechazo = api.esRechazoRestauracionForzada(forzadoFalse);
const intentosForzado = escrituras.length;
const forzadaTrasIntentos = api.restauracionForzadaActiva();
const siguientesForzado = api.restauracionIaActiva();
const forzadaActiva = api.restauracionForzadaActiva();
const liberada = api.forzarRestauracionIa(false);
const forzadaTrasLiberar = api.restauracionForzadaActiva();
process.stdout.write(JSON.stringify({
  falloSetItemTrue, falloSetItemFalse, intentosConFallo,
  sinStorageTrue, sinStorageFalse,
  forzado, forzadaAntesDeGuardar, forzadoTrue, forzadoFalse,
  forzadoFalseEsRechazo,
  intentosForzado, forzadaTrasIntentos, siguientesForzado,
  forzadaActiva, liberada, forzadaTrasLiberar,
  errores: errores.length,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "falloSetItemTrue": False,
        "falloSetItemFalse": False,
        "intentosConFallo": 2,
        "sinStorageTrue": False,
        "sinStorageFalse": False,
        "forzado": True,
        "forzadaAntesDeGuardar": True,
        "forzadoTrue": True,
        "forzadoFalse": {"rechazo": "restauracion_forzada"},
        "forzadoFalseEsRechazo": True,
        "intentosForzado": 0,
        "forzadaTrasIntentos": True,
        "siguientesForzado": True,
        "forzadaActiva": True,
        "liberada": False,
        "forzadaTrasLiberar": False,
        "errores": 2,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_limpia_espera_en_cambio_de_ruta_y_sin_dom():
    script = r"""
const listeners = {};
const documentListeners = {};
const llamadas = [];
const estado = { forzado: false };

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento(opciones) {
  const elementos = new Map();
  return {
    opciones: opciones,
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (this.opciones && !this.opciones.conLab && id === "developer-video") return null;
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function reiniciarEventos() {
  for (const tipo of Object.keys(listeners)) delete listeners[tipo];
  for (const tipo of Object.keys(documentListeners)) delete documentListeners[tipo];
}

function disparar(tipo, evento) {
  for (const fn of (listeners[tipo] || []).slice()) fn(evento || { type: tipo });
}

function dispararDoc(tipo) {
  for (const fn of (documentListeners[tipo] || []).slice()) fn({ type: tipo });
}

function conteo(tipo) {
  return (listeners[tipo] || []).length;
}

function conteoDoc(tipo) {
  return (documentListeners[tipo] || []).length;
}

const ruta = require.resolve("./app/static/js/modo_developer.js");

// pageshow fuera de /developer retira la espera pendiente sin forzar.
reiniciarEventos();
llamadas.length = 0;
estado.forzado = false;
global.document = crearDocumento({ conLab: true });
const ventana1 = crearVentana();
global.window = ventana1;
delete require.cache[ruta];
require(ruta);
const pendienteInicial = {
  llamadas: llamadas.length,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
};
ventana1.location.pathname = "/guarda";
disparar("pageshow", { persisted: true });
const trasPageshowFuera = {
  llamadas: llamadas.length,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
};
disparar("vie-restauracion-barras-lista");
disparar("load");
dispararDoc("DOMContentLoaded");
const trasEventosTrasSalir = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
};

// Retorno temprano sin DOM del laboratorio: limpia listeners previos.
reiniciarEventos();
llamadas.length = 0;
estado.forzado = false;
const documento2 = crearDocumento({ conLab: true });
global.document = documento2;
const ventana2 = crearVentana();
global.window = ventana2;
delete require.cache[ruta];
require(ruta);
const conDomAntes = {
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
};
documento2.opciones.conLab = false;
delete require.cache[ruta];
require(ruta);
const trasRetornoSinDom = {
  llamadas: llamadas.length,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
  claveEsperaEliminada: Boolean(
    ventana2.__vieModoDeveloper
    && !Object.prototype.hasOwnProperty.call(
      ventana2.__vieModoDeveloper, "esperaApi"
    )
  ),
  clavePageshowEliminada: Boolean(
    ventana2.__vieModoDeveloper
    && !ventana2.__vieModoDeveloper.manejadores.pageshow
  ),
};
process.stdout.write(JSON.stringify({
  pendienteInicial, trasPageshowFuera, trasEventosTrasSalir,
  conDomAntes, trasRetornoSinDom,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "pendienteInicial": {
            "llamadas": 0,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
        },
        "trasPageshowFuera": {
            "llamadas": 0,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 1,
        },
        "trasEventosTrasSalir": {
            "llamadas": 0,
            "forzado": False,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
        },
        "conDomAntes": {
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
        },
        "trasRetornoSinDom": {
            "llamadas": 0,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 0,
            "claveEsperaEliminada": True,
            "clavePageshowEliminada": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_retorno_sin_dom_conserva_pendientes_si_falla_limpieza():
    script = r"""
const listeners = {};
const documentListeners = {};

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento(conLab) {
  const elementos = new Map();
  const documento = {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    conLab,
    getElementById(id) {
      if (!documento.conLab && id === "developer-video") return null;
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
  return documento;
}

const ventana = {
  location: { pathname: "/developer" },
  addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
  removeEventListener(tipo, fn) {
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
};
const documento = crearDocumento(true);
global.document = documento;
global.window = ventana;
const ruta = require.resolve("./app/static/js/modo_developer.js");
delete require.cache[ruta];
require(ruta);
const espacio = ventana.__vieModoDeveloper;
const registroInicial = espacio.esperaApi;
const pageshowInicial = espacio.manejadores.pageshow;
const pagehideInicial = espacio.manejadores.pagehide;

const quitarVentana = ventana.removeEventListener;
const quitarDocumento = documento.removeEventListener;
ventana.removeEventListener = function () { throw new Error("remove ventana bloqueado"); };
documento.removeEventListener = function () { throw new Error("remove documento bloqueado"); };
documento.conLab = false;
delete require.cache[ruta];
require(ruta);
const trasRetornoConFallo = {
  eventoApi: (listeners["vie-restauracion-barras-lista"] || []).length,
  load: (listeners.load || []).length,
  domContentLoaded: (documentListeners.DOMContentLoaded || []).length,
  pageshow: (listeners.pageshow || []).length,
  pagehide: (listeners.pagehide || []).length,
  esperaConservada: espacio.esperaApi === registroInicial
    && Boolean(registroInicial && registroInicial.activa === true),
  pageshowConservado: espacio.manejadores.pageshow === pageshowInicial,
  pagehideConservado: espacio.manejadores.pagehide === pagehideInicial,
  pendientePageshow: (espacio.pendientes.pageshow || []).indexOf(pageshowInicial) >= 0,
};

ventana.removeEventListener = quitarVentana;
documento.removeEventListener = quitarDocumento;
documento.conLab = true;
delete require.cache[ruta];
require(ruta);
const trasRecuperar = {
  eventoApi: (listeners["vie-restauracion-barras-lista"] || []).length,
  load: (listeners.load || []).length,
  domContentLoaded: (documentListeners.DOMContentLoaded || []).length,
  pageshow: (listeners.pageshow || []).length,
  pagehide: (listeners.pagehide || []).length,
  pageshowNuevo: espacio.manejadores.pageshow !== pageshowInicial
    && espacio.manejadores.pageshow === (listeners.pageshow || [])[0],
  pagehideNuevo: espacio.manejadores.pagehide !== pagehideInicial
    && espacio.manejadores.pagehide === (listeners.pagehide || [])[0],
  esperaMisma: espacio.esperaApi === registroInicial
    && Boolean(registroInicial && registroInicial.activa === true),
  sinPendientes: (espacio.pendientes.pageshow || []).length === 0
    && (espacio.pendientes.pagehide || []).length === 0,
};
delete require.cache[ruta];
require(ruta);
const trasReevaluar = {
  eventoApi: (listeners["vie-restauracion-barras-lista"] || []).length,
  load: (listeners.load || []).length,
  domContentLoaded: (documentListeners.DOMContentLoaded || []).length,
  pageshow: (listeners.pageshow || []).length,
  pagehide: (listeners.pagehide || []).length,
  pageshowReutilizado: (listeners.pageshow || [])[0] === espacio.manejadores.pageshow,
  pagehideReutilizado: (listeners.pagehide || [])[0] === espacio.manejadores.pagehide,
};
process.stdout.write(JSON.stringify({
  trasRetornoConFallo, trasRecuperar, trasReevaluar,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasRetornoConFallo": {
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "pagehide": 1,
            "esperaConservada": True,
            "pageshowConservado": True,
            "pagehideConservado": True,
            "pendientePageshow": True,
        },
        "trasRecuperar": {
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "pagehide": 1,
            "pageshowNuevo": True,
            "pagehideNuevo": True,
            "esperaMisma": True,
            "sinPendientes": True,
        },
        "trasReevaluar": {
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "pagehide": 1,
            "pageshowReutilizado": True,
            "pagehideReutilizado": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_reintenta_en_camara_tras_carga_tardia():
    script = r"""
const listeners = {};
const documentListeners = {};
const llamadas = [];
const estado = { forzado: false };

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    checked: false,
    _listeners: {},
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener(tipo, fn) {
      (this._listeners[tipo] = this._listeners[tipo] || []).push(fn);
    },
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function apiCompleta(registro, estadoActual, ventana) {
  return {
    RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
    rutaEsDeveloper(ruta) { return this.RUTAS_DEVELOPER.includes(ruta); },
    restauracionForzadaActiva() { return estadoActual.forzado; },
    forzarRestauracionIa(activo) {
      registro.push(activo);
      estadoActual.forzado = Boolean(activo)
        && this.rutaEsDeveloper(ventana.location.pathname);
      return estadoActual.forzado;
    },
  };
}

function conteo(tipo) {
  return (listeners[tipo] || []).length;
}

function conteoDoc(tipo) {
  return (documentListeners[tipo] || []).length;
}

const ruta = require.resolve("./app/static/js/modo_developer.js");
const documento = crearDocumento();
const ventana = crearVentana();
global.document = documento;
global.window = ventana;
global.localStorage = { getItem() { return null; }, setItem() {} };
try {
  Object.defineProperty(global, "navigator", {
    configurable: true,
    value: {
      mediaDevices: {
        getUserMedia() { return new Promise(() => {}); },
      },
    },
  });
} catch (err) {
  global.navigator.mediaDevices = {
    getUserMedia() { return new Promise(() => {}); },
  };
}
delete require.cache[ruta];
require(ruta);
const antesDeCamara = {
  llamadas: llamadas.length,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
};
for (const fn of (listeners.load || []).slice()) fn({ type: "load" });
for (const fn of (documentListeners.DOMContentLoaded || []).slice()) fn({ type: "DOMContentLoaded" });
const trasLoadSinApi = {
  llamadas: llamadas.length,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
};
documento.getElementById("developer-consentimiento").checked = true;
ventana.EscaneoBarras = { crearLector() { return {}; } };
ventana.RestauracionBarras = apiCompleta(llamadas, estado, ventana);
const botonIniciar = documento.getElementById("developer-camara-iniciar");
const oyentesClick = botonIniciar._listeners.click || [];
if (oyentesClick.length) oyentesClick[0]();
const trasClickCamara = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
};
process.stdout.write(JSON.stringify({
  antesDeCamara, trasLoadSinApi, trasClickCamara,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "antesDeCamara": {
            "llamadas": 0,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
        },
        "trasLoadSinApi": {
            "llamadas": 0,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
        },
        "trasClickCamara": {
            "llamadas": 1,
            "forzado": True,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 1,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_espera_api_reevaluacion_no_duplica():
    script = r"""
const listeners = {};
const documentListeners = {};
const llamadas = [];
const estado = { forzado: false };

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function apiCompleta() {
  return {
    RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
    rutaEsDeveloper(ruta) { return this.RUTAS_DEVELOPER.includes(ruta); },
    restauracionForzadaActiva() { return estado.forzado; },
    forzarRestauracionIa(activo) {
      llamadas.push(activo);
      estado.forzado = Boolean(activo);
      return estado.forzado;
    },
  };
}

function conteo(tipo) {
  return (listeners[tipo] || []).length;
}

function conteoDoc(tipo) {
  return (documentListeners[tipo] || []).length;
}

function disparar(tipo) {
  for (const fn of (listeners[tipo] || []).slice()) fn({ type: tipo });
}

const ruta = require.resolve("./app/static/js/modo_developer.js");

function foto(ventana) {
  return {
    eventoApi: conteo("vie-restauracion-barras-lista"),
    load: conteo("load"),
    domContentLoaded: conteoDoc("DOMContentLoaded"),
    pageshow: conteo("pageshow"),
    pagehide: conteo("pagehide"),
    registroActivo: Boolean(
      ventana.__vieModoDeveloper
      && ventana.__vieModoDeveloper.esperaApi
      && ventana.__vieModoDeveloper.esperaApi.activa === true
    ),
  };
}

global.document = crearDocumento();
const ventana = crearVentana();
global.window = ventana;
delete require.cache[ruta];
require(ruta);
const espacioVentana = ventana.__vieModoDeveloper;
const registro1 = espacioVentana.esperaApi;
const trasPrimera = foto(ventana);
delete require.cache[ruta];
require(ruta);
const registro2 = espacioVentana.esperaApi;
const trasSegunda = Object.assign(foto(ventana), {
  mismoRegistro: registro1 === registro2,
  registroUnico: Boolean(registro1 && typeof registro1 === "object"),
});
ventana.RestauracionBarras = apiCompleta();
disparar("vie-restauracion-barras-lista");
const trasApiTardia = Object.assign(foto(ventana), {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  propietarioEliminado: !Object.prototype.hasOwnProperty.call(
    espacioVentana, "esperaApi"
  ),
});
delete ventana.RestauracionBarras;
delete require.cache[ruta];
require(ruta);
const trasReevaluarSinApi = Object.assign(foto(ventana), {
  llamadas: llamadas.length,
  registroReinstalado: Boolean(
    espacioVentana.esperaApi
    && espacioVentana.esperaApi.activa === true
    && espacioVentana.esperaApi !== registro1
  ),
});
// Con la espera ya instalada y API cargada (fallo transitorio en la primera
// invocación), la reevaluación vuelve a intentar el forzado y retira la espera.
estado.forzado = false;
let intentosForzado = 0;
ventana.RestauracionBarras = {
  RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
  rutaEsDeveloper(ruta) { return this.RUTAS_DEVELOPER.includes(ruta); },
  restauracionForzadaActiva() { return estado.forzado; },
  forzarRestauracionIa(activo) {
    llamadas.push(activo);
    intentosForzado += 1;
    if (intentosForzado === 1) return false;
    estado.forzado = Boolean(activo);
    return estado.forzado;
  },
};
delete require.cache[ruta];
require(ruta);
const trasReevaluarConApi = Object.assign(foto(ventana), {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  reintento: intentosForzado,
  propietarioEliminado: !Object.prototype.hasOwnProperty.call(
    espacioVentana, "esperaApi"
  ),
});
process.stdout.write(JSON.stringify({
  trasPrimera, trasSegunda, trasApiTardia, trasReevaluarSinApi,
  trasReevaluarConApi,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasPrimera": {
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": True,
        },
        "trasSegunda": {
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": True,
            "mismoRegistro": True,
            "registroUnico": True,
        },
        "trasApiTardia": {
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": False,
            "llamadas": 1,
            "forzado": True,
            "propietarioEliminado": True,
        },
        "trasReevaluarSinApi": {
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": True,
            "llamadas": 1,
            "registroReinstalado": True,
        },
        "trasReevaluarConApi": {
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": False,
            "llamadas": 3,
            "forzado": True,
            "reintento": 2,
            "propietarioEliminado": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_espera_api_conserva_registro_si_falla_retiro():
    script = r"""
const listeners = {};
const documentListeners = {};
const llamadas = [];
const estado = { forzado: false };

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function conteo(tipo) {
  return (listeners[tipo] || []).length;
}

function conteoDoc(tipo) {
  return (documentListeners[tipo] || []).length;
}

function disparar(tipo) {
  for (const fn of (listeners[tipo] || []).slice()) fn({ type: tipo });
}

function reiniciarEventos() {
  for (const tipo of Object.keys(listeners)) delete listeners[tipo];
  for (const tipo of Object.keys(documentListeners)) delete documentListeners[tipo];
}

const ruta = require.resolve("./app/static/js/modo_developer.js");

// Fallo al retirar listeners: conserva registro y permite reintentar limpieza.
global.document = crearDocumento();
const documento1 = global.document;
const ventana1 = crearVentana();
global.window = ventana1;
delete require.cache[ruta];
require(ruta);
const espacio1 = ventana1.__vieModoDeveloper;
const registro1 = espacio1.esperaApi;
ventana1.location.pathname = "/guarda";
const quitarVentana = ventana1.removeEventListener;
const quitarDocumento = documento1.removeEventListener;
ventana1.removeEventListener = function () { throw new Error("remove ventana bloqueado"); };
documento1.removeEventListener = function () { throw new Error("remove documento bloqueado"); };
disparar("vie-restauracion-barras-lista");
const trasFalloRemover = {
  propietarioPresente: Object.prototype.hasOwnProperty.call(
    espacio1, "esperaApi"
  ),
  registroConservado: espacio1.esperaApi === registro1,
  noEsNull: espacio1.esperaApi !== null,
  activo: Boolean(registro1 && registro1.activa === true),
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
};
ventana1.removeEventListener = quitarVentana;
documento1.removeEventListener = quitarDocumento;
disparar("vie-restauracion-barras-lista");
const trasReintentarRemover = {
  propietarioEliminado: !Object.prototype.hasOwnProperty.call(
    espacio1, "esperaApi"
  ),
  inactivo: Boolean(registro1 && registro1.activa === false),
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
};

// Fallo al borrar la propiedad del namespace: no la sobrescribe con null.
reiniciarEventos();
llamadas.length = 0;
estado.forzado = false;
global.document = crearDocumento();
const ventana2 = crearVentana();
global.window = ventana2;
delete require.cache[ruta];
require(ruta);
const espacio2 = ventana2.__vieModoDeveloper;
const registro2 = espacio2.esperaApi;
Object.defineProperty(espacio2, "esperaApi", {
  configurable: false,
  enumerable: true,
  writable: true,
  value: registro2,
});
ventana2.location.pathname = "/guarda";
disparar("vie-restauracion-barras-lista");
const trasFalloDelete = {
  propietarioPresente: Object.prototype.hasOwnProperty.call(
    espacio2, "esperaApi"
  ),
  noEsNull: espacio2.esperaApi !== null,
  registroConservado: espacio2.esperaApi === registro2,
  inactivo: Boolean(registro2 && registro2.activa === false),
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
};
ventana2.location.pathname = "/developer";
delete require.cache[ruta];
require(ruta);
const registro3 = espacio2.esperaApi;
const trasReinstalar = {
  registroNuevoActivo: Boolean(
    registro3 && registro3 !== registro2 && registro3.activa === true
  ),
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
  pagehide: conteo("pagehide"),
};
process.stdout.write(JSON.stringify({
  trasFalloRemover, trasReintentarRemover, trasFalloDelete, trasReinstalar,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasFalloRemover": {
            "propietarioPresente": True,
            "registroConservado": True,
            "noEsNull": True,
            "activo": True,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
        },
        "trasReintentarRemover": {
            "propietarioEliminado": True,
            "inactivo": True,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
        },
        "trasFalloDelete": {
            "propietarioPresente": True,
            "noEsNull": True,
            "registroConservado": True,
            "inactivo": True,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
        },
        "trasReinstalar": {
            "registroNuevoActivo": True,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "pagehide": 1,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_espera_api_falla_alta_no_bloquea():
    script = r"""
const ruta = require.resolve("./app/static/js/modo_developer.js");

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
    replaceChildren() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

let listeners = {};
let documentListeners = {};

function crearVentana(fallarTipo) {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) {
      if (fallarTipo && fallarTipo.tipo === tipo) {
        throw new Error("add bloqueado");
      }
      (listeners[tipo] = listeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function reiniciar() {
  listeners = {};
  documentListeners = {};
  global.document = crearDocumento();
}

function conteo(tipo) {
  return (listeners[tipo] || []).length;
}

function conteoDoc(tipo) {
  return (documentListeners[tipo] || []).length;
}

// Alta fallida del primer listener: aborta sin registro activo ni bloqueo.
reiniciar();
const falloPrimero = { tipo: "vie-restauracion-barras-lista" };
global.window = crearVentana(falloPrimero);
delete require.cache[ruta];
require(ruta);
const ventana1 = global.window;
const trasFallaPrimerListener = {
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  propietarioEspera: Boolean(
    ventana1.__vieModoDeveloper
    && Object.prototype.hasOwnProperty.call(
      ventana1.__vieModoDeveloper, "esperaApi"
    )
  ),
  pageshow: conteo("pageshow"),
};
falloPrimero.tipo = null;
delete require.cache[ruta];
require(ruta);
const registro1 = ventana1.__vieModoDeveloper.esperaApi;
const trasReintentoPrimerListener = {
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  registroNuevoActivo: Boolean(
    registro1 && registro1.activa === true
  ),
};

// Alta fallida del segundo listener: retira el primero ya instalado.
reiniciar();
const falloSegundo = { tipo: "load" };
global.window = crearVentana(falloSegundo);
delete require.cache[ruta];
require(ruta);
const ventana2 = global.window;
const trasFallaSegundoListener = {
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  propietarioEspera: Boolean(
    ventana2.__vieModoDeveloper
    && Object.prototype.hasOwnProperty.call(
      ventana2.__vieModoDeveloper, "esperaApi"
    )
  ),
};

// Fallo al borrar la propiedad del namespace al abortar: queda registro
// inactivo, sin bloquear la reinstalación posterior.
reiniciar();
const falloDelete = { tipo: "vie-restauracion-barras-lista" };
const ventana3 = crearVentana(falloDelete);
const espacio3 = {
  manejadores: null,
  pendientes: null,
  esperaApi: undefined,
};
Object.defineProperty(espacio3, "esperaApi", {
  configurable: false,
  enumerable: true,
  writable: true,
  value: undefined,
});
Object.defineProperty(ventana3, "__vieModoDeveloper", {
  configurable: false,
  enumerable: true,
  writable: false,
  value: espacio3,
});
global.window = ventana3;
delete require.cache[ruta];
require(ruta);
const registroFallido3 = espacio3.esperaApi;
const trasFallaDelete = {
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  propietarioEspera: Object.prototype.hasOwnProperty.call(
    espacio3, "esperaApi"
  ),
  registroInactivo: Boolean(
    registroFallido3 && registroFallido3.activa === false
  ),
  noEsNull: registroFallido3 !== null,
};
falloDelete.tipo = null;
delete require.cache[ruta];
require(ruta);
const registroNuevo3 = espacio3.esperaApi;
const trasReinstalarTrasDelete = {
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  registroNuevoActivo: Boolean(
    registroNuevo3
    && registroNuevo3 !== registroFallido3
    && registroNuevo3.activa === true
  ),
};

process.stdout.write(JSON.stringify({
  trasFallaPrimerListener,
  trasReintentoPrimerListener,
  trasFallaSegundoListener,
  trasFallaDelete,
  trasReinstalarTrasDelete,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasFallaPrimerListener": {
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "propietarioEspera": False,
            "pageshow": 1,
        },
        "trasReintentoPrimerListener": {
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "registroNuevoActivo": True,
        },
        "trasFallaSegundoListener": {
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "propietarioEspera": False,
        },
        "trasFallaDelete": {
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "propietarioEspera": True,
            "registroInactivo": True,
            "noEsNull": True,
        },
        "trasReinstalarTrasDelete": {
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "registroNuevoActivo": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_api_presente_que_lanza_no_reintenta_espera():
    script = r"""
const ruta = require.resolve("./app/static/js/modo_developer.js");
let listeners = {};
let documentListeners = {};
let llamadas = 0;
let estadoForzado = false;
const advertencias = [];
console.warn = (...args) => advertencias.push(args.length);
function tieneEspera(ventana) {
  return Boolean(
    ventana.__vieModoDeveloper && ventana.__vieModoDeveloper.esperaApi
  );
}

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
    replaceChildren() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) {
      (listeners[tipo] = listeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function apiRota() {
  return {
    restauracionForzadaActiva() { return false; },
    forzarRestauracionIa() {
      llamadas += 1;
      throw new Error("forzar roto");
    },
  };
}

function apiBuena() {
  return {
    restauracionForzadaActiva() { return estadoForzado; },
    forzarRestauracionIa(activo) {
      llamadas += 1;
      estadoForzado = Boolean(activo);
      return estadoForzado;
    },
  };
}

function reiniciar() {
  listeners = {};
  documentListeners = {};
  llamadas = 0;
  estadoForzado = false;
  global.document = crearDocumento();
  global.window = crearVentana();
}

function conteo(tipo) {
  return (listeners[tipo] || []).length;
}

function conteoDoc(tipo) {
  return (documentListeners[tipo] || []).length;
}

function disparar(tipo, evento) {
  for (const fn of (listeners[tipo] || []).slice()) fn(evento || { type: tipo });
}

function dispararDoc(tipo) {
  for (const fn of (documentListeners[tipo] || []).slice()) fn({ type: tipo });
}

// API presente que lanza al iniciar: no deja espera ni bucle por eventos.
reiniciar();
const ventana1 = global.window;
ventana1.RestauracionBarras = apiRota();
delete require.cache[ruta];
require(ruta);
const trasInicialRota = {
  llamadas,
  waitProp: tieneEspera(ventana1),
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
  pagehide: conteo("pagehide"),
};
disparar("load");
dispararDoc("DOMContentLoaded");
disparar("vie-restauracion-barras-lista");
const trasEventosSinEspera = {
  llamadas,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
};
disparar("pageshow", { type: "pageshow", persisted: true });
const trasPageshowRoto = {
  llamadas,
  waitProp: tieneEspera(ventana1),
  pageshow: conteo("pageshow"),
};

// Espera activa y luego API rota: el evento limpia la espera y no la reinstala.
reiniciar();
const ventana2 = global.window;
delete require.cache[ruta];
require(ruta);
const esperaInicial = {
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  activa: Boolean(
    ventana2.__vieModoDeveloper
    && ventana2.__vieModoDeveloper.esperaApi
    && ventana2.__vieModoDeveloper.esperaApi.activa === true
  ),
};
ventana2.RestauracionBarras = apiRota();
disparar("vie-restauracion-barras-lista");
const trasEventoConApiRota = {
  llamadas,
  waitProp: tieneEspera(ventana2),
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
};
disparar("load");
dispararDoc("DOMContentLoaded");
disparar("vie-restauracion-barras-lista");
const trasRepetirEventos = {
  llamadas,
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
};
disparar("pageshow", { type: "pageshow", persisted: true });
const trasPageshowConApiRota = {
  llamadas,
  waitProp: tieneEspera(ventana2),
};
ventana2.RestauracionBarras = apiBuena();
disparar("pageshow", { type: "pageshow", persisted: true });
const trasApiReparada = {
  llamadas,
  forzado: estadoForzado,
  waitProp: tieneEspera(ventana2),
  advertencias: advertencias.length,
};
process.stdout.write(JSON.stringify({
  trasInicialRota,
  trasEventosSinEspera,
  trasPageshowRoto,
  esperaInicial,
  trasEventoConApiRota,
  trasRepetirEventos,
  trasPageshowConApiRota,
  trasApiReparada,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasInicialRota": {
            "llamadas": 1,
            "waitProp": False,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 1,
            "pagehide": 1,
        },
        "trasEventosSinEspera": {
            "llamadas": 1,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
        },
        "trasPageshowRoto": {
            "llamadas": 2,
            "waitProp": False,
            "pageshow": 1,
        },
        "esperaInicial": {
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "activa": True,
        },
        "trasEventoConApiRota": {
            "llamadas": 1,
            "waitProp": False,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 1,
        },
        "trasRepetirEventos": {
            "llamadas": 1,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
        },
        "trasPageshowConApiRota": {
            "llamadas": 2,
            "waitProp": False,
        },
        "trasApiReparada": {
            "llamadas": 3,
            "forzado": True,
            "waitProp": False,
            "advertencias": 4,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_pagehide_limpia_espera_y_pageshow_reinstala():
    script = r"""
const listeners = {};
const documentListeners = {};
const llamadas = [];
const estado = { forzado: false };

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function apiCompleta() {
  return {
    RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
    rutaEsDeveloper(ruta) { return this.RUTAS_DEVELOPER.includes(ruta); },
    restauracionForzadaActiva() { return estado.forzado; },
    forzarRestauracionIa(activo) {
      llamadas.push(activo);
      estado.forzado = Boolean(activo);
      return estado.forzado;
    },
  };
}

function conteo(tipo) {
  return (listeners[tipo] || []).length;
}

function conteoDoc(tipo) {
  return (documentListeners[tipo] || []).length;
}

function disparar(tipo) {
  for (const fn of (listeners[tipo] || []).slice()) fn({ type: tipo });
}

function reiniciarEventos() {
  for (const tipo of Object.keys(listeners)) delete listeners[tipo];
  for (const tipo of Object.keys(documentListeners)) delete documentListeners[tipo];
}

const ruta = require.resolve("./app/static/js/modo_developer.js");

function foto(ventana) {
  return {
    llamadas: llamadas.length,
    forzado: estado.forzado,
    eventoApi: conteo("vie-restauracion-barras-lista"),
    load: conteo("load"),
    domContentLoaded: conteoDoc("DOMContentLoaded"),
    pageshow: conteo("pageshow"),
    pagehide: conteo("pagehide"),
    registroActivo: Boolean(
      ventana.__vieModoDeveloper
      && ventana.__vieModoDeveloper.esperaApi
      && ventana.__vieModoDeveloper.esperaApi.activa === true
    ),
    propietarioPresente: Boolean(
      ventana.__vieModoDeveloper
      && Object.prototype.hasOwnProperty.call(
        ventana.__vieModoDeveloper, "esperaApi"
      )
    ),
  };
}

// pagehide retira la espera pendiente; pageshow persistido la reinstala.
const documento1 = crearDocumento();
const previa1 = documento1.getElementById("developer-previa");
previa1.pause = function () {};
previa1.removeAttribute = function () {};
previa1.load = function () {};
global.document = documento1;
const ventana1 = crearVentana();
global.window = ventana1;
delete require.cache[ruta];
require(ruta);
const inicial = foto(ventana1);
disparar("pagehide");
const trasPagehide = foto(ventana1);
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
const trasPageshowSinApi = foto(ventana1);
ventana1.RestauracionBarras = apiCompleta();
disparar("vie-restauracion-barras-lista");
const trasApiTardia = foto(ventana1);

// Carga tardía antes de pagehide sigue funcionando; pagehide posterior no repite.
reiniciarEventos();
llamadas.length = 0;
estado.forzado = false;
const documento2 = crearDocumento();
const previa2 = documento2.getElementById("developer-previa");
previa2.pause = function () {};
previa2.removeAttribute = function () {};
previa2.load = function () {};
global.document = documento2;
const ventana2 = crearVentana();
global.window = ventana2;
delete require.cache[ruta];
require(ruta);
const antesCargaTardia = foto(ventana2);
ventana2.RestauracionBarras = apiCompleta();
disparar("vie-restauracion-barras-lista");
const trasCargaTardia = foto(ventana2);
disparar("pagehide");
const trasPagehideFinal = foto(ventana2);
process.stdout.write(JSON.stringify({
  inicial, trasPagehide, trasPageshowSinApi, trasApiTardia,
  antesCargaTardia, trasCargaTardia, trasPagehideFinal,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "inicial": {
            "llamadas": 0,
            "forzado": False,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": True,
            "propietarioPresente": True,
        },
        "trasPagehide": {
            "llamadas": 0,
            "forzado": False,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": False,
            "propietarioPresente": False,
        },
        "trasPageshowSinApi": {
            "llamadas": 0,
            "forzado": False,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": True,
            "propietarioPresente": True,
        },
        "trasApiTardia": {
            "llamadas": 1,
            "forzado": True,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": False,
            "propietarioPresente": False,
        },
        "antesCargaTardia": {
            "llamadas": 0,
            "forzado": False,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": True,
            "propietarioPresente": True,
        },
        "trasCargaTardia": {
            "llamadas": 1,
            "forzado": True,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": False,
            "propietarioPresente": False,
        },
        "trasPagehideFinal": {
            "llamadas": 1,
            "forzado": True,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": False,
            "propietarioPresente": False,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_reintenta_restauracion_al_resolver_camara():
    script = r"""
const ruta = require.resolve("./app/static/js/modo_developer.js");

function instalarNavigator(mediaDevices) {
  try {
    Object.defineProperty(global, "navigator", {
      configurable: true,
      value: { mediaDevices },
    });
  } catch (err) {
    global.navigator.mediaDevices = mediaDevices;
  }
}

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    checked: false,
    hidden: false,
    disabled: false,
    value: "",
    textContent: "",
    _listeners: {},
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    addEventListener(tipo, fn) {
      (this._listeners[tipo] = this._listeners[tipo] || []).push(fn);
    },
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
    replaceChildren() {},
    play() { return Promise.resolve(); },
    pause() {},
    load() {},
    removeAttribute() {},
  };
}

function crearEntorno() {
  const listeners = {};
  const documentListeners = {};
  const llamadas = [];
  const estado = { forzado: false };
  const escrituras = [];
  const ordenPlay = [];
  const elementos = new Map();
  const documento = {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
  const ventana = {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
    EscaneoBarras: {
      crearLector() {
        return {
          detectar() { return Promise.resolve(null); },
          liberar() {},
        };
      },
    },
  };
  const video = documento.getElementById("developer-video");
  video.play = function () {
    ordenPlay.push({ llamadas: llamadas.length, forzado: estado.forzado });
    return Promise.resolve();
  };
  let resolverCamara = null;
  const mediaDevices = {
    getUserMedia() {
      return new Promise((resolve) => { resolverCamara = resolve; });
    },
  };
  const api = {
    RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
    rutaEsDeveloper(ruta) { return this.RUTAS_DEVELOPER.includes(ruta); },
    restauracionForzadaActiva() { return estado.forzado; },
    forzarRestauracionIa(activo) {
      llamadas.push(activo);
      estado.forzado = Boolean(activo);
      return estado.forzado;
    },
  };
  return {
    listeners, documentListeners, llamadas, estado, escrituras, ordenPlay,
    documento, ventana, mediaDevices, api,
    resolver(stream) { resolverCamara(stream); },
  };
}

function conteo(entorno, tipo) {
  return (entorno.listeners[tipo] || []).length;
}

function conteoDoc(entorno, tipo) {
  return (entorno.documentListeners[tipo] || []).length;
}

function disparar(entorno, tipo) {
  for (const fn of (entorno.listeners[tipo] || []).slice()) fn({ type: tipo });
}

function prepararEscenario() {
  const entorno = crearEntorno();
  global.document = entorno.documento;
  global.window = entorno.ventana;
  global.localStorage = {
    getItem() { return null; },
    setItem(clave, valor) { entorno.escrituras.push([clave, String(valor)]); },
    removeItem(clave) { entorno.escrituras.push([clave, null]); },
  };
  instalarNavigator(entorno.mediaDevices);
  delete require.cache[ruta];
  require(ruta);
  entorno.documento.getElementById("developer-consentimiento").checked = true;
  entorno.botonIniciar = entorno.documento.getElementById("developer-camara-iniciar");
  return entorno;
}

function iniciar(entorno) {
  const oyentes = entorno.botonIniciar._listeners.click || [];
  oyentes[0]();
}

function foto(entorno) {
  return {
    llamadas: entorno.llamadas.length,
    forzado: entorno.estado.forzado,
    eventoApi: conteo(entorno, "vie-restauracion-barras-lista"),
    load: conteo(entorno, "load"),
    domContentLoaded: conteoDoc(entorno, "DOMContentLoaded"),
    pageshow: conteo(entorno, "pageshow"),
    pagehide: conteo(entorno, "pagehide"),
    escrituras: entorno.escrituras.length,
    ordenPlay: entorno.ordenPlay.slice(),
    propietarioPresente: Boolean(
      entorno.ventana.__vieModoDeveloper
      && Object.prototype.hasOwnProperty.call(
        entorno.ventana.__vieModoDeveloper, "esperaApi"
      )
    ),
  };
}

const stream = { getTracks() { return []; }, getVideoTracks() { return []; } };

async function ejecutar(modo) {
  const entorno = prepararEscenario();
  if (modo === "sinEsperaPrevia") disparar(entorno, "pagehide");
  iniciar(entorno);
  if (modo === "sinEvento") {
    entorno.ventana.RestauracionBarras = entorno.api;
  } else if (modo === "conEvento") {
    entorno.ventana.RestauracionBarras = entorno.api;
    disparar(entorno, "vie-restauracion-barras-lista");
  }
  entorno.resolver(stream);
  await new Promise((resolve) => setImmediate(resolve));
  const trasResolver = foto(entorno);
  if (modo === "sinApiAlResolver" || modo === "sinEsperaPrevia") {
    entorno.ventana.RestauracionBarras = entorno.api;
    disparar(entorno, "vie-restauracion-barras-lista");
  }
  const trasApiTardia = foto(entorno);
  disparar(entorno, "pagehide");
  return { trasResolver, trasApiTardia };
}

(async () => {
  const resultados = {
    sinEvento: await ejecutar("sinEvento"),
    conEvento: await ejecutar("conEvento"),
    sinApiAlResolver: await ejecutar("sinApiAlResolver"),
    sinEsperaPrevia: await ejecutar("sinEsperaPrevia"),
  };
  process.stdout.write(JSON.stringify(resultados));
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "sinEvento": {
            "trasResolver": {
                "llamadas": 1,
                "forzado": True,
                "eventoApi": 0,
                "load": 0,
                "domContentLoaded": 0,
                "pageshow": 1,
                "pagehide": 1,
                "escrituras": 0,
                "ordenPlay": [{"llamadas": 1, "forzado": True}],
                "propietarioPresente": False,
            },
            "trasApiTardia": {
                "llamadas": 1,
                "forzado": True,
                "eventoApi": 0,
                "load": 0,
                "domContentLoaded": 0,
                "pageshow": 1,
                "pagehide": 1,
                "escrituras": 0,
                "ordenPlay": [{"llamadas": 1, "forzado": True}],
                "propietarioPresente": False,
            },
        },
        "conEvento": {
            "trasResolver": {
                "llamadas": 1,
                "forzado": True,
                "eventoApi": 0,
                "load": 0,
                "domContentLoaded": 0,
                "pageshow": 1,
                "pagehide": 1,
                "escrituras": 0,
                "ordenPlay": [{"llamadas": 1, "forzado": True}],
                "propietarioPresente": False,
            },
            "trasApiTardia": {
                "llamadas": 1,
                "forzado": True,
                "eventoApi": 0,
                "load": 0,
                "domContentLoaded": 0,
                "pageshow": 1,
                "pagehide": 1,
                "escrituras": 0,
                "ordenPlay": [{"llamadas": 1, "forzado": True}],
                "propietarioPresente": False,
            },
        },
        "sinApiAlResolver": {
            "trasResolver": {
                "llamadas": 0,
                "forzado": False,
                "eventoApi": 1,
                "load": 1,
                "domContentLoaded": 1,
                "pageshow": 1,
                "pagehide": 1,
                "escrituras": 0,
                "ordenPlay": [{"llamadas": 0, "forzado": False}],
                "propietarioPresente": True,
            },
            "trasApiTardia": {
                "llamadas": 1,
                "forzado": True,
                "eventoApi": 0,
                "load": 0,
                "domContentLoaded": 0,
                "pageshow": 1,
                "pagehide": 1,
                "escrituras": 0,
                "ordenPlay": [{"llamadas": 0, "forzado": False}],
                "propietarioPresente": False,
            },
        },
        "sinEsperaPrevia": {
            "trasResolver": {
                "llamadas": 0,
                "forzado": False,
                "eventoApi": 1,
                "load": 0,
                "domContentLoaded": 0,
                "pageshow": 1,
                "pagehide": 1,
                "escrituras": 0,
                "ordenPlay": [{"llamadas": 0, "forzado": False}],
                "propietarioPresente": True,
            },
            "trasApiTardia": {
                "llamadas": 1,
                "forzado": True,
                "eventoApi": 0,
                "load": 0,
                "domContentLoaded": 0,
                "pageshow": 1,
                "pagehide": 1,
                "escrituras": 0,
                "ordenPlay": [{"llamadas": 0, "forzado": False}],
                "propietarioPresente": False,
            },
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_camara_api_presente_forzado_falso_no_reinstala():
    script = r"""
const listeners = {};
const documentListeners = {};
const llamadas = [];

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    checked: false,
    hidden: false,
    disabled: false,
    value: "",
    textContent: "",
    _listeners: {},
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    addEventListener(tipo, fn) {
      (this._listeners[tipo] = this._listeners[tipo] || []).push(fn);
    },
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
    replaceChildren() {},
    play() { return Promise.resolve(); },
    pause() {},
    load() {},
    removeAttribute() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function instalarNavigator(mediaDevices) {
  try {
    Object.defineProperty(global, "navigator", {
      configurable: true,
      value: { mediaDevices },
    });
  } catch (err) {
    global.navigator.mediaDevices = mediaDevices;
  }
}

const documento = crearDocumento();
let resolverCamara = null;
const api = {
  RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
  rutaEsDeveloper(ruta) { return this.RUTAS_DEVELOPER.includes(ruta); },
  restauracionForzadaActiva() { return false; },
  forzarRestauracionIa(activo) {
    llamadas.push(activo);
    return false;
  },
};
const ventana = {
  location: { pathname: "/developer" },
  addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
  removeEventListener(tipo, fn) {
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
  EscaneoBarras: {
    crearLector() {
      return { detectar() { return Promise.resolve(null); }, liberar() {} };
    },
  },
  RestauracionBarras: api,
};
global.document = documento;
global.window = ventana;
global.localStorage = { getItem() { return null; }, setItem() {}, removeItem() {} };
instalarNavigator({
  getUserMedia() {
    return new Promise((resolve) => { resolverCamara = resolve; });
  },
});
const ruta = require.resolve("./app/static/js/modo_developer.js");
delete require.cache[ruta];
require(ruta);

function foto() {
  return {
    llamadas: llamadas.length,
    eventoApi: (listeners["vie-restauracion-barras-lista"] || []).length,
    load: (listeners.load || []).length,
    domContentLoaded: (documentListeners.DOMContentLoaded || []).length,
    pageshow: (listeners.pageshow || []).length,
    pagehide: (listeners.pagehide || []).length,
    registroActivo: Boolean(
      ventana.__vieModoDeveloper
      && ventana.__vieModoDeveloper.esperaApi
      && ventana.__vieModoDeveloper.esperaApi.activa === true
    ),
  };
}

(async () => {
  const inicial = foto();
  documento.getElementById("developer-consentimiento").checked = true;
  const botonIniciar = documento.getElementById("developer-camara-iniciar");
  const oyentes = botonIniciar._listeners.click || [];
  oyentes[0]();
  const trasClick = foto();
  resolverCamara({
    getTracks() { return []; },
    getVideoTracks() { return []; },
  });
  await new Promise((resolve) => setImmediate(resolve));
  const trasResolver = foto();
  for (const fn of (listeners.pagehide || []).slice()) fn({ type: "pagehide" });
  process.stdout.write(JSON.stringify({ inicial, trasClick, trasResolver }));
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "inicial": {
            "llamadas": 1,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": True,
        },
        "trasClick": {
            "llamadas": 2,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": True,
        },
        "trasResolver": {
            "llamadas": 3,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "pagehide": 1,
            "registroActivo": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_pagehide_resuelve_el_espacio_vigente():
    script = r"""
const listeners = {};
const store = new Map([["vie_restauracion_ia", "0"]]);
const escrituras = [];
let eventos = [];

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    Event: function Event(type) { this.type = type; },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
    dispatchEvent(evento) {
      eventos.push(evento && evento.type);
      return true;
    },
  };
}

global.Event = function Event(type) { this.type = type; };
global.window = crearVentana();
global.document = {};
global.localStorage = {
  getItem(clave) { return store.has(clave) ? store.get(clave) : null; },
  setItem(clave, valor) {
    escrituras.push([clave, String(valor)]);
    store.set(clave, String(valor));
  },
  removeItem(clave) {
    escrituras.push([clave, null]);
    store.delete(clave);
  },
};
const ruta = require.resolve("./app/static/js/restauracion_barras.js");
const primeraApi = require(ruta);
const espacioPrimero = global.window.__vieRestauracionBarras;
const pagehidePrimero = (listeners.pagehide || []).slice();
const pageshowPrimero = (listeners.pageshow || []).slice();
const trasPrimera = {
  pagehide: (listeners.pagehide || []).length,
  pageshow: (listeners.pageshow || []).length,
  referencias: Boolean(
    espacioPrimero
    && typeof espacioPrimero.manejadorPagehide === "function"
    && espacioPrimero.manejadorPagehide === pagehidePrimero[0]
    && typeof espacioPrimero.manejadorPageshow === "function"
    && espacioPrimero.manejadorPageshow === pageshowPrimero[0]
  ),
  eventos: eventos.slice(),
};
const forzadoPrimero = primeraApi.forzarRestauracionIa(true);

// Reevaluar con el mismo namespace reutiliza los manejadores sin duplicar.
delete require.cache[ruta];
const segundaApi = require(ruta);
const trasReevaluar = {
  mismoEspacio: global.window.__vieRestauracionBarras === espacioPrimero,
  pagehide: (listeners.pagehide || []).length,
  pageshow: (listeners.pageshow || []).length,
  pagehideReutilizado: (listeners.pagehide || []).length === 1
    && listeners.pagehide[0] === pagehidePrimero[0],
  pageshowReutilizado: (listeners.pageshow || []).length === 1
    && listeners.pageshow[0] === pageshowPrimero[0],
  forzada: segundaApi.restauracionForzadaActiva(),
  eventos: eventos.length,
};

// Reemplazar el namespace retira los listeners anteriores antes de agregar.
let asignacionesPagehide = 0;
const estadoSegundo = { _forzada: true };
Object.defineProperty(estadoSegundo, "restauracionForzada", {
  get() { return this._forzada; },
  set(valor) { this._forzada = valor; asignacionesPagehide += 1; },
});
const espacioSegundo = {
  estado: estadoSegundo,
  manejadorPagehide: null,
  manejadorPageshow: null,
};
global.window.__vieRestauracionBarras = espacioSegundo;
delete require.cache[ruta];
const terceraApi = require(ruta);
const pagehideTercero = (listeners.pagehide || []).slice();
const pageshowTercero = (listeners.pageshow || []).slice();
const trasReemplazarNamespace = {
  mismoEspacio: global.window.__vieRestauracionBarras === espacioSegundo,
  pagehide: (listeners.pagehide || []).length,
  pageshow: (listeners.pageshow || []).length,
  manejadorNuevo: pagehideTercero.length === 1
    && pagehideTercero[0] !== pagehidePrimero[0]
    && pageshowTercero.length === 1
    && pageshowTercero[0] !== pageshowPrimero[0]
    && espacioSegundo.manejadorPagehide === pagehideTercero[0]
    && espacioSegundo.manejadorPageshow === pageshowTercero[0],
  pagehidePrimeroRemovido: (listeners.pagehide || []).indexOf(pagehidePrimero[0]) < 0,
  pageshowPrimeroRemovido: (listeners.pageshow || []).indexOf(pageshowPrimero[0]) < 0,
  forzada: terceraApi.restauracionForzadaActiva(),
  forzadaPrimera: espacioPrimero.estado.restauracionForzada,
  eventos: eventos.length,
};
for (const fn of (listeners.pagehide || []).slice()) fn({ type: "pagehide" });
const trasPagehide = {
  asignaciones: asignacionesPagehide,
  flagSegundo: estadoSegundo.restauracionForzada,
  flagPrimero: espacioPrimero.estado.restauracionForzada,
  activaTercera: terceraApi.restauracionIaActiva(),
};

// Módulo sin window al evaluar; al aparecer window no instala listeners.
listeners.pagehide = [];
listeners.pageshow = [];
eventos = [];
delete require.cache[ruta];
global.window = undefined;
const apiSinVentana = require(ruta);
const espacioTercero = {
  estado: { restauracionForzada: false },
  manejadorPagehide: null,
  manejadorPageshow: null,
};
global.window = crearVentana();
global.window.__vieRestauracionBarras = espacioTercero;
const forzadoTercero = apiSinVentana.forzarRestauracionIa(true);
const activaTercera = apiSinVentana.restauracionIaActiva();
const trasAparecerVentana = {
  forzado: forzadoTercero,
  activa: activaTercera,
  flagTercero: espacioTercero.estado.restauracionForzada,
  pagehideInstalados: (listeners.pagehide || []).length,
  pageshowInstalados: (listeners.pageshow || []).length,
  eventos: eventos.length,
};
process.stdout.write(JSON.stringify({
  trasPrimera, forzadoPrimero, trasReevaluar,
  trasReemplazarNamespace, trasPagehide, trasAparecerVentana,
  escrituras,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasPrimera": {
            "pagehide": 1,
            "pageshow": 1,
            "referencias": True,
            "eventos": ["vie-restauracion-barras-lista"],
        },
        "forzadoPrimero": True,
        "trasReevaluar": {
            "mismoEspacio": True,
            "pagehide": 1,
            "pageshow": 1,
            "pagehideReutilizado": True,
            "pageshowReutilizado": True,
            "forzada": True,
            "eventos": 2,
        },
        "trasReemplazarNamespace": {
            "mismoEspacio": True,
            "pagehide": 1,
            "pageshow": 1,
            "manejadorNuevo": True,
            "pagehidePrimeroRemovido": True,
            "pageshowPrimeroRemovido": True,
            "forzada": True,
            "forzadaPrimera": True,
            "eventos": 3,
        },
        "trasPagehide": {
            "asignaciones": 1,
            "flagSegundo": False,
            "flagPrimero": True,
            "activaTercera": False,
        },
        "trasAparecerVentana": {
            "forzado": True,
            "activa": True,
            "flagTercero": True,
            "pagehideInstalados": 0,
            "pageshowInstalados": 0,
            "eventos": 0,
        },
        "escrituras": [],
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_rutas_developer_desde_atributo_del_body():
    script = r"""
const listeners = {};

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function crearBody(dataset, atributo) {
  return {
    dataset: dataset || {},
    getAttribute(nombre) {
      return nombre === "data-rutas-developer" && atributo !== undefined
        ? atributo
        : null;
    },
  };
}

global.document = {};
global.localStorage = {
  getItem() { return "0"; },
  setItem() {},
  removeItem() {},
};
const ruta = require.resolve("./app/static/js/restauracion_barras.js");

function evaluar(body) {
  for (const tipo of Object.keys(listeners)) delete listeners[tipo];
  global.window = crearVentana();
  global.document = body ? { body } : {};
  delete require.cache[ruta];
  const api = require(ruta);
  return {
    rutas: Array.from(api.RUTAS_DEVELOPER),
    congeladas: Object.isFrozen(api.RUTAS_DEVELOPER),
    developer: api.rutaEsDeveloper("/developer"),
    lab: api.rutaEsDeveloper("/lab"),
    labConBarra: api.rutaEsDeveloper("/lab/"),
    ruta: api.rutaEsDeveloper("/ruta"),
  };
}

const porDataset = evaluar(crearBody({ rutasDeveloper: "/lab /lab/" }, null));
const porAtributo = evaluar(crearBody({}, "/ruta /ruta/"));
const espaciosMultiples = evaluar(crearBody({ rutasDeveloper: "  /a   /b  " }, null));
const sinBody = evaluar(null);
const sinAtributo = evaluar(crearBody({}, ""));
const bodyVacio = evaluar(crearBody({}, null));

// Carga temprana sin body: la resolución es perezosa y cachea al aparecer.
for (const tipo of Object.keys(listeners)) delete listeners[tipo];
global.window = crearVentana();
global.document = {};
delete require.cache[ruta];
const apiTardia = require(ruta);
const antesDeBody = {
  rutas: Array.from(apiTardia.RUTAS_DEVELOPER),
  developer: apiTardia.rutaEsDeveloper("/developer"),
};
global.document = { body: crearBody({ rutasDeveloper: "/lab /lab/" }, null) };
const trasBody = {
  rutas: Array.from(apiTardia.RUTAS_DEVELOPER),
  lab: apiTardia.rutaEsDeveloper("/lab"),
  labConBarra: apiTardia.rutaEsDeveloper("/lab/"),
  developer: apiTardia.rutaEsDeveloper("/developer"),
};
global.document.body = crearBody({ rutasDeveloper: "/otra" }, null);
const trasCambiarBody = {
  rutas: Array.from(apiTardia.RUTAS_DEVELOPER),
  lab: apiTardia.rutaEsDeveloper("/lab"),
  otra: apiTardia.rutaEsDeveloper("/otra"),
};

// Normalización de barras/duplicados/query y uso de location con query.
for (const tipo of Object.keys(listeners)) delete listeners[tipo];
global.window = crearVentana();
global.document = {
  body: crearBody({ rutasDeveloper: "/developer /developer/" }, null),
};
delete require.cache[ruta];
const apiNorm = require(ruta);
const locationOriginal = global.window.location;
global.window.location = {
  pathname: "/developer/",
  search: "?x=1",
  hash: "#y",
};
const forzadoConQuery = apiNorm.forzarRestauracionIa(true);
global.window.location = locationOriginal;
const normalizacion = {
  developer: apiNorm.rutaEsDeveloper("/developer"),
  conBarra: apiNorm.rutaEsDeveloper("/developer/"),
  dobles: apiNorm.rutaEsDeveloper("/developer//"),
  extraSlash: apiNorm.rutaEsDeveloper("//developer"),
  query: apiNorm.rutaEsDeveloper("/developer?x=1#y"),
  queryLocation: Boolean(forzadoConQuery && apiNorm.restauracionForzadaActiva()),
};
const contratoApi = {
  evento: apiNorm.EVENTO_API_RESTAURACION_LISTA,
  fallback: Array.from(apiNorm.rutasDeveloperFallback()),
  fallbackCongelado: Object.isFrozen(apiNorm.rutasDeveloperFallback()),
};
process.stdout.write(JSON.stringify({
  porDataset, porAtributo, espaciosMultiples, sinBody, sinAtributo, bodyVacio,
  antesDeBody, trasBody, trasCambiarBody, normalizacion, contratoApi,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "porDataset": {
            "rutas": ["/lab", "/lab/"],
            "congeladas": True,
            "developer": False,
            "lab": True,
            "labConBarra": True,
            "ruta": False,
        },
        "porAtributo": {
            "rutas": ["/ruta", "/ruta/"],
            "congeladas": True,
            "developer": False,
            "lab": False,
            "labConBarra": False,
            "ruta": True,
        },
        "espaciosMultiples": {
            "rutas": ["/a", "/b"],
            "congeladas": True,
            "developer": False,
            "lab": False,
            "labConBarra": False,
            "ruta": False,
        },
        "sinBody": {
            "rutas": ["/developer", "/developer/"],
            "congeladas": True,
            "developer": True,
            "lab": False,
            "labConBarra": False,
            "ruta": False,
        },
        "sinAtributo": {
            "rutas": ["/developer", "/developer/"],
            "congeladas": True,
            "developer": True,
            "lab": False,
            "labConBarra": False,
            "ruta": False,
        },
        "bodyVacio": {
            "rutas": ["/developer", "/developer/"],
            "congeladas": True,
            "developer": True,
            "lab": False,
            "labConBarra": False,
            "ruta": False,
        },
        "antesDeBody": {
            "rutas": ["/developer", "/developer/"],
            "developer": True,
        },
        "trasBody": {
            "rutas": ["/lab", "/lab/"],
            "lab": True,
            "labConBarra": True,
            "developer": False,
        },
        "trasCambiarBody": {
            "rutas": ["/otra"],
            "lab": False,
            "otra": True,
        },
        "normalizacion": {
            "developer": True,
            "conBarra": True,
            "dobles": True,
            "extraSlash": True,
            "query": True,
            "queryLocation": True,
        },
        "contratoApi": {
            "evento": "vie-restauracion-barras-lista",
            "fallback": ["/developer", "/developer/"],
            "fallbackCongelado": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_prefiere_api_y_lee_rutas_del_body():
    script = r"""
const listeners = {};
const llamadas = [];
let estadoForzado = false;

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento(body) {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    body,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener() {},
  };
}

function crearBody(dataset, atributo) {
  return {
    dataset: dataset || {},
    getAttribute(nombre) {
      return nombre === "data-rutas-developer" && atributo !== undefined
        ? atributo
        : null;
    },
  };
}

const ruta = require.resolve("./app/static/js/modo_developer.js");

function evaluar(pathname, body, rutasApi) {
  for (const tipo of Object.keys(listeners)) delete listeners[tipo];
  llamadas.length = 0;
  estadoForzado = false;
  global.document = crearDocumento(body);
  const ventana = {
    location: { pathname },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
  if (rutasApi !== undefined) {
    const api = {
      restauracionForzadaActiva() { return estadoForzado; },
      forzarRestauracionIa(activo) {
        llamadas.push(activo);
        estadoForzado = Boolean(activo);
        return estadoForzado;
      },
    };
    if (typeof rutasApi === "function") {
      api.rutaEsDeveloper = function(rutaActual) {
        return Boolean(rutasApi(rutaActual));
      };
    } else if (Array.isArray(rutasApi)) {
      api.RUTAS_DEVELOPER = Object.freeze(rutasApi.slice());
      api.rutaEsDeveloper = function(rutaActual) {
        return this.RUTAS_DEVELOPER.includes(rutaActual);
      };
    }
    ventana.RestauracionBarras = api;
  }
  global.window = ventana;
  delete require.cache[ruta];
  require(ruta);
  return {
    llamadas: llamadas.length,
    pageshow: (listeners.pageshow || []).length,
    eventoApi: (listeners["vie-restauracion-barras-lista"] || []).length,
    load: (listeners.load || []).length,
    forzado: estadoForzado,
  };
}

const escenarios = {
  domDatasetLab: evaluar("/lab", crearBody({ rutasDeveloper: "/lab /lab/" }, null), null),
  domDatasetNoDeveloper: evaluar("/developer", crearBody({ rutasDeveloper: "/lab /lab/" }, null), null),
  domAtributoRuta: evaluar("/ruta", crearBody({}, "/ruta /ruta/"), null),
  fallbackDeveloper: evaluar("/developer", crearBody({}, null), null),
  fallbackDeveloperSinApi: evaluar("/developer", null, undefined),
  apiPrioritariaDeveloper: evaluar(
    "/developer",
    crearBody({ rutasDeveloper: "/lab /lab/" }, null),
    ["/developer", "/developer/"]
  ),
  apiPrioritariaLab: evaluar(
    "/lab",
    crearBody({ rutasDeveloper: "/lab /lab/" }, null),
    ["/developer", "/developer/"]
  ),
  apiRechazaAunqueDomCoincida: evaluar(
    "/developer",
    crearBody({ rutasDeveloper: "/developer /developer/" }, null),
    ["/solo-developer"]
  ),
  fallbackDeveloperConBarra: evaluar(
    "/developer/",
    crearBody({}, null),
    null
  ),
  fallbackDeveloperQuery: evaluar(
    "/developer?x=1#y",
    crearBody({}, null),
    null
  ),
  domDeveloperConBarra: evaluar(
    "/developer/",
    crearBody({ rutasDeveloper: "/developer /developer/" }, null),
    null
  ),
  domDeveloperQuery: evaluar(
    "/developer?x=1#y",
    crearBody({ rutasDeveloper: "/developer" }, null),
    null
  ),
  apiDeveloperConBarra: evaluar(
    "/developer/",
    crearBody({ rutasDeveloper: "/lab" }, null),
    ["/developer", "/developer/"]
  ),
  apiDelegaQuery: evaluar(
    "/developer?x=1#y",
    crearBody({ rutasDeveloper: "/lab" }, null),
    function (rutaActual) { return rutaActual === "/developer?x=1#y"; }
  ),
};
process.stdout.write(JSON.stringify(escenarios));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "domDatasetLab": {
            "llamadas": 1,
            "pageshow": 1,
            "eventoApi": 0,
            "load": 0,
            "forzado": True,
        },
        "domDatasetNoDeveloper": {
            "llamadas": 0,
            "pageshow": 0,
            "eventoApi": 0,
            "load": 0,
            "forzado": False,
        },
        "domAtributoRuta": {
            "llamadas": 1,
            "pageshow": 1,
            "eventoApi": 0,
            "load": 0,
            "forzado": True,
        },
        "fallbackDeveloper": {
            "llamadas": 1,
            "pageshow": 1,
            "eventoApi": 0,
            "load": 0,
            "forzado": True,
        },
        "fallbackDeveloperSinApi": {
            "llamadas": 0,
            "pageshow": 1,
            "eventoApi": 1,
            "load": 1,
            "forzado": False,
        },
        "apiPrioritariaDeveloper": {
            "llamadas": 1,
            "pageshow": 1,
            "eventoApi": 0,
            "load": 0,
            "forzado": True,
        },
        "apiPrioritariaLab": {
            "llamadas": 0,
            "pageshow": 0,
            "eventoApi": 0,
            "load": 0,
            "forzado": False,
        },
        "apiRechazaAunqueDomCoincida": {
            "llamadas": 0,
            "pageshow": 0,
            "eventoApi": 0,
            "load": 0,
            "forzado": False,
        },
        "fallbackDeveloperConBarra": {
            "llamadas": 1,
            "pageshow": 1,
            "eventoApi": 0,
            "load": 0,
            "forzado": True,
        },
        "fallbackDeveloperQuery": {
            "llamadas": 1,
            "pageshow": 1,
            "eventoApi": 0,
            "load": 0,
            "forzado": True,
        },
        "domDeveloperConBarra": {
            "llamadas": 1,
            "pageshow": 1,
            "eventoApi": 0,
            "load": 0,
            "forzado": True,
        },
        "domDeveloperQuery": {
            "llamadas": 1,
            "pageshow": 1,
            "eventoApi": 0,
            "load": 0,
            "forzado": True,
        },
        "apiDeveloperConBarra": {
            "llamadas": 1,
            "pageshow": 1,
            "eventoApi": 0,
            "load": 0,
            "forzado": True,
        },
        "apiDelegaQuery": {
            "llamadas": 1,
            "pageshow": 1,
            "eventoApi": 0,
            "load": 0,
            "forzado": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_registra_manejadores_parciales_sin_duplicar():
    script = r"""
const listeners = {};
const intentos = { pagehide: 0, pageshow: 0, popstate: 0, hashchange: 0 };
let fallarPageshow = true;

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) {
      if (tipo in intentos) intentos[tipo] += 1;
      if (tipo === "pageshow" && fallarPageshow) {
        throw new Error("pageshow no disponible");
      }
      (listeners[tipo] = listeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

global.window = crearVentana();
global.window.__vieRestauracionBarras = {
  estado: { restauracionForzada: true },
  manejadorPagehide: null,
  manejadorPageshow: null,
};
global.document = {};
global.localStorage = {
  getItem() { return "0"; },
  setItem() {},
  removeItem() {},
};
const ruta = require.resolve("./app/static/js/restauracion_barras.js");

function estado(api) {
  const espacio = global.window.__vieRestauracionBarras;
  return {
    pagehide: (listeners.pagehide || []).length,
    pageshow: (listeners.pageshow || []).length,
    intentosPagehide: intentos.pagehide,
    intentosPageshow: intentos.pageshow,
    espacioPagehide: Boolean(
      espacio
      && typeof espacio.manejadorPagehide === "function"
      && espacio.manejadorPagehide === (listeners.pagehide || [])[0]
    ),
    espacioPageshow: Boolean(
      espacio
      && typeof espacio.manejadorPageshow === "function"
      && espacio.manejadorPageshow === (listeners.pageshow || [])[0]
    ),
    registroPagehide: Boolean(
      espacio && typeof espacio.manejadorPagehide === "function"
    ),
    registroPageshow: Boolean(
      espacio && typeof espacio.manejadorPageshow === "function"
    ),
    sinRegistroSymbol: Object.getOwnPropertySymbols(global.window).length === 0
      && !Object.prototype.hasOwnProperty.call(
        global.window, "__vieRestauracionBarrasManejadores"
      ),
    forzada: api.restauracionForzadaActiva(),
  };
}

const primeraApi = require(ruta);
const trasPrimera = estado(primeraApi);
const pagehidePrimero = (listeners.pagehide || [])[0];

// Reevaluar con pageshow aún fallando: conserva pagehide y reintenta solo pageshow.
delete require.cache[ruta];
const segundaApi = require(ruta);
const trasReevaluarConFalla = estado(segundaApi);
const pagehideReutilizado = (listeners.pagehide || [])[0] === pagehidePrimero;

// Permitir pageshow y reevaluar: completa el par sin volver a registrar pagehide.
fallarPageshow = false;
delete require.cache[ruta];
const terceraApi = require(ruta);
const trasCompletar = estado(terceraApi);
const pagehideSigueReutilizado = (listeners.pagehide || [])[0] === pagehidePrimero;
const pageshowCompletado = (listeners.pageshow || [])[0];

// Reemplazar el namespace con pageshow fallando: retira los manejadores
// anteriores, registra el nuevo pagehide y solo guarda lo realmente activo.
fallarPageshow = true;
const espacioAnterior = global.window.__vieRestauracionBarras;
const espacioNuevo = {
  estado: { restauracionForzada: true },
  manejadorPagehide: null,
  manejadorPageshow: null,
};
global.window.__vieRestauracionBarras = espacioNuevo;
delete require.cache[ruta];
const cuartaApi = require(ruta);
const trasReemplazarConFalla = estado(cuartaApi);
const pagehideNuevo = (listeners.pagehide || [])[0];
const registroCuarto = global.window.__vieRestauracionBarras;
const retiradoAnterior = (listeners.pagehide || []).indexOf(pagehidePrimero) < 0
  && (listeners.pageshow || []).indexOf(pageshowCompletado) < 0
  && registroCuarto === espacioNuevo
  && registroCuarto.manejadorPagehide === pagehideNuevo
  && registroCuarto.manejadorPageshow === null;
const espacioAnteriorIntacto = espacioAnterior.manejadorPagehide !== pagehideNuevo;

// Reevaluar el namespace nuevo con pageshow permitido: reutiliza su pagehide
// y agrega solo el pageshow pendiente, sin duplicar listeners.
fallarPageshow = false;
delete require.cache[ruta];
const quintaApi = require(ruta);
const trasReevaluarNuevo = estado(quintaApi);
const pagehideNuevoReutilizado = (listeners.pagehide || [])[0] === pagehideNuevo;
const registroQuinto = global.window.__vieRestauracionBarras;
const parCompleto = Boolean(
  registroQuinto
  && registroQuinto.manejadorPagehide === espacioNuevo.manejadorPagehide
  && registroQuinto.manejadorPageshow === espacioNuevo.manejadorPageshow
  && (listeners.pageshow || []).length === 1
  && (listeners.pageshow || [])[0] === espacioNuevo.manejadorPageshow
  && (listeners.pagehide || []).length === 1
  && (listeners.pagehide || [])[0] === espacioNuevo.manejadorPagehide
);
process.stdout.write(JSON.stringify({
  trasPrimera,
  pagehideReutilizado,
  trasReevaluarConFalla,
  trasCompletar,
  pagehideSigueReutilizado,
  trasReemplazarConFalla,
  retiradoAnterior,
  espacioAnteriorIntacto,
  trasReevaluarNuevo,
  pagehideNuevoReutilizado,
  parCompleto,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasPrimera": {
            "pagehide": 1,
            "pageshow": 0,
            "intentosPagehide": 1,
            "intentosPageshow": 1,
            "espacioPagehide": True,
            "espacioPageshow": False,
            "registroPagehide": True,
            "registroPageshow": False,
            "sinRegistroSymbol": True,
            "forzada": True,
        },
        "pagehideReutilizado": True,
        "trasReevaluarConFalla": {
            "pagehide": 1,
            "pageshow": 0,
            "intentosPagehide": 1,
            "intentosPageshow": 2,
            "espacioPagehide": True,
            "espacioPageshow": False,
            "registroPagehide": True,
            "registroPageshow": False,
            "sinRegistroSymbol": True,
            "forzada": True,
        },
        "trasCompletar": {
            "pagehide": 1,
            "pageshow": 1,
            "intentosPagehide": 1,
            "intentosPageshow": 3,
            "espacioPagehide": True,
            "espacioPageshow": True,
            "registroPagehide": True,
            "registroPageshow": True,
            "sinRegistroSymbol": True,
            "forzada": True,
        },
        "pagehideSigueReutilizado": True,
        "trasReemplazarConFalla": {
            "pagehide": 1,
            "pageshow": 0,
            "intentosPagehide": 2,
            "intentosPageshow": 4,
            "espacioPagehide": True,
            "espacioPageshow": False,
            "registroPagehide": True,
            "registroPageshow": False,
            "sinRegistroSymbol": True,
            "forzada": True,
        },
        "retiradoAnterior": True,
        "espacioAnteriorIntacto": True,
        "trasReevaluarNuevo": {
            "pagehide": 1,
            "pageshow": 1,
            "intentosPagehide": 2,
            "intentosPageshow": 5,
            "espacioPagehide": True,
            "espacioPageshow": True,
            "registroPagehide": True,
            "registroPageshow": True,
            "sinRegistroSymbol": True,
            "forzada": True,
        },
        "pagehideNuevoReutilizado": True,
        "parCompleto": True,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_manejadores_conservan_refs_si_falla_retiro_o_alta():
    script = r"""
const listeners = {};
const intentosAdd = [];
let falloRemove = false;
let falloAdd = false;

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) {
      intentosAdd.push(tipo);
      if (falloAdd) throw new Error("add bloqueado");
      (listeners[tipo] = listeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      if (falloRemove) throw new Error("remove bloqueado");
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

global.window = crearVentana();
global.document = {};
global.localStorage = {
  getItem() { return "0"; },
  setItem() {},
  removeItem() {},
};
const ruta = require.resolve("./app/static/js/restauracion_barras.js");
require(ruta);
const pagehidePrimero = (listeners.pagehide || [])[0];
const pageshowPrimero = (listeners.pageshow || [])[0];

// Reemplazar el namespace con remove fallando: conserva refs pendientes sin
// duplicar listeners.
falloRemove = true;
const espacioSegundo = {
  estado: { restauracionForzada: true },
  manejadorPagehide: null,
  manejadorPageshow: null,
};
global.window.__vieRestauracionBarras = espacioSegundo;
const trasReemplazoSinRemove = {
  mismoEspacio: global.window.__vieRestauracionBarras === espacioSegundo,
  pagehide: (listeners.pagehide || []).length,
  pageshow: (listeners.pageshow || []).length,
  refPagehidePreservada: espacioSegundo.manejadorPagehide === pagehidePrimero,
  refPageshowPreservada: espacioSegundo.manejadorPageshow === pageshowPrimero,
  pendientes: Boolean(
    espacioSegundo.manejadoresPendientes
    && Array.isArray(espacioSegundo.manejadoresPendientes.pagehide)
    && espacioSegundo.manejadoresPendientes.pagehide.indexOf(pagehidePrimero) >= 0
    && Array.isArray(espacioSegundo.manejadoresPendientes.pageshow)
    && espacioSegundo.manejadoresPendientes.pageshow.indexOf(pageshowPrimero) >= 0
  ),
  sinAltasFallidas: !Object.prototype.hasOwnProperty.call(
    espacioSegundo, "manejadoresAltasFallidas"
  ),
};

// Reevaluar con remove bloqueado: no agrega duplicados ni pierde refs.
const intentosAntesReeval = intentosAdd.length;
delete require.cache[ruta];
require(ruta);
const trasReevalSinRemove = {
  pagehide: (listeners.pagehide || []).length,
  pageshow: (listeners.pageshow || []).length,
  refPagehidePreservada: espacioSegundo.manejadorPagehide === pagehidePrimero,
  refPageshowPreservada: espacioSegundo.manejadorPageshow === pageshowPrimero,
  sinAltas: intentosAdd.length === intentosAntesReeval,
};

// Permitir retiro pero bloquear alta: el retiro previo se completa y las refs
// anteriores se preservan en el namespace hasta poder registrar las nuevas.
falloRemove = false;
falloAdd = true;
const intentosAntesAlta = intentosAdd.length;
delete require.cache[ruta];
require(ruta);
const trasAltaBloqueada = {
  pagehide: (listeners.pagehide || []).length,
  pageshow: (listeners.pageshow || []).length,
  refPagehidePreservada: espacioSegundo.manejadorPagehide === pagehidePrimero,
  refPageshowPreservada: espacioSegundo.manejadorPageshow === pageshowPrimero,
  pendientePagehide: Boolean(
    espacioSegundo.manejadoresPendientes
    && Array.isArray(espacioSegundo.manejadoresPendientes.pagehide)
    && espacioSegundo.manejadoresPendientes.pagehide.indexOf(pagehidePrimero) >= 0
  ),
  intentoAlta: intentosAdd.length > intentosAntesAlta,
};

// Permitir alta: reintenta el retiro (ya retirado) y registra los nuevos una
// sola vez, limpiando los pendientes.
falloAdd = false;
delete require.cache[ruta];
require(ruta);
const pagehideNuevo = (listeners.pagehide || [])[0];
const pageshowNuevo = (listeners.pageshow || [])[0];
const trasRecuperar = {
  pagehide: (listeners.pagehide || []).length,
  pageshow: (listeners.pageshow || []).length,
  refPagehideNueva: espacioSegundo.manejadorPagehide === pagehideNuevo
    && pagehideNuevo !== pagehidePrimero,
  refPageshowNueva: espacioSegundo.manejadorPageshow === pageshowNuevo
    && pageshowNuevo !== pageshowPrimero,
  sinPendientes: !(espacioSegundo.manejadoresPendientes
    && espacioSegundo.manejadoresPendientes.pagehide
    && espacioSegundo.manejadoresPendientes.pagehide.length)
    && !(espacioSegundo.manejadoresPendientes
      && espacioSegundo.manejadoresPendientes.pageshow
      && espacioSegundo.manejadoresPendientes.pageshow.length),
};

// Reemplazo posterior limpia los listeners vigentes sin dejar pendientes.
const espacioTercero = {
  estado: { restauracionForzada: true },
  manejadorPagehide: null,
  manejadorPageshow: null,
};
global.window.__vieRestauracionBarras = espacioTercero;
const trasReemplazoLimpio = {
  mismoEspacio: global.window.__vieRestauracionBarras === espacioTercero,
  pagehide: (listeners.pagehide || []).length,
  pageshow: (listeners.pageshow || []).length,
  sinPendientes: Object.keys(espacioTercero.manejadoresPendientes || {}).length === 0,
};

process.stdout.write(JSON.stringify({
  trasReemplazoSinRemove,
  trasReevalSinRemove,
  trasAltaBloqueada,
  trasRecuperar,
  trasReemplazoLimpio,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasReemplazoSinRemove": {
            "mismoEspacio": True,
            "pagehide": 1,
            "pageshow": 1,
            "refPagehidePreservada": True,
            "refPageshowPreservada": True,
            "pendientes": True,
            "sinAltasFallidas": True,
        },
        "trasReevalSinRemove": {
            "pagehide": 1,
            "pageshow": 1,
            "refPagehidePreservada": True,
            "refPageshowPreservada": True,
            "sinAltas": True,
        },
        "trasAltaBloqueada": {
            "pagehide": 0,
            "pageshow": 0,
            "refPagehidePreservada": True,
            "refPageshowPreservada": True,
            "pendientePagehide": True,
            "intentoAlta": True,
        },
        "trasRecuperar": {
            "pagehide": 1,
            "pageshow": 1,
            "refPagehideNueva": True,
            "refPageshowNueva": True,
            "sinPendientes": True,
        },
        "trasReemplazoLimpio": {
            "mismoEspacio": True,
            "pagehide": 0,
            "pageshow": 0,
            "sinPendientes": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_barras_avisa_api_lista_con_guardas():
    script = r"""
const listeners = {};
let eventos = [];

function crearVentana(conDispatch, lanza, conEvento) {
  const ventana = {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
  if (conEvento) {
    ventana.Event = function Event(type) { this.type = type; };
  }
  if (conDispatch) {
    ventana.dispatchEvent = (evento) => {
      eventos.push(evento && evento.type);
      if (lanza) throw new Error("evento");
      return true;
    };
  }
  return ventana;
}

function reiniciarListeners() {
  for (const tipo of Object.keys(listeners)) delete listeners[tipo];
}

global.document = {};
const ruta = require.resolve("./app/static/js/restauracion_barras.js");
const EventFalso = function Event(type) { this.type = type; };

global.Event = EventFalso;
global.window = crearVentana(true, false, true);
reiniciarListeners();
eventos = [];
delete require.cache[ruta];
const apiConEvento = require(ruta);
const conEvento = {
  tipo: eventos.slice(),
  constante: apiConEvento.EVENTO_API_RESTAURACION_LISTA,
  apiInstalada: Boolean(global.window.RestauracionBarras)
    && apiConEvento === global.window.RestauracionBarras,
};

// Sin window.Event (aunque global.Event exista): instala la API sin avisar.
global.Event = EventFalso;
global.window = crearVentana(true, false, false);
reiniciarListeners();
eventos = [];
delete require.cache[ruta];
const apiSinEvent = require(ruta);
const sinEvento = {
  tipo: eventos.slice(),
  apiInstalada: Boolean(global.window.RestauracionBarras)
    && apiSinEvent === global.window.RestauracionBarras,
};

// Con window.Event y sin global.Event: usa el constructor de window.
global.Event = undefined;
global.window = crearVentana(true, false, true);
reiniciarListeners();
eventos = [];
delete require.cache[ruta];
const apiEventVentana = require(ruta);
const eventoVentanaSinGlobal = {
  tipo: eventos.slice(),
  apiInstalada: Boolean(global.window.RestauracionBarras)
    && apiEventVentana === global.window.RestauracionBarras,
};

// dispatchEvent lanza: el error no impide instalar la API.
global.Event = EventFalso;
global.window = crearVentana(true, true, true);
reiniciarListeners();
eventos = [];
delete require.cache[ruta];
const apiConError = require(ruta);
const conError = {
  intento: eventos.length,
  apiInstalada: Boolean(global.window.RestauracionBarras)
    && apiConError === global.window.RestauracionBarras,
};

// Sin dispatchEvent: instala la API sin fallar.
global.window = crearVentana(false, false, true);
reiniciarListeners();
eventos = [];
delete require.cache[ruta];
const apiSinDispatch = require(ruta);
const sinDispatch = {
  tipo: eventos.length,
  apiInstalada: Boolean(global.window.RestauracionBarras)
    && apiSinDispatch === global.window.RestauracionBarras,
};
process.stdout.write(JSON.stringify({
  conEvento, sinEvento, eventoVentanaSinGlobal, conError, sinDispatch,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "conEvento": {
            "tipo": ["vie-restauracion-barras-lista"],
            "constante": "vie-restauracion-barras-lista",
            "apiInstalada": True,
        },
        "sinEvento": {"tipo": [], "apiInstalada": True},
        "eventoVentanaSinGlobal": {
            "tipo": ["vie-restauracion-barras-lista"],
            "apiInstalada": True,
        },
        "conError": {"intento": 1, "apiInstalada": True},
        "sinDispatch": {"tipo": 0, "apiInstalada": True},
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_escucha_evento_real_de_restauracion_barras():
    script = r"""
const listeners = {};
const documentListeners = {};
const eventos = [];
const store = new Map([["vie_restauracion_ia", "0"]]);

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function conteo(tipo) {
  return (listeners[tipo] || []).length;
}

function conteoDoc(tipo) {
  return (documentListeners[tipo] || []).length;
}

global.Event = function Event(type) { this.type = type; };
global.document = crearDocumento();
global.localStorage = {
  getItem(clave) { return store.has(clave) ? store.get(clave) : null; },
  setItem(clave, valor) { store.set(clave, String(valor)); },
  removeItem(clave) { store.delete(clave); },
};
global.window = {
  location: { pathname: "/developer" },
  Event: function Event(type) { this.type = type; },
  addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
  removeEventListener(tipo, fn) {
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
  dispatchEvent(evento) {
    eventos.push(evento && evento.type);
    for (const fn of (listeners[evento.type] || []).slice()) fn(evento);
    return true;
  },
};
const rutaDev = require.resolve("./app/static/js/modo_developer.js");
const rutaRest = require.resolve("./app/static/js/restauracion_barras.js");
delete require.cache[rutaDev];
delete require.cache[rutaRest];
require(rutaDev);
const antes = {
  api: Boolean(global.window.RestauracionBarras),
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
};
require(rutaRest);
const despues = {
  api: Boolean(global.window.RestauracionBarras),
  constanteApi: global.window.RestauracionBarras.EVENTO_API_RESTAURACION_LISTA,
  fallbackApi: Array.from(global.window.RestauracionBarras.rutasDeveloperFallback()),
  forzada: global.window.RestauracionBarras.restauracionForzadaActiva(),
  eventoApi: conteo("vie-restauracion-barras-lista"),
  load: conteo("load"),
  domContentLoaded: conteoDoc("DOMContentLoaded"),
  pageshow: conteo("pageshow"),
  eventos: eventos.slice(),
  preferencia: store.get("vie_restauracion_ia"),
};
process.stdout.write(JSON.stringify({ antes, despues }));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "antes": {
            "api": False,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
        },
        "despues": {
            "api": True,
            "constanteApi": "vie-restauracion-barras-lista",
            "fallbackApi": ["/developer", "/developer/"],
            "forzada": True,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 2,
            "eventos": ["vie-restauracion-barras-lista"],
            "preferencia": "0",
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_opciones_listeners_coinciden_entre_alta_y_retiro():
    script = r"""
const listeners = {};
const altas = [];
const retiros = [];

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn, opciones) {
      altas.push({ tipo, fn, opciones });
      (listeners[tipo] = listeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn, opciones) {
      retiros.push({ tipo, fn, opciones });
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

global.window = crearVentana();
global.document = {};
global.localStorage = {
  getItem() { return "0"; },
  setItem() {},
  removeItem() {},
};
const ruta = require.resolve("./app/static/js/restauracion_barras.js");
const api = require(ruta);
const trasInicial = {
  altas: altas.length,
  retiros: retiros.length,
  paginaOculta: (listeners.pagehide || []).length,
};

const espacioNuevo = {
  estado: { restauracionForzada: true },
  manejadorPagehide: null,
  manejadorPageshow: null,
};
global.window.__vieRestauracionBarras = espacioNuevo;
const trasReemplazo = {
  altas: altas.length,
  retiros: retiros.length,
  sinDuplicados: (listeners.pagehide || []).length <= 1
    && (listeners.pageshow || []).length <= 1
    && (listeners.popstate || []).length <= 1
    && (listeners.hashchange || []).length <= 1
    && (listeners.visibilitychange || []).length <= 1,
  constanteEvento: api.EVENTO_API_RESTAURACION_LISTA,
  fallback: Array.from(api.rutasDeveloperFallback()),
  fallbackCongelado: Object.isFrozen(api.rutasDeveloperFallback()),
};
const paresCoinciden = retiros.length > 0 && retiros.every((retiro) =>
  altas.some((alta) => alta.tipo === retiro.tipo
    && alta.fn === retiro.fn
    && alta.opciones === retiro.opciones)
);
const opcionesCoherentes = altas.concat(retiros).every((call) =>
  Boolean(call.opciones)
  && typeof call.opciones === "object"
  && call.opciones.capture === false
);
process.stdout.write(JSON.stringify({
  trasInicial,
  trasReemplazo,
  paresCoinciden,
  opcionesCoherentes,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasInicial": {
            "altas": 5,
            "retiros": 0,
            "paginaOculta": 1,
        },
        "trasReemplazo": {
            "altas": 5,
            "retiros": 5,
            "sinDuplicados": True,
            "constanteEvento": "vie-restauracion-barras-lista",
            "fallback": ["/developer", "/developer/"],
            "fallbackCongelado": True,
        },
        "paresCoinciden": True,
        "opcionesCoherentes": True,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_lee_constantes_api_y_opciones_listeners():
    script = r"""
const listeners = {};
const documentListeners = {};
const altas = [];
const retiros = [];
const llamadas = [];
const estado = { forzado: false };

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn, opciones) {
      altas.push({ destino: "document", tipo, fn, opciones });
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn, opciones) {
      retiros.push({ destino: "document", tipo, fn, opciones });
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

const api = {
  EVENTO_API_RESTAURACION_LISTA: "evento-api-custom",
  rutasDeveloperFallback() { return Object.freeze(["/ruta-custom"]); },
  restauracionForzadaActiva() { return estado.forzado; },
};
global.document = crearDocumento();
global.window = {
  location: { pathname: "/ruta-custom" },
  RestauracionBarras: api,
  addEventListener(tipo, fn, opciones) {
    if (tipo !== "beforeunload") {
      altas.push({ destino: "window", tipo, fn, opciones });
    }
    (listeners[tipo] = listeners[tipo] || []).push(fn);
  },
  removeEventListener(tipo, fn, opciones) {
    retiros.push({ destino: "window", tipo, fn, opciones });
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
};
const ruta = require.resolve("./app/static/js/modo_developer.js");
delete require.cache[ruta];
require(ruta);
const duranteEspera = {
  eventoCustom: (listeners["evento-api-custom"] || []).length,
  eventoLiteral: (listeners["vie-restauracion-barras-lista"] || []).length,
  load: (listeners.load || []).length,
  domContentLoaded: (documentListeners.DOMContentLoaded || []).length,
  pageshow: (listeners.pageshow || []).length,
};
api.forzarRestauracionIa = function (activo) {
  llamadas.push(activo);
  estado.forzado = Boolean(activo);
  return estado.forzado;
};
for (const fn of (listeners["evento-api-custom"] || []).slice()) {
  fn({ type: "evento-api-custom" });
}
const trasEvento = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  eventoCustom: (listeners["evento-api-custom"] || []).length,
  load: (listeners.load || []).length,
  domContentLoaded: (documentListeners.DOMContentLoaded || []).length,
  pageshow: (listeners.pageshow || []).length,
};
const paresCoinciden = retiros.length > 0 && retiros.every((retiro) =>
  altas.some((alta) => alta.destino === retiro.destino
    && alta.tipo === retiro.tipo
    && alta.fn === retiro.fn
    && alta.opciones === retiro.opciones)
);
const opcionesCoherentes = altas.concat(retiros).every((call) =>
  Boolean(call.opciones)
  && typeof call.opciones === "object"
  && call.opciones.capture === false
);
const tiposRetirados = retiros.map((retiro) => retiro.tipo).sort();
process.stdout.write(JSON.stringify({
  duranteEspera,
  trasEvento,
  paresCoinciden,
  opcionesCoherentes,
  tiposRetirados,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "duranteEspera": {
            "eventoCustom": 1,
            "eventoLiteral": 0,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
        },
        "trasEvento": {
            "llamadas": 1,
            "forzado": True,
            "eventoCustom": 0,
            "load": 0,
            "domContentLoaded": 0,
            "pageshow": 1,
        },
        "paresCoinciden": True,
        "opcionesCoherentes": True,
        "tiposRetirados": ["DOMContentLoaded", "evento-api-custom", "load"],
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_namespace_reevaluado_y_propiedad_existente():
    script = r"""
let listeners = {};
let falloRemove = false;

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) {
      (listeners[tipo] = listeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      if (falloRemove) throw new Error("remove bloqueado");
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function reiniciarListeners() {
  listeners = {};
}

global.document = {};
global.localStorage = {
  getItem() { return "0"; },
  setItem() {},
  removeItem() {},
};
const ruta = require.resolve("./app/static/js/restauracion_barras.js");

// Propiedad accesora configurable de otro script con manejadores pendientes:
// al reevaluar se reemplaza el accesor conservando el espacio y sus referencias.
reiniciarListeners();
global.window = crearVentana();
const pendientePagehide = () => {};
const pendientePageshow = () => {};
listeners.pagehide = [pendientePagehide];
listeners.pageshow = [pendientePageshow];
const espacioConAccesor = {
  estado: { restauracionForzada: true },
  manejadorPagehide: pendientePagehide,
  manejadorPageshow: pendientePageshow,
  manejadorPopstate: null,
  manejadorHashchange: null,
  manejadorVisibilitychange: null,
  manejadoresPendientes: {
    pagehide: [pendientePagehide],
    pageshow: [pendientePageshow],
  },
};
Object.defineProperty(global.window, "__vieRestauracionBarras", {
  configurable: true,
  enumerable: true,
  get() { return espacioConAccesor; },
  set() {},
});
falloRemove = true;
const apiAcces = require(ruta);
const descriptorAcces = Object.getOwnPropertyDescriptor(
  global.window, "__vieRestauracionBarras"
);
const trasAccesor = {
  accesorReemplazado: Boolean(
    descriptorAcces
    && typeof descriptorAcces.get === "function"
    && descriptorAcces.get.call(global.window) === espacioConAccesor
  ),
  mismoEspacio: global.window.__vieRestauracionBarras === espacioConAccesor,
  pendientesConservados: Array.isArray(
      espacioConAccesor.manejadoresPendientes.pagehide
    )
    && espacioConAccesor.manejadoresPendientes.pagehide
      .indexOf(pendientePagehide) >= 0
    && Array.isArray(espacioConAccesor.manejadoresPendientes.pageshow)
    && espacioConAccesor.manejadoresPendientes.pageshow
      .indexOf(pendientePageshow) >= 0,
  listenersConservados: (listeners.pagehide || []).length === 1
    && (listeners.pageshow || []).length === 1,
  forzada: apiAcces.restauracionForzadaActiva(),
};
delete require.cache[ruta];
const apiAccesReeval = require(ruta);
const trasAccesReeval = {
  mismoEspacio: global.window.__vieRestauracionBarras === espacioConAccesor,
  pendientesConservados: Array.isArray(
      espacioConAccesor.manejadoresPendientes.pagehide
    )
    && espacioConAccesor.manejadoresPendientes.pagehide
      .indexOf(pendientePagehide) >= 0,
  sinDuplicar: (listeners.pagehide || []).length === 1
    && (listeners.pageshow || []).length === 1,
  forzada: apiAccesReeval.restauracionForzadaActiva(),
};
falloRemove = false;
delete require.cache[ruta];
const apiAccesRecuperado = require(ruta);
const pagehideNuevo = (listeners.pagehide || [])[0];
const pageshowNuevo = (listeners.pageshow || [])[0];
const trasAccesRecuperado = {
  unicoPagehide: (listeners.pagehide || []).length === 1
    && pagehideNuevo !== pendientePagehide
    && espacioConAccesor.manejadorPagehide === pagehideNuevo,
  unicoPageshow: (listeners.pageshow || []).length === 1
    && pageshowNuevo !== pendientePageshow
    && espacioConAccesor.manejadorPageshow === pageshowNuevo,
  pendientesLimpiados: !(espacioConAccesor.manejadoresPendientes.pagehide
      && espacioConAccesor.manejadoresPendientes.pagehide.length)
    && !(espacioConAccesor.manejadoresPendientes.pageshow
      && espacioConAccesor.manejadoresPendientes.pageshow.length),
  forzada: apiAccesRecuperado.restauracionForzadaActiva(),
};

// Propiedad de datos no configurable con un espacio válido: no se redefine
// ni se lanza; se conserva el mismo espacio y los manejadores se instalan una vez.
reiniciarListeners();
global.window = crearVentana();
const espacioNoConfig = {
  estado: { restauracionForzada: true },
  manejadorPagehide: null,
  manejadorPageshow: null,
  manejadorPopstate: null,
  manejadorHashchange: null,
  manejadorVisibilitychange: null,
  manejadoresPendientes: {},
};
Object.defineProperty(global.window, "__vieRestauracionBarras", {
  configurable: false,
  enumerable: true,
  writable: false,
  value: espacioNoConfig,
});
let errorNoConfigData = "";
let apiNoConfigData;
try {
  delete require.cache[ruta];
  apiNoConfigData = require(ruta);
} catch (err) {
  errorNoConfigData = String(err && err.message || err);
}
const descriptorNoConfigData = Object.getOwnPropertyDescriptor(
  global.window, "__vieRestauracionBarras"
);
const trasNoConfigData = {
  sinError: errorNoConfigData === "",
  mismoEspacio: global.window.__vieRestauracionBarras === espacioNoConfig,
  descriptorIntacto: Boolean(
    descriptorNoConfigData
    && descriptorNoConfigData.value === espacioNoConfig
    && descriptorNoConfigData.configurable === false
    && typeof descriptorNoConfigData.get === "undefined"
  ),
  pagehide: (listeners.pagehide || []).length,
  pageshow: (listeners.pageshow || []).length,
  visibilitychange: (listeners.visibilitychange || []).length,
  forzada: apiNoConfigData.restauracionForzadaActiva(),
};
delete require.cache[ruta];
require(ruta);
const trasNoConfigDataReeval = {
  mismoEspacio: global.window.__vieRestauracionBarras === espacioNoConfig,
  sinDuplicar: (listeners.pagehide || []).length === 1
    && (listeners.pageshow || []).length === 1
    && (listeners.visibilitychange || []).length === 1,
};

// Propiedad accesora no configurable con un espacio válido: tampoco se
// redefine; se conserva el accesor ajeno y los manejadores se instalan una vez.
reiniciarListeners();
global.window = crearVentana();
const espacioAccesNoConfig = {
  estado: { restauracionForzada: true },
  manejadorPagehide: null,
  manejadorPageshow: null,
  manejadorPopstate: null,
  manejadorHashchange: null,
  manejadorVisibilitychange: null,
  manejadoresPendientes: {},
};
const getterAccesNoConfig = () => espacioAccesNoConfig;
Object.defineProperty(global.window, "__vieRestauracionBarras", {
  configurable: false,
  enumerable: true,
  get: getterAccesNoConfig,
});
let errorNoConfigAcc = "";
let apiNoConfigAcc;
try {
  delete require.cache[ruta];
  apiNoConfigAcc = require(ruta);
} catch (err) {
  errorNoConfigAcc = String(err && err.message || err);
}
const descriptorNoConfigAcc = Object.getOwnPropertyDescriptor(
  global.window, "__vieRestauracionBarras"
);
const trasNoConfigAcc = {
  sinError: errorNoConfigAcc === "",
  mismoEspacio: global.window.__vieRestauracionBarras === espacioAccesNoConfig,
  descriptorIntacto: Boolean(
    descriptorNoConfigAcc
    && descriptorNoConfigAcc.get === getterAccesNoConfig
    && descriptorNoConfigAcc.configurable === false
  ),
  pagehide: (listeners.pagehide || []).length,
  pageshow: (listeners.pageshow || []).length,
  visibilitychange: (listeners.visibilitychange || []).length,
  forzada: apiNoConfigAcc.restauracionForzadaActiva(),
};
delete require.cache[ruta];
require(ruta);
const trasNoConfigAccReeval = {
  mismoEspacio: global.window.__vieRestauracionBarras === espacioAccesNoConfig,
  sinDuplicar: (listeners.pagehide || []).length === 1
    && (listeners.pageshow || []).length === 1
    && (listeners.visibilitychange || []).length === 1,
};

process.stdout.write(JSON.stringify({
  trasAccesor,
  trasAccesReeval,
  trasAccesRecuperado,
  trasNoConfigData,
  trasNoConfigDataReeval,
  trasNoConfigAcc,
  trasNoConfigAccReeval,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasAccesor": {
            "accesorReemplazado": True,
            "mismoEspacio": True,
            "pendientesConservados": True,
            "listenersConservados": True,
            "forzada": True,
        },
        "trasAccesReeval": {
            "mismoEspacio": True,
            "pendientesConservados": True,
            "sinDuplicar": True,
            "forzada": True,
        },
        "trasAccesRecuperado": {
            "unicoPagehide": True,
            "unicoPageshow": True,
            "pendientesLimpiados": True,
            "forzada": True,
        },
        "trasNoConfigData": {
            "sinError": True,
            "mismoEspacio": True,
            "descriptorIntacto": True,
            "pagehide": 1,
            "pageshow": 1,
            "visibilitychange": 1,
            "forzada": True,
        },
        "trasNoConfigDataReeval": {
            "mismoEspacio": True,
            "sinDuplicar": True,
        },
        "trasNoConfigAcc": {
            "sinError": True,
            "mismoEspacio": True,
            "descriptorIntacto": True,
            "pagehide": 1,
            "pageshow": 1,
            "visibilitychange": 1,
            "forzada": True,
        },
        "trasNoConfigAccReeval": {
            "mismoEspacio": True,
            "sinDuplicar": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_alta_parcial_conserva_pendiente_y_reintenta_limpieza():
    script = r"""
const listeners = {};
let fallarAltaPageshow = true;
let removeNoOp = true;
let intentosAltaPageshow = 0;

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) {
      if (tipo === "pageshow") {
        intentosAltaPageshow += 1;
        if (fallarAltaPageshow) {
          // El navegador registra el listener y luego addEventListener lanza.
          (listeners[tipo] = listeners[tipo] || []).push(fn);
          throw new Error("pageshow parcial");
        }
      }
      (listeners[tipo] = listeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      if (removeNoOp) return;
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

global.window = crearVentana();
global.document = {};
global.localStorage = {
  getItem() { return "0"; },
  setItem() {},
  removeItem() {},
};
const ruta = require.resolve("./app/static/js/restauracion_barras.js");
const primeraApi = require(ruta);
const espacio = global.window.__vieRestauracionBarras;
const parcialPrimero = (listeners.pageshow || [])[0];
const forzadaPrimera = primeraApi.forzarRestauracionIa(true);
const pendientesDe = (tipo) => {
  const valor = espacio.manejadoresPendientes
    ? espacio.manejadoresPendientes[tipo]
    : null;
  return Array.isArray(valor) ? valor : [];
};
const sinMarcadoresNull = () => {
  const coleccion = espacio.manejadoresPendientes || {};
  return Object.keys(coleccion).every((tipo) => {
    const valor = coleccion[tipo];
    return Array.isArray(valor)
      && valor.length > 0
      && valor.every((manejador) => typeof manejador === "function");
  });
};
const trasPrimera = {
  pagehide: (listeners.pagehide || []).length,
  pageshow: (listeners.pageshow || []).length,
  pendienteConservado: pendientesDe("pageshow").indexOf(parcialPrimero) >= 0,
  sinMarcadoresNull: sinMarcadoresNull(),
  sinAltasFallidas: !Object.prototype.hasOwnProperty.call(
    espacio, "manejadoresAltasFallidas"
  ),
  campoNoMiente: !espacio.manejadorPageshow,
  forzada: forzadaPrimera,
};

// Reevaluar con remove no-op y alta aún fallando: la referencia parcial sigue
// pendiente y cada alta fallida se agrega una sola vez a la colección única.
delete require.cache[ruta];
require(ruta);
const parcialSegundo = (listeners.pageshow || [])[1];
const trasReevalFallo = {
  pageshow: (listeners.pageshow || []).length,
  pendienteConservado: pendientesDe("pageshow").indexOf(parcialPrimero) >= 0,
  altaFallidaRegistrada: Boolean(
    parcialSegundo
    && parcialSegundo !== parcialPrimero
    && pendientesDe("pageshow").indexOf(parcialSegundo) >= 0
  ),
  sinDuplicados: new Set(pendientesDe("pageshow")).size
    === pendientesDe("pageshow").length,
  sinMarcadoresNull: sinMarcadoresNull(),
  campoNoMiente: !espacio.manejadorPageshow,
};

// Repetir el fallo de alta una vez más conserva todas las referencias una sola
// vez y sin marcadores null; luego con remove funcional y alta permitida se
// retiran todas y se registra un único manejador nuevo.
delete require.cache[ruta];
require(ruta);
const parcialTercero = (listeners.pageshow || [])[2];
const trasSegundoFallo = {
  pageshow: (listeners.pageshow || []).length,
  pendientes: pendientesDe("pageshow").length,
  parcialTerceroRegistrado: Boolean(
    parcialTercero
    && parcialTercero !== parcialPrimero
    && parcialTercero !== parcialSegundo
    && pendientesDe("pageshow").indexOf(parcialTercero) >= 0
  ),
  sinDuplicados: new Set(pendientesDe("pageshow")).size
    === pendientesDe("pageshow").length,
  sinMarcadoresNull: sinMarcadoresNull(),
};
removeNoOp = false;
fallarAltaPageshow = false;
delete require.cache[ruta];
require(ruta);
const pageshowFinal = (listeners.pageshow || []).slice();
const trasRecuperar = {
  pageshow: pageshowFinal.length,
  manejadorUnico: pageshowFinal.length === 1
    && pageshowFinal[0] === espacio.manejadorPageshow
    && pageshowFinal[0] !== parcialPrimero
    && pageshowFinal[0] !== parcialSegundo
    && pageshowFinal[0] !== parcialTercero,
  pendientesLimpiados: pendientesDe("pageshow").length === 0,
  claveEliminada: !Object.prototype.hasOwnProperty.call(
    espacio.manejadoresPendientes, "pageshow"
  ),
  pagehide: (listeners.pagehide || []).length,
  intentosAltaPageshow: intentosAltaPageshow,
};
process.stdout.write(JSON.stringify({
  trasPrimera,
  trasReevalFallo,
  trasSegundoFallo,
  trasRecuperar,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasPrimera": {
            "pagehide": 1,
            "pageshow": 1,
            "pendienteConservado": True,
            "sinMarcadoresNull": True,
            "sinAltasFallidas": True,
            "campoNoMiente": True,
            "forzada": True,
        },
        "trasReevalFallo": {
            "pageshow": 2,
            "pendienteConservado": True,
            "altaFallidaRegistrada": True,
            "sinDuplicados": True,
            "sinMarcadoresNull": True,
            "campoNoMiente": True,
        },
        "trasSegundoFallo": {
            "pageshow": 3,
            "pendientes": 3,
            "parcialTerceroRegistrado": True,
            "sinDuplicados": True,
            "sinMarcadoresNull": True,
        },
        "trasRecuperar": {
            "pageshow": 1,
            "manejadorUnico": True,
            "pendientesLimpiados": True,
            "claveEliminada": True,
            "pagehide": 1,
            "intentosAltaPageshow": 4,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_limpieza_forzada_por_visibilidad_y_consumidores():
    script = r"""
const listeners = {};
const store = new Map([["vie_restauracion_ia", "0"]]);
const escrituras = [];

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

global.window = crearVentana();
global.document = {};
global.localStorage = {
  getItem(clave) { return store.has(clave) ? store.get(clave) : null; },
  setItem(clave, valor) {
    escrituras.push([clave, String(valor)]);
    store.set(clave, String(valor));
  },
  removeItem(clave) {
    escrituras.push([clave, null]);
    store.delete(clave);
  },
};
const ruta = require.resolve("./app/static/js/restauracion_barras.js");
const api = require(ruta);
const forzadoInicial = api.forzarRestauracionIa(true);
for (const fn of (listeners.visibilitychange || []).slice()) {
  fn({ type: "visibilitychange" });
}
const flagTrasVisibilidadDeveloper = global.window.__vieRestauracionBarras
  .estado.restauracionForzada;

// La consulta pura no limpia; el consumidor de ruta sí limpia al observar
// que la ruta vigente ya no es /developer.
global.window.location.pathname = "/guarda";
const puraFuera = api.restauracionForzadaActiva();
const flagTrasPuraFuera = global.window.__vieRestauracionBarras
  .estado.restauracionForzada;
const activaFuera = api.restauracionIaActiva();
const flagTrasConsumidorFuera = global.window.__vieRestauracionBarras
  .estado.restauracionForzada;

// visibilitychange fuera de /developer limpia el forzado.
global.window.location.pathname = "/developer";
api.forzarRestauracionIa(true);
global.window.location.pathname = "/guarda";
for (const fn of (listeners.visibilitychange || []).slice()) {
  fn({ type: "visibilitychange" });
}
const trasVisibilidadFuera = {
  pura: api.restauracionForzadaActiva(),
  flag: global.window.__vieRestauracionBarras.estado.restauracionForzada,
};

// pageshow/popstate/hashchange dentro de /developer conservan el forzado y
// fuera lo limpian (manejador unificado de ruta).
global.window.location.pathname = "/developer";
api.forzarRestauracionIa(true);
for (const tipo of ["pageshow", "popstate", "hashchange"]) {
  for (const fn of (listeners[tipo] || []).slice()) fn({ type: tipo });
}
const flagDentroDeveloper = global.window.__vieRestauracionBarras
  .estado.restauracionForzada;
const flagsFueraPorTipo = {};
for (const tipo of ["pageshow", "popstate", "hashchange"]) {
  global.window.location.pathname = "/developer";
  api.forzarRestauracionIa(true);
  global.window.location.pathname = "/guarda";
  for (const fn of (listeners[tipo] || []).slice()) fn({ type: tipo });
  flagsFueraPorTipo[tipo] = global.window.__vieRestauracionBarras
    .estado.restauracionForzada;
}

// guardarRestauracionIa también limpia el forzado residual fuera de /developer.
global.window.location.pathname = "/developer";
api.forzarRestauracionIa(true);
global.window.location.pathname = "/guarda";
const guardarFuera = api.guardarRestauracionIa(false);
const flagTrasGuardarFuera = global.window.__vieRestauracionBarras
  .estado.restauracionForzada;

// Reevaluar no duplica los manejadores de ciclo de vida.
delete require.cache[ruta];
require(ruta);
const reevaluacion = {
  pagehide: (listeners.pagehide || []).length,
  pageshow: (listeners.pageshow || []).length,
  popstate: (listeners.popstate || []).length,
  hashchange: (listeners.hashchange || []).length,
  visibilitychange: (listeners.visibilitychange || []).length,
};
process.stdout.write(JSON.stringify({
  forzadoInicial,
  flagTrasVisibilidadDeveloper,
  puraFuera,
  flagTrasPuraFuera,
  activaFuera,
  flagTrasConsumidorFuera,
  trasVisibilidadFuera,
  flagDentroDeveloper,
  flagsFueraPorTipo,
  guardarFuera,
  flagTrasGuardarFuera,
  reevaluacion,
  escrituras,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "forzadoInicial": True,
        "flagTrasVisibilidadDeveloper": True,
        "puraFuera": False,
        "flagTrasPuraFuera": True,
        "activaFuera": False,
        "flagTrasConsumidorFuera": False,
        "trasVisibilidadFuera": {"pura": False, "flag": False},
        "flagDentroDeveloper": True,
        "flagsFueraPorTipo": {
            "pageshow": False,
            "popstate": False,
            "hashchange": False,
        },
        "guardarFuera": True,
        "flagTrasGuardarFuera": False,
        "reevaluacion": {
            "pagehide": 1,
            "pageshow": 1,
            "popstate": 1,
            "hashchange": 1,
            "visibilitychange": 1,
        },
        "escrituras": [["vie_restauracion_ia", "0"]],
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_espacio_no_configurable_usa_respaldo_sin_duplicar():
    script = r"""
let listeners = {};

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

function reiniciarListeners() {
  listeners = {};
}

function fotoListeners() {
  return {
    pagehide: (listeners.pagehide || []).length,
    pageshow: (listeners.pageshow || []).length,
    popstate: (listeners.popstate || []).length,
    hashchange: (listeners.hashchange || []).length,
    visibilitychange: (listeners.visibilitychange || []).length,
  };
}

global.document = {};
global.localStorage = {
  getItem() { return "0"; },
  setItem() {},
  removeItem() {},
};
const ruta = require.resolve("./app/static/js/restauracion_barras.js");

// Propiedad no configurable y no escribible con valor inválido: se usa una
// colección de respaldo compartida entre evaluaciones, sin duplicar listeners.
reiniciarListeners();
global.window = crearVentana();
Object.defineProperty(global.window, "__vieRestauracionBarras", {
  configurable: false,
  enumerable: true,
  writable: false,
  value: null,
});
delete require.cache[ruta];
const apiNoConfig = require(ruta);
const respaldoNoConfig = global.window.__vieRestauracionBarrasRespaldo;
const forzadaNoConfig = apiNoConfig.forzarRestauracionIa(true);
const trasNoConfig = {
  propuestaIntacta: global.window.__vieRestauracionBarras === null,
  respaldoValido: Boolean(
    respaldoNoConfig
    && respaldoNoConfig.estado
    && typeof respaldoNoConfig.manejadorPagehide === "function"
  ),
  listeners: fotoListeners(),
  forzada: forzadaNoConfig,
  flagRespaldo: Boolean(
    respaldoNoConfig && respaldoNoConfig.estado.restauracionForzada
  ),
};
delete require.cache[ruta];
const apiNoConfigReeval = require(ruta);
const trasNoConfigReeval = {
  mismoRespaldo: global.window.__vieRestauracionBarrasRespaldo === respaldoNoConfig,
  listeners: fotoListeners(),
  forzada: apiNoConfigReeval.restauracionForzadaActiva(),
  flagRespaldo: Boolean(
    global.window.__vieRestauracionBarrasRespaldo
    && global.window.__vieRestauracionBarrasRespaldo.estado.restauracionForzada
  ),
};

// Accesor no configurable que devuelve un objeto nuevo en cada lectura: se
// detecta la inestabilidad y también se usa el respaldo sin duplicar.
reiniciarListeners();
global.window = crearVentana();
Object.defineProperty(global.window, "__vieRestauracionBarras", {
  configurable: false,
  enumerable: true,
  get() {
    return {
      estado: { restauracionForzada: false },
      manejadorPagehide: null,
      manejadorPageshow: null,
      manejadorPopstate: null,
      manejadorHashchange: null,
      manejadorVisibilitychange: null,
      manejadoresPendientes: {},
    };
  },
});
delete require.cache[ruta];
const apiAcces = require(ruta);
const respaldoAcces = global.window.__vieRestauracionBarrasRespaldo;
const trasAcces = {
  respaldoValido: Boolean(
    respaldoAcces
    && respaldoAcces.estado
    && typeof respaldoAcces.manejadorPageshow === "function"
  ),
  listeners: fotoListeners(),
  forzada: apiAcces.forzarRestauracionIa(true),
  flagRespaldo: Boolean(
    respaldoAcces && respaldoAcces.estado.restauracionForzada
  ),
};
delete require.cache[ruta];
require(ruta);
const trasAccesReeval = {
  mismoRespaldo: global.window.__vieRestauracionBarrasRespaldo === respaldoAcces,
  listeners: fotoListeners(),
};

process.stdout.write(JSON.stringify({
  trasNoConfig, trasNoConfigReeval, trasAcces, trasAccesReeval,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasNoConfig": {
            "propuestaIntacta": True,
            "respaldoValido": True,
            "listeners": {
                "pagehide": 1,
                "pageshow": 1,
                "popstate": 1,
                "hashchange": 1,
                "visibilitychange": 1,
            },
            "forzada": True,
            "flagRespaldo": True,
        },
        "trasNoConfigReeval": {
            "mismoRespaldo": True,
            "listeners": {
                "pagehide": 1,
                "pageshow": 1,
                "popstate": 1,
                "hashchange": 1,
                "visibilitychange": 1,
            },
            "forzada": True,
            "flagRespaldo": True,
        },
        "trasAcces": {
            "respaldoValido": True,
            "listeners": {
                "pagehide": 1,
                "pageshow": 1,
                "popstate": 1,
                "hashchange": 1,
                "visibilitychange": 1,
            },
            "forzada": True,
            "flagRespaldo": True,
        },
        "trasAccesReeval": {
            "mismoRespaldo": True,
            "listeners": {
                "pagehide": 1,
                "pageshow": 1,
                "popstate": 1,
                "hashchange": 1,
                "visibilitychange": 1,
            },
        },
    }


def test_restauracion_sin_helper_limpiar_forzada_muerto():
    codigo = Path("app/static/js/restauracion_barras.js").read_text(encoding="utf-8")
    assert "function limpiarRestauracionForzada(" not in codigo
    assert "limpiarRestauracionForzada," not in codigo
    assert "function limpiarRestauracionForzadaFueraDeDeveloper(" in codigo


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_inicio_fallido_conserva_refs_en_respaldo_y_limpia_luego():
    script = r"""
const listeners = {};
const mensajesDebug = [];
console.debug = (...args) => mensajesDebug.push(
  args.map((valor) => String(valor)).join(" ")
);
let falloRemove = true;
const intentosRemove = [];
function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      intentosRemove.push([tipo, fn]);
      if (falloRemove) throw new Error("remove bloqueado");
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}
global.window = crearVentana();
global.document = {};
global.localStorage = { getItem() { return "0"; }, setItem() {}, removeItem() {} };
const recuperadoPagehide = () => {};
const recuperadoPageshow = () => {};
const pendienteExtra = () => {};
const espacioPrevio = {
  estado: { restauracionForzada: true },
  manejadorPagehide: recuperadoPagehide,
  manejadorPageshow: recuperadoPageshow,
  manejadorPopstate: null,
  manejadorHashchange: null,
  manejadorVisibilitychange: null,
  manejadoresPendientes: { pagehide: [pendienteExtra] },
};
// Falla al validar el estado del espacio previo durante la inicialización
// completa; los manejadores recuperables siguen accesibles.
Object.defineProperty(espacioPrevio, "estado", {
  configurable: true,
  enumerable: true,
  get() { throw new Error("estado roto"); },
});
global.window.__vieRestauracionBarras = espacioPrevio;
listeners.pagehide = [recuperadoPagehide, pendienteExtra];
listeners.pageshow = [recuperadoPageshow];
const ruta = require.resolve("./app/static/js/restauracion_barras.js");
const api = require(ruta);
const respaldo = global.window.__vieRestauracionBarrasRespaldo;
const pendientesPagehide = respaldo
  && respaldo.manejadoresPendientes
  && respaldo.manejadoresPendientes.pagehide;
const pendientesPageshow = respaldo
  && respaldo.manejadoresPendientes
  && respaldo.manejadoresPendientes.pageshow;
const trasFallo = {
  catchEjecutado: mensajesDebug.some(
    (texto) => texto.includes("iniciar espacio restauración")
  ),
  respaldoValido: Boolean(
    respaldo && respaldo.estado && typeof respaldo.estado === "object"
  ),
  refPagehide: Boolean(
    respaldo && respaldo.manejadorPagehide === recuperadoPagehide
  ),
  refPageshow: Boolean(
    respaldo && respaldo.manejadorPageshow === recuperadoPageshow
  ),
  pendientePagehide: Boolean(
    Array.isArray(pendientesPagehide)
    && pendientesPagehide.indexOf(recuperadoPagehide) >= 0
    && pendientesPagehide.indexOf(pendienteExtra) >= 0
  ),
  pendientePageshow: Boolean(
    Array.isArray(pendientesPageshow)
    && pendientesPageshow.indexOf(recuperadoPageshow) >= 0
  ),
  sinDuplicarPagehide: (listeners.pagehide || []).length === 2
    && listeners.pagehide[0] === recuperadoPagehide
    && listeners.pagehide[1] === pendienteExtra,
  sinDuplicarPageshow: (listeners.pageshow || []).length === 1
    && listeners.pageshow[0] === recuperadoPageshow,
};
// Al habilitar el retiro, la reevaluación reintenta limpiar las referencias
// recuperadas desde el respaldo y registra manejadores nuevos una sola vez.
intentosRemove.length = 0;
falloRemove = false;
delete require.cache[ruta];
const apiReevaluada = require(ruta);
const respaldoFinal = global.window.__vieRestauracionBarrasRespaldo;
const pagehideFinal = (listeners.pagehide || [])[0];
const pageshowFinal = (listeners.pageshow || [])[0];
const intentosPerdidos = intentosRemove.filter(([tipo, fn]) => {
  if (tipo === "pagehide") {
    return fn === recuperadoPagehide || fn === pendienteExtra;
  }
  return tipo === "pageshow" && fn === recuperadoPageshow;
}).length;
const pendientesFinales = respaldoFinal && respaldoFinal.manejadoresPendientes
  ? respaldoFinal.manejadoresPendientes
  : {};
const trasRecuperar = {
  mismoRespaldo: respaldoFinal === respaldo,
  pagehideUnico: (listeners.pagehide || []).length === 1,
  pageshowUnico: (listeners.pageshow || []).length === 1,
  refPagehideNueva: Boolean(
    pagehideFinal
    && pagehideFinal !== recuperadoPagehide
    && pagehideFinal !== pendienteExtra
    && respaldoFinal.manejadorPagehide === pagehideFinal
  ),
  refPageshowNueva: Boolean(
    pageshowFinal
    && pageshowFinal !== recuperadoPageshow
    && respaldoFinal.manejadorPageshow === pageshowFinal
  ),
  intentosRecuperados: intentosPerdidos,
  pendientesLimpiados: !(pendientesFinales.pagehide
      && pendientesFinales.pagehide.length)
    && !(pendientesFinales.pageshow && pendientesFinales.pageshow.length),
  forzada: api.restauracionForzadaActiva(),
  apiReevaluadaForzada: apiReevaluada.restauracionForzadaActiva(),
};
process.stdout.write(JSON.stringify({ trasFallo, trasRecuperar }));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasFallo": {
            "catchEjecutado": True,
            "respaldoValido": True,
            "refPagehide": True,
            "refPageshow": True,
            "pendientePagehide": True,
            "pendientePageshow": True,
            "sinDuplicarPagehide": True,
            "sinDuplicarPageshow": True,
        },
        "trasRecuperar": {
            "mismoRespaldo": True,
            "pagehideUnico": True,
            "pageshowUnico": True,
            "refPagehideNueva": True,
            "refPageshowNueva": True,
            "intentosRecuperados": 3,
            "pendientesLimpiados": True,
            "forzada": False,
            "apiReevaluadaForzada": False,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_guardar_restauracion_ia_usa_espacio_unico_entre_resoluciones():
    script = r"""
const listeners = {};
const store = new Map([["vie_restauracion_ia", "0"]]);
const escrituras = [];

global.window = {
  location: { pathname: "/developer" },
  addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
  removeEventListener(tipo, fn) {
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
};
global.document = {};
global.localStorage = {
  getItem(clave) { return store.has(clave) ? store.get(clave) : null; },
  setItem(clave, valor) {
    escrituras.push([clave, String(valor)]);
    store.set(clave, String(valor));
  },
  removeItem(clave) { store.delete(clave); },
};
const api = require("./app/static/js/restauracion_barras.js");
const espacioForzado = {
  estado: { restauracionForzada: true },
  manejadorPagehide: null,
  manejadorPageshow: null,
  manejadorPopstate: null,
  manejadorHashchange: null,
  manejadorVisibilitychange: null,
  manejadoresPendientes: {},
};
const espacioLibre = {
  estado: { restauracionForzada: false },
  manejadorPagehide: null,
  manejadorPageshow: null,
  manejadorPopstate: null,
  manejadorHashchange: null,
  manejadorVisibilitychange: null,
  manejadoresPendientes: {},
};
let lecturas = 0;
Object.defineProperty(global.window, "__vieRestauracionBarras", {
  configurable: true,
  enumerable: true,
  get() {
    lecturas += 1;
    return lecturas === 1 ? espacioForzado : espacioLibre;
  },
  set() {},
});

lecturas = 0;
const resultadoForzado = api.guardarRestauracionIa(false);
const trasGuardarForzado = {
  resultado: resultadoForzado,
  esRechazo: api.esRechazoRestauracionForzada(resultadoForzado),
  lecturas,
  escrituras: escrituras.length,
  flagForzado: espacioForzado.estado.restauracionForzada,
  flagLibre: espacioLibre.estado.restauracionForzada,
};

global.window.location.pathname = "/developer";
espacioForzado.estado.restauracionForzada = true;
lecturas = 0;
const activa = api.restauracionIaActiva();
const trasActiva = {
  activa,
  lecturas,
  flagForzado: espacioForzado.estado.restauracionForzada,
  flagLibre: espacioLibre.estado.restauracionForzada,
};

global.window.location.pathname = "/guarda";
espacioForzado.estado.restauracionForzada = true;
lecturas = 0;
escrituras.length = 0;
const resultadoFuera = api.guardarRestauracionIa(false);
const trasGuardarFuera = {
  resultado: resultadoFuera,
  lecturas,
  escrituras: escrituras.slice(),
  flagForzado: espacioForzado.estado.restauracionForzada,
  flagLibre: espacioLibre.estado.restauracionForzada,
};
process.stdout.write(JSON.stringify({
  trasGuardarForzado, trasActiva, trasGuardarFuera,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasGuardarForzado": {
            "resultado": {"rechazo": "restauracion_forzada"},
            "esRechazo": True,
            "lecturas": 1,
            "escrituras": 0,
            "flagForzado": True,
            "flagLibre": False,
        },
        "trasActiva": {
            "activa": True,
            "lecturas": 1,
            "flagForzado": True,
            "flagLibre": False,
        },
        "trasGuardarFuera": {
            "resultado": True,
            "lecturas": 1,
            "escrituras": [["vie_restauracion_ia", "0"]],
            "flagForzado": False,
            "flagLibre": False,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_pendientes_sellados_no_lanzan_y_no_duplican():
    script = r"""
const listeners = {};
const depuraciones = [];
console.debug = (...args) => depuraciones.push(args.length);

function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

global.window = crearVentana();
global.document = {};
global.localStorage = {
  getItem() { return "0"; },
  setItem() {},
  removeItem() {},
};
const espacio = {
  estado: { restauracionForzada: false },
  manejadorPagehide: null,
  manejadorPageshow: null,
  manejadorPopstate: null,
  manejadorHashchange: null,
  manejadorVisibilitychange: null,
  manejadoresPendientes: Object.freeze({
    pagehide: Object.freeze([]),
  }),
};
global.window.__vieRestauracionBarras = espacio;
const ruta = require.resolve("./app/static/js/restauracion_barras.js");
delete require.cache[ruta];
const api = require(ruta);
const conteo = () => ({
  pagehide: (listeners.pagehide || []).length,
  pageshow: (listeners.pageshow || []).length,
  popstate: (listeners.popstate || []).length,
  hashchange: (listeners.hashchange || []).length,
  visibilitychange: (listeners.visibilitychange || []).length,
});
const trasPrimera = {
  mismoEspacio: global.window.__vieRestauracionBarras === espacio,
  listeners: conteo(),
  depuro: depuraciones.length > 0,
  forzada: api.forzarRestauracionIa(true),
};
delete require.cache[ruta];
require(ruta);
const trasReevaluar = {
  mismoEspacio: global.window.__vieRestauracionBarras === espacio,
  listeners: conteo(),
  depuro: depuraciones.length > 0,
};
process.stdout.write(JSON.stringify({ trasPrimera, trasReevaluar }));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasPrimera": {
            "mismoEspacio": True,
            "listeners": {
                "pagehide": 1,
                "pageshow": 1,
                "popstate": 1,
                "hashchange": 1,
                "visibilitychange": 1,
            },
            "depuro": True,
            "forzada": True,
        },
        "trasReevaluar": {
            "mismoEspacio": True,
            "listeners": {
                "pagehide": 1,
                "pageshow": 1,
                "popstate": 1,
                "hashchange": 1,
                "visibilitychange": 1,
            },
            "depuro": True,
        },
    }


def test_guardar_restauracion_ia_contrato_forzado_y_controlador_omite():
    codigo = Path("app/static/js/configuracion_camara.js").read_text(encoding="utf-8")
    assert "if (!checkbox || checkbox.disabled || restauracionForzadaActiva()) return false;" in codigo
    assert "if (restauracion && !restauracionForzada && !restauracion.disabled" in codigo

    script = r"""
const listeners = {};
const store = new Map([["vie_restauracion_ia", "0"]]);
const escrituras = [];

global.window = {
  location: { pathname: "/developer" },
  addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
  removeEventListener(tipo, fn) {
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
};
global.document = {};
global.localStorage = {
  getItem(clave) { return store.has(clave) ? store.get(clave) : null; },
  setItem(clave, valor) {
    escrituras.push([clave, String(valor)]);
    store.set(clave, String(valor));
  },
  removeItem(clave) { store.delete(clave); },
};
const api = require("./app/static/js/restauracion_barras.js");
const forzado = api.forzarRestauracionIa(true);
const forzadaAntes = api.restauracionForzadaActiva();
let guardoControlador = false;
if (!forzadaAntes) {
  guardoControlador = api.guardarRestauracionIa(false);
}
const guardarForzadoTrue = api.guardarRestauracionIa(true);
const guardarForzadoFalse = api.guardarRestauracionIa(false);
const sigueActiva = api.restauracionIaActiva();
const flagTrasGuardar = global.window.__vieRestauracionBarras
  .estado.restauracionForzada;
const escriturasForzado = escrituras.length;
const liberada = api.forzarRestauracionIa(false);
const guardarNormalFalse = api.guardarRestauracionIa(false);
const activaFinal = api.restauracionIaActiva();
const rechazoForzado = {
  constante: api.RECHAZO_RESTAURACION_FORZADA,
  congelado: Object.isFrozen(api.RECHAZO_RESTAURACION_FORZADA),
  identidad: guardarForzadoFalse === api.RECHAZO_RESTAURACION_FORZADA,
  noEsNull: guardarForzadoFalse !== null,
  esRechazo: api.esRechazoRestauracionForzada(guardarForzadoFalse),
  noConfundeFalso: guardarForzadoFalse !== false
    && !api.esRechazoRestauracionForzada(false),
  noConfundeNull: !api.esRechazoRestauracionForzada(null),
  noConfundeObjeto: !api.esRechazoRestauracionForzada({
    rechazo: "restauracion_forzada",
  }),
  noConfundeExito: !api.esRechazoRestauracionForzada(guardarForzadoTrue)
    && !api.esRechazoRestauracionForzada(guardarNormalFalse),
};
process.stdout.write(JSON.stringify({
  forzado,
  forzadaAntes,
  guardoControlador,
  guardarForzadoTrue,
  guardarForzadoFalse,
  sigueActiva,
  flagTrasGuardar,
  escriturasForzado,
  liberada,
  guardarNormalFalse,
  activaFinal,
  escrituras,
  rechazoForzado,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "forzado": True,
        "forzadaAntes": True,
        "guardoControlador": False,
        "guardarForzadoTrue": True,
        "guardarForzadoFalse": {"rechazo": "restauracion_forzada"},
        "sigueActiva": True,
        "flagTrasGuardar": True,
        "escriturasForzado": 0,
        "liberada": False,
        "guardarNormalFalse": True,
        "activaFinal": False,
        "escrituras": [["vie_restauracion_ia", "0"]],
        "rechazoForzado": {
            "constante": {"rechazo": "restauracion_forzada"},
            "congelado": True,
            "identidad": True,
            "noEsNull": True,
            "esRechazo": True,
            "noConfundeFalso": True,
            "noConfundeNull": True,
            "noConfundeObjeto": True,
            "noConfundeExito": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_reintenta_forzar_al_usar_camara_antes_de_load():
    script = r"""
const listeners = {};
const documentListeners = {};
const llamadas = [];
const estado = { forzado: false };

function instalarNavigator(mediaDevices) {
  try {
    Object.defineProperty(global, "navigator", {
      configurable: true,
      value: { mediaDevices },
    });
  } catch (err) {
    global.navigator.mediaDevices = mediaDevices;
  }
}

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    checked: false,
    hidden: false,
    disabled: false,
    value: "",
    textContent: "",
    _listeners: {},
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    addEventListener(tipo, fn) {
      (this._listeners[tipo] = this._listeners[tipo] || []).push(fn);
    },
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
    replaceChildren() {},
    play() { return Promise.resolve(); },
    pause() {},
    load() {},
    removeAttribute() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    readyState: "loading",
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

let resolverCamara = null;
const documento = crearDocumento();
const ventana = {
  location: { pathname: "/developer" },
  addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
  removeEventListener(tipo, fn) {
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
  EscaneoBarras: {
    crearLector() {
      return { detectar() { return Promise.resolve(null); }, liberar() {} };
    },
  },
  RestauracionBarras: {
    RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
    rutaEsDeveloper(ruta) { return this.RUTAS_DEVELOPER.includes(ruta); },
    restauracionForzadaActiva() { return estado.forzado; },
    forzarRestauracionIa(activo) {
      llamadas.push(activo);
      estado.forzado = Boolean(activo);
      return estado.forzado;
    },
  },
};
global.document = documento;
global.window = ventana;
global.localStorage = { getItem() { return null; }, setItem() {}, removeItem() {} };
instalarNavigator({
  getUserMedia() {
    return new Promise((resolve) => { resolverCamara = resolve; });
  },
});
const ruta = require.resolve("./app/static/js/modo_developer.js");
delete require.cache[ruta];
require(ruta);
// Se retira la API para que abrir la cámara antes de load instale la espera.
delete ventana.RestauracionBarras;
documento.getElementById("developer-consentimiento").checked = true;
const botonIniciar = documento.getElementById("developer-camara-iniciar");
botonIniciar._listeners.click[0]();
const trasClick = {
  eventoApi: (listeners["vie-restauracion-barras-lista"] || []).length,
  load: (listeners.load || []).length,
  domContentLoaded: (documentListeners.DOMContentLoaded || []).length,
  pageshow: (listeners.pageshow || []).length,
  registroActivo: Boolean(
    ventana.__vieModoDeveloper
    && ventana.__vieModoDeveloper.esperaApi
    && ventana.__vieModoDeveloper.esperaApi.activa === true
  ),
};
resolverCamara({
  getTracks() { return []; },
  getVideoTracks() { return []; },
});
(async () => {
  await new Promise((resolve) => setImmediate(resolve));
  const trasResolver = {
    eventoApi: (listeners["vie-restauracion-barras-lista"] || []).length,
    load: (listeners.load || []).length,
    domContentLoaded: (documentListeners.DOMContentLoaded || []).length,
    pageshow: (listeners.pageshow || []).length,
  };
  process.stdout.write(JSON.stringify({ trasClick, trasResolver }) + "\n", () => process.exit(0));
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasClick": {
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
            "registroActivo": True,
        },
        "trasResolver": {
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "pageshow": 1,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_espera_api_retirada_parcial_conserva_reintento():
    script = r"""
const listeners = {};
const documentListeners = {};
const llamadas = [];
const estado = { forzado: false };
let fallarRetiroLoad = true;
const fnApiVieja = () => {};
const fnLoadVieja = () => {};
const fnDocVieja = () => {};
listeners.load = [fnLoadVieja];

const documento = {
  documentElement: { lang: "es-CO" },
  activeElement: null,
  getElementById() {
    return {
      dataset: {},
      children: [],
      rows: [],
      classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
      getAttribute() { return ""; },
      setAttribute() {},
      removeAttribute() {},
      addEventListener() {},
      removeEventListener() {},
      querySelector() { return null; },
      querySelectorAll() { return []; },
      closest() { return null; },
      appendChild() {},
      insertBefore() {},
      remove() {},
      replaceWith() {},
      contains() { return false; },
      focus() {},
      replaceChildren() {},
    };
  },
  createElement() {
    return {
      dataset: {},
      children: [],
      rows: [],
      classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
      getAttribute() { return ""; },
      setAttribute() {},
      removeAttribute() {},
      addEventListener() {},
      removeEventListener() {},
      querySelector() { return null; },
      querySelectorAll() { return []; },
      closest() { return null; },
      appendChild() {},
      insertBefore() {},
      remove() {},
      replaceWith() {},
      contains() { return false; },
      focus() {},
      replaceChildren() {},
    };
  },
  createTextNode(texto) { return { textContent: texto }; },
  addEventListener(tipo, fn) {
    (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
  },
  removeEventListener(tipo, fn) {
    const lista = documentListeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
};
const ventana = {
  location: { pathname: "/developer" },
  addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
  removeEventListener(tipo, fn) {
    if (tipo === "load" && fallarRetiroLoad) {
      throw new Error("remove load bloqueado");
    }
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
};
const espacio = {
  manejadores: { pageshow: null, pagehide: null },
  pendientes: {},
  esperaApi: {
    eventoApi: "vie-restauracion-barras-lista",
    apiLista: fnApiVieja,
    load: fnLoadVieja,
    domContentLoaded: fnDocVieja,
    instalados: { apiLista: false, load: true, domContentLoaded: false },
    activa: false,
  },
};
ventana.__vieModoDeveloper = espacio;
global.document = documento;
global.window = ventana;
const ruta = require.resolve("./app/static/js/modo_developer.js");
delete require.cache[ruta];
require(ruta);
const registro = espacio.esperaApi;
const trasRetiradaParcial = {
  activa: Boolean(registro && registro.activa === true),
  apiListener: (listeners["vie-restauracion-barras-lista"] || []).length,
  loadListener: (listeners.load || []).length,
  docListener: (documentListeners.DOMContentLoaded || []).length,
  apiRefNueva: Boolean(registro && registro.apiLista !== fnApiVieja),
  loadRefConservada: Boolean(registro && registro.load === fnLoadVieja),
  instalados: Boolean(
    registro && registro.instalados
    && registro.instalados.apiLista === true
    && registro.instalados.load === true
    && registro.instalados.domContentLoaded === true
  ),
};
fallarRetiroLoad = false;
ventana.RestauracionBarras = {
  RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
  rutaEsDeveloper(ruta) { return this.RUTAS_DEVELOPER.includes(ruta); },
  restauracionForzadaActiva() { return estado.forzado; },
  forzarRestauracionIa(activo) {
    llamadas.push(activo);
    estado.forzado = Boolean(activo);
    return estado.forzado;
  },
};
for (const fn of (listeners["vie-restauracion-barras-lista"] || []).slice()) {
  fn({ type: "vie-restauracion-barras-lista" });
}
const trasEventoApi = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  apiListener: (listeners["vie-restauracion-barras-lista"] || []).length,
  loadListener: (listeners.load || []).length,
  docListener: (documentListeners.DOMContentLoaded || []).length,
  registroEliminado: !Object.prototype.hasOwnProperty.call(espacio, "esperaApi"),
};
process.stdout.write(JSON.stringify({ trasRetiradaParcial, trasEventoApi }));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasRetiradaParcial": {
            "activa": True,
            "apiListener": 1,
            "loadListener": 1,
            "docListener": 1,
            "apiRefNueva": True,
            "loadRefConservada": True,
            "instalados": True,
        },
        "trasEventoApi": {
            "llamadas": 1,
            "forzado": True,
            "apiListener": 0,
            "loadListener": 0,
            "docListener": 0,
            "registroEliminado": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_alta_parcial_pageshow_conserva_pendiente_y_reintenta():
    script = r"""
const listeners = {};
const documentListeners = {};
let fallarAltaPageshow = true;
let removePageshowNoOp = true;
let intentosAltaPageshow = 0;

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    removeAttribute() {},
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
    replaceChildren() {},
  };
}

function crearDocumento() {
  const elementos = new Map();
  return {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}

const ventana = {
  location: { pathname: "/developer" },
  addEventListener(tipo, fn) {
    if (tipo === "pageshow") {
      intentosAltaPageshow += 1;
      (listeners[tipo] = listeners[tipo] || []).push(fn);
      if (fallarAltaPageshow) {
        throw new Error("pageshow parcial");
      }
      return;
    }
    (listeners[tipo] = listeners[tipo] || []).push(fn);
  },
  removeEventListener(tipo, fn) {
    if (tipo === "pageshow" && removePageshowNoOp) return;
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
};
global.document = crearDocumento();
global.window = ventana;
const ruta = require.resolve("./app/static/js/modo_developer.js");
delete require.cache[ruta];
require(ruta);
const espacio = ventana.__vieModoDeveloper;
const pendientesDe = (tipo) => {
  const valor = espacio.pendientes
    ? espacio.pendientes[tipo]
    : null;
  return Array.isArray(valor) ? valor : [];
};
const parcialPrimero = (listeners.pageshow || [])[0];
const trasPrimera = {
  pageshow: (listeners.pageshow || []).length,
  pendienteConservado: pendientesDe("pageshow").indexOf(parcialPrimero) >= 0,
  sinPropiedad: !espacio.manejadores.pageshow,
};
delete require.cache[ruta];
require(ruta);
const parcialSegundo = (listeners.pageshow || [])[1];
const trasSegunda = {
  pageshow: (listeners.pageshow || []).length,
  primerPendienteConservado: pendientesDe("pageshow").indexOf(parcialPrimero) >= 0,
  segundoRegistrado: Boolean(
    parcialSegundo
    && parcialSegundo !== parcialPrimero
    && pendientesDe("pageshow").indexOf(parcialSegundo) >= 0
  ),
  sinDuplicados: new Set(pendientesDe("pageshow")).size
    === pendientesDe("pageshow").length,
};
removePageshowNoOp = false;
fallarAltaPageshow = false;
delete require.cache[ruta];
require(ruta);
const pageshowFinal = (listeners.pageshow || []).slice();
const trasRecuperar = {
  pageshow: pageshowFinal.length,
  manejadorUnico: pageshowFinal.length === 1
    && pageshowFinal[0] === espacio.manejadores.pageshow
    && pageshowFinal[0] !== parcialPrimero
    && pageshowFinal[0] !== parcialSegundo,
  pendientesLimpiados: pendientesDe("pageshow").length === 0,
  pagehide: (listeners.pagehide || []).length,
  intentosAltaPageshow,
};
process.stdout.write(JSON.stringify({ trasPrimera, trasSegunda, trasRecuperar }));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasPrimera": {
            "pageshow": 1,
            "pendienteConservado": True,
            "sinPropiedad": True,
        },
        "trasSegunda": {
            "pageshow": 2,
            "primerPendienteConservado": True,
            "segundoRegistrado": True,
            "sinDuplicados": True,
        },
        "trasRecuperar": {
            "pageshow": 1,
            "manejadorUnico": True,
            "pendientesLimpiados": True,
            "pagehide": 1,
            "intentosAltaPageshow": 3,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_camara_recalcula_api_tras_await():
    script = r"""
const ruta = require.resolve("./app/static/js/modo_developer.js");

function instalarNavigator(mediaDevices) {
  try {
    Object.defineProperty(global, "navigator", {
      configurable: true,
      value: { mediaDevices },
    });
  } catch (err) {
    global.navigator.mediaDevices = mediaDevices;
  }
}

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    checked: false,
    hidden: false,
    disabled: false,
    value: "",
    textContent: "",
    _listeners: {},
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
    addEventListener(tipo, fn) {
      (this._listeners[tipo] = this._listeners[tipo] || []).push(fn);
    },
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    appendChild() {},
    insertBefore() {},
    remove() {},
    replaceWith() {},
    contains() { return false; },
    focus() {},
    replaceChildren() {},
    play() { return Promise.resolve(); },
    pause() {},
    load() {},
    removeAttribute() {},
  };
}

function crearEntorno() {
  const listeners = {};
  const documentListeners = {};
  const llamadas = [];
  const estado = { forzado: false };
  const elementos = new Map();
  const documento = {
    documentElement: { lang: "es-CO" },
    activeElement: null,
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, crearElemento());
      return elementos.get(id);
    },
    createElement() { return crearElemento(); },
    createTextNode(texto) { return { textContent: texto }; },
    addEventListener(tipo, fn) {
      (documentListeners[tipo] = documentListeners[tipo] || []).push(fn);
    },
    removeEventListener(tipo, fn) {
      const lista = documentListeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
  const ventana = {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
    EscaneoBarras: {
      crearLector() {
        return { detectar() { return Promise.resolve(null); }, liberar() {} };
      },
    },
  };
  let resolverCamara = null;
  const mediaDevices = {
    getUserMedia() {
      return new Promise((resolve) => { resolverCamara = resolve; });
    },
  };
  const crearApi = (nombre, esLista) => ({
    RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
    rutaEsDeveloper(r) { return this.RUTAS_DEVELOPER.includes(r); },
    restauracionForzadaActiva() { return estado.forzado; },
    forzarRestauracionIa(activo) {
      llamadas.push(nombre);
      if (!esLista()) return false;
      estado.forzado = Boolean(activo);
      return estado.forzado;
    },
  });
  return {
    listeners, documentListeners, llamadas, estado, documento, ventana,
    mediaDevices, crearApi,
    resolver(stream) { resolverCamara(stream); },
  };
}

function foto(entorno) {
  return {
    llamadas: entorno.llamadas.slice(),
    forzado: entorno.estado.forzado,
    eventoApi: (entorno.listeners["vie-restauracion-barras-lista"] || []).length,
    load: (entorno.listeners.load || []).length,
    domContentLoaded: (entorno.documentListeners.DOMContentLoaded || []).length,
    registroActivo: Boolean(
      entorno.ventana.__vieModoDeveloper
      && entorno.ventana.__vieModoDeveloper.esperaApi
      && entorno.ventana.__vieModoDeveloper.esperaApi.activa === true
    ),
  };
}

const stream = { getTracks() { return []; }, getVideoTracks() { return []; } };

async function ejecutar(modo) {
  const entorno = crearEntorno();
  let listo = false;
  if (modo === "presenteLuegoLista") {
    entorno.ventana.RestauracionBarras = entorno.crearApi("a1", () => listo);
  } else if (modo === "cambiaApi") {
    entorno.ventana.RestauracionBarras = entorno.crearApi("a1", () => false);
  }
  global.document = entorno.documento;
  global.window = entorno.ventana;
  global.localStorage = { getItem() { return null; }, setItem() {}, removeItem() {} };
  instalarNavigator(entorno.mediaDevices);
  delete require.cache[ruta];
  require(ruta);
  entorno.documento.getElementById("developer-consentimiento").checked = true;
  const botonIniciar = entorno.documento.getElementById("developer-camara-iniciar");
  botonIniciar._listeners.click[0]();
  if (modo === "presenteLuegoLista") {
    listo = true;
  } else if (modo === "cambiaApi") {
    entorno.ventana.RestauracionBarras = entorno.crearApi("a2", () => true);
  }
  entorno.resolver(stream);
  await new Promise((resolve) => setImmediate(resolve));
  return foto(entorno);
}

(async () => {
  const resultados = {
    presenteLuegoLista: await ejecutar("presenteLuegoLista"),
    cambiaApi: await ejecutar("cambiaApi"),
    ausente: await ejecutar("ausente"),
  };
  process.stdout.write(JSON.stringify(resultados) + "\n", () => process.exit(0));
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "presenteLuegoLista": {
            "llamadas": ["a1", "a1", "a1"],
            "forzado": True,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "registroActivo": False,
        },
        "cambiaApi": {
            "llamadas": ["a1", "a1", "a2"],
            "forzado": True,
            "eventoApi": 0,
            "load": 0,
            "domContentLoaded": 0,
            "registroActivo": False,
        },
        "ausente": {
            "llamadas": [],
            "forzado": False,
            "eventoApi": 1,
            "load": 1,
            "domContentLoaded": 1,
            "registroActivo": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_pendientes_lecturas_puras_no_escriben():
    script = r"""
const listeners = {};
function crearVentana() {
  return {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
}
global.window = crearVentana();
global.document = {};
global.localStorage = { getItem() { return "0"; }, setItem() {}, removeItem() {} };
const pendienteViejo = () => {};
const ruta = require.resolve("./app/static/js/restauracion_barras.js");
const api = require(ruta);
const crearEspacioNuevo = () => ({
  estado: { restauracionForzada: false },
  manejadorPagehide: null,
  manejadorPageshow: null,
  manejadorPopstate: null,
  manejadorHashchange: null,
  manejadorVisibilitychange: null,
  manejadoresPendientes: {},
});
const crearEspacioConLectura = (escrituras) => {
  const coleccion = {};
  Object.defineProperty(coleccion, "pagehide", {
    configurable: true,
    enumerable: true,
    get() { return pendienteViejo; },
    set() { escrituras.push("pagehide"); },
  });
  const espacio = crearEspacioNuevo();
  espacio.manejadoresPendientes = coleccion;
  return espacio;
};
const medicionesRetiro = [];
for (let i = 0; i < 3; i += 1) {
  const escrituras = [];
  global.window.__vieRestauracionBarras = crearEspacioConLectura(escrituras);
  // La normalización inicial del espacio de destino puede escribir una vez;
  // a partir de aquí la retirada del namespace anterior solo debe leer.
  escrituras.length = 0;
  global.window.__vieRestauracionBarras = crearEspacioNuevo();
  medicionesRetiro.push(escrituras.slice());
}
const trasReemplazos = {
  medicionesRetiro,
  forzada: api.forzarRestauracionIa(true),
  forzadaActiva: api.restauracionForzadaActiva(),
};
delete require.cache[ruta];
const apiReevaluada = require(ruta);
const trasReevaluar = {
  medicionesRetiro,
  forzadaActiva: apiReevaluada.restauracionForzadaActiva(),
};
process.stdout.write(JSON.stringify({ trasReemplazos, trasReevaluar }));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasReemplazos": {
            "medicionesRetiro": [[], [], []],
            "forzada": True,
            "forzadaActiva": True,
        },
        "trasReevaluar": {
            "medicionesRetiro": [[], [], []],
            "forzadaActiva": True,
        },
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_pendientes_no_mutan_persistido_si_falla_guardado():
    script = r"""
const listeners = {};
let fallarRemove = false;
const ventana = {
  location: { pathname: "/developer" },
  addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
  removeEventListener(tipo, fn) {
    if (fallarRemove) throw new Error("remove bloqueado");
    const lista = listeners[tipo] || [];
    const indice = lista.indexOf(fn);
    if (indice >= 0) lista.splice(indice, 1);
  },
};
global.window = ventana;
global.document = {};
global.localStorage = { getItem() { return "0"; }, setItem() {}, removeItem() {} };
const ruta = require.resolve("./app/static/js/restauracion_barras.js");
require(ruta);
const pendientePrevio = () => {};
const fallido = () => {};
const otro = () => {};
const handlerInicial = (listeners.pagehide || [])[0];

function crearEspacio(manejadorPagehide, coleccion) {
  return {
    estado: { restauracionForzada: false },
    manejadorPagehide,
    manejadorPageshow: null,
    manejadorPopstate: null,
    manejadorHashchange: null,
    manejadorVisibilitychange: null,
    manejadoresPendientes: coleccion,
  };
}

function crearColeccionNoEscribible(valor) {
  const coleccion = {};
  Object.defineProperty(coleccion, "pagehide", {
    configurable: false,
    writable: false,
    value: valor,
  });
  return coleccion;
}

function crearArregloVigilado(valores) {
  const mutaciones = [];
  const objetivo = valores.slice();
  const proxy = new Proxy(objetivo, {
    set(destino, prop, valor) {
      mutaciones.push("set:" + String(prop));
      destino[prop] = valor;
      return true;
    },
    deleteProperty(destino, prop) {
      mutaciones.push("delete:" + String(prop));
      return Reflect.deleteProperty(destino, prop);
    },
    defineProperty(destino, prop, descriptor) {
      mutaciones.push("define:" + String(prop));
      return Reflect.defineProperty(destino, prop, descriptor);
    },
  });
  return { proxy, mutaciones };
}

// Alta sobre entrada no limpia (función suelta) con propiedad no escribible:
// no se persiste nada y la entrada previa queda intacta.
fallarRemove = true;
const coleccionFuncion = crearColeccionNoEscribible(pendientePrevio);
const espacioFuncion = crearEspacio(null, coleccionFuncion);
ventana.__vieRestauracionBarras = espacioFuncion;
const trasAgregarFuncion = {
  valorSigueFuncion: coleccionFuncion.pagehide === pendientePrevio,
  noEsArreglo: !Array.isArray(coleccionFuncion.pagehide),
  refActual: espacioFuncion.manejadorPagehide === handlerInicial,
};

// Alta sobre arreglo persistido con propiedad no escribible: al fallar el
// guardado la lista previa queda intacta y la referencia compartida no se
// muta en ningún momento.
const arregloAlta = crearArregloVigilado([pendientePrevio]);
const coleccionAlta = crearColeccionNoEscribible(arregloAlta.proxy);
const espacioAlta = crearEspacio(null, coleccionAlta);
ventana.__vieRestauracionBarras = espacioAlta;
const listaAlta = coleccionAlta.pagehide;
const trasAgregarArreglo = {
  largo: listaAlta.length,
  conservaPrevio: listaAlta[0] === pendientePrevio,
  mutaciones: arregloAlta.mutaciones.slice(),
  refActual: espacioAlta.manejadorPagehide === handlerInicial,
};

// Retiro sobre arreglo persistido con propiedad no escribible: cada fallo de
// guardado deja la lista compartida intacta, sin perder ni reordenar.
fallarRemove = false;
const arregloQuitar = crearArregloVigilado([fallido, otro]);
const coleccionQuitar = crearColeccionNoEscribible(arregloQuitar.proxy);
const espacioQuitar = crearEspacio(null, coleccionQuitar);
ventana.__vieRestauracionBarras = espacioQuitar;
const espacioDestino = crearEspacio(null, {});
ventana.__vieRestauracionBarras = espacioDestino;
const listaQuitar = coleccionQuitar.pagehide;
const trasQuitarFallido = {
  largo: listaQuitar.length,
  conservaOrden: listaQuitar[0] === fallido && listaQuitar[1] === otro,
  mutaciones: arregloQuitar.mutaciones.slice(),
};
process.stdout.write(JSON.stringify({
  trasAgregarFuncion,
  trasAgregarArreglo,
  trasQuitarFallido,
}));
"""
    r = subprocess.run(
        ["node", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    datos = json.loads(r.stdout.strip().splitlines()[-1])
    assert datos == {
        "trasAgregarFuncion": {
            "valorSigueFuncion": True,
            "noEsArreglo": True,
            "refActual": True,
        },
        "trasAgregarArreglo": {
            "largo": 1,
            "conservaPrevio": True,
            "mutaciones": [],
            "refActual": True,
        },
        "trasQuitarFallido": {
            "largo": 2,
            "conservaOrden": True,
            "mutaciones": [],
        },
    }


def test_superadmin_no_puede_habilitar_superadmin_y_da_404_generico(client, entorno):
    _login_super(client, entorno)
    _, super_id = entorno["crear_superadmin"]()
    r = _enseñar(client, super_id, True)
    assert r.status_code == 400
    r = client.patch(
        "/api/plataforma/developer",
        json={"username": "no_existe_dev", "conjunto_codigo": "test", "habilitado": True},
    )
    assert r.status_code == 404
    assert "no_existe_dev" not in r.text


def test_guardar_captura_guarda_metadatos_y_no_escribe_en_el_servidor(client, entorno):
    username, user_id = entorno["crear_usuario"]("cap")
    _login_super(client, entorno)
    assert _enseñar(client, user_id, True).status_code == 200
    client.get("/logout")
    login(client, username)

    r = client.post("/api/developer/capturas", data=_payload())
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["ok"] is True and datos["creada"] is True
    captura = datos["captura"]
    uuid = captura["uuid"]
    assert captura["label"] == ETIQUETA
    assert captura["label_status"] == "pendiente_confirmacion"
    assert captura["email_status"] == "no_enviado"
    assert captura["has_video"] is True
    assert captura["video_mime"] == "video/webm"
    assert captura["video_size"] == len(WEBM)
    assert captura["sha256"] == hashlib.sha256(WEBM).hexdigest()
    assert captura["video_archivo"] == f"captura-{uuid}.webm"
    assert captura["json_archivo"] == f"captura-{uuid}.json"
    assert captura["label_confidence"] == 1.0
    assert captura["label_notes"] == "Guía sostenida frente a la cámara"
    assert captura["recorte"] == {"inicio_ms": 200, "fin_ms": 1200}

    sidecar = datos["sidecar"]
    assert sidecar["schema_version"] == "1.0"
    assert sidecar["capture"]["uuid"] == uuid
    assert sidecar["capture"]["label"] == ETIQUETA
    assert sidecar["capture"]["video"]["file"] == captura["video_archivo"]
    assert sidecar["capture"]["video"]["sha256"] == captura["sha256"]
    assert sidecar["capture"]["video"]["bytes"] == len(WEBM)
    assert sidecar["capture"]["account"]["username"] == username
    assert sidecar["capture"]["modelos"][0]["arch"] == "Restaurador1D"
    assert sidecar["capture"]["label_notes"] == "Guía sostenida frente a la cámara"
    assert sidecar["capture"]["label_confidence"] == 1.0
    assert sidecar["capture"]["recorte"] == {"inicio_ms": 200, "fin_ms": 1200}
    assert sidecar["capture"]["metadata"]["ancho"] == 640
    camara = sidecar["capture"]["metadata"]["camara"]
    assert camara["device_id"] == "camara-qa-1"
    assert camara["etiqueta"] == "Webcam QA"
    assert camara["ancho_px"] == 640 and camara["alto_px"] == 480
    assert camara["fps"] == 30
    assert camara["capacidades"]["ancho"] == {"min": 320.0, "max": 1920.0}
    assert camara["capacidades"]["facing_modes"] == ["environment"]
    assert "ignorado" not in camara
    assert sidecar["capture"]["duration_ms"] == 1500
    assert len(sidecar["logs"]) == 2

    # El servidor no recibe ni escribe el video; la base guarda solo el sidecar.
    assert list(Path(entorno["dir"]).iterdir()) == []
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert fila.video_key is None and fila.sidecar_key == ""
        assert json.loads(fila.logs_json) == sidecar["logs"]
        assert json.loads(fila.metadata_json)["ancho"] == 640

    # Mismo usuario, mismo video y etiqueta: idempotente, sin fila nueva.
    r2 = client.post("/api/developer/capturas", data=_payload())
    assert r2.status_code == 200
    assert r2.json()["creada"] is False
    assert r2.json()["captura"]["uuid"] == uuid
    with SessionLocal() as db:
        assert db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).count() == 1

    # El JSON se regenera desde la base; el video ya no se sirve desde el servidor.
    r = client.get(f"/api/developer/capturas/{uuid}/json")
    assert r.status_code == 200
    assert r.headers["content-disposition"] == (
        f'attachment; filename="captura-{uuid}.json"'
    )
    assert json.loads(r.content)["capture"]["uuid"] == uuid
    assert client.get(f"/api/developer/capturas/{uuid}/video").status_code == 404

    # Otro developer no puede ver ni enviar la captura.
    otro, _ = entorno["crear_usuario"]("otro")
    with SessionLocal() as db:
        db.query(User).filter(User.username == otro).update({"developer_mode": True})
        db.commit()
    client.get("/logout")
    login(client, otro)
    assert client.get(f"/api/developer/capturas/{uuid}/json").status_code == 404
    assert _enviar(client, uuid).status_code == 404


def test_validaciones_de_entrada_y_video_al_enviar(client, entorno):
    username, user_id = entorno["crear_usuario"]("val")
    _login_super(client, entorno)
    _enseñar(client, user_id, True)
    client.get("/logout")
    login(client, username)

    def post(**cambios):
        return client.post("/api/developer/capturas", data=_payload(**cambios))

    assert post(label="../malo").status_code == 400
    assert post(label="abc").status_code == 400
    assert post(consentimiento="0").status_code == 400
    assert post(confirmacion_etiqueta="0").status_code == 400
    assert post(confianza_etiqueta="muy_alta").status_code == 400
    assert post(notas_etiqueta="x" * 501).status_code == 400
    assert post(logs="no-json").status_code == 400
    assert post(logs=json.dumps([{"t": 1}] * 2501)).status_code == 400
    assert post(duracion_ms="60001").status_code == 400
    assert post(metadata="no-json").status_code == 400
    assert post(video_sha256="xyz").status_code == 400
    assert post(video_mime="image/png").status_code == 400
    assert post(video_size="abc").status_code == 400
    assert post(video_size="0").status_code == 400
    assert post(video_size="0010").status_code == 400
    assert post(video_sha256="").status_code == 400
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(modo_developer, "MAX_VIDEO_BYTES", 64)
        r = post(video_size="65")
        assert r.status_code == 413
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(modo_developer, "MAX_SIDECAR_BYTES", 64)
        assert post().status_code == 400

    # Una captura solo logs omite los campos de video y rechaza un cuerpo de video.
    r = client.post("/api/developer/capturas", data=_sin_video(_payload()))
    assert r.status_code == 200, r.text
    assert r.json()["captura"]["has_video"] is False
    assert r.json()["sidecar"]["capture"]["video"] is None
    assert _enviar(client, r.json()["captura"]["uuid"], WEBM).status_code == 400

    # El contenido real se valida al enviar, en memoria y sin escribir archivos.
    r = client.post("/api/developer/capturas", data=_payload())
    uuid = r.json()["captura"]["uuid"]
    assert _enviar(client, uuid, None).status_code == 400
    assert _enviar(client, uuid, b"no-es-video").status_code == 400
    assert _enviar(client, uuid, WEBM + b"cambio").status_code == 400
    assert _enviar(client, uuid, b"").status_code == 400
    r_mp4 = client.post(
        "/api/developer/capturas",
        data=_payload(label="JTC000282490062", video_mime="video/mp4"),
    )
    assert r_mp4.status_code == 200, r_mp4.text
    assert _enviar(client, r_mp4.json()["captura"]["uuid"], WEBM).status_code == 400
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(modo_developer, "MAX_VIDEO_BYTES", 64)
        assert _enviar(client, uuid, WEBM).status_code == 413
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert fila.email_status == "no_enviado"
    assert list(Path(entorno["dir"]).iterdir()) == []


def test_no_expone_configuracion_de_carpeta_del_servidor(client, entorno):
    _login_super(client, entorno)
    html = client.get("/plataforma").text
    assert "material_dir" not in html
    assert 'data-accion="developer-directorio"' not in html
    r = client.patch(
        "/api/plataforma/developer/config",
        json={"material_dir": str(entorno["dir"])},
    )
    assert r.status_code in (404, 405)


def test_envio_a_soporte_con_adjuntos_y_reintento_idempotente(client, entorno, correo):
    username, user_id = entorno["crear_usuario"]("mail")
    _login_super(client, entorno)
    _enseñar(client, user_id, True)
    client.get("/logout")
    login(client, username)
    r = client.post("/api/developer/capturas", data=_payload())
    uuid = r.json()["captura"]["uuid"]

    r = _enviar(client, uuid)
    assert r.status_code == 200, r.text
    assert r.json()["email_status"] == "enviado"
    assert len(correo.envios) == 1
    envio = correo.envios[0]
    assert envio["destinatario"] == "soporte@vie-app.co"
    assert uuid[:8] in envio["asunto"] and ETIQUETA in envio["asunto"]
    assert envio["cabeceras"]["X-Vie-Capture-UUID"] == uuid
    assert ETIQUETA in envio["texto"] and "logs" in envio["texto"]
    assert "Cámara: Webcam QA" in envio["texto"]
    nombres = {adj["filename"]: adj for adj in envio["adjuntos"]}
    assert set(nombres) == {
        f"captura-{uuid}.webm",
        f"captura-{uuid}.json",
    }
    assert nombres[f"captura-{uuid}.webm"]["bytes"] == WEBM
    sidecar_enviado = json.loads(nombres[f"captura-{uuid}.json"]["bytes"])
    assert sidecar_enviado["capture"]["uuid"] == uuid
    assert sidecar_enviado["capture"]["video"]["sha256"] == hashlib.sha256(WEBM).hexdigest()
    assert len(sidecar_enviado["logs"]) == 2
    assert sidecar_enviado["capture"]["account"]["username"] == username
    assert sidecar_enviado["capture"]["account"]["role"] == "guarda"
    assert list(Path(entorno["dir"]).iterdir()) == []

    with SessionLocal() as db:
        captura = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert captura.email_status == "enviado"
        assert captura.email_enviado_at is not None
        assert captura.email_message_id
        assert captura.email_error is None

    # Reintento no reenvía; si el cliente manda el video, se drena sin duplicar.
    r2 = _enviar(client, uuid)
    assert r2.status_code == 200
    assert r2.json()["ya_enviado"] is True
    assert len(correo.envios) == 1

    # Un envío ya reclamado por otra petición no se duplica.
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        fila.email_status = "enviando"
        fila.updated_at = utcnow()
        db.commit()
    r3 = _enviar(client, uuid)
    assert r3.status_code == 409
    assert len(correo.envios) == 1

    # Un reclamo viejo (proceso caído) se puede retomar.
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        fila.email_status = "enviando"
        fila.updated_at = utcnow() - timedelta(minutes=70)
        db.commit()
    r4 = _enviar(client, uuid)
    assert r4.status_code == 200
    assert r4.json()["email_status"] == "enviado"
    assert len(correo.envios) == 2


def test_envio_smtp_no_configurado_y_error_se_preservan(client, entorno, correo):
    username, user_id = entorno["crear_usuario"]("smtp")
    _login_super(client, entorno)
    _enseñar(client, user_id, True)
    client.get("/logout")
    login(client, username)
    uuid = client.post("/api/developer/capturas", data=_payload()).json()["captura"]["uuid"]

    correo.configurado = False
    r = _enviar(client, uuid)
    assert r.status_code == 503
    with SessionLocal() as db:
        captura = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert captura.email_status == "no_configurado"
        assert captura.email_error is None

    correo.configurado = True
    correo.error = OSError("smtp caido")
    r = _enviar(client, uuid)
    assert r.status_code == 502
    with SessionLocal() as db:
        captura = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert captura.email_status == "error"
        assert "OSError" in (captura.email_error or "")

    correo.error = None
    r = _enviar(client, uuid)
    assert r.status_code == 200
    assert r.json()["email_status"] == "enviado"
    with SessionLocal() as db:
        captura = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert captura.email_status == "enviado"
        assert captura.email_error is None
    assert len(correo.envios) == 1


def test_purga_de_conjunto_limpia_capturas_de_la_base(client, entorno):
    _, conjunto_id = entorno["crear_conjunto"]()
    username, user_id = entorno["crear_usuario"]("purga", conjunto_id=conjunto_id)
    with SessionLocal() as db:
        user = db.get(User, user_id)
        user.conjunto = db.get(Conjunto, conjunto_id)
        captura, creada = modo_developer.guardar_captura(
            db,
            user,
            label=ETIQUETA,
            video_sha256=hashlib.sha256(WEBM).hexdigest(),
            video_mime="video/webm",
            video_size=len(WEBM),
            duracion_ms=1200,
            metadata_raw="{}",
            logs_raw="[]",
            consentimiento="1",
            confirmacion_etiqueta="1",
        )
        assert creada
        uuid = captura.uuid
        assert captura.video_key is None and captura.sidecar_key == ""
        db.commit()

    from app.pruebas_gratuitas import _purgar_datos_de_conjuntos

    with SessionLocal() as db:
        conteo, archivos = _purgar_datos_de_conjuntos(db, [conjunto_id], [user_id], [])
        db.commit()
        assert conteo["capturas_developer"] >= 1
        assert db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).count() == 0
    # La purga solo borra filas: no hay archivos del servidor que tocar y los
    # archivos locales del equipo no se alcanzan desde el servidor.
    assert archivos == []
    assert list(Path(entorno["dir"]).iterdir()) == []


def test_validar_metadata_camara_sanea():
    datos = modo_developer.validar_metadata(
        json.dumps(
            {
                "camara": {
                    "device_id": "a" * 200,
                    "etiqueta": "b" * 200,
                    "fps": -1,
                    "ancho_px": 999999,
                    "alto_px": "480",
                    "capacidades": {
                        "ancho": {"min": -1, "max": 9999999},
                        "facing_modes": ["x" * 50],
                    },
                }
            }
        ),
        1000,
    )
    camara = datos["camara"]
    assert len(camara["device_id"]) == 128
    assert len(camara["etiqueta"]) == 120
    assert camara["fps"] == 0
    assert camara["ancho_px"] == 0
    assert camara["alto_px"] == 480
    assert camara["capacidades"]["ancho"] == {"min": 0, "max": 0}
    assert camara["capacidades"]["facing_modes"] == ["x" * 24]
    assert modo_developer.validar_metadata("{}", 1000)["camara"] is None
    assert modo_developer.validar_metadata('{"camara": {}}', 1000)["camara"] is None
    assert modo_developer.validar_metadata('{"camara": {"otro": 1}}', 1000)["camara"] is None


def test_video_heredado_sin_sha_no_se_envia():
    captura = DeveloperCapture(sha256=None, video_size=0, video_key="viejo.webm")
    with pytest.raises(modo_developer.CapturaInvalida) as exc:
        modo_developer.validar_video_para_envio(captura, None)
    assert exc.value.clave == "error.api.developer_video_no_coincide"


def test_sidecar_conserva_la_identidad_de_la_captura(client, entorno):
    username, user_id = entorno["crear_usuario"]("rol")
    _login_super(client, entorno)
    _enseñar(client, user_id, True)
    client.get("/logout")
    login(client, username)
    uuid = client.post("/api/developer/capturas", data=_payload()).json()["captura"]["uuid"]
    with SessionLocal() as db:
        db.query(User).filter(User.id == user_id).update({"role": "admin"})
        db.commit()
    # Cambiar el rol invalida la cookie de sesión; se entra de nuevo con el rol nuevo.
    client.get("/logout")
    login(client, username)
    r = client.get(f"/api/developer/capturas/{uuid}/json")
    assert r.status_code == 200
    sidecar = json.loads(r.content)
    assert sidecar["capture"]["account"]["username"] == username
    assert sidecar["capture"]["account"]["role"] == "guarda"


def test_adaptador_email_adjunta_video_y_json(monkeypatch):
    capturado = {}

    class SMTPFalso:
        def __init__(self, host, puerto, timeout=15):
            self.host = host

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            pass

        def starttls(self, context=None):
            pass

        def login(self, *args):
            pass

        def send_message(self, mensaje, to_addrs=None):
            capturado["mensaje"] = mensaje
            capturado["to_addrs"] = to_addrs

    monkeypatch.setattr(recordatorios.smtplib, "SMTP", SMTPFalso)
    adaptador = recordatorios.AdaptadorEmail(
        host="smtp.example.com", remitente="avisos@example.com", tls=False
    )
    message_id = asyncio.run(
        adaptador.enviar_con_adjuntos(
            "soporte@vie-app.co",
            "[VIE Developer] Captura JTC000282490061 abc12345",
            "Cuerpo de prueba con JTC000282490061",
            [
                {"bytes": WEBM, "filename": "captura-abc12345.webm", "maintype": "video", "subtype": "webm"},
                {"bytes": b'{"capture": {}}', "filename": "captura-abc12345.json", "maintype": "application", "subtype": "json"},
            ],
            cabeceras={"X-Vie-Capture-UUID": "abc12345-0000-0000-0000-000000000000"},
        )
    )
    mensaje = capturado["mensaje"]
    assert capturado["to_addrs"] == ["soporte@vie-app.co"]
    assert mensaje["Message-ID"] == message_id
    assert mensaje["X-Vie-Capture-UUID"] == "abc12345-0000-0000-0000-000000000000"
    assert "JTC000282490061" in mensaje["Subject"]
    adjuntos = [parte for parte in mensaje.iter_attachments()]
    nombres = {parte.get_filename(): parte.get_payload(decode=True) for parte in adjuntos}
    assert nombres["captura-abc12345.webm"] == WEBM
    assert nombres["captura-abc12345.json"] == b'{"capture": {}}'


def test_plataforma_no_expone_carpeta_de_servidor(client, entorno):
    _login_super(client, entorno)
    html = client.get("/plataforma").text
    for clave in (
        "plataforma.developer_titulo",
        "plataforma.developer_habilitar",
        "plataforma.developer_lista_titulo",
    ):
        assert clave not in html
    assert "material_dir" not in html
    assert "equipo local" in html
    assert str(entorno["dir"]) not in html


def _cli_marcar_ingesta():
    ruta = Path(__file__).resolve().parents[1] / "scripts" / "marcar_captura_developer.py"
    spec = importlib.util.spec_from_file_location("marcar_captura_developer_test", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _captura_local_para_cli(client, entorno, tmp_path, *, con_video=True):
    username, user_id = entorno["crear_usuario"]("man")
    _login_super(client, entorno)
    assert _enseñar(client, user_id, True).status_code == 200
    client.get("/logout")
    login(client, username)
    payload = _payload() if con_video else _sin_video(_payload())
    r = client.post("/api/developer/capturas", data=payload)
    assert r.status_code == 200, r.text
    datos = r.json()
    sidecar = datos["sidecar"]
    uuid = datos["captura"]["uuid"]
    ruta_json = tmp_path / f"captura-{uuid}.json"
    ruta_json.write_text(json.dumps(sidecar, ensure_ascii=False, indent=2), encoding="utf-8")
    ruta_video = tmp_path / f"captura-{uuid}.webm" if con_video else None
    if ruta_video is not None:
        ruta_video.write_bytes(WEBM)
    return username, uuid, ruta_json, ruta_video


def test_cli_marcar_ingesta_manual_dry_run_aplica_y_conflicto(client, entorno, tmp_path, capsys):
    _, uuid, ruta_json, _ = _captura_local_para_cli(client, entorno, tmp_path)
    cli = _cli_marcar_ingesta()

    assert cli.main(["--json", str(ruta_json)]) == 0
    salida = capsys.readouterr().out
    assert "[dry-run]" in salida
    assert ETIQUETA in salida
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert fila.ingestado_at is None
        assert fila.ingested_from == "app"
        assert fila.email_status == "no_enviado"
        assert fila.label_status == "pendiente_confirmacion"

    assert cli.main(["--json", str(ruta_json), "--dataset-version", "2026-12-27.1"]) == 0
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert fila.ingestado_at is None

    assert cli.main(["--json", str(ruta_json), "--aplicar"]) == 0
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert fila.ingestado_at is not None
        assert fila.ingested_from == "manual"
        assert fila.dataset_version is None
        assert fila.email_status == "no_enviado"
        assert fila.label_status == "pendiente_confirmacion"
        assert fila.video_key is None and fila.sidecar_key == ""
        marca = fila.ingestado_at

    sidecar = json.loads(client.get(f"/api/developer/capturas/{uuid}/json").content)
    assert sidecar["capture"]["ingested_from"] == "manual"
    assert sidecar["capture"]["ingestado_at"] is not None
    listado = client.get("/api/developer/capturas").json()["capturas"]
    assert listado[0]["ingestado_at"] is not None
    assert listado[0]["ingested_from"] == "manual"

    assert cli.main(["--json", str(ruta_json), "--aplicar"]) == 0
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert fila.ingestado_at == marca

    assert cli.main(["--json", str(ruta_json), "--aplicar", "--dataset-version", "2026-12-27.1"]) == 2
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert fila.dataset_version is None

    assert cli.main([
        "--json", str(ruta_json), "--aplicar",
        "--dataset-version", "2026-12-27.1", "--forzar",
    ]) == 0
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert fila.dataset_version == "2026-12-27.1"
        assert fila.ingestado_at >= marca

    html = client.get("/developer").text
    assert "Base de datos" in html
    assert 'data-estado-ingesta="manual"' in html
    assert "Ingerida (manual)" in html


def test_cli_rechaza_video_alterado_y_no_escribe(client, entorno, tmp_path, capsys):
    _, uuid, ruta_json, ruta_video = _captura_local_para_cli(client, entorno, tmp_path)
    ruta_video.write_bytes(WEBM + b"x")
    cli = _cli_marcar_ingesta()
    assert cli.main(["--json", str(ruta_json), "--aplicar"]) == 2
    assert "no coincide" in capsys.readouterr().err
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert fila.ingestado_at is None


def test_cli_registra_fila_ausente_con_sidecar_validado(client, entorno, tmp_path, capsys):
    usuario, uuid, ruta_json, _ = _captura_local_para_cli(client, entorno, tmp_path)
    with SessionLocal() as db:
        db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).delete()
        db.commit()
    cli = _cli_marcar_ingesta()

    assert cli.main(["--json", str(ruta_json), "--aplicar"]) == 2
    assert "Usa --registrar" in capsys.readouterr().err
    with SessionLocal() as db:
        assert db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).count() == 0

    assert cli.main(["--json", str(ruta_json), "--registrar"]) == 0
    with SessionLocal() as db:
        assert db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).count() == 0

    assert cli.main(["--json", str(ruta_json), "--registrar", "--aplicar"]) == 0
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert fila.username == usuario
        assert fila.label == ETIQUETA
        assert fila.label_status == "pendiente_confirmacion"
        assert fila.sha256 == hashlib.sha256(WEBM).hexdigest()
        assert fila.video_size == len(WEBM)
        assert fila.video_mime == "video/webm"
        assert fila.video_key is None and fila.sidecar_key == ""
        assert fila.ingestado_at is not None
        assert fila.ingested_from == "manual"
        assert fila.email_status == "no_enviado"
        assert fila.consentimiento_at == fila.created_at
        assert fila.recorte_inicio_ms == 200 and fila.recorte_fin_ms == 1200


def test_cli_marca_captura_solo_logs(client, entorno, tmp_path, capsys):
    _, uuid, ruta_json, ruta_video = _captura_local_para_cli(client, entorno, tmp_path, con_video=False)
    assert ruta_video is None
    cli = _cli_marcar_ingesta()
    assert cli.main(["--json", str(ruta_json), "--aplicar"]) == 0
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert fila.ingestado_at is not None
        assert fila.ingested_from == "manual"
        assert fila.sha256 is None and fila.video_size == 0


def _sidecar_minimo(**cambios):
    capture = {
        "uuid": str(uuid4()),
        "label": ETIQUETA,
        "label_status": "pendiente_confirmacion",
        "label_source": "humano",
        "label_confidence": 1,
        "label_notes": None,
        "label_confirmed_at": "2026-12-27T02:41:46.248995Z",
        "created_at": "2026-12-27T02:41:46.248995Z",
        "app_version": "test",
        "account": {"username": "u", "role": "guarda", "conjunto_code": "test"},
        "duration_ms": 0,
        "recorte": None,
        "backend": "",
        "metadata": {},
        "video": None,
    }
    capture.update(cambios)
    return {"schema_version": "1.0", "capture": capture, "logs": []}


def test_validar_sidecar_manual_rechaza_fechas_y_surrogados():
    valido = _sidecar_minimo()
    payload = modo_developer.validar_sidecar_manual(
        json.dumps(valido).encode("ascii"),
    )
    assert payload["uuid"] == valido["capture"]["uuid"]
    assert payload["label"] == ETIQUETA

    fecha_invalida = _sidecar_minimo(created_at="1234")
    with pytest.raises(modo_developer.CapturaInvalida) as exc:
        modo_developer.validar_sidecar_manual(json.dumps(fecha_invalida).encode("ascii"))
    assert exc.value.clave == "error.api.developer_archivo_invalido"

    metadatos_surrogate = _sidecar_minimo(metadata={"backend": "\ud800"})
    with pytest.raises(modo_developer.CapturaInvalida) as exc:
        modo_developer.validar_sidecar_manual(
            json.dumps(metadatos_surrogate).encode("ascii")
        )
    assert exc.value.clave == "error.api.developer_metadatos_invalidos"

    logs_surrogate = _sidecar_minimo()
    logs_surrogate["logs"] = [{"texto": "\ud800"}]
    with pytest.raises(modo_developer.CapturaInvalida) as exc:
        modo_developer.validar_sidecar_manual(
            json.dumps(logs_surrogate).encode("ascii")
        )
    assert exc.value.clave == "error.api.developer_logs_invalidos"

    recorte_flotante = _sidecar_minimo(
        duration_ms=1000,
        recorte={"inicio_ms": 0.5, "fin_ms": 900},
        metadata={
            "recorte": {
                "inicio_ms": 0,
                "fin_ms": 900,
                "origen": "humano_seleccion",
                "aplicado": False,
            }
        },
    )
    with pytest.raises(modo_developer.CapturaInvalida) as exc:
        modo_developer.validar_sidecar_manual(
            json.dumps(recorte_flotante).encode("ascii")
        )
    assert exc.value.clave == "error.api.developer_metadatos_invalidos"
