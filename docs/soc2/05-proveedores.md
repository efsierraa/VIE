# Proveedores (Railway, plan Free)

| Proveedor | Uso | Riesgo | Mitigación |
|---|---|---|---|
| Railway | Hosting + Postgres + HTTPS, borde global, backups de volumen/PITR opcionales | Caída, región, borrado, retención de logs según plan | Redeploy desde Git, `/health`, límites de aplicación, backups de volumen/PITR habilitados, respaldo lógico trimestral verificado, revisión semanal de logs, `docs/seguridad-ddos.md` |
| GitHub | Código + CI + Dependabot | Acceso | Solo admins del repo hacen merge; Dependabot semanal con autoaprobación de su workflow y auto-merge tras checks de tests (SQLite y PostgreSQL) y pip-audit |
| OpenCode Go | Modelo del asistente de soporte | Transferencia a un tercero y costo por solicitud | Solo se activa con la clave API guardada cifrada en el panel (`VIE_CREDENTIALS_KEY`) o, como respaldo, con `VIE_AGENTE_API_KEY`; envía la pregunta escrita, extractos públicos de la wiki y, solo con `VIE_AGENTE_VISION=1`, las fotos que la persona adjunta (sin datos de residentes, visitas, paquetes ni cuentas). La superadministración puede guardar o eliminar la clave, desactivarlo y fijar un límite diario global. |

Revisión anual: confirma planes, regiones y contactos. Si pasas a más conjuntos o datos sensibles extra, reevalúa planes pagos.

Los respaldos de Railway y los lógicos heredan el cifrado de columna de la PII; si un respaldo lógico se exporta fuera del servidor, se cifra antes de salir y su clave se guarda separada (ver [`docs/runbook-respaldos.md`](../runbook-respaldos.md)). La clave `VIE_PII_KEY` se gestiona como secreto de entorno en Railway y no se incluye en respaldos de base.
