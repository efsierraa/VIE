"""Documentos de identidad aceptados en portería y lectura de sus códigos.

Los campos de identificación de VIE aceptan cédula de ciudadanía (CC), cédula de
extranjería (CE) o pasaporte (PAS). Para las cédulas, el método principal es
recibirlas por su código:

- El **PDF417** de la cédula amarilla con hologramas trae los datos en texto
  plano (número, nombres, apellidos, fecha de nacimiento). Se interpreta con
  los desplazamientos documentados o con los campos separados por NUL.
- El **QR** de la cédula digital en policarbonato y de la cédula de extranjería
  está cifrado por la entidad emisora. No se descifra: se guarda un HMAC-SHA-256
  de su contenido como firma (evidencia) y el número se escribe o llega por MRZ.
- La **MRZ** TD1/TD3, cuando llega como texto, se valida con sus dígitos de
  control.

La firma de evidencia es **canónica** para que se pueda verificar de nuevo el
mismo documento: en PDF417 cubre el número extraído (estable aunque cambien los
NUL entre lectores), en MRZ cubre formato y número, y en QR cubre el contenido
recibido. El servidor analiza el código al registrar la evidencia; no confía en
una firma calculada por el cliente.

El chip NFC del pasaporte (ICAO Doc 9303) no se puede leer desde un navegador
web: Web NFC solo expone NDEF y los documentos de identidad usan ISO-DEP. El
número del pasaporte se digita.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import unicodedata

from app import i18n
from app.paises import REGISTRO_DOCUMENTOS, PerfilPais, obtener_perfil
from app.security import SECRET

# Registro global de códigos conocidos (incluye tipos históricos). Las
# etiquetas no dependen del país actual del conjunto: un registro guardado con
# un tipo que el país ya no ofrece se sigue mostrando con su nombre.
TIPOS_DOCUMENTO = {codigo: tipo.nombre for codigo, tipo in REGISTRO_DOCUMENTOS.items()}
METODOS_DOCUMENTO = ("manual", "pdf417", "qr", "mrz", "foto")
METODOS_CODIGO = frozenset({"pdf417", "qr", "mrz"})
METODOS_EVIDENCIA = METODOS_CODIGO | {"foto"}
TIPO_DEFECTO = "CC"
LARGO_MAXIMO_NUMERO = 30
LARGO_MAXIMO_CONTENIDO = 4096

FIRMA_RE = re.compile(r"^[0-9a-f]{64}$")


class DocumentoInvalido(ValueError):
    """Error de validación con una clave del catálogo lista para traducir."""

    def __init__(self, clave: str, **parametros):
        self.clave = clave
        self.parametros = parametros
        super().__init__(i18n.t(clave, **parametros) if i18n.clave_existe(clave) else clave)


def normalizar_tipo(
    valor: str | None,
    *,
    pais: str | PerfilPais | None = None,
    tipo_guardado: str | None = None,
) -> str:
    """Normaliza el tipo y lo valida contra el perfil del país.

    `tipo_guardado` es el tipo ya persistido del registro y permite conservarlo
    cuando el país dejó de ofrecerlo; nunca debe venir del payload del cliente.
    """
    perfil = obtener_perfil(pais)
    tipo = (valor or "").strip().upper()
    if not tipo:
        defecto = perfil.tipo_documento_defecto
        if defecto not in perfil.tipos_documento or defecto not in REGISTRO_DOCUMENTOS:
            raise DocumentoInvalido("error.doc.tipo_invalido")
        return defecto
    if tipo not in REGISTRO_DOCUMENTOS:
        raise DocumentoInvalido("error.doc.tipo_invalido")
    # Un registro histórico conserva su tipo aunque el país actual ya no lo
    # ofrezca; un tipo nuevo debe estar habilitado en el perfil.
    # `tipo_guardado` solo debe venir de un registro persistido, nunca del
    # payload nuevo del cliente.
    original = (tipo_guardado or "").strip().upper()
    if tipo not in perfil.tipos_documento and (
        not original or original not in REGISTRO_DOCUMENTOS or tipo != original
    ):
        raise DocumentoInvalido("error.doc.tipo_invalido")
    return tipo


def etiqueta_tipo(tipo: str | None) -> str:
    codigo = (tipo or TIPO_DEFECTO).strip().upper()
    if codigo not in TIPOS_DOCUMENTO:
        codigo = TIPO_DEFECTO
    return i18n.t(f"doc.etiqueta.{codigo}")


def nombre_tipo(tipo: str | None) -> str:
    """Nombre completo del tipo para el Excel y textos largos."""
    codigo = (tipo or TIPO_DEFECTO).strip().upper()
    if codigo not in TIPOS_DOCUMENTO:
        codigo = TIPO_DEFECTO
    return i18n.t(f"doc.tipo.{codigo}")


def etiqueta_documento(tipo: str | None, numero: str | None) -> str:
    """Texto para tablas y registros: «C.C. 1020304050», «Pasaporte AB123456»."""
    valor = (numero or "").strip()
    if not valor:
        return ""
    return f"{etiqueta_tipo(tipo)} {valor}"


def etiqueta_metodo(metodo: str | None) -> str:
    codigo = (metodo or "").strip().lower()
    if codigo in METODOS_DOCUMENTO:
        clave = f"doc.metodo.{codigo}"
        if i18n.clave_existe(clave):
            return i18n.t(clave)
    return (metodo or "").strip()


def _nombre_tipo_i18n(codigo: str) -> str:
    """Nombre traducido del tipo, con el registro global como respaldo."""
    clave = f"doc.tipo.{codigo}"
    if i18n.clave_existe(clave):
        return i18n.t(clave)
    info = REGISTRO_DOCUMENTOS.get(codigo)
    return info.nombre if info is not None else codigo


def normalizar_numero(
    tipo: str,
    numero: str | None,
    *,
    original: str | None = None,
) -> str | None:
    """Valida y compacta el número según el tipo de documento.

    La regla del número pertenece al tipo (registro global), no al país actual.
    `original` permite conservar un valor histórico que ya estaba guardado
    aunque no siga el formato actual: editar otro campo no debe romperlo.
    """
    valor = (numero or "").strip()
    if not valor:
        return None
    if len(valor) > LARGO_MAXIMO_NUMERO:
        raise DocumentoInvalido("error.doc.numero_largo")
    info = REGISTRO_DOCUMENTOS.get((tipo or "").strip().upper())
    if info is None:
        raise DocumentoInvalido("error.doc.tipo_invalido")
    if original is not None and valor == (original or "").strip():
        return valor
    compacto = re.sub(r"[\s.]+", "", valor)
    if info.mayusculas:
        compacto = compacto.upper()
    if not info.patron.fullmatch(compacto):
        clave = f"error.doc.{info.codigo.lower()}_formato"
        if i18n.clave_existe(clave):
            raise DocumentoInvalido(clave)
        raise DocumentoInvalido(
            "error.doc.numero_formato",
            tipo=_nombre_tipo_i18n(info.codigo),
        )
    return compacto


def normalizar_firma(valor: str | None) -> str | None:
    firma = (valor or "").strip().lower()
    if not firma:
        return None
    if not FIRMA_RE.fullmatch(firma):
        raise DocumentoInvalido("error.doc.firma_invalida")
    return firma


def normalizar_metodo(
    valor: str | None,
    *,
    tipo: str,
    numero: str | None,
    firma: str | None,
) -> str | None:
    """Coherencia entre método, tipo, número y firma.

    Un método de código exige la firma que devolvió el análisis del código; un
    número sin firma es escritura manual. Sin número no hay documento.
    """
    if not numero and not firma:
        return None
    if not numero:
        raise DocumentoInvalido("error.doc.numero_requerido")
    metodo = (valor or "").strip().lower()
    if not metodo:
        if firma:
            raise DocumentoInvalido("error.doc.metodo_requerido")
        return "manual"
    if metodo not in METODOS_DOCUMENTO:
        raise DocumentoInvalido("error.doc.metodo_invalido")
    if metodo == "manual":
        if firma:
            raise DocumentoInvalido("error.doc.codigo_no_manual")
        return metodo
    if not firma:
        raise DocumentoInvalido("error.doc.falta_firma")
    info = REGISTRO_DOCUMENTOS.get((tipo or "").strip().upper())
    if info is None:
        raise DocumentoInvalido("error.doc.tipo_invalido")
    if metodo in METODOS_CODIGO and metodo not in info.metodos_codigo:
        raise DocumentoInvalido("error.doc.metodo_no_aplica")
    return metodo


def normalizar_documento_con_codigo(
    *,
    tipo: str | None,
    contenido: str | None,
    numero: str | None = None,
    tipo_guardado: str | None = None,
    pais: str | PerfilPais | None = None,
) -> tuple[str | None, str | None, str | None, str | None]:
    """Analiza el código en el servidor y devuelve la evidencia normalizada.

    El número escrito, si viene, debe coincidir con el que trae el código. En
    QR el código no trae número y se exige el escrito. Así la firma guardada
    siempre proviene de un código analizado por el servidor.
    """
    if not (contenido or "").strip("\x00 \t\r\n"):
        raise DocumentoInvalido("error.doc.contenido_requerido")
    resultado = analizar_codigo(tipo, contenido, pais=pais, tipo_guardado=tipo_guardado)
    tipo_codigo = resultado["tipo"]
    numero_codigo = resultado.get("numero")
    escrito = (numero or "").strip()
    if numero_codigo:
        if escrito:
            try:
                escrito_norm = normalizar_numero(tipo_codigo, escrito)
            except DocumentoInvalido as exc:
                raise DocumentoInvalido("error.doc.numero_no_valido_tipo") from exc
            if escrito_norm != numero_codigo:
                raise DocumentoInvalido("error.doc.numero_no_coincide")
        numero_final = numero_codigo
    else:
        if not escrito:
            raise DocumentoInvalido("error.doc.numero_requerido")
        numero_final = escrito
    return normalizar_documento(
        tipo=tipo_codigo,
        numero=numero_final,
        metodo=resultado["formato"],
        firma=resultado["firma"],
        tipo_guardado=tipo_guardado,
        pais=pais,
    )


def normalizar_documento(
    *,
    tipo: str | None = None,
    numero: str | None = None,
    metodo: str | None = None,
    firma: str | None = None,
    original_numero: str | None = None,
    tipo_guardado: str | None = None,
    pais: str | PerfilPais | None = None,
) -> tuple[str | None, str | None, str | None, str | None]:
    """Devuelve (tipo, número, método, firma) listos para la base.

    Sin número ni firma no hay documento: todo queda en None. Con número, el
    tipo por defecto es cédula de ciudadanía.
    """
    tipo_norm = normalizar_tipo(tipo, pais=pais, tipo_guardado=tipo_guardado)
    numero_norm = normalizar_numero(tipo_norm, numero, original=original_numero)
    firma_norm = normalizar_firma(firma)
    metodo_norm = normalizar_metodo(
        metodo, tipo=tipo_norm, numero=numero_norm, firma=firma_norm
    )
    if numero_norm is None:
        return None, None, None, None
    return tipo_norm, numero_norm, metodo_norm, firma_norm


# --- Firma del código escaneado ---------------------------------------------


def firma_codigo(contenido: str) -> str:
    """HMAC-SHA-256 del código escaneado, con la clave del servidor.

    No se guarda el contenido crudo (biometría o datos de terceros): solo esta
    huella, que no se puede invertir sin la clave. Es determinista: el mismo
    código produce la misma firma, también entre despliegues que compartan
    VIE_SECRET, así que no se promete resistencia a correlación.
    """
    clave = hashlib.sha256(f"{SECRET}:vie-documento".encode("utf-8")).digest()
    return hmac.new(clave, str(contenido).encode("utf-8", "surrogatepass"), hashlib.sha256).hexdigest()


def firma_foto_documento(jpeg: bytes) -> str:
    """HMAC de integridad de la foto normalizada (no es una validación de identidad)."""
    if not jpeg:
        raise DocumentoInvalido("error.doc.foto_vacia")
    return firma_codigo("foto\n" + hashlib.sha256(jpeg).hexdigest())


def firmas_coinciden(almacenada: str | None, calculada: str | None) -> bool:
    """Compara dos firmas HMAC en tiempo constante."""
    if not almacenada or not calculada:
        return False
    return hmac.compare_digest(str(almacenada), str(calculada))


# --- PDF417 de la cédula amarilla --------------------------------------------

def _bytes_del_texto(texto: str) -> bytes:
    """Recupera los bytes del código cuando el texto trae caracteres ≤ 255."""
    recorte = texto[:600]
    if all(ord(c) <= 255 for c in recorte):
        return recorte.encode("latin-1", "ignore")
    return recorte.encode("utf-8", "ignore")


def _limpiar_campo(data: bytes) -> str:
    texto = data.replace(b"\x00", b" ").decode("latin-1", "ignore")
    return re.sub(r"\s+", " ", texto).strip()


def _limpiar_nombre(valor: str) -> str:
    texto = valor.replace("\x00", " ").strip()
    texto = re.sub(r"\s+", " ", texto)
    if texto.endswith(("-", "+")):
        texto = ""
    return texto.strip()


def _numero_documento(valor: str) -> str:
    digitos = re.sub(r"\D", "", valor)
    return digitos.lstrip("0") or digitos


def _partes_pdf417(data: bytes, *, con_desplazamientos: bool) -> dict | None:
    """Extrae los campos del PDF417.

    Primero prueba los desplazamientos fijos de 530 bytes (lector 2D o cámara
    que conserva los NUL). Si el lector los colapsó o recortó, prueba la
    estructura separada por NUL (lectores USB en modo teclado).
    """
    if b"PubDSK_" not in data:
        return None
    if con_desplazamientos:
        if len(data) < 168:
            return None
        numero = _numero_documento(_limpiar_campo(data[48:58]))
        apellido1 = _limpiar_campo(data[58:80])
        apellido2 = _limpiar_campo(data[81:104])
        nombre1 = _limpiar_campo(data[104:127])
        nombre2 = _limpiar_nombre(data[127:150].decode("latin-1", "ignore"))
        genero = _limpiar_campo(data[151:152])
        anio = _limpiar_campo(data[152:156])
        mes = _limpiar_campo(data[156:158])
        dia = _limpiar_campo(data[158:160])
        sangre = _limpiar_campo(data[166:168])
    else:
        reducido = re.sub(rb"\x00{2,}", b"\x00", data)
        partes = reducido.split(b"\x00")
        if len(partes) < 7:
            return None
        try:
            if len(partes[2]) > 8:
                numero = _numero_documento(partes[2].decode("latin-1", "ignore")[10:18])
                apellido1 = partes[2].decode("latin-1", "ignore")[18:]
            else:
                partes = partes[1:]
                if len(partes) < 7:
                    return None
                campo_doc = partes[2].decode("latin-1", "ignore")
                if len(campo_doc) < 10:
                    return None
                numero = _numero_documento(campo_doc[:10])
                apellido1 = campo_doc[10:]
            apellido2 = partes[3].decode("latin-1", "ignore")
            nombre1 = partes[4].decode("latin-1", "ignore")
            resto_crudo = partes[5].decode("latin-1", "ignore")
            nombre2 = _limpiar_nombre(resto_crudo)
            resto = partes[6].decode("latin-1", "ignore") if len(partes) > 6 else ""
            if not nombre2 or len(resto) < 18:
                # Cuando el segundo nombre está vacío, los NUL se colapsan y
                # el bloque de género/fecha queda en partes[5]; se reconoce por
                # su forma (dígito de género en la posición 1 y año en 2..6).
                if len(resto_crudo) >= 18 and resto_crudo[1:2] in ("M", "F") and resto_crudo[2:6].isdigit():
                    resto = resto_crudo
                    nombre2 = ""
        except IndexError:
            return None
        if len(resto) < 18:
            return None
        genero = resto[1:2]
        anio = resto[2:6]
        mes = resto[6:8]
        dia = resto[8:10]
        sangre = resto[16:18]
    apellido1 = _limpiar_nombre(apellido1)
    apellido2 = _limpiar_nombre(apellido2)
    nombre1 = _limpiar_nombre(nombre1)
    if not numero or not (nombre1 or apellido1):
        return None
    if not (anio.isdigit() and mes.isdigit() and dia.isdigit()):
        return None
    if not (1900 <= int(anio) <= 2100 and 1 <= int(mes) <= 12 and 1 <= int(dia) <= 31):
        return None
    if genero and genero not in ("M", "F"):
        return None
    if sangre and not re.fullmatch(r"[A-Z0-9]{1,3}[+-]", sangre):
        return None
    nombres = " ".join(p for p in (nombre1, nombre2) if p)
    apellidos = " ".join(p for p in (apellido1, apellido2) if p)
    return {
        "formato": "pdf417",
        "numero": numero,
        "nombres": nombres,
        "apellidos": apellidos,
        "nombre_completo": f"{nombres} {apellidos}".strip(),
        "fecha_nacimiento": f"{anio}-{mes}-{dia}",
    }


def _pdf417_sin_nulos(data: bytes) -> dict | None:
    """Número de documento cuando un lector HID descartó todos los NUL.

    Sin los rellenos de 0x00 no se pueden separar con fiabilidad nombres y
    apellidos, pero sí el bloque de dígitos que sigue al encabezado: sus
    últimos 10 dígitos son el número de documento y los anteriores, la
    tarjeta dactilar. Devuelve solo el número; el cotejo de nombres se omite.
    """
    pos = data.find(b"PubDSK_")
    if pos < 0:
        return None
    resto = data[pos + 7:]
    if resto[:1].isdigit():
        resto = resto[1:]
    digitos = bytearray()
    for byte in resto:
        if 48 <= byte <= 57:
            digitos.append(byte)
        else:
            break
    if len(digitos) < 10 or len(digitos) > 18:
        return None
    crudo = digitos[-10:].decode("ascii")
    numero = crudo.lstrip("0") or crudo
    if not REGISTRO_DOCUMENTOS["CC"].patron.fullmatch(numero):
        return None
    return {
        "formato": "pdf417",
        "numero": numero,
        "nombres": "",
        "apellidos": "",
        "nombre_completo": "",
        "fecha_nacimiento": None,
        "sin_nombres": True,
    }


def parse_pdf417(texto: str) -> dict | None:
    data = _bytes_del_texto(texto)
    if b"PubDSK_" not in data:
        return None
    # Desplazamientos fijos cuando el encabezado está en su posición canónica.
    pos_encabezado = data.find(b"PubDSK_")
    base = pos_encabezado - 16 if pos_encabezado >= 0 else -1
    if base >= 0 and len(data) >= base + 168:
        # Se permite un prefijo (por ejemplo un BOM) antes del encabezado:
        # los desplazamientos son relativos a PubDSK_.
        resultado = _partes_pdf417(data[base:], con_desplazamientos=True)
        if resultado:
            return resultado
    resultado = _partes_pdf417(data, con_desplazamientos=False)
    if resultado:
        return resultado
    return _pdf417_sin_nulos(data)


# --- MRZ TD1 / TD3 -----------------------------------------------------------

PESOS_ICAO = (7, 3, 1)


def _valor_mrz(caracter: str) -> int:
    if caracter == "<":
        return 0
    if caracter.isdigit():
        return int(caracter)
    if "A" <= caracter <= "Z":
        return ord(caracter) - 55
    return 0


def digito_control_mrz(texto: str) -> int:
    return sum(_valor_mrz(c) * PESOS_ICAO[i % 3] for i, c in enumerate(texto)) % 10


def _digito_mrz_ok(texto: str, digito: str) -> bool:
    return digito.isdigit() and digito_control_mrz(texto) == int(digito)


def _nombres_mrz(texto: str) -> tuple[str, str]:
    limpio = texto.strip("<")
    partes = limpio.split("<<", 1)
    apellidos = re.sub(r"\s+", " ", partes[0].replace("<", " ")).strip()
    nombres = re.sub(r"\s+", " ", partes[1].replace("<", " ")).strip() if len(partes) > 1 else ""
    return nombres, apellidos


def _fecha_mrz(valor: str, *, siglo: int = 2000) -> str | None:
    if len(valor) != 6 or not valor.isdigit():
        return None
    yy, mm, dd = int(valor[0:2]), int(valor[2:4]), int(valor[4:6])
    # Las fechas de vigencia cercanas al 2030 corresponden al siglo XXI; las de
    # nacimiento de personas centenarias pueden caer en el siglo XX.
    anio = siglo + yy
    if not (1 <= mm <= 12 and 1 <= dd <= 31):
        return None
    return f"{anio:04d}-{mm:02d}-{dd:02d}"


def _lineas_mrz(texto: str) -> list[str]:
    lineas = [re.sub(r"[^A-Z0-9<]", "", l.upper()) for l in re.split(r"[\r\n]+", texto)]
    lineas = [l for l in lineas if len(l) >= 10]
    return lineas


def _mrz_td1(compacto: str) -> dict | None:
    if len(compacto) < 90:
        return None
    l1, l2, l3 = compacto[0:30], compacto[30:60], compacto[60:90]
    if l1[0:1] not in ("I", "A", "C"):
        return None
    campo_numero = l1[5:14].replace("<", "").upper()
    if not campo_numero:
        return None
    # La cédula colombiana numera el campo con ceros a la izquierda y calcula
    # el dígito sobre el número sin ceros; se acepta cualquiera de las dos.
    if not (_digito_mrz_ok(campo_numero, l1[14]) or _digito_mrz_ok(campo_numero.lstrip("0"), l1[14])):
        return None
    if not _digito_mrz_ok(l2[0:6], l2[6]):
        return None
    if not _digito_mrz_ok(l2[8:14], l2[14]):
        return None
    nacimiento = _fecha_mrz(l2[0:6], siglo=2000 if int(l2[0:2]) <= 30 else 1900)
    vencimiento = _fecha_mrz(l2[8:14], siglo=2000 if int(l2[8:10]) <= 60 else 1900)
    if not nacimiento or not vencimiento:
        return None
    # En la cédula digital el NUIP (10 dígitos) viaja en los datos opcionales
    # de la línea 2; el campo de número de la línea 1 solo trae 9 posiciones y
    # su dígito de control no cubre ese NUIP opcional. El número devuelto desde
    # los datos opcionales es evidencia de lectura, no pasa por el dígito de
    # control de la línea 1; el dígito compuesto tampoco se exige porque el
    # emisor colombiano no sigue siempre el cálculo estándar.
    opcional = l2[18:29].replace("<", "")
    digitos_opcionales = re.sub(r"\D", "", opcional)
    numero = campo_numero.lstrip("0") or campo_numero
    # Solo un NUIP completo de 10 dígitos reemplaza el número de la línea 1;
    # un dato opcional parcialmente leído no debe truncar el número validado.
    if len(digitos_opcionales) == 10:
        numero = digitos_opcionales.lstrip("0") or digitos_opcionales
    nombres, apellidos = _nombres_mrz(l3)
    return {
        "formato": "mrz",
        "mrz_formato": "TD1",
        "numero": numero,
        "nombres": nombres,
        "apellidos": apellidos,
        "nombre_completo": f"{nombres} {apellidos}".strip(),
        "fecha_nacimiento": nacimiento,
        "fecha_vencimiento": vencimiento,
    }


def _mrz_td3(compacto: str) -> dict | None:
    if len(compacto) < 88:
        return None
    l1, l2 = compacto[0:44], compacto[44:88]
    if l1[0:2] != "P<":
        return None
    numero = l2[0:9].replace("<", "").upper()
    if not numero:
        return None
    if not _digito_mrz_ok(l2[0:9], l2[9]):
        return None
    if not _digito_mrz_ok(l2[13:19], l2[19]):
        return None
    if not _digito_mrz_ok(l2[21:27], l2[27]):
        return None
    # El dígito compuesto de TD3 no se exige: algunos emisores no lo calculan
    # igual y los tres dígitos de número, nacimiento y vigencia ya validaron.
    nacimiento = _fecha_mrz(l2[13:19], siglo=2000 if int(l2[13:15]) <= 30 else 1900)
    vencimiento = _fecha_mrz(l2[21:27], siglo=2000 if int(l2[21:23]) <= 60 else 1900)
    if not nacimiento or not vencimiento:
        return None
    nombres, apellidos = _nombres_mrz(l1[5:44])
    return {
        "formato": "mrz",
        "mrz_formato": "TD3",
        "numero": numero,
        "nombres": nombres,
        "apellidos": apellidos,
        "nombre_completo": f"{nombres} {apellidos}".strip(),
        "fecha_nacimiento": nacimiento,
        "fecha_vencimiento": vencimiento,
    }


def parse_mrz(texto: str) -> dict | None:
    """Extrae los datos de una MRZ TD1 (3×30) o TD3 (2×44) si los dígitos cuadran.

    Busca la ventana de líneas que valida, de modo que un OCR con texto
    alrededor (encabezados, ruido) no invalide la MRZ. También acepta la MRZ
    pegada como un solo bloque sin saltos de línea.
    """
    lineas = _lineas_mrz(texto)
    for inicio in range(0, max(0, len(lineas) - 2)):
        w = lineas[inicio:inicio + 3]
        if (
            28 <= len(w[0]) <= 30
            and 28 <= len(w[1]) <= 30
            and 10 <= len(w[2]) <= 30
            and w[0][0:1] in ("I", "A", "C")
        ):
            candidato = "".join(w[i].ljust(30, "<") for i in range(3))
            resultado = _mrz_td1(candidato)
            if resultado:
                return resultado
    for inicio in range(0, max(0, len(lineas) - 1)):
        w = lineas[inicio:inicio + 2]
        if all(len(linea) == 44 for linea in w):
            resultado = _mrz_td3("".join(w))
            if resultado:
                return resultado
    compacto = re.sub(r"[^A-Z0-9<]", "", texto.upper())
    for inicio in range(0, max(0, len(compacto) - 89)):
        if compacto[inicio:inicio + 1] in ("I", "A", "C") and inicio + 5 <= len(compacto) and compacto[inicio + 2:inicio + 5].isalpha():
            resultado = _mrz_td1(compacto[inicio:inicio + 90])
            if resultado:
                return resultado
    for inicio in range(0, max(0, len(compacto) - 87)):
        if compacto[inicio:inicio + 2] == "P<":
            resultado = _mrz_td3(compacto[inicio:inicio + 88])
            if resultado:
                return resultado
    return None


# --- Análisis del código escaneado -------------------------------------------

def _parece_mrz(texto: str) -> bool:
    compacto = re.sub(r"[^A-Z0-9<]", "", texto.upper())
    # Ser MRZ exige largo de documento y prefijo de tipo + país; un QR opaco
    # que contenga «<<» por casualidad no debe rechazarse como MRZ inválida.
    return len(compacto) >= 60 and bool(re.match(r"^(?:ID|I<|IC|AC|P<)[A-Z]{3}", compacto))


def analizar_codigo(
    tipo_valor: str | None,
    contenido: str | None,
    *,
    tipo_guardado: str | None = None,
    pais: str | PerfilPais | None = None,
) -> dict:
    """Interpreta el contenido leído de un código de documento.

    Responde con formato, número (si el código lo trae en claro), nombres,
    apellidos y la firma HMAC del contenido. Un QR cifrado de cédula digital o
    de extranjería se acepta como firma sin número: la persona termina de
    escribir el número.
    """
    perfil = obtener_perfil(pais)
    raw = "" if contenido is None else str(contenido)
    if not raw.strip("\x00 \t\r\n"):
        raise DocumentoInvalido("error.doc.codigo_vacio")
    if len(raw) > LARGO_MAXIMO_CONTENIDO:
        raise DocumentoInvalido("error.doc.codigo_largo")
    tipo_explicito = None
    if (tipo_valor or "").strip():
        tipo_explicito = normalizar_tipo(
            tipo_valor, pais=perfil, tipo_guardado=tipo_guardado
        )
    pdf = parse_pdf417(raw)
    if pdf:
        # Firma canónica: el número del documento, no el contenido crudo (los
        # lectores USB pueden omitir NUL y cambiar el texto sin cambiar la
        # identidad leída). Permite volver a verificar el mismo documento.
        firma = firma_codigo(f"pdf417\n{pdf['numero']}")
        tipo_guardado_norm = (tipo_guardado or "").strip().upper()
        if "CC" not in perfil.tipos_documento and tipo_guardado_norm != "CC":
            raise DocumentoInvalido(
                "error.doc.tipo_no_habilitado",
                tipo=_nombre_tipo_i18n("CC"),
            )
        # El PDF417 identifica el documento como CC y ese tipo derivado
        # prevalece; el tipo explícito ya se validó contra el perfil arriba.
        return {
            "ok": True,
            "tipo": "CC",
            "formato": "pdf417",
            "numero": pdf["numero"],
            "nombres": pdf["nombres"],
            "apellidos": pdf["apellidos"],
            "nombre_completo": pdf["nombre_completo"],
            "fecha_nacimiento": pdf["fecha_nacimiento"],
            "firma": firma,
            "mensaje": i18n.t("doc.mensaje.pdf417"),
        }
    if "PubDSK_" in raw:
        raise DocumentoInvalido("error.doc.pdf417_no_interpretado")

    mrz = parse_mrz(raw)
    if mrz:
        if mrz["mrz_formato"] == "TD3":
            tipo_final = "PAS"
            tipo_guardado_norm = (tipo_guardado or "").strip().upper()
            if tipo_final not in perfil.tipos_documento and tipo_guardado_norm != "PAS":
                raise DocumentoInvalido(
                    "error.doc.tipo_no_habilitado",
                    tipo=_nombre_tipo_i18n("PAS"),
                )
        else:
            # MRZ TD1/TD2: el tipo lo elige la persona; sin tipo explícito se
            # reutiliza el tipo guardado para verificar evidencia histórica.
            if tipo_explicito is None:
                guardado = (tipo_guardado or "").strip().upper()
                if not guardado:
                    raise DocumentoInvalido("error.doc.tipo_requerido_mrz")
                tipo_final = normalizar_tipo(
                    guardado, pais=perfil, tipo_guardado=guardado
                )
            else:
                tipo_final = tipo_explicito
        firma = firma_codigo(f"mrz\n{tipo_final}\n{mrz['mrz_formato']}\n{mrz['numero']}")
        return {
            "ok": True,
            "tipo": tipo_final,
            "formato": "mrz",
            "numero": mrz["numero"],
            "nombres": mrz["nombres"],
            "apellidos": mrz["apellidos"],
            "nombre_completo": mrz["nombre_completo"],
            "fecha_nacimiento": mrz["fecha_nacimiento"],
            "firma": firma,
            "mensaje": i18n.t("doc.mensaje.mrz"),
        }
    if _parece_mrz(raw):
        raise DocumentoInvalido("error.doc.mrz_invalida")

    # QR opaco: el contenido no determina el tipo; usa el elegido o el defecto.
    tipo = tipo_explicito or perfil.tipo_documento_defecto
    tipo_guardado_norm = (tipo_guardado or "").strip().upper()
    if tipo not in REGISTRO_DOCUMENTOS:
        raise DocumentoInvalido("error.doc.tipo_invalido")
    if tipo not in perfil.tipos_documento and not (
        tipo_guardado_norm in REGISTRO_DOCUMENTOS and tipo == tipo_guardado_norm
    ):
        raise DocumentoInvalido("error.doc.tipo_no_habilitado", tipo=_nombre_tipo_i18n(tipo))
    if tipo == "PAS":
        raise DocumentoInvalido("error.doc.pas_sin_codigo")
    if "qr" not in REGISTRO_DOCUMENTOS[tipo].metodos_codigo:
        raise DocumentoInvalido("error.doc.metodo_no_aplica")
    if len(raw) < 16:
        raise DocumentoInvalido("error.doc.codigo_corto")
    firma = firma_codigo(f"qr\n{raw}")
    return {
        "ok": True,
        "tipo": tipo,
        "formato": "qr",
        "numero": None,
        "nombres": None,
        "apellidos": None,
        "nombre_completo": None,
        "fecha_nacimiento": None,
        "firma": firma,
        "mensaje": i18n.t("doc.mensaje.qr"),
    }


def comparar_nombres(esperados: tuple[str, ...] | list[str], *leidos: str | None) -> bool:
    """Compara nombres ignorando tildes, mayúsculas, orden y palabras vacías.

    Sirve para cotejar lo que trae el PDF417 con la etiqueta o el formulario;
    no es una verificación de identidad, solo una alerta de coincidencia.
    """
    def palabras(valores):
        texto = " ".join(v or "" for v in valores)
        texto = unicodedata.normalize("NFKD", texto)
        texto = "".join(c for c in texto if not unicodedata.combining(c))
        return {p for p in re.findall(r"[a-z0-9]+", texto.lower()) if len(p) > 1}

    objetivo = palabras(esperados)
    leido = palabras(leidos)
    if not objetivo or not leido:
        return False
    return leido <= objetivo or objetivo <= leido
