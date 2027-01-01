"""Clave API propia, presupuesto y panel Uso y costos del asistente por conjunto (#282)."""

from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from conftest import conjunto_test_id, crear_cuenta_activa, login
from app import asistente_conjunto, asistente_presupuesto, asistente_soporte, i18n, integraciones, limitador
from app.auth import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    AsistenteAuditoria,
    AsistenteConfig,
    AsistenteConfigConjunto,
    AsistentePrecio,
    AsistentePrecioConjunto,
    AsistenteUsoDiario,
    AsistenteUsoEvento,
    AsistenteUsuarioPolitica,
    Conjunto,
    Organization,
    ROLE_ADMIN,
    ROLE_SUPERADMIN,
    User,
)
from app.utils import utcnow

RAIZ = Path(__file__).resolve().parents[1]
PREGUNTA = "¿Puede un niño entrar solo a la piscina?"
CLAVE_PROPIA = "sk-conjunto-propia-282-secreta"
CLAVE_PROPIA_2 = "sk-conjunto-reemplazo-282-secreta"
CLAVE_PLATAFORMA = "sk-plataforma-282-secreta"
CLAVE_CIFRADO = "clave-cifrado-282"

_USUARIOS_CREADOS: list[int] = []


def _limpiar_tablas() -> None:
    with SessionLocal() as db:
        extras = (
            db.query(Conjunto)
            .filter(Conjunto.code.like("b282%"))
            .all()
        )
        ids_extra = [fila.id for fila in extras]
        if ids_extra:
            db.query(AsistenteUsoEvento).filter(
                AsistenteUsoEvento.conjunto_id.in_(ids_extra)
            ).delete(synchronize_session=False)
            db.query(AsistenteConfigConjunto).filter(
                AsistenteConfigConjunto.conjunto_id.in_(ids_extra)
            ).delete(synchronize_session=False)
            db.query(AsistentePrecioConjunto).filter(
                AsistentePrecioConjunto.conjunto_id.in_(ids_extra)
            ).delete(synchronize_session=False)
            db.query(User).filter(User.conjunto_id.in_(ids_extra)).delete(
                synchronize_session=False
            )
            db.query(Conjunto).filter(Conjunto.id.in_(ids_extra)).delete(
                synchronize_session=False
            )
        if _USUARIOS_CREADOS:
            db.query(User).filter(User.id.in_(_USUARIOS_CREADOS)).delete(
                synchronize_session=False
            )
        _USUARIOS_CREADOS.clear()
        db.query(AsistenteUsoEvento).delete()
        db.query(AsistenteUsuarioPolitica).delete()
        db.query(AsistentePrecioConjunto).delete()
        db.query(AsistentePrecio).delete()
        db.query(AsistenteConfigConjunto).delete()
        db.query(AsistenteAuditoria).delete()
        db.query(AsistenteUsoDiario).delete()
        db.query(AsistenteConfig).delete()
        db.commit()
    limitador._intentos.clear()


@pytest.fixture(autouse=True)
def entorno_asistente(monkeypatch):
    monkeypatch.setenv("VIE_CREDENTIALS_KEY", CLAVE_CIFRADO)
    monkeypatch.setenv("VIE_AGENTE_API_KEY", CLAVE_PLATAFORMA)
    monkeypatch.setenv("VIE_AGENTE_MODELO", "modelo-test-282")
    monkeypatch.setenv("VIE_AGENTE_URL", "https://modelo.example/v1")
    monkeypatch.setenv("VIE_WIKI_DIR", str(RAIZ / "docs" / "wiki"))
    monkeypatch.setenv("VIE_WIKI_ALLOW_LOCAL", "1")
    asistente_soporte.limpiar_cache_wiki()
    _limpiar_tablas()
    yield
    asistente_soporte.limpiar_cache_wiki()
    _limpiar_tablas()


class _Logs:
    def __init__(self):
        self.mensajes: list[str] = []
        self._logger = logging.getLogger("vie")
        mensajes = self.mensajes

        class Manejador(logging.Handler):
            def emit(self, record):
                mensajes.append(record.getMessage())

        self._manejador = Manejador()

    def __enter__(self):
        self._logger.addHandler(self._manejador)
        return self.mensajes

    def __exit__(self, *args):
        self._logger.removeHandler(self._manejador)
        return False


