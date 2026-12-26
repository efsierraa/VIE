"""Límites en memoria contra abuso: tasa por IP, intentos por ruta y tamaño.

El despliegue gratuito es una sola instancia; si se escala a varias, los
contadores deben compartirse en un almacén externo (Redis o similar). Este
módulo no sustituye la protección volumétrica del borde (Railway).
"""
from __future__ import annotations

import ipaddress
import logging
import os
import posixpath
import sys
import threading
import time
from collections import OrderedDict, deque
from itertools import islice
from math import ceil
from urllib.parse import unquote

from fastapi import HTTPException, Request
from starlette.responses import JSONResponse

from app import i18n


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

_INTERVALO_PODA = 1024
_INTERVALO_PODA_PRESION = 64
_UMBRAL_PRESION = 0.8
_MAX_LIMPIEZA_POR_PASO = 64
_VENTANA_MAX_INTENTOS = 3600

_intentos: OrderedDict[str, deque[float]] = OrderedDict()
_cubos: OrderedDict[str, list[float]] = OrderedDict()
_cupos_correo: OrderedDict[str, deque[float]] = OrderedDict()
_ultimo_correo: OrderedDict[str, float] = OrderedDict()
_lock = threading.Lock()
_aviso_lock = threading.Lock()
_operaciones = 0
_aviso_sin_redes_emitido = False
_log = logging.getLogger("vie")


def _ahora() -> float:
    return time.monotonic()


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
    """Borra todos los contadores en memoria (para pruebas y mantenimiento)."""
    global _operaciones, _aviso_sin_redes_emitido
    with _lock:
        _intentos.clear()
        _cubos.clear()
        _cupos_correo.clear()
        _ultimo_correo.clear()
        _operaciones = 0
    with _aviso_lock:
        _aviso_sin_redes_emitido = False


def _identificador_peer(peer: str) -> str:
    """Clave estable para el peer: IP normalizada o literal del socket.

    `testclient` y otros nombres de socket locales no son IPs; se conservan
    como literales para no mezclarlos con peers distintos. Si el servidor no
    entrega `client`, no hay identidad disponible y todas esas solicitudes
    comparten `desconocida` (uvicorn siempre lo entrega).
    """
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
    """Indica si se acepta la cabecera de IP presentada por este peer.

    Con `VIE_TRUSTED_PROXIES` solo se aceptan esos peers. Sin redes, la
    cabecera solo se acepta si `VIE_PROXY_CONFIABLE=1` declara explícitamente
    que el servicio está detrás de un borde confiable; por defecto se ignora.
    """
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
        # Con más de un salto no se puede distinguir qué entradas anexó el
        # borde sin redes confiables: se ignora la cabecera completa.
        if PROXY_HOPS > 1 and not PROXIES_CONFIABLES:
            return ""
        valores = request.headers.getlist("x-forwarded-for")
        # Varias cabeceras X-Forwarded-For permiten dejar una entrada del
        # cliente a la derecha; solo se acepta una cabecera con la lista.
        if len(valores) != 1:
            return ""
        entradas = [parte.strip() for parte in valores[0].split(",")]
        if len(entradas) < PROXY_HOPS:
            return ""
        # Las entradas a la derecha del cliente son proxies intermedios (el
        # peer del socket no aparece en X-Forwarded-For): deben pertenecer a
        # las redes confiables cuando hay redes configuradas.
        if PROXIES_CONFIABLES and PROXY_HOPS > 1:
            for salto in entradas[-(PROXY_HOPS - 1):]:
                if not _ip_en_redes(salto):
                    return ""
        # Los proxies confiables anexan sus entradas por la derecha; la primera
        # entrada la puede escribir el cliente y no se usa nunca.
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
    """IP del cliente según la política de proxy configurada.

    Sin `VIE_CLIENT_IP_HEADER` se usa la IP del socket y se ignoran todas las
    cabeceras: un cliente no puede falsificar su IP. Detrás de un proxy
    confiable se lee la cabecera configurada; con X-Forwarded-For se cuentan
    los saltos confiables desde la derecha, nunca la primera entrada. Si la
    cabecera falta, se repite o no es una IP válida, se usa la IP del socket.
    """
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
    """Indica si el peer puede dictar cabeceras de ciudad de Cloudflare.

    Solo aplica en modo `cf-connecting-ip`; reutiliza la misma política de
    confianza que `ip_cliente`: con `VIE_TRUSTED_PROXIES` solo esos peers; sin
    redes solo si `VIE_PROXY_CONFIABLE=1` lo declara. Las cabeceras de ciudad
    además exigen `VIE_TRUSTED_PROXIES` en `estadisticas_web.datos_de_visita`.
    """
    if MODO_IP != "cf-connecting-ip":
        return False
    peer = _peer(request)
    if not _peer_confiable(peer):
        return False
    if CONFIAR_PROXY and not PROXIES_CONFIABLES:
        _advertir_uso_sin_redes()
    return True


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
    """Limpia claves vencidas; útil para pruebas y mantenimiento."""
    momento = _ahora() if ahora is None else ahora
    with _lock:
        _limpiar_intentos(momento)
        _limpiar_cubos(momento)
        _limpiar_cupos_correo(momento)


