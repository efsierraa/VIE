"""Importación CSV de suscripciones y aviso de ventas (#346)."""

from __future__ import annotations

import io
import re
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from conftest import login

from app import suscripciones
from app.auth import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    Conjunto,
    EditLog,
    Invitation,
    Organization,
    PagoSuscripcion,
    SolicitudPagoManual,
    Suscripcion,
    User,
)
from app.suscripciones_csv import _celda_segura
from app.utils import utcnow

PREFIJO = "csv346_"
CABECERA = "conjunto,codigo,pais,precio,email_pago"
ORGS_TEST: set[int] = set()


def _fila(
    conjunto: str,
    codigo: str,
    *,
    pais: str = "",
    precio: str = "",
    email_pago: str = "",
) -> str:
    return ",".join([conjunto, codigo, pais, precio, email_pago])


def _csv(filas: list[str], cabecera: str = CABECERA, *, bom: bool = False) -> bytes:
    texto = cabecera + "\n" + "\n".join(filas) + "\n"
    return (("\ufeff" if bom else "") + texto).encode("utf-8")


def _enviar(
    client: TestClient,
    ruta: str,
    contenido: bytes,
    *,
    nombre: str = "suscripciones.csv",
    convertir: str | None = None,
    origin: str | None = "http://testserver",
    extra_headers: dict[str, str] | None = None,
    content_type: str = "text/csv",
):
    datos: dict[str, str] = {}
    if convertir is not None:
        datos["convertir_exentos"] = convertir
    headers = dict(extra_headers or {})
    if origin is not None:
        headers["Origin"] = origin
    return client.post(
        ruta,
        files={"file": (nombre, io.BytesIO(contenido), content_type)},
        data=datos,
        headers=headers,
    )