def _crear_superadmin() -> tuple[TestClient, int]:
    username = f"jefe282{uuid4().hex[:8]}"
    with SessionLocal() as db:
        cuenta = User(
            username=username,
            password_hash=hash_password("clave123"),
            nombres="Jefe",
            apellidos="Plataforma",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add(cuenta)
        db.commit()
        cuenta_id = cuenta.id
    _USUARIOS_CREADOS.append(cuenta_id)
    cliente = TestClient(app)
    login(cliente, username, password="clave123", conjunto=CODIGO_PLATAFORMA)
    return cliente, cuenta_id


def _crear_conjunto(nombre: str, codigo: str) -> tuple[int, str]:
    codigo = f"b282{uuid4().hex[:6]}"
    with SessionLocal() as db:
        org = db.query(Organization).order_by(Organization.id).first()
        if org is None:
            org = Organization(name=f"Org 282 {uuid4().hex[:6]}")
            db.add(org)
            db.flush()
        conjunto = Conjunto(
            name=nombre,
            code=codigo,
            organization_id=org.id,
            active=True,
            pais="CO",
        )
        db.add(conjunto)
        db.commit()
        return conjunto.id, codigo


def _crear_admin(cliente: TestClient, conjunto_id: int, codigo: str, nombre: str = "admin282") -> tuple[int, str]:
    username = f"adm282{uuid4().hex[:8]}"
    cuenta_id = crear_cuenta_activa(
        username,
        role="admin",
        nombres="Admin",
        apellidos=nombre,
        conjunto_id=conjunto_id,
    )
    _USUARIOS_CREADOS.append(cuenta_id)
    login(cliente, username, conjunto=codigo)
    return cuenta_id, username


def _crear_usuario(conjunto_id: int, rol: str = "guarda", username: str | None = None) -> tuple[int, str]:
    nombre = username or f"usr282{uuid4().hex[:8]}"
    cuenta_id = crear_cuenta_activa(
        nombre,
        role=rol,
        nombres="Usuario",
        apellidos="DoscientosOchenta",
        conjunto_id=conjunto_id,
    )
    if cuenta_id not in _USUARIOS_CREADOS:
        _USUARIOS_CREADOS.append(cuenta_id)
    return cuenta_id, nombre


def _mock_modelo(monkeypatch, *, tiempo=None):
    llamadas: list[dict] = []

    def falso(mensajes, *, url, api_key, modelo):
        llamadas.append({"api_key": api_key, "modelo": modelo, "url": url})
        if tiempo is not None:
            asistente_soporte.registrar_uso_llamada(dict(tiempo))
        return json.dumps({"texto": "Respuesta de prueba.", "slugs": ["piscina"]})

    monkeypatch.setattr(asistente_soporte, "llamar_modelo", falso)
    return llamadas


def _config_global(**kwargs) -> None:
    datos = {
        "id": 1,
        "habilitado": True,
        "limite_diario": 0,
        "presupuesto_mensual_tokens": 0,
        "presupuesto_mensual_usd": Decimal("0"),
        "allowance_dinamica": False,
        "margen_dinamico_pct": 0,
        "delay_umbral_solicitudes": 0,
        "delay_segundos": 0,
        "presupuesto_duro": False,
    }
    datos.update(kwargs)
    with SessionLocal() as db:
        reg = db.get(AsistenteConfig, 1)
        if reg is None:
            reg = AsistenteConfig(**datos)
            db.add(reg)
        else:
            for campo, valor in datos.items():
                setattr(reg, campo, valor)
        db.commit()


def _evento(**kwargs) -> None:
    datos = {
        "username": "guarda1",
        "rol": "guarda",
        "conjunto": "Conjunto Test",
        "conjunto_id": conjunto_test_id(),
        "modelo": "modelo-test-282",
        "tokens_entrada": 100,
        "tokens_salida": 50,
        "tokens_total": 150,
        "costo_usd": Decimal("0.001000"),
        "estado": "ok",
        "clave_origen": "propia",
        "fecha_utc": asistente_soporte.fecha_utc(),
        "ahora": utcnow(),
    }
    datos.update(kwargs)
    assert asistente_presupuesto.registrar_evento_uso(**datos)


def _periodo_actual() -> dict:
    hoy = utcnow().date()
    return {
        "desde": hoy.replace(day=1).isoformat(),
        "hasta": hoy.isoformat(),
    }


# --- Migración y modelo ------------------------------------------------------


def test_migracion_columnas_y_tablas_nuevas_idempotente(tmp_path, monkeypatch):
    from app import main as main_mod

    engine_viejo = create_engine(f"sqlite:///{tmp_path / 'vie-282.db'}")
    with engine_viejo.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE asistente_uso_evento (id INTEGER PRIMARY KEY, "
            "fecha_utc VARCHAR(10) NOT NULL, username VARCHAR(50) NOT NULL, "
            "tokens_total INTEGER NOT NULL DEFAULT 0)"
        )
        conn.exec_driver_sql(
            "CREATE TABLE asistente_auditoria (id INTEGER PRIMARY KEY, "
            "actor VARCHAR(50) NOT NULL, accion VARCHAR(60) NOT NULL)"
        )
        conn.exec_driver_sql(
            "INSERT INTO asistente_uso_evento (id, fecha_utc, username, tokens_total) "
            "VALUES (1, '2026-12-01', 'guarda1', 10)"
        )
        conn.exec_driver_sql(
            "INSERT INTO asistente_auditoria (id, actor, accion) "
            "VALUES (1, 'jefe', 'ajuste')"
        )
    original_engine = main_mod.engine
    monkeypatch.setattr(main_mod, "engine", engine_viejo)
    try:
        main_mod._agregar_asistente_conjunto()
        main_mod._agregar_asistente_conjunto()
        cols_evento = {
            c["name"] for c in inspect(engine_viejo).get_columns("asistente_uso_evento")
        }
        cols_auditoria = {
            c["name"] for c in inspect(engine_viejo).get_columns("asistente_auditoria")
        }
        assert "clave_origen" in cols_evento
        assert "conjunto_id" in cols_auditoria
        with engine_viejo.begin() as conn:
            assert (
                conn.execute(
                    text("SELECT clave_origen FROM asistente_uso_evento WHERE id = 1")
                ).scalar()
                == "plataforma"
            )
            assert (
                conn.execute(
                    text("SELECT conjunto_id FROM asistente_auditoria WHERE id = 1")
                ).scalar()
                is None
            )
            indices = conn.execute(
                text(
                    "SELECT name FROM sqlite_master WHERE type = 'index' "
                    "AND name = 'ix_asistente_auditoria_conjunto_id'"
                )
            ).all()
            assert indices
    finally:
        engine_viejo.dispose()
        monkeypatch.setattr(main_mod, "engine", original_engine)

    # En la base real de la suite la migración completa crea las tablas nuevas.
    main_mod._ensure_schema()
    main_mod._ensure_schema()
    tablas = set(inspect(main_mod.engine).get_table_names())
    assert {"asistente_config_conjunto", "asistente_precio_conjunto"} <= tablas
    assert "clave_origen" in {
        c["name"] for c in inspect(main_mod.engine).get_columns("asistente_uso_evento")
    }
    assert "conjunto_id" in {
        c["name"] for c in inspect(main_mod.engine).get_columns("asistente_auditoria")
    }


def test_evento_sin_origen_explicito_queda_como_plataforma():
    _evento(clave_origen="plataforma")
    with SessionLocal() as db:
        evento = db.query(AsistenteUsoEvento).one()
        assert evento.clave_origen == "plataforma"
    asistente_presupuesto.registrar_evento_uso(
        username="guarda1", conjunto_id=conjunto_test_id(), estado="ok"
    )
    with SessionLocal() as db:
        assert db.query(AsistenteUsoEvento).filter_by(clave_origen="plataforma").count() == 2


# --- Estado, clave propia y herencia ----------------------------------------


def test_sin_clave_propia_hereda_y_guarda_reemplaza_elimina(client, monkeypatch):
    login(client, "admin1")
    estado = client.get("/api/admin/asistente/estado").json()
    assert estado["ok"] is True
    datos = estado["estado"]
    assert datos["origen_efectivo"] == "plataforma"
    assert datos["tiene_clave_propia"] is False
    assert datos["clave_propia_legible"] is False
    assert datos["plataforma_habilitada"] is True
    assert datos["disponible"] is True
    assert datos["presupuesto"] is None
    assert CLAVE_PLATAFORMA not in json.dumps(estado)

    pagina = client.get("/admin/asistente").text
    assert "id=\"centro-costos\"" in pagina
    assert "id=\"asistente-onboarding\"" in pagina
    assert "id=\"resumen\"" not in pagina
    assert "Conjunto Test" in pagina
    assert "value=\"" + CLAVE_PLATAFORMA not in pagina
    assert "type=\"password\" autocomplete=\"new-password\"" in pagina
    assert CLAVE_PLATAFORMA not in pagina
    assert CLAVE_PROPIA not in pagina

    # Sin clave propia el dashboard y presupuesto propios están en pausa.
    for ruta in (
        "/api/admin/asistente/resumen",
        "/api/admin/asistente/usuarios",
        "/api/admin/asistente/eventos",
    ):
        r = client.get(ruta)
        assert r.status_code == 409, (ruta, r.text)
        assert r.json()["motivo"] == "sin_clave_propia"

    with _Logs() as logs:
        r = client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA})
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True
    estado = r.json()["estado"]
    assert estado["origen_efectivo"] == "propia"
    assert estado["clave_propia_legible"] is True
    assert estado["presupuesto"] is not None
    assert CLAVE_PROPIA not in r.text
    assert all(CLAVE_PROPIA not in m for m in logs)

    with SessionLocal() as db:
        reg = db.query(AsistenteConfigConjunto).one()
        assert reg.conjunto_id == conjunto_test_id()
        assert reg.api_key_cifrada and CLAVE_PROPIA not in reg.api_key_cifrada
        assert integraciones.descifrar(reg.api_key_cifrada) == {"api_key": CLAVE_PROPIA}
        auditorias = db.query(AsistenteAuditoria).order_by(AsistenteAuditoria.id).all()
        assert [a.accion for a in auditorias] == ["clave_propia_guardada"]
        assert auditorias[0].conjunto_id == conjunto_test_id()
        assert auditorias[0].actor == "admin1"
        assert CLAVE_PROPIA not in auditorias[0].detalle

    pagina = client.get("/admin/asistente").text
    assert "id=\"resumen\"" in pagina
    assert "id=\"configuracion-costos\"" in pagina
    assert "id=\"clave-api\"" in pagina
    assert "id=\"dialogo-eliminar-clave\"" in pagina
    assert "id=\"asistente-onboarding\"" not in pagina
    assert CLAVE_PROPIA not in pagina
    assert "value=\"" in pagina  # hay inputs numéricos, no la clave
    campo_clave = re.search(r'<input id="form-clave-reemplazar-input"[^>]*>', pagina).group(0)
    assert "type=\"password\"" in campo_clave
    assert "value=" not in campo_clave
    assert "autocomplete=\"new-password\"" in campo_clave
    assert CLAVE_PLATAFORMA not in pagina

    # Reemplazar clave deja constancia sin exponer secretos.
    with _Logs() as logs:
        r = client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA_2})
    assert r.status_code == 200, r.text
    assert CLAVE_PROPIA_2 not in r.text
    assert all(CLAVE_PROPIA_2 not in m for m in logs)
    with SessionLocal() as db:
        reg = db.query(AsistenteConfigConjunto).one()
        assert integraciones.descifrar(reg.api_key_cifrada) == {
            "api_key": CLAVE_PROPIA_2
        }
        acciones = [
            fila.accion
            for fila in db.query(AsistenteAuditoria)
            .order_by(AsistenteAuditoria.id)
            .all()
        ]
        assert acciones[-1] == "clave_propia_reemplazada"
        for fila in db.query(AsistenteAuditoria).all():
            assert CLAVE_PROPIA not in (fila.detalle or "")
            assert CLAVE_PROPIA_2 not in (fila.detalle or "")

    for invalido in ("", "   ", "clave con espacio", "clave\nnueva", "x" * (asistente_soporte.MAX_API_KEY + 1), 123, True, None):
        r = client.post("/api/admin/asistente/clave", json={"api_key": invalido})
        assert r.status_code == 400, (invalido, r.text)
        assert r.json()["motivo"] == "clave_invalida"
        assert CLAVE_PROPIA_2 not in r.text

    with _Logs() as logs:
        r = client.delete("/api/admin/asistente/clave")
    assert r.status_code == 200, r.text
    estado = r.json()["estado"]
    assert estado["origen_efectivo"] == "plataforma"
    assert estado["tiene_clave_propia"] is False
    assert estado["presupuesto"] is None
    assert all(CLAVE_PROPIA_2 not in m for m in logs)
    with SessionLocal() as db:
        reg = db.query(AsistenteConfigConjunto).one()
        assert reg.api_key_cifrada is None
        assert db.query(AsistenteAuditoria).order_by(AsistenteAuditoria.id.desc()).first().accion == "clave_propia_eliminada"


