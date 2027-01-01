"""Recordatorios de paquetes por email y WhatsApp.

Los dos canales se configuran en la base desde `/plataforma`; las variables de
entorno solo se importan una vez como credenciales heredadas. Sin configuración
el canal queda en modo seco: el intento se registra en `NotificationLog` y en
el log estructurado, pero no se abre ninguna conexión. En producción WhatsApp
usa plantillas aprobadas; en sandbox se permite texto libre.

El mensaje agrupa los paquetes `en_porteria` de un residente y dice el total.
Los paquetes importados de una contingencia (`importado_contingencia`) quedan
excluidos del aviso inmediato y de los recordatorios periódicos.
`clave_unica` (paquete + canal + fecha Bogotá) impide que dos instancias avisen
dos veces el mismo día; la consulta de tres días evita repetir el recordatorio
antes de tiempo. Nunca se avisan paquetes entregados, confirmados, en disputa,
cancelados ni de terceros sin cuenta.
"""

from __future__ import annotations

import asyncio
import base64
import html
import inspect
import json
import logging
import re
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import make_msgid, parseaddr
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.orm.exc import DetachedInstanceError

from app import codigos, i18n, integraciones, reclamo_paquete
from app.codigos import formato_efectivo
from app.configuracion_conjunto import texto_destino
from app.contactos import ContactoInvalido, celular_para_whatsapp, normalizar_email
from app.database import SessionLocal
from app.models import Conjunto, NotificationLog, Package, User, Visit, estado_efectivo_visita
from app.paises import PerfilPais, perfil_seguro, zona_horaria_de, zona_horaria_efectiva
from app.security import sign_visit
from app.utils import BOGOTA, utcnow

log = logging.getLogger("vie")

CANAL_EMAIL = "email"
CANAL_WHATSAPP = "whatsapp"
CANALES = (CANAL_EMAIL, CANAL_WHATSAPP)
DIAS_ENTRE_RECORDATORIOS = 3
INTERVALO_BARRIDO_SEGUNDOS = 60 * 60
TIEMPO_ESPERA_SEGUNDOS = 15
MAX_RESUMEN_PAQUETES = 512
MAX_IMAGENES_PAQUETES = 10

ESTADO_ENVIADO = "enviado"
ESTADO_ERROR = "error"
ESTADO_SECO = "seco"

AVISO_SIN_CONTACTO = "sin_contacto"
AVISO_DESACTIVADO = "desactivado"
AVISO_SIN_CONFIGURAR = "sin_configurar"
AVISO_PROGRAMADO = "programado"
AVISO_LIMITADO = "limitado"


class PlantillaNoConfigurada(RuntimeError):
    """Producción exige plantilla aprobada; no se abre red sin ella."""


class Adaptador(Protocol):
    """Contrato mínimo de un canal: disponible o no, y envío asíncrono."""

    configurado: bool
    habilitado_global: bool
    soporta_imagenes: bool
    soporta_aviso_completo: bool

    async def enviar(self, destinatario: str, asunto: str, texto: str) -> None: ...


def _con_prefijo_mas(valor: str) -> str:
    valor = (valor or "").strip()
    if not valor:
        return ""
    return valor if valor.startswith("+") else "+" + valor


class AdaptadorEmail:
    """SMTP con STARTTLS opcional, en un hilo para no bloquear el event loop."""

    soporta_imagenes = True
    soporta_aviso_completo = True

    def __init__(
        self,
        *,
        host: str = "",
        puerto: int = 587,
        usuario: str = "",
        password: str = "",
        remitente: str = "",
        tls: bool = True,
        habilitado_global: bool = True,
    ):
        self.host = host
        self.puerto = puerto
        self.usuario = usuario
        self.password = password
        self.remitente = remitente
        self.tls = tls
        self.habilitado_global = habilitado_global

    @classmethod
    def desde_entorno(cls) -> "AdaptadorEmail":
        return cls(**integraciones.smtp_desde_entorno())

    @property
    def configurado(self) -> bool:
        return bool(self.host and self.remitente)

    async def enviar(self, destinatario: str, asunto: str, texto: str) -> None:
        await asyncio.to_thread(self._enviar_sync, destinatario, asunto, texto)

    def _enviar_sync(self, destinatario: str, asunto: str, texto: str) -> None:
        mensaje = EmailMessage()
        mensaje["From"] = self.remitente
        mensaje["To"] = destinatario
        mensaje["Subject"] = asunto
        mensaje.set_content(texto)
        with self._abrir_smtp() as smtp:
            smtp.send_message(mensaje, to_addrs=[destinatario])

    async def enviar_con_adjuntos(
        self,
        destinatario: str,
        asunto: str,
        texto: str,
        adjuntos: list[dict],
        *,
        cabeceras: dict[str, str] | None = None,
    ) -> str:
        """Envía texto con adjuntos binarios y devuelve el Message-ID generado.

        Cada adjunto es un dict con bytes, filename, maintype y subtype. Los
        adjuntos vienen validados por el llamador; aquí solo se ensambla el
        mensaje y se envía por el mismo SMTP global. Una cabecera X-* con nombre
        o valor inválido lanza RuntimeError antes de abrir SMTP.
        """
        if not self.habilitado_global or not self.configurado:
            raise RuntimeError("canal_email_no_habilitado")
        return await asyncio.to_thread(
            self._enviar_con_adjuntos_sync,
            destinatario,
            asunto,
            texto,
            adjuntos,
            cabeceras,
        )

    def _enviar_con_adjuntos_sync(
        self,
        destinatario: str,
        asunto: str,
        texto: str,
        adjuntos: list[dict],
        cabeceras: dict[str, str] | None,
    ) -> str:
        if (
            not isinstance(destinatario, str)
            or not isinstance(asunto, str)
            or not destinatario.strip()
            or not asunto.strip()
            or any(c in destinatario + asunto for c in "\r\n")
            or len(asunto) > 998
        ):
            raise RuntimeError("correo_campos_invalidos")
        adjuntos_validados = []
        for adjunto in adjuntos or []:
            if not isinstance(adjunto, dict):
                raise RuntimeError("adjunto_invalido")
            datos = adjunto.get("bytes") or b""
            if not datos:
                raise RuntimeError(
                    f"adjunto_vacio:{adjunto.get('filename') or 'sin_nombre'}"
                )
            nombre = adjunto.get("filename") or "adjunto.bin"
            maintype = adjunto.get("maintype") or "application"
            subtype = adjunto.get("subtype") or "octet-stream"
            if (
                not isinstance(nombre, str)
                or not nombre
                or len(nombre) > 200
                or any(c in nombre for c in "/\\\r\n")
                or not isinstance(maintype, str)
                or not isinstance(subtype, str)
                or not re.fullmatch(r"[A-Za-z0-9.+-]{1,80}", maintype)
                or not re.fullmatch(r"[A-Za-z0-9.+-]{1,80}", subtype)
            ):
                raise RuntimeError("adjunto_invalido")
            adjuntos_validados.append((datos, maintype, subtype, nombre))
        mensaje = EmailMessage()
        mensaje["From"] = self.remitente
        mensaje["To"] = destinatario
        mensaje["Subject"] = asunto
        direccion = parseaddr(self.remitente)[1] or self.remitente
        dominio = direccion.rsplit("@", 1)[-1] if "@" in direccion else ""
        if not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", dominio or ""):
            dominio = "vie-app.co"
        message_id = make_msgid(domain=dominio)
        mensaje["Message-ID"] = message_id
        for nombre, valor in (cabeceras or {}).items():
            if (
                not nombre
                or not valor
                or not nombre.lower().startswith("x-")
                or not re.fullmatch(r"X-[A-Za-z0-9-]{1,80}", nombre, re.IGNORECASE)
                or "\n" in nombre
                or "\r" in nombre
                or len(valor) > 300
                or any(ord(ch) < 32 or ord(ch) == 127 for ch in valor)
            ):
                raise RuntimeError(
                    f"cabecera_invalida:{str(nombre or '')[:80]}"
                )
            mensaje[nombre] = valor
        mensaje.set_content(texto)
        for datos, maintype, subtype, nombre in adjuntos_validados:
            mensaje.add_attachment(
                datos,
                maintype=maintype,
                subtype=subtype,
                filename=nombre,
            )
        smtp = self._abrir_smtp()
        try:
            smtp.send_message(mensaje, to_addrs=[destinatario])
        except Exception:
            try:
                smtp.close()
            except Exception:
                pass
            raise
        try:
            smtp.quit()
        except Exception as exc:
            log.warning(
                "correo_cierre_smtp_error tipo=%s", type(exc).__name__
            )
            try:
                smtp.close()
            except Exception:
                pass
        return message_id

    async def enviar_aviso(
        self,
        destinatario: str,
        asunto: str,
        texto: str,
        *,
        html: str | None = None,
        imagenes: list[dict] | None = None,
    ) -> None:
        """Aviso multipart/alternative: texto/plain + related(html + PNG inline).

        Las imágenes viajan una sola vez como inline con `Content-ID` (`cid`)
        para el HTML; no se duplican como adjunto ni se usan recursos remotos.
        El texto plano conserva códigos e instrucciones por sí solo.
        """
        await asyncio.to_thread(
            self._enviar_aviso_sync, destinatario, asunto, texto, html, imagenes
        )

    async def enviar_paquete(
        self,
        destinatario: str,
        asunto: str,
        texto: str,
        paquetes: list[Package],
        *,
        html: str | None = None,
        imagenes: list[dict] | None = None,
    ) -> None:
        # Alias heredado: la firma posicional se conserva, aunque el aviso ya no
        # depende de la lista de paquetes.
        del paquetes
        await self.enviar_aviso(
            destinatario, asunto, texto, html=html, imagenes=imagenes
        )

    def _enviar_aviso_sync(
        self,
        destinatario: str,
        asunto: str,
        texto: str,
        html_texto: str | None,
        imagenes: list[dict] | None,
    ) -> None:
        mensaje = EmailMessage()
        mensaje["From"] = self.remitente
        mensaje["To"] = destinatario
        mensaje["Subject"] = asunto
        mensaje.set_content(texto)
        cuerpo_html = html_texto or (
            "<p>" + html.escape(texto).replace("\n", "<br>") + "</p>"
        )
        mensaje.add_alternative(cuerpo_html, subtype="html")
        parte_html = mensaje.get_body(preferencelist=("html",))
        if parte_html is None:
            raise RuntimeError("aviso_sin_parte_html")
        lista = list(imagenes or [])
        for imagen in lista:
            datos = imagen.get("bytes") or b""
            if not datos:
                continue
            mime = imagen.get("mime") or "image/png"
            subtipo = mime.split("/", 1)[-1] if "/" in mime else "png"
            cid = str(imagen.get("cid") or "")
            if not cid:
                continue
            if not cid.startswith("<"):
                cid = f"<{cid}>"
            parte_html.add_related(
                datos,
                maintype="image",
                subtype=subtipo,
                cid=cid or None,
                filename=imagen.get("filename"),
                disposition="inline",
            )
        with self._abrir_smtp() as smtp:
            smtp.send_message(mensaje, to_addrs=[destinatario])

    def _abrir_smtp(self):
        smtp = smtplib.SMTP(self.host, self.puerto, timeout=TIEMPO_ESPERA_SEGUNDOS)
        try:
            smtp.ehlo()
            if self.tls:
                # Contexto por defecto: verifica certificado y nombre del servidor.
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
            if self.usuario and self.password:
                smtp.login(self.usuario, self.password)
        except Exception:
            smtp.close()
            raise
        return smtp

    async def probar(self) -> None:
        await asyncio.to_thread(self._probar_sync)

    def _probar_sync(self) -> None:
        with self._abrir_smtp() as smtp:
            smtp.noop()


