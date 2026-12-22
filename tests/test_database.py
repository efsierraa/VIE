import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.database import TIEMPO_CONEXION_SEGUNDOS, argumentos_conexion, resolver_database_url

RAIZ_REPO = Path(__file__).resolve().parents[1]
VARIABLES_BASE = ("VIE_TEST_DATABASE_URL", "VIE_TEST_DB_RESET", "VIE_DATABASE_URL")


def _ejecutar_conftest(variables, codigo):
    entorno = {k: v for k, v in os.environ.items() if k not in VARIABLES_BASE}
    entorno.update(variables)
    script = (
        "import os, runpy; "
        "runpy.run_path('tests/conftest.py', run_name='conftest_sonda'); "
        + codigo
    )
    return subprocess.run(
        [sys.executable, "-c", script],
        cwd=RAIZ_REPO,
        env=entorno,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_sin_senales_de_produccion_usa_sqlite():
    assert resolver_database_url({}) == "sqlite:///./vie.db"
    assert resolver_database_url({"VIE_ENV": "development"}) == "sqlite:///./vie.db"


@pytest.mark.parametrize(
    "senal", [{"RAILWAY_ENVIRONMENT_NAME": "production"}, {"VIE_ENV": "production"}]
)
def test_produccion_sin_url_falla(senal):
    with pytest.raises(RuntimeError, match="VIE_DATABASE_URL"):
        resolver_database_url(senal)


def test_entorno_railway_distinto_de_production_no_es_produccion():
    for senal in (
        {"RAILWAY_ENVIRONMENT_NAME": "staging"},
        {"RAILWAY_ENVIRONMENT_NAME": "preview"},
        {"RAILWAY_ENVIRONMENT_NAME": ""},
    ):
        assert resolver_database_url(senal) == "sqlite:///./vie.db"


@pytest.mark.parametrize(
    "senal", [{"RAILWAY_ENVIRONMENT_NAME": "production"}, {"VIE_ENV": "production"}]
)
def test_url_definida_gana_en_produccion(senal):
    url = "postgresql://usuario:clave@host/db"
    assert resolver_database_url({**senal, "VIE_DATABASE_URL": url}) == url


def test_argumentos_conexion():
    assert argumentos_conexion("sqlite:///./vie.db") == {"check_same_thread": False}
    assert argumentos_conexion("postgresql://usuario:clave@host/db") == {
        "connect_timeout": TIEMPO_CONEXION_SEGUNDOS
    }
    assert argumentos_conexion("postgres://usuario:clave@host/db") == {
        "connect_timeout": TIEMPO_CONEXION_SEGUNDOS
    }
    assert argumentos_conexion("mysql+pymysql://usuario:clave@host/db") == {}


def test_conftest_rechaza_base_de_pruebas_sin_test():
    resultado = _ejecutar_conftest(
        {
            "VIE_TEST_DATABASE_URL": "postgresql://vie:vie@localhost:5432/vie",
            "VIE_TEST_DB_RESET": "1",
        },
        "pass",
    )
    assert resultado.returncode != 0
    assert "debe apuntar a una base de pruebas" in resultado.stderr


def test_conftest_exige_confirmacion_para_borrar_esquema():
    resultado = _ejecutar_conftest(
        {"VIE_TEST_DATABASE_URL": "postgresql://vie:vie@localhost:5432/vie_test"},
        "pass",
    )
    assert resultado.returncode != 0
    assert "VIE_TEST_DB_RESET=1" in resultado.stderr


def test_conftest_no_toma_la_url_de_produccion():
    resultado = _ejecutar_conftest(
        {"VIE_DATABASE_URL": "postgresql://vie:vie@localhost:5432/vie_produccion"},
        "print(os.environ['VIE_DATABASE_URL'])",
    )
    assert resultado.returncode == 0, resultado.stderr
    assert resultado.stdout.strip() == "sqlite:///./test_vie.db"
