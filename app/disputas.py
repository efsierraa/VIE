"""Reglas de presentación y triage del centro de disputas de administración.

La antigüedad de un caso se mide desde `delivered_at`: el modelo no guarda una
fecha de apertura de la disputa. El color y la barra son señales de prioridad;
la fuente de verdad sigue siendo la fecha de entrega y el estado de cada parte.

La resolución es de dos partes: portería (guarda o administración) y residente.
El paquete solo pasa a `confirmado` cuando ambas confirman y `resuelta_at` queda
fijado; cualquier fila posterior sin `resuelta_at` no se presenta como resuelta.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app import i18n
from app.models import Package
from app.utils import utcnow


def edad_horas(pkg: Package, ahora: datetime | None = None) -> float:
    """Horas transcurridas desde la entrega (0 si no hay fecha)."""
    if not pkg.delivered_at:
        return 0.0
    ahora = ahora or utcnow()
    return max((ahora - pkg.delivered_at).total_seconds() / 3600.0, 0.0)


def porcentaje_edad(horas: float) -> int:
    """Barra visual 0–7 días; no sustituye el texto de antigüedad."""
    return int(round(min(max(horas / (7 * 24.0), 0.0), 1.0) * 100))


def tramo_urgencia(pkg: Package, horas: float) -> str:
    """Urgencia del riel y la barra.

    Baja por debajo de 24 h, media entre 24 h y 72 h inclusive (el borde de
    3 días pertenece a media) y alta por encima de 72 h. La barra se satura
    al 100 % a los 7 días sin cambiar de tramo.
    """
    if pkg.resuelta_at is not None:
        return "resuelta"
    if getattr(pkg, "delivered_at", None) is None:
        return "sin_fecha"
    if horas < 24:
        return "baja"
    if horas <= 72:
        return "media"
    return "alta"


def texto_edad(horas: float) -> str:
    """«Entregado hace …» con unidad localizada, calculado siempre desde UTC."""
    if horas < 1:
        cantidad = max(int(horas * 60), 1)
        unidad = i18n.t("disputas.unidad_min")
    elif horas < 24:
        cantidad = max(int(horas), 1)
        unidad = i18n.t("disputas.unidad_hora")
    else:
        cantidad = max(int(horas // 24), 1)
        unidad = i18n.t(
            "disputas.unidad_dia" if cantidad == 1 else "disputas.unidad_dias"
        )
    return i18n.t(
        "disputas.entregado_hace",
        tiempo=i18n.t("disputas.hace", n=cantidad, unidad=unidad),
    )


def estado_caso(pkg: Package) -> str:
    """Estado de las dos partes para tarjetas y panel del dashboard."""
    if pkg.resuelta_at is not None:
        return "resuelta"
    if not pkg.resuelta_porteria and not pkg.resuelta_residente:
        return "faltan_ambas"
    if not pkg.resuelta_porteria:
        return "falta_porteria"
    if not pkg.resuelta_residente:
        return "falta_residente"
    # Ambas marcas sin `resuelta_at` no es una disputa cerrada: falta el cierre.
    return "falta_cierre"


def exonera(pkg: Package) -> bool:
    """Solo el QR firmado de un residente registrado exonera al celador."""
    return pkg.metodo_entrega == "qr" and not pkg.tercero


def enriquecer_item(item: dict, ahora: datetime | None = None) -> dict:
    """Añade edad, urgencia y estado del caso a un item de `paquetes_con_nombres`."""
    ahora = ahora or utcnow()
    pkg = item["p"]
    horas = edad_horas(pkg, ahora)
    edad_texto = (
        i18n.t("disputas.sin_fecha_entrega")
        if pkg.delivered_at is None
        else texto_edad(horas)
    )
    tiene_foto = (
        bool(item["foto_disponible"])
        if "foto_disponible" in item
        else bool(getattr(pkg, "photo_storage_key", None) or pkg.photo is not None)
    )
    return {
        **item,
        "edad_horas": horas,
        "edad_texto": edad_texto,
        "edad_pct": porcentaje_edad(horas),
        "urgencia": tramo_urgencia(pkg, horas),
        "estado_caso": estado_caso(pkg),
        "exonera": exonera(pkg),
        "foto_expirada": bool(
            not tiene_foto
            and pkg.photo_delete_after is not None
            and pkg.photo_delete_after <= ahora
        ),
    }


def _iso_utc(valor: datetime | None) -> str | None:
    if valor is None:
        return None
    if valor.tzinfo is not None:
        valor = valor.astimezone(timezone.utc)
    return valor.replace(microsecond=0, tzinfo=None).isoformat() + "Z"


def etiqueta_fecha_local(valor: datetime | None, zona) -> str:
    if valor is None:
        return ""
    if valor.tzinfo is None:
        valor = valor.replace(tzinfo=timezone.utc)
    return valor.astimezone(zona or timezone.utc).strftime("%d/%m %H:%M")


def datos_caso_api(
    item: dict,
    logs: list,
    zona,
    ahora: datetime | None = None,
) -> dict:
    """Detalle acotado de un caso para el drawer (sin binarios ni fotos)."""
    ahora = ahora or utcnow()
    datos = enriquecer_item(item, ahora)
    pkg = datos["p"]
    return {
        "uuid": pkg.uuid,
        "short_code": pkg.short_code or "",
        "numero_guia": pkg.numero_guia or "",
        "descripcion": datos.get("descripcion") or "",
        "destinatario": datos.get("destinatario") or "",
        "tercero": bool(pkg.tercero),
        "documento": datos.get("documento") or "",
        "tipo_doc": datos.get("tipo_doc") or "",
        "metodo_doc": datos.get("metodo_doc") or "",
        "doc_verificable": bool(datos.get("doc_verificable")),
        "foto_documento": bool(datos.get("foto_documento")),
        "doc_verificado_at": _iso_utc(datos.get("doc_verificado_at")),
        "doc_verificado_at_label": etiqueta_fecha_local(
            datos.get("doc_verificado_at"), zona
        ),
        "doc_verificado_coincide": datos.get("doc_verificado_coincide"),
        "doc_verificado_por": datos.get("doc_verificado_por") or "",
        "doc_verificado_formato": datos.get("doc_verificado_formato") or "",
        "doc_verificaciones": int(datos.get("doc_verificaciones") or 0),
        "celular": datos.get("celular") or "",
        "destino": datos.get("destino") or "",
        "entregado_el": _iso_utc(pkg.delivered_at),
        "entregado_el_label": etiqueta_fecha_local(pkg.delivered_at, zona),
        "entrego": datos.get("entrego") or "",
        "metodo_entrega": pkg.metodo_entrega or "",
        "exonera": datos.get("exonera", exonera(pkg)),
        "foto_disponible": bool(datos.get("foto_disponible")),
        "foto_expirada": bool(datos.get("foto_expirada")),
        "status": pkg.status,
        "resuelta_porteria": bool(pkg.resuelta_porteria),
        "resuelta_residente": bool(pkg.resuelta_residente),
        "resuelta_at": _iso_utc(pkg.resuelta_at),
        "resuelta_at_label": etiqueta_fecha_local(pkg.resuelta_at, zona),
        "edad_horas": round(datos.get("edad_horas", datos["edad_horas"]), 1),
        "edad_texto": datos.get("edad_texto", datos["edad_texto"]),
        "urgencia": datos.get("urgencia", datos["urgencia"]),
        "estado_caso": datos.get("estado_caso", estado_caso(pkg)),
        "logs": [
            {
                "creado_at": _iso_utc(log.creado_at),
                "fecha_label": etiqueta_fecha_local(log.creado_at, zona),
                "editor": log.editor.username if log.editor is not None else "",
                "cambios": log.cambios,
            }
            for log in logs
        ],
    }
