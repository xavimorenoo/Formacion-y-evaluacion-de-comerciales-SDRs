[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$DestinationDirectory,
    [ValidateSet('pein-hp','pein-hp-recovery')][string]$ProjectName = 'pein-hp'
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Pein.ps1') -ProjectName $ProjectName
$peinDestination = [IO.Path]::GetFullPath($DestinationDirectory)
if (-not (Test-Path -LiteralPath $peinDestination -PathType Container)) { throw 'El directorio de destino debe existir en el disco externo preparado.' }
if ($peinDestination.StartsWith($script:PeinRepository, [StringComparison]::OrdinalIgnoreCase)) { throw 'La copia debe salir del repositorio.' }
$peinBackup = Join-Path $peinDestination ('pein-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [Guid]::NewGuid().ToString('N').Substring(0,8))
if (Test-Path -LiteralPath $peinBackup) { throw 'El destino ya existe; no se sobrescribe.' }
New-Item -ItemType Directory -Path $peinBackup | Out-Null
$peinServices = @('web','api','worker','auth','storage','rest','redis')
$peinRunning = @(Pein ps --services --status running | Where-Object {$_ -in $peinServices})
$peinDump = '/tmp/pein-' + [Guid]::NewGuid().ToString('N')
$peinSucceeded = $false
try {
    # Keep PostgreSQL online; quiesce all application writers before the SQL snapshot.
    Pein stop -t 120 @peinServices
    Pein run --rm --no-deps db-init python /ops/operations.py inventory | Out-File -LiteralPath (Join-Path $peinBackup 'row-counts.json') -Encoding utf8
    Pein exec -T db pg_dump -U supabase_admin -d postgres --format custom --create --file ($peinDump + '.dump')
    Pein exec -T db pg_dumpall -U supabase_admin --roles-only --no-role-passwords --file ($peinDump + '-roles.sql')
    Pein cp ('db:' + $peinDump + '.dump') (Join-Path $peinBackup 'postgres.dump')
    Pein cp ('db:' + $peinDump + '-roles.sql') (Join-Path $peinBackup 'roles-no-passwords.sql')
    foreach ($volume in @('storage-data','redis-data','db-config')) {
        # Check the existing, project-owned volume before Docker could create one.
        $volumeName = $script:PeinProject + '_' + $volume
        $labelsJson = & docker volume inspect $volumeName --format '{{json .Labels}}'
        if ($LASTEXITCODE -ne 0) { throw 'No existe el volumen de Pein que se iba a copiar.' }
        $labels = $labelsJson | ConvertFrom-Json
        if ($labels.'com.docker.compose.project' -ne $script:PeinProject) { throw 'Volumen inesperado. Se cancela la copia.' }
        & docker run --rm --network none --entrypoint tar --volume "${volumeName}:/source:ro" --volume "${peinBackup}:/backup" public.ecr.aws/supabase/postgres:17.11.0.003@sha256:7374d196da7e301512cc5329e18040e0f7bb856287b323777cdadecccbc6c7e4 -czf ('/backup/' + $volume + '.tgz') -C /source .
        if ($LASTEXITCODE -ne 0) { throw 'No se pudo archivar un volumen.' }
    }
    Copy-Item -LiteralPath (Join-Path $script:PeinRepository '.cache/hp/.env.hp') -Destination (Join-Path $peinBackup '.env.hp')
    $sha = (& git -C $script:PeinRepository rev-parse HEAD).Trim()
    [IO.File]::WriteAllText((Join-Path $peinBackup 'code-sha.txt'), ($sha + "`n"))
    Pein images --format json | Out-File -LiteralPath (Join-Path $peinBackup 'images.json') -Encoding utf8
    Get-ChildItem -LiteralPath $peinBackup -File | Get-FileHash -Algorithm SHA256 | Select-Object @{n='File';e={Split-Path -Leaf $_.Path}},Hash | ConvertTo-Json | Out-File -LiteralPath (Join-Path $peinBackup 'sha256.json') -Encoding utf8
    $peinSucceeded = $true
} finally {
    # Specific temporary files only. Never remove a persistent volume.
    try { Pein exec -T db rm -f ($peinDump + '.dump') ($peinDump + '-roles.sql') } catch { Write-Warning 'Revisar los dos archivos temporales de esta copia en /tmp de db.' }
    if ($peinRunning.Count) { Pein start @peinRunning }
}
if ($peinSucceeded) {
    Write-Output ('Exportacion creada en ' + $peinBackup + '. No acredita cifrado, restauracion ni proteccion completada.')
}
