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
import json
import logging
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.orm.exc import DetachedInstanceError

from app import integraciones
from app.contactos import ContactoInvalido, celular_para_whatsapp, normalizar_email
from app.database import SessionLocal
from app.models import Conjunto, NotificationLog, Package, User
from app.paises import PerfilPais, perfil_seguro, zona_horaria_efectiva
from app.utils import BOGOTA, utcnow

log = logging.getLogger("vie")

CANAL_EMAIL = "email"
CANAL_WHATSAPP = "whatsapp"
CANALES = (CANAL_EMAIL, CANAL_WHATSAPP)
DIAS_ENTRE_RECORDATORIOS = 3
INTERVALO_BARRIDO_SEGUNDOS = 60 * 60
TIEMPO_ESPERA_SEGUNDOS = 15
MAX_RESUMEN_PAQUETES = 512

ESTADO_ENVIADO = "enviado"
ESTADO_ERROR = "error"
ESTADO_SECO = "seco"


class PlantillaNoConfigurada(RuntimeError):
    """Producción exige plantilla aprobada; no se abre red sin ella."""


class Adaptador(Protocol):
    """Contrato mínimo de un canal: disponible o no, y envío asíncrono."""

    configurado: bool
    habilitado_global: bool

    async def enviar(self, destinatario: str, asunto: str, texto: str) -> None: ...


def _con_prefijo_mas(valor: str) -> str:
    valor = (valor or "").strip()
    if not valor:
        return ""
    return valor if valor.startswith("+") else "+" + valor


class AdaptadorEmail:
    """SMTP con STARTTLS opcional, en un hilo para no bloquear el event loop."""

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
            smtp.send_message(mensaje)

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
        self, destinatario: str, asunto: str, texto: str, paquetes: list[Package]
    ) -> None:
        if not paquetes:
            return
        if self.modo == "produccion":
            if not self.plantilla_paquete_sid:
                raise PlantillaNoConfigurada("Plantilla de aviso de paquete no configurada")
            variables = {"1": str(len(paquetes)), "2": resumen_paquetes(paquetes)}
            await asyncio.to_thread(
                self._enviar_plantilla_sync, destinatario, self.plantilla_paquete_sid, variables
            )
            return
        await self.enviar(destinatario, asunto, texto)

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

    def _enviar_texto_sync(self, destinatario: str, texto: str) -> None:
        datos = urlencode(
            {"From": self.remitente, "To": self._destino(destinatario), "Body": texto}
        ).encode("utf-8")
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


def adaptadores_actuales() -> dict[str, Adaptador]:
    """Construye los canales desde la configuración global guardada."""
    with SessionLocal() as db:
        reg = integraciones.obtener(db, crear=True)
        smtp = integraciones.smtp_guardado(reg) or {}
        twilio = integraciones.twilio_guardado(reg) or {}
        return {
            CANAL_EMAIL: AdaptadorEmail(
                **smtp,
                habilitado_global=bool(reg.email_maestro_habilitado),
            ),
            CANAL_WHATSAPP: AdaptadorWhatsApp(
                **twilio,
                habilitado_global=bool(reg.whatsapp_maestro_habilitado),
                plantilla_invitacion_sid=reg.plantilla_invitacion_sid or "",
                plantilla_paquete_sid=reg.plantilla_paquete_sid or "",
            ),
        }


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


def _partes_paquete(paquete: Package) -> list[str]:
    partes = []
    if paquete.short_code:
        partes.append(f"Código {paquete.short_code}")
    if paquete.numero_guia:
        partes.append(f"guía {paquete.numero_guia}")
    if paquete.description:
        partes.append(" ".join(paquete.description.split()))
    return partes


def resumen_paquetes(paquetes: list[Package]) -> str:
    """Una línea con códigos, guías y descripciones para la variable {{2}}."""
    if not paquetes:
        return ""
    texto = " | ".join(
        " — ".join(_partes_paquete(paquete)) or "Paquete en portería"
        for paquete in paquetes
    )
    if len(texto) <= MAX_RESUMEN_PAQUETES:
        return texto
    return texto[: MAX_RESUMEN_PAQUETES - 1] + "…"


