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
$embeddingSource = 'https://huggingface.co/intfloat/multilingual-e5-small/resolve/614241f622f53c4eeff9890bdc4f31cfecc418b3'
$embeddingHashes = [ordered]@{
    'config.json' = '69137736cab8b8903a07fe8afaafdda25aac55415a12a55d1bffa9f581abf959'
    'model.safetensors' = '1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477'
    'modules.json' = 'c6e29747481e8b5dd2b58401966aeac910de39092f90cda9a704b1545f902b04'
    'sentence_bert_config.json' = '948201d8329907aae938fa62f9ceeed53f5694dacc2b87b9f3b78b37ee986529'
    'special_tokens_map.json' = 'd05497f1da52c5e09554c0cd874037a083e1dc1b9cfd48034d1c717f1afc07a7'
    'tokenizer.json' = '0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39'
    'tokenizer_config.json' = 'a1d6bc8734a6f635dc158508bef000f8e2e5a759c7d92f984b2c86e5ff53425b'
    '1_Pooling/config.json' = '987f7a67a38fa564c849bb5d277c52ab9088a84368fc0be31a354125aebb12a0'
}
$artifacts = @(
    @{
        Name = 'ggml-base-q5_1.bin'
        Url = 'https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-base-q5_1.bin'
        Hash = '422f1ae452ade6f30a004d7e5c6a43195e4433bc370bf23fac9cc591f01a8898'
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
$artifacts += foreach ($entry in $embeddingHashes.GetEnumerator()) {
    @{
        Name = "multilingual-e5-small/$($entry.Key)"
        Url = "$embeddingSource/$($entry.Key)"
        Hash = $entry.Value
    }
}

foreach ($artifact in $artifacts) {
    $target = Join-Path $models $artifact.Name
    if (Test-Path -LiteralPath $target -PathType Leaf) {
        if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ne $artifact.Hash) {
            throw "La suma SHA-256 del archivo existente $($artifact.Name) no coincide."
        }
        continue
    }
    New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
    $partial = $target + '.' + [Guid]::NewGuid().ToString('N') + '.part'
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
