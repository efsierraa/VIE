"""País por conjunto (#226): catálogo, validación, migración, permisos y render.

La lista inicial habilita Colombia (CO), México (MX), Estados Unidos (US), Canadá (CA) y Brasil (BR).
Estas pruebas comprueban que el perfil del país gobierna celular, documentos,
zona horaria y textos, que los registros históricos no se revalidan al editar
otros campos, que solo el superadministrador cambia el país y que la interfaz
lo muestra donde acordó.
"""
from __future__ import annotations

import dataclasses
import html
import json
import re
import shutil
import subprocess
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from conftest import conjunto_test_id, crear_cuenta_activa, login
from app import main as main_mod
from app import i18n, paises, recordatorios
from app.auth import hash_password
from app.contactos import ContactoInvalido, celular_para_whatsapp, normalizar_celular
from app.database import SessionLocal
from app.documentos import (
    DocumentoInvalido,
    analizar_codigo,
    etiqueta_tipo,
    nombre_tipo,
    normalizar_documento,
    normalizar_numero,
    normalizar_tipo,
)
from app.main import app
from app.models import (
    CODIGO_PLATAFORMA,
    ROLE_SUPERADMIN,
    Conjunto,
    EditLog,
    Organization,
    User,
    Visit,
)
from app.utils import utcnow


def _perfil_prueba(codigo: str = "XX") -> paises.PerfilPais:
    return dataclasses.replace(
        paises.obtener_perfil("CO"),
        codigo=codigo,
        nombre="País de prueba",
        prefijo="99",
        zona_horaria="UTC",
    )


def _limpiar_organizacion(org_id: int, super_id: int) -> None:
    with SessionLocal() as db:
        ids_conj = [fila[0] for fila in db.query(Conjunto.id).filter(Conjunto.organization_id == org_id).all()]
        for cid in ids_conj:
            db.query(EditLog).filter(EditLog.conjunto_id == cid).delete(synchronize_session=False)
            db.query(User).filter(User.conjunto_id == cid).delete(synchronize_session=False)
        db.query(Conjunto).filter(Conjunto.organization_id == org_id).delete(synchronize_session=False)
        db.query(User).filter(User.id == super_id).delete(synchronize_session=False)
        db.query(Organization).filter(Organization.id == org_id).delete(synchronize_session=False)
        db.commit()


