"""Pruebas SSR y de accesibilidad UX/UI de escalabilidad (#466 PR 3/3)."""

from __future__ import annotations

import html as html_lib
from uuid import uuid4

from fastapi.testclient import TestClient

from app.auth import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import (
    ROLE_ADMIN,
    ROLE_SUPERADMIN,
    Conjunto,
    Organization,
    Suscripcion,
    User,
)
from conftest import login


def test_plataforma_renderiza_paginadores_busquedas_y_combobox_has_more():
    sufijo = uuid4().hex[:6]
    username = f"superux{sufijo}"
    org_ids = []
    with SessionLocal() as db:
        super_u = User(
            username=username,
            password_hash=hash_password("claveSuper1"),
            nombres="Super",
            apellidos="UX",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add(super_u)
        for i in range(3):
            org = Organization(name=f"Org UX {i} {sufijo}")
            db.add(org)
            db.flush()
            org_ids.append(org.id)
        db.commit()
        super_id = super_u.id

    try:
        with TestClient(app) as client:
            login(client, username, "claveSuper1", conjunto="plataforma")
            r = client.get("/plataforma")
            assert r.status_code == 200
            texto = html_lib.unescape(r.text)
            assert 'id="pagos-manuales-filtros-form"' in texto
            assert 'id="suscripciones-filtros-form"' in texto
            assert 'id="suscripciones-tabla"' in texto
            assert 'data-combobox-mas' in texto
            assert 'id="suscripciones-csv-vista-filtros"' in texto
            assert 'id="suscripciones-csv-vista-paginador"' in texto
            assert 'id="suscripciones-csv-resultado-paginador"' in texto
            assert 'id="dialogo-enlaces-organizacion-filtros"' in texto
            assert 'id="dialogo-enlaces-organizacion-paginador"' in texto
            assert "Usuario, nombre o apellido exacto; rol o conjunto" in texto

            # Verifica que filtros y páginas > 1 abren los <details> y preservan el texto buscado.
            r_pag = client.get(
                "/plataforma?susc_q=demo466&sol_q=pend466&hist_pagos_pagina=2&hist_sol_pagina=2"
            )
            assert r_pag.status_code == 200
            assert 'value="demo466"' in r_pag.text
            assert 'value="pend466"' in r_pag.text
            assert 'id="suscripciones-config" open' in r_pag.text
            assert (
                'id="pagos-manuales-historial-pagos" class="pagos-manuales-historial" open'
                in r_pag.text
            )
            assert (
                'id="pagos-manuales-historial-solicitudes" class="pagos-manuales-historial" open'
                in r_pag.text
            )

            # Vista detalle de organización colapsa editar conjunto y crear admin.
            r_org = client.get(f"/plataforma/organizaciones/{org_ids[0]}")
            assert r_org.status_code == 200
            assert "Org UX 0" in r_org.text
    finally:
        with SessionLocal() as db:
            db.query(Organization).filter(Organization.id.in_(org_ids)).delete(
                synchronize_session=False
            )
            db.query(User).filter(User.id == super_id).delete(
                synchronize_session=False
            )
            db.commit()


def test_plataforma_organizacion_colapsa_formularios_en_details():
    sufijo = uuid4().hex[:6]
    super_user = f"superorg{sufijo}"
    with SessionLocal() as db:
        u = User(
            username=super_user,
            password_hash=hash_password("claveSuper1"),
            nombres="Super",
            apellidos="Org",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add(u)
        org = Organization(name=f"Org Detalle {sufijo}")
        db.add(org)
        db.flush()
        conj = Conjunto(
            organization_id=org.id,
            name=f"Conj Detalle {sufijo}",
            code=f"cdet{sufijo}",
            pais="CO",
            active=True,
        )
        db.add(conj)
        db.commit()
        uid, org_id, conj_id = u.id, org.id, conj.id

    try:
        with TestClient(app) as client:
            login(client, super_user, "claveSuper1", conjunto="plataforma")
            r = client.get(f"/plataforma/organizaciones/{org_id}")
            assert r.status_code == 200
            texto = html_lib.unescape(r.text)
            assert '<details class="conjunto-detalle-form">' in texto
            assert "<summary>Editar conjunto</summary>" in texto
            assert "<summary>Crear administrador</summary>" in texto
    finally:
        with SessionLocal() as db:
            db.query(Conjunto).filter(Conjunto.id == conj_id).delete()
            db.query(Organization).filter(Organization.id == org_id).delete()
            db.query(User).filter(User.id == uid).delete()
            db.commit()


def test_suscribirse_y_suscripcion_usan_input_number_y_filtros_organizacion():
    sufijo = uuid4().hex[:6]
    admin_user = f"adminorgux{sufijo}"
    conj_ids = []
    susc_ids = []
    with SessionLocal() as db:
        org = Organization(name=f"Org Plan UX {sufijo}")
        db.add(org)
        db.flush()
        nombres_torre = ("Alfa", "Beta", "Gamma")
        for i, etiqueta in enumerate(nombres_torre):
            conj = Conjunto(
                organization_id=org.id,
                name=f"Torre {etiqueta} {sufijo}",
                code=f"tux{sufijo}{i}",
                pais="CO",
                active=True,
            )
            db.add(conj)
            db.flush()
            conj_ids.append(conj.id)
            susc = Suscripcion(
                conjunto_id=conj.id,
                estado="pendiente",
                proveedor="manual",
                precio_cop=50000,
                moneda="COP",
                checkout_token=f"tok-ux-{sufijo}-{i}",
            )
            db.add(susc)
            db.flush()
            susc_ids.append(susc.id)
        admin = User(
            username=admin_user,
            password_hash=hash_password("claveAdmin1"),
            nombres="Admin",
            apellidos="UX",
            role=ROLE_ADMIN,
            conjunto_id=conj_ids[0],
            active=True,
        )
        db.add(admin)
        db.commit()
        org_id, admin_id = org.id, admin.id

    try:
        with TestClient(app) as client:
            r_pub = client.get("/suscribirse")
            assert r_pub.status_code == 200
            assert 'type="number" name="cantidad"' in r_pub.text
            assert 'data-cantidad-aviso' in r_pub.text
            assert "<select name=\"cantidad\"" not in r_pub.text

            login(client, admin_user, "claveAdmin1", conjunto=f"tux{sufijo}0")
            r_sub = client.get("/suscripcion")
            assert r_sub.status_code == 200
            texto = html_lib.unescape(r_sub.text)
            assert 'type="number" name="cantidad"' in texto
            assert 'id="suscripcion-org-filtros"' in texto
            assert f"Torre Beta {sufijo}" in texto

            # Filtro por texto acota la lista sin ocultar el bloque.
            r_filt = client.get(f"/suscripcion?q_org=Gamma+{sufijo}")
            assert r_filt.status_code == 200
            assert f"Torre Gamma {sufijo}" in r_filt.text
            assert f"Torre Beta {sufijo}" not in r_filt.text
    finally:
        with SessionLocal() as db:
            db.query(User).filter(User.id == admin_id).delete()
            db.query(Suscripcion).filter(Suscripcion.id.in_(susc_ids)).delete(
                synchronize_session=False
            )
            db.query(Conjunto).filter(Conjunto.id.in_(conj_ids)).delete(
                synchronize_session=False
            )
            db.query(Organization).filter(Organization.id == org_id).delete()
            db.commit()
