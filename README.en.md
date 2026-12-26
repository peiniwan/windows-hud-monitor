<div align="center">

# HUD Monitor

**A minimal always-on-top Windows performance HUD**
FPS · 1% Low · frametime · CPU / GPU temperatures · VRAM · RAM · network speed

[![Release](https://img.shields.io/github/v/release/peiniwan/windows-hud-monitor?style=flat-square&label=release)](https://github.com/peiniwan/windows-hud-monitor/releases/latest)
[![License](https://img.shields.io/badge/license-MIT-green?style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6?style=flat-square)](#requirements)
[![Python](https://img.shields.io/badge/python-3.7%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#requirements)

[简体中文](README.md) | English

<img src="docs/desktop.png" alt="HUD Monitor desktop column layout" width="720">

**Desktop column 194×266** &nbsp;·&nbsp; **Fullscreen game top bar 560×46**

<img src="docs/bar.png" alt="HUD Monitor fullscreen game bar layout" width="720">

</div>

> A single ~52KB Python script. Frame timing comes from Intel PresentMon, CPU temperature from LibreHardwareMonitor.
> No ads, no account, no telemetry, and no network connections in the default configuration.

**[Download latest release](https://github.com/peiniwan/windows-hud-monitor/releases/latest)** · [Quick start](#quick-start) · [Hotkeys](#hotkeys) · [Configuration](#configuration) · [FAQ](#faq)

## Who is it for

**Good fit**

- You just want a glance at FPS, temperatures and VRAM without installing a full overclocking/tuning suite.
- You want a quiet numeric HUD on the desktop that turns into a slim top bar in fullscreen games.
- You are happy editing `config.json`, or reading and modifying `hud.py` directly.

**Not a good fit**

- Overclocking, fan curves or voltage tuning.
- Exclusive Fullscreen games: no regular topmost window can draw over exclusive fullscreen on Windows. Use Borderless / Windowed Fullscreen instead.
- AMD / Intel GPUs when you need GPU temperature or VRAM readings: those values come from `nvidia-smi`.

## Requirements

- Windows 10 / 11 (64-bit)
- Python 3.7+ (64-bit, matching the bundled 64-bit DLLs in `lhm/`)
- Python packages: `pip install -r requirements.txt` (psutil, pywin32, pythonnet, Pillow)
- Administrator rights for FPS and CPU temperature (a UAC prompt appears once when installing autostart)
- Optional: NVIDIA graphics driver providing `nvidia-smi`

## Quick start

1. Download `windows-hud-monitor-v1.0.1.zip` from the [latest release](https://github.com/peiniwan/windows-hud-monitor/releases/latest) and extract it anywhere, or `git clone` this repository.
2. Install the Python dependencies in that folder:

   ```powershell
   pip install -r requirements.txt
   ```

3. Double-click `start-hud-admin.bat` and accept the UAC prompt. The HUD appears in the top-right corner of the desktop.
4. Optional: double-click `install-autostart.bat` to register a highest-privilege scheduled task named `HudMonitor` that starts at logon without another UAC prompt.

> For normal-privilege silent startup use `start-hud.vbs` (FPS and CPU temperature will be unavailable).
> The launcher scripts locate `pythonw.exe` automatically and prefer an interpreter that already has the required packages installed.

## Features

| Metric | Source | Requires admin |
|---|---|---|
| FPS + 1% Low | PresentMon per-frame capture (`bin/PresentMon.exe`) | Yes |
| Frametime graph | Same PresentMon data, last 80 frames | Yes |
| CPU temperature | LibreHardwareMonitor 0.9.3 (`lhm/`, DLL loaded directly) | Yes |
| CPU usage / clock | psutil + Windows performance counter for boost clock | No |
| GPU temperature / usage / power | `nvidia-smi` | No |
| VRAM (used / total / percent) | `nvidia-smi` | No |
| RAM (used / total / percent) | psutil | No |
| Network up / down | psutil interface counters | No |

**Frametime graph**: the x-axis shows the last 80 frames and the y-axis spans 0–33ms (33ms is the frame budget at 30fps). A flat line means steady pacing; spikes mean stutter. Average frame time above 20ms turns amber and above 33ms turns red. When nothing is presenting frames, the graph hides itself instead of drawing fake data.

## Hotkeys

| Shortcut | Action |
|---|---|
| `Ctrl + Alt + H` | Show / hide |
| `Ctrl + Alt + T` | Toggle layer mode: auto (desktop/game) ↔ always on top |
| `Ctrl + Alt + D` | Toggle click-through |
| `Ctrl + Alt + Q` | Quit |
| Left-drag | Move the window; the position is remembered |

## Layouts and automatic show/hide

In the default `auto` mode the foreground window is checked every 0.5 seconds:

| Situation | Behavior |
|---|---|
| Desktop | Top-right column (194×266), topmost |
| Fullscreen game or fullscreen video covering the whole screen | Top-center bar (560×46) with FPS, CPU, GPU and VRAM, topmost |
| Regular maximized or windowed app (browser, editor, Explorer) | Hidden completely |

A regular maximized window (height minus taskbar) does not count as fullscreen. Press `Ctrl + Alt + T` to switch to "always on top" and press it again to return to auto; the choice is saved in `config.json`.

The game bar drops RAM and network rows so it stays out of the way at the very top of the screen. Temperature values turn amber above `temp_warn` (default 88) and red above `temp_hot` (default 93).

## Configuration

Edit `config.json` and restart the HUD. Dragging the window writes `window_x` and `window_y` automatically.

```jsonc
{
  "margin_right": 14,      // pixels from the right edge
  "margin_top": 12,        // pixels from the top edge
  "alpha": 0.60,           // overall opacity, 0–1
  "refresh_ms": 1000,      // refresh interval in ms
  "click_through": false,  // start in click-through mode
  "hotkey_toggle": "Ctrl+Alt+H",
  "hotkey_quit": "Ctrl+Alt+Q",
  "show_fps": true,
  "show_frametime": true,
  "show_cpu": true,
  "show_gpu": true,
  "show_vram": true,
  "show_ram": true,
  "show_net": true,
  "temp_warn": 88,         // amber threshold
  "temp_hot": 93,          // red threshold
  "report_url": "",        // optional JSON POST target; empty disables pushing
  "report_interval": 5,    // push interval in seconds
  "stats_port": 0,         // 0 disables the optional local JSON endpoint
  "acpi_temp": false,      // fall back to ACPI thermal zone when LHM has no reading
  "layer_mode": "auto"     // auto / always_top / desktop
}
```

### Optional: JSON push

Set `report_url` to any HTTP endpoint that accepts a POST with JSON, and the HUD sends a snapshot every `report_interval` seconds. Leave it empty to keep the app completely offline. Failed requests are retried silently after 8 seconds and never block the overlay. The payload includes fields such as `ts`, `host`, `fps`, `fps_low`, `cpu`, `cpu_temp`, `cpu_mhz`, `gpu`, `gpu_temp`, `vram_used`, `vram_total`, `ram_used`, `ram_total`, `net_down` and `net_up`.

### Optional: local read-only endpoint

Disabled by default (`stats_port: 0`). Set it to a port such as `18080` and restart to expose the same JSON over `GET http://<local-ip>:18080/` for loopback and private-network clients only.

## FAQ

<details>
<summary><b>The HUD does not appear or exits immediately</b></summary>

Check `hud.log` in the program folder. Make sure `pip install -r requirements.txt` succeeded and try `start-hud-admin.bat`. If another HUD instance is already running, the new process exits on purpose.
</details>

<details>
<summary><b>FPS shows "administrator required"</b></summary>

Start with `start-hud-admin.bat`, or run `install-autostart.bat` once so the scheduled task starts it with highest privileges.
</details>

<details>
<summary><b>FPS stays at --</b></summary>

- It is normal when nothing is presenting frames on the desktop; video playback shows the video frame rate and games show the game frame rate.
- Exclusive Fullscreen games cannot be overlaid; switch them to Borderless / Windowed Fullscreen.
- Stale ETW sessions are cleaned up automatically on startup. If needed, run `logman stop HudMonitor -ets` in an elevated terminal and restart. A few anti-cheat games block ETW capture.
- System processes such as `dwm.exe` and `explorer.exe` are skipped when choosing the active game.
</details>

<details>
<summary><b>CPU temperature is missing</b></summary>

Run as administrator and keep the `lhm/` folder intact. `lhm/` is pinned to LibreHardwareMonitor 0.9.3 because newer drivers (such as 0.9.6) failed to read sensors on some machines, returning `null` for every value. If 0.9.3 does not support your CPU, try replacing the DLLs with a newer upstream release and keep a backup. ACPI thermal zones on some laptops report a constant fake value; `acpi_temp` stays `false` by default so the HUD hides the reading instead of showing bad data.
</details>

<details>
<summary><b>GPU temperature / VRAM shows --</b></summary>

These readings come from `nvidia-smi`. They require an NVIDIA GPU and driver; on AMD / Intel graphics those rows stay `--` while everything else works.
</details>

<details>
<summary><b>Can I install it under a non-ASCII path (for example a Chinese folder name)?</b></summary>

Yes. When the install path contains non-ASCII characters, the app copies `lhm/` and `PresentMon.exe` to `C:\ProgramData\HudMonitor\` on first launch and loads them from there (.NET treats non-ASCII paths as network locations, and PresentMon fails with `access denied` when started from one). The cache folder must be writable; if you replace the DLLs in `lhm/` later, delete `C:\ProgramData\HudMonitor\` so the copy is refreshed.
</details>

## Project layout

| Path | Purpose |
|---|---|
| `hud.py` | Main program (UI, collectors, hotkeys, layer logic) |
| `config.json` | Settings |
| `bin/PresentMon.exe` | Intel PresentMon capture binary |
| `lhm/` | LibreHardwareMonitor 0.9.3 DLLs |
| `start-hud.vbs`, `start-hud.ps1` | Silent normal-privilege startup |
| `start-hud-admin.bat` | Elevated startup |
| `stop-hud.bat` | Stop HUD and its PresentMon process |
| `install-autostart.bat` / `uninstall-autostart.bat` | Add / remove the `HudMonitor` scheduled task |
| `find-python.ps1` | Shared `pythonw.exe` discovery helper |
| `docs/` | Screenshots |
| `licenses/`, `THIRD_PARTY_NOTICES.md` | Third-party licenses |

## Privacy and network

- No account, ads, telemetry or update checks.
- Default `report_url` is empty and `stats_port` is 0: the app makes no outbound requests and listens on no ports.
- Data is only sent after you configure `report_url` or enable `stats_port` yourself.
- `hud.log` records startup and window-state diagnostics only.

## Credits and license

- Frame timing: [Intel PresentMon](https://github.com/GameTechDev/PresentMon) (MIT)
- CPU temperature: [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) (MPL-2.0)
- This project: [MIT License](LICENSE)
- See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and `licenses/` for bundled third-party components.

This project is independent and not affiliated with MSI Afterburner or RivaTuner Statistics Server.
