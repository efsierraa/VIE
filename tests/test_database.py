import pytest

from app.database import resolver_database_url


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
