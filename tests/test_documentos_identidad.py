"""Documentos de identidad: tipos, códigos de cédula y evidencia.

Cubre el parser PDF417 (con y sin NUL), la MRZ TD1/TD3, la firma HMAC, la
validación de tipos/métodos y su persistencia en visitas y paquetes.
"""
import re

import pytest
from conftest import login

from app import documentos
FOTO_DOC = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="

from app.documentos import (
    DocumentoInvalido,
    analizar_codigo,
    digito_control_mrz,
    normalizar_documento,
    parse_mrz,
    parse_pdf417,
)


def _pdf417_crudo(
    *,
    numero="1150940755",
    ap1="VALENCIA",
    ap2="BENITEZ",
    nom1="DAYFENIX",
    nom2="GABRIELA",
    fecha="19910729",
):
    data = bytearray(b"\x00" * 531)
    data[0:2] = b"03"
    data[2:10] = b"26497872"
    data[16:24] = b"PubDSK_1"
    data[40:48] = b"366525\x00\x00"
    data[48:58] = numero.encode("ascii").rjust(10, b"0")[:10]
    data[58:80] = ap1.encode("ascii").ljust(22, b"\x00")
    data[81:104] = ap2.encode("ascii").ljust(23, b"\x00")
    data[104:127] = nom1.encode("ascii").ljust(23, b"\x00")
    data[127:150] = nom2.encode("ascii").ljust(23, b"\x00")
    data[150:151] = b"0"
    data[151:152] = b"F"
    data[152:160] = fecha.encode("ascii")
    data[160:162] = b"31"
    data[162:165] = b"019"
    data[165:166] = b"0"
    data[166:168] = b"A+"
    return bytes(data)


def _pdf417_texto(**kwargs):
    return _pdf417_crudo(**kwargs).decode("latin-1")


def _cd(texto):
    return str(digito_control_mrz(texto))


def _td1(*, numero_linea1="000000012", numero_opcional="1234567890", nacimiento="040315", vence="320319", nombres="WALTEROS<<LAURA"):
    l1 = "ICCOL" + numero_linea1 + _cd(numero_linea1.lstrip("0")) + "05001" + "<" * 10
    l2 = nacimiento + _cd(nacimiento) + "F" + vence + _cd(vence) + "COL" + numero_opcional + "<" + "0"
    l3 = (nombres + "<" * 30)[:30]
    assert len(l1) == 30 and len(l2) == 30 and len(l3) == 30
    return "\n".join([l1, l2, l3])


def _td3(*, numero="AB1234567", nacimiento="900101", vence="320101", nombres="PEREZ<<JUAN<CARLOS"):
    l1 = ("P<COL" + nombres + "<" * 44)[:44]
    l2 = numero + _cd(numero) + "COL" + nacimiento + _cd(nacimiento) + "M" + vence + _cd(vence) + "<" * 14 + "<" + "0"
    assert len(l1) == 44 and len(l2) == 44
    return "\n".join([l1, l2])


# --- PDF417 ---------------------------------------------------------------

def test_pdf417_con_desplazamientos_fijos():
    datos = parse_pdf417(_pdf417_texto())
    assert datos == {
        "formato": "pdf417",
        "numero": "1150940755",
        "nombres": "DAYFENIX GABRIELA",
        "apellidos": "VALENCIA BENITEZ",
        "nombre_completo": "DAYFENIX GABRIELA VALENCIA BENITEZ",
        "fecha_nacimiento": "1991-07-29",
    }


def test_pdf417_con_nulos_colapsados_por_lector_usb():
    crudo = _pdf417_crudo()
    colapsado = re.sub(rb"\x00{2,}", b"\x00", crudo).decode("latin-1")
    datos = parse_pdf417(colapsado)
    assert datos["numero"] == "1150940755"
    assert datos["nombres"] == "DAYFENIX GABRIELA"
    assert datos["apellidos"] == "VALENCIA BENITEZ"


def test_pdf417_quita_ceros_a_la_izquierda_del_numero():
    datos = parse_pdf417(_pdf417_texto(numero="051907053"))
    assert datos["numero"] == "51907053"


def test_pdf417_rechaza_texto_ajeno():
    assert parse_pdf417("esto no es una cédula") is None
    assert parse_pdf417("PubDSK_1 sin estructura") is None


def test_analizar_codigo_prioriza_tipo_derivado_del_codigo():
    pdf = analizar_codigo("CE", _pdf417_texto())
    assert pdf["tipo"] == "CC"
    assert pdf["formato"] == "pdf417"
    mrz = analizar_codigo("CE", _td3())
    assert mrz["tipo"] == "PAS"
    assert mrz["formato"] == "mrz"
    with pytest.raises(DocumentoInvalido):
        analizar_codigo("ZZ", _pdf417_texto())
    with pytest.raises(DocumentoInvalido):
        analizar_codigo("ZZ", _td3())


def test_analizar_codigo_pdf417_devuelve_firma_estable():
    primero = analizar_codigo("CC", _pdf417_texto())
    segundo = analizar_codigo("CC", _pdf417_texto())
    assert primero["formato"] == "pdf417"
    assert primero["numero"] == "1150940755"
    assert re.fullmatch(r"[0-9a-f]{64}", primero["firma"])
    assert primero["firma"] == segundo["firma"]
    assert analizar_codigo("CC", _pdf417_texto(numero="51907053"))["firma"] != primero["firma"]
    # La firma canónica no depende de los NUL ni de los nombres: el mismo
    # documento leído con o sin relleno da la misma firma para re-verificar.
    sin_nulos = re.sub(rb"\x00+", b"", _pdf417_crudo()).decode("latin-1")
    assert analizar_codigo("CC", sin_nulos)["firma"] == primero["firma"]
    assert "DATE" not in primero


def test_analizar_codigo_qr_cifrado_queda_como_firma():
    qr = "https://example.invalid/qr-cifrado-" + "a" * 80
    datos = analizar_codigo("CC", qr)
    assert datos["formato"] == "qr"
    assert datos["numero"] is None
    assert re.fullmatch(r"[0-9a-f]{64}", datos["firma"])
    assert "Escribe el número" in datos["mensaje"]


def test_analizar_codigo_rechaza_codigo_vacio_o_muy_largo():
    with pytest.raises(DocumentoInvalido):
        analizar_codigo("CC", "   ")
    with pytest.raises(DocumentoInvalido):
        analizar_codigo("CC", "x" * 5000)


def test_analizar_codigo_pasaporte_sin_codigo_pide_digitar():
    with pytest.raises(DocumentoInvalido) as exc:
        analizar_codigo("PAS", "un texto cualquiera de QR")
    assert "digita" in str(exc.value).lower()


def test_analizar_codigo_pdf417_danado_no_se_toma_como_qr():
    with pytest.raises(DocumentoInvalido):
        analizar_codigo("CC", "PubDSK_1" + "x" * 40)


# --- MRZ -------------------------------------------------------------------

def test_mrz_td1_colombiana_lee_nuip_de_datos_opcionales():
    datos = parse_mrz(_td1())
    assert datos["mrz_formato"] == "TD1"
    assert datos["numero"] == "1234567890"
    assert datos["nombres"] == "LAURA"
    assert datos["apellidos"] == "WALTEROS"
    assert datos["fecha_nacimiento"] == "2004-03-15"
    assert datos["fecha_vencimiento"] == "2032-03-19"