def _crear_superadmin(sufijo: str) -> tuple[str, str, int]:
    username = f"{PREFIJO}jefe{sufijo}"
    password = "SuperClave123"
    with SessionLocal() as db:
        usuario = User(
            username=username,
            password_hash=hash_password(password),
            nombres="Súper",
            apellidos="CSV",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add(usuario)
        db.commit()
        db.refresh(usuario)
        return username, password, usuario.id


def _crear_org(
    sufijo: str,
    *,
    nombre: str | None = None,
    admin_email: str | None = "fallback346@example.com",
    segundo_conjunto: bool = False,
) -> dict:
    with SessionLocal() as db:
        org = Organization(name=nombre or f"{PREFIJO}Org {sufijo}")
        db.add(org)
        db.flush()
        ORGS_TEST.add(org.id)
        conjunto = Conjunto(
            organization_id=org.id,
            name=f"Conjunto {sufijo}",
            code=f"c{sufijo}",
            pais="CO",
            active=True,
        )
        db.add(conjunto)
        db.flush()
        admin = None
        if admin_email is not None:
            admin = User(
                username=f"{PREFIJO}adm{sufijo}",
                password_hash=hash_password("clave123"),
                nombres="Admin",
                apellidos="CSV",
                role="admin",
                conjunto_id=conjunto.id,
                email=admin_email,
                active=True,
            )
            db.add(admin)
        segundo = None
        if segundo_conjunto:
            segundo = Conjunto(
                organization_id=org.id,
                name=f"Segundo {sufijo}",
                code=f"d{sufijo}",
                pais="CO",
                active=True,
            )
            db.add(segundo)
        db.flush()
        db.commit()
        return {
            "org_id": org.id,
            "org_nombre": org.name,
            "conjunto_id": conjunto.id,
            "code": conjunto.code,
            "admin_id": admin.id if admin else None,
            "admin_username": admin.username if admin else None,
            "segundo_id": segundo.id if segundo else None,
        }


def _crear_conjunto_exento(org_id: int, *, nombre: str, codigo: str) -> int:
    with SessionLocal() as db:
        conjunto = Conjunto(
            organization_id=org_id,
            name=nombre,
            code=codigo,
            pais="CO",
            active=True,
        )
        db.add(conjunto)
        db.commit()
        db.refresh(conjunto)
        return conjunto.id


def _crear_suscripcion(
    conjunto_id: int,
    *,
    token: str | None = None,
    estado: str = "pendiente",
    precio: int = 50000,
) -> int:
    with SessionLocal() as db:
        ahora = utcnow()
        suscripcion = Suscripcion(
            conjunto_id=conjunto_id,
            admin_id=None,
            estado=estado,
            proveedor="mercadopago",
            precio_cop=precio,
            moneda="COP",
            payer_email="pagador346@example.com",
            checkout_token=token or ("token-" + uuid4().hex + uuid4().hex),
            periodo_inicio=ahora - timedelta(days=2) if estado == "activa" else None,
            periodo_fin=ahora + timedelta(days=28) if estado == "activa" else None,
        )
        db.add(suscripcion)
        db.commit()
        db.refresh(suscripcion)
        return suscripcion.id


def _limpiar_restos() -> None:
    with SessionLocal() as db:
        ids = set(ORGS_TEST)
        for org in db.query(Organization).all():
            if org.id in ids or (org.name or "").startswith(PREFIJO):
                ids.add(org.id)
        for org_id in ids:
            conj_ids = [
                fila[0]
                for fila in db.query(Conjunto.id)
                .filter(Conjunto.organization_id == org_id)
                .all()
            ]
            if conj_ids:
                db.query(EditLog).filter(EditLog.conjunto_id.in_(conj_ids)).delete(
                    synchronize_session=False
                )
                sub_ids = [
                    fila[0]
                    for fila in db.query(Suscripcion.id)
                    .filter(Suscripcion.conjunto_id.in_(conj_ids))
                    .all()
                ]
                if sub_ids:
                    db.query(SolicitudPagoManual).filter(
                        SolicitudPagoManual.suscripcion_id.in_(sub_ids)
                    ).delete(synchronize_session=False)
                    db.query(PagoSuscripcion).filter(
                        PagoSuscripcion.suscripcion_id.in_(sub_ids)
                    ).delete(synchronize_session=False)
                    db.query(Suscripcion).filter(Suscripcion.id.in_(sub_ids)).delete(
                        synchronize_session=False
                    )
                user_ids = [
                    fila[0]
                    for fila in db.query(User.id)
                    .filter(User.conjunto_id.in_(conj_ids))
                    .all()
                ]
                if user_ids:
                    db.query(Invitation).filter(
                        Invitation.user_id.in_(user_ids)
                    ).delete(synchronize_session=False)
                    db.query(User).filter(User.id.in_(user_ids)).delete(
                        synchronize_session=False
                    )
                db.query(Conjunto).filter(Conjunto.id.in_(conj_ids)).delete(
                    synchronize_session=False
                )
            db.query(Organization).filter(Organization.id == org_id).delete(
                synchronize_session=False
            )
        restantes = [
            usuario
            for usuario in db.query(User).all()
            if (usuario.username or "").startswith(PREFIJO)
        ]
        if restantes:
            restantes_ids = [usuario.id for usuario in restantes]
            db.query(Invitation).filter(
                Invitation.user_id.in_(restantes_ids)
            ).delete(synchronize_session=False)
            db.query(User).filter(User.id.in_(restantes_ids)).delete(
                synchronize_session=False
            )
        db.commit()
    ORGS_TEST.clear()


@pytest.fixture(autouse=True)
def _limpiar_csv346():
    _limpiar_restos()
    yield
    _limpiar_restos()


@pytest.fixture
def config_original():
    with SessionLocal() as db:
        reg = suscripciones.obtener_config(db, crear=True)
        original = (
            reg.precio_cop,
            reg.limite_usuarios,
            reg.max_conjuntos_organizacion,
            reg.dias_gracia,
            reg.email_soporte,
            reg.pagos_habilitados,
            reg.prueba_habilitada,
            reg.prueba_dias,
            reg.prueba_limite_usuarios,
            reg.prueba_dias_aviso,
        )
    yield
    with SessionLocal() as db:
        reg = suscripciones.obtener_config(db, crear=True)
        (
            reg.precio_cop,
            reg.limite_usuarios,
            reg.max_conjuntos_organizacion,
            reg.dias_gracia,
            reg.email_soporte,
            reg.pagos_habilitados,
            reg.prueba_habilitada,
            reg.prueba_dias,
            reg.prueba_limite_usuarios,
            reg.prueba_dias_aviso,
        ) = original
        db.commit()


def _preview(client, org_id: int, contenido: bytes, **kwargs):
    return _enviar(
        client,
        f"/api/plataforma/organizaciones/{org_id}/suscripciones/csv/preview",
        contenido,
        **kwargs,
    )


def _importar(client, org_id: int, contenido: bytes, **kwargs):
    return _enviar(
        client,
        f"/api/plataforma/organizaciones/{org_id}/suscripciones/csv/importar",
        contenido,
        **kwargs,
    )


def test_permisos_origen_y_plantilla(client):
    sufijo = uuid4().hex[:8]
    super_user, super_pass, _super_id = _crear_superadmin(sufijo)
    org = _crear_org(sufijo)
    contenido = _csv(
        [_fila(f"Nuevo {sufijo}", f"n{sufijo}", email_pago="nuevo346@example.com")]
    )
    ruta_preview = (
        f"/api/plataforma/organizaciones/{org['org_id']}/suscripciones/csv/preview"
    )
    ruta_importar = (
        f"/api/plataforma/organizaciones/{org['org_id']}/suscripciones/csv/importar"
    )
    ruta_enlaces = (
        f"/api/plataforma/organizaciones/{org['org_id']}/suscripciones/enlaces"
    )
    ruta_csv = f"{ruta_enlaces}.csv"

    client.cookies.clear()
    assert _enviar(client, ruta_preview, contenido).status_code == 401
    assert _enviar(client, ruta_importar, contenido).status_code == 401
    assert client.get(ruta_enlaces).status_code == 401
    assert client.get(ruta_csv).status_code == 401
    anon_plantilla = client.get(
        "/plataforma/suscripciones/plantilla.csv", follow_redirects=False
    )
    assert anon_plantilla.status_code == 401
    assert anon_plantilla.headers["content-type"].startswith("application/json")

    for usuario in ("admin1", "guarda1"):
        login(client, usuario)
        assert _enviar(client, ruta_preview, contenido).status_code == 403
        assert _enviar(client, ruta_importar, contenido).status_code == 403
        assert client.get(ruta_enlaces).status_code == 403
        assert client.get(ruta_csv).status_code == 403
        assert (
            client.get("/plataforma/suscripciones/plantilla.csv").status_code == 403
        )

    plataforma = TestClient(app)
    login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)
    plantilla = plataforma.get("/plataforma/suscripciones/plantilla.csv")
    assert plantilla.status_code == 200
    assert plantilla.headers["content-type"].startswith("text/csv")
    assert "attachment" in plantilla.headers["content-disposition"]
    assert plantilla.content.decode("utf-8") == "\ufeff" + CABECERA + "\n"
    assert "marca" not in plantilla.content.decode("utf-8")

    # Origin ausente o cruzado rechaza el POST multipart.
    assert _enviar(plataforma, ruta_preview, contenido, origin=None).status_code == 403
    assert (
        _enviar(
            plataforma, ruta_preview, contenido, origin="https://example.invalid"
        ).status_code
        == 403
    )
    assert (
        _enviar(
            plataforma,
            ruta_preview,
            contenido,
            origin=None,
            extra_headers={"Sec-Fetch-Site": "cross-site"},
        ).status_code
        == 403
    )
    assert (
        plataforma.post(
            ruta_preview,
            files={"file": ("suscripciones.csv", io.BytesIO(contenido), "text/csv")},
        ).status_code
        == 403
    )

    assert (
        plataforma.get(
            ruta_enlaces, headers={"Origin": "https://example.invalid"}
        ).status_code
        == 403
    )
    assert _preview(plataforma, org["org_id"], contenido).status_code == 200
    assert (
        plataforma.get(ruta_enlaces, headers={"Origin": "http://testserver"}).status_code
        == 200
    )
    assert (
        plataforma.get(ruta_csv, headers={"Origin": "http://testserver"}).status_code
        == 200
    )
    r = _importar(plataforma, org["org_id"], contenido)
    assert r.status_code == 200, r.text
    assert r.json()["resumen"]["creados"] == 1


