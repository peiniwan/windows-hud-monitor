$ErrorActionPreference = "Stop"

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Start-Process powershell -Verb RunAs -ArgumentList @(
        "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-NoExit", "-File", "`"$PSCommandPath`""
    )
    exit
}

$dir = Split-Path -Parent $PSCommandPath
. (Join-Path $dir "find-python.ps1")

$py = Get-PythonwPath
if (-not $py) {
    Write-Host "pythonw.exe not found. Install Python 3 (64-bit) first."
    Read-Host "Press Enter to close"
    exit 1
}

$script = Join-Path $dir "hud.py"
$action = New-ScheduledTaskAction -Execute $py -Argument ('"' + $script + '"') -WorkingDirectory $dir
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName "HudMonitor" -Action $action -Trigger $trigger `
    -Settings $settings -RunLevel Highest -Force | Out-Null
Unregister-ScheduledTask -TaskName "WorkBuddyHUD" -Confirm:$false -ErrorAction SilentlyContinue

Write-Host "Autostart installed: task 'HudMonitor' (highest privileges, at logon)."

# 只结束正在运行的 HUD 进程（按命令行匹配 hud.py，不动其他 pythonw 程序）
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -like "*hud.py*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

Start-ScheduledTask -TaskName "HudMonitor"
Write-Host "HUD started."
Start-Sleep -Seconds 2
Read-Host "Press Enter to close"