def _crear_escenario_plataforma():
    sufijo = uuid4().hex[:6]
    with SessionLocal() as db:
        org = Organization(name=f"Org País {sufijo}")
        db.add(org)
        db.flush()
        superadmin = User(
            username=f"superpais{sufijo}",
            password_hash=hash_password("claveSuper1"),
            nombres="Súper",
            apellidos="País",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add(superadmin)
        db.commit()
        return {
            "sufijo": sufijo,
            "org_id": org.id,
            "super_usuario": superadmin.username,
            "super_id": superadmin.id,
        }


def test_perfil_json_degrada_codigo_historico_a_colombia():
    assert paises.perfil_seguro("ZZ").codigo == "CO"
    cfg = json.loads(paises.perfil_json("ZZ"))
    assert cfg["codigo"] == "CO"
    assert cfg["nombre"] == "Colombia"
    assert cfg["tipos"][0]["valor"] == "CC"


def test_catalogo_inicial_incluye_co_mx_us_ca_br_y_rechaza_codigo_desconocido():
    assert paises.PAIS_DEFECTO == "CO"
    with pytest.raises(paises.PaisInvalido):
        paises.normalizar_codigo_pais("", defecto="XX")
    assert [p.codigo for p in paises.paises_habilitados()] == ["CO", "MX", "US", "CA", "BR"]
    perfil = paises.obtener_perfil()
    assert perfil.codigo == "CO"
    assert perfil.nombre == "Colombia"
    assert perfil.prefijo == "57"
    assert perfil.zona_horaria == "America/Bogota"
    assert perfil.placeholder_celular == "Ej: 300 123 4567"
    assert perfil.tipos_documento == ("CC", "CE", "PAS")
    assert perfil.tipo_documento_defecto == "CC"
    assert perfil.etiqueta == "Colombia (+57)"
    assert paises.normalizar_codigo_pais(" co ") == "CO"
    assert paises.normalizar_codigo_pais(" mx ") == "MX"
    assert paises.normalizar_codigo_pais("us") == "US"
    assert paises.normalizar_codigo_pais(" ca ") == "CA"
    assert paises.normalizar_codigo_pais(" br ") == "BR"
    assert paises.opciones_pais() == [
        {"codigo": "CO", "nombre": "Colombia", "prefijo": "57", "etiqueta": "Colombia (+57)"},
        {"codigo": "MX", "nombre": "México", "prefijo": "52", "etiqueta": "México (+52)"},
        {"codigo": "US", "nombre": "Estados Unidos", "prefijo": "1", "etiqueta": "Estados Unidos (+1)"},
        {"codigo": "CA", "nombre": "Canadá", "prefijo": "1", "etiqueta": "Canadá (+1)"},
        {"codigo": "BR", "nombre": "Brasil", "prefijo": "55", "etiqueta": "Brasil (+55)"},
    ]
    with pytest.raises(paises.PaisInvalido):
        paises.validar_codigo_pais("XX")
    with pytest.raises(paises.PaisInvalido):
        paises.obtener_perfil("ZZ")


def test_configuracion_js_reproduce_textos_y_tipos_de_colombia():
    cfg = paises.perfil_ui("CO")
    assert json.loads(paises.perfil_json("CO")) == cfg
    assert cfg["codigo"] == "CO"
    assert cfg["etiquetas_tipo"] == {
        "CC": "C.C.",
        "CE": "C.E.",
        "PAS": "Pasaporte",
        "CPF": "CPF",
        "RG": "RG",
        "CNH": "CNH",
        "INE": "INE",
        "CURP": "CURP",
        "PID": "ID provincial",
        "DL": "Licencia",
        "ID": "ID estatal",
    }
    tipos = {t["valor"]: t for t in cfg["tipos"]}
    assert list(tipos) == ["CC", "CE", "PAS"]
    assert tipos["CC"]["con_lector"] is True
    assert tipos["CC"]["input_mode"] == "numeric"
    assert tipos["CC"]["escanear"] == "Escanear código de la cédula"
    assert tipos["CC"]["pista_numero"] == "Ej: 1020304050"
    assert tipos["CE"]["escanear"] == "Escanear código de la cédula de extranjería"
    assert tipos["PAS"]["con_lector"] is False
    assert tipos["PAS"]["solo_manual"] is True
    assert tipos["PAS"]["foto_boton"] == "Tomar foto del pasaporte"
    assert "chip NFC" in tipos["PAS"]["ayuda_manual"]


def test_celular_colombiano_e_internacional_segun_perfil():
    assert normalizar_celular("300 123 4567") == "573001234567"
    assert normalizar_celular("+57 300 123 4567") == "573001234567"
    assert normalizar_celular("3001234") == "3001234"
    assert normalizar_celular("12345678901234") == "12345678901234"
    assert normalizar_celular("5712345678") == "5712345678"
    assert celular_para_whatsapp("5712345678") is None
    assert celular_para_whatsapp("300 123 4567") == "573001234567"
    assert celular_para_whatsapp("+57 300 123 4567") == "573001234567"
    assert celular_para_whatsapp("601 555 0000") is None
    assert celular_para_whatsapp("3001234") is None
    assert celular_para_whatsapp("571234567890") is None  # 57 + fijo, no móvil
    assert celular_para_whatsapp("573001234567") == "573001234567"
    assert celular_para_whatsapp("12345678901") == "12345678901"  # internacional explícito
    assert celular_para_whatsapp("123456789012345") == "123456789012345"
    with pytest.raises(ContactoInvalido):
        normalizar_celular("12")
    with pytest.raises(paises.PaisInvalido):
        normalizar_celular("300 123 4567", "XX")

    perfil = dataclasses.replace(
        paises.obtener_perfil("CO"),
        prefijo="99",
        longitud_nacional=8,
        movil_nacional_empieza="7",
        min_digitos_contacto=7,
        max_digitos_contacto=15,
        min_digitos_whatsapp=8,
        max_digitos_whatsapp=15,
    )
    assert normalizar_celular("71234567", perfil) == "9971234567"
    assert celular_para_whatsapp("71234567", perfil) == "9971234567"
    assert celular_para_whatsapp("61234567", perfil) is None
    assert normalizar_celular("99123456", perfil) == "99123456"
    assert celular_para_whatsapp("99123456", perfil) is None


def test_celular_mexicano_y_estadounidense_segun_perfil():
    assert normalizar_celular("55 1234 5678", "MX") == "525512345678"
    assert celular_para_whatsapp("55 1234 5678", "MX") == "525512345678"
    assert normalizar_celular("+52 55 1234 5678", "MX") == "525512345678"
    assert normalizar_celular("5212345678", "MX") == "525212345678"
    assert celular_para_whatsapp("525512345678", "MX") == "525512345678"
    assert celular_para_whatsapp("12345678901", "MX") == "12345678901"
    assert celular_para_whatsapp("123456789012345", "MX") == "123456789012345"
    with pytest.raises(ContactoInvalido):
        normalizar_celular("12", "MX")

    assert normalizar_celular("212 555 1234", "US") == "12125551234"
    assert celular_para_whatsapp("212 555 1234", "US") == "12125551234"
    assert normalizar_celular("+1 (212) 555-1234", "US") == "12125551234"
    assert normalizar_celular("12125551234", "US") == "12125551234"
    assert celular_para_whatsapp("12125551234", "US") == "12125551234"
    assert celular_para_whatsapp("12345678901", "US") == "12345678901"
    assert celular_para_whatsapp("123456789012345", "US") == "123456789012345"


def test_celular_canadiense_comparte_indicativo_con_ee_uu():
    perfiles = paises.obtener_perfil("CA")
    assert perfiles.prefijo == "1"
    assert perfiles.longitud_nacional == 10
    assert perfiles.movil_nacional_empieza == ""
    assert perfiles.ambiguo_nacional is False
    assert perfiles.min_digitos_contacto == 7 and perfiles.max_digitos_contacto == 15
    assert perfiles.min_digitos_whatsapp == 10 and perfiles.max_digitos_whatsapp == 15
    # Un nacional de 10 dígitos recibe 1 en ambos países y no se distingue por
    # los dígitos: el mismo contacto se normaliza igual en US y en CA.
    for codigo in ("CA", "US"):
        assert normalizar_celular("416 555 1234", codigo) == "14165551234"
        assert celular_para_whatsapp("416 555 1234", codigo) == "14165551234"
        assert normalizar_celular("+1 (416) 555-1234", codigo) == "14165551234"
        assert normalizar_celular("14165551234", codigo) == "14165551234"
        assert celular_para_whatsapp("14165551234", codigo) == "14165551234"
        assert celular_para_whatsapp("12345678901", codigo) == "12345678901"
        assert celular_para_whatsapp("123456789012345", codigo) == "123456789012345"
    assert normalizar_celular("212 555 1234", "CA") == "12125551234"
    assert normalizar_celular("416 555 1234", "US") == "14165551234"
    with pytest.raises(ContactoInvalido):
        normalizar_celular("12", "CA")


def test_documentos_mexico_y_estados_unidos():
    assert paises.obtener_perfil("MX").tipos_documento == ("INE", "CURP", "PAS")
    assert paises.obtener_perfil("MX").tipo_documento_defecto == "INE"
    assert paises.obtener_perfil("US").tipos_documento == ("DL", "ID", "PAS")
    assert paises.obtener_perfil("US").tipo_documento_defecto == "DL"
    assert normalizar_tipo(None, pais="MX") == "INE"
    assert normalizar_tipo(None, pais="US") == "DL"
    assert normalizar_documento(tipo="INE", numero="lmgdjn80010101m100", pais="MX") == (
        "INE", "LMGDJN80010101M100", "manual", None,
    )
    assert normalizar_documento(tipo="CURP", numero="gode561231hdfrrn09", pais="MX") == (
        "CURP", "GODE561231HDFRRN09", "manual", None,
    )
    assert normalizar_documento(tipo="DL", numero="a1234567", pais="US") == (
        "DL", "A1234567", "manual", None,
    )
    assert normalizar_documento(tipo="ID", numero="123456789", pais="US") == (
        "ID", "123456789", "manual", None,
    )
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(tipo="CURP", numero="GODE561231HDFRRN0", pais="MX")
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(tipo="DL", numero="AB", pais="US")
    for pais in ("MX", "US", "CA", "BR"):
        cfg = paises.perfil_ui(pais)
        for tipo in cfg["tipos"]:
            assert tipo["con_lector"] is False
            assert tipo["solo_manual"] is True
            assert tipo["escanear"] == ""
            if tipo["valor"] != "PAS":
                assert tipo["metodos_codigo"] == []
    with pytest.raises(DocumentoInvalido):
        analizar_codigo("INE", "https://example.invalid/qr-" + "x" * 30, pais="MX")
    assert normalizar_tipo("CC", pais="MX", tipo_guardado="CC") == "CC"
    assert etiqueta_tipo("INE") == "INE"


def test_documentos_canada_dl_pid_y_pas():
    perfil = paises.obtener_perfil("CA")
    assert perfil.nombre == "Canadá"
    assert perfil.etiqueta == "Canadá (+1)"
    assert perfil.zona_horaria == "America/Toronto"
    assert perfil.placeholder_celular == "Ej: 416 555 1234"
    assert perfil.tipos_documento == ("DL", "PID", "PAS")
    assert perfil.tipo_documento_defecto == "DL"
    assert normalizar_tipo(None, pais="CA") == "DL"
    assert normalizar_documento(numero="a1234567", pais="CA") == (
        "DL", "A1234567", "manual", None,
    )
    assert normalizar_documento(tipo="PID", numero="ab 123456", pais="CA") == (
        "PID", "AB123456", "manual", None,
    )
    assert normalizar_documento(tipo="PAS", numero="ab123456", pais="CA") == (
        "PAS", "AB123456", "manual", None,
    )
    # Los formatos provinciales varían y pueden traer guiones: se pide
    # omitirlos (y los espacios), por lo que un guion se rechaza.
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(tipo="PID", numero="AB-123456", pais="CA")
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(tipo="PID", numero="AB", pais="CA")
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(tipo="ID", numero="123456789", pais="CA")
    cfg = paises.perfil_ui("CA")
    assert [tipo["valor"] for tipo in cfg["tipos"]] == ["DL", "PID", "PAS"]
    assert [tipo["etiqueta"] for tipo in cfg["tipos"]] == [
        "Licencia de conducir", "Identificación provincial", "Pasaporte",
    ]
    pid = cfg["tipos"][1]
    assert pid["etiqueta_corta"] == "ID provincial"
    assert pid["con_lector"] is False
    assert pid["solo_manual"] is True
    assert pid["metodos_codigo"] == []
    assert pid["escanear"] == ""
    assert "omite guiones y espacios" in pid["ayuda_manual"]
    assert "identificación provincial" in pid["foto_boton"]
    assert cfg["etiquetas_tipo"]["PID"] == "ID provincial"
    assert cfg["nombres_tipo"]["PID"] == "Identificación provincial"
    with pytest.raises(DocumentoInvalido) as excinfo:
        normalizar_documento(tipo="PID", numero="AB", pais="CA")
    assert "identificación provincial" in str(excinfo.value)
    with pytest.raises(DocumentoInvalido):
        analizar_codigo("PID", "https://example.invalid/qr-" + "x" * 30, pais="CA")


def test_celular_brasil_nacional_internacional_e_invalido():
    assert normalizar_celular("11 91234 5678", "BR") == "5511912345678"
    assert celular_para_whatsapp("11 91234 5678", "BR") == "5511912345678"
    assert normalizar_celular("+55 11 91234 5678", "BR") == "5511912345678"
    assert celular_para_whatsapp("+55 11 91234 5678", "BR") == "5511912345678"
    assert normalizar_celular("55 11 91234 5678", "BR") == "5511912345678"
    assert celular_para_whatsapp("55 11 91234 5678", "BR") == "5511912345678"
    assert normalizar_celular("11 3456 7890", "BR") == "1134567890"
    assert celular_para_whatsapp("11 3456 7890", "BR") is None
    assert celular_para_whatsapp("55 11 3456 7890", "BR") is None
    assert celular_para_whatsapp("551134567890", "BR") is None
    assert celular_para_whatsapp("55 11 81234 5678", "BR") is None
    assert celular_para_whatsapp("551191234567899", "BR") == "551191234567899"
    assert celular_para_whatsapp("123456789012", "BR") == "123456789012"
    assert celular_para_whatsapp("123456789012345", "BR") == "123456789012345"
    with pytest.raises(ContactoInvalido):
        normalizar_celular("123", "BR")
    with pytest.raises(ContactoInvalido):
        normalizar_celular("1234567890123456", "BR")
    anterior = i18n.idioma_contexto_bruto()
    token = i18n.establecer_idioma_contexto("pt")
    try:
        with pytest.raises(ContactoInvalido) as excinfo:
            normalizar_celular("123", "BR")
        assert "Número de celular inválido" in str(excinfo.value)
    finally:
        i18n.restaurar_idioma_contexto(token, anterior)


def test_documentos_brasil_cpf_rg_cnh_y_pas():
    perfil = paises.obtener_perfil("BR")
    assert perfil.tipos_documento == ("CPF", "RG", "CNH", "PAS")
    assert perfil.tipo_documento_defecto == "CPF"
    assert normalizar_tipo(None, pais="BR") == "CPF"
    assert normalizar_documento(numero="12345678901", pais="BR") == (
        "CPF", "12345678901", "manual", None,
    )
    assert normalizar_documento(tipo="RG", numero="ab 123456", pais="BR") == (
        "RG", "AB123456", "manual", None,
    )
    assert normalizar_documento(tipo="CNH", numero="12345678901", pais="BR") == (
        "CNH", "12345678901", "manual", None,
    )
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(tipo="CPF", numero="1234567890", pais="BR")
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(tipo="RG", numero="AB", pais="BR")
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(tipo="CNH", numero="123", pais="BR")
    with pytest.raises(DocumentoInvalido):
        analizar_codigo("CPF", "https://example.invalid/qr-" + "x" * 30, pais="BR")
    cfg = paises.perfil_ui("BR")
    assert [tipo["valor"] for tipo in cfg["tipos"]] == ["CPF", "RG", "CNH", "PAS"]
    assert [tipo["etiqueta"] for tipo in cfg["tipos"]] == [
        "CPF", "Registro Geral (RG)", "Carteira Nacional de Habilitação (CNH)", "Pasaporte",
    ]
    anterior = i18n.idioma_contexto_bruto()
    token = i18n.establecer_idioma_contexto("pt")
    try:
        with pytest.raises(DocumentoInvalido) as excinfo:
            normalizar_documento(tipo="CPF", numero="123", pais="BR")
        assert "O CPF deve ter 11 dígitos" in str(excinfo.value)
    finally:
        i18n.restaurar_idioma_contexto(token, anterior)


def test_perfiles_traducidos_en_espanol_ingles_portugues_y_frances():
    assert paises.perfil_traducido("MX").nombre == "México"
    assert paises.perfil_traducido("US").nombre == "Estados Unidos"
    assert paises.perfil_traducido("CA").nombre == "Canadá"
    assert paises.perfil_traducido("CA").documento_principal == (
        "licencia de conducir o identificación provincial"
    )
    assert paises.perfil_traducido("BR").nombre == "Brasil"
    anterior = i18n.idioma_contexto_bruto()
    token = i18n.establecer_idioma_contexto("en")
    try:
        mx = paises.perfil_traducido("MX")
        us = paises.perfil_traducido("US")
        ca = paises.perfil_traducido("CA")
        br = paises.perfil_traducido("BR")
        assert mx.nombre == "Mexico"
        assert us.nombre == "United States"
        assert ca.nombre == "Canada"
        assert br.nombre == "Brazil"
        assert mx.documento_principal == "INE card"
        assert us.documento_principal == "driver's license or state ID"
        assert ca.documento_principal == "driver's license or provincial ID"
        assert br.documento_principal == "CPF"
        assert [opcion["etiqueta"] for opcion in paises.opciones_pais()] == [
            "Colombia (+57)", "Mexico (+52)", "United States (+1)", "Canada (+1)",
            "Brazil (+55)",
        ]
        assert mx.tipo("INE").etiqueta == "INE"
        assert br.tipo("CPF").etiqueta == "CPF"
        tipos_ca = {t["valor"]: t for t in paises.perfil_ui("CA")["tipos"]}
        assert tipos_ca["PID"]["etiqueta"] == "Provincial ID"
        assert tipos_ca["PID"]["etiqueta_corta"] == "Provincial ID"
    finally:
        i18n.restaurar_idioma_contexto(token, anterior)
    token = i18n.establecer_idioma_contexto("pt")
    try:
        br = paises.perfil_traducido("BR")
        assert br.nombre == "Brasil"
        assert br.placeholder_celular == "Ex.: 11 91234 5678"
        assert br.ayuda_whatsapp == "deve ser um número de 11 dígitos com WhatsApp"
        assert br.documento_principal == "identificação CPF"
        assert [opcion["etiqueta"] for opcion in paises.opciones_pais()] == [
            "Colômbia (+57)", "México (+52)", "Estados Unidos (+1)", "Canadá (+1)",
            "Brasil (+55)",
        ]
        assert br.tipo("CNH").etiqueta == "CNH"
        ca = paises.perfil_traducido("CA")
        assert ca.nombre == "Canadá"
        assert ca.placeholder_celular == "Ex.: 416 555 1234"
        tipos_ca = {t["valor"]: t for t in paises.perfil_ui("CA")["tipos"]}
        assert tipos_ca["PID"]["etiqueta"] == "Identidade provincial"
    finally:
        i18n.restaurar_idioma_contexto(token, anterior)
    token = i18n.establecer_idioma_contexto("fr")
    try:
        ca = paises.perfil_traducido("CA")
        assert ca.nombre == "Canada"
        assert ca.placeholder_celular == "p. ex. 416 555 1234"
        assert ca.documento_principal == "permis de conduire ou carte d’identité provinciale"
        assert [opcion["etiqueta"] for opcion in paises.opciones_pais()] == [
            "Colombie (+57)", "Mexique (+52)", "États-Unis (+1)", "Canada (+1)",
            "Brésil (+55)",
        ]
        tipos_ca = {t["valor"]: t for t in paises.perfil_ui("CA")["tipos"]}
        assert tipos_ca["PID"]["etiqueta"] == "Carte d’identité provinciale"
        assert tipos_ca["PID"]["etiqueta_corta"] == "Carte provinciale"
    finally:
        i18n.restaurar_idioma_contexto(token, anterior)


def test_normalizar_numero_rechaza_tipo_desconocido_aunque_coincida_con_original():
    with pytest.raises(DocumentoInvalido):
        normalizar_numero("XX", "123", original="123")


def test_normalizar_tipo_permite_conservar_tipo_historico_solo_si_coincide():
    perfil_sin_pas = dataclasses.replace(
        paises.obtener_perfil("CO"), tipos_documento=("CC",)
    )
    assert normalizar_tipo("PAS", pais=perfil_sin_pas, tipo_guardado="PAS") == "PAS"
    with pytest.raises(DocumentoInvalido):
        normalizar_tipo("PAS", pais=perfil_sin_pas)


def test_documentos_usan_perfil_y_etiquetas_globales(monkeypatch):
    assert normalizar_documento(numero="1020304050", pais="CO") == (
        "CC",
        "1020304050",
        "manual",
        None,
    )
    assert normalizar_documento(tipo="CE", numero="ab 123456", pais="CO")[1] == "AB123456"
    assert normalizar_documento(tipo="PAS", numero="ab123456", pais="CO")[1] == "AB123456"
    assert etiqueta_tipo("CC") == "C.C."
    assert etiqueta_tipo("CE") == "C.E."
    assert etiqueta_tipo("PAS") == "Pasaporte"
    assert nombre_tipo("CE") == "Cédula de extranjería"

    # Si el país actual no ofrece un tipo, el registro histórico conserva su
    # etiqueta global, pero un documento nuevo de ese tipo se rechaza.
    monkeypatch.setitem(
        paises.PERFILES,
        "CO",
        dataclasses.replace(paises.obtener_perfil("CO"), tipos_documento=("CC",)),
    )
    assert etiqueta_tipo("PAS") == "Pasaporte"
    assert nombre_tipo("PAS") == "Pasaporte"
    with pytest.raises(DocumentoInvalido):
        normalizar_tipo("PAS", pais="CO")
    with pytest.raises(DocumentoInvalido):
        normalizar_documento(tipo="PAS", numero="AB123456", pais="CO")


def test_migracion_agrega_pais_a_base_existente(tmp_path, monkeypatch):
    engine_viejo = create_engine(f"sqlite:///{tmp_path / 'pais.db'}")
    with engine_viejo.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE conjuntos (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, code VARCHAR(40) NOT NULL)"
        )
        conn.exec_driver_sql("INSERT INTO conjuntos (name, code) VALUES ('Uno', 'uno'), ('Dos', 'dos')")
    monkeypatch.setattr(main_mod, "engine", engine_viejo)
    try:
        main_mod._agregar_pais_conjunto()
        main_mod._agregar_pais_conjunto()  # idempotente
        with engine_viejo.begin() as conn:
            columna = next(c for c in inspect(engine_viejo).get_columns("conjuntos") if c["name"] == "pais")
            assert columna["nullable"] is False
            filas = conn.exec_driver_sql("SELECT name, pais FROM conjuntos ORDER BY id").all()
            assert filas == [("Uno", "CO"), ("Dos", "CO")]
            conn.exec_driver_sql("INSERT INTO conjuntos (name, code) VALUES ('Tres', 'tres')")
            assert conn.exec_driver_sql("SELECT pais FROM conjuntos WHERE code = 'tres'").scalar() == "CO"
    finally:
        engine_viejo.dispose()


