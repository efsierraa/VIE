"""Bloques clicables de estadísticas y tabla filtrada en /plataforma (#373)."""

from __future__ import annotations

import html as html_lib
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import suscripciones
from app.auth import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    Conjunto,
    Organization,
    PruebaSuscripcion,
    Suscripcion,
    User,
)
from app.utils import utcnow
from conftest import login

RAIZ = Path(__file__).resolve().parents[1]
JS_WEB = RAIZ / "app" / "static" / "js" / "estadisticas_web.js"

FILTROS_A_CAMPO = {
    "activas": "suscripciones_activas",
    "gracia": "en_gracia",
    "prueba": "pruebas_activas",
    "prueba_por_vencer": "pruebas_por_vencer",
    "vencida": "suscripciones_vencidas",
    "cancelada": "suscripciones_canceladas",
    "pendiente": "suscripciones_pendientes",
    "prueba_vencida": "pruebas_vencidas",
}


def _borrar_en_lotes(db, modelo, ids) -> None:
    for inicio in range(0, len(ids), 500):
        db.query(modelo).filter(modelo.id.in_(ids[inicio : inicio + 500])).delete(
            synchronize_session=False
        )


@pytest.fixture
def crear_entorno():
    creados = {"orgs": [], "conjuntos": [], "suscripciones": []}

    def crear(
        sufijo: str,
        *,
        estado: str | None = None,
        periodo_fin: datetime | None = None,
        gracia_hasta: datetime | None = None,
        cancelar_al_final: bool = False,
        prueba: dict | None = None,
        nombre: str | None = None,
        codigo: str | None = None,
    ) -> dict:
        with SessionLocal() as db:
            org = Organization(name=f"Org 373 {sufijo}")
            conjunto = Conjunto(
                organization=org,
                name=nombre or f"Conjunto 373 {sufijo}",
                code=codigo or f"c373{sufijo}"[:40],
                pais="CO",
                active=True,
            )
            db.add_all([org, conjunto])
            db.flush()
            creados["orgs"].append(org.id)
            creados["conjuntos"].append(conjunto.id)
            suscripcion_id = None
            if estado is not None:
                suscripcion = Suscripcion(
                    conjunto_id=conjunto.id,
                    estado=estado,
                    proveedor="manual",
                    precio_cop=50000,
                    moneda="COP",
                    checkout_token=f"tok-373-{sufijo}-" + "x" * 20,
                    periodo_inicio=datetime(2026, 12, 1, 0, 0, 0),
                    periodo_fin=periodo_fin,
                    gracia_hasta=gracia_hasta,
                    cancelar_al_final=cancelar_al_final,
                )
                db.add(suscripcion)
                db.flush()
                creados["suscripciones"].append(suscripcion.id)
                suscripcion_id = suscripcion.id
                if prueba is not None:
                    db.add(
                        PruebaSuscripcion(
                            suscripcion_id=suscripcion.id,
                            limite_usuarios=25,
                            **prueba,
                        )
                    )
            db.commit()
            return {
                "org_id": org.id,
                "conjunto_id": conjunto.id,
                "suscripcion_id": suscripcion_id,
                "nombre": conjunto.name,
            }

    yield crear

    with SessionLocal() as db:
        if creados["suscripciones"]:
            for inicio in range(0, len(creados["suscripciones"]), 500):
                db.query(PruebaSuscripcion).filter(
                    PruebaSuscripcion.suscripcion_id.in_(
                        creados["suscripciones"][inicio : inicio + 500]
                    )
                ).delete(synchronize_session=False)
            _borrar_en_lotes(db, Suscripcion, creados["suscripciones"])
        if creados["conjuntos"]:
            _borrar_en_lotes(db, Conjunto, creados["conjuntos"])
        if creados["orgs"]:
            _borrar_en_lotes(db, Organization, creados["orgs"])
        db.commit()


