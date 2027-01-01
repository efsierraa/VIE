"""Consultas paginadas, acotadas y búsqueda remota del catálogo de /plataforma (#460).

Todas las consultas operan con LIMIT o lotes IN <= 500 (paridad SQLite y
PostgreSQL) y evitan el descifrado masivo de PII: los administradores se buscan
únicamente por igualdad exacta sobre `User.username_hash`.
"""

from __future__ import annotations

import unicodedata

from sqlalchemy import and_, exists, func, or_
from sqlalchemy.orm import Session

from app import paises, pii
from app.models import Conjunto, Invitation, Organization, User
from app.utils import utcnow

ORGS_POR_PAGINA = 25
CONJUNTOS_POR_PAGINA = 20
MAX_BUSQUEDA_REMOTA = 20
MAX_LARGO_CONSULTA = 120
MAX_TOKENS_CONSULTA = 12
LOTE_IN = 500
ORDENES_VALIDOS = ("nombre", "pendientes", "conjuntos")

# Mapeo acentuado -> ASCII minúscula para coincidencias SQL en SQLite y PostgreSQL
# sin extensiones ni migraciones. Conserva «ß» intacta igual que _texto_busqueda().
_REEMPLAZOS_ACENTOS: tuple[tuple[str, str], ...] = (
    ("Á", "a"),
    ("á", "a"),
    ("À", "a"),
    ("à", "a"),
    ("Â", "a"),
    ("â", "a"),
    ("Ã", "a"),
    ("ã", "a"),
    ("É", "e"),
    ("é", "e"),
    ("È", "e"),
    ("è", "e"),
    ("Ê", "e"),
    ("ê", "e"),
    ("Ë", "e"),
    ("ë", "e"),
    ("Í", "i"),
    ("í", "i"),
    ("Ì", "i"),
    ("ì", "i"),
    ("Î", "i"),
    ("î", "i"),
    ("Ï", "i"),
    ("ï", "i"),
    ("Ó", "o"),
    ("ó", "o"),
    ("Ò", "o"),
    ("ò", "o"),
    ("Ô", "o"),
    ("ô", "o"),
    ("Õ", "o"),
    ("õ", "o"),
    ("Ú", "u"),
    ("ú", "u"),
    ("Ù", "u"),
    ("ù", "u"),
    ("Û", "u"),
    ("û", "u"),
    ("Ü", "u"),
    ("ü", "u"),
    ("Ñ", "n"),
    ("ñ", "n"),
    ("Ç", "c"),
    ("ç", "c"),
)


def limpiar_consulta(texto: str | None) -> str:
    """Colapsa espacios y acota el largo de búsqueda para evitar consultas abusivas."""
    return " ".join((texto or "").split())[:MAX_LARGO_CONSULTA]


def normalizar_consulta(texto: str | None) -> str:
    """NFKD sin marcas diacríticas en minúsculas (conserva «ß» sin casefold)."""
    limpio = limpiar_consulta(texto)
    if not limpio:
        return ""
    return "".join(
        c
        for c in unicodedata.normalize("NFKD", limpio)
        if not unicodedata.combining(c)
    ).lower()


def normalizar_orden(orden: str | None) -> str:
    valor = (orden or "").strip().lower()
    return valor if valor in ORDENES_VALIDOS else "nombre"


def es_verdadero_query(valor: str | None) -> bool:
    return (valor or "").strip().lower() in ("1", "true", "on", "si", "sí")


