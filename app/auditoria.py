"""Registro de ediciones reutilizable fuera de los routers."""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.models import EditLog, User

log = logging.getLogger("vie")


def registrar_edicion(
    db: Session,
    entity_type: str,
    entity_uuid: str,
    editor: User,
    cambios: list[str],
    conjunto_id: int | None = None,
) -> None:
    """Guarda en el control de ediciones qué cambió, quién y cuándo.

    El conjunto es el del editor; la plataforma no tiene conjunto propio, así que
    indica el de destino. Sin conjunto no hay dónde registrar: queda el log
    estructurado."""
    if not cambios:
        return
    destino = conjunto_id if conjunto_id is not None else editor.conjunto_id
    if destino is None:
        if log.isEnabledFor(logging.WARNING):
            log.warning(
                "edicion_sin_conjunto entity=%s uuid=%s editor=%s cambios=%s",
                entity_type,
                entity_uuid,
                editor.username,
                " · ".join(cambios),
            )
        return
    db.add(
        EditLog(
            conjunto_id=destino,
            entity_type=entity_type,
            entity_uuid=entity_uuid,
            editor_id=editor.id,
            cambios=" · ".join(cambios),
        )
    )
