"""Vigencia y unicidad de los QR: timestamp firmado contra la vida del registro.

El estado en la base sigue siendo la autoridad del uso único. Estos tests
cubren lo que la firma aporta además: una emisión fuera de la vida del
registro, una fecha futura, un token alterado, la sal cruzada, otro conjunto
y los tokens emitidos antes de este cambio (mismo formato, sin versión).
"""
import uuid as uuid_mod
from datetime import datetime, timedelta, timezone

import pytest
from conftest import login
from itsdangerous import TimestampSigner

import app.security as security
from app.database import SessionLocal
from app.models import Conjunto, Package, User, Visit
from app.security import (
    SAL_PAQUETE,
    SAL_VISITA,
    decode_visit_token,
    sign_package,
    sign_visit,
    token_within_validity,
)
from app.utils import utcnow

PREFIJO = "qrs-"


@pytest.fixture(autouse=True)
def _limpiar_huellas():
    """La BD de pruebas es compartida: borra lo creado aquí y sus dependencias."""
    yield
    with SessionLocal() as db:
        db.query(Visit).filter(Visit.uuid.like(f"{PREFIJO}%")).delete(synchronize_session=False)
        db.query(Package).filter(Package.uuid.like(f"{PREFIJO}%")).delete(synchronize_session=False)
        ids_qrseg = [u.id for u in db.query(User).all() if (u.username or "").startswith("qrseg")]
        if ids_qrseg:
            db.query(User).filter(User.id.in_(ids_qrseg)).delete(synchronize_session=False)
        db.query(Conjunto).filter(Conjunto.code.like("qrseg%")).delete(synchronize_session=False)
        db.commit()


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _naive(momento: datetime) -> datetime:
    return momento.astimezone(timezone.utc).replace(tzinfo=None)


def _firmar(uuid: str, *, emitido: datetime, salt: str = SAL_VISITA) -> str:
    """Token con la marca de tiempo indicada: simula emisiones fuera de la vida del registro."""
    signer = TimestampSigner(security.SECRET, salt=salt)
    signer.get_timestamp = lambda: int(emitido.timestamp())
    return signer.sign(uuid.encode()).decode()


def _residente(db) -> User:
    return db.query(User).filter(User.username == "residente1").first()


def _crear_visita(*, created_at: datetime, expires_at: datetime, status: str = "pendiente") -> str:
    with SessionLocal() as db:
        residente = _residente(db)
        visit = Visit(
            conjunto_id=residente.conjunto_id,
            uuid=f"{PREFIJO}{uuid_mod.uuid4().hex}",
            visitor_name="Visita Seguridad QR",
            subject="prueba de vigencia",
            visitor_role="visitante",
            resident_id=residente.id,
            tower="1",
            apartment="101",
            status=status,
            created_at=created_at,
            expires_at=expires_at,
        )
        db.add(visit)
        db.commit()
        return visit.uuid


def _crear_paquete(*, created_at: datetime, status: str = "en_porteria") -> str:
    with SessionLocal() as db:
        residente = _residente(db)
        pkg = Package(
            conjunto_id=residente.conjunto_id,
            uuid=f"{PREFIJO}{uuid_mod.uuid4().hex}",
            resident_id=residente.id,
            description="paquete de prueba",
            status=status,
            tower="1",
            apartment="101",
            created_at=created_at,
        )
        db.add(pkg)
        db.commit()
        return pkg.uuid


def _crear_otro_conjunto() -> tuple[str, str]:
    """Registros con firma válida pero en un conjunto distinto al del guarda."""
    with SessionLocal() as db:
        base = _residente(db)
        conjunto_base = db.query(Conjunto).filter(Conjunto.id == base.conjunto_id).first()
        otro = Conjunto(
            organization_id=conjunto_base.organization_id,
            name=f"Conjunto QR Seguridad {uuid_mod.uuid4().hex[:6]}",
            code=f"qrseg{uuid_mod.uuid4().hex[:8]}",
        )
        db.add(otro)
        db.flush()
        residente = User(
            username=f"qrseg{uuid_mod.uuid4().hex[:8]}",
            password_hash="no-se-usa",
            nombres="Residente",
            apellidos="Otro Conjunto",
            role="residente",
            conjunto_id=otro.id,
            tower="9",
            apartment="901",
        )
        db.add(residente)
        db.flush()
        visit = Visit(
            conjunto_id=otro.id,
            uuid=f"{PREFIJO}{uuid_mod.uuid4().hex}",
            visitor_name="Visita Otro Conjunto",
            subject="prueba de tenencia",
            visitor_role="visitante",
            resident_id=residente.id,
            tower="9",
            apartment="901",
            created_at=utcnow(),
            expires_at=utcnow() + timedelta(hours=2),
        )
        pkg = Package(
            conjunto_id=otro.id,
            uuid=f"{PREFIJO}{uuid_mod.uuid4().hex}",
            resident_id=residente.id,
            description="paquete de otro conjunto",
            status="en_porteria",
            tower="9",
            apartment="901",
            created_at=utcnow(),
        )
        db.add_all([visit, pkg])
        db.commit()
        return visit.uuid, pkg.uuid


