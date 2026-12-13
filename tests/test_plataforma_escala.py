"""Render de /plataforma con muchas organizaciones y conjuntos.

El filtro vive en el cliente, así que esta prueba valida lo que el servidor
entrega para que ese filtro funcione: todas las filas, los contadores y las
claves de búsqueda ya normalizadas. No crea datos operativos.
"""

import hashlib
import re
from datetime import timedelta
from uuid import uuid4

import pytest
from conftest import login
from fastapi.testclient import TestClient

from app.auth import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    Conjunto,
    Invitation,
    Organization,
    User,
)
from app.utils import utcnow

ORGS = 50
CONJUNTOS_POR_ORG = 2


@pytest.fixture(scope="module")
def escala():
    """50 organizaciones, 100 conjuntos y cinco invitaciones pendientes."""
    sufijo = uuid4().hex[:6]
    with SessionLocal() as db:
        superadmin = User(
            username=f"jefeescala{sufijo}",
            password_hash=hash_password("claveSuper1"),
            nombres="Súper",
            apellidos="Escala",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add(superadmin)
        db.flush()

        orgs = []
        for numero in range(ORGS):
            org = Organization(name=f"Organización Escala {numero:02d} {sufijo}")
            db.add(org)
            orgs.append(org)
        # Una organización sin conjuntos prueba el filtro de pendientes y la
        # normalización de la ß, que el cliente también conserva.
        org_vacia = Organization(name=f"Straße sin conjuntos {sufijo}")
        db.add(org_vacia)
        orgs.append(org_vacia)
        db.flush()

        conjuntos = []
        for numero in range(ORGS * CONJUNTOS_POR_ORG):
            org = orgs[numero // CONJUNTOS_POR_ORG]
            conjunto = Conjunto(
                name=f"Torre {numero:03d} {sufijo}",
                code=f"esc{sufijo}{numero:03d}",
                organization_id=org.id,
            )
            db.add(conjunto)
            conjuntos.append(conjunto)
        db.flush()

        admins = []
        for indice in (0, 20, 40, 60, 80):
            conjunto = conjuntos[indice]
            admin = User(
                username=f"escadmin{indice}{sufijo}",
                password_hash=hash_password("claveAdmin1"),
                nombres="Admin",
                apellidos="Escala",
                role="admin",
                conjunto_id=conjunto.id,
                active=False,
            )
            db.add(admin)
            db.flush()
            db.add(
                Invitation(
                    user_id=admin.id,
                    token_hash=hashlib.sha256(f"token{indice}{sufijo}".encode()).hexdigest(),
                    expires_at=utcnow() + timedelta(days=7),
                )
            )
            admins.append(admin)
        db.commit()

        datos = {
            "usuario": superadmin.username,
            "super_id": superadmin.id,
            "org_ids": [org.id for org in orgs],
            "org_vacia": org_vacia.id,
            "conjunto_ids": [conjunto.id for conjunto in conjuntos],
            "conjunto_codes": [conjunto.code for conjunto in conjuntos],
            "admin_ids": [admin.id for admin in admins],
            "admin_usernames": [admin.username for admin in admins],
        }

    try:
        yield datos
    finally:
        with SessionLocal() as db:
            ids_admin = datos["admin_ids"] + [datos["super_id"]]
            db.query(Invitation).filter(Invitation.user_id.in_(datos["admin_ids"])).delete(
                synchronize_session=False
            )
            db.query(User).filter(User.id.in_(ids_admin)).delete(synchronize_session=False)
            db.query(Conjunto).filter(Conjunto.organization_id.in_(datos["org_ids"])).delete(
                synchronize_session=False
            )
            db.query(Organization).filter(Organization.id.in_(datos["org_ids"])).delete(
                synchronize_session=False
            )
            db.commit()


def _cliente(ctx) -> TestClient:
    client = TestClient(app)
    login(client, ctx["usuario"], password="claveSuper1", conjunto=CODIGO_PLATAFORMA)
    return client


def _etiqueta(html: str, patron: str) -> str:
    encontrada = re.search(patron, html, re.S)
    assert encontrada is not None
    return encontrada.group(0)


def test_render_50_orgs_y_100_conjuntos(escala):
    client = _cliente(escala)
    r = client.get("/plataforma")
    assert r.status_code == 200
    html = r.text

    with SessionLocal() as db:
        total_orgs = db.query(Organization).count()
        total_conjuntos = db.query(Conjunto).count()
        pendientes = sum(
            1
            for invitacion in db.query(Invitation).all()
            if invitacion.used_at is None
            and invitacion.revoked_at is None
            and invitacion.expires_at > utcnow()
            and invitacion.user is not None
            and invitacion.user.role == "admin"
            and invitacion.user.conjunto_id is not None
        )

    assert html.count('<details class="card org"') == total_orgs
    assert html.count('<div class="card conjunto"') == total_conjuntos
    assert f"{total_orgs} organizaciones" in html
    assert f"{total_conjuntos} conjuntos" in html
    etiqueta_pendientes = "invitación pendiente" if pendientes == 1 else "invitaciones pendientes"
    assert f"{pendientes} {etiqueta_pendientes}" in html

    # Controles del filtro y estado vacío, siempre presentes en el render.
    assert 'id="plataforma-busqueda"' in html
    assert 'id="plataforma-solo-pendientes"' in html
    assert 'id="plataforma-contadores"' in html
    assert 'id="plataforma-vacio"' in html

    # Sin recomendación se abre solo la primera: una página totalmente plegada
    # escondía el catálogo, y abrir las 50 reproduce el muro que el issue evita.
    abiertas = re.findall(r'<details class="card org" data-org="\d+"[^>]*\bopen\b', html)
    assert len(abiertas) == 1


def test_resumen_y_claves_de_busqueda_por_fila(escala):
    client = _cliente(escala)
    html = client.get("/plataforma").text

    org_primera = escala["org_ids"][0]
    etiqueta_org = _etiqueta(html, rf'<details[^>]*data-org="{org_primera}"[^>]*>')
    assert 'data-buscar="organizacion escala 00' in etiqueta_org
    assert 'data-pendientes="1"' in etiqueta_org

    resumen = _etiqueta(
        html,
        rf'<details[^>]*data-org="{org_primera}"[^>]*>\s*<summary>(.*?)</summary>',
    )
    assert "2 conjuntos" in resumen
    assert "1 admin" in resumen
    assert "1 invitación pendiente" in resumen

    conjunto_primero = escala["conjunto_ids"][0]
    etiqueta_conjunto = _etiqueta(
        html, rf'<div class="card conjunto" data-conjunto="{conjunto_primero}"[^>]*>'
    )
    assert escala["conjunto_codes"][0] in etiqueta_conjunto
    assert escala["admin_usernames"][0] in etiqueta_conjunto
    assert 'data-pendientes="1"' in etiqueta_conjunto


def test_org_sin_conjuntos_queda_lista_para_el_filtro(escala):
    """Sin conjuntos y sin pendientes, el cliente debe poder ocultarla."""
    client = _cliente(escala)
    html = client.get("/plataforma").text
    org_vacia = escala["org_vacia"]
    etiqueta = _etiqueta(html, rf'<details[^>]*data-org="{org_vacia}"[^>]*>')
    assert 'data-buscar="straße sin conjuntos' in etiqueta
    assert 'data-pendientes="0"' in etiqueta
    assert "strasse" not in etiqueta

    resumen = _etiqueta(
        html,
        rf'<details[^>]*data-org="{org_vacia}"[^>]*>\s*<summary>(.*?)</summary>',
    )
    assert "0 conjuntos" in resumen
    assert "0 admins" in resumen
    assert "0 invitaciones pendientes" in resumen


def test_query_abre_solo_la_organizacion_recomendada(escala):
    client = _cliente(escala)
    org = escala["org_ids"][10]
    html = client.get(f"/plataforma?org={org}").text
    abiertas = re.findall(r'<details class="card org" data-org="\d+"[^>]*\bopen\b', html)
    assert len(abiertas) == 1
    assert f'data-org="{org}"' in abiertas[0]


def test_q_no_filtra_en_servidor(escala):
    """?q= se aplica en el cliente; el servidor sigue entregando todo el catálogo."""
    client = _cliente(escala)
    codigo = escala["conjunto_codes"][37]
    r = client.get(f"/plataforma?q={codigo}")
    assert r.status_code == 200
    assert codigo in r.text
    with SessionLocal() as db:
        total_conjuntos = db.query(Conjunto).count()
    assert r.text.count('<div class="card conjunto"') == total_conjuntos
