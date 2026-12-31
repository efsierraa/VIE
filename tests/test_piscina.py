"""Guarda de piscina: ingresos de adultos, niños con acompañante (nunca solos)
e invitados con padrino; salida en grupo; admin supervisa con filtros y Excel."""
import threading
import uuid as uuid_mod
from datetime import timedelta

import pytest
from fastapi import HTTPException

from conftest import crear_cuenta_activa, login

from app.database import SessionLocal
from app.main import _ensure_schema
from app.models import Conjunto, Organization, PoolAccess, User
from app.routers import api as api_routers
from app.utils import utcnow


def _piscina(client):
    crear_cuenta_activa("piscina1", nombres="Guarda", apellidos="Piscina", role="piscina")
    login(client, "piscina1")
    db = SessionLocal()
    rid = db.query(User).filter(User.username == "residente1").first().id
    db.close()
    return rid


def test_ingreso_adulto(client):
    rid = _piscina(client)
    r = client.post("/api/piscina/ingreso", json={"resident_id": rid})
    assert r.status_code == 200
    assert "entró a la piscina" in r.json()["message"]

    # entrada duplicada bloqueada
    r = client.post("/api/piscina/ingreso", json={"resident_id": rid})
    assert r.status_code == 400
    assert "ya está en la piscina" in r.json()["detail"]


def test_ingreso_nino_crea_adulto_vinculados(client):
    rid = _piscina(client)
    r = client.post(
        "/api/piscina/ingreso-nino",
        json={"acompanante_id": rid, "ninos": [{"nombres": "Juanito", "apellidos": "Pérez", "edad": 7}]},
    )
    assert r.status_code == 200
    assert "Juanito" in r.json()["message"]

    db = SessionLocal()
    ninos = db.query(PoolAccess).filter(PoolAccess.menor_nombre == "Juanito Pérez").all()
    assert ninos and ninos[0].acompanante_acceso_id
    adulto = db.query(PoolAccess).filter(PoolAccess.id == ninos[0].acompanante_acceso_id).first()
    assert adulto.persona_tipo == "adulto" and adulto.exit_at is None
    db.close()


def test_nino_incompleto_y_acompanante_invalido_rechazados(client):
    rid = _piscina(client)
    r = client.post(
        "/api/piscina/ingreso-nino",
        json={"acompanante_id": rid, "ninos": [{"nombres": "", "apellidos": ""}]},
    )
    assert r.status_code == 400
    r = client.post(
        "/api/piscina/ingreso-nino",
        json={"acompanante_id": rid, "ninos": [{"nombres": "Juanito", "apellidos": "  "}]},
    )
    assert r.status_code == 400
    assert "apellidos" in r.json()["detail"]

    login(client, "piscina1")
    db = SessionLocal()
    gid = db.query(User).filter(User.username == "guarda1").first().id
    db.close()
    r = client.post(
        "/api/piscina/ingreso-nino",
        json={"acompanante_id": gid, "ninos": [{"nombres": "Sin", "apellidos": "Acomp"}]},
    )
    assert r.status_code == 404  # el acompañante debe ser un residente


def test_ingreso_invitado_con_padrino_y_ninos(client):
    rid = _piscina(client)
    r = client.post(
        "/api/piscina/ingreso-invitado",
        json={
            "nombres": "Visita",
            "apellidos": "Pool",
            "padrino_id": rid,
            "ninos": [{"nombres": "Nina", "apellidos": "Pool", "edad": 5}],
        },
    )
    assert r.status_code == 200

    db = SessionLocal()
    nina = db.query(PoolAccess).filter(PoolAccess.menor_nombre == "Nina Pool").first()
    assert nina is not None and nina.acompanante_acceso_id
    inv = db.query(PoolAccess).filter(PoolAccess.id == nina.acompanante_acceso_id).first()
    assert inv.persona_tipo == "invitado" and inv.invitado_nombre == "Visita Pool" and inv.resident_id == rid
    db.close()


def _ids_juanito(client) -> tuple[int, int]:
    """Fila del niño Juanito y de su acompañante (de tests previos de la sesión)."""
    db = SessionLocal()
    nino = db.query(PoolAccess).filter(PoolAccess.menor_nombre == "Juanito Pérez").first()
    ids = (nino.id, nino.acompanante_acceso_id)
    db.close()
    return ids


def test_nino_no_sale_solo(client):
    _piscina(client)
    nino_id, _ = _ids_juanito(client)
    r = client.post(f"/api/piscina/salida/{nino_id}")
    assert r.status_code == 400
    assert "acompañante" in r.json()["detail"]


def test_salida_adulto_cierra_grupo(client):
    _piscina(client)
    nino_id, adulto_id = _ids_juanito(client)
    r = client.post(f"/api/piscina/salida/{adulto_id}")
    assert r.status_code == 200
    assert "Juanito" in r.json()["message"]
    assert len(r.json()["salidos"]) >= 2

    db = SessionLocal()
    for fid in (nino_id, adulto_id):
        assert db.query(PoolAccess).filter(PoolAccess.id == fid).first().exit_at is not None
    db.close()


def test_invitado_sale_con_sus_ninos_y_padrino_libre(client):
    rid = _piscina(client)
    db = SessionLocal()
    nina = db.query(PoolAccess).filter(PoolAccess.menor_nombre == "Nina Pool").first()
    inv_id, nina_id = nina.acompanante_acceso_id, nina.id
    padrino = db.query(PoolAccess).filter(
        PoolAccess.resident_id == rid, PoolAccess.persona_tipo == "adulto", PoolAccess.exit_at.is_(None)
    ).first()
    db.close()

    # el padrino sale libre aunque sus invitados sigan dentro
    if padrino:
        r = client.post(f"/api/piscina/salida/{padrino.id}")
        assert r.status_code == 200

    # el invitado sale en grupo con su niña
    r = client.post(f"/api/piscina/salida/{inv_id}")
    assert r.status_code == 200
    assert "Nina Pool" in r.json()["message"]
    db = SessionLocal()
    assert db.query(PoolAccess).filter(PoolAccess.id == nina_id).first().exit_at is not None
    db.close()


def _rid2(client):
    _piscina(client)
    db = SessionLocal()
    rid = db.query(User).filter(User.username == "residente2").first().id
    db.close()
    return rid


def test_ingreso_tres_ninos_una_sola_fila_adulto(client):
    """Un adulto entra con varios niños de una vez: una fila de adulto, N filas ligadas."""
    rid = _rid2(client)
    completos = ["Ana María Ruiz", "Luis Eduardo Ruiz", "Camila Ruiz"]
    partes = [("Ana María", "Ruiz"), ("Luis Eduardo", "Ruiz"), ("Camila", "Ruiz")]
    r = client.post(
        "/api/piscina/ingreso-nino",
        json={
            "acompanante_id": rid,
            "ninos": [{"nombres": nom, "apellidos": ape, "edad": i + 5} for i, (nom, ape) in enumerate(partes)],
        },
    )
    assert r.status_code == 200
    for n in completos:
        assert n in r.json()["message"]

    db = SessionLocal()
    filas = [db.query(PoolAccess).filter(PoolAccess.menor_nombre == n).first() for n in completos]
    assert all(f is not None and f.exit_at is None for f in filas)
    adultos = {f.acompanante_acceso_id for f in filas}
    assert len(adultos) == 1
    adulto = db.query(PoolAccess).filter(PoolAccess.id == adultos.pop()).first()
    assert adulto.persona_tipo == "adulto" and adulto.resident_id == rid and adulto.exit_at is None
    ids_ninos, adulto_id = [f.id for f in filas], adulto.id
    db.close()

    r = client.post(f"/api/piscina/salida/{adulto_id}")
    assert r.status_code == 200
    assert len(r.json()["salidos"]) == 4
    db = SessionLocal()
    for fid in ids_ninos + [adulto_id]:
        assert db.query(PoolAccess).filter(PoolAccess.id == fid).first().exit_at is not None
    db.close()


