<#
.SYNOPSIS
Respaldo lógico de Neon (Postgres) con pg_dump. Guarda un .sql.gz con fecha.

.DESCRIPTION
Requiere pg_dump en PATH y $env:VIE_DATABASE_URL con sslmode=require.
El archivo es gzip real (compatible con gunzip/zcat), no un ZIP.
No sobrescribe un respaldo existente: si ya hay uno para ese minuto, falla.
Evidencia SOC2/CC: guarda el archivo + anota la prueba trimestral en docs/respaldos-evidencia.md

.PARAMETER Destino
Carpeta donde se escribe el respaldo. Por defecto .\backups

.EXAMPLE
$env:VIE_DATABASE_URL = "postgresql://...neon.tech/neondb?sslmode=require"
.\scripts\backup_neon.ps1
#>
param([string]$Destino = ".\backups")
$ErrorActionPreference = "Stop"

function Remove-Temporal([string]$Ruta, [switch]$EnClaro) {
    if (-not (Test-Path -LiteralPath $Ruta)) { return }
    try {
        Remove-Item -LiteralPath $Ruta -Force -ErrorAction Stop
    } catch {
        $detalle = if ($EnClaro) { " (contiene el volcado en claro)" } else { "" }
        Write-Warning "No se pudo borrar el temporal $Ruta$detalle; bórralo a mano."
    }
}

if (-not $env:VIE_DATABASE_URL) { throw "Define VIE_DATABASE_URL antes (connection string de Neon)." }
New-Item -ItemType Directory -Path $Destino -Force | Out-Null
$fecha = Get-Date -Format "yyyyMMdd-HHmm"
$archivo = Join-Path $Destino "vie-$fecha.sql.gz"
if (Test-Path -LiteralPath $archivo) {
    throw "Ya existe $archivo; renómbralo o espera al siguiente minuto antes de repetir el respaldo."
}
$tmp = Join-Path $Destino "vie-$fecha.sql"
$gzTmp = "$archivo.$PID.tmp"
$temporales = @(Get-ChildItem -LiteralPath $Destino -Filter "vie-*.sql.gz.*.tmp" -File -ErrorAction SilentlyContinue)
foreach ($temporal in $temporales) {
    Write-Warning "Temporal de un respaldo interrumpido: $($temporal.FullName); bórralo a mano."
}
# pg_dump a texto plano y luego gzip real (compatible con gunzip/zcat)
try {
    & pg_dump $env:VIE_DATABASE_URL -f $tmp
    if ($LASTEXITCODE -ne 0) {
        throw "pg_dump falló con código $LASTEXITCODE; no se generó respaldo."
    }
    $entrada = [System.IO.File]::OpenRead($tmp)
    try {
        $salida = [System.IO.File]::Create($gzTmp)
        try {
            $gzip = New-Object System.IO.Compression.GZipStream($salida, [System.IO.Compression.CompressionMode]::Compress)
            try {
                $entrada.CopyTo($gzip)
            } finally {
                $gzip.Dispose()
            }
        } finally {
            $salida.Dispose()
        }
    } finally {
        $entrada.Dispose()
    }
    Move-Item -LiteralPath $gzTmp -Destination $archivo
} finally {
    Remove-Temporal $tmp -EnClaro
    Remove-Temporal $gzTmp
}
Write-Output "Respaldo: $archivo"
Write-Output "Restaura (prueba en BD vacía, NUNCA sobre producción sin ventana):"
Write-Output "  `$env:VIE_RESTORE_URL = 'postgresql://.../neondb_test?sslmode=require'"
Write-Output "  gunzip -c `"$archivo`" | psql `$env:VIE_RESTORE_URL"