class AdaptadorWhatsApp:
    """API de Twilio para WhatsApp. Requiere Account SID, token y remitente.

    `modo` solo etiqueta el intento en modo seco; no cambia la URL ni el
    comportamiento del envío.
    """

    soporta_imagenes = False
    soporta_aviso_completo = True

    def __init__(
        self,
        *,
        sid: str = "",
        token: str = "",
        remitente: str = "",
        modo: str = "sandbox",
        habilitado_global: bool = True,
        plantilla_invitacion_sid: str = "",
        plantilla_paquete_sid: str = "",
    ):
        self.sid = sid
        self.token = token
        self.remitente = integraciones.normalizar_remitente_whatsapp(remitente)
        self.modo = modo
        self.habilitado_global = habilitado_global
        self.plantilla_invitacion_sid = plantilla_invitacion_sid
        self.plantilla_paquete_sid = plantilla_paquete_sid

    @classmethod
    def desde_entorno(cls) -> "AdaptadorWhatsApp":
        return cls(**integraciones.twilio_desde_entorno())

    @property
    def configurado(self) -> bool:
        return bool(self.sid and self.token and self.remitente)

    @property
    def configurado_paquete(self) -> bool:
        if not self.configurado:
            return False
        return self.modo != "produccion" or bool(self.plantilla_paquete_sid)

    @property
    def configurado_invitacion(self) -> bool:
        if not self.configurado:
            return False
        return self.modo != "produccion" or bool(self.plantilla_invitacion_sid)

    async def enviar(self, destinatario: str, asunto: str, texto: str) -> None:
        if self.modo == "produccion":
            raise PlantillaNoConfigurada(
                "En producción la app solo envía plantillas aprobadas de WhatsApp"
            )
        await asyncio.to_thread(self._enviar_texto_sync, destinatario, texto)

    async def enviar_paquete(
        self,
        destinatario: str,
        asunto: str,
        texto: str,
        paquetes: list[Package],
        *,
        resumen: str | None = None,
        media_urls: list[str] | None = None,
    ) -> None:
        if not paquetes:
            return
        if self.modo == "produccion":
            if not self.plantilla_paquete_sid:
                raise PlantillaNoConfigurada("Plantilla de aviso de paquete no configurada")
            variables = {
                "1": str(len(paquetes)),
                "2": _resumen_plantilla(resumen, paquetes),
            }
            await asyncio.to_thread(
                self._enviar_plantilla_sync, destinatario, self.plantilla_paquete_sid, variables
            )
            return
        await asyncio.to_thread(
            self._enviar_texto_sync, destinatario, texto, media_urls=media_urls
        )

    async def enviar_invitacion(
        self, destinatario: str, asunto: str, texto: str, *, variables: dict[str, str]
    ) -> None:
        if self.modo == "produccion":
            if not self.plantilla_invitacion_sid:
                raise PlantillaNoConfigurada("Plantilla de invitación no configurada")
            await asyncio.to_thread(
                self._enviar_plantilla_sync,
                destinatario,
                self.plantilla_invitacion_sid,
                variables,
            )
            return
        await self.enviar(destinatario, asunto, texto)

    async def probar(self) -> None:
        await asyncio.to_thread(self._probar_sync)

    def _destino(self, destinatario: str) -> str:
        return (
            destinatario
            if destinatario.startswith("whatsapp:")
            else "whatsapp:" + _con_prefijo_mas(destinatario)
        )

    def _peticion_twilio(self, url: str, *, datos: bytes | None = None) -> None:
        peticion = Request(url, data=datos, method="POST" if datos is not None else "GET")
        credenciales = base64.b64encode(f"{self.sid}:{self.token}".encode("utf-8")).decode("ascii")
        peticion.add_header("Authorization", f"Basic {credenciales}")
        if datos is not None:
            peticion.add_header("Content-Type", "application/x-www-form-urlencoded")
        try:
            with urlopen(peticion, timeout=TIEMPO_ESPERA_SEGUNDOS) as respuesta:
                respuesta.read()
        except HTTPError as exc:
            # El cuerpo de Twilio incluye el destinatario: solo se conserva el
            # código de error, no el cuerpo ni el número.
            codigo = None
            try:
                cuerpo = json.loads(exc.read().decode("utf-8", errors="replace"))
                codigo = cuerpo.get("code")
            except (TypeError, ValueError):
                pass
            sufijo = f" ({codigo})" if codigo else ""
            raise RuntimeError(f"Twilio respondió {exc.code}{sufijo}") from exc
        except (URLError, OSError) as exc:
            # Sin URL ni destinatario: `detalle_error` lo reduce a red.
            raise RuntimeError(f"Twilio no respondió: {type(exc).__name__}") from exc

    def _url_mensajes(self) -> str:
        return f"https://api.twilio.com/2010-04-01/Accounts/{quote(self.sid, safe='')}/Messages.json"

    def _enviar_texto_sync(
        self, destinatario: str, texto: str, *, media_urls: list[str] | None = None
    ) -> None:
        pares = [
            ("From", self.remitente),
            ("To", self._destino(destinatario)),
            ("Body", texto),
        ]
        for url in media_urls or []:
            if url:
                pares.append(("MediaUrl", url))
        datos = urlencode(pares, doseq=True).encode("utf-8")
        self._peticion_twilio(self._url_mensajes(), datos=datos)

    def _enviar_plantilla_sync(
        self, destinatario: str, sid: str, variables: dict[str, str]
    ) -> None:
        datos = urlencode(
            {
                "From": self.remitente,
                "To": self._destino(destinatario),
                "ContentSid": sid,
                "ContentVariables": json.dumps(variables, ensure_ascii=False),
            }
        ).encode("utf-8")
        self._peticion_twilio(self._url_mensajes(), datos=datos)

    def _probar_sync(self) -> None:
        if not self.sid or not self.token:
            raise RuntimeError("Faltan credenciales de Twilio")
        url = f"https://api.twilio.com/2010-04-01/Accounts/{quote(self.sid, safe='')}.json"
        self._peticion_twilio(url)


def adaptadores_actuales(
    db: Session | None = None, *, crear: bool = True
) -> dict[str, Adaptador]:
    """Construye los canales desde la configuración global guardada.

    Si el llamador ya tiene una sesión abierta (por ejemplo, un handler que
    va a responder el estado de aviso tras registrar un paquete), se reutiliza
    en lugar de abrir una conexión nueva solo para leer la configuración.
    `crear=False` evita persistir la fila singleton desde una lectura de estado.
    """
    def _construir(sesion: Session) -> dict[str, Adaptador]:
        reg = integraciones.obtener(sesion, crear=crear)
        smtp = integraciones.smtp_guardado(reg) or {}
        twilio = integraciones.twilio_guardado(reg) or {}
        return {
            CANAL_EMAIL: AdaptadorEmail(
                **smtp,
                habilitado_global=bool(reg.email_maestro_habilitado) if reg is not None else False,
            ),
            CANAL_WHATSAPP: AdaptadorWhatsApp(
                **twilio,
                habilitado_global=bool(reg.whatsapp_maestro_habilitado) if reg is not None else False,
                plantilla_invitacion_sid=(reg.plantilla_invitacion_sid or "") if reg is not None else "",
                plantilla_paquete_sid=(reg.plantilla_paquete_sid or "") if reg is not None else "",
            ),
        }

    if db is not None:
        return _construir(db)
    with SessionLocal() as sesion:
        return _construir(sesion)


