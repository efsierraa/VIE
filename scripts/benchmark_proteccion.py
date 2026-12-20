"""Benchmark local y reproducible de los límites de protección.

Mide latencia (p50/p95) y tasa de 429 contra la app en proceso (ASGI), sin red
externa ni ataques a hosts. Sirve para comparar el costo del limitador global y
comprobar que el bloqueo responde con Retry-After.

Uso:
    python scripts/benchmark_proteccion.py --requests 200 --concurrency 20 --limit 50

El script mide la ruta pública /acerca sin sesión. Sin cookie,
`current_user_or_none` retorna None antes de consultar la base, aunque FastAPI
sí crea la sesión SQLAlchemy del `Depends(get_db)`. Corre sin lifespan (ASGI
directo): el benchmark mide middleware + plantilla, `EsperarEsquemaMiddleware`
no retiene porque `arranque_terminado` es None, y el escenario base falla si
no devuelve 200 en todas las solicitudes.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Se fuerzan para que un .env o el entorno local no apunten a datos reales.
os.environ["VIE_SECRET"] = "benchmark-local-no-produccion"
os.environ["VIE_COOKIE_SECURE"] = "0"
os.environ["VIE_RATE_LIMIT"] = "1"
os.environ["VIE_DATABASE_URL"] = "sqlite:///:memory:"
os.environ["VIE_RATE_LIMIT_GLOBAL"] = "600"
os.environ["VIE_RATE_LIMIT_GLOBAL_VENTANA"] = "60"
os.environ["VIE_RATE_LIMIT_MAX_CLAVES"] = "10000"
os.environ["VIE_MAX_REQUEST_BYTES"] = str(32 * 1024 * 1024)
os.environ["VIE_CLIENT_IP_HEADER"] = ""
os.environ["VIE_TRUSTED_PROXIES"] = ""
os.environ["VIE_PROXY_CONFIABLE"] = ""

import httpx  # noqa: E402

import app.limitador as limitador  # noqa: E402
from app.main import app  # noqa: E402

RUTA = "/acerca"
IP_CLIENTE = ("198.51.100.10", 50000)


def _percentil(valores: list[float], porcentaje: float) -> float:
    if not valores:
        return 0.0
    ordenados = sorted(valores)
    indice = min(len(ordenados) - 1, max(0, round((porcentaje / 100) * (len(ordenados) - 1))))
    return ordenados[indice]


async def _correr(requests: int, concurrency: int) -> dict:
    semaforo = asyncio.Semaphore(concurrency)
    transporte = httpx.ASGITransport(app=app, client=IP_CLIENTE)
    async with httpx.AsyncClient(transport=transporte, base_url="http://testserver") as cliente:
        async def una():
            async with semaforo:
                inicio = time.perf_counter()
                respuesta = await cliente.get(RUTA)
                return (
                    (time.perf_counter() - inicio) * 1000,
                    respuesta.status_code,
                    bool(
                        respuesta.status_code == 429
                        and respuesta.headers.get("retry-after")
                    ),
                )

        mediciones = await asyncio.gather(*(una() for _ in range(requests)))

    latencias = [m[0] for m in mediciones]
    estados: Counter[int] = Counter(m[1] for m in mediciones)
    con_retry_after = sum(1 for m in mediciones if m[2])
    total = len(mediciones)
    return {
        "solicitudes": total,
        "estados": dict(sorted(estados.items())),
        "p50_ms": round(_percentil(latencias, 50), 2),
        "p95_ms": round(_percentil(latencias, 95), 2),
        "media_ms": round(statistics.fmean(latencias), 2) if latencias else 0.0,
        "tasa_429": round(estados.get(429, 0) / total, 4) if total else 0.0,
        "429_con_retry_after": con_retry_after,
    }


async def _ejecutar(args) -> dict:
    originales = (
        limitador.HABILITADO,
        limitador.LIMITE_GLOBAL_MAX,
        limitador.LIMITE_GLOBAL_VENTANA,
    )
    resultados = {}
    try:
        # Calienta plantillas y caché de estáticos antes de medir.
        transporte = httpx.ASGITransport(app=app, client=IP_CLIENTE)
        async with httpx.AsyncClient(
            transport=transporte, base_url="http://testserver"
        ) as cliente:
            for _ in range(3):
                await cliente.get(RUTA)

        limitador.reiniciar()
        limitador.HABILITADO = False
        resultados["base_sin_limitador"] = await _correr(args.requests, args.concurrency)
        if resultados["base_sin_limitador"]["estados"] != {200: args.requests}:
            raise SystemExit(
                "El escenario base no devolvió 200 en todas las solicitudes: "
                f"{resultados['base_sin_limitador']['estados']}"
            )

        limitador.reiniciar()
        limitador.HABILITADO = True
        limitador.LIMITE_GLOBAL_MAX = 1_000_000
        limitador.LIMITE_GLOBAL_VENTANA = 60
        resultados["global_holgado"] = await _correr(args.requests, args.concurrency)

        limitador.reiniciar()
        limitador.HABILITADO = True
        limitador.LIMITE_GLOBAL_MAX = args.limit
        limitador.LIMITE_GLOBAL_VENTANA = args.window
        resultados["global_limitado"] = await _correr(args.requests, args.concurrency)
        if resultados["global_limitado"]["429_con_retry_after"] != resultados[
            "global_limitado"
        ]["estados"].get(429, 0) or not resultados["global_limitado"]["estados"].get(429):
            raise SystemExit(
                "El escenario limitado debe producir 429 con Retry-After: "
                f"{resultados['global_limitado']}"
            )
    finally:
        limitador.reiniciar()
        (
            limitador.HABILITADO,
            limitador.LIMITE_GLOBAL_MAX,
            limitador.LIMITE_GLOBAL_VENTANA,
        ) = originales

    return {
        "parametros": {
            "requests": args.requests,
            "concurrency": args.concurrency,
            "limit": args.limit,
            "window": args.window,
            "ruta": RUTA,
        },
        "resultados": resultados,
    }


def _positivo(texto: str) -> int:
    try:
        valor = int(texto)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("debe ser un entero positivo") from exc
    if valor <= 0:
        raise argparse.ArgumentTypeError("debe ser mayor que cero")
    return valor


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=_positivo, default=200)
    parser.add_argument("--concurrency", type=_positivo, default=20)
    parser.add_argument("--limit", type=_positivo, default=50)
    parser.add_argument("--window", type=_positivo, default=60)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(_ejecutar(args)), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