def test_invitado_con_varios_ninos_sale_en_grupo(client):
    rid = _rid2(client)
    completos = ["Pedrito Soto", "María Fe Soto"]
    r = client.post(
        "/api/piscina/ingreso-invitado",
        json={
            "nombres": "Invitada",
            "apellidos": "Varios",
            "padrino_id": rid,
            "ninos": [
                {"nombres": "Pedrito", "apellidos": "Soto", "edad": 4},
                {"nombres": "María Fe", "apellidos": "Soto", "edad": 9},
            ],
        },
    )
    assert r.status_code == 200

    db = SessionLocal()
    ninos = [db.query(PoolAccess).filter(PoolAccess.menor_nombre == n).first() for n in completos]
    assert all(n is not None for n in ninos)
    filas_inv = {n.acompanante_acceso_id for n in ninos}
    assert len(filas_inv) == 1
    inv = db.query(PoolAccess).filter(PoolAccess.id == filas_inv.pop()).first()
    assert inv.persona_tipo == "invitado" and inv.invitado_nombre == "Invitada Varios"
    inv_id, ids_ninos = inv.id, [n.id for n in ninos]
    db.close()

    r = client.post(f"/api/piscina/salida/{inv_id}")
    assert r.status_code == 200
    assert len(r.json()["salidos"]) == 3
    db = SessionLocal()
    for fid in ids_ninos:
        assert db.query(PoolAccess).filter(PoolAccess.id == fid).first().exit_at is not None
    db.close()


def test_invitado_sin_ninos(client):
    rid = _rid2(client)
    r = client.post(
        "/api/piscina/ingreso-invitado",
        json={"nombres": "Invitado", "apellidos": "Solo", "padrino_id": rid, "ninos": []},
    )
    assert r.status_code == 200


def test_nombres_incompletos_rechazados_en_ambos_ingresos(client):
    """Niños e invitados se registran con nombres y apellidos separados, ambos obligatorios."""
    rid = _rid2(client)
    r = client.post(
        "/api/piscina/ingreso-nino",
        json={"acompanante_id": rid, "ninos": [{"nombres": "Juanito", "apellidos": "", "edad": 7}]},
    )
    assert r.status_code == 400
    assert "apellidos" in r.json()["detail"]

    r = client.post(
        "/api/piscina/ingreso-invitado",
        json={"nombres": "Invitado", "apellidos": "  ", "padrino_id": rid, "ninos": [{"nombres": "Pedrito", "apellidos": "", "edad": 4}]},
    )
    assert r.status_code == 400
    assert "apellidos" in r.json()["detail"]

    r = client.post(
        "/api/piscina/ingreso-invitado",
        json={"nombres": "Invitado", "apellidos": "", "padrino_id": rid, "ninos": []},
    )
    assert r.status_code == 400


def test_maximo_ninos_rechazado(client):
    rid = _rid2(client)
    ninos = [{"nombres": "Niño", "apellidos": f"Prueba {i}", "edad": 5} for i in range(11)]
    r = client.post("/api/piscina/ingreso-nino", json={"acompanante_id": rid, "ninos": ninos})
    assert r.status_code == 400
    assert "Máximo" in r.json()["detail"]


def _cerrar_abiertos_de(rid: int):
    """Aísla pruebas: cierra las filas abiertas del residente (estado de tests previos)."""
    db = SessionLocal()
    for f in db.query(PoolAccess).filter(PoolAccess.resident_id == rid, PoolAccess.exit_at.is_(None)).all():
        f.exit_at = utcnow()
    db.commit()
    db.close()


def test_padrino_entra_aun_con_invitado_dentro(client):
    """El invitado dentro no cuenta como el padrino dentro: este puede entrar."""
    rid = _rid2(client)
    _cerrar_abiertos_de(rid)
    r = client.post(
        "/api/piscina/ingreso-invitado",
        json={"nombres": "Invitado", "apellidos": "Anticipado", "padrino_id": rid, "ninos": []},
    )
    assert r.status_code == 200
    r = client.post("/api/piscina/ingreso", json={"resident_id": rid})
    assert r.status_code == 200
    assert "entró a la piscina" in r.json()["message"]


def test_ninos_del_residente_no_quedan_ligados_a_su_invitado(client):
    """Registrar niños del padrino con su invitado dentro no traslada los niños a la
    fila del invitado (era el bug del 'Salir con 4' con solo 2 niños)."""
    rid = _rid2(client)
    _cerrar_abiertos_de(rid)
    r = client.post(
        "/api/piscina/ingreso-invitado",
        json={
            "nombres": "Invitado",
            "apellidos": "Cofundido",
            "padrino_id": rid,
            "ninos": [{"nombres": "Nina", "apellidos": "Propia", "edad": 5}],
        },
    )
    assert r.status_code == 200

    r = client.post(
        "/api/piscina/ingreso-nino",
        json={"acompanante_id": rid, "ninos": [{"nombres": "Hijo", "apellidos": "Del Padrino", "edad": 7}]},
    )
    assert r.status_code == 200

    db = SessionLocal()
    inv = db.query(PoolAccess).filter(
        PoolAccess.persona_tipo == "invitado", PoolAccess.invitado_nombre == "Invitado Cofundido"
    ).first()
    hijo = db.query(PoolAccess).filter(PoolAccess.menor_nombre == "Hijo Del Padrino").first()
    adulto = db.query(PoolAccess).filter(PoolAccess.id == hijo.acompanante_acceso_id).first()
    assert hijo.acompanante_acceso_id != inv.id
    assert adulto.persona_tipo == "adulto" and adulto.resident_id == rid
    nina = db.query(PoolAccess).filter(PoolAccess.menor_nombre == "Nina Propia").first()
    assert nina.acompanante_acceso_id == inv.id  # la niña del invitado sigue con él
    db.close()


def test_invitado_duplicado_rechazado(client):
    """El mismo invitado no entra dos veces: el reintento se rechaza con aviso claro."""
    rid = _rid2(client)
    _cerrar_abiertos_de(rid)
    datos = {"nombres": "Doble", "apellidos": "Invitado", "padrino_id": rid, "ninos": []}
    assert client.post("/api/piscina/ingreso-invitado", json=datos).status_code == 200
    r = client.post("/api/piscina/ingreso-invitado", json=datos)
    assert r.status_code == 400
    assert "ya está en la piscina" in r.json()["detail"]