def fecha_en_zona(ahora: datetime, zona) -> str:
    """Fecha local del conjunto en una zona horaria dada."""
    momento = ahora if ahora.tzinfo else ahora.replace(tzinfo=timezone.utc)
    return momento.astimezone(zona).date().isoformat()


def fecha_bogota(ahora: datetime) -> str:
    """Fecha local de Colombia a partir de una hora UTC naive.

    Se conserva por compatibilidad con pruebas y datos históricos de conjuntos
    en CO; el envío real usa la zona horaria efectiva del conjunto
    (`zona_horaria_efectiva` + `fecha_en_zona`).
    """
    return fecha_en_zona(ahora, BOGOTA)


def clave_unica(package_id: int, canal: str, fecha: str) -> str:
    """Llave diaria que hace única la combinación paquete + canal + fecha."""
    return f"{package_id}:{canal}:{fecha}"


def _idioma_efectivo(idioma: str | None) -> str:
    """Idioma explícito del aviso o, si falta, el del contexto actual."""
    return i18n.idioma_de_destinatario(
        None, idioma if idioma is not None else i18n.idioma_contexto_bruto()
    )


def _partes_paquete(paquete: Package, idioma: str | None = None) -> list[str]:
    codigo = _idioma_efectivo(idioma)
    partes = []
    if paquete.short_code:
        partes.append(
            i18n.traducir(codigo, "paquetes.aviso_codigo", codigo=paquete.short_code)
        )
    if paquete.numero_guia:
        partes.append(
            i18n.traducir(codigo, "paquetes.aviso_guia", guia=paquete.numero_guia)
        )
    if paquete.description:
        partes.append(" ".join(paquete.description.split()))
    return partes


def resumen_paquetes(paquetes: list[Package], idioma: str | None = None) -> str:
    """Una línea con códigos, guías y descripciones para la variable {{2}}."""
    if not paquetes:
        return ""
    codigo = _idioma_efectivo(idioma)
    texto = " | ".join(
        " — ".join(_partes_paquete(paquete, codigo))
        or i18n.traducir(codigo, "paquetes.aviso_paquete_en_porteria")
        for paquete in paquetes
    )
    if len(texto) <= MAX_RESUMEN_PAQUETES:
        return texto
    return texto[: MAX_RESUMEN_PAQUETES - 1] + "…"


def _recortar_sin_partir_urls(texto: str, limite: int) -> str:
    """Recorta texto plano sin dejar una URL a medias al final.

    Si el corte cae dentro de un enlace `http(s)://…`, descarta ese enlace
    parcial. Si la URL cabe completa antes del límite, conserva todo el texto
    previo. El resultado nunca supera `limite`.
    """
    if len(texto) <= limite:
        return texto
    if limite <= 0:
        return ""
    if limite == 1:
        return "…"
    corte = texto[: limite - 1]
    inicio = max(
        (corte.rfind(marca) for marca in ("https://", "http://")),
        default=-1,
    )
    if inicio >= 0:
        fin = len(texto)
        for delimitador in (" ", "|", "\n", ")", "]", ">"):
            posicion = texto.find(delimitador, inicio)
            if posicion != -1:
                fin = min(fin, posicion)
        if fin > limite - 1:
            corte = corte[:inicio].rstrip(" |·—-:(")
    return corte[: limite - 1].rstrip() + "…"


def _recortar_resumen_base(base: str, limite: int) -> str:
    """Recorta datos del resumen por unidades separadas con ` | `."""
    if len(base) <= limite:
        return base
    partes = base.split(" | ")
    if len(partes) > 1:
        elegidas: list[str] = []
        usado = 0
        for parte in partes:
            extra = len(parte) + (3 if elegidas else 0)
            if usado + extra > limite:
                break
            elegidas.append(parte)
            usado += extra
        if elegidas:
            return " | ".join(elegidas)
    return _recortar_sin_partir_urls(base, limite)


def _resumen_con_urls(
    texto: str,
    urls: list[str],
    limite: int = MAX_RESUMEN_PAQUETES,
    *,
    idioma: str | None = None,
) -> str:
    """Resumen acotado a `limite` que conserva URLs completas.

    Primero conserva códigos y datos; agrega las URLs que quepan. Si la primera
    URL no cabe junto a todo el texto, recorta los datos para dejar espacio a
    esa URL completa en lugar de partirla. Si ni la URL cabe, la omite: Twilio
    rechaza o trunca enlaces rotos y no vale la pena enviarlos.
    """
    codigo = _idioma_efectivo(idioma)
    sufijos = [
        i18n.traducir(codigo, "paquetes.aviso_resumen_url", url=url)
        for url in urls
        if url
    ]
    if not sufijos:
        return _recortar_sin_partir_urls(texto, limite)
    base = (texto or "").strip()
    agregados: list[str] = []
    restante = limite - len(base)
    for sufijo in sufijos:
        extra = len(sufijo) + (3 if (base or agregados) else 0)
        if extra <= restante:
            agregados.append(sufijo)
            restante -= extra
        else:
            break
    if not agregados:
        primera = sufijos[0]
        espacio = limite - len(primera) - 3
        if espacio >= 0:
            base = _recortar_resumen_base(base, espacio) if base else ""
            agregados = [primera]
        else:
            return _recortar_sin_partir_urls(texto, limite)
    partes = ([base] if base else []) + agregados
    return " | ".join(partes)


def _resumen_plantilla(
    resumen: str | None, paquetes: list[Package], idioma: str | None = None
) -> str:
    """Variable {{2}} de producción: resumen enriquecido o el histórico.

    El límite de la variable es `MAX_RESUMEN_PAQUETES`; un resumen ajeno se
    recorta sin partir una URL y el interno ya viene acotado con sus enlaces.
    """
    if resumen is None:
        return resumen_paquetes(paquetes, idioma=idioma)
    return _recortar_sin_partir_urls(resumen, MAX_RESUMEN_PAQUETES)


def _partes_aviso(
    paquete: Package, conjunto: Conjunto | None, idioma: str | None = None
) -> list[str]:
    """Código, destino, guía y descripción del paquete para el aviso."""
    codigo = _idioma_efectivo(idioma)
    partes = []
    if paquete.short_code:
        partes.append(
            i18n.traducir(codigo, "paquetes.aviso_codigo", codigo=paquete.short_code)
        )
    if conjunto is not None:
        destino = texto_destino(
            conjunto, paquete.tower, paquete.apartment, mostrar_torre=True
        )
        if destino:
            partes.append(destino)
    if paquete.numero_guia:
        partes.append(
            i18n.traducir(codigo, "paquetes.aviso_guia", guia=paquete.numero_guia)
        )
    if paquete.description:
        descripcion = " ".join(str(paquete.description).split())
        if descripcion:
            partes.append(descripcion)
    return partes


def _linea_aviso(
    paquete: Package, conjunto: Conjunto | None, idioma: str | None = None
) -> str:
    codigo = _idioma_efectivo(idioma)
    return " — ".join(_partes_aviso(paquete, conjunto, codigo)) or i18n.traducir(
        codigo, "paquetes.aviso_paquete_en_porteria"
    )


def _base_publica(db: Session | None = None) -> str:
    """URL pública configurada (sin base de petición: el envío no tiene request)."""
    try:
        if db is not None:
            reg = integraciones.obtener(db, crear=False)
        else:
            with SessionLocal() as sesion:
                reg = integraciones.obtener(sesion, crear=False)
        return integraciones.resolver_url_publica(reg)[0]
    except Exception:
        log.exception("recordatorio_url_publica_falló")
        return ""


