import os

from sqlalchemy.engine import make_url

# En local los tests usan SQLite. Para correr la misma suite contra otra base
# (CI usa PostgreSQL) hay que definir explícitamente VIE_TEST_DATABASE_URL y el
# nombre de la base debe contener "test": nunca se toma VIE_DATABASE_URL real.
_url_pruebas = os.environ.get("VIE_TEST_DATABASE_URL")
if _url_pruebas:
    _nombre_base = make_url(_url_pruebas).database or ""
    if "test" not in _nombre_base.lower():
        raise RuntimeError(
            "VIE_TEST_DATABASE_URL debe apuntar a una base de pruebas cuyo nombre contenga 'test'"
        )
    if os.environ.get("VIE_TEST_DB_RESET") != "1":
        raise RuntimeError(
            "Define VIE_TEST_DB_RESET=1 para confirmar que la suite puede borrar el esquema de esa base"
        )
    os.environ["VIE_DATABASE_URL"] = _url_pruebas
else:
    os.environ["VIE_DATABASE_URL"] = "sqlite:///./test_vie.db"
os.environ["VIE_SECRET"] = "test-secret-vie"
os.environ["VIE_RATE_LIMIT"] = "0"  # los tests hacen muchos intentos seguidos
os.environ["VIE_ENFORCE_ADMIN_2FA"] = "0"  # los tests generales entran sin 2FA; test_2fa.py lo activa
# Los tests nunca abren red de notificaciones: el .env local puede tener
# credenciales reales y un paquete registrado dispararía un correo de verdad.
# Se dejan vacías (no pop) para que load_dotenv, que no pisa claves existentes,
# no las reponga desde .env.
for _variable in (
    "VIE_SMTP_HOST",
    "VIE_SMTP_PORT",
    "VIE_SMTP_USER",
    "VIE_SMTP_PASSWORD",
    "VIE_SMTP_FROM",
    "VIE_SMTP_TLS",
    "VIE_WHATSAPP_SID",
    "VIE_WHATSAPP_TOKEN",
    "VIE_WHATSAPP_FROM",
    "VIE_WHATSAPP_MODO",
    "VIE_CREDENTIALS_KEY",
    "RENDER_EXTERNAL_URL",
    "RAILWAY_ENVIRONMENT_NAME",
    "RAILWAY_GIT_COMMIT_SHA",
    "RAILWAY_PUBLIC_DOMAIN",
    "VIE_DEVELOPER_EMAIL",
    "VIE_CORREO_IMAP_HOST",
    "VIE_CORREO_IMAP_PUERTO",
    "VIE_CORREO_IMAP_USUARIO",
    "VIE_CORREO_IMAP_PASSWORD",
    "VIE_CORREO_IMAP_CARPETAS",
    "VIE_CORREO_REMITENTES_PERMITIDOS",
    "VIE_CORREO_AUTHSERV_ID",
    "VIE_CORREO_STAGING_DIR",
    "VIE_CORREO_STAGING_MAX_BYTES",
    "VIE_AGENTE_API_KEY",
    "VIE_AGENTE_MODELO",
    "VIE_AGENTE_URL",
    "VIE_AGENTE_VISION",
    "VIE_ENV",
    "VIE_WIKI_DIR",
    "VIE_WIKI_REMOTE",
    "VIE_WIKI_TOKEN",
    "VIE_WIKI_ALLOW_LOCAL",
    "VIE_WIKI_SHA",
    "VIE_WIKI_DRY_RUN",
    "VIE_WIKI_USER",
    "VIE_WIKI_CACHE_DIR",
    "VIE_WIKI_BRANCH",
    "VIE_MERCADOPAGO_ACCESS_TOKEN_TEST",
    "VIE_MERCADOPAGO_ACCESS_TOKEN_PROD",
    "VIE_MERCADOPAGO_WEBHOOK_SECRET_TEST",
    "VIE_MERCADOPAGO_WEBHOOK_SECRET_PROD",
    "VIE_MERCADOPAGO_API_BASE",
    "VIE_SUSCRIPCION_PRECIO_COP",
    "VIE_SUSCRIPCION_LIMITE_USUARIOS",
    "VIE_SUSCRIPCION_MAX_CONJUNTOS_ORGANIZACION",
    "VIE_SUSCRIPCION_DIAS_GRACIA",
    "VIE_SOPORTE_EMAIL",
    "VIE_PRUEBA_HABILITADA",
    "VIE_PRUEBA_DIAS",
    "VIE_PRUEBA_LIMITE_USUARIOS",
    "VIE_PRUEBA_DIAS_AVISO",
    "VIE_PRUEBA_HMAC_KEY",
):
    os.environ[_variable] = ""