def texto_paquetes(paquetes: list[Package]) -> tuple[str, str]:
    """Asunto y cuerpo de un residente con N paquetes sin reclamar.

    Incluye código corto y guía cuando existen; nunca la foto ni datos de
    contacto. El asunto es para email y lo ignora WhatsApp.
    """
    if not paquetes:
        return "", ""
    total = len(paquetes)
    plural = "" if total == 1 else "s"
    asunto = f"Tienes {total} paquete{plural} sin reclamar — VIE"
    lineas = [f"Tienes {total} paquete{plural} sin reclamar en portería.", ""]
    for paquete in paquetes:
        lineas.append("· " + (" — ".join(_partes_paquete(paquete)) or "Paquete en portería"))
    lineas += [
        "",
        "Reclámalo con tu QR o tu código en portería."
        if total == 1
        else "Reclámalos con tu QR o tu código en portería.",
        "Aviso automático de VIE; no respondas a este mensaje.",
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
    canales = adaptadores if adaptadores is not None else adaptadores_actuales()
    if paquetes is None:
        paquetes = _paquetes_pendientes(db, residente.id)
    if not paquetes:
        return 0
    # El mensaje lleva el total y todos los pendientes: el residente ve el
    # acumulado. El reclamo y la marca de aviso son por paquete elegible.
    asunto, texto = texto_paquetes(paquetes)
    conjunto = _conjunto_de_residente(residente, db)
    perfil = perfil_seguro(conjunto.pais if conjunto is not None else None)
    destinos = _destinatarios(residente, perfil)
    try:
        zona = zona_horaria_efectiva(conjunto)
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        zona = BOGOTA
    fecha = fecha_en_zona(momento, zona)
    corte = momento - timedelta(days=DIAS_ENTRE_RECORDATORIOS)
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
        configurado = getattr(adaptador, "configurado", False)
        if canal == CANAL_WHATSAPP:
            configurado = getattr(adaptador, "configurado_paquete", configurado)
        if not configurado:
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
            if hasattr(adaptador, "enviar_paquete"):
                await adaptador.enviar_paquete(destinatario, asunto, texto, paquetes)
            else:
                await adaptador.enviar(destinatario, asunto, texto)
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


async def enviar_recordatorios(
    *,
    ahora: datetime | None = None,
    adaptadores: dict[str, Adaptador] | None = None,
    db: Session | None = None,
) -> int:
    """Un barrido completo: agrupa por residente y envía un mensaje por canal.

    Precarga paquetes, residentes y avisos recientes en tres consultas; los
    commits de reclamo por residente quedan acotados y el event loop no paga
    una consulta por cada paquete en portería. Cada residente se confirma
    antes de pasar al siguiente: el rollback de uno no descarta el trabajo ya
    confirmado de los anteriores.
    """
    propia = db is None
    if propia:
        db = SessionLocal()
    try:
        momento = ahora or utcnow()
        canales = adaptadores if adaptadores is not None else adaptadores_actuales()
        pendientes = (
            db.query(Package)
            .join(User, User.id == Package.resident_id)
            .filter(
                Package.status == "en_porteria",
                Package.tercero.is_(False),
                Package.importado_contingencia.is_(False),
                User.active.is_(True),
            )
            .order_by(Package.id)
            .all()
        )
        if not pendientes:
            return 0
        ids = [p.id for p in pendientes]
        ids_residentes = sorted({p.resident_id for p in pendientes})
        residentes = {
            usuario.id: usuario
            for usuario in db.query(User)
            .options(joinedload(User.conjunto))
            .filter(User.id.in_(ids_residentes))
            .all()
        }
        corte = momento - timedelta(days=DIAS_ENTRE_RECORDATORIOS)
        avisados = {
            (paquete_id, canal)
            for paquete_id, canal in db.query(NotificationLog.package_id, NotificationLog.canal)
            .filter(
                NotificationLog.package_id.in_(ids),
                NotificationLog.estado == ESTADO_ENVIADO,
                NotificationLog.enviado_at > corte,
            )
            .all()
        }
        # Cada residente se procesa una sola vez en este barrido: el snapshot
        # de `avisados` no puede quedar viejo dentro del bucle.
        por_residente: dict[int, list[Package]] = {}
        for paquete in pendientes:
            por_residente.setdefault(paquete.resident_id, []).append(paquete)
        enviados = 0
        for residente_id, paquetes in por_residente.items():
            residente = residentes.get(residente_id)
            if residente is None:
                continue
            try:
                enviados += await enviar_a_residente(
                    db,
                    residente,
                    ahora=momento,
                    adaptadores=canales,
                    paquetes=paquetes,
                    avisados=avisados,
                )
            except Exception:
                db.rollback()
                log.exception("recordatorio_barrido_falló residente_id=%s", residente_id)
        return enviados
    finally:
        if propia:
            db.close()


async def bucle_recordatorios() -> None:
    """Barrido periódico del lifespan; cancelar la tarea detiene el bucle."""
    while True:
        try:
            await enviar_recordatorios()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("barrido_recordatorios_falló")
        await asyncio.sleep(INTERVALO_BARRIDO_SEGUNDOS)
