"""Marca manualmente una captura developer como ingerida en la base de datos.

Uso para agentes y mantenedor:

1. Valida el sidecar JSON local (``captura-<uuid>.json``) y el video
   (``captura-<uuid>.webm|mp4|mov``) contra el hash, tamaño, MIME y etiqueta.
2. Busca la captura por UUID en la base configurada por ``VIE_DATABASE_URL``.
   Por defecto solo hace ``dry-run``; con ``--aplicar`` escribe la marca
   ``ingestado_at``, ``ingested_from='manual'`` y, si se indica,
   ``dataset_version``.
3. Con ``--registrar`` puede crear la fila si falta, usando la cuenta del
   sidecar (activa y con ``developer_mode``). La etiqueta es ``capture.label``
   del JSON, no ``capture.metadata.camara.etiqueta``.

No guarda los bytes del video en la base, no envía correo, no confirma la
etiqueta y no modifica ``datasets/escaneo-guias/``. Respeta las reglas de
``AGENTS.md``: no imprime la URL de la base ni contenido PII de logs/metadatos.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MENSAJES_ERROR = {
    "error.api.developer_archivo_invalido": "El sidecar JSON no es válido o está incompleto.",
    "error.api.developer_archivo_vacio": "El archivo está vacío.",
    "error.api.developer_captura_duplicada": "Ya existe una captura con ese UUID o con ese video y etiqueta.",
    "error.api.developer_captura_no_encontrada": "No existe una fila para ese UUID en developer_captures.",
    "error.api.developer_captura_conflicto": "La fila de la base no coincide con el sidecar local.",
    "error.api.developer_confianza_invalida": "La confianza de la etiqueta del sidecar no es válida.",
    "error.api.developer_conflicto_guardado": "No se pudo guardar la marca en la base.",
    "error.api.developer_cuenta_no_encontrada": "No se encontró una cuenta activa con el usuario y conjunto del sidecar.",
    "error.api.developer_cuenta_no_permitida": "La cuenta del sidecar no tiene developer_mode habilitado.",
    "error.api.developer_cuota_capturas": "La cuenta alcanzó el límite de capturas guardadas.",
    "error.api.developer_duracion_invalida": "La duración del sidecar no es válida.",
    "error.api.developer_etiqueta_invalida": "La etiqueta de capture.label no es válida.",
    "error.api.developer_ingesta_conflicto": "La captura ya está marcada con otra versión de dataset; usa --forzar para cambiarla.",
    "error.api.developer_ingesta_version_invalida": "La versión de dataset indicada no es válida.",
    "error.api.developer_logs_invalidos": "Los logs del sidecar no son válidos.",
    "error.api.developer_metadatos_invalidos": "Los metadatos del sidecar no son válidos.",
    "error.api.developer_mime_invalido": "El video no es un WebM o MP4 válido.",
    "error.api.developer_notas_invalidas": "Las notas de la etiqueta del sidecar no son válidas.",
    "error.api.developer_video_grande": "El video supera el máximo de {max} MB.",
    "error.api.developer_video_invalido": "La ficha del video en el sidecar no es válida.",
    "error.api.developer_video_no_coincide": "El video local no coincide con el SHA-256, tamaño o MIME del sidecar.",
    "error.api.developer_video_requerido": "Falta el video local indicado por el sidecar.",
}


def _texto_error(exc) -> str:
    plantilla = MENSAJES_ERROR.get(exc.clave)
    if plantilla is None:
        return f"Error de validación ({exc.clave})."
    return plantilla.format(**exc.parametros)


def _detalle_error(exc) -> str:
    detalle = " ".join(str(exc).splitlines())[:240]
    detalle = re.sub(r"[A-Za-z][A-Za-z0-9+.-]*://\S+", "<url>", detalle)
    return f"{type(exc).__name__}: {detalle}" if detalle else type(exc).__name__


def _fecha(valor) -> str:
    if valor is None:
        return "—"
    return valor.strftime("%Y-%m-%dT%H:%M:%SZ")


def _resumen(payload: dict) -> list[str]:
    if payload["video_sha256"]:
        video = (
            f"{payload['video_size']} bytes · {payload['video_mime']} · "
            f"sha256 {payload['video_sha256']}"
        )
    else:
        video = "sin video (solo logs)"
    return [
        f"Captura: {payload['uuid']}",
        f"Etiqueta: {payload['label']} ({payload['label_status']})",
        f"Video: {video}",
        f"Cuenta: rol {payload['account_role'] or 'sin rol'} (usuario y conjunto verificados contra la base)",
    ]


def _estado(captura) -> str:
    if captura.ingestado_at is None:
        return "sin marcar como subida a la base de datos"
    return (
        f"subida manualmente el {_fecha(captura.ingestado_at)} "
        f"(origen {captura.ingested_from or '—'}, dataset_version {captura.dataset_version or '—'})"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Marca una captura local de /developer como ingerida manualmente en la base de datos."
    )
    parser.add_argument("--json", "--sidecar", dest="json_path", required=True, help="Ruta del sidecar JSON local")
    parser.add_argument("--video", help="Ruta del video local (por defecto, el archivo indicado por el sidecar)")
    parser.add_argument("--dataset-version", help="Versión del dataset curado si la captura realmente entró en él")
    parser.add_argument("--aplicar", action="store_true", help="Escribe la marca; sin esta bandera solo simula (dry-run)")
    parser.add_argument("--registrar", action="store_true", help="Crea la fila si falta, validando la cuenta del sidecar")
    parser.add_argument("--forzar", action="store_true", help="Permite cambiar una dataset_version ya marcada")
    args = parser.parse_args(argv)

    try:
        from app import modo_developer
        from app.models import DeveloperCapture
    except Exception as exc:
        print(f"No se pudo cargar la aplicación: {_detalle_error(exc)}", file=sys.stderr)
        return 1

    try:
        payload = modo_developer.cargar_sidecar_manual(args.json_path, args.video)
    except modo_developer.CapturaInvalida as exc:
        print(_texto_error(exc), file=sys.stderr)
        return 2

    try:
        args.dataset_version = modo_developer.validar_version_ingesta(args.dataset_version)
    except modo_developer.CapturaInvalida as exc:
        print(_texto_error(exc), file=sys.stderr)
        return 2

    for linea in _resumen(payload):
        print(linea)

    try:
        from app.database import SessionLocal
        from sqlalchemy.exc import SQLAlchemyError
    except Exception as exc:
        print(
            f"No se pudo abrir la configuración de la base de datos: {_detalle_error(exc)}",
            file=sys.stderr,
        )
        return 1

    try:
        with SessionLocal() as db:
            captura = (
                db.query(DeveloperCapture)
                .filter(DeveloperCapture.uuid == payload["uuid"])
                .first()
            )
            if captura is not None:
                modo_developer.verificar_captura_manual(db, captura, payload)
                if args.registrar:
                    print("La fila ya existe; --registrar no es necesario.")
                cambio = modo_developer.marcar_ingesta_manual(
                    db,
                    captura,
                    dataset_version=args.dataset_version,
                    forzar=args.forzar,
                    aplicar=args.aplicar,
                )
                if not args.aplicar:
                    estado_actual = _estado(captura)
                    db.rollback()
                    if cambio:
                        print("[dry-run] Se marcaría la captura como ingerida manualmente.")
                    else:
                        print("[dry-run] Sin cambios: la captura ya está marcada o la versión coincide.")
                    print(f"Estado actual: {estado_actual}")
                else:
                    if cambio:
                        print("Captura marcada como ingerida manualmente.")
                    else:
                        print("Sin cambios: la captura ya está marcada como ingerida.")
                    print(f"Estado: {_estado(captura)}")
                return 0
            if not args.registrar:
                sin_fila = modo_developer.CapturaInvalida(
                    "error.api.developer_captura_no_encontrada"
                )
                print(
                    f"{_texto_error(sin_fila)} "
                    "Usa --registrar para importar el sidecar validado.",
                    file=sys.stderr,
                )
                return 2
            cuenta = modo_developer.resolver_cuenta_manual(db, payload)
            nueva = modo_developer.registrar_captura_manual(
                db,
                payload,
                cuenta,
                dataset_version=args.dataset_version,
                aplicar=args.aplicar,
            )
            if not args.aplicar:
                estado_simulado = _estado(nueva)
                db.rollback()
                print("[dry-run] Se registraría la captura y se marcaría como ingerida manualmente.")
                print(f"Estado simulado: {estado_simulado}")
            else:
                print("Fila creada en developer_captures y marcada como ingerida manualmente.")
                print(f"Estado: {_estado(nueva)}")
            return 0
    except modo_developer.CapturaInvalida as exc:
        print(_texto_error(exc), file=sys.stderr)
        return 2
    except SQLAlchemyError as exc:
        print(
            "No se pudo consultar developer_captures; revisa VIE_DATABASE_URL y el esquema de la base "
            f"({type(exc).__name__}).",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(
            "La operación no terminó correctamente después de consultar la base; "
            f"revisa el estado antes de reintentar ({_detalle_error(exc)}).",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