def test_mrz_td1_tolera_ultima_linea_de_29_caracteres():
    texto = _td1()
    lineas = texto.splitlines()
    lineas[2] = lineas[2].rstrip("<")
    assert len(lineas[2]) < 28
    datos = parse_mrz("\n".join(lineas))
    assert datos and datos["numero"] == "1234567890"


def test_mrz_td1_rechaza_digito_de_nacimiento_invalido():
    texto = _td1()
    lineas = texto.splitlines()
    # Cambia el dígito de control de la fecha de nacimiento por uno incorrecto.
    l2 = lineas[1]
    malo = "9" if l2[6] != "9" else "8"
    lineas[1] = l2[:6] + malo + l2[7:]
    assert parse_mrz("\n".join(lineas)) is None


def test_mrz_td3_pasaporte():
    datos = parse_mrz(_td3())
    assert datos["mrz_formato"] == "TD3"
    assert datos["numero"] == "AB1234567"
    assert datos["nombres"] == "JUAN CARLOS"
    assert datos["apellidos"] == "PEREZ"
    assert datos["fecha_nacimiento"] == "1990-01-01"
    assert datos["fecha_vencimiento"] == "2032-01-01"
    analizado = analizar_codigo("PAS", _td3())
    assert analizado["tipo"] == "PAS"
    assert analizado["formato"] == "mrz"
    assert analizado["numero"] == "AB1234567"


# --- Normalización y métodos ----------------------------------------------

def test_tipo_por_defecto_es_cedula_de_ciudadania():
    assert normalizar_documento(numero="1020304050") == ("CC", "1020304050", "manual", None)


def test_sin_numero_ni_firma_no_hay_documento():
    assert normalizar_documento(tipo="CE", numero="") == (None, None, None, None)


def test_numero_cc_compacta_espacios_y_puntos():
    assert normalizar_documento(numero=" 1.020.304.050 ") == ("CC", "1020304050", "manual", None)


@pytest.mark.parametrize("tipo,numero", [("CC", "ABC123"), ("CC", "12"), ("CC", "12345678901"), ("CE", "12"), ("PAS", "AB1")])
def test_numeros_invalidos_por_tipo(tipo, numero):
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(tipo=tipo, numero=numero)


def test_tipos_ce_y_pasaporte_aceptan_alfanumerico():
    assert normalizar_documento(tipo="CE", numero="ab 123456")[1] == "AB123456"
    assert normalizar_documento(tipo="PAS", numero="ab123456")[1] == "AB123456"


def test_legado_conserva_numero_original_sin_revalidar():
    assert normalizar_documento(numero="CC-12345", original_numero="CC-12345")[1] == "CC-12345"


def test_firma_invalida_se_rechaza():
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(numero="1020304050", metodo="qr", firma="no-es-firma")


def test_metodo_codigo_exige_firma_y_numero():
    firma = "a" * 64
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(numero="1020304050", metodo="qr")
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(metodo="qr", firma=firma)
    assert normalizar_documento(numero="1020304050", metodo="qr", firma=firma) == (
        "CC", "1020304050", "qr", firma,
    )


def test_pdf417_solo_aplica_a_cc_y_qr_no_a_pasaporte():
    firma = "b" * 64
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(tipo="CE", numero="123456", metodo="pdf417", firma=firma)
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(tipo="PAS", numero="AB123456", metodo="qr", firma=firma)


def test_metodo_manual_no_admite_firma():
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(numero="1020304050", metodo="manual", firma="c" * 64)


# --- API y persistencia ----------------------------------------------------

def test_api_analizar_documento_requiere_sesion(client):
    r = client.post("/api/documentos/analizar", json={"tipo": "CC", "contenido": "x"})
    assert r.status_code == 401


def test_api_analizar_documento_pdf417_y_error(client):
    login(client, "guarda1")
    r = client.post("/api/documentos/analizar", json={"tipo": "CC", "contenido": _pdf417_texto()})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["formato"] == "pdf417"
    assert j["numero"] == "1150940755"
    r = client.post("/api/documentos/analizar", json={"tipo": "CC", "contenido": "   "})
    assert r.status_code == 400


def test_visita_manual_guarda_tipo_metodo_y_firma(client):
    login(client, "guarda1")
    analizado = analizar_codigo("CC", _pdf417_texto())
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "Dayfenix Gabriela",
            "visitor_apellidos": "Valencia Benitez",
            "subject": "cotejo de cédula",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": analizado["numero"],
            "id_tipo": "CC",
            "id_metodo": "pdf417",
            "id_firma": analizado["firma"],
            "id_contenido": _pdf417_texto(),
        },
    )
    assert r.status_code == 200, r.text
    v = r.json()["visit"]
    assert v["id_number"] == "1150940755"
    assert v["id_tipo"] == "CC"
    assert v["id_metodo"] == "pdf417"


def test_visita_residente_con_cedula_de_extranjeria(client):
    login(client, "residente1")
    r = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Ana",
            "visitor_apellidos": "Mora",
            "subject": "visita",
            "visitor_role": "visitante",
            "visitor_celular": "300 123 4567",
            "id_number": "ab 123456",
            "id_tipo": "CE",
            "id_foto_b64": FOTO_DOC,
            "hours": 4,
        },
    )
    assert r.status_code == 200, r.text
    v = r.json()["visit"]
    assert v["id_number"] == "AB123456"
    assert v["id_tipo"] == "CE"
    assert v["id_metodo"] == "foto"


def test_editar_visita_conserva_evidencia_si_no_cambia_el_documento(client):
    login(client, "guarda1")
    analizado = analizar_codigo("CC", _pdf417_texto())
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "Evidencia",
            "visitor_apellidos": "Intacta",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1150940755",
            "id_tipo": "CC",
            "id_metodo": "pdf417",
            "id_firma": analizado["firma"],
            "id_contenido": _pdf417_texto(),
        },
    )
    v = r.json()["visit"]
    r = client.patch(
        f"/api/visits/{v['uuid']}/editar",
        json={
            "visitor_nombres": "Evidencia",
            "visitor_apellidos": "Intacta",
            "subject": "otro asunto",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1150940755",
            "id_tipo": "CC",
            "id_metodo": "",
            "id_firma": "",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["visit"]["id_metodo"] == "pdf417"


def test_editar_visita_cambiar_numero_pasa_a_manual(client):
    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "Cambio",
            "visitor_apellidos": "Numero",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1150940755",
            "id_tipo": "CC",
            "id_metodo": "pdf417",
            "id_contenido": _pdf417_texto(),
        },
    )
    v = r.json()["visit"]
    cambio_sin_evidencia = {
        "visitor_nombres": "Cambio",
        "visitor_apellidos": "Numero",
        "subject": "x",
        "visitor_role": "visitante",
        "tower": "2",
        "apartment": "201",
        "visitor_celular": "300 123 4567",
        "id_number": "99887766",
        "id_tipo": "CC",
        "id_metodo": "",
        "id_firma": "",
    }
    r = client.patch(f"/api/visits/{v['uuid']}/editar", json=cambio_sin_evidencia)
    assert r.status_code == 400
    assert "foto" in r.json()["detail"].lower()
    r = client.patch(
        f"/api/visits/{v['uuid']}/editar",
        json={**cambio_sin_evidencia, "id_foto_b64": FOTO_DOC},
    )
    assert r.status_code == 200, r.text
    v = r.json()["visit"]
    assert v["id_number"] == "99887766"
    assert v["id_metodo"] == "foto"


