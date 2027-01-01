"""Pruebas de hardening, seguridad, purga/retención y UX/UI de `org_admin` (PR 1/2 #475)."""

from __future__ import annotations

import secrets
import time
from datetime import timedelta
from uuid import uuid4

import pytest

from app import pruebas_gratuitas, retencion_suscripciones, suscripciones, suscripciones_csv, totp
from app.auth import hash_password
from app.database import SessionLocal
from app.models import (
    ROLE_ADMIN,
    ROLE_ORG_ADMIN,
    Conjunto,
    EditLog,
    Feedback,
    Invitation,
    Organization,
    Package,
    PoolAccess,
    PruebaSuscripcion,
    SolicitudPagoManual,
    Suscripcion,
    User,
    Visit,
)
from app.tenancy import generar_codigo_organizacion_unico
from app.utils import utcnow

ORIGIN = {"Origin": "http://testserver"}


def _limpiar_orgs(org_ids: list[int]) -> None:
    with SessionLocal() as db:
        conj_ids = [
            f[0]
            for f in db.query(Conjunto.id)
            .filter(Conjunto.organization_id.in_(org_ids))
            .all()
        ]
        user_ids = [
            f[0]
            for f in db.query(User.id)
            .filter(User.organization_id.in_(org_ids))
            .all()
        ]
        if conj_ids:
            user_ids.extend(
                f[0]
                for f in db.query(User.id)
                .filter(User.conjunto_id.in_(conj_ids))
                .all()
            )
            db.query(PoolAccess).filter(PoolAccess.conjunto_id.in_(conj_ids)).delete(
                synchronize_session=False
            )
            db.query(Visit).filter(Visit.conjunto_id.in_(conj_ids)).delete(
                synchronize_session=False
            )
            db.query(Package).filter(Package.conjunto_id.in_(conj_ids)).delete(
                synchronize_session=False
            )
            db.query(EditLog).filter(EditLog.conjunto_id.in_(conj_ids)).delete(
                synchronize_session=False
            )
            susc_ids = [
                f[0]
                for f in db.query(Suscripcion.id)
                .filter(Suscripcion.conjunto_id.in_(conj_ids))
                .all()
            ]
            if susc_ids:
                db.query(PruebaSuscripcion).filter(
                    PruebaSuscripcion.suscripcion_id.in_(susc_ids)
                ).delete(synchronize_session=False)
                db.query(SolicitudPagoManual).filter(
                    SolicitudPagoManual.suscripcion_id.in_(susc_ids)
                ).delete(synchronize_session=False)
                db.query(Suscripcion).filter(Suscripcion.id.in_(susc_ids)).delete(
                    synchronize_session=False
                )
            db.query(Feedback).filter(Feedback.conjunto_id.in_(conj_ids)).delete(
                synchronize_session=False
            )
        if user_ids:
            db.query(EditLog).filter(EditLog.editor_id.in_(user_ids)).delete(
                synchronize_session=False
            )
            db.query(Feedback).filter(Feedback.user_id.in_(user_ids)).delete(
                synchronize_session=False
            )
            db.query(Invitation).filter(Invitation.user_id.in_(user_ids)).delete(
                synchronize_session=False
            )
            db.query(User).filter(User.id.in_(user_ids)).delete(
                synchronize_session=False
            )
        if conj_ids:
            db.query(Conjunto).filter(Conjunto.id.in_(conj_ids)).delete(
                synchronize_session=False
            )
        db.query(Organization).filter(Organization.id.in_(org_ids)).delete(
            synchronize_session=False
        )
        db.commit()


