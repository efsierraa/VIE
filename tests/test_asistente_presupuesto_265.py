"""Presupuesto, límites dinámicos, exportación y auditoría del asistente (#265)."""

import csv
import io
import json
import logging
import re
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from conftest import conjunto_test_id, crear_cuenta_activa, login
from app import asistente_presupuesto as presupuesto
from app import asistente_soporte as asistente
from app import i18n, limitador, pii
from app.auth import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    AsistenteAuditoria,
    AsistenteConfig,
    AsistentePrecio,
    AsistenteUsoDiario,
    AsistenteUsoEvento,
    AsistenteUsuarioPolitica,
    User,
)
from app.utils import utcnow

ROOT = Path(__file__).resolve().parents[1]
WIKI_DIR = ROOT / "docs" / "wiki"
PREGUNTA_PISCINA = "¿Puede un niño entrar solo a la piscina?"

CLAVES_I18N_265 = (
    "asistente.demora",
    "asistente.penalizado",
    "asistente.umbral_alcanzado",
    "asistente.allowance_agotada",
    "asistente.presupuesto_agotado",
    "asistente.presupuesto_campos_invalidos",
    "asistente.presupuesto_invalido",
    "asistente.precio_invalido",
    "asistente.margen_invalido",
    "asistente.delay_invalido",
    "asistente.umbral_invalido",
    "asistente.allowance_invalida",
    "asistente.penalizacion_invalida",
    "asistente.politica_campos_invalidos",
    "asistente.periodo_invalido",
    "asistente.periodo_rango_invalido",
    "asistente.paginacion_invalida",
    "asistente.filtro_invalido",
    "asistente.formato_invalido",
    "asistente.usuario_no_encontrado",
    "asistente.export_token_invalido",
)


def _limpiar_tablas() -> None:
    with SessionLocal() as db:
        db.query(AsistenteUsoEvento).delete()
        db.query(AsistenteUsuarioPolitica).delete()
        db.query(AsistentePrecio).delete()
        db.query(AsistenteAuditoria).delete()
        db.query(AsistenteUsoDiario).delete()
        db.query(AsistenteConfig).delete()
        db.commit()
    limitador._intentos.clear()


@pytest.fixture(autouse=True)
def entorno_presupuesto(monkeypatch):
    monkeypatch.setenv("VIE_WIKI_DIR", str(WIKI_DIR))
    monkeypatch.setenv("VIE_AGENTE_API_KEY", "clave-de-prueba")
    monkeypatch.setenv("VIE_AGENTE_MODELO", "modelo-de-prueba")
    monkeypatch.setenv("VIE_AGENTE_URL", "https://modelo.example/v1")
    asistente.limpiar_cache_wiki()
    _limpiar_tablas()
    yield
    asistente.limpiar_cache_wiki()
    _limpiar_tablas()


