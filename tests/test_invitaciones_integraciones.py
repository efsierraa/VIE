"""Casos borde de invitaciones e integraciones.

Cubren el orden correo→WhatsApp, el bloqueo de cuentas pendientes, la
cifra de credenciales y el comportamiento de producción sin plantilla.
"""

import asyncio
import json
from urllib.parse import parse_qs

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from conftest import login

from app import i18n, integraciones, invitaciones, recordatorios
from app.auth import hash_password
from app.database import Base, SessionLocal
from app.models import Conjunto, IntegrationSetting, Invitation, Organization, Package, User


class AdaptadorFalso:
    configurado = True
    habilitado_global = True

    def __init__(self, *, falla: bool = False):
        self.falla = falla
        self.envios = []

    async def enviar(self, destinatario, asunto, texto):
        if self.falla:
            raise RuntimeError("fallo simulado")
        self.envios.append((destinatario, asunto, texto))

    async def enviar_invitacion(self, destinatario, asunto, texto, *, variables):
        if self.falla:
            raise RuntimeError("fallo simulado")
        self.envios.append((destinatario, asunto, texto, variables))

    async def enviar_paquete(self, destinatario, asunto, texto, paquetes):
        if self.falla:
            raise RuntimeError("fallo simulado")
        self.envios.append((destinatario, asunto, texto, [p.id for p in paquetes]))


@pytest.fixture
def db_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("VIE_CREDENTIALS_KEY", "clave-de-prueba")
    engine = create_engine(f"sqlite:///{tmp_path / 'integraciones.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        org = Organization(name="Org prueba")
        conjunto = Conjunto(name="Conjunto prueba", code="prueba", organization=org, whatsapp_habilitado=True)
        user = User(
            username="resi_prueba",
            password_hash=hash_password("clave123"),
            nombres="Resi",
            apellidos="Prueba",
            role="residente",
            conjunto=conjunto,
            tower="1",
            apartment="101",
            celular="3001234567",
            email="resi@example.com",
            active=False,
        )
        db.add_all([org, conjunto, user])
        db.commit()
        db.refresh(user)
        yield db, user, conjunto
    engine.dispose()


def test_invitacion_usa_correo_primero_y_no_whatsapp(db_tmp):
    db, user, _ = db_tmp
    integraciones.guardar_publica(db, "https://vie.example.com", por="jefe")
    token = invitaciones.nueva_invitacion(db, user)
    db.commit()
    email, whatsapp = AdaptadorFalso(), AdaptadorFalso()

    resultado = asyncio.run(
        invitaciones.enviar_invitacion(
            db,
            user,
            token,
            adaptadores={
                recordatorios.CANAL_EMAIL: email,
                recordatorios.CANAL_WHATSAPP: whatsapp,
            },
        )
    )

    assert resultado["envio"]["estado"] == "enviado"
    assert resultado["envio"]["canal"] == "email"
    assert len(email.envios) == 1 and not whatsapp.envios
    assert "https://vie.example.com/invitacion/" + token in email.envios[0][2]


def test_invitacion_si_falla_correo_intenta_whatsapp(db_tmp):
    db, user, _ = db_tmp
    integraciones.guardar_publica(db, "https://vie.example.com", por="jefe")
    token = invitaciones.nueva_invitacion(db, user)
    db.commit()
    email, whatsapp = AdaptadorFalso(falla=True), AdaptadorFalso()

    resultado = asyncio.run(
        invitaciones.enviar_invitacion(
            db,
            user,
            token,
            adaptadores={
                recordatorios.CANAL_EMAIL: email,
                recordatorios.CANAL_WHATSAPP: whatsapp,
            },
        )
    )

    assert resultado["envio"]["canal"] == "whatsapp"
    assert len(whatsapp.envios) == 1
    variables = whatsapp.envios[0][3]
    assert variables["1"] == "Conjunto prueba"
    assert variables["2"] == "prueba"
    assert variables["3"] == "resi_prueba"
    assert variables["4"].endswith("/invitacion/" + token)
    assert variables["5"] == "72 horas"


def test_sin_url_publica_no_envia_automaticamente(db_tmp):
    db, user, _ = db_tmp
    token = invitaciones.nueva_invitacion(db, user)
    db.commit()
    email, whatsapp = AdaptadorFalso(), AdaptadorFalso()

    resultado = asyncio.run(
        invitaciones.enviar_invitacion(
            db,
            user,
            token,
            adaptadores={
                recordatorios.CANAL_EMAIL: email,
                recordatorios.CANAL_WHATSAPP: whatsapp,
            },
        )
    )

    assert resultado["envio"]["estado"] == "sin_url"
    assert resultado["invitacion_url"].endswith(token)
    assert not email.envios and not whatsapp.envios


def test_resolver_url_publica_prioriza_url_guardada(db_tmp, monkeypatch):
    db, _, _ = db_tmp
    reg = integraciones.guardar_publica(db, "https://guardada.example.com", por="jefe")
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "railway.example.com")

    url, origen = integraciones.resolver_url_publica(
        reg, base_peticion="https://peticion.example.com/"
    )

    assert (url, origen) == ("https://guardada.example.com", "guardada")
    assert (
        integraciones.url_publica_efectiva(
            reg, base_peticion="https://peticion.example.com/"
        )
        == "https://guardada.example.com"
    )