def test_falta_credentials_key_no_guarda_clave_propia(client, monkeypatch):
    monkeypatch.setenv("VIE_CREDENTIALS_KEY", "")
    login(client, "admin1")
    r = client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA})
    assert r.status_code == 400, r.text
    assert "VIE_CREDENTIALS_KEY" in r.json()["detail"]
    with SessionLocal() as db:
        assert db.query(AsistenteConfigConjunto).count() == 0
    estado = client.get("/api/admin/asistente/estado").json()["estado"]
    assert estado["cifrado_configurado"] is False
    assert CLAVE_PROPIA not in json.dumps(estado)


def test_clave_propia_ilegible_no_cae_a_plataforma(client, monkeypatch):
    login(client, "admin1")
    assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA}).status_code == 200
    token = client.post("/api/admin/asistente/export-token").json()["token"]
    monkeypatch.setenv("VIE_CREDENTIALS_KEY", "otra-clave-de-cifrado")
    monkeypatch.setenv("VIE_AGENTE_API_KEY", CLAVE_PLATAFORMA)

    anonimo = TestClient(app)
    r = anonimo.get(
        "/api/admin/asistente/exportar",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 401
    assert CLAVE_PROPIA not in r.text

    estado = client.get("/api/admin/asistente/estado").json()["estado"]
    assert estado["origen_efectivo"] == "ilegible"
    assert estado["clave_propia_ilegible"] is True
    assert estado["modelo_configurado"] is False
    assert estado["disponible"] is False
    assert estado["presupuesto"] is None
    assert CLAVE_PROPIA not in json.dumps(estado)

    pagina = client.get("/admin/asistente").text
    assert "id=\"asistente-onboarding\"" not in pagina
    assert "id=\"resumen\"" not in pagina
    assert "name=\"api_key\" type=\"password\"" in pagina
    assert CLAVE_PROPIA not in pagina

    llamadas = _mock_modelo(monkeypatch, tiempo={"tokens_entrada": 10, "tokens_salida": 5, "tokens_total": 15})
    login(client, "guarda1")
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
    assert r.status_code == 503, r.text
    assert r.json()["motivo"] == "api_key_ilegible"
    assert r.json()["estado"]["motivo"] == "api_key_ilegible"
    assert llamadas == []
    with SessionLocal() as db:
        assert db.query(AsistenteUsoEvento).count() == 0

    # Reemplazar la clave ilegible con el cifrado vigente la recupera.
    login(client, "admin1")
    r = client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA_2})
    assert r.status_code == 200, r.text
    estado = r.json()["estado"]
    assert estado["origen_efectivo"] == "propia"
    assert estado["disponible"] is True


def test_interruptor_global_manda_sobre_clave_propia(client, monkeypatch):
    login(client, "admin1")
    assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA}).status_code == 200
    _config_global(habilitado=False)
    estado = client.get("/api/admin/asistente/estado").json()["estado"]
    assert estado["origen_efectivo"] == "propia"
    assert estado["plataforma_habilitada"] is False
    assert estado["habilitado"] is False
    assert estado["disponible"] is False
    assert estado["motivo"] == "desactivado"
    assert estado["presupuesto"] is not None

    pagina = client.get("/admin/asistente").text
    assert "Desactivado por plataforma" in pagina
    assert "id=\"clave-api\"" in pagina

    llamadas = _mock_modelo(monkeypatch, tiempo={"tokens_entrada": 10, "tokens_salida": 5, "tokens_total": 15})
    login(client, "guarda1")
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
    assert r.status_code == 503, r.text
    assert r.json()["motivo"] == "desactivado"
    assert llamadas == []

    # La configuración propia se puede editar mientras sigue desactivado.
    login(client, "admin1")
    r = client.patch(
        "/api/admin/asistente/presupuesto",
        json={"presupuesto_mensual_tokens": 500, "presupuesto_duro": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["presupuesto"]["mensual_tokens"] == 500

    _config_global(habilitado=True)
    login(client, "guarda1")
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
    assert r.status_code == 200, r.text
    assert [c["api_key"] for c in llamadas] == [CLAVE_PROPIA]
    with SessionLocal() as db:
        evento = db.query(AsistenteUsoEvento).one()
        assert evento.clave_origen == "propia"
        assert db.query(AsistenteUsoDiario).count() == 0


def test_revalida_interruptor_global_justo_antes_de_llamar_con_clave_propia(
    client, monkeypatch
):
    login(client, "admin1")
    assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA}).status_code == 200
    assert (
        client.patch(
            "/api/admin/asistente/presupuesto",
            json={"presupuesto_mensual_tokens": 1000},
        ).status_code
        == 200
    )
    llamadas = _mock_modelo(monkeypatch)
    original = asistente_soporte.construir_mensajes
    apagado = {"hecho": False}

    def construir_y_apagar(*args, **kwargs):
        if not apagado["hecho"]:
            apagado["hecho"] = True
            _config_global(habilitado=False)
        return original(*args, **kwargs)

    monkeypatch.setattr(asistente_soporte, "construir_mensajes", construir_y_apagar)
    login(client, "guarda1")
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
    assert r.status_code == 503, r.text
    assert r.json()["motivo"] == "desactivado"
    assert llamadas == []
    with SessionLocal() as db:
        eventos = db.query(AsistenteUsoEvento).all()
        assert len(eventos) == 1
        assert eventos[0].estado == "rechazada"
        assert eventos[0].motivo == "desactivado"
        assert eventos[0].clave_origen == "propia"


# --- Resolución, presupuestos y precios -------------------------------------


