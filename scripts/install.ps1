# Installs the built app for the current user. Needs no administrator.
#   scripts\install.ps1             installs or updates, then starts the app
#   scripts\install.ps1 -Uninstall  removes it. Settings stay in %APPDATA%\AirDrop
param([switch]$Uninstall)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$target = Join-Path $env:LOCALAPPDATA 'Programs\AirDrop'
$old = "$target.old"
$exe = Join-Path $target 'AirDrop.exe'
$shortcuts = 'Programs', 'Desktop' | ForEach-Object { Join-Path ([Environment]::GetFolderPath($_)) 'AirDrop.lnk' }
$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
# This key puts the app into the list under Settings > Apps > Installed apps. The setup file uses the same one.
$listing = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{A23B84A0-4FBE-4459-9F5B-9576AF9794D3}_is1'

function Stop-App {
    $running = @(Get-Process AirDrop -ErrorAction SilentlyContinue)
    if ($running) {
        $running | Stop-Process -Force
        $running | Wait-Process -Timeout 15
    }
}

# The helpers of the window (WebView2) end a moment after the app and hold its folder until then.
function Move-Folder([string]$From, [string]$To) {
    for ($try = 1; ; $try++) {
        try { [IO.Directory]::Move($From, $To); return } catch { if ($try -ge 20) { throw } }
        Start-Sleep -Milliseconds 500
    }
}

if ($Uninstall) {
    Stop-App
    Remove-Item $shortcuts -Force -ErrorAction SilentlyContinue
    Remove-ItemProperty $runKey AirDrop -ErrorAction SilentlyContinue
    foreach ($folder in $target, $old) { if (Test-Path $folder) { Remove-Item $folder -Recurse -Force } }
    # Last, so a failed removal can be tried again from Settings.
    if (Test-Path $listing) { Remove-Item $listing -Force }
    Write-Host 'AirDrop is removed.'
    return
}

$source = Join-Path (Split-Path $PSScriptRoot) 'dist\AirDrop'
if (-not (Test-Path (Join-Path $source 'AirDrop.exe'))) {
    throw 'Build the app first: scripts\build_exe.ps1'
}

# Copied completely before the old version goes, so a failed copy leaves a working app.
$fresh = "$target.new"
foreach ($leftover in $fresh, $old) { if (Test-Path $leftover) { Remove-Item $leftover -Recurse -Force } }
New-Item (Split-Path $target) -ItemType Directory -Force | Out-Null
Copy-Item $source $fresh -Recurse
Copy-Item $PSCommandPath $fresh
Stop-App
# Only renamed, which happens completely or not at all. Deleting, and Move-Item too, would stop halfway
# when another program still has one of the files open.
if (Test-Path $target) { Move-Folder $target $old }
try { Move-Folder $fresh $target } catch {
    if (Test-Path $old) { Move-Folder $old $target }
    throw
}
Remove-Item $old -Recurse -Force -ErrorAction SilentlyContinue

$shell = New-Object -ComObject WScript.Shell
foreach ($path in $shortcuts) {
    $link = $shell.CreateShortcut($path)
    $link.TargetPath = $exe
    $link.WorkingDirectory = $target
    $link.Description = 'Send files and text between this PC and your iPhone'
    $link.Save()
}

New-Item $listing -Force | Out-Null
$texts = @{
    DisplayName     = 'AirDrop'
    DisplayVersion  = (Get-Item $exe).VersionInfo.ProductVersion
    DisplayIcon     = $exe
    Publisher       = 'vinitgirdhar'
    URLInfoAbout    = 'https://github.com/vinitgirdhar/Airdrop'
    InstallLocation = $target
    UninstallString = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$target\install.ps1`" -Uninstall"
}
$numbers = @{
    EstimatedSize = [int]((Get-ChildItem $target -Recurse -File | Measure-Object Length -Sum).Sum / 1KB)
    NoModify      = 1
    NoRepair      = 1
}
foreach ($name in $texts.Keys) { Set-ItemProperty $listing $name $texts[$name] }
foreach ($name in $numbers.Keys) { Set-ItemProperty $listing $name $numbers[$name] -Type DWord }

# Windows remembers icons by their path, so without this the desktop keeps showing the one of the old version.
Add-Type -Namespace AirDrop -Name Shell -MemberDefinition '[DllImport("shell32.dll")] public static extern void SHChangeNotify(int what, uint flags, IntPtr one, IntPtr two);'
[AirDrop.Shell]::SHChangeNotify(0x08000000, 0x1000, [IntPtr]::Zero, [IntPtr]::Zero)  # SHCNE_ASSOCCHANGED, SHCNF_FLUSH

# The app adds itself to the Windows startup when that setting is on.
Start-Process $exe
Write-Host "AirDrop is installed in $target"
