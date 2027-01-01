import asyncio
import hashlib
import hmac
import html
import json
import logging
import os
import posixpath
import re
import sys
import threading
import time
import traceback
import uuid
from contextlib import asynccontextmanager, contextmanager, suppress
from urllib.parse import unquote, urlparse

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import String, inspect, text
from starlette.background import BackgroundTasks
from sqlalchemy.exc import (
    DBAPIError,
    IntegrityError,
    InterfaceError,
    OperationalError,
    SQLAlchemyError,
    TimeoutError as SQLAlchemyTimeoutError,
)

from app import (
    almacenamiento,
    estadisticas_web,
    i18n,
    integraciones,
    limitador,
    mercadopago,
    monitoreo_escala,
    pii,
    pruebas_gratuitas,
    recordatorios,
    retencion_suscripciones,
)
from app.auth import SinConjuntoActivo, SuscripcionVencida, current_user_or_none
from app.contactos import ContactoInvalido
from app.database import (
    LOCK_DDL_ESQUEMA,
    LOCK_MANTENIMIENTO,
    LOCK_RETENCION,
    Base,
    SessionLocal,
    advisory_lock_pg,
    desactivar_statement_timeout,
    engine,
    restaurar_statement_timeout,
    sin_statement_timeout,
)
from app.models import (
    ROLE_ADMIN,
    ROLE_ORG_ADMIN,
    ROLE_SUPERADMIN,
    User,
    generar_codigo_organizacion,
    normalizar_busqueda_institucional,
)
from app.origen import exigir_origen
from app.paises import PAIS_DEFECTO
from app.routers import api, suscripciones_api, web
from app.tenancy import es_admin_conjunto, validar_codigo
from app.utils import utcnow


class _JsonFormatter(logging.Formatter):
    """Logs JSON a stdout: Railpack los envía al visor de logs de Railway."""

    def format(self, record: logging.LogRecord) -> str:
        mensaje = record.getMessage()
        if not getattr(record, "_vie_pii_redactado", False):
            mensaje = pii.redactar_pii(mensaje)
        return json.dumps(
            {
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
                "level": record.levelname.lower(),
                "logger": record.name,
                "msg": mensaje,
            },
            ensure_ascii=False,
        )


class _RedactarPiiFilter(logging.Filter):
    """Quita PII de los registros antes de cualquier handler o captura de pruebas."""

    def filter(self, record: logging.LogRecord) -> bool:
        if getattr(record, "_vie_pii_redactado", False):
            return True
        try:
            record.msg = pii.redactar_pii(record.getMessage())
            record.args = ()
            record._vie_pii_redactado = True
        except Exception as exc:
            # Nunca emitir el mensaje original si falla la redacción; se
            # conserva el formato JSON de los logs de Railway.
            sys.stderr.write(
                json.dumps(
                    {
                        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "level": "error",
                        "logger": record.name,
                        "msg": "vie_log_redaccion_fallida",
                        "tipo": type(exc).__name__,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            record.msg = "vie_log_redaccion_fallida"
            record.args = ()
            record._vie_pii_redactado = True
        return True


_handler = logging.StreamHandler()
_handler.setFormatter(_JsonFormatter())
_handler.addFilter(_RedactarPiiFilter())
_vie_log = logging.getLogger("vie")
_vie_log.handlers = [_handler]
_vie_log.addFilter(_RedactarPiiFilter())
_vie_log.setLevel(logging.INFO)
_vie_log.propagate = False

def _relajar_full_name_legado(eng) -> bool:
    """full_name es legado: en la BD vieja (Postgres) quedó NOT NULL y provoca
    NotNullViolation en todo INSERT de usuario nuevo (SQLite no la exige)."""
    if eng.dialect.name != "postgresql":
        return False
    col = next((c for c in inspect(eng).get_columns("users") if c["name"] == "full_name"), None)
    if col is None or col["nullable"]:
        return False
    with eng.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE users ALTER COLUMN full_name DROP NOT NULL")
    return True


def _ampliar_entity_uuid(eng) -> bool:
    """edit_logs.entity_uuid también guarda usernames e ids de conjunto, no solo uuids.

    Un username puede llegar a 50 caracteres y la columna nació VARCHAR(36): en
    Postgres el INSERT de auditoría fallaría para esos casos. Se amplía sin tocar
    los datos; en SQLite no hay largo efectivo."""
    if eng.dialect.name != "postgresql":
        return False
    col = next((c for c in inspect(eng).get_columns("edit_logs") if c["name"] == "entity_uuid"), None)
    if col is None:
        return False
    largo = getattr(col["type"], "length", None)
    if largo is None or largo >= 80:
        return False
    try:
        with eng.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE edit_logs ALTER COLUMN entity_uuid TYPE VARCHAR(80)")
    except OperationalError:
        # Otro worker pudo ampliarla entre la inspección y el ALTER.
        col = next((c for c in inspect(eng).get_columns("edit_logs") if c["name"] == "entity_uuid"), None)
        largo = getattr(col["type"], "length", None) if col is not None else None
        if largo is None or largo < 80:
            raise
    return True


def _hay_indice_pool(conn) -> bool:
    """Verificación cruda del índice anti-duplicados de piscina (por dialecto)."""
    if engine.dialect.name == "postgresql":
        return (
            conn.exec_driver_sql("SELECT 1 FROM pg_indexes WHERE indexname = 'uq_pool_nino_abierto'").first()
            is not None
        )
    return (
        conn.exec_driver_sql(
            "SELECT 1 FROM sqlite_master WHERE type = 'index' AND name = 'uq_pool_nino_abierto'"
        ).first()
        is not None
    )


def _indice_pool_es_hash(conn) -> bool:
    """True si el índice de piscina ya apunta a la columna HMAC ciega."""
    if engine.dialect.name == "postgresql":
        fila = conn.exec_driver_sql(
            "SELECT i.indisunique, i.indpred IS NOT NULL, "
            "pg_get_indexdef(i.indexrelid) "
            "FROM pg_index i "
            "JOIN pg_class c ON c.oid = i.indexrelid "
            "WHERE c.relname = 'uq_pool_nino_abierto'"
        ).first()
        if fila is None:
            return False
        definicion = str(fila[2]).lower()
        return bool(
            fila[0]
            and fila[1]
            and "menor_nombre_hash" in definicion
            and "acompanante_acceso_id" in definicion
        )
    indices = conn.exec_driver_sql("PRAGMA index_list('pool_access')").all()
    if not any(len(fila) > 1 and fila[1] == "uq_pool_nino_abierto" for fila in indices):
        return False
    filas = conn.exec_driver_sql(
        "PRAGMA index_info('uq_pool_nino_abierto')"
    ).all()
    return [str(fila[2]).lower() for fila in filas if len(fila) > 2] == [
        "acompanante_acceso_id",
        "menor_nombre_hash",
    ]


def _hay_indice(conn, nombre: str) -> bool:
    """Verificación cruda de un índice por nombre (por dialecto)."""
    if engine.dialect.name == "postgresql":
        return conn.exec_driver_sql(
            "SELECT 1 FROM pg_indexes WHERE indexname = %s", (nombre,)
        ).first() is not None
    return conn.exec_driver_sql(
        "SELECT 1 FROM sqlite_master WHERE type = 'index' AND name = ?", (nombre,)
    ).first() is not None


def _agregar_columnas_conjunto_id() -> None:
    """Agrega `conjunto_id` a las tablas operativas de una base vieja.

    `create_all` no toca tablas existentes: en una base anterior a multi-conjunto
    la columna falta y el ORM la pide en cada SELECT. Va antes de cualquier
    consulta ORM de `_ensure_schema` por eso mismo."""
    insp = inspect(engine)
    for tabla in ("users", "visits", "packages", "pool_access", "edit_logs"):
        if "conjunto_id" not in {c["name"] for c in insp.get_columns(tabla)}:
            sentencia = (
                f"ALTER TABLE {tabla} ADD COLUMN IF NOT EXISTS conjunto_id INTEGER"
                if engine.dialect.name == "postgresql"
                else f"ALTER TABLE {tabla} ADD COLUMN conjunto_id INTEGER"
            )
            try:
                with engine.begin() as conn:
                    conn.exec_driver_sql(sentencia)
            except OperationalError:
                # Otro worker agregó la columna entre la inspección y el ALTER.
                if "conjunto_id" not in {c["name"] for c in inspect(engine).get_columns(tabla)}:
                    raise
        # El índice va aparte: si la columna la creó otro worker, igual se asegura.
        with engine.begin() as conn:
            conn.exec_driver_sql(f"CREATE INDEX IF NOT EXISTS ix_{tabla}_conjunto_id ON {tabla} (conjunto_id)")


def _agregar_pais_conjunto() -> None:
    """Agrega `conjuntos.pais` (ISO 3166-1 alfa-2) a una base existente.

    Los conjuntos anteriores a #226 quedan en Colombia (`PAIS_DEFECTO`); no se
    reescriben ni revalidan visitas, paquetes, cuentas ni documentos. En una
    base nueva la columna ya nace con default `PAIS_DEFECTO` desde el modelo.
    Idempotente para SQLite y PostgreSQL, y va antes de cualquier lectura ORM
    del arranque. Si la columna ya existe, no abre transacción de escritura."""
    columnas = {c["name"] for c in inspect(engine).get_columns("conjuntos")}
    if "pais" not in columnas:
        try:
            with engine.begin() as conn:
                # PAIS_DEFECTO está validado como ISO de dos letras en app/paises.py;
                # el DDL no admite un parámetro enlazado para DEFAULT.
                if not isinstance(PAIS_DEFECTO, str) or not re.fullmatch(
                    r"[A-Z]{2}", PAIS_DEFECTO
                ):
                    raise RuntimeError("PAIS_DEFECTO no es un código ISO de dos letras")
                pais_sql = PAIS_DEFECTO.replace("'", "''")
                existe = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
                conn.exec_driver_sql(
                    f"ALTER TABLE conjuntos ADD COLUMN {existe}pais VARCHAR(2) "
                    f"NOT NULL DEFAULT '{pais_sql}'"
                )
        except (SQLAlchemyError, RuntimeError) as exc:
            # Otro worker pudo agregar la columna entre la inspección y el ALTER.
            # La existencia real de la columna decide si fue una carrera, sin
            # depender del texto del error del driver.
            actuales = {c["name"] for c in inspect(engine).get_columns("conjuntos")}
            if "pais" not in actuales:
                _vie_log.warning(
                    "agregar_pais_conjunto_fallo tipo=%s detalle=%s",
                    type(exc).__name__,
                    exc,
                )
                raise
            _vie_log.warning(
                "agregar_pais_conjunto_carrera tipo=%s detalle=%s",
                type(exc).__name__,
                exc,
            )
    # Solo se repara si hay filas nulas o vacías; el arranque normal no abre
    # una transacción de escritura. Un fallo del UPDATE se propaga y no se
    # confunde con la carrera del ALTER.
    with engine.connect() as conn:
        necesita_reparar = (
            conn.execute(
                text(
                    "SELECT 1 FROM conjuntos "
                    "WHERE pais IS NULL OR TRIM(COALESCE(pais, '')) = '' LIMIT 1"
                )
            ).first()
            is not None
        )
    if necesita_reparar:
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE conjuntos SET pais = :pais "
                        "WHERE pais IS NULL OR TRIM(COALESCE(pais, '')) = ''"
                    ),
                    {"pais": PAIS_DEFECTO},
                )
        except SQLAlchemyError as exc:
            _vie_log.warning(
                "agregar_pais_conjunto_reparacion_error tipo=%s detalle=%s",
                type(exc).__name__,
                exc,
            )
            # Otro worker pudo reparar las filas o bloquear la base; solo se
            # tolera si ya no queda nada pendiente.
            with engine.connect() as conn:
                pendiente = (
                    conn.execute(
                        text(
                            "SELECT 1 FROM conjuntos "
                            "WHERE pais IS NULL OR TRIM(COALESCE(pais, '')) = '' LIMIT 1"
                        )
                    ).first()
                    is not None
                )
            if pendiente:
                raise
            _vie_log.warning("agregar_pais_conjunto_reparacion_carrera")


def _indices_unicos_sqlite(conn, tabla: str, columna: str) -> list[str]:
    """Índices únicos explícitos sobre una sola columna, sin reflejar expresiones.

    El inspector de SQLite avisa con un SAWarning al toparse con el índice
    funcional nuevo; PRAGMA lista solo los nombres y sus columnas."""
    nombres = []
    for fila in conn.exec_driver_sql(f"PRAGMA index_list('{tabla}')").all():
        nombre, unico, origen = fila[1], fila[2], fila[3]
        if not unico or origen != "c":
            continue  # los autoindex de UNIQUE/PK no se pueden quitar
        columnas = [c[2] for c in conn.exec_driver_sql(f"PRAGMA index_info('{nombre}')").all()]
        if columnas == [columna]:
            nombres.append(nombre)
    return nombres


def _codigos_conjunto_repetidos(conn) -> list[tuple[int, str]]:
    """Conjuntos cuyo código choca con otro al comparar en minúsculas."""
    return conn.execute(
        text(
            "SELECT id, code FROM conjuntos WHERE lower(code) IN ("
            "SELECT lower(code) FROM conjuntos GROUP BY lower(code) HAVING COUNT(*) > 1"
            ") ORDER BY lower(code), id"
        )
    ).all()


_ERROR_INDICE_CODIGOS = (
    "No se pudo crear el índice único de códigos de conjunto sobre lower(code); "
    "revisa permisos, bloqueos y conjuntos.code, y vuelve a arrancar."
)


def _error_codigos_conjunto_repetidos(filas: list[tuple[int, str]]) -> RuntimeError:
    """Error accionable: nombra los códigos en conflicto, no elige uno al azar."""
    detalle = ", ".join(f"'{codigo}' (id {conjunto_id})" for conjunto_id, codigo in filas[:10])
    if len(filas) > 10:
        detalle += f" y {len(filas) - 10} más"
    return RuntimeError(
        "Hay conjuntos con el mismo código sin distinguir mayúsculas: "
        f"{detalle}. Cambia el código de uno de ellos en conjuntos.code a un valor "
        "libre y vuelve a arrancar."
    )


def _retirar_indice_codigo_anterior() -> None:
    """Retira la unicidad case-sensitive anterior, que ya es redundante.

    El índice funcional se crea antes; si esta limpieza falla, la base conserva
    un índice de más y la app sigue arrancando. El aviso deja el motivo en el log."""
    try:
        if engine.dialect.name == "sqlite":
            with engine.begin() as conn:
                for nombre in _indices_unicos_sqlite(conn, "conjuntos", "code"):
                    conn.exec_driver_sql(f'DROP INDEX IF EXISTS "{nombre}"')
            return
        restricciones = [
            restriccion["name"]
            for restriccion in inspect(engine).get_unique_constraints("conjuntos")
            if list(restriccion.get("column_names") or []) == ["code"]
        ]
        indices = [
            indice["name"]
            for indice in inspect(engine).get_indexes("conjuntos")
            if indice.get("unique")
            and list(indice.get("column_names") or []) == ["code"]
            and not indice.get("duplicates_constraint")
        ]
        with engine.begin() as conn:
            # IF EXISTS: dos workers arrancando a la vez no se estorban. En
            # SQLite una restricción de tabla no se puede quitar en caliente.
            for nombre in restricciones:
                conn.exec_driver_sql(
                    f'ALTER TABLE conjuntos DROP CONSTRAINT IF EXISTS "{nombre}"'
                )
            for nombre in indices:
                conn.exec_driver_sql(f'DROP INDEX IF EXISTS "{nombre}"')
    except SQLAlchemyError as error:
        _vie_log.warning(
            "codigos_conjunto_indice_anterior_no_retirado tipo=%s error=%s",
            type(error).__name__,
            error,
        )


def _unificar_codigos_conjunto() -> None:
    """Unicidad de `conjuntos.code` sin distinguir mayúsculas (#116).

    El login consulta con `lower(code)`; un índice único sobre esa expresión
    frena a la base aunque un seed o una migración escriba `Norte` y `norte`.
    Idempotente: comprueba duplicados, crea el índice funcional si falta y,
    solo después, retira el índice case-sensitive anterior. Así nunca hay un
    momento sin unicidad sobre `code`."""
    with engine.begin() as conn:
        repetidos = _codigos_conjunto_repetidos(conn)
    if repetidos:
        raise _error_codigos_conjunto_repetidos(repetidos)

    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_conjuntos_code_lower "
                "ON conjuntos (lower(code))"
            )
    except (IntegrityError, OperationalError) as error:
        # `IF NOT EXISTS` no es atómico frente a otro worker en Postgres. Antes
        # de rendirse: ¿el índice ya está? Si no, el choque puede ser un
        # duplicado que entró entre la comprobación y el CREATE.
        with engine.begin() as conn:
            if _hay_indice(conn, "uq_conjuntos_code_lower"):
                _vie_log.info(
                    "codigos_conjunto_indice_ya_existente tipo=%s", type(error).__name__
                )
            else:
                _vie_log.warning(
                    "codigos_conjunto_indice_fallo tipo=%s error=%s",
                    type(error).__name__,
                    error,
                )
                repetidos = _codigos_conjunto_repetidos(conn)
                if repetidos:
                    raise _error_codigos_conjunto_repetidos(repetidos) from error
                raise RuntimeError(_ERROR_INDICE_CODIGOS) from error

    with engine.begin() as conn:
        if not _hay_indice(conn, "uq_conjuntos_code_lower"):
            raise RuntimeError(_ERROR_INDICE_CODIGOS)

    _retirar_indice_codigo_anterior()


def _agregar_whatsapp_habilitado() -> None:
    """Agrega el interruptor de WhatsApp a una base anterior a #47.

    `create_all` no toca una tabla existente. El ALTER aplica DEFAULT FALSE a la
    tabla y llena las filas existentes, así que nadie empieza a gastar tras el
    despliegue; en una base nueva la columna ya nace con ese default."""
    if "whatsapp_habilitado" in {c["name"] for c in inspect(engine).get_columns("conjuntos")}:
        return
    falso = "FALSE" if engine.dialect.name == "postgresql" else "0"
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                f"ALTER TABLE conjuntos ADD COLUMN whatsapp_habilitado BOOLEAN DEFAULT {falso} NOT NULL"
            )
    except SQLAlchemyError:
        # Otro worker agregó la columna entre la inspección y el ALTER.
        if "whatsapp_habilitado" not in {c["name"] for c in inspect(engine).get_columns("conjuntos")}:
            raise


def _agregar_email_habilitado() -> None:
    """Agrega el interruptor de correo por conjunto a una base existente.

    Nace encendido porque el correo no tiene costo por mensaje; si SMTP no está
    configurado o el maestro global está apagado, el envío no ocurre igual."""
    if "email_habilitado" in {c["name"] for c in inspect(engine).get_columns("conjuntos")}:
        return
    verdadero = "TRUE" if engine.dialect.name == "postgresql" else "1"
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                f"ALTER TABLE conjuntos ADD COLUMN email_habilitado BOOLEAN DEFAULT {verdadero} NOT NULL"
            )
    except SQLAlchemyError:
        # Otro worker agregó la columna entre la inspección y el ALTER.
        if "email_habilitado" not in {c["name"] for c in inspect(engine).get_columns("conjuntos")}:
            raise


def _error_columna_existente(error, columna: str) -> bool:
    """Detecta el error de una columna ya agregada por otro worker."""
    original = getattr(error, "orig", error)
    codigo = getattr(original, "pgcode", None) or getattr(original, "sqlstate", None)
    if codigo == "42701":  # PostgreSQL duplicate_column
        return True
    texto = str(original).lower()
    return "duplicate column" in texto or (
        columna.lower() in texto and "already exists" in texto
    )


def _agregar_zona_horaria_conjunto() -> None:
    """Agrega `conjuntos.zona_horaria` (IANA opcional) a una base existente.

    Los conjuntos existentes quedan en NULL y heredan la zona del perfil de su
    país (`Conjunto.pais`); no hay backfill. En una base nueva la columna nace
    desde el modelo. Idempotente para SQLite y PostgreSQL y va antes de leer el
    ORM del arranque."""
    columnas = {c["name"] for c in inspect(engine).get_columns("conjuntos")}
    if "zona_horaria" in columnas:
        return
    try:
        with engine.begin() as conn:
            existe = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            conn.exec_driver_sql(
                f"ALTER TABLE conjuntos ADD COLUMN {existe}zona_horaria VARCHAR(64)"
            )
    except SQLAlchemyError as exc:
        if _error_de_conexion(exc):
            raise
        actuales = {c["name"] for c in inspect(engine).get_columns("conjuntos")}
        if not _error_columna_existente(exc, "zona_horaria") or "zona_horaria" not in actuales:
            _vie_log.exception(
                "agregar_zona_horaria_conjunto_fallo tipo=%s detalle=%s",
                type(exc).__name__,
                exc,
            )
            raise RuntimeError(
                "No se pudo agregar la columna zona_horaria a conjuntos"
            ) from exc
        _vie_log.warning(
            "agregar_zona_horaria_conjunto_carrera tipo=%s detalle=%s",
            type(exc).__name__,
            exc,
        )


