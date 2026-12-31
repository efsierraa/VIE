"""Pruebas del endpoint autenticado de descarga PNG de pases de visita y robustez de imagen."""
import io
import json
import subprocess
from datetime import timedelta
from types import SimpleNamespace

import pytest
from PIL import Image

from conftest import conjunto_test_id, login

from app import codigos, limitador
from app.auth import hash_password
from app.database import SessionLocal
from app.models import Conjunto, User, Visit
from app.utils import utcnow

SCRIPT_BARCODE = r"""
global.window = {};
require("./app/static/js/escaneo_barras.js");
const u = window.EscaneoBarras.utilidades;
const fila = JSON.parse(require("fs").readFileSync(0, "utf8"));
let mejor = null;
for (const amp of [1, 2]) {
  for (const radio of [6, 8, 10, 12, 16, 20, 24]) {
    for (const factor of [0.9, 0.94, 0.97, 0.99]) {
      const r = u.decodificarCode128(fila, {radio, factor, ampliar: amp, subpixel: true, validarTexto: u.textoLibreValido});
      if (r && (!mejor || r.costo < mejor.costo)) mejor = r;
    }
  }
}
process.stdout.write(JSON.stringify({contenido: mejor ? mejor.texto : null}));
"""


@pytest.fixture(autouse=True)
def _formato_por_defecto():
    def fijar(valor: str) -> None:
        with SessionLocal() as db:
            conjunto = db.get(Conjunto, conjunto_test_id())
            conjunto.formato_codigo = valor
            db.commit()

    fijar("barras")
    yield
    fijar("barras")


def _crear_visita_residente(client):
    login(client, "residente1")
    r = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Carlos",
            "visitor_apellidos": "Repartidor",
            "subject": "Pedido supermercado",
            "visitor_role": "domiciliario",
            "hours": 4,
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 200, r.text
    return r.json()["visit"]


