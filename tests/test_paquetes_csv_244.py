"""Importación de paquetes recibidos por CSV durante una caída (#244)."""
import asyncio
import io
from datetime import datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from conftest import conjunto_test_id, crear_cuenta_activa, login

from app import main as main_mod
from app import recordatorios
from app.auth import hash_password
from app.database import SessionLocal
from app.models import (
    Conjunto,
    EditLog,
    NotificationLog,
    Organization,
    Package,
    PackageDocumentCheck,
    User,
)
from app.routers.api import _codigo_unico
from app.utils import utcnow

CABECERA = (
    "fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,"
    "descripcion,guia,recibido_por,estado,celular,marca_unica"
)
PREFIJO_USUARIO = "csv244_"


def _fila(
    *,
    fecha="2026-01-15 10:30",
    destinatario="residente",
    usuario="residente1",
    nombres="Residenta",
    apellidos="Uno",
    torre="1",
    apartamento="101",
    descripcion="CSV244 caja",
    guia="",
    recibido_por="CSV244 Guarda",
    estado="",
    celular="",
    marca_unica="",
):
    valores = [
        fecha, destinatario, usuario, nombres, apellidos, torre, apartamento,
        descripcion, guia, recibido_por, estado, celular, marca_unica,
    ]
    return ",".join(str(v) for v in valores)


def _fila_sin_torre(**kwargs):
    partes = _fila(**kwargs).split(",")
    del partes[5]
    return ",".join(partes)


def _csv(filas, cabecera=CABECERA):
    return (cabecera + "\n" + "\n".join(filas)).encode("utf-8")


def _enviar(client, ruta, contenido, nombre="paquetes244.csv"):
    return client.post(
        ruta,
        files={"file": (nombre, io.BytesIO(contenido), "text/csv")},
    )


def _preview(client, contenido, nombre="paquetes244.csv"):
    return _enviar(client, "/api/admin/paquetes/csv/preview", contenido, nombre)


def _importar(client, contenido, nombre="paquetes244.csv"):
    return _enviar(client, "/api/admin/paquetes/csv/importar", contenido, nombre)


def _paquetes_prefijo(db, prefijo):
    """Paquetes cuya descripción empieza por el prefijo (columna cifrada)."""
    return [
        p for p in db.query(Package).all()
        if (p.description or "").startswith(prefijo)
    ]


@pytest.fixture(autouse=True)
def _limpiar_y_restaurar():
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        original = (conjunto.usa_torre, conjunto.etiqueta_torre, conjunto.etiqueta_apartamento)
        conjunto.usa_torre = True
        conjunto.etiqueta_torre = "Torre"
        conjunto.etiqueta_apartamento = "Apartamento"
        db.commit()
    yield
    with SessionLocal() as db:
        paquetes = [
            p for p in db.query(Package).all()
            if (p.recibido_por or "").startswith("CSV244")
            or (p.description or "").startswith("CSV244")
        ]
        ids = [p.id for p in paquetes]
        if ids:
            db.query(NotificationLog).filter(NotificationLog.package_id.in_(ids)).delete(
                synchronize_session=False
            )
            db.query(PackageDocumentCheck).filter(PackageDocumentCheck.package_id.in_(ids)).delete(
                synchronize_session=False
            )
            db.query(Package).filter(Package.id.in_(ids)).delete(synchronize_session=False)
        db.query(EditLog).filter(
            EditLog.entity_type == "csv", EditLog.entity_uuid.like("paquetes244%")
        ).delete(synchronize_session=False)
        usuarios = [
            u.id for u in db.query(User).all()
            if (u.username or "").startswith(PREFIJO_USUARIO)
        ]
        if usuarios:
            db.query(User).filter(User.id.in_(usuarios)).delete(synchronize_session=False)
        db.commit()
        conjunto = db.get(Conjunto, conjunto_test_id())
        conjunto.usa_torre, conjunto.etiqueta_torre, conjunto.etiqueta_apartamento = original
        db.commit()


def _configurar(usa_torre: bool, torre="Torre", apartamento="Apartamento"):
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        conjunto.usa_torre = usa_torre
        conjunto.etiqueta_torre = torre
        conjunto.etiqueta_apartamento = apartamento
        db.commit()


def _usuario_csv(role="residente", **kwargs):
    username = f"{PREFIJO_USUARIO}{uuid4().hex[:8]}"
    kwargs.setdefault("nombres", "Persona")
    kwargs.setdefault("apellidos", "CSV")
    crear_cuenta_activa(username, role=role, **kwargs)
    return username


def _residente_id(username: str) -> int:
    with SessionLocal() as db:
        return db.query(User).filter(User.username == username).one().id


