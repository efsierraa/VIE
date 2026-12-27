import hashlib
import hmac
import logging
import os

import bcrypt
from fastapi import Depends, HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import CODIGO_PLATAFORMA, ROLE_SUPERADMIN, Conjunto, Suscripcion, User
from app.suscripciones import acceso_permitido
from app.tenancy import CODIGO_RE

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
_pre2fa = URLSafeTimedSerializer(os.environ.get("VIE_SECRET", "dev-secret-change-me"), salt="vie-pre2fa-v1")


def enforce_admin_2fa() -> bool:
    """VIE_ENFORCE_ADMIN_2FA=0 lo desactiva (útil en tests). Por defecto exigido."""
    return os.environ.get("VIE_ENFORCE_ADMIN_2FA", "1") == "1"


def create_pre2fa(response, user_id: int) -> None:
    response.set_cookie(
        PRE2FA_COOKIE,
        _pre2fa.dumps({"uid": user_id}),
        max_age=PRE2FA_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=os.environ.get("VIE_COOKIE_SECURE") == "1",
    )


def read_pre2fa(request: Request) -> int | None:
    token = request.cookies.get(PRE2FA_COOKIE)
    if not token:
        return None
    try:
        return int(_pre2fa.loads(token, max_age=PRE2FA_MAX_AGE).get("uid"))
    except (BadSignature, TypeError, ValueError):
        return None


def clear_pre2fa(response) -> None:
    response.delete_cookie(PRE2FA_COOKIE)


# Confirmación pública de compra (#386): cookie firmada y corta que acredita
# que el navegador llegó al pago confirmado sin exponer el checkout_token.
CONFIRMACION_COMPRA_COOKIE = "vie_confirmacion"
CONFIRMACION_COMPRA_MAX_AGE = 3600
_confirmacion_compra = URLSafeTimedSerializer(
    os.environ.get("VIE_SECRET", "dev-secret-change-me"),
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


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode(), password_hash.encode())
    except ValueError:
        return False


def _version_sesion(user: User) -> str:
    """Huella de la clave, el rol y el conjunto: cambiarlos invalida las cookies ya emitidas."""
    datos = f"{user.password_hash}|{user.role}|{user.conjunto_id or 0}"
    return hmac.new(SECRET.encode(), datos.encode(), hashlib.sha256).hexdigest()[:16]


def create_session(response, user: User) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        _serializer.dumps({"uid": user.id, "sv": _version_sesion(user)}),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=os.environ.get("VIE_COOKIE_SECURE") == "1",
    )


def destroy_session(response) -> None:
    response.delete_cookie(SESSION_COOKIE)


def recordar_conjunto(response, codigo: str) -> None:
    """Recuerda el código para el próximo login; el logout no lo borra.

    Solo se escribe un valor que cumpla el formato del código: la cookie nunca
    transporta texto libre del formulario."""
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
    """Guarda los ids ya validados de la última visita a /plataforma.

    None no escribe nada: un id inválido del query no borra la recomendación
    anterior. El llamador comprueba que cada id exista."""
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
    """Cuenta de la app de autenticación: usuario@conjunto, único entre conjuntos.

    La relación se fuerza aquí para que la etiqueta use el código real. Si la
    fila del conjunto no existe (FK huérfana), cae a `conjunto-<id>`: es estable
    para ese mismo dato roto, aunque no coincida con lo registrado en la app."""
    if user.conjunto_id is None:
        return f"{user.username}@{CODIGO_PLATAFORMA}"
    conjunto = user.conjunto
    codigo = conjunto.code if conjunto is not None else f"conjunto-{user.conjunto_id}"
    return f"{user.username}@{codigo}"


