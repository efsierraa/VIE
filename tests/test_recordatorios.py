"""Recordatorios automáticos de paquetes: canales, deduplicación y modo seco.

Sin red ni reloj real: los adaptadores son falsos y `utcnow` se parchea. La
base de pruebas es compartida, así que cada test crea su residente y lo borra
al terminar (primero los avisos, que referencian los paquetes).
"""
import asyncio
import io
import json
from datetime import datetime, timedelta
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from conftest import conjunto_test_id, login

from app import integraciones, recordatorios
from app.auth import hash_password
from app.database import SessionLocal
from app.models import Conjunto, EditLog, IntegrationSetting, NotificationLog, Package, User

FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="


class AdaptadorFalso:
    habilitado_global = True

    def __init__(self, falla: bool = False):
        self.configurado = True
        self.falla = falla
        self.envios: list[dict] = []

    async def enviar(self, destinatario: str, asunto: str, texto: str) -> None:
        if self.falla:
            raise RuntimeError("fallo simulado")
        self.envios.append({"destinatario": destinatario, "asunto": asunto, "texto": texto})


class Reloj:
    def __init__(self, momento: datetime):
        self.momento = momento

    def __call__(self) -> datetime:
        return self.momento


def _crear_usuario(*, email: str | None = None, celular: str | None = None) -> tuple[int, str]:
    username = f"not{uuid4().hex[:8]}"
    with SessionLocal() as db:
        usuario = User(
            username=username,
            password_hash=hash_password("clave123"),
            nombres="Recordatorio",
            apellidos="Prueba",
            role="residente",
            conjunto_id=conjunto_test_id(),
            tower="9",
            apartment="901",
            email=email,
            celular=celular,
        )
        db.add(usuario)
        db.commit()
        return usuario.id, username


def _borrar_usuario(uid: int, username: str) -> None:
    with SessionLocal() as db:
        ids = [p.id for p in db.query(Package).filter(Package.resident_id == uid).all()]
        if ids:
            db.query(NotificationLog).filter(NotificationLog.package_id.in_(ids)).delete(synchronize_session=False)
        db.query(Package).filter(Package.resident_id == uid).delete(synchronize_session=False)
        db.query(EditLog).filter(EditLog.entity_uuid == username).delete(synchronize_session=False)
        db.query(User).filter(User.id == uid).delete(synchronize_session=False)
        db.commit()


@pytest.fixture
def residente():
    uid, username = _crear_usuario(email="aviso@example.com", celular="573001112233")
    yield uid
    _borrar_usuario(uid, username)


@pytest.fixture
def whatsapp_habilitado():
    """Enciende el canal en el conjunto de pruebas y restaura el valor previo."""
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        anterior = conjunto.whatsapp_habilitado
        conjunto.whatsapp_habilitado = True
        db.commit()
    yield
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        conjunto.whatsapp_habilitado = anterior
        db.commit()


@pytest.fixture
def integracion_limpia(monkeypatch):
    """Deja la configuración global sin credenciales y restaura la previa."""
    monkeypatch.setenv("VIE_CREDENTIALS_KEY", "clave-recordatorios-prueba")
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


@pytest.fixture
def crear_residente():
    creados = []
    def _crear(*, email: str | None = None, celular: str | None = None) -> int:
        uid, username = _crear_usuario(email=email, celular=celular)
        creados.append((uid, username))
        return uid
    yield _crear
    for uid, username in creados:
        _borrar_usuario(uid, username)


def _paquete(
    residente_id: int,
    *,
    status: str = "en_porteria",
    con_guia: bool = True,
    tercero: bool = False,
) -> tuple[int, str]:
    codigo = "NT" + uuid4().hex[:4].upper()
    with SessionLocal() as db:
        usuario = db.get(User, residente_id)
        paquete = Package(
            conjunto_id=usuario.conjunto_id,
            uuid=str(uuid4()),
            short_code=codigo,
            resident_id=residente_id,
            description=f"caja {codigo}",
            numero_guia=f"GUIA-{codigo}" if con_guia else None,
            status=status,
            tercero=tercero,
            tower=usuario.tower,
            apartment=usuario.apartment,
        )
        db.add(paquete)
        db.commit()
        return paquete.id, codigo


def _envios_a(adaptador: AdaptadorFalso, destinatario: str) -> list[dict]:
    return [envio for envio in adaptador.envios if envio["destinatario"] == destinatario]


def test_normalizar_email_rechaza_formas_invalidas():
    from app.contactos import MAX_LARGO_EMAIL, ContactoInvalido, normalizar_email

    assert normalizar_email("Persona@Example.COM") == "persona@example.com"
    assert normalizar_email("") is None
    for correo in (
        "sin-arroba",
        "a@b",
        "a@@b.com",
        "a@b..com",
        "a@.b.com",
        "a b@c.com",
        "a@b\n.com",
        "a@1.2",
        "a@-x.com",
        "a@x-.com",
        "victim,attacker@example.com",
        "victim@example.com,attacker",
        "a@b_c.com",
        "a@b!.com",
        "a@bñ.com",
        '<a@b.com>',
        "a@b.com\x00",
    ):
        with pytest.raises(ContactoInvalido):
            normalizar_email(correo)
    with pytest.raises(ContactoInvalido):
        normalizar_email("a" * MAX_LARGO_EMAIL + "@b.com")


def test_fecha_bogota_es_la_del_edificio():
    assert recordatorios.texto_paquetes([]) == ("", "")
    # 03:00 UTC del 11 es 22:00 del 10 en Bogotá: la llave usa el día local.
    assert recordatorios.fecha_bogota(datetime(2026, 1, 11, 3, 0)) == "2026-01-10"
    assert recordatorios.fecha_bogota(datetime(2026, 1, 11, 5, 0)) == "2026-01-11"


