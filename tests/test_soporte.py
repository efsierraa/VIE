"""Reportes de soporte: guardado, publicación en GitHub y alcance por conjunto.

GitHub se simula con un `ThreadingHTTPServer` local; ninguna prueba abre red
real. Las variables del canal se parchean por prueba y los adjuntos van a un
`tmp_path` distinto en cada una.
"""

import io
import json
import os
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image

from conftest import conjunto_test_id, login
from app.auth import hash_password
from app.database import SessionLocal
from app.models import (
    Conjunto,
    Feedback,
    FeedbackAttachment,
    Organization,
    User,
)

REPO = "prueba/VIE"


def _png() -> bytes:
    salida = io.BytesIO()
    Image.new("RGB", (1, 1), (220, 40, 40)).save(salida, "PNG")
    return salida.getvalue()


def _datos(**cambios) -> dict:
    datos = {
        "kind": "error",
        "title": "Falla al abrir paquetes",
        "description": "La pantalla queda en blanco y no permite continuar con la entrega.",
        "page_url": "/guarda/paquetes",
        "consentimiento": "1",
    }
    datos.update(cambios)
    return datos


def _enviar(client, datos=None, archivos=None, **cambios):
    return client.post(
        "/api/feedback",
        data=_datos(**(datos or {})),
        files=archivos,
    )


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("VIE_FEEDBACK_DIR", str(tmp_path / "feedback"))
    for variable in (
        "VIE_GITHUB_TOKEN",
        "VIE_GITHUB_REPO",
        "VIE_GITHUB_API_URL",
        "VIE_GITHUB_UPLOADS_URL",
        "VIE_APP_VERSION",
        "RAILWAY_GIT_COMMIT_SHA",
    ):
        monkeypatch.delenv(variable, raising=False)
    with SessionLocal() as db:
        db.query(FeedbackAttachment).delete()
        db.query(Feedback).delete()
        db.commit()
    yield
    with SessionLocal() as db:
        db.query(FeedbackAttachment).delete()
        db.query(Feedback).delete()
        db.commit()


@pytest.fixture
def github(monkeypatch):
    """Servidor GitHub falso: registra releases, assets e issues en `estado`."""
    estado = {
        "release_id": None,
        "assets": [],
        "issues": [],
        "fallar_release": False,
        "fallar_assets": False,
        "fallar_issues": False,
        "release_carrera": False,
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, formato, *args):  # silencio en la salida de pytest
            return

        def _responder(self, codigo, datos):
            cuerpo = json.dumps(datos).encode()
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def _leer(self):
            largo = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(largo)

        def do_GET(self):
            if self.path == f"/repos/{REPO}/releases/tags/feedback-media":
                if estado["release_id"] is None:
                    self._responder(404, {"message": "Not Found"})
                else:
                    self._responder(200, {"id": estado["release_id"]})
                return
            self._responder(404, {"message": "Not Found"})

        def do_POST(self):
            ruta = urllib.parse.urlsplit(self.path)
            if ruta.path == f"/repos/{REPO}/releases":
                self._leer()
                if estado["fallar_release"]:
                    self._responder(500, {"message": "release caído"})
                    return
                estado["release_id"] = 42
                if estado["release_carrera"]:
                    # Otra petición lo creó entre el GET y este POST.
                    self._responder(422, {"message": "already_exists"})
                    return
                self._responder(201, {"id": 42, "html_url": "https://github.com/release/42"})
                return
            if ruta.path == f"/repos/{REPO}/releases/42/assets":
                nombre = urllib.parse.parse_qs(ruta.query).get("name", [""])[0]
                url_asset = f"{base}/adjuntos/{urllib.parse.quote(nombre)}"
                estado["assets"].append(
                    {
                        "name": nombre,
                        "body": self._leer(),
                        "mime": self.headers.get("Content-Type"),
                        "browser_download_url": url_asset,
                    }
                )
                if estado["fallar_assets"]:
                    self._responder(500, {"message": "asset caído"})
                    return
                self._responder(
                    201,
                    {"name": nombre, "browser_download_url": url_asset},
                )
                return
            if ruta.path == f"/repos/{REPO}/issues":
                estado["issues"].append(json.loads(self._leer()))
                if estado["fallar_issues"]:
                    self._responder(502, {"message": "issue caído"})
                    return
                self._responder(
                    201,
                    {
                        "number": 7,
                        "html_url": "https://github.com/mapacho314/VIE/issues/7",
                    },
                )
                return
            self._responder(404, {"message": "Not Found"})

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    base = f"http://127.0.0.1:{servidor.server_port}"
    monkeypatch.setenv("VIE_GITHUB_TOKEN", "token-de-prueba")
    monkeypatch.setenv("VIE_GITHUB_REPO", REPO)
    monkeypatch.setenv("VIE_GITHUB_API_URL", base)
    monkeypatch.setenv("VIE_GITHUB_UPLOADS_URL", base)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    try:
        yield estado
    finally:
        servidor.shutdown()
        servidor.server_close()
        hilo.join(timeout=2)


