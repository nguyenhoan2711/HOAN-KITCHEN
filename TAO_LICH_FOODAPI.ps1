# Chay trong PowerShell, o thu muc savora_project. Tac vu chi chay khi dang dang nhap.
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Exe = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $Exe)) { throw 'Chua co .venv\Scripts\python.exe. Hay cai thu vien truoc.' }
$Action = New-ScheduledTaskAction -Execute $Exe -Argument 'manage.py sync_foodapi_prices --limit 20' -WorkingDirectory $Root
$Trigger = New-ScheduledTaskTrigger -Daily -At '07:30'
$Principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName 'HOAN_KITCHEN_Gia_Thi_Truong_FoodAPI' -Action $Action -Trigger $Trigger -Principal $Principal -Description 'Dong bo gia thi truong VN theo thang qua FoodAPI cho HOAN KITCHEN' -Force | Out-Null
Write-Host 'Da tao lich 07:30 hang ngay. Can dang nhap Windows, may bat va co Internet.'
