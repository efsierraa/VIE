"""Zona horaria por conjunto (#258): herencia, override, API, UI y cortes de hora."""
from __future__ import annotations

import asyncio
import html
import io
import json
import re
from datetime import datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, text

from conftest import conjunto_test_id, login
from app import i18n, main as main_mod, paises, recordatorios
from app.auth import hash_password
from app.database import SessionLocal
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    Conjunto,
    EditLog,
    NotificationLog,
    Organization,
    Package,
    User,
    Visit,
)
from app.routers import web

CABECERA_CSV = (
    "fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,"
    "descripcion,guia,recibido_por,estado,celular,marca_unica"
)


@pytest.fixture(autouse=True)
def restaurar_conjunto():
    """Restaura país, zona y etiquetas del conjunto de pruebas tras cada test."""
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        original = (
            conjunto.pais,
            conjunto.zona_horaria,
            conjunto.usa_torre,
            conjunto.etiqueta_torre,
            conjunto.etiqueta_apartamento,
            conjunto.email_habilitado,
            conjunto.whatsapp_habilitado,
        )
        ultima_edicion = db.query(EditLog).order_by(EditLog.id.desc()).first()
        max_edicion = ultima_edicion.id if ultima_edicion is not None else 0
    yield
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        (
            conjunto.pais,
            conjunto.zona_horaria,
            conjunto.usa_torre,
            conjunto.etiqueta_torre,
            conjunto.etiqueta_apartamento,
            conjunto.email_habilitado,
            conjunto.whatsapp_habilitado,
        ) = original
        db.query(EditLog).filter(EditLog.id > max_edicion).delete(synchronize_session=False)
        db.commit()


def _conjunto_datos(pais="CO", zona_horaria=None):
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        conjunto.pais = pais
        conjunto.zona_horaria = zona_horaria
        db.commit()


def _conjunto_actual() -> Conjunto:
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        db.expunge(conjunto)
        return conjunto


def _payload_config(zona_horaria="sin_campo", **extra):
    datos = {
        "usa_torre": True,
        "etiqueta_torre": "Torre",
        "etiqueta_apartamento": "Apartamento",
    }
    if zona_horaria != "sin_campo":
        datos["zona_horaria"] = zona_horaria
    datos.update(extra)
    return datos


class _ConjuntoFalso:
    def __init__(self, pais, zona_horaria=None):
        self.pais = pais
        self.zona_horaria = zona_horaria


class _UsuarioFalso:
    def __init__(self, pais, zona_horaria=None):
        self.conjunto = _ConjuntoFalso(pais, zona_horaria)


class _AdaptadorFalso:
    habilitado_global = True

    def __init__(self):
        self.configurado = True
        self.envios: list[dict] = []

    async def enviar(self, destinatario: str, asunto: str, texto: str) -> None:
        self.envios.append({"destinatario": destinatario, "asunto": asunto, "texto": texto})


