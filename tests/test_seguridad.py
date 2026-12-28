import base64
import io

import pytest
from conftest import login

import app.limitador as limitador


def test_cabeceras_de_seguridad(client):
    r = client.get("/login")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "same-origin"
    csp = r.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in csp
    assert "img-src 'self' data: blob:" in csp
    assert "default-src 'self'" in csp
    form_action = csp.split("form-action ", 1)[1].split(";", 1)[0]
    assert "'self'" in form_action
    assert "https://*.mercadopago.com.co" in form_action
    assert "https://*.mercadopago.com" in form_action
    script_src = csp.split("script-src ", 1)[1].split(";", 1)[0]
    assert script_src.strip() == "'self'"
    assert "cdn.jsdelivr.net" not in csp


def test_limitador_frena_login_fuerza_bruta(client, monkeypatch):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    limitador._intentos.clear()
    origen = {"Origin": "http://testserver"}
    try:
        # 10 fallos permitidos: devuelven la página de login con el error
        for _ in range(10):
            r = client.post("/login", data={"conjunto": "test", "username": "admin1", "password": "incorrecta"}, headers=origen)
            assert r.status_code == 200
        # el intento 11 recibe 429
        r = client.post("/login", data={"conjunto": "test", "username": "admin1", "password": "incorrecta"}, headers=origen)
        assert r.status_code == 429

        # con la clave correcta TAMBIÉN se frena: no hay forma de distinguir
        r = client.post("/login", data={"conjunto": "test", "username": "admin1", "password": "clave123"}, headers=origen)
        assert r.status_code == 429
    finally:
        limitador.HABILITADO = False
        limitador._intentos.clear()

    # limitador desactivado de nuevo: el login vuelve a funcionar
    login(client, "admin1")


def test_login_rechaza_origen_cruzado_sin_crear_sesion(client):
    datos = {"conjunto": "test", "username": "admin1", "password": "clave123"}
    r = client.post(
        "/login",
        data=datos,
        headers={"Origin": "https://evil.example"},
        follow_redirects=False,
    )
    assert r.status_code == 403
    assert "vie_session" not in r.headers.get("set-cookie", "")
    assert "vie_pre2fa" not in r.headers.get("set-cookie", "")

    r2 = client.post("/login", data=datos, follow_redirects=False)
    assert r2.status_code == 403
    assert "vie_session" not in r2.headers.get("set-cookie", "")


def test_2fa_gestion_frena_intentos_de_clave(client, monkeypatch):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    limitador._intentos.clear()
    try:
        login(client, "residente1")
        for _ in range(10):
            r = client.post("/api/me/2fa/setup/start", json={"actual": "incorrecta"})
            assert r.status_code == 400
        r = client.post("/api/me/2fa/setup/start", json={"actual": "incorrecta"})
        assert r.status_code == 429
        # El contador es compartido por las rutas de gestión 2FA.
        r = client.post("/api/me/2fa/backup/regenerar", json={"actual": "clave123"})
        assert r.status_code == 429
    finally:
        limitador.HABILITADO = False
        limitador._intentos.clear()


def test_foto_reencodada_y_sin_exif(client):
    from PIL import Image

    from app.routers.api import decodificar_foto

    img = Image.new("RGB", (50, 50), "red")
    exif = Image.Exif()
    exif[0x010F] = "Fabricante-Test"  # etiqueta Make
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif.tobytes())
    guardada = Image.open(io.BytesIO(buf.getvalue()))
    assert guardada.getexif().get(0x010F) == "Fabricante-Test"  # EXIF presente antes

    foto, mime = decodificar_foto("data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode())
    assert mime == "image/jpeg"
    salida = Image.open(io.BytesIO(foto))
    assert salida.format == "JPEG"
    assert not salida.getexif()  # EXIF eliminado: sin marca del dispositivo ni GPS


def test_foto_grande_se_reescala_en_el_servidor(client):
    from PIL import Image

    from app.routers.api import decodificar_foto

    img = Image.new("RGB", (2400, 1200), "blue")
    buf = io.BytesIO()
    img.save(buf, "JPEG")
    foto, _ = decodificar_foto("data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode())
    assert max(Image.open(io.BytesIO(foto)).size) <= 1200


def test_archivo_que_no_es_imagen_rechazado():
    from app.routers.api import decodificar_foto

    basura = base64.b64encode(b"esto definitivamente no es una imagen").decode()
    with pytest.raises(ValueError, match="no es una imagen"):
        decodificar_foto("data:image/png;base64," + basura)


def test_403_escapa_el_nombre_del_usuario():
    from types import SimpleNamespace

    from app.main import forbidden_handler

    exc = SimpleNamespace(user=SimpleNamespace(nombre_completo="<b>Nombre</b>"))
    respuesta = forbidden_handler(None, exc)
    assert "&lt;b&gt;Nombre&lt;/b&gt;" in respuesta.body.decode()


def test_arranque_exige_secreto(monkeypatch):
    from app import main

    monkeypatch.delenv("VIE_SECRET", raising=False)
    monkeypatch.delenv("VIE_DEV", raising=False)
    with pytest.raises(RuntimeError, match="VIE_SECRET"):
        main._verificar_secreto()


def test_foto_con_demasiados_pixeles_rechazada():
    from PIL import Image

    from app.routers.api import decodificar_foto

    img = Image.new("RGB", (4000, 4000), "red")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    data_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    with pytest.raises(ValueError, match="píxeles"):
        decodificar_foto(data_uri)


def test_cambiar_clave_invalida_sesiones_activas(client):
    login(client, "guarda1")
    assert client.cookies.get("vie_session")

    r = client.post("/api/me/password", json={"actual": "clave123", "nueva": "clave123"})
    assert r.status_code == 200

    # La cookie anterior ya no sirve; hay que volver a iniciar sesión.
    assert client.get("/api/packages/mine").status_code == 401
    login(client, "guarda1")
