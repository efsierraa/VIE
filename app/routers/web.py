import base64
import dataclasses
import hashlib
import hmac
from collections.abc import Mapping
import io
import logging
import math
import os
import unicodedata
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import quote, urlencode

import openpyxl
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from sqlalchemy import and_, case, false, func, or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload, load_only

from app import (
    almacenamiento,
    asistente_conjunto,
    asistente_presupuesto,
    asistente_soporte,
    estadisticas_web,
    i18n,
    integraciones,
    limitador,
    marca,
    mercadopago,
    modo_developer,
    monitoreo_escala,
    pii,
    plataforma_catalogo,
    prueba_correo,
    pruebas_gratuitas,
    reclamo_paquete,
    suscripciones,
)
from app.auth import (
    PLATAFORMA_CONJUNTO_COOKIE,
    require_developer_page,
    PLATAFORMA_ORG_COOKIE,
    SESSION_COOKIE,
    LoginRequired,
    PageForbidden,
    actualizar_conjunto_sesion,
    clear_confirmacion_compra,
    clear_pre2fa,
    codigo_conjunto_log,
    create_confirmacion_compra,
    create_org_alta_cookie,
    create_pre2fa,
    create_session,
    current_user_or_none,
    destroy_session,
    enforce_admin_2fa,
    es_sesion_reemplazada,
    etiqueta_totp,
    hash_password,
    invalidar_sesion_actual,
    leer_conjunto,
    leer_id_plataforma,
    read_confirmacion_compra,
    read_org_alta_cookie,
    read_pre2fa,
    read_pre2fa_cid,
    recordar_conjunto,
    recordar_plataforma,
    require_page,
    verify_password,
)
from app.contactos import celular_para_whatsapp
from app.database import get_db
from app.documentos import (
    METODOS_CODIGO,
    METODOS_EVIDENCIA,
    etiqueta_documento,
    etiqueta_metodo,
    etiqueta_tipo,
    nombre_tipo,
)
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.limitador import ip_cliente, ip_socket, registrar_intento, verificar_limite
from app.origen import exigir_origen
from app.paises import (
    PAIS_DEFECTO,
    PaisInvalido,
    PerfilPais,
    opciones_pais,
    opciones_zona_horaria,
    origen_zona_horaria,
    perfil_json,
    perfil_seguro,
    perfil_traducido_seguro,
    zona_horaria_de,
    zona_horaria_efectiva,
    zona_pais_de,
)
from app.models import (
    CODIGO_PLATAFORMA,
    ESTADOS_VISITA_FILTRO,
    MINUTOS_GRACIA_EDICION,
    PACKAGE_STATUS,
    ROLE_ADMIN,
    ROLE_ORG_ADMIN,
    ROLE_SUPERADMIN,
    ROLES,
    ROLES_2FA_OBLIGATORIO,
    USUARIO_RE,
    VISITOR_ROLES,
    Conjunto,
    DeveloperAccessAudit,
    DeveloperCapture,
    EditLog,
    Invitation,
    Organization,
    Package,
    PackageDocumentCheck,
    PagoSuscripcion,
    PoolAccess,
    SolicitudPagoManual,
    Suscripcion,
    User,
    Visit,
    estado_efectivo_visita,
    etiqueta_rol_visitante,
    filtro_estado_visita,
    generar_codigo_organizacion,
)
from app.routers.api import (
    asegurar_codigos_paquetes,
    imagen_paquete_residente,
    parse_destino,
    qr_data_uri,
    texto_recordatorio_paquetes,
)
from app.busqueda_ubicacion import (
    MIN_LARGO_BUSQUEDA,
    campos_busqueda,
    coincide,
    normalizar_campos,
    preparar_consulta,
)
from app.codigos import formato_efectivo
from app.configuracion_conjunto import configuracion_ubicacion, texto_destino
from app.disputas import enriquecer_item
from app.paquetes_presentacion import (
    contexto_paquetes,
    fotos_documento_presentes,
    paquetes_con_nombres,
    ultimas_verificaciones as obtener_ultimas_verificaciones,
)
from app.paquetes_csv import CSV_MAX_BYTES, CSV_MAX_FILAS, CSV_MAX_MB, PLANTILLA_ENCABEZADO
from app.suscripciones_csv import (
    PLANTILLA_ENCABEZADO as SUSCRIPCIONES_CSV_PLANTILLA_ENCABEZADO,
)
from app.tenancy import (
    CODIGO_ORG_RE,
    CODIGO_RE,
    conjunto_activo,
    conjunto_activo_id,
    conjunto_por_codigo,
    es_admin_conjunto,
    exigir_conjunto,
    generar_codigo_organizacion_unico,
    normalizar_codigo,
    organizacion_por_codigo,
)
from app.utils import BOGOTA, format_duration, patron_like, utcnow


def _aplicar_zona_efectiva(perfil: PerfilPais, conjunto) -> PerfilPais:
    """Sustituye la zona del perfil por la zona efectiva del conjunto."""
    if conjunto is None:
        return perfil
    return dataclasses.replace(
        perfil, zona_horaria=zona_horaria_efectiva(conjunto).key
    )


def _perfil_de_usuario(user) -> PerfilPais:
    """Perfil del conjunto del usuario para plantillas y filtros de fecha."""
    conjunto = conjunto_activo(user) if user is not None else None
    perfil = perfil_traducido_seguro(getattr(conjunto, "pais", None))
    return _aplicar_zona_efectiva(perfil, conjunto)

log = logging.getLogger("vie")
_aviso_perfil_contexto = False
router = APIRouter()
templates = Jinja2Templates(
    directory="app/templates",
    context_processors=[i18n.contexto_plantilla],
)
templates.env.filters["html_catalogo"] = i18n.html_catalogo

# La wiki publica Paquetes en español, inglés, portugués y francés de Canadá.
# El enlace usa el slug del idioma activo; la wiki es la fuente de verdad y no
# se consulta el checkout local para decidir si la página existe.
WIKI_PAGINA_PAQUETES = {
    "es": "paquetes",
    "en": "paquetes-en",
    "pt": "paquetes-pt",
    "fr": "paquetes-fr",
}


def _slug_wiki_paquetes(idioma: str) -> str:
    """Slug de Paquetes para el idioma activo, con español como defecto."""
    return WIKI_PAGINA_PAQUETES.get(idioma, WIKI_PAGINA_PAQUETES["es"])

HOME = {
    "admin": "/admin",
    ROLE_ORG_ADMIN: "/admin",
    "guarda": "/guarda/paquetes",
    "residente": "/residente",
    "piscina": "/piscina",
    ROLE_SUPERADMIN: "/plataforma",
}
templates.env.globals["HOME"] = HOME  # el chip del usuario enlaza al inicio de su rol
templates.env.globals["conjunto_activo"] = conjunto_activo
templates.env.globals["conjunto_activo_id"] = conjunto_activo_id
templates.env.globals["es_admin_conjunto"] = es_admin_conjunto
templates.env.globals["formatear_entero"] = i18n.formatear_entero
templates.env.globals["formatear_cop"] = suscripciones.formatear_cop
templates.env.globals["CODIGO_PATTERN"] = CODIGO_RE.pattern  # una sola regla: la del backend
templates.env.globals["CODIGO_ORG_PATTERN"] = CODIGO_ORG_RE.pattern
templates.env.globals["USUARIO_PATTERN"] = USUARIO_RE.pattern

class _TipoLabel(Mapping):
    """Etiquetas del tipo de persona en piscina, traducidas al vuelo."""

    _CLAVES = ("adulto", "nino", "invitado")

    def __getitem__(self, clave):
        if clave not in self._CLAVES:
            raise KeyError(clave)
        return i18n.t(f"piscina.tipo.{clave}")

    def __iter__(self):
        return iter(self._CLAVES)

    def __len__(self):
        return len(self._CLAVES)


def etiqueta_estado(valor: str | None, vacio: str = "—") -> str:
    if not valor:
        return vacio
    clave = f"estado.{valor}"
    return i18n.t(clave) if i18n.clave_existe(clave, i18n.IDIOMA_POR_DEFECTO) else str(valor)


TIPO_LABEL = _TipoLabel()
templates.env.globals["TIPO_LABEL"] = TIPO_LABEL
templates.env.globals["celular_para_whatsapp"] = celular_para_whatsapp  # la tabla marca quién se queda sin canal
templates.env.globals["visitor_role_options"] = lambda: [
    (rol, etiqueta_rol_visitante(rol)) for rol in VISITOR_ROLES
]
templates.env.globals["rol_visitante_label"] = etiqueta_rol_visitante
templates.env.globals["etiqueta_documento"] = etiqueta_documento
templates.env.globals["etiqueta_tipo"] = etiqueta_tipo
templates.env.globals["estado_label"] = etiqueta_estado
templates.env.globals["estado_efectivo_visita"] = estado_efectivo_visita
templates.env.globals["estados_visita_filtro"] = ESTADOS_VISITA_FILTRO
def etiqueta_rol(valor: str | None) -> str:
    if not valor:
        return "—"
    clave = f"rol.{valor}"
    return i18n.t(clave) if i18n.clave_existe(clave, i18n.IDIOMA_POR_DEFECTO) else str(valor)


templates.env.globals["rol_label"] = etiqueta_rol
templates.env.globals["perfil_de_usuario"] = _perfil_de_usuario
templates.env.globals["perfil_json"] = perfil_json
templates.env.globals["perfil_seguro"] = perfil_seguro
templates.env.globals["paises_opciones"] = opciones_pais
templates.env.globals["configuracion_ubicacion"] = configuracion_ubicacion
templates.env.globals["texto_destino"] = texto_destino
templates.env.globals["WIKI_URL_BASE"] = asistente_soporte.WIKI_URL_BASE
templates.env.globals["MAX_FOTOS_ASISTENTE"] = asistente_soporte.MAX_FOTOS
templates.env.globals["MAX_API_KEY_ASISTENTE"] = asistente_soporte.MAX_API_KEY
templates.env.globals["EMAIL_SOPORTE_DEFECTO"] = suscripciones.EMAIL_SOPORTE_DEFECTO
templates.env.globals["EMAIL_VENTAS_DEFECTO"] = suscripciones.EMAIL_VENTAS_DEFECTO
templates.env.globals["MAX_CONJUNTOS_ORG_DEFECTO"] = suscripciones.MAX_CONJUNTOS_ORG_DEFECTO
templates.env.globals["tope_ventas_aviso"] = suscripciones.tope_ventas_aviso
templates.env.globals["email_ventas_actual"] = suscripciones.email_ventas

_hash_estaticos: dict[str, tuple[float, str]] = {}


def estatico(path: str) -> str:
    """URL de un archivo estático con la versión impuesta por su contenido (?v=hash).
    Al cambiar el archivo cambia la URL: ningún navegador sirve una versión vieja
    de JS/CSS (sin esto, el caché heurístico del celular quedó días atrás y mostró
    HTML nuevo con JS viejo)."""
    rel = path.removeprefix("/static/")
    archivo = Path("app/static") / rel
    try:
        mtime = archivo.stat().st_mtime
    except OSError:
        return path
    cacheado = _hash_estaticos.get(path)
    if cacheado is None or cacheado[0] != mtime:
        cacheado = (mtime, hashlib.sha256(archivo.read_bytes()).hexdigest()[:10])
        _hash_estaticos[path] = cacheado
    return f"{path}?v={cacheado[1]}"


templates.env.globals["estatico"] = estatico

NAVEGACION = {
    "guarda": [
        ("paquetes", "/guarda/paquetes", "nav.paquetes"),
        ("ingresos", "/guarda", "nav.ingresos"),
    ],
    "piscina": [
        ("piscina", "/piscina", "nav.piscina"),
    ],
    "admin": [
        ("inicio", "/admin", "nav.inicio"),
        ("disputas", "/admin/disputas", "nav.disputas"),
        ("asistente", "/admin/asistente", "nav.asistente"),
        ("cuentas", "/admin/cuentas", "nav.cuentas"),
        ("paquetes-csv", "/admin/paquetes/csv", "nav.paquetes_csv"),
        ("historial", "/admin/historial", "nav.historial"),
        ("suscripcion", "/suscripcion", "nav.suscripcion"),
        ("soporte-admin", "/admin/soporte", "nav.soporte_admin"),
    ],
    ROLE_ORG_ADMIN: [
        ("inicio", "/admin", "nav.inicio"),
        ("disputas", "/admin/disputas", "nav.disputas"),
        ("asistente", "/admin/asistente", "nav.asistente"),
        ("cuentas", "/admin/cuentas", "nav.cuentas"),
        ("paquetes-csv", "/admin/paquetes/csv", "nav.paquetes_csv"),
        ("historial", "/admin/historial", "nav.historial"),
        ("suscripcion", "/suscripcion", "nav.suscripcion"),
        ("soporte-admin", "/admin/soporte", "nav.soporte_admin"),
    ],
    ROLE_SUPERADMIN: [
        ("plataforma", "/plataforma", "nav.plataforma"),
        ("estadisticas-web", "/plataforma#estadisticas-web", "nav.estadisticas_web"),
        ("soporte", "/admin/soporte", "nav.soporte"),
    ],
}
# Clave accesible del contador por sección. Toda sección cuya `contadores` entre
# en `nav_de` debe declarar aquí su clave i18n; sin entrada el contador no se
# añade a la navegación para no mostrar un aria-label incorrecto.
NAV_CONTADOR_ARIA = {"disputas": "nav.disputas_abiertas"}


def nav_de(
    role: str,
    activa: str | None = None,
    *,
    contadores: dict[str, int] | None = None,
) -> list[dict]:
    """Navegación del rol; `contadores` añade un aviso accesible por sección."""
    tabs = []
    for clave, url, clave_nav in NAVEGACION.get(role, []):
        tab = {"url": url, "nombre": i18n.t(clave_nav), "activa": clave == activa}
        contador = (contadores or {}).get(clave)
        if contador and clave in NAV_CONTADOR_ARIA:
            cantidad = int(contador)
            tab["contador"] = cantidad
            tab["contador_aria"] = i18n.t(NAV_CONTADOR_ARIA[clave], n=cantidad)
        tabs.append(tab)
    return tabs


def _nav_con_disputas(
    db: Session | None,
    user: User | None,
    activa: str | None = None,
    *,
    abiertas: int | None = None,
) -> list[dict]:
    """Navegación del usuario; para admin incluye el total global de disputas abiertas."""
    if user is None:
        return []
    cid = conjunto_activo_id(user)
    if user.role == ROLE_ORG_ADMIN and cid is None:
        return []
    contadores = None
    if es_admin_conjunto(user) and cid:
        if abiertas is None:
            abiertas = (
                db.query(Package)
                .filter(
                    Package.conjunto_id == cid,
                    Package.status == "disputa",
                    Package.resuelta_at.is_(None),
                )
                .count()
            )
        contadores = {"disputas": int(abiertas)}
    return nav_de(user.role, activa, contadores=contadores)


def _perfil_de_contexto(context) -> PerfilPais:
    """Perfil para filtros de fecha: `perfil` explícito, `user` o `conjunto`.

    Cubre parciales y plantillas que reciben el conjunto sin usuario (por
    ejemplo invitación); si ninguno está disponible, degrada a Colombia de
    forma documentada.
    """
    perfil = context.get("perfil")
    if isinstance(perfil, PerfilPais):
        return perfil
    user = context.get("user")
    if user is not None:
        return _perfil_de_usuario(user)
    conjunto = context.get("conjunto")
    if conjunto is not None and hasattr(conjunto, "pais"):
        return _aplicar_zona_efectiva(perfil_seguro(conjunto.pais), conjunto)
    global _aviso_perfil_contexto
    if not _aviso_perfil_contexto:
        _aviso_perfil_contexto = True
        log.warning("filtro_fecha_sin_perfil_contexto; se usa %s", PAIS_DEFECTO)
    return perfil_seguro(None)


def _zona_de_usuario(user) -> ZoneInfo:
    try:
        return zona_horaria_de(_perfil_de_usuario(user))
    except (ZoneInfoNotFoundError, PaisInvalido, KeyError, ValueError):
        log.warning("zona_usuario_invalida; se usa %s", PAIS_DEFECTO)
        return zona_horaria_de(perfil_seguro(None))


def _zona_de_contexto(context):
    try:
        return zona_horaria_de(_perfil_de_contexto(context))
    except (ZoneInfoNotFoundError, PaisInvalido, KeyError, ValueError):
        log.warning("filtro_fecha_zona_invalida; se usa %s", PAIS_DEFECTO)
        return zona_horaria_de(perfil_seguro(None))


@pass_context
def marca_actual(context):
    """Marca efectiva para `base.html`; un contexto puede fijar `marca`."""
    if context.get("marca"):
        return context.get("marca")
    user = context.get("user")
    conjunto = context.get("conjunto")
    if conjunto is None and user is not None:
        conjunto = conjunto_activo(user)
    return marca.marca_publica(conjunto)


templates.env.globals["marca_actual"] = marca_actual


def _usuario_con_acceso(user: User | None) -> bool:
    """La cuenta tiene acceso vigente al conjunto activo o es superadministración."""
    if user is None:
        return False
    if user.role == ROLE_SUPERADMIN:
        return True
    activo = conjunto_activo(user)
    if activo is None:
        return False
    return suscripciones.acceso_permitido(activo)


templates.env.globals["usuario_con_acceso"] = _usuario_con_acceso


@pass_context
def fmt_dt(context, dt) -> str:
    """Hora UTC guardada → hora local del conjunto para mostrar.

    Usa el `perfil`/`user`/`conjunto` real del contexto; sin ellos degrada a
    Colombia de forma documentada (`_perfil_de_contexto`).
    """
    if not dt:
        return "—"
    zona = _zona_de_contexto(context)
    return dt.replace(tzinfo=timezone.utc).astimezone(zona).strftime("%d/%m %H:%M")


@pass_context
def fmt_date(context, dt) -> str:
    """Fecha local del conjunto; mismo fallback explícito que `fmt_dt`."""
    if not dt:
        return "—"
    zona = _zona_de_contexto(context)
    return dt.replace(tzinfo=timezone.utc).astimezone(zona).strftime("%d/%m/%Y")


templates.env.filters["dt"] = fmt_dt
templates.env.filters["fdate"] = fmt_date
templates.env.filters["dur"] = format_duration


def es_extendida(v) -> bool:
    """Visita extendida: vigencia mayor a 24 horas."""
    if not v.expires_at or not v.created_at:
        return False
    return (v.expires_at - v.created_at) > timedelta(hours=24)


templates.env.filters["extendida"] = es_extendida


def visita_editable(v) -> bool:
    """Solo una visita manual que no ha terminado se puede editar."""
    return bool(
        v.manual
        and estado_efectivo_visita(v.status, v.expires_at) in ("pendiente", "dentro")
        and v.exit_at is None
    )


def editable_visita(v, user_id: int) -> bool:
    """El guarda puede editar su ingreso manual durante el periodo de gracia."""
    if not visita_editable(v):
        return False
    if (v.entry_guard_id or v.resident_id) != user_id:
        return False
    momento = v.entry_at or v.created_at
    return utcnow() - momento <= timedelta(minutes=MINUTOS_GRACIA_EDICION)


def editable_paquete(p, user_id: int) -> bool:
    """El guarda puede editar su paquete de tercero mientras siga en portería."""
    if not p.tercero or p.status != "en_porteria":
        return False
    if (p.delivered_by or p.resident_id) != user_id:
        return False
    return utcnow() - p.created_at <= timedelta(minutes=MINUTOS_GRACIA_EDICION)


def editados_en(db: Session, uuids: set, conjunto_id: int) -> set:
    """Uuids de la página que tienen al menos una edición registrada."""
    if not uuids:
        return set()
    return {
        row[0]
        for row in db.query(EditLog.entity_uuid)
        .filter(EditLog.entity_uuid.in_(uuids), EditLog.conjunto_id == conjunto_id)
        .all()
    }


_LOTE_IN_WEB = 500


def _usuarios_en_lotes(
    db: Session, ids: set[int] | list[int], conjunto_id: int
) -> dict[int, User]:
    lista = [uid for uid in ids if uid is not None]
    if not lista:
        return {}
    resultado: dict[int, User] = {}
    for inicio in range(0, len(lista), _LOTE_IN_WEB):
        lote = lista[inicio : inicio + _LOTE_IN_WEB]
        for u in (
            db.query(User)
            .filter(User.id.in_(lote), User.conjunto_id == conjunto_id)
            .all()
        ):
            resultado[u.id] = u
    return resultado


def etiquetas_piscina(
    db: Session, filas: list, conjunto_id: int, *, historial: bool = False
) -> dict:
    """Etiquetas legibles para las filas de piscina: persona, vínculo y destino."""
    conjunto = db.get(Conjunto, conjunto_id) if conjunto_id is not None else None
    ids = {f.resident_id for f in filas if f.resident_id}
    ids |= {f.entry_guard_id for f in filas if f.entry_guard_id}
    ids |= {f.exit_guard_id for f in filas if f.exit_guard_id}
    usuarios = _usuarios_en_lotes(db, ids, conjunto_id)
    acomp_ids = list(
        {f.acompanante_acceso_id for f in filas if f.persona_tipo == "nino" and f.acompanante_acceso_id}
    )
    acomp_filas: dict[int, PoolAccess] = {}
    for inicio in range(0, len(acomp_ids), _LOTE_IN_WEB):
        lote = acomp_ids[inicio : inicio + _LOTE_IN_WEB]
        for a in (
            db.query(PoolAccess)
            .filter(PoolAccess.id.in_(lote), PoolAccess.conjunto_id == conjunto_id)
            .all()
        ):
            acomp_filas[a.id] = a

    def _nombre_fila(a) -> str:
        if a is None:
            return ""
        if a.persona_tipo == "nino":
            return a.menor_nombre or i18n.t("piscina.nino_generico")
        if a.persona_tipo == "invitado":
            return a.invitado_nombre or i18n.t("piscina.invitado_generico")
        return _persona_nombre(usuarios, a)

    def _destino(f) -> str:
        texto = texto_destino(
            conjunto,
            f.tower,
            f.apartment,
            mostrar_torre=True if historial else None,
        )
        return texto or "—"

    ninos_por_adulto: dict[int, list[str]] = {}
    # misma fila puede llegar repetida (activos + hoy la incluyen); sin dedupe
    # un niño abierto contaba doble en "Salir con N"
    unicas = {f.id: f for f in filas}
    for f in unicas.values():
        if f.persona_tipo == "nino" and f.acompanante_acceso_id and f.exit_at is None:
            ninos_por_adulto.setdefault(f.acompanante_acceso_id, []).append(
                f.menor_nombre or i18n.t("piscina.nino_generico")
            )

    etiquetas = {}
    for f in unicas.values():
        registra = ""
        if f.entry_guard_id and f.entry_guard_id in usuarios:
            registra = usuarios[f.entry_guard_id].nombre_completo
        if f.persona_tipo == "nino":
            nombre = f.menor_nombre or i18n.t("piscina.nino_generico")
            acomp = _nombre_fila(acomp_filas.get(f.acompanante_acceso_id))
            etiquetas[f.id] = {
                "persona": nombre,
                "vinculo": i18n.t("piscina.con", nombre=acomp) if acomp else "",
                "destino": _destino(f),
                "ninos": [],
                "registra": registra,
            }
        elif f.persona_tipo == "invitado":
            padrino = usuarios.get(f.resident_id)
            etiquetas[f.id] = {
                "persona": f.invitado_nombre or i18n.t("piscina.invitado_generico"),
                "vinculo": i18n.t("piscina.invitado_de", nombre=padrino.nombre_completo) if padrino else "",
                "destino": _destino(f),
                "ninos": ninos_por_adulto.get(f.id, []),
                "registra": registra,
            }
        else:
            etiquetas[f.id] = {
                "persona": _persona_nombre(usuarios, f),
                "vinculo": "",
                "destino": _destino(f),
                "ninos": ninos_por_adulto.get(f.id, []),
                "registra": registra,
            }
    return etiquetas


def _persona_nombre(usuarios: dict, f) -> str:
    residente = usuarios.get(f.resident_id) if f else None
    return residente.nombre_completo if residente else "—"


def name_map(db: Session, visits: list[Visit], conjunto_id: int) -> dict[int, str]:
    ids = {v.resident_id for v in visits} | {v.entry_guard_id for v in visits} | {v.exit_guard_id for v in visits}
    ids.discard(None)
    if not ids:
        return {}
    return {uid: u.nombre_completo for uid, u in _usuarios_en_lotes(db, ids, conjunto_id).items()}


def day_window_utc(day, zona) -> tuple[datetime, datetime]:
    """Ventana UTC del día local en la zona efectiva del conjunto.

    No hay fallback a Colombia: cada llamador debe pasar la zona derivada del
    conjunto (override o perfil del país) para que un olvido no desplace los
    filtros.
    """
    if zona is None:
        raise ValueError("day_window_utc necesita zona")
    start = datetime.combine(day, time.min, tzinfo=zona).astimezone(timezone.utc).replace(tzinfo=None)
    end = datetime.combine(day, time.max, tzinfo=zona).astimezone(timezone.utc).replace(tzinfo=None)
    return start, end


# --- Paginación (server-side, estilo Google: Anterior · Página N · Siguiente) --


def _pagina(valor: str) -> int:
    try:
        return max(int(valor), 1)
    except (TypeError, ValueError):
        return 1


def _total_paginas(total: int, por: int) -> int:
    return max(1, math.ceil(total / por)) if total else 1


def paginar_query_total(query, pagina: int, por: int):
    """Página en SQL con total y página acotada a la última válida (#488).

    El COUNT quita el ORDER BY y el offset/limit conserva el orden original.
    """
    total = query.order_by(None).count()
    total_paginas = _total_paginas(total, por)
    pagina = min(max(pagina, 1), total_paginas)
    items = query.offset((pagina - 1) * por).limit(por).all() if total else []
    return items, pagina, total, total_paginas


def paginar_lista_total(items: list, pagina: int, por: int):
    """Paginación en memoria con total y página acotada a la última válida."""
    total = len(items)
    total_paginas = _total_paginas(total, por)
    pagina = min(max(pagina, 1), total_paginas)
    inicio = (pagina - 1) * por
    return items[inicio : inicio + por], pagina, total, total_paginas


def _usuarios_por_ids(
    db, ids, conjunto_id: int, *, solo_residentes: bool = True
) -> dict:
    """Carga usuarios por id en lotes para no superar el límite de parámetros."""
    lista = list(ids)
    resultado = {}
    for inicio in range(0, len(lista), 500):
        lote = lista[inicio : inicio + 500]
        consulta = db.query(User).filter(
            User.id.in_(lote),
            User.conjunto_id == conjunto_id,
        )
        if solo_residentes:
            consulta = consulta.filter(User.role == "residente")
        for usuario in consulta.all():
            resultado[usuario.id] = usuario
    return resultado


