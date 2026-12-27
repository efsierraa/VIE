"""Crea el superadministrador de plataforma (o le reinicia el 2FA).

El superadministrador no ve datos operativos: crea organizaciones, conjuntos y
administradores desde /plataforma. Es la única cuenta que no pertenece a un
conjunto y la única que se crea por consola.

La clave se lee de `VIE_SEED_CLAVE` o se pide por consola; `--clave` existe para
automatización, pero deja la clave en el historial del shell y en la lista de
procesos, así que no se usa en equipos compartidos.

Ejemplo:
    $env:VIE_SEED_CLAVE = "una-clave-segura"
    python seed_platform.py --usuario jefe --nombres "María" --apellidos "Pérez"
    python seed_platform.py --reset-2fa --usuario jefe
"""

import argparse
import getpass
import os
import sys
import traceback

from sqlalchemy.exc import IntegrityError

from app.auth import cerrar_sesion_vigente, hash_password
from app.database import SessionLocal
from app.main import preparar_esquema
from app.models import CODIGO_PLATAFORMA, ROLE_SUPERADMIN, User, validar_usuario


def _validar(parser, args) -> None:
    try:
        args.usuario = validar_usuario(args.usuario)
    except ValueError as error:
        parser.error(str(error))
    if args.reset_2fa:
        return
    if not (args.nombres or "").strip() or not (args.apellidos or "").strip():
        parser.error("nombres y apellidos son obligatorios")
    if len(args.nombres.strip()) > 120 or len(args.apellidos.strip()) > 120:
        parser.error("nombres o apellidos no pueden superar 120 caracteres")


def _resolver_clave(parser, args) -> str:
    """Clave desde VIE_SEED_CLAVE, --clave o consola, en ese orden."""
    clave_entorno = os.environ.get("VIE_SEED_CLAVE") or ""
    if clave_entorno:
        clave = clave_entorno
    elif args.clave:
        print(
            "Aviso: --clave deja la clave en el historial del shell; usa VIE_SEED_CLAVE.",
            file=sys.stderr,
        )
        clave = args.clave
    else:
        clave = ""
    if not clave:
        clave = getpass.getpass("Clave del superadministrador: ")
        if clave != getpass.getpass("Repite la clave: "):
            parser.error("las claves no coinciden")
    if not clave.strip():
        parser.error("la clave no puede ser solo espacios")
    # bcrypt corta en 72 bytes: medir bytes evita un truncado silencioso.
    if not 8 <= len(clave.encode()) <= 72:
        parser.error("la clave debe medir entre 8 y 72 bytes (una letra acentuada ocupa 2)")
    return clave


def main() -> int:
    parser = argparse.ArgumentParser(description="Crear el superadministrador de plataforma de VIE")
    parser.add_argument("--usuario", required=True)
    parser.add_argument("--clave", help="menos seguro: queda en el historial del shell; prefiere VIE_SEED_CLAVE")
    parser.add_argument("--nombres")
    parser.add_argument("--apellidos")
    parser.add_argument("--reset-2fa", action="store_true", help="limpia el segundo factor de ese superadministrador")
    args = parser.parse_args()
    _validar(parser, args)
    clave = None if args.reset_2fa else _resolver_clave(parser, args)

    # Solo el alta migra: un reinicio de 2FA no necesita tocar índices ni datos.
    if not args.reset_2fa:
        print("Preparando el esquema (ejecútalo con la aplicación detenida).", file=sys.stderr)
        try:
            preparar_esquema()
        except Exception as error:
            traceback.print_exc()
            print(f"No se pudo preparar el esquema: {error}", file=sys.stderr)
            return 1
    db = SessionLocal()
    try:
        try:
            user = (
                db.query(User)
                .filter(
                    User.role == ROLE_SUPERADMIN,
                    User.username == args.usuario,
                    User.conjunto_id.is_(None),
                )
                .first()
            )
        except Exception as error:
            db.rollback()
            print(
                f"No se pudo consultar la base: {error}. Si la base es de una versión "
                "anterior (o es nueva), ejecuta primero el alta o prepara el esquema "
                "con la aplicación antes de reintentar.",
                file=sys.stderr,
            )
            return 1
        if args.reset_2fa:
            if user is None:
                print(f"No existe un superadministrador '{args.usuario}'.")
                return 1
            user.totp_secret = None
            user.totp_enabled = False
            user.totp_backup_hashes = None
            cerrar_sesion_vigente(user)
            try:
                db.commit()
            except Exception as error:
                db.rollback()
                traceback.print_exc()
                print(f"No se pudo reiniciar el 2FA: {error}", file=sys.stderr)
                return 1
            print(
                f"2FA reiniciado para el superadministrador '{args.usuario}'; "
                "se cerraron sus sesiones activas."
            )
            return 0
        if user is not None:
            estado = "activa" if user.active else "inactiva"
            print(f"El superadministrador '{args.usuario}' ya existe ({estado}).")
            if not user.active:
                print("Actívala desde /plataforma o con una actualización directa en la base.")
            return 0
        usuario = User(
            username=args.usuario,
            password_hash=hash_password(clave),
            nombres=args.nombres.strip(),
            apellidos=args.apellidos.strip(),
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
            totp_enabled=False,
            totp_secret=None,
            totp_backup_hashes=None,
        )
        try:
            db.add(usuario)
            db.commit()
        except IntegrityError:
            db.rollback()
            print(
                f"No se pudo crear '{args.usuario}': ya existe una cuenta o una restricción lo impide.",
                file=sys.stderr,
            )
            return 1
        except Exception as error:
            db.rollback()
            traceback.print_exc()
            print(f"No se pudo crear el superadministrador: {error}", file=sys.stderr)
            return 1
        print(f"Superadministrador '{args.usuario}' creado.")
        print(f"Ingresa en /login con código `{CODIGO_PLATAFORMA}`, usuario `{args.usuario}`.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
