"""Retención automática de datos operativos de suscripciones vencidas.

Cuando el estado efectivo de una suscripción lleva seis meses calendario en
``vencida`` o ``cancelada``, se purgan los datos operativos y PII del Conjunto.
Se conservan la organización, el Conjunto, la Suscripción, los pagos, las
solicitudes manuales, el feedback con sus adjuntos, el uso y la auditoría del
asistente, y las tablas globales.
"""

from __future__ import annotations

import calendar
import logging
import os
from datetime import datetime

from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload, selectinload

from app import almacenamiento
from app.models import (
    ROLE_ORG_ADMIN,
    AsistenteAuditoria,
    AsistenteConfigConjunto,
    AsistentePrecioConjunto,
    AsistenteUsoEvento,
    AsistenteUsuarioPolitica,
    AuditoriaMarcaOrganizacion,
    Conjunto,
    DeveloperAccessAudit,
    DeveloperCapture,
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
    PoolAccess,
    Suscripcion,
    User,
    Visit,
)
from app.suscripciones import estado_efectivo
from app.utils import utcnow

log = logging.getLogger("vie")

MESES_RETENCION_DEFECTO = 6
MESES_RETENCION_MIN = 1
MESES_RETENCION_MAX = 120
VARIABLE_MESES_ENTORNO = "VIE_RETENCION_VENCIDA_MESES"
ESTADOS_RETENCION_TERMINALES = frozenset({"vencida", "cancelada"})
_LOTE_IDS = 500
_LIMITE_CANDIDATAS_BARRIDO = 500

_CLAVES_RESUMEN = (
    "conjuntos",
    "usuarios",
    "visitas",
    "paquetes",
    "fotos_documento",
    "cotejos_paquete",
    "notificaciones",
    "piscina",
    "ediciones",
    "config_asistente_conjunto",
    "precios_asistente_conjunto",
    "politicas_asistente",
    "invitaciones",
    "suscripciones_desvinculadas",
    "feedback_desvinculado",
)


def _resumen_vacio() -> dict[str, int]:
    return {clave: 0 for clave in _CLAVES_RESUMEN}


def _meses_retencion(meses: int | None) -> int:
    """Meses de retención: argumento explícito o entorno; fuera de rango usa 6."""
    if meses is None:
        try:
            valor = int(os.environ.get(VARIABLE_MESES_ENTORNO, str(MESES_RETENCION_DEFECTO)))
        except (TypeError, ValueError):
            return MESES_RETENCION_DEFECTO
    else:
        try:
            valor = int(meses)
        except (TypeError, ValueError):
            return MESES_RETENCION_DEFECTO
    if not MESES_RETENCION_MIN <= valor <= MESES_RETENCION_MAX:
        return MESES_RETENCION_DEFECTO
    return valor


def restar_meses(fecha: datetime, meses: int) -> datetime:
    """Resta meses calendario conservando la hora y ajustando el día al último válido."""
    if not isinstance(fecha, datetime):
        raise TypeError("restar_meses requiere un datetime")
    if meses < 0:
        raise ValueError("restar_meses requiere meses no negativos")
    indice = fecha.year * 12 + (fecha.month - 1) - meses
    anio, mes_cero = divmod(indice, 12)
    if anio < 1:
        raise ValueError("restar_meses sale del rango de fechas válido")
    mes = mes_cero + 1
    dia = min(fecha.day, calendar.monthrange(anio, mes)[1])
    return fecha.replace(year=anio, month=mes, day=dia)


def _fecha_fin_efectiva(suscripcion: Suscripcion) -> datetime | None:
    """Fin del acceso pagado; sin periodo, la fecha de cancelación."""
    fechas = [
        fecha
        for fecha in (suscripcion.periodo_fin, suscripcion.gracia_hasta)
        if fecha is not None
    ]
    if fechas:
        return max(fechas)
    return suscripcion.cancelada_en


