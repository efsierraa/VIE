"""Presupuesto, precios, límites dinámicos y telemetría del asistente (#265).

Este módulo concentra las reglas puras y las consultas de la parte backend del
asistente de soporte:

- Calcula el costo estimado de una llamada al modelo con los precios
  configurables por millón de tokens (un modelo sin precio cuesta 0).
- Registra un evento por solicitud al modelo o por rechazo/demora, con
  snapshots de identidad y métricas; nunca guarda la pregunta ni la respuesta.
- Calcula el consumo mensual UTC, la proyección al cierre del mes y la
  allowance diaria efectiva por usuario (override del superadmin y dinámica
  según presupuesto restante, proyección y demanda activa).
- Implementa la auditoría de cambios de plataforma y la exportación JSON/CSV.

Las fórmulas y los casos borde están documentados en `docs/asistente-soporte.md`.
"""

from __future__ import annotations

import calendar
import csv
import hashlib
import hmac
import io
import json
import logging
import math
import re
import secrets
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from sqlalchemy import case, func, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app import pii
from app.database import SessionLocal
from app.models import (
    AsistenteAuditoria,
    AsistenteConfig,
    AsistenteConfigConjunto,
    AsistentePrecio,
    AsistentePrecioConjunto,
    AsistenteUsoEvento,
    AsistenteUsuarioPolitica,
    Conjunto,
    User,
)
from app.utils import utcnow

log = logging.getLogger("vie")

ID_CONFIG = 1
MAX_PRESUPUESTO_TOKENS = 1_000_000_000
MAX_PRESUPUESTO_USD = Decimal("1000000")
MAX_PRECIO_USD_MILLON = Decimal("100000")
MAX_MARGEN_PCT = 100
MAX_DELAY_SEGUNDOS = 3600
MAX_DELAY_UMBRAL = 1_000_000
MAX_ALLOWANCE_DIARIA = 1_000_000
MAX_PENALIZACION_DIAS = 366
MAX_TOKENS_PROVEEDOR = 1_000_000_000
MAX_USUARIOS_POR_PAGINA = 100
MAX_EXPORT_POR_PAGINA = 1000
# Tope absoluto de página: evita OFFSET arbitrariamente grandes; además se
# omite la consulta paginada cuando el desplazamiento supera el total.
MAX_PAGINA = 10_000
MAX_RANGO_DIAS = 366
DIAS_POR_DEFECTO = 30
TOP_USUARIOS_LIMITE = 10
EXPORT_TOKEN_BYTES = 32
ESTADOS_EVENTO = ("ok", "rechazada", "demorada", "error")

SEIS_DECIMALES = Decimal("0.000001")
UN_MILLON = Decimal("1_000_000")

CAMPOS_PRESUPUESTO = {
    "presupuesto_mensual_tokens",
    "presupuesto_mensual_usd",
    "precios",
    "allowance_dinamica",
    "margen_dinamico_pct",
    "delay_umbral_solicitudes",
    "delay_segundos",
    "presupuesto_duro",
}
CAMPOS_POLITICA = {"allowance_diaria", "delay_segundos", "penalizacion_hasta"}

CAMPOS_EXPORTACION = (
    "fecha_utc",
    "hora_utc",
    "username",
    "rol",
    "conjunto_id",
    "conjunto",
    "modelo",
    "tokens_entrada",
    "tokens_salida",
    "tokens_total",
    "costo_usd",
    "estado",
    "latencia_ms",
    "demorada",
    "allowance_efectiva",
    "clave_origen",
)

CLAVES_ORIGEN = ("plataforma", "propia")


class DatoAsistenteInvalido(ValueError):
    """Dato inválido para la API de presupuesto, límites o exportación."""

    def __init__(
        self,
        motivo: str,
        clave: str,
        *,
        parametros: dict | None = None,
        status_code: int = 400,
    ):
        self.motivo = motivo
        self.clave = clave
        self.parametros = parametros or {}
        self.status_code = status_code
        super().__init__(clave)


# --- Formato y normalización de valores ---


def _decimal(valor: Any) -> Decimal:
    if valor is None:
        return Decimal("0")
    if isinstance(valor, Decimal):
        return valor
    if isinstance(valor, bool):
        raise InvalidOperation("booleano no es decimal")
    return Decimal(str(valor))


def cuantizar_usd(valor: Any) -> Decimal:
    resultado = _decimal(valor).quantize(SEIS_DECIMALES, rounding=ROUND_HALF_UP)
    if resultado == 0:
        return Decimal("0").quantize(SEIS_DECIMALES)
    return resultado


def formatear_usd(valor: Any) -> str:
    return format(cuantizar_usd(valor), "f")


def formatear_iso_utc(momento: datetime | None) -> str | None:
    if momento is None:
        return None
    return momento.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def _normalizar_texto_busqueda(valor: str | None) -> str:
    texto = unicodedata.normalize("NFKD", valor or "")
    return "".join(ch for ch in texto if not unicodedata.combining(ch)).lower().strip()


def normalizar_entero(
    valor: Any,
    *,
    maximo: int,
    motivo: str,
    clave: str,
    parametros: dict | None = None,
    permitir_vacio: bool = True,
) -> int:
    """Entero 0..maximo; acepta dígitos en texto y vacío como 0 si se permite."""
    params = {"maximo": maximo, **(parametros or {})}
    if isinstance(valor, bool):
        raise DatoAsistenteInvalido(motivo, clave, parametros=params)
    if isinstance(valor, int):
        numero = valor
    elif isinstance(valor, str):
        texto = valor.strip()
        if texto == "":
            if permitir_vacio:
                return 0
            raise DatoAsistenteInvalido(motivo, clave, parametros=params)
        if not texto.isascii() or not texto.isdigit():
            raise DatoAsistenteInvalido(motivo, clave, parametros=params)
        numero = int(texto)
    else:
        raise DatoAsistenteInvalido(motivo, clave, parametros=params)
    if numero < 0 or numero > maximo:
        raise DatoAsistenteInvalido(motivo, clave, parametros=params)
    return numero


def normalizar_decimal(
    valor: Any,
    *,
    maximo: Decimal,
    motivo: str,
    clave: str,
) -> Decimal:
    """Decimal no negativo con 6 decimales (ROUND_HALF_UP); vacío = 0."""
    params = {"maximo": format(maximo, "f")}
    if isinstance(valor, bool):
        raise DatoAsistenteInvalido(motivo, clave, parametros=params)
    if isinstance(valor, str):
        texto = valor.strip()
        if texto == "":
            return Decimal("0").quantize(SEIS_DECIMALES)
        if not re.fullmatch(r"\d+(?:\.\d+)?", texto):
            raise DatoAsistenteInvalido(motivo, clave, parametros=params)
        try:
            numero = Decimal(texto)
        except InvalidOperation as exc:
            raise DatoAsistenteInvalido(motivo, clave, parametros=params) from exc
    elif isinstance(valor, (int, float, Decimal)):
        if isinstance(valor, float) and not math.isfinite(valor):
            raise DatoAsistenteInvalido(motivo, clave, parametros=params)
        try:
            numero = Decimal(str(valor))
        except InvalidOperation as exc:
            raise DatoAsistenteInvalido(motivo, clave, parametros=params) from exc
    else:
        raise DatoAsistenteInvalido(motivo, clave, parametros=params)
    if not numero.is_finite() or numero < 0 or numero > maximo:
        raise DatoAsistenteInvalido(motivo, clave, parametros=params)
    return numero.quantize(SEIS_DECIMALES, rounding=ROUND_HALF_UP)


def normalizar_booleano(valor: Any, *, motivo: str, clave: str) -> bool:
    if not isinstance(valor, bool):
        raise DatoAsistenteInvalido(motivo, clave)
    return valor


def normalizar_modelo(valor: Any) -> str:
    if not isinstance(valor, str):
        raise DatoAsistenteInvalido(
            "precio_invalido", "asistente.precio_invalido", parametros={"maximo": format(MAX_PRECIO_USD_MILLON, "f")}
        )
    modelo = valor.strip()
    if (
        not modelo
        or len(modelo) > 120
        or any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in modelo)
    ):
        raise DatoAsistenteInvalido(
            "precio_invalido", "asistente.precio_invalido", parametros={"maximo": format(MAX_PRECIO_USD_MILLON, "f")}
        )
    return modelo


def normalizar_precios(valor: Any) -> list[dict]:
    if not isinstance(valor, list):
        raise DatoAsistenteInvalido(
            "precio_invalido", "asistente.precio_invalido", parametros={"maximo": format(MAX_PRECIO_USD_MILLON, "f")}
        )
    resultado = []
    vistos = set()
    for item in valor:
        if not isinstance(item, dict):
            raise DatoAsistenteInvalido(
                "precio_invalido",
                "asistente.precio_invalido",
                parametros={"maximo": format(MAX_PRECIO_USD_MILLON, "f")},
            )
        if set(item.keys()) != {"modelo", "entrada_usd_millon", "salida_usd_millon"}:
            raise DatoAsistenteInvalido(
                "precio_invalido",
                "asistente.precio_invalido",
                parametros={"maximo": format(MAX_PRECIO_USD_MILLON, "f")},
            )
        modelo = normalizar_modelo(item["modelo"])
        if modelo in vistos:
            raise DatoAsistenteInvalido(
                "precio_invalido",
                "asistente.precio_invalido",
                parametros={"maximo": format(MAX_PRECIO_USD_MILLON, "f")},
            )
        vistos.add(modelo)
        entrada = normalizar_decimal(
            item["entrada_usd_millon"],
            maximo=MAX_PRECIO_USD_MILLON,
            motivo="precio_invalido",
            clave="asistente.precio_invalido",
        )
        salida = normalizar_decimal(
            item["salida_usd_millon"],
            maximo=MAX_PRECIO_USD_MILLON,
            motivo="precio_invalido",
            clave="asistente.precio_invalido",
        )
        resultado.append(
            {
                "modelo": modelo,
                "entrada_usd_millon": entrada,
                "salida_usd_millon": salida,
            }
        )
    return sorted(resultado, key=lambda fila: fila["modelo"])


def normalizar_presupuesto_patch(datos: Any) -> dict:
    if not isinstance(datos, dict) or not datos:
        raise DatoAsistenteInvalido(
            "presupuesto_invalido", "asistente.presupuesto_campos_invalidos"
        )
    desconocidos = set(datos) - CAMPOS_PRESUPUESTO
    if desconocidos:
        raise DatoAsistenteInvalido(
            "presupuesto_invalido", "asistente.presupuesto_campos_invalidos"
        )
    normalizado: dict[str, Any] = {}
    if "presupuesto_mensual_tokens" in datos:
        normalizado["presupuesto_mensual_tokens"] = normalizar_entero(
            datos["presupuesto_mensual_tokens"],
            maximo=MAX_PRESUPUESTO_TOKENS,
            motivo="presupuesto_invalido",
            clave="asistente.presupuesto_invalido",
        )
    if "presupuesto_mensual_usd" in datos:
        normalizado["presupuesto_mensual_usd"] = normalizar_decimal(
            datos["presupuesto_mensual_usd"],
            maximo=MAX_PRESUPUESTO_USD,
            motivo="presupuesto_invalido",
            clave="asistente.presupuesto_invalido",
        )
    if "precios" in datos:
        normalizado["precios"] = normalizar_precios(datos["precios"])
    if "allowance_dinamica" in datos:
        normalizado["allowance_dinamica"] = normalizar_booleano(
            datos["allowance_dinamica"],
            motivo="presupuesto_invalido",
            clave="asistente.presupuesto_invalido",
        )
    if "presupuesto_duro" in datos:
        normalizado["presupuesto_duro"] = normalizar_booleano(
            datos["presupuesto_duro"],
            motivo="presupuesto_invalido",
            clave="asistente.presupuesto_invalido",
        )
    if "margen_dinamico_pct" in datos:
        normalizado["margen_dinamico_pct"] = normalizar_entero(
            datos["margen_dinamico_pct"],
            maximo=MAX_MARGEN_PCT,
            motivo="presupuesto_invalido",
            clave="asistente.margen_invalido",
        )
    if "delay_segundos" in datos:
        normalizado["delay_segundos"] = normalizar_entero(
            datos["delay_segundos"],
            maximo=MAX_DELAY_SEGUNDOS,
            motivo="presupuesto_invalido",
            clave="asistente.delay_invalido",
        )
    if "delay_umbral_solicitudes" in datos:
        normalizado["delay_umbral_solicitudes"] = normalizar_entero(
            datos["delay_umbral_solicitudes"],
            maximo=MAX_DELAY_UMBRAL,
            motivo="presupuesto_invalido",
            clave="asistente.umbral_invalido",
        )
    return normalizado


