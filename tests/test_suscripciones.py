"""Suscripciones por Conjunto, Mercado Pago, activación manual y bloqueo."""

from __future__ import annotations

import hashlib
import hmac
import re
import time
from datetime import timedelta
from uuid import uuid4

import pytest
from conftest import login
from fastapi.testclient import TestClient

from app import mercadopago, suscripciones
from app.auth import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    Conjunto,
    Invitation,
    Organization,
    PagoSuscripcion,
    SolicitudPagoManual,
    Suscripcion,
    User,
)
from app.utils import utcnow


def _datos_alta(sufijo: str) -> dict[str, str]:
    return {
        "organizacion": f"Administración {sufijo}",
        "conjunto": f"Conjunto {sufijo}",
        "codigo": f"c{sufijo}",
        "pais": "CO",
        "nombres": "Admin",
        "apellidos": "Prueba",
        "username": f"admin_{sufijo}",
        "email": f"admin_{sufijo}@example.com",
        "password": "ClaveSegura123",
    }


def _limpiar_por_codigo(codigo: str) -> None:
    with SessionLocal() as db:
        conjunto = db.query(Conjunto).filter(Conjunto.code == codigo).first()
        if conjunto is None:
            return
        ids = [fila[0] for fila in db.query(User.id).filter(User.conjunto_id == conjunto.id).all()]
        if ids:
            db.query(Invitation).filter(Invitation.user_id.in_(ids)).delete(synchronize_session=False)
        suscripcion = db.query(Suscripcion).filter(Suscripcion.conjunto_id == conjunto.id).first()
        if suscripcion is not None:
            db.query(SolicitudPagoManual).filter(
                SolicitudPagoManual.suscripcion_id == suscripcion.id
            ).delete(synchronize_session=False)
            db.query(PagoSuscripcion).filter(
                PagoSuscripcion.suscripcion_id == suscripcion.id
            ).delete(synchronize_session=False)
            db.query(Suscripcion).filter(Suscripcion.id == suscripcion.id).delete(
                synchronize_session=False
            )
        db.query(User).filter(User.conjunto_id == conjunto.id).delete(synchronize_session=False)
        org_id = conjunto.organization_id
        db.query(Conjunto).filter(Conjunto.id == conjunto.id).delete(synchronize_session=False)
        if org_id and not db.query(Conjunto).filter(Conjunto.organization_id == org_id).first():
            oa_ids = [
                fila[0]
                for fila in db.query(User.id)
                .filter(User.organization_id == org_id)
                .all()
            ]
            if oa_ids:
                db.query(Invitation).filter(Invitation.user_id.in_(oa_ids)).delete(
                    synchronize_session=False
                )
                db.query(User).filter(User.id.in_(oa_ids)).delete(
                    synchronize_session=False
                )
            db.query(Organization).filter(Organization.id == org_id).delete(
                synchronize_session=False
            )
        db.commit()


def _limpiar_usuarios(usernames: list[str]) -> None:
    if not usernames:
        return
    with SessionLocal() as db:
        ids = [fila[0] for fila in db.query(User.id).filter(User.username.in_(usernames)).all()]
        if ids:
            db.query(Invitation).filter(Invitation.user_id.in_(ids)).delete(
                synchronize_session=False
            )
            db.query(User).filter(User.id.in_(ids)).delete(synchronize_session=False)
            db.commit()


def _crear_superadmin(sufijo: str) -> tuple[str, str]:
    username = f"jefe_{sufijo}"
    password = "SuperClave123"
    with SessionLocal() as db:
        db.add(
            User(
                username=username,
                password_hash=hash_password(password),
                nombres="Súper",
                apellidos="Prueba",
                role=ROLE_SUPERADMIN,
                conjunto_id=None,
                active=True,
            )
        )
        db.commit()
    return username, password


def _borrar_superadmin(username: str) -> None:
    with SessionLocal() as db:
        db.query(User).filter(User.username == username, User.conjunto_id.is_(None)).delete(
            synchronize_session=False
        )
        db.commit()


def _entorno_con_suscripcion(
    sufijo: str,
    *,
    estado: str = "activa",
    periodo_fin=None,
    gracia_hasta=None,
    preapproval_id: str | None = None,
) -> dict:
    codigo = f"e{sufijo}"
    admin_user = f"admin_{sufijo}"
    guard_user = f"guarda_{sufijo}"
    with SessionLocal() as db:
        org = Organization(name=f"Org entorno {sufijo}")
        db.add(org)
        db.flush()
        conjunto = Conjunto(
            organization_id=org.id,
            name=f"Entorno {sufijo}",
            code=codigo,
            pais="CO",
            active=True,
        )
        db.add(conjunto)
        db.flush()
        admin = User(
            username=admin_user,
            password_hash=hash_password("clave123"),
            nombres="Admin",
            apellidos="Entorno",
            role="admin",
            conjunto_id=conjunto.id,
            email=f"{admin_user}@example.com",
            active=True,
        )
        guarda = User(
            username=guard_user,
            password_hash=hash_password("clave123"),
            nombres="Guarda",
            apellidos="Entorno",
            role="guarda",
            conjunto_id=conjunto.id,
            active=True,
        )
        db.add_all([admin, guarda])
        db.flush()
        ahora = utcnow()
        suscripcion = Suscripcion(
            conjunto_id=conjunto.id,
            admin_id=admin.id,
            estado=estado,
            proveedor="mercadopago",
            precio_cop=50000,
            moneda="COP",
            preapproval_id=preapproval_id,
            payer_email=admin.email,
            checkout_token=f"token-{sufijo}-" + "x" * 20,
            periodo_inicio=ahora - timedelta(days=20),
            periodo_fin=periodo_fin if periodo_fin is not None else ahora + timedelta(days=10),
            gracia_hasta=gracia_hasta,
        )
        db.add(suscripcion)
        db.commit()
        return {
            "conjunto_id": conjunto.id,
            "codigo": codigo,
            "admin_id": admin.id,
            "admin_user": admin_user,
            "guard_user": guard_user,
            "suscripcion_id": suscripcion.id,
        }