@pytest.fixture
def segundo_conjunto():
    """Otro conjunto con su admin, más un superadministrador de plataforma."""
    with SessionLocal() as db:
        org = Organization(name="Organización Soporte Otra")
        conjunto = Conjunto(
            name="Conjunto Soporte Otro", code="soporte-otro", organization=org
        )
        admin_otro = User(
            username="admin_soporte_otro",
            password_hash=hash_password("clave123"),
            nombres="Admin",
            apellidos="Otro",
            role="admin",
            conjunto=conjunto,
        )
        superadmin = User(
            username="super_soporte",
            password_hash=hash_password("clave123"),
            nombres="Super",
            apellidos="Soporte",
            role="superadmin",
        )
        db.add_all([org, conjunto, admin_otro, superadmin])
        db.commit()
        ids = (org.id, conjunto.id, admin_otro.id, superadmin.id)
    yield
    with SessionLocal() as db:
        reportes = [
            fila[0]
            for fila in db.query(Feedback.id)
            .filter(Feedback.user_id.in_((ids[2], ids[3])))
            .all()
        ]
        if reportes:
            db.query(FeedbackAttachment).filter(
                FeedbackAttachment.feedback_id.in_(reportes)
            ).delete(synchronize_session=False)
        db.query(Feedback).filter(Feedback.user_id.in_((ids[2], ids[3]))).delete(
            synchronize_session=False
        )
        db.query(User).filter(User.id.in_((ids[2], ids[3]))).delete(
            synchronize_session=False
        )
        db.query(Conjunto).filter(Conjunto.id == ids[1]).delete(
            synchronize_session=False
        )
        db.query(Organization).filter(Organization.id == ids[0]).delete(
            synchronize_session=False
        )
        db.commit()


def test_residente_envia_reporte_con_imagen_sin_token(client, monkeypatch):
    monkeypatch.setenv("VIE_APP_VERSION", "v-prueba")
    png = _png()
    login(client, "residente1")

    respuesta = _enviar(
        client,
        archivos=[("archivos", ("captura.png", png, "image/png"))],
    )

    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["ok"] is True
    assert cuerpo["estado"] == "pendiente"
    assert cuerpo["issue_url"] is None
    assert len(cuerpo["adjuntos"]) == 1

    with SessionLocal() as db:
        reporte = db.query(Feedback).one()
        adjunto = db.query(FeedbackAttachment).one()
        assert reporte.uuid == cuerpo["uuid"]
        assert reporte.user_id is not None
        assert reporte.username == "residente1"
        assert reporte.role == "residente"
        assert reporte.conjunto_id == conjunto_test_id()
        assert reporte.app_version == "v-prueba"
        assert reporte.status == "pendiente"
        assert reporte.error and "VIE_GITHUB_TOKEN" in reporte.error
        assert adjunto.feedback_id == reporte.id
        assert adjunto.filename == "captura.png"
        assert adjunto.mime == "image/png"
        assert adjunto.size == len(png)
        assert adjunto.public_url is None
        ruta = Path(os.environ["VIE_FEEDBACK_DIR"]) / adjunto.storage_key
        assert ruta.is_file()
        assert ruta.read_bytes() == png
        assert ruta.parent.name == "feedback"