def test_preview_y_importacion_crean_conjuntos_activos_y_pendientes(client, config_original):
    sufijo = uuid4().hex[:8]
    super_user, super_pass, super_id = _crear_superadmin(sufijo)
    org = _crear_org(sufijo, admin_email="fallback346@example.com")
    with SessionLocal() as db:
        cfg = suscripciones.obtener_config(db, crear=True)
        cfg.precio_cop = 52000
        db.commit()
    plataforma = TestClient(app)
    login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)

    cabecera = " Conjunto , CODIGO ,pais,precio,email_pago "
    contenido = _csv(
        [
            f"Uno {sufijo},u1{sufijo}",
            _fila(
                f"Dos {sufijo}",
                f"u2{sufijo}",
                pais="MX",
                precio="77000",
                email_pago="pago346@example.com",
            ),
        ],
        cabecera=cabecera,
        bom=True,
    )
    vista = _preview(plataforma, org["org_id"], contenido)
    assert vista.status_code == 200, vista.text
    datos = vista.json()
    assert datos["puede_importar"] is True
    assert datos["resumen"] == {
        "total": 2,
        "crear": 2,
        "duplicados": 0,
        "exentos": 0,
        "errores": 0,
    }
    assert datos["filas"][0]["pais"] == "CO"
    assert datos["filas"][0]["precio"] == 52000
    assert datos["filas"][0]["email_pago"] == "fallback346@example.com"
    assert datos["filas"][1]["pais"] == "MX"
    assert datos["filas"][1]["precio"] == 77000
    assert datos["filas"][1]["email_pago"] == "pago346@example.com"
    with SessionLocal() as db:
        assert db.query(Conjunto).filter(Conjunto.organization_id == org["org_id"]).count() == 1

    r = _importar(plataforma, org["org_id"], contenido)
    assert r.status_code == 200, r.text
    resultado = r.json()
    assert resultado["resumen"]["creados"] == 2
    assert resultado["resumen"]["errores"] == 0
    assert len(resultado["enlaces"]) == 2
    assert all(
        item["enlace"].startswith("http://testserver/suscripcion/estado/")
        for item in resultado["enlaces"]
    )

    ids_nuevos: list[int] = []
    tokens: dict[int, str] = {}
    with SessionLocal() as db:
        conjuntos = (
            db.query(Conjunto)
            .filter(Conjunto.organization_id == org["org_id"])
            .order_by(Conjunto.id)
            .all()
        )
        assert len(conjuntos) == 3
        for conjunto in conjuntos[1:]:
            ids_nuevos.append(conjunto.id)
            assert conjunto.active is True
            suscripcion = (
                db.query(Suscripcion)
                .filter(Suscripcion.conjunto_id == conjunto.id)
                .one()
            )
            assert suscripcion.estado == "pendiente"
            assert suscripcion.moneda == "COP"
            assert suscripcion.admin_id is None
            assert len(suscripcion.checkout_token) >= 20
            assert suscripciones.acceso_permitido(conjunto) is False
            tokens[conjunto.id] = suscripcion.checkout_token
            if conjunto.code.startswith("u1"):
                assert suscripcion.precio_cop == 52000
                assert suscripcion.payer_email == "fallback346@example.com"
            else:
                assert suscripcion.precio_cop == 77000
                assert suscripcion.payer_email == "pago346@example.com"
            assert (
                db.query(User)
                .filter(User.conjunto_id == conjunto.id)
                .count()
                == 0
            )
        logs = (
            db.query(EditLog)
            .filter(
                EditLog.conjunto_id.in_(ids_nuevos),
                EditLog.entity_type == "conjunto",
            )
            .all()
        )
        assert len(logs) == 2
        for log in logs:
            assert log.editor_id == super_id
            assert "CSV" in log.cambios
            assert "pago346@example.com" not in log.cambios
            assert all(token not in log.cambios for token in tokens.values())

    # El enlace público existente responde para el token del conjunto nuevo.
    token_publico = next(iter(tokens.values()))
    assert client.get(f"/suscripcion/estado/{token_publico}").status_code == 200

    # Un conjunto activo permite creadmin después; el acceso sigue bloqueado
    # por la suscripción pendiente.
    nuevo_id = ids_nuevos[0]
    r = plataforma.post(
        f"/api/plataforma/conjuntos/{nuevo_id}/admins",
        json={
            "nombres": "Nuevo",
            "apellidos": "Admin",
            "username": f"adm{sufijo}n",
            "email": f"adm{sufijo}n@example.com",
        },
    )
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        conjunto = db.get(Conjunto, nuevo_id)
        assert suscripciones.acceso_permitido(conjunto) is False

    # Reimportar el mismo CSV es idempotente y no rota tokens.
    r2 = _importar(plataforma, org["org_id"], contenido)
    assert r2.status_code == 200, r2.text
    assert r2.json()["resumen"]["creados"] == 0
    assert r2.json()["resumen"]["duplicados"] == 2
    with SessionLocal() as db:
        assert db.query(Conjunto).filter(Conjunto.organization_id == org["org_id"]).count() == 3
        for conjunto_id, token in tokens.items():
            assert (
                db.query(Suscripcion)
                .filter(Suscripcion.conjunto_id == conjunto_id)
                .one()
                .checkout_token
                == token
            )
        assert (
            db.query(EditLog)
            .filter(EditLog.conjunto_id.in_(ids_nuevos), EditLog.entity_type == "conjunto")
            .count()
            == 2
        )