@pytest.fixture
def superadmin():
    sufijo = uuid4().hex[:8]
    username = f"jefepres{sufijo}"
    with SessionLocal() as db:
        cuenta = User(
            username=username,
            password_hash=hash_password("SuperClave1"),
            nombres="Súper",
            apellidos="Presupuesto",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add(cuenta)
        db.commit()
        usuario_id = cuenta.id
    cliente = TestClient(app)
    try:
        login(cliente, username, password="SuperClave1", conjunto=CODIGO_PLATAFORMA)
        yield cliente
    finally:
        cliente.cookies.clear()
        with SessionLocal() as db:
            db.query(User).filter(User.id == usuario_id).delete()
            db.commit()


def _mock_modelo(
    monkeypatch,
    *,
    uso=None,
    error=False,
    texto="Respuesta de prueba.",
    slugs=None,
):
    llamadas = []

    def falso(mensajes, *, url, api_key, modelo):
        llamadas.append({"modelo": modelo})
        if uso is not None:
            asistente.registrar_uso_llamada(dict(uso))
        if error:
            raise asistente.ModeloError("fallo simulado")
        return json.dumps(
            {
                "texto": texto,
                "slugs": slugs if slugs is not None else ["piscina"],
            }
        )

    monkeypatch.setattr(asistente, "llamar_modelo", falso)
    return llamadas


def _evento(**kwargs):
    datos = {
        "username": "guarda1",
        "rol": "guarda",
        "conjunto": "Conjunto Test",
        "modelo": "modelo-de-prueba",
        "tokens_entrada": 100,
        "tokens_salida": 50,
        "tokens_total": 150,
        "costo_usd": Decimal("0.001000"),
        "estado": "ok",
        "latencia_ms": 10,
    }
    datos.update(kwargs)
    assert presupuesto.registrar_evento_uso(**datos)


class _CapturarLogs:
    def __init__(self):
        self.registros = []
        self._logger = logging.getLogger("vie")
        registros = self.registros

        class Manejador(logging.Handler):
            def emit(self, record):
                registros.append(record.getMessage())

        self._manejador = Manejador()

    def __enter__(self):
        self._logger.addHandler(self._manejador)
        return self.registros

    def __exit__(self, *args):
        self._logger.removeHandler(self._manejador)
        return False


# --- Cálculos puros ---


def test_extraer_uso_y_costo_con_modelos_sin_precio():
    uso = presupuesto.extraer_uso_respuesta(
        {
            "usage": {
                "prompt_tokens": 1200,
                "completion_tokens": 300,
                "total_tokens": 1500,
            }
        }
    )
    assert uso == {
        "tokens_entrada": 1200,
        "tokens_salida": 300,
        "tokens_total": 1500,
        "presente": True,
    }
    alias = presupuesto.extraer_uso_respuesta(
        {"usage": {"input_tokens": 10, "output_tokens": 5}}
    )
    assert alias == {
        "tokens_entrada": 10,
        "tokens_salida": 5,
        "tokens_total": 15,
        "presente": True,
    }
    invalido = presupuesto.extraer_uso_respuesta(
        {"usage": {"prompt_tokens": "99", "completion_tokens": -1, "total_tokens": True}}
    )
    assert invalido == {
        "tokens_entrada": 0,
        "tokens_salida": 0,
        "tokens_total": 0,
        "presente": True,
    }
    assert presupuesto.extraer_uso_respuesta({}) == {
        "tokens_entrada": 0,
        "tokens_salida": 0,
        "tokens_total": 0,
        "presente": False,
    }
    assert presupuesto.calcular_costo_usd(1_000_000, 0, "1.5", 0) == Decimal("1.500000")
    assert presupuesto.calcular_costo_usd(500_000, 500_000, "2", "4") == Decimal(
        "3.000000"
    )
    precios = {
        "modelo-de-prueba": {
            "entrada_usd_millon": Decimal("1.000000"),
            "salida_usd_millon": Decimal("3.000000"),
        }
    }
    assert presupuesto.calcular_costo_modelo("modelo-de-prueba", uso, precios) == Decimal(
        "0.002100"
    )
    assert presupuesto.calcular_costo_modelo("sin-precio", uso, precios) == Decimal(
        "0.000000"
    )


def test_proyeccion_lineal_mes_utc():
    ahora = datetime(2026, 3, 10, 12, 0, 0)
    assert presupuesto.proyectar_tokens(300, ahora) == 930
    assert presupuesto.formatear_usd(
        presupuesto.proyectar_costo(Decimal("0.003000"), ahora)
    ) == "0.009300"
    assert presupuesto.proyectar_tokens(0, ahora) == 0


def test_allowance_dinamica_formula_margen_y_override():
    base = dict(
        presupuesto_tokens=1_000_000,
        presupuesto_usd=0,
        tokens_mes=200_000,
        costo_mes=0,
        solicitudes_mes=100,
        proyeccion_tokens=600_000,
        proyeccion_costo_usd=0,
        dias_restantes_mes=20,
        demanda_activa=4,
        margen_dinamico_pct=20,
    )
    # restante 800k / 2000 tokens por solicitud = 400 solicitudes;
    # 400 / 20 días / 4 usuarios activos = 5; margen 20 % => 4.
    assert presupuesto.calcular_allowance_dinamica(**base) == 4
    con_sobreproyeccion = {
        **base,
        "proyeccion_tokens": 2_000_000,
    }
    # factor de proyección 0.5: 5 * 0.5 = 2.5; margen 20 % => 2
    assert presupuesto.calcular_allowance_dinamica(**con_sobreproyeccion) == 2
    assert presupuesto.calcular_allowance_dinamica(**{**base, "solicitudes_mes": 0}) is None
    assert presupuesto.calcular_allowance_dinamica(**{**base, "presupuesto_tokens": 0}) is None
    usd = dict(
        presupuesto_tokens=0,
        presupuesto_usd=Decimal("10"),
        tokens_mes=0,
        costo_mes=Decimal("2"),
        solicitudes_mes=100,
        proyeccion_tokens=0,
        proyeccion_costo_usd=Decimal("6"),
        dias_restantes_mes=10,
        demanda_activa=2,
        margen_dinamico_pct=0,
    )
    # restante 8 USD / 0.02 USD por solicitud = 400; / 10 días / 2 usuarios = 20
    assert presupuesto.calcular_allowance_dinamica(**usd) == 20

    contexto = presupuesto.ContextoPresupuesto(
        ahora=datetime(2026, 3, 10, 12, 0, 0),
        fecha_utc="2026-03-10",
        tokens_mes=200_000,
        costo_mes=Decimal("0"),
        solicitudes_mes=100,
        proyeccion_tokens=600_000,
        proyeccion_costo_usd=Decimal("0"),
        dias_restantes_mes=20,
        demanda_activa=4,
    )
    activa = SimpleNamespace(
        allowance_dinamica=True,
        presupuesto_mensual_tokens=1_000_000,
        presupuesto_mensual_usd=0,
        margen_dinamico_pct=20,
    )
    inactiva = SimpleNamespace(
        allowance_dinamica=False,
        presupuesto_mensual_tokens=1_000_000,
        presupuesto_mensual_usd=0,
        margen_dinamico_pct=20,
    )
    assert presupuesto.calcular_allowance_efectiva(activa, contexto, None) == 4
    assert presupuesto.calcular_allowance_efectiva(activa, contexto, 2) == 2
    assert presupuesto.calcular_allowance_efectiva(activa, contexto, 10) == 4
    assert presupuesto.calcular_allowance_efectiva(activa, contexto, 0) == 0
    assert presupuesto.calcular_allowance_efectiva(inactiva, contexto, None) is None
    assert presupuesto.calcular_allowance_efectiva(inactiva, contexto, 3) == 3
    sin_historial = presupuesto.ContextoPresupuesto(
        ahora=contexto.ahora,
        fecha_utc=contexto.fecha_utc,
        tokens_mes=0,
        costo_mes=Decimal("0"),
        solicitudes_mes=0,
        proyeccion_tokens=0,
        proyeccion_costo_usd=Decimal("0"),
        dias_restantes_mes=20,
        demanda_activa=1,
    )
    assert presupuesto.calcular_allowance_efectiva(activa, sin_historial, None) is None
    assert presupuesto.calcular_allowance_efectiva(activa, sin_historial, 3) == 3


def test_evaluar_limites_orden_retry_after_y_estado():
    ahora = datetime(2026, 12, 21, 23, 30, 0)
    comun = dict(
        ahora=ahora,
        allowance_efectiva=None,
        penalizacion_hasta=None,
        delay_segundos_usuario=0,
        solicitudes_ok_hoy=0,
        intentos_hoy=0,
        delay_umbral_solicitudes=0,
        delay_segundos_global=0,
        presupuesto_duro=False,
        presupuesto_agotado=False,
    )
    assert presupuesto.evaluar_limites(**comun).permitido is True

    penalizado = presupuesto.evaluar_limites(
        **{**comun, "penalizacion_hasta": ahora + timedelta(seconds=90)}
    )
    assert (penalizado.estado_evento, penalizado.motivo, penalizado.retry_after) == (
        "demorada",
        "penalizacion",
        90,
    )
    demorado = presupuesto.evaluar_limites(**{**comun, "delay_segundos_usuario": 30})
    assert (demorado.estado_evento, demorado.motivo, demorado.retry_after) == (
        "demorada",
        "demora",
        30,
    )
    duro = presupuesto.evaluar_limites(
        **{**comun, "presupuesto_duro": True, "presupuesto_agotado": True}
    )
    assert (duro.estado_evento, duro.motivo) == ("rechazada", "presupuesto_agotado")
    assert duro.retry_after and duro.retry_after > 0
    umbral = presupuesto.evaluar_limites(
        **{
            **comun,
            "delay_umbral_solicitudes": 2,
            "delay_segundos_global": 15,
            "intentos_hoy": 2,
        }
    )
    assert (umbral.estado_evento, umbral.motivo, umbral.retry_after) == (
        "demorada",
        "umbral",
        15,
    )
    umbral_sin_delay = presupuesto.evaluar_limites(
        **{**comun, "delay_umbral_solicitudes": 1, "intentos_hoy": 1}
    )
    assert umbral_sin_delay.retry_after == 1800  # 30 min hasta medianoche UTC
    allowance = presupuesto.evaluar_limites(
        **{**comun, "allowance_efectiva": 1, "solicitudes_ok_hoy": 1}
    )
    assert (allowance.estado_evento, allowance.motivo) == ("rechazada", "allowance_agotada")
    assert allowance.retry_after == 1800


# --- Registro de uso, costo y privacidad ---


def test_api_registra_ok_con_tokens_costo_latencia_y_sin_contenido(client, superadmin, monkeypatch):
    r = superadmin.patch(
        "/api/plataforma/asistente/presupuesto",
        json={
            "precios": [
                {
                    "modelo": "modelo-de-prueba",
                    "entrada_usd_millon": "1",
                    "salida_usd_millon": "3",
                }
            ]
        },
    )
    assert r.status_code == 200, r.text
    llamadas = _mock_modelo(
        monkeypatch,
        uso={"tokens_entrada": 1200, "tokens_salida": 300, "tokens_total": 1500},
        texto="RESPUESTA-SECRETA-265",
        slugs=["piscina"],
    )
    login(client, "guarda1")
    pregunta = f"{PREGUNTA_PISCINA} MARCA-UNICA-265"
    r = client.post("/api/asistente/pregunta", json={"pregunta": pregunta})
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["ok"] is True
    assert cuerpo["respuesta"]["texto"] == "RESPUESTA-SECRETA-265"
    assert cuerpo["estado"]["usado"] == 1
    assert len(llamadas) == 1

    with SessionLocal() as db:
        eventos = db.query(AsistenteUsoEvento).all()
        assert len(eventos) == 1
        evento = eventos[0]
        assert evento.estado == "ok"
        assert evento.username == "guarda1"
        assert evento.rol == "guarda"
        assert evento.conjunto == "Conjunto Test"
        assert evento.modelo == "modelo-de-prueba"
        assert (evento.tokens_entrada, evento.tokens_salida, evento.tokens_total) == (
            1200,
            300,
            1500,
        )
        assert Decimal(str(evento.costo_usd)) == Decimal("0.002100")
        assert evento.latencia_ms >= 0
        assert evento.demorada is False
        assert evento.motivo == ""
        fila = presupuesto.serializar_evento_exportacion(evento)
    texto = json.dumps(fila, ensure_ascii=False)
    assert "MARCA-UNICA-265" not in texto
    assert "RESPUESTA-SECRETA-265" not in texto
    assert not any(
        "pregunta" in clave.lower() or "respuesta" in clave.lower() for clave in fila
    )


def test_rechazo_por_cupo_registra_evento_y_retry_after(client, superadmin, monkeypatch):
    assert superadmin.patch(
        "/api/plataforma/asistente", json={"limite_diario": 1}
    ).status_code == 200
    llamadas = _mock_modelo(
        monkeypatch,
        uso={"tokens_entrada": 100, "tokens_salida": 50, "tokens_total": 150},
    )
    login(client, "guarda1")
    primera = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA_PISCINA})
    assert primera.status_code == 200, primera.text
    segunda = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA_PISCINA})
    assert segunda.status_code == 429
    assert segunda.headers["Retry-After"]
    cuerpo = segunda.json()
    assert cuerpo["ok"] is False
    assert cuerpo["motivo"] == "cupo_agotado"
    assert isinstance(cuerpo["retry_after"], int) and cuerpo["retry_after"] > 0
    assert len(llamadas) == 1
    with SessionLocal() as db:
        eventos = db.query(AsistenteUsoEvento).order_by(AsistenteUsoEvento.id).all()
        assert [e.estado for e in eventos] == ["ok", "rechazada"]
        assert eventos[1].motivo == "cupo_agotado"
        assert eventos[1].tokens_total == 0
        assert Decimal(str(eventos[1].costo_usd)) == Decimal("0")
        fila_uso = db.query(AsistenteUsoDiario).one()
        assert fila_uso.solicitudes == 1


