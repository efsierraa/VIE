<#
.SYNOPSIS
Respaldo lógico de Postgres (Railway) con pg_dump. Guarda un .sql.gz con fecha.

.DESCRIPTION
Requiere pg_dump en PATH y $env:VIE_DATABASE_URL con la URL de Postgres (por ejemplo DATABASE_PUBLIC_URL de Railway o una conexión local por túnel).
El archivo es gzip real (compatible con gunzip/zcat), no un ZIP.
No sobrescribe un respaldo existente: si ya hay uno para ese minuto, falla.
Evidencia SOC2/CC: guarda el archivo + anota la prueba trimestral en docs/respaldos-evidencia.md

.PARAMETER Destino
Carpeta donde se escribe el respaldo. Por defecto .\backups

.EXAMPLE
$env:VIE_DATABASE_URL = "postgresql://usuario:clave@host:puerto/basedatos"
.\scripts\backup_postgres.ps1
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

if (-not $env:VIE_DATABASE_URL) { throw "Define VIE_DATABASE_URL antes (connection string de Postgres)." }
New-Item -ItemType Directory -Path $Destino -Force | Out-Null
$fecha = Get-Date -Format "yyyyMMdd-HHmm"
$archivo = Join-Path $Destino "vie-$fecha.sql.gz"
if (Test-Path -LiteralPath $archivo) {
    throw "Ya existe $archivo; renómbralo o espera al siguiente minuto antes de repetir el respaldo."
}
$tempDir = [System.IO.Path]::GetTempPath()
$tmp = Join-Path $tempDir ([guid]::NewGuid().ToString("N") + ".sql")
$gzTmp = Join-Path $tempDir ([guid]::NewGuid().ToString("N") + ".tmp")
$conservarGzTmp = $false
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
    try {
        [System.IO.File]::Move($gzTmp, $archivo)
    } catch {
        $conservarGzTmp = $true
        throw "No se pudo publicar $archivo; el respaldo comprimido queda en $gzTmp. Muévelo a mano."
    }
} catch {
    $mensaje = "Respaldo falló: $($_.Exception.Message)"
    throw (New-Object System.Exception($mensaje, $_.Exception))
} finally {
    Remove-Temporal $tmp -EnClaro
    if (-not $conservarGzTmp) {
        Remove-Temporal $gzTmp
    }
}
Write-Output "Respaldo: $archivo"
Write-Output "Restaura solo en una base de pruebas vacía; sobre producción exige aprobación explícita previa del mantenedor humano por operación (AGENTS.md):"
Write-Output "  `$env:VIE_RESTORE_URL = 'postgresql://usuario:clave@host:puerto/restore_drill'"
Write-Output "  gunzip -c `"$archivo`" | psql `$env:VIE_RESTORE_URL"
