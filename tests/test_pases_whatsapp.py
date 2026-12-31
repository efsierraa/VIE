"""Pases unificados por WhatsApp: código con leyenda incrustada + texto siempre
juntos, botón disponible con o sin celular, y reclamo para paquetes de tercero."""
import base64
import io
import re

import pytest

from conftest import conjunto_test_id, login

from PIL import Image

from app.database import SessionLocal
from app.models import Conjunto, Package, User

FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="


@pytest.fixture(autouse=True)
def _formato_aislado():
    def fijar(valor):
        with SessionLocal() as db:
            conjunto = db.get(Conjunto, conjunto_test_id())
            conjunto.formato_codigo = valor
            db.commit()

    fijar("barras")
    yield
    fijar("barras")


def _alto_qr(data_uri: str) -> int:
    return Image.open(io.BytesIO(base64.b64decode(data_uri.split(",")[1]))).height


def test_qr_de_visita_lleva_leyenda_incrustada(client):
    login(client, "residente1")
    r = client.post(
        "/api/visits",
        json={"visitor_nombres": "Leyenda", "visitor_apellidos": "Incrusta", "subject": "x", "visitor_role": "visitante", "hours": 4, "visitor_celular": "300 123 4567"},
    )
    j = r.json()
    assert j["formato_codigo"] == "barras"  # formato por defecto
    assert _alto_qr(j["qr_data_uri"]) > 148  # barras (148 px) + leyenda

    # administración puede reemitir el pase como QR; la imagen compuesta mide
    # más que un QR cuadrado del mismo token
    login(client, "admin1")
    try:
        client.patch("/api/perfil", json={"formato_codigo": "qr"})
        r = client.get(f"/api/visits/{j['visit']['uuid']}/pass")
        assert r.status_code == 200
        pase = r.json()
        assert pase["formato_codigo"] == "qr"
        import qrcode
        desnudo = qrcode.make(pase["token"], box_size=8, border=4)
        assert _alto_qr(pase["qr_data_uri"]) > desnudo.height
    finally:
        client.patch("/api/perfil", json={"formato_codigo": "barras"})


def test_qr_manual_lleva_validez_1_hora_en_la_leyenda(client):
    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={ "id_number": "1020304050", "id_tipo": "CC", "id_foto_b64": FOTO,"visitor_nombres": "Manual", "visitor_apellidos": "Leyenda", "subject": "x", "visitor_role": "visitante", "tower": "2", "apartment": "201", "visitor_celular": "300 123 4567"},
    )
    j = r.json()
    assert j["formato_codigo"] == "barras"
    login(client, "admin1")
    try:
        client.patch("/api/perfil", json={"formato_codigo": "qr"})
        r = client.get(f"/api/visits/{j['visit']['uuid']}/pass")
        assert r.status_code == 200
        pase = r.json()
        assert pase["formato_codigo"] == "qr"
        import qrcode
        desnudo = qrcode.make(pase["token"], box_size=8, border=4)
        assert _alto_qr(pase["qr_data_uri"]) > desnudo.height  # tres líneas de leyenda
    finally:
        client.patch("/api/perfil", json={"formato_codigo": "barras"})


def test_placeholder_y_botones_limpios(client):
    login(client, "residente1")
    page = client.get("/residente").text
    assert "entrega a domicilio" in page
    assert "entrega de domo" not in page
    assert 'id="btn-wa"' in page
    assert 'id="btn-download"' in page
    assert 'id="btn-copiar-codigo"' in page
    assert 'id="btn-share"' not in page
    assert 'id="btn-copy"' not in page


def test_apellidos_en_negrilla_para_cotejo(client):
    js = open("app/static/js/porteria.js", encoding="utf-8").read()
    catalogo = open("app/i18n/es.json", encoding="utf-8").read()
    assert 'window.tSeguro("js.porteria.apellidos")' in js
    assert "js.porteria.apellidos" in catalogo
    assert "apellidos_html" not in js
    assert "<strong>Nombres: " not in js  # la negrilla va en los apellidos


