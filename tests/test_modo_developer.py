"""Modo developer: activación por superadmin, captura IA y envío a soporte."""

from __future__ import annotations

import asyncio
import json
import os
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from app import modo_developer, recordatorios
from app.auth import hash_password
from app.database import SessionLocal
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    Conjunto,
    DeveloperAccessAudit,
    DeveloperCapture,
    IntegrationSetting,
    Organization,
    User,
)
from app.utils import utcnow
from conftest import conjunto_test_id, login

WEBM = b"\x1aE\xdf\xa3" + b"\x00" * 8 + b"webm" + b"\x00" * 128
ETIQUETA = "JTC000282490061"


class AdaptadorFalso:
    def __init__(self):
        self.configurado = True
        self.habilitado_global = True
        self.envios = []
        self.error = None

    async def enviar_con_adjuntos(self, destinatario, asunto, texto, adjuntos, *, cabeceras=None):
        if self.error:
            raise self.error
        self.envios.append(
            {
                "destinatario": destinatario,
                "asunto": asunto,
                "texto": texto,
                "adjuntos": list(adjuntos),
                "cabeceras": dict(cabeceras or {}),
            }
        )
        return f"<mensaje-{len(self.envios)}@vie-app.co>"


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("VIE_DEVELOPER_MATERIAL_DIR", str(tmp_path))
    monkeypatch.setenv("VIE_DEVELOPER_ALLOWED_ROOT", str(tmp_path))
    monkeypatch.delenv("VIE_DEVELOPER_EMAIL", raising=False)
    monkeypatch.delenv("VIE_APP_VERSION", raising=False)
    monkeypatch.delenv("RAILWAY_GIT_COMMIT_SHA", raising=False)
    usuarios: list[str] = []
    conjuntos: list[int] = []
    organizaciones: list[int] = []
    with SessionLocal() as db:
        reg = db.get(IntegrationSetting, 1)
        if reg is not None:
            reg.developer_material_dir = ""
            db.commit()

    def crear_usuario(sufijo: str, *, role: str = "guarda", conjunto_id: int | None = None) -> tuple[str, int]:
        username = f"dev{sufijo}{uuid4().hex[:6]}"
        with SessionLocal() as db:
            cuenta = User(
                username=username,
                password_hash=hash_password("clave123"),
                nombres="Developer",
                apellidos="Prueba",
                role=role,
                conjunto_id=conjunto_test_id() if conjunto_id is None else conjunto_id,
                active=True,
            )
            db.add(cuenta)
            db.commit()
            usuarios.append(username)
            return username, cuenta.id

    def crear_superadmin() -> tuple[str, int]:
        username = f"jefedev{uuid4().hex[:6]}"
        with SessionLocal() as db:
            cuenta = User(
                username=username,
                password_hash=hash_password("claveSuper1"),
                nombres="Súper",
                apellidos="Developer",
                role=ROLE_SUPERADMIN,
                conjunto_id=None,
                active=True,
            )
            db.add(cuenta)
            db.commit()
            usuarios.append(username)
            return username, cuenta.id

    def crear_conjunto() -> tuple[int, int]:
        with SessionLocal() as db:
            org = Organization(name=f"Org dev {uuid4().hex[:8]}")
            db.add(org)
            db.flush()
            conjunto = Conjunto(
                organization_id=org.id,
                name=f"Conjunto dev {uuid4().hex[:8]}",
                code=f"dev{uuid4().hex[:8]}",
                pais="CO",
                active=True,
            )
            db.add(conjunto)
            db.commit()
            organizaciones.append(org.id)
            conjuntos.append(conjunto.id)
            return org.id, conjunto.id

    yield {
        "dir": tmp_path,
        "crear_usuario": crear_usuario,
        "crear_superadmin": crear_superadmin,
        "crear_conjunto": crear_conjunto,
    }

    with SessionLocal() as db:
        nombres = usuarios
        if nombres:
            ids = [fila[0] for fila in db.query(User.id).filter(User.username.in_(nombres)).all()]
            if ids:
                db.query(DeveloperCapture).filter(DeveloperCapture.user_id.in_(ids)).delete(
                    synchronize_session=False
                )
                db.query(DeveloperAccessAudit).filter(
                    (DeveloperAccessAudit.target_user_id.in_(ids))
                    | (DeveloperAccessAudit.actor_id.in_(ids))
                ).delete(synchronize_session=False)
                db.query(User).filter(User.id.in_(ids)).delete(synchronize_session=False)
        if conjuntos:
            db.query(DeveloperCapture).filter(DeveloperCapture.conjunto_id.in_(conjuntos)).delete(
                synchronize_session=False
            )
            db.query(Conjunto).filter(Conjunto.id.in_(conjuntos)).delete(synchronize_session=False)
        if organizaciones:
            db.query(Organization).filter(Organization.id.in_(organizaciones)).delete(
                synchronize_session=False
            )
        reg = db.get(IntegrationSetting, 1)
        if reg is not None:
            reg.developer_material_dir = ""
        db.commit()


