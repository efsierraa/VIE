"""Estadísticas agregadas de visitas a la página web (#363).

Registra una página pública vista en contadores por hora UTC, país y ciudad.
No guarda IP, usuario, ruta, query string ni identificadores: la IP se usa solo
en memoria para estimar la ciudad con una base local (MaxMind/DB-IP) o con
cabeceras de borde confiables. Las escrituras van a un búfer acotado que se
vuelca por lotes en segundo plano y nunca bloquea ni rompe la respuesta.
"""

from __future__ import annotations

import asyncio
import calendar
import ipaddress
import logging
import os
import re
import threading
import time
import unicodedata
from collections import Counter, deque
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import unquote

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import limitador
from app.auth import SESSION_COOKIE
from app.database import SessionLocal
from app.models import EstadisticasWebConfig, VisitaWebHora
from app.utils import utcnow

_log = logging.getLogger("vie")

ID_CONFIG = 1
VENTANAS = ("diario", "semanal", "mensual", "anual")
VENTANA_DEFECTO = "mensual"
MAX_CIUDADES = 10
MESES_RETENCION = 13
MAX_PENDIENTES = 2048
INTERVALO_VOLCADO_SEGUNDOS = 5
MAX_CIUDAD_LARGO = 120

# Solo páginas públicas anónimas del sitio. Se excluyen las páginas internas,
# las que llevan token en la ruta, la API, estáticos y la propia plataforma.
RUTAS_PUBLICAS = frozenset({"/", "/login", "/acerca", "/suscribirse", "/condiciones"})

_PAIS_RE = re.compile(r"^[A-Z]{2}$")
_PAIS_RESERVADOS = frozenset({"XX", "T1", "A1", "A2", "O1"})
_BOTS_RE = re.compile(
    r"(?i)(bot|crawl|spider|slurp|bingpreview|facebookexternalhit|headless|"
    r"python-requests|httpx|curl|wget)"
)


class VentanaInvalida(ValueError):
    """La ventana pedida no pertenece a VENTANAS."""


def mostrar_en_landing(db: Session) -> bool:
    """Estado del interruptor público; ausente equivale a apagado."""
    fila = db.get(EstadisticasWebConfig, ID_CONFIG)
    return bool(fila and fila.mostrar_en_landing)


def actualizar_mostrar_en_landing(db: Session, mostrar: bool, actor: str) -> bool:
    """Guarda el interruptor solo si es booleano; devuelve el estado nuevo."""
    if not isinstance(mostrar, bool):
        raise ValueError("mostrar_en_landing debe ser booleano")
    fila = db.get(EstadisticasWebConfig, ID_CONFIG)
    if fila is None:
        fila = EstadisticasWebConfig(id=ID_CONFIG, mostrar_en_landing=mostrar)
        db.add(fila)
    else:
        fila.mostrar_en_landing = mostrar
    fila.actualizado_por = actor
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise
    invalidar_cache_publica()
    return bool(fila.mostrar_en_landing)


def _normalizar_ciudad(valor: Any) -> str:
    """Texto de ciudad saneado y acotado; vacío si no aporta un nombre."""
    if not isinstance(valor, str):
        return ""
    texto = unquote(valor) if "%" in valor else valor
    texto = unicodedata.normalize("NFC", texto)
    texto = "".join(
        caracter
        for caracter in texto
        if unicodedata.category(caracter) not in ("Cc", "Cf")
    )
    texto = re.sub(r"[^\w\s.'’\-,()/&]", "", texto, flags=re.UNICODE)
    texto = " ".join(texto.split()).strip()[:MAX_CIUDAD_LARGO].strip()
    return texto


def _normalizar_pais(valor: Any) -> str:
    """Código ISO alfa-2 en mayúsculas, o vacío si no es válido."""
    if not isinstance(valor, str):
        return ""
    codigo = valor.strip().upper()
    if not _PAIS_RE.fullmatch(codigo) or codigo in _PAIS_RESERVADOS:
        return ""
    return codigo


