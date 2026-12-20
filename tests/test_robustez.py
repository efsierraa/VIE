"""Robustez ante errores 500: validaciones de longitud (Postgres las exige,
SQLite no — sin ellas el error era un 500 ciego), handler global que devuelve
JSON con traza en el log en vez de HTML que rompe el .json() del cliente, y
migración que relaja la columna legado full_name (NOT NULL en la BD vieja)."""
import asyncio
import json
from unittest.mock import MagicMock

import pytest
from conftest import login
from fastapi import Request

import app.main as main
from app.database import SessionLocal
from app.documentos import DocumentoInvalido
from app.main import error_interno
from app.models import User
from app.routers import api as api_router


def test_crear_cuenta_con_campos_largos_da_400_no_500(client):
    login(client, "admin1")
    r = client.post(
        "/api/users",
        json={"nombres": "Ok", "apellidos": "Ok", "username": "u" * 51, "role": "guarda", "email": "u@example.com"},
    )
    assert r.status_code == 400
    assert "50 caracteres" in r.json()["detail"]

    r = client.post(
        "/api/users",
        json={"nombres": "Ok", "apellidos": "Ok", "username": "torrelarga", "role": "residente", "tower": "T" * 11, "apartment": "101", "email": "torrelarga@example.com"},
    )
    assert r.status_code == 400
    assert "torre" in r.json()["detail"]


def test_csv_no_expone_el_texto_de_una_excepcion_desconocida(client, monkeypatch):
    """La importación solo devuelve mensajes de validación conocidos; el resto
    queda en el log para no filtrar detalles internos de una dependencia."""
    login(client, "admin1")

    def fallar(*args, **kwargs):
        raise ValueError("detalle interno en /ruta/secreta")

    monkeypatch.setattr(api_router, "_crear_usuario", fallar)
    contenido = (
        "nombres,apellidos,usuario,clave,rol,torre,apartamento\n"
        "Caso,Raro,caso_raro,clave123,guarda,1,101\n"
    )
    r = client.post(
        "/api/users/csv",
        files={"file": ("usuarios.csv", contenido.encode("utf-8"), "text/csv")},
    )
    assert r.status_code == 200
    error = r.json()["errores"][0]
    assert "línea 2" in error
    assert "detalle interno" not in error
    assert "revisa los datos" in error
    assert "Traceback" not in r.text


def test_crear_usuario_no_expone_el_texto_de_una_excepcion_desconocida(client, monkeypatch):
    login(client, "admin1")

    def fallar(*args, **kwargs):
        raise ValueError("detalle interno en /ruta/secreta")

    monkeypatch.setattr(api_router, "_crear_usuario", fallar)
    r = client.post(
        "/api/users",
        json={
            "nombres": "Caso",
            "apellidos": "Raro",
            "username": "caso_raro",
            "role": "guarda",
            "email": "caso_raro@example.com",
        },
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "No se pudo completar la operación: revisa los datos"
    assert "detalle interno" not in r.text
    assert "Traceback" not in r.text


def test_procesar_foto_documento_no_expone_el_texto_de_una_excepcion_desconocida(monkeypatch):
    def fallar(*args, **kwargs):
        raise ValueError("detalle interno de la librería")

    monkeypatch.setattr(api_router, "decodificar_foto", fallar)
    with pytest.raises(DocumentoInvalido) as info:
        api_router._procesar_foto_documento("data:image/png;base64,AAAA")
    detalle = api_router._detalle_documento(info.value)
    assert "detalle interno" not in detalle
    assert "no es una imagen válida" in detalle


def test_decodificar_foto_traduce_valueerror_de_pillow(monkeypatch):
    from PIL import Image

    def fallar(*args, **kwargs):
        raise ValueError("detalle interno de la librería")

    monkeypatch.setattr(Image, "open", fallar)
    with pytest.raises(api_router.FotoInvalida) as info:
        api_router.decodificar_foto("data:image/png;base64,iVBORw0KGgo=")
    assert info.value.clave == "error.api.foto_invalida"
    assert "detalle interno" not in str(info.value)


def test_csv_duplicado_conserva_el_usuario_en_el_mensaje(client):
    login(client, "admin1")
    contenido = (
        "nombres,apellidos,usuario,clave,rol,torre,apartamento\n"
        "Caso,Uno,admin1,clave123,guarda,1,101\n"
    )
    r = client.post(
        "/api/users/csv",
        files={"file": ("usuarios.csv", contenido.encode("utf-8"), "text/csv")},
    )
    assert r.status_code == 200
    assert r.json()["creados"] == 0
    assert "El usuario 'admin1' ya existe" in r.json()["errores"][0]


def test_editar_cuenta_con_datos_largos_da_400_no_500(client):
    login(client, "admin1")
    r = client.patch(
        "/api/users/1/editar",
        json={"nombres": "Administración", "apellidos": "General", "tower": "", "apartment": "A" * 11},
    )
    assert r.status_code == 400
    assert "largos" in r.json()["detail"]


def test_handler_global_devuelve_json_500():
    scope = {
        "type": "http",
        "method": "PATCH",
        "path": "/api/users/1/editar",
        "headers": [(b"x-request-id", b"abc123")],
        "client": ("127.0.0.1", 5000),
    }
    respuesta = asyncio.run(error_interno(Request(scope), ValueError("boom")))
    assert respuesta.status_code == 500
    assert respuesta.headers["content-type"] == "application/json"
    assert json.loads(respuesta.body) == {"detail": "Error interno del servidor"}


def test_crear_cuenta_sin_columna_legado_full_name(client):
    """Crear cuenta no debe depender de full_name (legado): en producción
    Postgres quedó NOT NULL y cada 'Crear cuenta' terminaba en 500."""
    login(client, "admin1")
    r = client.post(
        "/api/users",
        json={
            "nombres": "Elena",
            "apellidos": "Oyola",
            "username": "eoyola",
            "role": "guarda",
            "celular": "573203912140",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["invitacion_url"].startswith("/invitacion/")
    with SessionLocal() as db:
        u = db.query(User).filter(User.username == "eoyola").first()
        assert u is not None
        assert u.active is False
        assert u.nombres == "Elena"
        assert u.apellidos == "Oyola"
        assert u.full_name is None


def _engine_falso(dialecto: str, nullable: bool) -> MagicMock:
    eng = MagicMock()
    eng.dialect.name = dialecto
    inspector = MagicMock()
    inspector.get_columns.return_value = [{"name": "full_name", "nullable": nullable}]
    return eng, inspector


def test_migracion_relaja_full_name_not_null(monkeypatch):
    eng, inspector = _engine_falso("postgresql", nullable=False)
    monkeypatch.setattr(main, "inspect", lambda _: inspector)
    assert main._relajar_full_name_legado(eng) is True
    conn = eng.begin.return_value.__enter__.return_value
    assert "ALTER TABLE users ALTER COLUMN full_name DROP NOT NULL" in conn.exec_driver_sql.call_args[0][0]


def test_migracion_full_name_intacta_si_ya_es_nullable(monkeypatch):
    for dialecto, nullable in (("postgresql", True), ("sqlite", False), ("sqlite", True)):
        eng, inspector = _engine_falso(dialecto, nullable)
        monkeypatch.setattr(main, "inspect", lambda _: inspector)
        assert main._relajar_full_name_legado(eng) is False
        eng.begin.assert_not_called()
