"""Monitoreo de capacidad de secuencias INT4 en PostgreSQL (#467).

Aunque las tareas de retención purgan filas antiguas en `visits`, `packages`,
`notification_logs`, `pool_access`, `edit_logs` y `asistente_uso_evento`, las
secuencias `SERIAL`/`INTEGER` nunca retroceden. Este módulo inspecciona en
solo lectura el consumo frente a `2,147,483,647` y emite alertas desde el 25 %
(advertencia) y el 50 % (crítico) para planificar la migración a `BIGINT` sin
sorpresas (`scripts/migrar_bigint.py` y `docs/runbook-bigint.md`).
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

_log = logging.getLogger("vie")

INT4_MAX = 2_147_483_647
UMBRAL_ADVERTENCIA_PCT = 25.0
UMBRAL_CRITICO_PCT = 50.0

# Tablas operativas y de auditoría de mayor volumen con PK entera.
TABLAS_SECUENCIA_INT4: tuple[tuple[str, str], ...] = (
    ("visits", "id"),
    ("packages", "id"),
    ("notification_logs", "id"),
    ("pool_access", "id"),
    ("edit_logs", "id"),
    ("asistente_uso_evento", "id"),
)


def clasificar_uso_secuencia(
    ultimo_valor: int | None,
    *,
    tipo_columna: str = "integer",
    umbral_advertencia: float = UMBRAL_ADVERTENCIA_PCT,
    umbral_critico: float = UMBRAL_CRITICO_PCT,
) -> tuple[float, str]:
    """Calcula porcentaje de INT4 consumido y estado operativo."""
    tipo = (tipo_columna or "").strip().lower()
    if tipo in ("bigint", "int8"):
        return 0.0, "migrada"
    if ultimo_valor is None:
        return 0.0, "sin_datos"
    if ultimo_valor <= 0:
        return 0.0, "ok"
    pct = round((float(ultimo_valor) / float(INT4_MAX)) * 100.0, 4)
    if pct >= umbral_critico:
        return pct, "critico"
    if pct >= umbral_advertencia:
        return pct, "advertencia"
    return pct, "ok"


def _estado_global(estados: list[str]) -> str:
    """Precedencia explícita: critico > advertencia > sin_datos > migrada > ok."""
    if not estados:
        return "ok"
    if "critico" in estados:
        return "critico"
    if "advertencia" in estados:
        return "advertencia"
    if "sin_datos" in estados:
        return "sin_datos"
    if all(e == "migrada" for e in estados):
        return "migrada"
    return "ok"


def _dialecto(db: Session) -> str:
    bind = db.get_bind()
    return bind.dialect.name if bind is not None else "desconocido"


def dependencias_fk_tabla(db: Session, tabla: str, columna: str = "id") -> list[dict[str, str]]:
    """Lista las columnas FK en PostgreSQL que apuntan a `tabla.columna`.

    Se usa en `scripts/migrar_bigint.py` para evitar alterar una PK a `BIGINT`
    dejando columnas FK en `INT4` (lo que haría fallar inserts al superar 2^31-1).
    """
    if _dialecto(db) != "postgresql":
        return []
    filas = db.execute(
        text(
            """
            SELECT
                kcu.table_name AS tabla_origen,
                kcu.column_name AS columna_origen,
                tc.constraint_name AS restriccion,
                col.data_type AS tipo_dato
            FROM information_schema.table_constraints AS tc
            JOIN information_schema.key_column_usage AS kcu
              ON tc.constraint_name = kcu.constraint_name
             AND tc.table_schema = kcu.table_schema
            JOIN information_schema.constraint_column_usage AS ccu
              ON ccu.constraint_name = tc.constraint_name
             AND ccu.table_schema = tc.table_schema
            JOIN information_schema.columns AS col
              ON col.table_schema = kcu.table_schema
             AND col.table_name = kcu.table_name
             AND col.column_name = kcu.column_name
            WHERE tc.constraint_type = 'FOREIGN KEY'
              AND tc.table_schema = current_schema()
              AND ccu.table_schema = current_schema()
              AND ccu.table_name = :tabla
              AND ccu.column_name = :columna
            ORDER BY kcu.table_name, kcu.column_name
            """
        ),
        {"tabla": tabla, "columna": columna},
    ).fetchall()
    return [
        {
            "tabla": str(f[0]),
            "columna": str(f[1]),
            "restriccion": str(f[2]),
            "tipo": str(f[3]),
        }
        for f in filas
    ]


def estado_secuencias_int4(
    db: Session,
    *,
    tablas: tuple[tuple[str, str], ...] = TABLAS_SECUENCIA_INT4,
    umbral_advertencia: float = UMBRAL_ADVERTENCIA_PCT,
    umbral_critico: float = UMBRAL_CRITICO_PCT,
) -> dict[str, Any]:
    """Inspecciona secuencias `INT4` en PostgreSQL sin tomar locks sobre tablas."""
    dialecto = _dialecto(db)
    if dialecto != "postgresql":
        return {
            "dialecto": dialecto,
            "soportado": False,
            "limite_int4": INT4_MAX,
            "umbral_advertencia_pct": umbral_advertencia,
            "umbral_critico_pct": umbral_critico,
            "estado": "no_aplica",
            "max_porcentaje": 0.0,
            "secuencias": [],
        }

    nombres_tablas = [t for t, _ in tablas]
    tipos_filas = db.execute(
        text(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = ANY(:tablas)
            """
        ),
        {"tablas": nombres_tablas},
    ).fetchall()
    tipos_por_col = {(str(f[0]), str(f[1])): str(f[2]) for f in tipos_filas}

    secuencias_filas = db.execute(
        text(
            """
            SELECT schemaname, sequencename, data_type, last_value, max_value
            FROM pg_sequences
            WHERE schemaname = current_schema()
            """
        )
    ).fetchall()
    info_sec: dict[str, dict[str, Any]] = {}
    for esquema, nombre_sec, tipo_sec, ultimo_val, max_val in secuencias_filas:
        entrada = {
            "esquema": str(esquema),
            "secuencia": str(nombre_sec),
            "tipo_secuencia": str(tipo_sec),
            "ultimo_valor": int(ultimo_val) if ultimo_val is not None else None,
            "max_valor": int(max_val) if max_val is not None else INT4_MAX,
        }
        info_sec[str(nombre_sec)] = entrada
        info_sec[f"{esquema}.{nombre_sec}"] = entrada

    resultados: list[dict[str, Any]] = []
    estados: list[str] = []
    max_pct = 0.0

    for tabla, columna in tablas:
        tipo_col = tipos_por_col.get((tabla, columna))
        if tipo_col is None:
            continue
        seq_ref = db.execute(
            text("SELECT pg_get_serial_sequence(:tabla, :columna)"),
            {"tabla": tabla, "columna": columna},
        ).scalar()
        seq_nombre = str(seq_ref).replace('"', "") if seq_ref else f"{tabla}_{columna}_seq"
        datos_seq = info_sec.get(seq_nombre) or info_sec.get(seq_nombre.split(".")[-1])
        ultimo_val = datos_seq["ultimo_valor"] if datos_seq else None
        pct, estado = clasificar_uso_secuencia(
            ultimo_val,
            tipo_columna=tipo_col,
            umbral_advertencia=umbral_advertencia,
            umbral_critico=umbral_critico,
        )
        estados.append(estado)
        if pct > max_pct:
            max_pct = pct
        restantes = (
            max(0, INT4_MAX - ultimo_val)
            if estado != "migrada" and ultimo_val is not None
            else None
        )
        resultados.append(
            {
                "tabla": tabla,
                "columna": columna,
                "tipo_columna": tipo_col,
                "secuencia": datos_seq["secuencia"] if datos_seq else seq_nombre,
                "tipo_secuencia": datos_seq["tipo_secuencia"] if datos_seq else tipo_col,
                "ultimo_valor": ultimo_val,
                "restantes_int4": restantes,
                "porcentaje_int4": pct,
                "estado": estado,
            }
        )

    return {
        "dialecto": dialecto,
        "soportado": True,
        "limite_int4": INT4_MAX,
        "umbral_advertencia_pct": umbral_advertencia,
        "umbral_critico_pct": umbral_critico,
        "estado": _estado_global(estados),
        "max_porcentaje": round(max_pct, 4),
        "secuencias": resultados,
    }


