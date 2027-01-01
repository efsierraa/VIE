"""Reglas de negocio de suscripciones por Conjunto.

El servicio alojado cobra una suscripción mensual por cada Conjunto. El código
sigue siendo MIT y autoalojable; aquí solo se gobierna la instancia oficial.

Estados guardados:
- ``pendiente``: creado en la landing o desde una cuenta existente, sin pago.
- ``activa``: con pago aprobado (puede estar en gracia o vencida por fechas).
- ``cancelada``: Mercado Pago dejó de renovar; conserva acceso hasta el final
  del periodo ya pagado.

El estado efectivo se deriva de ``periodo_fin`` y ``gracia_hasta``. Un Conjunto
sin fila de suscripción es legado o creado por plataforma y queda exento.
"""

from __future__ import annotations

import calendar
import hashlib
import logging
import math
import os
import re
import secrets
import threading
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import quote, urlencode
from uuid import uuid4

from sqlalchemy import and_, case, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app import i18n, mercadopago, pruebas_gratuitas
from app.contactos import ContactoInvalido, normalizar_email
from app.models import (
    ESTADOS_SUSCRIPCION,
    PROVEEDORES_PAGO,
    ROLE_ADMIN,
    ROLE_ORG_ADMIN,
    Conjunto,
    Organization,
    PagoSuscripcion,
    PruebaConjuntoExtra,
    PruebaSuscripcion,
    SolicitudPagoManual,
    SolicitudPrueba,
    Suscripcion,
    SuscripcionConfig,
    User,
    normalizar_busqueda_institucional,
    UsuarioInvalido,
    validar_usuario,
)
from app.paises import PaisInvalido, validar_codigo_pais
from app.tenancy import (
    conjunto_activo_id,
    es_admin_conjunto,
    generar_codigo_organizacion_unico,
    organizacion_por_codigo,
    validar_codigo,
    validar_codigo_organizacion,
)
from app.utils import utcnow

log = logging.getLogger("vie")

ID_CONFIG = 1
PRECIO_DEFECTO = 50000
LIMITE_DEFECTO = 10000
DIAS_GRACIA_DEFECTO = 5
MAX_CONJUNTOS_ORG_DEFECTO = 10
MIN_CONJUNTOS_ORG = 2
MAX_CONJUNTOS_ORG = 1000
EMAIL_SOPORTE_DEFECTO = "soporte@vie-app.co"
EMAIL_VENTAS_DEFECTO = "mariana.vazquez@vie-app.co"
MAX_PRECIO = 100_000_000
MIN_PRECIO = 1000
MAX_LIMITE_USUARIOS = 1_000_000
MAX_DIAS_GRACIA = 90
PRUEBA_DIAS_DEFECTO = 30
PRUEBA_LIMITE_DEFECTO = 25
PRUEBA_DIAS_AVISO_DEFECTO = 5
MIN_PRUEBA_DIAS = 1
MAX_PRUEBA_DIAS = 90
MIN_PRUEBA_DIAS_AVISO = 1
MAX_PRUEBA_DIAS_AVISO = 90
MIN_PASSWORD_BYTES = 8
MAX_PASSWORD_BYTES = 72
MAX_REFERENCIA_MANUAL = 500
MAX_LARGO_NOMBRE = 120

ESTADOS_CON_ACCESO = frozenset(
    {"exenta", "activa", "gracia", "cancelada_al_final", "prueba"}
)
ESTADOS_CON_ACCESO_PAGADO = frozenset({"activa", "cancelada_al_final"})
ESTADOS_CON_COBRO_AUTOMATICO = frozenset({"activa", "gracia"})
ESTADOS_QUE_PERMITEN_PAGO = frozenset(
    {"pendiente", "vencida", "gracia", "cancelada", "prueba", "prueba_vencida"}
)
ESTADOS_VISIBLES = (
    "exenta",
    "pendiente",
    "prueba",
    "prueba_vencida",
    "activa",
    "gracia",
    "vencida",
    "cancelada",
    "cancelada_al_final",
)
ESTADOS_TERMINALES_SONDEO = frozenset(
    {
        "activa",
        "gracia",
        "vencida",
        "cancelada",
        "cancelada_al_final",
        "prueba_vencida",
    }
)
_TOKEN_PUBLICO_RE = re.compile(r"^[A-Za-z0-9_-]{20,80}$")
SYNC_COOLDOWN_SEGUNDOS = 10
_sync_lock = threading.Lock()
_sync_ultimo: OrderedDict[int, float] = OrderedDict()
ERROR_PAGO_SIN_CONFIGURAR = "mercadopago_sin_configurar"
ERROR_PAGO_FALLO = "mercadopago_error"
ERROR_PAGO_RECHAZADO = "pago_rechazado"
ESTADO_PENDIENTE, ESTADO_ACTIVA, ESTADO_CANCELADA = ESTADOS_SUSCRIPCION
PROVEEDOR_MERCADOPAGO, PROVEEDOR_MANUAL = PROVEEDORES_PAGO


class SuscripcionInvalida(ValueError):
    """Error de validación o de negocio con clave i18n estable."""

    def __init__(self, clave: str, **parametros):
        self.clave = clave
        self.parametros = parametros
        super().__init__(clave)


def _entero_entorno(nombre: str, defecto: int, minimo: int, maximo: int) -> int:
    try:
        valor = int(os.environ.get(nombre, str(defecto)))
    except (TypeError, ValueError):
        return defecto
    return valor if minimo <= valor <= maximo else defecto


def _booleano_entorno(nombre: str, defecto: bool = False) -> bool:
    valor = (os.environ.get(nombre) or "").strip().lower()
    if valor in ("1", "true", "yes", "on", "si", "sí"):
        return True
    if valor in ("0", "false", "no", "off"):
        return False
    return defecto


def _prueba_entorno_valores() -> dict:
    dias = _entero_entorno(
        "VIE_PRUEBA_DIAS",
        PRUEBA_DIAS_DEFECTO,
        MIN_PRUEBA_DIAS,
        MAX_PRUEBA_DIAS,
    )
    aviso = _entero_entorno(
        "VIE_PRUEBA_DIAS_AVISO",
        PRUEBA_DIAS_AVISO_DEFECTO,
        MIN_PRUEBA_DIAS_AVISO,
        MAX_PRUEBA_DIAS_AVISO,
    )
    return {
        "prueba_habilitada": _booleano_entorno("VIE_PRUEBA_HABILITADA", False),
        "prueba_dias": dias,
        "prueba_limite_usuarios": _entero_entorno(
            "VIE_PRUEBA_LIMITE_USUARIOS",
            PRUEBA_LIMITE_DEFECTO,
            1,
            MAX_LIMITE_USUARIOS,
        ),
        "prueba_dias_aviso": min(aviso, dias),
    }


def _email_soporte_entorno() -> str:
    try:
        correo = normalizar_email(
            os.environ.get("VIE_SOPORTE_EMAIL") or EMAIL_SOPORTE_DEFECTO
        )
    except ContactoInvalido:
        correo = EMAIL_SOPORTE_DEFECTO
    return correo or EMAIL_SOPORTE_DEFECTO


def _normalizar_email_ventas(valor: str) -> str:
    try:
        correo = normalizar_email(valor)
    except ContactoInvalido:
        log.warning("ventas_email_invalido")
        return EMAIL_VENTAS_DEFECTO
    if not correo:
        log.warning("ventas_email_invalido")
        return EMAIL_VENTAS_DEFECTO
    return correo


def email_ventas() -> str:
    """Correo de ventas para organizaciones que superan el plan público.

    Es constante de servidor (la columna legada `email_ventas` se elimina al
    arrancar). `VIE_VENTAS_EMAIL` se lee del entorno en cada llamada y un valor
    inválido registra una advertencia y cae al buzón por defecto.
    """
    return _normalizar_email_ventas(
        os.environ.get("VIE_VENTAS_EMAIL") or EMAIL_VENTAS_DEFECTO
    )


def tope_ventas_aviso(maximo=None, config=None) -> int:
    """Máximo de conjuntos que muestra el aviso de ventas.

    Precedencia: `maximo` explícito; si es None, `config.max_conjuntos_organizacion`
    (o la clave homónima si `config` es un dict); si tampoco existe o no es
    entero, `MAX_CONJUNTOS_ORG_DEFECTO`. Un objeto no dict sin el atributo cae
    directamente al valor por defecto.
    """
    valor = maximo
    if valor is None and config is not None:
        valor = getattr(config, "max_conjuntos_organizacion", None)
        if valor is None and isinstance(config, dict):
            valor = config.get("max_conjuntos_organizacion")
    if valor is None:
        return MAX_CONJUNTOS_ORG_DEFECTO
    try:
        return int(valor)
    except (TypeError, ValueError):
        return MAX_CONJUNTOS_ORG_DEFECTO


def obtener_config(db: Session, *, crear: bool = True, commit: bool = True) -> SuscripcionConfig:
    """Fila única de configuración; los defaults salen del entorno."""
    reg = db.get(SuscripcionConfig, ID_CONFIG)
    if reg is not None or not crear:
        return reg
    reg = SuscripcionConfig(
        id=ID_CONFIG,
        precio_cop=_entero_entorno("VIE_SUSCRIPCION_PRECIO_COP", PRECIO_DEFECTO, MIN_PRECIO, MAX_PRECIO),
        limite_usuarios=_entero_entorno(
            "VIE_SUSCRIPCION_LIMITE_USUARIOS", LIMITE_DEFECTO, 1, MAX_LIMITE_USUARIOS
        ),
        max_conjuntos_organizacion=_entero_entorno(
            "VIE_SUSCRIPCION_MAX_CONJUNTOS_ORGANIZACION",
            MAX_CONJUNTOS_ORG_DEFECTO,
            MIN_CONJUNTOS_ORG,
            MAX_CONJUNTOS_ORG,
        ),
        dias_gracia=_entero_entorno(
            "VIE_SUSCRIPCION_DIAS_GRACIA", DIAS_GRACIA_DEFECTO, 0, MAX_DIAS_GRACIA
        ),
        email_soporte=_email_soporte_entorno(),
        **_prueba_entorno_valores(),
    )
    db.add(reg)
    if not commit:
        db.flush()
        return reg
    try:
        db.commit()
        db.refresh(reg)
        return reg
    except IntegrityError:
        db.rollback()
        reg = db.get(SuscripcionConfig, ID_CONFIG)
        if reg is None:
            raise
        return reg


def config_lectura(db: Session) -> SuscripcionConfig:
    """Configuración efectiva sin escribir en peticiones GET."""
    reg = obtener_config(db, crear=False)
    if reg is not None:
        return reg
    return SuscripcionConfig(
        id=ID_CONFIG,
        precio_cop=_entero_entorno(
            "VIE_SUSCRIPCION_PRECIO_COP", PRECIO_DEFECTO, MIN_PRECIO, MAX_PRECIO
        ),
        limite_usuarios=_entero_entorno(
            "VIE_SUSCRIPCION_LIMITE_USUARIOS", LIMITE_DEFECTO, 1, MAX_LIMITE_USUARIOS
        ),
        max_conjuntos_organizacion=_entero_entorno(
            "VIE_SUSCRIPCION_MAX_CONJUNTOS_ORGANIZACION",
            MAX_CONJUNTOS_ORG_DEFECTO,
            MIN_CONJUNTOS_ORG,
            MAX_CONJUNTOS_ORG,
        ),
        dias_gracia=_entero_entorno(
            "VIE_SUSCRIPCION_DIAS_GRACIA", DIAS_GRACIA_DEFECTO, 0, MAX_DIAS_GRACIA
        ),
        email_soporte=_email_soporte_entorno(),
        **_prueba_entorno_valores(),
    )


def _entero_rango(valor, *, minimo: int, maximo: int, clave: str) -> int:
    try:
        numero = int(valor)
    except (TypeError, ValueError) as exc:
        raise SuscripcionInvalida(clave) from exc
    if not minimo <= numero <= maximo:
        raise SuscripcionInvalida(clave)
    return numero