def test_token_fuera_de_la_vigencia_del_registro_se_rechaza(client):
    ahora = _ahora()

    # La visita venció hace una hora y el token se emitió media hora después.
    visit_uuid = _crear_visita(
        created_at=_naive(ahora - timedelta(hours=2)),
        expires_at=_naive(ahora - timedelta(hours=1)),
    )
    token_visita = _firmar(visit_uuid, emitido=ahora - timedelta(minutes=30))
    datos = decode_visit_token(token_visita)
    assert datos is not None
    assert not token_within_validity(
        datos,
        since=ahora - timedelta(hours=2),
        until=ahora - timedelta(hours=1),
    )

    # El paquete nació ahora y el token se firmó una hora antes de que existiera.
    pkg_uuid = _crear_paquete(created_at=_naive(ahora))
    token_paquete = _firmar(pkg_uuid, emitido=ahora - timedelta(hours=1), salt=SAL_PAQUETE)

    login(client, "guarda1")
    r = client.post("/api/scan", json={"token": token_visita, "action": "entrada"})
    assert r.status_code == 400
    assert "vigencia" in r.json()["detail"]

    r = client.post("/api/packages/scan", json={"token": token_paquete})
    assert r.status_code == 400
    assert "vigencia" in r.json()["detail"]


def test_token_con_fecha_futura_se_rechaza(client):
    ahora = _ahora()
    visit_uuid = _crear_visita(
        created_at=_naive(ahora),
        expires_at=_naive(ahora + timedelta(hours=2)),
    )
    pkg_uuid = _crear_paquete(created_at=_naive(ahora))

    token_visita = _firmar(visit_uuid, emitido=ahora + timedelta(minutes=10))
    token_paquete = _firmar(pkg_uuid, emitido=ahora + timedelta(minutes=10), salt=SAL_PAQUETE)

    login(client, "guarda1")
    r = client.post("/api/scan/qr", json={"token": token_visita, "action": "entrada"})
    assert r.status_code == 400
    assert "vigencia" in r.json()["detail"]

    r = client.post("/api/packages/scan", json={"token": token_paquete})
    assert r.status_code == 400
    assert "vigencia" in r.json()["detail"]


def test_margen_de_reloj_acepta_un_futuro_cercano(client):
    ahora = _ahora()
    visit_uuid = _crear_visita(
        created_at=_naive(ahora),
        expires_at=_naive(ahora + timedelta(hours=2)),
    )
    token = _firmar(visit_uuid, emitido=ahora + timedelta(minutes=2))

    login(client, "guarda1")
    r = client.post("/api/scan", json={"token": token, "action": "entrada"})
    assert r.status_code == 200, r.text
    assert r.json()["visit"]["status"] == "dentro"


def test_token_alterado_se_rechaza(client):
    ahora = _ahora()
    visit_uuid = _crear_visita(
        created_at=_naive(ahora),
        expires_at=_naive(ahora + timedelta(hours=2)),
    )
    pkg_uuid = _crear_paquete(created_at=_naive(ahora))
    token_visita = sign_visit(visit_uuid)
    token_paquete = sign_package(pkg_uuid)

    def alterado(token: str) -> str:
        return token[:2] + ("X" if token[2] != "X" else "Y") + token[3:]

    login(client, "guarda1")
    r = client.post("/api/scan", json={"token": alterado(token_visita), "action": "entrada"})
    assert r.status_code == 400
    assert "alterado" in r.json()["detail"]

    r = client.post("/api/packages/scan", json={"token": alterado(token_paquete)})
    assert r.status_code == 400
    assert "alterado" in r.json()["detail"]