def test_duplicados_errores_atomicidad_y_exentos(client):
    sufijo = uuid4().hex[:8]
    super_user, super_pass, _super_id = _crear_superadmin(sufijo)
    org = _crear_org(sufijo)
    exento_id = _crear_conjunto_exento(
        org["org_id"], nombre=f"Exento {sufijo}", codigo=f"e{sufijo}"
    )
    con_sub_id = _crear_conjunto_exento(
        org["org_id"], nombre=f"ConSub {sufijo}", codigo=f"s{sufijo}"
    )
    sub_id = _crear_suscripcion(con_sub_id, token=f"token-{sufijo}-" + "x" * 20)
    otra_org = _crear_org(f"{sufijo}o", admin_email=None)
    _crear_conjunto_exento(
        otra_org["org_id"], nombre=f"Ajena {sufijo}", codigo=f"o{sufijo}"
    )
    plataforma = TestClient(app)
    login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)

    filas_exento = [
        _fila(f"Exento {sufijo}", f"e{sufijo}"),
        _fila(f"ConSub {sufijo}", f"s{sufijo}"),
    ]
    vista = _preview(plataforma, org["org_id"], _csv(filas_exento))
    assert vista.status_code == 200, vista.text
    datos = vista.json()
    assert datos["resumen"]["exentos"] == 1
    assert datos["resumen"]["duplicados"] == 1
    assert datos["resumen"]["errores"] == 0
    assert datos["puede_importar"] is True
    assert datos["filas"][0]["estado"] == "exento"
    assert "exento" in datos["filas"][0]["motivo"].lower()
    assert datos["filas"][0]["convertira"] is False
    assert datos["filas"][1]["estado"] == "duplicado"
    assert datos["filas"][1]["enlace"].endswith(
        f"/suscripcion/estado/token-{sufijo}-" + "x" * 20
    )
    vista_convertir = _preview(
        plataforma, org["org_id"], _csv(filas_exento), convertir="true"
    )
    assert vista_convertir.status_code == 200
    assert vista_convertir.json()["filas"][0]["estado"] == "exento"
    assert vista_convertir.json()["filas"][0]["convertira"] is True

    # Errores de coincidencias y duplicados dentro del CSV.
    filas_error = [
        _fila(f"Ajena {sufijo}", f"o{sufijo}"),  # código de otra organización
        _fila(f"Otro Nombre {sufijo}", f"s{sufijo}"),  # código con nombre distinto
        _fila(f"Exento {sufijo}", f"n{sufijo}"),  # mismo nombre, otro código
        _fila(f"Repetido {sufijo}", f"r{sufijo}"),
        _fila(f"Repetido {sufijo}", f"q{sufijo}"),  # nombre repetido en CSV
        _fila(f"Otra {sufijo}", f"r{sufijo}"),  # código repetido en CSV
    ]
    vista_error = _preview(plataforma, org["org_id"], _csv(filas_error))
    assert vista_error.status_code == 200, vista_error.text
    errores = vista_error.json()["filas"]
    assert [fila["estado"] for fila in errores] == [
        "error",
        "error",
        "error",
        "crear",
        "error",
        "error",
    ]
    assert "otra organización" in errores[0]["motivo"].lower()
    assert "ya existe" in errores[1]["motivo"].lower()
    assert "ya existe" in errores[2]["motivo"].lower()
    assert vista_error.json()["puede_importar"] is False

    # Importar con cualquier error no crea nada.
    contenido_con_error = _csv(
        [
            _fila(f"Valido {sufijo}", f"v{sufijo}"),
            _fila(f"Precio Malo {sufijo}", f"pm{sufijo}", precio="0"),
        ]
    )
    antes = None
    with SessionLocal() as db:
        antes = db.query(Conjunto).filter(Conjunto.organization_id == org["org_id"]).count()
    rechazada = _importar(plataforma, org["org_id"], contenido_con_error)
    assert rechazada.status_code == 400
    assert rechazada.json()["errores"]
    assert "línea" in rechazada.json()["errores"][0]
    with SessionLocal() as db:
        assert db.query(Conjunto).filter(Conjunto.organization_id == org["org_id"]).count() == antes
        assert (
            db.query(Conjunto)
            .filter(Conjunto.organization_id == org["org_id"], Conjunto.code == f"v{sufijo}")
            .first()
            is None
        )
        assert db.get(Suscripcion, sub_id).checkout_token == f"token-{sufijo}-" + "x" * 20

    # Sin opt-in explícito, la fila exenta se omite y conserva el acceso.
    contenido_omitir = _csv(
        [
            _fila(f"Exento {sufijo}", f"e{sufijo}"),
            _fila(f"Nuevo Sin Conv {sufijo}", f"n{sufijo}"),
        ]
    )
    r = _importar(plataforma, org["org_id"], contenido_omitir)
    assert r.status_code == 200, r.text
    resultado = r.json()
    assert resultado["resumen"]["omitidos"] == 1
    assert resultado["resumen"]["creados"] == 1
    assert resultado["filas"][0]["estado"] == "omitido"
    with SessionLocal() as db:
        exento = db.get(Conjunto, exento_id)
        assert exento.active is True
        assert db.query(Suscripcion).filter(Suscripcion.conjunto_id == exento_id).first() is None
        assert suscripciones.acceso_permitido(exento) is True
        assert (
            db.query(EditLog).filter(EditLog.conjunto_id == exento_id).count() == 0
        )