def test_nino_repetido_rechazado_y_mixto_avisa(client):
    """Reintentar un niño ya dentro no lo duplica: todo-repetido rechaza, mixto entra
    solo el nuevo y avisa cuáles ya estaban."""
    rid = _rid2(client)
    _cerrar_abiertos_de(rid)
    nino = {"nombres": "Doble", "apellidos": "Nino", "edad": 6}
    r = client.post("/api/piscina/ingreso-nino", json={"acompanante_id": rid, "ninos": [nino]})
    assert r.status_code == 200

    r = client.post("/api/piscina/ingreso-nino", json={"acompanante_id": rid, "ninos": [dict(nino)]})
    assert r.status_code == 400
    assert "están en la piscina" in r.json()["detail"]

    db = SessionLocal()
    cuantos = db.query(PoolAccess).filter(PoolAccess.menor_nombre == "Doble Nino", PoolAccess.exit_at.is_(None)).count()
    db.close()
    assert cuantos == 1

    r = client.post(
        "/api/piscina/ingreso-nino",
        json={"acompanante_id": rid, "ninos": [dict(nino), {"nombres": "Nueva", "apellidos": "Nina", "edad": 4}]},
    )
    assert r.status_code == 200
    assert "ya estaban dentro: Doble Nino" in r.json()["message"]
    assert "Nueva Nina" in r.json()["message"]


def test_migracion_limpia_duplicados_y_bloquea_nuevos(client):
    """La migración elimina niños abiertos duplicados (conserva el más viejo) y el
    índice único bloquea todo reintento que llegue hasta la BD, aunque dos
    peticiones competan por insertar."""
    db = SessionLocal()
    # Otro test pudo ejecutar ya la migración y dejar el índice creado; el
    # duplicado histórico solo puede existir antes del índice.
    db.connection().exec_driver_sql("DROP INDEX IF EXISTS uq_pool_nino_abierto")
    residente = db.query(User).filter(User.username == "residente2").first()
    rid = residente.id
    cid = residente.conjunto_id
    adulto = PoolAccess(conjunto_id=cid, persona_tipo="adulto", resident_id=rid, tower="2", apartment="202")
    db.add(adulto)
    db.flush()
    original = PoolAccess(conjunto_id=cid, persona_tipo="nino", resident_id=rid, acompanante_acceso_id=adulto.id, menor_nombre="Duplicado Test", tower="2", apartment="202")
    gemelo = PoolAccess(conjunto_id=cid, persona_tipo="nino", resident_id=rid, acompanante_acceso_id=adulto.id, menor_nombre="Duplicado Test", tower="2", apartment="202")
    db.add_all([original, gemelo])
    db.commit()
    id_viejo, id_nuevo = original.id, gemelo.id
    db.close()

    _ensure_schema()

    db = SessionLocal()
    quedan = db.query(PoolAccess).filter(PoolAccess.menor_nombre == "Duplicado Test").all()
    assert [f.id for f in quedan] == [id_viejo]
    with pytest.raises(Exception):
        db.add(PoolAccess(conjunto_id=cid, persona_tipo="nino", resident_id=rid, acompanante_acceso_id=adulto.id, menor_nombre="Duplicado Test", tower="2", apartment="202"))
        db.commit()
    db.rollback()
    db.close()


def test_busqueda_pool_por_destino_y_nombres(client):
    """El buscador de 'En la piscina ahora' encuentra por T·apto y por nombres
    (niño, invitado o acompañante); número sin su par no arroja resultados."""
    rid = _rid2(client)
    _cerrar_abiertos_de(rid)
    db = SessionLocal()
    u = db.query(User).filter(User.id == rid).first()
    destino = f"T{u.tower} {u.apartment}"  # administración puede haber movido al residente en otros tests
    db.close()
    client.post("/api/piscina/ingreso", json={"resident_id": rid})
    r = client.post(
        "/api/piscina/ingreso-nino",
        json={"acompanante_id": rid, "ninos": [{"nombres": "Busca", "apellidos": "Mucho", "edad": 5}]},
    )
    assert r.status_code == 200

    login(client, "piscina1")
    page = client.get("/piscina", params={"q": destino}).text
    assert "Busca Mucho" in page
    assert "Piscina vacía" not in page

    page = client.get("/piscina", params={"q": "Busca"}).text  # nombre del niño
    assert "Busca Mucho" in page

    page = client.get("/piscina", params={"q": "Residente Dos"}).text  # acompañante residente
    assert "Busca Mucho" in page

    page = client.get("/piscina", params={"q": "202"}).text  # apto como término clave
    assert "Busca Mucho" in page
    assert "Piscina vacía" not in page

    page = client.get("/piscina").text
    assert "Busca Mucho" in page


def test_busqueda_por_nombre_exige_todos_los_tokens_en_torre(client):
    """Con torre configurada, un nombre con dos palabras no debe mezclar
    palabras de personas distintas ni devolver grupos que solo coincidan en una."""
    _piscina(client)
    crear_cuenta_activa(
        "buscador_alfa", role="residente", nombres="Alfa", apellidos="Uno",
        tower="4", apartment="101",
    )
    crear_cuenta_activa(
        "buscador_beta", role="residente", nombres="Beta", apellidos="Dos",
        tower="4", apartment="102",
    )
    db = SessionLocal()
    try:
        ids = [
            db.query(User).filter(User.username == u).first().id
            for u in ("buscador_alfa", "buscador_beta")
        ]
    finally:
        db.close()
    for rid in ids:
        r = client.post("/api/piscina/ingreso", json={"resident_id": rid})
        assert r.status_code == 200

    login(client, "piscina1")
    page = client.get("/piscina", params={"q": "Alfa Dos"}).text
    assert "Sin coincidencias" in page
    assert "piscina-grupo-nombre\">Alfa Uno" not in page
    assert "piscina-grupo-nombre\">Beta Dos" not in page

    page = client.get("/piscina", params={"q": "Alfa Uno"}).text
    assert "piscina-grupo-nombre\">Alfa Uno" in page
    assert "piscina-grupo-nombre\">Beta Dos" not in page

    page = client.get("/piscina", params={"q": "T4 102"}).text
    assert "piscina-grupo-nombre\">Beta Dos" in page
    assert "piscina-grupo-nombre\">Alfa Uno" not in page


def test_busqueda_pool_con_etiqueta_configurada_y_terminos_clave(client):
    entorno = _entorno_piscina_aislado()
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, entorno["cid"])
        conjunto.etiqueta_torre = "Bloque"
        conjunto.etiqueta_apartamento = "Departamento"
        db.commit()
    login(client, entorno["piscina"], conjunto=entorno["code"])
    r = client.post("/api/piscina/ingreso", json={"resident_id": entorno["rid"]})
    assert r.status_code == 200, r.text
    for consulta in (
        "Bloque 4",
        "Bloque 4 1005",
        "4 1005",
        "1005",
        "T4 1005",
        "4-1005",
        "T4.1005",
        "Mariana",
    ):
        page = client.get("/piscina", params={"q": consulta}).text
        assert "Mariana Gómez" in page, consulta
    page = client.get("/piscina", params={"q": "Bloque"}).text
    assert "Sin coincidencias" in page
    page = client.get("/piscina", params={"q": "1"}).text
    assert "Sin coincidencias" in page