def test_sal_cruzada_entre_visita_y_paquete_se_rechaza(client):
    ahora = _ahora()
    visit_uuid = _crear_visita(
        created_at=_naive(ahora),
        expires_at=_naive(ahora + timedelta(hours=2)),
    )
    pkg_uuid = _crear_paquete(created_at=_naive(ahora))

    visita_como_paquete = sign_visit(pkg_uuid)
    paquete_como_visita = sign_package(visit_uuid)

    login(client, "guarda1")
    r = client.post("/api/scan", json={"token": paquete_como_visita, "action": "entrada"})
    assert r.status_code == 400

    r = client.post("/api/packages/scan", json={"token": visita_como_paquete})
    assert r.status_code == 400

    r = client.post("/api/scan/qr", json={"token": visita_como_paquete, "action": "entrada"})
    assert r.status_code == 400

    r = client.post("/api/scan/qr", json={"token": paquete_como_visita, "action": "entrada"})
    assert r.status_code == 400

    r = client.post(f"/api/packages/{pkg_uuid}/entregar", json={"token": paquete_como_visita})
    assert r.status_code == 400


def test_token_de_otro_paquete_no_entrega(client):
    ahora = _ahora()
    pkg_a = _crear_paquete(created_at=_naive(ahora))
    pkg_b = _crear_paquete(created_at=_naive(ahora))
    token_a = sign_package(pkg_a)

    login(client, "guarda1")
    r = client.post(f"/api/packages/{pkg_b}/entregar", json={"token": token_a})
    assert r.status_code == 400
    with SessionLocal() as db:
        assert db.query(Package).filter(Package.uuid == pkg_b).first().status == "en_porteria"


def test_token_de_otro_conjunto_se_rechaza(client):
    visit_uuid, pkg_uuid = _crear_otro_conjunto()
    token_visita = sign_visit(visit_uuid)
    token_paquete = sign_package(pkg_uuid)

    login(client, "guarda1")
    r = client.post("/api/scan", json={"token": token_visita, "action": "entrada"})
    assert r.status_code == 400

    r = client.post("/api/packages/scan", json={"token": token_paquete})
    assert r.status_code == 400

    r = client.post("/api/scan/qr", json={"token": token_visita, "action": "entrada"})
    assert r.status_code == 400


def test_reutilizacion_tras_finalizar_la_visita(client):
    ahora = _ahora()
    visit_uuid = _crear_visita(
        created_at=_naive(ahora),
        expires_at=_naive(ahora + timedelta(hours=2)),
    )
    token = sign_visit(visit_uuid)

    login(client, "guarda1")
    assert client.post("/api/scan", json={"token": token, "action": "entrada"}).status_code == 200
    assert client.post("/api/scan", json={"token": token, "action": "salida"}).status_code == 200

    for accion in ("entrada", "salida"):
        r = client.post("/api/scan", json={"token": token, "action": accion})
        assert r.status_code == 400
        assert "finalizada" in r.json()["detail"]


def test_reutilizacion_tras_entregar_el_paquete(client):
    ahora = _ahora()
    pkg_uuid = _crear_paquete(created_at=_naive(ahora))
    token = sign_package(pkg_uuid)

    login(client, "guarda1")
    r = client.post("/api/packages/scan", json={"token": token})
    assert r.status_code == 200, r.text

    r = client.post(f"/api/packages/{pkg_uuid}/entregar", json={"token": token})
    assert r.status_code == 200, r.text
    assert r.json()["package"]["metodo_entrega"] == "qr"

    r = client.post("/api/packages/scan", json={"token": token})
    assert r.status_code == 400
    assert "entregado" in r.json()["detail"]

    r = client.post(f"/api/packages/{pkg_uuid}/entregar", json={"token": token})
    assert r.status_code == 400

    r = client.post("/api/scan/qr", json={"token": token, "action": "entrada"})
    assert r.status_code == 400


def test_token_legado_sin_version_sigue_aceptado(client):
    """Los tokens anteriores a este cambio tienen el mismo formato: uuid + timestamp + firma."""
    ahora = _ahora()
    visit_uuid = _crear_visita(
        created_at=_naive(ahora - timedelta(days=2)),
        expires_at=_naive(ahora + timedelta(hours=2)),
    )
    token_visita = _firmar(visit_uuid, emitido=ahora - timedelta(days=2) + timedelta(seconds=5))
    assert token_visita.count(".") == 2  # uuid.timestamp.firma, sin prefijo de versión

    pkg_uuid = _crear_paquete(created_at=_naive(ahora - timedelta(days=90)))
    token_paquete = _firmar(
        pkg_uuid,
        emitido=ahora - timedelta(days=89),
        salt=SAL_PAQUETE,
    )

    login(client, "guarda1")
    r = client.post("/api/scan", json={"token": token_visita, "action": "entrada"})
    assert r.status_code == 200, r.text

    r = client.post("/api/packages/scan", json={"token": token_paquete})
    assert r.status_code == 200, r.text
    assert r.json()["package"]["uuid"] == pkg_uuid