def test_catalogo_zonas_herencia_y_fallbacks():
    for codigo in paises.PAISES_HABILITADOS:
        zonas = paises.ZONAS_POR_PAIS[codigo]
        assert zonas
        assert paises.PERFILES[codigo].zona_horaria in zonas

    assert paises.zona_horaria_efectiva(_ConjuntoFalso("CO")).key == "America/Bogota"
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("MX")).key == "America/Mexico_City"
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("US")).key == "America/New_York"
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("CA")).key == "America/Toronto"
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("CA", "America/Vancouver")).key == "America/Vancouver"
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("CA", "America/St_Johns")).key == "America/St_Johns"
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("CA", "No/Existe")).key == "America/Toronto"
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("CO", "America/Bogota")).key == "America/Bogota"
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("MX", "America/Cancun")).key == "America/Cancun"
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("US", "America/Los_Angeles")).key == "America/Los_Angeles"
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("US", "No/Existe")).key == "America/New_York"
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("US", "Europe/Madrid")).key == "Europe/Madrid"
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("ZZ")).key == "America/Bogota"
    assert paises.origen_zona_horaria(_ConjuntoFalso("MX")) == "pais"
    assert paises.origen_zona_horaria(_ConjuntoFalso("MX", "America/Cancun")) == "personalizada"
    assert paises.origen_zona_horaria(_ConjuntoFalso("MX", "No/Existe")) == "pais"
    # ZoneInfo se cachea por nombre: misma instancia para la misma zona.
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("MX")) is paises.zona_horaria_de("MX")

    assert paises.validar_zona_horaria("MX", "") is None
    assert paises.validar_zona_horaria("MX", None) is None
    assert paises.validar_zona_horaria("MX", " America/Cancun ") == "America/Cancun"
    with pytest.raises(paises.ZonaHorariaInvalida):
        paises.validar_zona_horaria("MX", "America/Bogota")
    with pytest.raises(paises.ZonaHorariaInvalida):
        paises.validar_zona_horaria("US", "No/Existe")
    with pytest.raises(paises.ZonaHorariaInvalida):
        paises.validar_zona_horaria("CO", "Europe/Madrid")
    assert paises.validar_zona_horaria(
        "CO", "Europe/Madrid", actual="Europe/Madrid"
    ) == "Europe/Madrid"
    with pytest.raises(paises.ZonaHorariaInvalida):
        paises.validar_zona_horaria(None, "America/Bogota")
    with pytest.raises(paises.ZonaHorariaInvalida):
        paises.validar_zona_horaria("ZZ", "America/Bogota")
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("BR")).key == "America/Sao_Paulo"
    assert paises.zona_horaria_efectiva(_ConjuntoFalso("BR", "America/Manaus")).key == "America/Manaus"
    assert paises.validar_zona_horaria("BR", " America/Manaus ") == "America/Manaus"
    with pytest.raises(paises.ZonaHorariaInvalida):
        paises.validar_zona_horaria("BR", "America/Bogota")
    assert paises.validar_zona_horaria("CA", " America/Toronto ") == "America/Toronto"
    assert paises.validar_zona_horaria("CA", "America/Vancouver") == "America/Vancouver"
    with pytest.raises(paises.ZonaHorariaInvalida):
        paises.validar_zona_horaria("CA", "America/New_York")
    with pytest.raises(paises.ZonaHorariaInvalida):
        paises.validar_zona_horaria("CA", "America/Bogota")
    assert len(paises.ZONAS_POR_PAIS["CA"]) == 14
    assert paises.ZONAS_POR_PAIS["CA"][0] == "America/Toronto"
    opciones_ca = paises.opciones_zona_horaria("CA")
    assert {"valor": "America/Toronto", "etiqueta": "Toronto (America/Toronto)"} in opciones_ca
    assert {"valor": "America/St_Johns", "etiqueta": "St. John's (America/St_Johns)"} in opciones_ca
    assert {"valor": "America/Regina", "etiqueta": "Regina (America/Regina)"} in opciones_ca

    opciones = paises.opciones_zona_horaria("MX")
    assert {"valor": "America/Mexico_City", "etiqueta": "Ciudad de México (America/Mexico_City)"} in opciones
    assert any(o["valor"] == "America/Cancun" and o["etiqueta"] == "Cancún (America/Cancun)" for o in opciones)
    anterior = i18n.idioma_contexto_bruto()
    token = i18n.establecer_idioma_contexto("en")
    try:
        opciones_en = paises.opciones_zona_horaria("MX")
        assert {"valor": "America/Mexico_City", "etiqueta": "Mexico City (America/Mexico_City)"} in opciones_en
        assert {"valor": "America/Bogota", "etiqueta": "Bogota (America/Bogota)"} in paises.opciones_zona_horaria("CO")
        assert {"valor": "America/Toronto", "etiqueta": "Toronto (America/Toronto)"} in paises.opciones_zona_horaria("CA")
        assert {"valor": "America/Vancouver", "etiqueta": "Vancouver (America/Vancouver)"} in paises.opciones_zona_horaria("CA")
    finally:
        i18n.restaurar_idioma_contexto(token, anterior)


