"""Pase de visita por correo SMTP y alineación de pases de paquete (#334).

Todo determinista y sin red: adaptadores falsos, SMTP capturador y bases
aisladas. Cubre PII cifrada, migración idempotente, regla de al menos un
contacto, permisos por rol, reenvío al contacto guardado, límites en memoria,
contenido del correo y reenvío manual de paquetes.
"""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, text

from conftest import conjunto_test_id, crear_cuenta_activa, login

from app import i18n, limitador, main as main_mod, pii, recordatorios
from app.auth import hash_password
from app.database import SessionLocal, engine
from app.models import (
    CODIGO_PLATAFORMA,
    Conjunto,
    DocumentEvidencePhoto,
    EditLog,
    NotificationLog,
    Package,
    User,
    Visit,
)
from app.paises import zona_horaria_efectiva

FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
PNG = b"\x89PNG\r\n\x1a\n"


class CorreoFalso:
    habilitado_global = True
    configurado = True
    modo = "sandbox"
    soporta_imagenes = True
    soporta_aviso_completo = True

    def __init__(self):
        self.envios = []
        self.aviso_envios = []
        self.falla = False

    async def enviar(self, destinatario, asunto, texto):
        if self.falla:
            raise RuntimeError("smtp caido")
        self.envios.append((destinatario, asunto, texto))

    async def enviar_aviso(
        self, destinatario, asunto, texto, *, html=None, imagenes=None
    ):
        if self.falla:
            raise RuntimeError("smtp caido")
        self.aviso_envios.append(
            {
                "destinatario": destinatario,
                "asunto": asunto,
                "texto": texto,
                "html": html,
                "imagenes": imagenes,
            }
        )


class WhatsAppFalso:
    habilitado_global = True
    configurado = False
    configurado_paquete = False
    modo = "sandbox"
    soporta_imagenes = False
    soporta_aviso_completo = True

    async def enviar(self, destinatario, asunto, texto):
        raise AssertionError("WhatsApp no debe usarse en estas pruebas")


@pytest.fixture(autouse=True)
def _sin_red(monkeypatch):
    def red_prohibida(*args, **kwargs):
        raise AssertionError("la prueba no debe abrir red")

    monkeypatch.setattr(recordatorios, "urlopen", red_prohibida)
    monkeypatch.setattr(recordatorios.smtplib, "SMTP", red_prohibida)
    limitador.reiniciar()
    yield
    limitador.reiniciar()


@pytest.fixture
def correo(monkeypatch):
    falso = CorreoFalso()
    whatsapp = WhatsAppFalso()
    monkeypatch.setattr(
        recordatorios,
        "adaptadores_actuales",
        lambda *args, **kwargs: {
            recordatorios.CANAL_EMAIL: falso,
            recordatorios.CANAL_WHATSAPP: whatsapp,
        },
    )
    return falso


@pytest.fixture
def estado_conjunto():
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        original = {
            "email_habilitado": conjunto.email_habilitado,
            "whatsapp_habilitado": conjunto.whatsapp_habilitado,
            "formato_codigo": conjunto.formato_codigo,
        }

    def aplicar(**campos):
        with SessionLocal() as db:
            conjunto = db.get(Conjunto, conjunto_test_id())
            for campo, valor in campos.items():
                setattr(conjunto, campo, valor)
            db.commit()

    aplicar.original = original
    yield aplicar
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        for campo, valor in original.items():
            setattr(conjunto, campo, valor)
        db.commit()


@pytest.fixture
def control():
    """Borra al terminar las visitas, paquetes, usuarios y ediciones creadas."""
    with SessionLocal() as db:
        marcas = (
            db.query(func.max(Visit.id)).scalar() or 0,
            db.query(func.max(Package.id)).scalar() or 0,
            db.query(func.max(User.id)).scalar() or 0,
        )
    yield
    with SessionLocal() as db:
        visitas = [
            fila[0]
            for fila in db.query(Visit.uuid).filter(Visit.id > marcas[0]).all()
        ]
        paquetes = [
            fila[0]
            for fila in db.query(Package.uuid).filter(Package.id > marcas[1]).all()
        ]
        paquete_ids = [
            fila[0]
            for fila in db.query(Package.id).filter(Package.id > marcas[1]).all()
        ]
        if paquete_ids:
            db.query(NotificationLog).filter(
                NotificationLog.package_id.in_(paquete_ids)
            ).delete(synchronize_session=False)
        entidades = visitas + paquetes
        if entidades:
            db.query(DocumentEvidencePhoto).filter(
                DocumentEvidencePhoto.entity_uuid.in_(entidades)
            ).delete(synchronize_session=False)
            db.query(EditLog).filter(
                EditLog.entity_uuid.in_(entidades)
            ).delete(synchronize_session=False)
        db.query(Package).filter(Package.id > marcas[1]).delete(
            synchronize_session=False
        )
        db.query(Visit).filter(Visit.id > marcas[0]).delete(
            synchronize_session=False
        )
        db.query(EditLog).filter(EditLog.editor_id > marcas[2]).delete(
            synchronize_session=False
        )
        db.query(User).filter(User.id > marcas[2]).delete(
            synchronize_session=False
        )
        db.commit()


def _id_usuario(username: str) -> int:
    with SessionLocal() as db:
        return db.query(User).filter(User.username == username).one().id


def _crear_visita(client, **extra):
    cuerpo = {
        "visitor_nombres": "Visitante",
        "visitor_apellidos": "Prueba",
        "subject": "visita familiar",
        "visitor_role": "visitante",
        "hours": 4,
    }
    cuerpo.update(extra)
    return client.post("/api/visits", json=cuerpo)