def test_busqueda_residentes_disponible_para_piscina(client):
    """El guarda de piscina busca residentes (acompañante/padrino) sin 403."""
    _piscina(client)
    r = client.get("/api/residentes?q=Residenta")
    assert r.status_code == 200
    datos = r.json()["residentes"]
    assert datos and datos[0]["username"] == "residente1"


def test_roles_piscina_aislados(client):
    _piscina(client)
    page = client.get("/piscina")
    assert page.status_code == 200
    assert "En la piscina ahora" in page.text

    r = client.get("/guarda")
    assert r.status_code == 403  # la piscina no actúa en portería
    login(client, "guarda1")
    r = client.get("/piscina")
    assert r.status_code == 403


def test_historial_piscina_con_filtros(client):
    _piscina(client)
    login(client, "admin1")
    page = client.get("/admin/historial?tipo=piscina").text
    assert "Piscina" in page
    assert "Juanito" in page
    assert ">Niño<" in page  # la etiqueta del tipo lleva la ñ, no el valor crudo "nino"

    page = client.get("/admin/historial?tipo=piscina&torre=1").text
    assert "Juanito" in page  # el destino se hereda del residente

    page = client.get("/admin/historial?tipo=piscina&q=Nina").text
    assert "Nina Pool" in page
    assert "Juanito" not in page.split("Piscina</h2>")[1].split("</section>")[0]


def test_export_piscina(client):
    import openpyxl
    from io import BytesIO

    _piscina(client)
    login(client, "admin1")
    r = client.get("/admin/exportar?piscina=1")
    assert r.status_code == 200
    wb = openpyxl.load_workbook(BytesIO(r.content))
    assert "Piscina" in wb.sheetnames
    hoja = wb["Piscina"]
    encabezados = [c.value for c in hoja[1]]
    assert "Persona" in encabezados and "Vínculo" in encabezados


def test_paginacion_activos_piscina(client):
    db = SessionLocal()
    residente = db.query(User).filter(User.username == "residente1").first()
    rid = residente.id
    for i in range(1, 32):
        db.add(
            PoolAccess(
                conjunto_id=residente.conjunto_id,
                persona_tipo="adulto",
                resident_id=rid,
                tower="1",
                apartment="101",
                entry_at=utcnow() - timedelta(minutes=i),
            )
        )
    db.commit()
    db.close()

    login(client, "piscina1")
    page1 = client.get("/piscina")
    assert "Siguiente →" in page1.text

    page2 = client.get("/piscina?pagina_a=2")
    assert "← Anterior" in page2.text


def test_cuentas_ofrece_rol_piscina(client):
    """El rol piscina se puede crear desde Admin · Cuentas (formulario y CSV)."""
    login(client, "admin1")
    page = client.get("/admin/cuentas").text
    assert '<option value="piscina">Guarda de piscina</option>' in page
    assert "residente, guarda, piscina o admin" in page

    r = client.post(
        "/api/users",
        json={
            "nombres": "Pool",
            "apellidos": "Dos",
            "username": "piscina2",
            "role": "piscina",
            "email": "piscina2@example.com",
        },
    )
    assert r.status_code == 200, r.text
    invitacion_url = r.json()["invitacion_url"]
    assert invitacion_url.startswith("/invitacion/")
    token = invitacion_url.rsplit("/", 1)[1]
    r = client.post(
        f"/invitacion/{token}",
        data={"clave": "clave123", "repetir": "clave123"},
        follow_redirects=False,
    )
    assert r.status_code == 303, r.text
    login(client, "piscina2")
    page = client.get("/piscina")
    assert page.status_code == 200


def test_contador_salida_sin_duplicar(client):
    """Un niño abierto aparece en activos y en hoy; el botón debe contar la fila
    una sola vez: 'Salir con 1' (el bug contaba 2 por procesar la fila dos veces)."""
    rid = _rid2(client)
    _cerrar_abiertos_de(rid)
    client.post("/api/piscina/ingreso", json={"resident_id": rid})
    r = client.post(
        "/api/piscina/ingreso-nino",
        json={"acompanante_id": rid, "ninos": [{"nombres": "Unica", "apellidos": "Cuenta", "edad": 6}]},
    )
    assert r.status_code == 200

    db = SessionLocal()
    nino = db.query(PoolAccess).filter(PoolAccess.menor_nombre == "Unica Cuenta").first()
    adulto_id, nino_id = nino.acompanante_acceso_id, nino.id
    db.close()

    login(client, "piscina1")
    page = client.get("/piscina").text
    assert "Salir con 1 niño" in page
    assert "Salir con 2 niños" not in page
    assert f'data-salir="{adulto_id}">Salir con 1 niño</button>' in page
    assert page.count(f'data-salir="{adulto_id}"') == 1
    assert f'data-salir="{nino_id}"' not in page


def test_acciones_invitado_separadas(client):
    """Registro guiado: bloques por tipo, un solo botón principal y padrino
    derivado del residente sin el campo readonly antiguo."""
    _piscina(client)
    page = client.get("/piscina").text
    assert 'id="pis-bloque-ninos"' in page
    assert 'id="pis-bloque-invitado"' in page
    assert 'id="btn-registrar"' in page
    assert 'id="pis-error"' in page
    assert 'id="pis-error-invitado"' in page
    assert 'id="pis-padrino-muestra"' not in page
    assert 'id="btn-ingreso-invitado"' not in page
    assert 'id="btn-ingreso-nino"' not in page
    assert 'id="btn-ingreso-adulto"' not in page


def _crear_guardas_concurrentes() -> tuple[str, str]:
    crear_cuenta_activa("picconc_a", role="piscina", nombres="Guarda", apellidos="Concurrente A")
    crear_cuenta_activa("picconc_b", role="piscina", nombres="Guarda", apellidos="Concurrente B")
    return "picconc_a", "picconc_b"


def _cabecera_abierta(username: str, *, tower: str = "9", apartment: str = "909") -> tuple[int, int]:
    """Residente con torre/apto y su fila adulta abierta; devuelve (resident_id, cabecera_id)."""
    crear_cuenta_activa(
        username, nombres="Residente", apellidos="Concurrente", tower=tower, apartment=apartment
    )
    db = SessionLocal()
    try:
        residente = db.query(User).filter(User.username == username).first()
        guarda = db.query(User).filter(User.username == "picconc_a").first()
        cabecera = PoolAccess(
            conjunto_id=residente.conjunto_id,
            persona_tipo="adulto",
            resident_id=residente.id,
            tower=tower,
            apartment=apartment,
            entry_guard_id=guarda.id,
        )
        db.add(cabecera)
        db.commit()
        return residente.id, cabecera.id
    finally:
        db.close()