def construir_aviso_paquetes(
    paquetes: list[Package],
    *,
    conjunto: Conjunto | None = None,
    base_publica: str | None = None,
    para_tercero: bool = False,
    incluir_imagenes: bool = True,
    idioma: str | None = None,
) -> dict:
    """Aviso de paquetes en texto, HTML, imágenes y datos de WhatsApp.

    - Residente: QR firmado siempre y, si el conjunto usa `barras`, el Code128
      del código corto. Instrucción de presentar QR o código; el QR registra
      entrega segura.
    - Tercero: QR firmado siempre y, si el conjunto usa `barras`, el Code128;
      instrucción de presentar código y documento de identidad. Su QR sigue
      siendo una alternativa que no exonera. Un tercero histórico sin código
      corto en modo `barras` no tiene Code128 posible: queda el QR firmado.
    - Solo los primeros `MAX_IMAGENES_PAQUETES` paquetes llevan imágenes y URL
      pública; todos se listan en el texto con su código.
    """
    if not paquetes:
        return {
            "asunto": "",
            "texto": "",
            "html": "",
            "imagenes": [],
            "resumen": "",
            "media_urls": [],
        }
    codigo = _idioma_efectivo(idioma)
    total = len(paquetes)
    imagenes: list[dict] = []
    info: list[dict] = []
    for indice, paquete in enumerate(paquetes):
        url_pagina = None
        url_codigo = None
        url_barras = None
        imagenes_paquete: list[dict] = []
        if indice < MAX_IMAGENES_PAQUETES and conjunto is not None:
            token = reclamo_paquete.token_de_paquete(paquete)
            url_pagina = reclamo_paquete.url_pagina_absoluta(base_publica, token)
            url_codigo = reclamo_paquete.url_codigo_absoluta(base_publica, token)
            if reclamo_paquete.requiere_barras(paquete, conjunto):
                url_barras = reclamo_paquete.url_barras_absoluta(base_publica, token)
            if incluir_imagenes:
                for imagen in reclamo_paquete.imagenes_paquete(paquete, conjunto):
                    datos = dict(imagen)
                    datos["cid"] = f"paquete-{indice}-{len(imagenes)}@vie"
                    imagenes.append(datos)
                    imagenes_paquete.append(datos)
        info.append(
            {
                "paquete": paquete,
                "url_pagina": url_pagina,
                "url_codigo": url_codigo,
                "url_barras": url_barras,
                "imagenes": imagenes_paquete,
            }
        )

    if para_tercero:
        nombre = " ".join(str(paquetes[0].nombre_tercero or "").split())
        apertura = (
            i18n.traducir(codigo, "paquetes.aviso_tercero_nombre", nombre=nombre)
            if nombre
            else i18n.traducir(codigo, "paquetes.aviso_tercero_sin_nombre")
        )
        asunto = i18n.traducir(codigo, "paquetes.aviso_asunto_tercero")
        if conjunto is not None and any(
            reclamo_paquete.requiere_barras(paquete, conjunto)
            for paquete in paquetes[:MAX_IMAGENES_PAQUETES]
        ):
            instruccion = i18n.traducir(
                codigo, "paquetes.aviso_instruccion_tercero_barras"
            )
        else:
            instruccion = i18n.traducir(
                codigo, "paquetes.aviso_instruccion_tercero_qr"
            )
        lineas = [apertura, ""]
    else:
        clave_asunto = (
            "paquetes.aviso_asunto_uno"
            if total == 1
            else "paquetes.aviso_asunto_varios"
        )
        clave_apertura = (
            "paquetes.aviso_apertura_uno"
            if total == 1
            else "paquetes.aviso_apertura_varios"
        )
        asunto = i18n.traducir(codigo, clave_asunto, total=total)
        hay_barras = conjunto is not None and any(
            reclamo_paquete.requiere_barras(paquete, conjunto) for paquete in paquetes
        )
        if hay_barras:
            instruccion = i18n.traducir(
                codigo, "paquetes.aviso_instruccion_residente_barras"
            )
        else:
            instruccion = i18n.traducir(
                codigo, "paquetes.aviso_instruccion_residente_qr"
            )
        lineas = [i18n.traducir(codigo, clave_apertura, total=total), ""]

    abrir = i18n.traducir(codigo, "paquetes.aviso_abrir_aqui")
    pie = i18n.traducir(codigo, "paquetes.aviso_pie")
    for item in info:
        linea = "· " + _linea_aviso(item["paquete"], conjunto, codigo)
        if item["url_pagina"]:
            linea += "\n  " + abrir + " " + item["url_pagina"]
        lineas.append(linea)
    lineas += ["", instruccion, pie]
    texto = "\n".join(lineas)

    def esc(valor) -> str:
        return html.escape(str(valor if valor is not None else ""), quote=True)

    bloques_html = [f"<p>{esc(lineas[0])}</p>", "<ul>"]
    for item in info:
        contenido = esc(_linea_aviso(item["paquete"], conjunto, codigo))
        for imagen in item["imagenes"]:
            contenido += (
                f'<br><img src="cid:{esc(imagen["cid"])}" '
                f'alt="{esc(imagen.get("alt") or "")}">'
            )
        if item["url_pagina"]:
            url = esc(item["url_pagina"])
            contenido += f'<br>{esc(abrir)} <a href="{url}">{url}</a>'
        bloques_html.append(f"<li>{contenido}</li>")
    bloques_html.append("</ul>")
    bloques_html.append(f"<p>{esc(instruccion)}</p>")
    bloques_html.append(f"<p>{esc(pie)}</p>")
    html_texto = "".join(bloques_html)

    resumen = _resumen_con_urls(
        " | ".join(
            _linea_aviso(item["paquete"], conjunto, codigo) for item in info
        ),
        [item["url_pagina"] for item in info if item["url_pagina"]],
        idioma=codigo,
    )
    media_urls = [
        url
        for item in info
        for url in (item["url_codigo"], item["url_barras"])
        if url
    ]
    return {
        "asunto": asunto,
        "texto": texto,
        "html": html_texto,
        "imagenes": imagenes,
        "resumen": resumen,
        "media_urls": media_urls,
    }


def _rol_legible_visita(visit: Visit, idioma: str) -> str:
    rol = (visit.visitor_role or "").strip()
    if rol == "otro" and visit.visitor_role_otro:
        return i18n.traducir(
            idioma, "visitante.rol.otro_detalle", texto=visit.visitor_role_otro
        )
    clave = f"visitante.rol.{rol}"
    if rol and i18n.clave_existe(clave, idioma):
        return i18n.traducir(idioma, clave)
    return rol


def _fecha_pase_local(visit: Visit, conjunto: Conjunto | None) -> str:
    valor = visit.expires_at
    if valor is None:
        return ""
    zona = (
        zona_horaria_efectiva(conjunto)
        if conjunto is not None
        else zona_horaria_de(perfil_seguro(None))
    )
    momento = valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)
    return momento.astimezone(zona).strftime("%d/%m/%Y %H:%M")


def construir_aviso_visita(
    visit: Visit,
    conjunto: Conjunto | None,
    *,
    incluir_imagenes: bool = True,
    idioma: str | None = None,
) -> dict:
    """Aviso de pase de visita en texto, HTML e imagen PNG inline.

    Incluye visitante, conjunto, destino, rol legible, código corto, vigencia
    en la zona efectiva del conjunto e instrucciones distintas si la visita
    está pendiente o ya ingresó. No incluye documento, foto ni datos de otros
    residentes, y no usa recursos remotos.
    """
    codigo = _idioma_efectivo(idioma)
    visitante = " ".join(str(visit.visitor_name or "").split())
    rol = _rol_legible_visita(visit, codigo)
    conjunto_nombre = (
        " ".join(str(conjunto.name or "").split()) if conjunto is not None else ""
    )
    destino = (
        texto_destino(conjunto, visit.tower, visit.apartment, mostrar_torre=True)
        if conjunto is not None
        else ""
    )
    vigencia = _fecha_pase_local(visit, conjunto)
    asunto = i18n.traducir(codigo, "guarda.pase_ingreso_titulo")
    if conjunto_nombre:
        asunto = f"{asunto} — {conjunto_nombre}"
    etiquetas = [
        (i18n.traducir(codigo, "guarda.pase_visitante"), visitante),
        (i18n.traducir(codigo, "base.conjunto"), conjunto_nombre),
        (i18n.traducir(codigo, "guarda.destino"), destino),
        (i18n.traducir(codigo, "comun.rol"), rol),
        (i18n.traducir(codigo, "guarda.pase_codigo"), visit.short_code or ""),
        (i18n.traducir(codigo, "residente.vigencia"), vigencia),
    ]
    if visit.status == "dentro":
        instruccion = i18n.traducir(codigo, "guarda.visita_ya_ingreso")
    else:
        instruccion = " ".join(
            (
                i18n.traducir(codigo, "guarda.pase_instruccion_visitante"),
                i18n.traducir(codigo, "guarda.pase_un_solo_uso"),
            )
        )
    pie = i18n.traducir(codigo, "paquetes.aviso_pie")
    seguridad = i18n.traducir(codigo, "guarda.pase_no_reenviar")
    lineas = [f"{etiqueta}: {valor}" for etiqueta, valor in etiquetas]
    lineas += ["", instruccion, seguridad, pie]
    texto = "\n".join(lineas)

    imagenes: list[dict] = []
    bloque_imagen = ""
    if incluir_imagenes:
        token = sign_visit(visit.uuid)
        lineas_img = codigos.lineas_leyenda_visita(
            visit,
            conjunto,
            destino=destino,
            idioma=codigo,
        )
        try:
            datos, _formato = codigos.codigo_pase_png_bytes(
                conjunto,
                token,
                visit.short_code,
                lineas_img,
            )
        except codigos.CodigoCortoRequerido:
            datos = b""
        if datos:
            alt = i18n.traducir(codigo, "guarda.pase_visita_archivo")
            imagen = {
                "bytes": datos,
                "mime": "image/png",
                "cid": "pase-visita@vie",
                "filename": codigos.nombre_archivo_pase(visit.short_code),
                "alt": alt,
            }
            imagenes.append(imagen)
            cid = html.escape(imagen["cid"], quote=True)
            bloque_imagen = (
                '<p><img src="cid:' + cid + '" alt="'
                + html.escape(alt, quote=True) + '"></p>'
            )

    def esc(valor) -> str:
        return html.escape(str(valor if valor is not None else ""), quote=True)

    bloques = ["<ul>"]
    for etiqueta, valor in etiquetas:
        bloques.append(
            f"<li><strong>{esc(etiqueta)}:</strong> {esc(valor)}</li>"
        )
    bloques.append("</ul>")
    if bloque_imagen:
        bloques.append(bloque_imagen)
    bloques.append(f"<p>{esc(instruccion)}</p>")
    bloques.append(f"<p>{esc(seguridad)}</p>")
    bloques.append(f"<p>{esc(pie)}</p>")
    return {
        "asunto": asunto,
        "texto": texto,
        "html": "".join(bloques),
        "imagenes": imagenes,
    }


