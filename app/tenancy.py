"""Frontera de datos por conjunto.

Un conjunto es una portería con sus torres/edificios: la única frontera entre
clientes. Todo endpoint que sirva a un rol de conjunto pasa por aquí.

- Cruzar de un conjunto a otro responde 404 (nunca 403: no se revela existencia).
- Una cuenta sin conjunto (superadministrador de plataforma) en un endpoint
  operativo recibe 403: ahí no hay nada que ocultar, simplemente no le toca.
- El `user` que reciben estos helpers debe venir de una sesión abierta: `exigir_conjunto`
  lee la relación `conjunto`.
"""

import re

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import CODIGO_PLATAFORMA, Conjunto, User

# 3 a 40 caracteres: minúsculas, dígitos y guiones; empieza por letra o dígito.
CODIGO_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,39}$")


def normalizar_codigo(valor: str) -> str:
    """El código se compara y guarda en minúsculas, sin espacios alrededor."""
    return (valor or "").strip().lower()


def validar_codigo(valor: str) -> str:
    """Código de conjunto listo para guardar. Levanta ValueError con el motivo."""
    codigo = normalizar_codigo(valor)
    if not CODIGO_RE.fullmatch(codigo):
        raise ValueError(
            "El código del conjunto debe tener de 3 a 40 caracteres: minúsculas, "
            "dígitos y guiones, empezando por letra o dígito"
        )
    if codigo == CODIGO_PLATAFORMA:
        raise ValueError(f"'{CODIGO_PLATAFORMA}' es un código reservado")
    return codigo


def conjunto_por_codigo(db: Session, codigo: str) -> Conjunto | None:
    """Conjunto por código, activo o no: el login decide si puede entrar.

    Compara en minúsculas para que un código guardado en mayúsculas por una
    migración vieja siga funcionando."""
    return db.query(Conjunto).filter(func.lower(Conjunto.code) == normalizar_codigo(codigo)).first()


def exigir_conjunto(user: User) -> int:
    """Id del conjunto activo del usuario. El superadmin no tiene: 403 en lo operativo."""
    if user.conjunto_id is None:
        raise HTTPException(403, "Tu cuenta no pertenece a un conjunto activo")
    conjunto = user.conjunto
    if conjunto is None or not conjunto.active:
        raise HTTPException(403, "Tu cuenta no pertenece a un conjunto activo")
    return user.conjunto_id


def consulta_conjunto(db: Session, modelo, user: User):
    """Query del modelo ya acotada al conjunto del usuario."""
    return db.query(modelo).filter(modelo.conjunto_id == exigir_conjunto(user))


def objeto_conjunto(db: Session, modelo, user: User, **filtros):
    """Primera fila del conjunto que cumple los filtros, o None (los ajenos no existen)."""
    return consulta_conjunto(db, modelo, user).filter_by(**filtros).first()


def usuario_conjunto(db: Session, user_id: int, user: User) -> User:
    """Cuenta del mismo conjunto; 404 si es de otro o no existe."""
    objetivo = objeto_conjunto(db, User, user, id=user_id)
    if objetivo is None:
        raise HTTPException(404, "Usuario no encontrado")
    return objetivo