def actualizar_config(
    db: Session,
    *,
    precio_cop,
    limite_usuarios,
    max_conjuntos_organizacion,
    dias_gracia,
    email_soporte,
    actor: str,
    pagos_habilitados: bool | None = None,
    prueba_habilitada: bool | None = None,
    prueba_dias=None,
    prueba_limite_usuarios=None,
    prueba_dias_aviso=None,
) -> SuscripcionConfig:
    precio = _entero_rango(
        precio_cop, minimo=MIN_PRECIO, maximo=MAX_PRECIO, clave="suscripcion.error.precio_invalido"
    )
    limite = _entero_rango(
        limite_usuarios,
        minimo=1,
        maximo=MAX_LIMITE_USUARIOS,
        clave="suscripcion.error.limite_invalido",
    )
    max_conjuntos = _entero_rango(
        max_conjuntos_organizacion,
        minimo=MIN_CONJUNTOS_ORG,
        maximo=MAX_CONJUNTOS_ORG,
        clave="suscripcion.error.max_conjuntos_invalido",
    )
    gracia = _entero_rango(
        dias_gracia, minimo=0, maximo=MAX_DIAS_GRACIA, clave="suscripcion.error.gracia_invalida"
    )
    try:
        correo_soporte = normalizar_email(email_soporte)
    except ContactoInvalido as exc:
        raise SuscripcionInvalida("suscripcion.error.email_soporte_invalido") from exc
    if not correo_soporte:
        raise SuscripcionInvalida("suscripcion.error.email_soporte_invalido")
    if pagos_habilitados is not None and not isinstance(pagos_habilitados, bool):
        raise SuscripcionInvalida("suscripcion.error.pagos_habilitados_invalido")
    if prueba_habilitada is not None and not isinstance(prueba_habilitada, bool):
        raise SuscripcionInvalida("suscripcion.error.prueba_habilitada_invalido")
    reg = obtener_config(db, crear=True)
    dias_prueba = (
        _entero_rango(
            prueba_dias,
            minimo=MIN_PRUEBA_DIAS,
            maximo=MAX_PRUEBA_DIAS,
            clave="suscripcion.error.prueba_dias_invalido",
        )
        if prueba_dias is not None
        else int(reg.prueba_dias)
    )
    limite_prueba = (
        _entero_rango(
            prueba_limite_usuarios,
            minimo=1,
            maximo=MAX_LIMITE_USUARIOS,
            clave="suscripcion.error.prueba_limite_invalido",
        )
        if prueba_limite_usuarios is not None
        else int(reg.prueba_limite_usuarios)
    )
    aviso_prueba = (
        _entero_rango(
            prueba_dias_aviso,
            minimo=MIN_PRUEBA_DIAS_AVISO,
            maximo=MAX_PRUEBA_DIAS_AVISO,
            clave="suscripcion.error.prueba_dias_aviso_invalido",
        )
        if prueba_dias_aviso is not None
        else int(reg.prueba_dias_aviso)
    )
    if aviso_prueba > dias_prueba:
        raise SuscripcionInvalida("suscripcion.error.prueba_dias_aviso_invalido")
    reg.precio_cop = precio
    reg.limite_usuarios = limite
    reg.max_conjuntos_organizacion = max_conjuntos
    reg.dias_gracia = gracia
    reg.email_soporte = correo_soporte
    if pagos_habilitados is not None:
        reg.pagos_habilitados = pagos_habilitados
    if prueba_habilitada is not None:
        reg.prueba_habilitada = prueba_habilitada
    reg.prueba_dias = dias_prueba
    reg.prueba_limite_usuarios = limite_prueba
    reg.prueba_dias_aviso = aviso_prueba
    reg.actualizado_por = actor
    db.commit()
    db.refresh(reg)
    return reg


def formatear_cop(monto: int | None, idioma: str | None = None) -> str:
    numero = i18n.formatear_entero(monto, idioma)
    return f"{numero} COP" if numero else ""


def _prueba_de(suscripcion: Suscripcion | None) -> PruebaSuscripcion | None:
    return getattr(suscripcion, "prueba", None) if suscripcion is not None else None


def _prueba_sin_cerrar(prueba: PruebaSuscripcion | None) -> bool:
    return (
        prueba is not None
        and prueba.convertida_en is None
        and prueba.purgada_en is None
    )


def _prueba_en_curso(
    suscripcion: Suscripcion | None, ahora: datetime | None = None
) -> bool:
    return estado_efectivo(suscripcion, ahora) == "prueba"


def _dias_restantes(fin_en: datetime, ahora: datetime) -> int:
    """Días calendario restantes con techo, mínimo 0.

    Un día completo cuenta 1; cualquier fracción del día en curso suma un día
    (``fin_en - ahora`` = 1 h → 1; 25 h → 2; 0 → 0).
    """
    restante = fin_en - ahora
    if restante <= timedelta(0):
        return 0
    return restante.days + (1 if restante.seconds or restante.microseconds else 0)


FILTROS_SUSCRIPCION_PLATAFORMA = (
    "activas",
    "gracia",
    "prueba",
    "prueba_por_vencer",
    "vencida",
    "cancelada",
    "pendiente",
    "prueba_vencida",
)


def normalizar_filtro_suscripcion(valor: str | None) -> str | None:
    clave = (valor or "").strip().lower()
    return clave if clave in FILTROS_SUSCRIPCION_PLATAFORMA else None


def _momento_utc(ahora: datetime | None = None) -> datetime:
    momento = ahora or utcnow()
    if momento.tzinfo is not None:
        momento = momento.astimezone(timezone.utc).replace(tzinfo=None)
    return momento


def _estado_efectivo_hechos(
    *,
    estado: str,
    periodo_fin: datetime | None,
    cancelar_al_final: bool,
    gracia_hasta: datetime | None,
    inicio_en: datetime | None,
    fin_en: datetime | None,
    convertida_en: datetime | None,
    purgada_en: datetime | None,
    ahora: datetime,
) -> str:
    """Clasificador único de estados efectivos a partir de hechos escalares.

    Lo comparten ``estado_efectivo``, ``resumen_usuarios`` y el filtro de la
    tabla de plataforma para que un conteo y su subconjunto no se separen.
    """
    if estado == ESTADO_PENDIENTE:
        prueba_abierta = (
            inicio_en is not None
            and fin_en is not None
            and convertida_en is None
            and purgada_en is None
        )
        if prueba_abierta:
            if inicio_en <= ahora < fin_en:
                return "prueba"
            if ahora >= fin_en:
                return "prueba_vencida"
        return "pendiente"
    if periodo_fin is not None and ahora < periodo_fin:
        if estado == ESTADO_CANCELADA or cancelar_al_final:
            return "cancelada_al_final"
        return "activa"
    if (
        estado == ESTADO_ACTIVA
        and gracia_hasta is not None
        and ahora < gracia_hasta
    ):
        return "gracia"
    if estado == ESTADO_CANCELADA:
        return "cancelada"
    return "vencida"


def coincide_filtro_plataforma(
    filtro: str,
    estado: str,
    fin_en: datetime | None,
    *,
    ahora: datetime,
    dias_aviso: int,
) -> bool:
    """Compara un estado efectivo con un filtro de la tabla de plataforma."""
    if filtro == "activas":
        return estado in ("activa", "cancelada_al_final")
    if filtro == "prueba_por_vencer":
        return (
            estado == "prueba"
            and fin_en is not None
            and fin_en <= ahora + timedelta(days=dias_aviso)
        )
    return estado == filtro


def estado_efectivo(suscripcion: Suscripcion | None, ahora: datetime | None = None) -> str:
    """Estado visible derivado; ``exenta`` si el Conjunto no tiene suscripción."""
    if suscripcion is None:
        return "exenta"
    prueba = _prueba_de(suscripcion)
    return _estado_efectivo_hechos(
        estado=suscripcion.estado,
        periodo_fin=suscripcion.periodo_fin,
        cancelar_al_final=bool(suscripcion.cancelar_al_final),
        gracia_hasta=suscripcion.gracia_hasta,
        inicio_en=prueba.inicio_en if prueba is not None else None,
        fin_en=prueba.fin_en if prueba is not None else None,
        convertida_en=prueba.convertida_en if prueba is not None else None,
        purgada_en=prueba.purgada_en if prueba is not None else None,
        ahora=_momento_utc(ahora),
    )


def _estado_efectivo_sql(momento: datetime):
    """Expresión SQL equivalente a `_estado_efectivo_hechos` (#466)."""
    prueba_abierta = and_(
        PruebaSuscripcion.inicio_en.isnot(None),
        PruebaSuscripcion.fin_en.isnot(None),
        PruebaSuscripcion.convertida_en.is_(None),
        PruebaSuscripcion.purgada_en.is_(None),
    )
    return case(
        (
            and_(
                Suscripcion.estado == ESTADO_PENDIENTE,
                prueba_abierta,
                PruebaSuscripcion.inicio_en <= momento,
                PruebaSuscripcion.fin_en > momento,
            ),
            "prueba",
        ),
        (
            and_(
                Suscripcion.estado == ESTADO_PENDIENTE,
                prueba_abierta,
                PruebaSuscripcion.fin_en <= momento,
            ),
            "prueba_vencida",
        ),
        (Suscripcion.estado == ESTADO_PENDIENTE, "pendiente"),
        (
            and_(
                Suscripcion.periodo_fin.isnot(None),
                Suscripcion.periodo_fin > momento,
                or_(
                    Suscripcion.estado == ESTADO_CANCELADA,
                    Suscripcion.cancelar_al_final.is_(True),
                ),
            ),
            "cancelada_al_final",
        ),
        (
            and_(
                Suscripcion.periodo_fin.isnot(None),
                Suscripcion.periodo_fin > momento,
            ),
            "activa",
        ),
        (
            and_(
                Suscripcion.estado == ESTADO_ACTIVA,
                Suscripcion.gracia_hasta.isnot(None),
                Suscripcion.gracia_hasta > momento,
            ),
            "gracia",
        ),
        (Suscripcion.estado == ESTADO_CANCELADA, "cancelada"),
        else_="vencida",
    )


def _condicion_filtro_estado_sql(
    clave: str, momento: datetime, dias_aviso: int
):
    """Predicado SQL equivalente a `coincide_filtro_plataforma` (#466)."""
    estado_expr = _estado_efectivo_sql(momento)
    if clave == "activas":
        return estado_expr.in_(("activa", "cancelada_al_final"))
    if clave == "prueba_por_vencer":
        limite_aviso = momento + timedelta(days=int(dias_aviso))
        return and_(
            estado_expr == "prueba",
            PruebaSuscripcion.fin_en.isnot(None),
            PruebaSuscripcion.fin_en <= limite_aviso,
        )
    if clave == "exenta":
        return Suscripcion.id.is_(None)
    return estado_expr == clave