def _agregar_marca_organizacion_conjunto() -> None:
    """Agrega tema y logo_sha256 a organizations y conjuntos (idempotente).

    Columnas nullable: NULL significa marca VIE o heredar del nivel superior.
    `_ensure_schema` ejecuta `Base.metadata.create_all` antes de esta función:
    crea las tablas nuevas (`marca_logos`, `auditoria_marca_organizacion`), pero
    no toca tablas existentes. Va antes de cualquier lectura ORM del arranque.
    """
    for tabla, columnas in (
        ("organizations", ("tema", "logo_sha256")),
        ("conjuntos", ("tema", "logo_sha256")),
    ):
        if tabla not in set(inspect(engine).get_table_names()):
            continue
        for columna in columnas:
            actuales = {c["name"] for c in inspect(engine).get_columns(tabla)}
            if columna in actuales:
                continue
            try:
                with engine.begin() as conn:
                    existe = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
                    definicion = "VARCHAR(32)" if columna == "tema" else "VARCHAR(64)"
                    conn.exec_driver_sql(
                        f"ALTER TABLE {tabla} ADD COLUMN {existe}{columna} {definicion}"
                    )
            except SQLAlchemyError as exc:
                if _error_de_conexion(exc):
                    raise
                actuales = {c["name"] for c in inspect(engine).get_columns(tabla)}
                if not _error_columna_existente(exc, columna) or columna not in actuales:
                    _vie_log.exception(
                        "agregar_marca_columna_fallo tabla=%s columna=%s error=%s",
                        tabla,
                        columna,
                        type(exc).__name__,
                    )
                    raise RuntimeError(
                        f"No se pudo agregar {tabla}.{columna} de marca"
                    ) from exc
                _vie_log.warning(
                    "agregar_marca_columna_carrera tabla=%s columna=%s error=%s",
                    tabla,
                    columna,
                    type(exc).__name__,
                )


def _agregar_configuracion_ubicacion() -> None:
    """Agrega por conjunto el uso de torre y sus etiquetas (#227).

    Los conjuntos existentes conservan el comportamiento anterior: usan torre y
    mantienen las etiquetas «Torre» y «Apartamento». La migración es idempotente
    y no toca los valores guardados de usuarios, visitas, paquetes ni piscina.
    """
    existentes = {c["name"] for c in inspect(engine).get_columns("conjuntos")}
    faltantes = {"usa_torre", "etiqueta_torre", "etiqueta_apartamento"} - existentes
    if not faltantes:
        return
    verdadero = "TRUE" if engine.dialect.name == "postgresql" else "1"
    agregar = "ADD COLUMN IF NOT EXISTS" if engine.dialect.name == "postgresql" else "ADD COLUMN"
    sentencias = {
        "usa_torre": f"ALTER TABLE conjuntos {agregar} usa_torre BOOLEAN DEFAULT {verdadero} NOT NULL",
        "etiqueta_torre": (
            f"ALTER TABLE conjuntos {agregar} etiqueta_torre VARCHAR(40) "
            "DEFAULT 'Torre' NOT NULL"
        ),
        "etiqueta_apartamento": (
            f"ALTER TABLE conjuntos {agregar} etiqueta_apartamento VARCHAR(40) "
            "DEFAULT 'Apartamento' NOT NULL"
        ),
    }
    for columna in ("usa_torre", "etiqueta_torre", "etiqueta_apartamento"):
        if columna not in faltantes:
            continue
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql(sentencias[columna])
        except SQLAlchemyError as error:
            # En SQLite no hay IF NOT EXISTS para ADD COLUMN: otro worker pudo
            # agregar esta columna entre la inspección y el ALTER. Se tolera
            # solo si el error original es de columna duplicada y la columna
            # ya existe de verdad en la tabla; cualquier otro fallo se relanza.
            # Cada columna es una sentencia independiente, así un reintento
            # completa las faltantes.
            presentes = {c["name"] for c in inspect(engine).get_columns("conjuntos")}
            if not _error_columna_existente(error, columna) or columna not in presentes:
                _vie_log.exception(
                    "configuracion_ubicacion_migracion_fallo columna=%s original=%s",
                    columna,
                    error,
                )
                raise RuntimeError(
                    f"No se pudo agregar la columna {columna} a conjuntos"
                ) from error
            _vie_log.warning(
                "configuracion_ubicacion_columna_ya_existente columna=%s error=%s",
                columna,
                error,
            )


@contextmanager
def _transaccion_migracion_formato():
    """Transacción de la migración con lock de escritura inicial en SQLite."""
    if engine.dialect.name == "sqlite":
        conn = None
        try:
            conn = engine.connect()
            if conn.in_transaction():
                conn.rollback()
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            if conn is not None:
                conn.rollback()
            raise
        finally:
            if conn is not None:
                conn.close()
        return
    with engine.begin() as conn:
        yield conn


def _agregar_formato_codigo_conjunto() -> None:
    """Agrega `conjuntos.formato_codigo` y conserva la elección de administración (#248).

    La fuente de verdad es el conjunto. Si la columna falta, hereda el valor del
    administrador válido con mayor `id` de cada conjunto, prefiriendo
    administradores activos sobre inactivos; sin administrador válido queda
    `barras`. La migración solo corre cuando la columna falta: si ya existe no
    vuelve a copiar `users.formato_codigo`, porque administración pudo cambiarla
    después. Se ejecuta después de `_migrar_multiconjunto` (que rellena
    `users.conjunto_id` en bases previas a multi-conjunto). En PostgreSQL un
    advisory lock serializa el arranque de workers concurrentes; en SQLite la
    transacción abre con `BEGIN IMMEDIATE`, de modo que el segundo arranque
    espera el lock de escritura y, al entrar, ve la columna ya creada y no
    reaplica la herencia. Un bloqueo o fallo de conexión no se tolera como
    columna existente: se relanza como error de arranque.
    """
    try:
        existentes = {c["name"] for c in inspect(engine).get_columns("conjuntos")}
    except SQLAlchemyError as error:
        if _error_de_conexion(error):
            raise
        _vie_log.exception("formato_codigo_conjunto_inspeccion_fallo original=%s", error)
        raise RuntimeError(
            "No se pudo inspeccionar conjuntos para agregar formato_codigo"
        ) from error
    if "formato_codigo" in existentes:
        return
    try:
        with _transaccion_migracion_formato() as conn:
            if engine.dialect.name == "postgresql":
                # Serializa arranques concurrentes: el segundo worker espera y
                # luego ve la columna ya creada sin reaplicar la herencia.
                conn.exec_driver_sql("SELECT pg_advisory_xact_lock(741248, 1)")
            if "formato_codigo" in {c["name"] for c in inspect(conn).get_columns("conjuntos")}:
                return
            herencia: list[tuple[int, str]] = []
            tablas = set(inspect(conn).get_table_names())
            if "users" in tablas:
                columnas_users = {c["name"] for c in inspect(conn).get_columns("users")}
                if {"conjunto_id", "role", "formato_codigo"} <= columnas_users:
                    # `orden` solo puede ser una de estas cadenas literales;
                    # no se interpola entrada externa en el SQL.
                    if "active" in columnas_users:
                        activo = (
                            "u.active"
                            if engine.dialect.name == "postgresql"
                            else "COALESCE(u.active, 0) <> 0"
                        )
                        orden = f"CASE WHEN {activo} THEN 0 ELSE 1 END, u.id DESC"
                    else:
                        orden = "u.id DESC"
                    filas = conn.execute(
                        text(
                            "SELECT c.id, ("
                            "SELECT u.formato_codigo FROM users u "
                            "WHERE u.conjunto_id = c.id "
                            "AND LOWER(TRIM(COALESCE(u.role, ''))) = 'admin' "
                            "AND LOWER(TRIM(COALESCE(u.formato_codigo, ''))) IN ('qr', 'barras') "
                            f"ORDER BY {orden} LIMIT 1"
                            ") FROM conjuntos c"
                        )
                    ).all()
                    # El SELECT elige la elección vigente (qr o barras) y se
                    # escribe explícitamente, sin depender del DEFAULT.
                    herencia = [
                        (int(conjunto_id), str(formato_heredado).strip().lower())
                        for conjunto_id, formato_heredado in filas
                        if str(formato_heredado or "").strip().lower() in ("qr", "barras")
                    ]
                else:
                    _vie_log.warning(
                        "formato_codigo_herencia_omitida: users no tiene la columna legada; "
                        "los conjuntos quedan en barras"
                    )
            else:
                _vie_log.warning(
                    "formato_codigo_herencia_omitida: no existe la tabla users; "
                    "los conjuntos quedan en barras"
                )
            agregar = (
                "ADD COLUMN IF NOT EXISTS"
                if engine.dialect.name == "postgresql"
                else "ADD COLUMN"
            )
            conn.exec_driver_sql(
                f"ALTER TABLE conjuntos {agregar} formato_codigo "
                "VARCHAR(10) DEFAULT 'barras' NOT NULL"
            )
            if herencia:
                conn.execute(
                    text(
                        "UPDATE conjuntos SET formato_codigo = :formato WHERE id = :conjunto_id"
                    ),
                    [
                        {"formato": formato, "conjunto_id": conjunto_id}
                        for conjunto_id, formato in herencia
                    ],
                )
    except SQLAlchemyError as error:
        if _error_de_conexion(error):
            raise
        if _error_columna_existente(error, "formato_codigo"):
            try:
                presente = "formato_codigo" in {
                    c["name"] for c in inspect(engine).get_columns("conjuntos")
                }
            except SQLAlchemyError:
                presente = False
            if presente:
                _vie_log.warning("formato_codigo_conjunto_columna_ya_existente error=%s", error)
                return
        _vie_log.exception("formato_codigo_conjunto_migracion_fallo original=%s", error)
        raise RuntimeError(
            "No se pudo agregar la columna formato_codigo a conjuntos"
        ) from error


def _agregar_api_key_asistente() -> None:
    """Agrega la clave cifrada del asistente a una base anterior a #253.

    `create_all` no toca una tabla existente. La columna nace nullable y sin
    valor: las filas previas siguen usando `VIE_AGENTE_API_KEY` como respaldo.
    La migración es idempotente en SQLite y PostgreSQL.
    """
    if "asistente_config" not in set(inspect(engine).get_table_names()):
        return
    if "api_key_cifrada" in {
        columna["name"] for columna in inspect(engine).get_columns("asistente_config")
    }:
        return
    sentencia = (
        "ALTER TABLE asistente_config ADD COLUMN IF NOT EXISTS api_key_cifrada TEXT"
        if engine.dialect.name == "postgresql"
        else "ALTER TABLE asistente_config ADD COLUMN api_key_cifrada TEXT"
    )
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(sentencia)
    except SQLAlchemyError as error:
        presentes = {
            columna["name"] for columna in inspect(engine).get_columns("asistente_config")
        }
        if not _error_columna_existente(error, "api_key_cifrada") or (
            "api_key_cifrada" not in presentes
        ):
            _vie_log.exception(
                "asistente_api_key_migracion_fallo original=%s", error
            )
            raise RuntimeError(
                "No se pudo agregar la columna api_key_cifrada a asistente_config"
            ) from error
        _vie_log.warning(
            "asistente_api_key_columna_ya_existente error=%s", error
        )


_COLUMNAS_PRESUPUESTO_ASISTENTE = (
    ("presupuesto_mensual_tokens", "INTEGER DEFAULT 0 NOT NULL"),
    ("presupuesto_mensual_usd", "NUMERIC(12, 6) DEFAULT 0 NOT NULL"),
    ("allowance_dinamica", "BOOLEAN DEFAULT {falso} NOT NULL"),
    ("margen_dinamico_pct", "INTEGER DEFAULT 0 NOT NULL"),
    ("delay_umbral_solicitudes", "INTEGER DEFAULT 0 NOT NULL"),
    ("delay_segundos", "INTEGER DEFAULT 0 NOT NULL"),
    ("presupuesto_duro", "BOOLEAN DEFAULT {falso} NOT NULL"),
    ("export_token_hash", "VARCHAR(64)"),
    ("export_token_creado_at", "TIMESTAMP"),
    ("export_token_ultimo_uso_at", "TIMESTAMP"),
)


_COLUMNAS_PRUEBA_GRATUITA = (
    ("prueba_habilitada", "BOOLEAN DEFAULT {falso} NOT NULL"),
    ("prueba_dias", "INTEGER DEFAULT 30 NOT NULL"),
    ("prueba_limite_usuarios", "INTEGER DEFAULT 25 NOT NULL"),
    ("prueba_dias_aviso", "INTEGER DEFAULT 5 NOT NULL"),
)


def _agregar_prueba_gratuita_config() -> None:
    """Agrega las columnas de prueba gratuita a `suscripcion_config` (#308).

    `create_all` crea las tablas nuevas (`suscripciones_prueba`,
    `prueba_conjuntos_extra`, `prueba_elegibilidad` y `solicitudes_prueba`);
    esta migración completa
    la configuración existente con los defaults apagados/30/25/5. Es
    idempotente en ambos motores; en SQLite no existe ``ADD COLUMN IF NOT
    EXISTS``, así que si dos procesos arrancan a la vez el segundo puede
    recibir un error de columna duplicada, que se valida contra el esquema
    actual y se registra como aviso.
    """
    if "suscripcion_config" not in set(inspect(engine).get_table_names()):
        return
    existentes = {
        columna["name"] for columna in inspect(engine).get_columns("suscripcion_config")
    }
    falso = "FALSE" if engine.dialect.name == "postgresql" else "0"
    faltantes = [
        (nombre, definicion.format(falso=falso))
        for nombre, definicion in _COLUMNAS_PRUEBA_GRATUITA
        if nombre not in existentes
    ]
    if not faltantes:
        return
    agregar = (
        "ADD COLUMN IF NOT EXISTS "
        if engine.dialect.name == "postgresql"
        else "ADD COLUMN "
    )
    nombres_permitidos = {nombre for nombre, _definicion in _COLUMNAS_PRUEBA_GRATUITA}
    for nombre, _definicion in faltantes:
        if nombre not in nombres_permitidos or re.fullmatch(
            r"[a-z_][a-z0-9_]*", nombre
        ) is None:
            raise RuntimeError(
                f"Columna de prueba gratuita no permitida: {nombre!r}"
            )
    columna_fallida = None
    try:
        for nombre, definicion in faltantes:
            columna_fallida = nombre
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    f"ALTER TABLE suscripcion_config {agregar}{nombre} {definicion}"
                )
    except SQLAlchemyError as error:
        presentes = {
            columna["name"]
            for columna in inspect(engine).get_columns("suscripcion_config")
        }
        duplicada = columna_fallida is not None and _error_columna_existente(
            error, columna_fallida
        )
        if (
            _error_de_conexion(error)
            or not duplicada
            or any(nombre not in presentes for nombre, _ in faltantes)
        ):
            _vie_log.exception("prueba_gratuita_migracion_fallo original=%s", error)
            raise RuntimeError(
                "No se pudieron agregar las columnas de la prueba gratuita"
            ) from error
        _vie_log.warning(
            "prueba_gratuita_columnas_ya_existentes error=%s",
            _sin_credenciales(str(error))[:200],
        )


def _agregar_conversion_google_suscripcion() -> None:
    """Agrega la marca de conversión de compra a `suscripciones` (#386).

    `create_all` no toca una tabla existente. La columna nace nullable y sin
    default para que las suscripciones anteriores no queden marcadas.
    """
    if "suscripciones" not in set(inspect(engine).get_table_names()):
        return
    existentes = {columna["name"] for columna in inspect(engine).get_columns("suscripciones")}
    if "conversion_google_en" in existentes:
        return
    agregar = (
        "ADD COLUMN IF NOT EXISTS "
        if engine.dialect.name == "postgresql"
        else "ADD COLUMN "
    )
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                f"ALTER TABLE suscripciones {agregar}conversion_google_en TIMESTAMP"
            )
    except SQLAlchemyError as error:
        actuales = {
            columna["name"] for columna in inspect(engine).get_columns("suscripciones")
        }
        duplicada = _error_columna_existente(error, "conversion_google_en")
        if (
            _error_de_conexion(error)
            or not duplicada
            or "conversion_google_en" not in actuales
        ):
            _vie_log.exception("conversion_google_migracion_fallo original=%s", error)
            raise RuntimeError(
                "No se pudo agregar la columna de conversión de compra"
            ) from error
        _vie_log.warning(
            "conversion_google_columna_ya_existente error=%s",
            _sin_credenciales(str(error))[:200],
        )


def _agregar_presupuesto_asistente() -> None:
    """Agrega columnas de presupuesto, límites y token de exportación (#265).

    `create_all` crea las tablas nuevas (`asistente_uso_evento`,
    `asistente_precio`, `asistente_usuario_politica`, `asistente_auditoria`)
    pero no altera `asistente_config` si ya existía. Las columnas nuevas nacen
    con valores neutros (0/FALSE/NULL) para no cambiar el comportamiento de
    una base con `limite_diario=0` ni sin presupuesto configurado. Idempotente
    en SQLite y PostgreSQL.
    """
    if "asistente_config" not in set(inspect(engine).get_table_names()):
        return
    existentes = {
        columna["name"] for columna in inspect(engine).get_columns("asistente_config")
    }
    falso = "FALSE" if engine.dialect.name == "postgresql" else "0"
    faltantes = [
        (nombre, definicion.format(falso=falso))
        for nombre, definicion in _COLUMNAS_PRESUPUESTO_ASISTENTE
        if nombre not in existentes
    ]
    if not faltantes:
        return
    agregar = (
        "ADD COLUMN IF NOT EXISTS "
        if engine.dialect.name == "postgresql"
        else "ADD COLUMN "
    )
    try:
        with engine.begin() as conn:
            for nombre, definicion in faltantes:
                conn.exec_driver_sql(
                    f"ALTER TABLE asistente_config {agregar}{nombre} {definicion}"
                )
    except SQLAlchemyError as error:
        presentes = {
            columna["name"] for columna in inspect(engine).get_columns("asistente_config")
        }
        if any(nombre not in presentes for nombre, _ in faltantes):
            _vie_log.exception(
                "asistente_presupuesto_migracion_fallo original=%s", error
            )
            raise RuntimeError(
                "No se pudieron agregar las columnas de presupuesto del asistente"
            ) from error
        _vie_log.warning(
            "asistente_presupuesto_columnas_ya_existentes error=%s", error
        )


def _agregar_asistente_conjunto() -> None:
    """Agrega columnas de ámbito por conjunto al asistente (#282).

    `create_all` ya crea `asistente_config_conjunto` y
    `asistente_precio_conjunto` cuando faltan. Esta migración solo completa
    las tablas existentes: `asistente_uso_evento.clave_origen` (los eventos
    previos quedan como `plataforma`) y `asistente_auditoria.conjunto_id`.
    Idempotente en SQLite y PostgreSQL.
    """
    insp = inspect(engine)
    tablas = set(insp.get_table_names())
    pendientes: list[tuple[str, str, str]] = []
    if "asistente_uso_evento" in tablas:
        existentes = {
            c["name"] for c in insp.get_columns("asistente_uso_evento")
        }
        if "clave_origen" not in existentes:
            pendientes.append(
                (
                    "asistente_uso_evento",
                    "clave_origen",
                    "VARCHAR(20) DEFAULT 'plataforma' NOT NULL",
                )
            )
    if "asistente_auditoria" in tablas:
        existentes = {c["name"] for c in insp.get_columns("asistente_auditoria")}
        if "conjunto_id" not in existentes:
            pendientes.append(("asistente_auditoria", "conjunto_id", "INTEGER"))
    if pendientes:
        agregar = (
            "ADD COLUMN IF NOT EXISTS "
            if engine.dialect.name == "postgresql"
            else "ADD COLUMN "
        )
        for tabla, nombre, definicion in pendientes:
            try:
                with engine.begin() as conn:
                    conn.exec_driver_sql(
                        f"ALTER TABLE {tabla} {agregar}{nombre} {definicion}"
                    )
            except SQLAlchemyError as error:
                if _error_de_conexion(error):
                    raise
                actuales = {
                    c["name"] for c in inspect(engine).get_columns(tabla)
                }
                if nombre not in actuales:
                    _vie_log.exception(
                        "asistente_conjunto_migracion_fallo columna=%s.%s original=%s",
                        tabla,
                        nombre,
                        error,
                    )
                    raise RuntimeError(
                        "No se pudo agregar la columna por conjunto del asistente: "
                        f"{tabla}.{nombre}"
                    ) from error
                _vie_log.warning(
                    "asistente_conjunto_columna_ya_existente columna=%s.%s error=%s",
                    tabla,
                    nombre,
                    error,
                )
    if "asistente_auditoria" in tablas:
        columnas_auditoria = {
            c["name"] for c in inspect(engine).get_columns("asistente_auditoria")
        }
        if "conjunto_id" in columnas_auditoria:
            try:
                with engine.begin() as conn:
                    conn.exec_driver_sql(
                        "CREATE INDEX IF NOT EXISTS "
                        "ix_asistente_auditoria_conjunto_id "
                        "ON asistente_auditoria (conjunto_id)"
                    )
            except SQLAlchemyError as error:
                if _error_de_conexion(error):
                    raise
                existe = any(
                    indice.get("name") == "ix_asistente_auditoria_conjunto_id"
                    for indice in inspect(engine).get_indexes("asistente_auditoria")
                )
                if not existe:
                    _vie_log.exception(
                        "asistente_auditoria_indice_conjunto_no_creado original=%s",
                        error,
                    )
                    raise RuntimeError(
                        "No se pudo crear el índice de conjunto en asistente_auditoria"
                    ) from error


