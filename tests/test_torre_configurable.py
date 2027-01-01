"""Configuración de torre opcional y etiquetas por conjunto (#227)."""
import io
import json
import re
import uuid as uuid_mod
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import create_engine, inspect, text

from conftest import conjunto_test_id, crear_cuenta_activa, login

from app import main as main_mod
from app.auth import hash_password
from app.database import SessionLocal
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    Conjunto,
    EditLog,
    Organization,
    Package,
    PoolAccess,
    User,
    Visit,
)

FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="


@pytest.fixture(autouse=True)
def restaurar_configuracion():
    """Cada prueba parte de la configuración por defecto del conjunto de pruebas."""
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        original = (conjunto.usa_torre, conjunto.etiqueta_torre, conjunto.etiqueta_apartamento)
        conjunto.usa_torre = True
        conjunto.etiqueta_torre = "Torre"
        conjunto.etiqueta_apartamento = "Apartamento"
        db.commit()
    yield
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        conjunto.usa_torre, conjunto.etiqueta_torre, conjunto.etiqueta_apartamento = original
        db.commit()


def _configurar(usa_torre: bool, torre: str = "Torre", apartamento: str = "Apartamento") -> None:
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        conjunto.usa_torre = usa_torre
        conjunto.etiqueta_torre = torre
        conjunto.etiqueta_apartamento = apartamento
        db.commit()


def _username(prefijo: str) -> str:
    return f"{prefijo}_{uuid_mod.uuid4().hex[:8]}"


def test_migracion_completa_columnas_parciales(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'vie-config-parcial.db'}")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE conjuntos (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, "
            "code VARCHAR(40) NOT NULL, usa_torre BOOLEAN DEFAULT 0 NOT NULL)"
        )
        conn.exec_driver_sql(
            "INSERT INTO conjuntos (name, code, usa_torre) VALUES ('Parcial', 'parcial', 0)"
        )
    monkeypatch.setattr(main_mod, "engine", engine)
    try:
        main_mod._agregar_configuracion_ubicacion()
        columnas = {columna["name"] for columna in inspect(engine).get_columns("conjuntos")}
        assert {"usa_torre", "etiqueta_torre", "etiqueta_apartamento"} <= columnas
        with engine.begin() as conn:
            fila = conn.execute(
                text("SELECT usa_torre, etiqueta_torre, etiqueta_apartamento FROM conjuntos")
            ).one()
        assert fila[0] in (0, False)  # la columna existente no se sobrescribe
        assert fila[1] == "Torre"
        assert fila[2] == "Apartamento"
    finally:
        engine.dispose()


def test_migracion_configuracion_por_defecto(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'vie-config-viejo.db'}")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE conjuntos (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, "
            "code VARCHAR(40) NOT NULL)"
        )
        conn.exec_driver_sql("INSERT INTO conjuntos (name, code) VALUES ('Viejo', 'viejo')")
    monkeypatch.setattr(main_mod, "engine", engine)
    try:
        main_mod._agregar_configuracion_ubicacion()
        main_mod._agregar_configuracion_ubicacion()  # idempotente
        columnas = {columna["name"] for columna in inspect(engine).get_columns("conjuntos")}
        assert {"usa_torre", "etiqueta_torre", "etiqueta_apartamento"} <= columnas
        with engine.begin() as conn:
            fila = conn.execute(
                text("SELECT usa_torre, etiqueta_torre, etiqueta_apartamento FROM conjuntos")
            ).one()
        assert fila[0] in (1, True)
        assert fila[1] == "Torre"
        assert fila[2] == "Apartamento"
    finally:
        engine.dispose()


def test_conjunto_nuevo_tiene_valores_por_defecto():
    with SessionLocal() as db:
        org = Organization(name=_username("org"))
        conjunto = Conjunto(name=_username("conj"), code=_username("cod")[:30], organization=org)
        db.add_all([org, conjunto])
        db.commit()
        db.refresh(conjunto)
        assert conjunto.usa_torre is True
        assert conjunto.etiqueta_torre == "Torre"
        assert conjunto.etiqueta_apartamento == "Apartamento"