def normalizar_penalizacion(valor: Any, *, ahora: datetime) -> datetime | None:
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    if not isinstance(valor, str):
        raise DatoAsistenteInvalido("politica_invalida", "asistente.penalizacion_invalida")
    texto = valor.strip()
    try:
        momento = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DatoAsistenteInvalido(
            "politica_invalida", "asistente.penalizacion_invalida"
        ) from exc
    if momento.tzinfo is not None:
        momento = momento.astimezone(timezone.utc).replace(tzinfo=None)
    momento = momento.replace(microsecond=0)
    if momento > ahora + timedelta(days=MAX_PENALIZACION_DIAS):
        raise DatoAsistenteInvalido("politica_invalida", "asistente.penalizacion_invalida")
    return momento


def normalizar_politica_patch(datos: Any, *, ahora: datetime) -> dict:
    if not isinstance(datos, dict) or not datos:
        raise DatoAsistenteInvalido("politica_invalida", "asistente.politica_campos_invalidos")
    if set(datos) - CAMPOS_POLITICA:
        raise DatoAsistenteInvalido("politica_invalida", "asistente.politica_campos_invalidos")
    normalizado: dict[str, Any] = {}
    if "allowance_diaria" in datos:
        valor = datos["allowance_diaria"]
        if valor is None:
            normalizado["allowance_diaria"] = None
        else:
            normalizado["allowance_diaria"] = normalizar_entero(
                valor,
                maximo=MAX_ALLOWANCE_DIARIA,
                motivo="politica_invalida",
                clave="asistente.allowance_invalida",
                permitir_vacio=False,
            )
    if "delay_segundos" in datos:
        normalizado["delay_segundos"] = normalizar_entero(
            datos["delay_segundos"],
            maximo=MAX_DELAY_SEGUNDOS,
            motivo="politica_invalida",
            clave="asistente.delay_invalido",
        )
    if "penalizacion_hasta" in datos:
        normalizado["penalizacion_hasta"] = normalizar_penalizacion(
            datos["penalizacion_hasta"], ahora=ahora
        )
    return normalizado


def normalizar_formato(valor: Any) -> str:
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return "json"
    if not isinstance(valor, str):
        raise DatoAsistenteInvalido("formato_invalido", "asistente.formato_invalido")
    formato = valor.strip().lower()
    if formato not in {"json", "csv"}:
        raise DatoAsistenteInvalido("formato_invalido", "asistente.formato_invalido")
    return formato


def _normalizar_pagina(valor: Any, *, defecto: int, maximo: int | None, clave: str) -> int:
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return defecto
    if isinstance(valor, bool):
        raise DatoAsistenteInvalido("paginacion_invalida", clave)
    if isinstance(valor, int):
        numero = valor
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto.isascii() or not texto.isdigit():
            raise DatoAsistenteInvalido("paginacion_invalida", clave)
        numero = int(texto)
    else:
        raise DatoAsistenteInvalido("paginacion_invalida", clave)
    if numero < 1:
        raise DatoAsistenteInvalido("paginacion_invalida", clave)
    if maximo is not None and numero > maximo:
        raise DatoAsistenteInvalido("paginacion_invalida", clave)
    return numero


def normalizar_paginacion(
    pagina: Any, por_pagina: Any, *, max_por_pagina: int
) -> tuple[int, int]:
    numero_pagina = _normalizar_pagina(
        pagina, defecto=1, maximo=None, clave="asistente.paginacion_invalida"
    )
    if numero_pagina > MAX_PAGINA:
        raise DatoAsistenteInvalido(
            "paginacion_invalida", "asistente.paginacion_invalida"
        )
    tamano_pagina = _normalizar_pagina(
        por_pagina,
        defecto=25 if max_por_pagina == MAX_USUARIOS_POR_PAGINA else 100,
        maximo=max_por_pagina,
        clave="asistente.paginacion_invalida",
    )
    return numero_pagina, tamano_pagina


def normalizar_conjunto_id(valor: Any) -> int | None:
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    if isinstance(valor, bool):
        raise DatoAsistenteInvalido("filtro_invalido", "asistente.filtro_invalido")
    if isinstance(valor, int):
        numero = valor
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto.isascii() or not texto.isdigit():
            raise DatoAsistenteInvalido("filtro_invalido", "asistente.filtro_invalido")
        numero = int(texto)
    else:
        raise DatoAsistenteInvalido("filtro_invalido", "asistente.filtro_invalido")
    if numero < 1:
        raise DatoAsistenteInvalido("filtro_invalido", "asistente.filtro_invalido")
    return numero


def resolver_periodo(
    desde: str | None, hasta: str | None, *, hoy: date | None = None
) -> tuple[date, date]:
    referencia = hoy or utcnow().date()
    fin = _parsear_fecha(hasta, defecto=referencia)
    inicio = _parsear_fecha(desde, defecto=fin - timedelta(days=DIAS_POR_DEFECTO - 1))
    if inicio > fin:
        raise DatoAsistenteInvalido("periodo_invalido", "asistente.periodo_invalido")
    if (fin - inicio).days + 1 > MAX_RANGO_DIAS:
        raise DatoAsistenteInvalido(
            "periodo_invalido",
            "asistente.periodo_rango_invalido",
            parametros={"maximo": MAX_RANGO_DIAS},
        )
    return inicio, fin


def _parsear_fecha(valor: str | None, *, defecto: date) -> date:
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return defecto
    if not isinstance(valor, str):
        raise DatoAsistenteInvalido("periodo_invalido", "asistente.periodo_invalido")
    texto = valor.strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", texto):
        raise DatoAsistenteInvalido("periodo_invalido", "asistente.periodo_invalido")
    try:
        return date.fromisoformat(texto)
    except ValueError as exc:
        raise DatoAsistenteInvalido("periodo_invalido", "asistente.periodo_invalido") from exc


# --- Uso del proveedor, costo y proyección ---


def extraer_uso_respuesta(datos: Any) -> dict:
    """Extrae tokens de `usage` con nombres OpenAI (o alias input/output).

    Si `usage` falta o un campo no es un entero no negativo, el valor queda en
    0; nunca se estiman tokens a partir del texto. `tokens_total` usa el total
    informado por el proveedor y, si falta, la suma de entrada y salida.
    """
    vacio = {
        "tokens_entrada": 0,
        "tokens_salida": 0,
        "tokens_total": 0,
        "presente": False,
    }
    if not isinstance(datos, dict):
        return vacio
    usage = datos.get("usage")
    if not isinstance(usage, dict):
        return vacio

    def token(*nombres: str) -> int:
        for nombre in nombres:
            valor = usage.get(nombre)
            if isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0:
                return min(valor, MAX_TOKENS_PROVEEDOR)
        return 0

    entrada = token("prompt_tokens", "input_tokens")
    salida = token("completion_tokens", "output_tokens")
    total = token("total_tokens")
    if total == 0 and (entrada or salida):
        total = min(entrada + salida, MAX_TOKENS_PROVEEDOR)
    return {
        "tokens_entrada": entrada,
        "tokens_salida": salida,
        "tokens_total": total,
        "presente": True,
    }


def calcular_costo_usd(
    tokens_entrada: int,
    tokens_salida: int,
    entrada_usd_millon: Any,
    salida_usd_millon: Any,
) -> Decimal:
    """Costo estimado en USD: (tokens_entrada × precio_entrada +
    tokens_salida × precio_salida) / 1.000.000, redondeado a 6 decimales."""
    entrada = max(int(tokens_entrada or 0), 0)
    salida = max(int(tokens_salida or 0), 0)
    precio_entrada = max(_decimal(entrada_usd_millon or 0), Decimal("0"))
    precio_salida = max(_decimal(salida_usd_millon or 0), Decimal("0"))
    bruto = (
        Decimal(entrada) * precio_entrada + Decimal(salida) * precio_salida
    ) / UN_MILLON
    return cuantizar_usd(bruto)


def calcular_costo_modelo(
    modelo: str | None, uso: dict, precios: dict[str, dict[str, Decimal]] | None
) -> Decimal:
    precio = (precios or {}).get(modelo or "")
    if not precio:
        return cuantizar_usd(0)
    return calcular_costo_usd(
        uso.get("tokens_entrada", 0),
        uso.get("tokens_salida", 0),
        precio.get("entrada_usd_millon", 0),
        precio.get("salida_usd_millon", 0),
    )


def precios_por_modelo(
    db: Session, *, conjunto_id: int | None = None
) -> dict[str, dict[str, Decimal]]:
    """Precios efectivos: globales con override del conjunto si se indica."""
    precios = {
        fila.modelo: {
            "entrada_usd_millon": cuantizar_usd(fila.entrada_usd_millon),
            "salida_usd_millon": cuantizar_usd(fila.salida_usd_millon),
        }
        for fila in db.query(AsistentePrecio).all()
    }
    if conjunto_id is not None:
        for fila in (
            db.query(AsistentePrecioConjunto)
            .filter(AsistentePrecioConjunto.conjunto_id == conjunto_id)
            .all()
        ):
            precios[fila.modelo] = {
                "entrada_usd_millon": cuantizar_usd(fila.entrada_usd_millon),
                "salida_usd_millon": cuantizar_usd(fila.salida_usd_millon),
            }
    return precios


def proyectar_mes(valor: Any, ahora: datetime) -> Decimal:
    """Proyección lineal al cierre del mes UTC: valor_mes × días_mes / día_actual."""
    dias_mes = calendar.monthrange(ahora.year, ahora.month)[1]
    dia = max(ahora.day, 1)
    return _decimal(valor) * Decimal(dias_mes) / Decimal(dia)


def proyectar_tokens(valor: int, ahora: datetime) -> int:
    proyeccion = proyectar_mes(valor, ahora)
    return max(0, int(proyeccion.quantize(Decimal("1"), rounding=ROUND_HALF_UP)))


def proyectar_costo(valor: Any, ahora: datetime) -> Decimal:
    return cuantizar_usd(proyectar_mes(valor, ahora))


@dataclass(frozen=True)
class ContextoPresupuesto:
    ahora: datetime
    fecha_utc: str
    tokens_mes: int
    costo_mes: Decimal
    solicitudes_mes: int
    proyeccion_tokens: int
    proyeccion_costo_usd: Decimal
    dias_restantes_mes: int
    demanda_activa: int


def _inicio_mes(ahora: datetime) -> str:
    return ahora.replace(day=1).strftime("%Y-%m-%d")


def _inicio_mes_siguiente(ahora: datetime) -> str:
    if ahora.month == 12:
        return f"{ahora.year + 1:04d}-01-01"
    return f"{ahora.year:04d}-{ahora.month + 1:02d}-01"


def _alcance_eventos(
    consulta,
    *,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
):
    """Filtra eventos por origen de clave y, si aplica, por conjunto."""
    consulta = consulta.filter(AsistenteUsoEvento.clave_origen == clave_origen)
    if conjunto_id is not None:
        consulta = consulta.filter(AsistenteUsoEvento.conjunto_id == conjunto_id)
    return consulta


def construir_contexto(
    db: Session,
    *,
    config: Any = None,
    ahora: datetime | None = None,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
) -> ContextoPresupuesto:
    momento = ahora or utcnow()
    inicio = _inicio_mes(momento)
    siguiente = _inicio_mes_siguiente(momento)
    consulta_solicitudes = db.query(func.count(AsistenteUsoEvento.id)).filter(
        AsistenteUsoEvento.fecha_utc >= inicio,
        AsistenteUsoEvento.fecha_utc < siguiente,
        AsistenteUsoEvento.estado == "ok",
    )
    solicitudes_mes = (
        _alcance_eventos(
            consulta_solicitudes, conjunto_id=conjunto_id, clave_origen=clave_origen
        ).scalar()
        or 0
    )
    consulta_suma = db.query(
        func.coalesce(func.sum(AsistenteUsoEvento.tokens_total), 0),
        func.coalesce(func.sum(AsistenteUsoEvento.costo_usd), 0),
    ).filter(
        AsistenteUsoEvento.fecha_utc >= inicio,
        AsistenteUsoEvento.fecha_utc < siguiente,
    )
    fila = _alcance_eventos(
        consulta_suma, conjunto_id=conjunto_id, clave_origen=clave_origen
    ).one()
    tokens_mes = int(fila[0] or 0)
    costo_mes = cuantizar_usd(fila[1] or 0)
    fecha_hoy = momento.strftime("%Y-%m-%d")
    consulta_demanda = db.query(
        func.count(func.distinct(AsistenteUsoEvento.username_hash))
    ).filter(AsistenteUsoEvento.fecha_utc == fecha_hoy)
    demanda = (
        _alcance_eventos(
            consulta_demanda, conjunto_id=conjunto_id, clave_origen=clave_origen
        ).scalar()
        or 0
    )
    dias_mes = calendar.monthrange(momento.year, momento.month)[1]
    return ContextoPresupuesto(
        ahora=momento,
        fecha_utc=fecha_hoy,
        tokens_mes=tokens_mes,
        costo_mes=costo_mes,
        solicitudes_mes=int(solicitudes_mes),
        proyeccion_tokens=proyectar_tokens(tokens_mes, momento),
        proyeccion_costo_usd=proyectar_costo(costo_mes, momento),
        dias_restantes_mes=max(1, dias_mes - momento.day + 1),
        demanda_activa=max(1, int(demanda)),
    )


