import hashlib
import hmac
import logging
import os
import secrets
from typing import NoReturn

import bcrypt
from fastapi import Depends, HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app import i18n
from app.database import get_db
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_ADMIN,
    ROLE_ORG_ADMIN,
    ROLE_SUPERADMIN,
    Conjunto,
    Suscripcion,
    User,
)
from app.suscripciones import acceso_permitido
from app.tenancy import (
    CODIGO_RE,
    conjunto_activo,
    conjunto_activo_id,
    fijar_conjunto_activo,
)

_log = logging.getLogger("vie")

SESSION_COOKIE = "vie_session"
SESSION_MAX_AGE = 12 * 3600  # 12 horas
SECRET = os.environ.get("VIE_SECRET", "dev-secret-change-me")
_serializer = URLSafeTimedSerializer(SECRET, salt="vie-session-v1")

# Código de conjunto del último login correcto: se teclea una vez y el
# formulario lo recuerda. El query param de la URL siempre gana.
CONJUNTO_COOKIE = "vie_conjunto"
CONJUNTO_MAX_AGE = 365 * 24 * 3600

# Pre-autenticación 2FA: corta (5 min), no autoriza nada por sí sola
PRE2FA_COOKIE = "vie_pre2fa"
PRE2FA_MAX_AGE = 5 * 60
_pre2fa = URLSafeTimedSerializer(
    os.environ.get("VIE_SECRET", "dev-secret-change-me"), salt="vie-pre2fa-v1"
)


def enforce_admin_2fa() -> bool:
    """VIE_ENFORCE_ADMIN_2FA=0 lo desactiva (útil en tests). Por defecto exigido."""
    return os.environ.get("VIE_ENFORCE_ADMIN_2FA", "1") == "1"


def create_pre2fa(response, user_id: int, *, conjunto_activo_id: int | None = None) -> None:
    payload: dict[str, int] = {"uid": int(user_id)}
    if conjunto_activo_id is not None and int(conjunto_activo_id) > 0:
        payload["cid"] = int(conjunto_activo_id)
    response.set_cookie(
        PRE2FA_COOKIE,
        _pre2fa.dumps(payload),
        max_age=PRE2FA_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=os.environ.get("VIE_COOKIE_SECURE") == "1",
    )


def _read_pre2fa_payload(request: Request) -> dict | None:
    token = request.cookies.get(PRE2FA_COOKIE)
    if not token:
        return None
    try:
        datos = _pre2fa.loads(token, max_age=PRE2FA_MAX_AGE)
    except (BadSignature, TypeError, ValueError):
        return None
    return datos if isinstance(datos, dict) else None


def read_pre2fa(request: Request) -> int | None:
    datos = _read_pre2fa_payload(request)
    if not datos:
        return None
    try:
        return int(datos.get("uid"))
    except (TypeError, ValueError):
        return None


def read_pre2fa_cid(request: Request) -> int | None:
    datos = _read_pre2fa_payload(request)
    if not datos or datos.get("cid") is None:
        return None
    try:
        cid = int(datos.get("cid"))
    except (TypeError, ValueError):
        return None
    return cid if cid > 0 else None


def clear_pre2fa(response) -> None:
    response.delete_cookie(PRE2FA_COOKIE)


# Confirmación pública de compra (#386): cookie firmada y corta que acredita
# que el navegador llegó al pago confirmado sin exponer el checkout_token.
CONFIRMACION_COMPRA_COOKIE = "vie_confirmacion"
CONFIRMACION_COMPRA_MAX_AGE = 3600
_confirmacion_compra = URLSafeTimedSerializer(
    SECRET,
    salt="vie-confirmacion-compra-v1",
)


def create_confirmacion_compra(response, suscripcion_id: int) -> None:
    response.set_cookie(
        CONFIRMACION_COMPRA_COOKIE,
        _confirmacion_compra.dumps({"sid": int(suscripcion_id)}),
        max_age=CONFIRMACION_COMPRA_MAX_AGE,
        httponly=True,
        samesite="lax",
        path="/suscripcion",
        secure=os.environ.get("VIE_COOKIE_SECURE") == "1",
    )