def test_descarga_png_autenticada_cabeceras_y_recompresion_jpeg(client):
    visita = _crear_visita_residente(client)
    codigo = visita["short_code"]

    r = client.get(f"/api/visits/{visita['uuid']}/pass/imagen")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert r.headers["content-disposition"] == f'attachment; filename="pase-vie-{codigo}.png"'
    assert r.headers["cache-control"] == "private, no-store"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cross-origin-resource-policy"] == "same-origin"
    assert r.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(r.content) < 100_000

    # Simular recompresión JPEG de un chat (Rappi / WhatsApp) y verificar que Code128 decodifica
    img = Image.open(io.BytesIO(r.content)).convert("RGB")
    buf_jpg = io.BytesIO()
    img.save(buf_jpg, format="JPEG", quality=70)
    recomp = Image.open(io.BytesIO(buf_jpg.getvalue())).convert("L")
    fila = list(recomp.crop((0, 72, recomp.width, 73)).tobytes())
    proc = subprocess.run(
        ["bun", "-e", SCRIPT_BARCODE],
        input=json.dumps(fila),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    contenido = json.loads(proc.stdout)["contenido"]
    assert contenido is not None and contenido.startswith(f"{codigo}-")


def test_descarga_png_en_modo_qr_y_roles_autorizados(client):
    visita = _crear_visita_residente(client)
    login(client, "admin1")
    client.patch("/api/perfil", json={"formato_codigo": "qr"})

    for usuario in ("admin1", "guarda1", "residente1"):
        login(client, usuario)
        r = client.get(f"/api/visits/{visita['uuid']}/pass/imagen")
        assert r.status_code == 200
        assert r.headers["content-type"] == "image/png"
        img = Image.open(io.BytesIO(r.content))
        assert img.width >= 300 and img.height > img.width


def test_descarga_png_autorizacion_tenancy_y_estados(client):
    visita = _crear_visita_residente(client)

    # Sin sesión -> 401
    client.cookies.clear()
    assert client.get(f"/api/visits/{visita['uuid']}/pass/imagen").status_code == 401

    # Otro residente del mismo conjunto -> 404
    with SessionLocal() as db:
        otro = db.query(User).filter(User.username == "residente_ajeno_img").first()
        if otro is None:
            otro = User(
                username="residente_ajeno_img",
                password_hash=hash_password("clave1234"),
                nombres="Otro",
                apellidos="Residente",
                role="residente",
                conjunto_id=conjunto_test_id(),
                tower="2",
                apartment="202",
                active=True,
            )
            db.add(otro)
            db.commit()
    login(client, "residente_ajeno_img", "clave1234")
    assert client.get(f"/api/visits/{visita['uuid']}/pass/imagen").status_code == 404

    # Cross-site bloqueado -> 403
    login(client, "residente1")
    r_cross = client.get(
        f"/api/visits/{visita['uuid']}/pass/imagen",
        headers={"Sec-Fetch-Site": "cross-site"},
    )
    assert r_cross.status_code == 403

    # Visita expirada -> 400
    with SessionLocal() as db:
        v = db.query(Visit).filter(Visit.uuid == visita["uuid"]).first()
        v.expires_at = utcnow() - timedelta(minutes=5)
        db.commit()
    assert client.get(f"/api/visits/{visita['uuid']}/pass/imagen").status_code == 400

    # Visita dentro sigue descargable (sirve para salida); cancelada -> 400
    with SessionLocal() as db:
        v = db.query(Visit).filter(Visit.uuid == visita["uuid"]).first()
        v.status = "dentro"
        v.expires_at = utcnow() + timedelta(hours=2)
        db.commit()
    assert client.get(f"/api/visits/{visita['uuid']}/pass/imagen").status_code == 200

    with SessionLocal() as db:
        v = db.query(Visit).filter(Visit.uuid == visita["uuid"]).first()
        v.status = "cancelada"
        db.commit()
    assert client.get(f"/api/visits/{visita['uuid']}/pass/imagen").status_code == 400


def test_descarga_png_rate_limit(client, monkeypatch):
    visita = _crear_visita_residente(client)
    monkeypatch.setattr(limitador, "HABILITADO", True)
    limitador.reiniciar()
    try:
        for _ in range(40):
            r = client.get(f"/api/visits/{visita['uuid']}/pass/imagen")
            assert r.status_code == 200
        r_41 = client.get(f"/api/visits/{visita['uuid']}/pass/imagen")
        assert r_41.status_code == 429
    finally:
        limitador.reiniciar()


def test_descarga_png_sin_codigo_corto_en_barras_responde_409(client, monkeypatch):
    visita = _crear_visita_residente(client)
    with SessionLocal() as db:
        v = db.query(Visit).filter(Visit.uuid == visita["uuid"]).first()
        v.short_code = None
        db.commit()
    import app.routers.api as api_mod
    monkeypatch.setattr(api_mod, "asegurar_codigo_visita", lambda _db, _v: False)
    r = client.get(f"/api/visits/{visita['uuid']}/pass/imagen")
    assert r.status_code == 409


def test_nombre_archivo_pase_sanitiza_entrada():
    assert codigos.nombre_archivo_pase("ab12cd") == "pase-vie-AB12CD.png"
    assert codigos.nombre_archivo_pase('AB12"\r\nX') == "pase-vie.png"
    assert codigos.nombre_archivo_pase("../etc/passwd") == "pase-vie.png"
    assert codigos.nombre_archivo_pase("") == "pase-vie.png"
    assert codigos.nombre_archivo_pase(None) == "pase-vie.png"


def test_leyenda_visita_sin_pii():
    visita = SimpleNamespace(
        short_code="K7M2PA",
        expires_at=utcnow() + timedelta(hours=2),
        visitor_name="Nombre Secreto",
        id_number="1020304050",
        visitor_celular="3001234567",
        visitor_email="secreto@example.invalid",
        subject="Asunto Privado",
        visitor_role="otro",
        visitor_role_otro="Detalle Privado",
    )
    lineas = codigos.lineas_leyenda_visita(visita, None, destino="T2 · 402", idioma="es")
    assert len(lineas) == 3
    assert lineas[0] == "Código: K7M2PA"
    assert lineas[1] == "T2 · 402"
    assert lineas[2].startswith("Vigente hasta: ")
    texto = " ".join(lineas)
    for dato_sensible in (
        "Nombre Secreto",
        "1020304050",
        "3001234567",
        "secreto@example.invalid",
        "Asunto Privado",
        "Detalle Privado",
    ):
        assert dato_sensible not in texto


def test_domiciliario_residente_permite_sin_contacto_y_otros_roles_exigen(client):
    login(client, "residente1")
    # Domiciliario sin celular ni correo -> permitido
    r_ok = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Mateo",
            "visitor_apellidos": "Rappi",
            "subject": "Pedido cena",
            "visitor_role": "domiciliario",
            "hours": 2,
        },
    )
    assert r_ok.status_code == 200, r_ok.text
    datos = r_ok.json()
    assert datos["tiene_email"] is False
    assert datos["aviso"]["email"] == "sin_contacto"
    uuid_dom = datos["visit"]["uuid"]

    # Descargable inmediatamente como PNG
    r_png = client.get(f"/api/visits/{uuid_dom}/pass/imagen")
    assert r_png.status_code == 200
    assert r_png.content.startswith(b"\x89PNG\r\n\x1a\n")

    # Corregir contacto de domiciliario dejando ambos vacíos sigue permitido
    r_patch = client.patch(
        f"/api/visits/{uuid_dom}/contacto",
        json={"visitor_celular": "", "visitor_email": ""},
    )
    assert r_patch.status_code == 200, r_patch.text

    # Si sí escribe un correo inválido en domiciliario, la validación de formato se mantiene
    r_bad_email = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Mateo",
            "visitor_apellidos": "Rappi",
            "subject": "Pedido",
            "visitor_role": "domiciliario",
            "hours": 2,
            "visitor_email": "correo-invalido",
        },
    )
    assert r_bad_email.status_code == 400

    # Otros roles siguen exigiendo contacto
    r_otro = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Ana",
            "visitor_apellidos": "Invitada",
            "subject": "Visita",
            "visitor_role": "visitante",
            "hours": 4,
        },
    )
    assert r_otro.status_code == 400

    # Ingreso manual presencial en portería conserva contacto obligatorio incluso en domiciliario
    login(client, "guarda1")
    foto = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    r_manual = client.post(
        "/api/visits/manual",
        json={
            "id_number": "1020304050",
            "id_tipo": "CC",
            "id_foto_b64": foto,
            "visitor_nombres": "Carlos",
            "visitor_apellidos": "Entrega",
            "subject": "Domicilio",
            "visitor_role": "domiciliario",
            "tower": "2",
            "apartment": "201",
        },
    )
    assert r_manual.status_code == 400


