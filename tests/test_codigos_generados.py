"""Formato de códigos generados (QR o código de barras).

Solo administración elige en Mi perfil si los pases de visita y los reclamos de
paquete que genera salen como QR o como Code128. El resto de los roles genera
siempre el formato por defecto: código de barras con el código corto y un
timestamp en milisegundos base36 para que cada emisión sea única.
"""
import base64
import io
import json
import re
import shutil
import subprocess
import time

import pytest
from PIL import Image

from conftest import login

from app.codigos import base36, codigo_barras_unico, separar_codigo_barras
from app.database import SessionLocal
from app.models import Package, User, Visit
from app.utils import utcnow

FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="

SCRIPT_BARCODE = r"""
global.window = {};
require("./app/static/js/escaneo_barras.js");
const u = window.EscaneoBarras.utilidades;
const fila = JSON.parse(require("fs").readFileSync(0, "utf8"));
let lectura = null;
for (const amp of [1, 2, 4]) {
  for (const radio of [2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24]) {
    for (const factor of [0.9, 0.94, 0.97, 0.99]) {
      const r = u.decodificarCode128(fila, {radio, factor, ampliar: amp, subpixel: true, validarTexto: u.textoLibreValido});
      if (r) { lectura = r.texto; break; }
    }
    if (lectura) break;
  }
  if (lectura) break;
}
process.stdout.write(JSON.stringify({contenido: lectura}));
"""


def _formato_admin(client, valor):
    login(client, "admin1")
    r = client.patch("/api/perfil", json={"formato_codigo": valor})
    assert r.status_code == 200, r.text
    return r.json()


def _payload_de_imagen(data_uri):
    assert data_uri.startswith("data:image/png;base64,")
    imagen = Image.open(io.BytesIO(base64.b64decode(data_uri.split(",", 1)[1]))).convert("L")
    # La barra central ocupa desde y=14 hasta y=14+96 en el generador.
    fila = list(imagen.crop((0, 62, imagen.width, 63)).tobytes())
    r = subprocess.run(["node", "-e", SCRIPT_BARCODE], input=json.dumps(fila), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)["contenido"]