_geo_lock = threading.Lock()
_geo_aviso_lock = threading.Lock()
_geo_lector: Any = None
_geo_ultimo_intento: float | None = None
_geo_aviso_emitido = False
_GEO_REINTENTO_SEGUNDOS = 30.0


def _aviso_geo(mensaje: str, *args: Any) -> None:
    global _geo_aviso_emitido
    with _geo_aviso_lock:
        if _geo_aviso_emitido:
            return
        _geo_aviso_emitido = True
    _log.warning(mensaje, *args)


def _obtener_lector() -> Any:
    """Abre la base local configurada en `VIE_GEOIP_DB` con reintento acotado."""
    global _geo_lector, _geo_ultimo_intento
    with _geo_lock:
        if _geo_lector is not None:
            return _geo_lector
        ruta = (os.environ.get("VIE_GEOIP_DB") or "").strip()
        if not ruta:
            return None
        if not os.path.isfile(ruta):
            _aviso_geo("geoip_db_no_encontrada")
            return None
        ahora = time.monotonic()
        if (
            _geo_ultimo_intento is not None
            and ahora - _geo_ultimo_intento < _GEO_REINTENTO_SEGUNDOS
        ):
            return None
        _geo_ultimo_intento = ahora
        try:
            import geoip2.database  # importación diferida: dependencia opcional
        except ImportError:
            _aviso_geo("geoip2_no_instalado")
            return None
        try:
            _geo_lector = geoip2.database.Reader(ruta)
        except Exception as error:
            _aviso_geo("geoip_db_invalida tipo=%s", type(error).__name__)
            _geo_lector = None
        return _geo_lector


def restablecer_geo() -> None:
    """Cierra y olvida el lector de geo; para pruebas y rotación de archivo."""
    global _geo_lector, _geo_ultimo_intento, _geo_aviso_emitido
    with _geo_lock:
        lector = _geo_lector
        _geo_lector = None
        _geo_ultimo_intento = None
    with _geo_aviso_lock:
        _geo_aviso_emitido = False
    if lector is not None:
        try:
            lector.close()
        except Exception:
            pass


def cerrar_geo() -> None:
    """Libera el lector de geo al apagar la aplicación."""
    restablecer_geo()


def _ip_publica(ip: str) -> ipaddress._BaseAddress | None:
    """IP global normalizada; None para vacías, privadas o inválidas."""
    try:
        direccion = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        return None
    if isinstance(direccion, ipaddress.IPv6Address) and direccion.ipv4_mapped:
        direccion = direccion.ipv4_mapped
    if not direccion.is_global:
        return None
    return direccion


def resolver_ciudad(
    ip: str = "", pais_cabecera: str = "", ciudad_cabecera: str = ""
) -> tuple[str, str]:
    """Devuelve `(pais, ciudad)` normalizados; ambos vacíos si no se sabe."""
    pais = _normalizar_pais(pais_cabecera)
    ciudad = _normalizar_ciudad(ciudad_cabecera)
    if pais and ciudad:
        return pais, ciudad
    lector = _obtener_lector()
    if lector is None:
        return pais, ciudad
    direccion = _ip_publica(ip)
    if direccion is None:
        return pais, ciudad
    try:
        registro = lector.city(str(direccion))
    except Exception:
        return pais, ciudad
    if not ciudad:
        datos_ciudad = getattr(registro, "city", None)
        ciudad = _normalizar_ciudad(getattr(datos_ciudad, "name", None))
        if not ciudad:
            nombres = getattr(datos_ciudad, "names", None) or {}
            ciudad = _normalizar_ciudad(
                nombres.get("en") or nombres.get("es") or ""
            )
    if not pais:
        pais = _normalizar_pais(
            getattr(getattr(registro, "country", None), "iso_code", None)
            or getattr(
                getattr(registro, "registered_country", None), "iso_code", None
            )
        )
    return pais, ciudad


