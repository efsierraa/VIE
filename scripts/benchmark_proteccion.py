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
no devuelve 200 en todas las solicitudes. Debe ejecutarse como proceso aislado
para que el entorno seguro se fije antes de importar la app.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RUTA = "/acerca"
MAX_SOLICITUDES = 10_000
MAX_CONCURRENCIA = 500
_ENTORNO_CONFIGURADO = False


def _configurar_entorno() -> None:
    """Fija el entorno seguro antes de importar la app en un proceso aislado."""
    global _ENTORNO_CONFIGURADO
    if _ENTORNO_CONFIGURADO:
        return
    if any(nombre == "app" or nombre.startswith("app.") for nombre in sys.modules):
        raise SystemExit(
            "Ejecuta el benchmark en un proceso aislado: "
            "python scripts/benchmark_proteccion.py ..."
        )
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
    os.environ["VIE_PROXY_HOPS"] = "1"
    _ENTORNO_CONFIGURADO = True


def _percentil(valores: list[float], porcentaje: float) -> float:
    if not valores:
        return 0.0
    ordenados = sorted(valores)
    indice = min(
        len(ordenados) - 1,
        max(0, int(math.ceil((porcentaje / 100) * (len(ordenados) - 1)))),
    )
    return ordenados[indice]


async def _correr(requests: int, concurrency: int, aplicacion) -> dict:
    import httpx

    transporte = httpx.ASGITransport(app=aplicacion)
    async with httpx.AsyncClient(transport=transporte, base_url="http://testserver") as cliente:
        async def una():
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

        latencias: list[float] = []
        estados: Counter[int] = Counter()
        con_retry_after = 0
        workers = min(concurrency, requests)

        async def worker(indice: int):
            nonlocal con_retry_after
            for _ in range(indice, requests, workers):
                latencia, estado, tiene_retry = await una()
                latencias.append(latencia)
                estados[estado] += 1
                if tiene_retry:
                    con_retry_after += 1

        await asyncio.gather(*(worker(indice) for indice in range(workers)))

    total = len(latencias)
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
    if args.limit >= args.requests:
        raise SystemExit(
            "Para observar 429 usa --limit menor que --requests: "
            f"limit={args.limit}, requests={args.requests}"
        )
    if args.requests > MAX_SOLICITUDES:
        raise SystemExit(
            f"--requests no puede superar {MAX_SOLICITUDES} para acotar memoria"
        )
    if args.concurrency > MAX_CONCURRENCIA:
        raise SystemExit(
            f"--concurrency no puede superar {MAX_CONCURRENCIA} para acotar tareas"
        )
    _configurar_entorno()
    import httpx

    import app.limitador as limitador
    from app.main import app

    originales = (
        limitador.HABILITADO,
        limitador.LIMITE_GLOBAL_MAX,
        limitador.LIMITE_GLOBAL_VENTANA,
    )
    resultados = {}
    try:
        # Calienta plantillas y caché de estáticos antes de medir.
        transporte = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transporte, base_url="http://testserver"
        ) as cliente:
            for _ in range(3):
                await cliente.get(RUTA)

        limitador.reiniciar()
        limitador.HABILITADO = False
        resultados["base_sin_limitador"] = await _correr(
            args.requests, args.concurrency, app
        )
        base = resultados["base_sin_limitador"]
        if base["estados"].get(200, 0) != args.requests:
            raise SystemExit(
                "El escenario base no devolvió 200 en todas las solicitudes: "
                f"{base['estados']} p95_ms={base['p95_ms']} "
                f"media_ms={base['media_ms']}"
            )

        # Cupo holgado: mide el costo del limitador sin rechazos; la
        # validación de 429 la cubre el escenario global_limitado.
        limitador.reiniciar()
        limitador.HABILITADO = True
        limitador.LIMITE_GLOBAL_MAX = 1_000_000
        limitador.LIMITE_GLOBAL_VENTANA = 60
        resultados["global_holgado"] = await _correr(
            args.requests, args.concurrency, app
        )
        holgado = resultados["global_holgado"]
        if holgado["estados"].get(200, 0) != args.requests:
            raise SystemExit(
                "El escenario con cupo holgado no devolvió 200 en todas las "
                f"solicitudes: {holgado['estados']} p95_ms={holgado['p95_ms']} "
                f"media_ms={holgado['media_ms']}"
            )

        limitador.reiniciar()
        limitador.HABILITADO = True
        limitador.LIMITE_GLOBAL_MAX = args.limit
        limitador.LIMITE_GLOBAL_VENTANA = args.window
        resultados["global_limitado"] = await _correr(
            args.requests, args.concurrency, app
        )
        limitado = resultados["global_limitado"]
        estados_429 = limitado["estados"].get(429, 0)
        con_retry_after = limitado["429_con_retry_after"]
        if any(estado not in (200, 429) for estado in limitado["estados"]):
            raise SystemExit(
                "El escenario limitado solo debe devolver 200 o 429: "
                f"{limitado}"
            )
        if estados_429 <= 0:
            raise SystemExit(
                f"El escenario limitado no produjo 429: {limitado['estados']}"
            )
        if con_retry_after != estados_429:
            raise SystemExit(
                f"Algún 429 no trajo Retry-After: {limitado}"
            )
    finally:
        limitador.reiniciar()
        habilitado, maximo, ventana = originales
        limitador.HABILITADO = habilitado
        limitador.LIMITE_GLOBAL_MAX = maximo
        limitador.LIMITE_GLOBAL_VENTANA = ventana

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
    _configurar_entorno()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=_positivo, default=200)
    parser.add_argument("--concurrency", type=_positivo, default=20)
    parser.add_argument("--limit", type=_positivo, default=50)
    parser.add_argument("--window", type=_positivo, default=60)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(_ejecutar(args)), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
