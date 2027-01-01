"""Configuración, clave propia y costos del asistente por conjunto (#282).

La fuente de verdad global sigue siendo `AsistenteConfig` (singleton id=1):
su interruptor `habilitado` es maestro y su clave, presupuesto y límites se
heredan mientras un conjunto no tenga clave propia. `AsistenteConfigConjunto`
guarda la clave cifrada y la configuración propia de un conjunto; con clave
propia legible, las solicitudes de ese conjunto usan esa clave, su presupuesto,
sus precios (con fallback a los globales) y sus límites. Nunca se devuelve ni
se registra la clave propia.
"""

from __future__ import annotations

import hmac
import logging
import os
import secrets
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app import asistente_presupuesto as presupuesto
from app import integraciones
from app.database import SessionLocal
from app.models import (
    AsistenteConfig,
    AsistenteConfigConjunto,
    AsistentePrecioConjunto,
    Conjunto,
    User,
)
from app.utils import utcnow

log = logging.getLogger("vie")

ID_CONFIG = presupuesto.ID_CONFIG
CLAVES_ORIGEN = presupuesto.CLAVES_ORIGEN
CAMPOS_PRESUPUESTO = presupuesto.CAMPOS_PRESUPUESTO
CAMPOS_POR_DEFECTO = (
    "presupuesto_mensual_tokens",
    "presupuesto_mensual_usd",
    "allowance_dinamica",
    "margen_dinamico_pct",
    "delay_umbral_solicitudes",
    "delay_segundos",
    "presupuesto_duro",
)


def _username_actor(actor: User | str | None) -> str:
    return (getattr(actor, "username", None) or str(actor or "") or "sistema")[:50]


def _error_dato(clave: str, motivo: str, *, status_code: int = 400):
    return presupuesto.DatoAsistenteInvalido(motivo, clave, status_code=status_code)


def _config_global(db: Session) -> AsistenteConfig | None:
    return db.get(AsistenteConfig, ID_CONFIG)


def _obtener_config_conjunto(
    db: Session,
    conjunto_id: int,
    *,
    crear: bool = False,
    bloquear: bool = False,
) -> AsistenteConfigConjunto | None:
    consulta = db.query(AsistenteConfigConjunto).filter(
        AsistenteConfigConjunto.conjunto_id == conjunto_id
    )
    if crear or bloquear:
        reg = (
            consulta.with_for_update()
            .execution_options(populate_existing=True)
            .first()
        )
    else:
        reg = consulta.first()
    if reg is not None or not crear:
        return reg
    reg = AsistenteConfigConjunto(conjunto_id=conjunto_id)
    db.add(reg)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        reg = (
            db.query(AsistenteConfigConjunto)
            .filter(AsistenteConfigConjunto.conjunto_id == conjunto_id)
            .with_for_update()
            .first()
        )
        if reg is None:
            raise
    return reg


def clave_propia_de_registro(
    reg: AsistenteConfigConjunto | None,
) -> tuple[str, bool, bool]:
    """Devuelve `(clave, almacenada, ilegible)` sin registrar el valor."""
    if reg is None or not reg.api_key_cifrada:
        return "", False, False
    if not integraciones.cifrado_configurado():
        return "", True, True
    try:
        datos = integraciones.descifrar(reg.api_key_cifrada)
    except Exception as exc:  # nunca imprimir el valor ni el token
        log.warning(
            "asistente_clave_propia_descifrado_error tipo=%s", type(exc).__name__
        )
        return "", True, True
    if not isinstance(datos, dict) or not isinstance(datos.get("api_key"), str):
        log.warning("asistente_clave_propia_formato_invalido")
        return "", True, True
    valor = datos["api_key"].strip()
    if not valor:
        log.warning("asistente_clave_propia_vacia")
        return "", True, True
    return valor, True, False


def _modelo_y_url() -> tuple[str, str]:
    from app import asistente_soporte as soporte

    modelo = (
        (os.environ.get("VIE_AGENTE_MODELO") or "").strip()
        or soporte.AGENTE_MODELO_DEFECTO
    )
    url = (
        (os.environ.get("VIE_AGENTE_URL") or "").strip().rstrip("/")
        or soporte.AGENTE_URL_DEFECTO
    )
    return modelo, url


