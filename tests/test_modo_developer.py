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
    assert "/static/js/configuracion_camara.js" in html
    assert "/static/js/modo_developer.js" in html
    assert html.index('<script src="/static/js/registro_ia.js') < html.index('<script src="/static/js/escaneo_barras.js')
    assert html.index('<script src="/static/js/escaneo_barras.js') < html.index('<script src="/static/js/restauracion_barras.js')
    assert html.index("/static/js/configuracion_camara.js") < html.index("/static/js/modo_developer.js")
    assert "media-src 'self' blob:" in pagina.headers["content-security-policy"]
    assert 'href="/developer"' in html
    assert 'id="developer-local-estado"' in html
    assert 'id="developer-elegir-carpeta"' in html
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
    assert 'addEventListener("pageshow"' in codigo
    assert codigo.index("if (!video") < codigo.index("forzarRestauracionDeveloper();")
    assert codigo.index("if (!video") < codigo.index('addEventListener("pageshow"')
    assert "dialogo-config-camara" not in codigo
    assert "config-camara-form" not in codigo
    assert "abrirConfigCamaraDev" not in codigo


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
        "llamadasFueraDeveloper": 3,
        "llamadasVueltaDeveloper": 4,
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
let forzado = false;

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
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
  };
}

function crearVentana() {
  const ventana = {
    location: { pathname: "/developer" },
    addEventListener(tipo, fn) { (listeners[tipo] = listeners[tipo] || []).push(fn); },
    removeEventListener(tipo, fn) {
      const lista = listeners[tipo] || [];
      const indice = lista.indexOf(fn);
      if (indice >= 0) lista.splice(indice, 1);
    },
  };
  return ventana;
}

function apiCompleta(registro, estado) {
  return {
    RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
    rutaEsDeveloper(pathname) { return this.RUTAS_DEVELOPER.includes(pathname); },
    restauracionForzadaActiva() { return estado.forzado; },
    forzarRestauracionIa(activo) {
      registro.push(activo);
      estado.forzado = Boolean(activo) && this.rutaEsDeveloper(global.window.location.pathname);
      return estado.forzado;
    },
  };
}

const ruta = require.resolve("./app/static/js/modo_developer.js");
global.document = crearDocumento();
const ventana = crearVentana();
global.window = ventana;
require(ruta);
const antesDeApi = {
  llamadas: llamadas.length,
  pageshow: (listeners.pageshow || []).length,
  load: (listeners.load || []).length,
  domContentLoaded: (documentListeners.DOMContentLoaded || []).length,
};
const estado = { forzado };
const api = {
  RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
  rutaEsDeveloper(pathname) { return this.RUTAS_DEVELOPER.includes(pathname); },
  restauracionForzadaActiva() { return estado.forzado; },
  forzarRestauracionIa(activo) {
    llamadas.push(activo);
    estado.forzado = Boolean(activo) && this.rutaEsDeveloper(ventana.location.pathname);
    return estado.forzado;
  },
};
ventana.RestauracionBarras = api;
const descriptor = Object.getOwnPropertyDescriptor(ventana, "RestauracionBarras");
const trasAsignar = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  activa: ventana.RestauracionBarras.restauracionForzadaActiva(),
  pageshow: (listeners.pageshow || []).length,
  propiedadRestaurada: Boolean(
    descriptor && "value" in descriptor
    && descriptor.value === api && descriptor.writable === true
  ),
};
for (let i = 0; i < 3; i += 1) {
  for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
  for (const fn of (listeners.load || []).slice()) fn();
  for (const fn of (documentListeners.DOMContentLoaded || []).slice()) fn();
}
const trasRepetir = { llamadas: llamadas.length, forzado: estado.forzado };

