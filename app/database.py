from contextlib import contextmanager
import logging
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

from app.utils import en_produccion

log = logging.getLogger("vie")

SQLITE_POR_DEFECTO = "sqlite:///./vie.db"

TIEMPO_CONEXION_SEGUNDOS = 10
POOL_SIZE_DEFECTO = 10
POOL_MAX_OVERFLOW_DEFECTO = 20
POOL_RECYCLE_SEGUNDOS_DEFECTO = 1800
POOL_TIMEOUT_SEGUNDOS_DEFECTO = 30
STATEMENT_TIMEOUT_MS_DEFECTO = 30000
SQLITE_BUSY_TIMEOUT_MS = 15000

# Claves enteras fijas para pg_try_advisory_lock (64-bit signed int).
LOCK_DDL_ESQUEMA = 841001
LOCK_MANTENIMIENTO = 841002
LOCK_RETENCION = 841003
LOCK_RECORDATORIOS = 841004


def _entero_entorno(env, nombre: str, defecto: int, minimo: int = 0, maximo: int | None = None) -> int:
    bruto = env.get(nombre)
    if bruto is None or str(bruto).strip() == "":
        return defecto
    try:
        valor = int(str(bruto).strip())
    except (TypeError, ValueError):
        return defecto
    if valor < minimo:
        return defecto
    if maximo is not None and valor > maximo:
        return maximo
    return valor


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


def opciones_pool(url: str, env=None) -> dict:
    """Opciones explícitas del pool de conexiones según dialecto y entorno."""
    entorno = os.environ if env is None else env
    motor = _motor_de(url)
    if motor != "postgresql":
        return {}
    return {
        "pool_size": _entero_entorno(entorno, "VIE_DB_POOL_SIZE", POOL_SIZE_DEFECTO, minimo=1, maximo=200),
        "max_overflow": _entero_entorno(entorno, "VIE_DB_MAX_OVERFLOW", POOL_MAX_OVERFLOW_DEFECTO, minimo=0, maximo=200),
        "pool_recycle": _entero_entorno(entorno, "VIE_DB_POOL_RECYCLE", POOL_RECYCLE_SEGUNDOS_DEFECTO, minimo=30),
        "pool_timeout": _entero_entorno(entorno, "VIE_DB_POOL_TIMEOUT", POOL_TIMEOUT_SEGUNDOS_DEFECTO, minimo=1),
        # LIFO reutiliza las conexiones más recientes y permite reciclar antes
        # las ociosas tras picos de tráfico.
        "pool_use_lifo": True,
    }


def _configurar_eventos_conexion(motor_engine, url: str, env=None) -> None:
    entorno = os.environ if env is None else env
    motor = _motor_de(url)
    if motor == "sqlite":
        parsed = make_url(url)
        en_memoria = not parsed.database or parsed.database == ":memory:"
        wal_aplicado = False

        @event.listens_for(motor_engine, "connect")
        def _pragmas_sqlite(dbapi_conn, _conn_record):
            nonlocal wal_aplicado
            if getattr(dbapi_conn, "in_transaction", False):
                return
            cursor = dbapi_conn.cursor()
            try:
                cursor.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS}")
                if not en_memoria:
                    if not wal_aplicado:
                        cursor.execute("PRAGMA journal_mode=WAL")
                        wal_aplicado = True
                    cursor.execute("PRAGMA synchronous=NORMAL")
            except Exception as exc:
                log.warning("sqlite_pragma_error tipo=%s", type(exc).__name__)
            finally:
                cursor.close()
    elif motor == "postgresql":
        timeout_ms = _entero_entorno(
            entorno, "VIE_DB_STATEMENT_TIMEOUT_MS", STATEMENT_TIMEOUT_MS_DEFECTO, minimo=0
        )
        if timeout_ms > 0:

            @event.listens_for(motor_engine, "connect")
            def _timeout_postgres(dbapi_conn, _conn_record):
                cursor = dbapi_conn.cursor()
                try:
                    cursor.execute(f"SET statement_timeout = {timeout_ms}")
                except Exception as exc:
                    log.warning("pg_statement_timeout_error tipo=%s", type(exc).__name__)
                    return
                finally:
                    cursor.close()
                # En psycopg 3 un SET sobre conexión con autocommit=False inicia
                # transacción (INTRANS); confirmar deja la conexión IDLE para
                # que SQLAlchemy pueda activar isolation_level="AUTOCOMMIT".
                if getattr(dbapi_conn, "autocommit", None) is False:
                    dbapi_conn.commit()


load_dotenv()  # local: lee .env (no rastreado); en Railway no existe y es un no-op
DATABASE_URL = resolver_database_url(os.environ)
MOTOR_DATABASE = _motor_de(DATABASE_URL)

engine = create_engine(
    DATABASE_URL,
    connect_args=argumentos_conexion(DATABASE_URL),
    pool_pre_ping=MOTOR_DATABASE == "postgresql",
    **opciones_pool(DATABASE_URL, os.environ),
)
_configurar_eventos_conexion(engine, DATABASE_URL, os.environ)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
Base = declarative_base()


@contextmanager
def advisory_lock_pg(clave: int, *, motor=None):
    """Adquiere un advisory lock en PostgreSQL sobre una conexión dedicada.

    Garantiza adquirir y liberar `pg_try_advisory_lock`/`pg_advisory_unlock`
    sobre la misma conexión dentro de `try/finally`. En SQLite devuelve True
    sin bloquear.
    """
    objetivo = engine if motor is None else motor
    if objetivo.dialect.name != "postgresql":
        yield True
        return
    conn = objetivo.execution_options(isolation_level="AUTOCOMMIT").connect()
    adquirido = False
    try:
        adquirido = bool(
            conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": int(clave)}).scalar()
        )
        yield adquirido
    finally:
        if adquirido:
            try:
                conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": int(clave)})
            except Exception as exc:
                log.warning(
                    "pg_advisory_unlock_error clave=%s tipo=%s",
                    clave,
                    type(exc).__name__,
                )
        try:
            conn.close()
        except Exception as exc:
            log.warning("pg_advisory_close_error clave=%s tipo=%s", clave, type(exc).__name__)


def desactivar_statement_timeout(conn) -> None:
    """Desactiva `statement_timeout` en la sesión/transacción PG de mantenimiento."""
    if conn.dialect.name == "postgresql":
        conn.exec_driver_sql("SET statement_timeout = 0")


def restaurar_statement_timeout(conn, env=None) -> None:
    """Restaura `statement_timeout` antes de devolver la conexión PG al pool."""
    if conn.dialect.name != "postgresql":
        return
    entorno = os.environ if env is None else env
    timeout_ms = _entero_entorno(
        entorno, "VIE_DB_STATEMENT_TIMEOUT_MS", STATEMENT_TIMEOUT_MS_DEFECTO, minimo=0
    )
    try:
        if getattr(conn, "in_transaction", lambda: False)():
            conn.rollback()
        conn.exec_driver_sql(f"SET statement_timeout = {timeout_ms}")
        if getattr(conn, "in_transaction", lambda: False)():
            conn.commit()
    except Exception as exc:
        log.warning("pg_restaurar_statement_timeout_error tipo=%s", type(exc).__name__)


@contextmanager
def sin_statement_timeout(conn, env=None):
    """Contexto que desactiva `statement_timeout` en PG y lo restaura en `finally`."""
    desactivar_statement_timeout(conn)
    if conn.dialect.name == "postgresql" and getattr(conn, "in_transaction", lambda: False)():
        conn.commit()
    try:
        yield
    finally:
        restaurar_statement_timeout(conn, env=env)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