@dataclass(frozen=True)
class ResolucionAsistente:
    conjunto_id: int | None
    es_propia: bool
    origen_efectivo: str
    habilitado: bool
    plataforma_habilitada: bool
    modelo_configurado: bool
    clave_propia_almacenada: bool
    clave_propia_ilegible: bool
    limite_diario: int
    config: Any
    config_global: AsistenteConfig | None
    config_conjunto: AsistenteConfigConjunto | None
    configuracion_modelo: dict
    scope_conjunto_id: int | None
    scope_clave_origen: str
    motivo: str
    disponible: bool


def resolver_por_conjunto(
    db: Session, conjunto_id: int | None
) -> ResolucionAsistente:
    """Configuración efectiva del asistente para un conjunto.

    - Sin clave propia: hereda la clave y configuración globales; los eventos
      se registran como `plataforma` y consumen el presupuesto global.
    - Con clave propia legible: usa su clave, presupuesto, precios y límites;
      los eventos se registran como `propia` y solo consumen su presupuesto.
    - Con clave propia ilegible: el asistente del conjunto queda no disponible
      y no se cae a la clave de plataforma.
    - El interruptor global `habilitado` sigue siendo maestro en todos los casos.
    """
    global_reg = _config_global(db)
    plataforma_habilitada = (
        bool(global_reg.habilitado) if global_reg is not None else True
    )
    modelo, url = _modelo_y_url()

    reg_c = None
    if conjunto_id is not None:
        reg_c = (
            db.query(AsistenteConfigConjunto)
            .filter(AsistenteConfigConjunto.conjunto_id == conjunto_id)
            .first()
        )
    clave, almacenada, ilegible = clave_propia_de_registro(reg_c)

    # El cupo diario global (`limite_diario` + `AsistenteUsoDiario`) es de la
    # clave de plataforma. Con clave propia no se consume ni se muestra: el
    # control es el presupuesto mensual, la allowance dinámica y los delays
    # propios; por eso `limite_diario=0` (sin cupo diario global) aquí.
    if conjunto_id is not None and almacenada and not ilegible and clave:
        return ResolucionAsistente(
            conjunto_id=conjunto_id,
            es_propia=True,
            origen_efectivo="propia",
            habilitado=plataforma_habilitada,
            plataforma_habilitada=plataforma_habilitada,
            modelo_configurado=True,
            clave_propia_almacenada=True,
            clave_propia_ilegible=False,
            limite_diario=0,
            config=reg_c,
            config_global=global_reg,
            config_conjunto=reg_c,
            configuracion_modelo={
                "api_key": clave,
                "modelo": modelo,
                "url": url,
                "configurado": True,
                "origen": "propia",
                "almacenada": True,
                "guardada_ilegible": False,
            },
            scope_conjunto_id=conjunto_id,
            scope_clave_origen="propia",
            motivo="" if plataforma_habilitada else "desactivado",
            disponible=plataforma_habilitada,
        )

    if conjunto_id is not None and almacenada and ilegible:
        return ResolucionAsistente(
            conjunto_id=conjunto_id,
            es_propia=True,
            origen_efectivo="ilegible",
            habilitado=plataforma_habilitada,
            plataforma_habilitada=plataforma_habilitada,
            modelo_configurado=False,
            clave_propia_almacenada=True,
            clave_propia_ilegible=True,
            limite_diario=0,
            config=reg_c,
            config_global=global_reg,
            config_conjunto=reg_c,
            configuracion_modelo={
                "api_key": "",
                "modelo": modelo,
                "url": url,
                "configurado": False,
                "origen": "ilegible",
                "almacenada": True,
                "guardada_ilegible": True,
            },
            scope_conjunto_id=conjunto_id,
            scope_clave_origen="propia",
            motivo="desactivado" if not plataforma_habilitada else "api_key_ilegible",
            disponible=False,
        )

    from app import asistente_soporte as soporte

    config_modelo = soporte._configuracion_con_reg(global_reg)
    configuracion = {
        **config_modelo,
        "modelo": modelo,
        "url": url,
    }
    configurado = bool(config_modelo.get("configurado"))
    if not plataforma_habilitada:
        motivo = "desactivado"
    elif not configurado:
        motivo = "sin_api_key"
    else:
        motivo = ""
    return ResolucionAsistente(
        conjunto_id=conjunto_id,
        es_propia=False,
        origen_efectivo="plataforma",
        habilitado=plataforma_habilitada,
        plataforma_habilitada=plataforma_habilitada,
        modelo_configurado=configurado,
        clave_propia_almacenada=False,
        clave_propia_ilegible=False,
        limite_diario=(
            int(getattr(global_reg, "limite_diario", 0) or 0)
            if global_reg is not None
            else 0
        ),
        config=global_reg,
        config_global=global_reg,
        config_conjunto=reg_c,
        configuracion_modelo=configuracion,
        scope_conjunto_id=None,
        scope_clave_origen="plataforma",
        motivo=motivo,
        disponible=bool(plataforma_habilitada and configurado),
    )


