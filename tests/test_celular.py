"""Celular del visitante y del destinatario de paquetes: normalización,
obligatoriedad en visitas activas y paquetes de no registrados, visualización
en tablas/historiales, Excel y el botón de WhatsApp, que no depende del número
guardado."""
import io
from datetime import timedelta
from uuid import uuid4

import pytest
from conftest import login

from app.database import SessionLocal
from app.models import EditLog, User, Visit
from app.routers.api import normalizar_celular
from app.utils import utcnow

FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="

PREFIJO_LEGADA = "legado-"


@pytest.fixture(autouse=True)
def _limpiar_legadas():
    """La BD de pruebas es compartida: borra las visitas históricas creadas aquí."""
    yield
    with SessionLocal() as db:
        db.query(EditLog).filter(EditLog.entity_uuid.like(f"{PREFIJO_LEGADA}%")).delete(synchronize_session=False)
        db.query(Visit).filter(Visit.uuid.like(f"{PREFIJO_LEGADA}%")).delete(synchronize_session=False)
        db.commit()


def _crear_visita_legada(status: str) -> str:
    """Visita anterior al cambio: directa en la BD, sin pasar por la validación."""
    with SessionLocal() as db:
        residente = db.query(User).filter(User.username == "residente1").first()
        visit = Visit(
            conjunto_id=residente.conjunto_id,
            uuid=f"{PREFIJO_LEGADA}{uuid4().hex[:29]}",
            visitor_name="Visita Legada",
            visitor_nombres="Visita",
            visitor_apellidos="Legada",
            subject="registro anterior al cambio",
            visitor_role="visitante",
            resident_id=residente.id,
            tower="1",
            apartment="101",
            status=status,
            manual=True,
            expires_at=utcnow() + timedelta(hours=1),
        )
        db.add(visit)
        db.commit()
        return visit.uuid


def _residente1_id() -> int:
    db = SessionLocal()
    rid = db.query(User).filter(User.username == "residente1").first().id
    db.close()
    return rid


def test_normalizacion_de_celulares():
    assert normalizar_celular("300 123 4567") == "573001234567"
    assert normalizar_celular("+57 (300) 123-4567") == "573001234567"
    assert normalizar_celular("573001234567") == "573001234567"
    assert normalizar_celular("") is None
    assert normalizar_celular(None) is None
    assert normalizar_celular("12345678901234") == "12345678901234"  # internacional


def test_celular_invalido_rechazado(client):
    login(client, "residente1")
    r = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Cel", "visitor_apellidos": "Malo",
            "subject": "x", "visitor_role": "visitante",
            "visitor_celular": "123",  # muy corto
        },
    )
    assert r.status_code == 400
    assert "celular" in r.json()["detail"].lower()


def test_visita_con_celular_valido_se_normaliza(client):
    login(client, "residente1")
    r = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Con", "visitor_apellidos": "Celular",
            "subject": "x", "visitor_role": "visitante",
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 200
    assert r.json()["visit"]["visitor_celular"] == "573001234567"  # prefijo 57


@pytest.mark.parametrize("celular", [None, "", "601 555 0000", "1234567"])
def test_visita_sin_movil_whatsapp_rechazada(client, celular):
    login(client, "residente1")
    r = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Sin", "visitor_apellidos": "Movil",
            "subject": "y", "visitor_role": "visitante",
            "visitor_celular": celular,
        },
    )
    assert r.status_code == 400
    detalle = r.json()["detail"].lower()
    assert "celular" in detalle and "obligatorio" in detalle and "whatsapp" in detalle


def test_formulario_residente_tiene_campo_celular(client):
    login(client, "residente1")
    page = client.get("/residente")
    assert 'name="visitor_celular"' in page.text
    assert 'name="visitor_celular" type="tel" inputmode="tel" autocomplete="tel" required' not in page.text
    assert 'name="visitor_email"' in page.text
    assert 'name="visitor_email" type="email" inputmode="email" autocomplete="off" maxlength="120"' in page.text
    assert "Indica al menos un contacto: celular con WhatsApp o correo" in page.text


def test_entrada_manual_con_celular_de_contacto(client):
    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={ "id_number": "1020304050", "id_tipo": "CC", "id_foto_b64": FOTO,
            "visitor_nombres": "Manual", "visitor_apellidos": "Whats",
            "subject": "x", "visitor_role": "visitante",
            "tower": "2", "apartment": "201",
            "visitor_celular": "301 555 7788",
        },
    )
    j = r.json()
    assert j["visit"]["visitor_celular"] == "573015557788"
    assert j["qr_data_uri"].startswith("data:image/png")  # el pase listo para enviar

    page = client.get("/guarda").text
    assert "573015557788" in page  # visible en ingresos de hoy / activas


