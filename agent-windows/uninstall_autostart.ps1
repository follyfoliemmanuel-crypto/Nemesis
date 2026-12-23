$TaskName = "NEMESIS_Local_Agent"

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Tâche planifiée '$TaskName' supprimée." -ForegroundColor Yellow
} else {
    Write-Host "Aucune tâche planifiée '$TaskName' trouvée."
}