def test_plantilla_y_pagina_admin_bilingue(client):
    for usuario in ("guarda1", "residente1"):
        login(client, usuario)
        assert client.get("/admin/paquetes/csv").status_code == 403
        assert client.get("/admin/paquetes/plantilla.csv").status_code == 403
        assert _preview(client, _csv([_fila()])).status_code == 403
        assert _importar(client, _csv([_fila()])).status_code == 403
    client.cookies.clear()
    assert _preview(client, _csv([_fila()])).status_code == 401

    login(client, "admin1")
    inicio = client.get("/admin").text
    assert "/admin/paquetes/csv" in inicio
    assert "/admin/paquetes/plantilla.csv" in inicio

    page = client.get("/admin/paquetes/csv").text
    assert "Importar paquetes por CSV" in page
    assert "Descargar plantilla CSV" in page
    assert "Revisar CSV" in page
    assert "/admin/paquetes/plantilla.csv" in page
    assert 'role="status"' in page

    client.cookies.set("vie_idioma", "en")
    page_en = client.get("/admin/paquetes/csv").text
    assert "Import packages from CSV" in page_en
    assert "Download CSV template" in page_en
    assert "Review CSV" in page_en
    client.cookies.set("vie_idioma", "es")

    r = client.get("/admin/paquetes/plantilla.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    assert r.content.decode("utf-8") == "\ufeff" + CABECERA + "\n"
    assert open("app/static/ejemplo_paquetes_contingencia.csv", encoding="utf-8").read() == CABECERA + "\n"
    assert open("docs/plantilla-paquetes-contingencia.csv", encoding="utf-8").read() == CABECERA + "\n"


def test_fecha_futura_y_archivo_no_csv_se_rechazan(client):
    login(client, "admin1")
    contenido = _csv([_fila(fecha="2099-01-01 10:00", descripcion="CSV244 futura")])
    r = _preview(client, contenido)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["resumen"]["rechazados"] == 1
    assert j["filas"][0]["estado"] == "error"
    assert "futuro" in j["filas"][0]["motivo"]
    with SessionLocal() as db:
        assert db.query(Package).filter(Package.description == "CSV244 futura").count() == 0

    r = _importar(client, contenido)
    assert r.status_code == 200, r.text
    assert r.json()["creados"] == 0

    r = client.post(
        "/api/admin/paquetes/csv/preview",
        files={"file": ("paquetes.txt", io.BytesIO(contenido), "text/plain")},
    )
    assert r.status_code == 400
    assert "CSV" in r.json()["detail"]


def test_preview_valida_sin_crear_y_errores_por_fila(client):
    login(client, "admin1")
    contenido = _csv(
        [
            _fila(descripcion="CSV244 valida"),
            _fila(fecha="no es fecha", descripcion="CSV244 mala fecha"),
            _fila(destinatario="desconocido", descripcion="CSV244 mal destinatario"),
            _fila(estado="entregado", descripcion="CSV244 ya entregado"),
            _fila(usuario="no_existe", descripcion="CSV244 sin usuario"),
            _fila(usuario="residente1", torre="9", descripcion="CSV244 ubicacion distinta"),
            _fila(recibido_por="", descripcion="CSV244 sin recibido"),
            _fila(guia="guia con espacios", descripcion="CSV244 guia invalida"),
        ]
    )
    r = _preview(client, contenido)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["creados"] == 0
    assert j["resumen"]["total"] == 8
    assert j["resumen"]["por_crear"] == 1
    assert j["resumen"]["rechazados"] == 7
    assert len(j["errores"]) == 7
    motivos = "\n".join(j["errores"])
    assert "línea 3:" in motivos and "Fecha y hora inválida" in motivos
    assert "Estado no importable" in motivos
    assert "No existe un residente activo" in motivos
    assert "La ubicación no coincide" in motivos
    assert "Falta recibido_por" in motivos
    assert j["filas"][0]["estado"] == "crear"
    assert j["filas"][1]["estado"] == "error"
    with SessionLocal() as db:
        assert len(_paquetes_prefijo(db, "CSV244")) == 0

    r = _importar(client, contenido)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["creados"] == 1
    assert j["rechazados"] == 7
    assert j["resumen"]["creados"] == 1
    assert j["filas"][0]["estado"] == "creado"
    with SessionLocal() as db:
        paquetes = _paquetes_prefijo(db, "CSV244")
        assert len(paquetes) == 1
        p = paquetes[0]
        assert p.status == "en_porteria"
        assert p.tercero is False
        assert p.resident_id == _residente_id("residente1")
        assert p.created_at == datetime(2026, 1, 15, 15, 30)  # Bogotá UTC-5 → UTC
        assert p.recibido_por == "CSV244 Guarda"
        assert p.importado_contingencia is True
        assert p.clave_contingencia.startswith("auto:")
        assert p.short_code and len(p.short_code) == 8
        assert p.photo is None


def test_residente_por_nombre_ubicacion_y_ambiguedad(client):
    username = _usuario_csv(nombres="Camila", apellidos="Rojas", tower="8", apartment="801")
    username2 = _usuario_csv(nombres="Camila", apellidos="Rojas", tower="8", apartment="801")
    login(client, "admin1")
    contenido = _csv(
        [
            _fila(
                usuario="", nombres="Camila", apellidos="Rojas", torre="8",
                apartamento="801", descripcion="CSV244 ambigua",
            ),
            _fila(
                usuario="", nombres="CAMILA", apellidos="ROJAS", torre="8",
                apartamento="801", descripcion="CSV244 ambigua 2",
            ),
            _fila(
                usuario="", nombres="Nadie", apellidos="Existe", torre="8",
                apartamento="801", descripcion="CSV244 no existe",
            ),
            _fila(
                usuario=username, nombres="", apellidos="", torre="8",
                apartamento="801", descripcion="CSV244 por usuario",
            ),
        ]
    )
    r = _preview(client, contenido)
    assert r.status_code == 200, r.text
    filas = r.json()["filas"]
    assert filas[0]["estado"] == "error" and "Coincidencia ambigua" in filas[0]["motivo"]
    assert filas[1]["estado"] == "error"
    assert filas[2]["estado"] == "error" and "No hay un residente activo" in filas[2]["motivo"]
    assert filas[3]["estado"] == "crear"

    r = _importar(client, contenido)
    assert r.json()["creados"] == 1
    with SessionLocal() as db:
        p = db.query(Package).filter(Package.description == "CSV244 por usuario").one()
        assert p.resident_id == _residente_id(username)
        assert p.tower == "8" and p.apartment == "801"


def test_residente_por_nombre_exacto_sin_usuario(client):
    username = _usuario_csv(nombres="Ángela", apellidos="Pérez", tower="A1", apartment="101-A")
    login(client, "admin1")
    contenido = _csv(
        [
            _fila(
                usuario="", nombres="angela", apellidos="perez", torre="a1",
                apartamento="101-a", descripcion="CSV244 nombre exacto",
            )
        ]
    )
    r = _importar(client, contenido)
    assert r.status_code == 200 and r.json()["creados"] == 1, r.text
    with SessionLocal() as db:
        p = db.query(Package).filter(Package.description == "CSV244 nombre exacto").one()
        assert p.resident_id == _residente_id(username)
        assert p.tower == "A1" and p.apartment == "101-A"


def test_tercero_con_datos_disponibles_y_sin_notificaciones(client):
    login(client, "admin1")
    contenido = _csv(
        [
            _fila(
                destinatario="tercero", usuario="", nombres="Ana", apellidos="Martínez",
                torre="2", apartamento="202", descripcion="CSV244 tercero",
                guia="abc-123", recibido_por="CSV244 Guarda", celular="300 123 4567",
                marca_unica="C-002",
            ),
            _fila(
                destinatario="tercero", usuario="", nombres="Sin", apellidos="Celular",
                torre="2", apartamento="202", descripcion="CSV244 tercero sin cel",
                recibido_por="CSV244 Guarda",
            ),
        ]
    )
    r = _importar(client, contenido)
    assert r.status_code == 200, r.text
    assert r.json()["creados"] == 2
    with SessionLocal() as db:
        p = db.query(Package).filter(Package.description == "CSV244 tercero").one()
        assert p.tercero is True
        assert p.nombre_tercero == "Ana Martínez"
        assert p.tercero_nombres == "Ana" and p.tercero_apellidos == "Martínez"
        assert p.tercero_celular == "573001234567"
        assert p.numero_guia == "ABC-123"
        assert p.resident_id == _residente_id("admin1")
        assert p.importado_contingencia is True
        assert p.clave_contingencia.startswith("marca:")
        assert "c-002" not in p.clave_contingencia
        assert len(p.clave_contingencia.split(":", 1)[1]) == 64
        p2 = db.query(Package).filter(Package.description == "CSV244 tercero sin cel").one()
        assert p2.tercero_celular is None
        assert db.query(NotificationLog).filter(NotificationLog.package_id.in_([p.id, p2.id])).count() == 0


def test_celular_csv_usa_perfil_del_conjunto_en_canada(client):
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, conjunto_test_id())
        original = conjunto.pais
        conjunto.pais = "CA"
        db.commit()
    try:
        login(client, "admin1")
        contenido = _csv(
            [
                _fila(
                    destinatario="tercero", usuario="", nombres="Canadiense",
                    apellidos="Prueba", torre="2", apartamento="202",
                    descripcion="CSV244 canadiense", recibido_por="CSV244 Guarda",
                    celular="416 555 1234",
                ),
                _fila(
                    destinatario="tercero", usuario="", nombres="Canadiense",
                    apellidos="Invalido", torre="2", apartamento="202",
                    descripcion="CSV244 canadiense invalido", recibido_por="CSV244 Guarda",
                    celular="12",
                ),
            ]
        )
        r = _preview(client, contenido)
        assert r.status_code == 200, r.text
        filas = r.json()["filas"]
        assert filas[0]["estado"] == "crear"
        assert filas[1]["estado"] == "error"
        assert "7" in filas[1]["motivo"] and "15" in filas[1]["motivo"]
        r = _importar(client, contenido)
        assert r.status_code == 200, r.text
        assert r.json()["creados"] == 1 and len(r.json()["errores"]) == 1
        with SessionLocal() as db:
            paquete = db.query(Package).filter(
                Package.description == "CSV244 canadiense"
            ).one()
            # Perfil CA: un nacional de 10 dígitos recibe el prefijo 1, no 57.
            assert paquete.tercero_celular == "14165551234"
            pkg_id = paquete.id
            db.query(Package).filter(Package.id == pkg_id).delete(synchronize_session=False)
            db.commit()
    finally:
        with SessionLocal() as db:
            conjunto = db.get(Conjunto, conjunto_test_id())
            conjunto.pais = original
            db.commit()