def test_migracion_repara_filas_nulas_o_vacias(tmp_path, monkeypatch):
    engine_viejo = create_engine(f"sqlite:///{tmp_path / 'pais_repair.db'}")
    with engine_viejo.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE conjuntos (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, "
            "code VARCHAR(40) NOT NULL, pais VARCHAR(2))"
        )
        conn.exec_driver_sql(
            "INSERT INTO conjuntos (name, code, pais) VALUES ('Uno', 'uno', NULL), ('Dos', 'dos', '')"
        )
    monkeypatch.setattr(main_mod, "engine", engine_viejo)
    try:
        main_mod._agregar_pais_conjunto()
        with engine_viejo.begin() as conn:
            filas = conn.exec_driver_sql("SELECT pais FROM conjuntos ORDER BY id").all()
            assert [fila[0] for fila in filas] == ["CO", "CO"]
    finally:
        engine_viejo.dispose()


def test_conjunto_nuevo_nace_en_colombia():
    with SessionLocal() as db:
        org = db.query(Organization).first()
        assert org is not None
        sufijo = uuid4().hex[:6]
        conjunto = Conjunto(name=f"País Nuevo {sufijo}", code=f"pn{sufijo}", organization_id=org.id)
        db.add(conjunto)
        db.commit()
        db.refresh(conjunto)
        assert conjunto.pais == "CO"
        db.delete(conjunto)
        db.commit()


