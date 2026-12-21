"""Validación y normalización de los datos de contacto del usuario.

Vive fuera de los routers para que el notificador de paquetes y la API de
perfil apliquen exactamente la misma regla; un valor histórico inválido no se
envía a Twilio ni a SMTP. La excepción es de dominio: `main.py` la traduce a
400 y el notificador la captura sin depender de FastAPI. Un llamador no HTTP
(un job) debe capturar `ContactoInvalido`; los endpoints pueden confiar en el
handler global.
"""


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


def celular_para_whatsapp(
    cel: str | None, pais: str | PerfilPais | None = None
) -> str | None:
    """Número listo para WhatsApp (sin +) o None si el canal no sirve.

    Las reglas salen del perfil del conjunto destino. En Colombia (`CO`):
    los 10 dígitos nacionales que empiezan por 3 reciben 57 y se conservan;
    los 7–9 sin indicativo, los 10 que ya empiezan por 57 (ambiguos) y los
    fijos colombianos (12 dígitos con 57 y área distinta de 3) se descartan;
    los demás números de 11–15 dígitos se conservan como internacionales
    explícitos. No es un error de guardado: el perfil conserva el contacto,
    pero el recordatorio no lo usa.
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
        len(digitos) == perfil.longitud_nacional
        and len(perfil.prefijo) == 2
        and digitos.startswith(perfil.prefijo)
    ):
        return None
    if len(digitos) == largo_nacional and digitos.startswith(perfil.prefijo):
        if not movil or not digitos[len(perfil.prefijo):].startswith(movil):
            return None
    return digitos


def normalizar_celular(
    cel: str | None, pais: str | PerfilPais | None = None
) -> str | None:
    """Celular opcional: solo dígitos; un nacional del largo del perfil lleva prefijo.

    Valida el formato de contacto del perfil (en Colombia, 7–15 dígitos), no
    que el número pueda recibir WhatsApp: un fijo o un número sin indicativo se
    guardan, pero `celular_para_whatsapp` los descarta para el canal. Un valor
    del largo nacional que ya empieza por el prefijo se conserva sin volver a
    prefijarlo y se considera ambiguo para WhatsApp. Vacío → None. Inválido →
    ContactoInvalido.
    """
    perfil = obtener_perfil(pais)
    digitos = "".join(ch for ch in (cel or "") if ch.isdigit())
    if not digitos:
        return None
    # Un nacional del largo del perfil recibe el indicativo; un número que ya
    # lo trae tiene el largo internacional y no vuelve a prefijarse. La
    # ambigüedad de un nacional que empieza por el prefijo solo se aplica a
    # prefijos de dos dígitos, como el de Colombia.
    ambiguo = (
        len(digitos) == perfil.longitud_nacional
        and len(perfil.prefijo) == 2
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
