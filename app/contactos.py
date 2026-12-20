"""Validación y normalización de los datos de contacto del usuario.

Vive fuera de los routers para que el notificador de paquetes y la API de
perfil apliquen exactamente la misma regla; un valor histórico inválido no se
envía a Twilio ni a SMTP. La excepción es de dominio: `main.py` la traduce a
400 y el notificador la captura sin depender de FastAPI. Un llamador no HTTP
(un job) debe capturar `ContactoInvalido`; los endpoints pueden confiar en el
handler global.
"""


class ContactoInvalido(ValueError):
    """Valor de contacto que no se puede guardar ni usar para enviar."""

    def __init__(self, clave: str):
        from app import i18n

        self.clave = clave
        super().__init__(i18n.t(clave) if i18n.clave_existe(clave) else clave)


MENSAJE_EMAIL_INVALIDO = "error.email_invalido"
MENSAJE_CELULAR_INVALIDO = "error.celular_invalido"
MAX_LARGO_EMAIL = 120


def normalizar_email(valor: str | None) -> str | None:
    """Correo opcional; vacío → None. Inválido → ContactoInvalido. Se guarda en minúsculas.

    Validación mínima, sin expresión regular: un `@` exacto, local y dominio
    no vacíos, sin espacios, dominio con al menos un punto, etiquetas sin
    guion en los extremos y TLD no numérico. No valida todos los caracteres
    del local ni todos los casos de RFC 5322. El costo es lineal.
    """
    correo = (valor or "").strip().lower()
    if not correo:
        return None
    if len(correo) > MAX_LARGO_EMAIL:
        raise ContactoInvalido(MENSAJE_EMAIL_INVALIDO)
    local, separador, dominio = correo.rpartition("@")
    etiquetas = dominio.split(".")
    if (
        not separador
        or not local
        or not dominio
        or "@" in local  # rpartition deja los @ anteriores en la parte local
        or any(ch.isspace() for ch in correo)
        or len(etiquetas) < 2
        or any(not etiqueta for etiqueta in etiquetas)
        or any(etiqueta.startswith("-") or etiqueta.endswith("-") for etiqueta in etiquetas)
        or etiquetas[-1].isdigit()
    ):
        raise ContactoInvalido(MENSAJE_EMAIL_INVALIDO)
    return correo


def celular_para_whatsapp(cel: str | None) -> str | None:
    """Número listo para WhatsApp (sin +) o None si el canal no sirve.

    Solo móviles: 10–15 dígitos. Los 10 colombianos deben empezar por 3
    (móvil) y reciben 57; los 7–9 sin indicativo y los fijos colombianos
    (12 dígitos con 57 y área distinta de 3) se descartan. No es un error de
    guardado: el perfil conserva el contacto, pero el recordatorio no lo usa.
    """
    digitos = normalizar_celular(cel)
    if not digitos or len(digitos) < 10:
        return None
    if len(digitos) == 12 and digitos.startswith("57") and digitos[2] != "3":
        return None
    return digitos


def normalizar_celular(cel: str | None) -> str | None:
    """Celular opcional: solo dígitos; 10 dígitos (colombiano) lleva prefijo 57.

    Valida el formato de contacto (7–15 dígitos), no que el número pueda
    recibir WhatsApp: un fijo o un número sin indicativo se guardan, pero
    `celular_para_whatsapp` los descarta para el canal. Vacío → None.
    Inválido → ContactoInvalido.
    """
    digitos = "".join(ch for ch in (cel or "") if ch.isdigit())
    if not digitos:
        return None
    if len(digitos) == 10:
        digitos = "57" + digitos
    if not 7 <= len(digitos) <= 15:
        raise ContactoInvalido(MENSAJE_CELULAR_INVALIDO)
    return digitos
