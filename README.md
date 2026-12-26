<div align="center">

# HUD Monitor

**Windows 桌面右上角的极简数字悬浮窗**
FPS · 1% Low · 帧时间 · CPU / GPU 温度 · 显存 · 内存 · 网速

[![Release](https://img.shields.io/github/v/release/peiniwan/windows-hud-monitor?style=flat-square&label=release)](https://github.com/peiniwan/windows-hud-monitor/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/peiniwan/windows-hud-monitor/total?style=flat-square)](https://github.com/peiniwan/windows-hud-monitor/releases)
[![License](https://img.shields.io/badge/license-MIT-green?style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6?style=flat-square)](#环境要求)
[![Python](https://img.shields.io/badge/python-3.7%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#环境要求)

[简体中文](README.md) | [English](README.en.md)

<a href="https://github.com/peiniwan/windows-hud-monitor/releases/latest">
  <img src="docs/desktop.png" alt="HUD Monitor 桌面竖版效果" width="720">
</a>

**桌面竖版 194×266** &nbsp;·&nbsp; **全屏游戏顶部横条 560×46**

<img src="docs/bar.png" alt="HUD Monitor 全屏游戏横条效果" width="720">

</div>

> 单文件 Python 脚本，约 52KB；帧率采集用 Intel PresentMon，CPU 温度用 LibreHardwareMonitor。
> 无广告、无登录、无遥测，默认不发起任何网络连接。

**[下载最新版 ZIP](https://github.com/peiniwan/windows-hud-monitor/releases/latest)** · [快速开始](#快速开始) · [显示内容](#显示内容) · [快捷键](#快捷键) · [配置](#配置) · [常见问题](#常见问题)

## 这个工具适合谁

**适合**

- 只想瞄一眼 FPS、温度、显存，不想为几个数字装一整套超频 / 调参软件
- 希望桌面上常驻一块不抢眼的数字面板，进全屏游戏自动变成顶部横条
- 愿意改 `config.json`，甚至直接读、改 `hud.py` 换布局和配色

**不适合**

- 需要超频、风扇曲线、降电压等功能
- 常玩独占全屏（Exclusive Fullscreen）游戏：Windows 上任何普通置顶窗口都盖不住独占全屏，请改用无边框全屏 / 窗口化全屏
- 使用 AMD / Intel 显卡且必须看 GPU 温度与显存：这两个读数目前来自 `nvidia-smi`

## 快速开始

1. 到 [Releases](https://github.com/peiniwan/windows-hud-monitor/releases/latest) 下载 `windows-hud-monitor-v1.0.1.zip`，解压到任意目录；或者直接 `git clone` 本仓库。
2. 在程序目录打开终端，安装依赖：

   ```powershell
   pip install -r requirements.txt
   ```

3. 双击 `start-hud-admin.bat`，在 UAC 弹窗里点「是」。面板会出现在屏幕右上角；回到桌面时也能看到它。
4. 想让它在开机时自动启动：双击 `install-autostart.bat`。它会注册一个最高权限的计划任务 `HudMonitor`，以后开机不再弹 UAC。

> 只需要普通权限、又不想看 FPS 和 CPU 温度时，可以双击 `start-hud.vbs` 静默启动。
> 启动脚本会自动查找 PATH、py launcher、常见安装目录和 conda 环境里的 `pythonw.exe`，并优先选择已经装好依赖的那一个，不需要手动改路径。

### 环境要求

| 项目 | 要求 |
|---|---|
| 系统 | Windows 10 / 11（64 位） |
| Python | 3.7+（64 位，需与 `lhm/` 中的 64 位 DLL 匹配） |
| Python 依赖 | `pip install -r requirements.txt`（psutil、pywin32、pythonnet、Pillow） |
| 权限 | 读取 FPS 与 CPU 温度需要管理员权限；安装自启时会弹一次 UAC |
| 显卡（可选） | NVIDIA 显卡驱动，提供 `nvidia-smi`；没有时 GPU / 显存行显示 `--` |

## 显示内容

| 项目 | 来源 | 需要管理员权限 |
|---|---|---|
| FPS + 1% Low | PresentMon 逐帧采集（`bin/PresentMon.exe`） | 是 |
| 帧时间曲线 | 同一份 PresentMon 数据，画最近 80 帧 | 是（同 FPS） |
| CPU 温度 | LibreHardwareMonitor 0.9.3（`lhm/` 目录，DLL 直调） | 是 |
| CPU 占用 / 频率 | psutil + Windows 性能计数器换算睿频 | 否 |
| GPU 温度 / 占用 / 功耗 | `nvidia-smi` | 否 |
| 显存（含百分比） | `nvidia-smi` | 否 |
| 内存（含百分比） | psutil | 否 |
| 上行 / 下行网速 | psutil 网卡计数 | 否 |

**帧时间曲线怎么看**：横轴是最近 80 帧，纵轴 0–33 毫秒（33ms 约等于 30fps 的帧预算）。线越平越稳，突然窜高就是卡顿；平均超过 20ms 变琥珀色，超过 33ms 变红色。桌面空闲没有帧数据时曲线会自动隐藏，不会画假线。

## 快捷键

| 组合 | 作用 |
|---|---|
| `Ctrl + Alt + H` | 显示 / 隐藏 |
| `Ctrl + Alt + T` | 切换层级：自动（桌面 / 游戏）↔ 始终置顶 |
| `Ctrl + Alt + D` | 切换鼠标穿透（穿透后点不到它，也不会挡游戏点击） |
| `Ctrl + Alt + Q` | 完全退出 |
| 鼠标左键拖动 | 移动窗口，位置会记住 |

## 三种场景与两套布局

默认 `auto` 模式每 0.5 秒检查一次前台窗口：

| 场景 | 行为 |
|---|---|
| 回到桌面 | 显示右上角竖版（194×266），置顶 |
| 全屏游戏 / 全屏视频（窗口真正盖满整块屏幕） | 切换为顶部居中横条（560×46），只留 FPS、CPU、GPU、显存，置顶 |
| 使用普通窗口（浏览器、编辑器、资源管理器） | 完全隐藏，不挡操作 |

普通最大化窗口（高度减去任务栏）不算全屏。`auto` 模式下在浏览器里看不到面板是设计如此；想让它随时可见，按 `Ctrl + Alt + T` 切到「始终置顶」，再按一次切回自动，选择会写进 `config.json`。

游戏横条去掉内存和网速，压在屏幕最顶部一条，不挡视线中心。温度超过 `temp_warn`（默认 88°）变琥珀色，超过 `temp_hot`（默认 93°）变红色。

<details>
<summary>为什么桌面态也要置顶？点开看实现细节</summary>

Win10/11 的「显示桌面」（Win + D 或任务栏最右侧按钮）会把壁纸层 `WorkerW` 抬到所有非置顶窗口之上。非置顶的面板会被墙纸盖住，但窗口 `IsWindowVisible` 仍是 1，程序以为它在显示，屏幕上却什么都没有。`SetWindowPos` 的 `HWND_NOTOPMOST` 对本来非置顶的窗口不改变 z 序，`HWND_TOP` 也压不过壁纸层，只有 topmost 能浮到上面。所以「回桌面」这一档也用置顶，靠「有别的窗口就隐藏」来避免挡事。

每轮轮询还会核对一次窗口真实可见性：该显示却 `IsWindowVisible=0`（被系统最小化、被别的程序 `ShowWindow` 过、按过 `Ctrl + Alt + H`）时，会自动补一次显示并写日志 `auto show (repair, was invisible)`。

显示 / 隐藏用 `ShowWindow(SW_SHOWNOACTIVATE)`，不会抢焦点，不会把正在打字的窗口顶掉。定位走 Win32 的 `SetWindowPos`，因为 `ShowWindow` 绕过了 Tk 自己的 map 流程，Tk 挂起的 geometry 不会自动生效。

</details>

## 配置

编辑 `config.json` 保存后重启 HUD 生效。拖动窗口后程序会自动写入 `window_x` / `window_y`，不用手动填。

```jsonc
{
  "margin_right": 14,      // 距离屏幕右边距（像素）
  "margin_top": 12,        // 距离屏幕顶边距
  "alpha": 0.60,           // 整体透明度 0~1，越小越透
  "refresh_ms": 1000,      // 刷新间隔（毫秒）
  "click_through": false,  // true = 启动就鼠标穿透
  "hotkey_toggle": "Ctrl+Alt+H",
  "hotkey_quit": "Ctrl+Alt+Q",
  "show_fps": true,
  "show_frametime": true,
  "show_cpu": true,
  "show_gpu": true,
  "show_vram": true,
  "show_ram": true,
  "show_net": true,
  "temp_warn": 88,         // 超过这个温度数字变琥珀色
  "temp_hot": 93,          // 超过这个温度数字变红色
  "report_url": "",        // 可选：POST 目标，留空 = 不推送
  "report_interval": 5,    // 推送间隔（秒）
  "stats_port": 0,         // 0 = 关闭本地 JSON 接口；改成端口号开启
  "acpi_temp": false,      // 是否在 LHM 读不到时回退系统 ACPI 热区
  "layer_mode": "auto"     // auto / always_top / desktop
}
```

- 想改成纯黑的游戏覆盖风格：把 `alpha` 调到 0.95、`margin_top` 调小。
- `layer_mode`：`auto` 自动切换；`always_top` 永远置顶；`desktop` 永远显示（同样置顶）。

### 可选：JSON 推送

把 `report_url` 填成任意能接收 HTTP POST 的 JSON 接口，HUD 就会每 `report_interval` 秒推一份数据；留空则完全不发请求。连不上会静默退避（8 秒后重试），不影响悬浮窗。

<details>
<summary>推送的 JSON 字段示例</summary>

```json
{
  "ts": 1766000000.0,
  "host": "MY-PC",
  "fps": 142,
  "fps_low": 96,
  "fps_state": "running",
  "cpu": 27.5,
  "cpu_temp": 66,
  "cpu_mhz": 3600,
  "gpu": 99,
  "gpu_temp": 72,
  "gpu_clock": 1890,
  "gpu_power": 78.0,
  "vram_used": 4.0,
  "vram_total": 6.0,
  "vram_pct": 67,
  "ram_used": 13.1,
  "ram_total": 15.8,
  "ram_pct": 83,
  "net_down": 0.42,
  "net_up": 0.06
}
```

</details>

### 可选：本地只读接口

默认关闭（`stats_port: 0`）。把 `stats_port` 改成端口号（如 `18080`）并重启 HUD，就能在内网用 `http://<本机IP>:18080/` GET 到与推送相同结构的 JSON；只允许回环和私有网段地址访问。

## 常见问题

<details>
<summary><b>窗口没出现，或者启动后立刻退出</b></summary>

先看程序目录下的 `hud.log`。确认 `pip install -r requirements.txt` 没有报错，再试 `start-hud-admin.bat`。如果之前已经有一个 HUD 在运行，程序会自动退出，避免重复显示。
</details>

<details>
<summary><b>FPS 显示「需要管理员权限」</b></summary>

用 `start-hud-admin.bat` 启动，或者运行一次 `install-autostart.bat`。计划任务自带最高权限，所以开机自启时不需要每次点 UAC。
</details>

<details>
<summary><b>FPS 一直是 --</b></summary>

- 桌面静止、没有任何程序刷新画面时，显示 `--` 是正常的；看视频会显示视频帧率，游戏里是游戏帧率。
- 独占全屏游戏盖不住，请切到无边框全屏 / 窗口化全屏。
- 程序启动时会自动清理残留的 `PresentMon*` / `HudMonitor` / 旧版 ETW 会话。如果仍不行，用管理员命令行执行 `logman stop HudMonitor -ets` 后重启 HUD。少数反作弊游戏可能拦截 ETW 采集，这属于游戏限制。
- FPS 统计会跳过 `dwm.exe`、`explorer.exe` 等系统进程，自动取刷新最频繁的那个程序。
</details>

<details>
<summary><b>CPU 温度不显示，或者想换 LHM 版本</b></summary>

确认是管理员启动，且 `lhm/` 目录完整。`lhm/` 固定使用 **LibreHardwareMonitor 0.9.3**：在部分机器上 0.9.6 的新驱动会加载失败，能枚举出核心和 Package 传感器，但值全是 `null`。如果你的机器用 0.9.3 正常，不建议升级。若 0.9.3 读不到你的 CPU 温度，可以到 [LibreHardwareMonitor Releases](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases) 下载新版，把发布包里的 DLL 覆盖进 `lhm/` 试试，并保留旧目录以便回退。

另外，部分笔记本的 ACPI 热区是固定值（不随负载变化），程序默认不信它（`acpi_temp: false`），宁可不显示也不显示假数据。
</details>

<details>
<summary><b>GPU 温度 / 显存显示 --</b></summary>

这几项数据来自 `nvidia-smi`，需要 NVIDIA 显卡驱动。AMD / Intel 显卡上这几行会保持 `--`，其他指标不受影响。
</details>

<details>
<summary><b>装在中文路径下（例如 D:\工具\hud-monitor）能用吗</b></summary>

可以。路径含非 ASCII 字符时，程序首次启动会把 `lhm/` 和 `PresentMon.exe` 复制到 `C:\ProgramData\HudMonitor\` 再从那里加载（.NET 会把中文路径当成网络位置，PresentMon 从中文路径启动会报 `access denied`）。缓存目录需要可写；以后如果手动更新了 `lhm/` 里的 DLL，删掉 `C:\ProgramData\HudMonitor\` 让它重新复制即可。
</details>

<details>
<summary><b>pip install pythonnet 失败</b></summary>

换 64 位 Python 3.10–3.12 再试，并确认 `pip` 与 `python` 来自同一套环境。启动脚本会优先选择已安装依赖的解释器。
</details>

<details>
<summary><b>下载后 Windows 提示 SmartScreen，或杀毒软件报警</b></summary>

压缩包来自 GitHub Release，未做代码签名。确认文件来自本仓库 Releases 后，点「更多信息 → 仍要运行」。CPU 温度读取使用 LibreHardwareMonitor 的驱动，部分安全软件会对驱动加载做启发式提示。
</details>

## 文件说明

| 文件 | 用途 |
|---|---|
| `hud.py` | 主程序（窗口、采集、热键、层级逻辑都在里面） |
| `config.json` | 配置（透明度、位置、显示项、快捷键、可选推送） |
| `bin/PresentMon.exe` | 帧率采集工具（Intel PresentMon） |
| `lhm/` | LibreHardwareMonitor 0.9.3（CPU 温度 DLL 及其依赖） |
| `start-hud.vbs` / `start-hud.ps1` | 静默启动（普通权限） |
| `start-hud-admin.bat` | 提权启动（弹一次 UAC） |
| `stop-hud.bat` | 关闭 HUD 和它启动的 PresentMon |
| `install-autostart.bat` | 注册开机自启计划任务 `HudMonitor`（最高权限） |
| `uninstall-autostart.bat` | 删除开机自启计划任务 |
| `find-python.ps1` | 自动查找 `pythonw.exe` 的公共函数 |
| `README.en.md` | English README |
| `requirements.txt` | Python 依赖 |
| `docs/` | 效果截图 |
| `licenses/`、`THIRD_PARTY_NOTICES.md` | 第三方组件许可 |

## 隐私与联网

- 无账号、无广告、无遥测、无自动更新请求。
- 默认配置里 `report_url` 为空、`stats_port` 为 0：不发起任何网络请求，也不监听任何端口。
- 只有你手动配置了 `report_url` 或 `stats_port` 后，才会按配置向指定地址推送数据或在局域网提供只读接口。
- 性能数据只在本机内存中采集和显示；`hud.log` 只记录启动、窗口状态等调试信息，不包含硬件序列号或账号信息。

## 贡献

欢迎提交 Issue 和 Pull Request。反馈问题时附上 Windows 版本、Python 版本、相关 `hud.log` 片段，以及问题复现步骤或截图。改动热键、布局或配置字段时，请同步更新 README 中的说明。

## 致谢与许可

- 帧率采集：[Intel PresentMon](https://github.com/GameTechDev/PresentMon)（MIT License）
- CPU 温度：[LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor)（MPL-2.0）
- 本项目代码：[MIT License](LICENSE)
- 第三方组件许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与 `licenses/` 目录

本项目的性能数据来自操作系统性能计数器与上述开源组件；界面为独立实现，与 MSI Afterburner、RivaTuner Statistics Server 等软件无关联。
