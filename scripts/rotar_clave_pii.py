"""Re-cifra toda la PII con la clave actual y recalcula los HMAC ciegos.

Uso durante una rotación de ``VIE_PII_KEY``:

1. Define ``VIE_PII_KEY`` con la clave nueva y ``VIE_PII_KEY_PREVIA`` con la
   clave anterior. Si la anterior se derivaba de ``VIE_SECRET`` porque
   ``VIE_PII_KEY`` no existía, pon el valor de ``VIE_SECRET`` en
   ``VIE_PII_KEY_PREVIA``.
2. Ejecuta ``python scripts/rotar_clave_pii.py`` con la misma
   ``VIE_DATABASE_URL`` de la aplicación. El script es idempotente: los valores
   que ya abren con la clave actual se conservan y los hashes se recalculan con
   la clave HMAC derivada de la nueva clave.
3. Comprueba que la app arranca y responde; después retira
   ``VIE_PII_KEY_PREVIA`` del entorno.

El arranque normal también ejecuta esta migración cuando detecta
``VIE_PII_KEY_PREVIA``; el script permite hacerlo antes de desplegar el código
o sin iniciar el servidor. Nunca imprime valores de PII ni claves.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    if not (os.environ.get("VIE_PII_KEY") or "").strip():
        print("Falta VIE_PII_KEY: define la clave nueva antes de rotar.", file=sys.stderr)
        return 2
    try:
        from app.database import engine as _engine
        from app.main import migrar_pii
    except Exception as exc:
        print(
            f"No se pudo cargar la aplicación para rotar PII: {type(exc).__name__}",
            file=sys.stderr,
        )
        return 1
    engine = _engine
    try:
        migrar_pii()
    except Exception as exc:  # mensaje explícito, sin PII ni clave
        try:
            from app import pii

            detalle = pii.redactar_pii(str(exc))[:300]
        except Exception:
            detalle = ""
        sufijo = f": {detalle}" if detalle else ""
        print(
            f"La rotación de PII falló: {type(exc).__name__}{sufijo}",
            file=sys.stderr,
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()
    print("Rotación de PII completada; retira VIE_PII_KEY_PREVIA tras verificar la app.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