def test_resolver_url_publica_ignora_candidatos_invalidos(db_tmp, monkeypatch):
    db, _, _ = db_tmp
    reg = integraciones.obtener(db, crear=True)
    reg.public_url = "http://guardada-sin-https.example.com"
    db.commit()
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "railway.example.com/ruta")

    url, origen = integraciones.resolver_url_publica(
        reg, base_peticion="https://peticion.example.com/"
    )

    assert (url, origen) == ("https://peticion.example.com", "peticion")


def test_sin_url_guardada_usa_railway(db_tmp, monkeypatch):
    db, _, _ = db_tmp
    reg = integraciones.obtener(db, crear=True)
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "vie.up.railway.app")

    url, origen = integraciones.resolver_url_publica(
        reg, base_peticion="https://peticion.example.com/"
    )

    assert (url, origen) == ("https://vie.up.railway.app", "railway")
    assert integraciones.url_publica_efectiva(reg) == "https://vie.up.railway.app"
    assert integraciones.url_publica_sugerida() == "https://vie.up.railway.app"


def test_url_publica_sugerida_acepta_esquema_y_rechaza_ruta(monkeypatch):
    monkeypatch.setenv(
        "RAILWAY_PUBLIC_DOMAIN", "https://vie.up.railway.app/"
    )
    assert integraciones.url_publica_sugerida() == "https://vie.up.railway.app"
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "vie.up.railway.app/ruta")
    assert integraciones.url_publica_sugerida() == ""


def test_sin_url_guardada_ni_railway_usa_peticion_https(db_tmp, monkeypatch):
    db, _, _ = db_tmp
    reg = integraciones.obtener(db, crear=True)
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "")

    assert integraciones.resolver_url_publica(
        reg, base_peticion="https://vie.example.com/"
    ) == ("https://vie.example.com", "peticion")
    assert integraciones.resolver_url_publica(
        reg, base_peticion="http://vie.example.com/"
    ) == ("", "")


def test_enviar_invitacion_usa_origen_https_de_la_peticion(db_tmp, monkeypatch):
    db, user, _ = db_tmp
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "")
    token = invitaciones.nueva_invitacion(db, user)
    db.commit()
    email, whatsapp = AdaptadorFalso(), AdaptadorFalso()

    resultado = asyncio.run(
        invitaciones.enviar_invitacion(
            db,
            user,
            token,
            base_peticion="https://vie.example.com/",
            adaptadores={
                recordatorios.CANAL_EMAIL: email,
                recordatorios.CANAL_WHATSAPP: whatsapp,
            },
        )
    )

    assert resultado["url_publica"] == "https://vie.example.com"
    assert resultado["invitacion_url"] == "/invitacion/" + token
    assert resultado["envio"]["estado"] == "enviado"
    assert len(email.envios) == 1 and not whatsapp.envios
    assert "https://vie.example.com/invitacion/" + token in email.envios[0][2]


