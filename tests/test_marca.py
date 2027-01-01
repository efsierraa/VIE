"""Marca visual por Organización y Conjunto (#341).

Cubre herencia Conjunto → Organización → VIE, autoridad superadmin/admin,
vista previa, validación y servido de logo, auditoría, reclamo público y
limpieza en la purga de prueba gratuita.
"""

import io
from uuid import uuid4

import pytest
from conftest import login
from PIL import Image

from app.auth import hash_password
from app.database import SessionLocal
from app.main import app, _agregar_marca_organizacion_conjunto
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    AuditoriaMarcaOrganizacion,
    Conjunto,
    EditLog,
    Invitation,
    MarcaLogo,
    Organization,
    Package,
    User,
)
from app.reclamo_paquete import token_de_paquete


def _png_bytes(size=(64, 32), mode="RGBA", color=(20, 80, 160, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, format="PNG")
    return buf.getvalue()


def _gif_animado() -> bytes:
    buf = io.BytesIO()
    a = Image.new("RGB", (8, 8), "red")
    b = Image.new("RGB", (8, 8), "blue")
    a.save(buf, format="GIF", save_all=True, append_images=[b], loop=0)
    return buf.getvalue()


@pytest.fixture
def entorno_marca():
    sufijo = uuid4().hex[:6]
    with SessionLocal() as db:
        org = Organization(name=f"Org Marca {sufijo}")
        db.add(org)
        db.flush()
        c1 = Conjunto(name=f"Conjunto Marca {sufijo}", code=f"m{sufijo}", organization_id=org.id)
        c2 = Conjunto(name=f"Conjunto Dos {sufijo}", code=f"n{sufijo}", organization_id=org.id)
        db.add_all([c1, c2])
        db.flush()
        admin1 = User(
            username=f"admin{sufijo}",
            password_hash=hash_password("clave123"),
            nombres="Admin",
            apellidos="Uno",
            role="admin",
            conjunto_id=c1.id,
            active=True,
        )
        admin2 = User(
            username=f"admin2{sufijo}",
            password_hash=hash_password("clave123"),
            nombres="Admin",
            apellidos="Dos",
            role="admin",
            conjunto_id=c2.id,
            active=True,
        )
        guarda = User(
            username=f"guarda{sufijo}",
            password_hash=hash_password("clave123"),
            nombres="Guarda",
            apellidos="Prueba",
            role="guarda",
            conjunto_id=c1.id,
            active=True,
        )
        residente = User(
            username=f"res{sufijo}",
            password_hash=hash_password("clave123"),
            nombres="Residente",
            apellidos="Prueba",
            role="residente",
            conjunto_id=c1.id,
            tower="1",
            apartment="101",
            active=True,
        )
        piscina = User(
            username=f"pis{sufijo}",
            password_hash=hash_password("clave123"),
            nombres="Piscina",
            apellidos="Prueba",
            role="piscina",
            conjunto_id=c1.id,
            active=True,
        )
        superadmin = User(
            username=f"super{sufijo}",
            password_hash=hash_password("clave123"),
            nombres="Super",
            apellidos="Prueba",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add_all([admin1, admin2, guarda, residente, piscina, superadmin])
        db.commit()
        datos = {
            "sufijo": sufijo,
            "org_id": org.id,
            "c1_id": c1.id,
            "c2_id": c2.id,
            "c1_code": c1.code,
            "c2_code": c2.code,
            "admin1": admin1.username,
            "admin2": admin2.username,
            "guarda": guarda.username,
            "residente": residente.username,
            "piscina": piscina.username,
            "superadmin": superadmin.username,
            "user_ids": [
                admin1.id,
                admin2.id,
                guarda.id,
                residente.id,
                piscina.id,
                superadmin.id,
            ],
        }
    yield datos
    with SessionLocal() as db:
        db.query(MarcaLogo).filter(
            MarcaLogo.conjunto_id.in_([datos["c1_id"], datos["c2_id"]])
        ).delete(synchronize_session=False)
        db.query(MarcaLogo).filter(
            MarcaLogo.organization_id == datos["org_id"]
        ).delete(synchronize_session=False)
        db.query(AuditoriaMarcaOrganizacion).filter(
            AuditoriaMarcaOrganizacion.organization_id == datos["org_id"]
        ).delete(synchronize_session=False)
        db.query(EditLog).filter(
            EditLog.conjunto_id.in_([datos["c1_id"], datos["c2_id"]])
        ).delete(synchronize_session=False)
        db.query(Invitation).filter(
            Invitation.user_id.in_(datos["user_ids"])
        ).delete(synchronize_session=False)
        db.query(Package).filter(
            Package.conjunto_id.in_([datos["c1_id"], datos["c2_id"]])
        ).delete(synchronize_session=False)
        db.query(User).filter(User.id.in_(datos["user_ids"])).delete(
            synchronize_session=False
        )
        db.query(Conjunto).filter(
            Conjunto.id.in_([datos["c1_id"], datos["c2_id"]])
        ).delete(synchronize_session=False)
        db.query(Organization).filter(Organization.id == datos["org_id"]).delete(
            synchronize_session=False
        )
        db.commit()


def _login_super(client, entorno):
    client.cookies.clear()
    login(client, entorno["superadmin"], conjunto=CODIGO_PLATAFORMA)


def _login_admin(client, entorno, admin="admin1"):
    client.cookies.clear()
    login(
        client,
        entorno[admin],
        conjunto=entorno["c1_code"] if admin == "admin1" else entorno["c2_code"],
    )


def test_paginas_muestran_tarjetas_y_previa(client, entorno_marca):
    _login_admin(client, entorno_marca)
    r = client.get("/admin")
    assert r.status_code == 200
    html = r.text
    assert 'id="marca-conjunto"' in html
    assert 'data-marca-form' in html
    assert 'data-endpoint="/api/admin/marca"' in html
    assert 'data-marca-previa' in html
    assert 'data-tema="vie"' in html
    assert "/static/js/marca.js" in html
    assert "Marca del conjunto" in html
    assert "Vista previa" in html

    cliente_plataforma = client.__class__(app)
    _login_super(cliente_plataforma, entorno_marca)
    org_id = entorno_marca["org_id"]
    r = cliente_plataforma.get(f"/plataforma/organizaciones/{org_id}")
    assert r.status_code == 200
    html = r.text
    assert f'id="marca-organizacion-{org_id}"' in html
    assert f'data-endpoint="/api/plataforma/organizaciones/{org_id}/marca"' in html
    assert "Marca de la organización" in html
    assert "/static/js/marca.js" in html


def test_base_organizacion_aplica_a_conjuntos_pasados_presentes_y_futuros(client, entorno_marca):
    _login_super(client, entorno_marca)
    r = client.post(
        f"/api/plataforma/organizaciones/{entorno_marca['org_id']}/marca",
        data={"tema": "petroleo"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["tema"] == "petroleo"
    html_plataforma = client.get(
        f"/plataforma/organizaciones/{entorno_marca['org_id']}"
    ).text
    assert "personalizado de la organización" in html_plataforma
    assert "Tema actual: Petróleo (heredado de la organización)" not in html_plataforma
    with SessionLocal() as db:
        org = db.get(Organization, entorno_marca["org_id"])
        assert org.tema == "petroleo"
        auditoria = (
            db.query(AuditoriaMarcaOrganizacion)
            .filter(AuditoriaMarcaOrganizacion.organization_id == org.id)
            .order_by(AuditoriaMarcaOrganizacion.id.desc())
            .first()
        )
        assert auditoria is not None
        assert auditoria.tema_nuevo == "petroleo"
        assert auditoria.actor_username == entorno_marca["superadmin"]
        from sqlalchemy import text

        valor_guardado = db.execute(
            text(
                "SELECT actor_username FROM auditoria_marca_organizacion "
                "WHERE organization_id = :org_id ORDER BY id DESC LIMIT 1"
            ),
            {"org_id": org.id},
        ).scalar()
        assert valor_guardado.startswith("enc:v1:")
        assert entorno_marca["superadmin"] not in valor_guardado

    for admin in ("admin1", "admin2"):
        _login_admin(client, entorno_marca, admin)
        html = client.get("/admin").text
        assert 'data-tema="petroleo"' in html
        assert '<meta name="theme-color" content="#00695c">' in html
        assert "Heredar de la organización (Petróleo)" in html

    # Un Conjunto nuevo (futuro) hereda la base vigente sin copia manual.
    nuevo_code = f"z{entorno_marca['sufijo']}"
    with SessionLocal() as db:
        nuevo = Conjunto(
            name=f"Conjunto Futuro {entorno_marca['sufijo']}",
            code=nuevo_code,
            organization_id=entorno_marca["org_id"],
        )
        db.add(nuevo)
        db.flush()
        usuario_nuevo = User(
            username=f"futuro{entorno_marca['sufijo']}",
            password_hash=hash_password("clave123"),
            nombres="Futuro",
            apellidos="Admin",
            role="admin",
            conjunto_id=nuevo.id,
            active=True,
        )
        db.add(usuario_nuevo)
        db.commit()
        nuevo_id = nuevo.id
        nuevo_usuario = usuario_nuevo.username
    try:
        client.cookies.clear()
        login(client, nuevo_usuario, conjunto=nuevo_code)
        html = client.get("/admin").text
        assert 'data-tema="petroleo"' in html
    finally:
        with SessionLocal() as db:
            db.query(EditLog).filter(EditLog.conjunto_id == nuevo_id).delete(
                synchronize_session=False
            )
            db.query(User).filter(User.conjunto_id == nuevo_id).delete(
                synchronize_session=False
            )
            db.query(Conjunto).filter(Conjunto.id == nuevo_id).delete(
                synchronize_session=False
            )
            db.commit()

    # Override del Conjunto: solo su propio Conjunto cambia.
    _login_admin(client, entorno_marca, "admin1")
    r = client.post("/api/admin/marca", data={"tema": "granate"})
    assert r.status_code == 200, r.text
    assert r.json()["tema"] == "granate"
    assert r.json()["tema_origen"] == "conjunto"
    with SessionLocal() as db:
        assert db.get(Conjunto, entorno_marca["c1_id"]).tema == "granate"
        assert db.get(Conjunto, entorno_marca["c2_id"]).tema is None
        edicion = (
            db.query(EditLog)
            .filter(EditLog.conjunto_id == entorno_marca["c1_id"])
            .order_by(EditLog.id.desc())
            .first()
        )
        assert edicion is not None
        assert edicion.entity_type == "conjunto"
        assert "tema:" in edicion.cambios
    _login_admin(client, entorno_marca, "admin2")
    assert 'data-tema="petroleo"' in client.get("/admin").text

    # Limpiar override vuelve a heredar la base de Organización.
    _login_admin(client, entorno_marca, "admin1")
    r = client.post("/api/admin/marca", data={"tema": "__heredar__"})
    assert r.status_code == 200, r.text
    assert r.json()["tema"] == "petroleo"
    assert r.json()["tema_origen"] == "organizacion"
    with SessionLocal() as db:
        assert db.get(Conjunto, entorno_marca["c1_id"]).tema is None
    assert 'data-tema="petroleo"' in client.get("/admin").text


def test_logo_organizacion_conjunto_previa_servido_y_quitado(client, entorno_marca):
    org_id = entorno_marca["org_id"]
    logo_org = _png_bytes((64, 32), "RGBA", (0, 100, 200, 180))
    _login_super(client, entorno_marca)
    r = client.post(
        f"/api/plataforma/organizaciones/{org_id}/marca",
        files={"archivo": ("logo.png", logo_org, "image/png")},
    )
    assert r.status_code == 200, r.text
    estado = r.json()
    sha_org = estado["logo_sha256"]
    assert sha_org
    assert f"/plataforma/organizaciones/{org_id}/logo?v={sha_org}" in estado["logo_url"]
    r = client.get(f"/plataforma/organizaciones/{org_id}/logo?v={sha_org}")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "immutable" in r.headers["cache-control"]
    with Image.open(io.BytesIO(r.content)) as img:
        assert img.mode == "RGBA"
        assert img.size == (64, 32)

    # El admin del Conjunto la hereda y puede tener su propio override.
    _login_admin(client, entorno_marca, "admin1")
    html = client.get("/admin").text
    assert f"/marca/logo?v={sha_org}" in html
    r = client.get(f"/marca/logo?v={sha_org}")
    assert r.status_code == 200
    with Image.open(io.BytesIO(r.content)) as img:
        assert img.mode == "RGBA"
        assert img.size == (64, 32)

    logo_conjunto = _png_bytes((1024, 256), "RGB", (200, 20, 40))
    r = client.post(
        "/api/admin/marca",
        files={"archivo": ("logo2.png", logo_conjunto, "image/png")},
    )
    assert r.status_code == 200, r.text
    sha_conjunto = r.json()["logo_sha256"]
    assert sha_conjunto != sha_org
    assert r.json()["logo_origen"] == "conjunto"
    r = client.get(f"/marca/logo?v={sha_conjunto}")
    assert r.status_code == 200
    with Image.open(io.BytesIO(r.content)) as img:
        assert img.mode == "RGB"
        assert img.size == (512, 128)
    assert client.get(f"/marca/logo?v={sha_org}").status_code == 404
    html = client.get("/admin").text
    assert f"/marca/logo/organizacion?v={sha_org}" in html
    assert "data-marca-previa-heredado" in html
    r = client.get(f"/marca/logo/organizacion?v={sha_org}")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    with Image.open(io.BytesIO(r.content)) as img:
        assert img.mode == "RGBA"
        assert img.size == (64, 32)
    assert client.__class__(app).get(f"/marca/logo/organizacion?v={sha_org}").status_code == 404

    # Quitar el override vuelve al logo de Organización.
    r = client.post("/api/admin/marca", data={"quitar_logo": "1"})
    assert r.status_code == 200, r.text
    assert r.json()["logo_sha256"] == sha_org
    assert r.json()["logo_origen"] == "organizacion"
    assert client.get(f"/marca/logo?v={sha_org}").status_code == 200
    with SessionLocal() as db:
        assert db.query(MarcaLogo).filter(MarcaLogo.conjunto_id == entorno_marca["c1_id"]).count() == 0
        assert db.query(MarcaLogo).filter(MarcaLogo.organization_id == org_id).count() == 1


def test_logo_rechaza_tipos_limites_y_origen(client, entorno_marca):
    _login_admin(client, entorno_marca, "admin1")
    casos = [
        ("mal.svg", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", "image/svg+xml"),
        ("mal.html", b"<html><script>alert(1)</script></html>", "text/html"),
        ("mal.gif", _gif_animado(), "image/gif"),
        ("enorme.png", b"x" * (2 * 1024 * 1024 + 1), "image/png"),
    ]
    for nombre, contenido, mime in casos:
        r = client.post(
            "/api/admin/marca",
            files={"archivo": (nombre, contenido, mime)},
        )
        assert r.status_code == 400, (nombre, r.text)

    grande = io.BytesIO()
    Image.new("L", (2500, 1700), 255).save(grande, format="PNG")
    r = client.post(
        "/api/admin/marca",
        files={"archivo": ("grande.png", grande.getvalue(), "image/png")},
    )
    assert r.status_code == 400, r.text

    r = client.post("/api/admin/marca", data={"tema": "no-existe"})
    assert r.status_code == 400
    assert client.post("/api/admin/marca", data={"tema": "azul"}).status_code == 200
    r = client.post(
        "/api/admin/marca",
        data={"quitar_logo": "1"},
        files={"archivo": ("logo.png", _png_bytes(), "image/png")},
    )
    assert r.status_code == 400

    r = client.post(
        "/api/admin/marca",
        data={"tema": "vie"},
        headers={"Origin": "https://evil.example"},
    )
    assert r.status_code == 403
    r = client.post(
        "/api/admin/marca",
        data={"tema": "vie"},
        headers={"Origin": "http://testserver"},
    )
    assert r.status_code == 200, r.text


def test_permisos_y_aislamiento_de_marca(client, entorno_marca):
    # Roles operativos no pueden escribir marca.
    for usuario in ("guarda", "residente", "piscina"):
        client.cookies.clear()
        login(client, entorno_marca[usuario], conjunto=entorno_marca["c1_code"])
        r = client.post("/api/admin/marca", data={"tema": "azul"})
        assert r.status_code == 403, (usuario, r.text)
        assert client.get("/admin").status_code == 403
        assert client.get(f"/marca/logo?v=x").status_code == 404

    # Admin no puede tocar la marca base de Organización.
    _login_admin(client, entorno_marca, "admin1")
    r = client.post(
        f"/api/plataforma/organizaciones/{entorno_marca['org_id']}/marca",
        data={"tema": "azul"},
    )
    assert r.status_code == 403

    # Superadmin no puede usar el endpoint del Conjunto.
    _login_super(client, entorno_marca)
    r = client.post("/api/admin/marca", data={"tema": "azul"})
    assert r.status_code == 403

    # El admin de otro Conjunto solo escribe el suyo.
    _login_admin(client, entorno_marca, "admin2")
    r = client.post("/api/admin/marca", data={"tema": "azul"})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        assert db.get(Conjunto, entorno_marca["c1_id"]).tema is None
        assert db.get(Conjunto, entorno_marca["c2_id"]).tema == "azul"


def test_reclamo_publico_hereda_marca_y_logo(client, entorno_marca):
    org_id = entorno_marca["org_id"]
    c1_id = entorno_marca["c1_id"]
    with SessionLocal() as db:
        db.get(Conjunto, c1_id).tema = "granate"
        db.get(Conjunto, c1_id).organization.tema = "azul"
        db.commit()
    _login_admin(client, entorno_marca, "admin1")
    r = client.post(
        "/api/admin/marca",
        files={"archivo": ("logo.png", _png_bytes(), "image/png")},
    )
    assert r.status_code == 200, r.text
    sha = r.json()["logo_sha256"]
    with SessionLocal() as db:
        residente = db.query(User).filter(User.username == entorno_marca["residente"]).first()
        paquete = Package(
            conjunto_id=c1_id,
            uuid=f"pkg-{uuid4().hex}",
            short_code=f"R{uuid4().hex[:6].upper()}",
            resident_id=residente.id,
            description="caja marca",
            status="en_porteria",
            tower="1",
            apartment="101",
        )
        db.add(paquete)
        db.commit()
        token = token_de_paquete(paquete)
    publico = client.__class__(app)
    r = publico.get(f"/reclamo/{token}")
    assert r.status_code == 200, r.text
    html = r.text
    assert 'data-tema="granate"' in html
    assert f"/reclamo/{token}/logo?v={sha}" in html
    r = publico.get(f"/reclamo/{token}/logo?v={sha}")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert "noindex" in r.headers.get("x-robots-tag", "")


def test_purga_datos_conjunto_limpia_su_logo_y_conserva_el_de_organizacion(
    client, entorno_marca
):
    org_id = entorno_marca["org_id"]
    _login_super(client, entorno_marca)
    r = client.post(
        f"/api/plataforma/organizaciones/{org_id}/marca",
        files={"archivo": ("org.png", _png_bytes(), "image/png")},
    )
    assert r.status_code == 200, r.text
    _login_admin(client, entorno_marca, "admin1")
    r = client.post(
        "/api/admin/marca",
        files={"archivo": ("conj.png", _png_bytes((32, 32)), "image/png")},
    )
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        from app.pruebas_gratuitas import _purgar_datos_de_conjuntos

        conteo, _ = _purgar_datos_de_conjuntos(
            db, [entorno_marca["c1_id"]], [], []
        )
        db.commit()
        assert conteo["marca_logos"] == 1
        assert (
            db.query(MarcaLogo)
            .filter(MarcaLogo.conjunto_id == entorno_marca["c1_id"])
            .count()
            == 0
        )
        assert (
            db.query(MarcaLogo).filter(MarcaLogo.organization_id == org_id).count()
            == 1
        )


def test_logo_mismo_hash_regenera_blob_si_falta(client, entorno_marca):
    _login_admin(client, entorno_marca, "admin1")
    contenido = _png_bytes()
    r = client.post(
        "/api/admin/marca",
        files={"archivo": ("logo.png", contenido, "image/png")},
    )
    assert r.status_code == 200, r.text
    sha = r.json()["logo_sha256"]
    with SessionLocal() as db:
        db.query(MarcaLogo).filter(MarcaLogo.conjunto_id == entorno_marca["c1_id"]).delete(
            synchronize_session=False
        )
        db.commit()
    r = client.post(
        "/api/admin/marca",
        files={"archivo": ("logo.png", contenido, "image/png")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["logo_sha256"] == sha
    with SessionLocal() as db:
        assert (
            db.query(MarcaLogo)
            .filter(MarcaLogo.conjunto_id == entorno_marca["c1_id"], MarcaLogo.sha256 == sha)
            .count()
            == 1
        )


def test_retencion_pagada_conserva_logo_y_desvincula_creador(client, entorno_marca):
    _login_admin(client, entorno_marca, "admin1")
    r = client.post(
        "/api/admin/marca",
        files={"archivo": ("logo.png", _png_bytes(), "image/png")},
    )
    assert r.status_code == 200, r.text
    sha = r.json()["logo_sha256"]
    with SessionLocal() as db:
        admin = db.query(User).filter(User.username == entorno_marca["admin1"]).one()
        auditoria = AuditoriaMarcaOrganizacion(
            organization_id=entorno_marca["org_id"],
            actor_id=admin.id,
            actor_username=admin.username,
            accion="tema",
            tema_nuevo="azul",
            detalle="tema: 'vie' → 'azul'",
        )
        db.add(auditoria)
        db.flush()
        auditoria_id = auditoria.id
        from app.retencion_suscripciones import _purgar_conjunto

        _purgar_conjunto(db, entorno_marca["c1_id"])
        db.commit()
        logo = (
            db.query(MarcaLogo)
            .filter(MarcaLogo.conjunto_id == entorno_marca["c1_id"])
            .one()
        )
        assert logo.sha256 == sha
        assert logo.creado_por_id is None
        assert db.get(Conjunto, entorno_marca["c1_id"]).logo_sha256 == sha
        auditoria = db.get(AuditoriaMarcaOrganizacion, auditoria_id)
        assert auditoria is not None
        assert auditoria.organization_id == entorno_marca["org_id"]
        assert auditoria.actor_id is None
        assert auditoria.actor_username == ""


def test_invitacion_publica_conserva_marca_vie_sin_logo_de_tenant():
    from types import SimpleNamespace

    from app.routers.web import _contexto_invitacion

    contexto = _contexto_invitacion(None, "token-de-prueba")
    assert contexto["marca"]["tema"] == "vie"
    assert contexto["marca"]["logo_url"] == ""
    inv = SimpleNamespace(
        user=SimpleNamespace(
            username="invitada",
            role="residente",
            conjunto=SimpleNamespace(name="Conjunto QA"),
        )
    )
    contexto_valido = _contexto_invitacion(inv, "token-de-prueba")
    assert contexto_valido["marca"]["tema"] == "vie"
    assert contexto_valido["marca"]["logo_url"] == ""
    assert contexto_valido["conjunto"] is inv.user.conjunto


def test_auditoria_marca_organizacion_en_migracion_pii():
    from app.main import _PII_TABLAS

    assert "auditoria_marca_organizacion" in _PII_TABLAS
    assert "actor_username" in _PII_TABLAS["auditoria_marca_organizacion"]["texto"]


def test_migracion_idempotente_y_columnas_nuevas():
    _agregar_marca_organizacion_conjunto()
    _agregar_marca_organizacion_conjunto()
    from sqlalchemy import inspect as sa_inspect

    from app.database import engine

    insp = sa_inspect(engine)
    for tabla in ("organizations", "conjuntos"):
        columnas = {c["name"] for c in insp.get_columns(tabla)}
        assert {"tema", "logo_sha256"} <= columnas
    tablas = set(insp.get_table_names())
    assert {"marca_logos", "auditoria_marca_organizacion"} <= tablas
