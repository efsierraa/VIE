import base64
import re
import uuid as uuid_mod
from html import unescape
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest

from conftest import login

from app.database import SessionLocal
from app.models import Package, PoolAccess, User, Visit
from app.utils import utcnow

FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="


def test_paginas_por_seccion_y_rol(client):
    # guarda: dos páginas, cada una con su contenido y su barra de navegación
    login(client, "guarda1")
    ingresos = client.get("/guarda")
    assert ingresos.status_code == 200
    assert "Entrada manual" in ingresos.text
    assert "Registrar paquete" not in ingresos.text  # los paquetes viven en su página
    assert "/guarda/paquetes" in ingresos.text  # enlace en la barra inferior

    paquetes = client.get("/guarda/paquetes")
    assert paquetes.status_code == 200
    assert "Registrar paquete" in paquetes.text
    assert "Pendientes por entregar" in paquetes.text
    assert "Entrada manual" not in paquetes.text
    assert "Iniciar cámara" in paquetes.text  # la entrega lee QR con cámara propia
    assert "reader-pkg" in paquetes.text
    assert "Escanea la guía" in paquetes.text  # la guía inicia el flujo
    assert paquetes.text.index("Escanea la guía") < paquetes.text.index("Pendientes por entregar")
    assert paquetes.text.count('id="pkg-guia"') == 1  # una sola entrada para la guía
    assert "pkg-guia-buscar" not in paquetes.text  # la entrega no repite el buscador
    assert "Escanear código" in paquetes.text  # la guía se lee de la etiqueta
    assert "reader-guia" in paquetes.text
    for nodo in ("escaner-acciones", "escaner-guia-texto", "escaner-mensaje", "btn-guia-registrar-error", "btn-cam-guia", "reader-guia"):
        assert paquetes.text.count(f'id="{nodo}"') == 1  # el JS cuenta con estos nodos, una sola vez

    # admin: tres páginas
    login(client, "admin1")
    inicio = client.get("/admin")
    assert inicio.status_code == 200
    assert "paquetes sin residente" in inicio.text
    assert "Nueva cuenta" not in inicio.text

    cuentas = client.get("/admin/cuentas")
    assert cuentas.status_code == 200
    assert "Nueva cuenta" in cuentas.text
    assert "Importar usuarios desde CSV" in cuentas.text

    historial = client.get("/admin/historial")
    assert historial.status_code == 200
    assert "Exportar Excel" in historial.text

    # el residente no entra a las páginas de portería ni administración
    login(client, "residente1")
    assert client.get("/guarda/paquetes").status_code == 403
    assert client.get("/admin/cuentas").status_code == 403
    assert client.get("/admin/historial").status_code == 403


def _datos_de_prueba(client):
    login(client, "residente1")
    r = client.post(
        "/api/visits",
        json={"visitor_name": "Visita Filtrada", "subject": "asunto de visita", "visitor_role": "visitante", "hours": 4, "visitor_celular": "300 123 4567"},
    )
    assert r.status_code == 200
    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={"nombre": "Paquete Filtrado", "tower": "5", "apartment": "505", "description": "caja electronica", "celular": "311 222 3344", "photo_b64": FOTO},
    )
    assert r.status_code == 200


def test_historial_filtros_por_tipo(client):
    _datos_de_prueba(client)
    login(client, "admin1")

    # tipo ingresos: solo visitas
    page = client.get("/admin/historial?tipo=ingresos")
    assert "Visita Filtrada" in page.text
    assert "Paquete Filtrado" not in page.text

    # tipo paquetes: solo paquetes
    page = client.get("/admin/historial?tipo=paquetes")
    assert "Paquete Filtrado" in page.text
    assert "Visita Filtrada" not in page.text

    # ambos: dos tablas
    page = client.get("/admin/historial?tipo=ambos")
    assert "Visita Filtrada" in page.text
    assert "Paquete Filtrado" in page.text

    # el filtro de texto aplica a cada tipo según su campo
    page = client.get("/admin/historial?tipo=ambos&q=caja")
    assert "Paquete Filtrado" in page.text
    assert "Visita Filtrada" not in page.text
    page = client.get("/admin/historial?tipo=ambos&q=Visita")
    assert "Visita Filtrada" in page.text
    assert "Paquete Filtrado" not in page.text

    # cada estado pertenece a su dominio
    page = client.get("/admin/historial?tipo=ambos&estado=pendiente")
    assert "Visita Filtrada" in page.text
    assert "Paquete Filtrado" not in page.text
    page = client.get("/admin/historial?tipo=ambos&estado=en_porteria")
    assert "Paquete Filtrado" in page.text
    assert "Visita Filtrada" not in page.text


