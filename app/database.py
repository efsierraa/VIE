import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

SQLITE_POR_DEFECTO = "sqlite:///./vie.db"


def resolver_database_url(env) -> str:
    """URL de la base de datos, o error si producción no la define.

    En producción (Render o VIE_ENV=production) SQLite sería un archivo efímero:
    perder todo al redesplegar. Por eso la URL es obligatoria ahí.
    """
    url = env.get("VIE_DATABASE_URL")
    if url:
        return url
    en_produccion = "RENDER" in env or env.get("VIE_ENV") == "production"
    if en_produccion:
        raise RuntimeError(
            "Falta VIE_DATABASE_URL: en producción la app no arranca sobre SQLite "
            "efímera. Configura la URL de Postgres en Render (render.yaml la marca "
            "sync: false)."
        )
    return SQLITE_POR_DEFECTO


TIEMPO_CONEXION_SEGUNDOS = 10


MOTORES_POSTGRES = {"postgres", "postgresql"}


def opciones_conexion(url: str) -> dict:
    """Argumentos de conexión por motor.

    En Postgres el timeout evita que un arranque quede colgado esperando a la
    base (Neon suspendido o red caída) antes de abrir el puerto HTTP.
    """
    motor = make_url(url).get_backend_name()
    if motor == "sqlite":
        return {"check_same_thread": False}
    if motor in MOTORES_POSTGRES:
        return {"connect_timeout": TIEMPO_CONEXION_SEGUNDOS}
    return {}


load_dotenv()  # local: lee .env (no rastreado); en Render no existe y es un no-op
DATABASE_URL = resolver_database_url(os.environ)
MOTOR_DATABASE = make_url(DATABASE_URL).get_backend_name()

engine = create_engine(
    DATABASE_URL,
    connect_args=opciones_conexion(DATABASE_URL),
    pool_pre_ping=MOTOR_DATABASE in MOTORES_POSTGRES,
)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
