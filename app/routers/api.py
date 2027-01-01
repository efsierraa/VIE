import asyncio
import base64
import binascii
import csv
import io
import logging
import os
import re
import secrets
import threading
from datetime import timedelta
from typing import Any
from urllib.parse import quote
from uuid import uuid4
from zoneinfo import ZoneInfoNotFoundError

from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from PIL import Image
from pydantic import BaseModel, Field
from sqlalchemy import and_, case, func, literal, or_, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload, undefer
from starlette.concurrency import run_in_threadpool

from app import (
    almacenamiento,
    asistente_conjunto,
    asistente_presupuesto,
    asistente_soporte,
    estadisticas_web,
    i18n,
    integraciones,
    invitaciones,
    limitador,
    marca,
    modo_developer,
    monitoreo_escala,
    origen,
    pii,
    plataforma_catalogo,
    recordatorios,
    suscripciones,
)
from app.auditoria import registrar_edicion as _registrar_edicion
from app.busqueda_ubicacion import (
    MIN_LARGO_BUSQUEDA,
    campos_busqueda,
    coincide,
    normalizar_campos,
    preparar_consulta,
    puntaje_exacto,
)
from app.auth import (
    cerrar_sesion_vigente,
    current_user_or_none,
    etiqueta_totp,
    hash_password,
    lanzar_401_sesion,
    require_api,
    require_developer_api,
    verify_password,
)
from app.configuracion_conjunto import (
    configuracion_ubicacion,
    mensaje_ubicacion_faltante,
    mensaje_ubicacion_larga,
    falta_ubicacion,
    mensaje_ubicacion_obligatoria,
    normalizar_destino_visita,
    normalizar_ubicacion,
    normalizar_ubicacion_manual,
    texto_destino,
    validar_etiqueta_ubicacion,
)
from app.contactos import ContactoInvalido, celular_para_whatsapp, normalizar_celular, normalizar_email
from app.database import SessionLocal, get_db
from app.disputas import datos_caso_api, estado_caso, etiqueta_fecha_local
from app.paquetes_presentacion import fotos_documento_presentes, paquetes_con_nombres
from app.documentos import (
    LARGO_MAXIMO_CONTENIDO,
    METODOS_CODIGO,
    METODOS_EVIDENCIA,
    DocumentoInvalido,
    analizar_codigo,
    etiqueta_metodo,
    etiqueta_tipo,
    firma_codigo,
    firma_foto_documento,
    firmas_coinciden,
    normalizar_documento,
    normalizar_documento_con_codigo,
    normalizar_numero,
    normalizar_tipo,
    parse_mrz,
)
from app.evidencia_foto import (
    FotoDocumentoInvalida,
    cifrar_foto_documento,
    descifrar_foto_documento,
)
from app.github_issues import (
    GithubError,
    GithubNoConfigurado,
    crear_issue,
    directorio_adjuntos,
    truncar_error,
)
from app.integraciones import IntegracionInvalida
from app.limitador import (
    ip_cliente,
    ip_socket,
    registrar_intento,
    reservar_envio_correo,
    verificar_limite,
)
from app.paquetes_csv import (
    CSV_MAX_BYTES as CSV_PAQUETES_MAX_BYTES,
    CSV_MAX_MB as CSV_PAQUETES_MAX_MB,
    importar_paquetes_csv,
    normalizar_guia,
    previsualizar_paquetes_csv,
)
from app.paises import (
    PAIS_DEFECTO,
    PaisInvalido,
    ZONAS_POR_PAIS,
    ZonaHorariaInvalida,
    perfil_seguro,
    perfil_traducido_seguro,
    validar_codigo_pais,
    validar_zona_horaria,
    zona_horaria_efectiva,
    zona_horaria_de,
    zona_pais_de,
)
from app.models import (
    DIAS_AUTOCONFIRMACION,
    DIAS_FOTO_DOCUMENTO,
    DIAS_FOTO_ENTREGADA,
    HORAS_VISITA_MANUAL,
    MENSAJES_ERROR_USUARIO,
    MINUTOS_GRACIA_EDICION,
    ROLE_ADMIN,
    ROLE_ORG_ADMIN,
    ROLE_SUPERADMIN,
    ROLES,
    ROLES_2FA_OBLIGATORIO,
    VALID_HOURS,
    VISITOR_ROLES,
    Conjunto,
    DeveloperAccessAudit,
    DeveloperCapture,
    DocumentEvidencePhoto,
    estado_efectivo_visita,
    etiqueta_rol_visitante,
    EditLog,
    Feedback,
    FeedbackAttachment,
    Invitation,
    NotificationLog,
    Organization,
    Package,
    PackageDocumentCheck,
    PoolAccess,
    Suscripcion,
    User,
    UsuarioInvalido,
    Visit,
    generar_codigo_organizacion,
    normalizar_busqueda_institucional,
    validar_usuario,
)
from app.security import (
    QrToken,
    decode_package_token,
    decode_visit_token,
    sign_package,
    sign_visit,
    token_within_validity,
)
from app.codigos import (
    FORMATO_DEFECTO,
    CodigoCortoRequerido,
    codigo_pase_data_uri,
    codigo_pase_png_bytes,
    formato_codigo_valido,
    formato_efectivo,
    lineas_leyenda_visita,
    nombre_archivo_pase,
    qr_data_uri,
    qr_pase_data_uri,
    separar_codigo_barras,
    timestamp_codigo_valido,
)
from app.tenancy import (
    conjunto_activo,
    conjunto_activo_id,
    conjunto_por_codigo,
    es_admin_conjunto,
    exigir_conjunto,
    generar_codigo_organizacion_unico,
    objeto_conjunto,
    organizacion_por_codigo,
    usuario_conjunto,
    validar_codigo,
)
from app.utils import format_duration, patron_like, utcnow

router = APIRouter(prefix="/api")
log = logging.getLogger("vie")

# Sin letras ambiguas (I, L, O se confunden con 1, 0)
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def _pais_de_conjunto(conjunto: Conjunto | None) -> str:
    """Código de país habilitado del conjunto; histórico inválido → CO."""
    return perfil_seguro(conjunto.pais if conjunto is not None else None).codigo


def _pais_de_conjunto_id(db: Session, conjunto_id: int | None) -> str:
    """País del conjunto destino para altas que no dependen del actor."""
    if conjunto_id is None:
        return PAIS_DEFECTO
    return _pais_de_conjunto(db.get(Conjunto, conjunto_id))


def _pais_de_usuario(user: User | None) -> str:
    """País del conjunto del usuario para operaciones en su propio conjunto.

    `current_user_or_none` (app/auth.py) carga `User.conjunto` con joinedload
    en todas las dependencias `require_api`/`require_page`, así que esta
    lectura no dispara una consulta perezosa. El superadministrador sin
    conjunto cae a CO. Para altas de plataforma en otro conjunto usa
    `_pais_de_conjunto` o `_pais_de_conjunto_id`.
    """
    conjunto = conjunto_activo(user)
    if user is None or conjunto is None:
        return PAIS_DEFECTO
    return _pais_de_conjunto(conjunto)


def _conservar_si_igual(valor: str | None, original: str | None) -> tuple[bool, str | None]:
    """Indica si el input coincide con el valor guardado y cuál conservar.

    Se ignoran espacios exteriores para que un frontend que recorta el campo
    no obligue a revalidar un dato histórico que la persona no cambió. El
    valor original se conserva tal cual estaba guardado, incluido vacío/None.
    """
    if any(
        ord(ch) < 32 or ord(ch) == 127
        for ch in (valor or "") + (original or "")
    ):
        return False, None
    if valor == original:
        return True, original
    if not original:
        return (not (valor or "").strip(), original)
    if valor is not None and valor.strip() == original.strip():
        return True, original
    return False, None


SHORT_CODE_LEN = 8
MAX_INTENTOS_CODIGO = 32
_LOTE_MANTENIMIENTO = 500
_MAX_LOTES_MANTENIMIENTO = 1000
CSV_USUARIOS_MAX_FILAS = 2000


def _codigo_unico(db: Session, modelo) -> str:
    for _ in range(MAX_INTENTOS_CODIGO):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(SHORT_CODE_LEN))
        if modelo in (Visit, Package):
            # Los códigos cortos de visitas y paquetes comparten el espacio de
            # escaneo del guarda: no deben colisionar entre tablas.
            usado = (
                db.query(Visit.id).filter(Visit.short_code == code).first() is not None
                or db.query(Package.id).filter(Package.short_code == code).first() is not None
            )
        else:
            usado = db.query(modelo.id).filter(modelo.short_code == code).first() is not None
        if not usado:
            return code
    raise RuntimeError("No se pudo generar un código corto único tras varios intentos")


def new_short_code(db: Session) -> str:
    """Código corto de 8 caracteres, único, para digitar en portería."""
    return _codigo_unico(db, Visit)


def _colision_codigo_corto(error: IntegrityError) -> bool:
    """True solo si el IntegrityError corresponde al índice de short_code."""
    original = getattr(error, "orig", error)
    codigo = getattr(original, "pgcode", None) or getattr(original, "sqlstate", None)
    texto = str(original).lower()
    if codigo != "23505" and "unique constraint failed" not in texto:
        return False
    return "short_code" in texto or "codigo_corto" in texto


def _asignar_codigo_con_reintento(db: Session, modelo, obj, intentos: int = 4) -> None:
    """Asigna y hace flush de un código corto, reintentando si choca el índice."""
    ultimo_error = None
    for intento in range(intentos):
        candidato = None
        try:
            with db.begin_nested():
                candidato = _codigo_unico(db, modelo)
                obj.short_code = candidato
                db.flush()
            return
        except IntegrityError as error:
            if not _colision_codigo_corto(error):
                raise
            ultimo_error = error
            db.expire(obj, ["short_code"])
            log.warning(
                "codigo_corto_colision modelo=%s intento=%s candidato=%s",
                modelo.__name__,
                intento + 1,
                candidato,
            )
    raise RuntimeError("No se pudo asignar un código corto único") from ultimo_error


def imagen_codigo_pase(usuario, token: str, short_code: str | None, lineas: list[str]):
    """Genera la imagen del pase.

    En formato `barras` un registro sin código corto responde 409; en `qr` el
    token firmado sigue siendo suficiente para generar el QR.
    """
    try:
        return codigo_pase_data_uri(usuario, token, short_code, lineas)
    except CodigoCortoRequerido as exc:
        raise HTTPException(409, "error.api.registro_sin_codigo") from exc


def imagen_codigo_pase_bytes(
    usuario,
    token: str,
    short_code: str | None,
    lineas: list[str],
) -> tuple[bytes, str]:
    """Genera los bytes PNG del pase con el mismo manejo 409 de `imagen_codigo_pase`."""
    try:
        return codigo_pase_png_bytes(usuario, token, short_code, lineas)
    except CodigoCortoRequerido as exc:
        raise HTTPException(409, "error.api.registro_sin_codigo") from exc


def imagen_paquete_residente(user: User, p: Package, contexto: str):
    """Imagen del paquete para las listas del residente y su posible 409.

    Devuelve `(imagen, formato, codigo_error)`. Ante un 409 de código ausente
    registra el contexto, usa el formato efectivo y devuelve una clave de
    catálogo válida para que la plantilla pueda mostrar el aviso.
    """
    lineas = [f"{i18n.t('comun.codigo')}: {p.short_code}"] if p.short_code else []
    destino = texto_destino(user, user.tower, user.apartment)
    if destino:
        lineas.append(destino)
    try:
        codigo_uri, formato = imagen_codigo_pase(user, sign_package(p.uuid), p.short_code, lineas)
        return codigo_uri, formato, None
    except HTTPException as exc:
        if exc.status_code != 409 or exc.detail != "error.api.registro_sin_codigo":
            raise
        detalle_original = exc.detail
        detalle = (
            detalle_original
            if isinstance(detalle_original, str) and i18n.clave_existe(detalle_original)
            else "error.api.registro_sin_codigo"
        )
        log.warning(
            "paquete_sin_codigo_en_%s uuid=%s detalle_original=%s",
            contexto,
            p.uuid,
            detalle_original,
        )
        return None, formato_efectivo(user), detalle


def _token_de_visita_vigente(token: QrToken, visit: Visit) -> bool:
    """La visita pendiente vence en `expires_at`; una que ya entró conserva el pase
    para la salida, y la base decide si esa salida todavía procede."""
    return token_within_validity(
        token,
        since=visit.created_at,
        until=visit.expires_at if visit.status == "pendiente" else None,
    )


class FotoInvalida(ValueError):
    def __init__(self, clave: str):
        self.clave = clave
        super().__init__(i18n.t(clave))


def _detalle_documento(exc: DocumentoInvalido) -> str:
    parametros = {}
    for nombre, valor in (getattr(exc, "parametros", None) or {}).items():
        if isinstance(valor, str) and i18n.clave_existe(valor):
            valor = i18n.t(valor)
        parametros[nombre] = valor
    return i18n.t(exc.clave, **parametros)


def _procesar_foto_documento(data_uri: str | None) -> tuple[bytes, str, str] | None:
    """Valida, re-codifica (sin EXIF), cifra y firma la foto de soporte.

    Devuelve (jpeg cifrado, mime, firma HMAC de integridad) o None si no se envió.
    """
    if not (data_uri or "").strip():
        return None
    try:
        jpeg, mime = decodificar_foto(data_uri, max_lado=1600)
    except ValueError as exc:
        clave = getattr(exc, "clave", None)
        if not isinstance(clave, str) or not i18n.clave_existe(clave):
            log.warning(
                "foto_documento_invalida tipo=%s detalle=%s",
                type(exc).__name__,
                exc,
            )
            clave = "error.api.foto_invalida"
        raise DocumentoInvalido(
            "error.api.foto_documento_invalida",
            detalle=clave,
        ) from exc
    firma = firma_foto_documento(jpeg)
    return cifrar_foto_documento(jpeg), mime, firma


def _guardar_foto_documento(
    db: Session,
    *,
    conjunto_id: int,
    entity_type: str,
    entity_uuid: str,
    foto_info: tuple[bytes, str, str],
    uploaded_by: User,
) -> None:
    """Crea o reemplaza la foto de soporte; el vencimiento se renueva a 12 meses."""
    ahora = utcnow()
    fila = (
        db.query(DocumentEvidencePhoto)
        .options(undefer(DocumentEvidencePhoto.image))
        .filter(
            DocumentEvidencePhoto.conjunto_id == conjunto_id,
            DocumentEvidencePhoto.entity_type == entity_type,
            DocumentEvidencePhoto.entity_uuid == entity_uuid,
        )
        .first()
    )
    img_bd, nueva_clave = almacenamiento.guardar_foto_documento(
        conjunto_id,
        entity_type,
        entity_uuid,
        foto_info[0],
    )

    def aplicar(destino: DocumentEvidencePhoto) -> None:
        clave_anterior = getattr(destino, "storage_key", None)
        if clave_anterior and clave_anterior != nueva_clave:
            almacenamiento.encolar_borrado_storage(db, [clave_anterior])
        destino.image = img_bd
        destino.storage_key = nueva_clave
        destino.mime = foto_info[1]
        destino.created_by_id = uploaded_by.id
        destino.created_at = ahora
        destino.expires_at = ahora + timedelta(days=DIAS_FOTO_DOCUMENTO)

    if fila is not None:
        aplicar(fila)
        return
    fila = DocumentEvidencePhoto(
        conjunto_id=conjunto_id,
        entity_type=entity_type,
        entity_uuid=entity_uuid,
    )
    aplicar(fila)
    try:
        with db.begin_nested():
            db.add(fila)
            db.flush()
    except IntegrityError:
        existente = (
            db.query(DocumentEvidencePhoto)
            .filter(
                DocumentEvidencePhoto.conjunto_id == conjunto_id,
                DocumentEvidencePhoto.entity_type == entity_type,
                DocumentEvidencePhoto.entity_uuid == entity_uuid,
            )
            .first()
        )
        if existente is None:
            raise
        aplicar(existente)


def _eliminar_foto_documento(
    db: Session, *, conjunto_id: int, entity_type: str, entity_uuid: str
) -> None:
    claves = [
        f[0]
        for f in db.query(DocumentEvidencePhoto.storage_key)
        .filter(
            DocumentEvidencePhoto.conjunto_id == conjunto_id,
            DocumentEvidencePhoto.entity_type == entity_type,
            DocumentEvidencePhoto.entity_uuid == entity_uuid,
            DocumentEvidencePhoto.storage_key.isnot(None),
        )
        .all()
    ]
    almacenamiento.encolar_borrado_storage(db, claves)
    db.query(DocumentEvidencePhoto).filter(
        DocumentEvidencePhoto.conjunto_id == conjunto_id,
        DocumentEvidencePhoto.entity_type == entity_type,
        DocumentEvidencePhoto.entity_uuid == entity_uuid,
    ).delete(synchronize_session=False)


def _documento_de_visita(
    data,
    original_numero: str | None = None,
    tipo_guardado: str | None = None,
    *,
    foto_info: tuple[bytes, str, str] | None = None,
    evidencia_obligatoria: bool = False,
    pais: str | None = None,
) -> tuple[str | None, str | None, str | None, str | None]:
    """Evidencia de documento: código analizado o foto validada por el servidor.

    Sin código, la foto de soporte es la evidencia (método ``foto``); si no hay
    foto y la evidencia es obligatoria se rechaza. No se acepta una firma ni un
    método de código enviados por el cliente sin su contenido.
    """
    contenido = data.id_contenido or ""
    if contenido:
        return normalizar_documento_con_codigo(
            tipo=data.id_tipo,
            contenido=contenido,
            numero=data.id_number,
            tipo_guardado=tipo_guardado,
            pais=pais,
        )
    if foto_info is not None:
        return normalizar_documento(
            tipo=data.id_tipo,
            numero=data.id_number,
            metodo="foto",
            firma=foto_info[2],
            tipo_guardado=tipo_guardado,
            pais=pais,
        )
    # Sin contenido ni foto no se acepta firma/método de código del cliente.
    if (data.id_firma or "").strip() or (data.id_metodo or "").strip().lower() in METODOS_EVIDENCIA:
        raise DocumentoInvalido("error.doc.falta_contenido_o_foto")
    if evidencia_obligatoria:
        raise DocumentoInvalido("error.doc.escanear_codigo_o_foto")
    tipo, numero, metodo, firma = normalizar_documento(
        tipo=data.id_tipo,
        numero=data.id_number,
        metodo=data.id_metodo,
        firma=data.id_firma,
        original_numero=original_numero,
        tipo_guardado=tipo_guardado,
        pais=pais,
    )
    return tipo, numero, metodo, firma


def visit_dict(v: Visit, *, incluir_email: bool = False) -> dict:
    d = {
        "id": v.id,
        "uuid": v.uuid,
        "short_code": v.short_code,
        "visitor_name": v.visitor_name,
        "visitor_nombres": v.visitor_nombres,
        "visitor_apellidos": v.visitor_apellidos,
        "visitor_celular": v.visitor_celular,
        "subject": v.subject,
        "id_number": v.id_number,
        "id_tipo": v.id_tipo,
        "id_metodo": v.id_metodo,
        "visitor_role": v.visitor_role,
        "visitor_role_otro": v.visitor_role_otro,
        "visitor_role_label": etiqueta_rol_visitante(v.visitor_role, v.visitor_role_otro),
        "tower": v.tower,
        "apartment": v.apartment,
        "status": v.status,
        "estado_efectivo": estado_efectivo_visita(v.status, v.expires_at),
        "manual": v.manual,
        "created_at": v.created_at.isoformat() if v.created_at else None,
        "expires_at": v.expires_at.isoformat() if v.expires_at else None,
        "entry_at": v.entry_at.isoformat() if v.entry_at else None,
        "exit_at": v.exit_at.isoformat() if v.exit_at else None,
    }
    if incluir_email:
        d["visitor_email"] = v.visitor_email
    return d


def resolver_nombre(nombres: str | None, apellidos: str | None, fallback: str | None = None) -> tuple[str, str | None, str | None]:
    """Dos campos obligatorios y claros: nombres y apellidos por separado.

    Devuelve (nombre completo, nombres, apellidos). El campo antiguo de nombre
    completo se acepta solo para compatibilidad con clientes anteriores.
    """
    n = (nombres or "").strip()
    a = (apellidos or "").strip()
    if n or a:
        if not n or not a:
            raise HTTPException(400, "Nombres y apellidos son obligatorios en campos separados")
        if len(n) > 80 or len(a) > 80:
            raise HTTPException(400, "Nombres o apellidos demasiado largos (máximo 80)")
        return f"{n} {a}", n, a
    completo = (fallback or "").strip()
    if not completo:
        raise HTTPException(400, "Nombres y apellidos son obligatorios en campos separados")
    return completo, None, None


def _rol_visitante(rol: str | None, rol_otro: str | None) -> tuple[str, str | None]:
    """Valida el rol y normaliza el detalle editable de «Otro»."""
    valor = (rol or "").strip()
    if valor not in VISITOR_ROLES:
        raise HTTPException(400, "Rol de visitante no válido")
    if valor != "otro":
        return valor, None
    detalle = " ".join((rol_otro or "").split())
    if not detalle:
        raise HTTPException(400, "Escribe el rol del visitante cuando eliges Otro")
    if len(detalle) > 60:
        raise HTTPException(400, "El rol del visitante es demasiado largo (máximo 60)")
    return valor, detalle


def _celular_visitante(
    celular: str | None,
    *,
    pais: str | None = None,
    original: str | None = None,
    es_edicion: bool = False,
) -> str | None:
    """Normaliza el celular del visitante conservando el valor histórico igual.

    El formato inválido sigue saliendo como `ContactoInvalido` (400). La
    exigencia de un contacto válido (móvil con WhatsApp o correo) se aplica
    aparte con `_exigir_contacto_visita`, para permitir solo correo.
    """
    coincide, conservado = _conservar_si_igual(celular, original)
    if coincide and (conservado or (es_edicion and (celular or "") == (original or ""))):
        return conservado
    return normalizar_celular(celular, pais)


def _detalle_contacto_visita_obligatorio() -> str:
    return "error.api.contacto_visita_obligatorio"


def _exigir_contacto_visita(
    celular: str | None,
    email: str | None,
    *,
    conservar_celular: bool = False,
    pais: str | None = None,
    visitor_role: str | None = None,
    permitir_sin_contacto_domiciliario: bool = False,
) -> None:
    """Exige al menos un contacto válido: móvil con WhatsApp o correo.

    Un celular histórico que no cambia se conserva aunque no sea móvil
    (`conservar_celular=True`); en creación o si se modifica, un celular sin
    WhatsApp solo se acepta si hay un correo válido. Cuando
    `permitir_sin_contacto_domiciliario=True` y el rol es `domiciliario`,
    ambos campos pueden quedar vacíos para compartir el pase por apps de
    domicilios.
    """
    if permitir_sin_contacto_domiciliario and visitor_role == "domiciliario":
        return
    try:
        movil = celular_para_whatsapp(celular, pais) if celular else None
    except ContactoInvalido:
        movil = None
    if movil or email or (celular and conservar_celular):
        return
    raise HTTPException(400, _detalle_contacto_visita_obligatorio())


def _puede_ver_email_visita(visit: Visit, user: User) -> bool:
    """Matriz única de lectura del correo del visitante."""
    if es_admin_conjunto(user):
        return visit.conjunto_id == conjunto_activo_id(user)
    if user.role == "residente":
        return visit.resident_id == user.id
    if user.role == "guarda":
        if not visit.manual or visit.entry_guard_id is None:
            return False
        if visit.conjunto_id != getattr(user, "conjunto_id", None):
            return False
        return _puede_editar(
            visit.entry_guard_id,
            visit.entry_at or visit.created_at,
            user,
        )
    return False


def _puede_ver_email_paquete(pkg: Package, user: User) -> bool:
    """Correo del tercero solo para admin o guarda dentro de su gracia de edición.

    Solo aplica a paquetes `tercero` sin asignar: mientras no se asigna un
    residente, `resident_id` es el guarda que registró el paquete (placeholder
    del modelo). Si ya hay `delivered_by`, ese guarda es el actor de registro.
    """
    if not pkg.tercero:
        return False
    if es_admin_conjunto(user):
        return pkg.conjunto_id == conjunto_activo_id(user)
    if user.role != "guarda":
        return False
    registrador = (
        pkg.delivered_by if pkg.delivered_by is not None else pkg.resident_id
    )
    return _puede_editar(registrador, pkg.created_at, user)


def _idioma_actor(user: User) -> str:
    return i18n.idioma_de_destinatario(
        getattr(user, "idioma", None), i18n.idioma_contexto_bruto()
    )


def _reservar_cupo_correo(
    actor: User, conjunto_id: int, entidad: str
) -> int | None:
    """Cupo por cuenta, conjunto y entidad con cooldown de 60 s por pase."""
    return reservar_envio_correo(
        [
            (f"correo:usuario:{actor.id}", 20, 600),
            (f"correo:conjunto:{conjunto_id}", 120, 600),
            (f"correo:{entidad}", 3, 3600),
        ],
        cooldown_clave=f"correo-cd:{entidad}",
        cooldown_seg=60,
    )


def _programar_aviso_visita(
    background: BackgroundTasks,
    visit: Visit,
    actor: User,
    db: Session,
    *,
    idioma: str | None = None,
) -> str:
    """Calcula el estado y, si procede, reserva cupo y encola el correo."""
    try:
        conjunto = db.get(Conjunto, visit.conjunto_id)
        estado = recordatorios.estado_correo(
            conjunto, email=visit.visitor_email, db=db
        )
    except Exception:
        log.exception("aviso_pase_visita_estado_falló uuid=%s", visit.uuid)
        return (
            recordatorios.AVISO_SIN_CONFIGURAR
            if visit.visitor_email
            else recordatorios.AVISO_SIN_CONTACTO
        )
    if estado != recordatorios.AVISO_PROGRAMADO:
        return estado
    try:
        espera = _reservar_cupo_correo(actor, visit.conjunto_id, f"visita:{visit.id}")
    except Exception:
        log.exception("aviso_pase_visita_limite_falló uuid=%s", visit.uuid)
        return recordatorios.AVISO_LIMITADO
    if espera is not None:
        return recordatorios.AVISO_LIMITADO
    background.add_task(
        recordatorios.notificar_pase_visita,
        visit.id,
        idioma=idioma if idioma is not None else _idioma_actor(actor),
    )
    return recordatorios.AVISO_PROGRAMADO


def _error_canal_correo(estado: str) -> HTTPException:
    if estado == recordatorios.AVISO_DESACTIVADO:
        detalle = "error.api.correo_desactivado"
    elif estado == recordatorios.AVISO_SIN_CONFIGURAR:
        detalle = "error.api.correo_sin_configurar"
    else:
        detalle = "error.api.correo_sin_destinatario"
    return HTTPException(400, detalle)


class VisitIn(BaseModel):
    visitor_nombres: str | None = None
    visitor_apellidos: str | None = None
    visitor_name: str | None = None  # compatibilidad: clientes antiguos
    visitor_celular: str | None = None  # opcional si hay correo válido; móvil con WhatsApp
    visitor_email: str | None = None  # opcional; alternativa al celular con WhatsApp
    subject: str
    id_number: str | None = None
    id_tipo: str | None = None  # CC (por defecto), CE o PAS
    id_metodo: str | None = None  # manual, pdf417, qr o mrz
    id_firma: str | None = None  # HMAC del código escaneado (evidencia)
    id_contenido: str | None = None  # contenido leído; el servidor lo analiza y no lo guarda
    id_foto_b64: str | None = Field(default=None, max_length=3_000_000)
    visitor_role: str
    visitor_role_otro: str | None = None
    hours: int = 12


class DocumentoIn(BaseModel):
    tipo: str | None = None
    contenido: str


@router.post("/documentos/analizar")
def analizar_documento(
    data: DocumentoIn,
    user: User = Depends(require_api("guarda", "admin", "residente")),
):
    """Interpreta el código de una cédula: PDF417, MRZ o QR como firma."""
    try:
        return analizar_codigo(data.tipo, data.contenido, pais=_pais_de_usuario(user))
    except DocumentoInvalido as exc:
        raise HTTPException(400, _detalle_documento(exc))


class ScanIn(BaseModel):
    token: str | None = None  # contenido del QR (código largo firmado)
    code: str | None = None  # código corto digitado por el guarda
    action: str  # entrada | salida


class ManualIn(BaseModel):
    visitor_nombres: str | None = None
    visitor_apellidos: str | None = None
    visitor_name: str | None = None  # compatibilidad: clientes antiguos
    visitor_celular: str | None = None  # opcional si hay correo válido; móvil con WhatsApp
    visitor_email: str | None = None  # opcional; alternativa al celular con WhatsApp
    subject: str
    id_number: str | None = None
    id_tipo: str | None = None
    id_metodo: str | None = None
    id_firma: str | None = None
    id_contenido: str | None = None
    id_foto_b64: str | None = Field(default=None, max_length=3_000_000)
    visitor_role: str
    visitor_role_otro: str | None = None
    tower: str | None = None
    apartment: str


class UserIn(BaseModel):
    nombres: str
    apellidos: str
    username: str
    role: str
    tower: str | None = None
    apartment: str | None = None
    celular: str | None = None  # contacto opcional; se exige uno para invitar
    email: str | None = None  # contacto opcional; se exige uno para invitar


class PasswordAssign(BaseModel):
    nueva: str


class PasswordChange(BaseModel):
    actual: str
    nueva: str


class PerfilIn(BaseModel):
    """PATCH: los campos ausentes no se tocan; `null` o `""` borran el dato."""

    celular: str | None = None  # opcional: cada quien actualiza el suyo
    email: str | None = None  # opcional: recibe los avisos de paquetes
    formato_codigo: str | None = None  # formato del conjunto; solo admin lo envía


# Cualquier otro ValueError puede traer texto interno (por ejemplo, de una
# dependencia); el detalle se queda en el log y al cliente le llega un genérico.
_MENSAJE_ERROR_USUARIO_GENERICO = "No se pudo completar la operación: revisa los datos"


def _clave_error_usuario(exc: ValueError, username: str | None = None) -> tuple[str, dict[str, str]]:
    codigo = getattr(exc, "codigo", "")
    if codigo == "username_duplicado" and username:
        return "error.usuario.username_duplicado_detalle", {"username": username.strip().lower()}
    if codigo == "celular_invalido" and getattr(exc, "clave", None):
        clave = exc.clave
        if i18n.clave_existe(clave):
            return clave, getattr(exc, "parametros", {})
    return MENSAJES_ERROR_USUARIO.get(codigo, "error.usuario.operacion_incompleta"), {}


def _mensaje_error_usuario(
    exc: ValueError, username: str | None = None, conjunto=None
) -> str:
    """Traduce un UsuarioInvalido por su código; nunca usa el texto de la excepción."""
    codigo = getattr(exc, "codigo", "")
    if codigo == "ubicacion_larga":
        return mensaje_ubicacion_larga(conjunto)
    if codigo == "residente_ubicacion":
        return mensaje_ubicacion_faltante(conjunto, contexto="residente")
    clave, parametros = _clave_error_usuario(exc, username)
    return i18n.t(clave, **parametros)


def _contactos_invitacion(
    celular: str | None, email: str | None, *, pais: str | None = None
) -> tuple[str | None, str | None]:
    """Normaliza el contacto de una cuenta por invitar; exige uno utilizable."""
    try:
        cel = normalizar_celular(celular, pais)
        em = normalizar_email(email)
    except ContactoInvalido as exc:
        raise HTTPException(400, str(exc)) from exc
    whatsapp = celular_para_whatsapp(cel, pais) if cel else None
    if cel and whatsapp is None:
        raise HTTPException(400, "error.api.celular_solo_movil_whatsapp")
    if not whatsapp and not em:
        raise HTTPException(400, "error.api.contacto_invitacion_requerido")
    return cel, em


def _crear_usuario(
    db: Session,
    *,
    nombres: str,
    apellidos: str,
    username: str,
    password: str,
    role: str,
    conjunto_id: int,
    tower: str | None = None,
    apartment: str | None = None,
    celular: str | None = None,
    email: str | None = None,
    creado_por: str = "sistema",
    active: bool = True,
    commit: bool = True,
    pais: str | None = None,
) -> User:
    """Crea un usuario validando todo; levanta UsuarioInvalido con el motivo."""
    username = validar_usuario(username)
    nombres = nombres.strip()
    apellidos = apellidos.strip()
    conjunto = db.get(Conjunto, conjunto_id)
    if conjunto is None:
        raise UsuarioInvalido("conjunto_invalido")
    tower, apartment = normalizar_ubicacion(conjunto, tower, apartment)
    if len(password) < 8:
        raise UsuarioInvalido("clave_corta")
    if not nombres or not apellidos:
        raise UsuarioInvalido("nombres_obligatorios")
    if len(nombres) > 120 or len(apellidos) > 120:
        raise UsuarioInvalido("nombres_largos")
    if len(tower or "") > 10 or len(apartment or "") > 10:
        raise UsuarioInvalido("ubicacion_larga")
    if role not in ROLES:
        raise UsuarioInvalido("rol_invalido")
    if role == "residente" and falta_ubicacion(conjunto, tower, apartment):
        raise UsuarioInvalido("residente_ubicacion")
    if db.query(User).filter(User.conjunto_id == conjunto_id, User.username == username).first():
        raise UsuarioInvalido("username_duplicado")
    if pais is None:
        pais = _pais_de_conjunto_id(db, conjunto_id)
    try:
        celular = normalizar_celular(celular, pais)
    except ContactoInvalido as exc:
        raise UsuarioInvalido("celular_invalido", clave=exc.clave, parametros=exc.parametros) from exc
    try:
        email = normalizar_email(email)
    except ContactoInvalido as exc:
        raise UsuarioInvalido("email_invalido") from exc
    user = User(
        username=username,
        password_hash=hash_password(password),
        nombres=nombres,
        apellidos=apellidos,
        role=role,
        conjunto_id=conjunto_id,
        tower=tower,
        apartment=apartment,
        celular=celular,
        email=email,
        active=active,
    )
    db.add(user)
    if commit:
        db.commit()
        db.refresh(user)
    else:
        db.flush()
    log.info("usuario_creado username=%s rol=%s por=%s", user.username, user.role, creado_por)
    return user


# --- Residente -------------------------------------------------------------


