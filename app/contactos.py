"""Validación y normalización de los datos de contacto del usuario.

Vive fuera de los routers para que el notificador de paquetes y la API de
perfil apliquen exactamente la misma regla; un valor histórico inválido no se
envía a Twilio ni a SMTP.
"""

from fastapi import HTTPException

MAX_LARGO_EMAIL = 120


def normalizar_email(valor: str | None) -> str | None:
    """Correo opcional en minúsculas; vacío → None. Inválido → 400.

    Validación manual, sin expresión regular: un `@` exacto, local y dominio
    no vacíos, sin espacios y dominio con al menos un punto. Así el costo es
    lineal y no depende de cuántos puntos traiga la entrada.
    """
    correo = (valor or "").strip().lower()
    if not correo:
        return None
    if len(correo) > MAX_LARGO_EMAIL:
        raise HTTPException(400, "Correo electrónico no válido")
    local, separador, dominio = correo.rpartition("@")
    etiquetas = dominio.split(".")
    if (
        not separador
        or not local
        or not dominio
        or "@" in local
        or any(ch.isspace() for ch in correo)
        or len(etiquetas) < 2
        or any(not etiqueta for etiqueta in etiquetas)
    ):
        raise HTTPException(400, "Correo electrónico no válido")
    return correo


def normalizar_celular(cel: str | None) -> str | None:
    """Celular opcional: solo dígitos; 10 dígitos (colombiano) lleva prefijo 57.

    Vacío → None (el campo nunca es obligatorio). Inválido → 400.
    """
    digitos = "".join(ch for ch in (cel or "") if ch.isdigit())
    if not digitos:
        return None
    if len(digitos) == 10:
        digitos = "57" + digitos
    if not 7 <= len(digitos) <= 15:
        raise HTTPException(400, "Número de celular no válido (7 a 15 dígitos)")
    return digitos
