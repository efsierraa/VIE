# Continuidad (un conjunto)

- Si VIE cae: el guarda registra a mano o llama y anota (método de siempre). Ningún ingreso queda bloqueado por la app.
- RTO: redeploy desde Git en Railway (~minutos). RPO: backups de volumen/PITR de Railway + respaldo lógico trimestral verificado.
- Salud: `/health` (app + DB) para uptime externo; no consume el límite global de tasa (`docs/seguridad-ddos.md`). Si `/health` da 503, revisa el Postgres de Railway antes que el servicio web. El arranque abre el puerto antes de migrar; si la base no responde, `/health` da 503 y el arranque reintenta la conexión cada 5 segundos hasta 12 intentos. Si `/health` da 200 pero las rutas dan 503, revisa en los logs `arranque_db_fallo` o `arranque_db_reintento`.
- Prueba trimestral: restauración en `restore_drill` (o un backup de Railway en un servicio de pruebas) + evidencia en `docs/respaldos-evidencia.md`.