def test_dos_salidas_concurrentes_solo_una_cierra_el_grupo(client, monkeypatch):
    """La primera salida cierra el grupo; la segunda, que ya había leído la
    cabecera abierta, espera el bloqueo, la relee cerrada y recibe 404 sin
    sobrescribir `exit_at` ni `exit_guard_id`."""
    guarda_a, guarda_b = _crear_guardas_concurrentes()
    rid, cabecera_id = _cabecera_abierta("res_salida_concurrente")
    db = SessionLocal()
    try:
        residente = db.get(User, rid)
        cabecera = db.get(PoolAccess, cabecera_id)
        nino = PoolAccess(
            conjunto_id=residente.conjunto_id,
            persona_tipo="nino",
            resident_id=rid,
            acompanante_acceso_id=cabecera.id,
            menor_nombre="Hijo Concurrente",
            tower=cabecera.tower,
            apartment=cabecera.apartment,
        )
        db.add(nino)
        db.commit()
        nino_id, conjunto_id = nino.id, residente.conjunto_id
    finally:
        db.close()

    original = api_routers._bloquear_escritura_piscina
    primera_lectura_lista = threading.Event()
    reanudar = threading.Event()
    turno = threading.Lock()
    es_primera = [True]

    def bloquear_con_pausa(sesion):
        pausar = False
        with turno:
            if es_primera[0]:
                es_primera[0] = False
                pausar = True
        if pausar:
            primera_lectura_lista.set()
            if not reanudar.wait(15):
                raise RuntimeError("la prueba no reanudó la primera salida")
        return original(sesion)

    monkeypatch.setattr(api_routers, "_bloquear_escritura_piscina", bloquear_con_pausa)
    resultado_a: dict[str, object] = {}

    def salida_en_hilo():
        sesion = SessionLocal()
        try:
            guarda = sesion.query(User).filter(User.username == guarda_a).first()
            try:
                resultado_a["ok"] = api_routers.salida_piscina(cabecera_id, guard=guarda, db=sesion)
            except HTTPException as exc:
                resultado_a["error"] = exc
            except Exception as exc:  # pragma: no cover - se afirma como inesperado
                resultado_a["inesperado"] = exc
        finally:
            sesion.close()

    hilo = threading.Thread(target=salida_en_hilo)
    hilo.start()
    try:
        assert primera_lectura_lista.wait(15)
        sesion_b = SessionLocal()
        try:
            guarda_b = sesion_b.query(User).filter(User.username == guarda_b).first()
            respuesta_b = api_routers.salida_piscina(cabecera_id, guard=guarda_b, db=sesion_b)
            guarda_b_id = guarda_b.id
        finally:
            sesion_b.close()
        assert respuesta_b["ok"] is True
        assert "Hijo Concurrente" in respuesta_b["salidos"]

        sesion = SessionLocal()
        try:
            cabecera = sesion.get(PoolAccess, cabecera_id)
            nino = sesion.get(PoolAccess, nino_id)
            salida_b = cabecera.exit_at
            assert salida_b is not None
            assert nino.exit_at == salida_b
            assert cabecera.exit_guard_id == guarda_b_id
            assert nino.exit_guard_id == guarda_b_id
        finally:
            sesion.close()
    finally:
        reanudar.set()
        hilo.join(15)
    assert not hilo.is_alive()
    assert "inesperado" not in resultado_a, resultado_a.get("inesperado")
    error = resultado_a.get("error")
    assert isinstance(error, HTTPException)
    assert error.status_code == 404
    assert "ya fuera de la piscina" in error.detail

    sesion = SessionLocal()
    try:
        for fila_id in (cabecera_id, nino_id):
            fila = sesion.get(PoolAccess, fila_id)
            assert fila.exit_at == salida_b
            assert fila.exit_guard_id == guarda_b_id
        assert sesion.query(PoolAccess).filter(
            PoolAccess.acompanante_acceso_id == cabecera_id,
            PoolAccess.exit_at.is_(None),
            PoolAccess.conjunto_id == conjunto_id,
        ).count() == 0
    finally:
        sesion.close()


def test_ingreso_nino_concurrente_con_salida_cierra_al_nino_nuevo(client, monkeypatch):
    """Si el ingreso de un niño termina entre la primera lectura de la salida y
    su bloqueo, la salida relee los niños abiertos dentro del bloqueo y cierra
    el grupo completo; no queda un niño abierto bajo la cabecera cerrada."""
    guarda_a, _ = _crear_guardas_concurrentes()
    rid, cabecera_id = _cabecera_abierta("res_ingreso_nino_concurrente")

    original = api_routers._bloquear_escritura_piscina
    lectura_lista = threading.Event()
    reanudar = threading.Event()
    turno = threading.Lock()
    es_primera = [True]

    def bloquear_con_pausa(sesion):
        pausar = False
        with turno:
            if es_primera[0]:
                es_primera[0] = False
                pausar = True
        if pausar:
            lectura_lista.set()
            if not reanudar.wait(15):
                raise RuntimeError("la prueba no reanudó la salida")
        return original(sesion)

    monkeypatch.setattr(api_routers, "_bloquear_escritura_piscina", bloquear_con_pausa)
    resultado: dict[str, object] = {}

    def salida_en_hilo():
        sesion = SessionLocal()
        try:
            guarda = sesion.query(User).filter(User.username == guarda_a).first()
            try:
                resultado["ok"] = api_routers.salida_piscina(cabecera_id, guard=guarda, db=sesion)
                resultado["guarda_id"] = guarda.id
            except HTTPException as exc:
                resultado["error"] = exc
            except Exception as exc:  # pragma: no cover - se afirma como inesperado
                resultado["inesperado"] = exc
        finally:
            sesion.close()

    hilo = threading.Thread(target=salida_en_hilo)
    hilo.start()
    try:
        assert lectura_lista.wait(15)
        sesion_ingreso = SessionLocal()
        try:
            guarda = sesion_ingreso.query(User).filter(User.username == "picconc_b").first()
            datos = api_routers.IngresoNinoIn(
                acompanante_id=rid,
                ninos=[api_routers.NinoIn(nombres="Nuevo", apellidos="Concurrente", edad=8)],
            )
            respuesta_ingreso = api_routers.ingreso_piscina_nino(
                datos, guard=guarda, db=sesion_ingreso
            )
            assert respuesta_ingreso["ok"] is True
        finally:
            sesion_ingreso.close()

        sesion = SessionLocal()
        try:
            nino_ingresado = sesion.query(PoolAccess).filter(
                PoolAccess.menor_nombre == "Nuevo Concurrente",
                PoolAccess.exit_at.is_(None),
            ).first()
            assert nino_ingresado is not None
            assert nino_ingresado.acompanante_acceso_id == cabecera_id
            nino_ingresado_id = nino_ingresado.id
        finally:
            sesion.close()
    finally:
        reanudar.set()
        hilo.join(15)
    assert not hilo.is_alive()
    assert "inesperado" not in resultado, resultado.get("inesperado")
    assert resultado.get("error") is None
    assert "Nuevo Concurrente" in resultado["ok"]["salidos"]
    assert "Hijo" not in resultado["ok"]["salidos"]  # la cabecera no tenía niños propios

    sesion = SessionLocal()
    try:
        cabecera = sesion.get(PoolAccess, cabecera_id)
        nino_ingresado = sesion.get(PoolAccess, nino_ingresado_id)
        assert cabecera.exit_at is not None
        assert nino_ingresado.exit_at == cabecera.exit_at
        assert nino_ingresado.exit_guard_id == resultado["guarda_id"]
        assert sesion.query(PoolAccess).filter(
            PoolAccess.acompanante_acceso_id == cabecera_id,
            PoolAccess.exit_at.is_(None),
        ).count() == 0
    finally:
        sesion.close()


