#Requires -Version 5.1
<#
.SYNOPSIS
    Construit NEMESIS Desktop : interface React, exécutable PyInstaller et installateur Inno Setup.

.DESCRIPTION
    Étapes :
      1. compilation de l'interface (desktop/ui-src -> desktop/ui-dist)
      2. tests unitaires du noyau (desktop/tests)
      3. exécutable PyInstaller en mode --onedir (desktop/dist/NEMESIS/NEMESIS.exe)
      4. installateur Windows (desktop/dist/nemesis-setup-<version>.exe) si ISCC est disponible
      5. empreintes SHA-256 dans desktop/dist/SHA256SUMS.txt

    Aucun secret n'est nécessaire. Les données de l'utilisateur ne sont jamais incluses.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File desktop\packaging\build.ps1
    powershell -ExecutionPolicy Bypass -File desktop\packaging\build.ps1 -SkipUi -SkipTests
#>
[CmdletBinding()]
param(
    [switch]$SkipUi,
    [switch]$SkipTests,
    [switch]$SkipInstaller,
    [string]$Python = ''
)

$ErrorActionPreference = 'Stop'
$PackagingDir = $PSScriptRoot
$DesktopDir = Split-Path -Parent $PackagingDir
$ProjectRoot = Split-Path -Parent $DesktopDir
$UiSrcDir = Join-Path $DesktopDir 'ui-src'
$UiDistDir = Join-Path $DesktopDir 'ui-dist'
$DistDir = Join-Path $DesktopDir 'dist'
$SpecFile = Join-Path $PackagingDir 'nemesis.spec'
$IssFile = Join-Path $PackagingDir 'installer.iss'

if (-not $Python) {
    $venvPython = Join-Path $DesktopDir '.venv\Scripts\python.exe'
    if (Test-Path $venvPython) {
        $Python = $venvPython
    } else {
        $cmd = Get-Command python -ErrorAction SilentlyContinue
        if (-not $cmd) {
            throw "Python introuvable. Créez desktop\.venv (voir docs/DEVELOPPEMENT.md) ou passez -Python <chemin>."
        }
        $Python = $cmd.Source
    }
}
if (-not (Test-Path $Python)) {
    throw "Interpréteur Python introuvable : $Python"
}

$Version = (& $Python -c "import sys; sys.path.insert(0, r'$DesktopDir'); from nemesis import __version__; print(__version__)").Trim()
if ($LASTEXITCODE -ne 0 -or -not $Version) { throw "Impossible de lire la version de NEMESIS." }
Write-Host "== NEMESIS Desktop $Version ==" -ForegroundColor Cyan

# 1. Interface -------------------------------------------------------------
if (-not $SkipUi) {
    Write-Host "[1/5] Compilation de l'interface (npm run build)..." -ForegroundColor Cyan
    if (-not (Test-Path (Join-Path $UiSrcDir 'node_modules'))) {
        Push-Location $UiSrcDir
        try { npm install; if ($LASTEXITCODE -ne 0) { throw "npm install a échoué." } } finally { Pop-Location }
    }
    Push-Location $UiSrcDir
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "La compilation de l'interface a échoué." }
    } finally { Pop-Location }
} else {
    Write-Host "[1/5] Interface : compilation ignorée (-SkipUi)." -ForegroundColor DarkGray
}
if (-not (Test-Path (Join-Path $UiDistDir 'index.html'))) {
    throw "Interface compilée introuvable : $UiDistDir\index.html. Lancez le build sans -SkipUi."
}

# 2. Tests -----------------------------------------------------------------
if (-not $SkipTests) {
    Write-Host "[2/5] Tests unitaires du noyau..." -ForegroundColor Cyan
    Push-Location $DesktopDir
    try {
        & $Python -m unittest discover -s tests
        if ($LASTEXITCODE -ne 0) { throw "Les tests unitaires ont échoué." }
    } finally { Pop-Location }
} else {
    Write-Host "[2/5] Tests : ignorés (-SkipTests)." -ForegroundColor DarkGray
}

# 3. Exécutable PyInstaller ------------------------------------------------
Write-Host "[3/5] Construction de l'exécutable (PyInstaller --onedir)..." -ForegroundColor Cyan
Push-Location $DesktopDir
try {
    & $Python -m PyInstaller --noconfirm --clean --distpath $DistDir --workpath (Join-Path $DesktopDir 'build\pyinstaller') $SpecFile
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller a échoué." }
} finally { Pop-Location }

$ExePath = Join-Path $DistDir 'NEMESIS\NEMESIS.exe'
if (-not (Test-Path $ExePath)) { throw "Exécutable introuvable après build : $ExePath" }
Write-Host "    Exécutable : $ExePath"

# 4. Installateur Inno Setup ----------------------------------------------
$InstallerPath = Join-Path $DistDir ("nemesis-setup-{0}.exe" -f $Version)
if (-not $SkipInstaller) {
    $IsccCandidates = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe'),
        'C:\Program Files (x86)\Inno Setup 6\ISCC.exe',
        'C:\Program Files\Inno Setup 6\ISCC.exe'
    )
    $Iscc = $IsccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $Iscc) {
        $cmd = Get-Command iscc -ErrorAction SilentlyContinue
        if ($cmd) { $Iscc = $cmd.Source }
    }
    if ($Iscc) {
        Write-Host "[4/5] Construction de l'installateur (Inno Setup)..." -ForegroundColor Cyan
        & $Iscc "/DMyAppVersion=$Version" $IssFile
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup (ISCC) a échoué." }
        if (-not (Test-Path $InstallerPath)) { throw "Installateur introuvable après compilation : $InstallerPath" }
        Write-Host "    Installateur : $InstallerPath"
    } else {
        Write-Host "[4/5] Inno Setup (ISCC.exe) introuvable : installateur ignoré." -ForegroundColor Yellow
        Write-Host "      Installez Inno Setup 6 (winget install JRSoftware.InnoSetup) puis relancez ce script." -ForegroundColor Yellow
    }
} else {
    Write-Host "[4/5] Installateur : ignoré (-SkipInstaller)." -ForegroundColor DarkGray
}

# 5. Empreintes SHA-256 ----------------------------------------------------
Write-Host "[5/5] Calcul des empreintes SHA-256..." -ForegroundColor Cyan
$HashLines = New-Object System.Collections.Generic.List[string]
if (Test-Path $InstallerPath) {
    $hash = (Get-FileHash -Algorithm SHA256 -Path $InstallerPath).Hash.ToLowerInvariant()
    $HashLines.Add(("{0}  {1}" -f $hash, (Split-Path -Leaf $InstallerPath)))
}
if (Test-Path $ExePath) {
    $hashExe = (Get-FileHash -Algorithm SHA256 -Path $ExePath).Hash.ToLowerInvariant()
    $HashLines.Add(("{0}  NEMESIS/{1}" -f $hashExe, (Split-Path -Leaf $ExePath)))
}
$SumsFile = Join-Path $DistDir 'SHA256SUMS.txt'
Set-Content -Path $SumsFile -Value $HashLines -Encoding ASCII
Write-Host "    $SumsFile"

Write-Host ""
Write-Host "Build terminé avec succès." -ForegroundColor Green
Write-Host "  Dossier    : $DistDir"
Write-Host "  Version    : $Version"
Write-Host "  Remarque   : l'exécutable n'est pas signé numériquement (certificat optionnel, voir docs/PACKAGING.md)."
