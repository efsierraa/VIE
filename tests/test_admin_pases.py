"""Reemisión del pase desde el historial de administración (issue #94).

Administración puede volver a mostrar el QR de una visita pendiente o dentro y
el de reclamo de un paquete en portería, incluso si es de un residente. El
historial ofrece «Ver QR» solo en esos estados y abre una sola tarjeta para
compartir por WhatsApp o descargar.
"""
import re
import uuid as uuid_mod
from datetime import timedelta

import pytest

from conftest import login

from app.database import SessionLocal
from app.models import Package, User, Visit
from app.utils import utcnow

PREFIJO = "q94-"
MARCA = "Q94ADM"


@pytest.fixture(autouse=True)
def _limpiar_huellas():
    """La BD de pruebas es compartida: borra lo creado aquí."""
    yield
    with SessionLocal() as db:
        db.query(Visit).filter(Visit.uuid.like(f"{PREFIJO}%")).delete(synchronize_session=False)
        db.query(Package).filter(Package.uuid.like(f"{PREFIJO}%")).delete(synchronize_session=False)
        db.commit()


def _residente(db) -> User:
    return db.query(User).filter(User.username == "residente1").first()


def _codigo() -> str:
    return "Q94" + uuid_mod.uuid4().hex[:5].upper()


def _crear_visita(*, nombre: str, status: str) -> str:
    with SessionLocal() as db:
        residente = _residente(db)
        visit = Visit(
            conjunto_id=residente.conjunto_id,
            uuid=f"{PREFIJO}{uuid_mod.uuid4().hex}",
            short_code=_codigo(),
            visitor_name=nombre,
            subject="prueba de pase desde el historial",
            visitor_role="visitante",
            resident_id=residente.id,
            tower="1",
            apartment="101",
            status=status,
            created_at=utcnow() - timedelta(minutes=5),
            expires_at=utcnow() + timedelta(hours=4),
            entry_at=utcnow() - timedelta(minutes=4) if status != "pendiente" else None,
        )
        db.add(visit)
        db.commit()
        return visit.uuid


def _crear_paquete(*, descripcion: str, status: str, tercero: bool = False) -> str:
    with SessionLocal() as db:
        residente = _residente(db)
        pkg = Package(
            conjunto_id=residente.conjunto_id,
            uuid=f"{PREFIJO}{uuid_mod.uuid4().hex}",
            short_code=_codigo(),
            resident_id=residente.id,
            description=descripcion,
            status=status,
            tower="1",
            apartment="101",
            tercero=tercero,
            nombre_tercero="Tercero Q94" if tercero else None,
            created_at=utcnow(),
        )
        db.add(pkg)
        db.commit()
        return pkg.uuid


def _fila(page: str, marca: str) -> str:
    for fila in re.findall(r"<tr[^>]*>.*?</tr>", page, re.S):
        if marca in fila:
            return fila
    raise AssertionError(f"no se encontró la fila de {marca}")


def test_admin_reemite_pase_de_visita_pendiente_y_dentro(client):
    pendiente = _crear_visita(nombre="Visita Pendiente Q94", status="pendiente")
    dentro = _crear_visita(nombre="Visita Dentro Q94", status="dentro")

    login(client, "admin1")
    for visita_uuid, status in ((pendiente, "pendiente"), (dentro, "dentro")):
        r = client.get(f"/api/visits/{visita_uuid}/pass")
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["visit"]["uuid"] == visita_uuid
        assert j["visit"]["status"] == status
        assert j["qr_data_uri"].startswith("data:image/png")
        assert j["token"]


def test_admin_reemite_qr_de_paquete_en_porteria(client):
    residente = _crear_paquete(descripcion="Paquete de residente Q94", status="en_porteria")
    tercero = _crear_paquete(descripcion="Paquete de tercero Q94", status="en_porteria", tercero=True)

    login(client, "admin1")
    for paquete_uuid in (residente, tercero):
        r = client.get(f"/api/packages/{paquete_uuid}/pass")
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["package"]["uuid"] == paquete_uuid
        assert j["qr_data_uri"].startswith("data:image/png")


def test_guarda_no_reemite_qr_de_paquete_de_residente(client):
    residente = _crear_paquete(descripcion="Paquete de residente Q94", status="en_porteria")
    tercero = _crear_paquete(descripcion="Paquete de tercero Q94", status="en_porteria", tercero=True)

    login(client, "guarda1")
    r = client.get(f"/api/packages/{residente}/pass")
    assert r.status_code == 403
    r = client.get(f"/api/packages/{tercero}/pass")
    assert r.status_code == 200, r.text


def test_historial_muestra_ver_qr_solo_en_estados_permitidos(client):
    visitas = {
        status: _crear_visita(nombre=f"{MARCA} visita {status}", status=status)
        for status in ("pendiente", "dentro", "finalizada", "cancelada")
    }
    paquetes = {
        status: _crear_paquete(descripcion=f"{MARCA} paquete {status}", status=status)
        for status in ("en_porteria", "entregado", "disputa")
    }
    tercero = _crear_paquete(descripcion=f"{MARCA} paquete tercero", status="en_porteria", tercero=True)

    login(client, "admin1")
    page = client.get(f"/admin/historial?tipo=ambos&q={MARCA}").text

    for status in ("pendiente", "dentro"):
        fila = _fila(page, f"{MARCA} visita {status}")
        assert f'data-verqr-hist-visita="{visitas[status]}"' in fila
    for status in ("finalizada", "cancelada"):
        fila = _fila(page, f"{MARCA} visita {status}")
        assert f'data-verqr-hist-visita="{visitas[status]}"' not in fila

    fila_porteria = _fila(page, f"{MARCA} paquete en_porteria")
    assert f'data-verqr-hist-paquete="{paquetes["en_porteria"]}"' in fila_porteria
    for status in ("entregado", "disputa"):
        fila = _fila(page, f"{MARCA} paquete {status}")
        assert f'data-verqr-hist-paquete="{paquetes[status]}"' not in fila
    fila_tercero = _fila(page, f"{MARCA} paquete tercero")
    assert f'data-verqr-hist-paquete="{tercero}"' in fila_tercero


def test_tarjeta_de_pase_es_una_sola_y_sin_depender_del_celular(client):
    for status in ("pendiente", "dentro"):
        _crear_visita(nombre=f"{MARCA} visita {status}", status=status)
    _crear_paquete(descripcion=f"{MARCA} paquete en_porteria", status="en_porteria")

    login(client, "admin1")
    page = client.get(f"/admin/historial?tipo=ambos&q={MARCA}").text
    assert page.count('id="pase-historial-card"') == 1
    assert page.count('id="pase-historial-wa"') == 1
    assert '<button id="pase-historial-wa" type="button" class="secundario">Compartir pase</button>' in page
    assert 'id="pase-historial-descargar"' in page
    assert 'id="pase-historial-copiar"' in page
    assert 'id="pase-historial-tercero"' in page

    js = open("app/static/js/admin_historial.js", encoding="utf-8").read()
    bloque = js[js.index("paseHistorialCard"):]
    assert "configurarAccionesPase(" in bloque  # reutiliza la lógica unificada de app.js
    assert "irAlResultado(" in bloque
    assert "celular" not in bloque.lower()  # el botón no se condiciona al celular
