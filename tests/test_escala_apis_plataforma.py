"""Pruebas de APIs y consultas SQL a escala para miles de orgs y cientos de conjuntos (#466 PR 2)."""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import event

from app import (
    asistente_presupuesto,
    database as db_mod,
    plataforma_catalogo,
    suscripciones,
    suscripciones_csv,
)
from app.auth import hash_password
from app.models import (
    ROLE_SUPERADMIN,
    Conjunto,
    Organization,
    PruebaSuscripcion,
    SolicitudPagoManual,
    Suscripcion,
    User,
)
from app.utils import utcnow
from conftest import crear_cuenta_activa, login


def _login_superadmin(client, db):
    username = f"sa_escala_{uuid4().hex[:6]}"
    db.add(
        User(
            username=username,
            password_hash=hash_password("clave123"),
            nombres="Super",
            apellidos="Escala",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
    )
    db.commit()
    login(client, username, conjunto="plataforma")


@pytest.fixture
def db():
    with db_mod.SessionLocal() as sesion:
        yield sesion


def test_columnas_norm_sincronizadas_y_paginacion_sin_group_by_global(db):
    sufijo = uuid4().hex[:6]
    org = Organization(name=f"Organización Árbol {sufijo}")
    db.add(org)
    db.flush()
    assert org.name_norm == f"organizacion arbol {sufijo}"

    conj = Conjunto(
        organization_id=org.id,
        name=f"Edificio Ñandú {sufijo}",
        code=f"nan{sufijo}",
        pais="CO",
        active=True,
    )
    db.add(conj)
    db.commit()
    assert conj.name_norm == f"edificio nandu {sufijo}"
    assert conj.code_norm == f"nan{sufijo}"

    # Actualización ORM sincroniza automáticamente *_norm.
    org.name = f"Organización Búho {sufijo}"
    conj.name = f"Torre Éxito {sufijo}"
    db.commit()
    assert org.name_norm == f"organizacion buho {sufijo}"
    assert conj.name_norm == f"torre exito {sufijo}"

    # En orden por defecto ('nombre') sin solo_pendientes, listar_organizaciones_paginadas
    # pagina Organizations primero y solo agrupa conteos con `WHERE organization_id IN (...)`.
    consultas: list[str] = []

    def _capturar(_conn, _cursor, statement, _parameters, _context, _executemany):
        consultas.append(statement)

    event.listen(db_mod.engine, "before_cursor_execute", _capturar)
    try:
        res = plataforma_catalogo.listar_organizaciones_paginadas(
            db, orden="nombre", solo_pendientes=False, pagina=1, por_pagina=10
        )
    finally:
        event.remove(db_mod.engine, "before_cursor_execute", _capturar)

    assert res["total_paginas"] >= 1
    group_bys = [s for s in consultas if "GROUP BY conjuntos.organization_id" in s]
    assert group_bys
    assert all("organization_id IN" in s for s in group_bys)


def test_combobox_remoto_devuelve_has_more(client, db):
    sufijo = uuid4().hex[:6]
    org = Organization(name=f"Org Combo {sufijo}")
    db.add(org)
    db.flush()
    for i in range(23):
        db.add(
            Conjunto(
                organization_id=org.id,
                name=f"ComboConj {sufijo} {i:02d}",
                code=f"cc{sufijo}{i:02d}",
                pais="CO",
                active=True,
            )
        )
    db.commit()

    _login_superadmin(client, db)
    r = client.get("/api/plataforma/conjuntos/buscar", params={"q": f"ComboConj {sufijo}"})
    assert r.status_code == 200
    datos = r.json()
    assert datos["ok"] is True
    assert len(datos["items"]) == 20
    assert datos["has_more"] is True

    r2 = client.get(
        "/api/plataforma/conjuntos/buscar", params={"q": f"ComboConj {sufijo} 00"}
    )
    assert r2.status_code == 200
    assert len(r2.json()["items"]) == 1
    assert r2.json()["has_more"] is False


def test_enlaces_organizacion_sin_n_mas_uno_paginado_y_streaming_csv(client, db):
    sufijo = uuid4().hex[:6]
    org = Organization(name=f"=Org Enlaces {sufijo}")
    db.add(org)
    db.flush()
    ahora = utcnow()
    for i in range(15):
        conj = Conjunto(
            organization_id=org.id,
            name=f"Torre Enlace {sufijo} {i:02d}",
            code=f"enl{sufijo}{i:02d}",
            pais="CO",
            active=True,
        )
        db.add(conj)
        db.flush()
        susc = Suscripcion(
            conjunto_id=conj.id,
            estado="activa" if i % 2 == 0 else "pendiente",
            proveedor="manual",
            precio_cop=50000,
            moneda="COP",
            checkout_token=f"tok-enl-{sufijo}-{i}",
            periodo_inicio=ahora - timedelta(days=5) if i % 2 == 0 else None,
            periodo_fin=ahora + timedelta(days=25) if i % 2 == 0 else None,
        )
        db.add(susc)
        db.flush()
        if i % 2 == 1:
            db.add(
                PruebaSuscripcion(
                    suscripcion_id=susc.id,
                    inicio_en=ahora - timedelta(days=2),
                    fin_en=ahora + timedelta(days=20),
                    limite_usuarios=25,
                )
            )
    db.commit()

    # Verificar que listar_enlaces_organizacion no hace N+1 sobre suscripciones_prueba.
    consultas: list[str] = []

    def _capturar(_conn, _cursor, statement, _parameters, _context, _executemany):
        consultas.append(statement)

    event.listen(db_mod.engine, "before_cursor_execute", _capturar)
    try:
        pag = suscripciones_csv.listar_enlaces_organizacion(
            db, org.id, pagina=1, por_pagina=5, estado="prueba"
        )
    finally:
        event.remove(db_mod.engine, "before_cursor_execute", _capturar)

    assert pag["total"] == 15
    assert pag["total_filtrados"] == 7
    assert pag["total_paginas"] == 2
    assert pag["has_more"] is True
    assert len(pag["enlaces"]) == 5
    assert all(e["estado"] == "prueba" for e in pag["enlaces"])
    # Sin N+1: como mucho 4 consultas SQL (org, count org, count filtrado, page con joinedload).
    assert len(consultas) <= 5

    # Streaming CSV conserva BOM, _celda_segura, nosniff y private no-store.
    _login_superadmin(client, db)
    r_csv = client.get(f"/api/plataforma/organizaciones/{org.id}/suscripciones/enlaces.csv")
    assert r_csv.status_code == 200
    assert r_csv.headers["x-content-type-options"] == "nosniff"
    assert r_csv.headers["cache-control"] == "private, no-store"
    assert r_csv.content.startswith(b"\xef\xbb\xbf")
    texto_csv = r_csv.content.decode("utf-8-sig")
    assert f"'=Org Enlaces {sufijo}" in texto_csv
    assert texto_csv.count(f"Torre Enlace {sufijo}") == 15


def test_resumen_organizacion_paginado_y_aislado_en_suscripcion(client, db):
    sufijo = uuid4().hex[:6]
    org_a = Organization(name=f"Org Susc A {sufijo}")
    org_b = Organization(name=f"Org Susc B {sufijo}")
    db.add_all([org_a, org_b])
    db.flush()

    ahora = utcnow()
    conj_principal = None
    for i in range(30):
        conj = Conjunto(
            organization_id=org_a.id,
            name=f"Edificio SuscA {sufijo} {i:02d}",
            code=f"sa{sufijo}{i:02d}",
            pais="CO",
            active=True,
        )
        db.add(conj)
        db.flush()
        if conj_principal is None:
            conj_principal = conj
            db.add(
                Suscripcion(
                    conjunto_id=conj.id,
                    estado="activa",
                    proveedor="manual",
                    precio_cop=50000,
                    moneda="COP",
                    checkout_token=f"tok-susc-org-{sufijo}",
                    periodo_inicio=ahora - timedelta(days=5),
                    periodo_fin=ahora + timedelta(days=25),
                )
            )
    conj_ajeno = Conjunto(
        organization_id=org_b.id,
        name=f"Edificio Ajeno {sufijo}",
        code=f"sb{sufijo}00",
        pais="CO",
        active=True,
    )
    db.add(conj_ajeno)
    db.commit()

    admin_user = f"adm_susc_{sufijo}"
    crear_cuenta_activa(
        admin_user, role="admin", conjunto_id=conj_principal.id
    )
    login(client, admin_user, conjunto=conj_principal.code)

    r1 = client.get("/suscripcion", params={"pagina_org": "1"})
    assert r1.status_code == 200
    assert f"Edificio SuscA {sufijo} 00" in r1.text
    assert f"Edificio SuscA {sufijo} 29" not in r1.text
    assert f"Edificio Ajeno {sufijo}" not in r1.text

    r2 = client.get("/suscripcion", params={"pagina_org": "2"})
    assert r2.status_code == 200
    assert f"Edificio SuscA {sufijo} 29" in r2.text

    rq = client.get("/suscripcion", params={"q_org": f"sa{sufijo}28"})
    assert rq.status_code == 200
    assert f"Edificio SuscA {sufijo} 28" in rq.text
    assert f"Edificio SuscA {sufijo} 01" not in rq.text


def test_suscripciones_sql_resumen_y_paginacion_plataforma(client, db):
    sufijo = uuid4().hex[:6]
    org = Organization(name=f"Org SQL Susc {sufijo}")
    db.add(org)
    db.flush()
    ahora = utcnow()
    susc_creadas = []
    for i in range(4):
        conj = Conjunto(
            organization_id=org.id,
            name=f"Conj SQL {sufijo} {i}",
            code=f"csql{sufijo}{i}",
            pais="CO",
            active=True,
        )
        db.add(conj)
        db.flush()
        susc = Suscripcion(
            conjunto_id=conj.id,
            estado="activa",
            proveedor="manual",
            precio_cop=50000,
            moneda="COP",
            checkout_token=f"tok-sql-{sufijo}-{i}",
            periodo_inicio=ahora - timedelta(days=2),
            periodo_fin=ahora + timedelta(days=28),
        )
        db.add(susc)
        db.flush()
        susc_creadas.append(susc)
        db.add(
            SolicitudPagoManual(
                suscripcion_id=susc.id,
                estado="pendiente",
                nota=f"Nota {sufijo} {i}",
            )
        )
    db.commit()

    org_id = org.id
    try:
        resumen = suscripciones.resumen_usuarios(db, ahora=ahora)
        assert resumen["suscripciones_activas"] >= 4

        filas, total, total_pags = suscripciones.listar_suscripciones_plataforma_paginadas(
            db, q=f"Conj SQL {sufijo}", pagina=1, por_pagina=2, ahora=ahora
        )
        assert total == 4
        assert total_pags == 2
        assert len(filas) == 2

        _login_superadmin(client, db)
        r = client.get("/plataforma", params={"susc_q": f"Conj SQL {sufijo}", "sol_q": f"Conj SQL {sufijo}"})
        assert r.status_code == 200
        assert f"Conj SQL {sufijo} 0" in r.text
    finally:
        susc_ids = [s.id for s in susc_creadas]
        db.query(SolicitudPagoManual).filter(
            SolicitudPagoManual.suscripcion_id.in_(susc_ids)
        ).delete(synchronize_session=False)
        db.query(Suscripcion).filter(Suscripcion.id.in_(susc_ids)).delete(
            synchronize_session=False
        )
        db.query(Conjunto).filter(Conjunto.organization_id == org_id).delete(
            synchronize_session=False
        )
        db.query(Organization).filter(Organization.id == org_id).delete(
            synchronize_session=False
        )
        db.commit()


def test_asistente_listar_usuarios_pagina_en_sql(db):
    consultas: list[str] = []

    def _capturar(_conn, _cursor, statement, _parameters, _context, _executemany):
        consultas.append(statement)

    event.listen(db_mod.engine, "before_cursor_execute", _capturar)
    try:
        res = asistente_presupuesto.listar_usuarios(
            db, desde="2026-04-01", hasta="2026-04-30", pagina=1, por_pagina=5
        )
    finally:
        event.remove(db_mod.engine, "before_cursor_execute", _capturar)

    assert res["ok"] is True
    assert len(res["usuarios"]) <= 5
    assert any("LIMIT" in s and "OFFSET" in s for s in consultas)


@pytest.mark.parametrize(
    "caso,estado,dias_fin,dias_gracia,cancelar_al_final,con_prueba,prueba_dias_fin,prueba_convertida",
    [
        ("activa", "activa", 15, 22, False, False, None, False),
        ("cancelada_al_final", "activa", 15, 22, True, False, None, False),
        ("gracia", "activa", -2, 5, False, False, None, False),
        ("vencida", "activa", -10, -3, False, False, None, False),
        ("cancelada", "cancelada", -10, None, False, False, None, False),
        ("pendiente", "pendiente", None, None, False, False, None, False),
        ("prueba", "pendiente", None, None, False, True, 10, False),
        ("prueba_vencida", "pendiente", None, None, False, True, -2, False),
        ("prueba_convertida_pendiente", "pendiente", None, None, False, True, -2, True),
    ],
)
def test_estado_efectivo_sql_coincide_con_python(
    db,
    caso,
    estado,
    dias_fin,
    dias_gracia,
    cancelar_al_final,
    con_prueba,
    prueba_dias_fin,
    prueba_convertida,
):
    ahora = utcnow()
    org = Organization(name=f"Org Paridad {caso} {uuid4().hex[:5]}")
    db.add(org)
    db.flush()
    conj = Conjunto(
        organization_id=org.id,
        name=f"Conj {caso}",
        code=f"par{uuid4().hex[:7]}",
        pais="CO",
        active=True,
    )
    db.add(conj)
    db.flush()
    susc = Suscripcion(
        conjunto_id=conj.id,
        estado=estado,
        proveedor="manual",
        precio_cop=50000,
        moneda="COP",
        checkout_token=f"tok-{uuid4().hex}",
        periodo_inicio=ahora - timedelta(days=30) if dias_fin is not None else None,
        periodo_fin=ahora + timedelta(days=dias_fin) if dias_fin is not None else None,
        gracia_hasta=ahora + timedelta(days=dias_gracia) if dias_gracia is not None else None,
        cancelar_al_final=cancelar_al_final,
    )
    db.add(susc)
    db.flush()
    prueba = None
    if con_prueba:
        prueba = PruebaSuscripcion(
            suscripcion_id=susc.id,
            inicio_en=ahora - timedelta(days=20),
            fin_en=ahora + timedelta(days=prueba_dias_fin),
            convertida_en=ahora - timedelta(days=1) if prueba_convertida else None,
            limite_usuarios=25,
        )
        db.add(prueba)
    db.commit()
    try:
        db.refresh(susc)
        esperado = suscripciones.estado_efectivo(susc, ahora)
        calculado_sql = (
            db.query(suscripciones._estado_efectivo_sql(ahora))
            .select_from(Suscripcion)
            .outerjoin(
                PruebaSuscripcion, PruebaSuscripcion.suscripcion_id == Suscripcion.id
            )
            .filter(Suscripcion.id == susc.id)
            .scalar()
        )
        assert (
            calculado_sql == esperado
        ), f"Divergencia en {caso}: sql={calculado_sql} vs py={esperado}"
    finally:
        if prueba is not None:
            db.query(PruebaSuscripcion).filter(PruebaSuscripcion.id == prueba.id).delete()
        db.query(Suscripcion).filter(Suscripcion.id == susc.id).delete()
        db.query(Conjunto).filter(Conjunto.id == conj.id).delete()
        db.query(Organization).filter(Organization.id == org.id).delete()
        db.commit()
