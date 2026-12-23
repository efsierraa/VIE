"""Validación y normalización de los datos de contacto del usuario.

Vive fuera de los routers para que el notificador de paquetes y la API de
perfil apliquen exactamente la misma regla; un valor histórico inválido no se
envía a Twilio ni a SMTP. La excepción es de dominio: `main.py` la traduce a
400 y el notificador la captura sin depender de FastAPI. Un llamador no HTTP
(un job) debe capturar `ContactoInvalido`; los endpoints pueden confiar en el
handler global.
"""

import re

from app.paises import PerfilPais, obtener_perfil


class ContactoInvalido(ValueError):
    """Valor de contacto que no se puede guardar ni usar para enviar."""

    def __init__(self, clave: str, **parametros):
        from app import i18n

        self.clave = clave
        self.parametros = parametros
        super().__init__(
            i18n.t(clave, **parametros) if i18n.clave_existe(clave) else clave
        )


MENSAJE_EMAIL_INVALIDO = "error.email_invalido"
MAX_LARGO_EMAIL = 120


def normalizar_email(valor: str | None) -> str | None:
    """Correo opcional; vacío → None. Inválido → ContactoInvalido. Se guarda en minúsculas.

    Validación mínima, sin expresión regular: un `@` exacto, local y dominio
    no vacíos; sin espacios ni controles; el local no lleva separadores de
    lista/cabecera (`,;<>()[]:"\\`), no empieza/termina con punto ni tiene
    `..`; el dominio solo usa letras, dígitos, guion y punto, con al menos un
    punto, etiquetas sin guion en los extremos y TLD no numérico. No valida
    todos los casos de RFC 5322. El costo es lineal.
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
        or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in correo)
        or any(ch in ',;<>()[]:"\\' for ch in local)
        or local.startswith(".")
        or local.endswith(".")
        or ".." in local
        or any(
            not (ch.isascii() and (ch.isalnum() or ch in "-.")) for ch in dominio
        )
        or len(etiquetas) < 2
        or any(not etiqueta for etiqueta in etiquetas)
        or any(etiqueta.startswith("-") or etiqueta.endswith("-") for etiqueta in etiquetas)
        or etiquetas[-1].isdigit()
    ):
        raise ContactoInvalido(MENSAJE_EMAIL_INVALIDO)
    return correo


def celular_para_whatsapp(
    cel: str | None, pais: str | PerfilPais | None = None
) -> str | None:
    """Número listo para WhatsApp (sin +) o None si el canal no sirve.

    Las reglas salen del perfil del conjunto destino. Los números nacionales
    de `longitud_nacional` reciben el prefijo del país; en Colombia (`CO`), los
    10 dígitos que empiezan por 3 reciben 57 y los fijos o ambiguos se
    descartan. En México (`MX`), Estados Unidos (`US`) y Canadá (`CA`) el
    nacional de 10 dígitos recibe 52 o 1 y se acepta como WhatsApp. Estados
    Unidos y Canadá comparten el indicativo `+1`: VIE no distingue ambos países
    por los dígitos, así que un número de 10 dígitos guardado en un conjunto de
    uno es válido como nacional en el otro. En Brasil (`BR`) el número con
    prefijo 55 debe cumplir `DDD + 9 + 8 dígitos` (móvil) según
    `movil_nacional_patron`; los fijos con 55 se descartan. Los números
    internacionales explícitos de 11–15 dígitos se conservan. No es un error
    de guardado: el perfil conserva el contacto, pero el recordatorio no lo usa.
    """
    perfil = obtener_perfil(pais)
    digitos = normalizar_celular(cel, perfil)
    if not digitos or len(digitos) < perfil.min_digitos_whatsapp:
        return None
    if len(digitos) > perfil.max_digitos_whatsapp:
        return None
    largo_nacional = len(perfil.prefijo) + perfil.longitud_nacional
    movil = perfil.movil_nacional_empieza
    if (
        perfil.ambiguo_nacional
        and len(digitos) == perfil.longitud_nacional
        and digitos.startswith(perfil.prefijo)
    ):
        return None
    if digitos.startswith(perfil.prefijo):
        nacional = digitos[len(perfil.prefijo):]
        if perfil.movil_nacional_patron:
            # El patrón solo aplica al número brasileño con prefijo y largo
            # nacional (o fijo de un dígito menos); un internacional más largo
            # (14-15) se conserva como explícito.
            if len(digitos) <= largo_nacional and not re.fullmatch(
                perfil.movil_nacional_patron, nacional
            ):
                return None
        elif len(digitos) == largo_nacional and movil and not nacional.startswith(movil):
            return None
    return digitos


def normalizar_celular(
    cel: str | None, pais: str | PerfilPais | None = None
) -> str | None:
    """Celular opcional: solo dígitos; un nacional del largo del perfil lleva prefijo.

    Valida el formato de contacto del perfil (7–15 dígitos en los perfiles
    iniciales), no que el número pueda recibir WhatsApp: un fijo o un número
    sin indicativo se guardan, pero `celular_para_whatsapp` los descarta para
    el canal. Un nacional de `longitud_nacional` recibe el prefijo del país. En
    Colombia, un nacional que ya empieza por 57 se conserva sin volver a
    prefijarlo y se considera ambiguo para WhatsApp. Estados Unidos y Canadá
    comparten el prefijo `1`: un contacto de 10 dígitos en cualquiera de los dos
    perfiles recibe `1` y no se distingue el país por los dígitos. Vacío → None.
    Inválido → ContactoInvalido.
    """
    perfil = obtener_perfil(pais)
    digitos = "".join(ch for ch in (cel or "") if ch.isdigit())
    if not digitos:
        return None
    # Un nacional del largo del perfil recibe el indicativo; un número que ya
    # lo trae tiene el largo internacional y no vuelve a prefijarse. Solo los
    # perfiles que declaran ambigüedad (Colombia con 57) conservan el nacional
    # que ya empieza por el prefijo.
    ambiguo = (
        perfil.ambiguo_nacional
        and len(digitos) == perfil.longitud_nacional
        and digitos.startswith(perfil.prefijo)
    )
    if len(digitos) == perfil.longitud_nacional and not ambiguo:
        digitos = perfil.prefijo + digitos
    if not perfil.min_digitos_contacto <= len(digitos) <= perfil.max_digitos_contacto:
        raise ContactoInvalido(
            "error.celular_invalido_rango",
            min=perfil.min_digitos_contacto,
            max=perfil.max_digitos_contacto,
        )
    return digitos