def test_enviar_invitacion_sin_url_y_peticion_http_no_envia(db_tmp, monkeypatch):
    db, user, _ = db_tmp
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "")
    token = invitaciones.nueva_invitacion(db, user)
    db.commit()
    email, whatsapp = AdaptadorFalso(), AdaptadorFalso()

    resultado = asyncio.run(
        invitaciones.enviar_invitacion(
            db,
            user,
            token,
            base_peticion="http://127.0.0.1:8000/",
            adaptadores={
                recordatorios.CANAL_EMAIL: email,
                recordatorios.CANAL_WHATSAPP: whatsapp,
            },
        )
    )

    assert resultado["envio"]["estado"] == "sin_url"
    assert resultado["envio"]["detalle"] == (
        "No hay URL pública HTTPS: guarda una en Plataforma o abre la app por HTTPS"
    )
    assert resultado["url_publica"] == ""
    assert resultado["invitacion_url"] == "/invitacion/" + token
    assert not email.envios and not whatsapp.envios


def test_contexto_ui_expone_url_efectiva_origen_y_cifrado(db_tmp, monkeypatch):
    db, _, _ = db_tmp
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "")

    ui = integraciones.contexto_ui(db, base_peticion="https://vie.example.com/")

    assert ui["public_url_efectiva"] == "https://vie.example.com"
    assert ui["public_url_origen"] == "peticion"
    assert ui["cifrado_configurado"] is True
    assert ui["credenciales_ilegibles"] is False
    assert ui["whatsapp_falta_plantilla_invitacion"] is False
    assert ui["whatsapp_falta_plantilla_paquete"] is False
    for clave in (
        "public_url",
        "public_url_sugerida",
        "email_maestro_habilitado",
        "email_configurado",
        "email_efectivo",
        "whatsapp_maestro_habilitado",
        "whatsapp_configurado",
        "whatsapp_efectivo",
        "smtp",
        "twilio",
        "actualizado_por",
        "actualizado_at",
    ):
        assert clave in ui

    integraciones.guardar_publica(db, "https://guardada.example.com", por="jefe")
    ui = integraciones.contexto_ui(db, base_peticion="https://vie.example.com/")
    assert ui["public_url_efectiva"] == "https://guardada.example.com"
    assert ui["public_url_origen"] == "guardada"

    monkeypatch.delenv("VIE_CREDENTIALS_KEY", raising=False)
    ui = integraciones.contexto_ui(db)
    assert ui["cifrado_configurado"] is False


def test_contexto_ui_avisa_credenciales_ilegibles_y_plantillas(db_tmp, monkeypatch):
    db, _, _ = db_tmp
    integraciones.guardar_whatsapp(
        db,
        sid="AC123",
        token="secreto",
        remitente="+14155238886",
        modo="produccion",
        plantilla_invitacion_sid="HXINV",
        plantilla_paquete_sid="",
        habilitado=False,
        por="prueba",
    )
    ui = integraciones.contexto_ui(db)
    assert ui["whatsapp_falta_plantilla_invitacion"] is False
    assert ui["whatsapp_falta_plantilla_paquete"] is True
    monkeypatch.setenv("VIE_CREDENTIALS_KEY", "otra-clave")
    ui = integraciones.contexto_ui(db)
    assert ui["credenciales_ilegibles"] is True
    assert ui["whatsapp_configurado"] is False


def test_contacto_manual_tolera_celular_invalido(db_tmp):
    _, user, _ = db_tmp
    user.celular = "12"
    assert invitaciones.contacto_manual(user)["whatsapp"] == ""


def test_contacto_manual_tolera_pais_historico(db_tmp):
    _, user, _ = db_tmp
    assert invitaciones.contacto_manual(user, "ZZ")["whatsapp"] == "573001234567"