def test_clave_propia_en_uso_y_plataforma_aislados(client, monkeypatch):
    _config_global(limite_diario=1, presupuesto_mensual_tokens=1000)
    login(client, "admin1")
    assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA}).status_code == 200
    r = client.patch(
        "/api/admin/asistente/presupuesto",
        json={
            "presupuesto_mensual_tokens": 100,
            "presupuesto_mensual_usd": "0.5",
            "presupuesto_duro": True,
            "precios": [
                {
                    "modelo": "modelo-test-282",
                    "entrada_usd_millon": "2",
                    "salida_usd_millon": "4",
                }
            ],
        },
    )
    assert r.status_code == 200, r.text
    bloque = r.json()["presupuesto"]
    assert bloque["mensual_tokens"] == 100
    assert bloque["mensual_costo_usd"] == "0.500000"
    assert bloque["presupuesto_duro"] is True
    assert [p for p in bloque["precios"] if p["modelo"] == "modelo-test-282"] == [
        {
            "modelo": "modelo-test-282",
            "entrada_usd_millon": "2.000000",
            "salida_usd_millon": "4.000000",
            "origen": "propio",
            "entrada_global_usd_millon": None,
            "salida_global_usd_millon": None,
        }
    ]
    with SessionLocal() as db:
        auditoria = (
            db.query(AsistenteAuditoria)
            .filter_by(accion="presupuesto_conjunto_actualizado")
            .one()
        )
        assert auditoria.conjunto_id == conjunto_test_id()
        assert CLAVE_PROPIA not in auditoria.detalle

    # Un admin de otro conjunto tiene su propia clave y configuración aislada.
    cid_b, codigo_b = _crear_conjunto("Conjunto B 282", "b282")
    admin_b = TestClient(app)
    _crear_admin(admin_b, cid_b, codigo_b, "B")
    assert admin_b.post("/api/admin/asistente/clave", json={"api_key": "sk-b-282"}).status_code == 200
    assert (
        admin_b.patch(
            "/api/admin/asistente/presupuesto",
            json={"presupuesto_mensual_tokens": 0, "precios": []},
        ).status_code
        == 200
    )
    _config_global(limite_diario=0, presupuesto_mensual_tokens=0, presupuesto_mensual_usd=0)

    llamadas = _mock_modelo(
        monkeypatch,
        tiempo={"tokens_entrada": 100, "tokens_salida": 50, "tokens_total": 150},
    )
    login(client, "guarda1")
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
    assert r.status_code == 200, r.text
    assert llamadas[-1]["api_key"] == CLAVE_PROPIA
    with SessionLocal() as db:
        evento = db.query(AsistenteUsoEvento).one()
        assert evento.clave_origen == "propia"
        assert evento.conjunto_id == conjunto_test_id()
        assert Decimal(str(evento.costo_usd)) == Decimal("0.000400")
        assert db.query(AsistenteUsoDiario).count() == 0
        # El precio global no se ve afectado por el override del conjunto.
        assert db.query(AsistentePrecio).count() == 0
        assert db.query(AsistentePrecioConjunto).count() == 1

    # Usuario del conjunto B (con clave propia) usa la de B, no la de A.
    _, usuario_b = _crear_usuario(cid_b, rol="guarda")
    cliente_b = TestClient(app)
    login(cliente_b, usuario_b, conjunto=codigo_b)
    r = cliente_b.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
    assert r.status_code == 200, r.text
    assert llamadas[-1]["api_key"] == "sk-b-282"
    with SessionLocal() as db:
        eventos = db.query(AsistenteUsoEvento).order_by(AsistenteUsoEvento.id).all()
        assert [e.clave_origen for e in eventos] == ["propia", "propia"]
        assert eventos[1].conjunto_id == cid_b
        assert eventos[1].costo_usd == Decimal("0.000000")  # sin precio global
        # La keys de B y A no son intercambiables.
        assert integraciones.descifrar(
            db.query(AsistenteConfigConjunto)
            .filter_by(conjunto_id=cid_b)
            .one()
            .api_key_cifrada
        ) == {"api_key": "sk-b-282"}

    # Un tercer conjunto sin clave propia hereda la clave de plataforma.
    cid_c, codigo_c = _crear_conjunto("Conjunto C 282", "b282")
    _, usuario_c = _crear_usuario(cid_c, rol="guarda")
    cliente_c = TestClient(app)
    login(cliente_c, usuario_c, conjunto=codigo_c)
    r = cliente_c.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
    assert r.status_code == 200, r.text
    assert llamadas[-1]["api_key"] == CLAVE_PLATAFORMA
    with SessionLocal() as db:
        eventos = db.query(AsistenteUsoEvento).order_by(AsistenteUsoEvento.id).all()
        assert [e.clave_origen for e in eventos] == ["propia", "propia", "plataforma"]
        assert eventos[2].conjunto_id == cid_c
        assert eventos[2].costo_usd == Decimal("0.000000")


def test_precios_override_y_fallback_global_por_modelo():
    cid_b, codigo_b = _crear_conjunto("Conjunto Precios 282", "b282")
    with SessionLocal() as db:
        db.add_all(
            [
                AsistentePrecio(
                    modelo="modelo-test-282",
                    entrada_usd_millon=Decimal("1"),
                    salida_usd_millon=Decimal("3"),
                ),
                AsistentePrecio(
                    modelo="modelo-solo-global",
                    entrada_usd_millon=Decimal("5"),
                    salida_usd_millon=Decimal("7"),
                ),
            ]
        )
        db.commit()
    cliente = TestClient(app)
    _crear_admin(cliente, cid_b, codigo_b, "Precios")
    assert cliente.post("/api/admin/asistente/clave", json={"api_key": "sk-precios-282"}).status_code == 200
    r = cliente.patch(
        "/api/admin/asistente/presupuesto",
        json={
            "precios": [
                {
                    "modelo": "modelo-test-282",
                    "entrada_usd_millon": "2",
                    "salida_usd_millon": "4",
                }
            ]
        },
    )
    assert r.status_code == 200, r.text
    precios = {fila["modelo"]: fila for fila in r.json()["presupuesto"]["precios"]}
    assert precios["modelo-test-282"]["origen"] == "propio"
    assert precios["modelo-test-282"]["entrada_usd_millon"] == "2.000000"
    assert precios["modelo-solo-global"]["origen"] == "plataforma"
    assert precios["modelo-solo-global"]["entrada_usd_millon"] == "5.000000"
    with SessionLocal() as db:
        efectivos = asistente_presupuesto.precios_por_modelo(db, conjunto_id=cid_b)
        assert efectivos["modelo-test-282"]["entrada_usd_millon"] == Decimal("2.000000")
        assert efectivos["modelo-solo-global"]["entrada_usd_millon"] == Decimal("5.000000")
        globales = asistente_presupuesto.precios_por_modelo(db)
        assert globales["modelo-test-282"]["entrada_usd_millon"] == Decimal("1.000000")


def test_presupuesto_duro_y_umbral_propios_solo_afectan_al_conjunto(client, monkeypatch):
    login(client, "admin1")
    assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA}).status_code == 200
    assert client.patch(
        "/api/admin/asistente/presupuesto",
        json={"presupuesto_mensual_tokens": 100, "presupuesto_duro": True},
    ).status_code == 200
    _evento(tokens_total=150, costo_usd=Decimal("0.010000"), clave_origen="propia")

    llamadas = _mock_modelo(monkeypatch)
    login(client, "guarda1")
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
    assert r.status_code == 429, r.text
    cuerpo = r.json()
    assert cuerpo["motivo"] == "presupuesto_agotado"
    assert llamadas == []
    with SessionLocal() as db:
        ultimo = db.query(AsistenteUsoEvento).order_by(AsistenteUsoEvento.id.desc()).first()
        assert ultimo.estado == "rechazada"
        assert ultimo.motivo == "presupuesto_agotado"
        assert ultimo.clave_origen == "propia"
        assert db.query(AsistenteUsoDiario).count() == 0

    # El presupuesto global no está agotado para otro conjunto.
    cid_b, codigo_b = _crear_conjunto("Conjunto Duro 282", "b282")
    _, usuario_b = _crear_usuario(cid_b, rol="guarda")
    cliente_b = TestClient(app)
    login(cliente_b, usuario_b, conjunto=codigo_b)
    r = cliente_b.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
    assert r.status_code == 200, r.text
    assert len(llamadas) == 1
    assert llamadas[0]["api_key"] == CLAVE_PLATAFORMA

    # Umbral y demora propios rechazan sin afectar a plataforma.
    login(client, "admin1")
    assert client.patch(
        "/api/admin/asistente/presupuesto",
        json={
            "presupuesto_mensual_tokens": 0,
            "presupuesto_duro": False,
            "delay_umbral_solicitudes": 1,
            "delay_segundos": 15,
        },
    ).status_code == 200
    _config_global(limite_diario=0, presupuesto_duro=False, delay_umbral_solicitudes=0)
    llamadas.clear()
    _, guarda_umbral = _crear_usuario(conjunto_test_id(), rol="guarda")
    login(client, guarda_umbral)
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
    assert r.status_code == 200, r.text
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
    assert r.status_code == 429, r.text
    assert r.json()["motivo"] == "umbral"
    assert r.headers["Retry-After"] == "15"
    assert len(llamadas) == 1
    with SessionLocal() as db:
        ultimo = db.query(AsistenteUsoEvento).order_by(AsistenteUsoEvento.id.desc()).first()
        assert ultimo.motivo == "umbral"
        assert ultimo.clave_origen == "propia"


def test_cupo_diario_global_no_lo_consume_la_clave_propia(client, monkeypatch):
    _config_global(limite_diario=1)
    login(client, "admin1")
    assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA}).status_code == 200
    llamadas = _mock_modelo(
        monkeypatch,
        tiempo={"tokens_entrada": 10, "tokens_salida": 5, "tokens_total": 15},
    )
    login(client, "guarda1")
    for _ in range(2):
        r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
        assert r.status_code == 200, r.text
    with SessionLocal() as db:
        assert db.query(AsistenteUsoDiario).count() == 0
        assert db.query(AsistenteUsoEvento).filter_by(clave_origen="propia").count() == 2

    # El cupo diario de plataforma sigue disponible para el otro conjunto.
    cid_b, codigo_b = _crear_conjunto("Conjunto Cupo 282", "b282")
    _, usuario_b = _crear_usuario(cid_b, rol="guarda")
    cliente_b = TestClient(app)
    login(cliente_b, usuario_b, conjunto=codigo_b)
    r = cliente_b.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
    assert r.status_code == 200, r.text
    r = cliente_b.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA})
    assert r.status_code == 429, r.text
    assert r.json()["motivo"] == "cupo_agotado"


# --- Dashboard, usuarios, eventos y exportación -----------------------------


