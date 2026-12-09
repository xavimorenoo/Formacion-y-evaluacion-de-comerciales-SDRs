[CmdletBinding()]
param([switch]$CertificatesOnly)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$private = Join-Path $repo '.cache/hp-voice'
if (-not (Test-Path -LiteralPath (Join-Path $private '.env.hp') -PathType Leaf)) {
    throw 'Inicializa primero el entorno de pruebas con Initialize-Pein.ps1 -VoicePilot.'
}

$opensslCommand = Get-Command openssl.exe -ErrorAction SilentlyContinue
if ($opensslCommand) {
    $opensslPath = $opensslCommand.Source
} else {
    $gitPath = (Get-Command git.exe).Source
    $opensslPath = Join-Path (Split-Path (Split-Path $gitPath)) 'usr/bin/openssl.exe'
}
if (-not (Test-Path -LiteralPath $opensslPath -PathType Leaf)) {
    throw 'OpenSSL no está disponible. Se puede usar la copia incluida en Git para Windows.'
}

function Invoke-VoiceOpenSsl {
    & $opensslPath @args
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo preparar o verificar el TLS privado del piloto.' }
}

$pki = Join-Path $private 'pki'
if (-not (Test-Path -LiteralPath $pki)) {
    $staging = Join-Path $private ('pki-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $staging | Out-Null
    $certificates = @('ca.pem','server.pem','server.key')
    $intermediate = @('ca.key','server.csr','server.ext')
    try {
        $ca = Join-Path $staging 'ca.pem'
        $caKey = Join-Path $staging 'ca.key'
        $leaf = Join-Path $staging 'server.pem'
        $leafKey = Join-Path $staging 'server.key'
        $request = Join-Path $staging 'server.csr'
        $extensions = Join-Path $staging 'server.ext'
        @(
            'basicConstraints=critical,CA:FALSE'
            'keyUsage=critical,digitalSignature,keyEncipherment'
            'extendedKeyUsage=serverAuth'
            'subjectAltName=DNS:voice-provider'
        ) | Set-Content -LiteralPath $extensions -Encoding ASCII
        Invoke-VoiceOpenSsl req -quiet -x509 -newkey rsa:3072 -nodes -days 365 -subj '/CN=Pein Voice Pilot CA' -addext 'basicConstraints=critical,CA:TRUE,pathlen:0' -addext 'keyUsage=critical,keyCertSign,cRLSign' -keyout $caKey -out $ca
        Invoke-VoiceOpenSsl req -quiet -new -newkey rsa:3072 -nodes -subj '/CN=voice-provider' -keyout $leafKey -out $request
        $serial = '0x' + [Guid]::NewGuid().ToString('N')
        Invoke-VoiceOpenSsl x509 -req -in $request -CA $ca -CAkey $caKey -set_serial $serial -days 365 -extfile $extensions -out $leaf
        Invoke-VoiceOpenSsl verify -CAfile $ca -verify_hostname 'voice-provider' $leaf | Out-Null
        foreach ($file in $intermediate) { Remove-Item -LiteralPath (Join-Path $staging $file) }
        $resolvedStaging = (Resolve-Path -LiteralPath $staging).Path
        $resolvedPrivate = (Resolve-Path -LiteralPath $private).Path
        if ((Split-Path $resolvedStaging) -ne $resolvedPrivate -or (Split-Path $pki) -ne $resolvedPrivate) {
            throw 'Ruta de certificados fuera del directorio privado.'
        }
        Move-Item -LiteralPath $resolvedStaging -Destination $pki
    } finally {
        if (Test-Path -LiteralPath $staging) {
            foreach ($file in ($certificates + $intermediate)) {
                $candidate = Join-Path $staging $file
                if (Test-Path -LiteralPath $candidate) { Remove-Item -LiteralPath $candidate }
            }
            Remove-Item -LiteralPath $staging
        }
    }
}

Invoke-VoiceOpenSsl verify -CAfile (Join-Path $pki 'ca.pem') -verify_hostname 'voice-provider' (Join-Path $pki 'server.pem') | Out-Null
if (-not (Test-Path -LiteralPath (Join-Path $pki 'server.key') -PathType Leaf)) {
    throw 'Falta la clave del servidor de inferencia en el directorio privado.'
}
Write-Output 'TLS privado verificado para voice-provider.'
if ($CertificatesOnly) { return }

$models = Join-Path $private 'models'
New-Item -ItemType Directory -Path $models -Force | Out-Null
$voiceSource = 'https://huggingface.co/rhasspy/piper-voices/resolve/b9110752e0ab85cfcf6fc4606b9a08df4c5c1c25/es/es_ES/davefx/medium'
$artifacts = @(
    @{
        Name = 'ggml-base.bin'
        Url = 'https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-base.bin'
        Hash = '60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe'
    }
    @{
        Name = 'Qwen3-1.7B-Q8_0.gguf'
        Url = 'https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/resolve/90862c4b9d2787eaed51d12237eafdfe7c5f6077/Qwen3-1.7B-Q8_0.gguf'
        Hash = '061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a'
    }
    @{
        Name = 'es_ES-davefx-medium.onnx'
        Url = "$voiceSource/es_ES-davefx-medium.onnx"
        Hash = 'd2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07'
    }
    @{
        Name = 'es_ES-davefx-medium.onnx.json'
        Url = "$voiceSource/es_ES-davefx-medium.onnx.json"
        Hash = '7d82d069eccca0f87963bd23c33166fe1ef6d24a6b231543931bfe692397f256'
    }
)

foreach ($artifact in $artifacts) {
    $target = Join-Path $models $artifact.Name
    if (Test-Path -LiteralPath $target -PathType Leaf) {
        if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ne $artifact.Hash) {
            throw "La suma SHA-256 del archivo existente $($artifact.Name) no coincide."
        }
        continue
    }
    $partial = Join-Path $models ($artifact.Name + '.' + [Guid]::NewGuid().ToString('N') + '.part')
    try {
        & curl.exe -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 3600 --retry 2 --output $partial $artifact.Url
        if ($LASTEXITCODE -ne 0 -or (Get-FileHash -LiteralPath $partial -Algorithm SHA256).Hash -ne $artifact.Hash) {
            throw "No se pudo verificar la descarga de $($artifact.Name)."
        }
        Move-Item -LiteralPath $partial -Destination $target
    } finally {
        if (Test-Path -LiteralPath $partial) { Remove-Item -LiteralPath $partial }
    }
}
Write-Output 'Modelos fijados verificados con SHA-256.'
