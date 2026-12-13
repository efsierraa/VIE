"""Interruptor de WhatsApp por conjunto: apagado por defecto, admin propio y UI."""
import re
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, inspect, text

from conftest import conjunto_test_id, login

from app import main as main_mod
from app.auth import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import Conjunto, EditLog, Organization, User


def _toggle_input(page: str) -> str:
    """Etiqueta del interruptor, sin depender del orden de sus atributos."""
    match = re.search(r'<input[^>]*id="whatsapp-toggle"[^>]*>', page)
    assert match is not None
    return match.group(0)


@pytest.fixture
def whatsapp_apagado():
    """Deja el conjunto de pruebas apagado y restaura el valor previo al terminar."""
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        anterior = conjunto.whatsapp_habilitado
        ultimo_log = db.query(func.max(EditLog.id)).scalar() or 0
        conjunto.whatsapp_habilitado = False
        db.commit()
    yield
    with SessionLocal() as db:
        db.query(EditLog).filter(
            EditLog.entity_type == "conjunto", EditLog.id > ultimo_log
        ).delete(synchronize_session=False)
        conjunto = db.get(Conjunto, conjunto_test_id())
        conjunto.whatsapp_habilitado = anterior
        db.commit()


def test_migracion_agrega_el_interruptor_apagado(tmp_path, monkeypatch):
    """Una base anterior a #47 queda con la columna nueva y el valor en False."""
    engine = create_engine(f"sqlite:///{tmp_path / 'vie-viejo.db'}")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE conjuntos (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, "
            "code VARCHAR(40) NOT NULL)"
        )
        conn.exec_driver_sql("INSERT INTO conjuntos (name, code) VALUES ('Viejo', 'viejo')")
    monkeypatch.setattr(main_mod, "engine", engine)
    try:
        main_mod._agregar_whatsapp_habilitado()
        main_mod._agregar_whatsapp_habilitado()  # idempotente
        assert "whatsapp_habilitado" in {
            columna["name"] for columna in inspect(engine).get_columns("conjuntos")
        }
        with engine.begin() as conn:
            assert conn.execute(text("SELECT whatsapp_habilitado FROM conjuntos")).scalar() in (
                0,
                False,
            )
    finally:
        engine.dispose()


def test_patch_persiste_el_interruptor_y_audita(client, whatsapp_apagado):
    login(client, "admin1")
    cid = conjunto_test_id()

    page = client.get("/admin").text
    assert "Recordatorios por WhatsApp (Twilio)" in page
    assert "Sin credenciales: no se enviará." in page
    assert "disabled" in _toggle_input(page)
    assert 'class="switch-pista"' in page
    assert "checked" not in _toggle_input(page)
    with SessionLocal() as db:
        assert db.get(Conjunto, cid).whatsapp_habilitado is False

    r = client.patch("/api/admin/whatsapp", json={"habilitado": True})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "habilitado": True}
    with SessionLocal() as db:
        assert db.get(Conjunto, cid).whatsapp_habilitado is True
        fila = (
            db.query(EditLog)
            .filter(EditLog.entity_type == "conjunto", EditLog.entity_uuid == str(cid))
            .order_by(EditLog.id.desc())
            .first()
        )
        assert fila is not None
        assert fila.conjunto_id == cid
        assert fila.editor.username == "admin1"
        assert "WhatsApp habilitado" in fila.cambios
    assert "checked" in _toggle_input(client.get("/admin").text)

    r = client.patch("/api/admin/whatsapp", json={"habilitado": False})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "habilitado": False}
    with SessionLocal() as db:
        assert db.get(Conjunto, cid).whatsapp_habilitado is False

    login(client, "residente1")
    assert client.patch("/api/admin/whatsapp", json={"habilitado": True}).status_code == 403


def test_admin_de_otro_conjunto_solo_cambia_el_suyo(client, whatsapp_apagado):
    """El endpoint no acepta id: cada admin enciende su propio conjunto."""
    sufijo = uuid4().hex[:8]
    with SessionLocal() as db:
        org = Organization(name=f"Org WhatsApp {sufijo}")
        db.add(org)
        db.flush()
        conjunto = Conjunto(
            organization_id=org.id, name=f"Conjunto WhatsApp {sufijo}", code=f"w{sufijo}"
        )
        db.add(conjunto)
        db.flush()
        admin = User(
            username=f"adminw{sufijo}",
            password_hash=hash_password("clave123"),
            nombres="Admin",
            apellidos="WhatsApp",
            role="admin",
            conjunto_id=conjunto.id,
        )
        db.add(admin)
        db.commit()
        cid, oid, usuario, codigo = conjunto.id, org.id, admin.username, conjunto.code
        assert conjunto.whatsapp_habilitado is False

    with SessionLocal() as db:
        antes = (
            db.query(EditLog)
            .filter(
                EditLog.entity_type == "conjunto",
                EditLog.entity_uuid == str(conjunto_test_id()),
            )
            .count()
        )

    try:
        login(client, usuario, conjunto=codigo)
        r = client.patch("/api/admin/whatsapp", json={"habilitado": True})
        assert r.status_code == 200
        assert r.json() == {"ok": True, "habilitado": True}
        with SessionLocal() as db:
            assert db.get(Conjunto, cid).whatsapp_habilitado is True
            assert db.get(Conjunto, conjunto_test_id()).whatsapp_habilitado is False
            assert (
                db.query(EditLog)
                .filter(EditLog.entity_type == "conjunto", EditLog.entity_uuid == str(cid))
                .count()
                == 1
            )
            assert (
                db.query(EditLog)
                .filter(
                    EditLog.entity_type == "conjunto",
                    EditLog.entity_uuid == str(conjunto_test_id()),
                )
                .count()
                == antes
            )
        # La página del conjunto propio refleja el cambio; la del conjunto de
        # pruebas sigue apagada, aunque el endpoint no recibe un id ajeno.
        assert "checked" in _toggle_input(client.get("/admin").text)
        login(client, "admin1")
        assert "checked" not in _toggle_input(client.get("/admin").text)
    finally:
        with SessionLocal() as db:
            db.query(EditLog).filter(EditLog.conjunto_id == cid).delete(synchronize_session=False)
            db.query(User).filter(User.conjunto_id == cid).delete(synchronize_session=False)
            db.query(Conjunto).filter(Conjunto.id == cid).delete(synchronize_session=False)
            db.query(Organization).filter(Organization.id == oid).delete(synchronize_session=False)
            db.commit()
