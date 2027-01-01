"""Aislamiento multi-conjunto: dos clientes en la misma instalación no se ven.

Cada caso usa datos con prefijo único y los borra al terminar, en orden inverso
a las claves foráneas (invitaciones → registros → usuarios → conjuntos →
organizaciones), para no alterar los conteos de los demás archivos.
"""

import base64
import hashlib
import io
import re
from datetime import timedelta
from uuid import uuid4

import openpyxl
import pytest
from conftest import login
from fastapi.testclient import TestClient
from PIL import Image

from app.auth import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    Conjunto,
    EditLog,
    Invitation,
    Organization,
    Package,
    PoolAccess,
    User,
    Visit,
)
from app.routers import api
from app.utils import utcnow


def _borrar_conjunto(conjunto_id: int) -> None:
    """Borra un conjunto con todo lo suyo, respetando el orden de las FK."""
    with SessionLocal() as db:
        ids = [u.id for u in db.query(User.id).filter(User.conjunto_id == conjunto_id).all()]
        if ids:
            db.query(Invitation).filter(Invitation.user_id.in_(ids)).delete(synchronize_session=False)
        for modelo in (Visit, Package, PoolAccess, EditLog):
            db.query(modelo).filter(modelo.conjunto_id == conjunto_id).delete(synchronize_session=False)
        db.query(User).filter(User.conjunto_id == conjunto_id).delete(synchronize_session=False)
        conjunto = db.get(Conjunto, conjunto_id)
        org_id = conjunto.organization_id if conjunto else None
        db.query(Conjunto).filter(Conjunto.id == conjunto_id).delete(synchronize_session=False)
        if org_id and not db.query(Conjunto).filter(Conjunto.organization_id == org_id).first():
            db.query(Organization).filter(Organization.id == org_id).delete(synchronize_session=False)
        db.commit()