def motivos_presupuesto_agotado(
    config: AsistenteConfig | None, contexto: ContextoPresupuesto
) -> list[str]:
    if config is None:
        return []
    motivos = []
    tope_tokens = int(config.presupuesto_mensual_tokens or 0)
    tope_usd = cuantizar_usd(config.presupuesto_mensual_usd or 0)
    if tope_tokens > 0 and contexto.tokens_mes >= tope_tokens:
        motivos.append("tokens")
    if tope_usd > 0 and contexto.costo_mes >= tope_usd:
        motivos.append("usd")
    return motivos


# --- Allowance dinámica y límites por usuario ---


def calcular_allowance_dinamica(
    *,
    presupuesto_tokens: int,
    presupuesto_usd: Any,
    tokens_mes: int,
    costo_mes: Any,
    solicitudes_mes: int,
    proyeccion_tokens: int,
    proyeccion_costo_usd: Any,
    dias_restantes_mes: int,
    demanda_activa: int,
    margen_dinamico_pct: int,
) -> int | None:
    """Allowance diaria derivada del presupuesto mensual restante.

    Para cada tope configurado (tokens > 0 y/o USD > 0) con uso promedio
    positivo se calcula:

      promedio = uso_mes / solicitudes_ok_mes
      solicitudes_restantes = restante_mes / promedio
      factor_proyeccion = min(1, tope_mes / proyeccion_mes)
      cupo_diario = solicitudes_restantes × factor_proyeccion
                    / días_restantes_mes / demanda_activa

    Se toma el mínimo entre los topes candidatos, se aplica el margen
    `(100 - margen_dinamico_pct) / 100` y se trunca hacia abajo. Sin historial
    (`solicitudes_mes == 0`), sin tope o con promedio cero devuelve None: no se
    inventan solicitudes por llamada.
    """
    if solicitudes_mes <= 0 or dias_restantes_mes <= 0:
        return None
    demanda = max(int(demanda_activa or 0), 1)
    candidatos: list[Decimal] = []
    tope_tokens = int(presupuesto_tokens or 0)
    if tope_tokens > 0 and tokens_mes > 0:
        promedio_tokens = Decimal(tokens_mes) / Decimal(solicitudes_mes)
        if promedio_tokens > 0:
            restante = max(Decimal(tope_tokens) - Decimal(tokens_mes), Decimal("0"))
            solicitudes_restantes = restante / promedio_tokens
            factor = Decimal("1")
            if proyeccion_tokens > tope_tokens:
                factor = Decimal(tope_tokens) / Decimal(proyeccion_tokens)
            candidatos.append(
                solicitudes_restantes
                * factor
                / Decimal(dias_restantes_mes)
                / Decimal(demanda)
            )
    tope_usd = cuantizar_usd(presupuesto_usd or 0)
    costo_mes_dec = cuantizar_usd(costo_mes or 0)
    proyeccion_costo = cuantizar_usd(proyeccion_costo_usd or 0)
    if tope_usd > 0 and costo_mes_dec > 0:
        promedio_costo = costo_mes_dec / Decimal(solicitudes_mes)
        if promedio_costo > 0:
            restante = max(tope_usd - costo_mes_dec, Decimal("0"))
            solicitudes_restantes = restante / promedio_costo
            factor = Decimal("1")
            if proyeccion_costo > tope_usd:
                factor = tope_usd / proyeccion_costo
            candidatos.append(
                solicitudes_restantes
                * factor
                / Decimal(dias_restantes_mes)
                / Decimal(demanda)
            )
    if not candidatos:
        return None
    base = min(candidatos)
    margen = max(0, min(int(margen_dinamico_pct or 0), MAX_MARGEN_PCT))
    con_margen = base * Decimal(100 - margen) / Decimal(100)
    return max(0, int(con_margen))


def calcular_allowance_efectiva(
    config: AsistenteConfig | None,
    contexto: ContextoPresupuesto,
    allowance_override: int | None,
) -> int | None:
    """Allowance diaria del usuario: override y dinámica combinadas con mínimo.

    - Sin override ni dinámica: None (sin límite por usuario).
    - Solo override: el override (0 bloquea, NULL no limita).
    - Solo dinámica: la dinámica (puede ser None sin historial/presupuesto).
    - Ambos: min(override, dinámica); el override más bajo siempre manda.
    """
    dinamica = None
    if config is not None and bool(config.allowance_dinamica):
        dinamica = calcular_allowance_dinamica(
            presupuesto_tokens=int(config.presupuesto_mensual_tokens or 0),
            presupuesto_usd=config.presupuesto_mensual_usd or 0,
            tokens_mes=contexto.tokens_mes,
            costo_mes=contexto.costo_mes,
            solicitudes_mes=contexto.solicitudes_mes,
            proyeccion_tokens=contexto.proyeccion_tokens,
            proyeccion_costo_usd=contexto.proyeccion_costo_usd,
            dias_restantes_mes=contexto.dias_restantes_mes,
            demanda_activa=contexto.demanda_activa,
            margen_dinamico_pct=int(config.margen_dinamico_pct or 0),
        )
    if allowance_override is None:
        return dinamica
    if dinamica is None:
        return allowance_override
    return min(allowance_override, dinamica)


