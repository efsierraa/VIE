import asyncio
import threading
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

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

    def trabajo_lento():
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
                if main_mod.app.state.esquema_listo.is_set():
                    break
                time.sleep(0.02)
            assert cliente.get("/login").status_code == 200
    finally:
        liberar.set()


def test_arranque_reintenta_error_de_conexion(monkeypatch):
    intentos = []

    def trabajo():
        intentos.append(1)
        if len(intentos) == 1:
            raise OperationalError("SELECT 1", {}, Exception("sin red"))

    monkeypatch.setattr(main_mod, "_trabajo_arranque", trabajo)
    monkeypatch.setattr(main_mod, "REINTENTO_ARRANQUE_SEGUNDOS", 0)

    async def correr():
        app = SimpleNamespace(
            state=SimpleNamespace(esquema_listo=asyncio.Event(), arranque_fallido=False)
        )
        await main_mod._preparar_arranque(app)
        return app

    app = asyncio.run(correr())
    assert len(intentos) == 2
    assert app.state.esquema_listo.is_set()
    assert app.state.arranque_fallido is False


def test_arranque_agota_reintentos(monkeypatch):
    intentos = []

    def trabajo():
        intentos.append(1)
        raise OperationalError("SELECT 1", {}, Exception("sin red"))

    monkeypatch.setattr(main_mod, "_trabajo_arranque", trabajo)
    monkeypatch.setattr(main_mod, "REINTENTO_ARRANQUE_SEGUNDOS", 0)
    monkeypatch.setattr(main_mod, "MAX_INTENTOS_ARRANQUE", 2)

    async def correr():
        app = SimpleNamespace(
            state=SimpleNamespace(esquema_listo=asyncio.Event(), arranque_fallido=False)
        )
        await main_mod._preparar_arranque(app)
        return app

    app = asyncio.run(correr())
    assert len(intentos) == 2
    assert app.state.esquema_listo.is_set() is False
    assert app.state.arranque_fallido is True


def test_apagado_no_espera_al_hilo_de_arranque(monkeypatch):
    iniciado = threading.Event()
    liberar = threading.Event()

    def trabajo_bloqueado():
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
