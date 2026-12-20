Option Explicit
' Silent start (normal privileges). Use start-hud-admin.bat for FPS / CPU temp.
Dim sh, fso, base, ps
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
ps = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & base & "\start-hud.ps1"""
sh.Run ps, 0, False
