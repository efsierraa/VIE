"""UI del método de entrega (issue #83): el chip del QR seguro se distingue de
las alternativas y del NULL en portería, historial, vista del residente y Excel."""
import io

import pytest

from conftest import login

from app.database import SessionLocal
from app.models import Package, User
from app.utils import utcnow

PREFIJO = "pkg-metodo-83-"
CODIGOS = {"qr": "QRA083", "codigo": "COD083", "busqueda": "BUS083", "sin-registro": "NUL083"}
TITULOS = {
    "qr": "El residente presentó el QR firmado en portería; en una disputa exonera al celador.",
    "codigo": "Se entregó con el código corto, sin QR firmado.",
    "busqueda": "No registrado localizado por nombre y cédula, sin QR.",
    "sin-registro": "Entrega anterior al registro del método.",
}


@pytest.fixture(autouse=True)
def _limpiar():
    """La BD de pruebas es compartida: borra lo creado aquí antes y después."""
    def borrar():
        with SessionLocal() as db:
            db.query(Package).filter(Package.uuid.like(f"{PREFIJO}%")).delete(synchronize_session=False)
            db.commit()

    borrar()
    yield
    borrar()


def _cuatro_entregas(client):
    login(client, "admin1")
    with SessionLocal() as db:
        admin = db.query(User).filter(User.username == "admin1").first()
        residente = db.query(User).filter(User.username == "residente1").first()
        guarda = db.query(User).filter(User.username == "guarda1").first()
        ahora = utcnow()
        metodos = [
            ("qr", "qr", False),
            ("codigo", "codigo", False),
            ("busqueda", "busqueda", True),
            ("sin-registro", None, False),
        ]
        for sufijo, metodo, tercero in metodos:
            db.add(
                Package(
                    conjunto_id=admin.conjunto_id,
                    uuid=f"{PREFIJO}{sufijo}",
                    short_code=CODIGOS[sufijo],
                    resident_id=residente.id,
                    description=f"paquete {sufijo}",
                    status="entregado",
                    created_at=ahora,
                    delivered_at=ahora,
                    delivered_by=guarda.id,
                    metodo_entrega=metodo,
                    tercero=tercero,
                    nombre_tercero="Tercero Ochenta y Tres" if tercero else None,
                    tower="8",
                    apartment="803",
                )
            )
        db.commit()


def _fila(page: str, marca: str) -> str:
    for fila in page.split("<tr"):
        if marca in fila:
            return fila
    raise AssertionError(f"no hay fila con {marca}")


def _assert_chip(fila: str, clave: str, clase: str, texto: str):
    assert f'class="chip {clase}"' in fila
    assert f">{texto}<" in fila
    assert f'title="{TITULOS[clave]}"' in fila


def test_chip_metodo_en_tablas_de_porteria_y_admin(client):
    _cuatro_entregas(client)
    for vista, usuario in [
        ("/guarda/paquetes", "guarda1"),
        ("/admin/historial?tipo=paquetes", "admin1"),
    ]:
        login(client, usuario)
        page = client.get(vista).text
        for clave, clase, texto in [
            ("qr", "metodo-qr", "Entrega segura · QR"),
            ("codigo", "metodo-alternativa", "Alternativa · código"),
            ("busqueda", "metodo-alternativa", "Alternativa · búsqueda"),
            ("sin-registro", "metodo-sin-registro", "Sin método registrado"),
        ]:
            fila = _fila(page, CODIGOS[clave])
            _assert_chip(fila, clave, clase, texto)
            assert 'class="chip status-entregado"' in fila  # el chip de estado sigue aparte
            assert 'class="chip manual">QR<' not in fila  # el QR ya no usa el estilo alternativo


def test_chip_metodo_en_mis_paquetes_del_residente(client):
    _cuatro_entregas(client)
    login(client, "residente1")
    page = client.get("/residente").text
    for clave, clase, texto in [
        ("qr", "metodo-qr", "Entrega segura · QR"),
        ("codigo", "metodo-alternativa", "Alternativa · código"),
        ("busqueda", "metodo-alternativa", "Alternativa · búsqueda"),
        ("sin-registro", "metodo-sin-registro", "Sin método registrado"),
    ]:
        fila = _fila(page, CODIGOS[clave])
        _assert_chip(fila, clave, clase, texto)


def test_export_explicita_el_metodo(client):
    import openpyxl

    _cuatro_entregas(client)
    login(client, "admin1")
    r = client.get("/admin/exportar?paquetes=1")
    assert r.status_code == 200, r.text
    hoja = openpyxl.load_workbook(io.BytesIO(r.content))["Paquetes"]
    encabezados = [c.value for c in hoja[1]]
    metodo_col = encabezados.index("Método")
    etiquetas = {
        fila[7].value: fila[metodo_col].value
        for fila in hoja.iter_rows(min_row=2)
        if fila[7].value in {f"paquete {clave}" for clave in CODIGOS}
    }
    assert etiquetas == {
        "paquete qr": "QR (segura)",
        "paquete codigo": "código (alternativa)",
        "paquete busqueda": "búsqueda (alternativa)",
        "paquete sin-registro": "sin método registrado",
    }
