from collections.abc import Mapping
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

BOGOTA = ZoneInfo("America/Bogota")  # hora del edificio; horario local para weeksletter y fechas mostradas


def en_produccion(env: Mapping[str, str]) -> bool:
    """Indica si la app corre en producción.

    Railway inyecta `RAILWAY_ENVIRONMENT_NAME` en todos los entornos; solo el
    entorno llamado `production` es producción. `VIE_ENV=production` permite
    marcar producción en otros proveedores o en un entorno de Railway con otro
    nombre.
    """
    railway = (env.get("RAILWAY_ENVIRONMENT_NAME") or "").strip().lower()
    return railway == "production" or (
        env.get("VIE_ENV") or ""
    ).strip().lower() == "production"


def utcnow() -> datetime:
    """Hora UTC naive: un solo reloj para toda la app."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def patron_like(texto: str) -> str:
    """Patrón literal para búsquedas contains; escapa comodines con `!`.

    El llamador debe pasar `escape="!"` en `like()`/`ilike()`; sin ese
    argumento los comodines escapados se interpretarían como literales.
    """
    escapado = texto.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"%{escapado}%"


def hoy_bogota():
    """Fecha local del edificio (para ventanas de día y recordatorios)."""
    return datetime.now(timezone.utc).astimezone(BOGOTA)


def format_duration(delta) -> str:
    """Duración legible: '2h 15min' o '40min'."""
    total_min = max(int(delta.total_seconds() // 60), 0)
    h, m = divmod(total_min, 60)
    return f"{h}h {m}min" if h else f"{m}min"