def _bloque_de_pestanas(page):
    bloque = page.split('<div class="tipo-links tipo-links-seleccion"', 1)[1]
    return bloque.split("</div>", 1)[0]


def _enlaces_de_pestanas(page):
    return re.findall(r'href="([^"]+)"', _bloque_de_pestanas(page))


def test_pestanas_del_historial_codifican_los_filtros(client):
    login(client, "admin1")
    page = client.get(
        "/admin/historial?tipo=ingresos,paquetes&fecha=2026-01-01&estado=pendiente&q=a%26b&torre=1%262&apto=3%264"
    ).text

    enlaces = _enlaces_de_pestanas(page)
    assert len(enlaces) == 3
    assert all("q=a%26b" in href for href in enlaces)
    assert all("tercero=1" not in href for href in enlaces)
    for href in enlaces:
        filtros = parse_qs(urlparse(unescape(href)).query)
        assert filtros["fecha"] == ["2026-01-01"]
        assert filtros["estado"] == ["pendiente"]
        assert filtros["q"] == ["a&b"]
        assert filtros["torre"] == ["1&2"]
        assert filtros["apto"] == ["3&4"]


def test_historial_seleccion_multiple_y_alias(client):
    _datos_de_prueba(client)
    login(client, "admin1")

    # por defecto: Ingresos y Paquetes, sin Piscina
    page = client.get("/admin/historial").text
    assert "Visita Filtrada" in page
    assert "Paquete Filtrado" in page
    assert 'id="historial-piscina-titulo"' not in page
    assert '<input type="hidden" name="tipo" value="ingresos,paquetes">' in page

    # alias legado ambos -> ingresos,paquetes
    page = client.get("/admin/historial?tipo=ambos").text
    assert "Visita Filtrada" in page
    assert "Paquete Filtrado" in page
    assert 'id="historial-piscina-titulo"' not in page

    # combinaciones de dos y tres secciones
    page = client.get("/admin/historial?tipo=ingresos,piscina").text
    assert "Visita Filtrada" in page
    assert "Paquete Filtrado" not in page
    assert 'id="historial-piscina-titulo"' in page
    page = client.get("/admin/historial?tipo=paquetes,piscina").text
    assert "Visita Filtrada" not in page
    assert "Paquete Filtrado" in page
    assert 'id="historial-piscina-titulo"' in page
    page = client.get("/admin/historial?tipo=ingresos,paquetes,piscina").text
    assert "Visita Filtrada" in page
    assert "Paquete Filtrado" in page
    assert 'id="historial-piscina-titulo"' in page

    # orden canónico, duplicados y valores desconocidos
    page = client.get("/admin/historial?tipo=piscina,ingresos,ingresos,inventado").text
    assert '<input type="hidden" name="tipo" value="ingresos,piscina">' in page
    assert 'id="historial-paquetes-titulo"' not in page
    assert 'id="historial-piscina-titulo"' in page
    assert 'id="historial-ingresos-titulo"' in page

    page = client.get("/admin/historial?tipo=inventado").text
    assert '<input type="hidden" name="tipo" value="ingresos,paquetes">' in page


