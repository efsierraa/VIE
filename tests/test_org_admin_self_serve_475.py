"""Pruebas de autoservicio multi-conjunto (`org_admin`), anti-reactivación y copy comercial (PR 2/2 #475)."""

from __future__ import annotations

import time
from datetime import timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from app import auth, pruebas_gratuitas, suscripciones, totp
from app.auth import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_ORG_ADMIN,
    ROLE_SUPERADMIN,
    Conjunto,
    EditLog,
    Invitation,
    Organization,
    PagoSuscripcion,
    PruebaConjuntoExtra,
    PruebaElegibilidad,
    PruebaSuscripcion,
    SolicitudPagoManual,
    SolicitudPrueba,
    Suscripcion,
    User,
)
from app.utils import utcnow

ORIGIN = {"Origin": "http://testserver"}


def _limpiar_por_org_names(nombres: list[str], correos: list[str] | None = None) -> None:
    with SessionLocal() as db:
        org_ids = [
            f[0]
            for f in db.query(Organization.id)
            .filter(Organization.name.in_(nombres))
            .all()
        ]
        if org_ids:
            conj_ids = [
                f[0]
                for f in db.query(Conjunto.id)
                .filter(Conjunto.organization_id.in_(org_ids))
                .all()
            ]
            u_ids = [
                f[0]
                for f in db.query(User.id)
                .filter(User.organization_id.in_(org_ids))
                .all()
            ]
            if conj_ids:
                u_ids.extend(
                    f[0]
                    for f in db.query(User.id)
                    .filter(User.conjunto_id.in_(conj_ids))
                    .all()
                )
                susc_ids = [
                    f[0]
                    for f in db.query(Suscripcion.id)
                    .filter(Suscripcion.conjunto_id.in_(conj_ids))
                    .all()
                ]
                if susc_ids:
                    p_ids = [
                        f[0]
                        for f in db.query(PruebaSuscripcion.id)
                        .filter(PruebaSuscripcion.suscripcion_id.in_(susc_ids))
                        .all()
                    ]
                    if p_ids:
                        db.query(PruebaConjuntoExtra).filter(
                            PruebaConjuntoExtra.prueba_id.in_(p_ids)
                        ).delete(synchronize_session=False)
                    db.query(PruebaSuscripcion).filter(
                        PruebaSuscripcion.suscripcion_id.in_(susc_ids)
                    ).delete(synchronize_session=False)
                    db.query(PagoSuscripcion).filter(
                        PagoSuscripcion.suscripcion_id.in_(susc_ids)
                    ).delete(synchronize_session=False)
                    db.query(SolicitudPagoManual).filter(
                        SolicitudPagoManual.suscripcion_id.in_(susc_ids)
                    ).delete(synchronize_session=False)
                    db.query(Suscripcion).filter(Suscripcion.id.in_(susc_ids)).delete(
                        synchronize_session=False
                    )
                db.query(EditLog).filter(EditLog.conjunto_id.in_(conj_ids)).delete(
                    synchronize_session=False
                )
            if u_ids:
                db.query(Invitation).filter(Invitation.user_id.in_(u_ids)).delete(
                    synchronize_session=False
                )
                db.query(User).filter(User.id.in_(u_ids)).delete(
                    synchronize_session=False
                )
            if conj_ids:
                db.query(Conjunto).filter(Conjunto.id.in_(conj_ids)).delete(
                    synchronize_session=False
                )
            db.query(Organization).filter(Organization.id.in_(org_ids)).delete(
                synchronize_session=False
            )
        for correo in correos or []:
            h = pruebas_gratuitas.hash_email_elegibilidad(
                pruebas_gratuitas.canonicalizar_email_elegibilidad(correo)
            )
            db.query(SolicitudPrueba).filter(SolicitudPrueba.email_hash == h).delete(
                synchronize_session=False
            )
            db.query(PruebaElegibilidad).filter(
                PruebaElegibilidad.email_hash == h
            ).delete(synchronize_session=False)
        db.commit()


def _crear_superadmin_temp(sufijo: str) -> tuple[int, str, str, str]:
    secret = totp.generar_secreto()
    username = f"sa475_{sufijo}"
    password = "SuperClave475!"
    with SessionLocal() as db:
        u = User(
            username=username,
            password_hash=hash_password(password),
            nombres="Super",
            apellidos="Admin",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            organization_id=None,
            totp_secret=secret,
            totp_enabled=True,
            active=True,
        )
        db.add(u)
        db.commit()
        return u.id, username, password, secret