def resolver_para_usuario(db: Session, usuario: Any) -> ResolucionAsistente:
    conjunto_id = getattr(usuario, "conjunto_id", None) if usuario is not None else None
    return resolver_por_conjunto(db, conjunto_id)


def _estado_token_reg(reg: AsistenteConfigConjunto | None) -> dict:
    activo = bool(reg is not None and reg.export_token_hash)
    return {
        "activo": activo,
        "creado_at": (
            presupuesto.formatear_iso_utc(reg.export_token_creado_at)
            if activo and reg is not None
            else None
        ),
        "ultimo_uso_at": (
            presupuesto.formatear_iso_utc(reg.export_token_ultimo_uso_at)
            if activo and reg is not None
            else None
        ),
    }


def _bloque_presupuesto_propio(
    db: Session,
    conjunto_id: int,
    reg: AsistenteConfigConjunto,
    *,
    ahora: datetime | None = None,
) -> dict:
    momento = ahora or utcnow()
    contexto = presupuesto.construir_contexto(
        db,
        config=reg,
        ahora=momento,
        conjunto_id=conjunto_id,
        clave_origen="propia",
    )
    return presupuesto.serializar_presupuesto(
        db,
        reg,
        contexto=contexto,
        ahora=momento,
        conjunto_id=conjunto_id,
    )


def estado_admin(db: Session, conjunto_id: int) -> dict:
    """Estado efectivo del panel Uso y costos del asistente del conjunto; nunca incluye la clave."""
    resolucion = resolver_por_conjunto(db, conjunto_id)
    conjunto = db.get(Conjunto, conjunto_id)
    reg_c = resolucion.config_conjunto
    bloque = None
    if resolucion.origen_efectivo == "propia" and reg_c is not None:
        bloque = _bloque_presupuesto_propio(
            db, conjunto_id, reg_c, ahora=utcnow()
        )
    estado = {
        "conjunto_id": conjunto_id,
        "conjunto": (conjunto.name if conjunto is not None else ""),
        "cifrado_configurado": integraciones.cifrado_configurado(),
        "tiene_clave_propia": bool(
            reg_c is not None and reg_c.api_key_cifrada
        ),
        "clave_propia_legible": resolucion.origen_efectivo == "propia",
        "clave_propia_ilegible": resolucion.clave_propia_ilegible,
        "origen_efectivo": resolucion.origen_efectivo,
        "plataforma_habilitada": resolucion.plataforma_habilitada,
        "habilitado": resolucion.habilitado,
        "modelo_configurado": resolucion.modelo_configurado,
        "disponible": resolucion.disponible,
        "motivo": resolucion.motivo,
        "puede_configurar": resolucion.origen_efectivo == "propia",
        "actualizado_por": (
            (reg_c.actualizado_por or None) if reg_c is not None else None
        ),
        "actualizado_at": (
            presupuesto.formatear_iso_utc(reg_c.actualizado_at)
            if reg_c is not None
            else None
        ),
        "export_token": _estado_token_reg(reg_c),
        "presupuesto": bloque,
    }
    if bloque is not None:
        estado.update(
            {
                "gasto_mes_usd": bloque["costo_usd_mes"],
                "presupuesto_usd": bloque["mensual_costo_usd"],
                "restante_usd": bloque["restante_costo_usd"],
                "tokens_mes": bloque["tokens_mes"],
                "presupuesto_tokens": bloque["mensual_tokens"],
                "proyeccion_usd": bloque["proyeccion_costo_usd"],
            }
        )
    return estado


