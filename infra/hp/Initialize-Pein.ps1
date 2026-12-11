[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$PublicOrigin,
    [ValidateRange(1024,65535)][int]$HttpPort = 8089,
    [switch]$VoicePilot
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$peinRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$peinPrivate = Join-Path $peinRoot $(if ($VoicePilot) { '.cache/hp-voice' } else { '.cache/hp' })
$peinEnvironment = Join-Path $peinPrivate '.env.hp'
if (Test-Path -LiteralPath $peinEnvironment) {
    throw 'El entorno HP ya existe. Se conserva: no regenerar secretos de una base existente.'
}
if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
    throw 'Ejecutar este inicializador desde PowerShell de Windows en el servidor Tailscale.'
}
. (Join-Path $PSScriptRoot 'Pein.ps1')
if (-not (Test-PeinOrigin $PublicOrigin)) { throw 'Indica el origen HTTPS de Tailscale Serve, sin ruta ni credenciales.' }
if ($VoicePilot) {
    if (-not $PSBoundParameters.ContainsKey('HttpPort')) { $HttpPort = 8090 }
    if (([Uri]$PublicOrigin).Port -eq 443 -or $HttpPort -eq 8089) {
        throw 'Usa un puerto HTTPS y un puerto local distintos de los habituales de la instancia HP.'
    }
}