@router.post("/visits")
def create_visit(
    data: VisitIn,
    background: BackgroundTasks,
    user: User = Depends(require_api("residente")),
    db: Session = Depends(get_db),
):
    visitor_name, v_nombres, v_apellidos = resolver_nombre(
        data.visitor_nombres, data.visitor_apellidos, data.visitor_name
    )
    subject = data.subject.strip()
    if not visitor_name or not subject:
        raise HTTPException(400, "Nombre y asunto son obligatorios")
    if len(subject) > 120:
        raise HTTPException(400, "Asunto demasiado largo")
    visitor_role, visitor_role_otro = _rol_visitante(data.visitor_role, data.visitor_role_otro)
    if data.hours not in VALID_HOURS:
        raise HTTPException(400, "Vigencia no válida")
    if falta_ubicacion(user, user.tower, user.apartment):
        raise HTTPException(
            400,
            mensaje_ubicacion_faltante(user, contexto="cuenta"),
        )
    pais = _pais_de_usuario(user)
    visitor_celular = _celular_visitante(data.visitor_celular, pais=pais)
    visitor_email = normalizar_email(data.visitor_email)
    _exigir_contacto_visita(
        visitor_celular,
        visitor_email,
        pais=pais,
        visitor_role=visitor_role,
        permitir_sin_contacto_domiciliario=True,
    )
    try:
        foto_info = _procesar_foto_documento(data.id_foto_b64)
        # El residente normalmente solo conoce el número del visitante, no tiene
        # su documento físico: el número se guarda como referencia manual, sin
        # exigir código ni foto. Si aporta una foto o un código real, se valida.
        id_tipo, id_number, id_metodo, id_firma = _documento_de_visita(
            data,
            foto_info=foto_info,
            evidencia_obligatoria=False,
            pais=pais,
        )
    except DocumentoInvalido as exc:
        raise HTTPException(400, _detalle_documento(exc))

    visit = Visit(
        conjunto_id=exigir_conjunto(user),
        uuid=str(uuid4()),
        short_code=new_short_code(db),
        visitor_name=visitor_name,
        visitor_nombres=v_nombres,
        visitor_apellidos=v_apellidos,
        visitor_celular=visitor_celular,
        visitor_email=visitor_email,
        subject=subject,
        id_number=id_number,
        id_tipo=id_tipo,
        id_metodo=id_metodo,
        id_firma=id_firma,
        visitor_role=visitor_role,
        visitor_role_otro=visitor_role_otro,
        resident_id=user.id,
        # Conserva la torre histórica del residente para trazabilidad aunque
        # el conjunto ya no la capture; las vistas la muestran cuando existe.
        tower=normalizar_ubicacion_manual(user, user.tower, user.apartment)[0] or "",
        apartment=user.apartment,
        expires_at=utcnow() + timedelta(hours=data.hours),
    )
    db.add(visit)
    db.flush()
    if foto_info:
        _guardar_foto_documento(
            db,
            conjunto_id=visit.conjunto_id,
            entity_type="visita",
            entity_uuid=visit.uuid,
            foto_info=foto_info,
            uploaded_by=user,
        )
    db.commit()
    db.refresh(visit)
    aviso_email = _programar_aviso_visita(background, visit, user, db)

    token = sign_visit(visit.uuid)
    destino = texto_destino(user, visit.tower, visit.apartment)
    lineas = lineas_leyenda_visita(visit, user, destino=destino)
    codigo_uri, formato = imagen_codigo_pase(user, token, visit.short_code, lineas)
    return {
        "ok": True,
        "token": token,
        "formato_codigo": formato,
        "qr_data_uri": codigo_uri,
        "aviso": {"email": aviso_email},
        "tiene_email": bool(visit.visitor_email),
        "visit": visit_dict(visit, incluir_email=True),
    }


@router.get("/visits/mine")
def my_visits(user: User = Depends(require_api("residente")), db: Session = Depends(get_db)):
    visits = (
        db.query(Visit)
        .filter(Visit.conjunto_id == user.conjunto_id, Visit.resident_id == user.id)
        .order_by(Visit.id.desc())
        .limit(20)
        .all()
    )
    return {
        "ok": True,
        "visits": [visit_dict(v, incluir_email=True) for v in visits],
    }


@router.post("/visits/{visit_uuid}/cancel")
def cancel_visit(
    visit_uuid: str,
    user: User = Depends(require_api("residente")),
    db: Session = Depends(get_db),
):
    visit = db.query(Visit).filter(Visit.uuid == visit_uuid).first()
    if visit is None or visit.resident_id != user.id:
        raise HTTPException(404, "Visita no encontrada")
    if visit.status != "pendiente":
        raise HTTPException(400, "Solo se puede cancelar una visita pendiente")
    if estado_efectivo_visita(visit.status, visit.expires_at) == "vencida":
        raise HTTPException(400, "error.api.qr_expirado")
    visit.status = "cancelada"
    db.commit()
    return {"ok": True, "visit": visit_dict(visit, incluir_email=True)}


def _obtener_visita_pase_activo(
    db: Session,
    visit_uuid: str,
    user: User,
) -> Visit:
    """Valida acceso, estado y vigencia de una visita antes de emitir su pase."""
    visit = db.query(Visit).filter(Visit.uuid == visit_uuid).first()
    if visit is None or visit.conjunto_id != exigir_conjunto(user):
        raise HTTPException(404, "Visita no encontrada")
    if user.role == "residente" and visit.resident_id != user.id:
        raise HTTPException(404, "Visita no encontrada")
    estado = estado_efectivo_visita(visit.status, visit.expires_at)
    if estado == "vencida":
        raise HTTPException(400, "error.api.qr_expirado")
    if estado not in ("pendiente", "dentro"):
        raise HTTPException(400, "Este pase ya fue usado o cancelado")
    asignado = asegurar_codigo_visita(db, visit)
    if asignado:
        db.commit()
    return visit


@router.get("/visits/{visit_uuid}/pass")
def visit_pass(
    visit_uuid: str,
    user: User = Depends(require_api("residente", "guarda", "admin")),
    db: Session = Depends(get_db),
):
    """Vuelve a mostrar el pase (QR + código corto) de una visita pendiente o dentro.

    El residente solo las suyas; el guarda y administración, cualquier visita activa —
    para re-mostrar el pase cuando el visitante lo perdió. Una visita 'dentro'
    conserva el pase: el QR sirve para marcar la salida."""
    visit = _obtener_visita_pase_activo(db, visit_uuid, user)
    token = sign_visit(visit.uuid)
    destino = texto_destino(user, visit.tower, visit.apartment, mostrar_torre=True)
    lineas = lineas_leyenda_visita(visit, user, destino=destino)
    codigo_uri, formato = imagen_codigo_pase(user, token, visit.short_code, lineas)
    conjunto = db.get(Conjunto, visit.conjunto_id)
    return {
        "ok": True,
        "token": token,
        "formato_codigo": formato,
        "qr_data_uri": codigo_uri,
        "aviso": recordatorios.estado_aviso_visita(visit, conjunto, db=db),
        "tiene_email": bool(visit.visitor_email),
        "visit": visit_dict(
            visit, incluir_email=_puede_ver_email_visita(visit, user)
        ),
    }


@router.get("/visits/{visit_uuid}/pass/imagen")
def visit_pass_imagen(
    request: Request,
    visit_uuid: str,
    user: User = Depends(require_api("residente", "guarda", "admin")),
    db: Session = Depends(get_db),
):
    """Descarga el PNG del pase de visita como adjunto autenticado sin caché.

    La leyenda usa el idioma activo de la petición (`i18n.idioma_contexto()`,
    cookie `vie_idioma`), igual que `POST /api/visits` y `/pass`.
    """
    origen.exigir_origen(request, db, clave_error="error.origen_no_permitido")
    verificar_limite(request, "pase-visita-imagen", 40, 60)
    registrar_intento(request, "pase-visita-imagen")
    visit = _obtener_visita_pase_activo(db, visit_uuid, user)
    token = sign_visit(visit.uuid)
    destino = texto_destino(user, visit.tower, visit.apartment, mostrar_torre=True)
    lineas = lineas_leyenda_visita(
        visit,
        user,
        destino=destino,
        idioma=i18n.idioma_contexto(),
    )
    png_bytes, _formato = imagen_codigo_pase_bytes(user, token, visit.short_code, lineas)
    nombre = nombre_archivo_pase(visit.short_code)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{nombre}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "same-origin",
        },
    )


class ContactoVisitaIn(BaseModel):
    visitor_email: str | None = None
    visitor_celular: str | None = None


@router.patch("/visits/{visit_uuid}/contacto")
def actualizar_contacto_visita(
    visit_uuid: str,
    data: ContactoVisitaIn,
    user: User = Depends(require_api("residente")),
    db: Session = Depends(get_db),
):
    """El residente dueño corrige el correo o celular de una visita activa."""
    visit = db.query(Visit).filter(Visit.uuid == visit_uuid).first()
    if (
        visit is None
        or visit.conjunto_id != exigir_conjunto(user)
        or visit.resident_id != user.id
    ):
        raise HTTPException(404, "Visita no encontrada")
    estado = estado_efectivo_visita(visit.status, visit.expires_at)
    if estado == "vencida":
        raise HTTPException(400, "error.api.qr_expirado")
    if estado not in ("pendiente", "dentro"):
        raise HTTPException(400, "error.api.pase_usado_o_cancelado")
    pais = _pais_de_usuario(user)
    cambios: list[str] = []
    celular = visit.visitor_celular
    celular_conservado = True
    if "visitor_celular" in data.model_fields_set:
        celular = _celular_visitante(
            (data.visitor_celular or "").strip(), pais=pais
        )
        celular_conservado = False
        if (celular or "") != (visit.visitor_celular or ""):
            cambios.append(
                "celular actualizado" if celular else "celular eliminado"
            )
    email = visit.visitor_email
    if "visitor_email" in data.model_fields_set:
        email = normalizar_email(data.visitor_email)
        if (email or "") != (visit.visitor_email or ""):
            cambios.append("correo actualizado" if email else "correo eliminado")
    _exigir_contacto_visita(
        celular,
        email,
        conservar_celular=celular_conservado,
        pais=pais,
        visitor_role=visit.visitor_role,
        permitir_sin_contacto_domiciliario=True,
    )
    visit.visitor_celular = celular
    visit.visitor_email = email
    _registrar_edicion(db, "visita", visit.uuid, user, cambios)
    db.commit()
    db.refresh(visit)
    conjunto = db.get(Conjunto, visit.conjunto_id)
    return {
        "ok": True,
        "message": i18n.t("api.msg.visita_actualizada"),
        "visit": visit_dict(visit, incluir_email=True),
        "aviso": recordatorios.estado_aviso_visita(visit, conjunto, db=db),
        "tiene_email": bool(visit.visitor_email),
    }


@router.post("/visits/{visit_uuid}/enviar-correo")
def enviar_correo_visita(
    visit_uuid: str,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(require_api("residente", "guarda", "admin")),
    db: Session = Depends(get_db),
):
    """Reenvía el pase al correo guardado de una visita activa."""
    verificar_limite(request, "pase-visita-correo", 10, 600)
    registrar_intento(request, "pase-visita-correo")
    visit = db.query(Visit).filter(Visit.uuid == visit_uuid).first()
    if visit is None or visit.conjunto_id != exigir_conjunto(user):
        raise HTTPException(404, "Visita no encontrada")
    if user.role == "residente" and visit.resident_id != user.id:
        raise HTTPException(404, "Visita no encontrada")
    estado = estado_efectivo_visita(visit.status, visit.expires_at)
    if estado == "vencida":
        raise HTTPException(400, "error.api.qr_expirado")
    if estado not in ("pendiente", "dentro"):
        raise HTTPException(400, "error.api.pase_usado_o_cancelado")
    try:
        correo = normalizar_email(visit.visitor_email)
    except ContactoInvalido:
        correo = None
    if not correo:
        raise HTTPException(400, "error.api.correo_sin_destinatario")
    conjunto = db.get(Conjunto, visit.conjunto_id)
    estado = recordatorios.estado_correo(conjunto, email=correo, db=db)
    if estado != recordatorios.AVISO_PROGRAMADO:
        raise _error_canal_correo(estado)
    asignado = asegurar_codigo_visita(db, visit)
    if asignado:
        db.commit()
    espera = _reservar_cupo_correo(user, visit.conjunto_id, f"visita:{visit.id}")
    if espera is not None:
        raise HTTPException(
            429,
            "error.api.demasiados_intentos",
            headers={"Retry-After": str(max(1, espera))},
        )
    background.add_task(
        recordatorios.notificar_pase_visita,
        visit.id,
        idioma=_idioma_actor(user),
    )
    return {"ok": True, "aviso": {"email": recordatorios.AVISO_PROGRAMADO}}


# --- Guarda ---------------------------------------------------------------


class NinoIn(BaseModel):
    nombres: str
    apellidos: str
    edad: int | None = None


class InvitadoPiscinaIn(BaseModel):
    nombres: str
    apellidos: str
    padrino_id: int
    ninos: list[NinoIn] = []


class IngresoAdultoIn(BaseModel):
    resident_id: int


class IngresoNinoIn(BaseModel):
    acompanante_id: int
    ninos: list[NinoIn]


MAX_NINOS_PISCINA = 10


def _nombre_completo(nombres: str, apellidos: str, quien: str) -> str:
    """Nombres y apellidos por separado (como toda la app), unidos en el nombre
    completo que se guarda y muestra. Ambos campos son obligatorios."""
    nombres = (nombres or "").strip()
    apellidos = (apellidos or "").strip()
    if not nombres:
        raise HTTPException(400, i18n.t("error.api.nombres_quien_obligatorios", quien=quien))
    if not apellidos:
        raise HTTPException(400, i18n.t("error.api.apellidos_quien_obligatorios", quien=quien))
    if len(nombres) > 40 or len(apellidos) > 40:
        raise HTTPException(400, i18n.t("error.api.nombres_quien_largos", quien=quien))
    completo = f"{nombres} {apellidos}"
    if len(completo) > 80:
        raise HTTPException(400, i18n.t("error.api.nombre_completo_quien_largo", quien=quien))
    return completo


def _validar_ninos(ninos: list[NinoIn]) -> list[tuple[str, int | None]]:
    """Reglas compartidas por acompañante residente e invitado. Devuelve la lista
    limpia (nombre completo, edad) lista para registrar."""
    if len(ninos) > MAX_NINOS_PISCINA:
        raise HTTPException(400, i18n.t("error.api.max_ninos_piscina", maximo=MAX_NINOS_PISCINA))
    limpios = []
    for n in ninos:
        if n.edad is not None and not 0 <= n.edad <= 17:
            raise HTTPException(400, i18n.t("error.api.edad_nino_invalida"))
        limpios.append((_nombre_completo(n.nombres, n.apellidos, i18n.t("error.api.quien_nino")), n.edad))
    return limpios


def _residente_piscina(db: Session, resident_id: int, conjunto_id: int) -> User:
    """Un residente activo con torre y apartamento, del conjunto del guarda: el
    único que entra a la piscina. El candado FOR UPDATE serializa ingresos
    concurrentes del mismo residente (doble toque en el botón): el segundo
    espera, y al continuar ya ve los niños del primero."""
    residente = db.get(User, resident_id, with_for_update=True)
    if (
        residente is None
        or residente.role != "residente"
        or not residente.active
        or residente.conjunto_id != conjunto_id
    ):
        raise HTTPException(404, "Residente no encontrado")
    if falta_ubicacion(residente, residente.tower, residente.apartment):
        raise HTTPException(
            400,
            mensaje_ubicacion_faltante(residente, contexto="residente_registrado"),
        )
    return residente


def _abierta_adulto(db: Session, resident_id: int, conjunto_id: int):
    """Fila 'dentro' del adulto residente (para no duplicar ni perder el vínculo).
    Solo filas adulto: el invitado del residente no es el residente dentro."""
    return (
        db.query(PoolAccess)
        .filter(
            PoolAccess.conjunto_id == conjunto_id,
            PoolAccess.resident_id == resident_id,
            PoolAccess.persona_tipo == "adulto",
            PoolAccess.exit_at.is_(None),
        )
        .first()
    )


def _fila_adulto(db: Session, residente: User, guard: User) -> PoolAccess:
    """Reutiliza la entrada abierta del adulto o la crea (una sola acción, sin duplicados)."""
    cid = exigir_conjunto(guard)
    fila = _abierta_adulto(db, residente.id, cid)
    if fila is None:
        fila = PoolAccess(
            conjunto_id=cid,
            persona_tipo="adulto",
            resident_id=residente.id,
            tower=normalizar_ubicacion_manual(guard, residente.tower, residente.apartment)[0],
            apartment=residente.apartment,
            entry_guard_id=guard.id,
        )
        db.add(fila)
        db.flush()
    return fila


def _bloquear_escritura_piscina(db: Session) -> None:
    """Serializa los ingresos y salidas del área cuando el motor no tiene `FOR UPDATE`.

    En PostgreSQL el bloqueo lo toma `_residente_piscina` (y la cabecera en la
    salida). En SQLite `FOR UPDATE` no bloquea: abrir con `BEGIN IMMEDIATE`
    toma el bloqueo de escritura antes de leer, de modo que un ingreso y una
    salida simultáneos no se intercalan.
    """
    if db.get_bind().dialect.name != "sqlite":
        return
    conexion = db.connection()
    dbapi = getattr(conexion.connection, "dbapi_connection", None)
    if dbapi is not None and getattr(dbapi, "in_transaction", False):
        db.rollback()
    db.execute(text("BEGIN IMMEDIATE"))


def _bloquear_residente_piscina(db: Session, resident_id: int | None) -> None:
    """Toma `FOR UPDATE` sobre el residente antes de la cabecera del grupo.

    `ingreso-nino` bloquea primero al residente; la salida usa el mismo orden
    para que ambos se esperen entre sí sin deadlock. Si la fila es histórica y
    no tiene residente, la salida solo bloquea la cabecera.
    """
    if resident_id is None or db.get_bind().dialect.name == "sqlite":
        return
    db.query(User.id).filter(User.id == resident_id).with_for_update().first()


def _bloquear_salida_piscina(db: Session, fila: PoolAccess) -> PoolAccess | None:
    """Bloquea el grupo y relee la cabecera dentro del bloqueo.

    En PostgreSQL bloquea al residente y después la fila cabecera; en SQLite
    `BEGIN IMMEDIATE` serializa la transacción completa. La relectura con
    `populate_existing` ve el cierre que otra petición confirmó mientras esta
    esperaba.
    """
    if db.get_bind().dialect.name != "sqlite":
        _bloquear_residente_piscina(db, fila.resident_id)
    return (
        db.query(PoolAccess)
        .filter(PoolAccess.id == fila.id, PoolAccess.conjunto_id == fila.conjunto_id)
        .populate_existing()
        .with_for_update()
        .first()
    )


@router.post("/piscina/ingreso")
def ingreso_piscina_adulto(
    data: IngresoAdultoIn,
    guard: User = Depends(require_api("piscina", "admin")),
    db: Session = Depends(get_db),
):
    """Entrada de un adulto residente a la piscina."""
    _bloquear_escritura_piscina(db)
    cid = exigir_conjunto(guard)
    residente = _residente_piscina(db, data.resident_id, cid)
    if _abierta_adulto(db, residente.id, cid):
        raise HTTPException(400, i18n.t("error.api.piscina_ya_dentro", nombre=residente.nombre_completo))
    fila = _fila_adulto(db, residente, guard)
    db.commit()
    log.info("piscina_ingreso adulto=%s por=%s", residente.username, guard.username)
    return {"ok": True, "message": i18n.t("api.msg.piscina_adulto_entro", nombre=residente.nombre_completo)}


@router.post("/piscina/ingreso-nino")
def ingreso_piscina_nino(
    data: IngresoNinoIn,
    guard: User = Depends(require_api("piscina", "admin")),
    db: Session = Depends(get_db),
):
    """Entrada de niño(s) con su acompañante residente: una sola acción registra
    al adulto y a los niños vinculados. El niño ni entra ni sale solo."""
    _bloquear_escritura_piscina(db)
    cid = exigir_conjunto(guard)
    acompanante = _residente_piscina(db, data.acompanante_id, cid)
    limpios = _validar_ninos(data.ninos)
    if not limpios:
        raise HTTPException(400, "Registra al menos un niño con su acompañante")

    fila_adulto = _fila_adulto(db, acompanante, guard)
    dentro = {
        n.lower()
        for (n,) in db.query(PoolAccess.menor_nombre)
        .filter(PoolAccess.acompanante_acceso_id == fila_adulto.id, PoolAccess.exit_at.is_(None))
        .all()
        if n
    }
    creados, repetidos, vistos = [], [], set()
    for nombre, edad in limpios:
        clave = nombre.lower()
        if clave in dentro or clave in vistos:
            repetidos.append(nombre)
            continue
        vistos.add(clave)
        fila = PoolAccess(
            conjunto_id=cid,
            persona_tipo="nino",
            resident_id=acompanante.id,
            acompanante_acceso_id=fila_adulto.id,
            menor_nombre=nombre,
            menor_edad=edad,
            tower=normalizar_ubicacion_manual(guard, acompanante.tower, acompanante.apartment)[0],
            apartment=acompanante.apartment,
            entry_guard_id=guard.id,
        )
        db.add(fila)
        creados.append(nombre)
    if not creados:
        db.rollback()
        raise HTTPException(400, i18n.t("error.api.ninos_ya_en_piscina", nombres=", ".join(repetidos)))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, i18n.t("error.api.nino_ya_en_piscina"))
    log.info("piscina_ingreso ninos=%s con=%s por=%s", ",".join(creados), acompanante.username, guard.username)
    message = i18n.t("api.msg.piscina_ninos_entro", nombres=", ".join(creados), acompanante=acompanante.nombre_completo)
    if repetidos:
        message += i18n.t("api.msg.piscina_ya_estaban", nombres=", ".join(repetidos))
    return {"ok": True, "message": message}


@router.post("/piscina/ingreso-invitado")
def ingreso_piscina_invitado(
    data: InvitadoPiscinaIn,
    guard: User = Depends(require_api("piscina", "admin")),
    db: Session = Depends(get_db),
):
    """Entrada de un invitado adulto (con nombre) ligado a un residente padrino,
    opcionalmente con sus niños (que quedan ligados a su fila)."""
    _bloquear_escritura_piscina(db)
    cid = exigir_conjunto(guard)
    padrino = _residente_piscina(db, data.padrino_id, cid)
    nombre = _nombre_completo(data.nombres, data.apellidos, i18n.t("error.api.quien_invitado"))
    existente = (
        db.query(PoolAccess)
        .filter(
            PoolAccess.conjunto_id == cid,
            PoolAccess.persona_tipo == "invitado",
            PoolAccess.exit_at.is_(None),
            # El comparador HMAC normaliza mayúsculas, tildes y espacios, por
            # lo que sigue detectando al mismo invitado aunque cambie la captura.
            PoolAccess.invitado_nombre == nombre,
        )
        .first()
    )
    if existente:
        raise HTTPException(400, i18n.t("error.api.piscina_ya_dentro", nombre=nombre))
    limpios = _validar_ninos(data.ninos)

    fila_inv = PoolAccess(
        conjunto_id=cid,
        persona_tipo="invitado",
        resident_id=padrino.id,
        invitado_nombre=nombre,
        tower=normalizar_ubicacion_manual(guard, padrino.tower, padrino.apartment)[0],
        apartment=padrino.apartment,
        entry_guard_id=guard.id,
    )
    db.add(fila_inv)
    db.flush()
    creados = [nombre]
    vistos_inv = {pii.normalizar_para_hmac("nombre", nombre)}
    for nino_nombre, nino_edad in limpios:
        clave = pii.normalizar_para_hmac("nombre", nino_nombre)
        if clave in vistos_inv:
            continue
        vistos_inv.add(clave)
        db.add(
            PoolAccess(
                conjunto_id=cid,
                persona_tipo="nino",
                resident_id=padrino.id,
                acompanante_acceso_id=fila_inv.id,
                menor_nombre=nino_nombre,
                menor_edad=nino_edad,
                tower=normalizar_ubicacion_manual(guard, padrino.tower, padrino.apartment)[0],
                apartment=padrino.apartment,
                entry_guard_id=guard.id,
            )
        )
        creados.append(nino_nombre)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, i18n.t("error.api.piscina_ya_dentro", nombre=nombre))
    log.info("piscina_ingreso invitado=%s padrino=%s por=%s", nombre, padrino.username, guard.username)
    return {
        "ok": True,
        "message": i18n.t(
            "api.msg.piscina_invitado_entro",
            nombre=nombre,
            padrino=padrino.nombre_completo,
        ),
    }


@router.post("/piscina/salida/{fila_id}")
def salida_piscina(
    fila_id: int,
    guard: User = Depends(require_api("piscina", "admin")),
    db: Session = Depends(get_db),
):
    """Salida de la piscina. El niño nunca sale solo: la salida del acompañante
    cierra al grupo (adulto + sus niños) en un solo registro.

    La salida se serializa con la cabecera y el residente: dos salidas del
    mismo grupo no se pisan y un ingreso de niños simultáneo no deja un niño
    abierto bajo una cabecera cerrada. La segunda salida de un grupo ya cerrado
    recibe 404, igual que una salida sobre una fila que ya estaba fuera."""
    _bloquear_escritura_piscina(db)
    conjunto_id = exigir_conjunto(guard)
    fila = (
        db.query(PoolAccess)
        .filter(PoolAccess.id == fila_id, PoolAccess.conjunto_id == conjunto_id)
        .first()
    )
    if fila is None or fila.exit_at is not None:
        raise HTTPException(404, "Registro no encontrado o ya fuera de la piscina")

    fila = _bloquear_salida_piscina(db, fila)
    if fila is None or fila.exit_at is not None:
        raise HTTPException(404, "Registro no encontrado o ya fuera de la piscina")
    if fila.persona_tipo == "nino":
        raise HTTPException(400, "Un menor solo sale con su acompañante: usa su salida en grupo")

    ahora = utcnow()
    grupo = [fila]
    if fila.persona_tipo in ("adulto", "invitado"):
        ninos = (
            db.query(PoolAccess)
            .filter(PoolAccess.acompanante_acceso_id == fila.id, PoolAccess.exit_at.is_(None))
            .with_for_update()
            .all()
        )
        grupo.extend(ninos)

    nombres = []
    for f in grupo:
        f.exit_at = ahora
        f.exit_guard_id = guard.id
        nombres.append(_nombre_pool(db, f))
    db.commit()
    mensaje = (
        i18n.t("api.msg.piscina_salio_grupo", nombres=", ".join(nombres))
        if len(nombres) > 1
        else i18n.t("api.msg.piscina_salio", nombre=nombres[0])
    )
    log.info("piscina_salida grupo=%s por=%s", ",".join(nombres), guard.username)
    return {"ok": True, "message": mensaje, "salidos": nombres}


def _nombre_pool(db: Session, f: PoolAccess) -> str:
    if f.persona_tipo == "nino":
        return f.menor_nombre or i18n.t("piscina.nino_generico")
    if f.persona_tipo == "invitado":
        return f.invitado_nombre or i18n.t("piscina.invitado_generico")
    residente = (
        db.query(User).filter(User.id == f.resident_id, User.conjunto_id == f.conjunto_id).first()
    )
    if residente is None:
        # Dato huérfano (residente de otro conjunto o fila vieja sin migrar): se
        # etiqueta genérico, pero queda en el log para no degradar en silencio.
        log.warning("piscina_residente_huerfano fila=%s", f.id)
        return "residente"
    return residente.nombre_completo


@router.post("/scan")
def scan(
    request: Request,
    data: ScanIn,
    guard: User = Depends(require_api("guarda")),
    db: Session = Depends(get_db),
):
    verificar_limite(request, "scan", 120, 600)
    registrar_intento(request, "scan")
    if data.action not in ("entrada", "salida"):
        raise HTTPException(400, "Acción no válida")

    if data.code:
        codigo, timestamp = separar_codigo_barras(data.code)
        if codigo is None:
            raise HTTPException(400, "Código de barras inválido o vencido")
        visit = (
            db.query(Visit)
            .filter(Visit.short_code == codigo, Visit.conjunto_id == exigir_conjunto(guard))
            .first()
        )
        if visit is None:
            raise HTTPException(400, "Código corto no válido")
        if not timestamp_codigo_valido(timestamp, visit.created_at):
            raise HTTPException(400, "Código de barras inválido o vencido")
    else:
        if not data.token:
            raise HTTPException(400, "Falta el código o el QR")
        token = decode_visit_token(data.token)
        if token is None:
            raise HTTPException(400, "QR inválido o alterado")
        visit = (
            db.query(Visit)
            .filter(Visit.uuid == token.uuid, Visit.conjunto_id == exigir_conjunto(guard))
            .first()
        )
        if visit is None:
            raise HTTPException(400, "QR inválido o alterado")
        if not _token_de_visita_vigente(token, visit):
            raise HTTPException(400, "QR inválido o fuera de vigencia")

    return _procesar_visita(db, guard, visit, data.action)


def _procesar_visita(db: Session, guard: User, visit: Visit, action: str) -> dict:
    """Transiciones de estado de la visita: entrada y salida opcional."""
    now = utcnow()
    if visit.status == "pendiente":
        if now >= visit.expires_at:
            raise HTTPException(400, "error.api.qr_expirado")
        if action != "entrada":
            raise HTTPException(400, "El visitante aún no ha ingresado")
        visit.status = "dentro"
        visit.entry_at = now
        visit.entry_guard_id = guard.id
        db.commit()
        return {
            "ok": True,
            "message": i18n.t("api.msg.entrada_registrada"),
            "visit": visit_dict(
                visit, incluir_email=_puede_ver_email_visita(visit, guard)
            ),
        }

    if visit.status == "dentro":
        if action != "salida":
            raise HTTPException(400, "El visitante ya ingresó; usa el modo salida")
        visit.status = "finalizada"
        visit.exit_at = now
        visit.exit_guard_id = guard.id
        db.commit()
        duration = format_duration(visit.exit_at - visit.entry_at) if visit.entry_at else "—"
        return {
            "ok": True,
            "message": i18n.t("api.msg.salida_registrada", duracion=duration),
            "visit": visit_dict(
                visit, incluir_email=_puede_ver_email_visita(visit, guard)
            ),
        }

    if visit.status == "finalizada":
        raise HTTPException(400, i18n.t("error.api.visita_finalizada"))
    raise HTTPException(400, i18n.t("error.api.visita_cancelada"))


@router.post("/scan/qr")
def escanear_qr(
    request: Request,
    data: ScanIn,
    guard: User = Depends(require_api("guarda")),
    db: Session = Depends(get_db),
):
    """Un solo punto para la cámara: resuelve QR firmado o código de barras."""
    verificar_limite(request, "scan", 120, 600)
    registrar_intento(request, "scan")
    cid = exigir_conjunto(guard)
    if data.code and data.code.strip():
        codigo, timestamp = separar_codigo_barras(data.code)
        if codigo is None:
            raise HTTPException(400, "Código de barras inválido o vencido")
        visit = (
            db.query(Visit)
            .filter(Visit.short_code == codigo, Visit.conjunto_id == cid)
            .first()
        )
        pkg = (
            db.query(Package)
            .filter(Package.short_code == codigo, Package.conjunto_id == cid)
            .first()
        )
        if visit is not None and pkg is not None:
            raise HTTPException(400, "Código ambiguo: usa el QR firmado o el código de tu registro")
        if visit is not None:
            if not timestamp_codigo_valido(timestamp, visit.created_at):
                raise HTTPException(400, "Código de barras inválido o vencido")
            if data.action not in ("entrada", "salida"):
                raise HTTPException(400, "Acción no válida")
            return {**_procesar_visita(db, guard, visit, data.action), "tipo": "visita"}
        if pkg is None:
            raise HTTPException(400, "Código no válido")
        if not timestamp_codigo_valido(timestamp, pkg.created_at):
            raise HTTPException(400, "Código de barras inválido o vencido")
        if pkg.status != "en_porteria":
            raise HTTPException(400, "Este paquete ya fue entregado o cancelado")
        return _respuesta_paquete_escaneo(db, pkg, guard)
    if not data.token:
        raise HTTPException(400, "Falta el QR")
    visit_token = decode_visit_token(data.token)
    if visit_token is not None:
        visit = (
            db.query(Visit)
            .filter(Visit.uuid == visit_token.uuid, Visit.conjunto_id == cid)
            .first()
        )
        if visit is not None:
            if data.action not in ("entrada", "salida"):
                raise HTTPException(400, "Acción no válida")
            if not _token_de_visita_vigente(visit_token, visit):
                raise HTTPException(400, "QR de visita fuera de vigencia")
            return {**_procesar_visita(db, guard, visit, data.action), "tipo": "visita"}

    pkg_token = decode_package_token(data.token)
    if pkg_token is not None:
        pkg = (
            db.query(Package)
            .filter(Package.uuid == pkg_token.uuid, Package.conjunto_id == cid)
            .first()
        )
        if pkg is None:
            raise HTTPException(400, "QR inválido o alterado")
        if not token_within_validity(pkg_token, since=pkg.created_at):
            raise HTTPException(400, "QR de paquete fuera de vigencia")
        if pkg.status != "en_porteria":
            raise HTTPException(400, "Este paquete ya fue entregado o cancelado")
        return _respuesta_paquete_escaneo(db, pkg, guard)

    raise HTTPException(400, "QR inválido o alterado")


def _respuesta_paquete_escaneo(
    db: Session, pkg: Package, guard: User | None = None
) -> dict:
    if pkg.tercero:
        # el QR del tercero abre el reclamo con cédula: la foto ayuda a cotejar
        return {
            "tipo": "paquete",
            "ok": True,
            "package": package_dict(
                pkg,
                include_photo=True,
                incluir_email_tercero=(
                    _puede_ver_email_paquete(pkg, guard)
                    if guard is not None
                    else False
                ),
            ),
        }
    cid = pkg.conjunto_id
    residente = (
        db.query(User)
        .filter(User.id == pkg.resident_id, User.conjunto_id == cid)
        .first()
    )
    if residente is None:
        log.warning("paquete_residente_huerfano uuid=%s conjunto=%s", pkg.uuid, cid)
        raise HTTPException(404, "Paquete no encontrado")
    return {
        "tipo": "paquete",
        "ok": True,
        "package": package_dict(pkg, include_photo=True),
        "residente": {
            "nombre": residente.nombre_completo,
            "tower": residente.tower,
            "apartment": residente.apartment,
        },
    }


@router.post("/visits/manual")
def manual_entry(
    data: ManualIn,
    background: BackgroundTasks,
    guard: User = Depends(require_api("guarda")),
    db: Session = Depends(get_db),
):
    visitor_name, v_nombres, v_apellidos = resolver_nombre(
        data.visitor_nombres, data.visitor_apellidos, data.visitor_name
    )
    subject = data.subject.strip()
    cfg = configuracion_ubicacion(guard)
    tower, apartment = normalizar_ubicacion_manual(guard, data.tower, data.apartment)
    if not cfg["usa_torre"]:
        # Visit.tower es NOT NULL: la cadena vacía representa «sin torre».
        tower = tower or ""
    falta_destino = falta_ubicacion(guard, tower, apartment)
    if not visitor_name or not subject or falta_destino:
        if cfg["usa_torre"]:
            mensaje = (
                f"Nombre, asunto, {cfg['etiqueta_torre'].lower()} y "
                f"{cfg['etiqueta_apartamento'].lower()} son obligatorios"
            )
        else:
            mensaje = f"Nombre, asunto y {cfg['etiqueta_apartamento'].lower()} son obligatorios"
        raise HTTPException(400, mensaje)
    if len(subject) > 120 or len(tower or "") > 10 or len(apartment or "") > 10:
        raise HTTPException(400, "Campo demasiado largo")
    visitor_role, visitor_role_otro = _rol_visitante(data.visitor_role, data.visitor_role_otro)
    pais = _pais_de_usuario(guard)
    visitor_celular = _celular_visitante(data.visitor_celular, pais=pais)
    visitor_email = normalizar_email(data.visitor_email)
    _exigir_contacto_visita(visitor_celular, visitor_email, pais=pais)
    try:
        foto_info = _procesar_foto_documento(data.id_foto_b64)
        id_tipo, id_number, id_metodo, id_firma = _documento_de_visita(
            data, foto_info=foto_info, evidencia_obligatoria=True, pais=pais
        )
    except DocumentoInvalido as exc:
        raise HTTPException(400, _detalle_documento(exc))

    visit = Visit(
        conjunto_id=exigir_conjunto(guard),
        uuid=str(uuid4()),
        short_code=new_short_code(db),
        visitor_name=visitor_name,
        visitor_nombres=v_nombres,
        visitor_apellidos=v_apellidos,
        visitor_celular=visitor_celular,
        visitor_email=visitor_email,
        subject=subject,
        id_number=id_number,
        id_tipo=id_tipo,
        id_metodo=id_metodo,
        id_firma=id_firma,
        visitor_role=visitor_role,
        visitor_role_otro=visitor_role_otro,
        resident_id=guard.id,
        tower=tower,
        apartment=apartment,
        status="dentro",
        manual=True,
        expires_at=utcnow() + timedelta(hours=HORAS_VISITA_MANUAL),
        entry_at=utcnow(),
        entry_guard_id=guard.id,
    )
    db.add(visit)
    db.flush()
    if foto_info:
        _guardar_foto_documento(
            db,
            conjunto_id=visit.conjunto_id,
            entity_type="visita",
            entity_uuid=visit.uuid,
            foto_info=foto_info,
            uploaded_by=guard,
        )
    db.commit()
    db.refresh(visit)
    aviso_email = _programar_aviso_visita(
        background,
        visit,
        guard,
        db,
        idioma=i18n.idioma_de_destinatario(guard.idioma, None),
    )
    token = sign_visit(visit.uuid)
    destino = texto_destino(guard, visit.tower, visit.apartment)
    lineas = lineas_leyenda_visita(visit, guard, destino=destino)
    codigo_uri, formato = imagen_codigo_pase(guard, token, visit.short_code, lineas)
    return {
        "ok": True,
        "message": i18n.t("api.msg.entrada_manual_registrada"),
        "token": token,
        "formato_codigo": formato,
        "qr_data_uri": codigo_uri,
        "aviso": {"email": aviso_email},
        "tiene_email": bool(visit.visitor_email),
        "visit": visit_dict(
            visit, incluir_email=_puede_ver_email_visita(visit, guard)
        ),
    }