def estado_admin_no_disponible(conjunto_id: int) -> dict:
    """Bloque estable para vistas cuando la lectura del centro falla."""
    return {
        "conjunto_id": conjunto_id,
        "conjunto": "",
        "cifrado_configurado": None,
        "tiene_clave_propia": None,
        "clave_propia_legible": False,
        "clave_propia_ilegible": None,
        "origen_efectivo": None,
        "plataforma_habilitada": None,
        "habilitado": None,
        "modelo_configurado": None,
        "disponible": False,
        "motivo": "estado_no_disponible",
        "puede_configurar": False,
        "actualizado_por": None,
        "actualizado_at": None,
        "export_token": {
            "activo": False,
            "creado_at": None,
            "ultimo_uso_at": None,
        },
        "presupuesto": None,
    }


def estado_admin_seguro(conjunto_id: int, db: Session | None = None) -> dict:
    """Lee el estado sin propagar SQLAlchemyError.

    Si recibe una sesión existente (`db`), la reutiliza dentro de un savepoint
    para evitar abrir una segunda conexión del pool mientras la petición ya
    retiene una (`Depends(get_db)`). Si no recibe sesión, abre una propia.
    """
    try:
        if db is not None:
            with db.begin_nested():
                return estado_admin(db, conjunto_id)
        with SessionLocal() as db_propia:
            return estado_admin(db_propia, conjunto_id)
    except Exception as exc:
        log.warning(
            "asistente_conjunto_estado_error conjunto=%s tipo=%s",
            conjunto_id,
            type(exc).__name__,
        )
    return estado_admin_no_disponible(conjunto_id)


def guardar_clave_propia(
    db: Session,
    conjunto_id: int,
    api_key: Any,
    *,
    actor: User | str,
    ahora: datetime | None = None,
) -> dict:
    """Guarda o reemplaza la clave propia del conjunto, cifrada."""
    from app import asistente_soporte as soporte

    momento = ahora or utcnow()
    try:
        clave = soporte.normalizar_api_key(api_key)
    except soporte.AsistenteInvalido as exc:
        raise _error_dato(
            "asistente.config_api_key_invalida", "clave_invalida"
        ) from exc
    if not clave:
        raise _error_dato(
            "asistente.config_api_key_invalida", "clave_invalida"
        )
    if not integraciones.cifrado_configurado():
        raise _error_dato(
            "asistente.config_falta_clave_cifrado", "configuracion_invalida"
        )
    reg = _obtener_config_conjunto(db, conjunto_id, crear=True)
    if reg is None:
        raise _error_dato(
            "asistente.config_no_disponible", "configuracion_invalida"
        )
    anterior_cifrada = reg.api_key_cifrada
    anterior = bool(anterior_cifrada)
    try:
        cifrada = integraciones.cifrar({"api_key": clave})
    except integraciones.IntegracionInvalida as exc:
        db.rollback()
        raise _error_dato(
            "asistente.config_falta_clave_cifrado", "configuracion_invalida"
        ) from exc
    autor = _username_actor(actor)
    valores = {
        "api_key_cifrada": cifrada,
        "actualizado_por": autor,
        "actualizado_at": momento,
    }
    if not anterior:
        # Al pasar de sin-clave a con-clave no debe sobrevivir un token de una
        # clave eliminada por una carrera previa; el token solo nace al pedirlo.
        valores.update(
            {
                "export_token_hash": None,
                "export_token_creado_at": None,
                "export_token_ultimo_uso_at": None,
            }
        )
    filtro = [AsistenteConfigConjunto.id == reg.id]
    if anterior_cifrada is None:
        filtro.append(AsistenteConfigConjunto.api_key_cifrada.is_(None))
    else:
        filtro.append(AsistenteConfigConjunto.api_key_cifrada == anterior_cifrada)
    actualizados = (
        db.query(AsistenteConfigConjunto)
        .filter(*filtro)
        .update(valores, synchronize_session=False)
    )
    if actualizados != 1:
        db.rollback()
        raise _error_dato(
            "asistente.config_conflicto",
            "conflicto_configuracion",
            status_code=409,
        )
    db.refresh(reg)
    accion = "clave_propia_reemplazada" if anterior else "clave_propia_guardada"
    username, texto = presupuesto._agregar_auditoria(
        db,
        actor=actor,
        accion=accion,
        entidad=f"asistente_config_conjunto:{conjunto_id}",
        detalle={"accion": "reemplazar" if anterior else "guardar"},
        ahora=momento,
        conjunto_id=conjunto_id,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise _error_dato(
            "asistente.config_conflicto",
            "conflicto_configuracion",
            status_code=409,
        ) from exc
    except SQLAlchemyError:
        db.rollback()
        raise
    log.info(
        "asistente_clave_propia_guardada conjunto=%s por=%s accion=%s",
        conjunto_id,
        username,
        accion,
    )
    log.info(
        "asistente_auditoria accion=%s por=%s entidad=asistente_config_conjunto:%s detalle=%s",
        accion,
        username,
        conjunto_id,
        texto,
    )
    return estado_admin(db, conjunto_id)


def eliminar_clave_propia(
    db: Session,
    conjunto_id: int,
    *,
    actor: User | str,
    ahora: datetime | None = None,
) -> dict:
    """Elimina la clave propia y su token de exportación; conserva el presupuesto."""
    momento = ahora or utcnow()
    reg = _obtener_config_conjunto(
        db, conjunto_id, crear=False, bloquear=True
    )
    if reg is None:
        return estado_admin(db, conjunto_id)
    habia_clave = bool(reg.api_key_cifrada)
    token_revocado = bool(reg.export_token_hash)
    if not habia_clave and not token_revocado:
        return estado_admin(db, conjunto_id)
    clave_anterior = reg.api_key_cifrada
    actualizados = (
        db.query(AsistenteConfigConjunto)
        .filter(
            AsistenteConfigConjunto.id == reg.id,
            AsistenteConfigConjunto.api_key_cifrada == clave_anterior,
        )
        .update(
            {
                AsistenteConfigConjunto.api_key_cifrada: None,
                AsistenteConfigConjunto.export_token_hash: None,
                AsistenteConfigConjunto.export_token_creado_at: None,
                AsistenteConfigConjunto.export_token_ultimo_uso_at: None,
            },
            synchronize_session=False,
        )
    )
    if actualizados != 1:
        db.rollback()
        raise _error_dato(
            "asistente.config_conflicto",
            "conflicto_configuracion",
            status_code=409,
        )
    accion = (
        "clave_propia_eliminada"
        if habia_clave
        else "export_token_conjunto_revocado"
    )
    detalle = (
        {"token_revocado": token_revocado}
        if habia_clave
        else {"activo": False}
    )
    reg.actualizado_por = _username_actor(actor)
    reg.actualizado_at = momento
    username, texto = presupuesto._agregar_auditoria(
        db,
        actor=actor,
        accion=accion,
        entidad=f"asistente_config_conjunto:{conjunto_id}",
        detalle=detalle,
        ahora=momento,
        conjunto_id=conjunto_id,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise _error_dato(
            "asistente.config_conflicto",
            "conflicto_configuracion",
            status_code=409,
        ) from exc
    except SQLAlchemyError:
        db.rollback()
        raise
    db.refresh(reg)
    log.info(
        "asistente_clave_propia_eliminada conjunto=%s por=%s token_revocado=%s",
        conjunto_id,
        username,
        token_revocado,
    )
    log.info(
        "asistente_auditoria accion=%s por=%s entidad=asistente_config_conjunto:%s detalle=%s",
        accion,
        username,
        conjunto_id,
        texto,
    )
    return estado_admin(db, conjunto_id)


def _precios_propios(db: Session, conjunto_id: int) -> list[dict]:
    return [
        {
            "modelo": fila.modelo,
            "entrada_usd_millon": presupuesto.cuantizar_usd(
                fila.entrada_usd_millon
            ),
            "salida_usd_millon": presupuesto.cuantizar_usd(
                fila.salida_usd_millon
            ),
        }
        for fila in db.query(AsistentePrecioConjunto)
        .filter(AsistentePrecioConjunto.conjunto_id == conjunto_id)
        .order_by(AsistentePrecioConjunto.modelo)
        .all()
    ]


def _serializar_precios_propios(filas: list[dict]) -> list[dict]:
    return [
        {
            "modelo": fila["modelo"],
            "entrada_usd_millon": presupuesto.formatear_usd(
                fila["entrada_usd_millon"]
            ),
            "salida_usd_millon": presupuesto.formatear_usd(
                fila["salida_usd_millon"]
            ),
        }
        for fila in sorted(filas, key=lambda item: item["modelo"])
    ]


def actualizar_presupuesto_conjunto(
    db: Session,
    conjunto_id: int,
    datos: Any,
    *,
    actor: User | str,
    ahora: datetime | None = None,
) -> dict:
    """Valida, aplica y audita el presupuesto/precios/límites del conjunto."""
    momento = ahora or utcnow()
    normalizado = presupuesto.normalizar_presupuesto_patch(datos)
    reg = _obtener_config_conjunto(
        db, conjunto_id, crear=False, bloquear=True
    )
    clave_actual, almacenada, ilegible = clave_propia_de_registro(reg)
    if reg is None or not almacenada or ilegible or not clave_actual:
        raise _error_dato(
            "asistente_conjunto.requiere_clave_propia",
            "sin_clave_propia",
            status_code=409,
        )
    cambios: dict[str, dict] = {}
    for campo in CAMPOS_POR_DEFECTO:
        if campo not in normalizado:
            continue
        nuevo = normalizado[campo]
        anterior = getattr(reg, campo)
        if campo == "presupuesto_mensual_usd":
            anterior_cmp = presupuesto.cuantizar_usd(anterior or 0)
            nuevo_cmp = presupuesto.cuantizar_usd(nuevo)
            distinto = anterior_cmp != nuevo_cmp
            anterior_valor = presupuesto.formatear_usd(anterior_cmp)
            nuevo_valor = presupuesto.formatear_usd(nuevo_cmp)
        elif isinstance(nuevo, bool):
            distinto = bool(anterior) != nuevo
            anterior_valor = bool(anterior)
            nuevo_valor = nuevo
        else:
            anterior_valor = int(anterior or 0)
            nuevo_valor = int(nuevo)
            distinto = anterior_valor != nuevo_valor
        if distinto:
            cambios[campo] = {"anterior": anterior_valor, "nuevo": nuevo_valor}
            setattr(reg, campo, nuevo)
    if "precios" in normalizado:
        anteriores = _precios_propios(db, conjunto_id)
        nuevos = sorted(
            [
                {
                    "modelo": fila["modelo"],
                    "entrada_usd_millon": fila["entrada_usd_millon"],
                    "salida_usd_millon": fila["salida_usd_millon"],
                }
                for fila in normalizado["precios"]
            ],
            key=lambda item: item["modelo"],
        )
        if anteriores != nuevos:
            cambios["precios"] = {
                "anterior": _serializar_precios_propios(anteriores),
                "nuevo": _serializar_precios_propios(nuevos),
            }
            autor = _username_actor(actor)
            existentes = {
                fila.modelo: fila
                for fila in db.query(AsistentePrecioConjunto)
                .filter(AsistentePrecioConjunto.conjunto_id == conjunto_id)
                .all()
            }
            modelos_nuevos = {fila["modelo"]: fila for fila in nuevos}
            for modelo, fila_existente in existentes.items():
                if modelo not in modelos_nuevos:
                    db.delete(fila_existente)
            for modelo, fila in modelos_nuevos.items():
                actual = existentes.get(modelo)
                if actual is None:
                    db.add(
                        AsistentePrecioConjunto(
                            conjunto_id=conjunto_id,
                            modelo=modelo,
                            entrada_usd_millon=fila["entrada_usd_millon"],
                            salida_usd_millon=fila["salida_usd_millon"],
                            actualizado_por=autor,
                            actualizado_at=momento,
                        )
                    )
                else:
                    actual.entrada_usd_millon = fila["entrada_usd_millon"]
                    actual.salida_usd_millon = fila["salida_usd_millon"]
                    actual.actualizado_por = autor
                    actual.actualizado_at = momento
            try:
                db.flush()
            except IntegrityError as exc:
                db.rollback()
                raise _error_dato(
                    "asistente.config_conflicto",
                    "conflicto_configuracion",
                    status_code=409,
                ) from exc
            except SQLAlchemyError:
                db.rollback()
                raise
    if cambios:
        reg.actualizado_por = _username_actor(actor)
        reg.actualizado_at = momento
        username, texto = presupuesto._agregar_auditoria(
            db,
            actor=actor,
            accion="presupuesto_conjunto_actualizado",
            entidad=f"asistente_config_conjunto:{conjunto_id}",
            detalle={"cambios": cambios},
            ahora=momento,
            conjunto_id=conjunto_id,
        )
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise _error_dato(
                "asistente.config_conflicto",
                "conflicto_configuracion",
                status_code=409,
            ) from exc
        except SQLAlchemyError:
            db.rollback()
            raise
        log.info(
            "asistente_presupuesto_conjunto_actualizado conjunto=%s por=%s campos=%s",
            conjunto_id,
            username,
            ",".join(sorted(cambios)),
        )
        log.info(
            "asistente_auditoria accion=presupuesto_conjunto_actualizado por=%s entidad=asistente_config_conjunto:%s detalle=%s",
            username,
            conjunto_id,
            texto,
        )
        db.refresh(reg)
    return _bloque_presupuesto_propio(db, conjunto_id, reg, ahora=momento)


def estado_token_exportacion_conjunto(db: Session, conjunto_id: int) -> dict:
    reg = _obtener_config_conjunto(db, conjunto_id, crear=False)
    return _estado_token_reg(reg)


def generar_token_exportacion_conjunto(
    db: Session,
    conjunto_id: int,
    *,
    actor: User | str,
    ahora: datetime | None = None,
) -> dict:
    momento = ahora or utcnow()
    reg = _obtener_config_conjunto(
        db, conjunto_id, crear=False, bloquear=True
    )
    if reg is None:
        raise _error_dato(
            "asistente_conjunto.requiere_clave_propia",
            "sin_clave_propia",
            status_code=409,
        )
    clave_actual, almacenada, ilegible = clave_propia_de_registro(reg)
    if not almacenada or ilegible or not clave_actual:
        db.rollback()
        raise _error_dato(
            "asistente_conjunto.requiere_clave_propia",
            "sin_clave_propia",
            status_code=409,
        )
    token = secrets.token_urlsafe(presupuesto.EXPORT_TOKEN_BYTES)
    hash_token = presupuesto.hash_token_exportacion(token)
    actualizados = (
        db.query(AsistenteConfigConjunto)
        .filter(
            AsistenteConfigConjunto.id == reg.id,
            AsistenteConfigConjunto.api_key_cifrada == reg.api_key_cifrada,
        )
        .update(
            {
                AsistenteConfigConjunto.export_token_hash: hash_token,
                AsistenteConfigConjunto.export_token_creado_at: momento,
                AsistenteConfigConjunto.export_token_ultimo_uso_at: None,
            },
            synchronize_session=False,
        )
    )
    if actualizados != 1:
        db.rollback()
        raise _error_dato(
            "asistente.config_conflicto",
            "conflicto_configuracion",
            status_code=409,
        )
    reg.export_token_hash = hash_token
    reg.export_token_creado_at = momento
    reg.export_token_ultimo_uso_at = None
    reg.actualizado_por = _username_actor(actor)
    reg.actualizado_at = momento
    username, texto = presupuesto._agregar_auditoria(
        db,
        actor=actor,
        accion="export_token_conjunto_generado",
        entidad=f"asistente_config_conjunto:{conjunto_id}",
        detalle={"activo": True, "creado_at": presupuesto.formatear_iso_utc(momento)},
        ahora=momento,
        conjunto_id=conjunto_id,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise _error_dato(
            "asistente.config_conflicto",
            "conflicto_configuracion",
            status_code=409,
        ) from exc
    except SQLAlchemyError:
        db.rollback()
        raise
    log.info(
        "asistente_export_token_conjunto_generado conjunto=%s por=%s",
        conjunto_id,
        username,
    )
    db.refresh(reg)
    log.info(
        "asistente_auditoria accion=export_token_conjunto_generado por=%s entidad=asistente_config_conjunto:%s detalle=%s",
        username,
        conjunto_id,
        texto,
    )
    return {
        "token": token,
        "activo": True,
        "creado_at": presupuesto.formatear_iso_utc(momento),
        "ultimo_uso_at": None,
    }


def revocar_token_exportacion_conjunto(
    db: Session,
    conjunto_id: int,
    *,
    actor: User | str,
    ahora: datetime | None = None,
) -> dict:
    momento = ahora or utcnow()
    reg = _obtener_config_conjunto(
        db, conjunto_id, crear=False, bloquear=True
    )
    if reg is None or not reg.export_token_hash:
        return _estado_token_reg(reg)
    actualizados = (
        db.query(AsistenteConfigConjunto)
        .filter(
            AsistenteConfigConjunto.id == reg.id,
            AsistenteConfigConjunto.export_token_hash == reg.export_token_hash,
        )
        .update(
            {
                AsistenteConfigConjunto.export_token_hash: None,
                AsistenteConfigConjunto.export_token_creado_at: None,
                AsistenteConfigConjunto.export_token_ultimo_uso_at: None,
            },
            synchronize_session=False,
        )
    )
    if actualizados != 1:
        db.rollback()
        return _estado_token_reg(None)
    reg.export_token_hash = None
    reg.export_token_creado_at = None
    reg.export_token_ultimo_uso_at = None
    reg.actualizado_por = _username_actor(actor)
    reg.actualizado_at = momento
    username, texto = presupuesto._agregar_auditoria(
        db,
        actor=actor,
        accion="export_token_conjunto_revocado",
        entidad=f"asistente_config_conjunto:{conjunto_id}",
        detalle={"activo": False},
        ahora=momento,
        conjunto_id=conjunto_id,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise _error_dato(
            "asistente.config_conflicto",
            "conflicto_configuracion",
            status_code=409,
        ) from exc
    except SQLAlchemyError:
        db.rollback()
        raise
    log.info(
        "asistente_export_token_conjunto_revocado conjunto=%s por=%s",
        conjunto_id,
        username,
    )
    db.refresh(reg)
    log.info(
        "asistente_auditoria accion=export_token_conjunto_revocado por=%s entidad=asistente_config_conjunto:%s detalle=%s",
        username,
        conjunto_id,
        texto,
    )
    return _estado_token_reg(reg)


def validar_token_exportacion_conjunto(
    db: Session, token: str
) -> AsistenteConfigConjunto | None:
    """Valida un bearer de exportación del conjunto.

    Los tokens de conjunto nacen en #282 y usan solo HMAC-SHA256
    (`presupuesto.hash_token_exportacion`); a diferencia del token global no
    existe formato legado SHA-256 que migrar.
    """
    if not isinstance(token, str) or not token or len(token) > 500:
        return None
    esperado = presupuesto.hash_token_exportacion(token).lower()
    reg = (
        db.query(AsistenteConfigConjunto)
        .filter(AsistenteConfigConjunto.export_token_hash == esperado)
        .limit(1)
        .first()
    )
    if reg is None or reg.conjunto_id is None:
        return None
    actual = str(reg.export_token_hash or "").lower()
    if not actual or not hmac.compare_digest(actual, esperado):
        return None
    conjunto = db.get(Conjunto, int(reg.conjunto_id))
    if conjunto is None or not conjunto.active:
        return None
    # Solo se descifra una vez y sin resolver toda la configuración del
    # conjunto: el hash busca por índice y el bearer exige que la clave siga
    # legible para no sobrevivir a su borrado o a un cambio de cifrado.
    clave, almacenada, ilegible = clave_propia_de_registro(reg)
    if not almacenada or ilegible or not clave:
        return None
    return reg


def marcar_uso_token_exportacion_conjunto(
    db: Session, reg: AsistenteConfigConjunto | None, *, ahora: datetime | None = None
) -> bool:
    if reg is None or not reg.export_token_hash:
        return False
    try:
        reg.export_token_ultimo_uso_at = ahora or utcnow()
        db.commit()
        return True
    except SQLAlchemyError as exc:
        db.rollback()
        log.warning(
            "asistente_export_token_conjunto_uso_no_guardado tipo=%s",
            type(exc).__name__,
        )
        return False
