"""Límites contra abuso: tasa por IP, intentos por ruta, correos y tamaño.

Soporta dos backends de estado:
- **Memoria local** (por defecto cuando `VIE_REDIS_URL` no está definida):
  suficiente para despliegues de una sola instancia.
- **Redis compartido** (`VIE_REDIS_URL`, #467): obligatorio antes de escalar a
  múltiples réplicas. Usa scripts Lua atómicos con TTL en todas las claves,
  timeouts acotados, circuit breaker corto y política explícita ante fallos
  (`VIE_RATE_LIMIT_REDIS_POLICY=fail_closed|fail_open`).

Este módulo no sustituye la protección volumétrica del borde (Railway).
"""
from __future__ import annotations

import ipaddress
import logging
import os
import posixpath
import secrets
import sys
import threading
import time
from collections import OrderedDict, deque
from itertools import islice
from math import ceil
from typing import Any
from urllib.parse import unquote, urlparse

from fastapi import HTTPException, Request
from starlette.responses import JSONResponse

from app import i18n
from app.utils import en_produccion


def _entero_entorno(nombre: str, defecto: int, minimo: int = 0) -> int:
    try:
        valor = int(os.environ.get(nombre, str(defecto)))
    except (TypeError, ValueError):
        return defecto
    return valor if valor >= minimo else defecto


def _modo_ip_entorno() -> str:
    valor = os.environ.get("VIE_CLIENT_IP_HEADER", "").strip().lower()
    return valor if valor in ("cf-connecting-ip", "x-forwarded-for", "x-real-ip") else ""


def _redes_confiables_entorno() -> tuple:
    redes = []
    for parte in os.environ.get("VIE_TRUSTED_PROXIES", "").split(","):
        texto = parte.strip()
        if not texto:
            continue
        try:
            redes.append(ipaddress.ip_network(texto, strict=False))
        except ValueError:
            continue
    return tuple(redes)


def _politica_redis_entorno(env=None) -> str:
    fuente = os.environ if env is None else env
    valor = str(fuente.get("VIE_RATE_LIMIT_REDIS_POLICY", "fail_closed")).strip().lower()
    return valor if valor in ("fail_closed", "fail_open") else "fail_closed"


def _timeout_redis_seg_entorno(env=None) -> float:
    fuente = os.environ if env is None else env
    try:
        ms = int(str(fuente.get("VIE_REDIS_TIMEOUT_MS", "500")).strip())
    except (TypeError, ValueError):
        ms = 500
    ms = max(50, min(5000, ms))
    return ms / 1000.0


def _prefijo_redis_entorno(env=None) -> str:
    fuente = os.environ if env is None else env
    bruto = str(fuente.get("VIE_REDIS_PREFIX", "vie:rl")).strip().strip(":")
    return bruto or "vie:rl"


HABILITADO = os.environ.get("VIE_RATE_LIMIT", "1") == "1"
LIMITE_GLOBAL_MAX = _entero_entorno("VIE_RATE_LIMIT_GLOBAL", 600, 0)
LIMITE_GLOBAL_VENTANA = _entero_entorno("VIE_RATE_LIMIT_GLOBAL_VENTANA", 60, 1)
MAX_CLAVES = _entero_entorno("VIE_RATE_LIMIT_MAX_CLAVES", 10_000, 1)
MAX_EVENTOS_POR_CLAVE = 1024
MAX_SOLICITUD_BYTES = _entero_entorno("VIE_MAX_REQUEST_BYTES", 32 * 1024 * 1024, 0)
MODO_IP = _modo_ip_entorno()
PROXY_HOPS = _entero_entorno("VIE_PROXY_HOPS", 1, 1)
PROXIES_CONFIABLES = _redes_confiables_entorno()
CONFIAR_PROXY = os.environ.get("VIE_PROXY_CONFIABLE", "").strip().lower() in (
    "1",
    "true",
    "si",
    "sí",
)

# Configuración del backend distribuido Redis (#467).
REDIS_URL = os.environ.get("VIE_REDIS_URL", "").strip()
REDIS_PREFIX = _prefijo_redis_entorno()
REDIS_TIMEOUT_SEG = _timeout_redis_seg_entorno()
POLITICA_REDIS = _politica_redis_entorno()
REDIS_GLOBAL_FAIL_CLOSED = os.environ.get(
    "VIE_RATE_LIMIT_REDIS_GLOBAL_FAIL_CLOSED", "0"
).strip().lower() in ("1", "true", "si", "sí")

_INTERVALO_PODA = 1024
_INTERVALO_PODA_PRESION = 64
_UMBRAL_PRESION = 0.8
_MAX_LIMPIEZA_POR_PASO = 64
_VENTANA_MAX_INTENTOS = 3600

_CB_UMBRAL_FALLOS = 3
_CB_COOLDOWN_SEG = 10.0
_INTERVALO_AVISO_REDIS_SEG = 30.0
_RETRY_AFTER_REDIS_CAIDO = 30

# Rutas donde un fallo de Redis bajo `fail_closed` debe bloquear con 503 en
# lugar de degradar, para evitar fuerza bruta sobre credenciales, 2FA o correos.
_RUTAS_CRITICAS = frozenset(
    {
        "login",
        "login-2fa",
        "2fa-me",
        "pw-me",
        "invitacion",
        "suscribirse-prueba",
        "verificar-prueba",
        "pase-visita-correo",
        "pase-paquete-correo",
    }
)

