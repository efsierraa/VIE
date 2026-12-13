<#
.SYNOPSIS
Respaldo lógico de Neon (Postgres) con pg_dump. Guarda un .sql.gz con fecha.

.DESCRIPTION
Requiere pg_dump en PATH y $env:VIE_DATABASE_URL con sslmode=require.
El archivo es gzip real (compatible con gunzip/zcat), no un ZIP.
Evidencia SOC2/CC: guarda el archivo + anota la prueba trimestral en docs/respaldos-evidencia.md

.PARAMETER Destino
Carpeta donde se escribe el respaldo. Por defecto .\backups

.EXAMPLE
$env:VIE_DATABASE_URL = "postgresql://...neon.tech/neondb?sslmode=require"
.\scripts\backup_neon.ps1
#>
param([string]$Destino = ".\backups")
$ErrorActionPreference = "Stop"
if (-not $env:VIE_DATABASE_URL) { throw "Define VIE_DATABASE_URL antes (connection string de Neon)." }
New-Item -ItemType Directory -Path $Destino -Force | Out-Null
$fecha = Get-Date -Format "yyyyMMdd-HHmm"
$archivo = Join-Path $Destino "vie-$fecha.sql.gz"
# pg_dump a texto plano y luego gzip real (compatible con gunzip/zcat)
$tmp = Join-Path $Destino "vie-$fecha.sql"
$gzTmp = "$archivo.tmp"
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
    Move-Item -LiteralPath $gzTmp -Destination $archivo -Force
} catch {
    Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $gzTmp -Force -ErrorAction SilentlyContinue
    throw
}
try {
    Remove-Item -LiteralPath $tmp -Force -ErrorAction Stop
} catch {
    [Console]::Error.WriteLine("Aviso: no se pudo borrar el temporal $tmp (contiene el volcado en claro); bórralo a mano.")
}
Write-Output "Respaldo: $archivo"
Write-Output "Restaura (prueba en BD vacía, NUNCA sobre producción sin ventana):"
Write-Output "  `$env:VIE_RESTORE_URL = 'postgresql://.../neondb_test?sslmode=require'"
Write-Output "  gunzip -c `"$archivo`" | psql `$env:VIE_RESTORE_URL"
