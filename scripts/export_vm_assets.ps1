# Builds a private deployment bundle containing all uploaded CV files and (optionally)
# a Django data fixture exported from the local SQLite dev database.
# Output: deploy_artifacts/cv_assets_bundle.tar.gz (git-ignored — contains personal data)
#
# Usage (from project root):
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\export_vm_assets.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\export_vm_assets.ps1 -SkipData   # CV files only
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\export_vm_assets.ps1 -SkipMedia  # data fixture only
param(
    [string]$OutputDir = (Join-Path $PSScriptRoot "..\deploy_artifacts"),
    [switch]$SkipMedia,
    [switch]$SkipData
)

$ErrorActionPreference = "Stop"

if ($SkipMedia -and $SkipData) {
    throw "Nothing to export: both -SkipMedia and -SkipData were specified."
}

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$BackendDir = Join-Path $ProjectRoot "backend"
$MediaCvDir = Join-Path $BackendDir "media\cvs"
$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    throw "Python virtual environment not found at $PythonExe"
}

New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
$OutputDir = (Resolve-Path $OutputDir).Path
$FixturePath = Join-Path $OutputDir "data_fixture.json"
$BundlePath = Join-Path $OutputDir "cv_assets_bundle.tar.gz"

if (-not $SkipData) {
    Write-Host "[export] Dumping SQLite data to $FixturePath ..."
    Remove-Item $FixturePath -Force -ErrorAction SilentlyContinue
    # CV text can contain non-ASCII/zero-width characters; force UTF-8 so dumpdata
    # does not fail on Windows' default cp1252 file encoding.
    $env:PYTHONUTF8 = "1"
    $env:PYTHONIOENCODING = "utf-8"
    Push-Location $BackendDir
    try {
        & $PythonExe manage.py dumpdata `
            auth.user accounts authtoken workspaces candidates documents processing embeddings recruitment_ai `
            --settings=config.settings_local_sqlite --indent 1 -o $FixturePath
        if ($LASTEXITCODE -ne 0) {
            throw "manage.py dumpdata failed with exit code $LASTEXITCODE"
        }
    }
    finally {
        Pop-Location
    }
}

Write-Host "[export] Creating archive $BundlePath ..."
Remove-Item $BundlePath -Force -ErrorAction SilentlyContinue
$tarArgs = @("-czf", $BundlePath)

if (-not $SkipMedia) {
    if (-not (Test-Path $MediaCvDir)) {
        throw "Media CV directory not found: $MediaCvDir"
    }
    $cvCount = (Get-ChildItem -Recurse -File $MediaCvDir | Measure-Object).Count
    Write-Host "[export] Including $cvCount CV file(s) from $MediaCvDir"
    $tarArgs += @("-C", (Join-Path $BackendDir "media"), "cvs")
}

if ((-not $SkipData) -and (Test-Path $FixturePath)) {
    $tarArgs += @("-C", $OutputDir, "data_fixture.json")
}

& tar @tarArgs
if ($LASTEXITCODE -ne 0) {
    throw "tar failed with exit code $LASTEXITCODE"
}

$sizeMB = [math]::Round((Get-Item $BundlePath).Length / 1MB, 1)
Write-Host "[export] Done: $BundlePath ($sizeMB MB)"
Write-Host "[export] This bundle contains private CV data and must NEVER be committed to Git."