def test_patch_configuracion_solo_admin_audita_y_valida(client):
    payload = {"usa_torre": False, "etiqueta_torre": "Bloque", "etiqueta_apartamento": "Departamento"}
    for usuario in ("guarda1", "residente1"):
        login(client, usuario)
        assert client.patch("/api/admin/configuracion", json=payload).status_code == 403

    superuser = _username("super")
    with SessionLocal() as db:
        db.add(
            User(
                username=superuser,
                password_hash=hash_password("clave123"),
                nombres="Súper",
                apellidos="Admin",
                role=ROLE_SUPERADMIN,
                active=True,
            )
        )
        db.commit()
    try:
        login(client, superuser, conjunto=CODIGO_PLATAFORMA)
        assert client.patch("/api/admin/configuracion", json=payload).status_code == 403
    finally:
        with SessionLocal() as db:
            db.query(User).filter(User.username == superuser).delete(synchronize_session=False)
            db.commit()

    login(client, "admin1")
    assert client.patch(
        "/api/admin/configuracion",
        json={"usa_torre": True, "etiqueta_torre": " ", "etiqueta_apartamento": "Depto"},
    ).status_code == 400
    assert client.patch(
        "/api/admin/configuracion",
        json={"usa_torre": True, "etiqueta_torre": "X" * 41, "etiqueta_apartamento": "Depto"},
    ).status_code == 400
    r = client.patch(
        "/api/admin/configuracion",
        json={"usa_torre": True, "etiqueta_torre": "Bloque <b>", "etiqueta_apartamento": "Depto"},
    )
    assert r.status_code == 400
    assert "solo pueden llevar letras y espacios" in r.json()["detail"]
    assert client.patch(
        "/api/admin/configuracion",
        json={"usa_torre": False, "etiqueta_torre": "", "etiqueta_apartamento": "Depto"},
    ).status_code == 400
    r = client.patch(
        "/api/admin/configuracion",
        json={"usa_torre": True, "etiqueta_torre": "Bloque   Norte", "etiqueta_apartamento": "Depto"},
    )
    assert r.status_code == 200
    assert r.json()["etiqueta_torre"] == "Bloque Norte"

    r = client.patch("/api/admin/configuracion", json=payload)
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert r.json()["usa_torre"] is False
    assert r.json()["etiqueta_torre"] == "Bloque"
    assert r.json()["etiqueta_apartamento"] == "Departamento"

    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        assert conjunto.usa_torre is False
        assert conjunto.etiqueta_torre == "Bloque"
        assert conjunto.etiqueta_apartamento == "Departamento"
        fila = (
            db.query(EditLog)
            .filter(EditLog.entity_type == "conjunto", EditLog.entity_uuid == str(conjunto.id))
            .order_by(EditLog.id.desc())
            .first()
        )
        assert fila is not None
        assert "uso de torre" in fila.cambios
        assert "Bloque" in fila.cambios

    page = client.get("/admin").text
    assert "Configuración del conjunto" in page
    assert 'id="configuracion-conjunto"' in page
    assert 'id="config-etiqueta-torre"' in page
    assert 'value="Bloque"' in page
    assert 'value="Departamento"' in page
    assert 'pattern="[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+(?: [A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)*"' in page
    assert 'title="Solo letras y espacios"' in page
    checkbox = re.search(r'<input[^>]*id="usa-torre-toggle"[^>]*>', page)
    assert checkbox and "checked" not in checkbox.group(0)
    assert 'data-usa-torre="false"' in page
    assert 'data-etiqueta-torre="Bloque"' in page
    assert 'data-etiqueta-apartamento="Departamento"' in page


def test_torre_desactivada_crea_residente_con_apartamento_y_preserva_el_existente(client):
    _configurar(False, "Bloque", "Departamento")
    login(client, "admin1")

    username = _username("sin_torre")
    r = client.post(
        "/api/users",
        json={
            "nombres": "Sin",
            "apellidos": "Torre",
            "username": username,
            "role": "residente",
            "tower": "PH",
            "apartment": "101-A",
            "email": f"{username}@example.com",
        },
    )
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        creada = db.query(User).filter(User.username == username).one()
        assert creada.tower is None  # la columna torre se ignora al guardar
        assert creada.apartment == "101-A"  # valor alfanumérico conservado

    r = client.post(
        "/api/users",
        json={
            "nombres": "Sin",
            "apellidos": "Apartamento",
            "username": _username("sin_apto"),
            "role": "residente",
            "apartment": "",
            "email": f"{_username('sin_apto')}@example.com",
        },
    )
    assert r.status_code == 400
    assert "departamento" in r.json()["detail"].lower()

    existente = crear_cuenta_activa(
        _username("con_torre"), role="residente", tower="B", apartment="101"
    )
    r = client.patch(
        f"/api/users/{existente}/editar",
        json={"nombres": "Con", "apellidos": "Torre", "tower": "", "apartment": "202-A"},
    )
    assert r.status_code == 200
    with SessionLocal() as db:
        cuenta = db.get(User, existente)
        assert cuenta.tower == "B"  # la torre previa se conserva
        assert cuenta.apartment == "202-A"

    # CSV conserva su estructura; con torre desactivada la columna se ignora.
    csv_ok = (
        "nombres,apellidos,usuario,clave,rol,torre,apartamento\n"
        f"CSV,Alfanumerico,{_username('csv_ok')},clave123,residente,PH,A1\n"
    )
    r = client.post(
        "/api/users/csv",
        files={"file": ("usuarios.csv", io.BytesIO(csv_ok.encode("utf-8")), "text/csv")},
    )
    assert r.status_code == 200
    assert r.json()["creados"] == 1, r.json()
    with SessionLocal() as db:
        por_csv = db.query(User).filter(User.apellidos == "Alfanumerico").order_by(User.id.desc()).first()
        assert por_csv.tower is None
        assert por_csv.apartment == "A1"

    csv_falta = (
        "nombres,apellidos,usuario,clave,rol,torre,apartamento\n"
        f"CSV,SinApto,{_username('csv_mal')},clave123,residente,B,\n"
    )
    r = client.post(
        "/api/users/csv",
        files={"file": ("usuarios.csv", io.BytesIO(csv_falta.encode("utf-8")), "text/csv")},
    )
    assert r.status_code == 200
    assert r.json()["creados"] == 0
    assert "departamento" in r.json()["errores"][0].lower()

    page = client.get("/admin/cuentas").text
    assert 'name="tower"' not in page
    assert 'id="edit-c-torre"' not in page
    assert "<label>Departamento" in page
    assert "la columna <code>torre</code> debe existir pero puede ir vacía (su valor se ignora)" in page


