# Start React Frontend Development Server (Windows PowerShell)
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $ProjectRoot "frontend")
npm run dev