def texto_paquetes(
    paquetes: list[Package], idioma: str | None = None
) -> tuple[str, str]:
    """Asunto y cuerpo de un residente con N paquetes sin reclamar.

    Incluye código corto y guía cuando existen; nunca la foto ni datos de
    contacto. El asunto es para email y lo ignora WhatsApp. Sin `idioma`
    explícito usa el del contexto activo y, si no hay, español.
    """
    if not paquetes:
        return "", ""
    codigo = _idioma_efectivo(idioma)
    total = len(paquetes)
    clave_asunto = (
        "paquetes.aviso_asunto_uno" if total == 1 else "paquetes.aviso_asunto_varios"
    )
    clave_apertura = (
        "paquetes.aviso_apertura_uno"
        if total == 1
        else "paquetes.aviso_apertura_varios"
    )
    clave_reclamo = (
        "paquetes.aviso_reclamar_uno"
        if total == 1
        else "paquetes.aviso_reclamar_varios"
    )
    asunto = i18n.traducir(codigo, clave_asunto, total=total)
    lineas = [i18n.traducir(codigo, clave_apertura, total=total), ""]
    for paquete in paquetes:
        lineas.append(
            "· "
            + (
                " — ".join(_partes_paquete(paquete, codigo))
                or i18n.traducir(codigo, "paquetes.aviso_paquete_en_porteria")
            )
        )
    lineas += [
        "",
        i18n.traducir(codigo, clave_reclamo),
        i18n.traducir(codigo, "paquetes.aviso_pie"),
    ]
    return asunto, "\n".join(lineas)


def _conjunto_de_residente(residente: User, db: Session | None = None):
    """Conjunto del residente; reintenta por id y degrada a None si falla."""
    try:
        return residente.conjunto
    except (SQLAlchemyError, DetachedInstanceError) as exc:
        if db is not None and getattr(residente, "conjunto_id", None) is not None:
            log.warning(
                "recordatorio_conjunto_reintento residente=%s tipo=%s",
                getattr(residente, "username", "?"),
                type(exc).__name__,
            )
            try:
                return db.get(Conjunto, residente.conjunto_id)
            except SQLAlchemyError:
                log.exception(
                    "recordatorio_conjunto_fallo residente=%s",
                    getattr(residente, "username", "?"),
                )
                return None
        log.warning(
            "recordatorio_conjunto_fallo residente=%s tipo=%s; se usa correo por defecto",
            getattr(residente, "username", "?"),
            type(exc).__name__,
        )
        return None


def _destinatarios(residente: User, perfil: PerfilPais) -> dict[str, str]:
    """Contactos listos para cada canal.

    Un valor histórico inválido apaga ese canal y se registra; el barrido
    sigue con el resto. `ContactoInvalido` se captura aquí a propósito: el
    envío es best effort y no debe detener a los demás residentes. El perfil
    se recibe ya derivado una sola vez para la zona horaria y los contactos.
    """
    destinos = {}
    for canal, valor in (
        (CANAL_EMAIL, residente.email),
        (CANAL_WHATSAPP, residente.celular),
    ):
        if not valor:
            continue
        try:
            if canal == CANAL_EMAIL:
                normalizado = normalizar_email(valor)
            else:
                normalizado = celular_para_whatsapp(valor, perfil)
        except ContactoInvalido:
            normalizado = None
        if not normalizado:
            log.warning("recordatorio_contacto_invalido canal=%s residente=%s", canal, residente.username)
            continue
        destinos[canal] = normalizado if canal == CANAL_EMAIL else "+" + normalizado
    return destinos


def _paquetes_pendientes(db: Session, residente_id: int) -> list[Package]:
    return (
        db.query(Package)
        .filter(
            Package.resident_id == residente_id,
            Package.status == "en_porteria",
            Package.tercero.is_(False),
            Package.importado_contingencia.is_(False),
        )
        .order_by(Package.id)
        .all()
    )


def _paquetes_avisados(db: Session, paquete_ids: list[int], canal: str, corte: datetime) -> set[int]:
    """Paquetes con un envío real dentro de la ventana de tres días.

    `seco` y `error` son auditoría, no avisos: si el canal se configura
    después, el primer barrido puede enviar. La clave diaria sigue impidiendo
    un segundo intento el mismo día.
    """
    if not paquete_ids:
        return set()
    filas = (
        db.query(NotificationLog.package_id)
        .filter(
            NotificationLog.package_id.in_(paquete_ids),
            NotificationLog.canal == canal,
            NotificationLog.estado == ESTADO_ENVIADO,
            NotificationLog.enviado_at > corte,
        )
        .all()
    )
    return {fila[0] for fila in filas}


def detalle_error(exc: Exception) -> str:
    """Detalle sin duplicar el destinatario que ya guarda `destinatario`."""
    if isinstance(exc, PlantillaNoConfigurada):
        return str(exc)
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "SMTPRecipientsRefused: destinatario rechazado"
    if isinstance(exc, smtplib.SMTPException):
        return f"SMTPException: {type(exc).__name__}"
    if isinstance(exc, OSError):
        return f"{type(exc).__name__}: error de red"
    if isinstance(exc, RuntimeError) and str(exc).startswith(
        ("Twilio respondió ", "Twilio no respondió: ", "En producción la app solo envía")
    ):
        # Mensajes propios del adaptador: ya vienen sin destinatario ni URL.
        return str(exc)
    return type(exc).__name__


def _reclamar(
    db: Session,
    paquetes: list[Package],
    canal: str,
    destinatario: str,
    ahora: datetime,
    fecha: str,
) -> list[NotificationLog]:
    """Reclama cada paquete en un savepoint y confirma todo una sola vez.

    La fila nace como `error` con el detalle 'intento en curso' y se actualiza
    tras el envío. Si otra instancia ya reclamó un paquete, se revierte solo su
    savepoint; el resto de la tanda sigue. Un fallo distinto de la llave
    duplicada aborta la transacción completa, así que no quedan reclamos
    parciales.
    """
    filas = []
    omitidos = 0
    for paquete in paquetes:
        fila = NotificationLog(
            package_id=paquete.id,
            canal=canal,
            destinatario=destinatario,
            enviado_at=ahora,
            estado=ESTADO_ERROR,
            error="intento en curso",
            clave_unica=clave_unica(paquete.id, canal, fecha),
        )
        try:
            with db.begin_nested():
                db.add(fila)
                db.flush()
        except IntegrityError:
            # El savepoint ya se revirtió, pero la instancia fallida puede
            # seguir en `session.new`; se expulsa antes de consultar para que
            # el autoflush no la reinserte. Solo se omite si la clave ya
            # existe; un FK o un NOT NULL se propaga.
            clave = fila.clave_unica
            if fila in db:
                db.expunge(fila)
            existe = (
                db.query(NotificationLog.id)
                .filter(NotificationLog.clave_unica == clave)
                .first()
            )
            if existe is None:
                raise
            omitidos += 1
            continue
        filas.append(fila)
    if filas:
        db.commit()
    if omitidos:
        log.info("recordatorio_omitido canal=%s paquetes=%s motivo=clave_duplicada", canal, omitidos)
    return filas


def _marcar(
    db: Session,
    filas: list[NotificationLog],
    estado: str,
    error: str | None = None,
    ahora: datetime | None = None,
) -> None:
    for fila in filas:
        fila.estado = estado
        fila.error = error
        if estado == ESTADO_ENVIADO and ahora is not None:
            fila.enviado_at = ahora
    db.commit()


def _canal_habilitado(conjunto, canal: str, adaptador: Adaptador | None = None) -> bool:
    """Interruptor del conjunto + maestro global; apagado no reclama ni toca red.

    Un conjunto ausente (dato corrupto) mantiene el correo como antes y apaga
    WhatsApp."""
    if adaptador is not None and not adaptador.habilitado_global:
        return False
    if conjunto is None:
        return canal == CANAL_EMAIL
    if canal == CANAL_WHATSAPP:
        return bool(conjunto.whatsapp_habilitado)
    if canal == CANAL_EMAIL:
        return bool(getattr(conjunto, "email_habilitado", True))
    return False


def _configurado_canal(adaptador: Adaptador | None, canal: str) -> bool:
    if adaptador is None:
        return False
    configurado = bool(getattr(adaptador, "configurado", False))
    if canal == CANAL_WHATSAPP:
        configurado = bool(getattr(adaptador, "configurado_paquete", configurado))
    return configurado


def estado_avisos(
    conjunto: Conjunto | None,
    *,
    email: str | None,
    celular: str | None,
    adaptadores: dict[str, Adaptador] | None = None,
    db: Session | None = None,
) -> dict[str, str]:
    """Estado sin red de los avisos de correo y WhatsApp para un contacto.

    Orden de decisión: sin contacto válido → `sin_contacto`; interruptor del
    conjunto o maestro global apagado → `desactivado`; encendido sin
    credenciales (o sin plantilla de paquete en producción) →
    `sin_configurar`; resto → `programado`. No expone el correo ni el número.
    """
    canales = (
        adaptadores
        if adaptadores is not None
        else adaptadores_actuales(db, crear=False)
    )
    perfil = perfil_seguro(conjunto.pais if conjunto is not None else None)
    try:
        email_valido = normalizar_email(email)
    except ContactoInvalido:
        email_valido = None
    try:
        celular_valido = celular_para_whatsapp(celular, perfil)
    except ContactoInvalido:
        celular_valido = None
    destinos = {
        CANAL_EMAIL: email_valido,
        CANAL_WHATSAPP: celular_valido,
    }
    resultado: dict[str, str] = {}
    for canal in CANALES:
        if not destinos.get(canal):
            resultado[canal] = AVISO_SIN_CONTACTO
            continue
        adaptador = canales.get(canal)
        if not _canal_habilitado(conjunto, canal, adaptador):
            resultado[canal] = AVISO_DESACTIVADO
            continue
        resultado[canal] = (
            AVISO_PROGRAMADO
            if _configurado_canal(adaptador, canal)
            else AVISO_SIN_CONFIGURAR
        )
    return resultado