def _sembrar_conjunto_legado() -> int | None:
    """Conjunto por defecto para los datos viejos: el de menor id, sembrado si no hay.

    Devuelve su id, o None si no hay ningún conjunto ni datos que migrar. Un
    código inválido o reservado no se sustituye en silencio: el arranque falla."""
    nombre_org = (os.environ.get("VIE_DEFAULT_ORG_NAME") or "Organización principal").strip()
    nombre_conj = (os.environ.get("VIE_DEFAULT_CONJUNTO_NAME") or "Conjunto principal").strip()
    try:
        codigo = validar_codigo(os.environ.get("VIE_DEFAULT_CONJUNTO_CODE") or "principal")
    except ValueError as e:
        raise RuntimeError(f"VIE_DEFAULT_CONJUNTO_CODE no sirve para el conjunto por defecto: {e}")
    with engine.begin() as conn:
        fila = conn.execute(text("SELECT id FROM conjuntos ORDER BY id LIMIT 1")).first()
        if fila is not None:
            return fila[0]
        org_id = conn.execute(
            text("SELECT id FROM organizations WHERE lower(name) = lower(:n) ORDER BY id LIMIT 1"),
            {"n": nombre_org},
        ).scalar()
        if org_id is None:
            # ON CONFLICT: dos procesos levantando a la vez no duplican la organización.
            conn.execute(
                text(
                    "INSERT INTO organizations (name, created_at) VALUES (:n, :c) "
                    "ON CONFLICT (name) DO NOTHING"
                ),
                {"n": nombre_org, "c": utcnow()},
            )
            org_id = conn.execute(
                text("SELECT id FROM organizations WHERE lower(name) = lower(:n) ORDER BY id LIMIT 1"),
                {"n": nombre_org},
            ).scalar()
            if org_id is None:
                raise RuntimeError(
                    "No se pudo crear ni encontrar la organización por defecto "
                    f"'{nombre_org}': revisa la tabla organizations."
                )
        conn.execute(
            text(
                "INSERT INTO conjuntos "
                "(organization_id, name, code, pais, active, whatsapp_habilitado, email_habilitado, created_at) "
                "VALUES (:o, :n, :k, :p, :a, :w, :e, :c) ON CONFLICT DO NOTHING"
            ),
            {
                "o": org_id,
                "n": nombre_conj,
                "k": codigo,
                "p": PAIS_DEFECTO,
                "a": True,
                "w": False,
                "e": True,
                "c": utcnow(),
            },
        )
        fila = conn.execute(text("SELECT id FROM conjuntos ORDER BY id LIMIT 1")).first()
        if fila is None:
            choque = conn.execute(
                text(
                    "SELECT id, name, code FROM conjuntos "
                    "WHERE lower(name) = lower(:n) OR lower(code) = :k OR organization_id = :o "
                    "LIMIT 1"
                ),
                {"n": nombre_conj, "k": codigo, "o": org_id},
            ).first()
            if choque is not None:
                raise RuntimeError(
                    "El conjunto por defecto choca con uno existente: "
                    f"id {choque[0]} ('{choque[1]}', código '{choque[2]}'). "
                    "Ajusta VIE_DEFAULT_CONJUNTO_NAME o VIE_DEFAULT_CONJUNTO_CODE."
                )
            raise RuntimeError(
                "No se pudo sembrar el conjunto por defecto y la tabla conjuntos sigue vacía; "
                "revisa permisos y la tabla organizations."
            )
        _vie_log.info("conjunto_legado_sembrado org=%s conjunto=%s codigo=%s", nombre_org, nombre_conj, codigo)
        return fila[0]


def _filas_sin_conjunto() -> int:
    """Cuántos datos operativos siguen sin conjunto (los que la app no puede servir)."""
    with engine.begin() as conn:
        return conn.execute(
            text(
                "SELECT (SELECT COUNT(*) FROM visits WHERE conjunto_id IS NULL)"
                " + (SELECT COUNT(*) FROM packages WHERE conjunto_id IS NULL)"
                " + (SELECT COUNT(*) FROM pool_access WHERE conjunto_id IS NULL)"
                " + (SELECT COUNT(*) FROM edit_logs WHERE conjunto_id IS NULL)"
                " + (SELECT COUNT(*) FROM users WHERE conjunto_id IS NULL AND role NOT IN (:rol_super, :rol_org))"
            ),
            {"rol_super": ROLE_SUPERADMIN, "rol_org": ROLE_ORG_ADMIN},
        ).scalar()


def _migrar_multiconjunto() -> None:
    """Migración idempotente a multi-conjunto: conjunto por defecto, relleno y unicidad.

    `_ensure_schema` ya dejó las columnas `conjunto_id`; el orden obligatorio es
    conjunto por defecto → rellenar → índices. Los datos existentes quedan en
    “Organización principal / Conjunto principal” (configurables por entorno) y
    ningún registro queda huérfano."""
    pendientes = _filas_sin_conjunto()
    if pendientes:
        conjunto_id = _sembrar_conjunto_legado()
        if conjunto_id is None:
            raise RuntimeError(
                "Hay datos sin conjunto y no se pudo sembrar el conjunto por defecto: "
                "revisa VIE_DEFAULT_ORG_NAME, VIE_DEFAULT_CONJUNTO_NAME y VIE_DEFAULT_CONJUNTO_CODE."
            )
        # Nombres de tabla fijos en esta lista: no hay entrada externa en el SQL.
        with engine.begin() as conn:
            for tabla, condicion, extra in (
                ("visits", "conjunto_id IS NULL", {}),
                ("packages", "conjunto_id IS NULL", {}),
                ("pool_access", "conjunto_id IS NULL", {}),
                ("edit_logs", "conjunto_id IS NULL", {}),
                (
                    "users",
                    "conjunto_id IS NULL AND role NOT IN (:rol_super, :rol_org)",
                    {"rol_super": ROLE_SUPERADMIN, "rol_org": ROLE_ORG_ADMIN},
                ),
            ):
                conn.execute(
                    text(f"UPDATE {tabla} SET conjunto_id = :c WHERE {condicion}"),
                    {"c": conjunto_id, **extra},
                )
        _vie_log.info("multiconjunto_backfill conjunto=%s filas=%s", conjunto_id, pendientes)

    # Usuario único por conjunto: fuera el índice global de usuario. Drops e
    # índice nuevo van en una sola transacción: nunca queda a medias.
    restricciones = inspect(engine).get_unique_constraints("users")
    indices = inspect(engine).get_indexes("users")
    if engine.dialect.name != "postgresql":
        for restriccion in restricciones:
            if list(restriccion.get("column_names") or []) == ["username"]:
                raise RuntimeError(
                    "La base SQLite tiene una restricción única de tabla sobre users.username y "
                    "no se puede quitar en caliente. Borra la base local (no hay datos de "
                    "producción en SQLite) y vuelve a arrancar."
                )
    ya_compuesto = any(
        indice.get("unique")
        and list(indice.get("column_names") or []) == ["conjunto_id", "username_hash"]
        for indice in indices
    )
    if not ya_compuesto:
        # Un duplicado dentro del mismo conjunto impediría crear el índice y
        # abortaría el arranque con un error del driver: se avisa con hashes.
        with engine.begin() as conn:
            duplicados = conn.execute(
                text(
                    "SELECT conjunto_id, username_hash, COUNT(*) FROM users "
                    "WHERE conjunto_id IS NOT NULL "
                    "GROUP BY conjunto_id, username_hash HAVING COUNT(*) > 1"
                )
            ).all()
        if duplicados:
            detalle = ", ".join(
                f"hash {str(h)[:12]} (conjunto {cid})" for cid, h, _ in duplicados[:5]
            )
            raise RuntimeError(
                "Hay usuarios repetidos dentro de un mismo conjunto y no se puede crear el "
                f"índice único: {detalle}. Corrige o elimina los duplicados y vuelve a arrancar."
            )
    with engine.begin() as conn:
        for restriccion in restricciones:
            if list(restriccion.get("column_names") or []) != ["username"]:
                continue
            conn.exec_driver_sql(f'ALTER TABLE users DROP CONSTRAINT "{restriccion["name"]}"')
        for indice in indices:
            if not indice.get("unique") or list(indice.get("column_names") or []) != ["username"]:
                continue
            if indice.get("duplicates_constraint"):
                # Índice implícito de una UNIQUE constraint: desaparece con ella.
                continue
            conn.exec_driver_sql(f'DROP INDEX IF EXISTS "{indice["name"]}"')
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_conjunto_username_hash "
            "ON users (conjunto_id, username_hash)"
        )

    compuesto = any(
        indice.get("unique")
        and list(indice.get("column_names") or []) == ["conjunto_id", "username_hash"]
        for indice in inspect(engine).get_indexes("users")
    )
    if not compuesto:
        raise RuntimeError(
            "No se pudo crear el índice único (conjunto_id, username_hash); la base quedó sin la "
            "unicidad por conjunto. Revisa permisos y vuelve a arrancar."
        )

    # Superadmins (conjunto_id NULL y role='superadmin') no colisionan con
    # cuentas de conjunto ni con org_admin de distintas organizaciones.
    with engine.begin() as conn:
        repetidos = conn.execute(
            text(
                "SELECT username_hash FROM users "
                "WHERE role = 'superadmin' AND conjunto_id IS NULL "
                "GROUP BY username_hash HAVING COUNT(*) > 1"
            )
        ).all()
        if repetidos:
            detalle = ", ".join(str(fila[0])[:12] for fila in repetidos[:5])
            raise RuntimeError(
                f"Hay superadministradores con el mismo usuario (hash): {detalle}. Corrige los "
                "duplicados y vuelve a arrancar."
            )
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_superadmin_username_hash "
            "ON users (username_hash) WHERE role = 'superadmin' AND conjunto_id IS NULL"
        )

    # `pendientes` se recalcula en cada arranque: un INSERT manual con conjunto
    # nulo lo hace verdadero y se rellena en este mismo arranque. Solo después de
    # un backfill hace falta confirmar que no quedó nada suelto.
    if pendientes and _filas_sin_conjunto():
        raise RuntimeError(
            "Quedaron datos operativos sin conjunto después de la migración; "
            "revisa la base antes de arrancar la app."
        )

    # SQLite no puede imponer NOT NULL sin reconstruir la tabla; la aplicación no
    # acepta nulos y Postgres sí lo exige en la base. Se evalúa tabla por tabla:
    # una migración intermedia pudo dejar solo algunas sin NOT NULL.
    if engine.dialect.name == "postgresql":
        tablas = ("visits", "packages", "pool_access", "edit_logs")
        nullable = {
            tabla: next(
                c["nullable"] for c in inspect(engine).get_columns(tabla) if c["name"] == "conjunto_id"
            )
            for tabla in tablas
        }
        if any(nullable.values()):
            with engine.begin() as conn:
                for tabla, permite_nulos in nullable.items():
                    if permite_nulos:
                        conn.exec_driver_sql(f"ALTER TABLE {tabla} ALTER COLUMN conjunto_id SET NOT NULL")


_PII_TABLAS = {
    "users": {
        "texto": (
            "username",
            "nombres",
            "apellidos",
            "celular",
            "email",
            "tower",
            "apartment",
            "full_name",
            "totp_secret",
        ),
        "hashes": (
            ("username_hash", "username", "username"),
            ("nombres_hash", "nombres", "nombre"),
            ("apellidos_hash", "apellidos", "apellidos"),
            ("celular_hash", "celular", "celular"),
            ("email_hash", "email", "email"),
        ),
    },
    "visits": {
        "texto": (
            "visitor_name",
            "visitor_nombres",
            "visitor_apellidos",
            "visitor_celular",
            "visitor_email",
            "subject",
            "id_number",
            "visitor_role_otro",
            "tower",
            "apartment",
        ),
        "hashes": (
            ("visitor_name_hash", "visitor_name", "nombre"),
            ("visitor_celular_hash", "visitor_celular", "celular"),
            ("visitor_email_hash", "visitor_email", "email"),
            ("id_number_hash", "id_number", "documento"),
        ),
    },
    "packages": {
        "texto": (
            "description",
            "tower",
            "apartment",
            "nombre_tercero",
            "tercero_nombres",
            "tercero_apellidos",
            "tercero_celular",
            "tercero_email",
            "cedula_tercero",
            "recibido_por",
        ),
        "binary": ("photo",),
        "hashes": (
            ("description_hash", "description", "description"),
            ("nombre_tercero_hash", "nombre_tercero", "nombre"),
            ("tercero_celular_hash", "tercero_celular", "celular"),
            ("tercero_email_hash", "tercero_email", "email"),
            ("cedula_tercero_hash", "cedula_tercero", "documento"),
        ),
    },
    "pool_access": {
        "texto": ("menor_nombre", "invitado_nombre", "tower", "apartment"),
        "hashes": (
            ("menor_nombre_hash", "menor_nombre", "nombre"),
            ("invitado_nombre_hash", "invitado_nombre", "nombre"),
        ),
    },
    "notification_logs": {"texto": ("destinatario", "error")},
    "edit_logs": {"texto": ("cambios",)},
    "feedback": {"texto": ("username", "title", "description", "page_url", "error")},
    "feedback_attachments": {"texto": ("filename",)},
    "developer_captures": {
        "texto": ("username", "email_error", "label_notes", "logs_json", "metadata_json")
    },
    "developer_access_audit": {"texto": ("actor_username", "target_username")},
    "asistente_config": {"texto": ("actualizado_por",)},
    "asistente_precio": {"texto": ("actualizado_por",)},
    "asistente_usuario_politica": {
        "texto": ("username", "actualizado_por"),
        "hashes": (("username_hash", "username", "username"),),
    },
    "asistente_uso_evento": {
        "texto": ("username",),
        "hashes": (("username_hash", "username", "username"),),
    },
    "asistente_auditoria": {
        "texto": ("actor", "entidad", "detalle"),
        "hashes": (("actor_hash", "actor", "username"),),
    },
    "integration_settings": {"texto": ("actualizado_por",)},
    "estadisticas_web_config": {"texto": ("actualizado_por",)},
    "auditoria_marca_organizacion": {"texto": ("actor_username",)},
}


_CLAVE_MARCADOR_PII = "pii_migracion_huella"


def _huella_migracion_pii() -> str:
    """HMAC-SHA-256 con separación de dominio sobre `_PII_TABLAS` y clave PII vigente."""
    canonico = json.dumps(
        {
            tabla: {
                "texto": list(spec.get("texto", ())),
                "binary": list(spec.get("binary", ())),
                "hashes": [list(h) for h in spec.get("hashes", ())],
            }
            for tabla, spec in sorted(_PII_TABLAS.items())
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    clave = pii.clave_hmac_con_contexto("vie-migrar-pii-v1")
    return hmac.new(clave, canonico, hashlib.sha256).hexdigest()


def _leer_marcador_migracion(motor, clave: str) -> str | None:
    insp = inspect(motor)
    if "schema_migration_state" not in insp.get_table_names():
        return None
    with motor.begin() as conn:
        return conn.execute(
            text("SELECT valor FROM schema_migration_state WHERE clave = :clave"),
            {"clave": clave},
        ).scalar()


def _guardar_marcador_migracion(motor, clave: str, valor: str) -> None:
    insp = inspect(motor)
    if "schema_migration_state" not in insp.get_table_names():
        return
    ahora = utcnow()
    with motor.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO schema_migration_state (clave, valor, updated_at) "
                "VALUES (:clave, :valor, :ahora) "
                "ON CONFLICT (clave) DO UPDATE SET "
                "valor = excluded.valor, updated_at = excluded.updated_at"
            ),
            {"clave": clave, "valor": valor, "ahora": ahora},
        )


def _debe_omitir_migracion_pii(motor, tablas: set[str], huella: str) -> bool:
    """Omite `_migrar_pii` en O(1) solo si la huella coincide y no hay rotación."""
    if (os.environ.get("VIE_PII_KEY_PREVIA") or "").strip():
        return False
    if (os.environ.get("VIE_FORZAR_MIGRACION_PII") or "").strip() == "1":
        return False
    guardada = _leer_marcador_migracion(motor, _CLAVE_MARCADOR_PII)
    if not guardada or not hmac.compare_digest(guardada, huella):
        return False
    insp = inspect(motor)
    for tabla, spec in _PII_TABLAS.items():
        if tabla not in tablas:
            continue
        presentes = {c["name"] for c in insp.get_columns(tabla)}
        for hash_col, _src, _campo in spec.get("hashes", ()):
            if hash_col not in presentes:
                return False
    return True


def _rotar_fotos_paquete_s3(motor) -> int:
    """Re-cifra fotos de paquetes alojadas en Object Storage durante rotación de VIE_PII_KEY."""
    rotadas = 0
    ultimo_s3_id = 0
    while True:
        with motor.connect() as conn:
            filas_s3 = conn.execute(
                text(
                    "SELECT id, photo_storage_key FROM packages "
                    "WHERE photo_storage_key IS NOT NULL AND photo_storage_key <> '' "
                    "AND id > :ultimo ORDER BY id LIMIT 50"
                ),
                {"ultimo": ultimo_s3_id},
            ).all()
        if not filas_s3:
            break
        for fila_id, clave_s3 in filas_s3:
            try:
                almacenamiento.validar_storage_key(clave_s3)
                raw_s3 = almacenamiento.descargar_objeto(clave_s3)
            except almacenamiento.AlmacenamientoError as exc:
                _vie_log.warning(
                    "pii_foto_s3_descarga_error id=%s tipo=%s",
                    fila_id,
                    type(exc).__name__,
                )
                continue
            if not raw_s3:
                continue
            almacenamiento.verificar_cifrado_pii_obligatorio(raw_s3, tipo="pkg")
            try:
                nuevo_s3 = pii.recifrar_bytes(raw_s3)
            except pii.PiiDescifradoError as error:
                raise RuntimeError(
                    f"No se pudo descifrar packages.photo_storage_key id={fila_id}; "
                    "revisa VIE_PII_KEY y VIE_PII_KEY_PREVIA antes de arrancar"
                ) from error
            if bytes(nuevo_s3 or b"") != bytes(raw_s3):
                almacenamiento.verificar_cifrado_pii_obligatorio(
                    bytes(nuevo_s3), tipo="pkg"
                )
                try:
                    almacenamiento.subir_objeto(
                        clave_s3,
                        bytes(nuevo_s3),
                        content_type="application/octet-stream",
                    )
                except almacenamiento.AlmacenamientoError as exc:
                    _vie_log.warning(
                        "pii_foto_s3_subida_error id=%s tipo=%s",
                        fila_id,
                        type(exc).__name__,
                    )
                    raise RuntimeError(
                        f"No se pudo re-subir la foto rotada packages.photo_storage_key id={fila_id}; "
                        "la rotación de VIE_PII_KEY quedó incompleta"
                    ) from exc
                rotadas += 1
        ultimo_s3_id = filas_s3[-1][0]
    return rotadas