_intentos: OrderedDict[str, deque[float]] = OrderedDict()
_cubos: OrderedDict[str, list[float]] = OrderedDict()
_cupos_correo: OrderedDict[str, deque[float]] = OrderedDict()
_ultimo_correo: OrderedDict[str, float] = OrderedDict()
_lock = threading.Lock()
_aviso_lock = threading.Lock()
_redis_lock = threading.Lock()
_operaciones = 0
_aviso_sin_redes_emitido = False
_redis_cliente: Any = None
_redis_url_cliente: str = ""
_redis_scripts: dict[str, Any] = {}
_cb_fallos = 0
_cb_abierto_hasta = 0.0
_ultimo_aviso_redis = 0.0
_log = logging.getLogger("vie")

# --- Scripts Lua atómicos para Redis (todos fijan PEXPIRE en cada clave) ---

_LUA_VERIFICAR_INTENTOS = """
local key = KEYS[1]
local ahora = tonumber(ARGV[1])
local ventana = tonumber(ARGV[2])
local maximo = tonumber(ARGV[3])
local limite = ahora - ventana
redis.call('ZREMRANGEBYSCORE', key, '-inf', limite)
local cuenta = redis.call('ZCARD', key)
if cuenta == 0 then
  return 0
end
if cuenta >= maximo then
  local primero = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  if primero and #primero >= 2 then
    local espera_ms = tonumber(primero[2]) + ventana - ahora
    local espera = math.ceil(espera_ms / 1000.0)
    if espera < 1 then espera = 1 end
    return espera
  end
  return 1
end
return 0
"""

_LUA_REGISTRAR_INTENTO = """
local key = KEYS[1]
local ahora = tonumber(ARGV[1])
local max_ventana = tonumber(ARGV[2])
local max_eventos = tonumber(ARGV[3])
local miembro = ARGV[4]
redis.call('ZREMRANGEBYSCORE', key, '-inf', ahora - max_ventana)
redis.call('ZADD', key, ahora, miembro)
local cuenta = redis.call('ZCARD', key)
if cuenta > max_eventos then
  redis.call('ZREMRANGEBYRANK', key, 0, cuenta - max_eventos - 1)
end
redis.call('PEXPIRE', key, max_ventana)
return 1
"""

_LUA_RESERVAR_CORREO = """
local ahora = tonumber(ARGV[1])
local tiene_cd = tonumber(ARGV[2])
local cd_ms = tonumber(ARGV[3])
local max_eventos = tonumber(ARGV[4])
local max_ventana = tonumber(ARGV[5])
local miembro_base = ARGV[6]

local espera_ms = 0
local idx_clave = 1
if tiene_cd == 1 then
  local cd_key = KEYS[1]
  idx_clave = 2
  local inicio = tonumber(redis.call('GET', cd_key))
  if inicio then
    local transcurrido = ahora - inicio
    if transcurrido < cd_ms then
      local faltante = cd_ms - transcurrido
      if faltante > espera_ms then espera_ms = faltante end
    end
  end
end

local arg_i = 7
for k = idx_clave, #KEYS do
  local key = KEYS[k]
  local maximo = tonumber(ARGV[arg_i])
  local ventana = tonumber(ARGV[arg_i + 1])
  arg_i = arg_i + 2
  redis.call('ZREMRANGEBYSCORE', key, '-inf', ahora - ventana)
  local cuenta = redis.call('ZCARD', key)
  if cuenta >= maximo then
    local primero = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    if primero and #primero >= 2 then
      local faltante = tonumber(primero[2]) + ventana - ahora
      if faltante > espera_ms then espera_ms = faltante end
    elseif espera_ms < 1000 then
      espera_ms = 1000
    end
  end
end

if espera_ms > 0 then
  local espera = math.ceil(espera_ms / 1000.0)
  if espera < 1 then espera = 1 end
  return espera
end

if tiene_cd == 1 then
  redis.call('SET', KEYS[1], tostring(ahora), 'PX', cd_ms)
end

arg_i = 7
for k = idx_clave, #KEYS do
  local key = KEYS[k]
  local ventana = tonumber(ARGV[arg_i + 1])
  arg_i = arg_i + 2
  redis.call('ZADD', key, ahora, miembro_base .. ':' .. tostring(k))
  local cuenta = redis.call('ZCARD', key)
  if cuenta > max_eventos then
    redis.call('ZREMRANGEBYRANK', key, 0, cuenta - max_eventos - 1)
  end
  local ttl = math.max(ventana, max_ventana)
  redis.call('PEXPIRE', key, ttl)
end

return 0
"""

_LUA_CONSUMIR_GLOBAL = """
local key = KEYS[1]
local ahora = tonumber(ARGV[1])
local capacidad = tonumber(ARGV[2])
local ventana_ms = tonumber(ARGV[3])
local tasa = capacidad / (ventana_ms / 1000.0)
local datos = redis.call('HMGET', key, 'tokens', 'ultimo')
local tokens = tonumber(datos[1])
local ultimo = tonumber(datos[2])
if tokens == nil or ultimo == nil then
  tokens = capacidad
  ultimo = ahora
else
  local delta = math.max(0.0, (ahora - ultimo) / 1000.0)
  tokens = math.min(capacidad, tokens + delta * tasa)
end
if tokens < 1.0 then
  local espera = math.ceil((1.0 - tokens) / tasa)
  if espera < 1 then espera = 1 end
  redis.call('HSET', key, 'tokens', tostring(tokens), 'ultimo', tostring(ahora))
  redis.call('PEXPIRE', key, ventana_ms)
  return espera
end
redis.call('HSET', key, 'tokens', tostring(tokens - 1.0), 'ultimo', tostring(ahora))
redis.call('PEXPIRE', key, ventana_ms)
return 0
"""


def _ahora() -> float:
    return time.monotonic()


def _ahora_ms() -> int:
    return int(time.time() * 1000)