def escapar_like(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _expr_normalizada(columna):
    """Expresión SQL en minúsculas sin acentos (compatible con SQLite y PostgreSQL)."""
    expr = func.lower(columna)
    for origen, destino in _REEMPLAZOS_ACENTOS:
        expr = func.replace(expr, origen, destino)
    return expr


def _paises_coincidentes(consulta_norm: str) -> list[str]:
    if not consulta_norm:
        return []
    codigos: list[str] = []
    for opcion in paises.opciones_pais():
        codigo = str(opcion.get("codigo") or "").strip().upper()
        etiqueta = normalizar_consulta(str(opcion.get("etiqueta") or ""))
        if codigo and (
            consulta_norm in codigo.lower()
            or (etiqueta and consulta_norm in etiqueta)
        ):
            codigos.append(codigo)
    return codigos


def _tokens_consulta(consulta_norm: str) -> list[str]:
    return [t for t in consulta_norm.split(" ") if t][:MAX_TOKENS_CONSULTA]


def _coincide_todos_tokens(expr, tokens: list[str]):
    return and_(*(expr.like(f"%{escapar_like(t)}%", escape="\\") for t in tokens))


def _invitaciones_por_usuarios(db: Session, ids_admin: list[int]) -> dict[int, Invitation]:
    """Carga invitaciones en lotes <= 500; si existen varias, conserva la más reciente por id."""
    resultado: dict[int, Invitation] = {}
    for inicio in range(0, len(ids_admin), LOTE_IN):
        lote = ids_admin[inicio : inicio + LOTE_IN]
        for inv in (
            db.query(Invitation)
            .filter(Invitation.user_id.in_(lote))
            .order_by(Invitation.id.asc())
            .all()
        ):
            resultado[inv.user_id] = inv
    return resultado


def totales_globales(db: Session, *, ahora=None) -> dict[str, int]:
    """Totales globales del catálogo con 3 conteos SQL escalares."""
    marca_tiempo = ahora or utcnow()
    n_orgs = db.query(func.count(Organization.id)).scalar() or 0
    n_conjuntos = db.query(func.count(Conjunto.id)).scalar() or 0
    n_pendientes = (
        db.query(func.count(Invitation.id))
        .join(User, Invitation.user_id == User.id)
        .filter(
            User.role == "admin",
            User.conjunto_id.isnot(None),
            Invitation.used_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > marca_tiempo,
        )
        .scalar()
        or 0
    )
    return {
        "organizaciones": int(n_orgs),
        "conjuntos": int(n_conjuntos),
        "pendientes": int(n_pendientes),
    }


def _subconsultas_conteos(db: Session, ahora):
    sq_conjuntos = (
        db.query(
            Conjunto.organization_id.label("org_id"),
            func.count(Conjunto.id).label("n_conjuntos"),
        )
        .group_by(Conjunto.organization_id)
        .subquery()
    )
    sq_admins = (
        db.query(
            Conjunto.organization_id.label("org_id"),
            func.count(User.id).label("n_admins"),
        )
        .join(User, User.conjunto_id == Conjunto.id)
        .filter(User.role == "admin")
        .group_by(Conjunto.organization_id)
        .subquery()
    )
    sq_pendientes = (
        db.query(
            Conjunto.organization_id.label("org_id"),
            func.count(Invitation.id).label("n_pendientes"),
        )
        .join(User, User.conjunto_id == Conjunto.id)
        .join(Invitation, Invitation.user_id == User.id)
        .filter(
            User.role == "admin",
            Invitation.used_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > ahora,
        )
        .group_by(Conjunto.organization_id)
        .subquery()
    )
    return sq_conjuntos, sq_admins, sq_pendientes


def resumen_organizacion(
    db: Session, organization_id: int, *, ahora=None
) -> dict | None:
    """Resumen agregado de una organización concreta (O(1) por PK)."""
    org = db.get(Organization, organization_id)
    if org is None:
        return None
    marca_tiempo = ahora or utcnow()
    n_conjuntos = (
        db.query(func.count(Conjunto.id))
        .filter(Conjunto.organization_id == org.id)
        .scalar()
        or 0
    )
    n_admins = (
        db.query(func.count(User.id))
        .join(Conjunto, User.conjunto_id == Conjunto.id)
        .filter(Conjunto.organization_id == org.id, User.role == "admin")
        .scalar()
        or 0
    )
    n_pendientes = (
        db.query(func.count(Invitation.id))
        .join(User, Invitation.user_id == User.id)
        .join(Conjunto, User.conjunto_id == Conjunto.id)
        .filter(
            Conjunto.organization_id == org.id,
            User.role == "admin",
            Invitation.used_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > marca_tiempo,
        )
        .scalar()
        or 0
    )
    return {
        "o": org,
        "n_conjuntos": int(n_conjuntos),
        "n_admins": int(n_admins),
        "n_pendientes": int(n_pendientes),
        "buscar": normalizar_consulta(org.name),
    }


def listar_organizaciones_paginadas(
    db: Session,
    *,
    q: str | None = None,
    solo_pendientes: bool = False,
    orden: str | None = "nombre",
    pagina: int = 1,
    por_pagina: int = ORGS_POR_PAGINA,
    ahora=None,
) -> dict:
    """Consulta paginada de organizaciones con conteos SQL y búsqueda sin descifrar PII."""
    marca_tiempo = ahora or utcnow()
    pagina_segura = max(int(pagina or 1), 1)
    q_limpio = limpiar_consulta(q)
    q_norm = normalizar_consulta(q_limpio)
    orden_seguro = normalizar_orden(orden)

    totales = totales_globales(db, ahora=marca_tiempo)
    sq_conjuntos, sq_admins, sq_pendientes = _subconsultas_conteos(db, marca_tiempo)

    col_conjuntos = func.coalesce(sq_conjuntos.c.n_conjuntos, 0)
    col_admins = func.coalesce(sq_admins.c.n_admins, 0)
    col_pendientes = func.coalesce(sq_pendientes.c.n_pendientes, 0)

    consulta = (
        db.query(
            Organization,
            col_conjuntos.label("n_conjuntos"),
            col_admins.label("n_admins"),
            col_pendientes.label("n_pendientes"),
        )
        .outerjoin(sq_conjuntos, sq_conjuntos.c.org_id == Organization.id)
        .outerjoin(sq_admins, sq_admins.c.org_id == Organization.id)
        .outerjoin(sq_pendientes, sq_pendientes.c.org_id == Organization.id)
    )

    if q_norm:
        tokens = _tokens_consulta(q_norm)
        expr_org = _expr_normalizada(Organization.name)
        expr_con_nombre = _expr_normalizada(Conjunto.name)
        expr_con_codigo = _expr_normalizada(Conjunto.code)
        condiciones_org = [_coincide_todos_tokens(expr_org, tokens)]
        condiciones_conjunto = [
            _coincide_todos_tokens(expr_con_nombre, tokens),
            _coincide_todos_tokens(expr_con_codigo, tokens),
        ]
        codigos_pais = _paises_coincidentes(q_norm)
        if codigos_pais:
            condiciones_conjunto.append(Conjunto.pais.in_(codigos_pais))
        condiciones_org.append(
            exists().where(
                Conjunto.organization_id == Organization.id,
                or_(*condiciones_conjunto),
            )
        )
        # Búsqueda de administrador únicamente por igualdad exacta vía PiiUsername
        # (consulta User.username_hash para clave vigente y previa en rotación sin descifrar PII).
        if q_limpio:
            condiciones_org.append(
                exists().where(
                    Conjunto.organization_id == Organization.id,
                    User.conjunto_id == Conjunto.id,
                    User.role == "admin",
                    User.username == q_limpio,
                )
            )
        consulta = consulta.filter(or_(*condiciones_org))

    if solo_pendientes:
        consulta = consulta.filter(col_pendientes > 0)

    hay_filtro = bool(q_norm or solo_pendientes)
    total_filtradas = (
        int(consulta.with_entities(func.count(Organization.id)).scalar() or 0)
        if hay_filtro
        else totales["organizaciones"]
    )

    if orden_seguro == "pendientes":
        consulta = consulta.order_by(
            col_pendientes.desc(), func.lower(Organization.name), Organization.id
        )
    elif orden_seguro == "conjuntos":
        consulta = consulta.order_by(
            col_conjuntos.desc(), func.lower(Organization.name), Organization.id
        )
    else:
        consulta = consulta.order_by(func.lower(Organization.name), Organization.id)

    filas = (
        consulta.offset((pagina_segura - 1) * por_pagina)
        .limit(por_pagina + 1)
        .all()
    )
    hay_anterior = pagina_segura > 1
    hay_siguiente = len(filas) > por_pagina
    items = [
        {
            "o": fila_org,
            "n_conjuntos": int(n_conjuntos or 0),
            "n_admins": int(n_admins or 0),
            "n_pendientes": int(n_pendientes or 0),
            "buscar": normalizar_consulta(fila_org.name),
        }
        for fila_org, n_conjuntos, n_admins, n_pendientes in filas[:por_pagina]
    ]
    return {
        "items": items,
        "totales": totales,
        "total_filtradas": total_filtradas,
        "pagina": pagina_segura,
        "por_pagina": por_pagina,
        "hay_anterior": hay_anterior,
        "hay_siguiente": hay_siguiente,
        "q": q_limpio,
        "solo_pendientes": bool(solo_pendientes),
        "orden": orden_seguro,
        "hay_filtro": hay_filtro,
    }


def cargar_conjuntos_con_admins(
    db: Session,
    org_ids: list[int],
    *,
    ahora=None,
    perfil_traducido_fn,
    texto_busqueda_fn,
) -> dict[int, list[dict]]:
    """Carga conjuntos, admins e invitaciones solo para los org_ids solicitados (lotes <= 500)."""
    ids_unicos = list(dict.fromkeys(org_ids))
    if not ids_unicos:
        return {}
    marca_tiempo = ahora or utcnow()
    conjuntos: list[Conjunto] = []
    for inicio in range(0, len(ids_unicos), LOTE_IN):
        lote = ids_unicos[inicio : inicio + LOTE_IN]
        conjuntos.extend(
            db.query(Conjunto)
            .filter(Conjunto.organization_id.in_(lote))
            .order_by(Conjunto.name, Conjunto.id)
            .all()
        )
    conjuntos.sort(key=lambda c: (normalizar_consulta(c.name), c.id))
    ids_conjunto = [c.id for c in conjuntos]
    cuentas_admin: list[User] = []
    for inicio in range(0, len(ids_conjunto), LOTE_IN):
        lote = ids_conjunto[inicio : inicio + LOTE_IN]
        cuentas_admin.extend(
            db.query(User)
            .filter(User.role == "admin", User.conjunto_id.in_(lote))
            .all()
        )
    cuentas_admin.sort(key=lambda u: pii.normalizar_busqueda(u.username))
    admins_por_conjunto: dict[int, list[User]] = {}
    for cuenta in cuentas_admin:
        admins_por_conjunto.setdefault(cuenta.conjunto_id, []).append(cuenta)
    invitaciones = _invitaciones_por_usuarios(db, [u.id for u in cuentas_admin])

    por_org: dict[int, list[dict]] = {}
    for fila_conjunto in conjuntos:
        pendientes = []
        for cuenta in admins_por_conjunto.get(fila_conjunto.id, []):
            inv = invitaciones.get(cuenta.id)
            viva = inv is not None and inv.used_at is None and inv.revoked_at is None
            pendientes.append(
                {
                    "u": cuenta,
                    "invitacion": inv,
                    "pendiente": viva and inv.expires_at > marca_tiempo,
                    "vencida": viva and inv.expires_at <= marca_tiempo,
                    "revocada": bool(
                        inv is not None
                        and inv.used_at is None
                        and inv.revoked_at is not None
                    ),
                }
            )
        perfil_conjunto = perfil_traducido_fn(fila_conjunto.pais)
        n_pendientes = sum(1 for item in pendientes if item["pendiente"])
        por_org.setdefault(fila_conjunto.organization_id, []).append(
            {
                "c": fila_conjunto,
                "admins": pendientes,
                "perfil": perfil_conjunto,
                "n_admins": len(pendientes),
                "n_pendientes": n_pendientes,
                "buscar": texto_busqueda_fn(
                    fila_conjunto.name,
                    fila_conjunto.code,
                    perfil_conjunto.nombre,
                    perfil_conjunto.codigo,
                    *(item["u"].username for item in pendientes),
                ),
            }
        )
    return por_org


def listar_conjuntos_organizacion_paginados(
    db: Session,
    organization_id: int,
    *,
    q: str | None = None,
    solo_pendientes: bool = False,
    pagina: int = 1,
    por_pagina: int = CONJUNTOS_POR_PAGINA,
    conjunto_recomendado_id: int | None = None,
    ahora=None,
    perfil_traducido_fn,
    texto_busqueda_fn,
) -> dict:
    """Lista paginada de conjuntos de una organización con admins e invitaciones en lotes."""
    marca_tiempo = ahora or utcnow()
    pagina_segura = max(int(pagina or 1), 1)
    q_limpio = limpiar_consulta(q)
    q_norm = normalizar_consulta(q_limpio)

    consulta = db.query(Conjunto).filter(Conjunto.organization_id == organization_id)
    if q_norm:
        tokens = _tokens_consulta(q_norm)
        condiciones = [
            _coincide_todos_tokens(_expr_normalizada(Conjunto.name), tokens),
            _coincide_todos_tokens(_expr_normalizada(Conjunto.code), tokens),
        ]
        codigos_pais = _paises_coincidentes(q_norm)
        if codigos_pais:
            condiciones.append(Conjunto.pais.in_(codigos_pais))
        if q_limpio:
            condiciones.append(
                exists().where(
                    User.conjunto_id == Conjunto.id,
                    User.role == "admin",
                    User.username == q_limpio,
                )
            )
        consulta = consulta.filter(or_(*condiciones))

    if solo_pendientes:
        consulta = consulta.filter(
            exists().where(
                User.conjunto_id == Conjunto.id,
                User.role == "admin",
                Invitation.user_id == User.id,
                Invitation.used_at.is_(None),
                Invitation.revoked_at.is_(None),
                Invitation.expires_at > marca_tiempo,
            )
        )

    hay_filtro = bool(q_norm or solo_pendientes)
    total_filtrados = int(consulta.with_entities(func.count(Conjunto.id)).scalar() or 0)
    filas = (
        consulta.order_by(func.lower(Conjunto.name), Conjunto.id)
        .offset((pagina_segura - 1) * por_pagina)
        .limit(por_pagina + 1)
        .all()
    )
    hay_anterior = pagina_segura > 1
    hay_siguiente = len(filas) > por_pagina
    conjuntos_pagina = list(filas[:por_pagina])

    if (
        conjunto_recomendado_id is not None
        and not hay_filtro
        and pagina_segura == 1
        and all(c.id != conjunto_recomendado_id for c in conjuntos_pagina)
    ):
        rec = db.get(Conjunto, conjunto_recomendado_id)
        if rec is not None and rec.organization_id == organization_id:
            conjuntos_pagina.insert(0, rec)

    ids_conjunto = [c.id for c in conjuntos_pagina]
    cuentas_admin: list[User] = []
    for inicio in range(0, len(ids_conjunto), LOTE_IN):
        lote = ids_conjunto[inicio : inicio + LOTE_IN]
        cuentas_admin.extend(
            db.query(User)
            .filter(User.role == "admin", User.conjunto_id.in_(lote))
            .all()
        )
    cuentas_admin.sort(key=lambda u: pii.normalizar_busqueda(u.username))
    admins_por_conjunto: dict[int, list[User]] = {}
    for cuenta in cuentas_admin:
        admins_por_conjunto.setdefault(cuenta.conjunto_id, []).append(cuenta)
    invitaciones = _invitaciones_por_usuarios(db, [u.id for u in cuentas_admin])

    items = []
    for fila_conjunto in conjuntos_pagina:
        pendientes = []
        for cuenta in admins_por_conjunto.get(fila_conjunto.id, []):
            inv = invitaciones.get(cuenta.id)
            viva = inv is not None and inv.used_at is None and inv.revoked_at is None
            pendientes.append(
                {
                    "u": cuenta,
                    "invitacion": inv,
                    "pendiente": viva and inv.expires_at > marca_tiempo,
                    "vencida": viva and inv.expires_at <= marca_tiempo,
                    "revocada": bool(
                        inv is not None
                        and inv.used_at is None
                        and inv.revoked_at is not None
                    ),
                }
            )
        perfil_conjunto = perfil_traducido_fn(fila_conjunto.pais)
        items.append(
            {
                "c": fila_conjunto,
                "admins": pendientes,
                "perfil": perfil_conjunto,
                "n_admins": len(pendientes),
                "n_pendientes": sum(1 for item in pendientes if item["pendiente"]),
                "buscar": texto_busqueda_fn(
                    fila_conjunto.name,
                    fila_conjunto.code,
                    perfil_conjunto.nombre,
                    perfil_conjunto.codigo,
                    *(item["u"].username for item in pendientes),
                ),
            }
        )

    return {
        "items": items,
        "total_filtrados": total_filtrados,
        "pagina": pagina_segura,
        "hay_anterior": hay_anterior,
        "hay_siguiente": hay_siguiente,
        "q": q_limpio,
        "solo_pendientes": bool(solo_pendientes),
        "hay_filtro": hay_filtro,
    }


def buscar_organizaciones_remoto(
    db: Session, q: str | None = "", *, limite: int = MAX_BUSQUEDA_REMOTA
) -> list[dict]:
    """Búsqueda acotada (LIMIT 20) para combobox remoto; sin PII."""
    tope = max(1, min(int(limite), MAX_BUSQUEDA_REMOTA))
    q_norm = normalizar_consulta(q)
    consulta = db.query(Organization.id, Organization.name)
    if q_norm:
        tokens = _tokens_consulta(q_norm)
        consulta = consulta.filter(
            _coincide_todos_tokens(_expr_normalizada(Organization.name), tokens)
        )
    filas = (
        consulta.order_by(func.lower(Organization.name), Organization.id)
        .limit(tope)
        .all()
    )
    return [{"id": int(org_id), "name": nombre} for org_id, nombre in filas]


def buscar_conjuntos_remoto(
    db: Session, q: str | None = "", *, limite: int = MAX_BUSQUEDA_REMOTA
) -> list[dict]:
    """Búsqueda acotada (LIMIT 20) de conjuntos por nombre, código u organización; sin PII."""
    tope = max(1, min(int(limite), MAX_BUSQUEDA_REMOTA))
    q_norm = normalizar_consulta(q)
    consulta = db.query(
        Conjunto.id,
        Conjunto.name,
        Conjunto.code,
        Organization.name.label("organization_name"),
    ).join(Organization, Conjunto.organization_id == Organization.id)
    if q_norm:
        tokens = _tokens_consulta(q_norm)
        expr_c_nombre = _expr_normalizada(Conjunto.name)
        expr_c_codigo = _expr_normalizada(Conjunto.code)
        expr_o_nombre = _expr_normalizada(Organization.name)
        consulta = consulta.filter(
            and_(
                *(
                    or_(
                        expr_c_nombre.like(f"%{escapar_like(t)}%", escape="\\"),
                        expr_c_codigo.like(f"%{escapar_like(t)}%", escape="\\"),
                        expr_o_nombre.like(f"%{escapar_like(t)}%", escape="\\"),
                    )
                    for t in tokens
                )
            )
        )
    filas = (
        consulta.order_by(func.lower(Conjunto.name), Conjunto.id).limit(tope).all()
    )
    return [
        {
            "id": int(conjunto_id),
            "name": nombre,
            "code": codigo,
            "organization_name": org_nombre,
        }
        for conjunto_id, nombre, codigo, org_nombre in filas
    ]