def test_historial_pastillas_alternan_secciones(client):
    login(client, "admin1")

    # con dos secciones activas las tres pastillas son enlaces
    page = client.get("/admin/historial?tipo=ingresos,paquetes").text
    enlaces = _enlaces_de_pestanas(page)
    assert len(enlaces) == 3
    tipos = {
        parse_qs(urlparse(unescape(href)).query)["tipo"][0] for href in enlaces
    }
    assert tipos == {"ingresos", "paquetes", "ingresos,paquetes,piscina"}
    assert 'aria-current="true"' in _bloque_de_pestanas(page)

    # con una sola sección activa su pastilla es inerte y no se puede apagar
    page = client.get("/admin/historial?tipo=ingresos").text
    bloque = _bloque_de_pestanas(page)
    assert '<span class="small activa" aria-current="true">' in bloque
    assert ">Ingresos</span>" in bloque
    enlaces = _enlaces_de_pestanas(page)
    assert len(enlaces) == 2
    assert {
        parse_qs(urlparse(unescape(href)).query)["tipo"][0] for href in enlaces
    } == {"ingresos,paquetes", "ingresos,piscina"}


def test_historial_limpiar_conserva_la_seleccion(client):
    login(client, "admin1")
    page = client.get("/admin/historial?tipo=ingresos,piscina&q=algo").text
    match = re.search(
        r'<a class="button secundario" href="([^"]+)">Limpiar</a>', page
    )
    assert match
    assert parse_qs(urlparse(unescape(match.group(1))).query) == {
        "tipo": ["ingresos,piscina"]
    }
    page = client.get("/admin/historial?tipo=ingresos,paquetes&q=algo").text
    assert '<a class="button secundario" href="/admin/historial">Limpiar</a>' in page


def test_historial_aviso_de_estado_y_recuperacion(client):
    _datos_de_prueba(client)
    login(client, "admin1")

    # estado de visita con Paquetes seleccionado: la visita queda, Paquetes se oculta con aviso
    page = client.get("/admin/historial?tipo=ingresos,paquetes&estado=pendiente").text
    assert "Visita Filtrada" in page
    assert "Paquete Filtrado" not in page
    assert 'id="historial-paquetes-titulo"' not in page
    assert 'role="status" id="aviso-estado"' in page
    aviso = page.split('id="aviso-estado"', 1)[1].split("</p>", 1)[0]
    assert "solo aplica a Ingresos" in aviso
    assert "Se ocultan: Paquetes" in aviso
    href = re.search(r'href="([^"]+)"', aviso).group(1)
    filtros = parse_qs(urlparse(unescape(href)).query)
    assert filtros["tipo"] == ["ingresos,paquetes"]
    assert "estado" not in filtros

    # estado de paquete con la selección por defecto: solo Paquetes visible y fecha de registro
    page = client.get("/admin/historial?tipo=ingresos,paquetes&estado=entregado").text
    assert "Fecha de registro" in page
    assert "solo aplica a Paquetes" in page
    assert "Se ocultan: Ingresos" in page

    # estado de paquete con Ingresos seleccionado: antes dejaba la página sin tablas ni índice
    page = client.get("/admin/historial?tipo=ingresos&estado=entregado").text
    assert 'id="aviso-estado"' in page
    assert "aplica a Paquetes, que no está activo" in page
    assert "Se ocultan: Ingresos" in page
    assert "Quitar filtro de estado" in page
    assert 'id="historial-ingresos-titulo"' not in page
    assert 'class="indice-secciones"' not in page

    # Piscina no tiene estado: con estado activo se oculta con aviso
    page = client.get("/admin/historial?tipo=piscina&estado=pendiente").text
    assert 'id="historial-piscina-titulo"' not in page
    assert "aplica a Ingresos, que no está activo" in page
    assert "Se ocultan: Piscina" in page

    # estado inválido se normaliza y no agrega aviso
    page = client.get("/admin/historial?tipo=ingresos&estado=inventado").text
    assert "Visita Filtrada" in page
    assert 'id="aviso-estado"' not in page


def test_historial_alternar_seccion_conserva_estado(client):
    login(client, "admin1")
    page = client.get("/admin/historial?tipo=ingresos&estado=entregado").text
    filtros = [
        parse_qs(urlparse(unescape(href)).query)
        for href in _enlaces_de_pestanas(page)
    ]
    assert filtros
    assert all(filtros_estado["estado"] == ["entregado"] for filtros_estado in filtros)
    assert {f["tipo"][0] for f in filtros} == {
        "ingresos,paquetes",
        "ingresos,piscina",
    }


