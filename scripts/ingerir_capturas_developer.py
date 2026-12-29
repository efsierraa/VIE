"""Ingiere capturas de ``/developer`` desde una carpeta local o un buzón IMAP.

Uso:

```txt
python scripts/ingerir_capturas_developer.py --fuente carpeta --carpeta <ruta>
python scripts/ingerir_capturas_developer.py --fuente correo
```

Por defecto hace dry-run: valida sidecar, video, correo y fila de
``developer_captures`` sin escribir. Con ``--aplicar`` marca la captura como
ingerida (``ingestado_at``, ``ingested_from = "manual"``) o la registra con
``--registrar`` si falta la fila. No confirma etiquetas ni cura el dataset; para
eso se usa ``scripts/curar_captura_developer.py`` con confirmación explícita del
mantenedor. El video nunca se guarda en la base; en la fuente de correo queda en
un staging local con manifiesto de procedencia.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

import ingesta_developer as ingesta

MENSAJES_ERROR = {
    "error.api.developer_archivo_invalido": "El sidecar JSON no es válido o está incompleto.",
    "error.api.developer_correo_invalido": "Los datos de envío por correo de la captura no son válidos.",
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
    "error.api.developer_ingesta_conflicto": "La captura ya está marcada con otra versión de dataset.",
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


def _texto_error_invalida(exc) -> str:
    plantilla = MENSAJES_ERROR.get(exc.clave)
    if plantilla is None:
        return f"Error de validación ({exc.clave})."
    return plantilla.format(**exc.parametros)


def _texto_error(exc: BaseException) -> str:
    if isinstance(exc, ingesta.CorreoInvalido):
        return ingesta.texto_error_correo(exc)
    if isinstance(exc, ingesta.ConfiguracionInvalida):
        return str(exc)
    from app import modo_developer

    if isinstance(exc, modo_developer.CapturaInvalida):
        mensaje = _texto_error_invalida(exc)
        if exc.clave == "error.api.developer_captura_no_encontrada":
            return mensaje + " Usa --registrar para importar el sidecar validado."
        return mensaje
    detalle = " ".join(str(exc).splitlines())[:240]
    return f"{type(exc).__name__}: {detalle}" if detalle else type(exc).__name__


def _fecha(valor) -> str:
    if valor is None:
        return "—"
    return valor.strftime("%Y-%m-%dT%H:%M:%SZ")


def _resumen_captura(payload: dict, *, origen: str, extra: str = "") -> None:
    if payload["video_sha256"]:
        video = (
            f"{payload['video_size']} bytes · {payload['video_mime']} · "
            f"sha256 {payload['video_sha256']}"
        )
    else:
        video = "sin video (solo logs)"
    print(f"Captura: {payload['uuid']}")
    print(f"Etiqueta: {payload['label']} ({payload['label_status']})")
    print(f"Origen: {origen}")
    if extra:
        print(extra)
    print(f"Video: {video}")


def _procesar_en_base(
    payload: dict,
    *,
    fuente: str,
    message_id: str | None,
    fecha_correo,
    aplicar: bool,
    registrar: bool,
) -> str:
    from app import modo_developer
    from app.database import SessionLocal
    from app.models import DeveloperCapture

    with SessionLocal() as db:
        captura = (
            db.query(DeveloperCapture)
            .filter(DeveloperCapture.uuid == payload["uuid"])
            .first()
        )
        if captura is not None:
            modo_developer.verificar_captura_manual(db, captura, payload)
            if (
                message_id
                and captura.email_message_id
                and ingesta._normalizar_message_id(captura.email_message_id)
                != ingesta._normalizar_message_id(message_id)
            ):
                raise ingesta.CorreoInvalido("message_id_no_coincide")
            completar_email = bool(
                fuente == "correo" and message_id and not captura.email_message_id
            )
            # Si el proceso falla entre la marca y la correlación de correo,
            # una nueva corrida vuelve a entrar por completar_email; ambas
            # escrituras son idempotentes y se reintentan sin duplicar.
            cambio = modo_developer.marcar_ingesta_manual(
                db,
                captura,
                dataset_version=None,
                aplicar=aplicar,
            )
            if not aplicar:
                if completar_email:
                    return "simulada_completa" if cambio else "simulada_email"
                return "simulada" if cambio else "sin_cambios"
            email_actualizado = False
            if completar_email:
                ahora = modo_developer.utcnow()
                filas = (
                    db.query(DeveloperCapture)
                    .filter(
                        DeveloperCapture.id == captura.id,
                        DeveloperCapture.email_message_id.is_(None),
                    )
                    .update(
                        {
                            "email_status": "enviado",
                            "email_message_id": message_id,
                            "email_enviado_at": (
                                captura.email_enviado_at or fecha_correo or ahora
                            ),
                            "email_error": None,
                            "updated_at": ahora,
                        },
                        synchronize_session=False,
                    )
                )
                if filas:
                    db.commit()
                    db.refresh(captura)
                    email_actualizado = True
                else:
                    db.rollback()
                    db.refresh(captura)
                    if (
                        captura.email_message_id
                        and ingesta._normalizar_message_id(captura.email_message_id)
                        != ingesta._normalizar_message_id(message_id)
                    ):
                        raise ingesta.CorreoInvalido("message_id_no_coincide")
            if cambio:
                return "marcada"
            if email_actualizado:
                return "email_actualizado"
            return "sin_cambios"

        if (
            payload["label_status"] != "pendiente_confirmacion"
            or payload["label_source"] != "humano"
        ):
            raise ingesta.CorreoInvalido("etiqueta_no_pendiente")
        if not registrar:
            raise modo_developer.CapturaInvalida(
                "error.api.developer_captura_no_encontrada"
            )
        cuenta = modo_developer.resolver_cuenta_manual(db, payload)
        if fuente == "correo":
            estado_email = "enviado"
            id_email = message_id
            fecha_email = fecha_correo or modo_developer.utcnow()
        else:
            estado_email = "no_enviado"
            id_email = None
            fecha_email = None
        modo_developer.registrar_captura_manual(
            db,
            payload,
            cuenta,
            dataset_version=None,
            aplicar=aplicar,
            email_status=estado_email,
            email_message_id=id_email,
            email_enviado_at=fecha_email,
        )
        if not aplicar:
            db.rollback()
            return "simulada"
        return "registrada"


def _imprimir_estado_base(estado: str, *, aplicar: bool) -> None:
    if estado == "sin_cambios":
        if aplicar:
            print("Sin cambios: la captura ya está marcada como ingerida.")
        else:
            print("[dry-run] Sin cambios: la captura ya está marcada como ingerida.")
    elif estado == "simulada":
        print("[dry-run] Se marcaría la captura como ingerida en developer_captures.")
    elif estado == "simulada_completa":
        print(
            "[dry-run] Se marcaría la captura como ingerida y se correlacionaría "
            "el correo en developer_captures."
        )
    elif estado == "simulada_email":
        print(
            "[dry-run] Se correlacionaría el correo en developer_captures "
            "(email_status, email_message_id y email_enviado_at)."
        )
    elif estado == "marcada":
        print("Captura marcada como ingerida en developer_captures.")
    elif estado == "email_actualizado":
        print("Correo correlacionado en developer_captures.")
    elif estado == "registrada":
        print("Fila creada en developer_captures y marcada como ingerida.")


def _procesar_carpeta(
    carpeta: Path,
    *,
    aplicar: bool,
    registrar: bool,
) -> tuple[int, int]:
    from app import modo_developer

    rutas = ingesta.capturas_en_carpeta(carpeta)
    if not rutas:
        print(
            f"No se encontraron archivos captura-<uuid>.json en {carpeta}.",
            file=sys.stderr,
        )
        return 0, 0
    errores = 0
    cambios = 0
    for ruta_json in rutas:
        try:
            payload = modo_developer.cargar_sidecar_manual(ruta_json)
            ruta_video = (
                ruta_json.parent / payload["video_archivo"]
                if payload["video_archivo"]
                else None
            )
            _resumen_captura(
                payload,
                origen=f"carpeta {ruta_json}",
                extra=f"Sidecar: {ruta_json}",
            )
            if ruta_video is not None:
                print(f"Video local: {ruta_video}")
            estado = _procesar_en_base(
                payload,
                fuente="carpeta",
                message_id=None,
                fecha_correo=None,
                aplicar=aplicar,
                registrar=registrar,
            )
            _imprimir_estado_base(estado, aplicar=aplicar)
            if estado in (
                "marcada",
                "registrada",
                "simulada",
                "email_actualizado",
                "simulada_email",
                "simulada_completa",
            ):
                cambios += 1
        except (ingesta.CorreoInvalido, modo_developer.CapturaInvalida) as exc:
            errores += 1
            print(
                f"Error en {ruta_json.name}: {_texto_error(exc)}",
                file=sys.stderr,
            )
    return cambios, errores


def _procesar_correo(
    config: dict,
    *,
    limite: int,
    aplicar: bool,
    registrar: bool,
) -> tuple[int, int]:
    from app import modo_developer

    mensajes = ingesta.leer_correos_imap(config, limite=limite)
    if not mensajes:
        print("No se encontraron correos [VIE Developer] en las carpetas configuradas.")
        return 0, 0
    errores = 0
    cambios = 0
    for mensaje in mensajes:
        origen = f"correo {mensaje.get('carpeta')} UID {mensaje.get('uid')}"
        try:
            if mensaje.get("error"):
                raise ingesta.CorreoInvalido(mensaje["error"])
            correo = ingesta.parsear_correo_captura(
                mensaje["raw"],
                remitentes=config["remitentes"],
                buzon_usuario=config.get("usuario"),
                authserv_id=config.get("authserv_id"),
            )
            payload = correo["payload"]
            staging = ingesta.staging_dir(
                config["staging"], correo["uuid"], correo["message_id"]
            )
            ya_staged = staging.is_dir()
            _resumen_captura(
                payload,
                origen=(
                    f"{origen} · {correo['remitente']} · {correo['message_id']}"
                ),
                extra=(
                    f"Fecha del correo: {_fecha(correo['fecha_correo'])}"
                ),
            )
            recien_creada = False
            if aplicar:
                staging, ya_staged = ingesta.guardar_en_staging(
                    config["staging"],
                    correo,
                    max_bytes=config.get("staging_max_bytes"),
                )
                recien_creada = not ya_staged
            else:
                staging, ya_staged = ingesta.validar_staging(
                    config["staging"],
                    correo,
                    max_bytes=config.get("staging_max_bytes"),
                )
            try:
                estado = _procesar_en_base(
                    payload,
                    fuente="correo",
                    message_id=correo["message_id"],
                    fecha_correo=correo["fecha_correo"],
                    aplicar=aplicar,
                    registrar=registrar,
                )
            except Exception:
                if aplicar and recien_creada:
                    ingesta.descartar_staging(
                        staging,
                        [
                            correo["json_nombre"],
                            correo.get("video_nombre"),
                            "manifiesto.json",
                        ],
                    )
                raise
            _imprimir_estado_base(estado, aplicar=aplicar)
            if aplicar:
                print(
                    "Staging: "
                    + str(staging)
                    + (" (reutilizado)" if ya_staged else " (guardado)")
                )
            elif ya_staged:
                print(f"Staging existente: {staging}")
            else:
                print(f"[dry-run] Staging validado; se guardaría en: {staging}")
            if estado in (
                "marcada",
                "registrada",
                "simulada",
                "email_actualizado",
                "simulada_email",
                "simulada_completa",
            ):
                cambios += 1
        except (ingesta.CorreoInvalido, modo_developer.CapturaInvalida) as exc:
            errores += 1
            print(f"Error en {origen}: {_texto_error(exc)}", file=sys.stderr)
    return cambios, errores


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Ingiere capturas de /developer en developer_captures desde una carpeta "
            "local o por correo IMAP; no confirma etiquetas ni modifica el dataset."
        )
    )
    parser.add_argument(
        "--fuente",
        choices=("carpeta", "correo"),
        required=True,
        help="Origen de las capturas.",
    )
    parser.add_argument(
        "--carpeta",
        help="Carpeta con captura-<uuid>.json y su video (obligatoria para --fuente carpeta).",
    )
    parser.add_argument(
        "--aplicar",
        action="store_true",
        help="Escribe en la base y en staging; sin esta bandera solo simula.",
    )
    parser.add_argument(
        "--registrar",
        action="store_true",
        help="Crea la fila en developer_captures si falta, validando la cuenta del sidecar.",
    )
    parser.add_argument(
        "--limite",
        type=int,
        default=20,
        help="Máximo de correos a revisar en esta ejecución (fuente correo).",
    )
    args = parser.parse_args(argv)

    if args.fuente == "carpeta" and not args.carpeta:
        parser.error("--carpeta es obligatoria cuando --fuente es carpeta.")
    try:
        if args.fuente == "carpeta":
            cambios, errores = _procesar_carpeta(
                Path(args.carpeta).expanduser(),
                aplicar=args.aplicar,
                registrar=args.registrar,
            )
        else:
            config = ingesta.configuracion_imap()
            cambios, errores = _procesar_correo(
                config,
                limite=args.limite,
                aplicar=args.aplicar,
                registrar=args.registrar,
            )
    except ingesta.ConfiguracionInvalida as exc:
        print(_texto_error(exc), file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - error de conexión o base, sin secretos
        print(
            f"La ingesta no terminó correctamente: {_texto_error(exc)}",
            file=sys.stderr,
        )
        return 1

    print(
        f"Resumen: {cambios} captura(s) con cambios o simuladas, "
        f"{errores} error(es)."
    )
    return 0 if errores == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
