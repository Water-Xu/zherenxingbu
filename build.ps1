$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot ".py38\python.exe"
if (-not (Test-Path $py)) {
    $py = "python"
}
& $py generate_icon.py
& $py -m PyInstaller --noconfirm --clean zherenxingbu.spec