def test_migracion_zona_horaria_idempotente(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'vie-zona-horaria.db'}")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE conjuntos (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, "
            "code VARCHAR(40) NOT NULL)"
        )
        conn.exec_driver_sql(
            "INSERT INTO conjuntos (name, code) VALUES ('Uno', 'uno'), ('Dos', 'dos')"
        )
    monkeypatch.setattr(main_mod, "engine", engine)
    try:
        main_mod._agregar_zona_horaria_conjunto()
        main_mod._agregar_zona_horaria_conjunto()  # idempotente
        columna = next(c for c in inspect(engine).get_columns("conjuntos") if c["name"] == "zona_horaria")
        assert columna["nullable"] is True
        assert columna["type"].length == 64
        with engine.begin() as conn:
            filas = conn.exec_driver_sql("SELECT zona_horaria FROM conjuntos ORDER BY id").all()
        assert [fila[0] for fila in filas] == [None, None]  # sin backfill
    finally:
        engine.dispose()


def test_conjunto_nuevo_nace_sin_override():
    sufijo = uuid4().hex[:6]
    with SessionLocal() as db:
        org = Organization(name=f"Org zona {sufijo}")
        conjunto = Conjunto(
            name=f"Sin zona {sufijo}",
            code=f"sz{sufijo}",
            organization=org,
        )
        db.add_all([org, conjunto])
        db.commit()
        db.refresh(conjunto)
        assert conjunto.zona_horaria is None
        assert paises.zona_horaria_efectiva(conjunto).key == "America/Bogota"
        org_id, conjunto_id = org.id, conjunto.id
    with SessionLocal() as db:
        db.query(Conjunto).filter(Conjunto.id == conjunto_id).delete(synchronize_session=False)
        db.query(Organization).filter(Organization.id == org_id).delete(synchronize_session=False)
        db.commit()


def test_patch_configuracion_conserva_limpia_valida_y_audita(client):
    _conjunto_datos(pais="MX", zona_horaria="America/Cancun")
    login(client, "admin1")

    # Campo ausente: compatibilidad con clientes existentes, conserva el override.
    r = client.patch("/api/admin/configuracion", json=_payload_config())
    assert r.status_code == 200, r.text
    assert r.json()["zona_horaria"] == "America/Cancun"
    assert r.json()["zona_horaria_efectiva"] == "America/Cancun"
    assert _conjunto_actual().zona_horaria == "America/Cancun"

    # Zona de otro país o arbitraria: 400 y no cambia.
    for invalida in ("America/Bogota", "No/Existe", "America/Cancun; DROP TABLE"):
        r = client.patch(
            "/api/admin/configuracion",
            json=_payload_config(zona_horaria=invalida),
        )
        assert r.status_code == 400, (invalida, r.text)
        assert invalida in r.json()["detail"]
    assert _conjunto_actual().zona_horaria == "America/Cancun"

    # Cadena vacía limpia el override; hereda la zona del perfil MX.
    r = client.patch("/api/admin/configuracion", json=_payload_config(zona_horaria=""))
    assert r.status_code == 200, r.text
    assert r.json()["zona_horaria"] is None
    assert r.json()["zona_horaria_efectiva"] == "America/Mexico_City"
    assert _conjunto_actual().zona_horaria is None

    # Zona curada válida se guarda y audita.
    r = client.patch(
        "/api/admin/configuracion",
        json=_payload_config(zona_horaria="America/Monterrey"),
    )
    assert r.status_code == 200, r.text
    assert r.json()["zona_horaria"] == "America/Monterrey"
    assert r.json()["zona_horaria_efectiva"] == "America/Monterrey"
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        assert conjunto.zona_horaria == "America/Monterrey"
        fila = (
            db.query(EditLog)
            .filter(
                EditLog.entity_type == "conjunto",
                EditLog.entity_uuid == str(conjunto.id),
            )
            .order_by(EditLog.id.desc())
            .first()
        )
        assert fila is not None
        assert "zona horaria" in fila.cambios
        assert "America/Monterrey" in fila.cambios

    # null también limpia el override.
    r = client.patch(
        "/api/admin/configuracion",
        json=_payload_config(zona_horaria=None),
    )
    assert r.status_code == 200, r.text
    assert r.json()["zona_horaria"] is None
    assert r.json()["zona_horaria_efectiva"] == "America/Mexico_City"
    assert _conjunto_actual().zona_horaria is None