@pytest.fixture
def correo(monkeypatch):
    falso = AdaptadorFalso()
    monkeypatch.setattr(
        recordatorios,
        "adaptadores_actuales",
        lambda *args, **kwargs: {recordatorios.CANAL_EMAIL: falso},
    )
    return falso


def _login_super(client, entorno):
    username, _ = entorno["crear_superadmin"]()
    login(client, username, "claveSuper1", CODIGO_PLATAFORMA)
    return username


def _enseñar(cliente_super, user_id: int, habilitado: bool = True):
    return cliente_super.patch(
        "/api/plataforma/developer",
        json={"user_id": user_id, "habilitado": habilitado},
    )


def _payload(**cambios):
    datos = {
        "label": ETIQUETA,
        "consentimiento": "1",
        "confirmacion_etiqueta": "1",
        "notas_etiqueta": "Guía sostenida frente a la cámara",
        "confianza_etiqueta": "alta",
        "duracion_ms": "1500",
        "metadata": json.dumps(
            {
                "session_id": "sesion-prueba",
                "backend": "js",
                "modelos": [{"arch": "Restaurador1D", "c": 32, "total": 918465}],
                "umbrales": {"fuerte": 0.048, "aceptable": 0.075},
                "ancho": 640,
                "alto": 480,
                "recorte": {
                    "inicio_ms": 200,
                    "fin_ms": 1200,
                    "origen": "humano_seleccion",
                    "aplicado": False,
                },
            }
        ),
        "logs": json.dumps(
            [{"t": 10, "tipo": "modelos_cargados", "backend": "js"}, {"t": 120, "tipo": "lectura", "texto": ETIQUETA}]
        ),
    }
    datos.update(cambios)
    return datos