def test_enviar_invitacion_tolera_pais_historico(db_tmp):
    db, user, conjunto = db_tmp
    conjunto.pais = "ZZ"
    user.email = None
    db.commit()
    token = invitaciones.nueva_invitacion(db, user)
    resultado = asyncio.run(
        invitaciones.enviar_invitacion(
            db, user, token, adaptadores={}, base_peticion="https://vie.example.com"
        )
    )
    assert resultado["contacto"]["whatsapp"] == "573001234567"


def test_credenciales_cifradas_y_url_validada(db_tmp):
    db, _, _ = db_tmp
    with pytest.raises(integraciones.IntegracionInvalida):
        integraciones.guardar_publica(db, "http://vie.example.com", por="jefe")
    with pytest.raises(integraciones.IntegracionInvalida):
        integraciones.guardar_publica(db, "https://vie.example.com/login", por="jefe")

    reg = integraciones.guardar_publica(db, "https://vie.example.com/", por="jefe")
    assert reg.public_url == "https://vie.example.com"
    integraciones.guardar_smtp(
        db,
        host="smtp.example.com",
        puerto=587,
        usuario="usuario",
        password="secreto-smtp",
        remitente="avisos@example.com",
        tls=True,
        habilitado=True,
        por="jefe",
    )
    integraciones.guardar_whatsapp(
        db,
        sid="AC123",
        token="secreto-twilio",
        remitente="whatsapp:+14155238886",
        modo="sandbox",
        plantilla_invitacion_sid="HXINV",
        plantilla_paquete_sid="HXPAQ",
        habilitado=False,
        por="jefe",
    )
    reg = db.get(IntegrationSetting, 1)
    assert "secreto-smtp" not in (reg.smtp_cifrado or "")
    assert "secreto-twilio" not in (reg.twilio_cifrado or "")
    ui = integraciones.contexto_ui(db)
    texto = json.dumps(ui, default=str)
    assert "secreto-smtp" not in texto and "secreto-twilio" not in texto
    assert ui["email_configurado"] and ui["email_efectivo"]
    assert ui["whatsapp_configurado"] and not ui["whatsapp_efectivo"]


def test_importacion_heredada_es_una_sola_vez(db_tmp, monkeypatch):
    db, _, _ = db_tmp
    monkeypatch.setenv("VIE_SMTP_HOST", "smtp.legado.example")
    monkeypatch.setenv("VIE_SMTP_FROM", "legado@example.com")
    monkeypatch.setenv("VIE_WHATSAPP_SID", "ACLEGADO")
    monkeypatch.setenv("VIE_WHATSAPP_TOKEN", "token-legado")
    monkeypatch.setenv("VIE_WHATSAPP_FROM", "whatsapp:+14155238886")

    assert integraciones.importar_credenciales_heredadas(db) is True
    reg = db.get(IntegrationSetting, 1)
    assert reg.smtp_heredado and reg.twilio_heredado
    assert reg.email_maestro_habilitado is True
    assert reg.whatsapp_maestro_habilitado is False
    assert integraciones.smtp_guardado(reg)["host"] == "smtp.legado.example"
    assert integraciones.twilio_guardado(reg)["sid"] == "ACLEGADO"

    monkeypatch.setenv("VIE_SMTP_HOST", "smtp.nuevo.example")
    assert integraciones.importar_credenciales_heredadas(db) is False
    db.refresh(reg)
    assert integraciones.smtp_guardado(reg)["host"] == "smtp.legado.example"


def test_produccion_sin_plantilla_no_toca_red(monkeypatch):
    def red_prohibida(*args, **kwargs):
        raise AssertionError("no debe abrir red")

    monkeypatch.setattr(recordatorios, "urlopen", red_prohibida)
    adaptador = recordatorios.AdaptadorWhatsApp(
        sid="AC123",
        token="secreto",
        remitente="whatsapp:+14155238886",
        modo="produccion",
    )
    paquete = Package(id=1, short_code="ABC123", description="caja")
    with pytest.raises(recordatorios.PlantillaNoConfigurada):
        asyncio.run(adaptador.enviar_paquete("573001112233", "asunto", "texto", [paquete]))
    with pytest.raises(recordatorios.PlantillaNoConfigurada):
        asyncio.run(adaptador.enviar_invitacion("573001112233", "asunto", "texto", variables={}))


