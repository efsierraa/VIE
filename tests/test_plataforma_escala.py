"""Paginación, búsqueda SQL, lotes IN y combobox remoto de /plataforma (#460).

Valida el presupuesto acotado del servidor con decenas de organizaciones,
búsqueda sin acentos sobre texto claro, búsqueda exacta de administradores por
`username_hash` (sin descifrado masivo de PII), filtros/orden, APIs de combobox
remoto y troceado de cláusulas IN > 999 en SQLite.
"""

import hashlib
import re
from datetime import timedelta
from uuid import uuid4

import pytest
from conftest import login
from fastapi.testclient import TestClient

from app import plataforma_catalogo
from app.auth import hash_password
from app.database import SessionLocal
from app.limitador import reiniciar as limpiar_limitador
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

ORGS = 60
CONJUNTOS_POR_ORG = 2


@pytest.fixture(scope="module")
def escala():
    """60 organizaciones, 120 conjuntos y cinco invitaciones pendientes."""
    # Evita dígitos "5" en el sufijo para que la búsqueda por token "55"
    # no coincida por azar dentro del sufijo aleatorio de las 60 organizaciones.
    sufijo = uuid4().hex[:6].replace("5", "a")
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
        # normalización de la ß, que se conserva sin casefold.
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
            "sufijo": sufijo,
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


def test_plataforma_pagina_60_orgs_en_servidor_y_elimina_selects_masivos(escala):
    client = _cliente(escala)
    r = client.get("/plataforma")
    assert r.status_code == 200
    html = r.text

    with SessionLocal() as db:
        total_orgs = db.query(Organization).count()
        total_conjuntos = db.query(Conjunto).count()
        pendientes = plataforma_catalogo.totales_globales(db)["pendientes"]

    assert total_orgs >= ORGS + 1
    assert html.count("<tr data-org=") == plataforma_catalogo.ORGS_POR_PAGINA
    assert f"{total_orgs} organizaciones" in html
    assert f"{total_conjuntos} conjuntos" in html
    etiqueta_pendientes = "invitación pendiente" if pendientes == 1 else "invitaciones pendientes"
    assert f"{pendientes} {etiqueta_pendientes}" in html

    # Directorio above the fold (antes de los paneles globales) y saltos rápidos.
    assert html.index('id="catalogo-organizaciones"') < html.index('id="operacion-global-titulo"')
    assert 'class="plataforma-saltos"' in html

    # Presupuesto DOM acotado (< 3,000 elementos HTML) incluso con 60+ organizaciones.
    elementos_html = len(re.findall(r"<[a-zA-Z][a-zA-Z0-9-]*\b", html))
    assert elementos_html < 3000, f"DOM excede presupuesto: {elementos_html}"

    # Sin <select> de todas las organizaciones ni de todos los conjuntos.
    assert '<select name="organization_id"' not in html
    assert '<select name="conjunto_id"' not in html
    assert 'data-combobox-url="/api/plataforma/organizaciones/buscar"' in html
    assert 'data-combobox-url="/api/plataforma/conjuntos/buscar"' in html

    # Paginador SSR funcional sin JS.
    assert 'aria-label="Paginación de organizaciones"' in html
    assert "pagina=2" in html

    # Página 2 y 3 avanzan el corte de forma acotada.
    r2 = client.get("/plataforma?pagina=2")
    assert r2.status_code == 200
    assert r2.text.count("<tr data-org=") == plataforma_catalogo.ORGS_POR_PAGINA
    assert "pagina=1" in r2.text
    assert "pagina=3" in r2.text


def test_busqueda_sql_sin_acentos_codigo_ss_y_admin_exacto(escala):
    client = _cliente(escala)
    sufijo = escala["sufijo"]

    # Búsqueda sin acentos por nombre de organización (fuera de la página 1).
    r_org = client.get(f"/plataforma?q=organizacion+escala+55+{sufijo}")
    assert r_org.status_code == 200
    assert r_org.text.count("<tr data-org=") == 1
    assert f"Organización Escala 55 {sufijo}" in r_org.text

    # Búsqueda por código de conjunto.
    codigo = escala["conjunto_codes"][95]
    r_cod = client.get(f"/plataforma?q={codigo}")
    assert r_cod.status_code == 200
    assert r_cod.text.count("<tr data-org=") == 1

    # Conserva «ß» sin casefold (strasse no coincide).
    r_ss = client.get(f"/plataforma?q=straße+sin+conjuntos+{sufijo}")
    assert r_ss.status_code == 200
    assert f'data-org="{escala["org_vacia"]}"' in r_ss.text
    r_no_ss = client.get(f"/plataforma?q=strasse+sin+conjuntos+{sufijo}")
    assert r_no_ss.status_code == 200
    assert r_no_ss.text.count("<tr data-org=") == 0

    # Búsqueda de administrador por igualdad exacta vía username_hash (sin descifrar PII masivo).
    usuario_admin = escala["admin_usernames"][2]
    r_admin = client.get(f"/plataforma?q={usuario_admin}")
    assert r_admin.status_code == 200
    assert r_admin.text.count("<tr data-org=") == 1

    # Prefijo parcial de username no hace escaneo masivo de PII.
    r_parcial = client.get(f"/plataforma?q={usuario_admin[:-3]}")
    assert r_parcial.status_code == 200
    assert r_parcial.text.count("<tr data-org=") == 0


