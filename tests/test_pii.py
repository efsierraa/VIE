"""Política de PII (#263): cifrado en reposo, HMAC ciego, migración y búsquedas."""
from __future__ import annotations

import hashlib
import io
import logging
from datetime import timedelta
from uuid import uuid4

import openpyxl
import pytest
from sqlalchemy import create_engine, inspect, text

from conftest import conjunto_test_id, crear_cuenta_activa, login
from app import main as main_mod
from app import pii, totp
from app.database import SessionLocal
from app.models import (
    EditLog,
    Feedback,
    Invitation,
    NotificationLog,
    Package,
    PoolAccess,
    User,
    Visit,
)
from app.utils import utcnow

PNG_1X1 = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
PREFIJO = "pii263_"


def _raw(consulta: str, **parametros):
    from app.database import engine

    with engine.connect() as conn:
        return conn.execute(text(consulta), parametros).all()


def _limpiar(prefijo: str = PREFIJO) -> None:
    with SessionLocal() as db:
        usuarios = [u for u in db.query(User).all() if (u.username or "").startswith(prefijo)]
        ids_usuarios = [u.id for u in usuarios]
        paquetes = [p for p in db.query(Package).all() if (p.description or "").startswith(prefijo)]
        ids_paquetes = [p.id for p in paquetes]
        visitas = [v for v in db.query(Visit).all() if (v.visitor_name or "").startswith(prefijo)]
        ids_visitas = [v.id for v in visitas]
        if ids_paquetes:
            db.query(NotificationLog).filter(NotificationLog.package_id.in_(ids_paquetes)).delete(
                synchronize_session=False
            )
            db.query(Package).filter(Package.id.in_(ids_paquetes)).delete(synchronize_session=False)
        if ids_visitas:
            db.query(Visit).filter(Visit.id.in_(ids_visitas)).delete(synchronize_session=False)
        piscina = [
            f.id for f in db.query(PoolAccess).all()
            if (f.menor_nombre or "").startswith(prefijo)
            or (f.invitado_nombre or "").startswith(prefijo)
        ]
        if piscina:
            db.query(PoolAccess).filter(PoolAccess.id.in_(piscina)).delete(synchronize_session=False)
        feedbacks = [
            f.id for f in db.query(Feedback).all()
            if (f.title or "").startswith(prefijo)
        ]
        if feedbacks:
            db.query(Feedback).filter(Feedback.id.in_(feedbacks)).delete(synchronize_session=False)
        if ids_usuarios:
            db.query(EditLog).filter(EditLog.editor_id.in_(ids_usuarios)).delete(
                synchronize_session=False
            )
            db.query(Invitation).filter(Invitation.user_id.in_(ids_usuarios)).delete(
                synchronize_session=False
            )
            db.query(User).filter(User.id.in_(ids_usuarios)).delete(synchronize_session=False)
        db.commit()


@pytest.fixture(autouse=True)
def _aislar():
    _limpiar()
    yield
    _limpiar()


def _residente(prefix: str = PREFIJO) -> int:
    return crear_cuenta_activa(
        f"{prefix}res",
        nombres="Residenta Pii",
        apellidos="Prueba",
        role="residente",
        tower="77",
        apartment="7701",
    )


# --- Capa común -------------------------------------------------------------


