"""Estado efectivo `vencida` para pases de visita expirados (issue #463)."""
import re
from datetime import timedelta
from uuid import uuid4

import pytest

from conftest import login

from app.database import SessionLocal
from app.models import (
    DocumentEvidencePhoto,
    User,
    Visit,
    estado_efectivo_visita,
    filtro_estado_visita,
)
from app.routers import api as api_module
from app.utils import utcnow

PREFIJO = "pv-"
MARCA = "PVTEST"


def _crear_visita_db(
    *,
    nombre=f"{MARCA} vencida",
    status="pendiente",
    expires_delta=timedelta(hours=-1),
    created_delta=timedelta(hours=-3),
    entry_at=None,
    manual=False,
    con_foto=False,
):
    with SessionLocal() as db:
        residente = db.query(User).filter(User.username == "residente1").one()
        visit = Visit(
            conjunto_id=residente.conjunto_id,
            uuid=f"{PREFIJO}{uuid4().hex}",
            short_code=f"P{uuid4().hex[:5].upper()}",
            visitor_name=nombre,
            visitor_nombres=nombre,
            visitor_apellidos="Prueba",
            subject="prueba de pase vencido",
            visitor_role="visitante",
            visitor_celular="3001234567",
            resident_id=residente.id,
            tower="1",
            apartment="101",
            status=status,
            manual=manual,
            created_at=utcnow() + created_delta,
            expires_at=utcnow() + expires_delta,
            entry_at=entry_at,
        )
        db.add(visit)
        db.flush()
        if con_foto:
            db.add(
                DocumentEvidencePhoto(
                    conjunto_id=residente.conjunto_id,
                    entity_type="visita",
                    entity_uuid=visit.uuid,
                    image=b"foto-cifrada-de-prueba",
                    mime="image/jpeg",
                    expires_at=visit.expires_at + timedelta(days=365),
                )
            )
        db.commit()
        return visit.uuid


@pytest.fixture(autouse=True)
def limpiar_visitas_pvtest():
    yield
    with SessionLocal() as db:
        uuids = [
            v.uuid
            for v in db.query(Visit).filter(Visit.uuid.like(f"{PREFIJO}%")).all()
        ]
        if uuids:
            db.query(DocumentEvidencePhoto).filter(
                DocumentEvidencePhoto.entity_type == "visita",
                DocumentEvidencePhoto.entity_uuid.in_(uuids),
            ).delete(synchronize_session=False)
            db.query(Visit).filter(Visit.uuid.in_(uuids)).delete(
                synchronize_session=False
            )
            db.commit()


def test_estado_efectivo_respeta_el_limite_exacto():
    ahora = utcnow()
    assert estado_efectivo_visita("pendiente", ahora, ahora) == "vencida"
    assert estado_efectivo_visita("pendiente", ahora + timedelta(seconds=1), ahora) == "pendiente"
    assert estado_efectivo_visita("dentro", ahora - timedelta(hours=1), ahora) == "dentro"
    assert estado_efectivo_visita("finalizada", ahora - timedelta(hours=1), ahora) == "finalizada"
    assert estado_efectivo_visita("cancelada", ahora - timedelta(hours=1), ahora) == "cancelada"


def test_filtro_sql_respeta_limite_exacto():
    ahora = utcnow()
    uuid_exacta = _crear_visita_db(
        nombre=f"{MARCA} Filtro Exacta",
        expires_delta=timedelta(hours=4),
    )
    uuid_futura = _crear_visita_db(
        nombre=f"{MARCA} Filtro Futura",
        expires_delta=timedelta(hours=8),
    )
    with SessionLocal() as db:
        exacta = db.query(Visit).filter(Visit.uuid == uuid_exacta).one()
        exacta.expires_at = ahora
        db.commit()
        base = db.query(Visit).filter(Visit.uuid.in_([uuid_exacta, uuid_futura]))
        vencidas = [v.uuid for v in filtro_estado_visita(base, "vencida", ahora=ahora).all()]
        pendientes = [v.uuid for v in filtro_estado_visita(base, "pendiente", ahora=ahora).all()]
    assert vencidas == [uuid_exacta]
    assert pendientes == [uuid_futura]
    with SessionLocal() as db:
        with pytest.raises(ValueError):
            filtro_estado_visita(db.query(Visit), "en_porteria", ahora=ahora)


