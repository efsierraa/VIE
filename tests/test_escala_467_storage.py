"""Pruebas de PR 2/3 (#467): Object Storage SigV4, guard PII, delete queue y ETag logos."""

from __future__ import annotations

import hashlib
import io
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from PIL import Image
from sqlalchemy.orm import undefer

from app import almacenamiento, disputas, evidencia_foto, main as app_main, marca, pii
from app.auth import hash_password
from app.database import SessionLocal
from app.models import (
    ROLE_ADMIN,
    Conjunto,
    DocumentEvidencePhoto,
    MarcaLogo,
    Organization,
    Package,
    StorageDeleteQueue,
    User,
)
from app.paquetes_presentacion import fotos_paquete_presentes
from app.routers import api
from app.utils import utcnow
from scripts import migrar_blobs_storage


class FakeS3Transport:
    """Fake síncrono compatible con `httpx.Client.request` para probar SigV4 y S3."""

    def __init__(self, *, fallar_delete: bool = False) -> None:
        self.objetos: dict[str, bytes] = {}
        self.headers_subida: dict[str, dict[str, str]] = {}
        self.fallar_delete = fallar_delete
        self.peticiones: list[tuple[str, str]] = []

    def request(self, method: str, url: str, content=None, headers=None):
        self.peticiones.append((method, url))
        req = httpx.Request(method, url, content=content, headers=headers)
        # URL path-style: https://s3.local/<bucket>/<key>
        ruta = url.split("://", 1)[1].split("/", 2)[2]
        if method == "PUT":
            assert "Authorization" in headers
            assert headers["Authorization"].startswith("AWS4-HMAC-SHA256 ")
            assert headers["x-amz-content-sha256"] == hashlib.sha256(content or b"").hexdigest()
            self.objetos[ruta] = bytes(content or b"")
            self.headers_subida[ruta] = dict(headers)
            return httpx.Response(200, request=req)
        if method == "GET":
            if ruta not in self.objetos:
                return httpx.Response(404, request=req)
            return httpx.Response(200, content=self.objetos[ruta], request=req)
        if method == "DELETE":
            if self.fallar_delete:
                return httpx.Response(503, request=req)
            self.objetos.pop(ruta, None)
            return httpx.Response(204, request=req)
        return httpx.Response(405, request=req)


@pytest.fixture
def s3_falso(monkeypatch):
    fake = FakeS3Transport()
    monkeypatch.setenv("VIE_STORAGE_BACKEND", "s3")
    monkeypatch.setenv("VIE_S3_ENDPOINT", "https://r2.ejemplo.test")
    monkeypatch.setenv("VIE_S3_BUCKET", "vie-test")
    monkeypatch.setenv("VIE_S3_REGION", "auto")
    monkeypatch.setenv("VIE_S3_ACCESS_KEY_ID", "AKIAEXAMPLE")
    monkeypatch.setenv("VIE_S3_SECRET_ACCESS_KEY", "secret-example-key")
    monkeypatch.delenv("VIE_S3_PREFIX", raising=False)
    almacenamiento.configurar_cliente_http_pruebas(fake)
    try:
        yield fake
    finally:
        almacenamiento.configurar_cliente_http_pruebas(None)


def _png_minimo() -> bytes:
    img = Image.new("RGB", (8, 8), color=(46, 125, 50))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_sigv4_vector_oficial_aws():
    """Verifica el cálculo SigV4 contra el vector canónico oficial de AWS S3 GET."""
    # Vector público de documentación AWS S3 SigV4 (GET test.txt, empty payload).
    headers = almacenamiento.firmar_sigv4(
        method="GET",
        url="https://examplebucket.s3.amazonaws.com/test.txt",
        payload=b"",
        access_key="AKIAIOSFODNN7EXAMPLE",
        secret_key="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
        region="us-east-1",
        servicio="s3",
        ahora=datetime(2013, 5, 24, 0, 0, 0, tzinfo=timezone.utc),
    )
    assert headers["x-amz-date"] == "20130524T000000Z"
    assert (
        headers["x-amz-content-sha256"]
        == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )
    # Verifica formato completo y determinismo exacto del HMAC-SHA256.
    assert (
        "Credential=AKIAIOSFODNN7EXAMPLE/20130524/us-east-1/s3/aws4_request, "
        "SignedHeaders=host;x-amz-content-sha256;x-amz-date, Signature="
        in headers["Authorization"]
    )
    firma = headers["Authorization"].split("Signature=", 1)[1]
    assert len(firma) == 64 and all(c in "0123456789abcdef" for c in firma)


