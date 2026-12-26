"""Estadísticas agregadas de visitas web y versión opcional en la landing (#363)."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func
from starlette.requests import Request

from app import estadisticas_web, limitador
from app.auth import hash_password
from app.database import SessionLocal
from app.i18n import IDIOMAS
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    EstadisticasWebConfig,
    User,
    VisitaWebHora,
)
from conftest import login

RAIZ = Path(__file__).resolve().parents[1]
JS_WEB = RAIZ / "app" / "static" / "js" / "estadisticas_web.js"
PLANTILLA_PLATAFORMA = RAIZ / "app" / "templates" / "plataforma.html"
PLANTILLA_LANDING = RAIZ / "app" / "templates" / "landing.html"


def _catalogos() -> dict[str, dict[str, str]]:
    return {
        idioma: json.loads(
            (RAIZ / "app" / "i18n" / f"{idioma}.json").read_text(encoding="utf-8")
        )
        for idioma in IDIOMAS
    }


@pytest.fixture(autouse=True)
def limpiar_estadisticas_web(monkeypatch):
    """Aísla el búfer, el geo y las filas nuevas en cada prueba."""
    monkeypatch.delenv("VIE_GEOIP_DB", raising=False)
    estadisticas_web.restablecer_buffer()
    estadisticas_web.restablecer_geo()
    estadisticas_web.invalidar_cache_publica()
    with SessionLocal() as db:
        db.query(VisitaWebHora).delete()
        db.query(EstadisticasWebConfig).delete()
        db.commit()
    yield
    estadisticas_web.restablecer_buffer()
    estadisticas_web.restablecer_geo()
    estadisticas_web.invalidar_cache_publica()
    with SessionLocal() as db:
        db.query(VisitaWebHora).delete()
        db.query(EstadisticasWebConfig).delete()
        db.commit()


@pytest.fixture
def cliente_superadmin():
    sufijo = uuid4().hex[:8]
    username = f"jefeweb{sufijo}"
    with SessionLocal() as db:
        cuenta = User(
            username=username,
            password_hash=hash_password("claveSuper1"),
            nombres="Súper",
            apellidos="Web",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add(cuenta)
        db.commit()
        usuario_id = cuenta.id
    cliente = TestClient(app)
    try:
        login(cliente, username, password="claveSuper1", conjunto=CODIGO_PLATAFORMA)
        yield cliente
    finally:
        with SessionLocal() as db:
            db.query(User).filter(User.id == usuario_id).delete()
            db.commit()


def _fila(ciudad: str = "", pais: str = "", visitas: int = 1, hora=None):
    return VisitaWebHora(
        hora_utc=hora or datetime(2026, 12, 26, 11, 0, 0),
        pais=pais,
        ciudad=ciudad,
        visitas=visitas,
    )


def _insertar_visitas(filas) -> None:
    with SessionLocal() as db:
        db.add_all(filas)
        db.commit()


def _total_visitas() -> int:
    with SessionLocal() as db:
        return int(
            db.query(func.coalesce(func.sum(VisitaWebHora.visitas), 0)).scalar() or 0
        )


def test_middleware_cuenta_solo_paginas_publicas_anonimas(client, monkeypatch):
    for ruta in ("/", "/login", "/acerca", "/suscribirse", "/condiciones"):
        assert client.get(ruta).status_code == 200, ruta
    assert client.get("/no-existe").status_code == 404
    assert client.get("/health").status_code == 200
    assert client.get("/static/style.css").status_code == 200

    # Bots, prefetch y UA vacío no cuentan.
    assert client.get("/acerca", headers={"User-Agent": "Googlebot/2.1"}).status_code == 200
    assert client.get("/acerca", headers={"Sec-Purpose": "prefetch"}).status_code == 200
    assert client.get("/acerca", headers={"User-Agent": ""}).status_code == 200
    estadisticas_web.volcar_pendientes()
    assert _total_visitas() == 5

    # Con sesión abierta las páginas públicas tampoco son tráfico anónimo.
    login(client, "admin1")
    assert client.get("/acerca").status_code == 200
    assert client.get("/plataforma").status_code == 403
    client.cookies.clear()
    estadisticas_web.volcar_pendientes()
    assert _total_visitas() == 5
    assert client.get("/acerca").status_code == 200
    estadisticas_web.volcar_pendientes()
    assert _total_visitas() == 6

    # Un fallo al registrar nunca rompe la respuesta.
    def _falla(*args, **kwargs):
        raise RuntimeError("retraso simulado")

    monkeypatch.setattr(estadisticas_web, "registrar_visita", _falla)
    assert client.get("/acerca").status_code == 200


def test_debe_contar_filtra_metodo_estado_y_ruta():
    class _Respuesta:
        def __init__(self, status_code=200, content_type="text/html; charset=utf-8"):
            self.status_code = status_code
            self.headers = {"content-type": content_type}

    class _Request:
        def __init__(self, path="/", method="GET", cookies=None, headers=None):
            self.method = method
            self.url = SimpleNamespace(path=path)
            self.cookies = cookies or {}
            self.headers = {
                "user-agent": "Mozilla/5.0",
                **{
                    str(clave).lower(): valor
                    for clave, valor in (headers or {}).items()
                },
            }

    assert estadisticas_web.debe_contar(_Request(), _Respuesta())
    assert not estadisticas_web.debe_contar(_Request(method="HEAD"), _Respuesta())
    assert not estadisticas_web.debe_contar(_Request(method="POST"), _Respuesta())
    assert not estadisticas_web.debe_contar(_Request(), _Respuesta(404))
    assert not estadisticas_web.debe_contar(_Request(), _Respuesta(200, "application/json"))
    assert not estadisticas_web.debe_contar(_Request(path="/admin"), _Respuesta())
    assert not estadisticas_web.debe_contar(_Request(path="/plataforma"), _Respuesta())
    assert not estadisticas_web.debe_contar(
        _Request(cookies={estadisticas_web.SESSION_COOKIE: "x"}), _Respuesta()
    )
    assert not estadisticas_web.debe_contar(
        _Request(headers={"Sec-Purpose": "prefetch"}), _Respuesta()
    )
    assert not estadisticas_web.debe_contar(
        _Request(headers={"User-Agent": "curl/8.0"}), _Respuesta()
    )


def test_registrar_visita_agrupa_por_hora_pais_y_ciudad_sin_duplicar():
    ahora = datetime(2026, 12, 26, 12, 40, 0)
    estadisticas_web.registrar_visita(
        ip="", pais_cabecera="co", ciudad_cabecera="  Bogotá  ", ahora=ahora
    )
    estadisticas_web.registrar_visita(
        ip="", pais_cabecera="CO", ciudad_cabecera="Bogotá", ahora=ahora
    )
    estadisticas_web.registrar_visita(
        ip="", pais_cabecera="", ciudad_cabecera="", ahora=ahora
    )
    estadisticas_web.registrar_visita(
        ip="", pais_cabecera="", ciudad_cabecera="", ahora=ahora
    )
    assert estadisticas_web.volcar_pendientes() == 4
    with SessionLocal() as db:
        filas = db.query(VisitaWebHora).order_by(VisitaWebHora.ciudad).all()
        assert len(filas) == 2
        vacia = next(fila for fila in filas if fila.ciudad == "")
        assert (vacia.pais, vacia.visitas, vacia.hora_utc) == (
            "",
            2,
            datetime(2026, 12, 26, 12, 0, 0),
        )
        bogota = next(fila for fila in filas if fila.ciudad.lower().startswith("bogot"))
        assert bogota.pais == "CO"
        assert bogota.visitas == 2
    assert "ip" not in {columna.name for columna in VisitaWebHora.__table__.columns}


def test_volcado_fallido_descarta_lote_sin_duplicar(monkeypatch):
    estadisticas_web.registrar_visita(
        ip="", pais_cabecera="CO", ciudad_cabecera="Bogotá"
    )

    def _falla(*args, **kwargs):
        raise RuntimeError("base caida")

    monkeypatch.setattr(estadisticas_web, "_insertar_por_dialecto", _falla)
    assert estadisticas_web.volcar_pendientes() == 0
    assert estadisticas_web._descartadas == 1
    monkeypatch.undo()
    assert estadisticas_web.volcar_pendientes() == 0
    assert _total_visitas() == 0


def test_lector_geo_reintenta_si_el_archivo_aparece(monkeypatch, tmp_path):
    ruta = tmp_path / "geo.mmdb"
    monkeypatch.setenv("VIE_GEOIP_DB", str(ruta))
    estadisticas_web.restablecer_geo()
    assert estadisticas_web._obtener_lector() is None
    assert estadisticas_web._geo_ultimo_intento is None
    ruta.write_bytes(b"no es una base mmdb")
    assert estadisticas_web._obtener_lector() is None
    assert estadisticas_web._geo_ultimo_intento is not None


def test_resolver_ciudad_usa_base_local_y_no_llama_para_ip_privada(monkeypatch):
    llamadas = []

    class _Lector:
        def city(self, ip):
            llamadas.append(ip)
            return SimpleNamespace(
                city=SimpleNamespace(name="Mountain View", names={"en": "Mountain View"}),
                country=SimpleNamespace(iso_code="US"),
                registered_country=SimpleNamespace(iso_code="US"),
            )

    monkeypatch.setattr(estadisticas_web, "_obtener_lector", lambda: _Lector())
    assert estadisticas_web.resolver_ciudad("8.8.8.8") == ("US", "Mountain View")
    assert llamadas == ["8.8.8.8"]
    assert estadisticas_web.resolver_ciudad("127.0.0.1") == ("", "")
    assert estadisticas_web.resolver_ciudad("10.0.0.4") == ("", "")
    assert llamadas == ["8.8.8.8"]
    assert estadisticas_web.resolver_ciudad("", "co", "  medellín  ") == ("CO", "medellín")
    assert estadisticas_web.resolver_ciudad("", "XX", "No válida ✕") == ("", "No válida")


def test_cabeceras_de_ciudad_solo_con_proxies_confiables(monkeypatch):
    import ipaddress

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "query_string": b"",
        "headers": [
            (b"host", b"testserver"),
            (b"cf-connecting-ip", b"8.8.8.8"),
            (b"cf-ipcountry", b"co"),
            (b"cf-ipcity", b"Bogot%C3%A1"),
        ],
        "client": ("10.0.0.1", 1234),
        "scheme": "http",
        "server": ("testserver", 80),
        "root_path": "",
    }
    peticion = Request(scope)
    monkeypatch.setattr(limitador, "MODO_IP", "cf-connecting-ip")
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", None)
    monkeypatch.setattr(limitador, "CONFIAR_PROXY", True)
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", ())
    assert estadisticas_web.datos_de_visita(peticion) == ("8.8.8.8", "", "")
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", (ipaddress.ip_network("10.0.0.0/8"),))
    monkeypatch.setattr(limitador, "CONFIAR_PROXY", False)
    assert estadisticas_web.datos_de_visita(peticion) == ("8.8.8.8", "CO", "Bogotá")


def test_resumen_ventanas_ciudades_y_top_sin_nombres_publicos():
    ahora = datetime(2026, 12, 26, 12, 30, 0)
    filas = []
    # Ciudades del día actual en el mismo bucket horario.
    for indice in range(12):
        filas.append(
            _fila(
                ciudad=f"Ciudad {indice:02d}",
                pais="CO",
                visitas=indice + 1,
                hora=ahora.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1),
            )
        )
    filas.append(
        _fila(
            ciudad="",
            pais="CO",
            visitas=4,
            hora=ahora.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1),
        )
    )
    # Fuera del día pero dentro de semana/mes; fuera de semana/mes pero dentro del año.
    filas.append(_fila(ciudad="Semana", pais="MX", visitas=3, hora=ahora - timedelta(days=3)))
    filas.append(_fila(ciudad="Mes", pais="BR", visitas=2, hora=ahora - timedelta(days=20)))
    filas.append(_fila(ciudad="Anio", pais="US", visitas=5, hora=ahora - timedelta(days=180)))
    _insertar_visitas(filas)

    with SessionLocal() as db:
        diario = estadisticas_web.resumen(db, "diario", ahora=ahora)
        assert diario["ventana"] == "diario"
        assert diario["granularidad"] == "hora"
        assert len(diario["serie"]) == 24
        assert sum(fila["visitas"] for fila in diario["serie"]) == diario["total"]
        assert diario["total"] == sum(range(1, 13)) + 4
        assert diario["ciudades_distintas"] == 12
        assert len(diario["ciudades"]) == 10
        assert diario["ciudades"][0]["ciudad"] == "Ciudad 11"
        assert diario["ciudades"][0]["visitas"] == 12
        assert diario["otras_ciudades"]["ciudades"] == 2
        assert diario["sin_ciudad"]["visitas"] == 4
        assert diario["promedio"] == round(diario["total"] / 24, 2)
        assert diario["pico"]["visitas"] == diario["total"]
        assert diario["pico"]["clave"].startswith("2026-12-26T11:")
        assert diario["total_periodo_anterior"] == 0
        assert diario["variacion_porcentaje"] is None
        assert diario["con_ciudad"]["visitas"] == 78
        assert abs(
            sum(fila["porcentaje"] for fila in diario["ciudades"])
            + diario["otras_ciudades"]["porcentaje"]
            + diario["sin_ciudad"]["porcentaje"]
            - 100.0
        ) <= 0.6
        assert "Ciudad 00" not in {fila["ciudad"] for fila in diario["ciudades"]}

        semanal = estadisticas_web.resumen(db, "semanal", ahora=ahora)
        mensual = estadisticas_web.resumen(db, "mensual", ahora=ahora)
        anual = estadisticas_web.resumen(db, "anual", ahora=ahora)
        assert (len(semanal["serie"]), len(mensual["serie"]), len(anual["serie"])) == (
            7,
            30,
            12,
        )
        assert semanal["total"] == diario["total"] + 3
        assert mensual["total"] == semanal["total"] + 2
        assert anual["total"] == mensual["total"] + 5
        assert all(
            sum(fila["visitas"] for fila in datos["serie"]) == datos["total"]
            for datos in (semanal, mensual, anual)
        )
        with pytest.raises(estadisticas_web.VentanaInvalida):
            estadisticas_web.resumen(db, "semestre", ahora=ahora)

    # La versión pública no expone nombres de ciudades y respeta el interruptor.
    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(estadisticas_web, "geo_disponible", lambda: True)
        with SessionLocal() as db:
            publico = estadisticas_web.resumen_publico(db, ahora=ahora)
        assert publico is not None
        assert publico["total"] == mensual["total"]
        assert publico["ciudades_distintas"] == mensual["ciudades_distintas"]
        assert publico["ciudades_distintas"] == 14
        assert "ciudades" not in publico
        assert "Ciudad 00" not in json.dumps(publico, ensure_ascii=False)
    finally:
        monkeypatch.undo()


def test_resumen_metricas_pico_variacion_y_cobertura(monkeypatch):
    ahora = datetime(2026, 12, 26, 12, 0, 0)
    _insertar_visitas(
        [
            _fila(ciudad="Bogotá", pais="CO", visitas=6, hora=ahora - timedelta(hours=1)),
            _fila(ciudad="Medellín", pais="CO", visitas=2, hora=ahora - timedelta(days=1)),
            _fila(ciudad="", pais="CO", visitas=2, hora=ahora - timedelta(days=1)),
            _fila(ciudad="Bogotá", pais="CO", visitas=5, hora=ahora - timedelta(days=8)),
        ]
    )
    monkeypatch.setattr(estadisticas_web, "geo_disponible", lambda: True)
    with SessionLocal() as db:
        datos = estadisticas_web.resumen(db, "semanal", ahora=ahora)
    assert datos["total"] == 10
    assert datos["promedio"] == round(10 / 7, 2)
    assert datos["pico"]["visitas"] == 6
    assert datos["pico"]["clave"] == "2026-12-26"
    assert datos["total_periodo_anterior"] == 5
    assert datos["variacion_porcentaje"] == 100.0
    assert datos["con_ciudad"] == {"visitas": 8, "porcentaje": 80.0}


def test_plataforma_no_cae_si_falla_config_web(cliente_superadmin, monkeypatch):
    monkeypatch.setattr(
        estadisticas_web,
        "mostrar_en_landing",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("fallo")),
    )
    assert cliente_superadmin.get("/plataforma").status_code == 200


def test_retencion_de_agregados_web_13_meses():
    ahora = datetime(2026, 12, 26, 12, 0, 0)
    vieja = _fila(ciudad="Vieja", pais="CO", visitas=9, hora=ahora - timedelta(days=430))
    reciente = _fila(ciudad="Nueva", pais="CO", visitas=2, hora=ahora - timedelta(days=30))
    _insertar_visitas([vieja, reciente])
    with SessionLocal() as db:
        assert estadisticas_web.purgar_visitas_antiguas(db, ahora=ahora) == 1
        restantes = db.query(VisitaWebHora).all()
        assert [fila.ciudad for fila in restantes] == ["Nueva"]
        assert estadisticas_web.purgar_visitas_antiguas(db, ahora=ahora) == 0


def test_api_estadisticas_solo_superadmin_y_sin_cache(client, cliente_superadmin):
    assert client.get("/api/plataforma/estadisticas-web").status_code == 401
    login(client, "admin1")
    assert client.get("/api/plataforma/estadisticas-web").status_code == 403
    assert (
        client.patch(
            "/api/plataforma/estadisticas-web/config",
            json={"mostrar_en_landing": True},
            headers={"Origin": "http://testserver"},
        ).status_code
        == 403
    )
    client.cookies.clear()

    respuesta = cliente_superadmin.get("/api/plataforma/estadisticas-web")
    assert respuesta.status_code == 200
    assert respuesta.headers["cache-control"] == "no-store"
    datos = respuesta.json()
    assert datos["ventana"] == "mensual"
    assert datos["granularidad"] == "dia"
    assert len(datos["serie"]) == 30
    assert cliente_superadmin.get(
        "/api/plataforma/estadisticas-web?ventana=diario"
    ).json()["ventana"] == "diario"
    invalida = cliente_superadmin.get(
        "/api/plataforma/estadisticas-web?ventana=siglo"
    )
    assert invalida.status_code == 400
    assert "Ventana" in invalida.json()["detail"]

    cambio = cliente_superadmin.patch(
        "/api/plataforma/estadisticas-web/config",
        json={"mostrar_en_landing": True},
        headers={"Origin": "http://testserver"},
    )
    assert cambio.status_code == 200
    assert cambio.json()["config"]["mostrar_en_landing"] is True
    with SessionLocal() as db:
        fila = db.get(EstadisticasWebConfig, 1)
        assert fila is not None and fila.mostrar_en_landing is True
        assert fila.actualizado_por and fila.actualizado_por.startswith("jefeweb")
    apagado = cliente_superadmin.patch(
        "/api/plataforma/estadisticas-web/config",
        json={"mostrar_en_landing": False},
        headers={"Origin": "http://testserver"},
    )
    assert apagado.status_code == 200
    assert apagado.json()["config"]["mostrar_en_landing"] is False


def test_landing_version_opcional_sin_nombres_de_ciudades(client, monkeypatch):
    ahora = datetime.now().replace(minute=0, second=0, microsecond=0)
    _insertar_visitas(
        [
            _fila(ciudad="Bogotá Secreta", pais="CO", visitas=7, hora=ahora),
            _fila(ciudad="Medellín Secreta", pais="CO", visitas=3, hora=ahora),
        ]
    )
    monkeypatch.setattr(estadisticas_web, "geo_disponible", lambda: True)
    with SessionLocal() as db:
        assert estadisticas_web.mostrar_en_landing(db) is False

    pagina = client.get("/")
    assert pagina.status_code == 200
    assert "landing-actividad-titulo" not in pagina.text
    assert "Bogotá Secreta" not in pagina.text

    with SessionLocal() as db:
        estadisticas_web.actualizar_mostrar_en_landing(db, True, "prueba-actor")
    estadisticas_web.invalidar_cache_publica()
    pagina = client.get("/")
    assert pagina.status_code == 200
    assert 'id="landing-actividad-titulo"' in pagina.text
    assert "Actividad pública" in pagina.text
    assert "10" in pagina.text
    assert "2" in pagina.text
    assert "Bogotá Secreta" not in pagina.text
    assert "Medellín Secreta" not in pagina.text

    client.cookies.set("vie_idioma", "en")
    ingles = client.get("/")
    assert "Public activity" in ingles.text
    assert "Page views" in ingles.text
    client.cookies.clear()

    with SessionLocal() as db:
        estadisticas_web.actualizar_mostrar_en_landing(db, False, "prueba-actor")
    assert 'id="landing-actividad-titulo"' not in client.get("/").text

    # Sin datos o con fallo de consulta la sección se oculta y la landing responde.
    with SessionLocal() as db:
        estadisticas_web.actualizar_mostrar_en_landing(db, True, "prueba-actor")
    with SessionLocal() as db:
        db.query(VisitaWebHora).delete()
        db.commit()
    estadisticas_web.invalidar_cache_publica()
    assert 'id="landing-actividad-titulo"' not in client.get("/").text
    with SessionLocal() as db:
        db.add(_fila(ciudad="Bogotá", pais="CO", visitas=1, hora=ahora))
        db.commit()
    monkeypatch.setattr(
        estadisticas_web,
        "resumen_publico",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("fallo")),
    )
    assert client.get("/").status_code == 200
    assert 'id="landing-actividad-titulo"' not in client.get("/").text


def test_plantilla_panel_ids_claves_csp_y_orden(cliente_superadmin):
    panel = cliente_superadmin.get("/plataforma").text
    assert 'id="estadisticas-web"' in panel
    assert panel.index('id="asistente-uso"') < panel.index('id="estadisticas-web"')
    assert panel.index('id="estadisticas-web"') < panel.index('id="pagos-manuales"')
    etiqueta = re.search(r'<details[^>]*id="estadisticas-web"[^>]*>', panel).group(0)
    assert " open" not in etiqueta
    assert "estadisticas_web.js?v=" in panel
    assert "style=" not in panel
    assert re.search(r'<option value="mensual"[^>]*\bselected\b', panel)
    diario = cliente_superadmin.get("/plataforma?web_ventana=diario").text
    assert re.search(r'<option value="diario"[^>]*\bselected\b', diario)
    assert not re.search(r'<option value="mensual"[^>]*\bselected\b', diario)
    invalida = cliente_superadmin.get("/plataforma?web_ventana=siglo").text
    assert re.search(r'<option value="mensual"[^>]*\bselected\b', invalida)

    class _SinInline(HTMLParser):
        def __init__(self):
            super().__init__()
            self.scripts_inline = 0
            self.eventos_inline = []

        def handle_starttag(self, tag, attrs):
            atributos = dict(attrs)
            if tag.lower() == "script" and not atributos.get("src"):
                self.scripts_inline += 1
            for nombre, _valor in attrs:
                if nombre.lower().startswith("on"):
                    self.eventos_inline.append(f"{tag}:{nombre}")

    parser = _SinInline()
    parser.feed(panel)
    assert parser.scripts_inline == 0
    assert not parser.eventos_inline

    js = JS_WEB.read_text(encoding="utf-8")
    ids = set(re.findall(r'getElementById\("([^"]+)"\)', js))
    assert ids
    faltantes = sorted(ident for ident in ids if f'id="{ident}"' not in panel)
    assert not faltantes, "IDs usados por estadisticas_web.js sin nodo: " + ", ".join(faltantes)
    assert "innerHTML" not in js
    assert "eval(" not in js
    assert "window.tSeguro" in js
    assert "cache: \"no-store\"" in js

    catalogos = _catalogos()
    claves = {
        clave
        for clave in re.findall(r"plataforma\.web_[A-Za-z0-9_]+", panel + js)
        if not clave.endswith("_")
    }
    claves |= set(re.findall(r"landing\.actividad_[A-Za-z0-9_]+", PLANTILLA_LANDING.read_text(encoding="utf-8")))
    claves |= {
        "nav.estadisticas_web",
        "error.estadisticas.ventana_invalida",
        "error.estadisticas.config_invalida",
        "plataforma.web_unidad_hora",
        "plataforma.web_unidad_dia",
        "plataforma.web_unidad_mes",
    }
    assert claves
    for clave in sorted(claves):
        for idioma, catalogo in catalogos.items():
            assert catalogo.get(clave, "").strip(), f"{idioma}: falta {clave}"
