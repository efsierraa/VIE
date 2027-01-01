"""Importación CSV de suscripciones por Conjunto desde /plataforma (#346).

La importación trabaja sobre una Organización existente elegida por
superadministración. Cada fila describe un Conjunto y su suscripción mensual;
no crea Organización, administración ni usuarios. La vista previa valida sin
escribir y la importación crea todo el lote en una sola transacción.

Contrato de estados:
- En la vista previa cada fila queda en ``crear``, ``duplicado``, ``exento`` o
  ``error``. ``convertir_exentos`` no cambia el estado de la vista previa; solo
  marca ``convertira`` en las filas exentas.
- En la importación las filas pasan a ``creado``, ``convertido``, ``duplicado``,
  ``omitido`` o ``error`` (este último no llega a escribirse: cualquier error
  rechaza el lote completo).
- ``puede_importar`` es verdadero cuando no hay filas con error. Las filas
  exentas no bloquean porque por defecto se omiten; solo se convierten si el
  formulario envía explícitamente ``convertir_exentos=true``.
"""

from __future__ import annotations

import csv
import hashlib
import io
import logging
import math
import re
import secrets
from urllib.parse import quote, urlparse

from fastapi import HTTPException
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app import i18n, suscripciones
from app.database import SessionLocal
from app.utils import utcnow
from app.auditoria import registrar_edicion
from app.contactos import ContactoInvalido, normalizar_email
from app.models import (
    ROLE_ADMIN,
    ROLE_ORG_ADMIN,
    Conjunto,
    Organization,
    PruebaSuscripcion,
    Suscripcion,
    User,
    normalizar_busqueda_institucional,
)
from app.paises import PAIS_DEFECTO, PaisInvalido, validar_codigo_pais
from app.tenancy import validar_codigo

log = logging.getLogger("vie")

CSV_MAX_BYTES = 1_000_000
CSV_MAX_FILAS = 1000
CSV_MAX_MB = 1

COLUMNAS = ("conjunto", "codigo", "pais", "precio", "email_pago")
PLANTILLA_ENCABEZADO = ",".join(COLUMNAS)
COLUMNAS_ENLACES = ("organizacion", "conjunto", "codigo", "estado", "precio", "enlace")

_ENTERO_RE = re.compile(r"^\d+$")


class ErrorLote(Exception):
    """Error de lote con detalle de filas que el router convierte en 400."""

    def __init__(
        self,
        clave: str,
        *,
        errores: list[str] | None = None,
        filas: list[dict] | None = None,
        **parametros,
    ):
        self.clave = clave
        self.parametros = parametros
        self.errores = errores
        self.filas = filas
        super().__init__(clave)

    def payload(self) -> dict:
        detalle = i18n.t(self.clave, **self.parametros)
        errores = list(self.errores) if self.errores else [detalle]
        contenido = {
            "ok": False,
            "detail": detalle,
            "errores": errores,
        }
        if self.filas is not None:
            contenido["filas"] = self.filas
        return contenido


def _error_archivo(clave: str, **parametros) -> HTTPException:
    return HTTPException(
        400,
        i18n.t(clave, **parametros),
        headers={"X-Vie-Error": clave},
    )


def _http_error(codigo: int, clave: str, **parametros) -> HTTPException:
    return HTTPException(
        codigo,
        i18n.t(clave, **parametros),
        headers={"X-Vie-Error": clave},
    )


def _limpiar(valor: str | None) -> str:
    return " ".join((valor or "").split())


def _clave_nombre(valor: str | None) -> str:
    return _limpiar(valor).casefold()


def _nombre_archivo(nombre: str | None) -> str:
    base = (nombre or "suscripciones.csv").replace("\\", "/").split("/")[-1]
    base = "".join(c for c in base if c.isprintable() and c not in "\r\n\t").strip()
    return base[:80] or "suscripciones.csv"


def _referencia_archivo(nombre: str | None, digest: str) -> str:
    base = _nombre_archivo(nombre)[:40] or "suscripciones.csv"
    return f"{base} [{digest[:12]}]"[:80]


