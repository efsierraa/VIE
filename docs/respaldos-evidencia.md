# Evidencia de restauración (plantilla trimestral)

El respaldo es un `.sql.gz` gzip real. Antes de restaurar, verifica con `gzip -t`; luego ejecuta `gunzip -c <archivo> | psql "$VIE_RESTORE_URL"` sobre una base vacía.

| Fecha | Quién | Archivo | Destino prueba | Resultado | Hallazgos |
|---|---|---|---|---|---|
| YYYY-MM-DD | nombre | vie-YYYYMMDD-HHMM.sql.gz | neondb_test | OK / FALLÓ | … |

Pega salida de `psql` y capturas de la verificación (login, historial).