def test_entrega_paquete_tercero_guarda_tipo_y_metodo(client):
    FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={
            "nombres": "Nuevo",
            "apellidos": "Vecino",
            "tower": "4",
            "apartment": "1005",
            "celular": "311 222 3344",
            "photo_b64": FOTO,
        },
    )
    pkg = r.json()["package"]
    analizado = analizar_codigo("CC", _pdf417_texto())
    r = client.post(
        f"/api/packages/{pkg['uuid']}/entregar",
        json={
            "cedula": analizado["numero"],
            "tipo_documento": "CC",
            "metodo_documento": "pdf417",
            "firma_documento": analizado["firma"],
            "contenido_documento": _pdf417_texto(),
        },
    )
    assert r.status_code == 200, r.text
    entregado = r.json()["package"]
    assert entregado["cedula_tercero"] == "1150940755"
    assert entregado["tipo_doc_tercero"] == "CC"
    assert entregado["metodo_doc_tercero"] == "pdf417"
    assert entregado["firma_doc_tercero"] == analizado["firma"]


def test_entrega_paquete_tercero_rechaza_tipo_invalido(client):
    FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={"nombres": "Tipo", "apellidos": "Invalido", "tower": "4", "apartment": "1005", "celular": "311 222 3344", "photo_b64": FOTO},
    )
    pkg = r.json()["package"]
    r = client.post(
        f"/api/packages/{pkg['uuid']}/entregar",
        json={"cedula": "123456", "tipo_documento": "XX"},
    )
    assert r.status_code == 400
    assert "Tipo de documento" in r.json()["detail"]
    # El paquete sigue en portería tras el rechazo.
    r = client.post(
        f"/api/packages/{pkg['uuid']}/entregar",
        json={"cedula": "1234567", "tipo_documento": "PAS", "metodo_documento": "qr", "firma_documento": "a" * 64},
    )
    assert r.status_code == 400
    r = client.get("/api/packages/terceros", params={"q": "Tipo"})
    assert any(p["uuid"] == pkg["uuid"] for p in r.json()["paquetes"])


def test_pdf417_sin_nulos_extrae_el_numero():
    crudo = re.sub(rb"\x00+", b"", _pdf417_crudo()).decode("latin-1")
    datos = parse_pdf417(crudo)
    assert datos is not None
    assert datos["numero"] == "1150940755"
    assert datos["nombres"] == ""
    assert datos["sin_nombres"] is True
    analizado = analizar_codigo("CC", crudo)
    assert analizado["formato"] == "pdf417"
    assert analizado["numero"] == "1150940755"


def test_mrz_td1_con_texto_alrededor():
    texto = "Encabezado del OCR\n" + _td1() + "\npie de página\n"
    datos = parse_mrz(texto)
    assert datos and datos["numero"] == "1234567890"
    assert datos["nombres"] == "LAURA"


def test_qr_que_empieza_con_letras_de_mrz_se_toma_como_qr():
    texto = "CEDULA-QR-EVIDENCIA-" + "A1b2C3d4" * 5
    datos = analizar_codigo("CC", texto)
    assert datos["formato"] == "qr"
    assert datos["numero"] is None


def test_editar_visita_con_payload_del_cliente_conserva_evidencia(client):
    """El cliente manda tipo, número, método y firma aunque no toque la identificación."""
    login(client, "guarda1")
    analizado = analizar_codigo("CC", _pdf417_texto())
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "Payload",
            "visitor_apellidos": "Cliente",
            "subject": "antes",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1150940755",
            "id_tipo": "CC",
            "id_metodo": "pdf417",
            "id_firma": analizado["firma"],
            "id_contenido": _pdf417_texto(),
        },
    )
    v = r.json()["visit"]
    r = client.patch(
        f"/api/visits/{v['uuid']}/editar",
        json={
            "visitor_nombres": "Payload",
            "visitor_apellidos": "Cliente",
            "subject": "después",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1150940755",
            "id_tipo": "CC",
            "id_metodo": "pdf417",
            "id_firma": analizado["firma"],
        },
    )
    assert r.status_code == 200, r.text
    editada = r.json()["visit"]
    assert editada["id_metodo"] == "pdf417"
    from app.database import SessionLocal
    from app.models import Visit

    with SessionLocal() as db:
        fila = db.query(Visit).filter(Visit.uuid == v["uuid"]).first()
        assert fila.id_metodo == "pdf417"
        assert fila.id_firma == analizado["firma"]
        assert fila.id_tipo == "CC"


def test_cambiar_tipo_en_edicion_descarta_la_firma(client):
    login(client, "guarda1")
    analizado = analizar_codigo("CC", _pdf417_texto())
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "Cambio",
            "visitor_apellidos": "Tipo",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1150940755",
            "id_tipo": "CC",
            "id_metodo": "pdf417",
            "id_firma": analizado["firma"],
            "id_contenido": _pdf417_texto(),
        },
    )
    v = r.json()["visit"]
    r = client.patch(
        f"/api/visits/{v['uuid']}/editar",
        json={
            "visitor_nombres": "Cambio",
            "visitor_apellidos": "Tipo",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1150940755",
            "id_tipo": "PAS",
            "id_metodo": "",
            "id_firma": "",
        },
    )
    assert r.status_code == 400
    r = client.patch(
        f"/api/visits/{v['uuid']}/editar",
        json={
            "visitor_nombres": "Cambio",
            "visitor_apellidos": "Tipo",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1150940755",
            "id_tipo": "PAS",
            "id_foto_b64": FOTO_DOC,
        },
    )
    assert r.status_code == 200, r.text
    editada = r.json()["visit"]
    assert editada["id_tipo"] == "PAS"
    assert editada["id_metodo"] == "foto"


def test_export_excel_incluye_tipo_y_metodo_del_documento(client):
    import io

    import openpyxl

    FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "QA",
            "visitor_apellidos": "Export Doc",
            "subject": "export",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "AB12345",
            "id_tipo": "CE",
            "id_foto_b64": FOTO_DOC,
        },
    )
    assert r.status_code == 200, r.text
    r = client.post(
        "/api/packages/manual",
        json={
            "nombres": "QA",
            "apellidos": "Paquete Export",
            "tower": "4",
            "apartment": "1005",
            "celular": "311 222 3344",
            "description": "QA export doc",
            "photo_b64": FOTO,
        },
    )
    pkg = r.json()["package"]
    r = client.post(
        f"/api/packages/{pkg['uuid']}/entregar",
        json={"cedula": "AB12345", "tipo_documento": "CE", "foto_documento_b64": FOTO_DOC},
    )
    assert r.status_code == 200, r.text

    login(client, "admin1")
    r = client.get("/admin/exportar?ingresos=1&paquetes=1&desde=2020-01-01&hasta=2040-12-31")
    assert r.status_code == 200, r.text
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    hoja = wb["Ingresos"]
    encabezados = [c.value for c in hoja[1]]
    tipo_col = encabezados.index("Tipo de documento")
    metodo_col = encabezados.index("Método de identificación")
    fila = next(f for f in hoja.iter_rows(min_row=2, values_only=True) if f[2] == "QA Export Doc")
    assert fila[tipo_col] == "Cédula de extranjería"
    assert fila[metodo_col] == "foto del documento"

    hoja = wb["Paquetes"]
    encabezados = [c.value for c in hoja[1]]
    tipo_col = encabezados.index("Tipo de documento")
    metodo_col = encabezados.index("Método de identificación")
    fila = next(f for f in hoja.iter_rows(min_row=2, values_only=True) if f[7] == "QA export doc")
    assert fila[tipo_col] == "Cédula de extranjería"
    assert fila[metodo_col] == "foto del documento"


