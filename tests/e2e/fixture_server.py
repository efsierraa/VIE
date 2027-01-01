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
from app.models import (
    ROLE_ORG_ADMIN,
    ROLE_SUPERADMIN,
    Conjunto,
    Organization,
    Suscripcion,
    User,
    Visit,
    generar_codigo_organizacion,
)
from app.utils import utcnow

PASSWORD = os.environ.get("VIE_E2E_ADMIN_PASSWORD") or "clave-e2e-123"
PASSWORD_GUARDA = os.environ.get("VIE_E2E_GUARDA_PASSWORD") or PASSWORD
PASSWORD_RESIDENTE = os.environ.get("VIE_E2E_RESIDENTE_PASSWORD") or PASSWORD
PASSWORD_SUPERADMIN = os.environ.get("VIE_E2E_SUPERADMIN_PASSWORD") or PASSWORD
PASSWORD_ORG_ADMIN = os.environ.get("VIE_E2E_ORG_ADMIN_PASSWORD") or PASSWORD


def preparar_datos() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        org = Organization(name="Organización E2E")
        db.add(org)
        db.flush()
        org.code = generar_codigo_organizacion(org.name, org.id)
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
        conjunto_dos = Conjunto(
            organization_id=org.id,
            name="Conjunto E2E Dos",
            code="e2e-dos",
            pais="CO",
            active=True,
        )
        db.add_all([conjunto, conjunto_dos])
        for idx_c in range(3, 27):
            db.add(
                Conjunto(
                    organization_id=org.id,
                    name=f"Conjunto E2E Extra {idx_c:02d}",
                    code=f"e2e-extra-{idx_c:02d}",
                    pais="CO",
                    active=True,
                )
            )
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
        superadmin = User(
            username="e2e_superadmin",
            password_hash=hash_password(PASSWORD_SUPERADMIN),
            nombres="Súper",
            apellidos="Plataforma",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        org_admin = User(
            username="e2e_org_admin",
            password_hash=hash_password(PASSWORD_ORG_ADMIN),
            nombres="Gerencia",
            apellidos="Org E2E",
            role=ROLE_ORG_ADMIN,
            conjunto_id=None,
            organization_id=org.id,
            active=True,
        )
        db.add_all([admin, guarda, residente, superadmin, org_admin])
        for idx in range(1, 31):
            extra_org = Organization(name=f"Organización Escala {idx:02d}")
            db.add(extra_org)
            db.flush()
            extra_org.code = generar_codigo_organizacion(extra_org.name, extra_org.id)
        org_vacia = Organization(name="Organización Sin Conjuntos")
        db.add(org_vacia)
        db.flush()
        org_vacia.code = generar_codigo_organizacion(org_vacia.name, org_vacia.id)
        db.add(
            User(
                username="e2e_org_vacio",
                password_hash=hash_password(PASSWORD_ORG_ADMIN),
                nombres="Gerencia",
                apellidos="Sin Conjuntos",
                role=ROLE_ORG_ADMIN,
                conjunto_id=None,
                organization_id=org_vacia.id,
                active=True,
            )
        )
        db.flush()
        ahora = utcnow()
        # La visita vencida se guarda como pendiente con expires_at pasado:
        # `vencida` es un estado derivado que la UI calcula al leerla.
        db.add(
            Visit(
                conjunto_id=conjunto.id,
                uuid=str(uuid4()),
                # Código válido de 6 caracteres del alfabeto de producción; fixture aislado.
                short_code="VENCAA",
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