def verificar_limite(request: Request, nombre: str, max_intentos: int, ventana_seg: int) -> None:
    """Lanza 429 con Retry-After si ya se superó el máximo de intentos.

    `max_intentos` es un literal de código de los llamadores (máximo actual
    120) y debe quedar por debajo de `MAX_EVENTOS_POR_CLAVE` (1024), el tope de
    memoria por clave; no proviene de variables de entorno.
    """
    if not HABILITADO:
        return
    # Si un futuro llamador pide más que el tope de memoria, se aplica el
    # tope en vez de desactivar el límite silenciosamente.
    max_intentos = min(max_intentos, MAX_EVENTOS_POR_CLAVE)
    k = _clave(request, nombre)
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


def registrar_intento(request: Request, nombre: str) -> None:
    """Suma un intento (fallos de login/clave o cada escaneo)."""
    if not HABILITADO:
        return
    k = _clave(request, nombre)
    ahora = _ahora()
    with _lock:
        _podar_si_toca(ahora)
        dq = _intentos.get(k)
        if dq is None:
            # Evicción LRU O(1): la limpieza de vencidas corre en la poda
            # periódica para que rotar IPs no vuelva cara cada solicitud.
            if len(_intentos) >= MAX_CLAVES:
                _intentos.popitem(last=False)
            dq = deque()
            _intentos[k] = dq
        else:
            _intentos.move_to_end(k)
        while dq and dq[0] < ahora - _VENTANA_MAX_INTENTOS:
            dq.popleft()
        dq.append(ahora)
        # Se conservan los últimos MAX_EVENTOS_POR_CLAVE intentos; con
        # max_intentos <= MAX_EVENTOS_POR_CLAVE (validado en verificar_limite)
        # la cola alcanza para decidir cualquier ventana. popleft descarta el
        # evento más antiguo, no el más reciente.
        while len(dq) > MAX_EVENTOS_POR_CLAVE:
            dq.popleft()
        while len(_intentos) > MAX_CLAVES:
            _intentos.popitem(last=False)


def reservar_envio_correo(
    claves: list[tuple[str, int, int]],
    *,
    cooldown_clave: str | None = None,
    cooldown_seg: int = 0,
    ahora: float | None = None,
) -> int | None:
    """Reserva cupos de envío de correo o devuelve los segundos de espera.

    `claves` contiene `(clave, máximo, ventana_seg)` y se evalúan todas antes
    de registrar el envío: si una está llena no se consume ninguna. Con
    `cooldown_clave` y `cooldown_seg`, exige además que haya pasado ese tiempo
    desde el envío reservado anteriormente para esa clave. Devuelve `None` si
    reservó o un entero >= 1 con el `Retry-After` sugerido si debe esperar.
    Respeta `VIE_RATE_LIMIT=0` (`HABILITADO=False`): no limita ni guarda estado.
    """
    if not HABILITADO:
        return None
    if not claves and not (cooldown_clave and cooldown_seg > 0):
        return None
    # Deduplica por clave y acota ventanas al máximo que poda el limpiador.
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
            # Una sola poda acotada por reserva cuando algún mapa está lleno.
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
    """Poda cupos de correo vencidos; útil para pruebas y mantenimiento."""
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


def consumir_global(request: Request) -> int | None:
    """Consume un token del límite global por IP.

    Devuelve los segundos de espera si se superó el límite, o None si se
    permitió la solicitud. Usa un token bucket: la memoria por IP es constante
    y no crece con la cantidad de solicitudes.
    """
    if not HABILITADO or LIMITE_GLOBAL_MAX <= 0:
        return None
    ip = ip_cliente(request)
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
            # Un cubo nuevo empieza lleno (capacidad >= 1), así que aquí no
            # puede ser None; se guarda el saldo restante sin consumir.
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


class _SolicitudDemasiadoGrande(Exception):
    """Señal interna del middleware para cortar un cuerpo demasiado grande."""


def _largo_declarado(scope) -> int | None:
    encabezados = scope.get("headers", [])
    # Con Transfer-Encoding el cuerpo puede venir troceado y Content-Length no
    # describe el tamaño real: se ignora y el corte se cuenta al leer.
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
    """Rechaza con 413 solicitudes que superen `MAX_SOLICITUD_BYTES`.

    Revisa `Content-Length` antes de leer el cuerpo y, si el cliente miente o
    usa transferencia troceada, corta al superar el límite mientras la app
    consume el cuerpo. Es defensa de mejor esfuerzo: si el cliente se
    desconecta (`http.disconnect`) o la app responde sin leer el resto, no hay
    más bytes que contar. No acumula el cuerpo en memoria ni drena el resto:
    el servidor ASGI cierra o descarta la conexión. Si la app ya inició la
    respuesta, no se puede cambiar el estado a 413; se cierra el cuerpo y se
    registra una advertencia.
    """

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
            # `http.disconnect` se entrega a la app: no hay más bytes que contar.
            return mensaje

        async def enviar(mensaje):
            nonlocal respuesta_iniciada, respuesta_terminada, estado_enviado
            if respondido_413 or (excedido and not respuesta_iniciada):
                # La app intentó responder después del corte (FastAPI puede
                # convertir el error de parseo en 400 o 500): se descarta y
                # este middleware envía el 413.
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