def read_confirmacion_compra(request: Request) -> int | None:
    valor = request.cookies.get(CONFIRMACION_COMPRA_COOKIE)
    if not valor:
        return None
    try:
        datos = _confirmacion_compra.loads(
            valor, max_age=CONFIRMACION_COMPRA_MAX_AGE
        )
        suscripcion_id = int(datos.get("sid"))
    except (BadSignature, TypeError, ValueError):
        return None
    return suscripcion_id if suscripcion_id > 0 else None


def clear_confirmacion_compra(response) -> None:
    response.delete_cookie(CONFIRMACION_COMPRA_COOKIE, path="/suscripcion")


# Conveniencia de alta multi-conjunto (#475): cookie firmada corta sin PII que
# muestra únicamente `org.code` en `/suscripcion/estado/<token>` (nunca en
# `/suscripcion/confirmada` donde carga GTM).
ORG_ALTA_COOKIE = "vie_org_alta"
ORG_ALTA_MAX_AGE = 3600
_org_alta = URLSafeTimedSerializer(
    SECRET,
    salt="vie-org-alta-v1",
)


def create_org_alta_cookie(response, organization_id: int, org_code: str) -> None:
    codigo = (org_code or "").strip().lower()
    if not codigo or int(organization_id) <= 0:
        return
    response.set_cookie(
        ORG_ALTA_COOKIE,
        _org_alta.dumps({"oid": int(organization_id), "code": codigo}),
        max_age=ORG_ALTA_MAX_AGE,
        httponly=True,
        samesite="lax",
        path="/suscripcion",
        secure=os.environ.get("VIE_COOKIE_SECURE") == "1",
    )


def read_org_alta_cookie(request: Request) -> tuple[int, str] | None:
    valor = request.cookies.get(ORG_ALTA_COOKIE)
    if not valor:
        return None
    try:
        datos = _org_alta.loads(valor, max_age=ORG_ALTA_MAX_AGE)
        oid = int(datos.get("oid"))
        code = str(datos.get("code") or "").strip().lower()
    except (BadSignature, TypeError, ValueError):
        return None
    if oid <= 0 or not code:
        return None
    return oid, code


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode(), password_hash.encode())
    except ValueError:
        return False


def _version_sesion(user: User) -> str:
    """Huella de clave, rol, conjunto y organización: cambiarlos invalida cookies previas."""
    org_id = getattr(user, "organization_id", None) or 0
    datos = f"{user.password_hash}|{user.role}|{user.conjunto_id or 0}|{org_id}"
    return hmac.new(SECRET.encode(), datos.encode(), hashlib.sha256).hexdigest()[:16]


def _hash_sid(sid: str) -> str:
    """SHA-256 en hex del identificador de sesión; el valor en claro no se guarda."""
    return hashlib.sha256(sid.encode("utf-8")).hexdigest()


def codigo_conjunto_log(user: User) -> str:
    """Código de conjunto o de organización para los logs de sesión, sin PII adicional."""
    if user.role == ROLE_SUPERADMIN:
        return CODIGO_PLATAFORMA
    if user.role == ROLE_ORG_ADMIN:
        activo = conjunto_activo(user)
        if activo is not None:
            return activo.code
        try:
            org = user.organization
        except SQLAlchemyError:
            return f"org-{user.organization_id or 0}"
        return (org.code if org and org.code else f"org-{user.organization_id or 0}")
    if user.conjunto_id is None:
        return CODIGO_PLATAFORMA
    try:
        conjunto = user.conjunto
    except SQLAlchemyError:
        return "conjunto-desconocido"
    return conjunto.code if conjunto is not None else "conjunto-huerfano"