def _login_org_admin(client, org_code: str, username: str, password: str, secret: str) -> None:
    r = client.post(
        "/login",
        data={"conjunto": org_code, "username": username, "password": password},
        headers=ORIGIN,
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == "/login/2fa"
    r2 = client.post(
        "/login/2fa",
        data={"code": totp._codigo(secret, int(time.time()) // 30)},
        headers=ORIGIN,
        follow_redirects=False,
    )
    assert r2.status_code == 303
    assert r2.headers["location"] == "/admin"


def test_org_admin_piscina_edicion_y_correos_sin_500_ni_403(client, monkeypatch):
    monkeypatch.setenv("VIE_ENFORCE_ADMIN_2FA", "1")
    secret = totp.generar_secreto()
    org_ids: list[int] = []
    with SessionLocal() as db:
        org = Organization(name="Org Piscina 475")
        db.add(org)
        db.flush()
        org.code = generar_codigo_organizacion_unico(db, org.name, org.id)
        org_ids.append(org.id)
        conj = Conjunto(
            organization_id=org.id,
            name="Conjunto Piscina 475",
            code="piscina-475",
            active=True,
        )
        db.add(conj)
        db.flush()
        org_admin = User(
            username="oa_piscina_475",
            password_hash=hash_password("ClaveSegura475!"),
            nombres="Laura",
            apellidos="Gomez",
            role=ROLE_ORG_ADMIN,
            conjunto_id=None,
            organization_id=org.id,
            email="laura475@example.com",
            totp_secret=secret,
            totp_enabled=True,
            active=True,
        )
        residente = User(
            username="res_piscina_475",
            password_hash=hash_password("ClaveSegura475!"),
            nombres="Carlos",
            apellidos="Ruiz",
            role="residente",
            conjunto_id=conj.id,
            tower="1",
            apartment="101",
            email="carlos475@example.com",
            active=True,
        )
        db.add_all([org_admin, residente])
        db.flush()
        visita = Visit(
            uuid=str(uuid4()),
            conjunto_id=conj.id,
            resident_id=residente.id,
            visitor_name="Ana Visitante",
            visitor_email="ana.vis@example.com",
            subject="Visita de prueba",
            visitor_role="visitante",
            tower="1",
            apartment="101",
            manual=True,
            entry_guard_id=residente.id,
            status="dentro",
            entry_at=utcnow() - timedelta(hours=2),
            expires_at=utcnow() + timedelta(hours=6),
        )
        paquete = Package(
            uuid=str(uuid4()),
            conjunto_id=conj.id,
            resident_id=residente.id,
            nombre_tercero="Pedro Tercero",
            tercero_nombres="Pedro",
            tercero_apellidos="Tercero",
            tercero_email="pedro.tercero@example.com",
            tercero=True,
            tower="1",
            apartment="101",
            description="Caja mediana",
            status="en_porteria",
        )
        db.add_all([visita, paquete])
        db.commit()
        org_code = org.code
        res_id = residente.id
        conj_id = conj.id
        visita_uuid = visita.uuid
        paquete_uuid = paquete.uuid

    try:
        _login_org_admin(client, org_code, "oa_piscina_475", "ClaveSegura475!", secret)

        # Piscina: adulto, niño e invitado no deben crashear con 500 por guard.conjunto_id=None
        r_adulto = client.post(
            "/api/piscina/ingreso",
            json={"resident_id": res_id},
            headers=ORIGIN,
        )
        assert r_adulto.status_code == 200, r_adulto.text

        r_nino = client.post(
            "/api/piscina/ingreso-nino",
            json={
                "acompanante_id": res_id,
                "ninos": [{"nombres": "Sofi", "apellidos": "Ruiz", "edad": 8}],
            },
            headers=ORIGIN,
        )
        assert r_nino.status_code == 200, r_nino.text

        r_inv = client.post(
            "/api/piscina/ingreso-invitado",
            json={
                "padrino_id": res_id,
                "nombres": "Mario",
                "apellidos": "Silva",
                "ninos": [{"nombres": "Leo", "apellidos": "Silva", "edad": 7}],
            },
            headers=ORIGIN,
        )
        assert r_inv.status_code == 200, r_inv.text

        with SessionLocal() as db:
            filas_piscina = (
                db.query(PoolAccess).filter(PoolAccess.conjunto_id == conj_id).all()
            )
            assert len(filas_piscina) == 4
            oa_db = db.query(User).filter(User.username == "oa_piscina_475").first()
            assert oa_db is not None and oa_db.conjunto_id is None

        # Edición de visita manual y paquete tercero + lectura de correos (antes 403/ocultos)
        r_hist_html = client.get("/admin/historial")
        assert r_hist_html.status_code == 200
        assert "ana.vis@example.com" in r_hist_html.text

        r_hist_pkg = client.get("/admin/historial?tipo=paquetes")
        assert r_hist_pkg.status_code == 200
        assert "pedro.tercero@example.com" in r_hist_pkg.text

        r_edit_v = client.patch(
            f"/api/visits/{visita_uuid}/editar",
            json={
                "visitor_nombres": "Ana",
                "visitor_apellidos": "Actualizada",
                "subject": "Visita actualizada",
                "tower": "1",
                "apartment": "101",
                "visitor_role": "visitante",
                "visitor_email": "ana.nueva@example.com",
            },
            headers=ORIGIN,
        )
        assert r_edit_v.status_code == 200, r_edit_v.text

        r_edit_p = client.patch(
            f"/api/packages/{paquete_uuid}/editar",
            json={
                "nombres": "Pedro",
                "apellidos": "Editado",
                "celular": "3001234567",
                "tower": "1",
                "apartment": "101",
                "description": "Caja editada",
                "email": "pedro.nuevo@example.com",
            },
            headers=ORIGIN,
        )
        assert r_edit_p.status_code == 200, r_edit_p.text

        # Exportación del asistente (antes 403/404; ahora supera auth y tenancy del conjunto activo)
        r_exp = client.get("/api/admin/asistente/exportar?formato=json")
        assert r_exp.status_code == 409, r_exp.text
        assert r_exp.json().get("motivo") == "sin_clave_propia"
    finally:
        _limpiar_orgs(org_ids)


def test_org_admin_pantallas_ux_y_multipestana_suscripcion(client, monkeypatch):
    monkeypatch.setenv("VIE_ENFORCE_ADMIN_2FA", "1")
    secret = totp.generar_secreto()
    org_ids: list[int] = []
    with SessionLocal() as db:
        org = Organization(name="Org UX 475")
        org_ajena = Organization(name="Org Ajena 475")
        db.add_all([org, org_ajena])
        db.flush()
        org.code = generar_codigo_organizacion_unico(db, org.name, org.id)
        org_ajena.code = generar_codigo_organizacion_unico(db, org_ajena.name, org_ajena.id)
        org_ids.extend([org.id, org_ajena.id])

        c1 = Conjunto(organization_id=org.id, name="Edificio Norte 475", code="norte-475", active=True)
        c2 = Conjunto(organization_id=org.id, name="Edificio Sur 475", code="sur-475", active=True)
        c3 = Conjunto(organization_id=org.id, name="Edificio Pendiente 475", code="pend-475", active=False)
        c_ajeno = Conjunto(organization_id=org_ajena.id, name="Ajeno 475", code="ajeno-475", active=True)
        db.add_all([c1, c2, c3, c_ajeno])
        db.flush()

        tok_s1 = secrets.token_urlsafe(24)
        tok_s2 = secrets.token_urlsafe(24)
        tok_s3 = secrets.token_urlsafe(24)
        tok_ajeno = secrets.token_urlsafe(24)
        s1 = Suscripcion(
            conjunto_id=c1.id,
            estado="activa",
            precio_cop=50000,
            moneda="COP",
            periodo_fin=utcnow() + timedelta(days=25),
            checkout_token=tok_s1,
        )
        s2 = Suscripcion(
            conjunto_id=c2.id,
            estado="activa",
            precio_cop=50000,
            moneda="COP",
            periodo_fin=utcnow() + timedelta(days=25),
            checkout_token=tok_s2,
        )
        s3 = Suscripcion(
            conjunto_id=c3.id,
            estado="pendiente",
            precio_cop=50000,
            moneda="COP",
            checkout_token=tok_s3,
        )
        s_ajeno = Suscripcion(
            conjunto_id=c_ajeno.id,
            estado="pendiente",
            precio_cop=50000,
            moneda="COP",
            checkout_token=tok_ajeno,
        )
        oa = User(
            username="oa_ux_475",
            password_hash=hash_password("ClaveSegura475!"),
            nombres="Elena",
            apellidos="Paz",
            role=ROLE_ORG_ADMIN,
            conjunto_id=None,
            organization_id=org.id,
            email="elena475@example.com",
            totp_secret=secret,
            totp_enabled=True,
            active=True,
        )
        db.add_all([s1, s2, s3, s_ajeno, oa])
        db.commit()
        org_code = org.code
        c1_id, c2_id, c3_id = c1.id, c2.id, c3.id

    try:
        # /login menciona org-...
        r_login = client.get("/login")
        assert r_login.status_code == 200
        assert "org-..." in r_login.text

        # Sin sesión, /suscripcion/estado/<token> no filtra detalles ni nombre de org/conjunto
        r_pub = client.get(f"/suscripcion/estado/{tok_s3}")
        assert r_pub.status_code == 200
        assert "Edificio Pendiente 475" not in r_pub.text

        _login_org_admin(client, org_code, "oa_ux_475", "ClaveSegura475!", secret)

        # GET /suscribirse redirige a /suscripcion para org_admin con conjunto activo
        r_sub_redir = client.get("/suscribirse", follow_redirects=False)
        assert r_sub_redir.status_code == 303
        assert r_sub_redir.headers["location"] == "/suscripcion"

        # /cuenta muestra organización, org.code copiable, conjunto activo, #contacto-form y /admin/soporte
        r_cuenta = client.get("/cuenta")
        assert r_cuenta.status_code == 200
        assert org_code in r_cuenta.text
        assert 'command="--copy"' in r_cuenta.text
        assert 'id="contacto-form"' in r_cuenta.text
        assert "/admin/soporte" in r_cuenta.text
        assert "Edificio Norte 475" in r_cuenta.text
        assert "Tu cuenta no tiene un conjunto asignado" not in r_cuenta.text

        # /admin muestra Paquetes CSV y nombre del conjunto activo en Marca
        r_admin = client.get("/admin")
        assert r_admin.status_code == 200
        assert 'id="paquetes-csv-atajo"' in r_admin.text
        assert "Edificio Norte 475" in r_admin.text

        # /admin/cuentas muestra el código del conjunto activo (no "Sin conjunto")
        r_cuentas = client.get("/admin/cuentas")
        assert r_cuentas.status_code == 200
        assert "norte-475" in r_cuentas.text

        # /soporte muestra enlace a /admin/soporte
        r_soporte = client.get("/soporte")
        assert r_soporte.status_code == 200
        assert "/admin/soporte" in r_soporte.text

        # /suscripcion/estado/<token> muestra detalle para conjunto de su org, pero NO para org ajena
        r_est_propia = client.get(f"/suscripcion/estado/{tok_s3}")
        assert r_est_propia.status_code == 200
        assert "Edificio Pendiente 475" in r_est_propia.text

        r_est_ajena = client.get(f"/suscripcion/estado/{tok_ajeno}")
        assert r_est_ajena.status_code == 200
        assert "Ajeno 475" not in r_est_ajena.text

        # /suscripcion muestra org.code, botón Operar este conjunto solo para c2 (activo, no actual), no para c3 (pendiente)
        r_susc = client.get("/suscripcion")
        assert r_susc.status_code == 200
        assert org_code in r_susc.text
        assert 'name="conjunto_id_esperado"' in r_susc.text
        assert f'value="{c2_id}"' in r_susc.text
        assert f'value="{c3_id}"' not in r_susc.text
        assert "No se crea una cuenta de administración duplicada" in r_susc.text

        # Multi-pestaña: enviar conjunto_id_esperado distinto al activo (c1) bloquea mutaciones en /suscripcion
        for ruta, payload in (
            ("/suscripcion/pagar", {"conjunto_id_esperado": str(c2_id)}),
            ("/suscripcion/cancelar", {"conjunto_id_esperado": str(c2_id)}),
            ("/suscripcion/manual", {"conjunto_id_esperado": str(c2_id)}),
            (
                "/suscripcion/organizacion/conjuntos",
                {
                    "cantidad": "1",
                    "conjunto": "Nuevo Bloqueado",
                    "codigo": "nuevo-bloq-475",
                    "pais": "CO",
                    "accion": "manual",
                    "conjunto_id_esperado": str(c2_id),
                },
            ),
        ):
            r_conf = client.post(ruta, data=payload, headers=ORIGIN, follow_redirects=False)
            assert r_conf.status_code == 303
            assert r_conf.headers["location"] == "/suscripcion?error=conjunto_cambiado"

        # Comprar conjunto adicional como org_admin NO crea admin local duplicado (N1)
        r_add = client.post(
            "/suscripcion/organizacion/conjuntos",
            data={
                "cantidad": "1",
                "conjunto": "Edificio Este 475",
                "codigo": "este-475",
                "pais": "CO",
                "accion": "manual",
                "conjunto_id_esperado": str(c1_id),
            },
            headers=ORIGIN,
            follow_redirects=False,
        )
        assert r_add.status_code == 303
        with SessionLocal() as db:
            nuevo = db.query(Conjunto).filter(Conjunto.code == "este-475").first()
            assert nuevo is not None
            assert nuevo.active is False
            admins_locales = (
                db.query(User)
                .filter(User.conjunto_id == nuevo.id, User.role == ROLE_ADMIN)
                .all()
            )
            assert admins_locales == []
            susc_nueva = (
                db.query(Suscripcion).filter(Suscripcion.conjunto_id == nuevo.id).first()
            )
            assert susc_nueva is not None
            assert susc_nueva.admin_id is None
            assert susc_nueva.payer_email == "elena475@example.com"
    finally:
        _limpiar_orgs(org_ids)


def test_colisiones_codigo_organizacion_y_csv_fallback_org_admin():
    org_ids: list[int] = []
    with SessionLocal() as db:
        org = Organization(name="Org Solo OA 475")
        db.add(org)
        db.flush()
        org.code = generar_codigo_organizacion_unico(db, org.name, org.id)
        org_ids.append(org.id)
        oa = User(
            username="oa_csv_475",
            password_hash=hash_password("ClaveSegura475!"),
            nombres="Diego",
            apellidos="Vega",
            role=ROLE_ORG_ADMIN,
            conjunto_id=None,
            organization_id=org.id,
            email="diego.org475@example.com",
            active=True,
        )
        db.add(oa)
        db.commit()
        org_id = org.id
        org_code = org.code

    try:
        # N2: _validar_nombre_codigo_conjunto rechaza un código que coincide con Organization.code
        with SessionLocal() as db:
            with pytest.raises(suscripciones.SuscripcionInvalida) as exc:
                suscripciones._validar_nombre_codigo_conjunto(
                    db,
                    organization_id=org_id,
                    conjunto="Conjunto Colision",
                    codigo=org_code,
                    codigos_vistos=set(),
                    nombres_vistos=set(),
                    pais_normalizado="CO",
                )
            assert exc.value.clave == "suscripcion.error.codigo_duplicado"

            # N3: CSV preview sin email_pago usa correo de org_admin cuando no hay admin local
            # y N2: rechaza fila cuyo código choca con Organization.code
            csv_texto = (
                "conjunto,codigo,pais,precio,email_pago\n"
                f"Conjunto Ok CSV,ok-csv-475,CO,50000,\n"
                f"Conjunto Choque Org,{org_code},CO,50000,\n"
            ).encode("utf-8")
            prev = suscripciones_csv.previsualizar_suscripciones_csv(
                csv_texto,
                oa,
                db,
                org_id,
                convertir_exentos=False,
            )
            assert prev["resumen"]["crear"] == 1
            assert prev["resumen"]["errores"] == 1
            fila_ok = prev["filas"][0]
            fila_err = prev["filas"][1]
            assert fila_ok["estado"] == "crear"
            assert fila_ok["email_pago"] == "diego.org475@example.com"
            assert fila_err["estado"] == "error"

        # M1: crear_suscripciones_pendientes genera Organization.code inmediatamente
        with SessionLocal() as db:
            creadas = suscripciones.crear_suscripciones_pendientes(
                db,
                organizacion="Org Inmediata 475",
                conjuntos=[("Torre Inmediata 475", "torre-inm-475")],
                pais="CO",
                nombres="Sara",
                apellidos="Mora",
                username="sara_inm_475",
                email="sara.inm475@example.com",
                password="ClaveSegura475!",
                permitir_prueba=False,
            )
            org_creada = db.get(Organization, creadas[0].conjunto.organization_id)
            assert org_creada is not None
            org_ids.append(org_creada.id)
            assert org_creada.code and org_creada.code.startswith("org-")
    finally:
        _limpiar_orgs(org_ids)


def test_purga_prueba_vencida_limpia_org_admin_y_conserva_si_hay_otro_conjunto():
    ahora = utcnow()
    org_ids: list[int] = []
    with SessionLocal() as db:
        # Caso 1: organización con 1 solo conjunto en prueba vencida + org_admin con dependencias -> purga completa
        org1 = Organization(name="Org Purga Total 475")
        org2 = Organization(name="Org Purga Parcial 475")
        db.add_all([org1, org2])
        db.flush()
        org1.code = generar_codigo_organizacion_unico(db, org1.name, org1.id)
        org2.code = generar_codigo_organizacion_unico(db, org2.name, org2.id)
        org_ids.extend([org1.id, org2.id])

        c1 = Conjunto(organization_id=org1.id, name="Prueba Total 475", code="ptot-475", active=True)
        c2_trial = Conjunto(organization_id=org2.id, name="Prueba Parcial 475", code="pparc-475", active=True)
        c2_paid = Conjunto(organization_id=org2.id, name="Pagado Vivo 475", code="pvivo-475", active=True)
        db.add_all([c1, c2_trial, c2_paid])
        db.flush()

        oa1 = User(
            username="oa_purga_tot_475",
            password_hash=hash_password("ClaveSegura475!"),
            nombres="Uno",
            apellidos="Purga",
            role=ROLE_ORG_ADMIN,
            conjunto_id=None,
            organization_id=org1.id,
            email="oa1.475@example.com",
            active=True,
        )
        oa2 = User(
            username="oa_purga_parc_475",
            password_hash=hash_password("ClaveSegura475!"),
            nombres="Dos",
            apellidos="Purga",
            role=ROLE_ORG_ADMIN,
            conjunto_id=None,
            organization_id=org2.id,
            email="oa2.475@example.com",
            active=True,
        )
        db.add_all([oa1, oa2])
        db.flush()

        db.add(
            Invitation(
                user_id=oa1.id,
                token_hash="hash-inv-oa1-475",
                expires_at=ahora + timedelta(hours=24),
            )
        )
        db.add(
            Feedback(
                uuid="fb-oa1-475",
                conjunto_id=None,
                user_id=oa1.id,
                username=oa1.username,
                role=ROLE_ORG_ADMIN,
                kind="error",
                title="Prueba feedback",
                description="Descripción de feedback de prueba 475.",
            )
        )
        s1 = Suscripcion(
            conjunto_id=c1.id,
            admin_id=oa1.id,
            estado="pendiente",
            precio_cop=50000,
            moneda="COP",
            payer_email="oa1.475@example.com",
            checkout_token="tok-ptot-475",
        )
        s2_trial = Suscripcion(
            conjunto_id=c2_trial.id,
            admin_id=oa2.id,
            estado="pendiente",
            precio_cop=50000,
            moneda="COP",
            payer_email="oa2.475@example.com",
            checkout_token="tok-pparc-475",
        )
        s2_paid = Suscripcion(
            conjunto_id=c2_paid.id,
            admin_id=None,
            estado="activa",
            precio_cop=50000,
            moneda="COP",
            periodo_fin=ahora + timedelta(days=20),
            payer_email="oa2.475@example.com",
            checkout_token="tok-pvivo-475",
        )
        db.add_all([s1, s2_trial, s2_paid])
        db.flush()
        db.add_all(
            [
                PruebaSuscripcion(
                    suscripcion_id=s1.id,
                    inicio_en=ahora - timedelta(days=31),
                    fin_en=ahora - timedelta(days=1),
                    limite_usuarios=25,
                ),
                PruebaSuscripcion(
                    suscripcion_id=s2_trial.id,
                    inicio_en=ahora - timedelta(days=31),
                    fin_en=ahora - timedelta(days=1),
                    limite_usuarios=25,
                ),
            ]
        )
        db.commit()
        org1_id, org2_id = org1.id, org2.id
        oa1_id, oa2_id = oa1.id, oa2.id

    try:
        with SessionLocal() as db:
            pruebas_gratuitas.purgar_pruebas_vencidas(db, ahora=ahora)

        with SessionLocal() as db:
            # Org 1 y su org_admin eliminados por completo
            assert db.get(Organization, org1_id) is None
            assert db.get(User, oa1_id) is None
            assert db.query(Invitation).filter(Invitation.user_id == oa1_id).first() is None
            assert db.query(Feedback).filter(Feedback.uuid == "fb-oa1-475").first() is None

            # Org 2 y su org_admin sobreviven porque c2_paid sigue vivo
            assert db.get(Organization, org2_id) is not None
            assert db.get(User, oa2_id) is not None
    finally:
        _limpiar_orgs(org_ids)


def test_retencion_6_meses_conserva_y_luego_purga_org_admin_al_vencer_todos():
    ahora = utcnow()
    hace_7_meses = ahora - timedelta(days=220)
    org_ids: list[int] = []
    with SessionLocal() as db:
        org = Organization(name="Org Retencion 475")
        db.add(org)
        db.flush()
        org.code = generar_codigo_organizacion_unico(db, org.name, org.id)
        org_ids.append(org.id)

        c1 = Conjunto(organization_id=org.id, name="Ret Uno 475", code="ret-u-475", active=True)
        c2 = Conjunto(organization_id=org.id, name="Ret Dos 475", code="ret-d-475", active=True)
        db.add_all([c1, c2])
        db.flush()

        oa = User(
            username="oa_ret_475",
            password_hash=hash_password("ClaveSegura475!"),
            nombres="Mario",
            apellidos="Retencion",
            role=ROLE_ORG_ADMIN,
            conjunto_id=None,
            organization_id=org.id,
            email="mario.ret475@example.com",
            active=True,
        )
        db.add(oa)
        db.flush()

        s1 = Suscripcion(
            conjunto_id=c1.id,
            admin_id=oa.id,
            estado="activa",
            precio_cop=50000,
            moneda="COP",
            periodo_fin=hace_7_meses,
            gracia_hasta=hace_7_meses + timedelta(days=5),
            checkout_token="tok-ret1-475",
        )
        s2 = Suscripcion(
            conjunto_id=c2.id,
            admin_id=oa.id,
            estado="activa",
            precio_cop=50000,
            moneda="COP",
            periodo_fin=ahora + timedelta(days=20),
            checkout_token="tok-ret2-475",
        )
        db.add_all([s1, s2])
        db.commit()
        org_id, oa_id, s2_id = org.id, oa.id, s2.id

    try:
        # Paso 1: solo c1 lleva >6 meses vencido; c2 sigue activo -> org_admin DEBE conservarse
        with SessionLocal() as db:
            retencion_suscripciones.purgar_conjuntos_vencidos(db, ahora=ahora)
        with SessionLocal() as db:
            assert db.get(User, oa_id) is not None

        # Paso 2: ahora c2 también supera los 6 meses vencido -> se purga c2 y luego org_admin
        with SessionLocal() as db:
            s2_db = db.get(Suscripcion, s2_id)
            assert s2_db is not None
            s2_db.periodo_fin = hace_7_meses
            s2_db.gracia_hasta = hace_7_meses + timedelta(days=5)
            db.commit()
            retencion_suscripciones.purgar_conjuntos_vencidos(db, ahora=ahora)

        with SessionLocal() as db:
            assert db.get(Organization, org_id) is not None
            assert db.get(User, oa_id) is None
            s2_final = db.get(Suscripcion, s2_id)
            assert s2_final is not None and s2_final.admin_id is None
    finally:
        _limpiar_orgs(org_ids)