def test_produccion_envia_plantilla(monkeypatch):
    capturado = {}

    class Respuesta:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"{}"

    def urlopen_falso(peticion, timeout=None):
        capturado["datos"] = peticion.data
        return Respuesta()

    monkeypatch.setattr(recordatorios, "urlopen", urlopen_falso)
    adaptador = recordatorios.AdaptadorWhatsApp(
        sid="AC123",
        token="secreto",
        remitente="whatsapp:+14155238886",
        modo="produccion",
        plantilla_invitacion_sid="HXINV",
    )
    asyncio.run(
        adaptador.enviar_invitacion(
            "573001112233", "asunto", "texto", variables={"1": "Conj", "4": "https://x/i"}
        )
    )
    datos = parse_qs(capturado["datos"].decode("utf-8"))
    assert datos["ContentSid"] == ["HXINV"]
    assert json.loads(datos["ContentVariables"][0]) == {"1": "Conj", "4": "https://x/i"}
    assert "Body" not in datos


def test_cuenta_pendiente_no_admite_clave_ni_activar_ni_enlace_viejo(client):
    from uuid import uuid4

    username = f"pend_{uuid4().hex[:8]}"
    login(client, "admin1")
    try:
        r = client.post(
            "/api/users",
            json={
                "nombres": "Pendiente",
                "apellidos": "Prueba",
                "username": username,
                "role": "residente",
                "tower": "1",
                "apartment": "101",
                "email": f"{username}@example.com",
            },
        )
        assert r.status_code == 200, r.text
        datos = r.json()
        assert datos["invitacion_url"].startswith("/invitacion/")
        assert datos["envio"]["estado"] == "sin_url"
        with SessionLocal() as db:
            uid = db.query(User).filter(User.username == username).first().id
        assert client.post(f"/api/users/{uid}/password", json={"nueva": "otra12345"}).status_code == 400
        assert client.post(f"/api/users/{uid}/toggle").status_code == 400

        old_token = datos["invitacion_url"].rsplit("/", 1)[-1]
        r = client.post(f"/api/users/{uid}/invitacion")
        assert r.status_code == 200, r.text
        new_token = r.json()["invitacion_url"].rsplit("/", 1)[-1]
        assert new_token != old_token
        assert client.get(f"/invitacion/{old_token}").status_code == 404
    finally:
        login(client, "admin1")
        with SessionLocal() as db:
            u = db.query(User).filter(User.username == username).first()
            if u is not None:
                db.query(Invitation).filter(Invitation.user_id == u.id).delete(synchronize_session=False)
                db.delete(u)
                db.commit()


_ESPERADOS_INVITACION = {
    "es": {
        "asunto": "Define tu clave en VIE — Conjunto prueba",
        "saludo": "Hola Resi,",
        "cuenta": "Tu cuenta resi_prueba en Conjunto prueba (código prueba) está lista.",
        "vencimiento": "El enlace vence en 72 horas y sirve una sola vez.",
        "ignorar": "Si no esperabas este mensaje, ignóralo.",
        "horas": "72 horas",
    },
    "en": {
        "asunto": "Set your password on VIE — Conjunto prueba",
        "saludo": "Hello Resi,",
        "cuenta": "Your account resi_prueba in Conjunto prueba (code prueba) is ready.",
        "vencimiento": "The link expires in 72 hours and works only once.",
        "ignorar": "If you were not expecting this message, ignore it.",
        "horas": "72 hours",
    },
    "pt": {
        "asunto": "Defina sua senha no VIE — Conjunto prueba",
        "saludo": "Olá, Resi,",
        "cuenta": "Sua conta resi_prueba em Conjunto prueba (código prueba) está pronta.",
        "vencimiento": "O link expira em 72 horas e funciona uma única vez.",
        "ignorar": "Se você não esperava esta mensagem, ignore-a.",
        "horas": "72 horas",
    },
    "fr": {
        "asunto": "Définissez votre mot de passe sur VIE — Conjunto prueba",
        "saludo": "Bonjour Resi,",
        "cuenta": "Votre compte resi_prueba dans Conjunto prueba (code prueba) est prêt.",
        "vencimiento": "Le lien expire dans 72 heures et ne fonctionne qu’une seule fois.",
        "ignorar": "Si vous n’attendiez pas ce message, ignorez-le.",
        "horas": "72 heures",
    },
}