def cerrar_sesion_vigente(user: User) -> None:
    """Anula el hash de la sesión vigente de la cuenta (sin commit)."""
    user.sesion_hash = None


def create_session(response, user: User, *, conjunto_activo_id: int | None = None) -> None:
    """Prepara una sesión nueva y reemplaza el hash anterior de la cuenta (#407)."""
    usuario_id = user.id
    version = _version_sesion(user)
    sid = secrets.token_urlsafe(32)
    payload: dict = {"uid": usuario_id, "sv": version, "sid": sid}
    if user.role == ROLE_ORG_ADMIN and conjunto_activo_id is not None and int(conjunto_activo_id) > 0:
        payload["cid"] = int(conjunto_activo_id)
    response.set_cookie(
        SESSION_COOKIE,
        _serializer.dumps(payload),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=os.environ.get("VIE_COOKIE_SECURE") == "1",
    )
    user.sesion_hash = _hash_sid(sid)


def actualizar_conjunto_sesion(
    response, request: Request, user: User, nuevo_conjunto_id: int
) -> bool:
    """Re-firma la cookie de sesión de un `org_admin` con el nuevo `cid` preservando `sid`.

    Mantiene intacto `user.sesion_hash` para que cambiar de conjunto nunca
    dispare un falso aviso de sesión reemplazada (#407).
    """
    token = request.cookies.get(SESSION_COOKIE)
    if not token or user.role != ROLE_ORG_ADMIN:
        return False
    try:
        data = _serializer.loads(token, max_age=SESSION_MAX_AGE)
    except BadSignature:
        return False
    if not isinstance(data, dict):
        return False
    sid = data.get("sid")
    if not isinstance(sid, str) or not sid:
        return False
    payload = {
        "uid": user.id,
        "sv": _version_sesion(user),
        "sid": sid,
        "cid": int(nuevo_conjunto_id),
    }
    response.set_cookie(
        SESSION_COOKIE,
        _serializer.dumps(payload),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=os.environ.get("VIE_COOKIE_SECURE") == "1",
    )
    return True


def destroy_session(response) -> None:
    response.delete_cookie(SESSION_COOKIE)


def recordar_conjunto(response, codigo: str) -> None:
    """Recuerda el código para el próximo login; el logout no lo borra."""
    valor = (codigo or "").strip().lower()
    if not CODIGO_RE.fullmatch(valor):
        return
    response.set_cookie(
        CONJUNTO_COOKIE,
        valor,
        max_age=CONJUNTO_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=os.environ.get("VIE_COOKIE_SECURE") == "1",
    )


def leer_conjunto(request: Request) -> str:
    """Código del último login correcto ("" si nunca entró desde este navegador)."""
    valor = (request.cookies.get(CONJUNTO_COOKIE) or "").strip().lower()
    return valor if CODIGO_RE.fullmatch(valor) else ""


# Plataforma: última organización y conjunto abiertos. Solo ids numéricos; el
# query param de la URL siempre gana y un id que ya no existe se ignora al leerlo.
PLATAFORMA_ORG_COOKIE = "vie_plataforma_org"
PLATAFORMA_CONJUNTO_COOKIE = "vie_plataforma_conjunto"
PLATAFORMA_MAX_AGE = 365 * 24 * 3600


def recordar_plataforma(response, org_id: int | None, conjunto_id: int | None) -> None:
    """Guarda los ids ya validados de la última visita a /plataforma."""
    for nombre, valor in (
        (PLATAFORMA_ORG_COOKIE, org_id),
        (PLATAFORMA_CONJUNTO_COOKIE, conjunto_id),
    ):
        if valor is None or valor <= 0:
            continue
        response.set_cookie(
            nombre,
            str(valor),
            max_age=PLATAFORMA_MAX_AGE,
            httponly=True,
            samesite="lax",
            secure=os.environ.get("VIE_COOKIE_SECURE") == "1",
        )


