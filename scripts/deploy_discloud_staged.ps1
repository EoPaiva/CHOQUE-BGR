[CmdletBinding()]
param(
    [string]$App = 'choque-bgr-api',
    [string]$StageRoot = (Join-Path $env:TEMP 'choque-discloud-staging'),
    [switch]$StageOnly
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$stage = Join-Path $StageRoot ([guid]::NewGuid().ToString('N'))
$sourceDirectories = @('choque', 'cogs', 'command_center', 'scripts')
$rootFiles = @(
    '.discloudignore', 'discloud.config', '.gitignore',
    'config.example.json', 'main.py', 'pyproject.toml', 'requirements.txt',
    'README.md', 'SECURITY.md', 'uv.lock'
)

New-Item -ItemType Directory -Path $stage -Force | Out-Null
$stage = (Resolve-Path -LiteralPath $stage).Path
$stagePrefix = $stage.TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar

function Assert-StageTarget {
    param([Parameter(Mandatory)] [string]$Path)
    $resolved = (Resolve-Path -LiteralPath $Path -ErrorAction Stop).Path
    if (-not $resolved.StartsWith($stagePrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Limpeza recusada: destino fora do stage isolado.'
    }
    return $resolved
}
foreach ($directory in $sourceDirectories) {
    $source = Join-Path $projectRoot $directory
    if (-not (Test-Path -LiteralPath $source)) {
        throw "Diretório obrigatório ausente: $source"
    }
    Copy-Item -LiteralPath $source -Destination $stage -Recurse -Force
}
foreach ($file in $rootFiles) {
    $source = Join-Path $projectRoot $file
    if (Test-Path -LiteralPath $source) {
        Copy-Item -LiteralPath $source -Destination $stage -Force
    }
}

# Build hygiene: never upload interpreter caches or environment/database files.
# These can be present in a developer checkout after local validation and may
# otherwise bypass the intended source-only stage.
Get-ChildItem -LiteralPath $stage -Recurse -Directory -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -eq '__pycache__' } |
    Sort-Object { $_.FullName.Length } -Descending |
    ForEach-Object {
        $target = Assert-StageTarget -Path $_.FullName
        Remove-Item -LiteralPath $target -Recurse -Force
    }
Get-ChildItem -LiteralPath $stage -Recurse -File -Force -ErrorAction SilentlyContinue |
    Where-Object {
        $_.Extension -in @('.pyc', '.pyo', '.db', '.sqlite', '.sqlite3') -or
        $_.Name -match '^\.env'
    } |
    ForEach-Object {
        $target = Assert-StageTarget -Path $_.FullName
        Remove-Item -LiteralPath $target -Force
    }

$required = @(
    (Join-Path $stage 'command_center\app.py'),
    (Join-Path $stage 'choque\financial_aid.py'),
    (Join-Path $stage 'cogs\financial_aid_commands.py'),
    (Join-Path $stage 'scripts\bootstrap_financial_pix.py'),
    (Join-Path $stage 'scripts\run_combined.py'),
    (Join-Path $stage 'main.py'),
    (Join-Path $stage 'discloud.config')
)
foreach ($path in $required) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Artefato de deploy incompleto: $path"
    }
}
if (Get-ChildItem -LiteralPath $stage -Recurse -File |
    Where-Object {
        $_.FullName -match '\\(artifacts|data)\\|\.(db|sqlite|sqlite3)(-|$)' -or
        $_.Name -match '^\.env' -or $_.Extension -in @('.pyc', '.pyo')
    }) {
    throw 'O stage contém artefato proibido (backup, dados ou banco).'
}

if ($StageOnly) {
    Write-Output "DISCLOUD_STAGE_READY app=$App stage=$stage"
    return
}

Push-Location $stage
try {
    $commitOutput = (& discloud app commit $App 2>&1 | Out-String)
    if ($LASTEXITCODE -ne 0 -or $commitOutput -match '(?i)\[error\]|missing discloud token|failed') {
        throw "Discloud commit falhou; publicação não confirmada."
    }
} finally {
    Pop-Location
}

Write-Output "DISCLOUD_STAGE_DEPLOYED app=$App stage=$stage"
