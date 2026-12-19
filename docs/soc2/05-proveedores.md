# Proveedores (Render + Neon, plan gratis)

| Proveedor | Uso | Riesgo | Mitigación |
|---|---|---|---|
| Render | Hosting + HTTPS | Caída, logs 7 días | Redeploy desde Git, `/health`, revisión semanal |
| Neon | Postgres + PITR | Borrado, región | Respaldo lógico + prueba trimestral |
| GitHub | Código + CI + Dependabot | Acceso | Solo admins del repo hacen merge; Dependabot semanal con auto-merge tras aprobación y checks de tests (SQLite y PostgreSQL) y pip-audit |

Revisión anual: confirma planes, regiones y contactos. Si pasas a más conjuntos o datos sensibles extra, reevalúa planes pagos.