def _parsear_csv(raw: bytes) -> tuple[list[tuple[int, list[str]]], dict[int, str]]:
    if not raw:
        raise _error_archivo("error.api.suscripciones_csv_vacio")
    if len(raw) > CSV_MAX_BYTES:
        raise _error_archivo("error.api.suscripciones_csv_grande", max=CSV_MAX_MB)
    try:
        texto = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise _error_archivo("error.api.suscripciones_csv_utf8") from None
    cabecera: list[str] | None = None
    filas: list[tuple[int, list[str]]] = []
    try:
        lector = csv.reader(io.StringIO(texto))
        numero_fila = 1
        for fila in lector:
            if not any(celda.strip() for celda in fila):
                numero_fila += 1
                continue
            if cabecera is None:
                cabecera = fila
                numero_fila += 1
                continue
            filas.append((numero_fila, fila))
            numero_fila += 1
            if len(filas) > CSV_MAX_FILAS:
                raise _error_archivo(
                    "error.api.suscripciones_csv_demasiadas_filas", max=CSV_MAX_FILAS
                )
    except csv.Error:
        raise _error_archivo("error.api.suscripciones_csv_malformado") from None
    if cabecera is None or not filas:
        raise _error_archivo("error.api.suscripciones_csv_vacio")
    mapa: dict[int, str] = {}
    vistos: set[str] = set()
    for indice, celda in enumerate(cabecera):
        limpia = (celda or "").strip().lower()
        if not limpia:
            raise _error_archivo("error.api.suscripciones_csv_columna_vacia")
        if limpia not in COLUMNAS:
            raise _error_archivo(
                "error.api.suscripciones_csv_columna_desconocida",
                columna=(celda or "").strip(),
            )
        if limpia in vistos:
            raise _error_archivo(
                "error.api.suscripciones_csv_columna_repetida", columna=limpia
            )
        vistos.add(limpia)
        mapa[indice] = limpia
    faltan = [columna for columna in COLUMNAS if columna not in vistos]
    if faltan:
        raise _error_archivo(
            "error.api.suscripciones_csv_faltan_columnas",
            columnas=", ".join(faltan),
        )
    return filas, mapa


def _valores_de_fila(fila: list[str], mapa: dict[int, str]) -> dict[str, str]:
    valores = {columna: "" for columna in COLUMNAS}
    for indice, nombre in mapa.items():
        if indice < len(fila):
            valores[nombre] = _limpiar(fila[indice])
    return valores


def _organizacion_o_404(db: Session, organization_id: int) -> Organization:
    org = db.get(Organization, organization_id)
    if org is None:
        raise _http_error(
            404, "error.api.suscripciones_csv_organizacion_no_encontrada"
        )
    return org


def _correo_admin_organizacion(db: Session, organization_id: int) -> str | None:
    filas = (
        db.query(User.email)
        .join(Conjunto, User.conjunto_id == Conjunto.id)
        .filter(
            Conjunto.organization_id == organization_id,
            User.role == ROLE_ADMIN,
        )
        .order_by(User.active.desc(), User.id.asc())
        .all()
    )
    for (correo_crudo,) in filas:
        try:
            correo = normalizar_email(correo_crudo)
        except ContactoInvalido:
            continue
        if correo:
            return correo
    filas_org = (
        db.query(User.email)
        .filter(
            User.organization_id == organization_id,
            User.role == ROLE_ORG_ADMIN,
            User.conjunto_id.is_(None),
            User.email.isnot(None),
            User.email != "",
        )
        .order_by(User.active.desc(), User.id.asc())
        .all()
    )
    for (correo_crudo,) in filas_org:
        try:
            correo = normalizar_email(correo_crudo)
        except ContactoInvalido:
            continue
        if correo:
            return correo
    return None


def _url_enlace_token(base_url: str | None, token: str | None) -> str | None:
    if not token:
        return None
    ruta = f"/suscripcion/estado/{quote(token, safe='')}"
    base = (base_url or "").rstrip("/")
    return f"{base}{ruta}" if base else ruta


def _url_enlace(base_url: str | None, suscripcion: Suscripcion | None) -> str | None:
    if suscripcion is None:
        return None
    return _url_enlace_token(base_url, suscripcion.checkout_token)


def _origen_publico(base_url: str | None) -> str:
    base = (base_url or "").strip()
    if not base:
        return ""
    partes = urlparse(base)
    if partes.scheme in ("http", "https") and partes.netloc:
        return f"{partes.scheme}://{partes.netloc}"
    return ""


def _fila_publica(fila: dict) -> dict:
    publica = {
        clave: valor for clave, valor in fila.items() if not clave.startswith("_")
    }
    publica.setdefault("enlace", None)
    publica.setdefault("conjunto_id", None)
    publica.setdefault("suscripcion_id", None)
    publica.setdefault("convertido", False)
    publica["origen_exento"] = bool(fila.get("_era_exento"))
    return publica


def _resumen(filas: list[dict]) -> dict:
    return {
        "total": len(filas),
        "crear": sum(1 for fila in filas if fila["estado"] == "crear"),
        "duplicados": sum(1 for fila in filas if fila["estado"] == "duplicado"),
        "exentos": sum(1 for fila in filas if fila.get("_era_exento")),
        "errores": sum(1 for fila in filas if fila["estado"] == "error"),
    }


