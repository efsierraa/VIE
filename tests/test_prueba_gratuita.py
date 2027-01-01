"""Prueba gratuita de 30 días (#308): alta, elegibilidad, cupo, conversión y purga."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from conftest import login
from app import i18n, limitador, main as main_mod, mercadopago, prueba_correo, pruebas_gratuitas, suscripciones
from app.auth import hash_password
from app.contactos import ContactoInvalido
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    AsistenteAuditoria,
    AsistenteConfigConjunto,
    AsistentePrecioConjunto,
    AsistenteUsoEvento,
    AsistenteUsuarioPolitica,
    AuditoriaMarcaOrganizacion,
    Conjunto,
    DocumentEvidencePhoto,
    EditLog,
    Feedback,
    FeedbackAttachment,
    Invitation,
    MarcaLogo,
    NotificationLog,
    Organization,
    Package,
    PackageDocumentCheck,
    PagoSuscripcion,
    PoolAccess,
    PruebaConjuntoExtra,
    PruebaElegibilidad,
    PruebaSuscripcion,
    SolicitudPagoManual,
    SolicitudPrueba,
    Suscripcion,
    SuscripcionConfig,
    User,
    Visit,
)
from app.retencion_suscripciones import purgar_conjuntos_vencidos, suscripciones_candidatas
from app.utils import utcnow

_ENVIAR_VERIFICACION_REAL = prueba_correo.enviar_verificacion


def _datos_alta(sufijo: str, *, email: str | None = None) -> dict[str, str]:
    return {
        "organizacion": f"Administración {sufijo}",
        "conjunto": f"Conjunto {sufijo}",
        "codigo": f"c{sufijo}",
        "pais": "CO",
        "nombres": "Admin",
        "apellidos": "Prueba",
        "username": f"admin_{sufijo}",
        "email": email or f"admin_{sufijo}@example.com",
        "password": "ClaveSegura123",
    }


@pytest.fixture(autouse=True)
def correos_prueba(monkeypatch):
    enviados: list[dict] = []

    def _capturar(db, request, **kwargs):
        enviados.append(kwargs)

    monkeypatch.setattr(prueba_correo, "enviar_verificacion", _capturar)
    return enviados


def _confirmar_correo(client, envio: dict) -> object:
    return client.get(
        f"/suscribirse/verificar/{envio['token']}", follow_redirects=False
    )


def _campos_config() -> tuple[str, ...]:
    return (
        "precio_cop",
        "limite_usuarios",
        "max_conjuntos_organizacion",
        "dias_gracia",
        "email_soporte",
        "pagos_habilitados",
        "prueba_habilitada",
        "prueba_dias",
        "prueba_limite_usuarios",
        "prueba_dias_aviso",
    )


@pytest.fixture(autouse=True)
def config_guardada():
    with SessionLocal() as db:
        reg = suscripciones.obtener_config(db, crear=True)
        original = {campo: getattr(reg, campo) for campo in _campos_config()}
    yield original
    with SessionLocal() as db:
        reg = suscripciones.obtener_config(db, crear=True)
        for campo, valor in original.items():
            setattr(reg, campo, valor)
        db.commit()


def _activar_prueba(**cambios):
    with SessionLocal() as db:
        reg = suscripciones.obtener_config(db, crear=True)
        reg.prueba_habilitada = True
        reg.prueba_dias = cambios.get("prueba_dias", 30)
        reg.prueba_limite_usuarios = cambios.get("prueba_limite_usuarios", 25)
        reg.prueba_dias_aviso = cambios.get("prueba_dias_aviso", 5)
        if "limite_usuarios" in cambios:
            reg.limite_usuarios = cambios["limite_usuarios"]
        db.commit()
        return {
            campo: getattr(reg, campo) for campo in _campos_config()
        }


def _crear_trial(
    *,
    sufijo: str | None = None,
    inicio: datetime | None = None,
    fin: datetime | None = None,
    limite_usuarios: int = 25,
    email: str | None = None,
    crear_elegibilidad: bool = False,
) -> dict:
    sufijo = sufijo or uuid4().hex[:8]
    inicio = inicio or utcnow()
    fin = fin or inicio + timedelta(days=30)
    correo = email or f"trial_{sufijo}@example.com"
    with SessionLocal() as db:
        org = Organization(name=f"Org Trial {sufijo}")
        db.add(org)
        db.flush()
        conjunto = Conjunto(
            organization_id=org.id,
            name=f"Conjunto Trial {sufijo}",
            code=f"t{sufijo}",
            pais="CO",
            active=True,
        )
        db.add(conjunto)
        db.flush()
        admin = User(
            username=f"admin_{sufijo}",
            password_hash=hash_password("clave123"),
            nombres="Admin",
            apellidos="Trial",
            role="admin",
            conjunto_id=conjunto.id,
            email=correo,
            active=True,
        )
        db.add(admin)
        db.flush()
        suscripcion = Suscripcion(
            conjunto_id=conjunto.id,
            admin_id=admin.id,
            estado="pendiente",
            proveedor="mercadopago",
            precio_cop=50000,
            moneda="COP",
            payer_email=correo,
            checkout_token=f"token-{sufijo}-" + "x" * 20,
            periodo_fin=None,
        )
        db.add(suscripcion)
        db.flush()
        prueba = PruebaSuscripcion(
            suscripcion_id=suscripcion.id,
            inicio_en=inicio,
            fin_en=fin,
            limite_usuarios=limite_usuarios,
        )
        db.add(prueba)
        if crear_elegibilidad:
            canonico = pruebas_gratuitas.canonicalizar_email_elegibilidad(correo)
            db.add(
                PruebaElegibilidad(
                    email_hash=pruebas_gratuitas.hash_email_elegibilidad(canonico),
                    username_hash=pruebas_gratuitas.hash_senal_elegibilidad(
                        "username", admin.username
                    ),
                    organizacion_hash=pruebas_gratuitas.hash_senal_elegibilidad(
                        "organizacion", org.name
                    ),
                    pais="CO",
                    creada_en=inicio,
                )
            )
        db.commit()
        return {
            "org_id": org.id,
            "org_name": org.name,
            "conjunto_id": conjunto.id,
            "conjunto_name": conjunto.name,
            "codigo": conjunto.code,
            "admin_id": admin.id,
            "admin_user": admin.username,
            "suscripcion_id": suscripcion.id,
            "prueba_id": prueba.id,
            "token": suscripcion.checkout_token,
            "email": correo,
            "inicio": inicio,
            "fin": fin,
        }


def _crear_tenant_pagado(
    *, sufijo: str | None = None, estado: str = "activa", fin: datetime | None = None,
    gracia_hasta: datetime | None = None, con_suscripcion: bool = True,
) -> dict:
    sufijo = sufijo or uuid4().hex[:8]
    with SessionLocal() as db:
        org = Organization(name=f"Org Pagada {sufijo}")
        db.add(org)
        db.flush()
        conjunto = Conjunto(
            organization_id=org.id,
            name=f"Conjunto Pagado {sufijo}",
            code=f"p{sufijo}",
            pais="CO",
            active=True,
        )
        db.add(conjunto)
        db.flush()
        admin = User(
            username=f"adminp_{sufijo}",
            password_hash=hash_password("clave123"),
            nombres="Admin",
            apellidos="Pagado",
            role="admin",
            conjunto_id=conjunto.id,
            email=f"pagado_{sufijo}@example.com",
            active=True,
        )
        db.add(admin)
        db.flush()
        suscripcion_id = None
        if con_suscripcion:
            suscripcion = Suscripcion(
                conjunto_id=conjunto.id,
                admin_id=admin.id,
                estado=estado,
                proveedor="manual",
                precio_cop=50000,
                moneda="COP",
                payer_email=admin.email,
                checkout_token=f"pagado-{sufijo}-" + "y" * 20,
                periodo_fin=fin,
                gracia_hasta=gracia_hasta,
            )
            db.add(suscripcion)
            db.flush()
            suscripcion_id = suscripcion.id
        db.commit()
        return {
            "org_id": org.id,
            "conjunto_id": conjunto.id,
            "admin_id": admin.id,
            "suscripcion_id": suscripcion_id,
        }


def _borrar_elegibilidad(email: str):
    try:
        canonico = pruebas_gratuitas.canonicalizar_email_elegibilidad(email)
    except ContactoInvalido:
        return
    digest = pruebas_gratuitas.hash_email_elegibilidad(canonico)
    with SessionLocal() as db:
        db.query(PruebaElegibilidad).filter(
            PruebaElegibilidad.email_hash == digest
        ).delete(synchronize_session=False)
        db.commit()


def _borrar_solicitud(email: str) -> None:
    try:
        hash_email = pruebas_gratuitas.hash_email_elegibilidad(
            pruebas_gratuitas.canonicalizar_email_elegibilidad(email)
        )
    except ContactoInvalido:
        return
    with SessionLocal() as db:
        db.query(SolicitudPrueba).filter(
            SolicitudPrueba.email_hash == hash_email
        ).delete(synchronize_session=False)
        db.commit()


def _limpiar_org(org_id: int | None) -> None:
    if not org_id:
        return
    with SessionLocal() as db:
        conj_ids = [
            fila[0]
            for fila in db.query(Conjunto.id)
            .filter(Conjunto.organization_id == org_id)
            .all()
        ]
        if not conj_ids:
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
            return
        user_ids = [
            fila[0]
            for fila in db.query(User.id)
            .filter(User.conjunto_id.in_(conj_ids))
            .all()
        ]
        user_ids.extend(
            fila[0]
            for fila in db.query(User.id)
            .filter(User.organization_id == org_id)
            .all()
        )
        sub_ids = [
            fila[0]
            for fila in db.query(Suscripcion.id)
            .filter(Suscripcion.conjunto_id.in_(conj_ids))
            .all()
        ]
        package_ids = [
            fila[0]
            for fila in db.query(Package.id)
            .filter(Package.conjunto_id.in_(conj_ids))
            .all()
        ]
        feedback_ids = [
            fila[0]
            for fila in db.query(Feedback.id)
            .filter(Feedback.conjunto_id.in_(conj_ids))
            .all()
        ]
        if package_ids:
            db.query(NotificationLog).filter(
                NotificationLog.package_id.in_(package_ids)
            ).delete(synchronize_session=False)
        db.query(PackageDocumentCheck).filter(
            PackageDocumentCheck.conjunto_id.in_(conj_ids)
        ).delete(synchronize_session=False)
        db.query(DocumentEvidencePhoto).filter(
            DocumentEvidencePhoto.conjunto_id.in_(conj_ids)
        ).delete(synchronize_session=False)
        db.query(Visit).filter(Visit.conjunto_id.in_(conj_ids)).delete(
            synchronize_session=False
        )
        db.query(Package).filter(Package.conjunto_id.in_(conj_ids)).delete(
            synchronize_session=False
        )
        pool_ids = [
            fila[0]
            for fila in db.query(PoolAccess.id)
            .filter(PoolAccess.conjunto_id.in_(conj_ids))
            .all()
        ]
        if pool_ids:
            db.query(PoolAccess).filter(
                PoolAccess.acompanante_acceso_id.in_(pool_ids)
            ).update({PoolAccess.acompanante_acceso_id: None}, synchronize_session=False)
        db.query(PoolAccess).filter(PoolAccess.conjunto_id.in_(conj_ids)).delete(
            synchronize_session=False
        )
        db.query(EditLog).filter(EditLog.conjunto_id.in_(conj_ids)).delete(
            synchronize_session=False
        )
        db.query(AsistenteConfigConjunto).filter(
            AsistenteConfigConjunto.conjunto_id.in_(conj_ids)
        ).delete(synchronize_session=False)
        db.query(AsistentePrecioConjunto).filter(
            AsistentePrecioConjunto.conjunto_id.in_(conj_ids)
        ).delete(synchronize_session=False)
        if user_ids:
            db.query(AsistenteUsuarioPolitica).filter(
                AsistenteUsuarioPolitica.user_id.in_(user_ids)
            ).delete(synchronize_session=False)
            db.query(AsistenteUsoEvento).filter(
                AsistenteUsoEvento.user_id.in_(user_ids)
            ).delete(synchronize_session=False)
            db.query(AsistenteAuditoria).filter(
                AsistenteAuditoria.actor_id.in_(user_ids)
            ).delete(synchronize_session=False)
            db.query(Invitation).filter(Invitation.user_id.in_(user_ids)).delete(
                synchronize_session=False
            )
        db.query(AsistenteUsoEvento).filter(
            AsistenteUsoEvento.conjunto_id.in_(conj_ids)
        ).delete(synchronize_session=False)
        db.query(AsistenteAuditoria).filter(
            AsistenteAuditoria.conjunto_id.in_(conj_ids)
        ).delete(synchronize_session=False)
        if feedback_ids:
            db.query(FeedbackAttachment).filter(
                FeedbackAttachment.feedback_id.in_(feedback_ids)
            ).delete(synchronize_session=False)
            db.query(Feedback).filter(Feedback.id.in_(feedback_ids)).delete(
                synchronize_session=False
            )
        db.query(PruebaConjuntoExtra).filter(
            PruebaConjuntoExtra.conjunto_id.in_(conj_ids)
        ).delete(synchronize_session=False)
        if sub_ids:
            db.query(SolicitudPagoManual).filter(
                SolicitudPagoManual.suscripcion_id.in_(sub_ids)
            ).delete(synchronize_session=False)
            db.query(PagoSuscripcion).filter(
                PagoSuscripcion.suscripcion_id.in_(sub_ids)
            ).delete(synchronize_session=False)
            db.query(PruebaSuscripcion).filter(
                PruebaSuscripcion.suscripcion_id.in_(sub_ids)
            ).delete(synchronize_session=False)
            db.query(Suscripcion).filter(Suscripcion.id.in_(sub_ids)).delete(
                synchronize_session=False
            )
        if user_ids:
            db.query(User).filter(User.id.in_(user_ids)).delete(
                synchronize_session=False
            )
        db.query(Conjunto).filter(Conjunto.id.in_(conj_ids)).delete(
            synchronize_session=False
        )
        db.query(Organization).filter(Organization.id == org_id).delete(
            synchronize_session=False
        )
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
        db.query(User).filter(
            User.username == username, User.conjunto_id.is_(None)
        ).delete(synchronize_session=False)
        db.commit()


# --- 1. Alta con la prueba apagada ------------------------------------------


def test_alta_sin_prueba_conserva_flujo_actual(client, config_guardada):
    with SessionLocal() as db:
        reg = suscripciones.obtener_config(db, crear=True)
        reg.prueba_habilitada = False
        db.commit()
    sufijo = uuid4().hex[:8]
    datos = _datos_alta(sufijo)
    org_id = None
    try:
        client.cookies.clear()
        r = client.post(
            "/suscribirse",
            data={**datos, "accion": "manual"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert r.headers["location"].startswith("/suscripcion/estado/")
        with SessionLocal() as db:
            org = (
                db.query(Organization)
                .filter(Organization.name == datos["organizacion"])
                .one()
            )
            org_id = org.id
            conjunto = db.query(Conjunto).filter(Conjunto.code == datos["codigo"]).one()
            assert conjunto.active is False
            admin = (
                db.query(User)
                .filter(User.conjunto_id == conjunto.id, User.role == "admin")
                .one()
            )
            assert admin.active is False
            suscripcion = (
                db.query(Suscripcion)
                .filter(Suscripcion.conjunto_id == conjunto.id)
                .one()
            )
            assert suscripcion.estado == "pendiente"
            assert suscripcion.periodo_fin is None
            assert (
                db.query(PruebaSuscripcion)
                .filter(PruebaSuscripcion.suscripcion_id == suscripcion.id)
                .first()
                is None
            )
            assert suscripciones.estado_efectivo(suscripcion) == "pendiente"
    finally:
        _limpiar_org(org_id)


# --- 2. Alta con prueba -----------------------------------------------------


def test_alta_con_prueba_crea_trial_y_extras_pendientes(client, config_guardada, correos_prueba):
    _activar_prueba(prueba_dias=30, prueba_limite_usuarios=25, prueba_dias_aviso=5)
    sufijo = uuid4().hex[:8]
    sufijo_extra = uuid4().hex[:6]
    datos = _datos_alta(sufijo)
    codigo_main = datos["codigo"]
    codigo_extra = f"e{sufijo_extra}"
    codigo_org = f"org-trial-{sufijo}"
    org_id = None
    try:
        client.cookies.clear()
        r = client.post(
            "/suscribirse",
            data={
                **datos,
                "codigo_organizacion": codigo_org,
                "plan": "organizacion",
                "cantidad": "2",
                "conjunto_extra": f"Extra {sufijo}",
                "codigo_extra": codigo_extra,
                "accion": "prueba",
            },
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303, r.text
        assert r.headers["location"] == "/suscribirse/verificar-correo"
        assert not r.cookies.get("vie_session")
        with SessionLocal() as db:
            assert (
                db.query(Organization)
                .filter(Organization.name == datos["organizacion"])
                .first()
                is None
            )
            assert (
                db.query(Conjunto)
                .filter(Conjunto.code == codigo_main)
                .first()
                is None
            )
            solicitud = db.query(SolicitudPrueba).one()
            assert solicitud.email == datos["email"]
            assert solicitud.codigo == codigo_main
            assert solicitud.codigo_organizacion == codigo_org
            assert solicitud.token_cifrado not in (
                None,
                "",
                solicitud.token_hash,
            )
            assert solicitud.password_hash != datos["password"]
            assert solicitud.expira_en > solicitud.creada_en
        assert len(correos_prueba) == 1
        correo = correos_prueba[-1]
        assert correo["destinatario"] == datos["email"]
        assert correo["dias"] == 30
        assert correo["horas"] >= 1
        assert correo["token"]
        confirmacion = _confirmar_correo(client, correo)
        assert confirmacion.status_code == 200, confirmacion.text
        assert i18n.t("suscripcion.verificacion.confirmada_titulo") in confirmacion.text
        assert codigo_org in confirmacion.text
        assert f"/login?conjunto={codigo_org}" in confirmacion.text
        assert i18n.t("datos_personales.aviso_titulo") in confirmacion.text
        assert 'href="/condiciones#datos"' in confirmacion.text
        enviada = client.get("/suscribirse/verificar-correo")
        assert enviada.status_code == 200
        assert i18n.t("datos_personales.aviso_titulo") not in enviada.text
        invalida = client.get("/suscribirse/verificar/token-invalido-qa-361-abcdefghij")
        assert invalida.status_code == 400
        assert i18n.t("datos_personales.aviso_titulo") not in invalida.text
        with SessionLocal() as db:
            org = (
                db.query(Organization)
                .filter(Organization.name == datos["organizacion"])
                .one()
            )
            org_id = org.id
            assert org.code == codigo_org
            main = db.query(Conjunto).filter(Conjunto.code == codigo_main).one()
            extra = db.query(Conjunto).filter(Conjunto.code == codigo_extra).one()
            # Plan Organización en prueba crea 1 org_admin activo y 0 admins locales
            assert (
                db.query(User)
                .filter(User.conjunto_id.in_([main.id, extra.id]), User.role == "admin")
                .count()
                == 0
            )
            org_admin = (
                db.query(User)
                .filter(User.organization_id == org.id, User.role == "org_admin")
                .one()
            )
            assert main.active is True and org_admin.active is True
            assert org_admin.pendiente_activacion_pago is False
            assert extra.active is False
            main_susc = (
                db.query(Suscripcion)
                .filter(Suscripcion.conjunto_id == main.id)
                .one()
            )
            extra_susc = (
                db.query(Suscripcion)
                .filter(Suscripcion.conjunto_id == extra.id)
                .one()
            )
            assert main_susc.admin_id == org_admin.id
            assert extra_susc.admin_id is None
            assert main_susc.estado == "pendiente"
            assert main_susc.periodo_fin is None
            assert main_susc.proveedor == "mercadopago"
            assert extra_susc.estado == "pendiente"
            assert extra_susc.periodo_fin is None
            prueba = (
                db.query(PruebaSuscripcion)
                .filter(PruebaSuscripcion.suscripcion_id == main_susc.id)
                .one()
            )
            assert prueba.fin_en - prueba.inicio_en == timedelta(days=30)
            assert prueba.limite_usuarios == 25
            assert prueba.verificada_en is not None
            assert prueba.verificada_en == prueba.inicio_en
            assert (
                db.query(PruebaSuscripcion)
                .filter(PruebaSuscripcion.suscripcion_id == extra_susc.id)
                .first()
                is None
            )
            token = main_susc.checkout_token
            assert db.query(SolicitudPrueba).count() == 0
            assert suscripciones.estado_efectivo(main_susc) == "prueba"
            assert suscripciones.estado_efectivo(extra_susc) == "pendiente"
            cfg = suscripciones.config_lectura(db)
            resumen = suscripciones.resumen_suscripcion(
                db, main, ahora=prueba.inicio_en, config=cfg
            )
            assert resumen["estado"] == "prueba"
            assert resumen["acceso"] is True
            assert resumen["prueba_activa"] is True
            assert resumen["prueba_vencida"] is False
            assert resumen["prueba_fin"] == prueba.fin_en
            assert resumen["dias_restantes"] == 30
            assert resumen["prueba_por_vencer"] is False
            assert resumen["limite_efectivo"] == 25
            assert resumen["limite_usuarios"] == cfg.limite_usuarios
            assert resumen["puede_pagar"] is True
            resumen_aviso = suscripciones.resumen_suscripcion(
                db,
                main,
                ahora=prueba.fin_en - timedelta(days=4),
                config=cfg,
            )
            assert resumen_aviso["dias_restantes"] == 4
            assert resumen_aviso["prueba_por_vencer"] is True

        # Sin auto-login; el estado público y la API responden para la prueba.
        assert client.get("/suscripcion", follow_redirects=False).status_code == 303
        estado = client.get(f"/suscripcion/estado/{token}")
        assert estado.status_code == 200
        publico = client.get(f"/api/suscripcion/estado/{token}")
        assert publico.status_code == 200
        assert publico.json() == {"estado": "prueba", "acceso": True}

        admin = TestClient(app)
        login(admin, datos["username"], password=datos["password"], conjunto=codigo_org)
        assert admin.get("/admin").status_code == 200
        assert admin.get("/suscripcion").status_code == 200
        assert admin.post(
            "/suscripcion/manual",
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        ).status_code == 303
    finally:
        _limpiar_org(org_id)


# --- 3. Elegibilidad --------------------------------------------------------


def test_canonicalizacion_y_hash_de_elegibilidad():
    assert (
        pruebas_gratuitas.canonicalizar_email_elegibilidad("A.B+promo@Gmail.com")
        == "ab@gmail.com"
    )
    assert (
        pruebas_gratuitas.canonicalizar_email_elegibilidad("a.b@googlemail.com")
        == "ab@gmail.com"
    )
    assert (
        pruebas_gratuitas.canonicalizar_email_elegibilidad("User.Name+tag@Example.com")
        == "user.name@example.com"
    )
    with pytest.raises(ContactoInvalido):
        pruebas_gratuitas.canonicalizar_email_elegibilidad("+alias@example.com")
    with pytest.raises(ContactoInvalido):
        pruebas_gratuitas.canonicalizar_email_elegibilidad("...@gmail.com")

    h1 = pruebas_gratuitas.hash_email_elegibilidad(
        pruebas_gratuitas.canonicalizar_email_elegibilidad("A.B+x@Gmail.com")
    )
    h2 = pruebas_gratuitas.hash_email_elegibilidad(
        pruebas_gratuitas.canonicalizar_email_elegibilidad("ab@Gmail.com")
    )
    assert h1 == h2
    assert len(h1) == 64
    assert h1 != hashlib.sha256(b"ab@gmail.com").hexdigest()


def test_hmac_elegibilidad_usa_clave_dedicada_si_existe(monkeypatch):
    canonico = pruebas_gratuitas.canonicalizar_email_elegibilidad("persona@example.com")
    try:
        sin_dedicada = pruebas_gratuitas.hash_email_elegibilidad(canonico)
        monkeypatch.setenv("VIE_PRUEBA_HMAC_KEY", "clave-qa-1")
        con_dedicada = pruebas_gratuitas.hash_email_elegibilidad(canonico)
        assert con_dedicada == pruebas_gratuitas.hash_email_elegibilidad(canonico)
        assert con_dedicada != sin_dedicada
        monkeypatch.setenv("VIE_PRUEBA_HMAC_KEY", "clave-qa-2")
        assert pruebas_gratuitas.hash_email_elegibilidad(canonico) != con_dedicada
    finally:
        monkeypatch.delenv("VIE_PRUEBA_HMAC_KEY", raising=False)


def test_elegibilidad_bloquea_reuso_y_alta_pagada_sigue_permitida(
    client, config_guardada, correos_prueba
):
    _activar_prueba()
    sufijo = uuid4().hex[:8]
    email_original = f"Persona.Uno{sufijo}+promo@Gmail.com"
    datos = _datos_alta(sufijo, email=email_original)
    org_ids: list[int] = []
    emails_a_limpiar = [email_original]
    try:
        client.cookies.clear()
        r = client.post(
            "/suscribirse",
            data={**datos, "accion": "prueba"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303, r.text
        assert r.headers["location"] == "/suscribirse/verificar-correo"
        with SessionLocal() as db:
            assert (
                db.query(Organization)
                .filter(Organization.name == datos["organizacion"])
                .first()
                is None
            )
            assert (
                db.query(PruebaElegibilidad)
                .filter(PruebaElegibilidad.email_hash == pruebas_gratuitas.hash_email_elegibilidad(
                    pruebas_gratuitas.canonicalizar_email_elegibilidad(email_original)
                ))
                .first()
                is None
            )
        confirmacion = _confirmar_correo(client, correos_prueba[-1])
        assert confirmacion.status_code == 200, confirmacion.text
        canonico = f"personauno{sufijo}@gmail.com"
        assert pruebas_gratuitas.canonicalizar_email_elegibilidad(email_original) == canonico
        hash_esperado = pruebas_gratuitas.hash_email_elegibilidad(canonico)
        with SessionLocal() as db:
            org = (
                db.query(Organization)
                .filter(Organization.name == datos["organizacion"])
                .one()
            )
            org_ids.append(org.id)
            fila = (
                db.query(PruebaElegibilidad)
                .filter(PruebaElegibilidad.email_hash == hash_esperado)
                .one()
            )
            assert fila.pais == "CO"
            assert len(fila.email_hash) == 64
            assert len(fila.username_hash or "") == 64
            assert len(fila.organizacion_hash or "") == 64
            valores = [
                str(getattr(fila, columna))
                for columna in ("email_hash", "username_hash", "organizacion_hash")
            ]
            texto = " ".join(valores).lower()
            assert email_original.lower() not in texto
            assert datos["username"].lower() not in texto
            assert datos["organizacion"].lower() not in texto
            assert fila.purgada_en is None

        # Variantes del mismo correo canónico fallan y no crean tenants.
        variantes = [
            f"Persona.Uno{sufijo}@gmail.com",
            f"persona.uno{sufijo}+otro@gmail.com",
            f"personauno{sufijo}@gmail.com",
        ]
        for indice, variante in enumerate(variantes):
            emails_a_limpiar.append(variante)
            datos_dup = _datos_alta(
                f"{sufijo}{indice}", email=variante
            )
            r = client.post(
                "/suscribirse",
                data={**datos_dup, "accion": "prueba"},
                headers={"Origin": "http://testserver"},
                follow_redirects=False,
            )
            assert r.status_code == 400, r.text
            assert i18n.t("suscripcion.error.prueba_ya_usada") in r.text
            with SessionLocal() as db:
                assert (
                    db.query(Conjunto)
                    .filter(Conjunto.code == datos_dup["codigo"])
                    .first()
                    is None
                )
                assert (
                    db.query(Organization)
                    .filter(Organization.name == datos_dup["organizacion"])
                    .first()
                    is None
                )

        # La reserva directa también choca por el índice único y revierte.
        with SessionLocal() as db:
            with pytest.raises(suscripciones.SuscripcionInvalida) as error:
                pruebas_gratuitas.reservar_elegibilidad(
                    db,
                    email=email_original,
                    username="otro_usuario",
                    organizacion="Otra Organización",
                    pais="CO",
                )
            assert error.value.clave == "suscripcion.error.prueba_ya_usada"

        # Otro correo distinto sí puede iniciar prueba.
        otro_sufijo = uuid4().hex[:8]
        otro_email = f"otro_{otro_sufijo}@example.com"
        emails_a_limpiar.append(otro_email)
        datos_otro = _datos_alta(otro_sufijo, email=otro_email)
        r = client.post(
            "/suscribirse",
            data={**datos_otro, "accion": "prueba"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303, r.text
        assert r.headers["location"] == "/suscribirse/verificar-correo"
        assert (
            _confirmar_correo(client, correos_prueba[-1]).status_code == 200
        )
        with SessionLocal() as db:
            org_otro = (
                db.query(Organization)
                .filter(Organization.name == datos_otro["organizacion"])
                .one()
            )
            org_ids.append(org_otro.id)

        # El formulario de pago conserva el modo pago y crea una suscripción
        # pendiente normal aunque el correo ya tenga prueba.
        pagina_pago = client.get("/suscribirse?pago=1")
        assert 'name="pago" value="1"' in pagina_pago.text
        pago_sufijo = uuid4().hex[:8]
        datos_pago = _datos_alta(pago_sufijo, email=email_original)
        r = client.post(
            "/suscribirse",
            data={**datos_pago, "accion": "manual", "pago": "1"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303, r.text
        with SessionLocal() as db:
            org_pago = (
                db.query(Organization)
                .filter(Organization.name == datos_pago["organizacion"])
                .one()
            )
            org_ids.append(org_pago.id)
            conjunto_pago = (
                db.query(Conjunto)
                .filter(Conjunto.code == datos_pago["codigo"])
                .one()
            )
            assert conjunto_pago.active is False
            susc_pago = (
                db.query(Suscripcion)
                .filter(Suscripcion.conjunto_id == conjunto_pago.id)
                .one()
            )
            assert susc_pago.estado == "pendiente"
            assert susc_pago.periodo_fin is None
            assert (
                db.query(PruebaSuscripcion)
                .filter(PruebaSuscripcion.suscripcion_id == susc_pago.id)
                .first()
                is None
            )
            assert (
                db.query(PruebaElegibilidad)
                .filter(PruebaElegibilidad.email_hash == hash_esperado)
                .count()
                == 1
            )
    finally:
        for org_id in org_ids:
            _limpiar_org(org_id)
        for email in emails_a_limpiar:
            _borrar_elegibilidad(email)


# --- 4. Cupo efectivo -------------------------------------------------------


def test_cupo_efectivo_prueba_y_tras_conversion(client, config_guardada):
    _activar_prueba(limite_usuarios=3)
    sufijo = uuid4().hex[:8]
    datos = _crear_trial(sufijo=sufijo, limite_usuarios=4)
    creados: list[str] = []
    try:
        with SessionLocal() as db:
            assert suscripciones.limite_efectivo_conjunto(db, datos["conjunto_id"]) == 4
        admin = TestClient(app)
        login(admin, datos["admin_user"], conjunto=datos["codigo"])
        for indice in range(3):
            username = f"u_{sufijo}_{indice}"
            creados.append(username)
            r = admin.post(
                "/api/users",
                json={
                    "nombres": "Usuario",
                    "apellidos": f"Número {indice}",
                    "username": username,
                    "role": "guarda",
                    "email": f"{username}@example.com",
                },
            )
            assert r.status_code == 200, r.text
        extra = f"u_{sufijo}_extra"
        r = admin.post(
            "/api/users",
            json={
                "nombres": "Usuario",
                "apellidos": "Extra",
                "username": extra,
                "role": "guarda",
                "email": f"{extra}@example.com",
            },
        )
        assert r.status_code == 400
        assert "4" in r.json()["detail"]

        csv_texto = (
            "nombres,apellidos,usuario,clave,rol,torre,apartamento,celular,email\n"
            f"Usuario,CSV,u_{sufijo}_csv,clave123,guarda,,,3001234567,u_{sufijo}_csv@example.com\n"
        )
        r = admin.post(
            "/api/users/csv",
            files={"file": ("usuarios.csv", csv_texto.encode("utf-8"), "text/csv")},
        )
        assert r.status_code == 400
        assert "4" in r.json()["detail"]

        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            suscripciones.activar_manual(
                db,
                suscripcion,
                actor="prueba",
                referencia=f"conv-{sufijo}",
                monto=50000,
            )
            conjunto = db.get(Conjunto, datos["conjunto_id"])
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            assert suscripciones.estado_efectivo(suscripcion) == "activa"
            assert suscripciones.limite_efectivo_conjunto(db, conjunto) == 3
            resumen = suscripciones.resumen_suscripcion(db, conjunto)
            assert resumen["limite_efectivo"] == 3
            assert resumen["limite_usuarios"] == 3

        r = admin.post(
            "/api/users",
            json={
                "nombres": "Usuario",
                "apellidos": "Post",
                "username": f"u_{sufijo}_post",
                "role": "guarda",
                "email": f"post_{sufijo}@example.com",
            },
        )
        assert r.status_code == 400
        assert "3" in r.json()["detail"]
    finally:
        _limpiar_org(datos["org_id"])


# --- 5. Exportaciones -------------------------------------------------------


def test_exportaciones_bloqueadas_en_prueba_y_habilitadas_tras_convertir(client, config_guardada):
    sufijo = uuid4().hex[:8]
    datos = _crear_trial(sufijo=sufijo)
    try:
        admin = TestClient(app)
        login(admin, datos["admin_user"], conjunto=datos["codigo"])
        esperado = i18n.t("suscripcion.error.exportacion_prueba")
        r = admin.get("/admin/exportar?ingresos=1", follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/admin/historial?error=exportacion_prueba"
        r = admin.get("/admin/historial?error=exportacion_prueba")
        assert r.status_code == 200
        assert esperado in r.text
        assert 'action="/admin/exportar"' not in r.text

        r = admin.get("/api/admin/asistente/exportar")
        assert r.status_code == 403
        assert r.headers["content-type"].startswith("application/json")
        assert r.json()["detail"] == esperado

        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            suscripciones.activar_manual(
                db,
                suscripcion,
                actor="prueba",
                referencia=f"exp-{sufijo}",
                monto=50000,
            )
        r = admin.get("/admin/exportar?ingresos=1")
        assert r.status_code == 200
        assert "spreadsheet" in r.headers["content-type"]
    finally:
        _limpiar_org(datos["org_id"])


# --- 6. Conversión y pagos --------------------------------------------------


def test_conversion_mp_y_manual_conserva_dias_y_es_idempotente(config_guardada):
    base = datetime(2026, 12, 22, 12, 0, 0)
    datos_mp = _crear_trial(
        inicio=base - timedelta(days=1),
        fin=base + timedelta(days=10),
    )
    datos_manual = _crear_trial(inicio=utcnow(), fin=utcnow() + timedelta(days=10))
    datos_vencida = _crear_trial(
        inicio=base - timedelta(days=40), fin=base - timedelta(days=2)
    )
    try:
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos_mp["suscripcion_id"])
            fin_prueba = datos_mp["fin"]
            assert suscripciones.registrar_pago_aprobado(
                db,
                suscripcion,
                referencia=f"mp:{uuid4().hex}",
                monto=50000,
                moneda="COP",
                pagado_en=base,
            )
            db.refresh(suscripcion)
            prueba = (
                db.query(PruebaSuscripcion)
                .filter(PruebaSuscripcion.suscripcion_id == suscripcion.id)
                .one()
            )
            assert suscripcion.estado == "activa"
            assert suscripcion.periodo_inicio == fin_prueba
            assert suscripcion.periodo_fin == suscripciones.sumar_mes(fin_prueba)
            assert suscripcion.gracia_hasta is None
            assert suscripcion.ultimo_error is None
            assert prueba.convertida_en == base
            assert suscripciones.estado_efectivo(suscripcion, base) == "activa"
            periodo_fin_guardado = suscripcion.periodo_fin
            referencia_mp = (
                db.query(PagoSuscripcion)
                .filter(PagoSuscripcion.suscripcion_id == suscripcion.id)
                .one()
                .referencia
            )
            assert suscripciones.registrar_pago_aprobado(
                db,
                suscripcion,
                referencia=referencia_mp,
                monto=50000,
                moneda="COP",
                pagado_en=base + timedelta(days=1),
            ) is False
            db.refresh(suscripcion)
            assert suscripcion.periodo_fin == periodo_fin_guardado
            assert (
                db.query(PagoSuscripcion)
                .filter(PagoSuscripcion.suscripcion_id == suscripcion.id)
                .count()
                == 1
            )

        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos_manual["suscripcion_id"])
            fin_prueba = datos_manual["fin"]
            pago = suscripciones.activar_manual(
                db,
                suscripcion,
                actor="prueba",
                referencia="manual-trial",
                monto=50000,
            )
            db.refresh(suscripcion)
            prueba = (
                db.query(PruebaSuscripcion)
                .filter(PruebaSuscripcion.suscripcion_id == suscripcion.id)
                .one()
            )
            assert pago.periodo_inicio == fin_prueba
            assert suscripcion.periodo_inicio == fin_prueba
            assert suscripcion.periodo_fin == suscripciones.sumar_mes(fin_prueba)
            assert prueba.convertida_en is not None
            repetido = suscripciones.activar_manual(
                db,
                suscripcion,
                actor="prueba",
                referencia="manual-trial",
                monto=50000,
            )
            assert repetido.id == pago.id
            assert (
                db.query(PagoSuscripcion)
                .filter(PagoSuscripcion.suscripcion_id == suscripcion.id)
                .count()
                == 1
            )

        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos_vencida["suscripcion_id"])
            assert suscripciones.registrar_pago_aprobado(
                db,
                suscripcion,
                referencia=f"mp-tarde:{uuid4().hex}",
                monto=50000,
                moneda="COP",
                pagado_en=base,
            )
            db.refresh(suscripcion)
            assert suscripcion.periodo_inicio == base
            assert suscripcion.periodo_fin == suscripciones.sumar_mes(base)
            prueba = (
                db.query(PruebaSuscripcion)
                .filter(PruebaSuscripcion.suscripcion_id == suscripcion.id)
                .one()
            )
            assert prueba.convertida_en == base
    finally:
        for datos in (datos_mp, datos_manual, datos_vencida):
            _limpiar_org(datos["org_id"])


def test_pago_rechazado_durante_prueba_no_abre_gracia(config_guardada):
    datos = _crear_trial()
    try:
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            prueba = (
                db.query(PruebaSuscripcion)
                .filter(PruebaSuscripcion.suscripcion_id == suscripcion.id)
                .one()
            )
            fin_original = prueba.fin_en
            assert suscripciones.registrar_pago_rechazado(
                db, suscripcion, suscripciones.ERROR_PAGO_RECHAZADO
            )
            db.refresh(suscripcion)
            db.refresh(prueba)
            assert suscripcion.gracia_hasta is None
            assert prueba.fin_en == fin_original
            assert prueba.convertida_en is None
            assert suscripciones.estado_efectivo(suscripcion) == "prueba"
    finally:
        _limpiar_org(datos["org_id"])


def test_pago_posterior_a_purga_no_reactiva_cuenta(config_guardada):
    datos = _crear_trial()
    try:
        with SessionLocal() as db:
            prueba = db.get(PruebaSuscripcion, datos["prueba_id"])
            prueba.purgada_en = utcnow()
            db.commit()
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            assert suscripciones.registrar_pago_aprobado(
                db,
                suscripcion,
                referencia=f"mp-purgada:{uuid4().hex}",
                monto=50000,
                moneda="COP",
            ) is False
            assert suscripcion.estado == "pendiente"
            assert suscripcion.ultimo_error == "prueba_purgada"
            assert (
                db.query(PagoSuscripcion)
                .filter(PagoSuscripcion.suscripcion_id == suscripcion.id)
                .count()
                == 0
            )
            with pytest.raises(suscripciones.SuscripcionInvalida):
                suscripciones.activar_manual(
                    db,
                    suscripcion,
                    actor="prueba",
                    referencia="manual-purgada",
                    monto=50000,
                )
            assert (
                db.query(PagoSuscripcion)
                .filter(PagoSuscripcion.suscripcion_id == suscripcion.id)
                .count()
                == 0
            )
    finally:
        _limpiar_org(datos["org_id"])


def test_cancelar_durante_prueba_no_es_pago_recurrente(monkeypatch):
    datos = _crear_trial()
    try:
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            suscripcion.preapproval_id = f"pre-{uuid4().hex[:8]}"
            db.commit()
            monkeypatch.setattr(
                mercadopago,
                "cancelar_preapproval",
                lambda _id: pytest.fail("no debe cancelar una prueba como pago recurrente"),
            )
            with pytest.raises(suscripciones.SuscripcionInvalida) as error:
                suscripciones.cancelar_en_mercado_pago(db, suscripcion)
            assert error.value.clave == "suscripcion.error.sin_pago_automatico"
            db.refresh(suscripcion)
            assert suscripcion.estado == "pendiente"
            assert suscripciones.estado_efectivo(suscripcion) == "prueba"
    finally:
        _limpiar_org(datos["org_id"])


# --- 7. Expiración ----------------------------------------------------------


def test_expiracion_exacta_en_fin_en_y_gestion_de_pago(client, config_guardada):
    _activar_prueba(prueba_dias_aviso=5, limite_usuarios=1000)
    t0 = datetime(2026, 12, 22, 12, 0, 0)
    fin = t0 + timedelta(days=30)
    datos = _crear_trial(inicio=t0, fin=fin, limite_usuarios=25)
    datos_http = None
    try:
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            prueba = db.get(PruebaSuscripcion, datos["prueba_id"])
            conjunto = db.get(Conjunto, datos["conjunto_id"])
            justo_antes = fin - timedelta(microseconds=1)
            assert suscripciones.estado_efectivo(suscripcion, justo_antes) == "prueba"
            assert suscripciones.estado_efectivo(suscripcion, fin) == "prueba_vencida"
            assert suscripciones.acceso_permitido(conjunto, justo_antes) is True
            assert suscripciones.acceso_permitido(conjunto, fin) is False
            cfg = suscripciones.config_lectura(db)
            resumen_antes = suscripciones.resumen_suscripcion(
                db, conjunto, ahora=justo_antes, config=cfg
            )
            assert resumen_antes["prueba_activa"] is True
            assert resumen_antes["dias_restantes"] == 1
            assert resumen_antes["prueba_por_vencer"] is True
            assert resumen_antes["limite_efectivo"] == 25
            assert resumen_antes["puede_pagar"] is True
            resumen_fin = suscripciones.resumen_suscripcion(
                db, conjunto, ahora=fin, config=cfg
            )
            assert resumen_fin["prueba_activa"] is False
            assert resumen_fin["prueba_vencida"] is True
            assert resumen_fin["acceso"] is False
            assert resumen_fin["dias_restantes"] == 0
            assert resumen_fin["prueba_por_vencer"] is False
            assert resumen_fin["limite_efectivo"] == 25
            assert resumen_fin["puede_pagar"] is True
            assert prueba.fin_en == fin

        # HTTP con una prueba ya vencida: admin entra a gestionar pago, operación bloqueada.
        datos_http = _crear_trial(
            inicio=utcnow() - timedelta(days=31),
            fin=utcnow() - timedelta(seconds=1),
        )
        admin = TestClient(app)
        login(admin, datos_http["admin_user"], conjunto=datos_http["codigo"])
        r = admin.get("/admin", follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/suscripcion"
        assert admin.get("/suscripcion").status_code == 200
        r = admin.post(
            "/suscripcion/manual",
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert "/suscripcion?manual=1" in r.headers["location"]
        assert admin.post(
            "/api/users",
            json={
                "nombres": "Bloqueado",
                "apellidos": "Prueba",
                "username": f"blk_{uuid4().hex[:6]}",
                "role": "guarda",
                "email": "blk@example.com",
            },
        ).status_code == 402
        publico = client.get(f"/api/suscripcion/estado/{datos_http['token']}")
        assert publico.status_code == 200
        assert publico.json() == {"estado": "prueba_vencida", "acceso": False}
    finally:
        _limpiar_org(datos["org_id"])
        if datos_http:
            _limpiar_org(datos_http["org_id"])


# --- 8. Purga ---------------------------------------------------------------


def _poblar_conjunto_prueba(db, datos: dict, ahora: datetime, extra_file_dir: Path) -> dict:
    cid = datos["conjunto_id"]
    admin_id = datos["admin_id"]
    residente = User(
        username=f"res_{uuid4().hex[:8]}",
        password_hash="hash",
        nombres="Residente",
        apellidos="Prueba",
        role="residente",
        conjunto_id=cid,
        tower="1",
        apartment="101",
    )
    guarda = User(
        username=f"gua_{uuid4().hex[:8]}",
        password_hash="hash",
        nombres="Guarda",
        apellidos="Prueba",
        role="guarda",
        conjunto_id=cid,
    )
    db.add_all([residente, guarda])
    db.flush()
    visita = Visit(
        conjunto_id=cid,
        uuid=str(uuid4()),
        visitor_name="Visitante Prueba",
        subject="prueba",
        visitor_role="visitante",
        resident_id=residente.id,
        tower="1",
        apartment="101",
        status="finalizada",
        expires_at=ahora + timedelta(hours=1),
    )
    paquete = Package(
        conjunto_id=cid,
        uuid=str(uuid4()),
        resident_id=residente.id,
        description="Paquete prueba",
        status="confirmado",
        tower="1",
        apartment="101",
        delivered_by=guarda.id,
    )
    db.add_all([visita, paquete])
    db.flush()
    foto = DocumentEvidencePhoto(
        conjunto_id=cid,
        entity_type="visita",
        entity_uuid=visita.uuid,
        image=b"jpeg",
        expires_at=ahora + timedelta(days=365),
        created_by_id=guarda.id,
    )
    cotejo = PackageDocumentCheck(
        conjunto_id=cid,
        package_id=paquete.id,
        package_uuid=paquete.uuid,
        verifier_id=residente.id,
        formato="pdf417",
        coincide=True,
    )
    notificacion = NotificationLog(
        package_id=paquete.id,
        canal="email",
        destinatario="destino@example.com",
        estado="enviado",
        clave_unica=f"notif-{uuid4().hex[:12]}",
    )
    adulto = PoolAccess(
        persona_tipo="adulto",
        conjunto_id=cid,
        resident_id=residente.id,
        entry_guard_id=guarda.id,
    )
    db.add_all([foto, cotejo, notificacion, adulto])
    db.flush()
    nino = PoolAccess(
        persona_tipo="nino",
        conjunto_id=cid,
        resident_id=residente.id,
        acompanante_acceso_id=adulto.id,
        entry_guard_id=guarda.id,
    )
    edicion = EditLog(
        conjunto_id=cid,
        entity_type="visita",
        entity_uuid=visita.uuid,
        editor_id=guarda.id,
        cambios="asunto: a → b",
    )
    feedback = Feedback(
        uuid=str(uuid4()),
        conjunto_id=cid,
        user_id=residente.id,
        username=residente.username,
        role="residente",
        kind="otro",
        title="título",
        description="descripción",
    )
    db.add_all([nino, edicion, feedback])
    db.flush()
    clave_archivo = f"archivo-{uuid4().hex}.txt"
    extra_file_dir.mkdir(parents=True, exist_ok=True)
    (extra_file_dir / clave_archivo).write_text("adjunto", encoding="utf-8")
    adjunto = FeedbackAttachment(
        uuid=str(uuid4()),
        feedback_id=feedback.id,
        filename="archivo.txt",
        mime="text/plain",
        size=1,
        storage_key=clave_archivo,
    )
    config_asistente = AsistenteConfigConjunto(conjunto_id=cid)
    precio_asistente = AsistentePrecioConjunto(
        conjunto_id=cid,
        modelo="modelo-prueba",
        entrada_usd_millon=1,
        salida_usd_millon=2,
    )
    politica = AsistenteUsuarioPolitica(
        username=residente.username,
        user_id=residente.id,
        allowance_diaria=5,
    )
    invitacion = Invitation(
        user_id=residente.id,
        token_hash=f"inv-{uuid4().hex}",
        expires_at=ahora + timedelta(days=1),
    )
    uso = AsistenteUsoEvento(
        fecha_utc="2026-12-22",
        username=residente.username,
        user_id=residente.id,
        conjunto_id=cid,
        rol="residente",
    )
    auditoria = AsistenteAuditoria(
        actor=datos["admin_user"],
        accion="cambio_config",
        entidad="conjunto",
        conjunto_id=cid,
    )
    db.add_all(
        [
            adjunto,
            config_asistente,
            precio_asistente,
            politica,
            invitacion,
            uso,
            auditoria,
        ]
    )
    db.flush()
    return {
        "user_ids": [admin_id, residente.id, guarda.id],
        "visita_id": visita.id,
        "paquete_id": paquete.id,
        "foto_id": foto.id,
        "cotejo_id": cotejo.id,
        "notificacion_id": notificacion.id,
        "pool_ids": [adulto.id, nino.id],
        "edicion_id": edicion.id,
        "feedback_id": feedback.id,
        "adjunto_id": adjunto.id,
        "archivo": extra_file_dir / clave_archivo,
        "config_asistente_id": config_asistente.id,
        "politica_id": politica.id,
        "invitacion_id": invitacion.id,
        "uso_id": uso.id,
        "auditoria_id": auditoria.id,
    }


def test_purga_completa_conserva_elegibilidad_y_no_toca_otras_cuentas(
    monkeypatch, tmp_path
):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    feedback_dir = tmp_path / "feedback"
    monkeypatch.setenv("VIE_FEEDBACK_DIR", str(feedback_dir))
    datos = _crear_trial(
        inicio=ahora - timedelta(days=31),
        fin=ahora - timedelta(days=1),
        crear_elegibilidad=True,
    )
    emails_limpiar = [datos["email"]]
    preservados = []
    try:
        with SessionLocal() as db:
            # Extras del plan Organización: pendientes, inactivos, sin prueba.
            extra = Conjunto(
                organization_id=datos["org_id"],
                name=f"Extra {uuid4().hex[:6]}",
                code=f"x{uuid4().hex[:6]}",
                pais="CO",
                active=False,
            )
            db.add(extra)
            db.flush()
            extra_admin = User(
                username=f"admin_extra_{uuid4().hex[:6]}",
                password_hash="hash",
                nombres="Extra",
                apellidos="Admin",
                role="admin",
                conjunto_id=extra.id,
                active=False,
            )
            db.add(extra_admin)
            db.flush()
            extra_susc = Suscripcion(
                conjunto_id=extra.id,
                admin_id=extra_admin.id,
                estado="pendiente",
                proveedor="mercadopago",
                precio_cop=50000,
                moneda="COP",
                checkout_token=f"token-extra-{uuid4().hex}",
                periodo_fin=None,
            )
            db.add(extra_susc)
            db.flush()
            db.add(
                PruebaConjuntoExtra(
                    prueba_id=datos["prueba_id"], conjunto_id=extra.id
                )
            )
            db.add(
                SolicitudPagoManual(
                    suscripcion_id=extra_susc.id, estado="pendiente", nota="extra"
                )
            )
            db.commit()
            datos["extra_conjunto_id"] = extra.id
            datos["extra_suscripcion_id"] = extra_susc.id
            datos["extra_admin_id"] = extra_admin.id

            ids = _poblar_conjunto_prueba(db, datos, ahora, feedback_dir)
            datos["ids"] = ids
            logo_org = MarcaLogo(
                organization_id=datos["org_id"],
                sha256="a" * 64,
                mime="image/png",
                ancho=16,
                alto=16,
                tamano=3,
                imagen=b"png",
                creado_por_id=datos["admin_id"],
            )
            auditoria_org = AuditoriaMarcaOrganizacion(
                organization_id=datos["org_id"],
                actor_id=datos["admin_id"],
                actor_username=datos["admin_user"],
                accion="tema",
                tema_nuevo="azul",
                detalle="tema: 'vie' → 'azul'",
            )
            db.add_all([logo_org, auditoria_org])
            db.flush()
            datos["auditoria_org_id"] = auditoria_org.id
            db.commit()

        # Candidato de retención de 6 meses: pagado vencido reciente no debe
        # ser candidato de la purga de pruebas.
        pagado_vencido = _crear_tenant_pagado(
            estado="activa",
            fin=ahora - timedelta(days=10),
            gracia_hasta=None,
        )
        preservados.append(pagado_vencido)
        pagado_vigente = _crear_tenant_pagado(
            estado="activa", fin=ahora + timedelta(days=20)
        )
        preservados.append(pagado_vigente)
        gracia = _crear_tenant_pagado(
            estado="activa",
            fin=ahora - timedelta(days=2),
            gracia_hasta=ahora + timedelta(days=2),
        )
        preservados.append(gracia)
        exento = _crear_tenant_pagado(con_suscripcion=False)
        preservados.append(exento)
        cancelada = _crear_tenant_pagado(
            estado="cancelada", fin=ahora + timedelta(days=1)
        )
        preservados.append(cancelada)

        with SessionLocal() as db:
            ids_prueba = {s.id for s in suscripciones_candidatas(db, meses=6, ahora=ahora)}
            assert datos["suscripcion_id"] not in ids_prueba
            assert pagado_vencido["suscripcion_id"] not in ids_prueba
            purgar_conjuntos_vencidos(db, meses=6, ahora=ahora)
            assert db.get(Conjunto, datos["conjunto_id"]) is not None
            assert db.get(Conjunto, datos["extra_conjunto_id"]) is not None

        # La purga de prueba no llama a Mercado Pago si no hay preapproval.
        monkeypatch.setattr(
            mercadopago,
            "cancelar_preapproval",
            lambda _id: pytest.fail("no debe llamar a Mercado Pago sin preapproval"),
        )
        with SessionLocal() as db:
            resumen = pruebas_gratuitas.purgar_pruebas_vencidas(db, ahora=ahora)
            assert resumen["pruebas"] == 1
            assert resumen["conjuntos"] == 2
            assert resumen["organizaciones"] == 1
            assert resumen["suscripciones"] == 2
            assert resumen["usuarios"] >= 3
            assert resumen["visitas"] >= 1
            assert resumen["paquetes"] >= 1
            assert resumen["fotos_documento"] >= 1
            assert resumen["cotejos_paquete"] >= 1
            assert resumen["notificaciones"] >= 1
            assert resumen["piscina"] >= 2
            assert resumen["ediciones"] >= 1
            assert resumen["config_asistente_conjunto"] >= 1
            assert resumen["precios_asistente_conjunto"] >= 1
            assert resumen["politicas_asistente"] >= 1
            assert resumen["eventos_asistente"] >= 1
            assert resumen["auditoria_asistente"] >= 1
            assert resumen["invitaciones"] >= 1
            assert resumen["solicitudes_pago_manual"] >= 1
            assert resumen["feedback"] >= 1
            assert resumen["adjuntos_feedback"] >= 1
            assert resumen["archivos_adjuntos_eliminados"] >= 1
            assert resumen["archivos_adjuntos_error"] == 0
            assert resumen["elegibilidades_actualizadas"] == 1
            assert resumen["errores"] == 0

            # Todo el alta de prueba desapareció.
            assert db.get(Organization, datos["org_id"]) is None
            assert (
                db.query(MarcaLogo)
                .filter(MarcaLogo.organization_id == datos["org_id"])
                .count()
                == 0
            )
            auditoria_org = db.get(
                AuditoriaMarcaOrganizacion, datos["auditoria_org_id"]
            )
            assert auditoria_org is not None
            assert auditoria_org.organization_id is None
            assert auditoria_org.actor_id is None
            assert auditoria_org.actor_username == ""
            assert db.get(Conjunto, datos["conjunto_id"]) is None
            assert db.get(Conjunto, datos["extra_conjunto_id"]) is None
            assert db.get(Suscripcion, datos["suscripcion_id"]) is None
            assert db.get(Suscripcion, datos["extra_suscripcion_id"]) is None
            assert db.get(PruebaSuscripcion, datos["prueba_id"]) is None
            for uid in datos["ids"]["user_ids"]:
                assert db.get(User, uid) is None
            assert db.get(User, datos["extra_admin_id"]) is None
            assert db.get(Visit, datos["ids"]["visita_id"]) is None
            assert db.get(Package, datos["ids"]["paquete_id"]) is None
            assert db.get(DocumentEvidencePhoto, datos["ids"]["foto_id"]) is None
            assert db.get(PackageDocumentCheck, datos["ids"]["cotejo_id"]) is None
            assert db.get(NotificationLog, datos["ids"]["notificacion_id"]) is None
            for pid in datos["ids"]["pool_ids"]:
                assert db.get(PoolAccess, pid) is None
            assert db.get(EditLog, datos["ids"]["edicion_id"]) is None
            assert db.get(AsistenteConfigConjunto, datos["ids"]["config_asistente_id"]) is None
            assert (
                db.query(AsistentePrecioConjunto)
                .filter(AsistentePrecioConjunto.conjunto_id == datos["conjunto_id"])
                .first()
                is None
            )
            assert db.get(AsistenteUsuarioPolitica, datos["ids"]["politica_id"]) is None
            assert db.get(Invitation, datos["ids"]["invitacion_id"]) is None
            assert db.get(AsistenteUsoEvento, datos["ids"]["uso_id"]) is None
            assert db.get(AsistenteAuditoria, datos["ids"]["auditoria_id"]) is None
            assert db.get(Feedback, datos["ids"]["feedback_id"]) is None
            assert db.get(FeedbackAttachment, datos["ids"]["adjunto_id"]) is None
            assert not datos["ids"]["archivo"].exists()

            # La elegibilidad se conserva solo con hashes y purgada_en.
            canonico = pruebas_gratuitas.canonicalizar_email_elegibilidad(datos["email"])
            hash_email = pruebas_gratuitas.hash_email_elegibilidad(canonico)
            elegibilidad = (
                db.query(PruebaElegibilidad)
                .filter(PruebaElegibilidad.email_hash == hash_email)
                .one()
            )
            assert elegibilidad.purgada_en == ahora
            assert elegibilidad.email_hash == hash_email
            assert len(elegibilidad.username_hash or "") == 64
            assert len(elegibilidad.organizacion_hash or "") == 64
            texto = " ".join(
                str(valor)
                for valor in (
                    elegibilidad.email_hash,
                    elegibilidad.username_hash,
                    elegibilidad.organizacion_hash,
                )
            ).lower()
            assert datos["email"].lower() not in texto

            # Otras suscripciones intactas.
            for item in preservados:
                assert db.get(Organization, item["org_id"]) is not None
                assert db.get(Conjunto, item["conjunto_id"]) is not None
                assert db.get(User, item["admin_id"]) is not None
                if item["suscripcion_id"]:
                    assert db.get(Suscripcion, item["suscripcion_id"]) is not None

            segundo = pruebas_gratuitas.purgar_pruebas_vencidas(db, ahora=ahora)
            assert all(valor == 0 for valor in segundo.values())

            # Los nombres y códigos quedan liberados.
            nueva = Organization(name=datos["org_name"])
            db.add(nueva)
            db.flush()
            nuevo_conjunto = Conjunto(
                organization_id=nueva.id,
                name=datos["conjunto_name"],
                code=datos["codigo"],
                pais="CO",
            )
            db.add(nuevo_conjunto)
            db.commit()
            nueva_id = nueva.id
        _limpiar_org(nueva_id)
    finally:
        _limpiar_org(datos["org_id"])
        for item in preservados:
            _limpiar_org(item["org_id"])
        for email in emails_limpiar:
            _borrar_elegibilidad(email)


def test_purga_conserva_organizacion_compartida_con_pagado(config_guardada, tmp_path):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    datos = _crear_trial(
        inicio=ahora - timedelta(days=31),
        fin=ahora - timedelta(days=1),
        crear_elegibilidad=True,
    )
    emails = [datos["email"]]
    extra_id = None
    try:
        with SessionLocal() as db:
            conjunto_pagado = Conjunto(
                organization_id=datos["org_id"],
                name="Conjunto Pagado Compartido",
                code=f"cg{uuid4().hex[:6]}",
                pais="CO",
                active=True,
            )
            db.add(conjunto_pagado)
            db.flush()
            admin_pagado = User(
                username=f"admincomp_{uuid4().hex[:6]}",
                password_hash=hash_password("clave123"),
                nombres="Pagado",
                apellidos="Compartido",
                role="admin",
                conjunto_id=conjunto_pagado.id,
                active=True,
            )
            db.add(admin_pagado)
            db.flush()
            susc_pagada = Suscripcion(
                conjunto_id=conjunto_pagado.id,
                admin_id=admin_pagado.id,
                estado="activa",
                proveedor="manual",
                precio_cop=50000,
                moneda="COP",
                checkout_token=f"token-cg-{uuid4().hex}",
                periodo_inicio=ahora - timedelta(days=10),
                periodo_fin=ahora + timedelta(days=20),
            )
            db.add(susc_pagada)
            db.flush()
            db.add(
                PagoSuscripcion(
                    suscripcion_id=susc_pagada.id,
                    proveedor="manual",
                    referencia=f"ref-cg-{uuid4().hex}",
                    monto_cop=50000,
                )
            )
            db.commit()
            extra_id = conjunto_pagado.id
            admin_pagado_id = admin_pagado.id
            susc_pagada_id = susc_pagada.id

        with SessionLocal() as db:
            resumen = pruebas_gratuitas.purgar_pruebas_vencidas(db, ahora=ahora)
            assert resumen["pruebas"] == 1
            assert resumen["conjuntos"] == 1
            assert resumen["organizaciones"] == 0
            assert db.get(Organization, datos["org_id"]) is not None
            assert db.get(Conjunto, datos["conjunto_id"]) is None
            assert db.get(Conjunto, extra_id) is not None
            assert db.get(User, admin_pagado_id) is not None
            assert db.get(Suscripcion, susc_pagada_id) is not None
            assert (
                db.query(PagoSuscripcion)
                .filter(PagoSuscripcion.suscripcion_id == susc_pagada_id)
                .count()
                == 1
            )
    finally:
        _limpiar_org(datos["org_id"])
        for email in emails:
            _borrar_elegibilidad(email)


def test_purga_con_preapproval_falla_se_pospone_y_reintenta(
    monkeypatch, config_guardada
):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    datos = _crear_trial(
        inicio=ahora - timedelta(days=31),
        fin=ahora - timedelta(days=1),
        crear_elegibilidad=True,
    )
    llamadas: list[str] = []
    try:
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            suscripcion.preapproval_id = "pre-prueba-1"
            db.commit()

        def _falla(_id):
            llamadas.append(_id)
            raise mercadopago.MercadoPagoError("fallo", status=500)

        monkeypatch.setattr(mercadopago, "cancelar_preapproval", _falla)
        with SessionLocal() as db:
            resumen = pruebas_gratuitas.purgar_pruebas_vencidas(db, ahora=ahora)
            assert resumen["pruebas_pospuestas"] == 1
            assert resumen["pruebas"] == 0
            assert db.get(Conjunto, datos["conjunto_id"]) is not None
            assert db.get(User, datos["admin_id"]) is not None
            prueba = db.get(PruebaSuscripcion, datos["prueba_id"])
            assert prueba.purgada_en is None

        def _ok(_id):
            llamadas.append(_id)
            return {"status": "cancelled"}

        monkeypatch.setattr(mercadopago, "cancelar_preapproval", _ok)
        with SessionLocal() as db:
            resumen = pruebas_gratuitas.purgar_pruebas_vencidas(db, ahora=ahora)
            assert resumen["pruebas"] == 1
            assert db.get(Conjunto, datos["conjunto_id"]) is None
        assert llamadas == ["pre-prueba-1", "pre-prueba-1"]
    finally:
        _limpiar_org(datos["org_id"])
        _borrar_elegibilidad(datos["email"])


def test_purga_404_de_preapproval_se_trata_como_cancelado(monkeypatch, config_guardada):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    datos = _crear_trial(
        inicio=ahora - timedelta(days=31),
        fin=ahora - timedelta(days=1),
    )
    try:
        with SessionLocal() as db:
            suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
            suscripcion.preapproval_id = "pre-404"
            db.commit()
        monkeypatch.setattr(
            mercadopago,
            "cancelar_preapproval",
            lambda _id: (_ for _ in ()).throw(
                mercadopago.MercadoPagoError("no encontrado", status=404)
            ),
        )
        with SessionLocal() as db:
            resumen = pruebas_gratuitas.purgar_pruebas_vencidas(db, ahora=ahora)
            assert resumen["pruebas"] == 1
            assert db.get(Conjunto, datos["conjunto_id"]) is None
    finally:
        _limpiar_org(datos["org_id"])


def test_purga_aisla_fallo_por_savepoint_y_barrido_seguro(monkeypatch, config_guardada):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    primero = _crear_trial(
        inicio=ahora - timedelta(days=31), fin=ahora - timedelta(days=1)
    )
    segundo = _crear_trial(
        inicio=ahora - timedelta(days=31), fin=ahora - timedelta(days=1)
    )
    original = pruebas_gratuitas._purgar_datos_de_conjuntos
    llamadas = {"n": 0}

    def _falla_primera(db, conjunto_ids, user_ids, suscripcion_ids):
        llamadas["n"] += 1
        if llamadas["n"] == 1:
            raise RuntimeError("fallo simulado")
        return original(db, conjunto_ids, user_ids, suscripcion_ids)

    try:
        monkeypatch.setattr(
            pruebas_gratuitas, "_purgar_datos_de_conjuntos", _falla_primera
        )
        with SessionLocal() as db:
            resumen = pruebas_gratuitas.purgar_pruebas_vencidas(db, ahora=ahora)
            assert resumen["errores"] == 1
            assert resumen["pruebas"] == 1
            assert db.get(Conjunto, primero["conjunto_id"]) is not None
            assert db.get(Conjunto, segundo["conjunto_id"]) is None
        monkeypatch.setattr(
            pruebas_gratuitas, "_purgar_datos_de_conjuntos", original
        )
        with SessionLocal() as db:
            resumen = pruebas_gratuitas.purgar_pruebas_vencidas(db, ahora=ahora)
            assert resumen["pruebas"] == 1
            assert db.get(Conjunto, primero["conjunto_id"]) is None

        # El wrapper del arranque no deja escapar un error transitorio.
        monkeypatch.setattr(
            pruebas_gratuitas,
            "purgar_pruebas_vencidas",
            lambda *_a, **_k: (_ for _ in ()).throw(
                SQLAlchemyError("base temporal")
            ),
        )
        with SessionLocal() as db:
            main_mod._purgar_pruebas_vencidas_seguro(db)
    finally:
        _limpiar_org(primero["org_id"])
        _limpiar_org(segundo["org_id"])


def test_retencion_de_seis_meses_no_toca_pruebas_vencidas(config_guardada):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    # Prueba muy antigua: si la retención mirara solo fechas, sería candidata.
    datos = _crear_trial(
        inicio=ahora - timedelta(days=220),
        fin=ahora - timedelta(days=190),
        crear_elegibilidad=True,
    )
    try:
        with SessionLocal() as db:
            candidatas = suscripciones_candidatas(db, meses=6, ahora=ahora)
            assert datos["suscripcion_id"] not in {s.id for s in candidatas}
            purgar_conjuntos_vencidos(db, meses=6, ahora=ahora)
            assert db.get(Conjunto, datos["conjunto_id"]) is not None
            assert db.get(User, datos["admin_id"]) is not None
    finally:
        _limpiar_org(datos["org_id"])
        _borrar_elegibilidad(datos["email"])


# --- 9. Migración y configuración desde entorno -----------------------------


def test_migracion_ensure_schema_idempotente_y_columnas():
    main_mod._ensure_schema()
    main_mod._ensure_schema()
    insp = inspect(engine)
    tablas = set(insp.get_table_names())
    assert "suscripciones_prueba" in tablas
    assert "prueba_elegibilidad" in tablas
    columnas_cfg = {
        columna["name"]: columna for columna in insp.get_columns("suscripcion_config")
    }
    for nombre in (
        "prueba_habilitada",
        "prueba_dias",
        "prueba_limite_usuarios",
        "prueba_dias_aviso",
    ):
        assert nombre in columnas_cfg
    default_habilitada = str(columnas_cfg["prueba_habilitada"]["default"] or "").strip("'\"").lower()
    assert default_habilitada in ("0", "false")
    assert str(columnas_cfg["prueba_dias"]["default"]).strip("'\"") == "30"
    assert str(columnas_cfg["prueba_limite_usuarios"]["default"]).strip("'\"") == "25"
    assert str(columnas_cfg["prueba_dias_aviso"]["default"]).strip("'\"") == "5"

    columnas_prueba = {
        columna["name"] for columna in insp.get_columns("suscripciones_prueba")
    }
    assert {
        "id",
        "suscripcion_id",
        "inicio_en",
        "fin_en",
        "limite_usuarios",
        "verificada_en",
        "convertida_en",
        "purgada_en",
        "created_at",
    } <= columnas_prueba
    columnas_elegibilidad = {
        columna["name"] for columna in insp.get_columns("prueba_elegibilidad")
    }
    assert {
        "id",
        "email_hash",
        "username_hash",
        "organizacion_hash",
        "pais",
        "creada_en",
        "purgada_en",
    } <= columnas_elegibilidad
    columnas_solicitud = {
        columna["name"] for columna in insp.get_columns("solicitudes_prueba")
    }
    assert "codigo_organizacion" in columnas_solicitud
    columnas_users = {
        columna["name"] for columna in insp.get_columns("users")
    }
    assert "pendiente_activacion_pago" in columnas_users


def test_config_prueba_desde_entorno_y_validacion(monkeypatch):
    monkeypatch.setenv("VIE_PRUEBA_HABILITADA", "1")
    monkeypatch.setenv("VIE_PRUEBA_DIAS", "45")
    monkeypatch.setenv("VIE_PRUEBA_LIMITE_USUARIOS", "30")
    monkeypatch.setenv("VIE_PRUEBA_DIAS_AVISO", "7")
    motor = create_engine("sqlite://")
    Base.metadata.create_all(motor)
    Sesion = sessionmaker(bind=motor)
    with Sesion() as db:
        reg = suscripciones.obtener_config(db, crear=True)
        assert reg.prueba_habilitada is True
        assert reg.prueba_dias == 45
        assert reg.prueba_limite_usuarios == 30
        assert reg.prueba_dias_aviso == 7

        base = {
            "precio_cop": 50000,
            "limite_usuarios": 10000,
            "max_conjuntos_organizacion": 10,
            "dias_gracia": 5,
            "email_soporte": "soporte@vie-app.co",
            "actor": "prueba",
        }
        for cambio, clave in (
            ({"prueba_dias": 0}, "suscripcion.error.prueba_dias_invalido"),
            ({"prueba_dias": 91}, "suscripcion.error.prueba_dias_invalido"),
            ({"prueba_limite_usuarios": 0}, "suscripcion.error.prueba_limite_invalido"),
            ({"prueba_dias_aviso": 0}, "suscripcion.error.prueba_dias_aviso_invalido"),
            ({"prueba_dias_aviso": 91}, "suscripcion.error.prueba_dias_aviso_invalido"),
            (
                {"prueba_dias": 10, "prueba_dias_aviso": 11},
                "suscripcion.error.prueba_dias_aviso_invalido",
            ),
        ):
            with pytest.raises(suscripciones.SuscripcionInvalida) as error:
                suscripciones.actualizar_config(db, **base, **cambio)
            assert error.value.clave == clave
        actualizada = suscripciones.actualizar_config(
            db,
            **base,
            prueba_habilitada=False,
            prueba_dias=20,
            prueba_limite_usuarios=12,
            prueba_dias_aviso=3,
        )
        assert actualizada.prueba_habilitada is False
        assert actualizada.prueba_dias == 20
        assert actualizada.prueba_limite_usuarios == 12
        assert actualizada.prueba_dias_aviso == 3

    monkeypatch.setenv("VIE_PRUEBA_HABILITADA", "no-es-booleano")
    monkeypatch.setenv("VIE_PRUEBA_DIAS", "999")
    monkeypatch.setenv("VIE_PRUEBA_LIMITE_USUARIOS", "0")
    monkeypatch.setenv("VIE_PRUEBA_DIAS_AVISO", "999")
    motor2 = create_engine("sqlite://")
    Base.metadata.create_all(motor2)
    Sesion2 = sessionmaker(bind=motor2)
    with Sesion2() as db:
        cfg = suscripciones.config_lectura(db)
        assert cfg.prueba_habilitada is False
        assert cfg.prueba_dias == 30
        assert cfg.prueba_limite_usuarios == 25
        assert cfg.prueba_dias_aviso == 5


# --- 10. API de configuración -----------------------------------------------


def test_api_config_prueba_actualiza_y_valida(client, config_guardada):
    sufijo = uuid4().hex[:6]
    super_user, super_pass = _crear_superadmin(sufijo)
    try:
        with SessionLocal() as db:
            reg = suscripciones.obtener_config(db, crear=True)
            base = {
                "precio_cop": reg.precio_cop,
                "limite_usuarios": reg.limite_usuarios,
                "max_conjuntos_organizacion": reg.max_conjuntos_organizacion,
                "dias_gracia": reg.dias_gracia,
                "email_soporte": reg.email_soporte,
            }
        plataforma = TestClient(app)
        login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)
        r = plataforma.patch(
            "/api/plataforma/suscripciones/config",
            json={
                **base,
                "prueba_habilitada": True,
                "prueba_dias": 45,
                "prueba_limite_usuarios": 30,
                "prueba_dias_aviso": 7,
            },
        )
        assert r.status_code == 200, r.text
        config = r.json()["config"]
        assert config["prueba_habilitada"] is True
        assert config["prueba_dias"] == 45
        assert config["prueba_limite_usuarios"] == 30
        assert config["prueba_dias_aviso"] == 7
        with SessionLocal() as db:
            reg = suscripciones.obtener_config(db, crear=True)
            assert reg.prueba_habilitada is True
            assert reg.prueba_dias == 45

        for extra, clave in (
            ({"prueba_dias": 0}, "suscripcion.error.prueba_dias_invalido"),
            ({"prueba_dias": 91}, "suscripcion.error.prueba_dias_invalido"),
            ({"prueba_limite_usuarios": 0}, "suscripcion.error.prueba_limite_invalido"),
            ({"prueba_dias_aviso": 0}, "suscripcion.error.prueba_dias_aviso_invalido"),
            ({"prueba_dias": 10, "prueba_dias_aviso": 11}, "suscripcion.error.prueba_dias_aviso_invalido"),
        ):
            r = plataforma.patch(
                "/api/plataforma/suscripciones/config", json={**base, **extra}
            )
            assert r.status_code == 400, r.text
            assert i18n.t(clave) in r.json()["detail"]
        # Llamadas antiguas sin campos nuevos conservan los valores guardados.
        r = plataforma.patch(
            "/api/plataforma/suscripciones/config", json=base
        )
        assert r.status_code == 200, r.text
        assert r.json()["config"]["prueba_dias"] == 45
        assert r.json()["config"]["prueba_habilitada"] is True
    finally:
        _borrar_superadmin(super_user)


# --- 11. Límite por IP en /suscribirse --------------------------------------


def test_limite_ip_de_prueba_responde_429_html(client, config_guardada, monkeypatch):
    _activar_prueba()
    sufijo = uuid4().hex[:8]
    datos = _datos_alta(sufijo)
    try:
        # Origen inválido en formulario HTML → página HTML, no JSON.
        client.cookies.clear()
        r = client.post(
            "/suscribirse",
            data={**datos, "accion": "prueba"},
            follow_redirects=False,
        )
        assert r.status_code == 403
        assert r.headers["content-type"].startswith("text/html")
        assert datos["organizacion"] in r.text

        monkeypatch.setattr(limitador, "HABILITADO", True)
        limitador.reiniciar()
        monkeypatch.setattr(
            prueba_correo,
            "enviar_verificacion",
            lambda *a, **k: (_ for _ in ()).throw(
                prueba_correo.CorreoNoDisponible("fallo_qa")
            ),
        )
        for indice in range(5):
            datos_intento = _datos_alta(f"{sufijo}{indice}")
            r = client.post(
                "/suscribirse",
                data={**datos_intento, "accion": "prueba"},
                headers={"Origin": "http://testserver"},
                follow_redirects=False,
            )
            assert r.status_code == 503, (indice, r.text)
            assert r.headers["content-type"].startswith("text/html")
            assert i18n.t("suscripcion.error.verificacion_correo") in r.text

        datos_limite = _datos_alta(f"{sufijo}lim")
        r = client.post(
            "/suscribirse",
            data={**datos_limite, "accion": "prueba"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 429
        assert r.headers["content-type"].startswith("text/html")
        assert "application/json" not in r.headers["content-type"]
        assert "Demasiados intentos." in r.text
        assert "minutos" in r.text
        assert datos_limite["organizacion"] in r.text
    finally:
        limitador.reiniciar()


def test_purga_cancela_preapprovals_de_extras_y_pospone_si_no_cancelan(
    monkeypatch, config_guardada
):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    datos = _crear_trial(
        inicio=ahora - timedelta(days=31), fin=ahora - timedelta(days=1)
    )
    try:
        with SessionLocal() as db:
            principal = db.get(Suscripcion, datos["suscripcion_id"])
            principal.preapproval_id = "pre-main-extra"
            extra = Conjunto(
                organization_id=datos["org_id"],
                name=f"Extra {uuid4().hex[:6]}",
                code=f"x{uuid4().hex[:6]}",
                pais="CO",
                active=False,
            )
            db.add(extra)
            db.flush()
            admin_extra = User(
                username=f"admin_extra_{uuid4().hex[:6]}",
                password_hash="hash",
                nombres="Extra",
                apellidos="Admin",
                role="admin",
                conjunto_id=extra.id,
                active=False,
            )
            db.add(admin_extra)
            db.flush()
            extra_susc = Suscripcion(
                conjunto_id=extra.id,
                admin_id=admin_extra.id,
                estado="pendiente",
                proveedor="mercadopago",
                precio_cop=50000,
                moneda="COP",
                checkout_token=f"token-extra-{uuid4().hex}" + "z" * 10,
                preapproval_id="pre-extra-extra",
            )
            db.add(extra_susc)
            db.flush()
            db.add(
                PruebaConjuntoExtra(
                    prueba_id=datos["prueba_id"], conjunto_id=extra.id
                )
            )
            db.commit()
            extra_id = extra.id

        llamadas: list[str] = []

        def _pendiente(_id):
            llamadas.append(_id)
            return {"status": "pending"}

        monkeypatch.setattr(mercadopago, "cancelar_preapproval", _pendiente)
        with SessionLocal() as db:
            resumen = pruebas_gratuitas.purgar_pruebas_vencidas(db, ahora=ahora)
            assert resumen["pruebas_pospuestas"] == 1
            assert resumen["pruebas"] == 0
            assert db.get(PruebaSuscripcion, datos["prueba_id"]) is not None
        assert set(llamadas) == {"pre-main-extra", "pre-extra-extra"}

        llamadas.clear()
        monkeypatch.setattr(
            mercadopago,
            "cancelar_preapproval",
            lambda _id: llamadas.append(_id) or {"status": "cancelled"},
        )
        with SessionLocal() as db:
            resumen = pruebas_gratuitas.purgar_pruebas_vencidas(db, ahora=ahora)
            assert resumen["pruebas"] == 1
            assert db.get(Conjunto, extra_id) is None
            assert db.get(Organization, datos["org_id"]) is None
        assert set(llamadas) == {"pre-main-extra", "pre-extra-extra"}
    finally:
        _limpiar_org(datos["org_id"])


def test_purga_no_toca_conjunto_pendiente_posterior_de_la_organizacion(
    config_guardada,
):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    datos = _crear_trial(
        inicio=ahora - timedelta(days=31), fin=ahora - timedelta(days=1)
    )
    try:
        with SessionLocal() as db:
            posterior = Conjunto(
                organization_id=datos["org_id"],
                name=f"Posterior {uuid4().hex[:6]}",
                code=f"p{uuid4().hex[:6]}",
                pais="CO",
                active=False,
            )
            db.add(posterior)
            db.flush()
            admin_post = User(
                username=f"admin_post_{uuid4().hex[:6]}",
                password_hash="hash",
                nombres="Posterior",
                apellidos="Admin",
                role="admin",
                conjunto_id=posterior.id,
                active=False,
            )
            db.add(admin_post)
            db.flush()
            db.add(
                Suscripcion(
                    conjunto_id=posterior.id,
                    admin_id=admin_post.id,
                    estado="pendiente",
                    proveedor="manual",
                    precio_cop=50000,
                    moneda="COP",
                    checkout_token=f"token-post-{uuid4().hex}" + "w" * 10,
                )
            )
            db.commit()
            posterior_id = posterior.id
        with SessionLocal() as db:
            resumen = pruebas_gratuitas.purgar_pruebas_vencidas(db, ahora=ahora)
            assert resumen["pruebas"] == 1
            assert db.get(Conjunto, datos["conjunto_id"]) is None
            assert db.get(Conjunto, posterior_id) is not None
            assert db.get(Organization, datos["org_id"]) is not None
    finally:
        _limpiar_org(datos["org_id"])


def test_exportacion_asistente_bloqueada_en_prueba_vencida(config_guardada):
    datos = _crear_trial(
        inicio=utcnow() - timedelta(days=31),
        fin=utcnow() - timedelta(hours=1),
    )
    try:
        admin = TestClient(app)
        login(admin, datos["admin_user"], conjunto=datos["codigo"])
        esperado = i18n.t("suscripcion.error.exportacion_prueba")
        r = admin.get("/api/admin/asistente/exportar")
        assert r.status_code == 403
        assert r.headers["content-type"].startswith("application/json")
        assert r.json()["detail"] == esperado
        r = admin.get("/admin/exportar?ingresos=1", follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/suscripcion"
    finally:
        _limpiar_org(datos["org_id"])


def test_tarjeta_prueba_usa_duracion_del_snapshot(config_guardada):
    ahora = utcnow()
    datos = _crear_trial(
        inicio=ahora - timedelta(days=5), fin=ahora + timedelta(days=5)
    )
    try:
        admin = TestClient(app)
        login(admin, datos["admin_user"], conjunto=datos["codigo"])
        r = admin.get("/suscripcion")
        assert r.status_code == 200
        assert i18n.t("suscripcion.prueba_titulo", dias=10) in r.text
        assert i18n.t("suscripcion.prueba_titulo", dias=30) not in r.text
    finally:
        _limpiar_org(datos["org_id"])


# --- 12. Verificación de correo de la prueba ---------------------------------


def test_verificacion_smtp_falla_no_deja_solicitud_ni_tenant(
    client, config_guardada, monkeypatch
):
    _activar_prueba()
    sufijo = uuid4().hex[:8]
    datos = _datos_alta(sufijo)
    try:
        monkeypatch.setattr(
            prueba_correo,
            "enviar_verificacion",
            lambda *a, **k: (_ for _ in ()).throw(
                prueba_correo.CorreoNoDisponible("qa_sin_smtp")
            ),
        )
        r = client.post(
            "/suscribirse",
            data={**datos, "accion": "prueba"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 503, r.text
        assert i18n.t("suscripcion.error.verificacion_correo") in r.text
        with SessionLocal() as db:
            assert db.query(SolicitudPrueba).count() == 0
            assert (
                db.query(Organization)
                .filter(Organization.name == datos["organizacion"])
                .first()
                is None
            )
            assert (
                db.query(Conjunto)
                .filter(Conjunto.code == datos["codigo"])
                .first()
                is None
            )
            hash_qa = pruebas_gratuitas.hash_email_elegibilidad(
                pruebas_gratuitas.canonicalizar_email_elegibilidad(datos["email"])
            )
            assert (
                db.query(PruebaElegibilidad)
                .filter(PruebaElegibilidad.email_hash == hash_qa)
                .first()
                is None
            )
    finally:
        _borrar_solicitud(datos["email"])


def test_enlace_verificacion_expirado_y_un_solo_uso(
    client, config_guardada, correos_prueba
):
    _activar_prueba()
    sufijo = uuid4().hex[:8]
    datos = _datos_alta(sufijo)
    org_id = None
    try:
        r = client.post(
            "/suscribirse",
            data={**datos, "accion": "prueba"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        primero = correos_prueba[-1]
        with SessionLocal() as db:
            solicitud = db.query(SolicitudPrueba).one()
            solicitud.expira_en = utcnow() - timedelta(seconds=1)
            db.commit()
        expirada = _confirmar_correo(client, primero)
        assert expirada.status_code == 410
        assert i18n.t("suscripcion.verificacion.expirada_titulo") in expirada.text
        with SessionLocal() as db:
            assert db.query(SolicitudPrueba).count() == 0
            assert (
                db.query(Organization)
                .filter(Organization.name == datos["organizacion"])
                .first()
                is None
            )

        r = client.post(
            "/suscribirse",
            data={**datos, "accion": "prueba"},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        segundo = correos_prueba[-1]
        assert segundo["token"] != primero["token"]
        confirmada = _confirmar_correo(client, segundo)
        assert confirmada.status_code == 200, confirmada.text
        with SessionLocal() as db:
            org_id = (
                db.query(Organization)
                .filter(Organization.name == datos["organizacion"])
                .one()
                .id
            )
        reusado = _confirmar_correo(client, segundo)
        assert reusado.status_code == 400
        assert i18n.t("suscripcion.verificacion.invalida_titulo") in reusado.text
        with SessionLocal() as db:
            assert (
                db.query(Organization)
                .filter(Organization.name == datos["organizacion"])
                .count()
                == 1
            )
    finally:
        _limpiar_org(org_id)
        _borrar_solicitud(datos["email"])


def test_solicitud_pendiente_reutiliza_enlace(
    client, config_guardada, correos_prueba
):
    _activar_prueba()
    sufijo = uuid4().hex[:8]
    datos = _datos_alta(sufijo)
    org_id = None
    try:
        for _ in range(2):
            r = client.post(
                "/suscribirse",
                data={**datos, "accion": "prueba"},
                headers={"Origin": "http://testserver"},
                follow_redirects=False,
            )
            assert r.status_code == 303
        assert len(correos_prueba) == 2
        assert correos_prueba[0]["token"] == correos_prueba[1]["token"]
        with SessionLocal() as db:
            assert db.query(SolicitudPrueba).count() == 1
        confirmada = _confirmar_correo(client, correos_prueba[-1])
        assert confirmada.status_code == 200
        with SessionLocal() as db:
            org_id = (
                db.query(Organization)
                .filter(Organization.name == datos["organizacion"])
                .one()
                .id
            )
    finally:
        _limpiar_org(org_id)
        _borrar_solicitud(datos["email"])


def test_prueba_correo_genera_enlace_con_url_publica():
    class _FakeEmail:
        configurado = True
        habilitado_global = True

        def __init__(self):
            self.mensajes: list[tuple[str, str, str]] = []

        async def enviar(self, destinatario, asunto, texto):
            self.mensajes.append((destinatario, asunto, texto))

    with SessionLocal() as db:
        reg = prueba_correo.integraciones.obtener(db, crear=True)
        anterior = reg.public_url
        reg.public_url = "https://vie.example"
        db.commit()
        fake = _FakeEmail()
        try:
            _ENVIAR_VERIFICACION_REAL(
                db,
                None,
                destinatario="persona@example.com",
                organizacion="Org QA",
                conjunto="Conjunto QA",
                dias=30,
                horas=24,
                token="token-qa-12345678901234567890",
                idioma="es",
                email_soporte="soporte@example.com",
                adaptadores={"email": fake},
            )
            assert len(fake.mensajes) == 1
            destinatario, asunto, texto = fake.mensajes[0]
            assert destinatario == "persona@example.com"
            assert "30" in asunto
            assert "https://vie.example/suscribirse/verificar/token-qa-12345678901234567890" in texto
            assert "Org QA" in texto
            assert "Conjunto QA" in texto
        finally:
            reg.public_url = anterior
            db.commit()


def test_recordatorios_prueba_por_hito(monkeypatch, config_guardada):
    _activar_prueba(prueba_dias=30, prueba_limite_usuarios=25, prueba_dias_aviso=5)
    ahora = utcnow()
    datos = _crear_trial(
        inicio=ahora - timedelta(days=26),
        fin=ahora + timedelta(days=4),
        email=f"aviso_{uuid4().hex[:8]}@example.com",
    )
    try:
        enviados: list[dict] = []

        def _fake(db, **kwargs):
            enviados.append(kwargs)

        monkeypatch.setattr(prueba_correo, "enviar_recordatorio", _fake)
        with SessionLocal() as db:
            resumen = pruebas_gratuitas.enviar_recordatorios_prueba(db, ahora=ahora)
            assert resumen["recordatorio_aviso"] == 1
            assert resumen["recordatorio_final"] == 0
            assert (
                db.get(
                    PruebaSuscripcion, datos["prueba_id"]
                ).recordatorio_aviso_enviado_en
                == ahora
            )
            repetido = pruebas_gratuitas.enviar_recordatorios_prueba(
                db, ahora=ahora + timedelta(minutes=5)
            )
            assert repetido["recordatorio_aviso"] == 0
        assert enviados[-1]["final"] is False
        assert enviados[-1]["conjunto"] == datos["conjunto_name"]
        with SessionLocal() as db:
            final = pruebas_gratuitas.enviar_recordatorios_prueba(
                db, ahora=ahora + timedelta(days=3, hours=2)
            )
            assert final["recordatorio_final"] == 1
        assert enviados[-1]["final"] is True
        assert enviados[-1]["dias"] == 1
    finally:
        _limpiar_org(datos["org_id"])
