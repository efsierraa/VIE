"""Pruebas de la ingesta automática de capturas developer por carpeta y correo."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path
from uuid import uuid4

import pytest

RAIZ = Path(__file__).resolve().parents[1]
ETIQUETA = "3272113006"
WEBM = b"\x1aE\xdf\xa3" + b"\x00" * 8 + b"webm" + b"\x00" * 128
CREADO = "2026-12-27T02:41:46.248995Z"


def _parsear(raw: bytes, **kwargs):
    kwargs.setdefault("remitentes", {"notificaciones@vie-app.co"})
    kwargs.setdefault("authserv_id", "mx.google.com")
    return ingesta.parsear_correo_captura(raw, **kwargs)


def _modulo(nombre: str, ruta: Path):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


ingesta = _modulo("ingesta_developer_test", RAIZ / "scripts" / "ingesta_developer.py")
cli = _modulo(
    "ingerir_capturas_developer_test",
    RAIZ / "scripts" / "ingerir_capturas_developer.py",
)


def _sidecar_bytes(
    uuid: str,
    *,
    username: str,
    user_id: int,
    label: str = ETIQUETA,
    con_video: bool = True,
    label_status: str = "pendiente_confirmacion",
) -> bytes:
    capture = {
        "uuid": uuid,
        "label": label,
        "label_status": label_status,
        "label_source": "humano",
        "label_confidence": 1.0,
        "label_notes": None,
        "label_confirmed_at": CREADO,
        "created_at": CREADO,
        "app_version": "test",
        "account": {
            "id": user_id,
            "username": username,
            "role": "guarda",
            "conjunto_code": "test",
        },
        "duration_ms": 1500,
        "recorte": None,
        "backend": "js",
        "modelos": [],
        "umbrales": {},
        "metadata": {},
        "video": (
            {
                "file": f"captura-{uuid}.webm",
                "mime": "video/webm",
                "bytes": len(WEBM),
                "sha256": hashlib.sha256(WEBM).hexdigest(),
            }
            if con_video
            else None
        ),
        "ingested_from": "app",
        "ingestado_at": None,
        "dataset_version": None,
    }
    return json.dumps(
        {"schema_version": "1.0", "capture": capture, "logs": []},
        ensure_ascii=False,
        indent=2,
    ).encode("utf-8")


def _construir_correo(
    sidecar: bytes,
    *,
    uuid: str,
    label: str = ETIQUETA,
    video: bytes | None = WEBM,
    remitente: str = "notificaciones@vie-app.co",
    message_id: str | None = None,
    subject: str | None = None,
    uuid_header: str | None = None,
    auth: str = (
        "mx.google.com; dkim=pass header.i=@vie-app.co; "
        "spf=pass smtp.mailfrom=notificaciones@vie-app.co; dmarc=pass"
    ),
    nombre_video: str | None = None,
) -> bytes:
    mensaje = EmailMessage()
    mensaje["From"] = remitente
    mensaje["To"] = "soporte@vie-app.co"
    mensaje["Subject"] = subject or f"[VIE Developer] Captura {label} {uuid[:8]}"
    mensaje["Message-ID"] = message_id or f"<captura-{uuid[:8]}@vie-app.co>"
    mensaje["Date"] = format_datetime(datetime(2026, 12, 29, 1, 54, tzinfo=timezone.utc))
    if uuid_header != "":
        mensaje["X-Vie-Capture-UUID"] = uuid_header or uuid
    if auth:
        mensaje["Authentication-Results"] = auth
    mensaje.set_content("Cuerpo de datos que no se interpreta ni se guarda.")
    mensaje.add_attachment(
        sidecar,
        maintype="application",
        subtype="json",
        filename=f"captura-{uuid}.json",
    )
    if video is not None:
        mensaje.add_attachment(
            video,
            maintype="video",
            subtype="webm",
            filename=nombre_video or f"captura-{uuid}.webm",
        )
    return mensaje.as_bytes()


@pytest.fixture
def entorno_captura():
    from app.auth import hash_password
    from app.database import SessionLocal
    from app.models import Conjunto, DeveloperCapture, User

    username = f"ingesta{uuid4().hex[:6]}"
    with SessionLocal() as db:
        conjunto = db.query(Conjunto).filter(Conjunto.code == "test").one()
        usuario = User(
            username=username,
            password_hash=hash_password("clave123"),
            nombres="Ingesta",
            apellidos="Prueba",
            role="guarda",
            conjunto_id=conjunto.id,
            active=True,
            developer_mode=True,
        )
        db.add(usuario)
        db.commit()
        user_id = usuario.id
    try:
        yield {"username": username, "user_id": user_id}
    finally:
        with SessionLocal() as db:
            db.query(DeveloperCapture).filter(
                DeveloperCapture.user_id == user_id
            ).delete(synchronize_session=False)
            db.query(User).filter(User.id == user_id).delete(synchronize_session=False)
            db.commit()


def _sidecar_para(entorno, uuid=None, **kwargs):
    uuid = uuid or str(uuid4())
    return uuid, _sidecar_bytes(
        uuid,
        username=entorno["username"],
        user_id=entorno["user_id"],
        **kwargs,
    )


def _crear_fila_app(entorno, uuid: str, sidecar: bytes, message_id: str):
    from app import modo_developer
    from app.database import SessionLocal
    from app.models import User

    payload = modo_developer.validar_sidecar_manual(sidecar, WEBM)
    with SessionLocal() as db:
        cuenta = db.get(User, entorno["user_id"])
        fila = modo_developer.registrar_captura_manual(
            db,
            payload,
            cuenta,
            aplicar=True,
            email_status="enviado",
            email_message_id=message_id,
            email_enviado_at=datetime(
                2026, 12, 29, 1, 54, tzinfo=timezone.utc
            ).replace(tzinfo=None),
        )
        fila.ingested_from = "app"
        fila.ingestado_at = None
        fila.dataset_version = None
        db.commit()
        return fila.uuid


def _fila(uuid: str):
    from app.database import SessionLocal
    from app.models import DeveloperCapture

    with SessionLocal() as db:
        return db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()


def test_parsear_correo_valida_y_rechaza_remitente_uuid_y_adjuntos(entorno_captura):
    uuid, sidecar = _sidecar_para(entorno_captura)
    raw = _construir_correo(sidecar, uuid=uuid)
    correo = _parsear(raw, remitentes={"notificaciones@vie-app.co"})
    assert correo["uuid"] == uuid
    assert correo["label"] == ETIQUETA
    assert correo["payload"]["uuid"] == uuid
    assert correo["video_bytes"] == WEBM
    assert correo["sidecar_bytes"] == sidecar

    ajeno = _construir_correo(sidecar, uuid=uuid, remitente="otro@vie-app.co")
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        _parsear(ajeno, remitentes={"notificaciones@vie-app.co"})
    assert exc.value.codigo == "remitente_no_permitido"

    sin_autenticacion = _construir_correo(sidecar, uuid=uuid, auth="")
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        _parsear(
            sin_autenticacion, remitentes={"notificaciones@vie-app.co"}
        )
    assert exc.value.codigo == "autenticacion_no_verificada"
    propio = _parsear(
        sin_autenticacion,
        remitentes={"notificaciones@vie-app.co"},
        buzon_usuario="notificaciones@vie-app.co",
    )
    assert propio["autenticacion"] == "buzon_propio"

    crudo_spf = sin_autenticacion.replace(
        b"From:",
        (
            b"Received-SPF: Fail (mx.google.com) "
            b"smtp.mailfrom=notificaciones@vie-app.co\r\nFrom:"
        ),
        1,
    )
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        _parsear(
            crudo_spf, remitentes={"notificaciones@vie-app.co"}
        )
    assert exc.value.codigo == "autenticacion_rechazada"

    sin_uuid = _construir_correo(sidecar, uuid=uuid, uuid_header="")
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        _parsear(sin_uuid, remitentes={"notificaciones@vie-app.co"})
    assert exc.value.codigo == "cabecera_uuid_faltante"

    spf_solo = _construir_correo(
        sidecar,
        uuid=uuid,
        auth="mx.google.com; spf=pass smtp.mailfrom=notificaciones@vie-app.co",
    )
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        _parsear(spf_solo, remitentes={"notificaciones@vie-app.co"})
    assert exc.value.codigo == "autenticacion_no_verificada"

    auth_fallida = _construir_correo(
        sidecar,
        uuid=uuid,
        auth="mx.google.com; spf=pass; dkim=pass; dmarc=fail",
    )
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        _parsear(auth_fallida, remitentes={"notificaciones@vie-app.co"})
    assert exc.value.codigo == "autenticacion_rechazada"

    dmarc_ajeno = _construir_correo(
        sidecar,
        uuid=uuid,
        auth="mx.google.com; dmarc=pass header.from=otro.example",
    )
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        _parsear(dmarc_ajeno, remitentes={"notificaciones@vie-app.co"})
    assert exc.value.codigo == "autenticacion_no_verificada"

    auth_inyectada = _construir_correo(sidecar, uuid=uuid, auth="").replace(
        b"From:",
        (
            b"Authentication-Results: mx.google.com; dmarc=none\r\n"
            b"Authentication-Results: mx.google.com; dmarc=pass "
            b"header.from=vie-app.co\r\nFrom:"
        ),
        1,
    )
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        _parsear(auth_inyectada, remitentes={"notificaciones@vie-app.co"})
    assert exc.value.codigo == "autenticacion_no_verificada"

    asunto_malo = _construir_correo(
        sidecar, uuid=uuid, subject=f"[VIE Developer] Captura {ETIQUETA} otro"
    )
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        _parsear(asunto_malo, remitentes={"notificaciones@vie-app.co"})
    assert exc.value.codigo == "asunto_invalido"

    nombre_raro = _construir_correo(
        sidecar, uuid=uuid, nombre_video=f"../captura-{uuid}.webm"
    )
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        _parsear(nombre_raro, remitentes={"notificaciones@vie-app.co"})
    assert exc.value.codigo == "adjunto_inesperado"

    alterado = _construir_correo(sidecar, uuid=uuid, video=WEBM + b"x")
    from app import modo_developer

    with pytest.raises(modo_developer.CapturaInvalida) as exc:
        _parsear(alterado, remitentes={"notificaciones@vie-app.co"})
    assert exc.value.clave == "error.api.developer_video_no_coincide"

    confirmada_uuid, confirmada = _sidecar_para(
        entorno_captura, label_status="confirmada"
    )
    correo_confirmado = _construir_correo(confirmada, uuid=confirmada_uuid)
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        _parsear(
            correo_confirmado, remitentes={"notificaciones@vie-app.co"}
        )
    assert exc.value.codigo == "etiqueta_no_pendiente"

    control_id = _construir_correo(
        sidecar, uuid=uuid, message_id=f"<captura-{uuid[:8]}\x1b@vie-app.co>"
    )
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        _parsear(
            control_id, remitentes={"notificaciones@vie-app.co"}
        )
    assert exc.value.codigo == "message_id_faltante"

    from app import modo_developer

    sin_video_uuid, sin_video = _sidecar_para(entorno_captura, con_video=False)
    con_video_sobrante = _construir_correo(sin_video, uuid=sin_video_uuid)
    with pytest.raises(modo_developer.CapturaInvalida) as exc:
        _parsear(con_video_sobrante, remitentes={"notificaciones@vie-app.co"})
    assert exc.value.clave == "error.api.developer_video_no_coincide"


def test_registrar_manual_rechaza_estado_de_correo_incoherente(entorno_captura):
    from app import modo_developer
    from app.database import SessionLocal
    from app.models import User

    _, sidecar = _sidecar_para(entorno_captura)
    payload = modo_developer.validar_sidecar_manual(sidecar, WEBM)
    with SessionLocal() as db:
        cuenta = db.get(User, entorno_captura["user_id"])
        with pytest.raises(modo_developer.CapturaInvalida) as exc:
            modo_developer.registrar_captura_manual(
                db,
                payload,
                cuenta,
                aplicar=False,
                email_status="enviado",
                email_message_id=None,
                email_enviado_at=None,
            )
        assert exc.value.clave == "error.api.developer_correo_invalido"
        with pytest.raises(modo_developer.CapturaInvalida) as exc:
            modo_developer.registrar_captura_manual(
                db,
                payload,
                cuenta,
                aplicar=False,
                email_status="no_enviado",
                email_message_id="<x@vie-app.co>",
                email_enviado_at=None,
            )
        assert exc.value.clave == "error.api.developer_correo_invalido"


def test_ingesta_carpeta_vacia_no_es_error(tmp_path, capsys):
    assert cli.main(["--fuente", "carpeta", "--carpeta", str(tmp_path)]) == 0
    assert "No se encontraron archivos" in capsys.readouterr().err


def test_ingesta_carpeta_dry_run_aplica_y_es_idempotente(
    entorno_captura, tmp_path, capsys
):
    uuid, sidecar = _sidecar_para(entorno_captura)
    carpeta = tmp_path / "material"
    carpeta.mkdir()
    ruta_json = carpeta / f"captura-{uuid}.json"
    ruta_json.write_bytes(sidecar)
    (carpeta / f"captura-{uuid}.webm").write_bytes(WEBM)

    assert cli.main(["--fuente", "carpeta", "--carpeta", str(carpeta)]) == 2
    assert "No existe una fila" in capsys.readouterr().err

    assert cli.main([
        "--fuente", "carpeta", "--carpeta", str(carpeta), "--registrar",
    ]) == 0
    salida = capsys.readouterr().out
    assert "[dry-run]" in salida
    from app.database import SessionLocal
    from app.models import DeveloperCapture

    with SessionLocal() as db:
        assert db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).count() == 0

    assert cli.main([
        "--fuente", "carpeta", "--carpeta", str(carpeta), "--registrar", "--aplicar",
    ]) == 0
    fila = _fila(uuid)
    assert fila.ingestado_at is not None
    assert fila.ingested_from == "manual"
    assert fila.dataset_version is None
    assert fila.email_status == "no_enviado"
    assert fila.label_status == "pendiente_confirmacion"
    marca = fila.ingestado_at

    assert cli.main([
        "--fuente", "carpeta", "--carpeta", str(carpeta), "--aplicar",
    ]) == 0
    assert "Sin cambios" in capsys.readouterr().out
    assert _fila(uuid).ingestado_at == marca


def test_ingesta_carpeta_rechaza_video_alterado(entorno_captura, tmp_path, capsys):
    uuid, sidecar = _sidecar_para(entorno_captura)
    carpeta = tmp_path / "material"
    carpeta.mkdir()
    (carpeta / f"captura-{uuid}.json").write_bytes(sidecar)
    (carpeta / f"captura-{uuid}.webm").write_bytes(WEBM + b"alterado")
    assert cli.main([
        "--fuente", "carpeta", "--carpeta", str(carpeta), "--registrar", "--aplicar",
    ]) == 2
    assert "no coincide" in capsys.readouterr().err
    from app.database import SessionLocal
    from app.models import DeveloperCapture

    with SessionLocal() as db:
        assert db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).count() == 0


def test_ingesta_correo_aplica_staging_y_mantiene_correlacion(
    entorno_captura, tmp_path, monkeypatch, capsys
):
    uuid, sidecar = _sidecar_para(entorno_captura)
    message_id = f"<captura-{uuid[:8]}@vie-app.co>"
    _crear_fila_app(entorno_captura, uuid, sidecar, message_id)
    raw = _construir_correo(sidecar, uuid=uuid, message_id=message_id)
    staging = tmp_path / "staging"
    monkeypatch.setenv("VIE_CORREO_IMAP_HOST", "imap.example.test")
    monkeypatch.setenv("VIE_CORREO_IMAP_USUARIO", "notificaciones@vie-app.co")
    monkeypatch.setenv("VIE_CORREO_IMAP_PASSWORD", "app-password")
    monkeypatch.setenv("VIE_CORREO_IMAP_CARPETAS", "INBOX")
    monkeypatch.setenv("VIE_CORREO_STAGING_DIR", str(staging))
    monkeypatch.setattr(
        cli.ingesta,
        "leer_correos_imap",
        lambda config, limite=20: [{"carpeta": "INBOX", "uid": "7", "raw": raw}],
    )

    assert cli.main(["--fuente", "correo"]) == 0
    salida = capsys.readouterr().out
    assert "[dry-run]" in salida
    assert not staging.exists()
    assert _fila(uuid).ingestado_at is None

    assert cli.main(["--fuente", "correo", "--aplicar"]) == 0
    fila = _fila(uuid)
    assert fila.ingestado_at is not None
    assert fila.ingested_from == "manual"
    assert fila.email_status == "enviado"
    assert fila.email_message_id == message_id
    assert fila.label_status == "pendiente_confirmacion"
    marca = fila.ingestado_at

    carpeta_staging = ingesta.staging_dir(staging, uuid, message_id)
    assert (carpeta_staging / f"captura-{uuid}.json").read_bytes() == sidecar
    assert (carpeta_staging / f"captura-{uuid}.webm").read_bytes() == WEBM
    manifiesto = json.loads((carpeta_staging / "manifiesto.json").read_text(encoding="utf-8"))
    assert manifiesto["message_id"] == message_id
    assert manifiesto["remitente"] == "notificaciones@vie-app.co"
    assert manifiesto["uuid"] == uuid
    assert manifiesto["video_sha256"] == hashlib.sha256(WEBM).hexdigest()
    assert manifiesto["autenticacion"] == "buzon_propio"

    assert cli.main(["--fuente", "correo", "--aplicar"]) == 0
    assert "reutilizado" in capsys.readouterr().out
    assert _fila(uuid).ingestado_at == marca


def test_ingesta_correo_completa_correlacion_en_fila_registrada_por_carpeta(
    entorno_captura, tmp_path, monkeypatch, capsys
):
    uuid, sidecar = _sidecar_para(entorno_captura)
    carpeta = tmp_path / "material"
    carpeta.mkdir()
    (carpeta / f"captura-{uuid}.json").write_bytes(sidecar)
    (carpeta / f"captura-{uuid}.webm").write_bytes(WEBM)
    assert cli.main([
        "--fuente", "carpeta", "--carpeta", str(carpeta), "--registrar", "--aplicar",
    ]) == 0
    marca = _fila(uuid).ingestado_at
    assert _fila(uuid).email_status == "no_enviado"

    message_id = f"<captura-{uuid[:8]}@vie-app.co>"
    raw = _construir_correo(sidecar, uuid=uuid, message_id=message_id)
    monkeypatch.setenv("VIE_CORREO_IMAP_HOST", "imap.example.test")
    monkeypatch.setenv("VIE_CORREO_IMAP_USUARIO", "notificaciones@vie-app.co")
    monkeypatch.setenv("VIE_CORREO_IMAP_PASSWORD", "app-password")
    monkeypatch.setenv("VIE_CORREO_STAGING_DIR", str(tmp_path / "staging"))
    monkeypatch.setattr(
        cli.ingesta,
        "leer_correos_imap",
        lambda config, limite=20: [{"carpeta": "INBOX", "uid": "11", "raw": raw}],
    )
    assert cli.main(["--fuente", "correo", "--aplicar"]) == 0
    fila = _fila(uuid)
    assert fila.ingestado_at == marca
    assert fila.email_status == "enviado"
    assert fila.email_message_id == message_id
    assert fila.email_enviado_at is not None
    assert "Correo correlacionado" in capsys.readouterr().out


def test_ingesta_correo_dry_run_valida_staging_existente_y_cuota(
    entorno_captura, tmp_path, monkeypatch, capsys
):
    uuid, sidecar = _sidecar_para(entorno_captura)
    message_id = f"<captura-{uuid[:8]}@vie-app.co>"
    _crear_fila_app(entorno_captura, uuid, sidecar, message_id)
    raw = _construir_correo(sidecar, uuid=uuid, message_id=message_id)
    staging = tmp_path / "staging"
    monkeypatch.setenv("VIE_CORREO_IMAP_HOST", "imap.example.test")
    monkeypatch.setenv("VIE_CORREO_IMAP_USUARIO", "notificaciones@vie-app.co")
    monkeypatch.setenv("VIE_CORREO_IMAP_PASSWORD", "app-password")
    monkeypatch.setenv("VIE_CORREO_STAGING_DIR", str(staging))
    monkeypatch.setattr(
        cli.ingesta,
        "leer_correos_imap",
        lambda config, limite=20: [{"carpeta": "INBOX", "uid": "12", "raw": raw}],
    )

    correo = _parsear(
        raw,
        buzon_usuario="notificaciones@vie-app.co",
        remitentes={"notificaciones@vie-app.co"},
    )
    carpeta, _ = ingesta.guardar_en_staging(staging, correo)
    (carpeta / correo["json_nombre"]).write_bytes(b"alterado")
    assert cli.main(["--fuente", "correo"]) == 2
    assert "staging" in capsys.readouterr().err.lower()
    assert _fila(uuid).ingestado_at is None

    from app.database import SessionLocal
    from app.models import DeveloperCapture

    with SessionLocal() as db:
        db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).delete()
        db.commit()
    staging_cuota = tmp_path / "staging_cuota"
    monkeypatch.setenv("VIE_CORREO_STAGING_DIR", str(staging_cuota))
    monkeypatch.setenv("VIE_CORREO_STAGING_MAX_BYTES", "10")
    assert cli.main(["--fuente", "correo"]) == 2
    assert "staging" in capsys.readouterr().err.lower()
    assert not ingesta.staging_dir(staging_cuota, uuid, message_id).exists()


def test_ingesta_correo_rechaza_message_id_distinto_y_no_cambia_fila(
    entorno_captura, tmp_path, monkeypatch, capsys
):
    uuid, sidecar = _sidecar_para(entorno_captura)
    registrado = f"<captura-{uuid[:8]}@vie-app.co>"
    _crear_fila_app(entorno_captura, uuid, sidecar, registrado)
    otro = f"<otro-{uuid[:8]}@vie-app.co>"
    raw = _construir_correo(sidecar, uuid=uuid, message_id=otro)
    monkeypatch.setenv("VIE_CORREO_IMAP_HOST", "imap.example.test")
    monkeypatch.setenv("VIE_CORREO_IMAP_USUARIO", "notificaciones@vie-app.co")
    monkeypatch.setenv("VIE_CORREO_IMAP_PASSWORD", "app-password")
    monkeypatch.setenv("VIE_CORREO_STAGING_DIR", str(tmp_path / "staging"))
    monkeypatch.setattr(
        cli.ingesta,
        "leer_correos_imap",
        lambda config, limite=20: [{"carpeta": "INBOX", "uid": "8", "raw": raw}],
    )
    assert cli.main(["--fuente", "correo", "--aplicar"]) == 2
    assert "Message-ID" in capsys.readouterr().err
    assert _fila(uuid).ingestado_at is None
    assert not ingesta.staging_dir(tmp_path / "staging", uuid, otro).exists()


def test_ingesta_correo_registra_fila_ausente_y_rechaza_remitente_ajeno(
    entorno_captura, tmp_path, monkeypatch, capsys
):
    uuid, sidecar = _sidecar_para(entorno_captura)
    message_id = f"<captura-{uuid[:8]}@vie-app.co>"
    raw = _construir_correo(sidecar, uuid=uuid, message_id=message_id)
    monkeypatch.setenv("VIE_CORREO_IMAP_HOST", "imap.example.test")
    monkeypatch.setenv("VIE_CORREO_IMAP_USUARIO", "notificaciones@vie-app.co")
    monkeypatch.setenv("VIE_CORREO_IMAP_PASSWORD", "app-password")
    monkeypatch.setenv("VIE_CORREO_STAGING_DIR", str(tmp_path / "staging"))
    monkeypatch.setattr(
        cli.ingesta,
        "leer_correos_imap",
        lambda config, limite=20: [{"carpeta": "INBOX", "uid": "9", "raw": raw}],
    )
    assert cli.main(["--fuente", "correo", "--aplicar"]) == 2
    assert "Usa --registrar" in capsys.readouterr().err

    assert cli.main(["--fuente", "correo", "--aplicar", "--registrar"]) == 0
    fila = _fila(uuid)
    assert fila.ingestado_at is not None
    assert fila.email_status == "enviado"
    assert fila.email_message_id == message_id
    assert fila.ingested_from == "manual"

    uuid_ajeno, sidecar_ajeno = _sidecar_para(entorno_captura)
    ajeno = _construir_correo(
        sidecar_ajeno,
        uuid=uuid_ajeno,
        remitente="intruso@vie-app.co",
    )
    monkeypatch.setattr(
        cli.ingesta,
        "leer_correos_imap",
        lambda config, limite=20: [{"carpeta": "INBOX", "uid": "10", "raw": ajeno}],
    )
    assert cli.main(["--fuente", "correo", "--aplicar", "--registrar"]) == 2
    assert "remitente" in capsys.readouterr().err
    from app.database import SessionLocal
    from app.models import DeveloperCapture

    with SessionLocal() as db:
        assert db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid_ajeno).count() == 0


def test_configuracion_imap_prioriza_entorno_y_usa_smtp_de_la_app(monkeypatch):
    env = {
        "VIE_CORREO_IMAP_HOST": "imap.example.test",
        "VIE_CORREO_IMAP_USUARIO": "notificaciones@vie-app.co",
        "VIE_CORREO_IMAP_PASSWORD": "app-password",
        "VIE_CORREO_IMAP_CARPETAS": "INBOX, [Gmail]/Sent Mail",
        "VIE_CORREO_STAGING_DIR": "ignored/staging-test",
    }
    config = ingesta.configuracion_imap(env)
    assert config["host"] == "imap.example.test"
    assert config["puerto"] == 993
    assert config["carpetas"] == ["INBOX", "[Gmail]/Sent Mail"]
    assert config["remitentes"] == {"notificaciones@vie-app.co"}
    assert config["staging_max_bytes"] == ingesta.STAGING_MAX_BYTES_DEFECTO

    monkeypatch.setattr(
        ingesta,
        "_smtp_guardado_app",
        lambda: {
            "host": "smtp.gmail.com",
            "usuario": "notificaciones@vie-app.co",
            "password": "app-password",
        },
    )
    config = ingesta.configuracion_imap({})
    assert config["host"] == "imap.gmail.com"
    assert config["usuario"] == "notificaciones@vie-app.co"
    assert config["password"] == "app-password"


def test_staging_rechaza_cuota_y_no_sobrescribe(entorno_captura, tmp_path):
    uuid, sidecar = _sidecar_para(entorno_captura)
    raw = _construir_correo(sidecar, uuid=uuid)
    correo = _parsear(raw, remitentes={"notificaciones@vie-app.co"})
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        ingesta.guardar_en_staging(tmp_path / "staging", correo, max_bytes=10)
    assert exc.value.codigo == "staging_cuota"
    with pytest.raises(ingesta.CorreoInvalido) as exc:
        ingesta.guardar_en_staging(tmp_path / "staging", correo, max_bytes=1024)
    assert exc.value.codigo == "staging_cuota"
    carpeta, existia = ingesta.guardar_en_staging(
        tmp_path / "staging", correo, max_bytes=1024 * 1024
    )
    assert existia is False
    assert (carpeta / "manifiesto.json").is_file()
    carpeta_reuso, existia = ingesta.guardar_en_staging(
        tmp_path / "staging", correo, max_bytes=1024 * 1024
    )
    assert existia is True
    assert carpeta_reuso == carpeta
    ingesta.descartar_staging(
        carpeta,
        [
            correo["json_nombre"],
            correo.get("video_nombre"),
            "manifiesto.json",
        ],
    )
    assert not carpeta.exists()


def test_leer_correos_imap_usa_peek_y_respeta_limite(monkeypatch):
    llamadas = []

    class ImapFalso:
        def __init__(self, host, puerto, ssl_context=None, timeout=None):
            llamadas.append(("init", host, puerto))

        def login(self, usuario, password):
            llamadas.append(("login", usuario))
            return "OK", [b"ok"]

        def select(self, carpeta, readonly=False):
            llamadas.append(("select", carpeta, readonly))
            return "OK", [b"1"]

        def uid(self, comando, *args):
            llamadas.append(("uid", comando, *args))
            if comando == "SEARCH":
                return "OK", [b"2 9 10"]
            if comando == "FETCH" and args[-1] == "(RFC822.SIZE)":
                return "OK", [b"99 (RFC822.SIZE 100)"]
            if comando == "FETCH":
                return "OK", [(b"9 (BODY[] {3}", b"abc")]
            return "NO", []

        def logout(self):
            llamadas.append(("logout",))
            return "BYE", []

    monkeypatch.setattr(ingesta.imaplib, "IMAP4_SSL", ImapFalso)
    mensajes = ingesta.leer_correos_imap(
        {
            "host": "imap.example.test",
            "puerto": 993,
            "usuario": "notificaciones@vie-app.co",
            "password": "app-password",
            "carpetas": ["INBOX"],
        },
        limite=2,
    )
    assert [m["uid"] for m in mensajes] == ["10", "9"]
    assert all(m["raw"] == b"abc" for m in mensajes)
    assert any(
        c[0] == "uid"
        and c[1] == "FETCH"
        and str(c[-1]).startswith("(BODY.PEEK[]<0.")
        for c in llamadas
    )
    assert any(c[0] == "select" and c[2] is True for c in llamadas)
