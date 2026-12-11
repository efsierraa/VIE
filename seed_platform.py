"""Crea el superadministrador de plataforma (o le reinicia el 2FA).

El superadministrador no ve datos operativos: crea organizaciones, conjuntos y
administradores desde /plataforma. Es la única cuenta que no pertenece a un
conjunto y la única que se crea por consola.

Ejemplo:
    python seed_platform.py --usuario jefe --clave una-clave-segura --nombres "María" --apellidos "Pérez"
    python seed_platform.py --reset-2fa --usuario jefe
"""

import argparse
import sys

from app.auth import hash_password
from app.database import SessionLocal
from app.main import _ensure_schema
from app.models import CODIGO_PLATAFORMA, ROLE_SUPERADMIN, User


def _validar(parser, args) -> None:
    args.usuario = (args.usuario or "").strip().lower()
    if not args.usuario:
        parser.error("el usuario no puede estar vacío")
    if len(args.usuario) > 50:
        parser.error("el usuario no puede superar 50 caracteres")
    if args.reset_2fa:
        return
    if args.clave is None:
        parser.error("--clave es obligatoria")
    if not 8 <= len(args.clave.encode()) <= 72:
        parser.error("la clave debe tener entre 8 y 72 bytes")
    if not (args.nombres or "").strip() or not (args.apellidos or "").strip():
        parser.error("nombres y apellidos son obligatorios")


def main() -> int:
    parser = argparse.ArgumentParser(description="Crear el superadministrador de plataforma de VIE")
    parser.add_argument("--usuario", required=True)
    parser.add_argument("--clave")
    parser.add_argument("--nombres")
    parser.add_argument("--apellidos")
    parser.add_argument("--reset-2fa", action="store_true", help="limpia el segundo factor de ese superadministrador")
    args = parser.parse_args()
    _validar(parser, args)

    # Migra la base vieja antes de tocar usuarios: una instalación existente ya
    # tiene datos que deben quedar en su conjunto por defecto.
    _ensure_schema()
    db = SessionLocal()
    try:
        user = (
            db.query(User)
            .filter(User.role == ROLE_SUPERADMIN, User.username == args.usuario)
            .first()
        )
        if args.reset_2fa:
            if user is None:
                print(f"No existe un superadministrador '{args.usuario}'.")
                return 1
            user.totp_secret = None
            user.totp_enabled = False
            user.totp_backup_hashes = None
            db.commit()
            print(f"2FA reiniciado para el superadministrador '{args.usuario}'.")
            return 0
        if user is not None:
            print(f"El superadministrador '{args.usuario}' ya existe.")
            return 0
        db.add(
            User(
                username=args.usuario,
                password_hash=hash_password(args.clave),
                nombres=args.nombres.strip(),
                apellidos=args.apellidos.strip(),
                role=ROLE_SUPERADMIN,
                conjunto_id=None,
                active=True,
            )
        )
        db.commit()
        print(f"Superadministrador '{args.usuario}' creado.")
        print(f"Ingresa en /login con código `{CODIGO_PLATAFORMA}`, usuario `{args.usuario}`.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
