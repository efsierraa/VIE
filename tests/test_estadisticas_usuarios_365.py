"""Estadísticas agregadas de usuarios, suscripciones y pruebas (#365)."""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import estadisticas_web, suscripciones
from app.auth import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    Conjunto,
    Organization,
    PruebaSuscripcion,
    Suscripcion,
    User,
)
from conftest import login


@pytest.fixture
def crear_entorno():
    creados = {"orgs": [], "conjuntos": [], "suscripciones": [], "usuarios": []}

    def crear(
        sufijo: str,
        *,
        estado: str | None = None,
        periodo_fin: datetime | None = None,
        gracia_hasta: datetime | None = None,
        cancelar_al_final: bool = False,
        prueba: dict | None = None,
        usuarios_activos: int = 0,
        usuarios_inactivos: int = 0,
        superadmin: bool = False,
    ) -> None:
        with SessionLocal() as db:
            org = Organization(name=f"Org 365 {sufijo}")
            conjunto = Conjunto(
                organization=org,
                name=f"Conjunto 365 {sufijo}",
                code=f"p{sufijo}",
                pais="CO",
                active=True,
            )
            db.add_all([org, conjunto])
            db.flush()
            creados["orgs"].append(org.id)
            creados["conjuntos"].append(conjunto.id)
            if estado is not None:
                suscripcion = Suscripcion(
                    conjunto_id=conjunto.id,
                    estado=estado,
                    proveedor="manual",
                    precio_cop=50000,
                    moneda="COP",
                    checkout_token=f"tok-{sufijo}-" + "x" * 20,
                    periodo_inicio=datetime(2026, 12, 1, 0, 0, 0),
                    periodo_fin=periodo_fin,
                    gracia_hasta=gracia_hasta,
                    cancelar_al_final=cancelar_al_final,
                )
                db.add(suscripcion)
                db.flush()
                creados["suscripciones"].append(suscripcion.id)
                if prueba is not None:
                    db.add(
                        PruebaSuscripcion(
                            suscripcion_id=suscripcion.id,
                            limite_usuarios=25,
                            **prueba,
                        )
                    )
            for indice in range(usuarios_activos):
                usuario = User(
                    username=f"u_{sufijo}_{indice}",
                    password_hash="x",
                    nombres="Usuario",
                    apellidos="Activo",
                    role="residente",
                    conjunto_id=conjunto.id,
                    active=True,
                )
                db.add(usuario)
                db.flush()
                creados["usuarios"].append(usuario.id)
            for indice in range(usuarios_inactivos):
                usuario = User(
                    username=f"i_{sufijo}_{indice}",
                    password_hash="x",
                    nombres="Usuario",
                    apellidos="Inactivo",
                    role="residente",
                    conjunto_id=conjunto.id,
                    active=False,
                )
                db.add(usuario)
                db.flush()
                creados["usuarios"].append(usuario.id)
            if superadmin:
                usuario = User(
                    username=f"s_{sufijo}",
                    password_hash="x",
                    nombres="Súper",
                    apellidos="Admin",
                    role=ROLE_SUPERADMIN,
                    conjunto_id=None,
                    active=True,
                )
                db.add(usuario)
                db.flush()
                creados["usuarios"].append(usuario.id)
            db.commit()

    yield crear

    with SessionLocal() as db:
        if creados["suscripciones"]:
            db.query(PruebaSuscripcion).filter(
                PruebaSuscripcion.suscripcion_id.in_(creados["suscripciones"])
            ).delete(synchronize_session=False)
            db.query(Suscripcion).filter(
                Suscripcion.id.in_(creados["suscripciones"])
            ).delete(synchronize_session=False)
        if creados["usuarios"]:
            db.query(User).filter(User.id.in_(creados["usuarios"])).delete(
                synchronize_session=False
            )
        if creados["conjuntos"]:
            db.query(Conjunto).filter(Conjunto.id.in_(creados["conjuntos"])).delete(
                synchronize_session=False
            )
        if creados["orgs"]:
            db.query(Organization).filter(Organization.id.in_(creados["orgs"])).delete(
                synchronize_session=False
            )
        db.commit()


