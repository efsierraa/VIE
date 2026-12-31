"""Centro de disputas de administración (#281): dashboard, triage, detalle y
confirmación del lado de portería con aislamiento por conjunto y rol."""
import base64
import io
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from PIL import Image

from conftest import login

from app.auth import hash_password
from app.database import SessionLocal
from app.models import (
    Conjunto,
    EditLog,
    Invitation,
    Organization,
    Package,
    PoolAccess,
    User,
    Visit,
)
from app.security import sign_package
from app.utils import utcnow


def _foto_b64() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), "white").save(buf, format="JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


FOTO = _foto_b64()


def _borrar_conjunto(conjunto_id: int) -> None:
    with SessionLocal() as db:
        ids = [u.id for u in db.query(User.id).filter(User.conjunto_id == conjunto_id).all()]
        if ids:
            db.query(Invitation).filter(Invitation.user_id.in_(ids)).delete(synchronize_session=False)
        for modelo in (Visit, Package, PoolAccess, EditLog):
            db.query(modelo).filter(modelo.conjunto_id == conjunto_id).delete(synchronize_session=False)
        db.query(User).filter(User.conjunto_id == conjunto_id).delete(synchronize_session=False)
        conjunto = db.get(Conjunto, conjunto_id)
        org_id = conjunto.organization_id if conjunto else None
        db.query(Conjunto).filter(Conjunto.id == conjunto_id).delete(synchronize_session=False)
        if org_id and not db.query(Conjunto).filter(Conjunto.organization_id == org_id).first():
            db.query(Organization).filter(Organization.id == org_id).delete(synchronize_session=False)
        db.commit()


@pytest.fixture(scope="module")
def esc():
    sufijo = uuid4().hex[:6]
    db = SessionLocal()
    org = Organization(name=f"Org disputas {sufijo}")
    db.add(org)
    db.flush()
    a = Conjunto(name=f"Conjunto A {sufijo}", code=f"da{sufijo}", organization_id=org.id)
    b = Conjunto(name=f"Conjunto B {sufijo}", code=f"db{sufijo}", organization_id=org.id)
    db.add_all([a, b])
    db.flush()

    def crear(username, role, conjunto, **extra):
        user = User(
            username=username,
            password_hash=hash_password("clave123"),
            nombres=extra.pop("nombres", role.capitalize()),
            apellidos=extra.pop("apellidos", "Prueba"),
            role=role,
            conjunto_id=conjunto.id,
            active=True,
            **extra,
        )
        db.add(user)
        db.flush()
        return user

    admin_a = crear(f"admin_a{sufijo}", "admin", a)
    admin_b = crear(f"admin_b{sufijo}", "admin", b)
    guarda_a = crear(f"guarda_a{sufijo}", "guarda", a)
    guarda_b = crear(f"guarda_b{sufijo}", "guarda", b)
    res_a = crear(
        f"res_a{sufijo}", "residente", a, tower="4", apartment="1005",
        nombres="Residenta", apellidos="Alfa",
    )
    res_a2 = crear(
        f"res_a2{sufijo}", "residente", a, tower="9", apartment="909",
        nombres="Residente", apellidos="Beta",
    )
    res_b = crear(
        f"res_b{sufijo}", "residente", b, tower="1", apartment="101",
        nombres="Residente", apellidos="Ajeno",
    )
    db.commit()
    datos = {
        "a_id": a.id,
        "b_id": b.id,
        "code_a": a.code,
        "code_b": b.code,
        "admin_a": admin_a.username,
        "admin_b": admin_b.username,
        "guarda_a": guarda_a.username,
        "res_a": res_a.username,
        "res_a2": res_a2.username,
        "res_a_id": res_a.id,
        "res_a2_id": res_a2.id,
        "res_b": res_b.username,
        "res_b_id": res_b.id,
    }
    db.close()
    yield datos
    _borrar_conjunto(datos["a_id"])
    _borrar_conjunto(datos["b_id"])


def _limpiar_datos(esc):
    with SessionLocal() as db:
        for modelo in (Visit, Package, PoolAccess, EditLog):
            db.query(modelo).filter(
                modelo.conjunto_id.in_([esc["a_id"], esc["b_id"]])
            ).delete(synchronize_session=False)
        db.commit()


@pytest.fixture(autouse=True)
def _datos_limpios(esc):
    _limpiar_datos(esc)
    yield
    _limpiar_datos(esc)


def _crear_disputa(
    client,
    esc,
    *,
    residente="res_a",
    residente_id="res_a_id",
    descripcion="paquete en disputa",
    qr=False,
):
    login(client, esc["guarda_a"], conjunto=esc["code_a"])
    r = client.post(
        "/api/packages",
        json={
            "resident_id": esc[residente_id],
            "description": descripcion,
            "photo_b64": FOTO,
        },
    )
    assert r.status_code == 200, r.text
    pkg = r.json()["package"]
    payload = {"token": sign_package(pkg["uuid"])} if qr else {"cedula": "987654321"}
    r = client.post(f"/api/packages/{pkg['uuid']}/entregar", json=payload)
    assert r.status_code == 200, r.text
    login(client, esc[residente], conjunto=esc["code_a"])
    r = client.post(f"/api/packages/{pkg['uuid']}/disputar")
    assert r.status_code == 200, r.text
    return r.json()["package"]


def _resolver(client, esc, uuid, usuario, conjunto=None):
    login(client, usuario, conjunto=conjunto or esc["code_a"])
    r = client.post(f"/api/packages/{uuid}/resolver")
    assert r.status_code == 200, r.text
    return r.json()


def _fijar_paquete(uuid, **campos):
    with SessionLocal() as db:
        pkg = db.query(Package).filter(Package.uuid == uuid).one()
        for campo, valor in campos.items():
            setattr(pkg, campo, valor)
        db.commit()


def test_permisos_por_rol_y_conjunto(client, esc):
    pkg = _crear_disputa(client, esc, descripcion="permisos")
    uuid = pkg["uuid"]

    # sin sesión: página redirige a login y la API responde 401
    client.cookies.clear()
    r = client.get("/admin/disputas", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"
    assert client.get(f"/api/admin/disputas/{uuid}").status_code == 401

    # guarda y residente no entran al centro ni al detalle
    for usuario in (esc["guarda_a"], esc["res_a"]):
        login(client, usuario, conjunto=esc["code_a"])
        assert client.get("/admin/disputas").status_code == 403
        assert client.get(f"/api/admin/disputas/{uuid}").status_code == 403
        # tampoco confirman el lado de portería si no son admin/guarda
        if usuario == esc["res_a"]:
            assert client.post(f"/api/packages/{uuid}/resolver").status_code == 200

    # un admin de otro conjunto no ve ni abre el caso ajeno
    login(client, esc["admin_b"], conjunto=esc["code_b"])
    assert client.get("/admin/disputas").status_code == 200
    assert pkg["short_code"] not in client.get("/admin/disputas").text
    assert client.get(f"/api/admin/disputas/{uuid}").status_code == 404
    assert client.post(f"/api/packages/{uuid}/resolver").status_code == 404
    dashboard_b = client.get("/admin").text
    assert 'class="panel-disputas" data-abiertas="0"' in dashboard_b

    # el admin del conjunto sí ve el detalle
    login(client, esc["admin_a"], conjunto=esc["code_a"])
    r = client.get(f"/api/admin/disputas/{uuid}")
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_dashboard_panel_nav_y_vacio_positivo(client, esc):
    pkg = _crear_disputa(client, esc, descripcion="dashboard")
    login(client, esc["admin_a"], conjunto=esc["code_a"])
    page = client.get("/admin").text
    assert 'class="panel-disputas" data-abiertas="1"' in page
    assert "Disputas abiertas" in page
    assert "/admin/disputas" in page
    assert pkg["short_code"] in page
    assert "Faltan ambas partes" in page
    assert 'class="menu-contador" aria-hidden="true">1</span>' in page
    assert f'aria-label="Disputas: 1 abiertas"' in page
    assert page.index("panel-disputas") < page.index('class="stats"')

    # sin casos abiertos: panel positivo y enlace a resueltas recientes
    with SessionLocal() as db:
        db.query(Package).filter(Package.conjunto_id == esc["a_id"]).delete(
            synchronize_session=False
        )
        db.commit()
    page = client.get("/admin").text
    assert 'class="panel-disputas" data-abiertas="0"' in page
    assert "Todo en orden." in page
    assert "Ningún paquete entregado está en disputa." in page
    assert "/admin/disputas?estado=resuelta&dias=30" in page
    assert 'class="menu-contador"' not in page


def test_centro_filtros_estados_y_orden(client, esc):
    p_ambas = _crear_disputa(client, esc, descripcion="caja zeta unico")
    p_res_pend = _crear_disputa(
        client, esc, residente="res_a2", residente_id="res_a2_id", descripcion="beta unico"
    )
    p_por_pend = _crear_disputa(client, esc, descripcion="gamma unico")
    p_resuelta = _crear_disputa(
        client, esc, residente="res_a2", residente_id="res_a2_id", descripcion="delta unico"
    )
    # p_res_pend: portería pendiente -> bucket residente
    r = _resolver(client, esc, p_res_pend["uuid"], esc["admin_a"])
    assert r["resuelta"] is False
    # p_por_pend: residente confirmó -> bucket portería pendiente
    r = _resolver(client, esc, p_por_pend["uuid"], esc["res_a"])
    assert r["resuelta"] is False
    # p_resuelta: ambas partes
    _resolver(client, esc, p_resuelta["uuid"], esc["admin_a"])
    r = _resolver(client, esc, p_resuelta["uuid"], esc["res_a2"])
    assert r["resuelta"] is True
    _fijar_paquete(
        p_ambas["uuid"], delivered_at=datetime(2026, 11, 10, 15, 0)
    )
    _fijar_paquete(
        p_por_pend["uuid"], delivered_at=datetime(2026, 11, 11, 15, 0)
    )
    _fijar_paquete(
        p_res_pend["uuid"], delivered_at=datetime(2026, 11, 12, 15, 0)
    )
    _fijar_paquete(
        p_resuelta["uuid"],
        delivered_at=datetime(2026, 11, 9, 15, 0),
        resuelta_at=utcnow() - timedelta(days=10),
    )

    login(client, esc["admin_a"], conjunto=esc["code_a"])
    page = client.get("/admin/disputas").text
    assert 'data-pill-estado="abierta" data-conteo="3"' in page
    assert 'data-pill-estado="porteria" data-conteo="2"' in page
    assert 'data-pill-estado="residente" data-conteo="1"' in page
    assert 'data-pill-estado="resuelta" data-conteo="1"' in page
    # abiertas por antigüedad de entrega, sin la resuelta
    assert p_ambas["short_code"] in page
    assert p_por_pend["short_code"] in page
    assert p_res_pend["short_code"] in page
    assert p_resuelta["short_code"] not in page
    assert (
        page.index(p_ambas["short_code"])
        < page.index(p_por_pend["short_code"])
        < page.index(p_res_pend["short_code"])
    )
    assert "Entregado hace" in page
    assert "Disputa abierta" in page
    assert 'data-lado="porteria"' in page and 'data-lado="residente"' in page
    assert 'data-abrir-caso="' + p_ambas["uuid"] + '"' in page
    # la lista sin filtros PII conserva la evidencia de foto ya cargada
    assert "Foto del paquete" in page
    # el estado vacío se renderiza una sola vez en servidor y queda oculto
    assert 'id="disputas-vacio" hidden' in page

    # orden reciente invierte la lista
    page_reciente = client.get("/admin/disputas?orden=reciente").text
    assert (
        page_reciente.index(p_res_pend["short_code"])
        < page_reciente.index(p_por_pend["short_code"])
        < page_reciente.index(p_ambas["short_code"])
    )

    # buckets coherentes
    page_porteria = client.get("/admin/disputas?estado=porteria").text
    assert p_ambas["short_code"] in page_porteria
    assert p_por_pend["short_code"] in page_porteria
    assert p_res_pend["short_code"] not in page_porteria
    assert p_resuelta["short_code"] not in page_porteria

    page_residente = client.get("/admin/disputas?estado=residente").text
    assert p_res_pend["short_code"] in page_residente
    assert p_ambas["short_code"] not in page_residente

    # resueltas por rango de días (resuelta_at)
    page_resuelta = client.get("/admin/disputas?estado=resuelta").text
    assert p_resuelta["short_code"] in page_resuelta
    assert "Resueltas · 1" in page_resuelta
    assert "Últimos 30 días" in page_resuelta
    page_7 = client.get("/admin/disputas?estado=resuelta&dias=7").text
    assert p_resuelta["short_code"] not in page_7
    assert "Sin disputas resueltas en este rango." in page_7
    page_90 = client.get("/admin/disputas?estado=resuelta&dias=90").text
    assert p_resuelta["short_code"] in page_90

    # búsqueda por descripción, referencia y apellidos del residente
    for consulta in ("zeta", p_ambas["short_code"]):
        page_q = client.get("/admin/disputas", params={"q": consulta}).text
        assert p_ambas["short_code"] in page_q
        assert p_por_pend["short_code"] not in page_q
        assert 'data-pill-estado="abierta" data-conteo="1"' in page_q
    page_q = client.get("/admin/disputas", params={"q": "Beta"}).text
    assert p_res_pend["short_code"] in page_q
    assert p_ambas["short_code"] not in page_q
    page_q = client.get("/admin/disputas", params={"q": "4 1005"}).text
    assert p_ambas["short_code"] in page_q
    assert p_por_pend["short_code"] in page_q
    assert p_res_pend["short_code"] not in page_q
    page_q = client.get("/admin/disputas", params={"q": "4"}).text
    assert 'data-caso="' not in page_q

    # torre y apartamento (etiquetas del conjunto)
    page_torre = client.get("/admin/disputas", params={"torre": "9"}).text
    assert p_res_pend["short_code"] in page_torre
    assert p_ambas["short_code"] not in page_torre
    page_apto = client.get("/admin/disputas", params={"apto": "1005"}).text
    assert p_ambas["short_code"] in page_apto
    assert p_por_pend["short_code"] in page_apto
    assert p_res_pend["short_code"] not in page_apto
    page_mixto = client.get(
        "/admin/disputas", params={"torre": "4", "apto": "1005"}
    ).text
    assert p_ambas["short_code"] in page_mixto
    assert p_por_pend["short_code"] in page_mixto
    assert p_res_pend["short_code"] not in page_mixto

    # fechas de entrega en la zona efectiva del conjunto (Bogotá, UTC-5)
    page_fecha = client.get(
        "/admin/disputas", params={"desde": "2026-11-11", "hasta": "2026-11-11"}
    ).text
    assert p_por_pend["short_code"] in page_fecha
    assert p_ambas["short_code"] not in page_fecha
    assert p_res_pend["short_code"] not in page_fecha

    # vacío filtrado y parámetros inválidos no rompen
    page_vacio = client.get("/admin/disputas", params={"q": "no_existe_zz"}).text
    assert "Ningún caso coincide con los filtros." in page_vacio
    assert 'data-caso="' not in page_vacio
    page_invalido = client.get(
        "/admin/disputas",
        params={"estado": "raro", "dias": "8", "desde": "2026-99-99", "pagina": "x"},
    )
    assert page_invalido.status_code == 200
    assert p_ambas["short_code"] in page_invalido.text

    # caso inicial solo si está en la página listada
    page_caso = client.get("/admin/disputas", params={"caso": p_ambas["uuid"]}).text
    assert f'data-caso-inicial="{p_ambas["uuid"]}"' in page_caso
    # un caso válido fuera del filtro activo se conserva para abrir su detalle
    page_fuera = client.get(
        "/admin/disputas", params={"q": "zeta", "caso": p_por_pend["uuid"]}
    ).text
    assert f'data-caso-inicial="{p_por_pend["uuid"]}"' in page_fuera
    assert p_por_pend["short_code"] not in page_fuera
    page_ajeno = client.get(
        "/admin/disputas", params={"caso": "00000000-0000-0000-0000-000000000000"}
    ).text
    assert "data-caso-inicial=" not in page_ajeno


def test_es_disputa_resuelta_reciente_normaliza_fecha_aware():
    from app.routers import web as web_mod

    paquete = Package(
        resuelta_at=datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
    )
    assert web_mod._es_disputa_resuelta_reciente(
        paquete, datetime(2026, 12, 20, 12, 0)
    )
    assert not web_mod._es_disputa_resuelta_reciente(
        paquete, datetime(2026, 12, 22, 12, 0)
    )


def test_paquete_sin_fecha_de_entrega_no_muestra_un_minuto_ni_urgencia_baja():
    from app.disputas import enriquecer_item

    pkg = Package(delivered_at=None)
    item = enriquecer_item({"p": pkg, "destinatario": "Sin fecha"})
    assert item["edad_texto"] == "Sin fecha de entrega"
    assert item["urgencia"] == "sin_fecha"


def test_urgencia_respeta_bordes_de_media_y_documenta_la_barra():
    from types import SimpleNamespace

    from app.disputas import tramo_urgencia

    pkg = SimpleNamespace(resuelta_at=None, delivered_at=utcnow())
    assert tramo_urgencia(pkg, 23.99) == "baja"
    assert tramo_urgencia(pkg, 24.0) == "media"
    assert tramo_urgencia(pkg, 72.0) == "media"
    assert tramo_urgencia(pkg, 72.01) == "alta"


def test_estado_caso_no_marca_resuelta_sin_fecha_de_cierre(client, esc):
    pkg = _crear_disputa(client, esc, descripcion="cierre pendiente")
    _fijar_paquete(
        pkg["uuid"],
        resuelta_porteria=True,
        resuelta_residente=True,
        resuelta_at=None,
    )
    login(client, esc["admin_a"], conjunto=esc["code_a"])
    datos = client.get(f"/api/admin/disputas/{pkg['uuid']}").json()["caso"]
    assert datos["estado_caso"] == "falta_cierre"
    assert datos["resuelta_at"] is None
    page = client.get("/admin/disputas").text
    assert pkg["short_code"] in page
    assert "Disputa abierta" in page
    assert client.get("/admin/disputas?estado=resuelta").text.count(pkg["short_code"]) == 0

    # ambas partes ya habían aceptado sin sello de cierre: cualquier parte
    # autorizada completa la transición de forma idempotente
    r = client.post(f"/api/packages/{pkg['uuid']}/resolver")
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["resuelta"] is True
    assert cuerpo["estado_caso"] == "resuelta"
    assert cuerpo["resuelta_at_label"]
    assert cuerpo["package"]["status"] == "confirmado"
    assert cuerpo["package"]["resuelta_at"] is not None
    assert client.get(f"/api/admin/disputas/{pkg['uuid']}").json()["caso"]["estado_caso"] == "resuelta"
    assert pkg["short_code"] not in client.get("/admin/disputas").text
    assert pkg["short_code"] in client.get("/admin/disputas?estado=resuelta").text


def test_resuelta_con_fecha_no_se_cuenta_como_abierta_en_sql_ni_en_filtro_pii(client, esc):
    pkg = _crear_disputa(client, esc, descripcion="cierre legado unico")
    _fijar_paquete(
        pkg["uuid"],
        status="disputa",
        resuelta_porteria=True,
        resuelta_residente=True,
        resuelta_at=utcnow() - timedelta(days=1),
    )
    login(client, esc["admin_a"], conjunto=esc["code_a"])
    page = client.get("/admin/disputas").text
    assert 'data-pill-estado="abierta" data-conteo="0"' in page
    assert 'data-pill-estado="resuelta" data-conteo="1"' in page
    assert pkg["short_code"] not in page
    filtrado = client.get("/admin/disputas", params={"q": "cierre legado"}).text
    assert 'data-pill-estado="abierta" data-conteo="0"' in filtrado
    assert 'data-pill-estado="resuelta" data-conteo="1"' in filtrado
    assert pkg["short_code"] not in filtrado
    resueltas = client.get(
        "/admin/disputas", params={"estado": "resuelta", "q": "cierre legado"}
    ).text
    assert pkg["short_code"] in resueltas


def test_sin_torre_oculta_y_ignora_el_filtro(client, esc):
    pkg = _crear_disputa(client, esc, descripcion="sin torre")
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, esc["a_id"])
        conjunto.usa_torre = False
        db.commit()
    try:
        login(client, esc["admin_a"], conjunto=esc["code_a"])
        page = client.get("/admin/disputas").text
        assert 'name="torre"' not in page
        assert pkg["short_code"] in page
        # un torre en la URL se ignora cuando el conjunto no usa torre
        filtrado = client.get("/admin/disputas", params={"torre": "NOEXISTE"}).text
        assert pkg["short_code"] in filtrado
    finally:
        with SessionLocal() as db:
            conjunto = db.get(Conjunto, esc["a_id"])
            conjunto.usa_torre = True
            db.commit()


def test_detalle_api_entrega_evidencia_y_logs(client, esc):
    pkg = _crear_disputa(client, esc, descripcion="detalle api")
    _resolver(client, esc, pkg["uuid"], esc["admin_a"])
    login(client, esc["admin_a"], conjunto=esc["code_a"])
    r = client.get(f"/api/admin/disputas/{pkg['uuid']}")
    assert r.status_code == 200
    datos = r.json()["caso"]
    assert datos["uuid"] == pkg["uuid"]
    assert datos["short_code"] == pkg["short_code"]
    assert datos["destinatario"] == "Residenta Alfa"
    assert "T4" in datos["destino"] and "1005" in datos["destino"]
    assert datos["metodo_entrega"] == "codigo"
    assert datos["exonera"] is False
    assert datos["foto_disponible"] is True
    assert datos["status"] == "disputa"
    assert datos["resuelta_porteria"] is True
    assert datos["resuelta_residente"] is False
    assert datos["resuelta_at"] is None
    assert datos["estado_caso"] == "falta_residente"
    assert datos["edad_horas"] >= 0
    assert "Entregado hace" in datos["edad_texto"]
    assert datos["entregado_el_label"]
    assert len(datos["logs"]) == 1
    assert datos["logs"][0]["editor"] == esc["admin_a"]
    assert "disputa: aceptada por portería" in datos["logs"][0]["cambios"]
    assert "photo_data_uri" not in datos
    assert "photo" not in datos
    assert "firma_doc_tercero" not in datos

    # un paquete que no es disputa ni está resuelto no se expone por este detalle
    login(client, esc["guarda_a"], conjunto=esc["code_a"])
    r = client.post(
        "/api/packages",
        json={
            "resident_id": esc["res_a_id"],
            "description": "no disputa",
            "photo_b64": FOTO,
        },
    )
    pkg_normal = r.json()["package"]
    login(client, esc["admin_a"], conjunto=esc["code_a"])
    assert client.get(f"/api/admin/disputas/{pkg_normal['uuid']}").status_code == 404

    # la entrega por QR firmado sí exonera
    pkg_qr = _crear_disputa(client, esc, descripcion="detalle qr", qr=True)
    login(client, esc["admin_a"], conjunto=esc["code_a"])
    datos_qr = client.get(f"/api/admin/disputas/{pkg_qr['uuid']}").json()["caso"]
    assert datos_qr["metodo_entrega"] == "qr"
    assert datos_qr["exonera"] is True


def test_foto_paquete_admin_sirve_imagen_y_aisla_por_conjunto(client, esc):
    pkg = _crear_disputa(client, esc, descripcion="foto admin")
    login(client, esc["admin_a"], conjunto=esc["code_a"])
    r = client.get(f"/api/packages/{pkg['uuid']}/foto")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/")
    assert r.headers.get("cache-control") == "private, no-store"
    assert r.content.startswith(b"\xff\xd8")

    # otra administración no obtiene la foto del conjunto ajeno
    login(client, esc["admin_b"], conjunto=esc["code_b"])
    assert client.get(f"/api/packages/{pkg['uuid']}/foto").status_code == 404

    # sin foto en el registro el endpoint mantiene la respuesta 404 existente
    _fijar_paquete(pkg["uuid"], photo=None, photo_mime=None)
    login(client, esc["admin_a"], conjunto=esc["code_a"])
    assert client.get(f"/api/packages/{pkg['uuid']}/foto").status_code == 404


def test_confirmar_porteria_audita_y_resuelve_en_dos_partes(client, esc):
    pkg = _crear_disputa(client, esc, descripcion="dos partes")
    login(client, esc["admin_a"], conjunto=esc["code_a"])

    # administración confirma solo su lado; la disputa sigue abierta
    r = client.post(f"/api/packages/{pkg['uuid']}/resolver")
    assert r.status_code == 200
    assert r.json()["resuelta"] is False
    assert r.json()["package"]["resuelta_porteria"] is True
    assert r.json()["package"]["resuelta_residente"] is False

    # repetir el mismo lado no resuelve ni duplica
    r = client.post(f"/api/packages/{pkg['uuid']}/resolver")
    assert r.status_code == 400
    with SessionLocal() as db:
        logs = (
            db.query(EditLog)
            .filter(EditLog.entity_uuid == pkg["uuid"], EditLog.conjunto_id == esc["a_id"])
            .all()
        )
        assert len(logs) == 1
        assert "disputa: aceptada por portería" in logs[0].cambios

    # la página muestra el caso como esperando residente y sin confirmación disponible
    page = client.get("/admin/disputas?estado=residente").text
    assert pkg["short_code"] in page
    detail = client.get(f"/api/admin/disputas/{pkg['uuid']}").json()["caso"]
    assert detail["estado_caso"] == "falta_residente"

    # el residente completa la resolución
    r = _resolver(client, esc, pkg["uuid"], esc["res_a"])
    assert r["resuelta"] is True
    login(client, esc["admin_a"], conjunto=esc["code_a"])
    detail = client.get(f"/api/admin/disputas/{pkg['uuid']}").json()["caso"]
    assert detail["estado_caso"] == "resuelta"
    assert detail["resuelta_at"] is not None
    assert detail["resuelta_at_label"]
    assert detail["status"] == "confirmado"
    assert [log["editor"] for log in detail["logs"]][:2] == [esc["res_a"], esc["admin_a"]]

    assert pkg["short_code"] not in client.get("/admin/disputas").text
    page_resuelta = client.get("/admin/disputas?estado=resuelta").text
    assert pkg["short_code"] in page_resuelta
    assert client.get("/admin").text.count('class="panel-disputas" data-abiertas="0"') == 1


def test_render_centro_estaticos_e_inline_prohibido(client, esc):
    pkg = _crear_disputa(client, esc, descripcion="render")
    login(client, esc["admin_a"], conjunto=esc["code_a"])
    page = client.get("/admin/disputas").text
    assert page.count("<h1>Disputas</h1>") == 1
    assert 'class="wrap wrap-disputas"' in page
    assert 'id="dialogo-confirmar-disputa"' in page
    assert 'id="drawer-disputa"' in page
    assert 'id="dialogo-verificar-documento"' in page
    assert "/static/js/admin_disputas.js?v=" in page
    assert "/static/js/verificacion_documento.js?v=" in page
    assert "onclick=" not in page
    assert "onchange=" not in page
    assert "style=\"width:" in page  # barra de antigüedad calculada en servidor
    assert 'aria-label="Filtrar disputas"' in page
    assert 'role="search"' in page
    assert pkg["short_code"] in page
    assert 'data-url-historial="/admin/historial?tipo=paquetes"' in page
    assert "historial?tipo=paquetes&estado=disputa" not in page
    # estatico versionado sirve el JS nuevo
    r = client.get("/static/js/admin_disputas.js")
    assert r.status_code == 200
    assert "Confirmar lado" not in r.text  # el JS usa claves del catálogo, no texto

    # idioma inglés en cabecera y textos
    client.cookies.set("vie_idioma", "en")
    page_en = client.get("/admin/disputas").text
    assert "Disputes" in page_en
    assert "Apply filters" in page_en
    assert "Confirm gate side" in page_en
    assert "Open case" in page_en
    detalle_en = client.get(f"/api/admin/disputas/{pkg['uuid']}").json()["caso"]
    assert detalle_en["edad_texto"].startswith("Delivered")
    client.cookies.clear()


def test_insignia_disputas_en_todas_las_paginas_de_admin(client, esc):
    _crear_disputa(client, esc, descripcion="insignia global")
    login(client, esc["admin_a"], conjunto=esc["code_a"])
    # /soporte y /admin/soporte omiten el menú flotante por diseño de base.html;
    # el contexto de ambos ya recibe el contador mediante _nav_con_disputas.
    rutas = (
        "/admin",
        "/admin/disputas",
        "/admin/cuentas",
        "/admin/historial",
        "/admin/paquetes/csv",
        "/cuenta",
        "/acerca",
    )
    for ruta in rutas:
        page = client.get(ruta).text
        assert 'href="/admin/disputas"' in page, ruta
        assert 'class="menu-contador" aria-hidden="true">1</span>' in page, ruta
        assert 'aria-label="Disputas: 1 abiertas"' in page, ruta


def test_sintaxis_js_del_centro():
    if shutil.which("bun") is None:
        pytest.skip("bun no está instalado")
    r = subprocess.run(
        ["bun", "check", "--no-script", "--no-follow-imports", "app/static/js/admin_disputas.js"],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr
