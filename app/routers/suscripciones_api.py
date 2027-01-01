"""Endpoints de suscripciones: webhook de Mercado Pago, estado público y
acciones de superadministración.

Las páginas de venta y gestión envían formularios HTML al router web; aquí
quedan las respuestas JSON que usa el sondeo del estado y el panel de
plataforma, además del webhook firmado.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app import i18n, mercadopago, origen, suscripciones, suscripciones_csv
from app.auth import require_api
from app.database import SessionLocal, get_db
from app.limitador import registrar_intento, verificar_limite
from app.models import (
    ROLE_SUPERADMIN,
    Suscripcion,
    SolicitudPagoManual,
    User,
)

log = logging.getLogger("vie")

router = APIRouter()
api_router = APIRouter(prefix="/api")


def _error_suscripcion(exc: suscripciones.SuscripcionInvalida) -> HTTPException:
    return HTTPException(
        400,
        i18n.t(exc.clave, **exc.parametros),
        headers={"X-Vie-Error": exc.clave},
    )


def _http_error(codigo: int, clave: str, **parametros) -> HTTPException:
    return HTTPException(
        codigo,
        i18n.t(clave, **parametros),
        headers={"X-Vie-Error": clave},
    )


def _sincronizar_webhook(tipo: str, data_id: str) -> tuple[int, str] | None:
    """Despacha un evento; cada operación de dominio confirma su transacción idempotente."""
    with SessionLocal() as db:
        try:
            if tipo == "subscription_preapproval":
                suscripciones.sincronizar_preapproval_por_id(db, data_id)
            elif tipo == "subscription_authorized_payment":
                suscripciones.sincronizar_cobro_autorizado_por_id(db, data_id)
            elif tipo == "payment":
                suscripciones.sincronizar_pago_por_id(db, data_id)
            else:
                log.info("mercadopago_webhook_ignorado tipo=%s", tipo)
            db.commit()
        except mercadopago.MercadoPagoNoConfigurado:
            db.rollback()
            log.warning("mercadopago_webhook_sin_configurar tipo=%s", tipo)
            return 503, "suscripcion.error.webhook_no_configurado"
        except mercadopago.MercadoPagoError as exc:
            db.rollback()
            log.warning(
                "mercadopago_webhook_error tipo=%s status=%s detalle=%s",
                tipo,
                exc.status,
                exc,
            )
            return 502, "suscripcion.error.mercadopago"
        except Exception:
            db.rollback()
            log.exception("mercadopago_webhook_error_inesperado tipo=%s", tipo)
            return 500, "suscripcion.error.webhook_interno"
    return None


@router.post("/webhooks/mercadopago")
async def webhook_mercado_pago(request: Request):
    """Recibe notificaciones de Mercado Pago y consulta el recurso real.

    La firma se valida con el secreto de la aplicación; nunca se confía en el
    cuerpo para decidir el estado. Las operaciones son idempotentes por pago.
    """
    secreto = mercadopago.webhook_secret()
    if not secreto:
        log.warning("mercadopago_webhook_sin_secreto")
        raise _http_error(503, "suscripcion.error.webhook_no_configurado")

    try:
        cuerpo = await request.json()
    except (ValueError, UnicodeDecodeError, ClientDisconnect) as exc:
        log.warning("mercadopago_webhook_cuerpo_invalido tipo=%s", type(exc).__name__)
        raise _http_error(400, "suscripcion.error.webhook_invalido") from exc
    if not isinstance(cuerpo, dict):
        log.warning("mercadopago_webhook_cuerpo_no_objeto")
        raise _http_error(400, "suscripcion.error.webhook_invalido")

    tipo = str(cuerpo.get("type") or request.query_params.get("type") or "").strip().lower()
    data_obj = cuerpo.get("data") if isinstance(cuerpo.get("data"), dict) else {}
    data_id_query = str(
        request.query_params.get("data.id") or request.query_params.get("data_id") or ""
    ).strip()
    data_id_body = str(data_obj.get("id") or "").strip()
    if data_id_query and data_id_body and data_id_query != data_id_body:
        log.warning("mercadopago_webhook_data_id_distinto tipo=%s", tipo)
        raise _http_error(400, "suscripcion.error.webhook_invalido")
    data_id = data_id_query or data_id_body

    # La firma se valida antes de consumir el cupo del webhook.
    firma_ok = mercadopago.validar_firma_webhook(
        request.headers.get("x-signature"),
        request.headers.get("x-request-id"),
        data_id or None,
        secreto,
    )
    if not firma_ok:
        log.warning("mercadopago_webhook_firma_invalida tipo=%s", tipo)
        raise _http_error(401, "suscripcion.error.firma_invalida")
    if not tipo or not data_id:
        log.warning("mercadopago_webhook_incompleto tipo=%s", tipo)
        raise _http_error(400, "suscripcion.error.webhook_invalido")
    verificar_limite(request, "webhook-mercadopago", 600, 600)
    registrar_intento(request, "webhook-mercadopago")
    resultado = await run_in_threadpool(_sincronizar_webhook, tipo, data_id)
    if resultado is not None:
        codigo, clave = resultado
        raise _http_error(codigo, clave)
    return {"ok": True}


@api_router.get("/suscripcion/estado/{token}")
def estado_publico_suscripcion(
    request: Request,
    token: str,
    db: Session = Depends(get_db),
):
    """Estado mínimo para el sondeo de la página pública; sin datos personales."""
    verificar_limite(request, "suscripcion-estado-api", 120, 600)
    registrar_intento(request, "suscripcion-estado-api")
    if not suscripciones.token_publico_valido(token):
        raise _http_error(404, "suscripcion.error.token_invalido")
    suscripcion = suscripciones.suscripcion_por_token(db, token)
    if suscripcion is None:
        raise _http_error(404, "suscripcion.error.token_invalido")
    estado = suscripciones.estado_efectivo(suscripcion)
    return JSONResponse(
        {
            "estado": estado,
            "acceso": estado in suscripciones.ESTADOS_CON_ACCESO,
        },
        headers={"Cache-Control": "no-store"},
    )


class ConfigSuscripcionIn(BaseModel):
    precio_cop: int
    limite_usuarios: int
    max_conjuntos_organizacion: int
    dias_gracia: int
    email_soporte: str
    pagos_habilitados: bool | None = None
    prueba_habilitada: bool | None = None
    prueba_dias: int | None = None
    prueba_limite_usuarios: int | None = None
    prueba_dias_aviso: int | None = None


@api_router.patch("/plataforma/suscripciones/config")
def actualizar_config_suscripcion(
    data: ConfigSuscripcionIn,
    admin=Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    try:
        reg = suscripciones.actualizar_config(
            db,
            precio_cop=data.precio_cop,
            limite_usuarios=data.limite_usuarios,
            max_conjuntos_organizacion=data.max_conjuntos_organizacion,
            dias_gracia=data.dias_gracia,
            email_soporte=data.email_soporte,
            actor=admin.username,
            pagos_habilitados=data.pagos_habilitados,
            prueba_habilitada=data.prueba_habilitada,
            prueba_dias=data.prueba_dias,
            prueba_limite_usuarios=data.prueba_limite_usuarios,
            prueba_dias_aviso=data.prueba_dias_aviso,
        )
    except suscripciones.SuscripcionInvalida as exc:
        raise _error_suscripcion(exc) from exc
    return {
        "ok": True,
        "config": {
            "precio_cop": reg.precio_cop,
            "limite_usuarios": reg.limite_usuarios,
            "max_conjuntos_organizacion": reg.max_conjuntos_organizacion,
            "dias_gracia": reg.dias_gracia,
            "email_soporte": reg.email_soporte,
            "pagos_habilitados": reg.pagos_habilitados,
            "prueba_habilitada": reg.prueba_habilitada,
            "prueba_dias": reg.prueba_dias,
            "prueba_limite_usuarios": reg.prueba_limite_usuarios,
            "prueba_dias_aviso": reg.prueba_dias_aviso,
        },
    }


class ActivacionManualIn(BaseModel):
    referencia: str | None = None
    monto: int | None = None


def _suscripcion_para_activar(db: Session, suscripcion_id: int) -> Suscripcion:
    suscripcion = (
        db.query(Suscripcion)
        .filter(Suscripcion.id == suscripcion_id)
        .with_for_update()
        .populate_existing()
        .first()
    )
    if suscripcion is None:
        raise _http_error(404, "suscripcion.error.no_encontrada")
    return suscripcion


def _bloquear_solicitud(db: Session, solicitud_id: int) -> SolicitudPagoManual:
    solicitud = (
        db.query(SolicitudPagoManual)
        .filter(SolicitudPagoManual.id == solicitud_id)
        .with_for_update()
        .populate_existing()
        .first()
    )
    if solicitud is None:
        raise _http_error(404, "suscripcion.error.solicitud_no_encontrada")
    return solicitud


def _validar_solicitud_pendiente(solicitud: SolicitudPagoManual) -> None:
    if solicitud.estado != "pendiente":
        raise _http_error(400, "suscripcion.error.solicitud_atendida")


def _resultado_activacion(suscripcion: Suscripcion, pago=None) -> dict:
    periodo_fin = pago.periodo_fin if pago is not None else suscripcion.periodo_fin
    return {
        "ok": True,
        "estado": suscripciones.estado_efectivo(suscripcion),
        "periodo_fin": periodo_fin.isoformat() if periodo_fin else None,
    }


def _validar_referencia_manual(referencia: str | None) -> str | None:
    """Normaliza la referencia humana y rechaza una longitud fuera del contrato."""
    recortada = (referencia or "").strip()
    if len(recortada) > suscripciones.MAX_REFERENCIA_MANUAL:
        raise _http_error(400, "suscripcion.error.referencia_larga")
    return recortada or None


@api_router.post("/plataforma/suscripciones/solicitudes/{solicitud_id}/activar")
def activar_solicitud_manual(
    solicitud_id: int,
    data: ActivacionManualIn | None = None,
    admin=Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _validar_solicitud_pendiente(solicitud)
    suscripcion = _suscripcion_para_activar(db, solicitud.suscripcion_id)
    datos = data or ActivacionManualIn()
    referencia = _validar_referencia_manual(datos.referencia)
    try:
        pago = suscripciones.activar_manual(
            db,
            suscripcion,
            actor=admin.username,
            referencia=referencia,
            monto=datos.monto if datos.monto and datos.monto > 0 else suscripcion.precio_cop,
            solicitud_id=solicitud.id,
            rechazar_referencia_duplicada=True,
        )
    except suscripciones.SuscripcionInvalida as exc:
        raise _error_suscripcion(exc) from exc
    db.refresh(suscripcion)
    return _resultado_activacion(suscripcion, pago)


@api_router.post("/plataforma/suscripciones/solicitudes/{solicitud_id}/descartar")
def descartar_solicitud_manual(
    solicitud_id: int,
    admin=Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _validar_solicitud_pendiente(solicitud)
    _suscripcion_para_activar(db, solicitud.suscripcion_id)
    suscripciones.descartar_solicitud_manual(db, solicitud, actor=admin.username)
    return {"ok": True}


async def _leer_csv_suscripciones(file: UploadFile) -> tuple[bytes, str]:
    """Lee como máximo CSV_MAX_BYTES y rechaza extensiones o tamaños inválidos."""
    nombre = file.filename or "suscripciones.csv"
    content_type = (file.content_type or "").lower()
    if not nombre.lower().endswith(".csv") and not content_type.startswith("text/csv"):
        raise _http_error(400, "error.api.suscripciones_csv_tipo")
    buffer = bytearray()
    try:
        while True:
            restante = suscripciones_csv.CSV_MAX_BYTES + 1 - len(buffer)
            trozo = await file.read(min(65536, restante))
            if not trozo:
                break
            buffer.extend(trozo)
            if len(buffer) > suscripciones_csv.CSV_MAX_BYTES:
                raise _http_error(
                    400,
                    "error.api.suscripciones_csv_grande",
                    max=suscripciones_csv.CSV_MAX_MB,
                )
    except (ValueError, OSError, ClientDisconnect) as exc:
        log.warning("suscripciones_csv_lectura_fallida tipo=%s", type(exc).__name__)
        raise _http_error(400, "error.api.suscripciones_csv_tipo") from exc
    return bytes(buffer), nombre


def _form_bool(valor: str | None) -> bool:
    """Interpreta el checkbox multipart sin depender de la coerción de bool."""
    return (valor or "").strip().lower() in {"1", "true", "on", "si", "sí"}


def _respuesta_error_csv(exc: HTTPException) -> JSONResponse:
    detalle = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"ok": False, "detail": detalle, "errores": [detalle]},
        headers=dict(exc.headers or {}),
    )


def _respuesta_error_db(accion: str, organization_id: int, actor: str) -> JSONResponse:
    log.exception(
        "suscripciones_csv_error_db accion=%s org=%s actor=%s",
        accion,
        organization_id,
        actor,
    )
    detalle = i18n.t("error.interno_del_servidor")
    return JSONResponse(
        status_code=500,
        content={"ok": False, "detail": detalle, "errores": [detalle]},
    )


def _ejecutar_csv_suscripciones(
    accion: str,
    admin_id: int,
    organization_id: int,
    raw: bytes,
    nombre: str,
    convertir_exentos: bool,
    base_peticion: str,
) -> dict:
    """Abre una sesión propia en el hilo para validar o importar el CSV."""
    with SessionLocal() as db:
        admin = db.get(User, admin_id)
        if admin is None or not admin.active:
            raise _http_error(401, "error.api.no_autenticado")
        if admin.role != ROLE_SUPERADMIN:
            raise _http_error(403, "error.no_autorizado")
        base_url = suscripciones.resolver_base_publica(
            SimpleNamespace(base_url=base_peticion), db
        ).rstrip("/")
        if accion == "preview":
            return suscripciones_csv.previsualizar_suscripciones_csv(
                raw,
                admin,
                db,
                organization_id,
                nombre_archivo=nombre,
                convertir_exentos=convertir_exentos,
                base_url=base_url,
            )
        return suscripciones_csv.importar_suscripciones_csv(
            raw,
            admin,
            db,
            organization_id,
            nombre_archivo=nombre,
            convertir_exentos=convertir_exentos,
            base_url=base_url,
        )


async def _preparar_csv_suscripciones(
    request: Request,
    file: UploadFile,
) -> tuple[bytes, str]:
    origen.exigir_origen(
        request,
        None,
        requerido=True,
        clave_error="error.origen_no_permitido",
    )
    verificar_limite(request, "suscripciones-csv", 30, 600)
    registrar_intento(request, "suscripciones-csv")
    try:
        raw, nombre = await _leer_csv_suscripciones(file)
    finally:
        await file.close()
    return raw, nombre


@api_router.post("/plataforma/organizaciones/{organization_id}/suscripciones/csv/preview")
async def preview_suscripciones_csv(
    organization_id: int,
    request: Request,
    file: UploadFile = File(...),
    convertir_exentos: str = Form("false"),
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
):
    """Valida el CSV de suscripciones sin escribir en la base."""
    try:
        raw, nombre = await _preparar_csv_suscripciones(request, file)
        return await run_in_threadpool(
            _ejecutar_csv_suscripciones,
            "preview",
            admin.id,
            organization_id,
            raw,
            nombre,
            _form_bool(convertir_exentos),
            str(request.base_url),
        )
    except suscripciones_csv.ErrorLote as exc:
        log.warning(
            "suscripciones_csv_error_lote accion=preview org=%s actor=%s clave=%s",
            organization_id,
            admin.username,
            exc.clave,
        )
        return JSONResponse(
            status_code=400,
            content=exc.payload(),
            headers={"X-Vie-Error": exc.clave},
        )
    except SQLAlchemyError:
        return _respuesta_error_db("preview", organization_id, admin.username)
    except HTTPException as exc:
        return _respuesta_error_csv(exc)


@api_router.post("/plataforma/organizaciones/{organization_id}/suscripciones/csv/importar")
async def importar_suscripciones_csv(
    organization_id: int,
    request: Request,
    file: UploadFile = File(...),
    convertir_exentos: str = Form("false"),
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
):
    """Importa el lote de conjuntos y suscripciones de forma atómica."""
    try:
        raw, nombre = await _preparar_csv_suscripciones(request, file)
        return await run_in_threadpool(
            _ejecutar_csv_suscripciones,
            "importar",
            admin.id,
            organization_id,
            raw,
            nombre,
            _form_bool(convertir_exentos),
            str(request.base_url),
        )
    except suscripciones_csv.ErrorLote as exc:
        log.warning(
            "suscripciones_csv_error_lote accion=importar org=%s actor=%s clave=%s",
            organization_id,
            admin.username,
            exc.clave,
        )
        return JSONResponse(
            status_code=400,
            content=exc.payload(),
            headers={"X-Vie-Error": exc.clave},
        )
    except SQLAlchemyError:
        return _respuesta_error_db("importar", organization_id, admin.username)
    except HTTPException as exc:
        return _respuesta_error_csv(exc)


@api_router.get("/plataforma/organizaciones/{organization_id}/suscripciones/enlaces")
def enlaces_suscripciones_organizacion(
    organization_id: int,
    request: Request,
    q: str = "",
    estado: str = "",
    pagina: int | None = None,
    por_pagina: int | None = None,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Enlaces públicos de cobro de la organización (con búsqueda, filtro y paginación)."""
    origen.exigir_origen(
        request, db, requerido=False, clave_error="error.origen_no_permitido"
    )
    verificar_limite(request, "suscripciones-csv-enlaces", 60, 600)
    registrar_intento(request, "suscripciones-csv-enlaces")
    try:
        base_url = suscripciones.resolver_base_publica(request, db).rstrip("/")
        datos = suscripciones_csv.listar_enlaces_organizacion(
            db,
            organization_id,
            base_url=base_url,
            q=q,
            estado=estado,
            pagina=pagina,
            por_pagina=por_pagina,
        )
        return JSONResponse(
            datos, headers={"Cache-Control": "private, no-store"}
        )
    except SQLAlchemyError:
        return _respuesta_error_db("enlaces", organization_id, admin.username)
    except HTTPException as exc:
        return _respuesta_error_csv(exc)