def geo_disponible() -> bool:
    """True si hay base local o cabeceras de borde confiables configuradas.

    Las cabeceras `CF-IPCity`/`CF-IPCountry` solo se aceptan con la lista de
    proxies confiables (`VIE_TRUSTED_PROXIES`) y modo `cf-connecting-ip`; sin
    redes, un cliente que alcance el origen podría falsificarlas.
    """
    if _obtener_lector() is not None:
        return True
    return limitador.MODO_IP == "cf-connecting-ip" and bool(
        limitador.PROXIES_CONFIABLES
    )


def es_ruta_publica(path: str) -> bool:
    """Solo las páginas públicas anónimas cuentan como visitas web.

    La lista blanca es de coincidencia exacta: una barra final la redirige
    FastAPI antes de responder y no llega a `debe_contar` como 200.
    """
    return path in RUTAS_PUBLICAS


def _es_prefetch(cabeceras: Any) -> bool:
    proposito = " ".join(
        cabeceras.get(nombre, "") for nombre in ("sec-purpose", "purpose")
    ).lower()
    if "prefetch" in proposito or "prerender" in proposito:
        return True
    return str(cabeceras.get("x-moz", "")).strip().lower() == "prefetch"


def _es_bot(user_agent: str) -> bool:
    agente = (user_agent or "").strip()
    return not agente or bool(_BOTS_RE.search(agente))


def debe_contar(request: Any, respuesta: Any) -> bool:
    """Decide si una respuesta es una visita pública anónima contable."""
    if request.method != "GET":
        return False
    if respuesta.status_code != 200:
        return False
    tipo = (respuesta.headers.get("content-type") or "").lower()
    if not tipo.startswith("text/html"):
        return False
    if not es_ruta_publica(request.url.path):
        return False
    if request.cookies.get(SESSION_COOKIE):
        return False
    if _es_prefetch(request.headers):
        return False
    if _es_bot(request.headers.get("user-agent", "")):
        return False
    return True


def datos_de_visita(request: Any) -> tuple[str, str, str]:
    """Extrae IP y ciudad/país confiables antes de ir al hilo de fondo."""
    ip = limitador.ip_cliente(request)
    pais = ""
    ciudad = ""
    if limitador.cabecera_borde_confiable(request):
        paises = request.headers.getlist("cf-ipcountry")
        ciudades = request.headers.getlist("cf-ipcity")
        if len(paises) == 1:
            pais = _normalizar_pais(paises[0])
        if len(ciudades) == 1:
            ciudad = _normalizar_ciudad(ciudades[0])
    return ip, pais, ciudad


_pendientes: deque[tuple[datetime, str, str]] = deque()
_pendientes_lock = threading.Lock()
_volcado_lock = threading.Lock()
_descartadas = 0


def _hora_bucket(momento: datetime | None = None) -> datetime:
    base = momento or utcnow()
    return base.replace(minute=0, second=0, microsecond=0)


def _encolar(hora: datetime, pais: str, ciudad: str) -> bool:
    global _descartadas
    descartadas = 0
    with _pendientes_lock:
        if len(_pendientes) >= MAX_PENDIENTES:
            _descartadas += 1
            descartadas = _descartadas
        else:
            _pendientes.append((hora, pais, ciudad))
            return True
    if descartadas == 1 or descartadas % 256 == 0:
        _log.warning("visita_web_buffer_lleno descartadas=%s", descartadas)
    return False


def registrar_visita(
    ip: str = "",
    pais_cabecera: str = "",
    ciudad_cabecera: str = "",
    ahora: datetime | None = None,
) -> None:
    """Encola una visita resuelta; nunca lanza ni bloquea la respuesta."""
    try:
        try:
            pais, ciudad = resolver_ciudad(
                ip, pais_cabecera, ciudad_cabecera
            )
        except Exception:
            pais = _normalizar_pais(pais_cabecera)
            ciudad = _normalizar_ciudad(ciudad_cabecera)
        _encolar(_hora_bucket(ahora), pais, ciudad)
    except Exception as error:
        _log.warning("visita_web_registro_error tipo=%s", type(error).__name__)