def test_error_modelo_registra_evento_sin_inventar_tokens(client, superadmin, monkeypatch):
    superadmin.patch(
        "/api/plataforma/asistente/presupuesto",
        json={
            "precios": [
                {
                    "modelo": "modelo-de-prueba",
                    "entrada_usd_millon": "2",
                    "salida_usd_millon": "4",
                }
            ]
        },
    )
    login(client, "guarda1")
    _mock_modelo(monkeypatch, error=True)
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA_PISCINA})
    assert r.status_code == 502
    with SessionLocal() as db:
        evento = db.query(AsistenteUsoEvento).one()
        assert evento.estado == "error"
        assert evento.motivo == "modelo_error"
        assert evento.tokens_total == 0
        assert Decimal(str(evento.costo_usd)) == Decimal("0")
        fila_uso = db.query(AsistenteUsoDiario).first()
        assert fila_uso is None or fila_uso.solicitudes == 0

    def falso_con_uso_invalido(mensajes, *, url, api_key, modelo):
        asistente.registrar_uso_llamada(
            {"tokens_entrada": 10, "tokens_salida": 5, "tokens_total": 15}
        )
        return "esto no es json"

    monkeypatch.setattr(asistente, "llamar_modelo", falso_con_uso_invalido)
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA_PISCINA})
    assert r.status_code == 502
    with SessionLocal() as db:
        eventos = db.query(AsistenteUsoEvento).order_by(AsistenteUsoEvento.id).all()
        assert len(eventos) == 2
        assert eventos[1].estado == "error"
        assert eventos[1].tokens_total == 15
        # 10 * 2 + 5 * 4 = 40 / 1e6
        assert Decimal(str(eventos[1].costo_usd)) == Decimal("0.000040")


# --- Resumen, usuarios y presupuesto ---


def test_resumen_totales_serie_rol_top_y_presupuesto_por_ventana():
    with SessionLocal() as db:
        config = AsistenteConfig(
            id=1,
            habilitado=True,
            limite_diario=0,
            presupuesto_mensual_tokens=10_000,
            presupuesto_mensual_usd=Decimal("10"),
        )
        db.add(config)
        db.commit()
    _evento(
        username="guarda1",
        rol="guarda",
        tokens_entrada=600,
        tokens_salida=400,
        tokens_total=1000,
        costo_usd=Decimal("0.010000"),
        fecha_utc="2026-03-01",
        ahora=datetime(2026, 3, 1, 10, 0, 0),
    )
    _evento(
        username="guarda1",
        rol="guarda",
        tokens_entrada=1200,
        tokens_salida=800,
        tokens_total=2000,
        costo_usd=Decimal("0.020000"),
        fecha_utc="2026-03-02",
        ahora=datetime(2026, 3, 2, 10, 0, 0),
    )
    _evento(
        username="residente1",
        rol="residente",
        tokens_entrada=300,
        tokens_salida=200,
        tokens_total=500,
        costo_usd=Decimal("0.005000"),
        fecha_utc="2026-03-10",
        ahora=datetime(2026, 3, 10, 9, 0, 0),
    )
    _evento(
        username="residente1",
        rol="residente",
        tokens_entrada=0,
        tokens_salida=0,
        tokens_total=0,
        costo_usd=0,
        estado="demorada",
        demorada=True,
        motivo="demora",
        fecha_utc="2026-03-10",
        ahora=datetime(2026, 3, 10, 9, 5, 0),
    )
    _evento(
        username="guarda1",
        rol="guarda",
        tokens_entrada=0,
        tokens_salida=0,
        tokens_total=0,
        costo_usd=0,
        estado="rechazada",
        motivo="cupo_agotado",
        fecha_utc="2026-03-10",
        ahora=datetime(2026, 3, 10, 9, 6, 0),
    )
    _evento(
        username="guarda1",
        rol="guarda",
        fecha_utc="2026-02-28",
        ahora=datetime(2026, 2, 28, 10, 0, 0),
    )

    with SessionLocal() as db:
        corto = presupuesto.resumen(
            db,
            desde="2026-03-01",
            hasta="2026-03-05",
            ahora=datetime(2026, 3, 10, 12, 0, 0),
        )
        assert corto["periodo"] == {
            "desde": "2026-03-01",
            "hasta": "2026-03-05",
            "zona_horaria": "UTC",
        }
        assert corto["totales"] == {
            "solicitudes": 2,
            "tokens_entrada": 1800,
            "tokens_salida": 1200,
            "tokens_total": 3000,
            "costo_usd": "0.030000",
            "promedio_tokens": 1500,
            "promedio_costo_usd": "0.015000",
            "rechazadas": 0,
            "demoradas": 0,
            "errores": 0,
        }
        assert [d["fecha"] for d in corto["serie_diaria"]] == [
            "2026-03-01",
            "2026-03-02",
            "2026-03-03",
            "2026-03-04",
            "2026-03-05",
        ]
        assert corto["serie_diaria"][0]["solicitudes"] == 1
        assert corto["serie_diaria"][2]["solicitudes"] == 0
        assert corto["por_rol"] == [
            {
                "rol": "guarda",
                "solicitudes": 2,
                "tokens_total": 3000,
                "costo_usd": "0.030000",
            }
        ]
        assert len(corto["top_usuarios"]) == 1
        assert corto["top_usuarios"][0]["username"] == "guarda1"
        assert corto["top_usuarios"][0]["solicitudes"] == 2
        assert corto["top_usuarios"][0]["tokens_total"] == 3000
        assert corto["top_usuarios"][0]["costo_usd"] == "0.030000"

        mes = presupuesto.resumen(
            db,
            desde="2026-03-01",
            hasta="2026-03-10",
            ahora=datetime(2026, 3, 10, 12, 0, 0),
        )
        totales = mes["totales"]
        assert totales["solicitudes"] == 5
        assert totales["tokens_total"] == 3500
        assert totales["costo_usd"] == "0.035000"
        assert totales["rechazadas"] == 1
        assert totales["demoradas"] == 1
        assert totales["errores"] == 0
        assert totales["promedio_tokens"] == 700
        assert totales["promedio_costo_usd"] == "0.007000"
        dia10 = mes["serie_diaria"][-1]
        assert dia10 == {
            "fecha": "2026-03-10",
            "solicitudes": 3,
            "tokens_total": 500,
            "costo_usd": "0.005000",
            "rechazadas": 1,
            "demoradas": 1,
        }
        roles = {fila["rol"]: fila for fila in mes["por_rol"]}
        assert roles["guarda"]["solicitudes"] == 3
        assert roles["residente"]["tokens_total"] == 500
        top = {fila["username"]: fila for fila in mes["top_usuarios"]}
        assert top["guarda1"]["demoradas"] == 0
        assert top["residente1"]["demoradas"] == 1
        presupuesto_bloque = mes["presupuesto"]
        assert presupuesto_bloque["mensual_tokens"] == 10_000
        assert presupuesto_bloque["mensual_costo_usd"] == "10.000000"
        assert presupuesto_bloque["tokens_mes"] == 3500
        assert presupuesto_bloque["costo_usd_mes"] == "0.035000"
        assert presupuesto_bloque["restante_tokens"] == 6500
        assert presupuesto_bloque["restante_costo_usd"] == "9.965000"
        assert presupuesto_bloque["proyeccion_tokens"] == 10850  # 3500 * 31 / 10
        assert presupuesto_bloque["proyeccion_costo_usd"] == "0.108500"
        assert presupuesto_bloque["allowance_dinamica"] is False
        assert presupuesto_bloque["margen_dinamico_pct"] == 0
        assert presupuesto_bloque["presupuesto_duro"] is False


