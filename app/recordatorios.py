"""Recordatorios de paquetes por email y WhatsApp.

Los dos canales son opcionales y se configuran por entorno. Sin configuración
el canal queda en modo seco: el intento se registra en `NotificationLog` y en
el log estructurado, pero no se abre ninguna conexión.

El mensaje agrupa los paquetes `en_porteria` de un residente y dice el total.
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
import os
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.contactos import ContactoInvalido, celular_para_whatsapp, normalizar_email
from app.database import SessionLocal
from app.models import NotificationLog, Package, User
from app.utils import BOGOTA, utcnow

log = logging.getLogger("vie")

CANAL_EMAIL = "email"
CANAL_WHATSAPP = "whatsapp"
CANALES = (CANAL_EMAIL, CANAL_WHATSAPP)
DIAS_ENTRE_RECORDATORIOS = 3
INTERVALO_BARRIDO_SEGUNDOS = 60 * 60
TIEMPO_ESPERA_SEGUNDOS = 15

ESTADO_ENVIADO = "enviado"
ESTADO_ERROR = "error"
ESTADO_SECO = "seco"


class Adaptador(Protocol):
    """Contrato mínimo de un canal: disponible o no, y envío asíncrono."""

    configurado: bool

    async def enviar(self, destinatario: str, asunto: str, texto: str) -> None: ...


def _entero_entorno(nombre: str, defecto: int) -> int:
    try:
        return int(os.environ.get(nombre, str(defecto)))
    except (TypeError, ValueError):
        return defecto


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
    ):
        self.host = host
        self.puerto = puerto
        self.usuario = usuario
        self.password = password
        self.remitente = remitente
        self.tls = tls

    @classmethod
    def desde_entorno(cls) -> "AdaptadorEmail":
        usuario = os.environ.get("VIE_SMTP_USER", "").strip()
        return cls(
            host=os.environ.get("VIE_SMTP_HOST", "").strip(),
            puerto=_entero_entorno("VIE_SMTP_PORT", 587),
            usuario=usuario,
            password=os.environ.get("VIE_SMTP_PASSWORD", ""),
            remitente=os.environ.get("VIE_SMTP_FROM", "").strip() or usuario,
            tls=os.environ.get("VIE_SMTP_TLS", "1").strip().lower() not in ("0", "false", ""),
        )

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
        with smtplib.SMTP(self.host, self.puerto, timeout=TIEMPO_ESPERA_SEGUNDOS) as smtp:
            smtp.ehlo()
            if self.tls:
                # Contexto por defecto: verifica certificado y nombre del servidor.
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
            if self.usuario and self.password:
                smtp.login(self.usuario, self.password)
            smtp.send_message(mensaje)


class AdaptadorWhatsApp:
    """API de Twilio para WhatsApp. Requiere Account SID, token y remitente.

    `modo` solo etiqueta el intento en modo seco; no cambia la URL ni el
    comportamiento del envío.
    """

    def __init__(self, *, sid: str = "", token: str = "", remitente: str = "", modo: str = "sandbox"):
        self.sid = sid
        self.token = token
        self.remitente = self._normalizar_remitente(remitente)
        self.modo = modo

    @classmethod
    def desde_entorno(cls) -> "AdaptadorWhatsApp":
        modo = os.environ.get("VIE_WHATSAPP_MODO", "sandbox").strip().lower() or "sandbox"
        if modo not in ("sandbox", "produccion"):
            modo = "sandbox"
        return cls(
            sid=os.environ.get("VIE_WHATSAPP_SID", "").strip(),
            token=os.environ.get("VIE_WHATSAPP_TOKEN", "").strip(),
            remitente=os.environ.get("VIE_WHATSAPP_FROM", "").strip(),
            modo=modo,
        )

    @staticmethod
    def _normalizar_remitente(valor: str) -> str:
        crudo = (valor or "").strip()
        if crudo.lower().startswith("whatsapp:"):
            crudo = crudo[len("whatsapp:") :].strip()
        # El remitente es un número de Twilio con indicativo; no se aplica la
        # regla colombiana de `normalizar_celular` (un 10 dígitos de EE. UU.
        # no debe convertirse en +57...).
        digitos = "".join(ch for ch in crudo if ch.isdigit())
        if not 11 <= len(digitos) <= 15:
            return ""
        return f"whatsapp:+{digitos}"

    @property
    def configurado(self) -> bool:
        return bool(self.sid and self.token and self.remitente)

    async def enviar(self, destinatario: str, asunto: str, texto: str) -> None:
        await asyncio.to_thread(self._enviar_sync, destinatario, texto)

    def _enviar_sync(self, destinatario: str, texto: str) -> None:
        destino = destinatario if destinatario.startswith("whatsapp:") else "whatsapp:" + _con_prefijo_mas(destinatario)
        datos = urlencode({"From": self.remitente, "To": destino, "Body": texto}).encode("utf-8")
        url = f"https://api.twilio.com/2010-04-01/Accounts/{quote(self.sid, safe='')}/Messages.json"
        peticion = Request(url, data=datos, method="POST")
        credenciales = base64.b64encode(f"{self.sid}:{self.token}".encode("utf-8")).decode("ascii")
        peticion.add_header("Authorization", f"Basic {credenciales}")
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
            # Sin URL ni destinatario: `_detalle_error` lo reduce a red.
            raise RuntimeError(f"Twilio no respondió: {type(exc).__name__}") from exc


def adaptadores_actuales() -> dict[str, Adaptador]:
    """Construye los canales desde el entorno en cada barrido o disparo."""
    return {
        CANAL_EMAIL: AdaptadorEmail.desde_entorno(),
        CANAL_WHATSAPP: AdaptadorWhatsApp.desde_entorno(),
    }


def fecha_bogota(ahora: datetime) -> str:
    """Fecha local del edificio a partir de una hora UTC naive."""
    momento = ahora if ahora.tzinfo else ahora.replace(tzinfo=timezone.utc)
    return momento.astimezone(BOGOTA).date().isoformat()


def clave_unica(package_id: int, canal: str, fecha: str) -> str:
    """Llave diaria que hace única la combinación paquete + canal + fecha."""
    return f"{package_id}:{canal}:{fecha}"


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
        partes = []
        if paquete.short_code:
            partes.append(f"Código {paquete.short_code}")
        if paquete.numero_guia:
            partes.append(f"guía {paquete.numero_guia}")
        if paquete.description:
            partes.append(" ".join(paquete.description.split()))
        lineas.append("· " + (" — ".join(partes) or "Paquete en portería"))
    lineas += [
        "",
        "Reclámalo con tu QR o tu código en portería."
        if total == 1
        else "Reclámalos con tu QR o tu código en portería.",
        "Aviso automático de VIE; no respondas a este mensaje.",
    ]
    return asunto, "\n".join(lineas)


def _destinatarios(residente: User) -> dict[str, str]:
    """Contactos listos para cada canal.

    Un valor histórico inválido apaga ese canal y se registra; el barrido
    sigue con el resto. `ContactoInvalido` se captura aquí a propósito: el
    envío es best effort y no debe detener a los demás residentes.
    """
    destinos = {}
    for canal, valor, normalizar in (
        (CANAL_EMAIL, residente.email, normalizar_email),
        (CANAL_WHATSAPP, residente.celular, celular_para_whatsapp),
    ):
        if not valor:
            continue
        try:
            normalizado = normalizar(valor)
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


def _detalle_error(exc: Exception) -> str:
    """Detalle sin duplicar el destinatario que ya guarda `destinatario`."""
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "SMTPRecipientsRefused: destinatario rechazado"
    if isinstance(exc, smtplib.SMTPException):
        return f"SMTPException: {type(exc).__name__}"
    if isinstance(exc, OSError):
        return f"{type(exc).__name__}: error de red"
    if isinstance(exc, RuntimeError) and str(exc).startswith(
        ("Twilio respondió ", "Twilio no respondió: ")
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


def _canal_habilitado(residente: User, canal: str) -> bool:
    """El WhatsApp exige el interruptor del conjunto; el correo no cambia.

    Se consulta antes de reclamar: apagado no crea filas de WhatsApp ni toca
    la red. Un conjunto ausente (dato corrupto) se trata como apagado."""
    if canal != CANAL_WHATSAPP:
        return True
    conjunto = residente.conjunto
    return bool(conjunto and conjunto.whatsapp_habilitado)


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
    destinos = _destinatarios(residente)
    fecha = fecha_bogota(momento)
    corte = momento - timedelta(days=DIAS_ENTRE_RECORDATORIOS)
    enviados = 0
    for canal in CANALES:
        if not _canal_habilitado(residente, canal):
            continue
        destinatario = destinos.get(canal)
        adaptador = canales.get(canal)
        if not destinatario or adaptador is None:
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
        if not getattr(adaptador, "configurado", False):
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
            _marcar(db, filas, ESTADO_ERROR, _detalle_error(exc))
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
            if paquete is None or paquete.status != "en_porteria" or paquete.tercero:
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