def test_patch_configuracion_permisos_y_superadmin(client):
    _conjunto_datos(pais="CO", zona_horaria=None)
    payload = _payload_config(zona_horaria="America/Bogota")
    for usuario in ("guarda1", "residente1"):
        login(client, usuario)
        assert client.patch("/api/admin/configuracion", json=payload).status_code == 403

    superuser = f"superzona{uuid4().hex[:6]}"
    with SessionLocal() as db:
        db.add(
            User(
                username=superuser,
                password_hash=hash_password("claveSuper1"),
                nombres="Súper",
                apellidos="Zona",
                role=ROLE_SUPERADMIN,
                conjunto_id=None,
                active=True,
            )
        )
        db.commit()
    try:
        login(client, superuser, password="claveSuper1", conjunto=CODIGO_PLATAFORMA)
        assert client.patch("/api/admin/configuracion", json=payload).status_code == 403
    finally:
        with SessionLocal() as db:
            db.query(User).filter(User.username == superuser).delete(synchronize_session=False)
            db.commit()

    login(client, "admin1")
    r = client.patch("/api/admin/configuracion", json=payload)
    assert r.status_code == 200, r.text
    assert r.json()["zona_horaria"] == "America/Bogota"


def test_filtros_y_perfil_reciben_zona_efectiva(monkeypatch):
    momento = datetime(2026, 1, 11, 6, 0)  # UTC naive
    usuario_mx = _UsuarioFalso("MX", "America/Mexico_City")
    usuario_cancun = _UsuarioFalso("MX", "America/Cancun")
    usuario_us = _UsuarioFalso("US", "America/Los_Angeles")
    assert web._zona_de_usuario(usuario_mx).key == "America/Mexico_City"
    assert web.fmt_dt({"user": usuario_mx}, momento) == "11/01 00:00"
    assert web.fmt_dt({"user": usuario_cancun}, momento) == "11/01 01:00"
    assert web.fmt_date({"user": usuario_mx}, momento) == "11/01/2026"
    # 06:00 UTC del 11 es 22:00 del 10 en Los Ángeles.
    assert web.fmt_dt({"user": usuario_us}, momento) == "10/01 22:00"
    assert web.fmt_date({"user": usuario_us}, momento) == "10/01/2026"
    # El filtro no modifica la marca original.
    assert getattr(momento, "tzinfo", None) is None

    perfil = web._perfil_de_usuario(usuario_us)
    assert perfil.zona_horaria == "America/Los_Angeles"
    assert json.loads(paises.perfil_json(perfil))["zona_horaria"] == "America/Los_Angeles"
    assert paises.perfil_ui("MX", zona_horaria="America/Cancun")["zona_horaria"] == "America/Cancun"

    # Un conjunto en contexto (plantillas sin usuario) también usa su override.
    assert web.fmt_dt({"conjunto": _ConjuntoFalso("US", "America/Los_Angeles")}, momento) == "10/01 22:00"
    # Sin conjunto ni perfil degrada a Colombia.
    assert web.fmt_dt({}, momento) == "11/01 01:00"