def test_cifrado_hmac_ida_vuelta_y_formato(monkeypatch):
    monkeypatch.setenv("VIE_PII_KEY", "clave-pii-prueba")
    monkeypatch.delenv("VIE_PII_KEY_PREVIA", raising=False)
    token = pii.cifrar_texto("Ana Pérez")
    assert token.startswith("enc:v1:")
    assert token.count("enc:v1:") == 1
    assert pii.descifrar_texto(token) == "Ana Pérez"
    # No se cifra dos veces.
    assert pii.cifrar_texto(token) == token
    assert pii.descifrar_texto("legado en claro") == "legado en claro"
    assert pii.cifrar_texto("") == ""

    cifrado_bytes = pii.cifrar_bytes(b"\xff\xd8jpeg")
    assert cifrado_bytes.startswith(b"enc:v1:")
    assert pii.descifrar_bytes(cifrado_bytes) == b"\xff\xd8jpeg"
    assert pii.cifrar_bytes(cifrado_bytes) == cifrado_bytes

    assert pii.hmac_campo("username", " Ana ") == pii.hmac_campo("username", "ana")
    assert pii.hmac_campo("celular", "(300) 123-4567") == pii.hmac_campo("celular", "3001234567")
    assert pii.hmac_campo("documento", "1.020.304.050") == pii.hmac_campo("documento", "1020304050")
    assert pii.hmac_campo("username", "ana") != pii.hmac_campo("username", "otro")
    assert pii.hmac_campo("username", "ana") != hashlib.sha256(b"ana").hexdigest()
    assert pii.hmac_campo("username", None) is None
    assert pii.hmac_campo("username", "   ") == pii.hmac_campo("username", "")
    assert pii.hmac_campo("celular", "---") == pii.hmac_campo("celular", "")

    redactado = pii.redactar_pii(
        "usuario=ana correo=ana@example.com celular=3001234567 cambios: nombre: 'Ana'"
    )
    assert "ana@example.com" not in redactado
    assert "3001234567" not in redactado
    assert "usuario=ana" not in redactado


def test_texto_con_prefijo_literal_se_cifra_y_se_recupera(monkeypatch):
    from app.pii import PiiText

    monkeypatch.setenv("VIE_PII_KEY", "clave-pii-prueba")
    monkeypatch.delenv("VIE_PII_KEY_PREVIA", raising=False)
    literal = "enc:v1:no-es-un-token"
    guardado = pii.cifrar_texto(literal)
    assert guardado != literal
    assert guardado.startswith("enc:v1:")
    assert pii.descifrar_texto(guardado) == literal
    assert pii.cifrar_texto(guardado) == guardado

    en_columna = PiiText().process_bind_param(literal, None)
    assert en_columna != literal
    assert pii.descifrar_texto(en_columna) == literal

    no_ascii = "enc:v1:ñandú"
    with pytest.raises(pii.PiiDescifradoError):
        pii.descifrar_texto(no_ascii)
    guardado_no_ascii = pii.cifrar_texto(no_ascii)
    assert pii.descifrar_texto(guardado_no_ascii) == no_ascii


def test_token_de_clave_retirada_no_se_recifra(monkeypatch):
    monkeypatch.setenv("VIE_PII_KEY", "clave-vieja")
    monkeypatch.delenv("VIE_PII_KEY_PREVIA", raising=False)
    token = pii.cifrar_texto("dato sensible")
    monkeypatch.setenv("VIE_PII_KEY", "clave-nueva")
    with pytest.raises(pii.PiiDescifradoError):
        pii.cifrar_texto(token)
    monkeypatch.setenv("VIE_PII_KEY_PREVIA", "clave-vieja")
    assert pii.descifrar_texto(token) == "dato sensible"
    assert pii.cifrar_texto(token) == token


def test_clave_ausente_deriva_y_clave_incorrecta_falla(monkeypatch):
    monkeypatch.delenv("VIE_PII_KEY", raising=False)
    monkeypatch.delenv("VIE_PII_KEY_PREVIA", raising=False)
    monkeypatch.delenv("VIE_SECRET", raising=False)
    monkeypatch.delenv("VIE_DEV", raising=False)
    with pytest.raises(pii.PiiDescifradoError):
        pii.hmac_campo("username", "ana")
    monkeypatch.setenv("VIE_DEV", "1")
    assert pii.descifrar_texto(pii.cifrar_texto("dato")) == "dato"
    monkeypatch.delenv("VIE_DEV", raising=False)
    monkeypatch.setenv("VIE_SECRET", "secreto-legado-vie")
    token_legado = pii.cifrar_texto("dato")
    assert pii.descifrar_texto(token_legado) == "dato"

    monkeypatch.setenv("VIE_PII_KEY", "clave-nueva")
    # Sin VIE_PII_KEY_PREVIA, VIE_SECRET actúa como clave previa implícita.
    assert pii.descifrar_texto(token_legado) == "dato"
    token_nuevo = pii.cifrar_texto("dato")
    monkeypatch.setenv("VIE_PII_KEY", "clave-equivocada")
    with pytest.raises(pii.PiiDescifradoError):
        pii.descifrar_texto(token_nuevo)

    monkeypatch.setenv("VIE_PII_KEY_PREVIA", "clave-nueva")
    assert pii.descifrar_texto(token_nuevo) == "dato"
    rotado = pii.recifrar_texto(token_nuevo)
    assert rotado != token_nuevo
    assert pii.descifrar_texto(rotado) == "dato"
    assert pii.recifrar_texto(rotado) == rotado  # idempotente con la clave actual