def redactar_url_redis(url: str) -> str:
    """Oculta usuario y contraseña de una URL de Redis antes de escribir en logs."""
    texto = (url or "").strip()
    if not texto:
        return ""
    try:
        parsed = urlparse(texto)
    except ValueError:
        return "***"
    if not parsed.scheme:
        return "***"
    try:
        puerto = parsed.port
    except ValueError:
        return f"{parsed.scheme}://***"
    host = parsed.hostname or ""
    sufijo_puerto = f":{puerto}" if puerto else ""
    ruta = parsed.path or ""
    if parsed.username is not None or parsed.password is not None:
        return f"{parsed.scheme}://***@{host}{sufijo_puerto}{ruta}"
    return f"{parsed.scheme}://{host}{sufijo_puerto}{ruta}"


def _es_host_interno_redis(host: str) -> bool:
    limpio = (host or "").strip().lower().strip("[]")
    return (
        limpio in ("localhost", "127.0.0.1", "::1")
        or limpio.endswith(".railway.internal")
    )


def validar_configuracion_redis(env=None) -> None:
    """Valida esquema, TLS en producción y registra la política de Redis."""
    fuente = os.environ if env is None else env
    url = str(fuente.get("VIE_REDIS_URL", REDIS_URL)).strip()
    if not url:
        return
    try:
        parsed = urlparse(url)
        _ = parsed.port
    except ValueError as exc:
        raise RuntimeError(
            "VIE_REDIS_URL tiene formato o puerto inválido."
        ) from exc
    esquema = (parsed.scheme or "").lower()
    if esquema not in ("redis", "rediss", "unix"):
        raise RuntimeError(
            "VIE_REDIS_URL tiene un esquema inválido; usa rediss://, redis:// o unix://."
        )
    permitir_sin_tls = str(
        fuente.get("VIE_REDIS_PERMITIR_SIN_TLS", "0")
    ).strip().lower() in ("1", "true", "si", "sí")
    if (
        en_produccion(fuente)
        and esquema == "redis"
        and not _es_host_interno_redis(parsed.hostname or "")
        and not permitir_sin_tls
    ):
        raise RuntimeError(
            "En producción VIE_REDIS_URL debe usar TLS (rediss://) o apuntar a "
            "un host privado (*.railway.internal). Si usas una VPC privada sin "
            "TLS define explícitamente VIE_REDIS_PERMITIR_SIN_TLS=1."
        )
    _log.info(
        "limitador_redis_configurado url=%s politica=%s timeout_ms=%s",
        redactar_url_redis(url),
        _politica_redis_entorno(fuente),
        int(round(_timeout_redis_seg_entorno(fuente) * 1000)),
    )


def configurar_redis(
    *,
    url: str | None = None,
    cliente: Any = None,
    politica: str | None = None,
    prefijo: str | None = None,
    timeout_seg: float | None = None,
    global_fail_closed: bool | None = None,
) -> None:
    """Reconfigura el backend de Redis en tiempo de ejecución (útil en pruebas)."""
    global REDIS_URL, POLITICA_REDIS, REDIS_PREFIX, REDIS_TIMEOUT_SEG
    global REDIS_GLOBAL_FAIL_CLOSED, _redis_cliente, _redis_url_cliente
    global _redis_scripts, _cb_fallos, _cb_abierto_hasta, _ultimo_aviso_redis
    with _redis_lock:
        if url is not None:
            REDIS_URL = url.strip()
        if politica is not None:
            POLITICA_REDIS = (
                politica if politica in ("fail_closed", "fail_open") else "fail_closed"
            )
        if prefijo is not None:
            REDIS_PREFIX = prefijo.strip().strip(":") or "vie:rl"
        if timeout_seg is not None:
            REDIS_TIMEOUT_SEG = max(0.05, min(5.0, float(timeout_seg)))
        if global_fail_closed is not None:
            REDIS_GLOBAL_FAIL_CLOSED = bool(global_fail_closed)
        _redis_cliente = cliente
        _redis_url_cliente = REDIS_URL if cliente is not None else ""
        _redis_scripts = {}
        _cb_fallos = 0
        _cb_abierto_hasta = 0.0
        _ultimo_aviso_redis = 0.0


def usa_redis() -> bool:
    """True cuando el backend distribuido de Redis está activo."""
    return bool(REDIS_URL or _redis_cliente is not None)


def estado_redis() -> dict[str, Any]:
    """Resumen seguro del backend del limitador para diagnóstico de plataforma."""
    with _redis_lock:
        abierto = _ahora() < _cb_abierto_hasta
        fallos = _cb_fallos
    activo = usa_redis()
    return {
        "backend": "redis" if activo else "memoria",
        "url_redactada": redactar_url_redis(REDIS_URL) if REDIS_URL else "",
        "politica": POLITICA_REDIS if activo else "local",
        "timeout_ms": int(round(REDIS_TIMEOUT_SEG * 1000)),
        "circuito_abierto": abierto,
        "fallos_consecutivos": fallos,
    }


def _obtener_cliente_redis() -> Any:
    global _redis_cliente, _redis_url_cliente, _redis_scripts
    with _redis_lock:
        if _redis_cliente is not None and (_redis_url_cliente == REDIS_URL or not REDIS_URL):
            return _redis_cliente
        url_actual = REDIS_URL
        timeout_actual = REDIS_TIMEOUT_SEG
    if not url_actual:
        return None
    import redis

    # Construir fuera del lock evita bloquear peticiones concurrentes durante
    # el parseo de URL o resolución inicial.
    nuevo_cliente = redis.Redis.from_url(
        url_actual,
        socket_connect_timeout=timeout_actual,
        socket_timeout=timeout_actual,
        retry_on_timeout=False,
        decode_responses=True,
    )
    with _redis_lock:
        if _redis_cliente is not None and _redis_url_cliente == url_actual:
            return _redis_cliente
        _redis_cliente = nuevo_cliente
        _redis_url_cliente = url_actual
        _redis_scripts = {}
        return _redis_cliente