def leer_id_plataforma(request: Request, nombre: str) -> int | None:
    """Id de una cookie de plataforma; None si falta o no es un entero positivo."""
    valor = (request.cookies.get(nombre) or "").strip()
    if not (valor.isascii() and valor.isdigit()):
        return None
    numero = int(valor)
    return numero if numero > 0 else None


def etiqueta_totp(user: User) -> str:
    """Cuenta de la app de autenticación: usuario@conjunto o usuario@<org.code>."""
    if user.role == ROLE_SUPERADMIN:
        return f"{user.username}@{CODIGO_PLATAFORMA}"
    if user.role == ROLE_ORG_ADMIN:
        org = getattr(user, "organization", None)
        codigo_org = (
            org.code if org is not None and org.code else f"org-{user.organization_id or 0}"
        )
        return f"{user.username}@{codigo_org}"
    if user.conjunto_id is None:
        return f"{user.username}@{CODIGO_PLATAFORMA}"
    conjunto = user.conjunto
    codigo = conjunto.code if conjunto is not None else f"conjunto-{user.conjunto_id}"
    return f"{user.username}@{codigo}"


# Clasificación del resultado de validar la cookie de sesión (#407).
SESION_VALIDA = "valida"
SESION_AUSENTE = "ausente"
SESION_FIRMA_INVALIDA = "firma_invalida"
SESION_USUARIO_INVALIDO = "usuario_invalido"
SESION_CONJUNTO_INVALIDO = "conjunto_invalido"
SESION_VERSION_INVALIDA = "version_invalida"
SESION_LEGADA = "cookie_legada"
SESION_HASH_NULO = "hash_nulo"
SESION_REEMPLAZADA = "reemplazada"


def _rechazar_sesion(request: Request, motivo: str) -> None:
    request.state.sesion_motivo = motivo
    return None


def es_sesion_reemplazada(request: Request) -> bool:
    return getattr(request.state, "sesion_motivo", None) == SESION_REEMPLAZADA


def lanzar_401_sesion(request: Request) -> NoReturn:
    if es_sesion_reemplazada(request):
        raise HTTPException(
            status_code=401,
            detail=i18n.tr(request, "error.api.sesion_reemplazada"),
            headers={"X-Vie-Error": "sesion_reemplazada"},
        )
    raise HTTPException(
        status_code=401,
        detail=i18n.tr(request, "error.api.no_autenticado"),
    )


def _resolver_conjunto_org_admin(
    db: Session, user: User, cid_cookie: int | None, request: Request
) -> Conjunto | None:
    """Valida en BD el conjunto activo del `org_admin` estrictamente dentro de su organización."""
    base_q = (
        db.query(Conjunto)
        .options(
            joinedload(Conjunto.organization),
            joinedload(Conjunto.suscripcion).joinedload(Suscripcion.prueba),
        )
        .filter(
            Conjunto.organization_id == user.organization_id,
            Conjunto.active.is_(True),
        )
    )
    elegido = None
    if isinstance(cid_cookie, int) and cid_cookie > 0:
        elegido = base_q.filter(Conjunto.id == cid_cookie).first()
    if elegido is None:
        elegido = base_q.order_by(Conjunto.id.asc()).first()
        if cid_cookie is not None and elegido is not None:
            request.state.conjunto_reasignado = True
    return elegido


