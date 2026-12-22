"""Pruebas de la retención automática de suscripciones vencidas."""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from app.database import SessionLocal
from app.models import (
    AsistenteAuditoria,
    AsistenteConfigConjunto,
    AsistentePrecioConjunto,
    AsistenteUsoEvento,
    AsistenteUsuarioPolitica,
    Conjunto,
    DocumentEvidencePhoto,
    EditLog,
    Feedback,
    FeedbackAttachment,
    Invitation,
    NotificationLog,
    Organization,
    Package,
    PackageDocumentCheck,
    PagoSuscripcion,
    PoolAccess,
    SolicitudPagoManual,
    Suscripcion,
    User,
    Visit,
)
from app.retencion_suscripciones import (
    MESES_RETENCION_DEFECTO,
    _meses_retencion,
    purgar_conjuntos_vencidos,
    restar_meses,
    suscripciones_candidatas,
)


def _crear_tenant(
    db,
    *,
    estado: str = "activa",
    periodo_fin: datetime | None = None,
    gracia_hasta: datetime | None = None,
    con_suscripcion: bool = True,
) -> dict:
    sufijo = uuid4().hex[:12]
    org = Organization(name=f"Org Ret {sufijo}")
    db.add(org)
    db.flush()
    conjunto = Conjunto(
        name=f"Conj Ret {sufijo}",
        code=f"r{sufijo}",
        organization_id=org.id,
    )
    db.add(conjunto)
    db.flush()
    cid = conjunto.id

    admin = User(
        username=f"admin_{sufijo}",
        password_hash="hash",
        nombres="Admin",
        apellidos="Retención",
        role="admin",
        conjunto_id=cid,
    )
    guarda = User(
        username=f"guarda_{sufijo}",
        password_hash="hash",
        nombres="Guarda",
        apellidos="Retención",
        role="guarda",
        conjunto_id=cid,
    )
    residente = User(
        username=f"residente_{sufijo}",
        password_hash="hash",
        nombres="Residente",
        apellidos="Retención",
        role="residente",
        conjunto_id=cid,
        tower="1",
        apartment="101",
    )
    db.add_all([admin, guarda, residente])
    db.flush()
    ids = {
        "organization_id": org.id,
        "conjunto_id": cid,
        "admin_id": admin.id,
        "guarda_id": guarda.id,
        "residente_id": residente.id,
        "user_ids": [admin.id, guarda.id, residente.id],
        "suscripcion_id": None,
        "pago_id": None,
        "solicitud_id": None,
    }

    if con_suscripcion:
        suscripcion = Suscripcion(
            conjunto_id=cid,
            admin_id=admin.id,
            estado=estado,
            proveedor="manual",
            precio_cop=50000,
            checkout_token=f"tok-{sufijo}",
            periodo_fin=periodo_fin,
            gracia_hasta=gracia_hasta,
        )
        db.add(suscripcion)
        db.flush()
        pago = PagoSuscripcion(
            suscripcion_id=suscripcion.id,
            proveedor="manual",
            referencia=f"ref-{sufijo}",
            monto_cop=50000,
        )
        solicitud = SolicitudPagoManual(
            suscripcion_id=suscripcion.id,
            estado="atendida",
        )
        db.add_all([pago, solicitud])
        db.flush()
        ids["suscripcion_id"] = suscripcion.id
        ids["pago_id"] = pago.id
        ids["solicitud_id"] = solicitud.id

    ahora = datetime(2026, 12, 22, 12, 0, 0)
    visita = Visit(
        conjunto_id=cid,
        uuid=str(uuid4()),
        visitor_name="Visitante Retención",
        subject="prueba retención",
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
        description="Paquete retención",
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
        clave_unica=f"notif-{sufijo}",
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
        cambios="asunto: 'a' → 'b'",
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
    adjunto = FeedbackAttachment(
        uuid=str(uuid4()),
        feedback_id=feedback.id,
        filename="archivo.txt",
        mime="text/plain",
        size=1,
        storage_key=f"key-{sufijo}",
    )
    config_asistente = AsistenteConfigConjunto(conjunto_id=cid)
    precio_asistente = AsistentePrecioConjunto(
        conjunto_id=cid,
        modelo="modelo-retencion",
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
        token_hash=f"inv-{sufijo}",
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
        actor=admin.username,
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

    ids.update(
        {
            "visita_id": visita.id,
            "visita_uuid": visita.uuid,
            "paquete_id": paquete.id,
            "paquete_uuid": paquete.uuid,
            "foto_id": foto.id,
            "cotejo_id": cotejo.id,
            "notificacion_id": notificacion.id,
            "pool_ids": [adulto.id, nino.id],
            "edicion_id": edicion.id,
            "feedback_id": feedback.id,
            "adjunto_id": adjunto.id,
            "config_asistente_id": config_asistente.id,
            "politica_id": politica.id,
            "invitacion_id": invitacion.id,
            "uso_id": uso.id,
            "auditoria_id": auditoria.id,
        }
    )
    return ids


def _limpiar_tenant(db, cid: int, organization_id: int) -> None:
    user_ids = [fila[0] for fila in db.query(User.id).filter(User.conjunto_id == cid).all()]
    paquete_ids = [
        fila[0] for fila in db.query(Package.id).filter(Package.conjunto_id == cid).all()
    ]
    suscripcion_ids = [
        fila[0]
        for fila in db.query(Suscripcion.id).filter(Suscripcion.conjunto_id == cid).all()
    ]
    feedback_ids = [
        fila[0] for fila in db.query(Feedback.id).filter(Feedback.conjunto_id == cid).all()
    ]
    if paquete_ids:
        db.query(NotificationLog).filter(NotificationLog.package_id.in_(paquete_ids)).delete(
            synchronize_session=False
        )
    db.query(DocumentEvidencePhoto).filter(DocumentEvidencePhoto.conjunto_id == cid).delete(
        synchronize_session=False
    )
    db.query(PackageDocumentCheck).filter(PackageDocumentCheck.conjunto_id == cid).delete(
        synchronize_session=False
    )
    db.query(Visit).filter(Visit.conjunto_id == cid).delete(synchronize_session=False)
    db.query(Package).filter(Package.conjunto_id == cid).delete(synchronize_session=False)
    db.query(PoolAccess).filter(PoolAccess.conjunto_id == cid).update(
        {PoolAccess.acompanante_acceso_id: None}, synchronize_session=False
    )
    db.query(PoolAccess).filter(PoolAccess.conjunto_id == cid).delete(synchronize_session=False)
    db.query(EditLog).filter(EditLog.conjunto_id == cid).delete(synchronize_session=False)
    db.query(AsistenteConfigConjunto).filter(
        AsistenteConfigConjunto.conjunto_id == cid
    ).delete(synchronize_session=False)
    db.query(AsistentePrecioConjunto).filter(
        AsistentePrecioConjunto.conjunto_id == cid
    ).delete(synchronize_session=False)
    db.query(AsistenteUsoEvento).filter(AsistenteUsoEvento.conjunto_id == cid).delete(
        synchronize_session=False
    )
    db.query(AsistenteAuditoria).filter(AsistenteAuditoria.conjunto_id == cid).delete(
        synchronize_session=False
    )
    if user_ids:
        db.query(AsistenteUsuarioPolitica).filter(
            AsistenteUsuarioPolitica.user_id.in_(user_ids)
        ).delete(synchronize_session=False)
        db.query(Invitation).filter(Invitation.user_id.in_(user_ids)).delete(
            synchronize_session=False
        )
        db.query(Feedback).filter(Feedback.user_id.in_(user_ids)).update(
            {Feedback.user_id: None}, synchronize_session=False
        )
        db.query(Suscripcion).filter(Suscripcion.admin_id.in_(user_ids)).update(
            {Suscripcion.admin_id: None}, synchronize_session=False
        )
        db.query(DocumentEvidencePhoto).filter(
            DocumentEvidencePhoto.created_by_id.in_(user_ids)
        ).update({DocumentEvidencePhoto.created_by_id: None}, synchronize_session=False)
        db.query(PackageDocumentCheck).filter(
            PackageDocumentCheck.verifier_id.in_(user_ids)
        ).update({PackageDocumentCheck.verifier_id: None}, synchronize_session=False)
    if suscripcion_ids:
        db.query(PagoSuscripcion).filter(
            PagoSuscripcion.suscripcion_id.in_(suscripcion_ids)
        ).delete(synchronize_session=False)
        db.query(SolicitudPagoManual).filter(
            SolicitudPagoManual.suscripcion_id.in_(suscripcion_ids)
        ).delete(synchronize_session=False)
        db.query(Suscripcion).filter(Suscripcion.id.in_(suscripcion_ids)).delete(
            synchronize_session=False
        )
    if feedback_ids:
        db.query(FeedbackAttachment).filter(
            FeedbackAttachment.feedback_id.in_(feedback_ids)
        ).delete(synchronize_session=False)
        db.query(Feedback).filter(Feedback.id.in_(feedback_ids)).delete(
            synchronize_session=False
        )
    if user_ids:
        db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
    db.query(Conjunto).filter(Conjunto.id == cid).delete(synchronize_session=False)
    if not db.query(Conjunto).filter(Conjunto.organization_id == organization_id).first():
        db.query(Organization).filter(Organization.id == organization_id).delete(
            synchronize_session=False
        )


@pytest.fixture
def tenant_factory():
    creados: list[tuple[int, int]] = []

    def crear(**kwargs) -> dict:
        with SessionLocal() as db:
            datos = _crear_tenant(db, **kwargs)
            db.commit()
        creados.append((datos["conjunto_id"], datos["organization_id"]))
        return datos

    yield crear

    with SessionLocal() as db:
        for cid, organization_id in reversed(creados):
            _limpiar_tenant(db, cid, organization_id)
        db.commit()


def _assert_purgado(db, datos: dict) -> None:
    cid = datos["conjunto_id"]
    assert db.get(DocumentEvidencePhoto, datos["foto_id"]) is None
    assert db.get(PackageDocumentCheck, datos["cotejo_id"]) is None
    assert db.get(NotificationLog, datos["notificacion_id"]) is None
    assert db.get(Visit, datos["visita_id"]) is None
    assert db.get(Package, datos["paquete_id"]) is None
    assert db.get(PoolAccess, datos["pool_ids"][0]) is None
    assert db.get(PoolAccess, datos["pool_ids"][1]) is None
    assert db.get(EditLog, datos["edicion_id"]) is None
    assert db.get(AsistenteConfigConjunto, datos["config_asistente_id"]) is None
    assert (
        db.query(AsistentePrecioConjunto)
        .filter(AsistentePrecioConjunto.conjunto_id == cid)
        .first()
        is None
    )
    assert db.get(AsistenteUsuarioPolitica, datos["politica_id"]) is None
    assert db.get(Invitation, datos["invitacion_id"]) is None
    for uid in datos["user_ids"]:
        assert db.get(User, uid) is None

    assert db.get(Organization, datos["organization_id"]) is not None
    assert db.get(Conjunto, cid) is not None
    if datos["suscripcion_id"] is not None:
        suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
        assert suscripcion is not None
        assert suscripcion.admin_id is None
        assert db.get(PagoSuscripcion, datos["pago_id"]) is not None
        assert db.get(SolicitudPagoManual, datos["solicitud_id"]) is not None
    feedback = db.get(Feedback, datos["feedback_id"])
    assert feedback is not None
    assert feedback.user_id is None
    assert db.get(FeedbackAttachment, datos["adjunto_id"]) is not None
    assert db.get(AsistenteUsoEvento, datos["uso_id"]) is not None
    assert db.get(AsistenteAuditoria, datos["auditoria_id"]) is not None


def _assert_intacto(db, datos: dict) -> None:
    cid = datos["conjunto_id"]
    assert db.get(DocumentEvidencePhoto, datos["foto_id"]) is not None
    assert db.get(PackageDocumentCheck, datos["cotejo_id"]) is not None
    assert db.get(NotificationLog, datos["notificacion_id"]) is not None
    assert db.get(Visit, datos["visita_id"]) is not None
    assert db.get(Package, datos["paquete_id"]) is not None
    assert db.get(PoolAccess, datos["pool_ids"][0]) is not None
    assert db.get(PoolAccess, datos["pool_ids"][1]) is not None
    assert db.get(EditLog, datos["edicion_id"]) is not None
    assert db.get(AsistenteConfigConjunto, datos["config_asistente_id"]) is not None
    assert (
        db.query(AsistentePrecioConjunto)
        .filter(AsistentePrecioConjunto.conjunto_id == cid)
        .first()
        is not None
    )
    assert db.get(AsistenteUsuarioPolitica, datos["politica_id"]) is not None
    assert db.get(Invitation, datos["invitacion_id"]) is not None
    for uid in datos["user_ids"]:
        assert db.get(User, uid) is not None
    if datos["suscripcion_id"] is not None:
        suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
        assert suscripcion is not None
        assert suscripcion.admin_id == datos["admin_id"]
        assert db.get(PagoSuscripcion, datos["pago_id"]) is not None
        assert db.get(SolicitudPagoManual, datos["solicitud_id"]) is not None
    feedback = db.get(Feedback, datos["feedback_id"])
    assert feedback is not None
    assert feedback.user_id == datos["residente_id"]
    assert db.get(FeedbackAttachment, datos["adjunto_id"]) is not None
    assert db.get(AsistenteUsoEvento, datos["uso_id"]) is not None
    assert db.get(AsistenteAuditoria, datos["auditoria_id"]) is not None


def test_restar_meses_ajusta_fin_de_mes():
    assert restar_meses(datetime(2026, 8, 31, 10, 30), 6) == datetime(2026, 2, 28, 10, 30)
    assert restar_meses(datetime(2024, 8, 31, 10, 30), 6) == datetime(2024, 2, 29, 10, 30)
    assert restar_meses(datetime(2026, 12, 22, 12, 0), 6) == datetime(2026, 6, 22, 12, 0)


def test_purga_vencida_tras_seis_meses(tenant_factory):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    datos = tenant_factory(estado="activa", periodo_fin=restar_meses(ahora, 7))
    with SessionLocal() as db:
        resumen = purgar_conjuntos_vencidos(db, meses=6, ahora=ahora)
        assert resumen["conjuntos"] >= 1
        assert resumen["usuarios"] >= 3
        assert resumen["visitas"] >= 1
        assert resumen["paquetes"] >= 1
        assert resumen["notificaciones"] >= 1
        assert resumen["piscina"] >= 2
        assert resumen["suscripciones_desvinculadas"] >= 1
        assert resumen["feedback_desvinculado"] >= 1
        _assert_purgado(db, datos)


def test_cancelada_terminal_se_purga(tenant_factory):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    datos = tenant_factory(estado="cancelada", periodo_fin=restar_meses(ahora, 7))
    with SessionLocal() as db:
        resumen = purgar_conjuntos_vencidos(db, meses=6, ahora=ahora)
        assert resumen["conjuntos"] >= 1
        _assert_purgado(db, datos)


def test_reciente_dentro_de_seis_meses_se_conserva(tenant_factory):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    datos = tenant_factory(estado="activa", periodo_fin=restar_meses(ahora, 5))
    with SessionLocal() as db:
        resumen = purgar_conjuntos_vencidos(db, meses=6, ahora=ahora)
        assert resumen["conjuntos"] == 0
        _assert_intacto(db, datos)


def test_limite_de_seis_meses_calendario(tenant_factory):
    ahora = datetime(2026, 8, 31, 10, 0, 0)
    corte = restar_meses(ahora, 6)
    assert corte == datetime(2026, 2, 28, 10, 0, 0)
    justo = tenant_factory(estado="activa", periodo_fin=corte)
    un_segundo_despues = tenant_factory(
        estado="activa", periodo_fin=corte + timedelta(seconds=1)
    )
    with SessionLocal() as db:
        resumen = purgar_conjuntos_vencidos(db, meses=6, ahora=ahora)
        assert resumen["conjuntos"] == 1
        _assert_purgado(db, justo)
        _assert_intacto(db, un_segundo_despues)


def test_activa_renovada_exenta_pendiente_y_gracia_intactas(tenant_factory):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    activa = tenant_factory(estado="activa", periodo_fin=ahora + timedelta(days=30))
    cancelada_al_final = tenant_factory(
        estado="cancelada", periodo_fin=ahora + timedelta(days=10)
    )
    exenta = tenant_factory(con_suscripcion=False)
    pendiente = tenant_factory(estado="pendiente", periodo_fin=restar_meses(ahora, 12))
    gracia_reciente = tenant_factory(
        estado="activa",
        periodo_fin=restar_meses(ahora, 7),
        gracia_hasta=restar_meses(ahora, 2),
    )
    gracia_vigente = tenant_factory(
        estado="activa",
        periodo_fin=restar_meses(ahora, 7),
        gracia_hasta=ahora + timedelta(days=1),
    )
    with SessionLocal() as db:
        resumen = purgar_conjuntos_vencidos(db, meses=6, ahora=ahora)
        assert resumen["conjuntos"] == 0
        for datos in (
            activa,
            cancelada_al_final,
            exenta,
            pendiente,
            gracia_reciente,
            gracia_vigente,
        ):
            _assert_intacto(db, datos)


def test_es_idempotente_y_conserva_registros_de_cobro(tenant_factory):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    datos = tenant_factory(estado="activa", periodo_fin=restar_meses(ahora, 8))
    with SessionLocal() as db:
        primero = purgar_conjuntos_vencidos(db, meses=6, ahora=ahora)
        assert primero["conjuntos"] >= 1
        segundo = purgar_conjuntos_vencidos(db, meses=6, ahora=ahora)
        assert segundo["conjuntos"] == 0
        assert all(valor == 0 for valor in segundo.values())
        assert db.get(Suscripcion, datos["suscripcion_id"]) is not None
        assert db.get(PagoSuscripcion, datos["pago_id"]) is not None
        assert db.get(SolicitudPagoManual, datos["solicitud_id"]) is not None
        assert db.get(Feedback, datos["feedback_id"]) is not None
        assert db.get(FeedbackAttachment, datos["adjunto_id"]) is not None
        assert db.get(AsistenteUsoEvento, datos["uso_id"]) is not None
        assert db.get(AsistenteAuditoria, datos["auditoria_id"]) is not None


def test_aisla_la_purga_entre_conjuntos(tenant_factory):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    vencido = tenant_factory(estado="activa", periodo_fin=restar_meses(ahora, 7))
    vigente = tenant_factory(estado="activa", periodo_fin=ahora + timedelta(days=20))
    with SessionLocal() as db:
        resumen = purgar_conjuntos_vencidos(db, meses=6, ahora=ahora)
        assert resumen["conjuntos"] == 1
        _assert_purgado(db, vencido)
        _assert_intacto(db, vigente)


def test_candidatas_filtran_estado_y_antiguedad(tenant_factory):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    vencida = tenant_factory(estado="activa", periodo_fin=restar_meses(ahora, 7))
    cancelada = tenant_factory(estado="cancelada", periodo_fin=restar_meses(ahora, 7))
    reciente = tenant_factory(estado="activa", periodo_fin=restar_meses(ahora, 5))
    activa = tenant_factory(estado="activa", periodo_fin=ahora + timedelta(days=5))
    pendiente = tenant_factory(estado="pendiente", periodo_fin=restar_meses(ahora, 12))
    exenta = tenant_factory(con_suscripcion=False)
    with SessionLocal() as db:
        ids = {s.id for s in suscripciones_candidatas(db, meses=6, ahora=ahora)}
        assert vencida["suscripcion_id"] in ids
        assert cancelada["suscripcion_id"] in ids
        for datos in (reciente, activa, pendiente, exenta):
            assert datos["suscripcion_id"] not in ids


def test_entorno_define_meses_y_limites(monkeypatch):
    monkeypatch.setenv("VIE_RETENCION_VENCIDA_MESES", "2")
    assert _meses_retencion(None) == 2
    monkeypatch.setenv("VIE_RETENCION_VENCIDA_MESES", "1")
    assert _meses_retencion(None) == 1
    monkeypatch.setenv("VIE_RETENCION_VENCIDA_MESES", "120")
    assert _meses_retencion(None) == 120
    for invalido in ("0", "121", "abc", ""):
        monkeypatch.setenv("VIE_RETENCION_VENCIDA_MESES", invalido)
        assert _meses_retencion(None) == MESES_RETENCION_DEFECTO


def test_entorno_override_se_aplica_a_la_purga(monkeypatch, tenant_factory):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    tres_meses = tenant_factory(estado="activa", periodo_fin=restar_meses(ahora, 3))
    monkeypatch.setenv("VIE_RETENCION_VENCIDA_MESES", "2")
    with SessionLocal() as db:
        resumen = purgar_conjuntos_vencidos(db, ahora=ahora)
        assert resumen["conjuntos"] == 1
        _assert_purgado(db, tres_meses)

    cinco_meses = tenant_factory(estado="activa", periodo_fin=restar_meses(ahora, 5))
    monkeypatch.setenv("VIE_RETENCION_VENCIDA_MESES", "0")
    with SessionLocal() as db:
        resumen = purgar_conjuntos_vencidos(db, ahora=ahora)
        assert resumen["conjuntos"] == 0
        _assert_intacto(db, cinco_meses)


def test_purga_cancelada_sin_periodo_fin(tenant_factory):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    vieja = tenant_factory(estado="cancelada", periodo_fin=ahora)
    with SessionLocal() as db:
        suscripcion = db.get(Suscripcion, vieja["suscripcion_id"])
        suscripcion.periodo_fin = None
        suscripcion.cancelada_en = restar_meses(ahora, 7)
        db.commit()

    reciente = tenant_factory(estado="cancelada", periodo_fin=ahora)
    with SessionLocal() as db:
        suscripcion = db.get(Suscripcion, reciente["suscripcion_id"])
        suscripcion.periodo_fin = None
        suscripcion.cancelada_en = restar_meses(ahora, 5)
        db.commit()

    with SessionLocal() as db:
        resumen = purgar_conjuntos_vencidos(db, meses=6, ahora=ahora)
        assert resumen["conjuntos"] == 1
        _assert_purgado(db, vieja)
        _assert_intacto(db, reciente)


def test_cancelada_reciente_con_periodo_fin_viejo_no_se_purga(tenant_factory):
    ahora = datetime(2026, 12, 22, 12, 0, 0)
    datos = tenant_factory(estado="cancelada", periodo_fin=restar_meses(ahora, 7))
    with SessionLocal() as db:
        suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
        suscripcion.cancelada_en = restar_meses(ahora, 5)
        db.commit()

    with SessionLocal() as db:
        resumen = purgar_conjuntos_vencidos(db, meses=6, ahora=ahora)
        assert resumen["conjuntos"] == 0
        _assert_intacto(db, datos)