def _circuito_abierto() -> bool:
    with _redis_lock:
        return _ahora() < _cb_abierto_hasta


def _registrar_exito_redis() -> None:
    global _cb_fallos, _cb_abierto_hasta
    with _redis_lock:
        _cb_fallos = 0
        _cb_abierto_hasta = 0.0


def _registrar_fallo_redis(exc: BaseException, operacion: str) -> None:
    global _cb_fallos, _cb_abierto_hasta, _ultimo_aviso_redis
    ahora = _ahora()
    emitir = False
    circuito = False
    with _redis_lock:
        _cb_fallos += 1
        if _cb_fallos >= _CB_UMBRAL_FALLOS:
            _cb_abierto_hasta = ahora + _CB_COOLDOWN_SEG
            circuito = True
        if ahora - _ultimo_aviso_redis >= _INTERVALO_AVISO_REDIS_SEG:
            _ultimo_aviso_redis = ahora
            emitir = True
    if emitir:
        _log.warning(
            "limitador_redis_error operacion=%s tipo=%s politica=%s circuito_abierto=%s",
            operacion,
            type(exc).__name__,
            POLITICA_REDIS,
            circuito,
        )


def _clave_redis(espacio: str, clave: str) -> str:
    return f"{REDIS_PREFIX}:{espacio}:{clave}"


def _eval_lua(cliente: Any, nombre: str, script: str, keys: list[str], args: list[Any]) -> Any:
    registrado = None
    with _redis_lock:
        registrado = _redis_scripts.get(nombre)
        if registrado is None and hasattr(cliente, "register_script"):
            registrado = cliente.register_script(script)
            _redis_scripts[nombre] = registrado
    if registrado is not None:
        return registrado(keys=keys, args=args)
    return cliente.eval(script, len(keys), *keys, *args)


def _es_ruta_critica(nombre: str) -> bool:
    return (
        nombre in _RUTAS_CRITICAS
        or nombre.startswith("login")
        or nombre.startswith("2fa")
        or nombre.startswith("pw-")
    )


def avisar_configuracion_proxy() -> None:
    """Avisa si la cabecera de IP configurada se ignora o se acepta sin redes."""
    if not MODO_IP:
        return
    if MODO_IP == "x-forwarded-for" and PROXY_HOPS > 1 and not PROXIES_CONFIABLES:
        _log.warning(
            "xff_saltos_sin_redes saltos=%s: se ignora X-Forwarded-For hasta "
            "definir VIE_TRUSTED_PROXIES",
            PROXY_HOPS,
        )
        return
    if not PROXIES_CONFIABLES and not CONFIAR_PROXY:
        _log.warning(
            "proxy_sin_confianza cabecera=%s: se ignora hasta definir "
            "VIE_TRUSTED_PROXIES o VIE_PROXY_CONFIABLE=1",
            MODO_IP,
        )
    elif not PROXIES_CONFIABLES and CONFIAR_PROXY:
        _log.warning(
            "proxy_confiable_sin_redes cabecera=%s: se acepta de cualquier peer; "
            "usalo solo detras del borde o define VIE_TRUSTED_PROXIES",
            MODO_IP,
        )
        if "--no-proxy-headers" not in sys.argv:
            _log.warning(
                "proxy_headers_uvicorn_activos cabecera=%s: arranca uvicorn con "
                "--no-proxy-headers o elimina VIE_PROXY_CONFIABLE",
                MODO_IP,
            )


def reiniciar() -> None:
    """Borra todos los contadores en memoria y reinicia el circuit breaker."""
    global _operaciones, _aviso_sin_redes_emitido
    global _cb_fallos, _cb_abierto_hasta, _ultimo_aviso_redis
    with _lock:
        _intentos.clear()
        _cubos.clear()
        _cupos_correo.clear()
        _ultimo_correo.clear()
        _operaciones = 0
    with _aviso_lock:
        _aviso_sin_redes_emitido = False
    with _redis_lock:
        _cb_fallos = 0
        _cb_abierto_hasta = 0.0
        _ultimo_aviso_redis = 0.0


def _identificador_peer(peer: str) -> str:
    """Clave estable para el peer: IP normalizada o literal del socket."""
    ip = _normalizar_ip(peer)
    if ip:
        return ip
    texto = (peer or "").strip().lower()
    if texto and len(texto) <= 64:
        return f"peer:{texto}"
    return "desconocida"


def _normalizar_ip(valor: str | None) -> str:
    if not valor:
        return ""
    texto = valor.strip()
    if not texto or len(texto) > 64:
        return ""
    if texto.startswith("[") and "]" in texto:
        texto = texto[1:texto.index("]")]
    try:
        direccion = ipaddress.ip_address(texto)
    except ValueError:
        return ""
    if isinstance(direccion, ipaddress.IPv6Address) and direccion.ipv4_mapped:
        direccion = direccion.ipv4_mapped
    return str(direccion)


def _peer(request: Request) -> str:
    return request.client.host if request.client else ""


def _ip_en_redes(ip: str) -> bool:
    if not ip or not PROXIES_CONFIABLES:
        return False
    try:
        direccion = ipaddress.ip_address(ip.strip())
    except ValueError:
        normalizada = _normalizar_ip(ip)
        if not normalizada:
            return False
        direccion = ipaddress.ip_address(normalizada)
    candidatas = [direccion]
    if isinstance(direccion, ipaddress.IPv6Address) and direccion.ipv4_mapped:
        candidatas.append(direccion.ipv4_mapped)
    elif isinstance(direccion, ipaddress.IPv4Address):
        candidatas.append(ipaddress.IPv6Address(f"::ffff:{direccion}"))
    return any(candidata in red for candidata in candidatas for red in PROXIES_CONFIABLES)