def test_ingreso_nino_que_espera_a_la_salida_abre_cabecera_nueva(client, monkeypatch):
    """Si la salida del residente se completa antes de que el ingreso de niños
    empiece a leer, el ingreso no reutiliza la cabecera cerrada: crea una fila
    adulta nueva y liga a los niños a ella."""
    guarda_a, guarda_b = _crear_guardas_concurrentes()
    rid, cabecera_vieja_id = _cabecera_abierta("res_ingreso_tras_salida")

    original = api_routers._bloquear_escritura_piscina
    esperando = threading.Event()
    reanudar = threading.Event()
    turno = threading.Lock()
    es_primera = [True]

    def bloquear_con_pausa(sesion):
        pausar = False
        with turno:
            if es_primera[0]:
                es_primera[0] = False
                pausar = True
        if pausar:
            esperando.set()
            if not reanudar.wait(15):
                raise RuntimeError("la prueba no reanudó el ingreso")
        return original(sesion)

    monkeypatch.setattr(api_routers, "_bloquear_escritura_piscina", bloquear_con_pausa)
    resultado: dict[str, object] = {}

    def ingreso_en_hilo():
        sesion = SessionLocal()
        try:
            guarda = sesion.query(User).filter(User.username == guarda_b).first()
            datos = api_routers.IngresoNinoIn(
                acompanante_id=rid,
                ninos=[api_routers.NinoIn(nombres="Despues", apellidos="De Salida", edad=6)],
            )
            try:
                resultado["ok"] = api_routers.ingreso_piscina_nino(
                    datos, guard=guarda, db=sesion
                )
            except HTTPException as exc:
                resultado["error"] = exc
            except Exception as exc:  # pragma: no cover - se afirma como inesperado
                resultado["inesperado"] = exc
        finally:
            sesion.close()

    hilo = threading.Thread(target=ingreso_en_hilo)
    hilo.start()
    try:
        assert esperando.wait(15)
        sesion_salida = SessionLocal()
        try:
            guarda = sesion_salida.query(User).filter(User.username == guarda_a).first()
            salida = api_routers.salida_piscina(
                cabecera_vieja_id, guard=guarda, db=sesion_salida
            )
            assert salida["ok"] is True
        finally:
            sesion_salida.close()
    finally:
        reanudar.set()
        hilo.join(15)
    assert not hilo.is_alive()
    assert "inesperado" not in resultado, resultado.get("inesperado")
    assert resultado.get("error") is None
    assert "Despues De Salida" in resultado["ok"]["message"]

    sesion = SessionLocal()
    try:
        vieja = sesion.get(PoolAccess, cabecera_vieja_id)
        nino = sesion.query(PoolAccess).filter(
            PoolAccess.menor_nombre == "Despues De Salida"
        ).first()
        assert vieja.exit_at is not None
        assert nino is not None and nino.exit_at is None
        assert nino.acompanante_acceso_id != cabecera_vieja_id
        nueva = sesion.get(PoolAccess, nino.acompanante_acceso_id)
        assert nueva.persona_tipo == "adulto"
        assert nueva.resident_id == rid
        assert nueva.exit_at is None
    finally:
        sesion.close()


def test_nino_huerfano_bajo_cabecera_cerrada_visible_sin_salida(client):
    """Un niño abierto con `acompanante_acceso_id` de cabecera cerrada sigue
    visible en la lista, no ofrece botón de salida y su salida individual se
    rechaza con 400 (regla: un menor no sale solo)."""
    crear_cuenta_activa("pic_huerfano", role="piscina", nombres="Guarda", apellidos="Huerfano")
    login(client, "pic_huerfano")
    crear_cuenta_activa("res_huerfano", nombres="Residente", apellidos="Huerfano", tower="8", apartment="808")
    db = SessionLocal()
    try:
        residente = db.query(User).filter(User.username == "res_huerfano").first()
        guarda = db.query(User).filter(User.username == "pic_huerfano").first()
        cerrada = PoolAccess(
            conjunto_id=residente.conjunto_id,
            persona_tipo="adulto",
            resident_id=residente.id,
            tower="8",
            apartment="808",
            entry_guard_id=guarda.id,
            exit_at=utcnow(),
            exit_guard_id=guarda.id,
        )
        db.add(cerrada)
        db.flush()
        huerfano = PoolAccess(
            conjunto_id=residente.conjunto_id,
            persona_tipo="nino",
            resident_id=residente.id,
            acompanante_acceso_id=cerrada.id,
            menor_nombre="Huerfano Sin Cabecera",
            tower="8",
            apartment="808",
            entry_guard_id=guarda.id,
        )
        db.add(huerfano)
        db.commit()
        huerfano_id = huerfano.id
    finally:
        db.close()

    respuesta = client.post(f"/api/piscina/salida/{huerfano_id}")
    assert respuesta.status_code == 400
    assert "acompañante" in respuesta.json()["detail"]

    page = client.get("/piscina", params={"q": "Huerfano"}).text
    assert "Huerfano Sin Cabecera" in page
    assert f'data-salir="{huerfano_id}"' not in page


def test_parse_torre_apto_es_lineal_y_valida_variantes():
    """El destino T4 1005 / 4-1005 / T4.1005 se parsea aparte: el patrón es lineal
    (sin ReDoS, ver CodeQL) y el apto debe traer al menos un dígito."""
    from app.routers.api import parse_torre_apto

    assert parse_torre_apto("T4 1005") == ("4", "1005")
    assert parse_torre_apto("4-1005") == ("4", "1005")
    assert parse_torre_apto("t4.1005") == ("4", "1005")
    assert parse_torre_apto("4 10A5") == ("4", "10A5")
    assert parse_torre_apto("1005") is None  # apto solo
    assert parse_torre_apto("T4") is None  # torre sola
    assert parse_torre_apto("4 abcd") is None  # apto sin dígitos
    assert parse_torre_apto("4 " + "0" * 100_000) is None  # cota de largo: no explota


def _entorno_piscina_aislado(nombre: str = "Mariana", apellidos: str = "Gómez"):
    """Conjunto propio para pruebas de render sin estado compartido con el seed."""
    db = SessionLocal()
    org = Organization(name=f"Org Piscina {uuid_mod.uuid4().hex[:8]}")
    codigo = f"piscina-{uuid_mod.uuid4().hex[:8]}"
    conjunto = Conjunto(
        name=f"Conjunto {codigo}",
        code=codigo,
        organization=org,
        usa_torre=True,
        etiqueta_torre="Torre",
        etiqueta_apartamento="Apartamento",
    )
    db.add_all([org, conjunto])
    db.commit()
    cid = conjunto.id
    code = conjunto.code
    db.close()
    rid = crear_cuenta_activa(
        f"res_{uuid_mod.uuid4().hex[:8]}",
        role="residente",
        nombres=nombre,
        apellidos=apellidos,
        tower="4",
        apartment="1005",
        conjunto_id=cid,
    )
    usuario_piscina = f"pisc_{uuid_mod.uuid4().hex[:8]}"
    crear_cuenta_activa(
        usuario_piscina,
        role="piscina",
        nombres="Guarda",
        apellidos="Piscina",
        conjunto_id=cid,
    )
    return {"code": code, "cid": cid, "rid": rid, "piscina": usuario_piscina}