def _firma_webhook(secret: str, data_id: str, request_id: str, ts: int | None = None) -> str:
    momento = int(time.time()) if ts is None else ts
    manifiesto = f"id:{data_id};request-id:{request_id};ts:{momento};"
    firma = hmac.new(
        secret.encode("utf-8"), manifiesto.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return f"ts={momento},v1={firma}"


def test_landing_publica_y_redireccion_con_sesion(client):
    client.cookies.clear()
    r = client.get("/")
    assert r.status_code == 200
    texto = r.text
    assert "/suscribirse" in texto
    assert "/login" in texto
    assert "MIT" in texto
    with SessionLocal() as db:
        precio = suscripciones.obtener_config(db, crear=True).precio_cop
    assert suscripciones.formatear_cop(precio) in texto
    assert "/condiciones" in texto
    assert "github.com/mapacho314/VIE" in texto
    assert client.get("/suscripcion", follow_redirects=False).status_code == 303

    login(client, "admin1")
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/admin"


def test_estado_suscripcion_con_sesion_conserva_menu(client):
    sufijo = uuid4().hex[:6]
    datos = _entorno_con_suscripcion(sufijo)
    try:
        with SessionLocal() as db:
            token = db.get(Suscripcion, datos["suscripcion_id"]).checkout_token
        login(client, datos["admin_user"], conjunto=datos["codigo"])
        r = client.get(f"/suscripcion/estado/{token}")
        assert r.status_code == 200
        assert 'class="fab"' in r.text
        assert 'id="menu-panel"' in r.text
        assert 'href="/admin/cuentas"' in r.text
        assert 'id="dialogo-asistente"' in r.text

        anonimo = TestClient(app)
        r_anon = anonimo.get(f"/suscripcion/estado/{token}")
        assert r_anon.status_code == 200
        assert 'class="fab"' not in r_anon.text
        assert 'id="menu-panel"' not in r_anon.text
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_suscripcion_vencida_oculta_menu_sin_acceso(client):
    sufijo = uuid4().hex[:6]
    datos = _entorno_con_suscripcion(
        sufijo,
        estado="activa",
        periodo_fin=utcnow() - timedelta(days=1),
    )
    try:
        login(client, datos["admin_user"], conjunto=datos["codigo"])
        for ruta in ("/suscripcion", "/cuenta", "/condiciones"):
            r = client.get(ruta)
            assert r.status_code == 200, ruta
            assert 'class="fab"' not in r.text, ruta
            assert 'id="menu-panel"' not in r.text, ruta

        client.cookies.clear()
        login(client, datos["guard_user"], conjunto=datos["codigo"])
        bloqueo = client.get("/guarda")
        assert bloqueo.status_code == 402
        assert 'class="fab"' not in bloqueo.text
        assert 'id="menu-panel"' not in bloqueo.text
        cuenta = client.get("/cuenta")
        assert cuenta.status_code == 200
        assert 'class="fab"' not in cuenta.text
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_compra_manual_activa_cuenta_y_permite_entrar(client):
    sufijo = uuid4().hex[:6]
    datos = _datos_alta(sufijo)
    super_user, super_pass = _crear_superadmin(sufijo)
    try:
        venta = client.get("/suscribirse")
        assert venta.status_code == 200
        assert "Tus datos personales" in venta.text
        assert 'href="/condiciones#datos"' in venta.text
        r = client.post(
            "/suscribirse",
            data={**datos, "accion": "manual"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert r.headers["location"].startswith("/suscripcion/estado/")
        token = r.headers["location"].split("/")[-1].split("?")[0]

        estado = client.get(f"/suscripcion/estado/{token}")
        assert estado.status_code == 200
        assert "Pago manual" in estado.text
        assert datos["conjunto"] not in estado.text
        assert datos["username"] not in estado.text
        with SessionLocal() as db:
            correo_soporte = suscripciones.obtener_config(db, crear=True).email_soporte
        assert correo_soporte in estado.text
        assert "tu solicitud de pago manual está registrada" in estado.text.lower()
        assert "Tus datos personales" not in estado.text

        # La cuenta nace pendiente e inactiva: no se puede entrar todavía.
        pendiente = TestClient(app)
        r = pendiente.post(
            "/login",
            data={
                "conjunto": datos["codigo"],
                "username": datos["username"],
                "password": datos["password"],
            },
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 200
        assert "incorrectos" in r.text

        with SessionLocal() as db:
            solicitud = (
                db.query(SolicitudPagoManual)
                .join(Suscripcion, Suscripcion.id == SolicitudPagoManual.suscripcion_id)
                .join(Conjunto, Conjunto.id == Suscripcion.conjunto_id)
                .filter(Conjunto.code == datos["codigo"], SolicitudPagoManual.estado == "pendiente")
                .first()
            )
            assert solicitud is not None
            solicitud_id = solicitud.id
            suscripcion_id = solicitud.suscripcion_id

        plataforma = TestClient(app)
        login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)
        panel = plataforma.get("/plataforma")
        assert panel.status_code == 200
        assert 'id="pagos-manuales"' in panel.text
        assert "Pagos manuales" in panel.text
        assert datos["codigo"] in panel.text

        r = plataforma.post(
            f"/api/plataforma/suscripciones/solicitudes/{solicitud_id}/activar",
            json={"referencia": "TRF-123", "monto": 50000},
        )
        assert r.status_code == 200, r.text
        assert r.json()["estado"] == "activa"
        assert r.json()["periodo_fin"]

        # El admin ya puede iniciar sesión y gestionar su suscripción.
        nuevo = TestClient(app)
        login(nuevo, datos["username"], password=datos["password"], conjunto=datos["codigo"])
        assert nuevo.get("/admin").status_code == 200
        suscripcion_html = nuevo.get("/suscripcion")
        assert suscripcion_html.status_code == 200
        assert "TRF-123" in suscripcion_html.text
        assert "Activa" in suscripcion_html.text
        assert "Tus datos personales" in suscripcion_html.text
        assert 'href="/condiciones#datos"' in suscripcion_html.text

        estado_aprobado = client.get(f"/suscripcion/estado/{token}")
        assert estado_aprobado.status_code == 200
        assert "Pago aprobado" in estado_aprobado.text
        assert "Tus datos personales" in estado_aprobado.text
        assert 'href="/condiciones#datos"' in estado_aprobado.text
        assert datos["conjunto"] not in estado_aprobado.text
        assert datos["username"] not in estado_aprobado.text

        condiciones = client.get("/condiciones")
        assert condiciones.status_code == 200
        assert 'id="datos"' in condiciones.text
        assert "cifrados de forma reversible en la base de datos" in condiciones.text
        assert "SOC 2" in condiciones.text

        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, suscripcion_id)
            assert suscripcion is not None
            assert suscripcion.estado == "activa"
            assert suscripcion.periodo_fin > utcnow()
            assert db.query(PagoSuscripcion).filter(
                PagoSuscripcion.suscripcion_id == suscripcion_id,
                PagoSuscripcion.proveedor == "manual",
            ).count() == 1
    finally:
        _borrar_superadmin(super_user)
        _limpiar_por_codigo(datos["codigo"])


def test_mercadopago_crea_checkout_y_webhook_idempotente_activa(client, monkeypatch):
    sufijo = uuid4().hex[:6]
    datos = _datos_alta(sufijo)
    secreto = "secreto-webhook-test"
    monkeypatch.setenv("VIE_MERCADOPAGO_ACCESS_TOKEN_TEST", "TEST-access-token")
    monkeypatch.setenv("VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST", secreto)
    monkeypatch.setattr(
        mercadopago,
        "crear_preapproval",
        lambda **kwargs: {
            "id": "pre-123",
            "init_point": "https://checkout.mercadopago.test/pre-123",
            "sandbox_init_point": "https://sandbox.mercadopago.test/pre-123",
        },
    )
    try:
        r = client.post(
            "/suscribirse",
            data={**datos, "accion": "mercadopago"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert r.headers["location"].startswith("https://sandbox.mercadopago.test/")
        with SessionLocal() as db:
            suscripcion = (
                db.query(Suscripcion)
                .join(Conjunto, Conjunto.id == Suscripcion.conjunto_id)
                .filter(Conjunto.code == datos["codigo"])
                .first()
            )
            assert suscripcion is not None
            assert suscripcion.estado == "pendiente"
            assert suscripcion.preapproval_id == "pre-123"
            suscripcion_id = suscripcion.id

        cobro = {
            "id": 777,
            "preapproval_id": "pre-123",
            "transaction_amount": 50000,
            "currency_id": "COP",
            "status": "processed",
            "payment": {"id": 555, "status": "approved", "status_detail": "accredited"},
        }
        monkeypatch.setattr(mercadopago, "consultar_autorizado", lambda _id: cobro)
        pago = {
            "id": 555,
            "status": "approved",
            "transaction_amount": 50000,
            "currency_id": "COP",
            "external_reference": f"vie-suscripcion-{suscripcion_id}",
            "status_detail": "accredited",
        }
        monkeypatch.setattr(mercadopago, "consultar_pago", lambda _id: pago)

        cuerpo = {
            "type": "subscription_authorized_payment",
            "data": {"id": "777"},
        }
        headers_base = {"x-request-id": "req-1"}
        firma_mala = "ts=1,v1=deadbeef"
        r = client.post(
            "/webhooks/mercadopago?data.id=777",
            json=cuerpo,
            headers={**headers_base, "x-signature": firma_mala},
        )
        assert r.status_code == 401
        with SessionLocal() as db:
            assert db.get(Suscripcion, suscripcion_id).estado == "pendiente"

        firma = _firma_webhook(secreto, "777", "req-1")
        r = client.post(
            "/webhooks/mercadopago?data.id=777",
            json=cuerpo,
            headers={**headers_base, "x-signature": firma},
        )
        assert r.status_code == 200, r.text
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, suscripcion_id)
            assert suscripcion.estado == "activa"
            assert suscripcion.periodo_fin is not None
            primer_fin = suscripcion.periodo_fin
            assert db.query(PagoSuscripcion).filter(
                PagoSuscripcion.suscripcion_id == suscripcion_id
            ).count() == 1
            assert db.query(User).filter(User.id == suscripcion.admin_id).first().active is True

        # El pago real llega después y no debe extender dos veces el periodo.
        cuerpo_pago = {"type": "payment", "data": {"id": "555"}}
        firma_pago = _firma_webhook(secreto, "555", "req-2")
        r = client.post(
            "/webhooks/mercadopago?data.id=555",
            json=cuerpo_pago,
            headers={"x-request-id": "req-2", "x-signature": firma_pago},
        )
        assert r.status_code == 200, r.text

        # Reenviar el cobro autorizado tampoco extiende otra vez.
        r = client.post(
            "/webhooks/mercadopago?data.id=777",
            json=cuerpo,
            headers={**headers_base, "x-signature": firma},
        )
        assert r.status_code == 200
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, suscripcion_id)
            assert suscripcion.periodo_fin == primer_fin
            assert db.query(PagoSuscripcion).filter(
                PagoSuscripcion.suscripcion_id == suscripcion_id
            ).count() == 1

        # El webhook exige el secreto configurado.
        monkeypatch.setenv("VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST", "")
        r = client.post(
            "/webhooks/mercadopago?data.id=777",
            json=cuerpo,
            headers={**headers_base, "x-signature": firma},
        )
        assert r.status_code == 503
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_vencimiento_bloquea_operacion_y_admin_puede_gestionar(client):
    sufijo = uuid4().hex[:8]
    ahora = utcnow()
    datos = _entorno_con_suscripcion(
        sufijo,
        estado="activa",
        periodo_fin=ahora - timedelta(days=2),
        gracia_hasta=ahora - timedelta(days=1),
    )
    try:
        guarda = TestClient(app)
        login(guarda, datos["guard_user"], conjunto=datos["codigo"])
        pagina = guarda.get("/guarda")
        assert pagina.status_code == 402
        assert "suscripción" in pagina.text.lower()
        api = guarda.post("/api/scan", json={"code": "X", "action": "entrada"})
        assert api.status_code == 402

        admin = TestClient(app)
        login(admin, datos["admin_user"], conjunto=datos["codigo"])
        r = admin.get("/admin", follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/suscripcion"
        assert admin.get("/suscripcion").status_code == 200
        assert admin.get("/cuenta").status_code == 200
        assert admin.post(
            "/api/users",
            json={
                "nombres": "Nuevo",
                "apellidos": "Usuario",
                "username": f"nuevo_{sufijo}",
                "role": "guarda",
                "email": "nuevo@example.com",
            },
        ).status_code == 402

        # Activar manualmente restaura la operación sin tocar los datos.
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            suscripciones.activar_manual(
                db, suscripcion, actor="prueba", referencia="activación", monto=50000
            )
        pagina = guarda.get("/guarda")
        assert pagina.status_code == 200
        assert admin.get("/admin").status_code == 200
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_gracia_mantiene_acceso_y_cancelacion_conserva_periodo(client, monkeypatch):
    sufijo = uuid4().hex[:8]
    ahora = utcnow()
    datos = _entorno_con_suscripcion(
        sufijo,
        estado="activa",
        periodo_fin=ahora - timedelta(days=1),
        gracia_hasta=ahora + timedelta(days=1),
        preapproval_id="pre-cancelar",
    )
    try:
        guarda = TestClient(app)
        login(guarda, datos["guard_user"], conjunto=datos["codigo"])
        assert guarda.get("/guarda").status_code == 200

        # Cancelar renueva la suscripción en Mercado Pago y conserva el periodo pagado.
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            suscripcion.periodo_fin = utcnow() + timedelta(days=5)
            suscripcion.gracia_hasta = None
            db.commit()

        monkeypatch.setattr(mercadopago, "cancelar_preapproval", lambda _id: {"status": "cancelled"})
        admin = TestClient(app)
        login(admin, datos["admin_user"], conjunto=datos["codigo"])
        r = admin.post(
            "/suscripcion/cancelar",
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert "aviso=cancelada" in r.headers["location"]
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            assert suscripcion.estado == "cancelada"
            assert suscripcion.cancelar_al_final is True
            assert suscripciones.estado_efectivo(suscripcion) == "cancelada_al_final"
        assert admin.get("/admin").status_code == 200

        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            suscripcion.periodo_fin = utcnow() - timedelta(seconds=1)
            db.commit()
        r = admin.get("/admin", follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/suscripcion"
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_tope_ventas_aviso_prioriza_maximo_y_lee_config():
    from types import SimpleNamespace

    assert suscripciones.tope_ventas_aviso(4, {"max_conjuntos_organizacion": 7}) == 4
    assert suscripciones.tope_ventas_aviso(None, {"max_conjuntos_organizacion": 7}) == 7
    assert (
        suscripciones.tope_ventas_aviso(
            None, SimpleNamespace(max_conjuntos_organizacion=9)
        )
        == 9
    )
    assert suscripciones.tope_ventas_aviso(None, {}) == suscripciones.MAX_CONJUNTOS_ORG_DEFECTO
    assert suscripciones.tope_ventas_aviso(None, None) == suscripciones.MAX_CONJUNTOS_ORG_DEFECTO


def test_limite_de_cuentas_aplica_a_api_y_csv(client):
    from app.models import User as Usuario

    with SessionLocal() as db:
        conjunto = db.query(Conjunto).filter(Conjunto.code == "test").first()
        assert conjunto is not None
        cid = conjunto.id
        config = suscripciones.obtener_config(db, crear=True)
        original_limite = config.limite_usuarios
        actuales = suscripciones.contar_usuarios_conjunto(db, cid)
        config.limite_usuarios = actuales + 1
        db.commit()

    sufijo = uuid4().hex[:6]
    primero = f"lim_{sufijo}_a"
    segundo = f"lim_{sufijo}_b"
    csv_usuarios = [f"lim_{sufijo}_c", f"lim_{sufijo}_d"]
    try:
        login(client, "admin1")
        r = client.post(
            "/api/users",
            json={
                "nombres": "Límite",
                "apellidos": "Uno",
                "username": primero,
                "role": "guarda",
                "email": f"{primero}@example.com",
            },
        )
        assert r.status_code == 200, r.text
        r = client.post(
            "/api/users",
            json={
                "nombres": "Límite",
                "apellidos": "Dos",
                "username": segundo,
                "role": "guarda",
                "email": f"{segundo}@example.com",
            },
        )
        assert r.status_code == 400
        assert "límite" in r.json()["detail"].lower()

        _limpiar_usuarios([primero])

        with SessionLocal() as db:
            config = suscripciones.obtener_config(db, crear=True)
            actuales = suscripciones.contar_usuarios_conjunto(db, cid)
            config.limite_usuarios = actuales + 1
            db.commit()

        csv_texto = (
            "nombres,apellidos,usuario,clave,rol,torre,apartamento,celular,email\n"
            f"Límite,Uno,{csv_usuarios[0]},clave123,guarda,,,3001234567,{csv_usuarios[0]}@example.com\n"
            f"Límite,Dos,{csv_usuarios[1]},clave123,guarda,,,3001234568,{csv_usuarios[1]}@example.com\n"
        )
        r = client.post(
            "/api/users/csv",
            files={"file": ("usuarios.csv", csv_texto.encode("utf-8"), "text/csv")},
        )
        assert r.status_code == 200, r.text
        assert r.json()["creados"] == 1
        assert len(r.json()["errores"]) == 1
        assert "límite" in r.json()["errores"][0].lower()
    finally:
        _limpiar_usuarios([primero, segundo, *csv_usuarios])
        with SessionLocal() as db:
            config = suscripciones.obtener_config(db, crear=True)
            config.limite_usuarios = original_limite
            db.commit()
            assert db.query(Usuario).filter(Usuario.username.in_([primero, segundo])).count() == 0


def test_firma_y_cuerpo_de_mercadopago(monkeypatch):
    ahora = 1_700_000_000
    firma = _firma_webhook("secreto", "ORD01ABC", "req-9", ts=ahora)
    assert mercadopago.validar_firma_webhook(firma, "req-9", "ORD01ABC", "secreto", ahora=ahora)
    assert not mercadopago.validar_firma_webhook(firma, "req-9", "ORD01ABC", "otro", ahora=ahora)
    assert not mercadopago.validar_firma_webhook(firma, "req-9", "ORD01ABC", "secreto", ahora=ahora + 3600)

    capturado = {}

    def _pedir_falso(metodo, ruta, *, cuerpo=None, parametros=None, token=None):
        capturado.update(
            metodo=metodo, ruta=ruta, cuerpo=cuerpo, parametros=parametros, token=token
        )
        return {"ok": True}

    monkeypatch.setattr(mercadopago, "_pedir", _pedir_falso)
    assert mercadopago.crear_preapproval(
        reason="VIE " + "x" * 80,
        external_reference="vie-suscripcion-9",
        payer_email="persona@example.com",
        monto_cop=50000,
        back_url="https://vie.example/suscripcion/estado/token",
    ) == {"ok": True}
    assert capturado["metodo"] == "POST"
    assert capturado["ruta"] == "/preapproval"
    cuerpo = capturado["cuerpo"]
    assert len(cuerpo["reason"]) == 60
    assert cuerpo["external_reference"] == "vie-suscripcion-9"
    assert cuerpo["payer_email"] == "persona@example.com"
    assert cuerpo["status"] == "pending"
    assert cuerpo["auto_recurring"] == {
        "frequency": 1,
        "frequency_type": "months",
        "transaction_amount": 50000,
        "currency_id": "COP",
    }

    monkeypatch.setenv("VIE_ENV", "")
    monkeypatch.setenv("VIE_MERCADOPAGO_ACCESS_TOKEN_TEST", "TEST-token")
    monkeypatch.setenv("VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST", "secreto-test")
    monkeypatch.setenv("VIE_MERCADOPAGO_WEBHOOK_SECRET_PROD", "secreto-prod")
    assert mercadopago.access_token() == "TEST-token"
    assert mercadopago.webhook_secret() == "secreto-test"
    assert mercadopago.url_inicio_checkout(
        {
            "init_point": "https://produccion/checkout",
            "sandbox_init_point": "https://sandbox/checkout",
        }
    ) == "https://sandbox/checkout"
    monkeypatch.setenv("VIE_ENV", "production")
    monkeypatch.setenv("VIE_MERCADOPAGO_ACCESS_TOKEN_PROD", "APP_USR-token")
    assert mercadopago.access_token() == "APP_USR-token"
    assert mercadopago.webhook_secret() == "secreto-prod"
    assert mercadopago.url_inicio_checkout(
        {
            "init_point": "https://produccion/checkout",
            "sandbox_init_point": "https://sandbox/checkout",
        }
    ) == "https://produccion/checkout"


def test_pago_con_monto_distinto_no_activa():
    sufijo = uuid4().hex[:8]
    datos = _entorno_con_suscripcion(sufijo, estado="pendiente", periodo_fin=utcnow())
    try:
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            suscripcion.periodo_fin = None
            suscripcion.periodo_inicio = None
            db.commit()
            assert not suscripciones.registrar_pago_aprobado(
                db,
                suscripcion,
                referencia="mp:monto-malo",
                monto=1000,
                moneda="COP",
            )
            db.refresh(suscripcion)
            assert suscripcion.periodo_fin is None
            assert suscripcion.estado == "pendiente"
    finally:
        _limpiar_por_codigo(datos["codigo"])

def test_fallo_de_mercado_pago_genera_solicitud_manual(client, monkeypatch):
    sufijo = uuid4().hex[:6]
    datos = _datos_alta(sufijo)
    monkeypatch.setenv("VIE_MERCADOPAGO_ACCESS_TOKEN_TEST", "")
    try:
        r = client.post(
            "/suscribirse",
            data={**datos, "accion": "mercadopago"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert r.headers["location"].startswith("/suscripcion/estado/")
        assert "manual=1" in r.headers["location"]
        token = r.headers["location"].split("/")[-1].split("?")[0]
        estado = client.get(f"/suscripcion/estado/{token}")
        assert estado.status_code == 200
        assert "Pago manual" in estado.text
        with SessionLocal() as db:
            suscripcion = (
                db.query(Suscripcion)
                .join(Conjunto, Conjunto.id == Suscripcion.conjunto_id)
                .filter(Conjunto.code == datos["codigo"])
                .first()
            )
            assert suscripcion is not None
            assert suscripcion.estado == "pendiente"
            assert suscripcion.ultimo_error == suscripciones.ERROR_PAGO_SIN_CONFIGURAR
            solicitud = suscripciones.solicitud_manual_pendiente(db, suscripcion.id)
            assert solicitud is not None
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_plataforma_configura_precio_limite_gracia_y_correo(client):
    sufijo = uuid4().hex[:6]
    super_user, super_pass = _crear_superadmin(sufijo)
    with SessionLocal() as db:
        original = suscripciones.obtener_config(db, crear=True)
        valores_originales = (
            original.precio_cop,
            original.limite_usuarios,
            original.max_conjuntos_organizacion,
            original.dias_gracia,
            original.email_soporte,
        )
    try:
        plataforma = TestClient(app)
        login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)
        r = plataforma.patch(
            "/api/plataforma/suscripciones/config",
            json={
                "precio_cop": 51000,
                "limite_usuarios": 12000,
                "max_conjuntos_organizacion": 12,
                "dias_gracia": 7,
                "email_soporte": "soporte_prueba@example.com",
            },
        )
        assert r.status_code == 200, r.text
        assert r.json()["config"]["precio_cop"] == 51000
        assert r.json()["config"]["max_conjuntos_organizacion"] == 12
        panel = plataforma.get("/plataforma").text
        assert "51.000 COP" in panel
        assert "soporte_prueba@example.com" in panel
        r = plataforma.patch(
            "/api/plataforma/suscripciones/config",
            json={
                "precio_cop": 100,
                "limite_usuarios": 10000,
                "max_conjuntos_organizacion": 12,
                "dias_gracia": 5,
                "email_soporte": "soporte_prueba@example.com",
            },
        )
        assert r.status_code == 400
    finally:
        with SessionLocal() as db:
            reg = suscripciones.obtener_config(db, crear=True)
            (
                reg.precio_cop,
                reg.limite_usuarios,
                reg.max_conjuntos_organizacion,
                reg.dias_gracia,
                reg.email_soporte,
            ) = valores_originales
            db.commit()
        _borrar_superadmin(super_user)

@pytest.mark.parametrize(
    ("idioma", "texto_landing", "texto_venta", "texto_datos", "texto_condiciones"),
    [
        ("es", "Suscribir mi conjunto", "Suscribe tu conjunto a VIE", "Tus datos personales", "Datos personales y privacidad"),
        ("en", "Subscribe my community", "Subscribe your community to VIE", "Your personal data", "Personal data and privacy"),
        ("pt", "Assinar meu condomínio", "Assine seu condomínio ao VIE", "Seus dados pessoais", "Dados pessoais e privacidade"),
        ("fr", "Abonner mon immeuble", "Abonnez votre immeuble à VIE", "Vos données personnelles", "Données personnelles et confidentialité"),
    ],
)
def test_landing_venta_y_condiciones_en_cuatro_idiomas(
    client, idioma, texto_landing, texto_venta, texto_datos, texto_condiciones
):
    client.cookies.set("vie_idioma", idioma)
    try:
        landing = client.get("/")
        assert landing.status_code == 200
        assert texto_landing in landing.text
        venta = client.get("/suscribirse")
        assert venta.status_code == 200
        assert texto_venta in venta.text
        assert texto_datos in venta.text
        assert 'href="/condiciones#datos"' in venta.text
        condiciones = client.get("/condiciones")
        assert condiciones.status_code == 200
        assert "VIE" in condiciones.text
        assert 'id="datos"' in condiciones.text
        assert texto_condiciones in condiciones.text
    finally:
        client.cookies.clear()


@pytest.mark.parametrize(
    ("idioma", "titulo_porteria", "etiqueta_requerido", "datos_ejemplo"),
    [
        ("es", "Mejor desempeño en portería", "Requerido", "Datos de ejemplo"),
        ("en", "Best performance at the gate", "Required", "Sample data"),
        ("pt", "Melhor desempenho na portaria", "Obrigatório", "Dados de exemplo"),
        ("fr", "De meilleures performances à la guérite", "Requis", "Données d’exemple"),
    ],
)
def test_landing_dispositivos_y_demo_en_cuatro_idiomas(
    client, idioma, titulo_porteria, etiqueta_requerido, datos_ejemplo
):
    client.cookies.set("vie_idioma", idioma)
    try:
        landing = client.get("/")
        assert landing.status_code == 200
        html = landing.text
        assert 'id="dispositivos"' in html
        assert 'id="landing-demo"' in html
        assert "data-demo" in html
        assert "data-demo-control hidden" in html
        assert 'data-escena="pase"' in html
        assert 'data-escena="paquete" hidden' in html
        assert 'data-paso="paquete"' in html
        assert '<dl class="landing-dispositivo-lista">' in html
        assert titulo_porteria in html
        assert etiqueta_requerido in html
        assert datos_ejemplo in html
        assert "landing-demo-pase.webp" in html
        assert "landing-demo-paquetes.webp" in html
        assert "landing-demo-porteria.webp" in html
        assert "/static/js/landing.js?v=" in html
        assert "landing-porteria.png" not in html
        assert "landing-flotante" not in html
    finally:
        client.cookies.clear()


def test_gracia_con_preapproval_no_ofrece_segundo_checkout(monkeypatch):
    sufijo = uuid4().hex[:8]
    ahora = utcnow()
    datos = _entorno_con_suscripcion(
        sufijo,
        estado="activa",
        periodo_fin=ahora - timedelta(days=1),
        gracia_hasta=ahora + timedelta(days=1),
        preapproval_id="pre-gracia",
    )
    try:
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            resumen = suscripciones.resumen_suscripcion(db, suscripcion.conjunto)
            assert resumen["estado"] == "gracia"
            assert resumen["pago_automatico"] is True
            assert resumen["puede_pagar"] is False
            assert resumen["puede_cancelar"] is True

        monkeypatch.setenv("VIE_MERCADOPAGO_ACCESS_TOKEN_TEST", "TEST-token")
        monkeypatch.setattr(
            mercadopago,
            "crear_preapproval",
            lambda **kwargs: pytest.fail("no debe crear otro checkout en gracia"),
        )
        admin = TestClient(app)
        login(admin, datos["admin_user"], conjunto=datos["codigo"])
        r = admin.post(
            "/suscripcion/pagar",
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert "pago_activo" in r.headers["location"]
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_pago_aprobado_restaura_proveedor_mercadopago():
    sufijo = uuid4().hex[:8]
    datos = _entorno_con_suscripcion(sufijo, estado="pendiente", periodo_fin=utcnow())
    try:
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            suscripcion.periodo_fin = None
            suscripcion.periodo_inicio = None
            suscripcion.proveedor = "manual"
            db.commit()
            assert suscripciones.registrar_pago_aprobado(
                db,
                suscripcion,
                referencia=f"mp:restaura-{sufijo}",
                monto=50000,
                moneda="COP",
            )
            db.refresh(suscripcion)
            assert suscripcion.proveedor == "mercadopago"
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_fallo_al_crear_preapproval_conserva_el_anterior(monkeypatch):
    sufijo = uuid4().hex[:8]
    ahora = utcnow()
    datos = _entorno_con_suscripcion(
        sufijo,
        estado="activa",
        periodo_fin=ahora - timedelta(days=10),
        gracia_hasta=ahora - timedelta(days=5),
        preapproval_id="pre-anterior",
    )
    try:
        cancelados = []
        monkeypatch.setenv("VIE_MERCADOPAGO_ACCESS_TOKEN_TEST", "TEST-token")
        monkeypatch.setattr(
            mercadopago,
            "crear_preapproval",
            lambda **kwargs: (_ for _ in ()).throw(
                mercadopago.MercadoPagoError("fallo", status=502)
            ),
        )
        monkeypatch.setattr(
            mercadopago, "cancelar_preapproval", lambda pid: cancelados.append(pid)
        )
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            with pytest.raises(mercadopago.MercadoPagoError):
                suscripciones.iniciar_pago_mercadopago(
                    db, suscripcion, base_url="https://vie.example"
                )
            db.refresh(suscripcion)
            assert suscripcion.preapproval_id == "pre-anterior"
        assert cancelados == []
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_firma_webhook_rechaza_manifiesto_parcial_y_milisegundos():
    ahora = 1_700_000_000
    firma = _firma_webhook("secreto", "777", "req-1", ts=ahora)
    assert mercadopago.validar_firma_webhook(firma, "req-1", "777", "secreto", ahora=ahora)
    assert not mercadopago.validar_firma_webhook(firma, "req-1", "", "secreto", ahora=ahora)
    assert not mercadopago.validar_firma_webhook(firma, "", "777", "secreto", ahora=ahora)
    firma_ms = _firma_webhook("secreto", "777", "req-1", ts=ahora * 1000)
    assert not mercadopago.validar_firma_webhook(
        firma_ms, "req-1", "777", "secreto", ahora=ahora
    )
    firma_unicode = f"ts={ahora},v1=" + "ñ" * 64
    assert not mercadopago.validar_firma_webhook(
        firma_unicode, "req-1", "777", "secreto", ahora=ahora
    )


def test_pago_con_preapproval_distinto_no_extiende_suscripcion(monkeypatch):
    sufijo = uuid4().hex[:8]
    datos = _entorno_con_suscripcion(sufijo, preapproval_id="pre-ok")
    try:
        pago = {
            "id": 991,
            "status": "approved",
            "transaction_amount": 50000,
            "currency_id": "COP",
            "preapproval_id": "pre-otro",
            "external_reference": f"vie-suscripcion-{datos['suscripcion_id']}",
        }
        monkeypatch.setattr(mercadopago, "consultar_pago", lambda _id: pago)
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            fin_anterior = suscripcion.periodo_fin
            assert suscripciones.sincronizar_pago_por_id(db, "991") is None
            db.refresh(suscripcion)
            assert suscripcion.periodo_fin == fin_anterior
            assert db.query(PagoSuscripcion).filter(
                PagoSuscripcion.suscripcion_id == suscripcion.id
            ).count() == 0
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_estado_publico_valida_token(client):
    sufijo = uuid4().hex[:8]
    datos = _entorno_con_suscripcion(sufijo)
    try:
        with SessionLocal() as db:
            token = db.get(Suscripcion, datos["suscripcion_id"]).checkout_token
        r = client.get(f"/api/suscripcion/estado/{token}")
        assert r.status_code == 200, r.text
        assert r.json()["estado"] == "activa"
        assert client.get("/api/suscripcion/estado/corto").status_code == 404
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_estado_efectivo_no_da_gracia_a_cancelada_ni_pendiente():
    ahora = utcnow()
    cancelada = Suscripcion(
        estado="cancelada",
        periodo_fin=ahora - timedelta(days=1),
        gracia_hasta=ahora + timedelta(days=5),
    )
    assert suscripciones.estado_efectivo(cancelada, ahora) == "cancelada"
    cancelada.estado = "pendiente"
    assert suscripciones.estado_efectivo(cancelada, ahora) == "pendiente"


def test_activar_manual_atiende_una_solicitud_y_es_idempotente_por_referencia():
    sufijo = uuid4().hex[:8]
    datos = _entorno_con_suscripcion(sufijo, estado="pendiente", periodo_fin=utcnow())
    try:
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            suscripcion.periodo_fin = None
            suscripcion.periodo_inicio = None
            primera = SolicitudPagoManual(
                suscripcion_id=suscripcion.id, estado="pendiente", nota="uno"
            )
            segunda = SolicitudPagoManual(
                suscripcion_id=suscripcion.id, estado="pendiente", nota="dos"
            )
            db.add_all([primera, segunda])
            db.commit()
            db.refresh(primera)
            db.refresh(segunda)

            pago = suscripciones.activar_manual(
                db,
                suscripcion,
                actor="prueba",
                referencia=f"TRF-{sufijo}",
                monto=50000,
                solicitud_id=primera.id,
            )
            db.refresh(primera)
            db.refresh(segunda)
            assert primera.estado == "atendida"
            assert segunda.estado == "pendiente"

            repetido = suscripciones.activar_manual(
                db,
                suscripcion,
                actor="prueba",
                referencia=f"TRF-{sufijo}",
                monto=50000,
                solicitud_id=segunda.id,
            )
            assert repetido.id == pago.id
            assert db.query(PagoSuscripcion).filter(
                PagoSuscripcion.suscripcion_id == suscripcion.id
            ).count() == 1
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_panel_pagos_manuales_muestra_pendientes_historial_y_precio_por_fila(client):
    sufijo = uuid4().hex[:6]
    datos = _entorno_con_suscripcion(sufijo, estado="activa")
    super_user, super_pass = _crear_superadmin(sufijo)
    ahora = utcnow()
    try:
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            suscripcion.precio_cop = 47000
            pendiente = SolicitudPagoManual(
                suscripcion_id=suscripcion.id,
                estado="pendiente",
                nota="Transferencia <b>segura</b>",
            )
            atendida = SolicitudPagoManual(
                suscripcion_id=suscripcion.id,
                estado="atendida",
                nota="nota atendida",
                atendida_en=ahora - timedelta(days=1),
                atendida_por="super_atendio",
            )
            descartada = SolicitudPagoManual(
                suscripcion_id=suscripcion.id,
                estado="descartada",
                nota="nota descartada",
                atendida_en=ahora - timedelta(days=2),
                atendida_por="super_descarto",
            )
            pago = PagoSuscripcion(
                suscripcion_id=suscripcion.id,
                proveedor="manual",
                referencia=f"manual:ref:interno-{sufijo}",
                monto_cop=47000,
                moneda="COP",
                pagado_en=ahora - timedelta(days=3),
                periodo_inicio=ahora - timedelta(days=3),
                periodo_fin=ahora + timedelta(days=27),
                registrado_por="super_hist",
                detalle="TRF-HIST-001",
            )
            db.add_all([pendiente, atendida, descartada, pago])
            db.commit()
            db.refresh(pendiente)
            pendiente_id = pendiente.id

        plataforma = TestClient(app)
        login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)
        r = plataforma.get("/plataforma")
        assert r.status_code == 200
        html = r.text
        assert html.index('id="pagos-manuales"') < html.index('id="suscripciones-config"')
        seccion = re.search(
            r'<section class="card" id="pagos-manuales".*?\n</section>', html, re.S
        )
        assert seccion is not None
        bloque = seccion.group(0)

        assert "Pagos manuales" in bloque
        assert "1 solicitud pendiente" in bloque
        assert "Organización y conjunto" in bloque
        assert 'class="pagos-manuales-celda"' in bloque
        assert f'data-solicitud-id="{pendiente_id}"' in bloque
        assert 'data-suscripcion-accion="solicitud-activar"' in bloque
        assert 'data-suscripcion-accion="solicitud-descartar"' in bloque
        assert f'data-organizacion="Org entorno {sufijo}"' in bloque
        assert f'data-conjunto="Entorno {sufijo}"' in bloque
        assert f'data-codigo="{datos["codigo"]}"' in bloque
        assert f'data-admin="{datos["admin_user"]}"' in bloque
        assert 'data-precio="47000"' in bloque
        assert 'data-precio-texto="47.000 COP"' in bloque
        assert "47.000 COP" in bloque
        assert "Transferencia &lt;b&gt;segura&lt;/b&gt;" in bloque
        assert "Transferencia <b>segura</b>" not in bloque
        assert "TRF-HIST-001" in bloque
        assert f"manual:ref:interno-{sufijo}" not in bloque
        assert "super_hist" in bloque
        assert "super_atendio" in bloque
        assert "super_descarto" in bloque
        assert "nota atendida" in bloque
        assert "nota descartada" in bloque
        assert "Atendida" in bloque
        assert "Descartada" in bloque
        assert 'aria-modal="true"' not in bloque
        assert 'aria-labelledby="dialogo-activar-pago-manual-titulo"' in bloque
        assert 'aria-labelledby="dialogo-descartar-solicitud-titulo"' in bloque
        assert 'role="alert"' in bloque
        assert 'role="status"' in bloque
        assert 'scope="col"' in bloque

        inicio_susc = html.index('id="suscripciones-config"')
        bloque_suscripciones = html[inicio_susc : html.index("</details>", inicio_susc)]
        assert "data-suscripcion-accion" not in bloque_suscripciones
        assert "Solicitudes de pago manual" not in bloque_suscripciones
        assert 'href="#pagos-manuales"' in bloque_suscripciones
        assert "Ver solicitud" in bloque_suscripciones
        assert "1 solicitud manual" in bloque_suscripciones
        assert "1 solicitudes manuales" not in bloque_suscripciones
    finally:
        _borrar_superadmin(super_user)
        _limpiar_por_codigo(datos["codigo"])


def test_api_rechaza_referencia_duplicada_sin_atender_otra_solicitud(client):
    sufijo = uuid4().hex[:6]
    datos = _entorno_con_suscripcion(sufijo, estado="pendiente")
    super_user, super_pass = _crear_superadmin(sufijo)
    try:
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            primera = SolicitudPagoManual(
                suscripcion_id=suscripcion.id, estado="pendiente", nota="uno"
            )
            segunda = SolicitudPagoManual(
                suscripcion_id=suscripcion.id, estado="pendiente", nota="dos"
            )
            db.add_all([primera, segunda])
            db.commit()
            db.refresh(primera)
            db.refresh(segunda)
            primera_id = primera.id
            segunda_id = segunda.id

        plataforma = TestClient(app)
        login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)
        r = plataforma.post(
            f"/api/plataforma/suscripciones/solicitudes/{primera_id}/activar",
            json={"referencia": "TRF-DUP", "monto": 51000},
        )
        assert r.status_code == 200, r.text
        assert r.json()["periodo_fin"]
        repetida_atendida = plataforma.post(
            f"/api/plataforma/suscripciones/solicitudes/{primera_id}/activar",
            json={"referencia": "TRF-OTRA", "monto": 50000},
        )
        assert repetida_atendida.status_code == 400
        assert (
            repetida_atendida.headers.get("X-Vie-Error")
            == "suscripcion.error.solicitud_atendida"
        )
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            periodo_fin_primero = suscripcion.periodo_fin
            pago = (
                db.query(PagoSuscripcion)
                .filter(PagoSuscripcion.suscripcion_id == suscripcion.id)
                .one()
            )
            pago_id = pago.id
            assert pago.monto_cop == 51000
            assert "51000 distinto de 50000" in (pago.detalle or "")

        r = plataforma.post(
            f"/api/plataforma/suscripciones/solicitudes/{segunda_id}/activar",
            json={"referencia": "  trf-dup  ", "monto": 50000},
        )
        assert r.status_code == 400
        assert r.headers.get("X-Vie-Error") == "suscripcion.error.referencia_duplicada"
        detalle = r.json()["detail"]
        assert "referencia" in detalle.lower()
        assert "pendiente" in detalle.lower()
        with SessionLocal() as db:
            segunda = db.get(SolicitudPagoManual, segunda_id)
            assert segunda.estado == "pendiente"
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            assert suscripcion.periodo_fin == periodo_fin_primero
            assert (
                db.query(PagoSuscripcion)
                .filter(PagoSuscripcion.suscripcion_id == suscripcion.id)
                .count()
                == 1
            )
            repetido = suscripciones.activar_manual(
                db,
                suscripcion,
                actor="prueba",
                referencia="trf-dup",
                monto=50000,
                solicitud_id=segunda_id,
            )
            assert repetido.id == pago_id
            db.refresh(segunda)
            assert segunda.estado == "pendiente"
    finally:
        _borrar_superadmin(super_user)
        _limpiar_por_codigo(datos["codigo"])


def test_api_rechaza_referencia_larga_sin_atender_solicitud(client):
    sufijo = uuid4().hex[:6]
    datos = _entorno_con_suscripcion(sufijo, estado="pendiente")
    super_user, super_pass = _crear_superadmin(sufijo)
    try:
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            primera = SolicitudPagoManual(
                suscripcion_id=suscripcion.id, estado="pendiente", nota="uno"
            )
            segunda = SolicitudPagoManual(
                suscripcion_id=suscripcion.id, estado="pendiente", nota="dos"
            )
            db.add_all([primera, segunda])
            db.commit()
            db.refresh(primera)
            db.refresh(segunda)
            primera_id = primera.id
            segunda_id = segunda.id
            periodo_fin_original = suscripcion.periodo_fin

        plataforma = TestClient(app)
        login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)
        larga = "X" * 501
        r = plataforma.post(
            f"/api/plataforma/suscripciones/solicitudes/{primera_id}/activar",
            json={"referencia": f"  {larga}  ", "monto": 50000},
        )
        assert r.status_code == 400
        detalle = r.json()["detail"]
        assert "500" in detalle
        assert "pendiente" in detalle.lower()
        with SessionLocal() as db:
            assert db.get(SolicitudPagoManual, primera_id).estado == "pendiente"
            assert (
                db.query(PagoSuscripcion)
                .filter(PagoSuscripcion.suscripcion_id == datos["suscripcion_id"])
                .count()
                == 0
            )
            assert db.get(Suscripcion, datos["suscripcion_id"]).periodo_fin == periodo_fin_original

        r = plataforma.post(
            f"/api/plataforma/suscripciones/{datos['suscripcion_id']}/activar",
            json={"referencia": larga, "monto": 50000},
        )
        assert r.status_code == 400
        with SessionLocal() as db:
            assert db.get(SolicitudPagoManual, segunda_id).estado == "pendiente"
            assert (
                db.query(PagoSuscripcion)
                .filter(PagoSuscripcion.suscripcion_id == datos["suscripcion_id"])
                .count()
                == 0
            )

        valida = "X" * 500
        r = plataforma.post(
            f"/api/plataforma/suscripciones/solicitudes/{primera_id}/activar",
            json={"referencia": f"  {valida}  ", "monto": 50000},
        )
        assert r.status_code == 200, r.text
        with SessionLocal() as db:
            assert db.get(SolicitudPagoManual, primera_id).estado == "atendida"
            pago = (
                db.query(PagoSuscripcion)
                .filter(PagoSuscripcion.suscripcion_id == datos["suscripcion_id"])
                .one()
            )
            assert pago.detalle == valida
    finally:
        _borrar_superadmin(super_user)
        _limpiar_por_codigo(datos["codigo"])


def test_webhook_acepta_data_id_en_cuerpo_y_rechaza_json_invalido(client, monkeypatch):
    secreto = "secreto-webhook-test"
    monkeypatch.setenv("VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST", secreto)
    capturado = {}
    monkeypatch.setattr(
        suscripciones,
        "sincronizar_cobro_autorizado_por_id",
        lambda db, data_id: capturado.setdefault("id", data_id),
    )
    firma = _firma_webhook(secreto, "777", "req-1")
    cuerpo = {"type": "subscription_authorized_payment", "data": {"id": "777"}}
    r = client.post(
        "/webhooks/mercadopago",
        json=cuerpo,
        headers={"x-request-id": "req-1", "x-signature": firma},
    )
    assert r.status_code == 200, r.text
    assert capturado["id"] == "777"

    r = client.post(
        "/webhooks/mercadopago",
        content=b"{",
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 400


def test_webhook_traduce_error_de_mercado_pago(client, monkeypatch):
    secreto = "secreto-webhook-test"
    monkeypatch.setenv("VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST", secreto)
    monkeypatch.setattr(
        suscripciones,
        "sincronizar_pago_por_id",
        lambda db, data_id: (_ for _ in ()).throw(
            mercadopago.MercadoPagoError("fallo", status=500)
        ),
    )
    firma = _firma_webhook(secreto, "555", "req-1")
    r = client.post(
        "/webhooks/mercadopago?data.id=555",
        json={"type": "payment", "data": {"id": "555"}},
        headers={"x-request-id": "req-1", "x-signature": firma},
    )
    assert r.status_code == 502


def test_webhook_rechaza_data_id_distinto_entre_query_y_cuerpo(client, monkeypatch):
    secreto = "secreto-webhook-test"
    monkeypatch.setenv("VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST", secreto)
    firma = _firma_webhook(secreto, "777", "req-1")
    r = client.post(
        "/webhooks/mercadopago?data.id=777",
        json={"type": "subscription_authorized_payment", "data": {"id": "999"}},
        headers={"x-request-id": "req-1", "x-signature": firma},
    )
    assert r.status_code == 400


def test_webhook_pago_reintenta_si_cobro_autorizado_no_esta_disponible(
    client, monkeypatch
):
    sufijo = uuid4().hex[:8]
    datos = _entorno_con_suscripcion(
        sufijo, estado="pendiente", preapproval_id="pre-race-pago"
    )
    secreto = "secreto-webhook-test"
    monkeypatch.setenv("VIE_MERCADOPAGO_ACCESS_TOKEN_TEST", "TEST-token")
    monkeypatch.setenv("VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST", secreto)
    pago = {
        "id": 901,
        "status": "approved",
        "transaction_amount": 50000,
        "currency_id": "COP",
        "external_reference": f"vie-suscripcion-{datos['suscripcion_id']}",
        "status_detail": "accredited",
    }
    cobro = {
        "id": 902,
        "preapproval_id": "pre-race-pago",
        "transaction_amount": 50000,
        "currency_id": "COP",
        "status": "processed",
        "payment": {"id": 901, "status": "approved", "status_detail": "accredited"},
    }
    respuestas = [None, cobro]

    def _buscar_autorizado(_pago_id):
        return respuestas.pop(0) if respuestas else cobro

    monkeypatch.setattr(mercadopago, "consultar_pago", lambda _id: pago)
    monkeypatch.setattr(
        mercadopago, "buscar_autorizado_por_pago", _buscar_autorizado
    )
    try:
        firma = _firma_webhook(secreto, "901", "req-pago-race")
        r = client.post(
            "/webhooks/mercadopago?data.id=901",
            json={"type": "payment", "data": {"id": "901"}},
            headers={"x-request-id": "req-pago-race", "x-signature": firma},
        )
        assert r.status_code == 502
        with SessionLocal() as db:
            assert db.get(Suscripcion, datos["suscripcion_id"]).estado == "pendiente"

        firma2 = _firma_webhook(secreto, "901", "req-pago-race-2")
        r = client.post(
            "/webhooks/mercadopago?data.id=901",
            json={"type": "payment", "data": {"id": "901"}},
            headers={"x-request-id": "req-pago-race-2", "x-signature": firma2},
        )
        assert r.status_code == 200
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            assert suscripcion.estado == "activa"
            assert (
                db.query(PagoSuscripcion)
                .filter(PagoSuscripcion.suscripcion_id == suscripcion.id)
                .count()
                == 1
            )
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_webhook_cobro_autorizado_reintenta_sin_pago_final(client, monkeypatch):
    sufijo = uuid4().hex[:8]
    datos = _entorno_con_suscripcion(
        sufijo, estado="pendiente", preapproval_id="pre-race-cobro"
    )
    secreto = "secreto-webhook-test"
    monkeypatch.setenv("VIE_MERCADOPAGO_ACCESS_TOKEN_TEST", "TEST-token")
    monkeypatch.setenv("VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST", secreto)
    cobro = {
        "id": 904,
        "preapproval_id": "pre-race-cobro",
        "transaction_amount": 50000,
        "currency_id": "COP",
        "status": "processed",
        "payment": {"id": 903, "status": "in_process"},
    }
    monkeypatch.setattr(mercadopago, "consultar_autorizado", lambda _id: cobro)
    try:
        firma = _firma_webhook(secreto, "904", "req-cobro-race")
        r = client.post(
            "/webhooks/mercadopago?data.id=904",
            json={"type": "subscription_authorized_payment", "data": {"id": "904"}},
            headers={"x-request-id": "req-cobro-race", "x-signature": firma},
        )
        assert r.status_code == 502
        with SessionLocal() as db:
            assert db.get(Suscripcion, datos["suscripcion_id"]).estado == "pendiente"

        cobro["payment"] = {
            "id": 903,
            "status": "approved",
            "status_detail": "accredited",
        }
        firma2 = _firma_webhook(secreto, "904", "req-cobro-race-2")
        r = client.post(
            "/webhooks/mercadopago?data.id=904",
            json={"type": "subscription_authorized_payment", "data": {"id": "904"}},
            headers={"x-request-id": "req-cobro-race-2", "x-signature": firma2},
        )
        assert r.status_code == 200
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            assert suscripcion.estado == "activa"
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_suscribirse_rechaza_origen_externo(client):
    datos = _datos_alta(uuid4().hex[:6])
    r = client.post(
        "/suscribirse",
        data={**datos, "accion": "manual"},
        headers={"Origin": "https://example.invalid"},
        follow_redirects=False,
    )
    assert r.status_code == 403
    r = client.post(
        "/suscribirse",
        data={**datos, "accion": "manual"},
        follow_redirects=False,
    )
    assert r.status_code == 403


def test_cancelar_en_mercado_pago_trata_404_como_cancelada(monkeypatch):
    sufijo = uuid4().hex[:8]
    datos = _entorno_con_suscripcion(
        sufijo,
        estado="activa",
        periodo_fin=utcnow() + timedelta(days=5),
        preapproval_id="pre-ya-cancelado",
    )
    try:
        monkeypatch.setenv("VIE_MERCADOPAGO_ACCESS_TOKEN_TEST", "TEST-token")
        monkeypatch.setattr(
            mercadopago,
            "cancelar_preapproval",
            lambda _id: (_ for _ in ()).throw(
                mercadopago.MercadoPagoError("no encontrado", status=404)
            ),
        )
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            result = suscripciones.cancelar_en_mercado_pago(db, suscripcion)
            assert result.estado == "cancelada"
            assert result.cancelar_al_final is True
    finally:
        _limpiar_por_codigo(datos["codigo"])


def test_plan_organizacion_agrega_conjuntos_y_respeta_limite(client):
    sufijo = uuid4().hex[:8]
    datos = _entorno_con_suscripcion(sufijo)
    codigo_nuevo = f"o{sufijo}"
    codigo_extra = f"x{sufijo}"
    with SessionLocal() as db:
        cfg = suscripciones.obtener_config(db, crear=True)
        max_anterior = cfg.max_conjuntos_organizacion
        cfg.max_conjuntos_organizacion = 2
        db.commit()
    try:
        venta = client.get("/suscribirse")
        assert "VIE Organización" in venta.text
        assert "soporte@vie-app.co" in venta.text
        condiciones = client.get("/condiciones")
        assert "soporte@vie-app.co" in condiciones.text

        admin = TestClient(app)
        login(admin, datos["admin_user"], conjunto=datos["codigo"])
        pagina = admin.get("/suscripcion")
        assert pagina.status_code == 200
        assert "Plan para organizaciones" in pagina.text
        assert "1 de 2" in pagina.text

        r = admin.post(
            "/suscripcion/organizacion/conjuntos",
            data={
                "conjunto": f"Segundo {sufijo}",
                "codigo": codigo_nuevo,
                "pais": "CO",
                "accion": "manual",
            },
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303, r.text
        assert r.headers["location"].startswith("/suscripcion/estado/")
        assert "manual=1" in r.headers["location"]
        assert admin.get(r.headers["location"]).status_code == 200

        with SessionLocal() as db:
            original = db.get(Conjunto, datos["conjunto_id"])
            segundo = db.query(Conjunto).filter(Conjunto.code == codigo_nuevo).one()
            assert segundo.organization_id == original.organization_id
            assert segundo.active is False
            admin_original = db.get(User, datos["admin_id"])
            nuevo_admin = (
                db.query(User)
                .filter(User.conjunto_id == segundo.id, User.role == "admin")
                .one()
            )
            assert nuevo_admin.username == admin_original.username
            assert nuevo_admin.password_hash == admin_original.password_hash
            assert nuevo_admin.email == admin_original.email
            assert nuevo_admin.active is False
            nueva_susc = (
                db.query(Suscripcion)
                .filter(Suscripcion.conjunto_id == segundo.id)
                .one()
            )
            assert nueva_susc.estado == "pendiente"
            assert nueva_susc.precio_cop == 50000
            assert suscripciones.solicitud_manual_pendiente(db, nueva_susc.id) is not None
            suscripciones.activar_manual(
                db,
                nueva_susc,
                actor="prueba",
                referencia=f"org-{sufijo}",
                monto=50000,
            )
            segundo_id = segundo.id
            organizacion_id = segundo.organization_id

        cliente_nuevo = TestClient(app)
        login(cliente_nuevo, datos["admin_user"], conjunto=codigo_nuevo)
        assert cliente_nuevo.get("/admin").status_code == 200

        rechazada = admin.post(
            "/suscripcion/organizacion/conjuntos",
            data={
                "conjunto": f"Tercero {sufijo}",
                "codigo": codigo_extra,
                "pais": "CO",
                "accion": "manual",
            },
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert rechazada.status_code == 400
        assert "máximo de 2 conjuntos" in rechazada.text
        with SessionLocal() as db:
            assert (
                db.query(Conjunto)
                .filter(Conjunto.organization_id == organizacion_id)
                .count()
                == 2
            )
            assert db.query(Conjunto).filter(Conjunto.code == codigo_extra).first() is None
            assert db.get(Conjunto, segundo_id).active is True
    finally:
        with SessionLocal() as db:
            cfg = suscripciones.obtener_config(db, crear=True)
            cfg.max_conjuntos_organizacion = max_anterior
            db.commit()
        _limpiar_por_codigo(codigo_nuevo)
        _limpiar_por_codigo(datos["codigo"])


def test_plan_organizacion_mercadopago_crea_preapproval_propio(client, monkeypatch):
    sufijo = uuid4().hex[:8]
    datos = _entorno_con_suscripcion(sufijo)
    codigo_nuevo = f"m{sufijo}"
    monkeypatch.setenv("VIE_MERCADOPAGO_ACCESS_TOKEN_TEST", "TEST-access-token")
    capturado = {}
    monkeypatch.setattr(
        mercadopago,
        "crear_preapproval",
        lambda **kwargs: capturado.update(kwargs)
        or {
            "id": "pre-org-123",
            "init_point": "https://checkout.mercadopago.test/pre-org-123",
            "sandbox_init_point": "https://sandbox.mercadopago.test/pre-org-123",
        },
    )
    try:
        admin = TestClient(app)
        login(admin, datos["admin_user"], conjunto=datos["codigo"])
        r = admin.post(
            "/suscripcion/organizacion/conjuntos",
            data={
                "conjunto": f"MP {sufijo}",
                "codigo": codigo_nuevo,
                "pais": "CO",
                "accion": "mercadopago",
            },
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303, r.text
        assert r.headers["location"].startswith("https://sandbox.mercadopago.test/")
        assert capturado["external_reference"].startswith("vie-suscripcion-")
        assert capturado["monto_cop"] == 50000
        with SessionLocal() as db:
            nuevo = db.query(Conjunto).filter(Conjunto.code == codigo_nuevo).one()
            suscripcion = (
                db.query(Suscripcion)
                .filter(Suscripcion.conjunto_id == nuevo.id)
                .one()
            )
            assert suscripcion.estado == "pendiente"
            assert suscripcion.preapproval_id == "pre-org-123"
            assert suscripcion.precio_cop == 50000
    finally:
        _limpiar_por_codigo(codigo_nuevo)
        _limpiar_por_codigo(datos["codigo"])


def test_plan_organizacion_registro_publico_compra_varios_conjuntos(client):
    sufijo = uuid4().hex[:8]
    codigo_uno = f"p1-{sufijo}"
    codigo_dos = f"p2-{sufijo}"
    codigo_org = f"org-plan-{sufijo}"
    datos = _datos_alta(sufijo)
    try:
        venta = client.get("/suscribirse")
        assert 'name="plan" value="organizacion"' in venta.text
        assert "data-cantidad-conjuntos" in venta.text
        assert 'name="codigo_organizacion"' in venta.text
        assert "suscripcion_plan.js" in venta.text
        r = client.post(
            "/suscribirse",
            data={
                **datos,
                "codigo_organizacion": codigo_org,
                "conjunto": f"Primero {sufijo}",
                "codigo": codigo_uno,
                "plan": "organizacion",
                "cantidad": "2",
                "conjunto_extra": f"Segundo {sufijo}",
                "codigo_extra": codigo_dos,
                "accion": "manual",
            },
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303, r.text
        assert r.headers["location"].startswith("/suscripcion/estado/")
        # Cookie firmada de conveniencia muestra únicamente org.code (cero PII) en /suscripcion/estado/<token>
        estado_propio = client.get(r.headers["location"])
        assert estado_propio.status_code == 200
        assert codigo_org in estado_propio.text
        assert datos["username"] not in estado_propio.text
        with SessionLocal() as db:
            org = db.query(Organization).filter(Organization.name == datos["organizacion"]).one()
            assert org.code == codigo_org
            conjuntos = (
                db.query(Conjunto)
                .filter(Conjunto.organization_id == org.id)
                .order_by(Conjunto.id)
                .all()
            )
            assert [c.code for c in conjuntos] == sorted([codigo_uno, codigo_dos])
            # Plan Organización crea una sola cuenta org_admin (sin duplicar admin locales)
            admins_locales = (
                db.query(User)
                .filter(User.conjunto_id.in_([c.id for c in conjuntos]))
                .all()
            )
            assert admins_locales == []
            org_admin = (
                db.query(User)
                .filter(User.organization_id == org.id, User.role == "org_admin")
                .one()
            )
            assert org_admin.username == datos["username"]
            assert org_admin.conjunto_id is None
            assert org_admin.active is False
            assert org_admin.pendiente_activacion_pago is True
            for conjunto in conjuntos:
                suscripcion = (
                    db.query(Suscripcion)
                    .filter(Suscripcion.conjunto_id == conjunto.id)
                    .one()
                )
                assert suscripcion.estado == "pendiente"
                assert suscripciones.solicitud_manual_pendiente(db, suscripcion.id) is not None
                assert suscripcion.admin_id == org_admin.id
    finally:
        _limpiar_por_codigo(codigo_uno)
        _limpiar_por_codigo(codigo_dos)


def test_plan_organizacion_compra_varios_conjuntos_desde_panel(client):
    sufijo = uuid4().hex[:8]
    datos = _entorno_con_suscripcion(sufijo)
    codigo_uno = f"b1-{sufijo}"
    codigo_dos = f"b2-{sufijo}"
    with SessionLocal() as db:
        cfg = suscripciones.obtener_config(db, crear=True)
        max_anterior = cfg.max_conjuntos_organizacion
        cfg.max_conjuntos_organizacion = 3
        db.commit()
    try:
        admin = TestClient(app)
        login(admin, datos["admin_user"], conjunto=datos["codigo"])
        r = admin.post(
            "/suscripcion/organizacion/conjuntos",
            data={
                "cantidad": "2",
                "conjunto": [f"Bloque Uno {sufijo}", f"Bloque Dos {sufijo}"],
                "codigo": [codigo_uno, codigo_dos],
                "pais": "CO",
                "accion": "manual",
            },
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303, r.text
        assert r.headers["location"] == "/suscripcion?aviso=conjuntos_agregados"
        pagina = admin.get(r.headers["location"])
        assert pagina.status_code == 200
        assert "Conjuntos de la organización" in pagina.text
        assert codigo_uno in pagina.text
        assert codigo_dos in pagina.text
        with SessionLocal() as db:
            original = db.get(Conjunto, datos["conjunto_id"])
            conjuntos = (
                db.query(Conjunto)
                .filter(Conjunto.organization_id == original.organization_id)
                .all()
            )
            assert len(conjuntos) == 3
            for codigo in (codigo_uno, codigo_dos):
                conjunto = next(c for c in conjuntos if c.code == codigo)
                suscripcion = (
                    db.query(Suscripcion)
                    .filter(Suscripcion.conjunto_id == conjunto.id)
                    .one()
                )
                assert suscripciones.solicitud_manual_pendiente(db, suscripcion.id) is not None
    finally:
        with SessionLocal() as db:
            cfg = suscripciones.obtener_config(db, crear=True)
            cfg.max_conjuntos_organizacion = max_anterior
            db.commit()
        _limpiar_por_codigo(codigo_uno)
        _limpiar_por_codigo(codigo_dos)
        _limpiar_por_codigo(datos["codigo"])


def test_plan_organizacion_lote_mercadopago_ofrece_pago_por_conjunto(client):
    sufijo = uuid4().hex[:8]
    datos = _entorno_con_suscripcion(sufijo)
    codigo_uno = f"m1-{sufijo}"
    codigo_dos = f"m2-{sufijo}"
    with SessionLocal() as db:
        cfg = suscripciones.obtener_config(db, crear=True)
        max_anterior = cfg.max_conjuntos_organizacion
        cfg.max_conjuntos_organizacion = 3
        db.commit()
    try:
        admin = TestClient(app)
        login(admin, datos["admin_user"], conjunto=datos["codigo"])
        r = admin.post(
            "/suscripcion/organizacion/conjuntos",
            data={
                "cantidad": "2",
                "conjunto": [f"Pago Uno {sufijo}", f"Pago Dos {sufijo}"],
                "codigo": [codigo_uno, codigo_dos],
                "pais": "CO",
                "accion": "mercadopago",
            },
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303, r.text
        assert r.headers["location"] == "/suscripcion?aviso=conjuntos_agregados"
        pagina = admin.get(r.headers["location"])
        assert pagina.status_code == 200
        assert pagina.text.count("Pagar con Mercado Pago") >= 2
        assert codigo_uno in pagina.text
        assert codigo_dos in pagina.text
        with SessionLocal() as db:
            for codigo in (codigo_uno, codigo_dos):
                conjunto = db.query(Conjunto).filter(Conjunto.code == codigo).one()
                suscripcion = (
                    db.query(Suscripcion)
                    .filter(Suscripcion.conjunto_id == conjunto.id)
                    .one()
                )
                assert suscripcion.estado == "pendiente"
                assert suscripcion.preapproval_id is None
    finally:
        with SessionLocal() as db:
            cfg = suscripciones.obtener_config(db, crear=True)
            cfg.max_conjuntos_organizacion = max_anterior
            db.commit()
        _limpiar_por_codigo(codigo_uno)
        _limpiar_por_codigo(codigo_dos)
        _limpiar_por_codigo(datos["codigo"])


def test_pagos_deshabilitados_bloquea_mp_y_conserva_manual(client):
    sufijo = uuid4().hex[:6]
    super_user, super_pass = _crear_superadmin(sufijo)
    with SessionLocal() as db:
        reg = suscripciones.obtener_config(db, crear=True)
        original = (
            reg.precio_cop,
            reg.limite_usuarios,
            reg.max_conjuntos_organizacion,
            reg.dias_gracia,
            reg.email_soporte,
            reg.pagos_habilitados,
        )
        reg.pagos_habilitados = False
        db.commit()
    datos = _datos_alta(sufijo)
    try:
        publico = TestClient(app)
        pagina = publico.get("/suscribirse")
        assert pagina.status_code == 200
        assert "pagos en línea están temporalmente deshabilitados" in pagina.text
        assert 'value="mercadopago" disabled' in pagina.text

        r = publico.post(
            "/suscribirse",
            data={**datos, "accion": "mercadopago"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 400
        assert "deshabilitados temporalmente" in r.text
        with SessionLocal() as db:
            assert (
                db.query(Conjunto).filter(Conjunto.code == datos["codigo"]).first()
                is None
            )

        r = publico.post(
            "/suscribirse",
            data={**datos, "accion": "manual"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        with SessionLocal() as db:
            conjunto = (
                db.query(Conjunto).filter(Conjunto.code == datos["codigo"]).first()
            )
            assert conjunto is not None
            suscripcion = (
                db.query(Suscripcion)
                .filter(Suscripcion.conjunto_id == conjunto.id)
                .one()
            )
            assert suscripcion.estado == "pendiente"
            assert suscripcion.ultimo_error is None

        plataforma = TestClient(app)
        login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)
        panel = plataforma.get("/plataforma")
        assert panel.status_code == 200
        assert 'name="pagos_habilitados"' in panel.text
        assert "Pagos deshabilitados" in panel.text
        r = plataforma.patch(
            "/api/plataforma/suscripciones/config",
            json={
                "precio_cop": original[0],
                "limite_usuarios": original[1],
                "max_conjuntos_organizacion": original[2],
                "dias_gracia": original[3],
                "email_soporte": original[4],
                "pagos_habilitados": True,
            },
        )
        assert r.status_code == 200, r.text
        assert r.json()["config"]["pagos_habilitados"] is True
    finally:
        with SessionLocal() as db:
            reg = suscripciones.obtener_config(db, crear=True)
            (
                reg.precio_cop,
                reg.limite_usuarios,
                reg.max_conjuntos_organizacion,
                reg.dias_gracia,
                reg.email_soporte,
                reg.pagos_habilitados,
            ) = original
            db.commit()
        _limpiar_por_codigo(datos["codigo"])
        _borrar_superadmin(super_user)