def test_editar_visita_actualiza_celular_y_lo_registra(client):
    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={ "id_number": "1020304050", "id_tipo": "CC", "id_foto_b64": FOTO,
            "visitor_nombres": "Edita", "visitor_apellidos": "Cel",
            "subject": "x", "visitor_role": "visitante", "tower": "2", "apartment": "201",
            "visitor_celular": "300 111 2222",
        },
    )
    visit = r.json()["visit"]
    assert visit["visitor_celular"] == "573001112222"

    r = client.patch(
        f"/api/visits/{visit['uuid']}/editar",
        json={
            "visitor_nombres": "Edita", "visitor_apellidos": "Cel",
            "subject": "x", "visitor_role": "visitante",
            "tower": "2", "apartment": "201",
            "visitor_celular": "300 444 5566",
        },
    )
    assert r.status_code == 200
    assert r.json()["visit"]["visitor_celular"] == "573004445566"

    login(client, "admin1")
    page = client.get("/admin/historial").text
    control = page.split('id="historial-ediciones-titulo">Control de ediciones</h2>', 1)[1].split("</section>")[0]
    assert "celular: &#39;573001112222&#39; → &#39;573004445566&#39;" in control  # el HTML escapa las comillas


def test_editar_visita_activa_sin_celular_rechazada(client):
    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={ "id_number": "1020304050", "id_tipo": "CC", "id_foto_b64": FOTO,
            "visitor_nombres": "Activa", "visitor_apellidos": "Sin Cel",
            "subject": "x", "visitor_role": "visitante", "tower": "2", "apartment": "201",
            "visitor_celular": "300 111 2222",
        },
    )
    visit = r.json()["visit"]
    for celular in (None, "", "601 555 0000"):
        r = client.patch(
            f"/api/visits/{visit['uuid']}/editar",
            json={
                "visitor_nombres": "Activa", "visitor_apellidos": "Sin Cel",
                "subject": "x", "visitor_role": "visitante",
                "tower": "2", "apartment": "201",
                "visitor_celular": celular,
            },
        )
        assert r.status_code == 400
        assert "obligatorio" in r.json()["detail"].lower()


def test_entrada_manual_sin_celular_rechazada(client):
    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={ "id_number": "1020304050", "id_tipo": "CC", "id_foto_b64": FOTO,
            "visitor_nombres": "Manual", "visitor_apellidos": "Sin Cel",
            "subject": "x", "visitor_role": "visitante", "tower": "2", "apartment": "201",
            "visitor_celular": "",
        },
    )
    assert r.status_code == 400
    assert "obligatorio" in r.json()["detail"].lower()


def test_visita_legada_finalizada_sin_celular_se_consulta_pero_no_se_edita(client):
    visit_uuid = _crear_visita_legada("finalizada")

    login(client, "admin1")
    page = client.get("/admin/historial?tipo=ingresos").text
    assert "Visita Legada" in page  # sigue consultable

    r = client.patch(
        f"/api/visits/{visit_uuid}/editar",
        json={
            "visitor_nombres": "Visita", "visitor_apellidos": "Legada",
            "subject": "corregido sin contacto", "visitor_role": "visitante",
            "tower": "1", "apartment": "101",
            "visitor_celular": "",
        },
    )
    assert r.status_code == 400
    assert "salió" in r.json()["detail"] or "congelada" in r.json()["detail"]


def test_visita_legada_activa_puede_completar_celular(client):
    visit_uuid = _crear_visita_legada("dentro")

    login(client, "admin1")
    r = client.patch(
        f"/api/visits/{visit_uuid}/editar",
        json={
            "visitor_nombres": "Visita", "visitor_apellidos": "Legada",
            "subject": "registro anterior al cambio", "visitor_role": "visitante",
            "tower": "1", "apartment": "101",
            "visitor_celular": "300 555 6677",
        },
    )
    assert r.status_code == 200
    assert r.json()["visit"]["visitor_celular"] == "573005556677"


def test_paquete_tercero_con_celular(client):
    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={
            "nombres": "Tercero", "apellidos": "Con Cel",
            "tower": "4", "apartment": "1005",
            "celular": "311 222 3344",
            "photo_b64": FOTO,
        },
    )
    p = r.json()["package"]
    assert p["tercero_celular"] == "573112223344"

    # visible en la tabla de pendientes
    page = client.get("/guarda/paquetes").text
    assert "573112223344" in page

    # editar lo actualiza
    r = client.patch(
        f"/api/packages/{p['uuid']}/editar",
        json={
            "nombres": "Tercero", "apellidos": "Con Cel",
            "tower": "4", "apartment": "1005",
            "celular": "311 999 8877",
        },
    )
    assert r.json()["package"]["tercero_celular"] == "573119998877"