def _tarjetas_grupo(html: str) -> list[str]:
    """Fragmento HTML de cada tarjeta de grupo, acotado a su sección."""
    partes = html.split('<li class="piscina-grupo')
    return [
        ('<li class="piscina-grupo' + parte).split("</section>")[0]
        for parte in partes[1:]
    ]


def test_grupos_adulto_invitado_busqueda_y_resumen(client):
    entorno = _entorno_piscina_aislado()
    login(client, entorno["piscina"], conjunto=entorno["code"])
    rid = entorno["rid"]
    assert client.post("/api/piscina/ingreso", json={"resident_id": rid}).status_code == 200
    r = client.post(
        "/api/piscina/ingreso-nino",
        json={
            "acompanante_id": rid,
            "ninos": [
                {"nombres": "Lucía", "apellidos": "Ruiz", "edad": 7},
                {"nombres": "Luis", "apellidos": "Ruiz", "edad": 1},
            ],
        },
    )
    assert r.status_code == 200
    r = client.post(
        "/api/piscina/ingreso-invitado",
        json={
            "nombres": "Carlos",
            "apellidos": "Visita",
            "padrino_id": rid,
            "ninos": [{"nombres": "Sofía", "apellidos": "Visita", "edad": 5}],
        },
    )
    assert r.status_code == 200

    page = client.get("/piscina").text
    assert '<label for="piscina-q">' in page
    assert 'id="piscina-q"' in page
    assert "2 grupos" in page
    assert "5 personas dentro" in page
    assert "Lucía Ruiz" in page and "Luis Ruiz" in page
    assert "7 años" in page and "1 año" in page
    assert "Sofía Visita" in page
    assert "5 años" in page
    assert "data-ninos" not in page
    assert "data-persona" not in page

    tarjetas = _tarjetas_grupo(page)
    assert len(tarjetas) == 2
    adulto = next(t for t in tarjetas if '<h3 class="piscina-grupo-nombre">Mariana Gómez</h3>' in t)
    invitado = next(t for t in tarjetas if '<h3 class="piscina-grupo-nombre">Carlos Visita</h3>' in t)
    assert "Lucía Ruiz" in adulto and "Luis Ruiz" in adulto
    assert "Sofía Visita" not in adulto and "Carlos Visita" not in adulto
    assert adulto.count('data-salir="') == 1
    assert "Salir con 2 niños" in adulto
    assert "Invitado de Mariana Gómez" in invitado
    assert "Sofía Visita" in invitado
    assert "Lucía Ruiz" not in invitado
    assert invitado.count('data-salir="') == 1
    assert "Salir con 1 niño" in invitado

    # Buscar por el nombre de un niño devuelve la tarjeta completa del adulto.
    filtrado = client.get("/piscina", params={"q": "Lucía Ruiz"}).text
    assert "1 grupo" in filtrado
    assert "3 personas dentro" in filtrado
    tarjetas = _tarjetas_grupo(filtrado)
    assert len(tarjetas) == 1
    assert '<h3 class="piscina-grupo-nombre">Mariana Gómez</h3>' in tarjetas[0]
    assert "Lucía Ruiz" in tarjetas[0] and "Luis Ruiz" in tarjetas[0]
    assert "Salir con 2 niños" in tarjetas[0]
    assert "Carlos Visita" not in tarjetas[0]
    assert "Sofía Visita" not in tarjetas[0]

    # Buscar por el invitado devuelve su grupo con su botón.
    filtrado = client.get("/piscina", params={"q": "Carlos"}).text
    tarjetas = _tarjetas_grupo(filtrado)
    assert len(tarjetas) == 1
    assert '<h3 class="piscina-grupo-nombre">Carlos Visita</h3>' in tarjetas[0]
    assert "Sofía Visita" in tarjetas[0]
    assert "Salir con 1 niño" in tarjetas[0]
    assert "Lucía Ruiz" not in tarjetas[0]

    # El apartamento solo se busca como término clave; un carácter no busca
    # y el estado vacío ofrece limpiar la búsqueda.
    filtrado = client.get("/piscina", params={"q": "1005"}).text
    assert '<h3 class="piscina-grupo-nombre">Mariana Gómez</h3>' in filtrado
    assert "Sin coincidencias" not in filtrado
    filtrado = client.get("/piscina", params={"q": "1"}).text
    assert "Piscina vacía" not in filtrado
    assert "Sin coincidencias" in filtrado
    assert 'href="/piscina"' in filtrado
    assert "Limpiar búsqueda" in filtrado


def test_orden_ninos_por_entrada_e_id_sigue_en_tarjeta_y_dialogo(client):
    entorno = _entorno_piscina_aislado(nombre="Mariana", apellidos="Gómez")
    login(client, entorno["piscina"], conjunto=entorno["code"])
    momento = utcnow() - timedelta(minutes=10)
    db = SessionLocal()
    try:
        adulto = PoolAccess(
            conjunto_id=entorno["cid"],
            persona_tipo="adulto",
            resident_id=entorno["rid"],
            tower="4",
            apartment="1005",
            entry_at=momento,
        )
        db.add(adulto)
        db.flush()
        sofia = PoolAccess(
            conjunto_id=entorno["cid"],
            persona_tipo="nino",
            resident_id=entorno["rid"],
            acompanante_acceso_id=adulto.id,
            menor_nombre="Sofía Ríos",
            menor_edad=6,
            tower="4",
            apartment="1005",
            entry_at=momento,
        )
        db.add(sofia)
        db.flush()
        mateo = PoolAccess(
            conjunto_id=entorno["cid"],
            persona_tipo="nino",
            resident_id=entorno["rid"],
            acompanante_acceso_id=adulto.id,
            menor_nombre="Mateo Ríos",
            menor_edad=4,
            tower="4",
            apartment="1005",
            entry_at=momento,
        )
        db.add(mateo)
        db.commit()
        assert sofia.id < mateo.id
        adulto_id = adulto.id
    finally:
        db.close()

    page = client.get("/piscina").text
    tarjetas = _tarjetas_grupo(page)
    assert len(tarjetas) == 1
    tarjeta = tarjetas[0]
    assert f'data-salir="{adulto_id}"' in tarjeta
    assert "Salir con 2 niños" in tarjeta
    # El diálogo de salida arma su lista con .piscina-nino-nombre en orden del DOM.
    nombres = [
        parte.split("</span>")[0]
        for parte in tarjeta.split('class="piscina-nino-nombre">')[1:]
    ]
    assert nombres == ["Sofía Ríos", "Mateo Ríos"]
    assert tarjeta.index("Sofía Ríos") < tarjeta.index("Mateo Ríos")