def _migrar_pii(*, usar_marcador: bool = False) -> None:
    """Cifra PII legada en sitio, calcula HMAC ciegos y crea índices auxiliares.

    Idempotente en SQLite y PostgreSQL: un valor con prefijo ``enc:v1:`` que ya
    abre con la clave actual se conserva byte a byte; un valor en claro se
    cifra; un token de ``VIE_PII_KEY_PREVIA`` se re-cifra con la clave actual;
    una clave incorrecta aborta el arranque con un error explícito. Los hashes
    se recalculan siempre desde el valor descifrado, lo que también completa la
    rotación de la clave HMAC. Con ``usar_marcador=True`` (arranque normal),
    omite el escaneo completo en O(1) si la huella HMAC-SHA-256 ya coincide y
    no hay rotación activa (``VIE_PII_KEY_PREVIA``) ni forzado explícito
    (``VIE_FORZAR_MIGRACION_PII=1``).
    """
    insp = inspect(engine)
    tablas = set(insp.get_table_names())
    postgres = engine.dialect.name == "postgresql"
    huella = _huella_migracion_pii()
    if usar_marcador and _debe_omitir_migracion_pii(engine, tablas, huella):
        _vie_log.info("pii_migracion_omitida_por_marcador")
        return

    for tabla, spec in _PII_TABLAS.items():
        if tabla not in tablas:
            continue
        presentes = {c["name"] for c in inspect(engine).get_columns(tabla)}
        for hash_col, _src, _campo in spec.get("hashes", ()):
            if hash_col in presentes:
                continue
            sentencia = (
                f"ALTER TABLE {tabla} ADD COLUMN IF NOT EXISTS {hash_col} VARCHAR(64)"
                if postgres
                else f"ALTER TABLE {tabla} ADD COLUMN {hash_col} VARCHAR(64)"
            )
            try:
                with engine.begin() as conn:
                    conn.exec_driver_sql(sentencia)
            except SQLAlchemyError as error:
                actuales = {c["name"] for c in inspect(engine).get_columns(tabla)}
                if hash_col not in actuales:
                    raise RuntimeError(
                        f"No se pudo agregar la columna {hash_col} a {tabla}"
                    ) from error

    if postgres:
        for tabla, spec in _PII_TABLAS.items():
            if tabla not in tablas:
                continue
            info = {c["name"]: c for c in inspect(engine).get_columns(tabla)}
            with engine.begin() as conn:
                for columna in spec.get("texto", ()):
                    col = info.get(columna)
                    if col is None:
                        continue
                    tipo = col["type"]
                    if isinstance(tipo, String) and getattr(tipo, "length", None) is not None:
                        conn.exec_driver_sql(
                            f"ALTER TABLE {tabla} ALTER COLUMN {columna} TYPE TEXT"
                        )
        for tabla, columna in (
            ("invitations", "token_hash"),
            ("asistente_config", "export_token_hash"),
        ):
            if tabla not in tablas:
                continue
            info = {c["name"]: c for c in inspect(engine).get_columns(tabla)}
            if columna not in info:
                continue
            tipo = info[columna]["type"]
            largo = getattr(tipo, "length", None) or 0
            if isinstance(tipo, String) and largo < 128:
                with engine.begin() as conn:
                    conn.exec_driver_sql(
                        f"ALTER TABLE {tabla} ALTER COLUMN {columna} TYPE VARCHAR(128)"
                    )

    resumen = {"cifrados": 0, "hashes": 0, "fotos": 0}
    hubo_contencion = False
    for tabla, spec in _PII_TABLAS.items():
        if tabla not in tablas:
            continue
        presentes = {c["name"] for c in inspect(engine).get_columns(tabla)}
        texto_cols = [c for c in spec.get("texto", ()) if c in presentes]
        hashes = []
        for h in spec.get("hashes", ()):
            if h[1] not in presentes:
                raise RuntimeError(
                    f"Falta la columna origen {tabla}.{h[1]} para calcular "
                    f"{h[0]}; completa el esquema antes de arrancar"
                )
            if h[0] in presentes:
                hashes.append(h)
        if not texto_cols and not hashes:
            continue
        pk_cols = (
            inspect(engine).get_pk_constraint(tabla).get("constrained_columns") or ["id"]
        )
        if len(pk_cols) != 1:
            raise RuntimeError(
                f"La migración PII necesita una PK simple en {tabla}; "
                f"encontrada: {pk_cols}"
            )
        clave_tabla = pk_cols[0]
        seleccion = f"{clave_tabla}, " + ", ".join(texto_cols + [h[0] for h in hashes])
        idx_texto = {c: 1 + i for i, c in enumerate(texto_cols)}
        idx_hash = {h[0]: 1 + len(texto_cols) + i for i, h in enumerate(hashes)}
        ultimo = None
        while True:
            with engine.begin() as conn:
                if ultimo is None:
                    filas = conn.exec_driver_sql(
                        f"SELECT {seleccion} FROM {tabla} "
                        f"ORDER BY {clave_tabla} LIMIT 500"
                    ).all()
                else:
                    filas = conn.execute(
                        text(
                            f"SELECT {seleccion} FROM {tabla} "
                            f"WHERE {clave_tabla} > :ultimo "
                            f"ORDER BY {clave_tabla} LIMIT 500"
                        ),
                        {"ultimo": ultimo},
                    ).all()
                if not filas:
                    break
                for fila in filas:
                    plano: dict[str, str | None] = {}
                    originales: dict[str, object] = {}
                    updates: dict[str, object] = {}
                    cambios_cifrado = 0
                    cambios_hash = 0
                    for columna in texto_cols:
                        valor = fila[idx_texto[columna]]
                        originales[columna] = valor
                        try:
                            nuevo, plano_valor = pii.preparar_migracion_texto(valor)
                        except pii.PiiDescifradoError as error:
                            raise RuntimeError(
                                f"No se pudo descifrar PII en {tabla}.{columna} "
                                f"id={fila[0]}; revisa VIE_PII_KEY y "
                                "VIE_PII_KEY_PREVIA antes de arrancar"
                            ) from error
                        if nuevo != valor:
                            updates[columna] = nuevo
                            cambios_cifrado += 1
                        plano[columna] = plano_valor
                    for hash_col, origen, campo in hashes:
                        esperado = pii.hmac_campo(campo, plano.get(origen))
                        originales[hash_col] = fila[idx_hash[hash_col]]
                        if originales[hash_col] != esperado:
                            updates[hash_col] = esperado
                            cambios_hash += 1
                    if updates:
                        asignaciones = ", ".join(f"{c} = :{c}" for c in updates)
                        parametros = dict(updates)
                        parametros["_pii_id"] = fila[0]
                        condiciones = []
                        for columna in updates:
                            valor_original = originales[columna]
                            if valor_original is None:
                                condiciones.append(f"{columna} IS NULL")
                            else:
                                parametros[f"_pii_orig_{columna}"] = valor_original
                                condiciones.append(
                                    f"{columna} = :_pii_orig_{columna}"
                                )
                        # Actualización optimista: si otra instancia ya
                        # migró la fila, no se pisa su resultado.
                        resultado = conn.execute(
                            text(
                                f"UPDATE {tabla} SET {asignaciones} "
                                f"WHERE {clave_tabla} = :_pii_id "
                                f"AND {' AND '.join(condiciones)}"
                            ),
                            parametros,
                        )
                        if resultado.rowcount:
                            resumen["cifrados"] += cambios_cifrado
                            resumen["hashes"] += cambios_hash
                        else:
                            hubo_contencion = True
                ultimo = filas[-1][0]

        if "photo" in spec.get("binary", ()) and tabla in tablas and "photo" in presentes:
            ultimo_id = None
            while True:
                with engine.begin() as conn:
                    if ultimo_id is None:
                        fotos = conn.exec_driver_sql(
                            f"SELECT {clave_tabla}, photo FROM packages "
                            f"WHERE photo IS NOT NULL ORDER BY {clave_tabla} LIMIT 50"
                        ).all()
                    else:
                        fotos = conn.execute(
                            text(
                                f"SELECT {clave_tabla}, photo FROM packages "
                                f"WHERE photo IS NOT NULL AND {clave_tabla} > :ultimo "
                                f"ORDER BY {clave_tabla} LIMIT 50"
                            ),
                            {"ultimo": ultimo_id},
                        ).all()
                    if not fotos:
                        break
                    for fila in fotos:
                        valor = fila[1]
                        try:
                            nuevo = pii.recifrar_bytes(valor)
                        except pii.PiiDescifradoError as error:
                            raise RuntimeError(
                                f"No se pudo descifrar packages.photo id={fila[0]}; "
                                "revisa VIE_PII_KEY y VIE_PII_KEY_PREVIA antes de "
                                "arrancar"
                            ) from error
                        if bytes(nuevo or b"") != bytes(valor or b""):
                            resultado = conn.execute(
                                text(
                                    "UPDATE packages SET photo = :photo "
                                    "WHERE id = :id AND photo = :original"
                                ),
                                {"photo": nuevo, "id": fila[0], "original": valor},
                            )
                            if resultado.rowcount:
                                resumen["fotos"] += 1
                            else:
                                hubo_contencion = True
                                _vie_log.warning(
                                    "pii_foto_migracion_sin_cambio id=%s", fila[0]
                                )
                    ultimo_id = fotos[-1][0]

        if (
            "photo" in spec.get("binary", ())
            and tabla == "packages"
            and "photo_storage_key" in presentes
            and almacenamiento.s3_configurado()
            and (
                bool((os.environ.get("VIE_PII_KEY_PREVIA") or "").strip())
                or os.environ.get("VIE_FORZAR_MIGRACION_PII") == "1"
            )
        ):
            resumen["fotos"] += _rotar_fotos_paquete_s3(engine)

        for hash_col, _origen, _campo in hashes:
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    f"CREATE INDEX IF NOT EXISTS ix_{tabla}_{hash_col} "
                    f"ON {tabla} ({hash_col})"
                )

    if "asistente_usuario_politica" in tablas:
        with engine.begin() as conn:
            duplicados_cuenta = conn.exec_driver_sql(
                "SELECT user_id, COUNT(*) FROM asistente_usuario_politica "
                "WHERE user_id IS NOT NULL GROUP BY user_id HAVING COUNT(*) > 1"
            ).all()
            duplicados_legado = conn.exec_driver_sql(
                "SELECT username_hash, COUNT(*) FROM asistente_usuario_politica "
                "WHERE user_id IS NULL AND username_hash IS NOT NULL "
                "GROUP BY username_hash HAVING COUNT(*) > 1"
            ).all()
        if duplicados_cuenta or duplicados_legado:
            detalle = ", ".join(
                str(fila[0])[:12] for fila in (duplicados_cuenta + duplicados_legado)[:5]
            )
            raise RuntimeError(
                "Hay políticas de usuario repetidas por cuenta o legado sin user_id "
                f"en asistente_usuario_politica y no se puede crear el índice único: {detalle}. "
                "Corrige los duplicados y vuelve a arrancar."
            )
        insp_pol = inspect(engine)
        restricciones = insp_pol.get_unique_constraints("asistente_usuario_politica")
        indices = insp_pol.get_indexes("asistente_usuario_politica")
        # Mantener alineado con `AsistenteUsuarioPolitica.__table_args__`
        # (app/models.py), fuente de verdad de los dos índices parciales.
        # Crear primero las protecciones nuevas y retirar las antiguas en la
        # misma transacción: si la creación falla, la tabla conserva su índice
        # único anterior y no queda una ventana sin unicidad.
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    "CREATE UNIQUE INDEX IF NOT EXISTS "
                    "uq_asistente_usuario_politica_user_id "
                    "ON asistente_usuario_politica (user_id) "
                    "WHERE user_id IS NOT NULL"
                )
                conn.exec_driver_sql(
                    "CREATE UNIQUE INDEX IF NOT EXISTS "
                    "uq_asistente_usuario_politica_legacy_username_hash "
                    "ON asistente_usuario_politica (username_hash) "
                    "WHERE user_id IS NULL"
                )
                for restriccion in restricciones:
                    if list(restriccion.get("column_names") or []) == ["username"]:
                        conn.exec_driver_sql(
                            'ALTER TABLE asistente_usuario_politica DROP CONSTRAINT '
                            f'"{restriccion["name"]}"'
                        )
                for indice in indices:
                    if not indice.get("unique"):
                        continue
                    columnas = list(indice.get("column_names") or [])
                    nombre = indice.get("name") or ""
                    if columnas == ["username"]:
                        if indice.get("duplicates_constraint"):
                            continue
                        conn.exec_driver_sql(f'DROP INDEX IF EXISTS "{nombre}"')
                    elif nombre == "uq_asistente_usuario_politica_username_hash":
                        conn.exec_driver_sql(f'DROP INDEX IF EXISTS "{nombre}"')
        except IntegrityError as error:
            raise RuntimeError(
                "No se pudieron crear los índices únicos parciales de "
                f"asistente_usuario_politica; el índice legado se conserva: {error}"
            ) from error
    if "asistente_uso_evento" in tablas:
        with engine.begin() as conn:
            for nombre in (
                "ix_asistente_uso_evento_fecha_username",
                "ix_asistente_uso_evento_username",
            ):
                if _hay_indice(conn, nombre):
                    conn.exec_driver_sql(f'DROP INDEX IF EXISTS "{nombre}"')
            if not _hay_indice(conn, "ix_asistente_uso_evento_fecha_username_hash"):
                conn.exec_driver_sql(
                    "CREATE INDEX IF NOT EXISTS "
                    "ix_asistente_uso_evento_fecha_username_hash "
                    "ON asistente_uso_evento (fecha_utc, username_hash)"
                )
    if "packages" in tablas:
        cols_paquetes = {c["name"] for c in inspect(engine).get_columns("packages")}
        if {"conjunto_id", "tercero", "status"} <= cols_paquetes:
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    "CREATE INDEX IF NOT EXISTS ix_packages_conjunto_tercero_estado "
                    "ON packages (conjunto_id, tercero, status)"
                )

    if any(resumen.values()):
        _vie_log.info(
            "pii_migracion cifrados=%s hashes=%s fotos=%s",
            resumen["cifrados"],
            resumen["hashes"],
            resumen["fotos"],
        )
    # Persistir el marcador solo cuando el 100% de las tablas completó sin error
    # ni filas omitidas por contención optimista.
    if not (os.environ.get("VIE_PII_KEY_PREVIA") or "").strip() and not hubo_contencion:
        _guardar_marcador_migracion(engine, _CLAVE_MARCADOR_PII, huella)


def _agregar_idioma_usuario() -> None:
    """Preferencia de idioma de la cuenta para avisos e invitaciones (#315).

    Idempotente en SQLite y PostgreSQL. La columna nace nullable: las cuentas
    existentes quedan sin preferencia guardada y usan el idioma del request o
    español.
    """
    insp = inspect(engine)
    if "users" not in insp.get_table_names():
        return
    columnas = {c["name"] for c in insp.get_columns("users")}
    if "idioma" in columnas:
        return
    agregar = (
        "ADD COLUMN IF NOT EXISTS" if engine.dialect.name == "postgresql" else "ADD COLUMN"
    )
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(f"ALTER TABLE users {agregar} idioma VARCHAR(5)")
    except SQLAlchemyError as exc:
        if _error_de_conexion(exc):
            raise
        actuales = {c["name"] for c in inspect(engine).get_columns("users")}
        if not _error_columna_existente(exc, "idioma") or "idioma" not in actuales:
            _vie_log.exception("users_idioma_migracion_fallo original=%s", exc)
            raise RuntimeError("No se pudo agregar la columna idioma a users") from exc
        _vie_log.warning("users_idioma_columna_ya_existente error=%s", exc)


def _agregar_modo_developer_usuario() -> None:
    """Flag por cuenta para el modo developer de captura IA.

    Idempotente en SQLite y PostgreSQL; las cuentas existentes quedan en
    false y solo superadministración puede cambiarlo.
    """
    insp = inspect(engine)
    if "users" not in insp.get_table_names():
        return
    columnas = {c["name"] for c in insp.get_columns("users")}
    if "developer_mode" in columnas:
        return
    falso = "FALSE" if engine.dialect.name == "postgresql" else "0"
    agregar = (
        "ADD COLUMN IF NOT EXISTS" if engine.dialect.name == "postgresql" else "ADD COLUMN"
    )
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                f"ALTER TABLE users {agregar} developer_mode BOOLEAN DEFAULT {falso} NOT NULL"
            )
    except SQLAlchemyError as exc:
        if _error_de_conexion(exc):
            raise
        actuales = {c["name"] for c in inspect(engine).get_columns("users")}
        if not _error_columna_existente(exc, "developer_mode") or "developer_mode" not in actuales:
            _vie_log.exception("users_developer_mode_migracion_fallo original=%s", exc)
            raise RuntimeError(
                "No se pudo agregar la columna developer_mode a users"
            ) from exc
        _vie_log.warning("users_developer_mode_columna_ya_existente error=%s", exc)


def _agregar_sesion_hash_usuario() -> None:
    """Agrega `users.sesion_hash` (#407) para la sesión única por cuenta.

    Nullable y sin backfill: las cookies emitidas antes del despliegue no traen
    `sid` y quedan rechazadas, pidiendo iniciar sesión de nuevo. Idempotente en
    SQLite y PostgreSQL y tolerante a carreras entre instancias.
    """
    insp = inspect(engine)
    if "users" not in insp.get_table_names():
        return
    if "sesion_hash" in {c["name"] for c in insp.get_columns("users")}:
        return
    agregar = (
        "ADD COLUMN IF NOT EXISTS" if engine.dialect.name == "postgresql" else "ADD COLUMN"
    )
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(f"ALTER TABLE users {agregar} sesion_hash VARCHAR(64)")
    except SQLAlchemyError as exc:
        if _error_de_conexion(exc):
            raise
        actuales = {c["name"] for c in inspect(engine).get_columns("users")}
        if "sesion_hash" not in actuales:
            _vie_log.exception("users_sesion_hash_migracion_fallo original=%s", exc)
            raise RuntimeError(
                "No se pudo agregar la columna sesion_hash a users"
            ) from exc
        _vie_log.warning("users_sesion_hash_columna_ya_existente error=%s", exc)


def _indice_developer_valido(conn, dialecto: str) -> bool:
    if dialecto == "sqlite":
        filas = conn.exec_driver_sql("PRAGMA index_list('developer_captures')").all()
        coincidencia = [
            fila for fila in filas
            if len(fila) > 4 and fila[1] == "ix_developer_captures_sha_label"
        ]
        if not coincidencia:
            return False
        columnas = [
            str(fila[2]).lower()
            for fila in conn.exec_driver_sql(
                "PRAGMA index_info('ix_developer_captures_sha_label')"
            ).all()
            if len(fila) > 2
        ]
        definicion = str(
            conn.exec_driver_sql(
                "SELECT sql FROM sqlite_master WHERE type='index' "
                "AND name='ix_developer_captures_sha_label'"
            ).scalar()
            or ""
        ).lower()
        predicado = " ".join(
            definicion.partition(" where ")[2]
            .replace("developer_captures.", "")
            .replace("(", " ")
            .replace(")", " ")
            .split()
        )
        return bool(
            coincidencia[0][2] == 1
            and coincidencia[0][4] == 1
            and columnas == ["sha256", "label"]
            and (not definicion or predicado == "sha256 is not null")
        )
    fila = conn.exec_driver_sql(
        "SELECT i.indisunique, i.indpred IS NOT NULL, pg_get_indexdef(i.indexrelid) "
        "FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid "
        "WHERE c.relname = 'ix_developer_captures_sha_label'"
    ).first()
    if fila is None:
        return False
    definicion = " ".join(str(fila[2] or "").lower().split()).replace(", ", ",")
    predicado = " ".join(
        definicion.partition(" where ")[2].replace("(", " ").replace(")", " ").split()
    )
    return bool(
        fila[0]
        and fila[1]
        and "(sha256,label)" in definicion
        and predicado == "sha256 is not null"
    )


def _asegurar_indice_developer_captures() -> None:
    """Crea el índice único parcial de capturas solo si falta o no coincide."""
    insp = inspect(engine)
    if "developer_captures" not in insp.get_table_names():
        return
    dialecto = engine.dialect.name
    if dialecto not in ("sqlite", "postgresql"):
        return
    try:
        with engine.begin() as conn:
            if _indice_developer_valido(conn, dialecto):
                return
            duplicados = conn.exec_driver_sql(
                "SELECT COUNT(*) FROM (SELECT 1 FROM developer_captures "
                "WHERE sha256 IS NOT NULL GROUP BY sha256, label HAVING COUNT(*) > 1) d"
            ).scalar()
            if duplicados:
                mensaje = (
                    "developer_captures tiene pares (sha256, label) duplicados; "
                    "depúralos antes de arrancar para crear el índice único parcial"
                )
                _vie_log.error("developer_captures_indice_duplicados detalle=%s", mensaje)
                raise RuntimeError(mensaje)
            existe = conn.exec_driver_sql(
                "SELECT 1 FROM sqlite_master WHERE type='index' "
                "AND name='ix_developer_captures_sha_label'"
                if dialecto == "sqlite"
                else "SELECT 1 FROM pg_indexes WHERE indexname='ix_developer_captures_sha_label'"
            ).first() is not None
            if existe:
                conn.exec_driver_sql("DROP INDEX IF EXISTS ix_developer_captures_sha_label")
            conn.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_developer_captures_sha_label "
                "ON developer_captures (sha256, label) WHERE sha256 IS NOT NULL"
            )
    except SQLAlchemyError as exc:
        if _error_de_conexion(exc):
            raise
        try:
            with engine.connect() as conn:
                if _indice_developer_valido(conn, dialecto):
                    return
        except SQLAlchemyError as recuperacion:
            if _error_de_conexion(recuperacion):
                raise
        _vie_log.error(
            "developer_captures_indice_migracion_fallo original=%s", exc, exc_info=True
        )
        raise RuntimeError(
            "No se pudo crear el índice único de developer_captures (revisa duplicados "
            "de sha256+label o permisos DDL)"
        ) from exc


