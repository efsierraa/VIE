"""Página Acerca de: pública, con eslogan y enlace al repositorio."""
from conftest import login


def test_acerca_es_publica_y_completa(client):
    r = client.get("/acerca")
    assert r.status_code == 200
    assert "Hecho con amor en" in r.text
    assert "bandera-co.svg" in r.text  # el emoji de bandera no se ve en Windows: va como imagen
    assert "Colombia y México" in r.text  # la bandera del español mezcla ambos países
    assert "github.com/mapacho314/VIE" in r.text
    assert "pull requests" in r.text.lower()
    assert "software libre" in r.text
    assert "empresas de seguridad" in r.text
    assert "administración y el consejo" in r.text
    assert "Canadá (<code>CA</code>)" in r.text
    assert "identificación provincial" in r.text
    # sin sesión no hay menú flotante, pero el pie enlaza a Acerca de
    assert 'href="/acerca"' in r.text
    assert 'class="fab"' not in r.text


def test_acerca_muestra_bloque_asistente_solo_a_admin(client):
    texto = "La administración de cada conjunto puede guardar"
    assert texto not in client.get("/acerca").text
    login(client, "guarda1")
    assert texto not in client.get("/acerca").text
    client.cookies.clear()
    login(client, "admin1")
    assert texto in client.get("/acerca").text


def test_acerca_en_frances(client):
    client.cookies.set("vie_idioma", "fr")
    r = client.get("/acerca")
    assert r.status_code == 200
    assert '<html lang="fr-CA" dir="ltr">' in r.text
    assert "Fait avec amour en" in r.text
    assert "français du Canada" in r.text
    assert "Colombie et du Mexique" in r.text
    assert "ES, EN, PT et FR" in r.text
    assert "Canada (<code>CA</code>)" in r.text
    client.cookies.clear()


def test_menu_flotante_por_rol(client):
    login(client, "guarda1")
    page = client.get("/guarda")
    assert 'class="fab"' in page.text
    assert "/guarda/paquetes" in page.text
    assert "/acerca" in page.text

    login(client, "admin1")
    page = client.get("/admin")
    assert 'class="fab"' in page.text
    assert "/admin/cuentas" in page.text
    assert "/admin/historial" in page.text
    assert "/acerca" in page.text

    login(client, "residente1")
    page = client.get("/residente")
    assert 'class="fab"' in page.text
    assert 'aria-controls="dialogo-asistente"' in page.text
    assert "/acerca" in page.text