def test_guardado_visita_paquete_y_piscina_con_torre_desactivada(client):
    _configurar(False, "Bloque", "Departamento")
    residencia = _username("res_sin_torre")
    rid = crear_cuenta_activa(residencia, role="residente", tower=None, apartment="A1")

    login(client, residencia)
    r = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Visita",
            "visitor_apellidos": "Sin Torre",
            "subject": "prueba",
            "visitor_role": "visitante",
            "hours": 4,
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 200, r.text
    visita_uuid = r.json()["visit"]["uuid"]
    assert r.json()["visit"]["tower"] == ""
    assert r.json()["visit"]["apartment"] == "A1"
    with SessionLocal() as db:
        v = db.query(Visit).filter(Visit.uuid == visita_uuid).one()
        assert v.tower == ""
        assert v.apartment == "A1"

    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={
            "id_number": "1020304050",
            "id_tipo": "CC",
            "id_foto_b64": FOTO,
            "visitor_nombres": "Manual",
            "visitor_apellidos": "Alfanumérico",
            "subject": "sin torre",
            "visitor_role": "visitante",
            "tower": "",
            "apartment": "101-A",
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["visit"]["tower"] == ""
    assert r.json()["visit"]["apartment"] == "101-A"

    r = client.post(
        "/api/visits/manual",
        json={
            "id_number": "1020304051",
            "id_tipo": "CC",
            "id_foto_b64": FOTO,
            "visitor_nombres": "Manual",
            "visitor_apellidos": "Legado",
            "subject": "torre legada",
            "visitor_role": "visitante",
            "tower": "B",
            "apartment": "101-A",
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["visit"]["tower"] == "B"
    uuid_legado = r.json()["visit"]["uuid"]
    r = client.post(
        "/api/visits/manual",
        json={
            "id_number": "1020304052",
            "id_tipo": "CC",
            "id_foto_b64": FOTO,
            "visitor_nombres": "Manual",
            "visitor_apellidos": "Largo",
            "subject": "torre larga",
            "visitor_role": "visitante",
            "tower": "X" * 11,
            "apartment": "101-A",
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 400
    assert "largo" in r.json()["detail"].lower()
    r = client.patch(
        f"/api/visits/{uuid_legado}/editar",
        json={
            "visitor_nombres": "Manual",
            "visitor_apellidos": "Legado",
            "subject": "torre legada editada",
            "visitor_role": "visitante",
            "apartment": "101-A",
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["visit"]["tower"] == "B"

    r = client.post(
        "/api/packages/manual",
        json={
            "nombre": "Tercero Sin Torre",
            "tower": "",
            "apartment": "PH",
            "celular": "311 222 3344",
            "photo_b64": FOTO,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["package"]["tower"] is None
    assert r.json()["package"]["apartment"] == "PH"
    with SessionLocal() as db:
        pkg = db.query(Package).filter(Package.uuid == r.json()["package"]["uuid"]).one()
        assert pkg.tower is None
        assert pkg.apartment == "PH"

    r = client.post(
        "/api/packages",
        json={"resident_id": rid, "description": "caja", "photo_b64": FOTO},
    )
    assert r.status_code == 200, r.text
    assert r.json()["package"]["tower"] is None
    assert r.json()["package"]["apartment"] == "A1"

    login(client, "admin1")
    r = client.post("/api/piscina/ingreso", json={"resident_id": rid})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        fila = db.query(PoolAccess).filter(PoolAccess.resident_id == rid).order_by(PoolAccess.id.desc()).first()
        assert fila.apartment == "A1"
        assert fila.tower is None


def test_valores_alfanumericos_con_torre_activa(client):
    _configurar(True, "Bloque", "Departamento")
    login(client, "admin1")
    username = _username("alfa")
    r = client.post(
        "/api/users",
        json={
            "nombres": "Alfa",
            "apellidos": "Numérico",
            "username": username,
            "role": "residente",
            "tower": "ph",
            "apartment": "101-A",
            "email": f"{username}@example.com",
        },
    )
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        cuenta = db.query(User).filter(User.username == username).one()
        assert cuenta.tower == "PH"
        assert cuenta.apartment == "101-A"

    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={
            "nombre": "Tercero Alfa",
            "tower": "b",
            "apartment": "A1",
            "celular": "311 222 3344",
            "photo_b64": FOTO,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["package"]["tower"] == "B"
    assert r.json()["package"]["apartment"] == "A1"


def test_etiquetas_en_plantillas_y_ocultamiento_en_operacion(client):
    _configurar(True, "Bloque", "Departamento")
    login(client, "residente1")
    r = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Etiqueta",
            "visitor_apellidos": "Visible",
            "subject": "prueba de etiquetas",
            "visitor_role": "visitante",
            "hours": 4,
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 200, r.text
    page = client.get("/cuenta").text
    assert "Bloque 1 · 101" in page

    login(client, "guarda1")
    r = client.post("/api/scan", json={"token": r.json()["token"], "action": "entrada"})
    assert r.status_code == 200, r.text
    page = client.get("/guarda").text
    assert '<label>Bloque <input name="tower"' in page
    assert '<label>Departamento <input name="apartment"' in page
    assert "Bloque 1 · 101" in page  # destino de la visita
    assert 'data-etiqueta-torre="Bloque"' in page
    assert 'data-etiqueta-apartamento="Departamento"' in page

    login(client, "admin1")
    page = client.get("/admin/cuentas").text
    assert "Bloque · Departamento" in page
    assert "Bloque" in page and "Departamento" in page
    page = client.get("/admin/historial").text
    assert '<label>Bloque <input name="torre"' in page
    assert '<label>Departamento <input name="apto"' in page
    assert "Bloque 1 · 101" in page

    _configurar(False, "Bloque", "Departamento")
    page = client.get("/admin/historial?torre=B").text
    assert 'name="torre"' not in page
    assert "&torre=" not in page
    assert '<label>Departamento <input name="apto"' in page
    assert "Bloque 1 · 101" in page  # el historial conserva la torre existente

    login(client, "guarda1")
    page = client.get("/guarda").text
    assert 'name="tower"' not in page
    assert 'id="edit-v-torre"' not in page
    assert "<label>Bloque" not in page  # el campo de captura desaparece
    assert "Bloque 1 · 101" in page  # el registro histórico conserva su torre visible

    login(client, "admin1")
    page = client.get("/admin/cuentas?q=residente1").text
    assert 'name="tower"' not in page
    assert '<label>Bloque' not in page
    assert "<th>Bloque · Departamento</th>" in page
    assert "Bloque 1 · 101" in page  # la tabla de cuentas conserva la torre histórica


def test_js_usa_configuracion_y_etiquetas():
    app_js = open("app/static/app.js", encoding="utf-8").read()
    assert "function configuracionConjunto" in app_js
    assert "function textoDestino" in app_js
    assert "datos.usaTorre" in app_js

    for archivo in (
        "app/static/js/guarda_ingresos.js",
        "app/static/js/guarda_paquetes.js",
        "app/static/js/porteria.js",
        "app/static/js/residente.js",
        "app/static/js/admin_historial.js",
        "app/static/js/piscina.js",
    ):
        codigo = open(archivo, encoding="utf-8").read()
        assert "textoDestino(" in codigo or "textoPaseVisita(" in codigo, archivo
    paquetes_js = open("app/static/js/guarda_paquetes.js", encoding="utf-8").read()
    assert "configuracionConjunto()" in paquetes_js
    assert "camposUbicacion(cfg, true)" in paquetes_js
    assert "etiquetaApartamento" in app_js
    assert re.search(r"conTorreConfigurada\(\s*\{", paquetes_js)
    assert "function booleanoConfig" in app_js
    assert 'window.t("js.config.etiquetas_caracteres")' in open(
        "app/static/js/admin.js", encoding="utf-8"
    ).read()
    assert "Las etiquetas solo pueden llevar letras y espacios." in open(
        "app/i18n/es.json", encoding="utf-8"
    ).read()
    assert "function conTorreConfigurada" in app_js
    assert "incluirTorre" not in app_js
    assert "function asignarCampo" in app_js
    assert "function mostrarErrorEnPagina" in app_js
    assert "function esc" in app_js
    assert "if (usaTorre && campo)" in app_js
    for archivo in (
        "app/static/js/admin.js",
        "app/static/js/piscina.js",
        "app/static/js/porteria.js",
        "app/static/js/residente.js",
    ):
        assert "const esc =" not in open(archivo, encoding="utf-8").read(), archivo
    base_html = open("app/templates/base.html", encoding="utf-8").read()
    assert base_html.index("/static/app.js") < base_html.index("{% block scripts %}")
    for plantilla in (
        "admin.html",
        "admin_cuentas.html",
        "admin_historial.html",
        "guarda.html",
        "guarda_paquetes.html",
        "piscina.html",
        "residente.html",
    ):
        assert '{% extends "base.html" %}' in open(
            f"app/templates/{plantilla}", encoding="utf-8"
        ).read()
    admin_js = open("app/static/js/admin.js", encoding="utf-8").read()
    assert 'mostrarErrorEnPagina("configuracion-aviso"' in admin_js
    assert "if (!toggle)" in admin_js
    assert "configuracionEnviando" in admin_js
    assert 'valorCampo("config-etiqueta-torre")' in admin_js
    assert 'valorCampo("config-etiqueta-apartamento")' in admin_js
    assert 'window.t("js.config.sin_confirmar")' in admin_js
    for archivo in (
        "app/static/js/guarda_ingresos.js",
        "app/static/js/guarda_paquetes.js",
        "app/static/js/admin.js",
        "app/static/js/admin_historial.js",
    ):
        codigo = open(archivo, encoding="utf-8").read()
        assert re.search(r"conTorreConfigurada\(\s*\{", codigo), archivo
    assert "configuracionConjunto().usaTorre ? {tower" not in paquetes_js


def test_configuracion_usa_tipo_real_de_conjunto():
    from types import SimpleNamespace

    from app.configuracion_conjunto import _conjunto_de, configuracion_ubicacion, texto_destino

    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        admin = db.query(User).filter(User.username == "admin1").one()
        falso = SimpleNamespace(usa_torre=False, etiqueta_torre="Falso", conjunto=conjunto)
        assert _conjunto_de(conjunto) is conjunto
        assert _conjunto_de(admin) is conjunto
        assert _conjunto_de(falso) is conjunto
        assert configuracion_ubicacion(falso)["etiqueta_torre"] == conjunto.etiqueta_torre

    assert texto_destino(None, "4", "1005") == "T4 · 1005"
    cfg_custom = SimpleNamespace(
        usa_torre=True, etiqueta_torre="Bloque", etiqueta_apartamento="Departamento"
    )
    assert texto_destino(SimpleNamespace(conjunto=cfg_custom), "4", "1005") == "Bloque 4 · 1005"

    from app.models import UsuarioInvalido

    assert UsuarioInvalido("clave_corta").clave == "error.usuario.clave_corta"

    from app.main import _error_columna_existente

    assert _error_columna_existente(SimpleNamespace(orig=Exception("duplicate column name: usa_torre")), "usa_torre")
    assert not _error_columna_existente(SimpleNamespace(orig=Exception("database is locked")), "usa_torre")
    assert not _error_columna_existente(SimpleNamespace(orig=Exception("table \"conjuntos\" already exists")), "usa_torre")
    assert _error_columna_existente(SimpleNamespace(orig=Exception('column "usa_torre" of relation "conjuntos" already exists')), "usa_torre")


def test_destino_con_etiqueta_de_varias_palabras(client):
    _configurar(True, "Torre Principal", "Departamento")
    rid = crear_cuenta_activa(
        _username("destino_multipalabra"), role="residente", tower="PH", apartment="101-A"
    )
    login(client, "guarda1")
    for consulta in ("Torre Principal PH 101-A", "PH 101-A"):
        r = client.get("/api/residentes", params={"q": consulta})
        assert r.status_code == 200, r.text
        assert rid in {res["id"] for res in r.json()["residentes"]}
    _configurar(True, "Torre", "Apartamento")
    r = client.get("/api/residentes", params={"q": "Torre PH 101-A"})
    assert r.status_code == 200, r.text
    assert rid in {res["id"] for res in r.json()["residentes"]}

    from app.utils import patron_like

    assert patron_like("%") == "%!%%"
    assert patron_like("_") == "%!_%"


def test_busqueda_residentes_sin_torre_por_varias_palabras_y_apartamento(client):
    _configurar(False, "Bloque", "Departamento")
    sufijo = uuid_mod.uuid4().hex[:8]
    apto = f"A{sufijo[:3]}"
    ana_perez = crear_cuenta_activa(
        _username("ana_perez"),
        nombres="Ana",
        apellidos=f"Pérez{sufijo}",
        apartment=apto,
    )
    ana_gomez = crear_cuenta_activa(
        _username("ana_gomez"),
        nombres="Ana",
        apellidos=f"Gómez{sufijo}",
        apartment=f"B{sufijo[:3]}",
    )
    login(client, "guarda1")

    r = client.get("/api/residentes", params={"q": f"Ana Pérez{sufijo}"})
    assert r.status_code == 200
    ids = {res["id"] for res in r.json()["residentes"]}
    assert ana_perez in ids
    assert ana_gomez not in ids

    r = client.get("/api/residentes", params={"q": apto})
    assert r.status_code == 200
    ids = {res["id"] for res in r.json()["residentes"]}
    assert ana_perez in ids

    r = client.get("/api/residentes", params={"q": "x" * 61})
    assert r.status_code == 400

    r = client.get("/api/residentes", params={"q": "%"})
    assert r.status_code == 200
    ids = {res["id"] for res in r.json()["residentes"]}
    assert ana_perez not in ids
    assert ana_gomez not in ids


def test_busqueda_por_terminos_clave_con_etiqueta_configurada(client):
    _configurar(True, "Bloque", "Departamento")
    sufijo = uuid_mod.uuid4().hex[:8]
    username_b = _username("busq_b")
    username_4 = _username("busq_4")
    resid_b = crear_cuenta_activa(
        username_b,
        nombres="Lucía",
        apellidos=f"Este{sufijo}",
        tower="B",
        apartment="101-A",
    )
    resid_4 = crear_cuenta_activa(
        username_4,
        nombres="Mateo",
        apellidos=f"Norte{sufijo}",
        tower="4",
        apartment="1005",
    )
    login(client, "guarda1")

    def ids(consulta):
        r = client.get("/api/residentes", params={"q": consulta})
        assert r.status_code == 200, r.text
        return {res["id"] for res in r.json()["residentes"]}

    assert resid_b in ids("Bloque B")
    assert resid_4 not in ids("Bloque B")
    assert resid_4 in ids("Bloque 4")
    assert resid_b not in ids("Bloque 4")
    assert resid_b in ids("Bloque B 101-A")
    assert resid_4 in ids("Bloque 4 1005")
    assert resid_4 in ids("4 1005")
    assert resid_4 in ids("T4.1005")
    assert resid_4 in ids("1005")
    assert resid_b in ids("101-A")
    assert resid_b not in ids("Bloque")  # la etiqueta sola no lista a todos
    assert resid_4 not in ids("Bloque")
    for fragmento in ("Blo", "blo", "que"):
        assert resid_4 not in ids(fragmento), fragmento
        assert resid_b not in ids(fragmento), fragmento
    assert resid_b in ids("Blo B")
    assert resid_4 not in ids("Blo B")
    assert resid_4 in ids("Blo 4 1005")
    assert resid_b not in ids("Blo 4 1005")
    assert ids("B") == set()  # mínimo 2 caracteres en servidor
    r = client.get("/api/residentes", params={"q": "%"})
    assert r.status_code == 200 and r.json()["residentes"] == []

    login(client, "admin1")
    page = client.get("/admin/cuentas", params={"q": "Bloque 4"}).text
    tbody = page.split("<tbody>")[1].split("</tbody>")[0]
    assert username_4 in tbody
    assert username_b not in tbody
    page = client.get("/admin/cuentas", params={"q": "B"}).text
    assert username_b not in page
    assert username_4 not in page

    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={
            "nombre": f"Tercero {sufijo}",
            "tower": "4",
            "apartment": "1005",
            "celular": "311 222 3344",
            "description": "busqueda etiqueta",
            "photo_b64": FOTO,
        },
    )
    assert r.status_code == 200, r.text
    uuid_pkg = r.json()["package"]["uuid"]
    try:
        for consulta in ("Bloque 4", "Bloque 4 1005", "1005"):
            r = client.get("/api/packages/terceros", params={"q": consulta})
            assert r.status_code == 200
            assert uuid_pkg in {p["uuid"] for p in r.json()["paquetes"]}, consulta
        r = client.get("/api/packages/terceros", params={"q": "B"})
        assert r.status_code == 200 and r.json()["paquetes"] == []

        login(client, "admin1")
        page = client.get(
            "/admin/historial",
            params={"tipo": "paquetes", "q": "Bloque 4"},
        ).text
        assert f"Tercero {sufijo}" in page
        page = client.get(
            "/admin/historial",
            params={"tipo": "paquetes", "q": "B"},
        ).text
        assert f"Tercero {sufijo}" not in page
    finally:
        login(client, "guarda1")
        client.post(f"/api/packages/{uuid_pkg}/cancelar")


def test_busqueda_con_etiquetas_de_una_letra(client):
    """Las etiquetas son arbitrarias: A/B también funcionan como torre/apartamento."""
    sufijo = uuid_mod.uuid4().hex[:8]
    resid_b = crear_cuenta_activa(
        _username("etq_b"),
        nombres="Lucía",
        apellidos=f"Este{sufijo}",
        tower="B",
        apartment="101-A",
    )
    resid_a = crear_cuenta_activa(
        _username("etq_a"),
        nombres="Mateo",
        apellidos=f"Norte{sufijo}",
        tower="A",
        apartment="1005",
    )
    login(client, "admin1")
    r = client.patch(
        "/api/admin/configuracion",
        json={"usa_torre": True, "etiqueta_torre": "A", "etiqueta_apartamento": "B"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["etiqueta_torre"] == "A"
    assert r.json()["etiqueta_apartamento"] == "B"

    login(client, "guarda1")

    def ids(consulta):
        r = client.get("/api/residentes", params={"q": consulta})
        assert r.status_code == 200, r.text
        return {res["id"] for res in r.json()["residentes"]}

    assert resid_b in ids("A B 101-A")
    assert resid_a not in ids("A B 101-A")
    assert resid_a in ids("A A 1005")
    assert resid_b not in ids("A A 1005")
    assert resid_b in ids("B 101-A")
    assert resid_a in ids("A 1005")
    assert resid_b not in ids("A 1005")
    assert ids("A") == set()  # etiqueta sola y mínimo 2 caracteres


def test_busqueda_api_respeta_limite_por_ruta(client, monkeypatch):
    from collections import deque
    from time import monotonic

    from app import limitador

    login(client, "guarda1")
    with SessionLocal() as db:
        guarda_id = db.query(User).filter(User.username == "guarda1").one().id
    monkeypatch.setattr(limitador, "HABILITADO", True)
    monkeypatch.setattr(limitador, "LIMITE_GLOBAL_MAX", 0)
    limitador.reiniciar()
    try:
        ahora = monotonic()
        limitador._intentos[f"buscar-residentes:{guarda_id}:peer:testclient"] = deque(
            [ahora] * 120
        )
        limitador._intentos[f"buscar-terceros:{guarda_id}:peer:testclient"] = deque(
            [ahora] * 120
        )
        for url in ("/api/residentes?q=Residenta", "/api/packages/terceros?q=GUIA"):
            r = client.get(url)
            assert r.status_code == 429, url
            assert int(r.headers["retry-after"]) >= 1
    finally:
        limitador.reiniciar()


def test_exportacion_paquetes_usa_etiquetas_y_exige_contexto(client):
    from app.routers.web import _hoja_paquetes

    _configurar(True, "Bloque", "Departamento")
    login(client, "admin1")
    r = client.get("/admin/exportar?paquetes=1")
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    hoja = wb["Paquetes"]
    assert hoja.cell(1, 5).value == "Bloque"
    assert hoja.cell(1, 6).value == "Departamento"

    wb_sin_contexto = Workbook()
    with pytest.raises(ValueError):
        _hoja_paquetes(wb_sin_contexto, [], {})
    with SessionLocal() as db:
        with pytest.raises(ValueError):
            _hoja_paquetes(wb_sin_contexto, [], {}, db=db, conjunto_id=999_999)
        with pytest.raises(ValueError):
            _hoja_paquetes(wb_sin_contexto, [], {}, db=db)
        _hoja_paquetes(wb_sin_contexto, [], {}, db=db, conjunto_id=conjunto_test_id())
    hoja_contexto = wb_sin_contexto["Paquetes"]
    assert hoja_contexto.cell(1, 5).value == "Bloque"
    assert hoja_contexto.cell(1, 6).value == "Departamento"

    wb_config = Workbook()
    _hoja_paquetes(
        wb_config,
        [],
        {},
        config={"usa_torre": True, "etiqueta_torre": "Módulo", "etiqueta_apartamento": "Unidad"},
    )
    assert wb_config["Paquetes"].cell(1, 5).value == "Módulo"
    assert wb_config["Paquetes"].cell(1, 6).value == "Unidad"


def test_base_tolera_usuario_ausente(client):
    page = client.get("/login").text
    assert 'data-usa-torre="true"' in page
    assert 'data-etiqueta-torre="Torre"' in page


def test_paquete_sin_torre_con_residente_historico_se_reclama_y_confirma(client):
    _configurar(False, "Bloque", "Departamento")
    username = _username("res_pkg")
    rid = crear_cuenta_activa(
        username, role="residente", tower="B", apartment="A1"
    )
    login(client, "guarda1")
    r = client.post(
        "/api/packages",
        json={"resident_id": rid, "description": "caja", "photo_b64": FOTO},
    )
    assert r.status_code == 200, r.text
    pkg_uuid = r.json()["package"]["uuid"]
    assert r.json()["package"]["tower"] == "B"
    assert r.json()["package"]["apartment"] == "A1"

    login(client, username)
    r = client.get(f"/api/packages/{pkg_uuid}/pass")
    assert r.status_code == 200, r.text
    token = r.json()["token"]

    login(client, "guarda1")
    r = client.post(f"/api/packages/{pkg_uuid}/entregar", json={"token": token})
    assert r.status_code == 200, r.text
    assert r.json()["package"]["status"] == "entregado"

    login(client, username)
    r = client.post(f"/api/packages/{pkg_uuid}/confirmar")
    assert r.status_code == 200, r.text
    assert r.json()["package"]["status"] == "confirmado"

    login(client, username)
    r = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Visita",
            "visitor_apellidos": "Histórica",
            "subject": "torre histórica",
            "visitor_role": "visitante",
            "hours": 4,
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["visit"]["tower"] == "B"
    assert r.json()["visit"]["apartment"] == "A1"

    login(client, "admin1")
    r = client.post("/api/piscina/ingreso", json={"resident_id": rid})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        fila = db.query(PoolAccess).filter(PoolAccess.resident_id == rid).order_by(PoolAccess.id.desc()).first()
        assert fila.tower == "B"
        assert fila.apartment == "A1"


def test_busqueda_no_lista_por_fragmento_de_etiqueta(client):
    """Un fragmento de la etiqueta no activa los campos compuestos con ella."""
    _configurar(True, "Torre", "Apartamento")
    sufijo = uuid_mod.uuid4().hex[:8]
    res_torre = crear_cuenta_activa(
        _username("frag_t"),
        nombres="Ana",
        apellidos=f"Sol{sufijo}",
        tower="7",
        apartment="701",
    )
    res_nombre = crear_cuenta_activa(
        _username("frag_n"),
        nombres="Víctor",
        apellidos=f"Real{sufijo}",
        tower="8",
        apartment="801",
    )
    login(client, "guarda1")

    def ids(consulta):
        r = client.get("/api/residentes", params={"q": consulta})
        assert r.status_code == 200, r.text
        return {res["id"] for res in r.json()["residentes"]}

    for fragmento in ("Tor", "tor", "To", "rre", "Torre Pr"):
        assert res_torre not in ids(fragmento), fragmento
    assert res_torre in ids("Tor 7 701")
    assert res_nombre in ids("Tor 8 801")
    assert res_torre in ids("Torre 7")
    assert res_torre in ids("7-701")
    assert res_torre in ids("7.701")
    assert res_nombre in ids("tor")  # un campo real que contiene el fragmento sí coincide


def test_ayudas_usan_etiquetas_configuradas_y_sin_t4_fijo(client):
    _configurar(True, "Bloque", "Apto")
    login(client, "guarda1")
    page = client.get("/guarda/paquetes").text
    assert "Bloque 4 1005" in page
    assert "bloque 4, bloque 4 1005, 4-1005 o 4.1005" in page
    assert "T4 1005" not in page
    assert "T4.1005" not in page
    assert "Torre y apartamento son obligatorios" not in page
    assert page.count("son obligatorios: todo paquete tiene destino") == 1

    login(client, "admin1")
    page = client.get("/admin/cuentas").text
    assert "bloque y apto" in page
    assert "bloque 4 1005, 4-1005" in page
    assert "T4 1005" not in page

    page = client.get("/admin/paquetes/csv").text
    assert "los campos bloque y apto deben coincidir con los del residente" in page
    assert "los campos bloque y apto se guardan tal como vienen en la etiqueta" in page
    assert "Si se escribe, torre y apartamento" not in page

    page = client.get("/admin/disputas").text
    assert "bloque y apto, fecha y orden" in page

    _configurar(False, "Bloque", "Apto")
    login(client, "admin1")
    page = client.get("/admin/paquetes/csv").text
    assert "el campo apto debe coincidir con el del residente" in page
    assert "el campo apto se guarda tal como viene en la etiqueta" in page
    assert "Si se escribe, torre y apartamento" not in page
    assert "Para un tercero, torre y apartamento" not in page
    page = client.get("/admin/disputas").text
    assert "apto, fecha y orden" in page

    login(client, "guarda1")
    page = client.get("/guarda/paquetes").text
    assert "Por nombre, apellido, usuario o apto; escribe al menos 2 caracteres." in page
    assert "T4 1005" not in page


def test_catalogos_sin_t4_fijo_en_ayudas_de_ubicacion():
    for idioma in ("es", "en", "pt", "fr"):
        datos = json.loads(
            Path(f"app/i18n/{idioma}.json").read_text(encoding="utf-8")
        )
        for clave in (
            "paquetes.residente_ayuda_con_torre",
            "cuentas.resumen_destino_con_torre",
        ):
            assert "T4" not in datos[clave], (idioma, clave)


def test_campos_de_etiquetas_alineados_en_rejilla(client):
    """Los dos textboxes comparten rejilla de dos columnas y se apilan en móvil."""
    login(client, "admin1")
    page = client.get("/admin").text
    inicio = page.index('id="configuracion-conjunto"')
    tarjeta = page[inicio:page.index("</section>", inicio)]
    assert 'class="row campos-etiquetas"' in tarjeta
    assert tarjeta.index('id="config-etiqueta-torre"') < tarjeta.index(
        'id="config-etiqueta-apartamento"'
    )
    assert "Etiqueta para torre" in tarjeta
    assert "Etiqueta para apartamento" in tarjeta

    css = open("app/static/style.css", encoding="utf-8").read()
    assert ".campos-etiquetas {" in css
    assert "grid-template-columns: repeat(2, minmax(0, 1fr));" in css
    assert "align-items: end;" in css
    assert "@media (max-width: 560px)" in css
    assert "grid-template-columns: minmax(0, 1fr);" in css

    client.cookies.set("vie_idioma", "en")
    page_en = client.get("/admin").text
    inicio = page_en.index('id="configuracion-conjunto"')
    tarjeta_en = page_en[inicio:page_en.index("</section>", inicio)]
    assert 'class="row campos-etiquetas"' in tarjeta_en
    assert tarjeta_en.count("Label for") == 2