def test_paquete_tercero_genera_qr_de_reclamo(client):
    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={"nombres": "Tercero", "apellidos": "Con QR", "tower": "4", "apartment": "1005", "celular": "311 222 3344", "photo_b64": FOTO},
    )
    j = r.json()
    p = j["package"]
    assert p["short_code"]  # ahora el tercero tiene código corto
    assert j["qr_data_uri"].startswith("data:image/png")
    assert j["token"]
    assert j["formato_codigo"] == "barras"
    assert _alto_qr(j["qr_data_uri"]) > 148  # barras + leyenda incrustada

    # entrega por código corto digitado: el flujo con cédula
    r = client.post("/api/packages/scan", json={"code": p["short_code"]})
    assert r.status_code == 200
    assert r.json()["package"]["tercero"] is True
    assert r.json()["package"]["photo_data_uri"].startswith("data:image")

    # y por escaneo del QR (token firmado)
    r = client.post("/api/packages/scan", json={"token": j["token"]})
    assert r.status_code == 200

    # administración reemite el reclamo como QR con leyenda incrustada
    login(client, "admin1")
    try:
        client.patch("/api/perfil", json={"formato_codigo": "qr"})
        r = client.get(f"/api/packages/{p['uuid']}/pass")
        assert r.status_code == 200
        pase = r.json()
        assert pase["formato_codigo"] == "qr"
        assert _alto_qr(pase["qr_data_uri"]) > 300
    finally:
        client.patch("/api/perfil", json={"formato_codigo": "barras"})


def test_qr_tercero_muere_tras_entrega(client):
    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={"nombres": "Muere", "apellidos": "Tras Entrega", "tower": "4", "apartment": "1005", "celular": "311 222 3344", "photo_b64": FOTO},
    )
    j = r.json()
    pkg = j["package"]
    client.post(f"/api/packages/{pkg['uuid']}/entregar", json={ "foto_documento_b64": FOTO,"cedula": "12345"})
    r = client.post("/api/packages/scan", json={"code": pkg["short_code"]})
    assert r.status_code == 400
    assert "entregado" in r.json()["detail"]


def test_guarda_reabre_qr_de_paquete_pendiente(client):
    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={"nombres": "Reabre", "apellidos": "QR", "tower": "4", "apartment": "1005", "celular": "300 111 2222", "photo_b64": FOTO},
    )
    pkg = r.json()["package"]

    r = client.get(f"/api/packages/{pkg['uuid']}/pass")
    assert r.status_code == 200
    assert r.json()["qr_data_uri"].startswith("data:image/png")
    assert r.json()["package"]["tercero"] is True

    # el residente ajeno no puede
    login(client, "residente2")
    r = client.get(f"/api/packages/{pkg['uuid']}/pass")
    assert r.status_code == 404


def _boton(html: str, ident: str) -> str:
    match = re.search(rf'<button[^>]*\bid="{ident}"[^>]*>', html)
    assert match, f"falta el botón {ident}"
    return match.group(0)


def test_boton_whatsapp_visible_sin_celular(client):
    """Las plantillas no esconden el botón: el celular guardado no decide su visibilidad."""
    login(client, "residente1")
    assert "hidden" not in _boton(client.get("/residente").text, "btn-wa")

    login(client, "guarda1")
    assert "hidden" not in _boton(client.get("/guarda").text, "pase-wa")
    assert "hidden" not in _boton(client.get("/guarda/paquetes").text, "pkg-pase-wa")


def test_whatsapp_sin_condicionar_al_celular(client):
    """El botón se arma siempre; el envío usa la hoja de compartir con imagen
    (pase con leyenda) + texto juntos — nunca a medias."""
    js = open("app/static/js/guarda_paquetes.js", encoding="utf-8").read()
    assert "if (j.package.tercero_celular)" not in js
    assert "if (btn.dataset.cel)" not in js
    assert js.count("enviarPaseWhatsapp(") >= 2  # registro y tarjeta de pase
    js = open("app/static/js/residente.js", encoding="utf-8").read()
    assert "if (v.visitor_celular)" not in js
    assert "configurarAccionesPase(" in js
    app_js = open("app/static/app.js", encoding="utf-8").read()
    assert "enviarPaseWhatsapp(" in app_js
    js = open("app/static/js/guarda_ingresos.js", encoding="utf-8").read()
    assert "if (v.visitor_celular)" not in js
    assert js.count("configurarAccionesPase(") >= 2  # entrada manual y tarjeta de pase

    app = open("app/static/app.js", encoding="utf-8").read()
    catalogo = open("app/i18n/es.json", encoding="utf-8").read()
    assert "navigator.share({ files: [archivo], text: texto })" in app  # imagen + texto juntos
    assert "wa.me" not in app  # sin enlaces sospechosos ni solo-texto
    assert "ClipboardItem" not in app  # ya no depende de que el usuario pegue
    # el respaldo también es completo: descarga + texto copiado
    assert '"app.compartir_respaldo"' in app
    assert "Descargamos la imagen del pase" in catalogo
    assert "clipboard.writeText(texto)" in app
def test_ver_qr_en_pendientes_con_tarjeta_de_pase(client):
    login(client, "guarda1")
    page = client.get("/guarda/paquetes").text
    assert 'data-verqr-pkg="' in page
    assert 'id="pkg-pase-card"' in page
    assert 'id="pkg-pase-wa"' in page