def estado_correo(
    conjunto: Conjunto | None,
    email: str | None = None,
    adaptadores: dict[str, Adaptador] | None = None,
    db: Session | None = None,
) -> str:
    """Estado sin red del canal de correo para un destinatario.

    Orden: sin correo válido → `sin_contacto`; interruptor del conjunto o
    maestro global apagado → `desactivado`; encendido sin credenciales →
    `sin_configurar`; resto → `programado` (encolado, nunca entregado). No
    devuelve estado de WhatsApp: las visitas no envían WhatsApp automático.
    """
    try:
        correo = normalizar_email(email)
    except ContactoInvalido:
        correo = None
    if not correo:
        return AVISO_SIN_CONTACTO
    canales = (
        adaptadores
        if adaptadores is not None
        else adaptadores_actuales(db, crear=False)
    )
    adaptador = canales.get(CANAL_EMAIL)
    if not _canal_habilitado(conjunto, CANAL_EMAIL, adaptador):
        return AVISO_DESACTIVADO
    return (
        AVISO_PROGRAMADO
        if _configurado_canal(adaptador, CANAL_EMAIL)
        else AVISO_SIN_CONFIGURAR
    )


def estado_aviso_visita(
    visit: Visit,
    conjunto: Conjunto | None,
    *,
    adaptadores: dict[str, Adaptador] | None = None,
    db: Session | None = None,
) -> dict[str, str]:
    """Estado del correo del pase de visita (solo clave `email`)."""
    return {
        "email": estado_correo(
            conjunto,
            email=visit.visitor_email,
            adaptadores=adaptadores,
            db=db,
        )
    }


def estado_aviso_paquete(
    pkg: Package,
    conjunto: Conjunto | None,
    residente: User | None = None,
    *,
    adaptadores: dict[str, Adaptador] | None = None,
    db: Session | None = None,
) -> dict[str, str]:
    """Estado del correo del pase de paquete (tercero o cuenta del residente)."""
    if pkg.tercero:
        email = pkg.tercero_email
    else:
        if residente is None and db is not None:
            residente = db.get(User, pkg.resident_id)
        email = residente.email if residente is not None else None
    return {
        "email": estado_correo(
            conjunto,
            email=email,
            adaptadores=adaptadores,
            db=db,
        )
    }


def _aviso_para_canal(
    canal: str,
    paquetes: list[Package],
    *,
    conjunto: Conjunto | None,
    base_publica: str,
    para_tercero: bool,
    adaptador: Adaptador,
    idioma: str,
) -> dict:
    incluir_imagenes = canal == CANAL_EMAIL and bool(
        getattr(adaptador, "soporta_imagenes", False)
    )
    return construir_aviso_paquetes(
        paquetes,
        conjunto=conjunto,
        base_publica=base_publica,
        para_tercero=para_tercero,
        incluir_imagenes=incluir_imagenes,
        idioma=idioma,
    )


async def _enviar_aviso(
    adaptador: Adaptador,
    canal: str,
    destinatario: str,
    aviso: dict,
    paquetes: list[Package],
) -> None:
    """Envía con el contrato explícito de cada adaptador real.

    Los dobles de prueba que solo implementan `enviar_paquete(dest, asunto,
    texto, paquetes)` o `enviar(...)` siguen funcionando sin kwargs nuevos.
    """
    enviar = getattr(adaptador, "enviar_paquete", None)
    if enviar is None:
        await adaptador.enviar(destinatario, aviso["asunto"], aviso["texto"])
        return
    if not getattr(adaptador, "soporta_aviso_completo", False):
        await enviar(destinatario, aviso["asunto"], aviso["texto"], paquetes)
        return
    if getattr(adaptador, "soporta_imagenes", False):
        await enviar(
            destinatario,
            aviso["asunto"],
            aviso["texto"],
            paquetes,
            html=aviso["html"],
            imagenes=aviso["imagenes"],
        )
    else:
        await enviar(
            destinatario,
            aviso["asunto"],
            aviso["texto"],
            paquetes,
            resumen=aviso["resumen"],
            media_urls=aviso["media_urls"],
        )


async def enviar_a_residente(
    db: Session,
    residente: User,
    *,
    ahora: datetime | None = None,
    adaptadores: dict[str, Adaptador] | None = None,
    paquetes: list[Package] | None = None,
    avisados: set[tuple[int, str]] | None = None,
) -> int:
    """Un mensaje por residente y canal, con el total de paquetes pendientes.

    Devuelve cuántos envíos de canal se completaron. Un canal que falla no
    impide el otro: cada uno tiene su propia fila y su propio try.
    `paquetes` y `avisados` los precarga el barrido para no consultar la base
    una vez por residente; el disparo inmediato los deja en None. `avisados`
    es un snapshot inmutable de los envíos previos: cada residente se procesa
    una sola vez por barrido.
    """
    momento = ahora or utcnow()
    canales = adaptadores if adaptadores is not None else adaptadores_actuales(db)
    if paquetes is None:
        paquetes = _paquetes_pendientes(db, residente.id)
    if not paquetes:
        return 0
    # El idioma se resuelve una sola vez por destinatario: preferencia de la
    # cuenta, luego el contexto de la petición si existe, y español.
    idioma = i18n.idioma_de_destinatario(
        getattr(residente, "idioma", None), i18n.idioma_contexto_bruto()
    )
    # El mensaje lleva el total y todos los pendientes: el residente ve el
    # acumulado. El reclamo y la marca de aviso son por paquete elegible.
    conjunto = _conjunto_de_residente(residente, db)
    perfil = perfil_seguro(conjunto.pais if conjunto is not None else None)
    destinos = _destinatarios(residente, perfil)
    zona = zona_horaria_efectiva(conjunto) if conjunto is not None else zona_horaria_de(perfil)
    fecha = fecha_en_zona(momento, zona)
    corte = momento - timedelta(days=DIAS_ENTRE_RECORDATORIOS)
    base_publica: str | None = None
    aviso_email: dict | None = None
    aviso_texto: dict | None = None
    enviados = 0
    for canal in CANALES:
        destinatario = destinos.get(canal)
        adaptador = canales.get(canal)
        if not destinatario or adaptador is None:
            continue
        if not _canal_habilitado(conjunto, canal, adaptador):
            continue
        if avisados is None:
            avisados_canal = _paquetes_avisados(db, [p.id for p in paquetes], canal, corte)
        else:
            avisados_canal = {paquete_id for paquete_id, otro in avisados if otro == canal}
        elegibles = [p for p in paquetes if p.id not in avisados_canal]
        if not elegibles:
            continue
        try:
            filas = _reclamar(db, elegibles, canal, destinatario, momento, fecha)
        except Exception:
            db.rollback()
            log.exception("recordatorio_reclamo_falló canal=%s residente=%s", canal, residente.username)
            continue
        if not filas:
            continue
        if not _configurado_canal(adaptador, canal):
            _marcar(db, filas, ESTADO_SECO)
            log.info(
                "recordatorio_seco canal=%s paquetes=%s residente=%s modo=%s",
                canal,
                len(filas),
                residente.username,
                getattr(adaptador, "modo", ""),
            )
            continue
        try:
            if base_publica is None:
                base_publica = _base_publica(db)
            if canal == CANAL_EMAIL and bool(
                getattr(adaptador, "soporta_imagenes", False)
            ):
                if aviso_email is None:
                    aviso_email = _aviso_para_canal(
                        canal,
                        paquetes,
                        conjunto=conjunto,
                        base_publica=base_publica,
                        para_tercero=False,
                        adaptador=adaptador,
                        idioma=idioma,
                    )
                aviso = aviso_email
            else:
                if aviso_texto is None:
                    aviso_texto = _aviso_para_canal(
                        canal,
                        paquetes,
                        conjunto=conjunto,
                        base_publica=base_publica,
                        para_tercero=False,
                        adaptador=adaptador,
                        idioma=idioma,
                    )
                aviso = aviso_texto
            await _enviar_aviso(adaptador, canal, destinatario, aviso, paquetes)
        except asyncio.CancelledError:
            # `to_thread` no interrumpe el envío: el hilo puede completarlo y
            # la fila queda en error; el día siguiente puede reintentar. Se
            # intenta marcar; si la base también falla, el barrido siguiente
            # reintenta la fila.
            try:
                _marcar(db, filas, ESTADO_ERROR, "cancelado al apagar")
            except Exception:
                db.rollback()
            raise
        except Exception as exc:
            _marcar(db, filas, ESTADO_ERROR, detalle_error(exc))
            log.warning(
                "recordatorio_error canal=%s paquetes=%s residente=%s tipo=%s",
                canal,
                len(filas),
                residente.username,
                type(exc).__name__,
            )
        else:
            try:
                _marcar(db, filas, ESTADO_ENVIADO, ahora=momento)
            except Exception:
                db.rollback()
                log.exception(
                    "recordatorio_marca_falló canal=%s residente=%s", canal, residente.username
                )
            enviados += 1
            log.info(
                "recordatorio_enviado canal=%s paquetes=%s total=%s residente=%s",
                canal,
                len(filas),
                len(paquetes),
                residente.username,
            )
    return enviados