def test_convertir_exentos_es_explicito_y_bloquea_acceso(client):
    sufijo = uuid4().hex[:8]
    super_user, super_pass, _super_id = _crear_superadmin(sufijo)
    org = _crear_org(sufijo)
    exento_id = _crear_conjunto_exento(
        org["org_id"], nombre=f"Exento {sufijo}", codigo=f"e{sufijo}"
    )
    plataforma = TestClient(app)
    login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)
    contenido = _csv([_fila(f"Exento {sufijo}", f"e{sufijo}")])

    for valor in (None, "false", "0"):
        r = _importar(plataforma, org["org_id"], contenido, convertir=valor)
        assert r.status_code == 200, r.text
        assert r.json()["filas"][0]["estado"] == "omitido"
    with SessionLocal() as db:
        assert db.query(Suscripcion).filter(Suscripcion.conjunto_id == exento_id).first() is None

    r = _importar(plataforma, org["org_id"], contenido, convertir="true")
    assert r.status_code == 200, r.text
    assert r.json()["filas"][0]["estado"] == "convertido"
    with SessionLocal() as db:
        exento = db.get(Conjunto, exento_id)
        suscripcion = (
            db.query(Suscripcion).filter(Suscripcion.conjunto_id == exento_id).one()
        )
        assert exento.active is True
        assert suscripcion.estado == "pendiente"
        assert suscripcion.admin_id is None
        assert suscripcion.payer_email == "fallback346@example.com"
        assert suscripcion.precio_cop == suscripciones.config_lectura(db).precio_cop
        assert suscripciones.acceso_permitido(exento) is False
        log = (
            db.query(EditLog)
            .filter(EditLog.conjunto_id == exento_id, EditLog.entity_type == "conjunto")
            .one()
        )
        assert "exento" in log.cambios.lower()
        token = suscripcion.checkout_token

    r2 = _importar(plataforma, org["org_id"], contenido, convertir="true")
    assert r2.status_code == 200
    assert r2.json()["filas"][0]["estado"] == "duplicado"
    with SessionLocal() as db:
        assert (
            db.query(Suscripcion).filter(Suscripcion.conjunto_id == exento_id).one().checkout_token
            == token
        )
        assert db.query(EditLog).filter(EditLog.conjunto_id == exento_id).count() == 1