def _fecha_valor(valor: str | None):
    """Fecha ISO `AAAA-MM-DD` o None; un filtro inválido se ignora sin romper."""
    try:
        return datetime.strptime((valor or "").strip(), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _resumen_disputas(db: Session, conjunto_id: int) -> dict:
    """Abiertas reales (`status == disputa` sin cierre) partidas por lado."""
    abiertas = db.query(Package).filter(
        Package.conjunto_id == conjunto_id,
        Package.status == "disputa",
        Package.resuelta_at.is_(None),
    )
    return {
        "abiertas": abiertas.count(),
        "por_confirmar_porteria": abiertas.filter(
            Package.resuelta_porteria.is_(False)
        ).count(),
        "esperando_residente": abiertas.filter(
            Package.resuelta_porteria.is_(True),
            Package.resuelta_residente.is_(False),
        ).count(),
    }


def _query_base_disputas(
    db: Session,
    user: User,
    *,
    desde: str,
    hasta: str,
    zona,
):
    """Consulta base acotada al conjunto y a la ventana de fechas de entrega."""
    query = db.query(Package).filter(Package.conjunto_id == exigir_conjunto(user))
    fecha_desde = _fecha_valor(desde)
    fecha_hasta = _fecha_valor(hasta)
    if fecha_desde:
        start_utc, _ = day_window_utc(fecha_desde, zona)
        query = query.filter(
            Package.delivered_at.isnot(None), Package.delivered_at >= start_utc
        )
    if fecha_hasta:
        _, end_utc = day_window_utc(fecha_hasta, zona)
        query = query.filter(
            Package.delivered_at.isnot(None), Package.delivered_at <= end_utc
        )
    return query


def _condicion_resuelta_reciente(corte_resueltas):
    """Predicado SQL compartido para resueltas dentro de la ventana de días.

    `resuelta_at` es el sello de cierre; una fila legada con `status=disputa`
    y `resuelta_at` fijado cuenta como resuelta, nunca como abierta (la
    condición de abierta exige `resuelta_at IS NULL`).
    """
    return and_(
        Package.resuelta_at.isnot(None),
        Package.resuelta_at >= corte_resueltas,
    )


def _condicion_estado_disputa(estado: str, corte_resueltas):
    """Predicado SQL de cada bucket; los abiertos exigen `status == disputa` sin cierre."""
    if estado == "abierta":
        return and_(
            Package.status == "disputa",
            Package.resuelta_at.is_(None),
        )
    if estado == "porteria":
        return and_(
            Package.status == "disputa",
            Package.resuelta_at.is_(None),
            Package.resuelta_porteria.is_(False),
        )
    if estado == "residente":
        return and_(
            Package.status == "disputa",
            Package.resuelta_at.is_(None),
            Package.resuelta_porteria.is_(True),
            Package.resuelta_residente.is_(False),
        )
    if estado == "resuelta":
        return _condicion_resuelta_reciente(corte_resueltas)
    raise ValueError(f"Estado de disputa desconocido: {estado!r}")


def _conteos_disputas_sql(db: Session, base, corte_resueltas) -> dict:
    """Conteos de los cuatro buckets en una sola consulta agregada."""
    estados = ("abierta", "porteria", "residente", "resuelta")
    columnas = [
        func.coalesce(
            func.sum(
                case(
                    (_condicion_estado_disputa(estado, corte_resueltas), 1),
                    else_=0,
                )
            ),
            0,
        )
        for estado in estados
    ]
    fila = base.with_entities(*columnas).one()
    return {estado: int(valor) for estado, valor in zip(estados, fila)}


def _ordenar_query_disputas(query, estado: str, orden: str):
    """Orden SQL compatible con SQLite y PostgreSQL (NULL al final)."""
    if estado == "resuelta" and orden == "reciente":
        return query.order_by(
            case((Package.resuelta_at.is_(None), 1), else_=0),
            Package.resuelta_at.desc(),
            Package.id.desc(),
        )
    if orden == "reciente":
        return query.order_by(
            case((Package.delivered_at.is_(None), 1), else_=0),
            Package.delivered_at.desc(),
            Package.id.desc(),
        )
    return query.order_by(
        case((Package.delivered_at.is_(None), 1), else_=0),
        Package.delivered_at.asc(),
        Package.id.asc(),
    )


def _fecha_naive(valor):
    """Normaliza a UTC naive solo para ordenar/comparar fechas del modelo."""
    if valor is not None and getattr(valor, "tzinfo", None) is not None:
        return valor.astimezone(timezone.utc).replace(tzinfo=None)
    return valor


def _es_disputa_resuelta_reciente(p: Package, corte_resueltas) -> bool:
    """Mismo criterio de resuelta reciente que la condición SQL de la ruta."""
    fecha = _fecha_naive(p.resuelta_at)
    return fecha is not None and fecha >= _fecha_naive(corte_resueltas)


def _disputas_candidatos(
    db: Session,
    user: User,
    cfg: dict,
    zona,
    *,
    q: str,
    torre: str,
    apto: str,
    desde: str,
    hasta: str,
    corte_resueltas,
) -> list[Package]:
    """Paquetes en disputa abierta o resueltos dentro del rango, con filtros.

    Los campos PII (`tower`, `apartment`, `short_code`, nombres, guía y
    descripción) están cifrados o hasheados en la base: se cargan los
    candidatos ya acotados por conjunto/estado/fecha y se filtran en memoria
    con la misma normalización que el historial.
    """
    q = (q or "").strip()[:60]
    query = _query_base_disputas(
        db, user, desde=desde, hasta=hasta, zona=zona
    ).filter(
        or_(
            and_(
                Package.status == "disputa",
                Package.resuelta_at.is_(None),
            ),
            _condicion_resuelta_reciente(corte_resueltas),
        ),
    )
    candidatos = (
        query.options(
            load_only(
                Package.id,
                Package.uuid,
                Package.short_code,
                Package.resident_id,
                Package.tercero,
                Package.nombre_tercero,
                Package.description,
                Package.numero_guia,
                Package.tower,
                Package.apartment,
                Package.status,
                Package.delivered_at,
                Package.resuelta_porteria,
                Package.resuelta_residente,
                Package.resuelta_at,
            )
        )
        .all()
    )
    tokens, usar_etiqueta = preparar_consulta(cfg, q) if q else ([], True)
    if q:
        if len(q) < MIN_LARGO_BUSQUEDA or not tokens:
            candidatos = []
        else:
            residentes = _usuarios_por_ids(
                db,
                {p.resident_id for p in candidatos},
                exigir_conjunto(user),
                solo_residentes=False,
            )

            def _coincide(p: Package) -> bool:
                residente = residentes.get(p.resident_id) if not p.tercero else None
                campos = campos_busqueda(
                    cfg,
                    p.tower,
                    p.apartment,
                    extra=[
                        p.short_code,
                        p.nombre_tercero,
                        p.numero_guia,
                        p.description,
                        residente.nombres if residente is not None else None,
                        residente.apellidos if residente is not None else None,
                    ],
                    usar_etiqueta=usar_etiqueta,
                )
                return coincide(normalizar_campos(campos), tokens)

            candidatos = [p for p in candidatos if _coincide(p)]
    if cfg["usa_torre"] and torre:
        buscada = torre.upper()
        candidatos = [
            p for p in candidatos if (p.tower or "").strip().upper() == buscada
        ]
    if apto:
        buscado = apto.upper()
        candidatos = [
            p for p in candidatos if (p.apartment or "").strip().upper() == buscado
        ]
    return candidatos


def _ordenar_disputas(items: list[Package], estado: str, orden: str) -> list[Package]:
    if estado == "resuelta" and orden == "reciente":
        # Con reverse=True, True (fecha presente) va antes que False (None).
        return sorted(
            items,
            key=lambda p: (
                p.resuelta_at is not None,
                _fecha_naive(p.resuelta_at) or datetime.min,
            ),
            reverse=True,
        )
    if orden == "reciente":
        return sorted(
            items,
            key=lambda p: (
                p.delivered_at is not None,
                _fecha_naive(p.delivered_at) or datetime.min,
            ),
            reverse=True,
        )
    return sorted(
        items,
        key=lambda p: (
            p.delivered_at is None,
            _fecha_naive(p.delivered_at) or datetime.min,
        ),
    )


def pager(
    pagina: int,
    anterior: bool,
    siguiente: bool,
    ruta: str,
    filtros: dict,
    clave: str,
    *,
    total_paginas: int | None = None,
    total_items: int | None = None,
    ancla: str = "",
) -> dict:
    """Contexto del paginador; los enlaces conservan todos los filtros y el ancla."""
    limpios = {k: v for k, v in filtros.items() if v}
    sufijo = f"#{ancla}" if ancla else ""
    return {
        "pagina": pagina,
        "anterior": anterior,
        "siguiente": siguiente,
        "total_paginas": total_paginas,
        "total_items": total_items,
        "clave": clave,
        "ruta": ruta,
        "filtros": limpios,
        "ancla": ancla,
        "url_anterior": ruta + "?" + urlencode({**limpios, clave: pagina - 1}) + sufijo,
        "url_siguiente": ruta + "?" + urlencode({**limpios, clave: pagina + 1}) + sufijo,
    }


# --- Sesión ----------------------------------------------------------------


RUTAS_MEDICION_PUBLICA = frozenset(
    {"/", "/suscribirse", "/acerca", "/condiciones", "/suscripcion/confirmada"}
)
# La confirmación de compra reporta a Google Ads la primera vez que el
# navegador del comprador ve el pago aprobado; la ventana acota el alcance a
# compras recientes y evita convertir suscripciones viejas (#386).
CONVERSION_COMPRA_VENTANA = timedelta(days=30)
CONVERSION_VALOR_MAXIMO = 1_000_000_000
# Etiqueta de conversión «Purchase» de Google Ads (cuenta admin@vie-app.co).
CONVERSION_GOOGLE_DESTINO = "AW-18659109268/O6gYCLay1NUdEJTTrcFF"
_CLAVES_RESUMEN_PUBLICO = (
    "estado",
    "acceso",
    "periodo_fin",
    "gracia_hasta",
    "precio_cop",
    "email_soporte",
    "prueba_activa",
    "prueba_fin",
    "dias_restantes",
    "prueba_por_vencer",
    "prueba_vencida",
)


def _marcar_medicion_publica(request: Request, user: User | None) -> None:
    """Única fuente de verdad: marca la página y emite su nonce en el mismo acto.

    El middleware lee `request.state.medicion` y `request.state.csp_nonce` después
    del handler; así no puede haber cabecera con nonce sin plantilla que lo use ni
    al revés. Aplica a visitantes sin sesión en las rutas públicas; la confirmación
    de compra la llama con `None` tras validar su cookie firmada, porque su
    plantilla nunca muestra datos de cuenta.
    """
    ruta = request.url.path.rstrip("/") or "/"
    if user is None and ruta in RUTAS_MEDICION_PUBLICA:
        request.state.medicion = True
        request.state.csp_nonce = token_urlsafe(16)


@router.get("/", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)):
    user = current_user_or_none(request, db)
    if user is None:
        _marcar_medicion_publica(request, user)
        config = suscripciones.config_lectura(db)
        estadisticas_landing = None
        try:
            if estadisticas_web.mostrar_en_landing(db):
                estadisticas_landing = estadisticas_web.resumen_publico(db)
        except Exception as exc:
            # La landing nunca se cae por estadísticas: se oculta la sección.
            log.warning(
                "estadisticas_landing_render_error tipo=%s",
                type(exc).__name__,
            )
        return templates.TemplateResponse(
            request,
            "landing.html",
            {
                "user": None,
                "tabs": [],
                "config": config,
                "email_ventas": suscripciones.email_ventas(),
                "estadisticas_landing": estadisticas_landing,
            },
        )
    return RedirectResponse(HOME.get(user.role, "/acerca"), status_code=303)


def _primer_conjunto_activo_org(db: Session, organization_id: int | None) -> Conjunto | None:
    if not organization_id:
        return None
    return (
        db.query(Conjunto)
        .filter(
            Conjunto.organization_id == organization_id,
            Conjunto.active.is_(True),
        )
        .order_by(Conjunto.id.asc())
        .first()
    )


def _crear_sesion_o_revertir(
    response,
    user: User,
    db: Session,
    *,
    cid_inicial: int | None = None,
) -> None:
    """Crea la sesión y confirma el hash con los cambios de autenticación ya preparados."""
    habia_sesion_previa = user.sesion_hash is not None
    username = user.username
    cid_efectivo = cid_inicial
    if user.role == ROLE_ORG_ADMIN and cid_efectivo is None:
        primero = _primer_conjunto_activo_org(db, user.organization_id)
        cid_efectivo = primero.id if primero is not None else None
    codigo_conjunto = codigo_conjunto_log(user)
    try:
        create_session(response, user, conjunto_activo_id=cid_efectivo)
        db.commit()
    except Exception:
        db.rollback()
        db.expire(user)
        raise
    if habia_sesion_previa:
        log.info("sesion_reemplazada usuario=%s conjunto=%s", username, codigo_conjunto)


def _aviso_sesion_reemplazada(request: Request, db: Session) -> bool:
    """Aviso derivado en servidor: solo si la cookie actual fue desplazada.

    Se evalúa igual en el GET y en el re-render de un POST fallido; no lee
    `motivo` ni usuario de la URL y nunca precarga el nombre desde la cookie.
    Sin cookie de sesión no consulta la base en el camino de login fallido; con
    cookie (aunque sea inválida) valida la sesión para clasificar el motivo, un
    costo acotado por verificar_limite en /login."""
    if not request.cookies.get(SESSION_COOKIE):
        return False
    if current_user_or_none(request, db) is not None:
        return False
    return es_sesion_reemplazada(request)


@router.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    conjunto: str = "",
    usuario: str = "",
    db: Session = Depends(get_db),
):
    user = current_user_or_none(request, db)
    if user:
        return RedirectResponse(HOME.get(user.role, "/acerca"), status_code=303)
    sesion_reemplazada = es_sesion_reemplazada(request)
    codigo = normalizar_codigo(conjunto)
    if not CODIGO_RE.fullmatch(codigo):
        codigo = leer_conjunto(request)
    conjunto_actual = conjunto_por_codigo(db, codigo) if CODIGO_RE.fullmatch(codigo) else None
    config_login = suscripciones.config_lectura(db)
    response = templates.TemplateResponse(
        request,
        "login.html",
        {
            "user": None,
            "conjunto": codigo,
            "username": usuario,
            "sesion_reemplazada": sesion_reemplazada,
            "perfil": perfil_traducido_seguro(conjunto_actual.pais if conjunto_actual else None),
            "email_soporte": config_login.email_soporte,
            "prueba_habilitada": bool(config_login.prueba_habilitada),
        },
    )
    if request.cookies.get(SESSION_COOKIE) and not sesion_reemplazada:
        # Sesión inválida (conjunto desactivado, usuario inactivo, token viejo):
        # se borra para no arrastrarla en cada request. La desplazada se
        # conserva hasta el login exitoso para que el aviso sobreviva recargas;
        # cada recarga de /login revalida esa cookie para recomputar el aviso.
        destroy_session(response)
    return response


def _codigo_de(user: User) -> str:
    """Código que se recuerda en la cookie: sale de la cuenta, no del formulario."""
    if user.role == ROLE_ORG_ADMIN:
        org = getattr(user, "organization", None)
        return (org.code or "") if org is not None else ""
    if user.conjunto_id and user.conjunto is not None:
        return user.conjunto.code
    return CODIGO_PLATAFORMA if user.role == ROLE_SUPERADMIN else ""


_HASH_FICTICIO_LOGIN = hash_password("vie-login-sin-usuario")


def _verificar_password_login(user: User | None, password: str) -> bool:
    """Ejecuta bcrypt también cuando el usuario no existe para no filtrar por tiempo."""
    if user is not None:
        return verify_password(password, user.password_hash)
    verify_password(password, _HASH_FICTICIO_LOGIN)
    return False


def _usuario_de_login(db: Session, codigo: str, username: str) -> User | None:
    """Usuario que corresponde al código y nombre tecleados, o None.

    Soporta `plataforma` (`superadmin`), código dedicado de organización
    (`org_admin`, #467) y código de conjunto (`admin`, `guarda`, `residente`,
    `piscina`). Cualquier fallo devuelve el mismo None para no revelar códigos.
    """
    nombre = username.strip().lower()
    if not nombre or not codigo or not CODIGO_RE.fullmatch(codigo):
        return None
    if codigo == CODIGO_PLATAFORMA:
        user = (
            db.query(User)
            .filter(User.role == ROLE_SUPERADMIN, User.username == nombre, User.conjunto_id.is_(None))
            .first()
        )
        return user if user and user.active else None
    org_actual = organizacion_por_codigo(db, codigo)
    if org_actual is not None:
        user = (
            db.query(User)
            .options(joinedload(User.organization))
            .filter(
                User.role == ROLE_ORG_ADMIN,
                User.organization_id == org_actual.id,
                User.conjunto_id.is_(None),
                User.username == nombre,
            )
            .first()
        )
        return user if user and user.active else None
    conjunto_actual = conjunto_por_codigo(db, codigo)
    if conjunto_actual is None or not conjunto_actual.active:
        return None
    user = (
        db.query(User)
        .filter(
            User.conjunto_id == conjunto_actual.id,
            User.username == nombre,
            User.role.notin_((ROLE_SUPERADMIN, ROLE_ORG_ADMIN)),
        )
        .first()
    )
    return user if user and user.active else None


@router.post("/login")
def login(
    request: Request,
    conjunto: str = Form(...),
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    exigir_origen(request, db, requerido=True)
    verificar_limite(request, "login", 10, 600)
    codigo = normalizar_codigo(conjunto)
    user = _usuario_de_login(db, codigo, username)
    if not _verificar_password_login(user, password):
        registrar_intento(request, "login")
        conjunto_actual = (
            conjunto_por_codigo(db, codigo) if CODIGO_RE.fullmatch(codigo) else None
        )
        ip = ip_cliente(request)
        log.warning(
            "login_fallido ip=%s conjunto=%s usuario=%s",
            ip,
            codigo,
            username,
        )
        if log.isEnabledFor(logging.DEBUG):
            log.debug(
                "login_fallido_peer ip=%s peer=%s",
                ip,
                ip_socket(request),
            )
        config_login = suscripciones.config_lectura(db)
        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "user": None,
                "error": i18n.tr(request, "login.error_credenciales"),
                "conjunto": codigo,
                "username": username,
                "sesion_reemplazada": _aviso_sesion_reemplazada(request, db),
                "perfil": perfil_traducido_seguro(
                    conjunto_actual.pais if conjunto_actual else None
                ),
                "email_soporte": config_login.email_soporte,
                "prueba_habilitada": bool(config_login.prueba_habilitada),
            },
        )
    # 2FA activo se exige a cualquier rol. El flag solo permite desactivarlo
    # para admin, org_admin y plataforma en tests; guarda/residente siempre lo conservan.
    if user.totp_enabled and user.totp_secret and (
        user.role not in ROLES_2FA_OBLIGATORIO or enforce_admin_2fa()
    ):
        log.info("login_pw_ok_2fa_pendiente usuario=%s conjunto=%s", user.username, codigo)
        response = RedirectResponse("/login/2fa", status_code=303)
        create_pre2fa(response, user.id)
        return response
    # SOC2 CC6.1: administración, org_admin y plataforma sin 2FA deben configurarlo
    if user.role in ROLES_2FA_OBLIGATORIO and enforce_admin_2fa():
        log.info("admin_sin_2fa_setup_requerido usuario=%s conjunto=%s", user.username, codigo)
        response = RedirectResponse("/login/2fa-setup", status_code=303)
        create_pre2fa(response, user.id)
        return response
    log.info("login_ok usuario=%s conjunto=%s", user.username, codigo)
    codigo_cookie = _codigo_de(user)
    destino = HOME.get(user.role, "/acerca")
    cid_inicial = None
    if user.role == ROLE_ORG_ADMIN:
        primero = _primer_conjunto_activo_org(db, user.organization_id)
        if primero is None:
            destino = "/org/sin-conjuntos"
        else:
            cid_inicial = primero.id
    response = RedirectResponse(destino, status_code=303)
    _crear_sesion_o_revertir(response, user, db, cid_inicial=cid_inicial)
    recordar_conjunto(response, codigo_cookie)
    return response


def _pre2fa_user(request: Request, db: Session) -> User | None:
    from app.auth import read_pre2fa as _read

    uid = _read(request)
    if uid is None:
        return None
    u = (
        db.query(User)
        .options(joinedload(User.conjunto), joinedload(User.organization))
        .filter(User.id == uid)
        .first()
    )
    if u is None or not u.active:
        return None
    if u.role == ROLE_SUPERADMIN:
        return u if u.conjunto_id is None else None
    if u.role == ROLE_ORG_ADMIN:
        return u if (u.conjunto_id is None and u.organization_id is not None and u.organization is not None) else None
    if u.conjunto_id is None or u.conjunto is None or not u.conjunto.active:
        return None
    return u


@router.get("/login/2fa", response_class=HTMLResponse)
def login_2fa_page(request: Request, db: Session = Depends(get_db)):
    user = _pre2fa_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(
        request,
        "login_2fa.html",
        {"user": None, "perfil": _perfil_de_usuario(user)},
    )


@router.post("/login/2fa")
def login_2fa(
    request: Request,
    code: str = Form(...),
    db: Session = Depends(get_db),
):
    from app import totp as _totp

    exigir_origen(request, db, requerido=True)
    verificar_limite(request, "login-2fa", 5, 300)
    user = _pre2fa_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    ok = False
    consumio_respaldo = False
    respaldo_restante = None
    if user.totp_secret and _totp.verificar(user.totp_secret, code):
        ok = True
    else:
        # Código de respaldo de un solo uso: el consumo y la rotación del hash
        # se confirman juntos en _crear_sesion_o_revertir; si la sesión falla,
        # el rollback no quema el código.
        import json

        try:
            guardados = json.loads(user.totp_backup_hashes or "[]")
        except ValueError:
            guardados = []
        h = _totp.hash_respaldo(code)
        if h in guardados:
            guardados.remove(h)
            respaldo_restante = json.dumps(guardados)
            ok = True
            consumio_respaldo = True
    if not ok:
        registrar_intento(request, "login-2fa")
        log.warning("login_2fa_fallido usuario=%s", user.username)
        return templates.TemplateResponse(
            request,
            "login_2fa.html",
            {
                "user": None,
                "error": i18n.tr(request, "login2fa.error_codigo"),
                "perfil": _perfil_de_usuario(user),
            },
        )
    username = user.username
    codigo_cookie = _codigo_de(user)
    log.info("login_2fa_ok usuario=%s", username)
    if consumio_respaldo:
        user.totp_backup_hashes = respaldo_restante
    response = RedirectResponse(HOME.get(user.role, "/acerca"), status_code=303)
    # El hash y el respaldo restante se confirman en la misma transacción; si
    # falla, el rollback del helper deja el código disponible para reintentar.
    cid_pre = read_pre2fa_cid(request)
    _crear_sesion_o_revertir(response, user, db, cid_inicial=cid_pre)
    if consumio_respaldo:
        log.info("login_2fa_respaldo_usado usuario=%s", username)
    clear_pre2fa(response)
    recordar_conjunto(response, codigo_cookie)
    return response


@router.get("/login/2fa-setup", response_class=HTMLResponse)
def login_2fa_setup_page(request: Request, db: Session = Depends(get_db)):
    from app import totp as _totp

    user = _pre2fa_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user.totp_enabled and user.totp_secret:
        return RedirectResponse("/login/2fa", status_code=303)
    if not user.totp_secret:
        user.totp_secret = _totp.generar_secreto()
        db.commit()
    uri = _totp.uri_aprovisionamiento(user.totp_secret, etiqueta_totp(user))
    return templates.TemplateResponse(
        request,
        "login_2fa_setup.html",
        {
            "user": None,
            "qr": qr_data_uri(uri),
            "secreto": user.totp_secret,
            "perfil": _perfil_de_usuario(user),
        },
    )


@router.post("/login/2fa-setup")
def login_2fa_setup(
    request: Request,
    code: str = Form(...),
    db: Session = Depends(get_db),
):
    import json

    from app import totp as _totp

    exigir_origen(request, db, requerido=True)
    verificar_limite(request, "login-2fa", 5, 300)
    user = _pre2fa_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if not user.totp_secret or not _totp.verificar(user.totp_secret, code):
        registrar_intento(request, "login-2fa")
        log.warning("setup_2fa_fallido usuario=%s", user.username)
        uri = _totp.uri_aprovisionamiento(user.totp_secret or "", etiqueta_totp(user))
        return templates.TemplateResponse(
            request,
            "login_2fa_setup.html",
            {
                "user": None,
                "qr": qr_data_uri(uri),
                "secreto": user.totp_secret,
                "error": i18n.tr(request, "setup2fa.error_codigo"),
                "perfil": _perfil_de_usuario(user),
            },
        )
    username = user.username
    codigo_cookie = _codigo_de(user)
    user.totp_enabled = True
    respaldo = _totp.generar_respaldo()
    user.totp_backup_hashes = json.dumps([_totp.hash_respaldo(c) for c in respaldo])
    # Los códigos solo se muestran una vez; la sesión se crea sobre esta misma
    # respuesta (antes se creaba en un RedirectResponse que nunca se devolvía).
    # El commit del helper confirma también la activación del 2FA y el respaldo.
    response = templates.TemplateResponse(
        request,
        "login_2fa_respaldo.html",
        {"user": user, "codigos": respaldo, "ocultar_menu_flotante": True},
    )
    _crear_sesion_o_revertir(response, user, db, cid_inicial=read_pre2fa_cid(request))
    log.info("setup_2fa_ok usuario=%s", username)
    clear_pre2fa(response)
    recordar_conjunto(response, codigo_cookie)
    return response