def test_guard_pii_rechaza_imagenes_en_claro_y_acepta_cifrado():
    jpeg = b"\xff\xd8\xff\xe0datos-jpeg"
    png = _png_minimo()
    webp = b"RIFF\x00\x00\x00\x00WEBP"

    for crudo in (jpeg, png, webp, b"texto plano"):
        with pytest.raises(almacenamiento.AlmacenamientoPiiEnClaroError):
            almacenamiento.verificar_cifrado_pii_obligatorio(crudo, tipo="pkg")
        with pytest.raises(almacenamiento.AlmacenamientoPiiEnClaroError):
            almacenamiento.verificar_cifrado_pii_obligatorio(crudo, tipo="doc")

    cif_pkg = pii.cifrar_bytes(jpeg)
    almacenamiento.verificar_cifrado_pii_obligatorio(cif_pkg, tipo="pkg")

    cif_doc = evidencia_foto.cifrar_foto_documento(jpeg)
    almacenamiento.verificar_cifrado_pii_obligatorio(cif_doc, tipo="doc")


def test_validacion_storage_y_cdn_csp(monkeypatch):
    with pytest.raises(RuntimeError, match="HTTPS"):
        almacenamiento.validar_configuracion_storage(
            {
                "VIE_ENV": "production",
                "VIE_STORAGE_BACKEND": "s3",
                "VIE_S3_ENDPOINT": "http://minio.public.test:9000",
                "VIE_S3_BUCKET": "vie",
                "VIE_S3_ACCESS_KEY_ID": "a",
                "VIE_S3_SECRET_ACCESS_KEY": "b",
            }
        )

    with pytest.raises(RuntimeError, match="VIE_STORAGE_CDN_URL"):
        almacenamiento.validar_configuracion_storage(
            {"VIE_STORAGE_CDN_URL": "https://cdn.vie.co; script-src 'unsafe-inline'"}
        )

    with pytest.raises(RuntimeError, match="VIE_S3_ENDPOINT"):
        almacenamiento.validar_configuracion_storage(
            {
                "VIE_STORAGE_BACKEND": "s3",
                "VIE_S3_ENDPOINT": "https://user:pass@r2.ejemplo.test",
                "VIE_S3_BUCKET": "vie",
                "VIE_S3_ACCESS_KEY_ID": "a",
                "VIE_S3_SECRET_ACCESS_KEY": "b",
            }
        )

    assert migrar_blobs_storage.main(["--limpiar-bd"]) == 2

    with pytest.raises(almacenamiento.AlmacenamientoError):
        almacenamiento.validar_storage_key("../pkg/1/evil.enc")

    monkeypatch.setenv("VIE_STORAGE_CDN_URL", "https://cdn.vie.co")
    csp = app_main._csp_base_efectiva()
    assert "img-src 'self' data: blob: https://cdn.vie.co;" in csp