def registrar_alerta_secuencias(db: Session) -> dict[str, Any]:
    """Evalúa secuencias INT4 y registra logs estructurados si superan umbrales."""
    informe = estado_secuencias_int4(db)
    if not informe["soportado"]:
        return informe
    for item in informe["secuencias"]:
        if item["estado"] == "critico":
            _log.error(
                "secuencia_int4_critica tabla=%s secuencia=%s ultimo=%s pct=%.2f",
                item["tabla"],
                item["secuencia"],
                item["ultimo_valor"],
                item["porcentaje_int4"],
            )
        elif item["estado"] == "advertencia":
            _log.warning(
                "secuencia_int4_advertencia tabla=%s secuencia=%s ultimo=%s pct=%.2f",
                item["tabla"],
                item["secuencia"],
                item["ultimo_valor"],
                item["porcentaje_int4"],
            )
        elif item["estado"] == "sin_datos":
            _log.warning(
                "secuencia_int4_sin_datos tabla=%s secuencia=%s",
                item["tabla"],
                item["secuencia"],
            )
    if informe["estado"] in ("ok", "migrada"):
        _log.info(
            "secuencias_int4_ok estado=%s tablas=%s max_pct=%.4f",
            informe["estado"],
            len(informe["secuencias"]),
            informe["max_porcentaje"],
        )
    return informe
