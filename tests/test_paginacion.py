"""Paginación server-side: con cientos de registros nada desaparece en silencio."""
import base64
import uuid as uuid_mod
from datetime import timedelta
from io import BytesIO

from conftest import login

from app.auth import hash_password
from app.database import SessionLocal
from app.models import Conjunto, EditLog, Organization, Package, PoolAccess, User, Visit
from app.utils import utcnow

FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="


def _visitas_masivas(residente_id, n, prefijo="Masiva"):
    """Inserta n visitas directo en la BD (rápido) con nombres Masiva 001..n.

    Con entrada registrada para que aparezcan en el export de ingresos.
    """
    db = SessionLocal()
    residente = db.get(User, residente_id)
    for i in range(1, n + 1):
        db.add(
            Visit(
                conjunto_id=residente.conjunto_id,
                uuid=str(uuid_mod.uuid4()),
                visitor_name=f"{prefijo} {i:03d}",
                subject=f"visita {i}",
                visitor_role="visitante",
                resident_id=residente_id,
                tower="1",
                apartment="101",
                expires_at=utcnow() + timedelta(hours=1),
                entry_at=utcnow(),
                status="dentro",
            )
        )
    db.commit()
    db.close()


def _residente_id(username="residente1") -> int:
    db = SessionLocal()
    rid = db.query(User).filter(User.username == username).first().id
    db.close()
    return rid


def test_historial_admin_paginado(client):
    _visitas_masivas(_residente_id(), 55)

    login(client, "admin1")
    page1 = client.get("/admin/historial?tipo=ingresos")
    assert "Masiva 055" in page1.text  # la más reciente, primera página
    assert "Masiva 001" not in page1.text  # quedó en la página 2
    assert "Siguiente →" in page1.text
    assert "#historial-ingresos-titulo" in page1.text

    page2 = client.get("/admin/historial?tipo=ingresos&pagina_v=2")
    assert "Masiva 001" in page2.text
    assert "Masiva 005" in page2.text  # las 5 más viejas de este lote caen en la página 2
    assert "← Anterior" in page2.text


def test_historial_filtros_y_pagina_combinados(client):
    _visitas_masivas(_residente_id(), 55)

    login(client, "admin1")
    # el filtro viaja con la página
    page = client.get("/admin/historial?tipo=ingresos&q=055")
    assert "Masiva 055" in page.text
    ingresos = page.text.split("Ingresos</h2>")[1].split("</section>")[0]
    assert "Siguiente →" not in ingresos  # pocas coincidencias: sin paginador en la tabla de ingresos
    # (el Control de ediciones, al pie de la página, tiene su propio paginador)

    # torre viaja también en los enlaces del paginador
    page = client.get("/admin/historial?tipo=ingresos&torre=1")
    assert "Masiva 055" in page.text
    assert "torre=1" in page.text
    assert "#historial-ingresos-titulo" in page.text


def test_residente_paginado(client):
    _visitas_masivas(_residente_id(), 30, prefijo="Residente Masiva")

    login(client, "residente1")
    page1 = client.get("/residente")
    assert "Residente Masiva 030" in page1.text  # la más reciente
    assert "Residente Masiva 001" not in page1.text
    assert "Siguiente →" in page1.text
    assert "#mis-visitas-titulo" in page1.text

    page2 = client.get("/residente?pagina_v=2")
    assert "Residente Masiva 001" in page2.text
    assert "← Anterior" in page2.text


def test_pendientes_guarda_paginado(client):
    gid = None
    login(client, "guarda1")
    db = SessionLocal()
    guarda = db.query(User).filter(User.username == "guarda1").first()
    gid = guarda.id
    for i in range(1, 56):
        db.add(
            Package(
                conjunto_id=guarda.conjunto_id,
                uuid=str(uuid_mod.uuid4()),
                resident_id=gid,
                tercero=True,
                nombre_tercero=f"Tercero {i:03d}",
                description=f"paquete {i}",
                photo=b"\xff\xd8fake",
                photo_mime="image/jpeg",
            )
        )
    db.commit()
    db.close()

    page1 = client.get("/guarda/paquetes")
    assert "Tercero 055" in page1.text
    assert "Tercero 001" not in page1.text
    assert "Siguiente →" in page1.text
    assert "#pendientes" in page1.text

    page2 = client.get("/guarda/paquetes?pagina=2")
    assert "Tercero 001" in page2.text
    assert "← Anterior" in page2.text


def test_export_no_se_pagina_trae_todo(client):
    _visitas_masivas(_residente_id(), 55)

    login(client, "admin1")
    r = client.get("/admin/exportar?ingresos=1")
    assert r.status_code == 200

    import openpyxl

    wb = openpyxl.load_workbook(BytesIO(r.content))
    hoja = wb["Ingresos"]
    assert hoja.max_row >= 56  # encabezado + las 55 visitas, sin límite de página