def test_filtro_solo_pendientes_y_ordenacion(escala):
    client = _cliente(escala)
    sufijo = escala["sufijo"]

    r_pend = client.get(f"/plataforma?q={sufijo}&solo_pendientes=1")
    assert r_pend.status_code == 200
    assert r_pend.text.count("<tr data-org=") == 5
    assert f'data-org="{escala["org_vacia"]}"' not in r_pend.text

    r_ord = client.get(f"/plataforma?q={sufijo}&orden=pendientes")
    assert r_ord.status_code == 200
    primer_org = _etiqueta(r_ord.text, r"<tr data-org=[^>]*>")
    assert 'data-pendientes="1"' in primer_org

    # Orden inválido degrada de forma segura a nombre.
    r_inv = client.get("/plataforma?orden=invalido")
    assert r_inv.status_code == 200


def test_query_org_destaca_recomendada_en_directorio_y_detalle_ssr(escala):
    client = _cliente(escala)
    org = escala["org_ids"][55]
    html = client.get(f"/plataforma?org={org}").text
    banner = _etiqueta(html, r'<article class="card org-recomendada-banner"[^>]*>')
    assert f'data-org="{org}"' in banner
    assert 'data-recomendada="1"' in banner
    assert f'href="/plataforma/organizaciones/{org}"' in html

    # Detalle SSR dedicado: marca plegada (h3 + loading=lazy), Nuevo conjunto con org fijada y .tabla-cartas.
    r_det = client.get(f"/plataforma/organizaciones/{org}")
    assert r_det.status_code == 200
    det = r_det.text
    assert 'href="/plataforma"' in det
    assert f'<input type="hidden" name="organization_id" value="{org}">' in det
    assert 'id="marca-organizacion-detalle"' in det
    assert 'loading="lazy"' in det
    assert f'data-org-id="{org}"' in det


def test_detalle_organizacion_permisos_404_y_aislamiento_cross_tenant(escala):
    org_a = escala["org_ids"][0]
    org_b = escala["org_ids"][1]
    conjunto_org_b = escala["conjunto_ids"][2]

    # Anónimo -> redirect a login (303)
    anon = TestClient(app)
    r_anon = anon.get(f"/plataforma/organizaciones/{org_a}", follow_redirects=False)
    assert r_anon.status_code == 303

    # Admin de conjunto (no superadmin) -> 403
    otro = TestClient(app)
    login(otro, "admin1")
    assert otro.get(f"/plataforma/organizaciones/{org_a}").status_code == 403

    # Superadmin -> 404 uniforme para organización inexistente
    client = _cliente(escala)
    assert client.get("/plataforma/organizaciones/999999999").status_code == 404

    # Aislamiento en servidor: intentar editar o crear admin de conjunto de org_b declarando org_a -> 404
    r_patch = client.patch(
        f"/api/plataforma/conjuntos/{conjunto_org_b}",
        json={"nombre": "Intento Cruzado", "organization_id": org_a},
    )
    assert r_patch.status_code == 404

    r_admin = client.post(
        f"/api/plataforma/conjuntos/{conjunto_org_b}/admins",
        json={
            "nombres": "Cruzado",
            "apellidos": "Test",
            "username": f"cruzado_{escala['sufijo']}",
            "email": "cruzado@example.com",
            "organization_id": org_a,
        },
    )
    assert r_admin.status_code == 404
    assert org_b != org_a


def test_api_combobox_remoto_autorizacion_limite_cabeceras_y_rate_limit(escala):
    # Anónimo -> 401
    anon = TestClient(app)
    assert anon.get("/api/plataforma/organizaciones/buscar?q=esc").status_code == 401
    assert anon.get("/api/plataforma/conjuntos/buscar?q=esc").status_code == 401

    # Admin de conjunto (no superadmin) -> 403
    otro = TestClient(app)
    login(otro, "admin1")
    assert otro.get("/api/plataforma/organizaciones/buscar?q=esc").status_code == 403
    assert otro.get("/api/plataforma/conjuntos/buscar?q=esc").status_code == 403

    client = _cliente(escala)
    limpiar_limitador()
    sufijo = escala["sufijo"]

    # Tope estricto LIMIT 20 y Cache-Control: private, no-store
    r_orgs = client.get(f"/api/plataforma/organizaciones/buscar?q=organizacion+escala+{sufijo}")
    assert r_orgs.status_code == 200
    assert r_orgs.headers.get("cache-control") == "private, no-store"
    datos_orgs = r_orgs.json()
    assert datos_orgs["ok"] is True
    assert len(datos_orgs["items"]) == plataforma_catalogo.MAX_BUSQUEDA_REMOTA
    assert set(datos_orgs["items"][0].keys()) == {"id", "name"}

    r_conj = client.get(f"/api/plataforma/conjuntos/buscar?q={sufijo}")
    assert r_conj.status_code == 200
    assert r_conj.headers.get("cache-control") == "private, no-store"
    datos_conj = r_conj.json()
    assert datos_conj["ok"] is True
    assert len(datos_conj["items"]) == plataforma_catalogo.MAX_BUSQUEDA_REMOTA
    assert set(datos_conj["items"][0].keys()) == {"id", "name", "code", "organization_name"}

    # Consulta demasiado larga -> 400
    assert client.get(f"/api/plataforma/organizaciones/buscar?q={'a' * 121}").status_code == 400
    assert client.get(f"/api/plataforma/conjuntos/buscar?q={'a' * 121}").status_code == 400


def test_invitaciones_por_usuarios_trocea_mas_de_mil_ids_en_sqlite():
    """Más de 999 ids en SQLite no deben lanzar OperationalError por bind params."""
    with SessionLocal() as db:
        resultado = plataforma_catalogo._invitaciones_por_usuarios(
            db, list(range(1, 1150))
        )
    assert isinstance(resultado, dict)