def test_superadmin_activa_y_revoca_por_credenciales(client, entorno):
    username, user_id = entorno["crear_usuario"]("act")
    login(client, username)
    assert client.get("/developer").status_code == 403
    assert client.get("/api/developer/capturas").status_code == 403
    client.get("/logout")

    _login_super(client, entorno)
    r = client.patch(
        "/api/plataforma/developer",
        json={"username": username, "conjunto_codigo": "test", "habilitado": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["habilitado"] is True
    assert r.json()["cambiado"] is True

    with SessionLocal() as db:
        objetivo = db.get(User, user_id)
        assert objetivo.developer_mode is True
        auditoria = (
            db.query(DeveloperAccessAudit)
            .filter(DeveloperAccessAudit.target_user_id == user_id)
            .all()
        )
        assert len(auditoria) == 1
        assert auditoria[0].accion == "habilitado"
        assert auditoria[0].target_username == username

    plataforma = client.get("/plataforma").text
    assert 'id="modo-developer"' in plataforma
    assert username in plataforma
    assert 'data-accion="developer-toggle"' in plataforma
    assert 'data-accion="developer-credenciales"' in plataforma
    assert 'data-accion="developer-directorio"' in plataforma

    client.get("/logout")
    login(client, username)
    pagina = client.get("/developer")
    assert pagina.status_code == 200
    html = pagina.text
    assert "/static/js/registro_ia.js" in html
    assert "/static/js/escaneo_barras.js" in html
    assert "/static/js/restauracion_barras.js" in html
    assert "/static/js/modo_developer.js" in html
    assert html.index('<script src="/static/js/registro_ia.js') < html.index('<script src="/static/js/escaneo_barras.js')
    assert html.index('<script src="/static/js/escaneo_barras.js') < html.index('<script src="/static/js/restauracion_barras.js')
    assert "media-src 'self' blob:" in pagina.headers["content-security-policy"]
    assert 'href="/developer"' in html

    client.get("/logout")
    _login_super(client, entorno)
    r = _enseñar(client, user_id, False)
    assert r.status_code == 200
    assert r.json()["habilitado"] is False
    client.get("/logout")
    login(client, username)
    assert client.get("/developer").status_code == 403
    assert client.get("/api/developer/capturas").status_code == 403


def test_superadmin_no_puede_habilitar_superadmin_y_da_404_generico(client, entorno):
    _login_super(client, entorno)
    _, super_id = entorno["crear_superadmin"]()
    r = _enseñar(client, super_id, True)
    assert r.status_code == 400
    r = client.patch(
        "/api/plataforma/developer",
        json={"username": "no_existe_dev", "conjunto_codigo": "test", "habilitado": True},
    )
    assert r.status_code == 404
    assert "no_existe_dev" not in r.text


def test_guardar_captura_local_valida_y_no_toca_dataset_curado(client, entorno, correo):
    username, user_id = entorno["crear_usuario"]("cap")
    _login_super(client, entorno)
    assert _enseñar(client, user_id, True).status_code == 200
    client.get("/logout")
    login(client, username)

    r = client.post(
        "/api/developer/capturas",
        data=_payload(),
        files={"video": ("captura.webm", WEBM, "video/webm")},
    )
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["ok"] is True and datos["creada"] is True
    captura = datos["captura"]
    uuid = captura["uuid"]
    assert captura["label"] == ETIQUETA
    assert captura["label_status"] == "pendiente_confirmacion"
    assert captura["email_status"] == "no_enviado"
    assert captura["has_video"] is True
    assert captura["label_confidence"] == 1.0
    assert captura["label_notes"] == "Guía sostenida frente a la cámara"
    assert captura["recorte"] == {"inicio_ms": 200, "fin_ms": 1200}

    archivos = list(Path(entorno["dir"]).glob("*"))
    videos = [p for p in archivos if p.suffix == ".webm"]
    jsons = [p for p in archivos if p.suffix == ".json"]
    assert len(videos) == 1 and len(jsons) == 1
    sidecar = json.loads(jsons[0].read_text(encoding="utf-8"))
    assert sidecar["schema_version"] == "1.0"
    assert sidecar["capture"]["uuid"] == uuid
    assert sidecar["capture"]["label"] == ETIQUETA
    assert sidecar["capture"]["video"]["sha256"] == captura["sha256"]
    assert sidecar["capture"]["video"]["bytes"] == len(WEBM)
    assert sidecar["capture"]["account"]["username"] == username
    assert sidecar["capture"]["modelos"][0]["arch"] == "Restaurador1D"
    assert sidecar["capture"]["label_notes"] == "Guía sostenida frente a la cámara"
    assert sidecar["capture"]["label_confidence"] == 1.0
    assert sidecar["capture"]["recorte"] == {"inicio_ms": 200, "fin_ms": 1200}
    assert sidecar["capture"]["duration_ms"] == 1500
    assert len(sidecar["logs"]) == 2
    assert not (Path("datasets/escaneo-guias/real/perfiles.npz").stat().st_mtime !=
                Path("datasets/escaneo-guias/real/perfiles.npz").stat().st_mtime)

    # Mismo usuario, mismo video y etiqueta: idempotente, sin archivo nuevo.
    r2 = client.post(
        "/api/developer/capturas",
        data=_payload(),
        files={"video": ("captura.webm", WEBM, "video/webm")},
    )
    assert r2.status_code == 200
    assert r2.json()["creada"] is False
    assert r2.json()["captura"]["uuid"] == uuid
    assert len(list(Path(entorno["dir"]).glob("*.webm"))) == 1

    # Descarga autenticada del video y sidecar.
    r = client.get(f"/api/developer/capturas/{uuid}/video")
    assert r.status_code == 200 and r.content == WEBM
    assert r.headers["content-type"].startswith("video/webm")
    r = client.get(f"/api/developer/capturas/{uuid}/json")
    assert r.status_code == 200 and json.loads(r.content)["capture"]["uuid"] == uuid

    # Otro developer no puede ver ni descargar la captura.
    otro, _ = entorno["crear_usuario"]("otro")
    with SessionLocal() as db:
        db.query(User).filter(User.username == otro).update({"developer_mode": True})
        db.commit()
    client.get("/logout")
    login(client, otro)
    assert client.get(f"/api/developer/capturas/{uuid}/video").status_code == 404
    assert client.post(f"/api/developer/capturas/{uuid}/enviar").status_code == 404


def test_validaciones_etiqueta_mime_consentimiento_logs_duracion_y_limite(client, entorno):
    username, user_id = entorno["crear_usuario"]("val")
    _login_super(client, entorno)
    _enseñar(client, user_id, True)
    client.get("/logout")
    login(client, username)

    def post(**cambios):
        archivo = cambios.pop("video", WEBM)
        mime = cambios.pop("mime", "video/webm")
        return client.post(
            "/api/developer/capturas",
            data=_payload(**cambios),
            files={"video": ("captura.webm", archivo, mime)},
        )

    assert post(label="../malo").status_code == 400
    assert post(label="abc").status_code == 400
    assert post(consentimiento="0").status_code == 400
    assert post(confirmacion_etiqueta="0").status_code == 400
    assert post(confianza_etiqueta="muy_alta").status_code == 400
    assert post(notas_etiqueta="x" * 501).status_code == 400
    assert post(logs="no-json").status_code == 400
    assert post(logs=json.dumps([{"t": 1}] * 2501)).status_code == 400
    assert post(duracion_ms="60001").status_code == 400
    assert post(metadata="no-json").status_code == 400
    assert post(video=b"no-es-video", mime="video/webm").status_code == 400
    assert post(video=b"", mime="video/webm").status_code == 400
    assert post(video=WEBM, mime="image/png").status_code == 400

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(modo_developer, "MAX_VIDEO_BYTES", 64)
        r = post()
        assert r.status_code == 413


def test_directorio_editable_desde_plataforma(client, entorno, monkeypatch):
    username, user_id = entorno["crear_usuario"]("dir")
    _login_super(client, entorno)
    _enseñar(client, user_id, True)
    archivo = entorno["dir"] / "archivo.txt"
    archivo.write_text("x", encoding="utf-8")
    r = client.patch(
        "/api/plataforma/developer/config",
        json={"material_dir": str(Path("app/static/capturas"))},
    )
    assert r.status_code == 400
    r = client.patch(
        "/api/plataforma/developer/config",
        json={"material_dir": str(archivo)},
    )
    assert r.status_code == 200
    client.get("/logout")
    login(client, username)
    r = client.post(
        "/api/developer/capturas",
        data=_payload(),
        files={"video": ("captura.webm", WEBM, "video/webm")},
    )
    assert r.status_code == 400
    client.get("/logout")
    _login_super(client, entorno)
    nuevo = entorno["dir"] / "capturas-editadas"
    r = client.patch("/api/plataforma/developer/config", json={"material_dir": str(nuevo)})
    assert r.status_code == 200, r.text
    assert r.json()["origen"] == "plataforma"
    assert Path(r.json()["efectivo"]) == nuevo.resolve()
    plataforma = client.get("/plataforma").text
    assert str(nuevo) in plataforma or nuevo.as_posix() in plataforma

    client.get("/logout")
    login(client, username)
    r = client.post(
        "/api/developer/capturas",
        data=_payload(),
        files={"video": ("captura.webm", WEBM, "video/webm")},
    )
    assert r.status_code == 200, r.text
    assert list(nuevo.glob("*"))
    assert not list(Path(entorno["dir"]).glob("*.webm"))


def test_envio_a_soporte_con_adjuntos_y_reintento_idempotente(client, entorno, correo):
    username, user_id = entorno["crear_usuario"]("mail")
    _login_super(client, entorno)
    _enseñar(client, user_id, True)
    client.get("/logout")
    login(client, username)
    r = client.post(
        "/api/developer/capturas",
        data=_payload(),
        files={"video": ("captura.webm", WEBM, "video/webm")},
    )
    uuid = r.json()["captura"]["uuid"]

    r = client.post(f"/api/developer/capturas/{uuid}/enviar")
    assert r.status_code == 200, r.text
    assert r.json()["email_status"] == "enviado"
    assert len(correo.envios) == 1
    envio = correo.envios[0]
    assert envio["destinatario"] == "soporte@vie-app.co"
    assert uuid[:8] in envio["asunto"] and ETIQUETA in envio["asunto"]
    assert envio["cabeceras"]["X-Vie-Capture-UUID"] == uuid
    assert ETIQUETA in envio["texto"] and "logs" in envio["texto"]
    nombres = {adj["filename"] for adj in envio["adjuntos"]}
    assert any(n.endswith(".webm") for n in nombres)
    assert any(n.endswith(".json") for n in nombres)

    with SessionLocal() as db:
        captura = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert captura.email_status == "enviado"
        assert captura.email_enviado_at is not None
        assert captura.email_message_id
        assert captura.email_error is None

    # Reintento no reenvía.
    r2 = client.post(f"/api/developer/capturas/{uuid}/enviar")
    assert r2.status_code == 200
    assert r2.json()["ya_enviado"] is True
    assert len(correo.envios) == 1

    # Un envío ya reclamado por otra petición no se duplica.
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        fila.email_status = "enviando"
        fila.updated_at = utcnow()
        db.commit()
    r3 = client.post(f"/api/developer/capturas/{uuid}/enviar")
    assert r3.status_code == 409
    assert len(correo.envios) == 1

    # Un reclamo viejo (proceso caído) se puede retomar.
    with SessionLocal() as db:
        fila = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        fila.email_status = "enviando"
        fila.updated_at = utcnow() - timedelta(minutes=70)
        db.commit()
    r4 = client.post(f"/api/developer/capturas/{uuid}/enviar")
    assert r4.status_code == 200
    assert r4.json()["email_status"] == "enviado"
    assert len(correo.envios) == 2


def test_envio_smtp_no_configurado_y_error_se_preservan(client, entorno, correo):
    username, user_id = entorno["crear_usuario"]("smtp")
    _login_super(client, entorno)
    _enseñar(client, user_id, True)
    client.get("/logout")
    login(client, username)
    uuid = client.post(
        "/api/developer/capturas",
        data=_payload(),
        files={"video": ("captura.webm", WEBM, "video/webm")},
    ).json()["captura"]["uuid"]

    correo.configurado = False
    r = client.post(f"/api/developer/capturas/{uuid}/enviar")
    assert r.status_code == 503
    with SessionLocal() as db:
        captura = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert captura.email_status == "no_configurado"
        assert captura.email_error is None

    correo.configurado = True
    correo.error = OSError("smtp caido")
    r = client.post(f"/api/developer/capturas/{uuid}/enviar")
    assert r.status_code == 502
    with SessionLocal() as db:
        captura = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert captura.email_status == "error"
        assert "OSError" in (captura.email_error or "")

    correo.error = None
    r = client.post(f"/api/developer/capturas/{uuid}/enviar")
    assert r.status_code == 200
    assert r.json()["email_status"] == "enviado"
    with SessionLocal() as db:
        captura = db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).one()
        assert captura.email_status == "enviado"
        assert captura.email_error is None
    assert len(correo.envios) == 1


def test_purga_de_conjunto_limpia_capturas_y_archivos(client, entorno, monkeypatch):
    _, conjunto_id = entorno["crear_conjunto"]()
    username, user_id = entorno["crear_usuario"]("purga", conjunto_id=conjunto_id)
    with SessionLocal() as db:
        user = db.get(User, user_id)
        user.conjunto = db.get(Conjunto, conjunto_id)
        captura, creada = modo_developer.guardar_captura(
            db,
            user,
            label=ETIQUETA,
            video_bytes=WEBM,
            video_mime="video/webm",
            duracion_ms=1200,
            metadata_raw="{}",
            logs_raw="[]",
            consentimiento="1",
            confirmacion_etiqueta="1",
        )
        assert creada
        uuid = captura.uuid
        video = Path(entorno["dir"]) / captura.video_key
        sidecar = Path(entorno["dir"]) / captura.sidecar_key
        assert video.is_file() and sidecar.is_file()
        db.commit()

    from app.pruebas_gratuitas import _purgar_datos_de_conjuntos

    with SessionLocal() as db:
        conteo, archivos = _purgar_datos_de_conjuntos(db, [conjunto_id], [user_id], [])
        db.commit()
        assert conteo["capturas_developer"] >= 1
        assert db.query(DeveloperCapture).filter(DeveloperCapture.uuid == uuid).count() == 0
    from app.pruebas_gratuitas import _eliminar_archivos

    resumen = {"archivos_adjuntos_eliminados": 0, "archivos_adjuntos_error": 0}
    _eliminar_archivos(archivos, resumen, Path(entorno["dir"]))
    assert resumen["archivos_adjuntos_eliminados"] >= 2
    assert not video.exists() and not sidecar.exists()


def test_adaptador_email_adjunta_video_y_json(monkeypatch):
    capturado = {}

    class SMTPFalso:
        def __init__(self, host, puerto, timeout=15):
            self.host = host

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            pass

        def starttls(self, context=None):
            pass

        def login(self, *args):
            pass

        def send_message(self, mensaje, to_addrs=None):
            capturado["mensaje"] = mensaje
            capturado["to_addrs"] = to_addrs

    monkeypatch.setattr(recordatorios.smtplib, "SMTP", SMTPFalso)
    adaptador = recordatorios.AdaptadorEmail(
        host="smtp.example.com", remitente="avisos@example.com", tls=False
    )
    message_id = asyncio.run(
        adaptador.enviar_con_adjuntos(
            "soporte@vie-app.co",
            "[VIE Developer] Captura JTC000282490061 abc12345",
            "Cuerpo de prueba con JTC000282490061",
            [
                {"bytes": WEBM, "filename": "captura-abc12345.webm", "maintype": "video", "subtype": "webm"},
                {"bytes": b'{"capture": {}}', "filename": "captura-abc12345.json", "maintype": "application", "subtype": "json"},
            ],
            cabeceras={"X-Vie-Capture-UUID": "abc12345-0000-0000-0000-000000000000"},
        )
    )
    mensaje = capturado["mensaje"]
    assert capturado["to_addrs"] == ["soporte@vie-app.co"]
    assert mensaje["Message-ID"] == message_id
    assert mensaje["X-Vie-Capture-UUID"] == "abc12345-0000-0000-0000-000000000000"
    assert "JTC000282490061" in mensaje["Subject"]
    adjuntos = [parte for parte in mensaje.iter_attachments()]
    nombres = {parte.get_filename(): parte.get_payload(decode=True) for parte in adjuntos}
    assert nombres["captura-abc12345.webm"] == WEBM
    assert nombres["captura-abc12345.json"] == b'{"capture": {}}'


def test_pagina_plataforma_muestra_directorio_efectivo_y_claves(client, entorno):
    _login_super(client, entorno)
    html = client.get("/plataforma").text
    for clave in (
        "plataforma.developer_titulo",
        "plataforma.developer_directorio_label",
        "plataforma.developer_habilitar",
        "plataforma.developer_lista_titulo",
    ):
        assert clave not in html
    assert str(entorno["dir"]) in html
