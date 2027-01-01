"""Pruebas integrales y de seguridad de PR 3/3 (#467): rol `org_admin` multi-conjunto."""

from __future__ import annotations

import re
import time
from datetime import timedelta

import pytest

from app import auth, pii, totp
from app.auth import hash_password
from app.database import SessionLocal
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_ADMIN,
    ROLE_ORG_ADMIN,
    ROLE_SUPERADMIN,
    Conjunto,
    EditLog,
    Invitation,
    Organization,
    Suscripcion,
    User,
    generar_codigo_organizacion,
)
from app.utils import utcnow

ORIGIN = {"Origin": "http://testserver"}


def _limpiar_entidades(org_ids: list[int], user_ids: list[int]) -> None:
    with SessionLocal() as db:
        conj_ids = [
            f[0]
            for f in db.query(Conjunto.id)
            .filter(Conjunto.organization_id.in_(org_ids))
            .all()
        ]
        u_ids = list(user_ids)
        if conj_ids:
            u_ids.extend(
                f[0]
                for f in db.query(User.id)
                .filter(User.conjunto_id.in_(conj_ids))
                .all()
            )
            db.query(EditLog).filter(EditLog.conjunto_id.in_(conj_ids)).delete(
                synchronize_session=False
            )
            db.query(Suscripcion).filter(Suscripcion.conjunto_id.in_(conj_ids)).delete(
                synchronize_session=False
            )
        u_ids.extend(
            f[0]
            for f in db.query(User.id)
            .filter(User.organization_id.in_(org_ids))
            .all()
        )
        if u_ids:
            db.query(Invitation).filter(Invitation.user_id.in_(u_ids)).delete(
                synchronize_session=False
            )
            db.query(User).filter(User.id.in_(u_ids)).delete(synchronize_session=False)
        if conj_ids:
            db.query(Conjunto).filter(Conjunto.id.in_(conj_ids)).delete(
                synchronize_session=False
            )
        db.query(Organization).filter(Organization.id.in_(org_ids)).delete(
            synchronize_session=False
        )
        db.commit()