def test_recordatorios_excluyen_paquetes_importados(client):
    residente = _usuario_csv(
        email="csv244@example.com", celular="300 999 8877", tower="9", apartment="902"
    )
    login(client, "admin1")
    r = _importar(
        client,
        _csv(
            [
                _fila(
                    usuario=residente, nombres="", apellidos="", torre="9",
                    apartamento="902", descripcion="CSV244 importado noti",
                )
            ]
        ),
    )
    assert r.status_code == 200 and r.json()["creados"] == 1, r.text
    with SessionLocal() as db:
        importado = db.query(Package).filter(Package.description == "CSV244 importado noti").one()
        importado_id = importado.id
        residente_id = importado.resident_id
        conjunto = db.get(Conjunto, conjunto_test_id())
        flags = (conjunto.email_habilitado, conjunto.whatsapp_habilitado)
        conjunto.email_habilitado = True
        conjunto.whatsapp_habilitado = True
        normal = Package(
            conjunto_id=conjunto_test_id(),
            uuid=str(uuid4()),
            short_code=_codigo_unico(db, Package),
            resident_id=residente_id,
            description="CSV244 normal noti",
            status="en_porteria",
            tower="9",
            apartment="902",
            recibido_por="CSV244 Guarda",
        )
        db.add(normal)
        db.commit()
        normal_id = normal.id

    class AdaptadorFalso:
        habilitado_global = True
        configurado = True
        modo = "sandbox"

        def __init__(self):
            self.envios = []

        async def enviar(self, destinatario, asunto, texto):
            self.envios.append((destinatario, asunto, texto))

        async def enviar_paquete(self, destinatario, asunto, texto, paquetes):
            self.envios.append((destinatario, asunto, texto))

    try:
        adaptadores = {"email": AdaptadorFalso(), "whatsapp": AdaptadorFalso()}
        asyncio.run(
            recordatorios.notificar_paquete_nuevo(normal_id, adaptadores=adaptadores)
        )
        assert any("CSV244 normal noti" in envio[2] for envio in adaptadores["email"].envios)
        antes = len(adaptadores["email"].envios)
        asyncio.run(
            recordatorios.notificar_paquete_nuevo(importado_id, adaptadores=adaptadores)
        )
        assert len(adaptadores["email"].envios) == antes
        # El barrido periódico tampoco debe reclamar el paquete importado.
        adaptadores_b = {"email": AdaptadorFalso(), "whatsapp": AdaptadorFalso()}
        asyncio.run(
            recordatorios.enviar_recordatorios(
                ahora=utcnow(), adaptadores=adaptadores_b
            )
        )
        with SessionLocal() as db:
            assert (
                db.query(NotificationLog)
                .filter(NotificationLog.package_id == importado_id)
                .count()
                == 0
            )
    finally:
        with SessionLocal() as db:
            db.query(NotificationLog).filter(
                NotificationLog.package_id.in_([normal_id, importado_id])
            ).delete(synchronize_session=False)
            conjunto = db.get(Conjunto, conjunto_test_id())
            conjunto.email_habilitado, conjunto.whatsapp_habilitado = flags
            db.commit()