def _insertar_por_dialecto(db: Session, dialecto: str, clave: tuple, cantidad: int) -> None:
    hora, pais, ciudad = clave
    if dialecto in ("postgresql", "sqlite"):
        insertar = pg_insert if dialecto == "postgresql" else sqlite_insert
        consulta = insertar(VisitaWebHora).values(
            hora_utc=hora,
            pais=pais,
            ciudad=ciudad,
            visitas=cantidad,
        )
        consulta = consulta.on_conflict_do_update(
            index_elements=["hora_utc", "pais", "ciudad"],
            set_={"visitas": VisitaWebHora.visitas + cantidad},
        )
        db.execute(consulta)
        return
    fila = db.get(VisitaWebHora, clave)
    if fila is None:
        db.add(
            VisitaWebHora(
                hora_utc=hora, pais=pais, ciudad=ciudad, visitas=cantidad
            )
        )
    else:
        fila.visitas = int(fila.visitas or 0) + cantidad


def restablecer_buffer() -> None:
    """Vacía el búfer en memoria sin tocar la base (pruebas y mantenimiento)."""
    global _descartadas
    with _pendientes_lock:
        _pendientes.clear()
        _descartadas = 0


_LOTE_VOLCADO = 200


def volcar_pendientes() -> int:
    """Vuelca el búfer acotado en una sesión propia y upsert por lotes ordenados.

    Devuelve las visitas escritas. Divide el volcado en tandas ordenadas por
    clave para evitar deadlocks entre réplicas y timeouts en picos de tráfico.
    Ante un error de base descarta solo las tandas pendientes (fail-open).
    """
    global _descartadas
    with _volcado_lock:
        with _pendientes_lock:
            if not _pendientes:
                return 0
            lote = list(_pendientes)
            _pendientes.clear()
        agrupado = sorted(Counter(lote).items())
        escritas = 0
        with SessionLocal() as db:
            dialecto = db.get_bind().dialect.name
            for inicio in range(0, len(agrupado), _LOTE_VOLCADO):
                tanda = agrupado[inicio : inicio + _LOTE_VOLCADO]
                visitas_tanda = sum(int(c) for _, c in tanda)
                try:
                    for clave, cantidad in tanda:
                        _insertar_por_dialecto(db, dialecto, clave, int(cantidad))
                    db.commit()
                    escritas += visitas_tanda
                except Exception as error:
                    try:
                        db.rollback()
                    except Exception:
                        pass
                    restantes = len(lote) - escritas
                    with _pendientes_lock:
                        _descartadas += restantes
                        descartadas = _descartadas
                    _log.warning(
                        "visita_web_volcado_error tipo=%s descartadas=%s total=%s",
                        type(error).__name__,
                        restantes,
                        descartadas,
                    )
                    return escritas
        return escritas


async def bucle_volcado() -> None:
    """Vuelca periódicamente el búfer; al cancelar vacía lo pendiente."""
    try:
        while True:
            await asyncio.sleep(INTERVALO_VOLCADO_SEGUNDOS)
            try:
                await asyncio.to_thread(volcar_pendientes)
            except Exception as error:
                _log.warning(
                    "visita_web_bucle_error tipo=%s", type(error).__name__
                )
    except asyncio.CancelledError:
        try:
            await asyncio.to_thread(volcar_pendientes)
        except Exception as error:
            _log.warning(
                "visita_web_bucle_error tipo=%s", type(error).__name__
            )
        raise


def _sumar_meses(momento: datetime, delta: int) -> datetime:
    total = momento.year * 12 + (momento.month - 1) + delta
    anio, mes_cero = divmod(total, 12)
    mes = mes_cero + 1
    dia = min(momento.day, calendar.monthrange(anio, mes)[1])
    return momento.replace(year=anio, month=mes, day=dia)


def _iso_utc(momento: datetime) -> str:
    if momento.tzinfo is not None:
        momento = momento.astimezone(timezone.utc).replace(tzinfo=None)
    return momento.replace(microsecond=0).isoformat(timespec="seconds") + "Z"