def test_pdf417_sin_nulos_rechaza_bloque_de_digitos_implausible():
    assert parse_pdf417("PubDSK_1" + "1" * 25) is None
    # Un número de 10 dígitos válido sigue pasando.
    assert parse_pdf417("PubDSK_1" + "366525" + "1150940755")["numero"] == "1150940755"


def test_pdf417_con_prefijo_antes_del_encabezado_conserva_desplazamientos():
    datos = parse_pdf417("\ufeff" + _pdf417_texto())
    assert datos is not None
    assert datos["numero"] == "1150940755"
    assert datos["nombres"] == "DAYFENIX GABRIELA"


def test_mrz_td1_dato_opcional_parcial_no_trunca_el_numero():
    # Línea 2 con solo 6 dígitos en los datos opcionales: no debe reemplazar
    # el número validado de la línea 1 ("12").
    l1 = "ICCOL0000000123" + "05001" + "<" * 10
    l2 = "0403151F3203190COL123456<<<<<0"
    l3 = "WALTEROS<<LAURA".ljust(30, "<")
    assert len(l1) == 30 and len(l2) == 30 and len(l3) == 30
    datos = parse_mrz("\n".join([l1, l2, l3]))
    assert datos is not None
    assert datos["numero"] == "12"


def test_editar_visita_cambiar_a_pasaporte_revalida_el_numero(client):
    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "Revalida",
            "visitor_apellidos": "Tipo",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "123",
            "id_tipo": "CC",
            "id_foto_b64": FOTO_DOC,
        },
    )
    assert r.status_code == 200, r.text
    v = r.json()["visit"]
    r = client.patch(
        f"/api/visits/{v['uuid']}/editar",
        json={
            "visitor_nombres": "Revalida",
            "visitor_apellidos": "Tipo",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "123",
            "id_tipo": "PAS",
            "id_foto_b64": FOTO_DOC,
        },
    )
    assert r.status_code == 400
    assert "pasaporte" in r.json()["detail"].lower()


def test_entrega_tercero_revalida_numero_contra_el_tipo(client):
    FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    login(client, "guarda1")
    r = client.post(
        "/api/packages/manual",
        json={"nombres": "Revalida", "apellidos": "Paquete", "tower": "4", "apartment": "1005", "celular": "311 222 3344", "photo_b64": FOTO},
    )
    pkg = r.json()["package"]
    r = client.post(
        f"/api/packages/{pkg['uuid']}/entregar",
        json={"cedula": "123", "tipo_documento": "PAS"},
    )
    assert r.status_code == 400
    assert "pasaporte" in r.json()["detail"].lower()


def test_qr_opaco_con_doble_menor_no_se_toma_por_mrz_invalida():
    texto = "https://example.invalid/qr-opaco?" + "<<" + "A" * 60
    datos = analizar_codigo("CC", texto)
    assert datos["formato"] == "qr"
    assert datos["numero"] is None


def test_editar_visita_legada_con_numero_invalido_conserva_registro(client):
    from app.database import SessionLocal
    from app.models import Visit

    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "Legado",
            "visitor_apellidos": "Invalido",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1234567",
            "id_foto_b64": FOTO_DOC,
        },
    )
    assert r.status_code == 200, r.text
    v = r.json()["visit"]
    with SessionLocal() as db:
        fila = db.query(Visit).filter(Visit.uuid == v["uuid"]).first()
        fila.id_number = "LEG-ABC"  # valor histórico que hoy no cumple el formato
        db.commit()
    login(client, "admin1")
    r = client.patch(
        f"/api/visits/{v['uuid']}/editar",
        json={
            "visitor_nombres": "Legado",
            "visitor_apellidos": "Invalido",
            "subject": "asunto nuevo",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "LEG-ABC",
            "id_tipo": "CC",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["visit"]["id_number"] == "LEG-ABC"


def test_firma_sin_metodo_se_rechaza():
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(numero="1020304050", firma="a" * 64)


def test_pdf417_sin_segundo_nombre():
    crudo = _pdf417_crudo(nom2="")
    for texto in (crudo.decode("latin-1"), re.sub(rb"\x00{2,}", b"\x00", crudo).decode("latin-1")):
        datos = parse_pdf417(texto)
        assert datos is not None
        assert datos["nombres"] == "DAYFENIX"
        assert datos["apellidos"] == "VALENCIA BENITEZ"
        assert datos["fecha_nacimiento"] == "1991-07-29"


def test_mrz_td1_concatenada_con_prefijo():
    texto = "XYZ" + _td1().replace("\n", "")
    datos = parse_mrz(texto)
    assert datos and datos["numero"] == "1234567890"


# --- Verificación posterior del documento ----------------------------------

FOTO_QA = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="


def _crear_tercero(client, nombres="Verifica", apellidos="Documento", descripcion="QA verificación"):
    r = client.post(
        "/api/packages/manual",
        json={
            "nombres": nombres,
            "apellidos": apellidos,
            "tower": "4",
            "apartment": "1005",
            "celular": "311 222 3344",
            "description": descripcion,
            "photo_b64": FOTO_QA,
        },
    )
    assert r.status_code == 200, r.text
    return r.json()["package"]


def _entregar_pdf(client, uuid, *, numero="1150940755", contenido=None):
    return client.post(
        f"/api/packages/{uuid}/entregar",
        json={
            "cedula": numero,
            "tipo_documento": "CC",
            "contenido_documento": _pdf417_texto() if contenido is None else contenido,
        },
    )


def test_mrz_td1_sin_tipo_explicito_se_rechaza():
    with pytest.raises(DocumentoInvalido):
        analizar_codigo(None, _td1())


def test_analizar_codigo_mrz_firma_canonica_ignora_ruido():
    limpio = analizar_codigo("CC", _td1())
    con_ruido = analizar_codigo("CC", "encabezado OCR\n" + _td1() + "\npie")
    assert limpio["formato"] == "mrz"
    assert limpio["firma"] == con_ruido["firma"]
    assert analizar_codigo("PAS", _td3())["firma"] == analizar_codigo("PAS", _td3().replace("\n", ""))["firma"]


def test_analizar_codigo_qr_firma_depende_del_contenido():
    a = analizar_codigo("CC", "https://example.invalid/qr-a-" + "x" * 30)
    b = analizar_codigo("CC", "https://example.invalid/qr-b-" + "x" * 30)
    a2 = analizar_codigo("CC", "https://example.invalid/qr-a-" + "x" * 30)
    assert a["firma"] == a2["firma"]
    assert a["firma"] != b["firma"]


def test_visita_rechaza_metodo_codigo_sin_contenido(client):
    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "Sin",
            "visitor_apellidos": "Contenido",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1150940755",
            "id_tipo": "CC",
            "id_metodo": "qr",
            "id_firma": "a" * 64,
        },
    )
    assert r.status_code == 400
    assert "contenido" in r.json()["detail"].lower()


