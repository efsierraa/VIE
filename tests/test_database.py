import pytest

from app.database import TIEMPO_CONEXION_SEGUNDOS, argumentos_conexion, resolver_database_url


def test_sin_senales_de_produccion_usa_sqlite():
    assert resolver_database_url({}) == "sqlite:///./vie.db"
    assert resolver_database_url({"VIE_ENV": "development"}) == "sqlite:///./vie.db"


@pytest.mark.parametrize("senal", [{"RENDER": "true"}, {"VIE_ENV": "production"}])
def test_produccion_sin_url_falla(senal):
    with pytest.raises(RuntimeError, match="VIE_DATABASE_URL"):
        resolver_database_url(senal)


@pytest.mark.parametrize("senal", [{"RENDER": "true"}, {"VIE_ENV": "production"}])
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
