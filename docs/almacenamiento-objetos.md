# Almacenamiento de objetos (S3 / Cloudflare R2 / MinIO) y caché de logos

## Propósito y alcance

En despliegues pequeños VIE guarda fotos de paquetes (`Package.photo`), fotos de
soporte de documento (`DocumentEvidencePhoto.image`) y logos (`MarcaLogo.imagen`)
como columnas `bytea` diferidas en PostgreSQL. Al escalar a cientos de miles de
conjuntos, esos binarios inflan TOAST, WAL y respaldos.

El módulo [`app/almacenamiento.py`](../app/almacenamiento.py) permite mover esos
binarios a cualquier bucket compatible con S3 (Cloudflare R2, AWS S3, MinIO,
Backblaze B2) usando AWS Signature Version 4 sobre `httpx`, sin añadir `boto3`
ni nuevas dependencias transitivas (issue #467).

```mermaid
flowchart LR
  App["VIE (FastAPI)"] -->|"PII: cifrar Fernet/enc:v1:<br/>+ guard anti-magic-bytes"| SigV4["SigV4 sobre httpx<br/>(follow_redirects=False)"]
  SigV4 --> Bucket["Bucket S3 / R2<br/>pkg/ · doc/ · logo/"]
  App -->|"Lectura dual:<br/>storage_key → bytea"| DB["PostgreSQL<br/>storage_key + storage_delete_queue"]
  Maint["Mantenimiento cada 6 h"] -->|"Reintenta DELETE con backoff"| Bucket
```

## Variables de entorno

| Variable | Descripción | Por defecto |
|---|---|---|
| `VIE_STORAGE_BACKEND` | `db` (base de datos) o `s3` (Object Storage para escrituras nuevas) | `db` |
| `VIE_S3_ENDPOINT` | URL del servicio S3/R2 (`https://...` obligatorio en producción) | vacío |
| `VIE_S3_BUCKET` | Nombre del bucket | vacío |
| `VIE_S3_REGION` | Región SigV4 (`auto` para Cloudflare R2, `us-east-1`, etc.) | `auto` |
| `VIE_S3_ACCESS_KEY_ID` | Clave de acceso del bucket | vacío |
| `VIE_S3_SECRET_ACCESS_KEY` | Secreto del bucket | vacío |
| `VIE_S3_PREFIX` | Prefijo opcional dentro del bucket (`[a-z0-9_-]`, máx. 40) | vacío |
| `VIE_S3_TIMEOUT_MS` | Timeout HTTP por operación en ms (`500` a `30000`) | `5000` |
| `VIE_STORAGE_CDN_URL` | Origen HTTPS puro opcional para logos no-PII (se añade a CSP `img-src`) | vacío |

## Garantías de seguridad y privacidad

1. **Cifrado PII previo a la subida:**
   - `Package.photo` se cifra con `pii.cifrar_bytes()` (`enc:v1:`) antes del
     `PUT`.
   - `DocumentEvidencePhoto.image` se cifra con `evidencia_foto.cifrar_foto_documento()`
     (token Fernet `gAAAAA...`) antes del `PUT`.
   - `verificar_cifrado_pii_obligatorio()` rechaza en runtime cualquier payload
     que comience por cabeceras de imagen en claro (`JPEG`, `PNG`, `WebP`,
     `GIF`, `BMP`) o que carezca del prefijo cifrado esperado.
2. **Sin PII en CDN:** `VIE_STORAGE_CDN_URL` está prohibido para fotos de
   paquetes y documentos de identidad. Esas fotos siempre pasan por endpoints
   autenticados con `Cache-Control: private, no-store` y
   `X-Content-Type-Options: nosniff`.
3. **Rotación de `VIE_PII_KEY`:** `_migrar_pii()` en `app/main.py` también
   re-cifra las fotos de paquetes alojadas en `packages.photo_storage_key`
   cuando `VIE_S3_*` está configurado.
4. **Purga y retención sin blobs huérfanos:** todas las rutas de borrado
   (`limpiar_fotos_vencidas`, `limpiar_fotos_documento_vencidas`,
   `purgar_visitas_antiguas`, `purgar_paquetes_antiguos`, cancelación manual,
   `retencion_suscripciones`, `pruebas_gratuitas` y reemplazo de `MarcaLogo`)
   registran las claves en `storage_delete_queue` **dentro de la misma
   transacción SQL**. El mantenimiento periódico procesa la cola con reintentos
   y backoff exponencial hasta confirmar el `DELETE` en el bucket.
5. **Caché de logos con `ETag`/`304`:** `/marca/logo`,
   `/marca/logo/organizacion`, `/plataforma/organizaciones/{id}/logo` y
   `/reclamo/{token}/logo` emiten `ETag: "<sha256>"` y responden `304 Not Modified`
   **solo después de autenticar y validar la pertenencia al conjunto o token**
   (sin oráculo de existencia de hashes), conservando `Vary: Cookie` en logos
   privados.

## Migración de binarios existentes (backfill)

1. Revisa cuántos binarios siguen solo en la base de datos (dry-run):
   ```bash
   uv run python scripts/migrar_blobs_storage.py
   ```
2. Sube por lotes manteniendo copia en BD (verificación inicial sin borrar):
   ```bash
   uv run python scripts/migrar_blobs_storage.py --aplicar --lote 200
   ```
3. Cuando verifiques las lecturas en producción, libera las columnas `bytea` de
   los lotes siguientes:
   ```bash
   uv run python scripts/migrar_blobs_storage.py --aplicar --limpiar-bd --lote 200
   ```

## Plan de reversión (rollback)

> [!WARNING]
> Cambiar `VIE_STORAGE_BACKEND=db` vuelve a escribir los binarios **nuevos** en
> PostgreSQL, pero los objetos ya guardados con `storage_key` dependen de la
> lectura dual. **Conserva configuradas las variables `VIE_S3_*` mientras
> existan filas con `storage_key` vigente** (hasta repatriar los objetos o hasta
> que venzan sus plazos de retención de 30 días / 12 meses).