def _fila(page: str, marca: str) -> str:
    for fila in re.findall(r"<tr[^>]*>.*?</tr>", page, re.S):
        if marca in fila:
            return fila
    raise AssertionError(f"no se encontró la fila de {marca}")


def test_residente_ve_vencida_y_sin_acciones_de_pase(client):
    uuid_vencida = _crear_visita_db(nombre=f"{MARCA} Residente Vencida")
    uuid_vigente = _crear_visita_db(
        nombre=f"{MARCA} Residente Vigente",
        expires_delta=timedelta(hours=4),
    )

    login(client, "residente1")
    page = client.get("/residente").text

    fila = _fila(page, f"{MARCA} Residente Vencida")
    assert "status-vencida" in fila
    assert ">vencida<" in fila
    assert f'data-verqr="{uuid_vencida}"' not in fila
    assert f'data-cancel="{uuid_vencida}"' not in fila
    assert f"/api/visits/{uuid_vencida}/pass/imagen" not in fila
    assert '<td data-etiqueta="Acciones"></td>' in fila
    assert 'data-status="vencida"' in fila
    assert 'data-estado-persistido="pendiente"' in fila

    fila_vigente = _fila(page, f"{MARCA} Residente Vigente")
    assert "status-pendiente" in fila_vigente
    assert f'data-verqr="{uuid_vigente}"' in fila_vigente
    assert f'data-cancel="{uuid_vigente}"' in fila_vigente
    assert f"/api/visits/{uuid_vigente}/pass/imagen" in fila_vigente


def test_api_mine_expone_estado_efectivo_sin_cambiar_status(client):
    uuid_vencida = _crear_visita_db(nombre=f"{MARCA} Mine Vencida")
    login(client, "residente1")
    r = client.get("/api/visits/mine")
    assert r.status_code == 200
    visita = next(v for v in r.json()["visits"] if v["uuid"] == uuid_vencida)
    assert visita["status"] == "pendiente"
    assert visita["estado_efectivo"] == "vencida"

    with SessionLocal() as db:
        assert db.query(Visit).filter(Visit.uuid == uuid_vencida).one().status == "pendiente"


def test_api_y_escaneo_rechazan_pase_vencido_con_pase_expirado(client, monkeypatch):
    uuid_vencida = _crear_visita_db(nombre=f"{MARCA} API Vencida")
    with SessionLocal() as db:
        visita = db.query(Visit).filter(Visit.uuid == uuid_vencida).one()
        codigo = visita.short_code
        visita.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()

    login(client, "residente1")
    for r in (
        client.get(f"/api/visits/{uuid_vencida}/pass"),
        client.get(f"/api/visits/{uuid_vencida}/pass/imagen"),
        client.patch(f"/api/visits/{uuid_vencida}/contacto", json={"visitor_celular": "300 765 4321"}),
        client.post(f"/api/visits/{uuid_vencida}/enviar-correo"),
        client.post(f"/api/visits/{uuid_vencida}/cancel"),
    ):
        assert r.status_code == 400, r.text
        assert "expirado" in r.json()["detail"].lower()

    login(client, "guarda1")
    r = client.post("/api/scan", json={"code": codigo, "action": "entrada"})
    assert r.status_code == 400
    assert "expirado" in r.json()["detail"].lower()

    # En el instante exacto del vencimiento el escaneo también rechaza.
    with SessionLocal() as db:
        visita = db.query(Visit).filter(Visit.uuid == uuid_vencida).one()
        instante = utcnow()
        visita.expires_at = instante
        db.commit()
    monkeypatch.setattr(api_module, "utcnow", lambda: instante)
    r = client.post("/api/scan", json={"code": codigo, "action": "entrada"})
    assert r.status_code == 400
    assert "expirado" in r.json()["detail"].lower()