def test_resumen_endpoint_forma_permisos_y_validacion(client, superadmin):
    r = superadmin.get(
        "/api/plataforma/asistente/resumen?desde=2026-03-01&hasta=2026-03-05"
    )
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["ok"] is True
    assert cuerpo["periodo"] == {
        "desde": "2026-03-01",
        "hasta": "2026-03-05",
        "zona_horaria": "UTC",
    }
    assert set(cuerpo["presupuesto"]) >= {
        "mensual_tokens",
        "mensual_costo_usd",
        "tokens_mes",
        "costo_usd_mes",
        "restante_tokens",
        "restante_costo_usd",
        "proyeccion_tokens",
        "proyeccion_costo_usd",
        "allowance_dinamica",
        "margen_dinamico_pct",
        "presupuesto_duro",
    }
    assert cuerpo["presupuesto"]["mensual_tokens"] == 0
    assert cuerpo["presupuesto"]["mensual_costo_usd"] == "0.000000"
    assert cuerpo["presupuesto"]["restante_tokens"] is None
    assert cuerpo["presupuesto"]["restante_costo_usd"] is None
    assert cuerpo["totales"]["solicitudes"] == 0
    assert len(cuerpo["serie_diaria"]) == 5
    assert cuerpo["por_rol"] == []
    assert cuerpo["top_usuarios"] == []

    for consulta in (
        "desde=2026-13-01&hasta=2026-13-02",
        "desde=2026-03-05&hasta=2026-03-01",
        "desde=2025-01-01&hasta=2026-03-01",
    ):
        r = superadmin.get(f"/api/plataforma/asistente/resumen?{consulta}")
        assert r.status_code == 400, (consulta, r.text)
        assert r.json()["ok"] is False
        assert r.json()["motivo"] == "periodo_invalido"

    login(client, "guarda1")
    assert client.get("/api/plataforma/asistente/resumen").status_code == 403
    client.cookies.clear()
    assert client.get("/api/plataforma/asistente/resumen").status_code == 401