@pytest.fixture
def crear_lote_vencidas():
    creados = {"orgs": [], "conjuntos": [], "suscripciones": []}

    def crear(sufijo: str, cantidad: int, periodo_fin: datetime) -> None:
        with SessionLocal() as db:
            org = Organization(name=f"Org lote 373 {sufijo}")
            db.add(org)
            db.flush()
            creados["orgs"].append(org.id)
            conjuntos = [
                Conjunto(
                    organization_id=org.id,
                    name=f"Conjunto lote {sufijo} {numero:03d}",
                    code=f"l{sufijo}{numero:03d}"[:40],
                    pais="CO",
                    active=True,
                )
                for numero in range(cantidad)
            ]
            db.add_all(conjuntos)
            db.flush()
            creados["conjuntos"].extend(conjunto.id for conjunto in conjuntos)
            suscripciones = [
                Suscripcion(
                    conjunto_id=conjunto.id,
                    estado="activa",
                    proveedor="manual",
                    precio_cop=50000,
                    moneda="COP",
                    checkout_token=f"tok-lote-{sufijo}-{numero:03d}-" + "x" * 10,
                    periodo_inicio=datetime(2026, 12, 1, 0, 0, 0),
                    periodo_fin=periodo_fin,
                )
                for numero, conjunto in enumerate(conjuntos)
            ]
            db.add_all(suscripciones)
            db.commit()
            creados["suscripciones"].extend(s.id for s in suscripciones)

    yield crear

    with SessionLocal() as db:
        if creados["suscripciones"]:
            _borrar_en_lotes(db, Suscripcion, creados["suscripciones"])
        if creados["conjuntos"]:
            _borrar_en_lotes(db, Conjunto, creados["conjuntos"])
        if creados["orgs"]:
            _borrar_en_lotes(db, Organization, creados["orgs"])
        db.commit()