def _evaluar_filas(
    db: Session,
    org: Organization,
    filas_crudas: list[tuple[int, list[str]]],
    mapa: dict[int, str],
    *,
    convertir_exentos: bool,
    base_url: str | None = None,
    bloquear: bool = True,
) -> list[dict]:
    """Valida todas las filas contra la base y devuelve filas con estado."""
    cfg = suscripciones.config_lectura(db)
    precio_defecto = int(cfg.precio_cop)
    configurados = (
        db.query(Conjunto)
        .options(joinedload(Conjunto.suscripcion))
        .filter(Conjunto.organization_id == org.id)
        .all()
    )
    por_nombre_org: dict[str, Conjunto] = {}
    for conjunto in configurados:
        por_nombre_org.setdefault(_clave_nombre(conjunto.name), conjunto)

    # Se leen primero los valores crudos para consultar en lote los códigos que
    # ya existen globalmente, sin una consulta por fila.
    preliminares: list[tuple[int, dict[str, str], tuple | None]] = []
    codigos: set[str] = set()
    for linea, cruda in filas_crudas:
        valores = _valores_de_fila(cruda, mapa)
        error_estructura = None
        if len(cruda) > len(mapa):
            error_estructura = i18n.t(
                "error.api.suscripciones_csv_fila_columnas",
                esperadas=len(mapa),
                recibidas=len(cruda),
            )
        else:
            codigo_crudo = valores["codigo"].strip().lower()
            if codigo_crudo:
                try:
                    codigos.add(validar_codigo(codigo_crudo))
                except ValueError:
                    pass
        preliminares.append((linea, valores, error_estructura))

    existentes_global: dict[str, Conjunto] = {}
    codigos_org_existentes: set[str] = set()
    codigos_lista = sorted(codigos)
    for inicio in range(0, len(codigos_lista), 400):
        lote = codigos_lista[inicio : inicio + 400]
        if bloquear:
            # Bloquea solo filas de `conjuntos`; PostgreSQL rechaza FOR SHARE
            # sobre el lado nullable de los LEFT JOIN que agrega el eager load.
            db.query(Conjunto.id).filter(
                func.lower(Conjunto.code).in_(lote)
            ).order_by(Conjunto.id).with_for_update().all()
        consulta = (
            db.query(Conjunto)
            .options(joinedload(Conjunto.suscripcion))
            .filter(func.lower(Conjunto.code).in_(lote))
        )
        for conjunto in consulta.all():
            existentes_global[(conjunto.code or "").strip().lower()] = conjunto
        for (codigo_org,) in (
            db.query(Organization.code)
            .filter(
                Organization.code.isnot(None),
                func.lower(func.trim(Organization.code)).in_(lote),
            )
            .all()
        ):
            if codigo_org:
                codigos_org_existentes.add(codigo_org.strip().lower())

    codigo_org_propia = (org.code or "").strip().lower()

    correo_fallback: str | None = None
    correo_fallback_calculado = False
    codigos_vistos: set[str] = set()
    nombres_vistos: set[str] = set()
    filas: list[dict] = []

    for linea, valores, error_estructura in preliminares:
        base = {
            "linea": linea,
            "conjunto": valores["conjunto"],
            "codigo": valores["codigo"],
            "pais": valores["pais"],
            "precio": None,
            "email_pago": valores["email_pago"] or None,
            "estado": "error",
            "motivo": None,
            "enlace": None,
            "conjunto_id": None,
            "suscripcion_id": None,
            "convertido": False,
            "convertira": False,
            "_datos": {},
        }
        if error_estructura is not None:
            base["motivo"] = error_estructura
            filas.append(base)
            continue

        nombre = valores["conjunto"]
        if not 2 <= len(nombre) <= suscripciones.MAX_LARGO_NOMBRE:
            base["motivo"] = i18n.t(
                "error.api.suscripciones_csv_conjunto_invalido"
            )
            filas.append(base)
            continue
        clave_nombre = _clave_nombre(nombre)

        codigo_crudo = valores["codigo"].strip().lower()
        try:
            codigo = validar_codigo(codigo_crudo)
        except ValueError:
            base["motivo"] = i18n.t("error.api.suscripciones_csv_codigo_invalido")
            filas.append(base)
            continue
        base["codigo"] = codigo

        pais_crudo = valores["pais"].strip()
        if not pais_crudo:
            pais = PAIS_DEFECTO
        else:
            try:
                pais = validar_codigo_pais(pais_crudo)
            except PaisInvalido:
                base["motivo"] = i18n.t(
                    "error.api.suscripciones_csv_pais_invalido", pais=pais_crudo
                )
                filas.append(base)
                continue
        base["pais"] = pais

        precio_crudo = valores["precio"].strip()
        if not precio_crudo:
            precio = precio_defecto
        else:
            if not _ENTERO_RE.fullmatch(precio_crudo):
                base["motivo"] = i18n.t(
                    "error.api.suscripciones_csv_precio_invalido",
                    minimo=suscripciones.MIN_PRECIO,
                    maximo=suscripciones.MAX_PRECIO,
                )
                filas.append(base)
                continue
            precio = int(precio_crudo)
            if not suscripciones.MIN_PRECIO <= precio <= suscripciones.MAX_PRECIO:
                base["motivo"] = i18n.t(
                    "error.api.suscripciones_csv_precio_invalido",
                    minimo=suscripciones.MIN_PRECIO,
                    maximo=suscripciones.MAX_PRECIO,
                )
                filas.append(base)
                continue
        base["precio"] = precio

        email_crudo = valores["email_pago"].strip()
        if email_crudo:
            try:
                email_pago = normalizar_email(email_crudo)
            except ContactoInvalido:
                email_pago = None
            if not email_pago:
                base["motivo"] = i18n.t(
                    "error.api.suscripciones_csv_email_pago_invalido"
                )
                filas.append(base)
                continue
        else:
            if not correo_fallback_calculado:
                correo_fallback = _correo_admin_organizacion(db, org.id)
                correo_fallback_calculado = True
            if not correo_fallback:
                base["motivo"] = i18n.t(
                    "error.api.suscripciones_csv_email_pago_obligatorio"
                )
                filas.append(base)
                continue
            email_pago = correo_fallback
        base["email_pago"] = email_pago

        if codigo in codigos_vistos:
            base["motivo"] = i18n.t(
                "error.api.suscripciones_csv_codigo_duplicado_csv", codigo=codigo
            )
            filas.append(base)
            continue
        if clave_nombre in nombres_vistos:
            base["motivo"] = i18n.t(
                "error.api.suscripciones_csv_conjunto_duplicado_csv",
                conjunto=nombre,
            )
            filas.append(base)
            continue
        codigos_vistos.add(codigo)
        nombres_vistos.add(clave_nombre)

        existente = existentes_global.get(codigo)
        if existente is not None:
            if existente.organization_id != org.id:
                base["motivo"] = i18n.t(
                    "error.api.suscripciones_csv_codigo_otra_organizacion",
                    codigo=codigo,
                )
                filas.append(base)
                continue
            if _clave_nombre(existente.name) != clave_nombre:
                base["motivo"] = i18n.t(
                    "error.api.suscripciones_csv_codigo_nombre_no_coincide",
                    codigo=codigo,
                    conjunto=existente.name,
                )
                filas.append(base)
                continue
            suscripcion = getattr(existente, "suscripcion", None)
            base["conjunto_id"] = existente.id
            if suscripcion is not None:
                base["estado"] = "duplicado"
                base["motivo"] = i18n.t("error.api.suscripciones_csv_duplicado")
                base["suscripcion_id"] = suscripcion.id
                base["enlace"] = _url_enlace(base_url, suscripcion)
                base["_datos"] = {
                    "nombre": nombre,
                    "codigo": codigo,
                    "pais": pais,
                    "precio": precio,
                    "email_pago": email_pago,
                    "existente_id": existente.id,
                    "checkout_token": suscripcion.checkout_token,
                }
            else:
                base["estado"] = "exento"
                base["motivo"] = i18n.t("error.api.suscripciones_csv_exento_aviso")
                base["convertira"] = bool(convertir_exentos)
                base["_era_exento"] = True
                base["_datos"] = {
                    "nombre": nombre,
                    "codigo": codigo,
                    "pais": pais,
                    "precio": precio,
                    "email_pago": email_pago,
                    "existente_id": existente.id,
                    "checkout_token": None,
                }
            filas.append(base)
            continue

        if codigo in codigos_org_existentes:
            base["motivo"] = (
                i18n.t("suscripcion.error.codigo_duplicado")
                if codigo == codigo_org_propia
                else i18n.t(
                    "error.api.suscripciones_csv_codigo_otra_organizacion",
                    codigo=codigo,
                )
            )
            filas.append(base)
            continue

        mismo_nombre = por_nombre_org.get(clave_nombre)
        if mismo_nombre is not None:
            base["motivo"] = i18n.t(
                "error.api.suscripciones_csv_nombre_codigo_no_coincide",
                codigo=mismo_nombre.code,
            )
            filas.append(base)
            continue

        base["estado"] = "crear"
        base["_datos"] = {
            "nombre": nombre,
            "codigo": codigo,
            "pais": pais,
            "precio": precio,
            "email_pago": email_pago,
            "existente_id": None,
            "checkout_token": None,
        }
        filas.append(base)

    nuevos = sum(1 for fila in filas if fila["estado"] == "crear")
    if nuevos and len(configurados) + nuevos > suscripciones.MAX_CONJUNTOS_ORG:
        raise ErrorLote(
            "error.api.suscripciones_csv_limite_org",
            errores=[
                i18n.t(
                    "error.api.suscripciones_csv_limite_org",
                    max=suscripciones.MAX_CONJUNTOS_ORG,
                )
            ],
            filas=[_fila_publica(fila) for fila in filas],
            max=suscripciones.MAX_CONJUNTOS_ORG,
        )
    return filas