def _agregar_columnas_captura_developer() -> None:
    """Guarda logs y metadatos del sidecar en developer_captures (#379).

    El video ya no se persiste en el servidor: la fila conserva solo el
    sidecar reconstruible (logs y metadatos validados) para el correo y la
    descarga JSON. Idempotente en SQLite y PostgreSQL; cada columna se agrega
    en su propia transacción.
    """
    insp = inspect(engine)
    if "developer_captures" not in insp.get_table_names():
        return
    agregar = (
        "ADD COLUMN IF NOT EXISTS" if engine.dialect.name == "postgresql" else "ADD COLUMN"
    )
    actuales = {c["name"] for c in insp.get_columns("developer_captures")}
    for columna, defecto in (("logs_json", "'[]'"), ("metadata_json", "'{}'")):
        if columna in actuales:
            continue
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    f"ALTER TABLE developer_captures {agregar} {columna} TEXT NOT NULL DEFAULT {defecto}"
                )
        except SQLAlchemyError as exc:
            if _error_de_conexion(exc):
                raise
            actuales = {
                c["name"] for c in inspect(engine).get_columns("developer_captures")
            }
            if not _error_columna_existente(exc, columna) or columna not in actuales:
                _vie_log.exception(
                    "developer_captures_columna_migracion_fallo columna=%s original=%s",
                    columna,
                    exc,
                )
                raise RuntimeError(
                    f"No se pudo agregar {columna} a developer_captures"
                ) from exc
            _vie_log.warning(
                "developer_captures_columna_ya_existente columna=%s error=%s",
                columna,
                exc,
            )
        else:
            actuales.add(columna)


def _agregar_columnas_contingencia_paquetes() -> None:
    """Columnas e índice de la importación CSV de contingencia (#244).

    Idempotente: en una base existente agrega solo lo que falta y reafirma el
    índice único por conjunto y clave de fila. Cada columna se confirma en su
    propia transacción; si una falla, las anteriores quedan aplicadas y el
    siguiente arranque continúa desde la que falta. En SQLite y PostgreSQL los
    índices únicos permiten varios NULL (paquetes registrados en línea).
    Tolera que otro worker haya agregado una columna o creado el índice entre
    la inspección y la sentencia; un índice que falla por duplicados responde
    con un mensaje accionable en lugar de dejar el arranque a medias.
    """
    insp = inspect(engine)
    if "packages" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("packages")}
    falso = "FALSE" if engine.dialect.name == "postgresql" else "0"
    agregar = "ADD COLUMN IF NOT EXISTS" if engine.dialect.name == "postgresql" else "ADD COLUMN"
    sentencias = {
        "recibido_por": f"ALTER TABLE packages {agregar} recibido_por VARCHAR(120)",
        "importado_contingencia": (
            f"ALTER TABLE packages {agregar} importado_contingencia BOOLEAN DEFAULT {falso} NOT NULL"
        ),
        "clave_contingencia": f"ALTER TABLE packages {agregar} clave_contingencia VARCHAR(160)",
    }
    for columna in (
        "recibido_por",
        "importado_contingencia",
        "clave_contingencia",
    ):
        if columna in cols:
            continue
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql(sentencias[columna])
        except SQLAlchemyError as error:
            presentes = {c["name"] for c in inspect(engine).get_columns("packages")}
            if columna not in presentes:
                _vie_log.exception(
                    "contingencia_paquetes_migracion_fallo columna=%s original=%s",
                    columna,
                    error,
                )
                raise RuntimeError(
                    f"No se pudo agregar la columna {columna} a packages"
                ) from error
            _vie_log.warning(
                "contingencia_paquetes_columna_ya_existente columna=%s error=%s",
                columna,
                error,
            )
    # `create_all` ya crea ix_packages_numero_guia por `index=True` en bases
    # nuevas; en bases previas se crea una sola vez si falta. Se verifica con
    # SQL crudo para no depender del inspector sobre índices parciales.
    with engine.begin() as conn:
        if not _hay_indice(conn, "ix_packages_numero_guia"):
            conn.exec_driver_sql(
                "CREATE INDEX IF NOT EXISTS ix_packages_numero_guia ON packages (numero_guia)"
            )

    def clave_legible(valor) -> str:
        # La clave puede venir de marca_unica (texto libre del CSV): se recorta
        # antes del regex de credenciales para no recorrer textos enormes.
        texto = _sin_credenciales(str(valor)[:200])
        texto = "".join(c if c.isprintable() else "?" for c in texto)[:60]
        return texto

    def definicion_indice(nombre: str) -> str:
        with engine.begin() as conn:
            if engine.dialect.name == "postgresql":
                fila = conn.exec_driver_sql(
                    "SELECT indexdef FROM pg_indexes "
                    "WHERE schemaname = current_schema() AND indexname = %s",
                    (nombre,),
                ).first()
            else:
                fila = conn.exec_driver_sql(
                    "SELECT sql FROM sqlite_master WHERE type = 'index' AND name = ?",
                    (nombre,),
                ).first()
        return (fila[0] if fila and fila[0] else "") or ""

    def indice_valido(
        nombre: str,
        columnas: list[str],
        fragmentos: tuple[str, ...] = (),
        prohibidos: tuple[str, ...] = (),
    ) -> bool:
        indices = {i.get("name"): i for i in inspect(engine).get_indexes("packages")}
        actual = indices.get(nombre)
        if actual is None:
            return False
        columnas_actuales = list(actual.get("column_names") or [])
        definicion_cruda = definicion_indice(nombre)
        definicion_legible = "".join(
            c if c.isprintable() else "?" for c in _sin_credenciales(definicion_cruda[:200])
        )[:200]
        if not actual.get("unique") or len(columnas_actuales) != len(columnas) or set(
            columnas_actuales
        ) != set(columnas):
            _vie_log.error(
                "contingencia_paquetes_indice_invalido indice=%s definicion=%s",
                nombre,
                definicion_legible,
            )
            raise RuntimeError(
                f"El índice {nombre} existe pero no es único sobre "
                f"({', '.join(columnas)}); definición actual: {definicion_legible}; "
                "corrígelo y vuelve a arrancar."
            )
        definicion_compacta = "".join(definicion_cruda.lower().split())
        columnas_en_orden = "(" + ",".join(c.lower() for c in columnas) + ")"
        if columnas_en_orden not in definicion_compacta:
            _vie_log.error(
                "contingencia_paquetes_indice_orden indice=%s definicion=%s",
                nombre,
                definicion_legible,
            )
            raise RuntimeError(
                f"El índice {nombre} existe pero sus columnas no están en el orden "
                f"({', '.join(columnas)}); definición actual: {definicion_legible}; "
                "corrígelo y vuelve a arrancar."
            )
        if fragmentos or prohibidos:
            definicion = " ".join(
                definicion_cruda.lower()
                .replace("::text", " ")
                .replace('"', " ")
                .replace("(", " ")
                .replace(")", " ")
                .split()
            )
            if fragmentos and not all(
                fragmento.lower() in definicion for fragmento in fragmentos
            ):
                raise RuntimeError(
                    f"El índice {nombre} existe pero no tiene la condición parcial esperada; "
                    "corrígelo y vuelve a arrancar."
                )
            if any(prohibido.lower() in definicion for prohibido in prohibidos):
                raise RuntimeError(
                    f"El índice {nombre} existe con una definición no admitida; "
                    "corrígelo y vuelve a arrancar."
                )
        return True

    def asegurar_indice(
        nombre: str,
        columnas: list[str],
        consulta_duplicados: str,
        sentencia: str,
        mensaje_duplicados: str,
        mensaje_error: str,
        fragmentos: tuple[str, ...] = (),
        prohibidos: tuple[str, ...] = (),
    ) -> None:
        if indice_valido(nombre, columnas, fragmentos, prohibidos):
            return
        with engine.begin() as conn:
            duplicados = conn.exec_driver_sql(consulta_duplicados).all()
        if duplicados:
            detalle = ", ".join(
                f"{clave_legible(fila[1])} (conjunto {fila[0]})"
                for fila in duplicados[:5]
            )
            raise RuntimeError(mensaje_duplicados.format(detalle=detalle))
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql(sentencia)
        except SQLAlchemyError as error:
            with engine.begin() as conn:
                existe = _hay_indice(conn, nombre)
            if not existe:
                original = getattr(error, "orig", error)
                codigo = getattr(original, "pgcode", None) or getattr(
                    original, "sqlstate", None
                )
                texto_error = str(original).lower()
                if (
                    codigo == "23505"
                    or "duplicate key" in texto_error
                    or "unique constraint failed" in texto_error
                ):
                    with engine.begin() as conn:
                        concurrentes = conn.exec_driver_sql(consulta_duplicados).all()
                    detalle = ", ".join(
                        f"{clave_legible(fila[1])} (conjunto {fila[0]})"
                        for fila in concurrentes[:5]
                    ) or "duplicados detectados durante la creación del índice"
                    _vie_log.warning(
                        "contingencia_paquetes_indice_duplicados indice=%s detalle=%s",
                        nombre,
                        detalle,
                    )
                    raise RuntimeError(
                        mensaje_duplicados.format(detalle=detalle)
                    ) from error
                _vie_log.exception(
                    "contingencia_paquetes_indice_fallo indice=%s error=%s",
                    nombre,
                    error,
                )
                raise RuntimeError(mensaje_error) from error
            _vie_log.warning(
                "contingencia_paquetes_indice_ya_existente indice=%s error=%s",
                nombre,
                error,
            )
        if not indice_valido(nombre, columnas, fragmentos, prohibidos):
            raise RuntimeError(mensaje_error)
    # La comprobación de duplicados y el CREATE van en transacciones separadas:
    # si otro proceso inserta un duplicado entre ambas, CREATE falla, se
    # releen los duplicados y se detiene con mensaje_duplicados.

    asegurar_indice(
        "uq_packages_conjunto_clave_contingencia",
        ["conjunto_id", "clave_contingencia"],
        "SELECT conjunto_id, clave_contingencia, COUNT(*) FROM packages "
        "WHERE conjunto_id IS NOT NULL AND clave_contingencia IS NOT NULL "
        "GROUP BY conjunto_id, clave_contingencia HAVING COUNT(*) > 1",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_packages_conjunto_clave_contingencia "
        "ON packages (conjunto_id, clave_contingencia)",
        "Hay paquetes con la misma clave de contingencia dentro de un conjunto y no se "
        "puede crear el índice único: {detalle}. Corrige los duplicados y vuelve a arrancar.",
        "No se pudo verificar el índice único de las claves de contingencia; revisa la base "
        "y vuelve a arrancar.",
        prohibidos=("nulls not distinct",),
    )
    asegurar_indice(
        "uq_packages_contingencia_guia_porteria",
        ["conjunto_id", "numero_guia"],
        "SELECT conjunto_id, numero_guia, COUNT(*) FROM packages "
        "WHERE conjunto_id IS NOT NULL AND importado_contingencia "
        "AND status = 'en_porteria' AND numero_guia IS NOT NULL "
        "GROUP BY conjunto_id, numero_guia HAVING COUNT(*) > 1",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_packages_contingencia_guia_porteria "
        "ON packages (conjunto_id, numero_guia) "
        "WHERE importado_contingencia AND status = 'en_porteria' "
        "AND numero_guia IS NOT NULL",
        "Hay paquetes importados en portería con la misma guía dentro de un conjunto y no "
        "se puede crear el índice único: {detalle}. Corrige los duplicados y vuelve a arrancar.",
        "No se pudo verificar el índice único de guías en portería de la contingencia; "
        "revisa la base y vuelve a arrancar.",
        ("where", "importado_contingencia", "en_porteria", "numero_guia", "is not null"),
        prohibidos=("nulls not distinct",),
    )


def _agregar_indices_pagos_manuales() -> None:
    """Índices del historial de pagos manuales (#330); idempotente."""
    sentencias = (
        (
            "ix_pagos_suscripcion_proveedor_pagado_en",
            "CREATE INDEX IF NOT EXISTS ix_pagos_suscripcion_proveedor_pagado_en "
            "ON pagos_suscripcion (proveedor, pagado_en)",
        ),
        (
            "ix_solicitudes_pago_manual_estado_atendida_creada",
            "CREATE INDEX IF NOT EXISTS ix_solicitudes_pago_manual_estado_atendida_creada "
            "ON solicitudes_pago_manual (estado, atendida_en, creada_en)",
        ),
    )
    for nombre, sentencia in sentencias:
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql(sentencia)
        except SQLAlchemyError as exc:
            _vie_log.warning(
                "indice_pagos_manuales_fallo indice=%s error=%s",
                nombre,
                _sin_credenciales(str(exc))[:200],
            )


def _agregar_columnas_visita_pii() -> None:
    """Agrega las columnas PII del correo del visitante si faltan (idempotente)."""
    insp = inspect(engine)
    if "visits" not in set(insp.get_table_names()):
        return
    existentes = {c["name"] for c in insp.get_columns("visits")}
    faltantes = []
    if "visitor_email" not in existentes:
        faltantes.append("ALTER TABLE visits ADD COLUMN visitor_email VARCHAR(120)")
    if "visitor_email_hash" not in existentes:
        faltantes.append("ALTER TABLE visits ADD COLUMN visitor_email_hash VARCHAR(64)")
    with engine.begin() as conn:
        for sentencia in faltantes:
            conn.exec_driver_sql(sentencia)
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_visits_visitor_email_hash "
            "ON visits (visitor_email_hash)"
        )


def _agregar_columnas_storage() -> None:
    """Agrega columnas `storage_key` idempotentes para Object Storage (#467)."""
    tablas = set(inspect(engine).get_table_names())
    cambios = (
        ("packages", "photo_storage_key"),
        ("document_evidence_photos", "storage_key"),
        ("marca_logos", "storage_key"),
    )
    dialecto_postgres = engine.dialect.name == "postgresql"
    for tabla, columna in cambios:
        if tabla not in tablas:
            continue
        cols = {c["name"] for c in inspect(engine).get_columns(tabla)}
        if columna in cols:
            continue
        sentencia = (
            f"ALTER TABLE {tabla} ADD COLUMN IF NOT EXISTS {columna} VARCHAR(255)"
            if dialecto_postgres
            else f"ALTER TABLE {tabla} ADD COLUMN {columna} VARCHAR(255)"
        )
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql(sentencia)
        except SQLAlchemyError as error:
            actuales = {c["name"] for c in inspect(engine).get_columns(tabla)}
            if columna not in actuales:
                raise RuntimeError(
                    f"No se pudo agregar la columna {columna} a {tabla}"
                ) from error


def _agregar_soporte_org_admin() -> None:
    """Agrega columnas e índices parciales idempotentes para `org_admin` (#467)."""
    inspector = inspect(engine)
    tablas = set(inspector.get_table_names())
    es_pg = engine.dialect.name == "postgresql"

    if "organizations" in tablas:
        cols_org = {c["name"] for c in inspector.get_columns("organizations")}
        if "code" not in cols_org:
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    "ALTER TABLE organizations ADD COLUMN code VARCHAR(40)"
                )
        with engine.begin() as conn:
            filas = conn.exec_driver_sql(
                "SELECT id, name FROM organizations WHERE code IS NULL OR code = ''"
            ).all()
            codigos_usados = {
                str(r[0]).strip().lower()
                for r in conn.exec_driver_sql(
                    "SELECT code FROM organizations WHERE code IS NOT NULL AND code <> ''"
                ).all()
                if r[0]
            }
            if "conjuntos" in tablas:
                codigos_usados.update(
                    str(r[0]).strip().lower()
                    for r in conn.exec_driver_sql(
                        "SELECT code FROM conjuntos WHERE code IS NOT NULL AND code <> ''"
                    ).all()
                    if r[0]
                )
            from app.tenancy import desempatar_codigo_organizacion

            for org_id, org_name in filas:
                codigo = desempatar_codigo_organizacion(
                    org_name or "", int(org_id), codigos_usados
                )
                codigos_usados.add(codigo)
                conn.execute(
                    text("UPDATE organizations SET code = :code WHERE id = :id"),
                    {"code": codigo, "id": int(org_id)},
                )
            conn.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_organizations_code "
                "ON organizations (code)"
            )

    if "users" in tablas:
        cols_user = {c["name"] for c in inspector.get_columns("users")}
        if "organization_id" not in cols_user:
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    "ALTER TABLE users ADD COLUMN organization_id INTEGER "
                    "REFERENCES organizations(id)"
                )
        if "pendiente_activacion_pago" not in cols_user:
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    "ALTER TABLE users ADD COLUMN pendiente_activacion_pago "
                    f"BOOLEAN NOT NULL DEFAULT {'FALSE' if es_pg else '0'}"
                )
            inspector.clear_cache()
    if "solicitudes_prueba" in tablas:
        cols_sol = {c["name"] for c in inspector.get_columns("solicitudes_prueba")}
        if "codigo_organizacion" not in cols_sol:
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    "ALTER TABLE solicitudes_prueba ADD COLUMN codigo_organizacion VARCHAR(40)"
                )
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "CREATE INDEX IF NOT EXISTS ix_solicitudes_prueba_codigo_organizacion "
                "ON solicitudes_prueba (codigo_organizacion)"
            )
    if "users" in tablas:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "CREATE INDEX IF NOT EXISTS ix_users_organization_id "
                "ON users (organization_id)"
            )
            # Reemplaza el índice legado de superadmin si no filtraba por `role`,
            # para evitar colisión de username entre superadmin y org_admin.
            recrear_super = False
            if es_pg:
                definicion = conn.execute(
                    text(
                        "SELECT indexdef FROM pg_indexes "
                        "WHERE schemaname = current_schema() "
                        "AND indexname = 'uq_users_superadmin_username_hash'"
                    )
                ).scalar()
                if definicion and "superadmin" not in str(definicion):
                    recrear_super = True
            else:
                definicion = conn.execute(
                    text(
                        "SELECT sql FROM sqlite_master "
                        "WHERE type = 'index' AND name = 'uq_users_superadmin_username_hash'"
                    )
                ).scalar()
                if definicion and "superadmin" not in str(definicion):
                    recrear_super = True
            if recrear_super:
                conn.exec_driver_sql("DROP INDEX IF EXISTS uq_users_superadmin_username_hash")
            conn.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_superadmin_username_hash "
                "ON users (username_hash) WHERE role = 'superadmin' AND conjunto_id IS NULL"
            )
            conn.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_org_admin_username_hash "
                "ON users (organization_id, username_hash) "
                "WHERE role = 'org_admin' AND conjunto_id IS NULL"
            )