def _preparar_dos_conjuntos(client, admin_b):
    login(client, "admin1")
    assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA}).status_code == 200
    assert client.patch(
        "/api/admin/asistente/presupuesto",
        json={"presupuesto_mensual_tokens": 10_000, "presupuesto_mensual_usd": "10"},
    ).status_code == 200
    cid_b, codigo_b = _crear_conjunto("Conjunto B Dashboard", "b282")
    _crear_admin(admin_b, cid_b, codigo_b, "Dashboard")
    assert admin_b.post("/api/admin/asistente/clave", json={"api_key": "sk-b-dashboard-282"}).status_code == 200
    assert admin_b.patch(
        "/api/admin/asistente/presupuesto",
        json={"presupuesto_mensual_tokens": 20_000, "presupuesto_mensual_usd": "20"},
    ).status_code == 200
    usuario_b_id, usuario_b = _crear_usuario(cid_b, rol="guarda")
    return cid_b, codigo_b, usuario_b


def test_resumen_usuarios_eventos_dashboard_solo_del_conjunto(client, monkeypatch):
    admin_b = TestClient(app)
    cid_b, codigo_b, usuario_b = _preparar_dos_conjuntos(client, admin_b)
    periodo = _periodo_actual()
    _evento(
        username="guarda1",
        rol="guarda",
        conjunto="Edificio Santafé",
        tokens_total=150,
        costo_usd=Decimal("0.002000"),
    )
    _evento(username="residente1", rol="residente", tokens_total=50, costo_usd=Decimal("0.001000"))
    _evento(username="guarda1", estado="demorada", tokens_total=0, costo_usd=0, motivo="demora")
    _evento(username="guarda1", rol="guarda", clave_origen="plataforma", tokens_total=999, costo_usd=Decimal("9.000000"))
    _evento(
        username=usuario_b,
        rol="guarda",
        conjunto="Conjunto B Dashboard",
        conjunto_id=cid_b,
        tokens_total=777,
        costo_usd=Decimal("7.000000"),
    )
    _evento(
        username=usuario_b,
        rol="guarda",
        conjunto="Conjunto B Dashboard",
        conjunto_id=cid_b,
        clave_origen="plataforma",
        tokens_total=555,
        costo_usd=Decimal("5.000000"),
    )

    login(client, "admin1")
    r = client.get(
        f"/api/admin/asistente/resumen?desde={periodo['desde']}&hasta={periodo['hasta']}"
    )
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["ok"] is True
    assert datos["totales"]["solicitudes"] == 3
    assert datos["totales"]["tokens_total"] == 200
    assert datos["totales"]["costo_usd"] == "0.003000"
    assert datos["presupuesto"]["mensual_tokens"] == 10_000
    assert datos["presupuesto"]["mensual_costo_usd"] == "10.000000"
    assert datos["serie_diaria"][-1]["tokens_total"] == 200
    assert {fila["username"] for fila in datos["top_usuarios"]} == {"guarda1", "residente1"}
    assert all("allowance_diaria" not in fila for fila in datos["top_usuarios"])
    assert CLAVE_PROPIA not in r.text

    r = client.get(
        f"/api/admin/asistente/usuarios?desde={periodo['desde']}&hasta={periodo['hasta']}"
    )
    assert r.status_code == 200, r.text
    usuarios = r.json()["usuarios"]
    assert {fila["username"] for fila in usuarios} <= {
        "admin1",
        "guarda1",
        "residente1",
        "residente2",
    }
    assert usuario_b not in {fila["username"] for fila in usuarios}
    assert all("allowance_diaria" not in fila for fila in usuarios)
    r = client.get(
        f"/api/admin/asistente/usuarios?desde={periodo['desde']}&hasta={periodo['hasta']}&buscar={usuario_b}"
    )
    assert r.status_code == 200
    assert r.json()["usuarios"] == []

    r = client.get(
        f"/api/admin/asistente/eventos?desde={periodo['desde']}&hasta={periodo['hasta']}"
    )
    assert r.status_code == 200, r.text
    eventos = r.json()["eventos"]
    assert r.json()["total"] == 3
    assert {e["username"] for e in eventos} <= {"guarda1", "residente1"}
    assert all(e["clave_origen"] == "propia" for e in eventos)
    assert usuario_b not in {e["username"] for e in eventos}
    assert all(e["tokens_total"] != 999 for e in eventos)
    assert r.json()["pagina"] == 1

    # Página HTML: datos y marca de alcance solo del conjunto.
    pagina = client.get("/admin/asistente").text
    assert "Conjunto Test" in pagina
    assert "Solo tu conjunto" in pagina
    assert "guarda1" in pagina
    assert usuario_b not in pagina
    assert "Conjunto B Dashboard" not in pagina
    assert CLAVE_PROPIA not in pagina
    assert "id=\"configuracion-costos-form\"" in pagina
    assert "id=\"precios-cuerpo\"" in pagina
    assert "id=\"dialogo-eliminar-clave\"" in pagina
    assert "id=\"asistente-config\"" not in pagina
    assert "id=\"asistente-uso\"" not in pagina

    # Exportación JSON/CSV con sesión: mismas filas propias y sin fuga de B.
    r = client.get(
        f"/api/admin/asistente/exportar?desde={periodo['desde']}&hasta={periodo['hasta']}&formato=json"
    )
    assert r.status_code == 200, r.text
    payload = r.json()
    assert payload["total"] == 3
    assert payload["conjunto"] == "Conjunto Test"
    assert all(fila["username"] != usuario_b for fila in payload["filas"])
    assert all(fila["clave_origen"] == "propia" for fila in payload["filas"])
    assert {fila["username"] for fila in payload["filas"]} <= {"guarda1", "residente1"}
    assert "clave" not in json.dumps(payload, ensure_ascii=False).lower().replace("clave_origen", "")

    r = client.get(
        f"/api/admin/asistente/exportar?desde={periodo['desde']}&hasta={periodo['hasta']}&formato=csv"
    )
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    assert "Conjunto-Test" in r.headers["content-disposition"]
    assert r.content.startswith(b"\xef\xbb\xbf")
    texto_csv = r.content.decode("utf-8-sig")
    lineas = texto_csv.splitlines()
    assert lineas[0].startswith("fecha_utc,hora_utc,username")
    assert "clave_origen" in lineas[0]
    assert "propia" in "\n".join(lineas[1:])
    assert "Edificio Santafé" in texto_csv
    assert usuario_b not in texto_csv
    assert CLAVE_PROPIA not in texto_csv

    # Filtros por otro conjunto en query se rechazan.
    for ruta in (
        "/api/admin/asistente/resumen",
        "/api/admin/asistente/usuarios",
        "/api/admin/asistente/eventos",
        "/api/admin/asistente/exportar",
    ):
        r = client.get(f"{ruta}?conjunto_id={cid_b}")
        assert r.status_code == 403, (ruta, r.text)
    assert client.patch(
        f"/api/admin/asistente/presupuesto?conjunto_id={cid_b}",
        json={"presupuesto_mensual_tokens": 1},
    ).status_code == 403

    # El resumen global del superadmin no incluye el uso con clave propia.
    superadmin, _ = _crear_superadmin()
    r = superadmin.get(
        f"/api/plataforma/asistente/resumen?desde={periodo['desde']}&hasta={periodo['hasta']}"
    )
    assert r.status_code == 200, r.text
    global_datos = r.json()
    assert global_datos["totales"]["tokens_total"] == 999 + 555
    assert global_datos["presupuesto"]["mensual_tokens"] == 0


