$ErrorActionPreference = "Stop"
$dir = Split-Path -Parent $PSCommandPath
. (Join-Path $dir "find-python.ps1")

$py = Get-PythonwPath
if (-not $py) {
    Write-Host "pythonw.exe not found. Install Python 3 (64-bit) first."
    exit 1
}

$script = Join-Path $dir "hud.py"
Start-Process -FilePath $py -ArgumentList ('"' + $script + '"') -WorkingDirectory $dir -Verb RunAs