def _debe_purgarse(suscripcion: Suscripcion, momento: datetime, corte: datetime) -> bool:
    if suscripcion.datos_purgados_en is not None:
        return False
    fecha = _fecha_fin_efectiva(suscripcion)
    if fecha is None or fecha > corte:
        return False
    return (
        estado_efectivo(suscripcion, momento) in ESTADOS_RETENCION_TERMINALES
        and estado_efectivo(suscripcion, corte) in ESTADOS_RETENCION_TERMINALES
    )


def suscripciones_candidatas(
    db: Session,
    meses: int | None = None,
    ahora: datetime | None = None,
    limite: int = _LIMITE_CANDIDATAS_BARRIDO,
) -> list[Suscripcion]:
    """Suscripciones cuya retención ya expiró, paginadas por cursor hasta `limite`."""
    momento = ahora or utcnow()
    corte = restar_meses(momento, _meses_retencion(meses))
    objetivo = int(limite) if limite and limite > 0 else 0
    tamano_lote = min(objetivo, _LOTE_IDS) if objetivo else _LOTE_IDS
    candidatas: list[Suscripcion] = []
    ultimo_id = 0
    while True:
        lote = (
            db.query(Suscripcion)
            .options(joinedload(Suscripcion.prueba))
            .filter(
                Suscripcion.id > ultimo_id,
                Suscripcion.datos_purgados_en.is_(None),
                Suscripcion.estado.in_(("activa", "cancelada")),
                or_(
                    Suscripcion.periodo_fin <= corte,
                    Suscripcion.gracia_hasta <= corte,
                    Suscripcion.cancelada_en <= corte,
                ),
            )
            .order_by(Suscripcion.id)
            .limit(tamano_lote)
            .all()
        )
        if not lote:
            break
        ultimo_id = lote[-1].id
        for suscripcion in lote:
            if _debe_purgarse(suscripcion, momento, corte):
                candidatas.append(suscripcion)
                if objetivo and len(candidatas) >= objetivo:
                    log.info(
                        "retencion_suscripciones_ventana_llena limite=%s", objetivo
                    )
                    return candidatas
        if len(lote) < tamano_lote:
            break
    return candidatas