# --- Administración --------------------------------------------------------


@router.post("/users")
async def create_user(
    data: UserIn,
    request: Request,
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """Toda alta individual nace pendiente y recibe una invitación de un solo uso."""
    conjunto_id = exigir_conjunto(admin)
    # La validación de contacto y documento usa el país del conjunto destino,
    # la misma convención que crear_admin en plataforma.
    pais = _pais_de_conjunto_id(db, conjunto_id)
    celular, email = _contactos_invitacion(data.celular, data.email, pais=pais)
    def _crear_en_hilo() -> tuple[User, str]:
        try:
            suscripciones.verificar_cupo_usuarios(db, conjunto_id)
        except suscripciones.SuscripcionInvalida as exc:
            raise HTTPException(
                400, i18n.tr(request, exc.clave, **exc.parametros)
            ) from exc
        try:
            nuevo = _crear_usuario(
                db,
                nombres=data.nombres,
                apellidos=data.apellidos,
                username=data.username,
                password=secrets.token_urlsafe(32),
                role=data.role,
                conjunto_id=conjunto_id,
                tower=data.tower,
                apartment=data.apartment,
                celular=celular,
                email=email,
                creado_por=admin.username,
                active=False,
                commit=False,
                pais=pais,
            )
            try:
                tok = invitaciones.nueva_invitacion(db, nuevo)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            db.commit()
            db.refresh(nuevo)
            return nuevo, tok
        except HTTPException:
            db.rollback()
            raise
        except ValueError as exc:
            db.rollback()
            raise HTTPException(
                400, _mensaje_error_usuario(exc, data.username, admin)
            ) from exc
        except Exception:
            db.rollback()
            raise

    user, token = await run_in_threadpool(_crear_en_hilo)
    resultado = await invitaciones.enviar_invitacion(
        db, user, token, base_peticion=str(request.base_url)
    )
    log.info(
        "usuario_invitado username=%s rol=%s por=%s envio=%s",
        user.username,
        user.role,
        admin.username,
        resultado["envio"]["estado"],
    )
    return {"ok": True, **resultado}


@router.patch("/perfil")
def actualizar_perfil(
    data: PerfilIn,
    user: User = Depends(
        require_api(
            "residente",
            "guarda",
            "admin",
            "piscina",
            ROLE_SUPERADMIN,
            permitir_vencida=True,
            permitir_sin_conjunto=True,
        )
    ),
    db: Session = Depends(get_db),
):
    """Cada quien actualiza su propio celular y correo (opcionales). Un campo
    ausente no se toca; `null` o `""` lo borra. En `formato_codigo`, solo
    administración puede enviarlo, el valor se guarda en el conjunto y `null`,
    `""` o solo espacios restablece el valor por defecto (`barras`). El resto de sus datos
    (nombres, torre, apto) solo los cambia administración."""
    formato_solicitado = None
    activo = conjunto_activo(user)
    if "formato_codigo" in data.model_fields_set:
        # Se valida antes de tocar celular o correo: un rechazo no debe dejar
        # cambios a medias en la sesión.
        if not es_admin_conjunto(user):
            raise HTTPException(403, "error.api.formato_solo_admin")
        formato_solicitado = str(data.formato_codigo or "").strip().lower() or FORMATO_DEFECTO
        if not formato_codigo_valido(formato_solicitado):
            raise HTTPException(400, "error.api.formato_codigo_invalido")
        if activo is None:
            raise HTTPException(403, "error.api.cuenta_sin_conjunto_activo")
    conjunto = activo if formato_solicitado is not None else None
    cambios = []
    pais = _pais_de_usuario(user)
    nuevo_celular = None
    if "celular" in data.model_fields_set:
        # Si la persona guarda sin cambiar el número, un valor histórico se
        # conserva sin revalidarlo; si lo cambia, se valida con el país actual.
        coincide, conservado = _conservar_si_igual(data.celular, user.celular)
        nuevo_celular = conservado if coincide else None
        if not coincide:
            try:
                nuevo_celular = normalizar_celular(data.celular, pais)
            except ContactoInvalido as exc:
                raise HTTPException(400, str(exc)) from exc
    nuevo_email = None
    if "email" in data.model_fields_set:
        coincide_email, conservado_email = _conservar_si_igual(data.email, user.email)
        if coincide_email:
            nuevo_email = conservado_email
        else:
            try:
                nuevo_email = normalizar_email(data.email)
            except ContactoInvalido as exc:
                raise HTTPException(400, str(exc)) from exc
    if "celular" in data.model_fields_set:
        if (user.celular or "") != (nuevo_celular or ""):
            cambios.append(f"celular: '{user.celular or ''}' → '{nuevo_celular or ''}'")
        user.celular = nuevo_celular
    if "email" in data.model_fields_set:
        if (user.email or "") != (nuevo_email or ""):
            cambios.append(f"email: '{user.email or ''}' → '{nuevo_email or ''}'")
        user.email = nuevo_email
    cambios_formato = []
    if formato_solicitado is not None:
        anterior = formato_efectivo(conjunto)
        if anterior != formato_solicitado:
            cambios_formato.append(f"formato_codigo: '{anterior}' → '{formato_solicitado}'")
        conjunto.formato_codigo = formato_solicitado
    if cambios:
        _registrar_edicion(db, "usuario", user.username, user, cambios)
    if cambios_formato:
        _registrar_edicion(
            db,
            "conjunto",
            str(conjunto.id),
            user,
            cambios_formato,
            conjunto_id=conjunto.id,
        )
    db.commit()
    return {
        "ok": True,
        "celular": user.celular,
        "email": user.email,
        "formato_codigo": formato_efectivo(user),
    }


class EditarCuentaIn(BaseModel):
    nombres: str
    apellidos: str
    celular: str | None = None  # opcional
    email: str | None = None  # opcional: avisos de paquetes
    tower: str | None = None
    apartment: str | None = None


@router.patch("/users/{user_id}/editar")
def editar_cuenta(
    user_id: int,
    data: EditarCuentaIn,
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """Administración corrige una cuenta: nombres, apellidos, celular, correo, torre y apartamento.

    El usuario y el rol no se tocan (son la identidad); la clave y el estado tienen
    sus propios controles. Toda edición queda en el control de ediciones."""
    user = usuario_conjunto(db, user_id, admin)

    nombres = data.nombres.strip()
    apellidos = data.apellidos.strip()
    if not nombres or not apellidos:
        raise HTTPException(400, "Nombres y apellidos son obligatorios")
    if len(nombres) > 80 or len(apellidos) > 80:
        raise HTTPException(400, "Nombres o apellidos demasiado largos")
    cfg = configuracion_ubicacion(admin)
    tower, apartment = normalizar_ubicacion(admin, data.tower, data.apartment)
    if not cfg["usa_torre"]:
        # Con torre desactivada el campo no se muestra; conserva la torre que
        # el registro ya tenía para no perder su historial.
        tower = user.tower
    if (cfg["usa_torre"] and len(tower or "") > 10) or len(apartment or "") > 10:
        raise HTTPException(400, mensaje_ubicacion_larga(admin))
    falta_destino = falta_ubicacion(admin, tower, apartment)
    if user.role == "residente" and falta_destino:
        raise HTTPException(
            400,
            mensaje_ubicacion_faltante(admin, contexto="residente"),
        )
    pais = _pais_de_conjunto_id(db, user.conjunto_id)
    # PATCH: si `celular` no viene en el cuerpo se conserva; si viene (aunque
    # sea null o vacío) se valida/borra. Un valor histórico solo se conserva
    # cuando el input coincide exactamente con el guardado.
    if "celular" in data.model_fields_set:
        coincide, conservado = _conservar_si_igual(data.celular, user.celular)
        celular = conservado
        if not coincide:
            try:
                celular = normalizar_celular(data.celular, pais)
            except ContactoInvalido as exc:
                raise HTTPException(400, str(exc)) from exc
    else:
        celular = user.celular
    if "email" in data.model_fields_set:
        coincide_email, conservado_email = _conservar_si_igual(data.email, user.email)
        if coincide_email:
            email = conservado_email
        else:
            try:
                email = normalizar_email(data.email)
            except ContactoInvalido as exc:
                raise HTTPException(400, str(exc)) from exc
    else:
        email = user.email

    cambios = []
    pares = (
        ("nombres", user.nombres, nombres),
        ("apellidos", user.apellidos, apellidos),
        ("celular", user.celular, celular),
        ("email", user.email, email),
        ("torre", user.tower, tower),
        ("apto", user.apartment, apartment),
    )
    for etiqueta, antes, despues in pares:
        if (antes or "") != (despues or ""):
            cambios.append(f"{etiqueta}: '{antes or ''}' → '{despues or ''}'")

    user.nombres = nombres
    user.apellidos = apellidos
    user.celular = celular
    user.email = email
    user.tower = tower
    user.apartment = apartment
    _registrar_edicion(db, "usuario", user.username, admin, cambios)
    db.commit()
    log.info("cuenta_editada username=%s por=%s campos=%s", user.username, admin.username, len(cambios))
    return {"ok": True, "message": i18n.t("api.msg.cuenta_actualizada")}


@router.post("/users/csv")
async def import_users_csv(
    request: Request,
    file: UploadFile = File(...),
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """CSV con encabezado: nombres,apellidos,usuario,clave,rol,torre,apartamento
    (celular opcional y email opcional después de celular)."""
    raw = await file.read()
    if len(raw) > 2_000_000:
        raise HTTPException(400, "El CSV no puede superar 2 MB")
    try:
        texto = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = raw.decode("cp1252", errors="replace")
    filas = list(csv.reader(io.StringIO(texto)))
    if not filas:
        raise HTTPException(400, "El CSV está vacío")
    esperado = ["nombres", "apellidos", "usuario", "clave", "rol", "torre", "apartamento"]
    encabezado = [c.strip().lower() for c in filas[0]]
    validos = (esperado, esperado + ["celular"], esperado + ["celular", "email"])
    if encabezado not in validos:
        raise HTTPException(
            400,
            i18n.tr(
                request,
                "error.api.csv_encabezado_invalido",
                fila=",".join(esperado),
            ),
        )
    con_celular = len(encabezado) >= 8
    con_email = len(encabezado) == 9
    filas_datos = [
        (num, fila)
        for num, fila in enumerate(filas[1:], start=2)
        if any(c.strip() for c in fila)
    ]
    if len(filas_datos) > CSV_USUARIOS_MAX_FILAS:
        raise HTTPException(
            400,
            f"El CSV no puede superar {CSV_USUARIOS_MAX_FILAS} filas por importación",
        )
    conjunto_id = exigir_conjunto(admin)

    def _procesar_csv() -> dict:
        pais = _pais_de_conjunto_id(db, conjunto_id)
        limite_cuentas = suscripciones.limite_efectivo_conjunto(db, conjunto_id)
        actuales = suscripciones.contar_usuarios_conjunto(db, conjunto_id)
        disponibles = max(0, limite_cuentas - actuales)
        if disponibles <= 0:
            raise HTTPException(
                400,
                i18n.tr(
                    request,
                    "suscripcion.error.limite_usuarios",
                    limite=limite_cuentas,
                ),
            )

        creados, errores, omitidas = 0, [], 0
        for idx, (num, fila) in enumerate(filas_datos):
            if len(fila) < 7:
                errores.append(f"línea {num}: faltan columnas")
                continue
            nombres, apellidos, username, clave, rol, torre, apto = (
                c.strip() for c in fila[:7]
            )
            celular = fila[7].strip() if con_celular and len(fila) > 7 else None
            email = fila[8].strip() if con_email and len(fila) > 8 else None
            # Se revalida con lock por fila para que importaciones concurrentes no
            # superen el cupo calculado antes de entrar al bucle.
            try:
                suscripciones.verificar_cupo_usuarios(db, conjunto_id)
            except suscripciones.SuscripcionInvalida as exc:
                errores.append(
                    f"línea {num}: " + i18n.tr(request, exc.clave, **exc.parametros)
                )
                omitidas = len(filas_datos) - idx - 1
                break
            try:
                _crear_usuario(
                    db,
                    nombres=nombres,
                    apellidos=apellidos,
                    username=username,
                    password=clave,
                    role=rol,
                    conjunto_id=conjunto_id,
                    tower=torre,
                    apartment=apto,
                    celular=celular,
                    email=email,
                    creado_por=f"{admin.username} (csv)",
                    pais=pais,
                )
                creados += 1
            except ValueError as exc:
                codigo = getattr(exc, "codigo", None)
                if codigo is not None:
                    log.info(
                        "csv_fila_invalida linea=%s por=%s codigo=%s",
                        num,
                        admin.username,
                        codigo,
                    )
                else:
                    log.warning(
                        "csv_fila_invalida linea=%s por=%s tipo=%s detalle=%s",
                        num,
                        admin.username,
                        type(exc).__name__,
                        exc,
                    )
                errores.append(f"línea {num}: {_mensaje_error_usuario(exc, username, admin)}")
        log.info(
            "csv_importado por=%s creados=%s errores=%s",
            admin.username,
            creados,
            len(errores),
        )
        resultado = {"ok": True, "creados": creados, "errores": errores}
        if omitidas:
            resultado["omitidas"] = omitidas
        return resultado

    return await run_in_threadpool(_procesar_csv)


async def _leer_csv_paquetes(file: UploadFile) -> tuple[bytes, str]:
    """Lee como máximo CSV_MAX_BYTES y rechaza el archivo si excede el tope."""
    nombre = file.filename or "recepciones.csv"
    content_type = (file.content_type or "").lower()
    if not nombre.lower().endswith(".csv") and not content_type.startswith("text/csv"):
        raise HTTPException(400, i18n.t("error.api.paquetes_csv_tipo"))
    buffer = bytearray()
    while len(buffer) <= CSV_PAQUETES_MAX_BYTES:
        restante = CSV_PAQUETES_MAX_BYTES + 1 - len(buffer)
        trozo = await file.read(min(65536, restante))
        if not trozo:
            break
        buffer.extend(trozo)
        if len(buffer) > CSV_PAQUETES_MAX_BYTES:
            raise HTTPException(
                400,
                i18n.t("error.api.paquetes_csv_grande", max=CSV_PAQUETES_MAX_MB),
            )
    return bytes(buffer), nombre


def _ejecutar_csv_paquetes(funcion, admin_id: int, raw: bytes, nombre: str) -> dict:
    """Abre sesión propia dentro del hilo del threadpool y ejecuta la importación."""
    with SessionLocal() as db:
        admin = db.get(User, admin_id)
        if admin is None or not admin.active:
            raise HTTPException(401, i18n.t("error.api.no_autenticado"))
        if admin.role != "admin":
            raise HTTPException(403, i18n.t("error.no_autorizado"))
        exigir_conjunto(admin)
        return funcion(raw, admin, db, nombre)


@router.post("/admin/paquetes/csv/preview")
async def preview_paquetes_csv(
    request: Request,
    file: UploadFile = File(...),
    admin: User = Depends(require_api("admin")),
):
    """Valida el CSV de contingencia fila por fila sin crear paquetes."""
    verificar_limite(request, "paquetes-csv", 30, 600)
    registrar_intento(request, "paquetes-csv")
    exigir_conjunto(admin)
    try:
        raw, nombre = await _leer_csv_paquetes(file)
    finally:
        await file.close()
    return await run_in_threadpool(
        _ejecutar_csv_paquetes, previsualizar_paquetes_csv, admin.id, raw, nombre
    )


@router.post("/admin/paquetes/csv/importar")
async def import_paquetes_csv(
    request: Request,
    file: UploadFile = File(...),
    admin: User = Depends(require_api("admin")),
):
    """Importa las filas válidas en `en_porteria`, sin duplicar ni notificar."""
    verificar_limite(request, "paquetes-csv", 30, 600)
    registrar_intento(request, "paquetes-csv")
    exigir_conjunto(admin)
    try:
        raw, nombre = await _leer_csv_paquetes(file)
    finally:
        await file.close()
    return await run_in_threadpool(
        _ejecutar_csv_paquetes, importar_paquetes_csv, admin.id, raw, nombre
    )


@router.post("/users/{user_id}/invitacion")
async def regenerate_user_invitation(
    user_id: int,
    request: Request,
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """Genera un enlace nuevo para una cuenta pendiente; invalida el anterior."""
    user = usuario_conjunto(db, user_id, admin)
    if user.active:
        raise HTTPException(400, "La cuenta ya está activa: no necesita invitación")
    inv = db.query(Invitation).filter(Invitation.user_id == user.id).first()
    if inv is None or inv.used_at is not None:
        raise HTTPException(
            400,
            "La cuenta no tiene una invitación pendiente; asígnale una clave si la necesitas",
        )
    try:
        token = invitaciones.nueva_invitacion(db, user)
        _registrar_edicion(db, "usuario", user.username, admin, ["invitación regenerada"])
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(400, str(exc)) from exc
    except Exception:
        db.rollback()
        raise
    db.refresh(user)
    resultado = await invitaciones.enviar_invitacion(
        db, user, token, base_peticion=str(request.base_url)
    )
    log.info(
        "invitacion_regenerada username=%s por=%s envio=%s",
        user.username,
        admin.username,
        resultado["envio"]["estado"],
    )
    return {"ok": True, **resultado}


@router.post("/users/{user_id}/password")
def assign_password(
    user_id: int,
    data: PasswordAssign,
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """Asigna una clave nueva (las claves guardadas no se pueden ver, solo reemplazar)."""
    if len(data.nueva) < 8:
        raise HTTPException(400, "La clave debe tener al menos 8 caracteres")
    if len(data.nueva.encode()) > 72:
        raise HTTPException(
            400,
            "La clave no puede superar 72 caracteres; los acentos y emojis ocupan más",
        )
    user = usuario_conjunto(db, user_id, admin)
    inv = db.query(Invitation).filter(Invitation.user_id == user.id).first()
    if inv is not None and inv.used_at is None:
        raise HTTPException(
            400,
            "La cuenta está pendiente de aceptar la invitación; no se puede asignar clave manualmente",
        )
    user.password_hash = hash_password(data.nueva)
    cerrar_sesion_vigente(user)
    db.commit()
    log.info("clave_asignada admin=%s destino=%s", admin.username, user.username)
    return {"ok": True}


class TwoFAReset(BaseModel):
    motivo: str


@router.post("/users/{user_id}/2fa/reset")
def reset_2fa(
    user_id: int,
    data: TwoFAReset,
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """Reinicia el 2FA de un usuario (pérdida de teléfono). Con auditoría doble.

    Limpia secreto + respaldo. El usuario repite la activación en su próximo login
    (admin) o desde Mi perfil (otros roles). Queda en log estructurado y EditLog.
    """
    motivo = (data.motivo or "").strip()
    if len(motivo) < 3:
        raise HTTPException(400, "Indica el motivo (mínimo 3 caracteres)")
    user = usuario_conjunto(db, user_id, admin)
    user.totp_secret = None
    user.totp_enabled = False
    user.totp_backup_hashes = None
    cerrar_sesion_vigente(user)
    _registrar_edicion(
        db,
        "usuario",
        user.username,
        admin,
        [f"2FA reiniciado por {admin.username}: {motivo}"],
    )
    db.commit()
    log.info("2fa_reiniciado admin=%s destino=%s motivo=%s", admin.username, user.username, motivo)
    return {"ok": True}


class CanalToggleIn(BaseModel):
    habilitado: bool


def _toggle_canal_conjunto(
    data: CanalToggleIn,
    admin: User,
    db: Session,
    *,
    campo: str,
    etiqueta: str,
    evento: str,
) -> dict:
    conjunto = db.get(Conjunto, exigir_conjunto(admin))
    if conjunto is None:
        raise HTTPException(404, "Conjunto no encontrado")
    setattr(conjunto, campo, data.habilitado)
    _registrar_edicion(
        db,
        "conjunto",
        str(conjunto.id),
        admin,
        [f"{etiqueta} {'habilitado' if data.habilitado else 'deshabilitado'} por {admin.username}"],
    )
    db.commit()
    log.info(
        "%s conjunto=%s habilitado=%s por=%s",
        evento,
        conjunto.id,
        data.habilitado,
        admin.username,
    )
    return {"ok": True, "habilitado": bool(getattr(conjunto, campo))}


@router.patch("/admin/whatsapp")
def toggle_whatsapp(
    data: CanalToggleIn,
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """Enciende o apaga WhatsApp para el conjunto de la sesión (no acepta id)."""
    return _toggle_canal_conjunto(
        data,
        admin,
        db,
        campo="whatsapp_habilitado",
        etiqueta="WhatsApp",
        evento="whatsapp_conmutado",
    )


@router.patch("/admin/email")
def toggle_email(
    data: CanalToggleIn,
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """Enciende o apaga correo para el conjunto de la sesión (no acepta id)."""
    return _toggle_canal_conjunto(
        data,
        admin,
        db,
        campo="email_habilitado",
        etiqueta="Correo",
        evento="correo_conmutado",
    )


class ConfiguracionConjuntoIn(BaseModel):
    usa_torre: bool
    etiqueta_torre: str
    etiqueta_apartamento: str
    # Ausente = conservar el override actual; "" o null = limpiar (heredar país).
    zona_horaria: str | None = None


@router.patch("/admin/configuracion")
def actualizar_configuracion_conjunto(
    data: ConfiguracionConjuntoIn,
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """Guarda torre, etiquetas y zona horaria del conjunto.

    `require_api("admin")` acepta solo al rol admin del conjunto: rechaza a la
    superadministración (que no tiene conjunto) y a los demás roles. La
    edición queda en el control de ediciones del conjunto.
    """
    conjunto = db.get(Conjunto, exigir_conjunto(admin))
    if conjunto is None:
        raise HTTPException(404, "Conjunto no encontrado")
    try:
        etiqueta_torre = validar_etiqueta_ubicacion(data.etiqueta_torre)
        etiqueta_apartamento = validar_etiqueta_ubicacion(data.etiqueta_apartamento)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    zona_horaria_actual = (conjunto.zona_horaria or "").strip() or None
    zona_horaria_nueva = zona_horaria_actual
    if "zona_horaria" in data.model_fields_set:
        try:
            zona_horaria_nueva = validar_zona_horaria(
                conjunto.pais, data.zona_horaria, actual=zona_horaria_actual
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    cambios = []
    if bool(conjunto.usa_torre) != bool(data.usa_torre):
        cambios.append(f"uso de torre: {conjunto.usa_torre} → {bool(data.usa_torre)}")
    if (conjunto.etiqueta_torre or "") != etiqueta_torre:
        cambios.append(f"etiqueta de torre: '{conjunto.etiqueta_torre}' → '{etiqueta_torre}'")
    if (conjunto.etiqueta_apartamento or "") != etiqueta_apartamento:
        cambios.append(
            f"etiqueta de apartamento: '{conjunto.etiqueta_apartamento}' → '{etiqueta_apartamento}'"
        )
    if zona_horaria_actual != zona_horaria_nueva:
        zona_pais = zona_pais_de(conjunto).key
        anterior = zona_horaria_actual or f"según el país ({zona_pais})"
        nueva = zona_horaria_nueva or f"según el país ({zona_pais})"
        cambios.append(f"zona horaria: {anterior} → {nueva}")
    conjunto.usa_torre = bool(data.usa_torre)
    conjunto.etiqueta_torre = etiqueta_torre
    conjunto.etiqueta_apartamento = etiqueta_apartamento
    conjunto.zona_horaria = zona_horaria_nueva
    _registrar_edicion(db, "conjunto", str(conjunto.id), admin, cambios)
    db.commit()
    zona_efectiva = zona_horaria_efectiva(conjunto).key
    log.info(
        "configuracion_conjunto_guardada conjunto=%s usa_torre=%s zona_horaria=%s por=%s",
        conjunto.id,
        conjunto.usa_torre,
        zona_efectiva,
        admin.username,
    )
    return {
        "ok": True,
        "usa_torre": bool(conjunto.usa_torre),
        "etiqueta_torre": conjunto.etiqueta_torre,
        "etiqueta_apartamento": conjunto.etiqueta_apartamento,
        "zona_horaria": conjunto.zona_horaria,
        "zona_horaria_efectiva": zona_efectiva,
    }


@router.post("/admin/marca")
def actualizar_marca_conjunto(
    request: Request,
    tema: str | None = Form(None),
    quitar_logo: bool = Form(False),
    archivo: UploadFile | None = File(None),
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """Guarda el override de marca del Conjunto del admin de sesión.

    Acepta multipart para validar y guardar tema y logo en la misma
    transacción. El Conjunto siempre sale de la sesión (`exigir_conjunto`),
    nunca de un id del cliente; un admin no puede tocar otro Conjunto ni la
    Organización. La edición queda en `EditLog` del Conjunto.
    """
    origen.exigir_origen(request, db, clave_error="error.origen_no_permitido")
    conjunto = db.get(Conjunto, exigir_conjunto(admin))
    if conjunto is None:
        raise HTTPException(404, "Conjunto no encontrado")
    try:
        marca.validar_conflicto_logo(archivo is not None, bool(quitar_logo))
        datos_logo = marca.procesar_logo(archivo) if archivo is not None else None
        tema_cambio = marca.SIN_CAMBIO if tema is None else tema
        estado, cambios = marca.actualizar_marca_conjunto(
            db,
            conjunto,
            actor=admin,
            tema=tema_cambio,
            logo=datos_logo,
            quitar_logo=bool(quitar_logo),
        )
    except marca.MarcaInvalida as exc:
        db.rollback()
        raise HTTPException(400, str(exc))
    if cambios:
        _registrar_edicion(db, "conjunto", str(conjunto.id), admin, cambios)
        try:
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            log.exception("marca_conjunto_guardar_error conjunto=%s", conjunto.id)
            raise HTTPException(500, i18n.t("error.marca.guardar_conjunto"))
        log.info(
            "marca_conjunto_actualizada conjunto=%s por=%s cambios=%s",
            conjunto.id,
            admin.username,
            " · ".join(cambios),
        )
    return {"ok": True, **estado}


@router.post("/me/password")
def change_my_password(
    request: Request,
    data: PasswordChange,
    user: User = Depends(require_api(permitir_vencida=True, permitir_sin_conjunto=True)),
    db: Session = Depends(get_db),
):
    verificar_limite(request, "pw-me", 10, 600)
    if not verify_password(data.actual, user.password_hash):
        registrar_intento(request, "pw-me")
        ip = ip_cliente(request)
        log.warning(
            "cambio_clave_fallado usuario=%s ip=%s",
            user.username,
            ip,
        )
        if log.isEnabledFor(logging.DEBUG):
            log.debug(
                "cambio_clave_fallado_peer usuario=%s ip=%s peer=%s",
                user.username,
                ip,
                ip_socket(request),
            )
        raise HTTPException(400, "La clave actual es incorrecta")
    if len(data.nueva) < 8:
        raise HTTPException(400, "La nueva clave debe tener al menos 8 caracteres")
    if len(data.nueva.encode()) > 72:
        raise HTTPException(
            400,
            "La clave no puede superar 72 caracteres; los acentos y emojis ocupan más",
        )
    user.password_hash = hash_password(data.nueva)
    cerrar_sesion_vigente(user)
    db.commit()
    log.info("clave_cambiada usuario=%s", user.username)
    return {"ok": True}


# --- 2FA TOTP (SOC2 CC6.1) ----------------------------------------------------

class TwoFAVerify(BaseModel):
    code: str


class TwoFADisable(BaseModel):
    actual: str


@router.get("/me/2fa/status")
def estado_2fa(
    user: User = Depends(require_api(permitir_vencida=True, permitir_sin_conjunto=True)),
    db: Session = Depends(get_db),
):
    import json

    try:
        restantes = len(json.loads(user.totp_backup_hashes or "[]"))
    except ValueError:
        restantes = 0
    return {"enabled": bool(user.totp_enabled), "respaldos_restantes": restantes}


@router.post("/me/2fa/setup/start")
def iniciar_setup_2fa(
    request: Request,
    data: TwoFADisable,
    user: User = Depends(require_api(permitir_vencida=True, permitir_sin_conjunto=True)),
    db: Session = Depends(get_db),
):
    from app import totp as _totp

    verificar_limite(request, "2fa-me", 10, 600)
    if not verify_password(data.actual, user.password_hash):
        registrar_intento(request, "2fa-me")
        raise HTTPException(400, "La clave actual es incorrecta")
    if user.totp_enabled and user.totp_secret:
        raise HTTPException(400, "El segundo factor ya está activo")
    user.totp_secret = _totp.generar_secreto()
    user.totp_enabled = False
    db.commit()
    uri = _totp.uri_aprovisionamiento(user.totp_secret, etiqueta_totp(user))
    log.info("setup_2fa_iniciado usuario=%s", user.username)
    return {"otpauth_uri": uri, "qr_data_uri": qr_data_uri(uri), "secreto": user.totp_secret}


@router.post("/me/2fa/setup/verify")
def confirmar_setup_2fa(
    request: Request,
    data: TwoFAVerify,
    user: User = Depends(require_api(permitir_vencida=True, permitir_sin_conjunto=True)),
    db: Session = Depends(get_db),
):
    import json

    from app import totp as _totp

    verificar_limite(request, "2fa-me", 10, 600)
    if not user.totp_secret or not _totp.verificar(user.totp_secret, data.code):
        registrar_intento(request, "2fa-me")
        log.warning("setup_2fa_fallido usuario=%s", user.username)
        raise HTTPException(400, "Código incorrecto")
    user.totp_enabled = True
    respaldo = _totp.generar_respaldo()
    user.totp_backup_hashes = json.dumps([_totp.hash_respaldo(c) for c in respaldo])
    db.commit()
    log.info("setup_2fa_ok usuario=%s", user.username)
    return {"ok": True, "codigos_respaldo": respaldo}


@router.post("/me/2fa/disable")
def desactivar_2fa(
    request: Request,
    data: TwoFADisable,
    user: User = Depends(require_api(permitir_vencida=True, permitir_sin_conjunto=True)),
    db: Session = Depends(get_db),
):
    from app.auth import enforce_admin_2fa

    verificar_limite(request, "2fa-me", 10, 600)
    if user.role in ROLES_2FA_OBLIGATORIO and enforce_admin_2fa():
        raise HTTPException(400, "Administración y plataforma exigen segundo factor: no se puede desactivar")
    if not verify_password(data.actual, user.password_hash):
        registrar_intento(request, "2fa-me")
        raise HTTPException(400, "La clave actual es incorrecta")
    user.totp_enabled = False
    user.totp_secret = None
    user.totp_backup_hashes = None
    db.commit()
    log.info("2fa_desactivado usuario=%s", user.username)
    return {"ok": True}


@router.post("/me/2fa/backup/regenerar")
def regenerar_respaldo(
    request: Request,
    data: TwoFADisable,
    user: User = Depends(require_api(permitir_vencida=True, permitir_sin_conjunto=True)),
    db: Session = Depends(get_db),
):
    import json

    from app import totp as _totp

    verificar_limite(request, "2fa-me", 10, 600)
    if not verify_password(data.actual, user.password_hash):
        registrar_intento(request, "2fa-me")
        raise HTTPException(400, "La clave actual es incorrecta")
    if not (user.totp_enabled and user.totp_secret):
        raise HTTPException(400, "Activa primero el segundo factor")
    respaldo = _totp.generar_respaldo()
    user.totp_backup_hashes = json.dumps([_totp.hash_respaldo(c) for c in respaldo])
    db.commit()
    log.info("2fa_respaldo_regenerado usuario=%s", user.username)
    return {"ok": True, "codigos_respaldo": respaldo}


# --- Paquetes ---------------------------------------------------------------

FOTO_MAX_BYTES = 2_000_000
FOTO_MAX_PIXELES = 12_000_000
FOTO_MIMES = ("image/jpeg", "image/png", "image/webp")

class PackageIn(BaseModel):
    resident_id: int
    description: str | None = None
    numero_guia: str | None = None  # opcional, de la etiqueta
    photo_b64: str  # data URI: data:image/jpeg;base64,xxx


class PackageScanIn(BaseModel):
    token: str | None = None  # QR del paquete (firmado con sal propia)
    code: str | None = None  # código corto digitado
    guia: str | None = None  # número de guía de la etiqueta


def decodificar_foto(data_uri: str, max_lado: int = 1200) -> tuple[bytes, str]:
    """Valida que sea una imagen real, quita EXIF (GPS, dispositivo) y reescala a JPEG.

    La re-codificación con Pillow es la barrera de verdad: aunque el cliente
    comprima, aquí se normaliza el tamaño y se elimina cualquier metadato.
    """
    from PIL import Image

    if len(data_uri) > 3_000_000:
        raise FotoInvalida("error.api.foto_grande")
    try:
        encabezado, b64 = data_uri.split(",", 1)
    except ValueError:
        raise FotoInvalida("error.api.foto_formato")
    mime = encabezado[5:encabezado.find(";")] if encabezado.startswith("data:") and ";" in encabezado else "image/jpeg"
    if mime not in FOTO_MIMES:
        raise FotoInvalida("error.api.foto_tipo")
    try:
        crudo = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        raise FotoInvalida("error.api.foto_corrupta")
    if not crudo:
        raise FotoInvalida("error.api.foto_vacia")
    if len(crudo) > FOTO_MAX_BYTES:
        raise FotoInvalida("error.api.foto_grande")
    try:
        img = Image.open(io.BytesIO(crudo))
        if img.width * img.height > FOTO_MAX_PIXELES:
            raise FotoInvalida("error.api.foto_pixeles")
        img.load()
    except FotoInvalida:
        raise
    except Exception:
        raise FotoInvalida("error.api.foto_invalida")
    if img.format not in ("JPEG", "PNG", "WEBP"):
        raise FotoInvalida("error.api.foto_tipo")

    img = img.convert("RGB")
    if max(img.size) > max_lado:
        img.thumbnail((max_lado, max_lado))
    salida = io.BytesIO()
    img.save(salida, "JPEG", quality=85)
    return salida.getvalue(), "image/jpeg"


def package_dict(
    p: Package,
    include_photo: bool = False,
    para_residente: bool = False,
    incluir_email_tercero: bool = False,
) -> dict:
    d = {
        "id": p.id,
        "uuid": p.uuid,
        "short_code": p.short_code,
        "description": p.description,
        "numero_guia": p.numero_guia,
        "status": p.status,
        "tercero": p.tercero,
        "nombre_tercero": p.nombre_tercero,
        "tercero_nombres": p.tercero_nombres,
        "tercero_apellidos": p.tercero_apellidos,
        "tercero_celular": p.tercero_celular,
        "cedula_tercero": p.cedula_tercero,
        "tipo_doc_tercero": p.tipo_doc_tercero,
        "metodo_doc_tercero": p.metodo_doc_tercero,
        "firma_doc_tercero": p.firma_doc_tercero,
        "tower": p.tower,
        "apartment": p.apartment,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "delivered_at": p.delivered_at.isoformat() if p.delivered_at else None,
        "confirmed_at": p.confirmed_at.isoformat() if p.confirmed_at else None,
        "resuelta_porteria": p.resuelta_porteria,
        "resuelta_residente": p.resuelta_residente,
        "resuelta_at": p.resuelta_at.isoformat() if p.resuelta_at else None,
        "metodo_entrega": p.metodo_entrega,
        "photo_delete_after": p.photo_delete_after.isoformat() if p.photo_delete_after else None,
    }
    if include_photo:
        try:
            foto_bytes = almacenamiento.leer_foto_paquete(p)
        except (almacenamiento.AlmacenamientoError, pii.PiiDescifradoError):
            log.warning("foto_paquete_storage_ilegible id=%s", p.id)
            foto_bytes = None
        if foto_bytes:
            d["photo_data_uri"] = f"data:{p.photo_mime};base64," + base64.b64encode(foto_bytes).decode()
    if incluir_email_tercero and not para_residente:
        d["tercero_email"] = p.tercero_email
    if para_residente:
        d.pop("tercero_email", None)
        d.pop("cedula_tercero", None)
        d.pop("tipo_doc_tercero", None)
        d.pop("metodo_doc_tercero", None)
        d.pop("firma_doc_tercero", None)
    return d


def asignar_codigos_faltantes(db: Session, lote: int = 500) -> int:
    """Asigna código corto a paquetes y visitas legados que no lo tienen.

    Idempotente: los registros que ya tienen código no se tocan. Procesa en
    lotes de `lote` (500 por defecto), con `db.flush()` por asignación para que
    `_codigo_unico` vea el código pendiente aunque la sesión tenga
    `autoflush=False`, y confirma una vez por lote para acotar memoria y la
    transacción de arranque.
    """
    lote = max(1, int(lote))
    total = 0
    for modelo in (Package, Visit):
        ultimo_id = 0
        omitidos_modelo = 0
        while True:
            filas = (
                db.query(modelo)
                .filter(modelo.short_code.is_(None), modelo.id > ultimo_id)
                .order_by(modelo.id)
                .limit(lote)
                .all()
            )
            if not filas:
                break
            asignados_lote = 0
            for fila in filas:
                try:
                    _asignar_codigo_con_reintento(db, modelo, fila)
                    asignados_lote += 1
                except RuntimeError:
                    db.expire(fila, ["short_code"])
                    log.exception(
                        "codigos_backfill_fila_omitida modelo=%s id=%s",
                        modelo.__name__,
                        fila.id,
                    )
                    omitidos_modelo += 1
            siguiente_ultimo_id = filas[-1].id
            try:
                db.commit()
            except SQLAlchemyError:
                db.rollback()
                raise
            total += asignados_lote
            ultimo_id = siguiente_ultimo_id
        if omitidos_modelo:
            log.warning(
                "codigos_backfill_omitidos modelo=%s total=%s",
                modelo.__name__,
                omitidos_modelo,
            )
    if total:
        log.info("codigos_asignados=%s", total)
    if db.in_transaction():
        db.rollback()
    return total


def asegurar_codigo_paquete(db: Session, pkg: Package) -> bool:
    """Completa el código corto de un paquete legado antes de emitir su pase.

    En formato `barras` el generador no puede caer a QR; si el registro es
    anterior al backfill de arranque, aquí recibe su código con `flush()` y el
    llamador lo confirma de inmediato antes de generar la imagen, para que un
    fallo posterior no descarte la asignación. Devuelve si asignó un código.
    """
    if pkg.short_code:
        return False
    _asignar_codigo_con_reintento(db, Package, pkg)
    log.info("codigo_paquete_asignado uuid=%s", pkg.uuid)
    return True


def asegurar_codigos_paquetes(db: Session, pkgs: list[Package]) -> bool:
    """Completa códigos de paquetes legados en portería con `flush()`.

    Devuelve si asignó alguno para que el llamador confirme una sola vez. Si no
    falta ningún código, el recorrido es solo en memoria y no consulta ni
    escribe en la base.
    """
    asignados = False
    for p in pkgs:
        if p.status == "en_porteria" and not p.short_code:
            try:
                asignados = asegurar_codigo_paquete(db, p) or asignados
            except RuntimeError as error:
                log.warning(
                    "paquete_codigo_no_asignado uuid=%s error=%s",
                    p.uuid,
                    error,
                )
    return asignados


def asegurar_codigo_visita(db: Session, visit: Visit) -> bool:
    """Completa el código corto de una visita legada con `flush()`.

    El llamador lo confirma de inmediato antes de generar la imagen.
    """
    if visit.short_code:
        return False
    _asignar_codigo_con_reintento(db, Visit, visit)
    log.info("codigo_visita_asignado uuid=%s", visit.uuid)
    return True


def auto_finalizar_visitas(db: Session) -> int:
    """Salida automática: una visita 'dentro' cuyo QR ya expiró se cierra sola.

    Actualiza en lotes por cursor de ID sin hidratar objetos ORM ni descifrar PII.
    """
    ahora = utcnow()
    total = 0
    ultimo_id = 0
    for _ in range(_MAX_LOTES_MANTENIMIENTO):
        ids = [
            int(fila[0])
            for fila in db.query(Visit.id)
            .filter(
                Visit.id > ultimo_id,
                Visit.status == "dentro",
                Visit.expires_at < ahora,
            )
            .order_by(Visit.id)
            .limit(_LOTE_MANTENIMIENTO)
            .all()
        ]
        if not ids:
            break
        ultimo_id = ids[-1]
        n = (
            db.query(Visit)
            .filter(Visit.id.in_(ids), Visit.status == "dentro")
            .update(
                {
                    Visit.status: "finalizada",
                    Visit.exit_at: Visit.expires_at,
                    Visit.salida_auto: True,
                },
                synchronize_session=False,
            )
        )
        db.commit()
        total += int(n or 0)
    if total:
        log.info("salidas_automaticas=%s", total)
    return total


def limpiar_fotos_vencidas(db: Session) -> int:
    """Borra las fotos cuyo plazo (30 días tras entrega) venció sin cargar blobs."""
    ahora = utcnow()
    total = 0
    ultimo_id = 0
    for _ in range(_MAX_LOTES_MANTENIMIENTO):
        filas = (
            db.query(Package.id, Package.photo_storage_key)
            .filter(
                Package.id > ultimo_id,
                Package.photo_delete_after.isnot(None),
                Package.photo_delete_after < ahora,
                or_(
                    Package.photo_storage_key.isnot(None),
                    Package.photo.isnot(None),
                ),
            )
            .order_by(Package.id)
            .limit(_LOTE_MANTENIMIENTO)
            .all()
        )
        if not filas:
            break
        ids = [int(f[0]) for f in filas]
        claves = [f[1] for f in filas if f[1]]
        ultimo_id = ids[-1]
        almacenamiento.encolar_borrado_storage(db, claves)
        n = (
            db.query(Package)
            .filter(
                Package.id.in_(ids),
                or_(
                    Package.photo_storage_key.isnot(None),
                    Package.photo.isnot(None),
                ),
            )
            .update(
                {
                    Package.photo: None,
                    Package.photo_storage_key: None,
                    Package.photo_mime: None,
                },
                synchronize_session=False,
            )
        )
        db.commit()
        total += int(n or 0)
    return total


def limpiar_fotos_documento_vencidas(db: Session, conjunto_id: int | None = None) -> int:
    """Borra en lotes las fotos de soporte vencidas, sin cargar los blobs."""
    ahora = utcnow()
    total = 0
    ultimo_id = 0
    for _ in range(_MAX_LOTES_MANTENIMIENTO):
        query = db.query(DocumentEvidencePhoto.id, DocumentEvidencePhoto.storage_key).filter(
            DocumentEvidencePhoto.id > ultimo_id,
            DocumentEvidencePhoto.expires_at < ahora,
        )
        if conjunto_id is not None:
            query = query.filter(DocumentEvidencePhoto.conjunto_id == conjunto_id)
        filas = (
            query.order_by(DocumentEvidencePhoto.id)
            .limit(_LOTE_MANTENIMIENTO)
            .all()
        )
        if not filas:
            break
        ids = [int(f[0]) for f in filas]
        claves = [f[1] for f in filas if f[1]]
        ultimo_id = ids[-1]
        almacenamiento.encolar_borrado_storage(db, claves)
        n = (
            db.query(DocumentEvidencePhoto)
            .filter(DocumentEvidencePhoto.id.in_(ids))
            .delete(synchronize_session=False)
        )
        db.commit()
        total += int(n or 0)
    if total:
        log.info("fotos_documento_purgadas=%s", total)
    return total


def _borrar_fotos_documento_por_pares(
    db: Session, tipo: str, pares: list[tuple[int, str]]
) -> None:
    """Borra fotos correlacionando `(conjunto_id, uuid)` de cada registro purgado."""
    por_conjunto: dict[int, list[str]] = {}
    for cid, reg_uuid in pares:
        por_conjunto.setdefault(cid, []).append(reg_uuid)
    for cid, uuids in por_conjunto.items():
        for inicio in range(0, len(uuids), 400):
            lote_uuids = uuids[inicio : inicio + 400]
            claves = [
                f[0]
                for f in db.query(DocumentEvidencePhoto.storage_key)
                .filter(
                    DocumentEvidencePhoto.entity_type == tipo,
                    DocumentEvidencePhoto.conjunto_id == cid,
                    DocumentEvidencePhoto.entity_uuid.in_(lote_uuids),
                    DocumentEvidencePhoto.storage_key.isnot(None),
                )
                .all()
            ]
            almacenamiento.encolar_borrado_storage(db, claves)
            db.query(DocumentEvidencePhoto).filter(
                DocumentEvidencePhoto.entity_type == tipo,
                DocumentEvidencePhoto.conjunto_id == cid,
                DocumentEvidencePhoto.entity_uuid.in_(lote_uuids),
            ).delete(synchronize_session=False)


def purgar_visitas_antiguas(db: Session, meses: int | None = None, conjunto_id: int | None = None) -> int:
    """SOC2/CC + habeas data: purga visitas terminales y pendientes vencidas antiguas.

    Procesa en lotes por cursor de ID sin cargar objetos ORM ni descifrar PII.
    """
    import os as _os

    if meses is None:
        try:
            meses = int(_os.environ.get("VIE_RETENTION_MONTHS", "12"))
        except ValueError:
            meses = 12
    corte = utcnow() - timedelta(days=30 * meses)
    total = 0
    ultimo_id = 0
    for _ in range(_MAX_LOTES_MANTENIMIENTO):
        query = db.query(Visit.id, Visit.conjunto_id, Visit.uuid).filter(
            Visit.id > ultimo_id,
            or_(
                and_(Visit.status.in_(("finalizada", "cancelada")), Visit.created_at < corte),
                and_(
                    Visit.status == "pendiente",
                    Visit.expires_at.isnot(None),
                    Visit.expires_at <= corte,
                ),
            ),
        )
        if conjunto_id is not None:
            query = query.filter(Visit.conjunto_id == conjunto_id)
        filas = query.order_by(Visit.id).limit(_LOTE_MANTENIMIENTO).all()
        if not filas:
            break
        ids = [int(f[0]) for f in filas]
        ultimo_id = ids[-1]
        pares = [(f[1], f[2]) for f in filas]
        with db.begin_nested():
            _borrar_fotos_documento_por_pares(db, "visita", pares)
            n = (
                db.query(Visit)
                .filter(Visit.id.in_(ids))
                .delete(synchronize_session=False)
            )
        db.commit()
        total += int(n or 0)
    if total:
        log.info("retencion_visitas_purgadas=%s meses=%s corte=%s", total, meses, corte.isoformat())
    return total


def purgar_paquetes_antiguos(db: Session, meses: int | None = None, conjunto_id: int | None = None) -> int:
    """Habeas data: purga paquetes terminales con más de N meses en lotes SQL."""
    import os as _os

    if meses is None:
        try:
            meses = int(_os.environ.get("VIE_RETENTION_MONTHS", "12"))
        except ValueError:
            meses = 12
    corte = utcnow() - timedelta(days=30 * meses)
    total = 0
    ultimo_id = 0
    for _ in range(_MAX_LOTES_MANTENIMIENTO):
        query = db.query(
            Package.id, Package.conjunto_id, Package.uuid, Package.photo_storage_key
        ).filter(
            Package.id > ultimo_id,
            Package.status.in_(("entregado", "confirmado", "cancelado")),
            Package.created_at < corte,
        )
        if conjunto_id is not None:
            query = query.filter(Package.conjunto_id == conjunto_id)
        filas = query.order_by(Package.id).limit(_LOTE_MANTENIMIENTO).all()
        if not filas:
            break
        ids = [int(f[0]) for f in filas]
        ultimo_id = ids[-1]
        pares = [(f[1], f[2]) for f in filas]
        claves_pkg = [f[3] for f in filas if f[3]]
        with db.begin_nested():
            almacenamiento.encolar_borrado_storage(db, claves_pkg)
            db.query(NotificationLog).filter(NotificationLog.package_id.in_(ids)).delete(
                synchronize_session=False
            )
            db.query(PackageDocumentCheck).filter(PackageDocumentCheck.package_id.in_(ids)).delete(
                synchronize_session=False
            )
            _borrar_fotos_documento_por_pares(db, "paquete", pares)
            n = (
                db.query(Package)
                .filter(Package.id.in_(ids))
                .delete(synchronize_session=False)
            )
        db.commit()
        total += int(n or 0)
    if total:
        log.info("retencion_paquetes_purgados=%s meses=%s corte=%s", total, meses, corte.isoformat())
    return total


def autoconfirmar_paquetes(db: Session) -> int:
    """Regla de autoconfirmación en lotes SQL sin hidratar objetos ni fotos."""
    ahora = utcnow()
    corte = ahora - timedelta(days=DIAS_AUTOCONFIRMACION)
    total = 0
    ultimo_id = 0
    for _ in range(_MAX_LOTES_MANTENIMIENTO):
        ids = [
            int(fila[0])
            for fila in db.query(Package.id)
            .filter(
                Package.id > ultimo_id,
                Package.status == "entregado",
                Package.delivered_at.isnot(None),
                Package.delivered_at <= corte,
            )
            .order_by(Package.id)
            .limit(_LOTE_MANTENIMIENTO)
            .all()
        ]
        if not ids:
            break
        ultimo_id = ids[-1]
        n = (
            db.query(Package)
            .filter(Package.id.in_(ids), Package.status == "entregado")
            .update(
                {Package.status: "confirmado", Package.confirmed_at: ahora},
                synchronize_session=False,
            )
        )
        db.commit()
        total += int(n or 0)
    if total:
        log.info("paquetes_autoconfirmados=%s dias=%s", total, DIAS_AUTOCONFIRMACION)
    return total


def texto_recordatorio_paquetes(
    db: Session, resident_id: int, conjunto_id: int | None = None
) -> str | None:
    """Recordatorio en tiempo real calculado con agregación SQL (COUNT/MIN)."""
    query = db.query(
        func.count(Package.id),
        func.min(Package.delivered_at),
    ).filter(
        Package.resident_id == resident_id,
        Package.status == "entregado",
        Package.delivered_at.isnot(None),
    )
    if conjunto_id is not None:
        query = query.filter(Package.conjunto_id == conjunto_id)
    n, primera_entrega = query.one()
    if not n or primera_entrega is None:
        return None
    dias_transcurridos = max((utcnow() - primera_entrega).days, 0)
    dias_restantes = max(DIAS_AUTOCONFIRMACION - dias_transcurridos, 0)
    if n == 1:
        clave = "api.msg.recordatorio_1_1" if dias_restantes == 1 else "api.msg.recordatorio_1_n"
    else:
        clave = "api.msg.recordatorio_n_1" if dias_restantes == 1 else "api.msg.recordatorio_n_n"
    return i18n.t(clave, n=n, dias=dias_restantes)


@router.post("/admin/retencion/ejecutar")
def ejecutar_retencion(
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """Ejecución manual de la purga de retención (la automática corre al arrancar)."""
    n = purgar_visitas_antiguas(db, conjunto_id=exigir_conjunto(admin))
    m = purgar_paquetes_antiguos(db, conjunto_id=exigir_conjunto(admin))
    f = limpiar_fotos_documento_vencidas(db, conjunto_id=exigir_conjunto(admin))
    log.info(
        "retencion_manual por=%s purgadas=%s paquetes=%s fotos_doc=%s",
        admin.username, n, m, f,
    )
    return {
        "ok": True,
        "purgadas": n,
        "paquetes_purgados": m,
        "fotos_documento_purgadas": f,
    }


@router.get("/packages/{package_uuid}/foto")
def foto_paquete(
    package_uuid: str,
    user: User = Depends(require_api("guarda", "admin")),
    db: Session = Depends(get_db),
):
    """La foto del paquete para cotejo. Se borra 30 días después de la entrega."""
    pkg = (
        db.query(Package)
        .options(undefer(Package.photo))
        .filter(Package.conjunto_id == exigir_conjunto(user), Package.uuid == package_uuid)
        .first()
    )
    if pkg is None:
        raise HTTPException(404, "Paquete no encontrado")
    try:
        foto_bytes = almacenamiento.leer_foto_paquete(pkg)
    except (almacenamiento.AlmacenamientoError, pii.PiiDescifradoError) as exc:
        log.warning(
            "foto_paquete_ilegible uuid=%s tipo=%s",
            package_uuid,
            type(exc).__name__,
        )
        foto_bytes = None
    if not foto_bytes:
        return HTMLResponse(
            content=(
                "<!doctype html><html lang='es'><head><meta charset='utf-8'>"
                "<title>VIE — Imagen no disponible</title>"
                "<link rel='stylesheet' href='/static/style.css'></head>"
                "<body><main class='card narrow center'><h1>Imagen no disponible</h1>"
                "<p>La foto se borra 30 días después de la entrega para liberar espacio. "
                "El registro de la entrega permanece en el historial.</p>"
                "<p><a href='/'>Volver</a></p></main></body>"
            ),
            status_code=404,
        )
    return Response(
        content=foto_bytes,
        media_type=pkg.photo_mime or "image/jpeg",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


def _respuesta_foto_documento(
    db: Session, *, entity_type: str, entity_uuid: str, conjunto_id: int, user: User
) -> Response:
    """Devuelve la foto descifrada solo a guarda/admin y deja registro del acceso."""
    fila = (
        db.query(DocumentEvidencePhoto)
        .options(undefer(DocumentEvidencePhoto.image))
        .filter(
            DocumentEvidencePhoto.conjunto_id == conjunto_id,
            DocumentEvidencePhoto.entity_type == entity_type,
            DocumentEvidencePhoto.entity_uuid == entity_uuid,
        )
        .first()
    )
    if fila is None or fila.expires_at <= utcnow():
        raise HTTPException(404, "Foto de soporte no disponible")
    try:
        cifrada = almacenamiento.leer_foto_documento_cifrada(fila)
        jpeg = descifrar_foto_documento(cifrada)
    except (FotoDocumentoInvalida, almacenamiento.AlmacenamientoError) as exc:
        log.error("foto_documento_ilegible entidad=%s uuid=%s", entity_type, entity_uuid)
        raise HTTPException(404, "Foto de soporte no disponible") from exc
    if not jpeg:
        log.error(
            "foto_documento_vacia entidad=%s uuid=%s storage_key=%s",
            entity_type,
            entity_uuid,
            bool(getattr(fila, "storage_key", None)),
        )
        raise HTTPException(404, "Foto de soporte no disponible")
    log.info(
        "foto_documento_vista entidad=%s uuid=%s por=%s",
        entity_type, entity_uuid, user.username,
    )
    return Response(
        content=jpeg,
        media_type=fila.mime or "image/jpeg",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/visits/{visit_uuid}/documento-foto")
def foto_documento_visita(
    visit_uuid: str,
    user: User = Depends(require_api("guarda", "admin")),
    db: Session = Depends(get_db),
):
    visit = objeto_conjunto(db, Visit, user, uuid=visit_uuid)
    if visit is None:
        raise HTTPException(404, "Visita no encontrada")
    return _respuesta_foto_documento(
        db,
        entity_type="visita",
        entity_uuid=visit.uuid,
        conjunto_id=visit.conjunto_id,
        user=user,
    )


@router.get("/packages/{package_uuid}/documento-foto")
def foto_documento_paquete(
    package_uuid: str,
    user: User = Depends(require_api("guarda", "admin")),
    db: Session = Depends(get_db),
):
    pkg = objeto_conjunto(db, Package, user, uuid=package_uuid)
    if pkg is None:
        raise HTTPException(404, "Paquete no encontrado")
    return _respuesta_foto_documento(
        db,
        entity_type="paquete",
        entity_uuid=pkg.uuid,
        conjunto_id=pkg.conjunto_id,
        user=user,
    )


# Torre y apto juntos: "T4 1005", "4 1005", "4-1005", "T4.1005", "PH 101-A". El apto
# lleva al menos un dígito para no confundir un nombre con un destino.
# Patrón lineal a propósito: `([A-Za-z0-9]*\d[A-Za-z0-9]*)` es ambiguo y CodeQL lo marcó como
# polinómico (ReDoS) sobre la búsqueda del usuario. El "apto con al menos un dígito" se
# verifica con `any(...isdigit())` en `parse_torre_apto`.
TORRE_APTO_RE = re.compile(
    r"^(?:t([A-Za-z0-9-]{1,10})|([A-Za-z0-9]{1,10}))[\s\-_.#]+([A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)$",
    re.IGNORECASE,
)
MAX_LARGO_BUSQUEDA = 60  # cota defensiva: ninguna búsqueda legítima de destino supera esto


def parse_torre_apto(texto: str) -> tuple[str, str] | None:
    """Devuelve (torre, apto) para un destino tipo T4 1005 / 4-1005 / PH 101-A, o None."""
    if not texto or len(texto) > MAX_LARGO_BUSQUEDA:
        return None
    m = TORRE_APTO_RE.match(texto)
    if not m or not any(c.isdigit() for c in m.group(3)):
        return None
    return (m.group(1) or m.group(2)).upper(), m.group(3)


def parse_destino(cfg: dict, texto: str) -> tuple[str, str] | None:
    """Interpreta un destino usando la etiqueta configurada de torre.

    Acepta el prefijo «T» de siempre y la etiqueta del conjunto (por ejemplo
    «Bloque 4 1005», «Bloque 4-1005» o «Torre Principal PH 101-A»). Compara
    palabras normalizadas (sin distinguir mayúsculas, tildes ni espacios
    repetidos); no construye regex con la etiqueta. Sin torre no hay destino
    compuesto.
    """
    if not cfg["usa_torre"]:
        return None
    palabras = (texto or "").strip().split()
    if not palabras:
        return None
    etiqueta = (cfg["etiqueta_torre"] or "").strip()
    if etiqueta:
        etiqueta_partes = [
            parte
            for parte in (
                pii.normalizar_busqueda(p) for p in etiqueta.split()
            )
            if parte
        ]
        if etiqueta_partes and len(palabras) > len(etiqueta_partes):
            prefijo = [
                pii.normalizar_busqueda(parte)
                for parte in palabras[: len(etiqueta_partes)]
            ]
            if prefijo == etiqueta_partes:
                palabras = palabras[len(etiqueta_partes):]
    return parse_torre_apto(" ".join(palabras))


@router.get("/residentes")
def buscar_residentes(
    request: Request,
    q: str = "",
    user: User = Depends(require_api("guarda", "piscina", "admin")),
    db: Session = Depends(get_db),
):
    cfg = configuracion_ubicacion(user)
    q = q.strip()
    if len(q) > MAX_LARGO_BUSQUEDA:
        raise HTTPException(400, "La búsqueda es demasiado larga")
    users = []
    if len(q) >= MIN_LARGO_BUSQUEDA:
        # Las consultas de menos de 2 caracteres no tocan la base y devuelven
        # vacío; por eso no consumen cupo del limitador.
        # Límite por ruta y por usuario+IP: acota la enumeración sin compartir
        # cupo entre guardas distintos de la misma portería.
        verificar_limite(request, f"buscar-residentes:{user.id}", 120, 600)
        registrar_intento(request, f"buscar-residentes:{user.id}")
        # Los campos PII viven cifrados: se filtra y ordena en memoria sobre los
        # residentes activos del conjunto (acotado al tenant). Cada término de
        # la consulta debe coincidir en algún campo: usuario, nombres, apellidos,
        # torre, apartamento o destino compuesto con la etiqueta configurada.
        candidatos = (
            db.query(User)
            .filter(
                User.conjunto_id == exigir_conjunto(user),
                User.role == "residente",
                User.active.is_(True),
            )
            .all()
        )
        destino = parse_destino(cfg, q)
        if destino:
            torre, apto = destino
            buscado = pii.normalizar_para_hmac("apartment", apto)
            users = [
                u
                for u in candidatos
                if (u.tower or "").strip().upper() == torre
                and pii.normalizar_para_hmac("apartment", u.apartment) == buscado
            ]
            users.sort(
                key=lambda u: (
                    pii.normalizar_busqueda(u.apartment),
                    pii.normalizar_busqueda(u.username),
                )
            )
        else:
            tokens, usar_etiqueta = preparar_consulta(cfg, q)
            if tokens:
                preparados = []
                for u in candidatos:
                    campos = campos_busqueda(
                        cfg,
                        u.tower,
                        u.apartment,
                        extra=[u.username, u.nombres, u.apellidos],
                        usar_etiqueta=usar_etiqueta,
                    )
                    score = puntaje_exacto(
                        [u.username, u.nombres, u.apellidos, u.tower, u.apartment],
                        tokens,
                    )
                    preparados.append((u, normalizar_campos(campos), score))
                coincidentes = [
                    (u, score)
                    for u, campos_norm, score in preparados
                    if coincide(campos_norm, tokens)
                ]
                coincidentes.sort(
                    key=lambda par: (
                        -par[1],
                        pii.normalizar_busqueda(par[0].tower),
                        pii.normalizar_busqueda(par[0].apartment),
                        pii.normalizar_busqueda(par[0].username),
                    )
                )
                users = [u for u, _ in coincidentes]
        users = users[:10]
    residentes = []
    for u in users:
        fila = {
            "id": u.id,
            "nombre": u.nombre_completo,
            "username": u.username,
            "tower": u.tower,
            "apartment": u.apartment,
        }
        if user.role in ("guarda", "admin"):
            # El hash cifrado existe desde la migración/alta; evitar descifrar PII.
            # `piscina` también puede buscar residentes, pero no registra
            # paquetes ni muestra avisos: no se expone la existencia de correo.
            fila["tiene_email"] = bool(u.email_hash)
        residentes.append(fila)
    return {"ok": True, "residentes": residentes}


@router.post("/packages")
def registrar_paquete(
    data: PackageIn,
    background: BackgroundTasks,
    guard: User = Depends(require_api("guarda")),
    db: Session = Depends(get_db),
):
    residente = (
        db.query(User)
        .filter(
            User.id == data.resident_id,
            User.conjunto_id == exigir_conjunto(guard),
            User.role == "residente",
            User.active.is_(True),
        )
        .first()
    )
    if residente is None:
        raise HTTPException(400, "Residente no válido")
    description = (data.description or "").strip() or None
    if description and len(description) > 200:
        raise HTTPException(400, "La descripción es demasiado larga")
    try:
        numero_guia = normalizar_guia(data.numero_guia)
        foto, mime = decodificar_foto(data.photo_b64)
    except ValueError as e:
        raise HTTPException(400, getattr(e, "clave", str(e)))

    pkg_uuid = str(uuid4())
    foto_bd, foto_clave = almacenamiento.guardar_foto_paquete(
        guard.conjunto_id, pkg_uuid, foto
    )
    pkg = Package(
        conjunto_id=guard.conjunto_id,
        uuid=pkg_uuid,
        short_code=_codigo_unico(db, Package),
        resident_id=residente.id,
        description=description,
        numero_guia=numero_guia,
        photo=foto_bd,
        photo_storage_key=foto_clave,
        photo_mime=mime,
        tower=normalizar_ubicacion_manual(guard, residente.tower, residente.apartment)[0],
        apartment=residente.apartment,
    )
    db.add(pkg)
    try:
        db.commit()
    except Exception:
        db.rollback()
        if foto_clave:
            try:
                almacenamiento.borrar_objeto(foto_clave)
            except almacenamiento.AlmacenamientoError:
                log.warning("paquete_foto_huerfana_no_borrada uuid=%s", pkg_uuid)
        raise
    db.refresh(pkg)
    # Después de responder: un fallo de red no tumba ni retrasa al guarda.
    background.add_task(recordatorios.notificar_paquete_nuevo, pkg.id)
    try:
        aviso = recordatorios.estado_avisos(
            db.get(Conjunto, guard.conjunto_id),
            email=residente.email,
            celular=residente.celular,
            db=db,
        )
    except Exception:
        log.exception("estado_avisos_falló paquete=%s", pkg.id)
        aviso = {}
    return {"ok": True, "package": package_dict(pkg), "aviso": aviso}


@router.post("/packages/scan")
def escanear_paquete(
    request: Request,
    data: PackageScanIn,
    guard: User = Depends(require_api("guarda")),
    db: Session = Depends(get_db),
):
    """Muestra el paquete con su foto; no marca nada hasta que el guarda confirme la entrega."""
    verificar_limite(request, "scan-pkg", 60, 600)
    registrar_intento(request, "scan-pkg")
    cid = exigir_conjunto(guard)
    if data.guia is not None and data.guia.strip():
        try:
            guia = normalizar_guia(data.guia)
        except ValueError as e:
            raise HTTPException(400, getattr(e, "clave", str(e)))
        pendientes_guia = (
            db.query(Package)
            .filter(Package.conjunto_id == cid, Package.numero_guia == guia, Package.status == "en_porteria")
            .order_by(Package.id.desc())
            .limit(2)
            .all()
        )
        if len(pendientes_guia) > 1:
            raise HTTPException(400, "Hay más de un paquete con esa guía: usa el código corto")
        pkg = pendientes_guia[0] if pendientes_guia else None
        if pkg is None:
            if db.query(Package.id).filter(Package.conjunto_id == cid, Package.numero_guia == guia).first() is not None:
                raise HTTPException(400, "Este paquete ya fue entregado o cancelado")
            raise HTTPException(400, "Número de guía no encontrado")
    elif data.code:
        codigo, timestamp = separar_codigo_barras(data.code)
        if codigo is None:
            raise HTTPException(400, "Código de barras inválido o vencido")
        pkg = (
            db.query(Package)
            .filter(Package.short_code == codigo, Package.conjunto_id == cid)
            .first()
        )
        if pkg is None:
            raise HTTPException(400, "Código de paquete no válido")
        if not timestamp_codigo_valido(timestamp, pkg.created_at):
            raise HTTPException(400, "Código de barras inválido o vencido")
    else:
        if not data.token:
            raise HTTPException(400, "Falta el código o el QR del paquete")
        token = decode_package_token(data.token)
        if token is None:
            raise HTTPException(400, "QR de paquete inválido o alterado")
        pkg = db.query(Package).filter(Package.uuid == token.uuid, Package.conjunto_id == cid).first()
        if pkg is None:
            raise HTTPException(400, "QR de paquete inválido o alterado")
        if not token_within_validity(token, since=pkg.created_at):
            raise HTTPException(400, "QR de paquete fuera de vigencia")
    if pkg.status != "en_porteria":
        raise HTTPException(400, "Este paquete ya fue entregado o cancelado")
    if pkg.tercero:
        # el QR del tercero abre el reclamo con cédula: la foto ayuda a cotejar
        return {
            "ok": True,
            "package": package_dict(
                pkg,
                include_photo=True,
                incluir_email_tercero=_puede_ver_email_paquete(pkg, guard),
            ),
        }
    residente = db.query(User).filter(User.id == pkg.resident_id, User.conjunto_id == cid).first()
    if residente is None:
        log.warning("paquete_residente_huerfano uuid=%s conjunto=%s", pkg.uuid, cid)
        raise HTTPException(404, "Paquete no encontrado")
    return {
        "ok": True,
        "package": package_dict(
            pkg,
            include_photo=True,
            incluir_email_tercero=_puede_ver_email_paquete(pkg, guard),
        ),
        "residente": {
            "nombre": residente.nombre_completo,
            "tower": residente.tower,
            "apartment": residente.apartment,
        },
    }


class PackageManualIn(BaseModel):
    nombres: str | None = None
    apellidos: str | None = None
    nombre: str | None = None  # compatibilidad: clientes antiguos
    celular: str | None = None  # obligatorio: móvil con WhatsApp para enviar el QR
    email: str | None = None  # opcional: correo del destinatario sin cuenta
    tower: str | None = None
    apartment: str
    description: str | None = None
    numero_guia: str | None = None  # opcional, de la etiqueta
    photo_b64: str


class EditarVisitaIn(BaseModel):
    visitor_nombres: str
    visitor_apellidos: str
    subject: str
    id_number: str | None = None
    id_tipo: str | None = None
    id_metodo: str | None = None
    id_firma: str | None = None
    id_contenido: str | None = None
    id_foto_b64: str | None = Field(default=None, max_length=3_000_000)
    visitor_role: str
    visitor_role_otro: str | None = None
    tower: str | None = None
    apartment: str
    visitor_celular: str | None = None  # obligatorio si la visita está pendiente o dentro; vacío en finalizada/cancelada
    visitor_email: str | None = None  # ausente: conserva; ""/null: borra; valor: normaliza


class EditarPaqueteIn(BaseModel):
    nombres: str
    apellidos: str
    celular: str | None = None  # obligatorio mientras el tercero siga en portería; vacío no borra
    email: str | None = None  # None/"": borra el correo; ausente: conserva
    tower: str | None = None
    apartment: str
    description: str | None = None
    numero_guia: str | None = None  # None = no tocar; "" = borrar


def _puede_editar(registrado_por: int | None, momento, user: User) -> bool:
    """El guarda edita solo lo suyo dentro del periodo de gracia; el admin, a voluntad."""
    if es_admin_conjunto(user):
        return conjunto_activo_id(user) is not None
    if registrado_por != user.id:
        return False
    return utcnow() - momento <= timedelta(minutes=MINUTOS_GRACIA_EDICION)


def _celular_whatsapp_paquete(
    celular: str | None, *, pais: str | None = None, original: str | None = None
) -> str:
    """Celular del destinatario de un tercero, listo para enviarle el QR.

    A diferencia del perfil, aquí el número no es opcional: sin un móvil que
    reciba WhatsApp no hay a quién avisarle. Vacío, fijo o formato inválido son
    400. La columna sigue siendo nullable para los paquetes históricos; un
    valor guardado que no se modifica se conserva sin revalidarlo.
    """
    coincide, conservado = _conservar_si_igual(celular, original)
    if coincide and conservado:
        return conservado
    try:
        normalizado = normalizar_celular(celular, pais)
    except ContactoInvalido:
        normalizado = None
    if not normalizado or not celular_para_whatsapp(normalizado, pais):
        raise HTTPException(400, "error.api.celular_destinatario_obligatorio")
    return normalizado


@router.patch("/visits/{visit_uuid}/editar")
def editar_visita(
    visit_uuid: str,
    data: EditarVisitaIn,
    user: User = Depends(require_api("guarda", "admin")),
    db: Session = Depends(get_db),
):
    """Edita una visita ingresada manualmente. El guarda solo lo suyo dentro de la
    hora de gracia; administración a voluntad. Toda edición queda registrada."""
    visit = objeto_conjunto(db, Visit, user, uuid=visit_uuid)
    if visit is None or not visit.manual:
        raise HTTPException(404, "Visita no encontrada o no editable (solo ingresos manuales)")
    estado = estado_efectivo_visita(visit.status, visit.expires_at)
    if estado == "vencida":
        raise HTTPException(400, "error.api.qr_expirado")
    if estado not in ("pendiente", "dentro") or visit.exit_at is not None:
        raise HTTPException(
            400,
            "La visita ya salió o fue cancelada: su información queda congelada y no se puede editar",
        )
    momento = visit.entry_at or visit.created_at
    if not _puede_editar(visit.entry_guard_id or visit.resident_id, momento, user):
        if (visit.entry_guard_id or visit.resident_id) != user.id:
            raise HTTPException(403, "Solo quien registró la visita puede editarla (o administración)")
        raise HTTPException(400, "Pasó el periodo de gracia de 1 hora; pide a administración que la edite")

    completo, nombres, apellidos = resolver_nombre(data.visitor_nombres, data.visitor_apellidos)
    subject = data.subject.strip()
    cfg = configuracion_ubicacion(user)
    if cfg["usa_torre"]:
        tower = normalizar_destino_visita(user, data.tower, data.apartment)[0]
    else:
        # El campo torre no se muestra; un registro existente conserva su torre.
        tower = visit.tower
    apartment = (data.apartment or "").strip() or None
    falta_destino = falta_ubicacion(user, tower, apartment)
    if not subject or falta_destino:
        if cfg["usa_torre"]:
            mensaje = f"Asunto, {cfg['etiqueta_torre'].lower()} y {cfg['etiqueta_apartamento'].lower()} son obligatorios"
        else:
            mensaje = f"Asunto y {cfg['etiqueta_apartamento'].lower()} son obligatorios"
        raise HTTPException(400, mensaje)
    if len(subject) > 120 or (cfg["usa_torre"] and len(tower or "") > 10) or len(apartment or "") > 10:
        raise HTTPException(400, "Campo demasiado largo")
    visitor_role, visitor_role_otro = _rol_visitante(data.visitor_role, data.visitor_role_otro)
    foto_info = None
    conservar_foto = True
    tipo_previo = (visit.id_tipo or "CC").strip().upper()
    metodo_previo = (visit.id_metodo or "").strip().lower()
    pais = _pais_de_conjunto_id(db, visit.conjunto_id)
    try:
        foto_info = _procesar_foto_documento(data.id_foto_b64)
        datos_id = any(
            getattr(data, campo) is not None
            for campo in ("id_number", "id_tipo", "id_metodo", "id_firma", "id_contenido", "id_foto_b64")
        )
        if not datos_id:
            # Cliente parcial: editar otros campos no toca el documento ni su foto.
            id_tipo, id_number, id_metodo, id_firma = visit.id_tipo, visit.id_number, visit.id_metodo, visit.id_firma
        else:
            tipo_entrada = (data.id_tipo or "").strip().upper() or tipo_previo
            numero_entrada = (data.id_number or "").strip() or None

            def _norm_numero(tipo, valor):
                if not valor:
                    return ""
                try:
                    return normalizar_numero(tipo, valor) or ""
                except DocumentoInvalido:
                    return valor.strip()

            mismo_documento = (
                _norm_numero(tipo_entrada, numero_entrada)
                == _norm_numero(tipo_previo, visit.id_number)
                and tipo_entrada == tipo_previo
            )
            contenido_edicion = data.id_contenido or ""
            sin_metodo_nuevo = not (data.id_metodo or "").strip() and not (data.id_firma or "").strip()
            firma_previo = (visit.id_firma or "").strip().lower()
            firma_entrante = (data.id_firma or "").strip().lower()
            misma_evidencia = (
                bool(firma_previo)
                and metodo_previo in METODOS_EVIDENCIA
                and (data.id_metodo or "").strip().lower() == metodo_previo
                and firma_entrante == firma_previo
            )
            conservar_evidencia = (
                mismo_documento
                and not contenido_edicion
                and (sin_metodo_nuevo or misma_evidencia)
            )
            if conservar_evidencia and (metodo_previo in METODOS_EVIDENCIA or not foto_info):
                # Editar otro campo (o añadir foto opcional) conserva la evidencia
                # anterior, incluidos los registros históricos sin firma.
                id_tipo, id_number, id_metodo, id_firma = (
                    visit.id_tipo,
                    visit.id_number,
                    visit.id_metodo,
                    visit.id_firma,
                )
                conservar_foto = True
            elif contenido_edicion or foto_info:
                id_tipo, id_number, id_metodo, id_firma = _documento_de_visita(
                    data,
                    original_numero=visit.id_number if mismo_documento else None,
                    tipo_guardado=visit.id_tipo if mismo_documento else None,
                    foto_info=foto_info,
                    evidencia_obligatoria=True,
                    pais=pais,
                )
                # Un código nuevo del mismo documento conserva la foto opcional;
                # si el documento cambia sin foto nueva, la foto anterior se borra.
                conservar_foto = mismo_documento
            else:
                if (data.id_firma or "").strip() or (data.id_metodo or "").strip().lower() in METODOS_EVIDENCIA:
                    raise DocumentoInvalido("error.doc.falta_contenido_o_foto")
                raise DocumentoInvalido("error.api.documento_cambiar_o_registrar")
    except DocumentoInvalido as exc:
        raise HTTPException(400, _detalle_documento(exc)) from exc
    celular_conservado = _conservar_si_igual(
        data.visitor_celular, visit.visitor_celular
    )[0]
    celular = _celular_visitante(
        data.visitor_celular,
        pais=pais,
        original=visit.visitor_celular,
        es_edicion=True,
    )
    cambio_email = "visitor_email" in data.model_fields_set
    email = normalizar_email(data.visitor_email) if cambio_email else visit.visitor_email
    if visit.status in ("pendiente", "dentro"):
        _exigir_contacto_visita(
            celular,
            email,
            conservar_celular=celular_conservado,
            pais=pais,
        )

    cambios = []
    if cambio_email and (email or "") != (visit.visitor_email or ""):
        cambios.append("correo actualizado" if email else "correo eliminado")
    pares = (
        ("nombres", visit.visitor_nombres, nombres),
        ("apellidos", visit.visitor_apellidos, apellidos),
        ("asunto", visit.subject, subject),
        ("ID", visit.id_number, id_number),
        ("Tipo de ID", etiqueta_tipo(visit.id_tipo), etiqueta_tipo(id_tipo)),
        ("Método de ID", etiqueta_metodo(visit.id_metodo), etiqueta_metodo(id_metodo)),
        ("rol", etiqueta_rol_visitante(visit.visitor_role, visit.visitor_role_otro), etiqueta_rol_visitante(visitor_role, visitor_role_otro)),
        ("torre", visit.tower, tower),
        ("apto", visit.apartment, apartment),
        ("celular", visit.visitor_celular, celular),
    )
    for etiqueta, antes, despues in pares:
        if (antes or "") != (despues or ""):
            cambios.append(f"{etiqueta}: '{antes or ''}' → '{despues or ''}'")

    visit.visitor_nombres = nombres
    visit.visitor_apellidos = apellidos
    visit.visitor_name = completo
    visit.subject = subject
    visit.id_number = id_number
    visit.id_tipo = id_tipo
    visit.id_metodo = id_metodo
    visit.id_firma = id_firma
    visit.visitor_role = visitor_role
    visit.visitor_role_otro = visitor_role_otro
    visit.tower = tower
    visit.apartment = apartment
    visit.visitor_celular = celular
    if cambio_email:
        visit.visitor_email = email
    if foto_info:
        _guardar_foto_documento(
            db,
            conjunto_id=visit.conjunto_id,
            entity_type="visita",
            entity_uuid=visit.uuid,
            foto_info=foto_info,
            uploaded_by=user,
        )
        cambios.append("Foto de soporte del documento: actualizada (cifrada, 12 meses)")
    elif not conservar_foto:
        _eliminar_foto_documento(
            db, conjunto_id=visit.conjunto_id, entity_type="visita", entity_uuid=visit.uuid
        )
        cambios.append("Foto de soporte del documento: eliminada")
    _registrar_edicion(db, "visita", visit.uuid, user, cambios)
    db.commit()
    log.info("visita_editada uuid=%s por=%s campos=%s", visit.uuid, user.username, len(cambios))
    return {
        "ok": True,
        "message": i18n.t("api.msg.visita_actualizada"),
        "visit": visit_dict(
            visit, incluir_email=_puede_ver_email_visita(visit, user)
        ),
    }


@router.patch("/packages/{package_uuid}/editar")
def editar_paquete(
    package_uuid: str,
    data: EditarPaqueteIn,
    user: User = Depends(require_api("guarda", "admin")),
    db: Session = Depends(get_db),
):
    """Edita un paquete de tercero mientras sigue en portería. Solo cambia la
    información (nunca confirma la entrega). Mismas reglas de gracia."""
    pkg = objeto_conjunto(db, Package, user, uuid=package_uuid)
    if pkg is None or not pkg.tercero:
        raise HTTPException(404, "Paquete no encontrado o no editable (solo terceros)")
    if pkg.status != "en_porteria":
        raise HTTPException(400, "El paquete ya fue entregado o cancelado: su información ya no se puede editar")
    if not _puede_editar(pkg.delivered_by or pkg.resident_id, pkg.created_at, user):
        if (pkg.delivered_by or pkg.resident_id) != user.id:
            raise HTTPException(403, "Solo quien registró el paquete puede editarlo (o administración)")
        raise HTTPException(400, "Pasó el periodo de gracia de 1 hora; pide a administración que lo edite")

    celular = _celular_whatsapp_paquete(
        data.celular,
        pais=_pais_de_conjunto_id(db, pkg.conjunto_id),
        original=pkg.tercero_celular,
    )
    cambio_email = "email" in data.model_fields_set
    email_nuevo = normalizar_email(data.email) if cambio_email else None
    completo, nombres, apellidos = resolver_nombre(data.nombres, data.apellidos)
    cfg = configuracion_ubicacion(user)
    if cfg["usa_torre"]:
        tower = (data.tower or "").strip().upper() or None
    else:
        # El campo torre no se muestra; un registro existente conserva su torre.
        tower = pkg.tower
    apartment = (data.apartment or "").strip() or None
    if falta_ubicacion(user, tower, apartment):
        raise HTTPException(400, mensaje_ubicacion_obligatoria(user))
    if (cfg["usa_torre"] and len(tower or "") > 10) or len(apartment or "") > 10:
        raise HTTPException(400, mensaje_ubicacion_larga(user))
    description = (data.description or "").strip() or None
    if description and len(description) > 200:
        raise HTTPException(400, "La descripción es demasiado larga")
    try:
        guia = normalizar_guia(data.numero_guia) if data.numero_guia is not None else pkg.numero_guia
    except ValueError as e:
        raise HTTPException(400, getattr(e, "clave", str(e)))

    cambios = []
    pares = (
        ("nombres", pkg.tercero_nombres, nombres),
        ("apellidos", pkg.tercero_apellidos, apellidos),
        ("celular", pkg.tercero_celular, celular),
        ("torre", pkg.tower, tower),
        ("apto", pkg.apartment, apartment),
        ("guía", pkg.numero_guia, guia),
        ("descripción", pkg.description, description),
    )
    for etiqueta, antes, despues in pares:
        if (antes or "") != (despues or ""):
            cambios.append(f"{etiqueta}: '{antes or ''}' → '{despues or ''}'")
    if cambio_email and (pkg.tercero_email or None) != (email_nuevo or None):
        # El correo es PII: la bitácora registra que cambió, nunca su valor.
        cambios.append("correo actualizado")

    pkg.tercero_nombres = nombres
    pkg.tercero_apellidos = apellidos
    pkg.nombre_tercero = completo
    pkg.tercero_celular = celular
    if cambio_email:
        pkg.tercero_email = email_nuevo
        pkg.tercero_email_hash = pii.hmac_campo("email", email_nuevo)
    pkg.tower = tower
    pkg.apartment = apartment
    pkg.description = description
    pkg.numero_guia = guia
    _registrar_edicion(db, "paquete", pkg.uuid, user, cambios)
    db.commit()
    log.info("paquete_editado uuid=%s por=%s campos=%s", pkg.uuid, user.username, len(cambios))
    return {
        "ok": True,
        "message": i18n.t("api.msg.paquete_actualizado"),
        "package": package_dict(pkg, incluir_email_tercero=True),
    }


@router.post("/packages/manual")
def registrar_paquete_tercero(
    data: PackageManualIn,
    background: BackgroundTasks,
    guard: User = Depends(require_api("guarda")),
    db: Session = Depends(get_db),
):
    """Paquete para alguien sin cuenta: llega por transportadora. Se registran los nombres
    y apellidos del destinatario (dos campos, como en la etiqueta) y su destino
    (torre y apartamento si el conjunto usa torre; sin ella, solo apartamento).
    Al reclamar se coteja el nombre con la cédula."""
    nombre, t_nombres, t_apellidos = resolver_nombre(data.nombres, data.apellidos, data.nombre)
    if len(nombre) > 120:
        raise HTTPException(400, "El nombre es demasiado largo")
    cfg = configuracion_ubicacion(guard)
    tower, apartment = normalizar_ubicacion_manual(guard, data.tower, data.apartment)
    if falta_ubicacion(guard, tower, apartment):
        raise HTTPException(400, mensaje_ubicacion_obligatoria(guard))
    if len(tower or "") > 10 or len(apartment or "") > 10:
        raise HTTPException(400, mensaje_ubicacion_larga(guard))
    description = (data.description or "").strip() or None
    if description and len(description) > 200:
        raise HTTPException(400, "La descripción es demasiado larga")
    conjunto_id = exigir_conjunto(guard)
    celular = _celular_whatsapp_paquete(
        data.celular, pais=_pais_de_conjunto_id(db, conjunto_id)
    )
    email = normalizar_email(data.email)
    try:
        numero_guia = normalizar_guia(data.numero_guia)
        foto, mime = decodificar_foto(data.photo_b64)
    except ValueError as e:
        raise HTTPException(400, getattr(e, "clave", str(e)))

    pkg_uuid = str(uuid4())
    foto_bd, foto_clave = almacenamiento.guardar_foto_paquete(
        conjunto_id, pkg_uuid, foto
    )
    pkg = Package(
        conjunto_id=conjunto_id,
        uuid=pkg_uuid,
        short_code=_codigo_unico(db, Package),
        resident_id=guard.id,  # placeholder hasta que administración asigne un residente
        description=description,
        numero_guia=numero_guia,
        photo=foto_bd,
        photo_storage_key=foto_clave,
        photo_mime=mime,
        tercero=True,
        nombre_tercero=nombre,
        tercero_nombres=t_nombres,
        tercero_apellidos=t_apellidos,
        tercero_celular=celular,
        tercero_email=email,
        tercero_email_hash=pii.hmac_campo("email", email),
        tower=tower,
        apartment=apartment,
    )
    db.add(pkg)
    try:
        db.commit()
    except Exception:
        db.rollback()
        if foto_clave:
            try:
                almacenamiento.borrar_objeto(foto_clave)
            except almacenamiento.AlmacenamientoError:
                log.warning("paquete_tercero_foto_huerfana_no_borrada uuid=%s", pkg_uuid)
        raise
    db.refresh(pkg)
    background.add_task(recordatorios.notificar_paquete_tercero, pkg.id)
    log.info(
        "paquete_tercero_registrado nombre=%s por=%s",
        pii.hmac_campo("nombre", nombre),
        pii.hmac_campo("username", guard.username),
    )
    token = sign_package(pkg.uuid)
    lineas = [f"{i18n.t('comun.codigo')}: {pkg.short_code}"]
    destino = texto_destino(guard, tower, apartment)
    if destino:
        lineas.append(destino)
    qr, formato = imagen_codigo_pase(guard, token, pkg.short_code, lineas)
    try:
        aviso = recordatorios.estado_avisos(
            db.get(Conjunto, conjunto_id),
            email=email,
            celular=celular,
            db=db,
        )
    except Exception:
        log.exception("estado_avisos_falló paquete=%s", pkg.id)
        aviso = {}
    return {
        "ok": True,
        "token": token,
        "formato_codigo": formato,
        "qr_data_uri": qr,
        "package": package_dict(pkg, incluir_email_tercero=True),
        "aviso": aviso,
    }


MAX_LARGO_BUSQUEDA_PAQUETES = 80


@router.get("/packages/terceros")
def buscar_paquetes_terceros(
    request: Request,
    q: str = "",
    guard: User = Depends(require_api("guarda")),
    db: Session = Depends(get_db),
):
    """Paquetes sin residente en portería: búsqueda por código, nombre, destino,
    guía, celular o descripción. Un código exacto queda primero."""
    q = q.strip()
    if len(q) > MAX_LARGO_BUSQUEDA_PAQUETES:
        raise HTTPException(400, "La búsqueda es demasiado larga")
    # Límite por ruta y por usuario+IP; incluye la consulta vacía porque esta
    # ruta devuelve los últimos paquetes aunque no haya búsqueda.
    verificar_limite(request, f"buscar-terceros:{guard.id}", 120, 600)
    registrar_intento(request, f"buscar-terceros:{guard.id}")
    query = db.query(Package).filter(
        Package.conjunto_id == exigir_conjunto(guard),
        Package.tercero.is_(True),
        Package.status == "en_porteria",
    )
    cfg = configuracion_ubicacion(guard)
    q_upper = q.upper()
    if q:
        if len(q) < MIN_LARGO_BUSQUEDA:
            encontrados = []
        else:
            candidatos = query.all()
            destino = parse_destino(cfg, q)
            tokens, usar_etiqueta = preparar_consulta(cfg, q)
            encontrados = []
            for p in candidatos:
                coincide_destino = False
                if destino:
                    torre, apto = destino
                    coincide_destino = (
                        (p.tower or "").strip().upper() == torre
                        and pii.normalizar_para_hmac("apartment", p.apartment)
                        == pii.normalizar_para_hmac("apartment", apto)
                    )
                campos = campos_busqueda(
                    cfg,
                    p.tower,
                    p.apartment,
                    extra=[
                        p.short_code,
                        p.numero_guia,
                        p.nombre_tercero,
                        p.tercero_nombres,
                        p.tercero_apellidos,
                        p.tercero_celular,
                        p.description,
                    ],
                    usar_etiqueta=usar_etiqueta,
                )
                if coincide_destino or coincide(normalizar_campos(campos), tokens):
                    encontrados.append(p)
        encontrados.sort(
            key=lambda p: (
                0
                if q_upper and (p.short_code or "").upper() == q_upper
                else 1
                if q_upper and (p.numero_guia or "").upper() == q_upper
                else 2,
                -(p.created_at.timestamp() if p.created_at else 0),
                -p.id,
            )
        )
        encontrados = encontrados[:11]
    else:
        encontrados = (
            query.order_by(Package.created_at.desc(), Package.id.desc())
            .limit(11)
            .all()
        )
    hay_mas = len(encontrados) > 10
    pkgs = encontrados[:10]
    return {
        "ok": True,
        "paquetes": [
            package_dict(
                p,
                include_photo=True,
                incluir_email_tercero=_puede_ver_email_paquete(p, guard),
            )
            for p in pkgs
        ],
        "hay_mas": hay_mas,
    }


class AsignarIn(BaseModel):
    username: str


class EntregarIn(BaseModel):
    cedula: str | None = None  # número del documento de quien reclama (CC, CE o PAS)
    tipo_documento: str | None = None  # CC (por defecto), CE o PAS
    metodo_documento: str | None = None  # manual, pdf417, qr, mrz o foto
    firma_documento: str | None = None  # HMAC del código escaneado o de la foto
    contenido_documento: str | None = None  # contenido leído; el servidor lo analiza y no lo guarda
    foto_documento_b64: str | None = Field(default=None, max_length=3_000_000)
    token: str | None = None  # reclamo firmado escaneado en portería: valida metodo="qr"


class VerificarDocumentoIn(BaseModel):
    tipo: str | None = None
    contenido: str = Field(max_length=LARGO_MAXIMO_CONTENIDO)
    numero: str | None = Field(default=None, max_length=30)


@router.post("/packages/{package_uuid}/asignar")
def asignar_paquete(
    package_uuid: str,
    data: AsignarIn,
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """Administración vincula el paquete con el residente nuevo.

    Si sigue en portería, gana QR y aparece en su app. Si ya se entregó,
    solo queda vinculado el registro para la trazabilidad del dueño real.
    """
    pkg = objeto_conjunto(db, Package, admin, uuid=package_uuid)
    if pkg is None:
        raise HTTPException(404, "Paquete no encontrado")
    if not pkg.tercero:
        raise HTTPException(400, "Este paquete ya tiene residente asignado")
    if pkg.status == "cancelado":
        raise HTTPException(400, "No se puede asignar un paquete cancelado")
    residente = (
        db.query(User)
        .filter(
            User.conjunto_id == exigir_conjunto(admin),
            User.username == data.username.strip().lower(),
            User.role == "residente",
            User.active.is_(True),
        )
        .first()
    )
    if residente is None:
        raise HTTPException(400, "Residente no encontrado o no válido")
    if falta_ubicacion(admin, residente.tower, residente.apartment):
        raise HTTPException(
            400,
            mensaje_ubicacion_faltante(admin, contexto="residente_registrado"),
        )
    cfg = configuracion_ubicacion(admin)
    if cfg["usa_torre"]:
        torre, apto = normalizar_ubicacion(admin, residente.tower, residente.apartment)
    else:
        # Un paquete de tercero pudo traer la torre real en su etiqueta:
        # se conserva esa primero y, si falta, se usa la del residente.
        torre, apto = normalizar_ubicacion_manual(
            admin, pkg.tower or residente.tower, residente.apartment
        )
    pkg.resident_id = residente.id
    pkg.tercero = False
    pkg.tower = torre
    pkg.apartment = apto
    if pkg.status == "en_porteria":
        pkg.short_code = _codigo_unico(db, Package)
    db.commit()
    log.info(
        "paquete_asignado usuario=%s estado=%s por=%s",
        pii.hmac_campo("username", residente.username),
        pkg.status,
        pii.hmac_campo("username", admin.username),
    )
    return {"ok": True, "package": package_dict(pkg)}


@router.post("/packages/{package_uuid}/entregar")
def entregar_paquete(
    package_uuid: str,
    data: EntregarIn | None = None,
    guard: User = Depends(require_api("guarda")),
    db: Session = Depends(get_db),
):
    """Entrega con evidencia: el QR de un residente registrado queda como "qr"
    y exonera al celador ante una disputa. El QR de un paquete de no registrado
    solo valida el paquete: la entrega queda como "busqueda" y exige cédula.
    Sin token queda como "codigo" o "busqueda". Un token alterado invalida la
    entrega."""
    pkg = objeto_conjunto(db, Package, guard, uuid=package_uuid)
    if pkg is None:
        raise HTTPException(404, "Paquete no encontrado")
    if pkg.status != "en_porteria":
        raise HTTPException(400, "Este paquete ya fue entregado o cancelado")
    token = (data.token or "").strip() if data else ""
    if token:
        token_firmado = decode_package_token(token)
        if (
            token_firmado is None
            or token_firmado.uuid != pkg.uuid
            or not token_within_validity(token_firmado, since=pkg.created_at)
        ):
            raise HTTPException(400, "QR de paquete inválido, alterado o fuera de vigencia: no se puede entregar")
    es_seguro = bool(token) and not pkg.tercero
    metodo = "qr" if es_seguro else ("busqueda" if pkg.tercero else "codigo")
    foto_doc = None
    if pkg.tercero:
        # El documento de quien reclama queda como evidencia; se coteja el nombre con la etiqueta.
        contenido_doc = (data.contenido_documento if data else None) or ""
        pais = _pais_de_conjunto_id(db, pkg.conjunto_id)
        perfil_documento = perfil_traducido_seguro(pais)
        try:
            foto_doc = _procesar_foto_documento(
                data.foto_documento_b64 if data else None
            )
            if contenido_doc:
                tipo_doc, numero_doc, metodo_doc, firma_doc = normalizar_documento_con_codigo(
                    tipo=data.tipo_documento if data else None,
                    contenido=contenido_doc,
                    numero=data.cedula if data else None,
                    pais=pais,
                )
            elif foto_doc is not None:
                tipo_doc, numero_doc, metodo_doc, firma_doc = normalizar_documento(
                    tipo=data.tipo_documento if data else None,
                    numero=data.cedula if data else None,
                    metodo="foto",
                    firma=foto_doc[2],
                    pais=pais,
                )
            else:
                if data is not None:
                    try:
                        tipo_valido = normalizar_tipo(data.tipo_documento, pais=pais)
                        normalizar_numero(tipo_valido, data.cedula)
                    except DocumentoInvalido as exc:
                        raise HTTPException(400, _detalle_documento(exc)) from exc
                if (
                    ((data.firma_documento if data else None) or "").strip()
                    or ((data.metodo_documento if data else None) or "").strip().lower()
                    in METODOS_EVIDENCIA
                ):
                    raise DocumentoInvalido("error.doc.falta_contenido_o_foto")
                raise DocumentoInvalido(
                    "error.api.documento_reclamante_escanear",
                    documento=perfil_documento.documento_principal,
                )
        except DocumentoInvalido as exc:
            raise HTTPException(400, _detalle_documento(exc)) from exc
        if not numero_doc:
            raise HTTPException(
                400,
                i18n.t(
                    "error.api.documento_reclamante_requerido",
                    documento=perfil_documento.documento_principal,
                ),
            )
        pkg.cedula_tercero = numero_doc
        pkg.tipo_doc_tercero = tipo_doc
        pkg.metodo_doc_tercero = metodo_doc
        pkg.firma_doc_tercero = firma_doc
        if foto_doc:
            _guardar_foto_documento(
                db,
                conjunto_id=pkg.conjunto_id,
                entity_type="paquete",
                entity_uuid=pkg.uuid,
                foto_info=foto_doc,
                uploaded_by=guard,
            )
    pkg.status = "entregado"
    pkg.delivered_at = utcnow()
    pkg.delivered_by = guard.id
    pkg.metodo_entrega = metodo
    pkg.photo_delete_after = utcnow() + timedelta(days=DIAS_FOTO_ENTREGADA)
    db.commit()
    log.info(
        "paquete_entregado codigo=%s por=%s metodo=%s",
        pkg.short_code or "sin_codigo",
        pii.hmac_campo("username", guard.username),
        metodo,
    )
    return {"ok": True, "package": package_dict(pkg)}


def _numero_documento_coincide(guardado: str | None, actual: str | None, tipo: str) -> bool:
    """Compara números normalizando el guardado (puede venir de un registro legado)."""
    if not actual:
        return False
    raw_guardado = (guardado or "").strip()
    try:
        guardado_norm = normalizar_numero(tipo, raw_guardado)
    except DocumentoInvalido:
        guardado_norm = raw_guardado
    try:
        actual_norm = normalizar_numero(tipo, actual)
    except DocumentoInvalido:
        actual_norm = None
    return bool(actual_norm) and actual_norm == guardado_norm


@router.post("/packages/{package_uuid}/verificar-documento")
def verificar_documento_paquete(
    package_uuid: str,
    data: VerificarDocumentoIn,
    user: User = Depends(require_api("guarda", "admin")),
    db: Session = Depends(get_db),
):
    """Re-analiza un documento presentado y lo compara con la evidencia de la entrega.

    Solo disponible para documentos recibidos por código; un número digitado a
    mano no tiene firma que comparar. Cada verificación se agrega al historial
    append-only `package_document_checks`.
    """
    pkg = objeto_conjunto(db, Package, user, uuid=package_uuid)
    if pkg is None:
        raise HTTPException(404, "Paquete no encontrado")
    if not pkg.delivered_at or not pkg.cedula_tercero:
        raise HTTPException(400, "Este paquete no tiene un documento de quien reclama registrado")
    metodo_guardado = (pkg.metodo_doc_tercero or "").strip().lower()
    if not pkg.firma_doc_tercero or metodo_guardado not in METODOS_CODIGO:
        if metodo_guardado == "foto":
            mensaje = i18n.t("error.api.ver_no_verificable_foto")
        else:
            mensaje = i18n.t("error.api.ver_no_verificable_manual")
        return {
            "ok": True,
            "verificable": False,
            "coincide": False,
            "tipo": pkg.tipo_doc_tercero or "CC",
            "metodo": metodo_guardado or "manual",
            "mensaje": mensaje,
        }
    try:
        resultado = analizar_codigo(
            data.tipo or pkg.tipo_doc_tercero or "CC",
            data.contenido,
            pais=_pais_de_conjunto_id(db, pkg.conjunto_id),
            tipo_guardado=pkg.tipo_doc_tercero,
        )
    except DocumentoInvalido as exc:
        raise HTTPException(400, _detalle_documento(exc))
    tipo_esperado = (pkg.tipo_doc_tercero or "CC").upper()
    tipo_ok = resultado["tipo"] == tipo_esperado
    formato = resultado["formato"]
    formato_ok = formato == (pkg.metodo_doc_tercero or "").strip().lower()
    firma_legada = False
    firma_ok = firmas_coinciden(pkg.firma_doc_tercero, resultado["firma"])
    if not firma_ok and formato_ok:
        # Compatibilidad con firmas del contenido crudo guardadas antes de la
        # firma canónica (PR #206), solo con el mismo método y texto exacto.
        firma_legada = firmas_coinciden(pkg.firma_doc_tercero, firma_codigo(data.contenido))
        firma_ok = firma_legada
    if not firma_ok and formato_ok and formato == "mrz":
        mrz_legado = parse_mrz(data.contenido)
        formato_legado = mrz_legado.get("mrz_formato") if mrz_legado else None
        numero_legado = mrz_legado.get("numero") if mrz_legado else None
        if (
            formato_legado
            and numero_legado
            and firmas_coinciden(
                pkg.firma_doc_tercero,
                firma_codigo(f"mrz\n{formato_legado}\n{numero_legado}"),
            )
        ):
            firma_ok = True
            firma_legada = True
    numero = resultado.get("numero")
    numero_presentado = numero
    numero_ok = None
    escrito = (data.numero or "").strip() if formato == "qr" else ""
    if formato == "qr":
        if escrito:
            try:
                escrito_norm = normalizar_numero(tipo_esperado, escrito)
            except DocumentoInvalido:
                escrito_norm = None
            numero_presentado = escrito_norm or escrito[:30]
            numero_ok = _numero_documento_coincide(pkg.cedula_tercero, escrito_norm, tipo_esperado)
        else:
            numero_presentado = None
    elif numero is not None:
        numero_ok = _numero_documento_coincide(pkg.cedula_tercero, numero, tipo_esperado)
    base_ok = bool(firma_ok and tipo_ok and formato_ok)
    requiere_numero = bool(base_ok and formato == "qr" and not escrito)
    coincide = bool(base_ok and not requiere_numero and numero_ok is True)
    if requiere_numero:
        mensaje = i18n.t("error.api.ver_requiere_numero")
    elif coincide:
        mensaje = i18n.t("error.api.ver_coincide")
    elif not formato_ok:
        mensaje = i18n.t("error.api.ver_otro_formato")
    elif not tipo_ok:
        mensaje = i18n.t("error.api.ver_otro_tipo")
    elif not firma_ok:
        mensaje = i18n.t("error.api.ver_firma_no_coincide")
    elif numero_ok is False:
        if formato == "qr":
            mensaje = i18n.t("error.api.ver_numero_no_coincide_qr")
        else:
            mensaje = i18n.t("error.api.ver_numero_no_coincide_codigo")
    else:
        mensaje = i18n.t("error.api.ver_no_coincide")
    if requiere_numero:
        return {
            "ok": True,
            "verificable": True,
            "coincide": False,
            "requiere_numero": True,
            "firma_coincide": firma_ok,
            "firma_legada": firma_legada,
            "tipo_coincide": tipo_ok,
            "formato_coincide": formato_ok,
            "numero_coincide": numero_ok,
            "formato": formato,
            "tipo": resultado["tipo"],
            "numero": numero_presentado,
            "nombre_completo": resultado.get("nombre_completo"),
            "mensaje": mensaje,
        }
    db.add(
        PackageDocumentCheck(
            conjunto_id=pkg.conjunto_id,
            package_id=pkg.id,
            package_uuid=pkg.uuid,
            verifier_id=user.id,
            formato=resultado["formato"],
            coincide=coincide,
        )
    )
    _registrar_edicion(
        db,
        "paquete",
        pkg.uuid,
        user,
        [
            f"cotejo de documento: {'coincide' if coincide else 'no coincide'} "
            f"({resultado['formato']}{' · firma legada' if firma_legada else ''})"
        ],
    )
    db.commit()
    log.info(
        "paquete_documento_verificado uuid=%s por=%s coincide=%s formato=%s legada=%s",
        pkg.uuid, user.username, coincide, formato, firma_legada,
    )
    return {
        "ok": True,
        "verificable": True,
        "coincide": coincide,
        "requiere_numero": False,
        "firma_coincide": firma_ok,
        "firma_legada": firma_legada,
        "tipo_coincide": tipo_ok,
        "formato_coincide": formato_ok,
        "numero_coincide": numero_ok,
        "formato": formato,
        "tipo": resultado["tipo"],
        "numero": numero_presentado,
        "nombre_completo": resultado.get("nombre_completo"),
        "mensaje": mensaje,
    }


@router.post("/packages/{package_uuid}/cancelar")
def cancelar_paquete(
    package_uuid: str,
    guard: User = Depends(require_api("guarda")),
    db: Session = Depends(get_db),
):
    """Registro erróneo: cancela y borra la foto de inmediato."""
    pkg = objeto_conjunto(db, Package, guard, uuid=package_uuid)
    if pkg is None:
        raise HTTPException(404, "Paquete no encontrado")
    if pkg.status != "en_porteria":
        raise HTTPException(400, "Solo se puede cancelar un paquete en portería")
    pkg.status = "cancelado"
    if pkg.photo_storage_key:
        almacenamiento.encolar_borrado_storage(db, [pkg.photo_storage_key])
    pkg.photo = None
    pkg.photo_storage_key = None
    pkg.photo_mime = None
    db.commit()
    log.info("paquete_cancelado codigo=%s por=%s", pkg.short_code, guard.username)
    return {"ok": True, "package": package_dict(pkg)}


@router.get("/packages/mine")
def mis_paquetes(user: User = Depends(require_api("residente")), db: Session = Depends(get_db)):
    """Lista los últimos paquetes del residente.

    `qr_data_uri` y `formato_codigo` pueden ser `null` si falta un código corto
    legado; en ese caso `codigo_error` trae la clave de catálogo del motivo.
    """
    pkgs = (
        db.query(Package)
        .filter(Package.conjunto_id == user.conjunto_id, Package.resident_id == user.id)
        .order_by(Package.id.desc())
        .limit(20)
        .all()
    )
    asignados = asegurar_codigos_paquetes(db, pkgs)
    if asignados:
        db.commit()
    ids_en_porteria = [p.id for p in pkgs if p.status == "en_porteria"]
    fotos_en_porteria: dict[int, bytes] = {}
    if ids_en_porteria:
        for pid, foto_bd, clave_s3 in (
            db.query(Package.id, Package.photo, Package.photo_storage_key)
            .filter(
                Package.id.in_(ids_en_porteria),
                or_(
                    Package.photo_storage_key.isnot(None),
                    Package.photo.isnot(None),
                ),
            )
            .all()
        ):
            try:
                descifrada = almacenamiento.leer_foto_paquete_por_clave(clave_s3, foto_bd)
            except (almacenamiento.AlmacenamientoError, pii.PiiDescifradoError):
                log.warning("foto_paquete_storage_ilegible id=%s", pid)
                descifrada = None
            if descifrada:
                fotos_en_porteria[pid] = descifrada
    out = []
    pendientes = 0
    for p in pkgs:
        d = package_dict(p, para_residente=True)
        d["codigo_error"] = None
        if p.status == "en_porteria":
            pendientes += 1
            foto_bytes = fotos_en_porteria.get(p.id)
            if isinstance(foto_bytes, (bytes, bytearray)) and foto_bytes:
                d["photo_data_uri"] = f"data:{p.photo_mime};base64," + base64.b64encode(foto_bytes).decode()
            codigo_uri, formato, codigo_error = imagen_paquete_residente(user, p, "lista")
            d["qr_data_uri"] = codigo_uri
            d["formato_codigo"] = formato
            d["codigo_error"] = codigo_error
        out.append(d)
    return {"ok": True, "pendientes": pendientes, "packages": out}


@router.get("/packages/{package_uuid}/pass")
def paquete_pass(
    package_uuid: str,
    user: User = Depends(require_api("residente", "guarda", "admin")),
    db: Session = Depends(get_db),
):
    """QR de reclamo del paquete. El residente ve el suyo; administración puede
    re-mostrarlo (p. ej. perdido el WhatsApp). El guarda solo el de no
    registrados, que es quien debe reenviarles el QR de reclamo: el QR de un
    paquete de residente es su evidencia de entrega y no lo puede generar
    quien lo entrega."""
    pkg = objeto_conjunto(db, Package, user, uuid=package_uuid)
    if pkg is None:
        raise HTTPException(404, "Paquete no encontrado")
    if user.role == "residente" and pkg.resident_id != user.id:
        raise HTTPException(404, "Paquete no encontrado")
    if user.role == "guarda" and not pkg.tercero:
        raise HTTPException(403, "error.api.qr_solo_residente_admin")
    if pkg.status != "en_porteria":
        raise HTTPException(400, "Este paquete ya fue entregado o cancelado")
    asignado = asegurar_codigo_paquete(db, pkg)
    if asignado:
        db.commit()
    token = sign_package(pkg.uuid)
    lineas = []
    if pkg.short_code:
        lineas.append(f"{i18n.t('comun.codigo')}: {pkg.short_code}")
    destino = texto_destino(user, pkg.tower, pkg.apartment, mostrar_torre=True)
    if destino:
        lineas.append(destino)
    codigo_uri, formato = imagen_codigo_pase(user, token, pkg.short_code, lineas)
    conjunto = db.get(Conjunto, pkg.conjunto_id)
    residente = None
    if not pkg.tercero:
        residente = db.get(User, pkg.resident_id)
    puede_reenviar = not (
        user.role == "guarda" and not _puede_ver_email_paquete(pkg, user)
    )
    return {
        "ok": True,
        "token": token,
        "formato_codigo": formato,
        "qr_data_uri": codigo_uri,
        "aviso": recordatorios.estado_aviso_paquete(
            pkg, conjunto, residente=residente, db=db
        ),
        "tiene_email": puede_reenviar and (
            bool(pkg.tercero_email)
            if pkg.tercero
            else bool(getattr(residente, "email", None))
        ),
        "package": package_dict(
            pkg,
            include_photo=True,
            para_residente=user.role == "residente",
            incluir_email_tercero=_puede_ver_email_paquete(pkg, user),
        ),
    }


@router.post("/packages/{package_uuid}/enviar-correo")
def enviar_correo_paquete(
    package_uuid: str,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(require_api("residente", "guarda", "admin")),
    db: Session = Depends(get_db),
):
    """Reenvía el pase o código de reclamo al contacto guardado del paquete."""
    verificar_limite(request, "pase-paquete-correo", 10, 600)
    registrar_intento(request, "pase-paquete-correo")
    pkg = objeto_conjunto(db, Package, user, uuid=package_uuid)
    if pkg is None:
        raise HTTPException(404, "Paquete no encontrado")
    if user.role == "residente" and pkg.resident_id != user.id:
        raise HTTPException(404, "Paquete no encontrado")
    if user.role == "guarda" and not pkg.tercero:
        raise HTTPException(403, "error.api.qr_solo_residente_admin")
    if user.role == "guarda" and not _puede_ver_email_paquete(pkg, user):
        raise HTTPException(403, "error.api.sin_permiso")
    if pkg.status != "en_porteria":
        raise HTTPException(400, "error.api.pase_usado_o_cancelado")
    if pkg.tercero:
        email_bruto = pkg.tercero_email
    else:
        residente = db.get(User, pkg.resident_id)
        if residente is None or residente.conjunto_id != pkg.conjunto_id:
            raise HTTPException(404, "Paquete no encontrado")
        email_bruto = residente.email
    try:
        correo = normalizar_email(email_bruto)
    except ContactoInvalido:
        correo = None
    if not correo:
        raise HTTPException(400, "error.api.correo_sin_destinatario")
    conjunto = db.get(Conjunto, pkg.conjunto_id)
    estado = recordatorios.estado_correo(conjunto, email=correo, db=db)
    if estado != recordatorios.AVISO_PROGRAMADO:
        raise _error_canal_correo(estado)
    asignado = asegurar_codigo_paquete(db, pkg)
    if asignado:
        db.commit()
    espera = _reservar_cupo_correo(
        user, pkg.conjunto_id, f"paquete:{pkg.id}"
    )
    if espera is not None:
        raise HTTPException(
            429,
            "error.api.demasiados_intentos",
            headers={"Retry-After": str(max(1, espera))},
        )
    background.add_task(
        recordatorios.notificar_paquete_correo_manual,
        pkg.id,
        idioma=_idioma_actor(user),
    )
    return {"ok": True, "aviso": {"email": recordatorios.AVISO_PROGRAMADO}}


@router.post("/packages/{package_uuid}/confirmar")
def confirmar_paquete(
    package_uuid: str,
    user: User = Depends(require_api("residente")),
    db: Session = Depends(get_db),
):
    pkg = db.query(Package).filter(Package.uuid == package_uuid).first()
    if pkg is None or pkg.resident_id != user.id:
        raise HTTPException(404, "Paquete no encontrado")
    if pkg.status != "entregado":
        raise HTTPException(400, "Solo se puede confirmar un paquete entregado")
    pkg.status = "confirmado"
    pkg.confirmed_at = utcnow()
    db.commit()
    return {"ok": True, "package": package_dict(pkg, para_residente=user.role == "residente")}


@router.post("/packages/{package_uuid}/disputar")
def disputar_paquete(
    package_uuid: str,
    user: User = Depends(require_api("residente")),
    db: Session = Depends(get_db),
):
    pkg = db.query(Package).filter(Package.uuid == package_uuid).first()
    if pkg is None or pkg.resident_id != user.id:
        raise HTTPException(404, "Paquete no encontrado")
    if pkg.status != "entregado":
        raise HTTPException(400, "Solo se puede disputar un paquete entregado")
    pkg.status = "disputa"
    db.commit()
    log.info("paquete_disputado uuid=%s por=%s", pkg.uuid, user.username)
    return {"ok": True, "package": package_dict(pkg, para_residente=True)}


@router.post("/packages/{package_uuid}/resolver")
def resolver_disputa(
    package_uuid: str,
    user: User = Depends(require_api("residente", "guarda", "admin")),
    db: Session = Depends(get_db),
):
    """Resolución de una disputa a dos partes: portería (guarda o admin) y residente
    deben aceptar. Cuando ambos confirman, el paquete queda como recibido."""
    pkg = objeto_conjunto(db, Package, user, uuid=package_uuid)
    if pkg is None:
        raise HTTPException(404, "Paquete no encontrado")
    if pkg.status != "disputa":
        raise HTTPException(400, "Solo un paquete en disputa se puede resolver")
    if user.role == "residente" and pkg.resident_id != user.id:
        raise HTTPException(403, "Solo el residente del paquete puede resolver su disputa")

    exonera = pkg.metodo_entrega == "qr" and not pkg.tercero
    ambos = pkg.resuelta_porteria and pkg.resuelta_residente
    if ambos:
        # Estado legado o de carrera: ambas partes ya aceptaron pero faltaba
        # sellar el cierre. Solo portería/admin puede completar la transición;
        # el residente no debe cerrar una disputa ya confirmada por ambas.
        if user.role == "residente":
            raise HTTPException(
                400,
                "La disputa ya tiene ambas confirmaciones; falta el cierre de portería",
            )
        pkg.status = "confirmado"
        if pkg.confirmed_at is None:
            pkg.confirmed_at = utcnow()
        if pkg.resuelta_at is None:
            pkg.resuelta_at = utcnow()
        cambios = [
            f"disputa: cierre completado por portería ({user.username}) "
            "tras confirmaciones de ambas partes"
        ]
        if exonera:
            cambios.append("entrega verificada por QR (responsabilidad del residente)")
        _registrar_edicion(db, "paquete", pkg.uuid, user, cambios)
        log.info(
            "disputa_resuelta uuid=%s por=%s metodo=%s",
            pkg.uuid,
            user.username,
            pkg.metodo_entrega,
        )
    else:
        if user.role == "residente":
            if pkg.resuelta_residente:
                raise HTTPException(400, "Ya confirmaste la resolución; falta la otra parte")
            pkg.resuelta_residente = True
            lado = "residente"
        else:
            if pkg.resuelta_porteria:
                raise HTTPException(400, "Portería ya confirmó la resolución; falta el residente")
            pkg.resuelta_porteria = True
            lado = "portería"
        cambios = [f"disputa: aceptada por {lado} ({user.username})"]
        if exonera:
            # solo el QR del residente registrado exonera al celador
            cambios.append("entrega verificada por QR (responsabilidad del residente)")
        _registrar_edicion(db, "paquete", pkg.uuid, user, cambios)
        ambos = pkg.resuelta_porteria and pkg.resuelta_residente
        if ambos:
            pkg.status = "confirmado"
            pkg.confirmed_at = utcnow()
            pkg.resuelta_at = utcnow()
            log.info(
                "disputa_resuelta uuid=%s por=%s metodo=%s",
                pkg.uuid,
                user.username,
                pkg.metodo_entrega,
            )
    db.commit()
    zona = zona_horaria_efectiva(conjunto_activo(user))
    return {
        "ok": True,
        "resuelta": ambos,
        "exonera": exonera,
        "estado_caso": estado_caso(pkg),
        "resuelta_at_label": etiqueta_fecha_local(pkg.resuelta_at, zona),
        "package": package_dict(pkg, para_residente=user.role == "residente"),
    }


@router.get("/admin/disputas/{package_uuid}")
def detalle_disputa_admin(
    package_uuid: str,
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """Detalle de un caso de disputa del conjunto de administración.

    Un uuid de otro conjunto no existe (404). Solo devuelve casos abiertos o
    resueltos y el historial de ediciones acotado al paquete; las fotos siguen
    por sus endpoints con control de retención y rol.
    """
    cid = exigir_conjunto(admin)
    pkg = objeto_conjunto(db, Package, admin, uuid=package_uuid)
    if pkg is None or (pkg.status != "disputa" and pkg.resuelta_at is None):
        raise HTTPException(404, "Paquete no encontrado")
    item = paquetes_con_nombres(db, [pkg], cid)[0]
    logs = (
        db.query(EditLog)
        .options(joinedload(EditLog.editor))
        .filter(
            EditLog.conjunto_id == cid,
            EditLog.entity_type == "paquete",
            EditLog.entity_uuid == pkg.uuid,
        )
        .order_by(EditLog.id.desc())
        .limit(200)
        .all()
    )
    zona = zona_horaria_efectiva(conjunto_activo(admin))
    return {"ok": True, "caso": datos_caso_api(item, logs, zona)}


@router.post("/users/{user_id}/toggle")
def toggle_user(
    user_id: int,
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    user = usuario_conjunto(db, user_id, admin)
    if user.id == admin.id:
        raise HTTPException(400, "No puedes desactivar tu propia cuenta")
    inv = db.query(Invitation).filter(Invitation.user_id == user.id).first()
    if inv is not None and inv.used_at is None:
        raise HTTPException(
            400,
            "La cuenta está pendiente de aceptar la invitación; comparte o regenera el enlace",
        )
    user.active = not user.active
    if not user.active:
        cerrar_sesion_vigente(user)
    db.commit()
    log.info("cuenta_%s username=%s por=%s", "activada" if user.active else "desactivada", user.username, admin.username)
    return {"ok": True, "active": user.active}


@router.delete("/users/{user_id}")
def eliminar_usuario(
    user_id: int,
    admin: User = Depends(require_api("admin")),
    db: Session = Depends(get_db),
):
    """Borra una cuenta solo si no tiene historial: visitas, paquetes y control
    de ediciones la referencian por FK y preservarlos exige no borrarla. Con
    historial, la alternativa es desactivarla."""
    user = usuario_conjunto(db, user_id, admin)
    if user.id == admin.id:
        raise HTTPException(400, "No puedes borrar tu propia cuenta")
    if user.role == "admin":
        raise HTTPException(
            400,
            "Una cuenta de administración no se borra: desactívala en su lugar",
        )
    visitas = (
        db.query(Visit)
        .filter(
            or_(
                Visit.resident_id == user.id,
                Visit.entry_guard_id == user.id,
                Visit.exit_guard_id == user.id,
            )
        )
        .count()
    )
    paquetes = (
        db.query(Package)
        .filter(or_(Package.resident_id == user.id, Package.delivered_by == user.id))
        .count()
    )
    ediciones = db.query(EditLog).filter(EditLog.editor_id == user.id).count()
    if visitas or paquetes or ediciones:
        partes = []
        if visitas:
            partes.append(f"{visitas} visitas")
        if paquetes:
            partes.append(f"{paquetes} paquetes")
        if ediciones:
            partes.append(f"{ediciones} ediciones")
        raise HTTPException(
            400,
            i18n.t("error.api.historial_no_borrar", partes=", ".join(partes)),
        )
    username = user.username
    # NotificationLog cuelga de Package, no de User: la comprobación de
    # paquetes de arriba garantiza que no queden avisos huérfanos.
    # La invitación referencia la cuenta con FK única: se borra primero.
    db.query(Invitation).filter(Invitation.user_id == user.id).delete(synchronize_session=False)
    db.delete(user)
    db.commit()
    log.info("cuenta_eliminada username=%s por=%s", username, admin.username)
    return {"ok": True}


# --- Plataforma (superadministrador) -----------------------------------------
# El superadministrador crea organizaciones, conjuntos y administradores por
# invitación. No consulta datos operativos: aquí no hay visitas, paquetes,
# residentes ni piscina.


class OrganizacionIn(BaseModel):
    nombre: str


class ConjuntoIn(BaseModel):
    organization_id: int
    nombre: str
    codigo: str
    pais: str | None = None  # ISO 3166-1 alfa-2; omitido = CO por compatibilidad


class ConjuntoPatchIn(BaseModel):
    nombre: str | None = None
    codigo: str | None = None
    activo: bool | None = None
    pais: str | None = None
    organization_id: int | None = None


class AdminIn(BaseModel):
    nombres: str
    apellidos: str
    username: str
    celular: str | None = None
    email: str | None = None
    organization_id: int | None = None


class EstadoAdminIn(BaseModel):
    activo: bool


def _texto(valor: str, campo: str, minimo: int, maximo: int) -> str:
    """Texto obligatorio con largo acotado; 400 con el nombre del campo."""
    texto = (valor or "").strip()
    if not minimo <= len(texto) <= maximo:
        raise HTTPException(
            400,
            i18n.t("error.api.campo_longitud", campo=campo, minimo=minimo, maximo=maximo),
        )
    return texto


def _admin_de_plataforma(db: Session, user_id: int) -> User:
    """Administrador de conjunto, con su conjunto cargado; otro rol es 404."""
    user = (
        db.query(User)
        .options(joinedload(User.conjunto))
        .filter(User.id == user_id)
        .first()
    )
    if user is None or user.role != "admin" or user.conjunto_id is None:
        raise HTTPException(404, "Administrador no encontrado")
    return user


def _conjunto_o_404(db: Session, conjunto_id: int) -> Conjunto:
    conjunto = db.get(Conjunto, conjunto_id)
    if conjunto is None:
        raise HTTPException(404, "Conjunto no encontrado")
    return conjunto


def _respuesta_busqueda_plataforma(
    request: Request,
    admin_id: int,
    clave_limite: str,
    q: str,
    buscar_fn,
) -> JSONResponse:
    """Patrón compartido para búsquedas remotas de combobox en /plataforma (#460)."""
    consulta = (q or "").strip()
    if len(consulta) > plataforma_catalogo.MAX_LARGO_CONSULTA:
        raise HTTPException(400, i18n.t("error.api.busqueda_larga"))
    clave = f"{clave_limite}:{admin_id}"
    verificar_limite(request, clave, 240, 60)
    registrar_intento(request, clave)
    items, has_more = buscar_fn(
        consulta, limite=plataforma_catalogo.MAX_BUSQUEDA_REMOTA
    )
    return JSONResponse(
        {"ok": True, "items": items, "has_more": bool(has_more)},
        headers={"Cache-Control": "private, no-store"},
    )


@router.get("/plataforma/organizaciones/buscar")
def buscar_organizaciones_plataforma(
    request: Request,
    q: str = "",
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Búsqueda acotada (LIMIT 20 + has_more) de organizaciones para combobox remoto (#460/#466)."""
    return _respuesta_busqueda_plataforma(
        request,
        admin.id,
        "plataforma-buscar-orgs",
        q,
        lambda texto, limite: plataforma_catalogo.buscar_organizaciones_remoto_pagina(
            db, texto, limite=limite
        ),
    )


@router.get("/plataforma/conjuntos/buscar")
def buscar_conjuntos_plataforma(
    request: Request,
    q: str = "",
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Búsqueda acotada (LIMIT 20 + has_more) de conjuntos para combobox remoto (#460/#466)."""
    return _respuesta_busqueda_plataforma(
        request,
        admin.id,
        "plataforma-buscar-conjuntos",
        q,
        lambda texto, limite: plataforma_catalogo.buscar_conjuntos_remoto_pagina(
            db, texto, limite=limite
        ),
    )


@router.post("/plataforma/organizaciones")
def crear_organizacion(
    data: OrganizacionIn,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    nombre = _texto(data.nombre, i18n.t("error.api.nombre_organizacion"), 2, 120)
    if db.query(Organization).filter(func.lower(Organization.name) == nombre.lower()).first():
        raise HTTPException(400, "Ya existe una organización con ese nombre")
    org = Organization(name=nombre)
    db.add(org)
    try:
        db.flush()
        org.code = generar_codigo_organizacion_unico(db, org.name, org.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "Ya existe una organización con ese nombre")
    db.refresh(org)
    # Una organización no tiene conjunto: solo queda el log estructurado.
    log.info("plataforma_organizacion_creada id=%s nombre=%s por=%s", org.id, org.name, admin.username)
    return {"ok": True, "organization": {"id": org.id, "name": org.name, "code": org.code}}


@router.patch("/plataforma/organizaciones/{organization_id}")
def editar_organizacion(
    organization_id: int,
    data: OrganizacionIn,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Renombra la organización; el nombre es único sin distinguir mayúsculas."""
    org = db.get(Organization, organization_id)
    if org is None:
        raise HTTPException(404, "Organización no encontrada")
    nombre = _texto(data.nombre, i18n.t("error.api.nombre_organizacion"), 2, 120)
    if nombre == org.name:
        return {"ok": True, "organization": {"id": org.id, "name": org.name}}
    repetido = (
        db.query(Organization)
        .filter(Organization.id != org.id, func.lower(Organization.name) == nombre.lower())
        .first()
    )
    if repetido:
        raise HTTPException(400, "Ya existe una organización con ese nombre")
    anterior = org.name
    org.name = nombre
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "Ya existe una organización con ese nombre")
    log.info(
        "plataforma_organizacion_editada id=%s antes=%s ahora=%s por=%s",
        org.id,
        anterior,
        nombre,
        admin.username,
    )
    return {"ok": True, "organization": {"id": org.id, "name": org.name}}


@router.post("/plataforma/organizaciones/{organization_id}/marca")
def actualizar_marca_organizacion(
    organization_id: int,
    request: Request,
    tema: str | None = Form(None),
    quitar_logo: bool = Form(False),
    archivo: UploadFile | None = File(None),
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Guarda la marca base de la Organización (solo superadministrador).

    La base aplica a todos sus Conjuntos, pasados, presentes y futuros, salvo
    los que tengan override propio. Acepta multipart para guardar tema y logo
    en la misma transacción y deja auditoría propia de Organización.
    """
    origen.exigir_origen(request, db, clave_error="error.origen_no_permitido")
    org = db.get(Organization, organization_id)
    if org is None:
        raise HTTPException(404, "Organización no encontrada")
    try:
        marca.validar_conflicto_logo(archivo is not None, bool(quitar_logo))
        datos_logo = marca.procesar_logo(archivo) if archivo is not None else None
        tema_cambio = marca.SIN_CAMBIO if tema is None else tema
        estado, cambios = marca.actualizar_marca_organizacion(
            db,
            org,
            actor=admin,
            tema=tema_cambio,
            logo=datos_logo,
            quitar_logo=bool(quitar_logo),
        )
    except marca.MarcaInvalida as exc:
        db.rollback()
        raise HTTPException(400, str(exc))
    if cambios:
        try:
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            log.exception("marca_organizacion_guardar_error org=%s", org.id)
            raise HTTPException(500, i18n.t("error.marca.guardar_organizacion"))
    return {"ok": True, **estado}


@router.post("/plataforma/conjuntos")
def crear_conjunto(
    data: ConjuntoIn,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    org = db.get(Organization, data.organization_id)
    if org is None:
        raise HTTPException(404, "Organización no encontrada")
    nombre = _texto(data.nombre, i18n.t("error.api.nombre_conjunto"), 2, 120)
    try:
        codigo = validar_codigo(data.codigo)
    except ValueError as e:
        raise HTTPException(400, str(e))
    try:
        # En el alta, omitir pais mantiene compatibilidad; un vacío explícito
        # se valida igual que en la edición.
        pais = PAIS_DEFECTO if data.pais is None else validar_codigo_pais(data.pais)
    except PaisInvalido as e:
        raise HTTPException(400, str(e))
    if (
        db.query(Conjunto)
        .filter(Conjunto.organization_id == org.id, func.lower(Conjunto.name) == nombre.lower())
        .first()
    ):
        raise HTTPException(400, "Ese conjunto ya existe en la organización")
    if (
        db.query(Conjunto).filter(func.lower(Conjunto.code) == codigo).first()
        or organizacion_por_codigo(db, codigo) is not None
    ):
        raise HTTPException(400, "Ese código ya está en uso")
    conjunto = Conjunto(organization_id=org.id, name=nombre, code=codigo, pais=pais, active=True)
    db.add(conjunto)
    try:
        db.flush()
        _registrar_edicion(
            db,
            "conjunto",
            str(conjunto.id),
            admin,
            [f"conjunto creado: {nombre} ({codigo}, {pais})"],
            conjunto_id=conjunto.id,
        )
        db.commit()
    except IntegrityError:
        # Dos altas simultáneas con el mismo nombre o código: gana la de la BD.
        db.rollback()
        raise HTTPException(400, "Ese nombre o código de conjunto ya está en uso")
    db.refresh(conjunto)
    log.info(
        "plataforma_conjunto_creado id=%s nombre=%s codigo=%s pais=%s por=%s",
        conjunto.id,
        nombre,
        codigo,
        pais,
        admin.username,
    )
    return {
        "ok": True,
        "conjunto": {
            "id": conjunto.id,
            "name": conjunto.name,
            "code": conjunto.code,
            "pais": conjunto.pais,
            "active": conjunto.active,
        },
    }


@router.patch("/plataforma/conjuntos/{conjunto_id}")
def editar_conjunto(
    conjunto_id: int,
    data: ConjuntoPatchIn,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    conjunto = _conjunto_o_404(db, conjunto_id)
    if (
        data.organization_id is not None
        and conjunto.organization_id != data.organization_id
    ):
        raise HTTPException(404, "Conjunto no encontrado")
    if data.nombre is None and data.codigo is None and data.activo is None and data.pais is None:
        raise HTTPException(400, "error.api.campos_conjunto_requeridos")
    cambios = []
    if data.nombre is not None:
        nombre = _texto(data.nombre, i18n.t("error.api.nombre_conjunto"), 2, 120)
        if nombre != conjunto.name:
            repetido = (
                db.query(Conjunto)
                .filter(
                    Conjunto.organization_id == conjunto.organization_id,
                    Conjunto.id != conjunto.id,
                    func.lower(Conjunto.name) == nombre.lower(),
                )
                .first()
            )
            if repetido:
                raise HTTPException(400, "Ese conjunto ya existe en la organización")
            cambios.append(f"nombre: '{conjunto.name}' → '{nombre}'")
            conjunto.name = nombre
    if data.codigo is not None:
        try:
            codigo = validar_codigo(data.codigo)
        except ValueError as e:
            raise HTTPException(400, str(e))
        if codigo != conjunto.code:
            if (
                db.query(Conjunto)
                .filter(Conjunto.id != conjunto.id, func.lower(Conjunto.code) == codigo)
                .first()
                or organizacion_por_codigo(db, codigo) is not None
            ):
                raise HTTPException(400, "Ese código ya está en uso")
            cambios.append(f"código: '{conjunto.code}' → '{codigo}'")
            conjunto.code = codigo
    if data.activo is not None and data.activo != conjunto.active:
        cambios.append(f"activo: {conjunto.active} → {data.activo}")
        conjunto.active = data.activo
    if data.pais is not None:
        try:
            pais = validar_codigo_pais(data.pais)
        except PaisInvalido as e:
            raise HTTPException(400, str(e))
        if pais != conjunto.pais:
            cambios.append(f"país: '{conjunto.pais}' → '{pais}'")
            conjunto.pais = pais
            zona_guardada = (conjunto.zona_horaria or "").strip()
            if zona_guardada and zona_guardada not in ZONAS_POR_PAIS.get(pais, ()):
                cambios.append(
                    f"zona horaria: '{zona_guardada}' → automática "
                    f"(no pertenece al catálogo de {pais})"
                )
                conjunto.zona_horaria = None
    if not cambios:
        return {
            "ok": True,
            "conjunto": {
                "id": conjunto.id,
                "name": conjunto.name,
                "code": conjunto.code,
                "pais": conjunto.pais,
                "active": conjunto.active,
            },
        }
    _registrar_edicion(db, "conjunto", str(conjunto.id), admin, cambios, conjunto_id=conjunto.id)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "Ese nombre o código de conjunto ya está en uso")
    log.info(
        "plataforma_conjunto_editado id=%s por=%s campos=%s activo=%s pais=%s",
        conjunto.id,
        admin.username,
        len(cambios),
        conjunto.active,
        conjunto.pais,
    )
    return {
        "ok": True,
        "conjunto": {
            "id": conjunto.id,
            "name": conjunto.name,
            "code": conjunto.code,
            "pais": conjunto.pais,
            "active": conjunto.active,
        },
    }


@router.post("/plataforma/conjuntos/{conjunto_id}/admins")
async def crear_admin(
    conjunto_id: int,
    data: AdminIn,
    request: Request,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    conjunto = _conjunto_o_404(db, conjunto_id)
    if (
        data.organization_id is not None
        and conjunto.organization_id != data.organization_id
    ):
        raise HTTPException(404, "Conjunto no encontrado")
    if not conjunto.active:
        raise HTTPException(400, "error.api.conjunto_inactivo_admin")
    nombres = _texto(data.nombres, i18n.t("error.api.nombres_persona"), 2, 120)
    apellidos = _texto(data.apellidos, i18n.t("error.api.apellidos_persona"), 2, 120)
    celular, email = _contactos_invitacion(
        data.celular, data.email, pais=_pais_de_conjunto(conjunto)
    )
    try:
        username = validar_usuario(data.username)
    except ValueError as error:
        raise HTTPException(400, _mensaje_error_usuario(error, data.username, conjunto)) from error
    def _crear_admin_en_hilo() -> tuple[User, str]:
        if db.query(User).filter(User.conjunto_id == conjunto.id, User.username == username).first():
            raise HTTPException(
                400, i18n.t("error.api.username_duplicado", username=username)
            )
        try:
            suscripciones.verificar_cupo_usuarios(db, conjunto.id)
        except suscripciones.SuscripcionInvalida as exc:
            raise HTTPException(400, i18n.tr(request, exc.clave, **exc.parametros)) from exc
        nuevo = User(
            username=username,
            # Nadie conoce esta clave: el invitado define la suya con el enlace.
            password_hash=hash_password(secrets.token_urlsafe(32)),
            nombres=nombres,
            apellidos=apellidos,
            role="admin",
            conjunto_id=conjunto.id,
            celular=celular,
            email=email,
            active=False,
        )
        db.add(nuevo)
        try:
            db.flush()
            tok = invitaciones.nueva_invitacion(db, nuevo)
            _registrar_edicion(
                db,
                "usuario",
                username,
                admin,
                [f"administrador invitado: {nombres} {apellidos}"],
                conjunto_id=conjunto.id,
            )
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                400, i18n.t("error.api.username_duplicado", username=username)
            )
        except Exception:
            db.rollback()
            log.exception("plataforma_admin_creacion_error conjunto=%s", conjunto_id)
            raise
        db.refresh(nuevo)
        return nuevo, tok

    user, token = await run_in_threadpool(_crear_admin_en_hilo)
    resultado = await invitaciones.enviar_invitacion(
        db, user, token, base_peticion=str(request.base_url)
    )
    log.info(
        "plataforma_admin_creado usuario=%s conjunto=%s por=%s envio=%s",
        username,
        conjunto.code,
        admin.username,
        resultado["envio"]["estado"],
    )
    return {
        "ok": True,
        **resultado,
        "user": {"id": user.id, "username": username, "nombres": nombres, "apellidos": apellidos, "active": user.active},
    }


@router.post("/plataforma/admins/{user_id}/invitacion")
async def regenerar_invitacion(
    user_id: int,
    request: Request,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Nuevo enlace de un solo uso; el anterior queda inválido en el acto."""
    user = _admin_de_plataforma(db, user_id)
    if user.conjunto is None or not user.conjunto.active:
        raise HTTPException(
            400,
            "El conjunto está inactivo: actívalo antes de regenerar invitaciones",
        )
    estaba_activo = user.active
    if user.active:
        # Un admin ya activo que recibe invitación vuelve a estado pendiente y
        # pierde el segundo factor: el enlace define clave y se rearma el 2FA.
        user.active = False
        user.totp_secret = None
        user.totp_enabled = False
        user.totp_backup_hashes = None
        cerrar_sesion_vigente(user)
    try:
        token = invitaciones.nueva_invitacion(db, user)
    except ValueError as exc:
        db.rollback()
        db.expire(user)
        raise HTTPException(400, str(exc)) from exc
    motivo = "invitación regenerada" + (" (cuenta activa: queda pendiente y sin 2FA)" if estaba_activo else "")
    _registrar_edicion(
        db,
        "usuario",
        user.username,
        admin,
        [motivo],
        conjunto_id=user.conjunto_id,
    )
    db.commit()
    db.refresh(user)
    resultado = await invitaciones.enviar_invitacion(
        db, user, token, base_peticion=str(request.base_url)
    )
    log.info(
        "plataforma_invitacion_regenerada usuario=%s estaba_activo=%s por=%s envio=%s",
        user.username,
        estaba_activo,
        admin.username,
        resultado["envio"]["estado"],
    )
    return {"ok": True, **resultado}


@router.patch("/plataforma/admins/{user_id}/estado")
def estado_admin(
    user_id: int,
    data: EstadoAdminIn,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    user = _admin_de_plataforma(db, user_id)
    if data.activo and (user.conjunto is None or not user.conjunto.active):
        raise HTTPException(
            400,
            "El conjunto no existe o está inactivo: actívalo antes de reactivar sus administradores",
        )
    invitacion = db.query(Invitation).filter(Invitation.user_id == user.id).first()
    if data.activo and (invitacion is None or invitacion.used_at is None):
        # Sin aceptación previa la clave es la aleatoria del alta: nadie puede
        # entrar. Se evita dejar una cuenta "activa" inutilizable.
        raise HTTPException(
            400,
            "La cuenta todavía no ha definido su clave: comparte la invitación pendiente "
            "o genera una nueva antes de activarla",
        )
    cambios = []
    if not data.activo and invitacion is not None and invitacion.revoked_at is None:
        invitacion.revoked_at = utcnow()  # el enlace pendiente deja de servir
        cambios.append("invitación pendiente revocada")
    if not data.activo and user.sesion_hash is not None:
        cerrar_sesion_vigente(user)
        cambios.append("sesión vigente invalidada")
    if user.active != data.activo:
        user.active = data.activo
        cambios.append(f"cuenta {'activada' if data.activo else 'desactivada'}")
    if cambios:
        _registrar_edicion(db, "usuario", user.username, admin, cambios, conjunto_id=user.conjunto_id)
        db.commit()
        log.info(
            "plataforma_admin_%s usuario=%s por=%s cambios=%s",
            "activado" if data.activo else "desactivado",
            user.username,
            admin.username,
            cambios,
        )
    return {"ok": True, "active": user.active}


class IntegracionIn(BaseModel):
    public_url: str | None = None
    email_maestro_habilitado: bool | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_tls: bool | None = None
    whatsapp_maestro_habilitado: bool | None = None
    whatsapp_sid: str | None = None
    whatsapp_token: str | None = None
    whatsapp_from: str | None = None
    whatsapp_modo: str | None = None
    plantilla_invitacion_sid: str | None = None
    plantilla_paquete_sid: str | None = None


class ProbarIntegracionIn(BaseModel):
    canal: str


@router.patch("/plataforma/integraciones")
def actualizar_integraciones(
    data: IntegracionIn,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Guarda URL pública, SMTP o Twilio; credenciales solo se reemplazan si llegan."""
    campos = set(data.model_fields_set)
    if not campos:
        raise HTTPException(400, "No hay cambios para guardar")
    try:
        if "public_url" in campos:
            integraciones.guardar_publica(
                db, data.public_url, por=admin.username, commit=False
            )
        smtp_campos = {
            "email_maestro_habilitado",
            "smtp_host",
            "smtp_port",
            "smtp_user",
            "smtp_password",
            "smtp_from",
            "smtp_tls",
        }
        if campos & smtp_campos:
            actual = integraciones.smtp_publico(integraciones.obtener(db))
            integraciones.guardar_smtp(
                db,
                host=data.smtp_host if "smtp_host" in campos else actual["host"],
                puerto=data.smtp_port if "smtp_port" in campos else actual["puerto"],
                usuario=data.smtp_user if "smtp_user" in campos else actual["usuario"],
                password=data.smtp_password if "smtp_password" in campos else None,
                remitente=data.smtp_from if "smtp_from" in campos else actual["remitente"],
                tls=data.smtp_tls if "smtp_tls" in campos else actual["tls"],
                habilitado=(
                    data.email_maestro_habilitado
                    if "email_maestro_habilitado" in campos
                    else None
                ),
                por=admin.username,
                commit=False,
            )
        whatsapp_campos = {
            "whatsapp_maestro_habilitado",
            "whatsapp_sid",
            "whatsapp_token",
            "whatsapp_from",
            "whatsapp_modo",
            "plantilla_invitacion_sid",
            "plantilla_paquete_sid",
        }
        if campos & whatsapp_campos:
            integraciones.guardar_whatsapp(
                db,
                sid=data.whatsapp_sid if "whatsapp_sid" in campos else None,
                token=data.whatsapp_token if "whatsapp_token" in campos else None,
                remitente=data.whatsapp_from if "whatsapp_from" in campos else None,
                modo=data.whatsapp_modo if "whatsapp_modo" in campos else None,
                plantilla_invitacion_sid=(
                    data.plantilla_invitacion_sid
                    if "plantilla_invitacion_sid" in campos
                    else None
                ),
                plantilla_paquete_sid=(
                    data.plantilla_paquete_sid
                    if "plantilla_paquete_sid" in campos
                    else None
                ),
                habilitado=(
                    data.whatsapp_maestro_habilitado
                    if "whatsapp_maestro_habilitado" in campos
                    else None
                ),
                por=admin.username,
                commit=False,
            )
        db.commit()
    except IntegracionInvalida as exc:
        db.rollback()
        raise HTTPException(400, str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409, "La configuración cambió mientras se guardaba; inténtalo de nuevo"
        ) from exc
    log.info("integraciones_actualizadas campos=%s por=%s", ",".join(sorted(campos)), admin.username)
    return {"ok": True, "integracion": integraciones.contexto_ui(db)}


class PreguntaAsistenteIn(BaseModel):
    pregunta: str = ""
    fotos: Any = None


class AsistenteConfigIn(BaseModel):
    habilitado: Any = None
    limite_diario: Any = None
    api_key: Any = None  # str guarda/reemplaza; "" conserva; null elimina


class AsistenteClaveConjuntoIn(BaseModel):
    api_key: Any = None


def _maximo_limite_texto(request: Request) -> str:
    return i18n.formatear_entero(
        asistente_soporte.MAX_LIMITE_DIARIO, i18n.idioma_de_request(request)
    )


def _estado_asistente_seguro(db: Session, usuario=None) -> dict:
    """Estado para errores; ninguna falla de lectura convierte el error en 500."""
    return asistente_soporte.estado_publico_seguro(db, usuario)


def _error_asistente(
    status_code: int, motivo: str, mensaje: str, *, estado: dict
) -> JSONResponse:
    return JSONResponse(
        {
            "ok": False,
            "motivo": motivo,
            "detail": mensaje,
            "mensaje": mensaje,
            "soporte": "/soporte",
            "estado": estado,
        },
        status_code=status_code,
    )


def _error_plataforma_asistente(
    request: Request,
    exc: asistente_presupuesto.DatoAsistenteInvalido,
) -> JSONResponse:
    mensaje = i18n.tr(request, exc.clave, **exc.parametros)
    return JSONResponse(
        {
            "ok": False,
            "motivo": exc.motivo,
            "detail": mensaje,
            "mensaje": mensaje,
        },
        status_code=exc.status_code,
    )


def _error_plataforma_asistente_texto(
    request: Request, status_code: int, motivo: str, clave: str
) -> JSONResponse:
    mensaje = i18n.tr(request, clave)
    return JSONResponse(
        {
            "ok": False,
            "motivo": motivo,
            "detail": mensaje,
            "mensaje": mensaje,
        },
        status_code=status_code,
    )


def _error_bd_plataforma_asistente(
    request: Request,
    db: Session,
    admin: User | None,
    etiqueta: str,
    exc: SQLAlchemyError,
) -> JSONResponse:
    try:
        db.rollback()
    except SQLAlchemyError:
        pass
    log.warning(
        "%s_bd_error usuario=%s tipo=%s",
        etiqueta,
        getattr(admin, "username", None) or "token",
        type(exc).__name__,
    )
    return _error_plataforma_asistente_texto(
        request,
        503,
        "almacenamiento_no_disponible",
        "asistente.config_almacenamiento_no_disponible",
    )


@router.get("/asistente/imagen/{archivo}")
def imagen_asistente(
    request: Request,
    archivo: str,
    user: User = Depends(require_api(*ROLES, ROLE_SUPERADMIN, permitir_vencida=True)),
):
    """Sirve una imagen plana de la wiki activa al diálogo de soporte."""
    try:
        verificar_limite(request, "asistente-imagen", 240, 60)
    except HTTPException as exc:
        raise HTTPException(
            429,
            i18n.tr(request, "error.api.demasiados_intentos"),
            headers=dict(exc.headers or {}),
        ) from exc
    registrar_intento(request, "asistente-imagen")
    resultado = asistente_soporte.leer_imagen_wiki(archivo)
    if resultado is None:
        raise HTTPException(
            404, i18n.tr(request, "asistente.imagen_no_encontrada")
        )
    datos, media_type = resultado
    return Response(
        content=datos,
        media_type=media_type,
        headers={
            "Cache-Control": "private, max-age=60",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/asistente/estado")
def estado_asistente(
    user: User = Depends(require_api(*ROLES, ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Estado del diálogo: configuración, cupo y disponibilidad del modelo."""
    return _estado_asistente_seguro(db, user)


@router.post("/asistente/pregunta")
def preguntar_asistente(
    request: Request,
    data: PreguntaAsistenteIn,
    user: User = Depends(require_api(*ROLES, ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Responde una pregunta de uso usando solo la wiki; nunca datos privados."""
    pregunta = (data.pregunta or "").strip()
    idioma = i18n.idioma_de_request(request)
    if not pregunta:
        return _error_asistente(
            400,
            "pregunta_invalida",
            i18n.tr(request, "asistente.pregunta_requerida"),
            estado=_estado_asistente_seguro(db, user),
        )
    if len(pregunta) > asistente_soporte.MAX_PREGUNTA:
        return _error_asistente(
            400,
            "pregunta_invalida",
            i18n.tr(
                request,
                "asistente.pregunta_larga",
                max=asistente_soporte.MAX_PREGUNTA,
            ),
            estado=_estado_asistente_seguro(db, user),
        )
    try:
        verificar_limite(request, "asistente-pregunta", 20, 60)
    except HTTPException:
        return _error_asistente(
            429,
            "demasiados_intentos",
            i18n.tr(request, "error.api.demasiados_intentos"),
            estado=_estado_asistente_seguro(db, user),
        )
    registrar_intento(request, "asistente-pregunta")
    fotos, error_foto = asistente_soporte.procesar_fotos(data.fotos)
    if error_foto is not None:
        clave_foto, parametros_foto = error_foto
        return _error_asistente(
            400,
            "foto_invalida",
            i18n.tr(request, clave_foto, **parametros_foto),
            estado=_estado_asistente_seguro(db, user),
        )
    try:
        resultado = asistente_soporte.responder_pregunta(
            db, pregunta, idioma=idioma, fotos=fotos, usuario=user
        )
    except asistente_soporte.AsistenteInvalido:
        if len(pregunta) > asistente_soporte.MAX_PREGUNTA:
            mensaje = i18n.tr(
                request,
                "asistente.pregunta_larga",
                max=asistente_soporte.MAX_PREGUNTA,
            )
        else:
            mensaje = i18n.tr(request, "asistente.pregunta_requerida")
        return _error_asistente(
            400,
            "pregunta_invalida",
            mensaje,
            estado=_estado_asistente_seguro(db, user),
        )
    except asistente_soporte.AsistenteDesactivado:
        return _error_asistente(
            503,
            "desactivado",
            i18n.tr(request, "asistente.desactivado"),
            estado=_estado_asistente_seguro(db, user),
        )
    except asistente_soporte.ClavePropiaIlegible:
        return _error_asistente(
            503,
            "api_key_ilegible",
            i18n.tr(request, "asistente.clave_propia_ilegible"),
            estado=_estado_asistente_seguro(db, user),
        )
    except asistente_soporte.ModeloNoConfigurado:
        return _error_asistente(
            503,
            "sin_api_key",
            i18n.tr(request, "asistente.sin_disponibilidad"),
            estado=_estado_asistente_seguro(db, user),
        )
    except asistente_soporte.WikiNoDisponible:
        log.warning("asistente_wiki_no_disponible usuario=%s", user.username)
        return _error_asistente(
            503,
            "fuente_no_disponible",
            i18n.tr(request, "asistente.wiki_no_disponible"),
            estado=_estado_asistente_seguro(db, user),
        )
    except asistente_soporte.CupoAgotado:
        retry = asistente_presupuesto.segundos_hasta_medianoche(utcnow())
        return JSONResponse(
            {
                "ok": False,
                "motivo": "cupo_agotado",
                "detail": i18n.tr(request, "asistente.cupo_agotado"),
                "mensaje": i18n.tr(request, "asistente.cupo_agotado"),
                "soporte": "/soporte",
                "estado": _estado_asistente_seguro(db, user),
                "retry_after": retry,
                "demorada": False,
            },
            status_code=429,
            headers={"Retry-After": str(retry)},
        )
    except asistente_soporte.LimiteAsistente as exc:
        mensaje = i18n.tr(request, exc.clave_mensaje, **exc.parametros)
        retry = exc.retry_after if exc.retry_after is not None else 1
        return JSONResponse(
            {
                "ok": False,
                "motivo": exc.motivo,
                "detail": mensaje,
                "mensaje": mensaje,
                "soporte": "/soporte",
                "estado": _estado_asistente_seguro(db, user),
                "retry_after": exc.retry_after,
                "demorada": exc.estado_evento == "demorada",
                "allowance_efectiva": exc.allowance_efectiva,
            },
            status_code=429,
            headers={"Retry-After": str(retry)},
        )
    except asistente_soporte.ModeloError:
        log.warning("asistente_modelo_error usuario=%s", user.username)
        return _error_asistente(
            502,
            "modelo_error",
            i18n.tr(request, "asistente.modelo_error"),
            estado=_estado_asistente_seguro(db, user),
        )
    except SQLAlchemyError as exc:
        log.warning(
            "asistente_bd_error usuario=%s tipo=%s",
            user.username,
            type(exc).__name__,
        )
        try:
            db.rollback()
        except SQLAlchemyError:
            pass
        return _error_asistente(
            503,
            "almacenamiento_no_disponible",
            i18n.tr(request, "asistente.config_almacenamiento_no_disponible"),
            estado=_estado_asistente_seguro(db, user),
        )
    log.info(
        "asistente_consulta usuario=%s rol=%s sin_cobertura=%s refs=%s",
        user.username,
        user.role,
        resultado["respuesta"]["sin_cobertura"],
        len(resultado["respuesta"]["referencias"]),
    )
    return {"ok": True, **resultado}


@router.patch("/plataforma/asistente")
def actualizar_asistente(
    request: Request,
    data: AsistenteConfigIn,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Enciende/apaga el asistente, fija el límite diario global (UTC) y
    guarda, reemplaza o elimina la clave API cifrada del proveedor."""
    user = admin
    campos = set(data.model_fields_set)
    if not campos & {"habilitado", "limite_diario", "api_key"}:
        return _error_asistente(
            400,
            "configuracion_invalida",
            i18n.tr(request, "asistente.config_campos_requeridos"),
            estado=_estado_asistente_seguro(db, user),
        )
    if "habilitado" in campos and not isinstance(data.habilitado, bool):
        return _error_asistente(
            400,
            "configuracion_invalida",
            i18n.tr(request, "asistente.config_habilitado_invalido"),
            estado=_estado_asistente_seguro(db, user),
        )
    if "limite_diario" in campos and data.limite_diario is None:
        return _error_asistente(
            400,
            "configuracion_invalida",
            i18n.tr(request, "asistente.config_limite_null"),
            estado=_estado_asistente_seguro(db, user),
        )
    if "limite_diario" in campos:
        try:
            asistente_soporte.normalizar_limite(data.limite_diario)
        except asistente_soporte.AsistenteInvalido:
            return _error_asistente(
                400,
                "configuracion_invalida",
                i18n.tr(
                    request,
                    "asistente.config_limite_invalido",
                    maximo=_maximo_limite_texto(request),
                ),
                estado=_estado_asistente_seguro(db, user),
            )
    requiere_cifrado = False
    if "api_key" in campos and data.api_key is not None:
        try:
            clave = asistente_soporte.normalizar_api_key(data.api_key)
        except asistente_soporte.AsistenteInvalido:
            return _error_asistente(
                400,
                "configuracion_invalida",
                i18n.tr(request, "asistente.config_api_key_invalida"),
                estado=_estado_asistente_seguro(db, user),
            )
        requiere_cifrado = bool(clave)
        if requiere_cifrado and not integraciones.cifrado_configurado():
            return _error_asistente(
                400,
                "configuracion_invalida",
                i18n.tr(request, "asistente.config_falta_clave_cifrado"),
                estado=_estado_asistente_seguro(db, user),
            )
    campos_registrados = set(campos)
    habilitado_arg = (
        data.habilitado
        if "habilitado" in campos
        else asistente_soporte.SIN_CAMBIOS
    )
    limite_arg = (
        data.limite_diario
        if "limite_diario" in campos
        else asistente_soporte.SIN_CAMBIOS
    )
    hay_config = bool(campos & {"habilitado", "limite_diario"})
    hay_api_key = "api_key" in campos
    fase = "config"
    try:
        if hay_config and hay_api_key:
            asistente_soporte.guardar_config(
                db,
                habilitado=habilitado_arg,
                limite_diario=limite_arg,
                por=admin.username,
                commit=False,
            )
            fase = "api_key"
            if not asistente_soporte.guardar_api_key(
                db, data.api_key, por=admin.username, commit=False
            ):
                campos_registrados.discard("api_key")
            db.commit()
        elif hay_api_key:
            fase = "api_key"
            if not asistente_soporte.guardar_api_key(
                db, data.api_key, por=admin.username
            ):
                campos_registrados.discard("api_key")
        else:
            asistente_soporte.guardar_config(
                db,
                habilitado=habilitado_arg,
                limite_diario=limite_arg,
                por=admin.username,
            )
    except asistente_soporte.AsistenteInvalido:
        try:
            db.rollback()
        except SQLAlchemyError:
            pass
        if fase == "api_key":
            if requiere_cifrado and not integraciones.cifrado_configurado():
                mensaje = i18n.tr(
                    request, "asistente.config_falta_clave_cifrado"
                )
            else:
                mensaje = i18n.tr(
                    request, "asistente.config_api_key_no_guardada"
                )
        elif "habilitado" in campos:
            mensaje = i18n.tr(request, "asistente.config_habilitado_invalido")
        elif "limite_diario" in campos:
            mensaje = i18n.tr(
                request,
                "asistente.config_limite_invalido",
                maximo=_maximo_limite_texto(request),
            )
        else:
            mensaje = i18n.tr(request, "asistente.config_no_disponible")
        return _error_asistente(
            400,
            "configuracion_invalida",
            mensaje,
            estado=_estado_asistente_seguro(db, user),
        )
    except IntegrityError:
        db.rollback()
        return _error_asistente(
            409,
            "conflicto_configuracion",
            i18n.tr(request, "asistente.config_conflicto"),
            estado=_estado_asistente_seguro(db, user),
        )
    except SQLAlchemyError as exc:
        log.warning(
            "asistente_config_bd_error usuario=%s tipo=%s",
            admin.username,
            type(exc).__name__,
        )
        try:
            db.rollback()
        except SQLAlchemyError:
            pass
        return _error_asistente(
            503,
            "almacenamiento_no_disponible",
            i18n.tr(request, "asistente.config_almacenamiento_no_disponible"),
            estado=_estado_asistente_seguro(db, user),
        )
    if campos_registrados:
        log.info(
            "asistente_config_actualizada por=%s campos=%s",
            admin.username,
            ",".join(sorted(campos_registrados)),
        )
    return {"ok": True, "asistente": asistente_soporte.estado_publico(db)}


class EstadisticasWebConfigIn(BaseModel):
    mostrar_en_landing: bool


@router.patch("/plataforma/estadisticas-web/config")
def actualizar_config_estadisticas_web(
    request: Request,
    data: EstadisticasWebConfigIn,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Enciende o apaga la versión pública de estadísticas en la landing."""
    origen.exigir_origen(request, db, clave_error="error.origen_no_permitido")
    try:
        mostrar = estadisticas_web.actualizar_mostrar_en_landing(
            db, data.mostrar_en_landing, admin.username
        )
    except ValueError:
        raise HTTPException(400, "error.estadisticas.config_invalida")
    return JSONResponse(
        {
            "ok": True,
            "config": {"mostrar_en_landing": mostrar},
        },
        headers={"Cache-Control": "no-store"},
    )


@router.get("/plataforma/estadisticas-web")
def estadisticas_web_plataforma(
    request: Request,
    ventana: str | None = None,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Visitas por ciudad/ventana y estado agregado de usuarios; solo superadmin.

    Vuelca el búfer antes de leer para incluir las visitas recientes; el handler
    sincrónico corre en el threadpool y puede esperar el lock del volcado sin
    bloquear el event loop. `estado_actual` es una foto UTC independiente de la
    ventana y no incluye nombres ni identificadores. No cachea datos.
    """
    try:
        clave = estadisticas_web.normalizar_ventana(ventana)
    except estadisticas_web.VentanaInvalida:
        raise HTTPException(400, "error.estadisticas.ventana_invalida")
    estadisticas_web.volcar_pendientes()
    momento = utcnow()
    datos = estadisticas_web.resumen(db, clave, ahora=momento)
    datos["estado_actual"] = suscripciones.resumen_usuarios(db, ahora=momento)
    return JSONResponse(datos, headers={"Cache-Control": "no-store"})


@router.get("/plataforma/asistente/resumen")
def resumen_asistente(
    request: Request,
    desde: str | None = None,
    hasta: str | None = None,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Resumen de uso, costo y presupuesto del asistente para la dashboard."""
    try:
        return asistente_presupuesto.resumen(db, desde=desde, hasta=hasta)
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_resumen", exc
        )


@router.get("/plataforma/asistente/usuarios")
def usuarios_asistente(
    request: Request,
    desde: str | None = None,
    hasta: str | None = None,
    buscar: str | None = None,
    pagina: str | None = None,
    por_pagina: str | None = None,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Tabla paginada de usuarios con uso, allowance y penalizaciones."""
    try:
        return asistente_presupuesto.listar_usuarios(
            db,
            desde=desde,
            hasta=hasta,
            buscar=buscar,
            pagina=pagina,
            por_pagina=por_pagina,
        )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_usuarios", exc
        )


@router.patch("/plataforma/asistente/presupuesto")
def actualizar_presupuesto_asistente(
    request: Request,
    data: Any = Body(...),
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Actualiza presupuesto mensual, precios por modelo y límites globales."""
    if not isinstance(data, dict):
        return _error_plataforma_asistente_texto(
            request,
            400,
            "presupuesto_invalido",
            "asistente.presupuesto_campos_invalidos",
        )
    try:
        bloque = asistente_presupuesto.actualizar_presupuesto(
            db, data, actor=admin
        )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_presupuesto", exc
        )
    return {"ok": True, "presupuesto": bloque}


@router.patch("/plataforma/asistente/usuarios/{username}")
def actualizar_usuario_asistente(
    username: str,
    request: Request,
    data: Any = Body(...),
    user_id: int | None = None,
    conjunto_id: int | None = None,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Fija allowance diaria, delay o penalización de un usuario.

    Con homónimos entre conjuntos, `user_id` o `conjunto_id` de query fijan la
    cuenta exacta; sin selector una coincidencia múltiple responde 409.
    """
    if not isinstance(data, dict):
        return _error_plataforma_asistente_texto(
            request,
            400,
            "politica_invalida",
            "asistente.politica_campos_invalidos",
        )
    try:
        usuario = asistente_presupuesto.actualizar_politica_usuario(
            db,
            username,
            data,
            actor=admin,
            user_id=user_id,
            conjunto_id=conjunto_id,
        )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_usuario_politica", exc
        )
    return {"ok": True, "usuario": usuario}


@router.get("/plataforma/asistente/export-token/estado")
def estado_export_token_asistente(
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Estado del token de exportación; nunca devuelve hash ni token."""
    return {"ok": True, **asistente_presupuesto.estado_token_exportacion(db)}


@router.post("/plataforma/asistente/export-token")
def generar_export_token_asistente(
    request: Request,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Genera un token nuevo; el valor se devuelve una sola vez."""
    try:
        datos = asistente_presupuesto.generar_token_exportacion(db, actor=admin)
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_export_token", exc
        )
    return {"ok": True, **datos}


@router.delete("/plataforma/asistente/export-token")
def revocar_export_token_asistente(
    request: Request,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Revoca el token de exportación vigente."""
    try:
        estado = asistente_presupuesto.revocar_token_exportacion(db, actor=admin)
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_export_token", exc
        )
    return {"ok": True, **estado}


def _autorizar_exportacion_asistente(
    request: Request, db: Session = Depends(get_db)
) -> str:
    """Sesión de superadmin o bearer de exportación (solo lectura)."""
    autorizacion = request.headers.get("authorization")
    if autorizacion is not None and autorizacion.strip():
        partes = autorizacion.strip().split(None, 1)
        if (
            len(partes) != 2
            or partes[0].lower() != "bearer"
            or not partes[1].strip()
            or not asistente_presupuesto.validar_token_exportacion(
                db, partes[1].strip()
            )
        ):
            raise HTTPException(
                401, i18n.tr(request, "asistente.export_token_invalido")
            )
        return "token"
    usuario = current_user_or_none(request, db)
    if usuario is None:
        lanzar_401_sesion(request)
    if usuario.role != ROLE_SUPERADMIN:
        raise HTTPException(403, i18n.t("error.no_autorizado"))
    return "sesion"


def _respuesta_csv_exportacion_asistente(resultado: dict) -> Response:
    """CSV con BOM UTF-8 para que Excel reconozca la codificación."""
    return Response(
        content=("\ufeff" + resultado["contenido"]).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{resultado["nombre_archivo"]}"'
            ),
            "Cache-Control": "no-store",
        },
    )


@router.get("/plataforma/asistente/exportar")
def exportar_asistente(
    request: Request,
    desde: str | None = None,
    hasta: str | None = None,
    formato: str | None = None,
    username: str | None = None,
    rol: str | None = None,
    conjunto_id: str | None = None,
    pagina: str | None = None,
    por_pagina: str | None = None,
    db: Session = Depends(get_db),
):
    """Exporta eventos de uso en JSON o CSV con sesión o bearer de solo lectura.

    La exportación de plataforma es auditoría transversal: si pide un
    ``conjunto_id`` que está en prueba gratuita se bloquea para no exponer sus
    eventos; sin filtro se conserva como auditoría de superadministración.
    """
    acceso = _autorizar_exportacion_asistente(request, db)
    verificar_limite(request, "asistente-exportar", 60, 60)
    registrar_intento(request, "asistente-exportar")
    if conjunto_id is not None and str(conjunto_id).strip():
        try:
            cid = asistente_presupuesto.normalizar_conjunto_id(conjunto_id)
        except asistente_presupuesto.DatoAsistenteInvalido as exc:
            return _error_plataforma_asistente(request, exc)
        if cid is not None and _conjunto_en_prueba(db, cid):
            raise HTTPException(
                403, i18n.tr(request, "suscripcion.error.exportacion_prueba")
            )
    try:
        resultado = asistente_presupuesto.exportar(
            db,
            desde=desde,
            hasta=hasta,
            formato=formato,
            username=username,
            rol=rol,
            conjunto_id=conjunto_id,
            pagina=pagina,
            por_pagina=por_pagina,
        )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        log.warning("asistente_exportar_bd_error tipo=%s", type(exc).__name__)
        try:
            db.rollback()
        except SQLAlchemyError:
            pass
        return _error_plataforma_asistente_texto(
            request,
            503,
            "almacenamiento_no_disponible",
            "asistente.config_almacenamiento_no_disponible",
        )
    if acceso == "token":
        asistente_presupuesto.marcar_uso_token_exportacion(db)
    if resultado["formato"] == "csv":
        return _respuesta_csv_exportacion_asistente(resultado)
    return resultado["payload"]


def _conjunto_en_prueba(db: Session, conjunto_id: int) -> bool:
    conjunto = (
        db.query(Conjunto)
        .options(joinedload(Conjunto.suscripcion).joinedload(Suscripcion.prueba))
        .filter(Conjunto.id == conjunto_id)
        .first()
    )
    if conjunto is None:
        return False
    return suscripciones.en_prueba(getattr(conjunto, "suscripcion", None))


# --- Asistencia por conjunto (administrador del conjunto, #282) --------------


def _conjunto_admin(admin: User) -> int:
    """Id del conjunto del administrador; nunca se toma del cliente."""
    return exigir_conjunto(admin)


def _validar_conjunto_cliente(request: Request, conjunto_id: int) -> None:
    """Rechaza un `conjunto_id` de query que apunte a otro conjunto."""
    valor = request.query_params.get("conjunto_id")
    if valor is None or not valor.strip():
        return
    try:
        solicitado = asistente_presupuesto.normalizar_conjunto_id(valor)
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        mensaje = i18n.tr(request, exc.clave, **exc.parametros)
        raise HTTPException(400, mensaje) from exc
    if solicitado != conjunto_id:
        raise HTTPException(403, i18n.tr(request, "error.no_autorizado"))


def _exigir_clave_propia_conjunto(
    request: Request, db: Session, conjunto_id: int
) -> bool | JSONResponse:
    resolucion = asistente_conjunto.resolver_por_conjunto(db, conjunto_id)
    if resolucion.origen_efectivo == "propia":
        return True
    mensaje = i18n.tr(request, "asistente_conjunto.requiere_clave_propia")
    return JSONResponse(
        {
            "ok": False,
            "motivo": "sin_clave_propia",
            "detail": mensaje,
            "mensaje": mensaje,
        },
        status_code=409,
    )


@router.get("/admin/asistente/estado")
def estado_asistente_conjunto(
    request: Request,
    admin: User = Depends(require_api(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Estado efectivo del asistente del conjunto; nunca devuelve la clave."""
    conjunto_id = _conjunto_admin(admin)
    _validar_conjunto_cliente(request, conjunto_id)
    estado = asistente_conjunto.estado_admin_seguro(conjunto_id)
    return {"ok": True, "estado": estado}


@router.post("/admin/asistente/clave")
def guardar_clave_asistente_conjunto(
    request: Request,
    data: AsistenteClaveConjuntoIn,
    admin: User = Depends(require_api(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Guarda o reemplaza la clave API propia del conjunto (cifrada)."""
    conjunto_id = _conjunto_admin(admin)
    _validar_conjunto_cliente(request, conjunto_id)
    try:
        estado = asistente_conjunto.guardar_clave_propia(
            db, conjunto_id, data.api_key, actor=admin
        )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_clave_conjunto", exc
        )
    return {"ok": True, "estado": estado}


@router.delete("/admin/asistente/clave")
def eliminar_clave_asistente_conjunto(
    request: Request,
    admin: User = Depends(require_api(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Elimina la clave propia y revoca el token de exportación del conjunto."""
    conjunto_id = _conjunto_admin(admin)
    _validar_conjunto_cliente(request, conjunto_id)
    try:
        estado = asistente_conjunto.eliminar_clave_propia(
            db, conjunto_id, actor=admin
        )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_clave_conjunto", exc
        )
    return {"ok": True, "estado": estado}


@router.patch("/admin/asistente/presupuesto")
def actualizar_presupuesto_asistente_conjunto(
    request: Request,
    data: Any = Body(...),
    admin: User = Depends(require_api(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Actualiza presupuesto, precios y límites propios del conjunto."""
    conjunto_id = _conjunto_admin(admin)
    _validar_conjunto_cliente(request, conjunto_id)
    if not isinstance(data, dict):
        return _error_plataforma_asistente_texto(
            request,
            400,
            "presupuesto_invalido",
            "asistente.presupuesto_campos_invalidos",
        )
    try:
        bloque = asistente_conjunto.actualizar_presupuesto_conjunto(
            db, conjunto_id, data, actor=admin
        )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_presupuesto_conjunto", exc
        )
    return {"ok": True, "presupuesto": bloque}


@router.get("/admin/asistente/resumen")
def resumen_asistente_conjunto(
    request: Request,
    desde: str | None = None,
    hasta: str | None = None,
    admin: User = Depends(require_api(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    conjunto_id = _conjunto_admin(admin)
    _validar_conjunto_cliente(request, conjunto_id)
    exigido = _exigir_clave_propia_conjunto(request, db, conjunto_id)
    if exigido is not True:
        return exigido
    try:
        return asistente_presupuesto.resumen(
            db,
            desde=desde,
            hasta=hasta,
            conjunto_id=conjunto_id,
            clave_origen="propia",
        )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_resumen_conjunto", exc
        )


@router.get("/admin/asistente/usuarios")
def usuarios_asistente_conjunto(
    request: Request,
    desde: str | None = None,
    hasta: str | None = None,
    buscar: str | None = None,
    pagina: str | None = None,
    por_pagina: str | None = None,
    admin: User = Depends(require_api(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    conjunto_id = _conjunto_admin(admin)
    _validar_conjunto_cliente(request, conjunto_id)
    exigido = _exigir_clave_propia_conjunto(request, db, conjunto_id)
    if exigido is not True:
        return exigido
    try:
        return asistente_presupuesto.listar_usuarios(
            db,
            desde=desde,
            hasta=hasta,
            buscar=buscar,
            pagina=pagina,
            por_pagina=por_pagina,
            conjunto_id=conjunto_id,
            clave_origen="propia",
        )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_usuarios_conjunto", exc
        )


@router.get("/admin/asistente/eventos")
def eventos_asistente_conjunto(
    request: Request,
    desde: str | None = None,
    hasta: str | None = None,
    username: str | None = None,
    rol: str | None = None,
    pagina: str | None = None,
    por_pagina: str | None = None,
    admin: User = Depends(require_api(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    conjunto_id = _conjunto_admin(admin)
    _validar_conjunto_cliente(request, conjunto_id)
    exigido = _exigir_clave_propia_conjunto(request, db, conjunto_id)
    if exigido is not True:
        return exigido
    try:
        return asistente_presupuesto.listar_eventos(
            db,
            desde=desde,
            hasta=hasta,
            username=username,
            rol=rol,
            pagina=pagina,
            por_pagina=por_pagina,
            conjunto_id=conjunto_id,
            clave_origen="propia",
        )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_eventos_conjunto", exc
        )


@router.get("/admin/asistente/export-token/estado")
def estado_export_token_asistente_conjunto(
    request: Request,
    admin: User = Depends(require_api(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    conjunto_id = _conjunto_admin(admin)
    _validar_conjunto_cliente(request, conjunto_id)
    estado = asistente_conjunto.estado_token_exportacion_conjunto(db, conjunto_id)
    return {"ok": True, **estado}


@router.post("/admin/asistente/export-token")
def generar_export_token_asistente_conjunto(
    request: Request,
    admin: User = Depends(require_api(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    conjunto_id = _conjunto_admin(admin)
    _validar_conjunto_cliente(request, conjunto_id)
    try:
        datos = asistente_conjunto.generar_token_exportacion_conjunto(
            db, conjunto_id, actor=admin
        )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_export_token_conjunto", exc
        )
    return {"ok": True, **datos}


@router.delete("/admin/asistente/export-token")
def revocar_export_token_asistente_conjunto(
    request: Request,
    admin: User = Depends(require_api(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    conjunto_id = _conjunto_admin(admin)
    _validar_conjunto_cliente(request, conjunto_id)
    try:
        estado = asistente_conjunto.revocar_token_exportacion_conjunto(
            db, conjunto_id, actor=admin
        )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, admin, "asistente_export_token_conjunto", exc
        )
    return {"ok": True, **estado}


def _autorizar_exportacion_asistente_conjunto(
    request: Request, db: Session
) -> tuple[str, int, Any, User | None]:
    """Sesión de admin del conjunto o bearer acotado a su conjunto."""
    autorizacion = request.headers.get("authorization")
    if autorizacion is not None and autorizacion.strip():
        partes = autorizacion.strip().split(None, 1)
        if len(partes) != 2 or partes[0].lower() != "bearer" or not partes[1].strip():
            raise HTTPException(
                401, i18n.tr(request, "asistente.export_token_invalido")
            )
        reg = asistente_conjunto.validar_token_exportacion_conjunto(
            db, partes[1].strip()
        )
        if reg is None or reg.conjunto_id is None:
            raise HTTPException(
                401, i18n.tr(request, "asistente.export_token_invalido")
            )
        conjunto = (
            db.query(Conjunto)
            .options(joinedload(Conjunto.suscripcion).joinedload(Suscripcion.prueba))
            .filter(Conjunto.id == int(reg.conjunto_id))
            .first()
        )
        if conjunto is None:
            raise HTTPException(
                401, i18n.tr(request, "asistente.export_token_invalido")
            )
        _exigir_acceso_exportacion_conjunto(request, conjunto)
        return "token", int(reg.conjunto_id), reg, None
    usuario = current_user_or_none(request, db)
    if usuario is None:
        lanzar_401_sesion(request)
    if not es_admin_conjunto(usuario):
        raise HTTPException(403, i18n.tr(request, "error.no_autorizado"))
    _exigir_acceso_exportacion_conjunto(request, conjunto_activo(usuario))
    return "sesion", exigir_conjunto(usuario), None, usuario


def _exigir_acceso_exportacion_conjunto(
    request: Request, conjunto: Conjunto | None
) -> None:
    """Bloquea la exportación de asistentes sin acceso operativo vigente."""
    if conjunto is None:
        raise HTTPException(
            404, i18n.tr(request, "error.api.conjunto_no_encontrado")
        )
    if suscripciones.en_prueba(getattr(conjunto, "suscripcion", None)):
        raise HTTPException(
            403, i18n.tr(request, "suscripcion.error.exportacion_prueba")
        )
    if suscripciones.acceso_permitido(conjunto):
        return
    raise HTTPException(402, i18n.tr(request, "suscripcion.error.vencida"))


@router.get("/admin/asistente/exportar")
def exportar_asistente_conjunto(
    request: Request,
    desde: str | None = None,
    hasta: str | None = None,
    formato: str | None = None,
    username: str | None = None,
    rol: str | None = None,
    pagina: str | None = None,
    por_pagina: str | None = None,
    db: Session = Depends(get_db),
):
    """Exporta solo los eventos con clave propia del conjunto autorizado.

    Autoriza por sesión de admin del conjunto o por bearer de exportación
    acotado al conjunto del token; un `conjunto_id` de query distinto se
    rechaza con 403 sin revelar si el conjunto existe. El límite de intentos
    por IP se aplica antes de validar el bearer para que probar tokens cuente.
    """
    verificar_limite(request, "asistente-exportar-conjunto", 60, 60)
    registrar_intento(request, "asistente-exportar-conjunto")
    usuario_export: User | None = None
    try:
        acceso, conjunto_id, reg, usuario_export = _autorizar_exportacion_asistente_conjunto(
            request, db
        )
        _validar_conjunto_cliente(request, conjunto_id)
        if acceso == "sesion":
            exigido = _exigir_clave_propia_conjunto(request, db, conjunto_id)
            if exigido is not True:
                return exigido
        conjunto = db.get(Conjunto, conjunto_id)
        nombre_conjunto = conjunto.name if conjunto is not None else None
        resultado = asistente_presupuesto.exportar(
            db,
            desde=desde,
            hasta=hasta,
            formato=formato,
            username=username,
            rol=rol,
            conjunto_id=conjunto_id,
            pagina=pagina,
            por_pagina=por_pagina,
            clave_origen="propia",
            etiqueta_conjunto=nombre_conjunto,
        )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        return _error_plataforma_asistente(request, exc)
    except SQLAlchemyError as exc:
        return _error_bd_plataforma_asistente(
            request, db, usuario_export, "asistente_exportar_conjunto", exc
        )
    if acceso == "token":
        try:
            asistente_conjunto.marcar_uso_token_exportacion_conjunto(db, reg)
        except SQLAlchemyError as exc:
            log.warning(
                "asistente_exportar_conjunto_uso_token_error tipo=%s",
                type(exc).__name__,
            )
            try:
                db.rollback()
            except SQLAlchemyError:
                pass
    if resultado["formato"] == "csv":
        return _respuesta_csv_exportacion_asistente(resultado)
    return resultado["payload"]


@router.post("/plataforma/integraciones/probar")
async def probar_integracion(
    request: Request,
    data: ProbarIntegracionIn,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
):
    """Prueba credenciales guardadas sin enviar mensajes a usuarios."""
    verificar_limite(request, "probar-integracion", 10, 60)
    registrar_intento(request, "probar-integracion")
    if data.canal not in (recordatorios.CANAL_EMAIL, recordatorios.CANAL_WHATSAPP):
        raise HTTPException(400, "Canal no válido")
    adaptadores = recordatorios.adaptadores_actuales()
    adaptador = adaptadores.get(data.canal)
    if adaptador is None or not getattr(adaptador, "configurado", False):
        raise HTTPException(
            400,
            "No hay credenciales válidas guardadas para este canal; guárdalas primero",
        )
    try:
        await asyncio.wait_for(
            adaptador.probar(), timeout=recordatorios.TIEMPO_ESPERA_SEGUNDOS + 2
        )
    except asyncio.TimeoutError as exc:
        log.warning("integracion_prueba_tiempo_agotado canal=%s por=%s", data.canal, admin.username)
        raise HTTPException(400, "La prueba de conexión superó el tiempo máximo") from exc
    except Exception as exc:
        log.warning("integracion_prueba_fallida canal=%s por=%s tipo=%s", data.canal, admin.username, type(exc).__name__)
        raise HTTPException(400, recordatorios.detalle_error(exc)) from exc
    log.info("integracion_probada canal=%s por=%s ok=true", data.canal, admin.username)
    return {"ok": True, "canal": data.canal}


# --- Soporte ---------------------------------------------------------------
# Cualquier cuenta autenticada reporta un error o una sugerencia. El reporte y
# sus adjuntos se guardan primero; GitHub es un paso posterior que nunca cambia
# la respuesta al usuario ni pierde el reporte.

FEEDBACK_KINDS = ("error", "sugerencia", "otro")
FEEDBACK_CONSENTIMIENTOS = ("1", "true", "on", "si", "sí")
FEEDBACK_MAX_POR_HORA = 5
FEEDBACK_MAX_ADJUNTOS = 4
FEEDBACK_BLOQUE = 64 * 1024
FEEDBACK_TOTAL = 25 * 1024 * 1024
# mime: (extensión, máximo por archivo, validar con Pillow)
FEEDBACK_MIMES = {
    "image/png": (".png", 5 * 1024 * 1024, True),
    "image/jpeg": (".jpg", 5 * 1024 * 1024, True),
    "image/webp": (".webp", 5 * 1024 * 1024, True),
    "video/webm": (".webm", 15 * 1024 * 1024, False),
    "video/mp4": (".mp4", 15 * 1024 * 1024, False),
    "video/quicktime": (".mov", 15 * 1024 * 1024, False),
}


def _texto_truncado(valor: str | None, maximo: int) -> str:
    return (valor or "").strip()[:maximo]


def _nombre_saneado(nombre: str | None) -> str:
    """Nombre original para mostrar y descargar: sin rutas ni controles.

    Se conservan los últimos 200 caracteres para no perder la extensión cuando
    el nombre es largo."""
    base = os.path.basename((nombre or "").replace("\\", "/")).strip()
    base = re.sub(r"[\x00-\x1f\x7f]", "", base)
    return (base or "archivo")[-200:]


def _version_app() -> str:
    return _texto_truncado(
        os.environ.get("VIE_APP_VERSION")
        or os.environ.get("RAILWAY_GIT_COMMIT_SHA")
        or "dev",
        80,
    )


async def _leer_adjunto(archivo: UploadFile, maximo: int, restante: int) -> bytes:
    """Lee por bloques y corta al superar el archivo o el total restante."""
    bloques = []
    total = 0
    while True:
        bloque = await archivo.read(FEEDBACK_BLOQUE)
        if not bloque:
            return b"".join(bloques)
        total += len(bloque)
        if total > maximo:
            raise HTTPException(
                413,
                i18n.t("error.api.archivo_supera_limite", maximo=maximo // (1024 * 1024)),
            )
        if total > restante:
            raise HTTPException(
                413,
                i18n.t(
                    "error.api.adjuntos_superan_total",
                    maximo=FEEDBACK_TOTAL // (1024 * 1024),
                ),
            )
        bloques.append(bloque)


def _adjunto_feedback_dict(feedback: Feedback, adjunto: FeedbackAttachment) -> dict:
    return {
        "uuid": adjunto.uuid,
        "filename": adjunto.filename,
        "mime": adjunto.mime,
        "size": adjunto.size,
        "url": f"/api/feedback/{feedback.uuid}/adjunto/{adjunto.uuid}",
    }


def _feedback_dict(feedback: Feedback, conjunto: str | None) -> dict:
    return {
        "uuid": feedback.uuid,
        "kind": feedback.kind,
        "title": feedback.title,
        "description": feedback.description,
        "username": feedback.username,
        "role": feedback.role,
        "conjunto": conjunto,
        "page_url": feedback.page_url,
        "user_agent": feedback.user_agent,
        "app_version": feedback.app_version,
        "status": feedback.status,
        "issue_number": feedback.issue_number,
        "issue_url": feedback.issue_url,
        "error": feedback.error,
        "created_at": feedback.created_at.isoformat() if feedback.created_at else None,
        "adjuntos": [
            _adjunto_feedback_dict(feedback, adjunto) for adjunto in feedback.attachments
        ],
    }


def _feedback_en_alcance(admin: User, feedback: Feedback) -> bool:
    """Superadministrador ve todo; un admin solo su conjunto. Lo ajeno no existe."""
    if admin.role == ROLE_SUPERADMIN:
        return True
    return feedback.conjunto_id is not None and feedback.conjunto_id == exigir_conjunto(admin)


def _guardar_estado_feedback(
    db: Session, feedback_id: int, estado: str, mensaje: str
) -> None:
    """Persiste estado y error con un UPDATE directo.

    No reutiliza el objeto del request: tras un `rollback` quedaría expirado y
    un `commit` podría intentar refrescarlo. Aquí solo se necesitan el id y el
    texto, que ya están en variables locales."""
    try:
        db.rollback()
        db.query(Feedback).filter(Feedback.id == feedback_id).update(
            {"status": estado, "error": truncar_error(mensaje)},
            synchronize_session=False,
        )
        db.commit()
    except Exception:
        db.rollback()
        log.exception("feedback_estado_error id=%s", feedback_id)


_publicando: set[int] = set()
_publicando_lock = threading.Lock()


def _publicar_en_github(feedback_id: int) -> dict:
    """Reserva el reporte y publica una sola vez a la vez (una instancia).

    Evita que un reintento de administración y la publicación original suban
    los mismos assets o creen dos issues. El despliegue gratuito es una sola
    instancia, igual que el limitador de intentos."""
    with _publicando_lock:
        if feedback_id in _publicando:
            return {
                "status": "pendiente",
                "issue_number": None,
                "issue_url": None,
                "error": i18n.t("error.api.reporte_publicacion_en_curso"),
            }
        _publicando.add(feedback_id)
    try:
        return _publicar_en_github_sesion(feedback_id)
    finally:
        with _publicando_lock:
            _publicando.discard(feedback_id)


def _publicar_en_github_sesion(feedback_id: int) -> dict:
    """Publica con una sesión propia y devuelve el estado final.

    Corre en un hilo del pool, así que no comparte la `Session` del request.
    Ningún fallo de GitHub escapa: se traduce a estado y mensaje, y el reporte
    ya está guardado."""
    with SessionLocal() as db:
        # El bucle de assets hace commit por archivo; no hace falta expirar y
        # recargar el reporte después de cada uno.
        db.expire_on_commit = False
        feedback = (
            db.query(Feedback)
            .options(joinedload(Feedback.attachments))
            .filter(Feedback.id == feedback_id)
            .first()
        )
        if feedback is None:
            return {
                "status": "error",
                "issue_number": None,
                "issue_url": None,
                "error": "Reporte no encontrado",
            }
        numero = feedback.issue_number
        url = feedback.issue_url
        try:
            crear_issue(db, feedback)
            numero = feedback.issue_number
            url = feedback.issue_url
            db.commit()
            return {
                "status": "enviado",
                "issue_number": numero,
                "issue_url": url,
                "error": None,
            }
        except GithubNoConfigurado as error:
            estado, mensaje = "pendiente", error.mensaje
        except GithubError as error:
            estado, mensaje = "error", error.mensaje
            log.warning("feedback_github_error id=%s", feedback_id)
        except Exception:
            estado = "error"
            mensaje = i18n.t("error.api.reporte_publicacion_error")
            log.exception("feedback_github_inesperado id=%s", feedback_id)
        _guardar_estado_feedback(db, feedback_id, estado, mensaje)
        return {
            "status": estado,
            "issue_number": numero,
            "issue_url": url,
            "error": truncar_error(mensaje),
        }


@router.post("/feedback")
async def crear_feedback(
    request: Request,
    kind: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    page_url: str = Form(""),
    consentimiento: str = Form(""),
    archivos: list[UploadFile] | None = File(None),
    user: User = Depends(require_api(*ROLES, ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Guarda el reporte con sus adjuntos y luego intenta publicarlo en GitHub.

    El consentimiento es obligatorio: el issue y los assets son públicos. Los
    archivos se validan antes de escribir nada, así un rechazo no deja restos."""
    hace_una_hora = utcnow() - timedelta(hours=1)
    recientes = (
        db.query(Feedback)
        .filter(Feedback.user_id == user.id, Feedback.created_at >= hace_una_hora)
        .count()
    )
    if recientes >= FEEDBACK_MAX_POR_HORA:
        raise HTTPException(
            429,
            i18n.t("error.api.max_reportes_hora", maximo=FEEDBACK_MAX_POR_HORA),
        )

    kind = (kind or "").strip().lower()
    if kind not in FEEDBACK_KINDS:
        raise HTTPException(400, "El tipo debe ser error, sugerencia u otro")
    title = (title or "").strip()
    if not 5 <= len(title) <= 160:
        raise HTTPException(400, "El título debe tener entre 5 y 160 caracteres")
    description = (description or "").strip()
    if not 20 <= len(description) <= 6000:
        raise HTTPException(400, "La descripción debe tener entre 20 y 6000 caracteres")
    if (consentimiento or "").strip().lower() not in FEEDBACK_CONSENTIMIENTOS:
        raise HTTPException(
            400,
            "Debes autorizar la publicación del reporte y sus adjuntos en GitHub",
        )
    if archivos and len(archivos) > FEEDBACK_MAX_ADJUNTOS:
        raise HTTPException(
            400, i18n.t("error.api.max_adjuntos", maximo=FEEDBACK_MAX_ADJUNTOS)
        )

    preparados = []
    total = 0
    for archivo in archivos or []:
        mime = (archivo.content_type or "").split(";")[0].strip().lower()
        permitido = FEEDBACK_MIMES.get(mime)
        if permitido is None:
            raise HTTPException(
                400,
                "Tipo de archivo no permitido. Adjunta imágenes PNG, JPEG o WebP, "
                "o videos WebM, MP4 o MOV",
            )
        extension, maximo, es_imagen = permitido
        datos = await _leer_adjunto(archivo, maximo, FEEDBACK_TOTAL - total)
        if not datos:
            raise HTTPException(400, "Un adjunto llegó vacío")
        total += len(datos)
        if es_imagen:
            try:
                with Image.open(io.BytesIO(datos)) as imagen:
                    if imagen.width * imagen.height > FOTO_MAX_PIXELES:
                        raise HTTPException(400, "La imagen tiene demasiados píxeles")
                    imagen.verify()
            except HTTPException:
                raise
            except Exception as error:
                raise HTTPException(400, "El archivo no es una imagen válida") from error
        preparados.append((datos, mime, extension, _nombre_saneado(archivo.filename)))

    # Un conjunto inactivo no genera reportes que administración no podría ver.
    # El superadministrador no tiene conjunto y sí puede reportar.
    conjunto_id = None if user.role == ROLE_SUPERADMIN else exigir_conjunto(user)
    feedback_uuid = str(uuid4())
    feedback = Feedback(
        uuid=feedback_uuid,
        conjunto_id=conjunto_id,
        user_id=user.id,
        username=user.username,
        role=user.role,
        kind=kind,
        title=title,
        description=description,
        page_url=_texto_truncado(page_url, 500),
        user_agent=_texto_truncado(request.headers.get("user-agent"), 300),
        app_version=_version_app(),
        status="pendiente",
    )
    db.add(feedback)
    db.flush()

    directorio = directorio_adjuntos()
    try:
        directorio.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        db.rollback()
        log.error(
            "feedback_carpeta_error uuid=%s tipo=%s",
            feedback_uuid,
            type(error).__name__,
        )
        raise HTTPException(500, "No se pudo preparar la carpeta de adjuntos") from error

    escritos = []
    try:
        for datos, mime, extension, nombre in preparados:
            clave = secrets.token_hex(16) + extension
            ruta = directorio / clave
            # Se registra antes de escribir: una escritura a medias también
            # tiene que desaparecer si falla el guardado o el commit.
            escritos.append(ruta)
            await run_in_threadpool(ruta.write_bytes, datos)
            feedback.attachments.append(
                FeedbackAttachment(
                    uuid=str(uuid4()),
                    filename=nombre,
                    mime=mime,
                    size=len(datos),
                    storage_key=clave,
                )
            )
        # Todo lo que la respuesta necesita se lee antes del commit: después la
        # sesión expira los objetos y un refresh fallido no debe tumbar un
        # reporte ya guardado.
        feedback_id = feedback.id
        feedback_uuid_resultado = feedback.uuid
        usuario = feedback.username
        rol = feedback.role
        adjuntos = [
            _adjunto_feedback_dict(feedback, adjunto)
            for adjunto in feedback.attachments
        ]
        db.commit()
    except Exception as error:
        db.rollback()
        for ruta in escritos:
            try:
                ruta.unlink(missing_ok=True)
            except OSError:
                log.warning("feedback_limpieza_error archivo=%s", ruta.name)
        log.error(
            "feedback_guardado_error uuid=%s tipo=%s",
            feedback_uuid,
            type(error).__name__,
        )
        raise HTTPException(
            500, "No se pudo guardar el reporte con sus adjuntos"
        ) from error

    # urllib es bloqueante y cada petición puede tardar hasta 20 s: fuera del
    # bucle de eventos para no congelar al resto de la app durante la subida.
    resultado = await run_in_threadpool(_publicar_en_github, feedback_id)
    log.info(
        "feedback_creado uuid=%s usuario=%s rol=%s estado=%s adjuntos=%s",
        feedback_uuid_resultado,
        usuario,
        rol,
        resultado["status"],
        len(adjuntos),
    )
    return {
        "ok": True,
        "uuid": feedback_uuid_resultado,
        "estado": resultado["status"],
        "issue_url": resultado["issue_url"],
        "adjuntos": adjuntos,
    }


@router.get("/admin/feedback")
def listar_feedback(
    admin: User = Depends(require_api("admin", ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Reportes del conjunto, el último primero; el superadministrador ve todo."""
    consulta = db.query(Feedback).options(joinedload(Feedback.attachments))
    if admin.role != ROLE_SUPERADMIN:
        consulta = consulta.filter(Feedback.conjunto_id == exigir_conjunto(admin))
    reportes = (
        consulta.order_by(Feedback.created_at.desc(), Feedback.id.desc())
        .limit(200)
        .all()
    )
    ids = {reporte.conjunto_id for reporte in reportes if reporte.conjunto_id}
    nombres = {}
    if ids:
        nombres = dict(
            db.query(Conjunto.id, Conjunto.name).filter(Conjunto.id.in_(ids)).all()
        )
    return {
        "ok": True,
        "reportes": [
            _feedback_dict(reporte, nombres.get(reporte.conjunto_id))
            for reporte in reportes
        ],
    }


@router.post("/admin/feedback/{uuid}/reintentar")
def reintentar_feedback(
    uuid: str,
    admin: User = Depends(require_api("admin", ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Reintenta la publicación; los assets ya subidos no se duplican."""
    feedback = (
        db.query(Feedback)
        .options(joinedload(Feedback.attachments))
        .filter(Feedback.uuid == uuid)
        .first()
    )
    if feedback is None or not _feedback_en_alcance(admin, feedback):
        raise HTTPException(404, "Reporte no encontrado")
    if feedback.status == "enviado":
        return {
            "ok": True,
            "estado": feedback.status,
            "issue_url": feedback.issue_url,
            "error": feedback.error,
        }
    feedback_id = feedback.id
    db.rollback()  # libera la lectura antes de que el hilo escriba en SQLite
    # Endpoint síncrono: FastAPI ya lo ejecuta en el threadpool.
    resultado = _publicar_en_github(feedback_id)
    return {
        "ok": True,
        "estado": resultado["status"],
        "issue_url": resultado["issue_url"],
        "error": resultado["error"],
    }


@router.get("/feedback/{uuid}/adjunto/{adjunto_uuid}")
def descargar_adjunto_feedback(
    uuid: str,
    adjunto_uuid: str,
    admin: User = Depends(require_api("admin", ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Descarga autenticada desde `VIE_FEEDBACK_DIR`, nunca desde `/static`."""
    feedback = db.query(Feedback).filter(Feedback.uuid == uuid).first()
    if feedback is None or not _feedback_en_alcance(admin, feedback):
        raise HTTPException(404, "Reporte no encontrado")
    adjunto = (
        db.query(FeedbackAttachment)
        .filter(
            FeedbackAttachment.feedback_id == feedback.id,
            FeedbackAttachment.uuid == adjunto_uuid,
        )
        .first()
    )
    if adjunto is None:
        raise HTTPException(404, "Adjunto no encontrado")
    base = directorio_adjuntos()
    ruta = (base / adjunto.storage_key).resolve()
    if ruta.parent != base or not ruta.is_file():
        raise HTTPException(404, "Adjunto no encontrado")
    return FileResponse(
        ruta,
        media_type=adjunto.mime,
        filename=adjunto.filename,
        # Solo las imágenes van inline (y ya pasaron por Pillow). Un video se
        # descarga: no se renderiza contenido de usuario en el origen.
        content_disposition_type=(
            "inline" if adjunto.mime.startswith("image/") else "attachment"
        ),
    )


# --- Modo developer: activación por superadmin y capturas de IA --------------


class ModoDeveloperIn(BaseModel):
    habilitado: bool
    user_id: int | None = None
    username: str | None = None
    conjunto_codigo: str | None = None


def _usuario_objetivo_developer(
    db: Session,
    data: ModoDeveloperIn,
    permitir_revocar: bool = False,
) -> User:
    """Resuelve la cuenta por id o por usuario + código sin filtrar PII."""
    if data.user_id is not None:
        objetivo = (
            db.query(User)
            .options(joinedload(User.conjunto))
            .filter(User.id == data.user_id)
            .first()
        )
    else:
        username = (data.username or "").strip().lower()
        codigo = (data.conjunto_codigo or "").strip().lower()
        if not username or not codigo:
            raise HTTPException(404, i18n.t("error.api.developer_cuenta_no_encontrada"))
        try:
            username = validar_usuario(username)
            codigo = validar_codigo(codigo)
        except ValueError:
            raise HTTPException(404, i18n.t("error.api.developer_cuenta_no_encontrada"))
        conjunto = conjunto_por_codigo(db, codigo)
        if conjunto is None:
            raise HTTPException(404, i18n.t("error.api.developer_cuenta_no_encontrada"))
        objetivo = (
            db.query(User)
            .options(joinedload(User.conjunto))
            .filter(User.conjunto_id == conjunto.id, User.username == username)
            .first()
        )
    if objetivo is None:
        raise HTTPException(404, i18n.t("error.api.developer_cuenta_no_encontrada"))
    if objetivo.role == ROLE_SUPERADMIN or objetivo.conjunto_id is None or objetivo.conjunto is None:
        if not (permitir_revocar and bool(objetivo.developer_mode)):
            raise HTTPException(400, i18n.t("error.api.developer_cuenta_no_permitida"))
    return objetivo


@router.patch("/plataforma/developer")
def actualizar_modo_developer(
    data: ModoDeveloperIn,
    request: Request,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    origen.exigir_origen(request, db, clave_error="error.origen_no_permitido")
    verificar_limite(request, "plataforma-developer", 60, 60)
    registrar_intento(request, "plataforma-developer")
    objetivo = _usuario_objetivo_developer(db, data, permitir_revocar=not bool(data.habilitado))
    estado_anterior = bool(objetivo.developer_mode)
    cambios = []
    if estado_anterior != bool(data.habilitado):
        objetivo.developer_mode = bool(data.habilitado)
        accion = "habilitado" if objetivo.developer_mode else "revocado"
        db.add(
            DeveloperAccessAudit(
                actor_id=admin.id,
                actor_username=admin.username,
                target_user_id=objetivo.id,
                target_username=objetivo.username,
                accion=accion,
                conjunto_id=objetivo.conjunto_id,
                created_at=utcnow(),
            )
        )
        cambios.append(f"modo developer {accion}")
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            log.exception("plataforma_developer_commit_fallo")
            raise HTTPException(
                500, i18n.t("error.api.developer_guardado_fallido")
            ) from exc
        log.info(
            "plataforma_developer_%s usuario=%s rol=%s conjunto=%s por=%s",
            accion,
            objetivo.username,
            objetivo.role,
            getattr(objetivo.conjunto, "code", ""),
            admin.username,
        )
    return {
        "ok": True,
        "cambiado": bool(cambios),
        "habilitado": bool(objetivo.developer_mode),
        "user": {
            "id": objetivo.id,
            "username": objetivo.username,
            "role": objetivo.role,
            "conjunto_codigo": getattr(objetivo.conjunto, "code", ""),
            "developer_mode": bool(objetivo.developer_mode),
        },
    }


def _captura_http_error(exc: modo_developer.CapturaInvalida, request: Request):
    return HTTPException(
        getattr(exc, "estado_http", 400),
        i18n.tr(request, exc.clave, **exc.parametros),
    )


@router.get("/developer/capturas")
def listar_capturas_developer(
    user: User = Depends(require_developer_api()),
    db: Session = Depends(get_db),
):
    capturas = (
        db.query(DeveloperCapture)
        .filter(DeveloperCapture.user_id == user.id)
        .order_by(DeveloperCapture.created_at.desc(), DeveloperCapture.id.desc())
        .limit(50)
        .all()
    )
    return {
        "ok": True,
        "capturas": [modo_developer.captura_dict(captura) for captura in capturas],
    }


@router.post("/developer/capturas")
async def crear_captura_developer(
    request: Request,
    label: str = Form(""),
    consentimiento: str = Form(""),
    confirmacion_etiqueta: str = Form(""),
    notas_etiqueta: str = Form(""),
    confianza_etiqueta: str = Form(""),
    duracion_ms: str = Form("0"),
    metadata: str = Form("{}"),
    logs: str = Form("[]"),
    video_sha256: str = Form(""),
    video_mime: str = Form(""),
    video_size: str = Form(""),
    user: User = Depends(require_developer_api()),
    db: Session = Depends(get_db),
):
    """Guarda metadatos, logs y etiqueta; el video queda solo en el navegador."""
    origen.exigir_origen(request, db, clave_error="error.origen_no_permitido")
    verificar_limite(request, "developer-captura", 30, 3600)
    registrar_intento(request, "developer-captura")
    encabezado_largo = request.headers.get("content-length")
    if encabezado_largo is not None:
        try:
            largo_declarado = int(encabezado_largo)
        except ValueError:
            largo_declarado = -1
        if largo_declarado < 0:
            raise HTTPException(
                400,
                i18n.t("error.api.developer_archivo_invalido"),
            )
        limite_declarado = (
            modo_developer.MAX_LOGS_BYTES
            + modo_developer.MAX_METADATA_BYTES
            + 512 * 1024
        )
        if largo_declarado > limite_declarado:
            raise HTTPException(
                413,
                i18n.t("error.api.developer_archivo_invalido"),
            )
    try:
        captura, creada = await run_in_threadpool(
            modo_developer.guardar_captura,
            db,
            user,
            label=label,
            video_sha256=video_sha256,
            video_mime=video_mime,
            video_size=video_size,
            duracion_ms=duracion_ms,
            metadata_raw=metadata,
            logs_raw=logs,
            consentimiento=consentimiento,
            confirmacion_etiqueta=confirmacion_etiqueta,
            notas_etiqueta=notas_etiqueta,
            confianza_etiqueta=confianza_etiqueta,
        )
    except modo_developer.CapturaInvalida as exc:
        raise _captura_http_error(exc, request) from exc
    log.info(
        "developer_captura_guardada uuid=%s etiqueta=%s usuario=%s creada=%s",
        captura.uuid,
        captura.label,
        user.username,
        creada,
    )
    return {
        "ok": True,
        "creada": creada,
        "captura": modo_developer.captura_dict(captura),
        "sidecar": modo_developer.construir_sidecar(
            captura,
            conjunto_codigo=modo_developer.conjunto_codigo_captura(db, captura),
        ),
    }


@router.post("/developer/capturas/{uuid}/enviar")
async def enviar_captura_developer(
    uuid: str,
    request: Request,
    user: User = Depends(require_developer_api()),
    db: Session = Depends(get_db),
):
    """Envía el video local como cuerpo binario transitorio y el sidecar JSON."""
    origen.exigir_origen(request, db, clave_error="error.origen_no_permitido")
    verificar_limite(request, "developer-envio", 20, 3600)
    registrar_intento(request, "developer-envio")
    captura = modo_developer.captura_de_usuario(db, uuid, user)
    if captura is None:
        raise HTTPException(404, i18n.t("error.api.developer_captura_no_encontrada"))
    encabezado_largo = request.headers.get("content-length")
    largo_declarado = None
    if encabezado_largo is not None:
        try:
            largo_declarado = int(encabezado_largo)
        except ValueError:
            largo_declarado = -1
        if largo_declarado < 0:
            raise HTTPException(400, i18n.t("error.api.developer_archivo_invalido"))
        if largo_declarado > modo_developer.MAX_VIDEO_BYTES + 1024:
            raise HTTPException(
                413,
                i18n.t(
                    "error.api.developer_video_grande",
                    max=modo_developer.MAX_VIDEO_BYTES // (1024 * 1024),
                ),
            )
    video_bytes = None
    ya_enviado = captura.email_status == "enviado"
    espera_video = bool(captura.sha256) and not ya_enviado
    drenar = (ya_enviado or not captura.sha256) and largo_declarado != 0
    if espera_video:
        if largo_declarado == 0:
            raise HTTPException(400, i18n.t("error.api.developer_video_requerido"))
        try:
            video_bytes = await modo_developer.leer_cuerpo(request)
        except modo_developer.CapturaInvalida as exc:
            raise _captura_http_error(exc, request) from exc
        if not video_bytes:
            raise HTTPException(400, i18n.t("error.api.developer_video_requerido"))
    elif not ya_enviado and not captura.sha256 and largo_declarado not in (None, 0):
        # Captura solo-logs con cuerpo explícito: se descarta acotado para dejar
        # la conexión consistente y luego se rechaza el video inesperado.
        try:
            await modo_developer.drenar_cuerpo(request)
        except modo_developer.CapturaInvalida as exc:
            raise _captura_http_error(exc, request) from exc
        raise HTTPException(
            400, i18n.tr(request, "error.api.developer_video_no_coincide")
        )
    elif drenar:
        # Cuerpo inesperado o ya enviado: se descarta por bloques para no dejar
        # la conexión a medias, sin retener el video en memoria.
        try:
            bytes_drenados = await modo_developer.drenar_cuerpo(request)
        except modo_developer.CapturaInvalida as exc:
            raise _captura_http_error(exc, request) from exc
        # Sin Content-Length (chunked) el largo declarado no distingue cuerpo
        # vacío de real: manda lo que devolvió el drenaje.
        if bytes_drenados and not ya_enviado:
            raise HTTPException(
                400, i18n.tr(request, "error.api.developer_video_no_coincide")
            )
        if bytes_drenados and ya_enviado:
            log.info(
                "developer_envio_ignorado_ya_enviado uuid=%s bytes=%s",
                uuid,
                bytes_drenados,
            )
    try:
        resultado = await modo_developer.enviar_correo_captura(
            db,
            captura,
            video_bytes,
        )
    except modo_developer.SMTPNoDisponible as exc:
        raise HTTPException(503, i18n.tr(request, exc.clave)) from exc
    except modo_developer.EnvioFallido as exc:
        raise HTTPException(502, i18n.tr(request, exc.clave)) from exc
    except modo_developer.EnvioEnCurso as exc:
        raise HTTPException(409, i18n.tr(request, exc.clave)) from exc
    except modo_developer.CapturaInvalida as exc:
        raise _captura_http_error(exc, request) from exc
    return {"ok": True, **resultado, "captura": modo_developer.captura_dict(captura)}


@router.get("/developer/capturas/{uuid}/json")
def descargar_json_developer(
    uuid: str,
    request: Request,
    user: User = Depends(require_developer_api()),
    db: Session = Depends(get_db),
):
    origen.exigir_origen(request, db, clave_error="error.origen_no_permitido")
    verificar_limite(request, "developer-descarga", 120, 3600)
    registrar_intento(request, "developer-descarga")
    captura = modo_developer.captura_de_usuario(db, uuid, user)
    if captura is None:
        raise HTTPException(404, i18n.t("error.api.developer_captura_no_encontrada"))
    try:
        datos = modo_developer.sidecar_bytes(
            captura,
            conjunto_codigo=modo_developer.conjunto_codigo_captura(db, captura),
        )
    except modo_developer.CapturaInvalida as exc:
        raise _captura_http_error(exc, request) from exc
    nombre_json = modo_developer.nombre_archivo_json(captura)
    return Response(
        content=datos,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{quote(nombre_json, safe="")}"'
        },
    )


@router.get("/plataforma/secuencias")
def estado_secuencias_plataforma(
    request: Request,
    _superadmin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Salud de secuencias INT4 en PostgreSQL y estado del limitador (#467)."""
    verificar_limite(request, "plataforma-secuencias", 60, 60)
    registrar_intento(request, "plataforma-secuencias")
    return {
        "secuencias": monitoreo_escala.estado_secuencias_int4(db),
        "limitador": limitador.estado_redis(),
    }


# --- Administración multi-conjunto (org_admin, #467) --------------------------


class OrgAdminIn(BaseModel):
    username: str
    nombres: str
    apellidos: str
    celular: str | None = None
    email: str | None = None


@router.get("/org/conjuntos/buscar")
def buscar_conjuntos_org_admin(
    request: Request,
    q: str = "",
    limit: int = 20,
    user: User = Depends(
        require_api(ROLE_ORG_ADMIN, permitir_vencida=True, permitir_sin_conjunto=True)
    ),
    db: Session = Depends(get_db),
):
    """Búsqueda remota acotada a los conjuntos activos de la organización del `org_admin`.

    Devuelve solo metadatos institucionales (id, nombre, código y acceso vigente),
    nunca PII ni registros de otras organizaciones.
    """
    verificar_limite(request, f"buscar-org-conjuntos:{user.id}", 120, 600)
    registrar_intento(request, f"buscar-org-conjuntos:{user.id}")
    tope = max(1, min(50, int(limit)))
    consulta = (
        db.query(Conjunto)
        .options(
            joinedload(Conjunto.suscripcion).joinedload(Suscripcion.prueba),
        )
        .filter(
            Conjunto.organization_id == user.organization_id,
            Conjunto.active.is_(True),
        )
    )
    tokens = [
        tok for tok in normalizar_busqueda_institucional(q).split() if tok
    ]
    for tok in tokens[:6]:
        patron = patron_like(tok)
        consulta = consulta.filter(
            or_(
                Conjunto.name_norm.ilike(patron, escape="\\"),
                Conjunto.code_norm.ilike(patron, escape="\\"),
                Conjunto.name.ilike(patron, escape="\\"),
                Conjunto.code.ilike(patron, escape="\\"),
            )
        )
    filas = consulta.order_by(Conjunto.name_norm.asc(), Conjunto.id.asc()).limit(tope + 1).all()
    has_more = len(filas) > tope
    pagina = filas[:tope]
    activo_id = conjunto_activo_id(user)
    return {
        "ok": True,
        "activo_id": activo_id,
        "has_more": has_more,
        "items": [
            {
                "id": c.id,
                "name": c.name,
                "code": c.code,
                "suscripcion_activa": suscripciones.acceso_permitido(c),
                "es_activo": c.id == activo_id,
            }
            for c in pagina
        ],
    }


@router.post("/plataforma/organizaciones/{organization_id}/org-admins")
async def crear_org_admin_plataforma(
    organization_id: int,
    data: OrgAdminIn,
    request: Request,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Crea una cuenta `org_admin` multi-conjunto para la organización y emite su invitación."""
    org = db.get(Organization, organization_id)
    if org is None:
        raise HTTPException(404, "Organización no encontrada")
    if not org.code:
        org.code = generar_codigo_organizacion_unico(db, org.name, org.id)
        db.flush()
    nombres = _texto(data.nombres, i18n.t("error.api.nombres_persona"), 2, 120)
    apellidos = _texto(data.apellidos, i18n.t("error.api.apellidos_persona"), 2, 120)
    celular, email = _contactos_invitacion(data.celular, data.email, pais=PAIS_DEFECTO)
    try:
        username = validar_usuario(data.username)
    except ValueError as error:
        raise HTTPException(400, _mensaje_error_usuario(error, data.username)) from error

    def _crear_en_hilo() -> tuple[User, str]:
        existe = (
            db.query(User.id)
            .filter(
                User.role == ROLE_ORG_ADMIN,
                User.organization_id == org.id,
                User.conjunto_id.is_(None),
                User.username_hash == pii.hmac_campo("username", username),
            )
            .first()
        )
        if existe:
            raise HTTPException(
                400, i18n.t("error.api.username_duplicado", username=username)
            )
        nuevo = User(
            username=username,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            nombres=nombres,
            apellidos=apellidos,
            role=ROLE_ORG_ADMIN,
            conjunto_id=None,
            organization_id=org.id,
            celular=celular,
            email=email,
            active=False,
        )
        db.add(nuevo)
        try:
            db.flush()
            tok = invitaciones.nueva_invitacion(db, nuevo)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                400, i18n.t("error.api.username_duplicado", username=username)
            )
        db.refresh(nuevo)
        return nuevo, tok

    nuevo, tok = await run_in_threadpool(_crear_en_hilo)
    envio = await invitaciones.enviar_invitacion(
        db, nuevo, tok, base_peticion=str(request.base_url)
    )
    log.info(
        "plataforma_org_admin_creado org=%s usuario=%s por=%s",
        org.id,
        nuevo.username,
        admin.username,
    )
    return {
        "ok": True,
        "org_admin": {
            "id": nuevo.id,
            "username": nuevo.username,
            "nombre_completo": nuevo.nombre_completo,
            "active": nuevo.active,
            "totp_enabled": bool(nuevo.totp_enabled),
        },
        **envio,
    }


@router.post("/plataforma/organizaciones/{organization_id}/org-admins/{user_id}/invitar")
async def reenviar_invitacion_org_admin(
    organization_id: int,
    user_id: int,
    request: Request,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    objetivo = (
        db.query(User)
        .options(joinedload(User.organization))
        .filter(
            User.id == user_id,
            User.role == ROLE_ORG_ADMIN,
            User.organization_id == organization_id,
            User.conjunto_id.is_(None),
        )
        .first()
    )
    if objetivo is None:
        raise HTTPException(404, "Usuario no encontrado")
    try:
        tok = invitaciones.nueva_invitacion(db, objetivo)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.commit()
    envio = await invitaciones.enviar_invitacion(
        db, objetivo, tok, base_peticion=str(request.base_url)
    )
    log.info(
        "plataforma_org_admin_reinvitado org=%s usuario=%s por=%s",
        organization_id,
        objetivo.username,
        admin.username,
    )
    return {"ok": True, **envio}


@router.post("/plataforma/organizaciones/{organization_id}/org-admins/{user_id}/toggle")
def toggle_org_admin_plataforma(
    organization_id: int,
    user_id: int,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    objetivo = (
        db.query(User)
        .filter(
            User.id == user_id,
            User.role == ROLE_ORG_ADMIN,
            User.organization_id == organization_id,
            User.conjunto_id.is_(None),
        )
        .first()
    )
    if objetivo is None:
        raise HTTPException(404, "Usuario no encontrado")
    objetivo.active = not bool(objetivo.active)
    objetivo.pendiente_activacion_pago = False
    if not objetivo.active:
        cerrar_sesion_vigente(objetivo)
        db.query(Invitation).filter(
            Invitation.user_id == objetivo.id,
            Invitation.used_at.is_(None),
            Invitation.revoked_at.is_(None),
        ).update({Invitation.revoked_at: utcnow()}, synchronize_session="fetch")
    db.commit()
    log.info(
        "plataforma_org_admin_estado org=%s usuario=%s activo=%s por=%s",
        organization_id,
        objetivo.username,
        objetivo.active,
        admin.username,
    )
    return {"ok": True, "active": bool(objetivo.active)}


@router.post("/plataforma/organizaciones/{organization_id}/org-admins/{user_id}/bloquear-activacion")
def bloquear_activacion_org_admin_plataforma(
    organization_id: int,
    user_id: int,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Revoca la auto-activación pendiente de pago de un `org_admin` antes del primer cobro.

    Es terminal respecto al webhook automático (`_activar_cuenta_si_pendiente`
    no reactivará la cuenta al aprobarse el pago); si plataforma decide
    habilitarla más adelante, debe hacerlo explícitamente vía `/toggle`.
    """
    objetivo = (
        db.query(User)
        .filter(
            User.id == user_id,
            User.role == ROLE_ORG_ADMIN,
            User.organization_id == organization_id,
            User.conjunto_id.is_(None),
        )
        .first()
    )
    if objetivo is None:
        raise HTTPException(404, "Usuario no encontrado")
    objetivo.active = False
    objetivo.pendiente_activacion_pago = False
    cerrar_sesion_vigente(objetivo)
    db.query(Invitation).filter(
        Invitation.user_id == objetivo.id,
        Invitation.used_at.is_(None),
        Invitation.revoked_at.is_(None),
    ).update({Invitation.revoked_at: utcnow()}, synchronize_session="fetch")
    db.commit()
    log.info(
        "plataforma_org_admin_activacion_bloqueada org=%s usuario=%s por=%s",
        organization_id,
        objetivo.username,
        admin.username,
    )
    return {"ok": True, "active": False, "pendiente_activacion_pago": False}
