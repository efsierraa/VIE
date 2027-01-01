"""Cuentas: administración carga el correo y ve quién se queda sin canal de aviso.

El alta individual exige al menos un contacto para invitar (correo o celular);
el CSV conserva ambos opcionales. La tabla distingue a un residente sin canal.
"""
from conftest import crear_cuenta_activa, login

from app.database import SessionLocal
from app.models import User


def _crear(client, username: str, *, email: str | None = None, celular: str | None = None, role: str = "residente") -> dict:
    login(client, "admin1")
    datos = {
        "nombres": "Contacto",
        "apellidos": username,
        "username": username,
        "role": role,
        "tower": "8" if role == "residente" else "",
        "apartment": "801" if role == "residente" else "",
    }
    if email is not None:
        datos["email"] = email
    if celular is not None:
        datos["celular"] = celular
    r = client.post("/api/users", json=datos)
    assert r.status_code == 200, r.text
    return r.json()


def _usuario(username: str) -> User | None:
    with SessionLocal() as db:
        return db.query(User).filter(User.username == username).first()


def _fila(page: str, username: str) -> str:
    """Fila de la tabla de cuentas de un usuario (el atributo data-usuario la abre)."""
    return page.split(f'data-usuario="{username}"')[1].split("</tr>")[0]


def test_alta_con_correo_lo_guarda_en_minusculas(client):
    respuesta = _crear(client, "contacto_alta", email="Persona@Example.COM")
    assert respuesta["invitacion_url"].startswith("/invitacion/")

    cuenta = _usuario("contacto_alta")
    assert cuenta.email == "persona@example.com"
    assert cuenta.active is False

    page = client.get("/admin/cuentas?q=contacto_alta").text
    assert "persona@example.com" in page
    # la búsqueda también encuentra por correo
    assert "contacto_alta" in client.get("/admin/cuentas?q=persona@example.com").text


def test_alta_con_correo_invalido(client):
    login(client, "admin1")
    r = client.post(
        "/api/users",
        json={
            "nombres": "Contacto",
            "apellidos": "Invalido",
            "username": "contacto_invalido",
            "role": "residente",
            "tower": "8",
            "apartment": "801",
            "email": "sin-arroba",
        },
    )
    assert r.status_code == 400
    assert "Correo" in r.json()["detail"]
    assert _usuario("contacto_invalido") is None


def test_editar_correo_queda_en_control_de_ediciones(client):
    _crear(client, "contacto_edita", email="antes@example.com")
    uid = _usuario("contacto_edita").id

    login(client, "admin1")
    r = client.patch(
        f"/api/users/{uid}/editar",
        json={
            "nombres": "Contacto",
            "apellidos": "Editado",
            "email": "Despues@Example.COM",
            "tower": "8",
            "apartment": "801",
        },
    )
    assert r.status_code == 200
    assert _usuario("contacto_edita").email == "despues@example.com"

    assert "despues@example.com" in client.get("/admin/cuentas?q=contacto_edita").text
    control = client.get("/admin/historial").text.split('id="historial-ediciones-titulo">Control de ediciones</h2>', 1)[1].split("</section>")[0]
    assert "Cuenta de contacto_edita" in control
    assert "email:" in control and "despues@example.com" in control


def test_csv_de_ocho_columnas_sigue_funcionando(client):
    login(client, "admin1")
    contenido = (
        "nombres,apellidos,usuario,clave,rol,torre,apartamento,celular\n"
        "Csv,Ocho,csv_contacto8,clave123,residente,6,601,312 999 0001\n"
    )
    r = client.post("/api/users/csv", files={"file": ("usuarios.csv", contenido.encode("utf-8"), "text/csv")})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "creados": 1, "errores": []}

    u = _usuario("csv_contacto8")
    assert u.celular == "573129990001"
    assert u.email is None


def test_csv_de_nueve_columnas_guarda_email_y_sigue_tras_un_error(client):
    login(client, "admin1")
    contenido = (
        "nombres,apellidos,usuario,clave,rol,torre,apartamento,celular,email\n"
        "Csv,Nueve,csv_contacto9,clave123,residente,6,602,312 999 0002,CsvNueve@Example.COM\n"
        "Csv,Malo,csv_contacto9malo,clave123,residente,6,603,312 999 0003,sin-arroba\n"
    )
    r = client.post("/api/users/csv", files={"file": ("usuarios.csv", contenido.encode("utf-8"), "text/csv")})
    assert r.status_code == 200
    j = r.json()
    assert j["creados"] == 1
    assert len(j["errores"]) == 1
    assert "línea 3" in j["errores"][0] and "Correo" in j["errores"][0]

    assert _usuario("csv_contacto9").email == "csvnueve@example.com"
    assert _usuario("csv_contacto9malo") is None


def test_csv_de_nueve_columnas_exige_email_en_la_novena(client):
    login(client, "admin1")
    contenido = (
        "nombres,apellidos,usuario,clave,rol,torre,apartamento,celular,correo\n"
        "Csv,Malo,csv_contacto9malo2,clave123,residente,6,604,312 999 0004,csv@example.com\n"
    )
    r = client.post("/api/users/csv", files={"file": ("usuarios.csv", contenido.encode("utf-8"), "text/csv")})
    assert r.status_code == 400
    assert "email" in r.json()["detail"]
    assert _usuario("csv_contacto9malo2") is None


def test_marca_sin_canal_para_residente_sin_correo_ni_celular(client):
    login(client, "admin1")
    crear_cuenta_activa("contacto_sin_canal", role="residente", tower="8", apartment="801")

    page = client.get("/admin/cuentas?q=contacto_sin_canal").text
    assert "Sin canal de aviso" in _fila(page, "contacto_sin_canal")


def test_residente_con_canal_y_otros_roles_no_llevan_la_marca(client):
    _crear(client, "contacto_con_correo", email="canal@example.com")
    _crear(client, "contacto_con_celular", celular="300 123 4567")
    login(client, "admin1")
    crear_cuenta_activa("contacto_guarda", role="guarda", nombres="Contacto", apellidos="Guarda")

    for username in ("contacto_con_correo", "contacto_con_celular", "contacto_guarda"):
        page = client.get(f"/admin/cuentas?q={username}").text
        assert "Sin canal de aviso" not in _fila(page, username), username
