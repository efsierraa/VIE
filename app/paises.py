"""Catálogo de países habilitados y perfiles de reglas locales.

El país vive únicamente en el conjunto (`Conjunto.pais`, ISO 3166-1 alfa-2).
Toda regla que dependa del territorio —prefijo y formato de celular, tipos de
documento, etiquetas, métodos, zona horaria y textos de ayuda— se resuelve con
el perfil del conjunto destino. El servidor es la autoridad: el cliente recibe
la configuración derivada de este catálogo y no mantiene listas propias.

Lista inicial: Colombia (`CO`), México (`MX`), Estados Unidos (`US`), Canadá (`CA`) y
Brasil (`BR`). Un país no se muestra ni se acepta en la API hasta que tenga un perfil
completo aquí.
Para agregar uno nuevo:

1. Añade sus tipos de documento a `REGISTRO_DOCUMENTOS` (si no existen) con su
   nombre, etiqueta, regla de número, métodos y textos de la interfaz.
2. Crea su `PerfilPais` en `PERFILES` con prefijo, longitudes de celular,
   zona horaria, textos de ayuda y tipos permitidos.
3. Agrega el código a `PAISES_HABILITADOS`.
4. Si el país necesita un lector de código nuevo, agrega el método en
   `app/documentos.py` y en `app/static/js/identificacion.js`.
5. Escribe pruebas del perfil, valida `python -m pytest -q` y actualiza
   `docs/paises.md`.

Las etiquetas de tipos históricos se resuelven por `REGISTRO_DOCUMENTOS`, no
por la lista del país actual: cambiar el país de un conjunto no rompe la
lectura de registros anteriores.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import re
from dataclasses import dataclass
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PAIS_DEFECTO = "CO"
log = logging.getLogger(__name__)


class PaisInvalido(ValueError):
    """Código de país ausente o no habilitado en el catálogo."""


class ZonaHorariaInvalida(ValueError):
    """Zona IANA ausente del catálogo curado para el país del conjunto."""


@dataclass(frozen=True)
class TipoDocumento:
    codigo: str
    nombre: str
    etiqueta: str
    patron: re.Pattern[str]
    mayusculas: bool
    metodos_codigo: tuple[str, ...]
    lectores: tuple[str, ...]
    input_mode: str
    solo_manual: bool
    pista_numero: str
    escanear: str
    ayuda_codigo: str
    ayuda_manual: str
    foto_boton: str
    foto_ayuda_sin_codigo: str

    @property
    def con_lector(self) -> bool:
        """Si la interfaz ofrece escanear el código de este tipo."""
        return bool(self.lectores)

    @property
    def etiqueta_corta(self) -> str:
        """Etiqueta breve para tablas y chips; el catálogo puede traducirla."""
        return self.etiqueta


@dataclass(frozen=True)
class PerfilPais:
    codigo: str
    nombre: str
    prefijo: str
    longitud_nacional: int
    movil_nacional_empieza: str
    min_digitos_contacto: int
    max_digitos_contacto: int
    min_digitos_whatsapp: int
    max_digitos_whatsapp: int
    zona_horaria: str
    placeholder_celular: str
    ayuda_whatsapp: str
    texto_movil_whatsapp: str
    documento_principal: str
    # Nombre de la autoridad sin artículo; las plantillas agregan "la".
    autoridad_documento: str
    texto_reclamo_documento: str
    texto_cotejo_nombre: str
    texto_cotejo_nombre_apellidos: str
    tipos_documento: tuple[str, ...]
    tipo_documento_defecto: str
    # Solo aplica a países donde un nacional de longitud_nacional que empieza
    # por el indicativo se considera ambiguo (Colombia: 10 dígitos con 57).
    ambiguo_nacional: bool = True
    # Patrón opcional sobre la parte nacional (sin prefijo) para validar que un
    # número con prefijo puede recibir WhatsApp; Brasil exige DDD + 9 + 8 dígitos.
    movil_nacional_patron: str = ""

    @property
    def etiqueta(self) -> str:
        """Texto visible del selector: país e indicativo.

        Es solo texto de presentación: el nombre del país distingue las
        opciones aunque compartan prefijo (`Estados Unidos (+1)` y
        `Canadá (+1)`); el identificador que se envía es `codigo`.
        """
        return f"{self.nombre} (+{self.prefijo})"

    def tipo(self, codigo: str) -> TipoDocumento:
        return REGISTRO_DOCUMENTOS[codigo]

    def tipos(self) -> tuple[TipoDocumento, ...]:
        return tuple(REGISTRO_DOCUMENTOS[codigo] for codigo in self.tipos_documento)


# Registro global de códigos de documento conocidos. Incluye tipos históricos
# aunque el país actual no los ofrezca, para poder mostrar sus etiquetas.
REGISTRO_DOCUMENTOS: dict[str, TipoDocumento] = {
    "CC": TipoDocumento(
        codigo="CC",
        nombre="Cédula de ciudadanía",
        etiqueta="C.C.",
        patron=re.compile(r"^\d{3,10}$"),
        mayusculas=False,
        metodos_codigo=("pdf417", "qr", "mrz"),
        lectores=("pdf417", "qr", "mrz"),
        input_mode="numeric",
        solo_manual=False,
        pista_numero="Ej: 1020304050",
        escanear="Escanear código de la cédula",
        ayuda_codigo=(
            "Método recomendado. Escanea el reverso de la cédula: la cédula amarilla "
            "trae el número y los nombres; la cédula digital pide escribir el número y "
            "guarda el código como evidencia. Acerca la cámara al QR hasta que ocupe el "
            "marco; si no lee, usa «Tomar foto del documento» y digita el número."
        ),
        ayuda_manual=(
            "Escribe el número tal como aparece en la cédula. Si el documento no tiene "
            "código legible, toma una foto de soporte: el número solo no basta."
        ),
        foto_boton="Tomar foto del documento",
        foto_ayuda_sin_codigo=(
            "Sin código legible: toma una foto del documento. Se guarda cifrada 12 meses "
            "y solo la ven guarda y administración."
        ),
    ),
    "CE": TipoDocumento(
        codigo="CE",
        nombre="Cédula de extranjería",
        etiqueta="C.E.",
        patron=re.compile(r"^[A-Z0-9]{3,15}$"),
        mayusculas=True,
        metodos_codigo=("qr", "mrz"),
        lectores=("qr", "mrz"),
        input_mode="text",
        solo_manual=False,
        pista_numero="Ej: 1234567",
        escanear="Escanear código de la cédula de extranjería",
        ayuda_codigo=(
            "Método recomendado. Escanea el código de la cédula de extranjería: se guarda "
            "como evidencia y luego escribe el número que aparece en el documento. Acerca "
            "la cámara al QR hasta que ocupe el marco; si no lee, usa «Tomar foto del "
            "documento» y digita el número."
        ),
        ayuda_manual=(
            "Escribe el número tal como aparece en la cédula de extranjería. Si el "
            "documento no tiene código legible, toma una foto de soporte: el número solo "
            "no basta."
        ),
        foto_boton="Tomar foto del documento",
        foto_ayuda_sin_codigo=(
            "Sin código legible: toma una foto del documento. Se guarda cifrada 12 meses "
            "y solo la ven guarda y administración."
        ),
    ),
    "PAS": TipoDocumento(
        codigo="PAS",
        nombre="Pasaporte",
        etiqueta="Pasaporte",
        patron=re.compile(r"^[A-Z0-9]{4,20}$"),
        mayusculas=True,
        metodos_codigo=("mrz",),
        lectores=(),
        input_mode="text",
        solo_manual=True,
        pista_numero="Ej: AB123456",
        escanear="",
        ayuda_codigo="",
        ayuda_manual=(
            "El chip NFC del pasaporte no se puede leer desde el navegador. Toma una foto "
            "de la página de datos y escribe el número tal como aparece en el pasaporte."
        ),
        foto_boton="Tomar foto del pasaporte",
        foto_ayuda_sin_codigo=(
            "Toma una foto de la página de datos del pasaporte. El chip NFC no se lee en "
            "el navegador."
        ),
    ),
    "CPF": TipoDocumento(
        codigo="CPF",
        nombre="CPF",
        etiqueta="CPF",
        patron=re.compile(r"^\d{11}$"),
        mayusculas=False,
        metodos_codigo=(),
        lectores=(),
        input_mode="text",
        solo_manual=True,
        pista_numero="Ej: 12345678901",
        escanear="",
        ayuda_codigo="",
        ayuda_manual=(
            "Escribe el CPF de 11 dígitos tal como aparece en tu documento. Toma una "
            "foto de soporte: el número solo no basta."
        ),
        foto_boton="Tomar foto del documento",
        foto_ayuda_sin_codigo=(
            "Toma una foto del documento donde aparece tu CPF. Se guarda cifrada 12 meses "
            "y solo la ven guarda y administración."
        ),
    ),
    "RG": TipoDocumento(
        codigo="RG",
        nombre="Registro Geral",
        etiqueta="RG",
        patron=re.compile(r"^[A-Z0-9]{5,14}$"),
        mayusculas=True,
        metodos_codigo=(),
        lectores=(),
        input_mode="text",
        solo_manual=True,
        pista_numero="Ej: 123456789",
        escanear="",
        ayuda_codigo="",
        ayuda_manual=(
            "Escribe el número o código del RG tal como aparece en tu documento. Toma "
            "una foto de soporte: el número solo no basta."
        ),
        foto_boton="Tomar foto del documento",
        foto_ayuda_sin_codigo=(
            "Toma una foto del documento donde aparece tu RG. Se guarda cifrada 12 meses "
            "y solo la ven guarda y administración."
        ),
    ),
    "CNH": TipoDocumento(
        codigo="CNH",
        nombre="Carteira Nacional de Habilitação",
        etiqueta="CNH",
        patron=re.compile(r"^\d{11}$"),
        mayusculas=False,
        metodos_codigo=(),
        lectores=(),
        input_mode="text",
        solo_manual=True,
        pista_numero="Ej: 12345678901",
        escanear="",
        ayuda_codigo="",
        ayuda_manual=(
            "Escribe el número de la CNH tal como aparece en tu documento. Toma una "
            "foto de soporte: el número solo no basta."
        ),
        foto_boton="Tomar foto de la CNH",
        foto_ayuda_sin_codigo=(
            "Toma una foto de tu CNH. Se guarda cifrada 12 meses y solo la ven guarda y "
            "administración."
        ),
    ),
    "INE": TipoDocumento(
        codigo="INE",
        nombre="Credencial para votar (INE)",
        etiqueta="INE",
        patron=re.compile(r"^[A-Z0-9]{10,20}$"),
        mayusculas=True,
        metodos_codigo=(),
        lectores=(),
        input_mode="text",
        solo_manual=True,
        pista_numero="Ej: LMGDJN80010101M100",
        escanear="",
        ayuda_codigo="",
        ayuda_manual=(
            "Escribe la clave de elector o el número que aparece en tu credencial INE. "
            "Toma una foto de soporte de la credencial: el número solo no basta."
        ),
        foto_boton="Tomar foto de la INE",
        foto_ayuda_sin_codigo=(
            "Toma una foto de tu credencial INE. Se guarda cifrada 12 meses y solo la ven "
            "guarda y administración."
        ),
    ),
    "CURP": TipoDocumento(
        codigo="CURP",
        nombre="CURP",
        etiqueta="CURP",
        patron=re.compile(r"^[A-Z]{4}\d{6}[HM][A-Z]{5}[A-Z0-9]\d$"),
        mayusculas=True,
        metodos_codigo=(),
        lectores=(),
        input_mode="text",
        solo_manual=True,
        pista_numero="Ej: GODE561231HDFRRN09",
        escanear="",
        ayuda_codigo="",
        ayuda_manual=(
            "Escribe la CURP de 18 caracteres tal como aparece en tu documento. Toma una "
            "foto de soporte: el número solo no basta."
        ),
        foto_boton="Tomar foto del documento",
        foto_ayuda_sin_codigo=(
            "Toma una foto del documento donde aparece tu CURP. Se guarda cifrada 12 meses "
            "y solo la ven guarda y administración."
        ),
    ),
    "PID": TipoDocumento(
        codigo="PID",
        nombre="Identificación provincial",
        etiqueta="ID provincial",
        patron=re.compile(r"^[A-Z0-9]{4,20}$"),
        mayusculas=True,
        metodos_codigo=(),
        lectores=(),
        input_mode="text",
        solo_manual=True,
        pista_numero="Ej: 123456789",
        escanear="",
        ayuda_codigo="",
        ayuda_manual=(
            "Escribe el número de tu identificación provincial tal como aparece en el "
            "documento; omite guiones y espacios. Toma una foto de soporte: el número "
            "solo no basta."
        ),
        foto_boton="Tomar foto de la identificación provincial",
        foto_ayuda_sin_codigo=(
            "Toma una foto de tu identificación provincial. Se guarda cifrada 12 meses "
            "y solo la ven guarda y administración."
        ),
    ),
    "DL": TipoDocumento(
        codigo="DL",
        nombre="Licencia de conducir",
        etiqueta="Licencia",
        patron=re.compile(r"^[A-Z0-9]{4,20}$"),
        mayusculas=True,
        metodos_codigo=(),
        lectores=(),
        input_mode="text",
        solo_manual=True,
        pista_numero="Ej: A1234567",
        escanear="",
        ayuda_codigo="",
        ayuda_manual=(
            "Escribe el número de tu licencia de conducir o identificación oficial tal "
            "como aparece en el documento. Toma una foto de soporte: el número solo no "
            "basta."
        ),
        foto_boton="Tomar foto de la licencia o identificación",
        foto_ayuda_sin_codigo=(
            "Toma una foto de tu licencia de conducir o identificación oficial. Se guarda "
            "cifrada 12 meses y solo la ven guarda y administración."
        ),
    ),
    "ID": TipoDocumento(
        codigo="ID",
        nombre="Identificación estatal",
        etiqueta="ID estatal",
        patron=re.compile(r"^[A-Z0-9]{4,20}$"),
        mayusculas=True,
        metodos_codigo=(),
        lectores=(),
        input_mode="text",
        solo_manual=True,
        pista_numero="Ej: 123456789",
        escanear="",
        ayuda_codigo="",
        ayuda_manual=(
            "Escribe el número de tu identificación estatal tal como aparece en el "
            "documento. Toma una foto de soporte: el número solo no basta."
        ),
        foto_boton="Tomar foto de la identificación estatal",
        foto_ayuda_sin_codigo=(
            "Toma una foto de tu identificación estatal. Se guarda cifrada 12 meses y "
            "solo la ven guarda y administración."
        ),
    ),
}


PERFILES: dict[str, PerfilPais] = {
    "CO": PerfilPais(
        codigo="CO",
        nombre="Colombia",
        prefijo="57",
        longitud_nacional=10,
        movil_nacional_empieza="3",
        min_digitos_contacto=7,
        max_digitos_contacto=15,
        min_digitos_whatsapp=10,
        max_digitos_whatsapp=15,
        zona_horaria="America/Bogota",
        placeholder_celular="Ej: 300 123 4567",
        ayuda_whatsapp="debe ser un móvil con WhatsApp",
        texto_movil_whatsapp="móvil con WhatsApp",
        documento_principal="cédula",
        autoridad_documento="Registraduría o Migración",
        texto_reclamo_documento="Presenta este código y tu cédula o documento para reclamarlo.",
        texto_cotejo_nombre="Al reclamar se coteja el nombre con la cédula.",
        texto_cotejo_nombre_apellidos=(
            "Al reclamar se cotejan nombres y apellidos con la cédula o documento."
        ),
        tipos_documento=("CC", "CE", "PAS"),
        tipo_documento_defecto="CC",
    ),
    "MX": PerfilPais(
        codigo="MX",
        nombre="México",
        prefijo="52",
        longitud_nacional=10,
        movil_nacional_empieza="",
        min_digitos_contacto=7,
        max_digitos_contacto=15,
        min_digitos_whatsapp=10,
        max_digitos_whatsapp=15,
        zona_horaria="America/Mexico_City",
        placeholder_celular="Ej: 55 1234 5678",
        ayuda_whatsapp="debe ser un número de 10 dígitos con WhatsApp",
        texto_movil_whatsapp="celular de 10 dígitos con WhatsApp",
        documento_principal="credencial INE",
        autoridad_documento="autoridad emisora",
        texto_reclamo_documento=(
            "Presenta este código y tu credencial INE o documento para reclamarlo."
        ),
        texto_cotejo_nombre="Al reclamar se coteja el nombre con la credencial INE.",
        texto_cotejo_nombre_apellidos=(
            "Al reclamar se cotejan nombres y apellidos con la credencial INE o documento."
        ),
        tipos_documento=("INE", "CURP", "PAS"),
        tipo_documento_defecto="INE",
        ambiguo_nacional=False,
    ),
    "US": PerfilPais(
        codigo="US",
        nombre="Estados Unidos",
        prefijo="1",
        longitud_nacional=10,
        movil_nacional_empieza="",
        min_digitos_contacto=7,
        max_digitos_contacto=15,
        min_digitos_whatsapp=10,
        max_digitos_whatsapp=15,
        zona_horaria="America/New_York",
        placeholder_celular="Ej: 212 555 1234",
        ayuda_whatsapp="debe ser un número de 10 dígitos con WhatsApp",
        texto_movil_whatsapp="celular de 10 dígitos con WhatsApp",
        documento_principal="licencia o ID estatal",
        autoridad_documento="autoridad estatal",
        texto_reclamo_documento=(
            "Presenta este código y tu licencia de conducir, ID estatal o pasaporte "
            "para reclamarlo."
        ),
        texto_cotejo_nombre=(
            "Al reclamar se coteja el nombre con la licencia o ID estatal."
        ),
        texto_cotejo_nombre_apellidos=(
            "Al reclamar se cotejan nombres y apellidos con la licencia o ID estatal o "
            "documento."
        ),
        tipos_documento=("DL", "ID", "PAS"),
        tipo_documento_defecto="DL",
        ambiguo_nacional=False,
    ),
    "CA": PerfilPais(
        codigo="CA",
        nombre="Canadá",
        prefijo="1",
        longitud_nacional=10,
        movil_nacional_empieza="",
        min_digitos_contacto=7,
        max_digitos_contacto=15,
        min_digitos_whatsapp=10,
        max_digitos_whatsapp=15,
        zona_horaria="America/Toronto",
        placeholder_celular="Ej: 416 555 1234",
        ayuda_whatsapp="debe ser un número de 10 dígitos con WhatsApp",
        texto_movil_whatsapp="celular de 10 dígitos con WhatsApp",
        documento_principal="licencia de conducir o identificación provincial",
        autoridad_documento="autoridad provincial o federal",
        texto_reclamo_documento=(
            "Presenta este código y tu licencia de conducir, identificación provincial "
            "o pasaporte para reclamarlo."
        ),
        texto_cotejo_nombre=(
            "Al reclamar se coteja el nombre con la licencia de conducir o la "
            "identificación provincial."
        ),
        texto_cotejo_nombre_apellidos=(
            "Al reclamar se cotejan nombres y apellidos con la licencia de conducir, "
            "la identificación provincial o el pasaporte."
        ),
        tipos_documento=("DL", "PID", "PAS"),
        tipo_documento_defecto="DL",
        ambiguo_nacional=False,
    ),
    "BR": PerfilPais(
        codigo="BR",
        nombre="Brasil",
        prefijo="55",
        longitud_nacional=11,
        movil_nacional_empieza="",
        movil_nacional_patron=r"\d{2}9\d{8}",
        min_digitos_contacto=10,
        max_digitos_contacto=15,
        min_digitos_whatsapp=12,
        max_digitos_whatsapp=15,
        zona_horaria="America/Sao_Paulo",
        placeholder_celular="Ej: 11 91234 5678",
        ayuda_whatsapp="debe ser un número de 11 dígitos con WhatsApp",
        texto_movil_whatsapp="celular de 11 dígitos con WhatsApp",
        documento_principal="identificación CPF",
        autoridad_documento="autoridad emisora",
        texto_reclamo_documento=(
            "Presenta este código y tu CPF o documento para reclamarlo."
        ),
        texto_cotejo_nombre="Al reclamar se coteja el nombre con el CPF.",
        texto_cotejo_nombre_apellidos=(
            "Al reclamar se cotejan nombres y apellidos con el CPF o documento."
        ),
        tipos_documento=("CPF", "RG", "CNH", "PAS"),
        tipo_documento_defecto="CPF",
        ambiguo_nacional=False,
    ),
}

# Orden en que se muestran en el selector de /plataforma.
PAISES_HABILITADOS: tuple[str, ...] = ("CO", "MX", "US", "CA", "BR")

# Zonas IANA curadas por país (#258). La primera es la zona por defecto del
# perfil del país; un conjunto sin `zona_horaria` hereda esa.
ZONAS_POR_PAIS: dict[str, tuple[str, ...]] = {
    "CO": ("America/Bogota",),
    "MX": (
        "America/Mexico_City",
        "America/Cancun",
        "America/Merida",
        "America/Monterrey",
        "America/Chihuahua",
        "America/Ciudad_Juarez",
        "America/Hermosillo",
        "America/Mazatlan",
        "America/Bahia_Banderas",
        "America/Tijuana",
    ),
    "US": (
        "America/New_York",
        "America/Chicago",
        "America/Denver",
        "America/Phoenix",
        "America/Los_Angeles",
        "America/Anchorage",
        "Pacific/Honolulu",
        "America/Adak",
        "America/Puerto_Rico",
    ),
    "CA": (
        "America/Toronto",
        "America/Vancouver",
        "America/Edmonton",
        "America/Winnipeg",
        "America/Regina",
        "America/Whitehorse",
        "America/Yellowknife",
        "America/Iqaluit",
        "America/Moncton",
        "America/Halifax",
        "America/St_Johns",
        "America/Goose_Bay",
        "America/Cambridge_Bay",
        "America/Rankin_Inlet",
    ),
    "BR": (
        "America/Sao_Paulo",
        "America/Manaus",
        "America/Cuiaba",
        "America/Rio_Branco",
        "America/Noronha",
        "America/Fortaleza",
        "America/Recife",
        "America/Bahia",
        "America/Belem",
        "America/Maceio",
        "America/Araguaina",
        "America/Porto_Velho",
        "America/Boa_Vista",
        "America/Campo_Grande",
        "America/Eirunepe",
    ),
}


_CLAVES_TIPO_UI = {
    "CC": {
        "etiqueta": "doc.tipo.CC",
        "etiqueta_corta": "doc.etiqueta.CC",
        "pista_numero": "js.id.pista_cc",
        "escanear": "js.id.esc_documento",
        "ayuda_codigo": "js.id.ayuda_codigo_cc",
        "ayuda_manual": "js.id.ayuda_manual_cc",
        "foto_boton": "js.id.tomar_foto_doc",
        "foto_ayuda_sin_codigo": "js.id.foto_sin_codigo",
    },
    "CE": {
        "etiqueta": "doc.tipo.CE",
        "etiqueta_corta": "doc.etiqueta.CE",
        "pista_numero": "js.id.pista_ce",
        "escanear": "js.id.esc_ce",
        "ayuda_codigo": "js.id.ayuda_codigo_ce",
        "ayuda_manual": "js.id.ayuda_manual_ce",
        "foto_boton": "js.id.tomar_foto_doc",
        "foto_ayuda_sin_codigo": "js.id.foto_sin_codigo",
    },
    "PAS": {
        "etiqueta": "doc.tipo.PAS",
        "etiqueta_corta": "doc.etiqueta.PAS",
        "pista_numero": "js.id.pista_pas",
        "ayuda_manual": "js.id.ayuda_manual_pas",
        "foto_boton": "js.id.tomar_foto_pas",
        "foto_ayuda_sin_codigo": "js.id.foto_pasaporte",
    },
    "INE": {
        "etiqueta": "doc.tipo.INE",
        "etiqueta_corta": "doc.etiqueta.INE",
        "pista_numero": "js.id.pista_ine",
        "ayuda_manual": "js.id.ayuda_manual_ine",
        "foto_boton": "js.id.foto_ine",
        "foto_ayuda_sin_codigo": "js.id.foto_ine_ayuda",
    },
    "CURP": {
        "etiqueta": "doc.tipo.CURP",
        "etiqueta_corta": "doc.etiqueta.CURP",
        "pista_numero": "js.id.pista_curp",
        "ayuda_manual": "js.id.ayuda_manual_curp",
        "foto_boton": "js.id.foto_curp",
        "foto_ayuda_sin_codigo": "js.id.foto_curp_ayuda",
    },
    "PID": {
        "etiqueta": "doc.tipo.PID",
        "etiqueta_corta": "doc.etiqueta.PID",
        "pista_numero": "js.id.pista_pid",
        "ayuda_manual": "js.id.ayuda_manual_pid",
        "foto_boton": "js.id.foto_pid",
        "foto_ayuda_sin_codigo": "js.id.foto_pid_ayuda",
    },
    "DL": {
        "etiqueta": "doc.tipo.DL",
        "etiqueta_corta": "doc.etiqueta.DL",
        "pista_numero": "js.id.pista_dl",
        "ayuda_manual": "js.id.ayuda_manual_dl",
        "foto_boton": "js.id.foto_dl",
        "foto_ayuda_sin_codigo": "js.id.foto_dl_ayuda",
    },
    "ID": {
        "etiqueta": "doc.tipo.ID",
        "etiqueta_corta": "doc.etiqueta.ID",
        "pista_numero": "js.id.pista_id",
        "ayuda_manual": "js.id.ayuda_manual_id",
        "foto_boton": "js.id.foto_id",
        "foto_ayuda_sin_codigo": "js.id.foto_id_ayuda",
    },
    "CPF": {
        "etiqueta": "doc.tipo.CPF",
        "etiqueta_corta": "doc.etiqueta.CPF",
        "pista_numero": "js.id.pista_cpf",
        "ayuda_manual": "js.id.ayuda_manual_cpf",
        "foto_boton": "js.id.foto_cpf",
        "foto_ayuda_sin_codigo": "js.id.foto_cpf_ayuda",
    },
    "RG": {
        "etiqueta": "doc.tipo.RG",
        "etiqueta_corta": "doc.etiqueta.RG",
        "pista_numero": "js.id.pista_rg",
        "ayuda_manual": "js.id.ayuda_manual_rg",
        "foto_boton": "js.id.foto_rg",
        "foto_ayuda_sin_codigo": "js.id.foto_rg_ayuda",
    },
    "CNH": {
        "etiqueta": "doc.tipo.CNH",
        "etiqueta_corta": "doc.etiqueta.CNH",
        "pista_numero": "js.id.pista_cnh",
        "ayuda_manual": "js.id.ayuda_manual_cnh",
        "foto_boton": "js.id.foto_cnh",
        "foto_ayuda_sin_codigo": "js.id.foto_cnh_ayuda",
    },
}


def _validar_catalogo() -> None:
    """Invariante de importación: todo país habilitado tiene perfil completo.

    `PAISES_HABILITADOS` conserva el orden del selector y es la única lista de
    aceptación de la API; `PERFILES` es la fuente de reglas. Si divergen, el
    proceso falla al importar en vez de aceptar un país sin perfil o esconder
    un perfil silenciosamente.
    """
    if not re.fullmatch(r"[A-Z]{2}", PAIS_DEFECTO):
        raise RuntimeError("PAIS_DEFECTO debe ser un código ISO de dos letras mayúsculas")
    faltantes = sorted(set(PAISES_HABILITADOS) - set(PERFILES))
    if faltantes:
        raise RuntimeError(f"Países habilitados sin perfil en app/paises.py: {', '.join(faltantes)}")
    sobrantes = sorted(set(PERFILES) - set(PAISES_HABILITADOS))
    if sobrantes:
        raise RuntimeError(f"Perfiles sin país habilitado en app/paises.py: {', '.join(sobrantes)}")
    if PAIS_DEFECTO not in PAISES_HABILITADOS:
        raise RuntimeError(f"El país por defecto {PAIS_DEFECTO} debe estar habilitado")
    if PAIS_DEFECTO not in PERFILES:
        raise RuntimeError(f"El país por defecto {PAIS_DEFECTO} no tiene perfil")
    for codigo in PAISES_HABILITADOS:
        perfil = PERFILES[codigo]
        if perfil.codigo != codigo:
            raise RuntimeError(f"Perfil {codigo} tiene codigo={perfil.codigo!r}")
        desconocidos = sorted(set(perfil.tipos_documento) - set(REGISTRO_DOCUMENTOS))
        if desconocidos:
            raise RuntimeError(
                f"El perfil {codigo} usa tipos de documento no registrados: {', '.join(desconocidos)}"
            )
        if perfil.tipo_documento_defecto not in perfil.tipos_documento:
            raise RuntimeError(
                f"El tipo por defecto {perfil.tipo_documento_defecto!r} no está en el perfil {codigo}"
            )
        if not perfil.prefijo.isdigit():
            raise RuntimeError(f"El prefijo del perfil {codigo} debe ser numérico")
        if not 1 <= len(perfil.prefijo) <= 3:
            raise RuntimeError(
                f"El perfil {codigo} debe usar un prefijo de uno a tres dígitos"
            )
        if perfil.longitud_nacional <= len(perfil.prefijo):
            raise RuntimeError(
                f"El perfil {codigo} necesita longitud_nacional mayor que su prefijo"
            )
        if not isinstance(perfil.movil_nacional_empieza, str) or (
            perfil.movil_nacional_empieza and not perfil.movil_nacional_empieza.isdigit()
        ):
            raise RuntimeError(
                f"El perfil {codigo} necesita movil_nacional_empieza con dígitos o vacío"
            )
        if len(perfil.movil_nacional_empieza) > perfil.longitud_nacional:
            raise RuntimeError(
                f"El perfil {codigo} tiene movil_nacional_empieza más largo que el número nacional"
            )
        if perfil.movil_nacional_patron:
            try:
                re.compile(perfil.movil_nacional_patron)
            except re.error as exc:
                raise RuntimeError(
                    f"El perfil {codigo} tiene un movil_nacional_patron inválido"
                ) from exc
        if perfil.min_digitos_contacto > perfil.max_digitos_contacto:
            raise RuntimeError(f"El perfil {codigo} tiene min/max_digitos_contacto inconsistentes")
        if perfil.min_digitos_whatsapp > perfil.max_digitos_whatsapp:
            raise RuntimeError(f"El perfil {codigo} tiene min/max_digitos_whatsapp inconsistentes")
        largo_nacional_internacional = len(perfil.prefijo) + perfil.longitud_nacional
        if not (
            perfil.min_digitos_contacto
            <= largo_nacional_internacional
            <= perfil.max_digitos_contacto
        ):
            raise RuntimeError(
                f"El perfil {codigo} no acepta el largo internacional de su número nacional"
            )
        if not (
            perfil.min_digitos_whatsapp
            <= largo_nacional_internacional
            <= perfil.max_digitos_whatsapp
        ):
            raise RuntimeError(
                f"El perfil {codigo} no acepta el largo internacional de su número nacional en WhatsApp"
            )
        try:
            ZoneInfo(perfil.zona_horaria)
        except ZoneInfoNotFoundError as exc:
            raise RuntimeError(
                f"El perfil {codigo} usa una zona horaria no válida: {perfil.zona_horaria!r}"
            ) from exc
        zonas = ZONAS_POR_PAIS.get(codigo)
        if not zonas:
            raise RuntimeError(f"El país habilitado {codigo} no tiene zonas en ZONAS_POR_PAIS")
        if perfil.zona_horaria not in zonas:
            raise RuntimeError(
                f"La zona por defecto del perfil {codigo} ({perfil.zona_horaria!r}) "
                "no está en ZONAS_POR_PAIS"
            )
        for zona in zonas:
            try:
                ZoneInfo(zona)
            except ZoneInfoNotFoundError as exc:
                raise RuntimeError(
                    f"ZONAS_POR_PAIS[{codigo!r}] usa una zona no válida: {zona!r}"
                ) from exc
    zonas_sobrantes = sorted(set(ZONAS_POR_PAIS) - set(PAISES_HABILITADOS))
    if zonas_sobrantes:
        raise RuntimeError(
            "ZONAS_POR_PAIS tiene países no habilitados: " + ", ".join(zonas_sobrantes)
        )
    from app import i18n

    catalogos = i18n.catalogos()
    zonas_catalogo = {zona for zonas in ZONAS_POR_PAIS.values() for zona in zonas}
    for idioma, catalogo in catalogos.items():
        faltan_zonas = sorted(
            zona for zona in zonas_catalogo if f"zona.lugar.{zona}" not in catalogo
        )
        if faltan_zonas:
            raise RuntimeError(
                f"El catálogo {idioma} no tiene etiquetas zona.lugar.* para: "
                + ", ".join(faltan_zonas)
            )
    faltan_ui = sorted(set(REGISTRO_DOCUMENTOS) - set(_CLAVES_TIPO_UI))
    if faltan_ui:
        raise RuntimeError(
            f"Tipos de documento sin claves de interfaz: {', '.join(faltan_ui)}"
        )


_validar_catalogo()


def _texto_i18n(clave: str, valor: str, **parametros) -> str:
    from app import i18n

    return i18n.t(clave, **parametros) if i18n.clave_existe(clave) else valor


def normalizar_codigo_pais(valor: str | None, *, defecto: str | None = PAIS_DEFECTO) -> str:
    """Normaliza un código ISO; sin valor usa el país por defecto si se indica."""
    codigo = (valor or "").strip().upper()
    if not codigo:
        if defecto is not None:
            candidato = (defecto or "").strip().upper()
            if not re.fullmatch(r"[A-Z]{2}", candidato):
                raise PaisInvalido(_texto_i18n("error.pais.invalido", "País no válido"))
            if candidato not in PAISES_HABILITADOS or candidato not in PERFILES:
                raise PaisInvalido(
                    _texto_i18n(
                        "error.pais.no_soportado",
                        f"País no soportado: {candidato}",
                        codigo=candidato,
                    )
                )
            return candidato
        raise PaisInvalido(_texto_i18n("error.pais.invalido", "País no válido"))
    if not re.fullmatch(r"[A-Z]{2}", codigo):
        raise PaisInvalido(_texto_i18n("error.pais.invalido", "País no válido"))
    # _validar_catalogo garantiza PAISES_HABILITADOS ⊆ PERFILES.
    if codigo not in PAISES_HABILITADOS or codigo not in PERFILES:
        raise PaisInvalido(
            _texto_i18n(
                "error.pais.no_soportado",
                f"País no soportado: {codigo}",
                codigo=codigo,
            )
        )
    return codigo


def validar_codigo_pais(valor: str | None) -> str:
    """Código obligatorio de un país habilitado; 400 en la API si no existe."""
    return normalizar_codigo_pais(valor, defecto=None)


def obtener_perfil(codigo: str | PerfilPais | None = None) -> PerfilPais:
    """Perfil del país; sin código usa Colombia. Código desconocido → PaisInvalido."""
    if isinstance(codigo, PerfilPais):
        return codigo
    return PERFILES[normalizar_codigo_pais(codigo)]


def perfil_seguro(codigo: str | None = None) -> PerfilPais:
    """Perfil para presentación; un dato histórico inválido cae a Colombia."""
    try:
        return obtener_perfil(codigo)
    except PaisInvalido:
        return PERFILES[PAIS_DEFECTO]


def paises_habilitados() -> tuple[PerfilPais, ...]:
    return tuple(PERFILES[codigo] for codigo in PAISES_HABILITADOS)


def _campo_traducido(base: PerfilPais, canonico: PerfilPais | None, campo: str, clave: str) -> str:
    valor = getattr(base, campo)
    if canonico is not None and valor != getattr(canonico, campo):
        return valor
    return _texto_i18n(clave, valor)


def perfil_traducido(codigo: str | PerfilPais | None = None) -> PerfilPais:
    """Perfil con sus textos visibles en el idioma activo.

    Los perfiles del catálogo usan `pais.<codigo>.*`; un perfil de prueba que
    cambia un campo conserva su valor literal y el resto se traduce si existe
    la clave del idioma.
    """
    base = obtener_perfil(codigo)
    canonico = PERFILES.get(base.codigo)
    codigo_pais = base.codigo
    return dataclasses.replace(
        base,
        nombre=_campo_traducido(base, canonico, "nombre", f"pais.{codigo_pais}.nombre"),
        placeholder_celular=_campo_traducido(
            base, canonico, "placeholder_celular", f"pais.{codigo_pais}.placeholder_celular"
        ),
        ayuda_whatsapp=_campo_traducido(
            base, canonico, "ayuda_whatsapp", f"pais.{codigo_pais}.ayuda_whatsapp"
        ),
        texto_movil_whatsapp=_campo_traducido(
            base,
            canonico,
            "texto_movil_whatsapp",
            f"pais.{codigo_pais}.texto_movil_whatsapp",
        ),
        documento_principal=_campo_traducido(
            base,
            canonico,
            "documento_principal",
            f"pais.{codigo_pais}.documento_principal",
        ),
        autoridad_documento=_campo_traducido(
            base,
            canonico,
            "autoridad_documento",
            f"pais.{codigo_pais}.autoridad_documento",
        ),
        texto_reclamo_documento=_campo_traducido(
            base,
            canonico,
            "texto_reclamo_documento",
            f"pais.{codigo_pais}.texto_reclamo_documento",
        ),
        texto_cotejo_nombre=_campo_traducido(
            base,
            canonico,
            "texto_cotejo_nombre",
            f"pais.{codigo_pais}.texto_cotejo_nombre",
        ),
        texto_cotejo_nombre_apellidos=_campo_traducido(
            base,
            canonico,
            "texto_cotejo_nombre_apellidos",
            f"pais.{codigo_pais}.texto_cotejo_nombre_apellidos",
        ),
    )


def perfil_traducido_seguro(codigo: str | PerfilPais | None = None) -> PerfilPais:
    """Perfil traducido para presentación; un código histórico cae a Colombia."""
    return perfil_traducido(perfil_seguro(codigo))


def opciones_pais() -> list[dict[str, str]]:
    """Opciones del selector de país servidas al cliente.

    `codigo` es el identificador que se envía; `etiqueta` es el texto visible.
    """
    return [
        {
            "codigo": perfil.codigo,
            "nombre": perfil.nombre,
            "prefijo": perfil.prefijo,
            "etiqueta": perfil.etiqueta,
        }
        for perfil in (perfil_traducido(p.codigo) for p in paises_habilitados())
    ]


@lru_cache(maxsize=16)
def _zoneinfo(nombre: str) -> ZoneInfo:
    """Instancia inmutable y cacheada por nombre de zona."""
    return ZoneInfo(nombre)


def zona_horaria_de(codigo: str | PerfilPais | None = None) -> ZoneInfo:
    """Zona por defecto del perfil del país (sin override del conjunto)."""
    return _zoneinfo(obtener_perfil(codigo).zona_horaria)


def _conjunto_objetivo(obj):
    """Acepta un `Conjunto`, un usuario con `conjunto` o None."""
    if obj is None or isinstance(obj, (str, PerfilPais)):
        return None
    try:
        from app.models import Conjunto as _Conjunto
    except Exception:
        _Conjunto = ()
    if _Conjunto and isinstance(obj, _Conjunto):
        return obj
    if hasattr(obj, "conjunto"):
        return getattr(obj, "conjunto", None)
    if hasattr(obj, "pais") and hasattr(obj, "zona_horaria"):
        return obj
    return None


def _zona_guardada(obj) -> ZoneInfo | None:
    """Zona guardada si es un IANA válido; un histórico fuera del catálogo se respeta."""
    nombre = getattr(obj, "zona_horaria", None) if obj is not None else None
    if not isinstance(nombre, str):
        return None
    nombre = nombre.strip()
    if not nombre:
        return None
    pais = getattr(obj, "pais", None)
    conjunto_id = getattr(obj, "id", None)
    if len(nombre) > 64:
        log.warning(
            "zona_horaria_guardada_invalida conjunto=%s pais=%s largo=%s",
            conjunto_id,
            pais,
            len(nombre),
        )
        return None
    try:
        return _zoneinfo(nombre)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        log.warning(
            "zona_horaria_guardada_invalida conjunto=%s pais=%s tipo=%s",
            conjunto_id,
            pais,
            type(exc).__name__,
        )
        return None


def _zona_por_defecto() -> ZoneInfo:
    try:
        return _zoneinfo(PERFILES[PAIS_DEFECTO].zona_horaria)
    except (ZoneInfoNotFoundError, ValueError, TypeError, KeyError):
        log.error("zona_horaria_defecto_invalida")
        return ZoneInfo("UTC")


def zona_pais_de(conjunto) -> ZoneInfo:
    """Zona por defecto del perfil del país del conjunto, con fallback seguro."""
    obj = _conjunto_objetivo(conjunto)
    pais = getattr(obj, "pais", None) if obj is not None else None
    perfil = perfil_seguro(pais if isinstance(pais, str) else None)
    try:
        return _zoneinfo(perfil.zona_horaria)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        log.warning("zona_horaria_perfil_invalida perfil=%s", perfil.codigo)
        return _zona_por_defecto()


def zona_horaria_efectiva(conjunto) -> ZoneInfo:
    """Zona horaria operativa del conjunto.

    Orden: override IANA válido del conjunto → zona del perfil del país →
    Colombia. Un valor histórico inválido o NULL cae a la siguiente opción.
    Si hasta el perfil de Colombia falla en tzdata se registra el error y se
    devuelve UTC como último recurso para no romper el envío de recordatorios.
    """
    obj = _conjunto_objetivo(conjunto)
    guardada = _zona_guardada(obj)
    if guardada is not None:
        return guardada
    pais = getattr(obj, "pais", None) if obj is not None else None
    perfil = perfil_seguro(pais if isinstance(pais, str) else None)
    try:
        return _zoneinfo(perfil.zona_horaria)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        log.warning("zona_horaria_perfil_invalida perfil=%s", perfil.codigo)
        return _zona_por_defecto()


def origen_zona_horaria(conjunto) -> str:
    """`personalizada` si el conjunto tiene una zona IANA válida guardada."""
    return "personalizada" if _zona_guardada(_conjunto_objetivo(conjunto)) else "pais"


def validar_zona_horaria(
    codigo_pais, valor: str | None, actual: str | None = None
) -> str | None:
    """Valida al guardar contra `ZONAS_POR_PAIS` del país del conjunto.

    `None` o cadena vacía limpian el override. Un valor fuera de la lista
    curada se rechaza salvo que sea exactamente el override histórico ya
    guardado y siga siendo un identificador IANA válido.
    """
    if valor is None:
        return None
    texto = str(valor).strip()
    if not texto:
        return None
    codigo = (
        codigo_pais.codigo
        if isinstance(codigo_pais, PerfilPais)
        else codigo_pais
    )
    if not isinstance(codigo, str) or codigo not in PAISES_HABILITADOS:
        raise ZonaHorariaInvalida(
            _texto_i18n(
                "error.pais.no_soportado",
                f"País no soportado: {codigo}",
                codigo=str(codigo or ""),
            )
        )
    if len(texto) > 64:
        raise ZonaHorariaInvalida(
            _texto_i18n(
                "error.zona_horaria.invalida",
                f"Zona horaria no válida para este país: {texto}",
                zona=texto,
            )
        )
    zonas = ZONAS_POR_PAIS.get(codigo, ())
    if texto not in zonas:
        actual_str = actual.strip() if isinstance(actual, str) else ""
        conservado = bool(actual_str) and texto == actual_str
        if not conservado:
            raise ZonaHorariaInvalida(
                _texto_i18n(
                    "error.zona_horaria.invalida",
                    f"Zona horaria no válida para este país: {texto}",
                    zona=texto,
                )
            )
        try:
            _zoneinfo(texto)
        except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
            raise ZonaHorariaInvalida(
                _texto_i18n(
                    "error.zona_horaria.invalida",
                    f"Zona horaria no válida para este país: {texto}",
                    zona=texto,
                )
            ) from exc
    return texto


def opciones_zona_horaria(codigo_pais=None) -> list[dict[str, str]]:
    """Opciones curadas para el selector: `valor` IANA y `etiqueta` localizada."""
    codigo = (
        codigo_pais.codigo
        if isinstance(codigo_pais, PerfilPais)
        else codigo_pais
    )
    perfil = perfil_seguro(codigo if isinstance(codigo, str) else None)
    zonas = ZONAS_POR_PAIS.get(perfil.codigo, ())
    return [
        {
            "valor": zona,
            "etiqueta": f"{_texto_i18n(f'zona.lugar.{zona}', zona)} ({zona})",
        }
        for zona in zonas
    ]


def _texto_tipo_ui(tipo: TipoDocumento, campo: str) -> str:
    valor = getattr(tipo, campo)
    clave = _CLAVES_TIPO_UI.get(tipo.codigo, {}).get(campo)
    return _texto_i18n(clave, valor) if clave else valor


def perfil_ui(
    perfil: str | PerfilPais | None = None, *, zona_horaria: str | None = None
) -> dict:
    """Configuración serializable para plantillas y para identificacion.js.

    `zona_horaria` permite pasar la zona efectiva del conjunto (#258); sin
    ella se usa la zona por defecto del perfil del país.
    """
    actual = perfil_traducido_seguro(perfil)
    if isinstance(zona_horaria, str) and zona_horaria.strip():
        try:
            zona_efectiva = _zoneinfo(zona_horaria.strip()).key
        except (ZoneInfoNotFoundError, ValueError, TypeError):
            try:
                zona_efectiva = _zoneinfo(actual.zona_horaria).key
            except (ZoneInfoNotFoundError, ValueError, TypeError):
                zona_efectiva = PERFILES[PAIS_DEFECTO].zona_horaria
        actual = dataclasses.replace(actual, zona_horaria=zona_efectiva)
    return {
        "codigo": actual.codigo,
        "nombre": actual.nombre,
        "prefijo": actual.prefijo,
        "etiqueta": actual.etiqueta,
        "zona_horaria": actual.zona_horaria,
        "placeholder_celular": actual.placeholder_celular,
        "ayuda_whatsapp": actual.ayuda_whatsapp,
        "texto_movil_whatsapp": actual.texto_movil_whatsapp,
        "documento_principal": actual.documento_principal,
        "autoridad_documento": actual.autoridad_documento,
        "texto_reclamo_documento": actual.texto_reclamo_documento,
        "texto_cotejo_nombre": actual.texto_cotejo_nombre,
        "texto_cotejo_nombre_apellidos": actual.texto_cotejo_nombre_apellidos,
        "tipo_defecto": actual.tipo_documento_defecto,
        "tipos": [
            {
                "valor": tipo.codigo,
                "etiqueta": _texto_tipo_ui(tipo, "etiqueta"),
                "etiqueta_corta": _texto_tipo_ui(tipo, "etiqueta_corta"),
                "con_lector": tipo.con_lector,
                "input_mode": tipo.input_mode,
                "solo_manual": tipo.solo_manual,
                "metodos_codigo": list(tipo.metodos_codigo),
                "pista_numero": _texto_tipo_ui(tipo, "pista_numero"),
                "escanear": _texto_tipo_ui(tipo, "escanear"),
                "ayuda_codigo": _texto_tipo_ui(tipo, "ayuda_codigo"),
                "ayuda_manual": _texto_tipo_ui(tipo, "ayuda_manual"),
                "foto_boton": _texto_tipo_ui(tipo, "foto_boton"),
                "foto_ayuda_sin_codigo": _texto_tipo_ui(tipo, "foto_ayuda_sin_codigo"),
            }
            for tipo in actual.tipos()
        ],
        # Registro global: permite mostrar etiquetas de tipos históricos aunque
        # el país actual no los ofrezca para registros nuevos.
        "etiquetas_tipo": {
            codigo: _texto_i18n(f"doc.etiqueta.{codigo}", tipo.etiqueta)
            for codigo, tipo in REGISTRO_DOCUMENTOS.items()
        },
        "nombres_tipo": {
            codigo: _texto_i18n(f"doc.tipo.{codigo}", tipo.nombre)
            for codigo, tipo in REGISTRO_DOCUMENTOS.items()
        },
    }


def perfil_json(
    codigo: str | PerfilPais | None = None, *, zona_horaria: str | None = None
) -> str:
    """JSON compacto para `data-perfil-pais`.

    Es un dato de presentación: un código histórico o deshabilitado degrada
    explícitamente a Colombia en lugar de romper el render de toda la página.
    """
    try:
        return json.dumps(
            perfil_ui(codigo, zona_horaria=zona_horaria),
            ensure_ascii=False,
            separators=(",", ":"),
        )
    except (TypeError, ValueError):
        try:
            return json.dumps(
                perfil_ui(perfil_seguro(None)), ensure_ascii=False, separators=(",", ":")
            )
        except (TypeError, ValueError):
            return "{}"