async def notificar_paquete_nuevo(
    package_id: int,
    *,
    ahora: datetime | None = None,
    adaptadores: dict[str, Adaptador] | None = None,
) -> None:
    """Disparo inmediato tras registrar un paquete. Best effort: nunca levanta."""
    try:
        with SessionLocal() as db:
            paquete = db.get(Package, package_id)
            if (
                paquete is None
                or paquete.status != "en_porteria"
                or paquete.tercero
                or paquete.importado_contingencia
            ):
                return
            residente = db.get(User, paquete.resident_id)
            if residente is None or not residente.active:
                return
            await enviar_a_residente(db, residente, ahora=ahora, adaptadores=adaptadores)
    except Exception:
        log.exception("recordatorio_inmediato_falló paquete=%s", package_id)


async def notificar_paquete_tercero(
    package_id: int,
    *,
    ahora: datetime | None = None,
    adaptadores: dict[str, Adaptador] | None = None,
) -> None:
    """Aviso de un paquete de tercero al correo y WhatsApp del paquete.

    Destinatarios exclusivamente `tercero_email` y `tercero_celular`: nunca el
    `resident_id` placeholder del guarda. Best effort: cada canal queda aislado
    y ningún fallo sube al llamador.
    """
    try:
        with SessionLocal() as db:
            paquete = db.get(Package, package_id)
            if (
                paquete is None
                or not paquete.tercero
                or paquete.status != "en_porteria"
                or paquete.importado_contingencia
            ):
                return
            conjunto = db.get(Conjunto, paquete.conjunto_id)
            perfil = perfil_seguro(conjunto.pais if conjunto is not None else None)
            canales = adaptadores if adaptadores is not None else adaptadores_actuales(db)
            destinos: dict[str, str] = {}
            if paquete.tercero_email:
                try:
                    correo = normalizar_email(paquete.tercero_email)
                except ContactoInvalido:
                    correo = None
                if correo:
                    destinos[CANAL_EMAIL] = correo
            if paquete.tercero_celular:
                try:
                    movil = celular_para_whatsapp(paquete.tercero_celular, perfil)
                except ContactoInvalido:
                    movil = None
                if movil:
                    destinos[CANAL_WHATSAPP] = "+" + movil
            if not destinos:
                return
            # Un tercero no tiene cuenta: su idioma es el del contexto de quien
            # generó el aviso y, en un barrido sin petición, español.
            idioma = i18n.idioma_de_destinatario(None, i18n.idioma_contexto_bruto())
            momento = ahora or utcnow()
            zona = zona_horaria_efectiva(conjunto) if conjunto is not None else zona_horaria_de(perfil)
            fecha = fecha_en_zona(momento, zona)
            corte = momento - timedelta(days=DIAS_ENTRE_RECORDATORIOS)
            base_publica: str | None = None
            avisos_por_canal: dict[str, dict] = {}
            for canal in CANALES:
                destinatario = destinos.get(canal)
                adaptador = canales.get(canal)
                if not destinatario or adaptador is None:
                    continue
                if not _canal_habilitado(conjunto, canal, adaptador):
                    continue
                if paquete.id in _paquetes_avisados(db, [paquete.id], canal, corte):
                    continue
                try:
                    filas = _reclamar(db, [paquete], canal, destinatario, momento, fecha)
                except Exception:
                    db.rollback()
                    log.exception(
                        "recordatorio_tercero_reclamo_falló canal=%s paquete=%s", canal, package_id
                    )
                    continue
                if not filas:
                    continue
                if not _configurado_canal(adaptador, canal):
                    _marcar(db, filas, ESTADO_SECO)
                    log.info(
                        "recordatorio_seco canal=%s paquetes=1 tercero paquete=%s modo=%s",
                        canal,
                        package_id,
                        getattr(adaptador, "modo", ""),
                    )
                    continue
                try:
                    if base_publica is None:
                        base_publica = _base_publica(db)
                    aviso = avisos_por_canal.get(canal)
                    if aviso is None:
                        aviso = _aviso_para_canal(
                            canal,
                            [paquete],
                            conjunto=conjunto,
                            base_publica=base_publica,
                            para_tercero=True,
                            adaptador=adaptador,
                            idioma=idioma,
                        )
                        avisos_por_canal[canal] = aviso
                    await _enviar_aviso(adaptador, canal, destinatario, aviso, [paquete])
                except asyncio.CancelledError:
                    try:
                        _marcar(db, filas, ESTADO_ERROR, "cancelado al apagar")
                    except Exception:
                        db.rollback()
                    raise
                except Exception as exc:
                    _marcar(db, filas, ESTADO_ERROR, detalle_error(exc))
                    log.warning(
                        "recordatorio_error canal=%s paquetes=1 tercero paquete=%s tipo=%s",
                        canal,
                        package_id,
                        type(exc).__name__,
                    )
                else:
                    try:
                        _marcar(db, filas, ESTADO_ENVIADO, ahora=momento)
                    except Exception:
                        db.rollback()
                        log.exception(
                            "recordatorio_marca_falló canal=%s tercero paquete=%s",
                            canal,
                            package_id,
                        )
                    log.info(
                        "recordatorio_enviado canal=%s paquetes=1 tercero paquete=%s",
                        canal,
                        package_id,
                    )
    except Exception:
        log.exception("recordatorio_tercero_falló paquete=%s", package_id)


async def _enviar_correo_aviso(
    adaptador: Adaptador | None,
    destinatario: str,
    aviso: dict,
    paquetes: list[Package] | None = None,
) -> None:
    """Envía un aviso por correo con `enviar_aviso` o los dobles heredados."""
    if adaptador is None:
        return
    enviar_aviso = getattr(adaptador, "enviar_aviso", None)
    if callable(enviar_aviso):
        await enviar_aviso(
            destinatario,
            aviso["asunto"],
            aviso["texto"],
            html=aviso.get("html"),
            imagenes=aviso.get("imagenes"),
        )
        return
    if paquetes is not None:
        await _enviar_aviso(adaptador, CANAL_EMAIL, destinatario, aviso, paquetes)
        return
    # Fallback para dobles heredados sin `enviar_aviso`: se prefiere
    # `enviar_paquete` cuando acepta HTML/imágenes; si no, `enviar` de texto.
    enviar_paquete = getattr(adaptador, "enviar_paquete", None)
    enviar_simple = getattr(adaptador, "enviar", None)
    if callable(enviar_paquete):
        try:
            parametros = inspect.signature(enviar_paquete).parameters
        except (TypeError, ValueError):
            parametros = {}
        opciones = {}
        if "html" in parametros:
            opciones["html"] = aviso.get("html")
        if "imagenes" in parametros:
            opciones["imagenes"] = aviso.get("imagenes")
        admite_paquetes = "paquetes" in parametros or any(
            p.kind == inspect.Parameter.VAR_POSITIONAL
            for p in parametros.values()
        )
        if opciones or not callable(enviar_simple):
            argumentos = [destinatario, aviso["asunto"], aviso["texto"]]
            if admite_paquetes:
                argumentos.append(list(paquetes or []))
            await enviar_paquete(*argumentos, **opciones)
            return
    if callable(enviar_simple):
        await enviar_simple(destinatario, aviso["asunto"], aviso["texto"])
        return
    await adaptador.enviar(destinatario, aviso["asunto"], aviso["texto"])


async def notificar_pase_visita(
    visit_id: int,
    *,
    idioma: str | None = None,
    adaptadores: dict[str, Adaptador] | None = None,
) -> None:
    """Envía el pase de visita por correo, best effort y sin bloquear nada."""
    visit_uuid = ""
    adaptador_envio: Adaptador | None = None
    correo_envio: str | None = None
    aviso_envio: dict | None = None
    try:
        with SessionLocal() as db:
            visit = db.get(Visit, visit_id)
            if visit is None:
                log.info(
                    "pase_visita_correo_omitido visita_id=%s motivo=no_existe",
                    visit_id,
                )
                return
            visit_uuid = visit.uuid
            if estado_efectivo_visita(visit.status, visit.expires_at) not in ("pendiente", "dentro"):
                log.info(
                    "pase_visita_correo_omitido uuid=%s motivo=inactiva",
                    visit_uuid,
                )
                return
            try:
                correo = normalizar_email(visit.visitor_email)
            except ContactoInvalido:
                correo = None
            if not correo:
                log.info(
                    "pase_visita_correo_omitido uuid=%s motivo=sin_contacto",
                    visit_uuid,
                )
                return
            conjunto = db.get(Conjunto, visit.conjunto_id)
            canales = (
                adaptadores
                if adaptadores is not None
                else adaptadores_actuales(db)
            )
            adaptador = canales.get(CANAL_EMAIL)
            estado = estado_correo(
                conjunto, email=correo, adaptadores=canales
            )
            if estado == AVISO_SIN_CONFIGURAR:
                log.info(
                    "pase_visita_correo_seco uuid=%s modo=%s",
                    visit_uuid,
                    getattr(adaptador, "modo", ""),
                )
                return
            if estado != AVISO_PROGRAMADO:
                log.info(
                    "pase_visita_correo_omitido uuid=%s estado=%s",
                    visit_uuid,
                    estado,
                )
                return
            idioma_efectivo = i18n.idioma_de_destinatario(
                None,
                idioma if idioma is not None else i18n.idioma_contexto_bruto(),
            )
            aviso_envio = construir_aviso_visita(
                visit,
                conjunto,
                incluir_imagenes=True,
                idioma=idioma_efectivo,
            )
            adaptador_envio = adaptador
            correo_envio = correo
        if (
            adaptador_envio is None
            or not correo_envio
            or aviso_envio is None
        ):
            return
        await _enviar_correo_aviso(adaptador_envio, correo_envio, aviso_envio)
        log.info("pase_visita_correo_enviado uuid=%s", visit_uuid)
    except Exception as exc:
        log.warning(
            "pase_visita_correo_error uuid=%s tipo=%s detalle=%s",
            visit_uuid,
            type(exc).__name__,
            detalle_error(exc),
        )


