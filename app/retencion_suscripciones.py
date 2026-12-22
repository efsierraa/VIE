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

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    AsistenteConfigConjunto,
    AsistentePrecioConjunto,
    AsistenteUsuarioPolitica,
    DocumentEvidencePhoto,
    EditLog,
    Feedback,
    Invitation,
    NotificationLog,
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
    return suscripcion.periodo_fin or suscripcion.cancelada_en


def _debe_purgarse(suscripcion: Suscripcion, momento: datetime, corte: datetime) -> bool:
    fecha = _fecha_fin_efectiva(suscripcion)
    if fecha is None or fecha > corte:
        return False
    return (
        estado_efectivo(suscripcion, momento) in ESTADOS_RETENCION_TERMINALES
        and estado_efectivo(suscripcion, corte) in ESTADOS_RETENCION_TERMINALES
    )


def suscripciones_candidatas(
    db: Session, meses: int | None = None, ahora: datetime | None = None
) -> list[Suscripcion]:
    """Suscripciones cuya retención ya expiró, listas para bloquear y re-verificar."""
    momento = ahora or utcnow()
    corte = restar_meses(momento, _meses_retencion(meses))
    fecha_fin = func.coalesce(Suscripcion.periodo_fin, Suscripcion.cancelada_en)
    filas = (
        db.query(Suscripcion)
        .filter(
            Suscripcion.estado.in_(("activa", "cancelada")),
            fecha_fin.isnot(None),
            fecha_fin <= corte,
        )
        .order_by(Suscripcion.id)
        .all()
    )
    return [suscripcion for suscripcion in filas if _debe_purgarse(suscripcion, momento, corte)]


def _purgar_conjunto(db: Session, conjunto_id: int) -> dict[str, int]:
    conteo = _resumen_vacio()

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
    conteo["paquetes"] = (
        db.query(Package)
        .filter(Package.conjunto_id == conjunto_id)
        .delete(synchronize_session=False)
    )

    # El vínculo niño/acompañante es una FK a la misma tabla: se anula antes
    # de borrar para que el orden funcione también con FKs activas.
    db.query(PoolAccess).filter(
        PoolAccess.conjunto_id == conjunto_id,
        PoolAccess.acompanante_acceso_id.isnot(None),
    ).update({PoolAccess.acompanante_acceso_id: None}, synchronize_session=False)
    conteo["piscina"] = (
        db.query(PoolAccess)
        .filter(PoolAccess.conjunto_id == conjunto_id)
        .delete(synchronize_session=False)
    )

    conteo["ediciones"] = (
        db.query(EditLog)
        .filter(EditLog.conjunto_id == conjunto_id)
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

    usuario_ids = [
        fila[0] for fila in db.query(User.id).filter(User.conjunto_id == conjunto_id).all()
    ]
    for inicio in range(0, len(usuario_ids), _LOTE_IDS):
        lote = usuario_ids[inicio : inicio + _LOTE_IDS]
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
            .filter(Feedback.user_id.in_(lote))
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


def purgar_conjuntos_vencidos(
    db: Session,
    meses: int | None = None,
    ahora: datetime | None = None,
) -> dict[str, int]:
    """Purga los datos operativos de Conjuntos con suscripción vencida terminal.

    Cada Conjunto se procesa en su propio savepoint, con la fila de Suscripción
    bloqueada (``FOR UPDATE``) y re-verificada contra el mismo ``ahora``/corte
    antes de borrar; al completar se confirma la transacción. Un fallo en un
    Conjunto revierte solo su savepoint y continúa con los demás.
    """
    momento = ahora or utcnow()
    meses_efectivos = _meses_retencion(meses)
    corte = restar_meses(momento, meses_efectivos)
    candidatas = suscripciones_candidatas(db, meses=meses_efectivos, ahora=momento)
    pares = [(s.id, s.conjunto_id) for s in candidatas]

    resumen = _resumen_vacio()
    for suscripcion_id, conjunto_id in pares:
        try:
            conteo: dict[str, int] | None = None
            with db.begin_nested():
                bloqueada = (
                    db.query(Suscripcion)
                    .filter(Suscripcion.id == suscripcion_id)
                    .populate_existing()
                    .with_for_update()
                    .one_or_none()
                )
                if bloqueada is not None and _debe_purgarse(bloqueada, momento, corte):
                    conteo = _purgar_conjunto(db, bloqueada.conjunto_id)
            db.commit()
        except Exception as exc:  # un Conjunto fallido no bloquea a los demás
            db.rollback()
            log.warning(
                "retencion_suscripcion_error conjunto_id=%s tipo=%s",
                conjunto_id,
                type(exc).__name__,
            )
            continue
        if conteo is not None:
            for clave, valor in conteo.items():
                resumen[clave] += valor

    if resumen["conjuntos"]:
        log.info(
            "retencion_suscripciones_purgadas conjuntos=%s usuarios=%s visitas=%s "
            "paquetes=%s meses=%s corte=%s",
            resumen["conjuntos"],
            resumen["usuarios"],
            resumen["visitas"],
            resumen["paquetes"],
            meses_efectivos,
            corte.isoformat(),
        )
    return resumen