def test_visita_historica_conserva_celular_y_documento_al_editar_otro_campo(client):
    with SessionLocal() as db:
        guarda = db.query(User).filter(User.username == "guarda1").first()
        visit = Visit(
            conjunto_id=guarda.conjunto_id,
            uuid=str(uuid4()),
            short_code="PH" + uuid4().hex[:4].upper(),
            visitor_name="Histórica País",
            visitor_nombres="Histórica",
            visitor_apellidos="País",
            visitor_celular="3001234",  # no es móvil WhatsApp bajo la regla actual
            subject="registro anterior",
            id_number="CC-12345",  # formato histórico inválido para CC
            id_tipo="CC",
            id_metodo="manual",
            visitor_role="visitante",
            resident_id=guarda.id,
            tower="1",
            apartment="101",
            status="dentro",
            manual=True,
            entry_at=utcnow(),
            expires_at=utcnow(),
            entry_guard_id=guarda.id,
        )
        db.add(visit)
        db.commit()
        uuid = visit.uuid
    try:
        login(client, "guarda1")
        r = client.patch(
            f"/api/visits/{uuid}/editar",
            json={
                "visitor_nombres": "Histórica",
                "visitor_apellidos": "País",
                "subject": "asunto corregido",
                "visitor_role": "visitante",
                "tower": "2",
                "apartment": "202",
                "visitor_celular": "3001234",
            },
        )
        assert r.status_code == 200, r.text
        v = r.json()["visit"]
        assert v["visitor_celular"] == "3001234"
        assert v["id_number"] == "CC-12345"
        assert v["id_tipo"] == "CC"
        assert v["subject"] == "asunto corregido"
    finally:
        with SessionLocal() as db:
            db.query(EditLog).filter(EditLog.entity_uuid == uuid).delete(synchronize_session=False)
            db.query(Visit).filter(Visit.uuid == uuid).delete(synchronize_session=False)
            db.commit()