def test_visita_con_contenido_analiza_en_servidor(client):
    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "Servidor",
            "visitor_apellidos": "Analiza",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1150940755",
            "id_tipo": "CC",
            "id_contenido": _pdf417_texto(),
        },
    )
    assert r.status_code == 200, r.text
    v = r.json()["visit"]
    from app.database import SessionLocal
    from app.models import Visit

    with SessionLocal() as db:
        fila = db.query(Visit).filter(Visit.uuid == v["uuid"]).first()
        assert fila.id_metodo == "pdf417"
        assert fila.id_tipo == "CC"
        assert fila.id_firma == analizar_codigo("CC", _pdf417_texto())["firma"]
    # Un número escrito que no coincide con el código se rechaza.
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "No",
            "visitor_apellidos": "Coincide",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "99887766",
            "id_tipo": "CC",
            "id_contenido": _pdf417_texto(),
        },
    )
    assert r.status_code == 400
    assert "no coincide" in r.json()["detail"].lower()


def test_editar_visita_con_contenido_reanaliza_y_sin_contenido_rechaza_codigo(client):
    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "Manual",
            "visitor_apellidos": "Luego código",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1150940755",
            "id_tipo": "CC",
            "id_foto_b64": FOTO_DOC,
        },
    )
    assert r.status_code == 200, r.text
    v = r.json()["visit"]
    r = client.patch(
        f"/api/visits/{v['uuid']}/editar",
        json={
            "visitor_nombres": "Manual",
            "visitor_apellidos": "Luego código",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1150940755",
            "id_tipo": "CC",
            "id_contenido": _pdf417_texto(),
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["visit"]["id_metodo"] == "pdf417"
    # Cambiar el número con método de código pero sin contenido no se acepta.
    r = client.patch(
        f"/api/visits/{v['uuid']}/editar",
        json={
            "visitor_nombres": "Manual",
            "visitor_apellidos": "Luego código",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "99887766",
            "id_tipo": "CC",
            "id_metodo": "pdf417",
            "id_firma": "a" * 64,
        },
    )
    assert r.status_code == 400
    assert "contenido" in r.json()["detail"].lower()


def test_entrega_tercero_rechaza_codigo_sin_contenido(client):
    login(client, "guarda1")
    pkg = _crear_tercero(client, descripcion="QA sin contenido")
    r = client.post(
        f"/api/packages/{pkg['uuid']}/entregar",
        json={
            "cedula": "1150940755",
            "tipo_documento": "CC",
            "metodo_documento": "qr",
            "firma_documento": "a" * 64,
        },
    )
    assert r.status_code == 400
    assert "contenido" in r.json()["detail"].lower()


def test_entrega_tercero_con_contenido_analiza_en_servidor(client):
    login(client, "guarda1")
    pkg = _crear_tercero(client, descripcion="QA servidor entrega")
    r = _entregar_pdf(client, pkg["uuid"])
    assert r.status_code == 200, r.text
    entregado = r.json()["package"]
    assert entregado["metodo_doc_tercero"] == "pdf417"
    assert entregado["firma_doc_tercero"] == analizar_codigo("CC", _pdf417_texto())["firma"]
    # Número escrito que no coincide con el código.
    pkg2 = _crear_tercero(client, descripcion="QA número no coincide")
    r = _entregar_pdf(client, pkg2["uuid"], numero="99887766")
    assert r.status_code == 400
    assert "no coincide" in r.json()["detail"].lower()


def test_verificar_documento_coincide_no_coincide_y_manual(client):
    login(client, "guarda1")
    pkg = _crear_tercero(client, descripcion="QA verificar")
    assert _entregar_pdf(client, pkg["uuid"]).status_code == 200

    # Coincide con el mismo PDF417; también con la variante sin NUL (firma canónica).
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": _pdf417_texto()},
    )
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ok"] is True and j["verificable"] is True and j["coincide"] is True
    assert j["firma_coincide"] is True and j["tipo_coincide"] is True and j["numero_coincide"] is True
    assert "coincide con la evidencia" in j["mensaje"]
    sin_nulos = re.sub(rb"\x00+", b"", _pdf417_crudo()).decode("latin-1")
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": sin_nulos},
    )
    assert r.status_code == 200 and r.json()["coincide"] is True

    # Otro documento no coincide.
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": _pdf417_texto(numero="51907053")},
    )
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["verificable"] is True and j["coincide"] is False
    assert "no coincide" in j["mensaje"].lower()

    # Historial append-only: quedan las tres verificaciones, en orden.
    from app.database import SessionLocal
    from app.models import EditLog, Package, PackageDocumentCheck

    with SessionLocal() as db:
        fila = db.query(Package).filter(Package.uuid == pkg["uuid"]).first()
        assert not hasattr(fila, "doc_verificado_at")
        ediciones = db.query(EditLog).filter(EditLog.entity_uuid == pkg["uuid"]).all()
        assert sum("cotejo de documento:" in e.cambios for e in ediciones) == 3
        assert any("no coincide (pdf417)" in e.cambios for e in ediciones)
        checks = (
            db.query(PackageDocumentCheck)
            .filter(PackageDocumentCheck.package_id == fila.id)
            .order_by(PackageDocumentCheck.id)
            .all()
        )
        assert len(checks) == 3
        assert [c.coincide for c in checks] == [True, True, False]
        assert len({c.verifier_id for c in checks}) == 1
        assert checks[-1].created_at is not None
        assert all(c.formato == "pdf417" for c in checks)
    # Evidencia manual: no verificable.
    pkg_manual = _crear_tercero(client, descripcion="QA foto sin código")
    r = client.post(
        f"/api/packages/{pkg_manual['uuid']}/entregar",
        json={"cedula": "1020304050", "tipo_documento": "CC", "foto_documento_b64": FOTO_DOC},
    )
    assert r.status_code == 200, r.text
    r = client.post(
        f"/api/packages/{pkg_manual['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": _pdf417_texto()},
    )
    assert r.status_code == 200
    j = r.json()
    assert j["verificable"] is False and j["coincide"] is False
    assert "foto de soporte" in j["mensaje"].lower()

    # Un residente no puede verificar.
    login(client, "residente1")
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": _pdf417_texto()},
    )
    assert r.status_code == 403

    # Administración sí puede.
    login(client, "admin1")
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": _pdf417_texto()},
    )
    assert r.status_code == 200 and r.json()["coincide"] is True
    with SessionLocal() as db:
        fila = db.query(Package).filter(Package.uuid == pkg["uuid"]).first()
        checks = (
            db.query(PackageDocumentCheck)
            .filter(PackageDocumentCheck.package_id == fila.id)
            .order_by(PackageDocumentCheck.id)
            .all()
        )
        assert len(checks) == 4 and checks[-1].coincide is True
        assert len({c.verifier_id for c in checks}) == 2


def test_verificar_documento_rechaza_codigo_invalido_o_sin_documento(client):
    login(client, "guarda1")
    pkg = _crear_tercero(client, descripcion="QA en portería")
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": _pdf417_texto()},
    )
    assert r.status_code == 400
    pkg2 = _crear_tercero(client, descripcion="QA código inválido")
    assert _entregar_pdf(client, pkg2["uuid"]).status_code == 200
    r = client.post(
        f"/api/packages/{pkg2['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": "   "},
    )
    assert r.status_code == 400


