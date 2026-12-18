import asyncio
import threading
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy.exc import (
    DBAPIError,
    OperationalError,
    TimeoutError as SQLAlchemyTimeoutError,
)

from app import main as main_mod


def test_health_y_request_id(client):
    r = client.get("/health")
    assert r.status_code == 200
    datos = r.json()
    assert datos["ok"] is True and datos["db"] == "up" and "version" in datos
    assert "x-request-id" in {k.lower(): v for k, v in r.headers.items()}
    # CSP presente
    assert "content-security-policy" in {k.lower(): v for k, v in r.headers.items()}


def test_html_sin_cache(client):
    """Las páginas HTML dinámicas no se guardan en caché (sin HTML viejo con conteos pasados)."""
    r = client.get("/login")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"


def test_arranque_lento_no_bloquea_health_y_retiene_rutas(monkeypatch):
    """El puerto queda vivo aunque la base tarde; /health responde y /login espera o da 503."""
    iniciado = threading.Event()
    liberar = threading.Event()

    def trabajo_lento(parada=None):
        iniciado.set()
        liberar.wait(timeout=5)

    monkeypatch.setattr(main_mod, "_trabajo_arranque", trabajo_lento)
    monkeypatch.setattr(main_mod, "ESPERA_ESQUEMA_SEGUNDOS", 0.2)

    try:
        with TestClient(main_mod.app) as cliente:
            assert iniciado.wait(timeout=2)
            assert cliente.get("/health").status_code == 200

            inicio = time.monotonic()
            r = cliente.get("/login")
            assert r.status_code == 503
            assert r.headers.get("retry-after") == "5"
            encabezados = {k.lower(): v for k, v in r.headers.items()}
            assert "x-request-id" in encabezados
            assert "content-security-policy" in encabezados
            assert time.monotonic() - inicio < 2

            liberar.set()
            for _ in range(100):
                if main_mod.app.state.arranque_terminado.is_set():
                    break
                time.sleep(0.02)
            assert main_mod.app.state.arranque_ok is True
            assert cliente.get("/login").status_code == 200
    finally:
        liberar.set()


def test_arranque_reintenta_error_de_conexion(monkeypatch):
    intentos = []

    def trabajo(parada=None):
        intentos.append(1)
        if len(intentos) == 1:
            raise OperationalError("SELECT 1", {}, Exception("sin red"))

    monkeypatch.setattr(main_mod, "_trabajo_arranque", trabajo)
    monkeypatch.setattr(main_mod, "REINTENTO_ARRANQUE_SEGUNDOS", 0)

    async def correr():
        app = SimpleNamespace(
            state=SimpleNamespace(
                arranque_terminado=asyncio.Event(),
                arranque_ok=False,
            )
        )
        await main_mod._preparar_arranque(app)
        return app

    app = asyncio.run(correr())
    assert len(intentos) == 2
    assert app.state.arranque_terminado.is_set()
    assert app.state.arranque_ok is True


def test_arranque_agota_reintentos(monkeypatch):
    intentos = []

    def trabajo(parada=None):
        intentos.append(1)
        raise OperationalError("SELECT 1", {}, Exception("sin red"))

    monkeypatch.setattr(main_mod, "_trabajo_arranque", trabajo)
    monkeypatch.setattr(main_mod, "REINTENTO_ARRANQUE_SEGUNDOS", 0)
    monkeypatch.setattr(main_mod, "MAX_INTENTOS_ARRANQUE", 2)

    async def correr():
        app = SimpleNamespace(
            state=SimpleNamespace(
                arranque_terminado=asyncio.Event(),
                arranque_ok=False,
            )
        )
        await main_mod._preparar_arranque(app)
        return app

    app = asyncio.run(correr())
    assert len(intentos) == 2
    assert app.state.arranque_terminado.is_set()
    assert app.state.arranque_ok is False


def test_apagado_no_espera_al_hilo_de_arranque(monkeypatch):
    iniciado = threading.Event()
    liberar = threading.Event()

    def trabajo_bloqueado(parada=None):
        iniciado.set()
        liberar.wait(timeout=5)

    monkeypatch.setattr(main_mod, "_trabajo_arranque", trabajo_bloqueado)
    try:
        with TestClient(main_mod.app):
            assert iniciado.wait(timeout=2)
            inicio = time.monotonic()
        assert time.monotonic() - inicio < 2
    finally:
        liberar.set()


def test_rutas_libres_normalizadas():
    libre = main_mod.EsperarEsquemaMiddleware._ruta_libre
    assert libre("/health")
    assert libre("/health/")
    assert libre("//health")
    assert libre("/static/app.js")
    assert libre("/static/../login") is False
    assert libre("/static/%2e%2e/login") is False
    assert libre("/static\\..\\login") is False
    assert libre("/staticx") is False
    assert libre("/login") is False


def test_error_sin_credenciales():
    texto = (
        "postgresql://usuario:secreto@host/db?password=query&sslmode=require "
        "host=x password=dsn pwd=clave token=abc "
        "password='con espacios' password=fin;host=y"
    )
    redactado = main_mod._sin_credenciales(texto)
    assert "secreto" not in redactado
    assert "usuario" not in redactado
    assert "query" not in redactado
    assert "dsn" not in redactado
    assert "clave" not in redactado
    assert "abc" not in redactado
    assert "con espacios" not in redactado
    assert "host=y" in redactado
    assert "sslmode=require" in redactado
    assert "secreto" not in main_mod._sin_credenciales(
        "postgresql://usuario:cl@ve@host/db"
    )


def test_error_de_conexion_transitorio():
    assert main_mod._error_de_conexion(OperationalError("SELECT 1", {}, Exception()))
    assert main_mod._error_de_conexion(
        DBAPIError("SELECT 1", {}, Exception(), connection_invalidated=True)
    )
    assert main_mod._error_de_conexion(SQLAlchemyTimeoutError("pool"))
    assert main_mod._error_de_conexion(OSError("socket")) is True
    assert main_mod._error_de_conexion(ValueError("dato inválido")) is False


def test_lifespan_reinicia_estado(monkeypatch):
    monkeypatch.setattr(main_mod, "_trabajo_arranque", lambda parada=None: None)

    for _ in range(2):
        with TestClient(main_mod.app) as cliente:
            for _ in range(100):
                if main_mod.app.state.arranque_terminado.is_set():
                    break
                time.sleep(0.01)
            assert main_mod.app.state.arranque_ok is True
            assert cliente.get("/login").status_code == 200


def test_arranque_timeout_se_recupera(monkeypatch):
    def trabajo(parada=None):
        time.sleep(0.15)

    monkeypatch.setattr(main_mod, "_trabajo_arranque", trabajo)
    monkeypatch.setattr(main_mod, "ESPERA_INTENTO_ARRANQUE_SEGUNDOS", 0.05)

    async def correr():
        app = SimpleNamespace(
            state=SimpleNamespace(
                arranque_terminado=asyncio.Event(),
                arranque_ok=False,
                arranque_timeout=False,
                tarea_tardia=None,
                parada_arranque=threading.Event(),
            )
        )
        await main_mod._preparar_arranque(app)
        if app.state.tarea_tardia is not None:
            await app.state.tarea_tardia
        return app

    app = asyncio.run(correr())
    assert app.state.arranque_terminado.is_set()
    assert app.state.arranque_ok is True
    assert app.state.arranque_timeout is False
