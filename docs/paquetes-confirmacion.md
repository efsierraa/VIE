# Paquetes: confirmación de recepción

[Español](paquetes-confirmacion.md) | [English](paquetes-confirmacion-en.md) | [Português](paquetes-confirmacion-pt.md) | [Français](paquetes-confirmacion-fr.md)

Flujo de estados de un paquete: `en_porteria` → `entregado` → `confirmado`
(o `disputa`, resuelta a dos partes, o `cancelado` en portería).

## Regla de autoconfirmación (30 días)

- Cuando el guarda marca un paquete como **entregado**, el residente debe
  **confirmar la recepción** en su app.
- Si el residente no confirma ni disputa en **30 días**, el paquete se
  **confirma automáticamente**: `status = confirmado`, `confirmed_at` = momento
  de la autoconfirmación.
- Solo aplica a paquetes en estado `entregado`: los paquetes en `disputa`,
  `en_porteria` y `cancelado` nunca se autoconfirman.
- Constante: `DIAS_AUTOCONFIRMACION` en `app/models.py`.

## Cuándo corre

Al arrancar la app (lifespan, junto con los demás barridos automáticos de
`app/main.py`).

## Recordatorio en tiempo real (residente)

- El banner de `/residente` se **calcula al cargar la página** con lo que hay
  hoy en la base de datos (`texto_recordatorio_paquetes` en `app/routers/api.py`):
  cuántos paquetes `entregado` sin confirmar tiene el residente y **cuántos
  días quedan** para la autoconfirmación (según la entrega más antigua).
- No hay horarios ni tabla de avisos: si entra hoy, ve el estado de hoy.
- El residente puede **cerrarlo con la ✕** de la esquina superior derecha, pero
  el cierre es **momentáneo**: mientras haya paquetes sin confirmar, el letrero
  vuelve con cada carga de la página (F5) y desaparece solo cuando ya no
  quedan paquetes por confirmar.

## Inspección por administración

- **Dashboard admin**: tarjeta "**entregados sin confirmar**" con enlace
  directo al filtro del historial.
- **Historial admin**: filtro `Estado = entregado` (`/admin/historial?tipo=paquetes&estado=entregado`);
  cada fila muestra "**hace N días sin confirmar (auto a 30)**".
- La exportación a Excel usa los mismos filtros, así que el reporte de
  "entregados sin confirmar" se puede descargar desde el mismo filtro.

## Método de entrega y disputas

No todas las entregas pesan igual en una disputa. Si un paquete de residente
registrado se entregó tras escanear su QR firmado (`metodo_entrega = qr` y
`tercero = false`), esa evidencia exonera al celador. Si se entregó con el código
corto (`codigo`) o localizando a un no registrado por código, nombre, destino, guía, celular o descripción y confirmando con el documento de identidad (`busqueda`),
incluido el QR de un paquete registrado manualmente, son alternativas: no prueban
que el residente presentó su QR y no exoneran al celador. Las entregas anteriores
al registro del método (`NULL`) se muestran como **Sin método registrado** y
tampoco tienen exoneración documentada.

La regla completa del QR y de quién puede emitirlo está en
[entrega-qr.md](entrega-qr.md).

La entrega por QR conserva la confirmación simple. Cualquier otra vía abre el
diálogo **Entrega sin QR** antes de registrar; si el guarda cancela, el paquete
sigue en portería y no se envía nada.

En una disputa de un paquete de no registrado, la evidencia de quién reclamó es el
documento recibido: código (PDF417/QR/MRZ) o una **foto de soporte** cifrada (12 meses,
visible solo para guarda y administración) si no hay código legible; el número digitado
solo no basta. Guarda y administración pueden **cotejar de nuevo** el documento de
código con la firma guardada; cada intento queda en `package_document_checks` y el
resultado se ve en la ficha y el Excel. La foto no tiene cotejo automático por código.
Las disputas abiertas de cualquier fecha se listan en `/guarda/paquetes` → **Disputas
abiertas**. Detalle en
[documentos-identidad.md](documentos-identidad.md#cotejo-posterior-y-disputas).

## Relación con otras reglas

- La **foto** del paquete entregado se borra 30 días después de la entrega
  (`DIAS_FOTO_ENTREGADA`); la autoconfirmación no la acelera ni la evita.
- Una **disputa** detiene el reloj: sale del estado `entregado` y solo vuelve
  a `confirmado` cuando ambas partes (portería y residente) resuelven.