@pytest.mark.parametrize("idioma", list(_ESPERADOS_INVITACION))
def test_datos_mensaje_invitacion_en_cada_idioma(db_tmp, idioma):
    _, user, conjunto = db_tmp
    esperado = _ESPERADOS_INVITACION[idioma]
    user.idioma = idioma
    url = "https://vie.example.com/invitacion/token-de-prueba"
    asunto, texto, variables = invitaciones.datos_mensaje(user, conjunto, url)
    assert asunto == esperado["asunto"]
    assert esperado["saludo"] in texto
    assert esperado["cuenta"] in texto
    assert esperado["vencimiento"] in texto
    assert esperado["ignorar"] in texto
    assert url in texto
    assert variables == {
        "1": "Conjunto prueba",
        "2": "prueba",
        "3": "resi_prueba",
        "4": url,
        "5": esperado["horas"],
    }


def test_invitacion_prefiere_idioma_de_cuenta_y_cae_al_contexto(db_tmp):
    _, user, conjunto = db_tmp
    url = "https://vie.example.com/invitacion/token-de-prueba"
    anterior = i18n.idioma_contexto_bruto()
    token = i18n.establecer_idioma_contexto("pt")
    try:
        user.idioma = None
        asunto, texto, variables = invitaciones.datos_mensaje(user, conjunto, url)
        assert asunto.startswith("Defina sua senha no VIE")
        assert variables["5"] == "72 horas"

        user.idioma = "en"
        asunto, texto, variables = invitaciones.datos_mensaje(user, conjunto, url)
        assert asunto == "Set your password on VIE — Conjunto prueba"
        assert variables["5"] == "72 hours"

        token_es = i18n.establecer_idioma_contexto("es")
        user.idioma = None
        asunto, texto, variables = invitaciones.datos_mensaje(user, conjunto, url)
        assert asunto == "Define tu clave en VIE — Conjunto prueba"
        assert variables["5"] == "72 horas"
        i18n.restaurar_idioma_contexto(token_es, "pt")
    finally:
        i18n.restaurar_idioma_contexto(token, anterior)


def test_enviar_invitacion_usa_idioma_de_la_cuenta_en_whatsapp(db_tmp):
    db, user, _ = db_tmp
    user.idioma = "fr"
    integraciones.guardar_publica(db, "https://vie.example.com", por="jefe")
    token = invitaciones.nueva_invitacion(db, user)
    db.commit()
    email, whatsapp = AdaptadorFalso(falla=True), AdaptadorFalso()

    resultado = asyncio.run(
        invitaciones.enviar_invitacion(
            db,
            user,
            token,
            adaptadores={
                recordatorios.CANAL_EMAIL: email,
                recordatorios.CANAL_WHATSAPP: whatsapp,
            },
        )
    )

    assert resultado["envio"]["canal"] == "whatsapp"
    assert len(whatsapp.envios) == 1
    destinatario, asunto, texto, variables = whatsapp.envios[0]
    assert asunto == "Définissez votre mot de passe sur VIE — Conjunto prueba"
    assert "Bonjour Resi," in texto
    assert "Le lien expire dans 72 heures" in texto
    assert variables["5"] == "72 heures"