def _resetear_filas_revertidas(filas: list[dict]) -> None:
    for fila in filas:
        if fila["estado"] in ("creado", "convertido"):
            fila["estado"] = "error"
            fila["motivo"] = i18n.t("error.api.suscripciones_csv_con_errores")
            fila["conjunto_id"] = None
            fila["suscripcion_id"] = None
            fila["enlace"] = None
            fila["convertido"] = False


def _errores_texto(filas: list[dict]) -> list[str]:
    return [
        i18n.t(
            "error.api.suscripciones_csv_fila_error",
            linea=fila["linea"],
            motivo=fila["motivo"],
        )
        for fila in filas
        if fila["estado"] == "error"
    ]


def _contexto_archivo(raw: bytes, nombre_archivo: str | None) -> tuple[dict, str]:
    digest = hashlib.sha256(raw).hexdigest()
    nombre = _nombre_archivo(nombre_archivo)
    referencia = _referencia_archivo(nombre, digest)
    return (
        {
            "nombre": nombre,
            "referencia": referencia,
            "sha256": digest,
            "bytes": len(raw),
        },
        referencia,
    )


def previsualizar_suscripciones_csv(
    raw: bytes,
    admin: User,
    db: Session,
    organization_id: int,
    *,
    nombre_archivo: str | None = None,
    convertir_exentos: bool = False,
    base_url: str | None = None,
) -> dict:
    """Valida el CSV sin escribir en la base."""
    filas_crudas, mapa = _parsear_csv(raw)
    org = _organizacion_o_404(db, organization_id)
    filas = _evaluar_filas(
        db,
        org,
        filas_crudas,
        mapa,
        convertir_exentos=convertir_exentos,
        base_url=base_url,
        bloquear=False,
    )
    archivo, _referencia = _contexto_archivo(raw, nombre_archivo)
    resumen = _resumen(filas)
    return {
        "ok": True,
        "accion": "preview",
        "organizacion": {"id": org.id, "name": org.name},
        "convertir_exentos": bool(convertir_exentos),
        "archivo": archivo,
        "resumen": resumen,
        "puede_importar": resumen["errores"] == 0,
        "errores": _errores_texto(filas),
        "filas": [_fila_publica(fila) for fila in filas],
    }