def test_usuarios_filtros_paginacion_y_patch_politica(client, superadmin):
    sufijo = uuid4().hex[:6]
    usuario_a = f"u265a{sufijo}"
    usuario_b = f"u265b{sufijo}"
    apellido_comun = f"Grupo{sufijo}"
    crear_cuenta_activa(usuario_a, role="guarda", nombres="Alfa", apellidos=apellido_comun)
    crear_cuenta_activa(usuario_b, role="residente", nombres="Beta", apellidos=apellido_comun)
    _evento(
        username=usuario_a,
        rol="guarda",
        tokens_total=300,
        costo_usd=Decimal("0.003000"),
        fecha_utc="2026-04-10",
        ahora=datetime(2026, 4, 10, 10, 0, 0),
    )
    _evento(
        username=usuario_b,
        rol="residente",
        tokens_total=100,
        costo_usd=Decimal("0.001000"),
        estado="demorada",
        demorada=True,
        fecha_utc="2026-04-10",
        ahora=datetime(2026, 4, 10, 11, 0, 0),
    )

    r = superadmin.get(
        f"/api/plataforma/asistente/usuarios?desde=2026-04-01&hasta=2026-04-30"
        f"&buscar={apellido_comun}&pagina=1&por_pagina=1"
    )
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["ok"] is True
    assert cuerpo["total"] == 2
    assert cuerpo["pagina"] == 1
    assert cuerpo["por_pagina"] == 1
    assert len(cuerpo["usuarios"]) == 1
    assert cuerpo["usuarios"][0]["username"] == usuario_a
    r2 = superadmin.get(
        f"/api/plataforma/asistente/usuarios?desde=2026-04-01&hasta=2026-04-30"
        f"&buscar={apellido_comun}&pagina=2&por_pagina=1"
    )
    assert r2.json()["usuarios"][0]["username"] == usuario_b
    entrada_b = r2.json()["usuarios"][0]
    assert entrada_b["rol"] == "residente"
    assert entrada_b["demoradas"] == 1
    assert entrada_b["rechazadas"] == 0
    assert entrada_b["allowance_diaria"] is None
    assert entrada_b["allowance_efectiva"] is None
    assert entrada_b["delay_segundos"] == 0
    assert entrada_b["penalizacion_hasta"] is None

    ahora = utcnow().replace(microsecond=0)
    hasta_iso = (ahora + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with _CapturarLogs() as logs:
        r = superadmin.patch(
            f"/api/plataforma/asistente/usuarios/{usuario_a}",
            json={
                "allowance_diaria": "2",
                "delay_segundos": 30,
                "penalizacion_hasta": hasta_iso,
            },
        )
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["ok"] is True
    assert datos["usuario"]["username"] == usuario_a
    assert datos["usuario"]["allowance_diaria"] == 2
    assert datos["usuario"]["allowance_efectiva"] == 2
    assert datos["usuario"]["delay_segundos"] == 30
    assert datos["usuario"]["penalizacion_hasta"] == hasta_iso
    assert any("asistente_usuario_politica_actualizada" in m for m in logs)
    with SessionLocal() as db:
        politica = (
            db.query(AsistenteUsuarioPolitica)
            .filter(AsistenteUsuarioPolitica.username == usuario_a)
            .one()
        )
        assert politica.allowance_diaria == 2
        assert politica.delay_segundos == 30
        auditorias = db.query(AsistenteAuditoria).all()
        assert len(auditorias) == 1
        assert auditorias[0].accion == "usuario_politica_actualizada"
        assert auditorias[0].actor != usuario_a
        assert auditorias[0].actor_id is not None
        assert usuario_a in auditorias[0].detalle
        assert "penalizacion_hasta" in auditorias[0].detalle

    # Solo cambia los campos presentes; null limpia el override.
    r = superadmin.patch(
        f"/api/plataforma/asistente/usuarios/{usuario_a}",
        json={"allowance_diaria": None},
    )
    assert r.status_code == 200, r.text
    assert r.json()["usuario"]["allowance_diaria"] is None
    assert r.json()["usuario"]["delay_segundos"] == 30
    assert r.json()["usuario"]["penalizacion_hasta"] == hasta_iso

    for cuerpo_invalido in (
        {},
        {"desconocido": 1},
        {"allowance_diaria": True},
        {"allowance_diaria": -1},
        {"allowance_diaria": 1_000_001},
        {"delay_segundos": 3601},
        {"penalizacion_hasta": "mañana"},
    ):
        r = superadmin.patch(
            f"/api/plataforma/asistente/usuarios/{usuario_a}", json=cuerpo_invalido
        )
        assert r.status_code == 400, (cuerpo_invalido, r.text)
        assert r.json()["ok"] is False
    r = superadmin.patch(
        "/api/plataforma/asistente/usuarios/no_existe_265", json={"delay_segundos": 1}
    )
    assert r.status_code == 404
    assert r.json()["motivo"] == "usuario_no_encontrado"

    login(client, "guarda1")
    assert (
        client.patch(
            f"/api/plataforma/asistente/usuarios/{usuario_a}",
            json={"delay_segundos": 1},
        ).status_code
        == 403
    )
    assert (
        client.get("/api/plataforma/asistente/usuarios").status_code == 403
    )


def test_patch_presupuesto_normaliza_valida_audita_y_devuelve_bloque(superadmin):
    payload = {
        "presupuesto_mensual_tokens": "5000000",
        "presupuesto_mensual_usd": "12.5",
        "precios": [
            {
                "modelo": "modelo-de-prueba",
                "entrada_usd_millon": "1.25",
                "salida_usd_millon": 2,
            }
        ],
        "allowance_dinamica": True,
        "margen_dinamico_pct": "15",
        "delay_umbral_solicitudes": "10",
        "delay_segundos": "20",
        "presupuesto_duro": True,
    }
    with _CapturarLogs() as logs:
        r = superadmin.patch("/api/plataforma/asistente/presupuesto", json=payload)
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["ok"] is True
    bloque = cuerpo["presupuesto"]
    assert bloque["mensual_tokens"] == 5_000_000
    assert bloque["mensual_costo_usd"] == "12.500000"
    assert bloque["allowance_dinamica"] is True
    assert bloque["margen_dinamico_pct"] == 15
    assert bloque["delay_umbral_solicitudes"] == 10
    assert bloque["delay_segundos"] == 20
    assert bloque["presupuesto_duro"] is True
    assert bloque["precios"] == [
        {
            "modelo": "modelo-de-prueba",
            "entrada_usd_millon": "1.250000",
            "salida_usd_millon": "2.000000",
        }
    ]
    assert bloque["tokens_mes"] == 0
    assert bloque["costo_usd_mes"] == "0.000000"
    assert bloque["restante_tokens"] == 5_000_000
    assert bloque["restante_costo_usd"] == "12.500000"
    assert bloque["proyeccion_tokens"] == 0
    assert bloque["proyeccion_costo_usd"] == "0.000000"
    assert any("asistente_presupuesto_actualizado" in m for m in logs)
    with SessionLocal() as db:
        config = db.get(AsistenteConfig, 1)
        assert config is not None
        assert config.presupuesto_mensual_tokens == 5_000_000
        assert Decimal(str(config.presupuesto_mensual_usd)) == Decimal("12.500000")
        precio = db.get(AsistentePrecio, "modelo-de-prueba")
        assert precio is not None
        assert Decimal(str(precio.entrada_usd_millon)) == Decimal("1.250000")
        auditorias = db.query(AsistenteAuditoria).all()
        assert len(auditorias) == 1
        assert auditorias[0].accion == "presupuesto_actualizado"
        assert auditorias[0].entidad == "asistente_config"
        detalle = json.loads(auditorias[0].detalle)
        assert set(detalle["cambios"]) >= {
            "presupuesto_mensual_tokens",
            "presupuesto_mensual_usd",
            "precios",
            "allowance_dinamica",
            "margen_dinamico_pct",
            "delay_umbral_solicitudes",
            "delay_segundos",
            "presupuesto_duro",
        }

    # Repetir el mismo PATCH no audita de nuevo.
    r = superadmin.patch("/api/plataforma/asistente/presupuesto", json=payload)
    assert r.status_code == 200
    with SessionLocal() as db:
        assert db.query(AsistenteAuditoria).count() == 1

    # Lista vacía de precios borra la tabla.
    r = superadmin.patch("/api/plataforma/asistente/presupuesto", json={"precios": []})
    assert r.status_code == 200
    assert r.json()["presupuesto"]["precios"] == []
    with SessionLocal() as db:
        assert db.query(AsistentePrecio).count() == 0
        assert db.query(AsistenteAuditoria).count() == 2

    invalidos = (
        {},
        {"desconocido": 1},
        {"presupuesto_mensual_tokens": -1},
        {"presupuesto_mensual_tokens": True},
        {"presupuesto_mensual_tokens": 1.5},
        {"presupuesto_mensual_tokens": "1e3"},
        {"presupuesto_mensual_tokens": 1_000_000_001},
        {"presupuesto_mensual_usd": -1},
        {"presupuesto_mensual_usd": "NaN"},
        {"presupuesto_mensual_usd": "1000000.000001"},
        {"margen_dinamico_pct": 101},
        {"delay_segundos": 3601},
        {"delay_umbral_solicitudes": 1_000_001},
        {"allowance_dinamica": "true"},
        {"presupuesto_duro": 1},
        {
            "precios": [
                {
                    "modelo": "modelo-de-prueba",
                    "entrada_usd_millon": "1",
                    "salida_usd_millon": "1",
                },
                {
                    "modelo": "modelo-de-prueba",
                    "entrada_usd_millon": "1",
                    "salida_usd_millon": "1",
                },
            ]
        },
        {
            "precios": [
                {
                    "modelo": "modelo con espacio",
                    "entrada_usd_millon": "1",
                    "salida_usd_millon": "1",
                }
            ]
        },
        {
            "precios": [
                {
                    "modelo": "modelo-de-prueba",
                    "entrada_usd_millon": -1,
                    "salida_usd_millon": "1",
                }
            ]
        },
        {
            "precios": [
                {
                    "modelo": "modelo-de-prueba",
                    "entrada_usd_millon": "1",
                    "salida_usd_millon": "1",
                    "extra": 1,
                }
            ]
        },
    )
    for invalido in invalidos:
        r = superadmin.patch("/api/plataforma/asistente/presupuesto", json=invalido)
        assert r.status_code == 400, (invalido, r.text)
        assert r.json()["ok"] is False
    r = superadmin.patch("/api/plataforma/asistente/presupuesto", json=["no", "dict"])
    assert r.status_code == 400


def test_patch_presupuesto_y_usuarios_solo_superadmin(client):
    login(client, "guarda1")
    assert (
        client.patch(
            "/api/plataforma/asistente/presupuesto",
            json={"presupuesto_mensual_tokens": 10},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            "/api/plataforma/asistente/usuarios/guarda1",
            json={"delay_segundos": 1},
        ).status_code
        == 403
    )


# --- Límites aplicados al endpoint de pregunta ---


def test_presupuesto_duro_rechaza_y_suave_advierte(client, superadmin, monkeypatch):
    r = superadmin.patch(
        "/api/plataforma/asistente/presupuesto",
        json={"presupuesto_mensual_tokens": 1000, "presupuesto_duro": False},
    )
    assert r.status_code == 200, r.text
    _evento(
        username="otrousuario",
        rol="guarda",
        tokens_total=1500,
        costo_usd=Decimal("0.010000"),
    )
    llamadas = _mock_modelo(
        monkeypatch,
        uso={"tokens_entrada": 100, "tokens_salida": 50, "tokens_total": 150},
    )
    login(client, "guarda1")
    with _CapturarLogs() as logs:
        r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA_PISCINA})
    assert r.status_code == 200, r.text
    assert len(llamadas) == 1
    assert any("asistente_presupuesto_suave_excedido" in m for m in logs)
    with SessionLocal() as db:
        assert db.query(AsistenteUsoDiario).one().solicitudes == 1

    assert superadmin.patch(
        "/api/plataforma/asistente/presupuesto", json={"presupuesto_duro": True}
    ).status_code == 200
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA_PISCINA})
    assert r.status_code == 429, r.text
    cuerpo = r.json()
    assert cuerpo["motivo"] == "presupuesto_agotado"
    assert cuerpo["demorada"] is False
    assert cuerpo["retry_after"] and cuerpo["retry_after"] > 0
    assert r.headers["Retry-After"]
    assert len(llamadas) == 1
    with SessionLocal() as db:
        assert db.query(AsistenteUsoDiario).one().solicitudes == 1
        ultimo = (
            db.query(AsistenteUsoEvento)
            .order_by(AsistenteUsoEvento.id.desc())
            .first()
        )
        assert ultimo.estado == "rechazada"
        assert ultimo.motivo == "presupuesto_agotado"
        assert ultimo.tokens_total == 0
        assert Decimal(str(ultimo.costo_usd)) == Decimal("0")


