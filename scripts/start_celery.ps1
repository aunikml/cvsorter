# Start Celery Worker for Asynchronous CV Processing (Windows PowerShell)
# Note: --pool=solo is recommended when running Celery on Windows.
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $ProjectRoot "backend")
& (Join-Path $ProjectRoot ".venv\Scripts\celery.exe") -A config worker -l info --pool=solo