def test_verificacion_visible_en_admin_residente_y_excel(client):
    import io

    import openpyxl

    login(client, "guarda1")
    pkg = _crear_tercero(client, descripcion="QA visible verificación")
    assert _entregar_pdf(client, pkg["uuid"]).status_code == 200
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": _pdf417_texto()},
    )
    assert r.status_code == 200 and r.json()["coincide"] is True

    login(client, "admin1")
    r = client.get("/admin/historial?tipo=paquetes&q=" + pkg["short_code"])
    assert r.status_code == 200
    page = r.text
    assert "Documento por código" in page
    assert "Documento cotejado: coincide" in page
    assert "Cotejar documento" in page
    assert f'data-verificar-documento="{pkg["uuid"]}"' in page
    assert 'data-contexto="Paquete ' in page

    r = client.get("/admin/exportar?paquetes=1&desde=2020-01-01&hasta=2040-12-31")
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    hoja = wb["Paquetes"]
    encabezados = [c.value for c in hoja[1]]
    ver_col = encabezados.index("Verificación del documento")
    fila = next(f for f in hoja.iter_rows(min_row=2, values_only=True) if f[7] == "QA visible verificación")
    assert fila[ver_col] == "coincide"
    assert fila[encabezados.index("Verificada por")] == "Guarda de Turno"
    assert fila[encabezados.index("Formato verificado")] == "código PDF417"
    assert fila[encabezados.index("N.º de verificaciones")] == 1
    assert fila[encabezados.index("Verificada el")]

    # Asignar el paquete al residente no borra la evidencia; el residente ve el
    # resumen sin el número de documento.
    r = client.post(
        f"/api/packages/{pkg['uuid']}/asignar",
        json={"username": "residente1"},
    )
    assert r.status_code == 200, r.text
    login(client, "residente1")
    r = client.get("/residente")
    assert r.status_code == 200
    page = r.text
    assert "Documento de quien reclamó: C.C. · recibido por código de la cédula" in page
    assert "Cotejo posterior: coincide" in page
    assert "1150940755" not in page


def test_residente_no_recibe_documento_ni_firma_en_acciones(client):
    """Confirmar, disputar y resolver devuelven el paquete sin cédula ni firma."""
    login(client, "guarda1")
    pkg1 = _crear_tercero(client, descripcion="QA privacidad confirmar")
    pkg2 = _crear_tercero(client, descripcion="QA privacidad disputar")
    for pkg in (pkg1, pkg2):
        assert _entregar_pdf(client, pkg["uuid"]).status_code == 200
    login(client, "admin1")
    for pkg in (pkg1, pkg2):
        r = client.post(f"/api/packages/{pkg['uuid']}/asignar", json={"username": "residente1"})
        assert r.status_code == 200, r.text
    login(client, "residente1")
    r = client.post(f"/api/packages/{pkg1['uuid']}/confirmar")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ok"] is True
    assert "cedula_tercero" not in j["package"]
    assert "firma_doc_tercero" not in j["package"]
    assert "1150940755" not in r.text
    r = client.post(f"/api/packages/{pkg2['uuid']}/disputar")
    assert r.status_code == 200, r.text
    j = r.json()
    assert "cedula_tercero" not in j["package"]
    assert "firma_doc_tercero" not in j["package"]
    assert "1150940755" not in r.text
    r = client.post(f"/api/packages/{pkg2['uuid']}/resolver")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ok"] is True
    assert "cedula_tercero" not in j["package"]
    assert "firma_doc_tercero" not in j["package"]
    assert "1150940755" not in r.text


def test_guarda_ve_disputas_de_dias_anteriores(client):
    from datetime import timedelta

    from app.database import SessionLocal
    from app.models import Package, utcnow

    login(client, "guarda1")
    pkg = _crear_tercero(client, descripcion="QA disputa vieja")
    assert _entregar_pdf(client, pkg["uuid"]).status_code == 200
    login(client, "admin1")
    r = client.post(f"/api/packages/{pkg['uuid']}/asignar", json={"username": "residente1"})
    assert r.status_code == 200, r.text
    login(client, "residente1")
    r = client.post(f"/api/packages/{pkg['uuid']}/disputar")
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        fila = db.query(Package).filter(Package.uuid == pkg["uuid"]).first()
        fila.delivered_at = utcnow() - timedelta(days=2)
        db.commit()
    login(client, "guarda1")
    page = client.get("/guarda/paquetes").text
    assert "Disputas abiertas" in page
    assert f'data-resolver="{pkg["uuid"]}"' in page
    assert f'data-verificar-documento="{pkg["uuid"]}"' in page
    assert "Cotejar documento" in page
    assert "QA disputa vieja" in page


def test_entrega_y_verificacion_con_qr_y_mrz(client):
    login(client, "guarda1")
    qr = "https://example.invalid/qr-cifrado-" + "z" * 64
    pkg = _crear_tercero(client, descripcion="QA verificación QR")
    r = client.post(
        f"/api/packages/{pkg['uuid']}/entregar",
        json={
            "cedula": "1020304050",
            "tipo_documento": "CC",
            "contenido_documento": qr,
        },
    )
    assert r.status_code == 200, r.text
    entregado = r.json()["package"]
    assert entregado["metodo_doc_tercero"] == "qr"
    assert entregado["firma_doc_tercero"] == analizar_codigo("CC", qr)["firma"]
    # El QR no trae el número en claro: sin número no se declara coincidencia.
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": qr},
    )
    assert r.status_code == 200
    j = r.json()
    assert j["requiere_numero"] is True and j["coincide"] is False
    assert j["numero_coincide"] is None and j["firma_coincide"] is True
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": qr, "numero": "1020304050"},
    )
    assert r.status_code == 200 and r.json()["coincide"] is True
    assert r.json()["numero_coincide"] is True
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": qr, "numero": "999999"},
    )
    assert r.status_code == 200 and r.json()["coincide"] is False
    assert r.json()["numero_coincide"] is False
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": "https://example.invalid/qr-otro-" + "z" * 64, "numero": "1020304050"},
    )
    assert r.status_code == 200 and r.json()["coincide"] is False
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CE", "contenido": qr, "numero": "1020304050"},
    )
    assert r.status_code == 200 and r.json()["coincide"] is False
    assert r.json()["tipo_coincide"] is False

    # MRZ TD3 de pasaporte: se registra y se verifica de nuevo.
    pkg_pas = _crear_tercero(client, descripcion="QA verificación pasaporte")
    r = client.post(
        f"/api/packages/{pkg_pas['uuid']}/entregar",
        json={
            "cedula": "AB1234567",
            "tipo_documento": "PAS",
            "contenido_documento": _td3(),
        },
    )
    assert r.status_code == 200, r.text
    j = r.json()["package"]
    assert j["tipo_doc_tercero"] == "PAS"
    assert j["metodo_doc_tercero"] == "mrz"
    r = client.post(
        f"/api/packages/{pkg_pas['uuid']}/verificar-documento",
        json={"tipo": "PAS", "contenido": _td3()},
    )
    assert r.status_code == 200 and r.json()["coincide"] is True
    r = client.post(
        f"/api/packages/{pkg_pas['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": _td3()},
    )
    # La MRZ TD3 identifica el pasaporte aunque la petición pida comparar como CC.
    assert r.status_code == 200 and r.json()["coincide"] is True
    assert r.json()["tipo"] == "PAS" and r.json()["tipo_coincide"] is True