def _ensure_schema():
    """Crea tablas y columnas nuevas sin borrar datos existentes."""
    Base.metadata.create_all(engine)
    _agregar_columnas_storage()
    _agregar_soporte_org_admin()
    _agregar_prueba_gratuita_config()
    _agregar_conversion_google_suscripcion()  # #386: marca de conversión de compra
    columnas_suscripcion = {
        columna["name"] for columna in inspect(engine).get_columns("suscripcion_config")
    }
    if (
        "max_conjuntos_organizacion" not in columnas_suscripcion
        or "email_soporte" not in columnas_suscripcion
        or "pagos_habilitados" not in columnas_suscripcion
    ):
        default_pagos = "TRUE" if engine.dialect.name == "postgresql" else "1"
        try:
            with engine.begin() as conn:
                if "max_conjuntos_organizacion" not in columnas_suscripcion:
                    conn.exec_driver_sql(
                        "ALTER TABLE suscripcion_config ADD COLUMN "
                        "max_conjuntos_organizacion INTEGER DEFAULT 10 NOT NULL"
                    )
                if "email_soporte" not in columnas_suscripcion:
                    conn.exec_driver_sql(
                        "ALTER TABLE suscripcion_config ADD COLUMN "
                        "email_soporte VARCHAR(320) DEFAULT 'soporte@vie-app.co' NOT NULL"
                    )
                if "pagos_habilitados" not in columnas_suscripcion:
                    conn.exec_driver_sql(
                        "ALTER TABLE suscripcion_config ADD COLUMN "
                        f"pagos_habilitados BOOLEAN DEFAULT {default_pagos} NOT NULL"
                    )
        except SQLAlchemyError as exc:
            _vie_log.warning(
                "suscripcion_config_columnas_error error=%s",
                _sin_credenciales(str(exc))[:200],
            )
    if "email_ventas" in columnas_suscripcion:
        # Columna legada del correo de ventas: una base existente puede
        # conservarla NOT NULL y bloquear el alta de la fila de configuración.
        # La retirada es best-effort: si el motor no permite DROP COLUMN se
        # conserva la columna y se registra el aviso sin impedir el arranque.
        actuales = {
            columna["name"]
            for columna in inspect(engine).get_columns("suscripcion_config")
        }
        if "email_soporte" in actuales:
            try:
                with engine.begin() as conn:
                    conn.exec_driver_sql(
                        "ALTER TABLE suscripcion_config DROP COLUMN email_ventas"
                    )
            except SQLAlchemyError as exc:
                _vie_log.warning(
                    "suscripcion_config_email_ventas_no_eliminada error=%s",
                    _sin_credenciales(str(exc))[:200],
                )
    # Tablas nuevas del asistente de soporte (#212): `create_all` las crea en
    # SQLite y PostgreSQL si faltan; no alteran tablas existentes ni datos.
    _agregar_api_key_asistente()  # #253: clave del proveedor cifrada
    _agregar_presupuesto_asistente()  # #265: presupuesto, límites y exportación
    _agregar_asistente_conjunto()  # #282: configuración y eventos por conjunto
    _agregar_columnas_conjunto_id()  # antes de cualquier SELECT del ORM
    _agregar_pais_conjunto()  # #226: columna y default CO antes de leer Conjunto
    _agregar_zona_horaria_conjunto()  # #258: override IANA opcional (NULL = país)
    _agregar_marca_organizacion_conjunto()  # #341: tema y logo por Organización/Conjunto
    _agregar_idioma_usuario()  # #315: preferencia de idioma por cuenta
    _agregar_sesion_hash_usuario()  # #407: sesión única por cuenta (hash del sid)
    _agregar_modo_developer_usuario()  # #379: captura IA por cuenta designada
    _agregar_columnas_captura_developer()  # #379: sidecar liviano en la base
    _asegurar_indice_developer_captures()  # #379: índice único parcial
    _agregar_whatsapp_habilitado()  # base anterior a #47: nace apagado
    _agregar_email_habilitado()  # base anterior: correo nace encendido
    _agregar_configuracion_ubicacion()  # base anterior a #227: torre con etiquetas por defecto
    _unificar_codigos_conjunto()  # #116: unicidad de code sin distinguir mayúsculas
    _agregar_indices_pagos_manuales()  # #330: historial por fecha
    insp = inspect(engine)
    cols = {c["name"] for c in insp.get_columns("users")}
    faltantes = {"nombres", "apellidos"} - cols
    if faltantes:
        with engine.begin() as conn:
            for col in faltantes:
                conn.exec_driver_sql(f"ALTER TABLE users ADD COLUMN {col} VARCHAR(120)")
        with SessionLocal() as db:
            viejos = db.query(User).filter(User.nombres.is_(None) | User.apellidos.is_(None)).all()
            for u in viejos:
                partes = (u.full_name or "").strip().split(" ", 1)
                u.nombres = partes[0] or u.username
                u.apellidos = partes[1] if len(partes) > 1 else "-"
            db.commit()
    _relajar_full_name_legado(engine)
    _ampliar_entity_uuid(engine)
    pkg_cols = {c["name"] for c in insp.get_columns("packages")}
    if "tercero" not in pkg_cols:
        # Postgres exige FALSE en un BOOLEAN; SQLite acepta 0
        falso = "FALSE" if engine.dialect.name == "postgresql" else "0"
        with engine.begin() as conn:
            conn.exec_driver_sql(f"ALTER TABLE packages ADD COLUMN tercero BOOLEAN DEFAULT {falso} NOT NULL")
            conn.exec_driver_sql("ALTER TABLE packages ADD COLUMN nombre_tercero VARCHAR(120)")
            conn.exec_driver_sql("ALTER TABLE packages ADD COLUMN cedula_tercero VARCHAR(30)")
            conn.exec_driver_sql(
                "CREATE INDEX IF NOT EXISTS ix_packages_cedula_tercero ON packages (cedula_tercero)"
            )
    faltan_destino = {"tower", "apartment"} - pkg_cols
    if faltan_destino:
        with engine.begin() as conn:
            for col in faltan_destino:
                conn.exec_driver_sql(f"ALTER TABLE packages ADD COLUMN {col} VARCHAR(10)")
    if "salida_auto" not in {c["name"] for c in insp.get_columns("visits")}:
        falso = "FALSE" if engine.dialect.name == "postgresql" else "0"
        with engine.begin() as conn:
            conn.exec_driver_sql(f"ALTER TABLE visits ADD COLUMN salida_auto BOOLEAN DEFAULT {falso} NOT NULL")
    vis_cols = {c["name"] for c in insp.get_columns("visits")}
    for col in ("visitor_nombres", "visitor_apellidos"):
        if col not in vis_cols:
            with engine.begin() as conn:
                conn.exec_driver_sql(f"ALTER TABLE visits ADD COLUMN {col} VARCHAR(80)")
    if "visitor_celular" not in vis_cols:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE visits ADD COLUMN visitor_celular VARCHAR(20)")
    _agregar_columnas_visita_pii()
    vis_cols = {c["name"] for c in inspect(engine).get_columns("visits")}
    if "visitor_role_otro" not in vis_cols:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE visits ADD COLUMN visitor_role_otro VARCHAR(60)")
    pkg_cols = {c["name"] for c in insp.get_columns("packages")}
    for col in ("tercero_nombres", "tercero_apellidos"):
        if col not in pkg_cols:
            with engine.begin() as conn:
                conn.exec_driver_sql(f"ALTER TABLE packages ADD COLUMN {col} VARCHAR(80)")
    if "tercero_celular" not in pkg_cols:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE packages ADD COLUMN tercero_celular VARCHAR(20)")
    if "tercero_email" not in pkg_cols:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE packages ADD COLUMN tercero_email VARCHAR(120)")
    if "metodo_entrega" not in pkg_cols:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE packages ADD COLUMN metodo_entrega VARCHAR(20)")
    # El QR de un paquete de no registrado es una alternativa, no una entrega
    # segura. Corrige filas anteriores a esta regla; el UPDATE es idempotente.
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "UPDATE packages SET metodo_entrega = 'busqueda' "
            "WHERE tercero = TRUE AND metodo_entrega = 'qr'"
        )
    if "numero_guia" not in pkg_cols:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE packages ADD COLUMN numero_guia VARCHAR(40)")
        # El índice ix_packages_numero_guia se asegura en
        # _agregar_columnas_contingencia_paquetes para tener un solo sitio.
    usr_cols = {c["name"] for c in insp.get_columns("users")}
    if "revoked_at" not in {c["name"] for c in insp.get_columns("invitations")}:
        # La tabla nació en esta versión; una base intermedia puede no tenerla.
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE invitations ADD COLUMN revoked_at TIMESTAMP")
    if "celular" not in usr_cols:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE users ADD COLUMN celular VARCHAR(20)")
    if "email" not in usr_cols:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE users ADD COLUMN email VARCHAR(120)")
    # 2FA TOTP (SOC2 CC6.1)
    if "totp_secret" not in usr_cols:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE users ADD COLUMN totp_secret VARCHAR(64)")
    if "totp_enabled" not in usr_cols:
        falso = "FALSE" if engine.dialect.name == "postgresql" else "0"
        with engine.begin() as conn:
            conn.exec_driver_sql(f"ALTER TABLE users ADD COLUMN totp_enabled BOOLEAN DEFAULT {falso} NOT NULL")
    if "totp_backup_hashes" not in usr_cols:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE users ADD COLUMN totp_backup_hashes TEXT")
    faltan_resolucion = {"resuelta_porteria", "resuelta_residente", "resuelta_at"} - pkg_cols
    if faltan_resolucion:
        falso = "FALSE" if engine.dialect.name == "postgresql" else "0"
        with engine.begin() as conn:
            for col in faltan_resolucion:
                if col == "resuelta_at":
                    conn.exec_driver_sql("ALTER TABLE packages ADD COLUMN resuelta_at TIMESTAMP")
                else:
                    conn.exec_driver_sql(f"ALTER TABLE packages ADD COLUMN {col} BOOLEAN DEFAULT {falso} NOT NULL")

    # Documento de identidad: tipo, método y firma (issue #204). Columnas
    # nullable: los registros anteriores quedan sin tipo y se leen como CC.
    columnas_documento = {
        "visits": {
            "id_tipo": "VARCHAR(8)",
            "id_metodo": "VARCHAR(16)",
            "id_firma": "VARCHAR(64)",
        },
        "packages": {
            "tipo_doc_tercero": "VARCHAR(8)",
            "metodo_doc_tercero": "VARCHAR(16)",
            "firma_doc_tercero": "VARCHAR(64)",
        },
    }
    for tabla, columnas in columnas_documento.items():
        existentes = {c["name"] for c in inspect(engine).get_columns(tabla)}
        faltantes_doc = [nombre for nombre in columnas if nombre not in existentes]
        if faltantes_doc:
            with engine.begin() as conn:
                for nombre in faltantes_doc:
                    conn.exec_driver_sql(
                        f"ALTER TABLE {tabla} ADD COLUMN {nombre} {columnas[nombre]}"
                    )

    _migrar_pii(usar_marcador=True)  # #263/#466: cifra PII legada (O(1) con marcador)
    # Piscina: un niño abierto no puede estar duplicado con el mismo acompañante
    # (reintentos/doble toque crearon filas gemelas y contaban doble en las salidas).
    # En cada arranque se cierran los gemelos históricos (queda el más viejo) y se
    # asegura el índice único parcial sobre el HMAC ciego, que bloquea duplicados
    # a nivel de BD aunque dos peticiones compitan. La verificación del índice va
    # por SQL crudo porque el reflejo del inspector no lo ve de forma fiable en
    # todos los dialectos.
    columnas_pool = {c["name"] for c in inspect(engine).get_columns("pool_access")}
    if "menor_nombre_hash" not in columnas_pool:
        raise RuntimeError(
            "Falta pool_access.menor_nombre_hash: la migración PII no completó "
            "la columna antes de asegurar el índice de piscina"
        )
    with engine.begin() as conn:
        if not _indice_pool_es_hash(conn):
            conn.exec_driver_sql("DROP INDEX IF EXISTS uq_pool_nino_abierto")
    with engine.begin() as conn:
        nulos = conn.exec_driver_sql(
            "SELECT COUNT(*) FROM pool_access WHERE persona_tipo = 'nino' "
            "AND exit_at IS NULL AND menor_nombre IS NOT NULL "
            "AND menor_nombre_hash IS NULL"
        ).scalar()
    if nulos:
        raise RuntimeError(
            "Hay niños abiertos sin menor_nombre_hash; vuelve a ejecutar la "
            "migración PII antes de arrancar"
        )
    try:
        with engine.begin() as conn:
            limpiados = conn.exec_driver_sql(
                "DELETE FROM pool_access WHERE persona_tipo = 'nino' AND exit_at IS NULL AND id NOT IN ("
                "SELECT MIN(id) FROM pool_access WHERE persona_tipo = 'nino' AND exit_at IS NULL "
                "GROUP BY acompanante_acceso_id, menor_nombre_hash)"
            ).rowcount
    except DBAPIError as error:
        raise RuntimeError(
            "No se pudieron deduplicar los niños abiertos de pool_access; "
            "revisa la base y vuelve a arrancar."
        ) from error
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_pool_nino_abierto ON pool_access "
                "(acompanante_acceso_id, menor_nombre_hash) "
                "WHERE persona_tipo = 'nino' AND exit_at IS NULL"
            )
    except DBAPIError as error:
        with engine.begin() as conn:
            if not _indice_pool_es_hash(conn):
                raise RuntimeError(
                    "No se pudo crear el índice único uq_pool_nino_abierto sobre "
                    "pool_access(acompanante_acceso_id, menor_nombre_hash); "
                    "revisa duplicados de niños abiertos y vuelve a arrancar."
                ) from error
    with engine.begin() as conn:
        _vie_log.info(
            "pool_dedup dialecto=%s gemelos_cerrados=%s indice_nino=%s",
            engine.dialect.name,
            limpiados,
            _indice_pool_es_hash(conn),
        )
    # `create_all` no toca una tabla existente: si `notification_logs` nació sin
    # la unicidad, este índice la reafirma y frena a dos instancias. Los
    # duplicados de una versión intermedia se colapsan al intento más viejo.
    if "notification_logs" in inspect(engine).get_table_names():
        with engine.begin() as conn:
            falta_unico = not _hay_indice(conn, "uq_notification_logs_clave_unica")
        if falta_unico:
            with engine.begin() as conn:
                # Sin ROW_NUMBER(): las SQLite antiguas no la soportan. Se
                # conserva el envío real más viejo o, si no hay, el más viejo.
                duplicados = conn.exec_driver_sql(
                    "DELETE FROM notification_logs "
                    "WHERE clave_unica IS NOT NULL AND id NOT IN ("
                    "SELECT MIN(id) FROM notification_logs "
                    "WHERE clave_unica IS NOT NULL AND estado = 'enviado' "
                    "GROUP BY clave_unica) AND id NOT IN ("
                    "SELECT MIN(id) FROM notification_logs "
                    "WHERE clave_unica IS NOT NULL AND clave_unica NOT IN ("
                    "SELECT clave_unica FROM notification_logs "
                    "WHERE clave_unica IS NOT NULL AND estado = 'enviado') "
                    "GROUP BY clave_unica)"
                ).rowcount
            if duplicados > 0:
                _vie_log.warning("notification_logs_duplicados=%s", duplicados)
            try:
                with engine.begin() as conn:
                    conn.exec_driver_sql(
                        "CREATE UNIQUE INDEX IF NOT EXISTS uq_notification_logs_clave_unica "
                        "ON notification_logs (clave_unica)"
                    )
            except OperationalError:
                # Otro worker pudo crearlo entre la comprobación y el CREATE.
                with engine.begin() as conn:
                    if not _hay_indice(conn, "uq_notification_logs_clave_unica"):
                        raise
        try:
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    "CREATE INDEX IF NOT EXISTS ix_notification_logs_paquete_canal_estado "
                    "ON notification_logs (package_id, canal, estado)"
                )
        except OperationalError:
            with engine.begin() as conn:
                if not _hay_indice(conn, "ix_notification_logs_paquete_canal_estado"):
                    raise
    _agregar_columnas_contingencia_paquetes()  # #244: CSV de contingencia
    _migrar_multiconjunto()
    # #248: formato efectivo por conjunto, después de rellenar users.conjunto_id
    # en bases anteriores a multi-conjunto.
    _agregar_formato_codigo_conjunto()
    _asegurar_suscripciones_datos_purgados_en()
    _asegurar_columnas_busqueda_catalogo()
    _asegurar_indices_escala()


_INDICES_ESCALA: tuple[tuple[str, str, str, str | None], ...] = (
    ("ix_visits_resident_id_id", "visits", "resident_id, id", None),
    ("ix_visits_conjunto_status_expires", "visits", "conjunto_id, status, expires_at", None),
    ("ix_visits_conjunto_entry_at", "visits", "conjunto_id, entry_at", None),
    ("ix_visits_conjunto_id_id", "visits", "conjunto_id, id", None),
    ("ix_visits_status_expires", "visits", "status, expires_at", None),
    ("ix_visits_status_created", "visits", "status, created_at", None),
    ("ix_visits_entry_guard_id", "visits", "entry_guard_id", None),
    ("ix_visits_exit_guard_id", "visits", "exit_guard_id", None),
    ("ix_packages_resident_id_id", "packages", "resident_id, id", None),
    ("ix_packages_resident_status_delivered", "packages", "resident_id, status, delivered_at", None),
    ("ix_packages_conjunto_status_created", "packages", "conjunto_id, status, created_at", None),
    ("ix_packages_conjunto_status_delivered", "packages", "conjunto_id, status, delivered_at", None),
    ("ix_packages_conjunto_id_id", "packages", "conjunto_id, id", None),
    ("ix_packages_status_delivered", "packages", "status, delivered_at", None),
    ("ix_packages_status_created", "packages", "status, created_at", None),
    ("ix_packages_photo_delete_after", "packages", "photo_delete_after", None),
    ("ix_packages_delivered_by", "packages", "delivered_by", None),
    ("ix_pool_access_conjunto_exit_at", "pool_access", "conjunto_id, exit_at", None),
    ("ix_pool_access_conjunto_entry_at", "pool_access", "conjunto_id, entry_at", None),
    ("ix_pool_access_acompanante_id", "pool_access", "acompanante_acceso_id", None),
    ("ix_pool_access_resident_id", "pool_access", "resident_id", None),
    ("ix_pool_access_entry_guard_id", "pool_access", "entry_guard_id", None),
    ("ix_pool_access_exit_guard_id", "pool_access", "exit_guard_id", None),
    ("ix_users_username_hash", "users", "username_hash", None),
    ("ix_users_conjunto_role_active", "users", "conjunto_id, role, active", None),
    ("ix_users_role_conjunto", "users", "role, conjunto_id", None),
    ("ix_users_developer_mode", "users", "id", "developer_mode IS TRUE"),
    (
        "ix_invitations_vigentes",
        "invitations",
        "user_id, expires_at",
        "used_at IS NULL AND revoked_at IS NULL",
    ),
    ("ix_suscripciones_estado_periodo_fin", "suscripciones", "estado, periodo_fin", None),
    ("ix_suscripciones_estado_gracia", "suscripciones", "estado, gracia_hasta", None),
    ("ix_suscripciones_estado_cancelada", "suscripciones", "estado, cancelada_en", None),
    ("ix_suscripciones_datos_purgados_en", "suscripciones", "datos_purgados_en", None),
    (
        "ix_asistente_uso_conjunto_origen_fecha",
        "asistente_uso_evento",
        "conjunto_id, clave_origen, fecha_utc",
        None,
    ),
    (
        "ix_asistente_uso_origen_fecha_estado",
        "asistente_uso_evento",
        "clave_origen, fecha_utc, estado",
        None,
    ),
    (
        "ix_asistente_uso_origen_creado_id",
        "asistente_uso_evento",
        "clave_origen, created_at, id",
        None,
    ),
    ("ix_edit_logs_conjunto_id_id", "edit_logs", "conjunto_id, id", None),
    ("ix_edit_logs_editor_id", "edit_logs", "editor_id", None),
    ("ix_feedback_user_created", "feedback", "user_id, created_at", None),
    ("ix_feedback_created_id", "feedback", "created_at, id", None),
    (
        "ix_notification_logs_pkg_estado_enviado",
        "notification_logs",
        "package_id, estado, enviado_at",
        None,
    ),
    ("ix_document_evidence_photos_created_by_id", "document_evidence_photos", "created_by_id", None),
    ("ix_package_document_checks_verifier_id", "package_document_checks", "verifier_id", None),
    ("ix_marca_logos_creado_por_id", "marca_logos", "creado_por_id", None),
    ("ix_auditoria_marca_organizacion_actor_id", "auditoria_marca_organizacion", "actor_id", None),
    ("ix_organizations_name_norm", "organizations", "name_norm", None),
    ("ix_conjuntos_name_norm", "conjuntos", "name_norm", None),
    ("ix_conjuntos_code_norm", "conjuntos", "code_norm", None),
    ("ix_conjuntos_org_name_norm_id", "conjuntos", "organization_id, name_norm, id", None),
)


def _asegurar_columnas_busqueda_catalogo() -> None:
    """Agrega y rellena `name_norm`/`code_norm` (no PII) y GIN `pg_trgm` best-effort (#466)."""
    insp = inspect(engine)
    tablas = set(insp.get_table_names())
    postgres = engine.dialect.name == "postgresql"
    agregar = "ADD COLUMN IF NOT EXISTS" if postgres else "ADD COLUMN"

    if "organizations" in tablas:
        cols_org = {c["name"] for c in insp.get_columns("organizations")}
        if "name_norm" not in cols_org:
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    f"ALTER TABLE organizations {agregar} name_norm VARCHAR(200)"
                )
        ultimo_org_id = 0
        for _ in range(10000):
            with engine.begin() as conn:
                filas = conn.execute(
                    text(
                        "SELECT id, name FROM organizations "
                        "WHERE id > :ultimo_id AND name_norm IS NULL "
                        "ORDER BY id LIMIT 500"
                    ),
                    {"ultimo_id": ultimo_org_id},
                ).all()
                if not filas:
                    break
                ultimo_org_id = int(filas[-1][0])
                for oid, nombre in filas:
                    conn.execute(
                        text("UPDATE organizations SET name_norm = :norm WHERE id = :id"),
                        {
                            "norm": normalizar_busqueda_institucional(nombre),
                            "id": oid,
                        },
                    )
                if len(filas) < 500:
                    break

    if "conjuntos" in tablas:
        cols_con = {c["name"] for c in insp.get_columns("conjuntos")}
        if "name_norm" not in cols_con:
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    f"ALTER TABLE conjuntos {agregar} name_norm VARCHAR(200)"
                )
        if "code_norm" not in cols_con:
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    f"ALTER TABLE conjuntos {agregar} code_norm VARCHAR(80)"
                )
        ultimo_conj_id = 0
        for _ in range(10000):
            with engine.begin() as conn:
                filas = conn.execute(
                    text(
                        "SELECT id, name, code FROM conjuntos "
                        "WHERE id > :ultimo_id AND (name_norm IS NULL OR code_norm IS NULL) "
                        "ORDER BY id LIMIT 500"
                    ),
                    {"ultimo_id": ultimo_conj_id},
                ).all()
                if not filas:
                    break
                ultimo_conj_id = int(filas[-1][0])
                for cid, nombre, codigo in filas:
                    conn.execute(
                        text(
                            "UPDATE conjuntos SET name_norm = :nn, code_norm = :cn "
                            "WHERE id = :id"
                        ),
                        {
                            "nn": normalizar_busqueda_institucional(nombre),
                            "cn": normalizar_busqueda_institucional(codigo),
                            "id": cid,
                        },
                    )
                if len(filas) < 500:
                    break

    if postgres and {"organizations", "conjuntos"} <= tablas:
        with advisory_lock_pg(LOCK_DDL_ESQUEMA, motor=engine) as obtenido:
            if not obtenido:
                _vie_log.info("busqueda_norm_gin_otro_worker_activo")
                return
            with engine.execution_options(isolation_level="AUTOCOMMIT").connect() as conn:
                desactivar_statement_timeout(conn)
                try:
                    try:
                        conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS pg_trgm")
                    except (OperationalError, DBAPIError) as exc:
                        _vie_log.warning(
                            "pg_trgm_no_disponible degradando_a_btree=true tipo=%s",
                            type(exc).__name__,
                        )
                        return
                    esquema = (
                        conn.execute(text("SELECT current_schema()")).scalar() or "public"
                    )
                    esquema_sql = str(esquema).replace('"', '""')
                    for idx_nombre, tabla, columna in (
                        ("ix_organizations_name_norm_trgm", "organizations", "name_norm"),
                        ("ix_conjuntos_name_norm_trgm", "conjuntos", "name_norm"),
                        ("ix_conjuntos_code_norm_trgm", "conjuntos", "code_norm"),
                    ):
                        try:
                            fila = conn.execute(
                                text(
                                    "SELECT i.indisvalid FROM pg_class c "
                                    "JOIN pg_index i ON i.indexrelid = c.oid "
                                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                                    "WHERE c.relname = :nombre AND n.nspname = :esquema"
                                ),
                                {"nombre": idx_nombre, "esquema": esquema},
                            ).first()
                            if fila is not None:
                                if bool(fila[0]):
                                    continue
                                conn.exec_driver_sql(
                                    f'DROP INDEX CONCURRENTLY IF EXISTS "{esquema_sql}"."{idx_nombre}"'
                                )
                            conn.exec_driver_sql(
                                f'CREATE INDEX CONCURRENTLY IF NOT EXISTS "{idx_nombre}" '
                                f'ON "{esquema_sql}"."{tabla}" USING gin ("{columna}" gin_trgm_ops)'
                            )
                        except (OperationalError, DBAPIError) as exc:
                            _vie_log.warning(
                                "pg_trgm_indice_omitido indice=%s tipo=%s",
                                idx_nombre,
                                type(exc).__name__,
                            )
                finally:
                    restaurar_statement_timeout(conn)