def current_user_or_none(request: Request, db: Session) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    try:
        data = _serializer.loads(token, max_age=SESSION_MAX_AGE)
    except BadSignature:
        return None
    # joinedload: el header lee nombre y organización del conjunto en cada página.
    user = (
        db.query(User)
        .options(
            joinedload(User.conjunto).joinedload(Conjunto.suscripcion).joinedload(
                Suscripcion.prueba
            )
        )
        .filter(User.id == data.get("uid"))
        .first()
    )
    if user is None or not user.active:
        return None
    # Un conjunto inactivo bloquea a todos sus usuarios con sesión abierta; el
    # superadministrador nunca tiene conjunto y solo él puede no tenerlo.
    if user.role == ROLE_SUPERADMIN:
        if user.conjunto_id is not None:
            return None
    elif user.conjunto_id is None:
        return None
    elif user.conjunto is None:
        # FK huérfana: la cuenta apunta a un conjunto inexistente.
        _log.warning("sesion_conjunto_huerfano usuario=%s conjunto=%s", user.username, user.conjunto_id)
        return None
    elif not user.conjunto.active:
        _log.info("sesion_conjunto_inactivo usuario=%s conjunto=%s", user.username, user.conjunto_id)
        return None
    version = data.get("sv")
    if not isinstance(version, str) or not hmac.compare_digest(version, _version_sesion(user)):
        return None
    return user


def _suscripcion_bloqueada(user: User, *, permitir_vencida: bool = False) -> bool:
    """Indica si el conjunto del usuario debe quedar bloqueado por impago.

    Requiere un `User` cargado por `current_user_or_none` (con conjunto y
    suscripción precargados) o un acceso equivalente ya resuelto en sesión.
    """
    if permitir_vencida or user.role == ROLE_SUPERADMIN:
        return False
    conjunto = getattr(user, "conjunto", None)
    if conjunto is None:
        return False
    return not acceso_permitido(conjunto)


def require_developer_api():
    """API del modo developer: sesión válida y flag vigente en cada petición.

    El flag se relee de la cuenta en cada request con current_user_or_none; una
    revocación surte efecto inmediato sin esperar a cambiar la cookie de sesión.
    La suscripción vencida no bloquea esta superficie interna: el laboratorio no
    usa datos operativos y todos sus endpoints pasan por esta dependencia.
    """

    def dep(request: Request, db: Session = Depends(get_db)) -> User:
        user = current_user_or_none(request, db)
        if user is None:
            raise HTTPException(status_code=401, detail="No autenticado")
        if not user.developer_mode:
            raise HTTPException(status_code=403, detail="No autorizado")
        return user

    return dep


def require_developer_page():
    """Página HTML del modo developer; mismo criterio que la API."""

    def dep(request: Request, db: Session = Depends(get_db)) -> User:
        user = current_user_or_none(request, db)
        if user is None:
            raise LoginRequired
        if not user.developer_mode:
            raise PageForbidden(user)
        return user

    return dep


def require_api(*roles, permitir_vencida: bool = False):
    """Dependencia para endpoints JSON: 401 sin sesión, 403 sin el rol.

    Con la suscripción vencida el Conjunto conserva sus datos pero la API
    operativa responde 402; los endpoints de gestión usan ``permitir_vencida``.
    """

    def dep(request: Request, db: Session = Depends(get_db)) -> User:
        user = current_user_or_none(request, db)
        if user is None:
            raise HTTPException(status_code=401, detail="No autenticado")
        if roles and user.role not in roles:
            raise HTTPException(status_code=403, detail="No autorizado")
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


def require_page(*roles, permitir_vencida: bool = False):
    """Dependencia para páginas HTML: redirige a /login o muestra 403.

    Si la suscripción venció, ``SuscripcionVencida`` redirige a la gestión de
    pago para administración y muestra un aviso para los demás roles.
    """

    def dep(request: Request, db: Session = Depends(get_db)) -> User:
        user = current_user_or_none(request, db)
        if user is None:
            raise LoginRequired
        if roles and user.role not in roles:
            raise PageForbidden(user)
        if _suscripcion_bloqueada(user, permitir_vencida=permitir_vencida):
            raise SuscripcionVencida(user)
        return user

    return dep
