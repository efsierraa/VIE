"""Formato de códigos generados del conjunto (QR o código de barras).

La administración del conjunto elige el formato en Mi perfil y se guarda en
`conjuntos.formato_codigo`. Aplica a todos los roles: pases de visita y reclamos
de paquete salen como QR o como Code128 con el código corto y un timestamp en
milisegundos base36 para que cada emisión sea única. Solo administración puede
cambiar el formato.
"""
import base64
import io
import json
import os
import re
import shutil
import subprocess
import time
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageFont
from sqlalchemy import create_engine, inspect, text

from conftest import conjunto_test_id, login

import app.main as main_mod
from app.codigos import (
    base36,
    codigo_barras_unico,
    formato_efectivo,
    separar_codigo_barras,
)
from app.database import SessionLocal
from app.models import Conjunto, EditLog, Package, User, Visit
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


def _fijar_formato(valor: str) -> None:
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        conjunto.formato_codigo = valor
        db.commit()


def _formato_conjunto() -> str:
    with SessionLocal() as db:
        return db.get(Conjunto, conjunto_test_id()).formato_codigo


@pytest.fixture(autouse=True)
def _formato_aislado():
    """Cada prueba parte del formato por defecto y no deja cambios compartidos."""
    _fijar_formato("barras")
    yield
    _fijar_formato("barras")


def _formato_admin(client, valor):
    login(client, "admin1")
    r = client.patch("/api/perfil", json={"formato_codigo": valor})
    assert r.status_code == 200, r.text
    return r.json()


def _payload_de_imagen(data_uri):
    assert data_uri.startswith("data:image/png;base64,")
    imagen = Image.open(io.BytesIO(base64.b64decode(data_uri.split(",", 1)[1]))).convert("L")
    # La barra central ocupa desde y=22 hasta y=142 (margen_superior=8 + 14..134).
    fila = list(imagen.crop((0, 72, imagen.width, 73)).tobytes())
    r = subprocess.run(["bun", "-e", SCRIPT_BARCODE], input=json.dumps(fila), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)["contenido"]