def _crear_manual(client, **extra):
    cuerpo = {
        "id_number": "1020304050",
        "id_tipo": "CC",
        "id_foto_b64": FOTO,
        "visitor_nombres": "Manual",
        "visitor_apellidos": "Prueba",
        "subject": "ingreso manual",
        "visitor_role": "visitante",
        "tower": "2",
        "apartment": "201",
        "visitor_celular": "300 123 4567",
    }
    cuerpo.update(extra)
    return client.post("/api/visits/manual", json=cuerpo)


def _partes_correo(mensaje):
    texto = mensaje.get_body(preferencelist=("plain",)).get_content()
    html = mensaje.get_body(preferencelist=("html",)).get_content()
    inline, adjuntas = [], []
    for parte in mensaje.walk():
        if parte.get_content_maintype() != "image":
            continue
        datos = parte.get_payload(decode=True)
        if parte.get_content_disposition() == "inline":
            inline.append(
                {
                    "cid": (parte.get("Content-ID") or "").strip("<>"),
                    "filename": parte.get_filename(),
                    "datos": datos,
                }
            )
        elif parte.get_content_disposition() == "attachment":
            adjuntas.append({"filename": parte.get_filename(), "datos": datos})
    return texto, html, inline, adjuntas


# --- Creación, PII, estados y regla de contacto ----------------------------


def test_creacion_solo_correo_encola_aviso_y_guarda_pii_cifrada(
    client, control, correo
):
    login(client, "residente1")
    r = _crear_visita(client, visitor_email="Visita@Example.COM")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["aviso"] == {"email": "programado"}
    assert j["tiene_email"] is True
    assert j["visit"]["visitor_email"] == "visita@example.com"
    assert j["visit"]["visitor_celular"] is None
    assert len(correo.aviso_envios) == 1
    envio = correo.aviso_envios[0]
    assert envio["destinatario"] == "visita@example.com"
    assert envio["imagenes"] and envio["imagenes"][0]["bytes"].startswith(PNG)
    assert "cid:" in envio["html"]

    with engine.connect() as conn:
        crudo, huella = conn.execute(
            text(
                "SELECT visitor_email, visitor_email_hash FROM visits "
                "WHERE uuid = :uuid"
            ),
            {"uuid": j["visit"]["uuid"]},
        ).one()
    assert crudo.startswith("enc:v1:")
    assert "visita@example.com" not in crudo
    assert huella == pii.hmac_campo("email", "visita@example.com")


def test_creacion_regla_de_contacto(client, control, correo):
    login(client, "residente1")
    # Sin celular ni correo: 400 con mensaje compatible (celular/obligatorio/WhatsApp).
    r = _crear_visita(client)
    assert r.status_code == 400
    detalle = r.json()["detail"].lower()
    assert "celular" in detalle and "obligatorio" in detalle and "whatsapp" in detalle
    assert not correo.aviso_envios

    # Correo inválido: 400 y no crea.
    r = _crear_visita(client, visitor_email="mal@no")
    assert r.status_code == 400
    assert "correo" in r.json()["detail"].lower()

    # Solo celular: crea sin correo, sin envío.
    r = _crear_visita(client, visitor_celular="300 123 4567")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["aviso"] == {"email": "sin_contacto"}
    assert j["tiene_email"] is False
    assert j["visit"]["visitor_celular"] == "573001234567"
    assert "visitor_email" in j["visit"] and j["visit"]["visitor_email"] is None
    assert not correo.aviso_envios

    # Ambos contactos: crea y encola al correo.
    r = _crear_visita(
        client,
        visitor_celular="300 123 4567",
        visitor_email="ambos@example.com",
    )
    assert r.status_code == 200, r.text
    assert r.json()["aviso"] == {"email": "programado"}
    assert r.json()["tiene_email"] is True
    assert [e["destinatario"] for e in correo.aviso_envios] == ["ambos@example.com"]


def test_creacion_modo_seco_y_estados_sin_configurar(
    client, control, correo, estado_conjunto
):
    correo.configurado = False
    login(client, "residente1")
    r = _crear_visita(client, visitor_email="seco@example.com")
    assert r.status_code == 200, r.text
    assert r.json()["aviso"] == {"email": "sin_configurar"}
    assert not correo.aviso_envios

    correo.configurado = True
    estado_conjunto(email_habilitado=False)
    r = _crear_visita(client, visitor_email="apagado@example.com")
    assert r.status_code == 200, r.text
    assert r.json()["aviso"] == {"email": "desactivado"}
    assert not correo.aviso_envios


def test_creacion_no_bloquea_si_smtp_falla(client, control, correo, caplog):
    correo.falla = True
    login(client, "residente1")
    with caplog.at_level(logging.WARNING, logger="vie"):
        r = _crear_visita(client, visitor_email="falla@example.com")
    assert r.status_code == 200, r.text
    assert r.json()["aviso"] == {"email": "programado"}
    assert r.json()["visit"]["uuid"]
    assert "pase_visita_correo_error" in caplog.text
    assert "falla@example.com" not in caplog.text


def test_creacion_limitada_crea_visita_sin_encolar(
    client, control, correo, monkeypatch
):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    uid = _id_usuario("residente1")
    for _ in range(20):
        assert limitador.reservar_cupo(f"correo:usuario:{uid}", 20, 600) is None
    login(client, "residente1")
    r = _crear_visita(client, visitor_email="tope@example.com")
    assert r.status_code == 200, r.text
    assert r.json()["aviso"] == {"email": "limitado"}
    assert r.json()["visit"]["uuid"]
    assert not correo.aviso_envios


# --- Migración PII ---------------------------------------------------------