def current_user_or_none(request: Request, db: Session) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return _rechazar_sesion(request, SESION_AUSENTE)
    try:
        data = _serializer.loads(token, max_age=SESSION_MAX_AGE)
    except BadSignature:
        return _rechazar_sesion(request, SESION_FIRMA_INVALIDA)
    if not isinstance(data, dict):
        return _rechazar_sesion(request, SESION_FIRMA_INVALIDA)
    user = (
        db.query(User)
        .options(
            joinedload(User.organization),
            joinedload(User.conjunto)
            .joinedload(Conjunto.suscripcion)
            .joinedload(Suscripcion.prueba),
        )
        .filter(User.id == data.get("uid"))
        .first()
    )
    if user is None or not user.active:
        return _rechazar_sesion(request, SESION_USUARIO_INVALIDO)

    if user.role == ROLE_SUPERADMIN:
        if user.conjunto_id is not None:
            return _rechazar_sesion(request, SESION_CONJUNTO_INVALIDO)
    elif user.role == ROLE_ORG_ADMIN:
        if (
            user.conjunto_id is not None
            or user.organization_id is None
            or user.organization is None
        ):
            return _rechazar_sesion(request, SESION_CONJUNTO_INVALIDO)
    elif user.conjunto_id is None:
        return _rechazar_sesion(request, SESION_CONJUNTO_INVALIDO)
    elif user.conjunto is None:
        _log.warning(
            "sesion_conjunto_huerfano usuario=%s conjunto=%s",
            user.username,
            codigo_conjunto_log(user),
        )
        return _rechazar_sesion(request, SESION_CONJUNTO_INVALIDO)
    elif not user.conjunto.active:
        _log.info(
            "sesion_conjunto_inactivo usuario=%s conjunto=%s",
            user.username,
            codigo_conjunto_log(user),
        )
        return _rechazar_sesion(request, SESION_CONJUNTO_INVALIDO)

    version = data.get("sv")
    if not isinstance(version, str) or not hmac.compare_digest(
        version, _version_sesion(user)
    ):
        return _rechazar_sesion(request, SESION_VERSION_INVALIDA)
    sid = data.get("sid")
    if not isinstance(sid, str) or not sid:
        return _rechazar_sesion(request, SESION_LEGADA)
    if not isinstance(user.sesion_hash, str) or not user.sesion_hash:
        return _rechazar_sesion(request, SESION_HASH_NULO)
    if not hmac.compare_digest(_hash_sid(sid), user.sesion_hash):
        return _rechazar_sesion(request, SESION_REEMPLAZADA)

    if user.role == ROLE_ORG_ADMIN:
        cid_raw = data.get("cid")
        cid_val = int(cid_raw) if isinstance(cid_raw, int) and cid_raw > 0 else None
        activo = _resolver_conjunto_org_admin(db, user, cid_val, request)
        fijar_conjunto_activo(user, activo)

    request.state.sesion_motivo = SESION_VALIDA
    return user