def _crear_visita(client, nombre="Visita Código"):
    r = client.post(
        "/api/visits",
        json={"visitor_name": nombre, "subject": "prueba", "visitor_role": "visitante", "hours": 12, "visitor_celular": "300 123 4567"},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _crear_visita_manual(client, nombre="Manual Código"):
    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={
            "id_number": "1020304050",
            "id_tipo": "CC",
            "id_foto_b64": FOTO,
            "visitor_nombres": nombre,
            "visitor_apellidos": "Prueba",
            "subject": "entrada manual",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


def _crear_paquete(client, descripcion="paquete código"):
    login(client, "guarda1")
    r = client.get("/api/residentes?q=Residenta")
    rid = next(x["id"] for x in r.json()["residentes"] if x["username"] == "residente1")
    r = client.post(
        "/api/packages",
        json={"resident_id": rid, "description": descripcion, "photo_b64": FOTO},
    )
    assert r.status_code == 200, r.text
    return r.json()["package"]


def _crear_paquete_tercero(client, nombre="Tercero Código"):
    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={
            "nombres": nombre,
            "apellidos": "Prueba",
            "tower": "4",
            "apartment": "1005",
            "celular": "311 222 3344",
            "photo_b64": FOTO,
        },
    )
    assert r.status_code == 200, r.text
    return r.json()["package"]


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


def test_leyenda_usa_fuente_empaquetada_si_falla_la_del_sistema(monkeypatch):
    from app import codigos as codigos_mod

    ruta_empaquetada = Path(codigos_mod._FUENTE_LEYENDA_EMPAQUETADA).resolve()
    repo = Path(__file__).resolve().parents[1]
    assert ruta_empaquetada.is_relative_to(repo)
    assert ruta_empaquetada.is_file()

    llamadas = []
    truetype_real = ImageFont.truetype

    def solo_rutas_existentes(ruta, tamano, *args, **kwargs):
        llamadas.append(str(ruta))
        if not os.path.isabs(str(ruta)) or not os.path.isfile(str(ruta)):
            raise OSError("fuente del sistema no disponible")
        return truetype_real(ruta, tamano, *args, **kwargs)

    monkeypatch.setattr(ImageFont, "truetype", solo_rutas_existentes)
    codigos_mod._fuente_leyenda.cache_clear()
    try:
        fuente = codigos_mod._fuente_leyenda()
        assert Path(fuente.path).resolve() == ruta_empaquetada
        assert llamadas == [str(ruta_empaquetada)]

        glifo_faltante = bytes(fuente.getmask("\uffff"))
        for caracter in "áéíóúüñçãõâêôàèìòù":
            assert bytes(fuente.getmask(caracter)) != glifo_faltante, caracter

        for data_uri in (
            codigos_mod.qr_pase_data_uri("token-leyenda", ["Código: ABC123"]),
            codigos_mod.barcode_pase_data_uri("ABC123-ABC", ["Código: ABC123"]),
        ):
            assert data_uri.startswith("data:image/png;base64,")
        assert llamadas == [str(ruta_empaquetada)]
    finally:
        codigos_mod._fuente_leyenda.cache_clear()


def test_leyenda_traduce_la_etiqueta_en_visitas_y_paquetes(client, monkeypatch):
    from app.routers import api as api_module

    lineas_generadas = []
    original = api_module.codigo_pase_data_uri

    def capturar(usuario, token, short_code, lineas, momento=None):
        lineas_generadas.append(list(lineas))
        return original(usuario, token, short_code, lineas, momento)

    monkeypatch.setattr(api_module, "codigo_pase_data_uri", capturar)

    visita_uuid = paquete_uuid = tercero_uuid = None
    try:
        login(client, "residente1")
        client.cookies.set("vie_idioma", "en")
        visita = _crear_visita(client, "Visita English")
        visita_uuid = visita["visit"]["uuid"]
        codigo_visita = visita["visit"]["short_code"]
        assert lineas_generadas[-1][0] == f"Code: {codigo_visita}"

        r = client.get(f"/api/visits/{visita_uuid}/pass")
        assert r.status_code == 200, r.text
        assert lineas_generadas[-1][0] == f"Code: {codigo_visita}"

        login(client, "guarda1")
        client.cookies.set("vie_idioma", "en")
        paquete = _crear_paquete(client, "paquete English")
        paquete_uuid = paquete["uuid"]
        tercero = _crear_paquete_tercero(client, "Tercero English")
        tercero_uuid = tercero["uuid"]
        assert lineas_generadas[-1][0] == f"Code: {tercero['short_code']}"

        login(client, "residente1")
        client.cookies.set("vie_idioma", "en")
        r = client.get(f"/api/packages/{paquete_uuid}/pass")
        assert r.status_code == 200, r.text
        assert lineas_generadas[-1][0] == f"Code: {paquete['short_code']}"
    finally:
        client.cookies.delete("vie_idioma")
        if visita_uuid:
            _borrar_visita(visita_uuid)
        if paquete_uuid:
            _borrar_paquete(paquete_uuid)
        if tercero_uuid:
            _borrar_paquete(tercero_uuid)


def test_formato_solo_para_admin_y_por_defecto_barras(client):
    assert _formato_conjunto() == "barras"

    login(client, "residente1")
    page = client.get("/cuenta").text
    assert 'id="formato-form"' not in page
    assert 'name="formato-codigo"' not in page
    assert "Formato de los códigos del conjunto" in page
    assert "Formato actual:" in page
    assert "Código de barras" in page
    assert client.patch("/api/perfil", json={"formato_codigo": "qr"}).status_code == 403
    assert _formato_conjunto() == "barras"

    login(client, "guarda1")
    page = client.get("/cuenta").text
    assert 'id="formato-form"' not in page
    assert 'name="formato-codigo"' not in page
    assert "Formato actual:" in page
    assert "Código de barras" in page
    assert client.patch("/api/perfil", json={"formato_codigo": "qr"}).status_code == 403
    assert _formato_conjunto() == "barras"

    login(client, "admin1")
    page = client.get("/cuenta").text
    assert 'id="formato-form"' in page
    assert 'id="formato-ayuda"' in page
    assert 'aria-describedby="formato-ayuda"' in page
    assert 'name="formato-codigo" value="qr"' in page
    assert 'name="formato-codigo" value="barras"' in page
    assert re.search(r'name="formato-codigo" value="barras"\s+checked', page)
    assert client.patch("/api/perfil", json={"formato_codigo": "invalido"}).status_code == 400
    try:
        assert _formato_admin(client, "qr")["formato_codigo"] == "qr"
        assert _formato_conjunto() == "qr"
        with SessionLocal() as db:
            admin = db.query(User).filter(User.username == "admin1").first()
            assert not hasattr(admin, "formato_codigo")
            log = (
                db.query(EditLog)
                .filter(
                    EditLog.conjunto_id == admin.conjunto_id,
                    EditLog.entity_type == "conjunto",
                )
                .order_by(EditLog.id.desc())
                .first()
            )
            assert log is not None
            assert "formato_codigo" in log.cambios
            assert "qr" in log.cambios
        page = client.get("/cuenta").text
        assert re.search(r'name="formato-codigo" value="qr"\s+checked', page)
        assert _formato_admin(client, None)["formato_codigo"] == "barras"
        assert _formato_conjunto() == "barras"
    finally:
        _fijar_formato("barras")


def test_no_admin_no_puede_cambiar_aunque_el_conjunto_use_qr(client):
    _formato_admin(client, "qr")
    try:
        for username in ("residente1", "guarda1"):
            login(client, username)
            page = client.get("/cuenta").text
            assert 'id="formato-form"' not in page
            assert 'name="formato-codigo"' not in page
            assert "Formato actual:" in page
            assert "QR" in page
            assert client.patch("/api/perfil", json={"formato_codigo": "barras"}).status_code == 403
            assert _formato_conjunto() == "qr"
    finally:
        _fijar_formato("barras")


def test_formato_del_conjunto_aplica_a_residente_guarda_paquetes_y_historial(client):
    login(client, "residente1")
    visita = _crear_visita(client)
    uuid_visita = visita["visit"]["uuid"]
    paquete = _crear_paquete(client)
    tercero = _crear_paquete_tercero(client)
    try:
        assert visita["formato_codigo"] == "barras"
        assert _formato_conjunto() == "barras"

        _formato_admin(client, "qr")
        assert _formato_conjunto() == "qr"

        # Residente: pase de visita, lista de paquetes y HTML de /residente.
        login(client, "residente1")
        pase_residente = client.get(f"/api/visits/{uuid_visita}/pass").json()
        assert pase_residente["formato_codigo"] == "qr"
        assert "." in pase_residente["token"]
        mios = client.get("/api/packages/mine").json()["packages"]
        item = next(p for p in mios if p["uuid"] == paquete["uuid"])
        assert item["formato_codigo"] == "qr"
        page = client.get("/residente").text
        assert f'id="pkgqr-{paquete["uuid"]}"' in page
        assert f'id="pkgqr-{paquete["uuid"]}" src=' in page
        assert not re.search(
            rf'id="pkgqr-{paquete["uuid"]}"[^>]*class="[^"]*formato-barras', page
        )

        # Guarda: reenvío de visita, entrada manual y paquete de no registrado.
        login(client, "guarda1")
        assert client.get(f"/api/visits/{uuid_visita}/pass").json()["formato_codigo"] == "qr"
        manual = _crear_visita_manual(client)
        try:
            assert manual["formato_codigo"] == "qr"
        finally:
            _borrar_visita(manual["visit"]["uuid"])
        assert client.get(f"/api/packages/{tercero['uuid']}/pass").json()["formato_codigo"] == "qr"

        # Administración: reemisión desde historial para visitas y paquetes.
        login(client, "admin1")
        assert client.get(f"/api/visits/{uuid_visita}/pass").json()["formato_codigo"] == "qr"
        assert client.get(f"/api/packages/{paquete['uuid']}/pass").json()["formato_codigo"] == "qr"
        historial = client.get("/admin/historial?tipo=paquetes").text
        assert f'data-verqr-hist-paquete="{paquete["uuid"]}"' in historial

        # Cambio a barras: todos los roles y vistas vuelven al código de barras.
        _formato_admin(client, "barras")
        login(client, "residente1")
        pase_residente = client.get(f"/api/visits/{uuid_visita}/pass").json()
        assert pase_residente["formato_codigo"] == "barras"
        payload = _payload_de_imagen(pase_residente["qr_data_uri"])
        assert separar_codigo_barras(payload)[0] == visita["visit"]["short_code"]
        mios = client.get("/api/packages/mine").json()["packages"]
        item = next(p for p in mios if p["uuid"] == paquete["uuid"])
        assert item["formato_codigo"] == "barras"
        page = client.get("/residente").text
        assert re.search(
            rf'id="pkgqr-{paquete["uuid"]}"[^>]*class="pkg-qr hidden formato-barras"', page
        )

        login(client, "guarda1")
        assert client.get(f"/api/visits/{uuid_visita}/pass").json()["formato_codigo"] == "barras"
        manual = _crear_visita_manual(client)
        try:
            assert manual["formato_codigo"] == "barras"
        finally:
            _borrar_visita(manual["visit"]["uuid"])
        assert client.get(f"/api/packages/{tercero['uuid']}/pass").json()["formato_codigo"] == "barras"

        login(client, "admin1")
        assert client.get(f"/api/visits/{uuid_visita}/pass").json()["formato_codigo"] == "barras"
        assert client.get(f"/api/packages/{paquete['uuid']}/pass").json()["formato_codigo"] == "barras"
    finally:
        _borrar_visita(uuid_visita)
        _borrar_paquete(paquete["uuid"])
        _borrar_paquete(tercero["uuid"])
        _fijar_formato("barras")


def test_qr_de_visita_y_paquete_se_escanean_y_el_qr_de_residente_es_entrega_segura(client):
    _formato_admin(client, "qr")
    login(client, "residente1")
    visita = _crear_visita(client, "Visita QR")
    paquete = _crear_paquete(client, "paquete QR")
    try:
        assert visita["formato_codigo"] == "qr"
        assert "." in visita["token"]
        login(client, "guarda1")
        r = client.post("/api/scan/qr", json={"token": visita["token"], "action": "entrada"})
        assert r.status_code == 200, r.text
        assert r.json()["tipo"] == "visita"
        r = client.post("/api/scan/qr", json={"token": visita["token"], "action": "salida"})
        assert r.status_code == 200, r.text
        assert r.json()["visit"]["status"] == "finalizada"

        login(client, "residente1")
        pase = client.get(f"/api/packages/{paquete['uuid']}/pass").json()
        assert pase["formato_codigo"] == "qr"
        assert "." in pase["token"]
        login(client, "guarda1")
        r = client.post("/api/packages/scan", json={"token": pase["token"]})
        assert r.status_code == 200, r.text
        assert r.json()["package"]["uuid"] == paquete["uuid"]
        r = client.post(f"/api/packages/{paquete['uuid']}/entregar", json={"token": pase["token"]})
        assert r.status_code == 200, r.text
        assert r.json()["package"]["metodo_entrega"] == "qr"
    finally:
        _borrar_visita(visita["visit"]["uuid"])
        _borrar_paquete(paquete["uuid"])
        _fijar_formato("barras")


@pytest.mark.skipif(shutil.which("bun") is None, reason="bun no está instalado")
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


@pytest.mark.skipif(shutil.which("bun") is None, reason="bun no está instalado")
def test_lectura_acepta_barras_y_qr_aunque_cambie_la_configuracion(client):
    login(client, "residente1")
    visita_barras = _crear_visita(client, "Visita Barras")
    payload = _payload_de_imagen(visita_barras["qr_data_uri"])
    try:
        _formato_admin(client, "qr")
        login(client, "guarda1")
        r = client.post("/api/scan/qr", json={"code": payload, "action": "entrada"})
        assert r.status_code == 200, r.text
        assert r.json()["tipo"] == "visita"

        login(client, "residente1")
        visita_qr = _crear_visita(client, "Visita QR")
        try:
            assert visita_qr["formato_codigo"] == "qr"
            _formato_admin(client, "barras")
            login(client, "guarda1")
            r = client.post("/api/scan/qr", json={"token": visita_qr["token"], "action": "entrada"})
            assert r.status_code == 200, r.text
            assert r.json()["tipo"] == "visita"
        finally:
            _borrar_visita(visita_qr["visit"]["uuid"])
    finally:
        _borrar_visita(visita_barras["visit"]["uuid"])
        _fijar_formato("barras")


@pytest.mark.skipif(shutil.which("bun") is None, reason="bun no está instalado")
def test_qr_de_paquete_en_codigo_de_barras_es_alternativa(client):
    paquete = _crear_paquete(client, "paquete código")
    try:
        login(client, "residente1")
        mios = client.get("/api/packages/mine").json()["packages"]
        item = next(p for p in mios if p["uuid"] == paquete["uuid"])
        assert item["formato_codigo"] == "barras"
        payload = _payload_de_imagen(item["qr_data_uri"])
        codigo, timestamp = separar_codigo_barras(payload)
        assert codigo == paquete["short_code"]
        assert timestamp is not None

        login(client, "guarda1")
        r = client.post("/api/packages/scan", json={"code": payload})
        assert r.status_code == 200, r.text
        assert r.json()["package"]["uuid"] == paquete["uuid"]
        r = client.post("/api/scan/qr", json={"code": payload, "action": "entrada"})
        assert r.status_code == 200, r.text
        assert r.json()["tipo"] == "paquete"

        # El timestamp debe corresponder a la vida del paquete.
        ahora_ms = int(time.time() * 1000)
        viejo = f"{codigo}-{base36(ahora_ms - 600000)}"
        assert client.post("/api/packages/scan", json={"code": viejo}).status_code == 400
    finally:
        _borrar_paquete(paquete["uuid"])


def test_payload_unico_con_timestamp():
    from app.codigos import milisegundos_utc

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


def test_formato_efectivo_lee_el_conjunto_y_cae_a_barras():
    assert formato_efectivo(SimpleNamespace(conjunto=SimpleNamespace(formato_codigo="qr"))) == "qr"
    assert formato_efectivo(Conjunto(formato_codigo="qr")) == "qr"
    assert formato_efectivo(SimpleNamespace(conjunto=None)) == "barras"
    assert formato_efectivo(
        SimpleNamespace(role="admin", formato_codigo="qr", conjunto=None)
    ) == "barras"
    assert formato_efectivo(SimpleNamespace(conjunto=SimpleNamespace(formato_codigo="otro"))) == "barras"
    # Un objeto que no es Conjunto se trata como usuario sin conjunto.
    assert formato_efectivo(SimpleNamespace(formato_codigo="qr")) == "barras"


def test_pase_de_visita_legado_sin_codigo_recibe_codigo(client):
    uuid = "legacy-visita-sin-codigo-248"
    with SessionLocal() as db:
        residente = db.query(User).filter(User.username == "residente1").first()
        db.add(
            Visit(
                uuid=uuid,
                short_code=None,
                conjunto_id=residente.conjunto_id,
                visitor_name="Visita Legada",
                subject="legado",
                visitor_role="visitante",
                resident_id=residente.id,
                tower="1",
                apartment="101",
                status="pendiente",
                expires_at=utcnow() + timedelta(hours=2),
            )
        )
        db.commit()
    try:
        login(client, "admin1")
        r = client.get(f"/api/visits/{uuid}/pass")
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["formato_codigo"] == "barras"
        assert data["visit"]["short_code"]
    finally:
        _borrar_visita(uuid)


def test_paquete_legado_sin_codigo_se_completa_en_vista_y_lista(client):
    uuid = "legacy-paquete-sin-codigo-248"
    with SessionLocal() as db:
        residente = db.query(User).filter(User.username == "residente1").first()
        db.add(
            Package(
                uuid=uuid,
                short_code=None,
                conjunto_id=residente.conjunto_id,
                resident_id=residente.id,
                description="paquete legado",
                status="en_porteria",
                tower="1",
                apartment="101",
            )
        )
        db.commit()
    try:
        login(client, "residente1")
        r = client.get("/residente")
        assert r.status_code == 200, r.text
        r = client.get("/api/packages/mine")
        assert r.status_code == 200, r.text
        item = next(p for p in r.json()["packages"] if p["uuid"] == uuid)
        assert item["short_code"]
        assert item["formato_codigo"] == "barras"
    finally:
        _borrar_paquete(uuid)


def test_paquete_sin_codigo_no_rompe_vista_ni_lista(client, monkeypatch):
    uuid = "legacy-paquete-sin-codigo-409-248"
    with SessionLocal() as db:
        residente = db.query(User).filter(User.username == "residente1").first()
        db.add(
            Package(
                uuid=uuid,
                short_code=None,
                conjunto_id=residente.conjunto_id,
                resident_id=residente.id,
                description="paquete sin código",
                status="en_porteria",
                tower="1",
                apartment="101",
            )
        )
        db.commit()
    from app.routers import api as api_module, web as web_module

    monkeypatch.setattr(api_module, "asegurar_codigos_paquetes", lambda db, pkgs: False)
    monkeypatch.setattr(web_module, "asegurar_codigos_paquetes", lambda db, pkgs: False)
    try:
        login(client, "residente1")
        r = client.get("/residente")
        assert r.status_code == 200, r.text
        assert f'id="pkgqr-{uuid}"' not in r.text
        assert "El registro no tiene código corto; no se puede generar el código" in r.text
        r = client.get("/api/packages/mine")
        assert r.status_code == 200, r.text
        item = next(p for p in r.json()["packages"] if p["uuid"] == uuid)
        assert item["short_code"] is None
        assert item["qr_data_uri"] is None
        assert item["formato_codigo"] == "barras"
        assert item["codigo_error"] == "error.api.registro_sin_codigo"
    finally:
        _borrar_paquete(uuid)


def test_conjunto_nuevo_tiene_barras_por_defecto(client):
    assert _formato_conjunto() == "barras"


def test_backfill_asigna_codigos_unicos_a_varios_legados(client):
    from app.routers.api import asignar_codigos_faltantes

    uuids = ["legacy-backfill-248-a", "legacy-backfill-248-b"]
    visit_uuid = "legacy-backfill-visita-248"
    try:
        with SessionLocal() as db:
            residente = db.query(User).filter(User.username == "residente1").first()
            for uuid in uuids:
                db.add(
                    Package(
                        uuid=uuid,
                        short_code=None,
                        conjunto_id=residente.conjunto_id,
                        resident_id=residente.id,
                        status="en_porteria",
                        tower="1",
                        apartment="101",
                    )
                )
            db.add(
                Visit(
                    uuid=visit_uuid,
                    short_code=None,
                    conjunto_id=residente.conjunto_id,
                    visitor_name="Visita Backfill",
                    subject="backfill",
                    visitor_role="visitante",
                    resident_id=residente.id,
                    tower="1",
                    apartment="101",
                    status="pendiente",
                    expires_at=utcnow() + timedelta(hours=2),
                )
            )
            db.commit()
            assert asignar_codigos_faltantes(db, lote=1) >= 3
            codigos = [
                p.short_code
                for p in db.query(Package).filter(Package.uuid.in_(uuids)).all()
            ] + [db.query(Visit).filter(Visit.uuid == visit_uuid).first().short_code]
            assert all(codigos)
            assert len(set(codigos)) == len(codigos)
    finally:
        for uuid in uuids:
            _borrar_paquete(uuid)
        _borrar_visita(visit_uuid)


def test_perfil_invalido_no_muta_contactos_y_nonadmin_no_cambia_formato(client):
    with SessionLocal() as db:
        residente = db.query(User).filter(User.username == "residente1").first()
        original = (residente.celular, residente.email)
    login(client, "residente1")
    try:
        r = client.patch(
            "/api/perfil",
            json={"celular": "300 123 4567", "email": "no-es-correo"},
        )
        assert r.status_code == 400
        r = client.patch(
            "/api/perfil",
            json={"formato_codigo": "qr", "email": "cambio@example.com"},
        )
        assert r.status_code == 403
        with SessionLocal() as db:
            residente = db.query(User).filter(User.username == "residente1").first()
            assert (residente.celular, residente.email) == original
        assert _formato_conjunto() == "barras"
    finally:
        with SessionLocal() as db:
            residente = db.query(User).filter(User.username == "residente1").first()
            residente.celular, residente.email = original
            db.commit()


def test_formato_invalido_no_muta_contactos_en_admin(client):
    with SessionLocal() as db:
        admin = db.query(User).filter(User.username == "admin1").first()
        original = (admin.celular, admin.email)
    login(client, "admin1")
    try:
        r = client.patch(
            "/api/perfil",
            json={
                "formato_codigo": "invalido",
                "celular": "300 123 4567",
                "email": "cambio@example.com",
            },
        )
        assert r.status_code == 400
        with SessionLocal() as db:
            admin = db.query(User).filter(User.username == "admin1").first()
            assert (admin.celular, admin.email) == original
        assert _formato_conjunto() == "barras"
    finally:
        with SessionLocal() as db:
            admin = db.query(User).filter(User.username == "admin1").first()
            admin.celular, admin.email = original
            db.commit()


def test_migracion_formato_conjunto_conserva_eleccion_de_admin(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'vie-formato.db'}")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE conjuntos (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, "
            "code VARCHAR(40) NOT NULL)"
        )
        conn.exec_driver_sql(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, conjunto_id INTEGER, "
            "role VARCHAR(20), active BOOLEAN, formato_codigo VARCHAR(10))"
        )
        conn.exec_driver_sql(
            "INSERT INTO conjuntos (id, name, code) VALUES "
            "(1, 'Varios', 'varios'), (2, 'Inactivo', 'inactivo'), "
            "(3, 'Sin admin', 'sin-admin'), (4, 'Empate', 'empate'), "
            "(5, 'Solo inactivo', 'solo-inactivo')"
        )
        conn.exec_driver_sql(
            "INSERT INTO users (id, conjunto_id, role, active, formato_codigo) VALUES "
            "(10, 1, 'admin', 1, 'barras'), (11, 1, 'admin', 1, 'qr'), "
            "(20, 2, 'admin', 0, 'qr'), (21, 2, 'admin', 1, 'barras'), "
            "(30, 3, 'residente', 1, 'qr'), "
            "(40, 4, 'admin', 1, 'qr'), (41, 4, 'admin', 1, 'barras'), "
            "(50, 5, 'admin', 0, 'qr')"
        )
    monkeypatch.setattr(main_mod, "engine", engine)
    try:
        main_mod._agregar_formato_codigo_conjunto()
        main_mod._agregar_formato_codigo_conjunto()  # idempotente
        assert "formato_codigo" in {
            columna["name"] for columna in inspect(engine).get_columns("conjuntos")
        }
        with engine.begin() as conn:
            formatos = dict(
                conn.execute(text("SELECT id, formato_codigo FROM conjuntos")).all()
            )
        assert formatos == {
            1: "qr",  # administrador activo más reciente (id 11)
            2: "barras",  # prefiere el administrador activo (id 21) sobre el inactivo
            3: "barras",  # sin administradores: valor por defecto
            4: "barras",  # empate entre administradores activos: id mayor (41)
            5: "qr",  # sin activos, conserva el administrador inactivo (id 50)
        }

        # Si administración cambia el formato después, un arranque posterior no
        # lo pisa con el valor viejo de users.formato_codigo.
        with engine.begin() as conn:
            conn.exec_driver_sql("UPDATE conjuntos SET formato_codigo = 'barras' WHERE id = 1")
        main_mod._agregar_formato_codigo_conjunto()
        with engine.begin() as conn:
            assert conn.execute(
                text("SELECT formato_codigo FROM conjuntos WHERE id = 1")
            ).scalar() == "barras"
    finally:
        engine.dispose()


def test_migracion_formato_sin_tabla_users_queda_barras(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'vie-formato-sin-users.db'}")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE conjuntos (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, "
            "code VARCHAR(40) NOT NULL)"
        )
        conn.exec_driver_sql("INSERT INTO conjuntos (id, name, code) VALUES (1, 'Viejo', 'viejo')")
    monkeypatch.setattr(main_mod, "engine", engine)
    try:
        main_mod._agregar_formato_codigo_conjunto()
        with engine.begin() as conn:
            assert conn.execute(text("SELECT formato_codigo FROM conjuntos")).scalar() == "barras"
    finally:
        engine.dispose()
