"""Celular del destinatario en paquetes de no registrados (#98).

Registrar o editar un paquete de tercero exige un móvil que sirva para
WhatsApp: es el canal del QR de reclamo. Los paquetes históricos sin celular
siguen reclamables y se completan al editarlos.
"""
from uuid import uuid4

import pytest

from conftest import login

from app.database import SessionLocal
from app.models import EditLog, Package, User

FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="

_creados: list[str] = []


@pytest.fixture(autouse=True)
def _limpiar_creados():
    _creados.clear()
    yield
    with SessionLocal() as db:
        if _creados:
            db.query(EditLog).filter(EditLog.entity_uuid.in_(_creados)).delete(synchronize_session=False)
            db.query(Package).filter(Package.uuid.in_(_creados)).delete(synchronize_session=False)
            db.commit()


def _post_manual(client, celular: str | None = None, **extra):
    payload = {
        "nombres": "Celular",
        "apellidos": "Paquete",
        "tower": "4",
        "apartment": "1005",
        "photo_b64": FOTO,
    }
    if celular is not None:
        payload["celular"] = celular
    payload.update(extra)
    r = client.post("/api/packages/manual", json=payload)
    if r.status_code == 200:
        _creados.append(r.json()["package"]["uuid"])
    return r


def _paquete_legado() -> str:
    """Fila anterior a la regla: tercero en portería y sin celular."""
    with SessionLocal() as db:
        guarda = db.query(User).filter(User.username == "guarda1").first()
        pkg = Package(
            conjunto_id=guarda.conjunto_id,
            uuid=f"pkg-{uuid4().hex}",
            short_code="LC" + uuid4().hex[:4].upper(),
            resident_id=guarda.id,
            nombre_tercero="Legado Sin Celular",
            tercero_nombres="Legado",
            tercero_apellidos="Sin Celular",
            tercero=True,
            status="en_porteria",
            tower="8",
            apartment="801",
            description="paquete anterior a la regla",
        )
        db.add(pkg)
        db.commit()
        uuid = pkg.uuid
    _creados.append(uuid)
    return uuid


def test_registro_sin_celular_rechazado(client):
    login(client, "guarda1")
    r = _post_manual(client)
    assert r.status_code == 400
    detalle = r.json()["detail"]
    assert "celular del destinatario" in detalle
    assert "móvil con WhatsApp" in detalle


def test_registro_con_fijo_rechazado(client):
    login(client, "guarda1")
    r = _post_manual(client, "601 555 0000")
    assert r.status_code == 400
    assert "móvil con WhatsApp" in r.json()["detail"]


@pytest.mark.parametrize("celular", ["123", "sin-numero", "   "])
def test_registro_con_formato_invalido_rechazado(client, celular):
    login(client, "guarda1")
    r = _post_manual(client, celular)
    assert r.status_code == 400
    assert "móvil con WhatsApp" in r.json()["detail"]


def test_registro_normaliza_movil_colombiano(client):
    login(client, "guarda1")
    r = _post_manual(client, "311 222 3344")
    assert r.status_code == 200, r.json()
    pkg = r.json()["package"]
    assert pkg["tercero_celular"] == "573112223344"
    assert pkg["short_code"]  # el QR de reclamo sigue naciendo con el paquete


def test_edicion_no_permite_borrar_celular(client):
    login(client, "guarda1")
    pkg = _post_manual(client, "311 222 3344").json()["package"]
    base = {"nombres": "Celular", "apellidos": "Paquete", "tower": "4", "apartment": "1005"}

    for cambio in ({"celular": ""}, {}):
        r = client.patch(f"/api/packages/{pkg['uuid']}/editar", json={**base, **cambio})
        assert r.status_code == 400
        assert "móvil con WhatsApp" in r.json()["detail"]

    with SessionLocal() as db:
        assert db.query(Package).filter(Package.uuid == pkg["uuid"]).first().tercero_celular == "573112223344"

    r = client.patch(
        f"/api/packages/{pkg['uuid']}/editar",
        json={**base, "celular": "300 555 7788"},
    )
    assert r.status_code == 200
    assert r.json()["package"]["tercero_celular"] == "573005557788"


def test_paquete_legado_sin_celular_sigue_reclamable(client):
    login(client, "guarda1")
    uuid = _paquete_legado()

    r = client.get(f"/api/packages/{uuid}/pass")
    assert r.status_code == 200
    assert r.json()["package"]["tercero_celular"] is None
    assert r.json()["qr_data_uri"].startswith("data:image/png")
    token = r.json()["token"]

    r = client.post("/api/packages/scan", json={"token": token})
    assert r.status_code == 200
    assert r.json()["package"]["uuid"] == uuid

    r = client.post(f"/api/packages/{uuid}/entregar", json={ "foto_documento_b64": FOTO,"cedula": "99887766"})
    assert r.status_code == 200
    assert r.json()["package"]["metodo_entrega"] == "busqueda"
    assert r.json()["package"]["cedula_tercero"] == "99887766"


def test_paquete_legado_completa_celular_al_editar(client):
    login(client, "guarda1")
    uuid = _paquete_legado()

    r = client.patch(
        f"/api/packages/{uuid}/editar",
        json={
            "nombres": "Legado",
            "apellidos": "Sin Celular",
            "tower": "8",
            "apartment": "801",
            "celular": "300 555 7788",
        },
    )
    assert r.status_code == 200, r.json()
    assert r.json()["package"]["tercero_celular"] == "573005557788"
