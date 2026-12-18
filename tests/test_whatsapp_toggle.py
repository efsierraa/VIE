"""Interruptores de canal por conjunto: WhatsApp apagado por defecto, correo encendido.

La disponibilidad real combina credenciales globales, maestro global y el
interruptor del conjunto; los switches de /admin solo se pueden tocar cuando
el canal está configurado y el maestro está encendido.
"""
import re
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, inspect, text

from conftest import conjunto_test_id, login

from app import integraciones
from app import main as main_mod
from app.auth import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    Conjunto,
    EditLog,
    IntegrationSetting,
    Organization,
    User,
)


def _switch_input(page: str, elemento_id: str) -> str:
    """Etiqueta del interruptor, sin depender del orden de sus atributos."""
    match = re.search(rf'<input[^>]*id="{elemento_id}"[^>]*>', page)
    assert match is not None
    return match.group(0)


def _toggle_input(page: str) -> str:
    return _switch_input(page, "whatsapp-toggle")


def _email_input(page: str) -> str:
    return _switch_input(page, "email-toggle")


def _configurar_correo(habilitado: bool) -> None:
    with SessionLocal() as db:
        integraciones.guardar_smtp(
            db,
            host="smtp.example.com",
            puerto=587,
            usuario="usuario",
            password="clave",
            remitente="avisos@example.com",
            tls=True,
            habilitado=habilitado,
            por="prueba",
        )


def _configurar_whatsapp(habilitado: bool) -> None:
    with SessionLocal() as db:
        integraciones.guardar_whatsapp(
            db,
            sid="AC123",
            token="secreto",
            remitente="+14155238886",
            modo="sandbox",
            plantilla_invitacion_sid="",
            plantilla_paquete_sid="",
            habilitado=habilitado,
            por="prueba",
        )


@pytest.fixture
def integracion_limpia(monkeypatch):
    """Deja la configuración global sin credenciales y restaura lo previo."""
    monkeypatch.setenv("VIE_CREDENTIALS_KEY", "clave-integracion-prueba")
    with SessionLocal() as db:
        existente = db.get(IntegrationSetting, 1)
        original = (
            None
            if existente is None
            else {columna.name: getattr(existente, columna.name) for columna in IntegrationSetting.__table__.columns}
        )
        reg = integraciones.obtener(db)
        reg.public_url = ""
        reg.email_maestro_habilitado = True
        reg.smtp_cifrado = None
        reg.smtp_heredado = False
        reg.whatsapp_maestro_habilitado = False
        reg.twilio_cifrado = None
        reg.twilio_heredado = False
        reg.whatsapp_modo = "sandbox"
        reg.plantilla_invitacion_sid = ""
        reg.plantilla_paquete_sid = ""
        db.commit()
    try:
        yield
    finally:
        with SessionLocal() as db:
            reg = db.get(IntegrationSetting, 1)
            if original is None:
                if reg is not None:
                    db.delete(reg)
                    db.commit()
            else:
                if reg is None:
                    reg = IntegrationSetting(id=1)
                    db.add(reg)
                for campo, valor in original.items():
                    setattr(reg, campo, valor)
                db.commit()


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


@pytest.fixture
def email_apagado():
    """Deja el correo del conjunto de pruebas apagado y restaura el valor previo."""
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        anterior = conjunto.email_habilitado
        ultimo_log = db.query(func.max(EditLog.id)).scalar() or 0
        conjunto.email_habilitado = False
        db.commit()
    yield
    with SessionLocal() as db:
        db.query(EditLog).filter(
            EditLog.entity_type == "conjunto", EditLog.id > ultimo_log
        ).delete(synchronize_session=False)
        conjunto = db.get(Conjunto, conjunto_test_id())
        conjunto.email_habilitado = anterior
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


def test_migracion_agrega_el_correo_encendido(tmp_path, monkeypatch):
    """Una base anterior recibe email_habilitado encendido por defecto."""
    engine = create_engine(f"sqlite:///{tmp_path / 'vie-correo-viejo.db'}")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE conjuntos (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, "
            "code VARCHAR(40) NOT NULL)"
        )
        conn.exec_driver_sql("INSERT INTO conjuntos (name, code) VALUES ('Viejo', 'viejo')")
    monkeypatch.setattr(main_mod, "engine", engine)
    try:
        main_mod._agregar_email_habilitado()
        main_mod._agregar_email_habilitado()  # idempotente
        assert "email_habilitado" in {
            columna["name"] for columna in inspect(engine).get_columns("conjuntos")
        }
        with engine.begin() as conn:
            assert conn.execute(text("SELECT email_habilitado FROM conjuntos")).scalar() in (
                1,
                True,
            )
    finally:
        engine.dispose()


def _guardar_whatsapp_produccion(
    plantilla_invitacion: str, plantilla_paquete: str
) -> None:
    with SessionLocal() as db:
        integraciones.guardar_whatsapp(
            db,
            sid="AC123",
            token="secreto",
            remitente="+14155238886",
            modo="produccion",
            plantilla_invitacion_sid=plantilla_invitacion,
            plantilla_paquete_sid=plantilla_paquete,
            habilitado=True,
            por="prueba",
        )