def test_flujo_completo_org_admin_invitacion_2fa_y_aislamiento(client, monkeypatch):
    monkeypatch.setenv("VIE_ENFORCE_ADMIN_2FA", "1")
    with SessionLocal() as db:
        org_a = Organization(name="Org Alfa Multi 467")
        org_b = Organization(name="Org Beta Ajena 467")
        db.add_all([org_a, org_b])
        db.flush()
        org_a.code = generar_codigo_organizacion(org_a.name, org_a.id)
        org_b.code = generar_codigo_organizacion(org_b.name, org_b.id)

        c_a1 = Conjunto(
            organization_id=org_a.id,
            name="Torre Alfa Uno",
            code="alfa-uno-467",
            active=True,
        )
        c_a2 = Conjunto(
            organization_id=org_a.id,
            name="Torre Alfa Dos",
            code="alfa-dos-467",
            active=True,
        )
        c_b1 = Conjunto(
            organization_id=org_b.id,
            name="Torre Beta Ajena",
            code="beta-uno-467",
            active=True,
        )
        db.add_all([c_a1, c_a2, c_b1])
        db.flush()

        # Superadmin con 2FA ya configurado para crear org_admin.
        sec_super = totp.generar_secreto()
        super_u = User(
            conjunto_id=None,
            username="super_org467",
            password_hash=hash_password("Super467!Pass"),
            nombres="Super",
            apellidos="Admin",
            role=ROLE_SUPERADMIN,
            active=True,
            totp_secret=sec_super,
            totp_enabled=True,
        )
        # Admin local en c_a1 con el MISMO username que tendrá el org_admin (sin colisión!).
        admin_local = User(
            conjunto_id=c_a1.id,
            username="gerencia_467",
            password_hash=hash_password("Local467!Pass"),
            nombres="Local",
            apellidos="Admin",
            role=ROLE_ADMIN,
            active=True,
        )
        db.add_all([super_u, admin_local])
        db.commit()
        org_a_id, org_b_id = org_a.id, org_b.id
        org_a_code = org_a.code
        c_a1_id, c_a2_id, c_b1_id = c_a1.id, c_a2.id, c_b1.id
        super_id = super_u.id

    try:
        # 1. Superadmin inicia sesión con 2FA y crea un org_admin para Org A.
        r_l = client.post(
            "/login",
            data={
                "conjunto": CODIGO_PLATAFORMA,
                "username": "super_org467",
                "password": "Super467!Pass",
            },
            headers=ORIGIN,
            follow_redirects=False,
        )
        assert r_l.status_code == 303 and r_l.headers["location"] == "/login/2fa"
        r_2fa = client.post(
            "/login/2fa",
            data={"code": totp._codigo(sec_super, int(time.time() // totp.PASO))},
            headers=ORIGIN,
            follow_redirects=False,
        )
        assert r_2fa.status_code == 303

        r_crear = client.post(
            f"/api/plataforma/organizaciones/{org_a_id}/org-admins",
            json={
                "nombres": "Ana",
                "apellidos": "Gerencia",
                "username": "gerencia_467",
                "email": "ana.gerencia@ejemplo.test",
            },
            headers=ORIGIN,
        )
        assert r_crear.status_code == 200
        datos_inv = r_crear.json()
        inv_url = datos_inv["invitacion_url"]
        assert inv_url.startswith("/invitacion/")
        org_admin_id = datos_inv["org_admin"]["id"]

        # Verificar que /plataforma/organizaciones/{id} muestra el código y el org_admin.
        r_org_page = client.get(f"/plataforma/organizaciones/{org_a_id}")
        assert r_org_page.status_code == 200
        assert org_a_code in r_org_page.text
        assert "gerencia_467" in r_org_page.text

        # 2. El org_admin acepta su invitación (con CSRF requerido).
        client.get("/logout", follow_redirects=False)
        r_inv_get = client.get(inv_url)
        assert r_inv_get.status_code == 200
        assert org_a_code in r_inv_get.text

        r_inv_cross_origin = client.post(
            inv_url,
            data={"clave": "OrgAdmin467!Pass", "repetir": "OrgAdmin467!Pass"},
            headers={"Origin": "https://atacante.ejemplo"},
            follow_redirects=False,
        )
        assert r_inv_cross_origin.status_code == 403

        r_inv_post = client.post(
            inv_url,
            data={"clave": "OrgAdmin467!Pass", "repetir": "OrgAdmin467!Pass"},
            headers=ORIGIN,
            follow_redirects=False,
        )
        assert r_inv_post.status_code == 303
        assert org_a_code in r_inv_post.headers["location"]

        # 3. Login con org.code exige 2FA setup y etiqueta TOTP NO es @plataforma.
        r_login_oa = client.post(
            "/login",
            data={
                "conjunto": org_a_code,
                "username": "gerencia_467",
                "password": "OrgAdmin467!Pass",
            },
            headers=ORIGIN,
            follow_redirects=False,
        )
        assert r_login_oa.status_code == 303
        assert r_login_oa.headers["location"] == "/login/2fa-setup"

        r_setup_get = client.get("/login/2fa-setup")
        assert r_setup_get.status_code == 200
        with SessionLocal() as db:
            oa = db.get(User, org_admin_id)
            assert oa.conjunto_id is None
            assert oa.organization_id == org_a_id
            etiqueta = auth.etiqueta_totp(oa)
            assert etiqueta == f"gerencia_467@{org_a_code}"
            assert CODIGO_PLATAFORMA not in etiqueta
            secreto_oa = oa.totp_secret

        r_setup_post = client.post(
            "/login/2fa-setup",
            data={"code": totp._codigo(secreto_oa, int(time.time() // totp.PASO))},
            headers=ORIGIN,
            follow_redirects=False,
        )
        assert r_setup_post.status_code == 200

        # 4. No puede desactivar su propio 2FA obligatorio.
        r_dis = client.post(
            "/api/me/2fa/disable",
            json={"actual": "OrgAdmin467!Pass"},
            headers=ORIGIN,
        )
        assert r_dis.status_code == 400

        # 5. No puede acceder a /plataforma ni /api/plataforma/secuencias (403).
        assert client.get("/plataforma", follow_redirects=False).status_code == 403
        assert client.get("/api/plataforma/secuencias").status_code == 403

        # 6. Opera /admin en c_a1 (primer conjunto activo), cambia a c_a2 y preserva sesión única.
        r_admin1 = client.get("/admin")
        assert r_admin1.status_code == 200
        assert "Torre Alfa Uno" in r_admin1.text

        # CSRF obligatorio en POST /org/cambiar-conjunto.
        r_csrf = client.post(
            "/org/cambiar-conjunto",
            data={"conjunto_id": str(c_a2_id)},
            follow_redirects=False,
        )
        assert r_csrf.status_code == 403

        # IDOR horizontal: intentar cambiar a un conjunto de Org B responde 404.
        r_idor = client.post(
            "/org/cambiar-conjunto",
            data={"conjunto_id": str(c_b1_id)},
            headers={**ORIGIN, "Accept": "application/json"},
        )
        assert r_idor.status_code == 404

        # Cambio legítimo a c_a2 (JSON) y luego /admin refleja Torre Alfa Dos sin perder sesión.
        r_sw = client.post(
            "/org/cambiar-conjunto",
            data={"conjunto_id": str(c_a2_id), "siguiente": "/admin"},
            headers={**ORIGIN, "Accept": "application/json"},
        )
        assert r_sw.status_code == 200
        assert r_sw.json()["conjunto"]["id"] == c_a2_id

        r_admin2 = client.get("/admin")
        assert r_admin2.status_code == 200
        assert "Torre Alfa Dos" in r_admin2.text

        # 7. Protección multi-pestaña: enviar mutación con X-Vie-Conjunto-Id viejo (c_a1) devuelve 409!
        r_409 = client.post(
            "/api/users",
            json={
                "username": "guarda_staletab",
                "nombres": "Guarda",
                "apellidos": "Tab",
                "role": "guarda",
                "password": "Guarda467!Pass",
            },
            headers={**ORIGIN, "X-Vie-Conjunto-Id": str(c_a1_id)},
        )
        assert r_409.status_code == 409
        assert r_409.headers.get("X-Vie-Error") == "conjunto_cambiado"

        # Con el conjunto activo correcto (c_a2) crea el usuario en c_a2 y lo edita para registrar EditLog en c_a2.
        r_ok_u = client.post(
            "/api/users",
            json={
                "username": "guarda_ok_a2",
                "nombres": "Guarda",
                "apellidos": "Dos",
                "role": "guarda",
                "email": "guarda.a2@ejemplo.test",
            },
            headers={**ORIGIN, "X-Vie-Conjunto-Id": str(c_a2_id)},
        )
        assert r_ok_u.status_code == 200

        # Verificar que NUNCA se mutó users.conjunto_id en la BD (sigue NULL), editar usuario y validar EditLog en c_a2!
        with SessionLocal() as db:
            oa_post = db.get(User, org_admin_id)
            assert oa_post.conjunto_id is None
            assert oa_post.organization_id == org_a_id
            g_creado = (
                db.query(User)
                .filter(
                    User.conjunto_id == c_a2_id,
                    User.username_hash == pii.hmac_campo("username", "guarda_ok_a2"),
                )
                .first()
            )
            assert g_creado is not None
            g_id = g_creado.id

        r_patch_u = client.patch(
            f"/api/users/{g_id}/editar",
            json={"nombres": "Guarda Editado", "apellidos": "Dos"},
            headers={**ORIGIN, "X-Vie-Conjunto-Id": str(c_a2_id)},
        )
        assert r_patch_u.status_code == 200
        with SessionLocal() as db:
            logs_a2 = db.query(EditLog).filter(EditLog.conjunto_id == c_a2_id).count()
            assert logs_a2 >= 1

        # 8. Búsqueda remota /api/org/conjuntos/buscar nunca filtra conjuntos de Org B.
        r_bus = client.get("/api/org/conjuntos/buscar", params={"q": "Torre"})
        assert r_bus.status_code == 200
        ids_encontrados = {it["id"] for it in r_bus.json()["items"]}
        assert {c_a1_id, c_a2_id}.issubset(ids_encontrados)
        assert c_b1_id not in ids_encontrados
    finally:
        _limpiar_entidades([org_a_id, org_b_id], [super_id])


def test_org_admin_estados_limite_vencida_desactivado_y_cero_conjuntos(client, monkeypatch):
    monkeypatch.setenv("VIE_ENFORCE_ADMIN_2FA", "0")
    with SessionLocal() as db:
        org = Organization(name="Org Limites 467")
        db.add(org)
        db.flush()
        org.code = generar_codigo_organizacion(org.name, org.id)
        c1 = Conjunto(
            organization_id=org.id,
            name="Conj Vencido Uno",
            code="lim-uno-467",
            active=True,
        )
        c2 = Conjunto(
            organization_id=org.id,
            name="Conj Vigente Dos",
            code="lim-dos-467",
            active=True,
        )
        db.add_all([c1, c2])
        db.flush()
        # Suscripción vencida en c1 (fuera de gracia).
        db.add(
            Suscripcion(
                conjunto_id=c1.id,
                estado="activa",
                checkout_token="tok-lim-467",
                periodo_fin=utcnow() - timedelta(days=30),
                gracia_hasta=utcnow() - timedelta(days=20),
                precio_cop=50000,
            )
        )
        oa = User(
            conjunto_id=None,
            organization_id=org.id,
            username="oa_limites_467",
            password_hash=hash_password("Limites467!Pass"),
            nombres="Laura",
            apellidos="Limites",
            role=ROLE_ORG_ADMIN,
            active=True,
        )
        db.add(oa)
        db.commit()
        org_id, org_code, c1_id, c2_id = org.id, org.code, c1.id, c2.id

    try:
        r_login = client.post(
            "/login",
            data={
                "conjunto": org_code,
                "username": "oa_limites_467",
                "password": "Limites467!Pass",
            },
            headers=ORIGIN,
            follow_redirects=False,
        )
        assert r_login.status_code == 303

        # 1. En c1 (suscripción vencida), /admin redirige a /suscripcion (no queda atrapado).
        r_adm_venc = client.get("/admin", follow_redirects=False)
        assert r_adm_venc.status_code == 303 and r_adm_venc.headers["location"] == "/suscripcion"
        # Pero /api/org/conjuntos/buscar y /org/cambiar-conjunto siguen disponibles (permitir_vencida=True)!
        r_bus = client.get("/api/org/conjuntos/buscar")
        assert r_bus.status_code == 200
        r_sw = client.post(
            "/org/cambiar-conjunto",
            data={"conjunto_id": str(c2_id), "siguiente": "/admin"},
            headers={**ORIGIN, "Accept": "application/json"},
        )
        assert r_sw.status_code == 200
        assert client.get("/admin").status_code == 200

        # 2. Si se desactiva c2 en caliente, se reasigna a c1 y muestra aviso de reasignación.
        with SessionLocal() as db:
            db.get(Conjunto, c2_id).active = False
            db.commit()
        r_susc = client.get("/suscripcion")
        assert r_susc.status_code == 200
        assert "Conj Vencido Uno" in r_susc.text

        # 3. Si se desactivan TODOS los conjuntos (0 activos), /admin va a /org/sin-conjuntos
        #    y /cuenta + /soporte siguen accesibles, mientras API operativa responde 403.
        with SessionLocal() as db:
            db.get(Conjunto, c1_id).active = False
            db.commit()
        r_zero = client.get("/admin", follow_redirects=False)
        assert r_zero.status_code == 303
        assert r_zero.headers["location"] == "/org/sin-conjuntos"
        assert client.get("/org/sin-conjuntos").status_code == 200
        assert client.get("/cuenta").status_code == 200
        assert client.get("/soporte").status_code == 200
        assert client.get("/api/residentes").status_code == 403
    finally:
        _limpiar_entidades([org_id], [])


def test_org_admin_combobox_remoto_has_more_con_23_conjuntos(client, monkeypatch):
    monkeypatch.setenv("VIE_ENFORCE_ADMIN_2FA", "0")
    with SessionLocal() as db:
        org = Organization(name="Org Escala 23 Conjuntos")
        db.add(org)
        db.flush()
        org.code = generar_codigo_organizacion(org.name, org.id)
        for idx in range(23):
            db.add(
                Conjunto(
                    organization_id=org.id,
                    name=f"Conjunto Escala {idx:02d}",
                    code=f"esc-org467-{idx:02d}",
                    active=True,
                )
            )
        oa = User(
            conjunto_id=None,
            organization_id=org.id,
            username="oa_escala_23",
            password_hash=hash_password("Escala23!Pass"),
            nombres="Carlos",
            apellidos="Escala",
            role=ROLE_ORG_ADMIN,
            active=True,
        )
        db.add(oa)
        db.commit()
        org_id, org_code = org.id, org.code

    try:
        r_login = client.post(
            "/login",
            data={
                "conjunto": org_code,
                "username": "oa_escala_23",
                "password": "Escala23!Pass",
            },
            headers=ORIGIN,
            follow_redirects=False,
        )
        assert r_login.status_code == 303
        r_all = client.get("/api/org/conjuntos/buscar")
        assert r_all.status_code == 200
        datos = r_all.json()
        assert len(datos["items"]) == 20
        assert datos["has_more"] is True

        r_one = client.get("/api/org/conjuntos/buscar", params={"q": "esc-org467-22"})
        assert r_one.status_code == 200
        assert len(r_one.json()["items"]) == 1
        assert r_one.json()["has_more"] is False
    finally:
        _limpiar_entidades([org_id], [])