@router.get("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    response = RedirectResponse("/login", status_code=303)
    try:
        invalidar_sesion_actual(request, db)
    except Exception:
        # Best-effort: la cookie local se borra igual; el hash caduca con la
        # sesión de 12 h o se reemplaza en el siguiente login de la cuenta.
        log.exception("logout_invalidacion_fallo sesion_servidor_vigente=true")
        db.rollback()
    destroy_session(response)
    return response


@router.get("/acerca", response_class=HTMLResponse)
def acerca_page(request: Request, db: Session = Depends(get_db)):
    """Pública: la historia, principios y cómo colaborar. Sin sesión también."""
    user = current_user_or_none(request, db)
    _marcar_medicion_publica(request, user)
    return templates.TemplateResponse(
        request,
        "acerca.html",
        {
            "user": user,
            "tabs": _nav_con_disputas(db, user) if user else [],
            "config": suscripciones.config_lectura(db),
            "email_ventas": suscripciones.email_ventas(),
        },
    )


# --- Suscripciones públicas -------------------------------------------------

AVISOS_SUSCRIPCION = {
    "cancelada": "suscripcion.aviso.renovacion_cancelada",
    "conjuntos_agregados": "suscripcion.aviso.conjuntos_agregados",
    "exenta": "suscripcion.aviso.exenta",
    "manual_solicitada": "suscripcion.aviso.manual_solicitada",
    "pago_activo": "suscripcion.aviso.pago_activo",
}
_CLAVES_AVISO_VENTAS = frozenset(
    {
        "suscripcion.error.max_conjuntos_organizacion",
        "suscripcion.error.cantidad_invalida",
    }
)
ERRORES_SUSCRIPCION = {
    "cancelar_fallo": "suscripcion.error.cancelar_fallo",
    "mp_no_disponible": "suscripcion.error.mercadopago",
    "pagos_deshabilitados": "suscripcion.error.pagos_deshabilitados",
    "pago_activo": "suscripcion.error.pago_automatico_activo",
    "pago_no_disponible": "suscripcion.error.pago_no_disponible",
    "sin_pago_automatico": "suscripcion.error.sin_pago_automatico",
    "manual_fallo": "suscripcion.error.manual_fallo",
    "conjunto_cambiado": "org.conflicto_pestana",
}


def _mensaje_de_tabla(tabla: dict[str, str], codigo: str | None) -> str | None:
    clave = tabla.get((codigo or "").strip())
    return i18n.t(clave) if clave else None


def _codigo_error_pago(exc: suscripciones.SuscripcionInvalida) -> str:
    if exc.clave == "suscripcion.error.pago_automatico_activo":
        return "pago_activo"
    if exc.clave == "suscripcion.error.pagos_deshabilitados":
        return "pagos_deshabilitados"
    return "pago_no_disponible"


def _preparar_post_suscripcion(request: Request, db: Session, clave_limite: str) -> None:
    verificar_limite(request, clave_limite, 20, 600)
    registrar_intento(request, clave_limite)
    exigir_origen(request, db, requerido=True)


def _modo_pago_valor(valor: str | None) -> bool:
    return (valor or "").strip().lower() in ("1", "true", "si", "sí", "yes", "on")


def _minutos_espera(exc: HTTPException, ventana_seg: int) -> int:
    """Minutos a mostrar en el 429 HTML a partir de Retry-After o la ventana."""
    crudo = (getattr(exc, "headers", None) or {}).get("Retry-After", "")
    try:
        segundos = max(1, int(crudo))
    except (TypeError, ValueError):
        segundos = max(1, int(ventana_seg))
    return max(1, (segundos + 59) // 60)


def _suscripcion_en_prueba(
    db: Session, conjunto_id: int | None, *, ahora: datetime | None = None
) -> bool:
    if conjunto_id is None:
        return False
    conjunto = (
        db.query(Conjunto)
        .options(joinedload(Conjunto.suscripcion).joinedload(Suscripcion.prueba))
        .filter(Conjunto.id == conjunto_id)
        .first()
    )
    if conjunto is None:
        return False
    return suscripciones.en_prueba(getattr(conjunto, "suscripcion", None), ahora)


def _preparar_token_publico(
    request: Request, db: Session, token: str, clave_limite: str
) -> Suscripcion:
    _preparar_post_suscripcion(request, db, clave_limite)
    if not suscripciones.token_publico_valido(token):
        raise HTTPException(404, i18n.t("suscripcion.error.token_invalido"))
    suscripcion = suscripciones.suscripcion_por_token(db, token)
    if suscripcion is None:
        raise HTTPException(404, i18n.t("suscripcion.error.token_invalido"))
    return suscripcion


def _url_estado_token(
    token: str, *, manual: bool = False, error: str | None = None
) -> str:
    ruta = f"/suscripcion/estado/{quote(token, safe='')}"
    parametros: dict[str, str] = {}
    if manual:
        parametros["manual"] = "1"
    if error:
        parametros["error"] = error
    return f"{ruta}?{urlencode(parametros)}" if parametros else ruta


def _url_estado_suscripcion(
    suscripcion: Suscripcion, *, manual: bool = False, error: str | None = None
) -> str:
    return _url_estado_token(
        suscripcion.checkout_token, manual=manual, error=error
    )


def _limpiar_solicitud_prueba(db: Session, solicitud_id: int | None) -> None:
    if solicitud_id is None:
        return
    try:
        db.query(pruebas_gratuitas.SolicitudPrueba).filter(
            pruebas_gratuitas.SolicitudPrueba.id == solicitud_id
        ).delete(synchronize_session=False)
        db.commit()
    except Exception as cleanup_exc:
        db.rollback()
        log.warning(
            "suscripcion_verificacion_limpieza_error solicitud_id=%s tipo=%s",
            solicitud_id,
            type(cleanup_exc).__name__,
        )


def _render_suscribirse(
    request: Request,
    db: Session,
    formulario: dict[str, str],
    error: str | None = None,
    *,
    status_code: int = 200,
    modo_pago: bool = False,
    prueba_ya_usada: bool = False,
    aviso_ventas_error: bool = False,
    usuario: User | None,
):
    _marcar_medicion_publica(request, usuario)
    config = suscripciones.config_lectura(db)
    return templates.TemplateResponse(
        request,
        "suscribirse.html",
        {
            "user": None,
            "tabs": [],
            "config": config,
            "formulario": formulario,
            "error": error,
            "modo_pago": bool(modo_pago),
            "pago_forzado": bool(modo_pago),
            "prueba_habilitada": bool(config.prueba_habilitada and not modo_pago),
            "prueba_ya_usada": bool(prueba_ya_usada),
            "aviso_ventas_error": bool(aviso_ventas_error),
            "alta_pagada_url": "/suscribirse?pago=1",
            "enlace_manual": suscripciones.enlace_correo_contacto(
                config.email_soporte
            ),
            "email_ventas": suscripciones.email_ventas(),
        },
        status_code=status_code,
    )


@router.get("/suscribirse", response_class=HTMLResponse)
def suscribirse_page(request: Request, pago: str = "", db: Session = Depends(get_db)):
    user = current_user_or_none(request, db)
    if user is not None:
        if es_admin_conjunto(user):
            destino = (
                "/suscripcion"
                if conjunto_activo_id(user) is not None
                else "/org/sin-conjuntos"
            )
        else:
            destino = HOME.get(user.role, "/acerca")
        return RedirectResponse(destino, status_code=303)
    modo_pago = _modo_pago_valor(pago)
    return _render_suscribirse(
        request,
        db,
        {
            "pais": PAIS_DEFECTO,
            "organizacion": "",
            "codigo_organizacion": "",
            "conjunto": "",
            "codigo": "",
            "plan": "conjunto",
            "cantidad": 1,
            "extras": [],
            "pago": "1" if modo_pago else "",
        },
        modo_pago=modo_pago,
        usuario=user,
    )


@router.post("/suscribirse", response_class=HTMLResponse)
def suscribirse_post(
    request: Request,
    organizacion: str = Form(""),
    codigo_organizacion: str = Form(""),
    conjunto: str = Form(""),
    codigo: str = Form(""),
    pais: str = Form(PAIS_DEFECTO),
    nombres: str = Form(""),
    apellidos: str = Form(""),
    username: str = Form(""),
    email: str = Form(""),
    password: str = Form(""),
    plan: str = Form("conjunto"),
    cantidad: int = Form(1),
    conjunto_extra: list[str] = Form([]),
    codigo_extra: list[str] = Form([]),
    accion: str = Form(""),
    pago: str = Form(""),
    db: Session = Depends(get_db),
):
    usuario = current_user_or_none(request, db)
    plan_normalizado = (plan or "conjunto").strip().lower()
    extras = [
        {"conjunto": nombre, "codigo": (codigo_extra[i] if i < len(codigo_extra) else "").strip().lower()}
        for i, nombre in enumerate(conjunto_extra)
    ]
    modo_pago = _modo_pago_valor(pago) or _modo_pago_valor(
        request.query_params.get("pago")
    )
    formulario = {
        "organizacion": organizacion,
        "codigo_organizacion": (
            codigo_organizacion.strip().lower()
            if plan_normalizado == "organizacion"
            else ""
        ),
        "conjunto": conjunto,
        "codigo": codigo.strip().lower(),
        "pais": pais,
        "nombres": nombres,
        "apellidos": apellidos,
        "username": username.strip(),
        "email": email,
        "plan": plan_normalizado,
        "cantidad": cantidad,
        "extras": extras,
        "pago": "1" if modo_pago else "",
    }
    try:
        _preparar_post_suscripcion(request, db, "suscribirse")
    except HTTPException as exc:
        if exc.status_code == 429:
            error = i18n.tr(
                request,
                "suscripcion.error.demasiados_intentos",
                minutos=_minutos_espera(exc, 600),
            )
            return _render_suscribirse(
                request,
                db,
                formulario,
                error,
                status_code=429,
                modo_pago=modo_pago,
                usuario=usuario,
            )
        if exc.status_code == 403:
            return _render_suscribirse(
                request,
                db,
                formulario,
                i18n.tr(request, "suscripcion.error.origen_invalido"),
                status_code=403,
                modo_pago=modo_pago,
                usuario=usuario,
            )
        raise
    config = suscripciones.config_lectura(db)
    accion_normalizada = (accion or "").strip().lower()
    if not accion_normalizada:
        accion_normalizada = (
            "prueba"
            if config.prueba_habilitada and not modo_pago
            else "mercadopago"
        )
    acciones_validas = {"mercadopago", "manual"}
    if config.prueba_habilitada and not modo_pago:
        acciones_validas.add("prueba")
    if accion_normalizada not in acciones_validas:
        return _render_suscribirse(
            request,
            db,
            formulario,
            i18n.tr(request, "suscripcion.error.accion_invalida"),
            status_code=400,
            modo_pago=modo_pago,
            usuario=usuario,
        )
    if plan_normalizado not in ("conjunto", "organizacion"):
        return _render_suscribirse(
            request,
            db,
            formulario,
            i18n.tr(request, "suscripcion.error.plan_invalido"),
            status_code=400,
            modo_pago=modo_pago,
            usuario=usuario,
        )
    if accion_normalizada == "mercadopago" and not config.pagos_habilitados:
        return _render_suscribirse(
            request,
            db,
            formulario,
            i18n.tr(request, "suscripcion.error.pagos_deshabilitados"),
            status_code=400,
            modo_pago=modo_pago,
            usuario=usuario,
        )
    if plan_normalizado == "organizacion":
        maximo = int(config.max_conjuntos_organizacion)
        if cantidad < 2 or cantidad > maximo:
            return _render_suscribirse(
                request,
                db,
                formulario,
                i18n.tr(request, "suscripcion.error.cantidad_invalida", maximo=maximo),
                status_code=400,
                modo_pago=modo_pago,
                usuario=usuario,
                aviso_ventas_error=True,
            )
        if (
            len(conjunto_extra) != cantidad - 1
            or len(codigo_extra) != cantidad - 1
            or any(not nombre.strip() or not codigo_extra[i].strip() for i, nombre in enumerate(conjunto_extra))
        ):
            return _render_suscribirse(
                request,
                db,
                formulario,
                i18n.tr(request, "suscripcion.error.conjuntos_incompletos"),
                status_code=400,
                modo_pago=modo_pago,
                usuario=usuario,
            )
        pares = [(conjunto, codigo)] + [
            (conjunto_extra[i], codigo_extra[i]) for i in range(cantidad - 1)
        ]
    else:
        pares = [(conjunto, codigo)]
    # Con la prueba habilitada, cualquier alta sin modo pago crea la prueba
    # (también mercadopago/manual, que luego abren el checkout o la solicitud),
    # así que todos esos caminos comparten el límite estricto de la prueba.
    # El alta pagada pura entra por /suscribirse?pago=1 con modo_pago=True.
    intenta_prueba = bool(
        config.prueba_habilitada
        and not modo_pago
        and accion_normalizada in ("prueba", "mercadopago", "manual")
    )
    if intenta_prueba:
        try:
            verificar_limite(request, "suscribirse-prueba", 5, 3600)
            registrar_intento(request, "suscribirse-prueba")
        except HTTPException as exc:
            if exc.status_code != 429:
                raise
            return _render_suscribirse(
                request,
                db,
                formulario,
                i18n.tr(
                    request,
                    "suscripcion.error.demasiados_intentos",
                    minutos=_minutos_espera(exc, 3600),
                ),
                status_code=429,
                modo_pago=modo_pago,
                usuario=usuario,
            )
    if intenta_prueba:
        solicitud_id = None
        try:
            validado = suscripciones.validar_alta_publica(
                db,
                organizacion=organizacion,
                conjuntos=pares,
                pais=pais,
                nombres=nombres,
                apellidos=apellidos,
                username=username,
                email=email,
                password=password,
                codigo_organizacion=(
                    codigo_organizacion if plan_normalizado == "organizacion" else None
                ),
                idioma=i18n.idioma_contexto(),
            )
            solicitud, token = pruebas_gratuitas.preparar_solicitud_prueba(
                db, validado=validado, idioma=validado["idioma"]
            )
            solicitud_id = solicitud.id
            db.commit()
            prueba_correo.enviar_verificacion(
                db,
                request,
                destinatario=validado["email"],
                organizacion=validado["organizacion"],
                conjunto=validado["conjuntos"][0][0],
                dias=int(validado["cfg"].prueba_dias),
                horas=pruebas_gratuitas.horas_verificacion_prueba(),
                token=token,
                idioma=validado["idioma"],
                email_soporte=validado["cfg"].email_soporte,
                limite=int(validado["cfg"].prueba_limite_usuarios),
                codigo_organizacion=validado.get("codigo_organizacion"),
            )
        except suscripciones.SuscripcionInvalida as exc:
            db.rollback()
            return _render_suscribirse(
                request,
                db,
                formulario,
                i18n.tr(request, exc.clave, **exc.parametros),
                status_code=400,
                modo_pago=modo_pago,
                usuario=usuario,
                prueba_ya_usada=exc.clave == pruebas_gratuitas.CLAVE_PRUEBA_YA_USADA,
                aviso_ventas_error=exc.clave in _CLAVES_AVISO_VENTAS,
            )
        except prueba_correo.CorreoNoDisponible:
            if solicitud_id is not None:
                _limpiar_solicitud_prueba(db, solicitud_id)
            else:
                db.rollback()
            log.warning("suscripcion_verificacion_correo_no_disponible")
            return _render_suscribirse(
                request,
                db,
                formulario,
                i18n.tr(request, "suscripcion.error.verificacion_correo"),
                status_code=503,
                modo_pago=modo_pago,
                usuario=usuario,
            )
        except Exception:
            db.rollback()
            _limpiar_solicitud_prueba(db, solicitud_id)
            log.exception("suscripcion_verificacion_error")
            raise
        return RedirectResponse("/suscribirse/verificar-correo", status_code=303)
    try:
        creadas = suscripciones.crear_suscripciones_pendientes(
            db,
            organizacion=organizacion,
            conjuntos=pares,
            pais=pais,
            nombres=nombres,
            apellidos=apellidos,
            username=username,
            email=email,
            password=password,
            codigo_organizacion=(
                codigo_organizacion if plan_normalizado == "organizacion" else None
            ),
            idioma=i18n.idioma_contexto(),
            permitir_prueba=not modo_pago,
        )
    except suscripciones.SuscripcionInvalida as exc:
        db.rollback()
        return _render_suscribirse(
            request,
            db,
            formulario,
            i18n.tr(request, exc.clave, **exc.parametros),
            status_code=400,
            modo_pago=modo_pago,
            usuario=usuario,
            prueba_ya_usada=exc.clave == pruebas_gratuitas.CLAVE_PRUEBA_YA_USADA,
            aviso_ventas_error=exc.clave in _CLAVES_AVISO_VENTAS,
        )
    except Exception:
        db.rollback()
        log.exception("suscripcion_post_error")
        raise
    suscripcion = creadas[0]
    token_estado = suscripcion.checkout_token
    id_estado = suscripcion.id
    org_alta_id = (
        int(suscripcion.conjunto.organization_id)
        if len(creadas) > 1 and suscripcion.conjunto is not None
        else None
    )
    org_alta_code = (
        suscripcion.conjunto.organization.code
        if len(creadas) > 1
        and suscripcion.conjunto is not None
        and suscripcion.conjunto.organization is not None
        else None
    )

    def _adjuntar_cookie_org_alta(resp: Response) -> Response:
        if org_alta_id and org_alta_code:
            create_org_alta_cookie(resp, org_alta_id, org_alta_code)
        return resp

    if accion_normalizada == "manual":
        try:
            for creada in creadas:
                suscripciones.solicitar_pago_manual(db, creada)
        except Exception:
            db.rollback()
            log.exception("suscripcion_solicitud_manual_error id=%s", id_estado)
            return _adjuntar_cookie_org_alta(
                RedirectResponse(
                    _url_estado_token(token_estado, error="manual_fallo"),
                    status_code=303,
                )
            )
        return _adjuntar_cookie_org_alta(
            RedirectResponse(
                _url_estado_suscripcion(suscripcion, manual=True),
                status_code=303,
            )
        )
    try:
        return _adjuntar_cookie_org_alta(
            _iniciar_pago_suscripcion(db, suscripcion, request)
        )
    except suscripciones.SuscripcionInvalida as exc:
        db.rollback()
        log.warning(
            "suscripcion_post_pago_rechazado id=%s clave=%s",
            id_estado,
            exc.clave,
        )
        return _adjuntar_cookie_org_alta(
            RedirectResponse(
                _url_estado_token(token_estado, error=_codigo_error_pago(exc)),
                status_code=303,
            )
        )


def _render_verificacion_prueba(
    request: Request,
    db: Session,
    estado: str,
    *,
    datos: dict | None = None,
    status_code: int = 200,
):
    config = suscripciones.config_lectura(db)
    user = current_user_or_none(request, db)
    contexto = {
        "user": user,
        "tabs": _nav_con_disputas(db, user) if user else [],
        "config": config,
        "estado": estado,
        "datos": datos or {},
        "dias": int((datos or {}).get("dias") or config.prueba_dias),
        "limite": int(
            (datos or {}).get("limite") or config.prueba_limite_usuarios
        ),
        "horas": pruebas_gratuitas.horas_verificacion_prueba(),
        "email_soporte": config.email_soporte,
    }
    return templates.TemplateResponse(
        request,
        "suscribirse_verificar.html",
        contexto,
        status_code=status_code,
        headers={"Cache-Control": "no-store"},
    )


@router.get("/suscribirse/verificar-correo", response_class=HTMLResponse)
def suscribirse_verificar_correo_page(request: Request, db: Session = Depends(get_db)):
    return _render_verificacion_prueba(request, db, "enviado")


@router.get("/suscribirse/verificar/{token}", response_class=HTMLResponse)
def suscribirse_verificar_token(
    request: Request,
    token: str,
    db: Session = Depends(get_db),
):
    try:
        verificar_limite(request, "verificar-prueba", 30, 600)
        registrar_intento(request, "verificar-prueba")
    except HTTPException as exc:
        if exc.status_code != 429:
            raise
        return _render_verificacion_prueba(
            request, db, "limite", status_code=429
        )
    resultado = pruebas_gratuitas.confirmar_solicitud_prueba(db, token)
    estado = str(resultado.get("estado") or "invalida")
    if estado == "confirmada":
        log.info("prueba_correo_confirmado codigo=%s", resultado.get("codigo"))
        return _render_verificacion_prueba(
            request, db, "confirmada", datos=resultado, status_code=200
        )
    status_code = {
        "expirada": 410,
        "deshabilitada": 410,
        "conflicto": 409,
    }.get(estado, 400)
    return _render_verificacion_prueba(
        request, db, estado, datos=resultado, status_code=status_code
    )


def _iniciar_pago_suscripcion(
    db: Session,
    suscripcion: Suscripcion,
    request: Request,
    *,
    administracion: bool = False,
) -> RedirectResponse:
    fallback = (
        "/suscripcion?manual=1"
        if administracion
        else _url_estado_suscripcion(suscripcion, manual=True)
    )
    try:
        url = suscripciones.iniciar_pago_mercadopago(
            db,
            suscripcion,
            base_url=suscripciones.resolver_base_publica(request, db),
        )
        return RedirectResponse(url, status_code=303)
    except mercadopago.MercadoPagoNoConfigurado:
        log.warning("suscripcion_mercadopago_sin_configurar id=%s", suscripcion.id)
        suscripciones.registrar_fallo_pago(
            db, suscripcion, motivo=suscripciones.ERROR_PAGO_SIN_CONFIGURAR
        )
        return RedirectResponse(fallback, status_code=303)
    except mercadopago.MercadoPagoError as exc:
        log.warning(
            "suscripcion_mercadopago_error id=%s status=%s",
            suscripcion.id,
            exc.status,
        )
        suscripciones.registrar_fallo_pago(
            db, suscripcion, motivo=suscripciones.ERROR_PAGO_FALLO
        )
        return RedirectResponse(fallback, status_code=303)


def _sincronizar_cobro_pendiente(db: Session, suscripcion: Suscripcion) -> bool:
    """Devuelve True si no había nada pendiente o la sincronización terminó."""
    if not (suscripcion.preapproval_id and mercadopago.configurado()):
        return True
    if (
        suscripciones.estado_efectivo(suscripcion)
        not in suscripciones.ESTADOS_CON_ACCESO_PAGADO
    ):
        try:
            suscripciones.sincronizar_cobros_pendientes(db, suscripcion)
        except Exception:
            db.rollback()
            log.exception("suscripcion_estado_sync_error id=%s", suscripcion.id)
            return False
    return True


def _resumen_publico(resumen: dict) -> dict:
    vista = {clave: resumen.get(clave) for clave in _CLAVES_RESUMEN_PUBLICO}
    vista["solicitud_manual"] = bool(resumen.get("solicitud_manual"))
    return vista


def _compra_reciente(
    suscripcion: Suscripcion, ahora: datetime | None = None
) -> bool:
    inicio = getattr(suscripcion, "periodo_inicio", None)
    return inicio is not None and inicio >= (ahora or utcnow()) - CONVERSION_COMPRA_VENTANA


def _compra_confirmable(
    suscripcion: Suscripcion, ahora: datetime | None = None
) -> bool:
    """La suscripción es de pago vigente, reciente y aún sin conversión."""
    if suscripcion.conversion_google_en is not None:
        return False
    if (
        suscripciones.estado_efectivo(suscripcion, ahora)
        not in suscripciones.ESTADOS_CON_ACCESO_PAGADO
    ):
        return False
    return _compra_reciente(suscripcion, ahora)


def _render_estado_suscripcion(
    request: Request,
    db: Session,
    suscripcion: Suscripcion,
    *,
    status_code: int = 200,
    error: str | None = None,
    sincronizar: bool = True,
):
    if sincronizar:
        _sincronizar_cobro_pendiente(db, suscripcion)
    resumen = suscripciones.resumen_suscripcion(db, suscripcion.conjunto)
    admin = suscripcion.admin
    conjunto = suscripcion.conjunto
    user_actual = current_user_or_none(request, db)
    mostrar_detalle = bool(
        user_actual is not None
        and (
            (
                user_actual.role == ROLE_ADMIN
                and getattr(user_actual, "conjunto_id", None) == suscripcion.conjunto_id
            )
            or (
                user_actual.role == ROLE_ORG_ADMIN
                and conjunto is not None
                and user_actual.organization_id is not None
                and conjunto.organization_id == user_actual.organization_id
            )
        )
    )
    resumen_vista = resumen if mostrar_detalle else _resumen_publico(resumen)
    org_alta = read_org_alta_cookie(request)
    codigo_org_alta = ""
    if (
        org_alta is not None
        and conjunto is not None
        and conjunto.organization_id == org_alta[0]
    ):
        codigo_org_alta = (
            conjunto.organization.code
            if conjunto.organization is not None and conjunto.organization.code
            else org_alta[1]
        )
    elif (
        mostrar_detalle
        and conjunto is not None
        and conjunto.organization is not None
        and conjunto.organization.code
        and (
            (
                user_actual is not None
                and user_actual.role == ROLE_ORG_ADMIN
                and user_actual.organization_id is not None
                and user_actual.organization_id == conjunto.organization_id
            )
            or (admin is not None and admin.role == ROLE_ORG_ADMIN)
        )
    ):
        codigo_org_alta = conjunto.organization.code
    login_url = (
        f"/login?conjunto={quote(codigo_org_alta, safe='')}"
        if codigo_org_alta
        else "/login"
    )
    return templates.TemplateResponse(
        request,
        "suscripcion_estado.html",
        {
            "user": user_actual,
            "tabs": _nav_con_disputas(db, user_actual) if user_actual else [],
            "token": suscripcion.checkout_token,
            "suscripcion": suscripcion if mostrar_detalle else None,
            "resumen": resumen_vista,
            "error": _mensaje_de_tabla(ERRORES_SUSCRIPCION, error),
            "conjunto": conjunto if mostrar_detalle else None,
            "organizacion": (
                conjunto.organization
                if mostrar_detalle and conjunto is not None
                else None
            ),
            "admin": admin if mostrar_detalle else None,
            "codigo_org_alta": codigo_org_alta,
            "login_url": login_url,
            "enlace_manual": suscripciones.enlace_correo_manual(
                db, suscripcion, idioma=i18n.idioma_contexto()
            ),
            "email_soporte": resumen["email_soporte"],
            "referencia_manual": f"VIE-{suscripcion.id}",
            "estados_validos": suscripciones.ESTADOS_VISIBLES,
            "estados_terminales": sorted(suscripciones.ESTADOS_TERMINALES_SONDEO),
            "pagos_habilitados": resumen["pagos_habilitados"],
            "mostrar_manual": resumen["estado"]
            not in suscripciones.ESTADOS_CON_ACCESO_PAGADO,
            "mostrar_detalle": mostrar_detalle,
            "idioma": i18n.idioma_contexto(),
        },
        status_code=status_code,
        headers={"Cache-Control": "no-store"},
    )


def _render_estado_no_encontrada(request: Request, db: Session):
    config = suscripciones.config_lectura(db)
    user = current_user_or_none(request, db)
    return templates.TemplateResponse(
        request,
        "suscripcion_estado.html",
        {
            "user": user,
            "tabs": _nav_con_disputas(db, user) if user else [],
            "no_encontrada": True,
            "idioma": i18n.idioma_contexto(),
            "estados_validos": suscripciones.ESTADOS_VISIBLES,
            "estados_terminales": sorted(suscripciones.ESTADOS_TERMINALES_SONDEO),
            "pagos_habilitados": config.pagos_habilitados,
            "email_soporte": config.email_soporte,
        },
        status_code=404,
        headers={"Cache-Control": "no-store"},
    )


def _render_confirmacion_compra(
    request: Request,
    db: Session,
    suscripcion: Suscripcion,
    medicion_compra: dict | None,
):
    """Confirmación pública de compra: sin token ni datos de cuenta (#386)."""
    resumen = suscripciones.resumen_suscripcion(db, suscripcion.conjunto)
    resumen_vista = _resumen_publico(resumen)
    return templates.TemplateResponse(
        request,
        "suscripcion_estado.html",
        {
            "user": None,
            "tabs": [],
            "token": None,
            "suscripcion": None,
            "resumen": resumen_vista,
            "error": None,
            "conjunto": None,
            "organizacion": None,
            "admin": None,
            "login_url": "/login",
            "enlace_manual": "",
            "email_soporte": resumen["email_soporte"],
            "estados_validos": suscripciones.ESTADOS_VISIBLES,
            "estados_terminales": sorted(suscripciones.ESTADOS_TERMINALES_SONDEO),
            "pagos_habilitados": resumen["pagos_habilitados"],
            "mostrar_manual": False,
            "mostrar_detalle": False,
            "medicion_compra": medicion_compra,
            "idioma": i18n.idioma_contexto(),
        },
        headers={"Cache-Control": "no-store"},
    )


def _responder_estado_suscripcion(
    request: Request,
    db: Session,
    token: str,
    *,
    error: str = "",
    retorno_pago: bool = False,
):
    verificar_limite(request, "suscripcion-estado-pagina", 120, 600)
    registrar_intento(request, "suscripcion-estado-pagina")
    if not suscripciones.token_publico_valido(token):
        return _render_estado_no_encontrada(request, db)
    suscripcion = suscripciones.suscripcion_por_token(db, token)
    if suscripcion is None:
        return _render_estado_no_encontrada(request, db)
    sincronizado = False
    if retorno_pago:
        sincronizado = True
        if _sincronizar_cobro_pendiente(db, suscripcion):
            db.refresh(suscripcion)
        if _compra_confirmable(suscripcion):
            respuesta = RedirectResponse("/suscripcion/confirmada", status_code=303)
            create_confirmacion_compra(respuesta, suscripcion.id)
            return respuesta
    return _render_estado_suscripcion(
        request, db, suscripcion, error=error, sincronizar=not sincronizado
    )


@router.get("/suscripcion/estado/{token}", response_class=HTMLResponse)
def suscripcion_estado_page(
    request: Request,
    token: str,
    error: str = "",
    db: Session = Depends(get_db),
):
    return _responder_estado_suscripcion(request, db, token, error=error)


@router.get("/suscripcion/estado/{token}/pago", response_class=HTMLResponse)
def suscripcion_estado_pago_page(
    request: Request,
    token: str,
    error: str = "",
    db: Session = Depends(get_db),
):
    return _responder_estado_suscripcion(
        request, db, token, error=error, retorno_pago=True
    )


def _redirigir_sin_confirmacion() -> RedirectResponse:
    respuesta = RedirectResponse("/suscribirse", status_code=303)
    clear_confirmacion_compra(respuesta)
    return respuesta


@router.get("/suscripcion/confirmada", response_class=HTMLResponse)
def suscripcion_confirmada_page(request: Request, db: Session = Depends(get_db)):
    verificar_limite(request, "suscripcion-confirmada", 120, 600)
    registrar_intento(request, "suscripcion-confirmada")
    suscripcion_id = read_confirmacion_compra(request)
    if suscripcion_id is None:
        return _redirigir_sin_confirmacion()
    suscripcion = db.get(Suscripcion, suscripcion_id)
    if suscripcion is None:
        return _redirigir_sin_confirmacion()
    ahora = utcnow()
    if (
        suscripciones.estado_efectivo(suscripcion, ahora)
        not in suscripciones.ESTADOS_CON_ACCESO_PAGADO
        or not _compra_reciente(suscripcion, ahora)
    ):
        return _redirigir_sin_confirmacion()
    # Se lee y valida el importe antes de marcar: si falla o no es válido,
    # `conversion_google_en` sigue NULL y una recarga lo reintenta.
    valor = 0
    try:
        pago = (
            db.query(PagoSuscripcion)
            .filter(PagoSuscripcion.suscripcion_id == suscripcion.id)
            .order_by(PagoSuscripcion.id)
            .first()
        )
        valor = int(
            (pago.monto_cop if pago is not None else suscripcion.precio_cop) or 0
        )
    except SQLAlchemyError:
        db.rollback()
        log.exception("suscripcion_confirmada_pago_error id=%s", suscripcion.id)
        valor = 0
    except (TypeError, ValueError):
        log.warning("suscripcion_confirmada_pago_invalido id=%s", suscripcion.id)
        valor = 0
    moneda = (suscripcion.moneda or "COP").strip().upper()
    compra_valida = (
        0 < valor <= CONVERSION_VALOR_MAXIMO
        and len(moneda) == 3
        and moneda.isascii()
        and moneda.isalpha()
    )
    if not compra_valida:
        log.warning("suscripcion_confirmada_importe_invalido id=%s", suscripcion.id)
    marcada = 0
    if compra_valida:
        try:
            marcada = (
                db.query(Suscripcion)
                .filter(
                    Suscripcion.id == suscripcion.id,
                    Suscripcion.conversion_google_en.is_(None),
                    Suscripcion.estado.in_(
                        (suscripciones.ESTADO_ACTIVA, suscripciones.ESTADO_CANCELADA)
                    ),
                    Suscripcion.periodo_fin.isnot(None),
                    Suscripcion.periodo_fin > ahora,
                    Suscripcion.periodo_inicio >= ahora - CONVERSION_COMPRA_VENTANA,
                )
                .update(
                    {Suscripcion.conversion_google_en: ahora},
                    synchronize_session=False,
                )
            )
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            log.exception("suscripcion_confirmada_marca_error id=%s", suscripcion.id)
            marcada = 0
    db.refresh(suscripcion)
    medicion_compra = None
    if marcada and compra_valida:
        medicion_compra = {
            "valor": valor,
            "moneda": moneda,
            "transaccion": f"vie-suscripcion-{suscripcion.id}",
            "destino": CONVERSION_GOOGLE_DESTINO,
        }
    # La confirmación no muestra datos de cuenta aunque el navegador tenga
    # sesión; se mide con la CSP y el aviso de las páginas públicas.
    _marcar_medicion_publica(request, None)
    return _render_confirmacion_compra(request, db, suscripcion, medicion_compra)


@router.post("/suscribirse/reintentar/{token}")
def suscribirse_reintentar(
    request: Request,
    token: str,
    db: Session = Depends(get_db),
):
    suscripcion = _preparar_token_publico(
        request, db, token, "suscripcion-reintentar"
    )
    estado = suscripciones.estado_efectivo(suscripcion)
    if estado == "activa":
        return RedirectResponse(_url_estado_suscripcion(suscripcion), status_code=303)
    try:
        return _iniciar_pago_suscripcion(db, suscripcion, request)
    except suscripciones.SuscripcionInvalida as exc:
        db.rollback()
        log.info(
            "suscripcion_reintento_rechazado id=%s clave=%s parametros=%s",
            suscripcion.id,
            exc.clave,
            exc.parametros,
        )
        return RedirectResponse(
            _url_estado_suscripcion(suscripcion, error=_codigo_error_pago(exc)),
            status_code=303,
        )


@router.post("/suscribirse/manual/{token}")
def suscribirse_manual(
    request: Request,
    token: str,
    db: Session = Depends(get_db),
):
    suscripcion = _preparar_token_publico(
        request, db, token, "suscripcion-manual"
    )
    estado = suscripciones.estado_efectivo(suscripcion)
    if estado not in suscripciones.ESTADOS_CON_ACCESO_PAGADO:
        try:
            suscripciones.solicitar_pago_manual(db, suscripcion)
        except Exception:
            db.rollback()
            log.exception("suscripcion_manual_error id=%s", suscripcion.id)
            return RedirectResponse(
                _url_estado_suscripcion(
                    suscripcion, manual=True, error="manual_fallo"
                ),
                status_code=303,
            )
    return RedirectResponse(
        _url_estado_suscripcion(suscripcion, manual=True), status_code=303
    )


@router.get("/condiciones", response_class=HTMLResponse)
def condiciones_page(request: Request, db: Session = Depends(get_db)):
    user = current_user_or_none(request, db)
    _marcar_medicion_publica(request, user)
    return templates.TemplateResponse(
        request,
        "condiciones.html",
        {
            "user": user,
            "tabs": _nav_con_disputas(db, user) if user else [],
            "config": suscripciones.config_lectura(db),
            "email_ventas": suscripciones.email_ventas(),
        },
    )


# --- Suscripción del conjunto (administración) -------------------------------


def _suscripcion_de_admin(user: User) -> Suscripcion | None:
    conjunto = conjunto_activo(user)
    return getattr(conjunto, "suscripcion", None) if conjunto is not None else None


def _conjunto_esperado_coincide(
    user: User, conjunto_id_esperado: str | None
) -> bool:
    """Protección multi-pestaña en formularios POST nativos de /suscripcion.

    Para `org_admin`, exige explícitamente `conjunto_id_esperado` y valida que
    coincida con el conjunto activo en sesión (evita mutaciones desde pestañas
    o formularios cacheados tras cambiar de conjunto). Para `admin` local, si el
    campo llega informado también valida coincidencia con su conjunto.
    """
    if user.role != ROLE_ORG_ADMIN:
        if not conjunto_id_esperado:
            return True
    elif not conjunto_id_esperado:
        return False
    valor = conjunto_id_esperado.strip()
    if not (valor.isascii() and valor.isdigit()):
        return False
    return int(valor) == conjunto_activo_id(user)


def _contexto_pagina_suscripcion(
    db: Session,
    user: User,
    *,
    aviso: str | None = None,
    error: str | None = None,
    error_texto: str | None = None,
    formulario_org: dict[str, str] | None = None,
    aviso_ventas_error: bool = False,
    q_org: str | None = None,
    estado_org: str | None = None,
    pagina_org: int = 1,
) -> dict:
    """Contexto común de gestión de suscripción y plan Organización."""
    activo = conjunto_activo(user)
    resumen = suscripciones.resumen_suscripcion(db, activo)
    config = suscripciones.config_lectura(db)
    suscripcion = _suscripcion_de_admin(user)
    enlace_manual = (
        suscripciones.enlace_correo_manual(db, suscripcion, idioma=i18n.idioma_contexto())
        if suscripcion is not None
        else suscripciones.enlace_correo_contacto(config.email_soporte)
    )
    res_org = suscripciones.resumen_organizacion(
        db,
        activo,
        config=config,
        q=q_org,
        estado=estado_org,
        pagina=pagina_org,
        por_pagina=suscripciones.CONJUNTOS_ORG_POR_PAGINA,
    )
    pager_org = pager(
        res_org["pagina"],
        res_org["hay_anterior"],
        res_org["hay_siguiente"],
        "/suscripcion",
        {
            "q_org": res_org["q"],
            "estado_org": res_org["estado"],
        },
        "pagina_org",
        total_paginas=res_org["total_paginas"],
        total_items=res_org["total_filtrados"],
        ancla="plan-organizacion",
    )
    return {
        "user": user,
        "tabs": _nav_con_disputas(db, user, "suscripcion") if resumen["acceso"] else [],
        "resumen": resumen,
        "resumen_organizacion": res_org,
        "pager_organizacion": pager_org,
        "config": config,
        "aviso": _mensaje_de_tabla(AVISOS_SUSCRIPCION, aviso),
        "error": error_texto
        if error_texto is not None
        else _mensaje_de_tabla(ERRORES_SUSCRIPCION, error),
        "aviso_ventas_error": bool(aviso_ventas_error),
        "mostrar_manual": resumen["estado"]
        not in suscripciones.ESTADOS_CON_ACCESO_PAGADO,
        "estados_validos": suscripciones.ESTADOS_VISIBLES,
        "enlace_manual": enlace_manual,
        "email_soporte": resumen["email_soporte"],
        "email_ventas": suscripciones.email_ventas(),
        "referencia_manual": f"VIE-{suscripcion.id}" if suscripcion is not None else "",
        "formulario_org": formulario_org
        or {"conjunto": "", "codigo": "", "pais": PAIS_DEFECTO, "cantidad": 1, "extras": []},
    }


@router.get("/suscripcion", response_class=HTMLResponse)
def suscripcion_page(
    request: Request,
    aviso: str | None = None,
    error: str | None = None,
    manual: str | None = None,
    q_org: str | None = None,
    estado_org: str | None = None,
    pagina_org: str = "1",
    user: User = Depends(require_page(ROLE_ADMIN, permitir_vencida=True)),
    db: Session = Depends(get_db),
):
    if manual:
        aviso = "manual_solicitada"
    return templates.TemplateResponse(
        request,
        "suscripcion.html",
        _contexto_pagina_suscripcion(
            db,
            user,
            aviso=aviso,
            error=error,
            q_org=q_org,
            estado_org=estado_org,
            pagina_org=_pagina(pagina_org),
        ),
    )


@router.post("/suscripcion/pagar")
def suscripcion_pagar(
    request: Request,
    conjunto_id_esperado: str | None = Form(None),
    user: User = Depends(require_page(ROLE_ADMIN, permitir_vencida=True)),
    db: Session = Depends(get_db),
):
    _preparar_post_suscripcion(request, db, "suscripcion-pagar")
    if not _conjunto_esperado_coincide(user, conjunto_id_esperado):
        return RedirectResponse("/suscripcion?error=conjunto_cambiado", status_code=303)
    suscripcion = _suscripcion_de_admin(user)
    if suscripcion is None:
        return RedirectResponse("/suscripcion?aviso=exenta", status_code=303)
    estado = suscripciones.estado_efectivo(suscripcion)
    if (
        suscripciones.preapproval_vigente(suscripcion)
        and estado in suscripciones.ESTADOS_CON_COBRO_AUTOMATICO
    ):
        return RedirectResponse("/suscripcion?error=pago_activo", status_code=303)
    try:
        return _iniciar_pago_suscripcion(
            db,
            suscripcion,
            request,
            administracion=True,
        )
    except suscripciones.SuscripcionInvalida as exc:
        db.rollback()
        log.info("suscripcion_pago_rechazado id=%s clave=%s", suscripcion.id, exc.clave)
        return RedirectResponse(
            f"/suscripcion?error={_codigo_error_pago(exc)}", status_code=303
        )


@router.post("/suscripcion/cancelar")
def suscripcion_cancelar(
    request: Request,
    conjunto_id_esperado: str | None = Form(None),
    user: User = Depends(require_page(ROLE_ADMIN, permitir_vencida=True)),
    db: Session = Depends(get_db),
):
    _preparar_post_suscripcion(request, db, "suscripcion-cancelar")
    if not _conjunto_esperado_coincide(user, conjunto_id_esperado):
        return RedirectResponse("/suscripcion?error=conjunto_cambiado", status_code=303)
    suscripcion = _suscripcion_de_admin(user)
    if suscripcion is None or not suscripcion.preapproval_id:
        return RedirectResponse("/suscripcion?error=sin_pago_automatico", status_code=303)
    if suscripcion.cancelar_al_final or suscripcion.estado == "cancelada":
        return RedirectResponse("/suscripcion?aviso=cancelada", status_code=303)
    try:
        suscripciones.cancelar_en_mercado_pago(db, suscripcion)
    except mercadopago.MercadoPagoNoConfigurado:
        db.rollback()
        log.warning("suscripcion_cancelar_sin_configurar id=%s", suscripcion.id)
        return RedirectResponse("/suscripcion?error=mp_no_disponible", status_code=303)
    except mercadopago.MercadoPagoError as exc:
        db.rollback()
        log.warning(
            "suscripcion_cancelar_fallo id=%s status=%s", suscripcion.id, exc.status
        )
        return RedirectResponse("/suscripcion?error=cancelar_fallo", status_code=303)
    except suscripciones.SuscripcionInvalida:
        db.rollback()
        return RedirectResponse("/suscripcion?error=sin_pago_automatico", status_code=303)
    except Exception as exc:
        db.rollback()
        log.exception(
            "suscripcion_cancelar_error id=%s tipo=%s",
            suscripcion.id,
            type(exc).__name__,
        )
        return RedirectResponse("/suscripcion?error=cancelar_fallo", status_code=303)
    return RedirectResponse("/suscripcion?aviso=cancelada", status_code=303)


@router.post("/suscripcion/organizacion/conjuntos")
def suscripcion_organizacion_conjuntos(
    request: Request,
    cantidad: int = Form(1),
    conjunto: list[str] = Form([]),
    codigo: list[str] = Form([]),
    pais: str = Form(PAIS_DEFECTO),
    accion: str = Form("mercadopago"),
    conjunto_id_esperado: str | None = Form(None),
    user: User = Depends(require_page(ROLE_ADMIN, permitir_vencida=True)),
    db: Session = Depends(get_db),
):
    """Compra uno o varios Conjuntos adicionales para la organización del admin."""
    _preparar_post_suscripcion(request, db, "suscripcion-organizacion")
    if not _conjunto_esperado_coincide(user, conjunto_id_esperado):
        return RedirectResponse("/suscripcion?error=conjunto_cambiado", status_code=303)
    nombres = list(conjunto)
    codigos = [valor.strip().lower() for valor in codigo]
    formulario = {
        "conjunto": nombres[0] if nombres else "",
        "codigo": codigos[0] if codigos else "",
        "pais": pais,
        "cantidad": cantidad,
        "extras": [
            {"conjunto": nombre, "codigo": codigo_extra}
            for nombre, codigo_extra in zip(nombres[1:], codigos[1:])
        ],
    }
    nombre_admin = user.username
    accion_normalizada = (accion or "").strip().lower()
    if accion_normalizada not in ("mercadopago", "manual"):
        return templates.TemplateResponse(
            request,
            "suscripcion.html",
            _contexto_pagina_suscripcion(
                db,
                user,
                error_texto=i18n.t("suscripcion.error.accion_invalida"),
                formulario_org=formulario,
            ),
            status_code=400,
        )
    if accion_normalizada == "mercadopago" and not suscripciones.config_lectura(db).pagos_habilitados:
        return templates.TemplateResponse(
            request,
            "suscripcion.html",
            _contexto_pagina_suscripcion(
                db,
                user,
                error_texto=i18n.t("suscripcion.error.pagos_deshabilitados"),
                formulario_org=formulario,
            ),
            status_code=400,
        )
    if (
        cantidad < 1
        or len(nombres) != cantidad
        or len(codigos) != cantidad
        or any(not nombre.strip() or not codigo_extra.strip() for nombre, codigo_extra in zip(nombres, codigos))
    ):
        return templates.TemplateResponse(
            request,
            "suscripcion.html",
            _contexto_pagina_suscripcion(
                db,
                user,
                error_texto=i18n.t("suscripcion.error.conjuntos_incompletos"),
                formulario_org=formulario,
            ),
            status_code=400,
        )
    try:
        creadas = suscripciones.crear_suscripciones_organizacion(
            db,
            admin=user,
            conjuntos=list(zip(nombres, codigos)),
            pais=pais,
        )
    except suscripciones.SuscripcionInvalida as exc:
        db.rollback()
        log.info(
            "suscripcion_organizacion_rechazada admin=%s clave=%s parametros=%s",
            nombre_admin,
            exc.clave,
            exc.parametros,
        )
        return templates.TemplateResponse(
            request,
            "suscripcion.html",
            _contexto_pagina_suscripcion(
                db,
                user,
                error_texto=i18n.t(exc.clave, **exc.parametros),
                formulario_org=formulario,
                aviso_ventas_error=exc.clave in _CLAVES_AVISO_VENTAS,
            ),
            status_code=400,
        )
    except Exception:
        db.rollback()
        log.exception("suscripcion_organizacion_error admin=%s", nombre_admin)
        raise
    if len(creadas) > 1:
        if accion_normalizada == "manual":
            try:
                for creada in creadas:
                    suscripciones.solicitar_pago_manual(db, creada)
            except Exception:
                db.rollback()
                log.exception(
                    "suscripcion_organizacion_manual_error admin=%s", nombre_admin
                )
                return RedirectResponse(
                    "/suscripcion?error=manual_fallo", status_code=303
                )
        return RedirectResponse(
            "/suscripcion?aviso=conjuntos_agregados", status_code=303
        )
    suscripcion = creadas[0]
    token = suscripcion.checkout_token
    if accion_normalizada == "manual":
        try:
            suscripciones.solicitar_pago_manual(db, suscripcion)
        except Exception:
            db.rollback()
            log.exception("suscripcion_organizacion_manual_error id=%s", suscripcion.id)
            return RedirectResponse(
                _url_estado_token(token, manual=True, error="manual_fallo"),
                status_code=303,
            )
        return RedirectResponse(
            _url_estado_suscripcion(suscripcion, manual=True), status_code=303
        )
    try:
        return _iniciar_pago_suscripcion(db, suscripcion, request)
    except suscripciones.SuscripcionInvalida as exc:
        db.rollback()
        log.warning(
            "suscripcion_organizacion_pago_rechazado id=%s clave=%s",
            suscripcion.id,
            exc.clave,
        )
        return RedirectResponse(
            _url_estado_token(token, error=_codigo_error_pago(exc)), status_code=303
        )


@router.post("/suscripcion/manual")
def suscripcion_manual(
    request: Request,
    conjunto_id_esperado: str | None = Form(None),
    user: User = Depends(require_page(ROLE_ADMIN, permitir_vencida=True)),
    db: Session = Depends(get_db),
):
    _preparar_post_suscripcion(request, db, "suscripcion-manual-admin")
    if not _conjunto_esperado_coincide(user, conjunto_id_esperado):
        return RedirectResponse("/suscripcion?error=conjunto_cambiado", status_code=303)
    suscripcion = _suscripcion_de_admin(user)
    if suscripcion is None:
        return RedirectResponse("/suscripcion?aviso=exenta", status_code=303)
    try:
        suscripciones.solicitar_pago_manual(db, suscripcion)
    except Exception:
        db.rollback()
        log.exception("suscripcion_manual_admin_error id=%s", suscripcion.id)
        return RedirectResponse("/suscripcion?error=manual_fallo", status_code=303)
    return RedirectResponse("/suscripcion?manual=1", status_code=303)


# --- Plataforma (superadministrador) -----------------------------------------


def _id_consulta(valor: str | None) -> int | None:
    """Id positivo de un query param; None si falta o no es un entero válido."""
    texto = (valor or "").strip()
    if not (texto.isascii() and texto.isdigit()):
        return None
    numero = int(texto)
    return numero if numero > 0 else None


def _filtro_pago_manual():
    return PagoSuscripcion.proveedor == suscripciones.PROVEEDOR_MANUAL


def _filtro_solicitud_historial():
    return SolicitudPagoManual.estado.in_(("atendida", "descartada"))


def _opciones_pago_manual() -> tuple:
    return (
        joinedload(PagoSuscripcion.suscripcion)
        .joinedload(Suscripcion.conjunto)
        .joinedload(Conjunto.organization),
        joinedload(PagoSuscripcion.suscripcion).joinedload(Suscripcion.admin),
    )


def _opciones_solicitud_manual() -> tuple:
    return (
        joinedload(SolicitudPagoManual.suscripcion)
        .joinedload(Suscripcion.conjunto)
        .joinedload(Conjunto.organization),
        joinedload(SolicitudPagoManual.suscripcion).joinedload(Suscripcion.admin),
    )


def _url_plataforma_con_parametro(
    request: Request, clave: str, valor: str | None, *, hash_: str = ""
) -> str:
    """URL de /plataforma que conserva la query actual y ajusta un parámetro."""
    items: list[tuple[str, str]] = []
    reemplazado = False
    for nombre, actual in request.query_params.multi_items():
        if nombre != clave:
            items.append((nombre, actual))
            continue
        if reemplazado or valor is None:
            continue
        items.append((clave, valor))
        reemplazado = True
    if not reemplazado and valor is not None:
        items.append((clave, valor))
    consulta = urlencode(items)
    sufijo = f"?{consulta}" if consulta else ""
    ancla = f"#{hash_}" if hash_ else ""
    ruta = request.url_for("plataforma_page").path
    return f"{ruta}{sufijo}{ancla}"


_SUSC_POR_PAGINA = 25
_SOLICITUDES_POR_PAGINA = 25
_HISTORIAL_MANUAL_POR_PAGINA = 20
_DEV_POR_PAGINA = 50


def _contexto_suscripciones_plataforma(
    db: Session,
    filtro_suscripcion: str | None = None,
    *,
    susc_q: str | None = None,
    susc_pagina: int = 1,
    sol_q: str | None = None,
    sol_pagina: int = 1,
    hist_pagos_pagina: int = 1,
    hist_sol_pagina: int = 1,
) -> dict:
    """Configuración, suscripciones y solicitudes manuales paginadas en SQL (#466)."""
    config = suscripciones.config_lectura(db)
    ahora = utcnow()
    filtro = filtro_suscripcion or None
    susc_q_limpio = plataforma_catalogo.limpiar_consulta(susc_q)
    sol_q_limpio = plataforma_catalogo.limpiar_consulta(sol_q)
    susc_pag_num = max(1, int(susc_pagina or 1))
    sol_pag_num = max(1, int(sol_pagina or 1))
    hist_pagos_num = max(1, int(hist_pagos_pagina or 1))
    hist_sol_num = max(1, int(hist_sol_pagina or 1))

    filas, suscripciones_total_real, susc_total_paginas = (
        suscripciones.listar_suscripciones_plataforma_paginadas(
            db,
            filtro=filtro,
            q=susc_q_limpio or None,
            pagina=susc_pag_num,
            por_pagina=_SUSC_POR_PAGINA,
            ahora=ahora,
            dias_aviso=config.prueba_dias_aviso,
        )
    )
    suscripciones_truncadas = susc_total_paginas > 1
    suscripciones_total = suscripciones_total_real
    ids = [suscripcion.id for suscripcion in filas]
    pagos_por_suscripcion = (
        dict(
            db.query(PagoSuscripcion.suscripcion_id, func.count(PagoSuscripcion.id))
            .filter(PagoSuscripcion.suscripcion_id.in_(ids))
            .group_by(PagoSuscripcion.suscripcion_id)
            .all()
        )
        if ids
        else {}
    )

    # Solicitudes pendientes paginadas y buscables en SQL.
    consulta_sol = db.query(SolicitudPagoManual).filter(
        SolicitudPagoManual.estado == "pendiente"
    )
    cond_sol_q = suscripciones._condicion_busqueda_catalogo_sql(sol_q_limpio)
    if cond_sol_q is not None:
        consulta_sol = (
            consulta_sol.join(
                Suscripcion, Suscripcion.id == SolicitudPagoManual.suscripcion_id
            )
            .join(Conjunto, Conjunto.id == Suscripcion.conjunto_id)
            .join(Organization, Organization.id == Conjunto.organization_id)
            .filter(cond_sol_q)
        )
    solicitudes_total = int(
        consulta_sol.with_entities(func.count(SolicitudPagoManual.id)).scalar() or 0
    )
    sol_total_paginas = (
        max(1, math.ceil(solicitudes_total / _SOLICITUDES_POR_PAGINA))
        if solicitudes_total
        else 1
    )
    solicitudes = (
        consulta_sol.options(*_opciones_solicitud_manual())
        .order_by(SolicitudPagoManual.id.desc())
        .offset((sol_pag_num - 1) * _SOLICITUDES_POR_PAGINA)
        .limit(_SOLICITUDES_POR_PAGINA)
        .all()
    )
    solicitudes_truncadas = sol_total_paginas > 1

    # Lookup exacto de solicitud pendiente para las suscripciones de la página visible
    # (corrige badges faltantes cuando la solicitud queda más allá de la página 1).
    pendientes_por_suscripcion: dict[int, SolicitudPagoManual] = {}
    if ids:
        for sol_fila in (
            db.query(SolicitudPagoManual)
            .filter(
                SolicitudPagoManual.estado == "pendiente",
                SolicitudPagoManual.suscripcion_id.in_(ids),
            )
            .order_by(SolicitudPagoManual.id.desc())
            .all()
        ):
            pendientes_por_suscripcion.setdefault(sol_fila.suscripcion_id, sol_fila)

    # Historiales manuales paginados en servidor (sin truncamiento inalcanzable).
    historial_pagos_total = int(
        db.query(func.count(PagoSuscripcion.id))
        .filter(_filtro_pago_manual())
        .scalar()
        or 0
    )
    hist_pagos_total_paginas = (
        max(1, math.ceil(historial_pagos_total / _HISTORIAL_MANUAL_POR_PAGINA))
        if historial_pagos_total
        else 1
    )
    historial_pagos = (
        db.query(PagoSuscripcion)
        .options(*_opciones_pago_manual())
        .filter(_filtro_pago_manual())
        .order_by(PagoSuscripcion.pagado_en.desc(), PagoSuscripcion.id.desc())
        .offset((hist_pagos_num - 1) * _HISTORIAL_MANUAL_POR_PAGINA)
        .limit(_HISTORIAL_MANUAL_POR_PAGINA)
        .all()
    )
    historial_pagos_truncado = hist_pagos_total_paginas > 1

    historial_solicitudes_total = int(
        db.query(func.count(SolicitudPagoManual.id))
        .filter(_filtro_solicitud_historial())
        .scalar()
        or 0
    )
    hist_sol_total_paginas = (
        max(1, math.ceil(historial_solicitudes_total / _HISTORIAL_MANUAL_POR_PAGINA))
        if historial_solicitudes_total
        else 1
    )
    historial_solicitudes = (
        db.query(SolicitudPagoManual)
        .options(*_opciones_solicitud_manual())
        .filter(_filtro_solicitud_historial())
        .order_by(
            SolicitudPagoManual.atendida_en.desc().nullslast(),
            SolicitudPagoManual.creada_en.desc(),
            SolicitudPagoManual.id.desc(),
        )
        .offset((hist_sol_num - 1) * _HISTORIAL_MANUAL_POR_PAGINA)
        .limit(_HISTORIAL_MANUAL_POR_PAGINA)
        .all()
    )
    historial_solicitudes_truncado = hist_sol_total_paginas > 1

    vista = []
    for suscripcion in filas:
        conjunto = suscripcion.conjunto
        estado = suscripciones.estado_efectivo(suscripcion, ahora)
        prueba = suscripcion.prueba
        prueba_abierta = (
            estado in ("prueba", "prueba_vencida")
            and prueba is not None
            and prueba.fin_en is not None
            and prueba.convertida_en is None
            and prueba.purgada_en is None
        )
        vista.append(
            {
                "s": suscripcion,
                "conjunto": conjunto,
                "org": conjunto.organization if conjunto is not None else None,
                "admin": suscripcion.admin,
                "estado": estado,
                "prueba_fin": prueba.fin_en if prueba_abierta else None,
                "solicitud": pendientes_por_suscripcion.get(suscripcion.id),
                "pagos": pagos_por_suscripcion.get(suscripcion.id, 0),
            }
        )
    solicitudes_vista = [
        {
            "solicitud": solicitud,
            "suscripcion": solicitud.suscripcion,
            "conjunto": solicitud.suscripcion.conjunto if solicitud.suscripcion else None,
            "org": (
                solicitud.suscripcion.conjunto.organization
                if solicitud.suscripcion and solicitud.suscripcion.conjunto
                else None
            ),
            "admin": solicitud.suscripcion.admin if solicitud.suscripcion else None,
        }
        for solicitud in solicitudes
    ]
    return {
        "config": config,
        "suscripciones": vista,
        "suscripciones_truncadas": suscripciones_truncadas,
        "suscripciones_total": suscripciones_total,
        "suscripciones_pagina": susc_pag_num,
        "suscripciones_total_paginas": susc_total_paginas,
        "suscripciones_q": susc_q_limpio,
        "filtro_suscripcion": filtro,
        "solicitudes": solicitudes_vista,
        "solicitudes_truncadas": solicitudes_truncadas,
        "solicitudes_total": solicitudes_total,
        "solicitudes_pagina": sol_pag_num,
        "solicitudes_total_paginas": sol_total_paginas,
        "solicitudes_q": sol_q_limpio,
        "historial_pagos_manuales": historial_pagos,
        "historial_pagos_manuales_truncado": historial_pagos_truncado,
        "historial_pagos_manuales_total": historial_pagos_total,
        "historial_pagos_pagina": hist_pagos_num,
        "historial_pagos_total_paginas": hist_pagos_total_paginas,
        "historial_solicitudes_manuales": historial_solicitudes,
        "historial_solicitudes_manuales_truncado": historial_solicitudes_truncado,
        "historial_solicitudes_manuales_total": historial_solicitudes_total,
        "historial_solicitudes_pagina": hist_sol_num,
        "historial_solicitudes_total_paginas": hist_sol_total_paginas,
        "max_referencia_manual": suscripciones.MAX_REFERENCIA_MANUAL,
    }


@router.get("/plataforma", response_class=HTMLResponse)
def plataforma_page(
    request: Request,
    org: str | None = None,
    conjunto: str | None = None,
    q: str | None = None,
    solo_pendientes: str | None = None,
    orden: str | None = None,
    pagina: str = "1",
    web_ventana: str | None = None,
    suscripcion_estado: str | None = None,
    susc_q: str | None = None,
    susc_pagina: str = "1",
    sol_q: str | None = None,
    sol_pagina: str = "1",
    hist_pagos_pagina: str = "1",
    hist_sol_pagina: str = "1",
    dev_pagina: str = "1",
    user: User = Depends(require_page(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Organizaciones, conjuntos y sus administradores (paginado en servidor, #460).

    `?org=` y `?conjunto=` dejan la recomendación para la próxima visita; solo
    se guardan ids que existan. Sin query manda la cookie, y un id borrado se
    ignora sin romper la página."""
    ahora = utcnow()
    pagina_num = _pagina(pagina)
    solo_pendientes_activo = plataforma_catalogo.es_verdadero_query(solo_pendientes)
    catalogo = plataforma_catalogo.listar_organizaciones_paginadas(
        db,
        q=q,
        solo_pendientes=solo_pendientes_activo,
        orden=orden,
        pagina=pagina_num,
        por_pagina=plataforma_catalogo.ORGS_POR_PAGINA,
        ahora=ahora,
    )
    totales = catalogo["totales"]

    # Validación O(1) por PK de ?org=, ?conjunto= y cookies sin cargar todo el catálogo.
    org_consulta = _id_consulta(org)
    conjunto_consulta = _id_consulta(conjunto)
    org_q_obj = db.get(Organization, org_consulta) if org_consulta is not None else None
    con_q_obj = db.get(Conjunto, conjunto_consulta) if conjunto_consulta is not None else None
    org_valida_query = org_q_obj.id if org_q_obj is not None else None
    conjunto_valido_query = con_q_obj.id if con_q_obj is not None else None
    if (
        org_valida_query is not None
        and conjunto_valido_query is not None
        and con_q_obj.organization_id != org_valida_query
    ):
        # Un conjunto de otra organización no se guarda junto a esta.
        conjunto_valido_query = None
        con_q_obj = None

    org_recomendada = org_valida_query
    org_recomendada_obj = org_q_obj
    conjunto_recomendado = conjunto_valido_query
    if org_recomendada is None and con_q_obj is not None:
        org_recomendada = con_q_obj.organization_id
        org_recomendada_obj = db.get(Organization, org_recomendada)
    if org_recomendada is None:
        org_cookie = leer_id_plataforma(request, PLATAFORMA_ORG_COOKIE)
        if org_cookie is not None:
            org_cookie_obj = db.get(Organization, org_cookie)
            if org_cookie_obj is not None:
                org_recomendada = org_cookie_obj.id
                org_recomendada_obj = org_cookie_obj
    if conjunto_recomendado is None:
        conjunto_cookie = leer_id_plataforma(request, PLATAFORMA_CONJUNTO_COOKIE)
        if conjunto_cookie is not None:
            con_cookie_obj = db.get(Conjunto, conjunto_cookie)
            if con_cookie_obj is not None:
                if org_recomendada is None:
                    org_de_con = db.get(Organization, con_cookie_obj.organization_id)
                    if org_de_con is not None:
                        org_recomendada = org_de_con.id
                        org_recomendada_obj = org_de_con
                        conjunto_recomendado = con_cookie_obj.id
                elif con_cookie_obj.organization_id == org_recomendada:
                    conjunto_recomendado = con_cookie_obj.id

    items_pagina = list(catalogo["items"])
    org_recomendada_resumen = (
        plataforma_catalogo.resumen_organizacion(db, org_recomendada, ahora=ahora)
        if org_recomendada is not None
        else None
    )
    conjunto_recomendado_obj = (
        db.get(Conjunto, conjunto_recomendado)
        if conjunto_recomendado is not None
        else None
    )
    if (
        conjunto_recomendado_obj is not None
        and org_recomendada is not None
        and conjunto_recomendado_obj.organization_id != org_recomendada
    ):
        conjunto_recomendado_obj = None
        conjunto_recomendado = None

    vista = [
        {
            "o": item["o"],
            "n_conjuntos": item["n_conjuntos"],
            "n_admins": item["n_admins"],
            "n_pendientes": item["n_pendientes"],
            "buscar": item["buscar"],
        }
        for item in items_pagina
    ]

    org_seleccionada_defecto = None
    if org_recomendada_obj is not None:
        org_seleccionada_defecto = {
            "id": org_recomendada_obj.id,
            "name": org_recomendada_obj.name,
        }
    elif items_pagina:
        primera_org = items_pagina[0]["o"]
        org_seleccionada_defecto = {"id": primera_org.id, "name": primera_org.name}
    elif totales["organizaciones"] > 0:
        primera_db = (
            db.query(Organization.id, Organization.name)
            .order_by(func.lower(Organization.name), Organization.id)
            .first()
        )
        if primera_db is not None:
            org_seleccionada_defecto = {
                "id": int(primera_db[0]),
                "name": primera_db[1],
            }

    filtros_pager_orgs = {
        "q": catalogo["q"],
        "solo_pendientes": "1" if catalogo["solo_pendientes"] else "",
        "orden": catalogo["orden"] if catalogo["orden"] != "nombre" else "",
    }
    pager_orgs = pager(
        catalogo["pagina"],
        catalogo["hay_anterior"],
        catalogo["hay_siguiente"],
        "/plataforma",
        filtros_pager_orgs,
        "pagina",
        total_paginas=catalogo["total_paginas"],
        total_items=catalogo["total_filtradas"],
    )

    filtro_suscripcion = suscripciones.normalizar_filtro_suscripcion(
        suscripcion_estado
    )
    filtro_suscripcion_invalido = (
        bool((suscripcion_estado or "").strip()) and filtro_suscripcion is None
    )
    panel_suscripciones = _contexto_suscripciones_plataforma(
        db,
        filtro_suscripcion=filtro_suscripcion,
        susc_q=susc_q,
        susc_pagina=_pagina(susc_pagina),
        sol_q=sol_q,
        sol_pagina=_pagina(sol_pagina),
        hist_pagos_pagina=_pagina(hist_pagos_pagina),
        hist_sol_pagina=_pagina(hist_sol_pagina),
    )
    filtros_plataforma_base = {
        "q": catalogo["q"],
        "solo_pendientes": "1" if catalogo["solo_pendientes"] else "",
        "orden": catalogo["orden"] if catalogo["orden"] != "nombre" else "",
        "suscripcion_estado": panel_suscripciones["filtro_suscripcion"] or "",
        "susc_q": panel_suscripciones["suscripciones_q"],
        "sol_q": panel_suscripciones["solicitudes_q"],
    }
    pager_suscripciones = pager(
        panel_suscripciones["suscripciones_pagina"],
        panel_suscripciones["suscripciones_pagina"] > 1,
        panel_suscripciones["suscripciones_pagina"]
        < panel_suscripciones["suscripciones_total_paginas"],
        "/plataforma",
        filtros_plataforma_base,
        "susc_pagina",
        total_paginas=panel_suscripciones["suscripciones_total_paginas"],
        total_items=panel_suscripciones["suscripciones_total"],
        ancla="suscripciones-tabla",
    )
    pager_solicitudes = pager(
        panel_suscripciones["solicitudes_pagina"],
        panel_suscripciones["solicitudes_pagina"] > 1,
        panel_suscripciones["solicitudes_pagina"]
        < panel_suscripciones["solicitudes_total_paginas"],
        "/plataforma",
        filtros_plataforma_base,
        "sol_pagina",
        total_paginas=panel_suscripciones["solicitudes_total_paginas"],
        total_items=panel_suscripciones["solicitudes_total"],
        ancla="pagos-manuales",
    )
    pager_hist_pagos = pager(
        panel_suscripciones["historial_pagos_pagina"],
        panel_suscripciones["historial_pagos_pagina"] > 1,
        panel_suscripciones["historial_pagos_pagina"]
        < panel_suscripciones["historial_pagos_total_paginas"],
        "/plataforma",
        filtros_plataforma_base,
        "hist_pagos_pagina",
        total_paginas=panel_suscripciones["historial_pagos_total_paginas"],
        total_items=panel_suscripciones["historial_pagos_manuales_total"],
        ancla="pagos-manuales-historial-pagos",
    )
    pager_hist_sol = pager(
        panel_suscripciones["historial_solicitudes_pagina"],
        panel_suscripciones["historial_solicitudes_pagina"] > 1,
        panel_suscripciones["historial_solicitudes_pagina"]
        < panel_suscripciones["historial_solicitudes_total_paginas"],
        "/plataforma",
        filtros_plataforma_base,
        "hist_sol_pagina",
        total_paginas=panel_suscripciones["historial_solicitudes_total_paginas"],
        total_items=panel_suscripciones["historial_solicitudes_manuales_total"],
        ancla="pagos-manuales-historial-solicitudes",
    )

    dev_pag_num = _pagina(dev_pagina)
    cuentas_developer_total = int(
        db.query(func.count(User.id))
        .filter(User.developer_mode.is_(True))
        .scalar()
        or 0
    )
    dev_total_paginas = (
        max(1, math.ceil(cuentas_developer_total / _DEV_POR_PAGINA))
        if cuentas_developer_total
        else 1
    )
    cuentas_developer = (
        db.query(User)
        .options(joinedload(User.conjunto))
        .filter(User.developer_mode.is_(True))
        .order_by(User.id.desc())
        .offset((dev_pag_num - 1) * _DEV_POR_PAGINA)
        .limit(_DEV_POR_PAGINA)
        .all()
    )
    pager_developer = pager(
        dev_pag_num,
        dev_pag_num > 1,
        dev_pag_num < dev_total_paginas,
        "/plataforma",
        filtros_plataforma_base,
        "dev_pagina",
        total_paginas=dev_total_paginas,
        total_items=cuentas_developer_total,
        ancla="modo-developer",
    )
    auditoria_developer = {}
    if cuentas_developer:
        ids_developer = [cuenta.id for cuenta in cuentas_developer]
        ultimo_por_usuario = (
            db.query(
                DeveloperAccessAudit.target_user_id.label("target"),
                func.max(DeveloperAccessAudit.id).label("ultimo"),
            )
            .filter(
                DeveloperAccessAudit.target_user_id.in_(ids_developer),
                DeveloperAccessAudit.accion == "habilitado",
            )
            .group_by(DeveloperAccessAudit.target_user_id)
            .subquery()
        )
        filas_auditoria = (
            db.query(DeveloperAccessAudit)
            .join(ultimo_por_usuario, DeveloperAccessAudit.id == ultimo_por_usuario.c.ultimo)
            .all()
        )
        for fila in filas_auditoria:
            auditoria_developer[fila.target_user_id] = fila
    lista_developer = []
    for cuenta in cuentas_developer:
        codigo = getattr(cuenta.conjunto, "code", "") or ""
        codigo_visible = (
            f"{codigo[:2]}…{codigo[-2:]}" if len(codigo) > 4 else ""
        )
        fila_auditoria = auditoria_developer.get(cuenta.id)
        lista_developer.append(
            {
                "u": {
                    "id": cuenta.id,
                    "username": cuenta.username,
                    "role": cuenta.role,
                },
                "conjunto_codigo": codigo_visible,
                "desde": getattr(fila_auditoria, "created_at", None),
                "por": getattr(fila_auditoria, "actor_username", "") or "",
            }
        )
    try:
        ventana_web = estadisticas_web.normalizar_ventana(web_ventana)
    except estadisticas_web.VentanaInvalida:
        ventana_web = estadisticas_web.VENTANA_DEFECTO
    try:
        estadisticas_web_landing = estadisticas_web.mostrar_en_landing(db)
    except Exception as exc:
        log.warning(
            "estadisticas_plataforma_config_error tipo=%s", type(exc).__name__
        )
        estadisticas_web_landing = False
    response = templates.TemplateResponse(
        request,
        "plataforma.html",
        {
            "user": user,
            "organizaciones": vista,
            "hay_organizaciones": totales["organizaciones"] > 0,
            "org_seleccionada_defecto": org_seleccionada_defecto,
            "pager_orgs": pager_orgs,
            "f_q": catalogo["q"],
            "f_solo_pendientes": catalogo["solo_pendientes"],
            "f_orden": catalogo["orden"],
            "hay_filtro_orgs": catalogo["hay_filtro"],
            "total_filtradas": catalogo["total_filtradas"],
            "tabs": nav_de(ROLE_SUPERADMIN, "plataforma"),
            "org_recomendada_id": org_recomendada,
            "org_recomendada_resumen": org_recomendada_resumen,
            "conjunto_recomendado_id": conjunto_recomendado,
            "conjunto_recomendado_obj": conjunto_recomendado_obj,
            "totales": totales,
            "pais_defecto": PAIS_DEFECTO,
            "integracion": integraciones.contexto_ui(
                db, base_peticion=str(request.base_url)
            ),
            "cuentas_developer": lista_developer,
            "cuentas_developer_total": cuentas_developer_total,
            "pager_developer": pager_developer,
            "asistente": asistente_soporte.estado_publico_seguro(db),
            "suscripcion_config": panel_suscripciones["config"],
            "suscripciones_plataforma": panel_suscripciones["suscripciones"],
            "filtro_suscripcion": panel_suscripciones["filtro_suscripcion"],
            "filtro_suscripcion_invalido": filtro_suscripcion_invalido,
            "suscripciones_total": panel_suscripciones["suscripciones_total"],
            "f_susc_q": panel_suscripciones["suscripciones_q"],
            "f_sol_q": panel_suscripciones["solicitudes_q"],
            "pager_suscripciones": pager_suscripciones,
            "pager_solicitudes": pager_solicitudes,
            "pager_hist_pagos": pager_hist_pagos,
            "pager_hist_sol": pager_hist_sol,
            "urls_suscripcion_estado": {
                clave: _url_plataforma_con_parametro(
                    request,
                    "suscripcion_estado",
                    clave,
                    hash_="suscripciones-config",
                )
                for clave in suscripciones.FILTROS_SUSCRIPCION_PLATAFORMA
            },
            "url_quitar_filtro_suscripcion": _url_plataforma_con_parametro(
                request,
                "suscripcion_estado",
                None,
                hash_="suscripciones-config",
            ),
            "email_ventas": suscripciones.email_ventas(),
            "plantilla_suscripciones_csv_url": "/plataforma/suscripciones/plantilla.csv",
            "suscripciones_truncadas": panel_suscripciones["suscripciones_truncadas"],
            "solicitudes_manuales": panel_suscripciones["solicitudes"],
            "solicitudes_truncadas": panel_suscripciones["solicitudes_truncadas"],
            "solicitudes_manuales_total": panel_suscripciones["solicitudes_total"],
            "historial_pagos_manuales": panel_suscripciones["historial_pagos_manuales"],
            "historial_pagos_manuales_truncado": panel_suscripciones[
                "historial_pagos_manuales_truncado"
            ],
            "historial_pagos_manuales_total": panel_suscripciones[
                "historial_pagos_manuales_total"
            ],
            "historial_solicitudes_manuales": panel_suscripciones[
                "historial_solicitudes_manuales"
            ],
            "historial_solicitudes_manuales_truncado": panel_suscripciones[
                "historial_solicitudes_manuales_truncado"
            ],
            "historial_solicitudes_manuales_total": panel_suscripciones[
                "historial_solicitudes_manuales_total"
            ],
            "max_referencia_manual": panel_suscripciones["max_referencia_manual"],
            "estados_validos": suscripciones.ESTADOS_VISIBLES,
            "temas": marca.opciones_tema(),
            "estadisticas_web_landing": estadisticas_web_landing,
            "web_ventana": ventana_web,
            "secuencias_estado": monitoreo_escala.estado_secuencias_int4(db),
            "limitador_estado": limitador.estado_redis(),
        },
    )
    if org_valida_query is not None or conjunto_valido_query is not None:
        # Solo el query escribe cookies: una visita sin parámetros solo lee.
        org_guardada = org_recomendada if org_recomendada_obj is not None else None
        recordar_plataforma(response, org_guardada, conjunto_valido_query)
    return response


@router.get("/plataforma/organizaciones/{organization_id}", response_class=HTMLResponse)
def plataforma_organizacion_page(
    organization_id: int,
    request: Request,
    conjunto: str | None = None,
    q: str | None = None,
    solo_pendientes: str | None = None,
    pagina: str = "1",
    user: User = Depends(require_page(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Detalle SSR de una organización: marca, alta de conjunto y lista paginada (#460).

    A diferencia de `/plataforma` (que solo escribe cookies si llegan `?org=`/`?conjunto=`),
    visitar el detalle de una organización actualiza la cookie de organización reciente
    para mostrarla en el banner recomendado al regresar al maestro.
    """
    ahora = utcnow()
    resumen = plataforma_catalogo.resumen_organizacion(
        db, organization_id, ahora=ahora
    )
    if resumen is None:
        raise HTTPException(404, "Organización no encontrada")
    org = resumen["o"]

    conjunto_consulta = _id_consulta(conjunto)
    conjunto_verificado = None
    if conjunto_consulta is not None:
        con_obj = db.get(Conjunto, conjunto_consulta)
        if con_obj is not None and con_obj.organization_id == org.id:
            conjunto_verificado = con_obj.id
    conjunto_recomendado = conjunto_verificado
    if conjunto_recomendado is None:
        con_cookie = leer_id_plataforma(request, PLATAFORMA_CONJUNTO_COOKIE)
        if con_cookie is not None:
            con_cookie_obj = db.get(Conjunto, con_cookie)
            if con_cookie_obj is not None and con_cookie_obj.organization_id == org.id:
                conjunto_recomendado = con_cookie_obj.id

    solo_pendientes_activo = plataforma_catalogo.es_verdadero_query(solo_pendientes)
    pagina_num = _pagina(pagina)
    conjuntos_pag = plataforma_catalogo.listar_conjuntos_organizacion_paginados(
        db,
        org.id,
        q=q,
        solo_pendientes=solo_pendientes_activo,
        pagina=pagina_num,
        por_pagina=plataforma_catalogo.CONJUNTOS_POR_PAGINA,
        conjunto_recomendado_id=conjunto_recomendado,
        total_sin_filtro=resumen["n_conjuntos"],
        ahora=ahora,
        perfil_traducido_fn=perfil_traducido_seguro,
        texto_busqueda_fn=_texto_busqueda,
    )
    ruta_detalle = f"/plataforma/organizaciones/{org.id}"
    pager_conjuntos = pager(
        conjuntos_pag["pagina"],
        conjuntos_pag["hay_anterior"],
        conjuntos_pag["hay_siguiente"],
        ruta_detalle,
        {
            "conjunto": (
                str(conjunto_verificado) if conjunto_verificado is not None else ""
            ),
            "q": conjuntos_pag["q"],
            "solo_pendientes": "1" if conjuntos_pag["solo_pendientes"] else "",
        },
        "pagina",
        total_paginas=conjuntos_pag["total_paginas"],
        total_items=conjuntos_pag["total_filtrados"],
    )
    if not org.code:
        org.code = generar_codigo_organizacion_unico(db, org.name, org.id)
        db.commit()
    org_admins = (
        db.query(User)
        .filter(
            User.role == ROLE_ORG_ADMIN,
            User.organization_id == org.id,
            User.conjunto_id.is_(None),
        )
        .order_by(User.id.asc())
        .all()
    )
    org_admin_ids = [u.id for u in org_admins]
    inv_org_admins: set[int] = set()
    if org_admin_ids:
        inv_org_admins = {
            int(f[0])
            for f in db.query(Invitation.user_id)
            .filter(
                Invitation.user_id.in_(org_admin_ids),
                Invitation.used_at.is_(None),
                Invitation.revoked_at.is_(None),
                Invitation.expires_at > ahora,
            )
            .all()
        }
    response = templates.TemplateResponse(
        request,
        "plataforma_organizacion.html",
        {
            "user": user,
            "tabs": nav_de(ROLE_SUPERADMIN, "plataforma"),
            "org": org,
            "org_admins": [
                {
                    "u": u,
                    "invitacion_pendiente": u.id in inv_org_admins,
                }
                for u in org_admins
            ],
            "resumen": resumen,
            "marca_org": marca.estado_organizacion(org),
            "conjuntos": conjuntos_pag["items"],
            "total_filtrados": conjuntos_pag["total_filtrados"],
            "f_q": conjuntos_pag["q"],
            "f_solo_pendientes": conjuntos_pag["solo_pendientes"],
            "hay_filtro": conjuntos_pag["hay_filtro"],
            "pager_conjuntos": pager_conjuntos,
            "conjunto_recomendado_id": conjunto_recomendado,
            "pais_defecto": PAIS_DEFECTO,
            "temas": marca.opciones_tema(),
        },
    )
    # Recordar la organización (y conjunto si pertenece) al visitar el detalle.
    recordar_plataforma(response, org.id, conjunto_verificado)
    return response


@router.get("/developer", response_class=HTMLResponse)
def developer_page(
    request: Request,
    pagina: str = "1",
    user: User = Depends(require_developer_page()),
    db: Session = Depends(get_db),
):
    """Laboratorio de captura del restaurador experimental (solo modo developer)."""
    capturas_q = (
        db.query(DeveloperCapture)
        .filter(DeveloperCapture.user_id == user.id)
        .order_by(DeveloperCapture.created_at.desc(), DeveloperCapture.id.desc())
    )
    capturas, capturas_pag, capturas_total, capturas_pags = paginar_query_total(
        capturas_q, _pagina(pagina), 30
    )
    pager_capturas = pager(
        capturas_pag,
        capturas_pag > 1,
        capturas_pag < capturas_pags,
        "/developer",
        {},
        "pagina",
        total_paginas=capturas_pags,
        total_items=capturas_total,
        ancla="capturas",
    )
    return templates.TemplateResponse(
        request,
        "developer.html",
        {
            "user": user,
            "tabs": _nav_con_disputas(db, user, None),
            "capturas": capturas,
            "pager_capturas": pager_capturas,
            "email_developer": modo_developer.email_desarrolladores(),
            "max_video_mb": modo_developer.MAX_VIDEO_BYTES // (1024 * 1024),
            "max_duracion_s": modo_developer.MAX_DURACION_MS // 1000,
            "max_video_bytes": modo_developer.MAX_VIDEO_BYTES,
            "max_duracion_ms": modo_developer.MAX_DURACION_MS,
            "max_notas_etiqueta": modo_developer.MAX_NOTAS_ETIQUETA,
            "patron_etiqueta": modo_developer.PATRON_ETIQUETA.pattern,
        },
    )


@router.get(
    "/plataforma/suscripciones/plantilla.csv",
    name="descargar_plantilla_suscripciones_csv",
)
def descargar_plantilla_suscripciones_csv(
    user: User = Depends(require_page(ROLE_SUPERADMIN)),
):
    """Plantilla CSV descargable desde la tarjeta de suscripciones por CSV."""
    return Response(
        # BOM UTF-8 para que Excel reconozca la codificación al guardar la plantilla.
        content=(
            "\ufeff" + SUSCRIPCIONES_CSV_PLANTILLA_ENCABEZADO + "\n"
        ).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                'attachment; filename="plantilla_suscripciones.csv"'
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


def _texto_busqueda(*partes: str) -> str:
    """Clave de búsqueda sin mayúsculas ni tildes para filtrar en el cliente.

    Debe coincidir con normalizarBusqueda() de plataforma.js: NFKD y minúsculas,
    sin casefold (casefold convierte «ß» en «ss» y el cliente no)."""
    texto = " ".join(" ".join((parte or "").split()) for parte in partes if parte)
    return "".join(
        caracter
        for caracter in unicodedata.normalize("NFKD", texto).lower()
        if not unicodedata.combining(caracter)
    )


def _invitacion_valida(db: Session, token: str) -> Invitation | None:
    """Invitación usable ahora: sin usar, vigente, de un admin en un conjunto activo."""
    if not token:
        return None
    # Los tokens nuevos usan HMAC con clave; los enlaces activos anteriores a
    # #263 siguen verificándose con su SHA-256 legado hasta que se regeneren.
    candidatos = [pii.hmac_token(token), hashlib.sha256(token.encode()).hexdigest()]
    inv = (
        db.query(Invitation)
        .filter(Invitation.token_hash.in_(candidatos))
        .first()
    )
    if inv is None or inv.used_at is not None or inv.revoked_at is not None:
        return None
    if inv.expires_at <= utcnow():
        return None
    cuenta = inv.user
    es_org_admin = (
        cuenta is not None
        and cuenta.role == ROLE_ORG_ADMIN
        and cuenta.conjunto_id is None
        and cuenta.organization_id is not None
    )
    if cuenta is None or (not es_org_admin and (cuenta.role not in ROLES or cuenta.conjunto_id is None)):
        return None
    if cuenta.active:
        # Quien ya puede entrar no necesita definir clave por enlace.
        return None
    if es_org_admin:
        if cuenta.organization is None:
            return None
        return inv
    conjunto_actual = cuenta.conjunto
    if conjunto_actual is None or not conjunto_actual.active:
        return None
    return inv


def _contexto_invitacion(inv: Invitation | None, token: str, error: str | None = None) -> dict:
    destino = None
    if inv is not None and inv.user is not None:
        if inv.user.role == ROLE_ORG_ADMIN and inv.user.organization is not None:
            from types import SimpleNamespace

            org = inv.user.organization
            destino = SimpleNamespace(
                name=org.name,
                code=org.code or f"org-{org.id}",
            )
        else:
            destino = inv.user.conjunto
    return {
        "user": None,
        "tabs": [],
        "token": token,
        "invitacion": inv,
        "conjunto": destino,
        "username": inv.user.username if inv else "",
        "rol": inv.user.role if inv else "",
        "error": error,
        # La invitación es pública y no tiene marca de tenant en v1: evita
        # emitir la URL autenticada `/marca/logo` que devolvería 404.
        "marca": marca.marca_publica(None),
    }


@router.get("/invitacion/{token}", response_class=HTMLResponse)
def invitacion_page(request: Request, token: str, db: Session = Depends(get_db)):
    inv = _invitacion_valida(db, token)
    if inv is None:
        return templates.TemplateResponse(
            request, "invitacion.html", _contexto_invitacion(None, token), status_code=404
        )
    return templates.TemplateResponse(request, "invitacion.html", _contexto_invitacion(inv, token))


@router.post("/invitacion/{token}")
def invitacion_aceptar(
    request: Request,
    token: str,
    clave: str = Form(...),
    repetir: str = Form(...),
    db: Session = Depends(get_db),
):
    """Define la clave de la cuenta invitada. Sin auto-login."""
    exigir_origen(request, db)
    verificar_limite(request, "invitacion", 10, 600)
    inv = _invitacion_valida(db, token)
    if inv is None:
        return templates.TemplateResponse(
            request, "invitacion.html", _contexto_invitacion(None, token), status_code=404
        )
    if len(clave.encode()) < 8:
        error = i18n.tr(request, "invitacion.error_corta")
    elif len(clave.encode()) > 72:
        error = i18n.tr(request, "invitacion.error_larga")
    elif clave != repetir:
        error = i18n.tr(request, "invitacion.error_no_coinciden")
    else:
        error = None
    if error:
        registrar_intento(request, "invitacion")
        return templates.TemplateResponse(
            request, "invitacion.html", _contexto_invitacion(inv, token, error)
        )
    cuenta = inv.user
    if cuenta.role == ROLE_ORG_ADMIN and cuenta.organization is not None:
        codigo = cuenta.organization.code or f"org-{cuenta.organization.id}"
    else:
        codigo = cuenta.conjunto.code
    usuario_login = cuenta.username
    # Dos UPDATE condicionales: la invitación solo se reclama si sigue libre y
    # la cuenta solo se activa si sigue pendiente. Si dos envíos compiten, o si
    # la desactivaron mientras tanto, uno falla y el enlace no se reutiliza.
    reclamada = (
        db.query(Invitation)
        .filter(
            Invitation.id == inv.id,
            Invitation.used_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
        .update({Invitation.used_at: utcnow()}, synchronize_session="fetch")
    )
    if not reclamada:
        db.rollback()
        return templates.TemplateResponse(
            request, "invitacion.html", _contexto_invitacion(None, token), status_code=404
        )
    activada = (
        db.query(User)
        .filter(User.id == inv.user_id, User.active.is_(False))
        .update(
            {
                User.password_hash: hash_password(clave),
                User.active: True,
                User.totp_secret: None,
                User.totp_enabled: False,
                User.totp_backup_hashes: None,
                User.sesion_hash: None,
            },
            synchronize_session="fetch",
        )
    )
    if not activada:
        db.rollback()
        return templates.TemplateResponse(
            request, "invitacion.html", _contexto_invitacion(None, token), status_code=404
        )
    db.commit()
    log.info("invitacion_aceptada usuario=%s conjunto=%s", usuario_login, codigo)
    return RedirectResponse(
        f"/login?{urlencode({'conjunto': codigo, 'usuario': usuario_login})}", status_code=303
    )


# --- Reclamo público de paquetes ---------------------------------------------

_CABECERAS_RECLAMO_PUBLICO = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
}


def _contexto_reclamo_publico(
    token: str,
    paquete: Package | None = None,
    conjunto: Conjunto | None = None,
    *,
    limite: bool = False,
) -> dict:
    contexto = {
        "user": None,
        "tabs": [],
        "conjunto": conjunto,
        "paquete": paquete,
        "limite": limite,
        "imagen_url": reclamo_paquete.url_codigo(token) if paquete is not None else None,
        "imagen_barras_url": (
            reclamo_paquete.url_barras(token)
            if paquete is not None
            and conjunto is not None
            and reclamo_paquete.requiere_barras(paquete, conjunto)
            else None
        ),
        "short_code": paquete.short_code if paquete is not None else None,
        "destino": (
            texto_destino(
                conjunto, paquete.tower, paquete.apartment, mostrar_torre=True
            )
            if paquete is not None and conjunto is not None
            else ""
        ),
        "descripcion": paquete.description if paquete is not None else None,
        "es_tercero": bool(paquete.tercero) if paquete is not None else False,
        "marca": marca.marca_publica(
            conjunto,
            logo_url_base=(
                f"/reclamo/{quote(token, safe='')}/logo" if conjunto is not None else None
            ),
        ),
    }
    return contexto


@router.get("/reclamo/{token}", response_class=HTMLResponse)
def reclamo_publico_pagina(request: Request, token: str, db: Session = Depends(get_db)):
    """Código e instrucciones de reclamo sin PII ni enlaces a la app.

    El token firmado es un portador: solo sirve mientras el paquete sigue
    `en_porteria`; cualquier otro estado o token inválido responde 404 genérico.
    """
    try:
        verificar_limite(request, "reclamo-paquete", 600, 600)
        registrar_intento(request, "reclamo-paquete")
    except HTTPException as exc:
        if exc.status_code != 429:
            raise
        headers = {**_CABECERAS_RECLAMO_PUBLICO, **(exc.headers or {})}
        return templates.TemplateResponse(
            request,
            "reclamo_paquete.html",
            _contexto_reclamo_publico(token, limite=True),
            status_code=429,
            headers=headers,
        )
    paquete = reclamo_paquete.resolver_paquete_por_token(db, token)
    conjunto = db.get(Conjunto, paquete.conjunto_id) if paquete is not None else None
    if paquete is None or conjunto is None:
        return templates.TemplateResponse(
            request,
            "reclamo_paquete.html",
            _contexto_reclamo_publico(token),
            status_code=404,
            headers=dict(_CABECERAS_RECLAMO_PUBLICO),
        )
    return templates.TemplateResponse(
        request,
        "reclamo_paquete.html",
        _contexto_reclamo_publico(token, paquete, conjunto),
        headers=dict(_CABECERAS_RECLAMO_PUBLICO),
    )


_PNG_LIMITE = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _imagen_publica_reclamo(
    request: Request, token: str, db: Session, indice: int
) -> Response:
    """PNG del código de reclamo (0=QR, 1=Code128) con vigencia y cabeceras."""
    clave_limite = (
        "reclamo-paquete-codigo" if indice == 0 else "reclamo-paquete-barras"
    )
    try:
        verificar_limite(request, clave_limite, 600, 600)
        registrar_intento(request, clave_limite)
    except HTTPException as exc:
        if exc.status_code != 429:
            raise
        return Response(
            content=_PNG_LIMITE,
            media_type="image/png",
            status_code=429,
            headers={**_CABECERAS_RECLAMO_PUBLICO, **(exc.headers or {})},
        )
    paquete = reclamo_paquete.resolver_paquete_por_token(db, token)
    conjunto = db.get(Conjunto, paquete.conjunto_id) if paquete is not None else None
    if paquete is None or conjunto is None:
        return Response(status_code=404, headers=dict(_CABECERAS_RECLAMO_PUBLICO))
    imagen = reclamo_paquete.imagen_por_indice(paquete, conjunto, indice)
    if imagen is None or not imagen["bytes"]:
        log.warning(
            "reclamo_imagen_no_disponible uuid=%s indice=%s", paquete.uuid, indice
        )
        return Response(status_code=404, headers=dict(_CABECERAS_RECLAMO_PUBLICO))
    return Response(
        content=imagen["bytes"],
        media_type="image/png",
        headers=dict(_CABECERAS_RECLAMO_PUBLICO),
    )


@router.get("/reclamo/{token}/codigo.png")
def reclamo_publico_codigo(request: Request, token: str, db: Session = Depends(get_db)):
    """PNG del QR firmado; mismas reglas de vigencia y cabeceras."""
    return _imagen_publica_reclamo(request, token, db, 0)


@router.get("/reclamo/{token}/barras.png")
def reclamo_publico_barras(request: Request, token: str, db: Session = Depends(get_db)):
    """PNG del Code128 cuando el conjunto usa barras; si no aplica, 404."""
    return _imagen_publica_reclamo(request, token, db, 1)


_CABECERA_LOGO_PRIVADO = "private, max-age=86400, immutable"
# El logo de reclamo usa la misma ventana privada corta: el token es portador
# y puede dejar de resolver antes que el logo autenticado.
_CABECERA_LOGO_RECLAMO = "private, max-age=86400, immutable"


def _logo_no_encontrado() -> Response:
    return Response(
        status_code=404,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


def _version_logo_valida(valor: str) -> bool:
    return len(valor) == 64 and all(c in "0123456789abcdef" for c in valor)


def _etag_coincide(request: Request | None, etag: str) -> bool:
    """Evalúa If-None-Match (ETag fuerte o débil) después de autenticar y validar tenancy."""
    if request is None:
        return False
    crudo = request.headers.get("if-none-match", "")
    if not crudo:
        return False
    for parte in crudo.split(","):
        candidato = parte.strip()
        if candidato == "*":
            return True
        if candidato.startswith("W/"):
            candidato = candidato[2:].strip()
        if candidato == etag:
            return True
    return False


def _respuesta_logo(
    db: Session,
    *,
    organization_id: int | None = None,
    conjunto_id: int | None = None,
    sha256: str,
    cache_control: str = _CABECERA_LOGO_PRIVADO,
    publico: bool = False,
    request: Request | None = None,
) -> Response:
    etag = f'"{sha256}"'
    cabeceras = {
        "Cache-Control": cache_control,
        "ETag": etag,
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": "inline",
    }
    if publico:
        cabeceras.update(
            {
                "Referrer-Policy": "no-referrer",
                "X-Robots-Tag": "noindex, nofollow",
            }
        )
    else:
        cabeceras["Vary"] = "Cookie"
    if _etag_coincide(request, etag):
        return Response(status_code=304, headers=cabeceras)
    try:
        contenido = marca.obtener_logo_bytes(
            db,
            organization_id=organization_id,
            conjunto_id=conjunto_id,
            sha256=sha256,
        )
    except almacenamiento.AlmacenamientoError:
        log.warning("marca_logo_storage_error sha=%s", sha256[:12])
        return _logo_no_encontrado()
    if not contenido:
        return _logo_no_encontrado()
    # `procesar_logo` siempre re-codifica a PNG; el media_type fijo evita que
    # una fila histórica con otro MIME se sirva con cabecera engañosa.
    return Response(content=contenido, media_type="image/png", headers=cabeceras)


def _ambito_logo_efectivo(conjunto: Conjunto) -> tuple[dict[str, int] | None, str | None]:
    if getattr(conjunto, "logo_sha256", None):
        return {"conjunto_id": conjunto.id}, conjunto.logo_sha256
    org = getattr(conjunto, "organization", None)
    if org is not None and getattr(org, "logo_sha256", None):
        return {"organization_id": org.id}, org.logo_sha256
    return None, None


@router.get("/marca/logo/organizacion")
def marca_logo_heredado(request: Request, v: str = "", db: Session = Depends(get_db)):
    """Logo base de la Organización del Conjunto de la sesión (para la vista previa)."""
    if not _version_logo_valida(v):
        return _logo_no_encontrado()
    user = current_user_or_none(request, db)
    activo = conjunto_activo(user)
    if user is None or activo is None:
        return _logo_no_encontrado()
    org = getattr(activo, "organization", None)
    if org is None or not org.logo_sha256 or not hmac.compare_digest(v, org.logo_sha256):
        return _logo_no_encontrado()
    return _respuesta_logo(
        db, organization_id=org.id, sha256=org.logo_sha256, request=request
    )


@router.get("/marca/logo")
def marca_logo_actual(request: Request, v: str = "", db: Session = Depends(get_db)):
    """Logo efectivo del Conjunto de la sesión (override o base de Organización)."""
    if not _version_logo_valida(v):
        return _logo_no_encontrado()
    user = current_user_or_none(request, db)
    activo = conjunto_activo(user)
    if user is None or activo is None:
        return _logo_no_encontrado()
    ambito, sha = _ambito_logo_efectivo(activo)
    if not sha or not ambito or not hmac.compare_digest(v, sha):
        return _logo_no_encontrado()
    return _respuesta_logo(db, sha256=sha, request=request, **ambito)


@router.get("/plataforma/organizaciones/{organization_id}/logo")
def marca_logo_organizacion(
    organization_id: int,
    request: Request,
    v: str = "",
    db: Session = Depends(get_db),
):
    """Logo base de una Organización para la tarjeta de /plataforma."""
    if not _version_logo_valida(v):
        return _logo_no_encontrado()
    user = current_user_or_none(request, db)
    if user is None or user.role != ROLE_SUPERADMIN:
        return _logo_no_encontrado()
    org = db.get(Organization, organization_id)
    if org is None or not org.logo_sha256 or not hmac.compare_digest(v, org.logo_sha256):
        return _logo_no_encontrado()
    return _respuesta_logo(
        db, organization_id=org.id, sha256=org.logo_sha256, request=request
    )


@router.get("/reclamo/{token}/logo")
def marca_logo_reclamo(
    request: Request, token: str, v: str = "", db: Session = Depends(get_db)
):
    """Logo del Conjunto resuelto por el token público de reclamo."""
    try:
        verificar_limite(request, "reclamo-paquete-logo", 600, 600)
        registrar_intento(request, "reclamo-paquete-logo")
    except HTTPException as exc:
        if exc.status_code != 429:
            raise
        return Response(
            status_code=429,
            headers={**_CABECERAS_RECLAMO_PUBLICO, **(exc.headers or {})},
        )
    if not _version_logo_valida(v):
        return _logo_no_encontrado()
    paquete = reclamo_paquete.resolver_paquete_por_token(db, token)
    if paquete is None:
        return _logo_no_encontrado()
    conjunto = db.get(Conjunto, paquete.conjunto_id)
    if conjunto is None:
        return _logo_no_encontrado()
    ambito, sha = _ambito_logo_efectivo(conjunto)
    if not sha or not ambito or not hmac.compare_digest(v, sha):
        return _logo_no_encontrado()
    return _respuesta_logo(
        db,
        sha256=sha,
        cache_control=_CABECERA_LOGO_RECLAMO,
        publico=True,
        request=request,
        **ambito,
    )


# --- Residente ---------------------------------------------------------------


def _evidencia_documento_residente(p: Package) -> tuple[str, bool]:
    """Resumen para el residente: tipo y método sin el número del documento.

    Devuelve (texto, tiene_codigo_verificable). El estado del cotejo posterior
    se pinta aparte con su clase y fecha.
    """
    if not p.cedula_tercero:
        return "", False
    tipo = etiqueta_tipo(p.tipo_doc_tercero)
    metodo = (p.metodo_doc_tercero or "").strip().lower()
    if p.firma_doc_tercero and metodo in METODOS_EVIDENCIA:
        clave_descripcion = (
            f"residente.documento_reclamado_{metodo}"
            if metodo in ("pdf417", "qr", "mrz", "foto")
            else "residente.documento_reclamado_codigo"
        )
        texto = i18n.t(
            "residente.documento_reclamado",
            tipo=tipo,
            descripcion=i18n.t(clave_descripcion),
        )
        codigo = metodo in METODOS_CODIGO
    else:
        texto = i18n.t("residente.documento_reclamado_manual", tipo=tipo)
        codigo = False
    if p.nombre_tercero:
        texto += i18n.t("residente.documento_reclamado_nombre", nombre=p.nombre_tercero)
    return texto, codigo


@router.get("/residente", response_class=HTMLResponse)
def residente_page(
    request: Request,
    user: User = Depends(require_page("residente")),
    pagina_v: str = "1",
    pagina_p: str = "1",
    db: Session = Depends(get_db),
):
    visits, v_pag, v_total, v_pags = paginar_query_total(
        db.query(Visit)
        .filter(Visit.conjunto_id == user.conjunto_id, Visit.resident_id == user.id)
        .order_by(Visit.id.desc()),
        _pagina(pagina_v),
        25,
    )
    pkgs, p_pag, p_total, p_pags = paginar_query_total(
        db.query(Package)
        .filter(Package.conjunto_id == user.conjunto_id, Package.resident_id == user.id)
        .order_by(Package.id.desc()),
        _pagina(pagina_p),
        25,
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
    paquetes = []
    ultimas_verificaciones, _ = obtener_ultimas_verificaciones(
        db, list(pkgs), user.conjunto_id
    )
    for p in pkgs:
        en_porteria = p.status == "en_porteria"
        qr_uri = None
        formato = "qr"
        codigo_error = None
        if en_porteria:
            qr_uri, formato, codigo_error = imagen_paquete_residente(user, p, "residente")
        evidencia_doc, evidencia_codigo = _evidencia_documento_residente(p)
        ultima = ultimas_verificaciones.get(p.id)
        foto_bytes = fotos_en_porteria.get(p.id) if en_porteria else None
        paquetes.append(
            {
                "p": p,
                "photo": (
                    f"data:{p.photo_mime};base64," + base64.b64encode(foto_bytes).decode()
                    if isinstance(foto_bytes, (bytes, bytearray)) and foto_bytes
                    else None
                ),
                "qr": qr_uri,
                "formato": formato,
                "codigo_error": codigo_error,
                "evidencia_doc": evidencia_doc,
                "evidencia_codigo": evidencia_codigo,
                "doc_verificado_at": ultima.created_at if ultima else None,
                "doc_verificado_coincide": ultima.coincide if ultima else None,
            }
        )
    pendientes = (
        db.query(Package)
        .filter(
            Package.conjunto_id == user.conjunto_id,
            Package.resident_id == user.id,
            Package.status == "en_porteria",
        )
        .count()
    )
    # recordatorio en tiempo real: se calcula al cargar con lo que hay hoy
    aviso = texto_recordatorio_paquetes(db, user.id, conjunto_id=user.conjunto_id)
    return templates.TemplateResponse(
        request,
        "residente.html",
        {
            "user": user,
            "visits": visits,
            "paquetes": paquetes,
            "hay_entrega_alternativa": any(
                item["evidencia_doc"] and item["p"].delivered_at for item in paquetes
            ),
            "pendientes": pendientes,
            "aviso": aviso,
            "pager_v": pager(
                v_pag,
                v_pag > 1,
                v_pag < v_pags,
                "/residente",
                {},
                "pagina_v",
                total_paginas=v_pags,
                total_items=v_total,
                ancla="mis-visitas-titulo",
            ),
            "pager_p": pager(
                p_pag,
                p_pag > 1,
                p_pag < p_pags,
                "/residente",
                {},
                "pagina_p",
                total_paginas=p_pags,
                total_items=p_total,
                ancla="mis-paquetes-titulo",
            ),
            "tabs": [],
        },
    )


# --- Guarda · Ingresos -------------------------------------------------------


@router.get("/guarda", response_class=HTMLResponse)
def guarda_page(
    request: Request,
    user: User = Depends(require_page("guarda")),
    pagina_h: str = "1",
    pagina_a: str = "1",
    q_activas: str = "",
    db: Session = Depends(get_db),
):
    zona = _zona_de_usuario(user)
    today_local = utcnow().replace(tzinfo=timezone.utc).astimezone(zona).date()
    start_utc, _ = day_window_utc(today_local, zona)
    ingresos, h_pag, h_total, h_pags = paginar_query_total(
        db.query(Visit)
        .filter(
            Visit.conjunto_id == user.conjunto_id,
            Visit.entry_at.isnot(None),
            Visit.entry_at >= start_utc,
        )
        .order_by(Visit.entry_at.desc()),
        _pagina(pagina_h),
        50,
    )

    # Visitas activas: dentro del edificio y con QR aún vigente
    activas_q = db.query(Visit).filter(
        Visit.conjunto_id == user.conjunto_id,
        Visit.status == "dentro",
        Visit.expires_at > utcnow(),
    )
    q_a = q_activas.strip()
    if q_a:
        candidatas = activas_q.order_by(Visit.entry_at.desc()).all()
        filtradas = [v for v in candidatas if pii.contiene_token(v.visitor_name, q_a)]
        activas, a_pag, a_total, a_pags = paginar_lista_total(
            filtradas, _pagina(pagina_a), 25
        )
    else:
        activas, a_pag, a_total, a_pags = paginar_query_total(
            activas_q.order_by(Visit.entry_at.desc()), _pagina(pagina_a), 25
        )

    visitas_pagina = list(ingresos) + list(activas)
    fotos_documento = fotos_documento_presentes(
        db, "visita", [v.uuid for v in visitas_pagina], user.conjunto_id
    )
    return templates.TemplateResponse(
        request,
        "guarda.html",
        {
            "user": user,
            "visits": ingresos,
            "names": name_map(db, visitas_pagina, user.conjunto_id),
            "fotos_documento": fotos_documento,
            "activas": activas,
            "f_q_activas": q_activas,
            "editables": {v.uuid for v in list(ingresos) + list(activas) if editable_visita(v, user.id)},
            "editados": editados_en(db, {v.uuid for v in list(ingresos) + list(activas)}, user.conjunto_id),
            "pager_h": pager(
                h_pag,
                h_pag > 1,
                h_pag < h_pags,
                "/guarda",
                {},
                "pagina_h",
                total_paginas=h_pags,
                total_items=h_total,
                ancla="guarda-ingresos-titulo",
            ),
            "pager_a": pager(
                a_pag,
                a_pag > 1,
                a_pag < a_pags,
                "/guarda",
                {"q_activas": q_a},
                "pagina_a",
                total_paginas=a_pags,
                total_items=a_total,
                ancla="guarda-activas-titulo",
            ),
            "tabs": nav_de("guarda", "ingresos"),
        },
    )


# --- Guarda · Paquetes -------------------------------------------------------


@router.get("/guarda/paquetes", response_class=HTMLResponse)
def guarda_paquetes_page(
    request: Request,
    user: User = Depends(require_page("guarda")),
    pagina: str = "1",
    pagina_e: str = "1",
    pagina_d: str = "1",
    q: str = "",
    db: Session = Depends(get_db),
):
    guia_q = q.strip()[:40]
    zona = _zona_de_usuario(user)
    today_local = utcnow().replace(tzinfo=timezone.utc).astimezone(zona).date()
    start_utc, _ = day_window_utc(today_local, zona)
    pend_query = db.query(Package).filter(
        Package.conjunto_id == user.conjunto_id, Package.status == "en_porteria"
    )
    # Una disputa abierta vive en «Disputas abiertas» (sin importar la fecha),
    # no se duplica en la lista de entregados hoy.
    ent_query = db.query(Package).filter(
        Package.conjunto_id == user.conjunto_id,
        Package.delivered_at.isnot(None),
        Package.delivered_at >= start_utc,
        Package.status != "disputa",
    )
    if guia_q:
        pend_query = pend_query.filter(Package.numero_guia.ilike(f"%{guia_q.upper()}%"))
        ent_query = ent_query.filter(Package.numero_guia.ilike(f"%{guia_q.upper()}%"))
    pendientes, p_pag, p_total, p_pags = paginar_query_total(
        pend_query.order_by(Package.created_at.desc()),
        _pagina(pagina),
        50,
    )
    entregados_hoy, e_pag, e_total, e_pags = paginar_query_total(
        ent_query.order_by(Package.delivered_at.desc()),
        _pagina(pagina_e),
        50,
    )
    disputas_q = db.query(Package).filter(
        Package.conjunto_id == user.conjunto_id,
        Package.status == "disputa",
        Package.resuelta_at.is_(None),
    )
    if guia_q:
        disputas_q = disputas_q.filter(Package.numero_guia.ilike(f"%{guia_q.upper()}%"))
    disputas, d_pag, d_total, d_pags = paginar_query_total(
        disputas_q.order_by(Package.delivered_at.desc()), _pagina(pagina_d), 50
    )
    todos = pendientes + entregados_hoy + disputas
    contexto = contexto_paquetes(db, todos, user.conjunto_id)
    pend_items = paquetes_con_nombres(db, pendientes, user.conjunto_id, contexto)
    ent_items = paquetes_con_nombres(db, entregados_hoy, user.conjunto_id, contexto)
    disp_items = paquetes_con_nombres(db, disputas, user.conjunto_id, contexto)
    return templates.TemplateResponse(
        request,
        "guarda_paquetes.html",
        {
            "user": user,
            "pendientes": pend_items,
            "entregados_hoy": ent_items,
            "disputas_guardia": disp_items,
            "pager_d": pager(
                d_pag,
                d_pag > 1,
                d_pag < d_pags,
                "/guarda/paquetes",
                {"q": guia_q},
                "pagina_d",
                total_paginas=d_pags,
                total_items=d_total,
                ancla="disputas-abiertas",
            ),
            "q": guia_q,
            "editables": {
                i["p"].uuid
                for i in pend_items + ent_items + disp_items
                if editable_paquete(i["p"], user.id)
            },
            "editados": editados_en(
                db,
                {i["p"].uuid for i in pend_items + ent_items + disp_items},
                user.conjunto_id,
            ),
            "pager_p": pager(
                p_pag,
                p_pag > 1,
                p_pag < p_pags,
                "/guarda/paquetes",
                {"q": guia_q},
                "pagina",
                total_paginas=p_pags,
                total_items=p_total,
                ancla="pendientes",
            ),
            "pager_e": pager(
                e_pag,
                e_pag > 1,
                e_pag < e_pags,
                "/guarda/paquetes",
                {"q": guia_q},
                "pagina_e",
                total_paginas=e_pags,
                total_items=e_total,
                ancla="entregados-hoy",
            ),
            "tabs": nav_de("guarda", "paquetes"),
        },
    )


# --- Piscina -----------------------------------------------------------------


@router.get("/piscina", response_class=HTMLResponse)
def piscina_page(
    request: Request,
    user: User = Depends(require_page("piscina")),
    pagina_a: str = "1",
    pagina_h: str = "1",
    q: str = "",
    db: Session = Depends(get_db),
):
    cfg = configuracion_ubicacion(user)
    abiertos = (
        db.query(PoolAccess)
        .filter(
            PoolAccess.conjunto_id == user.conjunto_id,
            PoolAccess.exit_at.is_(None),
        )
        .order_by(PoolAccess.entry_at.desc(), PoolAccess.id.desc())
        .all()
    )

    # Un grupo es una cabecera abierta (adulto o invitado) con sus niños
    # abiertos. El niño cuyo acompañante ya no está abierto forma su propio
    # grupo huérfano, visible y sin acción de salida.
    cabeceras = [f for f in abiertos if f.persona_tipo in ("adulto", "invitado")]
    ninos_abiertos = [f for f in abiertos if f.persona_tipo == "nino"]
    grupos_abiertos: list[dict] = []
    por_cabecera: dict[int, dict] = {}
    for fila in cabeceras:
        grupo = {
            "cabecera": fila,
            "filas": [fila],
            "huerfano": False,
            "id_accion": fila.id,
        }
        grupos_abiertos.append(grupo)
        por_cabecera[fila.id] = grupo
    for fila in ninos_abiertos:
        grupo = por_cabecera.get(fila.acompanante_acceso_id)
        if grupo is not None:
            grupo["filas"].append(fila)
        else:
            grupos_abiertos.append(
                {
                    "cabecera": fila,
                    "filas": [fila],
                    "huerfano": True,
                    "id_accion": None,
                }
            )
    for grupo in grupos_abiertos:
        if not grupo["huerfano"]:
            grupo["filas"][1:] = sorted(
                grupo["filas"][1:], key=lambda f: (f.entry_at or datetime.min, f.id)
            )
    grupos_abiertos.sort(
        key=lambda g: (g["cabecera"].entry_at or datetime.min, g["cabecera"].id),
        reverse=True,
    )

    if q.strip():
        texto = q.strip()[:60]
        if len(texto) < MIN_LARGO_BUSQUEDA:
            filtrados = []
        else:
            ids_res = {f.resident_id for f in abiertos if f.resident_id}
            residentes = (
                _usuarios_por_ids(db, ids_res, user.conjunto_id) if ids_res else {}
            )
            tokens, usar_etiqueta = preparar_consulta(cfg, texto)
            destino = parse_destino(cfg, texto)
            torre = None
            apto_norm = None
            if destino:
                torre, apto = destino
                apto_norm = pii.normalizar_para_hmac("apartment", apto)

            def _fila_coincide(f):
                if destino and (f.tower or "").strip().upper() == torre and (
                    pii.normalizar_para_hmac("apartment", f.apartment) == apto_norm
                ):
                    return True
                residente = residentes.get(f.resident_id)
                extra = [f.menor_nombre, f.invitado_nombre]
                if residente is not None:
                    extra.extend(
                        [residente.nombres, residente.apellidos, residente.username]
                    )
                campos = campos_busqueda(
                    cfg,
                    f.tower,
                    f.apartment,
                    extra=extra,
                    usar_etiqueta=usar_etiqueta,
                )
                return coincide(normalizar_campos(campos), tokens)

            filtrados = [
                g
                for g in grupos_abiertos
                if any(_fila_coincide(f) for f in g["filas"])
            ]
    else:
        filtrados = grupos_abiertos

    resumen = {
        "grupos": len(filtrados),
        "personas": sum(len(g["filas"]) for g in filtrados),
    }
    grupos_pagina, a_pag, a_total, a_pags = paginar_lista_total(
        filtrados, _pagina(pagina_a), 25
    )

    zona = _zona_de_usuario(user)
    today_local = utcnow().replace(tzinfo=timezone.utc).astimezone(zona).date()
    start_utc, _ = day_window_utc(today_local, zona)
    hoy, h_pag, h_total, h_pags = paginar_query_total(
        db.query(PoolAccess)
        .filter(PoolAccess.conjunto_id == user.conjunto_id, PoolAccess.entry_at >= start_utc)
        .order_by(PoolAccess.entry_at.desc()),
        _pagina(pagina_h),
        50,
    )

    filas_pagina = [f for g in grupos_pagina for f in g["filas"]]
    etiquetas = etiquetas_piscina(db, filas_pagina + list(hoy), user.conjunto_id)
    grupos = []
    for g in grupos_pagina:
        cabecera = g["cabecera"]
        etiqueta = etiquetas.get(cabecera.id, {})
        ninos_vista = []
        if not g["huerfano"]:
            for fila_nino in g["filas"][1:]:
                etiqueta_nino = etiquetas.get(fila_nino.id, {})
                ninos_vista.append(
                    {
                        "nombre": etiqueta_nino.get("persona", "—"),
                        "edad": fila_nino.menor_edad,
                    }
                )
        grupos.append(
            {
                "cabecera_id": cabecera.id,
                "id_accion": g["id_accion"],
                "persona_tipo": cabecera.persona_tipo,
                "persona": etiqueta.get("persona", "—"),
                "destino": etiqueta.get("destino", "—"),
                "entrada": cabecera.entry_at,
                "vinculo": etiqueta.get("vinculo", ""),
                "ninos": ninos_vista,
                "huerfano": g["huerfano"],
            }
        )

    ejemplo_destino = (
        cfg["etiqueta_torre"] + " 4 1005" if cfg["usa_torre"] else "101"
    )
    return templates.TemplateResponse(
        request,
        "piscina.html",
        {
            "user": user,
            "grupos": grupos,
            "resumen": resumen,
            "hoy": hoy,
            "etiquetas": etiquetas,
            "f_q": q,
            "ejemplo_destino": ejemplo_destino,
            "pager_a": pager(
                a_pag,
                a_pag > 1,
                a_pag < a_pags,
                "/piscina",
                {"q": q},
                "pagina_a",
                total_paginas=a_pags,
                total_items=a_total,
                ancla="piscina-ahora",
            ),
            "pager_h": pager(
                h_pag,
                h_pag > 1,
                h_pag < h_pags,
                "/piscina",
                {"q": q},
                "pagina_h",
                total_paginas=h_pags,
                total_items=h_total,
                ancla="piscina-hoy",
            ),
            "tabs": nav_de("piscina", "piscina"),
        },
    )


# --- Admin · Inicio (dashboard) ----------------------------------------------


def _estado_admin_asistente_seguro(
    cid: int, *, contexto: str, db: Session | None = None
) -> dict:
    """Estado del asistente tolerante a fallos: nunca rompe la página."""
    try:
        return asistente_conjunto.estado_admin_seguro(cid, db=db)
    except SQLAlchemyError as exc:
        log.warning(
            "admin_asistente_estado_error contexto=%s tipo=%s",
            contexto,
            type(exc).__name__,
        )
        return asistente_conjunto.estado_admin_no_disponible(cid)


def _prueba_aviso(db: Session, user: User | None) -> dict | None:
    """Aviso compacto de prueba vigente para la banda de `base.html`."""
    conjunto = conjunto_activo(user)
    if user is None or not es_admin_conjunto(user) or conjunto is None:
        return None
    resumen = suscripciones.resumen_suscripcion(db, conjunto)
    if not (resumen.get("prueba_activa") or resumen.get("prueba_vencida")):
        return None
    vencida = bool(resumen.get("prueba_vencida"))
    dias = int(resumen.get("dias_restantes") or 0)
    return {
        "dias_restantes": dias,
        "fecha_fin": resumen.get("prueba_fin"),
        "por_vencer": bool(resumen.get("prueba_por_vencer")),
        "vencida": vencida,
    }


@router.get("/admin", response_class=HTMLResponse)
def admin_page(
    request: Request,
    user: User = Depends(require_page("admin")),
    db: Session = Depends(get_db),
):
    zona = _zona_de_usuario(user)
    today_local = utcnow().replace(tzinfo=timezone.utc).astimezone(zona).date()
    start_utc, _ = day_window_utc(today_local, zona)
    cid = exigir_conjunto(user)
    stats = {
        "hoy": db.query(Visit)
        .filter(Visit.conjunto_id == cid, Visit.entry_at.isnot(None), Visit.entry_at >= start_utc)
        .count(),
        "dentro": db.query(Visit).filter(Visit.conjunto_id == cid, Visit.status == "dentro").count(),
        "pendientes": filtro_estado_visita(
            db.query(Visit).filter(Visit.conjunto_id == cid), "pendiente"
        ).count(),
        "paquetes": db.query(Package).filter(Package.conjunto_id == cid, Package.status == "en_porteria").count(),
        "sin_residente": db.query(Package)
        .filter(Package.conjunto_id == cid, Package.tercero.is_(True), Package.status == "en_porteria")
        .count(),
        "sin_confirmar": db.query(Package).filter(Package.conjunto_id == cid, Package.status == "entregado").count(),
        "activos": db.query(User).filter(User.conjunto_id == cid, User.active.is_(True)).count(),
        "piscina": db.query(PoolAccess).filter(PoolAccess.conjunto_id == cid, PoolAccess.exit_at.is_(None)).count(),
    }
    disputas_resumen = _resumen_disputas(db, cid)
    urgentes_pkgs = (
        db.query(Package)
        .filter(Package.conjunto_id == cid, Package.status == "disputa")
        .order_by(
            Package.delivered_at.is_(None),
            Package.delivered_at.asc(),
            Package.id.asc(),
        )
        .limit(3)
        .all()
    )
    ahora = utcnow()
    disputas_urgentes = (
        [
            enriquecer_item(item, ahora)
            for item in paquetes_con_nombres(db, urgentes_pkgs, cid)
        ]
        if urgentes_pkgs
        else []
    )
    canales = integraciones.estado_admin(db)
    conjunto = conjunto_activo(user)
    asistente_estado = _estado_admin_asistente_seguro(cid, contexto="admin", db=db)
    zona_opciones = opciones_zona_horaria(conjunto.pais if conjunto is not None else None)
    zona_efectiva = zona_horaria_efectiva(conjunto).key
    zona_pais = zona_pais_de(conjunto).key
    zona_pais_nombre = perfil_traducido_seguro(
        conjunto.pais if conjunto is not None else None
    ).nombre
    zona_es_personalizada = origen_zona_horaria(conjunto) == "personalizada"
    zona_seleccionada = ""
    if zona_es_personalizada and conjunto is not None:
        zona_seleccionada = (conjunto.zona_horaria or "").strip()
    zona_valores = {opcion["valor"] for opcion in zona_opciones}
    zona_historica = (
        zona_seleccionada if zona_seleccionada and zona_seleccionada not in zona_valores else ""
    )
    if zona_historica:
        zona_origen = "historica"
    elif zona_es_personalizada:
        zona_origen = "personalizada"
    else:
        zona_origen = "pais"
    return templates.TemplateResponse(
        request,
        "admin.html",
        {
            "user": user,
            "stats": stats,
            "fecha_hoy": today_local.isoformat(),
            "disputas_resumen": disputas_resumen,
            "disputas_urgentes": disputas_urgentes,
            "tabs": _nav_con_disputas(
                db,
                user,
                "inicio",
                abiertas=disputas_resumen["abiertas"],
            ),
            "zona_horaria_opciones": zona_opciones,
            "zona_horaria_seleccionada": zona_seleccionada,
            "zona_horaria_historica": zona_historica,
            "zona_horaria_efectiva": zona_efectiva,
            "zona_horaria_pais": zona_pais,
            "zona_pais_nombre": zona_pais_nombre,
            "zona_horaria_origen": zona_origen,
            "asistente_estado": asistente_estado,
            "email_habilitado": bool(
                conjunto
                and conjunto.email_habilitado
                and canales["email_configurado"]
                and canales["email_maestro_habilitado"]
            ),
            "email_configurado": canales["email_configurado"],
            "email_maestro_habilitado": canales["email_maestro_habilitado"],
            "whatsapp_habilitado": bool(
                conjunto
                and conjunto.whatsapp_habilitado
                and canales["whatsapp_configurado"]
                and canales["whatsapp_maestro_habilitado"]
            ),
            "whatsapp_configurado": canales["whatsapp_configurado"],
            "whatsapp_maestro_habilitado": canales["whatsapp_maestro_habilitado"],
            "prueba_aviso": _prueba_aviso(db, user),
            "marca_estado": marca.estado_conjunto(conjunto),
            "temas": marca.opciones_tema(),
        },
    )


def _datos_grafica_serie(serie: list[dict]) -> dict:
    """Coordenadas SVG de la serie diaria; sin estilos inline."""
    valores = [float(fila.get("costo_usd") or 0) for fila in serie]
    maximo = max(valores) if valores else 0.0
    total = sum(valores)
    n = len(serie)
    ancho_total = 720.0
    # Rótulo MM-DD de 5 caracteres a 7,5 u: 20,625 = 7,5 × 5 × 0,55.
    ancho_etiqueta = 7.5 * 5 * 0.55
    # Separación mínima 26,625 = 20,625 + 6; margen 14,3125 =
    # max(8, 20,625 / 2 + 4).
    separacion_min = ancho_etiqueta + 6.0
    margen = max(8.0, ancho_etiqueta / 2 + 4.0)
    base_y = 150.0
    alto = 120.0
    util = ancho_total - margen * 2
    espacio = util / max(n, 1)
    ancho_barra = max(1.0, espacio * 0.72)
    barras = []
    for indice, fila in enumerate(serie):
        valor = float(fila.get("costo_usd") or 0)
        altura = (valor / maximo * alto) if maximo > 0 else 0.0
        x = margen + indice * espacio + (espacio - ancho_barra) / 2
        barras.append(
            {
                "x": round(x, 2),
                "y": round(base_y - altura, 2),
                "ancho": round(ancho_barra, 2),
                "alto": round(max(altura, 0.0), 2),
                "fecha": fila.get("fecha", ""),
                "costo_usd": fila.get("costo_usd", "0.000000"),
                "solicitudes": fila.get("solicitudes", 0),
                "tokens_total": fila.get("tokens_total", 0),
            }
        )
    if n <= 0:
        indices_etiqueta: list[int] = []
    elif n == 1:
        indices_etiqueta = [0]
    else:
        paso_etiqueta = max(1, math.ceil(separacion_min / espacio))
        tramos = max(1, min(n - 1, (n - 1) // paso_etiqueta))
        indices_etiqueta = []
        for j in range(tramos + 1):
            indice = round(j * (n - 1) / tramos)
            if not indices_etiqueta or indice > indices_etiqueta[-1]:
                indices_etiqueta.append(indice)
    etiquetas = [
        {
            "x": round(margen + indice * espacio + espacio / 2, 2),
            "texto": (
                fecha[5:] if len(fecha) >= 10 else fecha
            ),
        }
        for indice in indices_etiqueta
        for fecha in [str(serie[indice].get("fecha") or "")]
    ]
    return {
        "barras": barras,
        "etiquetas": etiquetas,
        "maximo": asistente_presupuesto.formatear_usd(maximo),
        "total": asistente_presupuesto.formatear_usd(total),
        "altura_base": base_y,
        "ancho": ancho_total,
    }


@router.get("/admin/asistente", response_class=HTMLResponse)
def admin_asistente_page(
    request: Request,
    desde: str | None = None,
    hasta: str | None = None,
    pagina_u: str | None = None,
    pagina_e: str | None = None,
    user: User = Depends(require_page("admin")),
    db: Session = Depends(get_db),
):
    """Página Uso y costos del asistente y configuración propia por conjunto (#282)."""
    cid = exigir_conjunto(user)
    estado = _estado_admin_asistente_seguro(cid, contexto="centro_costos", db=db)
    hoy = utcnow().date()
    desde_defecto = hoy.replace(day=1).isoformat()
    hasta_defecto = hoy.isoformat()
    periodo_error = ""
    datos_error = ""
    resumen = None
    usuarios = None
    eventos = None
    grafica = None
    kpis = {"usuarios_activos": 0, "dias_con_consumo": 0}
    periodo = {"desde": desde_defecto, "hasta": hasta_defecto}
    if estado.get("clave_propia_legible"):
        desde_efectivo = desde if desde and desde.strip() else desde_defecto
        hasta_efectivo = hasta if hasta and hasta.strip() else hasta_defecto
        try:
            inicio, fin = asistente_presupuesto.resolver_periodo(
                desde_efectivo, hasta_efectivo, hoy=hoy
            )
            periodo = {"desde": inicio.isoformat(), "hasta": fin.isoformat()}
            resumen = asistente_presupuesto.resumen(
                db,
                desde=periodo["desde"],
                hasta=periodo["hasta"],
                conjunto_id=cid,
                clave_origen="propia",
            )
            grafica = _datos_grafica_serie(resumen["serie_diaria"])
            kpis = {
                "usuarios_activos": asistente_presupuesto.contar_usuarios_activos(
                    db,
                    inicio,
                    fin,
                    conjunto_id=cid,
                    clave_origen="propia",
                ),
                "dias_con_consumo": sum(
                    1
                    for dia in resumen["serie_diaria"]
                    if int(dia.get("solicitudes") or 0) > 0
                ),
            }
            try:
                usuarios = asistente_presupuesto.listar_usuarios(
                    db,
                    desde=periodo["desde"],
                    hasta=periodo["hasta"],
                    pagina=min(_pagina(pagina_u), asistente_presupuesto.MAX_PAGINA),
                    por_pagina=15,
                    conjunto_id=cid,
                    clave_origen="propia",
                )
            except asistente_presupuesto.DatoAsistenteInvalido as exc:
                datos_error = i18n.tr(request, exc.clave, **exc.parametros)
            try:
                eventos = asistente_presupuesto.listar_eventos(
                    db,
                    desde=periodo["desde"],
                    hasta=periodo["hasta"],
                    pagina=min(_pagina(pagina_e), asistente_presupuesto.MAX_PAGINA),
                    por_pagina=20,
                    conjunto_id=cid,
                    clave_origen="propia",
                )
            except asistente_presupuesto.DatoAsistenteInvalido as exc:
                datos_error = datos_error or i18n.tr(
                    request, exc.clave, **exc.parametros
                )
        except asistente_presupuesto.DatoAsistenteInvalido as exc:
            periodo_error = i18n.tr(request, exc.clave, **exc.parametros)
            try:
                inicio, fin = asistente_presupuesto.resolver_periodo(
                    desde_defecto, hasta_defecto, hoy=hoy
                )
                periodo = {"desde": inicio.isoformat(), "hasta": fin.isoformat()}
            except asistente_presupuesto.DatoAsistenteInvalido as fallback_exc:
                log.warning(
                    "admin_asistente_periodo_fallback usuario=%s tipo=%s",
                    user.username,
                    type(fallback_exc).__name__,
                )
        except SQLAlchemyError as exc:  # la página no debe caerse por un fallo de BD
            log.warning(
                "admin_asistente_carga_error usuario=%s tipo=%s",
                user.username,
                type(exc).__name__,
                exc_info=True,
            )
            try:
                db.rollback()
            except SQLAlchemyError:
                log.warning("admin_asistente_rollback_error", exc_info=True)
            datos_error = i18n.tr(
                request, "asistente.config_almacenamiento_no_disponible"
            )
    try:
        if usuarios is not None:
            por_pagina_u = max(1, usuarios.get("por_pagina", 15))
            paginas_u = min(
                _total_paginas(usuarios.get("total", 0), por_pagina_u),
                asistente_presupuesto.MAX_PAGINA,
            )
            if usuarios.get("pagina", 1) > paginas_u:
                usuarios = asistente_presupuesto.listar_usuarios(
                    db,
                    desde=periodo["desde"],
                    hasta=periodo["hasta"],
                    pagina=paginas_u,
                    por_pagina=por_pagina_u,
                    conjunto_id=cid,
                    clave_origen="propia",
                )
        if eventos is not None:
            por_pagina_e = max(1, eventos.get("por_pagina", 20))
            paginas_e = min(
                _total_paginas(eventos.get("total", 0), por_pagina_e),
                asistente_presupuesto.MAX_PAGINA,
            )
            if eventos.get("pagina", 1) > paginas_e:
                eventos = asistente_presupuesto.listar_eventos(
                    db,
                    desde=periodo["desde"],
                    hasta=periodo["hasta"],
                    pagina=paginas_e,
                    por_pagina=por_pagina_e,
                    conjunto_id=cid,
                    clave_origen="propia",
                )
    except asistente_presupuesto.DatoAsistenteInvalido as exc:
        datos_error = datos_error or i18n.tr(request, exc.clave, **exc.parametros)
        usuarios = None
        eventos = None
    except SQLAlchemyError as exc:
        log.warning(
            "admin_asistente_recorte_error usuario=%s tipo=%s",
            user.username,
            type(exc).__name__,
            exc_info=True,
        )
        try:
            db.rollback()
        except SQLAlchemyError:
            log.warning("admin_asistente_rollback_error", exc_info=True)
        datos_error = i18n.tr(
            request, "asistente.config_almacenamiento_no_disponible"
        )
        usuarios = None
        eventos = None
    pager_usuarios = None
    pager_eventos = None
    filtros_asistente = {"desde": periodo["desde"], "hasta": periodo["hasta"]}
    if usuarios is not None:
        total = usuarios.get("total", 0)
        por_pagina = max(1, usuarios.get("por_pagina", 15))
        pagina = usuarios.get("pagina", 1)
        total_paginas = min(
            _total_paginas(total, por_pagina), asistente_presupuesto.MAX_PAGINA
        )
        filtros_u = dict(filtros_asistente)
        if eventos is not None and eventos.get("pagina", 1) > 1:
            filtros_u["pagina_e"] = eventos.get("pagina")
        pager_usuarios = pager(
            pagina,
            pagina > 1,
            pagina < total_paginas,
            "/admin/asistente",
            filtros_u,
            "pagina_u",
            total_paginas=total_paginas,
            total_items=total,
            ancla="uso-usuarios",
        )
    if eventos is not None:
        total = eventos.get("total", 0)
        por_pagina = max(1, eventos.get("por_pagina", 20))
        pagina = eventos.get("pagina", 1)
        total_paginas = min(
            _total_paginas(total, por_pagina), asistente_presupuesto.MAX_PAGINA
        )
        filtros_e = dict(filtros_asistente)
        if usuarios is not None and usuarios.get("pagina", 1) > 1:
            filtros_e["pagina_u"] = usuarios.get("pagina")
        pager_eventos = pager(
            pagina,
            pagina > 1,
            pagina < total_paginas,
            "/admin/asistente",
            filtros_e,
            "pagina_e",
            total_paginas=total_paginas,
            total_items=total,
            ancla="eventos",
        )
    return templates.TemplateResponse(
        request,
        "admin_asistente.html",
        {
            "user": user,
            "conjunto": conjunto_activo(user),
            "estado": estado,
            "presupuesto": resumen["presupuesto"] if resumen else None,
            "resumen": resumen,
            "usuarios": usuarios,
            "eventos": eventos,
            "grafica": grafica,
            "kpis": kpis,
            "periodo": periodo,
            "periodo_error": periodo_error,
            "datos_error": datos_error,
            "pager_usuarios": pager_usuarios,
            "pager_eventos": pager_eventos,
            "tabs": nav_de("admin", "asistente"),
            "max_api_key": asistente_soporte.MAX_API_KEY,
            "max_presupuesto_tokens": asistente_presupuesto.MAX_PRESUPUESTO_TOKENS,
            "max_presupuesto_usd": format(
                asistente_presupuesto.MAX_PRESUPUESTO_USD, "f"
            ),
            "max_precio_usd_millon": format(
                asistente_presupuesto.MAX_PRECIO_USD_MILLON, "f"
            ),
            "max_margen_pct": asistente_presupuesto.MAX_MARGEN_PCT,
            "max_delay_segundos": asistente_presupuesto.MAX_DELAY_SEGUNDOS,
            "max_delay_umbral": asistente_presupuesto.MAX_DELAY_UMBRAL,
        },
    )


@router.get("/admin/disputas", response_class=HTMLResponse)
def admin_disputas_page(
    request: Request,
    user: User = Depends(require_page("admin")),
    estado: str = "abierta",
    q: str = "",
    torre: str = "",
    apto: str = "",
    desde: str = "",
    hasta: str = "",
    orden: str = "",
    dias: str = "30",
    pagina: str = "1",
    caso: str = "",
    db: Session = Depends(get_db),
):
    """Centro de disputas del conjunto: triage, filtros y apertura de un caso."""
    cfg = configuracion_ubicacion(user)
    zona = _zona_de_usuario(user)
    f_estado = (
        estado if estado in ("abierta", "porteria", "residente", "resuelta") else "abierta"
    )
    f_q = (q or "").strip()[:80]
    f_torre = (torre or "").strip()[:10] if cfg["usa_torre"] else ""
    f_apto = (apto or "").strip()[:10]
    desde_dia = _fecha_valor(desde)
    hasta_dia = _fecha_valor(hasta)
    f_desde = desde_dia.isoformat() if desde_dia else ""
    f_hasta = hasta_dia.isoformat() if hasta_dia else ""
    f_dias = dias if dias in ("7", "30", "90") else "30"
    orden_valido = orden if orden in ("antiguedad", "reciente") else ""
    orden_defecto = "reciente" if f_estado == "resuelta" else "antiguedad"
    f_orden = orden_valido or orden_defecto

    ahora = utcnow()
    corte_resueltas = _fecha_naive(ahora) - timedelta(days=int(f_dias))
    por_pagina = 25
    pagina_num = _pagina(pagina)
    # Sin filtros de PII la consulta pagina y cuenta en SQL; con búsqueda,
    # torre o apartamento se filtra en memoria porque esas columnas están
    # cifradas o hasheadas en la base.
    filtros_pii = bool(f_q or (cfg["usa_torre"] and f_torre) or f_apto)
    if filtros_pii:
        candidatos = _disputas_candidatos(
            db,
            user,
            cfg,
            zona,
            q=f_q,
            torre=f_torre,
            apto=f_apto,
            desde=f_desde,
            hasta=f_hasta,
            corte_resueltas=corte_resueltas,
        )
        abiertas = [
            p
            for p in candidatos
            if p.status == "disputa" and p.resuelta_at is None
        ]
        resueltas = [
            p
            for p in candidatos
            if _es_disputa_resuelta_reciente(p, corte_resueltas)
        ]
        conteos = {
            "abierta": len(abiertas),
            "porteria": sum(1 for p in abiertas if not p.resuelta_porteria),
            "residente": sum(
                1 for p in abiertas if p.resuelta_porteria and not p.resuelta_residente
            ),
            "resuelta": len(resueltas),
        }
        if f_estado == "abierta":
            seleccion = abiertas
        elif f_estado == "porteria":
            seleccion = [p for p in abiertas if not p.resuelta_porteria]
        elif f_estado == "residente":
            seleccion = [
                p for p in abiertas if p.resuelta_porteria and not p.resuelta_residente
            ]
        else:
            seleccion = resueltas
        seleccion = _ordenar_disputas(seleccion, f_estado, f_orden)
        total = len(seleccion)
        total_paginas = _total_paginas(total, por_pagina)
        pagina_num = min(pagina_num, total_paginas)
        inicio = (pagina_num - 1) * por_pagina
        pagina_pkgs = seleccion[inicio : inicio + por_pagina]
        if pagina_pkgs:
            cid_disp = exigir_conjunto(user)
            ids_pagina = [p.id for p in pagina_pkgs]
            orden_pagina = {p.id: p for p in pagina_pkgs}
            completos = {
                p.id: p
                for p in db.query(Package)
                .filter(Package.id.in_(ids_pagina), Package.conjunto_id == cid_disp)
                .populate_existing()
                .all()
            }
            # Mantiene tamaño y orden del slice aunque un registro cambie en
            # paralelo: cae al objeto ya cargado si desapareció de la relectura.
            pagina_pkgs = [
                completos.get(pid, orden_pagina[pid]) for pid in ids_pagina
            ]
    else:
        base = _query_base_disputas(
            db, user, desde=f_desde, hasta=f_hasta, zona=zona
        )
        conteos = _conteos_disputas_sql(db, base, corte_resueltas)
        # f_estado está validado a las cuatro claves de conteos.
        total = conteos[f_estado]
        total_paginas = _total_paginas(total, por_pagina)
        pagina_num = min(pagina_num, total_paginas)
        consulta = _ordenar_query_disputas(
            base.filter(_condicion_estado_disputa(f_estado, corte_resueltas)),
            f_estado,
            f_orden,
        )
        pagina_pkgs = (
            consulta.offset((pagina_num - 1) * por_pagina).limit(por_pagina).all()
            if total
            else []
        )
    cid_disputas = exigir_conjunto(user)
    contexto = (
        contexto_paquetes(db, pagina_pkgs, cid_disputas) if pagina_pkgs else None
    )
    disputas_items = [
        enriquecer_item(item, ahora)
        for item in (
            paquetes_con_nombres(db, pagina_pkgs, cid_disputas, contexto)
            if pagina_pkgs
            else []
        )
    ]
    pager_disputas = pager(
        pagina_num,
        pagina_num > 1,
        pagina_num < total_paginas,
        "/admin/disputas",
        {
            "estado": f_estado,
            "q": f_q,
            "torre": f_torre,
            "apto": f_apto,
            "desde": f_desde,
            "hasta": f_hasta,
            "orden": "" if f_orden == orden_defecto else f_orden,
            "dias": f_dias if f_estado == "resuelta" else "",
        },
        "pagina",
        total_paginas=total_paginas,
        ancla="disputas-lista",
    )
    resumen = {
        "abiertas": conteos["abierta"],
        "por_confirmar_porteria": conteos["porteria"],
        "esperando_residente": conteos["residente"],
        "resueltas": conteos["resuelta"],
    }

    def _url_disputas(estado_destino: str | None = None, **cambios) -> str:
        destino = estado_destino or f_estado
        defecto = "reciente" if destino == "resuelta" else "antiguedad"
        orden_destino = cambios.pop("orden", f_orden if destino == f_estado else defecto)
        base = {
            "estado": destino,
            "q": f_q,
            "torre": f_torre if cfg["usa_torre"] else "",
            "apto": f_apto,
            "desde": f_desde,
            "hasta": f_hasta,
            "dias": f_dias if destino == "resuelta" else "",
        }
        if orden_destino and orden_destino != defecto:
            base["orden"] = orden_destino
        base.update(cambios)
        limpio = {k: v for k, v in base.items() if v}
        return "/admin/disputas?" + urlencode(limpio) if limpio else "/admin/disputas"

    urls_estado = {
        clave: _url_disputas(clave)
        for clave in ("abierta", "porteria", "residente", "resuelta")
    }
    urls_dias = {str(d): _url_disputas("resuelta", dias=str(d)) for d in (7, 30, 90)}
    filtros_avanzados = sum(
        1
        for activo in (
            bool(f_q),
            bool(cfg["usa_torre"] and f_torre),
            bool(f_apto),
            bool(f_desde),
            bool(f_hasta),
            f_orden != orden_defecto,
            f_estado == "resuelta" and f_dias != "30",
        )
        if activo
    )
    tiene_filtros = filtros_avanzados > 0
    caso_limpio = (caso or "").strip()
    caso_inicial = ""
    if caso_limpio:
        existe_caso = (
            db.query(Package.id)
            .filter(
                Package.conjunto_id == cid_disputas,
                Package.uuid == caso_limpio,
                or_(
                    Package.status == "disputa",
                    Package.resuelta_at.isnot(None),
                ),
            )
            .first()
        )
        if existe_caso is not None:
            caso_inicial = caso_limpio
    if not filtros_pii and not f_desde and not f_hasta:
        abiertas_global = conteos["abierta"]
    else:
        abiertas_global = (
            db.query(Package)
            .filter(
                Package.conjunto_id == cid_disputas,
                Package.status == "disputa",
                Package.resuelta_at.is_(None),
            )
            .count()
        )
    return templates.TemplateResponse(
        request,
        "admin_disputas.html",
        {
            "user": user,
            "disputas_resumen": resumen,
            "disputas_items": disputas_items,
            "disputas_total": total,
            "pager_disputas": pager_disputas,
            "f_estado": f_estado,
            "f_q": f_q,
            "f_torre": f_torre,
            "f_apto": f_apto,
            "f_desde": f_desde,
            "f_hasta": f_hasta,
            "f_orden": f_orden,
            "f_dias": f_dias,
            "dias_opciones": (7, 30, 90),
            "urls_estado": urls_estado,
            "urls_dias": urls_dias,
            "filtros_avanzados": filtros_avanzados,
            "tiene_filtros": tiene_filtros,
            "caso_inicial": caso_inicial,
            "tabs": _nav_con_disputas(
                db,
                user,
                "disputas",
                abiertas=abiertas_global,
            ),
        },
    )


@router.get("/admin/paquetes/csv", response_class=HTMLResponse)
def admin_paquetes_csv_page(
    request: Request,
    user: User = Depends(require_page("admin")),
    db: Session = Depends(get_db),
):
    """Importación de paquetes recibidos en un CSV durante una caída (#244)."""
    cfg = configuracion_ubicacion(user)
    idioma = i18n.idioma_de_request(request)
    return templates.TemplateResponse(
        request,
        "admin_paquetes_csv.html",
        {
            "user": user,
            "cfg": cfg,
            "max_bytes": CSV_MAX_BYTES,
            "max_filas": CSV_MAX_FILAS,
            "max_mb": CSV_MAX_MB,
            "wiki_paquetes_slug": _slug_wiki_paquetes(idioma),
            "url_csv_preview": "/api/admin/paquetes/csv/preview",
            "url_csv_importar": "/api/admin/paquetes/csv/importar",
            "tabs": _nav_con_disputas(db, user, "paquetes-csv"),
        },
    )


@router.get("/admin/paquetes/plantilla.csv")
def descargar_plantilla_paquetes_csv(
    user: User = Depends(require_page("admin")),
):
    """Plantilla CSV descargable desde la pantalla de importación."""
    return Response(
        # BOM UTF-8 para que Excel reconozca la codificación al guardar la plantilla.
        content=("\ufeff" + PLANTILLA_ENCABEZADO + "\n").encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="plantilla_paquetes_contingencia.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/cuenta", response_class=HTMLResponse)
def cuenta_page(
    request: Request,
    user: User = Depends(
        require_page(
            "admin",
            "guarda",
            "residente",
            ROLE_SUPERADMIN,
            permitir_vencida=True,
            permitir_sin_conjunto=True,
        )
    ),
    db: Session = Depends(get_db),
):
    """Mi cuenta: celular propio y cambio de clave, para todos los roles."""
    formato = formato_efectivo(user)
    return templates.TemplateResponse(
        request,
        "cuenta.html",
        {
            "user": user,
            "tabs": _nav_con_disputas(db, user),
            "formato_codigo_efectivo": formato,
            "formato_codigo_legible": (
                i18n.t("cuenta.qr") if formato == "qr" else i18n.t("cuenta.codigo_barras")
            ),
            "formato_editable": es_admin_conjunto(user) and conjunto_activo_id(user) is not None,
        },
    )


# --- Soporte -----------------------------------------------------------------


@router.get("/soporte", response_class=HTMLResponse)
def soporte_page(
    request: Request,
    user: User = Depends(require_page(permitir_sin_conjunto=True)),
    db: Session = Depends(get_db),
):
    """Reportar un error o una sugerencia: cualquier cuenta autenticada."""
    return templates.TemplateResponse(
        request,
        "soporte.html",
        {
            "user": user,
            "tabs": _nav_con_disputas(db, user),
            "ocultar_menu_flotante": True,
        },
    )


@router.get("/admin/soporte", response_class=HTMLResponse)
def admin_soporte_page(
    request: Request,
    user: User = Depends(require_page("admin", ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Reportes del conjunto y estado de su publicación en GitHub."""
    # Administración y superadministración tienen una pestaña que apunta aquí:
    # "soporte-admin" para admin/org_admin y "soporte" para superadmin.
    activa = "soporte-admin" if es_admin_conjunto(user) else "soporte"
    return templates.TemplateResponse(
        request,
        "admin_soporte.html",
        {
            "user": user,
            "tabs": _nav_con_disputas(db, user, activa),
            "ocultar_asistente": True,
        },
    )


# --- Admin · Cuentas ---------------------------------------------------------


@router.get("/admin/cuentas", response_class=HTMLResponse)
def admin_cuentas_page(
    request: Request,
    user: User = Depends(require_page("admin")),
    q: str = "",
    rol: str = "",
    estado: str = "",
    pagina: str = "1",
    db: Session = Depends(get_db),
):
    cfg = configuracion_ubicacion(user)
    cid_cuentas = exigir_conjunto(user)
    query = (
        db.query(User)
        .options(joinedload(User.conjunto))
        .filter(User.conjunto_id == cid_cuentas)
    )
    if rol in ROLES:
        query = query.filter(User.role == rol)
    if estado == "activa":
        query = query.filter(User.active.is_(True))
    elif estado == "inactiva":
        query = query.filter(User.active.is_(False))
    todos = query.all()
    texto = q.strip()[:60]
    tokens, usar_etiqueta = preparar_consulta(cfg, texto)
    if texto:
        if len(texto) < MIN_LARGO_BUSQUEDA or not tokens:
            todos = []
        else:
            todos = [
                u
                for u in todos
                if coincide(
                    normalizar_campos(
                        campos_busqueda(
                            cfg,
                            u.tower,
                            u.apartment,
                            extra=[
                                u.username,
                                u.nombres,
                                u.apellidos,
                                u.celular,
                                u.email,
                            ],
                            usar_etiqueta=usar_etiqueta,
                        )
                    ),
                    tokens,
                )
            ]
    todos.sort(
        key=lambda u: (u.role or "", pii.normalizar_busqueda(u.username))
    )
    users, u_pag, total, u_pags = paginar_lista_total(todos, _pagina(pagina), 50)
    ids = [u.id for u in users]
    invitaciones = (
        {i.user_id: i for i in db.query(Invitation).filter(Invitation.user_id.in_(ids)).all()}
        if ids
        else {}
    )
    return templates.TemplateResponse(
        request,
        "admin_cuentas.html",
        {
            "user": user,
            "users": users,
            "invitaciones": invitaciones,
            "ahora": utcnow(),
            "f_q": q,
            "f_rol": rol,
            "f_estado": estado,
            "total": total,
            "pager_u": pager(
                u_pag,
                u_pag > 1,
                u_pag < u_pags,
                "/admin/cuentas",
                {"q": q, "rol": rol, "estado": estado},
                "pagina",
                total_paginas=u_pags,
                total_items=total,
                ancla="cuentas",
            ),
            "tabs": _nav_con_disputas(db, user, "cuentas"),
        },
    )


# --- Admin · Historial (unificado, con filtros adaptables) --------------------

SECCIONES_HISTORIAL = ("ingresos", "paquetes", "piscina")
SECCIONES_HISTORIAL_DEFAULT = ("ingresos", "paquetes")


def _secciones_historial(tipo: str) -> tuple[str, ...]:
    """Normaliza el filtro de secciones de `/admin/historial`.

    Acepta la lista separada por comas y el alias histórico `ambos`. Descarta valores
    desconocidos, deduplica, ordena según `SECCIONES_HISTORIAL` y cae al valor por
    defecto si no queda ninguna sección válida.
    """
    tokens: set[str] = set()
    for bruto in (tipo or "").split(","):
        token = bruto.strip().lower()
        if token == "ambos":
            tokens.update(("ingresos", "paquetes"))
        elif token in SECCIONES_HISTORIAL:
            tokens.add(token)
    seleccion = tuple(s for s in SECCIONES_HISTORIAL if s in tokens)
    return seleccion or SECCIONES_HISTORIAL_DEFAULT


def _url_historial(
    secciones: tuple[str, ...],
    *,
    fecha: str = "",
    estado: str = "",
    tercero: str = "",
    q: str = "",
    torre: str = "",
    apto: str = "",
    usa_torre: bool = False,
) -> str:
    """URL de `/admin/historial` con la selección de secciones y los filtros dados."""
    parametros = {"tipo": ",".join(secciones)}
    if fecha:
        parametros["fecha"] = fecha
    if estado:
        parametros["estado"] = estado
    if tercero:
        parametros["tercero"] = tercero
    if q:
        parametros["q"] = q
    if usa_torre and torre:
        parametros["torre"] = torre
    if apto:
        parametros["apto"] = apto
    return "/admin/historial?" + urlencode(parametros)


@router.get("/admin/historial", response_class=HTMLResponse)
def admin_historial_page(
    request: Request,
    user: User = Depends(require_page("admin")),
    tipo: str = "",
    fecha: str = "",
    estado: str = "",
    tercero: str = "",
    q: str = "",
    torre: str = "",
    apto: str = "",
    pagina_v: str = "1",
    pagina_p: str = "1",
    pagina_ed: str = "1",
    pagina_s: str = "1",
    error: str | None = None,
    db: Session = Depends(get_db),
):
    error = "exportacion_prueba" if error == "exportacion_prueba" else None
    zona = _zona_de_usuario(user)
    seleccion = _secciones_historial(tipo)
    tipo = ",".join(seleccion)
    sel_ingresos = "ingresos" in seleccion
    sel_paquetes = "paquetes" in seleccion
    sel_piscina = "piscina" in seleccion
    cfg = configuracion_ubicacion(user)
    q = q.strip()[:60]
    paginas_hist = {
        "pagina_v": _pagina(pagina_v),
        "pagina_p": _pagina(pagina_p),
        "pagina_s": _pagina(pagina_s),
        "pagina_ed": _pagina(pagina_ed),
    }
    q_corta = bool(q) and len(q) < MIN_LARGO_BUSQUEDA
    tokens_q, usar_etiqueta_q = (
        preparar_consulta(cfg, q) if q and not q_corta else ([], True)
    )
    torre = torre.strip()[:10]
    apto = apto.strip()[:10]
    if not cfg["usa_torre"]:
        torre = ""  # el filtro de torre no existe cuando el conjunto no usa torre
    estado = estado.strip()
    if estado not in ESTADOS_VISITA_FILTRO and estado not in PACKAGE_STATUS:
        estado = ""
    es_estado_visita = estado in ESTADOS_VISITA_FILTRO
    es_estado_paquete = estado in PACKAGE_STATUS
    estado_otro_dominio = (es_estado_visita and not sel_ingresos) or (
        es_estado_paquete and not sel_paquetes
    )

    # un estado pertenece a un solo dominio: solo ese dominio aplica el filtro y las
    # demás secciones seleccionadas se ocultan con aviso, nunca en silencio
    if es_estado_visita:
        ver_ingresos = sel_ingresos
        ver_paquetes = False
        ver_piscina = False
    elif es_estado_paquete:
        ver_ingresos = False
        ver_paquetes = sel_paquetes
        ver_piscina = False
    else:
        ver_ingresos = sel_ingresos
        ver_paquetes = sel_paquetes
        ver_piscina = sel_piscina
    if not sel_paquetes:
        tercero = ""  # sin paquetes seleccionados el filtro no aplica ni debe viajar

    etiquetas_seccion = {s: i18n.t(f"historial.tab_{s}") for s in SECCIONES_HISTORIAL}

    def _url_seccion(nuevas: tuple[str, ...], *, con_estado: bool = True) -> str:
        return _url_historial(
            nuevas,
            fecha=fecha,
            estado=estado if con_estado else "",
            tercero=tercero,
            q=q,
            torre=torre,
            apto=apto,
            usa_torre=cfg["usa_torre"],
        )

    pills_secciones = []
    for sec in SECCIONES_HISTORIAL:
        activa = sec in seleccion
        if activa and len(seleccion) == 1:
            href = None
        elif activa:
            href = _url_seccion(tuple(s for s in seleccion if s != sec))
        else:
            href = _url_seccion(
                tuple(s for s in SECCIONES_HISTORIAL if s in seleccion or s == sec)
            )
        pills_secciones.append(
            {
                "clave": sec,
                "etiqueta": etiquetas_seccion[sec],
                "activa": activa,
                "href": href,
            }
        )

    visibles = {
        "ingresos": ver_ingresos,
        "paquetes": ver_paquetes,
        "piscina": ver_piscina,
    }
    ocultas_por_estado = (
        [etiquetas_seccion[s] for s in seleccion if not visibles[s]] if estado else []
    )
    aviso_estado = None
    if ocultas_por_estado:
        dominio_estado = "ingresos" if es_estado_visita else "paquetes"
        aviso_estado = {
            "estado": etiqueta_estado(estado),
            "dominio": etiquetas_seccion[dominio_estado],
            "ocultas": ", ".join(ocultas_por_estado),
            "otro_dominio": estado_otro_dominio,
            "href_quitar": _url_seccion(seleccion, con_estado=False),
        }
    url_limpiar = (
        "/admin/historial"
        if seleccion == SECCIONES_HISTORIAL_DEFAULT
        else _url_historial(seleccion)
    )

    fecha_dia = None
    if fecha:
        try:
            fecha_dia = datetime.strptime(fecha, "%Y-%m-%d").date()
        except ValueError:
            fecha_dia = None

    cid_hist = exigir_conjunto(user)
    visits = []
    pager_ingresos = pager(1, False, False, "/admin/historial", {}, "pagina_v")
    if ver_ingresos:
        query = db.query(Visit).filter(Visit.conjunto_id == cid_hist).order_by(Visit.id.desc())
        if es_estado_visita:
            query = filtro_estado_visita(query, estado)
        if fecha_dia:
            start_utc, end_utc = day_window_utc(fecha_dia, zona)
            if estado == "vencida":
                query = query.filter(
                    Visit.expires_at >= start_utc,
                    Visit.expires_at <= end_utc,
                )
            else:
                query = query.filter(Visit.entry_at.isnot(None), Visit.entry_at >= start_utc, Visit.entry_at <= end_utc)
        filtrar = bool(q or (cfg["usa_torre"] and torre.strip()) or apto)
        if filtrar:
            if q and (q_corta or not tokens_q):
                candidatas = []
            else:
                candidatas = query.all()
                if q:
                    candidatas = [
                        v
                        for v in candidatas
                        if coincide(
                            normalizar_campos(
                                campos_busqueda(
                                    cfg,
                                    v.tower,
                                    v.apartment,
                                    extra=[v.visitor_name, v.subject],
                                    usar_etiqueta=usar_etiqueta_q,
                                )
                            ),
                            tokens_q,
                        )
                    ]
            if cfg["usa_torre"] and torre.strip():
                candidatas = [
                    v for v in candidatas if (v.tower or "").strip().upper() == torre.strip().upper()
                ]
            if apto:
                candidatas = [
                    v
                    for v in candidatas
                    if (v.apartment or "").upper() == apto.upper()
                ]
            visits, v_pag, v_total, v_pags = paginar_lista_total(
                candidatas, _pagina(pagina_v), 50
            )
        else:
            visits, v_pag, v_total, v_pags = paginar_query_total(
                query, _pagina(pagina_v), 50
            )
        params_ingresos = {
            "tipo": tipo,
            "fecha": fecha,
            "estado": estado,
            "q": q,
            "apto": apto,
            **{
                clave: valor
                for clave, valor in paginas_hist.items()
                if clave != "pagina_v" and valor > 1
            },
        }
        if cfg["usa_torre"]:
            params_ingresos["torre"] = torre
        pager_ingresos = pager(
            v_pag,
            v_pag > 1,
            v_pag < v_pags,
            "/admin/historial",
            params_ingresos,
            "pagina_v",
            total_paginas=v_pags,
            total_items=v_total,
            ancla="historial-ingresos-titulo",
        )

    pkgs = []
    pager_paquetes = pager(1, False, False, "/admin/historial", {}, "pagina_p")
    if ver_paquetes:
        query = db.query(Package).filter(Package.conjunto_id == cid_hist).order_by(Package.id.desc())
        if fecha_dia:
            start_utc, end_utc = day_window_utc(fecha_dia, zona)
            query = query.filter(Package.created_at >= start_utc, Package.created_at <= end_utc)
        if estado and estado in PACKAGE_STATUS:
            query = query.filter(Package.status == estado)
        if tercero == "1":
            query = query.filter(Package.tercero.is_(True))
        filtrar = bool(q or (cfg["usa_torre"] and torre.strip()) or apto)
        if filtrar:
            if q and (q_corta or not tokens_q):
                candidatos = []
            else:
                candidatos = query.all()
                if q:
                    candidatos = [
                        p
                        for p in candidatos
                        if coincide(
                            normalizar_campos(
                                campos_busqueda(
                                    cfg,
                                    p.tower,
                                    p.apartment,
                                    extra=[
                                        p.nombre_tercero,
                                        p.description,
                                        p.short_code,
                                        p.numero_guia,
                                    ],
                                    usar_etiqueta=usar_etiqueta_q,
                                )
                            ),
                            tokens_q,
                        )
                    ]
            if cfg["usa_torre"] and torre.strip():
                candidatos = [
                    p for p in candidatos if (p.tower or "").strip().upper() == torre.strip().upper()
                ]
            if apto:
                candidatos = [
                    p
                    for p in candidatos
                    if (p.apartment or "").upper() == apto.upper()
                ]
            pkgs, p_pag, p_total, p_pags = paginar_lista_total(
                candidatos, _pagina(pagina_p), 50
            )
        else:
            pkgs, p_pag, p_total, p_pags = paginar_query_total(
                query, _pagina(pagina_p), 50
            )
        params_paquetes = {
            "tipo": tipo,
            "fecha": fecha,
            "estado": estado,
            "tercero": tercero,
            "q": q,
            "apto": apto,
            **{
                clave: valor
                for clave, valor in paginas_hist.items()
                if clave != "pagina_p" and valor > 1
            },
        }
        if cfg["usa_torre"]:
            params_paquetes["torre"] = torre
        pager_paquetes = pager(
            p_pag,
            p_pag > 1,
            p_pag < p_pags,
            "/admin/historial",
            params_paquetes,
            "pagina_p",
            total_paginas=p_pags,
            total_items=p_total,
            ancla="historial-paquetes-titulo",
        )

    paquetes_hist = paquetes_con_nombres(db, pkgs, cid_hist, historial=True) if pkgs else []
    fotos_documento = fotos_documento_presentes(
        db, "visita", [v.uuid for v in visits], cid_hist
    )
    uids = {v.uuid for v in visits} | {i["p"].uuid for i in paquetes_hist}
    editados = editados_en(db, uids, cid_hist)
    editables = {v.uuid for v in visits if visita_editable(v)}

    filas_piscina = []
    pager_piscina = pager(1, False, False, "/admin/historial", {}, "pagina_s")
    if ver_piscina:
        query = db.query(PoolAccess).filter(PoolAccess.conjunto_id == cid_hist).order_by(PoolAccess.id.desc())
        if fecha_dia:
            start_utc, end_utc = day_window_utc(fecha_dia, zona)
            query = query.filter(PoolAccess.entry_at >= start_utc, PoolAccess.entry_at <= end_utc)
        filtrar = bool(q or (cfg["usa_torre"] and torre.strip()) or apto)
        if filtrar:
            if q and (q_corta or not tokens_q):
                candidatas = []
            else:
                candidatas = query.all()
                ids_res = {f.resident_id for f in candidatas if f.resident_id}
                residentes = _usuarios_por_ids(db, ids_res, cid_hist) if ids_res else {}
                if cfg["usa_torre"] and torre.strip():
                    candidatas = [
                        f for f in candidatas if (f.tower or "").strip().upper() == torre.strip().upper()
                    ]
                if apto:
                    candidatas = [
                        f
                        for f in candidatas
                        if (f.apartment or "").upper() == apto.upper()
                    ]
                if q:
                    def _fila_coincide(f):
                        residente = residentes.get(f.resident_id)
                        extra = [f.menor_nombre, f.invitado_nombre]
                        if residente is not None:
                            extra.extend(
                                [
                                    residente.nombres,
                                    residente.apellidos,
                                    residente.username,
                                ]
                            )
                        campos = campos_busqueda(
                            cfg,
                            f.tower,
                            f.apartment,
                            extra=extra,
                            usar_etiqueta=usar_etiqueta_q,
                        )
                        return coincide(normalizar_campos(campos), tokens_q)

                    candidatas = [f for f in candidatas if _fila_coincide(f)]
            filas_piscina, s_pag, s_total, s_pags = paginar_lista_total(
                candidatas, _pagina(pagina_s), 50
            )
        else:
            filas_piscina, s_pag, s_total, s_pags = paginar_query_total(
                query, _pagina(pagina_s), 50
            )
        params_piscina = {
            "tipo": tipo,
            "fecha": fecha,
            "estado": estado,
            "q": q,
            "apto": apto,
            **{
                clave: valor
                for clave, valor in paginas_hist.items()
                if clave != "pagina_s" and valor > 1
            },
        }
        if cfg["usa_torre"]:
            params_piscina["torre"] = torre
        pager_piscina = pager(
            s_pag,
            s_pag > 1,
            s_pag < s_pags,
            "/admin/historial",
            params_piscina,
            "pagina_s",
            total_paginas=s_pags,
            total_items=s_total,
            ancla="historial-piscina-titulo",
        )

    # Control de ediciones: qué cambió, quién y cuándo
    logs, ed_pag, ed_total, ed_pags = paginar_query_total(
        db.query(EditLog)
        .options(joinedload(EditLog.editor))
        .filter(EditLog.conjunto_id == cid_hist)
        .order_by(EditLog.id.desc()),
        _pagina(pagina_ed),
        25,
    )
    params_ed = {
        "tipo": tipo,
        "fecha": fecha,
        "estado": estado,
        "tercero": tercero,
        "q": q,
        "apto": apto,
        **{
            clave: valor
            for clave, valor in paginas_hist.items()
            if clave != "pagina_ed" and valor > 1
        },
    }
    if cfg["usa_torre"]:
        params_ed["torre"] = torre
    pager_ed = pager(
        ed_pag,
        ed_pag > 1,
        ed_pag < ed_pags,
        "/admin/historial",
        params_ed,
        "pagina_ed",
        total_paginas=ed_pags,
        total_items=ed_total,
        ancla="historial-ediciones-titulo",
    )
    l_uuids = {l.entity_uuid for l in logs}
    v_map = (
        {
            v.uuid: v.visitor_name
            for v in db.query(Visit).filter(Visit.conjunto_id == cid_hist, Visit.uuid.in_(l_uuids))
        }
        if l_uuids
        else {}
    )
    pkgs_map = (
        {
            p.uuid: p
            for p in db.query(Package).filter(Package.conjunto_id == cid_hist, Package.uuid.in_(l_uuids))
        }
        if l_uuids
        else {}
    )
    uid_residentes = {p.resident_id for p in pkgs_map.values() if not p.tercero and p.resident_id}
    res_map = (
        {
            u.id: u.nombre_completo
            for u in db.query(User).filter(User.conjunto_id == cid_hist, User.id.in_(uid_residentes))
        }
        if uid_residentes
        else {}
    )
    cuentas_map = (
        {
            u.username: u.nombre_completo
            for u in db.query(User).filter(User.conjunto_id == cid_hist, User.username.in_(l_uuids))
        }
        if l_uuids
        else {}
    )
    # Las ediciones del propio conjunto (código, nombre, estado) las hace la
    # plataforma; el admin las ve etiquetadas con el nombre del conjunto.
    ids_conjunto = {
        int(log.entity_uuid)
        for log in logs
        if log.entity_type == "conjunto" and log.entity_uuid.isdigit()
    }
    conjuntos_map = (
        {c.id: c.name for c in db.query(Conjunto).filter(Conjunto.id.in_(ids_conjunto))} if ids_conjunto else {}
    )

    def _etiqueta_paquete(p: Package) -> str:
        if p.tercero:
            nombre = p.nombre_tercero or i18n.t("historial.sin_nombre_etiqueta")
            sufijo = i18n.t("paquetes.no_registrado")
        else:
            nombre = res_map.get(p.resident_id) or i18n.t("historial.residente_sin_asignar")
            sufijo = (
                i18n.t("historial.codigo_sufijo", codigo=p.short_code)
                if p.short_code
                else i18n.t("historial.sin_codigo")
            )
        return i18n.t("historial.etiqueta_paquete", nombre=nombre, sufijo=sufijo)

    def _etiqueta_log(l: EditLog) -> str:
        if l.entity_type == "csv":
            return i18n.t(
                "historial.etiqueta_importacion_csv", referencia=l.entity_uuid or "—"
            )
        if l.entity_type == "usuario":
            return i18n.t(
                "historial.etiqueta_cuenta",
                usuario=l.entity_uuid,
                nombre=cuentas_map.get(l.entity_uuid, "?"),
            )
        if l.entity_type == "conjunto":
            try:
                cid = int(l.entity_uuid)
            except (TypeError, ValueError):
                return i18n.t("historial.conjunto")
            etiqueta = conjuntos_map.get(cid)
            return (
                f"{i18n.t('historial.conjunto')} {etiqueta}"
                if etiqueta
                else i18n.t("historial.etiqueta_conjunto_id", id=cid)
            )
        if l.entity_uuid in v_map:
            return i18n.t("historial.etiqueta_visita", nombre=v_map[l.entity_uuid])
        if l.entity_uuid in pkgs_map:
            return _etiqueta_paquete(pkgs_map[l.entity_uuid])
        return "—"

    labels = {l.entity_uuid: _etiqueta_log(l) for l in logs}

    return templates.TemplateResponse(
        request,
        "admin_historial.html",
        {
            "user": user,
            "prueba_aviso": _prueba_aviso(db, user),
            "exportacion_prueba": _suscripcion_en_prueba(db, cid_hist),
            "error": error,
            "tipo": tipo,
            "pills_secciones": pills_secciones,
            "aviso_estado": aviso_estado,
            "url_limpiar": url_limpiar,
            "sel_ingresos": sel_ingresos,
            "sel_paquetes": sel_paquetes,
            "sel_piscina": sel_piscina,
            "estado_otro_dominio": estado_otro_dominio,
            "ver_ingresos": ver_ingresos,
            "ver_paquetes": ver_paquetes,
            "visits": visits,
            "editables": editables,
            "fotos_documento": fotos_documento,
            "names": name_map(db, visits, cid_hist) if visits else {},
            "paquetes_hist": paquetes_hist,
            "pager_ingresos": pager_ingresos,
            "pager_paquetes": pager_paquetes,
            "ver_piscina": ver_piscina,
            "filas_piscina": filas_piscina,
            "etiquetas_piscina": (
                etiquetas_piscina(db, filas_piscina, cid_hist, historial=True)
                if filas_piscina
                else {}
            ),
            "pager_piscina": pager_piscina,
            "editados": editados,
            "logs": logs,
            "labels": labels,
            "pager_ed": pager_ed,
            "f_fecha": fecha,
            "f_estado": estado,
            "f_tercero": tercero,
            "f_q": q,
            "f_torre": torre,
            "f_apto": apto,
            "tabs": _nav_con_disputas(db, user, "historial"),
        },
    )


@router.get("/admin/exportar")
def exportar_visitas(
    user: User = Depends(require_page("admin")),
    ingresos: str = "",
    paquetes: str = "",
    piscina: str = "",
    tercero: str = "",
    desde: str = "",
    hasta: str = "",
    db: Session = Depends(get_db),
):
    cid_exp = exigir_conjunto(user)
    if _suscripcion_en_prueba(db, cid_exp):
        return RedirectResponse(
            "/admin/historial?error=exportacion_prueba", status_code=303
        )
    quiere_ingresos = ingresos == "1"
    quiere_paquetes = paquetes == "1"
    quiere_piscina = piscina == "1"
    if not (quiere_ingresos or quiere_paquetes or quiere_piscina):
        raise HTTPException(400, i18n.t("error.elige_opcion_exportar"))

    zona = _zona_de_usuario(user)
    hoy = utcnow().replace(tzinfo=timezone.utc).astimezone(zona).date()
    try:
        d1 = datetime.strptime(desde, "%Y-%m-%d").date() if desde else hoy - timedelta(days=30)
    except ValueError:
        d1 = hoy - timedelta(days=30)
    try:
        d2 = datetime.strptime(hasta, "%Y-%m-%d").date() if hasta else hoy
    except ValueError:
        d2 = hoy
    if d1 > d2:
        d1, d2 = d2, d1
    start_utc, end_utc = day_window_utc(d1, zona)[0], day_window_utc(d2, zona)[1]

    cfg = configuracion_ubicacion(user)
    wb = openpyxl.Workbook()
    hoja_base = wb.active
    if not quiere_ingresos:
        wb.remove(hoja_base)  # sin hoja "Sheet" huérfana cuando se exporta solo paquetes
    if quiere_ingresos:
        visits = (
            db.query(Visit)
            .filter(
                Visit.conjunto_id == cid_exp,
                Visit.entry_at.isnot(None),
                Visit.entry_at >= start_utc,
                Visit.entry_at <= end_utc,
            )
            .order_by(Visit.entry_at)
            .all()
        )
        names = name_map(db, visits, cid_exp)
        hoja_base.title = i18n.t("export.hoja_ingresos")
        hoja_base.append(
            [
                i18n.t("export.fecha_entrada"), i18n.t("export.hora_entrada"),
                i18n.t("export.visitante"), i18n.t("export.identificacion"),
                i18n.t("export.celular"), i18n.t("export.rol"),
                i18n.t("export.asunto"), cfg["etiqueta_torre"],
                cfg["etiqueta_apartamento"], i18n.t("export.autorizo"),
                i18n.t("export.estado"), i18n.t("export.hora_salida"),
                i18n.t("export.duracion"), i18n.t("export.registro"),
                i18n.t("export.entrada_manual"), i18n.t("export.tipo_documento"),
                i18n.t("export.metodo_identificacion"),
            ]
        )
        ahora_export = utcnow()
        for v in visits:
            entrada = v.entry_at.replace(tzinfo=timezone.utc).astimezone(zona)
            salida = v.exit_at.replace(tzinfo=timezone.utc).astimezone(zona) if v.exit_at else None
            dur = format_duration(v.exit_at - v.entry_at) if v.exit_at and v.entry_at else ""
            _append_fila(
                hoja_base,
                [
                    entrada.strftime("%d/%m/%Y"),
                    entrada.strftime("%H:%M"),
                    v.visitor_name,
                    v.id_number or "",
                    v.visitor_celular or "",
                    etiqueta_rol_visitante(v.visitor_role, v.visitor_role_otro),
                    v.subject,
                    v.tower,
                    v.apartment,
                    names.get(v.resident_id, ""),
                    etiqueta_estado(
                        estado_efectivo_visita(v.status, v.expires_at, ahora_export),
                        vacio="",
                    ),
                    salida.strftime("%H:%M") if salida else "",
                    dur,
                    names.get(v.entry_guard_id, ""),
                    i18n.t("export.si") if v.manual else i18n.t("export.no"),
                    nombre_tipo(v.id_tipo) if v.id_number else "",
                    etiqueta_metodo(v.id_metodo),
                ]
            )

    if quiere_paquetes:
        query_pkgs = db.query(Package).filter(
            Package.conjunto_id == cid_exp,
            Package.created_at >= start_utc,
            Package.created_at <= end_utc,
        )
        if tercero == "1":
            query_pkgs = query_pkgs.filter(Package.tercero.is_(True))
        pkgs = query_pkgs.order_by(Package.created_at).all()
        ids_pkg = {p.resident_id for p in pkgs} | {p.delivered_by for p in pkgs if p.delivered_by}
        usuarios_pkg = _usuarios_en_lotes(db, ids_pkg, cid_exp)
        _hoja_paquetes(
            wb,
            pkgs,
            usuarios_pkg,
            db=db,
            conjunto_id=cid_exp,
            zona=zona,
            config=cfg,
            documento=_perfil_de_usuario(user).documento_principal,
        )

    if quiere_piscina:
        filas = (
            db.query(PoolAccess)
            .filter(
                PoolAccess.conjunto_id == cid_exp,
                PoolAccess.entry_at >= start_utc,
                PoolAccess.entry_at <= end_utc,
            )
            .order_by(PoolAccess.entry_at)
            .all()
        )
        et = etiquetas_piscina(db, filas, cid_exp, historial=True)
        ids_reg = {f.entry_guard_id for f in filas if f.entry_guard_id}
        guardias = {
            uid: u.nombre_completo
            for uid, u in _usuarios_en_lotes(db, ids_reg, cid_exp).items()
        }
        ws = wb.create_sheet(i18n.t("export.hoja_piscina"))
        ws.append(
            [
                i18n.t("export.fecha"), i18n.t("export.persona"), i18n.t("export.tipo"),
                i18n.t("export.vinculo"), i18n.t("export.residencia"), i18n.t("export.entrada"),
                i18n.t("export.salida"), i18n.t("export.duracion"), i18n.t("export.registro"),
            ]
        )
        for f in filas:
            entrada = f.entry_at.replace(tzinfo=timezone.utc).astimezone(zona) if f.entry_at else None
            salida = f.exit_at.replace(tzinfo=timezone.utc).astimezone(zona) if f.exit_at else None
            _append_fila(
                ws,
                [
                    entrada.strftime("%d/%m/%Y") if entrada else "",
                    et.get(f.id, {}).get("persona", ""),
                    TIPO_LABEL.get(f.persona_tipo, f.persona_tipo),
                    et.get(f.id, {}).get("vinculo", ""),
                    et.get(f.id, {}).get("destino", ""),
                    entrada.strftime("%H:%M") if entrada else "",
                    salida.strftime("%H:%M") if salida else "",
                    format_duration(salida - entrada) if salida and entrada else "",
                    guardias.get(f.entry_guard_id, ""),
                ]
            )

    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="vie_{d1.isoformat()}_{d2.isoformat()}.xlsx"'},
    )


def _append_fila(ws, valores) -> None:
    """Escribe una fila y marca todo texto como tal: openpyxl convierte en
    fórmula cualquier cadena que empiece por '=' y Excel evalúa +, - y @."""
    ws.append(valores)
    for celda in ws[ws.max_row]:
        if isinstance(celda.value, str):
            celda.data_type = "s"


def _hoja_paquetes(
    wb, pkgs, usuarios, db=None, conjunto_id=None, zona=None, config=None, documento=None
):
    """Hoja Paquetes con las etiquetas del conjunto y su zona horaria efectiva.

    `config` debe venir de la configuración efectiva del conjunto, o `db` y
    `conjunto_id` juntos para resolverla e incluir los cotejos de documentos.
    `zona` es la zona horaria efectiva del conjunto; una zona explícita tiene
    prioridad, si no se pasa y hay `db`/`conjunto_id` se resuelve desde el
    conjunto y, sin contexto, se usa la de Colombia.
    `config` puede venir explícito; si falta se resuelve con el conjunto.
    """
    if (db is None) != (conjunto_id is None):
        raise ValueError("_hoja_paquetes necesita db y conjunto_id juntos")
    conjunto = None
    if (config is None or zona is None) and db is not None and conjunto_id is not None:
        conjunto = db.get(Conjunto, conjunto_id)
        if conjunto is None:
            raise ValueError("_hoja_paquetes no encontró el conjunto de la exportación")
        if config is None:
            config = configuracion_ubicacion(conjunto)
    if config is None:
        raise ValueError("_hoja_paquetes necesita config o db y conjunto_id")
    if zona is None:
        zona = zona_horaria_efectiva(conjunto) if conjunto is not None else BOGOTA
    cfg = config
    encabezado_documento = i18n.t("export.cedula")
    if documento:
        texto_documento = str(documento).strip()
        if texto_documento:
            encabezado_documento = texto_documento[:1].upper() + texto_documento[1:]
    ws = wb.create_sheet(i18n.t("export.hoja_paquetes"))
    ws.append(
        [
            i18n.t("export.fecha_registro"), i18n.t("export.destinatario"),
            encabezado_documento, i18n.t("export.celular"), cfg["etiqueta_torre"],
            cfg["etiqueta_apartamento"], i18n.t("export.numero_guia"),
            i18n.t("export.descripcion"), i18n.t("export.estado"),
            i18n.t("export.entregado"), i18n.t("export.confirmado"),
            i18n.t("export.entrego"), i18n.t("export.metodo"),
            i18n.t("export.tipo_documento"), i18n.t("export.metodo_identificacion"),
            i18n.t("export.verificacion_documento"), i18n.t("export.verificada_el"),
            i18n.t("export.verificada_por"), i18n.t("export.formato_verificado"),
            i18n.t("export.numero_verificaciones"),
        ]
    )
    verificaciones: dict[int, PackageDocumentCheck] = {}
    conteo_verif: dict[int, int] = {}
    usuarios_hoja = usuarios
    if db is not None and pkgs and conjunto_id is not None:
        verificaciones, conteo_verif = obtener_ultimas_verificaciones(
            db, list(pkgs), conjunto_id
        )
        ids_verif = {c.verifier_id for c in verificaciones.values() if c.verifier_id}
        if ids_verif:
            usuarios_hoja = {
                **usuarios,
                **_usuarios_en_lotes(db, ids_verif, conjunto_id),
            }
    for p in pkgs:
        ultima = verificaciones.get(p.id)
        creado = p.created_at.replace(tzinfo=timezone.utc).astimezone(zona) if p.created_at else None
        entregado = p.delivered_at.replace(tzinfo=timezone.utc).astimezone(zona) if p.delivered_at else None
        confirmado = p.confirmed_at.replace(tzinfo=timezone.utc).astimezone(zona) if p.confirmed_at else None
        if p.tercero:
            destinatario = (p.nombre_tercero or "") + " " + i18n.t("export.no_registrado")
            celular = p.tercero_celular or ""
            torre, apto = p.tower or "", p.apartment or ""
        else:
            residente = usuarios_hoja.get(p.resident_id)
            destinatario = residente.nombre_completo if residente else ""
            celular = residente.celular if residente else ""
            torre = residente.tower if residente else ""
            apto = residente.apartment if residente else ""
        cedula = p.cedula_tercero or ""
        if p.delivered_at:
            metodo_entrega = {
                "qr": i18n.t("export.metodo_qr"),
                "codigo": i18n.t("export.metodo_codigo"),
                "busqueda": i18n.t("export.metodo_busqueda"),
            }.get(
                p.metodo_entrega,
                i18n.t("export.sin_metodo")
                if p.metodo_entrega is None
                else i18n.t("export.metodo_no_reconocido"),
            )
        else:
            metodo_entrega = ""
        _append_fila(
            ws,
            [
                creado.strftime("%d/%m/%Y %H:%M") if creado else "",
                destinatario,
                cedula,
                celular,
                torre,
                apto,
                p.numero_guia or "",
                p.description or "",
                etiqueta_estado(p.status, vacio=""),
                entregado.strftime("%d/%m/%Y %H:%M") if entregado else "",
                confirmado.strftime("%d/%m/%Y %H:%M") if confirmado else "",
                usuarios_hoja[p.delivered_by].nombre_completo if p.delivered_by and p.delivered_by in usuarios_hoja else "",
                metodo_entrega,
                nombre_tipo(p.tipo_doc_tercero) if p.cedula_tercero else "",
                etiqueta_metodo(p.metodo_doc_tercero),
                (i18n.t("export.coincide") if ultima.coincide else i18n.t("export.no_coincide")) if ultima else "",
                (
                    ultima.created_at.replace(tzinfo=timezone.utc).astimezone(zona).strftime("%d/%m/%Y %H:%M")
                ) if ultima else "",
                (
                    usuarios_hoja[ultima.verifier_id].nombre_completo
                    if ultima and ultima.verifier_id in usuarios_hoja
                    else ""
                ),
                etiqueta_metodo(ultima.formato) if ultima else "",
                conteo_verif.get(p.id, "") if ultima else "",
            ]
        )


# --- Administración multi-conjunto (org_admin, #467) --------------------------

_RUTAS_SEGURO_CAMBIO_CONJUNTO: dict[str, str] = {
    "/admin": "/admin",
    "/admin/disputas": "/admin/disputas",
    "/admin/cuentas": "/admin/cuentas",
    "/admin/historial": "/admin/historial",
    "/admin/asistente": "/admin/asistente",
    "/admin/paquetes/csv": "/admin/paquetes/csv",
    "/admin/soporte": "/admin/soporte",
    "/suscripcion": "/suscripcion",
    "/cuenta": "/cuenta",
}


@router.get("/org/sin-conjuntos", response_class=HTMLResponse)
def org_sin_conjuntos_page(
    request: Request,
    user: User = Depends(
        require_page(
            ROLE_ORG_ADMIN, permitir_vencida=True, permitir_sin_conjunto=True
        )
    ),
    db: Session = Depends(get_db),
):
    """Vista explicativa cuando la organización del `org_admin` tiene 0 conjuntos activos."""
    if conjunto_activo_id(user) is not None:
        return RedirectResponse("/admin", status_code=303)
    return templates.TemplateResponse(
        request,
        "org_sin_conjuntos.html",
        {
            "user": user,
            "org": getattr(user, "organization", None),
            "tabs": [],
            "ocultar_asistente": True,
        },
    )


@router.post("/org/cambiar-conjunto")
def org_cambiar_conjunto(
    request: Request,
    conjunto_id: int = Form(...),
    siguiente: str = Form("/admin"),
    db: Session = Depends(get_db),
):
    """Cambia el conjunto activo en la cookie firmada de un `org_admin` (#467).

    Valida CSRF (`exigir_origen` requerido), rate limit y pertenencia estricta
    (`conjunto.organization_id == user.organization_id` y `conjunto.active`).
    Preserva `sid`/`sesion_hash` para no disparar falsos avisos de sesión única.
    """
    from fastapi.responses import JSONResponse

    exigir_origen(request, db, requerido=True)
    user = current_user_or_none(request, db)
    if user is None:
        raise HTTPException(401, "error.api.no_autenticado")
    if user.role != ROLE_ORG_ADMIN:
        raise HTTPException(403, "No autorizado")
    verificar_limite(request, f"cambiar-conjunto:{user.id}", 60, 600)
    registrar_intento(request, f"cambiar-conjunto:{user.id}")

    objetivo = (
        db.query(Conjunto)
        .filter(
            Conjunto.id == int(conjunto_id),
            Conjunto.organization_id == user.organization_id,
            Conjunto.active.is_(True),
        )
        .first()
    )
    if objetivo is None:
        raise HTTPException(404, "Conjunto no encontrado")

    ruta_limpia = (siguiente or "").strip().split("?", 1)[0].rstrip("/") or "/admin"
    destino = _RUTAS_SEGURO_CAMBIO_CONJUNTO.get(ruta_limpia, "/admin")
    pide_json = "application/json" in (request.headers.get("accept") or "").lower()
    if pide_json:
        response: Response = JSONResponse(
            {
                "ok": True,
                "redirect": destino,
                "conjunto": {
                    "id": objetivo.id,
                    "name": objetivo.name,
                    "code": objetivo.code,
                },
            }
        )
    else:
        response = RedirectResponse(destino, status_code=303)

    if not actualizar_conjunto_sesion(response, request, user, objetivo.id):
        raise HTTPException(401, "error.api.no_autenticado")
    log.info(
        "org_admin_cambio_conjunto usuario=%s org=%s conjunto=%s",
        user.username,
        user.organization_id,
        objetivo.code,
    )
    return response