def test_admin_render_selector_heredado_override_e_historico(client):
    _conjunto_datos(pais="CO", zona_horaria=None)
    login(client, "admin1")
    page = client.get("/admin").text
    assert 'id="configuracion-form"' in page
    assert 'id="config-zona-horaria" name="zona_horaria"' in page
    assert 'data-zona-pais="America/Bogota"' in page
    assert re.search(r'<option value="" selected>Según el país \(America/Bogota\)</option>', page)
    assert "Bogotá (America/Bogota)" in page
    assert '<optgroup label="Colombia">' in page
    assert 'id="config-zona-efectiva" class="hint" role="status" aria-live="polite"' in page
    assert "Zona efectiva: America/Bogota (según el país)" in page
    assert "Según el país (America/Bogota)" in page

    # Override curado: opción seleccionada y hint de origen personalizado.
    _conjunto_datos(pais="MX", zona_horaria="America/Cancun")
    page = client.get("/admin").text
    assert '<option value="America/Cancun" selected>Cancún (America/Cancun)</option>' in page
    assert re.search(r'<option value=""[^>]*>Según el país \(America/Mexico_City\)</option>', page)
    assert not re.search(r'<option value=""[^>]*selected[^>]*>', page)
    assert "Según el país (America/Mexico_City)" in page
    assert "Ciudad de México (America/Mexico_City)" in page
    assert "Zona efectiva: America/Cancun (personalizada)" in page

    # Canadá: Toronto por defecto y sus zonas curadas en el selector.
    _conjunto_datos(pais="CA", zona_horaria=None)
    page = client.get("/admin").text
    assert re.search(r'<option value="" selected>Según el país \(America/Toronto\)</option>', page)
    assert '<optgroup label="Canadá">' in page
    assert "Toronto (America/Toronto)" in page
    assert "Vancouver (America/Vancouver)" in page
    assert "Zona efectiva: America/Toronto (según el país)" in page

    # Opción heredada de país sin override.
    _conjunto_datos(pais="US", zona_horaria=None)
    page = client.get("/admin").text
    assert re.search(r'<option value="" selected>Según el país \(America/New_York\)</option>', page)
    assert "Nueva York (America/New_York)" in page
    assert "Los Ángeles (America/Los_Angeles)" in page
    assert "Zona efectiva: America/New_York (según el país)" in page

    # Zona histórica fuera de la lista: se incluye como opción personalizada seleccionada.
    _conjunto_datos(pais="CO", zona_horaria="Europe/Madrid")
    page = client.get("/admin").text
    assert '<option value="Europe/Madrid" data-historica="1" selected>Zona guardada: Europe/Madrid</option>' in page
    assert "Zona efectiva: Europe/Madrid (guardada fuera del catálogo del país)" in page
    assert _conjunto_actual().zona_horaria == "Europe/Madrid"

    # Datos que recibe el cliente llevan la zona efectiva del conjunto.
    _conjunto_datos(pais="MX", zona_horaria="America/Cancun")
    login(client, "guarda1")
    guarda = client.get("/guarda").text
    match = re.search(r'data-perfil-pais="([^"]+)"', guarda)
    assert match
    perfil = json.loads(html.unescape(match.group(1)))
    assert perfil["codigo"] == "MX"
    assert perfil["zona_horaria"] == "America/Cancun"


def test_admin_js_y_css_soporten_zona_horaria():
    admin_js = open("app/static/js/admin.js", encoding="utf-8").read()
    assert "config-zona-horaria" in admin_js
    assert "config-zona-efectiva" in admin_js
    assert "zona_horaria:" in admin_js
    assert "actualizarZonaEfectiva" in admin_js
    assert "admin.config_zona_efectiva_personalizada" in admin_js
    css = open("app/static/style.css", encoding="utf-8").read()
    bloque = css[css.index(".campo-zona-horaria"):]
    assert "min-height: 44px" in bloque
    assert "font-size: 16px" in bloque