def _asegurar_suscripciones_datos_purgados_en() -> None:
    """Agrega `suscripciones.datos_purgados_en` nullable si falta (#466)."""
    insp = inspect(engine)
    if "suscripciones" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("suscripciones")}
    if "datos_purgados_en" in cols:
        return
    agregar = (
        "ADD COLUMN IF NOT EXISTS" if engine.dialect.name == "postgresql" else "ADD COLUMN"
    )
    with engine.begin() as conn:
        conn.exec_driver_sql(
            f"ALTER TABLE suscripciones {agregar} datos_purgados_en TIMESTAMP"
        )


def _crear_indice_seguro(
    conn_autocommit,
    nombre: str,
    tabla: str,
    expresion: str,
    donde: str | None = None,
) -> None:
    """Crea un índice de forma segura en PostgreSQL (`CONCURRENTLY`) o SQLite.

    En PostgreSQL detecta índices previamente interrumpidos (`indisvalid = false`),
    ejecuta `DROP INDEX CONCURRENTLY IF EXISTS` y recrea fuera de transacción.
    """
    clausula_where = f" WHERE {donde}" if donde else ""
    if conn_autocommit.dialect.name == "postgresql":
        fila = conn_autocommit.execute(
            text(
                "SELECT i.indisvalid FROM pg_class c "
                "JOIN pg_index i ON i.indexrelid = c.oid "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE c.relname = :nombre AND n.nspname = current_schema()"
            ),
            {"nombre": nombre},
        ).first()
        if fila is not None:
            if bool(fila[0]):
                return
            _vie_log.warning("indice_invalido_recreando nombre=%s", nombre)
            conn_autocommit.exec_driver_sql(
                f'DROP INDEX CONCURRENTLY IF EXISTS "{nombre}"'
            )
        conn_autocommit.exec_driver_sql(
            f'CREATE INDEX CONCURRENTLY IF NOT EXISTS "{nombre}" '
            f'ON "{tabla}" ({expresion}){clausula_where}'
        )
        return
    conn_autocommit.exec_driver_sql(
        f'CREATE INDEX IF NOT EXISTS "{nombre}" '
        f'ON "{tabla}" ({expresion}){clausula_where}'
    )


def _asegurar_indices_escala() -> None:
    """Asegura los índices P0/P1 de escalabilidad sin bloquear escrituras en PG."""
    insp = inspect(engine)
    tablas = set(insp.get_table_names())
    cols_por_tabla: dict[str, set[str]] = {}
    postgres = engine.dialect.name == "postgresql"

    def _correr(conn) -> None:
        if postgres:
            desactivar_statement_timeout(conn)
        insp_conn = inspect(conn)
        for nombre, tabla, expresion, donde in _INDICES_ESCALA:
            if tabla not in tablas:
                continue
            if tabla not in cols_por_tabla:
                cols_por_tabla[tabla] = {
                    c["name"] for c in insp_conn.get_columns(tabla)
                }
            req = {c.strip().split()[0] for c in expresion.split(",")}
            if not (req <= cols_por_tabla[tabla]):
                continue
            try:
                _crear_indice_seguro(conn, nombre, tabla, expresion, donde)
            except (OperationalError, DBAPIError, SQLAlchemyError) as exc:
                _vie_log.warning(
                    "indice_escala_error nombre=%s tabla=%s tipo=%s",
                    nombre,
                    tabla,
                    type(exc).__name__,
                )

    if postgres:
        with advisory_lock_pg(LOCK_DDL_ESQUEMA, motor=engine) as obtenido:
            if not obtenido:
                _vie_log.info("indices_escala_otro_worker_activo")
                return
            with engine.execution_options(isolation_level="AUTOCOMMIT").connect() as conn:
                try:
                    _correr(conn)
                finally:
                    restaurar_statement_timeout(conn)
    else:
        with engine.begin() as conn:
            _correr(conn)
    _vie_log.info("indices_escala_verificados total=%s", len(_INDICES_ESCALA))


def preparar_esquema() -> None:
    """Punto de entrada público para scripts de operación: crea y migra el esquema.

    `_ensure_schema` es el nombre interno que usa el arranque; los scripts no
    dependen de un símbolo privado."""
    _ensure_schema()


def migrar_pii() -> None:
    """Punto de entrada público para rotar la clave PII sin levantar la app."""
    _migrar_pii()


def _verificar_secreto() -> None:
    """Sin VIE_SECRET las sesiones y los QR quedan firmados con una clave pública."""
    secreto = os.environ.get("VIE_SECRET", "")
    if secreto and secreto != "dev-secret-change-me":
        return
    if os.environ.get("VIE_DEV") == "1":
        _vie_log.warning("VIE_SECRET no configurado: modo desarrollo explícito (VIE_DEV=1)")
        return
    raise RuntimeError(
        "VIE_SECRET no está configurado. Define un secreto largo en el entorno; "
        "para desarrollo local usa VIE_DEV=1 solo si aceptas el riesgo."
    )


INTERVALO_MANTENIMIENTO_SEGUNDOS = 6 * 60 * 60


def _ejecutar_mantenimiento_operativo() -> None:
    """Ejecuta limpiezas operativas por lotes fuera del camino crítico de arranque."""
    with advisory_lock_pg(LOCK_MANTENIMIENTO, motor=engine) as obtenido:
        if not obtenido:
            return
        limpiezas = (
            ("limpiar_fotos_vencidas", api.limpiar_fotos_vencidas),
            ("auto_finalizar_visitas", api.auto_finalizar_visitas),
            ("asignar_codigos_faltantes", api.asignar_codigos_faltantes),
            ("purgar_visitas_antiguas", api.purgar_visitas_antiguas),
            ("purgar_paquetes_antiguos", api.purgar_paquetes_antiguos),
            ("autoconfirmar_paquetes", api.autoconfirmar_paquetes),
            (
                "limpiar_fotos_documento_vencidas",
                api.limpiar_fotos_documento_vencidas,
            ),
            (
                "monitorear_secuencias_int4",
                monitoreo_escala.registrar_alerta_secuencias,
            ),
            (
                "procesar_cola_borrado_storage",
                almacenamiento.procesar_cola_borrado_storage,
            ),
        )
        for nombre, limpieza in limpiezas:
            with engine.connect() as conn:
                with sin_statement_timeout(conn):
                    with SessionLocal(bind=conn) as db:
                        try:
                            limpieza(db)
                        except Exception as exc:
                            _vie_log.warning(
                                "mantenimiento_error tarea=%s tipo=%s",
                                nombre,
                                type(exc).__name__,
                            )
                            _rollback_barrido(db, nombre)


async def _bucle_mantenimiento(
    app: FastAPI,
) -> None:
    """Corre limpiezas operativas periódicas tras quedar listo el esquema."""
    evento = getattr(app.state, "arranque_terminado", None)
    if evento is not None:
        await evento.wait()
        if not getattr(app.state, "arranque_ok", False):
            return
    # Espera breve tras el arranque para no competir con el tráfico inicial.
    await asyncio.sleep(10)
    while True:
        try:
            await asyncio.to_thread(_ejecutar_mantenimiento_operativo)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            _vie_log.warning(
                "barrido_mantenimiento_error tipo=%s",
                type(exc).__name__,
            )
        await asyncio.sleep(INTERVALO_MANTENIMIENTO_SEGUNDOS)


async def _bucle_retencion_suscripciones(
    app: FastAPI | None = None,
) -> None:
    """Ejecuta la retención y la baja de pruebas tras el arranque y cada 24 h."""
    if app is not None:
        evento = getattr(app.state, "arranque_terminado", None)
        if evento is not None:
            await evento.wait()
            if not getattr(app.state, "arranque_ok", False):
                return
    while True:
        try:
            await asyncio.to_thread(_ejecutar_retencion_suscripciones)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            _vie_log.warning(
                "barrido_retencion_suscripciones_error tipo=%s",
                type(exc).__name__,
            )
        await asyncio.sleep(24 * 60 * 60)


async def _bucle_recordatorios_tras_arranque(
    app: FastAPI,
) -> None:
    evento = getattr(app.state, "arranque_terminado", None)
    if evento is not None:
        await evento.wait()
        if not getattr(app.state, "arranque_ok", False):
            return
    await recordatorios.bucle_recordatorios()


async def _bucle_volcado_tras_arranque(
    app: FastAPI,
) -> None:
    evento = getattr(app.state, "arranque_terminado", None)
    if evento is not None:
        await evento.wait()
        if not getattr(app.state, "arranque_ok", False):
            return
    await estadisticas_web.bucle_volcado()


def _rollback_barrido(db, nombre: str) -> None:
    try:
        db.rollback()
    except Exception as rollback_exc:
        _vie_log.warning(
            "%s_rollback_error tipo=%s", nombre, type(rollback_exc).__name__
        )


def _purgar_pruebas_vencidas_seguro(db) -> None:
    """Barrido de pruebas vencidas sin tumbar el arranque por un error transitorio."""
    try:
        pruebas_gratuitas.purgar_pruebas_vencidas(db)
    except Exception as exc:
        _vie_log.warning(
            "barrido_pruebas_vencidas_error tipo=%s detalle=%s",
            type(exc).__name__,
            _sin_credenciales(str(exc))[:200],
        )
        _rollback_barrido(db, "barrido_pruebas_vencidas")


def _ejecutar_retencion_suscripciones() -> None:
    with advisory_lock_pg(LOCK_RETENCION, motor=engine) as obtenido:
        if not obtenido:
            return
        # Cada limpieza vive en su propia sesión y try/except: un fallo de la
        # retención de 6 meses no debe impedir la baja de pruebas gratuitas.
        with SessionLocal() as db:
            try:
                retencion_suscripciones.purgar_conjuntos_vencidos(db)
            except Exception as exc:
                _vie_log.warning(
                    "barrido_retencion_suscripciones_error tipo=%s detalle=%s",
                    type(exc).__name__,
                    _sin_credenciales(str(exc))[:200],
                )
                _rollback_barrido(db, "barrido_retencion_suscripciones")
        with SessionLocal() as db:
            _purgar_pruebas_vencidas_seguro(db)
            try:
                pruebas_gratuitas.limpiar_solicitudes_prueba_vencidas(db)
            except Exception as exc:
                _vie_log.warning(
                    "barrido_solicitudes_prueba_error tipo=%s detalle=%s",
                    type(exc).__name__,
                    _sin_credenciales(str(exc))[:200],
                )
                _rollback_barrido(db, "barrido_solicitudes_prueba")
            try:
                pruebas_gratuitas.enviar_recordatorios_prueba(db)
            except Exception as exc:
                _vie_log.warning(
                    "barrido_recordatorios_prueba_error tipo=%s detalle=%s",
                    type(exc).__name__,
                    _sin_credenciales(str(exc))[:200],
                )
                _rollback_barrido(db, "barrido_recordatorios_prueba")
        with SessionLocal() as db:
            try:
                estadisticas_web.purgar_visitas_antiguas(db)
            except Exception as exc:
                _vie_log.warning(
                    "barrido_visitas_web_error tipo=%s detalle=%s",
                    type(exc).__name__,
                    _sin_credenciales(str(exc))[:200],
                )
                _rollback_barrido(db, "barrido_visitas_web")


def _reportar_barrido(tarea: asyncio.Task, nombre: str = "barrido_recordatorios") -> None:
    """Si el bucle muere fuera de lo previsto, deja rastro en el log."""
    if tarea.cancelled():
        return
    error = tarea.exception()
    if error is not None:
        _vie_log.error("%s_terminó tipo=%s", nombre, type(error).__name__)


REINTENTO_ARRANQUE_SEGUNDOS = 5
MAX_INTENTOS_ARRANQUE = 12
ESPERA_ESQUEMA_SEGUNDOS = 75
ESPERA_INTENTO_ARRANQUE_SEGUNDOS = 60
ESPERA_APAGADO_SEGUNDOS = 2
RUTAS_SIN_ESQUEMA = ("/health", "/i18n")
_CREDENCIALES_URL = re.compile(r"(://)[^/\s]*@")
_QUERY_URL = re.compile(r"(\?)[^\s\"')]+")
_PASSWORD_EN_TEXTO = re.compile(
    r"""(?ix)
    ((?:password|passwd|pwd|secret|token)\s*=\s*)
    (?:'[^']*'|"[^"]*"|[^\s&;]+)
    """
)


def _sin_credenciales(texto: str) -> str:
    """Quita usuario:clave, query strings y password=... antes de escribir un log."""
    texto = _CREDENCIALES_URL.sub(r"\1:***@", texto)
    texto = _QUERY_URL.sub(r"\1***", texto)
    return _PASSWORD_EN_TEXTO.sub(r"\1***", texto)


def _error_de_conexion(error: Exception) -> bool:
    """Error transitorio de conexión/pool que justifica reintentar el arranque."""
    if isinstance(
        error,
        (OperationalError, InterfaceError, OSError, SQLAlchemyTimeoutError),
    ):
        return True
    return isinstance(error, DBAPIError) and bool(
        getattr(error, "connection_invalidated", False)
    )


def _trabajo_arranque(parada: threading.Event | None = None) -> None:
    """Migra el esquema e importa credenciales heredadas (bloqueante, va en hilo).

    Las purgas y limpiezas operativas corren en segundo plano tras abrir el
    tráfico (`_bucle_mantenimiento` y `_bucle_retencion_suscripciones`) para
    evitar 503 durante despliegues en bases con cientos de miles de conjuntos.
    """
    detener = parada.is_set if parada is not None else lambda: False
    if detener():
        return
    _ensure_schema()
    if detener():
        return
    integraciones.importar_credenciales_heredadas()


def _lanzar_trabajo_arranque(
    loop: asyncio.AbstractEventLoop,
    parada: threading.Event | None,
) -> tuple[asyncio.Future, threading.Thread]:
    """Corre `_trabajo_arranque` en un hilo daemon y devuelve el Future y el hilo.

    Un hilo daemon evita que el apagado de Uvicorn espere a una migración que
    sigue viva en el executor por defecto. Si el event loop ya cerró, el hilo
    termina sin notificar a nadie.
    """
    futuro = loop.create_future()

    def cumplir(resultado, error):
        if futuro.done():
            return
        if error is not None:
            futuro.set_exception(error)
        else:
            futuro.set_result(resultado)

    def correr():
        error = None
        try:
            _trabajo_arranque(parada)
        except BaseException as exc:
            error = exc
        try:
            loop.call_soon_threadsafe(cumplir, None, error)
        except RuntimeError:
            _vie_log.warning("arranque_hilo_sin_event_loop")

    hilo = threading.Thread(
        target=correr,
        name="vie-arranque-db",
        daemon=True,
    )
    hilo.start()
    return futuro, hilo


async def _marcar_listo_tardio(
    app: FastAPI,
    futuro: asyncio.Future,
    parada: threading.Event | None,
) -> None:
    """Si un intento vencido termina bien después, deja la app lista."""
    try:
        await futuro
    except asyncio.CancelledError:
        futuro.cancel()
        raise
    except Exception as error:
        _vie_log.error(
            "arranque_db_fallo_tardio tipo=%s error=%s",
            type(error).__name__,
            _sin_credenciales(str(error))[:300],
        )
        return
    if parada is not None and parada.is_set():
        return
    app.state.arranque_ok = True
    app.state.arranque_timeout = False
    _vie_log.info("arranque_listo")


async def _preparar_arranque(app: FastAPI) -> None:
    """Prepara la base sin bloquear el arranque de Uvicorn.

    Uvicorn no abre el puerto hasta que el lifespan retorna. Si las migraciones
    corren dentro del lifespan, el servicio tarda en aceptar conexiones al
    despertar el contenedor. Esta tarea corre
    las migraciones en un hilo y reintenta solo los errores de conexión, hasta
    `MAX_INTENTOS_ARRANQUE`; si un intento vence, no se relanza otro hilo
    mientras el anterior siga vivo: la tarea tardía marca la app lista si
    termina bien.
    """
    loop = asyncio.get_running_loop()
    parada = getattr(app.state, "parada_arranque", None)
    fin = getattr(app.state, "arranque_terminado", None)
    try:
        for intento in range(1, MAX_INTENTOS_ARRANQUE + 1):
            if parada is not None and parada.is_set():
                return
            futuro, hilo = _lanzar_trabajo_arranque(loop, parada)
            app.state.hilo_arranque = hilo
            try:
                completado, _ = await asyncio.wait(
                    {futuro},
                    timeout=ESPERA_INTENTO_ARRANQUE_SEGUNDOS,
                )
            except asyncio.CancelledError:
                futuro.cancel()
                raise
            if not completado:
                app.state.arranque_timeout = True
                if fin is not None:
                    fin.set()
                _vie_log.error(
                    "arranque_db_timeout intento=%s/%s segundos=%s espera_en_segundo_plano=true",
                    intento,
                    MAX_INTENTOS_ARRANQUE,
                    ESPERA_INTENTO_ARRANQUE_SEGUNDOS,
                )
                app.state.tarea_tardia = asyncio.create_task(
                    _marcar_listo_tardio(app, futuro, parada)
                )
                return
            try:
                futuro.result()
            except Exception as error:
                if not _error_de_conexion(error):
                    _vie_log.error(
                        "arranque_db_fallo tipo=%s error=%s traza=%s",
                        type(error).__name__,
                        _sin_credenciales(str(error))[:300],
                        _sin_credenciales(traceback.format_exc(limit=8))[:2000],
                    )
                    return
                ultimo = intento == MAX_INTENTOS_ARRANQUE
                _vie_log.error(
                    "arranque_db_%s intento=%s/%s tipo=%s error=%s",
                    "fallo" if ultimo else "reintento",
                    intento,
                    MAX_INTENTOS_ARRANQUE,
                    type(error).__name__,
                    _sin_credenciales(str(error))[:300],
                )
                if ultimo or (parada is not None and parada.is_set()):
                    return
                await asyncio.sleep(REINTENTO_ARRANQUE_SEGUNDOS)
                if parada is not None and parada.is_set():
                    return
            else:
                if parada is not None and parada.is_set():
                    return
                app.state.arranque_ok = True
                app.state.arranque_timeout = False
                _vie_log.info("arranque_listo")
                return
    finally:
        if fin is not None:
            fin.set()


def _reportar_arranque(tarea: asyncio.Task) -> None:
    """Si la preparación muere fuera de lo previsto, deja rastro en el log."""
    if tarea.cancelled():
        return
    try:
        error = tarea.exception()
    except asyncio.CancelledError:
        return
    if error is not None:
        _vie_log.error(
            "arranque_terminó tipo=%s error=%s traza=%s",
            type(error).__name__,
            _sin_credenciales(str(error))[:300],
            _sin_credenciales("".join(traceback.format_exception(error)))[:2000],
        )