def test_contenido_solo_nul_no_acepta_firma_del_cliente(client):
    """Un contenido no vacío aunque sea solo NUL siempre pasa por el analizador."""
    login(client, "guarda1")
    firma_cliente = "a" * 64
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "Nul",
            "visitor_apellidos": "Cliente",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1020304050",
            "id_tipo": "CC",
            "id_metodo": "qr",
            "id_firma": firma_cliente,
            "id_contenido": "\x00\x00",
        },
    )
    assert r.status_code == 400
    assert "contenido" in r.json()["detail"].lower()

    base = {
        "visitor_nombres": "Nul",
        "visitor_apellidos": "Cliente",
        "subject": "x",
        "visitor_role": "visitante",
        "tower": "2",
        "apartment": "201",
        "visitor_celular": "300 123 4567",
        "id_number": "1020304050",
        "id_tipo": "CC",
    }
    r = client.post("/api/visits/manual", json={**base, "id_foto_b64": FOTO_DOC})
    assert r.status_code == 200, r.text
    r = client.patch(
        f"/api/visits/{r.json()['visit']['uuid']}/editar",
        json={
            **base,
            "id_metodo": "qr",
            "id_firma": firma_cliente,
            "id_contenido": "\x00\x00",
        },
    )
    assert r.status_code == 400
    assert "contenido" in r.json()["detail"].lower()

    pkg = _crear_tercero(client, descripcion="QA NUL cliente")
    r = client.post(
        f"/api/packages/{pkg['uuid']}/entregar",
        json={
            "cedula": "1020304050",
            "tipo_documento": "CC",
            "metodo_documento": "qr",
            "firma_documento": firma_cliente,
            "contenido_documento": "\x00\x00",
        },
    )
    assert r.status_code == 400
    assert "contenido" in r.json()["detail"].lower()


def test_verificar_documento_valida_largo_y_formato(client):
    login(client, "guarda1")
    pkg = _crear_tercero(client, descripcion="QA verificación largo")
    assert _entregar_pdf(client, pkg["uuid"]).status_code == 200
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": "x" * 4097},
    )
    assert r.status_code == 422

    qr = "https://example.invalid/qr-codigo-" + "z" * 40
    pkg_qr = _crear_tercero(client, descripcion="QA verificación formato")
    r = client.post(
        f"/api/packages/{pkg_qr['uuid']}/entregar",
        json={"cedula": "1020304050", "tipo_documento": "CC", "contenido_documento": qr},
    )
    assert r.status_code == 200, r.text
    from app.database import SessionLocal
    from app.models import Package

    with SessionLocal() as db:
        fila = db.query(Package).filter(Package.uuid == pkg_qr["uuid"]).first()
        fila.metodo_doc_tercero = "pdf417"
        db.commit()
    r = client.post(
        f"/api/packages/{pkg_qr['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": qr},
    )
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["formato_coincide"] is False and j["coincide"] is False
    assert "otro formato" in j["mensaje"].lower()


def test_verificar_documento_acepta_firma_legada_del_contenido_crudo(client):
    from app.documentos import firma_codigo
    from app.database import SessionLocal
    from app.models import Package

    login(client, "guarda1")
    pkg = _crear_tercero(client, descripcion="QA firma legada")
    assert _entregar_pdf(client, pkg["uuid"]).status_code == 200
    with SessionLocal() as db:
        fila = db.query(Package).filter(Package.uuid == pkg["uuid"]).first()
        fila.firma_doc_tercero = firma_codigo(_pdf417_texto())
        db.commit()
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": _pdf417_texto()},
    )
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["coincide"] is True and j["firma_legada"] is True
    assert j["firma_coincide"] is True
    from app.models import EditLog

    with SessionLocal() as db:
        edicion = (
            db.query(EditLog)
            .filter(EditLog.entity_uuid == pkg["uuid"])
            .order_by(EditLog.id.desc())
            .first()
        )
        assert "firma legada" in edicion.cambios


# --- Foto de soporte del documento (issue #210) ---------------------------

def _crear_visita_manual_ok(client, *, nombres="Foto", apellidos="Soporte", extra=None):
    payload = {
        "visitor_nombres": nombres,
        "visitor_apellidos": apellidos,
        "subject": "x",
        "visitor_role": "visitante",
        "tower": "2",
        "apartment": "201",
        "visitor_celular": "300 123 4567",
        "id_number": "1020304050",
        "id_tipo": "CC",
        "id_foto_b64": FOTO_DOC,
    }
    if extra:
        payload.update(extra)
    return client.post("/api/visits/manual", json=payload)


def test_registro_manual_exige_evidencia_y_foto_cifrada(client):
    from app.database import SessionLocal
    from app.evidencia_foto import descifrar_foto_documento
    from app.models import DocumentEvidencePhoto, Visit

    login(client, "guarda1")
    base = {
        "visitor_nombres": "Sin",
        "visitor_apellidos": "Evidencia",
        "subject": "x",
        "visitor_role": "visitante",
        "tower": "2",
        "apartment": "201",
        "visitor_celular": "300 123 4567",
    }
    r = client.post("/api/visits/manual", json=base)
    assert r.status_code == 400
    assert "evidencia" in r.json()["detail"].lower() or "foto" in r.json()["detail"].lower()
    r = client.post(
        "/api/visits/manual", json={**base, "id_number": "1020304050", "id_tipo": "CC"}
    )
    assert r.status_code == 400

    r = _crear_visita_manual_ok(client)
    assert r.status_code == 200, r.text
    visit = r.json()["visit"]
    assert visit["id_metodo"] == "foto"
    assert visit["id_number"] == "1020304050"

    with SessionLocal() as db:
        fila = db.query(Visit).filter(Visit.uuid == visit["uuid"]).first()
        assert fila.id_firma is not None
        foto = (
            db.query(DocumentEvidencePhoto)
            .filter(DocumentEvidencePhoto.entity_uuid == visit["uuid"])
            .first()
        )
        assert foto is not None
        assert foto.image[:7] != b"\x89PNG\r\n\x1a"  # no es la imagen cruda
        jpeg = descifrar_foto_documento(foto.image)
        assert jpeg and jpeg[:2] == b"\xff\xd8"
        assert FOTO_DOC.encode() not in foto.image

    # La foto se sirve solo a guarda/admin del conjunto, con no-store.
    r = client.get(f"/api/visits/{visit['uuid']}/documento-foto")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/jpeg")
    assert "no-store" in r.headers.get("cache-control", "")
    assert r.content[:2] == b"\xff\xd8"
    page = client.get("/guarda").text
    assert f"/api/visits/{visit['uuid']}/documento-foto" in page
    assert "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB" not in page

    login(client, "residente1")
    assert client.get(f"/api/visits/{visit['uuid']}/documento-foto").status_code == 403
    login(client, "admin1")
    assert client.get(f"/api/visits/{visit['uuid']}/documento-foto").status_code == 200


