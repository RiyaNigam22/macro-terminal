param([string]$TaskName = 'MacroTerminal-Monitor', [int]$EveryMinutes = 15)
$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'monitor_once.ps1'
if (-not (Test-Path $script)) { throw "Missing: $script" }
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$script`"" -WorkingDirectory (Split-Path -Parent $PSScriptRoot)
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes $EveryMinutes)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Description 'Read-only monitoring and incident reconciliation' -Force
Write-Host "Registered $TaskName (every $EveryMinutes minutes)."
