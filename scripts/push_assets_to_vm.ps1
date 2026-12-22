# Uploads the private CV/data bundle built by scripts/export_vm_assets.ps1 to the Ubuntu VM.
# - Copies backend/media/cvs -> /var/lib/cv-intelligence/media/cvs
# - Loads data_fixture.json into the VM's PostgreSQL database (if present in bundle)
#
# Usage (from project root):
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\push_assets_to_vm.ps1 -VmHost 203.0.113.10 -KeyPath C:\Users\me\.ssh\cv_vm
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\push_assets_to_vm.ps1 -VmHost cv.example.com -VmUser cvapp -Port 2222 -KeyPath ~/.ssh/cv_vm
#
# The SSH user must own /var/lib/cv-intelligence/media (cvapp does by default) and be
# able to run the project's manage.py with the production .env.
param(
    [Parameter(Mandatory = $true)][string]$VmHost,
    [string]$VmUser = "cvapp",
    [int]$Port = 22,
    [string]$KeyPath = "",
    [string]$BundlePath = (Join-Path $PSScriptRoot "..\deploy_artifacts\cv_assets_bundle.tar.gz"),
    [string]$RemoteAppDir = "/opt/cv-intelligence",
    [string]$RemoteMediaDir = "/var/lib/cv-intelligence/media"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $BundlePath)) {
    throw "Bundle not found at $BundlePath. Run scripts/export_vm_assets.ps1 first."
}

if ($KeyPath) {
    $KeyPath = (Resolve-Path $KeyPath).Path
}

$target = "$VmUser@$VmHost"
$scpArgs = @("-P", "$Port")
$sshArgs = @("-p", "$Port")
if ($KeyPath) {
    $scpArgs += @("-i", $KeyPath)
    $sshArgs += @("-i", $KeyPath)
}

$remoteTmp = "/tmp/cv_assets_bundle.tar.gz"
Write-Host "[push] Uploading bundle to ${target}:${remoteTmp} ..."
& scp @scpArgs $BundlePath "${target}:${remoteTmp}"
if ($LASTEXITCODE -ne 0) {
    throw "scp failed with exit code $LASTEXITCODE"
}

$remoteScript = @'
set -euo pipefail
TMPD=$(mktemp -d)
trap 'rm -rf "$TMPD" /tmp/cv_assets_bundle.tar.gz' EXIT
tar -xzf /tmp/cv_assets_bundle.tar.gz -C "$TMPD"
if [[ -d "$TMPD/cvs" ]]; then
  mkdir -p __REMOTE_MEDIA_DIR__
  cp -a "$TMPD/cvs/." __REMOTE_MEDIA_DIR__/cvs/
  echo "[assets] CV files copied to __REMOTE_MEDIA_DIR__/cvs"
fi
if [[ -f "$TMPD/data_fixture.json" ]]; then
  cd __REMOTE_APP_DIR__/backend
  __REMOTE_APP_DIR__/.venv/bin/python manage.py migrate --noinput
  __REMOTE_APP_DIR__/.venv/bin/python manage.py loaddata "$TMPD/data_fixture.json"
  __REMOTE_APP_DIR__/.venv/bin/python manage.py reset_sequences
  echo "[assets] data_fixture.json loaded into PostgreSQL (sequences reset)"
fi
'@

$remoteScript = $remoteScript.
    Replace("__REMOTE_MEDIA_DIR__", $RemoteMediaDir).
    Replace("__REMOTE_APP_DIR__", $RemoteAppDir)
# Windows here-strings use CRLF; send LF so bash on the VM parses cleanly.
$remoteScript = $remoteScript -replace "`r`n", "`n"

Write-Host "[push] Extracting assets and loading data on the VM ..."
$remoteScript | & ssh @sshArgs $target "bash -s"
if ($LASTEXITCODE -ne 0) {
    throw "Remote asset import failed with exit code $LASTEXITCODE"
}

Write-Host "[push] Done. If cv-backend/cv-celery are running, restart them to refresh caches:"
Write-Host "       sudo systemctl restart cv-backend cv-celery"