def _foto_b64() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), "white").save(buf, format="JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


@pytest.fixture(scope="module")
def esc():
    """Dos conjuntos de la misma organización, con un usuario homónimo en cada uno."""
    sufijo = uuid4().hex[:6]
    db = SessionLocal()
    org = Organization(name=f"Org {sufijo}")
    db.add(org)
    db.flush()
    a = Conjunto(name=f"Conjunto A {sufijo}", code=f"a{sufijo}", organization_id=org.id)
    b = Conjunto(name=f"Conjunto B {sufijo}", code=f"b{sufijo}", organization_id=org.id)
    db.add_all([a, b])
    db.flush()

    def crear(usuario, clave, rol, conjunto, **extra):
        user = User(
            username=usuario,
            password_hash=hash_password(clave),
            nombres=rol.capitalize(),
            apellidos="Prueba",
            role=rol,
            conjunto_id=conjunto.id,
            active=True,
            **extra,
        )
        db.add(user)
        db.flush()
        return user

    admin_a = crear(f"adminx{sufijo}", "claveA123", "admin", a)
    admin_b = crear(f"adminx{sufijo}", "claveB123", "admin", b)
    guarda_a = crear(f"guarda{sufijo}a", "clave123", "guarda", a)
    guarda_b = crear(f"guarda{sufijo}b", "clave123", "guarda", b)
    res_a = crear(f"res{sufijo}a", "clave123", "residente", a, tower="1", apartment="101")
    res_b = crear(f"res{sufijo}b", "clave123", "residente", b, tower="1", apartment="101")
    piscina_a = crear(f"pis{sufijo}a", "clave123", "piscina", a)
    piscina_b = crear(f"pis{sufijo}b", "clave123", "piscina", b)
    db.commit()

    datos = {
        "a_id": a.id,
        "a_code": a.code,
        "b_id": b.id,
        "b_code": b.code,
        "admin_user": admin_a.username,
        "admin_a_id": admin_a.id,
        "admin_b_id": admin_b.id,
        "guarda_a": guarda_a.username,
        "guarda_b": guarda_b.username,
        "guarda_b_id": guarda_b.id,
        "res_a": res_a.username,
        "res_b": res_b.username,
        "res_a_id": res_a.id,
        "res_b_id": res_b.id,
        "pis_a": piscina_a.username,
        "pis_b": piscina_b.username,
    }
    db.close()
    yield datos
    _borrar_conjunto(datos["a_id"])
    _borrar_conjunto(datos["b_id"])


def test_mismo_usuario_en_dos_conjuntos(esc):
    """El username se repite; el código del conjunto elige la cuenta y la clave."""
    client_a = TestClient(app)
    login(client_a, esc["admin_user"], password="claveA123", conjunto=esc["a_code"])
    assert client_a.get("/admin").status_code == 200

    client_b = TestClient(app)
    login(client_b, esc["admin_user"], password="claveB123", conjunto=esc["b_code"])
    assert client_b.get("/admin").status_code == 200

    # clave de A contra el conjunto B: mismo mensaje genérico, sin revelar nada
    client_mal = TestClient(app)
    r = client_mal.post(
        "/login",
        data={"conjunto": esc["b_code"], "username": esc["admin_user"], "password": "claveA123"},
        headers={"Origin": "http://testserver"},
        follow_redirects=False,
    )
    assert r.status_code == 200
    assert "Usuario o clave incorrectos" in r.text

    # código inexistente: mismo rechazo
    r = client_mal.post(
        "/login",
        data={"conjunto": "noexiste" + esc["a_code"], "username": esc["admin_user"], "password": "claveA123"},
        headers={"Origin": "http://testserver"},
        follow_redirects=False,
    )
    assert r.status_code == 200
    assert "Usuario o clave incorrectos" in r.text


def test_admin_no_ve_cuentas_de_otro_conjunto(esc):
    client = TestClient(app)
    login(client, esc["guarda_a"], conjunto=esc["a_code"])
    page = client.get("/admin/cuentas")
    assert page.status_code == 403  # el guarda no entra a cuentas

    login(client, esc["admin_user"], password="claveA123", conjunto=esc["a_code"])
    page = client.get("/admin/cuentas").text
    assert esc["guarda_a"] in page
    assert esc["guarda_b"] not in page
    assert f"<code>{esc['a_code']}</code>" in page  # el admin ve el código de su conjunto

    r = client.patch(
        f"/api/users/{esc['guarda_b_id']}/editar",
        json={"nombres": "Intruso", "apellidos": "Ajeno", "tower": "1", "apartment": "101"},
    )
    assert r.status_code == 404
    r = client.delete(f"/api/users/{esc['res_b_id']}")
    assert r.status_code == 404


def test_visita_no_cruza_conjuntos(esc):
    client_res = TestClient(app)
    login(client_res, esc["res_a"], conjunto=esc["a_code"])
    r = client_res.post(
        "/api/visits",
        json={
            "visitor_nombres": "Visitante",
            "visitor_apellidos": "Aislado",
            "subject": "Prueba de aislamiento",
            "visitor_role": "visitante",
            "hours": 4,
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 200, r.text
    visita = r.json()["visit"]
    token = r.json()["token"]

    client_b = TestClient(app)
    login(client_b, esc["guarda_b"], conjunto=esc["b_code"])
    r = client_b.post("/api/scan", json={"code": visita["short_code"], "action": "entrada"})
    assert r.status_code == 400
    assert "no válido" in r.json()["detail"]
    r = client_b.post("/api/scan/qr", json={"token": token, "action": "entrada"})
    assert r.status_code == 400
    r = client_b.get(f"/api/visits/{visita['uuid']}/pass")
    assert r.status_code == 404

    client_admin = TestClient(app)
    login(client_admin, esc["admin_user"], password="claveB123", conjunto=esc["b_code"])
    page = client_admin.get("/admin/historial?tipo=ingresos").text
    assert "Visitante Aislado" not in page


def test_paquete_no_cruza_conjuntos(esc):
    client_a = TestClient(app)
    login(client_a, esc["guarda_a"], conjunto=esc["a_code"])
    r = client_a.post(
        "/api/packages",
        json={
            "resident_id": esc["res_a_id"],
            "description": "Caja aislada",
            "numero_guia": "MC" + esc["a_code"][1:].upper() + "1",
            "photo_b64": _foto_b64(),
        },
    )
    assert r.status_code == 200, r.text
    paquete = r.json()["package"]
    guia = paquete["numero_guia"]

    client_b = TestClient(app)
    login(client_b, esc["guarda_b"], conjunto=esc["b_code"])
    assert client_b.post(f"/api/packages/{paquete['uuid']}/entregar", json={}).status_code == 404
    assert client_b.get(f"/api/packages/{paquete['uuid']}/foto").status_code == 404
    assert client_b.post("/api/packages/scan", json={"code": paquete["short_code"]}).status_code == 400
    assert client_b.post("/api/packages/scan", json={"guia": guia}).status_code == 400

    client_admin = TestClient(app)
    login(client_admin, esc["admin_user"], password="claveB123", conjunto=esc["b_code"])
    assert "Caja aislada" not in client_admin.get("/admin/historial?tipo=paquetes").text

    export = client_admin.get("/admin/exportar?paquetes=1")
    assert export.status_code == 200
    hoja = openpyxl.load_workbook(io.BytesIO(export.content))["Paquetes"]
    valores = [str(c.value) for fila in hoja.iter_rows() for c in fila if c.value is not None]
    assert "Caja aislada" not in valores


def test_piscina_no_cruza_conjuntos(esc):
    client_a = TestClient(app)
    login(client_a, esc["pis_a"], conjunto=esc["a_code"])
    r = client_a.post("/api/piscina/ingreso", json={"resident_id": esc["res_a_id"]})
    assert r.status_code == 200, r.text

    client_b = TestClient(app)
    login(client_b, esc["pis_b"], conjunto=esc["b_code"])
    r = client_b.post("/api/piscina/ingreso", json={"resident_id": esc["res_a_id"]})
    assert r.status_code == 404
    r = client_b.get(f"/api/residentes?q={esc['res_a']}")
    assert r.status_code == 200
    assert esc["res_a_id"] not in [u["id"] for u in r.json()["residentes"]]
    assert "Residenta Uno" not in client_b.get("/piscina").text

    client_admin = TestClient(app)
    login(client_admin, esc["admin_user"], password="claveB123", conjunto=esc["b_code"])
    historial = client_admin.get("/admin/historial?tipo=piscina").text
    assert "Residente Prueba" not in historial

    # control: el mismo nombre sí aparece en el historial del conjunto dueño
    client_admin_a = TestClient(app)
    login(client_admin_a, esc["admin_user"], password="claveA123", conjunto=esc["a_code"])
    assert "Residente Prueba" in client_admin_a.get("/admin/historial?tipo=piscina").text


def test_superadmin_crea_conjunto_e_invita_admin(esc):
    """Plataforma: no ve lo operativo y da de alta un conjunto con su admin."""
    sufijo = uuid4().hex[:6]
    super_usuario = f"jefe{sufijo}"
    org_id = conjunto_id = None
    org_extra_id = None
    super_id = None
    with SessionLocal() as db:
        superadmin = User(
            username=super_usuario,
            password_hash=hash_password("claveSuper1"),
            nombres="Súper",
            apellidos="Admin",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add(superadmin)
        db.commit()
        super_id = superadmin.id
    try:
        plataforma = TestClient(app)
        login(plataforma, super_usuario, password="claveSuper1", conjunto=CODIGO_PLATAFORMA)
        assert plataforma.get("/plataforma").status_code == 200
        assert plataforma.get("/admin").status_code == 403
        assert plataforma.get("/guarda/paquetes").status_code == 403

        r = plataforma.post("/api/plataforma/organizaciones", json={"nombre": f"Org Inv {sufijo}"})
        assert r.status_code == 200, r.text
        org_id = r.json()["organization"]["id"]

        # segunda empresa de seguridad y renombre de la primera
        r = plataforma.post(
            "/api/plataforma/organizaciones", json={"nombre": f"Segunda Seguridad {sufijo}"}
        )
        assert r.status_code == 200, r.text
        org_extra_id = r.json()["organization"]["id"]

        r = plataforma.patch(
            f"/api/plataforma/organizaciones/{org_id}",
            json={"nombre": f"Seguridad Uno {sufijo}"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["organization"]["name"] == f"Seguridad Uno {sufijo}"

        # el nombre repetido se rechaza sin distinguir mayúsculas
        r = plataforma.patch(
            f"/api/plataforma/organizaciones/{org_extra_id}",
            json={"nombre": f"seguridad uno {sufijo}"},
        )
        assert r.status_code == 400

        pagina = plataforma.get("/plataforma").text
        assert f"Seguridad Uno {sufijo}" in pagina
        assert f"Segunda Seguridad {sufijo}" in pagina

        r = plataforma.post(
            "/api/plataforma/conjuntos",
            json={"organization_id": org_id, "nombre": f"Conjunto Inv {sufijo}", "codigo": f"inv{sufijo}"},
        )
        assert r.status_code == 200, r.text
        conjunto_id = r.json()["conjunto"]["id"]

        r = plataforma.post(
            f"/api/plataforma/conjuntos/{conjunto_id}/admins",
            json={
                "nombres": "Nuevo",
                "apellidos": "Administrador",
                "username": f"nuevoadmin{sufijo}",
                "email": f"nuevoadmin{sufijo}@example.com",
            },
        )
        assert r.status_code == 200, r.text
        ruta = r.json()["invitacion_url"]
        nuevo_id = r.json()["user"]["id"]

        # desactivar un admin pendiente revoca su enlace aunque active ya sea False
        r = plataforma.post(
            f"/api/plataforma/conjuntos/{conjunto_id}/admins",
            json={
                "nombres": "Otro",
                "apellidos": "Pendiente",
                "username": f"pendiente{sufijo}",
                "celular": "300 123 4567",
            },
        )
        assert r.status_code == 200, r.text
        pendiente_id = r.json()["user"]["id"]
        ruta_pendiente = r.json()["invitacion_url"]
        assert TestClient(app).get(ruta_pendiente).status_code == 200
        r = plataforma.patch(f"/api/plataforma/admins/{pendiente_id}/estado", json={"activo": False})
        assert r.status_code == 200, r.text
        assert TestClient(app).get(ruta_pendiente).status_code == 404

        # antes de aceptar la invitación no puede entrar
        anticipado = TestClient(app)
        r = anticipado.post(
            "/login",
            data={"conjunto": f"inv{sufijo}", "username": f"nuevoadmin{sufijo}", "password": "cualquiera"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 200
        assert "Usuario o clave incorrectos" in r.text

        invitado = TestClient(app)
        assert invitado.get(ruta).status_code == 200
        # claves descuadradas: re-renderiza el formulario con error, no consume el enlace
        r = invitado.post(ruta, data={"clave": "claveNueva1", "repetir": "otraCosa1"}, follow_redirects=False)
        assert r.status_code == 200
        assert "no coinciden" in r.text
        r = invitado.post(ruta, data={"clave": "claveNueva1", "repetir": "claveNueva1"}, follow_redirects=False)
        assert r.status_code == 303
        assert f"conjunto=inv{sufijo}" in r.headers["location"]

        nuevo = TestClient(app)
        login(nuevo, f"nuevoadmin{sufijo}", password="claveNueva1", conjunto=f"inv{sufijo}")
        page = nuevo.get("/admin").text
        assert esc["guarda_a"] not in page
        cuentas = nuevo.get("/admin/cuentas").text
        assert f"nuevoadmin{sufijo}" in cuentas
        assert esc["guarda_a"] not in cuentas

        # desactivar la cuenta corta su sesión abierta
        r = plataforma.patch(f"/api/plataforma/admins/{nuevo_id}/estado", json={"activo": False})
        assert r.status_code == 200, r.text
        assert nuevo.get("/admin", follow_redirects=False).status_code == 303
    finally:
        if conjunto_id is not None:
            _borrar_conjunto(conjunto_id)
        elif org_id is not None:
            with SessionLocal() as db:
                db.query(Organization).filter(Organization.id == org_id).delete(synchronize_session=False)
                db.commit()
        if org_extra_id is not None:
            with SessionLocal() as db:
                db.query(Organization).filter(Organization.id == org_extra_id).delete(
                    synchronize_session=False
                )
                db.commit()
        if super_id is not None:
            with SessionLocal() as db:
                db.query(User).filter(User.id == super_id).delete(synchronize_session=False)
                db.commit()


def test_conjunto_inactivo_bloquea_sesion_y_login():
    """Desactivar el conjunto corta la sesión abierta y el login; reactivar lo devuelve."""
    sufijo = uuid4().hex[:6]
    with SessionLocal() as db:
        org = Organization(name=f"Org Inactiva {sufijo}")
        db.add(org)
        db.flush()
        conjunto = Conjunto(name=f"Conjunto Inactivo {sufijo}", code=f"inac{sufijo}", organization_id=org.id)
        db.add(conjunto)
        db.flush()
        admin = User(
            username=f"admininac{sufijo}",
            password_hash=hash_password("clave123"),
            nombres="Admin",
            apellidos="Inactivo",
            role="admin",
            conjunto_id=conjunto.id,
            active=True,
        )
        db.add(admin)
        db.commit()
        conjunto_id = conjunto.id
        codigo = conjunto.code
    super_usuario = f"jefeinac{sufijo}"
    super_id = None
    with SessionLocal() as db:
        superadmin = User(
            username=super_usuario,
            password_hash=hash_password("claveSuper1"),
            nombres="Súper",
            apellidos="Plataforma",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add(superadmin)
        db.commit()
        super_id = superadmin.id
    try:
        admin_client = TestClient(app)
        login(admin_client, f"admininac{sufijo}", conjunto=codigo)
        assert admin_client.get("/admin").status_code == 200

        plataforma = TestClient(app)
        login(plataforma, super_usuario, password="claveSuper1", conjunto=CODIGO_PLATAFORMA)
        r = plataforma.patch(f"/api/plataforma/conjuntos/{conjunto_id}", json={"activo": False})
        assert r.status_code == 200, r.text

        r = admin_client.get("/admin", follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/login"

        nuevo = TestClient(app)
        r = nuevo.post(
            "/login",
            data={"conjunto": codigo, "username": f"admininac{sufijo}", "password": "clave123"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 200
        assert "Usuario o clave incorrectos" in r.text

        r = plataforma.patch(f"/api/plataforma/conjuntos/{conjunto_id}", json={"activo": True})
        assert r.status_code == 200
        r = nuevo.post(
            "/login",
            data={"conjunto": codigo, "username": f"admininac{sufijo}", "password": "clave123"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303
    finally:
        _borrar_conjunto(conjunto_id)
        if super_id is not None:
            with SessionLocal() as db:
                db.query(User).filter(User.id == super_id).delete(synchronize_session=False)
                db.commit()


def test_invitacion_vencida_o_usada_no_sirve():
    """Un enlace vencido o ya usado responde 404 y no cambia la clave."""
    sufijo = uuid4().hex[:6]
    with SessionLocal() as db:
        org = Organization(name=f"Org Inv Vencida {sufijo}")
        db.add(org)
        db.flush()
        conjunto = Conjunto(name=f"Conjunto Vencido {sufijo}", code=f"venc{sufijo}", organization_id=org.id)
        db.add(conjunto)
        db.flush()
        admin = User(
            username=f"adminvenc{sufijo}",
            password_hash=hash_password("claveVieja1"),
            nombres="Admin",
            apellidos="Vencido",
            role="admin",
            conjunto_id=conjunto.id,
            active=False,
        )
        db.add(admin)
        db.flush()
        token_vencido = "vencido" + sufijo
        db.add(
            Invitation(
                user_id=admin.id,
                token_hash=hashlib.sha256(token_vencido.encode()).hexdigest(),
                expires_at=utcnow() - timedelta(hours=1),
            )
        )
        db.commit()
        conjunto_id = conjunto.id
        admin_id = admin.id
        codigo = conjunto.code
    try:
        client = TestClient(app)
        assert client.get(f"/invitacion/{token_vencido}").status_code == 404
        r = client.post(
            f"/invitacion/{token_vencido}",
            data={"clave": "intento123", "repetir": "intento123"},
            follow_redirects=False,
        )
        assert r.status_code == 404

        # enlace vigente: se acepta una vez
        with SessionLocal() as db:
            token = f"vigente{sufijo}"
            inv = db.query(Invitation).filter(Invitation.user_id == admin_id).first()
            inv.token_hash = hashlib.sha256(token.encode()).hexdigest()
            inv.expires_at = utcnow() + timedelta(hours=1)
            inv.used_at = None
            db.commit()
        r = client.post(f"/invitacion/{token}", data={"clave": "claveNueva2", "repetir": "claveNueva2"}, follow_redirects=False)
        assert r.status_code == 303
        with SessionLocal() as db:
            hash_guardado = db.query(User).filter(User.id == admin_id).first().password_hash
        # segunda aceptación: enlace usado, la clave no cambia
        assert client.get(f"/invitacion/{token}").status_code == 404
        r = client.post(f"/invitacion/{token}", data={"clave": "otraclave99", "repetir": "otraclave99"}, follow_redirects=False)
        assert r.status_code == 404
        with SessionLocal() as db:
            assert db.query(User).filter(User.id == admin_id).first().password_hash == hash_guardado

        login(TestClient(app), f"adminvenc{sufijo}", password="claveNueva2", conjunto=codigo)
    finally:
        _borrar_conjunto(conjunto_id)


def test_ensure_schema_es_idempotente():
    """Dos arranques seguidos no duplican el conjunto ni dejan filas sin conjunto."""
    from app.main import _ensure_schema

    _ensure_schema()
    _ensure_schema()
    with SessionLocal() as db:
        assert db.query(Conjunto).filter(Conjunto.code == "test").count() == 1
        assert db.query(Visit).filter(Visit.conjunto_id.is_(None)).count() == 0
        assert db.query(Package).filter(Package.conjunto_id.is_(None)).count() == 0
        assert (
            db.query(User)
            .filter(User.conjunto_id.is_(None), User.role != ROLE_SUPERADMIN)
            .count()
            == 0
        )


def test_retencion_purga_solo_su_conjunto(esc):
    """La purga de retención de un conjunto no toca las visitas de otro."""
    viejo = utcnow() - timedelta(days=400)

    def _visita_vieja(conjunto_id: int, residente_id: int, nombre: str) -> str:
        with SessionLocal() as db:
            v = Visit(
                conjunto_id=conjunto_id,
                uuid=str(uuid4()),
                visitor_name=nombre,
                subject="retención",
                visitor_role="visitante",
                resident_id=residente_id,
                tower="1",
                apartment="101",
                status="finalizada",
                created_at=viejo,
                expires_at=viejo + timedelta(hours=1),
                entry_at=viejo,
                exit_at=viejo + timedelta(hours=1),
            )
            db.add(v)
            db.commit()
            return v.uuid

    uuid_a = _visita_vieja(esc["a_id"], esc["res_a_id"], "Vieja Conjunto A")
    uuid_b = _visita_vieja(esc["b_id"], esc["res_b_id"], "Vieja Conjunto B")

    with SessionLocal() as db:
        assert api.purgar_visitas_antiguas(db, conjunto_id=esc["a_id"]) >= 1
        assert db.query(Visit).filter(Visit.uuid == uuid_a).first() is None
        assert db.query(Visit).filter(Visit.uuid == uuid_b).first() is not None

    uuid_a2 = _visita_vieja(esc["a_id"], esc["res_a_id"], "Vieja Conjunto A 2")
    uuid_b2 = _visita_vieja(esc["b_id"], esc["res_b_id"], "Vieja Conjunto B 2")
    client = TestClient(app)
    login(client, esc["admin_user"], password="claveA123", conjunto=esc["a_code"])
    r = client.post("/api/admin/retencion/ejecutar")
    assert r.status_code == 200
    with SessionLocal() as db:
        assert db.query(Visit).filter(Visit.uuid == uuid_a2).first() is None
        assert db.query(Visit).filter(Visit.uuid == uuid_b2).first() is not None


@pytest.fixture(scope="module")
def plataforma_recuerdo():
    """Dos organizaciones con un conjunto cada una y un superadministrador."""
    sufijo = uuid4().hex[:6]
    with SessionLocal() as db:
        org_a = Organization(name=f"Org Recuerdo A {sufijo}")
        org_b = Organization(name=f"Org Recuerdo B {sufijo}")
        db.add_all([org_a, org_b])
        db.flush()
        con_a = Conjunto(name=f"Conjunto Recuerdo A {sufijo}", code=f"reca{sufijo}", organization_id=org_a.id)
        con_b = Conjunto(name=f"Conjunto Recuerdo B {sufijo}", code=f"recb{sufijo}", organization_id=org_b.id)
        db.add_all([con_a, con_b])
        db.flush()
        superadmin = User(
            username=f"jeferec{sufijo}",
            password_hash=hash_password("claveSuper1"),
            nombres="Súper",
            apellidos="Recuerdo",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add(superadmin)
        db.commit()
        datos = {
            "org_a": org_a.id,
            "org_b": org_b.id,
            "con_a": con_a.id,
            "con_b": con_b.id,
            "usuario": superadmin.username,
            "super_id": superadmin.id,
        }
    try:
        yield datos
    finally:
        _borrar_conjunto(datos["con_a"])
        _borrar_conjunto(datos["con_b"])
        with SessionLocal() as db:
            db.query(Organization).filter(
                Organization.id.in_([datos["org_a"], datos["org_b"]])
            ).delete(synchronize_session=False)
            db.query(User).filter(User.id == datos["super_id"]).delete(synchronize_session=False)
            db.commit()


def _cliente_plataforma(ctx) -> TestClient:
    client = TestClient(app)
    login(client, ctx["usuario"], password="claveSuper1", conjunto=CODIGO_PLATAFORMA)
    return client


def _cookies_plataforma(respuesta) -> list[str]:
    return [
        valor
        for valor in respuesta.headers.get_list("set-cookie")
        if valor.startswith(("vie_plataforma_org=", "vie_plataforma_conjunto="))
    ]


def _detalle_org(html: str, org_id: int) -> str:
    bloque = re.search(rf'<article class="card org-recomendada-banner" data-org="{org_id}"[^>]*>', html)
    assert bloque is not None
    return bloque.group(0)


def _bloque_conjunto(html: str, conjunto_id: int) -> str:
    comienzo = html.index(f'<article class="card conjunto" data-conjunto="{conjunto_id}"')
    return html[comienzo : html.index("</article>", comienzo)]


def test_plataforma_guarda_y_lee_recomendacion(plataforma_recuerdo):
    """El query guarda ambos ids; la visita siguiente los usa y no reescribe cookies."""
    ctx = plataforma_recuerdo
    client = _cliente_plataforma(ctx)

    r = client.get(f"/plataforma?org={ctx['org_a']}&conjunto={ctx['con_a']}")
    assert r.status_code == 200
    cookies = _cookies_plataforma(r)
    cookie_org = next(c for c in cookies if c.startswith("vie_plataforma_org="))
    cookie_conjunto = next(c for c in cookies if c.startswith("vie_plataforma_conjunto="))
    assert cookie_org.split(";")[0] == f"vie_plataforma_org={ctx['org_a']}"
    assert cookie_conjunto.split(";")[0] == f"vie_plataforma_conjunto={ctx['con_a']}"
    for cookie in (cookie_org, cookie_conjunto):
        minusculas = cookie.lower()
        assert "max-age=31536000" in minusculas
        assert "httponly" in minusculas
        assert "samesite=lax" in minusculas
        assert "secure" not in minusculas
    assert f'name="organization_id" value="{ctx["org_a"]}"' in r.text

    r = client.get("/plataforma")
    assert r.status_code == 200
    assert _cookies_plataforma(r) == []
    assert f'name="organization_id" value="{ctx["org_a"]}"' in r.text
    banner = _detalle_org(r.text, ctx["org_a"])
    assert 'data-recomendada="1"' in banner
    assert f'data-conjunto-recomendado="{ctx["con_a"]}"' in banner
    assert ">Recomendada<" in r.text
    assert "Recomendado<" in r.text

    # El detalle SSR de la organización resalta el conjunto recomendado y su alta de admin.
    r_det = client.get(f"/plataforma/organizaciones/{ctx['org_a']}")
    assert r_det.status_code == 200
    bloque_a = _bloque_conjunto(r_det.text, ctx["con_a"])
    assert 'data-recomendado="1"' in bloque_a
    assert f'data-accion="admin" data-conjunto="{ctx["con_a"]}"' in bloque_a


def test_query_gana_sobre_la_cookie(plataforma_recuerdo):
    """?org= y ?conjunto= mandan sobre lo guardado y actualizan la recomendación."""
    ctx = plataforma_recuerdo
    client = _cliente_plataforma(ctx)
    assert client.get(f"/plataforma?org={ctx['org_a']}&conjunto={ctx['con_a']}").status_code == 200

    r = client.get(f"/plataforma?org={ctx['org_b']}&conjunto={ctx['con_b']}")
    assert r.status_code == 200
    assert f'name="organization_id" value="{ctx["org_b"]}"' in r.text
    assert f'name="organization_id" value="{ctx["org_a"]}"' not in r.text
    banner_b = _detalle_org(r.text, ctx["org_b"])
    assert f'data-conjunto-recomendado="{ctx["con_b"]}"' in banner_b
    cookie_org = next(c for c in _cookies_plataforma(r) if c.startswith("vie_plataforma_org="))
    assert cookie_org.split(";")[0] == f"vie_plataforma_org={ctx['org_b']}"

    r = client.get("/plataforma")
    assert 'data-recomendada="1"' in _detalle_org(r.text, ctx["org_b"])
    r_det = client.get(f"/plataforma/organizaciones/{ctx['org_b']}")
    assert 'data-recomendado="1"' in _bloque_conjunto(r_det.text, ctx["con_b"])


def test_ids_invalidos_se_ignoran_sin_romper(plataforma_recuerdo):
    """Un id inexistente o malformado no persiste, no rompe y no borra la cookie."""
    ctx = plataforma_recuerdo
    client = _cliente_plataforma(ctx)

    r = client.get("/plataforma?org=999999999&conjunto=888888888")
    assert r.status_code == 200
    assert _cookies_plataforma(r) == []
    assert 'data-recomendada="1"' not in r.text

    r = client.get("/plataforma?org=abc&conjunto=-1")
    assert r.status_code == 200
    assert _cookies_plataforma(r) == []

    # Un id que ya no existe en la cookie se ignora; la página abre todas.
    client.cookies.set("vie_plataforma_org", "999999999")
    client.cookies.set("vie_plataforma_conjunto", "888888888")
    r = client.get("/plataforma")
    assert r.status_code == 200
    assert 'data-recomendada="1"' not in r.text
    assert 'data-recomendado="1"' not in r.text

    # Un conjunto de otra organización no se guarda junto a la organización pedida.
    client = _cliente_plataforma(ctx)
    r = client.get(f"/plataforma?org={ctx['org_a']}&conjunto={ctx['con_b']}")
    assert r.status_code == 200
    banner = _detalle_org(r.text, ctx["org_a"])
    assert 'data-recomendada="1"' in banner
    assert "data-conjunto-recomendado=" not in banner
    nombres = [c.split("=", 1)[0] for c in _cookies_plataforma(r)]
    assert nombres == ["vie_plataforma_org"]


def test_cookie_secure_con_vie_cookie_secure(plataforma_recuerdo, monkeypatch):
    """Las cookies de plataforma solo llevan Secure cuando el entorno lo pide."""
    ctx = plataforma_recuerdo
    client = _cliente_plataforma(ctx)
    monkeypatch.setenv("VIE_COOKIE_SECURE", "1")
    r = client.get(f"/plataforma?org={ctx['org_a']}&conjunto={ctx['con_a']}")
    cookies = _cookies_plataforma(r)
    assert len(cookies) == 2
    assert all("secure" in cookie.lower() for cookie in cookies)