async def notificar_paquete_correo_manual(
    package_id: int,
    *,
    idioma: str | None = None,
    adaptadores: dict[str, Adaptador] | None = None,
) -> None:
    """Reenvío manual del pase de paquete por correo, sin NotificationLog."""
    adaptador_envio: Adaptador | None = None
    correo_envio: str | None = None
    aviso_envio: dict | None = None
    paquete_envio: Package | None = None
    try:
        with SessionLocal() as db:
            paquete = db.get(Package, package_id)
            if paquete is None or paquete.status != "en_porteria":
                log.info(
                    "paquete_correo_manual_omitido paquete=%s motivo=inactivo",
                    package_id,
                )
                return
            conjunto = db.get(Conjunto, paquete.conjunto_id)
            residente = None
            if paquete.tercero:
                email_bruto = paquete.tercero_email
            else:
                residente = db.get(User, paquete.resident_id)
                if residente is None:
                    log.info(
                        "paquete_correo_manual_omitido paquete=%s motivo=sin_residente",
                        package_id,
                    )
                    return
                email_bruto = residente.email
            try:
                correo = normalizar_email(email_bruto)
            except ContactoInvalido:
                correo = None
            if not correo:
                log.info(
                    "paquete_correo_manual_omitido paquete=%s motivo=sin_contacto",
                    package_id,
                )
                return
            canales = (
                adaptadores
                if adaptadores is not None
                else adaptadores_actuales(db)
            )
            adaptador = canales.get(CANAL_EMAIL)
            estado = estado_correo(
                conjunto, email=correo, adaptadores=canales
            )
            if estado == AVISO_SIN_CONFIGURAR:
                log.info(
                    "paquete_correo_manual_seco paquete=%s modo=%s",
                    package_id,
                    getattr(adaptador, "modo", ""),
                )
                return
            if estado != AVISO_PROGRAMADO:
                log.info(
                    "paquete_correo_manual_omitido paquete=%s estado=%s",
                    package_id,
                    estado,
                )
                return
            idioma_efectivo = _idioma_efectivo(idioma)
            aviso_envio = construir_aviso_paquetes(
                [paquete],
                conjunto=conjunto,
                base_publica=_base_publica(db),
                para_tercero=bool(paquete.tercero),
                incluir_imagenes=True,
                idioma=idioma_efectivo,
            )
            adaptador_envio = adaptador
            correo_envio = correo
            paquete_envio = paquete
        if (
            adaptador_envio is None
            or not correo_envio
            or aviso_envio is None
        ):
            return
        await _enviar_correo_aviso(
            adaptador_envio,
            correo_envio,
            aviso_envio,
            [paquete_envio] if paquete_envio is not None else None,
        )
        log.info("paquete_correo_manual_enviado paquete=%s", package_id)
    except Exception as exc:
        log.warning(
            "paquete_correo_manual_error paquete=%s tipo=%s detalle=%s",
            package_id,
            type(exc).__name__,
            detalle_error(exc),
        )


_LOTE_RESIDENTES_BARRIDO = 200
_LOTE_IN_RECORDATORIOS = 500


def _cargar_lote_barrido(
    db: Session,
    *,
    ultimo_residente_id: int,
    corte: datetime,
) -> tuple[list[int], dict[int, User], dict[int, list[Package]], set[tuple[int, str]]]:
    """Carga un lote acotado de residentes con paquetes pendientes y avisos."""
    residente_ids = [
        int(fila[0])
        for fila in (
            db.query(Package.resident_id)
            .join(User, User.id == Package.resident_id)
            .filter(
                Package.resident_id > ultimo_residente_id,
                Package.status == "en_porteria",
                Package.tercero.is_(False),
                Package.importado_contingencia.is_(False),
                User.active.is_(True),
            )
            .distinct()
            .order_by(Package.resident_id)
            .limit(_LOTE_RESIDENTES_BARRIDO)
            .all()
        )
    ]
    if not residente_ids:
        return [], {}, {}, set()
    residentes = {
        usuario.id: usuario
        for usuario in db.query(User)
        .options(joinedload(User.conjunto))
        .filter(User.id.in_(residente_ids))
        .all()
    }
    pendientes = (
        db.query(Package)
        .filter(
            Package.resident_id.in_(residente_ids),
            Package.status == "en_porteria",
            Package.tercero.is_(False),
            Package.importado_contingencia.is_(False),
        )
        .order_by(Package.id)
        .all()
    )
    ids_paquetes = [p.id for p in pendientes]
    avisados: set[tuple[int, str]] = set()
    for inicio in range(0, len(ids_paquetes), _LOTE_IN_RECORDATORIOS):
        lote_pkg = ids_paquetes[inicio : inicio + _LOTE_IN_RECORDATORIOS]
        avisados.update(
            (paquete_id, canal)
            for paquete_id, canal in db.query(
                NotificationLog.package_id, NotificationLog.canal
            )
            .filter(
                NotificationLog.package_id.in_(lote_pkg),
                NotificationLog.estado == ESTADO_ENVIADO,
                NotificationLog.enviado_at > corte,
            )
            .all()
        )
    por_residente: dict[int, list[Package]] = {}
    for paquete in pendientes:
        por_residente.setdefault(paquete.resident_id, []).append(paquete)
    return residente_ids, residentes, por_residente, avisados


async def enviar_recordatorios(
    *,
    ahora: datetime | None = None,
    adaptadores: dict[str, Adaptador] | None = None,
    db: Session | None = None,
) -> int:
    """Barrido paginado por cursor de residentes (`LOTE_RESIDENTES_BARRIDO`).

    Evita cargar todos los paquetes de la plataforma en RAM y trocea las
    cláusulas `IN` (<=500) para SQLite y PostgreSQL. Cuando el barrido abre su
    propia sesión (`db is None`), renueva la sesión entre lotes y libera el
    event loop entre residentes.
    """
    propia = db is None
    momento = ahora or utcnow()
    corte = momento - timedelta(days=DIAS_ENTRE_RECORDATORIOS)
    enviados = 0
    ultimo_residente_id = 0

    if propia:
        with SessionLocal() as db_canales:
            canales = (
                adaptadores
                if adaptadores is not None
                else adaptadores_actuales(db_canales)
            )
    else:
        canales = adaptadores if adaptadores is not None else adaptadores_actuales(db)

    while True:
        sesion = SessionLocal() if propia else db
        if propia:
            # Evita que los commits de _reclamar/_marcar expiren las instancias
            # precargadas (User/Conjunto/Package) del lote en curso (N+1).
            sesion.expire_on_commit = False
        try:
            residente_ids, residentes, por_residente, avisados = (
                await asyncio.to_thread(
                    _cargar_lote_barrido,
                    sesion,
                    ultimo_residente_id=ultimo_residente_id,
                    corte=corte,
                )
                if propia
                else _cargar_lote_barrido(
                    sesion,
                    ultimo_residente_id=ultimo_residente_id,
                    corte=corte,
                )
            )
            if not residente_ids:
                break
            ultimo_residente_id = residente_ids[-1]
            for residente_id in residente_ids:
                residente = residentes.get(residente_id)
                paquetes = por_residente.get(residente_id)
                if residente is None or not paquetes:
                    continue
                try:
                    enviados += await enviar_a_residente(
                        sesion,
                        residente,
                        ahora=momento,
                        adaptadores=canales,
                        paquetes=paquetes,
                        avisados=avisados,
                    )
                except Exception:
                    sesion.rollback()
                    log.exception(
                        "recordatorio_barrido_falló residente_id=%s", residente_id
                    )
                if propia:
                    await asyncio.sleep(0)
        finally:
            if propia:
                sesion.close()
    return enviados


async def bucle_recordatorios(
    arranque_terminado: asyncio.Event | None = None,
) -> None:
    """Barrido periódico del lifespan; espera el arranque y coordina lock PG."""
    from app.database import LOCK_RECORDATORIOS, advisory_lock_pg

    if arranque_terminado is not None:
        await arranque_terminado.wait()
    while True:
        try:
            with advisory_lock_pg(LOCK_RECORDATORIOS) as obtenido:
                if obtenido:
                    await enviar_recordatorios()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("barrido_recordatorios_falló")
        await asyncio.sleep(INTERVALO_BARRIDO_SEGUNDOS)