@pytest.fixture
def cliente_superadmin():
    sufijo = uuid4().hex[:8]
    username = f"jefeclick{sufijo}"
    with SessionLocal() as db:
        cuenta = User(
            username=username,
            password_hash=hash_password("claveSuper1"),
            nombres="Súper",
            apellidos="Click",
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


def _conteo_filtros(db, ahora: datetime) -> dict[str, int]:
    return {
        filtro: suscripciones.filtrar_suscripciones_plataforma(
            db, filtro, ahora=ahora
        )[1]
        for filtro in FILTROS_A_CAMPO
    }


def _bloque_suscripciones(html: str) -> str:
    return html[
        html.index('id="suscripciones-config"') : html.index('<details class="card org"')
    ]


def test_filtros_cubren_los_mismos_conteos_que_resumen_usuarios(crear_entorno):
    ahora = datetime(2026, 12, 26, 12, 0, 0)
    with SessionLocal() as db:
        dias_aviso = int(suscripciones.config_lectura(db).prueba_dias_aviso)
        antes = suscripciones.resumen_usuarios(db, ahora=ahora)
        filtros_antes = _conteo_filtros(db, ahora)
        assert suscripciones.normalizar_filtro_suscripcion(" VENCIDA ") == "vencida"
        assert suscripciones.normalizar_filtro_suscripcion("inventado") is None
        assert suscripciones.normalizar_filtro_suscripcion(None) is None

    sufijo = uuid4().hex[:8]
    crear_entorno(
        sufijo + "a1",
        estado="activa",
        periodo_fin=ahora + timedelta(days=10),
    )
    crear_entorno(
        sufijo + "a2",
        estado="activa",
        periodo_fin=ahora + timedelta(days=10),
        cancelar_al_final=True,
    )
    crear_entorno(
        sufijo + "a3",
        estado="cancelada",
        periodo_fin=ahora + timedelta(days=10),
    )
    crear_entorno(
        sufijo + "g",
        estado="activa",
        periodo_fin=ahora - timedelta(days=1),
        gracia_hasta=ahora + timedelta(days=2),
    )
    crear_entorno(
        sufijo + "ps",
        estado="pendiente",
        prueba={
            "inicio_en": ahora - timedelta(days=1),
            "fin_en": ahora + timedelta(days=dias_aviso),
        },
    )
    crear_entorno(
        sufijo + "pl",
        estado="pendiente",
        prueba={
            "inicio_en": ahora - timedelta(days=1),
            "fin_en": ahora + timedelta(days=dias_aviso + 5),
        },
    )
    crear_entorno(
        sufijo + "pv",
        estado="pendiente",
        prueba={
            "inicio_en": ahora - timedelta(days=10),
            "fin_en": ahora - timedelta(days=1),
        },
    )
    crear_entorno(
        sufijo + "v",
        estado="activa",
        periodo_fin=ahora - timedelta(days=1),
    )
    crear_entorno(
        sufijo + "c",
        estado="cancelada",
        periodo_fin=ahora - timedelta(days=1),
    )
    crear_entorno(sufijo + "p", estado="pendiente")
    crear_entorno(sufijo + "e")

    esperados = {
        "activas": 3,
        "gracia": 1,
        "prueba": 2,
        "prueba_por_vencer": 1,
        "vencida": 1,
        "cancelada": 1,
        "pendiente": 1,
        "prueba_vencida": 1,
    }
    with SessionLocal() as db:
        despues = suscripciones.resumen_usuarios(db, ahora=ahora)
        filtros_despues = _conteo_filtros(db, ahora)
        assert despues["exentas"] - antes["exentas"] == 1
        for filtro, campo in FILTROS_A_CAMPO.items():
            assert filtros_despues[filtro] - filtros_antes[filtro] == esperados[filtro]
            assert filtros_despues[filtro] - filtros_antes[filtro] == (
                despues[campo] - antes[campo]
            )
        ids, total, truncado = suscripciones.filtrar_suscripciones_plataforma(
            db, "activas", ahora=ahora, limite=2
        )
        assert len(ids) == 2
        assert total - filtros_antes["activas"] == 3
        assert truncado is True
        ids_cero, total_cero, truncado_cero = (
            suscripciones.filtrar_suscripciones_plataforma(
                db, "activas", ahora=ahora, limite=-5
            )
        )
        assert ids_cero == []
        assert total_cero == total
        assert truncado_cero is True


def test_estado_efectivo_y_filtro_aceptan_ahora_con_zona(crear_entorno):
    ahora = datetime(2026, 12, 26, 12, 0, 0)
    dato = crear_entorno(
        "tz",
        estado="activa",
        periodo_fin=ahora + timedelta(days=5),
    )
    with SessionLocal() as db:
        suscripcion = db.get(Suscripcion, dato["suscripcion_id"])
        aware = ahora.replace(tzinfo=timezone.utc)
        assert suscripciones.estado_efectivo(suscripcion, ahora=aware) == "activa"
        assert suscripciones.estado_efectivo(suscripcion, ahora=ahora) == "activa"
        assert suscripciones.resumen_usuarios(db, ahora=aware) == (
            suscripciones.resumen_usuarios(db, ahora=ahora)
        )
        assert suscripciones.filtrar_suscripciones_plataforma(
            db, "activas", ahora=aware
        ) == suscripciones.filtrar_suscripciones_plataforma(
            db, "activas", ahora=ahora
        )


def test_bloques_clicables_y_estaticos_en_el_panel(cliente_superadmin):
    html = cliente_superadmin.get(
        "/plataforma?q=abc&web_ventana=diario&org=12&conjunto=34"
    ).text
    panel = html_lib.unescape(html)

    for filtro in FILTROS_A_CAMPO:
        encontrado = re.search(
            rf'<a class="stat" href="([^"]+)" data-suscripcion-estado="{filtro}">',
            panel,
        )
        assert encontrado is not None, filtro
        url = urlsplit(encontrado.group(1))
        parametros = parse_qs(url.query)
        assert parametros["suscripcion_estado"] == [filtro]
        assert parametros["q"] == ["abc"]
        assert parametros["web_ventana"] == ["diario"]
        assert parametros["org"] == ["12"]
        assert parametros["conjunto"] == ["34"]
        assert url.path == "/plataforma"
        assert url.fragment == "suscripciones-config"
        assert f'suscripcion_estado={filtro}' in encontrado.group(1)

    assert '<div class="stat"><strong id="estadisticas-web-exentas"' in panel
    assert 'data-suscripcion-estado="exenta"' not in panel
    for ident in (
        "estadisticas-web-usuarios-registrados",
        "estadisticas-web-usuarios-habilitados",
        "estadisticas-web-usuarios-inactivos",
        "estadisticas-web-promedio",
        "estadisticas-web-pico",
        "estadisticas-web-variacion",
    ):
        assert f'<div class="stat"><strong id="{ident}"' in panel, ident

    assert (
        '<a class="stat" data-web-destino="serie" data-web-href="#estadisticas-web-serie-titulo" '
        'aria-disabled="true" tabindex="-1"><strong id="estadisticas-web-total"' in panel
    )
    assert (
        '<a class="stat" data-web-destino="ciudades" data-web-href="#estadisticas-web-ciudades-titulo" '
        'aria-disabled="true" tabindex="-1"><strong id="estadisticas-web-ciudades"' in panel
    )
    assert (
        '<a class="stat" data-web-destino="ubicacion" data-web-href="#estadisticas-web-ciudades-titulo" '
        'aria-disabled="true" tabindex="-1"><strong id="estadisticas-web-ubicacion"' in panel
    )
    assert "style=" not in html
    assert "onclick=" not in html

    js = JS_WEB.read_text(encoding="utf-8")
    for fragmento in (
        "urlFiltroSuscripcionWeb",
        'url.searchParams.set("suscripcion_estado", estado)',
        "recordarDestino",
        "ANCLA_PANEL_SUSCRIPCIONES_WEB",
        "ANCLA_FILTRO_SUSCRIPCIONES_WEB",
        'aria-disabled',
        "irAlResultado",
        "actualizarEnlacesEstadoWeb",
    ):
        assert fragmento in js, fragmento


def test_filtro_muestra_subconjunto_y_encabezado(cliente_superadmin, crear_entorno):
    sufijo = uuid4().hex[:8]
    ahora = utcnow().replace(microsecond=0)
    activo = crear_entorno(
        sufijo + "a",
        estado="activa",
        periodo_fin=ahora + timedelta(days=10),
    )
    activo_final = crear_entorno(
        sufijo + "af",
        estado="activa",
        periodo_fin=ahora + timedelta(days=10),
        cancelar_al_final=True,
    )
    vencido = crear_entorno(
        sufijo + "v",
        estado="activa",
        periodo_fin=ahora - timedelta(days=1),
    )
    cancelado = crear_entorno(
        sufijo + "c",
        estado="cancelada",
        periodo_fin=ahora - timedelta(days=1),
    )
    with SessionLocal() as db:
        dias_aviso = int(suscripciones.config_lectura(db).prueba_dias_aviso)
    prueba = crear_entorno(
        sufijo + "p",
        estado="pendiente",
        prueba={
            "inicio_en": ahora - timedelta(days=1),
            "fin_en": ahora + timedelta(days=min(2, dias_aviso)),
        },
    )

    html = cliente_superadmin.get(
        "/plataforma?suscripcion_estado=vencida&q=abc&web_ventana=diario"
    ).text
    panel = html_lib.unescape(html)
    etiqueta = re.search(
        r'<details class="card" id="suscripciones-config"[^>]*>', panel
    )
    assert etiqueta is not None and " open" in etiqueta.group(0)
    bloque = _bloque_suscripciones(panel)
    assert "Filtro: Suscripciones vencidas" in bloque
    assert "1 suscripción coincide." in bloque
    assert "Quitar filtro" in bloque
    assert vencido["nombre"] in bloque
    assert activo["nombre"] not in bloque
    assert activo_final["nombre"] not in bloque
    assert cancelado["nombre"] not in bloque
    assert prueba["nombre"] not in bloque
    quitar = re.search(r'<a class="small" href="([^"]+)">Quitar filtro</a>', bloque)
    assert quitar is not None
    parametros_quitar = parse_qs(urlsplit(quitar.group(1)).query)
    assert "suscripcion_estado" not in parametros_quitar
    assert parametros_quitar["q"] == ["abc"]
    assert parametros_quitar["web_ventana"] == ["diario"]
    assert urlsplit(quitar.group(1)).fragment == "suscripciones-config"

    activas = cliente_superadmin.get(
        "/plataforma?suscripcion_estado=activas"
    ).text
    bloque_activas = _bloque_suscripciones(html_lib.unescape(activas))
    assert "Filtro: Suscripciones activas" in bloque_activas
    assert (
        "Incluye suscripciones canceladas que conservan el periodo pagado hasta su vencimiento."
        in bloque_activas
    )
    assert activo["nombre"] in bloque_activas
    assert activo_final["nombre"] in bloque_activas
    assert vencido["nombre"] not in bloque_activas

    por_vencer = cliente_superadmin.get(
        "/plataforma?suscripcion_estado=prueba_por_vencer"
    ).text
    bloque_por_vencer = _bloque_suscripciones(html_lib.unescape(por_vencer))
    assert f"Pruebas que vencen en los próximos {dias_aviso} días" in bloque_por_vencer
    assert "Fin de prueba" in bloque_por_vencer
    assert prueba["nombre"] in bloque_por_vencer
    assert vencido["nombre"] not in bloque_por_vencer

    invalido = cliente_superadmin.get(
        "/plataforma?suscripcion_estado=inventado"
    ).text
    panel_invalido = html_lib.unescape(invalido)
    assert 'id="suscripciones-filtro"' not in panel_invalido
    assert "El filtro de estado no es válido; se muestran todas las suscripciones." in panel_invalido
    assert "Quitar filtro" in panel_invalido
    etiqueta_invalida = re.search(
        r'<details class="card" id="suscripciones-config"[^>]*>', panel_invalido
    )
    assert etiqueta_invalida is not None and " open" in etiqueta_invalida.group(0)

    espacios = html_lib.unescape(
        cliente_superadmin.get("/plataforma?suscripcion_estado=%20").text
    )
    assert "El filtro de estado no es válido" not in espacios


def test_filtro_valido_sin_coincidencias(cliente_superadmin, monkeypatch):
    monkeypatch.setattr(
        suscripciones,
        "filtrar_suscripciones_plataforma",
        lambda *args, **kwargs: ([], 0, False),
    )
    panel = html_lib.unescape(
        cliente_superadmin.get("/plataforma?suscripcion_estado=vencida").text
    )
    bloque = _bloque_suscripciones(panel)
    assert "Filtro: Suscripciones vencidas" in bloque
    assert "No hay suscripciones que coincidan con este filtro." in bloque
    assert "0 suscripciones coinciden." not in bloque


def test_filtro_trunca_con_total_real(cliente_superadmin, crear_lote_vencidas):
    with SessionLocal() as db:
        base = suscripciones.filtrar_suscripciones_plataforma(db, "vencida")[1]
    sufijo = uuid4().hex[:8]
    ahora = utcnow().replace(microsecond=0)
    crear_lote_vencidas(sufijo, 102, ahora - timedelta(days=1))
    total = base + 102
    html = cliente_superadmin.get(
        "/plataforma?suscripcion_estado=vencida"
    ).text
    bloque = _bloque_suscripciones(html_lib.unescape(html))
    assert f"{total} suscripciones coinciden." in bloque
    assert f"Se muestran 100 de {total} suscripciones con este filtro." in bloque
    assert bloque.count("chip-suscripcion-vencida") == 100


def test_filtro_requiere_superadmin(client):
    login(client, "admin1")
    respuesta = client.get(
        "/plataforma?suscripcion_estado=vencida", follow_redirects=False
    )
    assert respuesta.status_code == 403
