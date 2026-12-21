# Proveedores (Render + Neon, plan gratis)

| Proveedor | Uso | Riesgo | Mitigación |
|---|---|---|---|
| Render | Hosting + HTTPS, DDoS de borde (Cloudflare) | Caída, logs 7 días, abuso de capa 7 | Redeploy desde Git, `/health`, límites de aplicación, revisión semanal, `docs/seguridad-ddos.md` |
| Neon | Postgres + PITR | Borrado, región | Respaldo lógico + prueba trimestral |
| GitHub | Código + CI + Dependabot | Acceso | Solo admins del repo hacen merge; Dependabot semanal con auto-merge tras aprobación y checks de tests (SQLite y PostgreSQL) y pip-audit |
| OpenCode Go | Modelo del asistente de soporte | Transferencia a un tercero y costo por solicitud | Solo se activa con la clave API guardada cifrada en el panel (`VIE_CREDENTIALS_KEY`) o, como respaldo, con `VIE_AGENTE_API_KEY`; envía la pregunta escrita, extractos públicos de la wiki y, solo con `VIE_AGENTE_VISION=1`, las fotos que la persona adjunta (sin datos de residentes, visitas, paquetes ni cuentas). La superadministración puede guardar o eliminar la clave, desactivarlo y fijar un límite diario global. |

Revisión anual: confirma planes, regiones y contactos. Si pasas a más conjuntos o datos sensibles extra, reevalúa planes pagos.