def _peer_confiable(peer: str) -> bool:
    if not PROXIES_CONFIABLES:
        return CONFIAR_PROXY
    return _ip_en_redes(peer)


def _ip_desde_cabecera(request: Request) -> str:
    if MODO_IP in ("cf-connecting-ip", "x-real-ip"):
        valores = request.headers.getlist(MODO_IP)
        if len(valores) != 1:
            return ""
        return _normalizar_ip(valores[0])
    if MODO_IP == "x-forwarded-for":
        if PROXY_HOPS > 1 and not PROXIES_CONFIABLES:
            return ""
        valores = request.headers.getlist("x-forwarded-for")
        if len(valores) != 1:
            return ""
        entradas = [parte.strip() for parte in valores[0].split(",")]
        if len(entradas) < PROXY_HOPS:
            return ""
        if PROXIES_CONFIABLES and PROXY_HOPS > 1:
            for salto in entradas[-(PROXY_HOPS - 1):]:
                if not _ip_en_redes(salto):
                    return ""
        return _normalizar_ip(entradas[-PROXY_HOPS])
    return ""


def _advertir_uso_sin_redes() -> None:
    global _aviso_sin_redes_emitido
    with _aviso_lock:
        if _aviso_sin_redes_emitido:
            return
        _aviso_sin_redes_emitido = True
    _log.warning(
        "proxy_sin_redes_en_uso cabecera=%s: se acepta de cualquier peer; "
        "usalo solo detras del borde o define VIE_TRUSTED_PROXIES",
        MODO_IP,
    )


def ip_socket(request: Request) -> str:
    """IP del socket directo (sin cabeceras de proxy), para auditoría."""
    return _identificador_peer(_peer(request))


def ip_cliente(request: Request) -> str:
    """IP del cliente según la política de proxy configurada."""
    peer = _peer(request)
    if not MODO_IP:
        return _identificador_peer(peer)
    if not _peer_confiable(peer):
        return _identificador_peer(peer)
    if CONFIAR_PROXY and not PROXIES_CONFIABLES:
        _advertir_uso_sin_redes()
    ip = _ip_desde_cabecera(request)
    if ip:
        return ip
    return _identificador_peer(peer)


def cabecera_borde_confiable(request: Request) -> bool:
    """Indica si el peer puede dictar cabeceras de ciudad de Cloudflare."""
    if MODO_IP != "cf-connecting-ip" or not PROXIES_CONFIABLES:
        return False
    return _peer_confiable(_peer(request))


def ruta_sin_limite(path: str) -> bool:
    """Rutas que no consumen el límite global: /health, /i18n y /static."""
    limpio = unquote(path or "").replace("\\", "/")
    normalizado = posixpath.normpath("/" + limpio.lstrip("/"))
    return (
        normalizado in ("/health", "/i18n")
        or normalizado.startswith("/i18n/")
        or normalizado == "/static"
        or normalizado.startswith("/static/")
    )


def _clave(request: Request, nombre: str) -> str:
    return f"{nombre}:{ip_cliente(request)}"


def _limpiar_intentos(ahora: float) -> None:
    """Poda acotada de claves vencidas entre las primeras de la cola LRU."""
    limite = ahora - _VENTANA_MAX_INTENTOS
    for clave, dq in list(islice(_intentos.items(), _MAX_LIMPIEZA_POR_PASO)):
        if not dq or dq[-1] < limite:
            del _intentos[clave]


def _limpiar_cubos(ahora: float) -> None:
    """Poda acotada de cubos inactivos entre los primeros de la cola LRU."""
    if LIMITE_GLOBAL_MAX <= 0:
        _cubos.clear()
        return
    ventana = float(max(1, LIMITE_GLOBAL_VENTANA))
    for ip, cubo in list(islice(_cubos.items(), _MAX_LIMPIEZA_POR_PASO)):
        _, ultimo = cubo
        if (ahora - ultimo) >= ventana:
            del _cubos[ip]


def _limpiar_cupos_correo(ahora: float) -> None:
    """Poda acotada de cupos de correo y cooldowns vencidos (cola LRU)."""
    limite = ahora - _VENTANA_MAX_INTENTOS
    for clave, dq in list(islice(_cupos_correo.items(), _MAX_LIMPIEZA_POR_PASO)):
        while dq and dq[0] < limite:
            dq.popleft()
        if not dq:
            del _cupos_correo[clave]
    for clave, inicio in list(
        islice(_ultimo_correo.items(), _MAX_LIMPIEZA_POR_PASO)
    ):
        if ahora - inicio >= _VENTANA_MAX_INTENTOS:
            del _ultimo_correo[clave]


def _podar_si_toca(ahora: float) -> None:
    global _operaciones
    _operaciones += 1
    umbral = int(MAX_CLAVES * _UMBRAL_PRESION)
    presion = (
        len(_intentos) >= umbral
        or len(_cubos) >= umbral
        or len(_cupos_correo) >= umbral
        or len(_ultimo_correo) >= umbral
    )
    intervalo = _INTERVALO_PODA_PRESION if presion else _INTERVALO_PODA
    if _operaciones % intervalo == 0:
        _limpiar_intentos(ahora)
        _limpiar_cubos(ahora)
        _limpiar_cupos_correo(ahora)


def limpiar_expirados(ahora: float | None = None) -> None:
    """Limpia claves vencidas en memoria; útil para pruebas y mantenimiento."""
    momento = _ahora() if ahora is None else ahora
    with _lock:
        _limpiar_intentos(momento)
        _limpiar_cubos(momento)
        _limpiar_cupos_correo(momento)


