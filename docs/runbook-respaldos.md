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

## Cifrado de PII y claves (#263)

Los respaldos de la base heredan el cifrado de columna descrito en [`docs/pii.md`](pii.md): el volcado contiene tokens `enc:v1:` y HMAC ciegos, no PII reversible en claro. Aun así, el archivo `.sql.gz` puede contener seudónimos, UUID, conteos y estructura; si sale del servidor, cífralo antes de salir (por ejemplo con `age` o `gpg`) y guarda la clave de cifrado aparte del respaldo.

Para restaurar y levantar la app necesitas la misma `VIE_PII_KEY` (o la anterior en `VIE_PII_KEY_PREVIA` si estás en medio de una rotación). Guarda la clave en el gestor de secretos del operador, nunca junto al respaldo ni en Git. Si falta la clave o es incorrecta, el arranque falla de forma explícita en vez de devolver datos incorrectos. Tras una rotación, verifica login y un registro con PII antes de retirar `VIE_PII_KEY_PREVIA`; el procedimiento está en [`docs/pii.md`](pii.md) y el script es `scripts/rotar_clave_pii.py`.

## Qué cubre

- Caída lógica (borrado accidental, migración mala): respaldo lógico + PITR de Neon.
- Caída total: Render redeploya desde Git; la base se restaura desde el `.sql.gz` o PITR.
- Lo que no cubre el plan gratis: RPO/RTO formales, réplicas, logs >7 días. Suficiente para una organización pequeña con pocos conjuntos. Si crece a muchas organizaciones o conjuntos, sube de plan.
