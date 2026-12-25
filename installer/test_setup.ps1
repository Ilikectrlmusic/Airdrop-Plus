# Installs, starts, updates and removes the app with the setup file, as a user would.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if (-not $env:CI) { throw 'Only for the build machine: this ends with removing AirDrop.' }

$setup = "$PSScriptRoot\..\dist\installer\AirDrop-Setup.exe"
$app = "$env:LOCALAPPDATA\Programs\AirDrop"
$settings = "$env:APPDATA\AirDrop\config.ini"
$links = 'Desktop', 'Programs' | ForEach-Object { Join-Path ([Environment]::GetFolderPath($_)) 'AirDrop.lnk' }
$run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$listing = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{A23B84A0-4FBE-4459-9F5B-9576AF9794D3}_is1'
$version = (Select-String "$PSScriptRoot\..\config\config.ini" -Pattern '^version = (.+)$').Matches[0].Groups[1].Value.Trim()

function Assert([bool]$condition, [string]$text) {
    if (-not $condition) { throw "Not true: $text" }
    Write-Host "ok  $text"
}

function Invoke-Quietly([string]$program) {
    $process = Start-Process $program '/VERYSILENT', '/SUPPRESSMSGBOXES' -PassThru
    $null = $process.Handle  # without it the exit code gets lost
    Assert $process.WaitForExit(240000) "$(Split-Path $program -Leaf) finishes"
    Assert ($process.ExitCode -eq 0) "$(Split-Path $program -Leaf) reports no error"
}

function Wait-For([scriptblock]$question, [string]$text) {
    for ($second = 0; $second -lt 40; $second++) {
        $answer = try { & $question } catch { $null }
        if ($answer) { Write-Host "ok  $text"; return $answer }
        Start-Sleep 1
    }
    throw "Not true after 40 seconds: $text"
}

function Start-App {
    Start-Process "$app\AirDrop.exe" '--background'
    Wait-For { (Invoke-RestMethod http://127.0.0.1:53843/device/info -TimeoutSec 2).data } 'the app answers the phone'
}

Invoke-Quietly $setup
foreach ($path in @("$app\AirDrop.exe") + $links) { Assert (Test-Path $path) "$path is there" }
Assert ((Get-ItemProperty $listing).DisplayName -eq 'AirDrop') 'Installed apps lists AirDrop'
$first = Start-App
Assert ($first.version -eq $version) "it is version $version"

New-Item "$app\_internal\old-version.txt" | Out-Null
Invoke-Quietly $setup
Assert (-not (Test-Path "$app\_internal\old-version.txt")) 'an update leaves nothing of the version before'
Assert ((Start-App).device_id -eq $first.device_id) 'an update keeps the paired phone'
# Not at the first start, as the welcome window asks about it.
Wait-For { (Get-ItemProperty $run).AirDrop } 'it starts with Windows' | Out-Null

Invoke-Quietly "$app\unins000.exe"
Wait-For { -not (Test-Path $app) } 'the folder is gone' | Out-Null
foreach ($path in $links + $listing) { Assert (-not (Test-Path $path)) "$path is gone" }
Assert (-not (Get-Item $run).GetValue('AirDrop')) 'it no longer starts with Windows'
Assert (Test-Path $settings) 'the settings stay'