def _verificar_limite_memoria(k: str, max_intentos: int, ventana_seg: int) -> None:
    ahora = _ahora()
    with _lock:
        dq = _intentos.get(k)
        if dq is None:
            return
        while dq and dq[0] < ahora - ventana_seg:
            dq.popleft()
        if not dq:
            _intentos.pop(k, None)
            return
        if len(dq) >= max_intentos:
            espera = max(1, int(ceil(dq[0] + ventana_seg - ahora)))
            raise HTTPException(
                429,
                "error.api.demasiados_intentos",
                headers={"Retry-After": str(espera)},
            )


def _registrar_intento_memoria(k: str) -> None:
    ahora = _ahora()
    with _lock:
        _podar_si_toca(ahora)
        dq = _intentos.get(k)
        if dq is None:
            if len(_intentos) >= MAX_CLAVES:
                _intentos.popitem(last=False)
            dq = deque()
            _intentos[k] = dq
        else:
            _intentos.move_to_end(k)
        while dq and dq[0] < ahora - _VENTANA_MAX_INTENTOS:
            dq.popleft()
        dq.append(ahora)
        while len(dq) > MAX_EVENTOS_POR_CLAVE:
            dq.popleft()
        while len(_intentos) > MAX_CLAVES:
            _intentos.popitem(last=False)


def _lanzar_503_limitador() -> None:
    raise HTTPException(
        503,
        "error.api.limitador_no_disponible",
        headers={"Retry-After": str(_RETRY_AFTER_REDIS_CAIDO)},
    )


def verificar_limite(request: Request, nombre: str, max_intentos: int, ventana_seg: int) -> None:
    """Lanza 429 con Retry-After si ya se superó el máximo de intentos.

    Con `VIE_REDIS_URL` activa, consulta Redis vía script Lua atómico. Ante
    fallo o circuit breaker abierto:
    - Rutas críticas (`login`, `login-2fa`, `2fa-me`, `pw-me`, `invitacion`,
      pruebas y correo) bajo `fail_closed` responden `503` traducido.
    - Bajo `fail_open` o en rutas no críticas, degrada al limitador acotado en
      memoria local (nunca desactiva el límite en silencio).
    """
    if not HABILITADO:
        return
    max_intentos = min(max_intentos, MAX_EVENTOS_POR_CLAVE)
    k = _clave(request, nombre)
    if usa_redis():
        if _circuito_abierto():
            if POLITICA_REDIS == "fail_closed" and _es_ruta_critica(nombre):
                _lanzar_503_limitador()
            _verificar_limite_memoria(k, max_intentos, ventana_seg)
            return
        try:
            cliente = _obtener_cliente_redis()
            espera = int(
                _eval_lua(
                    cliente,
                    "verificar_intentos",
                    _LUA_VERIFICAR_INTENTOS,
                    [_clave_redis("int", k)],
                    [_ahora_ms(), int(ventana_seg * 1000), int(max_intentos)],
                )
            )
            _registrar_exito_redis()
        except Exception as exc:
            _registrar_fallo_redis(exc, "verificar_limite")
            if POLITICA_REDIS == "fail_closed" and _es_ruta_critica(nombre):
                _lanzar_503_limitador()
            _verificar_limite_memoria(k, max_intentos, ventana_seg)
            return
        if espera > 0:
            raise HTTPException(
                429,
                "error.api.demasiados_intentos",
                headers={"Retry-After": str(espera)},
            )
        return
    _verificar_limite_memoria(k, max_intentos, ventana_seg)


def registrar_intento(request: Request, nombre: str) -> None:
    """Suma un intento (fallos de login/clave o cada escaneo)."""
    if not HABILITADO:
        return
    k = _clave(request, nombre)
    if usa_redis():
        if _circuito_abierto():
            _registrar_intento_memoria(k)
            return
        try:
            cliente = _obtener_cliente_redis()
            ahora_ms = _ahora_ms()
            miembro = f"{ahora_ms}:{secrets.token_hex(6)}"
            _eval_lua(
                cliente,
                "registrar_intento",
                _LUA_REGISTRAR_INTENTO,
                [_clave_redis("int", k)],
                [
                    ahora_ms,
                    _VENTANA_MAX_INTENTOS * 1000,
                    MAX_EVENTOS_POR_CLAVE,
                    miembro,
                ],
            )
            _registrar_exito_redis()
            return
        except Exception as exc:
            _registrar_fallo_redis(exc, "registrar_intento")
            _registrar_intento_memoria(k)
            return
    _registrar_intento_memoria(k)


def _reservar_envio_correo_memoria(
    claves: list[tuple[str, int, int]],
    *,
    cooldown_clave: str | None = None,
    cooldown_seg: int = 0,
    ahora: float | None = None,
) -> int | None:
    momento = _ahora() if ahora is None else float(ahora)
    with _lock:
        espera = 0.0
        if cooldown_clave and cooldown_seg > 0:
            inicio = _ultimo_correo.get(cooldown_clave)
            if inicio is not None:
                _ultimo_correo.move_to_end(cooldown_clave)
                transcurrido = momento - inicio
                if transcurrido < cooldown_seg:
                    espera = max(espera, cooldown_seg - transcurrido)
        for clave, maximo, ventana_seg in claves:
            if maximo <= 0:
                continue
            dq = _cupos_correo.get(clave)
            if dq is None:
                continue
            _cupos_correo.move_to_end(clave)
            limite = momento - ventana_seg
            while dq and dq[0] < limite:
                dq.popleft()
            if not dq:
                _cupos_correo.pop(clave, None)
                continue
            if len(dq) >= maximo:
                espera = max(espera, dq[0] + ventana_seg - momento)
        if espera > 0:
            return max(1, int(ceil(espera)))
        necesita_cupo = len(_cupos_correo) >= MAX_CLAVES and any(
            maximo > 0 and clave not in _cupos_correo
            for clave, maximo, _ in claves
        )
        necesita_cooldown = (
            bool(cooldown_clave and cooldown_seg > 0)
            and cooldown_clave not in _ultimo_correo
            and len(_ultimo_correo) >= MAX_CLAVES
        )
        if necesita_cupo or necesita_cooldown:
            _limpiar_cupos_correo(momento)
        for clave, maximo, ventana_seg in claves:
            if maximo <= 0:
                continue
            dq = _cupos_correo.get(clave)
            if dq is None:
                while len(_cupos_correo) >= MAX_CLAVES:
                    _cupos_correo.popitem(last=False)
                dq = deque()
                _cupos_correo[clave] = dq
            else:
                _cupos_correo.move_to_end(clave)
            dq.append(momento)
            while len(dq) > MAX_EVENTOS_POR_CLAVE:
                dq.popleft()
        if cooldown_clave and cooldown_seg > 0:
            if cooldown_clave not in _ultimo_correo:
                while len(_ultimo_correo) >= MAX_CLAVES:
                    _ultimo_correo.popitem(last=False)
            _ultimo_correo[cooldown_clave] = momento
            _ultimo_correo.move_to_end(cooldown_clave)
        return None