def test_paquete_tercero_exige_codigo_o_foto_y_privacidad(client):
    from app.database import SessionLocal
    from app.evidencia_foto import descifrar_foto_documento
    from app.models import DocumentEvidencePhoto, Package

    login(client, "guarda1")
    pkg = _crear_tercero(client, descripcion="QA foto paquete")
    r = client.post(
        f"/api/packages/{pkg['uuid']}/entregar",
        json={"cedula": "1020304050", "tipo_documento": "CC"},
    )
    assert r.status_code == 400
    assert "cédula" in r.json()["detail"].lower() or "documento" in r.json()["detail"].lower()
    r = client.post(
        f"/api/packages/{pkg['uuid']}/entregar",
        json={
            "cedula": "1020304050",
            "tipo_documento": "CC",
            "foto_documento_b64": FOTO_DOC,
        },
    )
    assert r.status_code == 200, r.text
    j = r.json()["package"]
    assert j["metodo_doc_tercero"] == "foto"
    assert j["firma_doc_tercero"]

    with SessionLocal() as db:
        foto = (
            db.query(DocumentEvidencePhoto)
            .filter(DocumentEvidencePhoto.entity_uuid == pkg["uuid"])
            .first()
        )
        assert foto is not None
        assert descifrar_foto_documento(foto.image)[:2] == b"\xff\xd8"
        p = db.query(Package).filter(Package.uuid == pkg["uuid"]).first()
        assert p.firma_doc_tercero == j["firma_doc_tercero"]
        assert not hasattr(p, "foto_doc_tercero")

    # El cotejo de código no está disponible para una foto, y la foto no se expone al residente.
    r = client.post(
        f"/api/packages/{pkg['uuid']}/verificar-documento",
        json={"tipo": "CC", "contenido": _pdf417_texto()},
    )
    assert r.status_code == 200
    assert r.json()["verificable"] is False
    assert "foto de soporte" in r.json()["mensaje"].lower()
    assert client.get(f"/api/packages/{pkg['uuid']}/documento-foto").status_code == 200
    login(client, "residente1")
    r = client.post(f"/api/packages/{pkg['uuid']}/asignar", json={"username": "residente1"})
    assert r.status_code == 403
    # El residente no ve el endpoint ni el enlace de la foto de soporte.
    page = client.get("/residente").text
    assert "/documento-foto" not in page
    assert client.get(f"/api/packages/{pkg['uuid']}/documento-foto").status_code == 403
    login(client, "admin1")
    assert client.get(f"/api/packages/{pkg['uuid']}/documento-foto").status_code == 200


def test_foto_pasaporte_y_retencion_12_meses(client):
    from datetime import timedelta

    from app.database import SessionLocal
    from app.models import DocumentEvidencePhoto, Visit
    from app.routers.api import limpiar_fotos_documento_vencidas
    from app.utils import utcnow

    login(client, "guarda1")
    r = _crear_visita_manual_ok(
        client,
        nombres="Pasaporte",
        apellidos="Foto",
        extra={"id_number": "AB1234567", "id_tipo": "PAS"},
    )
    assert r.status_code == 200, r.text
    visit = r.json()["visit"]
    assert visit["id_tipo"] == "PAS" and visit["id_metodo"] == "foto"
    with SessionLocal() as db:
        foto = (
            db.query(DocumentEvidencePhoto)
            .filter(DocumentEvidencePhoto.entity_uuid == visit["uuid"])
            .first()
        )
        assert foto is not None
        assert foto.expires_at > utcnow() + timedelta(days=360)
        foto.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
        assert limpiar_fotos_documento_vencidas(db) >= 1
        assert (
            db.query(DocumentEvidencePhoto)
            .filter(DocumentEvidencePhoto.entity_uuid == visit["uuid"])
            .first()
            is None
        )
        assert db.query(Visit).filter(Visit.uuid == visit["uuid"]).first() is not None


def test_foto_invalida_rechazada(client):
    login(client, "guarda1")
    r = _crear_visita_manual_ok(client, extra={"id_foto_b64": "data:text/plain;base64,AAAA"})
    assert r.status_code == 400
    assert "foto" in r.json()["detail"].lower()


def test_editar_conserva_foto_y_exige_nueva_al_cambiar_documento(client):
    from app.database import SessionLocal
    from app.models import DocumentEvidencePhoto

    login(client, "guarda1")
    r = _crear_visita_manual_ok(client)
    assert r.status_code == 200, r.text
    visit = r.json()["visit"]
    # Editar otro campo sin tocar la identificación conserva la foto.
    r = client.patch(
        f"/api/visits/{visit['uuid']}/editar",
        json={
            "visitor_nombres": "Foto",
            "visitor_apellidos": "Soporte",
            "subject": "otro asunto",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1020304050",
            "id_tipo": "CC",
        },
    )
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        assert (
            db.query(DocumentEvidencePhoto)
            .filter(DocumentEvidencePhoto.entity_uuid == visit["uuid"])
            .count()
            == 1
        )
    # Cambiar el número sin evidencia nueva se rechaza.
    r = client.patch(
        f"/api/visits/{visit['uuid']}/editar",
        json={
            "visitor_nombres": "Foto",
            "visitor_apellidos": "Soporte",
            "subject": "otro asunto",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "99887766",
            "id_tipo": "CC",
        },
    )
    assert r.status_code == 400
    # Con foto nueva sí se actualiza.
    r = client.patch(
        f"/api/visits/{visit['uuid']}/editar",
        json={
            "visitor_nombres": "Foto",
            "visitor_apellidos": "Soporte",
            "subject": "otro asunto",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "99887766",
            "id_tipo": "CC",
            "id_foto_b64": FOTO_DOC,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["visit"]["id_number"] == "99887766"
    assert r.json()["visit"]["id_metodo"] == "foto"


def test_codigo_con_foto_opcional_conserva_firma_de_codigo(client):
    login(client, "guarda1")
    r = client.post(
        "/api/visits/manual",
        json={
            "visitor_nombres": "Codigo",
            "visitor_apellidos": "Con Foto",
            "subject": "x",
            "visitor_role": "visitante",
            "tower": "2",
            "apartment": "201",
            "visitor_celular": "300 123 4567",
            "id_number": "1150940755",
            "id_tipo": "CC",
            "id_contenido": _pdf417_texto(),
            "id_foto_b64": FOTO_DOC,
        },
    )
    assert r.status_code == 200, r.text
    v = r.json()["visit"]
    assert v["id_metodo"] == "pdf417"
    from app.database import SessionLocal
    from app.models import DocumentEvidencePhoto, Visit

    with SessionLocal() as db:
        fila = db.query(Visit).filter(Visit.uuid == v["uuid"]).first()
        assert fila.id_firma == analizar_codigo("CC", _pdf417_texto())["firma"]
        assert (
            db.query(DocumentEvidencePhoto)
            .filter(DocumentEvidencePhoto.entity_uuid == v["uuid"])
            .count()
            == 1
        )


def test_visita_residente_acepta_solo_numero_como_referencia(client):
    from app.database import SessionLocal
    from app.models import DocumentEvidencePhoto, Visit

    login(client, "residente1")
    r = client.post(
        "/api/visits",
        json={
            "visitor_nombres": "Solo",
            "visitor_apellidos": "Numero",
            "subject": "visita con número",
            "visitor_role": "visitante",
            "visitor_celular": "300 123 4567",
            "id_number": "1020304050",
            "id_tipo": "CC",
            "hours": 4,
        },
    )
    assert r.status_code == 200, r.text
    v = r.json()["visit"]
    assert v["id_number"] == "1020304050"
    assert v["id_tipo"] == "CC"
    assert v["id_metodo"] == "manual"
    with SessionLocal() as db:
        fila = db.query(Visit).filter(Visit.uuid == v["uuid"]).first()
        assert fila.id_firma is None
        assert db.query(DocumentEvidencePhoto).filter(DocumentEvidencePhoto.entity_uuid == v["uuid"]).count() == 0


def test_residente_ve_campo_solo_numero_sin_escanear_ni_foto(client):
    login(client, "residente1")
    page = client.get("/residente").text
    assert 'data-solo-numero="1"' in page
    assert 'data-con-escaneo="0"' in page
    assert 'data-con-foto="0"' in page
    assert "No necesitas escanear ni tomar foto" in page
