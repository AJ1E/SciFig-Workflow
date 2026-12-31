# Unified SciFig CLI wrapper (Windows PowerShell 5.1 compatible, ASCII only)
# Points to the single canonical repo venv (scifig-classic + scifig.documents).
$ErrorActionPreference = "Continue"

$Root = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (Test-Path -LiteralPath $VenvPython) {
    $Python = $VenvPython
} else {
    $Cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($null -eq $Cmd) {
        [Console]::Error.WriteLine("SciFig: Python not found. Expected venv at " + $VenvPython)
        exit 1
    }
    $Python = $Cmd.Source
}

$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$ExtraToolDirs = @(
    "C:\Program Files\D2",
    (Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links"),
    "C:\Program Files\Inkscape\bin",
    (Join-Path $env:LOCALAPPDATA "Programs\Inkscape\inkscape\bin"),
    (Join-Path $env:LOCALAPPDATA "Programs\draw.io"),
    "C:\Program Files\Graphviz\bin"
)
foreach ($td in $ExtraToolDirs) {
    if ((Test-Path -LiteralPath $td) -and ($env:Path -notlike "*$td*")) {
        $env:Path = $td + ";" + $env:Path
    }
}

& $Python -m scifig.cli @args
exit $LASTEXITCODE
