# Unified scifig-sync maintenance CLI wrapper (Windows PowerShell 5.1 compatible)
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python)) { $Python = "python" }
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
& $Python -m scifig_workflow.maintenance @args
exit $LASTEXITCODE
