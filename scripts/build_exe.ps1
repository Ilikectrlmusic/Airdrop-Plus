param(
    [switch]$CleanOutput
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$specPath = Join-Path $repoRoot "AirDrop.spec"
$distDir = Join-Path $repoRoot "dist\AirDrop"
$buildDir = Join-Path $repoRoot "build\AirDrop"

if (-not (Test-Path $specPath)) {
    throw "PyInstaller spec not found: $specPath"
}

if ($CleanOutput) {
    if (Test-Path $distDir) {
        Remove-Item -Path $distDir -Recurse -Force
    }
    if (Test-Path $buildDir) {
        Remove-Item -Path $buildDir -Recurse -Force
    }
}

# The virtual environment has the packages from requirements.txt. Another Python may not.
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

Write-Host "Building executable from spec: $specPath"
Push-Location $repoRoot
try {
    & $python -m PyInstaller --noconfirm --clean $specPath
}
finally {
    Pop-Location
}
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed."
}

Write-Host ""
Write-Host "Build completed."
Write-Host "Output: $distDir"
