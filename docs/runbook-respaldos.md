# Respaldos Neon — runbook (multi-conjunto, plan gratis)

Neon gratis incluye restauración puntual (PITR). Este runbook suma un respaldo lógico verificable para evidencia SOC2.

## Hacer un respaldo

```powershell
$env:VIE_DATABASE_URL = "postgresql://...neon.tech/neondb?sslmode=require"
.\scripts\backup_neon.ps1
```

Guarda el `.sql.gz` fuera del repo (disco admin + copia). Nombra con fecha. No subas respaldos a Git.
El archivo es un gzip real, no un ZIP: se descomprime con `gunzip`/`zcat`, no con `Expand-Archive`. Si `pg_dump` falla, el script termina con error, borra el temporal y no escribe el mensaje `Respaldo:`. Tampoco sobrescribe un respaldo del mismo minuto: si repites, espera o mueve el archivo anterior.

## Probar la restauración (cada trimestre)

1. Crea una rama de Neon o una BD `neondb_test` vacía. Copia su connection string a `VIE_RESTORE_URL`.
2. Restaura ahí, nunca sobre producción: una restauración sobre producción es una operación destructiva y requiere aprobación explícita previa de un mantenedor humano por operación (ver [`AGENTS.md`](../AGENTS.md)).

   ```powershell
   $env:VIE_RESTORE_URL = "postgresql://.../neondb_test?sslmode=require"
   gzip -t .\backups\vie-YYYYMMDD-HHMM.sql.gz
   gunzip -c .\backups\vie-YYYYMMDD-HHMM.sql.gz | psql $env:VIE_RESTORE_URL
   ```

   `gzip -t` confirma que el archivo no está truncado; si falla, no lo restaures.
3. Levanta la app apuntando a la restaurada y verifica: login con el código de un conjunto, historial, una foto de paquete y una foto de soporte de documento (cifrada, visible solo a guarda/admin). Si es una base migrada, confirma que cada conjunto conserva sus datos.
4. Anota en `docs/respaldos-evidencia.md`: fecha, quién, tamaño, resultado, hallazgos.

## Qué cubre

- Caída lógica (borrado accidental, migración mala): respaldo lógico + PITR de Neon.
- Caída total: Render redeploya desde Git; la base se restaura desde el `.sql.gz` o PITR.
- Lo que no cubre el plan gratis: RPO/RTO formales, réplicas, logs >7 días. Suficiente para una organización pequeña con pocos conjuntos. Si crece a muchas organizaciones o conjuntos, sube de plan.
