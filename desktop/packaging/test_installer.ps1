#Requires -Version 5.1
<#
.SYNOPSIS
    Essaie l'installateur NEMESIS pour de vrai : installation, mise a jour, desinstallation, reinstallation.

.DESCRIPTION
    Refuse de demarrer si NEMESIS (meme identifiant) est deja installe : a lancer sur une machine jetable
    (GitHub Actions), ou avec un installateur d'essai construit avec un autre MyAppId et un autre MyAppName.

.EXAMPLE
    powershell -File test_installer.ps1 -Setup dist\nemesis-setup-1.3.3.exe -Previous ancien.exe -Mode allusers
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Setup,
    [string]$Previous = '',
    [ValidateSet('currentuser', 'allusers')][string]$Mode = 'currentuser',
    [string]$AppName = 'NEMESIS',
    [string]$AppId = '{B6D4E3B5-2C6A-4A6F-9F0B-6E8D5A2F7C31}',
    [string]$InstallDir = '',
    [string]$DataDir = ''
)
$ErrorActionPreference = 'Stop'
$script:Failures = 0
function Assert-That([string]$Name, [bool]$Condition) {
    if ($Condition) { Write-Host "OK     $Name" } else { Write-Host "ECHEC  $Name"; $script:Failures++ }
}

$Hive = if ($Mode -eq 'allusers') { 'HKLM:' } else { 'HKCU:' }
$UninstallKey = "Software\Microsoft\Windows\CurrentVersion\Uninstall\${AppId}_is1"
$RunKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
foreach ($h in 'HKLM:', 'HKCU:') {
    if (Test-Path -LiteralPath "$h\$UninstallKey") { throw "$AppName est deja installe ici. Essai annule pour ne pas toucher a la vraie application." }
}
if ($DataDir) { $env:NEMESIS_DATA_DIR = $DataDir } else { $DataDir = Join-Path $env:LOCALAPPDATA 'NEMESIS' }
if (Test-Path $DataDir) { throw "Le dossier $DataDir existe deja. Essai annule pour ne pas toucher a de vraies donnees." }

function Get-RunValue { (Get-ItemProperty $RunKey -ErrorAction SilentlyContinue).$AppName }
function Invoke-Setup([string]$File, [string[]]$Extra) {
    $arguments = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/FORCECLOSEAPPLICATIONS') + $Extra
    (Start-Process -FilePath $File -ArgumentList $arguments -Wait -PassThru).ExitCode
}
function Get-Installed { Get-ItemProperty -LiteralPath "$Hive\$UninstallKey" -ErrorAction SilentlyContinue }
function Get-DataHash {
    (Get-ChildItem $DataDir -Recurse -File | Sort-Object FullName | ForEach-Object { $_.FullName + (Get-FileHash $_.FullName).Hash }) -join '|'
}
function Test-App([string]$Step) {
    $code = (Start-Process -FilePath $Exe -ArgumentList '--check' -Wait -PassThru).ExitCode
    Assert-That "$Step : l'application demarre (--check)" ($code -eq 0)
}

$first = if ($Previous) { $Previous } else { $Setup }
$options = @("/$($Mode.ToUpper())", '/TASKS="desktopicon,autostart"')
if ($InstallDir) { $options += "/DIR=`"$InstallDir`"" }

# 1. Installation
Assert-That 'installation : terminee' ((Invoke-Setup $first $options) -eq 0)
$app = (Get-Installed).InstallLocation
if (-not $app) { throw 'Installation introuvable dans le registre.' }
$Exe = Join-Path $app 'NEMESIS.exe'
$programs = if ($Mode -eq 'allusers') { 'CommonPrograms' } else { 'Programs' }
$desktop = if ($Mode -eq 'allusers') { 'CommonDesktopDirectory' } else { 'DesktopDirectory' }
$shortcuts = @(
    (Join-Path ([Environment]::GetFolderPath($programs)) "$AppName\$AppName.lnk"),
    (Join-Path ([Environment]::GetFolderPath($desktop)) "$AppName.lnk")
)
Assert-That 'installation : programme present' (Test-Path $Exe)
Assert-That 'installation : raccourcis menu et bureau' (@($shortcuts | Where-Object { Test-Path $_ }).Count -eq 2)
Assert-That 'installation : demarrage automatique vers ce programme' ("$(Get-RunValue)" -like "*$Exe*--autostart-start*")
if ($Mode -eq 'allusers') { Assert-That 'installation : dossier Program Files' ($app -like "$env:ProgramFiles*") }
Test-App 'installation'
Set-Content -Path (Join-Path $DataDir 'temoin.txt') -Value 'donnee personnelle' -Encoding ASCII

# 2. Mise a jour silencieuse, comme le fait NEMESIS. Entre-temps, le demarrage automatique a ete coupe dans l'application.
Remove-ItemProperty $RunKey -Name $AppName
$before = Get-DataHash
Assert-That 'mise a jour : terminee' ((Invoke-Setup $Setup @()) -eq 0)
Assert-That 'mise a jour : donnees intactes' ((Get-DataHash) -eq $before)
Assert-That 'mise a jour : meme dossier' ((Get-Installed).InstallLocation -eq $app)
Assert-That 'mise a jour : version affichee' ((Get-Item $Setup).VersionInfo.ProductVersion.Trim() -like "$((Get-Installed).DisplayVersion)*")
Assert-That 'mise a jour : demarrage automatique toujours coupe' (-not (Get-RunValue))
Test-App 'mise a jour'

# 3. Desinstallation, avec le demarrage automatique active depuis l'application
Set-ItemProperty $RunKey -Name $AppName -Value "`"$Exe`" --autostart-start"
$before = Get-DataHash
$uninstaller = (Get-Installed).UninstallString.Trim('"')
Start-Process -FilePath $uninstaller -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait
for ($i = 0; $i -lt 40 -and ((Test-Path $Exe) -or (Get-Installed) -or (Get-RunValue)); $i++) { Start-Sleep -Milliseconds 500 }
Assert-That 'desinstallation : programme retire' (-not (Test-Path $Exe))
Assert-That 'desinstallation : retire de la liste des applications' (-not (Get-Installed))
Assert-That 'desinstallation : raccourcis retires' (@($shortcuts | Where-Object { Test-Path $_ }).Count -eq 0)
Assert-That 'desinstallation : demarrage automatique retire' (-not (Get-RunValue))
Assert-That 'desinstallation : donnees gardees' ((Get-DataHash) -eq $before)

# 4. Reinstallation, puis nettoyage du programme
$options[1] = '/TASKS=""'
Assert-That 'reinstallation : terminee' ((Invoke-Setup $Setup $options) -eq 0)
Assert-That 'reinstallation : donnees retrouvees' ((Get-DataHash) -eq $before)
Assert-That 'reinstallation : demarrage automatique non impose' (-not (Get-RunValue))
Test-App 'reinstallation'
Start-Process -FilePath (Get-Installed).UninstallString.Trim('"') -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait

Write-Host "Echecs : $script:Failures"
if ($script:Failures -gt 0) { exit 1 }
