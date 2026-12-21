"""Presentación compartida de paquetes para vistas web y API.

Concentra el armado de nombres, destino, documento y evidencia para que las
rutas web y el detalle de disputas de la API usen el mismo contrato sin
dependencias circulares entre routers.
"""

from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.configuracion_conjunto import texto_destino
from app.documentos import METODOS_CODIGO, etiqueta_documento, etiqueta_metodo
from app.models import (
    Conjunto,
    DocumentEvidencePhoto,
    Package,
    PackageDocumentCheck,
    User,
)
from app.utils import utcnow


def fotos_documento_presentes(
    db: Session, entity_type: str, uuids: list[str], conjunto_id: int
) -> set[str]:
    """UUIDs con foto de soporte, sin cargar ni descifrar las imágenes."""
    if not uuids:
        return set()
    filas = (
        db.query(DocumentEvidencePhoto.entity_uuid)
        .filter(
            DocumentEvidencePhoto.conjunto_id == conjunto_id,
            DocumentEvidencePhoto.entity_type == entity_type,
            DocumentEvidencePhoto.entity_uuid.in_(uuids),
        )
        .all()
    )
    return {fila[0] for fila in filas}


def ultimas_verificaciones(
    db: Session, pkgs: list[Package], conjunto_id: int
) -> tuple[dict[int, PackageDocumentCheck], dict[int, int]]:
    """Última verificación y conteo por paquete (la tabla de cotejos es append-only)."""
    ids = [p.id for p in pkgs]
    if not ids:
        return {}, {}
    resumen = (
        db.query(
            PackageDocumentCheck.package_id,
            func.max(PackageDocumentCheck.id).label("ultimo"),
            func.count(PackageDocumentCheck.id).label("total"),
        )
        .filter(
            PackageDocumentCheck.conjunto_id == conjunto_id,
            PackageDocumentCheck.package_id.in_(ids),
        )
        .group_by(PackageDocumentCheck.package_id)
        .all()
    )
    if not resumen:
        return {}, {}
    ultimos_ids = [fila.ultimo for fila in resumen]
    conteo = {fila.package_id: fila.total for fila in resumen}
    filas = (
        db.query(PackageDocumentCheck)
        .filter(
            PackageDocumentCheck.conjunto_id == conjunto_id,
            PackageDocumentCheck.id.in_(ultimos_ids),
        )
        .all()
    )
    return {fila.package_id: fila for fila in filas}, conteo


def contexto_paquetes(
    db: Session, pkgs: list[Package], conjunto_id: int
) -> tuple[dict[int, PackageDocumentCheck], dict[int, int], dict[int, User], set[str]]:
    """Verificaciones, usuarios y fotos de soporte necesarios para las tablas."""
    ultimas, conteo = ultimas_verificaciones(db, pkgs, conjunto_id)
    ids = {p.resident_id for p in pkgs} | {
        p.delivered_by for p in pkgs if p.delivered_by
    }
    ids |= {c.verifier_id for c in ultimas.values() if c.verifier_id}
    usuarios = (
        {
            u.id: u
            for u in db.query(User)
            .filter(User.id.in_(ids), User.conjunto_id == conjunto_id)
            .all()
        }
        if ids
        else {}
    )
    fotos = fotos_documento_presentes(
        db, "paquete", [p.uuid for p in pkgs], conjunto_id
    )
    return ultimas, conteo, usuarios, fotos


def paquetes_con_nombres(
    db: Session,
    pkgs: list[Package],
    conjunto_id: int,
    contexto=None,
    *,
    historial: bool = False,
) -> list[dict]:
    """Paquetes + datos listos para las tablas: destinatario, cédula, foto y quién entregó."""
    if contexto is None:
        contexto = contexto_paquetes(db, pkgs, conjunto_id)
    ultimas, conteo_verificaciones, usuarios, fotos_doc = contexto
    conjunto = db.get(Conjunto, conjunto_id) if conjunto_id is not None else None
    out = []
    for p in pkgs:
        residente = usuarios.get(p.resident_id)
        if p.tower and p.apartment:
            destino = texto_destino(
                conjunto,
                p.tower,
                p.apartment,
                mostrar_torre=True if historial else None,
            )  # el destino grabado en el paquete
        elif not p.tercero and residente:
            destino = texto_destino(
                conjunto,
                residente.tower,
                residente.apartment,
                mostrar_torre=True if historial else None,
            )  # registros viejos: perfil
        else:
            destino = ""
        ultima = ultimas.get(p.id)
        out.append(
            {
                "p": p,
                "descripcion": p.description or "",
                "foto_disponible": p.photo is not None,
                "destinatario": (
                    (p.nombre_tercero or "—")
                    if p.tercero
                    else (residente.nombre_completo if residente else "—")
                ),
                "cedula": p.cedula_tercero or "",
                "documento": etiqueta_documento(
                    p.tipo_doc_tercero, p.cedula_tercero
                ),
                "tipo_doc": (p.tipo_doc_tercero or "CC")
                if p.cedula_tercero
                else "",
                "metodo_doc": p.metodo_doc_tercero or "",
                "doc_verificable": bool(
                    p.cedula_tercero
                    and p.firma_doc_tercero
                    and (p.metodo_doc_tercero or "").strip().lower()
                    in METODOS_CODIGO
                ),
                "foto_documento": p.uuid in fotos_doc,
                "doc_verificado_at": ultima.created_at if ultima else None,
                "doc_verificado_coincide": ultima.coincide if ultima else None,
                "doc_verificado_por": (
                    usuarios[ultima.verifier_id].nombre_completo
                    if ultima and ultima.verifier_id in usuarios
                    else ""
                ),
                "doc_verificado_formato": (
                    etiqueta_metodo(ultima.formato) if ultima else ""
                ),
                "doc_verificaciones": conteo_verificaciones.get(p.id, 0),
                "celular": (
                    (p.tercero_celular or "")
                    if p.tercero
                    else (residente.celular if residente else "")
                ),
                "destino": destino,
                "entrego": (
                    usuarios[p.delivered_by].nombre_completo
                    if p.delivered_by and p.delivered_by in usuarios
                    else ""
                ),
                # inspección admin: días que lleva entregado sin confirmar (autoconfirmación a 30)
                "dias_sin_confirmar": (
                    (utcnow() - p.delivered_at).days
                    if p.status == "entregado" and p.delivered_at
                    else None
                ),
            }
        )
    return out
