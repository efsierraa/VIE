"""Correo y WhatsApp de paquetes con QR/URL pública de reclamo (#321).

Cubre el alta y edición del correo del tercero, la PII cifrada, el aviso
inmediato de residentes y terceros, los formatos QR/barras, el tope de
imágenes, los modos seco/error y las rutas públicas sin PII.
"""

import asyncio
import base64
import json
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs
from uuid import uuid4

import pytest
from sqlalchemy import text

from conftest import conjunto_test_id, crear_cuenta_activa, login

from app import integraciones, reclamo_paquete, recordatorios
from app.database import SessionLocal, engine
from app.models import Conjunto, EditLog, IntegrationSetting, NotificationLog, Package, User
from app.security import sign_package

FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
PNG = b"\x89PNG\r\n\x1a\n"


class Control:
    """Registra filas creadas por cada prueba para borrarlas al final."""

    def __init__(self):
        self.usernames: list[str] = []
        self.uuids: list[str] = []

    def usuario(self) -> str:
        username = f"cor321{uuid4().hex[:8]}"
        self.usernames.append(username)
        return username

    def paquete(self, uuid: str) -> str:
        self.uuids.append(uuid)
        return uuid


@pytest.fixture
def control():
    estado = Control()
    yield estado
    with SessionLocal() as db:
        ids = []
        if estado.uuids:
            ids = [
                fila[0]
                for fila in db.query(Package.id)
                .filter(Package.uuid.in_(estado.uuids))
                .all()
            ]
        if ids:
            db.query(NotificationLog).filter(
                NotificationLog.package_id.in_(ids)
            ).delete(synchronize_session=False)
            db.query(EditLog).filter(EditLog.entity_uuid.in_(estado.uuids)).delete(
                synchronize_session=False
            )
            db.query(Package).filter(Package.id.in_(ids)).delete(
                synchronize_session=False
            )
        if estado.usernames:
            db.query(User).filter(User.username.in_(estado.usernames)).delete(
                synchronize_session=False
            )
        db.commit()


class SinConfigurarFalso:
    habilitado_global = True
    configurado = False
    configurado_paquete = False
    modo = "sandbox"

    async def enviar(self, destinatario, asunto, texto):
        raise AssertionError("el adaptador sin configurar no debe abrir red")


@pytest.fixture(autouse=True)
def _sin_red(monkeypatch):
    """Por defecto ningún aviso abre red ni depende de credenciales guardadas."""
    monkeypatch.setattr(
        recordatorios,
        "adaptadores_actuales",
        lambda *args, **kwargs: {
            recordatorios.CANAL_EMAIL: SinConfigurarFalso(),
            recordatorios.CANAL_WHATSAPP: SinConfigurarFalso(),
        },
    )

    def red_prohibida(*args, **kwargs):
        raise AssertionError("la prueba no debe abrir red")

    monkeypatch.setattr(recordatorios, "urlopen", red_prohibida)
    monkeypatch.setattr(recordatorios.smtplib, "SMTP", red_prohibida)


class ConjuntoControl:
    def __init__(self):
        with SessionLocal() as db:
            conjunto = db.get(Conjunto, conjunto_test_id())
            self.original = {
                "formato_codigo": conjunto.formato_codigo,
                "email_habilitado": conjunto.email_habilitado,
                "whatsapp_habilitado": conjunto.whatsapp_habilitado,
            }

    def actualizar(self, **campos):
        with SessionLocal() as db:
            conjunto = db.get(Conjunto, conjunto_test_id())
            for campo, valor in campos.items():
                setattr(conjunto, campo, valor)
            db.commit()

    def restaurar(self):
        with SessionLocal() as db:
            conjunto = db.get(Conjunto, conjunto_test_id())
            for campo, valor in self.original.items():
                setattr(conjunto, campo, valor)
            db.commit()


@pytest.fixture
def configurar_conjunto():
    control_conjunto = ConjuntoControl()
    yield control_conjunto.actualizar
    control_conjunto.restaurar()


