"""Etiquetas del eje de la serie diaria en /admin/asistente (#332)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.routers.web import _datos_grafica_serie

EPS = 0.02
ANCHO = 720.0
ANCHO_ETIQUETA = 7.5 * 5 * 0.55
SEPARACION_MIN = ANCHO_ETIQUETA + 6.0
MARGEN = max(8.0, ANCHO_ETIQUETA / 2 + 4.0)


def _serie(n: int) -> list[dict]:
    inicio = date(2024, 1, 1)
    return [
        {
            "fecha": (inicio + timedelta(days=indice)).isoformat(),
            "costo_usd": f"{indice % 7}.000000",
            "solicitudes": indice % 5,
            "tokens_total": indice * 10,
        }
        for indice in range(n)
    ]


@pytest.mark.parametrize("n", [0, 1, 7, 24, 30, 32, 38, 62, 90, 365, 366])
def test_datos_grafica_serie_selecciona_etiquetas_sin_solape(n):
    serie = _serie(n)
    datos = _datos_grafica_serie(serie)
    etiquetas = datos["etiquetas"]
    assert len(datos["barras"]) == n
    if n == 0:
        assert etiquetas == []
        return
    assert etiquetas[0]["texto"] == serie[0]["fecha"][5:]
    assert etiquetas[-1]["texto"] == serie[-1]["fecha"][5:]
    util = ANCHO - MARGEN * 2
    espacio = util / n
    xs = [etiqueta["x"] for etiqueta in etiquetas]
    indices = [round((x - MARGEN - espacio / 2) / espacio) for x in xs]
    assert indices == sorted(set(indices))
    assert indices[0] == 0 and indices[-1] == n - 1
    for izquierdo, derecho in zip(xs, xs[1:]):
        assert derecho - izquierdo >= SEPARACION_MIN - EPS
    for x in xs:
        assert x - ANCHO_ETIQUETA / 2 >= -EPS
        assert x + ANCHO_ETIQUETA / 2 <= ANCHO + EPS
    assert MARGEN - EPS <= xs[0] <= ANCHO - MARGEN + EPS
    assert MARGEN - EPS <= xs[-1] <= ANCHO - MARGEN + EPS