def test_resumen_top_usuarios_homonimos_no_mezcla_datos_de_otro_conjunto(client):
    cid_b, _ = _crear_conjunto("Conjunto B Homónimos 282", "b282")
    casos = []
    for etiqueta, nombres, apellidos in (
        ("a", "PropiaA", "CorrectaA"),
        ("b", "PropiaB", "CorrectaB"),
    ):
        username = f"hom282{etiqueta}{uuid4().hex[:6]}"
        id_b = crear_cuenta_activa(
            username,
            role="residente",
            nombres="Intruso",
            apellidos="Ajeno",
            conjunto_id=cid_b,
        )
        # La cuenta de A se crea después para que la antigua búsqueda global
        # por username eligiera la de B (id menor) y provocara la fuga.
        id_a = crear_cuenta_activa(
            username,
            role="guarda",
            nombres=nombres,
            apellidos=apellidos,
            conjunto_id=conjunto_test_id(),
        )
        _USUARIOS_CREADOS.extend([id_b, id_a])
        casos.append((username, id_a, id_b))
    login(client, "admin1")
    assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA}).status_code == 200
    periodo = _periodo_actual()
    username_a, id_a_1, _ = casos[0]
    username_b, id_b_2, _ = casos[1]
    _evento(
        username=username_a,
        rol="",
        user_id=id_a_1,
        conjunto="",
        conjunto_id=conjunto_test_id(),
        tokens_total=200,
        costo_usd=Decimal("0.002000"),
        clave_origen="propia",
    )
    # Evento legado sin user_id: debe resolver la cuenta de A por conjunto_id.
    _evento(
        username=username_b,
        rol="",
        user_id=None,
        conjunto="",
        conjunto_id=conjunto_test_id(),
        tokens_total=100,
        costo_usd=Decimal("0.001000"),
        clave_origen="propia",
    )
    r = client.get(
        f"/api/admin/asistente/resumen?desde={periodo['desde']}&hasta={periodo['hasta']}"
    )
    assert r.status_code == 200, r.text
    top = {fila["username"]: fila for fila in r.json()["top_usuarios"]}
    for username, nombres, apellidos in (
        (username_a, "PropiaA", "CorrectaA"),
        (username_b, "PropiaB", "CorrectaB"),
    ):
        fila = top[username]
        assert fila["nombre"] == f"{nombres} {apellidos}"
        assert fila["rol"] == "guarda"
        assert fila["conjunto"] == "Conjunto Test"
    assert "Intruso" not in r.text
    assert "Ajeno" not in r.text


def test_politica_usuario_homonimos_usa_user_id_y_conjunto_sin_mezclar():
    superadmin, _ = _crear_superadmin()
    cid_b, _ = _crear_conjunto("Conjunto B Políticas 282", "b282")
    username = f"pol282{uuid4().hex[:6]}"
    id_b = crear_cuenta_activa(
        username,
        role="residente",
        nombres="HomonimoB",
        apellidos="Ajeno",
        conjunto_id=cid_b,
    )
    id_a = crear_cuenta_activa(
        username,
        role="guarda",
        nombres="HomonimoA",
        apellidos="Propio",
        conjunto_id=conjunto_test_id(),
    )
    _USUARIOS_CREADOS.extend([id_b, id_a])

    r = superadmin.patch(
        f"/api/plataforma/asistente/usuarios/{username}",
        json={"allowance_diaria": 9},
    )
    assert r.status_code == 409, r.text
    assert r.json()["motivo"] == "usuario_ambiguo"

    r = superadmin.patch(
        f"/api/plataforma/asistente/usuarios/{username}?user_id={id_a}",
        json={"allowance_diaria": 2, "delay_segundos": 15},
    )
    assert r.status_code == 200, r.text
    assert r.json()["usuario"]["allowance_diaria"] == 2
    assert r.json()["usuario"]["delay_segundos"] == 15
    r = superadmin.patch(
        f"/api/plataforma/asistente/usuarios/{username}?conjunto_id={cid_b}",
        json={"allowance_diaria": 4},
    )
    assert r.status_code == 200, r.text
    assert r.json()["usuario"]["allowance_diaria"] == 4

    with SessionLocal() as db:
        filas = (
            db.query(AsistenteUsuarioPolitica)
            .filter(AsistenteUsuarioPolitica.username == username)
            .all()
        )
        por_user = {fila.user_id: fila for fila in filas}
        assert set(por_user) == {id_a, id_b}
        assert por_user[id_a].allowance_diaria == 2
        assert por_user[id_a].delay_segundos == 15
        assert por_user[id_b].allowance_diaria == 4
        assert por_user[id_b].delay_segundos == 0
        assert asistente_presupuesto.obtener_politica(
            db, username, user_id=id_a
        ).user_id == id_a
        assert asistente_presupuesto.obtener_politica(
            db, username, user_id=id_b
        ).user_id == id_b

        db.delete(por_user[id_b])
        db.commit()
        assert asistente_presupuesto.obtener_politica(
            db, username, user_id=id_b
        ) is None
        db.add(
            AsistenteUsuarioPolitica(
                username=username, user_id=None, allowance_diaria=1
            )
        )
        db.commit()
        # Con dos homónimos, la fila legada es ambigua y no aplica a ninguno.
        assert asistente_presupuesto.obtener_politica(
            db, username, user_id=id_b
        ) is None
        assert asistente_presupuesto.obtener_politica(
            db, username.upper(), user_id=id_b
        ) is None
        assert asistente_presupuesto.obtener_politica(
            db, username, user_id=id_a
        ).user_id == id_a

    username_unico = f"leg282{uuid4().hex[:6]}"
    id_unico = crear_cuenta_activa(
        username_unico,
        role="guarda",
        nombres="Unico",
        apellidos="Legado",
        conjunto_id=conjunto_test_id(),
    )
    _USUARIOS_CREADOS.append(id_unico)
    with SessionLocal() as db:
        db.add(
            AsistenteUsuarioPolitica(
                username=username_unico, user_id=None, allowance_diaria=3
            )
        )
        db.commit()
        legado = asistente_presupuesto.obtener_politica(
            db, username_unico, user_id=id_unico
        )
        assert legado is not None
        assert legado.user_id is None
        assert legado.allowance_diaria == 3
        assert asistente_presupuesto.obtener_politica(
            db, username_unico.upper(), user_id=id_unico
        ).allowance_diaria == 3

    r = superadmin.patch(
        f"/api/plataforma/asistente/usuarios/{username}?user_id={id_unico}",
        json={"allowance_diaria": 8},
    )
    assert r.status_code == 404, r.text


def test_exportar_conjunto_verifica_limite_antes_de_validar_bearer(client, monkeypatch):
    from app.routers import api as api_mod

    def limite_agotado(*args, **kwargs):
        raise api_mod.HTTPException(429, "demasiados_intentos")

    monkeypatch.setattr(api_mod, "verificar_limite", limite_agotado)
    anonimo = TestClient(app)
    r = anonimo.get(
        "/api/admin/asistente/exportar",
        headers={"Authorization": "Bearer token-invalido"},
    )
    assert r.status_code == 429


