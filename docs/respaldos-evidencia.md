# Evidencia de restauración (plantilla trimestral)

El respaldo es un `.sql.gz` gzip real. Antes de restaurar, verifica con `gzip -t`; luego ejecuta `gunzip -c <archivo> | psql "$VIE_RESTORE_URL"` sobre una base vacía. Restaurar sobre producción es una operación destructiva que requiere aprobación explícita previa de un mantenedor humano por operación (ver [`AGENTS.md`](../AGENTS.md)).

| Fecha | Quién | Archivo | Destino prueba | Resultado | Hallazgos |
|---|---|---|---|---|---|
| YYYY-MM-DD | nombre | vie-YYYYMMDD-HHMM.sql.gz | neondb_test | OK / FALLÓ | … |

Pega salida de `psql` y capturas de la verificación (login, historial).