def test_delay_penalizacion_y_umbral_sin_llamar_ni_gastar(client, superadmin, monkeypatch):
    llamadas = _mock_modelo(
        monkeypatch,
        uso={"tokens_entrada": 100, "tokens_salida": 50, "tokens_total": 150},
    )
    login(client, "guarda1")

    assert superadmin.patch(
        "/api/plataforma/asistente/usuarios/guarda1",
        json={"delay_segundos": 30},
    ).status_code == 200
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA_PISCINA})
    assert r.status_code == 429
    assert r.headers["Retry-After"] == "30"
    cuerpo = r.json()
    assert cuerpo["motivo"] == "demora"
    assert cuerpo["retry_after"] == 30
    assert cuerpo["demorada"] is True
    assert len(llamadas) == 0
    with SessionLocal() as db:
        assert db.query(AsistenteUsoDiario).count() == 0
        evento = db.query(AsistenteUsoEvento).one()
        assert evento.estado == "demorada"
        assert evento.demorada is True
        assert evento.motivo == "demora"
        assert evento.retry_after == 30
        assert evento.tokens_total == 0

    hasta = (utcnow() + timedelta(seconds=120)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert superadmin.patch(
        "/api/plataforma/asistente/usuarios/guarda1",
        json={"delay_segundos": 0, "penalizacion_hasta": hasta},
    ).status_code == 200
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA_PISCINA})
    assert r.status_code == 429
    cuerpo = r.json()
    assert cuerpo["motivo"] == "penalizacion"
    assert 0 < cuerpo["retry_after"] <= 120
    assert r.headers["Retry-After"] == str(cuerpo["retry_after"])
    assert len(llamadas) == 0

    assert superadmin.patch(
        "/api/plataforma/asistente/usuarios/guarda1",
        json={"penalizacion_hasta": None},
    ).status_code == 200
    assert superadmin.patch(
        "/api/plataforma/asistente/presupuesto",
        json={"delay_umbral_solicitudes": 1, "delay_segundos": 15},
    ).status_code == 200
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA_PISCINA})
    assert r.status_code == 200, r.text
    assert len(llamadas) == 1
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA_PISCINA})
    assert r.status_code == 429
    assert r.headers["Retry-After"] == "15"
    assert r.json()["motivo"] == "umbral"
    assert r.json()["retry_after"] == 15
    assert len(llamadas) == 1
    with SessionLocal() as db:
        assert db.query(AsistenteUsoDiario).one().solicitudes == 1
        eventos = db.query(AsistenteUsoEvento).order_by(AsistenteUsoEvento.id).all()
        assert [e.estado for e in eventos] == ["demorada", "demorada", "ok", "demorada"]
        assert eventos[-1].motivo == "umbral"


def test_allowance_override_limita_y_conserva_efectiva(client, superadmin, monkeypatch):
    llamadas = _mock_modelo(
        monkeypatch,
        uso={"tokens_entrada": 100, "tokens_salida": 50, "tokens_total": 150},
    )
    assert superadmin.patch(
        "/api/plataforma/asistente/usuarios/guarda1",
        json={"allowance_diaria": 1},
    ).status_code == 200
    login(client, "guarda1")
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA_PISCINA})
    assert r.status_code == 200, r.text
    r = client.post("/api/asistente/pregunta", json={"pregunta": PREGUNTA_PISCINA})
    assert r.status_code == 429
    cuerpo = r.json()
    assert cuerpo["motivo"] == "allowance_agotada"
    assert cuerpo["allowance_efectiva"] == 1
    assert cuerpo["retry_after"] and cuerpo["retry_after"] > 0
    assert r.headers["Retry-After"]
    assert len(llamadas) == 1
    with SessionLocal() as db:
        assert db.query(AsistenteUsoDiario).one().solicitudes == 1
        eventos = db.query(AsistenteUsoEvento).order_by(AsistenteUsoEvento.id).all()
        assert [e.estado for e in eventos] == ["ok", "rechazada"]
        assert eventos[1].motivo == "allowance_agotada"
        assert eventos[1].allowance_efectiva == 1
        assert eventos[1].tokens_total == 0

    r = superadmin.get(
        "/api/plataforma/asistente/usuarios?buscar=guarda1&desde="
        f"{utcnow().date().isoformat()}&hasta={utcnow().date().isoformat()}"
    )
    assert r.status_code == 200
    fila = next(u for u in r.json()["usuarios"] if u["username"] == "guarda1")
    assert fila["allowance_diaria"] == 1
    assert fila["allowance_efectiva"] == 1


# --- Token de exportación y exportación JSON/CSV ---