def test_paquete_nuevo_avisa_por_canal_y_repite_a_los_tres_dias(
    monkeypatch, residente, whatsapp_habilitado
):
    email, whatsapp = AdaptadorFalso(), AdaptadorFalso()
    reloj = Reloj(datetime(2026, 1, 10, 15, 0))  # 10:00 Bogotá
    monkeypatch.setattr(recordatorios, "utcnow", reloj)
    adaptadores = {recordatorios.CANAL_EMAIL: email, recordatorios.CANAL_WHATSAPP: whatsapp}
    pid, codigo = _paquete(residente)

    asyncio.run(recordatorios.notificar_paquete_nuevo(pid, adaptadores=adaptadores))
    assert len(email.envios) == 1
    assert len(whatsapp.envios) == 1
    texto = email.envios[0]["texto"]
    assert "Tienes 1 paquete sin reclamar" in texto
    assert codigo in texto
    assert f"GUIA-{codigo}" in texto
    with SessionLocal() as db:
        filas = db.query(NotificationLog).filter(NotificationLog.package_id == pid).all()
        assert {fila.canal for fila in filas} == {"email", "whatsapp"}
        assert all(fila.estado == "enviado" for fila in filas)
        assert len({fila.clave_unica for fila in filas}) == 2

    # El mismo día no se repite ni por disparo inmediato ni por barrido.
    asyncio.run(recordatorios.notificar_paquete_nuevo(pid, adaptadores=adaptadores))
    asyncio.run(recordatorios.enviar_recordatorios(ahora=reloj(), adaptadores=adaptadores))
    assert len(_envios_a(email, "aviso@example.com")) == 1
    assert len(_envios_a(whatsapp, "+573001112233")) == 1

    # A los tres días exactos vuelve el recordatorio.
    reloj.momento += timedelta(days=3)
    asyncio.run(recordatorios.enviar_recordatorios(ahora=reloj(), adaptadores=adaptadores))
    assert len(_envios_a(email, "aviso@example.com")) == 2
    assert len(_envios_a(whatsapp, "+573001112233")) == 2
    with SessionLocal() as db:
        assert db.query(NotificationLog).filter(NotificationLog.package_id == pid).count() == 4