def importar_suscripciones_csv(
    raw: bytes,
    admin: User,
    db: Session,
    organization_id: int,
    *,
    nombre_archivo: str | None = None,
    convertir_exentos: bool = False,
    base_url: str | None = None,
) -> dict:
    """Importa el lote completo en una sola transacción o no crea nada.

    Bloquea la fila de Organization con FOR UPDATE cuando el motor lo soporta
    para serializar importaciones de la misma organización; los índices únicos
    de código y nombre de Conjunto son la última defensa ante concurrencia.
    """
    filas_crudas, mapa = _parsear_csv(raw)
    org = (
        db.query(Organization)
        .filter(Organization.id == organization_id)
        .with_for_update()
        .populate_existing()
        .first()
    )
    if org is None:
        raise _http_error(
            404, "error.api.suscripciones_csv_organizacion_no_encontrada"
        )
    try:
        filas = _evaluar_filas(
            db,
            org,
            filas_crudas,
            mapa,
            convertir_exentos=convertir_exentos,
            base_url=base_url,
        )
    except ErrorLote:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        log.exception(
            "suscripciones_csv_error_evaluar org=%s actor=%s",
            org.id,
            admin.username,
        )
        raise
    errores = _errores_texto(filas)
    if errores:
        db.rollback()
        raise ErrorLote(
            "error.api.suscripciones_csv_con_errores",
            errores=errores,
            filas=[_fila_publica(fila) for fila in filas],
        )

    archivo, referencia = _contexto_archivo(raw, nombre_archivo)
    creados = convertidos = duplicados = omitidos = 0
    try:
        for fila in filas:
            datos = fila["_datos"]
            nombre = datos["nombre"]
            codigo = datos["codigo"]
            if fila["estado"] == "crear":
                conjunto = Conjunto(
                    organization_id=org.id,
                    name=nombre,
                    code=codigo,
                    pais=datos["pais"],
                    active=True,
                )
                db.add(conjunto)
                db.flush()
                suscripcion = Suscripcion(
                    conjunto_id=conjunto.id,
                    admin_id=None,
                    estado=suscripciones.ESTADO_PENDIENTE,
                    proveedor=suscripciones.PROVEEDOR_MERCADOPAGO,
                    precio_cop=datos["precio"],
                    moneda="COP",
                    payer_email=datos["email_pago"],
                    checkout_token=secrets.token_urlsafe(32),
                )
                db.add(suscripcion)
                db.flush()
                registrar_edicion(
                    db,
                    "conjunto",
                    str(conjunto.id),
                    admin,
                    [
                        f"conjunto creado por CSV: {nombre} ({codigo})",
                        f"suscripción pendiente id={suscripcion.id}: {datos['precio']} COP",
                        f"archivo: {referencia}",
                    ],
                    conjunto_id=conjunto.id,
                )
                fila["estado"] = "creado"
                fila["motivo"] = None
                fila["conjunto_id"] = conjunto.id
                fila["suscripcion_id"] = suscripcion.id
                fila["enlace"] = _url_enlace(base_url, suscripcion)
                creados += 1
                continue

            if fila["estado"] == "exento":
                if not convertir_exentos:
                    fila["estado"] = "omitido"
                    fila["motivo"] = i18n.t(
                        "error.api.suscripciones_csv_omitido"
                    )
                    omitidos += 1
                    continue
                db.query(Conjunto.id).filter(
                    Conjunto.id == datos["existente_id"]
                ).with_for_update().all()
                conjunto = (
                    db.query(Conjunto)
                    .filter(Conjunto.id == datos["existente_id"])
                    .populate_existing()
                    .first()
                )
                if conjunto is None:
                    raise ErrorLote(
                        "error.api.suscripciones_csv_con_errores",
                        errores=[
                            i18n.t(
                                "error.api.suscripciones_csv_fila_error",
                                linea=fila["linea"],
                                motivo=i18n.t(
                                    "error.api.suscripciones_csv_conjunto_inexistente"
                                ),
                            )
                        ],
                        filas=[_fila_publica(f) for f in filas],
                    )
                if (
                    db.query(Suscripcion)
                    .filter(Suscripcion.conjunto_id == conjunto.id)
                    .first()
                    is not None
                ):
                    raise ErrorLote(
                        "error.api.suscripciones_csv_con_errores",
                        errores=[
                            i18n.t(
                                "error.api.suscripciones_csv_fila_error",
                                linea=fila["linea"],
                                motivo=i18n.t("error.api.suscripciones_csv_duplicado"),
                            )
                        ],
                        filas=[_fila_publica(f) for f in filas],
                    )
                suscripcion = Suscripcion(
                    conjunto_id=conjunto.id,
                    admin_id=None,
                    estado=suscripciones.ESTADO_PENDIENTE,
                    proveedor=suscripciones.PROVEEDOR_MERCADOPAGO,
                    precio_cop=datos["precio"],
                    moneda="COP",
                    payer_email=datos["email_pago"],
                    checkout_token=secrets.token_urlsafe(32),
                )
                db.add(suscripcion)
                db.flush()
                registrar_edicion(
                    db,
                    "conjunto",
                    str(conjunto.id),
                    admin,
                    [
                        "conjunto exento convertido a suscripción pendiente por CSV: "
                        f"{nombre} ({codigo})",
                        f"suscripción pendiente id={suscripcion.id}: {datos['precio']} COP",
                        f"archivo: {referencia}",
                    ],
                    conjunto_id=conjunto.id,
                )
                fila["estado"] = "convertido"
                fila["motivo"] = i18n.t(
                    "error.api.suscripciones_csv_convertido"
                )
                fila["suscripcion_id"] = suscripcion.id
                fila["enlace"] = _url_enlace(base_url, suscripcion)
                convertidos += 1
                continue

            if fila["estado"] == "duplicado":
                if fila["enlace"] is None:
                    fila["enlace"] = _url_enlace_token(
                        base_url, datos.get("checkout_token")
                    )
                duplicados += 1

        if creados:
            total_actual = (
                db.query(func.count(Conjunto.id))
                .filter(Conjunto.organization_id == org.id)
                .scalar()
                or 0
            )
            if total_actual > suscripciones.MAX_CONJUNTOS_ORG:
                raise ErrorLote(
                    "error.api.suscripciones_csv_limite_org",
                    errores=[
                        i18n.t(
                            "error.api.suscripciones_csv_limite_org",
                            max=suscripciones.MAX_CONJUNTOS_ORG,
                        )
                    ],
                    filas=[_fila_publica(fila) for fila in filas],
                    max=suscripciones.MAX_CONJUNTOS_ORG,
                )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        _resetear_filas_revertidas(filas)
        log.warning(
            "suscripciones_csv_integridad org=%s actor=%s tipo=%s",
            org.id,
            admin.username,
            type(exc).__name__,
        )
        raise ErrorLote(
            "error.api.suscripciones_csv_datos_duplicados",
            errores=[i18n.t("error.api.suscripciones_csv_datos_duplicados")],
            filas=[_fila_publica(fila) for fila in filas],
        ) from exc
    except ErrorLote as exc:
        db.rollback()
        _resetear_filas_revertidas(filas)
        exc.filas = [_fila_publica(fila) for fila in filas]
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        log.exception(
            "suscripciones_csv_error_guardar org=%s actor=%s", org.id, admin.username
        )
        raise _http_error(500, "error.api.suscripciones_csv_guardar") from exc
    except Exception:
        db.rollback()
        log.exception(
            "suscripciones_csv_error_inesperado org=%s actor=%s",
            org.id,
            admin.username,
        )
        raise

    resumen = {
        "total": len(filas),
        "creados": creados,
        "convertidos": convertidos,
        "duplicados": duplicados,
        "omitidos": omitidos,
        "exentos": sum(1 for fila in filas if fila.get("_era_exento")),
        "errores": 0,
    }
    publicas = [_fila_publica(fila) for fila in filas]
    enlaces = []
    vistos: set[int] = set()
    for fila in publicas:
        if fila.get("enlace") and fila.get("conjunto_id") not in vistos:
            vistos.add(fila["conjunto_id"])
            enlaces.append(
                {
                    "conjunto_id": fila["conjunto_id"],
                    "conjunto": fila["conjunto"],
                    "codigo": fila["codigo"],
                    "estado": fila["estado"],
                    "enlace": fila["enlace"],
                }
            )
    log.info(
        "suscripciones_csv_importado org_id=%s org=%s actor=%s archivo=%s creados=%s convertidos=%s duplicados=%s omitidos=%s errores=0",
        org.id,
        org.name,
        admin.username,
        archivo["referencia"],
        creados,
        convertidos,
        duplicados,
        omitidos,
    )
    return {
        "ok": True,
        "accion": "importar",
        "organizacion": {"id": org.id, "name": org.name},
        "convertir_exentos": bool(convertir_exentos),
        "archivo": archivo,
        "origen_publico": _origen_publico(base_url),
        "resumen": resumen,
        "errores": [],
        "filas": publicas,
        "enlaces": enlaces,
    }


