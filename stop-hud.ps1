$ErrorActionPreference = "SilentlyContinue"

$hud = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -like "*hud.py*" }
if ($hud) {
    $hud | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
    Write-Host "HUD stopped ($($hud.Count) process)."
} else {
    Write-Host "HUD is not running."
}

# 只结束 HUD 启动的 PresentMon（按 ETW 会话名匹配）
Get-CimInstance Win32_Process -Filter "Name='PresentMon.exe'" |
    Where-Object { $_.CommandLine -match "HudMonitor|WorkBuddyHUD|WBProbe" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Write-Host "Done."
