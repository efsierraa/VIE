"""Sesión única por cuenta (#407).

Cubre: el último login completo desplaza las cookies anteriores (página y API),
el aviso persistente en `/login`, los bordes que no muestran el aviso, logout
condicional, 2FA (clave sola no desplaza; TOTP y respaldo sí), limpieza del
hash en las rutas de cuenta y la migración idempotente de `users.sesion_hash`.
"""

import hashlib
import json
import logging
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from itsdangerous import URLSafeTimedSerializer
from itsdangerous.timed import TimestampSigner
from sqlalchemy import create_engine, inspect

import app.auth as auth
import app.main as main_mod
from app import totp as _totp
from app.database import SessionLocal
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    Conjunto,
    EditLog,
    Invitation,
    Organization,
    User,
)
from app.routers import web as web_mod

CLAVE = "clave123"
AVISO_ES = (
    "Tu cuenta inició sesión en otro dispositivo y esta sesión se cerró. "
    "Si estabas escribiendo algo, esos datos no se guardaron. "
    "Si no fuiste tú, cambia tu clave."
)
DETALLE_ES = (
    "Tu cuenta inició sesión en otro dispositivo y esta sesión se cerró. "
    "Vuelve a iniciar sesión."
)


def _codigo_actual(secreto: str) -> str:
    paso = int(time.time() // _totp.PASO)
    return _totp._codigo(secreto, paso)


class _Entorno:
    """Conjunto aislado y cuentas propias por prueba, con limpieza final."""

    def __init__(self):
        self.usuarios: list[int] = []
        self.conjuntos: list[int] = []
        self.organizaciones: list[int] = []

    def crear_conjunto(self, *, active: bool = True) -> tuple[int, str]:
        with SessionLocal() as db:
            org = Organization(name=f"Org sesión {uuid4().hex[:10]}")
            db.add(org)
            db.flush()
            codigo = f"s{uuid4().hex[:8]}"
            conjunto = Conjunto(
                name=f"Conjunto {codigo}",
                code=codigo,
                organization_id=org.id,
                pais="CO",
                active=active,
            )
            db.add(conjunto)
            db.commit()
            self.organizaciones.append(org.id)
            self.conjuntos.append(conjunto.id)
            return conjunto.id, codigo

    def crear_usuario(
        self,
        nombre: str = "usuario",
        *,
        role: str = "residente",
        conjunto_id: int | None,
        password: str = CLAVE,
        **extra,
    ) -> tuple[str, int]:
        username = f"{nombre}_{uuid4().hex[:8]}"
        if role == "residente":
            extra.setdefault("tower", "1")
            extra.setdefault("apartment", "101")
        with SessionLocal() as db:
            cuenta = User(
                username=username,
                password_hash=auth.hash_password(password),
                nombres="Sesión",
                apellidos="Prueba",
                role=role,
                conjunto_id=conjunto_id,
                active=True,
                **extra,
            )
            db.add(cuenta)
            db.commit()
            db.refresh(cuenta)
            self.usuarios.append(cuenta.id)
            return username, cuenta.id

    def activar_2fa(self, user_id: int, respaldos: list[str] | None = None) -> str:
        secreto = _totp.generar_secreto()
        with SessionLocal() as db:
            cuenta = db.get(User, user_id)
            cuenta.totp_secret = secreto
            cuenta.totp_enabled = True
            if respaldos is not None:
                cuenta.totp_backup_hashes = json.dumps(
                    [_totp.hash_respaldo(c) for c in respaldos]
                )
            db.commit()
        return secreto

    def limpiar(self) -> None:
        with SessionLocal() as db:
            if self.usuarios:
                db.query(Invitation).filter(
                    Invitation.user_id.in_(self.usuarios)
                ).delete(synchronize_session=False)
                db.query(EditLog).filter(
                    EditLog.editor_id.in_(self.usuarios)
                ).delete(synchronize_session=False)
            if self.conjuntos:
                db.query(EditLog).filter(
                    EditLog.conjunto_id.in_(self.conjuntos)
                ).delete(synchronize_session=False)
                db.query(User).filter(
                    User.conjunto_id.in_(self.conjuntos)
                ).delete(synchronize_session=False)
                db.query(Conjunto).filter(
                    Conjunto.id.in_(self.conjuntos)
                ).delete(synchronize_session=False)
            if self.usuarios:
                db.query(User).filter(User.id.in_(self.usuarios)).delete(
                    synchronize_session=False
                )
            if self.organizaciones:
                db.query(Organization).filter(
                    Organization.id.in_(self.organizaciones)
                ).delete(synchronize_session=False)
            db.commit()


@pytest.fixture
def entorno():
    datos = _Entorno()
    yield datos
    datos.limpiar()


def _cliente() -> TestClient:
    return TestClient(app)


def _login(cliente: TestClient, usuario: str, *, codigo: str, password: str = CLAVE):
    return cliente.post(
        "/login",
        data={"conjunto": codigo, "username": usuario, "password": password},
        headers={"Origin": "http://testserver"},
        follow_redirects=False,
    )


def _sesion_hash(user_id: int) -> str | None:
    with SessionLocal() as db:
        return db.get(User, user_id).sesion_hash


def _respaldos_guardados(user_id: int) -> list[str]:
    with SessionLocal() as db:
        return json.loads(db.get(User, user_id).totp_backup_hashes or "[]")


def _pedir_codigo_2fa(cliente: TestClient, secreto: str, *, codigo: str | None = None):
    return cliente.post(
        "/login/2fa",
        headers={"Origin": "http://testserver"},
        data={"code": codigo if codigo is not None else _codigo_actual(secreto)},
        follow_redirects=False,
    )


def _firmar_vencido(payload: dict) -> str:
    class FirmadorVencido(TimestampSigner):
        def get_timestamp(self) -> int:
            return int(time.time()) - auth.SESSION_MAX_AGE - 120

    serializador = URLSafeTimedSerializer(
        auth.SECRET, salt="vie-session-v1", signer=FirmadorVencido
    )
    return serializador.dumps(payload)


def _sin_aviso_de_reemplazo_texto(respuesta, texto_aviso: str = AVISO_ES):
    assert respuesta.status_code == 200
    assert texto_aviso not in respuesta.text
    assert 'role="alert"' not in respuesta.text


def test_segunda_sesion_desplaza_la_primera_en_pagina_y_api(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente_a = _cliente()
    cliente_b = _cliente()

    assert _login(cliente_a, usuario, codigo=codigo).status_code == 303
    assert cliente_a.get("/residente").status_code == 200
    assert _sesion_hash(uid) is not None

    assert _login(cliente_b, usuario, codigo=codigo).status_code == 303
    assert cliente_b.get("/residente").status_code == 200

    # El hash guardado es SHA-256 del sid firmado, nunca el sid en claro.
    datos_cookie = auth._serializer.loads(
        cliente_b.cookies.get("vie_session"), max_age=auth.SESSION_MAX_AGE
    )
    sid = datos_cookie["sid"]
    assert sid
    assert _sesion_hash(uid) == hashlib.sha256(sid.encode("utf-8")).hexdigest()
    assert _sesion_hash(uid) != sid

    # Página: redirect exacto a /login y GET /login con el aviso del servidor.
    r_pagina = cliente_a.get("/residente", follow_redirects=False)
    assert r_pagina.status_code == 303
    assert r_pagina.headers["location"] == "/login"
    r_login = cliente_a.get("/login")
    assert r_login.status_code == 200
    assert AVISO_ES in r_login.text
    assert 'role="alert"' in r_login.text
    # La cookie desplazada se conserva hasta el login exitoso.
    assert cliente_a.cookies.get("vie_session")

    # API: 401 con detalle traducido y cabecera estable.
    r_api = cliente_a.get("/api/packages/mine")
    assert r_api.status_code == 401
    assert r_api.json()["detail"] == DETALLE_ES
    assert r_api.headers.get("X-Vie-Error") == "sesion_reemplazada"

    # La sesión nueva sigue autenticada y la cuenta no cambió de dueño.
    assert cliente_b.get("/api/packages/mine").status_code == 200


def test_aviso_persiste_en_recarga_y_post_fallido_y_desaparece_al_entrar(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente_a = _cliente()
    cliente_b = _cliente()
    _login(cliente_a, usuario, codigo=codigo)
    _login(cliente_b, usuario, codigo=codigo)

    # Sobrevive recargas del GET /login.
    for _ in range(2):
        r = cliente_a.get("/login")
        assert AVISO_ES in r.text
        assert cliente_a.cookies.get("vie_session")

    # Sobrevive un POST fallido de /login (credenciales incorrectas).
    r_fallido = cliente_a.post(
        "/login",
        data={"conjunto": codigo, "username": usuario, "password": "incorrecta"},
        headers={"Origin": "http://testserver"},
        follow_redirects=False,
    )
    assert r_fallido.status_code == 200
    assert AVISO_ES in r_fallido.text
    assert cliente_a.cookies.get("vie_session")

    # Tras el login exitoso, el aviso desaparece y se redirige al inicio del rol.
    r_ok = _login(cliente_a, usuario, codigo=codigo)
    assert r_ok.status_code == 303
    assert r_ok.headers["location"] == "/residente"
    assert cliente_a.get("/login", follow_redirects=False).status_code == 303
    assert cliente_a.get("/residente").status_code == 200
    assert _sesion_hash(uid) == hashlib.sha256(
        auth._serializer.loads(
            cliente_a.cookies.get("vie_session"), max_age=auth.SESSION_MAX_AGE
        )["sid"].encode("utf-8")
    ).hexdigest()


def test_cuentas_distintas_no_se_interfieren(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario_a, uid_a = entorno.crear_usuario("res_a", conjunto_id=conjunto_id)
    usuario_b, uid_b = entorno.crear_usuario("res_b", conjunto_id=conjunto_id)
    cliente_a = _cliente()
    cliente_b = _cliente()
    _login(cliente_a, usuario_a, codigo=codigo)
    _login(cliente_b, usuario_b, codigo=codigo)

    assert cliente_a.get("/api/packages/mine").status_code == 200
    assert cliente_b.get("/api/packages/mine").status_code == 200
    assert cliente_a.get("/residente").status_code == 200
    assert cliente_b.get("/residente").status_code == 200
    assert _sesion_hash(uid_a) and _sesion_hash(uid_b)
    assert _sesion_hash(uid_a) != _sesion_hash(uid_b)


def test_logout_condicional_replay_y_dispositivo_desplazado(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente_a = _cliente()
    cliente_b = _cliente()

    _login(cliente_a, usuario, codigo=codigo)
    cookie_original = cliente_a.cookies.get("vie_session")
    assert cookie_original
    assert _sesion_hash(uid)

    # Logout del titular: borra el hash de la base y la cookie local.
    r_logout = cliente_a.get("/logout", follow_redirects=False)
    assert r_logout.status_code == 303
    assert r_logout.headers["location"] == "/login"
    assert cliente_a.cookies.get("vie_session") in (None, "")
    assert _sesion_hash(uid) is None

    # Replay de la cookie guardada en un cliente nuevo: ya no sirve y no avisa
    # como si otro dispositivo hubiera iniciado sesión.
    replay = _cliente()
    replay.cookies.set("vie_session", cookie_original)
    assert replay.get("/residente", follow_redirects=False).status_code == 303
    assert replay.get("/residente", follow_redirects=False).headers["location"] == "/login"
    r_api = replay.get("/api/packages/mine")
    assert r_api.status_code == 401
    assert r_api.json()["detail"] == "No autenticado"
    assert r_api.headers.get("X-Vie-Error") != "sesion_reemplazada"
    _sin_aviso_de_reemplazo_texto(replay.get("/login"))

    # El logout de un dispositivo desplazado no cierra la sesión vigente.
    _login(cliente_a, usuario, codigo=codigo)
    _login(cliente_b, usuario, codigo=codigo)
    hash_vigente = _sesion_hash(uid)
    assert hash_vigente
    r_desplazado = cliente_a.get("/logout", follow_redirects=False)
    assert r_desplazado.status_code == 303
    assert cliente_a.cookies.get("vie_session") in (None, "")
    assert _sesion_hash(uid) == hash_vigente
    assert cliente_b.get("/api/packages/mine").status_code == 200
    assert cliente_b.get("/residente").status_code == 200


def test_2fa_clave_sola_no_desplaza_y_segundo_factor_si(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario("guarda", role="guarda", conjunto_id=conjunto_id)
    secreto = entorno.activar_2fa(uid)
    cliente_a = _cliente()
    cliente_b = _cliente()

    # Cliente A completa los dos factores.
    r = _login(cliente_a, usuario, codigo=codigo)
    assert r.status_code == 303 and r.headers["location"] == "/login/2fa"
    assert not cliente_a.cookies.get("vie_session")
    r = _pedir_codigo_2fa(cliente_a, secreto)
    assert r.status_code == 303 and r.headers["location"] == "/guarda/paquetes"
    hash_a = _sesion_hash(uid)
    assert hash_a
    assert cliente_a.get("/guarda/paquetes").status_code == 200

    # Cliente B escribe la clave: solo emite pre2FA y no toca el hash vigente.
    r_b = _login(cliente_b, usuario, codigo=codigo)
    assert r_b.status_code == 303 and r_b.headers["location"] == "/login/2fa"
    assert _sesion_hash(uid) == hash_a
    assert cliente_a.get("/guarda/paquetes").status_code == 200
    assert cliente_b.get("/guarda/paquetes", follow_redirects=False).status_code == 303
    assert not cliente_b.cookies.get("vie_session")

    # Un código incorrecto tampoco rota el hash ni desplaza a A.
    r_malo = _pedir_codigo_2fa(cliente_b, secreto, codigo="000000")
    assert r_malo.status_code == 200
    if _codigo_actual(secreto) != "000000":  # evita 1/1M de falso positivo
        assert _sesion_hash(uid) == hash_a
        assert cliente_a.get("/guarda/paquetes").status_code == 200

    # Completar el segundo factor sí desplaza la sesión anterior.
    r_ok = _pedir_codigo_2fa(cliente_b, secreto)
    assert r_ok.status_code == 303 and r_ok.headers["location"] == "/guarda/paquetes"
    assert _sesion_hash(uid) != hash_a
    assert cliente_a.get("/guarda/paquetes", follow_redirects=False).status_code == 303
    assert (
        cliente_a.get("/guarda/paquetes", follow_redirects=False).headers["location"]
        == "/login"
    )
    assert cliente_b.get("/guarda/paquetes").status_code == 200


def test_2fa_respaldo_un_solo_uso_y_transaccional(entorno, monkeypatch):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario("guarda", role="guarda", conjunto_id=conjunto_id)
    respaldos = _totp.generar_respaldo(2)
    secreto = entorno.activar_2fa(uid, respaldos=respaldos)
    cliente_a = _cliente()
    cliente_b = _cliente()

    # Sesión vigente en A con TOTP.
    _login(cliente_a, usuario, codigo=codigo)
    assert _pedir_codigo_2fa(cliente_a, secreto).status_code == 303
    hash_a = _sesion_hash(uid)
    assert hash_a

    # B prepara pre2FA con la clave y usa un código de respaldo; la creación de
    # sesión falla: el código no debe quemarse ni el hash rotar.
    assert _login(cliente_b, usuario, codigo=codigo).headers["location"] == "/login/2fa"
    original = web_mod.create_session
    monkeypatch.setattr(
        web_mod,
        "create_session",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("fallo simulado")),
    )
    try:
        r_fallo = cliente_b.post("/login/2fa", data={"code": respaldos[0]}, headers={"Origin": "http://testserver"})
    except RuntimeError:
        r_fallo = None
    else:
        assert r_fallo.status_code == 500
    assert len(_respaldos_guardados(uid)) == 2
    assert _sesion_hash(uid) == hash_a
    assert cliente_a.get("/guarda/paquetes").status_code == 200

    # Reintento con el mismo respaldo: entra una sola vez y desplaza a A.
    monkeypatch.setattr(web_mod, "create_session", original)
    r_ok = cliente_b.post("/login/2fa", data={"code": respaldos[0]}, headers={"Origin": "http://testserver"}, follow_redirects=False)
    assert r_ok.status_code == 303 and r_ok.headers["location"] == "/guarda/paquetes"
    assert len(_respaldos_guardados(uid)) == 1
    assert _sesion_hash(uid) != hash_a
    assert cliente_a.get("/guarda/paquetes", follow_redirects=False).status_code == 303
    assert cliente_b.get("/guarda/paquetes").status_code == 200

    # El mismo código ya no sirve en otro intento.
    cliente_c = _cliente()
    assert _login(cliente_c, usuario, codigo=codigo).headers["location"] == "/login/2fa"
    r_reuso = cliente_c.post("/login/2fa", data={"code": respaldos[0]}, headers={"Origin": "http://testserver"})
    assert r_reuso.status_code == 200
    assert "incorrecto" in r_reuso.text.lower()
    assert cliente_b.get("/guarda/paquetes").status_code == 200


def test_login_sin_commit_no_desplaza_la_sesion_vigente(entorno, monkeypatch):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente_a = _cliente()
    cliente_b = _cliente()
    _login(cliente_a, usuario, codigo=codigo)
    hash_a = _sesion_hash(uid)
    assert hash_a

    original = web_mod.create_session
    monkeypatch.setattr(
        web_mod,
        "create_session",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("fallo simulado")),
    )
    try:
        r_fallo = cliente_b.post(
            "/login",
            data={"conjunto": codigo, "username": usuario, "password": CLAVE},
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
    except RuntimeError:
        r_fallo = None
    else:
        assert r_fallo.status_code == 500
    assert _sesion_hash(uid) == hash_a
    assert not cliente_b.cookies.get("vie_session")
    assert cliente_a.get("/api/packages/mine").status_code == 200
    monkeypatch.setattr(web_mod, "create_session", original)

def test_login_si_falla_emision_de_cookie_no_desplaza(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente = _cliente()
    _login(cliente, usuario, codigo=codigo)
    hash_a = _sesion_hash(uid)
    assert hash_a

    class RespuestaQueFalla:
        def set_cookie(self, *args, **kwargs):
            raise RuntimeError("no se pudo emitir la cookie")

    with SessionLocal() as db:
        cuenta = db.get(User, uid)
        with pytest.raises(RuntimeError):
            auth.create_session(RespuestaQueFalla(), cuenta)
        db.rollback()

    # La cookie no se emitió, así que el hash anterior sigue siendo el vigente.
    assert _sesion_hash(uid) == hash_a
    assert cliente.get("/api/packages/mine").status_code == 200


def test_logout_con_fallo_de_base_limpia_cookie(entorno, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError

    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, _uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente = _cliente()
    _login(cliente, usuario, codigo=codigo)

    monkeypatch.setattr(
        web_mod,
        "invalidar_sesion_actual",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            SQLAlchemyError("fallo simulado")
        ),
    )
    r = cliente.get("/logout", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"
    assert cliente.cookies.get("vie_session") in (None, "")
    assert cliente.get("/api/packages/mine").status_code == 401


def test_login_con_fallo_de_commit_no_emite_cookie_ni_desplaza(entorno, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError
    from sqlalchemy.orm import Session

    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente_a = _cliente()
    _login(cliente_a, usuario, codigo=codigo)
    hash_a = _sesion_hash(uid)
    assert hash_a

    cliente_b = _cliente()
    original = Session.commit

    def commit_falla(self):
        raise SQLAlchemyError("fallo simulado")

    monkeypatch.setattr(Session, "commit", commit_falla)
    try:
        try:
            r_fallo = cliente_b.post(
                "/login",
                data={"conjunto": codigo, "username": usuario, "password": CLAVE},
                headers={"Origin": "http://testserver"},
                follow_redirects=False,
            )
        except Exception:
            r_fallo = None
    finally:
        monkeypatch.setattr(Session, "commit", original)

    if r_fallo is not None:
        assert r_fallo.status_code == 500
        assert "vie_session" not in r_fallo.headers.get("set-cookie", "")
    assert not cliente_b.cookies.get("vie_session")
    assert _sesion_hash(uid) == hash_a
    assert cliente_a.get("/api/packages/mine").status_code == 200


def test_api_traduce_el_detalle_y_el_aviso_por_idioma(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, _uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente_a = _cliente()
    cliente_b = _cliente()
    _login(cliente_a, usuario, codigo=codigo)
    _login(cliente_b, usuario, codigo=codigo)

    cliente_a.cookies.set("vie_idioma", "en")
    r_api = cliente_a.get("/api/packages/mine")
    assert r_api.status_code == 401
    assert r_api.headers.get("X-Vie-Error") == "sesion_reemplazada"
    assert r_api.json()["detail"] == (
        "Your account signed in on another device, so this session was closed. "
        "Sign in again."
    )
    r_login = cliente_a.get("/login")
    assert r_login.status_code == 200
    assert "Your account signed in on another device, so this session was closed." in r_login.text
    assert "change your password" in r_login.text


def _assert_sin_aviso(cliente: TestClient) -> None:
    r_pagina = cliente.get("/residente", follow_redirects=False)
    assert r_pagina.status_code == 303
    assert r_pagina.headers["location"] == "/login"
    r_api = cliente.get("/api/packages/mine")
    assert r_api.status_code == 401
    assert r_api.json()["detail"] == "No autenticado"
    assert r_api.headers.get("X-Vie-Error") != "sesion_reemplazada"
    r_login = cliente.get("/login")
    _sin_aviso_de_reemplazo_texto(r_login)
    cookie_borrada = r_login.headers.get("set-cookie", "")
    assert "vie_session=" in cookie_borrada and "Max-Age=0" in cookie_borrada


def test_cookie_legada_sin_sid_no_muestra_aviso(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    _usuario, uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    with SessionLocal() as db:
        cuenta = db.get(User, uid)
        token = auth._serializer.dumps(
            {"uid": uid, "sv": auth._version_sesion(cuenta)}
        )
        cuenta.sesion_hash = "a" * 64
        db.commit()
    cliente = _cliente()
    cliente.cookies.set("vie_session", token)
    _assert_sin_aviso(cliente)


def test_firma_rota_o_expirada_no_muestra_aviso(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, _uid = entorno.crear_usuario(conjunto_id=conjunto_id)

    roto = _cliente()
    roto.cookies.set("vie_session", "cookie-con-firma-invalida")
    _assert_sin_aviso(roto)

    vigente = _cliente()
    _login(vigente, usuario, codigo=codigo)
    token = vigente.cookies.get("vie_session")
    payload = auth._serializer.loads(token, max_age=auth.SESSION_MAX_AGE)
    expirado = _cliente()
    expirado.cookies.set("vie_session", _firmar_vencido(payload))
    _assert_sin_aviso(expirado)


def test_version_sv_distinta_no_muestra_aviso(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente = _cliente()
    _login(cliente, usuario, codigo=codigo)

    # Cambia la huella sin tocar la cookie: simula rol/clave cambiados.
    with SessionLocal() as db:
        cuenta = db.get(User, uid)
        cuenta.password_hash = auth.hash_password("clave-diferente")
        db.commit()

    _assert_sin_aviso(cliente)


def test_cuenta_inactiva_no_muestra_aviso(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente = _cliente()
    _login(cliente, usuario, codigo=codigo)
    with SessionLocal() as db:
        cuenta = db.get(User, uid)
        cuenta.active = False
        db.commit()
    _assert_sin_aviso(cliente)


def test_conjunto_inactivo_no_muestra_aviso(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, _uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente = _cliente()
    _login(cliente, usuario, codigo=codigo)
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_id)
        conjunto.active = False
        db.commit()
    _assert_sin_aviso(cliente)


def test_hash_nulo_no_muestra_aviso(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente = _cliente()
    _login(cliente, usuario, codigo=codigo)
    with SessionLocal() as db:
        cuenta = db.get(User, uid)
        cuenta.sesion_hash = None
        db.commit()
    _assert_sin_aviso(cliente)


def test_cambio_de_clave_propio_limpia_hash_y_cierra_sesion(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente = _cliente()
    _login(cliente, usuario, codigo=codigo)
    assert _sesion_hash(uid)

    r = cliente.post(
        "/api/me/password",
        json={"actual": CLAVE, "nueva": "nueva-clave-123"},
    )
    assert r.status_code == 200
    assert _sesion_hash(uid) is None
    assert cliente.get("/api/packages/mine").status_code == 401

    otro = _cliente()
    assert _login(otro, usuario, codigo=codigo, password="nueva-clave-123").status_code == 303
    assert otro.get("/api/packages/mine").status_code == 200


def test_clave_asignada_por_admin_y_2fa_reset_limpian_hash(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    admin_usuario, admin_id = entorno.crear_usuario(
        "admin", role="admin", conjunto_id=conjunto_id
    )
    objetivo, objetivo_id = entorno.crear_usuario(
        "res", conjunto_id=conjunto_id
    )
    admin_cliente = _cliente()
    objetivo_cliente = _cliente()
    _login(admin_cliente, admin_usuario, codigo=codigo)
    _login(objetivo_cliente, objetivo, codigo=codigo)
    hash_admin = _sesion_hash(admin_id)
    assert hash_admin and _sesion_hash(objetivo_id)

    r = admin_cliente.post(
        f"/api/users/{objetivo_id}/password",
        json={"nueva": "asignada-123"},
    )
    assert r.status_code == 200
    assert _sesion_hash(objetivo_id) is None
    assert _sesion_hash(admin_id) == hash_admin
    assert objetivo_cliente.get("/api/packages/mine").status_code == 401
    assert admin_cliente.get("/api/users", follow_redirects=False).status_code != 401

    # Vuelve a entrar el objetivo y administración reinicia su 2FA.
    assert _login(objetivo_cliente, objetivo, codigo=codigo, password="asignada-123").status_code == 303
    assert _sesion_hash(objetivo_id)
    r = admin_cliente.post(
        f"/api/users/{objetivo_id}/2fa/reset",
        json={"motivo": "prueba de sesión única"},
    )
    assert r.status_code == 200
    assert _sesion_hash(objetivo_id) is None
    assert _sesion_hash(admin_id) == hash_admin
    assert objetivo_cliente.get("/api/packages/mine").status_code == 401
    assert admin_cliente.get("/api/packages/mine").status_code != 401


def test_desactivar_cuenta_limpia_hash(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    admin_usuario, admin_id = entorno.crear_usuario(
        "admin", role="admin", conjunto_id=conjunto_id
    )
    objetivo, objetivo_id = entorno.crear_usuario(
        "guarda", role="guarda", conjunto_id=conjunto_id
    )
    admin_cliente = _cliente()
    objetivo_cliente = _cliente()
    _login(admin_cliente, admin_usuario, codigo=codigo)
    _login(objetivo_cliente, objetivo, codigo=codigo)
    hash_admin = _sesion_hash(admin_id)
    assert _sesion_hash(objetivo_id)

    r = admin_cliente.post(f"/api/users/{objetivo_id}/toggle")
    assert r.status_code == 200
    assert r.json()["active"] is False
    assert _sesion_hash(objetivo_id) is None
    assert _sesion_hash(admin_id) == hash_admin
    assert objetivo_cliente.get("/api/packages/mine").status_code == 401
    assert objetivo_cliente.get("/guarda/paquetes", follow_redirects=False).status_code == 303


def test_regenerar_invitacion_de_plataforma_pasa_a_pendiente_y_limpia_hash(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    super_usuario, super_id = entorno.crear_usuario(
        "jefe", role=ROLE_SUPERADMIN, conjunto_id=None
    )
    admin_usuario, admin_id = entorno.crear_usuario(
        "admin", role="admin", conjunto_id=conjunto_id, email="admin@example.com"
    )
    super_cliente = _cliente()
    admin_cliente = _cliente()
    _login(super_cliente, super_usuario, codigo=CODIGO_PLATAFORMA)
    _login(admin_cliente, admin_usuario, codigo=codigo)
    assert _sesion_hash(admin_id)
    hash_super = _sesion_hash(super_id)
    assert hash_super

    r = super_cliente.post(f"/api/plataforma/admins/{admin_id}/invitacion")
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        cuenta = db.get(User, admin_id)
        assert cuenta.active is False
        assert cuenta.sesion_hash is None
    assert _sesion_hash(super_id) == hash_super
    assert admin_cliente.get("/api/packages/mine").status_code == 401
    assert admin_cliente.get("/admin", follow_redirects=False).status_code == 303
    assert super_cliente.get("/api/plataforma/asistente/export-token/estado").status_code == 200


def test_perfil_idioma_y_2fa_propia_mantienen_la_sesion(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente = _cliente()
    _login(cliente, usuario, codigo=codigo)
    hash_inicial = _sesion_hash(uid)
    assert hash_inicial

    r = cliente.patch("/api/perfil", json={"email": "sesion@example.com"})
    assert r.status_code == 200
    assert _sesion_hash(uid) == hash_inicial
    assert cliente.get("/api/packages/mine").status_code == 200

    r = cliente.post(
        "/idioma", data={"idioma": "en", "siguiente": "/"}, follow_redirects=False
    )
    assert r.status_code in (302, 303)
    assert _sesion_hash(uid) == hash_inicial
    assert cliente.get("/api/packages/mine").status_code == 200

    r = cliente.post("/api/me/2fa/setup/start", json={"actual": CLAVE})
    assert r.status_code == 200
    secreto = r.json()["secreto"]
    assert _sesion_hash(uid) == hash_inicial
    r = cliente.post("/api/me/2fa/setup/verify", json={"code": _codigo_actual(secreto)})
    assert r.status_code == 200
    assert _sesion_hash(uid) == hash_inicial
    r = cliente.post("/api/me/2fa/backup/regenerar", json={"actual": CLAVE})
    assert r.status_code == 200
    assert _sesion_hash(uid) == hash_inicial
    r = cliente.post("/api/me/2fa/disable", json={"actual": CLAVE})
    assert r.status_code == 200
    assert _sesion_hash(uid) == hash_inicial
    assert cliente.get("/api/packages/mine").status_code == 200


def test_guarda_y_superadmin_de_plataforma_tambien_tienen_sesion_unica(entorno):
    conjunto_id, codigo = entorno.crear_conjunto()
    guarda_usuario, _guarda_id = entorno.crear_usuario(
        "guarda", role="guarda", conjunto_id=conjunto_id
    )
    guarda_a = _cliente()
    guarda_b = _cliente()
    _login(guarda_a, guarda_usuario, codigo=codigo)
    assert guarda_a.get("/guarda/paquetes").status_code == 200
    _login(guarda_b, guarda_usuario, codigo=codigo)
    assert guarda_a.get("/guarda/paquetes", follow_redirects=False).status_code == 303
    assert guarda_b.get("/guarda/paquetes").status_code == 200

    super_usuario, _super_id = entorno.crear_usuario(
        "jefe", role=ROLE_SUPERADMIN, conjunto_id=None
    )
    super_a = _cliente()
    super_b = _cliente()
    _login(super_a, super_usuario, codigo=CODIGO_PLATAFORMA)
    assert super_a.get("/plataforma").status_code == 200
    _login(super_b, super_usuario, codigo=CODIGO_PLATAFORMA)
    assert super_a.get("/plataforma", follow_redirects=False).status_code == 303
    assert super_a.get("/plataforma", follow_redirects=False).headers["location"] == "/login"
    assert super_b.get("/plataforma").status_code == 200

    # API con validación manual de sesión (exportación del asistente) también
    # responde 401 con el código estable.
    r_export = super_a.get("/api/plataforma/asistente/exportar?formato=json")
    assert r_export.status_code == 401
    assert r_export.headers.get("X-Vie-Error") == "sesion_reemplazada"
    assert r_export.json()["detail"] == DETALLE_ES


def test_logs_registran_reemplazo_e_invalidacion_sin_ruido(entorno, caplog):
    conjunto_id, codigo = entorno.crear_conjunto()
    usuario, uid = entorno.crear_usuario(conjunto_id=conjunto_id)
    cliente_a = _cliente()
    cliente_b = _cliente()

    with caplog.at_level(logging.INFO, logger="vie"):
        _login(cliente_a, usuario, codigo=codigo)
        primer_login = caplog.text
        caplog.clear()

        _login(cliente_b, usuario, codigo=codigo)
        reemplazo = caplog.text
        caplog.clear()

        # Peticiones rechazadas y renders de /login no registran nada.
        cliente_a.get("/residente", follow_redirects=False)
        cliente_a.get("/api/packages/mine")
        cliente_a.get("/login")
        assert "sesion_" not in caplog.text
        caplog.clear()

        # Logout del desplazado no invalida la sesión vigente ni registra.
        cliente_a.get("/logout")
        assert "sesion_invalidada" not in caplog.text
        assert _sesion_hash(uid)
        caplog.clear()

        cliente_b.get("/logout")
        invalidacion = caplog.text

    assert "sesion_reemplazada" not in primer_login
    assert reemplazo.count("sesion_reemplazada") == 1
    assert "sesion_reemplazada usuario=" in reemplazo
    assert f"conjunto={codigo}" in reemplazo
    assert invalidacion.count("sesion_invalidada") == 1
    assert "sesion_invalidada usuario=" in invalidacion
    assert f"conjunto={codigo}" in invalidacion
    for texto in (primer_login, reemplazo, invalidacion):
        assert "vie_session" not in texto
        assert "sid=" not in texto


def test_columna_sesion_hash_existe_en_el_esquema():
    columnas = {c["name"] for c in inspect(main_mod.engine).get_columns("users")}
    assert "sesion_hash" in columnas

def test_reset_2fa_de_consola_limpia_sesion_hash(entorno, monkeypatch):
    import sys

    import seed_platform

    super_usuario, super_id = entorno.crear_usuario(
        "jefe", role=ROLE_SUPERADMIN, conjunto_id=None
    )
    cliente = _cliente()
    assert _login(cliente, super_usuario, codigo=CODIGO_PLATAFORMA).status_code == 303
    assert cliente.get("/plataforma").status_code == 200
    assert _sesion_hash(super_id)

    monkeypatch.setattr(
        sys,
        "argv",
        ["seed_platform.py", "--reset-2fa", "--usuario", super_usuario],
    )
    assert seed_platform.main() == 0
    assert _sesion_hash(super_id) is None
    r = cliente.get("/plataforma", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_migracion_de_sesion_hash_es_idempotente(tmp_path, monkeypatch):
    motor = create_engine(f"sqlite:///{tmp_path / 'vie_vieja.db'}")
    try:
        with motor.begin() as conn:
            conn.exec_driver_sql(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(80))"
            )
            conn.exec_driver_sql(
                "INSERT INTO users (id, username) VALUES (1, 'cuenta_vieja')"
            )
        monkeypatch.setattr(main_mod, "engine", motor)
        main_mod._agregar_sesion_hash_usuario()
        columnas = {c["name"] for c in inspect(motor).get_columns("users")}
        assert "sesion_hash" in columnas
        with motor.connect() as conn:
            fila = conn.exec_driver_sql(
                "SELECT username, sesion_hash FROM users WHERE id = 1"
            ).first()
        assert tuple(fila) == ("cuenta_vieja", None)

        # Segunda llamada: no falla y conserva los datos.
        main_mod._agregar_sesion_hash_usuario()
        with motor.connect() as conn:
            assert conn.exec_driver_sql("SELECT COUNT(*) FROM users").scalar() == 1
    finally:
        motor.dispose()