def test_dos_paquetes_del_mismo_residente_son_un_solo_mensaje(monkeypatch, residente):
    email = AdaptadorFalso()
    reloj = Reloj(datetime(2026, 2, 1, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)
    p1, c1 = _paquete(residente)
    p2, c2 = _paquete(residente)

    with SessionLocal() as db:
        usuario = db.get(User, residente)
        asyncio.run(
            recordatorios.enviar_a_residente(
                db,
                usuario,
                ahora=reloj(),
                adaptadores={recordatorios.CANAL_EMAIL: email},
            )
        )
        texto = _envios_a(email, "aviso@example.com")[0]["texto"]
        assert len(_envios_a(email, "aviso@example.com")) == 1
        assert "Tienes 2 paquetes sin reclamar" in texto
        assert c1 in texto and c2 in texto
        assert db.query(NotificationLog).filter(NotificationLog.package_id.in_([p1, p2])).count() == 2


def test_un_canal_fallido_no_impide_el_otro(monkeypatch, residente, whatsapp_habilitado):
    email, whatsapp = AdaptadorFalso(falla=True), AdaptadorFalso()
    reloj = Reloj(datetime(2026, 2, 2, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)
    pid, _ = _paquete(residente)

    with SessionLocal() as db:
        usuario = db.get(User, residente)
        asyncio.run(
            recordatorios.enviar_a_residente(
                db,
                usuario,
                ahora=reloj(),
                adaptadores={recordatorios.CANAL_EMAIL: email, recordatorios.CANAL_WHATSAPP: whatsapp},
            )
        )
        filas = {
            fila.canal: fila
            for fila in db.query(NotificationLog).filter(NotificationLog.package_id == pid).all()
        }
        assert filas["email"].estado == "error"
        assert filas["email"].error == "RuntimeError"
        assert filas["whatsapp"].estado == "enviado"
    assert len(whatsapp.envios) == 1


def test_celular_para_whatsapp_solo_acepta_moviles():
    from app.contactos import celular_para_whatsapp, normalizar_celular

    assert normalizar_celular("3001234") == "3001234"  # contacto válido, no WhatsApp
    assert celular_para_whatsapp("3001234") is None
    assert celular_para_whatsapp("6012345678") is None
    assert celular_para_whatsapp("300 123 4567") == "573001234567"
    assert celular_para_whatsapp("+57 300 123 4567") == "573001234567"
    assert celular_para_whatsapp("") is None


def test_celular_legado_se_normaliza_o_se_descarta(
    monkeypatch, crear_residente, whatsapp_habilitado
):
    valido = crear_residente(celular="300 123 4567")
    invalido = crear_residente(celular="3001234")
    fijo = crear_residente(celular="6012345678")
    email, whatsapp = AdaptadorFalso(), AdaptadorFalso()
    reloj = Reloj(datetime(2026, 2, 6, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)
    adaptadores = {recordatorios.CANAL_EMAIL: email, recordatorios.CANAL_WHATSAPP: whatsapp}

    for uid in (valido, invalido, fijo):
        _paquete(uid)
        with SessionLocal() as db:
            asyncio.run(recordatorios.enviar_a_residente(db, db.get(User, uid), ahora=reloj(), adaptadores=adaptadores))

    assert len(_envios_a(whatsapp, "+573001234567")) == 1
    with SessionLocal() as db:
        for uid in (invalido, fijo):
            ids = [p.id for p in db.query(Package).filter(Package.resident_id == uid).all()]
            assert db.query(NotificationLog).filter(NotificationLog.package_id.in_(ids)).count() == 0


def test_el_barrido_agrupa_a_cada_residente(monkeypatch, crear_residente):
    uid1 = crear_residente(email="barrido1@example.com")
    uid2 = crear_residente(email="barrido2@example.com")
    _paquete(uid1)
    _paquete(uid2)
    email = AdaptadorFalso()
    reloj = Reloj(datetime(2026, 6, 2, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)

    asyncio.run(
        recordatorios.enviar_recordatorios(
            ahora=reloj(), adaptadores={recordatorios.CANAL_EMAIL: email}
        )
    )
    assert len(_envios_a(email, "barrido1@example.com")) == 1
    assert len(_envios_a(email, "barrido2@example.com")) == 1


def test_cancelacion_marca_el_intento_como_error(monkeypatch, crear_residente):
    uid = crear_residente(email="cancelado@example.com")
    pid, _ = _paquete(uid)
    reloj = Reloj(datetime(2026, 6, 3, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)

    class AdaptadorCancelable:
        configurado = True
        habilitado_global = True

        async def enviar(self, destinatario, asunto, texto):
            raise asyncio.CancelledError()

    async def correr():
        with SessionLocal() as db:
            try:
                await recordatorios.enviar_a_residente(
                    db,
                    db.get(User, uid),
                    ahora=reloj(),
                    adaptadores={recordatorios.CANAL_EMAIL: AdaptadorCancelable()},
                )
            except asyncio.CancelledError:
                pass

    asyncio.run(correr())
    with SessionLocal() as db:
        fila = db.query(NotificationLog).filter(NotificationLog.package_id == pid).one()
        assert fila.estado == "error"
        assert fila.error == "cancelado al apagar"


def test_un_error_de_ayer_no_bloquea_el_envio_de_hoy(monkeypatch, crear_residente):
    uid = crear_residente(email="despues-error@example.com")
    pid, codigo = _paquete(uid)
    email = AdaptadorFalso()
    ayer = datetime(2026, 5, 2, 15, 0)
    hoy = ayer + timedelta(days=1)
    monkeypatch.setattr(recordatorios, "utcnow", Reloj(hoy))

    with SessionLocal() as db:
        db.add(
            NotificationLog(
                package_id=pid,
                canal="email",
                destinatario="despues-error@example.com",
                enviado_at=ayer,
                estado="error",
                error="fallo de ayer",
                clave_unica=recordatorios.clave_unica(pid, "email", recordatorios.fecha_bogota(ayer)),
            )
        )
        db.commit()
        asyncio.run(
            recordatorios.enviar_a_residente(
                db,
                db.get(User, uid),
                ahora=hoy,
                adaptadores={recordatorios.CANAL_EMAIL: email},
            )
        )
        assert len(_envios_a(email, "despues-error@example.com")) == 1
        assert codigo in _envios_a(email, "despues-error@example.com")[0]["texto"]
        estados = [
            fila.estado
            for fila in db.query(NotificationLog)
            .filter(NotificationLog.package_id == pid)
            .order_by(NotificationLog.id)
            .all()
        ]
        assert estados == ["error", "enviado"]


def test_un_seco_de_ayer_no_bloquea_el_envio_de_hoy(monkeypatch, crear_residente):
    uid = crear_residente(email="despues-seco@example.com")
    pid, codigo = _paquete(uid)
    email = AdaptadorFalso()
    ayer = datetime(2026, 5, 1, 15, 0)
    hoy = ayer + timedelta(days=1)
    monkeypatch.setattr(recordatorios, "utcnow", Reloj(hoy))

    with SessionLocal() as db:
        db.add(
            NotificationLog(
                package_id=pid,
                canal="email",
                destinatario="despues-seco@example.com",
                enviado_at=ayer,
                estado="seco",
                error=None,
                clave_unica=recordatorios.clave_unica(pid, "email", recordatorios.fecha_bogota(ayer)),
            )
        )
        db.commit()
        asyncio.run(
            recordatorios.enviar_a_residente(
                db,
                db.get(User, uid),
                ahora=hoy,
                adaptadores={recordatorios.CANAL_EMAIL: email},
            )
        )
        assert len(_envios_a(email, "despues-seco@example.com")) == 1
        assert codigo in _envios_a(email, "despues-seco@example.com")[0]["texto"]
        estados = [
            fila.estado
            for fila in db.query(NotificationLog)
            .filter(NotificationLog.package_id == pid)
            .order_by(NotificationLog.id)
            .all()
        ]
        assert estados == ["seco", "enviado"]


def test_una_clave_duplicada_no_bloquea_los_demas_paquetes(monkeypatch, crear_residente):
    uid = crear_residente(email="duplicado@example.com")
    p1, c1 = _paquete(uid)
    p2, c2 = _paquete(uid)
    email = AdaptadorFalso()
    reloj = Reloj(datetime(2026, 4, 1, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)
    fecha = recordatorios.fecha_bogota(reloj())

    with SessionLocal() as db:
        # Otra instancia ya reclamó p1 hoy; p2 sigue libre.
        db.add(
            NotificationLog(
                package_id=p1,
                canal="email",
                destinatario="duplicado@example.com",
                enviado_at=reloj(),
                estado="error",
                error="otra instancia",
                clave_unica=recordatorios.clave_unica(p1, "email", fecha),
            )
        )
        db.commit()
        asyncio.run(
            recordatorios.enviar_a_residente(
                db,
                db.get(User, uid),
                ahora=reloj(),
                adaptadores={recordatorios.CANAL_EMAIL: email},
            )
        )
        assert len(_envios_a(email, "duplicado@example.com")) == 1
        texto = _envios_a(email, "duplicado@example.com")[0]["texto"]
        assert c1 in texto and c2 in texto  # el mensaje conserva el total
        assert db.query(NotificationLog).filter(NotificationLog.package_id == p1).count() == 1
        fila_p2 = db.query(NotificationLog).filter(NotificationLog.package_id == p2).one()
        assert fila_p2.estado == "enviado"


def test_reclamo_relanza_un_integrity_error_ajeno_a_la_clave(crear_residente):
    uid = crear_residente()
    pid, _ = _paquete(uid)
    with SessionLocal() as db:
        paquete = db.get(Package, pid)
        with pytest.raises(IntegrityError):
            recordatorios._reclamar(
                db,
                [paquete],
                recordatorios.CANAL_EMAIL,
                None,  # NOT NULL: no es una clave duplicada
                datetime(2026, 7, 1, 15, 0),
                "2026-07-01",
            )
        clave = recordatorios.clave_unica(pid, recordatorios.CANAL_EMAIL, "2026-07-01")
        assert db.query(NotificationLog).filter(NotificationLog.clave_unica == clave).count() == 0


def test_contacto_disponible_decide_el_canal(
    monkeypatch, crear_residente, whatsapp_habilitado
):
    reloj = Reloj(datetime(2026, 2, 3, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)

    solo_email = crear_residente(email="solo@example.com")
    solo_whatsapp = crear_residente(celular="573009998877")
    sin_contacto = crear_residente()

    email, whatsapp = AdaptadorFalso(), AdaptadorFalso()
    adaptadores = {recordatorios.CANAL_EMAIL: email, recordatorios.CANAL_WHATSAPP: whatsapp}

    for uid in (solo_email, solo_whatsapp, sin_contacto):
        _paquete(uid)
        with SessionLocal() as db:
            asyncio.run(recordatorios.enviar_a_residente(db, db.get(User, uid), ahora=reloj(), adaptadores=adaptadores))

    assert len(_envios_a(email, "solo@example.com")) == 1  # solo email → solo email
    assert len(_envios_a(whatsapp, "+573009998877")) == 1  # solo WhatsApp → solo WhatsApp
    # sin contacto no hay intento ni fila
    with SessionLocal() as db:
        ids = [p.id for p in db.query(Package).filter(Package.resident_id == sin_contacto).all()]
        assert db.query(NotificationLog).filter(NotificationLog.package_id.in_(ids)).count() == 0


def test_sin_configuracion_es_modo_seco(
    monkeypatch, crear_residente, whatsapp_habilitado, integracion_limpia
):
    uid = crear_residente(email="seco@example.com", celular="573001119999")
    pid, _ = _paquete(uid)
    reloj = Reloj(datetime(2026, 2, 4, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)

    def red_prohibida(*args, **kwargs):
        raise AssertionError("el modo seco no debe abrir red")

    monkeypatch.setattr(recordatorios.smtplib, "SMTP", red_prohibida)
    monkeypatch.setattr(recordatorios, "urlopen", red_prohibida)
    adaptadores = recordatorios.adaptadores_actuales()
    email = adaptadores[recordatorios.CANAL_EMAIL]
    whatsapp = adaptadores[recordatorios.CANAL_WHATSAPP]
    assert not email.configurado
    assert not whatsapp.configurado
    assert email.habilitado_global is True  # el correo nace encendido
    assert whatsapp.habilitado_global is False  # WhatsApp nace apagado

    with SessionLocal() as db:
        asyncio.run(recordatorios.enviar_a_residente(db, db.get(User, uid), ahora=reloj(), adaptadores=adaptadores))
        filas = {
            fila.canal: fila
            for fila in db.query(NotificationLog).filter(NotificationLog.package_id == pid).all()
        }
        # El maestro de WhatsApp apagado ni siquiera reclama fila.
        assert set(filas) == {recordatorios.CANAL_EMAIL}
        assert filas[recordatorios.CANAL_EMAIL].estado == "seco"
        assert filas[recordatorios.CANAL_EMAIL].error is None


def test_ambos_canales_en_seco_si_maestros_estan_encendidos(
    monkeypatch, crear_residente, whatsapp_habilitado, integracion_limpia
):
    with SessionLocal() as db:
        reg = db.get(IntegrationSetting, 1)
        reg.email_maestro_habilitado = True
        reg.whatsapp_maestro_habilitado = True
        db.commit()

    uid = crear_residente(email="seco2@example.com", celular="573001118888")
    pid, _ = _paquete(uid)
    reloj = Reloj(datetime(2026, 2, 7, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)

    def red_prohibida(*args, **kwargs):
        raise AssertionError("el modo seco no debe abrir red")

    monkeypatch.setattr(recordatorios.smtplib, "SMTP", red_prohibida)
    monkeypatch.setattr(recordatorios, "urlopen", red_prohibida)
    adaptadores = recordatorios.adaptadores_actuales()
    assert not adaptadores[recordatorios.CANAL_EMAIL].configurado
    assert not adaptadores[recordatorios.CANAL_WHATSAPP].configurado

    with SessionLocal() as db:
        asyncio.run(recordatorios.enviar_a_residente(db, db.get(User, uid), ahora=reloj(), adaptadores=adaptadores))
        filas = db.query(NotificationLog).filter(NotificationLog.package_id == pid).all()
        assert {fila.canal for fila in filas} == {
            recordatorios.CANAL_EMAIL,
            recordatorios.CANAL_WHATSAPP,
        }
        assert {fila.estado for fila in filas} == {"seco"}
        assert all(fila.error is None for fila in filas)


def test_solo_en_porteria_y_sin_terceros(monkeypatch, crear_residente):
    uid = crear_residente(email="estados@example.com")
    pid, codigo = _paquete(uid)
    otros = [
        _paquete(uid, status=status)[1]
        for status in ("entregado", "confirmado", "disputa", "cancelado")
    ]
    _paquete(uid, tercero=True)
    email = AdaptadorFalso()
    reloj = Reloj(datetime(2026, 2, 5, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)

    with SessionLocal() as db:
        asyncio.run(
            recordatorios.enviar_a_residente(
                db,
                db.get(User, uid),
                ahora=reloj(),
                adaptadores={recordatorios.CANAL_EMAIL: email},
            )
        )
        assert db.query(NotificationLog).filter(NotificationLog.package_id == pid).count() == 1
    texto = _envios_a(email, "estados@example.com")[0]["texto"]
    assert "Tienes 1 paquete sin reclamar" in texto
    assert codigo in texto
    for codigo_ajeno in otros:
        assert codigo_ajeno not in texto


def test_registrar_paquete_dispara_aviso_sin_romper_la_respuesta(
    client, monkeypatch, crear_residente, whatsapp_habilitado
):
    uid = crear_residente(email="inmediato@example.com", celular="573001117777")
    email, whatsapp = AdaptadorFalso(), AdaptadorFalso()
    monkeypatch.setattr(
        recordatorios,
        "adaptadores_actuales",
        lambda *args, **kwargs: {recordatorios.CANAL_EMAIL: email, recordatorios.CANAL_WHATSAPP: whatsapp},
    )
    monkeypatch.setattr(recordatorios, "utcnow", Reloj(datetime(2026, 3, 1, 15, 0)))

    login(client, "guarda1")
    r = client.post("/api/packages", json={"resident_id": uid, "description": "caja", "photo_b64": FOTO})
    assert r.status_code == 200
    codigo = r.json()["package"]["short_code"]
    assert len(_envios_a(email, "inmediato@example.com")) == 1
    assert len(_envios_a(whatsapp, "+573001117777")) == 1
    assert codigo in _envios_a(email, "inmediato@example.com")[0]["texto"]


def test_fallo_de_red_no_rompe_el_registro(
    client, monkeypatch, crear_residente, whatsapp_habilitado
):
    uid = crear_residente(email="caido@example.com", celular="573001116666")
    monkeypatch.setattr(
        recordatorios,
        "adaptadores_actuales",
        lambda *args, **kwargs: {
            recordatorios.CANAL_EMAIL: AdaptadorFalso(falla=True),
            recordatorios.CANAL_WHATSAPP: AdaptadorFalso(falla=True),
        },
    )
    monkeypatch.setattr(recordatorios, "utcnow", Reloj(datetime(2026, 3, 2, 15, 0)))

    login(client, "guarda1")
    r = client.post("/api/packages", json={"resident_id": uid, "description": "caja", "photo_b64": FOTO})
    assert r.status_code == 200
    with SessionLocal() as db:
        paquete = db.query(Package).filter(Package.resident_id == uid).first()
        filas = db.query(NotificationLog).filter(NotificationLog.package_id == paquete.id).all()
        assert {fila.estado for fila in filas} == {"error"}
        assert all(fila.error == "RuntimeError" for fila in filas)


def test_whatsapp_apagado_no_crea_filas_ni_toca_la_red(
    monkeypatch, crear_residente, integracion_limpia
):
    """Con credenciales y adaptador real, apagado no envía, no registra y no abre red."""
    with SessionLocal() as db:
        integraciones.guardar_whatsapp(
            db,
            sid="AC123",
            token="secreto",
            remitente="+14155238886",
            modo="sandbox",
            plantilla_invitacion_sid="",
            plantilla_paquete_sid="",
            habilitado=True,
            por="prueba",
        )
    uid = crear_residente(email="apagado@example.com", celular="573001110001")
    pid, _ = _paquete(uid)
    reloj = Reloj(datetime(2026, 8, 1, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)

    def red_prohibida(*args, **kwargs):
        raise AssertionError("el canal apagado no debe abrir red")

    monkeypatch.setattr(recordatorios, "urlopen", red_prohibida)
    email = AdaptadorFalso()
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        anterior = conjunto.whatsapp_habilitado
        conjunto.whatsapp_habilitado = False
        db.commit()
    try:
        adaptadores = recordatorios.adaptadores_actuales()
        adaptadores[recordatorios.CANAL_EMAIL] = email
        whatsapp = adaptadores[recordatorios.CANAL_WHATSAPP]
        assert whatsapp.configurado
        assert whatsapp.habilitado_global

        with SessionLocal() as db:
            asyncio.run(
                recordatorios.enviar_a_residente(
                    db, db.get(User, uid), ahora=reloj(), adaptadores=adaptadores
                )
            )
            filas = db.query(NotificationLog).filter(NotificationLog.package_id == pid).all()
            assert {fila.canal for fila in filas} == {recordatorios.CANAL_EMAIL}
            assert all(fila.estado == "enviado" for fila in filas)
        assert len(_envios_a(email, "apagado@example.com")) == 1
    finally:
        with SessionLocal() as db:
            conjunto = db.get(Conjunto, conjunto_test_id())
            conjunto.whatsapp_habilitado = anterior
            db.commit()


def test_whatsapp_encendido_envia_con_adaptador(monkeypatch, crear_residente, whatsapp_habilitado):
    uid = crear_residente(email="encendido@example.com", celular="573001110002")
    pid, _ = _paquete(uid)
    reloj = Reloj(datetime(2026, 8, 2, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)
    email, whatsapp = AdaptadorFalso(), AdaptadorFalso()

    with SessionLocal() as db:
        asyncio.run(
            recordatorios.enviar_a_residente(
                db,
                db.get(User, uid),
                ahora=reloj(),
                adaptadores={
                    recordatorios.CANAL_EMAIL: email,
                    recordatorios.CANAL_WHATSAPP: whatsapp,
                },
            )
        )
        filas = db.query(NotificationLog).filter(NotificationLog.package_id == pid).all()
        assert {fila.canal for fila in filas} == {
            recordatorios.CANAL_EMAIL,
            recordatorios.CANAL_WHATSAPP,
        }
        assert all(fila.estado == "enviado" for fila in filas)
    assert len(_envios_a(email, "encendido@example.com")) == 1
    assert len(_envios_a(whatsapp, "+573001110002")) == 1


def test_whatsapp_produccion_sin_plantilla_no_abre_red_y_registra_seco(
    monkeypatch, crear_residente, whatsapp_habilitado
):
    uid = crear_residente(email="respaldo@example.com", celular="573001113333")
    pid, _ = _paquete(uid)
    reloj = Reloj(datetime(2026, 8, 3, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)

    def red_prohibida(*args, **kwargs):
        raise AssertionError("sin plantilla no debe abrir red")

    monkeypatch.setattr(recordatorios, "urlopen", red_prohibida)
    email = AdaptadorFalso()
    whatsapp = recordatorios.AdaptadorWhatsApp(
        sid="AC123",
        token="secreto",
        remitente="+14155238886",
        modo="produccion",
        plantilla_paquete_sid="",
    )
    with SessionLocal() as db:
        asyncio.run(
            recordatorios.enviar_a_residente(
                db,
                db.get(User, uid),
                ahora=reloj(),
                adaptadores={
                    recordatorios.CANAL_EMAIL: email,
                    recordatorios.CANAL_WHATSAPP: whatsapp,
                },
            )
        )
        filas = {
            fila.canal: fila
            for fila in db.query(NotificationLog).filter(NotificationLog.package_id == pid).all()
        }
        assert filas[recordatorios.CANAL_WHATSAPP].estado == "seco"
        assert filas[recordatorios.CANAL_WHATSAPP].error is None
        assert filas[recordatorios.CANAL_EMAIL].estado == "enviado"
    assert len(_envios_a(email, "respaldo@example.com")) == 1


def test_whatsapp_produccion_con_plantilla_envia_content_sid_y_variables(monkeypatch):
    capturado = {}

    class Respuesta:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"{}"

    def urlopen_falso(peticion, timeout=None):
        capturado["url"] = peticion.full_url
        capturado["datos"] = peticion.data
        return Respuesta()

    monkeypatch.setattr(recordatorios, "urlopen", urlopen_falso)
    adaptador = recordatorios.AdaptadorWhatsApp(
        sid="AC123",
        token="secreto",
        remitente="+14155238886",
        modo="produccion",
        plantilla_paquete_sid="HXpaquete",
    )
    paquete = SimpleNamespace(
        short_code="NT1234", numero_guia="GUIA-NT1234", description="caja azul"
    )
    asyncio.run(
        adaptador.enviar_paquete("+573001112233", "asunto", "texto", [paquete])
    )

    assert capturado["url"] == "https://api.twilio.com/2010-04-01/Accounts/AC123/Messages.json"
    datos = parse_qs(capturado["datos"].decode("utf-8"))
    assert datos["From"] == ["whatsapp:+14155238886"]
    assert datos["To"] == ["whatsapp:+573001112233"]
    assert datos["ContentSid"] == ["HXpaquete"]
    assert "Body" not in datos
    assert json.loads(datos["ContentVariables"][0]) == {
        "1": "1",
        "2": "Código NT1234 — guía GUIA-NT1234 — caja azul",
    }


def test_ambos_canales_disponibles_envian_cuando_corresponde(
    monkeypatch, crear_residente, whatsapp_habilitado
):
    uid = crear_residente(email="ambos@example.com", celular="573001114444")
    pid, _ = _paquete(uid)
    reloj = Reloj(datetime(2026, 8, 4, 15, 0))
    monkeypatch.setattr(recordatorios, "utcnow", reloj)
    email, whatsapp = AdaptadorFalso(), AdaptadorFalso()
    email.habilitado_global = True
    whatsapp.habilitado_global = True

    with SessionLocal() as db:
        asyncio.run(
            recordatorios.enviar_a_residente(
                db,
                db.get(User, uid),
                ahora=reloj(),
                adaptadores={
                    recordatorios.CANAL_EMAIL: email,
                    recordatorios.CANAL_WHATSAPP: whatsapp,
                },
            )
        )
        filas = db.query(NotificationLog).filter(NotificationLog.package_id == pid).all()
        assert {fila.canal for fila in filas} == {
            recordatorios.CANAL_EMAIL,
            recordatorios.CANAL_WHATSAPP,
        }
        assert all(fila.estado == "enviado" for fila in filas)
    assert len(_envios_a(email, "ambos@example.com")) == 1
    assert len(_envios_a(whatsapp, "+573001114444")) == 1


def test_email_en_mi_perfil(client, crear_residente):
    uid = crear_residente()
    with SessionLocal() as db:
        username = db.get(User, uid).username
    login(client, username)

    r = client.patch("/api/perfil", json={"celular": "300 555 6677"})
    assert r.status_code == 200
    assert r.json()["celular"] == "573005556677"

    # Un PATCH del correo no borra el celular (y el PATCH del celular no borra
    # el correo): solo se toca lo que llega en el cuerpo.
    r = client.patch("/api/perfil", json={"email": "Residente@Example.COM"})
    assert r.status_code == 200
    assert r.json()["email"] == "residente@example.com"
    assert r.json()["celular"] == "573005556677"
    page = client.get("/cuenta").text
    assert 'name="email"' in page
    assert 'value="residente@example.com"' in page
    assert 'value="573005556677"' in page

    # El correo es del dueño del perfil: no aparece en la vista de otro residente
    # ni en el buscador que usa portería.
    login(client, "residente1")
    assert "residente@example.com" not in client.get("/cuenta").text
    login(client, "guarda1")
    encontrados = client.get("/api/residentes", params={"q": username}).json()["residentes"]
    assert encontrados and "email" not in encontrados[0]

    login(client, username)
    r = client.patch("/api/perfil", json={"email": "no-es-un-correo"})
    assert r.status_code == 400
    with SessionLocal() as db:
        assert db.get(User, uid).email == "residente@example.com"

    r = client.patch("/api/perfil", json={"email": ""})
    assert r.status_code == 200
    assert r.json()["email"] is None
    assert r.json()["celular"] == "573005556677"


def test_bucle_de_recordatorios_se_cancela_limpio(monkeypatch):
    llamadas = []

    async def barrido_falso():
        llamadas.append(1)
        await asyncio.sleep(3600)

    monkeypatch.setattr(recordatorios, "enviar_recordatorios", barrido_falso)

    async def correr():
        tarea = asyncio.create_task(recordatorios.bucle_recordatorios())
        await asyncio.sleep(0)
        tarea.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tarea

    asyncio.run(correr())
    assert llamadas == [1]


def test_lifespan_cancela_el_barrido(monkeypatch):
    from app import main as main_mod
    from app.routers import api as api_mod

    cancelado = []

    async def bucle_falso():
        try:
            while True:
                await asyncio.sleep(3600)
        finally:
            cancelado.append(True)

    monkeypatch.setattr(main_mod.recordatorios, "bucle_recordatorios", bucle_falso)
    monkeypatch.setattr(main_mod, "_ensure_schema", lambda: None)
    for nombre in (
        "limpiar_fotos_vencidas",
        "limpiar_fotos_documento_vencidas",
        "auto_finalizar_visitas",
        "asignar_codigos_faltantes",
        "purgar_visitas_antiguas",
        "purgar_paquetes_antiguos",
        "autoconfirmar_paquetes",
    ):
        monkeypatch.setattr(api_mod, nombre, lambda db: 0)

    with TestClient(main_mod.app) as cliente:
        assert cliente.get("/health").status_code == 200
    assert cancelado == [True]


def test_remitente_whatsapp_exige_indicativo():
    assert recordatorios.AdaptadorWhatsApp(
        sid="AC123", token="secreto", remitente="+14155238886"
    ).remitente == "whatsapp:+14155238886"
    assert recordatorios.AdaptadorWhatsApp(
        sid="AC123", token="secreto", remitente="+573001234567"
    ).remitente == "whatsapp:+573001234567"
    assert recordatorios.AdaptadorWhatsApp(
        sid="AC123", token="secreto", remitente="3001234567"
    ).remitente == ""


def test_adaptador_whatsapp_construye_la_peticion(monkeypatch):
    capturado = {}

    class Respuesta:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"{}"

    def urlopen_falso(peticion, timeout=None):
        capturado["url"] = peticion.full_url
        capturado["authorization"] = peticion.get_header("Authorization")
        capturado["content_type"] = peticion.get_header("Content-type")
        capturado["datos"] = peticion.data
        capturado["timeout"] = timeout
        return Respuesta()

    monkeypatch.setattr(recordatorios, "urlopen", urlopen_falso)
    adaptador = recordatorios.AdaptadorWhatsApp(
        sid="AC123", token="secreto", remitente="+14155238886", modo="sandbox"
    )
    asyncio.run(adaptador.enviar("+573001112233", "asunto", "Tienes 1 paquete sin reclamar"))

    assert capturado["url"] == "https://api.twilio.com/2010-04-01/Accounts/AC123/Messages.json"
    assert capturado["authorization"].startswith("Basic ")
    assert capturado["content_type"] == "application/x-www-form-urlencoded"
    assert capturado["timeout"] == recordatorios.TIEMPO_ESPERA_SEGUNDOS
    datos = parse_qs(capturado["datos"].decode("utf-8"))
    assert datos["From"] == ["whatsapp:+14155238886"]
    assert datos["To"] == ["whatsapp:+573001112233"]
    assert datos["Body"] == ["Tienes 1 paquete sin reclamar"]


def test_adaptador_whatsapp_no_filtra_el_destinatario_en_el_error(monkeypatch):
    def urlopen_falso(peticion, timeout=None):
        cuerpo = (
            b'{"code": 63016, "message": "Fuera de la ventana de 24 horas", '
            b'"to": "whatsapp:+573001112233"}'
        )
        raise HTTPError(peticion.full_url, 400, "Bad Request", {}, io.BytesIO(cuerpo))

    monkeypatch.setattr(recordatorios, "urlopen", urlopen_falso)
    adaptador = recordatorios.AdaptadorWhatsApp(sid="AC123", token="secreto", remitente="+14155238886")
    with pytest.raises(RuntimeError) as error:
        asyncio.run(adaptador.enviar("+573001112233", "asunto", "texto"))
    detalle = str(error.value)
    assert "63016" in detalle
    assert "573001112233" not in detalle


def test_adaptador_whatsapp_envuelve_un_error_de_red(monkeypatch):
    def urlopen_falso(peticion, timeout=None):
        raise URLError("sin red")

    monkeypatch.setattr(recordatorios, "urlopen", urlopen_falso)
    adaptador = recordatorios.AdaptadorWhatsApp(sid="AC123", token="secreto", remitente="+14155238886")
    with pytest.raises(RuntimeError) as error:
        asyncio.run(adaptador.enviar("+573001112233", "asunto", "texto"))
    detalle = str(error.value)
    assert "URLError" in detalle
    assert "573001112233" not in detalle


def test_adaptador_email_usa_starttls_y_login(monkeypatch):
    eventos = []

    class SMTPFalso:
        def __init__(self, host, puerto, timeout=None):
            eventos.append(("conectar", host, puerto, timeout))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            eventos.append(("ehlo",))

        def starttls(self, context=None):
            eventos.append(("starttls", context is not None))

        def login(self, usuario, password):
            eventos.append(("login", usuario, password))

        def send_message(self, mensaje, to_addrs=None):
            eventos.append(("enviar", mensaje["To"], mensaje["Subject"], mensaje.get_content().strip()))

    monkeypatch.setattr(recordatorios.smtplib, "SMTP", SMTPFalso)
    adaptador = recordatorios.AdaptadorEmail(
        host="smtp.example.com",
        puerto=587,
        usuario="usuario",
        password="clave",
        remitente="avisos@example.com",
        tls=True,
    )
    asyncio.run(adaptador.enviar("destino@example.com", "Asunto", "Cuerpo"))

    assert ("conectar", "smtp.example.com", 587, recordatorios.TIEMPO_ESPERA_SEGUNDOS) in eventos
    assert ("starttls", True) in eventos
    assert ("login", "usuario", "clave") in eventos
    enviado = next(evento for evento in eventos if evento[0] == "enviar")
    assert enviado[1] == "destino@example.com"
    assert enviado[2] == "Asunto"
    assert "Cuerpo" in enviado[3]


_ESPERADOS_AVISO = {
    "es": {
        "asunto_uno": "Tienes 1 paquete sin reclamar — VIE",
        "asunto_varios": "Tienes 2 paquetes sin reclamar — VIE",
        "apertura_uno": "Tienes 1 paquete sin reclamar en portería.",
        "apertura_varios": "Tienes 2 paquetes sin reclamar en portería.",
        "reclamo_uno": "Reclámalo con tu QR o tu código en portería.",
        "reclamo_varios": "Reclámalos con tu QR o tu código en portería.",
        "codigo": "Código",
        "guia": "guía",
        "fallback": "Paquete en portería",
        "abrir": "También puedes abrirlo aquí:",
        "pie": "Aviso automático de VIE; no respondas a este mensaje.",
        "resumen_url": "Reclamo:",
        "instruccion_qr": "Presenta el QR firmado en portería. El QR firmado registra la entrega segura.",
        "instruccion_barras": "Presenta el QR firmado o el código de barras en portería. El QR firmado registra la entrega segura.",
        "instruccion_tercero_qr": "Presenta este QR firmado y tu documento de identidad en portería. El código identifica el paquete; la entrega exige cotejar tu documento.",
        "instruccion_tercero_barras": "Presenta el QR firmado o el código de barras y tu documento de identidad en portería. El código identifica el paquete; la entrega exige cotejar tu documento.",
        "asunto_tercero": "Paquete en portería — VIE",
        "tercero_nombre": "Hay un paquete en portería a nombre de Persona Tercera.",
        "tercero_sin_nombre": "Hay un paquete en portería para ti.",
    },
    "en": {
        "asunto_uno": "You have 1 unclaimed package — VIE",
        "asunto_varios": "You have 2 unclaimed packages — VIE",
        "apertura_uno": "You have 1 unclaimed package at the gate.",
        "apertura_varios": "You have 2 unclaimed packages at the gate.",
        "reclamo_uno": "Claim it with your QR or your code at the gate.",
        "reclamo_varios": "Claim them with your QR or your code at the gate.",
        "codigo": "Code",
        "guia": "tracking",
        "fallback": "Package at the gate",
        "abrir": "You can also open it here:",
        "pie": "Automated notice from VIE; do not reply to this message.",
        "resumen_url": "Claim:",
        "instruccion_qr": "Show the signed QR at the gate. The signed QR records a secure delivery.",
        "instruccion_barras": "Show the signed QR or the barcode at the gate. The signed QR records a secure delivery.",
        "instruccion_tercero_qr": "Show this signed QR and your ID document at the gate. The code identifies the package; delivery requires checking your document.",
        "instruccion_tercero_barras": "Show the signed QR or the barcode and your ID document at the gate. The code identifies the package; delivery requires checking your document.",
        "asunto_tercero": "Package at the gate — VIE",
        "tercero_nombre": "There is a package at the gate for Persona Tercera.",
        "tercero_sin_nombre": "There is a package at the gate for you.",
    },
    "pt": {
        "asunto_uno": "Você tem 1 pacote para retirar — VIE",
        "asunto_varios": "Você tem 2 pacotes para retirar — VIE",
        "apertura_uno": "Você tem 1 pacote para retirar na portaria.",
        "apertura_varios": "Você tem 2 pacotes para retirar na portaria.",
        "reclamo_uno": "Retire-o com seu QR ou seu código na portaria.",
        "reclamo_varios": "Retire-os com seu QR ou seu código na portaria.",
        "codigo": "Código",
        "guia": "rastreio",
        "fallback": "Pacote na portaria",
        "abrir": "Você também pode abri-lo aqui:",
        "pie": "Aviso automático do VIE; não responda a esta mensagem.",
        "resumen_url": "Retirada:",
        "instruccion_qr": "Apresente o QR assinado na portaria. O QR assinado registra a entrega segura.",
        "instruccion_barras": "Apresente o QR assinado ou o código de barras na portaria. O QR assinado registra a entrega segura.",
        "instruccion_tercero_qr": "Apresente este QR assinado e seu documento de identidade na portaria. O código identifica o pacote; a entrega exige conferir seu documento.",
        "instruccion_tercero_barras": "Apresente o QR assinado ou o código de barras e seu documento de identidade na portaria. O código identifica o pacote; a entrega exige conferir seu documento.",
        "asunto_tercero": "Pacote na portaria — VIE",
        "tercero_nombre": "Há um pacote na portaria em nome de Persona Tercera.",
        "tercero_sin_nombre": "Há um pacote na portaria para você.",
    },
    "fr": {
        "asunto_uno": "Vous avez 1 colis à réclamer — VIE",
        "asunto_varios": "Vous avez 2 colis à réclamer — VIE",
        "apertura_uno": "Vous avez 1 colis à réclamer à la guérite.",
        "apertura_varios": "Vous avez 2 colis à réclamer à la guérite.",
        "reclamo_uno": "Réclamez-le avec votre QR ou votre code à la guérite.",
        "reclamo_varios": "Réclamez-les avec votre QR ou votre code à la guérite.",
        "codigo": "Code",
        "guia": "suivi",
        "fallback": "Colis à la guérite",
        "abrir": "Vous pouvez aussi l’ouvrir ici :",
        "pie": "Avis automatique de VIE; ne répondez pas à ce message.",
        "resumen_url": "Réclamation :",
        "instruccion_qr": "Montrez le QR signé à la guérite. Le QR signé consigne une remise sécurisée.",
        "instruccion_barras": "Montrez le QR signé ou le code à barres à la guérite. Le QR signé consigne une remise sécurisée.",
        "instruccion_tercero_qr": "Montrez ce QR signé et votre pièce d’identité à la guérite. Le code identifie le colis; la remise exige de vérifier votre pièce.",
        "instruccion_tercero_barras": "Montrez le QR signé ou le code à barres et votre pièce d’identité à la guérite. Le code identifie le colis; la remise exige de vérifier votre pièce.",
        "asunto_tercero": "Colis à la guérite — VIE",
        "tercero_nombre": "Il y a un colis à la guérite au nom de Persona Tercera.",
        "tercero_sin_nombre": "Il y a un colis à la guérite pour vous.",
    },
}


def _paquete_sintetico(codigo="K7M2PA", guia="GUIA-1", descripcion="caja azul"):
    return SimpleNamespace(
        uuid=str(uuid4()),
        short_code=codigo,
        numero_guia=guia,
        description=descripcion,
        tower="4",
        apartment="401",
        nombre_tercero=None,
    )


def _conjunto_sintetico(formato="qr"):
    return Conjunto(name="Conjunto Prueba", code="prueba", formato_codigo=formato)


@pytest.mark.parametrize("idioma", list(_ESPERADOS_AVISO))
def test_texto_paquetes_por_idioma_con_singular_y_plural(idioma):
    esperado = _ESPERADOS_AVISO[idioma]
    uno = _paquete_sintetico()
    asunto, cuerpo = recordatorios.texto_paquetes([uno], idioma=idioma)
    assert asunto == esperado["asunto_uno"]
    assert esperado["apertura_uno"] in cuerpo
    assert f'{esperado["codigo"]} K7M2PA' in cuerpo
    assert f'{esperado["guia"]} GUIA-1' in cuerpo
    assert esperado["reclamo_uno"] in cuerpo
    assert esperado["pie"] in cuerpo

    dos = [_paquete_sintetico(), _paquete_sintetico("B8N3QB", "GUIA-2")]
    asunto, cuerpo = recordatorios.texto_paquetes(dos, idioma=idioma)
    assert asunto == esperado["asunto_varios"]
    assert esperado["apertura_varios"] in cuerpo
    assert esperado["reclamo_varios"] in cuerpo

    vacio = _paquete_sintetico(codigo=None, guia=None, descripcion=None)
    assert esperado["fallback"] in recordatorios.texto_paquetes([vacio], idioma=idioma)[1]


@pytest.mark.parametrize("idioma", list(_ESPERADOS_AVISO))
def test_aviso_paquetes_traduce_texto_html_resumen_e_instrucciones(idioma):
    esperado = _ESPERADOS_AVISO[idioma]
    for formato, clave_instruccion in (
        ("qr", "instruccion_qr"),
        ("barras", "instruccion_barras"),
    ):
        aviso = recordatorios.construir_aviso_paquetes(
            [_paquete_sintetico()],
            conjunto=_conjunto_sintetico(formato),
            base_publica="https://vie.example.com",
            incluir_imagenes=False,
            idioma=idioma,
        )
        assert aviso["asunto"] == esperado["asunto_uno"]
        assert esperado["apertura_uno"] in aviso["texto"]
        assert f'{esperado["codigo"]} K7M2PA' in aviso["texto"]
        assert f'{esperado["guia"]} GUIA-1' in aviso["texto"]
        assert esperado["abrir"] in aviso["texto"]
        assert esperado["pie"] in aviso["texto"]
        assert esperado[clave_instruccion] in aviso["texto"]
        assert "https://vie.example.com/reclamo/" in aviso["texto"]
        assert esperado["abrir"] in aviso["html"]
        assert esperado["pie"] in aviso["html"]
        assert esperado[clave_instruccion] in aviso["html"]
        assert esperado["resumen_url"] in aviso["resumen"]
        assert "https://vie.example.com/reclamo/" in aviso["resumen"]
        assert f'{esperado["codigo"]} K7M2PA' in aviso["resumen"]


@pytest.mark.parametrize("idioma", list(_ESPERADOS_AVISO))
def test_aviso_tercero_traduce_apertura_e_instrucciones(idioma):
    esperado = _ESPERADOS_AVISO[idioma]
    con_nombre = _paquete_sintetico()
    con_nombre.nombre_tercero = "Persona Tercera"
    for formato, clave_instruccion in (
        ("qr", "instruccion_tercero_qr"),
        ("barras", "instruccion_tercero_barras"),
    ):
        aviso = recordatorios.construir_aviso_paquetes(
            [con_nombre],
            conjunto=_conjunto_sintetico(formato),
            base_publica="https://vie.example.com",
            para_tercero=True,
            incluir_imagenes=False,
            idioma=idioma,
        )
        assert aviso["asunto"] == esperado["asunto_tercero"]
        assert esperado["tercero_nombre"] in aviso["texto"]
        assert esperado[clave_instruccion] in aviso["texto"]
        assert esperado[clave_instruccion] in aviso["html"]
        assert esperado["codigo"] + " K7M2PA" in aviso["texto"]
        assert esperado["guia"] + " GUIA-1" in aviso["texto"]

    sin_nombre = _paquete_sintetico()
    sin_nombre.nombre_tercero = None
    aviso = recordatorios.construir_aviso_paquetes(
        [sin_nombre],
        conjunto=_conjunto_sintetico("qr"),
        base_publica="https://vie.example.com",
        para_tercero=True,
        incluir_imagenes=False,
        idioma=idioma,
    )
    assert esperado["tercero_sin_nombre"] in aviso["texto"]


def test_aviso_en_espanol_por_defecto_sin_idioma_explicito():
    aviso = recordatorios.construir_aviso_paquetes(
        [_paquete_sintetico()],
        conjunto=_conjunto_sintetico("qr"),
        base_publica="https://vie.example.com",
        incluir_imagenes=False,
    )
    assert aviso["asunto"] == "Tienes 1 paquete sin reclamar — VIE"
    assert "Tienes 1 paquete sin reclamar en portería." in aviso["texto"]
    assert "También puedes abrirlo aquí:" in aviso["texto"]
    assert "Reclamo: https://vie.example.com/reclamo/" in aviso["resumen"]


def test_whatsapp_produccion_usa_resumen_traducido(monkeypatch):
    aviso = recordatorios.construir_aviso_paquetes(
        [_paquete_sintetico()],
        conjunto=_conjunto_sintetico("qr"),
        base_publica="https://vie.example.com",
        incluir_imagenes=False,
        idioma="en",
    )
    capturado = {}

    class RespuestaFalsa:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"{}"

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
            [_paquete_sintetico()],
            resumen=aviso["resumen"],
            media_urls=aviso["media_urls"],
        )
    )
    datos = parse_qs(capturado["datos"].decode("utf-8"))
    variables = json.loads(datos["ContentVariables"][0])
    assert variables["1"] == "1"
    assert variables["2"] == aviso["resumen"]
    assert "Claim: https://vie.example.com/reclamo/" in variables["2"]
    assert "Code K7M2PA" in variables["2"]


def test_barrido_en_segundo_plano_usa_idioma_guardado(crear_residente):
    uid = crear_residente(email="english315@example.com")
    with SessionLocal() as db:
        usuario = db.get(User, uid)
        usuario.idioma = "en"
        db.commit()
    pid, codigo = _paquete(uid)
    email = AdaptadorFalso()
    asyncio.run(
        recordatorios.enviar_recordatorios(
            ahora=datetime(2026, 4, 1, 15, 0),
            adaptadores={recordatorios.CANAL_EMAIL: email},
        )
    )
    envios = _envios_a(email, "english315@example.com")
    assert len(envios) == 1
    assert envios[0]["asunto"] == "You have 1 unclaimed package — VIE"
    assert "You have 1 unclaimed package at the gate." in envios[0]["texto"]
    assert f"Code {codigo}" in envios[0]["texto"]