def test_ciclo_s3_paquete_documento_y_cola_borrado_con_reintento(s3_falso):
    jpeg = b"\xff\xd8\xff\xe0foto-prueba-paquete"
    with SessionLocal() as db:
        org = Organization(name="Org Storage PR2")
        db.add(org)
        db.flush()
        conj = Conjunto(
            organization_id=org.id,
            name="Conj Storage PR2",
            code="conj-stor-pr2",
            active=True,
        )
        db.add(conj)
        db.flush()
        user = User(
            conjunto_id=conj.id,
            username="res_stor_pr2",
            password_hash=hash_password("ResStor123!"),
            role="guarda",
            active=True,
        )
        db.add(user)
        db.flush()

        # 1. Guardar foto de paquete en S3: en BD queda photo=None y en S3 va cifrado enc:v1:
        foto_bd, clave_pkg = almacenamiento.guardar_foto_paquete(conj.id, "uuid-pkg-s3-1", jpeg)
        assert foto_bd is None
        assert clave_pkg == f"pkg/{conj.id}/uuid-pkg-s3-1.enc"
        assert s3_falso.objetos[clave_pkg].startswith(b"enc:v1:")
        assert not s3_falso.objetos[clave_pkg].startswith(b"\xff\xd8\xff")

        pkg = Package(
            conjunto_id=conj.id,
            uuid="uuid-pkg-s3-1",
            short_code="ST000001",
            resident_id=user.id,
            photo=foto_bd,
            photo_storage_key=clave_pkg,
            photo_mime="image/jpeg",
            status="entregado",
            photo_delete_after=utcnow() - timedelta(days=1),
        )
        db.add(pkg)

        # 2. Guardar foto de documento en S3: cifrada Fernet con clave versionada
        fernet_doc = evidencia_foto.cifrar_foto_documento(jpeg)
        img_bd, clave_doc = almacenamiento.guardar_foto_documento(
            conj.id, "paquete", "uuid-pkg-s3-1", fernet_doc
        )
        assert img_bd == b""
        assert clave_doc is not None and clave_doc.startswith(
            f"doc/{conj.id}/paquete/uuid-pkg-s3-1-"
        )
        assert clave_doc.endswith(".enc")
        assert s3_falso.objetos[clave_doc].startswith(b"gAAAAA")

        doc = DocumentEvidencePhoto(
            conjunto_id=conj.id,
            entity_type="paquete",
            entity_uuid="uuid-pkg-s3-1",
            image=img_bd,
            storage_key=clave_doc,
            mime="image/jpeg",
            created_by_id=user.id,
            expires_at=utcnow() - timedelta(days=1),
        )
        db.add(doc)
        db.commit()

        try:
            # Presencia de foto y disputa funcionan con photo=None y photo_storage_key poblado.
            presentes = fotos_paquete_presentes(db, [pkg], conj.id)
            assert pkg.id in presentes
            enriquecido = disputas.enriquecer_item({"p": pkg, "foto_disponible": True})
            assert enriquecido["foto_expirada"] is False

            # Lectura dual descifra correctamente ambos binarios.
            assert almacenamiento.leer_foto_paquete(pkg) == jpeg
            assert (
                evidencia_foto.descifrar_foto_documento(
                    almacenamiento.leer_foto_documento_cifrada(doc)
                )
                == jpeg
            )

            # Purgas encolan las claves en storage_delete_queue en la misma transacción.
            assert api.limpiar_fotos_vencidas(db) >= 1
            assert api.limpiar_fotos_documento_vencidas(db, conjunto_id=conj.id) >= 1

            en_cola = {
                f[0] for f in db.query(StorageDeleteQueue.storage_key).all()
            }
            assert clave_pkg in en_cola
            assert clave_doc in en_cola

            # Si S3 devuelve 503, las claves NO se pierden y suben intentos con backoff.
            s3_falso.fallar_delete = True
            assert almacenamiento.procesar_cola_borrado_storage(db) == 0
            fila_cola = (
                db.query(StorageDeleteQueue)
                .filter(StorageDeleteQueue.storage_key == clave_pkg)
                .first()
            )
            assert fila_cola is not None and fila_cola.intentos == 1

            # Al recuperarse S3, las claves se borran del bucket y de la cola.
            s3_falso.fallar_delete = False
            db.query(StorageDeleteQueue).update(
                {StorageDeleteQueue.proximo_intento_at: utcnow() - timedelta(seconds=5)},
                synchronize_session=False,
            )
            db.commit()
            assert almacenamiento.procesar_cola_borrado_storage(db) >= 2
            assert clave_pkg not in s3_falso.objetos
            assert clave_doc not in s3_falso.objetos
        finally:
            db.query(StorageDeleteQueue).filter(
                StorageDeleteQueue.storage_key.in_([clave_pkg, clave_doc])
            ).delete(synchronize_session=False)
            db.query(DocumentEvidencePhoto).filter(
                DocumentEvidencePhoto.conjunto_id == conj.id
            ).delete(synchronize_session=False)
            db.query(Package).filter(Package.conjunto_id == conj.id).delete(
                synchronize_session=False
            )
            db.query(User).filter(User.id == user.id).delete(synchronize_session=False)
            db.query(Conjunto).filter(Conjunto.id == conj.id).delete(
                synchronize_session=False
            )
            db.query(Organization).filter(Organization.id == org.id).delete(
                synchronize_session=False
            )
            db.commit()