def _login_superadmin(client: TestClient, username: str, password: str, secret: str) -> None:
    r = client.post(
        "/login",
        data={"conjunto": CODIGO_PLATAFORMA, "username": username, "password": password},
        headers=ORIGIN,
        follow_redirects=False,
    )
    assert r.status_code == 303
    r2 = client.post(
        "/login/2fa",
        data={"code": totp._codigo(secret, int(time.time()) // 30)},
        headers=ORIGIN,
        follow_redirects=False,
    )
    assert r2.status_code == 303


def test_plan_organizacion_pagado_activa_al_pagar_segundo_y_bloquea_resurreccion(client, monkeypatch):
    monkeypatch.setenv("VIE_ENFORCE_ADMIN_2FA", "1")
    sufijo = uuid4().hex[:8]
    org_name = f"Org Seguridad {sufijo}"
    codigo_org = f"org-seg-{sufijo}"
    c1_code = f"s1-{sufijo}"
    c2_code = f"s2-{sufijo}"
    correo = f"seg_{sufijo}@example.com"
    sa_id, sa_user, sa_pw, sa_sec = _crear_superadmin_temp(sufijo)

    try:
        # Alta pagada Plan Organización (2 conjuntos)
        r = client.post(
            "/suscribirse",
            data={
                "organizacion": org_name,
                "codigo_organizacion": codigo_org,
                "conjunto": f"Edificio Uno {sufijo}",
                "codigo": c1_code,
                "plan": "organizacion",
                "cantidad": "2",
                "conjunto_extra": f"Edificio Dos {sufijo}",
                "codigo_extra": c2_code,
                "pais": "CO",
                "nombres": "Camila",
                "apellidos": "Rojas",
                "username": f"camila_{sufijo}",
                "email": correo,
                "password": "ClaveSegura475!",
                "accion": "manual",
                "pago": "1",
            },
            headers=ORIGIN,
            follow_redirects=False,
        )
        assert r.status_code == 303, r.text
        estado_url = r.headers["location"]

        # Sin cookie (otro navegador), /suscripcion/estado/<token> NO expone codigo_org ni PII
        otro_cliente = TestClient(app)
        r_otro = otro_cliente.get(estado_url)
        assert r_otro.status_code == 200
        assert codigo_org not in r_otro.text

        # En /suscripcion/confirmada (donde carga GTM), NUNCA se expone codigo_org aunque exista cookie vie_org_alta
        with SessionLocal() as db:
            org = db.query(Organization).filter(Organization.name == org_name).one()
            s1 = (
                db.query(Suscripcion)
                .join(Conjunto, Suscripcion.conjunto_id == Conjunto.id)
                .filter(Conjunto.code == c1_code)
                .one()
            )
            s2 = (
                db.query(Suscripcion)
                .join(Conjunto, Suscripcion.conjunto_id == Conjunto.id)
                .filter(Conjunto.code == c2_code)
                .one()
            )
            oa = (
                db.query(User)
                .filter(User.organization_id == org.id, User.role == ROLE_ORG_ADMIN)
                .one()
            )
            assert oa.active is False
            assert oa.pendiente_activacion_pago is True

            # Pagar PRIMERO el Conjunto 2 activa Conjunto 2 y org_admin atómicamente (una sola vez)
            suscripciones.activar_manual(
                db, s2, actor=sa_user, monto=50000, referencia=f"ref-s2-{sufijo}"
            )
            db.refresh(oa)
            assert oa.active is True
            assert oa.pendiente_activacion_pago is False

            # /suscripcion/confirmada nunca expone codigo_org ni username (protección GTM)
            s2_id = s2.id
            org_id = org.id
            oa_id = oa.id
            s1_id = s1.id

        # Simular cookie de confirmación en el mismo navegador que conserva vie_org_alta
        client.cookies.set(
            auth.CONFIRMACION_COMPRA_COOKIE,
            auth._confirmacion_compra.dumps({"sid": s2_id}),
        )
        r_conf = client.get("/suscripcion/confirmada")
        assert r_conf.status_code == 200
        assert codigo_org not in r_conf.text
        assert f"camila_{sufijo}" not in r_conf.text

        # Superadmin revoca al org_admin -> pagar Conjunto 1 NO puede resucitarlo
        sa_client = TestClient(app)
        _login_superadmin(sa_client, sa_user, sa_pw, sa_sec)
        r_rev = sa_client.post(
            f"/api/plataforma/organizaciones/{org_id}/org-admins/{oa_id}/toggle",
            headers=ORIGIN,
        )
        assert r_rev.status_code == 200
        assert r_rev.json()["active"] is False

        with SessionLocal() as db:
            s1_db = db.get(Suscripcion, s1_id)
            suscripciones.activar_manual(
                db, s1_db, actor=sa_user, monto=50000, referencia=f"ref-s1-{sufijo}"
            )
            oa_final = db.get(User, oa_id)
            assert oa_final is not None
            assert oa_final.active is False
            assert oa_final.pendiente_activacion_pago is False
    finally:
        _limpiar_por_org_names([org_name], [correo])
        with SessionLocal() as db:
            db.query(User).filter(User.id == sa_id).delete(synchronize_session=False)
            db.commit()


def test_bloquear_activacion_antes_del_primer_pago_impide_activar_org_admin(monkeypatch):
    monkeypatch.setenv("VIE_ENFORCE_ADMIN_2FA", "1")
    sufijo = uuid4().hex[:8]
    org_name = f"Org PreRev {sufijo}"
    codigo_org = f"org-prev-{sufijo}"
    correo = f"prev_{sufijo}@example.com"
    sa_id, sa_user, sa_pw, sa_sec = _crear_superadmin_temp(sufijo)

    try:
        with SessionLocal() as db:
            creadas = suscripciones.crear_suscripciones_pendientes(
                db,
                organizacion=org_name,
                codigo_organizacion=codigo_org,
                conjuntos=[(f"Uno {sufijo}", f"u1-{sufijo}"), (f"Dos {sufijo}", f"u2-{sufijo}")],
                pais="CO",
                nombres="Andres",
                apellidos="Soto",
                username=f"andres_{sufijo}",
                email=correo,
                password="ClaveSegura475!",
                permitir_prueba=False,
            )
            s1_id = creadas[0].id
            org_id = creadas[0].conjunto.organization_id
            oa_id = creadas[0].admin_id

        sa_client = TestClient(app)
        _login_superadmin(sa_client, sa_user, sa_pw, sa_sec)
        r_bloq = sa_client.post(
            f"/api/plataforma/organizaciones/{org_id}/org-admins/{oa_id}/bloquear-activacion",
            headers=ORIGIN,
        )
        assert r_bloq.status_code == 200
        assert r_bloq.json()["active"] is False
        assert r_bloq.json()["pendiente_activacion_pago"] is False

        with SessionLocal() as db:
            s1_db = db.get(Suscripcion, s1_id)
            suscripciones.activar_manual(
                db, s1_db, actor=sa_user, monto=50000, referencia=f"ref-pre-{sufijo}"
            )
            oa_db = db.get(User, oa_id)
            assert oa_db is not None
            assert oa_db.active is False
            assert oa_db.pendiente_activacion_pago is False
    finally:
        _limpiar_por_org_names([org_name], [correo])
        with SessionLocal() as db:
            db.query(User).filter(User.id == sa_id).delete(synchronize_session=False)
            db.commit()


def test_validacion_y_colisiones_codigo_organizacion_en_suscribirse(client):
    sufijo = uuid4().hex[:8]
    org_name = f"Org Colision {sufijo}"
    c1 = f"col1-{sufijo}"
    c2 = f"col2-{sufijo}"
    correo = f"col_{sufijo}@example.com"

    # Sin prefijo org- -> 400
    r_bad = client.post(
        "/suscribirse",
        data={
            "organizacion": org_name,
            "codigo_organizacion": f"sinprefijo-{sufijo}",
            "conjunto": f"Uno {sufijo}",
            "codigo": c1,
            "plan": "organizacion",
            "cantidad": "2",
            "conjunto_extra": f"Dos {sufijo}",
            "codigo_extra": c2,
            "pais": "CO",
            "nombres": "Ana",
            "apellidos": "Luz",
            "username": f"ana_{sufijo}",
            "email": correo,
            "password": "ClaveSegura475!",
            "accion": "manual",
            "pago": "1",
        },
        headers=ORIGIN,
        follow_redirects=False,
    )
    assert r_bad.status_code == 400

    # Igual al código de uno de los conjuntos del mismo formulario -> 400
    r_same = client.post(
        "/suscribirse",
        data={
            "organizacion": org_name,
            "codigo_organizacion": f"org-{sufijo}",
            "conjunto": f"Uno {sufijo}",
            "codigo": f"org-{sufijo}",
            "plan": "organizacion",
            "cantidad": "2",
            "conjunto_extra": f"Dos {sufijo}",
            "codigo_extra": c2,
            "pais": "CO",
            "nombres": "Ana",
            "apellidos": "Luz",
            "username": f"ana_{sufijo}",
            "email": correo,
            "password": "ClaveSegura475!",
            "accion": "manual",
            "pago": "1",
        },
        headers=ORIGIN,
        follow_redirects=False,
    )
    assert r_same.status_code == 400


def test_copy_comercial_multi_conjunto_en_landing_y_suscribirse(client):
    client.cookies.clear()
    r_land = client.get("/")
    assert r_land.status_code == 200
    assert "una sola cuenta" in r_land.text
    assert "selector rápido" in r_land.text

    r_sub = client.get("/suscribirse")
    assert r_sub.status_code == 200
    assert 'id="codigo-organizacion"' in r_sub.text
    assert "un solo 2FA" in r_sub.text
    assert "{maximo}" not in r_sub.text
    assert "{limite}" not in r_sub.text