def test_historial_tercero_visible_cuando_paquetes_esta_visible(client):
    login(client, "admin1")
    page = client.get(
        "/admin/historial?tipo=paquetes&estado=en_porteria&tercero=1"
    ).text
    assert 'name="tercero" value="1" checked' in page

    # Con Paquetes oculto por un estado de otro dominio no hay filas filtradas en
    # silencio; el filtro se conserva para recuperarlo al quitar el estado.
    page = client.get(
        "/admin/historial?tipo=paquetes,piscina&estado=pendiente&tercero=1"
    ).text
    assert 'id="historial-paquetes-titulo"' not in page
    aviso = page.split('id="aviso-estado"', 1)[1].split("</p>", 1)[0]
    href = re.search(r'href="([^"]+)"', aviso).group(1)
    filtros = parse_qs(urlparse(unescape(href)).query)
    assert filtros["tipo"] == ["paquetes,piscina"]
    assert filtros["tercero"] == ["1"]
    assert "estado" not in filtros


def test_historial_selector_de_estado_segun_secciones(client):
    login(client, "admin1")

    page = client.get("/admin/historial?tipo=ingresos").text
    select = page.split('<select name="estado">', 1)[1].split("</select>", 1)[0]
    assert 'value="pendiente"' in select
    assert 'value="vencida"' in select
    assert 'value="en_porteria"' not in select

    page = client.get("/admin/historial?tipo=paquetes").text
    select = page.split('<select name="estado">', 1)[1].split("</select>", 1)[0]
    assert 'value="en_porteria"' in select
    assert 'value="pendiente"' not in select

    # un estado de otro dominio llega seleccionado desde la URL y el aviso explica
    page = client.get("/admin/historial?tipo=ingresos&estado=entregado").text
    select = page.split('<select name="estado">', 1)[1].split("</select>", 1)[0]
    assert '<option value="entregado" selected>' in select
    assert 'value="pendiente"' in select

    page = client.get("/admin/historial?tipo=ingresos,paquetes").text
    select = page.split('<select name="estado">', 1)[1].split("</select>", 1)[0]
    assert '<optgroup label="Ingresos">' in select
    assert '<optgroup label="Paquetes">' in select
    assert 'value="pendiente"' in select
    assert 'value="en_porteria"' in select

    page = client.get("/admin/historial?tipo=piscina").text
    assert '<select name="estado">' not in page


def test_historial_exportacion_refleja_secciones_visibles(client):
    login(client, "admin1")

    page = client.get("/admin/historial?tipo=ingresos,paquetes,piscina").text
    inicio = page.index('action="/admin/exportar"')
    formulario = page[inicio:page.index("</form>", inicio)]
    assert 'name="ingresos" value="1" checked' in formulario
    assert 'name="paquetes" value="1" checked' in formulario
    assert 'name="piscina" value="1" checked' in formulario

    # Paquetes seleccionado pero oculto por estado: la exportación sigue lo visible
    page = client.get("/admin/historial?tipo=ingresos,paquetes&estado=pendiente").text
    inicio = page.index('action="/admin/exportar"')
    formulario = page[inicio:page.index("</form>", inicio)]
    assert 'name="ingresos" value="1" checked' in formulario
    assert 'name="paquetes" value="1" checked' not in formulario
    assert 'name="piscina" value="1" checked' not in formulario


def test_q_con_tercero_no_inyecta_el_filtro_en_las_pestanas(client):
    login(client, "admin1")
    page = client.get("/admin/historial?tipo=ingresos&q=a%26tercero%3D1").text

    for href in _enlaces_de_pestanas(page):
        assert "q=a%26tercero%3D1" in href
        filtros = parse_qs(urlparse(unescape(href)).query)
        assert filtros["q"] == ["a&tercero=1"]
        assert "tercero" not in filtros