def test_validacion_csv_limites_y_fallo_guardar(client):
    sufijo = uuid4().hex[:8]
    super_user, super_pass, _super_id = _crear_superadmin(sufijo)
    org = _crear_org(sufijo, admin_email=None)
    plataforma = TestClient(app)
    login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)
    ruta = f"/api/plataforma/organizaciones/{org['org_id']}/suscripciones/csv/preview"

    def _400(contenido: bytes, nombre="suscripciones.csv", content_type="text/csv"):
        r = _enviar(
            plataforma,
            ruta,
            contenido,
            nombre=nombre,
            content_type=content_type,
        )
        assert r.status_code == 400, r.text
        datos = r.json()
        assert datos.get("ok") is False
        assert datos.get("errores")
        return r

    inexistente = _enviar(
        plataforma,
        "/api/plataforma/organizaciones/99999999/suscripciones/csv/preview",
        _csv([_fila(f"Sin Organización {sufijo}", f"no{sufijo}")]),
    )
    assert inexistente.status_code == 404, inexistente.text
    assert inexistente.json()["ok"] is False
    assert inexistente.json()["errores"]

    assert "Faltan" in _400(_csv([f"A {sufijo},c{sufijo}"], cabecera="conjunto,codigo,pais")).json()["detail"]
    assert "desconocida" in _400(
        _csv([f"A {sufijo},c{sufijo},,,"], cabecera=CABECERA + ",extra")
    ).json()["detail"].lower()
    assert "repetida" in _400(
        _csv([f"A {sufijo},c{sufijo},,,"], cabecera="conjunto,codigo,pais,precio,conjunto")
    ).json()["detail"].lower()
    assert _400(b"").json()["detail"]
    assert _400(_csv([], cabecera=CABECERA)).json()["detail"]
    assert _400(b"\xff\xfe\x00").json()["detail"]
    assert "CSV" in _400(
        b"a", nombre="suscripciones.txt", content_type="text/plain"
    ).json()["detail"]
    assert _400(b"x" * 1_000_001).status_code == 400
    assert _400(_csv(["x,abc,,,"] * 1001)).status_code == 400

    # Filas con columnas estructurales incorrectas y campos inválidos.
    filas_invalidas = [
        f"Demasiadas {sufijo},d{sufijo},CO,50000,,extra",
        f"Con nombre {sufijo},c1{sufijo},,,extra",
        f"A,c{sufijo},,,",
        f"Nombre Valido {sufijo},COD MAYUS,,,",
        f"Nombre Pais {sufijo},p{sufijo},ZZ,,",
        f"Nombre Precio {sufijo},pr{sufijo},,0,",
        f"Nombre Precio2 {sufijo},pr2{sufijo},,abc,",
        f"Nombre Mail {sufijo},m{sufijo},,,no-es-correo",
        f"Nombre Sin Correo {sufijo},sc{sufijo},,,",
    ]
    r = _preview(plataforma, org["org_id"], _csv(filas_invalidas))
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["puede_importar"] is False
    assert datos["resumen"]["errores"] == len(filas_invalidas)
    assert all(fila["estado"] == "error" for fila in datos["filas"])
    motivos = " · ".join(fila["motivo"] for fila in datos["filas"]).lower()
    assert "columnas" in motivos
    assert "caracteres" in motivos
    assert "código" in motivos
    assert "país" in motivos
    assert "precio" in motivos
    assert "email_pago" in motivos or "correo" in motivos

    rechazada = _importar(plataforma, org["org_id"], _csv(filas_invalidas))
    assert rechazada.status_code == 400
    with SessionLocal() as db:
        assert (
            db.query(Conjunto).filter(Conjunto.organization_id == org["org_id"]).count() == 1
        )

    # El tope absoluto de 1000 conjuntos rechaza el lote sin escribir.
    _crear_conjunto_exento(
        org["org_id"], nombre=f"Extra {sufijo}", codigo=f"x1{sufijo}"
    )
    _crear_conjunto_exento(
        org["org_id"], nombre=f"Extra Dos {sufijo}", codigo=f"x2{sufijo}"
    )
    filas_masivas = [
        _fila(f"Masivo {i} {sufijo}", f"m{i}{sufijo}", email_pago="masivo@example.com")
        for i in range(999)
    ]
    r = _preview(plataforma, org["org_id"], _csv(filas_masivas))
    assert r.status_code == 400
    assert "máximo absoluto" in r.json()["detail"].lower()
    r = _importar(plataforma, org["org_id"], _csv(filas_masivas))
    assert r.status_code == 400
    with SessionLocal() as db:
        assert (
            db.query(Conjunto).filter(Conjunto.organization_id == org["org_id"]).count() == 3
        )

    # Un fallo de transacción revierte todo el lote (IntegrityError simulada).
    org2 = _crear_org(f"{sufijo}b", admin_email="fallback346@example.com")
    contenido_ok = _csv(
        [
            _fila(f"Atomico Uno {sufijo}", f"a1{sufijo}"),
            _fila(f"Atomico Dos {sufijo}", f"a2{sufijo}"),
        ]
    )

    def fallar(*_args, **_kwargs):
        from sqlalchemy.exc import IntegrityError

        raise IntegrityError("insert", {}, Exception("forced"))

    import app.suscripciones_csv as modulo_csv

    original_token = modulo_csv.secrets.token_urlsafe
    modulo_csv.secrets.token_urlsafe = fallar
    try:
        r = _importar(plataforma, org2["org_id"], contenido_ok)
    finally:
        modulo_csv.secrets.token_urlsafe = original_token
    assert r.status_code == 400
    with SessionLocal() as db:
        conj_ids_org2 = [
            fila[0]
            for fila in db.query(Conjunto.id)
            .filter(Conjunto.organization_id == org2["org_id"])
            .all()
        ]
        assert len(conj_ids_org2) == 1
        assert (
            db.query(Suscripcion)
            .filter(Suscripcion.conjunto_id.in_(conj_ids_org2))
            .count()
            == 0
        )