def test_plataforma_crea_y_edita_pais_con_auditoria_y_permisos(client, monkeypatch):
    ctx = _crear_escenario_plataforma()
    org_id = ctx["org_id"]
    conjunto_id = None
    try:
        # Catálogo de prueba para verificar un cambio real de país sin publicar
        # reglas inventadas en el catálogo de producción.
        monkeypatch.setitem(paises.PERFILES, "XX", _perfil_prueba("XX"))
        monkeypatch.setattr(paises, "PAISES_HABILITADOS", ("CO", "XX"))

        plataforma = TestClient(app)
        login(plataforma, ctx["super_usuario"], password="claveSuper1", conjunto=CODIGO_PLATAFORMA)

        r = plataforma.post("/api/plataforma/conjuntos", json={
            "organization_id": org_id,
            "nombre": f"Conjunto País {ctx['sufijo']}",
            "codigo": f"pais{ctx['sufijo']}",
        })
        assert r.status_code == 200, r.text
        assert r.json()["conjunto"]["pais"] == "CO"  # omitido conserva compatibilidad
        conjunto_id = r.json()["conjunto"]["id"]

        r = plataforma.post("/api/plataforma/conjuntos", json={
            "organization_id": org_id,
            "nombre": f"Conjunto Malo {ctx['sufijo']}",
            "codigo": f"malo{ctx['sufijo']}",
            "pais": "ZZ",
        })
        assert r.status_code == 400

        r = plataforma.post("/api/plataforma/conjuntos", json={
            "organization_id": org_id,
            "nombre": f"Conjunto Dos {ctx['sufijo']}",
            "codigo": f"dos{ctx['sufijo']}",
            "pais": "CO",
        })
        assert r.status_code == 200
        segundo_id = r.json()["conjunto"]["id"]

        # Editar solo el país es válido y queda en el control de ediciones.
        r = plataforma.patch(f"/api/plataforma/conjuntos/{conjunto_id}", json={"pais": "XX"})
        assert r.status_code == 200, r.text
        assert r.json()["conjunto"]["pais"] == "XX"
        with SessionLocal() as db:
            assert db.get(Conjunto, conjunto_id).pais == "XX"
            log = (
                db.query(EditLog)
                .filter(EditLog.entity_type == "conjunto", EditLog.entity_uuid == str(conjunto_id))
                .order_by(EditLog.id.desc())
                .first()
            )
            assert log is not None and "país: 'CO' → 'XX'" in log.cambios

        r = plataforma.patch(f"/api/plataforma/conjuntos/{conjunto_id}", json={"pais": "ZZ"})
        assert r.status_code == 400

        # Usuarios del conjunto para probar que otro rol no cambia el país.
        with SessionLocal() as db:
            for username, rol in (
                (f"adminpais{ctx['sufijo']}", "admin"),
                (f"guardapais{ctx['sufijo']}", "guarda"),
                (f"respais{ctx['sufijo']}", "residente"),
            ):
                db.add(
                    User(
                        username=username,
                        password_hash=hash_password("clave123"),
                        nombres=rol.capitalize(),
                        apellidos="País",
                        role=rol,
                        conjunto_id=conjunto_id,
                        tower="1" if rol == "residente" else None,
                        apartment="101" if rol == "residente" else None,
                        active=True,
                    )
                )
            db.commit()

        for username, rol in (
            (f"adminpais{ctx['sufijo']}", "admin"),
            (f"guardapais{ctx['sufijo']}", "guarda"),
            (f"respais{ctx['sufijo']}", "residente"),
        ):
            otro = TestClient(app)
            login(otro, username, conjunto=f"pais{ctx['sufijo']}")
            r = otro.patch(f"/api/plataforma/conjuntos/{conjunto_id}", json={"pais": "CO"})
            assert r.status_code == 403, (rol, r.status_code)
            r = otro.post("/api/plataforma/conjuntos", json={
                "organization_id": org_id,
                "nombre": f"Intento {rol}",
                "codigo": f"int{rol}{ctx['sufijo']}",
                "pais": "CO",
            })
            assert r.status_code == 403, (rol, r.status_code)

        # El admin ve el país en modo lectura y sin selector.
        admin = TestClient(app)
        login(admin, f"adminpais{ctx['sufijo']}", conjunto=f"pais{ctx['sufijo']}")
        page = admin.get("/admin/cuentas").text
        assert "País: País de prueba" in page
        assert 'name="pais"' not in page

        # El detalle de la organización muestra selector, chip y búsqueda por país.
        page = plataforma.get(f"/plataforma/organizaciones/{org_id}").text
        assert '<select name="pais" required>' in page
        assert "Colombia (+57)" in page
        assert "País de prueba (+99)" in page
        assert 'class="chip">País de prueba</span>' in page
        bloque = page.split(f'data-conjunto="{conjunto_id}"', 1)[1].split("</article>", 1)[0]
        assert "pais de prueba" in bloque.lower()
        assert f'data-pais-actual="XX"' in page
    finally:
        _limpiar_organizacion(org_id, ctx["super_id"])


