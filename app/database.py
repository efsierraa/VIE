import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

SQLITE_POR_DEFECTO = "sqlite:///./vie.db"


def en_produccion(env) -> bool:
    """Indica si la app corre en producción.

    Railway inyecta `RAILWAY_ENVIRONMENT_NAME` en todos los entornos; solo el
    entorno llamado `production` es producción. `VIE_ENV=production` permite
    marcar producción en otros proveedores o en un entorno de Railway con otro
    nombre.
    """
    railway = (env.get("RAILWAY_ENVIRONMENT_NAME") or "").strip().lower()
    return railway == "production" or (
        env.get("VIE_ENV") or ""
    ).strip().lower() == "production"


def resolver_database_url(env) -> str:
    """URL de la base de datos, o error si producción no la define.

    En producción (Railway o VIE_ENV=production) SQLite sería un archivo efímero:
    perder todo al redesplegar. Por eso la URL es obligatoria ahí.
    """
    url = env.get("VIE_DATABASE_URL")
    if url:
        return url
    if en_produccion(env):
        raise RuntimeError(
            "Falta VIE_DATABASE_URL: en producción la app no arranca sobre SQLite "
            "efímera. En Railway define VIE_DATABASE_URL como referencia a la "
            "variable DATABASE_URL del servicio Postgres."
        )
    return SQLITE_POR_DEFECTO


TIEMPO_CONEXION_SEGUNDOS = 10


def _motor_de(url: str) -> str:
    """Nombre de dialecto normalizado: `postgres://` y `postgresql://` son iguales."""
    motor = make_url(url).get_backend_name()
    return "postgresql" if motor == "postgres" else motor


def argumentos_conexion(url: str) -> dict:
    """Argumentos de conexión por motor.

    En Postgres el timeout evita que un arranque quede colgado esperando a la
    base (Postgres de Railway suspendido o red caída) antes de abrir el puerto HTTP.
    """
    motor = _motor_de(url)
    if motor == "sqlite":
        return {"check_same_thread": False}
    if motor == "postgresql":
        return {"connect_timeout": TIEMPO_CONEXION_SEGUNDOS}
    return {}


load_dotenv()  # local: lee .env (no rastreado); en Railway no existe y es un no-op
DATABASE_URL = resolver_database_url(os.environ)
MOTOR_DATABASE = _motor_de(DATABASE_URL)

engine = create_engine(
    DATABASE_URL,
    connect_args=argumentos_conexion(DATABASE_URL),
    pool_pre_ping=MOTOR_DATABASE == "postgresql",
)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