def test_hoy_limites_de_dia_y_historial_usan_zona_del_conjunto(client, monkeypatch):
    _conjunto_datos(pais="US", zona_horaria="America/Los_Angeles")
    visit_uuid = str(uuid4())
    marcador = f"Zona Hora {uuid4().hex[:6]}"
    with SessionLocal() as db:
        residente = db.query(User).filter(User.username == "residente1").one()
        visita = Visit(
            uuid=visit_uuid,
            short_code=None,
            conjunto_id=conjunto_test_id(),
            visitor_name=f"{marcador} Apellido",
            visitor_nombres="Zona",
            visitor_apellidos="Hora",
            subject="corte de día",
            visitor_role="visitante",
            resident_id=residente.id,
            tower="1",
            apartment="101",
            status="dentro",
            created_at=datetime(2026, 1, 11, 5, 0),
            expires_at=datetime(2026, 1, 12, 5, 0),
            entry_at=datetime(2026, 1, 11, 5, 0),  # 21:00 del 10 en Los Ángeles
        )
        db.add(visita)
        db.commit()
        visit_id = visita.id
    try:
        monkeypatch.setattr(web, "utcnow", lambda: datetime(2026, 1, 11, 6, 0))
        login(client, "admin1")
        page_admin = client.get("/admin").text
        assert "fecha=2026-01-10" in page_admin
        assert "fecha=2026-01-11" not in page_admin

        page_10 = client.get("/admin/historial?tipo=ingresos&fecha=2026-01-10").text
        assert marcador in page_10
        page_11 = client.get("/admin/historial?tipo=ingresos&fecha=2026-01-11").text
        assert marcador not in page_11

        # Misma marca UTC, corte en Nueva York (perfil US) la ubicaría el 11.
        _conjunto_datos(pais="US", zona_horaria=None)
        page_11_ny = client.get("/admin/historial?tipo=ingresos&fecha=2026-01-11").text
        assert marcador in page_11_ny
    finally:
        with SessionLocal() as db:
            db.query(Visit).filter(Visit.id == visit_id).delete(synchronize_session=False)
            db.commit()


def test_recordatorios_clave_diaria_usa_zona_efectiva(monkeypatch):
    _conjunto_datos(pais="MX", zona_horaria="America/Cancun")
    username = f"zona_rec_{uuid4().hex[:8]}"
    with SessionLocal() as db:
        usuario = User(
            username=username,
            password_hash=hash_password("clave123"),
            nombres="Zona",
            apellidos="Recordatorio",
            role="residente",
            conjunto_id=conjunto_test_id(),
            tower="9",
            apartment="901",
            email="zona@example.com",
            active=True,
        )
        db.add(usuario)
        db.flush()
        uid = usuario.id
        paquete = Package(
            conjunto_id=conjunto_test_id(),
            uuid=str(uuid4()),
            short_code=f"Z{uuid4().hex[:6].upper()}",
            resident_id=uid,
            description="recordatorio zona",
            status="en_porteria",
            created_at=datetime(2026, 1, 10, 20, 0),
            tower="9",
            apartment="901",
        )
        db.add(paquete)
        db.commit()
        pid = paquete.id
        uid = usuario.id
    try:
        adaptador = _AdaptadorFalso()
        # 05:30 UTC del 11: en Cancún (UTC-5) son las 00:30 del 11; con el
        # perfil Mexico_City (UTC-6) serían las 23:30 del 10.
        momento = datetime(2026, 1, 11, 5, 30)
        with SessionLocal() as db:
            residente = db.get(User, uid)
            enviados = asyncio.run(
                recordatorios.enviar_a_residente(
                    db,
                    residente,
                    ahora=momento,
                    adaptadores={recordatorios.CANAL_EMAIL: adaptador},
                )
            )
            assert enviados == 1
            fila = (
                db.query(NotificationLog)
                .filter(NotificationLog.package_id == pid)
                .one()
            )
            assert fila.clave_unica == f"{pid}:email:2026-01-11"
    finally:
        with SessionLocal() as db:
            db.query(NotificationLog).filter(NotificationLog.package_id == pid).delete(
                synchronize_session=False
            )
            db.query(Package).filter(Package.id == pid).delete(synchronize_session=False)
            db.query(User).filter(User.id == uid).delete(synchronize_session=False)
            db.commit()