def test_paginacion_por_grupos_sin_partir(client):
    entorno = _entorno_piscina_aislado()
    login(client, entorno["piscina"], conjunto=entorno["code"])
    base = utcnow() - timedelta(days=1)  # fuera de "Ingresos de hoy"
    db = SessionLocal()
    try:
        for i in range(1, 27):
            cabecera = PoolAccess(
                conjunto_id=entorno["cid"],
                persona_tipo="adulto",
                resident_id=entorno["rid"],
                tower="4",
                apartment="1005",
                entry_at=base - timedelta(minutes=i),
            )
            db.add(cabecera)
            db.flush()
            for j in (1, 2):
                db.add(
                    PoolAccess(
                        conjunto_id=entorno["cid"],
                        persona_tipo="nino",
                        resident_id=entorno["rid"],
                        acompanante_acceso_id=cabecera.id,
                        menor_nombre=f"Nino {i}-{j}",
                        menor_edad=4 + j,
                        tower="4",
                        apartment="1005",
                        entry_at=cabecera.entry_at + timedelta(seconds=j),
                    )
                )
        db.commit()
    finally:
        db.close()

    page1 = client.get("/piscina").text
    assert "Nino 25-1" in page1 and "Nino 25-2" in page1
    assert "Nino 26-1" not in page1 and "Nino 26-2" not in page1
    assert page1.count('class="piscina-salir"') == 25
    assert page1.count('class="piscina-nino-nombre"') == 50

    page2 = client.get("/piscina", params={"pagina_a": 2}).text
    assert "Nino 26-1" in page2 and "Nino 26-2" in page2
    assert "Nino 25-1" not in page2 and "Nino 25-2" not in page2
    assert page2.count('class="piscina-salir"') == 1
    assert page2.count('class="piscina-nino-nombre"') == 2

    # El paginador conserva el filtro q al pasar de página.
    con_filtro = client.get("/piscina", params={"q": "Mariana"}).text
    assert "Siguiente" in con_filtro
    assert "q=Mariana&amp;pagina_a=2" in con_filtro


def test_grupo_huerfano_visible_sin_salida(client):
    entorno = _entorno_piscina_aislado()
    login(client, entorno["piscina"], conjunto=entorno["code"])
    db = SessionLocal()
    try:
        cerrado = PoolAccess(
            conjunto_id=entorno["cid"],
            persona_tipo="adulto",
            resident_id=entorno["rid"],
            tower="4",
            apartment="1005",
            entry_at=utcnow() - timedelta(hours=2),
            exit_at=utcnow() - timedelta(hours=1),
        )
        db.add(cerrado)
        db.flush()
        huerfano = PoolAccess(
            conjunto_id=entorno["cid"],
            persona_tipo="nino",
            resident_id=entorno["rid"],
            acompanante_acceso_id=cerrado.id,
            menor_nombre="Huerfano Solo",
            menor_edad=8,
            tower="4",
            apartment="1005",
            entry_at=utcnow() - timedelta(minutes=30),
        )
        db.add(huerfano)
        db.commit()
        huerfano_id = huerfano.id
    finally:
        db.close()

    page = client.get("/piscina").text
    assert "Huerfano Solo" in page
    assert "Sin acompañante abierto" in page
    assert "no puede salir por su cuenta" in page
    assert "piscina-grupo-huerfano" in page
    assert f'data-salir="{huerfano_id}"' not in page
    assert 'data-salir="' not in page

    filtrado = client.get("/piscina", params={"q": "Huerfano"}).text
    assert "Huerfano Solo" in filtrado
    assert "Sin acompañante abierto" in filtrado


def test_plantilla_registro_controlada_y_js_sin_alertas(client):
    entorno = _entorno_piscina_aislado()
    login(client, entorno["piscina"], conjunto=entorno["code"])
    page = client.get("/piscina").text
    for valor in ("solo", "ninos", "invitado"):
        assert f'name="pis-tipo" value="{valor}"' in page
    assert '<label for="pis-residente">' in page
    assert 'id="piscina-error" class="alert error piscina-error-flotante" role="alert" hidden' in page
    assert 'id="pis-error" class="alert error piscina-error-flotante" role="alert" hidden' in page
    assert 'id="pis-seleccionado" class="piscina-resumen-residente" role="status" aria-live="polite" tabindex="-1"></p>' in page
    assert 'id="pis-seleccion" class="piscina-seleccion" hidden' in page
    assert page.index('id="pis-seleccionado"') < page.index('id="pis-seleccion"')
    seleccion = page.split('id="pis-seleccion"', 1)[1].split("</div>", 1)[0]
    assert "pis-seleccionado" not in seleccion
    assert 'id="btn-registrar" type="button" disabled' in page
    assert 'id="salida-cancelar"' in page and 'id="salida-aceptar"' in page
    assert 'id="salida-texto"' in page
    assert 'aria-describedby="salida-texto"' in page
    assert '<p id="salida-texto">Salen de la piscina:</p>' in page
    assert 'id="pis-bloque-ninos"' in page and 'hidden' in page.split('id="pis-bloque-ninos"')[1].split(">")[0]
    assert 'id="pis-bloque-invitado"' in page and 'hidden' in page.split('id="pis-bloque-invitado"')[1].split(">")[0]
    assert 'id="pis-max-nino" role="status" hidden' in page
    assert 'id="pis-max-inv-nino" role="status" hidden' in page
    assert page.index('id="pis-invitado-nombres"') < page.index('id="pis-error-invitado"') < page.index('id="pis-padrino-resumen"')

    codigo = open("app/static/js/piscina.js", encoding="utf-8").read()
    assert "alert(" not in codigo
    assert "confirm(" not in codigo
    assert "innerHTML" not in codigo
    assert ".style." not in codigo
    assert "data-ninos" not in codigo and "data-persona" not in codigo
    assert 'mostrarErrorEnPagina("pis-error", error)' not in codigo
    assert 'mostrarErrorEnPagina("pis-error", invitado.error)' not in codigo
    assert "enfocarResultado(pisSeleccionado)" in codigo
    assert "confirmar_salida_texto_uno" in codigo
    assert "confirmar_salida_texto_varios" in codigo
    assert "nombres.length === 1" in codigo
    assert "registrar_con_ninos" in codigo
    assert "contarDatos" in codigo
    assert "aria-describedby" in codigo
    assert "pis-nino-error-" in codigo


def test_piscina_y_residentes_aislados_por_conjunto(client):
    propio = _entorno_piscina_aislado(nombre="Mariana", apellidos="Gómez")
    ajeno = _entorno_piscina_aislado(nombre="Ajeno", apellidos="Oculto")
    db = SessionLocal()
    try:
        db.add(
            PoolAccess(
                conjunto_id=ajeno["cid"],
                persona_tipo="adulto",
                resident_id=ajeno["rid"],
                tower="4",
                apartment="1005",
                entry_at=utcnow(),
            )
        )
        db.commit()
    finally:
        db.close()

    login(client, propio["piscina"], conjunto=propio["code"])
    page = client.get("/piscina").text
    assert "Piscina vacía" in page
    assert "Ajeno Oculto" not in page

    r = client.get("/api/residentes", params={"q": "Mariana"})
    assert r.status_code == 200
    residentes = r.json()["residentes"]
    assert residentes and all(fila["id"] == propio["rid"] for fila in residentes)
    assert all("tiene_email" not in fila for fila in residentes)
