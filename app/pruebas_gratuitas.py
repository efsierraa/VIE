"""Prueba gratuita de 30 días: elegibilidad canónica y baja de pruebas vencidas (#308).

La prueba se representa con una fila en ``suscripciones_prueba`` ligada a una
``Suscripcion`` que conserva ``estado='pendiente'`` y ``periodo_fin=NULL``. El
barrido diario ``purgar_pruebas_vencidas`` elimina los datos operativos, PII,
cuentas, Conjuntos y Organización del alta que no convirtió a pago; conserva
solo ``prueba_elegibilidad`` con hashes HMAC y ``purgada_en``.

Elegibilidad
------------
``reservar_elegibilidad`` guarda únicamente hashes HMAC-SHA-256. Si existe
``VIE_PRUEBA_HMAC_KEY``, la clave se deriva de ella con separación de dominio;
si no, se usa ``pii.hmac_campo`` (clave de ``VIE_PII_KEY`` o derivada de
``VIE_SECRET``). Rotar la clave invalida la detección de elegibilidad de
pruebas ya usadas: los hashes guardados dejan de coincidir con el correo
nuevo y no se re-hashean automáticamente porque el correo original no se
conserva en esta tabla.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app import almacenamiento, mercadopago, pii
from app.contactos import ContactoInvalido, normalizar_email
from app.github_issues import directorio_adjuntos
from app.models import (
    ROLE_ORG_ADMIN,
    AsistenteAuditoria,
    AsistenteConfigConjunto,
    AsistentePrecioConjunto,
    AsistenteUsoEvento,
    AsistenteUsuarioPolitica,
    AuditoriaMarcaOrganizacion,
    Conjunto,
    DeveloperAccessAudit,
    DeveloperCapture,
    DocumentEvidencePhoto,
    EditLog,
    Feedback,
    FeedbackAttachment,
    Invitation,
    MarcaLogo,
    NotificationLog,
    Organization,
    Package,
    PackageDocumentCheck,
    PagoSuscripcion,
    PoolAccess,
    PruebaConjuntoExtra,
    PruebaElegibilidad,
    PruebaSuscripcion,
    SolicitudPagoManual,
    SolicitudPrueba,
    Suscripcion,
    User,
    Visit,
)
from app.utils import utcnow

log = logging.getLogger("vie")

_LOTE_IDS = 500
MARCA_PREAPPROVAL_ANTERIOR = "preapproval_anterior_activo:"
CLAVE_PRUEBA_YA_USADA = "suscripcion.error.prueba_ya_usada"

_CLAVES_RESUMEN = (
    "pruebas",
    "conjuntos",
    "organizaciones",
    "suscripciones",
    "usuarios",
    "visitas",
    "paquetes",
    "fotos_documento",
    "cotejos_paquete",
    "notificaciones",
    "piscina",
    "ediciones",
    "marca_logos",
    "config_asistente_conjunto",
    "precios_asistente_conjunto",
    "politicas_asistente",
    "eventos_asistente",
    "auditoria_asistente",
    "invitaciones",
    "solicitudes_pago_manual",
    "feedback",
    "adjuntos_feedback",
    "capturas_developer",
    "auditoria_developer",
    "archivos_adjuntos_eliminados",
    "archivos_adjuntos_error",
    "elegibilidades_actualizadas",
    "pruebas_pospuestas",
    "errores",
)


def _resumen_vacio() -> dict[str, int]:
    return {clave: 0 for clave in _CLAVES_RESUMEN}


def _sumar(destino: dict[str, int], origen: dict[str, int]) -> None:
    for clave, valor in origen.items():
        destino[clave] += int(valor)


def _lotes(valores: list[int], tamano: int = _LOTE_IDS):
    for inicio in range(0, len(valores), tamano):
        yield valores[inicio : inicio + tamano]


def canonicalizar_email_elegibilidad(email: str | None) -> str:
    """Correo canónico para detectar reuso de la prueba gratuita.

    Parte de ``normalizar_email`` (minúsculas y validación), corta la etiqueta
    ``+alias`` de la parte local y, en Gmail/Googlemail, quita los puntos y
    unifica ``googlemail.com`` con ``gmail.com``. Si la parte local queda vacía
    se rechaza como correo inválido.
    """
    correo = normalizar_email(email)
    if not correo:
        raise ContactoInvalido("error.email_invalido")
    local, _separador, dominio = correo.rpartition("@")
    local = local.split("+", 1)[0]
    if dominio in ("gmail.com", "googlemail.com"):
        local = local.replace(".", "")
        dominio = "gmail.com"
    if not local:
        raise ContactoInvalido("error.email_invalido")
    return f"{local}@{dominio}"


def _hmac_elegibilidad(campo: str, valor: str | None) -> str | None:
    """HMAC-SHA-256 con la clave dedicada ``VIE_PRUEBA_HMAC_KEY`` si existe.

    Si no existe la variable dedicada se deriva una clave con separación de
    dominio desde la base HMAC de PII (``VIE_PII_KEY`` o ``VIE_SECRET``). Cambiar
    la clave cambia todos los hashes: la detección de reuso no puede
    re-hashear los correos viejos porque no se guardan en claro.
    """
    if valor is None:
        return None
    normalizado = pii.normalizar_para_hmac(campo, valor)
    if normalizado is None:
        return None
    dedicada = (os.environ.get("VIE_PRUEBA_HMAC_KEY") or "").strip()
    clave = (
        hashlib.sha256(f"vie-prueba-hmac-v1:{dedicada}".encode("utf-8")).digest()
        if dedicada
        else pii.clave_hmac_con_contexto("vie-prueba-hmac-v1")
    )
    mensaje = f"{campo}\x00{normalizado}".encode("utf-8")
    return hmac.new(clave, mensaje, hashlib.sha256).hexdigest()


def hash_email_elegibilidad(correo_canonico: str) -> str:
    """HMAC del correo canónico con el campo dedicado de elegibilidad."""
    digest = _hmac_elegibilidad("prueba_elegibilidad_email", correo_canonico)
    if not digest:
        raise ValueError("No se pudo calcular el hash del correo de elegibilidad")
    return digest


def hash_senal_elegibilidad(campo: str, valor: str | None) -> str | None:
    """HMAC de una señal (usuario u organización), sin unicidad global."""
    if not valor:
        return None
    return _hmac_elegibilidad(f"prueba_elegibilidad_{campo}", valor)


def reservar_elegibilidad(
    db: Session,
    *,
    email: str,
    username: str,
    organizacion: str,
    pais: str,
    ahora: datetime | None = None,
) -> PruebaElegibilidad:
    """Inserta la elegibilidad de una prueba antes de crear cualquier tenant.

    El índice único de ``email_hash`` es la garantía atómica: un alta
    concurrente o un correo canónico ya usado levanta ``IntegrityError`` en
    el savepoint de la inserción, que se revierte sin descartar el trabajo
    previo de la transacción, y se traduce a
    ``SuscripcionInvalida('suscripcion.error.prueba_ya_usada')``.
    """
    from app.suscripciones import SuscripcionInvalida

    try:
        canonico = canonicalizar_email_elegibilidad(email)
    except ContactoInvalido as exc:
        raise SuscripcionInvalida("error.email_invalido") from exc
    fila = PruebaElegibilidad(
        email_hash=hash_email_elegibilidad(canonico),
        username_hash=hash_senal_elegibilidad("username", username),
        organizacion_hash=hash_senal_elegibilidad("organizacion", organizacion),
        pais=pais,
        creada_en=ahora or utcnow(),
    )
    try:
        with db.begin_nested():
            db.add(fila)
            db.flush()
    except IntegrityError as exc:
        raise SuscripcionInvalida(CLAVE_PRUEBA_YA_USADA) from exc
    return fila


def horas_verificacion_prueba() -> int:
    """Horas de vigencia del enlace de verificación (1..168, 24 por defecto)."""
    try:
        valor = int((os.environ.get("VIE_PRUEBA_VERIFICACION_HORAS") or "24").strip())
    except (TypeError, ValueError):
        return 24
    return valor if 1 <= valor <= 168 else 24


def hash_token_solicitud(token: str) -> str:
    digest = pii.hmac_campo("token", f"prueba_verificacion:{token}")
    if not digest:
        raise ValueError("No se pudo calcular el hash del token de verificación")
    return digest


def _token_de_solicitud(
    solicitud: SolicitudPrueba, ahora: datetime | None = None
) -> str:
    try:
        token = solicitud.token_cifrado or ""
    except (pii.PiiDescifradoError, SQLAlchemyError, ValueError, TypeError):
        token = ""
    if isinstance(token, str) and len(token) >= 20:
        return token
    token = secrets.token_urlsafe(32)
    solicitud.token_hash = hash_token_solicitud(token)
    solicitud.token_cifrado = token
    if ahora is not None:
        solicitud.expira_en = ahora + timedelta(hours=horas_verificacion_prueba())
    return token


def preparar_solicitud_prueba(
    db: Session,
    *,
    validado: dict,
    idioma: str = "es",
    ahora: datetime | None = None,
) -> tuple[SolicitudPrueba, str]:
    """Crea o reutiliza el alta pendiente de verificar sin crear el tenant."""
    from app.suscripciones import SuscripcionInvalida

    momento = ahora or utcnow()
    cfg = validado["cfg"]
    try:
        canonico = canonicalizar_email_elegibilidad(validado["email"])
    except ContactoInvalido as exc:
        raise SuscripcionInvalida("error.email_invalido") from exc
    email_hash = hash_email_elegibilidad(canonico)
    db.query(SolicitudPrueba).filter(
        SolicitudPrueba.email_hash == email_hash,
        SolicitudPrueba.expira_en <= momento,
    ).delete(synchronize_session=False)
    if (
        db.query(PruebaElegibilidad.id)
        .filter(PruebaElegibilidad.email_hash == email_hash)
        .first()
        is not None
    ):
        raise SuscripcionInvalida(CLAVE_PRUEBA_YA_USADA)
    existente = (
        db.query(SolicitudPrueba)
        .filter(SolicitudPrueba.email_hash == email_hash)
        .first()
    )
    codigo = validado["conjuntos"][0][1]
    extras_json = json.dumps(
        [
            {"conjunto": nombre, "codigo": codigo_extra}
            for nombre, codigo_extra in validado["conjuntos"][1:]
        ],
        ensure_ascii=False,
    )
    if existente is not None:
        nuevos = {
            "email": validado["email"],
            "organizacion": validado["organizacion"],
            "conjunto": validado["conjuntos"][0][0],
            "codigo": codigo,
            "pais": validado["pais"],
            "extras": extras_json,
            "nombres": validado["nombres"],
            "apellidos": validado["apellidos"],
            "username": validado["username"],
            "idioma": validado.get("idioma") or idioma or "es",
        }
        try:
            cambio = any(getattr(existente, campo) != valor for campo, valor in nuevos.items())
        except (pii.PiiDescifradoError, SQLAlchemyError, ValueError, TypeError):
            cambio = True
        if cambio:
            if codigo != existente.codigo and (
                db.query(SolicitudPrueba.id)
                .filter(
                    SolicitudPrueba.codigo == codigo,
                    SolicitudPrueba.id != existente.id,
                )
                .first()
                is not None
            ):
                raise SuscripcionInvalida("suscripcion.error.codigo_duplicado")
            for campo, valor in nuevos.items():
                setattr(existente, campo, valor)
            existente.password_hash = validado["password_hash"]
            token = secrets.token_urlsafe(32)
            existente.token_hash = hash_token_solicitud(token)
            existente.token_cifrado = token
        else:
            existente.password_hash = validado["password_hash"]
            token = _token_de_solicitud(existente, momento)
        existente.expira_en = momento + timedelta(hours=horas_verificacion_prueba())
        return existente, token
    if (
        db.query(SolicitudPrueba.id)
        .filter(SolicitudPrueba.codigo == codigo)
        .first()
        is not None
    ):
        raise SuscripcionInvalida("suscripcion.error.codigo_duplicado")
    token = secrets.token_urlsafe(32)
    solicitud = SolicitudPrueba(
        token_hash=hash_token_solicitud(token),
        token_cifrado=token,
        email_hash=email_hash,
        email=validado["email"],
        organizacion=validado["organizacion"],
        conjunto=validado["conjuntos"][0][0],
        codigo=codigo,
        pais=validado["pais"],
        extras=extras_json,
        nombres=validado["nombres"],
        apellidos=validado["apellidos"],
        username=validado["username"],
        password_hash=validado["password_hash"],
        idioma=validado.get("idioma") or idioma or "es",
        creada_en=momento,
        expira_en=momento + timedelta(hours=horas_verificacion_prueba()),
    )
    try:
        with db.begin_nested():
            db.add(solicitud)
            db.flush()
    except IntegrityError as exc:
        raise SuscripcionInvalida("suscripcion.error.prueba_pendiente") from exc
    return solicitud, token


def limpiar_solicitudes_prueba_vencidas(
    db: Session, ahora: datetime | None = None
) -> int:
    """Borra altas no verificadas vencidas; no consumen elegibilidad."""
    momento = ahora or utcnow()
    total = (
        db.query(SolicitudPrueba)
        .filter(SolicitudPrueba.expira_en <= momento)
        .delete(synchronize_session=False)
    )
    db.commit()
    return int(total or 0)


def enviar_recordatorios_prueba(
    db: Session,
    ahora: datetime | None = None,
    adaptadores=None,
) -> dict[str, int]:
    """Envía avisos por correo a pruebas activas por vencer (una vez por hito)."""
    from app import prueba_correo, suscripciones

    momento = ahora or utcnow()
    resumen = {"recordatorio_aviso": 0, "recordatorio_final": 0, "errores": 0}
    cfg = suscripciones.config_lectura(db)
    aviso_dias = max(1, int(cfg.prueba_dias_aviso))
    ultimo_id = 0
    lote_pruebas = 200
    while True:
        pruebas = (
            db.query(PruebaSuscripcion)
            .options(
                joinedload(PruebaSuscripcion.suscripcion).joinedload(
                    Suscripcion.conjunto
                ),
                joinedload(PruebaSuscripcion.suscripcion).joinedload(
                    Suscripcion.admin
                ),
            )
            .join(Suscripcion, Suscripcion.id == PruebaSuscripcion.suscripcion_id)
            .filter(
                PruebaSuscripcion.id > ultimo_id,
                PruebaSuscripcion.inicio_en <= momento,
                PruebaSuscripcion.fin_en > momento,
                PruebaSuscripcion.convertida_en.is_(None),
                PruebaSuscripcion.purgada_en.is_(None),
                Suscripcion.estado == "pendiente",
            )
            .order_by(PruebaSuscripcion.id)
            .limit(lote_pruebas)
            .all()
        )
        if not pruebas:
            break
        ultimo_id = pruebas[-1].id
        for prueba in pruebas:
            prueba_id = prueba.id
            suscripcion = prueba.suscripcion
            if suscripcion is None:
                continue
            admin = suscripcion.admin
            correo = suscripcion.payer_email or (
                admin.email if admin is not None else None
            )
            if not correo:
                continue
            restante = prueba.fin_en - momento
            dias = max(
                0,
                restante.days
                + (1 if restante.seconds or restante.microseconds else 0),
            )
            final = dias <= 1 and prueba.recordatorio_final_enviado_en is None
            aviso = (
                not final
                and dias <= aviso_dias
                and prueba.recordatorio_aviso_enviado_en is None
            )
            if not final and not aviso:
                continue
            conjunto = suscripcion.conjunto
            nombre = conjunto.name if conjunto is not None else ""
            fecha = prueba.fin_en.date().isoformat()
            idioma = prueba.idioma or "es"
            campo = (
                "recordatorio_final_enviado_en"
                if final
                else "recordatorio_aviso_enviado_en"
            )
            columna = getattr(PruebaSuscripcion, campo)
            # Reclamo atómico condicional: evita envíos duplicados si varios
            # workers ejecutan el barrido al mismo tiempo.
            try:
                reclamado = (
                    db.query(PruebaSuscripcion)
                    .filter(PruebaSuscripcion.id == prueba_id, columna.is_(None))
                    .update({columna: momento}, synchronize_session=False)
                )
                db.commit()
            except Exception:
                db.rollback()
                resumen["errores"] += 1
                continue
            if not reclamado:
                continue
            try:
                prueba_correo.enviar_recordatorio(
                    db,
                    destinatario=correo,
                    conjunto=nombre,
                    dias=dias,
                    fecha=fecha,
                    idioma=idioma,
                    email_soporte=cfg.email_soporte,
                    final=final,
                    adaptadores=adaptadores,
                )
            except Exception as exc:
                log.warning(
                    "prueba_recordatorio_error prueba_id=%s tipo=%s",
                    prueba_id,
                    type(exc).__name__,
                )
                try:
                    db.query(PruebaSuscripcion).filter(
                        PruebaSuscripcion.id == prueba_id,
                        columna == momento,
                    ).update({columna: None}, synchronize_session=False)
                    db.commit()
                except Exception as reset_exc:
                    log.warning(
                        "prueba_recordatorio_reset_error prueba_id=%s tipo=%s",
                        prueba_id,
                        type(reset_exc).__name__,
                    )
                    try:
                        db.rollback()
                    except Exception:
                        pass
                resumen["errores"] += 1
                continue
            resumen["recordatorio_final" if final else "recordatorio_aviso"] += 1
    return resumen


def confirmar_solicitud_prueba(
    db: Session,
    token: str,
    ahora: datetime | None = None,
) -> dict:
    """Consume el token y crea el tenant solo si el enlace sigue vigente."""
    from app import suscripciones
    from app.suscripciones import SuscripcionInvalida

    momento = ahora or utcnow()
    if not isinstance(token, str) or not token or len(token) > 200:
        return {"estado": "invalida"}
    try:
        token_hash = hash_token_solicitud(token)
    except ValueError:
        return {"estado": "invalida"}
    solicitud = (
        db.query(SolicitudPrueba)
        .filter(SolicitudPrueba.token_hash == token_hash)
        .populate_existing()
        .with_for_update()
        .one_or_none()
    )
    if solicitud is None:
        return {"estado": "invalida"}
    if solicitud.expira_en <= momento:
        db.delete(solicitud)
        db.commit()
        return {"estado": "expirada"}
    cfg = suscripciones.config_lectura(db)
    if not cfg.prueba_habilitada:
        return {"estado": "deshabilitada", "dias": int(cfg.prueba_dias)}
    try:
        extras = json.loads(solicitud.extras or "[]")
    except (TypeError, ValueError):
        extras = []
    extra_pares = []
    if isinstance(extras, list):
        for extra in extras:
            if not isinstance(extra, dict):
                continue
            nombre = str(extra.get("conjunto") or "").strip()
            codigo = str(extra.get("codigo") or "").strip()
            if nombre and codigo:
                extra_pares.append((nombre, codigo))
    resultado = {
        "estado": "confirmada",
        "organizacion": solicitud.organizacion,
        "conjunto": solicitud.conjunto,
        "codigo": solicitud.codigo,
        "username": solicitud.username,
        "email": solicitud.email,
        "dias": int(cfg.prueba_dias),
        "limite": int(cfg.prueba_limite_usuarios),
    }
    try:
        creadas = suscripciones.crear_suscripciones_pendientes(
            db,
            organizacion=solicitud.organizacion,
            conjuntos=[(solicitud.conjunto, solicitud.codigo)] + extra_pares,
            pais=solicitud.pais,
            nombres=solicitud.nombres,
            apellidos=solicitud.apellidos,
            username=solicitud.username,
            email=solicitud.email,
            password=None,
            password_hash_previo=solicitud.password_hash,
            idioma=solicitud.idioma,
            commit=False,
            permitir_prueba=True,
        )
    except SuscripcionInvalida as exc:
        db.rollback()
        return {"estado": "conflicto", "clave": exc.clave}
    except Exception:
        db.rollback()
        raise
    prueba = creadas[0].prueba
    if prueba is not None:
        prueba.inicio_en = momento
        prueba.fin_en = momento + timedelta(days=int(cfg.prueba_dias))
        prueba.verificada_en = momento
        prueba.idioma = solicitud.idioma
    db.delete(solicitud)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return resultado


def _pruebas_candidatas(
    db: Session, momento: datetime
) -> list[tuple[int, int, int]]:
    sin_pago = ~db.query(PagoSuscripcion.id).filter(
        PagoSuscripcion.suscripcion_id == Suscripcion.id
    ).exists()
    filas = (
        db.query(
            PruebaSuscripcion.id,
            Suscripcion.id,
            Suscripcion.conjunto_id,
        )
        .join(Suscripcion, Suscripcion.id == PruebaSuscripcion.suscripcion_id)
        .filter(
            PruebaSuscripcion.fin_en <= momento,
            PruebaSuscripcion.convertida_en.is_(None),
            PruebaSuscripcion.purgada_en.is_(None),
            Suscripcion.estado == "pendiente",
            sin_pago,
        )
        .order_by(PruebaSuscripcion.id)
        .all()
    )
    return [(int(fila[0]), int(fila[1]), int(fila[2])) for fila in filas]


def _extras_a_purgar(
    db: Session, prueba_id: int, organization_id: int, conjunto_principal_id: int
) -> list[int]:
    """Conjuntos adicionales del mismo alta que siguen pendientes e inactivos.

    Solo considera el vínculo explícito ``prueba_conjuntos_extra`` creado en
    el alta; un Conjunto pendiente añadido después a la misma Organización no
    se toca. Si el extra se pagó o activó mientras tanto, se conserva.
    """
    extras: list[int] = []
    filas = (
        db.query(Conjunto)
        .join(PruebaConjuntoExtra, PruebaConjuntoExtra.conjunto_id == Conjunto.id)
        .filter(
            PruebaConjuntoExtra.prueba_id == prueba_id,
            Conjunto.organization_id == organization_id,
            Conjunto.id != conjunto_principal_id,
        )
        .order_by(Conjunto.id)
        .all()
    )
    for conjunto in filas:
        if conjunto.active:
            continue
        suscripcion = getattr(conjunto, "suscripcion", None)
        if suscripcion is None:
            continue
        if suscripcion.estado != "pendiente" or suscripcion.periodo_fin is not None:
            continue
        if (
            db.query(PruebaSuscripcion.id)
            .filter(PruebaSuscripcion.suscripcion_id == suscripcion.id)
            .first()
            is not None
        ):
            continue
        if (
            db.query(PagoSuscripcion.id)
            .filter(PagoSuscripcion.suscripcion_id == suscripcion.id)
            .first()
            is not None
        ):
            continue
        extras.append(conjunto.id)
    return extras


def _preapproval_ids_de(suscripcion: Suscripcion) -> list[str]:
    """Preapproval vigente y preapproval anterior registrado en el error."""
    ids: list[str] = []
    if suscripcion.preapproval_id:
        ids.append(str(suscripcion.preapproval_id))
    marca = MARCA_PREAPPROVAL_ANTERIOR
    ultimo = suscripcion.ultimo_error or ""
    if ultimo.startswith(marca):
        anterior = ultimo[len(marca):].strip()
        if anterior and anterior not in ids:
            ids.append(anterior)
    return ids


def _cancelar_preapprovals_pares(
    pares: list[tuple[int, str]],
) -> tuple[bool, set[str]]:
    """Cancela una lista de `(suscripcion_id, preapproval_id)` fuera de locks DB."""
    exito = True
    cancelados: set[str] = set()
    vistos: set[str] = set()
    for suscripcion_id, preapproval_id in pares:
        if preapproval_id in vistos:
            continue
        vistos.add(preapproval_id)
        try:
            respuesta = mercadopago.cancelar_preapproval(preapproval_id)
        except mercadopago.MercadoPagoError as exc:
            if exc.status == 404:
                log.info(
                    "prueba_purga_preapproval_404 suscripcion_id=%s",
                    suscripcion_id,
                )
                cancelados.add(preapproval_id)
                continue
            log.warning(
                "prueba_purga_preapproval_fallo suscripcion_id=%s tipo=%s status=%s",
                suscripcion_id,
                type(exc).__name__,
                exc.status,
            )
            exito = False
            continue
        except Exception as exc:
            log.warning(
                "prueba_purga_preapproval_fallo suscripcion_id=%s tipo=%s",
                suscripcion_id,
                type(exc).__name__,
            )
            exito = False
            continue
        estado = (
            str(respuesta.get("status", "")).lower()
            if isinstance(respuesta, dict)
            else ""
        )
        if estado != "cancelled":
            log.warning(
                "prueba_purga_preapproval_sin_cancelar suscripcion_id=%s estado=%s",
                suscripcion_id,
                estado or "desconocido",
            )
            exito = False
        else:
            cancelados.add(preapproval_id)
    return exito, cancelados


def _cancelar_preapprovals(
    suscripciones: list[Suscripcion],
) -> bool:
    """Cancela todos los preapprovals pendientes; False si hay que posponer."""
    pares = [
        (int(s.id), pid)
        for s in suscripciones
        for pid in _preapproval_ids_de(s)
    ]
    exito, _ = _cancelar_preapprovals_pares(pares)
    return exito


def _es_prueba_purgable(
    db: Session,
    suscripcion: Suscripcion | None,
    prueba: PruebaSuscripcion | None,
    momento: datetime,
) -> bool:
    """Invariantes compartidas entre fase 1 y fase 2 de purga de prueba."""
    if (
        suscripcion is None
        or suscripcion.estado != "pendiente"
        or suscripcion.periodo_fin is not None
    ):
        return False
    if (
        db.query(PagoSuscripcion.id)
        .filter(PagoSuscripcion.suscripcion_id == suscripcion.id)
        .first()
        is not None
    ):
        return False
    if (
        prueba is None
        or prueba.suscripcion_id != suscripcion.id
        or prueba.convertida_en is not None
        or prueba.purgada_en is not None
        or prueba.fin_en > momento
    ):
        return False
    return True


def _recoger_preapprovals_candidatos(
    db: Session,
    prueba_id: int,
    suscripcion_id: int,
    momento: datetime,
) -> list[tuple[int, str]] | None:
    """Fase 1 sin `FOR UPDATE`: recoge preapprovals a cancelar antes de bloquear."""
    suscripcion = db.get(Suscripcion, suscripcion_id)
    prueba = db.get(PruebaSuscripcion, prueba_id)
    if not _es_prueba_purgable(db, suscripcion, prueba, momento):
        return None
    conjunto = db.get(Conjunto, suscripcion.conjunto_id)
    if conjunto is None:
        return None
    target_ids = [int(conjunto.id)]
    target_ids.extend(
        _extras_a_purgar(db, prueba.id, int(conjunto.organization_id), conjunto.id)
    )
    suscripciones = (
        db.query(Suscripcion)
        .filter(Suscripcion.conjunto_id.in_(target_ids))
        .order_by(Suscripcion.id)
        .all()
    )
    pares: list[tuple[int, str]] = []
    for susc in suscripciones:
        if susc.estado != "pendiente" or susc.periodo_fin is not None:
            continue
        for pid in _preapproval_ids_de(susc):
            pares.append((int(susc.id), pid))
    return pares


def _hash_elegibilidad_de_suscripcion(
    db: Session, suscripcion: Suscripcion
) -> str | None:
    correo = suscripcion.payer_email
    if not correo and suscripcion.admin_id:
        admin = db.get(User, suscripcion.admin_id)
        correo = admin.email if admin is not None else None
    if not correo:
        return None
    try:
        canonico = canonicalizar_email_elegibilidad(correo)
    except ContactoInvalido:
        return None
    return hash_email_elegibilidad(canonico)


def _borrar_por_lotes(db: Session, consulta, campo, valores: list[int]) -> int:
    total = 0
    for lote in _lotes(valores):
        total += consulta.filter(campo.in_(lote)).delete(synchronize_session=False)
    return total


def _purgar_datos_de_conjuntos(
    db: Session,
    conjunto_ids: list[int],
    user_ids: list[int],
    suscripcion_ids: list[int],
) -> tuple[dict[str, int], list[str]]:
    """Borra datos operativos, cuentas ligadas y feedback de los Conjuntos."""
    conteo = _resumen_vacio()
    archivos: list[str] = []

    # Paquetes propios y paquetes de otros conjuntos que referencian a un
    # residente/usuario que se elimina: sus avisos y cotejos se borran antes.
    paquetes_propios = [
        fila[0]
        for fila in db.query(Package.id)
        .filter(Package.conjunto_id.in_(conjunto_ids))
        .all()
    ]
    organization_id = None
    if conjunto_ids:
        fila_org = (
            db.query(Conjunto.organization_id)
            .filter(Conjunto.id == conjunto_ids[0])
            .first()
        )
        if fila_org is not None:
            organization_id = int(fila_org[0])
    otros_conjuntos: list[int] = []
    if organization_id is not None:
        otros_conjuntos = [
            fila[0]
            for fila in db.query(Conjunto.id)
            .filter(
                Conjunto.organization_id == organization_id,
                Conjunto.id.notin_(conjunto_ids),
            )
            .all()
        ]
    paquetes_ajenos: set[int] = set()
    lotes_otros = [
        otros_conjuntos[i : i + 400] for i in range(0, len(otros_conjuntos), 400)
    ]
    if user_ids and lotes_otros:
        for lote in _lotes(user_ids, 400):
            for lote_otros in lotes_otros:
                paquetes_ajenos.update(
                    fila[0]
                    for fila in db.query(Package.id)
                    .filter(
                        Package.conjunto_id.in_(lote_otros),
                        Package.resident_id.in_(lote),
                    )
                    .all()
                )
    todos_paquetes = list(dict.fromkeys(paquetes_propios + sorted(paquetes_ajenos)))
    for lote in _lotes(todos_paquetes):
        conteo["notificaciones"] += (
            db.query(NotificationLog)
            .filter(NotificationLog.package_id.in_(lote))
            .delete(synchronize_session=False)
        )

    conteo["cotejos_paquete"] += (
        db.query(PackageDocumentCheck)
        .filter(PackageDocumentCheck.conjunto_id.in_(conjunto_ids))
        .delete(synchronize_session=False)
    )
    for lote in _lotes(sorted(paquetes_ajenos)):
        conteo["cotejos_paquete"] += (
            db.query(PackageDocumentCheck)
            .filter(PackageDocumentCheck.package_id.in_(lote))
            .delete(synchronize_session=False)
        )
    if user_ids and lotes_otros:
        for lote in _lotes(user_ids, 400):
            for lote_otros in lotes_otros:
                db.query(PackageDocumentCheck).filter(
                    PackageDocumentCheck.conjunto_id.in_(lote_otros),
                    PackageDocumentCheck.verifier_id.in_(lote),
                ).update(
                    {PackageDocumentCheck.verifier_id: None},
                    synchronize_session=False,
                )

    claves_storage: list[str] = []
    for lote in _lotes(conjunto_ids):
        claves_storage.extend(
            f[0]
            for f in db.query(DocumentEvidencePhoto.storage_key)
            .filter(
                DocumentEvidencePhoto.conjunto_id.in_(lote),
                DocumentEvidencePhoto.storage_key.isnot(None),
            )
            .all()
        )
        claves_storage.extend(
            f[0]
            for f in db.query(Package.photo_storage_key)
            .filter(
                Package.conjunto_id.in_(lote),
                Package.photo_storage_key.isnot(None),
            )
            .all()
        )
        claves_storage.extend(
            f[0]
            for f in db.query(MarcaLogo.storage_key)
            .filter(
                MarcaLogo.conjunto_id.in_(lote),
                MarcaLogo.storage_key.isnot(None),
            )
            .all()
        )
    for lote in _lotes(paquetes_ajenos):
        claves_storage.extend(
            f[0]
            for f in db.query(Package.photo_storage_key)
            .filter(
                Package.id.in_(lote),
                Package.photo_storage_key.isnot(None),
            )
            .all()
        )
    almacenamiento.encolar_borrado_storage(db, claves_storage)

    conteo["fotos_documento"] += (
        db.query(DocumentEvidencePhoto)
        .filter(DocumentEvidencePhoto.conjunto_id.in_(conjunto_ids))
        .delete(synchronize_session=False)
    )
    if user_ids and lotes_otros:
        for lote in _lotes(user_ids, 400):
            for lote_otros in lotes_otros:
                db.query(DocumentEvidencePhoto).filter(
                    DocumentEvidencePhoto.conjunto_id.in_(lote_otros),
                    DocumentEvidencePhoto.created_by_id.in_(lote),
                ).update(
                    {DocumentEvidencePhoto.created_by_id: None},
                    synchronize_session=False,
                )

    conteo["visitas"] += (
        db.query(Visit)
        .filter(Visit.conjunto_id.in_(conjunto_ids))
        .delete(synchronize_session=False)
    )
    if user_ids and lotes_otros:
        for lote in _lotes(user_ids, 400):
            for lote_otros in lotes_otros:
                conteo["visitas"] += (
                    db.query(Visit)
                    .filter(
                        Visit.conjunto_id.in_(lote_otros),
                        Visit.resident_id.in_(lote),
                    )
                    .delete(synchronize_session=False)
                )
                db.query(Visit).filter(
                    Visit.conjunto_id.in_(lote_otros),
                    Visit.entry_guard_id.in_(lote),
                ).update({Visit.entry_guard_id: None}, synchronize_session=False)
                db.query(Visit).filter(
                    Visit.conjunto_id.in_(lote_otros),
                    Visit.exit_guard_id.in_(lote),
                ).update({Visit.exit_guard_id: None}, synchronize_session=False)

    conteo["paquetes"] += (
        db.query(Package)
        .filter(Package.conjunto_id.in_(conjunto_ids))
        .delete(synchronize_session=False)
    )
    for lote in _lotes(paquetes_ajenos):
        conteo["paquetes"] += (
            db.query(Package)
            .filter(Package.id.in_(lote))
            .delete(synchronize_session=False)
        )
    if user_ids and lotes_otros:
        for lote in _lotes(user_ids, 400):
            for lote_otros in lotes_otros:
                db.query(Package).filter(
                    Package.conjunto_id.in_(lote_otros),
                    Package.delivered_by.in_(lote),
                ).update({Package.delivered_by: None}, synchronize_session=False)

    pool_ids = [
        fila[0]
        for fila in db.query(PoolAccess.id)
        .filter(PoolAccess.conjunto_id.in_(conjunto_ids))
        .all()
    ]
    for lote in _lotes(pool_ids):
        db.query(PoolAccess).filter(
            PoolAccess.acompanante_acceso_id.in_(lote)
        ).update({PoolAccess.acompanante_acceso_id: None}, synchronize_session=False)
    conteo["piscina"] += (
        db.query(PoolAccess)
        .filter(PoolAccess.conjunto_id.in_(conjunto_ids))
        .delete(synchronize_session=False)
    )
    if user_ids and lotes_otros:
        for lote in _lotes(user_ids, 400):
            for lote_otros in lotes_otros:
                for campo in (
                    PoolAccess.resident_id,
                    PoolAccess.entry_guard_id,
                    PoolAccess.exit_guard_id,
                ):
                    db.query(PoolAccess).filter(
                        PoolAccess.conjunto_id.in_(lote_otros),
                        campo.in_(lote),
                    ).update({campo: None}, synchronize_session=False)

    conteo["ediciones"] += (
        db.query(EditLog)
        .filter(EditLog.conjunto_id.in_(conjunto_ids))
        .delete(synchronize_session=False)
    )
    if conjunto_ids:
        conteo["marca_logos"] += (
            db.query(MarcaLogo)
            .filter(MarcaLogo.conjunto_id.in_(conjunto_ids))
            .delete(synchronize_session=False)
        )
    if user_ids and lotes_otros:
        for lote in _lotes(user_ids, 400):
            for lote_otros in lotes_otros:
                conteo["ediciones"] += (
                    db.query(EditLog)
                    .filter(
                        EditLog.conjunto_id.in_(lote_otros),
                        EditLog.editor_id.in_(lote),
                    )
                    .delete(synchronize_session=False)
                )

    conteo["config_asistente_conjunto"] += (
        db.query(AsistenteConfigConjunto)
        .filter(AsistenteConfigConjunto.conjunto_id.in_(conjunto_ids))
        .delete(synchronize_session=False)
    )
    conteo["precios_asistente_conjunto"] += (
        db.query(AsistentePrecioConjunto)
        .filter(AsistentePrecioConjunto.conjunto_id.in_(conjunto_ids))
        .delete(synchronize_session=False)
    )

    conteo["eventos_asistente"] += (
        db.query(AsistenteUsoEvento)
        .filter(AsistenteUsoEvento.conjunto_id.in_(conjunto_ids))
        .delete(synchronize_session=False)
    )
    conteo["auditoria_asistente"] += (
        db.query(AsistenteAuditoria)
        .filter(AsistenteAuditoria.conjunto_id.in_(conjunto_ids))
        .delete(synchronize_session=False)
    )

    if user_ids:
        for lote in _lotes(user_ids, 400):
            conteo["politicas_asistente"] += (
                db.query(AsistenteUsuarioPolitica)
                .filter(AsistenteUsuarioPolitica.user_id.in_(lote))
                .delete(synchronize_session=False)
            )
            conteo["invitaciones"] += (
                db.query(Invitation)
                .filter(Invitation.user_id.in_(lote))
                .delete(synchronize_session=False)
            )
            conteo["eventos_asistente"] += (
                db.query(AsistenteUsoEvento)
                .filter(AsistenteUsoEvento.user_id.in_(lote))
                .delete(synchronize_session=False)
            )
            conteo["auditoria_asistente"] += (
                db.query(AsistenteAuditoria)
                .filter(AsistenteAuditoria.actor_id.in_(lote))
                .delete(synchronize_session=False)
            )
            for lote_otros in lotes_otros:
                db.query(Suscripcion).filter(
                    Suscripcion.conjunto_id.in_(lote_otros),
                    Suscripcion.admin_id.in_(lote),
                ).update({Suscripcion.admin_id: None}, synchronize_session=False)

    feedback_ids = {
        fila[0]
        for fila in db.query(Feedback.id)
        .filter(Feedback.conjunto_id.in_(conjunto_ids))
        .all()
    }
    if user_ids:
        for lote in _lotes(user_ids):
            feedback_ids.update(
                fila[0]
                for fila in db.query(Feedback.id)
                .filter(Feedback.user_id.in_(lote))
                .all()
            )
    if feedback_ids:
        feedback_ids = sorted(feedback_ids)
        for lote in _lotes(feedback_ids):
            archivos.extend(
                fila[0]
                for fila in db.query(FeedbackAttachment.storage_key)
                .filter(FeedbackAttachment.feedback_id.in_(lote))
                .all()
            )
            conteo["adjuntos_feedback"] += (
                db.query(FeedbackAttachment)
                .filter(FeedbackAttachment.feedback_id.in_(lote))
                .delete(synchronize_session=False)
            )
            conteo["feedback"] += (
                db.query(Feedback)
                .filter(Feedback.id.in_(lote))
                .delete(synchronize_session=False)
            )

    capturas_ids = set()
    if conjunto_ids:
        capturas_ids.update(
            fila[0]
            for fila in db.query(DeveloperCapture.id)
            .filter(DeveloperCapture.conjunto_id.in_(conjunto_ids))
            .all()
        )
    if user_ids:
        for lote in _lotes(user_ids):
            capturas_ids.update(
                fila[0]
                for fila in db.query(DeveloperCapture.id)
                .filter(DeveloperCapture.user_id.in_(lote))
                .all()
            )
    if capturas_ids:
        # Las capturas solo guardan metadatos en la base; el video y su sidecar
        # viven en el equipo local y en el buzón de soporte, no en el servidor.
        for lote in _lotes(sorted(capturas_ids)):
            conteo["capturas_developer"] += (
                db.query(DeveloperCapture)
                .filter(DeveloperCapture.id.in_(lote))
                .delete(synchronize_session=False)
            )
    if conjunto_ids:
        conteo["auditoria_developer"] += (
            db.query(DeveloperAccessAudit)
            .filter(DeveloperAccessAudit.conjunto_id.in_(conjunto_ids))
            .delete(synchronize_session=False)
        )
    if user_ids:
        for lote in _lotes(user_ids):
            consulta_target = db.query(DeveloperAccessAudit).filter(
                DeveloperAccessAudit.target_user_id.in_(lote)
            )
            if conjunto_ids:
                consulta_target = consulta_target.filter(
                    or_(
                        DeveloperAccessAudit.conjunto_id.is_(None),
                        ~DeveloperAccessAudit.conjunto_id.in_(conjunto_ids),
                    )
                )
            else:
                consulta_target = consulta_target.filter(
                    DeveloperAccessAudit.conjunto_id.is_(None)
                )
            conteo["auditoria_developer"] += consulta_target.delete(
                synchronize_session=False
            )
            db.query(DeveloperAccessAudit).filter(
                DeveloperAccessAudit.target_user_id.in_(lote)
            ).update(
                {DeveloperAccessAudit.target_user_id: None, DeveloperAccessAudit.target_username: ""},
                synchronize_session=False,
            )
            db.query(DeveloperAccessAudit).filter(
                DeveloperAccessAudit.actor_id.in_(lote)
            ).update(
                {DeveloperAccessAudit.actor_id: None, DeveloperAccessAudit.actor_username: ""},
                synchronize_session=False,
            )
    for lote in _lotes(suscripcion_ids):
        conteo["solicitudes_pago_manual"] += (
            db.query(SolicitudPagoManual)
            .filter(SolicitudPagoManual.suscripcion_id.in_(lote))
            .delete(synchronize_session=False)
        )

    return conteo, archivos


def _purgar_una_prueba(
    db: Session,
    prueba_id: int,
    suscripcion_id: int,
    momento: datetime,
    *,
    preapprovals_cancelados: set[str] | None = None,
) -> dict | None:
    """Purga un alta de prueba dentro del savepoint del llamador.

    Bloquea primero la ``Suscripcion`` y después ``PruebaSuscripcion``, el
    mismo orden que la conversión por pago o activación manual, para evitar
    interbloqueos. Cancela los preapprovals de todas las suscripciones a
    borrar antes de eliminar cualquier fila. Devuelve ``None`` si la prueba
    dejó de ser candidata, ``{"pospuesta": True}`` si hay que reintentar la
    cancelación de un preapproval o el resumen con los archivos a borrar.
    """
    suscripcion = (
        db.query(Suscripcion)
        .filter(Suscripcion.id == suscripcion_id)
        .populate_existing()
        .with_for_update()
        .one_or_none()
    )
    if suscripcion is None:
        return None
    prueba = (
        db.query(PruebaSuscripcion)
        .filter(PruebaSuscripcion.id == prueba_id)
        .populate_existing()
        .with_for_update()
        .one_or_none()
    )
    if not _es_prueba_purgable(db, suscripcion, prueba, momento):
        return None
    conjunto = (
        db.query(Conjunto)
        .enable_eagerloads(False)
        .filter(Conjunto.id == suscripcion.conjunto_id)
        .populate_existing()
        .with_for_update()
        .one_or_none()
    )
    if conjunto is None:
        return None

    organization_id = int(conjunto.organization_id)
    target_ids = [int(conjunto.id)]
    target_ids.extend(
        _extras_a_purgar(db, prueba.id, organization_id, conjunto.id)
    )

    # Bloquea las suscripciones objetivo (incluida la principal ya bloqueada)
    # y re-verifica pagos concurrentes antes de tocar Mercado Pago o la base.
    suscripciones = (
        db.query(Suscripcion)
        .filter(Suscripcion.conjunto_id.in_(target_ids))
        .order_by(Suscripcion.id)
        .populate_existing()
        .with_for_update()
        .all()
    )
    por_conjunto = {int(s.conjunto_id): s for s in suscripciones}
    if int(conjunto.id) not in por_conjunto:
        return None
    ids_finales: list[int] = []
    suscripciones_finales: list[Suscripcion] = []
    for cid in target_ids:
        susc = por_conjunto.get(int(cid))
        if susc is None:
            continue
        if (
            db.query(PagoSuscripcion.id)
            .filter(PagoSuscripcion.suscripcion_id == susc.id)
            .first()
            is not None
        ):
            if cid == int(conjunto.id):
                return None
            continue
        if cid != int(conjunto.id):
            if (
                susc.estado != "pendiente"
                or susc.periodo_fin is not None
                or db.query(PruebaSuscripcion.id)
                .filter(PruebaSuscripcion.suscripcion_id == susc.id)
                .first()
                is not None
            ):
                continue
        ids_finales.append(int(cid))
        suscripciones_finales.append(susc)

    if preapprovals_cancelados is None:
        if not _cancelar_preapprovals(suscripciones_finales):
            return {"pospuesta": True}
    else:
        faltantes = [
            pid
            for s in suscripciones_finales
            for pid in _preapproval_ids_de(s)
            if pid not in preapprovals_cancelados
        ]
        if faltantes:
            # Apareció un preapproval nuevo entre la fase 1 y el bloqueo:
            # se pospone para cancelarlo fuera de locks en el siguiente barrido.
            return {"pospuesta": True}

    suscripcion_ids = [int(s.id) for s in suscripciones_finales]
    organizaciones_afectadas = sorted(
        {
            organization_id,
            *(
                int(fila[0])
                for fila in db.query(Conjunto.organization_id)
                .filter(Conjunto.id.in_(ids_finales))
                .all()
            ),
        }
    ) if ids_finales else []
    user_ids = [
        fila[0]
        for fila in db.query(User.id).filter(User.conjunto_id.in_(ids_finales)).all()
    ]

    email_hash = None
    try:
        email_hash = _hash_elegibilidad_de_suscripcion(db, suscripcion)
    except Exception as exc:  # no debe impedir la baja de PII si falla HMAC
        log.warning(
            "prueba_purga_hash_elegibilidad_error prueba_id=%s tipo=%s",
            prueba.id,
            type(exc).__name__,
        )
    if email_hash is None:
        log.warning("prueba_purga_elegibilidad_sin_hash prueba_id=%s", prueba.id)

    conteo, archivos = _purgar_datos_de_conjuntos(
        db, ids_finales, user_ids, suscripcion_ids
    )

    if email_hash:
        conteo["elegibilidades_actualizadas"] += (
            db.query(PruebaElegibilidad)
            .filter(PruebaElegibilidad.email_hash == email_hash)
            .update(
                {PruebaElegibilidad.purgada_en: momento},
                synchronize_session=False,
            )
        )

    db.query(PruebaConjuntoExtra).filter(
        or_(
            PruebaConjuntoExtra.prueba_id == prueba.id,
            PruebaConjuntoExtra.conjunto_id.in_(ids_finales),
        )
    ).delete(synchronize_session=False)
    conteo["pruebas"] += (
        db.query(PruebaSuscripcion)
        .filter(PruebaSuscripcion.suscripcion_id.in_(suscripcion_ids))
        .delete(synchronize_session=False)
    )
    conteo["suscripciones"] += _borrar_por_lotes(
        db,
        db.query(Suscripcion),
        Suscripcion.id,
        suscripcion_ids,
    )
    conteo["usuarios"] += _borrar_por_lotes(
        db,
        db.query(User),
        User.id,
        user_ids,
    )
    conteo["conjuntos"] += _borrar_por_lotes(
        db,
        db.query(Conjunto),
        Conjunto.id,
        ids_finales,
    )
    db.expire_all()
    for organizacion_id in organizaciones_afectadas:
        if (
            db.query(Conjunto.id)
            .filter(Conjunto.organization_id == organizacion_id)
            .first()
            is not None
        ):
            continue
        org_admin_ids = [
            fila[0]
            for fila in db.query(User.id)
            .filter(
                User.organization_id == organizacion_id,
                User.role == ROLE_ORG_ADMIN,
                User.conjunto_id.is_(None),
            )
            .all()
        ]
        if org_admin_ids:
            for lote in _lotes(org_admin_ids, 400):
                db.query(MarcaLogo).filter(
                    MarcaLogo.creado_por_id.in_(lote)
                ).update({MarcaLogo.creado_por_id: None}, synchronize_session=False)
                db.query(AuditoriaMarcaOrganizacion).filter(
                    AuditoriaMarcaOrganizacion.actor_id.in_(lote)
                ).update(
                    {
                        AuditoriaMarcaOrganizacion.actor_id: None,
                        AuditoriaMarcaOrganizacion.actor_username: "",
                    },
                    synchronize_session=False,
                )
                db.query(DocumentEvidencePhoto).filter(
                    DocumentEvidencePhoto.created_by_id.in_(lote)
                ).update(
                    {DocumentEvidencePhoto.created_by_id: None},
                    synchronize_session=False,
                )
                db.query(PackageDocumentCheck).filter(
                    PackageDocumentCheck.verifier_id.in_(lote)
                ).update(
                    {PackageDocumentCheck.verifier_id: None},
                    synchronize_session=False,
                )
                db.query(DeveloperCapture).filter(
                    DeveloperCapture.label_confirmed_by_id.in_(lote)
                ).update(
                    {DeveloperCapture.label_confirmed_by_id: None},
                    synchronize_session=False,
                )
                conteo["ediciones"] += (
                    db.query(EditLog)
                    .filter(EditLog.editor_id.in_(lote))
                    .delete(synchronize_session=False)
                )
                conteo["politicas_asistente"] += (
                    db.query(AsistenteUsuarioPolitica)
                    .filter(AsistenteUsuarioPolitica.user_id.in_(lote))
                    .delete(synchronize_session=False)
                )
                conteo["invitaciones"] += (
                    db.query(Invitation)
                    .filter(Invitation.user_id.in_(lote))
                    .delete(synchronize_session=False)
                )
                conteo["eventos_asistente"] += (
                    db.query(AsistenteUsoEvento)
                    .filter(AsistenteUsoEvento.user_id.in_(lote))
                    .delete(synchronize_session=False)
                )
                conteo["auditoria_asistente"] += (
                    db.query(AsistenteAuditoria)
                    .filter(AsistenteAuditoria.actor_id.in_(lote))
                    .delete(synchronize_session=False)
                )
                db.query(Suscripcion).filter(
                    Suscripcion.admin_id.in_(lote)
                ).update({Suscripcion.admin_id: None}, synchronize_session=False)
                fb_ids = [
                    fila[0]
                    for fila in db.query(Feedback.id)
                    .filter(Feedback.user_id.in_(lote))
                    .all()
                ]
                if fb_ids:
                    for lote_fb in _lotes(fb_ids):
                        archivos.extend(
                            fila[0]
                            for fila in db.query(FeedbackAttachment.storage_key)
                            .filter(FeedbackAttachment.feedback_id.in_(lote_fb))
                            .all()
                        )
                        conteo["adjuntos_feedback"] += (
                            db.query(FeedbackAttachment)
                            .filter(FeedbackAttachment.feedback_id.in_(lote_fb))
                            .delete(synchronize_session=False)
                        )
                        conteo["feedback"] += (
                            db.query(Feedback)
                            .filter(Feedback.id.in_(lote_fb))
                            .delete(synchronize_session=False)
                        )
                conteo["capturas_developer"] += (
                    db.query(DeveloperCapture)
                    .filter(DeveloperCapture.user_id.in_(lote))
                    .delete(synchronize_session=False)
                )
                conteo["auditoria_developer"] += (
                    db.query(DeveloperAccessAudit)
                    .filter(DeveloperAccessAudit.target_user_id.in_(lote))
                    .delete(synchronize_session=False)
                )
                db.query(DeveloperAccessAudit).filter(
                    DeveloperAccessAudit.target_user_id.in_(lote)
                ).update(
                    {
                        DeveloperAccessAudit.target_user_id: None,
                        DeveloperAccessAudit.target_username: "",
                    },
                    synchronize_session=False,
                )
                db.query(DeveloperAccessAudit).filter(
                    DeveloperAccessAudit.actor_id.in_(lote)
                ).update(
                    {
                        DeveloperAccessAudit.actor_id: None,
                        DeveloperAccessAudit.actor_username: "",
                    },
                    synchronize_session=False,
                )
            conteo["usuarios"] += _borrar_por_lotes(
                db,
                db.query(User),
                User.id,
                org_admin_ids,
            )
        claves_org_logo = [
            f[0]
            for f in db.query(MarcaLogo.storage_key)
            .filter(
                MarcaLogo.organization_id == organizacion_id,
                MarcaLogo.conjunto_id.is_(None),
                MarcaLogo.storage_key.isnot(None),
            )
            .all()
        ]
        almacenamiento.encolar_borrado_storage(db, claves_org_logo)
        conteo["marca_logos"] += (
            db.query(MarcaLogo)
            .filter(
                MarcaLogo.organization_id == organizacion_id,
                MarcaLogo.conjunto_id.is_(None),
            )
            .delete(synchronize_session=False)
        )
        # La auditoría de Organización no es PII operativa y sobrevive a la
        # baja: la FK queda en NULL (equivalente a ON DELETE SET NULL, que
        # SQLite de esta app no aplica por no activar foreign_keys) y se
        # anonimiza el actor para no conservar su nombre de usuario. `detalle`
        # solo contiene temas y hashes, no datos del actor.
        db.query(AuditoriaMarcaOrganizacion).filter(
            AuditoriaMarcaOrganizacion.organization_id == organizacion_id
        ).update(
            {
                AuditoriaMarcaOrganizacion.organization_id: None,
                AuditoriaMarcaOrganizacion.actor_id: None,
                AuditoriaMarcaOrganizacion.actor_username: "",
            },
            synchronize_session=False,
        )
        conteo["organizaciones"] += (
            db.query(Organization)
            .filter(Organization.id == organizacion_id)
            .delete(synchronize_session=False)
        )

    log.info(
        "prueba_purga_tenant prueba_id=%s suscripcion_id=%s conjuntos=%s usuarios=%s",
        prueba_id,
        suscripcion_id,
        conteo["conjuntos"],
        conteo["usuarios"],
    )
    return {"conteo": conteo, "archivos": archivos}


def _eliminar_archivos(
    claves: list[str],
    resumen: dict[str, int],
) -> None:
    base_feedback = directorio_adjuntos().resolve()
    for clave in claves:
        try:
            base, nombre = base_feedback, str(clave)
            if (
                not nombre
                or nombre in (".", "..")
                or "/" in nombre
                or "\\" in nombre
                or Path(nombre).name != nombre
            ):
                log.warning("prueba_purga_archivo_ruta_invalida")
                resumen["archivos_adjuntos_error"] += 1
                continue
            ruta = (base / nombre).resolve()
            if ruta == base or not ruta.is_relative_to(base):
                log.warning("prueba_purga_archivo_ruta_invalida")
                resumen["archivos_adjuntos_error"] += 1
                continue
            ruta.unlink()
            resumen["archivos_adjuntos_eliminados"] += 1
        except FileNotFoundError:
            continue
        except OSError as exc:
            log.warning("prueba_purga_archivo_error tipo=%s", type(exc).__name__)
            resumen["archivos_adjuntos_error"] += 1


def purgar_pruebas_vencidas(
    db: Session,
    ahora: datetime | None = None,
) -> dict[str, int]:
    """Da de baja las pruebas gratuitas vencidas que no convirtieron a pago.

    Candidatas: ``PruebaSuscripcion`` con ``fin_en <= ahora``, sin conversión,
    sin purga y con suscripción ``pendiente`` sin pagos. Cada alta se procesa
    en su savepoint, bloqueando filas y re-verificando con el mismo ``ahora``;
    un fallo en una no bloquea a las demás. Se cancelan todos los preapprovals
    (incluidos los de Conjuntos adicionales del mismo alta); si alguno falla
    o no queda ``cancelled``, la baja se pospone al siguiente barrido. Los
    archivos de adjuntos se borran después del commit de la base.

    Requiere una sesión dedicada al barrido: confirma con ``db.commit()`` cada
    prueba purgada y no debe llamarse dentro de una transacción de negocio.
    La retención de 6 meses de suscripciones pagadas es independiente.
    """
    momento = ahora or utcnow()
    candidatas = _pruebas_candidatas(db, momento)
    resumen = _resumen_vacio()

    for prueba_id, suscripcion_id, conjunto_id in candidatas:
        # Fase 1 sin locks: recoger y cancelar preapprovals en Mercado Pago
        # fuera de la transacción FOR UPDATE; fase 2 re-verifica todas las
        # invariantes bajo bloqueo antes de borrar (evita TOCTOU y retención
        # de locks durante HTTP externo).
        try:
            pares_mp = _recoger_preapprovals_candidatos(
                db, prueba_id, suscripcion_id, momento
            )
        except Exception as exc:
            log.warning(
                "prueba_purga_prefase_error conjunto_id=%s prueba_id=%s tipo=%s",
                conjunto_id,
                prueba_id,
                type(exc).__name__,
            )
            if not db.is_active:
                db.rollback()
            resumen["errores"] += 1
            continue
        if pares_mp is None:
            continue
        exito_mp, cancelados_mp = _cancelar_preapprovals_pares(pares_mp)
        if not exito_mp:
            resumen["pruebas_pospuestas"] += 1
            continue

        resultado: dict | None = None
        try:
            with db.begin_nested():
                resultado = _purgar_una_prueba(
                    db,
                    prueba_id,
                    suscripcion_id,
                    momento,
                    preapprovals_cancelados=cancelados_mp,
                )
        except Exception as exc:  # un alta fallida no bloquea a las demás
            if cancelados_mp:
                log.warning(
                    "prueba_purga_preapprovals_cancelados_sin_purga prueba_id=%s "
                    "suscripcion_id=%s cancelados=%s motivo=error",
                    prueba_id,
                    suscripcion_id,
                    len(cancelados_mp),
                )
            log.warning(
                "prueba_purga_error conjunto_id=%s prueba_id=%s tipo=%s detalle=%s",
                conjunto_id,
                prueba_id,
                type(exc).__name__,
                str(exc)[:300],
                exc_info=True,
            )
            if not db.is_active:
                try:
                    db.rollback()
                except Exception as rollback_exc:
                    log.warning(
                        "prueba_purga_rollback_error conjunto_id=%s prueba_id=%s tipo=%s",
                        conjunto_id,
                        prueba_id,
                        type(rollback_exc).__name__,
                    )
            resumen["errores"] += 1
            continue

        if resultado is None:
            if cancelados_mp:
                log.warning(
                    "prueba_purga_preapprovals_cancelados_sin_purga prueba_id=%s "
                    "suscripcion_id=%s cancelados=%s motivo=no_candidata",
                    prueba_id,
                    suscripcion_id,
                    len(cancelados_mp),
                )
            continue
        if resultado.get("pospuesta"):
            resumen["pruebas_pospuestas"] += 1
            continue
        archivos_a_borrar = resultado.get("archivos") or []
        # Cada candidata se confirma por separado: un fallo de commit revierte
        # solo su transacción y las altas anteriores ya persistidas siguen
        # contabilizadas; los archivos se eliminan únicamente tras el commit.
        try:
            db.commit()
        except Exception as exc:
            db.rollback()
            log.warning(
                "prueba_purga_commit_error conjunto_id=%s prueba_id=%s tipo=%s",
                conjunto_id,
                prueba_id,
                type(exc).__name__,
            )
            resumen["errores"] += 1
            continue
        _sumar(resumen, resultado["conteo"])
        _eliminar_archivos(archivos_a_borrar, resumen)

    if resumen["pruebas"] or resumen["conjuntos"]:
        log.info(
            "pruebas_vencidas_purgadas pruebas=%s conjuntos=%s usuarios=%s "
            "archivos=%s pospuestas=%s momento=%s",
            resumen["pruebas"],
            resumen["conjuntos"],
            resumen["usuarios"],
            resumen["archivos_adjuntos_eliminados"],
            resumen["pruebas_pospuestas"],
            momento.isoformat(),
        )
    return resumen