@pytest.fixture
def integracion_limpia(monkeypatch):
    monkeypatch.setenv("VIE_CREDENTIALS_KEY", "clave-correo-321")
    with SessionLocal() as db:
        existente = db.get(IntegrationSetting, 1)
        original = (
            None
            if existente is None
            else {
                columna.name: getattr(existente, columna.name)
                for columna in IntegrationSetting.__table__.columns
            }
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


def _crear_residente(
    control: Control, *, email: str | None = None, celular: str | None = None
) -> int:
    username = control.usuario()
    with SessionLocal() as db:
        usuario = User(
            username=username,
            password_hash="x",
            nombres="Correo",
            apellidos="Prueba",
            role="residente",
            conjunto_id=conjunto_test_id(),
            tower="4",
            apartment="401",
            email=email,
            celular=celular,
            active=True,
        )
        db.add(usuario)
        db.commit()
        return usuario.id


def _crear_paquete(
    control: Control,
    *,
    residente_id: int | None = None,
    tercero: bool = False,
    descripcion: str = "caja azul",
    guia: str | None = None,
    email: str | None = None,
    celular: str | None = None,
    nombre_tercero: str | None = None,
    status: str = "en_porteria",
    short_code: str | None = None,
    created_at: datetime | None = None,
    tower: str = "4",
    apartment: str = "401",
) -> int:
    codigo = short_code or ("C" + uuid4().hex[:6].upper())
    uuid = f"cor321-{uuid4().hex}"
    with SessionLocal() as db:
        if tercero:
            if residente_id is None:
                guarda = db.query(User).filter(User.username == "guarda1").one()
                residente_id = guarda.id
            fechas = {} if created_at is None else {"created_at": created_at}
            paquete = Package(
                conjunto_id=conjunto_test_id(),
                uuid=uuid,
                short_code=codigo,
                resident_id=residente_id,
                description=descripcion,
                numero_guia=guia,
                status=status,
                tercero=True,
                nombre_tercero=nombre_tercero or "Persona Tercera",
                tercero_nombres="Persona",
                tercero_apellidos="Tercera",
                tercero_celular=celular,
                tercero_email=email,
                tower=tower,
                apartment=apartment,
                **fechas,
            )
        else:
            if residente_id is None:
                residente_id = _crear_residente(control)
            fechas = {} if created_at is None else {"created_at": created_at}
            paquete = Package(
                conjunto_id=conjunto_test_id(),
                uuid=uuid,
                short_code=codigo,
                resident_id=residente_id,
                description=descripcion,
                numero_guia=guia,
                status=status,
                tercero=False,
                tower=tower,
                apartment=apartment,
                **fechas,
            )
        db.add(paquete)
        db.commit()
        pid = paquete.id
    control.paquete(uuid)
    return pid


def _manual(client, control: Control, *, email: str | None = None, **extra):
    payload = {
        "nombres": "Destino",
        "apellidos": "Sin Cuenta",
        "tower": "4",
        "apartment": "1005",
        "celular": "311 222 3344",
        "photo_b64": FOTO,
    }
    if email is not None:
        payload["email"] = email
    payload.update(extra)
    r = client.post("/api/packages/manual", json=payload)
    if r.status_code == 200:
        control.paquete(r.json()["package"]["uuid"])
    return r


def _paquete_por_uuid(uuid: str) -> Package:
    with SessionLocal() as db:
        return db.query(Package).filter(Package.uuid == uuid).one()


# --- API: alta, edición, residentes y PII ------------------------------------


def test_email_invalido_responde_400_traducido(client, control):
    login(client, "guarda1")
    r = _manual(
        client,
        control,
        email="no-es-un-correo",
        description="no debe existir 321",
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "Correo electrónico no válido"
    # No se creó el paquete ni se abre aviso.
    with SessionLocal() as db:
        assert (
            db.query(Package)
            .filter(Package.description == "no debe existir 321")
            .count()
            == 0
        )


def test_alta_tercero_con_email_y_aviso_programado(client, control, configurar_conjunto, monkeypatch):
    configurar_conjunto(whatsapp_habilitado=True, email_habilitado=True)

    class CorreoFalso(SinConfigurarFalso):
        configurado = True

        def __init__(self):
            self.envios = []

        async def enviar(self, destinatario, asunto, texto):
            self.envios.append((destinatario, asunto, texto))

    class WhatsAppFalso(CorreoFalso):
        configurado_paquete = True

    correo, whatsapp = CorreoFalso(), WhatsAppFalso()
    monkeypatch.setattr(
        recordatorios,
        "adaptadores_actuales",
        lambda *args, **kwargs: {
            recordatorios.CANAL_EMAIL: correo,
            recordatorios.CANAL_WHATSAPP: whatsapp,
        },
    )
    login(client, "guarda1")
    r = _manual(client, control, email="Destino@Example.COM")
    assert r.status_code == 200, r.json()
    cuerpo = r.json()
    assert cuerpo["package"]["tercero_email"] == "destino@example.com"
    assert cuerpo["aviso"] == {"email": "programado", "whatsapp": "programado"}
    assert cuerpo["token"] and cuerpo["qr_data_uri"].startswith("data:image/png")
    # El disparo en segundo plano avisó al correo y al celular del paquete,
    # nunca al guarda que lo registró.
    assert [envio[0] for envio in correo.envios] == ["destino@example.com"]
    assert [envio[0] for envio in whatsapp.envios] == ["+573112223344"]
    texto = correo.envios[0][2]
    assert "documento de identidad" in texto
    assert "cotejar tu documento" in texto
    assert "Destino@Example.COM" not in texto


def test_residentes_expone_tiene_email_sin_valor(client, control):
    con_correo = _crear_residente(control, email="privado@example.com")
    sin_correo = _crear_residente(control)
    with SessionLocal() as db:
        nombres = {
            con_correo: db.get(User, con_correo).username,
            sin_correo: db.get(User, sin_correo).username,
        }
    login(client, "guarda1")
    for uid, esperado in ((con_correo, True), (sin_correo, False)):
        r = client.get("/api/residentes", params={"q": nombres[uid]})
        assert r.status_code == 200
        assert "privado@example.com" not in r.text
        residentes = {fila["id"]: fila for fila in r.json()["residentes"]}
        assert residentes[uid]["tiene_email"] is esperado
        assert "email" not in residentes[uid]
    # También por nombre: mismo booleano y sin exponer el correo.
    r = client.get("/api/residentes", params={"q": "Correo Prueba"})
    assert r.status_code == 200
    assert all("email" not in fila for fila in r.json()["residentes"])
    assert any(
        fila["id"] == con_correo and fila["tiene_email"] is True
        for fila in r.json()["residentes"]
    )


def test_alta_residente_respuesta_incluye_aviso_de_su_cuenta(
    client, control, configurar_conjunto, monkeypatch
):
    configurar_conjunto(email_habilitado=True, whatsapp_habilitado=True)

    class Listo(SinConfigurarFalso):
        configurado = True
        configurado_paquete = True

        def __init__(self):
            self.envios = []

        async def enviar(self, destinatario, asunto, texto):
            self.envios.append((destinatario, asunto, texto))

    email, whatsapp = Listo(), Listo()
    monkeypatch.setattr(
        recordatorios,
        "adaptadores_actuales",
        lambda *args, **kwargs: {
            recordatorios.CANAL_EMAIL: email,
            recordatorios.CANAL_WHATSAPP: whatsapp,
        },
    )
    residente_id = _crear_residente(
        control, email="cuenta@example.com", celular="573001112233"
    )
    login(client, "guarda1")
    r = client.post(
        "/api/packages",
        json={
            "resident_id": residente_id,
            "description": "caja aviso residente",
            "photo_b64": FOTO,
        },
    )
    assert r.status_code == 200, r.json()
    control.paquete(r.json()["package"]["uuid"])
    assert r.json()["aviso"] == {
        "email": "programado",
        "whatsapp": "programado",
    }
    assert [envio[0] for envio in email.envios] == ["cuenta@example.com"]
    assert [envio[0] for envio in whatsapp.envios] == ["+573001112233"]


def test_alta_tercero_sin_email_avisa_sin_contacto_y_canal_apagado(
    client, control, configurar_conjunto
):
    configurar_conjunto(email_habilitado=True, whatsapp_habilitado=False)
    login(client, "guarda1")
    r = _manual(client, control, email=None)
    assert r.status_code == 200, r.json()
    assert r.json()["aviso"] == {
        "email": "sin_contacto",
        "whatsapp": "desactivado",
    }


def test_editar_email_conserva_actualiza_limpia_y_no_loguea_valor(client, control):
    login(client, "guarda1")
    r = _manual(client, control, email="Uno@Example.COM")
    assert r.status_code == 200
    uuid = r.json()["package"]["uuid"]
    base = {
        "nombres": "Destino",
        "apellidos": "Sin Cuenta",
        "tower": "4",
        "apartment": "1005",
        "celular": "311 222 3344",
    }
    # Ausente: conserva.
    r = client.patch(f"/api/packages/{uuid}/editar", json={**base, "description": "otra"})
    assert r.status_code == 200, r.json()
    assert r.json()["package"]["tercero_email"] == "uno@example.com"
    # Inválido: 400 y conserva el anterior.
    r = client.patch(f"/api/packages/{uuid}/editar", json={**base, "email": "mal@no"})
    assert r.status_code == 400
    assert r.json()["detail"] == "Correo electrónico no válido"
    assert _paquete_por_uuid(uuid).tercero_email == "uno@example.com"
    # Actualiza.
    r = client.patch(
        f"/api/packages/{uuid}/editar",
        json={**base, "email": "Nuevo@Example.COM"},
    )
    assert r.status_code == 200, r.json()
    assert r.json()["package"]["tercero_email"] == "nuevo@example.com"
    with SessionLocal() as db:
        ediciones = (
            db.query(EditLog)
            .filter(EditLog.entity_uuid == uuid)
            .order_by(EditLog.id)
            .all()
        )
        assert any("correo actualizado" in edicion.cambios for edicion in ediciones)
        assert all(
            "nuevo@example.com" not in (edicion.cambios or "")
            and "uno@example.com" not in (edicion.cambios or "")
            for edicion in ediciones
        )
    # Vacío limpia y borra el hash ciego del correo.
    r = client.patch(f"/api/packages/{uuid}/editar", json={**base, "email": ""})
    assert r.status_code == 200, r.json()
    assert r.json()["package"]["tercero_email"] is None
    assert _paquete_por_uuid(uuid).tercero_email_hash is None


def test_editar_paquete_oculta_email_para_residente(client, control):
    login(client, "guarda1")
    r = _manual(client, control, email="oculto@example.com")
    assert r.status_code == 200
    uuid = r.json()["package"]["uuid"]
    # La respuesta de guarda lo incluye; la vista del residente lo oculta.
    assert r.json()["package"]["tercero_email"] == "oculto@example.com"
    login(client, "residente1")
    pkg = _paquete_por_uuid(uuid)
    with SessionLocal() as db:
        # Reutilizamos el serializador real con la marca de residente.
        from app.routers import api as api_mod

        publico = api_mod.package_dict(pkg, para_residente=True)
    assert "tercero_email" not in publico


def test_tercero_email_se_guarda_cifrado_en_sql_crudo(client, control):
    login(client, "guarda1")
    r = _manual(client, control, email="Cifrado@Example.COM")
    assert r.status_code == 200
    uuid = r.json()["package"]["uuid"]
    with SessionLocal() as db:
        pkg = db.query(Package).filter(Package.uuid == uuid).one()
        pid = pkg.id
    with engine.connect() as conn:
        crudo, huella = conn.execute(
            text("SELECT tercero_email, tercero_email_hash FROM packages WHERE id = :id"),
            {"id": pid},
        ).one()
    assert crudo != "cifrado@example.com"
    assert "cifrado@example.com" not in crudo
    assert crudo.startswith("enc:v1:")
    assert huella


# --- Construcción de avisos --------------------------------------------------


def test_aviso_residente_formato_barras_incluye_qr_code128_y_tope(control, configurar_conjunto):
    configurar_conjunto(formato_codigo="barras")
    residente_id = _crear_residente(control, email="tope@example.com")
    ids = [
        _crear_paquete(control, residente_id=residente_id, descripcion=f"caja {i}")
        for i in range(12)
    ]
    with SessionLocal() as db:
        paquetes = (
            db.query(Package).filter(Package.id.in_(ids)).order_by(Package.id).all()
        )
        conjunto = db.get(Conjunto, conjunto_test_id())
        aviso = recordatorios.construir_aviso_paquetes(
            paquetes,
            conjunto=conjunto,
            base_publica="https://vie.example.com",
        )
    assert len(aviso["imagenes"]) == recordatorios.MAX_IMAGENES_PAQUETES * 2
    assert len({imagen["cid"] for imagen in aviso["imagenes"]}) == len(aviso["imagenes"])
    primero, segundo = aviso["imagenes"][0], aviso["imagenes"][1]
    assert "QR de reclamo" in primero["alt"]
    assert "Código de barras" in segundo["alt"]
    assert primero["filename"].endswith(".png")
    assert "-barras.png" in segundo["filename"]
    assert all(imagen["bytes"].startswith(PNG) for imagen in aviso["imagenes"][:4])
    # Todos los pendientes aparecen en el texto, con código; solo los primeros
    # llevan enlace público.
    for paquete in paquetes:
        assert paquete.short_code in aviso["texto"]
    assert aviso["texto"].count("También puedes abrirlo aquí:") == recordatorios.MAX_IMAGENES_PAQUETES
    assert aviso["texto"].count("https://vie.example.com/reclamo/") == recordatorios.MAX_IMAGENES_PAQUETES
    assert len(aviso["media_urls"]) == recordatorios.MAX_IMAGENES_PAQUETES * 2
    assert any(url.endswith("/barras.png") for url in aviso["media_urls"])
    assert "Tienes 12 paquetes sin reclamar en portería." in aviso["texto"]
    assert "QR firmado" in aviso["texto"] and "entrega segura" in aviso["texto"]


def test_aviso_tercero_siempre_qr_y_code128_si_usa_barras(control, configurar_conjunto):
    for formato in ("qr", "barras"):
        configurar_conjunto(formato_codigo=formato)
        pid = _crear_paquete(
            control,
            tercero=True,
            descripcion="caja tercero <b>frágil</b>",
            guia="GUIA-T3",
            email="tercero@example.com",
            celular="573112223344",
        )
        with SessionLocal() as db:
            paquete = db.get(Package, pid)
            conjunto = db.get(Conjunto, conjunto_test_id())
            aviso = recordatorios.construir_aviso_paquetes(
                [paquete],
                conjunto=conjunto,
                base_publica="https://vie.example.com",
                para_tercero=True,
            )
        assert "QR de reclamo" in aviso["imagenes"][0]["alt"]
        assert aviso["imagenes"][0]["bytes"].startswith(PNG)
        assert aviso["media_urls"][0].endswith("/codigo.png")
        if formato == "qr":
            assert len(aviso["imagenes"]) == 1
            assert len(aviso["media_urls"]) == 1
            assert (
                "Presenta este QR firmado y tu documento de identidad"
                in aviso["texto"]
            )
        else:
            assert len(aviso["imagenes"]) == 2
            assert "Código de barras" in aviso["imagenes"][1]["alt"]
            assert aviso["imagenes"][1]["bytes"].startswith(PNG)
            assert len(aviso["media_urls"]) == 2
            assert aviso["media_urls"][1].endswith("/barras.png")
            assert (
                "Presenta el QR firmado o el código de barras y tu documento de identidad"
                in aviso["texto"]
            )
        assert "cotejar tu documento" in aviso["texto"]
        assert "Persona Tercera" in aviso["texto"]
        assert paquete.short_code in aviso["texto"]
        assert "GUIA-T3" in aviso["texto"]
        assert "https://vie.example.com/reclamo/" in aviso["texto"]
        # HTML escapa los valores del paquete.
        assert "&lt;b&gt;frágil&lt;/b&gt;" in aviso["html"]
        assert "<b>frágil</b>" not in aviso["html"]
        assert "tercero@example.com" not in aviso["texto"]
        assert "573112223344" not in aviso["texto"]


def test_aviso_sin_url_publica_no_incluye_enlace_pero_adjunta_imagen(control, configurar_conjunto):
    configurar_conjunto(formato_codigo="qr")
    residente_id = _crear_residente(control, email="sin-url@example.com")
    pid = _crear_paquete(control, residente_id=residente_id)
    with SessionLocal() as db:
        paquete = db.get(Package, pid)
        conjunto = db.get(Conjunto, conjunto_test_id())
        aviso = recordatorios.construir_aviso_paquetes(
            [paquete], conjunto=conjunto, base_publica=""
        )
    assert len(aviso["imagenes"]) == 1
    assert "También puedes abrirlo aquí:" not in aviso["texto"]
    assert aviso["media_urls"] == []


# --- Correo real (SMTP falso) -------------------------------------------------


class SMTPCaptura:
    mensajes: list[dict] = []

    def __init__(self, host, puerto, timeout=None):
        self.host = host

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def ehlo(self):
        return None

    def starttls(self, context=None):
        return None

    def login(self, usuario, password):
        return None

    def send_message(self, mensaje, to_addrs=None):
        SMTPCaptura.mensajes.append({"mensaje": mensaje, "to_addrs": to_addrs})


@pytest.fixture
def smtp_captura(monkeypatch):
    SMTPCaptura.mensajes = []
    monkeypatch.setattr(recordatorios.smtplib, "SMTP", SMTPCaptura)
    return SMTPCaptura.mensajes


def _partes_texto(mensaje):
    texto = mensaje.get_body(preferencelist=("plain",))
    html = mensaje.get_body(preferencelist=("html",))
    return texto.get_content(), html.get_content()


def _imagenes_mensaje(mensaje):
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
    return inline, adjuntas


def test_correo_residente_lleva_multipart_qr_inline_y_texto_equivalente(
    control, configurar_conjunto, integracion_limpia, smtp_captura
):
    configurar_conjunto(formato_codigo="qr")
    with SessionLocal() as db:
        integraciones.guardar_publica(db, "https://vie.example.com", por="prueba")
    residente_id = _crear_residente(control, email="persona@example.com")
    pid = _crear_paquete(
        control,
        residente_id=residente_id,
        descripcion="caja <b>azul</b>",
        guia="GUIA-R1",
    )
    with SessionLocal() as db:
        paquete = db.get(Package, pid)
        residente = db.get(User, residente_id)
        adaptador = recordatorios.AdaptadorEmail(
            host="smtp.example.com", remitente="avisos@example.com", tls=False
        )
        asyncio.run(
            recordatorios.notificar_paquete_nuevo(
                pid,
                ahora=datetime(2026, 12, 1, 15, 0),
                adaptadores={recordatorios.CANAL_EMAIL: adaptador},
            )
        )
    assert len(smtp_captura) == 1
    envio = smtp_captura[0]
    assert envio["to_addrs"] == ["persona@example.com"]
    mensaje = envio["mensaje"]
    assert mensaje["To"] == "persona@example.com"
    assert "persona@example.com" not in mensaje["Subject"]
    assert paquete.short_code not in mensaje["Subject"]
    texto, html = _partes_texto(mensaje)
    assert "Tienes 1 paquete sin reclamar en portería." in texto
    assert paquete.short_code in texto
    assert "T4 · 401" in texto
    assert "GUIA-R1" in texto
    assert "caja <b>azul</b>" in texto
    assert "QR firmado" in texto and "entrega segura" in texto
    token = reclamo_paquete.token_de_paquete(paquete)
    url = f"https://vie.example.com/reclamo/{token}"
    assert "También puedes abrirlo aquí: " + url in texto
    assert url in html
    assert "caja &lt;b&gt;azul&lt;/b&gt;" in html
    assert "<b>azul</b>" not in html
    assert "persona@example.com" not in texto and "persona@example.com" not in html
    inline, adjuntas = _imagenes_mensaje(mensaje)
    assert mensaje.get_content_type() == "multipart/alternative"
    assert len(inline) == 1 and adjuntas == []
    assert inline[0]["cid"] in html
    assert inline[0]["datos"].startswith(PNG)
    assert "cid:" in html and 'src="http' not in html
    # El residente solo recibe su QR; nunca el del tercero ni datos del guarda.
    assert "guarda1" not in texto and "guarda1" not in html


def test_correo_residente_barras_incluye_qr_y_code128_inline(
    control, configurar_conjunto, smtp_captura
):
    configurar_conjunto(formato_codigo="barras")
    residente_id = _crear_residente(control, email="barras@example.com")
    pid = _crear_paquete(control, residente_id=residente_id)
    with SessionLocal() as db:
        adaptador = recordatorios.AdaptadorEmail(
            host="smtp.example.com", remitente="avisos@example.com", tls=False
        )
        asyncio.run(
            recordatorios.notificar_paquete_nuevo(
                pid,
                ahora=datetime(2026, 12, 1, 15, 0),
                adaptadores={recordatorios.CANAL_EMAIL: adaptador},
            )
        )
    assert len(smtp_captura) == 1
    mensaje = smtp_captura[0]["mensaje"]
    inline, adjuntas = _imagenes_mensaje(mensaje)
    assert mensaje.get_content_type() == "multipart/alternative"
    assert len(inline) == 2 and adjuntas == []
    assert all(parte["datos"].startswith(PNG) for parte in inline)
    assert any("-barras.png" in (parte["filename"] or "") for parte in inline)


# --- Modo seco, error aislado y terceros -------------------------------------


def test_ambos_canales_quedan_secos_sin_configuracion(control, configurar_conjunto, integracion_limpia):
    configurar_conjunto(email_habilitado=True, whatsapp_habilitado=True)
    residente_id = _crear_residente(
        control, email="seco@example.com", celular="573001112233"
    )
    pid = _crear_paquete(control, residente_id=residente_id)
    email = recordatorios.AdaptadorEmail()
    whatsapp = recordatorios.AdaptadorWhatsApp(habilitado_global=True)
    with SessionLocal() as db:
        asyncio.run(
            recordatorios.enviar_a_residente(
                db,
                db.get(User, residente_id),
                ahora=datetime(2026, 12, 2, 15, 0),
                adaptadores={
                    recordatorios.CANAL_EMAIL: email,
                    recordatorios.CANAL_WHATSAPP: whatsapp,
                },
            )
        )
        filas = (
            db.query(NotificationLog)
            .filter(NotificationLog.package_id == pid)
            .all()
        )
        assert {fila.canal for fila in filas} == {"email", "whatsapp"}
        assert {fila.estado for fila in filas} == {"seco"}
        assert all(fila.error is None for fila in filas)


def test_error_de_un_canal_no_tumba_al_otro_en_tercero(control, configurar_conjunto):
    configurar_conjunto(email_habilitado=True, whatsapp_habilitado=True)
    pid = _crear_paquete(
        control,
        tercero=True,
        email="falla@example.com",
        celular="573001112233",
    )

    class FallaEmail(SinConfigurarFalso):
        configurado = True

        async def enviar(self, destinatario, asunto, texto):
            raise RuntimeError("smtp caido")

    class WhatsAppOk(SinConfigurarFalso):
        configurado_paquete = True

        def __init__(self):
            self.envios = []

        async def enviar(self, destinatario, asunto, texto):
            self.envios.append((destinatario, asunto, texto))

    whatsapp = WhatsAppOk()
    asyncio.run(
        recordatorios.notificar_paquete_tercero(
            pid,
            ahora=datetime(2026, 12, 3, 15, 0),
            adaptadores={
                recordatorios.CANAL_EMAIL: FallaEmail(),
                recordatorios.CANAL_WHATSAPP: whatsapp,
            },
        )
    )
    with SessionLocal() as db:
        filas = {
            fila.canal: fila
            for fila in db.query(NotificationLog)
            .filter(NotificationLog.package_id == pid)
            .all()
        }
    assert filas["email"].estado == "error"
    assert filas["email"].error == "RuntimeError"
    assert filas["whatsapp"].estado == "enviado"
    assert len(whatsapp.envios) == 1
    assert whatsapp.envios[0][0] == "+573001112233"


def test_tercero_no_usa_el_correo_ni_celular_del_guarda(control, configurar_conjunto):
    configurar_conjunto(email_habilitado=True, whatsapp_habilitado=True)
    pid = _crear_paquete(
        control,
        tercero=True,
        email="destino-real@example.com",
        celular="573004445566",
    )

    with SessionLocal() as db:
        guarda = db.query(User).filter(User.username == "guarda1").one()
        original_guarda = (guarda.email, guarda.celular)
        guarda.email = "guarda@example.com"
        guarda.celular = "573009998877"
        db.commit()

    class Completo(SinConfigurarFalso):
        configurado = True
        configurado_paquete = True

        def __init__(self):
            self.destinatarios = []

        async def enviar(self, destinatario, asunto, texto):
            self.destinatarios.append(destinatario)

    email, whatsapp = Completo(), Completo()
    try:
        asyncio.run(
            recordatorios.notificar_paquete_tercero(
                pid,
                ahora=datetime(2026, 12, 3, 16, 0),
                adaptadores={
                    recordatorios.CANAL_EMAIL: email,
                    recordatorios.CANAL_WHATSAPP: whatsapp,
                },
            )
        )
    finally:
        with SessionLocal() as db:
            guarda = db.query(User).filter(User.username == "guarda1").one()
            guarda.email, guarda.celular = original_guarda
            db.commit()
    assert email.destinatarios == ["destino-real@example.com"]
    assert whatsapp.destinatarios == ["+573004445566"]
    assert "guarda@example.com" not in email.destinatarios
    assert "573009998877" not in whatsapp.destinatarios


def test_estado_avisos_sin_contacto_desactivado_sin_configurar():
    conjunto = Conjunto(name="X", code="X", formato_codigo="qr")
    conjunto.email_habilitado = True
    conjunto.whatsapp_habilitado = False

    class Apagado(SinConfigurarFalso):
        habilitado_global = False
        configurado = True
        configurado_paquete = True

    apagados = {
        recordatorios.CANAL_EMAIL: Apagado(),
        recordatorios.CANAL_WHATSAPP: Apagado(),
    }
    estado = recordatorios.estado_avisos(
        conjunto, email="", celular="", adaptadores=apagados
    )
    assert estado == {"email": "sin_contacto", "whatsapp": "sin_contacto"}

    conj_hab = Conjunto(name="Y", code="Y", formato_codigo="qr")
    conj_hab.email_habilitado = True
    conj_hab.whatsapp_habilitado = True
    estado = recordatorios.estado_avisos(
        conj_hab,
        email="ok@example.com",
        celular="573001112233",
        adaptadores=apagados,
    )
    assert estado == {"email": "desactivado", "whatsapp": "desactivado"}

    sin_cfg = {
        recordatorios.CANAL_EMAIL: recordatorios.AdaptadorEmail(),
        recordatorios.CANAL_WHATSAPP: recordatorios.AdaptadorWhatsApp(habilitado_global=True),
    }
    estado = recordatorios.estado_avisos(
        conj_hab,
        email="ok@example.com",
        celular="573001112233",
        adaptadores=sin_cfg,
    )
    assert estado == {"email": "sin_configurar", "whatsapp": "sin_configurar"}


# --- WhatsApp ----------------------------------------------------------------


class RespuestaFalsa:
    status = 201

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return b"{}"


def test_whatsapp_sandbox_agrega_media_url_y_conserva_body(monkeypatch):
    capturado = {}

    def urlopen_falso(peticion, timeout=None):
        capturado["datos"] = peticion.data
        return RespuestaFalsa()

    monkeypatch.setattr(recordatorios, "urlopen", urlopen_falso)
    adaptador = recordatorios.AdaptadorWhatsApp(
        sid="AC123", token="secreto", remitente="+14155238886", modo="sandbox"
    )
    paquetes = [
        SimpleNamespace(short_code="NT1", numero_guia="G1", description="caja 1"),
        SimpleNamespace(short_code="NT2", numero_guia=None, description="caja 2"),
    ]
    urls = [
        "https://vie.example.com/reclamo/t1/codigo.png",
        "https://vie.example.com/reclamo/t2/codigo.png",
    ]
    asyncio.run(
        adaptador.enviar_paquete(
            "+573001112233",
            "asunto",
            "texto con https://vie.example.com/reclamo/t1",
            paquetes,
            resumen="resumen",
            media_urls=urls,
        )
    )
    datos = parse_qs(capturado["datos"].decode("utf-8"))
    assert datos["Body"] == ["texto con https://vie.example.com/reclamo/t1"]
    assert datos["MediaUrl"] == urls
    assert "ContentSid" not in datos
    assert "ContentVariables" not in datos


def test_whatsapp_produccion_usa_content_variables_con_url_y_sin_media(
    monkeypatch, control, configurar_conjunto
):
    configurar_conjunto(formato_codigo="qr")
    pid = _crear_paquete(control, tercero=True, email="w@example.com")
    with SessionLocal() as db:
        paquete = db.get(Package, pid)
        conjunto = db.get(Conjunto, conjunto_test_id())
        aviso = recordatorios.construir_aviso_paquetes(
            [paquete],
            conjunto=conjunto,
            base_publica="https://vie.example.com",
            para_tercero=True,
        )
    assert "https://vie.example.com/reclamo/" in aviso["resumen"]
    assert len(aviso["resumen"]) <= recordatorios.MAX_RESUMEN_PAQUETES
    capturado = {}

    def urlopen_falso(peticion, timeout=None):
        capturado["datos"] = peticion.data
        return RespuestaFalsa()

    monkeypatch.setattr(recordatorios, "urlopen", urlopen_falso)
    adaptador = recordatorios.AdaptadorWhatsApp(
        sid="AC123",
        token="secreto",
        remitente="+14155238886",
        modo="produccion",
        plantilla_paquete_sid="HXpaquete",
    )
    asyncio.run(
        adaptador.enviar_paquete(
            "+573001112233",
            aviso["asunto"],
            aviso["texto"],
            [paquete],
            resumen=aviso["resumen"],
            media_urls=aviso["media_urls"],
        )
    )
    datos = parse_qs(capturado["datos"].decode("utf-8"))
    assert datos["ContentSid"] == ["HXpaquete"]
    assert "Body" not in datos
    assert "MediaUrl" not in datos
    variables = json.loads(datos["ContentVariables"][0])
    assert variables["1"] == "1"
    assert variables["2"] == aviso["resumen"]
    assert "https://vie.example.com/reclamo/" in variables["2"]


def test_resumen_whatsapp_trunca_sin_partir_la_url():
    url = "https://vie.example.com/reclamo/" + "a" * 80
    texto = " | ".join(f"Código C{i:02d} — guía GUIA-{i}" for i in range(40))
    resumen = recordatorios._resumen_con_urls(texto, [url])
    assert len(resumen) <= recordatorios.MAX_RESUMEN_PAQUETES
    assert url in resumen
    assert resumen.endswith(url)
    assert resumen[:12].startswith("Código C00")


# --- Rutas públicas de reclamo -----------------------------------------------


def _cabeceras_ok(respuesta):
    assert respuesta.headers["cache-control"] == "no-store"
    assert respuesta.headers["referrer-policy"] == "no-referrer"
    assert respuesta.headers["x-robots-tag"] == "noindex, nofollow"


def test_rutas_publicas_token_valido_cabeceras_y_sin_pii(client, control, configurar_conjunto):
    configurar_conjunto(formato_codigo="qr")
    pid = _crear_paquete(
        control,
        tercero=True,
        descripcion="caja pública",
        guia="GUIA-PUB",
        email="privado@example.com",
        celular="573001112233",
        nombre_tercero="Persona Secreta",
        short_code="CLPUB1",
    )
    with SessionLocal() as db:
        pkg = db.get(Package, pid)
        pkg.cedula_tercero = "1020304050"
        db.commit()
    with SessionLocal() as db:
        pkg = db.get(Package, pid)
        token = sign_package(pkg.uuid)

    r = client.get(f"/reclamo/{token}")
    assert r.status_code == 200
    _cabeceras_ok(r)
    pagina = r.text
    assert "CLPUB1" in pagina
    assert "caja pública" in pagina
    assert "T4 · 401" in pagina
    assert "documento de identidad" in pagina
    assert f"/reclamo/{token}/codigo.png" in pagina
    assert "privado@example.com" not in pagina
    assert "573001112233" not in pagina
    assert "1020304050" not in pagina
    assert "Persona Secreta" not in pagina
    assert "guarda1" not in pagina
    assert "/api/" not in pagina

    assert "/barras.png" not in pagina
    r = client.get(f"/reclamo/{token}/codigo.png")
    assert r.status_code == 200
    _cabeceras_ok(r)
    assert r.headers["content-type"].startswith("image/png")
    assert r.content.startswith(PNG) and len(r.content) > 100


def test_rutas_publicas_invalido_entregado_y_fuera_de_vigencia(client, control, configurar_conjunto):
    configurar_conjunto(formato_codigo="qr")
    r = client.get("/reclamo/token-invalido")
    assert r.status_code == 404
    _cabeceras_ok(r)
    r = client.get("/reclamo/token-invalido/codigo.png")
    assert r.status_code == 404
    _cabeceras_ok(r)
    r = client.get("/reclamo/token-invalido/barras.png")
    assert r.status_code == 404
    _cabeceras_ok(r)

    pid = _crear_paquete(control, tercero=True, descripcion="no mostrar", short_code="NOENT1")
    with SessionLocal() as db:
        pkg = db.get(Package, pid)
        token = sign_package(pkg.uuid)
        pkg.status = "entregado"
        db.commit()
    r = client.get(f"/reclamo/{token}")
    assert r.status_code == 404
    _cabeceras_ok(r)
    assert "NOENT1" not in r.text and "no mostrar" not in r.text
    r = client.get(f"/reclamo/{token}/codigo.png")
    assert r.status_code == 404
    _cabeceras_ok(r)

    # token emitido antes de la vida del registro: created_at en el futuro
    pid2 = _crear_paquete(
        control,
        tercero=True,
        short_code="FUERA1",
        created_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=2),
    )
    with SessionLocal() as db:
        pkg2 = db.get(Package, pid2)
        token2 = sign_package(pkg2.uuid)
    r = client.get(f"/reclamo/{token2}")
    assert r.status_code == 404
    _cabeceras_ok(r)


def test_pagina_publica_residente_muestra_qr_firmado_e_instruccion_propia(
    client, control, configurar_conjunto
):
    configurar_conjunto(formato_codigo="barras")
    residente_id = _crear_residente(control, email="res-privado@example.com", celular="573009998877")
    pid = _crear_paquete(
        control,
        residente_id=residente_id,
        descripcion="caja residente",
        short_code="CLRES1",
    )
    with SessionLocal() as db:
        pkg = db.get(Package, pid)
        token = sign_package(pkg.uuid)
    r = client.get(f"/reclamo/{token}")
    assert r.status_code == 200
    _cabeceras_ok(r)
    assert "CLRES1" in r.text
    assert "QR firmado" in r.text
    assert "res-privado@example.com" not in r.text
    assert "573009998877" not in r.text
    assert "entrega segura" in r.text
    assert "código de barras" in r.text
    barras = re.search(r'src="(/reclamo/[^"]+/barras\.png)"', r.text)
    assert barras
    r = client.get(f"/reclamo/{token}/codigo.png")
    assert r.status_code == 200
    _cabeceras_ok(r)
    assert r.headers["content-type"].startswith("image/png")
    assert r.content.startswith(PNG) and len(r.content) > 100
    r = client.get(barras.group(1))
    assert r.status_code == 200
    _cabeceras_ok(r)
    assert r.headers["content-type"].startswith("image/png")
    assert r.content.startswith(PNG) and len(r.content) > 100
