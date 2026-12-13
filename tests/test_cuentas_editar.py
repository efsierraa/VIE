"""Administración edita cuentas (nombres, celular, torre, apto) con control de
ediciones, y la lista de cuentas tiene buscador y paginación."""
from conftest import login

from app.database import SessionLocal
from app.models import EditLog, User


def _cuenta(client) -> int:
    db = SessionLocal()
    existente = db.query(User).filter(User.username == "cuentaedit").first()
    if existente:
        uid = existente.id
        db.close()
        login(client, "admin1")  # el fixture client es nuevo por test: siempre iniciar sesión
        return uid
    db.close()
    login(client, "admin1")
    r = client.post(
        "/api/users",
        json={"nombres": "Cuenta", "apellidos": "Editable", "username": "cuentaedit", "password": "clave123", "role": "residente", "tower": "7", "apartment": "701"},
    )
    assert r.status_code == 200
    db = SessionLocal()
    uid = db.query(User).filter(User.username == "cuentaedit").first().id
    db.close()
    return uid


def test_admin_edita_celular_y_nombres(client):
    uid = _cuenta(client)

    r = client.patch(
        f"/api/users/{uid}/editar",
        json={"nombres": "Cuenta Editada", "apellidos": "Editable", "celular": "320 123 4567", "tower": "7", "apartment": "702"},
    )
    assert r.status_code == 200

    db = SessionLocal()
    u = db.query(User).filter(User.id == uid).first()
    assert u.celular == "573201234567"
    assert u.nombres == "Cuenta Editada"
    assert u.apartment == "702"
    assert u.username == "cuentaedit"  # la identidad no cambia
    assert u.role == "residente"
    db.close()

    # visible en la tabla de cuentas
    page = client.get("/admin/cuentas").text
    assert "Cuenta Editada" in page
    assert "573201234567" in page


def test_edicion_de_cuenta_en_control_de_ediciones(client):
    uid = _cuenta(client)
    client.patch(
        f"/api/users/{uid}/editar",
        json={"nombres": "Cuenta", "apellidos": "Editable", "celular": "321 999 8877", "tower": "7", "apartment": "701"},
    )

    page = client.get("/admin/historial").text
    control = page.split("Control de ediciones")[1].split("</section>")[0]
    assert "Cuenta de cuentaedit" in control  # el nombre actual puede variar (tests previos)
    assert "celular:" in control and "573219998877" in control


def test_no_admin_no_edita_cuentas(client):
    uid = _cuenta(client)
    login(client, "guarda1")
    r = client.patch(
        f"/api/users/{uid}/editar",
        json={"nombres": "Hack", "apellidos": "Intento", "tower": "1", "apartment": "101"},
    )
    assert r.status_code == 403


def test_residente_requiere_torre_y_apto(client):
    uid = _cuenta(client)
    login(client, "admin1")
    r = client.patch(
        f"/api/users/{uid}/editar",
        json={"nombres": "Cuenta", "apellidos": "Editable", "tower": "", "apartment": ""},
    )
    assert r.status_code == 400
    assert "torre y apartamento" in r.json()["detail"]


def test_celular_invalido_rechazado(client):
    uid = _cuenta(client)
    login(client, "admin1")
    r = client.patch(
        f"/api/users/{uid}/editar",
        json={"nombres": "Cuenta", "apellidos": "Editable", "celular": "12", "tower": "7", "apartment": "701"},
    )
    assert r.status_code == 400
    assert "celular" in r.json()["detail"].lower()


def test_paginacion_y_busqueda_de_cuentas(client):
    from app.auth import hash_password

    from conftest import conjunto_test_id

    conjunto_id = conjunto_test_id()
    db = SessionLocal()
    for i in range(1, 56):
        nombre = f"Masiva{i:03d}"
        if not db.query(User).filter(User.username == f"masiva{i:03d}").first():
            db.add(
                User(
                    conjunto_id=conjunto_id,
                    username=f"masiva{i:03d}",
                    password_hash=hash_password("clave123"),
                    nombres=nombre,
                    apellidos="Lote",
                    role="residente",
                    tower="9",
                    apartment=f"9{i:02d}",
                )
            )
    db.commit()
    db.close()

    login(client, "admin1")
    page1 = client.get("/admin/cuentas").text
    assert "Siguiente →" in page1

    page = client.get("/admin/cuentas?q=Masiva017").text
    assert "Masiva017 Lote" in page
    assert "Masiva016" not in page.split("Masiva017")[0] if "Masiva016" in page else True
    # la búsqueda filtra: el usuario "masiva" no aparece en resultados de "Masiva017"
    resultados = page.split("<tbody>")[1].split("</tbody>")[0]
    assert "masiva054" not in resultados


