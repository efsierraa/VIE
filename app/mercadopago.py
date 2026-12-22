"""Cliente mínimo de Mercado Pago para Suscripciones (preapproval).

Solo usa la API HTTP oficial: crear y consultar preapprovals, consultar pagos
autorizados, cancelar una suscripción y validar la firma HMAC de los webhooks.
Las credenciales viven en variables de entorno y nunca se imprimen ni se
devuelven en respuestas HTTP.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import threading
import time
from typing import Any
from urllib.parse import quote, urlparse

import httpx

from app.utils import en_produccion

log = logging.getLogger("vie")

API_BASE_DEFECTO = "https://api.mercadopago.com"
TIMEOUT_SEGUNDOS = 15.0
TOLERANCIA_FIRMA_SEGUNDOS = 5 * 60
_cliente_http: httpx.Client | None = None
_cliente_lock = threading.Lock()


class MercadoPagoNoConfigurado(RuntimeError):
    """Falta el access token de la aplicación."""


class MercadoPagoError(RuntimeError):
    """La API respondió con error o no se pudo alcanzar."""

    def __init__(self, mensaje: str, *, status: int | None = None):
        super().__init__(mensaje)
        self.status = status


def _variable_mercadopago(nombre: str) -> str:
    """Lee el par _PROD o _TEST según ``en_produccion(env)``."""
    sufijo = "PROD" if en_produccion(os.environ) else "TEST"
    return (os.environ.get(f"VIE_MERCADOPAGO_{nombre}_{sufijo}") or "").strip()


def access_token() -> str:
    return _variable_mercadopago("ACCESS_TOKEN")


def webhook_secret() -> str:
    return _variable_mercadopago("WEBHOOK_SECRET")


def configurado() -> bool:
    return bool(access_token())


def _base() -> str:
    bruto = (os.environ.get("VIE_MERCADOPAGO_API_BASE") or API_BASE_DEFECTO).strip()
    base = bruto.rstrip("/")
    parsed = urlparse(base)
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise MercadoPagoError(
            "VIE_MERCADOPAGO_API_BASE debe ser una URL HTTPS sin ruta"
        )
    return base


def _cliente() -> httpx.Client:
    global _cliente_http
    with _cliente_lock:
        if _cliente_http is None:
            _cliente_http = httpx.Client(
                timeout=TIMEOUT_SEGUNDOS,
                limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
            )
        return _cliente_http


def cerrar_cliente() -> None:
    global _cliente_http
    with _cliente_lock:
        if _cliente_http is not None:
            _cliente_http.close()
            _cliente_http = None


def _detalle_error(respuesta: httpx.Response) -> str:
    """Código seguro para logs; no copia mensajes que puedan traer PII."""
    try:
        datos = respuesta.json()
    except ValueError:
        datos = {}
    if isinstance(datos, dict):
        valor = datos.get("errorKey")
        if isinstance(valor, str) and valor.strip():
            return valor.strip()[:80]
    return f"HTTP {respuesta.status_code}"


def _pedir(
    metodo: str,
    ruta: str,
    *,
    cuerpo: dict[str, Any] | None = None,
    parametros: dict[str, Any] | None = None,
    token: str | None = None,
) -> dict[str, Any]:
    """Ejecuta una petición a la API de Mercado Pago; `ruta` debe iniciar con `/`."""
    if not isinstance(ruta, str) or not ruta.startswith("/"):
        raise ValueError("La ruta de Mercado Pago debe iniciar con /")
    credencial = token if token is not None else access_token()
    if not credencial:
        raise MercadoPagoNoConfigurado("Mercado Pago no está configurado")
    cabeceras = {
        "Authorization": f"Bearer {credencial}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    try:
        respuesta = _cliente().request(
            metodo,
            _base() + ruta,
            headers=cabeceras,
            json=cuerpo,
            params=parametros,
        )
    except httpx.HTTPError as exc:
        log.warning("mercadopago_sin_conexion metodo=%s ruta=%s tipo=%s", metodo, ruta, type(exc).__name__)
        raise MercadoPagoError("No se pudo conectar con Mercado Pago") from exc
    if respuesta.status_code >= 400:
        detalle = _detalle_error(respuesta)
        log.warning(
            "mercadopago_error metodo=%s ruta=%s status=%s detalle=%s",
            metodo,
            ruta,
            respuesta.status_code,
            detalle,
        )
        raise MercadoPagoError(detalle, status=respuesta.status_code)
    try:
        datos = respuesta.json()
    except ValueError as exc:
        raise MercadoPagoError("Respuesta inválida de Mercado Pago", status=respuesta.status_code) from exc
    if not isinstance(datos, dict):
        raise MercadoPagoError("Respuesta inesperada de Mercado Pago", status=respuesta.status_code)
    return datos


def crear_preapproval(
    *,
    reason: str,
    external_reference: str,
    payer_email: str,
    monto_cop: int,
    back_url: str,
) -> dict[str, Any]:
    """Crea una suscripción mensual pendiente de autorización en COP."""
    cuerpo = {
        "reason": (reason or "VIE")[:60],
        "external_reference": external_reference,
        "payer_email": payer_email,
        "back_url": back_url,
        "status": "pending",
        "auto_recurring": {
            "frequency": 1,
            "frequency_type": "months",
            "transaction_amount": int(monto_cop),
            "currency_id": "COP",
        },
    }
    return _pedir("POST", "/preapproval", cuerpo=cuerpo)


def url_inicio_checkout(respuesta: dict[str, Any]) -> str:
    """URL de checkout adecuada a las credenciales activas (prueba o producción)."""
    usar_sandbox = access_token().startswith("TEST-")
    if usar_sandbox:
        preferida = respuesta.get("sandbox_init_point")
        alternativa = respuesta.get("init_point")
    else:
        preferida = respuesta.get("init_point")
        alternativa = respuesta.get("sandbox_init_point")
    url = str(preferida or "").strip()
    if not url:
        url = str(alternativa or "").strip()
        if url:
            log.warning(
                "mercadopago_checkout_url_alternativa sandbox=%s", usar_sandbox
            )
    return url


def consultar_preapproval(preapproval_id: str) -> dict[str, Any]:
    return _pedir("GET", f"/preapproval/{quote(str(preapproval_id), safe='')}")


def cancelar_preapproval(preapproval_id: str) -> dict[str, Any]:
    return _pedir(
        "PUT",
        f"/preapproval/{quote(str(preapproval_id), safe='')}",
        cuerpo={"status": "cancelled"},
    )


def consultar_pago(pago_id: str | int) -> dict[str, Any]:
    return _pedir("GET", f"/v1/payments/{quote(str(pago_id), safe='')}")


def consultar_autorizado(autorizado_id: str | int) -> dict[str, Any]:
    return _pedir(
        "GET", f"/authorized_payments/{quote(str(autorizado_id), safe='')}"
    )


def buscar_autorizado_por_preapproval(preapproval_id: str) -> list[dict[str, Any]]:
    datos = _pedir(
        "GET",
        "/authorized_payments/search",
        parametros={"preapproval_id": preapproval_id, "limit": 15},
    )
    resultados = datos.get("results")
    return [fila for fila in resultados if isinstance(fila, dict)] if isinstance(resultados, list) else []


def buscar_autorizado_por_pago(pago_id: str | int) -> dict[str, Any] | None:
    datos = _pedir(
        "GET",
        "/authorized_payments/search",
        parametros={"payment_id": pago_id, "limit": 1},
    )
    resultados = datos.get("results")
    if isinstance(resultados, list) and resultados:
        primera = resultados[0]
        return primera if isinstance(primera, dict) else None
    return None


def _firmas_de(cabecera: str) -> dict[str, str] | None:
    partes: dict[str, str] = {}
    for trozo in (cabecera or "").split(","):
        clave, separador, valor = trozo.strip().partition("=")
        clave = clave.strip().lower()
        if not separador or not clave:
            return None
        if clave in partes:
            return None
        partes[clave] = valor.strip()
    if set(partes) - {"ts", "v1"}:
        return None
    return partes


def validar_firma_webhook(
    x_signature: str | None,
    x_request_id: str | None,
    data_id: str | None,
    secret: str | None,
    *,
    ahora: int | None = None,
) -> bool:
    """Valida `x-signature` con el manifiesto oficial de Mercado Pago.

    Exige `data.id`, `x-request-id` y `ts`; no acepta manifiestos parciales.
    El `ts` debe ser decimal sin signo y caer dentro de la tolerancia. El
    caller debe pasar el `data.id` real del payload, no un valor de cabecera.
    """
    if secret is None or not str(secret).strip():
        return False
    secret = str(secret).strip()
    data_limpio = (data_id or "").strip()
    request_id = (x_request_id or "").strip()
    if not data_limpio or len(data_limpio) > 160 or not request_id:
        return False
    firma = _firmas_de(x_signature or "")
    if firma is None:
        return False
    ts = firma.get("ts", "")
    v1 = firma.get("v1", "")
    if not ts or not v1 or not ts.isdigit() or len(ts) > 20:
        return False
    firma_hex = v1.strip().lower()
    if len(firma_hex) != 64 or any(c not in "0123456789abcdef" for c in firma_hex):
        return False
    try:
        ts_int = int(ts)
    except ValueError:
        return False
    momento = int(time.time()) if ahora is None else int(ahora)
    if abs(momento - ts_int) > TOLERANCIA_FIRMA_SEGUNDOS:
        return False
    manifiesto = f"id:{data_limpio};request-id:{request_id};ts:{ts};"
    esperada = hmac.new(
        str(secret).encode("utf-8"), manifiesto.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(esperada, firma_hex)