# La suite usa la wiki versionada y permite remotos locales solo en pruebas.
os.environ["VIE_WIKI_DIR"] = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "wiki"
)
os.environ["VIE_WIKI_ALLOW_LOCAL"] = "1"

import bcrypt
import pytest
from fastapi.testclient import TestClient

from app.auth import hash_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Conjunto, Organization, User

DB_FILE = "test_vie.db"
CONJUNTO_TEST = "test"  # código del conjunto donde viven los usuarios seed


def conjunto_test_id() -> int:
    """Id del conjunto de los usuarios seed: todo test escribe en ese conjunto."""
    with SessionLocal() as db:
        conjunto = db.query(Conjunto).filter(Conjunto.code == CONJUNTO_TEST).first()
        if conjunto is None:
            pytest.fail(f"Falta el conjunto '{CONJUNTO_TEST}': revisa el fixture database")
        return conjunto.id


@pytest.fixture(scope="session", autouse=True)
def bcrypt_rapido():
    """Baja el costo de bcrypt solo en pruebas: el login no debe dominar la suite.

    Aplica solo a llamadas por atributo (`bcrypt.gensalt`), que es como lo usa
    `app/auth.py`; una referencia importada antes de montar el fixture conserva
    el costo real.
    """
    original = bcrypt.gensalt

    def gensalt_rapido(*args, **kwargs):
        if not args and "rounds" not in kwargs:
            kwargs["rounds"] = 4
        return original(*args, **kwargs)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(bcrypt, "gensalt", gensalt_rapido)
        yield


@pytest.fixture(scope="session", autouse=True)
def database(bcrypt_rapido):
    if engine.dialect.name == "sqlite" and os.path.exists(DB_FILE):
        os.remove(DB_FILE)
    if engine.dialect.name != "sqlite":
        # En PostgreSQL no hay archivo que borrar: limpia el esquema para que
        # el seed sea idempotente aunque la base se reutilice.
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    org = Organization(name="Organización Test")
    conjunto = Conjunto(name="Conjunto Test", code=CONJUNTO_TEST, organization=org)
    db.add_all(
        [
            User(username="admin1", password_hash=hash_password("clave123"), nombres="Administración", apellidos="General", role="admin", conjunto=conjunto),
            User(username="guarda1", password_hash=hash_password("clave123"), nombres="Guarda", apellidos="de Turno", role="guarda", conjunto=conjunto),
            User(username="residente1", password_hash=hash_password("clave123"), nombres="Residenta", apellidos="Uno", role="residente", conjunto=conjunto, tower="1", apartment="101"),
            User(username="residente2", password_hash=hash_password("clave123"), nombres="Residente", apellidos="Dos", role="residente", conjunto=conjunto, tower="2", apartment="202"),
        ]
    )
    db.commit()
    db.close()
    yield
    if engine.dialect.name != "sqlite":
        Base.metadata.drop_all(engine)
    engine.dispose()
    if engine.dialect.name == "sqlite" and os.path.exists(DB_FILE):
        os.remove(DB_FILE)


@pytest.fixture
def client():
    return TestClient(app)


def login(client: TestClient, username: str, password: str = "clave123", conjunto: str = CONJUNTO_TEST):
    r = client.post(
        "/login",
        data={"conjunto": conjunto, "username": username, "password": password},
        headers={"Origin": "http://testserver"},
        follow_redirects=False,
    )
    assert r.status_code == 303, f"login de {username} en el conjunto '{conjunto}' falló con {r.status_code}"


def crear_cuenta_activa(
    username: str,
    *,
    role: str = "residente",
    nombres: str = "Prueba",
    apellidos: str = "Prueba",
    password: str = "clave123",
    tower: str | None = None,
    apartment: str | None = None,
    celular: str | None = None,
    email: str | None = None,
    conjunto_id: int | None = None,
) -> int:
    """Alta directa en BD para pruebas que solo necesitan una cuenta operativa.

    No usa la API de invitación: las pruebas de altas conservan su propio flujo.
    """
    username = username.strip().lower()
    with SessionLocal() as db:
        cid = conjunto_test_id() if conjunto_id is None else conjunto_id
        existente = (
            db.query(User)
            .filter(User.conjunto_id == cid, User.username == username)
            .first()
        )
        if existente is not None:
            return existente.id
        cuenta = User(
            username=username,
            password_hash=hash_password(password),
            nombres=nombres,
            apellidos=apellidos,
            role=role,
            conjunto_id=cid,
            tower=tower,
            apartment=apartment,
            celular=celular,
            email=email,
            active=True,
        )
        db.add(cuenta)
        db.commit()
        db.refresh(cuenta)
        return cuenta.id