def test_torre_opcional_y_etiquetas_configurables(client):
    _configurar(False, "Bloque", "Departamento")
    login(client, "admin1")
    cabecera = (
        "fecha_hora,destinatario,usuario,nombres,apellidos,departamento,"
        "descripcion,guia,recibido_por,estado,celular,marca_unica"
    )
    contenido = _csv(
        [
            _fila_sin_torre(
                usuario="residente1", nombres="", apellidos="",
                apartamento="101", descripcion="CSV244 sin torre residente",
            ),
            _fila_sin_torre(
                destinatario="tercero", usuario="", nombres="Sin", apellidos="Torre",
                apartamento="A1", descripcion="CSV244 sin torre tercero",
            ),
        ],
        cabecera=cabecera,
    )
    r = _importar(client, contenido)
    assert r.status_code == 200 and r.json()["creados"] == 2, r.text
    with SessionLocal() as db:
        p = db.query(Package).filter(Package.description == "CSV244 sin torre residente").one()
        assert p.tower is None and p.apartment == "101"
        p2 = db.query(Package).filter(Package.description == "CSV244 sin torre tercero").one()
        assert p2.tower is None and p2.apartment == "A1"

    _configurar(True, "Bloque", "Departamento")
    cabecera2 = (
        "fecha_hora,destinatario,usuario,nombres,apellidos,bloque,departamento,"
        "descripcion,guia,recibido_por,estado,celular,marca_unica"
    )
    contenido2 = _csv(
        [
            _fila(
                destinatario="tercero", usuario="", nombres="Con", apellidos="Torre",
                torre="B", apartamento="A1", descripcion="CSV244 con torre etiqueta",
            )
        ],
        cabecera=cabecera2,
    )
    r = _importar(client, contenido2)
    assert r.status_code == 200 and r.json()["creados"] == 1, r.text
    with SessionLocal() as db:
        p = db.query(Package).filter(Package.description == "CSV244 con torre etiqueta").one()
        assert p.tower == "B" and p.apartment == "A1"