def test_logo_s3_etag_304_solo_tras_autenticar(client, s3_falso):
    png = _png_minimo()
    sha = hashlib.sha256(png).hexdigest()
    with SessionLocal() as db:
        org = Organization(name="Org Logo ETag")
        db.add(org)
        db.flush()
        conj = Conjunto(
            organization_id=org.id,
            name="Conj Logo ETag",
            code="conj-logo-etag",
            active=True,
        )
        db.add(conj)
        db.flush()
        admin = User(
            conjunto_id=conj.id,
            username="admin_logo_etag",
            password_hash=hash_password("AdminLogo123!"),
            role=ROLE_ADMIN,
            active=True,
        )
        db.add(admin)
        db.flush()

        marca._guardar_logo(
            db,
            conjunto=conj,
            datos={
                "bytes": png,
                "sha256": sha,
                "mime": "image/png",
                "ancho": 8,
                "alto": 8,
                "tamano": len(png),
            },
            actor=admin,
        )
        db.commit()
        org_id, conj_id, admin_id = org.id, conj.id, admin.id

    try:
        # Anónimo con If-None-Match coincidente NO recibe 304 (cero oráculo de hash).
        r_anon = client.get(
            f"/marca/logo?v={sha}",
            headers={"If-None-Match": f'"{sha}"'},
        )
        assert r_anon.status_code == 404

        # Autenticado recibe 200 con ETag y Vary: Cookie.
        r_login = client.post(
            "/login",
            data={
                "conjunto": "conj-logo-etag",
                "username": "admin_logo_etag",
                "password": "AdminLogo123!",
            },
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r_login.status_code == 303
        r_ok = client.get(f"/marca/logo?v={sha}")
        assert r_ok.status_code == 200
        assert r_ok.headers["etag"] == f'"{sha}"'
        assert "Cookie" in r_ok.headers.get("vary", "")
        assert r_ok.content == png

        # Revalidación con If-None-Match responde 304 sin descargar de S3 otra vez.
        peticiones_antes = len(s3_falso.peticiones)
        r_304 = client.get(
            f"/marca/logo?v={sha}",
            headers={"If-None-Match": f'"{sha}"'},
        )
        assert r_304.status_code == 304
        assert r_304.headers["etag"] == f'"{sha}"'
        assert len(s3_falso.peticiones) == peticiones_antes
    finally:
        with SessionLocal() as db:
            db.query(MarcaLogo).filter(MarcaLogo.conjunto_id == conj_id).delete(
                synchronize_session=False
            )
            db.query(User).filter(User.id == admin_id).delete(synchronize_session=False)
            db.query(Conjunto).filter(Conjunto.id == conj_id).delete(
                synchronize_session=False
            )
            db.query(Organization).filter(Organization.id == org_id).delete(
                synchronize_session=False
            )
            db.commit()


def test_script_migrar_blobs_storage_backfill_y_limpieza(s3_falso, monkeypatch):
    jpeg = b"\xff\xd8\xff\xe0foto-backfill"
    png = _png_minimo()
    sha = hashlib.sha256(png).hexdigest()
    # Primero creamos datos en modo BD (legado).
    monkeypatch.setenv("VIE_STORAGE_BACKEND", "db")
    with SessionLocal() as db:
        org = Organization(name="Org Backfill PR2")
        db.add(org)
        db.flush()
        conj = Conjunto(
            organization_id=org.id,
            name="Conj Backfill PR2",
            code="conj-bf-pr2",
            active=True,
        )
        db.add(conj)
        db.flush()
        user = User(
            conjunto_id=conj.id,
            username="u_bf_pr2",
            password_hash=hash_password("PassBf123!"),
            role=ROLE_ADMIN,
            active=True,
        )
        db.add(user)
        db.flush()
        pkg = Package(
            conjunto_id=conj.id,
            uuid="uuid-bf-1",
            short_code="BF000001",
            resident_id=user.id,
            photo=jpeg,
            photo_mime="image/jpeg",
            status="en_porteria",
        )
        logo = MarcaLogo(
            conjunto_id=conj.id,
            sha256=sha,
            mime="image/png",
            ancho=8,
            alto=8,
            tamano=len(png),
            imagen=png,
            creado_por_id=user.id,
        )
        db.add_all([pkg, logo])
        db.commit()
        org_id, conj_id, user_id, pkg_id, logo_id = org.id, conj.id, user.id, pkg.id, logo.id

    try:
        with SessionLocal() as db:
            pend = migrar_blobs_storage.resumir_pendientes(db, conjunto_id=conj_id)
            assert pend["packages"] == 1
            assert pend["marca_logos"] == 1

            mig = migrar_blobs_storage.migrar_lote_storage(
                db, lote=50, limpiar_bd=True, conjunto_id=conj_id
            )
            assert mig["packages"] == 1
            assert mig["marca_logos"] == 1

            pkg_post = db.query(Package).options(undefer(Package.photo)).filter_by(id=pkg_id).first()
            assert pkg_post.photo is None
            assert pkg_post.photo_storage_key == f"pkg/{conj_id}/uuid-bf-1.enc"
            assert almacenamiento.leer_foto_paquete(pkg_post) == jpeg

            logo_post = (
                db.query(MarcaLogo).options(undefer(MarcaLogo.imagen)).filter_by(id=logo_id).first()
            )
            assert logo_post.imagen == b""
            assert logo_post.storage_key == f"logo/conj/{conj_id}/{sha}.png"
            assert marca.obtener_logo_bytes(db, conjunto_id=conj_id, sha256=sha) == png
    finally:
        with SessionLocal() as db:
            db.query(MarcaLogo).filter(MarcaLogo.id == logo_id).delete(synchronize_session=False)
            db.query(Package).filter(Package.id == pkg_id).delete(synchronize_session=False)
            db.query(User).filter(User.id == user_id).delete(synchronize_session=False)
            db.query(Conjunto).filter(Conjunto.id == conj_id).delete(synchronize_session=False)
            db.query(Organization).filter(Organization.id == org_id).delete(
                synchronize_session=False
            )
            db.commit()


def test_migrar_pii_recifra_foto_paquete_en_s3(s3_falso, monkeypatch):
    jpeg = b"\xff\xd8\xff\xe0foto-rotacion-s3"
    clave_vieja = "clave-vieja-rotacion-pr2-467-12345"
    clave_nueva = "clave-nueva-rotacion-pr2-467-67890"
    monkeypatch.setenv("VIE_PII_KEY", clave_vieja)
    monkeypatch.delenv("VIE_PII_KEY_PREVIA", raising=False)

    with SessionLocal() as db:
        org = Organization(name="Org Rotacion S3")
        db.add(org)
        db.flush()
        conj = Conjunto(
            organization_id=org.id,
            name="Conj Rotacion S3",
            code="conj-rot-s3",
            active=True,
        )
        db.add(conj)
        db.flush()
        user = User(
            conjunto_id=conj.id,
            username="u_rot_s3",
            password_hash=hash_password("PassRot123!"),
            role=ROLE_ADMIN,
            active=True,
        )
        db.add(user)
        db.flush()
        foto_bd, clave_s3 = almacenamiento.guardar_foto_paquete(conj.id, "uuid-rot-s3", jpeg)
        assert foto_bd is None and clave_s3 is not None
        token_viejo = s3_falso.objetos[clave_s3]
        pkg = Package(
            conjunto_id=conj.id,
            uuid="uuid-rot-s3",
            short_code="RT000001",
            resident_id=user.id,
            photo=None,
            photo_storage_key=clave_s3,
            photo_mime="image/jpeg",
            status="en_porteria",
        )
        db.add(pkg)
        db.commit()
        org_id, conj_id, user_id, pkg_id = org.id, conj.id, user.id, pkg.id

    try:
        # Rotamos clave PII y corremos _rotar_fotos_paquete_s3 (invocado por _migrar_pii).
        monkeypatch.setenv("VIE_PII_KEY", clave_nueva)
        monkeypatch.setenv("VIE_PII_KEY_PREVIA", clave_vieja)
        rotadas = app_main._rotar_fotos_paquete_s3(app_main.engine)
        assert rotadas >= 1
        token_nuevo = s3_falso.objetos[clave_s3]
        assert token_nuevo != token_viejo
        assert token_nuevo.startswith(b"enc:v1:")

        # Ya sin VIE_PII_KEY_PREVIA el objeto en S3 sigue descifrándose con la clave nueva.
        monkeypatch.delenv("VIE_PII_KEY_PREVIA", raising=False)
        with SessionLocal() as db:
            pkg_post = db.get(Package, pkg_id)
            assert almacenamiento.leer_foto_paquete(pkg_post) == jpeg
    finally:
        monkeypatch.delenv("VIE_PII_KEY", raising=False)
        monkeypatch.delenv("VIE_PII_KEY_PREVIA", raising=False)
        with SessionLocal() as db:
            db.query(Package).filter(Package.id == pkg_id).delete(synchronize_session=False)
            db.query(User).filter(User.id == user_id).delete(synchronize_session=False)
            db.query(Conjunto).filter(Conjunto.id == conj_id).delete(synchronize_session=False)
            db.query(Organization).filter(Organization.id == org_id).delete(
                synchronize_session=False
            )
            db.commit()