def _purgar_conjunto(db: Session, conjunto_id: int) -> dict[str, int]:
    conteo = _resumen_vacio()
    usuario_ids = [
        fila[0]
        for fila in db.query(User.id).filter(User.conjunto_id == conjunto_id).all()
    ]

    claves_doc = [
        f[0]
        for f in db.query(DocumentEvidencePhoto.storage_key)
        .filter(
            DocumentEvidencePhoto.conjunto_id == conjunto_id,
            DocumentEvidencePhoto.storage_key.isnot(None),
        )
        .all()
    ]
    claves_pkg = [
        f[0]
        for f in db.query(Package.photo_storage_key)
        .filter(
            Package.conjunto_id == conjunto_id,
            Package.photo_storage_key.isnot(None),
        )
        .all()
    ]
    # El logo de marca se conserva en la retención (solo se desvincula creado_por_id
    # más abajo); por eso solo se encolan fotos de documento y de paquetes purgados.
    almacenamiento.encolar_borrado_storage(db, [*claves_doc, *claves_pkg])

    conteo["fotos_documento"] = (
        db.query(DocumentEvidencePhoto)
        .filter(DocumentEvidencePhoto.conjunto_id == conjunto_id)
        .delete(synchronize_session=False)
    )

    paquete_ids = [
        fila[0]
        for fila in db.query(Package.id).filter(Package.conjunto_id == conjunto_id).all()
    ]
    conteo["cotejos_paquete"] = (
        db.query(PackageDocumentCheck)
        .filter(PackageDocumentCheck.conjunto_id == conjunto_id)
        .delete(synchronize_session=False)
    )
    for inicio in range(0, len(paquete_ids), _LOTE_IDS):
        lote = paquete_ids[inicio : inicio + _LOTE_IDS]
        conteo["notificaciones"] += (
            db.query(NotificationLog)
            .filter(NotificationLog.package_id.in_(lote))
            .delete(synchronize_session=False)
        )

    conteo["visitas"] = (
        db.query(Visit)
        .filter(Visit.conjunto_id == conjunto_id)
        .delete(synchronize_session=False)
    )
    if usuario_ids:
        for inicio in range(0, len(usuario_ids), _LOTE_IDS):
            lote = usuario_ids[inicio : inicio + _LOTE_IDS]
            conteo["visitas"] += (
                db.query(Visit)
                .filter(
                    Visit.conjunto_id != conjunto_id,
                    Visit.resident_id.in_(lote),
                )
                .delete(synchronize_session=False)
            )
            db.query(Visit).filter(
                Visit.conjunto_id != conjunto_id,
                Visit.entry_guard_id.in_(lote),
            ).update({Visit.entry_guard_id: None}, synchronize_session=False)
            db.query(Visit).filter(
                Visit.conjunto_id != conjunto_id,
                Visit.exit_guard_id.in_(lote),
            ).update({Visit.exit_guard_id: None}, synchronize_session=False)
    conteo["paquetes"] = (
        db.query(Package)
        .filter(Package.conjunto_id == conjunto_id)
        .delete(synchronize_session=False)
    )
    if usuario_ids:
        for inicio in range(0, len(usuario_ids), _LOTE_IDS):
            lote = usuario_ids[inicio : inicio + _LOTE_IDS]
            claves_ajenas = [
                f[0]
                for f in db.query(Package.photo_storage_key)
                .filter(
                    Package.conjunto_id != conjunto_id,
                    Package.resident_id.in_(lote),
                    Package.photo_storage_key.isnot(None),
                )
                .all()
            ]
            if claves_ajenas:
                almacenamiento.encolar_borrado_storage(db, claves_ajenas)
            conteo["paquetes"] += (
                db.query(Package)
                .filter(
                    Package.conjunto_id != conjunto_id,
                    Package.resident_id.in_(lote),
                )
                .delete(synchronize_session=False)
            )
            db.query(Package).filter(
                Package.conjunto_id != conjunto_id,
                Package.delivered_by.in_(lote),
            ).update({Package.delivered_by: None}, synchronize_session=False)

    # El vínculo niño/acompañante es una FK a la misma tabla: se anula antes
    # de borrar para que el orden funcione también con FKs activas.
    pool_ids = [
        fila[0]
        for fila in db.query(PoolAccess.id)
        .filter(PoolAccess.conjunto_id == conjunto_id)
        .all()
    ]
    for inicio in range(0, len(pool_ids), _LOTE_IDS):
        lote = pool_ids[inicio : inicio + _LOTE_IDS]
        db.query(PoolAccess).filter(
            PoolAccess.acompanante_acceso_id.in_(lote)
        ).update({PoolAccess.acompanante_acceso_id: None}, synchronize_session=False)
    conteo["piscina"] = (
        db.query(PoolAccess)
        .filter(PoolAccess.conjunto_id == conjunto_id)
        .delete(synchronize_session=False)
    )
    if usuario_ids:
        for inicio in range(0, len(usuario_ids), _LOTE_IDS):
            lote = usuario_ids[inicio : inicio + _LOTE_IDS]
            for campo in (
                PoolAccess.resident_id,
                PoolAccess.entry_guard_id,
                PoolAccess.exit_guard_id,
            ):
                db.query(PoolAccess).filter(
                    PoolAccess.conjunto_id != conjunto_id,
                    campo.in_(lote),
                ).update({campo: None}, synchronize_session=False)

    if usuario_ids:
        for inicio in range(0, len(usuario_ids), _LOTE_IDS):
            lote = usuario_ids[inicio : inicio + _LOTE_IDS]
            db.query(DocumentEvidencePhoto).filter(
                DocumentEvidencePhoto.conjunto_id != conjunto_id,
                DocumentEvidencePhoto.created_by_id.in_(lote),
            ).update(
                {DocumentEvidencePhoto.created_by_id: None},
                synchronize_session=False,
            )
            db.query(PackageDocumentCheck).filter(
                PackageDocumentCheck.conjunto_id != conjunto_id,
                PackageDocumentCheck.verifier_id.in_(lote),
            ).update(
                {PackageDocumentCheck.verifier_id: None},
                synchronize_session=False,
            )
    conteo["ediciones"] = (
        db.query(EditLog)
        .filter(EditLog.conjunto_id == conjunto_id)
        .delete(synchronize_session=False)
    )
    if usuario_ids:
        for inicio in range(0, len(usuario_ids), _LOTE_IDS):
            lote = usuario_ids[inicio : inicio + _LOTE_IDS]
            conteo["ediciones"] += (
                db.query(EditLog)
                .filter(
                    EditLog.conjunto_id != conjunto_id,
                    EditLog.editor_id.in_(lote),
                )
                .delete(synchronize_session=False)
            )
    conteo["config_asistente_conjunto"] = (
        db.query(AsistenteConfigConjunto)
        .filter(AsistenteConfigConjunto.conjunto_id == conjunto_id)
        .delete(synchronize_session=False)
    )
    conteo["precios_asistente_conjunto"] = (
        db.query(AsistentePrecioConjunto)
        .filter(AsistentePrecioConjunto.conjunto_id == conjunto_id)
        .delete(synchronize_session=False)
    )

    if usuario_ids:
        for inicio in range(0, len(usuario_ids), _LOTE_IDS):
            lote = usuario_ids[inicio : inicio + _LOTE_IDS]
            # El logo de marca se conserva en la retención, pero se desvincula
            # del usuario purgeado también en SQLite (foreign_keys inactivo).
            db.query(MarcaLogo).filter(MarcaLogo.creado_por_id.in_(lote)).update(
                {MarcaLogo.creado_por_id: None},
                synchronize_session=False,
            )
            db.query(AuditoriaMarcaOrganizacion).filter(
                AuditoriaMarcaOrganizacion.actor_id.in_(lote)
            ).update(
                {
                    AuditoriaMarcaOrganizacion.actor_id: None,
                    AuditoriaMarcaOrganizacion.actor_username: "",
                },
                synchronize_session=False,
            )
            conteo["politicas_asistente"] += (
                db.query(AsistenteUsuarioPolitica)
                .filter(AsistenteUsuarioPolitica.user_id.in_(lote))
                .delete(synchronize_session=False)
            )
            conteo["invitaciones"] += (
                db.query(Invitation)
                .filter(Invitation.user_id.in_(lote))
                .delete(synchronize_session=False)
            )
            conteo["suscripciones_desvinculadas"] += (
                db.query(Suscripcion)
                .filter(Suscripcion.admin_id.in_(lote))
                .update({Suscripcion.admin_id: None}, synchronize_session=False)
            )
            conteo["feedback_desvinculado"] += (
                db.query(Feedback)
                .filter(
                    Feedback.user_id.in_(lote),
                    Feedback.conjunto_id == conjunto_id,
                )
                .update({Feedback.user_id: None}, synchronize_session=False)
            )
    if usuario_ids:
        conteo["usuarios"] = (
            db.query(User)
            .filter(User.conjunto_id == conjunto_id)
            .delete(synchronize_session=False)
        )

    if any(valor for clave, valor in conteo.items() if clave != "conjuntos"):
        conteo["conjuntos"] = 1
    return conteo