def test_export_token_hash_uso_bearer_revocacion_y_auditoria(client, superadmin, monkeypatch):
    assert superadmin.patch(
        "/api/plataforma/asistente/presupuesto",
        json={"precios": []},
    ).status_code == 200
    _evento(
        username="guarda1",
        rol="guarda",
        tokens_total=150,
        costo_usd=Decimal("0.001000"),
        fecha_utc="2026-04-10",
        ahora=datetime(2026, 4, 10, 10, 0, 0),
    )
    with _CapturarLogs() as logs:
        r = superadmin.post("/api/plataforma/asistente/export-token")
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["ok"] is True
    assert datos["activo"] is True
    assert datos["creado_at"]
    assert isinstance(datos["token"], str) and len(datos["token"]) >= 32
    token = datos["token"]
    esperado_hash = pii.hmac_token(token)
    with SessionLocal() as db:
        config = db.get(AsistenteConfig, 1)
        assert config.export_token_hash == esperado_hash
        assert config.export_token_hash != token
        assert config.export_token_creado_at is not None
        auditoria = db.query(AsistenteAuditoria).filter_by(
            accion="export_token_generado"
        ).one()
        assert token not in auditoria.detalle
        assert esperado_hash not in auditoria.detalle
    assert all(token not in m and esperado_hash not in m for m in logs)

    r = superadmin.get("/api/plataforma/asistente/export-token/estado")
    assert r.status_code == 200
    estado = r.json()
    assert estado["ok"] is True
    assert estado["activo"] is True
    assert estado["creado_at"] == datos["creado_at"]
    assert "token" not in estado
    assert "hash" not in estado
    assert token not in r.text
    assert esperado_hash not in r.text

    anonimo = TestClient(app)
    r = anonimo.get(
        "/api/plataforma/asistente/exportar?desde=2026-04-01&hasta=2026-04-30",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["ok"] is True
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", cuerpo["generado_at"])
    assert cuerpo["total"] == 1
    assert cuerpo["pagina"] == 1
    assert cuerpo["por_pagina"] == 100
    assert len(cuerpo["filas"]) == 1
    fila = cuerpo["filas"][0]
    assert set(fila) == set(presupuesto.CAMPOS_EXPORTACION)
    assert fila["fecha_utc"] == "2026-04-10"
    assert fila["hora_utc"] == "10:00:00"
    assert fila["username"] == "guarda1"
    assert fila["rol"] == "guarda"
    assert fila["conjunto"] == "Conjunto Test"
    assert fila["costo_usd"] == "0.001000"
    assert fila["estado"] == "ok"
    assert fila["demorada"] is False
    with SessionLocal() as db:
        config = db.get(AsistenteConfig, 1)
        assert config.export_token_ultimo_uso_at is not None

    # Sesión de superadmin también puede exportar sin bearer.
    r = superadmin.get(
        "/api/plataforma/asistente/exportar?desde=2026-04-01&hasta=2026-04-30"
    )
    assert r.status_code == 200
    assert r.json()["total"] == 1

    # El bearer no abre otros endpoints que exigen sesión.
    r = anonimo.get(
        "/api/plataforma/asistente/resumen",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 401
    # Sin credencial o con token incorrecto: 401.
    for headers in (
        {},
        {"Authorization": "Bearer token-inexistente"},
        {"Authorization": "Basic abc"},
        {"Authorization": "Bearer "},
    ):
        r = anonimo.get(
            "/api/plataforma/asistente/exportar", headers=headers
        )
        assert r.status_code == 401, headers
    # Una sesión no superadmin no exporta.
    login(anonimo, "guarda1")
    assert (
        anonimo.get("/api/plataforma/asistente/exportar").status_code == 403
    )
    for metodo, ruta in (
        ("get", "/api/plataforma/asistente/export-token/estado"),
        ("post", "/api/plataforma/asistente/export-token"),
        ("delete", "/api/plataforma/asistente/export-token"),
    ):
        assert getattr(anonimo, metodo)(ruta).status_code == 403

    with _CapturarLogs() as logs_revoke:
        r = superadmin.delete("/api/plataforma/asistente/export-token")
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert r.json()["activo"] is False
    assert r.json()["creado_at"] is None
    assert r.json()["ultimo_uso_at"] is None
    assert all(token not in m and esperado_hash not in m for m in logs_revoke)
    r = TestClient(app).get(
        "/api/plataforma/asistente/exportar",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 401
    with SessionLocal() as db:
        acciones = [
            fila.accion
            for fila in db.query(AsistenteAuditoria)
            .order_by(AsistenteAuditoria.id)
            .all()
        ]
        assert acciones == ["export_token_generado", "export_token_revocado"]
        for fila in db.query(AsistenteAuditoria).all():
            assert token not in fila.detalle
            assert esperado_hash not in fila.detalle


def test_exportar_filtros_paginacion_csv_y_escape_de_formulas(superadmin):
    conjunto_id = conjunto_test_id()
    _evento(
        username="=cmd",
        rol="guarda",
        conjunto="=SUMA(A1)",
        conjunto_id=conjunto_id,
        modelo="+modelo",
        tokens_total=100,
        costo_usd=Decimal("0.001000"),
        fecha_utc="2026-04-01",
        ahora=datetime(2026, 4, 1, 8, 0, 0),
    )
    _evento(
        username="José",
        rol="guarda",
        conjunto_id=conjunto_id,
        tokens_total=200,
        costo_usd=Decimal("0.002000"),
        fecha_utc="2026-04-02",
        ahora=datetime(2026, 4, 2, 9, 0, 0),
    )
    _evento(
        username="residente1",
        rol="residente",
        conjunto="Edificio Santafé",
        conjunto_id=conjunto_id,
        tokens_total=300,
        costo_usd=Decimal("0.003000"),
        estado="rechazada",
        motivo="cupo_agotado",
        fecha_utc="2026-04-03",
        ahora=datetime(2026, 4, 3, 10, 0, 0),
    )

    with SessionLocal() as db:
        resultado = presupuesto.exportar(
            db,
            desde="2026-04-01",
            hasta="2026-04-30",
            formato="csv",
            ahora=datetime(2026, 5, 1, 0, 0, 0),
        )
        assert resultado["formato"] == "csv"
        assert resultado["total"] == 3
        assert resultado["filas"] == 3
        lector = list(csv.reader(io.StringIO(resultado["contenido"])))
        assert lector[0] == list(presupuesto.CAMPOS_EXPORTACION)
        assert len(lector) == 4
        # Celdas peligrosas neutralizadas con apóstrofo.
        fila_peligrosa = lector[1]
        indice = {nombre: i for i, nombre in enumerate(presupuesto.CAMPOS_EXPORTACION)}
        assert fila_peligrosa[indice["username"]] == "'=cmd"
        assert fila_peligrosa[indice["conjunto"]] == "'=SUMA(A1)"
        assert fila_peligrosa[indice["modelo"]] == "'+modelo"
        assert fila_peligrosa[indice["estado"]] == "ok"
        assert fila_peligrosa[indice["costo_usd"]] == "0.001000"

        filtrado = presupuesto.exportar(
            db,
            desde="2026-04-01",
            hasta="2026-04-30",
            formato="json",
            rol="residente",
            ahora=datetime(2026, 5, 1, 0, 0, 0),
        )["payload"]
        assert filtrado["total"] == 1
        assert filtrado["filas"][0]["username"] == "residente1"
        assert filtrado["filas"][0]["estado"] == "rechazada"

        por_usuario = presupuesto.exportar(
            db,
            desde="2026-04-01",
            hasta="2026-04-30",
            formato="json",
            username="José",
            por_pagina=1,
            pagina=1,
        )["payload"]
        assert por_usuario["total"] == 1
        assert por_usuario["filas"][0]["tokens_total"] == 200

        por_conjunto = presupuesto.exportar(
            db,
            desde="2026-04-01",
            hasta="2026-04-30",
            formato="json",
            conjunto_id=conjunto_id,
        )["payload"]
        assert por_conjunto["total"] == 3

        paginado = presupuesto.exportar(
            db,
            desde="2026-04-01",
            hasta="2026-04-30",
            formato="json",
            pagina=2,
            por_pagina=2,
        )["payload"]
        assert paginado["total"] == 3
        assert paginado["pagina"] == 2
        assert paginado["por_pagina"] == 2
        assert [f["username"] for f in paginado["filas"]] == ["residente1"]

    # Endpoint CSV con sesión superadmin.
    r = superadmin.get(
        "/api/plataforma/asistente/exportar?desde=2026-04-01&hasta=2026-04-30&formato=csv"
    )
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    assert r.content.startswith(b"\xef\xbb\xbf")
    contenido = r.content.decode("utf-8-sig")
    assert contenido.splitlines()[0].startswith("fecha_utc,hora_utc,username")
    assert "'=cmd" in contenido
    assert "José" in contenido
    assert "Edificio Santafé" in contenido

    # Validación de parámetros.
    invalidos = (
        ("formato=xml", "formato_invalido"),
        ("pagina=0", "paginacion_invalida"),
        ("pagina=abc", "paginacion_invalida"),
        ("por_pagina=0", "paginacion_invalida"),
        ("por_pagina=1001", "paginacion_invalida"),
        ("conjunto_id=0", "filtro_invalido"),
        ("conjunto_id=abc", "filtro_invalido"),
        ("desde=2026-13-01", "periodo_invalido"),
        ("desde=2025-01-01&hasta=2026-04-30", "periodo_invalido"),
    )
    for consulta, motivo in invalidos:
        r = superadmin.get(f"/api/plataforma/asistente/exportar?{consulta}")
        assert r.status_code == 400, (consulta, r.text)
        assert r.json()["motivo"] == motivo, (consulta, r.text)
        assert r.json()["ok"] is False


def test_export_rate_limit(client, superadmin, monkeypatch):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    limitador._intentos.clear()
    try:
        r = superadmin.post("/api/plataforma/asistente/export-token")
        assert r.status_code == 200, r.text
        token = r.json()["token"]
        anonimo = TestClient(app)
        headers = {"Authorization": f"Bearer {token}"}
        for _ in range(60):
            r = anonimo.get(
                "/api/plataforma/asistente/exportar?desde=2026-04-01&hasta=2026-04-01",
                headers=headers,
            )
            assert r.status_code == 200, r.text
        r = anonimo.get(
            "/api/plataforma/asistente/exportar?desde=2026-04-01&hasta=2026-04-01",
            headers=headers,
        )
        assert r.status_code == 429
        assert r.headers.get("Retry-After")
    finally:
        limitador._intentos.clear()


# --- Migración, auditoría y catálogos ---


def test_migracion_columnas_presupuesto_idempotente(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, inspect, text

    from app import main as main_mod

    engine_viejo = create_engine(f"sqlite:///{tmp_path / 'vie-presupuesto.db'}")
    with engine_viejo.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE asistente_config (id INTEGER PRIMARY KEY, "
            "habilitado BOOLEAN NOT NULL, limite_diario INTEGER NOT NULL, "
            "api_key_cifrada TEXT, actualizado_por VARCHAR(50), "
            "actualizado_at TIMESTAMP NOT NULL)"
        )
        conn.exec_driver_sql(
            "INSERT INTO asistente_config "
            "(id, habilitado, limite_diario, api_key_cifrada, actualizado_por, actualizado_at) "
            "VALUES (1, 1, 7, NULL, 'jefe', '2026-01-01 00:00:00')"
        )
    monkeypatch.setattr(main_mod, "engine", engine_viejo)
    try:
        main_mod._agregar_presupuesto_asistente()
        main_mod._agregar_presupuesto_asistente()  # idempotente
        columnas = {
            columna["name"] for columna in inspect(engine_viejo).get_columns("asistente_config")
        }
        assert {
            nombre for nombre, _ in main_mod._COLUMNAS_PRESUPUESTO_ASISTENTE
        } <= columnas
        with engine_viejo.begin() as conn:
            fila = conn.execute(
                text(
                    "SELECT limite_diario, presupuesto_mensual_tokens, "
                    "presupuesto_mensual_usd, allowance_dinamica, margen_dinamico_pct, "
                    "delay_umbral_solicitudes, delay_segundos, presupuesto_duro, "
                    "export_token_hash, export_token_creado_at, export_token_ultimo_uso_at "
                    "FROM asistente_config WHERE id = 1"
                )
            ).one()
        assert fila[0] == 7
        assert fila[1] == 0
        assert Decimal(str(fila[2])) == Decimal("0")
        assert fila[3] in (0, False)
        assert fila[4] == 0
        assert fila[5] == 0
        assert fila[6] == 0
        assert fila[7] in (0, False)
        assert fila[8] is None
        assert fila[9] is None
        assert fila[10] is None
    finally:
        engine_viejo.dispose()


def test_ensure_schema_crea_tablas_nuevas_e_idempotente():
    from sqlalchemy import inspect

    from app import main as main_mod
    from app.database import engine

    main_mod._ensure_schema()
    main_mod._ensure_schema()
    tablas = set(inspect(engine).get_table_names())
    assert {
        "asistente_uso_evento",
        "asistente_precio",
        "asistente_usuario_politica",
        "asistente_auditoria",
    } <= tablas


def test_claves_i18n_nuevas_en_es_en_pt():
    catalogos = i18n.catalogos()
    for idioma in i18n.IDIOMAS:
        for clave in CLAVES_I18N_265:
            assert clave in catalogos[idioma], (idioma, clave)
            assert catalogos[idioma][clave].strip(), (idioma, clave)
    assert "asistente.demorado" not in catalogos["es"]


@pytest.mark.parametrize(
    "valor",
    [
        "=SUM(A1)",
        "+1+1",
        "-2+3",
        "@cmd",
        "\t=cmd",
        "\r=cmd",
        "\n=cmd",
        "\u200b=SUM(A1)",
        "\ufeff+cmd",
        "\u00a0-cmd",
        "\u202e@cmd",
        " \u2003=cmd",
        "\u200b\u00a0=cmd",
        "\x00=cmd",
    ],
)
def test_celda_csv_segura_neutraliza_invisibles_y_controles(valor):
    assert presupuesto.celda_csv_segura(valor) == "'" + valor


def test_celda_csv_segura_conserva_texto_normal():
    for valor in ("normal", "0.123456", "2026-04-01", "\u200btexto"):
        assert presupuesto.celda_csv_segura(valor) == valor
    assert presupuesto.celda_csv_segura(None) == ""
    assert presupuesto.celda_csv_segura(True) == "true"
    assert presupuesto.celda_csv_segura(Decimal("0.001000")) == "0.001000"


def test_paginacion_rechaza_pagina_excesiva_y_evita_offset_grande(client, superadmin):
    _evento(
        username="guarda1",
        rol="guarda",
        fecha_utc="2026-04-10",
        ahora=datetime(2026, 4, 10, 10, 0, 0),
    )
    for ruta, extra in (
        ("/api/plataforma/asistente/usuarios", ""),
        ("/api/plataforma/asistente/exportar", "&formato=json"),
    ):
        r = superadmin.get(
            f"{ruta}?desde=2026-04-01&hasta=2026-04-30&pagina=1000000000000000000{extra}"
        )
        assert r.status_code == 400, (ruta, r.text)
        assert r.json()["motivo"] == "paginacion_invalida"
        r = superadmin.get(
            f"{ruta}?desde=2026-04-01&hasta=2026-04-30&pagina=10001{extra}"
        )
        assert r.status_code == 400, (ruta, r.text)
        # Página válida pero fuera del total: lista vacía sin OFFSET en SQL.
        tamano = 100 if ruta.endswith("/usuarios") else 1000
        r = superadmin.get(
            f"{ruta}?desde=2026-04-01&hasta=2026-04-30&pagina=9999&por_pagina={tamano}{extra}"
        )
        assert r.status_code == 200, (ruta, r.text)
        cuerpo = r.json()
        assert cuerpo["pagina"] == 9999
        assert cuerpo["por_pagina"] == tamano
        if ruta.endswith("/usuarios"):
            assert cuerpo["usuarios"] == []
        else:
            assert cuerpo["filas"] == []
            assert cuerpo["total"] == 1


def test_usuarios_busqueda_sql_sin_tildes_y_mayusculas(superadmin):
    sufijo = uuid4().hex[:6]
    username = f"u265t{sufijo}"
    crear_cuenta_activa(
        username,
        role="guarda",
        nombres="Álvaro",
        apellidos="Muñoz",
    )
    _evento(
        username=username,
        rol="guarda",
        conjunto="Conjunto Test",
        tokens_total=120,
        costo_usd=Decimal("0.001200"),
        fecha_utc="2026-04-10",
        ahora=datetime(2026, 4, 10, 10, 0, 0),
    )
    for termino in ("alvaro", "ALVARO", "munoz", "MUÑOZ", username.upper()):
        r = superadmin.get(
            "/api/plataforma/asistente/usuarios?desde=2026-04-01&hasta=2026-04-30"
            f"&buscar={termino}"
        )
        assert r.status_code == 200, (termino, r.text)
        cuerpo = r.json()
        assert any(
            fila["username"] == username for fila in cuerpo["usuarios"]
        ), (termino, cuerpo)
        fila = next(u for u in cuerpo["usuarios"] if u["username"] == username)
        assert fila["nombre"] == "Álvaro Muñoz"
        assert fila["rol"] == "guarda"
        assert fila["solicitudes"] == 1
        assert fila["tokens_total"] == 120
        assert fila["costo_usd"] == "0.001200"


def test_precios_actualizan_incrementalmente_sin_duplicar(superadmin):
    r = superadmin.patch(
        "/api/plataforma/asistente/presupuesto",
        json={
            "precios": [
                {
                    "modelo": "modelo-a",
                    "entrada_usd_millon": "1",
                    "salida_usd_millon": "2",
                },
                {
                    "modelo": "modelo-b",
                    "entrada_usd_millon": "3",
                    "salida_usd_millon": "4",
                },
            ]
        },
    )
    assert r.status_code == 200, r.text
    assert [f["modelo"] for f in r.json()["presupuesto"]["precios"]] == [
        "modelo-a",
        "modelo-b",
    ]
    with SessionLocal() as db:
        antes = {fila.modelo: fila for fila in db.query(AsistentePrecio).all()}
        assert set(antes) == {"modelo-a", "modelo-b"}

    r = superadmin.patch(
        "/api/plataforma/asistente/presupuesto",
        json={
            "precios": [
                {
                    "modelo": "modelo-a",
                    "entrada_usd_millon": "5",
                    "salida_usd_millon": "6",
                },
                {
                    "modelo": "modelo-c",
                    "entrada_usd_millon": "7",
                    "salida_usd_millon": "8",
                },
            ]
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["presupuesto"]["precios"] == [
        {
            "modelo": "modelo-a",
            "entrada_usd_millon": "5.000000",
            "salida_usd_millon": "6.000000",
        },
        {
            "modelo": "modelo-c",
            "entrada_usd_millon": "7.000000",
            "salida_usd_millon": "8.000000",
        },
    ]
    with SessionLocal() as db:
        filas = {fila.modelo: fila for fila in db.query(AsistentePrecio).all()}
        assert set(filas) == {"modelo-a", "modelo-c"}
        assert Decimal(str(filas["modelo-a"].entrada_usd_millon)) == Decimal("5")
        assert Decimal(str(filas["modelo-a"].salida_usd_millon)) == Decimal("6")
        assert Decimal(str(filas["modelo-c"].entrada_usd_millon)) == Decimal("7")
        assert Decimal(str(filas["modelo-c"].salida_usd_millon)) == Decimal("8")


def test_exportar_autentica_antes_del_rate_limit_y_traduce_errores(
    client, superadmin, monkeypatch
):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    limitador._intentos.clear()
    try:
        anonimo = TestClient(app)
        for _ in range(61):
            r = anonimo.get("/api/plataforma/asistente/exportar")
            assert r.status_code == 401
            assert r.json()["detail"] == "No autenticado"
        assert not any(
            clave.startswith("asistente-exportar:")
            for clave in limitador._intentos
        )
        anonimo.cookies.set("vie_idioma", "en")
        r = anonimo.get("/api/plataforma/asistente/exportar")
        assert r.status_code == 401
        assert r.json()["detail"] == "Not authenticated"
        anonimo.cookies.delete("vie_idioma")

        token = superadmin.post(
            "/api/plataforma/asistente/export-token"
        ).json()["token"]
        r = anonimo.get(
            "/api/plataforma/asistente/exportar?desde=2026-04-01&hasta=2026-04-01",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200, r.text

        login(client, "guarda1")
        client.cookies.set("vie_idioma", "en")
        try:
            r = client.get("/api/plataforma/asistente/exportar")
            assert r.status_code == 403
            assert r.json()["detail"] == "Not authorized"
        finally:
            client.cookies.delete("vie_idioma")
    finally:
        limitador._intentos.clear()