def segundos_hasta_medianoche(ahora: datetime) -> int:
    siguiente = (ahora + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return max(1, int(math.ceil((siguiente - ahora).total_seconds())))


def segundos_hasta_inicio_mes(ahora: datetime) -> int:
    if ahora.month == 12:
        primero = datetime(ahora.year + 1, 1, 1)
    else:
        primero = datetime(ahora.year, ahora.month + 1, 1)
    return max(1, int(math.ceil((primero - ahora).total_seconds())))


@dataclass(frozen=True)
class DecisionLimite:
    permitido: bool
    estado_evento: str = ""
    motivo: str = ""
    retry_after: int | None = None
    clave_mensaje: str = ""
    parametros: dict = field(default_factory=dict)


def evaluar_limites(
    *,
    ahora: datetime,
    allowance_efectiva: int | None,
    penalizacion_hasta: datetime | None,
    delay_segundos_usuario: int,
    solicitudes_ok_hoy: int,
    intentos_hoy: int,
    delay_umbral_solicitudes: int,
    delay_segundos_global: int,
    presupuesto_duro: bool,
    presupuesto_agotado: bool,
) -> DecisionLimite:
    """Decide si una solicitud pasa, o con qué 429 y evento debe rechazarse.

    Orden: penalización vigente → delay del usuario → presupuesto duro agotado
    → umbral suave diario → allowance diaria agotada. Nunca duerme al worker:
    cada bloqueo devuelve `Retry-After` en segundos y el evento correspondiente.
    """
    if penalizacion_hasta is not None and penalizacion_hasta > ahora:
        retry = max(1, int(math.ceil((penalizacion_hasta - ahora).total_seconds())))
        return DecisionLimite(
            False,
            "demorada",
            "penalizacion",
            retry,
            "asistente.penalizado",
            {"segundos": retry},
        )
    if int(delay_segundos_usuario or 0) > 0:
        retry = int(delay_segundos_usuario)
        return DecisionLimite(
            False,
            "demorada",
            "demora",
            retry,
            "asistente.demora",
            {"segundos": retry},
        )
    if presupuesto_duro and presupuesto_agotado:
        retry = segundos_hasta_inicio_mes(ahora)
        return DecisionLimite(
            False,
            "rechazada",
            "presupuesto_agotado",
            retry,
            "asistente.presupuesto_agotado",
            {},
        )
    umbral = int(delay_umbral_solicitudes or 0)
    if umbral > 0 and int(intentos_hoy or 0) >= umbral:
        retry = int(delay_segundos_global or 0) or segundos_hasta_medianoche(ahora)
        return DecisionLimite(
            False,
            "demorada",
            "umbral",
            retry,
            "asistente.umbral_alcanzado",
            {"segundos": retry},
        )
    if allowance_efectiva is not None and int(solicitudes_ok_hoy or 0) >= allowance_efectiva:
        retry = segundos_hasta_medianoche(ahora)
        return DecisionLimite(
            False,
            "rechazada",
            "allowance_agotada",
            retry,
            "asistente.allowance_agotada",
            {},
        )
    return DecisionLimite(True)


def contar_eventos_usuario(
    db: Session,
    username: str,
    fecha_utc: str,
    *,
    estados: tuple[str, ...],
    conjunto_id: int | None = None,
    clave_origen: str | None = None,
) -> int:
    if not username or not estados:
        return 0
    consulta = db.query(func.count(AsistenteUsoEvento.id)).filter(
        AsistenteUsoEvento.username == username,
        AsistenteUsoEvento.fecha_utc == fecha_utc,
        AsistenteUsoEvento.estado.in_(estados),
    )
    if clave_origen is not None:
        consulta = consulta.filter(AsistenteUsoEvento.clave_origen == clave_origen)
    if conjunto_id is not None:
        consulta = consulta.filter(AsistenteUsoEvento.conjunto_id == conjunto_id)
    return int(consulta.scalar() or 0)


def _normalizar_username(valor: Any) -> str:
    return str(valor or "").strip().lower()


def _usernames_ambiguos(db: Session, usernames: set[str]) -> set[str]:
    """Usernames que identifican más de una cuenta; no admiten fallback legado.

    No se agrupa por `User.username` (cifrado no determinista): se filtra por
    `username_hash` con el comparador PII y se cuentan los nombres descifrados.
    """
    normalizados = {
        _normalizar_username(username)
        for username in usernames
        if _normalizar_username(username)
    }
    if not normalizados:
        return set()
    conteos: dict[str, int] = {}
    filas = (
        db.query(User.username, User.username_hash)
        .filter(User.username.in_(normalizados))
        .all()
    )
    for nombre, _hash in filas:
        clave = _normalizar_username(nombre)
        conteos[clave] = conteos.get(clave, 0) + 1
    return {nombre for nombre, conteo in conteos.items() if conteo > 1}


def _username_es_unico(db: Session, username: str) -> bool:
    """True si ninguna otra cuenta comparte el username (evita cruzar conjuntos)."""
    if not username:
        return True
    return not _usernames_ambiguos(db, {username})


def obtener_politica(
    db: Session, username: str, *, user_id: int | None = None
) -> AsistenteUsuarioPolitica | None:
    username_clave = _normalizar_username(username)
    if not username_clave and user_id is None:
        return None
    legada: AsistenteUsuarioPolitica | None = None
    if username_clave and _username_es_unico(db, username_clave):
        legada = (
            db.query(AsistenteUsuarioPolitica)
            .filter(
                AsistenteUsuarioPolitica.username == username_clave,
                AsistenteUsuarioPolitica.user_id.is_(None),
            )
            .first()
        )
    if user_id is not None:
        fila = (
            db.query(AsistenteUsuarioPolitica)
            .filter(AsistenteUsuarioPolitica.user_id == user_id)
            .first()
        )
        if fila is not None:
            return fila
        # La política legada solo aplica si el username no es ambiguo entre
        # cuentas; nunca se usa la de otro homónimo de conjunto distinto.
        return legada
    if legada is not None:
        return legada
    filas = (
        db.query(AsistenteUsuarioPolitica)
        .filter(AsistenteUsuarioPolitica.username == username_clave)
        .limit(2)
        .all()
    )
    return filas[0] if len(filas) == 1 else None


# --- Registro de eventos y auditoría ---


def _entero_no_negativo(valor: Any) -> int:
    try:
        return max(int(valor or 0), 0)
    except (TypeError, ValueError):
        return 0


def registrar_evento_uso(
    *,
    username: str,
    rol: str = "",
    user_id: int | None = None,
    conjunto_id: int | None = None,
    conjunto: str | None = None,
    modelo: str | None = None,
    tokens_entrada: int = 0,
    tokens_salida: int = 0,
    tokens_total: int | None = None,
    costo_usd: Any = 0,
    estado: str = "ok",
    latencia_ms: int = 0,
    demorada: bool = False,
    allowance_efectiva: int | None = None,
    retry_after: int | None = None,
    motivo: str = "",
    fecha_utc: str | None = None,
    ahora: datetime | None = None,
    clave_origen: str = "plataforma",
) -> bool:
    """Guarda un evento de uso en una sesión corta propia.

    La firma no admite pregunta, respuesta, fotos ni otro contenido privado.
    Nunca lanza por un fallo de almacenamiento: registra una advertencia y
    devuelve False para no enmascarar la respuesta original del asistente.
    """
    momento = ahora or utcnow()
    fecha = fecha_utc or momento.strftime("%Y-%m-%d")
    entrada = _entero_no_negativo(tokens_entrada)
    salida = _entero_no_negativo(tokens_salida)
    total = entrada + salida if tokens_total is None else _entero_no_negativo(tokens_total)
    if estado not in ESTADOS_EVENTO:
        estado = "error"
    evento = AsistenteUsoEvento(
        created_at=momento,
        fecha_utc=fecha,
        username=(username or "").strip()[:50],
        user_id=user_id,
        rol=(rol or "").strip()[:20],
        conjunto_id=conjunto_id,
        conjunto=(conjunto or "").strip()[:120] or None,
        modelo=(modelo or "").strip()[:120] or None,
        tokens_entrada=entrada,
        tokens_salida=salida,
        tokens_total=total,
        costo_usd=cuantizar_usd(costo_usd or 0),
        estado=estado,
        latencia_ms=_entero_no_negativo(latencia_ms),
        demorada=bool(demorada or estado == "demorada"),
        allowance_efectiva=(
            int(allowance_efectiva) if allowance_efectiva is not None else None
        ),
        retry_after=int(retry_after) if retry_after is not None else None,
        motivo=(motivo or "").strip()[:40],
        clave_origen=clave_origen if clave_origen in CLAVES_ORIGEN else "plataforma",
    )
    try:
        with SessionLocal() as db_evento:
            db_evento.add(evento)
            db_evento.commit()
        return True
    except SQLAlchemyError as exc:
        log.warning("asistente_evento_no_guardado tipo=%s", type(exc).__name__)
        return False


def _agregar_auditoria(
    db: Session,
    *,
    actor: User | str | None,
    accion: str,
    entidad: str,
    detalle: Any,
    ahora: datetime | None = None,
    conjunto_id: int | None = None,
) -> tuple[str, str]:
    username = getattr(actor, "username", None) or str(actor or "") or "sistema"
    actor_id = getattr(actor, "id", None)
    texto = (
        detalle
        if isinstance(detalle, str)
        else json.dumps(detalle, ensure_ascii=False, sort_keys=True, default=str)
    )
    db.add(
        AsistenteAuditoria(
            created_at=ahora or utcnow(),
            actor=username[:50],
            actor_id=actor_id,
            accion=accion[:60],
            entidad=entidad[:120],
            detalle=texto or "",
            conjunto_id=conjunto_id,
        )
    )
    return username[:50], texto


# --- Presupuesto y políticas: lectura, serialización y cambios ---


def _config_actual(db: Session) -> AsistenteConfig | None:
    return db.get(AsistenteConfig, ID_CONFIG)


def _precios_con_origen(db: Session, conjunto_id: int) -> list[dict]:
    """Precios efectivos del conjunto con origen y fallback global."""
    globales = {
        fila.modelo: fila
        for fila in db.query(AsistentePrecio).order_by(AsistentePrecio.modelo).all()
    }
    propios = {
        fila.modelo: fila
        for fila in db.query(AsistentePrecioConjunto)
        .filter(AsistentePrecioConjunto.conjunto_id == conjunto_id)
        .all()
    }
    resultado = []
    for modelo in sorted(set(globales) | set(propios)):
        global_fila = globales.get(modelo)
        propia = propios.get(modelo)
        vigente = propia if propia is not None else global_fila
        resultado.append(
            {
                "modelo": modelo,
                "entrada_usd_millon": formatear_usd(
                    vigente.entrada_usd_millon if vigente is not None else 0
                ),
                "salida_usd_millon": formatear_usd(
                    vigente.salida_usd_millon if vigente is not None else 0
                ),
                "origen": "propio" if propia is not None else "plataforma",
                "entrada_global_usd_millon": (
                    formatear_usd(global_fila.entrada_usd_millon)
                    if global_fila is not None
                    else None
                ),
                "salida_global_usd_millon": (
                    formatear_usd(global_fila.salida_usd_millon)
                    if global_fila is not None
                    else None
                ),
            }
        )
    return resultado


def serializar_presupuesto(
    db: Session,
    config: Any = None,
    *,
    contexto: ContextoPresupuesto | None = None,
    ahora: datetime | None = None,
    conjunto_id: int | None = None,
    clave_origen: str | None = None,
) -> dict:
    momento = ahora or utcnow()
    origen = clave_origen or ("propia" if conjunto_id is not None else "plataforma")
    contexto_actual = contexto or construir_contexto(
        db,
        config=config,
        ahora=momento,
        conjunto_id=conjunto_id,
        clave_origen=origen,
    )
    tope_tokens = int(getattr(config, "presupuesto_mensual_tokens", 0) or 0)
    tope_usd = cuantizar_usd(getattr(config, "presupuesto_mensual_usd", 0) or 0)
    restante_tokens = (
        None if tope_tokens == 0 else max(tope_tokens - contexto_actual.tokens_mes, 0)
    )
    restante_usd = (
        None
        if tope_usd == 0
        else formatear_usd(max(tope_usd - contexto_actual.costo_mes, Decimal("0")))
    )
    if conjunto_id is None:
        precios = _precios_como_lista(db)
    else:
        precios = _precios_con_origen(db, conjunto_id)
    return {
        "mensual_tokens": tope_tokens,
        "mensual_costo_usd": formatear_usd(tope_usd),
        "tokens_mes": contexto_actual.tokens_mes,
        "costo_usd_mes": formatear_usd(contexto_actual.costo_mes),
        "restante_tokens": restante_tokens,
        "restante_costo_usd": restante_usd,
        "proyeccion_tokens": contexto_actual.proyeccion_tokens,
        "proyeccion_costo_usd": formatear_usd(contexto_actual.proyeccion_costo_usd),
        "allowance_dinamica": bool(getattr(config, "allowance_dinamica", False)),
        "margen_dinamico_pct": int(getattr(config, "margen_dinamico_pct", 0) or 0),
        "presupuesto_duro": bool(getattr(config, "presupuesto_duro", False)),
        "delay_umbral_solicitudes": int(
            getattr(config, "delay_umbral_solicitudes", 0) or 0
        ),
        "delay_segundos": int(getattr(config, "delay_segundos", 0) or 0),
        "precios": precios,
    }


def _precios_como_lista(db: Session) -> list[dict]:
    return [
        {
            "modelo": fila.modelo,
            "entrada_usd_millon": formatear_usd(fila.entrada_usd_millon),
            "salida_usd_millon": formatear_usd(fila.salida_usd_millon),
        }
        for fila in db.query(AsistentePrecio).order_by(AsistentePrecio.modelo).all()
    ]


def actualizar_presupuesto(
    db: Session,
    datos: Any,
    *,
    actor: User | str,
    ahora: datetime | None = None,
) -> dict:
    """Valida, aplica y audita un PATCH de presupuesto/precios/límites globales."""
    momento = ahora or utcnow()
    normalizado = normalizar_presupuesto_patch(datos)
    config = _config_actual(db)
    config_nueva = config is None
    if config is None:
        config = AsistenteConfig(id=ID_CONFIG)
    cambios: dict[str, dict] = {}
    for campo in (
        "presupuesto_mensual_tokens",
        "presupuesto_mensual_usd",
        "allowance_dinamica",
        "margen_dinamico_pct",
        "delay_umbral_solicitudes",
        "delay_segundos",
        "presupuesto_duro",
    ):
        if campo not in normalizado:
            continue
        nuevo = normalizado[campo]
        anterior = getattr(config, campo)
        if campo == "presupuesto_mensual_usd":
            anterior_cmp = cuantizar_usd(anterior or 0)
            nuevo_cmp = cuantizar_usd(nuevo)
            distinto = anterior_cmp != nuevo_cmp
            anterior_valor = formatear_usd(anterior_cmp)
            nuevo_valor = formatear_usd(nuevo_cmp)
        elif isinstance(nuevo, bool):
            distinto = bool(anterior) != nuevo
            anterior_valor = bool(anterior)
            nuevo_valor = nuevo
        else:
            anterior_valor = int(anterior or 0)
            nuevo_valor = int(nuevo)
            distinto = anterior_valor != nuevo_valor
        if distinto:
            cambios[campo] = {"anterior": anterior_valor, "nuevo": nuevo_valor}
            setattr(config, campo, nuevo)
    if "precios" in normalizado:
        anteriores = _precios_como_lista(db)
        nuevos = [
            {
                "modelo": fila["modelo"],
                "entrada_usd_millon": formatear_usd(fila["entrada_usd_millon"]),
                "salida_usd_millon": formatear_usd(fila["salida_usd_millon"]),
            }
            for fila in normalizado["precios"]
        ]
        if anteriores != nuevos:
            cambios["precios"] = {"anterior": anteriores, "nuevo": nuevos}
            autor = (getattr(actor, "username", None) or str(actor or ""))[:50]
            existentes = {
                fila.modelo: fila for fila in db.query(AsistentePrecio).all()
            }
            modelos_nuevos = {
                fila["modelo"]: fila for fila in normalizado["precios"]
            }
            for modelo, fila_existente in existentes.items():
                if modelo not in modelos_nuevos:
                    db.delete(fila_existente)
            for modelo, fila in modelos_nuevos.items():
                actual = existentes.get(modelo)
                if actual is None:
                    db.add(
                        AsistentePrecio(
                            modelo=modelo,
                            entrada_usd_millon=fila["entrada_usd_millon"],
                            salida_usd_millon=fila["salida_usd_millon"],
                            actualizado_por=autor,
                            actualizado_at=momento,
                        )
                    )
                else:
                    actual.entrada_usd_millon = fila["entrada_usd_millon"]
                    actual.salida_usd_millon = fila["salida_usd_millon"]
                    actual.actualizado_por = autor
                    actual.actualizado_at = momento
            # Upsert/borrado incremental dentro de la misma transacción: los
            # lectores concurrentes ven el estado anterior o el definitivo,
            # nunca una tabla vacía a medio reemplazo.
            db.flush()
    if cambios:
        if config_nueva:
            db.add(config)
        config.actualizado_por = (getattr(actor, "username", None) or str(actor or ""))[:50]
        config.actualizado_at = momento
        username, texto = _agregar_auditoria(
            db,
            actor=actor,
            accion="presupuesto_actualizado",
            entidad="asistente_config",
            detalle={"cambios": cambios},
            ahora=momento,
        )
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise DatoAsistenteInvalido(
                "configuracion_invalida", "asistente.config_conflicto", status_code=409
            ) from exc
        except SQLAlchemyError:
            db.rollback()
            raise
        log.info(
            "asistente_presupuesto_actualizado por=%s campos=%s",
            username,
            ",".join(sorted(cambios)),
        )
        log.info("asistente_auditoria accion=presupuesto_actualizado por=%s detalle=%s", username, texto)
    return serializar_presupuesto(db, config, ahora=momento)


def _serializar_penalizacion(valor: datetime | None) -> str | None:
    return formatear_iso_utc(valor) if valor is not None else None


def _entrada_usuario(
    *,
    username: str,
    user: User | None,
    conjunto_nombre: str,
    agregado: tuple,
    ultimo_evento: AsistenteUsoEvento | None,
    politica: AsistenteUsuarioPolitica | None,
    config: Any,
    contexto: ContextoPresupuesto,
    exponer_politicas: bool = True,
) -> dict:
    solicitudes, tokens_total, costo, demoradas, rechazadas = agregado
    rol = (ultimo_evento.rol if ultimo_evento is not None else "") or (
        user.role if user is not None else ""
    )
    conjunto = (
        (ultimo_evento.conjunto if ultimo_evento is not None else None)
        or conjunto_nombre
        or ""
    )
    nombre = ""
    if user is not None:
        nombre = f"{user.nombres or ''} {user.apellidos or ''}".strip()
    entrada = {
        "username": username,
        "nombre": nombre,
        "rol": rol,
        "conjunto": conjunto,
        "solicitudes": int(solicitudes or 0),
        "tokens_total": int(tokens_total or 0),
        "costo_usd": formatear_usd(costo or 0),
    }
    if exponer_politicas:
        override = (
            int(politica.allowance_diaria)
            if politica is not None and politica.allowance_diaria is not None
            else None
        )
        entrada.update(
            {
                "allowance_diaria": override,
                "allowance_efectiva": calcular_allowance_efectiva(
                    config, contexto, override
                ),
                "delay_segundos": (
                    int(politica.delay_segundos or 0) if politica is not None else 0
                ),
                "penalizacion_hasta": _serializar_penalizacion(
                    politica.penalizacion_hasta if politica is not None else None
                ),
            }
        )
    entrada.update(
        {
            "demoradas": int(demoradas or 0),
            "rechazadas": int(rechazadas or 0),
        }
    )
    return entrada


def _usuarios_para_eventos(
    db: Session,
    eventos: dict[str, AsistenteUsoEvento | None],
    *,
    conjunto_id: int | None = None,
    user_id: int | None = None,
) -> dict[str, User | None]:
    """Resuelve la cuenta de cada evento por user_id y conjunto_id.

    Nunca elige el primer User global por username: en un alcance por conjunto
    solo acepta cuentas de ese conjunto y, sin alcance, solo una coincidencia
    única cuando el evento no trae cuenta ni conjunto.
    """
    resultado: dict[str, User | None] = {}
    if user_id is not None:
        cuenta = db.get(User, int(user_id))
        if cuenta is not None and (
            conjunto_id is None or cuenta.conjunto_id == conjunto_id
        ):
            norm_cuenta = _normalizar_username(cuenta.username)
            for username in eventos:
                if _normalizar_username(username) == norm_cuenta:
                    resultado[username] = cuenta
                    break
    ids = {
        int(evento.user_id)
        for evento in eventos.values()
        if evento is not None and evento.user_id is not None
    }
    por_id: dict[int, User] = {}
    if ids:
        for cuenta in db.query(User).filter(User.id.in_(ids)).all():
            if conjunto_id is not None and cuenta.conjunto_id != conjunto_id:
                continue
            por_id[cuenta.id] = cuenta
    pendientes: dict[str, AsistenteUsoEvento | None] = {}
    for username, evento in eventos.items():
        if username in resultado:
            continue
        if evento is not None and evento.user_id is not None:
            cuenta = por_id.get(int(evento.user_id))
            if cuenta is not None and (
                evento.conjunto_id is None
                or cuenta.conjunto_id == evento.conjunto_id
            ):
                resultado[username] = cuenta
                continue
        pendientes[username] = evento
    if pendientes:
        objetivo_conjunto = (
            int(conjunto_id) if conjunto_id is not None else None
        )
        por_conjunto_username: dict[tuple[int, str], list[User]] = {}
        normalizados = {
            username: _normalizar_username(username) for username in pendientes
        }
        usernames_pendientes = {
            valor for valor in normalizados.values() if valor
        }
        if objetivo_conjunto is not None:
            # `users` tiene índice único (conjunto_id, username_hash): dentro de
            # un mismo conjunto no hay homónimos; la ambigüedad solo existe al
            # resolver sin conjunto y se devuelve None.
            conjuntos_objetivo = {objetivo_conjunto}
        else:
            conjuntos_objetivo = {
                int(evento.conjunto_id)
                for evento in pendientes.values()
                if evento is not None and evento.conjunto_id is not None
            }
        if conjuntos_objetivo and usernames_pendientes:
            for cuenta in (
                db.query(User)
                .filter(
                    User.username.in_(usernames_pendientes),
                    User.conjunto_id.in_(conjuntos_objetivo),
                )
                .order_by(User.id)
                .all()
            ):
                norm_cuenta = _normalizar_username(cuenta.username)
                por_conjunto_username.setdefault(
                    (cuenta.conjunto_id, norm_cuenta), []
                ).append(cuenta)
        por_username: dict[str, list[User]] = {}
        sin_conjunto = {
            _normalizar_username(username)
            for username, evento in pendientes.items()
            if objetivo_conjunto is None
            and (evento is None or evento.conjunto_id is None)
            and _normalizar_username(username)
        }
        if sin_conjunto:
            for cuenta in (
                db.query(User)
                .filter(User.username.in_(sin_conjunto))
                .order_by(User.id)
                .all()
            ):
                por_username.setdefault(
                    _normalizar_username(cuenta.username), []
                ).append(cuenta)
        for username, evento in pendientes.items():
            norm_username = normalizados[username]
            objetivo = objetivo_conjunto
            if (
                objetivo is None
                and evento is not None
                and evento.conjunto_id is not None
            ):
                objetivo = int(evento.conjunto_id)
            if objetivo is not None:
                candidatas = por_conjunto_username.get(
                    (objetivo, norm_username), []
                )
                cuenta = candidatas[0] if len(candidatas) == 1 else None
            else:
                candidatas = por_username.get(norm_username, [])
                cuenta = candidatas[0] if len(candidatas) == 1 else None
            resultado[username] = cuenta
    for username in eventos:
        resultado.setdefault(username, None)
    return resultado


def _politicas_para_usuarios(
    db: Session,
    usuarios: dict[str, User | None],
) -> dict[str, AsistenteUsuarioPolitica | None]:
    """Asocia la política exacta por user_id y el fallback legado por username."""
    ids = {cuenta.id for cuenta in usuarios.values() if cuenta is not None}
    por_user_id: dict[int, AsistenteUsuarioPolitica] = {}
    if ids:
        for fila in (
            db.query(AsistenteUsuarioPolitica)
            .filter(AsistenteUsuarioPolitica.user_id.in_(ids))
            .all()
        ):
            por_user_id[fila.user_id] = fila
    legacy: dict[str, AsistenteUsuarioPolitica] = {}
    usernames = {
        username
        for username in usuarios
        if _normalizar_username(username)
    }
    ambiguos = _usernames_ambiguos(db, usernames)
    if usernames:
        # Las filas legadas sin user_id solo son seguras cuando el username
        # identifica una única cuenta; con homónimos no se aplican a ninguna.
        legados_utiles = usernames - ambiguos
        if legados_utiles:
            for fila in (
                db.query(AsistenteUsuarioPolitica)
                .filter(
                    AsistenteUsuarioPolitica.username.in_(legados_utiles),
                    AsistenteUsuarioPolitica.user_id.is_(None),
                )
                .all()
            ):
                legacy[_normalizar_username(fila.username)] = fila
    resultado: dict[str, AsistenteUsuarioPolitica | None] = {}
    for username, cuenta in usuarios.items():
        fila = por_user_id.get(cuenta.id) if cuenta is not None else None
        clave = _normalizar_username(username)
        if fila is None and clave not in ambiguos:
            fila = legacy.get(clave)
        resultado[username] = fila
    return resultado


def _nombres_conjuntos_usuarios(
    db: Session, usuarios: dict[str, User | None]
) -> dict[int, str]:
    ids = {
        cuenta.conjunto_id
        for cuenta in usuarios.values()
        if cuenta is not None and cuenta.conjunto_id is not None
    }
    if not ids:
        return {}
    return {
        fila.id: fila.name or ""
        for fila in db.query(Conjunto).filter(Conjunto.id.in_(ids)).all()
    }


def _agregados_uso(
    db: Session,
    inicio: date,
    fin: date,
    *,
    solo: set[str] | None = None,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
    limite: int | None = None,
) -> list[tuple]:
    """Agrega por username_hash y toma el username del evento más reciente.

    No se usa MAX(username): sobre texto cifrado el orden lexicográfico no
    representa al usuario y puede devolver un token distinto tras una
    rotación. Con `limite` ordena y recorta en SQL antes de descifrar.
    """
    col_solicitudes = func.count(AsistenteUsoEvento.id)
    col_tokens = func.coalesce(func.sum(AsistenteUsoEvento.tokens_total), 0)
    consulta = db.query(
        AsistenteUsoEvento.username_hash,
        func.max(AsistenteUsoEvento.id),
        col_solicitudes,
        col_tokens,
        func.coalesce(func.sum(AsistenteUsoEvento.costo_usd), 0),
        func.coalesce(
            func.sum(case((AsistenteUsoEvento.estado == "demorada", 1), else_=0)), 0
        ),
        func.coalesce(
            func.sum(case((AsistenteUsoEvento.estado == "rechazada", 1), else_=0)), 0
        ),
    ).filter(
        AsistenteUsoEvento.fecha_utc >= inicio.isoformat(),
        AsistenteUsoEvento.fecha_utc <= fin.isoformat(),
    )
    consulta = _alcance_eventos(
        consulta, conjunto_id=conjunto_id, clave_origen=clave_origen
    )
    if solo is not None:
        if not solo:
            return []
        consulta = consulta.filter(AsistenteUsoEvento.username.in_(solo))
    consulta = consulta.group_by(AsistenteUsoEvento.username_hash)
    if limite is not None and limite > 0:
        consulta = consulta.order_by(
            col_tokens.desc(),
            col_solicitudes.desc(),
            AsistenteUsoEvento.username_hash.asc(),
        ).limit(int(limite))
    filas = consulta.all()
    ids = [fila[1] for fila in filas]
    if not ids:
        return []
    eventos = {}
    # Se consulta por lotes para no superar el límite de parámetros ligados.
    for inicio_lote in range(0, len(ids), 500):
        lote = ids[inicio_lote : inicio_lote + 500]
        for fila in (
            db.query(AsistenteUsoEvento.id, AsistenteUsoEvento.username)
            .filter(AsistenteUsoEvento.id.in_(lote))
            .all()
        ):
            eventos[fila[0]] = fila[1]
    resultado = []
    for fila in filas:
        username = eventos.get(fila[1])
        if not username:
            log.warning(
                "asistente_uso_sin_username username_hash=%s", fila[0]
            )
        resultado.append(
            (username or "", fila[2], fila[3], fila[4], fila[5], fila[6])
        )
    return resultado


def _agregados_por_username(
    db: Session,
    inicio: date,
    fin: date,
    *,
    solo: set[str] | None = None,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
) -> dict[str, tuple]:
    return {
        username: (solicitudes, tokens, costo, demoradas, rechazadas)
        for username, solicitudes, tokens, costo, demoradas, rechazadas in _agregados_uso(
            db,
            inicio,
            fin,
            solo=solo,
            conjunto_id=conjunto_id,
            clave_origen=clave_origen,
        )
        if username
    }


def _ultimos_eventos(
    db: Session,
    inicio: date,
    fin: date,
    *,
    solo: set[str] | None = None,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
) -> dict[str, AsistenteUsoEvento]:
    subconsulta = (
        db.query(
            AsistenteUsoEvento.username_hash.label("username_hash"),
            func.max(AsistenteUsoEvento.id).label("ultimo_id"),
        )
        .filter(
            AsistenteUsoEvento.fecha_utc >= inicio.isoformat(),
            AsistenteUsoEvento.fecha_utc <= fin.isoformat(),
        )
    )
    subconsulta = _alcance_eventos(
        subconsulta, conjunto_id=conjunto_id, clave_origen=clave_origen
    )
    if solo is not None:
        if not solo:
            return {}
        subconsulta = subconsulta.filter(AsistenteUsoEvento.username.in_(solo))
    subconsulta = subconsulta.group_by(AsistenteUsoEvento.username_hash).subquery()
    filas = (
        db.query(AsistenteUsoEvento)
        .join(subconsulta, AsistenteUsoEvento.id == subconsulta.c.ultimo_id)
        .all()
    )
    return {evento.username: evento for evento in filas}


def _config_para_alcance(db: Session, conjunto_id: int | None) -> Any:
    if conjunto_id is None:
        return _config_actual(db)
    return (
        db.query(AsistenteConfigConjunto)
        .filter(AsistenteConfigConjunto.conjunto_id == conjunto_id)
        .first()
    )


def _entradas_usuarios(
    db: Session,
    inicio: date,
    fin: date,
    *,
    ahora: datetime | None = None,
    solo: set[str] | None = None,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
    user_id: int | None = None,
    exponer_politicas: bool | None = None,
) -> list[dict]:
    momento = ahora or utcnow()
    config = _config_para_alcance(db, conjunto_id)
    contexto = construir_contexto(
        db,
        config=config,
        ahora=momento,
        conjunto_id=conjunto_id,
        clave_origen=clave_origen,
    )
    agregados = _agregados_por_username(
        db,
        inicio,
        fin,
        solo=solo,
        conjunto_id=conjunto_id,
        clave_origen=clave_origen,
    )
    ultimos = _ultimos_eventos(
        db,
        inicio,
        fin,
        solo=solo,
        conjunto_id=conjunto_id,
        clave_origen=clave_origen,
    )
    if solo is None:
        consulta_usuarios = db.query(User.username).filter(
            User.role != "superadmin"
        )
        if user_id is not None:
            consulta_usuarios = consulta_usuarios.filter(User.id == int(user_id))
        if conjunto_id is not None:
            consulta_usuarios = consulta_usuarios.filter(
                User.conjunto_id == conjunto_id
            )
        candidatos = {fila[0] for fila in consulta_usuarios.all()} | set(
            agregados
        )
    else:
        candidatos = set(solo)
    eventos = {username: ultimos.get(username) for username in candidatos}
    usuarios = _usuarios_para_eventos(
        db,
        eventos,
        conjunto_id=conjunto_id,
        user_id=user_id,
    )
    if exponer_politicas is None:
        exponer_politicas = conjunto_id is None
    politicas = (
        _politicas_para_usuarios(db, usuarios) if exponer_politicas else {}
    )
    conjuntos = _nombres_conjuntos_usuarios(db, usuarios)
    entradas = []
    for username in candidatos:
        usuario = usuarios.get(username)
        conjunto_nombre = ""
        if usuario is not None and usuario.conjunto_id is not None:
            conjunto_nombre = conjuntos.get(usuario.conjunto_id, "")
        entradas.append(
            _entrada_usuario(
                username=username,
                user=usuario,
                conjunto_nombre=conjunto_nombre,
                agregado=agregados.get(username, (0, 0, 0, 0, 0)),
                ultimo_evento=eventos.get(username),
                politica=politicas.get(username),
                config=config,
                contexto=contexto,
                exponer_politicas=exponer_politicas,
            )
        )
    return entradas


_CTE_USUARIOS = """
WITH agg AS (
    SELECT username_hash,
           COUNT(*) AS solicitudes,
           COALESCE(SUM(tokens_total), 0) AS tokens_total,
           COALESCE(SUM(costo_usd), 0) AS costo_total,
           COALESCE(SUM(CASE WHEN estado = 'demorada' THEN 1 ELSE 0 END), 0) AS demoradas,
           COALESCE(SUM(CASE WHEN estado = 'rechazada' THEN 1 ELSE 0 END), 0) AS rechazadas,
           MAX(id) AS ultimo_id
    FROM asistente_uso_evento
    WHERE fecha_utc >= :inicio AND fecha_utc <= :fin
      __FILTRO_AGG__
    GROUP BY username_hash
),
ultimos AS (
    SELECT a.username_hash, e.username, e.rol, e.conjunto
    FROM asistente_uso_evento e
    JOIN agg a ON a.ultimo_id = e.id
    WHERE e.clave_origen = :clave_origen __FILTRO_ULTIMO__
),
user_first AS (
    SELECT u.id, u.username_hash, u.nombres_hash, u.apellidos_hash,
           u.username, u.nombres, u.apellidos, u.role, u.conjunto_id
    FROM users u
    WHERE u.id = (
        SELECT MIN(u2.id) FROM users u2 WHERE u2.username_hash = u.username_hash
        __FILTRO_USER2__
    )
),
base AS (
    SELECT f.username_hash,
           f.nombres_hash,
           f.apellidos_hash,
           f.username,
           COALESCE(f.nombres, '') AS nombres,
           COALESCE(f.apellidos, '') AS apellidos,
           f.role AS rol_usuario,
           c.name AS conjunto_usuario,
           COALESCE(c.name_norm, LOWER(COALESCE(c.name, ''))) AS conjunto_norm
    FROM user_first f
    LEFT JOIN conjuntos c ON c.id = f.conjunto_id
    WHERE f.role <> 'superadmin' __FILTRO_BASE__
    UNION ALL
    SELECT f.username_hash,
           f.nombres_hash,
           f.apellidos_hash,
           f.username,
           COALESCE(f.nombres, '') AS nombres,
           COALESCE(f.apellidos, '') AS apellidos,
           f.role AS rol_usuario,
           c.name AS conjunto_usuario,
           COALESCE(c.name_norm, LOWER(COALESCE(c.name, ''))) AS conjunto_norm
    FROM user_first f
    LEFT JOIN conjuntos c ON c.id = f.conjunto_id
    JOIN agg a ON a.username_hash = f.username_hash
    WHERE f.role = 'superadmin' __FILTRO_BASE__
    UNION ALL
    SELECT a.username_hash, NULL AS nombres_hash, NULL AS apellidos_hash,
           ul.username, '' AS nombres, '' AS apellidos,
           '' AS rol_usuario, '' AS conjunto_usuario, '' AS conjunto_norm
    FROM agg a
    JOIN ultimos ul ON ul.username_hash = a.username_hash
    WHERE NOT EXISTS (
        SELECT 1 FROM user_first f WHERE f.username_hash = a.username_hash
    )
),
detalle AS (
    SELECT b.username_hash,
           b.nombres_hash,
           b.apellidos_hash,
           b.username,
           b.nombres,
           b.apellidos,
           COALESCE(ul.rol, b.rol_usuario, '') AS rol,
           COALESCE(ul.conjunto, b.conjunto_usuario, '') AS conjunto,
           b.conjunto_norm,
           COALESCE(a.solicitudes, 0) AS solicitudes,
           COALESCE(a.tokens_total, 0) AS tokens_total,
           COALESCE(a.costo_total, 0) AS costo_total,
           COALESCE(a.demoradas, 0) AS demoradas,
           COALESCE(a.rechazadas, 0) AS rechazadas
    FROM base b
    LEFT JOIN agg a ON a.username_hash = b.username_hash
    LEFT JOIN ultimos ul ON ul.username_hash = b.username_hash
)
"""


def _cte_usuarios_sql(conjunto_id: int | None) -> str:
    """CTE acotado: `agg`, `ultimos` y `base` comparten alcance y origen."""
    filtro_agg = "AND clave_origen = :clave_origen"
    filtro_ultimo = ""
    filtro_user2 = ""
    filtro_base = ""
    if conjunto_id is not None:
        filtro_agg += " AND conjunto_id = :conjunto_id"
        filtro_ultimo = "AND e.conjunto_id = :conjunto_id"
        filtro_user2 = "AND u2.conjunto_id = :conjunto_id"
        filtro_base = "AND f.conjunto_id = :conjunto_id"
    sql = (
        _CTE_USUARIOS.replace("__FILTRO_AGG__", filtro_agg)
        .replace("__FILTRO_ULTIMO__", filtro_ultimo)
        .replace("__FILTRO_USER2__", filtro_user2)
        .replace("__FILTRO_BASE__", filtro_base)
    )
    if "__FILTRO_" in sql:
        raise RuntimeError("Plantilla CTE de usuarios con marcador sin sustituir")
    return sql


def _clausula_busqueda_usuarios_sql(
    buscar: str | None, parametros: dict[str, Any]
) -> str:
    """Filtro SQL sin descifrar PII: HMAC exacto + LIKE en rol y conjunto (#466)."""
    bruto = " ".join((buscar or "").split())
    termino = _normalizar_texto_busqueda(bruto)
    if not termino:
        return ""
    condiciones: list[str] = []
    like_val = (
        "%"
        + termino.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        + "%"
    )
    parametros["q_like"] = like_val
    condiciones.append("LOWER(d.rol) LIKE :q_like ESCAPE '\\'")
    condiciones.append("LOWER(d.conjunto) LIKE :q_like ESCAPE '\\'")
    condiciones.append("d.conjunto_norm LIKE :q_like ESCAPE '\\'")

    for prefijo, campo, columna in (
        ("h_user", "username", "d.username_hash"),
        ("h_nom", "nombre", "d.nombres_hash"),
        ("h_ape", "apellidos", "d.apellidos_hash"),
    ):
        valor_hash = bruto.lower() if campo == "username" else bruto
        candidatos = pii.hmac_candidatos(campo, valor_hash)
        if candidatos:
            placeholders = []
            for idx, valor in enumerate(candidatos):
                clave = f"{prefijo}_{idx}"
                parametros[clave] = valor
                placeholders.append(f":{clave}")
            condiciones.append(f"{columna} IN ({', '.join(placeholders)})")
    return " WHERE (" + " OR ".join(condiciones) + ")"


def listar_usuarios(
    db: Session,
    *,
    desde: str | None,
    hasta: str | None,
    buscar: str | None = None,
    pagina: Any = None,
    por_pagina: Any = None,
    ahora: datetime | None = None,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
) -> dict:
    """Lista usuarios del asistente paginando y filtrando en SQL antes de descifrar PII (#466).

    Evita cargar millones de cuentas en RAM. Cuando `buscar` está definido,
    busca por igualdad exacta de HMAC ciego (`username_hash`, `nombres_hash`,
    `apellidos_hash`, vigente y clave previa) y coincidencia parcial sobre
    campos no-PII (`rol` y `conjunto`). Solo se descifra la página devuelta.
    """
    momento = ahora or utcnow()
    inicio, fin = resolver_periodo(desde, hasta, hoy=momento.date())
    numero_pagina, tamano_pagina = normalizar_paginacion(
        pagina, por_pagina, max_por_pagina=MAX_USUARIOS_POR_PAGINA
    )
    parametros: dict[str, Any] = {
        "inicio": inicio.isoformat(),
        "fin": fin.isoformat(),
        "clave_origen": clave_origen,
    }
    if conjunto_id is not None:
        parametros["conjunto_id"] = conjunto_id
    cte = _cte_usuarios_sql(conjunto_id)
    clausula_where = _clausula_busqueda_usuarios_sql(buscar, parametros)

    total = int(
        db.execute(
            text(cte + "SELECT COUNT(*) FROM detalle d" + clausula_where),
            parametros,
        ).scalar()
        or 0
    )
    if not total:
        return {
            "ok": True,
            "total": 0,
            "pagina": numero_pagina,
            "por_pagina": tamano_pagina,
            "usuarios": [],
        }

    parametros_pagina = {
        **parametros,
        "_limite": tamano_pagina,
        "_offset": (numero_pagina - 1) * tamano_pagina,
    }
    ejecucion = db.execute(
        text(
            cte
            + "SELECT d.username, d.nombres, d.apellidos, d.rol, d.conjunto, "
            "d.solicitudes, d.tokens_total, d.costo_total, d.demoradas, "
            "d.rechazadas FROM detalle d"
            + clausula_where
            + " ORDER BY d.solicitudes DESC, d.tokens_total DESC, d.username_hash ASC "
            "LIMIT :_limite OFFSET :_offset"
        ),
        parametros_pagina,
    )
    filas = []
    for fila in ejecucion.all():
        datos = dict(fila._mapping)
        username = pii.descifrar_texto(datos.get("username")) or ""
        nombres = pii.descifrar_texto(datos.get("nombres")) or ""
        apellidos = pii.descifrar_texto(datos.get("apellidos")) or ""
        nombre = f"{nombres} {apellidos}".strip()
        filas.append(
            {
                "username": username,
                "nombre": nombre,
                "rol": datos.get("rol") or "",
                "conjunto": datos.get("conjunto") or "",
                "solicitudes": int(datos.get("solicitudes") or 0),
                "tokens_total": int(datos.get("tokens_total") or 0),
                "costo_total": datos.get("costo_total") or 0,
                "demoradas": int(datos.get("demoradas") or 0),
                "rechazadas": int(datos.get("rechazadas") or 0),
            }
        )
    if not filas:
        return {
            "ok": True,
            "total": total,
            "pagina": numero_pagina,
            "por_pagina": tamano_pagina,
            "usuarios": [],
        }
    config = _config_para_alcance(db, conjunto_id)
    contexto = construir_contexto(
        db,
        config=config,
        ahora=momento,
        conjunto_id=conjunto_id,
        clave_origen=clave_origen,
    )
    usernames = [fila["username"] for fila in filas]
    politicas = (
        {
            politica.username: politica
            for politica in db.query(AsistenteUsuarioPolitica)
            .filter(AsistenteUsuarioPolitica.username.in_(usernames))
            .all()
        }
        if conjunto_id is None
        else {}
    )
    usuarios = []
    for fila in filas:
        username = fila["username"]
        politica = politicas.get(username)
        entrada = {
            "username": username,
            "nombre": fila["nombre"] or "",
            "rol": fila["rol"] or "",
            "conjunto": fila["conjunto"] or "",
            "solicitudes": int(fila["solicitudes"] or 0),
            "tokens_total": int(fila["tokens_total"] or 0),
            "costo_usd": formatear_usd(fila["costo_total"] or 0),
            "demoradas": int(fila["demoradas"] or 0),
            "rechazadas": int(fila["rechazadas"] or 0),
        }
        if conjunto_id is None:
            override = (
                int(politica.allowance_diaria)
                if politica is not None and politica.allowance_diaria is not None
                else None
            )
            entrada.update(
                {
                    "allowance_diaria": override,
                    "allowance_efectiva": calcular_allowance_efectiva(
                        config, contexto, override
                    ),
                    "delay_segundos": (
                        int(politica.delay_segundos or 0)
                        if politica is not None
                        else 0
                    ),
                    "penalizacion_hasta": _serializar_penalizacion(
                        politica.penalizacion_hasta
                        if politica is not None
                        else None
                    ),
                }
            )
        usuarios.append(entrada)
    return {
        "ok": True,
        "total": total,
        "pagina": numero_pagina,
        "por_pagina": tamano_pagina,
        "usuarios": usuarios,
    }


def _resumen_totales(
    db: Session,
    inicio: date,
    fin: date,
    *,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
) -> dict:
    consulta = db.query(
        func.count(AsistenteUsoEvento.id),
        func.coalesce(func.sum(AsistenteUsoEvento.tokens_entrada), 0),
        func.coalesce(func.sum(AsistenteUsoEvento.tokens_salida), 0),
        func.coalesce(func.sum(AsistenteUsoEvento.tokens_total), 0),
        func.coalesce(func.sum(AsistenteUsoEvento.costo_usd), 0),
        func.coalesce(
            func.sum(case((AsistenteUsoEvento.estado == "rechazada", 1), else_=0)), 0
        ),
        func.coalesce(
            func.sum(case((AsistenteUsoEvento.estado == "demorada", 1), else_=0)), 0
        ),
        func.coalesce(
            func.sum(case((AsistenteUsoEvento.estado == "error", 1), else_=0)), 0
        ),
    ).filter(
        AsistenteUsoEvento.fecha_utc >= inicio.isoformat(),
        AsistenteUsoEvento.fecha_utc <= fin.isoformat(),
    )
    consulta = _alcance_eventos(
        consulta, conjunto_id=conjunto_id, clave_origen=clave_origen
    )
    fila = consulta.one()
    solicitudes = int(fila[0] or 0)
    tokens_entrada = int(fila[1] or 0)
    tokens_salida = int(fila[2] or 0)
    tokens_total = int(fila[3] or 0)
    costo = cuantizar_usd(fila[4] or 0)
    promedio_tokens = tokens_total // solicitudes if solicitudes else 0
    promedio_costo = (
        formatear_usd(costo / Decimal(solicitudes)) if solicitudes else "0.000000"
    )
    return {
        "solicitudes": solicitudes,
        "tokens_entrada": tokens_entrada,
        "tokens_salida": tokens_salida,
        "tokens_total": tokens_total,
        "costo_usd": formatear_usd(costo),
        "promedio_tokens": promedio_tokens,
        "promedio_costo_usd": promedio_costo,
        "rechazadas": int(fila[5] or 0),
        "demoradas": int(fila[6] or 0),
        "errores": int(fila[7] or 0),
    }


def contar_usuarios_activos(
    db: Session,
    inicio: date,
    fin: date,
    *,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
) -> int:
    consulta = db.query(
        func.count(func.distinct(AsistenteUsoEvento.username_hash))
    ).filter(
        AsistenteUsoEvento.fecha_utc >= inicio.isoformat(),
        AsistenteUsoEvento.fecha_utc <= fin.isoformat(),
        AsistenteUsoEvento.estado != "rechazada",
    )
    consulta = _alcance_eventos(
        consulta, conjunto_id=conjunto_id, clave_origen=clave_origen
    )
    return int(consulta.scalar() or 0)


def _resumen_serie(
    db: Session,
    inicio: date,
    fin: date,
    *,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
) -> list[dict]:
    consulta = (
        db.query(
            AsistenteUsoEvento.fecha_utc,
            func.count(AsistenteUsoEvento.id),
            func.coalesce(func.sum(AsistenteUsoEvento.tokens_total), 0),
            func.coalesce(func.sum(AsistenteUsoEvento.costo_usd), 0),
            func.coalesce(
                func.sum(case((AsistenteUsoEvento.estado == "rechazada", 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((AsistenteUsoEvento.estado == "demorada", 1), else_=0)),
                0,
            ),
        )
        .filter(
            AsistenteUsoEvento.fecha_utc >= inicio.isoformat(),
            AsistenteUsoEvento.fecha_utc <= fin.isoformat(),
        )
    )
    filas = (
        _alcance_eventos(
            consulta, conjunto_id=conjunto_id, clave_origen=clave_origen
        )
        .group_by(AsistenteUsoEvento.fecha_utc)
        .all()
    )
    por_fecha = {
        fila[0]: {
            "solicitudes": int(fila[1] or 0),
            "tokens_total": int(fila[2] or 0),
            "costo_usd": formatear_usd(fila[3] or 0),
            "rechazadas": int(fila[4] or 0),
            "demoradas": int(fila[5] or 0),
        }
        for fila in filas
    }
    serie = []
    dia = inicio
    while dia <= fin:
        clave = dia.isoformat()
        datos = por_fecha.get(clave, {})
        serie.append(
            {
                "fecha": clave,
                "solicitudes": datos.get("solicitudes", 0),
                "tokens_total": datos.get("tokens_total", 0),
                "costo_usd": datos.get("costo_usd", "0.000000"),
                "rechazadas": datos.get("rechazadas", 0),
                "demoradas": datos.get("demoradas", 0),
            }
        )
        dia += timedelta(days=1)
    return serie


def _resumen_por_rol(
    db: Session,
    inicio: date,
    fin: date,
    *,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
) -> list[dict]:
    consulta = (
        db.query(
            AsistenteUsoEvento.rol,
            func.count(AsistenteUsoEvento.id),
            func.coalesce(func.sum(AsistenteUsoEvento.tokens_total), 0),
            func.coalesce(func.sum(AsistenteUsoEvento.costo_usd), 0),
        )
        .filter(
            AsistenteUsoEvento.fecha_utc >= inicio.isoformat(),
            AsistenteUsoEvento.fecha_utc <= fin.isoformat(),
        )
    )
    filas = (
        _alcance_eventos(
            consulta, conjunto_id=conjunto_id, clave_origen=clave_origen
        )
        .group_by(AsistenteUsoEvento.rol)
        .all()
    )
    resultado = [
        {
            "rol": fila[0] or "",
            "solicitudes": int(fila[1] or 0),
            "tokens_total": int(fila[2] or 0),
            "costo_usd": formatear_usd(fila[3] or 0),
        }
        for fila in filas
    ]
    resultado.sort(
        key=lambda item: (-item["tokens_total"], -item["solicitudes"], item["rol"])
    )
    return resultado


def _resumen_top_usuarios(
    db: Session,
    inicio: date,
    fin: date,
    *,
    ahora: datetime,
    config: Any,
    contexto: ContextoPresupuesto,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
) -> list[dict]:
    filas = [
        (username, solicitudes, tokens, costo, demoradas)
        for username, solicitudes, tokens, costo, demoradas, _rechazadas in _agregados_uso(
            db,
            inicio,
            fin,
            conjunto_id=conjunto_id,
            clave_origen=clave_origen,
            limite=TOP_USUARIOS_LIMITE,
        )
    ]
    filas.sort(
        key=lambda fila: (-int(fila[2] or 0), -int(fila[1] or 0), fila[0] or "")
    )
    seleccion = filas[:TOP_USUARIOS_LIMITE]
    if not seleccion:
        return []
    usernames = {fila[0] for fila in seleccion}
    ultimos = _ultimos_eventos(
        db,
        inicio,
        fin,
        solo=usernames,
        conjunto_id=conjunto_id,
        clave_origen=clave_origen,
    )
    eventos = {username: ultimos.get(username) for username in usernames}
    usuarios = _usuarios_para_eventos(
        db, eventos, conjunto_id=conjunto_id
    )
    politicas = (
        _politicas_para_usuarios(db, usuarios)
        if conjunto_id is None
        else {}
    )
    conjuntos = _nombres_conjuntos_usuarios(db, usuarios)
    resultado = []
    for username, solicitudes, tokens, costo, demoradas in seleccion:
        usuario = usuarios.get(username)
        conjunto_nombre = ""
        if usuario is not None and usuario.conjunto_id is not None:
            conjunto_nombre = conjuntos.get(usuario.conjunto_id, "")
        evento = eventos.get(username)
        politica = politicas.get(username)
        nombre = ""
        if usuario is not None:
            nombre = f"{usuario.nombres or ''} {usuario.apellidos or ''}".strip()
        entrada = {
            "username": username,
            "nombre": nombre,
            "rol": (evento.rol if evento is not None else "")
            or (usuario.role if usuario is not None else ""),
            "conjunto": (evento.conjunto if evento is not None else None)
            or conjunto_nombre
            or "",
            "solicitudes": int(solicitudes or 0),
            "tokens_total": int(tokens or 0),
            "costo_usd": formatear_usd(costo or 0),
            "demoradas": int(demoradas or 0),
        }
        if conjunto_id is None:
            override = (
                int(politica.allowance_diaria)
                if politica is not None and politica.allowance_diaria is not None
                else None
            )
            entrada.update(
                {
                    "allowance_diaria": override,
                    "allowance_efectiva": calcular_allowance_efectiva(
                        config, contexto, override
                    ),
                }
            )
        resultado.append(entrada)
    return resultado


def resumen(
    db: Session,
    *,
    desde: str | None,
    hasta: str | None,
    ahora: datetime | None = None,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
) -> dict:
    """Resumen para la dashboard: totales, serie, rol, top y presupuesto.

    Sin `conjunto_id` resume el uso global con clave de plataforma. Con
    `conjunto_id` y `clave_origen="propia"` resume solo el uso pagado con la
    clave propia de ese conjunto y su presupuesto.
    """
    momento = ahora or utcnow()
    inicio, fin = resolver_periodo(desde, hasta, hoy=momento.date())
    config = _config_para_alcance(db, conjunto_id)
    contexto = construir_contexto(
        db,
        config=config,
        ahora=momento,
        conjunto_id=conjunto_id,
        clave_origen=clave_origen,
    )
    return {
        "ok": True,
        "periodo": {
            "desde": inicio.isoformat(),
            "hasta": fin.isoformat(),
            "zona_horaria": "UTC",
        },
        "presupuesto": serializar_presupuesto(
            db,
            config,
            contexto=contexto,
            ahora=momento,
            conjunto_id=conjunto_id,
            clave_origen=clave_origen,
        ),
        "totales": _resumen_totales(
            db, inicio, fin, conjunto_id=conjunto_id, clave_origen=clave_origen
        ),
        "serie_diaria": _resumen_serie(
            db, inicio, fin, conjunto_id=conjunto_id, clave_origen=clave_origen
        ),
        "por_rol": _resumen_por_rol(
            db, inicio, fin, conjunto_id=conjunto_id, clave_origen=clave_origen
        ),
        "top_usuarios": _resumen_top_usuarios(
            db,
            inicio,
            fin,
            ahora=momento,
            config=config,
            contexto=contexto,
            conjunto_id=conjunto_id,
            clave_origen=clave_origen,
        ),
    }


def actualizar_politica_usuario(
    db: Session,
    username_entrada: str,
    datos: Any,
    *,
    actor: User | str,
    user_id: int | None = None,
    conjunto_id: int | None = None,
    ahora: datetime | None = None,
) -> dict:
    """Valida, aplica y audita un PATCH de política individual.

    El conflicto entre homónimos de conjuntos distintos se evita filtrando por
    `user_id` o `conjunto_id` cuando se indican; sin selector y con más de una
    cuenta coincidente responde 409 en lugar de elegir la primera.
    """
    momento = ahora or utcnow()
    username = (username_entrada or "").strip().lower()
    consulta = db.query(User)
    if username:
        consulta = consulta.filter(User.username == username)
    if user_id is not None:
        consulta = consulta.filter(User.id == int(user_id))
    if conjunto_id is not None:
        consulta = consulta.filter(User.conjunto_id == int(conjunto_id))
    usuarios = (
        consulta.order_by(User.id).limit(2).all()
        if username or user_id is not None
        else []
    )
    if not usuarios:
        raise DatoAsistenteInvalido(
            "usuario_no_encontrado", "asistente.usuario_no_encontrado", status_code=404
        )
    if len(usuarios) > 1:
        raise DatoAsistenteInvalido(
            "usuario_ambiguo", "asistente.usuario_ambiguo", status_code=409
        )
    usuario = usuarios[0]
    if user_id is not None and int(usuario.id) != int(user_id):
        raise DatoAsistenteInvalido(
            "usuario_no_encontrado", "asistente.usuario_no_encontrado", status_code=404
        )
    if conjunto_id is not None and int(usuario.conjunto_id or 0) != int(conjunto_id):
        raise DatoAsistenteInvalido(
            "usuario_no_encontrado", "asistente.usuario_no_encontrado", status_code=404
        )
    username = _normalizar_username(usuario.username) or username
    usuario_id = int(usuario.id)
    usuario_conjunto_id = usuario.conjunto_id
    normalizado = normalizar_politica_patch(datos, ahora=momento)
    politica = obtener_politica(db, username, user_id=usuario_id)
    if politica is None:
        politica = AsistenteUsuarioPolitica(username=username, user_id=usuario.id)
        db.add(politica)
    cambios: dict[str, dict] = {}
    if "allowance_diaria" in normalizado:
        nuevo = normalizado["allowance_diaria"]
        anterior = (
            int(politica.allowance_diaria) if politica.allowance_diaria is not None else None
        )
        if nuevo != anterior:
            cambios["allowance_diaria"] = {"anterior": anterior, "nuevo": nuevo}
            politica.allowance_diaria = nuevo
    if "delay_segundos" in normalizado:
        nuevo = int(normalizado["delay_segundos"])
        anterior = int(politica.delay_segundos or 0)
        if nuevo != anterior:
            cambios["delay_segundos"] = {"anterior": anterior, "nuevo": nuevo}
            politica.delay_segundos = nuevo
    if "penalizacion_hasta" in normalizado:
        nuevo = normalizado["penalizacion_hasta"]
        anterior = politica.penalizacion_hasta
        if nuevo != anterior:
            cambios["penalizacion_hasta"] = {
                "anterior": formatear_iso_utc(anterior),
                "nuevo": formatear_iso_utc(nuevo),
            }
            politica.penalizacion_hasta = nuevo
    if cambios:
        politica.user_id = usuario.id
        politica.actualizado_por = (
            getattr(actor, "username", None) or str(actor or "")
        )[:50]
        politica.actualizado_at = momento
        username_actor, texto = _agregar_auditoria(
            db,
            actor=actor,
            accion="usuario_politica_actualizada",
            entidad=f"asistente_usuario_politica:{username}",
            detalle={"username": username, "cambios": cambios},
            ahora=momento,
        )
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise DatoAsistenteInvalido(
                "configuracion_invalida", "asistente.config_conflicto", status_code=409
            ) from exc
        except SQLAlchemyError:
            db.rollback()
            raise
        log.info(
            "asistente_usuario_politica_actualizada usuario=%s por=%s campos=%s",
            username,
            username_actor,
            ",".join(sorted(cambios)),
        )
        log.info(
            "asistente_auditoria accion=usuario_politica_actualizada por=%s entidad=%s detalle=%s",
            username_actor,
            f"asistente_usuario_politica:{username}",
            texto,
        )
    else:
        db.rollback()
    inicio = momento.date() - timedelta(days=DIAS_POR_DEFECTO - 1)
    entradas = _entradas_usuarios(
        db,
        inicio,
        momento.date(),
        ahora=momento,
        solo={username},
        conjunto_id=usuario_conjunto_id,
        user_id=usuario_id,
        exponer_politicas=True,
    )
    if not entradas:
        raise DatoAsistenteInvalido(
            "usuario_no_encontrado", "asistente.usuario_no_encontrado", status_code=404
        )
    return entradas[0]


# --- Token de exportación de solo lectura ---


def hash_token_exportacion(token: str) -> str:
    """HMAC con clave del servidor; los tokens anteriores usan SHA-256 legado."""
    return pii.hmac_token(token)


def estado_token_exportacion(db: Session) -> dict:
    config = _config_actual(db)
    activo = bool(config is not None and config.export_token_hash)
    return {
        "activo": activo,
        "creado_at": formatear_iso_utc(config.export_token_creado_at)
        if config is not None and activo
        else None,
        "ultimo_uso_at": formatear_iso_utc(config.export_token_ultimo_uso_at)
        if config is not None and activo
        else None,
    }


def generar_token_exportacion(
    db: Session, *, actor: User | str, ahora: datetime | None = None
) -> dict:
    """Genera un token nuevo; devuelve el valor una vez y guarda solo su hash."""
    momento = ahora or utcnow()
    token = secrets.token_urlsafe(EXPORT_TOKEN_BYTES)
    config = _config_actual(db)
    if config is None:
        config = AsistenteConfig(id=ID_CONFIG)
        db.add(config)
    config.export_token_hash = hash_token_exportacion(token)
    config.export_token_creado_at = momento
    config.export_token_ultimo_uso_at = None
    config.actualizado_por = (
        getattr(actor, "username", None) or str(actor or "")
    )[:50]
    config.actualizado_at = momento
    username, texto = _agregar_auditoria(
        db,
        actor=actor,
        accion="export_token_generado",
        entidad="asistente_config",
        detalle={"activo": True, "creado_at": formatear_iso_utc(momento)},
        ahora=momento,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DatoAsistenteInvalido(
            "configuracion_invalida", "asistente.config_conflicto", status_code=409
        ) from exc
    except SQLAlchemyError:
        db.rollback()
        raise
    log.info("asistente_export_token_generado por=%s", username)
    log.info("asistente_auditoria accion=export_token_generado por=%s detalle=%s", username, texto)
    return {"token": token, **estado_token_exportacion(db)}


def revocar_token_exportacion(
    db: Session, *, actor: User | str, ahora: datetime | None = None
) -> dict:
    momento = ahora or utcnow()
    config = _config_actual(db)
    if config is None or not config.export_token_hash:
        return estado_token_exportacion(db)
    config.export_token_hash = None
    config.export_token_creado_at = None
    config.export_token_ultimo_uso_at = None
    config.actualizado_por = (
        getattr(actor, "username", None) or str(actor or "")
    )[:50]
    config.actualizado_at = momento
    username, texto = _agregar_auditoria(
        db,
        actor=actor,
        accion="export_token_revocado",
        entidad="asistente_config",
        detalle={"activo": False},
        ahora=momento,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DatoAsistenteInvalido(
            "configuracion_invalida", "asistente.config_conflicto", status_code=409
        ) from exc
    except SQLAlchemyError:
        db.rollback()
        raise
    log.info("asistente_export_token_revocado por=%s", username)
    log.info("asistente_auditoria accion=export_token_revocado por=%s detalle=%s", username, texto)
    return estado_token_exportacion(db)


def validar_token_exportacion(db: Session, token: str) -> bool:
    if not isinstance(token, str) or not token or len(token) > 500:
        return False
    config = _config_actual(db)
    if config is None or not config.export_token_hash:
        return False
    esperado = str(config.export_token_hash).lower()
    hmac_actual = hash_token_exportacion(token).lower()
    if hmac.compare_digest(esperado, hmac_actual):
        return True
    legado = hashlib.sha256(token.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(esperado, legado):
        return False
    # Un token legado válido se migra en cuanto se usa para cerrar la ventana
    # de aceptación del SHA-256 sin clave.
    try:
        config.export_token_hash = hmac_actual
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        log.warning(
            "asistente_export_token_migracion_no_guardada tipo=%s",
            type(exc).__name__,
        )
    return True


def marcar_uso_token_exportacion(
    db: Session, *, ahora: datetime | None = None
) -> bool:
    config = _config_actual(db)
    if config is None or not config.export_token_hash:
        return False
    try:
        config.export_token_ultimo_uso_at = ahora or utcnow()
        db.commit()
        return True
    except SQLAlchemyError as exc:
        db.rollback()
        log.warning("asistente_export_token_uso_no_guardado tipo=%s", type(exc).__name__)
        return False


# --- Exportación JSON/CSV ---


def serializar_evento_exportacion(evento: AsistenteUsoEvento) -> dict:
    creado = evento.created_at
    return {
        "fecha_utc": evento.fecha_utc,
        "hora_utc": creado.strftime("%H:%M:%S") if creado is not None else "",
        "username": evento.username,
        "rol": evento.rol or "",
        "conjunto_id": evento.conjunto_id,
        "conjunto": evento.conjunto or "",
        "modelo": evento.modelo or "",
        "tokens_entrada": int(evento.tokens_entrada or 0),
        "tokens_salida": int(evento.tokens_salida or 0),
        "tokens_total": int(evento.tokens_total or 0),
        "costo_usd": formatear_usd(evento.costo_usd or 0),
        "estado": evento.estado,
        "latencia_ms": int(evento.latencia_ms or 0),
        "demorada": bool(evento.demorada),
        "allowance_efectiva": (
            int(evento.allowance_efectiva)
            if evento.allowance_efectiva is not None
            else None
        ),
        "clave_origen": evento.clave_origen or "plataforma",
    }


def _primer_caracter_significativo(texto: str) -> str:
    """Primer carácter visible: omite controles, formatos e invisibles Unicode."""
    for caracter in texto:
        if unicodedata.category(caracter) in {
            "Cc",
            "Cf",
            "Cs",
            "Co",
            "Cn",
            "Zl",
            "Zp",
            "Zs",
        }:
            continue
        return caracter
    return ""


def celda_csv_segura(valor: Any) -> str:
    """Convierte a texto y neutraliza fórmulas de hoja de cálculo.

    Además de `=`, `+`, `-`, `@`, tabulador y saltos de línea, mira el primer
    carácter significativo saltando controles, espacios y formatos invisibles
    (`\\u200b`, `\\ufeff`, `\\u00a0`, etc.): si es de fórmula, antepone `'`.
    """
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, Decimal):
        texto = formatear_usd(valor)
    else:
        texto = str(valor)
    if not texto:
        return texto
    peligro_inicial = ("=", "+", "-", "@", "\t", "\r", "\n")
    if texto[0] in peligro_inicial or _primer_caracter_significativo(texto) in (
        "=",
        "+",
        "-",
        "@",
    ):
        return "'" + texto
    return texto


def _csv_exportacion(filas: list[dict]) -> str:
    salida = io.StringIO()
    escritor = csv.writer(salida, lineterminator="\r\n")
    escritor.writerow(CAMPOS_EXPORTACION)
    for fila in filas:
        escritor.writerow(
            [celda_csv_segura(fila.get(campo)) for campo in CAMPOS_EXPORTACION]
        )
    return salida.getvalue()


def _filtrar_eventos(
    db: Session,
    *,
    inicio: date,
    fin: date,
    username: str | None = None,
    rol: str | None = None,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
):
    filtro_username = (username or "").strip().lower() or None
    filtro_rol = (rol or "").strip() or None
    consulta = db.query(AsistenteUsoEvento).filter(
        AsistenteUsoEvento.fecha_utc >= inicio.isoformat(),
        AsistenteUsoEvento.fecha_utc <= fin.isoformat(),
    )
    consulta = _alcance_eventos(
        consulta, conjunto_id=conjunto_id, clave_origen=clave_origen
    )
    if filtro_username:
        consulta = consulta.filter(AsistenteUsoEvento.username == filtro_username)
    if filtro_rol:
        consulta = consulta.filter(AsistenteUsoEvento.rol == filtro_rol)
    return consulta


def listar_eventos(
    db: Session,
    *,
    desde: str | None = None,
    hasta: str | None = None,
    username: str | None = None,
    rol: str | None = None,
    conjunto_id: int | None = None,
    clave_origen: str = "plataforma",
    pagina: Any = None,
    por_pagina: Any = None,
    ahora: datetime | None = None,
) -> dict:
    """Eventos del alcance ordenados del más reciente al más antiguo."""
    momento = ahora or utcnow()
    inicio, fin = resolver_periodo(desde, hasta, hoy=momento.date())
    numero_pagina, tamano_pagina = normalizar_paginacion(
        pagina, por_pagina, max_por_pagina=MAX_EXPORT_POR_PAGINA
    )
    consulta = _filtrar_eventos(
        db,
        inicio=inicio,
        fin=fin,
        username=username,
        rol=rol,
        conjunto_id=conjunto_id,
        clave_origen=clave_origen,
    )
    total = consulta.count()
    inicio_pagina = (numero_pagina - 1) * tamano_pagina
    if inicio_pagina >= total:
        eventos = []
    else:
        eventos = (
            consulta.order_by(
                AsistenteUsoEvento.created_at.desc(), AsistenteUsoEvento.id.desc()
            )
            .offset(inicio_pagina)
            .limit(tamano_pagina)
            .all()
        )
    filas = []
    for evento in eventos:
        fila = serializar_evento_exportacion(evento)
        fila["motivo"] = evento.motivo or ""
        fila["retry_after"] = evento.retry_after
        filas.append(fila)
    return {
        "ok": True,
        "periodo": {
            "desde": inicio.isoformat(),
            "hasta": fin.isoformat(),
            "zona_horaria": "UTC",
        },
        "total": total,
        "pagina": numero_pagina,
        "por_pagina": tamano_pagina,
        "eventos": filas,
    }


def exportar(
    db: Session,
    *,
    desde: str | None = None,
    hasta: str | None = None,
    formato: Any = None,
    username: str | None = None,
    rol: str | None = None,
    conjunto_id: Any = None,
    pagina: Any = None,
    por_pagina: Any = None,
    ahora: datetime | None = None,
    clave_origen: str = "plataforma",
    etiqueta_conjunto: str | None = None,
) -> dict:
    """Consulta eventos filtrados y devuelve el payload JSON o el CSV."""
    momento = ahora or utcnow()
    formato_normalizado = normalizar_formato(formato)
    inicio, fin = resolver_periodo(desde, hasta, hoy=momento.date())
    numero_pagina, tamano_pagina = normalizar_paginacion(
        pagina,
        por_pagina,
        max_por_pagina=MAX_EXPORT_POR_PAGINA,
    )
    conjunto = normalizar_conjunto_id(conjunto_id)
    consulta = _filtrar_eventos(
        db,
        inicio=inicio,
        fin=fin,
        username=username,
        rol=rol,
        conjunto_id=conjunto,
        clave_origen=clave_origen,
    )
    total = consulta.count()
    inicio_pagina = (numero_pagina - 1) * tamano_pagina
    if inicio_pagina >= total:
        eventos = []
    else:
        eventos = (
            consulta.order_by(
                AsistenteUsoEvento.created_at.asc(), AsistenteUsoEvento.id.asc()
            )
            .offset(inicio_pagina)
            .limit(tamano_pagina)
            .all()
        )
    filas = [serializar_evento_exportacion(evento) for evento in eventos]
    periodo = {
        "desde": inicio.isoformat(),
        "hasta": fin.isoformat(),
        "zona_horaria": "UTC",
    }
    if formato_normalizado == "csv":
        prefijo = "asistente-uso"
        if etiqueta_conjunto:
            slug = re.sub(
                r"[^A-Za-z0-9._-]+", "-", etiqueta_conjunto.strip()
            ).strip("-")[:40]
            if slug:
                prefijo = f"{prefijo}-{slug}"
        return {
            "formato": "csv",
            "contenido": _csv_exportacion(filas),
            "total": total,
            "pagina": numero_pagina,
            "por_pagina": tamano_pagina,
            "filas": len(filas),
            "nombre_archivo": f"{prefijo}-{inicio.isoformat()}-{fin.isoformat()}.csv",
        }
    payload = {
        "ok": True,
        "generado_at": formatear_iso_utc(momento),
        "periodo": periodo,
        "total": total,
        "pagina": numero_pagina,
        "por_pagina": tamano_pagina,
        "filas": filas,
    }
    if etiqueta_conjunto:
        payload["conjunto"] = etiqueta_conjunto
    return {
        "formato": "json",
        "payload": payload,
    }