def test_busqueda_cuentas_por_celular_y_destino(client):
    """Con cientos/miles de cuentas, el admin busca por celular o destino
    (torre y apartamento), no solo por nombre."""
    login(client, "admin1")
    with SessionLocal() as db:
        u = db.query(User).filter(User.username == "masiva002").first()
        u.celular = "3209998877"
        db.commit()
    resultados = client.get("/admin/cuentas?q=320999").text.split("<tbody>")[1].split("</tbody>")[0]
    assert "masiva002" in resultados
    resultados = client.get("/admin/cuentas?q=902").text.split("<tbody>")[1].split("</tbody>")[0]
    assert "masiva002" in resultados
    assert "masiva003" not in resultados


def test_filtro_cuentas_por_rol_y_estado(client):
    login(client, "admin1")
    from app.auth import hash_password

    from conftest import conjunto_test_id

    conjunto_id = conjunto_test_id()
    with SessionLocal() as db:
        if not db.query(User).filter(User.username == "inactiva1").first():
            db.add(
                User(
                    conjunto_id=conjunto_id,
                    username="inactiva1",
                    password_hash=hash_password("clave123"),
                    nombres="Cuenta",
                    apellidos="Inactiva",
                    role="guarda",
                    active=False,
                )
            )
            db.commit()
        esperadas_guardas = db.query(User).filter(User.conjunto_id == conjunto_id, User.role == "guarda").count()
        esperadas_inactivas = db.query(User).filter(User.conjunto_id == conjunto_id, User.active.is_(False)).count()

    page = client.get("/admin/cuentas?rol=guarda").text
    assert f"{esperadas_guardas} cuentas (filtrado)" in page
    assert '<a class="button secundario" href="/admin/cuentas">Limpiar</a>' in page
    tbody = page.split("<tbody>")[1].split("</tbody>")[0]
    assert "guarda1" in tbody
    assert "residente1" not in tbody
    assert "admin1" not in tbody

    page = client.get("/admin/cuentas?estado=inactiva").text
    assert f"{esperadas_inactivas} cuenta" in page
    tbody = page.split("<tbody>")[1].split("</tbody>")[0]
    assert "inactiva1" in tbody
    assert "residente1" not in tbody

    # combinados: rol + estado + búsqueda acotada (hay más de 50 residentes)
    page = client.get("/admin/cuentas?rol=residente&estado=activa&q=Resid").text
    tbody = page.split("<tbody>")[1].split("</tbody>")[0]
    assert "residente1" in tbody
    assert "residente2" in tbody
    assert "masiva001" not in tbody
    assert "admin1" not in tbody


def test_filtro_persiste_en_paginacion(client):
    login(client, "admin1")
    page = client.get("/admin/cuentas?rol=residente&pagina=2").text
    assert "rol=residente" in page  # el paginador conserva el filtro
    assert "pagina=1" in page


def test_usuario_snake_case(client):
    """El alta acepta snake_case y rechaza guiones, puntos y separadores dobles."""
    login(client, "admin1")

    def alta(usuario: str):
        return client.post(
            "/api/users",
            json={
                "nombres": "Cuenta",
                "apellidos": "Snake",
                "username": usuario,
                "password": "clave123",
                "role": "guarda",
            },
        )

    for usuario in ("mal-nombre", "mal.nombre", "doble__guion", "_inicio", "1inicio"):
        r = alta(usuario)
        assert r.status_code == 400, usuario
        assert "snake_case" in r.json()["detail"]

    # las mayúsculas se normalizan a minúsculas
    r = alta("Cuenta_Snake")
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        creada = db.query(User).filter(User.username == "cuenta_snake").first()
        assert creada is not None
        uid = creada.id
    assert client.delete(f"/api/users/{uid}").status_code == 200
