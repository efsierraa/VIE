"""Migración por lotes de binarios en BD a Object Storage S3/R2 (#467).

Por defecto corre en modo **dry-run** (solo lectura): cuenta cuántos binarios
(`packages.photo`, `document_evidence_photos.image`, `marca_logos.imagen`)
siguen en la base sin `storage_key`.

Con `--aplicar` sube cada blob cifrado (para PII) o PNG (para logos) al bucket
configurado en `VIE_S3_*`, guarda `storage_key` y, solo si se pasa también
`--limpiar-bd`, libera el blob de la columna `bytea` después de confirmar el PUT.

Ver guía completa en `docs/almacenamiento-objetos.md`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, undefer

from app import almacenamiento, pii
from app.database import SessionLocal
from app.models import DocumentEvidencePhoto, MarcaLogo, Package


def resumir_pendientes(db: Session, *, conjunto_id: int | None = None) -> dict[str, int]:
    """Cuenta binarios que aún no tienen `storage_key` asignada."""
    q_pkg = db.query(Package.id).filter(
        Package.photo.isnot(None), Package.photo_storage_key.is_(None)
    )
    q_doc = db.query(DocumentEvidencePhoto.id).filter(
        DocumentEvidencePhoto.storage_key.is_(None),
        DocumentEvidencePhoto.image.isnot(None),
    )
    q_logo = db.query(MarcaLogo.id).filter(
        MarcaLogo.storage_key.is_(None),
        MarcaLogo.imagen.isnot(None),
    )
    if conjunto_id is not None:
        q_pkg = q_pkg.filter(Package.conjunto_id == conjunto_id)
        q_doc = q_doc.filter(DocumentEvidencePhoto.conjunto_id == conjunto_id)
        q_logo = q_logo.filter(MarcaLogo.conjunto_id == conjunto_id)
    return {
        "packages": q_pkg.count(),
        "document_evidence_photos": q_doc.count(),
        "marca_logos": q_logo.count(),
    }


def migrar_lote_storage(
    db: Session,
    *,
    lote: int = 100,
    limpiar_bd: bool = False,
    conjunto_id: int | None = None,
    env=None,
) -> dict[str, int]:
    """Migra hasta `lote` filas por tipo hacia S3/R2 con verificación PII."""
    migrados = {
        "packages": 0,
        "document_evidence_photos": 0,
        "marca_logos": 0,
        "errores": 0,
    }

    # 1. Package.photo (se cifra con pii.cifrar_bytes antes de subir).
    q_pkgs = (
        db.query(Package.id)
        .filter(Package.photo.isnot(None), Package.photo_storage_key.is_(None))
    )
    if conjunto_id is not None:
        q_pkgs = q_pkgs.filter(Package.conjunto_id == conjunto_id)
    pkg_ids = [r[0] for r in q_pkgs.order_by(Package.id).limit(lote).all()]
    for pkg_id in pkg_ids:
        pkg = (
            db.query(Package)
            .options(undefer(Package.photo))
            .filter(Package.id == pkg_id)
            .first()
        )
        if pkg is None or not pkg.photo:
            continue
        try:
            cifrada = pii.cifrar_bytes(bytes(pkg.photo))
            almacenamiento.verificar_cifrado_pii_obligatorio(cifrada, tipo="pkg")
            clave = almacenamiento.clave_foto_paquete(pkg.conjunto_id, pkg.uuid, env)
            almacenamiento.subir_objeto(
                clave, cifrada, content_type="application/octet-stream", env=env
            )
            pkg.photo_storage_key = clave
            if limpiar_bd:
                pkg.photo = None
            db.commit()
            migrados["packages"] += 1
        except (almacenamiento.AlmacenamientoError, pii.PiiDescifradoError, SQLAlchemyError) as exc:
            db.rollback()
            migrados["errores"] += 1
            print(f"[warn] package id={pkg_id} omitido: {type(exc).__name__}", file=sys.stderr)

    # 2. DocumentEvidencePhoto.image (ya viene cifrada con Fernet en BD).
    q_docs = (
        db.query(DocumentEvidencePhoto.id)
        .filter(
            DocumentEvidencePhoto.storage_key.is_(None),
            DocumentEvidencePhoto.image.isnot(None),
        )
    )
    if conjunto_id is not None:
        q_docs = q_docs.filter(DocumentEvidencePhoto.conjunto_id == conjunto_id)
    doc_ids = [r[0] for r in q_docs.order_by(DocumentEvidencePhoto.id).limit(lote).all()]
    for doc_id in doc_ids:
        doc = (
            db.query(DocumentEvidencePhoto)
            .options(undefer(DocumentEvidencePhoto.image))
            .filter(DocumentEvidencePhoto.id == doc_id)
            .first()
        )
        if doc is None or not doc.image:
            continue
        try:
            datos = bytes(doc.image)
            almacenamiento.verificar_cifrado_pii_obligatorio(datos, tipo="doc")
            clave = almacenamiento.clave_foto_documento(
                doc.conjunto_id, doc.entity_type, doc.entity_uuid, env
            )
            almacenamiento.subir_objeto(
                clave, datos, content_type="application/octet-stream", env=env
            )
            doc.storage_key = clave
            if limpiar_bd:
                doc.image = b""
            db.commit()
            migrados["document_evidence_photos"] += 1
        except (almacenamiento.AlmacenamientoError, SQLAlchemyError) as exc:
            db.rollback()
            migrados["errores"] += 1
            print(f"[warn] document_evidence_photo id={doc_id} omitido: {type(exc).__name__}", file=sys.stderr)

    # 3. MarcaLogo.imagen (PNG no-PII, cacheable por hash inmutable).
    q_logos = (
        db.query(MarcaLogo.id)
        .filter(MarcaLogo.storage_key.is_(None), MarcaLogo.imagen.isnot(None))
    )
    if conjunto_id is not None:
        q_logos = q_logos.filter(MarcaLogo.conjunto_id == conjunto_id)
    logo_ids = [r[0] for r in q_logos.order_by(MarcaLogo.id).limit(lote).all()]
    for logo_id in logo_ids:
        logo = (
            db.query(MarcaLogo)
            .options(undefer(MarcaLogo.imagen))
            .filter(MarcaLogo.id == logo_id)
            .first()
        )
        if logo is None or not logo.imagen:
            continue
        sha = (logo.sha256 or "").strip().lower()
        if (
            len(sha) != 64
            or not all(c in "0123456789abcdef" for c in sha)
            or (logo.organization_id is None) == (logo.conjunto_id is None)
        ):
            continue
        try:
            clave = almacenamiento.clave_logo(
                organization_id=logo.organization_id,
                conjunto_id=logo.conjunto_id,
                sha256=sha,
                env=env,
            )
            almacenamiento.subir_objeto(
                clave,
                bytes(logo.imagen),
                content_type="image/png",
                cache_control="public, max-age=31536000, immutable",
                env=env,
            )
            logo.storage_key = clave
            if limpiar_bd:
                logo.imagen = b""
            db.commit()
            migrados["marca_logos"] += 1
        except (almacenamiento.AlmacenamientoError, SQLAlchemyError) as exc:
            db.rollback()
            migrados["errores"] += 1
            print(f"[warn] marca_logo id={logo_id} omitido: {type(exc).__name__}", file=sys.stderr)

    return migrados


def _parsear_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Migra binarios en BD a Object Storage S3/R2 en lotes."
    )
    parser.add_argument(
        "--aplicar",
        action="store_true",
        help="Sube los blobs al bucket configurado y asigna storage_key.",
    )
    parser.add_argument(
        "--limpiar-bd",
        action="store_true",
        help="Tras confirmar cada PUT en S3, vacía el blob de la columna en BD.",
    )
    parser.add_argument(
        "--lote",
        type=int,
        default=100,
        help="Máximo de registros por tipo en cada corrida (por defecto 100).",
    )
    parser.add_argument(
        "--conjunto-id",
        type=int,
        default=None,
        help="Limita la inspección y migración a un conjunto específico.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parsear_args(argv)
    if args.lote < 1 or args.lote > 1000:
        print("Error: --lote debe estar entre 1 y 1000.", file=sys.stderr)
        return 2
    if args.limpiar_bd and not args.aplicar:
        print(
            "Error: --limpiar-bd requiere --aplicar para evitar borrados o confusión en dry-run.",
            file=sys.stderr,
        )
        return 2
    with SessionLocal() as db:
        if not args.aplicar:
            print(
                json.dumps(
                    {
                        "modo": "dry-run",
                        "conjunto_id": args.conjunto_id,
                        "pendientes": resumir_pendientes(
                            db, conjunto_id=args.conjunto_id
                        ),
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            )
            return 0
        almacenamiento.validar_configuracion_storage()
        if not almacenamiento.s3_configurado():
            print(
                "Error: define VIE_S3_ENDPOINT, VIE_S3_BUCKET, VIE_S3_ACCESS_KEY_ID "
                "y VIE_S3_SECRET_ACCESS_KEY antes de usar --aplicar.",
                file=sys.stderr,
            )
            return 2
        migrados = migrar_lote_storage(
            db,
            lote=args.lote,
            limpiar_bd=args.limpiar_bd,
            conjunto_id=args.conjunto_id,
        )
        restantes = resumir_pendientes(db, conjunto_id=args.conjunto_id)
        print(
            json.dumps(
                {
                    "modo": "aplicado",
                    "limpiar_bd": bool(args.limpiar_bd),
                    "migrados": migrados,
                    "pendientes_restantes": restantes,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
