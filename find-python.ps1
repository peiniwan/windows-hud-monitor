# 查找可用的 pythonw.exe（GUI 解释器，不弹黑框）。
# 被 start-hud.ps1 / start-hud-admin.ps1 / install-autostart.ps1 以 dot-source 方式引用。

function Test-PythonDeps {
    param([string]$Pythonw)
    $py = Join-Path (Split-Path -Parent $Pythonw) "python.exe"
    if (-not (Test-Path -LiteralPath $py)) { return $false }
    try {
        & $py -c "import psutil, win32com, clr" 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

function Get-PythonwPath {
    $candidates = New-Object System.Collections.Generic.List[string]

    # 1) PATH 里的 pythonw.exe
    $cmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if ($cmd) { $candidates.Add($cmd.Source) }

    # 2) py launcher 指向的解释器同目录下的 pythonw.exe
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) {
        try {
            $exe = & $py.Source -3 -c "import sys; print(sys.executable)" 2>$null
            if ($exe) {
                $w = Join-Path (Split-Path $exe) "pythonw.exe"
                if (Test-Path -LiteralPath $w) { $candidates.Add($w) }
            }
        } catch { }
    }

    # 3) 常见安装位置
    $patterns = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python3*\pythonw.exe"),
        "C:\Python3*\pythonw.exe",
        (Join-Path $env:ProgramFiles "Python3*\pythonw.exe"),
        "C:\ProgramData\Anaconda3\pythonw.exe",
        "C:\ProgramData\Miniconda3\pythonw.exe",
        (Join-Path $env:USERPROFILE "anaconda3\pythonw.exe"),
        (Join-Path $env:USERPROFILE "miniconda3\pythonw.exe")
    )
    if ($env:CONDA_PREFIX) {
        $patterns = @((Join-Path $env:CONDA_PREFIX "pythonw.exe")) + $patterns
    }
    foreach ($p in $patterns) {
        Get-ChildItem -Path $p -ErrorAction SilentlyContinue | ForEach-Object {
            if (-not $_.PSIsContainer) { $candidates.Add($_.FullName) }
        }
    }

    # 去重并保留顺序
    $seen = @{}
    $unique = New-Object System.Collections.Generic.List[string]
    foreach ($c in $candidates) {
        if (-not $c) { continue }
        $key = $c.ToLowerInvariant()
        if (-not $seen.ContainsKey($key) -and (Test-Path -LiteralPath $c)) {
            $seen[$key] = $true
            $unique.Add($c)
        }
    }

    # 优先选已经装好依赖（psutil / pywin32 / pythonnet）的解释器
    foreach ($c in $unique) {
        if (Test-PythonDeps $c) { return $c }
    }
    # 都没装依赖时返回第一个可用的，再用提示引导用户 pip install
    if ($unique.Count -gt 0) { return $unique[0] }
    return $null
}
