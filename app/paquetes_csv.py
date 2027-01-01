"""Recepción de paquetes por CSV durante una caída del servicio.

El guarda anota las recepciones en un CSV (plantilla en
`app/static/ejemplo_paquetes_contingencia.csv`). Cuando vuelve el servicio,
administración valida el archivo con una vista previa y luego lo importa.

Reglas de la importación:

- Cada fila válida crea un `Package` en `en_porteria`, con el `created_at` de
  la recepción y un código corto para que la entrega siga el flujo normal.
- Los residentes se identifican por `usuario` o por coincidencia exacta de
  nombres, apellidos y ubicación. Una coincidencia ausente o ambigua es error
  de fila.
- Los terceros se crean con `tercero=True` y los datos disponibles.
- La importación es idempotente: la marca única de la fila (o un hash
  determinista de su contenido) se guarda en `packages.clave_contingencia`, y
  una guía ya existente en el conjunto también impide duplicar.
- Solo se importan recepciones (`estado` vacío o `en_porteria`). Las filas que
  digan `entregado`, `devuelto` o `cancelado` se rechazan con un motivo claro:
  no se inventan estados que exigen evidencia de entrega.
- Los paquetes importados quedan marcados con `importado_contingencia=True` y
  los recordatorios los excluyen; no se envían avisos al residente.
- La fecha de recepción se convierte a UTC naive para `Package.created_at`,
  igual que `utcnow()` en el resto de la app; la vista previa muestra la hora
  local de la zona horaria efectiva del conjunto.
- Toda importación confirmada se registra en el control de ediciones con el
  usuario, el conteo de filas y una referencia al archivo (nombre y sha256).
- La importación es por fila para los errores de datos (se informa el motivo y
  el resto sigue) y una sola transacción al final: un fallo no recuperable de
  la base (SQLAlchemyError fuera de IntegrityError) revierte el lote completo
  sin dejar una importación parcial sin registro en el control de ediciones.
  Un IntegrityError que no es de unicidad se informa como error de la fila.
- La unicidad de `clave_contingencia` y un índice único parcial de guías para
  paquetes importados en `en_porteria` respaldan la idempotencia también frente
  a importaciones concurrentes.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, InvalidRequestError, SQLAlchemyError
from sqlalchemy.orm import Session

from app import i18n, pii
from app.tenancy import conjunto_activo_id
from app.configuracion_conjunto import (
    configuracion_ubicacion,
    falta_ubicacion,
    mensaje_ubicacion_faltante,
    mensaje_ubicacion_larga,
    mensaje_ubicacion_obligatoria,
    normalizar_ubicacion,
    texto_destino,
)
from app.contactos import ContactoInvalido, normalizar_celular
from app.models import Conjunto, Package, User
from app.paises import perfil_seguro, zona_horaria_efectiva

log = logging.getLogger("vie")

CSV_MAX_BYTES = 1_000_000
CSV_MAX_FILAS = 1000
CSV_MAX_MB = 1

GUIA_MAX = 40
GUIA_RE = re.compile(r"^[A-Z0-9-]+$")

COLUMNAS = (
    "fecha_hora",
    "destinatario",
    "usuario",
    "nombres",
    "apellidos",
    "torre",
    "apartamento",
    "descripcion",
    "guia",
    "recibido_por",
    "estado",
    "celular",
    "marca_unica",
)
COLUMNAS_OBLIGATORIAS = ("fecha_hora", "destinatario", "apartamento", "recibido_por")
MAX_LARGO = {
    "usuario": 50,
    "nombres": 80,
    "apellidos": 80,
    "descripcion": 200,
    "recibido_por": 120,
    "marca_unica": 80,
    "celular": 20,
}
LARGO_NOMBRE_TERCERO = 120
# Cabecera de la plantilla descargable: mismas columnas en todos los conjuntos.
PLANTILLA_ENCABEZADO = ",".join(COLUMNAS)

ESTADOS_IMPORTABLES = {"", "en porteria"}
ISO_CON_ZONA_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})$"
)


class ErrorFila(ValueError):
    """Error de una fila: se informa por número de línea y el resto sigue."""


def normalizar_guia(valor: str | None) -> str | None:
    """Número de guía opcional: mayúsculas y sin espacios. Acepta letras, dígitos
    y guiones; el formato cambia según la transportadora."""
    guia = (valor or "").strip().upper()
    if not guia:
        return None
    if len(guia) > GUIA_MAX:
        raise ValueError(i18n.t("error.api.guia_larga", max=GUIA_MAX))
    if not GUIA_RE.fullmatch(guia):
        raise ValueError(i18n.t("error.api.guia_formato"))
    return guia


def _normalizar_texto(valor: str | None) -> str:
    """Minúsculas, sin tildes y con espacios colapsados para comparaciones."""
    texto = " ".join((valor or "").split()).casefold()
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )
    return sin_tildes


def _limpiar(valor: str | None) -> str:
    return " ".join((valor or "").split())


def _clave_columna(valor: str | None) -> str:
    return _normalizar_texto(valor).replace(" ", "_")


def _error_archivo(clave: str, **parametros) -> HTTPException:
    """Error del archivo completo (encabezado, tamaño, filas): responde 400."""
    return HTTPException(status_code=400, detail=i18n.t(clave, **parametros))


def _mapear_cabecera(cabecera: list[str], cfg: dict) -> dict[int, str]:
    alias = {columna: columna for columna in COLUMNAS}
    for etiqueta, destino in (
        (cfg["etiqueta_torre"], "torre"),
        (cfg["etiqueta_apartamento"], "apartamento"),
    ):
        clave = _clave_columna(etiqueta)
        # Una etiqueta no puede robar el nombre de una columna reservada ni
        # sobrescribir otra etiqueta ya registrada.
        if clave and clave not in alias:
            alias[clave] = destino
    mapa: dict[int, str] = {}
    vistos: set[str] = set()
    for indice, celda in enumerate(cabecera):
        clave = _clave_columna(celda)
        if not clave:
            raise _error_archivo("error.api.paquetes_csv_columna_vacia")
        nombre = alias.get(clave)
        if nombre is None:
            raise _error_archivo(
                "error.api.paquetes_csv_columna_desconocida", columna=_limpiar(celda)
            )
        if nombre in vistos:
            raise _error_archivo("error.api.paquetes_csv_columna_repetida", columna=nombre)
        vistos.add(nombre)
        mapa[indice] = nombre
    requeridas = list(COLUMNAS_OBLIGATORIAS) + (["torre"] if cfg["usa_torre"] else [])
    faltan = [columna for columna in COLUMNAS if columna in requeridas and columna not in vistos]
    if faltan:
        raise _error_archivo(
            "error.api.paquetes_csv_faltan_columnas", columnas=", ".join(faltan)
        )
    return mapa


def _parsear_filas(raw: bytes) -> tuple[list[tuple[int, list[str]]], list[str]]:
    if not raw:
        raise _error_archivo("error.api.paquetes_csv_vacio")
    if len(raw) > CSV_MAX_BYTES:
        raise _error_archivo("error.api.paquetes_csv_grande", max=CSV_MAX_MB)
    try:
        texto = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise _error_archivo("error.api.paquetes_csv_utf8") from None
    cabecera: list[str] | None = None
    filas: list[tuple[int, list[str]]] = []
    try:
        lector = csv.reader(io.StringIO(texto))
        for fila in lector:
            if not any(celda.strip() for celda in fila):
                continue
            if cabecera is None:
                cabecera = fila
                continue
            filas.append((lector.line_num, fila))
            if len(filas) > CSV_MAX_FILAS:
                raise _error_archivo("error.api.paquetes_csv_demasiadas_filas", max=CSV_MAX_FILAS)
    except csv.Error:
        raise _error_archivo("error.api.paquetes_csv_malformado") from None
    if cabecera is None:
        raise _error_archivo("error.api.paquetes_csv_vacio")
    if not filas:
        raise _error_archivo("error.api.paquetes_csv_vacio")
    return filas, cabecera


def _parsear_fecha_hora(valor: str, zona) -> datetime:
    """Fecha/hora de recepción → UTC naive.

    Formato canónico `AAAA-MM-DD HH:MM` en la zona horaria efectiva del
    conjunto. También se aceptan segundos y marcas ISO 8601 con zona explícita
    (`-05:00`, `Z`). Una marca ISO con `T` pero sin zona se rechaza para no
    asumir una zona distinta.
    """
    texto = _limpiar(valor)
    invalida = i18n.t("error.api.paquetes_csv_fecha_invalida", valor=valor)
    if not texto or len(texto) > 40:
        raise ErrorFila(invalida)
    momento: datetime | None = None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", texto):
        try:
            momento = datetime.strptime(texto, "%Y-%m-%d %H:%M")
        except ValueError:
            momento = None
    elif re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", texto):
        try:
            momento = datetime.strptime(texto, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            momento = None
    elif ISO_CON_ZONA_RE.fullmatch(texto):
        try:
            texto_iso = texto[:-1] + "+00:00" if texto.endswith("Z") else texto
            momento = datetime.fromisoformat(texto_iso)
        except ValueError:
            momento = None
    if momento is None:
        raise ErrorFila(invalida)
    if momento.tzinfo is None:
        local = momento.replace(tzinfo=zona)
    else:
        local = momento.astimezone(zona)
    # El rango se valida en la fecha local del edificio, antes de pasar a UTC,
    # para no rechazar 2000-01-01 00:30 ni 2100-12-31 23:30 por el cambio de día.
    if local.year < 2000 or local.year > 2100:
        raise ErrorFila(invalida)
    # Margen de 5 minutos para relojes desfasados entre dispositivos.
    if local > datetime.now(zona) + timedelta(minutes=5):
        raise ErrorFila(i18n.t("error.api.paquetes_csv_fecha_futura"))
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def _clave_ubicacion(cfg: dict, tower: str | None, apartment: str | None) -> tuple[str, str]:
    torre = (tower or "").strip().casefold() if cfg["usa_torre"] else ""
    return torre, _normalizar_texto(apartment)


def _indice_residentes(
    db: Session, admin: User, cid: int, cfg: dict
) -> tuple[dict[str, list[dict]], dict[tuple[str, str, str, str], list[dict]]]:
    """Índices de residentes activos con solo las columnas necesarias."""
    filas = (
        db.query(
            User.id,
            User.username,
            User.nombres,
            User.apellidos,
            User.tower,
            User.apartment,
        )
        .filter(
            User.conjunto_id == cid,
            User.role == "residente",
            User.active.is_(True),
        )
        .all()
    )
    por_usuario: dict[str, list[dict]] = defaultdict(list)
    por_nombre_ubicacion: dict[tuple[str, str, str, str], list[dict]] = defaultdict(list)
    for fila in filas:
        residente = {
            "id": fila[0],
            "username": fila[1] or "",
            "nombres": fila[2] or "",
            "apellidos": fila[3] or "",
            "tower": fila[4],
            "apartment": fila[5],
        }
        por_usuario[_normalizar_texto(residente["username"])].append(residente)
        torre, apto = normalizar_ubicacion(admin, residente["tower"], residente["apartment"])
        clave = (
            _normalizar_texto(residente["nombres"]),
            _normalizar_texto(residente["apellidos"]),
            _clave_ubicacion(cfg, torre, apto)[0],
            _clave_ubicacion(cfg, torre, apto)[1],
        )
        por_nombre_ubicacion[clave].append(residente)
    return por_usuario, por_nombre_ubicacion


def _validar_fila(
    valores: dict[str, str],
    admin: User,
    cfg: dict,
    por_usuario: dict[str, list[dict]],
    por_nombre_ubicacion: dict[tuple[str, str, str, str], list[dict]],
    zona,
    pais: str,
) -> dict:
    for campo, maximo in MAX_LARGO.items():
        if len(valores[campo]) > maximo:
            raise ErrorFila(
                i18n.t("error.api.paquetes_csv_campo_largo", campo=campo, max=maximo)
            )

    fecha_utc = _parsear_fecha_hora(valores["fecha_hora"], zona)

    destinatario_norm = _normalizar_texto(valores["destinatario"])
    if destinatario_norm in ("residente", "resident"):
        destinatario = "residente"
    elif destinatario_norm in (
        "tercero",
        "tercero no registrado",
        "no registrado",
        "externo",
        "third_party",
        "third party",
    ):
        destinatario = "tercero"
    else:
        raise ErrorFila(
            i18n.t("error.api.paquetes_csv_destinatario_invalido", valor=valores["destinatario"])
        )

    estado_norm = _normalizar_texto(valores["estado"]).replace("_", " ")
    if estado_norm not in ESTADOS_IMPORTABLES:
        raise ErrorFila(
            i18n.t("error.api.paquetes_csv_estado_no_importable", valor=valores["estado"])
        )

    recibido_por = valores["recibido_por"]
    if not recibido_por:
        raise ErrorFila(i18n.t("error.api.paquetes_csv_recibido_por_obligatorio"))

    torre_cruda = valores["torre"]
    if cfg["usa_torre"]:
        if not torre_cruda or not valores["apartamento"]:
            raise ErrorFila(mensaje_ubicacion_obligatoria(admin))
    else:
        if not valores["apartamento"]:
            raise ErrorFila(mensaje_ubicacion_obligatoria(admin))
        torre_cruda = ""
    if len(torre_cruda) > 10 or len(valores["apartamento"]) > 10:
        raise ErrorFila(mensaje_ubicacion_larga(admin))
    tower, apartment = normalizar_ubicacion(admin, torre_cruda, valores["apartamento"])

    descripcion = valores["descripcion"] or None
    try:
        guia = normalizar_guia(valores["guia"])
    except ValueError as exc:
        raise ErrorFila(str(exc)) from exc

    celular = None
    if valores["celular"]:
        try:
            celular = normalizar_celular(valores["celular"], pais)
        except ContactoInvalido as exc:
            raise ErrorFila(str(exc)) from exc

    usuario = valores["usuario"]
    nombres = valores["nombres"]
    apellidos = valores["apellidos"]

    if destinatario == "residente":
        if usuario:
            candidatos = por_usuario.get(_normalizar_texto(usuario), [])
            if not candidatos:
                raise ErrorFila(
                    i18n.t("error.api.paquetes_csv_usuario_no_existe", usuario=usuario)
                )
            if len(candidatos) > 1:
                raise ErrorFila(
                    i18n.t("error.api.paquetes_csv_residente_ambiguo", n=len(candidatos))
                )
            residente = candidatos[0]
            torre_res, apto_res = normalizar_ubicacion(
                admin, residente["tower"], residente["apartment"]
            )
            if falta_ubicacion(admin, torre_res, apto_res):
                raise ErrorFila(
                    mensaje_ubicacion_faltante(admin, contexto="residente_registrado")
                )
            if _clave_ubicacion(cfg, tower, apartment) != _clave_ubicacion(
                cfg, torre_res, apto_res
            ):
                raise ErrorFila(
                    i18n.t(
                        "error.api.paquetes_csv_ubicacion_no_coincide",
                        usuario=residente["username"],
                    )
                )
            tower, apartment = torre_res, apto_res
            resident_id = residente["id"]
        else:
            if not nombres or not apellidos:
                raise ErrorFila(i18n.t("error.api.paquetes_csv_residente_identificacion"))
            clave = (
                _normalizar_texto(nombres),
                _normalizar_texto(apellidos),
                _clave_ubicacion(cfg, tower, apartment)[0],
                _clave_ubicacion(cfg, tower, apartment)[1],
            )
            candidatos = por_nombre_ubicacion.get(clave, [])
            if not candidatos:
                raise ErrorFila(
                    i18n.t(
                        "error.api.paquetes_csv_residente_no_existe",
                        nombre=f"{nombres} {apellidos}",
                    )
                )
            if len(candidatos) > 1:
                raise ErrorFila(
                    i18n.t("error.api.paquetes_csv_residente_ambiguo", n=len(candidatos))
                )
            residente = candidatos[0]
            torre_res, apto_res = normalizar_ubicacion(
                admin, residente["tower"], residente["apartment"]
            )
            if falta_ubicacion(admin, torre_res, apto_res):
                raise ErrorFila(
                    mensaje_ubicacion_faltante(admin, contexto="residente_registrado")
                )
            tower, apartment = torre_res, apto_res
            resident_id = residente["id"]
        nombre_destinatario = (
            f"{residente['nombres']} {residente['apellidos']}".strip()
            or residente["username"]
        )
        tercero = False
        tercero_nombres = None
        tercero_apellidos = None
        nombre_tercero = None
        residente_username = residente["username"]
    else:
        if not nombres or not apellidos:
            raise ErrorFila(i18n.t("error.api.paquetes_csv_tercero_nombre"))
        nombre_tercero = f"{nombres} {apellidos}"
        if len(nombre_tercero) > LARGO_NOMBRE_TERCERO:
            raise ErrorFila(
                i18n.t(
                    "error.api.paquetes_csv_campo_largo",
                    campo="nombres + apellidos",
                    max=LARGO_NOMBRE_TERCERO,
                )
            )
        tercero = True
        tercero_nombres = nombres
        tercero_apellidos = apellidos
        nombre_destinatario = nombre_tercero
        residente_username = None
        resident_id = None

    marca_unica = valores["marca_unica"]
    normalizado_marca = _normalizar_texto(marca_unica)
    if marca_unica and not normalizado_marca:
        marca_unica = ""
    digest_marca = (
        pii.hmac_campo("contingencia", normalizado_marca)
        if normalizado_marca
        else None
    )
    if marca_unica and digest_marca:
        # Se compara sin mayúsculas, tildes ni espacios repetidos para evitar
        # duplicados por diferencias de captura; la marca es PII de búsqueda y
        # se guarda como HMAC ciego, no como texto ni hash plano.
        clave_contingencia = f"marca:{digest_marca}"
        clave_legado = f"marca:{normalizado_marca}"
    else:
        base = {
            "fecha": fecha_utc.isoformat(),
            "destinatario": destinatario,
            "residente": (residente_username or "").lower(),
            "nombres": _normalizar_texto(tercero_nombres or ""),
            "apellidos": _normalizar_texto(tercero_apellidos or ""),
            "torre": (tower or "").casefold(),
            "apartamento": _normalizar_texto(apartment or ""),
            "descripcion": _normalizar_texto(descripcion or ""),
            "guia": guia or "",
            "recibido_por": _normalizar_texto(recibido_por),
            "celular": celular or "",
        }
        serializado = json.dumps(base, sort_keys=True, ensure_ascii=False)
        digest = pii.hmac_campo("contingencia", serializado)
        clave_contingencia = f"auto:{digest}"
        # Compatibilidad con filas importadas antes de #263: su marca era el
        # SHA-256 sin clave del mismo contenido normalizado.
        clave_legado = (
            "auto:" + hashlib.sha256(serializado.encode("utf-8")).hexdigest()
        )

    fecha_local = (
        fecha_utc.replace(tzinfo=timezone.utc).astimezone(zona).strftime("%Y-%m-%d %H:%M")
    )
    return {
        "linea": 0,
        "estado": "crear",
        "motivo": None,
        "datos": {
            "resident_id": resident_id,
            "tercero": tercero,
            "nombre_tercero": nombre_tercero,
            "tercero_nombres": tercero_nombres,
            "tercero_apellidos": tercero_apellidos,
            "tercero_celular": celular if tercero else None,
            "tower": tower,
            "apartment": apartment,
            "description": descripcion,
            "numero_guia": guia,
            "created_at": fecha_utc,
            "recibido_por": recibido_por,
            "clave_contingencia": clave_contingencia,
            "clave_legado": clave_legado,
        },
        "preview": {
            "fecha_hora": fecha_local,
            "destinatario": destinatario,
            "nombre": nombre_destinatario,
            "destino": texto_destino(admin, tower, apartment),
            "descripcion": descripcion or "",
            "guia": guia or "",
            "recibido_por": recibido_por,
            "residente": residente_username or "",
            "marca_unica": marca_unica,
            "celular": celular or "",
        },
    }


def _existentes(
    db: Session, cid: int, claves: set[str], guias: set[str]
) -> tuple[set[str], set[str]]:
    existentes_claves: set[str] = set()
    existentes_guias: set[str] = set()
    claves_lista = sorted(claves)
    for inicio in range(0, len(claves_lista), 400):
        lote = claves_lista[inicio : inicio + 400]
        filas = (
            db.query(Package.clave_contingencia)
            .filter(Package.conjunto_id == cid, Package.clave_contingencia.in_(lote))
            .all()
        )
        existentes_claves.update(fila[0] for fila in filas if fila[0])
    guias_lista = sorted(guias)
    for inicio in range(0, len(guias_lista), 400):
        lote = guias_lista[inicio : inicio + 400]
        filas = (
            db.query(Package.numero_guia)
            .filter(
                Package.conjunto_id == cid,
                Package.numero_guia.in_(lote),
                # Solo bloquea una guía que sigue en portería; una guía ya
                # entregada o cancelada puede reutilizarse legítimamente por
                # la transportadora en otra recepción.
                Package.status == "en_porteria",
            )
            .all()
        )
        existentes_guias.update(fila[0] for fila in filas if fila[0])
    return existentes_claves, existentes_guias


def _motivo_duplicado_clave(clave_contingencia: str) -> str:
    if clave_contingencia.startswith("marca:"):
        return i18n.t("error.api.paquetes_csv_duplicado_marca")
    return i18n.t("error.api.paquetes_csv_duplicado_fila")


def _marcar_duplicados(
    filas: list[dict], existentes_claves: set[str], existentes_guias: set[str]
) -> None:
    vistos_claves = set(existentes_claves)
    vistos_guias = set(existentes_guias)
    for fila in filas:
        if fila["estado"] != "crear":
            continue
        datos = fila["datos"]
        guia = datos["numero_guia"]
        clave = datos["clave_contingencia"]
        clave_legado = datos.get("clave_legado")
        guia_repetida = bool(guia and guia in vistos_guias)
        clave_repetida = clave in vistos_claves or (
            bool(clave_legado) and clave_legado in vistos_claves
        )
        # Se reservan la clave nueva y la legada para que las filas siguientes
        # detecten duplicados por cualquiera de las dos vías.
        vistos_claves.add(clave)
        if clave_legado:
            vistos_claves.add(clave_legado)
        if guia:
            vistos_guias.add(guia)
        if guia_repetida:
            fila["estado"] = "duplicado"
            fila["motivo"] = i18n.t("error.api.paquetes_csv_duplicado_guia", guia=guia)
            continue
        if clave_repetida:
            fila["estado"] = "duplicado"
            fila["motivo"] = _motivo_duplicado_clave(clave)
            continue


def _publicar_fila(fila: dict) -> dict:
    publica = {
        "linea": fila["linea"],
        "estado": fila["estado"],
        "motivo": fila.get("motivo"),
    }
    publica.update(fila.get("preview", {}))
    return publica


def _referencia_archivo(nombre: str | None, digest: str) -> str:
    base = (nombre or "recepciones.csv").replace("\\", "/").split("/")[-1]
    base = "".join(c for c in base if c.isprintable() and c not in "\r\n\t").strip()
    base = base[:40] or "recepciones.csv"
    return f"{base} [{digest[:12]}]"[:80]


def _violacion_unica(error: IntegrityError) -> bool:
    original = getattr(error, "orig", error)
    codigo = getattr(original, "pgcode", None) or getattr(original, "sqlstate", None)
    if codigo == "23505":  # PostgreSQL unique_violation
        return True
    texto = str(original).lower()
    return "unique" in texto or "duplicate key" in texto


def _restriccion_duplicado_contingencia(error: IntegrityError) -> str | None:
    """Clave de contingencia o guía en portería, solo si esa restricción falló."""
    original = getattr(error, "orig", error)
    nombre = str(
        getattr(getattr(original, "diag", None), "constraint_name", None) or ""
    ).lower()
    if nombre:
        if "clave_contingencia" in nombre:
            return "clave"
        if "guia_porteria" in nombre or "numero_guia" in nombre:
            return "guia"
    texto = str(original).lower()
    if "uq_packages_conjunto_clave_contingencia" in texto:
        return "clave"
    if "uq_packages_contingencia_guia_porteria" in texto:
        return "guia"
    # SQLite no expone constraint_name: exige el par de columnas del índice.
    if "unique constraint failed" in texto:
        if "packages.conjunto_id" in texto and "packages.clave_contingencia" in texto:
            return "clave"
        if "packages.conjunto_id" in texto and "packages.numero_guia" in texto:
            return "guia"
    return None


def _estado_duplicado_existente(
    db: Session, cid: int, datos: dict, tipo: str | None = None
) -> tuple[str, str] | None:
    if tipo in (None, "clave"):
        claves_buscar = [datos["clave_contingencia"]]
        if datos.get("clave_legado"):
            claves_buscar.append(datos["clave_legado"])
        existe = (
            db.query(Package.id)
            .filter(
                Package.conjunto_id == cid,
                Package.clave_contingencia.in_(claves_buscar),
            )
            .first()
        )
        if existe is not None:
            return "duplicado", _motivo_duplicado_clave(datos["clave_contingencia"])
    if tipo in (None, "guia"):
        guia = datos["numero_guia"]
        if guia:
            guia_existe = (
                db.query(Package.id)
                .filter(
                    Package.conjunto_id == cid,
                    Package.numero_guia == guia,
                    Package.status == "en_porteria",
                )
                .first()
            )
            if guia_existe is not None:
                return "duplicado", i18n.t(
                    "error.api.paquetes_csv_duplicado_guia", guia=guia
                )
    return None


def _descartar_pendiente(db: Session, pkg: Package) -> None:
    """Expulsa de la sesión un paquete fallido si sigue adjunto."""
    try:
        if pkg in db:
            db.expunge(pkg)
    except InvalidRequestError:
        # Ya no está adjunto (por ejemplo, rollback en cascada del savepoint).
        pass


def _insertar_paquete(
    db: Session,
    api_mod,
    cid: int,
    admin: User,
    datos: dict,
    linea: int,
) -> tuple[str, str | None]:
    """Inserta una fila con reintentos de código corto y errores por fila.

    Una colisión con la clave de contingencia se reporta como duplicado (otro
    administrador pudo importar la misma fila en paralelo). Una colisión de
    código corto o UUID se reintenta con datos nuevos; si persiste, la fila se
    marca como error sin tumbar las filas ya creadas en la misma importación.
    """
    if not datos["tercero"] and datos["resident_id"] is None:
        return "error", i18n.t("error.api.paquetes_csv_error_guardar")
    # Mismo patrón que el alta en línea de terceros: quien registra queda como
    # titular temporal de la FK resident_id (NOT NULL) y tercero=True lo separa
    # de los paquetes propios en los listados.
    resident_id = admin.id if datos["tercero"] else datos["resident_id"]
    for _intento in range(3):
        pkg = Package(
            conjunto_id=cid,
            uuid=str(uuid4()),
            short_code=None,
            resident_id=resident_id,
            description=datos["description"],
            numero_guia=datos["numero_guia"],
            status="en_porteria",
            created_at=datos["created_at"],
            tercero=datos["tercero"],
            nombre_tercero=datos["nombre_tercero"],
            tercero_nombres=datos["tercero_nombres"],
            tercero_apellidos=datos["tercero_apellidos"],
            tercero_celular=datos["tercero_celular"],
            tower=datos["tower"],
            apartment=datos["apartment"],
            recibido_por=datos["recibido_por"],
            importado_contingencia=True,
            clave_contingencia=datos["clave_contingencia"],
        )
        try:
            with db.begin_nested():
                pkg.short_code = api_mod._codigo_unico(db, Package)
                db.add(pkg)
                db.flush()
            return "creado", None
        except IntegrityError as error:
            # El with db.begin_nested() ya revirtió el savepoint; la transacción
            # externa sigue usable para consultar duplicados. Se expulsa el
            # objeto pendiente por si el rollback del savepoint lo dejó en la
            # sesión antes de reintentar con un paquete nuevo.
            _descartar_pendiente(db, pkg)
            original = getattr(error, "orig", error)
            log.warning(
                "paquetes_csv_insert_integridad linea=%s tipo=%s codigo=%s restriccion=%s",
                linea,
                type(error).__name__,
                getattr(original, "pgcode", None)
                or getattr(original, "sqlstate", None)
                or "",
                getattr(getattr(original, "diag", None), "constraint_name", None) or "",
            )
            tipo_duplicado = _restriccion_duplicado_contingencia(error)
            if tipo_duplicado is not None:
                duplicado = _estado_duplicado_existente(db, cid, datos, tipo_duplicado)
                if duplicado is not None:
                    return duplicado
                if tipo_duplicado == "clave":
                    return "duplicado", _motivo_duplicado_clave(
                        datos["clave_contingencia"]
                    )
                return "duplicado", i18n.t(
                    "error.api.paquetes_csv_duplicado_guia", guia=datos["numero_guia"]
                )
            if not _violacion_unica(error):
                return "error", i18n.t("error.api.paquetes_csv_error_guardar")
            duplicado = _estado_duplicado_existente(db, cid, datos)
            if duplicado is not None:
                return duplicado
            # Colisión de short_code o uuid: se reintenta con un Package nuevo.
            continue
        except SQLAlchemyError:
            # Error no recuperable de base (conexión, restricción ajena): se
            # expulsa el objeto pendiente y el lote completo se revierte arriba.
            _descartar_pendiente(db, pkg)
            raise
    # Otra importación pudo insertar la fila mientras se reintentaba el código.
    duplicado = _estado_duplicado_existente(db, cid, datos)
    if duplicado is not None:
        return duplicado
    log.warning("paquetes_csv_reintentos_agotados linea=%s", linea)
    return "error", i18n.t("error.api.paquetes_csv_error_guardar")


def _iniciar_transaccion_sqlite(db: Session) -> None:
    """Fuerza BEGIN real en SQLite antes de los savepoints por fila.

    El driver pysqlite no emite BEGIN para lecturas; sin una transacción
    externa real, RELEASE SAVEPOINT confirma las filas en lugar de dejarlas
    bajo el rollback del lote.
    """
    if db.get_bind().dialect.name != "sqlite":
        return
    conn = db.connection()
    dbapi = getattr(conn.connection, "dbapi_connection", None)
    if dbapi is not None and getattr(dbapi, "in_transaction", False):
        return
    db.execute(text("BEGIN"))


def _procesar(
    raw: bytes,
    admin: User,
    db: Session,
    nombre_archivo: str | None,
    *,
    importar: bool,
) -> dict:
    if importar:
        _iniciar_transaccion_sqlite(db)
    filas_crudas, cabecera = _parsear_filas(raw)
    cid = conjunto_activo_id(admin)
    conjunto = db.get(Conjunto, cid) if cid is not None else None
    if conjunto is None:
        log.warning("paquetes_csv_sin_conjunto admin=%s cid=%s", admin.id, cid)
        db.rollback()
        raise HTTPException(400, i18n.t("error.api.paquetes_csv_sin_conjunto"))
    cfg = configuracion_ubicacion(conjunto)
    zona = zona_horaria_efectiva(conjunto)
    # Un país histórico no habilitado cae a Colombia, igual que la zona efectiva.
    pais = perfil_seguro(conjunto.pais).codigo
    mapa = _mapear_cabecera(cabecera, cfg)
    por_usuario, por_nombre_ubicacion = _indice_residentes(db, admin, cid, cfg)

    filas: list[dict] = []
    for linea, cruda in filas_crudas:
        if len(cruda) > len(mapa) and any(c.strip() for c in cruda[len(mapa):]):
            filas.append(
                {
                    "linea": linea,
                    "estado": "error",
                    "motivo": i18n.t(
                        "error.api.paquetes_csv_fila_columnas",
                        esperadas=len(mapa),
                        recibidas=len(cruda),
                    ),
                    "preview": {},
                }
            )
            continue
        valores = {columna: "" for columna in COLUMNAS}
        for indice, nombre in mapa.items():
            valores[nombre] = _limpiar(cruda[indice]) if indice < len(cruda) else ""
        try:
            fila = _validar_fila(
                valores, admin, cfg, por_usuario, por_nombre_ubicacion, zona, pais
            )
        except ErrorFila as exc:
            filas.append(
                {
                    "linea": linea,
                    "estado": "error",
                    "motivo": str(exc),
                    "preview": {
                        "fecha_hora": valores["fecha_hora"],
                        "destinatario": valores["destinatario"],
                        "nombre": " ".join(
                            parte for parte in (valores["nombres"], valores["apellidos"]) if parte
                        ),
                        "destino": texto_destino(
                            admin,
                            *normalizar_ubicacion(
                                admin, valores["torre"], valores["apartamento"]
                            ),
                        ),
                        "descripcion": valores["descripcion"],
                        "guia": valores["guia"],
                        "recibido_por": valores["recibido_por"],
                        "residente": valores["usuario"],
                        "marca_unica": valores["marca_unica"],
                        "celular": valores["celular"],
                    },
                }
            )
            continue
        fila["linea"] = linea
        filas.append(fila)

    claves: set[str] = set()
    for fila in filas:
        if fila["estado"] != "crear":
            continue
        datos = fila["datos"]
        claves.add(datos["clave_contingencia"])
        if datos.get("clave_legado"):
            claves.add(datos["clave_legado"])
    guias = {
        fila["datos"]["numero_guia"]
        for fila in filas
        if fila["estado"] == "crear" and fila["datos"]["numero_guia"]
    }
    existentes_claves, existentes_guias = _existentes(db, cid, claves, guias)
    _marcar_duplicados(filas, existentes_claves, existentes_guias)

    digest = hashlib.sha256(raw).hexdigest()
    referencia = _referencia_archivo(nombre_archivo, digest)

    if importar:
        from app.routers import api as api_mod

        creados = 0
        duplicados = 0
        rechazados = 0
        try:
            for fila in filas:
                if fila["estado"] != "crear":
                    continue
                estado, motivo = _insertar_paquete(
                    db, api_mod, cid, admin, fila["datos"], fila["linea"]
                )
                fila["estado"] = estado
                fila["motivo"] = motivo

            creados = sum(1 for fila in filas if fila["estado"] == "creado")
            duplicados = sum(1 for fila in filas if fila["estado"] == "duplicado")
            rechazados = sum(1 for fila in filas if fila["estado"] == "error")
            cambios = [
                f"Importación CSV de paquetes: {referencia}",
                f"sha256: {digest}",
                f"filas creadas: {creados}",
                f"filas duplicadas: {duplicados}",
                f"filas rechazadas: {rechazados}",
            ]
            api_mod._registrar_edicion(
                db, "csv", referencia, admin, cambios, conjunto_id=cid
            )
            # La transacción externa ya es real en SQLite (BEGIN explícito)
            # o PostgreSQL; el commit único confirma paquetes y edición.
            db.commit()
            log.info(
                "paquetes_csv_importado por=%s conjunto=%s referencia=%s creados=%s duplicados=%s rechazados=%s",
                admin.username,
                cid,
                referencia,
                creados,
                duplicados,
                rechazados,
            )
        except Exception:
            # Ante un fallo de la transacción no se devuelve respuesta parcial.
            db.rollback()
            raise
        por_crear = 0
    else:
        creados = 0
        duplicados = sum(1 for fila in filas if fila["estado"] == "duplicado")
        rechazados = sum(1 for fila in filas if fila["estado"] == "error")
        por_crear = sum(1 for fila in filas if fila["estado"] == "crear")

    errores = [
        f"línea {fila['linea']}: {fila['motivo']}"
        for fila in filas
        if fila["estado"] == "error"
    ]
    return {
        "ok": True,
        "accion": "importar" if importar else "preview",
        "archivo": {
            "nombre": (nombre_archivo or "recepciones.csv").replace("\\", "/").split("/")[-1],
            "referencia": referencia,
            "sha256": digest,
            "bytes": len(raw),
        },
        "resumen": {
            "total": len(filas),
            "creados": creados,
            "por_crear": por_crear,
            "duplicados": duplicados,
            "rechazados": rechazados,
        },
        "creados": creados,
        "duplicados": duplicados,
        "rechazados": rechazados,
        "errores": errores,
        "filas": [_publicar_fila(fila) for fila in filas],
    }


def previsualizar_paquetes_csv(
    raw: bytes, admin: User, db: Session, nombre_archivo: str | None = None
) -> dict:
    """Valida el CSV y devuelve la vista previa sin escribir en la base."""
    return _procesar(raw, admin, db, nombre_archivo, importar=False)


def importar_paquetes_csv(
    raw: bytes, admin: User, db: Session, nombre_archivo: str | None = None
) -> dict:
    """Importa las filas válidas y registra la importación en el control de ediciones."""
    return _procesar(raw, admin, db, nombre_archivo, importar=True)