def test_csv_contingencia_usa_zona_efectiva_y_no_cambia_utc(client):
    _conjunto_datos(pais="MX", zona_horaria="America/Cancun")
    login(client, "admin1")
    marca = f"zona-{uuid4().hex[:8]}"
    descripcion = f"CSV zona {uuid4().hex[:8]}"
    fecha_texto = "2026-01-15 10:30"
    fila = ",".join(
        [
            fecha_texto,
            "tercero",
            "",
            "Tercero",
            "Zona",
            "B",
            "201",
            descripcion,
            "",
            "Guarda Zona",
            "",
            "",
            marca,
        ]
    )
    contenido = (CABECERA_CSV + "\n" + fila + "\n").encode("utf-8")
    respuesta = client.post(
        "/api/admin/paquetes/csv/preview",
        files={"file": ("paquetes_zona.csv", io.BytesIO(contenido), "text/csv")},
    )
    assert respuesta.status_code == 200, respuesta.text
    preview = respuesta.json()
    assert preview["filas"][0]["estado"] == "crear"
    assert preview["filas"][0]["fecha_hora"] == "2026-01-15 10:30"

    respuesta = client.post(
        "/api/admin/paquetes/csv/importar",
        files={"file": ("paquetes_zona.csv", io.BytesIO(contenido), "text/csv")},
    )
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["creados"] == 1
    with SessionLocal() as db:
        paquete = db.query(Package).filter(Package.description == descripcion).one()
        pid = paquete.id
        # Cancún es UTC-5: 10:30 local = 15:30 UTC (Mexico_City daría 16:30).
        assert paquete.created_at == datetime(2026, 1, 15, 15, 30)
    try:
        # Cambiar la zona no modifica la marca UTC ya guardada.
        r = client.patch(
            "/api/admin/configuracion",
            json=_payload_config(zona_horaria="America/Mexico_City"),
        )
        assert r.status_code == 200, r.text
        with SessionLocal() as db:
            paquete = db.get(Package, pid)
            assert paquete.created_at == datetime(2026, 1, 15, 15, 30)
            conjunto = db.get(Conjunto, conjunto_test_id())
            # 15:30 UTC en Mexico_City (UTC-6) son las 09:30.
            assert web.fmt_dt({"conjunto": conjunto}, paquete.created_at) == "15/01 09:30"
    finally:
        with SessionLocal() as db:
            db.query(Package).filter(Package.id == pid).delete(synchronize_session=False)
            db.commit()


def test_cambiar_zona_no_altera_instantes_guardados(client):
    _conjunto_datos(pais="MX", zona_horaria=None)
    login(client, "admin1")
    with SessionLocal() as db:
        residente = db.query(User).filter(User.username == "residente1").one()
        paquete = Package(
            conjunto_id=conjunto_test_id(),
            uuid=str(uuid4()),
            short_code=f"U{uuid4().hex[:6].upper()}",
            resident_id=residente.id,
            description="instante utc intacto",
            status="en_porteria",
            created_at=datetime(2026, 1, 11, 5, 0),
            tower="1",
            apartment="101",
        )
        db.add(paquete)
        db.commit()
        pid = paquete.id
    try:
        r = client.patch(
            "/api/admin/configuracion",
            json=_payload_config(zona_horaria="America/Cancun"),
        )
        assert r.status_code == 200, r.text
        with SessionLocal() as db:
            paquete = db.get(Package, pid)
            conjunto = db.get(Conjunto, conjunto_test_id())
            assert paquete.created_at == datetime(2026, 1, 11, 5, 0)
            assert web.fmt_date({"conjunto": conjunto}, paquete.created_at) == "11/01/2026"
            conjunto.zona_horaria = None
            db.commit()
            assert web.fmt_date({"conjunto": conjunto}, paquete.created_at) == "10/01/2026"
    finally:
        with SessionLocal() as db:
            db.query(Package).filter(Package.id == pid).delete(synchronize_session=False)
            db.commit()
