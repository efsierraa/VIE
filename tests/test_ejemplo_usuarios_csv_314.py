"""BOM UTF-8 del ejemplo de importación de usuarios (#314)."""
import csv
import io
from pathlib import Path

from conftest import login

from app.database import SessionLocal
from app.models import User

RUTA_EJEMPLO = Path(__file__).resolve().parents[1] / "app" / "static" / "ejemplo_usuarios.csv"
BOM_UTF8 = b"\xef\xbb\xbf"
ENCABEZADO = ["nombres", "apellidos", "usuario", "clave", "rol", "torre", "apartamento"]


def _leer_ejemplo():
    bytes_archivo = RUTA_EJEMPLO.read_bytes()
    assert bytes_archivo.startswith(BOM_UTF8)
    texto = bytes_archivo.decode("utf-8-sig")
    return bytes_archivo, list(csv.reader(io.StringIO(texto)))


def test_ejemplo_usuarios_csv_tiene_bom_y_conserva_los_datos():
    bytes_archivo, filas = _leer_ejemplo()
    assert bytes_archivo[: len(BOM_UTF8)] == BOM_UTF8
    assert bytes_archivo[len(BOM_UTF8):].startswith(",".join(ENCABEZADO).encode("utf-8"))
    assert filas[0] == ENCABEZADO
    assert len(filas) == 6
    assert all(len(fila) == 7 for fila in filas)
    nombres = {(fila[0], fila[1]) for fila in filas[1:]}
    assert ("Pedro", "Gómez") in nombres
    assert ("Andrés", "Viña") in nombres
    assert ("Sofía", "Marín") in nombres


def test_descarga_estatica_del_ejemplo_sirve_el_bom(client):
    bytes_archivo, _ = _leer_ejemplo()
    r = client.get("/static/ejemplo_usuarios.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].split(";")[0] in {"text/csv", "application/vnd.ms-excel"}
    assert r.content == bytes_archivo


def test_importador_acepta_el_ejemplo_con_bom(client):
    bytes_archivo, filas = _leer_ejemplo()
    login(client, "admin1")
    r = client.post(
        "/api/users/csv",
        files={"file": ("ejemplo_usuarios.csv", bytes_archivo, "text/csv")},
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "creados": len(filas) - 1, "errores": []}

    with SessionLocal() as db:
        usuarios = (
            db.query(User)
            .filter(User.username.in_([fila[2] for fila in filas[1:]]))
            .all()
        )
        assert {(u.nombres, u.apellidos) for u in usuarios} == {
            (fila[0], fila[1]) for fila in filas[1:]
        }
