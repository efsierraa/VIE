from datetime import timedelta
from uuid import uuid4

from tests.conftest import login


def _visita(db, estado="finalizada", dias=400):
    from app.models import User, Visit
    from app.utils import utcnow

    ahora = utcnow()
    v = Visit(
        conjunto_id=db.get(User, 1).conjunto_id,
        uuid=str(uuid4()),
        short_code=None,
        visitor_name="Visita Vieja",
        visitor_nombres="Visita",
        visitor_apellidos="Vieja",
        subject="prueba retención",
        visitor_role="visitante",
        resident_id=1,
        tower="1",
        apartment="101",
        status=estado,
        created_at=ahora - timedelta(days=dias),
        expires_at=ahora - timedelta(days=dias - 1),
        entry_at=ahora - timedelta(days=dias),
        exit_at=ahora - timedelta(days=dias) + timedelta(hours=1),
    )
    db.add(v)
    db.commit()
    return v.uuid


def test_purga_solo_terminal_antigua(client):
    from app.database import SessionLocal
    from app.models import Visit
    from app.routers.api import purgar_visitas_antiguas

    login(client, "admin1")
    with SessionLocal() as db:
        uuid_vieja = _visita(db, "finalizada", 400)
        uuid_cancel = _visita(db, "cancelada", 500)
        uuid_reciente = _visita(db, "finalizada", 10)
        uuid_dentro = _visita(db, "dentro", 400)
        n = purgar_visitas_antiguas(db, meses=12)
        assert n >= 2
        assert db.query(Visit).filter(Visit.uuid == uuid_vieja).first() is None
        assert db.query(Visit).filter(Visit.uuid == uuid_cancel).first() is None
        assert db.query(Visit).filter(Visit.uuid == uuid_reciente).first() is not None
        assert db.query(Visit).filter(Visit.uuid == uuid_dentro).first() is not None


def test_endpoint_manual_requiere_admin(client):
    from tests.conftest import login as _login

    # sin sesión -> 401
    r = client.post("/api/admin/retencion/ejecutar")
    assert r.status_code == 401
    _login(client, "admin1")
    r2 = client.post("/api/admin/retencion/ejecutar")
    assert r2.status_code == 200
    assert "purgadas" in r2.json()


def test_purga_paquetes_terminales_antiguos():
    from app.database import SessionLocal
    from app.models import Package, PackageDocumentCheck, User
    from app.routers.api import purgar_paquetes_antiguos
    from app.utils import utcnow

    with SessionLocal() as db:
        residente = db.query(User).filter(User.username == "residente1").first()

        def crear(estado, dias):
            p = Package(
                conjunto_id=residente.conjunto_id,
                uuid=str(uuid4()),
                short_code=None,
                resident_id=residente.id,
                description=f"paquete {estado} {dias}",
                status=estado,
                created_at=utcnow() - timedelta(days=dias),
                tower="1",
                apartment="101",
            )
            db.add(p)
            db.commit()
            return p.uuid

        viejo = crear("entregado", 400)
        pkg_viejo = db.query(Package).filter(Package.uuid == viejo).first()
        db.add(
            PackageDocumentCheck(
                conjunto_id=pkg_viejo.conjunto_id,
                package_id=pkg_viejo.id,
                package_uuid=pkg_viejo.uuid,
                verifier_id=residente.id,
                formato="pdf417",
                coincide=True,
            )
        )
        db.commit()
        cancelado = crear("cancelado", 500)
        reciente = crear("entregado", 10)
        pendiente = crear("en_porteria", 400)

        n = purgar_paquetes_antiguos(db, meses=12)
        assert n >= 2
        assert db.query(Package).filter(Package.uuid == viejo).first() is None
        assert db.query(Package).filter(Package.uuid == cancelado).first() is None
        assert db.query(Package).filter(Package.uuid == reciente).first() is not None
        assert db.query(Package).filter(Package.uuid == pendiente).first() is not None
        assert (
            db.query(PackageDocumentCheck)
            .filter(PackageDocumentCheck.package_uuid == viejo)
            .count()
            == 0
        )