def normalizar_ventana(ventana: str | None) -> str:
    if ventana is None or not str(ventana).strip():
        return VENTANA_DEFECTO
    clave = str(ventana).strip().lower()
    if clave not in VENTANAS:
        raise VentanaInvalida(ventana)
    return clave


def _rango_ventana(
    ventana: str, ahora: datetime
) -> tuple[datetime, datetime, list[str], str]:
    if ventana == "diario":
        hora = ahora.replace(minute=0, second=0, microsecond=0)
        inicio = hora - timedelta(hours=23)
        fin = hora + timedelta(hours=1)
        claves = [
            _iso_utc(inicio + timedelta(hours=indice)) for indice in range(24)
        ]
        return inicio, fin, claves, "hora"
    if ventana == "semanal":
        hoy = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
        inicio = hoy - timedelta(days=6)
        fin = hoy + timedelta(days=1)
        claves = [
            (inicio + timedelta(days=indice)).strftime("%Y-%m-%d")
            for indice in range(7)
        ]
        return inicio, fin, claves, "dia"
    if ventana == "mensual":
        hoy = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
        inicio = hoy - timedelta(days=29)
        fin = hoy + timedelta(days=1)
        claves = [
            (inicio + timedelta(days=indice)).strftime("%Y-%m-%d")
            for indice in range(30)
        ]
        return inicio, fin, claves, "dia"
    primer_mes = ahora.replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )
    inicio = _sumar_meses(primer_mes, -11)
    fin = _sumar_meses(primer_mes, 1)
    meses = [_sumar_meses(inicio, indice) for indice in range(12)]
    claves = [f"{mes.year:04d}-{mes.month:02d}" for mes in meses]
    return inicio, fin, claves, "mes"


def _expresion_serie(db: Session, ventana: str):
    dialecto = db.get_bind().dialect.name
    if ventana == "diario":
        return VisitaWebHora.hora_utc
    if ventana in ("semanal", "mensual"):
        if dialecto == "postgresql":
            return func.to_char(VisitaWebHora.hora_utc, "YYYY-MM-DD")
        return func.strftime("%Y-%m-%d", VisitaWebHora.hora_utc)
    if dialecto == "postgresql":
        return func.to_char(VisitaWebHora.hora_utc, "YYYY-MM")
    return func.strftime("%Y-%m", VisitaWebHora.hora_utc)


def _clave_de_fila(ventana: str, valor: Any) -> str:
    if ventana == "diario":
        if isinstance(valor, datetime):
            return _iso_utc(valor.replace(minute=0, second=0, microsecond=0))
        texto = str(valor)
        try:
            return _iso_utc(
                datetime.fromisoformat(texto.replace("Z", "")).replace(
                    minute=0, second=0, microsecond=0
                )
            )
        except ValueError:
            return texto
    return str(valor)