def test_no_se_puede_editar_visita_manual_vencida(client):
    uuid_vencida = _crear_visita_db(
        nombre=f"{MARCA} Manual Vencida",
        manual=True,
    )
    login(client, "admin1")
    r = client.patch(
        f"/api/visits/{uuid_vencida}/editar",
        json={
            "visitor_nombres": "Otro",
            "visitor_apellidos": "Nombre",
            "subject": "cambio",
            "visitor_role": "visitante",
            "tower": "1",
            "apartment": "101",
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 400
    assert "expirado" in r.json()["detail"].lower()

    page = client.get("/admin/historial?tipo=ingresos&q=" + MARCA).text
    fila = _fila(page, f"{MARCA} Manual Vencida")
    assert "status-vencida" in fila
    assert f'data-editar-visita="{uuid_vencida}"' not in fila


def test_admin_historial_filtra_vencida_y_excluye_de_pendiente(client):
    uuid_vencida = _crear_visita_db(nombre=f"{MARCA} Historial Vencida")
    uuid_vigente = _crear_visita_db(
        nombre=f"{MARCA} Historial Vigente",
        expires_delta=timedelta(hours=4),
    )
    login(client, "admin1")

    page_vencida = client.get(
        f"/admin/historial?tipo=ingresos&estado=vencida&q={MARCA}"
    ).text
    assert f"{MARCA} Historial Vencida" in page_vencida
    assert f"{MARCA} Historial Vigente" not in page_vencida
    assert 'value="vencida"' in client.get("/admin/historial").text

    page_pendiente = client.get(
        f"/admin/historial?tipo=ingresos&estado=pendiente&q={MARCA}"
    ).text
    assert f"{MARCA} Historial Vigente" in page_pendiente
    assert f"{MARCA} Historial Vencida" not in page_pendiente

    fila = _fila(page_vencida, f"{MARCA} Historial Vencida")
    assert "status-vencida" in fila
    assert f'data-verqr-hist-visita="{uuid_vencida}"' not in fila
    fila_vigente = _fila(page_pendiente, f"{MARCA} Historial Vigente")
    assert f'data-verqr-hist-visita="{uuid_vigente}"' in fila_vigente


def test_dashboard_no_cuenta_pendientes_vencidas(client):
    login(client, "admin1")

    def contar_pendientes() -> int:
        page = client.get("/admin").text
        match = re.search(
            r'href="/admin/historial\?tipo=ingresos&estado=pendiente"><strong>(\d+)</strong>',
            page,
        )
        assert match
        return int(match.group(1))

    antes = contar_pendientes()
    _crear_visita_db(nombre=f"{MARCA} Dashboard Vencida")
    assert contar_pendientes() == antes
    _crear_visita_db(
        nombre=f"{MARCA} Dashboard Vigente",
        expires_delta=timedelta(hours=4),
    )
    assert contar_pendientes() == antes + 1


def test_retencion_purga_pendientes_vencidas_y_sus_fotos(client):
    uuid_vieja = _crear_visita_db(
        nombre=f"{MARCA} Retencion Vieja",
        created_delta=timedelta(days=-400),
        expires_delta=timedelta(days=-390),
        con_foto=True,
    )
    uuid_reciente = _crear_visita_db(
        nombre=f"{MARCA} Retencion Reciente",
        created_delta=timedelta(days=-60),
        expires_delta=timedelta(days=-50),
    )
    uuid_dentro = _crear_visita_db(
        nombre=f"{MARCA} Retencion Dentro",
        status="dentro",
        created_delta=timedelta(days=-400),
        expires_delta=timedelta(days=-390),
        entry_at=utcnow() - timedelta(days=400),
    )
    uuid_vigente = _crear_visita_db(
        nombre=f"{MARCA} Retencion Vigente",
        created_delta=timedelta(days=-400),
        expires_delta=timedelta(days=30),
    )

    login(client, "admin1")
    r = client.post("/api/admin/retencion/ejecutar")
    assert r.status_code == 200

    with SessionLocal() as db:
        assert db.query(Visit).filter(Visit.uuid == uuid_vieja).first() is None
        assert (
            db.query(DocumentEvidencePhoto)
            .filter(DocumentEvidencePhoto.entity_uuid == uuid_vieja)
            .count()
            == 0
        )
        assert db.query(Visit).filter(Visit.uuid == uuid_reciente).first() is not None
        assert db.query(Visit).filter(Visit.uuid == uuid_dentro).first() is not None
        assert db.query(Visit).filter(Visit.uuid == uuid_vigente).first() is not None