def test_residente_html_muestra_descarga_directa_y_tabla_cartas(client):
    login(client, "residente1")
    r_crea = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Laura",
            "visitor_apellidos": "Mensajera",
            "subject": "Entrega farmacia",
            "visitor_role": "domiciliario",
            "hours": 2,
        },
    )
    assert r_crea.status_code == 200
    visita = r_crea.json()["visit"]

    page = client.get("/residente").text
    assert 'class="tabla-cartas"' in page
    assert f'/api/visits/{visita["uuid"]}/pass/imagen' in page
    assert "data-descargar-pase" in page
    assert 'id="btn-copiar-codigo"' in page
    assert 'id="result-accion-estado"' in page
    assert page.index('id="rol-visita"') < page.index('name="visitor_celular"')


def test_guarda_y_historial_exponen_regiones_accesibles_y_acciones_pase(client):
    login(client, "residente1")
    r_crea = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Mario",
            "visitor_apellidos": "Repartidor",
            "subject": "Domicilio",
            "visitor_role": "domiciliario",
            "hours": 2,
        },
    )
    assert r_crea.status_code == 200
    token = r_crea.json()["token"]

    login(client, "guarda1")
    r_in = client.post("/api/scan", json={"token": token, "action": "entrada"})
    assert r_in.status_code == 200

    guarda_html = client.get("/guarda").text
    assert 'role="region" aria-labelledby="guarda-activas-titulo"' in guarda_html
    assert 'role="region" aria-labelledby="guarda-ingresos-titulo"' in guarda_html
    assert '<th scope="col">' in guarda_html
    assert 'id="pase-descargar"' in guarda_html
    assert 'id="pase-copiar-codigo"' in guarda_html
    assert 'id="pase-accion-estado"' in guarda_html

    login(client, "admin1")
    hist_html = client.get("/admin/historial?tipo=ambos").text
    assert 'role="region" aria-labelledby="historial-ingresos-titulo"' in hist_html
    assert 'role="region" aria-labelledby="historial-paquetes-titulo"' in hist_html
    assert 'id="pase-historial-descargar"' in hist_html
    assert 'id="pase-historial-copiar"' in hist_html
    assert 'id="pase-historial-accion-estado"' in hist_html