def test_enlaces_json_csv_sin_corte_y_celdas_seguras(client):
    sufijo = uuid4().hex[:8]
    super_user, super_pass, _super_id = _crear_superadmin(sufijo)
    org = _crear_org(sufijo, nombre=f"=Org {sufijo}", admin_email=None)
    conjunto_principal = _crear_conjunto_exento(
        org["org_id"], nombre=f"+Conjunto {sufijo}", codigo=f"a{sufijo}"
    )
    _crear_suscripcion(
        conjunto_principal,
        token=f"token-{sufijo}-" + "y" * 20,
        estado="pendiente",
        precio=61000,
    )
    with SessionLocal() as db:
        for i in range(103):
            db.add(
                Conjunto(
                    organization_id=org["org_id"],
                    name=f"Conjunto {sufijo} {i:03d}",
                    code=f"b{sufijo}{i:03d}",
                    pais="CO",
                    active=True,
                )
            )
        db.commit()
    plataforma = TestClient(app)
    login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)
    ruta = f"/api/plataforma/organizaciones/{org['org_id']}/suscripciones/enlaces"

    r = plataforma.get(ruta, headers={"Origin": "http://testserver"})
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["total"] == 105
    assert len(datos["enlaces"]) == 105
    principal = next(item for item in datos["enlaces"] if item["conjunto_id"] == conjunto_principal)
    assert principal["estado"] == "pendiente"
    assert principal["precio_cop"] == 61000
    assert principal["enlace"].startswith("http://testserver/suscripcion/estado/")
    exento = next(item for item in datos["enlaces"] if item["estado"] == "exenta")
    assert exento["enlace"] is None
    assert "pagador346@example.com" not in r.text

    r = plataforma.get(ruta + ".csv", headers={"Origin": "http://testserver"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    assert r.content.startswith(b"\xef\xbb\xbf")
    texto = r.content.decode("utf-8").lstrip("\ufeff")
    lineas = texto.splitlines()
    assert len(lineas) == 106
    assert lineas[0] == "organizacion,conjunto,codigo,estado,precio,enlace"
    assert "'=Org" in texto
    assert "'+Conjunto" in texto
    assert "pagador346@example.com" not in texto
    assert f"/suscripcion/estado/token-{sufijo}-" in texto
    assert "61000" in texto

    for valor in ("=1+1", "+SUM(A1)", "-2", "@cmd", "  |cmd", "\t=1+1", "\r-2"):
        assert _celda_segura(valor) == "'" + valor


def test_ui_plataforma_tarjeta_csv_y_enlaces(client):
    sufijo = uuid4().hex[:8]
    super_user, super_pass, _super_id = _crear_superadmin(sufijo)
    org = _crear_org(sufijo)
    plataforma = TestClient(app)
    login(plataforma, super_user, password=super_pass, conjunto=CODIGO_PLATAFORMA)
    html = plataforma.get("/plataforma").text
    assert html.index('id="pagos-manuales"') < html.index('id="suscripciones-csv"')
    assert html.index('id="suscripciones-csv"') < html.index('id="suscripciones-config"')
    assert 'id="suscripciones-csv-form"' in html
    assert "/plataforma/suscripciones/plantilla.csv" in html
    assert 'accept=".csv,text/csv"' in html
    assert re.search(
        r'name="convertir_exentos"[^>]*value="1"[^>]*>', html
    ) is not None
    assert re.search(
        r'name="convertir_exentos"[^>]*checked', html
    ) is None
    assert re.search(
        r'id="suscripciones-csv-confirmar"[^>]*aria-describedby="suscripciones-csv-confirmar-ayuda"[^>]*disabled',
        html,
    ) is not None
    assert 'id="suscripciones-csv-confirmar-ayuda"' in html
    assert 'id="suscripciones-csv-tabla"' in html
    assert 'id="suscripciones-csv-enlaces-tabla"' in html
    assert 'id="suscripciones-csv-error" class="alert error" role="alert"' in html
    assert 'id="suscripciones-csv-estado"' in html and 'role="status"' in html
    assert 'data-suscripcion-csv-accion="enlaces-organizacion"' in html
    assert 'id="dialogo-enlaces-organizacion"' in html
    assert "suscripciones_csv.js" in html


def test_aviso_ventas_en_paginas_y_errores(client, config_original, monkeypatch):
    sufijo = uuid4().hex[:8]
    org = _crear_org(sufijo, segundo_conjunto=True)
    _crear_suscripcion(org["conjunto_id"], estado="activa", token="token-" + sufijo + "act")
    with SessionLocal() as db:
        cfg = suscripciones.obtener_config(db, crear=True)
        cfg.max_conjuntos_organizacion = 12
        cfg.pagos_habilitados = False
        db.commit()
    monkeypatch.delenv("VIE_VENTAS_EMAIL", raising=False)
    email = suscripciones.EMAIL_VENTAS_DEFECTO
    enlace = f"mailto:{email}"

    client.cookies.clear()
    venta = client.get("/suscribirse")
    assert venta.status_code == 200
    assert email in venta.text and enlace in venta.text
    assert "más de 12 conjuntos" in venta.text
    condiciones = client.get("/condiciones")
    assert condiciones.status_code == 200
    assert email in condiciones.text and enlace in condiciones.text
    assert "más de 12 conjuntos" in condiciones.text
    landing = client.get("/")
    assert landing.status_code == 200
    assert email in landing.text and enlace in landing.text
    acerca = client.get("/acerca")
    assert acerca.status_code == 200
    assert email in acerca.text and enlace in acerca.text

    admin = TestClient(app)
    login(admin, org["admin_username"], conjunto=org["code"])
    with SessionLocal() as db:
        cfg = suscripciones.obtener_config(db, crear=True)
        cfg.max_conjuntos_organizacion = 3
        db.commit()
    pagina = admin.get("/suscripcion")
    assert pagina.status_code == 200
    assert email in pagina.text and enlace in pagina.text
    assert "más de 3 conjuntos" in pagina.text

    with SessionLocal() as db:
        cfg = suscripciones.obtener_config(db, crear=True)
        cfg.max_conjuntos_organizacion = 2
        db.commit()
    pagina_tope = admin.get("/suscripcion")
    assert pagina_tope.status_code == 200
    assert "alcanzó el máximo de 2 conjuntos" in pagina_tope.text
    assert email in pagina_tope.text and enlace in pagina_tope.text
    assert "más de 2 conjuntos" in pagina_tope.text

    r = admin.post(
        "/suscripcion/organizacion/conjuntos",
        data={
            "conjunto": f"Tercero {sufijo}",
            "codigo": f"t{sufijo}",
            "pais": "CO",
            "accion": "manual",
        },
        headers={"Origin": "http://testserver"},
        follow_redirects=False,
    )
    assert r.status_code == 400
    assert "máximo de 2 conjuntos" in r.text
    assert email in r.text and enlace in r.text

    datos_alta = {
        "organizacion": f"Venta Org {sufijo}",
        "conjunto": f"Venta Conjunto {sufijo}",
        "codigo": f"v{sufijo}",
        "pais": "CO",
        "nombres": "Admin",
        "apellidos": "Venta",
        "username": f"v{sufijo}",
        "email": f"v{sufijo}@example.com",
        "password": "ClaveSegura123",
        "plan": "organizacion",
        "cantidad": "3",
        "accion": "manual",
    }
    r = client.post(
        "/suscribirse",
        data=datos_alta,
        headers={"Origin": "http://testserver"},
        follow_redirects=False,
    )
    assert r.status_code == 400
    assert "más de 2 conjuntos" in r.text
    assert email in r.text and enlace in r.text

    monkeypatch.setenv("VIE_VENTAS_EMAIL", "ventas.prueba@example.com")
    assert suscripciones.email_ventas() == "ventas.prueba@example.com"
    assert "ventas.prueba@example.com" in client.get("/suscribirse").text
    monkeypatch.setenv("VIE_VENTAS_EMAIL", "no-es-correo")
    assert suscripciones.email_ventas() == email
    assert email in client.get("/suscribirse").text

    client.cookies.set("vie_idioma", "en")
    english = client.get("/condiciones")
    assert english.status_code == 200
    assert "Need more than 2 communities?" in english.text
    assert enlace in english.text
    client.cookies.set("vie_idioma", "es")