function New-PeinSecret {
    $buffer = New-Object byte[] 32
    $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generator.GetBytes($buffer) } finally { $generator.Dispose() }
    return ([BitConverter]::ToString($buffer)).Replace('-', '').ToLowerInvariant()
}
function ConvertTo-PeinBase64Url([byte[]]$Value) {
    return [Convert]::ToBase64String($Value).TrimEnd('=').Replace('+', '-').Replace('/', '_')
}
function New-PeinJwt([string]$Role, [string]$Secret) {
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $header = ConvertTo-PeinBase64Url ([Text.Encoding]::UTF8.GetBytes('{"alg":"HS256","typ":"JWT"}'))
    $claims = @{iss='supabase';role=$Role;iat=$now;exp=($now + 157680000)} | ConvertTo-Json -Compress
    $payload = ConvertTo-PeinBase64Url ([Text.Encoding]::UTF8.GetBytes($claims))
    $unsigned = "$header.$payload"
    $hmac = New-Object Security.Cryptography.HMACSHA256
    try {
        $hmac.Key = [Text.Encoding]::UTF8.GetBytes($Secret)
        $signature = ConvertTo-PeinBase64Url ($hmac.ComputeHash([Text.Encoding]::UTF8.GetBytes($unsigned)))
    } finally { $hmac.Dispose() }
    return "$unsigned.$signature"
}
function ConvertTo-PeinEnv([string]$Value) {
    if ($Value.Contains("`n") -or $Value.Contains("`r") -or $Value.Contains([char]0)) {
        throw 'Los valores del entorno deben ocupar una sola linea.'
    }
    $escaped = $Value.Replace('\', '\\').Replace('"', '\"').Replace('$', '$$')
    return '"' + $escaped + '"'
}

New-Item -ItemType Directory -Path $peinPrivate -Force | Out-Null
$peinSid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
& icacls.exe $peinPrivate /inheritance:r /grant:r "*${peinSid}:(OI)(CI)F" '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'No se pudieron restringir los permisos del directorio privado.' }

if ($VoicePilot) {
    $peinSmtpHost = '127.0.0.1'
    $peinSmtpPort = '1'
    $peinSmtpUser = ''
    $peinSmtpFrom = 'pilot@example.test'
    $peinSmtpSecure = New-Object Security.SecureString
} else {
    $peinSmtpHost = Read-Host 'Servidor SMTP real (nombre DNS, sin https://)'
    if ($peinSmtpHost -notmatch '^[a-zA-Z0-9.-]+$') { throw 'Host SMTP no valido.' }
    $peinSmtpPort = Read-Host 'Puerto SMTP (habitualmente 587)'
    if ($peinSmtpPort -notmatch '^\d+$' -or [int]$peinSmtpPort -lt 1 -or [int]$peinSmtpPort -gt 65535) { throw 'Puerto SMTP no valido.' }
    $peinSmtpUser = Read-Host 'Usuario SMTP (vacio solo para relay autorizado sin autenticacion)'
    $peinSmtpFrom = Read-Host 'Direccion de remitente autorizada para Pein'
    if ($peinSmtpFrom -notmatch '^[^\s@]+@[^\s@]+\.[^\s@]+$') { throw 'Remitente no valido.' }
    $peinSmtpSecure = Read-Host 'Secreto SMTP (oculto; vacio solo para relay autorizado)' -AsSecureString
}
$peinPointer = [IntPtr]::Zero
$peinValues = [ordered]@{}
try {
    $peinPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($peinSmtpSecure)
    $peinSmtpPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($peinPointer)
    $peinValues['PEIN_PUBLIC_ORIGIN'] = $PublicOrigin
    $peinValues['PEIN_HTTP_PORT'] = [string]$HttpPort
    foreach ($name in @('DB_ADMIN','AUTH_DB','REST_DB','STORAGE_DB','RUNTIME_DB','MIGRATOR_DB','WORKER_DB','REDIS')) {
        $peinValues["PEIN_${name}_PASSWORD"] = New-PeinSecret
    }
    foreach ($target in @(
        @('AUTH','supabase_auth_admin','AUTH_DB','postgres'),
        @('REST','authenticator','REST_DB','postgres'),
        @('STORAGE','supabase_storage_admin','STORAGE_DB','postgres'),
        @('RUNTIME','pein_runtime','RUNTIME_DB','postgresql+psycopg'),
        @('MIGRATION','pein_migrator','MIGRATOR_DB','postgresql+psycopg'),
        @('WORKER','pein_worker','WORKER_DB','postgresql+psycopg')
    )) {
        $peinValues['PEIN_' + $target[0] + '_DATABASE_URL'] = $target[3] + '://' + $target[1] + ':' + $peinValues['PEIN_' + $target[2] + '_PASSWORD'] + '@db:5432/postgres'
    }
    $peinValues['PEIN_REDIS_URL'] = 'redis://:' + $peinValues['PEIN_REDIS_PASSWORD'] + '@redis:6379/0'
    $peinValues['PEIN_JWT_SECRET'] = New-PeinSecret
    $peinValues['PEIN_ANON_KEY'] = New-PeinJwt 'anon' $peinValues['PEIN_JWT_SECRET']
    $peinValues['PEIN_SERVICE_ROLE_KEY'] = New-PeinJwt 'service_role' $peinValues['PEIN_JWT_SECRET']
    $peinValues['PEIN_SMTP_HOST'] = $peinSmtpHost
    $peinValues['PEIN_SMTP_PORT'] = $peinSmtpPort
    $peinValues['PEIN_SMTP_USER'] = $peinSmtpUser
    $peinValues['PEIN_SMTP_PASSWORD'] = $peinSmtpPassword
    $peinValues['PEIN_SMTP_FROM'] = $peinSmtpFrom
    $peinValues['PEIN_LLM_PROVIDER'] = 'fake'
    $peinValues['PEIN_STT_PROVIDER'] = 'fake'
    $peinValues['PEIN_TTS_PROVIDER'] = 'fake'
    if ($VoicePilot) { $peinValues['PEIN_REALTIME_VOICE_ORGANIZATIONS'] = '[]' }
    $peinLines = @('# Private HP environment. Never print, commit, or copy from development.')
    $peinLines += @($peinValues.GetEnumerator() | ForEach-Object { $_.Key + '=' + (ConvertTo-PeinEnv ([string]$_.Value)) })
    [IO.File]::WriteAllText($peinEnvironment, (($peinLines -join "`n") + "`n"), (New-Object Text.UTF8Encoding $false))
    if ($VoicePilot) {
        Write-Output 'Entorno aislado de voz creado con secretos propios y piloto desactivado.'
    } else {
        Write-Output 'Entorno HP creado con secretos nuevos, permisos restringidos y proveedores fake. No se ha arrancado ningun contenedor.'
    }
} finally {
    if ($peinPointer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($peinPointer) }
    $peinSmtpPassword = $null
    $peinValues.Clear()
    $peinSmtpSecure.Dispose()
}