def purgar_org_admins_organizacion(
    db: Session,
    org_id: int,
    *,
    eliminar_contenido: bool,
) -> tuple[dict[str, int], list[str]]:
    """Elimina cuentas `org_admin` de una organización limpiando todas sus referencias.

    - ``eliminar_contenido=True`` (purga de prueba gratuita vencida, solo
      invocada cuando la organización ya tiene 0 Conjuntos): elimina también
      `Feedback` (+ adjuntos locales, contados en ``feedback``),
      `DeveloperCapture`, `DeveloperAccessAudit` de objetivo y
      eventos/auditoría del asistente.
    - ``eliminar_contenido=False`` (retención pagada de 6 meses, solo cuando el
      100 % de los Conjuntos de la organización ya fueron purgados): conserva
      esos registros desvinculando `user_id`/`actor_id` (anonimizando el actor
      y contando `Feedback` en ``feedback_desvinculado``) conforme a la política.
    """
    extra: dict[str, int] = {
        "usuarios": 0,
        "ediciones": 0,
        "politicas_asistente": 0,
        "invitaciones": 0,
        "eventos_asistente": 0,
        "auditoria_asistente": 0,
        "suscripciones_desvinculadas": 0,
        "feedback_desvinculado": 0,
        "feedback": 0,
        "adjuntos_feedback": 0,
        "capturas_developer": 0,
        "auditoria_developer": 0,
    }
    archivos: list[str] = []
    org_admin_ids = [
        fila[0]
        for fila in db.query(User.id)
        .filter(
            User.organization_id == org_id,
            User.role == ROLE_ORG_ADMIN,
            User.conjunto_id.is_(None),
        )
        .all()
    ]
    if not org_admin_ids:
        return extra, archivos
    for inicio in range(0, len(org_admin_ids), _LOTE_IDS):
        lote = org_admin_ids[inicio : inicio + _LOTE_IDS]
        db.query(MarcaLogo).filter(MarcaLogo.creado_por_id.in_(lote)).update(
            {MarcaLogo.creado_por_id: None}, synchronize_session=False
        )
        db.query(AuditoriaMarcaOrganizacion).filter(
            AuditoriaMarcaOrganizacion.actor_id.in_(lote)
        ).update(
            {
                AuditoriaMarcaOrganizacion.actor_id: None,
                AuditoriaMarcaOrganizacion.actor_username: "",
            },
            synchronize_session=False,
        )
        db.query(DocumentEvidencePhoto).filter(
            DocumentEvidencePhoto.created_by_id.in_(lote)
        ).update(
            {DocumentEvidencePhoto.created_by_id: None},
            synchronize_session=False,
        )
        db.query(PackageDocumentCheck).filter(
            PackageDocumentCheck.verifier_id.in_(lote)
        ).update(
            {PackageDocumentCheck.verifier_id: None},
            synchronize_session=False,
        )
        db.query(DeveloperCapture).filter(
            DeveloperCapture.label_confirmed_by_id.in_(lote)
        ).update(
            {DeveloperCapture.label_confirmed_by_id: None},
            synchronize_session=False,
        )
        extra["ediciones"] += (
            db.query(EditLog)
            .filter(EditLog.editor_id.in_(lote))
            .delete(synchronize_session=False)
        )
        extra["politicas_asistente"] += (
            db.query(AsistenteUsuarioPolitica)
            .filter(AsistenteUsuarioPolitica.user_id.in_(lote))
            .delete(synchronize_session=False)
        )
        extra["invitaciones"] += (
            db.query(Invitation)
            .filter(Invitation.user_id.in_(lote))
            .delete(synchronize_session=False)
        )
        extra["suscripciones_desvinculadas"] += (
            db.query(Suscripcion)
            .filter(Suscripcion.admin_id.in_(lote))
            .update({Suscripcion.admin_id: None}, synchronize_session=False)
        )
        db.query(DeveloperAccessAudit).filter(
            DeveloperAccessAudit.actor_id.in_(lote)
        ).update(
            {
                DeveloperAccessAudit.actor_id: None,
                DeveloperAccessAudit.actor_username: "",
            },
            synchronize_session=False,
        )
        if eliminar_contenido:
            extra["eventos_asistente"] += (
                db.query(AsistenteUsoEvento)
                .filter(AsistenteUsoEvento.user_id.in_(lote))
                .delete(synchronize_session=False)
            )
            extra["auditoria_asistente"] += (
                db.query(AsistenteAuditoria)
                .filter(AsistenteAuditoria.actor_id.in_(lote))
                .delete(synchronize_session=False)
            )
            fb_ids = [
                fila[0]
                for fila in db.query(Feedback.id)
                .filter(Feedback.user_id.in_(lote))
                .all()
            ]
            for fb_ini in range(0, len(fb_ids), _LOTE_IDS):
                lote_fb = fb_ids[fb_ini : fb_ini + _LOTE_IDS]
                archivos.extend(
                    fila[0]
                    for fila in db.query(FeedbackAttachment.storage_key)
                    .filter(FeedbackAttachment.feedback_id.in_(lote_fb))
                    .all()
                )
                extra["adjuntos_feedback"] += (
                    db.query(FeedbackAttachment)
                    .filter(FeedbackAttachment.feedback_id.in_(lote_fb))
                    .delete(synchronize_session=False)
                )
                extra["feedback"] += (
                    db.query(Feedback)
                    .filter(Feedback.id.in_(lote_fb))
                    .delete(synchronize_session=False)
                )
            extra["capturas_developer"] += (
                db.query(DeveloperCapture)
                .filter(DeveloperCapture.user_id.in_(lote))
                .delete(synchronize_session=False)
            )
            extra["auditoria_developer"] += (
                db.query(DeveloperAccessAudit)
                .filter(DeveloperAccessAudit.target_user_id.in_(lote))
                .delete(synchronize_session=False)
            )
        else:
            db.query(DeveloperCapture).filter(
                DeveloperCapture.user_id.in_(lote)
            ).update({DeveloperCapture.user_id: None}, synchronize_session=False)
            db.query(DeveloperAccessAudit).filter(
                DeveloperAccessAudit.target_user_id.in_(lote)
            ).update(
                {
                    DeveloperAccessAudit.target_user_id: None,
                    DeveloperAccessAudit.target_username: "",
                },
                synchronize_session=False,
            )
            db.query(AsistenteUsoEvento).filter(
                AsistenteUsoEvento.user_id.in_(lote)
            ).update({AsistenteUsoEvento.user_id: None}, synchronize_session=False)
            db.query(AsistenteAuditoria).filter(
                AsistenteAuditoria.actor_id.in_(lote)
            ).update(
                {
                    AsistenteAuditoria.actor_id: None,
                    AsistenteAuditoria.actor: "",
                    AsistenteAuditoria.actor_hash: "",
                },
                synchronize_session=False,
            )
            extra["feedback_desvinculado"] += (
                db.query(Feedback)
                .filter(Feedback.user_id.in_(lote))
                .update({Feedback.user_id: None}, synchronize_session=False)
            )
    extra["usuarios"] += (
        db.query(User)
        .filter(User.id.in_(org_admin_ids))
        .delete(synchronize_session=False)
    )
    return extra, archivos


