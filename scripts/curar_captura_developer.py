"""Cura y versiona una captura de ``/developer`` en el dataset real.

El proceso completo es:

1. valida el sidecar y el video locales, y verifica la fila de
   ``developer_captures`` contra ellos;
2. extrae perfiles reales del video con el mismo pipeline determinista del
   dataset y aplica filtros de calidad, splits y guarda de vecinos;
3. pide confirmación explícita de la etiqueta al mantenedor (o exige
   ``--etiqueta-confirmada`` cuando un agente ya la obtuvo);
4. actualiza ``real/perfiles.npz``, muestras, ``raw-material.json`` y
   ``manifest.json``, y valida con ``validar.py``;
5. marca la captura en la base con ``label_status = "confirmada"`` y la nueva
   versión de dataset, con rollback de los archivos si la base falla.

Por defecto es dry-run: no escribe ni en la base ni en el dataset. Para
aplicar se requiere ``--aplicar``. La etiqueta no se autoaprueba: sin
``--etiqueta-confirmada`` el CLI intenta pedirla en una terminal interactiva y,
si no es interactiva, falla indicando que se pida al mantenedor.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "restauracion"))

import captura_developer as curacion  # noqa: E402

DATASET_DEFECTO = ROOT / "datasets" / "escaneo-guias"


def _etiqueta_coincide(confirmada, etiqueta) -> bool:
    return str(confirmada).strip() == str(etiqueta).strip()


def _detalle_error(exc: BaseException) -> str:
    detalle = " ".join(str(exc).splitlines())[:260]
    detalle = re.sub(r"[A-Za-z][A-Za-z0-9+.-]*://\S+", "<url>", detalle)
    return f"{type(exc).__name__}: {detalle}" if detalle else type(exc).__name__


def _pedir_etiqueta_al_mantenedor(label: str, *, entrada=input, salida=print) -> bool:
    salida(
        f"La etiqueta {label!r} está pendiente de confirmación.\n"
        "Pide al mantenedor que confirme que esa etiqueta es la correcta para la "
        "captura. Escribe la etiqueta para confirmarla (Enter para cancelar):"
    )
    try:
        respuesta = entrada("> ")
    except (EOFError, KeyboardInterrupt):
        salida("\nConfirmación cancelada.")
        return False
    if respuesta.strip() == label:
        return True
    salida("No se confirmó la etiqueta; no se cambian la base ni el dataset.")
    return False


def _confirmar_etiqueta(payload: dict, args, *, entrada=input, salida=print, salida_error=None) -> bool:
    if salida_error is None:
        salida_error = lambda mensaje: print(mensaje, file=sys.stderr)
    if args.etiqueta_confirmada is not None:
        if not _etiqueta_coincide(args.etiqueta_confirmada, payload["label"]):
            salida_error(
                "El valor de --etiqueta-confirmada no coincide con capture.label "
                f"({payload['label']!r})."
            )
            return False
        return True
    if sys.stdin.isatty():
        return _pedir_etiqueta_al_mantenedor(payload["label"], entrada=entrada, salida=salida)
    salida_error(
        "La etiqueta está pendiente de confirmación. Pide al mantenedor que confirme "
        f"{payload['label']!r} y vuelve a ejecutar con --etiqueta-confirmada {payload['label']}."
    )
    return False


def _rutas_material(payload: dict, args) -> tuple[Path, Path]:
    """Resuelve la raíz y el video; por defecto la raíz es la carpeta del sidecar.

    ``cargar_sidecar_manual`` valida el nombre de ``video_archivo`` y ``relative_to``
    comprueba que los archivos resueltos (incluidos symlinks) queden bajo la raíz.
    La restricción de raíz distinta a la del sidecar solo aplica si se pasa
    ``--raiz-material``.
    """
    ruta_json = Path(args.json_path).resolve()
    raiz = Path(args.raiz_material).resolve() if args.raiz_material else ruta_json.parent.resolve()
    if args.video:
        ruta_video = Path(args.video).resolve()
    else:
        ruta_video = ruta_json.parent.joinpath(payload["video_archivo"]).resolve()
    if not ruta_video.is_file():
        raise curacion.ErrorCuracion(f"No existe el video local: {ruta_video}")
    try:
        ruta_video.relative_to(raiz)
        ruta_json.relative_to(raiz)
    except ValueError as exc:
        raise curacion.ErrorCuracion(
            "El sidecar y el video deben estar dentro de --raiz-material."
        ) from exc
    return raiz, ruta_video


def _cargar_captura_db(db, payload: dict, *, registrar: bool):
    from app import modo_developer
    from app.models import DeveloperCapture

    captura = (
        db.query(DeveloperCapture)
        .filter(DeveloperCapture.uuid == payload["uuid"])
        .first()
    )
    if captura is not None:
        modo_developer.verificar_captura_manual(db, captura, payload)
        if captura.label_status == "rechazada":
            raise curacion.ErrorCuracion("La captura tiene la etiqueta rechazada; no se puede curar.")
        return captura, None
    if not registrar:
        raise curacion.ErrorCuracion(
            "No existe una fila en developer_captures para ese UUID. "
            "Usa --registrar o ejecuta antes marcar_captura_developer.py --registrar --aplicar."
        )
    cuenta = modo_developer.resolver_cuenta_manual(db, payload)
    return None, cuenta


def _actualizar_captura_db(db, payload: dict, captura, cuenta, version: str):
    from app import modo_developer
    from app.models import DeveloperCapture
    from sqlalchemy.exc import IntegrityError

    ahora = modo_developer.utcnow()
    if captura is None:
        if cuenta is None:
            cuenta = modo_developer.resolver_cuenta_manual(db, payload)
        nueva = modo_developer.registrar_captura_manual(
            db, payload, cuenta, dataset_version=version, aplicar=False
        )
        nueva.label_status = "confirmada"
        if nueva.label_confirmed_at is None:
            nueva.label_confirmed_at = ahora
        if nueva.label_confirmed_by_id is None:
            nueva.label_confirmed_by_id = cuenta.id
        db.add(nueva)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise curacion.ErrorCuracion("No se pudo registrar la captura en la base.") from exc
        except Exception:
            db.rollback()
            raise
        try:
            db.refresh(nueva)
        except Exception:
            # El commit ya quedó firme; un refresco fallido no debe revertir el dataset.
            pass
        return nueva
    if captura.ingestado_at is not None and captura.dataset_version not in (None, version):
        raise curacion.ErrorCuracion(
            "La captura ya está marcada con dataset_version="
            f"{captura.dataset_version!r}; no se sobrescribe con {version!r}."
        )
    captura.label_status = "confirmada"
    captura.dataset_version = version
    captura.ingested_from = "manual"
    if captura.ingestado_at is None:
        captura.ingestado_at = ahora
    if captura.label_confirmed_at is None:
        captura.label_confirmed_at = ahora
    if captura.label_confirmed_by_id is None:
        captura.label_confirmed_by_id = captura.user_id
    captura.updated_at = ahora
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    try:
        db.refresh(captura)
    except Exception:
        # El commit ya quedó firme; un refresco fallido no debe revertir el dataset.
        pass
    return captura


def _validar_dataset(dataset_dir: Path) -> None:
    validador = dataset_dir / "validar.py"
    if not validador.is_file():
        print(
            f"Aviso: no existe {validador}; el dataset no podrá validarse antes de confirmar.",
            file=sys.stderr,
        )
        return
    try:
        resultado = subprocess.run(
            [sys.executable, str(validador)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180,
        )
    except subprocess.TimeoutExpired as exc:
        raise curacion.ErrorCuracion("validar.py tardó más de 180 s y se abortó la curación.") from exc
    except OSError as exc:
        raise curacion.ErrorCuracion(f"No se pudo ejecutar validar.py: {exc}") from exc
    if resultado.returncode != 0:
        detalle = (resultado.stderr or resultado.stdout or "").strip().splitlines()
        raise curacion.ErrorCuracion(
            "El dataset no pasó validar.py: " + (detalle[-1][:260] if detalle else "error")
        )


def _resumen_pantalla(payload: dict, estado_base: str | None, *,
                      encontrados: int, curados: list[dict], conteo: dict[str, int],
                      version_actual: str, version_nueva: str, args) -> None:
    print(f"Captura: {payload['uuid']}")
    print(f"Etiqueta: {payload['label']} (estado en base: {estado_base or 'sin fila'})")
    print(f"Video: {payload['video_archivo']} · {payload['video_size']} bytes · sha256 {payload['video_sha256']}")
    print(f"Perfiles encontrados: {encontrados}; curados: {len(curados)} "
          f"({conteo['train']} train / {conteo['val']} val / {conteo['test']} test)")
    print(f"Versión de dataset: {version_actual} → {version_nueva}")
    if not args.aplicar:
        print(
            "[dry-run] No se modificó la base ni el dataset y no se ejecutó validar.py; "
            "esa validación corre antes de confirmar en base al usar --aplicar. Para aplicar, "
            "pide al mantenedor que confirme la etiqueta y usa --aplicar --etiqueta-confirmada <etiqueta>."
        )


class _Mensajes_error:
    MENSAJES = {
        "error.api.developer_archivo_invalido": "El sidecar JSON no es válido o está incompleto.",
        "error.api.developer_archivo_vacio": "El archivo está vacío.",
        "error.api.developer_captura_duplicada": "Ya existe una captura con ese UUID o ese video y etiqueta.",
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
        "error.api.developer_video_grande": "El video supera el tamaño máximo.",
        "error.api.developer_video_invalido": "La ficha del video en el sidecar no es válida.",
        "error.api.developer_video_no_coincide": "El video local no coincide con el SHA-256, tamaño o MIME del sidecar.",
        "error.api.developer_video_requerido": "Falta el video local indicado por el sidecar.",
    }

    def texto(self, exc) -> str:
        clave = getattr(exc, "clave", "")
        plantilla = self.MENSAJES.get(clave)
        if plantilla is None:
            return f"Error de validación ({clave or type(exc).__name__})."
        try:
            return plantilla.format(**getattr(exc, "parametros", {}))
        except Exception:
            return plantilla


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Cura una captura local de /developer y la incorpora al dataset versionado."
    )
    parser.add_argument("--json", "--sidecar", dest="json_path", required=True, help="Sidecar JSON local")
    parser.add_argument("--video", help="Video local (por defecto, el indicado por el sidecar)")
    parser.add_argument("--raiz-material", help="Raíz local del material crudo (por defecto, carpeta del sidecar)")
    parser.add_argument("--dataset", default=str(DATASET_DEFECTO), help="Carpeta del dataset curado")
    parser.add_argument("--registrar", action="store_true", help="Crear la fila si falta, tras validar la cuenta")
    parser.add_argument(
        "--etiqueta-confirmada", metavar="ETIQUETA", default=None,
        help="Etiqueta que el mantenedor confirmó; debe coincidir exactamente con capture.label",
    )
    parser.add_argument("--aplicar", action="store_true", help="Escribe el dataset y la base; sin esta bandera es dry-run")
    args = parser.parse_args(argv)

    dataset_dir = Path(args.dataset).resolve()
    if not dataset_dir.is_dir():
        print(f"No existe la carpeta del dataset: {dataset_dir}", file=sys.stderr)
        return 2

    try:
        from app import modo_developer
        from app.database import SessionLocal
        from sqlalchemy.exc import SQLAlchemyError
    except Exception as exc:
        print(f"No se pudo cargar la aplicación: {_detalle_error(exc)}", file=sys.stderr)
        return 1

    try:
        ruta_json = Path(args.json_path).resolve()
        payload = modo_developer.cargar_sidecar_manual(ruta_json, args.video)
        if not payload["video_sha256"]:
            raise curacion.ErrorCuracion("La captura no registra video; no hay perfiles para curar.")
        if args.etiqueta_confirmada is not None and not _etiqueta_coincide(args.etiqueta_confirmada, payload["label"]):
            print(
                "El valor de --etiqueta-confirmada no coincide con capture.label "
                f"({payload['label']!r}).",
                file=sys.stderr,
            )
            return 2
        raiz, ruta_video = _rutas_material(payload, args)
        sidecar_rel = ruta_json.relative_to(raiz).as_posix()
        video_rel = ruta_video.relative_to(raiz).as_posix()
        sidecar_bytes = ruta_json.read_bytes()
        captura_datos = {
            "uuid": payload["uuid"],
            "label": payload["label"],
            "video_id": payload["video_archivo"],
            "video_rel": video_rel,
            "sidecar_rel": sidecar_rel,
            "video_sha256": payload["video_sha256"],
            "sidecar_sha256": curacion.sha256_bytes(sidecar_bytes),
            "video_size": payload["video_size"],
            "sidecar_size": len(sidecar_bytes),
            "duration_ms": payload["duration_ms"],
            "metadata": payload["metadata"],
        }
        manifiesto_path = dataset_dir / "manifest.json"
        if not manifiesto_path.is_file():
            raise curacion.ErrorCuracion("El dataset no tiene manifest.json.")
        manifiesto_previo = json.loads(manifiesto_path.read_text(encoding="utf-8"))
        version_actual = manifiesto_previo["version"]
        version_nueva = curacion.siguiente_version(version_actual)

        with SessionLocal() as db:
            captura, cuenta = _cargar_captura_db(db, payload, registrar=args.registrar)
            estado_base = captura.label_status if captura is not None else None
            video_en_manifiesto = next(
                (v for v in manifiesto_previo.get("videos", []) if v.get("capture_uuid") == payload["uuid"]),
                None,
            )
            if video_en_manifiesto is not None:
                version_curada = manifiesto_previo.get("version")
                if (
                    captura is not None
                    and captura.label_status == "confirmada"
                    and captura.dataset_version == version_curada
                ):
                    print(
                        f"La captura {payload['uuid']} ya está curada en el dataset "
                        f"{version_curada}; no hay cambios."
                    )
                    return 0
                puede_reconciliar = (
                    captura is not None or (args.registrar and cuenta is not None)
                )
                if args.aplicar and puede_reconciliar:
                    if not _confirmar_etiqueta(payload, args):
                        return 2
                    _validar_dataset(dataset_dir)
                    _actualizar_captura_db(db, payload, captura, cuenta, version_curada)
                    print(
                        f"Estado mixto reconciliado: la captura ya estaba en el dataset "
                        f"{version_curada} y la base quedó confirmada con esa versión."
                    )
                    return 0
                if not args.aplicar:
                    # En este caso el dry-run solo avisa del estado mixto; no extrae ni valida.
                    print(
                        f"La captura ya figura en el dataset {version_curada}, pero la fila de "
                        "developer_captures no coincide con esa versión. Este dry-run no modificó "
                        "nada; para reconciliar ejecuta con --aplicar --etiqueta-confirmada <etiqueta>."
                        + ("" if captura is not None else " Si falta la fila, agrega --registrar."),
                        file=sys.stderr,
                    )
                    return 2
                raise curacion.ErrorCuracion(
                    "La captura ya figura en el dataset pero falta la fila de la base para "
                    f"dataset_version={version_curada}; usa --registrar junto con --aplicar "
                    "para crearla y reconciliar."
                )
            if args.aplicar and estado_base != "confirmada":
                if not _confirmar_etiqueta(payload, args):
                    return 2
            elif not args.aplicar and estado_base != "confirmada":
                print(
                    f"Nota: la etiqueta {payload['label']!r} está pendiente de confirmación; "
                    "para aplicar se pedirá confirmación al mantenedor.",
                    file=sys.stderr,
                )

            try:
                brutos, cuadros, frame_inicial = curacion.extraer_perfiles_de_video(
                    ruta_video,
                    payload["label"],
                    recorte=payload["recorte"],
                    progreso=lambda frame, n: print(
                        f"  cuadro candidato {frame} ({n} perfiles encontrados)", flush=True
                    ) if n % 10 == 0 else None,
                )
            except curacion.ErrorCuracion:
                raise
            except Exception as exc:
                raise curacion.ErrorCuracion(f"Falló la extracción de perfiles: {_detalle_error(exc)}") from exc
            filtrados = curacion.filtrar_perfiles(brutos)
            curados, conteo = curacion.asignar_splits(filtrados)
            if not curados:
                raise curacion.ErrorCuracion(
                    f"No se encontraron perfiles que cumplan el filtro de calidad para la etiqueta "
                    f"{payload['label']!r}."
                )
            actualizacion = curacion.construir_actualizacion_dataset(
                dataset_dir,
                captura=captura_datos,
                perfiles=curados,
                cuadros=cuadros,
                frame_inicial=frame_inicial,
                version=version_nueva,
                fecha=version_nueva.split(".", 1)[0],
            )
            _resumen_pantalla(
                payload, estado_base,
                encontrados=len(brutos), curados=curados, conteo=conteo,
                version_actual=version_actual, version_nueva=version_nueva, args=args,
            )
            if not args.aplicar:
                return 0

            def confirmar_cambio():
                _validar_dataset(dataset_dir)
                _actualizar_captura_db(db, payload, captura, cuenta, version_nueva)

            curacion.aplicar_archivos(dataset_dir, actualizacion["archivos"], al_confirmar=confirmar_cambio)
            resumen = actualizacion["resumen"]
            print(
                f"Dataset actualizado a {resumen['version']}: {resumen['perfiles_nuevos']} perfiles nuevos, "
                f"{resumen['total_perfiles']} en total."
            )
            print(
                "Captura confirmada en la base: label_status = confirmada, "
                f"dataset_version = {resumen['version']}."
            )
            return 0
    except curacion.ErrorCuracion as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except modo_developer.CapturaInvalida as exc:
        mensaje = _Mensajes_error().texto(exc)
        print(mensaje, file=sys.stderr)
        return 2
    except SQLAlchemyError as exc:
        print(
            "No se pudo consultar o actualizar developer_captures; revisa VIE_DATABASE_URL "
            f"y el esquema de la base ({type(exc).__name__}).",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(f"La curación no terminó correctamente: {_detalle_error(exc)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