def reservar_envio_correo(
    claves: list[tuple[str, int, int]],
    *,
    cooldown_clave: str | None = None,
    cooldown_seg: int = 0,
    ahora: float | None = None,
) -> int | None:
    """Reserva cupos de envío de correo o devuelve los segundos de espera.

    `claves` contiene `(clave, máximo, ventana_seg)` y se evalúan todas
    atómicamente (en memoria bajo `_lock` o en Redis con un solo script Lua)
    antes de registrar el envío: si una está llena no se consume ninguna.
    Bajo `VIE_RATE_LIMIT_REDIS_POLICY=fail_closed`, un entero devuelto también
    puede corresponder a `_RETRY_AFTER_REDIS_CAIDO` (30 s) si Redis no responde,
    para retener envíos de correo de forma conservadora.
    """
    if not HABILITADO:
        return None
    if not claves and not (cooldown_clave and cooldown_seg > 0):
        return None
    acotadas: dict[str, tuple[int, int]] = {}
    for clave, maximo, ventana_seg in claves:
        if maximo <= 0:
            continue
        ventana = min(max(1, int(ventana_seg)), _VENTANA_MAX_INTENTOS)
        actual = acotadas.get(clave)
        if (
            actual is None
            or maximo < actual[0]
            or (maximo == actual[0] and ventana > actual[1])
        ):
            acotadas[clave] = (maximo, ventana)
    claves = [
        (clave, maximo, ventana)
        for clave, (maximo, ventana) in acotadas.items()
    ]
    if cooldown_seg > 0:
        cooldown_seg = min(cooldown_seg, _VENTANA_MAX_INTENTOS)

    if usa_redis():
        if _circuito_abierto():
            if POLITICA_REDIS == "fail_closed":
                return _RETRY_AFTER_REDIS_CAIDO
            return _reservar_envio_correo_memoria(
                claves,
                cooldown_clave=cooldown_clave,
                cooldown_seg=cooldown_seg,
                ahora=ahora,
            )
        try:
            cliente = _obtener_cliente_redis()
            ahora_ms = _ahora_ms() if ahora is None else int(float(ahora) * 1000)
            tiene_cd = 1 if (cooldown_clave and cooldown_seg > 0) else 0
            keys: list[str] = []
            if tiene_cd:
                keys.append(_clave_redis("mail_cd", str(cooldown_clave)))
            args: list[Any] = [
                ahora_ms,
                tiene_cd,
                int(cooldown_seg * 1000) if tiene_cd else 0,
                MAX_EVENTOS_POR_CLAVE,
                _VENTANA_MAX_INTENTOS * 1000,
                f"{ahora_ms}:{secrets.token_hex(6)}",
            ]
            for clave, maximo, ventana_seg in claves:
                keys.append(_clave_redis("mail", clave))
                args.append(int(maximo))
                args.append(int(ventana_seg * 1000))
            espera = int(
                _eval_lua(
                    cliente,
                    "reservar_correo",
                    _LUA_RESERVAR_CORREO,
                    keys,
                    args,
                )
            )
            _registrar_exito_redis()
            return espera if espera > 0 else None
        except Exception as exc:
            _registrar_fallo_redis(exc, "reservar_envio_correo")
            if POLITICA_REDIS == "fail_closed":
                return _RETRY_AFTER_REDIS_CAIDO
            return _reservar_envio_correo_memoria(
                claves,
                cooldown_clave=cooldown_clave,
                cooldown_seg=cooldown_seg,
                ahora=ahora,
            )

    return _reservar_envio_correo_memoria(
        claves,
        cooldown_clave=cooldown_clave,
        cooldown_seg=cooldown_seg,
        ahora=ahora,
    )


def reservar_cupo(
    clave: str,
    maximo: int,
    ventana_seg: int,
    *,
    ahora: float | None = None,
) -> int | None:
    """Reserva un evento en una sola clave; ver `reservar_envio_correo`."""
    return reservar_envio_correo(
        [(clave, maximo, ventana_seg)], ahora=ahora
    )


def limpiar_cupos_correo(
    ahora: float | None = None, *, max_ventana: int = _VENTANA_MAX_INTENTOS
) -> None:
    """Poda cupos de correo vencidos en memoria; útil para pruebas."""
    momento = _ahora() if ahora is None else float(ahora)
    with _lock:
        for clave in list(_cupos_correo):
            dq = _cupos_correo[clave]
            limite = momento - max_ventana
            while dq and dq[0] < limite:
                dq.popleft()
            if not dq:
                del _cupos_correo[clave]
        for clave, inicio in list(_ultimo_correo.items()):
            if momento - inicio >= max_ventana:
                del _ultimo_correo[clave]


