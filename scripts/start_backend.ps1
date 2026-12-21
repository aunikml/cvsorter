# Start Django Backend Development Server (Windows PowerShell)
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $ProjectRoot "backend")
& (Join-Path $ProjectRoot ".venv\Scripts\python.exe") manage.py runserver 0.0.0.0:8000