class EsperarEsquemaMiddleware:
    """Retiene las rutas que usan la base hasta que termina el arranque.

    /health y los estáticos responden de inmediato para que el puerto quede
    vivo aunque la base tarde. El resto espera a la migración, o recibe 503 con
    Retry-After si excede el límite o el arranque falló.
    """

    def __init__(self, app):
        self.app = app

    @staticmethod
    def _ruta_libre(path: str) -> bool:
        limpio = unquote(path).replace("\\", "/")
        normalizado = posixpath.normpath("/" + limpio.lstrip("/"))
        return normalizado in RUTAS_SIN_ESQUEMA or limitador.ruta_sin_limite(path)

    @staticmethod
    async def _responder_503(scope, receive, send, detalle: str) -> None:
        if i18n.clave_existe(detalle):
            detalle = i18n.traducir(i18n.idioma_de_scope(scope), detalle)
        respuesta = JSONResponse(
            {"detail": detalle},
            status_code=503,
            headers={"Retry-After": "5"},
        )
        await respuesta(scope, receive, send)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and not self._ruta_libre(scope.get("path", "")):
            estado = scope["app"].state
            evento = getattr(estado, "arranque_terminado", None)
            if evento is not None:
                if getattr(estado, "cerrando", False):
                    await self._responder_503(
                        scope,
                        receive,
                        send,
                        "error.servicio_apagando",
                    )
                    return
                if not evento.is_set():
                    try:
                        await asyncio.wait_for(evento.wait(), timeout=ESPERA_ESQUEMA_SEGUNDOS)
                    except asyncio.TimeoutError:
                        await self._responder_503(
                            scope,
                            receive,
                            send,
                            "error.base_preparando",
                        )
                        return
                if not getattr(estado, "arranque_ok", False):
                    if getattr(estado, "cerrando", False):
                        detalle = "error.servicio_apagando"
                    elif getattr(estado, "arranque_timeout", False):
                        detalle = "error.base_lenta"
                    else:
                        detalle = "error.base_no_preparada"
                    await self._responder_503(scope, receive, send, detalle)
                    return
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _verificar_secreto()
    limitador.avisar_configuracion_proxy()
    limitador.validar_configuracion_redis()
    almacenamiento.validar_configuracion_storage()
    app.state.arranque_terminado = asyncio.Event()
    app.state.arranque_ok = False
    app.state.arranque_timeout = False
    app.state.cerrando = False
    app.state.parada_arranque = threading.Event()
    app.state.tarea_tardia = None
    preparacion = asyncio.create_task(_preparar_arranque(app))
    app.state.preparacion = preparacion
    preparacion.add_done_callback(_reportar_arranque)
    mantenimiento = asyncio.create_task(_bucle_mantenimiento(app))
    app.state.barrido_mantenimiento = mantenimiento
    mantenimiento.add_done_callback(
        lambda tarea: _reportar_barrido(tarea, "barrido_mantenimiento")
    )
    barrido = asyncio.create_task(
        _bucle_recordatorios_tras_arranque(app)
    )
    app.state.barrido_recordatorios = barrido
    barrido.add_done_callback(_reportar_barrido)
    retencion = asyncio.create_task(
        _bucle_retencion_suscripciones(app)
    )
    app.state.barrido_retencion = retencion
    retencion.add_done_callback(
        lambda tarea: _reportar_barrido(tarea, "barrido_retencion_suscripciones")
    )
    volcado_web = asyncio.create_task(
        _bucle_volcado_tras_arranque(app)
    )
    volcado_web.add_done_callback(
        lambda tarea: _reportar_barrido(tarea, "bucle_volcado_estadisticas_web")
    )
    try:
        yield
    finally:
        app.state.cerrando = True
        app.state.parada_arranque.set()
        mantenimiento.cancel()
        barrido.cancel()
        retencion.cancel()
        volcado_web.cancel()
        preparacion.cancel()
        with suppress(asyncio.CancelledError):
            await mantenimiento
        with suppress(asyncio.CancelledError):
            await barrido
        with suppress(asyncio.CancelledError):
            await retencion
        with suppress(asyncio.CancelledError):
            await volcado_web
        with suppress(asyncio.CancelledError, asyncio.TimeoutError):
            await asyncio.wait_for(preparacion, timeout=ESPERA_APAGADO_SEGUNDOS)
        tardia = getattr(app.state, "tarea_tardia", None)
        if tardia is not None:
            tardia.cancel()
            with suppress(asyncio.CancelledError, asyncio.TimeoutError):
                await asyncio.wait_for(tardia, timeout=ESPERA_APAGADO_SEGUNDOS)
        hilo = getattr(app.state, "hilo_arranque", None)
        if hilo is not None and hilo.is_alive():
            _vie_log.warning("apagado_con_arranque_en_curso")
        # Sin lifespan activo (por ejemplo, TestClient sin contexto) no hay
        # preparación pendiente que esperar; el siguiente lifespan crea estado nuevo.
        # La tarea captura su propio evento de fin, así que puede limpiarse aunque
        # su cancelación siga pendiente.
        app.state.arranque_terminado = None
        app.state.preparacion = None
        app.state.tarea_tardia = None
        app.state.hilo_arranque = None
        app.state.arranque_ok = False
        app.state.arranque_timeout = False
        app.state.cerrando = False
        app.state.parada_arranque = None
        app.state.barrido_mantenimiento = None
        app.state.barrido_retencion = None
        try:
            mercadopago.cerrar_cliente()
        except Exception as exc:
            _vie_log.warning("mercadopago_cierre_error tipo=%s", type(exc).__name__)
        try:
            estadisticas_web.cerrar_geo()
        except Exception as exc:
            _vie_log.warning("geoip_cierre_error tipo=%s", type(exc).__name__)


class EstaticosConCache(StaticFiles):
    """Sirve /static con Cache-Control explícito. Sin esta cabecera los navegadores
    aplican caché heurístico (10% de la antigüedad del Last-Modified) y un celular
    puede quedar horas con un JS viejo.

    Las URLs que traen `?v=hash` no cambian de contenido sin cambiar de URL: se
    cachean un año como inmutables. Los demás estáticos (iconos, bandera, manifest)
    conservan un día. `sw.js` se revalida siempre para que el service worker nuevo
    llegue en la siguiente visita."""

    @staticmethod
    def _url_versionada(scope) -> bool:
        """Solo `?v=<hash hexadecimal>` exacto recibe caché inmutable."""
        for parte in scope.get("query_string", b"").split(b"&"):
            clave, separador, valor = parte.partition(b"=")
            if (
                separador
                and clave == b"v"
                and len(valor) == 10
                and all(c in b"0123456789abcdef" for c in valor)
            ):
                return True
        return False

    def file_response(self, full_path, stat_result, scope, status_code=200):
        respuesta = super().file_response(full_path, stat_result, scope, status_code)
        if os.path.basename(str(full_path)) == "sw.js":
            respuesta.headers["Cache-Control"] = "no-cache"
        elif self._url_versionada(scope):
            respuesta.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            respuesta.headers["Cache-Control"] = "public, max-age=86400"
        return respuesta


app = FastAPI(title="VIE — Vigilancia de Ingresos y Egresos", lifespan=lifespan)
# Espera al esquema antes de las rutas que usan la base, pero después de los
# middleware externos para que el 503 conserve cabeceras de seguridad y X-Request-Id.
app.add_middleware(EsperarEsquemaMiddleware)
# Comprime HTML, CSS, JS y JSON; los binarios y las imágenes ya comprimidas se excluyen.
# Se registra antes de los @app.middleware para quedar como capa externa: comprime la
# respuesta final, incluidos los estáticos, y conserva las cabeceras de seguridad y
# X-Request-Id que añaden los middleware internos.
app.add_middleware(GZipMiddleware, minimum_size=500, compresslevel=6)
app.add_middleware(limitador.LimiteSolicitudMiddleware)
app.mount("/static", EstaticosConCache(directory="app/static"), name="static")
app.include_router(web.router)
app.include_router(api.router)
app.include_router(suscripciones_api.router)
app.include_router(suscripciones_api.api_router)


_PATRON_DESTINO_LOCAL = re.compile(r"^/(?!/)[A-Za-z0-9/._~!$&'()*+,;=:@?%#\[\]-]*$")


@app.middleware("http")
async def idioma_activo(request: Request, call_next):
    """Fija el idioma del request desde la cookie `vie_idioma` para todo el proceso."""
    anterior = i18n.idioma_contexto_bruto()
    token = i18n.establecer_idioma_contexto(i18n.idioma_de_scope(request.scope))
    try:
        return await call_next(request)
    finally:
        i18n.restaurar_idioma_contexto(token, anterior)


@app.get("/i18n/{idioma}.js")
def catalogo_idioma_js(idioma: str):
    """Catálogo del idioma activo para el JavaScript del propio origen (compatible con CSP)."""
    normalizado = i18n.normalizar_idioma(idioma)
    return Response(
        content=i18n.catalogo_js(normalizado),
        media_type="application/javascript; charset=utf-8",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.post("/idioma")
def cambiar_idioma(request: Request, idioma: str = Form(...), siguiente: str = Form("/")):
    """Guarda la preferencia de idioma y vuelve a la ruta actual."""
    # Valores constantes para que la cookie no dependa de texto del formulario.
    elegido = i18n.normalizar_idioma(idioma)
    try:
        with SessionLocal() as db:
            # Sin Origin/Referer se conserva el selector previo (TestClient y
            # navegadores antiguos); las cabeceras presentes y Sec-Fetch-Site se validan.
            exigir_origen(request, db, clave_error="error.origen_no_permitido")
            usuario = current_user_or_none(request, db)
            if usuario is not None and usuario.idioma != elegido:
                usuario.idioma = elegido
                try:
                    db.commit()
                except SQLAlchemyError:
                    _vie_log.exception("idioma_cuenta_guardar_falló")
                    try:
                        db.rollback()
                    except Exception:
                        _vie_log.exception("idioma_cuenta_rollback_falló")
    except SQLAlchemyError:
        _vie_log.exception("idioma_cuenta_leer_falló")
    ruta = siguiente.replace("\\", "")
    partes = urlparse(ruta)
    ruta_decodificada = unquote(partes.path)
    segmentos = [segmento for segmento in ruta_decodificada.split("/")[1:] if segmento]
    ruta_normalizada = posixpath.normpath(ruta_decodificada)
    if (
        not partes.netloc
        and not partes.scheme
        and ruta == siguiente
        and _PATRON_DESTINO_LOCAL.fullmatch(ruta)
        and partes.path.startswith("/")
        and not partes.path.startswith("//")
        and not re.search(r"%2f|%5c|%2e%2e", partes.path, re.IGNORECASE)
        and "\\" not in ruta_decodificada
        and "//" not in ruta_decodificada
        and not any(ord(c) < 32 or ord(c) == 127 for c in ruta_decodificada)
        and all(segmento not in ("", ".", "..") for segmento in segmentos)
        and ruta_normalizada in (ruta_decodificada, ruta_decodificada.rstrip("/"))
    ):
        destino = ruta
    else:
        destino = "/"
    respuesta = RedirectResponse(destino, status_code=303)
    respuesta.set_cookie(
        i18n.COOKIE_IDIOMA,
        elegido,
        max_age=i18n.MAX_EDAD_COOKIE_IDIOMA,
        path="/",
        samesite="lax",
        secure=os.environ.get("VIE_COOKIE_SECURE") == "1",
    )
    return respuesta


@app.middleware("http")
async def limite_global(request: Request, call_next):
    """Límite global de solicitudes por IP; /health y /static no consumen."""
    if (
        not limitador.HABILITADO
        or limitador.LIMITE_GLOBAL_MAX <= 0
        or limitador.ruta_sin_limite(request.url.path)
    ):
        return await call_next(request)
    if limitador.usa_redis():
        espera = await asyncio.to_thread(limitador.consumir_global, request)
    else:
        espera = limitador.consumir_global(request)
    if espera is not None:
        return JSONResponse(
            {"detail": i18n.tr(request, "error.demasiadas_peticiones")},
            status_code=429,
            headers={"Retry-After": str(espera)},
        )
    return await call_next(request)


def _registrar_visita_web_segura(ip: str, pais: str, ciudad: str) -> None:
    """Respaldo final: una visita nunca propaga una excepción a la respuesta."""
    try:
        estadisticas_web.registrar_visita(ip, pais, ciudad)
    except Exception as exc:
        _vie_log.warning("visita_web_registro_error tipo=%s", type(exc).__name__)


@app.middleware("http")
async def registrar_visitas_web(request: Request, call_next):
    """Cuenta páginas públicas anónimas en segundo plano, sin bloquear.

    Solo encola visitas con 200 HTML de la lista blanca; nunca guarda IP ni
    ruta y cualquier fallo se queda en el búfer de estadísticas. Conserva las
    tareas de fondo que la ruta ya hubiera programado.
    """
    respuesta = await call_next(request)
    try:
        if not estadisticas_web.debe_contar(request, respuesta):
            return respuesta
        ip, pais, ciudad = estadisticas_web.datos_de_visita(request)
        anterior = respuesta.background
        tareas = BackgroundTasks()
        if isinstance(anterior, BackgroundTasks):
            # Copia la lista para no mutar un BackgroundTasks compartido.
            tareas.tasks = list(anterior.tasks)
        elif anterior is not None:
            tareas.tasks.append(anterior)
        tareas.add_task(_registrar_visita_web_segura, ip, pais, ciudad)
        respuesta.background = tareas
    except Exception as exc:
        _vie_log.warning(
            "visita_web_middleware_error tipo=%s", type(exc).__name__
        )
    return respuesta


@app.middleware("http")
async def request_id(request: Request, call_next):
    """Propaga X-Request-Id para correlacionar logs y respuestas."""
    rid = request.headers.get("X-Request-Id") or uuid.uuid4().hex[:12]
    respuesta = await call_next(request)
    respuesta.headers["X-Request-Id"] = rid
    return respuesta


@app.get("/health")
def health() -> JSONResponse:
    """Salud pública para Railway/uptime: app + base de datos + commit en vivo."""
    version = os.environ.get("RAILWAY_GIT_COMMIT_SHA", "")[:10]
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return JSONResponse({"ok": True, "db": "up", "version": version})
    except Exception:
        _vie_log.warning("health_db_down")
        return JSONResponse({"ok": False, "db": "down", "version": version}, status_code=503)


_CSP_BASE = (
    "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
    "style-src 'self'; script-src 'self'; connect-src 'self'; "
    "font-src 'self'; object-src 'none'; base-uri 'self'; "
    "form-action 'self' https://mercadopago.com.co https://*.mercadopago.com.co "
    "https://mercadopago.com https://*.mercadopago.com; "
    "frame-ancestors 'none'"
)
# Páginas públicas con medición (GTM-M8SMKDRH): el script propio recibe un nonce
# por respuesta y strict-dynamic deja que GTM cargue sus etiquetas. La red de
# Google Ads y Analytics se permite en img/connect/frame para no romper las
# etiquetas configuradas en el contenedor. Nada de unsafe-inline ni unsafe-eval.
_ORIGENES_PUBLICIDAD = (
    "https://www.googletagmanager.com https://*.googletagmanager.com "
    "https://*.google-analytics.com https://*.analytics.google.com "
    "https://www.googleadservices.com https://googleads.g.doubleclick.net "
    "https://pagead2.googlesyndication.com https://ad.doubleclick.net "
    "https://*.g.doubleclick.net https://www.google.com https://*.google.com "
    "https://www.google.com.co https://*.google.com.co"
)


def _csp_base_efectiva() -> str:
    cdn = almacenamiento.origen_cdn_logos()
    if not cdn:
        return _CSP_BASE
    return _CSP_BASE.replace(
        "img-src 'self' data: blob:;",
        f"img-src 'self' data: blob: {cdn};",
        1,
    )


def _csp_medicion(nonce: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", nonce):
        return _csp_base_efectiva()
    cdn = almacenamiento.origen_cdn_logos()
    extra_cdn = f" {cdn}" if cdn else ""
    return (
        "default-src 'self'; "
        "img-src 'self' data: blob:" + extra_cdn + " " + _ORIGENES_PUBLICIDAD + "; "
        "media-src 'self' blob:; style-src 'self'; "
        "script-src 'nonce-" + nonce + "' 'strict-dynamic'; "
        "connect-src 'self' " + _ORIGENES_PUBLICIDAD + "; "
        "font-src 'self'; object-src 'none'; base-uri 'self'; "
        "form-action 'self' https://mercadopago.com.co https://*.mercadopago.com.co "
        "https://mercadopago.com https://*.mercadopago.com; "
        "frame-src https://www.googletagmanager.com; frame-ancestors 'none'"
    )


@app.middleware("http")
async def cabeceras_seguridad(request: Request, call_next):
    """Cabeceras básicas de seguridad en todas las respuestas. Las páginas HTML
    nunca se guardan en caché: un HTML viejo del navegador mostraba conteos y
    botones de un estado pasado (el 'con 2' fantasma tras un exito)."""
    respuesta = await call_next(request)
    nonce = getattr(request.state, "csp_nonce", "")
    h = respuesta.headers
    if respuesta.headers.get("content-type", "").startswith("text/html"):
        h["Cache-Control"] = "no-store"
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Referrer-Policy", "same-origin")
    h.setdefault("Permissions-Policy", "camera=(self), geolocation=(), payment=()")
    h.setdefault(
        "Content-Security-Policy",
        _csp_medicion(nonce)
        if nonce and getattr(request.state, "medicion", False)
        else _csp_base_efectiva(),
    )
    if os.environ.get("VIE_COOKIE_SECURE") == "1":
        h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return respuesta


@app.exception_handler(ContactoInvalido)
async def contacto_invalido_handler(request: Request, exc: ContactoInvalido):
    idioma = i18n.idioma_contexto()
    parametros = getattr(exc, "parametros", None) or {}
    detalle = i18n.traducir(idioma, exc.clave, **parametros)
    return JSONResponse({"detail": detalle}, status_code=400)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Traduce el detalle (clave o texto del catálogo) y conserva cabeceras."""
    detalle = i18n.traducir_detalle(i18n.idioma_de_request(request), exc.detail)
    return JSONResponse(
        {"detail": detalle},
        status_code=exc.status_code,
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(web.LoginRequired)
def login_required_handler(request: Request, exc: web.LoginRequired):
    return RedirectResponse("/login", status_code=303)


@app.exception_handler(SinConjuntoActivo)
def sin_conjunto_activo_handler(request: Request, exc: SinConjuntoActivo):
    return RedirectResponse("/org/sin-conjuntos", status_code=303)


@app.exception_handler(SuscripcionVencida)
def suscripcion_vencida_handler(request: Request, exc: SuscripcionVencida):
    """Suscripción vencida: administración va a pagar; el resto ve el aviso.

    El superadmin queda exento en `_suscripcion_bloqueada`; este `else` cubre
    a los demás roles operativos del conjunto.
    """
    if es_admin_conjunto(exc.user):
        return RedirectResponse("/suscripcion", status_code=303)
    if exc.user.role == ROLE_SUPERADMIN:
        return RedirectResponse("/plataforma", status_code=303)
    return web.templates.TemplateResponse(
        request,
        "suscripcion_vencida.html",
        {"user": exc.user, "tabs": [], "ocultar_asistente": True},
        status_code=402,
    )


@app.exception_handler(web.PageForbidden)
def forbidden_handler(request: Request, exc: web.PageForbidden):
    idioma = i18n.idioma_de_request(request)
    t = lambda clave, **parametros: i18n.traducir(idioma, clave, **parametros)
    return HTMLResponse(
        content=(
            f"<!doctype html><html lang='{i18n.LANG_HTML.get(idioma, idioma)}'><meta charset='utf-8'>"
            f"<title>VIE — {html.escape(t('error.no_autorizado'))}</title>"
            "<link rel='stylesheet' href='/static/style.css'>"
            f"<body><main class='card center'><h1>{html.escape(t('error.no_autorizado'))}</h1>"
            f"<p>{html.escape(exc.user.nombre_completo)}, "
            f"{html.escape(t('error.sin_acceso_seccion'))}</p>"
            f"<p><a href='/'>{html.escape(t('comun.volver'))}</a></p></main></body>"
        ),
        status_code=403,
    )


@app.exception_handler(Exception)
async def error_interno(request: Request, exc: Exception):
    """Última red: un error no manejado queda en el log con traceback y contexto,
    y el cliente recibe JSON (nunca HTML) para que el JS no rompa parseando."""
    rid = request.headers.get("X-Request-Id", "?")
    _vie_log.error(
        "error_interno rid=%s metodo=%s ruta=%s traza=%s",
        rid,
        request.method,
        request.url.path,
        traceback.format_exc(limit=8),
    )
    return JSONResponse(
        {"detail": i18n.tr(request, "error.interno_del_servidor")},
        status_code=500,
    )