def test_migracion_columnas_pii_idempotente(tmp_path, monkeypatch):
    motor = create_engine(f"sqlite:///{tmp_path / 'columnas.db'}")
    with motor.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE visits (id INTEGER PRIMARY KEY, visitor_name TEXT, "
            "visitor_celular TEXT, visitor_email TEXT, id_number TEXT)"
        )
        conn.exec_driver_sql(
            "INSERT INTO visits (id, visitor_name, visitor_celular, visitor_email, id_number) "
            "VALUES (1, 'Legacy', '3001234567', 'legacy@example.com', '1020304050')"
        )
    monkeypatch.setattr(main_mod, "engine", motor)
    try:
        main_mod._agregar_columnas_visita_pii()
        main_mod._agregar_columnas_visita_pii()
        columnas = {c["name"] for c in inspect(motor).get_columns("visits")}
        assert {"visitor_email", "visitor_email_hash"} <= columnas
        indices_columna = {
            i["name"] for i in inspect(motor).get_indexes("visits")
        }
        assert "ix_visits_visitor_email_hash" in indices_columna
        # Caso base con la columna nueva ya existente: sigue siendo idempotente.
        with motor.begin() as conn:
            conn.exec_driver_sql(
                "CREATE TABLE visits2 (id INTEGER PRIMARY KEY, visitor_email VARCHAR(120))"
            )
        main_mod._migrar_pii()
        with motor.connect() as conn:
            crudo, huella = conn.execute(
                text("SELECT visitor_email, visitor_email_hash FROM visits WHERE id=1")
            ).one()
        assert crudo.startswith("enc:v1:")
        assert huella == pii.hmac_campo("email", "legacy@example.com")
        indices = {i["name"] for i in inspect(motor).get_indexes("visits")}
        assert "ix_visits_visitor_email_hash" in indices
        main_mod._migrar_pii()
        with motor.connect() as conn:
            crudo2, huella2 = conn.execute(
                text("SELECT visitor_email, visitor_email_hash FROM visits WHERE id=1")
            ).one()
        assert (crudo2, huella2) == (crudo, huella)
    finally:
        motor.dispose()


# --- Edición, contacto y regla de histórico --------------------------------


def test_contacto_residente_y_auditoria_sin_valor(client, control, correo):
    login(client, "residente1")
    j = _crear_visita(client, visitor_celular="300 123 4567").json()
    uuid = j["visit"]["uuid"]
    assert not correo.aviso_envios

    r = client.patch(
        f"/api/visits/{uuid}/contacto",
        json={"visitor_email": "Nuevo@Example.COM", "visitor_celular": ""},
    )
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["ok"] is True
    assert cuerpo["visit"]["visitor_email"] == "nuevo@example.com"
    assert cuerpo["visit"]["visitor_celular"] is None
    assert cuerpo["tiene_email"] is True
    assert cuerpo["aviso"] == {"email": "programado"}
    assert not correo.aviso_envios  # el PATCH no envía automáticamente

    # Campo ausente conserva; presente con valor actualiza.
    r = client.patch(
        f"/api/visits/{uuid}/contacto",
        json={"visitor_celular": "300 111 2222"},
    )
    assert r.status_code == 200
    assert r.json()["visit"]["visitor_email"] == "nuevo@example.com"
    assert r.json()["visit"]["visitor_celular"] == "573001112222"

    with SessionLocal() as db:
        ediciones = (
            db.query(EditLog)
            .filter(EditLog.entity_uuid == uuid)
            .order_by(EditLog.id)
            .all()
        )
        texto = " | ".join(e.cambios for e in ediciones)
    assert "correo actualizado" in texto
    assert "celular actualizado" in texto
    assert "nuevo@example.com" not in texto
    assert "3001112222" not in texto

    # Borrar el correo con celular sigue válido; borrar ambos no.
    r = client.patch(
        f"/api/visits/{uuid}/contacto", json={"visitor_email": ""}
    )
    assert r.status_code == 200
    assert r.json()["tiene_email"] is False
    assert r.json()["visit"]["visitor_email"] is None
    r = client.patch(
        f"/api/visits/{uuid}/contacto",
        json={"visitor_email": None, "visitor_celular": None},
    )
    assert r.status_code == 400
    assert "obligatorio" in r.json()["detail"].lower()
    assert "correo" in r.json()["detail"].lower()


def test_contacto_permisos_y_estado(client, control, correo):
    login(client, "residente1")
    uuid = _crear_visita(client, visitor_celular="300 123 4567").json()["visit"]["uuid"]
    login(client, "residente2")
    r = client.patch(
        f"/api/visits/{uuid}/contacto", json={"visitor_email": "x@example.com"}
    )
    assert r.status_code == 404
    login(client, "guarda1")
    r = client.patch(
        f"/api/visits/{uuid}/contacto", json={"visitor_email": "x@example.com"}
    )
    assert r.status_code == 403
    login(client, "residente1")
    r = client.post(f"/api/visits/{uuid}/cancel")
    assert r.status_code == 200
    r = client.patch(
        f"/api/visits/{uuid}/contacto", json={"visitor_email": "x@example.com"}
    )
    assert r.status_code == 400