def _porcentaje(parte: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(parte / total * 100, 1)


def _rango_anterior(
    clave_ventana: str, inicio: datetime, fin: datetime
) -> tuple[datetime, datetime]:
    """Periodo inmediatamente anterior de igual duración al mostrado."""
    if clave_ventana == "anual":
        return _sumar_meses(inicio, -12), inicio
    return inicio - (fin - inicio), inicio


def resumen(
    db: Session,
    ventana: str | None = None,
    *,
    ahora: datetime | None = None,
) -> dict:
    """Serie, métricas y ciudades agregadas de la ventana pedida (UTC).

    No devuelve IP ni datos por debajo de la agregación por hora/país/ciudad.
    `promedio` divide el total entre buckets de la serie, `pico` es el bucket
    con más visitas de página, `variacion_porcentaje` compara con el periodo
    anterior (None si aquel tenía 0) y `con_ciudad` resume la cobertura de
    ubicación conocida.
    """
    clave_ventana = normalizar_ventana(ventana)
    momento = ahora or utcnow()
    if momento.tzinfo is not None:
        momento = momento.astimezone(timezone.utc).replace(tzinfo=None)
    inicio, fin, claves, granularidad = _rango_ventana(clave_ventana, momento)
    rango = (
        VisitaWebHora.hora_utc >= inicio,
        VisitaWebHora.hora_utc < fin,
    )

    expresion = _expresion_serie(db, clave_ventana)
    filas_serie = (
        db.query(
            expresion.label("bucket"),
            func.coalesce(func.sum(VisitaWebHora.visitas), 0),
        )
        .filter(*rango)
        .group_by(expresion)
        .all()
    )
    por_bucket: dict[str, int] = {}
    for bucket, cantidad in filas_serie:
        clave = _clave_de_fila(clave_ventana, bucket)
        por_bucket[clave] = por_bucket.get(clave, 0) + int(cantidad or 0)
    serie = [
        {"clave": clave, "visitas": int(por_bucket.get(clave, 0))}
        for clave in claves
    ]

    filas_ciudad = (
        db.query(
            VisitaWebHora.pais,
            VisitaWebHora.ciudad,
            func.coalesce(func.sum(VisitaWebHora.visitas), 0),
        )
        .filter(*rango)
        .group_by(VisitaWebHora.pais, VisitaWebHora.ciudad)
        .all()
    )
    total = 0
    sin_ciudad = 0
    ciudades: list[tuple[str, str, int]] = []
    for pais, ciudad, cantidad in filas_ciudad:
        visitas = int(cantidad or 0)
        if visitas <= 0:
            continue
        total += visitas
        if (ciudad or "").strip():
            ciudades.append((str(pais or ""), str(ciudad), visitas))
        else:
            sin_ciudad += visitas
    ciudades.sort(key=lambda fila: (-fila[2], fila[1].casefold(), fila[0]))
    total_ciudades = len(ciudades)
    top = ciudades[:MAX_CIUDADES]
    resto = ciudades[MAX_CIUDADES:]
    respuesta_ciudades = [
        {
            "pais": pais,
            "ciudad": ciudad,
            "visitas": visitas,
            "porcentaje": _porcentaje(visitas, total),
        }
        for pais, ciudad, visitas in top
    ]
    otras = None
    if resto:
        visitas_resto = sum(fila[2] for fila in resto)
        otras = {
            "ciudades": len(resto),
            "visitas": visitas_resto,
            "porcentaje": _porcentaje(visitas_resto, total),
        }
    pico = max(serie, key=lambda fila: fila["visitas"], default={"clave": "", "visitas": 0})
    promedio = round(total / len(serie), 2) if serie else 0.0
    previo_inicio, previo_fin = _rango_anterior(clave_ventana, inicio, fin)
    total_anterior = int(
        db.query(func.coalesce(func.sum(VisitaWebHora.visitas), 0))
        .filter(
            VisitaWebHora.hora_utc >= previo_inicio,
            VisitaWebHora.hora_utc < previo_fin,
        )
        .scalar()
        or 0
    )
    variacion = (
        round((total - total_anterior) / total_anterior * 100, 1)
        if total_anterior > 0
        else None
    )
    con_ciudad = max(0, total - sin_ciudad)
    geo = geo_disponible()
    return {
        "ventana": clave_ventana,
        "desde": _iso_utc(inicio),
        "hasta": _iso_utc(momento),
        "granularidad": granularidad,
        "total": total,
        "ciudades_distintas": total_ciudades,
        "ciudades": respuesta_ciudades,
        "otras_ciudades": otras,
        "sin_ciudad": {
            "visitas": sin_ciudad,
            "porcentaje": _porcentaje(sin_ciudad, total),
        },
        "serie": serie,
        "promedio": promedio,
        "pico": {"clave": pico["clave"], "visitas": int(pico["visitas"])},
        "total_periodo_anterior": total_anterior,
        "variacion_porcentaje": variacion,
        "con_ciudad": {
            "visitas": con_ciudad,
            "porcentaje": _porcentaje(con_ciudad, total) if geo else 0.0,
        },
        "geo_disponible": geo,
        "hay_datos": total > 0,
    }


_CACHE_PUBLICA_LOCK = threading.Lock()
_CACHE_PUBLICA_RECARGA_LOCK = threading.Lock()
_CACHE_PUBLICA: dict[str, Any] = {"expira": 0.0, "valor": None}
CACHE_PUBLICA_SEGUNDOS = 60


def invalidar_cache_publica() -> None:
    """Descarta el resumen público en memoria (cambio de interruptor/pruebas)."""
    with _CACHE_PUBLICA_LOCK:
        _CACHE_PUBLICA["expira"] = 0.0
        _CACHE_PUBLICA["valor"] = None


def _copiar_publico(valor: dict[str, Any] | None) -> dict[str, Any] | None:
    """Entrega una copia para que el llamador no mute la caché compartida."""
    return dict(valor) if isinstance(valor, dict) else valor


def resumen_publico(
    db: Session, *, ahora: datetime | None = None
) -> dict[str, Any] | None:
    """Versión mínima para la landing: total y ciudades distintas anónimas.

    No publica nombres de ciudades, rutas, IP ni identificadores. Devuelve None
    si no hay datos; el llamador oculta la sección. Con `ahora` explícito no usa
    la caché en memoria (pruebas deterministas). La caché de 60 s es intencional:
    las visitas nuevas aparecen al expirar y el interruptor la invalida al
    cambiar.
    """
    def _calcular() -> dict[str, Any] | None:
        datos = resumen(db, VENTANA_DEFECTO, ahora=ahora)
        if not datos["hay_datos"]:
            return None
        mostrar_ciudades = bool(
            datos["geo_disponible"] and datos["ciudades_distintas"] > 0
        )
        return {
            "total": datos["total"],
            "ciudades_distintas": (
                datos["ciudades_distintas"] if mostrar_ciudades else 0
            ),
            "mostrar_ciudades": mostrar_ciudades,
            "desde": datos["desde"],
            "hasta": datos["hasta"],
        }

    if ahora is not None:
        return _calcular()

    with _CACHE_PUBLICA_LOCK:
        si_vigente = time.monotonic() < float(_CACHE_PUBLICA["expira"] or 0.0)
        if si_vigente:
            return _copiar_publico(_CACHE_PUBLICA["valor"])
    # Un solo hilo recalcula al expirar; los demás esperan y reutilizan el valor.
    with _CACHE_PUBLICA_RECARGA_LOCK:
        with _CACHE_PUBLICA_LOCK:
            expira_leido = float(_CACHE_PUBLICA["expira"] or 0.0)
            if time.monotonic() < expira_leido:
                return _copiar_publico(_CACHE_PUBLICA["valor"])
        try:
            valor = _calcular()
        except Exception:
            with _CACHE_PUBLICA_LOCK:
                _CACHE_PUBLICA["valor"] = None
                _CACHE_PUBLICA["expira"] = time.monotonic() + 5
            return None
        with _CACHE_PUBLICA_LOCK:
            if float(_CACHE_PUBLICA["expira"] or 0.0) != expira_leido:
                return None
            _CACHE_PUBLICA["valor"] = _copiar_publico(valor)
            _CACHE_PUBLICA["expira"] = time.monotonic() + CACHE_PUBLICA_SEGUNDOS
        return _copiar_publico(valor)


def purgar_visitas_antiguas(
    db: Session, *, ahora: datetime | None = None, meses: int = MESES_RETENCION
) -> int:
    """Borra agregados web anteriores al corte de retención."""
    momento = ahora or utcnow()
    if momento.tzinfo is not None:
        momento = momento.astimezone(timezone.utc).replace(tzinfo=None)
    # Corte determinista al día 1 del mes: se conserva el mes en curso y se
    # descartan completos los meses anteriores al plazo de retención.
    primer_dia = momento.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    corte = _sumar_meses(primer_dia, -int(meses))
    eliminadas = (
        db.query(VisitaWebHora)
        .filter(VisitaWebHora.hora_utc < corte)
        .delete(synchronize_session=False)
    )
    db.commit()
    return int(eliminadas or 0)
