[CmdletBinding()]
param([ValidateSet('pein-hp','pein-hp-recovery','pein-hp-voice')][string]$ProjectName = 'pein-hp')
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
    if ($ProjectName -eq 'pein-hp-voice') {
        if (-not $peinConfig.networks.voice.internal) { throw 'La red de inferencia debe ser interna.' }
        foreach ($name in @('voice-provider','voice-vllm','voice-whisper','voice-whisper-pcm','voice-piper')) {
            $networks = @($peinConfig.services.$name.networks.PSObject.Properties.Name)
            if ($networks.Count -ne 1 -or $networks[0] -ne 'voice') {
                throw 'Un servicio de inferencia comparte una red ajena al piloto.'
            }
        }
        if ($peinConfig.services.api.environment.PEIN_PROVIDER_CA_FILE -ne '/run/pein-voice/ca.pem') {
            throw 'Falta la CA privada en la API del piloto.'
        }
        if ($peinConfig.services.api.environment.PEIN_VOICE_EMBEDDINGS_BASE_URL -ne 'https://voice-provider:8443/v1' -or
            $peinConfig.services.api.environment.PEIN_VOICE_EMBEDDINGS_MODEL -ne 'multilingual-e5-small') {
            throw 'El selector del piloto debe utilizar e5-small en la pasarela privada.'
        }
    }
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
