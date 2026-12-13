"""Unicidad de `Conjunto.code` sin distinguir mayúsculas (#116).

El login busca con `lower(code)`: la base debe impedir que existan a la vez
`Norte` y `norte`, y un código legado en mayúsculas debe seguir encontrándose.
"""

from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError

from app import main as main_mod
from app.database import SessionLocal
from app.main import _unificar_codigos_conjunto
from app.models import Conjunto, Organization
from app.tenancy import conjunto_por_codigo


def _crear_conjunto(codigo: str) -> tuple[int, int]:
    """Conjunto aislado para un test; devuelve (conjunto_id, organization_id)."""
    sufijo = uuid4().hex[:6]
    with SessionLocal() as db:
        org = Organization(name=f"Org código {sufijo}")
        db.add(org)
        db.flush()
        conjunto = Conjunto(name=f"Conjunto código {sufijo}", code=codigo, organization_id=org.id)
        db.add(conjunto)
        db.commit()
        return conjunto.id, org.id


def _borrar_organizacion(org_id: int) -> None:
    with SessionLocal() as db:
        db.query(Conjunto).filter(Conjunto.organization_id == org_id).delete(synchronize_session=False)
        db.query(Organization).filter(Organization.id == org_id).delete(synchronize_session=False)
        db.commit()


def test_no_se_crea_el_mismo_codigo_con_otra_caja():
    """Si existe `norte`, un `NORTE` choca en la base aunque no use `validar_codigo`."""
    sufijo = uuid4().hex[:6]
    codigo = f"norte{sufijo}"
    _, org_id = _crear_conjunto(codigo)
    try:
        with SessionLocal() as db:
            db.add(
                Conjunto(
                    name=f"Conjunto gemelo {sufijo}",
                    code=codigo.upper(),
                    organization_id=org_id,
                )
            )
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()
    finally:
        _borrar_organizacion(org_id)


def test_conjunto_por_codigo_encuentra_un_legado_en_mayusculas():
    """Un código guardado en mayúsculas por una migración vieja sigue entrando."""
    sufijo = uuid4().hex[:6]
    legado = f"Legado{sufijo}"
    conjunto_id, org_id = _crear_conjunto(legado)
    try:
        with SessionLocal() as db:
            encontrado = conjunto_por_codigo(db, legado.lower())
            assert encontrado is not None
            assert encontrado.id == conjunto_id
            assert conjunto_por_codigo(db, legado.upper()).id == conjunto_id
    finally:
        _borrar_organizacion(org_id)


def test_migracion_falla_con_codigos_repetidos_sin_crear_el_indice(tmp_path, monkeypatch):
    """Con `Norte` y `norte` el arranque falla antes de tocar el esquema y los nombra."""
    engine_viejo = create_engine(f"sqlite:///{tmp_path / 'codigos.db'}")
    with engine_viejo.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE conjuntos (id INTEGER PRIMARY KEY, code VARCHAR(40) NOT NULL)"
        )
        conn.exec_driver_sql("INSERT INTO conjuntos (code) VALUES ('Norte'), ('norte'), ('sur')")
    monkeypatch.setattr(main_mod, "engine", engine_viejo)
    try:
        with pytest.raises(RuntimeError) as error:
            _unificar_codigos_conjunto()
        mensaje = str(error.value)
        assert "'Norte'" in mensaje
        assert "'norte'" in mensaje
        assert "'sur'" not in mensaje
        with engine_viejo.begin() as conn:
            assert (
                conn.exec_driver_sql(
                    "SELECT 1 FROM sqlite_master WHERE type = 'index' "
                    "AND name = 'uq_conjuntos_code_lower'"
                ).first()
                is None
            )

        # Corregido el duplicado, la migración crea el índice y se puede repetir.
        with engine_viejo.begin() as conn:
            conn.exec_driver_sql("UPDATE conjuntos SET code = 'norte2' WHERE code = 'Norte'")
        _unificar_codigos_conjunto()
        _unificar_codigos_conjunto()
        with engine_viejo.begin() as conn:
            assert (
                conn.exec_driver_sql(
                    "SELECT 1 FROM sqlite_master WHERE type = 'index' "
                    "AND name = 'uq_conjuntos_code_lower'"
                ).first()
                is not None
            )
    finally:
        engine_viejo.dispose()


def test_si_el_indice_nuevo_falla_el_anterior_sigue_en_pie(tmp_path, monkeypatch):
    """El índice nuevo se crea antes de retirar el anterior: nunca hay un hueco sin unicidad."""
    engine_viejo = create_engine(f"sqlite:///{tmp_path / 'atomico.db'}")
    with engine_viejo.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE conjuntos (id INTEGER PRIMARY KEY, code VARCHAR(40) NOT NULL)"
        )
        conn.exec_driver_sql("CREATE UNIQUE INDEX ix_conjuntos_code ON conjuntos (code)")
        conn.exec_driver_sql("INSERT INTO conjuntos (code) VALUES ('Norte'), ('norte')")
    monkeypatch.setattr(main_mod, "engine", engine_viejo)
    comprobar_duplicados = main_mod._codigos_conjunto_repetidos
    llamadas = {"cuenta": 0}

    def duplicados_tras_el_choque(conn):
        llamadas["cuenta"] += 1
        if llamadas["cuenta"] == 1:
            return []  # simula el duplicado que entra después del chequeo
        return comprobar_duplicados(conn)

    monkeypatch.setattr(main_mod, "_codigos_conjunto_repetidos", duplicados_tras_el_choque)
    try:
        with pytest.raises(RuntimeError) as error:
            _unificar_codigos_conjunto()
        assert "'Norte'" in str(error.value)
        assert "'norte'" in str(error.value)
        with engine_viejo.begin() as conn:
            assert (
                conn.exec_driver_sql(
                    "SELECT 1 FROM sqlite_master WHERE type = 'index' "
                    "AND name = 'ix_conjuntos_code'"
                ).first()
                is not None
            )
            assert (
                conn.exec_driver_sql(
                    "SELECT 1 FROM sqlite_master WHERE type = 'index' "
                    "AND name = 'uq_conjuntos_code_lower'"
                ).first()
                is None
            )
    finally:
        engine_viejo.dispose()


def test_migracion_retira_el_indice_case_sensitive_anterior(tmp_path, monkeypatch):
    """Una base vieja con UNIQUE(code) directo queda solo con el índice de lower(code)."""
    engine_viejo = create_engine(f"sqlite:///{tmp_path / 'viejo.db'}")
    with engine_viejo.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE conjuntos (id INTEGER PRIMARY KEY, code VARCHAR(40) NOT NULL)"
        )
        conn.exec_driver_sql("CREATE UNIQUE INDEX ix_conjuntos_code ON conjuntos (code)")
        conn.exec_driver_sql("INSERT INTO conjuntos (code) VALUES ('Norte')")
    monkeypatch.setattr(main_mod, "engine", engine_viejo)
    try:
        _unificar_codigos_conjunto()
        with engine_viejo.begin() as conn:
            assert (
                conn.exec_driver_sql(
                    "SELECT 1 FROM sqlite_master WHERE type = 'index' "
                    "AND name = 'ix_conjuntos_code'"
                ).first()
                is None
            )
            assert (
                conn.exec_driver_sql(
                    "SELECT 1 FROM sqlite_master WHERE type = 'index' "
                    "AND name = 'uq_conjuntos_code_lower'"
                ).first()
                is not None
            )
            with pytest.raises(IntegrityError):
                conn.exec_driver_sql("INSERT INTO conjuntos (code) VALUES ('norte')")
    finally:
        engine_viejo.dispose()