def test_idempotencia_archivo_guia_y_marca(client):
    login(client, "admin1")
    contenido = _csv(
        [
            _fila(descripcion="CSV244 idem residente", marca_unica="M-1"),
            _fila(
                destinatario="tercero", usuario="", nombres="Guia", apellidos="Unica",
                torre="2", apartamento="202", descripcion="CSV244 idem guia",
                guia="GUID-1", recibido_por="CSV244 Guarda",
            ),
        ]
    )
    r = _importar(client, contenido, "paquetes244_idem.csv")
    assert r.status_code == 200 and r.json()["creados"] == 2, r.text
    with SessionLocal() as db:
        assert len(_paquetes_prefijo(db, "CSV244 idem")) == 2

    r = _importar(client, contenido, "paquetes244_idem.csv")
    assert r.status_code == 200 and r.json()["creados"] == 0, r.text
    assert r.json()["duplicados"] == 2
    assert len(r.json()["errores"]) == 0
    with SessionLocal() as db:
        assert len(_paquetes_prefijo(db, "CSV244 idem")) == 2

    # La misma marca única con otro contenido tampoco duplica.
    r = _importar(
        client,
        _csv([_fila(descripcion="CSV244 idem marca repetida", marca_unica="M-1")]),
        "paquetes244_idem2.csv",
    )
    assert r.json()["creados"] == 0 and r.json()["duplicados"] == 1
    assert "marca única" in r.json()["filas"][0]["motivo"]

    # La marca se compara sin mayúsculas, tildes ni espacios repetidos.
    r = _importar(
        client,
        _csv([_fila(descripcion="CSV244 idem marca normalizada", marca_unica="  m-1  ")]),
        "paquetes244_idem_norm.csv",
    )
    assert r.json()["creados"] == 0 and r.json()["duplicados"] == 1

    # Otra fila con la misma guía tampoco duplica.
    r = _importar(
        client,
        _csv(
            [
                _fila(
                    destinatario="tercero", usuario="", nombres="Otra", apellidos="Guia",
                    torre="2", apartamento="202", descripcion="CSV244 idem guia repetida",
                    guia="GUID-1", recibido_por="CSV244 Guarda",
                )
            ]
        ),
        "paquetes244_idem3.csv",
    )
    assert r.json()["creados"] == 0 and r.json()["duplicados"] == 1
    assert "GUID-1" in r.json()["filas"][0]["motivo"]

    # Mismo contenido sin marca ni guía, en otro archivo: hash determinista.
    sin_marca = _csv(
        [
            _fila(
                descripcion="CSV244 idem hash", guia="", marca_unica="1",
            )
        ]
    )
    r1 = _importar(client, sin_marca, "paquetes244_hash1.csv")
    assert r1.json()["creados"] == 1
    # cambiar solo la marca única cambia la clave; para probar el hash se omite.
    auto = _csv([_fila(descripcion="CSV244 idem auto", fecha="2026-01-16 08:00")])
    r1 = _importar(client, auto, "paquetes244_auto1.csv")
    r2 = _importar(client, auto, "paquetes244_auto2.csv")
    assert r1.json()["creados"] == 1
    assert r2.json()["creados"] == 0 and r2.json()["duplicados"] == 1
    assert "fila ya se importó" in r2.json()["filas"][0]["motivo"]

    # Duplicados dentro del mismo archivo: se crea solo el primero.
    repetida = _csv(
        [
            _fila(descripcion="CSV244 idem repetida", fecha="2026-01-17 09:00"),
            _fila(descripcion="CSV244 idem repetida", fecha="2026-01-17 09:00"),
        ]
    )
    r = _importar(client, repetida)
    assert r.json()["creados"] == 1 and r.json()["duplicados"] == 1

    # Una guía ya registrada en línea antes de la caída también bloquea.
    with SessionLocal() as db:
        p = Package(
            conjunto_id=conjunto_test_id(),
            uuid=str(uuid4()),
            short_code=_codigo_unico(db, Package),
            resident_id=_residente_id("residente1"),
            description="CSV244 online existente",
            numero_guia="GUID-ONLINE",
            status="en_porteria",
            tower="1",
            apartment="101",
            recibido_por="CSV244 Guarda",
        )
        db.add(p)
        db.commit()
    r = _importar(
        client,
        _csv(
            [
                _fila(
                    descripcion="CSV244 intenta guia online", guia="guid-online",
                    marca_unica="ONLINE-1",
                )
            ]
        ),
    )
    assert r.json()["creados"] == 0 and r.json()["duplicados"] == 1
    assert "GUID-ONLINE" in r.json()["filas"][0]["motivo"]
    with SessionLocal() as db:
        assert len(_paquetes_prefijo(db, "CSV244")) == 6


def test_reconoce_marca_legada_de_contingencia(client):
    login(client, "admin1")
    contenido = _csv(
        [_fila(descripcion="CSV244 marca legada", marca_unica="LEG-263")]
    )
    r = _importar(client, contenido, "paquetes244_legado.csv")
    assert r.status_code == 200 and r.json()["creados"] == 1, r.text
    with SessionLocal() as db:
        p = db.query(Package).filter(Package.description == "CSV244 marca legada").one()
        p.clave_contingencia = "marca:leg-263"
        db.commit()
    r = _importar(client, contenido, "paquetes244_legado.csv")
    assert r.status_code == 200, r.text
    assert r.json()["creados"] == 0
    assert r.json()["duplicados"] == 1