ENLACES_POR_PAGINA_DEFECTO = 25
ENLACES_POR_PAGINA_MAX = 100
_LOTE_CSV_STREAM = 200


MAX_ENLACES_SIN_PAGINA = 1000


def listar_enlaces_organizacion(
    db: Session,
    organization_id: int,
    *,
    base_url: str | None = None,
    q: str | None = None,
    estado: str | None = None,
    pagina: int | None = None,
    por_pagina: int | None = None,
) -> dict:
    """Lista enlaces de cobro de una organización sin N+1 (paginable/buscable, #466)."""
    org = _organizacion_o_404(db, organization_id)
    ahora = utcnow()
    q_limpio = " ".join((q or "").split())[:120]
    q_norm = normalizar_busqueda_institucional(q_limpio)
    estado_limpio = (estado or "").strip().lower()
    if estado_limpio not in suscripciones.ESTADOS_VISIBLES:
        estado_limpio = ""

    total_org = int(
        db.query(func.count(Conjunto.id))
        .filter(Conjunto.organization_id == org.id)
        .scalar()
        or 0
    )

    consulta_conteo = db.query(func.count(func.distinct(Conjunto.id))).filter(
        Conjunto.organization_id == org.id
    )
    consulta = (
        db.query(Conjunto)
        .options(joinedload(Conjunto.suscripcion).joinedload(Suscripcion.prueba))
        .filter(Conjunto.organization_id == org.id)
    )
    if q_norm:
        tokens = [t for t in q_norm.split(" ") if t][:12]
        cond_q = and_(
            *(
                or_(
                    Conjunto.name_norm.like(
                        f"%{suscripciones._escapar_like_sql(t)}%", escape="\\"
                    ),
                    Conjunto.code_norm.like(
                        f"%{suscripciones._escapar_like_sql(t)}%", escape="\\"
                    ),
                )
                for t in tokens
            )
        )
        consulta = consulta.filter(cond_q)
        consulta_conteo = consulta_conteo.filter(cond_q)
    if estado_limpio:
        consulta = consulta.outerjoin(
            Suscripcion, Suscripcion.conjunto_id == Conjunto.id
        ).outerjoin(
            PruebaSuscripcion, PruebaSuscripcion.suscripcion_id == Suscripcion.id
        )
        consulta_conteo = consulta_conteo.outerjoin(
            Suscripcion, Suscripcion.conjunto_id == Conjunto.id
        ).outerjoin(
            PruebaSuscripcion, PruebaSuscripcion.suscripcion_id == Suscripcion.id
        )
        if estado_limpio == "exenta":
            consulta = consulta.filter(Suscripcion.id.is_(None))
            consulta_conteo = consulta_conteo.filter(Suscripcion.id.is_(None))
        else:
            cond_estado = and_(
                Suscripcion.id.isnot(None),
                suscripciones._estado_efectivo_sql(ahora) == estado_limpio,
            )
            consulta = consulta.filter(cond_estado)
            consulta_conteo = consulta_conteo.filter(cond_estado)

    hay_filtro = bool(q_norm or estado_limpio)
    total_filtrados = (
        int(consulta_conteo.scalar() or 0) if hay_filtro else total_org
    )
    consulta = consulta.order_by(Conjunto.name_norm, Conjunto.id)

    paginando = pagina is not None or por_pagina is not None
    if paginando:
        tamano = max(
            1, min(ENLACES_POR_PAGINA_MAX, int(por_pagina or ENLACES_POR_PAGINA_DEFECTO))
        )
        total_paginas = (
            max(1, math.ceil(total_filtrados / tamano)) if total_filtrados else 1
        )
        pagina_segura = min(max(1, int(pagina or 1)), total_paginas)
        conjuntos = (
            consulta.offset((pagina_segura - 1) * tamano).limit(tamano + 1).all()
        )
        has_more = len(conjuntos) > tamano
        conjuntos = conjuntos[:tamano]
    else:
        pagina_segura = 1
        tamano = MAX_ENLACES_SIN_PAGINA
        total_paginas = (
            max(1, math.ceil(total_filtrados / tamano)) if total_filtrados else 1
        )
        conjuntos = consulta.limit(tamano + 1).all()
        has_more = len(conjuntos) > tamano
        conjuntos = conjuntos[:tamano]

    enlaces = []
    for conjunto in conjuntos:
        suscripcion = getattr(conjunto, "suscripcion", None)
        estado_actual = suscripciones.estado_efectivo(suscripcion, ahora)
        precio_cop = int(suscripcion.precio_cop) if suscripcion is not None else None
        enlaces.append(
            {
                "conjunto_id": conjunto.id,
                "conjunto": conjunto.name,
                "codigo": conjunto.code,
                "estado": estado_actual,
                "precio_cop": precio_cop,
                "precio": suscripciones.formatear_cop(precio_cop)
                if precio_cop is not None
                else "",
                "enlace": _url_enlace(base_url, suscripcion),
            }
        )
    return {
        "ok": True,
        "organizacion": {"id": org.id, "name": org.name},
        "total": total_org,
        "total_filtrados": total_filtrados,
        "pagina": pagina_segura,
        "por_pagina": tamano,
        "total_paginas": total_paginas,
        "has_more": has_more,
        "q": q_limpio,
        "estado": estado_limpio,
        "origen_publico": _origen_publico(base_url),
        "enlaces": enlaces,
    }