# --- Modelos, reposo y búsquedas -------------------------------------------


def test_rotacion_hmac_acepta_hash_y_cifrado_previos(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.database import Base
    from app.models import Conjunto, Organization, User

    monkeypatch.setenv("VIE_PII_KEY", "clave-anterior")
    monkeypatch.delenv("VIE_PII_KEY_PREVIA", raising=False)
    motor = create_engine("sqlite://")
    Base.metadata.create_all(motor)
    fabrica = sessionmaker(bind=motor)
    with fabrica() as db:
        org = Organization(name="Org rotación")
        conjunto = Conjunto(name="Conjunto rotación", code="rot263", organization=org)
        db.add_all([org, conjunto])
        db.flush()
        db.add(
            User(
                username="rot263_user",
                password_hash="x",
                nombres="Ana",
                apellidos="Pérez",
                role="residente",
                conjunto_id=conjunto.id,
            )
        )
        db.commit()
    monkeypatch.setenv("VIE_PII_KEY", "clave-nueva")
    monkeypatch.setenv("VIE_PII_KEY_PREVIA", "clave-anterior")
    with fabrica() as db:
        usuario = db.query(User).filter(User.username == "rot263_user").one()
        assert usuario.username == "rot263_user"
    motor.dispose()


def test_modelos_cifran_en_reposo_y_buscan_por_campos_hmac():
    username = f"{PREFIJO}user"
    email = f"{username}@example.com"
    celular = "3001234567"
    documento = "1020304050"
    uid = crear_cuenta_activa(
        username,
        nombres="Lucía",
        apellidos="Gómez",
        celular=celular,
        email=email,
        tower="9",
        apartment="901",
    )
    with SessionLocal() as db:
        usuario = db.get(User, uid)
        usuario.totp_secret = totp.generar_secreto()
        visita_uuid = str(uuid4())
        paquete_uuid = str(uuid4())
        visita = Visit(
                conjunto_id=conjunto_test_id(),
                uuid=visita_uuid,
                visitor_name=f"{PREFIJO} Visitante",
                visitor_nombres=f"{PREFIJO} Visitante",
                visitor_apellidos="Prueba",
                visitor_celular="3112223344",
                subject=f"{PREFIJO} asunto privado",
                id_number=documento,
                visitor_role="visitante",
                resident_id=uid,
                tower="9",
                apartment="901",
                status="pendiente",
                expires_at=utcnow() + timedelta(hours=4),
            )
        db.add(visita)
        paquete = Package(
                conjunto_id=conjunto_test_id(),
                uuid=paquete_uuid,
                resident_id=uid,
                description=f"{PREFIJO} caja roja",
                tercero=True,
                nombre_tercero=f"{PREFIJO} Destinatario",
                tercero_nombres=f"{PREFIJO} Destinatario",
                tercero_apellidos="Prueba",
                tercero_celular="3223334455",
                cedula_tercero="99887766",
                recibido_por=f"{PREFIJO} Portero",
                tower="9",
                apartment="901",
                status="en_porteria",
                photo=b"\xff\xd8\xff\xe0foto",
                photo_mime="image/jpeg",
            )
        db.add(paquete)
        piscina = PoolAccess(
                conjunto_id=conjunto_test_id(),
                persona_tipo="invitado",
                resident_id=uid,
                invitado_nombre=f"{PREFIJO} Invitado",
                tower="9",
                apartment="901",
            )
        db.add(piscina)
        db.flush()
        notificacion = NotificationLog(
            package_id=paquete.id,
            canal="email",
            destinatario=email,
            estado="error",
            error=f"fallo {email}",
            clave_unica=f"{paquete.id}:email:2026-01-01",
        )
        db.add(notificacion)
        feedback = Feedback(
                uuid=str(uuid4()),
                conjunto_id=conjunto_test_id(),
                user_id=uid,
                username=username,
                role="residente",
                kind="error",
                title=f"{PREFIJO} título",
                description=f"{PREFIJO} descripción privada",
                page_url="/residente?celular=3001234567",
                error="error con ana@example.com",
            )
        db.add(feedback)
        edicion = EditLog(
            conjunto_id=conjunto_test_id(),
            entity_type="usuario",
            entity_uuid=username,
            editor_id=uid,
            cambios=f"nombres: 'Lucía' → '{PREFIJO} Otra'",
        )
        db.add(edicion)
        db.commit()
        ids_filas = {
            "visits": visita.id,
            "packages": paquete.id,
            "pool_access": piscina.id,
            "notification_logs": notificacion.id,
            "feedback": feedback.id,
            "edit_logs": edicion.id,
        }

    filas = _raw(
        "SELECT username, nombres, apellidos, celular, email, tower, apartment, "
        "totp_secret, username_hash, email_hash, celular_hash FROM users WHERE id = :id",
        id=uid,
    )
    fila = filas[0]
    for valor in fila[:8]:
        assert str(valor).startswith("enc:v1:")
    for valor in (username, "Lucía", "Gómez", celular, email):
        assert valor not in " ".join(str(v) for v in fila)
    assert str(fila[6]).startswith("enc:v1:")  # apartment
    assert all(len(str(v)) == 64 for v in fila[8:])

    for tabla, columnas, secretos in (
        (
            "visits",
            "visitor_name, visitor_celular, subject, id_number, tower, apartment",
            [f"{PREFIJO} Visitante", "3112223344", f"{PREFIJO} asunto privado", documento],
        ),
        (
            "packages",
            "description, nombre_tercero, tercero_nombres, tercero_apellidos, "
            "tercero_celular, cedula_tercero, recibido_por, tower, apartment, photo",
            [
                f"{PREFIJO} caja roja",
                f"{PREFIJO} Destinatario",
                "3223334455",
                "99887766",
                f"{PREFIJO} Portero",
            ],
        ),
        (
            "pool_access",
            "menor_nombre, invitado_nombre, tower, apartment",
            [f"{PREFIJO} Invitado"],
        ),
        (
            "notification_logs",
            "destinatario, error",
            [email],
        ),
        (
            "feedback",
            "username, title, description, page_url, error",
            [username, f"{PREFIJO} título", f"{PREFIJO} descripción privada", "ana@example.com"],
        ),
        (
            "edit_logs",
            "cambios",
            [f"{PREFIJO} Otra", "Lucía"],
        ),
    ):
        raw = _raw(
            f"SELECT {columnas} FROM {tabla} WHERE id = :id",
            id=ids_filas[tabla],
        )
        fila_raw = raw[0]
        texto = " ".join(str(v) for v in fila_raw)
        for secreto in secretos:
            assert secreto not in texto
            if tabla == "packages":
                assert bytes(fila_raw[-1]).startswith(b"enc:v1:")
            elif tabla == "pool_access":
                assert str(fila_raw[1]).startswith("enc:v1:")
            else:
                assert str(fila_raw[0]).startswith("enc:v1:")

    with SessionLocal() as db:
        assert db.query(User).filter(User.username == username).one().id == uid
        assert db.query(User).filter(User.username == username, User.email == email).one().id == uid
        assert (
            db.query(User)
            .filter(User.username == username, User.celular == "(300) 123-4567")
            .one()
            .id
            == uid
        )
        assert (
            db.query(User)
            .filter(User.username == username, User.nombres == "Lucia")
            .one()
            .id
            == uid
        )
        assert (
            db.query(Visit)
            .filter(Visit.uuid == visita_uuid, Visit.id_number == "1.020.304.050")
            .one()
            .id_number
            == documento
        )
        assert (
            db.query(Package)
            .filter(Package.uuid == paquete_uuid, Package.cedula_tercero == "99.887.766")
            .one()
            .description
        )
        assert (
            db.query(Package)
            .filter(Package.description == f"{PREFIJO} CAJA ROJA")
            .one()
            .uuid
            == paquete_uuid
        )
        assert (
            db.query(PoolAccess)
            .filter(PoolAccess.invitado_nombre == f"{PREFIJO} invitado")
            .one()
        )
        assert db.get(User, uid).totp_secret
        assert totp.verificar(
            db.get(User, uid).totp_secret,
            totp._codigo(
                db.get(User, uid).totp_secret,
                int(__import__("time").time() // totp.PASO),
            ),
        )


# --- Migración --------------------------------------------------------------


def test_migracion_pii_legada_idempotente_y_base_vacia(tmp_path, monkeypatch):
    motor = create_engine(f"sqlite:///{tmp_path / 'legado.db'}")
    ddl = [
        "CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, nombres TEXT, apellidos TEXT, "
        "celular TEXT, email TEXT, tower TEXT, apartment TEXT, full_name TEXT, totp_secret TEXT)",
        "CREATE TABLE visits (id INTEGER PRIMARY KEY, visitor_name TEXT, visitor_nombres TEXT, "
        "visitor_apellidos TEXT, visitor_celular TEXT, visitor_email TEXT, subject TEXT, "
        "id_number TEXT, visitor_role_otro TEXT, tower TEXT, apartment TEXT)",
        "CREATE TABLE packages (id INTEGER PRIMARY KEY, description TEXT, tower TEXT, apartment TEXT, "
        "nombre_tercero TEXT, tercero_nombres TEXT, tercero_apellidos TEXT, tercero_celular TEXT, "
        "tercero_email TEXT, cedula_tercero TEXT, recibido_por TEXT, photo BLOB)",
        "CREATE TABLE pool_access (id INTEGER PRIMARY KEY, menor_nombre TEXT, invitado_nombre TEXT, "
        "tower TEXT, apartment TEXT)",
        "CREATE TABLE notification_logs (id INTEGER PRIMARY KEY, destinatario TEXT, error TEXT)",
        "CREATE TABLE edit_logs (id INTEGER PRIMARY KEY, cambios TEXT)",
        "CREATE TABLE feedback (id INTEGER PRIMARY KEY, username TEXT, title TEXT, description TEXT, "
        "page_url TEXT, error TEXT)",
        "CREATE TABLE feedback_attachments (id INTEGER PRIMARY KEY, filename TEXT)",
    ]
    with motor.begin() as conn:
        for sentencia in ddl:
            conn.exec_driver_sql(sentencia)
        conn.execute(
            text(
                "INSERT INTO users (id, username, nombres, apellidos, celular, email, tower, apartment) "
                "VALUES (1, 'legacy', 'Ana', 'Pérez', '3001234567', 'ana@example.com', '1', '101')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO visits (id, visitor_name, visitor_celular, subject, id_number) "
                "VALUES (1, 'Visitante Legacy', '3112223344', 'Asunto', '1020304050')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO packages (id, description, nombre_tercero, tercero_celular, "
                "cedula_tercero, recibido_por, photo) VALUES (1, 'Caja legacy', 'Tercero Legacy', "
                "'3223334455', '99887766', 'Portero', :foto)"
            ),
            {"foto": b"\xff\xd8\xff\xe0"},
        )
        conn.execute(
            text(
                "INSERT INTO pool_access (id, menor_nombre, invitado_nombre) "
                "VALUES (1, 'Niño Legacy', 'Invitado Legacy')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO notification_logs (id, destinatario, error) "
                "VALUES (1, 'ana@example.com', 'fallo ana@example.com')"
            )
        )
        conn.execute(
            text("INSERT INTO edit_logs (id, cambios) VALUES (1, 'nombres: Ana → Bea')")
        )
        conn.execute(
            text(
                "INSERT INTO feedback (id, username, title, description, page_url, error) "
                "VALUES (1, 'legacy', 'Título', 'Descripción', '/x', 'error')"
            )
        )
        conn.execute(text("INSERT INTO feedback_attachments (id, filename) VALUES (1, 'captura.png')"))

    monkeypatch.setattr(main_mod, "engine", motor)
    try:
        main_mod._migrar_pii()
        with motor.begin() as conn:
            usuario = conn.execute(text("SELECT username, nombres, username_hash FROM users WHERE id=1")).one()
            assert usuario[0].startswith("enc:v1:")
            assert pii.descifrar_texto(usuario[0]) == "legacy"
            assert pii.descifrar_texto(usuario[1]) == "Ana"
            assert usuario[2] == pii.hmac_campo("username", "legacy")
            visita = conn.execute(text("SELECT visitor_name, id_number, id_number_hash FROM visits WHERE id=1")).one()
            assert pii.descifrar_texto(visita[0]) == "Visitante Legacy"
            assert visita[2] == pii.hmac_campo("documento", "1020304050")
            paquete = conn.execute(text("SELECT description, photo, description_hash FROM packages WHERE id=1")).one()
            assert pii.descifrar_texto(paquete[0]) == "Caja legacy"
            assert bytes(paquete[1]).startswith(b"enc:v1:")
            assert pii.descifrar_bytes(paquete[1]) == b"\xff\xd8\xff\xe0"
            assert paquete[2] == pii.hmac_campo("description", "Caja legacy")
            piscina = conn.execute(text("SELECT menor_nombre, menor_nombre_hash FROM pool_access WHERE id=1")).one()
            assert pii.descifrar_texto(piscina[0]) == "Niño Legacy"
            assert piscina[1] == pii.hmac_campo("nombre", "Niño Legacy")
            columnas = {c["name"] for c in inspect(motor).get_columns("users")}
            assert {"username_hash", "email_hash", "celular_hash"} <= columnas
            antes = conn.execute(text("SELECT username, nombres FROM users WHERE id=1")).one()

        main_mod._migrar_pii()
        with motor.begin() as conn:
            despues = conn.execute(text("SELECT username, nombres FROM users WHERE id=1")).one()
            assert tuple(antes) == tuple(despues)  # no se cifra dos veces

        vacio = create_engine(f"sqlite:///{tmp_path / 'vacio.db'}")
        with vacio.begin() as conn:
            for sentencia in ddl:
                conn.exec_driver_sql(sentencia)
        monkeypatch.setattr(main_mod, "engine", vacio)
        main_mod._migrar_pii()
        main_mod._migrar_pii()
        assert "username_hash" in {c["name"] for c in inspect(vacio).get_columns("users")}
        vacio.dispose()
    finally:
        motor.dispose()


# --- Búsqueda, exportación, logs y flujos ----------------------------------


def test_busqueda_ui_con_datos_cifrados(client):
    crear_cuenta_activa(
        f"{PREFIJO}zeta",
        nombres="Zeta",
        apellidos="Busca263",
        role="residente",
        tower="77",
        apartment="7702",
    )
    crear_cuenta_activa(
        f"{PREFIJO}alfa",
        nombres="Alfa",
        apellidos="Busca263",
        role="residente",
        tower="77",
        apartment="7701",
    )
    login(client, "guarda1")
    r = client.get("/api/residentes", params={"q": "77 7701"})
    assert r.status_code == 200
    assert [x["username"] for x in r.json()["residentes"]] == [f"{PREFIJO}alfa"]
    r = client.get("/api/residentes", params={"q": "Busca263"})
    assert r.status_code == 200
    assert [x["apartment"] for x in r.json()["residentes"]][:2] == ["7701", "7702"]

    residente_id = _residente(f"{PREFIJO}busq")
    with SessionLocal() as db:
        paquete = Package(
            conjunto_id=conjunto_test_id(),
            uuid=str(uuid4()),
            short_code="PII263",
            resident_id=residente_id,
            description=f"{PREFIJO} paquete buscable",
            tercero=True,
            nombre_tercero=f"{PREFIJO} Buscado",
            tercero_celular="3223334455",
            tower="9",
            apartment="901",
            status="en_porteria",
        )
        db.add(paquete)
        db.commit()
        pkg_uuid = paquete.uuid

    r = client.get("/api/packages/terceros", params={"q": "322333"})
    assert r.status_code == 200
    assert [p["uuid"] for p in r.json()["paquetes"]] == [pkg_uuid]
    r = client.get("/api/packages/terceros", params={"q": "PII263"})
    assert r.status_code == 200
    assert r.json()["paquetes"][0]["uuid"] == pkg_uuid
    r = client.get("/api/packages/terceros", params={"q": "paquete buscable"})
    assert r.status_code == 200
    assert [p["uuid"] for p in r.json()["paquetes"]] == [pkg_uuid]

    login(client, "admin1")
    r = client.get("/admin/cuentas", params={"q": f"{PREFIJO}alfa"})
    assert r.status_code == 200 and "Alfa" in r.text
    r = client.get("/admin/historial", params={"tipo": "paquetes", "q": "paquete buscable"})
    assert r.status_code == 200 and f"{PREFIJO} Buscado" in r.text


def test_exportacion_descifra_solo_para_admin(client):
    rid = _residente(f"{PREFIJO}exp")
    with SessionLocal() as db:
        v = Visit(
            conjunto_id=conjunto_test_id(),
            uuid=str(uuid4()),
            short_code="PIIEXP",
            visitor_name=f"{PREFIJO} Visitante Export",
            visitor_nombres=f"{PREFIJO} Visitante",
            visitor_apellidos="Export",
            visitor_celular="3115556677",
            subject=f"{PREFIJO} asunto export",
            visitor_role="visitante",
            resident_id=rid,
            tower="9",
            apartment="901",
            status="dentro",
            created_at=utcnow(),
            expires_at=utcnow() + timedelta(hours=4),
            entry_at=utcnow(),
        )
        db.add(v)
        db.add(
            Package(
                conjunto_id=conjunto_test_id(),
                uuid=str(uuid4()),
                resident_id=rid,
                description=f"{PREFIJO} paquete export",
                tercero=True,
                nombre_tercero=f"{PREFIJO} Tercero Export",
                tercero_nombres=f"{PREFIJO} Tercero",
                tercero_apellidos="Export",
                tercero_celular="3227778899",
                tower="9",
                apartment="901",
                status="en_porteria",
            )
        )
        db.commit()

    login(client, "admin1")
    r = client.get("/admin/exportar", params={"ingresos": "1", "paquetes": "1"})
    assert r.status_code == 200
    libro = openpyxl.load_workbook(io.BytesIO(r.content))
    celdas = " ".join(
        str(c.value)
        for hoja in libro.worksheets
        for fila in hoja.iter_rows()
        for c in fila
        if c.value is not None
    )
    assert f"{PREFIJO} Visitante Export" in celdas
    assert "3115556677" in celdas
    assert f"{PREFIJO} Tercero Export" in celdas

    login(client, "guarda1")
    r = client.get("/admin/exportar", params={"ingresos": "1", "paquetes": "1"})
    assert r.status_code == 403
    login(client, "residente1")
    r = client.get("/admin/exportar", params={"ingresos": "1", "paquetes": "1"})
    assert r.status_code == 403


def test_detalle_error_de_notificacion_no_filtra_destinatario():
    import smtplib

    from app import recordatorios

    exc = smtplib.SMTPRecipientsRefused({"ana@example.com": (550, b"rechazado")})
    detalle = recordatorios.detalle_error(exc)
    assert "ana@example.com" not in detalle


def test_logs_redactan_pii(client):
    username = f"{PREFIJO}log"
    crear_cuenta_activa(
        username,
        nombres="Log",
        apellidos="Prueba",
        role="residente",
        tower="9",
        apartment="901",
    )
    crear_cuenta_activa(
        f"{PREFIJO}pisc",
        nombres="Piscina",
        apellidos="Prueba",
        role="piscina",
    )
    registros = []

    class Manejador(logging.Handler):
        def emit(self, record):
            registros.append(record.getMessage())

    logger = logging.getLogger("vie")
    manejador = Manejador()
    logger.addHandler(manejador)
    try:
        client.post(
            "/login",
            data={"conjunto": "test", "username": username, "password": "mala-clave"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        login(client, f"{PREFIJO}pisc")
        rid = _residente(f"{PREFIJO}piscres")
        r = client.post(
            "/api/piscina/ingreso-invitado",
            json={
                "nombres": f"{PREFIJO} Invasor",
                "apellidos": "Privado",
                "padrino_id": rid,
                "ninos": [],
            },
        )
        assert r.status_code == 200
    finally:
        logger.removeHandler(manejador)
    texto = "\n".join(registros)
    assert username not in texto
    assert f"{PREFIJO} Invasor" not in texto
    assert "Privado" not in texto


def test_invitacion_hmac_y_2fa_siguen_funcionando(client):
    username = f"{PREFIJO}inv"
    login(client, "admin1")
    r = client.post(
        "/api/users",
        json={
            "nombres": "Invitada",
            "apellidos": "Prueba",
            "username": username,
            "role": "residente",
            "tower": "9",
            "apartment": "901",
            "celular": "3001234567",
            "email": f"{username}@example.com",
        },
    )
    assert r.status_code == 200, r.text
    url = r.json()["invitacion_url"]
    token = url.rsplit("/", 1)[-1]
    with SessionLocal() as db:
        usuario = db.query(User).filter(User.username == username).one()
        inv = db.query(Invitation).filter(Invitation.user_id == usuario.id).one()
        assert inv.token_hash.startswith("hmac:v1:")
        assert token not in inv.token_hash
        assert len(inv.token_hash) == len("hmac:v1:") + 64
        uid = usuario.id
    r = client.get(f"/invitacion/{token}")
    assert r.status_code == 200
    r = client.post(
        f"/invitacion/{token}",
        data={"clave": "claveNueva123", "repetir": "claveNueva123"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    login(client, username, password="claveNueva123")

    with SessionLocal() as db:
        usuario = db.get(User, uid)
        usuario.totp_secret = totp.generar_secreto()
        usuario.totp_enabled = True
        db.commit()
        secreto = usuario.totp_secret
    raw = _raw("SELECT totp_secret FROM users WHERE id = :id", id=uid)[0][0]
    assert raw.startswith("enc:v1:")
    assert secreto not in raw
    import time

    codigo = totp._codigo(secreto, int(time.time() // totp.PASO))
    assert totp.verificar(secreto, codigo)


def test_foto_paquete_cifrada_ida_y_vuelta(client):
    rid = _residente(f"{PREFIJO}foto")
    login(client, "guarda1")
    r = client.post(
        "/api/packages",
        json={
            "resident_id": rid,
            "description": f"{PREFIJO} paquete con foto",
            "photo_b64": PNG_1X1,
        },
    )
    assert r.status_code == 200, r.text
    paquete = r.json()["package"]
    raw = _raw("SELECT photo, description FROM packages WHERE uuid = :u", u=paquete["uuid"])[0]
    assert bytes(raw[0]).startswith(b"enc:v1:")
    assert b"\xff\xd8" not in bytes(raw[0])
    assert str(raw[1]).startswith("enc:v1:")
    r = client.get(f"/api/packages/{paquete['uuid']}/foto")
    assert r.status_code == 200
    assert r.content[:2] == b"\xff\xd8"
    assert b"enc:v1:" not in r.content