for (const tipo of Object.keys(listeners)) delete listeners[tipo];
for (const tipo of Object.keys(documentListeners)) delete documentListeners[tipo];
const llamadas2 = [];
const estado2 = { forzado: false };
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
const pendienteSinGancho = {
  llamadas: llamadas2.length,
  pageshow: (listeners.pageshow || []).length,
};
ventana2.RestauracionBarras = apiCompleta(llamadas2, estado2);
const trasAsignarSinGancho = {
  llamadas: llamadas2.length,
  forzado: estado2.forzado,
};
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
const trasPageshow = {
  llamadas: llamadas2.length,
  forzado: estado2.forzado,
};
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
for (const fn of (listeners.load || []).slice()) fn();
const trasRepetirSinGancho = {
  llamadas: llamadas2.length,
  forzado: estado2.forzado,
};
ventana2.location.pathname = "/guarda";
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
const trasSalir = { llamadas: llamadas2.length, forzado: estado2.forzado };
process.stdout.write(JSON.stringify({
  antesDeApi, trasAsignar, trasRepetir,
  pendienteSinGancho, trasAsignarSinGancho, trasPageshow,
  trasRepetirSinGancho, trasSalir,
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
        "antesDeApi": {
            "llamadas": 0,
            "pageshow": 1,
            "load": 1,
            "domContentLoaded": 1,
        },
        "trasAsignar": {
            "llamadas": 1,
            "forzado": True,
            "activa": True,
            "pageshow": 1,
            "propiedadRestaurada": True,
        },
        "trasRepetir": {"llamadas": 1, "forzado": True},
        "pendienteSinGancho": {"llamadas": 0, "pageshow": 1},
        "trasAsignarSinGancho": {"llamadas": 0, "forzado": False},
        "trasPageshow": {"llamadas": 1, "forzado": True},
        "trasRepetirSinGancho": {"llamadas": 1, "forzado": True},
        "trasSalir": {"llamadas": 1, "forzado": True},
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
ventana.__vieModoDeveloperPageshow = obsoleto;
global.document = crearDocumento();
global.window = ventana;
const ruta = require.resolve("./app/static/js/modo_developer.js");
require(ruta);
const inicial = {
  pageshow: (listeners.pageshow || []).length,
  manejadorValido: (listeners.pageshow || []).length === 1
    && listeners.pageshow[0] === ventana.__vieModoDeveloperPageshow
    && listeners.pageshow.indexOf(obsoleto) < 0,
  llamadas: llamadas.length,
};

ventana.removeEventListener("pageshow", ventana.__vieModoDeveloperPageshow);
ventana.__vieModoDeveloperPageshow = obsoleto;
delete require.cache[ruta];
require(ruta);
const trasReevalConClaveObsoleta = {
  pageshow: (listeners.pageshow || []).length,
  manejadorValido: (listeners.pageshow || []).length === 1
    && listeners.pageshow[0] === ventana.__vieModoDeveloperPageshow
    && listeners.pageshow.indexOf(obsoleto) < 0,
  llamadas: llamadas.length,
};

estado.forzado = false;
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
const trasRestablecerForzado = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
};

const anterior = ventana.__vieModoDeveloperPageshow;
delete require.cache[ruta];
require(ruta);
const trasReevaluacionDuplicada = {
  pageshow: (listeners.pageshow || []).length,
  manejadorVigente: (listeners.pageshow || []).length === 1
    && listeners.pageshow[0] === ventana.__vieModoDeveloperPageshow
    && listeners.pageshow.indexOf(anterior) < 0,
  llamadas: llamadas.length,
  contieneAnterior: (listeners.pageshow || []).indexOf(anterior) >= 0,
};

ventana.location.pathname = "/guarda";
delete require.cache[ruta];
require(ruta);
const fueraDeveloper = {
  pageshow: (listeners.pageshow || []).length,
  claveEliminada: !Object.prototype.hasOwnProperty.call(ventana, "__vieModoDeveloperPageshow"),
};

ventana.location.pathname = "/developer";
delete require.cache[ruta];
require(ruta);
const vueltaDeveloper = {
  pageshow: (listeners.pageshow || []).length,
  manejadorValido: (listeners.pageshow || []).length === 1
    && listeners.pageshow[0] === ventana.__vieModoDeveloperPageshow,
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
    pagehideInstalado: false,
    pageshowInstalado: false,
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
global.window.location.pathname = "/developer";
const vuelveSinForzar = api.restauracionForzadaActiva();

const forzadoDeNuevo = api.forzarRestauracionIa(true);
global.window.location.pathname = "/guarda";
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: false });
const trasPageshowFuera = {
  forzada: api.restauracionForzadaActiva(),
  flag: global.window.__vieRestauracionBarras.estado.restauracionForzada,
  activa: api.restauracionIaActiva(),
};

global.window.location.pathname = "/developer";
const forzadoParaPersistido = api.forzarRestauracionIa(true);
global.window.location.pathname = "/guarda";
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
const trasPageshowFueraPersistido = {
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
  forzarParaBfcache,
  trasPageshowDeveloperPersistidoBfcache,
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
        "consultaFuera": {"forzada": False, "flag": False, "activa": False},
        "vuelveSinForzar": False,
        "forzadoDeNuevo": True,
        "trasPageshowFuera": {"forzada": False, "flag": False, "activa": False},
        "forzadoParaPersistido": True,
        "trasPageshowFueraPersistido": {"forzada": False, "flag": False},
        "forzarParaBfcache": True,
        "trasPageshowDeveloperPersistidoBfcache": {"forzada": True, "flag": True},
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
window.location.pathname = "/developer";
const sigueForzadaTrasConsultar = api.restauracionIaActiva();
window.location.pathname = "/guarda";
const forzarEnGuarda = api.forzarRestauracionIa(true);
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
  guardarForzadoTrue, guardarForzadoFalse, siguenForzada, trasGuardarForzado, escriturasForzado,
  trasPagehide, forzadoDeNuevo, activaDeNuevo, liberada, trasLiberarApi, forzarParaRuta,
  fueraDeDeveloper, forzadaFuera, flagResidualTrasSalir,
  sigueForzadaTrasConsultar, forzarEnGuarda,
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
        "guardarForzadoFalse": False,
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
        "sigueForzadaTrasConsultar": False,
        "forzarEnGuarda": False,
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
const forzadoTrue = api.guardarRestauracionIa(true);
const forzadoFalse = api.guardarRestauracionIa(false);
const intentosForzado = escrituras.length;
const siguientesForzado = api.restauracionIaActiva();
const forzadaActiva = api.restauracionForzadaActiva();
const liberada = api.forzarRestauracionIa(false);
const forzadaTrasLiberar = api.restauracionForzadaActiva();
process.stdout.write(JSON.stringify({
  falloSetItemTrue, falloSetItemFalse, intentosConFallo,
  sinStorageTrue, sinStorageFalse,
  forzado, forzadoTrue, forzadoFalse, intentosForzado, siguientesForzado,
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
        "forzadoTrue": True,
        "forzadoFalse": False,
        "intentosForzado": 0,
        "siguientesForzado": True,
        "forzadaActiva": True,
        "liberada": False,
        "forzadaTrasLiberar": False,
        "errores": 2,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_modo_developer_gancho_se_limpia_sin_asignacion_y_en_carga_pendiente():
    script = r"""
const listeners = {};
const documentListeners = {};
const llamadas = [];
const estado = { forzado: false };
const temporizadores = [];
let cancelaciones = 0;

function crearElemento() {
  return {
    dataset: {},
    children: [],
    rows: [],
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
    getAttribute() { return ""; },
    setAttribute() {},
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

function apiCompleta(registro, estadoActual) {
  return {
    RUTAS_DEVELOPER: Object.freeze(["/developer", "/developer/"]),
    rutaEsDeveloper(ruta) { return this.RUTAS_DEVELOPER.includes(ruta); },
    restauracionForzadaActiva() { return estadoActual.forzado; },
    forzarRestauracionIa(activo) {
      registro.push(activo);
      estadoActual.forzado = Boolean(activo)
        && this.rutaEsDeveloper(global.window.location.pathname);
      return estadoActual.forzado;
    },
  };
}

function reiniciarEventos() {
  for (const tipo of Object.keys(listeners)) delete listeners[tipo];
  for (const tipo of Object.keys(documentListeners)) delete documentListeners[tipo];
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
const setTimeoutOriginal = global.setTimeout;
const clearTimeoutOriginal = global.clearTimeout;
global.setTimeout = (fn, ms) => {
  const temporizador = {
    fn, ms, cancelado: false, unrefLlamado: false,
    unref() { this.unrefLlamado = true; },
  };
  temporizadores.push(temporizador);
  return temporizador;
};
global.clearTimeout = (temporizador) => {
  if (temporizador) temporizador.cancelado = true;
  cancelaciones += 1;
};

// Módulo ya cargado antes de inicializar: no debe envolver la propiedad.
reiniciarEventos();
llamadas.length = 0;
estado.forzado = false;
global.document = crearDocumento();
const ventana1 = crearVentana();
const api1 = apiCompleta(llamadas, estado);
ventana1.RestauracionBarras = api1;
global.window = ventana1;
delete require.cache[ruta];
require(ruta);
const yaCargado = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  descriptorNormal: descriptorNormal(ventana1, api1),
  accesor: tieneAccesor(ventana1),
  load: (listeners.load || []).length,
  pageshow: (listeners.pageshow || []).length,
};

// Sin asignación posterior: el load cierra la espera y quita el accesor.
reiniciarEventos();
llamadas.length = 0;
estado.forzado = false;
temporizadores.length = 0;
cancelaciones = 0;
global.document = crearDocumento();
const ventana2 = crearVentana();
global.window = ventana2;
delete require.cache[ruta];
require(ruta);
const cargaSinApi = {
  llamadas: llamadas.length,
  accesor: tieneAccesor(ventana2),
  load: (listeners.load || []).length,
  domContentLoaded: (documentListeners.DOMContentLoaded || []).length,
  temporizador: temporizadores.length === 1 && temporizadores[0].ms > 0
    && temporizadores[0].unrefLlamado,
};
for (const fn of (listeners.load || []).slice()) fn();
const trasLoadSinApi = {
  llamadas: llamadas.length,
  descriptorNormal: descriptorNormal(ventana2, undefined),
  accesor: tieneAccesor(ventana2),
  temporizadorCancelado: temporizadores.length === 1
    && temporizadores[0].cancelado && cancelaciones === 1,
};
const api2 = apiCompleta(llamadas, estado);
ventana2.RestauracionBarras = api2;
const trasAsignarSinGancho = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  descriptorNormal: descriptorNormal(ventana2, api2),
  accesor: tieneAccesor(ventana2),
};
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
const trasPageshowBfcache = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  descriptorNormal: descriptorNormal(ventana2, api2),
};

// Si el load nunca llega, el plazo también cierra la espera y quita el accesor.
reiniciarEventos();
llamadas.length = 0;
estado.forzado = false;
temporizadores.length = 0;
cancelaciones = 0;
global.document = crearDocumento();
const ventana3 = crearVentana();
global.window = ventana3;
delete require.cache[ruta];
require(ruta);
const temporizador = temporizadores[0];
if (temporizador && typeof temporizador.fn === "function") temporizador.fn();
const trasTimeout = {
  llamadas: llamadas.length,
  descriptorNormal: descriptorNormal(ventana3, undefined),
  accesor: tieneAccesor(ventana3),
  temporizadorCancelado: Boolean(temporizador && temporizador.cancelado),
};

// Carga pendiente sin gancho (propiedad no configurable): el load reintenta.
reiniciarEventos();
llamadas.length = 0;
estado.forzado = false;
temporizadores.length = 0;
cancelaciones = 0;
global.document = crearDocumento();
const ventana4 = crearVentana();
Object.defineProperty(ventana4, "RestauracionBarras", {
  configurable: false,
  enumerable: true,
  writable: true,
  value: undefined,
});
global.window = ventana4;
delete require.cache[ruta];
require(ruta);
const pendienteSinGancho = {
  llamadas: llamadas.length,
  accesor: tieneAccesor(ventana4),
  load: (listeners.load || []).length,
  domContentLoaded: (documentListeners.DOMContentLoaded || []).length,
};
const api3 = apiCompleta(llamadas, estado);
ventana4.RestauracionBarras = api3;
const antesDeLoad = { llamadas: llamadas.length, forzado: estado.forzado };
for (const fn of (listeners.load || []).slice()) fn();
const trasLoadPendiente = {
  llamadas: llamadas.length,
  forzado: estado.forzado,
  descriptorNormal: descriptorNormal(ventana4, api3),
  temporizadorCancelado: temporizadores.length === 1 && temporizadores[0].cancelado,
};
for (const fn of (listeners.load || []).slice()) fn();
for (const fn of (listeners.pageshow || []).slice()) fn({ persisted: true });
const trasRepetir = { llamadas: llamadas.length, forzado: estado.forzado };

global.setTimeout = setTimeoutOriginal;
global.clearTimeout = clearTimeoutOriginal;
process.stdout.write(JSON.stringify({
  yaCargado, cargaSinApi, trasLoadSinApi, trasAsignarSinGancho,
  trasPageshowBfcache, trasTimeout, pendienteSinGancho, antesDeLoad,
  trasLoadPendiente, trasRepetir,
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
        "yaCargado": {
            "llamadas": 1,
            "forzado": True,
            "descriptorNormal": True,
            "accesor": False,
            "load": 0,
            "pageshow": 1,
        },
        "cargaSinApi": {
            "llamadas": 0,
            "accesor": True,
            "load": 1,
            "domContentLoaded": 1,
            "temporizador": True,
        },
        "trasLoadSinApi": {
            "llamadas": 0,
            "descriptorNormal": True,
            "accesor": False,
            "temporizadorCancelado": True,
        },
        "trasAsignarSinGancho": {
            "llamadas": 0,
            "forzado": False,
            "descriptorNormal": True,
            "accesor": False,
        },
        "trasPageshowBfcache": {
            "llamadas": 1,
            "forzado": True,
            "descriptorNormal": True,
        },
        "trasTimeout": {
            "llamadas": 0,
            "descriptorNormal": True,
            "accesor": False,
            "temporizadorCancelado": True,
        },
        "pendienteSinGancho": {
            "llamadas": 0,
            "accesor": False,
            "load": 1,
            "domContentLoaded": 1,
        },
        "antesDeLoad": {"llamadas": 0, "forzado": False},
        "trasLoadPendiente": {
            "llamadas": 1,
            "forzado": True,
            "descriptorNormal": True,
            "temporizadorCancelado": True,
        },
        "trasRepetir": {"llamadas": 1, "forzado": True},
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_restauracion_pagehide_resuelve_el_espacio_vigente():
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
const primeraApi = require(ruta);
const espacioPrimero = global.window.__vieRestauracionBarras;
const pagehidePrimero = (listeners.pagehide || []).slice();
const forzadoPrimero = primeraApi.forzarRestauracionIa(true);

const espacioSegundo = {
  estado: { restauracionForzada: true },
  pagehideInstalado: true,
  pageshowInstalado: true,
};
global.window.__vieRestauracionBarras = espacioSegundo;
delete require.cache[ruta];
const segundaApi = require(ruta);
const trasReevaluar = {
  mismoEspacio: global.window.__vieRestauracionBarras === espacioSegundo,
  pagehideInstalados: (listeners.pagehide || []).length,
  pagehideReutilizado: (listeners.pagehide || []).length === 1
    && listeners.pagehide[0] === pagehidePrimero[0],
  forzadaSegunda: segundaApi.restauracionForzadaActiva(),
};
for (const fn of pagehidePrimero) fn();
const trasPagehideAntiguo = {
  espacioSegundoFlag: espacioSegundo.estado.restauracionForzada,
  espacioPrimeroFlag: espacioPrimero.estado.restauracionForzada,
  segundaActiva: segundaApi.restauracionIaActiva(),
};

for (const tipo of Object.keys(listeners)) delete listeners[tipo];
delete require.cache[ruta];
global.window = undefined;
const apiSinVentana = require(ruta);
const espacioTercero = {
  estado: { restauracionForzada: false },
  pagehideInstalado: false,
  pageshowInstalado: false,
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
};
process.stdout.write(JSON.stringify({
  forzadoPrimero, trasReevaluar, trasPagehideAntiguo,
  trasAparecerVentana, escrituras,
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
        "forzadoPrimero": True,
        "trasReevaluar": {
            "mismoEspacio": True,
            "pagehideInstalados": 1,
            "pagehideReutilizado": True,
            "forzadaSegunda": True,
        },
        "trasPagehideAntiguo": {
            "espacioSegundoFlag": False,
            "espacioPrimeroFlag": True,
            "segundaActiva": False,
        },
        "trasAparecerVentana": {
            "forzado": True,
            "activa": True,
            "flagTercero": True,
            "pagehideInstalados": 0,
        },
        "escrituras": [],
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