def _celda_segura(valor) -> str:
    texto = "" if valor is None else str(valor)
    if texto.lstrip().startswith(("=", "+", "-", "@", "|")) or texto[:1] in (
        "\t",
        "\r",
        "\n",
    ):
        return "'" + texto
    return texto


def iterar_csv_enlaces_organizacion(
    db: Session,
    organization_id: int,
    *,
    base_url: str | None = None,
):
    """Generador streaming CSV con BOM y lotes por cursor (siempre sesión propia, #466).

    Usa `db` únicamente para validar la existencia de la organización antes de
    responder; cada lote del generador abre y cierra su propia `SessionLocal()`
    para evitar fugas de conexión dentro de `StreamingResponse`. Captura
    `ahora` una sola vez al inicio para mantener una instantánea consistente
    del estado efectivo en todo el archivo.
    """
    org = _organizacion_o_404(db, organization_id)
    org_id = int(org.id)
    nombre_org = org.name
    ahora = utcnow()

    def _cargar_lote(sesion: Session, ultimo_id: int) -> list[Conjunto]:
        return (
            sesion.query(Conjunto)
            .options(joinedload(Conjunto.suscripcion).joinedload(Suscripcion.prueba))
            .filter(
                Conjunto.organization_id == org_id,
                Conjunto.id > ultimo_id,
            )
            .order_by(Conjunto.id)
            .limit(_LOTE_CSV_STREAM)
            .all()
        )

    def _generar():
        buf = io.StringIO()
        escritor = csv.writer(buf, lineterminator="\r\n")
        escritor.writerow(COLUMNAS_ENLACES)
        yield ("\ufeff" + buf.getvalue()).encode("utf-8")

        ultimo_id = 0
        while True:
            try:
                with SessionLocal() as sesion_lote:
                    lote = _cargar_lote(sesion_lote, ultimo_id)
                    filas_lote = _formatear_lote_enlaces(
                        lote, nombre_org=nombre_org, base_url=base_url, ahora=ahora
                    )
            except SQLAlchemyError:
                log.exception(
                    "enlaces_csv_stream_error org_id=%s ultimo_id=%s",
                    org_id,
                    ultimo_id,
                )
                return
            if not lote:
                break
            ultimo_id = int(lote[-1].id)
            buf = io.StringIO()
            escritor = csv.writer(buf, lineterminator="\r\n")
            for fila_csv in filas_lote:
                escritor.writerow(fila_csv)
            yield buf.getvalue().encode("utf-8")
            if len(lote) < _LOTE_CSV_STREAM:
                break

    return _generar()


def _formatear_lote_enlaces(
    lote: list[Conjunto], *, nombre_org: str, base_url: str | None, ahora
) -> list[list]:
    filas = []
    for conjunto in lote:
        suscripcion = getattr(conjunto, "suscripcion", None)
        estado_actual = suscripciones.estado_efectivo(suscripcion, ahora)
        precio_cop = (
            int(suscripcion.precio_cop) if suscripcion is not None else None
        )
        filas.append(
            [
                _celda_segura(nombre_org),
                _celda_segura(conjunto.name),
                _celda_segura(conjunto.code),
                _celda_segura(estado_actual),
                precio_cop if precio_cop is not None else "",
                _celda_segura(_url_enlace(base_url, suscripcion) or ""),
            ]
        )
    return filas


def csv_enlaces_organizacion(
    db: Session, organization_id: int, *, base_url: str | None = None
) -> bytes:
    """CSV con BOM y una fila por conjunto de la organización (sin corte)."""
    return b"".join(
        iterar_csv_enlaces_organizacion(db, organization_id, base_url=base_url)
    )
