"""Pruebas de escalabilidad de BD, índices, deferred, arranque y jobs (#466 PR 1)."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import event, inspect, text

from app import (
    asistente_conjunto,
    database as db_mod,
    main as main_mod,
    mercadopago,
    pii,
    pruebas_gratuitas,
    recordatorios,
    retencion_suscripciones,
    suscripciones,
)
from app.models import (
    Conjunto,
    DocumentEvidencePhoto,
    Organization,
    Package,
    PagoSuscripcion,
    PruebaSuscripcion,
    SchemaMigrationState,
    Suscripcion,
    User,
    Visit,
)
from app.routers import api as api_mod
from app.utils import utcnow
from conftest import crear_cuenta_activa, login


@pytest.fixture
def db():
    with db_mod.SessionLocal() as sesion:
        yield sesion


def test_opciones_pool_y_advisory_lock_pg():
    pg_url = "postgresql://user:pass@localhost:5432/vie"
    por_defecto = db_mod.opciones_pool(pg_url, {})
    assert por_defecto["pool_size"] == db_mod.POOL_SIZE_DEFECTO
    assert por_defecto["max_overflow"] == db_mod.POOL_MAX_OVERFLOW_DEFECTO
    assert por_defecto["pool_recycle"] == db_mod.POOL_RECYCLE_SEGUNDOS_DEFECTO
    assert por_defecto["pool_timeout"] == db_mod.POOL_TIMEOUT_SEGUNDOS_DEFECTO
    assert por_defecto["pool_use_lifo"] is True

    personalizado = db_mod.opciones_pool(
        pg_url,
        {
            "VIE_DB_POOL_SIZE": "24",
            "VIE_DB_MAX_OVERFLOW": "40",
            "VIE_DB_POOL_RECYCLE": "900",
            "VIE_DB_POOL_TIMEOUT": "15",
        },
    )
    assert personalizado["pool_size"] == 24
    assert personalizado["max_overflow"] == 40
    assert personalizado["pool_recycle"] == 900
    assert personalizado["pool_timeout"] == 15
    assert db_mod.opciones_pool("sqlite:///./vie.db", {}) == {}

    # Verifica que en PostgreSQL advisory_lock_pg libera en la misma conexión incluso ante error.
    ejecutadas: list[tuple[str, dict]] = []
    cerradas = []

    class _Resultado:
        def __init__(self, val):
            self._val = val

        def scalar(self):
            return self._val

    class _ConnFalsa:
        def execute(self, stmt, params):
            ejecutadas.append((str(stmt), dict(params)))
            return _Resultado(True)

        def close(self):
            cerradas.append(True)

    motor_pg = SimpleNamespace(
        dialect=SimpleNamespace(name="postgresql"),
        execution_options=lambda **_kw: SimpleNamespace(connect=lambda: _ConnFalsa()),
    )
    with pytest.raises(RuntimeError, match="fallo_interno"):
        with db_mod.advisory_lock_pg(db_mod.LOCK_MANTENIMIENTO, motor=motor_pg) as ok:
            assert ok is True
            raise RuntimeError("fallo_interno")

    assert len(ejecutadas) == 2
    assert "pg_try_advisory_lock" in ejecutadas[0][0]
    assert "pg_advisory_unlock" in ejecutadas[1][0]
    assert cerradas == [True]

    # Verifica que sin_statement_timeout desactiva y restaura en PG incluso ante error.
    sentencias_timeout: list[str] = []

    class _ConnTimeout:
        dialect = SimpleNamespace(name="postgresql")

        def in_transaction(self):
            return False

        def exec_driver_sql(self, sql):
            sentencias_timeout.append(sql)

    with pytest.raises(RuntimeError, match="fallo_timeout"):
        with db_mod.sin_statement_timeout(_ConnTimeout(), env={"VIE_DB_STATEMENT_TIMEOUT_MS": "25000"}):
            raise RuntimeError("fallo_timeout")
    assert sentencias_timeout == ["SET statement_timeout = 0", "SET statement_timeout = 25000"]


def test_indices_escala_presentes_y_recuperacion_indisvalid():
    insp = inspect(db_mod.engine)
    esperados = {
        "visits": {"ix_visits_resident_id_id", "ix_visits_conjunto_status_expires", "ix_visits_conjunto_entry_at"},
        "packages": {
            "ix_packages_resident_id_id",
            "ix_packages_resident_status_delivered",
            "ix_packages_conjunto_status_created",
            "ix_packages_photo_delete_after",
        },
        "pool_access": {"ix_pool_access_conjunto_exit_at", "ix_pool_access_acompanante_id"},
        "users": {"ix_users_conjunto_role_active", "ix_users_role_conjunto", "ix_users_developer_mode"},
        "suscripciones": {"ix_suscripciones_estado_periodo_fin", "ix_suscripciones_datos_purgados_en"},
        "asistente_uso_evento": {"ix_asistente_uso_conjunto_origen_fecha", "ix_asistente_uso_origen_fecha_estado"},
        "edit_logs": {"ix_edit_logs_conjunto_id_id", "ix_edit_logs_editor_id"},
        "feedback": {"ix_feedback_user_created", "ix_feedback_created_id"},
    }
    for tabla, nombres in esperados.items():
        actuales = {idx["name"] for idx in insp.get_indexes(tabla)}
        assert nombres <= actuales, f"Faltan índices en {tabla}: {nombres - actuales}"

    # Verifica que _crear_indice_seguro detecta indisvalid=False en PG y hace DROP + CREATE CONCURRENTLY.
    sqls: list[str] = []

    class _PgConnFalsa:
        dialect = SimpleNamespace(name="postgresql")

        def execute(self, stmt, params):
            return SimpleNamespace(first=lambda: (False,))

        def exec_driver_sql(self, sql):
            sqls.append(sql)

    main_mod._crear_indice_seguro(
        _PgConnFalsa(), "ix_demo_invalido", "visits", "resident_id, id"
    )
    assert any('DROP INDEX CONCURRENTLY IF EXISTS "ix_demo_invalido"' in s for s in sqls)
    assert any('CREATE INDEX CONCURRENTLY IF NOT EXISTS "ix_demo_invalido"' in s for s in sqls)


def test_package_photo_y_doc_image_son_deferred(db):
    consultas: list[str] = []

    def _capturar(_conn, _cursor, statement, _parameters, _context, _executemany):
        consultas.append(statement)

    event.listen(db_mod.engine, "before_cursor_execute", _capturar)
    try:
        db.query(Package).limit(1).all()
        db.query(DocumentEvidencePhoto).limit(1).all()
    finally:
        event.remove(db_mod.engine, "before_cursor_execute", _capturar)

    sql_pkg = next(s for s in consultas if "FROM packages" in s)
    sql_doc = next(s for s in consultas if "FROM document_evidence_photos" in s)
    assert "packages.photo " not in sql_pkg and "packages.photo," not in sql_pkg
    assert "document_evidence_photos.image" not in sql_doc


def test_migrar_pii_marcador_omite_en_o1_y_respeta_forzado(monkeypatch):
    monkeypatch.delenv("VIE_PII_KEY_PREVIA", raising=False)
    monkeypatch.delenv("VIE_FORZAR_MIGRACION_PII", raising=False)

    # Primera ejecución con marcador limpia/persiste la huella vigente.
    main_mod._migrar_pii(usar_marcador=True)
    with db_mod.SessionLocal() as db:
        fila = db.get(SchemaMigrationState, main_mod._CLAVE_MARCADOR_PII)
        assert fila is not None
        assert fila.valor == main_mod._huella_migracion_pii()

    # Segunda ejecución con marcador debe omitirse sin consultar tabla users.
    consultas: list[str] = []

    def _capturar(_conn, _cursor, statement, _parameters, _context, _executemany):
        consultas.append(statement)

    event.listen(db_mod.engine, "before_cursor_execute", _capturar)
    try:
        main_mod._migrar_pii(usar_marcador=True)
    finally:
        event.remove(db_mod.engine, "before_cursor_execute", _capturar)
    assert not any("FROM users" in s for s in consultas)

    # Con VIE_FORZAR_MIGRACION_PII=1 vuelve a ejecutarse.
    monkeypatch.setenv("VIE_FORZAR_MIGRACION_PII", "1")
    consultas.clear()
    event.listen(db_mod.engine, "before_cursor_execute", _capturar)
    try:
        main_mod._migrar_pii(usar_marcador=True)
    finally:
        event.remove(db_mod.engine, "before_cursor_execute", _capturar)
    assert any("FROM users" in s for s in consultas)


def test_retencion_marca_datos_purgados_y_reactivacion_la_limpia(db):
    org = Organization(name=f"Org Ret 466 {uuid4().hex[:6]}")
    db.add(org)
    db.flush()
    conj = Conjunto(
        organization_id=org.id,
        name="Conj Ret 466",
        code=f"ret466{uuid4().hex[:5]}",
        pais="CO",
        active=True,
    )
    db.add(conj)
    db.flush()
    ahora = utcnow()
    susc = Suscripcion(
        conjunto_id=conj.id,
        estado="activa",
        proveedor="manual",
        precio_cop=50000,
        moneda="COP",
        checkout_token=f"tok-{uuid4().hex}",
        periodo_inicio=ahora - timedelta(days=260),
        periodo_fin=ahora - timedelta(days=220),
    )
    db.add(susc)
    db.commit()

    assert susc.datos_purgados_en is None
    retencion_suscripciones.purgar_conjuntos_vencidos(db, meses=6, ahora=ahora)
    db.refresh(susc)
    assert susc.datos_purgados_en is not None

    # No vuelve a aparecer como candidata en el siguiente barrido.
    assert susc.id not in {
        s.id for s in retencion_suscripciones.suscripciones_candidatas(db, meses=6, ahora=ahora)
    }

    # Al reactivar manualmente se limpia datos_purgados_en.
    suscripciones.activar_manual(
        db, susc, actor="superadmin", referencia=f"ref-react-{uuid4().hex[:6]}", monto=50000
    )
    db.refresh(susc)
    assert susc.datos_purgados_en is None


def test_purga_prueba_dos_fases_evita_toctou_si_pago_llega_antes_de_borrar(db, monkeypatch):
    org = Organization(name=f"Org TOCTOU {uuid4().hex[:6]}")
    db.add(org)
    db.flush()
    conj = Conjunto(
        organization_id=org.id,
        name="Conj TOCTOU",
        code=f"toc{uuid4().hex[:6]}",
        pais="CO",
        active=True,
    )
    db.add(conj)
    db.flush()
    ahora = utcnow()
    susc = Suscripcion(
        conjunto_id=conj.id,
        estado="pendiente",
        proveedor="mercadopago",
        precio_cop=50000,
        moneda="COP",
        preapproval_id="pre-toctou-1",
        checkout_token=f"tok-{uuid4().hex}",
    )
    db.add(susc)
    db.flush()
    prueba = PruebaSuscripcion(
        suscripcion_id=susc.id,
        inicio_en=ahora - timedelta(days=35),
        fin_en=ahora - timedelta(days=2),
        limite_usuarios=25,
    )
    db.add(prueba)
    db.commit()

    def _cancelar_simulando_pago_concurrente(preapproval_id: str):
        # Simula que durante la llamada HTTP a Mercado Pago entra un pago aprobado.
        with db_mod.SessionLocal() as otra:
            otra.add(
                PagoSuscripcion(
                    suscripcion_id=susc.id,
                    proveedor="mercadopago",
                    referencia=f"ref-toctou-{uuid4().hex[:8]}",
                    monto_cop=50000,
                    moneda="COP",
                    pagado_en=ahora,
                    periodo_inicio=ahora,
                    periodo_fin=ahora + timedelta(days=30),
                )
            )
            otra.commit()
        return {"status": "cancelled"}

    monkeypatch.setattr(
        mercadopago, "cancelar_preapproval", _cancelar_simulando_pago_concurrente
    )

    resumen = pruebas_gratuitas.purgar_pruebas_vencidas(db, ahora=ahora)
    assert resumen["pruebas"] == 0
    assert resumen["conjuntos"] == 0
    assert db.get(Conjunto, conj.id) is not None


def test_short_code_8_caracteres_y_limite_reintentos(db, monkeypatch):
    code = api_mod.new_short_code(db)
    assert len(code) == 8
    assert all(ch in api_mod.CODE_ALPHABET for ch in code)

    # Forzar colisión perpetua debe lanzar RuntimeError en vez de bucle infinito.
    monkeypatch.setattr(api_mod.secrets, "choice", lambda seq: "A")
    existing = db.query(Visit).first()
    if existing is not None:
        original = existing.short_code
        existing.short_code = "AAAAAAAA"
        db.commit()
        try:
            with pytest.raises(RuntimeError, match="código corto"):
                api_mod._codigo_unico(db, Visit)
        finally:
            existing.short_code = original
            db.commit()


def test_recordatorios_barrido_paginado_por_lotes_de_residentes(db, monkeypatch):
    monkeypatch.setattr(recordatorios, "_LOTE_RESIDENTES_BARRIDO", 1)
    monkeypatch.setattr(recordatorios, "_LOTE_IN_RECORDATORIOS", 1)

    org = Organization(name=f"Org Rec Lote {uuid4().hex[:6]}")
    db.add(org)
    db.flush()
    conj = Conjunto(
        organization_id=org.id,
        name="Conj Rec Lote",
        code=f"recl{uuid4().hex[:6]}",
        pais="CO",
        active=True,
    )
    db.add(conj)
    db.commit()

    res1_id = crear_cuenta_activa(
        f"rec_lote1_{uuid4().hex[:5]}",
        role="residente",
        email="lote1@example.com",
        conjunto_id=conj.id,
    )
    res2_id = crear_cuenta_activa(
        f"rec_lote2_{uuid4().hex[:5]}",
        role="residente",
        email="lote2@example.com",
        conjunto_id=conj.id,
    )
    for res_id in (res1_id, res2_id):
        res = db.get(User, res_id)
        db.add(
            Package(
                uuid=str(uuid4()),
                short_code=api_mod._codigo_unico(db, Package),
                conjunto_id=res.conjunto_id,
                resident_id=res.id,
                description="paquete lote",
                status="en_porteria",
                tercero=False,
                importado_contingencia=False,
            )
        )
    db.commit()

    enviados_dest: list[str] = []

    class _AdaptadorFalso:
        modo = "prueba"
        habilitado_global = True
        configurado = True
        soporta_imagenes = False
        soporta_aviso_completo = False

        async def enviar(self, destinatario, asunto, texto):
            enviados_dest.append(destinatario)

    total = asyncio.run(
        recordatorios.enviar_recordatorios(
            db=db,
            adaptadores={
                recordatorios.CANAL_EMAIL: _AdaptadorFalso(),
                recordatorios.CANAL_WHATSAPP: None,
            },
        )
    )
    assert total >= 2
    assert "lote1@example.com" in enviados_dest
    assert "lote2@example.com" in enviados_dest


def test_admin_page_no_abre_session_anidada(client, monkeypatch):
    abiertas = []

    def _trampa():
        abiertas.append(True)
        raise AssertionError("No debería abrir una SessionLocal anidada en admin_page")

    monkeypatch.setattr(asistente_conjunto, "SessionLocal", _trampa)
    login(client, "admin1")
    r = client.get("/admin")
    assert r.status_code == 200
    assert abiertas == []