def _escapar_like_sql(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _condicion_busqueda_catalogo_sql(q: str | None):
    """Condición SQL por tokens normalizados sobre Conjunto y Organization.

    Requiere que la consulta llamadora incluya `Conjunto` y `Organization` en el
    FROM/JOIN (p. ej. `join(Conjunto).join(Organization)`).
    """
    q_norm = normalizar_busqueda_institucional(q)
    if not q_norm:
        return None
    tokens = [t for t in q_norm.split(" ") if t][:12]
    if not tokens:
        return None
    return and_(
        *(
            or_(
                Conjunto.name_norm.like(f"%{_escapar_like_sql(t)}%", escape="\\"),
                Conjunto.code_norm.like(f"%{_escapar_like_sql(t)}%", escape="\\"),
                Organization.name_norm.like(f"%{_escapar_like_sql(t)}%", escape="\\"),
            )
            for t in tokens
        )
    )


def listar_suscripciones_plataforma_paginadas(
    db: Session,
    *,
    filtro: str | None = None,
    q: str | None = None,
    pagina: int = 1,
    por_pagina: int = 25,
    ahora: datetime | None = None,
    dias_aviso: int | None = None,
) -> tuple[list[Suscripcion], int, int]:
    """Consulta paginada en SQL puro de suscripciones para /plataforma (#466)."""
    momento = _momento_utc(ahora)
    pagina_segura = max(1, int(pagina or 1))
    tamano = max(1, min(100, int(por_pagina or 25)))
    clave = normalizar_filtro_suscripcion(filtro)
    if dias_aviso is None:
        dias_aviso = int(config_lectura(db).prueba_dias_aviso)
    else:
        dias_aviso = int(dias_aviso)

    consulta = (
        db.query(Suscripcion.id)
        .outerjoin(
            PruebaSuscripcion,
            PruebaSuscripcion.suscripcion_id == Suscripcion.id,
        )
    )
    cond_q = _condicion_busqueda_catalogo_sql(q)
    if cond_q is not None:
        consulta = (
            consulta.join(Conjunto, Conjunto.id == Suscripcion.conjunto_id)
            .join(Organization, Organization.id == Conjunto.organization_id)
            .filter(cond_q)
        )
    if clave is not None:
        consulta = consulta.filter(
            _condicion_filtro_estado_sql(clave, momento, dias_aviso)
        )
    total = int(consulta.with_entities(func.count(Suscripcion.id)).scalar() or 0)
    total_paginas = max(1, math.ceil(total / tamano)) if total else 1
    ids_pagina = [
        int(fila[0])
        for fila in consulta.order_by(Suscripcion.id.desc())
        .offset((pagina_segura - 1) * tamano)
        .limit(tamano)
        .all()
    ]
    if not ids_pagina:
        return [], total, total_paginas
    filas = (
        db.query(Suscripcion)
        .options(
            joinedload(Suscripcion.conjunto).joinedload(Conjunto.organization),
            joinedload(Suscripcion.admin),
            joinedload(Suscripcion.prueba),
        )
        .filter(Suscripcion.id.in_(ids_pagina))
        .all()
    )
    por_id = {fila.id: fila for fila in filas}
    ordenadas = [por_id[fid] for fid in ids_pagina if fid in por_id]
    return ordenadas, total, total_paginas


def filtrar_suscripciones_plataforma(
    db: Session,
    filtro: str | None,
    *,
    ahora: datetime | None = None,
    limite: int = 100,
    dias_aviso: int | None = None,
) -> tuple[list[int], int, bool]:
    """IDs coincidentes (hasta ``limite``), total y si hay más, en SQL puro (#466)."""
    clave = normalizar_filtro_suscripcion(filtro)
    if clave is None:
        return [], 0, False
    limite = max(0, int(limite))
    momento = _momento_utc(ahora)
    if dias_aviso is None:
        dias_aviso = int(config_lectura(db).prueba_dias_aviso)
    else:
        dias_aviso = int(dias_aviso)
    consulta = (
        db.query(Suscripcion.id)
        .outerjoin(
            PruebaSuscripcion,
            PruebaSuscripcion.suscripcion_id == Suscripcion.id,
        )
        .filter(_condicion_filtro_estado_sql(clave, momento, dias_aviso))
    )
    total = int(consulta.with_entities(func.count(Suscripcion.id)).scalar() or 0)
    ids = (
        [
            int(fila[0])
            for fila in consulta.order_by(Suscripcion.id.desc()).limit(limite).all()
        ]
        if limite > 0
        else []
    )
    return ids, total, total > limite


def acceso_permitido(conjunto, ahora: datetime | None = None) -> bool:
    suscripcion = getattr(conjunto, "suscripcion", None) if conjunto is not None else None
    return estado_efectivo(suscripcion, ahora) in ESTADOS_CON_ACCESO


def en_prueba(suscripcion, ahora: datetime | None = None) -> bool:
    """True durante la prueba y en la ventana vencida antes de la purga."""
    return estado_efectivo(suscripcion, ahora) in ("prueba", "prueba_vencida")


def resumen_usuarios(db: Session, *, ahora: datetime | None = None) -> dict:
    """Foto agregada de suscripciones, pruebas y usuarios en SQL puro (UTC, #466)."""
    momento = _momento_utc(ahora)
    cfg = config_lectura(db)
    dias_aviso = int(cfg.prueba_dias_aviso)
    estado_expr = _estado_efectivo_sql(momento)
    limite_aviso = momento + timedelta(days=dias_aviso)

    fila = (
        db.query(
            func.coalesce(
                func.sum(case((estado_expr.in_(("activa", "cancelada_al_final")), 1), else_=0)),
                0,
            ),
            func.coalesce(func.sum(case((estado_expr == "gracia", 1), else_=0)), 0),
            func.coalesce(func.sum(case((estado_expr == "vencida", 1), else_=0)), 0),
            func.coalesce(func.sum(case((estado_expr == "cancelada", 1), else_=0)), 0),
            func.coalesce(func.sum(case((estado_expr == "pendiente", 1), else_=0)), 0),
            func.coalesce(func.sum(case((estado_expr == "prueba", 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                estado_expr == "prueba",
                                PruebaSuscripcion.fin_en.isnot(None),
                                PruebaSuscripcion.fin_en <= limite_aviso,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(case((estado_expr == "prueba_vencida", 1), else_=0)), 0
            ),
        )
        .select_from(Suscripcion)
        .outerjoin(
            PruebaSuscripcion,
            PruebaSuscripcion.suscripcion_id == Suscripcion.id,
        )
        .one()
    )
    activas, en_gracia, vencidas, canceladas, pendientes, pruebas, por_vencer, pruebas_vencidas = (
        int(v or 0) for v in fila
    )
    exentas = int(
        db.query(func.count(Conjunto.id))
        .outerjoin(Suscripcion, Suscripcion.conjunto_id == Conjunto.id)
        .filter(Suscripcion.id.is_(None))
        .scalar()
        or 0
    )
    registrados, habilitados = (
        db.query(
            func.count(User.id),
            func.coalesce(func.sum(case((User.active.is_(True), 1), else_=0)), 0),
        )
        .filter(or_(User.conjunto_id.isnot(None), User.role == ROLE_ORG_ADMIN))
        .one()
    )
    registrados = int(registrados or 0)
    habilitados = int(habilitados or 0)
    inactivos = max(0, registrados - habilitados)
    return {
        "corte_utc": momento.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "suscripciones_activas": activas,
        "suscripciones_vencidas": vencidas,
        "suscripciones_canceladas": canceladas,
        "suscripciones_pendientes": pendientes,
        "en_gracia": en_gracia,
        "pruebas_activas": pruebas,
        "pruebas_por_vencer": por_vencer,
        "pruebas_vencidas": pruebas_vencidas,
        "exentas": exentas,
        "usuarios_registrados": registrados,
        "usuarios_habilitados": habilitados,
        "usuarios_inactivos": inactivos,
    }


def _pagos_recientes(db: Session, suscripcion: Suscripcion | None) -> list[dict]:
    if suscripcion is None:
        return []
    pagos = (
        db.query(PagoSuscripcion)
        .filter(PagoSuscripcion.suscripcion_id == suscripcion.id)
        .order_by(PagoSuscripcion.id.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": pago.id,
            "proveedor": pago.proveedor,
            "monto_cop": pago.monto_cop,
            "pagado_en": pago.pagado_en,
            "periodo_fin": pago.periodo_fin,
            "referencia": pago.referencia,
            "detalle": pago.detalle,
            "registrado_por": pago.registrado_por,
        }
        for pago in pagos
    ]


def solicitud_manual_pendiente(db: Session, suscripcion_id: int) -> SolicitudPagoManual | None:
    return (
        db.query(SolicitudPagoManual)
        .filter(
            SolicitudPagoManual.suscripcion_id == suscripcion_id,
            SolicitudPagoManual.estado == "pendiente",
        )
        .order_by(SolicitudPagoManual.id.desc())
        .first()
    )


def preapproval_vigente(suscripcion: Suscripcion | None) -> bool:
    """True si hay un cobro automático autorizado y sin cancelar.

    Una prueba con checkout pendiente no es un cobro automático vigente.
    """
    if suscripcion is None or _prueba_sin_cerrar(_prueba_de(suscripcion)):
        return False
    return bool(
        suscripcion.preapproval_id
        and suscripcion.estado == ESTADO_ACTIVA
        and not suscripcion.cancelar_al_final
    )


def resumen_suscripcion(
    db: Session,
    conjunto: Conjunto,
    *,
    ahora: datetime | None = None,
    config: SuscripcionConfig | None = None,
) -> dict:
    """Datos de plantilla para gestionar o mostrar la suscripción de un Conjunto."""
    cfg = config or config_lectura(db)
    suscripcion = getattr(conjunto, "suscripcion", None)
    momento = ahora or utcnow()
    estado = estado_efectivo(suscripcion, momento)
    usuarios = db.query(func.count(User.id)).filter(User.conjunto_id == conjunto.id).scalar() or 0
    pendiente = (
        solicitud_manual_pendiente(db, suscripcion.id) if suscripcion is not None else None
    )
    cobro_vigente = preapproval_vigente(suscripcion)
    pago_automatico = cobro_vigente and estado in ESTADOS_CON_COBRO_AUTOMATICO
    prueba = _prueba_de(suscripcion)
    prueba_sin_cerrar = _prueba_sin_cerrar(prueba)
    prueba_activa = estado == "prueba"
    prueba_vencida = estado == "prueba_vencida"
    prueba_fin = prueba.fin_en if prueba_sin_cerrar else None
    prueba_dias = (
        _dias_restantes(prueba.fin_en, prueba.inicio_en)
        if prueba_sin_cerrar
        else None
    )
    dias_restantes = (
        _dias_restantes(prueba.fin_en, momento) if prueba_sin_cerrar else None
    )
    prueba_por_vencer = bool(
        prueba_activa
        and dias_restantes is not None
        and dias_restantes <= int(cfg.prueba_dias_aviso)
    )
    limite_efectivo = (
        int(prueba.limite_usuarios)
        if prueba_sin_cerrar
        else int(cfg.limite_usuarios)
    )
    return {
        "suscripcion": suscripcion,
        "estado": estado,
        "acceso": estado in ESTADOS_CON_ACCESO,
        "exenta": suscripcion is None,
        "pendiente_pago": estado == ESTADO_PENDIENTE,
        "prueba_activa": prueba_activa,
        "prueba_fin": prueba_fin,
        "prueba_dias": prueba_dias,
        "dias_restantes": dias_restantes,
        "prueba_por_vencer": prueba_por_vencer,
        "prueba_vencida": prueba_vencida,
        "prueba_limite_usuarios": (
            int(prueba.limite_usuarios) if prueba_sin_cerrar else None
        ),
        "limite_efectivo": limite_efectivo,
        "precio_cop": suscripcion.precio_cop if suscripcion is not None else cfg.precio_cop,
        "moneda": suscripcion.moneda if suscripcion is not None else "COP",
        "periodo_inicio": suscripcion.periodo_inicio if suscripcion is not None else None,
        "periodo_fin": suscripcion.periodo_fin if suscripcion is not None else None,
        "gracia_hasta": suscripcion.gracia_hasta if suscripcion is not None else None,
        "cancelar_al_final": bool(suscripcion and suscripcion.cancelar_al_final),
        "cancelada_en": suscripcion.cancelada_en if suscripcion is not None else None,
        "preapproval_id": suscripcion.preapproval_id if suscripcion is not None else None,
        "pago_automatico": pago_automatico,
        "pagos_habilitados": bool(cfg.pagos_habilitados),
        "puede_pagar": bool(
            suscripcion is not None
            and cfg.pagos_habilitados
            and not pago_automatico
            and estado != "cancelada_al_final"
        ),
        "puede_cancelar": bool(cobro_vigente),
        "pagos": _pagos_recientes(db, suscripcion),
        "solicitud_manual": pendiente,
        "usuarios": int(usuarios),
        "limite_usuarios": cfg.limite_usuarios,
        "email_soporte": cfg.email_soporte,
        "dias_gracia": cfg.dias_gracia,
        "actualizado": suscripcion is not None and bool(suscripcion.periodo_fin),
    }


CONJUNTOS_ORG_POR_PAGINA = 25


def resumen_organizacion(
    db: Session,
    conjunto: Conjunto | None,
    *,
    config: SuscripcionConfig | None = None,
    q: str | None = None,
    estado: str | None = None,
    pagina: int = 1,
    por_pagina: int | None = None,
    ahora: datetime | None = None,
) -> dict:
    """Datos del plan Organización: conjuntos de la organización (paginable en SQL).

    Aislamiento estricto: `organization_id` se deriva únicamente de
    `conjunto.organization_id`. Cuando `por_pagina` es None y no hay filtros
    activos, devuelve todos (retrocompatible); en `/suscripcion` se usa
    `por_pagina=CONJUNTOS_ORG_POR_PAGINA` (25) para escalar a 500+ conjuntos.
    """
    cfg = config or config_lectura(db)
    maximo = int(cfg.max_conjuntos_organizacion)
    correo_ventas = email_ventas()
    if conjunto is None or not conjunto.organization_id:
        return {
            "organizacion": None,
            "conjuntos": 0,
            "total_filtrados": 0,
            "pagina": 1,
            "total_paginas": 1,
            "hay_anterior": False,
            "hay_siguiente": False,
            "q": "",
            "estado": "",
            "hay_filtro": False,
            "max_conjuntos": maximo,
            "puede_agregar": False,
            "disponibles": 0,
            "email_ventas": correo_ventas,
            "lista": [],
        }

    momento = _momento_utc(ahora)
    q_limpio = " ".join((q or "").split())[:120]
    q_norm = normalizar_busqueda_institucional(q_limpio)
    estado_limpio = (estado or "").strip().lower()
    if estado_limpio not in ESTADOS_VISIBLES:
        estado_limpio = ""
    pagina_segura = max(1, int(pagina or 1))
    total = int(
        db.query(func.count(Conjunto.id))
        .filter(Conjunto.organization_id == conjunto.organization_id)
        .scalar()
        or 0
    )

    consulta_conteo = db.query(func.count(func.distinct(Conjunto.id))).filter(
        Conjunto.organization_id == conjunto.organization_id
    )
    consulta = (
        db.query(Conjunto)
        .options(joinedload(Conjunto.suscripcion).joinedload(Suscripcion.prueba))
        .filter(Conjunto.organization_id == conjunto.organization_id)
    )
    if q_norm:
        tokens = [t for t in q_norm.split(" ") if t][:12]
        cond_q = and_(
            *(
                or_(
                    Conjunto.name_norm.like(
                        f"%{_escapar_like_sql(t)}%", escape="\\"
                    ),
                    Conjunto.code_norm.like(
                        f"%{_escapar_like_sql(t)}%", escape="\\"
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
                _estado_efectivo_sql(momento) == estado_limpio,
            )
            consulta = consulta.filter(cond_estado)
            consulta_conteo = consulta_conteo.filter(cond_estado)

    hay_filtro = bool(q_norm or estado_limpio)
    total_filtrados = (
        int(consulta_conteo.scalar() or 0) if hay_filtro else total
    )
    consulta = consulta.order_by(Conjunto.name_norm, Conjunto.id)
    if por_pagina is not None:
        tamano = max(1, min(100, int(por_pagina)))
        total_paginas = max(1, math.ceil(total_filtrados / tamano)) if total_filtrados else 1
        filas = (
            consulta.offset((pagina_segura - 1) * tamano).limit(tamano + 1).all()
        )
        hay_anterior = pagina_segura > 1
        hay_siguiente = len(filas) > tamano
        filas = filas[:tamano]
    else:
        total_paginas = 1
        hay_anterior = False
        hay_siguiente = False
        filas = consulta.all()

    lista = []
    for fila in filas:
        suscripcion = getattr(fila, "suscripcion", None)
        lista.append(
            {
                "id": fila.id,
                "nombre": fila.name,
                "codigo": fila.code,
                "actual": fila.id == conjunto.id,
                "activo": bool(fila.active),
                "estado": estado_efectivo(suscripcion, momento),
                "token": suscripcion.checkout_token if suscripcion is not None else "",
            }
        )
    return {
        "organizacion": conjunto.organization,
        "conjuntos": total,
        "total_filtrados": total_filtrados,
        "pagina": pagina_segura,
        "total_paginas": total_paginas,
        "hay_anterior": hay_anterior,
        "hay_siguiente": hay_siguiente,
        "q": q_limpio,
        "estado": estado_limpio,
        "hay_filtro": hay_filtro,
        "max_conjuntos": maximo,
        "puede_agregar": total < maximo,
        "disponibles": max(0, maximo - total),
        "email_ventas": correo_ventas,
        "lista": lista,
    }


def _validar_nombre_codigo_conjunto(
    db: Session,
    *,
    organization_id: int | None,
    conjunto: str,
    codigo: str,
    codigos_vistos: set[str],
    nombres_vistos: set[str],
    pais_normalizado: str,
) -> tuple[str, str]:
    nombre = _texto_obligatorio(
        conjunto,
        minimo=2,
        maximo=MAX_LARGO_NOMBRE,
        clave="suscripcion.error.conjunto_invalido",
    )
    try:
        codigo_normalizado = validar_codigo(codigo)
    except ValueError as exc:
        raise SuscripcionInvalida("suscripcion.error.codigo_invalido") from exc
    if codigo_normalizado in codigos_vistos:
        raise SuscripcionInvalida("suscripcion.error.codigo_duplicado")
    if nombre.lower() in nombres_vistos:
        raise SuscripcionInvalida("suscripcion.error.conjunto_duplicado")
    if db.query(Conjunto).filter(func.lower(Conjunto.code) == codigo_normalizado).first():
        raise SuscripcionInvalida("suscripcion.error.codigo_duplicado")
    if organizacion_por_codigo(db, codigo_normalizado) is not None:
        raise SuscripcionInvalida("suscripcion.error.codigo_duplicado")
    if organization_id is not None and (
        db.query(Conjunto)
        .filter(
            Conjunto.organization_id == organization_id,
            func.lower(Conjunto.name) == nombre.lower(),
        )
        .first()
    ):
        raise SuscripcionInvalida("suscripcion.error.conjunto_duplicado")
    codigos_vistos.add(codigo_normalizado)
    nombres_vistos.add(nombre.lower())
    return nombre, codigo_normalizado


def crear_suscripciones_organizacion(
    db: Session,
    *,
    admin: User,
    conjuntos: list[tuple[str, str]],
    pais: str,
) -> list[Suscripcion]:
    """Crea uno o varios Conjuntos adicionales bajo la organización del admin.

    Cada Conjunto nace pendiente con una cuenta de administración propia que
    reutiliza usuario, correo, nombres y clave del admin que compra. El tope de
    la organización se valida con bloqueo de su fila para impedir que compras
    simultáneas lo superen.
    """
    cid = conjunto_activo_id(admin)
    if not es_admin_conjunto(admin) or cid is None:
        raise SuscripcionInvalida("suscripcion.error.solo_admin_organizacion")
    if not conjuntos:
        raise SuscripcionInvalida("suscripcion.error.conjuntos_incompletos")
    actual = db.get(Conjunto, cid)
    if actual is None:
        raise SuscripcionInvalida("suscripcion.error.conjunto_no_encontrado")
    cfg = obtener_config(db, crear=True, commit=False)
    organizacion = (
        db.query(Organization.id)
        .filter(Organization.id == actual.organization_id)
        .with_for_update()
        .first()
    )
    if organizacion is None:
        raise SuscripcionInvalida("suscripcion.error.organizacion_no_encontrada")
    maximo = int(cfg.max_conjuntos_organizacion)
    total = int(
        db.query(func.count(Conjunto.id))
        .filter(Conjunto.organization_id == actual.organization_id)
        .scalar()
        or 0
    )
    if total + len(conjuntos) > maximo:
        raise SuscripcionInvalida(
            "suscripcion.error.max_conjuntos_organizacion", limite=maximo
        )
    try:
        pais_normalizado = validar_codigo_pais(pais)
    except PaisInvalido as exc:
        raise SuscripcionInvalida("suscripcion.error.pais_invalido") from exc
    try:
        correo = normalizar_email(admin.email)
    except ContactoInvalido as exc:
        raise SuscripcionInvalida("suscripcion.error.email_invalido") from exc
    if not correo:
        raise SuscripcionInvalida("suscripcion.error.email_invalido")
    codigos_vistos: set[str] = set()
    nombres_vistos: set[str] = set()
    validados = [
        _validar_nombre_codigo_conjunto(
            db,
            organization_id=actual.organization_id,
            conjunto=nombre,
            codigo=codigo,
            codigos_vistos=codigos_vistos,
            nombres_vistos=nombres_vistos,
            pais_normalizado=pais_normalizado,
        )
        for nombre, codigo in conjuntos
    ]
    creadas: list[Suscripcion] = []
    es_org_admin = admin.role == ROLE_ORG_ADMIN
    for nombre, codigo_normalizado in validados:
        nuevo_conjunto = Conjunto(
            organization_id=actual.organization_id,
            name=nombre,
            code=codigo_normalizado,
            pais=pais_normalizado,
            active=False,
        )
        db.add(nuevo_conjunto)
        db.flush()
        nuevo_admin_id: int | None = None
        if not es_org_admin:
            nuevo_admin = User(
                username=admin.username,
                password_hash=admin.password_hash,
                nombres=admin.nombres,
                apellidos=admin.apellidos,
                role=ROLE_ADMIN,
                conjunto_id=nuevo_conjunto.id,
                email=admin.email,
                active=False,
            )
            db.add(nuevo_admin)
            db.flush()
            nuevo_admin_id = nuevo_admin.id
        suscripcion = Suscripcion(
            conjunto_id=nuevo_conjunto.id,
            admin_id=nuevo_admin_id,
            estado=ESTADO_PENDIENTE,
            proveedor=PROVEEDOR_MERCADOPAGO,
            precio_cop=cfg.precio_cop,
            moneda="COP",
            payer_email=correo,
            checkout_token=secrets.token_urlsafe(32),
        )
        db.add(suscripcion)
        creadas.append(suscripcion)
    try:
        db.commit()
        for suscripcion in creadas:
            db.refresh(suscripcion)
    except IntegrityError as exc:
        db.rollback()
        raise SuscripcionInvalida("suscripcion.error.datos_duplicados") from exc
    log.info(
        "suscripciones_organizacion_creadas cantidad=%s org=%s admin=%s codigos=%s",
        len(creadas),
        actual.organization_id,
        admin.username,
        ",".join(codigo for _, codigo in validados),
    )
    return creadas


def _texto_obligatorio(valor: str | None, *, minimo: int, maximo: int, clave: str) -> str:
    texto = (valor or "").strip()
    if not minimo <= len(texto) <= maximo:
        raise SuscripcionInvalida(clave)
    return texto


def _validar_password(password: str) -> str:
    valor = password or ""
    if not valor.strip() or len(valor.encode("utf-8")) < MIN_PASSWORD_BYTES:
        raise SuscripcionInvalida("error.usuario.clave_corta")
    if len(valor.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise SuscripcionInvalida("suscripcion.error.clave_larga")
    return valor


def validar_alta_publica(
    db: Session,
    *,
    organizacion: str | None,
    conjuntos: list[tuple[str, str]],
    pais: str,
    nombres: str,
    apellidos: str,
    username: str,
    email: str,
    password: str | None = None,
    password_hash_previo: str | None = None,
    codigo_organizacion: str | None = None,
    idioma: str = "es",
) -> dict:
    """Valida los datos del alta pública sin crear todavía ningún tenant."""
    from app.auth import hash_password  # import diferido: auth importa este módulo

    if not conjuntos:
        raise SuscripcionInvalida("suscripcion.error.conjuntos_incompletos")
    cfg = obtener_config(db, crear=True, commit=False)
    nombre_org = _texto_obligatorio(
        organizacion, minimo=2, maximo=MAX_LARGO_NOMBRE, clave="suscripcion.error.org_invalida"
    )
    repetida = (
        db.query(Organization)
        .filter(func.lower(Organization.name) == nombre_org.lower())
        .first()
    )
    if repetida is not None:
        raise SuscripcionInvalida("suscripcion.error.org_existente")
    try:
        pais_normalizado = validar_codigo_pais(pais)
    except PaisInvalido as exc:
        raise SuscripcionInvalida("suscripcion.error.pais_invalido") from exc
    nombre_admin = _texto_obligatorio(
        nombres, minimo=2, maximo=MAX_LARGO_NOMBRE, clave="error.usuario.nombres_obligatorios"
    )
    apellido_admin = _texto_obligatorio(
        apellidos, minimo=2, maximo=MAX_LARGO_NOMBRE, clave="error.usuario.nombres_obligatorios"
    )
    try:
        usuario = validar_usuario(username)
    except UsuarioInvalido as exc:
        raise SuscripcionInvalida(exc.clave, **exc.parametros) from exc
    try:
        correo = normalizar_email(email)
    except ContactoInvalido as exc:
        raise SuscripcionInvalida("error.email_invalido") from exc
    if not correo:
        raise SuscripcionInvalida("error.email_invalido")
    if password_hash_previo is None:
        if password is None:
            raise SuscripcionInvalida("error.usuario.clave_corta")
        clave = _validar_password(password)
        password_hash = hash_password(clave)
    else:
        password_hash = password_hash_previo
    codigos_vistos: set[str] = set()
    nombres_vistos: set[str] = set()
    validados = [
        _validar_nombre_codigo_conjunto(
            db,
            organization_id=None,
            conjunto=nombre,
            codigo=codigo,
            codigos_vistos=codigos_vistos,
            nombres_vistos=nombres_vistos,
            pais_normalizado=pais_normalizado,
        )
        for nombre, codigo in conjuntos
    ]
    codigo_org_validado: str | None = None
    if len(validados) > 1:
        try:
            codigo_org_validado = validar_codigo_organizacion(codigo_organizacion or "")
        except ValueError as exc:
            raise SuscripcionInvalida("suscripcion.error.codigo_org_invalido") from exc
        if codigo_org_validado in codigos_vistos:
            raise SuscripcionInvalida("suscripcion.error.codigo_duplicado")
        if (
            db.query(Conjunto.id)
            .filter(func.lower(Conjunto.code) == codigo_org_validado)
            .first()
            is not None
            or organizacion_por_codigo(db, codigo_org_validado) is not None
        ):
            raise SuscripcionInvalida("suscripcion.error.codigo_duplicado")
    return {
        "cfg": cfg,
        "organizacion": nombre_org,
        "codigo_organizacion": codigo_org_validado,
        "conjuntos": validados,
        "pais": pais_normalizado,
        "nombres": nombre_admin,
        "apellidos": apellido_admin,
        "username": usuario,
        "email": correo,
        "password_hash": password_hash,
        "idioma": i18n.normalizar_idioma(idioma),
    }


def crear_suscripciones_pendientes(
    db: Session,
    *,
    organizacion: str | None,
    conjuntos: list[tuple[str, str]],
    pais: str,
    nombres: str,
    apellidos: str,
    username: str,
    email: str,
    password: str | None = None,
    password_hash_previo: str | None = None,
    codigo_organizacion: str | None = None,
    idioma: str = "es",
    commit: bool = True,
    permitir_prueba: bool = True,
) -> list[Suscripcion]:
    """Crea Organización (si falta), uno o varios Conjuntos, sus admins y suscripciones.

    Si ``len(conjuntos) > 1`` (Plan Organización, #475), crea una sola cuenta
    ``org_admin`` con ``Organization.code == codigo_organizacion`` en lugar de
    duplicar cuentas ``admin`` locales. En prueba gratuita el ``org_admin`` y el
    primer Conjunto nacen activos y los adicionales quedan pendientes/inactivos;
    en alta pagada el ``org_admin`` nace con ``pendiente_activacion_pago=True``
    y se activa atómicamente con el primer pago aprobado o manual del lote.
    """
    datos = validar_alta_publica(
        db,
        organizacion=organizacion,
        conjuntos=conjuntos,
        pais=pais,
        nombres=nombres,
        apellidos=apellidos,
        username=username,
        email=email,
        password=password,
        password_hash_previo=password_hash_previo,
        codigo_organizacion=codigo_organizacion,
        idioma=idioma,
    )
    cfg = datos["cfg"]
    nombre_org = datos["organizacion"]
    codigo_org = datos["codigo_organizacion"]
    pais_normalizado = datos["pais"]
    nombre_admin = datos["nombres"]
    apellido_admin = datos["apellidos"]
    usuario = datos["username"]
    correo = datos["email"]
    validados = datos["conjuntos"]
    password_hash = datos["password_hash"]
    usar_prueba = bool(permitir_prueba and cfg.prueba_habilitada)
    es_plan_org = len(validados) > 1
    # Solo aplica al alta pagada: en prueba gratuita, la confirmación proviene
    # de su propia fila en `SolicitudPrueba` (ya deduplicada al prepararla).
    if not usar_prueba and es_plan_org and codigo_org:
        ahora_chk = utcnow()
        codigos_lote = {c for _, c in validados} | {codigo_org}
        choque_sol = (
            db.query(SolicitudPrueba.id)
            .filter(
                SolicitudPrueba.expira_en > ahora_chk,
                or_(
                    func.lower(SolicitudPrueba.codigo).in_(codigos_lote),
                    func.lower(SolicitudPrueba.codigo_organizacion).in_(codigos_lote),
                ),
            )
            .first()
        )
        if choque_sol is not None:
            raise SuscripcionInvalida("suscripcion.error.codigo_duplicado")
    if usar_prueba:
        try:
            pruebas_gratuitas.reservar_elegibilidad(
                db,
                email=correo,
                username=usuario,
                organizacion=nombre_org,
                pais=pais_normalizado,
            )
        except ContactoInvalido as exc:
            raise SuscripcionInvalida("error.email_invalido") from exc
    ahora_prueba = utcnow() if usar_prueba else None
    org = Organization(name=nombre_org)
    db.add(org)
    db.flush()
    org.code = (
        codigo_org
        if es_plan_org and codigo_org
        else generar_codigo_organizacion_unico(db, org.name, org.id)
    )
    db.flush()

    org_admin_creado: User | None = None
    if es_plan_org:
        org_admin_creado = User(
            username=usuario,
            password_hash=password_hash,
            nombres=nombre_admin,
            apellidos=apellido_admin,
            role=ROLE_ORG_ADMIN,
            conjunto_id=None,
            organization_id=org.id,
            email=correo,
            idioma=datos["idioma"],
            active=usar_prueba,
            pendiente_activacion_pago=not usar_prueba,
        )
        db.add(org_admin_creado)
        db.flush()

    creadas: list[Suscripcion] = []
    prueba_principal: PruebaSuscripcion | None = None
    for indice, (nombre, codigo_normalizado) in enumerate(validados):
        es_prueba = usar_prueba and indice == 0
        nuevo_conjunto = Conjunto(
            organization_id=org.id,
            name=nombre,
            code=codigo_normalizado,
            pais=pais_normalizado,
            active=es_prueba,
        )
        db.add(nuevo_conjunto)
        db.flush()
        admin_id_susc: int | None
        if es_plan_org and org_admin_creado is not None:
            # En prueba gratuita el org_admin ya nace activo; los conjuntos 2..N
            # dejan admin_id=None. En alta pagada todos enlazan al org_admin para
            # que el primer conjunto pagado (cualquiera del lote) lo active una sola vez.
            admin_id_susc = (
                org_admin_creado.id if (not usar_prueba or indice == 0) else None
            )
        else:
            admin = User(
                username=usuario,
                password_hash=password_hash,
                nombres=nombre_admin,
                apellidos=apellido_admin,
                role="admin",
                conjunto_id=nuevo_conjunto.id,
                email=correo,
                idioma=datos["idioma"],
                active=es_prueba,
            )
            db.add(admin)
            db.flush()
            admin_id_susc = admin.id
        suscripcion = Suscripcion(
            conjunto_id=nuevo_conjunto.id,
            admin_id=admin_id_susc,
            estado=ESTADO_PENDIENTE,
            proveedor=PROVEEDOR_MERCADOPAGO,
            precio_cop=cfg.precio_cop,
            moneda="COP",
            payer_email=correo,
            checkout_token=secrets.token_urlsafe(32),
        )
        if es_prueba:
            prueba_principal = PruebaSuscripcion(
                inicio_en=ahora_prueba,
                fin_en=ahora_prueba + timedelta(days=int(cfg.prueba_dias)),
                limite_usuarios=int(cfg.prueba_limite_usuarios),
                idioma=datos["idioma"],
            )
            suscripcion.prueba = prueba_principal
        elif usar_prueba and prueba_principal is not None:
            db.add(
                PruebaConjuntoExtra(
                    prueba=prueba_principal,
                    conjunto_id=nuevo_conjunto.id,
                )
            )
        db.add(suscripcion)
        creadas.append(suscripcion)
    try:
        if commit:
            db.commit()
            for suscripcion in creadas:
                db.refresh(suscripcion)
        else:
            db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise SuscripcionInvalida("suscripcion.error.datos_duplicados") from exc
    log.info(
        "suscripciones_pendientes_creadas cantidad=%s org=%s prueba=%s codigos=%s",
        len(creadas),
        org.id,
        usar_prueba,
        ",".join(codigo for _, codigo in validados),
    )
    return creadas


def _suscripcion_por_referencia(db: Session, referencia) -> Suscripcion | None:
    texto = str(referencia or "").strip()
    prefijo = "vie-suscripcion-"
    if not texto.startswith(prefijo):
        return None
    ident = texto[len(prefijo):]
    if not (ident.isascii() and ident.isdigit()):
        return None
    numero = int(ident)
    if numero <= 0:
        return None
    return db.get(Suscripcion, numero)


def token_publico_valido(token: str) -> bool:
    return bool(_TOKEN_PUBLICO_RE.fullmatch(token or ""))


def suscripcion_por_token(db: Session, token: str) -> Suscripcion | None:
    valor = (token or "").strip()
    if not _TOKEN_PUBLICO_RE.fullmatch(valor):
        return None
    return (
        db.query(Suscripcion)
        .options(
            joinedload(Suscripcion.conjunto),
            joinedload(Suscripcion.admin),
            joinedload(Suscripcion.prueba),
        )
        .filter(Suscripcion.checkout_token == valor)
        .first()
    )


def _base_pago(suscripcion: Suscripcion, ahora: datetime) -> datetime:
    prueba = _prueba_de(suscripcion)
    if _prueba_sin_cerrar(prueba):
        return prueba.fin_en if prueba.fin_en > ahora else ahora
    if suscripcion.periodo_fin is not None and suscripcion.periodo_fin > ahora:
        return suscripcion.periodo_fin
    return ahora


def sumar_mes(fecha: datetime) -> datetime:
    """Suma un mes calendario conservando la hora y ajustando el día al último válido."""
    if not isinstance(fecha, datetime):
        raise TypeError("sumar_mes requiere un datetime")
    anio = fecha.year + (1 if fecha.month == 12 else 0)
    mes = 1 if fecha.month == 12 else fecha.month + 1
    dia = min(fecha.day, calendar.monthrange(anio, mes)[1])
    return fecha.replace(year=anio, month=mes, day=dia)


def _activar_cuenta_si_pendiente(db: Session, suscripcion: Suscripcion, primera: bool) -> None:
    if not primera:
        return
    conjunto = db.get(Conjunto, suscripcion.conjunto_id)
    if conjunto is not None:
        conjunto.active = True
    admin = db.get(User, suscripcion.admin_id) if suscripcion.admin_id else None
    if admin is None:
        return
    if admin.role == ROLE_ORG_ADMIN:
        # Transición atómica de un solo uso (#475): solo activa el org_admin
        # si nació esperando primer pago; nunca reactiva una cuenta revocada
        # desde /plataforma (ni antes ni después del primer pago o prueba).
        actualizado = (
            db.query(User)
            .filter(
                User.id == admin.id,
                User.role == ROLE_ORG_ADMIN,
                User.active.is_(False),
                User.pendiente_activacion_pago.is_(True),
            )
            .update(
                {User.active: True, User.pendiente_activacion_pago: False},
                synchronize_session=False,
            )
        )
        if actualizado:
            db.expire(admin)
        return
    admin.active = True


def _monto_int(valor) -> int | None:
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not numero.is_finite() or numero != numero.to_integral_value():
        return None
    return int(numero)


def _motivo_no_reactivable(db: Session, suscripcion: Suscripcion) -> str | None:
    """Motivo para no reactivar una prueba purgada o un Conjunto inexistente."""
    prueba = _prueba_de(suscripcion)
    if prueba is not None and prueba.purgada_en is not None:
        return "prueba_purgada"
    if db.get(Conjunto, suscripcion.conjunto_id) is None:
        return "conjunto_no_encontrado"
    return None


def registrar_pago_aprobado(
    db: Session,
    suscripcion: Suscripcion,
    *,
    referencia: str,
    monto,
    moneda: str | None,
    detalle: str | None = None,
    pagado_en: datetime | None = None,
) -> bool:
    """Registra un pago aprobado y extiende un mes; idempotente por referencia."""
    referencia = str(referencia or "").strip()
    if not referencia or len(referencia) > 120:
        return False
    db.query(Suscripcion).filter(
        Suscripcion.id == suscripcion.id
    ).with_for_update().populate_existing().first()
    existente = (
        db.query(PagoSuscripcion).filter(PagoSuscripcion.referencia == referencia).first()
    )
    if existente is not None:
        return False
    motivo_no_reactivable = _motivo_no_reactivable(db, suscripcion)
    if motivo_no_reactivable is not None:
        suscripcion.ultimo_error = motivo_no_reactivable
        log.warning(
            "suscripcion_pago_no_reactivable suscripcion=%s motivo=%s",
            suscripcion.id,
            motivo_no_reactivable,
        )
        return False
    monto_cop = _monto_int(monto)
    # `precio_cop` es un snapshot del plan pactado al crear la suscripción;
    # cambiar la configuración global solo afecta a las suscripciones nuevas.
    precio_esperado = int(suscripcion.precio_cop)
    moneda_recibida = str(moneda or "").strip().upper()
    moneda_esperada = (suscripcion.moneda or "COP").strip().upper()
    monto_invalido = monto_cop is None or monto_cop != precio_esperado
    moneda_invalida = (
        not moneda_recibida or moneda_recibida != moneda_esperada
    )
    if monto_invalido or moneda_invalida:
        motivo = "pago_monto_distinto" if monto_invalido else "pago_moneda_distinta"
        marca = f"{motivo}:{str(referencia)[:80]}"
        if suscripcion.ultimo_error == marca and solicitud_manual_pendiente(
            db, suscripcion.id
        ) is not None:
            log.info(
                "suscripcion_pago_discrepancia_repetida suscripcion=%s referencia=%s",
                suscripcion.id,
                referencia,
            )
            db.commit()
            return False
        suscripcion.ultimo_error = marca
        solicitar_pago_manual(
            db,
            suscripcion,
            nota=(
                f"Pago Mercado Pago {referencia}: recibido {monto} {moneda or ''}; "
                f"esperado {precio_esperado} {moneda_esperada}."
            ),
            commit=False,
        )
        db.commit()
        log.warning(
            "suscripcion_pago_discrepancia suscripcion=%s motivo=%s esperado=%s recibido=%s moneda=%s",
            suscripcion.id,
            motivo,
            suscripcion.precio_cop,
            monto,
            moneda,
        )
        return False

    ahora = pagado_en or utcnow()
    primera = suscripcion.periodo_fin is None
    prueba = _prueba_de(suscripcion)
    convirtiendo = _prueba_sin_cerrar(prueba)
    base = _base_pago(suscripcion, ahora)
    nuevo_fin = sumar_mes(base)
    pago = PagoSuscripcion(
        suscripcion_id=suscripcion.id,
        proveedor=PROVEEDOR_MERCADOPAGO,
        referencia=referencia,
        monto_cop=monto_cop,
        moneda=suscripcion.moneda or "COP",
        pagado_en=ahora,
        periodo_inicio=base,
        periodo_fin=nuevo_fin,
        detalle=detalle,
    )
    try:
        with db.begin_nested():
            db.add(pago)
            suscripcion.periodo_inicio = base if convirtiendo else (suscripcion.periodo_inicio or ahora)
            suscripcion.periodo_fin = nuevo_fin
            suscripcion.estado = ESTADO_ACTIVA
            suscripcion.proveedor = PROVEEDOR_MERCADOPAGO
            suscripcion.gracia_hasta = None
            suscripcion.ultimo_error = None
            suscripcion.datos_purgados_en = None
            if convirtiendo:
                suscripcion.cancelar_al_final = False
                suscripcion.cancelada_en = None
                prueba.convertida_en = ahora
            _activar_cuenta_si_pendiente(db, suscripcion, True if convirtiendo else primera)
            db.flush()
    except IntegrityError:
        # El savepoint de `begin_nested` ya revirtió el INSERT duplicado.
        log.info("suscripcion_pago_duplicado referencia=%s", referencia)
        return False
    db.commit()
    log.info(
        "suscripcion_pago_aprobado suscripcion=%s monto=%s periodo_fin=%s",
        suscripcion.id,
        monto_cop,
        nuevo_fin.isoformat(),
    )
    return True


def registrar_pago_revertido(db: Session, suscripcion: Suscripcion, motivo: str) -> bool:
    """Registra una devolución o contracargo y revoca el acceso vigente."""
    db.query(Suscripcion).filter(
        Suscripcion.id == suscripcion.id
    ).with_for_update().populate_existing().first()
    ahora = utcnow()
    suscripcion.ultimo_error = motivo
    suscripcion.estado = ESTADO_CANCELADA
    suscripcion.cancelar_al_final = True
    suscripcion.cancelada_en = suscripcion.cancelada_en or ahora
    if suscripcion.periodo_fin is not None and suscripcion.periodo_fin > ahora:
        suscripcion.periodo_fin = ahora
    preapproval_id = suscripcion.preapproval_id
    db.commit()
    if preapproval_id:
        try:
            mercadopago.cancelar_preapproval(preapproval_id)
            suscripcion.preapproval_id = None
            db.commit()
        except (mercadopago.MercadoPagoError, mercadopago.MercadoPagoNoConfigurado) as exc:
            # El preapproval sigue vivo en Mercado Pago: se conserva una marca
            # para reintentar su cancelación desde el siguiente sync/estado.
            suscripcion.ultimo_error = (
                f"{pruebas_gratuitas.MARCA_PREAPPROVAL_ANTERIOR}{preapproval_id}"
            )[:200]
            try:
                db.commit()
            except Exception:
                db.rollback()
            log.warning(
                "suscripcion_revertir_cancelar_fallo suscripcion=%s tipo=%s",
                suscripcion.id,
                type(exc).__name__,
            )
    log.warning(
        "suscripcion_pago_revertido suscripcion=%s motivo=%s",
        suscripcion.id,
        motivo,
    )
    return True


def registrar_pago_rechazado(db: Session, suscripcion: Suscripcion, motivo: str) -> bool:
    """Un cobro rechazado no extiende el periodo; abre la gracia si ya había periodo."""
    db.query(Suscripcion).filter(
        Suscripcion.id == suscripcion.id
    ).with_for_update().populate_existing().first()
    ahora = utcnow()
    cambio = False
    if suscripcion.ultimo_error != motivo:
        suscripcion.ultimo_error = motivo
        cambio = True
    if suscripcion.periodo_fin is not None and not _prueba_en_curso(suscripcion):
        cfg = obtener_config(db, crear=True)
        fin_gracia = suscripcion.periodo_fin + timedelta(days=cfg.dias_gracia)
        if suscripcion.gracia_hasta is None or fin_gracia > suscripcion.gracia_hasta:
            suscripcion.gracia_hasta = fin_gracia
            cambio = True
    if cambio:
        db.commit()
    log.info(
        "suscripcion_pago_rechazado suscripcion=%s motivo=%s gracia_hasta=%s",
        suscripcion.id,
        motivo,
        suscripcion.gracia_hasta.isoformat() if suscripcion.gracia_hasta else "",
    )
    return cambio


def _registrar_pago_sin_id(
    db: Session, suscripcion: Suscripcion, detalle: str
) -> bool:
    log.error(
        "suscripcion_pago_aprobado_sin_id suscripcion=%s detalle=%s",
        suscripcion.id,
        detalle,
    )
    suscripcion.ultimo_error = "pago_sin_id"
    solicitar_pago_manual(
        db,
        suscripcion,
        nota="Pago Mercado Pago aprobado sin id; revisar con soporte.",
        commit=False,
    )
    db.commit()
    return False


def aplicar_cobro_autorizado(db: Session, suscripcion: Suscripcion, cobro: dict) -> bool:
    """Procesa un objeto `/authorized_payments/{id}` de Mercado Pago."""
    pago = cobro.get("payment") if isinstance(cobro.get("payment"), dict) else {}
    estado = str(pago.get("status") or cobro.get("status") or "").lower()
    pago_id = pago.get("id")
    referencia = f"mp:{pago_id}" if pago_id not in (None, "") else ""
    monto = cobro.get("transaction_amount")
    moneda = cobro.get("currency_id")
    if estado == "approved":
        if not referencia:
            return _registrar_pago_sin_id(db, suscripcion, "authorized_payment")
        return registrar_pago_aprobado(
            db,
            suscripcion,
            referencia=referencia,
            monto=monto,
            moneda=moneda,
            detalle=str(pago.get("status_detail") or "Mercado Pago")[:160],
        )
    if estado in ("refunded", "charged_back"):
        return registrar_pago_revertido(db, suscripcion, f"pago_{estado}")
    if estado in ("rejected", "cancelled"):
        return registrar_pago_rechazado(db, suscripcion, ERROR_PAGO_RECHAZADO)
    return False


def aplicar_pago(db: Session, suscripcion: Suscripcion, pago: dict) -> bool:
    """Procesa un objeto `/v1/payments/{id}` de Mercado Pago."""
    estado = str(pago.get("status") or "").lower()
    pago_id = pago.get("id")
    if estado == "approved":
        if pago_id in (None, ""):
            return _registrar_pago_sin_id(db, suscripcion, "payment")
        return registrar_pago_aprobado(
            db,
            suscripcion,
            referencia=f"mp:{pago_id}" if pago_id is not None else "",
            monto=pago.get("transaction_amount"),
            moneda=pago.get("currency_id"),
            detalle=str(pago.get("status_detail") or "Mercado Pago")[:160],
        )
    if estado in ("refunded", "charged_back"):
        return registrar_pago_revertido(db, suscripcion, f"pago_{estado}")
    if estado in ("rejected", "cancelled"):
        return registrar_pago_rechazado(db, suscripcion, ERROR_PAGO_RECHAZADO)
    return False


def sincronizar_preapproval(db: Session, suscripcion: Suscripcion, preapproval: dict) -> bool:
    """Actualiza el estado local desde `/preapproval/{id}`; el pago manda el periodo."""
    estado_mp = str(preapproval.get("status") or "").lower()
    if estado_mp in ("authorized", "active"):
        # La autorización habilita el cobro; el periodo se otorga cuando llega
        # el pago aprobado, para no duplicar el primer mes.
        return False
    if estado_mp in ("cancelled", "paused") and _prueba_en_curso(suscripcion):
        # Un checkout pendiente cancelado no convierte la prueba en cancelada
        # ni le abre gracia: la ventana gratuita sigue mandando.
        return False

    cambio = False
    ahora = utcnow()
    if estado_mp == "cancelled":
        if suscripcion.estado != ESTADO_CANCELADA:
            suscripcion.estado = ESTADO_CANCELADA
            cambio = True
        if suscripcion.cancelada_en is None:
            suscripcion.cancelada_en = ahora
            cambio = True
        if not suscripcion.cancelar_al_final:
            suscripcion.cancelar_al_final = True
            cambio = True
    elif estado_mp == "paused":
        if suscripcion.periodo_fin is not None:
            cfg = obtener_config(db, crear=True)
            fin_gracia = suscripcion.periodo_fin + timedelta(days=cfg.dias_gracia)
            if suscripcion.gracia_hasta is None or fin_gracia > suscripcion.gracia_hasta:
                suscripcion.gracia_hasta = fin_gracia
                cambio = True
    if cambio:
        db.commit()
    return cambio


def sincronizar_preapproval_por_id(db: Session, preapproval_id: str) -> Suscripcion | None:
    suscripcion = (
        db.query(Suscripcion)
        .filter(Suscripcion.preapproval_id == str(preapproval_id))
        .first()
    )
    if suscripcion is None:
        return None
    preapproval = mercadopago.consultar_preapproval(str(preapproval_id))
    sincronizar_preapproval(db, suscripcion, preapproval)
    return suscripcion


def _preapproval_id_de_pago(pago: dict) -> str:
    metadata = pago.get("metadata") if isinstance(pago.get("metadata"), dict) else {}
    return str(pago.get("preapproval_id") or metadata.get("preapproval_id") or "").strip()


def sincronizar_cobro_autorizado_por_id(
    db: Session, autorizado_id: str
) -> Suscripcion | None:
    cobro = mercadopago.consultar_autorizado(str(autorizado_id))
    preapproval_id = str(cobro.get("preapproval_id") or "").strip()
    suscripcion = None
    if preapproval_id:
        suscripcion = (
            db.query(Suscripcion)
            .filter(Suscripcion.preapproval_id == preapproval_id)
            .first()
        )
    if suscripcion is None:
        suscripcion = _suscripcion_por_referencia(db, cobro.get("external_reference"))
    if suscripcion is None:
        return None
    if preapproval_id != (suscripcion.preapproval_id or ""):
        log.warning(
            "cobro_autorizado_preapproval_distinto suscripcion=%s preapproval=%s",
            suscripcion.id,
            preapproval_id,
        )
        return None
    pago = cobro.get("payment") if isinstance(cobro.get("payment"), dict) else {}
    estado_cobro = str(cobro.get("status") or "").lower()
    estado_pago = str(pago.get("status") or "").lower()
    if estado_cobro == "processed" and estado_pago not in (
        "approved",
        "rejected",
        "cancelled",
        "refunded",
        "charged_back",
    ):
        # Mercado Pago puede notificar antes de exponer el estado final del
        # pago; sin 2xx reintenta la notificación.
        raise mercadopago.MercadoPagoError(
            "Cobro autorizado sin estado final", status=503
        )
    aplicar_cobro_autorizado(db, suscripcion, cobro)
    return suscripcion


def sincronizar_pago_por_id(db: Session, pago_id: str) -> Suscripcion | None:
    pago = mercadopago.consultar_pago(str(pago_id))
    preapproval_pago = _preapproval_id_de_pago(pago)
    suscripcion = None
    if preapproval_pago:
        suscripcion = (
            db.query(Suscripcion)
            .filter(Suscripcion.preapproval_id == preapproval_pago)
            .first()
        )
    if suscripcion is None:
        suscripcion = _suscripcion_por_referencia(db, pago.get("external_reference"))
    if suscripcion is None:
        return None
    existente = (
        db.query(PagoSuscripcion)
        .filter(PagoSuscripcion.referencia == f"mp:{pago_id}")
        .first()
    )
    if existente is not None:
        if existente.suscripcion_id != suscripcion.id:
            log.warning(
                "pago_referencia_otra_suscripcion pago=%s suscripcion=%s",
                pago_id,
                suscripcion.id,
            )
            return None
        return suscripcion
    if suscripcion.preapproval_id:
        if preapproval_pago:
            if preapproval_pago != suscripcion.preapproval_id:
                log.warning(
                    "pago_preapproval_distinto suscripcion=%s preapproval=%s",
                    suscripcion.id,
                    preapproval_pago,
                )
                return None
            aplicar_pago(db, suscripcion, pago)
            return suscripcion
        try:
            cobro = mercadopago.buscar_autorizado_por_pago(str(pago_id))
        except mercadopago.MercadoPagoError as exc:
            log.warning(
                "pago_buscar_autorizado_fallo pago=%s tipo=%s",
                pago_id,
                type(exc).__name__,
            )
            raise
        if cobro is None:
            log.warning(
                "pago_cobro_autorizado_no_disponible suscripcion=%s pago=%s",
                suscripcion.id,
                pago_id,
            )
            raise mercadopago.MercadoPagoError(
                "Cobro autorizado aún no disponible", status=503
            )
        preapproval_cobro = str(cobro.get("preapproval_id") or "").strip()
        if not preapproval_cobro or preapproval_cobro != suscripcion.preapproval_id:
            log.warning(
                "pago_no_vinculado_suscripcion suscripcion=%s pago=%s",
                suscripcion.id,
                pago_id,
            )
            return None
        aplicar_cobro_autorizado(db, suscripcion, cobro)
        return suscripcion
    if preapproval_pago:
        log.warning(
            "pago_preapproval_sin_suscripcion suscripcion=%s preapproval=%s",
            suscripcion.id,
            preapproval_pago,
        )
        return None
    aplicar_pago(db, suscripcion, pago)
    return suscripcion


def sincronizar_cobros_pendientes(db: Session, suscripcion: Suscripcion) -> bool:
    """Consulta Mercado Pago y aplica cobros aprobados aún no procesados.

    Se usa en la página pública de estado para no depender solo del webhook.
    Cada cobro se confirma individualmente dentro de `aplicar_cobro_autorizado`,
    por lo que un fallo posterior deja un lote parcial ya confirmado. El
    cooldown es best-effort por proceso y también reintenta cancelar un
    preapproval anterior que quedó marcado tras un fallo. Cualquier fallo de
    red se registra: el webhook sigue siendo la vía principal.
    """
    if not suscripcion.preapproval_id or not mercadopago.configurado():
        return False
    try:
        _cancelar_preapproval_huerfano(db, suscripcion)
    except mercadopago.MercadoPagoError as exc:
        log.warning(
            "suscripcion_cancelar_huerfano_pendiente suscripcion=%s tipo=%s",
            suscripcion.id,
            type(exc).__name__,
        )
    ahora = time.monotonic()
    with _sync_lock:
        ultimo = _sync_ultimo.get(suscripcion.id)
        if ultimo is not None and ahora - ultimo < SYNC_COOLDOWN_SEGUNDOS:
            return False
        _sync_ultimo[suscripcion.id] = ahora
        _sync_ultimo.move_to_end(suscripcion.id)
        while len(_sync_ultimo) > 2000:
            _sync_ultimo.popitem(last=False)
    try:
        cobros = mercadopago.buscar_autorizado_por_preapproval(suscripcion.preapproval_id)
    except (mercadopago.MercadoPagoError, mercadopago.MercadoPagoNoConfigurado) as exc:
        with _sync_lock:
            _sync_ultimo.pop(suscripcion.id, None)
        log.warning(
            "suscripcion_sync_cobros_fallo suscripcion=%s tipo=%s",
            suscripcion.id,
            type(exc).__name__,
        )
        return False
    cambio = False
    for cobro in cobros:
        try:
            if aplicar_cobro_autorizado(db, suscripcion, cobro):
                cambio = True
        except Exception as exc:
            log.warning(
                "suscripcion_cobro_aplicar_fallo suscripcion=%s tipo=%s",
                suscripcion.id,
                type(exc).__name__,
            )
    return cambio


def _preapproval_corresponde(preapproval: dict, suscripcion: Suscripcion) -> bool:
    auto = preapproval.get("auto_recurring")
    if not isinstance(auto, dict):
        return False
    monto = _monto_int(auto.get("transaction_amount"))
    moneda = str(auto.get("currency_id") or "").strip().upper()
    return (
        monto == int(suscripcion.precio_cop)
        and moneda == (suscripcion.moneda or "COP").strip().upper()
    )


def _cancelar_preapproval_huerfano(db: Session, suscripcion: Suscripcion) -> None:
    marca = pruebas_gratuitas.MARCA_PREAPPROVAL_ANTERIOR
    error = (suscripcion.ultimo_error or "").strip()
    if not error.startswith(marca):
        return
    huerfano = error[len(marca):].strip()
    if not huerfano:
        suscripcion.ultimo_error = None
        db.commit()
        return
    try:
        mercadopago.cancelar_preapproval(huerfano)
    except mercadopago.MercadoPagoError as exc:
        log.warning(
            "suscripcion_cancelar_huerfano_fallo suscripcion=%s tipo=%s status=%s",
            suscripcion.id,
            type(exc).__name__,
            exc.status,
        )
        raise
    suscripcion.ultimo_error = None
    db.commit()
    log.info(
        "suscripcion_cancelar_huerfano_ok suscripcion=%s preapproval=%s",
        suscripcion.id,
        huerfano,
    )


def iniciar_pago_mercadopago(
    db: Session,
    suscripcion: Suscripcion,
    *,
    base_url: str,
) -> str:
    """Crea el preapproval y devuelve la URL de checkout; no persiste si falla."""
    if not config_lectura(db).pagos_habilitados:
        raise SuscripcionInvalida("suscripcion.error.pagos_deshabilitados")
    if not mercadopago.configurado():
        raise mercadopago.MercadoPagoNoConfigurado("Mercado Pago no está configurado")
    db.query(Suscripcion).filter(Suscripcion.id == suscripcion.id).with_for_update().first()
    db.refresh(suscripcion)
    _cancelar_preapproval_huerfano(db, suscripcion)
    admin = db.get(User, suscripcion.admin_id) if suscripcion.admin_id else None
    conjunto = db.get(Conjunto, suscripcion.conjunto_id)
    if conjunto is None:
        raise SuscripcionInvalida("suscripcion.error.conjunto_invalido")
    correo = suscripcion.payer_email or (admin.email if admin is not None else None)
    try:
        correo = normalizar_email(correo)
    except ContactoInvalido as exc:
        raise SuscripcionInvalida("suscripcion.error.email_invalido") from exc
    if not correo:
        raise SuscripcionInvalida("suscripcion.error.email_invalido")
    # El retorno de Mercado Pago usa una ruta propia para distinguir la vuelta
    # del pago de una visita cualquiera al estado público (#386).
    back_url = (
        f"{base_url.rstrip('/')}/suscripcion/estado/"
        f"{quote(suscripcion.checkout_token, safe='')}/pago"
    )
    anterior = suscripcion.preapproval_id
    if suscripcion.preapproval_id and suscripcion.estado == ESTADO_PENDIENTE:
        existente = mercadopago.consultar_preapproval(suscripcion.preapproval_id)
        if str(existente.get("status") or "").lower() in (
            "pending",
            "authorized",
            "active",
        ) and _preapproval_corresponde(existente, suscripcion):
            url_existente = mercadopago.url_inicio_checkout(existente)
            if url_existente:
                return url_existente
    if suscripcion.preapproval_id and suscripcion.estado == ESTADO_ACTIVA:
        vigente = estado_efectivo(suscripcion)
        if vigente in ESTADOS_CON_COBRO_AUTOMATICO or (
            vigente in ESTADOS_CON_ACCESO_PAGADO and not suscripcion.cancelar_al_final
        ):
            # No crear un segundo cobro automático sobre uno vigente o en gracia.
            raise SuscripcionInvalida("suscripcion.error.pago_automatico_activo")
    respuesta = mercadopago.crear_preapproval(
        reason=f"VIE · {conjunto.name}",
        external_reference=f"vie-suscripcion-{suscripcion.id}",
        payer_email=correo,
        monto_cop=suscripcion.precio_cop,
        back_url=back_url,
    )
    preapproval_id = str(respuesta.get("id") or "").strip()
    url = mercadopago.url_inicio_checkout(respuesta)
    if not preapproval_id or not url:
        raise mercadopago.MercadoPagoError("Mercado Pago no devolvió la URL de pago")
    suscripcion.preapproval_id = preapproval_id
    suscripcion.proveedor = PROVEEDOR_MERCADOPAGO
    suscripcion.ultimo_error = None
    suscripcion.cancelar_al_final = False
    suscripcion.cancelada_en = None
    if suscripcion.periodo_fin is None:
        suscripcion.estado = ESTADO_PENDIENTE
    db.commit()
    if anterior and anterior != preapproval_id:
        try:
            mercadopago.cancelar_preapproval(anterior)
        except mercadopago.MercadoPagoError as exc:
            suscripcion.ultimo_error = (
                f"{pruebas_gratuitas.MARCA_PREAPPROVAL_ANTERIOR}{anterior}"
            )[:200]
            db.commit()
            log.warning(
                "suscripcion_cancelar_anterior_fallo suscripcion=%s tipo=%s status=%s",
                suscripcion.id,
                type(exc).__name__,
                exc.status,
            )
    log.info(
        "suscripcion_checkout_creado suscripcion=%s preapproval=%s",
        suscripcion.id,
        preapproval_id,
    )
    return url


def cancelar_en_mercado_pago(
    db: Session, suscripcion: Suscripcion
) -> Suscripcion:
    """Cancela la renovación automática; el acceso sigue hasta `periodo_fin`."""
    if _prueba_en_curso(suscripcion):
        # Una prueba no es un pago recurrente: cancelarla como si lo fuera
        # cambiaría su estado efectivo y rompería la ventana gratuita.
        raise SuscripcionInvalida("suscripcion.error.sin_pago_automatico")
    if not suscripcion.preapproval_id:
        raise SuscripcionInvalida("suscripcion.error.sin_pago_automatico")
    if suscripcion.cancelar_al_final or suscripcion.estado == ESTADO_CANCELADA:
        return suscripcion
    try:
        mercadopago.cancelar_preapproval(suscripcion.preapproval_id)
    except mercadopago.MercadoPagoError as exc:
        if exc.status != 404:
            raise
        log.info(
            "suscripcion_cancelar_ya_cancelada suscripcion=%s", suscripcion.id
        )
    suscripcion.estado = ESTADO_CANCELADA
    suscripcion.cancelar_al_final = True
    suscripcion.cancelada_en = utcnow()
    db.commit()
    log.info("suscripcion_cancelada suscripcion=%s", suscripcion.id)
    return suscripcion


def solicitar_pago_manual(
    db: Session,
    suscripcion: Suscripcion,
    *,
    nota: str | None = None,
    commit: bool = True,
) -> SolicitudPagoManual:
    existente = solicitud_manual_pendiente(db, suscripcion.id)
    if existente is not None:
        if nota and nota.strip():
            existente.nota = nota.strip()[:500]
            if commit:
                db.commit()
        return existente
    solicitud = SolicitudPagoManual(
        suscripcion_id=suscripcion.id,
        estado="pendiente",
        nota=(nota or "").strip()[:500] or None,
    )
    db.add(solicitud)
    if commit:
        db.commit()
        db.refresh(solicitud)
    else:
        db.flush()
    log.info("suscripcion_solicitud_manual suscripcion=%s", suscripcion.id)
    return solicitud


def registrar_fallo_pago(db: Session, suscripcion: Suscripcion, *, motivo: str) -> None:
    """Deja la suscripción pendiente de gestión manual tras un fallo de Mercado Pago."""
    suscripcion.ultimo_error = motivo
    suscripcion.proveedor = PROVEEDOR_MANUAL
    solicitar_pago_manual(db, suscripcion, commit=False)
    db.commit()


def referencia_pago_manual(suscripcion_id: int, referencia: str | None) -> str | None:
    """Clave interna estable para una referencia humana de pago manual."""
    ref_completa = (referencia or "").strip()
    if not ref_completa:
        return None
    normalizada = f"{suscripcion_id}:{ref_completa.upper()}"
    digest = hashlib.sha256(normalizada.encode("utf-8")).hexdigest()[:32]
    return f"manual:ref:{digest}"


def pago_manual_con_referencia(
    db: Session, suscripcion: Suscripcion, referencia: str | None
) -> PagoSuscripcion | None:
    """Pago manual ya registrado con esa referencia para la suscripción."""
    clave = referencia_pago_manual(suscripcion.id, referencia)
    if clave is None:
        return None
    return (
        db.query(PagoSuscripcion)
        .filter(PagoSuscripcion.referencia == clave)
        .first()
    )


def activar_manual(
    db: Session,
    suscripcion: Suscripcion,
    *,
    actor: str,
    referencia: str | None = None,
    monto,
    solicitud_id: int | None = None,
    rechazar_referencia_duplicada: bool = False,
) -> PagoSuscripcion:
    """Registra un pago manual y extiende un mes; idempotente por referencia."""
    db.query(Suscripcion).filter(
        Suscripcion.id == suscripcion.id
    ).with_for_update().populate_existing().first()
    ref = (referencia or "").strip()[:MAX_REFERENCIA_MANUAL] or None
    if ref is None and solicitud_id is None:
        raise SuscripcionInvalida("suscripcion.error.referencia_requerida")
    if ref is None and solicitud_id is not None:
        ref = f"solicitud:{int(solicitud_id)}"
    referencia_pago = f"manual:{uuid4().hex}"
    if ref:
        referencia_pago = referencia_pago_manual(suscripcion.id, ref)
        existente = pago_manual_con_referencia(db, suscripcion, ref)
        if existente is not None:
            if rechazar_referencia_duplicada:
                raise SuscripcionInvalida("suscripcion.error.referencia_duplicada")
            return existente
    motivo_no_reactivable = _motivo_no_reactivable(db, suscripcion)
    if motivo_no_reactivable is not None:
        suscripcion.ultimo_error = motivo_no_reactivable
        log.warning(
            "suscripcion_manual_no_reactivable suscripcion=%s motivo=%s",
            suscripcion.id,
            motivo_no_reactivable,
        )
        raise SuscripcionInvalida("suscripcion.error.no_encontrada")
    monto_cop = _monto_int(monto)
    if monto_cop is None or monto_cop <= 0:
        monto_cop = int(suscripcion.precio_cop)
    precio_esperado = int(suscripcion.precio_cop)
    detalle_pago = ref
    if monto_cop != precio_esperado:
        detalle_pago = (
            f"{ref or 'pago manual'} (monto {monto_cop} distinto de {precio_esperado})"
        )[:MAX_REFERENCIA_MANUAL]
    ahora = utcnow()
    primera = suscripcion.periodo_fin is None
    prueba = _prueba_de(suscripcion)
    convirtiendo = _prueba_sin_cerrar(prueba)
    base = _base_pago(suscripcion, ahora)
    nuevo_fin = sumar_mes(base)
    pago = PagoSuscripcion(
        suscripcion_id=suscripcion.id,
        proveedor=PROVEEDOR_MANUAL,
        referencia=referencia_pago,
        monto_cop=monto_cop,
        moneda=suscripcion.moneda or "COP",
        pagado_en=ahora,
        periodo_inicio=base,
        periodo_fin=nuevo_fin,
        registrado_por=actor,
        detalle=detalle_pago,
    )
    db.add(pago)
    suscripcion.periodo_inicio = base if convirtiendo else (suscripcion.periodo_inicio or ahora)
    suscripcion.periodo_fin = nuevo_fin
    suscripcion.estado = ESTADO_ACTIVA
    suscripcion.proveedor = PROVEEDOR_MANUAL
    suscripcion.gracia_hasta = None
    suscripcion.cancelar_al_final = False
    suscripcion.cancelada_en = None
    suscripcion.ultimo_error = None
    suscripcion.datos_purgados_en = None
    if convirtiendo:
        prueba.convertida_en = ahora
    _activar_cuenta_si_pendiente(db, suscripcion, True if convirtiendo else primera)
    solicitudes_pendientes = db.query(SolicitudPagoManual).filter(
        SolicitudPagoManual.suscripcion_id == suscripcion.id,
        SolicitudPagoManual.estado == "pendiente",
    )
    if solicitud_id is not None:
        solicitudes_pendientes = solicitudes_pendientes.filter(
            SolicitudPagoManual.id == solicitud_id
        )
    for solicitud in solicitudes_pendientes:
        solicitud.estado = "atendida"
        solicitud.atendida_en = ahora
        solicitud.atendida_por = actor
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existente = (
            db.query(PagoSuscripcion)
            .filter(PagoSuscripcion.referencia == referencia_pago)
            .first()
        )
        if existente is not None:
            return existente
        raise
    db.refresh(pago)
    log.info(
        "suscripcion_manual_activada suscripcion=%s monto=%s por=%s periodo_fin=%s",
        suscripcion.id,
        monto_cop,
        actor,
        nuevo_fin.isoformat(),
    )
    return pago


def descartar_solicitud_manual(db: Session, solicitud: SolicitudPagoManual, *, actor: str) -> None:
    solicitud.estado = "descartada"
    solicitud.atendida_en = utcnow()
    solicitud.atendida_por = actor
    db.commit()


def limite_usuarios_conjunto(db: Session) -> int:
    return int(config_lectura(db).limite_usuarios)


def limite_efectivo_conjunto(
    db: Session,
    conjunto: Conjunto | int | None,
    *,
    ahora: datetime | None = None,
) -> int:
    """Cupo efectivo: el snapshot de la prueba activa o el límite de config."""
    cfg = config_lectura(db)
    if conjunto is None:
        return int(cfg.limite_usuarios)
    if isinstance(conjunto, int):
        conjunto = (
            db.query(Conjunto)
            .options(joinedload(Conjunto.suscripcion).joinedload(Suscripcion.prueba))
            .filter(Conjunto.id == conjunto)
            .first()
        )
        if conjunto is None:
            return int(cfg.limite_usuarios)
    suscripcion = getattr(conjunto, "suscripcion", None)
    prueba = _prueba_de(suscripcion)
    if _prueba_sin_cerrar(prueba) and estado_efectivo(
        suscripcion, ahora or utcnow()
    ) == "prueba":
        return int(prueba.limite_usuarios)
    return int(cfg.limite_usuarios)


def contar_usuarios_conjunto(db: Session, conjunto_id: int) -> int:
    return int(
        db.query(func.count(User.id)).filter(User.conjunto_id == conjunto_id).scalar() or 0
    )


def verificar_cupo_usuarios(
    db: Session, conjunto_id: int, adicionales: int = 1, *, limite: int | None = None
) -> None:
    """Valida el cupo por conjunto bloqueando su fila, no la configuración global.

    En motores con ``FOR UPDATE`` el llamador debe insertar el usuario dentro de
    la misma transacción para que el bloqueo cubra el alta concurrente; en
    SQLite ``FOR UPDATE`` no bloquea y la serialización depende de la escritura
    única de SQLite.
    """
    cantidad = int(adicionales)
    if cantidad < 0:
        raise ValueError("adicionales no puede ser negativo")
    fila = (
        db.query(Conjunto.id)
        .filter(Conjunto.id == conjunto_id)
        .with_for_update()
        .first()
    )
    if fila is None:
        raise SuscripcionInvalida("suscripcion.error.conjunto_no_encontrado")
    if limite is not None:
        limite_cfg = int(limite)
    else:
        conjunto = (
            db.query(Conjunto)
            .options(joinedload(Conjunto.suscripcion).joinedload(Suscripcion.prueba))
            .filter(Conjunto.id == conjunto_id)
            .first()
        )
        limite_cfg = limite_efectivo_conjunto(db, conjunto)
    actuales = contar_usuarios_conjunto(db, conjunto_id)
    if actuales + cantidad > limite_cfg:
        raise SuscripcionInvalida("suscripcion.error.limite_usuarios", limite=limite_cfg)


def enlace_correo_contacto(email: str | None) -> str:
    """mailto seguro a partir del correo de soporte configurado."""
    try:
        destino = normalizar_email(email) or EMAIL_SOPORTE_DEFECTO
    except ContactoInvalido:
        destino = EMAIL_SOPORTE_DEFECTO
    return f"mailto:{quote(destino, safe='@.+-_')}"


def enlace_correo_manual(
    db: Session,
    suscripcion: Suscripcion,
    *,
    idioma: str | None = None,
) -> str:
    """mailto con la referencia de la suscripción, listo para abrir desde la UI."""
    cfg = config_lectura(db)
    destino = cfg.email_soporte
    asunto = i18n.traducir(
        idioma, "suscripcion.correo.asunto", referencia=suscripcion.id
    )
    cuerpo = i18n.traducir(
        idioma, "suscripcion.correo.cuerpo", referencia=suscripcion.id
    )
    return (
        f"{enlace_correo_contacto(destino)}?"
        f"{urlencode({'subject': asunto, 'body': cuerpo})}"
    )


def resolver_base_publica(request, db: Session) -> str:
    """Base URL para `back_url`; usa la URL pública configurada si es HTTPS."""
    from app import integraciones

    reg = integraciones.obtener(db, crear=False)
    url, _origen = integraciones.resolver_url_publica(
        reg, base_peticion=str(request.base_url)
    )
    return url or str(request.base_url).rstrip("/")


