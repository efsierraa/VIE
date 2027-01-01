"""Servidor local aislado para las pruebas E2E de VIE.

Fuerza SQLite bajo `ignored/`, vacía las variables de notificaciones y crea un
administrador de prueba. No lee `.env` ni usa la base de producción.
"""

import argparse
import atexit
import os
import sys
import tempfile
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
DB_DIR = Path("ignored")
DB_DIR.mkdir(parents=True, exist_ok=True)
fd, db_path = tempfile.mkstemp(prefix="e2e-vie-", suffix=".db", dir=DB_DIR)
os.close(fd)
DB_FILE = Path(db_path)
DB_FILE.unlink(missing_ok=True)
atexit.register(lambda: DB_FILE.unlink(missing_ok=True))

os.environ["VIE_DATABASE_URL"] = f"sqlite:///{DB_FILE.as_posix()}"
os.environ["VIE_SECRET"] = "e2e-secret-vie"
os.environ["VIE_ENFORCE_ADMIN_2FA"] = "0"
os.environ["VIE_RATE_LIMIT"] = "0"
os.environ["VIE_COOKIE_SECURE"] = "0"
for variable in (
    "VIE_SMTP_HOST",
    "VIE_SMTP_PORT",
    "VIE_SMTP_USER",
    "VIE_SMTP_PASSWORD",
    "VIE_SMTP_FROM",
    "VIE_WHATSAPP_SID",
    "VIE_WHATSAPP_TOKEN",
    "VIE_WHATSAPP_FROM",
    "VIE_CREDENTIALS_KEY",
    "VIE_AGENTE_API_KEY",
    "VIE_WIKI_DIR",
    "VIE_WIKI_REMOTE",
    "VIE_WIKI_TOKEN",
):
    os.environ[variable] = ""

import uvicorn

from app.auth import hash_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Conjunto, Organization, Suscripcion, User, Visit
from app.routers.api import new_short_code
from app.utils import utcnow

PASSWORD = os.environ.get("VIE_E2E_ADMIN_PASSWORD") or "clave-e2e-123"
PASSWORD_GUARDA = os.environ.get("VIE_E2E_GUARDA_PASSWORD") or PASSWORD
PASSWORD_RESIDENTE = os.environ.get("VIE_E2E_RESIDENTE_PASSWORD") or PASSWORD


def preparar_datos() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        org = Organization(name="Organización E2E")
        db.add(org)
        db.flush()
        conjunto = Conjunto(
            organization_id=org.id,
            name="Conjunto E2E",
            code="e2e",
            pais="CO",
            active=True,
            usa_torre=True,
            etiqueta_torre="Bloque",
            etiqueta_apartamento="Departamento",
        )
        db.add(conjunto)
        db.flush()
        admin = User(
            username="e2e_admin",
            password_hash=hash_password(PASSWORD),
            nombres="Admin",
            apellidos="E2E",
            role="admin",
            conjunto_id=conjunto.id,
            active=True,
            developer_mode=True,
        )
        guarda = User(
            username="e2e_guarda",
            password_hash=hash_password(PASSWORD_GUARDA),
            nombres="Guarda",
            apellidos="E2E",
            role="guarda",
            conjunto_id=conjunto.id,
            active=True,
        )
        residente = User(
            username="e2e_residente",
            password_hash=hash_password(PASSWORD_RESIDENTE),
            nombres="Residente",
            apellidos="E2E",
            role="residente",
            conjunto_id=conjunto.id,
            tower="4",
            apartment="1005",
            active=True,
        )
        db.add_all([admin, guarda, residente])
        db.flush()
        ahora = utcnow()
        # La visita vencida se guarda como pendiente con expires_at pasado:
        # `vencida` es un estado derivado que la UI calcula al leerla.
        db.add(
            Visit(
                conjunto_id=conjunto.id,
                uuid=str(uuid4()),
                short_code=new_short_code(db),
                visitor_name="Visita Vencida E2E",
                visitor_nombres="Visita",
                visitor_apellidos="Vencida",
                subject="pase vencido de prueba",
                visitor_role="visitante",
                resident_id=residente.id,
                tower="4",
                apartment="1005",
                status="pendiente",
                created_at=ahora - timedelta(hours=3),
                expires_at=ahora - timedelta(hours=1),
            )
        )
        db.flush()
        db.add(
            Visit(
                conjunto_id=conjunto.id,
                uuid=str(uuid4()),
                short_code=new_short_code(db),
                visitor_name="Visita Vigente E2E",
                visitor_nombres="Visita",
                visitor_apellidos="Vigente",
                subject="pase vigente de prueba",
                visitor_role="visitante",
                resident_id=residente.id,
                tower="4",
                apartment="1005",
                status="pendiente",
                created_at=ahora - timedelta(minutes=30),
                expires_at=ahora + timedelta(hours=4),
            )
        )
        db.add(
            Suscripcion(
                conjunto_id=conjunto.id,
                admin_id=admin.id,
                estado="activa",
                proveedor="mercadopago",
                precio_cop=50000,
                moneda="COP",
                preapproval_id="pre-e2e",
                payer_email="e2e@example.test",
                checkout_token="e2e",
                periodo_inicio=ahora - timedelta(days=1),
                periodo_fin=ahora + timedelta(days=30),
            )
        )
        db.commit()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    preparar_datos()
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