def test_formulario_movil_separa_filtros_y_exportacion(client):
    login(client, "admin1")
    page = client.get("/admin/historial?tipo=ambos").text

    # búsqueda con etiqueta corta y pista de qué campos consulta
    assert 'id="filtro-q-label">Buscar</span>' in page
    assert 'id="filtro-q"' in page
    assert 'aria-labelledby="filtro-q-label"' in page
    assert 'aria-describedby="filtro-q-ayuda"' in page
    assert "Visitante, destino, descripción o guía" in page
    assert "Texto (visitante/asunto" not in page
    css = open("app/static/style.css", encoding="utf-8").read()
    assert ".filtros-historial .row { align-items: flex-start; }" in css

    # la exportación tiene título y ayuda propios, y va después de Filtrar/Limpiar
    assert '<a class="button secundario" href="/admin/historial">Limpiar</a>' in page
    assert "<h2>Exportar a Excel</h2>" in page
    assert "Marca una o varias opciones y elige el rango de fechas; se descarga un archivo Excel." in page
    assert page.index("Filtrar") < page.index("<h2>Exportar a Excel</h2>")

    # conserva los controles del formulario de exportación
    inicio = page.index('action="/admin/exportar"')
    formulario = page[inicio:page.index("</form>", inicio)]
    for nombre in ("ingresos", "paquetes", "piscina", "desde", "hasta"):
        assert f'name="{nombre}"' in formulario
    assert 'name="tipo"' not in formulario  # el endpoint de exportación no lo recibe
    assert "Exportar Excel" in formulario
def _hoy_del_dashboard(client) -> str:
    page = client.get("/admin").text
    match = re.search(r"/admin/historial\?tipo=ingresos&fecha=(\d{4}-\d{2}-\d{2})", page)
    assert match, "la tarjeta de entradas de hoy no enlaza con la fecha"
    return match.group(1)


@pytest.fixture
def metricas_dashboard():
    """Datos con nombres únicos para comprobar los filtros de cada tarjeta."""
    sufijo = uuid_mod.uuid4().hex[:8]
    ahora = utcnow()
    db = SessionLocal()
    residente = db.query(User).filter(User.username == "residente1").one()
    cid = residente.conjunto_id

    def visita(nombre, estado, entrada):
        return Visit(
            conjunto_id=cid,
            uuid=str(uuid_mod.uuid4()),
            visitor_name=f"{nombre} {sufijo}",
            subject="prueba de métricas",
            visitor_role="visitante",
            resident_id=residente.id,
            tower="1",
            apartment="101",
            expires_at=ahora + timedelta(hours=4),
            entry_at=entrada,
            status=estado,
        )

    visitas = {
        "hoy": visita("Visita Hoy", "dentro", ahora),
        "ayer": visita("Visita Ayer", "finalizada", ahora - timedelta(days=1)),
        "pendiente": visita("Visita Pendiente", "pendiente", None),
    }

    def paquete(descripcion, estado, tercero=False):
        return Package(
            conjunto_id=cid,
            uuid=str(uuid_mod.uuid4()),
            resident_id=residente.id,
            description=f"{descripcion} {sufijo}",
            status=estado,
            tercero=tercero,
            nombre_tercero=f"Tercero {sufijo}" if tercero else None,
            tower="1",
            apartment="101",
            delivered_at=ahora if estado == "entregado" else None,
        )

    paquetes = {
        "porteria": paquete("Portería", "en_porteria"),
        "tercero": paquete("Sin residente", "en_porteria", tercero=True),
        "entregado": paquete("Entregado", "entregado"),
    }
    piscina = PoolAccess(
        conjunto_id=cid,
        persona_tipo="invitado",
        resident_id=residente.id,
        invitado_nombre=f"Invitado Piscina {sufijo}",
        tower="1",
        apartment="101",
        entry_at=ahora,
    )
    cuenta_activa = User(
        username=f"tmp_act_{sufijo}",
        password_hash="x",
        nombres="Temporal",
        apellidos=f"Activa {sufijo}",
        role="residente",
        conjunto_id=cid,
        active=True,
    )
    cuenta_inactiva = User(
        username=f"tmp_ina_{sufijo}",
        password_hash="x",
        nombres="Temporal",
        apellidos=f"Inactiva {sufijo}",
        role="residente",
        conjunto_id=cid,
        active=False,
    )
    db.add_all([*visitas.values(), *paquetes.values(), piscina, cuenta_activa, cuenta_inactiva])
    db.commit()
    datos = {
        "visita_hoy": visitas["hoy"].visitor_name,
        "visita_ayer": visitas["ayer"].visitor_name,
        "visita_pendiente": visitas["pendiente"].visitor_name,
        "paquete_porteria": paquetes["porteria"].description,
        "paquete_tercero": paquetes["tercero"].description,
        "paquete_entregado": paquetes["entregado"].description,
        "invitado_piscina": piscina.invitado_nombre,
        "cuenta_activa": cuenta_activa.username,
        "cuenta_inactiva": cuenta_inactiva.username,
        "uuids_visitas": [v.uuid for v in visitas.values()],
        "uuids_paquetes": [p.uuid for p in paquetes.values()],
        "piscina_id": piscina.id,
        "usuarios": [cuenta_activa.username, cuenta_inactiva.username],
    }
    db.close()
    yield datos
    db = SessionLocal()
    db.query(Visit).filter(Visit.uuid.in_(datos["uuids_visitas"])).delete(synchronize_session=False)
    db.query(Package).filter(Package.uuid.in_(datos["uuids_paquetes"])).delete(synchronize_session=False)
    db.query(PoolAccess).filter(PoolAccess.id == datos["piscina_id"]).delete()
    db.query(User).filter(User.username.in_(datos["usuarios"])).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_metricas_del_dashboard_son_enlaces(client, metricas_dashboard):
    login(client, "admin1")
    page = client.get("/admin").text
    assert page.count('<a class="stat"') == 8
    assert '<div class="stat"' not in page  # ninguna tarjeta quedó sin enlace

    hoy = _hoy_del_dashboard(client)
    destinos = [
        f"/admin/historial?tipo=ingresos&fecha={hoy}",
        "/admin/historial?tipo=ingresos&estado=dentro",
        "/admin/historial?tipo=ingresos&estado=pendiente",
        "/admin/historial?tipo=paquetes&estado=en_porteria",
        "/admin/historial?tipo=paquetes&estado=en_porteria&tercero=1",
        "/admin/historial?tipo=piscina",
        "/admin/historial?tipo=paquetes&estado=entregado",
        "/admin/cuentas?estado=activa",
    ]
    for destino in destinos:
        assert f'href="{destino}"' in page
        assert client.get(destino).status_code == 200