def test_editar_historico_conserva_valor_previo(client, control, correo):
    login(client, "guarda1")
    j = _crear_manual(client).json()
    uuid = j["visit"]["uuid"]
    with SessionLocal() as db:
        v = db.query(Visit).filter(Visit.uuid == uuid).one()
        v.visitor_celular = "6015550000"  # histórico: fijo, no es WhatsApp
        db.commit()
    # Editar otro campo sin tocar el celular conserva el valor histórico.
    r = client.patch(
        f"/api/visits/{uuid}/editar",
        json={
            "visitor_nombres": "Histórico",
            "visitor_apellidos": "Editado",
            "subject": "otro asunto",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "6015550000",
            "visitor_email": "historico@example.com",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["visit"]["visitor_email"] == "historico@example.com"
    assert r.json()["visit"]["visitor_celular"] == "6015550000"
    with SessionLocal() as db:
        texto = " | ".join(
            e.cambios
            for e in db.query(EditLog)
            .filter(EditLog.entity_uuid == uuid)
            .all()
        )
    assert "correo actualizado" in texto
    assert "historico@example.com" not in texto
    # Quitar el correo y borrar el celular deja sin contacto: 400.
    r = client.patch(
        f"/api/visits/{uuid}/editar",
        json={
            "visitor_nombres": "Histórico",
            "visitor_apellidos": "Editado",
            "subject": "otro asunto",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "",
            "visitor_email": "",
        },
    )
    assert r.status_code == 400
    assert "obligatorio" in r.json()["detail"].lower()


# --- Permisos, pase y reenvío de visitas -----------------------------------


def test_permisos_pase_y_reenvio_visita(client, control, correo):
    login(client, "residente1")
    j = _crear_visita(client, visitor_email="reserva@example.com").json()
    uuid = j["visit"]["uuid"]
    assert len(correo.aviso_envios) == 1
    correo.aviso_envios.clear()

    # Residente dueño ve el correo.
    r = client.get(f"/api/visits/{uuid}/pass")
    assert r.status_code == 200
    assert r.json()["visit"]["visitor_email"] == "reserva@example.com"
    assert r.json()["tiene_email"] is True
    assert r.json()["aviso"] == {"email": "programado"}

    # Otro residente no ve ni reenvía.
    login(client, "residente2")
    assert client.get(f"/api/visits/{uuid}/pass").status_code == 404
    assert client.post(f"/api/visits/{uuid}/enviar-correo").status_code == 404

    # Guarda ve estado/presencia, no la dirección; puede reenviar.
    login(client, "guarda1")
    r = client.get(f"/api/visits/{uuid}/pass")
    assert r.status_code == 200
    assert "visitor_email" not in r.json()["visit"]
    assert r.json()["tiene_email"] is True
    assert r.json()["aviso"] == {"email": "programado"}
    r = client.post(
        f"/api/visits/{uuid}/enviar-correo",
        json={"email": "atacante@example.com"},
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "aviso": {"email": "programado"}}
    assert [e["destinatario"] for e in correo.aviso_envios] == [
        "reserva@example.com"
    ]

    # Administración ve la dirección y puede reenviar.
    login(client, "admin1")
    r = client.get(f"/api/visits/{uuid}/pass")
    assert r.status_code == 200
    assert r.json()["visit"]["visitor_email"] == "reserva@example.com"
    r = client.post(f"/api/visits/{uuid}/enviar-correo")
    assert r.status_code == 200

    # El guarda no edita una visita de residente; administración tampoco por /editar.
    login(client, "guarda1")
    assert (
        client.get(f"/api/visits/{uuid}/pass").json()["visit"].get("visitor_email")
        is None
    )


def test_superadmin_sin_acceso_operativo(client, control, correo):
    login(client, "residente1")
    uuid = _crear_visita(client, visitor_email="op@example.com").json()["visit"]["uuid"]
    username = f"superpase{uuid4().hex[:6]}"
    with SessionLocal() as db:
        cuenta = User(
            username=username,
            password_hash=hash_password("clave123"),
            nombres="Súper",
            apellidos="Pase",
            role="superadmin",
            conjunto_id=None,
            active=True,
        )
        db.add(cuenta)
        db.commit()
    supercliente = TestClient(client.app)
    login(supercliente, username, password="clave123", conjunto=CODIGO_PLATAFORMA)
    assert supercliente.get(f"/api/visits/{uuid}/pass").status_code == 403
    assert supercliente.post(f"/api/visits/{uuid}/enviar-correo").status_code == 403


def test_guarda_manual_gracia_y_admin(client, control, correo):
    login(client, "guarda1")
    j = _crear_manual(client, visitor_email="manual@example.com").json()
    uuid = j["visit"]["uuid"]
    assert j["visit"]["visitor_email"] == "manual@example.com"
    assert j["aviso"] == {"email": "programado"}
    assert j["tiene_email"] is True

    # Su ingreso manual editable dentro de la hora sí muestra el correo.
    r = client.get(f"/api/visits/{uuid}/pass")
    assert r.status_code == 200
    assert r.json()["visit"]["visitor_email"] == "manual@example.com"

    # Otro guarda no lo ve.
    otro = f"guardapase{uuid4().hex[:6]}"
    crear_cuenta_activa(otro, nombres="Otro", apellidos="Guarda", role="guarda")
    login(client, otro)
    r = client.get(f"/api/visits/{uuid}/pass")
    assert r.status_code == 200
    assert "visitor_email" not in r.json()["visit"]

    # Pasada la gracia, el guarda autor lo sigue mostrando como presencia.
    with SessionLocal() as db:
        v = db.query(Visit).filter(Visit.uuid == uuid).one()
        v.entry_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=2)
        db.commit()
    login(client, "guarda1")
    r = client.get(f"/api/visits/{uuid}/pass")
    assert r.status_code == 200
    assert "visitor_email" not in r.json()["visit"]
    assert r.json()["tiene_email"] is True
    r = client.patch(
        f"/api/visits/{uuid}/editar",
        json={
            "visitor_nombres": "Manual",
            "visitor_apellidos": "Prueba",
            "subject": "ingreso manual",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 400  # fuera de gracia

    # Administración ve y edita ingresos manuales; no registra el valor.
    login(client, "admin1")
    r = client.get(f"/api/visits/{uuid}/pass")
    assert r.status_code == 200
    assert r.json()["visit"]["visitor_email"] == "manual@example.com"
    r = client.patch(
        f"/api/visits/{uuid}/editar",
        json={
            "visitor_nombres": "Manual",
            "visitor_apellidos": "Prueba",
            "subject": "ingreso manual",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "visitor_email": "admin-edita@example.com",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["visit"]["visitor_email"] == "admin-edita@example.com"
    with SessionLocal() as db:
        texto = " | ".join(
            e.cambios
            for e in db.query(EditLog)
            .filter(EditLog.entity_uuid == uuid)
            .all()
        )
    assert "correo actualizado" in texto
    assert "admin-edita@example.com" not in texto
    assert "manual@example.com" not in texto


def test_estado_correo_en_pase(client, control, correo, estado_conjunto):
    login(client, "residente1")
    j = _crear_visita(
        client, visitor_email="estado@example.com"
    ).json()
    uuid = j["visit"]["uuid"]

    def estado_pase():
        login(client, "residente1")
        return client.get(f"/api/visits/{uuid}/pass").json()["aviso"]["email"]

    assert estado_pase() == "programado"
    estado_conjunto(email_habilitado=False)
    assert estado_pase() == "desactivado"
    estado_conjunto(email_habilitado=True)
    correo.configurado = False
    assert estado_pase() == "sin_configurar"

    login(client, "residente1")
    sin_correo = _crear_visita(client, visitor_celular="300 123 4567").json()
    r = client.get(f"/api/visits/{sin_correo['visit']['uuid']}/pass")
    assert r.json()["aviso"] == {"email": "sin_contacto"}
    assert r.json()["tiene_email"] is False


def test_reenvio_errores_y_solo_guardado(client, control, correo, estado_conjunto):
    login(client, "residente1")
    sin = _crear_visita(client, visitor_celular="300 123 4567").json()
    r = client.post(f"/api/visits/{sin['visit']['uuid']}/enviar-correo")
    assert r.status_code == 400
    assert "correo" in r.json()["detail"].lower()

    j = _crear_visita(
        client, visitor_celular="300 123 4567", visitor_email="guardado@example.com"
    ).json()
    uuid = j["visit"]["uuid"]
    correo.aviso_envios.clear()

    estado_conjunto(email_habilitado=False)
    r = client.post(f"/api/visits/{uuid}/enviar-correo")
    assert r.status_code == 400
    assert "correo" in r.json()["detail"].lower()

    estado_conjunto(email_habilitado=True)
    correo.configurado = False
    r = client.post(f"/api/visits/{uuid}/enviar-correo")
    assert r.status_code == 400
    assert "correo" in r.json()["detail"].lower()

    # Cancelada / expirada: no reenvía.
    client.post(f"/api/visits/{uuid}/cancel")
    r = client.post(f"/api/visits/{uuid}/enviar-correo")
    assert r.status_code == 400
    assert "usado" in r.json()["detail"].lower() or "cancelado" in r.json()["detail"].lower()

    login(client, "residente1")
    expirada = _crear_visita(client, visitor_email="exp@example.com").json()
    with SessionLocal() as db:
        v = db.query(Visit).filter(Visit.uuid == expirada["visit"]["uuid"]).one()
        v.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)
        db.commit()
    r = client.post(f"/api/visits/{expirada['visit']['uuid']}/enviar-correo")
    assert r.status_code == 400
    assert "expirado" in r.json()["detail"].lower()


# --- Límites en memoria ----------------------------------------------------


def test_limites_cooldown_hora_y_route_429(client, control, correo, monkeypatch):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    reloj = [1000.0]
    monkeypatch.setattr(limitador, "_ahora", lambda: reloj[0])
    login(client, "residente1")
    r = _crear_visita(client, visitor_email="limite@example.com")
    assert r.status_code == 200, r.text
    uuid = r.json()["visit"]["uuid"]
    envios = len(correo.aviso_envios)
    assert envios == 1

    # Espera de 60 s tras el envío automático inicial.
    r = client.post(f"/api/visits/{uuid}/enviar-correo")
    assert r.status_code == 429
    assert r.headers.get("Retry-After")
    assert int(r.headers["Retry-After"]) >= 1

    # Dos reenvíos más permitidos (máximo 3 por hora contando el automático).
    for esperado in (2, 3):
        reloj[0] += 61
        r = client.post(f"/api/visits/{uuid}/enviar-correo")
        assert r.status_code == 200, r.text
        assert len(correo.aviso_envios) == esperado
    # Cuarto intento rechazado por tope horario por visita.
    reloj[0] += 61
    r = client.post(f"/api/visits/{uuid}/enviar-correo")
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1

    # Límite de ruta por IP (10/600): aunque la visita no exista.
    limitador.reiniciar()
    login(client, "residente1")
    for _ in range(10):
        r = client.post(f"/api/visits/{uuid4()}/enviar-correo")
        assert r.status_code == 404
    r = client.post(f"/api/visits/{uuid4()}/enviar-correo")
    assert r.status_code == 429
    assert "demasiados" in r.json()["detail"].lower()
    assert r.headers.get("Retry-After")


def test_limites_cuenta_y_conjunto_limitado_creacion(
    client, control, correo, monkeypatch
):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    reloj = [2000.0]
    monkeypatch.setattr(limitador, "_ahora", lambda: reloj[0])
    uid = _id_usuario("residente1")
    for _ in range(20):
        assert limitador.reservar_cupo(f"correo:usuario:{uid}", 20, 600) is None
    login(client, "residente1")
    r = _crear_visita(client, visitor_email="cuentatope@example.com")
    assert r.status_code == 200, r.text
    assert r.json()["aviso"] == {"email": "limitado"}
    assert not correo.aviso_envios

    limitador.reiniciar()
    cid = conjunto_test_id()
    for _ in range(120):
        assert limitador.reservar_cupo(f"correo:conjunto:{cid}", 120, 600) is None
    r = _crear_visita(client, visitor_email="conjuntotope@example.com")
    assert r.status_code == 200, r.text
    assert r.json()["aviso"] == {"email": "limitado"}
    assert not correo.aviso_envios


def test_limites_reenvio_429_por_cuenta(client, control, correo, monkeypatch):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    reloj = [3000.0]
    monkeypatch.setattr(limitador, "_ahora", lambda: reloj[0])
    login(client, "residente1")
    r = _crear_visita(client, visitor_email="cuenta@example.com")
    assert r.status_code == 200, r.text
    uuid = r.json()["visit"]["uuid"]
    uid = _id_usuario("residente1")
    # Completa el cupo de cuenta (la creación ya consumió 1).
    for _ in range(19):
        assert limitador.reservar_cupo(f"correo:usuario:{uid}", 20, 600) is None
    reloj[0] += 61
    r = client.post(f"/api/visits/{uuid}/enviar-correo")
    assert r.status_code == 429
    assert r.headers.get("Retry-After")
    assert "demasiados" in r.json()["detail"].lower()


def test_limitador_espera_maxima_y_poda_correo(monkeypatch):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    limitador.reiniciar()
    try:
        claves = [("correo:a", 1, 600), ("correo:b", 1, 1200)]
        assert limitador.reservar_envio_correo(
            claves, cooldown_clave="correo:a", cooldown_seg=60, ahora=0.0
        ) is None
        espera = limitador.reservar_envio_correo(
            claves, cooldown_clave="correo:a", cooldown_seg=60, ahora=10.0
        )
        assert espera == 1190  # devuelve el máximo, no el primer límite lleno
        espera = limitador.reservar_envio_correo(
            [("correo:a", 1, 600)],
            cooldown_clave="correo:a",
            cooldown_seg=60,
            ahora=61.0,
        )
        assert espera == 539
        limitador.limpiar_expirados(ahora=4000.0)
        assert not limitador._cupos_correo
        assert not limitador._ultimo_correo
    finally:
        limitador.reiniciar()


# --- Contenido del correo, idioma y AdaptadorEmail --------------------------


def test_contenido_aviso_visita_texto_html_imagen_escape_y_vigencia(estado_conjunto):
    estado_conjunto(formato_codigo="qr")
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
    expira = datetime(2030, 1, 2, 15, 30, tzinfo=timezone.utc)
    visit = Visit(
        uuid=str(uuid4()),
        short_code="PASS12",
        visitor_name='Ana <script> "Pérez"',
        subject="asunto privado",
        visitor_role="otro",
        visitor_role_otro="<b>Guía</b>",
        tower="1",
        apartment="101",
        status="pendiente",
        expires_at=expira,
        id_number="DOC-SECRETO-999",
    )
    aviso = recordatorios.construir_aviso_visita(
        visit, conjunto, idioma="es"
    )
    assert aviso["asunto"].startswith(i18n.traducir("es", "guarda.pase_ingreso_titulo"))
    assert recordatorios.construir_aviso_visita(
        visit, conjunto, incluir_imagenes=False
    )["imagenes"] == []
    texto = aviso["texto"]
    html_texto = aviso["html"]
    assert 'Ana <script> "Pérez"' in texto
    assert conjunto.name in texto
    assert "101" in texto
    assert "PASS12" in texto
    assert "Otro: <b>Guía</b>" in texto
    assert i18n.traducir("es", "guarda.pase_instruccion_visitante") in texto
    assert i18n.traducir("es", "guarda.pase_un_solo_uso") in texto
    zona = zona_horaria_efectiva(conjunto)
    vigencia = expira.astimezone(zona).strftime("%d/%m/%Y %H:%M")
    assert vigencia in texto
    assert "DOC-SECRETO-999" not in texto
    assert "DOC-SECRETO-999" not in html_texto
    assert "&lt;script&gt;" in html_texto
    assert "&quot;" in html_texto
    assert "<script>" not in html_texto
    assert "&lt;b&gt;Guía&lt;/b&gt;" in html_texto
    assert "<b>Guía</b>" not in html_texto
    assert 'src="cid:' in html_texto
    assert "http" not in html_texto.lower()
    assert len(aviso["imagenes"]) == 1
    assert aviso["imagenes"][0]["bytes"].startswith(PNG)
    assert aviso["imagenes"][0]["cid"] in html_texto

    visit.status = "dentro"
    aviso_dentro = recordatorios.construir_aviso_visita(
        visit, conjunto, idioma="es"
    )
    assert i18n.traducir("es", "guarda.visita_ya_ingreso") in aviso_dentro["texto"]
    assert i18n.traducir("es", "guarda.visita_ya_ingreso") not in texto
    assert aviso_dentro["texto"] != texto

    aviso_en = recordatorios.construir_aviso_visita(
        visit, conjunto, idioma="en"
    )
    assert i18n.traducir("en", "guarda.visita_ya_ingreso") in aviso_en["texto"]
    assert i18n.traducir("en", "guarda.pase_ingreso_titulo") in aviso_en["asunto"]


def test_builder_usa_codigo_y_rol_legibles():
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
    visit = SimpleNamespace(
        uuid=str(uuid4()),
        short_code="ROL123",
        visitor_name="Rol Legible",
        visitor_role="familiar",
        visitor_role_otro=None,
        tower="1",
        apartment="101",
        status="pendiente",
        expires_at=datetime(2030, 1, 2, 15, 30, tzinfo=timezone.utc),
    )
    aviso = recordatorios.construir_aviso_visita(visit, conjunto, idioma="fr")
    assert i18n.traducir("fr", "visitante.rol.familiar") in aviso["texto"]
    assert "ROL123" in aviso["texto"]


def test_adaptador_email_enviar_aviso_multipart_inline(monkeypatch):
    capturado = {}

    class SMTPFalso:
        def __init__(self, host, puerto, timeout=15):
            self.host = host

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            pass

        def starttls(self, context=None):
            pass

        def login(self, *args):
            pass

        def send_message(self, mensaje, to_addrs=None):
            capturado["mensaje"] = mensaje
            capturado["to_addrs"] = to_addrs

    monkeypatch.setattr(recordatorios.smtplib, "SMTP", SMTPFalso)
    adaptador = recordatorios.AdaptadorEmail(
        host="smtp.example.com", remitente="avisos@example.com", tls=False
    )
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
    visit = SimpleNamespace(
        uuid=str(uuid4()),
        short_code="SMTP12",
        visitor_name="Correo Inline",
        visitor_role="visitante",
        visitor_role_otro=None,
        tower="1",
        apartment="101",
        status="dentro",
        expires_at=datetime(2030, 1, 2, 15, 30, tzinfo=timezone.utc),
    )
    aviso = recordatorios.construir_aviso_visita(visit, conjunto, idioma="es")
    asyncio.run(
        adaptador.enviar_aviso(
            "destino@example.com",
            aviso["asunto"],
            aviso["texto"],
            html=aviso["html"],
            imagenes=aviso["imagenes"],
        )
    )
    mensaje = capturado["mensaje"]
    assert capturado["to_addrs"] == ["destino@example.com"]
    texto, html_texto, inline, adjuntas = _partes_correo(mensaje)
    assert "SMTP12" in texto and "cid:" in html_texto
    assert len(inline) == 1 and inline[0]["datos"].startswith(PNG)
    assert inline[0]["cid"] in html_texto
    assert adjuntas == []
    assert "destino@example.com" not in html_texto

    # enviar_paquete delega en el mismo constructor.
    capturado.clear()
    asyncio.run(
        adaptador.enviar_paquete(
            "destino@example.com",
            aviso["asunto"],
            aviso["texto"],
            [],
            html=aviso["html"],
            imagenes=aviso["imagenes"],
        )
    )
    texto2, html2, inline2, adjuntas2 = _partes_correo(capturado["mensaje"])
    assert "SMTP12" in texto2 and "cid:" in html2
    assert len(inline2) == 1 and inline2[0]["datos"].startswith(PNG)
    assert adjuntas2 == []


def test_idioma_del_aviso_en_manual_y_creacion(client, control, correo):
    with SessionLocal() as db:
        guarda = db.query(User).filter(User.username == "guarda1").one()
        residente = db.query(User).filter(User.username == "residente1").one()
        original_guarda = guarda.idioma
        original_residente = residente.idioma
    try:
        with SessionLocal() as db:
            db.query(User).filter(User.username == "guarda1").one().idioma = "en"
            db.query(User).filter(User.username == "residente1").one().idioma = "pt"
            db.commit()
        login(client, "guarda1")
        r = _crear_manual(client, visitor_email="en@example.com")
        assert r.status_code == 200, r.text
        envio = correo.aviso_envios[-1]
        assert i18n.traducir("en", "guarda.pase_ingreso_titulo") in envio["asunto"]
        assert i18n.traducir("en", "guarda.visita_ya_ingreso") in envio["texto"]

        login(client, "residente1")
        r = _crear_visita(client, visitor_email="pt@example.com")
        assert r.status_code == 200, r.text
        envio = correo.aviso_envios[-1]
        assert i18n.traducir("pt", "guarda.pase_ingreso_titulo") in envio["asunto"]
        assert i18n.traducir("pt", "guarda.pase_instruccion_visitante") in envio["texto"]
    finally:
        with SessionLocal() as db:
            db.query(User).filter(User.username == "guarda1").one().idioma = original_guarda
            db.query(User).filter(User.username == "residente1").one().idioma = original_residente
            db.commit()


# --- Paquetes: pass, permisos y reenvío manual ------------------------------


def test_reenvio_paquete_tercero_destino_guardado_y_permisos(
    client, control, correo, estado_conjunto
):
    estado_conjunto(email_habilitado=True)
    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={
            "nombres": "Tercero",
            "apellidos": "Prueba",
            "tower": "4",
            "apartment": "1005",
            "celular": "311 222 3344",
            "email": "tercero@example.com",
            "photo_b64": FOTO,
        },
    )
    assert r.status_code == 200, r.text
    pkg = r.json()["package"]
    uuid = pkg["uuid"]
    assert pkg["tercero_email"] == "tercero@example.com"
    # El registro automático existente sigue funcionando (sin tocar WhatsApp).
    assert any(dest == "tercero@example.com" for dest, _, _ in correo.envios)
    correo.envios.clear()
    correo.aviso_envios.clear()

    # Guarda registrador: pass incluye correo dentro de la gracia y aviso/tiene_email.
    r = client.get(f"/api/packages/{uuid}/pass")
    assert r.status_code == 200, r.text
    pase = r.json()
    assert pase["package"]["tercero_email"] == "tercero@example.com"
    assert pase["aviso"] == {"email": "programado"}
    assert pase["tiene_email"] is True

    # Reenvío manual: 200 programado y siempre al correo guardado.
    r = client.post(
        f"/api/packages/{uuid}/enviar-correo",
        json={"email": "libre@example.com"},
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "aviso": {"email": "programado"}}
    assert [e["destinatario"] for e in correo.aviso_envios] == [
        "tercero@example.com"
    ]
    assert correo.aviso_envios[0]["imagenes"]
    assert "cid:" in correo.aviso_envios[0]["html"]

    # Fuera de gracia el guarda ya no recibe la dirección en el pass ni puede
    # reenviar: la matriz de lectura y el reenvío exigen la misma ventana.
    with SessionLocal() as db:
        p = db.query(Package).filter(Package.uuid == uuid).one()
        p.created_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=2)
        db.commit()
    r = client.get(f"/api/packages/{uuid}/pass")
    assert r.status_code == 200
    assert "tercero_email" not in r.json()["package"]
    assert r.json()["tiene_email"] is False
    assert r.json()["aviso"] == {"email": "programado"}
    r = client.post(f"/api/packages/{uuid}/enviar-correo")
    assert r.status_code == 403
    assert "permiso" in r.json()["detail"].lower()

    # Administración ve la dirección en el pass y puede reenviar.
    login(client, "admin1")
    r = client.get(f"/api/packages/{uuid}/pass")
    assert r.status_code == 200
    assert r.json()["package"]["tercero_email"] == "tercero@example.com"
    # Residente ajeno no accede ni reenvía.
    login(client, "residente2")
    assert client.get(f"/api/packages/{uuid}/pass").status_code == 404
    assert client.post(f"/api/packages/{uuid}/enviar-correo").status_code == 404


def test_reenvio_paquete_residente_destino_cuenta_y_403_guarda(
    client, control, correo, estado_conjunto
):
    estado_conjunto(email_habilitado=True)
    username = f"respkg{uuid4().hex[:6]}"
    rid = crear_cuenta_activa(
        username,
        nombres="Resi",
        apellidos="Paquete",
        role="residente",
        tower="3",
        apartment="301",
        email="cuenta-residente@example.com",
    )
    login(client, "guarda1")
    r = client.post(
        "/api/packages",
        json={
            "resident_id": rid,
            "description": "caja <b>prueba</b>",
            "photo_b64": FOTO,
        },
    )
    assert r.status_code == 200, r.text
    uuid = r.json()["package"]["uuid"]
    assert "tercero_email" not in r.json()["package"]
    correo.envios.clear()
    correo.aviso_envios.clear()

    # El guarda no ve ni reenvía paquetes de residentes por correo.
    assert client.post(f"/api/packages/{uuid}/enviar-correo").status_code == 403
    assert client.get(f"/api/packages/{uuid}/pass").status_code == 403

    # Residente dueño reenvía a su correo de cuenta.
    login(client, username)
    r = client.post(
        f"/api/packages/{uuid}/enviar-correo",
        json={"email": "otro@example.com"},
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "aviso": {"email": "programado"}}
    assert [e["destinatario"] for e in correo.aviso_envios] == [
        "cuenta-residente@example.com"
    ]
    assert "tercero_email" not in client.get(
        f"/api/packages/{uuid}/pass"
    ).json()["package"]
    assert client.get(f"/api/packages/{uuid}/pass").json()["tiene_email"] is True

    # Administración también puede reenviar al correo guardado del residente.
    correo.aviso_envios.clear()
    login(client, "admin1")
    r = client.post(f"/api/packages/{uuid}/enviar-correo")
    assert r.status_code == 200, r.text
    assert [e["destinatario"] for e in correo.aviso_envios] == [
        "cuenta-residente@example.com"
    ]


def test_estado_paquete_sin_contacto_y_package_dict_default(
    client, control, correo
):
    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={
            "nombres": "Sin",
            "apellidos": "Correo",
            "tower": "4",
            "apartment": "1005",
            "celular": "311 222 3344",
            "photo_b64": FOTO,
        },
    )
    assert r.status_code == 200, r.text
    pkg = r.json()["package"]
    assert pkg["tercero_email"] is None  # el registro/edición lo muestra explícitamente
    uuid = pkg["uuid"]
    r = client.get(f"/api/packages/{uuid}/pass")
    assert r.status_code == 200
    assert r.json()["aviso"] == {"email": "sin_contacto"}
    assert r.json()["tiene_email"] is False
    r = client.post(f"/api/packages/{uuid}/enviar-correo")
    assert r.status_code == 400
    assert "correo" in r.json()["detail"].lower()

    # El serializador no expone el correo de tercero salvo con bandera explícita.
    with SessionLocal() as db:
        paquete = db.query(Package).filter(Package.uuid == uuid).one()
        from app.routers import api as api_mod

        assert "tercero_email" not in api_mod.package_dict(paquete)
        assert "tercero_email" in api_mod.package_dict(
            paquete, incluir_email_tercero=True
        )
        assert "tercero_email" not in api_mod.package_dict(
            paquete, para_residente=True, incluir_email_tercero=True
        )


def test_limite_paquete_manual_cooldown(client, control, correo, monkeypatch):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    reloj = [4000.0]
    monkeypatch.setattr(limitador, "_ahora", lambda: reloj[0])
    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={
            "nombres": "Limite",
            "apellidos": "Paquete",
            "tower": "4",
            "apartment": "1005",
            "celular": "311 222 3344",
            "email": "limitepkg@example.com",
            "photo_b64": FOTO,
        },
    )
    assert r.status_code == 200, r.text
    uuid = r.json()["package"]["uuid"]
    r = client.post(f"/api/packages/{uuid}/enviar-correo")
    assert r.status_code == 200, r.text
    r = client.post(f"/api/packages/{uuid}/enviar-correo")
    assert r.status_code == 429
    assert r.headers.get("Retry-After")
    reloj[0] += 61
    r = client.post(f"/api/packages/{uuid}/enviar-correo")
    assert r.status_code == 200, r.text
