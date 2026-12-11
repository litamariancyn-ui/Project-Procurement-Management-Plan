param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('Inspect', 'Migrate')]
    [string]$Task
)

$ErrorActionPreference = 'Stop'
$appDir = Split-Path -Parent $PSScriptRoot
$projectDir = Split-Path -Parent $appDir
$pythonPath = Join-Path $projectDir '.venv\Scripts\python.exe'

if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf)) {
    Write-Error 'The project virtual environment Python executable was not found.'
    exit 2
}

$databaseUrl = (Get-Clipboard -Raw).Trim()
$isPostgresUrl = $databaseUrl.StartsWith('postgresql://', [StringComparison]::OrdinalIgnoreCase) -or
    $databaseUrl.StartsWith('postgres://', [StringComparison]::OrdinalIgnoreCase)
if (-not $isPostgresUrl) {
    $databaseUrl = $null
    Write-Error 'Clipboard does not contain a PostgreSQL URL. Copy the Render External Database URL, then run this command again.'
    exit 2
}

if ($Task -eq 'Inspect') {
    $pythonScript = Join-Path $PSScriptRoot 'inspect_render_migration.py'
} else {
    $pythonScript = Join-Path $PSScriptRoot 'migrate_sqlite_to_render.py'
}

$env:DATABASE_URL = $databaseUrl
$databaseUrl = $null
try {
    & $pythonPath $pythonScript
    $pythonExitCode = $LASTEXITCODE
}
finally {
    Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
}

if ($null -eq $pythonExitCode) {
    exit 1
}
exit $pythonExitCode