def test_issue_creado_con_contexto_y_assets(client, github):
    png = _png()
    login(client, "residente1")
    datos = {
        "title": "Falla de @admin1 en paquetes",
        "description": "Al abrir la pantalla de paquetes todo queda en blanco. @admin1 tampoco puede continuar.",
        "page_url": "/guarda/paquetes?torre=3",
    }

    respuesta = _enviar(
        client,
        datos=datos,
        archivos=[("archivos", ("captura.png", png, "image/png"))],
    )

    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "enviado"
    assert cuerpo["issue_url"] == "https://github.com/mapacho314/VIE/issues/7"
    assert len(github["assets"]) == 1
    assert github["assets"][0]["body"] == png
    assert github["assets"][0]["mime"] == "image/png"
    assert github["assets"][0]["name"].endswith("-captura.png")
    assert len(github["issues"]) == 1
    issue = github["issues"][0]
    assert issue["title"] == "[Soporte] Falla de @\u200badmin1 en paquetes"
    assert "@admin1" not in issue["title"]
    assert "@\u200badmin1" in issue["body"]
    assert datos["description"] in issue["body"].replace("@\u200b", "@")
    assert "/guarda/paquetes?torre=3" in issue["body"]
    assert "residente / residente1" in issue["body"]
    assert "Conjunto Test" in issue["body"]
    url_asset = github["assets"][0]["browser_download_url"]
    assert url_asset in issue["body"]
    assert f"![captura.png]({url_asset})" in issue["body"]

    with SessionLocal() as db:
        adjunto = db.query(FeedbackAttachment).one()
        assert adjunto.public_url == url_asset


def test_reintento_no_duplica_assets(client, github):
    login(client, "residente1")
    github["fallar_issues"] = True
    primera = _enviar(
        client,
        archivos=[("archivos", ("captura.png", _png(), "image/png"))],
    )
    assert primera.status_code == 200, primera.text
    assert primera.json()["estado"] == "error"
    uuid = primera.json()["uuid"]
    assert len(github["assets"]) == 1
    with SessionLocal() as db:
        assert db.query(FeedbackAttachment).one().public_url is not None

    github["fallar_issues"] = False
    login(client, "admin1")
    reintento = client.post(f"/api/admin/feedback/{uuid}/reintentar")

    assert reintento.status_code == 200, reintento.text
    assert reintento.json()["estado"] == "enviado"
    assert reintento.json()["issue_url"] == "https://github.com/mapacho314/VIE/issues/7"
    assert len(github["assets"]) == 1
    assert len(github["issues"]) == 2


def test_release_caido_no_impide_el_issue(client, github):
    login(client, "residente1")
    github["fallar_release"] = True

    respuesta = _enviar(
        client,
        archivos=[("archivos", ("captura.png", _png(), "image/png"))],
    )

    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["estado"] == "enviado"
    assert len(github["issues"]) == 1
    body = github["issues"][0]["body"]
    assert "No se pudieron subir los adjuntos" in body
    assert "captura.png: no se pudo publicar" in body
    with SessionLocal() as db:
        assert db.query(FeedbackAttachment).one().public_url is None


def test_release_creado_por_otra_peticion(client, github):
    login(client, "residente1")
    github["release_carrera"] = True

    respuesta = _enviar(
        client,
        archivos=[("archivos", ("captura.png", _png(), "image/png"))],
    )

    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["estado"] == "enviado"
    assert len(github["assets"]) == 1
    assert len(github["issues"]) == 1


def test_asset_caido_no_impide_el_issue(client, github):
    login(client, "residente1")
    github["fallar_assets"] = True

    respuesta = _enviar(
        client,
        archivos=[("archivos", ("captura.png", _png(), "image/png"))],
    )

    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["estado"] == "enviado"
    assert len(github["issues"]) == 1
    assert "No se pudo subir «captura.png»" in github["issues"][0]["body"]


@pytest.mark.parametrize(
    "cambios, archivos",
    [
        ({"consentimiento": ""}, None),
        ({"title": "x"}, None),
        ({"title": "x" * 161}, None),
        ({"description": "muy corta"}, None),
        ({"description": "x" * 6001}, None),
        ({"kind": "queja"}, None),
        ({}, [("archivos", ("nota.txt", b"hola", "text/plain"))]),
        ({}, [("archivos", ("falsa.png", b"no es una imagen", "image/png"))]),
    ],
)
def test_validaciones_rechazan_sin_guardar(client, cambios, archivos):
    login(client, "residente1")
    respuesta = _enviar(client, datos=cambios, archivos=archivos)
    assert respuesta.status_code == 400, respuesta.text
    with SessionLocal() as db:
        assert db.query(Feedback).count() == 0
        assert db.query(FeedbackAttachment).count() == 0


def test_archivo_sobre_el_limite_responde_413(client):
    login(client, "residente1")
    grande = b"0" * (6 * 1024 * 1024)
    respuesta = _enviar(
        client,
        archivos=[("archivos", ("grande.png", grande, "image/png"))],
    )
    assert respuesta.status_code == 413, respuesta.text
    with SessionLocal() as db:
        assert db.query(Feedback).count() == 0
    carpeta = Path(os.environ["VIE_FEEDBACK_DIR"])
    assert not carpeta.exists() or not any(carpeta.iterdir())