@api_router.get(
    "/plataforma/organizaciones/{organization_id}/suscripciones/enlaces.csv"
)
def enlaces_suscripciones_organizacion_csv(
    organization_id: int,
    request: Request,
    admin: User = Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    """Descarga CSV en streaming con BOM de los enlaces de cobro de la organización."""
    origen.exigir_origen(
        request, db, requerido=False, clave_error="error.origen_no_permitido"
    )
    verificar_limite(request, "suscripciones-csv-enlaces", 60, 600)
    registrar_intento(request, "suscripciones-csv-enlaces")
    try:
        base_url = suscripciones.resolver_base_publica(request, db).rstrip("/")
        flujo = suscripciones_csv.iterar_csv_enlaces_organizacion(
            db, organization_id, base_url=base_url, usar_sesion_propia=True
        )
    except SQLAlchemyError:
        return _respuesta_error_db("enlaces_csv", organization_id, admin.username)
    except HTTPException as exc:
        return _respuesta_error_csv(exc)
    return StreamingResponse(
        flujo,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="suscripciones-organizacion-{organization_id}.csv"'
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@api_router.post("/plataforma/suscripciones/{suscripcion_id}/activar")
def activar_suscripcion_manual(
    suscripcion_id: int,
    data: ActivacionManualIn | None = None,
    admin=Depends(require_api(ROLE_SUPERADMIN)),
    db: Session = Depends(get_db),
):
    suscripcion = _suscripcion_para_activar(db, suscripcion_id)
    solicitud = (
        db.query(SolicitudPagoManual)
        .filter(
            SolicitudPagoManual.suscripcion_id == suscripcion_id,
            SolicitudPagoManual.estado == "pendiente",
        )
        .order_by(SolicitudPagoManual.id.desc())
        .limit(1)
        .with_for_update()
        .populate_existing()
        .first()
    )
    if solicitud is None:
        raise _http_error(400, "suscripcion.error.sin_solicitud_pendiente")
    _validar_solicitud_pendiente(solicitud)
    datos = data or ActivacionManualIn()
    referencia = _validar_referencia_manual(datos.referencia)
    try:
        pago = suscripciones.activar_manual(
            db,
            suscripcion,
            actor=admin.username,
            referencia=referencia,
            monto=datos.monto if datos.monto and datos.monto > 0 else suscripcion.precio_cop,
            solicitud_id=solicitud.id,
            rechazar_referencia_duplicada=True,
        )
    except suscripciones.SuscripcionInvalida as exc:
        raise _error_suscripcion(exc) from exc
    db.refresh(suscripcion)
    return _resultado_activacion(suscripcion, pago)
