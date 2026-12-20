"""Benchmark local y reproducible de los límites de protección.

Mide latencia (p50/p95) y tasa de 429 contra la app en proceso (ASGI), sin red
externa ni ataques a hosts. Sirve para comparar el costo del limitador global y
comprobar que el bloqueo responde con Retry-After.

Uso:
    python scripts/benchmark_proteccion.py --requests 200 --concurrency 20 --limit 50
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

os.environ.setdefault("VIE_SECRET", "benchmark-local-no-produccion")
os.environ.setdefault("VIE_COOKIE_SECURE", "0")
os.environ.setdefault("VIE_RATE_LIMIT", "1")
os.environ.setdefault("VIE_DATABASE_URL", "sqlite:///:memory:")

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
    latencias: list[float] = []
    estados: Counter[int] = Counter()
    con_retry_after = 0
    transporte = httpx.ASGITransport(app=app, client=IP_CLIENTE)
    async with httpx.AsyncClient(transport=transporte, base_url="http://testserver") as cliente:
        async def una():
            nonlocal con_retry_after
            async with semaforo:
                inicio = time.perf_counter()
                respuesta = await cliente.get(RUTA)
                latencias.append((time.perf_counter() - inicio) * 1000)
                estados[respuesta.status_code] += 1
                if respuesta.status_code == 429 and respuesta.headers.get("retry-after"):
                    con_retry_after += 1

        await asyncio.gather(*(una() for _ in range(requests)))

    total = sum(estados.values())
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
    # Calienta plantillas y caché de estáticos antes de medir.
    transporte = httpx.ASGITransport(app=app, client=IP_CLIENTE)
    async with httpx.AsyncClient(transport=transporte, base_url="http://testserver") as cliente:
        for _ in range(3):
            await cliente.get(RUTA)

    originales = (
        limitador.HABILITADO,
        limitador.LIMITE_GLOBAL_MAX,
        limitador.LIMITE_GLOBAL_VENTANA,
    )
    resultados = {}
    try:
        limitador.reiniciar()
        limitador.HABILITADO = False
        resultados["base_sin_limitador"] = await _correr(args.requests, args.concurrency)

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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=int, default=200)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--window", type=int, default=60)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(_ejecutar(args)), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