def test_crear_cuenta_con_celular(client):
    login(client, "admin1")
    r = client.post(
        "/api/users",
        json={
            "nombres": "Perfil", "apellidos": "Con Cel",
            "username": "perfilcel",
            "role": "residente", "tower": "5", "apartment": "501",
            "celular": "310 777 8899",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["invitacion_url"].startswith("/invitacion/")
    with SessionLocal() as db:
        cuenta = db.query(User).filter(User.username == "perfilcel").first()
        assert cuenta is not None
        assert cuenta.active is False
        assert cuenta.celular == "573107778899"
    page = client.get("/admin/cuentas").text
    assert "573107778899" in page  # columna Celular de la tabla


def test_csv_con_columna_celular(client):
    login(client, "admin1")
    csv_content = (
        "nombres,apellidos,usuario,clave,rol,torre,apartamento,celular\n"
        "Csv,Concel,csvcel,clave123,residente,6,601,312 999 0000\n"
    )
    r = client.post(
        "/api/users/csv",
        files={"file": ("usuarios.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
    )
    assert r.status_code == 200
    assert r.json()["creados"] == 1

    page = client.get("/admin/cuentas").text
    assert "573129990000" in page


def test_editar_cuenta_rechaza_celular_invalido(client):
    login(client, "admin1")
    r = client.patch(
        f"/api/users/{_residente1_id()}/editar",
        json={
            "nombres": "Residenta",
            "apellidos": "Uno",
            "celular": "123",
            "tower": "1",
            "apartment": "101",
        },
    )
    assert r.status_code == 400


def test_csv_sin_columna_celular_sigue_funcionando(client):
    login(client, "admin1")
    csv_content = (
        "nombres,apellidos,usuario,clave,rol,torre,apartamento\n"
        "Csv,Scel,csvscel,clave123,residente,6,602\n"
    )
    r = client.post(
        "/api/users/csv",
        files={"file": ("usuarios.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
    )
    assert r.status_code == 200
    assert r.json()["creados"] == 1


def test_mi_celular_self_service_por_rol(client):
    for usuario, clave in (("guarda1", "guarda1"), ("residente1", "residente1")):
        login(client, usuario)
        r = client.patch("/api/perfil", json={"celular": "300 000 1111"})
        assert r.status_code == 200
        assert r.json()["celular"] == "573000001111"

    login(client, "admin1")
    r = client.patch("/api/perfil", json={"celular": "300 000 2222"})
    assert r.json()["celular"] == "573000002222"

    # se puede vaciar
    r = client.patch("/api/perfil", json={"celular": ""})
    assert r.json()["celular"] is None

    page = client.get("/cuenta").text
    assert 'id="contacto-form"' in page


def test_excel_incluye_columna_celular(client):
    login(client, "residente1")
    r = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Excel", "visitor_apellidos": "Cel",
            "subject": "x", "visitor_role": "visitante",
            "visitor_celular": "315 444 5566",
        },
    )
    # el export trae los ingresos del día: registrar la entrada de la visita
    code = r.json()["visit"]["short_code"]
    login(client, "guarda1")
    client.post("/api/scan", json={"code": code, "action": "entrada"})

    login(client, "admin1")
    import openpyxl
    r = client.get("/admin/exportar?ingresos=1")
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    ingresos = wb["Ingresos"]
    encabezados = [c.value for c in ingresos[1]]
    assert "Celular" in encabezados
    idx = encabezados.index("Celular")
    encontrado = any(fila[idx] == "573154445566" for fila in ingresos.iter_rows(min_row=2, values_only=True))
    assert encontrado


def test_botones_whatsapp_sin_celular(client):
    """El celular no decide la visibilidad: ambos JS arman el botón siempre."""
    js = open("app/static/js/guarda_ingresos.js", encoding="utf-8").read()
    assert "if (v.visitor_celular)" not in js
    assert "configurarAccionesPase(" in js

    js = open("app/static/js/residente.js", encoding="utf-8").read()
    assert "if (v.visitor_celular)" not in js
    assert "configurarAccionesPase(" in js

    app_js = open("app/static/app.js", encoding="utf-8").read()
    assert "enviarPaseWhatsapp(" in app_js
