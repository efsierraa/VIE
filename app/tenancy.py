"""Frontera de datos por conjunto y contexto activo para `org_admin`.

Un conjunto es una portería con sus torres/edificios: la única frontera entre
clientes. Todo endpoint que sirva a un rol de conjunto pasa por aquí.

- Cruzar de un conjunto a otro responde 404 (nunca 403: no se revela existencia).
- Una cuenta sin conjunto activo (`superadmin` o `org_admin` cuya organización
  tiene 0 conjuntos activos) recibe 403 en endpoints operativos.
- Para `org_admin`, el conjunto activo vive en atributos no persistidos
  (`_conjunto_activo_id` y `_conjunto_activo`) fijados por `current_user_or_none`
  tras validar `conjunto.organization_id == user.organization_id` y
  `conjunto.active == True` en la base de datos. **Nunca** se muta la columna
  ORM `user.conjunto_id`.
"""

import re

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import i18n
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_ORG_ADMIN,
    ROLES_ADMIN_CONJUNTO,
    Conjunto,
    Organization,
    User,
    generar_codigo_organizacion,
)

# 3 a 40 caracteres: minúsculas, dígitos y guiones; empieza por letra o dígito.
CODIGO_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,39}$")
# Código de acceso de organización (`org_admin`, #475): prefijo `org-` + 2..36 caracteres.
CODIGO_ORG_RE = re.compile(r"^org-[a-z0-9][a-z0-9-]{1,35}$")


def normalizar_codigo(valor: str) -> str:
    """El código se compara y guarda en minúsculas, sin espacios alrededor."""
    return (valor or "").strip().lower()


def validar_codigo(valor: str) -> str:
    """Código de conjunto listo para guardar. Levanta ValueError con el motivo."""
    codigo = normalizar_codigo(valor)
    if not CODIGO_RE.fullmatch(codigo):
        raise ValueError(i18n.t("error.conjunto.codigo_formato"))
    if codigo == CODIGO_PLATAFORMA:
        raise ValueError(i18n.t("error.conjunto.codigo_reservado", codigo=CODIGO_PLATAFORMA))
    return codigo


def validar_codigo_organizacion(valor: str) -> str:
    """Código de organización (`org-...`) para `org_admin`. Levanta ValueError si no cumple."""
    codigo = normalizar_codigo(valor)
    if not CODIGO_ORG_RE.fullmatch(codigo):
        raise ValueError(i18n.t("suscripcion.error.codigo_org_invalido"))
    return codigo


def conjunto_por_codigo(db: Session, codigo: str) -> Conjunto | None:
    """Conjunto por código, activo o no: el login decide si puede entrar."""
    return db.query(Conjunto).filter(func.lower(Conjunto.code) == normalizar_codigo(codigo)).first()


def organizacion_por_codigo(db: Session, codigo: str) -> Organization | None:
    """Organización por su código de acceso dedicado (`org_admin`, #467)."""
    norm = normalizar_codigo(codigo)
    if not norm:
        return None
    return (
        db.query(Organization)
        .filter(Organization.code.isnot(None), func.lower(Organization.code) == norm)
        .first()
    )


def desempatar_codigo_organizacion(
    nombre: str, org_id: int, ocupados: set[str]
) -> str:
    """Devuelve el primer código `org-...` libre frente a un conjunto de códigos ocupados."""
    candidato = generar_codigo_organizacion(nombre, org_id)
    if candidato not in ocupados:
        return candidato
    candidato = f"org-{int(org_id)}"
    sufijo = 1
    while candidato in ocupados:
        candidato = f"org-{int(org_id)}-{sufijo}"
        sufijo += 1
    return candidato


def generar_codigo_organizacion_unico(
    db: Session, nombre: str, org_id: int
) -> str:
    """Genera un `Organization.code` único sin colisionar con conjuntos ni organizaciones."""
    candidato = generar_codigo_organizacion(nombre, org_id)
    if (
        conjunto_por_codigo(db, candidato) is None
        and organizacion_por_codigo(db, candidato) is None
    ):
        return candidato
    ocupados = {
        c
        for (c,) in db.query(func.lower(Conjunto.code))
        .filter(Conjunto.code.isnot(None))
        .all()
        if c
    } | {
        c
        for (c,) in db.query(func.lower(Organization.code))
        .filter(Organization.code.isnot(None))
        .all()
        if c
    }
    return desempatar_codigo_organizacion(nombre, org_id, ocupados)


def fijar_conjunto_activo(user: User, conjunto: Conjunto | None) -> None:
    """Asocia el conjunto activo de la petición a `user` sin mutar el ORM."""
    user._conjunto_activo_id = conjunto.id if conjunto is not None else None
    user._conjunto_activo = conjunto


def conjunto_activo(user: User | None) -> Conjunto | None:
    """Conjunto operativo vigente del usuario (soporta `org_admin` sin mutar `user.conjunto_id`)."""
    if user is None:
        return None
    if getattr(user, "role", None) == ROLE_ORG_ADMIN:
        return getattr(user, "_conjunto_activo", None)
    return getattr(user, "conjunto", None)


def conjunto_activo_id(user: User | None) -> int | None:
    """ID del conjunto operativo vigente del usuario, o None si no tiene."""
    if user is None:
        return None
    if getattr(user, "role", None) == ROLE_ORG_ADMIN:
        return getattr(user, "_conjunto_activo_id", None)
    return getattr(user, "conjunto_id", None)


def es_admin_conjunto(user: User | None) -> bool:
    """True para `admin` local y para `org_admin` multi-conjunto."""
    return bool(user is not None and getattr(user, "role", None) in ROLES_ADMIN_CONJUNTO)


def exigir_conjunto(user: User) -> int:
    """Id del conjunto activo del usuario; 403 si no pertenece a un conjunto activo."""
    cid = conjunto_activo_id(user)
    if cid is None:
        raise HTTPException(403, "Tu cuenta no pertenece a un conjunto activo")
    conjunto = conjunto_activo(user)
    if conjunto is None or not conjunto.active:
        raise HTTPException(403, "Tu cuenta no pertenece a un conjunto activo")
    if user.role == ROLE_ORG_ADMIN and conjunto.organization_id != user.organization_id:
        raise HTTPException(403, "Tu cuenta no pertenece a un conjunto activo")
    return cid


def consulta_conjunto(db: Session, modelo, user: User):
    """Query del modelo ya acotada al conjunto activo del usuario."""
    return db.query(modelo).filter(modelo.conjunto_id == exigir_conjunto(user))


def objeto_conjunto(db: Session, modelo, user: User, **filtros):
    """Primera fila del conjunto activo que cumple los filtros, o None (los ajenos no existen)."""
    return consulta_conjunto(db, modelo, user).filter_by(**filtros).first()


def usuario_conjunto(db: Session, user_id: int, user: User) -> User:
    """Cuenta del mismo conjunto activo; 404 si es de otro o no existe."""
    objetivo = objeto_conjunto(db, User, user, id=user_id)
    if objetivo is None:
        raise HTTPException(404, "Usuario no encontrado")
    return objetivo
