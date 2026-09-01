[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$App = 'choque-bgr-api',
    [switch]$DeployWeb,
    [switch]$SkipRequirements,
    [int]$OnlineTimeoutSeconds = 180,
    [int]$StabilitySeconds = 45
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$webRoot = Join-Path $projectRoot 'web'
$backendDeploy = Join-Path $PSScriptRoot 'deploy_discloud_staged.ps1'

function Invoke-Checked {
    param(
        [Parameter(Mandatory)] [string]$Program,
        [Parameter(Mandatory)] [string[]]$Arguments,
        [Parameter(Mandatory)] [string]$WorkingDirectory
    )

    Push-Location $WorkingDirectory
    try {
        & $Program @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "Falha em $Program $($Arguments -join ' ') (exit $LASTEXITCODE)."
        }
    } finally {
        Pop-Location
    }
}

Write-Output 'RECRUITMENT_ROLLOUT preflight=started'
$pythonProgram = 'python'
$pythonPrefix = @('-m')
if (Get-Command uv -ErrorAction SilentlyContinue) {
    $pythonProgram = 'uv'
    $pythonPrefix = @('run', 'python', '-m')
}
Invoke-Checked -Program $pythonProgram -Arguments @(
    $pythonPrefix + @('pytest', 'tests/test_recruitment.py', '-q')
) -WorkingDirectory $projectRoot
Invoke-Checked -Program $pythonProgram -Arguments @(
    $pythonPrefix + @('ruff', 'check', 'choque/recruitment.py', 'tests/test_recruitment.py')
) -WorkingDirectory $projectRoot
if ($DeployWeb) {
    Invoke-Checked -Program 'npm' -Arguments @('test', '--', '--run') -WorkingDirectory $webRoot
    Invoke-Checked -Program 'npm' -Arguments @('run', 'lint') -WorkingDirectory $webRoot
    Invoke-Checked -Program 'npm' -Arguments @('run', 'build') -WorkingDirectory $webRoot
} else {
    Write-Output 'RECRUITMENT_ROLLOUT web_preflight=skipped backend_only=true'
}
Write-Output 'RECRUITMENT_ROLLOUT preflight=passed'

if (-not $PSCmdlet.ShouldProcess($App, 'backup and deploy backend before web')) {
    Write-Output 'RECRUITMENT_ROLLOUT deployment=whatif'
    return
}

$backupRoot = Join-Path $env:TEMP (
    'choque-recruitment-backup-' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ')
)
New-Item -ItemType Directory -Path $backupRoot -Force | Out-Null
Invoke-Checked -Program 'discloud' -Arguments @(
    'app', 'backup', $App, $backupRoot, '-s'
) -WorkingDirectory $projectRoot

$backendArguments = @{ App = $App }
if ($SkipRequirements) {
    $backendArguments.SkipRequirements = $true
}
& $backendDeploy @backendArguments
if ($LASTEXITCODE -ne 0) {
    throw "Deploy do backend falhou (exit $LASTEXITCODE). Backup: $backupRoot"
}

$deadline = [DateTime]::UtcNow.AddSeconds($OnlineTimeoutSeconds)
$online = $false
$onlineSince = $null
do {
    # The Discloud CLI writes its progress banner to stderr even on success;
    # do not let PowerShell's ErrorActionPreference turn a healthy status into
    # a false deployment failure.
    $previousErrorAction = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $status = (& discloud app status $App 2>&1 | Out-String)
        $statusExitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousErrorAction
    }
    if ($statusExitCode -eq 0 -and $status -match "(?m)^$([regex]::Escape($App))\s+Online\s") {
        if ($null -eq $onlineSince) {
            $onlineSince = [DateTime]::UtcNow
        }
        if (([DateTime]::UtcNow - $onlineSince).TotalSeconds -ge $StabilitySeconds) {
            $online = $true
            break
        }
    } else {
        $onlineSince = $null
    }
    Start-Sleep -Seconds 5
} while ([DateTime]::UtcNow -lt $deadline)

if (-not $online) {
    throw "Backend não permaneceu Online por $StabilitySeconds segundos dentro do prazo. Backup: $backupRoot"
}
Write-Output "RECRUITMENT_ROLLOUT backend=stable stability_seconds=$StabilitySeconds backup=$backupRoot"

if (-not $DeployWeb) {
    Write-Output 'RECRUITMENT_ROLLOUT web=skipped use=-DeployWeb'
    return
}

if (-not (Get-Command vercel -ErrorAction SilentlyContinue)) {
    throw 'Vercel CLI ausente. Instale com: npm i -g vercel'
}
Invoke-Checked -Program 'vercel' -Arguments @('deploy', '--prod', '--yes') -WorkingDirectory $webRoot
Write-Output 'RECRUITMENT_ROLLOUT web=deployed'