def test_plataforma_avisa_plantillas_whatsapp_faltantes(
    client, integracion_limpia
):
    username = f"jefe_plantillas_{uuid4().hex[:8]}"
    with SessionLocal() as db:
        db.add(
            User(
                username=username,
                password_hash=hash_password("clave123"),
                nombres="Jefe",
                apellidos="Prueba",
                role=ROLE_SUPERADMIN,
                active=True,
            )
        )
        db.commit()
    try:
        login(client, username, password="clave123", conjunto=CODIGO_PLATAFORMA)
        _guardar_whatsapp_produccion("", "")
        page = client.get("/plataforma").text
        assert "En producción falta la plantilla de invitación y la plantilla de aviso de paquete." in page
        _guardar_whatsapp_produccion("HXINV", "")
        page = client.get("/plataforma").text
        assert "En producción falta la plantilla de aviso de paquete." in page
        _guardar_whatsapp_produccion("HXINV", "HXPAQ")
        page = client.get("/plataforma").text
        assert "En producción falta" not in page
    finally:
        with SessionLocal() as db:
            db.query(User).filter(User.username == username).delete(
                synchronize_session=False
            )
            db.commit()


def test_admin_deshabilita_interruptores_sin_credenciales(
    client, whatsapp_apagado, email_apagado, integracion_limpia
):
    login(client, "admin1")
    page = client.get("/admin").text
    assert "Recordatorios y avisos" in page
    assert "Avisos e invitaciones por WhatsApp (Twilio)" in page
    assert "Avisos e invitaciones por correo" in page
    assert "Sin credenciales o plantillas de WhatsApp: no se enviará." in page
    assert "Sin credenciales SMTP: no se enviará." in page
    assert 'class="switch-pista"' in page
    whatsapp = _toggle_input(page)
    email = _email_input(page)
    assert "disabled" in whatsapp
    assert "disabled" in email
    assert "checked" not in whatsapp
    assert "checked" not in email


def test_admin_deshabilita_interruptores_sin_maestro_global(
    client, whatsapp_apagado, email_apagado, integracion_limpia
):
    _configurar_correo(habilitado=False)
    _configurar_whatsapp(habilitado=False)
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        conjunto.email_habilitado = True
        conjunto.whatsapp_habilitado = True
        db.commit()

    login(client, "admin1")
    page = client.get("/admin").text
    assert "Sin credenciales" not in page
    assert "WhatsApp está desactivado en Plataforma: no se enviará." in page
    assert "El correo está desactivado en Plataforma: no se enviará." in page
    whatsapp = _toggle_input(page)
    email = _email_input(page)
    assert "disabled" in whatsapp
    assert "disabled" in email
    assert "checked" not in whatsapp
    assert "checked" not in email

    # Con el maestro encendido y credenciales configuradas, el switch refleja
    # el valor efectivo del conjunto.
    with SessionLocal() as db:
        reg = db.get(IntegrationSetting, 1)
        reg.email_maestro_habilitado = True
        reg.whatsapp_maestro_habilitado = True
        db.commit()
    page = client.get("/admin").text
    assert "WhatsApp está desactivado en Plataforma: no se enviará." not in page
    assert "El correo está desactivado en Plataforma: no se enviará." not in page
    assert "disabled" not in _toggle_input(page)
    assert "checked" in _toggle_input(page)
    assert "disabled" not in _email_input(page)
    assert "checked" in _email_input(page)


def test_patch_persiste_el_interruptor_y_audita(
    client, whatsapp_apagado, integracion_limpia
):
    _configurar_whatsapp(habilitado=True)
    login(client, "admin1")
    cid = conjunto_test_id()

    page = client.get("/admin").text
    assert "Avisos e invitaciones por WhatsApp (Twilio)" in page
    assert "Sin credenciales de WhatsApp" not in page
    assert "disabled" not in _toggle_input(page)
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
    assert "checked" not in _toggle_input(client.get("/admin").text)

    login(client, "residente1")
    assert client.patch("/api/admin/whatsapp", json={"habilitado": True}).status_code == 403


def test_patch_email_persiste_y_audita(client, email_apagado, integracion_limpia):
    _configurar_correo(habilitado=True)
    login(client, "admin1")
    cid = conjunto_test_id()

    page = client.get("/admin").text
    assert "Avisos e invitaciones por correo" in page
    assert "Sin credenciales de correo" not in page
    assert "disabled" not in _email_input(page)
    assert "checked" not in _email_input(page)
    with SessionLocal() as db:
        assert db.get(Conjunto, cid).email_habilitado is False

    r = client.patch("/api/admin/email", json={"habilitado": True})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "habilitado": True}
    with SessionLocal() as db:
        assert db.get(Conjunto, cid).email_habilitado is True
        fila = (
            db.query(EditLog)
            .filter(EditLog.entity_type == "conjunto", EditLog.entity_uuid == str(cid))
            .order_by(EditLog.id.desc())
            .first()
        )
        assert fila is not None
        assert fila.conjunto_id == cid
        assert fila.editor.username == "admin1"
        assert "Correo habilitado" in fila.cambios
    assert "checked" in _email_input(client.get("/admin").text)

    r = client.patch("/api/admin/email", json={"habilitado": False})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "habilitado": False}
    with SessionLocal() as db:
        assert db.get(Conjunto, cid).email_habilitado is False
    assert "checked" not in _email_input(client.get("/admin").text)

    login(client, "residente1")
    assert client.patch("/api/admin/email", json={"habilitado": True}).status_code == 403


def test_admin_de_otro_conjunto_solo_cambia_el_suyo(
    client, whatsapp_apagado, integracion_limpia
):
    """El endpoint no acepta id: cada admin enciende su propio conjunto."""
    _configurar_whatsapp(habilitado=True)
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
