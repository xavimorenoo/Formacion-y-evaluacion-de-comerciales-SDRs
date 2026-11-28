[CmdletBinding()]
param([ValidateSet('pein-hp','pein-hp-recovery')][string]$ProjectName = 'pein-hp')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Pein.ps1') -ProjectName $ProjectName
# Capture resolved secrets in memory. Never print Compose config or --environment.
$peinConfig = (Pein config --format json | Out-String) | ConvertFrom-Json
try {
    foreach ($service in $peinConfig.services.PSObject.Properties) {
        $ports = @($service.Value.PSObject.Properties | Where-Object Name -eq 'ports' | ForEach-Object Value)
        if ($service.Name -ne 'web' -and $ports.Count) { throw 'Solo web puede publicar puertos.' }
        foreach ($port in $ports) {
            if ($port.host_ip -ne '127.0.0.1' -or $port.target -ne 8080) { throw 'Entrada web fuera de localhost.' }
        }
    }
    if (@($peinConfig.services.web.ports).Count -ne 1) { throw 'Se requiere una unica entrada web.' }
    if (-not $peinConfig.networks.private.internal) { throw 'La red de datos debe ser interna.' }
    if ($peinConfig.services.api.environment.PEIN_ENVIRONMENT -ne 'production') { throw 'La API debe utilizar modo production.' }
    $origin = $peinConfig.services.api.environment.PEIN_SUPABASE_URL
    if (-not (Test-PeinOrigin $origin)) { throw 'Origen HTTPS de Tailscale Serve no valido.' }
    if ($peinConfig.services.auth.environment.GOTRUE_JWT_ISSUER -ne ($origin + '/auth/v1')) { throw 'Issuer Auth incoherente.' }
    if ($peinConfig.services.auth.environment.GOTRUE_SITE_URL -ne $origin -or
        $peinConfig.services.auth.environment.GOTRUE_URI_ALLOW_LIST -ne ($origin + '/login')) {
        throw 'Las redirecciones Auth deben usar el origen HTTPS de Pein.'
    }
    foreach ($name in @('api','worker')) {
        $keys = @($peinConfig.services.$name.environment.PSObject.Properties.Name)
        foreach ($forbidden in @('PEIN_DB_ADMIN_PASSWORD','PEIN_MIGRATION_DATABASE_URL','PEIN_SERVICE_ROLE_KEY','PEIN_JWT_SECRET')) {
            if ($keys -contains $forbidden) { throw 'Credencial administrativa en un servicio de peticiones.' }
        }
    }
    Write-Output ('Compose valido: proyecto ' + $ProjectName + '; ' + @($peinConfig.services.PSObject.Properties).Count + ' servicios; solo web en 127.0.0.1:' + $peinConfig.services.web.ports[0].published + '; secretos sin imprimir.')
} finally { $peinConfig = $null }