def test_paginacion_admin_total_anclas_y_pagina_acotada(client):
    sufijo = uuid_mod.uuid4().hex[:6]
    codigo = f"px{sufijo}"
    with SessionLocal() as db:
        org = Organization(name=f"Org Paginación {sufijo}")
        db.add(org)
        db.flush()
        conj = Conjunto(
            organization_id=org.id,
            name=f"Conjunto Paginación {sufijo}",
            code=codigo,
            pais="CO",
            active=True,
        )
        db.add(conj)
        db.flush()
        admin = User(
            username=f"admin{sufijo}",
            password_hash=hash_password("clave123"),
            nombres="Admin",
            apellidos="Página",
            role="admin",
            conjunto_id=conj.id,
            active=True,
        )
        residente = User(
            username=f"res{sufijo}",
            password_hash=hash_password("clave123"),
            nombres="Res",
            apellidos="Página",
            role="residente",
            conjunto_id=conj.id,
            tower="1",
            apartment="101",
            active=True,
        )
        db.add_all([admin, residente])
        db.commit()
        cid, admin_id, res_id = conj.id, admin.id, residente.id
        ahora = utcnow()
        for i in range(1, 56):
            db.add(
                Visit(
                    conjunto_id=cid,
                    uuid=str(uuid_mod.uuid4()),
                    visitor_name=f"Visita Ancla {i:03d}",
                    subject="paginacion",
                    visitor_role="visitante",
                    resident_id=res_id,
                    tower="1",
                    apartment="101",
                    status="dentro",
                    created_at=ahora,
                    entry_at=ahora,
                    expires_at=ahora + timedelta(hours=1),
                )
            )
            db.add(
                Package(
                    conjunto_id=cid,
                    uuid=str(uuid_mod.uuid4()),
                    resident_id=res_id,
                    tercero=True,
                    nombre_tercero=f"Tercero Ancla {i:03d}",
                    status="en_porteria",
                    created_at=ahora,
                    tower="1",
                    apartment="101",
                )
            )
            db.add(
                PoolAccess(
                    conjunto_id=cid,
                    persona_tipo="adulto",
                    resident_id=res_id,
                    tower="1",
                    apartment="101",
                    entry_at=ahora,
                )
            )
            db.add(
                EditLog(
                    conjunto_id=cid,
                    entity_type="visita",
                    entity_uuid=f"ancla-{i:03d}",
                    editor_id=admin_id,
                    cambios=f"cambio {i}",
                    creado_at=ahora,
                )
            )
        for i in range(55):
            db.add(
                User(
                    username=f"cuenta{sufijo}{i:02d}",
                    password_hash="no-login",
                    nombres="Cuenta",
                    apellidos=f"Página {i:02d}",
                    role="residente",
                    conjunto_id=cid,
                    tower="1",
                    apartment=str(100 + i),
                    active=True,
                )
            )
        db.commit()
        org_id = org.id
    try:
        login(client, f"admin{sufijo}", "clave123", conjunto=codigo)

        page = client.get("/admin/historial?tipo=ambos")
        assert page.status_code == 200
        texto = page.text
        assert "Página 1 de 2" in texto
        assert "Página 1 de 3" in texto
        assert "55 resultados" in texto
        assert "pagina_v=2" in texto and "#historial-ingresos-titulo" in texto
        assert "pagina_p=2" in texto and "#historial-paquetes-titulo" in texto
        assert "pagina_ed=2" in texto and "#historial-ediciones-titulo" in texto
        # El enlace Siguiente de Control de ediciones vuelve a su sección, no al inicio.
        assert (
            "/admin/historial?tipo=ingresos%2Cpaquetes&amp;pagina_ed=2#historial-ediciones-titulo"
            in texto
        )
        assert 'action="/admin/historial#historial-ediciones-titulo"' in texto

        page_piscina = client.get("/admin/historial?tipo=piscina")
        assert page_piscina.status_code == 200
        assert "pagina_s=2" in page_piscina.text
        assert "#historial-piscina-titulo" in page_piscina.text

        # Página fuera de rango: se acota a la última válida, no muestra 999.
        page_999 = client.get("/admin/historial?tipo=ingresos&pagina_v=999")
        assert page_999.status_code == 200
        assert "Página 2 de 2" in page_999.text
        assert "Página 999" not in page_999.text

        page_ed2 = client.get("/admin/historial?tipo=ingresos&pagina_ed=2")
        assert page_ed2.status_code == 200
        assert "Página 2 de 3" in page_ed2.text

        # Cuentas ya tiene su propio contador visible: el paginador no lo duplica.
        page_cuentas = client.get("/admin/cuentas")
        assert page_cuentas.status_code == 200
        assert "Página 1 de 2" in page_cuentas.text
        assert "#cuentas" in page_cuentas.text
        assert 'class="paginador-total"' not in page_cuentas.text
    finally:
        with SessionLocal() as db:
            db.query(EditLog).filter(EditLog.conjunto_id == cid).delete()
            db.query(PoolAccess).filter(PoolAccess.conjunto_id == cid).delete()
            db.query(Package).filter(Package.conjunto_id == cid).delete()
            db.query(Visit).filter(Visit.conjunto_id == cid).delete()
            db.query(User).filter(User.conjunto_id == cid).delete()
            db.query(Conjunto).filter(Conjunto.id == cid).delete()
            db.query(Organization).filter(Organization.id == org_id).delete()
            db.commit()