def test_exportar_conjunto_bd_error_en_autorizacion_responde_503(client, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError

    from app import asistente_conjunto as conjunto_mod

    def falla(*args, **kwargs):
        raise SQLAlchemyError("bd caida")

    monkeypatch.setattr(conjunto_mod, "validar_token_exportacion_conjunto", falla)
    anonimo = TestClient(app)
    r = anonimo.get(
        "/api/admin/asistente/exportar",
        headers={"Authorization": "Bearer token-invalido"},
    )
    assert r.status_code == 503, r.text
    assert r.json()["motivo"] == "almacenamiento_no_disponible"


def test_token_exportacion_conjunto_revocable_y_aislado(client):
    admin_b = TestClient(app)
    cid_b, codigo_b, usuario_b = _preparar_dos_conjuntos(client, admin_b)
    periodo = _periodo_actual()
    _evento(username="guarda1", tokens_total=150, costo_usd=Decimal("0.002000"))
    _evento(
        username=usuario_b,
        conjunto="Conjunto B Dashboard",
        conjunto_id=cid_b,
        tokens_total=777,
        costo_usd=Decimal("7.000000"),
    )

    login(client, "admin1")
    with _Logs() as logs:
        r = client.post("/api/admin/asistente/export-token")
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["ok"] is True and datos["activo"] is True
    token_a = datos["token"]
    hash_a = asistente_presupuesto.hash_token_exportacion(token_a)
    assert token_a not in r.text.replace(token_a, "", 1)  # una sola aparición en la respuesta
    assert all(token_a not in m and hash_a not in m for m in logs)
    with SessionLocal() as db:
        reg = db.query(AsistenteConfigConjunto).filter_by(conjunto_id=conjunto_test_id()).one()
        assert reg.export_token_hash == hash_a
        assert reg.export_token_hash != token_a
        auditoria = db.query(AsistenteAuditoria).filter_by(
            accion="export_token_conjunto_generado"
        ).one()
        assert auditoria.conjunto_id == conjunto_test_id()
        assert token_a not in auditoria.detalle and hash_a not in auditoria.detalle

    # Estado no devuelve token ni hash.
    r = client.get("/api/admin/asistente/export-token/estado")
    assert r.status_code == 200
    assert r.json()["activo"] is True
    assert token_a not in r.text and hash_a not in r.text
    assert "hash" not in r.json() and "token" not in r.json()

    anonimo = TestClient(app)
    r = anonimo.get(
        f"/api/admin/asistente/exportar?desde={periodo['desde']}&hasta={periodo['hasta']}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["total"] == 1
    assert cuerpo["filas"][0]["username"] == "guarda1"
    assert usuario_b not in json.dumps(cuerpo)
    with SessionLocal() as db:
        reg = db.query(AsistenteConfigConjunto).filter_by(conjunto_id=conjunto_test_id()).one()
        assert reg.export_token_ultimo_uso_at is not None

    # El token A no abre B ni el resumen; el endpoint de exportar solo acepta su conjunto.
    r = anonimo.get(
        f"/api/admin/asistente/exportar?desde={periodo['desde']}&hasta={periodo['hasta']}&conjunto_id={cid_b}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert r.status_code == 403
    r = anonimo.get(
        "/api/admin/asistente/resumen",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert r.status_code == 401
    for headers in ({}, {"Authorization": "Bearer token-falso"}, {"Authorization": "Basic x"}):
        r = anonimo.get("/api/admin/asistente/exportar", headers=headers)
        assert r.status_code == 401

    # Token de B no lee A.
    admin_b_token = admin_b.post("/api/admin/asistente/export-token")
    assert admin_b_token.status_code == 200, admin_b_token.text
    token_b = admin_b_token.json()["token"]
    r = anonimo.get(
        f"/api/admin/asistente/exportar?desde={periodo['desde']}&hasta={periodo['hasta']}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 1
    assert r.json()["filas"][0]["username"] == usuario_b
    assert r.json()["conjunto"] == "Conjunto B Dashboard"

    # Revocar A invalida solo A.
    r = client.delete("/api/admin/asistente/export-token")
    assert r.status_code == 200, r.text
    assert r.json()["activo"] is False
    r = anonimo.get(
        f"/api/admin/asistente/exportar?desde={periodo['desde']}&hasta={periodo['hasta']}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert r.status_code == 401
    r = anonimo.get(
        f"/api/admin/asistente/exportar?desde={periodo['desde']}&hasta={periodo['hasta']}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert r.status_code == 200


def test_eliminar_clave_revoca_token_exportacion(client):
    login(client, "admin1")
    assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA}).status_code == 200
    token = client.post("/api/admin/asistente/export-token").json()["token"]
    r = client.delete("/api/admin/asistente/clave")
    assert r.status_code == 200
    assert r.json()["estado"]["export_token"]["activo"] is False
    anonimo = TestClient(app)
    r = anonimo.get(
        "/api/admin/asistente/exportar", headers={"Authorization": f"Bearer {token}"}
    )
    assert r.status_code == 401


# --- Permisos, aislamiento y secretos ---------------------------------------


def test_carrera_eliminar_clave_y_generar_token_no_reactiva(client):
    login(client, "admin1")
    assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA}).status_code == 200
    token_viejo = client.post("/api/admin/asistente/export-token").json()["token"]

    # La sesión con la fila ya cargada simula la comprobación obsoleta del
    # generador: tras eliminar la clave en otra transacción debe releer y fallar.
    with SessionLocal() as db_vieja:
        db_vieja.query(AsistenteConfigConjunto).filter_by(
            conjunto_id=conjunto_test_id()
        ).first()
        with SessionLocal() as db_elimina:
            asistente_conjunto.eliminar_clave_propia(
                db_elimina, conjunto_test_id(), actor="admin1"
            )
        with pytest.raises(asistente_presupuesto.DatoAsistenteInvalido) as exc:
            asistente_conjunto.generar_token_exportacion_conjunto(
                db_vieja, conjunto_test_id(), actor="admin1"
            )
        assert exc.value.motivo == "sin_clave_propia"
        db_vieja.rollback()

    with SessionLocal() as db:
        reg = (
            db.query(AsistenteConfigConjunto)
            .filter_by(conjunto_id=conjunto_test_id())
            .one()
        )
        assert reg.api_key_cifrada is None
        assert reg.export_token_hash is None
    anonimo = TestClient(app)
    r = anonimo.get(
        "/api/admin/asistente/exportar",
        headers={"Authorization": f"Bearer {token_viejo}"},
    )
    assert r.status_code == 401

    # Un hash huérfano de una carrera previa no debe reactivarse al guardar
    # una clave nueva.
    with SessionLocal() as db:
        reg = (
            db.query(AsistenteConfigConjunto)
            .filter_by(conjunto_id=conjunto_test_id())
            .one()
        )
        reg.export_token_hash = asistente_presupuesto.hash_token_exportacion(
            token_viejo
        )
        reg.export_token_creado_at = utcnow()
        db.commit()
    login(client, "admin1")
    assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA_2}).status_code == 200
    with SessionLocal() as db:
        reg = (
            db.query(AsistenteConfigConjunto)
            .filter_by(conjunto_id=conjunto_test_id())
            .one()
        )
        assert reg.api_key_cifrada is not None
        assert reg.export_token_hash is None
    r = anonimo.get(
        "/api/admin/asistente/exportar",
        headers={"Authorization": f"Bearer {token_viejo}"},
    )
    assert r.status_code == 401


def test_migracion_politicas_no_quita_indice_si_hay_duplicados(tmp_path, monkeypatch):
    from app import main as main_mod

    motor = create_engine(f"sqlite:///{tmp_path / 'vie-282-politicas.db'}")
    with motor.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE asistente_usuario_politica ("
            "id INTEGER PRIMARY KEY, username TEXT NOT NULL, "
            "username_hash VARCHAR(64), user_id INTEGER, allowance_diaria INTEGER, "
            "delay_segundos INTEGER NOT NULL DEFAULT 0, penalizacion_hasta TIMESTAMP, "
            "actualizado_por TEXT, actualizado_at TIMESTAMP NOT NULL)"
        )
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX uq_asistente_usuario_politica_username_hash "
            "ON asistente_usuario_politica (username_hash)"
        )
        conn.exec_driver_sql(
            "INSERT INTO asistente_usuario_politica "
            "(id, username, username_hash, user_id, allowance_diaria, actualizado_at) "
            "VALUES (1, 'legacy-a', 'hash-a', 1, 1, '2026-01-01 00:00:00'), "
            "(2, 'legacy-b', 'hash-b', 1, 2, '2026-01-01 00:00:00')"
        )
    monkeypatch.setattr(main_mod, "engine", motor)
    try:
        with pytest.raises(RuntimeError, match="políticas de usuario repetidas"):
            main_mod._migrar_pii()
        indices = {
            indice["name"]
            for indice in inspect(motor).get_indexes("asistente_usuario_politica")
        }
        assert "uq_asistente_usuario_politica_username_hash" in indices
        assert "uq_asistente_usuario_politica_user_id" not in indices
    finally:
        motor.dispose()


def test_permisos_de_endpoints_admin_asistente(client):
    _config_global(limite_diario=0)
    superadmin, _ = _crear_superadmin()
    endpoints = [
        ("get", "/api/admin/asistente/estado", None),
        ("post", "/api/admin/asistente/clave", {"api_key": CLAVE_PROPIA}),
        ("delete", "/api/admin/asistente/clave", None),
        ("patch", "/api/admin/asistente/presupuesto", {"presupuesto_mensual_tokens": 10}),
        ("get", "/api/admin/asistente/resumen", None),
        ("get", "/api/admin/asistente/usuarios", None),
        ("get", "/api/admin/asistente/eventos", None),
        ("get", "/api/admin/asistente/export-token/estado", None),
        ("post", "/api/admin/asistente/export-token", None),
        ("delete", "/api/admin/asistente/export-token", None),
        ("get", "/api/admin/asistente/exportar", None),
    ]
    anonimo = TestClient(app)
    for metodo, ruta, cuerpo in endpoints:
        r = getattr(anonimo, metodo)(ruta, json=cuerpo) if cuerpo is not None else getattr(anonimo, metodo)(ruta)
        assert r.status_code == 401, (metodo, ruta, r.text)
        r = getattr(superadmin, metodo)(ruta, json=cuerpo) if cuerpo is not None else getattr(superadmin, metodo)(ruta)
        assert r.status_code == 403, (metodo, ruta, r.text)
        for username in ("guarda1", "residente1", "piscina1"):
            if username == "piscina1":
                try:
                    _crear_usuario(conjunto_test_id(), rol="piscina", username="piscina1")
                except Exception:
                    pass
            otro = TestClient(app)
            login(otro, username)
            r = getattr(otro, metodo)(ruta, json=cuerpo) if cuerpo is not None else getattr(otro, metodo)(ruta)
            assert r.status_code == 403, (username, metodo, ruta, r.text)

    login(client, "admin1")
    assert client.get("/admin/asistente").status_code == 200
    for username in ("guarda1", "residente1"):
        otro = TestClient(app)
        login(otro, username)
        r = otro.get("/admin/asistente")
        assert r.status_code == 403, (username, r.status_code, r.text)

    # Un admin no puede usar el panel global de plataforma.
    for ruta in (
        "/api/plataforma/asistente/resumen",
        "/api/plataforma/asistente/usuarios",
        "/api/plataforma/asistente/export-token/estado",
    ):
        assert client.get(ruta).status_code == 403
    assert client.patch("/api/plataforma/asistente", json={"api_key": "x"}).status_code == 403


