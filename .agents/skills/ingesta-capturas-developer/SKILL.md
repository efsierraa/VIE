---
name: ingesta-capturas-developer
description: "Ingiere capturas de /developer en developer_captures desde una carpeta local o por correo [VIE Developer]: usar al procesar videos de captura enviados por la app, al descargar correos con captura-<uuid>.json/video, al ejecutar la ingesta automática o al pedir una skill para ingresar capturas a la base de datos."
---

# Ingesta de capturas developer

El flujo carga sidecar y video de una captura de `/developer`, los valida contra
`developer_captures` y marca la captura como ingerida. El video no se guarda en la base.
La etiqueta no se confirma en este flujo.

Reglas y configuración completas: [`docs/modo-developer.md`](../../../docs/modo-developer.md) y
[`AGENTS.md`](../../../AGENTS.md).

## Pasos

1. **Elegir la fuente y ejecutar el dry-run.** No leas `.env`, `ignored/secrets.env` ni
   variables con contraseñas; el comando las consume sin imprimirlas.

   ```txt
   python scripts/ingerir_capturas_developer.py --fuente carpeta --carpeta <carpeta>
   python scripts/ingerir_capturas_developer.py --fuente correo [--limite 20]
   ```

   Criterio de completitud: termina con código `0` y la salida muestra cada captura con
   `Captura`, `Etiqueta`, `Origen` y `Video`; en correo muestra además `remitente`,
   `Message-ID` y la ruta de staging que se usaría. Sin `--aplicar` no escribe la base ni
   el staging.

2. **Revisar conflictos antes de aplicar.** Detente y reporta si aparece cualquiera de
   estos errores: remitente no permitido, autenticación fallida, `X-Vie-Capture-UUID`
   ausente o distinto, asunto que no coincide, adjunto inesperado o alterado, `Message-ID`
   distinto al de la fila, o staging con contenido distinto.

   Criterio de completitud: cada captura listada es válida para la base; si faltaba la
   fila, confirmaste que se puede usar `--registrar` para crearla con la cuenta del
   sidecar.

3. **Pedir aprobación antes de escribir.** Presenta al mantenedor el resumen del dry-run
   (UUID, etiqueta, origen, SHA-256 del video y si se usará `--registrar`) y pide
   aprobación explícita para ejecutar `--aplicar` en `developer_captures`. Espera la
   respuesta; no escribas la base por iniciativa propia. La aprobación cubre solo esa
   captura y esa corrida; si cambia la captura o el destino, vuelve a pedirla.

   Criterio de completitud: el mantenedor aprobó explícitamente el resumen o pidió
   detenerse.

4. **Aplicar la ingesta.** Ejecuta el mismo comando con `--aplicar` y agrega `--registrar`
   solo si la fila no existe en `developer_captures`. La marca deja `ingestado_at`,
   `ingested_from = "manual"`, conserva `email_status` y `label_status` (completa la
   correlación de correo si faltaba en una fila originada por carpeta), y en correo
   reutiliza el staging si ya existe con los mismos bytes.

   ```txt
   python scripts/ingerir_capturas_developer.py --fuente carpeta --carpeta <carpeta> --aplicar
   python scripts/ingerir_capturas_developer.py --fuente correo --aplicar
   ```

   Criterio de completitud: la salida no tiene errores y dice `Captura marcada como
   ingerida en developer_captures.` o `Sin cambios: la captura ya está marcada como
   ingerida.`; en correo imprime la carpeta de staging `(guardado)` o `(reutilizado)`.
   El staging queda en `ignored/ingesta-correo/<uuid>/<hash-message-id>/` por defecto.

5. **Si vas a curar el dataset.** La ingesta de este paso no confirma etiquetas ni toca
   `datasets/escaneo-guias/`. Para curar, usa el sidecar y video de la carpeta local o del
   staging impreso en el paso 4 con `scripts/curar_captura_developer.py`. Antes de
   `--aplicar`, pide explícitamente al mantenedor que confirme que `capture.label` es la
   etiqueta correcta; solo con esa confirmación ejecuta con
   `--etiqueta-confirmada <capture.label>`. Nunca confirmes la etiqueta por tu cuenta.

## Automatización

Para una ejecución periódica (cron o Tarea programada) usa solo el comando de correo con
`--aplicar`; la búsqueda es idempotente por UUID, `Message-ID` y hashes. Configura
`VIE_CORREO_IMAP_*` o deja que use el SMTP guardado de la app (misma cuenta Gmail por
IMAP) según `docs/modo-developer.md`. Esa automatización debe quedar aprobada por el
mantenedor al configurarla; cada ejecución manual de un agente sigue pidiendo aprobación
antes de `--aplicar`. No programes `curar_captura_developer.py` en automático: la
confirmación de etiqueta es humana.