def test_destinos_del_dashboard_filtran(client, metricas_dashboard):
    login(client, "admin1")
    hoy = _hoy_del_dashboard(client)

    page = client.get(f"/admin/historial?tipo=ingresos&fecha={hoy}&tercero=1").text
    assert metricas_dashboard["visita_hoy"] in page
    assert metricas_dashboard["visita_ayer"] not in page
    assert "Solo paquetes de no registrados" not in page  # el filtro no aplica a ingresos
    sin_selector_idioma = re.sub(r'<form class="selector-idioma".*?</form>', "", page, flags=re.S)
    assert "tercero=1" not in sin_selector_idioma  # ni queda escondido en enlaces o exportación

    page = client.get("/admin/historial?tipo=ingresos&estado=dentro").text
    assert metricas_dashboard["visita_hoy"] in page
    assert metricas_dashboard["visita_pendiente"] not in page

    page = client.get("/admin/historial?tipo=ingresos&estado=pendiente").text
    assert metricas_dashboard["visita_pendiente"] in page
    assert metricas_dashboard["visita_hoy"] not in page

    page = client.get("/admin/historial?tipo=paquetes&estado=en_porteria").text
    assert metricas_dashboard["paquete_porteria"] in page
    assert metricas_dashboard["paquete_tercero"] in page
    assert metricas_dashboard["paquete_entregado"] not in page

    page = client.get("/admin/historial?tipo=paquetes&estado=en_porteria&tercero=1").text
    assert metricas_dashboard["paquete_tercero"] in page
    assert metricas_dashboard["paquete_porteria"] not in page
    assert "Solo paquetes de no registrados" in page

    page = client.get("/admin/historial?tipo=paquetes&estado=entregado").text
    assert metricas_dashboard["paquete_entregado"] in page
    assert metricas_dashboard["paquete_porteria"] not in page

    page = client.get("/admin/historial?tipo=piscina").text
    assert metricas_dashboard["invitado_piscina"] in page

    inactiva = metricas_dashboard["cuenta_inactiva"]
    activa = metricas_dashboard["cuenta_activa"]
    page = client.get("/admin/cuentas?estado=activa").text
    assert f"<td>{inactiva}</td>" not in page
    page = client.get(f"/admin/cuentas?estado=activa&q={activa}").text
    assert f"<td>{activa}</td>" in page
    page = client.get(f"/admin/cuentas?estado=activa&q={inactiva}").text
    assert f"<td>{inactiva}</td>" not in page