def _consumir_global_memoria(ip: str) -> int | None:
    ahora = _ahora()
    capacidad = float(LIMITE_GLOBAL_MAX)
    tasa = capacidad / float(max(1, LIMITE_GLOBAL_VENTANA))
    with _lock:
        _podar_si_toca(ahora)
        cubo = _cubos.get(ip)
        if cubo is None:
            if len(_cubos) >= MAX_CLAVES:
                _cubos.popitem(last=False)
            tokens = capacidad
            ultimo = ahora
        else:
            tokens, ultimo = cubo
            tokens = min(capacidad, tokens + max(0.0, ahora - ultimo) * tasa)
        if tokens < 1.0:
            espera = max(1, int(ceil((1.0 - tokens) / tasa)))
            cubo[0] = tokens
            cubo[1] = ahora
            _cubos.move_to_end(ip)
            return espera
        if cubo is None:
            _cubos[ip] = [tokens - 1.0, ahora]
        else:
            cubo[0] = tokens - 1.0
            cubo[1] = ahora
            _cubos.move_to_end(ip)
        return None


def consumir_global(request: Request) -> int | None:
    """Consume un token del límite global por IP (token bucket).

    En modo Redis usa un script Lua atómico con `PEXPIRE`; ante fallo o
    circuit breaker abierto degrada al token bucket local en memoria (o
    bloquea con 30 s solo si `VIE_RATE_LIMIT_REDIS_GLOBAL_FAIL_CLOSED=1`).
    """
    if not HABILITADO or LIMITE_GLOBAL_MAX <= 0:
        return None
    ip = ip_cliente(request)
    if usa_redis():
        if _circuito_abierto():
            if REDIS_GLOBAL_FAIL_CLOSED:
                return _RETRY_AFTER_REDIS_CAIDO
            return _consumir_global_memoria(ip)
        try:
            cliente = _obtener_cliente_redis()
            ventana_ms = max(1, LIMITE_GLOBAL_VENTANA) * 1000
            espera = int(
                _eval_lua(
                    cliente,
                    "consumir_global",
                    _LUA_CONSUMIR_GLOBAL,
                    [_clave_redis("glb", ip)],
                    [_ahora_ms(), float(LIMITE_GLOBAL_MAX), ventana_ms],
                )
            )
            _registrar_exito_redis()
            return espera if espera > 0 else None
        except Exception as exc:
            _registrar_fallo_redis(exc, "consumir_global")
            if REDIS_GLOBAL_FAIL_CLOSED:
                return _RETRY_AFTER_REDIS_CAIDO
            return _consumir_global_memoria(ip)
    return _consumir_global_memoria(ip)


class _SolicitudDemasiadoGrande(Exception):
    """Señal interna del middleware para cortar un cuerpo demasiado grande."""


def _largo_declarado(scope) -> int | None:
    encabezados = scope.get("headers", [])
    if any(nombre.lower() == b"transfer-encoding" for nombre, _ in encabezados):
        return None
    mayor = None
    for nombre, valor in encabezados:
        if nombre.lower() != b"content-length":
            continue
        try:
            largo = int(valor.decode("latin1").strip())
        except (ValueError, UnicodeDecodeError):
            continue
        if largo >= 0 and (mayor is None or largo > mayor):
            mayor = largo
    return mayor


async def _responder_413(scope, receive, send) -> None:
    detalle = i18n.traducir(
        i18n.idioma_de_scope(scope),
        "error.solicitud_excede_tamano",
    )
    respuesta = JSONResponse(
        {"detail": detalle},
        status_code=413,
    )
    await respuesta(scope, receive, send)


class LimiteSolicitudMiddleware:
    """Rechaza con 413 solicitudes que superen `MAX_SOLICITUD_BYTES`."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http" or MAX_SOLICITUD_BYTES <= 0:
            await self.app(scope, receive, send)
            return
        limite = MAX_SOLICITUD_BYTES
        declarado = _largo_declarado(scope)
        if declarado is not None and declarado > limite:
            await _responder_413(scope, receive, send)
            return
        total = 0
        excedido = False
        respuesta_iniciada = False
        respuesta_terminada = False
        respondido_413 = False
        estado_enviado = None

        async def responder_413():
            nonlocal respondido_413, respuesta_iniciada
            if respondido_413 or respuesta_iniciada:
                return
            respondido_413 = True
            respuesta_iniciada = True
            await _responder_413(scope, receive, send)

        async def recibir():
            nonlocal total, excedido
            mensaje = await receive()
            if mensaje.get("type") == "http.request":
                total += len(mensaje.get("body", b""))
                if total > limite:
                    excedido = True
                    raise _SolicitudDemasiadoGrande()
            return mensaje

        async def enviar(mensaje):
            nonlocal respuesta_iniciada, respuesta_terminada, estado_enviado
            if respondido_413 or (excedido and not respuesta_iniciada):
                return
            if mensaje.get("type") == "http.response.start":
                respuesta_iniciada = True
                estado_enviado = mensaje.get("status")
            elif mensaje.get("type") == "http.response.body" and not mensaje.get("more_body"):
                respuesta_terminada = True
            await send(mensaje)

        try:
            await self.app(scope, recibir, enviar)
        except _SolicitudDemasiadoGrande:
            if not respuesta_iniciada:
                await responder_413()
                return
            if not respuesta_terminada:
                _log.warning(
                    "solicitud_excedida_con_respuesta_iniciada status=%s",
                    estado_enviado,
                )
                try:
                    await send({"type": "http.response.body", "body": b"", "more_body": False})
                except Exception:
                    _log.debug("respuesta_ya_cerrada status=%s", estado_enviado)
        if excedido and not respuesta_iniciada:
            await responder_413()