def invalidar_sesion_actual(request: Request, db: Session) -> bool:
    """Cierra la sesión vigente de la cookie si coincide con la de la cuenta."""
    user = current_user_or_none(request, db)
    if user is None or not user.sesion_hash:
        return False
    nombre = user.username
    codigo = codigo_conjunto_log(user)
    hash_actual = user.sesion_hash
    borrados = (
        db.query(User)
        .filter(User.id == user.id, User.sesion_hash == hash_actual)
        .update({User.sesion_hash: None}, synchronize_session="fetch")
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        _log.warning("sesion_invalidacion_fallo usuario=%s conjunto=%s", nombre, codigo)
        raise
    if borrados:
        _log.info("sesion_invalidada usuario=%s conjunto=%s", nombre, codigo)
        return True
    return False


def _suscripcion_bloqueada(user: User, *, permitir_vencida: bool = False) -> bool:
    """Indica si el conjunto activo del usuario debe quedar bloqueado por impago."""
    if permitir_vencida or user.role == ROLE_SUPERADMIN:
        return False
    conjunto = conjunto_activo(user)
    if conjunto is None:
        return False
    return not acceso_permitido(conjunto)


def _rol_permitido(user: User, roles: tuple[str, ...], *, solo_admin_local: bool = False) -> bool:
    if not roles:
        return True
    if user.role in roles:
        return True
    if not solo_admin_local and ROLE_ADMIN in roles and user.role == ROLE_ORG_ADMIN:
        return True
    return False


def _validar_conjunto_cabecera_multipestana(request: Request, user: User) -> None:
    """Protege a `org_admin` contra mutaciones en una pestaña con conjunto desactualizado."""
    if user.role != ROLE_ORG_ADMIN:
        return
    if request.method.upper() not in ("POST", "PUT", "PATCH", "DELETE"):
        return
    esperado_raw = (request.headers.get("x-vie-conjunto-id") or "").strip()
    if not esperado_raw:
        return
    if not (esperado_raw.isascii() and esperado_raw.isdigit()):
        raise HTTPException(409, "error.org.conjunto_cambiado_otra_pestana")
    actual = conjunto_activo_id(user)
    if actual is None or int(esperado_raw) != int(actual):
        raise HTTPException(
            409,
            "error.org.conjunto_cambiado_otra_pestana",
            headers={"X-Vie-Error": "conjunto_cambiado"},
        )


def require_developer_api():
    def dep(request: Request, db: Session = Depends(get_db)) -> User:
        user = current_user_or_none(request, db)
        if user is None:
            lanzar_401_sesion(request)
        if not user.developer_mode:
            raise HTTPException(status_code=403, detail="No autorizado")
        return user

    return dep


def require_developer_page():
    def dep(request: Request, db: Session = Depends(get_db)) -> User:
        user = current_user_or_none(request, db)
        if user is None:
            raise LoginRequired
        if not user.developer_mode:
            raise PageForbidden(user)
        return user

    return dep


def require_api(
    *roles,
    permitir_vencida: bool = False,
    permitir_sin_conjunto: bool = False,
    solo_admin_local: bool = False,
):
    """Dependencia para endpoints JSON: 401 sin sesión, 403 sin el rol, 409 en conflicto de pestaña."""

    def dep(request: Request, db: Session = Depends(get_db)) -> User:
        user = current_user_or_none(request, db)
        if user is None:
            lanzar_401_sesion(request)
        if not _rol_permitido(user, roles, solo_admin_local=solo_admin_local):
            raise HTTPException(status_code=403, detail="No autorizado")
        if (
            user.role == ROLE_ORG_ADMIN
            and not permitir_sin_conjunto
            and conjunto_activo_id(user) is None
        ):
            raise HTTPException(
                status_code=403,
                detail="error.org.sin_conjuntos_activos",
            )
        if not permitir_sin_conjunto:
            _validar_conjunto_cabecera_multipestana(request, user)
        if _suscripcion_bloqueada(user, permitir_vencida=permitir_vencida):
            raise HTTPException(status_code=402, detail="suscripcion.error.vencida")
        return user

    return dep


class LoginRequired(Exception):
    pass


class PageForbidden(Exception):
    def __init__(self, user: User):
        self.user = user


class SuscripcionVencida(Exception):
    """El Conjunto tiene una suscripción vencida y la ruta no es de gestión."""

    def __init__(self, user: User):
        self.user = user


class SinConjuntoActivo(Exception):
    """La organización del `org_admin` no tiene ningún conjunto activo."""

    def __init__(self, user: User):
        self.user = user


def require_page(
    *roles,
    permitir_vencida: bool = False,
    permitir_sin_conjunto: bool = False,
    solo_admin_local: bool = False,
):
    """Dependencia para páginas HTML: redirige a /login, /org/sin-conjuntos o muestra 403."""

    def dep(request: Request, db: Session = Depends(get_db)) -> User:
        user = current_user_or_none(request, db)
        if user is None:
            raise LoginRequired
        if not _rol_permitido(user, roles, solo_admin_local=solo_admin_local):
            raise PageForbidden(user)
        if (
            user.role == ROLE_ORG_ADMIN
            and not permitir_sin_conjunto
            and conjunto_activo_id(user) is None
        ):
            raise SinConjuntoActivo(user)
        if _suscripcion_bloqueada(user, permitir_vencida=permitir_vencida):
            raise SuscripcionVencida(user)
        return user

    return dep