def test_total_de_adjuntos_se_corta_al_leer(client, monkeypatch):
    import app.routers.api as api_mod

    monkeypatch.setattr(api_mod, "FEEDBACK_TOTAL", 10 * 1024)
    login(client, "residente1")
    respuesta = _enviar(
        client,
        archivos=[
            ("archivos", ("uno.mp4", b"x" * 6000, "video/mp4")),
            ("archivos", ("dos.mp4", b"x" * 6000, "video/mp4")),
        ],
    )
    assert respuesta.status_code == 413, respuesta.text
    with SessionLocal() as db:
        assert db.query(Feedback).count() == 0
    carpeta = Path(os.environ["VIE_FEEDBACK_DIR"])
    assert not carpeta.exists() or not any(carpeta.iterdir())


def test_listado_y_descarga_por_alcance(client, segundo_conjunto):
    png = _png()
    login(client, "residente1")
    creado = _enviar(
        client,
        archivos=[("archivos", ("captura.png", png, "image/png"))],
    )
    assert creado.status_code == 200, creado.text
    uuid = creado.json()["uuid"]
    url_adjunto = creado.json()["adjuntos"][0]["url"]

    assert client.get("/api/admin/feedback").status_code == 403
    assert client.get(url_adjunto).status_code == 403

    login(client, "admin1")
    listado = client.get("/api/admin/feedback")
    assert listado.status_code == 200
    reportes = listado.json()["reportes"]
    assert [reporte["uuid"] for reporte in reportes] == [uuid]
    assert reportes[0]["conjunto"] == "Conjunto Test"
    assert reportes[0]["adjuntos"][0]["url"] == url_adjunto
    assert reportes[0]["created_at"]

    descarga = client.get(url_adjunto)
    assert descarga.status_code == 200
    assert descarga.content == png
    assert descarga.headers["content-type"].startswith("image/png")
    assert "captura.png" in descarga.headers["content-disposition"]

    login(client, "admin_soporte_otro", conjunto="soporte-otro")
    assert client.get(url_adjunto).status_code == 404
    assert client.get("/api/admin/feedback").json()["reportes"] == []

    ajeno = _enviar(client)
    assert ajeno.status_code == 200, ajeno.text
    assert ajeno.json()["estado"] == "pendiente"

    login(client, "admin1")
    assert len(client.get("/api/admin/feedback").json()["reportes"]) == 1

    login(client, "super_soporte", conjunto="plataforma")
    todos = client.get("/api/admin/feedback").json()["reportes"]
    assert len(todos) == 2
    assert {reporte["conjunto"] for reporte in todos} == {
        "Conjunto Test",
        "Conjunto Soporte Otro",
    }
    assert client.get(url_adjunto).status_code == 200


def test_maximo_cinco_reportes_por_hora(client):
    login(client, "residente1")
    for _ in range(5):
        assert _enviar(client).status_code == 200
    respuesta = _enviar(client)
    assert respuesta.status_code == 429


def test_envio_final_borrador_handoff_requiere_consentimiento(client):
    login(client, "guarda1")
    borrador = {
        "kind": "error",
        "title": "Asistente: ¿Puede un niño entrar solo a la piscina?",
        "description": (
            "Pregunta: ¿Puede un niño entrar solo a la piscina?\n"
            "Respuesta o aviso del asistente: No tengo esa información en la wiki de VIE.\n"
            "Referencias citadas: Piscina (https://github.com/mapacho314/VIE/wiki/piscina)\n"
            "Fotos adjuntas: 1\n"
            "Idioma: Español"
        ),
        "page_url": "/soporte",
    }
    archivos = [("archivos", ("captura.png", _png(), "image/png"))]
    sin_consentimiento = _enviar(
        client,
        datos=dict(borrador, consentimiento=""),
        archivos=archivos,
    )
    assert sin_consentimiento.status_code == 400
    con_consentimiento = _enviar(
        client,
        datos=dict(borrador, consentimiento="1"),
        archivos=archivos,
    )
    assert con_consentimiento.status_code == 200, con_consentimiento.text
    cuerpo = con_consentimiento.json()
    assert cuerpo["ok"] is True
    assert cuerpo["adjuntos"][0]["filename"] == "captura.png"
    assert cuerpo["adjuntos"][0]["mime"] == "image/png"
