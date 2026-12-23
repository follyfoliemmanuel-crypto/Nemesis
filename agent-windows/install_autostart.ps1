$ErrorActionPreference = "Stop"

$AgentDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonW = Join-Path $AgentDir ".venv\Scripts\pythonw.exe"
$MainScript = Join-Path $AgentDir "main.py"
$TaskName = "NEMESIS_Local_Agent"

if (-not (Test-Path $PythonW)) {
    Write-Error "Environnement virtuel introuvable : $PythonW. Créez d'abord .venv et installez requirements.txt."
    exit 1
}

$Action = New-ScheduledTaskAction -Execute $PythonW -Argument "`"$MainScript`"" -WorkingDirectory $AgentDir
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Agent local Windows NEMESIS (surveillance et automatisation en arrière-plan)" `
    -Force | Out-Null

Write-Host "Tâche planifiée '$TaskName' enregistrée avec succès. L'agent démarrera automatiquement à chaque ouverture de session Windows." -ForegroundColor Green