def test_resumen_usuarios_define_estados_y_excluye_superadmin(crear_entorno):
    ahora = datetime(2026, 12, 26, 12, 0, 0)
    with SessionLocal() as db:
        base = suscripciones.resumen_usuarios(db, ahora=ahora)
    sufijo = uuid4().hex[:8]
    crear_entorno(
        sufijo + "a",
        estado="activa",
        periodo_fin=ahora + timedelta(days=10),
    )
    crear_entorno(
        sufijo + "g",
        estado="activa",
        periodo_fin=ahora - timedelta(days=1),
        gracia_hasta=ahora + timedelta(days=2),
    )
    crear_entorno(
        sufijo + "c",
        estado="activa",
        periodo_fin=ahora + timedelta(days=10),
        cancelar_al_final=True,
    )
    crear_entorno(
        sufijo + "x",
        estado="cancelada",
        periodo_fin=ahora + timedelta(days=10),
    )
    crear_entorno(
        sufijo + "p",
        estado="pendiente",
        prueba={
            "inicio_en": ahora - timedelta(days=2),
            "fin_en": ahora + timedelta(days=4),
        },
    )
    crear_entorno(
        sufijo + "l",
        estado="pendiente",
        prueba={
            "inicio_en": ahora - timedelta(days=1),
            "fin_en": ahora + timedelta(days=10),
        },
    )
    crear_entorno(
        sufijo + "v",
        estado="pendiente",
        prueba={
            "inicio_en": ahora - timedelta(days=10),
            "fin_en": ahora - timedelta(days=1),
        },
    )
    crear_entorno(
        sufijo + "w",
        estado="activa",
        periodo_fin=ahora - timedelta(days=1),
    )
    crear_entorno(sufijo + "q", estado="activa")
    crear_entorno(
        sufijo + "y",
        estado="cancelada",
        periodo_fin=ahora - timedelta(days=1),
    )
    crear_entorno(
        sufijo + "z",
        estado="pendiente",
        periodo_fin=ahora + timedelta(days=10),
        cancelar_al_final=True,
    )
    crear_entorno(sufijo + "n", estado="pendiente")
    crear_entorno(sufijo + "e")
    crear_entorno(
        sufijo + "u",
        usuarios_activos=2,
        usuarios_inactivos=1,
        superadmin=True,
    )

    with SessionLocal() as db:
        despues = suscripciones.resumen_usuarios(db, ahora=ahora)
    assert despues["corte_utc"] == "2026-12-26T12:00:00Z"
    assert despues["suscripciones_activas"] - base["suscripciones_activas"] == 3
    assert despues["en_gracia"] - base["en_gracia"] == 1
    assert despues["suscripciones_vencidas"] - base["suscripciones_vencidas"] == 2
    assert despues["suscripciones_canceladas"] - base["suscripciones_canceladas"] == 1
    assert despues["suscripciones_pendientes"] - base["suscripciones_pendientes"] == 2
    assert despues["pruebas_activas"] - base["pruebas_activas"] == 2
    assert despues["pruebas_por_vencer"] - base["pruebas_por_vencer"] == 1
    assert despues["pruebas_vencidas"] - base["pruebas_vencidas"] == 1
    assert despues["exentas"] - base["exentas"] == 2
    assert despues["usuarios_registrados"] - base["usuarios_registrados"] == 3
    assert despues["usuarios_habilitados"] - base["usuarios_habilitados"] == 2
    assert despues["usuarios_inactivos"] - base["usuarios_inactivos"] == 1


def test_resumen_usuarios_no_se_expone_en_resumen_publico(monkeypatch):
    monkeypatch.setattr(
        suscripciones,
        "resumen_usuarios",
        lambda *args, **kwargs: {
            "corte_utc": "2026-12-26T12:00:00Z",
            "suscripciones_activas": 99,
            "suscripciones_vencidas": 99,
            "suscripciones_canceladas": 99,
            "suscripciones_pendientes": 99,
            "en_gracia": 99,
            "pruebas_activas": 99,
            "pruebas_por_vencer": 99,
            "pruebas_vencidas": 99,
            "exentas": 99,
            "usuarios_registrados": 99,
            "usuarios_habilitados": 99,
            "usuarios_inactivos": 99,
        },
    )
    with SessionLocal() as db:
        publico = estadisticas_web.resumen_publico(db, ahora=datetime(2026, 12, 26, 12, 0, 0))
    assert publico is None or "estado_actual" not in publico
    assert publico is None or "suscripciones_activas" not in publico


def test_api_estadisticas_incluye_estado_actual_solo_superadmin():
    sufijo = uuid4().hex[:8]
    username = f"jefe_365_{sufijo}"
    with SessionLocal() as db:
        db.add(
            User(
                username=username,
                password_hash=hash_password("claveSuper1"),
                nombres="Súper",
                apellidos="Usuarios",
                role=ROLE_SUPERADMIN,
                conjunto_id=None,
                active=True,
            )
        )
        db.commit()
    cliente = TestClient(app)
    try:
        login(cliente, username, password="claveSuper1", conjunto=CODIGO_PLATAFORMA)
        respuesta = cliente.get("/api/plataforma/estadisticas-web")
        assert respuesta.status_code == 200
        assert respuesta.headers["cache-control"] == "no-store"
        estado = respuesta.json()["estado_actual"]
        assert estado["corte_utc"].endswith("Z")
        for clave in (
            "suscripciones_activas",
            "suscripciones_vencidas",
            "suscripciones_canceladas",
            "suscripciones_pendientes",
            "en_gracia",
            "pruebas_activas",
            "pruebas_por_vencer",
            "pruebas_vencidas",
            "exentas",
            "usuarios_registrados",
            "usuarios_habilitados",
            "usuarios_inactivos",
        ):
            assert isinstance(estado[clave], int)
        assert "cuentas_habilitadas" not in estado
        assert "PII" not in estado
    finally:
        with SessionLocal() as db:
            db.query(User).filter(User.username == username).delete(synchronize_session=False)
            db.commit()