def _purgar_org_admins_si_todos_purgados(
    db: Session, conjunto_id: int
) -> dict[str, int]:
    """Purga cuentas `org_admin` cuando 100 % de los Conjuntos de su organización ya fueron purgados."""
    extra = _resumen_vacio()
    fila_org = (
        db.query(Conjunto.organization_id)
        .filter(Conjunto.id == conjunto_id)
        .first()
    )
    if not fila_org or fila_org[0] is None:
        return extra
    org_id = int(fila_org[0])
    db.query(Organization.id).filter(Organization.id == org_id).with_for_update().first()
    pendiente_sin_purgar = (
        db.query(Conjunto.id)
        .outerjoin(Suscripcion, Suscripcion.conjunto_id == Conjunto.id)
        .filter(
            Conjunto.organization_id == org_id,
            or_(
                Suscripcion.id.is_(None),
                Suscripcion.datos_purgados_en.is_(None),
            ),
        )
        .first()
    )
    if pendiente_sin_purgar is not None:
        return extra
    parcial, _ = purgar_org_admins_organizacion(db, org_id, eliminar_contenido=False)
    for clave in extra:
        if clave in parcial:
            extra[clave] += parcial[clave]
    return extra


def purgar_conjuntos_vencidos(
    db: Session,
    meses: int | None = None,
    ahora: datetime | None = None,
    limite: int = _LIMITE_CANDIDATAS_BARRIDO,
) -> dict[str, int]:
    """Purga los datos operativos de Conjuntos con suscripción vencida terminal.

    Cada Conjunto se procesa en su propio savepoint, con la fila de Suscripción
    bloqueada (``FOR UPDATE``; ``SKIP LOCKED`` en PostgreSQL para que varios
    workers no se bloqueen entre sí, reintentando filas omitidas en el
    siguiente barrido) y re-verificada contra el mismo ``ahora``/corte antes de
    borrar. Un fallo en un Conjunto revierte solo su savepoint y continúa con
    los demás.
    """
    momento = ahora or utcnow()
    meses_efectivos = _meses_retencion(meses)
    corte = restar_meses(momento, meses_efectivos)
    candidatas = suscripciones_candidatas(
        db, meses=meses_efectivos, ahora=momento, limite=limite
    )
    pares = [(s.id, s.conjunto_id) for s in candidatas]

    usar_skip_locked = (
        db.get_bind() is not None and db.get_bind().dialect.name == "postgresql"
    )
    resumen = _resumen_vacio()
    omitidos_bloqueo = 0
    for suscripcion_id, conjunto_id in pares:
        try:
            conteo: dict[str, int] | None = None
            with db.begin_nested():
                consulta_bloqueo = (
                    db.query(Suscripcion)
                    .options(selectinload(Suscripcion.prueba))
                    .filter(Suscripcion.id == suscripcion_id)
                    .populate_existing()
                )
                consulta_bloqueo = (
                    consulta_bloqueo.with_for_update(skip_locked=True)
                    if usar_skip_locked
                    else consulta_bloqueo.with_for_update()
                )
                bloqueada = consulta_bloqueo.one_or_none()
                if bloqueada is None:
                    omitidos_bloqueo += 1
                elif _debe_purgarse(bloqueada, momento, corte):
                    conteo = _purgar_conjunto(db, bloqueada.conjunto_id)
                    bloqueada.datos_purgados_en = momento
                    db.flush()
                    extra_org = _purgar_org_admins_si_todos_purgados(
                        db, bloqueada.conjunto_id
                    )
                    for clave, valor in extra_org.items():
                        conteo[clave] = conteo.get(clave, 0) + valor
                    db.flush()
        except Exception as exc:  # un Conjunto fallido no bloquea a los demás
            if not db.is_active:
                db.rollback()
            log.warning(
                "retencion_suscripcion_error conjunto_id=%s tipo=%s",
                conjunto_id,
                type(exc).__name__,
            )
            continue
        try:
            db.commit()
        except Exception as exc:
            db.rollback()
            log.warning(
                "retencion_suscripcion_commit_error conjunto_id=%s tipo=%s",
                conjunto_id,
                type(exc).__name__,
            )
            continue
        if conteo is not None:
            for clave, valor in conteo.items():
                resumen[clave] += valor

    if resumen["conjuntos"] or omitidos_bloqueo:
        log.info(
            "retencion_suscripciones_purgadas conjuntos=%s usuarios=%s visitas=%s "
            "paquetes=%s omitidos_bloqueo=%s meses=%s corte=%s",
            resumen["conjuntos"],
            resumen["usuarios"],
            resumen["visitas"],
            resumen["paquetes"],
            omitidos_bloqueo,
            meses_efectivos,
            corte.isoformat(),
        )
    return resumen