def test_fecha_limite_local_no_se_rechaza_por_el_cambio_a_utc(client):
    login(client, "admin1")
    contenido = _csv(
        [
            _fila(
                fecha="2000-01-01 00:30", descripcion="CSV244 fecha limite inicio",
                marca_unica="FL-1",
            ),
            _fila(
                fecha="2100-12-31 23:30", descripcion="CSV244 fecha limite fin",
                marca_unica="FL-2",
            ),
        ]
    )
    r = _preview(client, contenido, "paquetes244_fechas.csv")
    assert r.status_code == 200, r.text
    filas = r.json()["filas"]
    assert filas[0]["estado"] == "crear"
    assert filas[1]["estado"] == "error"
    assert "futuro" in filas[1]["motivo"]
    assert "Fecha y hora inválida" not in filas[1]["motivo"]
    r = _importar(client, contenido, "paquetes244_fechas.csv")
    assert r.status_code == 200 and r.json()["creados"] == 1, r.text
    with SessionLocal() as db:
        p1 = db.query(Package).filter(Package.description == "CSV244 fecha limite inicio").one()
        assert p1.created_at == datetime(2000, 1, 1, 5, 30)
        assert db.query(Package).filter(Package.description == "CSV244 fecha limite fin").count() == 0


def test_fecha_iso_con_zona_y_sin_zona(client):
    login(client, "admin1")
    contenido = _csv(
        [
            _fila(
                fecha="2026-01-15T10:30", descripcion="CSV244 iso sin zona",
                marca_unica="ISO-1",
            ),
            _fila(
                fecha="2026-01-15T10:30-05:00", descripcion="CSV244 iso con zona",
                marca_unica="ISO-2",
            ),
        ]
    )
    r = _importar(client, contenido, "paquetes244_iso.csv")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["creados"] == 1 and j["rechazados"] == 1
    assert "Fecha y hora inválida" in j["filas"][0]["motivo"]
    with SessionLocal() as db:
        p = db.query(Package).filter(Package.description == "CSV244 iso con zona").one()
        assert p.created_at == datetime(2026, 1, 15, 15, 30)
        assert db.query(Package).filter(Package.description == "CSV244 iso sin zona").count() == 0


def test_guia_de_paquete_entregado_se_puede_reutilizar(client):
    with SessionLocal() as db:
        existente = Package(
            conjunto_id=conjunto_test_id(),
            uuid=str(uuid4()),
            short_code=_codigo_unico(db, Package),
            resident_id=_residente_id("residente1"),
            description="CSV244 entregado existente",
            numero_guia="GUID-VIEJA",
            status="entregado",
            tower="1",
            apartment="101",
            recibido_por="CSV244 Guarda",
        )
        db.add(existente)
        db.commit()
    login(client, "admin1")
    r = _importar(
        client,
        _csv(
            [
                _fila(
                    descripcion="CSV244 guia reutilizada", guia="GUID-VIEJA",
                    marca_unica="REUSE-1",
                )
            ]
        ),
        "paquetes244_reuse.csv",
    )
    assert r.status_code == 200 and r.json()["creados"] == 1, r.text
    with SessionLocal() as db:
        assert db.query(Package).filter(Package.numero_guia == "GUID-VIEJA").count() == 2


def test_fallo_al_registrar_edicion_revierte_el_lote(client, monkeypatch):
    from app.routers import api as api_mod

    login(client, "admin1")

    def fallar(*args, **kwargs):
        raise RuntimeError("fallo simulado de edicion")

    monkeypatch.setattr(api_mod, "_registrar_edicion", fallar)
    contenido = _csv(
        [
            _fila(descripcion="CSV244 rollback 1"),
            _fila(descripcion="CSV244 rollback 2", marca_unica="RB-2"),
        ]
    )
    with pytest.raises(RuntimeError):
        _importar(client, contenido, "paquetes244_rollback.csv")
    with SessionLocal() as db:
        assert len(_paquetes_prefijo(db, "CSV244 rollback")) == 0


def test_colision_de_codigo_corto_no_aborta_la_importacion(client, monkeypatch):
    from app.routers import api as api_mod

    with SessionLocal() as db:
        existente = Package(
            conjunto_id=conjunto_test_id(),
            uuid=str(uuid4()),
            short_code="CSV244",
            resident_id=_residente_id("residente1"),
            description="CSV244 codigo corto ocupado",
            status="en_porteria",
            tower="1",
            apartment="101",
            recibido_por="CSV244 Guarda",
        )
        db.add(existente)
        db.commit()
    monkeypatch.setattr(api_mod, "_codigo_unico", lambda db, modelo: "CSV244")
    login(client, "admin1")
    r = _importar(
        client,
        _csv(
            [
                _fila(descripcion="CSV244 colision 1", marca_unica="COL-1"),
                _fila(descripcion="CSV244 colision 2", marca_unica="COL-2"),
            ]
        ),
        "paquetes244_colision.csv",
    )
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["creados"] == 0 and j["rechazados"] == 2
    assert all("conflicto de datos" in fila["motivo"] for fila in j["filas"])
    with SessionLocal() as db:
        assert len(_paquetes_prefijo(db, "CSV244 colision")) == 0
        log = (
            db.query(EditLog)
            .filter(EditLog.entity_type == "csv", EditLog.entity_uuid.like("paquetes244_colision%"))
            .one()
        )
        assert "filas rechazadas: 2" in log.cambios


