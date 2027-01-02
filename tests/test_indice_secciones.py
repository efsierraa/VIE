"""Índice de secciones en páginas con varias listas (#490)."""
import re

import pytest
from conftest import login

NAV_RE = re.compile(
    r'<nav class="seccion-anclas" aria-label="Secciones de esta página">(.*?)</nav>',
    re.S,
)


def _enlaces_del_indice(html: str) -> list[str]:
    nav = NAV_RE.search(html)
    if not nav:
        return []
    return re.findall(r'href="#([^"]+)"', nav.group(1))


@pytest.mark.parametrize(
    ("consulta", "esperados"),
    [
        (
            "tipo=ambos",
            [
                "historial-ingresos-titulo",
                "historial-paquetes-titulo",
                "historial-ediciones-titulo",
            ],
        ),
        (
            "tipo=ingresos",
            ["historial-ingresos-titulo", "historial-ediciones-titulo"],
        ),
        (
            "tipo=paquetes",
            ["historial-paquetes-titulo", "historial-ediciones-titulo"],
        ),
        (
            "tipo=piscina",
            ["historial-piscina-titulo", "historial-ediciones-titulo"],
        ),
        (
            "tipo=ingresos,paquetes,piscina",
            [
                "historial-ingresos-titulo",
                "historial-paquetes-titulo",
                "historial-piscina-titulo",
                "historial-ediciones-titulo",
            ],
        ),
        (
            "tipo=piscina,ingresos",
            [
                "historial-ingresos-titulo",
                "historial-piscina-titulo",
                "historial-ediciones-titulo",
            ],
        ),
        (
            "tipo=ambos&estado=pendiente",
            ["historial-ingresos-titulo", "historial-ediciones-titulo"],
        ),
        (
            "tipo=ambos&estado=entregado",
            ["historial-paquetes-titulo", "historial-ediciones-titulo"],
        ),
        ("tipo=ingresos&estado=entregado", []),
    ],
)
def test_historial_indice_refleja_secciones_visibles(client, consulta, esperados):
    login(client, "admin1")
    pagina = client.get(f"/admin/historial?{consulta}")
    assert pagina.status_code == 200
    enlaces = _enlaces_del_indice(pagina.text)
    assert enlaces == esperados
    for destino in enlaces:
        assert f'id="{destino}"' in pagina.text
    if not esperados:
        assert 'class="indice-secciones"' not in pagina.text


def test_guarda_paquetes_indice_tras_escaner_y_con_destinos(client):
    login(client, "guarda1")
    pagina = client.get("/guarda/paquetes")
    assert pagina.status_code == 200
    enlaces = _enlaces_del_indice(pagina.text)
    assert enlaces == ["pendientes", "disputas-abiertas", "entregados-hoy"]
    for destino in enlaces:
        assert f'id="{destino}"' in pagina.text
    assert (
        pagina.text.index('id="escaner-guia"')
        < pagina.text.index('class="indice-secciones"')
        < pagina.text.index('id="pendientes"')
    )
