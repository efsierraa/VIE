# Runbook: monitoreo de secuencias `INT4` y migración a `BIGINT`

## Propósito y alcance

Las tablas de mayor volumen de VIE (`visits`, `packages`, `notification_logs`,
`pool_access`, `edit_logs` y `asistente_uso_evento`) nacieron con llaves
primarias `INTEGER` (`INT4`, máximo `2,147,483,647`). Aunque las tareas de
retención purgan registros antiguos, las secuencias de PostgreSQL nunca
retroceden.

VIE nunca ejecuta `ALTER TABLE ... ALTER COLUMN id TYPE bigint` automáticamente
al arrancar en `_ensure_schema()`: esa operación reescribe la tabla completa
bajo `ACCESS EXCLUSIVE LOCK` y detendría la portería. En su lugar, este runbook
define el monitoreo automático y el procedimiento controlado en ventana de
mantenimiento (issue #467).

- **Actores:** mantenedor humano (aprueba y ejecuta la ventana) y el servicio
  de mantenimiento de VIE (monitorea secuencias cada 6 horas).
- **Requisitos previos:** respaldo lógico verificado siguiendo
  [`docs/runbook-respaldos.md`](runbook-respaldos.md) y aprobación humana
  explícita por operación.

```mermaid
flowchart TD
  A["Mantenimiento periódico (cada 6 h)<br/>o GET /api/plataforma/secuencias"] --> B{"Consumo INT4"}
  B -- "< 25 %" --> C["Estado ok: sin acción"]
  B -- "25 % – 49,9 %" --> D["Advertencia en logs (WARNING)<br/>Planificar ventana de mantenimiento"]
  B -- ">= 50 %" --> E["Crítico en logs (ERROR)<br/>Priorizar migración a BIGINT"]
  D --> F["1. Respaldo verificado<br/>docs/runbook-respaldos.md"]
  E --> F
  F --> G["2. Dry-run: scripts/migrar_bigint.py<br/>Revisar PK + secuencias + FKs"]
  G --> H["3. Aprobación humana y ventana corta<br/>--aplicar --confirmar-ventana-mantenimiento"]
  H --> I["4. Verificar estado 'migrada' en<br/>GET /api/plataforma/secuencias"]
```

## 1. Monitoreo en solo lectura

Existen tres formas equivalentes de consultar el consumo sin tomar locks sobre
las tablas operativas:

1. **Logs estructurados automáticos:** el barrido periódico de mantenimiento
   (`_ejecutar_mantenimiento_operativo` en `app/main.py`) llama a
   `monitoreo_escala.registrar_alerta_secuencias(db)` y emite:
   - `secuencias_int4_ok` (`INFO`) cuando todas están bajo el 25 % o ya
     migradas;
   - `secuencia_int4_advertencia` (`WARNING`) al llegar al **25 %**;
   - `secuencia_int4_critica` (`ERROR`) al llegar al **50 %**.
2. **API autenticada de plataforma (solo `superadmin`):**
   `GET /api/plataforma/secuencias` devuelve el porcentaje y valor actual de
   cada secuencia junto con el estado del limitador (`memoria` o `redis`). Esta
   ruta nunca se expone en `/health`.
3. **CLI local o de tarea puntual:**
   ```bash
   uv run python scripts/migrar_bigint.py --solo-estado
   ```

## 2. Revisar el plan en dry-run

Antes de cualquier cambio, ejecuta el script sin `--aplicar`. Inspecciona cada
tabla, su secuencia y **todas las columnas FK dependientes** (por ejemplo
`notification_logs.package_id`, `package_document_checks.package_id` o
`pool_access.acompanante_acceso_id`) para no dejar una FK en `INT4` apuntando a
una PK en `BIGINT`:

```bash
uv run python scripts/migrar_bigint.py
```

Para inspeccionar una sola tabla:

```bash
uv run python scripts/migrar_bigint.py --tabla visits
```

## 3. Ejecutar la migración (requiere aprobación humana)

1. Genera y verifica un respaldo reciente según
   [`docs/runbook-respaldos.md`](runbook-respaldos.md).
2. Anuncia una ventana breve de mantenimiento si la tabla supera varios
   millones de filas (o aplica tabla por tabla con `--tabla`).
3. Ejecuta el script con ambos flags explícitos y un `lock_timeout` acotado:
   ```bash
   uv run python scripts/migrar_bigint.py \
     --tabla visits \
     --lock-timeout-ms 5000 \
     --aplicar \
     --confirmar-ventana-mantenimiento
   ```
   El script adquiere `LOCK_DDL_ESQUEMA` (`advisory_lock_pg`), aplica
   `SET LOCAL lock_timeout = '5000ms'` por tabla y sus FKs, y falla rápido sin
   encolar tráfico si encuentra contención prolongada.

## 4. Verificación y reversión

- **Verificación:** ejecuta `uv run python scripts/migrar_bigint.py --solo-estado`
  o consulta `GET /api/plataforma/secuencias` y confirma `"tipo_columna": "bigint"`
  y `"estado": "migrada"` para cada tabla intervenida.
- **Reversión:** bajar de `BIGINT` a `INT4` reescribe la tabla de nuevo y es
  imposible si algún ID ya superó `2,147,483,647`. Si ocurre una anomalía
  durante la ventana, restaura el respaldo previo siguiendo
  [`docs/runbook-respaldos.md`](runbook-respaldos.md).

## Alternativa expand-contract para tablas muy grandes

Si una tabla ya contiene decenas de millones de filas y no tolera la reescritura
de `ALTER COLUMN` ni en ventana nocturna, aplica el patrón expand-contract
manual:

1. Agregar columna `id_big BIGINT` nula y trigger `BEFORE INSERT OR UPDATE` que
   copie `id` → `id_big`.
2. Rellenar `id_big` en lotes acotados (p. ej. 50 000 filas por transacción).
3. Crear índice `UNIQUE CONCURRENTLY` sobre `id_big` y `CHECK (id_big IS NOT NULL) NOT VALID` + `VALIDATE CONSTRAINT`.
4. En una transacción corta de cambio de nombres, reemplazar la PK, las FKs y
   la secuencia asociada a `BIGINT`.