def test_admin_no_lee_ni_modifica_otro_conjunto(client):
    admin_b = TestClient(app)
    cid_b, codigo_b, usuario_b = _preparar_dos_conjuntos(client, admin_b)
    # A no puede cambiar B por query ni por body.
    login(client, "admin1")
    r = client.patch(
        "/api/admin/asistente/presupuesto",
        json={"presupuesto_mensual_tokens": 1, "conjunto_id": cid_b},
    )
    assert r.status_code == 400
    with SessionLocal() as db:
        reg_b = db.query(AsistenteConfigConjunto).filter_by(conjunto_id=cid_b).one()
        assert reg_b.presupuesto_mensual_tokens == 20_000
        assert integraciones.descifrar(reg_b.api_key_cifrada) == {"api_key": "sk-b-dashboard-282"}
    estado_b = admin_b.get("/api/admin/asistente/estado").json()["estado"]
    assert estado_b["conjunto_id"] == cid_b
    assert estado_b["conjunto"] == "Conjunto B Dashboard"
    assert estado_b["presupuesto"]["mensual_tokens"] == 20_000
    assert CLAVE_PROPIA not in json.dumps(estado_b)


def test_admin_pages_toleran_fallo_de_estado_del_asistente(client, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError

    from app import asistente_conjunto as conjunto_mod

    def falla(cid, db=None):
        raise SQLAlchemyError("bd caida")

    monkeypatch.setattr(conjunto_mod, "estado_admin_seguro", falla)
    login(client, "admin1")
    r = client.get("/admin/asistente")
    assert r.status_code == 200, r.text
    r = client.get("/admin")
    assert r.status_code == 200, r.text


def test_admin_page_estructura_csp_y_catalogo(client):
    login(client, "admin1")
    # Sin clave propia: onboarding también cumple CSP y no usa IDs del superadmin.
    onboarding = client.get("/admin/asistente").text
    assert "id=\"asistente-config\"" not in onboarding
    assert "id=\"asistente-uso\"" not in onboarding
    assert "admin_asistente.js?v=" in onboarding
    assert "style=" not in onboarding

    class _HtmlSinInline(HTMLParser):
        def __init__(self):
            super().__init__()
            self.scripts_inline = 0
            self.eventos_inline = []

        def handle_starttag(self, tag, attrs):
            atributos = dict(attrs)
            if tag.lower() == "script" and not atributos.get("src"):
                self.scripts_inline += 1
            for nombre, _valor in attrs:
                if nombre.lower().startswith("on"):
                    self.eventos_inline.append(f"{tag}:{nombre}")

    parser = _HtmlSinInline()
    parser.feed(onboarding)
    assert parser.scripts_inline == 0
    assert not parser.eventos_inline

    assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA}).status_code == 200
    activo = client.get("/admin/asistente").text
    for ident in (
        "centro-costos",
        "resumen",
        "serie",
        "uso-usuarios",
        "clave-api",
        "configuracion-costos",
        "configuracion-costos-form",
        "precios-cuerpo",
        "eventos",
        "exportar",
        "form-exportar",
        "token-estado",
        "dialogo-eliminar-clave",
        "btn-confirmar-eliminar-clave",
        "dialogo-eliminar-clave-cancelar",
        "form-clave-reemplazar",
        "admin-asistente-aviso",
    ):
        assert f'id="{ident}"' in activo, ident
    parser = _HtmlSinInline()
    parser.feed(activo)
    assert parser.scripts_inline == 0
    assert not parser.eventos_inline
    assert "style=" not in activo
    assert 'name="api_key"' in activo
    assert 'type="password"' in activo
    assert 'autocomplete="new-password"' in activo
    assert CLAVE_PROPIA not in activo

    # La tarjeta de acceso en /admin aparece para administración.
    admin_html = client.get("/admin").text
    assert 'id="asistente-acceso"' in admin_html
    assert "/admin/asistente" in admin_html
    assert CLAVE_PROPIA not in admin_html

    # Todos los catálogos tienen las claves nuevas y los mismos marcadores.
    catalogos = i18n.catalogos()
    for idioma in i18n.IDIOMAS:
        for clave, valor in catalogos["es"].items():
            if clave.startswith(("admin.asistente.", "js.admin_asistente.")) or clave in {
                "nav.asistente",
                "asistente_conjunto.requiere_clave_propia",
                "plataforma.uso_nota_claves_propias",
                "acerca.asistente_admin",
                "asistente.clave_propia_ilegible",
            }:
                assert clave in catalogos[idioma], (idioma, clave)
                assert catalogos[idioma][clave].strip(), (idioma, clave)
                marcadores = set(re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", valor))
                assert set(
                    re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", catalogos[idioma][clave])
                ) == marcadores, (idioma, clave)


def test_logs_respuestas_html_export_y_auditoria_sin_clave_ni_token(client, monkeypatch):
    login(client, "admin1")
    with _Logs() as logs:
        assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA}).status_code == 200
        assert client.patch(
            "/api/admin/asistente/presupuesto",
            json={"presupuesto_mensual_tokens": 1000, "presupuesto_mensual_usd": "2"},
        ).status_code == 200
        r_token = client.post("/api/admin/asistente/export-token")
        assert r_token.status_code == 200
        token = r_token.json()["token"]
        hash_token = asistente_presupuesto.hash_token_exportacion(token)
        assert client.post("/api/admin/asistente/clave", json={"api_key": CLAVE_PROPIA_2}).status_code == 200
        assert client.get("/api/admin/asistente/estado").status_code == 200
        assert client.get("/api/admin/asistente/resumen").status_code == 200
        assert client.get("/api/admin/asistente/exportar?formato=json").status_code == 200
        assert client.get("/api/admin/asistente/exportar?formato=csv").status_code == 200
        assert client.post("/api/admin/asistente/clave", json={"api_key": "bad key"}).status_code == 400
        assert client.delete("/api/admin/asistente/export-token").status_code == 200
    for mensaje in logs:
        for secreto in (CLAVE_PROPIA, CLAVE_PROPIA_2, token, hash_token):
            assert secreto not in mensaje, mensaje

    with SessionLocal() as db:
        for fila in db.query(AsistenteAuditoria).all():
            for secreto in (CLAVE_PROPIA, CLAVE_PROPIA_2, token, hash_token):
                assert secreto not in (fila.detalle or "")
                assert secreto not in (fila.entidad or "")
        reg = db.query(AsistenteConfigConjunto).one()
        assert CLAVE_PROPIA not in (reg.api_key_cifrada or "")
        assert CLAVE_PROPIA_2 not in (reg.api_key_cifrada or "")
        assert token != (reg.export_token_hash or "")
        assert token not in (reg.export_token_hash or "")

    # El HTML servido no contiene la clave ni el token.
    html = client.get("/admin/asistente").text
    for secreto in (CLAVE_PROPIA, CLAVE_PROPIA_2, token, hash_token):
        assert secreto not in html


def test_js_sintaxis_y_claves_usadas_si_bun_disponible():
    if shutil.which("bun") is None:
        pytest.skip("bun no está instalado")
    archivo = RAIZ / "app" / "static" / "js" / "admin_asistente.js"
    r = subprocess.run(
        ["bun", "check", "--no-script", "--no-follow-imports", str(archivo)],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    js = archivo.read_text(encoding="utf-8")
    claves = set(re.findall(r"(?<![A-Za-z0-9_.])t\(\s*\"([^\"]+)\"", js))
    assert claves
    for idioma in i18n.IDIOMAS:
        for clave in claves:
            assert clave in i18n.catalogos()[idioma], (idioma, clave)