def test_estado_entregado_devuelto_o_cancelado_se_rechaza(client):
    login(client, "admin1")
    contenido = _csv(
        [
            _fila(descripcion="CSV244 estado entregado", estado="entregado"),
            _fila(descripcion="CSV244 estado devuelto", estado="devuelto"),
            _fila(descripcion="CSV244 estado cancelado", estado="cancelado"),
            _fila(descripcion="CSV244 estado porteria", estado="en_porteria"),
            _fila(descripcion="CSV244 estado vacio", estado=""),
        ]
    )
    r = _importar(client, contenido)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["creados"] == 2
    assert j["rechazados"] == 3
    assert all("Estado no importable" in fila["motivo"] for fila in j["filas"][:3])
    with SessionLocal() as db:
        paquetes_estado = _paquetes_prefijo(db, "CSV244 estado")
        descripciones = {p.description for p in paquetes_estado}
        assert descripciones == {"CSV244 estado porteria", "CSV244 estado vacio"}
        assert all(p.status == "en_porteria" for p in paquetes_estado)


def test_limites_archivo_vacio_enorme_filas_y_encabezado(client):
    login(client, "admin1")
    r = _preview(client, b"")
    assert r.status_code == 400 and "vacío" in r.json()["detail"]

    r = _preview(client, (CABECERA + "\n").encode("utf-8"))
    assert r.status_code == 400 and "vacío" in r.json()["detail"]

    r = _preview(client, b"x" * 1_000_001)
    assert r.status_code == 400 and "1 MB" in r.json()["detail"]

    r = _preview(client, b"\xff\xfe\x00")
    assert r.status_code == 400 and "UTF-8" in r.json()["detail"]

    r = _preview(
        client,
        _csv([_fila(descripcion="CSV244 columna")], cabecera=CABECERA + ",extra"),
    )
    assert r.status_code == 400 and "desconocida" in r.json()["detail"]

    r = _preview(
        client,
        _csv(
            [_fila(descripcion="CSV244 faltante")],
            cabecera="fecha_hora,destinatario,usuario,nombres,apellidos,torre,apartamento,descripcion,guia,estado,celular,marca_unica",
        ),
    )
    assert r.status_code == 400 and "recibido_por" in r.json()["detail"]

    filas = [_fila(descripcion=f"CSV244 fila {i}") for i in range(1001)]
    r = _preview(client, _csv(filas))
    assert r.status_code == 400 and "1000" in r.json()["detail"]

    filas = [_fila(descripcion=f"CSV244 limite {i}") for i in range(1000)]
    r = _preview(client, _csv(filas))
    assert r.status_code == 200 and r.json()["resumen"]["total"] == 1000

    with SessionLocal() as db:
        assert len(_paquetes_prefijo(db, "CSV244")) == 0


def test_control_ediciones_referencia_sin_contenido_sensible(client):
    login(client, "admin1")
    contenido = _csv(
        [
            _fila(descripcion="CSV244 secreto descripcion", marca_unica="ED-1"),
            _fila(descripcion="CSV244 secreto duplicado", marca_unica="ED-1"),
            _fila(descripcion="CSV244 error", fecha="fecha mala"),
        ]
    )
    nombre = "paquetes244_control.csv"
    r = _preview(client, contenido, nombre)
    assert r.status_code == 200
    with SessionLocal() as db:
        assert db.query(EditLog).filter(EditLog.entity_type == "csv").count() == 0

    r = _importar(client, contenido, nombre)
    assert r.status_code == 200 and r.json()["creados"] == 1
    with SessionLocal() as db:
        log = (
            db.query(EditLog)
            .filter(EditLog.entity_type == "csv")
            .order_by(EditLog.id.desc())
            .first()
        )
        assert log is not None
        assert log.editor.username == "admin1"
        assert log.conjunto_id == conjunto_test_id()
        assert log.entity_uuid.startswith(nombre)
        assert len(log.entity_uuid) <= 80
        assert "filas creadas: 1" in log.cambios
        assert "filas duplicadas: 1" in log.cambios
        assert "filas rechazadas: 1" in log.cambios
        assert "CSV244 secreto descripcion" not in log.cambios
        assert "CSV244 secreto duplicado" not in log.cambios
        assert log.entity_uuid in client.get("/admin/historial").text
        assert "Importación CSV de paquetes:" in client.get("/admin/historial").text


def test_importado_aparece_en_historial_y_se_entrega_normal(client):
    login(client, "admin1")
    contenido = _csv(
        [_fila(descripcion="CSV244 entrega normal", marca_unica="ENT-1")]
    )
    r = _importar(client, contenido)
    assert r.status_code == 200 and r.json()["creados"] == 1
    with SessionLocal() as db:
        p = db.query(Package).filter(Package.description == "CSV244 entrega normal").one()
        uuid_pkg = p.uuid
        short_code = p.short_code

    page = client.get("/admin/historial?tipo=paquetes&q=CSV244+entrega+normal").text
    assert "CSV244 entrega normal" in page
    assert short_code in page

    login(client, "residente1")
    mine = client.get("/api/packages/mine").json()
    assert any(p["uuid"] == uuid_pkg and p["status"] == "en_porteria" for p in mine["packages"])

    login(client, "guarda1")
    r = client.post(f"/api/packages/{uuid_pkg}/entregar", json={})
    assert r.status_code == 200, r.text
    assert r.json()["package"]["status"] == "entregado"
    login(client, "residente1")
    r = client.post(f"/api/packages/{uuid_pkg}/confirmar")
    assert r.status_code == 200 and r.json()["package"]["status"] == "confirmado"