def test_pais_historico_invalido_no_rompe_el_render(client):
    with SessionLocal() as db:
        cid = conjunto_test_id()
        conjunto = db.get(Conjunto, cid)
        original = conjunto.pais
        conjunto.pais = "ZZ"
        db.commit()
    try:
        login(client, "admin1")
        cuentas = client.get("/admin/cuentas")
        assert cuentas.status_code == 200
        assert "País: Colombia" in cuentas.text
        assert 'data-perfil-pais="' in cuentas.text
        cuenta = client.get("/cuenta")
        assert cuenta.status_code == 200
        assert "País: Colombia" in cuenta.text
        login(client, "guarda1")
        guarda = client.get("/guarda")
        assert guarda.status_code == 200
        assert 'data-perfil-pais="' in guarda.text
    finally:
        with SessionLocal() as db:
            conjunto = db.get(Conjunto, cid)
            conjunto.pais = original
            db.commit()


def test_editar_cuenta_valida_celular_nulo_y_conserva_historico(client):
    uid = crear_cuenta_activa(
        "pais_hist_cuenta",
        role="residente",
        nombres="Histórico",
        apellidos="Celular",
        tower="3",
        apartment="301",
    )
    try:
        with SessionLocal() as db:
            user = db.get(User, uid)
            user.celular = "12"  # inválido bajo la regla actual, pero guardado antes
            user.email = "hist@example.com"
            db.commit()
        login(client, "admin1")
        base = {
            "nombres": "Histórico",
            "apellidos": "Celular",
            "tower": "3",
            "apartment": "301",
        }
        # Mismo valor histórico: se conserva sin revalidarlo.
        r = client.patch(f"/api/users/{uid}/editar", json={**base, "celular": "12"})
        assert r.status_code == 200, r.text
        with SessionLocal() as db:
            assert db.get(User, uid).celular == "12"
        # El frontend puede recortar espacios exteriores sin perder el histórico.
        with SessionLocal() as db:
            user = db.get(User, uid)
            user.celular = " 12 "
            db.commit()
        r = client.patch(f"/api/users/{uid}/editar", json={**base, "celular": "12"})
        assert r.status_code == 200, r.text
        with SessionLocal() as db:
            assert db.get(User, uid).celular == " 12 "
        # PATCH sin `celular` ni `email` no los borra.
        r = client.patch(f"/api/users/{uid}/editar", json=base)
        assert r.status_code == 200, r.text
        with SessionLocal() as db:
            cuenta = db.get(User, uid)
            assert cuenta.celular == " 12 "
            assert cuenta.email == "hist@example.com"
        # null y espacios se normalizan/validan como antes (no se conserva el histórico).
        r = client.patch(f"/api/users/{uid}/editar", json={**base, "celular": None})
        assert r.status_code == 200, r.text
        with SessionLocal() as db:
            assert db.get(User, uid).celular is None
        r = client.patch(f"/api/users/{uid}/editar", json={**base, "celular": "   "})
        assert r.status_code == 200, r.text
        with SessionLocal() as db:
            assert db.get(User, uid).celular is None
        # Un celular nuevo inválido se rechaza aunque el guardado esté vacío.
        r = client.patch(f"/api/users/{uid}/editar", json={**base, "celular": "12"})
        assert r.status_code == 400
        assert "celular" in r.json()["detail"].lower()
    finally:
        with SessionLocal() as db:
            user = db.get(User, uid)
            if user is not None:
                db.delete(user)
                db.commit()


def test_editar_cuenta_conserva_email_historico(client):
    uid = crear_cuenta_activa(
        "pais_hist_email",
        role="residente",
        nombres="Histórico",
        apellidos="Correo",
        tower="3",
        apartment="302",
    )
    try:
        with SessionLocal() as db:
            user = db.get(User, uid)
            user.email = "hist@example"
            db.commit()
        login(client, "admin1")
        r = client.patch(
            f"/api/users/{uid}/editar",
            json={
                "nombres": "Histórico",
                "apellidos": "Correo",
                "tower": "3",
                "apartment": "302",
                "email": "hist@example",
            },
        )
        assert r.status_code == 200, r.text
        with SessionLocal() as db:
            assert db.get(User, uid).email == "hist@example"
    finally:
        with SessionLocal() as db:
            user = db.get(User, uid)
            if user is not None:
                db.delete(user)
                db.commit()


def test_identificacion_js_tiene_fallback_explicito_sin_perfil():
    if shutil.which("bun") is None:
        pytest.skip("bun no está instalado")
    base = """
global.window = {};
global.document = {
  readyState: "complete",
  querySelectorAll: () => [],
  querySelector: () => (%s),
};
require("./app/static/js/identificacion.js");
const p = window.Identificacion.perfil();
process.stdout.write(JSON.stringify({
  defecto: window.Identificacion.tipoPorDefecto(),
  tipos: p.tipos.map((t) => ({
    valor: t.valor, solo_manual: t.solo_manual, metodos_codigo: t.metodos_codigo,
  })),
  etiquetas: p.etiquetas_tipo,
  zona_horaria: p.zona_horaria,
  autoridad_documento: p.autoridad_documento,
}));
"""
    sin_perfil = subprocess.run(
        ["bun", "-e", base % "null"], capture_output=True, text=True, check=True
    )
    datos = json.loads(sin_perfil.stdout)
    assert datos["defecto"] == "DOC"
    assert datos["tipos"] == [{"valor": "DOC", "solo_manual": True, "metodos_codigo": []}]
    assert datos["etiquetas"] == {"DOC": "doc.documento_generico"}

    # Un perfil sin `tipos` pero con etiquetas históricas no deja el selector vacío.
    etiquetas = json.dumps(
        {"dataset": {"perfilPais": json.dumps({"etiquetas_tipo": {"CC": "C.C.", "CE": "C.E."}})}},
        ensure_ascii=False,
    )
    con_etiquetas = subprocess.run(
        ["bun", "-e", base % etiquetas], capture_output=True, text=True, check=True
    )
    datos = json.loads(con_etiquetas.stdout)
    assert datos["defecto"] == "CC"
    assert [t["valor"] for t in datos["tipos"]] == ["CC", "CE"]
    assert all(t["solo_manual"] and t["metodos_codigo"] == [] for t in datos["tipos"])

    # Campos nulos del perfil no sobrescriben el respaldo y un tipo_defecto
    # inválido cae a la primera opción disponible.
    perfil_parcial = json.dumps(
        {"dataset": {"perfilPais": json.dumps({
            "tipos": [{"valor": "CC", "etiqueta": "Documento", "metodos_codigo": ["qr"]}],
            "tipo_defecto": "ZZ",
            "zona_horaria": None,
            "autoridad_documento": None,
        })}},
        ensure_ascii=False,
    )
    con_parcial = subprocess.run(
        ["bun", "-e", base % perfil_parcial], capture_output=True, text=True, check=True
    )
    datos = json.loads(con_parcial.stdout)
    assert datos["defecto"] == "CC"
    assert datos["zona_horaria"] == ""
    assert datos["autoridad_documento"] == ""


