# Dot-source from the repository root: . .\infra\hp\Pein.ps1
param([ValidateSet('pein-hp','pein-hp-recovery','pein-hp-voice')][string]$ProjectName = 'pein-hp')
$script:PeinRepository = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$script:PeinProject = $ProjectName

function Test-PeinOrigin([string]$Origin) {
    $uri = $null
    return ([Uri]::TryCreate($Origin, [UriKind]::Absolute, [ref]$uri) -and
        $uri.Scheme -eq 'https' -and $uri.Host -match '^[a-z0-9.-]+\.ts\.net$' -and
        -not $uri.UserInfo -and -not $uri.Query -and -not $uri.Fragment -and
        $uri.AbsolutePath -eq '/' -and $Origin -eq $uri.GetLeftPart([UriPartial]::Authority))
}

function Pein {
    $peinCommand = @($args)
    $peinPilot = $script:PeinProject -eq 'pein-hp-voice'
    $peinEnvironment = Join-Path $script:PeinRepository $(if ($peinPilot) { '.cache/hp-voice/.env.hp' } else { '.cache/hp/.env.hp' })
    if (-not (Test-Path -LiteralPath $peinEnvironment)) { throw 'Inicializa el entorno privado del HP primero.' }
    $peinSha = (& git -C $script:PeinRepository rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $peinSha -notmatch '^[a-f0-9]{40}$') { throw 'No se pudo verificar el commit local.' }
    $peinPrevious = $env:PEIN_CODE_SHA
    try {
        $env:PEIN_CODE_SHA = $peinSha
        $compose = @('--project-name', $script:PeinProject, '--env-file', $peinEnvironment, '-f', (Join-Path $script:PeinRepository 'infra/hp/compose.yaml'))
        if ($peinPilot) { $compose += @('-f', (Join-Path $script:PeinRepository 'infra/hp/compose.voice.yaml')) }
        & docker compose @compose @peinCommand
        if ($LASTEXITCODE -ne 0) { throw 'Docker Compose de Pein ha fallado. Detener este paso y revisar el estado.' }
    } finally { $env:PEIN_CODE_SHA = $peinPrevious }
}
