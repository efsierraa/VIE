"""Roles predeterminados del visitante y campo editable para «Otro»."""
import io
from pathlib import Path

import openpyxl
import pytest

from conftest import login

FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="

ROLES_CON_ETIQUETA = {
    "visitante": "Visitante",
    "familiar": "Amigo o familiar",
    "domiciliario": "Domiciliario o mensajero",
    "trabajador": "Trabajador o técnico",
    "servicio": "Servicio doméstico",
    "proveedor": "Proveedor",
    "salud": "Salud o cuidador",
    "mascotas": "Paseador de mascotas",
    "otro": "Otro",
}


def _visita_residente(client, **cambios):
    datos = {
        "visitor_nombres": "Visita",
        "visitor_apellidos": "Rol",
        "subject": "prueba de rol",
        "visitor_role": "visitante",
        "hours": 4,
        "visitor_celular": "300 123 4567",
    }
    datos.update(cambios)
    return client.post("/api/visits", json=datos)


def _visita_manual(client, **cambios):
    datos = {
        "visitor_nombres": "Manual",
        "visitor_apellidos": "Rol",
        "subject": "prueba de rol",
        "visitor_role": "visitante",
        "tower": "2",
        "apartment": "201",
        "visitor_celular": "300 123 4567",
        "id_number": "1020304050",
        "id_tipo": "CC",
        "id_foto_b64": FOTO,
    }
    datos.update(cambios)
    return client.post("/api/visits/manual", json=datos)


def test_formularios_muestran_roles_y_campo_otro(client):
    login(client, "residente1")
    page = client.get("/residente").text
    assert 'id="rol-visita"' in page
    assert 'id="rol-visita-otro"' in page
    assert 'data-rol-otro-campo="rol-visita-otro-campo"' in page
    assert 'name="visitor_role_otro"' in page
    assert 'pattern=".*\\S.*"' in page
    for etiqueta in ROLES_CON_ETIQUETA.values():
        assert etiqueta in page

    login(client, "guarda1")
    page = client.get("/guarda").text
    assert 'id="rol-manual"' in page
    assert 'id="rol-manual-otro"' in page
    assert 'id="edit-v-rol"' in page
    assert 'id="edit-v-rol-otro"' in page
    for etiqueta in ROLES_CON_ETIQUETA.values():
        assert etiqueta in page

    login(client, "admin1")
    page = client.get("/admin/historial").text
    assert 'id="edit-v-rol"' in page
    assert 'id="edit-v-rol-otro"' in page
    for etiqueta in ROLES_CON_ETIQUETA.values():
        assert etiqueta in page

    app_js = Path("app/static/app.js").read_text(encoding="utf-8")
    assert "sincronizarRolVisitante" in app_js
    assert "data-rol-otro-campo" in app_js


@pytest.mark.parametrize("rol, etiqueta", [(r, e) for r, e in ROLES_CON_ETIQUETA.items() if r != "otro"])
def test_residente_crea_visita_con_roles_predeterminados(client, rol, etiqueta):
    login(client, "residente1")
    r = _visita_residente(client, visitor_role=rol)
    assert r.status_code == 200, r.text
    v = r.json()["visit"]
    assert v["visitor_role"] == rol
    assert v["visitor_role_otro"] is None
    assert v["visitor_role_label"] == etiqueta


def test_otro_guarda_detalle_editable_y_se_muestra(client):
    login(client, "residente1")
    r = _visita_residente(
        client,
        visitor_role="otro",
        visitor_role_otro="  Entrenador   personal ",
    )
    assert r.status_code == 200, r.text
    v = r.json()["visit"]
    assert v["visitor_role"] == "otro"
    assert v["visitor_role_otro"] == "Entrenador personal"
    assert v["visitor_role_label"] == "Otro: Entrenador personal"

    page = client.get("/residente").text
    assert "Otro: Entrenador personal" in page


def test_entrada_manual_y_edicion_de_otro(client):
    login(client, "guarda1")
    r = _visita_manual(client, visitor_role="trabajador")
    assert r.status_code == 200, r.text
    assert r.json()["visit"]["visitor_role_label"] == "Trabajador o técnico"

    r = _visita_manual(
        client,
        visitor_nombres="Plomero",
        visitor_role="otro",
        visitor_role_otro="Plomero",
    )
    assert r.status_code == 200, r.text
    visit = r.json()["visit"]
    assert visit["visitor_role_otro"] == "Plomero"

    page = client.get("/guarda").text
    assert 'data-rol-otro="Plomero"' in page
    assert "Otro: Plomero" in page

    r = client.patch(
        f"/api/visits/{visit['uuid']}/editar",
        json={
            "visitor_nombres": "Plomero",
            "visitor_apellidos": "Rol",
            "subject": "prueba de rol",
            "visitor_role": "otro",
            "visitor_role_otro": "Electricista",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["visit"]["visitor_role_otro"] == "Electricista"

    r = client.patch(
        f"/api/visits/{visit['uuid']}/editar",
        json={
            "visitor_nombres": "Plomero",
            "visitor_apellidos": "Rol",
            "subject": "prueba de rol",
            "visitor_role": "servicio",
            "visitor_role_otro": "valor viejo que debe ignorarse",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 200, r.text
    v = r.json()["visit"]
    assert v["visitor_role"] == "servicio"
    assert v["visitor_role_otro"] is None
    assert v["visitor_role_label"] == "Servicio doméstico"


def test_validacion_de_rol_y_detalle_de_otro(client):
    login(client, "residente1")
    r = _visita_residente(client, visitor_role="otro", visitor_role_otro="   ")
    assert r.status_code == 400
    assert "Otro" in r.json()["detail"]

    r = _visita_residente(client, visitor_role="otro", visitor_role_otro="x" * 61)
    assert r.status_code == 400
    assert "60" in r.json()["detail"]

    r = _visita_residente(client, visitor_role="rol-inventado")
    assert r.status_code == 400

    login(client, "guarda1")
    r = _visita_manual(client, visitor_role="otro", visitor_role_otro="")
    assert r.status_code == 400
    r = _visita_manual(client, visitor_role="otro", visitor_role_otro="y" * 61)
    assert r.status_code == 400


def test_editar_visita_valida_otro(client):
    login(client, "guarda1")
    visit = _visita_manual(client).json()["visit"]
    r = client.patch(
        f"/api/visits/{visit['uuid']}/editar",
        json={
            "visitor_nombres": "Manual",
            "visitor_apellidos": "Rol",
            "subject": "prueba de rol",
            "visitor_role": "otro",
            "visitor_role_otro": " ",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
        },
    )
    assert r.status_code == 400


def test_exportacion_muestra_etiqueta_de_otro(client):
    login(client, "guarda1")
    r = _visita_manual(
        client,
        visitor_nombres="Exporta",
        visitor_apellidos="Rol",
        visitor_role="otro",
        visitor_role_otro="Entrenador personal",
    )
    assert r.status_code == 200

    login(client, "admin1")
    r = client.get("/admin/exportar?ingresos=1")
    assert r.status_code == 200
    hoja = openpyxl.load_workbook(io.BytesIO(r.content))["Ingresos"]
    fila = next(
        fila
        for fila in hoja.iter_rows(min_row=2, values_only=True)
        if fila[2] == "Exporta Rol"
    )
    assert fila[5] == "Otro: Entrenador personal"
