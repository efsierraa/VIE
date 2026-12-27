import hashlib
import hmac
import logging
import os
import secrets
from typing import NoReturn

import bcrypt
from fastapi import Depends, HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.exc import SQLAlchemyError

from app import i18n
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


def _hash_sid(sid: str) -> str:
    """SHA-256 en hex del identificador de sesión; el valor en claro no se guarda."""
    return hashlib.sha256(sid.encode("utf-8")).hexdigest()


def codigo_conjunto_log(user: User) -> str:
    """Código de conjunto para los logs de sesión, sin PII adicional.

    Acepta un User de una sesión viva (puede resolver la relación perezosa) o
    detached/fuera de sesión: en ese caso usa un marcador fijo en lugar de fallar.
    """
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


def create_session(response, user: User) -> None:
    """Prepara una sesión nueva y reemplaza el hash anterior de la cuenta (#407).

    El `sid` aleatorio viaja firmado en la cookie; en la base solo queda su
    hash SHA-256. La cookie se fija antes de asignar el hash: si set_cookie
    lanza, user.sesion_hash aún no se ha modificado y no queda cambio pendiente.
    No hace commit: el llamador debe
    confirmar `user.sesion_hash` en la misma transacción que los cambios de
    autenticación ya preparados en `user` (ver `_crear_sesion_o_revertir`).
    Una sola columna por cuenta: cada login escribe su hash completo y la
    última escritura confirmada gana; nunca hay dos hashes válidos a la vez."""
    usuario_id = user.id
    version = _version_sesion(user)
    sid = secrets.token_urlsafe(32)
    response.set_cookie(
        SESSION_COOKIE,
        _serializer.dumps({"uid": usuario_id, "sv": version, "sid": sid}),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=os.environ.get("VIE_COOKIE_SECURE") == "1",
    )
    user.sesion_hash = _hash_sid(sid)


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


# Clasificación del resultado de validar la cookie de sesión (#407). Se expone
# en `request.state.sesion_motivo` para que `/login` distinga una sesión
# reemplazada de las demás causas de rechazo sin consultar la base otra vez.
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
    """Marca el motivo del rechazo y devuelve None para simplificar las ramas."""
    request.state.sesion_motivo = motivo
    return None


def es_sesion_reemplazada(request: Request) -> bool:
    """True solo si la última validación clasificó la cookie como desplazada."""
    return getattr(request.state, "sesion_motivo", None) == SESION_REEMPLAZADA


def lanzar_401_sesion(request: Request) -> NoReturn:
    """401 de API para una sesión reemplazada.

    `X-Vie-Error` es el contrato estable que leen los JS. Solo se emite para
    una cookie firmada vigente con `uid` y `sv` correctos, así que el cliente
    ya tenía una sesión de esa cuenta y no revela su existencia a un anónimo.
    """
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
        return _rechazar_sesion(request, SESION_USUARIO_INVALIDO)
    # Un conjunto inactivo bloquea a todos sus usuarios con sesión abierta; el
    # superadministrador nunca tiene conjunto y solo él puede no tenerlo.
    if user.role == ROLE_SUPERADMIN:
        if user.conjunto_id is not None:
            return _rechazar_sesion(request, SESION_CONJUNTO_INVALIDO)
    elif user.conjunto_id is None:
        return _rechazar_sesion(request, SESION_CONJUNTO_INVALIDO)
    elif user.conjunto is None:
        # FK huérfana: la cuenta apunta a un conjunto inexistente.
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
    if not isinstance(version, str) or not hmac.compare_digest(version, _version_sesion(user)):
        return _rechazar_sesion(request, SESION_VERSION_INVALIDA)
    sid = data.get("sid")
    if not isinstance(sid, str) or not sid:
        return _rechazar_sesion(request, SESION_LEGADA)
    if not isinstance(user.sesion_hash, str) or not user.sesion_hash:
        return _rechazar_sesion(request, SESION_HASH_NULO)
    if not hmac.compare_digest(_hash_sid(sid), user.sesion_hash):
        return _rechazar_sesion(request, SESION_REEMPLAZADA)
    request.state.sesion_motivo = SESION_VALIDA
    return user


def invalidar_sesion_actual(request: Request, db: Session) -> bool:
    """Cierra la sesión vigente de la cookie si coincide con la de la cuenta.

    El borrado es condicional (`id` + hash): una cookie desplazada o vieja no
    puede cerrar la sesión vigente del titular. Devuelve True solo si borró un
    hash coincidente."""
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
            lanzar_401_sesion(request)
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
            lanzar_401_sesion(request)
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