def test_aislamiento_por_conjunto_y_admin_de_otro_conjunto(client):
    codigo = f"csv244c{uuid4().hex[:6]}"
    username = f"{PREFIJO_USUARIO}admin2"
    with SessionLocal() as db:
        org = Organization(name=f"Org {codigo}")
        conjunto = Conjunto(name=f"Conjunto {codigo}", code=codigo, organization=org)
        db.add_all([org, conjunto])
        db.commit()
        db.add(
            User(
                username=username,
                password_hash=hash_password("clave123"),
                nombres="Admin",
                apellidos="Otro",
                role="admin",
                conjunto_id=conjunto.id,
                active=True,
            )
        )
        db.commit()
        conjunto2_id = conjunto.id
        org_id = org.id

    try:
        login(client, username, conjunto=codigo)
        contenido = _csv(
            [
                _fila(
                    usuario="residente1", nombres="", apellidos="", torre="1",
                    apartamento="101", descripcion="CSV244 otro conjunto",
                ),
                _fila(
                    destinatario="tercero", usuario="", nombres="Aislado", apellidos="Uno",
                    torre="1", apartamento="101", descripcion="CSV244 tercero otro conjunto",
                ),
            ]
        )
        r = _importar(client, contenido, "paquetes244_otro.csv")
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["creados"] == 1
        assert j["rechazados"] == 1
        assert "No existe un residente activo" in j["errores"][0]
        with SessionLocal() as db:
            p = db.query(Package).filter(Package.description == "CSV244 tercero otro conjunto").one()
            assert p.conjunto_id == conjunto2_id
            assert p.resident_id == _residente_id(username)
            assert db.query(Package).filter(Package.description == "CSV244 otro conjunto").count() == 0

        login(client, "admin1")
        pagina = client.get("/admin/historial?tipo=paquetes&q=CSV244+tercero+otro+conjunto").text
        seccion_paquetes = pagina.split(
            'id="historial-paquetes-titulo">Paquetes</h2>', 1
        )[1].split('id="historial-ediciones-titulo">Control de ediciones</h2>', 1)[0]
        assert "CSV244 tercero otro conjunto" not in seccion_paquetes
        assert "Sin paquetes que coincidan" in seccion_paquetes
    finally:
        login(client, "admin1")
        with SessionLocal() as db:
            paquetes = db.query(Package).filter(Package.conjunto_id == conjunto2_id).all()
            ids = [p.id for p in paquetes]
            if ids:
                db.query(NotificationLog).filter(NotificationLog.package_id.in_(ids)).delete(
                    synchronize_session=False
                )
                db.query(Package).filter(Package.id.in_(ids)).delete(synchronize_session=False)
            db.query(EditLog).filter(EditLog.entity_uuid.like("paquetes244%")).delete(
                synchronize_session=False
            )
            db.query(User).filter(User.username == username).delete(synchronize_session=False)
            db.query(Conjunto).filter(Conjunto.id == conjunto2_id).delete(synchronize_session=False)
            db.query(Organization).filter(Organization.id == org_id).delete(synchronize_session=False)
            db.commit()


def test_migracion_columnas_e_indice_idempotente(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'vie-paquetes-csv.db'}")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE packages (id INTEGER PRIMARY KEY, conjunto_id INTEGER, "
            "status VARCHAR(20), numero_guia VARCHAR(40))"
        )
        conn.exec_driver_sql(
            "INSERT INTO packages (conjunto_id, status) VALUES (1, 'en_porteria')"
        )
    monkeypatch.setattr(main_mod, "engine", engine)
    try:
        main_mod._agregar_columnas_contingencia_paquetes()
        main_mod._agregar_columnas_contingencia_paquetes()
        columnas = {c["name"] for c in inspect(engine).get_columns("packages")}
        assert {"recibido_por", "clave_contingencia", "importado_contingencia"} <= columnas
        indices = {i["name"] for i in inspect(engine).get_indexes("packages")}
        assert "uq_packages_conjunto_clave_contingencia" in indices
        assert "uq_packages_contingencia_guia_porteria" in indices
        with engine.begin() as conn:
            fila = conn.execute(
                text(
                    "SELECT recibido_por, clave_contingencia, importado_contingencia "
                    "FROM packages WHERE id = 1"
                )
            ).one()
            assert fila[0] is None
            assert fila[1] is None
            assert fila[2] in (0, False)
            conn.exec_driver_sql(
                "INSERT INTO packages (conjunto_id, status, clave_contingencia) VALUES (1, 'en_porteria', 'm:K1')"
            )
            with pytest.raises(IntegrityError):
                conn.exec_driver_sql(
                    "INSERT INTO packages (conjunto_id, status, clave_contingencia) VALUES (1, 'en_porteria', 'm:K1')"
                )
    finally:
        engine.dispose()