def test_render_muestra_pais_y_oculta_selector_en_paginas_operativas(client):
    login(client, "guarda1")
    guarda = client.get("/guarda").text
    paquetes = client.get("/guarda/paquetes").text
    for page in (guarda, paquetes):
        assert 'name="pais"' not in page
        assert "Ej: 300 123 4567" in page
        assert "debe ser un móvil con WhatsApp" in page
        match = re.search(r'data-perfil-pais="([^"]+)"', page)
        assert match, "las páginas operativas sirven el perfil del país al JS"
        perfil = json.loads(html.unescape(match.group(1)))
        assert perfil["codigo"] == "CO"
        assert perfil["etiquetas_tipo"]["PAS"] == "Pasaporte"

    login(client, "residente1")
    residente = client.get("/residente").text
    assert 'name="pais"' not in residente
    assert "Indica al menos un contacto: celular con WhatsApp o correo" in residente

    login(client, "admin1")
    cuentas = client.get("/admin/cuentas").text
    assert "País: Colombia" in cuentas
    assert 'name="pais"' not in cuentas

    login(client, "residente1")
    cuenta = client.get("/cuenta").text
    assert "País: Colombia" in cuenta
    assert 'name="pais"' not in cuenta

    # Superadministrador sin conjunto: no muestra país.
    sufijo = uuid4().hex[:6]
    with SessionLocal() as db:
        superadmin = User(
            username=f"supercuenta{sufijo}",
            password_hash=hash_password("claveSuper1"),
            nombres="Súper",
            apellidos="Cuenta",
            role=ROLE_SUPERADMIN,
            conjunto_id=None,
            active=True,
        )
        db.add(superadmin)
        db.commit()
        super_id = superadmin.id
    try:
        super_cliente = TestClient(app)
        login(super_cliente, f"supercuenta{sufijo}", password="claveSuper1", conjunto=CODIGO_PLATAFORMA)
        page = super_cliente.get("/cuenta").text
        assert "País: Colombia" not in page
        assert 'name="pais"' not in page
    finally:
        with SessionLocal() as db:
            db.query(User).filter(User.id == super_id).delete(synchronize_session=False)
            db.commit()

    # Login público: sin campo país ni perfil de conjunto.
    anonimo = TestClient(app)
    login_page = anonimo.get("/login").text
    assert 'name="pais"' not in login_page
    assert "data-perfil-pais" not in login_page


def test_js_de_identificacion_no_duplica_tipos_ni_paises():
    identificacion = open("app/static/js/identificacion.js", encoding="utf-8").read()
    porteria = open("app/static/js/porteria.js", encoding="utf-8").read()
    verificacion = open("app/static/js/verificacion_documento.js", encoding="utf-8").read()
    for js in (identificacion, porteria, verificacion):
        assert "Cédula de ciudadanía" not in js
        assert "C.C." not in js
        assert "C.E." not in js
    assert "data-perfil-pais" in identificacion
    assert "etiquetas_tipo" in identificacion
    assert "Identificacion.etiquetaTipo" in porteria
    assert "Identificacion.etiquetaTipo" in verificacion


def test_render_muestra_pais_mx_y_oculta_selector(client):
    with SessionLocal() as db:
        cid = conjunto_test_id()
        conjunto = db.get(Conjunto, cid)
        original = conjunto.pais
        conjunto.pais = "MX"
        db.commit()
    try:
        login(client, "guarda1")
        guarda = client.get("/guarda").text
        assert "Ej: 55 1234 5678" in guarda
        assert "número de 10 dígitos con WhatsApp" in guarda
        assert 'name="pais"' not in guarda
        match = re.search(r'data-perfil-pais="([^"]+)"', guarda)
        assert match
        perfil = json.loads(html.unescape(match.group(1)))
        assert perfil["codigo"] == "MX"
        assert perfil["tipo_defecto"] == "INE"
        assert "INE" in perfil["etiquetas_tipo"]
        login(client, "admin1")
        cuentas = client.get("/admin/cuentas").text
        assert "País: México" in cuentas
        assert 'name="pais"' not in cuentas
    finally:
        with SessionLocal() as db:
            conjunto = db.get(Conjunto, cid)
            conjunto.pais = original
            db.commit()


def test_render_brasil_default_cpf_y_textos_en_portugues(client):
    with SessionLocal() as db:
        cid = conjunto_test_id()
        conjunto = db.get(Conjunto, cid)
        original = conjunto.pais
        conjunto.pais = "BR"
        db.commit()
    try:
        client.cookies.set("vie_idioma", "pt")
        login(client, "guarda1")
        guarda = client.get("/guarda").text
        assert '<html lang="pt-BR" dir="ltr">' in guarda
        assert "Ex.: 11 91234 5678" in guarda
        assert "deve ser um número de 11 dígitos com WhatsApp" in guarda
        assert 'name="pais"' not in guarda
        match = re.search(r'data-perfil-pais="([^"]+)"', guarda)
        assert match
        perfil = json.loads(html.unescape(match.group(1)))
        assert perfil["codigo"] == "BR"
        assert perfil["tipo_defecto"] == "CPF"
        assert perfil["etiquetas_tipo"]["CPF"] == "CPF"
        assert perfil["etiquetas_tipo"]["RG"] == "RG"
        assert perfil["etiquetas_tipo"]["CNH"] == "CNH"
        assert [tipo["valor"] for tipo in perfil["tipos"]] == ["CPF", "RG", "CNH", "PAS"]
        assert [tipo["etiqueta"] for tipo in perfil["tipos"]] == [
            "CPF", "Registro Geral (RG)", "Carteira Nacional de Habilitação (CNH)", "Passaporte",
        ]
        login(client, "admin1")
        cuentas = client.get("/admin/cuentas").text
        assert "País: Brasil" in cuentas
        assert 'name="pais"' not in cuentas
    finally:
        client.cookies.clear()
        with SessionLocal() as db:
            conjunto = db.get(Conjunto, cid)
            conjunto.pais = original
            db.commit()