def test_paginacion_y_export_conservan_el_filtro(client, metricas_dashboard):
    import openpyxl
    from io import BytesIO

    extra_uuids = []
    with SessionLocal() as db:
        residente = db.query(User).filter(User.username == "residente1").one()
        for i in range(55):
            extra = Package(
                conjunto_id=residente.conjunto_id,
                uuid=str(uuid_mod.uuid4()),
                resident_id=residente.id,
                description=f"{metricas_dashboard['paquete_tercero']} lote {i:02d}",
                status="en_porteria",
                tercero=True,
                tower="1",
                apartment="101",
            )
            db.add(extra)
            extra_uuids.append(extra.uuid)
        db.commit()
    try:
        login(client, "admin1")
        hoy = _hoy_del_dashboard(client)
        page = client.get(
            f"/admin/historial?tipo=paquetes&estado=en_porteria&tercero=1&fecha={hoy}&pagina_p=2"
        )
        assert page.status_code == 200
        match = re.search(
            r'href="(/admin/historial\?[^"]*pagina_p=1[^"]*#historial-paquetes-titulo)"',
            page.text,
        )
        assert match, "la página 2 no ofrece enlace a la anterior con su ancla"
        filtros = parse_qs(urlparse(unescape(match.group(1))).query)
        assert filtros["tipo"] == ["paquetes"]
        assert filtros["fecha"] == [hoy]
        assert filtros["estado"] == ["en_porteria"]
        assert filtros["tercero"] == ["1"]

        # la selección múltiple también viaja en el paginador
        page = client.get(
            "/admin/historial?tipo=ingresos,paquetes&pagina_p=2"
        )
        match = re.search(
            r'href="(/admin/historial\?[^"]*pagina_p=1[^"]*#historial-paquetes-titulo)"',
            page.text,
        )
        assert match, "la página 2 con selección múltiple conserva el tipo"
        filtros = parse_qs(urlparse(unescape(match.group(1))).query)
        assert filtros["tipo"] == ["ingresos,paquetes"]

        r = client.get(f"/admin/exportar?paquetes=1&tercero=1&desde={hoy}&hasta={hoy}")
        assert r.status_code == 200
        hoja = openpyxl.load_workbook(BytesIO(r.content))["Paquetes"]
        descripciones = [fila[7].value or "" for fila in hoja.iter_rows(min_row=2)]
        assert any(metricas_dashboard["paquete_tercero"] in d for d in descripciones)
        assert not any(metricas_dashboard["paquete_porteria"] in d for d in descripciones)
    finally:
        with SessionLocal() as db:
            db.query(Package).filter(Package.uuid.in_(extra_uuids)).delete(
                synchronize_session=False
            )
            db.commit()


def test_export_por_seleccion(client):
    import openpyxl
    from io import BytesIO

    _datos_de_prueba(client)
    login(client, "admin1")

    # sin elegir nada → rechaza
    r = client.get("/admin/exportar")
    assert r.status_code == 400

    # solo ingresos: una sola hoja
    r = client.get("/admin/exportar?ingresos=1")
    assert r.status_code == 200
    wb = openpyxl.load_workbook(BytesIO(r.content))
    assert wb.sheetnames == ["Ingresos"]

    # solo paquetes: una sola hoja
    r = client.get("/admin/exportar?paquetes=1")
    assert r.status_code == 200
    wb = openpyxl.load_workbook(BytesIO(r.content))
    assert wb.sheetnames == ["Paquetes"]

    # ambos: las dos hojas
    r = client.get("/admin/exportar?ingresos=1&paquetes=1")
    assert r.status_code == 200
    wb = openpyxl.load_workbook(BytesIO(r.content))
    assert set(wb.sheetnames) == {"Ingresos", "Paquetes"}
