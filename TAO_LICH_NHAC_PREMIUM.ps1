
$ErrorActionPreference = "Stop"

$projectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonExe = Join-Path $projectDir ".venv\Scripts\python.exe"
$managePy = Join-Path $projectDir "manage.py"

if (-not (Test-Path $pythonExe)) {
    throw "Khong tim thay Python trong .venv"
}

if (-not (Test-Path $managePy)) {
    throw "Khong tim thay manage.py"
}

$action = New-ScheduledTaskAction `
    -Execute $pythonExe `
    -Argument ('"' + $managePy + '" send_premium_reminders') `
    -WorkingDirectory $projectDir

$trigger = New-ScheduledTaskTrigger -Daily -At "08:00"

$principal = New-ScheduledTaskPrincipal `
    -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) `
    -LogonType Interactive `
    -RunLevel Limited

Register-ScheduledTask `
    -TaskName "HOAN_KITCHEN_Premium_Reminders" `
    -Action $action `
    -Trigger $trigger `
    -Principal $principal `
    -Force | Out-Null

Write-Host "Da tao lich nhac Premium luc 08:00 moi ngay."