def test_plataforma_selector_lista_co_mx_us_ca_br_y_cambia_pais():
    ctx = _crear_escenario_plataforma()
    org_id = ctx["org_id"]
    conjunto_id = None
    try:
        plataforma = TestClient(app)
        login(plataforma, ctx["super_usuario"], password="claveSuper1", conjunto=CODIGO_PLATAFORMA)
        page = plataforma.get(f"/plataforma/organizaciones/{org_id}").text
        for etiqueta in (
            "Colombia (+57)", "México (+52)", "Estados Unidos (+1)", "Canadá (+1)",
            "Brasil (+55)",
        ):
            assert etiqueta in page
        r = plataforma.post("/api/plataforma/conjuntos", json={
            "organization_id": org_id,
            "nombre": f"Conjunto MX {ctx['sufijo']}",
            "codigo": f"mx{ctx['sufijo']}",
            "pais": "MX",
        })
        assert r.status_code == 200, r.text
        assert r.json()["conjunto"]["pais"] == "MX"
        conjunto_id = r.json()["conjunto"]["id"]
        r = plataforma.patch(f"/api/plataforma/conjuntos/{conjunto_id}", json={"pais": "BR"})
        assert r.status_code == 200, r.text
        assert r.json()["conjunto"]["pais"] == "BR"
        with SessionLocal() as db:
            assert db.get(Conjunto, conjunto_id).pais == "BR"
        r = plataforma.patch(f"/api/plataforma/conjuntos/{conjunto_id}", json={"pais": "US"})
        assert r.status_code == 200, r.text
        assert r.json()["conjunto"]["pais"] == "US"
        with SessionLocal() as db:
            assert db.get(Conjunto, conjunto_id).pais == "US"
            # Un override de US que no existe en el catálogo de CA se limpia
            # al cambiar el país; la zona por defecto pasa a ser Toronto.
            conjunto_us = db.get(Conjunto, conjunto_id)
            conjunto_us.zona_horaria = "America/Los_Angeles"
            db.commit()
        r = plataforma.patch(f"/api/plataforma/conjuntos/{conjunto_id}", json={"pais": "CA"})
        assert r.status_code == 200, r.text
        assert r.json()["conjunto"]["pais"] == "CA"
        with SessionLocal() as db:
            conjunto_ca = db.get(Conjunto, conjunto_id)
            assert conjunto_ca.pais == "CA"
            assert conjunto_ca.zona_horaria is None
            assert paises.zona_horaria_efectiva(conjunto_ca).key == "America/Toronto"
        r = plataforma.patch(f"/api/plataforma/conjuntos/{conjunto_id}", json={"pais": "ZZ"})
        assert r.status_code == 400
    finally:
        _limpiar_organizacion(org_id, ctx["super_id"])


def test_render_canada_perfil_tipos_y_textos(client):
    with SessionLocal() as db:
        cid = conjunto_test_id()
        conjunto = db.get(Conjunto, cid)
        original = conjunto.pais
        conjunto.pais = "CA"
        db.commit()
    try:
        login(client, "guarda1")
        guarda = client.get("/guarda").text
        assert "Ej: 416 555 1234" in guarda
        assert "debe ser un número de 10 dígitos con WhatsApp" in guarda
        assert 'name="pais"' not in guarda
        match = re.search(r'data-perfil-pais="([^"]+)"', guarda)
        assert match
        perfil = json.loads(html.unescape(match.group(1)))
        assert perfil["codigo"] == "CA"
        assert perfil["nombre"] == "Canadá"
        assert perfil["tipo_defecto"] == "DL"
        assert perfil["zona_horaria"] == "America/Toronto"
        assert perfil["documento_principal"] == (
            "licencia de conducir o identificación provincial"
        )
        assert [tipo["valor"] for tipo in perfil["tipos"]] == ["DL", "PID", "PAS"]
        assert perfil["etiquetas_tipo"]["PID"] == "ID provincial"
        assert perfil["tipos"][1]["solo_manual"] is True

        paquetes = client.get("/guarda/paquetes").text
        assert "Ej: 416 555 1234" in paquetes
        assert 'name="pais"' not in paquetes

        login(client, "admin1")
        cuentas = client.get("/admin/cuentas").text
        assert "País: Canadá" in cuentas
        assert 'name="pais"' not in cuentas
        admin = html.unescape(client.get("/admin").text)
        assert '<optgroup label="Canadá">' in admin
        assert "Toronto (America/Toronto)" in admin
        assert "St. John's (America/St_Johns)" in admin

        login(client, "residente1")
        cuenta = client.get("/cuenta").text
        assert "País: Canadá" in cuenta
        assert 'name="pais"' not in cuenta
    finally:
        with SessionLocal() as db:
            conjunto = db.get(Conjunto, cid)
            conjunto.pais = original
            db.commit()


def test_zona_horaria_del_perfil_gobierna_la_fecha(monkeypatch):
    momento = datetime(2026, 1, 11, 3, 0)
    assert recordatorios.fecha_en_zona(momento, ZoneInfo("America/Bogota")) == "2026-01-10"
    assert recordatorios.fecha_en_zona(momento, ZoneInfo("UTC")) == "2026-01-11"
    assert recordatorios.fecha_bogota(momento) == "2026-01-10"
    assert paises.zona_horaria_de("CO") is paises.zona_horaria_de("CO")
    # El filtro de plantilla usa el perfil del usuario en contexto.
    from app.routers import web

    class UsuarioFicticio:
        class ConjuntoFicticio:
            pais = "CO"

        conjunto = ConjuntoFicticio()

    assert web.fmt_dt({"user": UsuarioFicticio()}, momento) == "10/01 22:00"
    assert web.fmt_dt({"user": None}, momento) == "10/01 22:00"

    # También acepta un perfil explícito o el conjunto del contexto (invitación).
    perfil_utc = dataclasses.replace(
        paises.obtener_perfil("CO"), codigo="XX", zona_horaria="UTC"
    )
    monkeypatch.setitem(paises.PERFILES, "XX", perfil_utc)
    monkeypatch.setattr(paises, "PAISES_HABILITADOS", ("CO", "XX"))
    assert web.fmt_dt({"perfil": perfil_utc}, momento) == "11/01 03:00"

    class ConjuntoUTC:
        pais = "XX"
        zona_horaria = None

    assert web.fmt_dt({"conjunto": ConjuntoUTC()}, momento) == "11/01 03:00"