def _crear_visita(client, nombre="Visita Código"):
    r = client.post(
        "/api/visits",
        json={"visitor_name": nombre, "subject": "prueba", "visitor_role": "visitante", "hours": 12, "visitor_celular": "300 123 4567"},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _borrar_visita(uuid):
    db = SessionLocal()
    db.query(Visit).filter(Visit.uuid == uuid).delete()
    db.commit()
    db.close()


def _borrar_paquete(uuid):
    db = SessionLocal()
    db.query(Package).filter(Package.uuid == uuid).delete()
    db.commit()
    db.close()


def test_formato_solo_para_admin_y_por_defecto_barras(client):
    login(client, "residente1")
    page = client.get("/cuenta").text
    assert 'id="formato-form"' not in page
    assert 'name="formato-codigo"' not in page
    assert "se emiten siempre como código de barras" in page
    assert client.patch("/api/perfil", json={"formato_codigo": "qr"}).status_code == 403

    login(client, "guarda1")
    page = client.get("/cuenta").text
    assert 'id="formato-form"' not in page
    assert 'name="formato-codigo"' not in page
    assert "se emiten siempre como código de barras" in page
    assert client.patch("/api/perfil", json={"formato_codigo": "qr"}).status_code == 403

    login(client, "admin1")
    page = client.get("/cuenta").text
    assert 'id="formato-form"' in page
    assert 'name="formato-codigo" value="qr"' in page
    assert 'name="formato-codigo" value="barras"' in page
    assert re.search(r'name="formato-codigo" value="barras"\s+checked', page)
    assert client.patch("/api/perfil", json={"formato_codigo": "invalido"}).status_code == 400
    try:
        assert _formato_admin(client, "qr")["formato_codigo"] == "qr"
        db = SessionLocal()
        assert db.query(User).filter(User.username == "admin1").first().formato_codigo == "qr"
        db.close()
        page = client.get("/cuenta").text
        assert re.search(r'name="formato-codigo" value="qr"\s+checked', page)
        assert _formato_admin(client, None)["formato_codigo"] == "barras"
    finally:
        _formato_admin(client, "barras")


def test_codigos_de_no_admin_siempre_son_barras_aunque_la_fila_diga_qr(client):
    db = SessionLocal()
    residente = db.query(User).filter(User.username == "residente2").first()
    residente.formato_codigo = "qr"
    db.commit()
    db.close()
    try:
        login(client, "residente2")
        j = _crear_visita(client)
        try:
            assert j["formato_codigo"] == "barras"
        finally:
            _borrar_visita(j["visit"]["uuid"])
    finally:
        db = SessionLocal()
        residente = db.query(User).filter(User.username == "residente2").first()
        residente.formato_codigo = "barras"
        db.commit()
        db.close()


def test_admin_elige_formato_de_su_pase_y_el_residente_sigue_en_barras(client):
    login(client, "residente1")
    j = _crear_visita(client)
    uuid = j["visit"]["uuid"]
    try:
        assert j["formato_codigo"] == "barras"
        login(client, "admin1")
        pase_admin = client.get(f"/api/visits/{uuid}/pass").json()
        assert pase_admin["formato_codigo"] == "barras"
        _formato_admin(client, "qr")
        pase_admin = client.get(f"/api/visits/{uuid}/pass").json()
        assert pase_admin["formato_codigo"] == "qr"
        login(client, "residente1")
        pase_residente = client.get(f"/api/visits/{uuid}/pass").json()
        assert pase_residente["formato_codigo"] == "barras"
    finally:
        _formato_admin(client, "barras")
        _borrar_visita(uuid)


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_pase_de_visita_en_codigo_de_barras_se_escanea(client):
    login(client, "residente1")
    j = _crear_visita(client)
    uuid = j["visit"]["uuid"]
    try:
        assert j["formato_codigo"] == "barras"
        payload = _payload_de_imagen(j["qr_data_uri"])
        assert payload
        codigo, timestamp = separar_codigo_barras(payload)
        assert codigo == j["visit"]["short_code"]
        assert timestamp is not None
        assert abs(timestamp - int(time.time() * 1000)) < 5000

        login(client, "guarda1")
        r = client.post("/api/scan/qr", json={"code": payload, "action": "entrada"})
        assert r.status_code == 200, r.text
        assert r.json()["tipo"] == "visita"
        assert r.json()["visit"]["status"] == "dentro"
        r = client.post("/api/scan/qr", json={"code": payload, "action": "salida"})
        assert r.status_code == 200, r.text
        assert r.json()["visit"]["status"] == "finalizada"

        # Un código de barras con timestamp viejo o futuro no sirve.
        ahora_ms = int(time.time() * 1000)
        viejo = f"{codigo}-{base36(ahora_ms - 600000)}"
        r = client.post("/api/scan/qr", json={"code": viejo, "action": "entrada"})
        assert r.status_code == 400
        futuro = f"{codigo}-{base36(ahora_ms + 600000)}"
        r = client.post("/api/scan/qr", json={"code": futuro, "action": "entrada"})
        assert r.status_code == 400
    finally:
        _borrar_visita(uuid)


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_qr_de_paquete_en_codigo_de_barras_es_alternativa(client):
    login(client, "guarda1")
    r = client.get("/api/residentes?q=Residenta")
    rid = next(x["id"] for x in r.json()["residentes"] if x["username"] == "residente1")
    r = client.post("/api/packages", json={"resident_id": rid, "description": "paquete código", "photo_b64": FOTO})
    assert r.status_code == 200, r.text
    pkg = r.json()["package"]
    try:
        login(client, "residente1")
        mios = client.get("/api/packages/mine").json()["packages"]
        item = next(p for p in mios if p["uuid"] == pkg["uuid"])
        assert item["formato_codigo"] == "barras"
        payload = _payload_de_imagen(item["qr_data_uri"])
        codigo, timestamp = separar_codigo_barras(payload)
        assert codigo == pkg["short_code"]
        assert timestamp is not None

        login(client, "guarda1")
        r = client.post("/api/packages/scan", json={"code": payload})
        assert r.status_code == 200, r.text
        assert r.json()["package"]["uuid"] == pkg["uuid"]
        r = client.post("/api/scan/qr", json={"code": payload, "action": "entrada"})
        assert r.status_code == 200, r.text
        assert r.json()["tipo"] == "paquete"

        # El timestamp debe corresponder a la vida del paquete.
        ahora_ms = int(time.time() * 1000)
        viejo = f"{codigo}-{base36(ahora_ms - 600000)}"
        assert client.post("/api/packages/scan", json={"code": viejo}).status_code == 400
    finally:
        _borrar_paquete(pkg["uuid"])


def test_payload_unico_con_timestamp():
    from app.codigos import milisegundos_utc
    from app.utils import utcnow
    from datetime import timedelta

    momento = utcnow()
    a = codigo_barras_unico("ABC234", momento)
    b = codigo_barras_unico("ABC234", momento + timedelta(milliseconds=1))
    assert a != b
    codigo, ts = separar_codigo_barras(a)
    assert codigo == "ABC234"
    assert ts == milisegundos_utc(momento)
    assert separar_codigo_barras("abc234") == ("ABC234", None)


def test_separar_codigo_barras_rechaza_sufijo_mal_formado():
    assert separar_codigo_barras("ab12cd") == ("AB12CD", None)
    assert separar_codigo_barras("AB12CD-zzzz") == ("AB12CD", int("zzzz", 36))
    assert separar_codigo_barras("AB12CD-mal!") == (None, None)
    assert separar_codigo_barras("AB12CD-") == (None, None)
