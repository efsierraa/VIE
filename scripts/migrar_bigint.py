"""Inspección de secuencias INT4 y migración opt-in a BIGINT en PostgreSQL (#467).

Por defecto corre en modo **dry-run** (solo lectura): inspecciona el consumo de
las secuencias `INT4` y muestra el plan SQL exacto incluyendo todas las columnas
FK que referencian cada PK.

Para ejecutar DDL real en una ventana de mantenimiento aprobada por un
mantenedor humano, exige ambos flags explícitos:
`--aplicar --confirmar-ventana-mantenimiento`.

Ver guía completa en `docs/runbook-bigint.md`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import (
    LOCK_DDL_ESQUEMA,
    SessionLocal,
    advisory_lock_pg,
    sin_statement_timeout,
)
from app.monitoreo_escala import (
    TABLAS_SECUENCIA_INT4,
    dependencias_fk_tabla,
    estado_secuencias_int4,
)

_IDENT_RE = re.compile(r"^[a-z_][a-z0-9_]*$")
_TABLAS_PERMITIDAS = {t for t, _ in TABLAS_SECUENCIA_INT4}


def _ident_seguro(valor: str) -> str:
    if not _IDENT_RE.fullmatch(valor):
        raise ValueError(f"Identificador SQL inválido: {valor!r}")
    return f'"{valor}"'


def construir_plan_bigint(
    db: Session,
    *,
    tablas: list[str] | None = None,
) -> list[dict]:
    """Construye el plan ordenado de sentencias SQL para migrar PK, secuencia y FKs."""
    informe = estado_secuencias_int4(db)
    if not informe["soportado"]:
        return []
    objetivos = set(tablas) if tablas else set(_TABLAS_PERMITIDAS)
    desconocidas = objetivos - _TABLAS_PERMITIDAS
    if desconocidas:
        raise ValueError(
            f"Tablas fuera de la lista permitida: {', '.join(sorted(desconocidas))}"
        )

    plan: list[dict] = []
    columnas_vistas: set[tuple[str, str]] = set()
    for item in informe["secuencias"]:
        tabla = item["tabla"]
        if tabla not in objetivos:
            continue
        if item["estado"] == "migrada":
            plan.append(
                {
                    "tabla": tabla,
                    "columna": item["columna"],
                    "estado": "migrada",
                    "sentencias": [],
                    "fks": [],
                }
            )
            continue
        fks = dependencias_fk_tabla(db, tabla, item["columna"])
        sentencias: list[str] = []
        seq = item["secuencia"]
        if seq and _IDENT_RE.fullmatch(seq):
            sentencias.append(f"ALTER SEQUENCE {_ident_seguro(seq)} AS bigint")
        par_pk = (tabla, item["columna"])
        if par_pk not in columnas_vistas:
            columnas_vistas.add(par_pk)
            sentencias.append(
                f"ALTER TABLE {_ident_seguro(tabla)} "
                f"ALTER COLUMN {_ident_seguro(item['columna'])} TYPE bigint"
            )
        for fk in fks:
            if fk["tipo"].lower() in ("bigint", "int8"):
                continue
            par_fk = (fk["tabla"], fk["columna"])
            if par_fk in columnas_vistas:
                continue
            columnas_vistas.add(par_fk)
            sentencias.append(
                f"ALTER TABLE {_ident_seguro(fk['tabla'])} "
                f"ALTER COLUMN {_ident_seguro(fk['columna'])} TYPE bigint"
            )
        plan.append(
            {
                "tabla": tabla,
                "columna": item["columna"],
                "estado": item["estado"],
                "porcentaje_int4": item["porcentaje_int4"],
                "ultimo_valor": item["ultimo_valor"],
                "fks": fks,
                "sentencias": sentencias,
            }
        )
    return plan


class MigracionBigintError(RuntimeError):
    """Fallo controlado al aplicar DDL de BIGINT; conserva sentencias ya confirmadas."""

    def __init__(self, tabla: str, ejecutadas: list[str], causa: Exception):
        super().__init__(f"Error migrando tabla {tabla}: {type(causa).__name__}: {causa}")
        self.tabla = tabla
        self.ejecutadas = list(ejecutadas)
        self.causa = causa


def aplicar_plan_bigint(
    db: Session,
    plan: list[dict],
    *,
    lock_timeout_ms: int = 5000,
) -> list[str]:
    """Aplica las sentencias SQL del plan dentro de un advisory lock con lock_timeout.

    Desactiva `statement_timeout` en la conexión mientras corre el DDL (igual que
    el mantenimiento en `app/main.py`) para que un `ALTER TABLE` legítimo no se
    corte por el límite web de 30 s, manteniendo `SET LOCAL lock_timeout` por
    bloque para fallar rápido ante contención.
    """
    if lock_timeout_ms < 100 or lock_timeout_ms > 60000:
        raise ValueError("lock_timeout_ms debe estar entre 100 y 60000")
    ejecutadas: list[str] = []
    # Cierra cualquier transacción de lectura previa (estado/plan) para que cada
    # bloque arranque en una transacción limpia con SET LOCAL lock_timeout.
    db.rollback()
    bind = db.get_bind()
    with advisory_lock_pg(LOCK_DDL_ESQUEMA, motor=bind) as obtenido:
        if not obtenido:
            raise RuntimeError(
                "No se pudo obtener LOCK_DDL_ESQUEMA; hay otra operación DDL en curso."
            )
        conn = db.connection()
        with sin_statement_timeout(conn):
            for bloque in plan:
                sentencias = bloque.get("sentencias") or []
                if not sentencias:
                    continue
                tabla = str(bloque.get("tabla") or "desconocida")
                aplicadas_bloque: list[str] = []
                try:
                    # `SessionLocal` corre con autocommit=False; cada bloque abre
                    # su propia transacción y aplica SET LOCAL lock_timeout.
                    db.execute(text(f"SET LOCAL lock_timeout = '{int(lock_timeout_ms)}ms'"))
                    for sql in sentencias:
                        db.execute(text(sql))
                        aplicadas_bloque.append(sql)
                    db.commit()
                    ejecutadas.extend(aplicadas_bloque)
                except Exception as exc:
                    db.rollback()
                    raise MigracionBigintError(tabla, ejecutadas, exc) from exc
    return ejecutadas


def _parsear_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Inspección de secuencias INT4 y migración opt-in a BIGINT en PostgreSQL.",
    )
    parser.add_argument(
        "--tabla",
        action="append",
        dest="tablas",
        help="Limita el plan a una o más tablas (repetible).",
    )
    parser.add_argument(
        "--solo-estado",
        action="store_true",
        help="Imprime solo el informe JSON de secuencias INT4 y sale.",
    )
    parser.add_argument(
        "--aplicar",
        action="store_true",
        help="Ejecuta el DDL real (requiere además --confirmar-ventana-mantenimiento).",
    )
    parser.add_argument(
        "--confirmar-ventana-mantenimiento",
        action="store_true",
        help="Confirma aprobación humana previa y respaldo vigente antes de alterar columnas.",
    )
    parser.add_argument(
        "--lock-timeout-ms",
        type=int,
        default=5000,
        help="Tiempo máximo de espera de lock por sentencia DDL en ms (por defecto 5000).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parsear_args(argv)
    if args.aplicar and not args.confirmar_ventana_mantenimiento:
        print(
            "Error: --aplicar requiere --confirmar-ventana-mantenimiento "
            "(ver docs/runbook-bigint.md).",
            file=sys.stderr,
        )
        return 2

    with SessionLocal() as db:
        informe = estado_secuencias_int4(db)
        if args.solo_estado:
            print(json.dumps(informe, indent=2, ensure_ascii=False))
            return 0
        if not informe["soportado"]:
            print(
                f"Dialecto '{informe['dialecto']}' no requiere migración de secuencias INT4.",
                file=sys.stderr,
            )
            return 0
        try:
            plan = construir_plan_bigint(db, tablas=args.tablas)
        except ValueError as exc:
            print(
                json.dumps(
                    {"modo": "error", "error": str(exc)},
                    indent=2,
                    ensure_ascii=False,
                ),
                file=sys.stderr,
            )
            return 2
        if not args.aplicar:
            print(
                json.dumps(
                    {
                        "modo": "dry-run",
                        "lock_timeout_ms": args.lock_timeout_ms,
                        "plan": plan,
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            )
            return 0
        try:
            ejecutadas = aplicar_plan_bigint(
                db, plan, lock_timeout_ms=args.lock_timeout_ms
            )
        except MigracionBigintError as exc:
            print(
                json.dumps(
                    {
                        "modo": "error",
                        "tabla_fallida": exc.tabla,
                        "error": f"{type(exc.causa).__name__}: {exc.causa}",
                        "sentencias_ejecutadas": exc.ejecutadas,
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            )
            return 1
        except (RuntimeError, ValueError) as exc:
            print(
                json.dumps(
                    {
                        "modo": "error",
                        "error": f"{type(exc).__name__}: {exc}",
                        "sentencias_ejecutadas": [],
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            )
            return 1
        post = estado_secuencias_int4(db)
        print(
            json.dumps(
                {
                    "modo": "aplicado",
                    "sentencias_ejecutadas": ejecutadas,
                    "estado_final": post,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
