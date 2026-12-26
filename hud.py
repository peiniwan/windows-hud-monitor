# -*- coding: utf-8 -*-
"""
HUD Monitor - 桌面性能悬浮窗
极简数字风格，桌面右上角竖版 / 全屏游戏顶部横条，温度优先显示

快捷键:  Ctrl+Alt+H  显示 / 隐藏
         Ctrl+Alt+T  切换层级（自动 / 始终置顶）
         Ctrl+Alt+D  切换鼠标穿透（穿透后不挡点击）
         Ctrl+Alt+Q  退出
"""

import os
import sys
import json
import time
import csv
import threading
import subprocess
import queue
import socket

try:
    import ctypes
    from ctypes import wintypes
except Exception:
    ctypes = None

# pythonw 下没有 stdout，必须重定向，否则 print 会抛异常
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
    sys.stderr = open(os.devnull, "w")

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE, "config.json")
PRESENTMON = os.path.join(BASE, "bin", "PresentMon.exe")
LOG_PATH = os.path.join(BASE, "hud.log")

# ---------------------------------------------------------------- 配色
BG = "#101215"
WHITE = "#e6e8eb"
MUTED = "#7b818a"
FAINT = "#565b63"
TEAL = "#5DCAA5"
BLUE = "#85B7EB"
AMBER = "#EF9F27"
RED = "#E24A4A"
SEP = "#23272d"

DEFAULTS = {
    "margin_right": 14,
    "margin_top": 12,
    "alpha": 0.60,
    "refresh_ms": 1000,
    "click_through": False,
    "hotkey_toggle": "Ctrl+Alt+H",
    "hotkey_quit": "Ctrl+Alt+Q",
    "show_fps": True,
    "show_frametime": True,
    "show_cpu": True,
    "show_gpu": True,
    "show_vram": True,
    "show_ram": True,
    "show_net": True,
    "temp_warn": 88,
    "temp_hot": 93,
    "window_x": None,
    "window_y": None,
    "report_url": "",
    "report_interval": 5,
    "stats_port": 0,
    "acpi_temp": False,
    "layer_mode": "auto",
}


def log(msg):
    try:
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > 512 * 1024:
            os.remove(LOG_PATH)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def ascii_cache_root():
    """返回一个只含 ASCII 字符的缓存目录（用于中文路径下放 LHM/PresentMon 副本）。"""
    if all(ord(ch) < 128 for ch in BASE):
        return BASE
    for base in (os.environ.get("ProgramData"), r"C:\ProgramData"):
        if base and all(ord(ch) < 128 for ch in base):
            dst = os.path.join(base, "HudMonitor")
            try:
                os.makedirs(dst, exist_ok=True)
                return dst
            except Exception as e:
                log("cache dir failed: %r" % (e,))
    return None


def load_config():
    cfg = dict(DEFAULTS)
    changed = False
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            disk = json.load(f)
        for k in DEFAULTS:
            if k not in disk:
                changed = True
        cfg.update(disk)
    except Exception:
        changed = True
    if changed:
        save_config(cfg)          # 新版本加的配置项自动补进文件，方便用户改
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception as e:
        log("save config failed: %r" % (e,))


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def find_nvidia_smi():
    import shutil
    p = shutil.which("nvidia-smi")
    if p:
        return p
    for c in (r"C:\Windows\System32\nvidia-smi.exe",
              r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"):
        if os.path.exists(c):
            return c
    return None


NO_WINDOW = 0x08000000


def run_quiet(cmd, timeout=4):
    si = None
    if hasattr(subprocess, "STARTUPINFO"):
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          timeout=timeout, startupinfo=si, creationflags=NO_WINDOW,
                          universal_newlines=True)


# ---------------------------------------------------------------- 帧率采集
def clean_etw_sessions():
    """清理 PresentMon 相关的残留 ETW 跟踪会话。
    PresentMon 的 --stop_existing_session 只停「同名」会话，别的名字（比如调试时留下的
    PresentMon / 旧版会话名）会一直占着 ETW provider，导致新会话一条帧事件都收不到。"""
    try:
        out = run_quiet(["logman", "query", "-ets"], timeout=10)
        for line in (out.stdout or "").splitlines():
            parts = line.split()
            if not parts:
                continue
            name = parts[0]
            low = name.lower()
            # 同时清理旧版留下的会话名（hudmonitor / workbuddyhud / wbprobe）
            if low.startswith(("presentmon", "hudmonitor", "workbuddyhud", "wbprobe")):
                run_quiet(["logman", "stop", name, "-ets"], timeout=10)
                log("etw: stopped stale session %s" % name)
    except Exception as e:
        log("etw clean failed: %r" % (e,))


class FpsSource(object):
    """用 PresentMon 抓每一帧的 present 事件，实时算全局 FPS 与 1% Low"""

    def __init__(self):
        self.lock = threading.Lock()
        self.records = []          # (wall_ts, app, ms_between)
        self.fps = 0.0
        self.low = 0.0
        self.state = "off"         # off / running / error
        self.proc = None
        self.pm = PRESENTMON
        if not os.path.exists(PRESENTMON):
            self.state = "missing"
            return
        if not is_admin():
            # PresentMon 需要 ETW 权限，非管理员启动会挂住
            self.state = "need_admin"
            return
        # PresentMon 从中文路径启动时会报 access denied，先复制到 ASCII 缓存路径
        if not all(ord(ch) < 128 for ch in PRESENTMON):
            cache = ascii_cache_root()
            if cache:
                dst = os.path.join(cache, "PresentMon.exe")
                try:
                    import shutil
                    if (not os.path.exists(dst)) or os.path.getsize(dst) != os.path.getsize(PRESENTMON):
                        shutil.copy2(PRESENTMON, dst)
                    self.pm = dst
                except Exception as e:
                    log("presentmon: cache copy failed %r" % (e,))
        threading.Thread(target=self._run, daemon=True).start()
        threading.Thread(target=self._calc, daemon=True).start()

    def _run(self):
        clean_etw_sessions()
        cmd = [self.pm, "--output_stdout", "--v1_metrics",
               "--no_console_stats", "--session_name", "HudMonitor",
               "--stop_existing_session"]
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL,
                                         startupinfo=si, creationflags=NO_WINDOW,
                                         universal_newlines=True, bufsize=1)
            self.state = "running"
        except Exception as e:
            self.state = "error"
            log("presentmon start failed: %r" % (e,))
            return

        reader = csv.reader(self.proc.stdout)
        header = None
        i_app = i_ms = None
        try:
            for row in reader:
                if header is None:
                    header = row
                    for i, name in enumerate(header):
                        low = name.strip().lower()
                        if low == "application":
                            i_app = i
                        elif low == "msbetweenpresents":
                            i_ms = i
                    continue
                if i_app is None or i_ms is None or len(row) <= max(i_app, i_ms):
                    continue
                try:
                    ms = float(row[i_ms])
                except ValueError:
                    continue
                if ms <= 0:
                    continue
                with self.lock:
                    self.records.append((time.time(), row[i_app], ms))
                    if len(self.records) > 4000:
                        del self.records[:2000]
        except Exception as e:
            log("presentmon read failed: %r" % (e,))
        self.state = "error"

    def _calc(self):
        skip = ("dwm.exe", "explorer.exe", "presentmon.exe", "searchhost.exe")
        while True:
            time.sleep(0.5)
            now = time.time()
            with self.lock:
                self.records = [r for r in self.records if now - r[0] <= 3.0]
                recent = [r for r in self.records if now - r[0] <= 1.0]
            if not recent:
                self.fps = 0.0
                self.low = 0.0
                continue
            counts = {}
            for _, app, _ms in recent:
                if app.lower() in skip:
                    continue
                counts[app] = counts.get(app, 0) + 1
            if not counts:
                self.fps = 0.0
                self.low = 0.0
                continue
            target = max(counts, key=counts.get)
            ms_list = sorted(r[2] for r in recent if r[1] == target)
            self.fps = float(len(ms_list))
            if ms_list:
                idx = min(len(ms_list) - 1, int(len(ms_list) * 0.99))
                self.low = 1000.0 / max(ms_list[idx], 0.0001)

    def series(self, n=80):
        """最近 n 帧的帧间隔（毫秒），画帧时间曲线用"""
        skip = ("dwm.exe", "explorer.exe", "presentmon.exe", "searchhost.exe")
        with self.lock:
            recs = self.records[-n * 3:]
        vals = [r[2] for r in recs if r[1].lower() not in skip]
        return vals[-n:]

    def snapshot(self):
        return self.fps, self.low, self.state

    def stop(self):
        try:
            if self.proc:
                self.proc.terminate()
        except Exception:
            pass
        try:
            # 进程被终止不等于 ETW 会话被关掉，留着会挡住下次启动
            run_quiet(["logman", "stop", "HudMonitor", "-ets"], timeout=8)
            run_quiet(["logman", "stop", "WorkBuddyHUD", "-ets"], timeout=8)
        except Exception:
            pass


# ---------------------------------------------------------------- 采集器
class Collector(object):
    def __init__(self, cfg):
        self.cfg = cfg
        self.data = {}
        self.lock = threading.Lock()
        self.alive = threading.Event()
        self.alive.set()
        self.fps = FpsSource()
        self.smi = find_nvidia_smi()
        self._com_ready = False
        self._wmi = None
        self._wmi2 = None
        self._wmi3 = None
        self._lhm_computer = None
        self._lhm_dead = False
        threading.Thread(target=self._init_lhm_dll, daemon=True).start()
        self._temp_warn = cfg.get("temp_warn", 75)
        threading.Thread(target=self._loop, daemon=True).start()

    def _ascii_lhm_dir(self, src):
        """返回只含 ASCII 字符的 LHM 目录。
        .NET 的 Assembly.LoadFrom 遇到中文路径会把它当成网络位置（0x80131515），
        所以路径含非 ASCII 字符时，把文件复制到 ProgramData 下的 ASCII 路径再加载。"""
        import shutil
        if all(ord(ch) < 128 for ch in src):
            return src
        dst = None
        for base in (os.environ.get("ProgramData"), r"C:\ProgramData"):
            if base and all(ord(ch) < 128 for ch in base):
                dst = os.path.join(base, "HudMonitor", "lhm")
                break
        if not dst:
            return None
        try:
            if not os.path.exists(os.path.join(dst, "LibreHardwareMonitorLib.dll")):
                log("lhm: non-ascii path, copying runtime files to %s" % dst)
                for root, dirs, files in os.walk(src):
                    rel = os.path.relpath(root, src)
                    out = dst if rel == "." else os.path.join(dst, rel)
                    os.makedirs(out, exist_ok=True)
                    for fn in files:
                        if fn.lower().endswith(".pdb"):
                            continue
                        s = os.path.join(root, fn)
                        d = os.path.join(out, fn)
                        if (not os.path.exists(d)) or os.path.getsize(d) != os.path.getsize(s):
                            shutil.copy2(s, d)
            return dst
        except Exception as e:
            log("lhm: copy to ascii path failed %r" % (e,))
            return None

    def _init_lhm_dll(self):
        """直接用 LibreHardwareMonitorLib.dll 读 CPU 核心温度。
        很多笔记本的 ACPI 热区读数是固定值（不跟负载变化），LHM 的内核驱动能直接
        读取核心温度。加载驱动需要管理员权限，所以 HUD 需要以最高权限运行。"""
        self._lhm_computer = None
        try:
            lhm_dir = self._ascii_lhm_dir(os.path.join(BASE, "lhm"))
            if not lhm_dir:
                log("lhm: no ascii-safe path available")
                return
            dll = os.path.join(lhm_dir, "LibreHardwareMonitorLib.dll")
            if not os.path.exists(dll):
                log("lhm: dll not found")
                return
            cwd = os.getcwd()
            os.chdir(lhm_dir)       # 依赖的 HidSharp 等要在同目录才能被 .NET 找到
            try:
                import clr
                clr.AddReference(dll)
                from LibreHardwareMonitor.Hardware import Computer
                c = Computer()
                c.IsCpuEnabled = True
                c.Open()
                self._lhm_computer = c
                log("lhm: dll opened")
                # 立刻验一次：读不到温度说明驱动没加载，直接停用，别每 2 秒白跑
                if self._lhm_cpu_temp() is None:
                    self._lhm_dead = True
                    log("lhm: no cpu temp available, disabled")
            finally:
                os.chdir(cwd)
        except Exception as e:
            log("lhm: dll failed %r" % (e,))
            self._lhm_computer = None

    def _lhm_cpu_temp(self):
        if getattr(self, "_lhm_dead", False):
            return None
        c = getattr(self, "_lhm_computer", None)
        if c is None:
            return None
        try:
            best = None
            for h in c.Hardware:
                if "Cpu" not in str(h.HardwareType):
                    continue
                h.Update()
                for s in h.Sensors:
                    if str(s.SensorType) != "Temperature":
                        continue
                    v = s.Value
                    if v is None:
                        continue
                    v = float(v)
                    if v <= 0 or v > 130:
                        continue
                    name = str(s.Name)
                    if "Package" in name or "Core Max" in name:
                        return v
                    if best is None or v > best:
                        best = v
            return best
        except Exception:
            return None

    def _gpu(self):
        if not self.smi:
            return None
        try:
            out = run_quiet([self.smi,
                             "--query-gpu=utilization.gpu,temperature.gpu,"
                             "memory.used,memory.total,clocks.gr,clocks.mem,power.draw",
                             "--format=csv,noheader,nounits"])
            line = (out.stdout or "").strip().splitlines()
            if not line:
                return None
            parts = [p.strip() for p in line[0].split(",")]

            def f(i):
                try:
                    return float(parts[i])
                except Exception:
                    return None

            return {
                "util": f(0),
                "temp": f(1),
                "vram_used": (f(2) or 0) / 1024.0,
                "vram_total": (f(3) or 0) / 1024.0,
                "gpu_clock": f(4),
                "mem_clock": f(5),
                "gpu_power": f(6),
            }
        except Exception:
            return None

    def _cpu_temp(self):
        """CPU 温度：优先 LHM 的核心温度；acpi_temp 开启时才回退系统 ACPI 热区"""
        try:
            import pythoncom
            import win32com.client
        except Exception:
            return None
        try:
            if not self._com_ready:
                pythoncom.CoInitialize()
                self._wmi = win32com.client.GetObject(r"winmgmts:\\.\root\wmi")
                self._wmi2 = win32com.client.GetObject(r"winmgmts:\\.\root\cimv2")
                self._com_ready = True
        except Exception:
            self._com_ready = False
            return None

        v = self._lhm_cpu_temp()
        if v is not None:
            return v
        # 部分机器的 ACPI 热区是固定值（不跟负载走），默认不启用；
        # 宁可不显示，也不显示假数据。需要回退 ACPI 热区时在 config 里打开 acpi_temp。
        if not self.cfg.get("acpi_temp", False):
            return None

        try:
            rows = self._wmi.ExecQuery(
                "SELECT CurrentTemperature FROM MSAcpi_ThermalZoneTemperature")
            vals = []
            for r in rows:
                try:
                    v = float(r.CurrentTemperature) / 10.0 - 273.15
                except Exception:
                    continue
                if -20 < v < 130:
                    vals.append(v)
            if not vals:
                return None
            return max(vals)
        except Exception:
            self._com_ready = False
            self._wmi = None
            return None

    def _cpu_clock(self):
        """真实睿频频率。
        psutil.cpu_freq() 在 Windows 上只会返回基础频率，
        必须用性能计数器 PercentProcessorPerformance 乘基础频率才能得到实际睿频。"""
        try:
            if not self._com_ready or self._wmi2 is None:
                return None
            rows = self._wmi2.ExecQuery(
                "SELECT PercentProcessorPerformance,ProcessorFrequency "
                "FROM Win32_PerfFormattedData_Counters_ProcessorInformation "
                "WHERE Name='_Total'")
            for r in rows:
                base = float(r.ProcessorFrequency)
                perf = float(r.PercentProcessorPerformance)
                if base > 0 and perf >= 0:
                    return base * perf / 100.0
        except Exception:
            self._com_ready = False
            self._wmi = None
            self._wmi2 = None
        return None

    def _loop(self):
        try:
            import psutil
        except Exception as e:
            log("psutil missing: %r" % (e,))
            return

        psutil.cpu_percent(None)
        time.sleep(0.4)
        last_io = psutil.net_io_counters()
        last_t = time.time()
        tick = 0

        while self.alive.is_set():
            t0 = time.time()
            tick += 1
            d = {}
            try:
                d["cpu"] = psutil.cpu_percent(None)
                vm = psutil.virtual_memory()
                d["ram_used"] = vm.used / 1073741824.0
                d["ram_total"] = vm.total / 1073741824.0
                d["ram_pct"] = vm.percent

                io = psutil.net_io_counters()
                now = time.time()
                dt = max(now - last_t, 0.001)
                d["net_down"] = (io.bytes_recv - last_io.bytes_recv) / dt / 1048576.0
                d["net_up"] = (io.bytes_sent - last_io.bytes_sent) / dt / 1048576.0
                last_io, last_t = io, now

                g = self._gpu()
                if g:
                    d.update(g)

                if tick % 2 == 1:
                    d["cpu_temp"] = self._cpu_temp()
                    d["cpu_mhz"] = self._cpu_clock()
                else:
                    d["cpu_temp"] = self.data.get("cpu_temp")
                    d["cpu_mhz"] = self.data.get("cpu_mhz")

                fps, low, state = self.fps.snapshot()
                d["fps"], d["fps_low"], d["fps_state"] = fps, low, state

                with self.lock:
                    self.data = d
            except Exception as e:
                log("collect error: %r" % (e,))

            spent = time.time() - t0
            self.alive.wait(max(0.2, self.cfg.get("refresh_ms", 1000) / 1000.0 - spent))

    def snapshot(self):
        with self.lock:
            return dict(self.data)

    def stop(self):
        self.alive.clear()
        self.fps.stop()


# ---------------------------------------------------------------- 上报/JSON 输出
def build_payload(d):
    """把采集结果整理成对外的 JSON（悬浮窗推送和本地 HTTP 接口共用）"""
    def r1(v):
        return None if v is None else round(float(v), 1)

    def ri(v):
        return None if v is None else int(round(float(v)))

    fps = float(d.get("fps") or 0)
    vu = d.get("vram_used")
    vt = d.get("vram_total")
    return {
        "ts": time.time(),
        "host": socket.gethostname(),
        "fps": ri(fps) if fps >= 1 else 0,
        "fps_low": ri(d.get("fps_low")) if fps >= 1 else 0,
        "fps_state": d.get("fps_state"),
        "cpu": r1(d.get("cpu")),
        "cpu_temp": ri(d.get("cpu_temp")),
        "cpu_mhz": ri(d.get("cpu_mhz")),
        "gpu": ri(d.get("util")),
        "gpu_temp": ri(d.get("temp")),
        "gpu_clock": ri(d.get("gpu_clock")),
        "gpu_power": r1(d.get("gpu_power")),
        "vram_used": r1(vu),
        "vram_total": r1(vt),
        "vram_pct": ri(vu / vt * 100) if (vu and vt) else None,
        "ram_used": r1(d.get("ram_used")),
        "ram_total": r1(d.get("ram_total")),
        "ram_pct": ri(d.get("ram_pct")),
        "net_down": r1(d.get("net_down")),
        "net_up": r1(d.get("net_up")),
    }


class StatsServer(object):
    """可选的本地只读 JSON 接口（默认关闭，config.json 里把 stats_port 设为端口号开启）。
    只允许内网/回环地址访问，返回和推送相同结构的 JSON。"""

    ALLOW_PREFIX = ("192.168.", "10.", "100.", "127.", "172.16.", "172.17.",
                    "172.18.", "172.19.", "172.2", "172.30.", "172.31.")

    def __init__(self, collector, port=18080):
        self.col = collector
        self.port = port
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        col = self.col
        allow = self.ALLOW_PREFIX

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                ip = self.client_address[0]
                if not ip.startswith(allow):
                    self.send_error(403)
                    return
                d = col.snapshot()
                body = json.dumps(build_payload(d) if d else {"error": "还没采到"},
                                  ensure_ascii=False).encode("utf-8")
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(body)
                except Exception:
                    pass

            def log_message(self, *a):
                pass

        try:
            ThreadingHTTPServer(("0.0.0.0", self.port), H).serve_forever()
        except Exception as e:
            log("stats server failed: %r" % (e,))


class Reporter(object):
    """把采集到的数据定时 POST 到 config.json 里配置的 report_url（可选）。
    report_url 留空则不启动；连不上就静默退避，不影响本地悬浮窗。"""

    def __init__(self, cfg, collector):
        self.cfg = cfg
        self.col = collector
        self.url = str(cfg.get("report_url") or "").strip()
        self.alive = True
        self.ok = None
        self.last_err = ""
        if self.url:
            threading.Thread(target=self._loop, daemon=True).start()

    def _payload(self, d):
        return build_payload(d)

    def _loop(self):
        import urllib.request

        while self.alive:
            d = self.col.snapshot()
            if d:
                try:
                    body = json.dumps(self._payload(d)).encode("utf-8")
                    req = urllib.request.Request(
                        self.url, data=body,
                        headers={"Content-Type": "application/json"}, method="POST")
                    urllib.request.urlopen(req, timeout=4).read(64)
                    if self.ok is not True:
                        log("report ok -> %s" % self.url)
                    self.ok = True
                except Exception as e:
                    if self.ok is not False:
                        log("report failed: %r" % (e,))
                    self.ok = False
                    self.last_err = repr(e)
                    time.sleep(8)       # 连不上就退避，别刷日志
            time.sleep(max(1, int(self.cfg.get("report_interval", 2))))

    def stop(self):
        self.alive = False


# ---------------------------------------------------------------- 热键
def hotkey_thread(cfg, q):
    if ctypes is None:
        return
    u = ctypes.windll.user32
    MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000

    def vk(name):
        return ord(name.upper()[0])

    ids = {}
    try:
        k1 = cfg.get("hotkey_toggle", "Ctrl+Alt+H").split("+")[-1]
        k2 = cfg.get("hotkey_quit", "Ctrl+Alt+Q").split("+")[-1]
        if u.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, vk(k1)):
            ids[1] = "toggle"
        if u.RegisterHotKey(None, 2, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, vk(k2)):
            ids[2] = "quit"
        if u.RegisterHotKey(None, 3, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("D")):
            ids[3] = "click"
        if u.RegisterHotKey(None, 4, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("T")):
            ids[4] = "layer"
    except Exception as e:
        log("hotkey register failed: %r" % (e,))
        return

    msg = wintypes.MSG()
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == 0x0312:  # WM_HOTKEY
            name = ids.get(int(msg.wParam) & 0xFFFF)
            if name:
                q.put(name)


# ---------------------------------------------------------------- 主窗口
class Hud(object):
    def __init__(self):
        import tkinter as tk
        from tkinter import font as tkfont
        self.tk = tk
        self.cfg = load_config()

        # DPI 感知：避免高缩放比例下字糊
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
        try:
            self.dsf = ctypes.windll.user32.GetDpiForSystem() / 96.0
        except Exception:
            self.dsf = 1.0
        try:
            forced = float(os.environ.get("HUD_SCALE") or 0)   # 调试用：强制放大倍数出高清截图
            if forced > 0:
                self.dsf = forced
        except Exception:
            pass

        # 窗口必须先于字体对象创建，否则 tkfont 拿不到 tk 解释器
        self.root = tk.Tk()
        self.root.withdraw()

        s = self.dsf
        self.W = int(round(194 * s))
        self.PAD = int(round(14 * s))
        self.FONT_NUM = tkfont.Font(family="Consolas", size=-int(round(33 * s)))
        self.FONT_LBL = tkfont.Font(family="Microsoft YaHei UI", size=-int(round(11 * s)))
        self.FONT_VAL = tkfont.Font(family="Consolas", size=-int(round(13 * s)))
        self.FONT_SML = tkfont.Font(family="Consolas", size=-int(round(10 * s)))
        self.FONT_BAR_NUM = tkfont.Font(family="Consolas", size=-int(round(23 * s)))
        self.FONT_BAR_LBL = tkfont.Font(family="Microsoft YaHei UI", size=-int(round(10 * s)))
        self.FONT_BAR_VAL = tkfont.Font(family="Consolas", size=-int(round(12 * s)))

        self.fps_y = int(round(18 * s))
        self.num_y = int(round(42 * s))
        self.g_y0 = int(round(58 * s))
        self.g_h = int(round(26 * s))
        self.sep_y = int(round(94 * s))
        self.row_h = int(round(26 * s))
        self.row_y0 = int(round(112 * s))
        self.val_x = self.PAD + int(round(38 * s))

        self.rows = []
        if self.cfg.get("show_cpu", True):
            self.rows.append(("cpu", "CPU"))
        if self.cfg.get("show_gpu", True):
            self.rows.append(("gpu", "GPU"))
        if self.cfg.get("show_vram", True):
            self.rows.append(("vram", "显存"))
        if self.cfg.get("show_ram", True):
            self.rows.append(("ram", "内存"))
        if self.cfg.get("show_net", True):
            self.rows.append(("netd", "下行"))
            self.rows.append(("netu", "上行"))

        # 高度按行数算，末行下方只留半个行高 + 一点呼吸位，不留大片空白
        self.mode = "column"
        self._size_column()

        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", float(self.cfg.get("alpha", 0.90)))
        self.root.configure(bg=BG)

        forced = os.environ.get("HUD_MODE")
        self._force_mode = forced in ("bar", "column")
        if self._force_mode:
            self.mode = forced
            if self.mode == "bar":
                self._size_bar()
            else:
                self._size_column()

        self.canvas = tk.Canvas(self.root, width=self.W, height=self.H,
                                bg=BG, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)

        self.items = {}
        if self.mode == "bar":
            self._build_bar()
        else:
            self._build_column()

        self.root.geometry("%dx%d+%d+%d" % (self.W, self.H, 0, 0))
        self.root.update_idletasks()
        self.hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        self._place()
        self._style_window()

        self.visible = True
        self._on_top = None
        self._auto_hidden = False
        self._layer_dbg = False
        self.through = bool(self.cfg.get("click_through", False))
        if self.through:
            self._set_click_through(True)

        self.collector = Collector(self.cfg)
        self.reporter = Reporter(self.cfg, self.collector)
        self.stats_server = None
        stats_port = int(self.cfg.get("stats_port", 0) or 0)
        if stats_port > 0:
            self.stats_server = StatsServer(self.collector, stats_port)

        self.q = queue.Queue()
        threading.Thread(target=hotkey_thread, args=(self.cfg, self.q), daemon=True).start()

        self._bind_drag()
        try:
            # 显示但不抢焦点，避免开机时把正在打字的窗口顶掉
            self._show_noactivate()
        except Exception:
            self.root.deiconify()
        self.root.after(150, self._poll)
        self.root.after(300, self._refresh)
        self.root.after(1200, self._update_layer)   # 启动首次稍晚一点，等窗口稳定

        shot = os.environ.get("HUD_SHOT")
        if shot:
            self.root.after(6500, lambda: self._self_shot(shot))

    # -------------------------------------------------- 自截图（调试用）
    def _self_shot(self, path):
        try:
            self.collector.stop()
            from ctypes import wintypes
            from PIL import Image
            u = ctypes.windll.user32
            g = ctypes.windll.gdi32
            self.root.attributes("-alpha", 1.0)
            self.root.update()

            hwnd = self.hwnd
            r = wintypes.RECT()
            u.GetWindowRect(hwnd, ctypes.byref(r))
            w, h = r.right - r.left, r.bottom - r.top

            hdc = u.GetWindowDC(hwnd)
            mdc = g.CreateCompatibleDC(hdc)
            bmp = g.CreateCompatibleBitmap(hdc, w, h)
            g.SelectObject(mdc, bmp)
            u.PrintWindow(hwnd, mdc, 2)

            class BIH(ctypes.Structure):
                _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                            ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                            ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                            ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                            ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                            ("biClrImportant", wintypes.DWORD)]

            bi = BIH()
            bi.biSize = ctypes.sizeof(BIH)
            bi.biWidth = w
            bi.biHeight = -h
            bi.biPlanes = 1
            bi.biBitCount = 32
            bi.biCompression = 0
            buf = ctypes.create_string_buffer(w * h * 4)
            g.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)

            img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1)
            img.convert("RGB").save(path)

            g.DeleteObject(bmp)
            g.DeleteDC(mdc)
            u.ReleaseDC(hwnd, hdc)
            log("shot saved %s (%dx%d)" % (path, w, h))
        except Exception as e:
            log("shot failed: %r" % (e,))
        os._exit(0)

    # -------------------------------------------------- 绘制
    def _size_column(self):
        s = self.dsf
        self.W = int(round(194 * s))
        self.H = self.row_y0 + max(0, len(self.rows) - 1) * self.row_h + int(round(24 * s))

    def _size_bar(self):
        s = self.dsf
        self.W = int(round(560 * s))
        self.H = int(round(46 * s))

    def _build_column(self):
        c, s = self.canvas, self.dsf
        c.create_text(self.PAD, self.fps_y, text="FPS", anchor="w",
                      fill=MUTED, font=self.FONT_SML)
        self.items["fps"] = c.create_text(self.PAD, self.num_y, text="--",
                                          anchor="w", fill=TEAL, font=self.FONT_NUM)
        self.items["fps_low"] = c.create_text(self.W - self.PAD, self.num_y,
                                              text="", anchor="e", fill=FAINT,
                                              font=self.FONT_SML)
        # 帧时间曲线：横轴最近 80 帧，纵轴 0~33ms（33ms 约等于 30fps 的帧预算）
        self.items["graph"] = c.create_line(
            self.PAD, self.g_y0 + self.g_h, self.PAD, self.g_y0 + self.g_h,
            fill=TEAL, width=1, capstyle="round", joinstyle="round")
        self.items["hint"] = c.create_text(
            self.W // 2, self.g_y0 + self.g_h // 2, text="",
            fill=FAINT, font=self.FONT_SML)
        c.create_line(self.PAD, self.sep_y, self.W - self.PAD, self.sep_y,
                      fill=SEP, width=1)

        for i, (key, label) in enumerate(self.rows):
            y = self.row_y0 + i * self.row_h
            c.create_text(self.PAD, y, text=label, anchor="w",
                          fill=MUTED, font=self.FONT_LBL)
            self.items[key] = c.create_text(self.val_x, y, text="--",
                                            anchor="w", fill=WHITE, font=self.FONT_VAL)

    def _build_bar(self):
        """游戏时用的横条：只留 FPS / CPU / GPU / 显存，顶在屏幕顶部居中"""
        c, s = self.canvas, self.dsf
        cy = self.H // 2

        def X(v):
            return int(round(v * s))

        self.items["fps"] = c.create_text(X(56), cy, text="--", anchor="e",
                                          fill=TEAL, font=self.FONT_BAR_NUM)
        c.create_text(X(62), cy + X(2), text="FPS", anchor="w",
                      fill=MUTED, font=self.FONT_BAR_LBL)

        def sep(x):
            c.create_line(X(x), cy - X(13), X(x), cy + X(13), fill=SEP, width=1)

        def cell(label, lx, vx, key):
            c.create_text(X(lx), cy, text=label, anchor="w",
                          fill=MUTED, font=self.FONT_BAR_LBL)
            self.items[key] = c.create_text(X(vx), cy, text="--", anchor="w",
                                            fill=WHITE, font=self.FONT_BAR_VAL)

        sep(92)
        cell("CPU", 104, 136, "cpu")
        sep(250)
        cell("GPU", 262, 294, "gpu")
        sep(408)
        cell("显存", 420, 458, "vram")

    def _switch_mode(self, mode):
        """竖版（桌面）↔ 横条（游戏）切换，需要重建画布"""
        if self.mode == mode:
            return
        self.mode = mode
        try:
            self.canvas.destroy()
        except Exception:
            pass
        self.items = {}
        if mode == "bar":
            self._size_bar()
        else:
            self._size_column()
        self.canvas = self.tk.Canvas(self.root, width=self.W, height=self.H,
                                     bg=BG, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        if mode == "bar":
            self._build_bar()
        else:
            self._build_column()
        self._bind_drag()
        self._place()
        try:
            self.root.update_idletasks()
        except Exception:
            pass
        log("layout -> %s %dx%d" % (mode, self.W, self.H))

    def _target_xy(self):
        try:
            sw = self.root.winfo_screenwidth()
        except Exception:
            sw = 1920
        if self.mode == "bar":
            # 游戏横条：顶部居中，紧贴屏幕边缘
            return (sw - self.W) // 2, 0
        x = self.cfg.get("window_x")
        y = self.cfg.get("window_y")
        if x is None or y is None:
            x = sw - self.W - int(self.cfg.get("margin_right", 14))
            y = int(self.cfg.get("margin_top", 12))
        return int(x), int(y)

    def _place(self):
        x, y = self._target_xy()
        self.root.geometry("%dx%d+%d+%d" % (self.W, self.H, x, y))

    def _style_window(self):
        try:
            u = ctypes.windll.user32
            GWL_EXSTYLE = -20
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_TOOLWINDOW = 0x00000080
            ex = u.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
            u.SetWindowLongW(self.hwnd, GWL_EXSTYLE,
                             ex | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
        except Exception as e:
            log("style failed: %r" % (e,))

    def _set_click_through(self, on):
        try:
            u = ctypes.windll.user32
            GWL_EXSTYLE = -20
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_LAYERED = 0x00080000
            ex = u.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
            if on:
                ex |= (WS_EX_TRANSPARENT | WS_EX_LAYERED)
            else:
                ex &= ~WS_EX_TRANSPARENT
            u.SetWindowLongW(self.hwnd, GWL_EXSTYLE, ex)
            self.through = on
        except Exception as e:
            log("click through failed: %r" % (e,))

    # -------------------------------------------------- 层级：平时沉到桌面，全屏游戏时浮上来
    def _is_fullscreen(self, hwnd):
        try:
            u = ctypes.windll.user32
            if not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
                return False
            buf = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(hwnd, buf, 256)
            if buf.value in ("Progman", "WorkerW", "Shell_TrayWnd",
                             "Windows.UI.Core.CoreWindow", "ApplicationFrameWindow"):
                return False
            r = wintypes.RECT()
            u.GetWindowRect(hwnd, ctypes.byref(r))
            sw = u.GetSystemMetrics(0)
            sh = u.GetSystemMetrics(1)
            # 必须真正盖满整块屏幕才算全屏。普通最大化窗口的高度是「屏幕高 - 任务栏」，
            # 只用比例判断（比如 96%）会把最大化窗口错判成全屏。
            tol = 4
            return (r.left <= tol and r.top <= tol
                    and r.right >= sw - tol and r.bottom >= sh - tol)
        except Exception:
            return False

    def _any_fullscreen_window(self):
        try:
            u = ctypes.windll.user32
            hit = []
            PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

            def cb(h, l):
                if self._is_fullscreen(h):
                    hit.append(h)
                    return False
                return True

            u.EnumWindows(PROC(cb), 0)
            return bool(hit)
        except Exception:
            return False

    def _want_on_top(self):
        mode = str(self.cfg.get("layer_mode", "auto")).lower()
        if mode == "always_top":
            return True
        if mode == "desktop":
            return False
        try:
            u = ctypes.windll.user32
            fg = u.GetForegroundWindow()
        except Exception:
            return True
        if not self._layer_dbg:
            self._layer_dbg = True
            buf = ctypes.create_unicode_buffer(256)
            if fg:
                u.GetClassNameW(fg, buf, 256)
            log("layer probe: fg=%s class=[%s] full=%s any=%s"
                % (fg, buf.value, self._is_fullscreen(fg) if fg else "-",
                   self._any_fullscreen_window()))
        # 拿不到前台窗口（跨会话/权限异常）时不做判断，保持置顶，宁可看得到也别丢功能
        if not fg or fg == self.hwnd:
            return self._any_fullscreen_window()
        return self._is_fullscreen(fg)

    def _apply_layer(self, on_top):
        try:
            u = ctypes.windll.user32
            SWP = 0x0001 | 0x0002 | 0x0010      # NOSIZE | NOMOVE | NOACTIVATE
            u.SetWindowPos(self.hwnd, -1 if on_top else -2, 0, 0, 0, 0, SWP)
        except Exception as e:
            log("apply layer failed: %r" % (e,))
        if on_top != self._on_top:
            log("layer -> %s" % ("topmost" if on_top else "normal"))
        self._on_top = on_top

    def _foreground_info(self):
        try:
            u = ctypes.windll.user32
            fg = u.GetForegroundWindow()
            if not fg:
                return 0, ""
            buf = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(fg, buf, 256)
            return fg, buf.value
        except Exception:
            return 0, ""

    def _show_noactivate(self):
        """显示但不抢焦点，并补一次定位。
        ShowWindow 绕过了 Tk 自己的 map 流程，Tk 挂起的 geometry 不会自动生效 ——
        刚启动的窗口会停在 (0,0)，而不是 config 里记的右上角。
        定位用 Win32 直接做，不能碰 Tk（update_idletasks / geometry 会顺手把窗口激活，
        开机时会把用户正在打字的窗口顶掉）。"""
        u = ctypes.windll.user32
        u.ShowWindow(self.hwnd, 4)   # SW_SHOWNOACTIVATE
        x, y = self._target_xy()
        SWP_NOSIZE, SWP_NOZORDER, SWP_NOACTIVATE = 0x0001, 0x0004, 0x0010
        u.SetWindowPos(self.hwnd, 0, x, y, 0, 0,
                       SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)

    def _auto_show(self, show):
        """auto 模式下按需显示/隐藏。
        用 ShowWindow(SW_SHOWNOACTIVATE/SW_HIDE) 而不是 withdraw/deiconify ——
        deiconify 会把窗口激活成前台，抢走游戏/浏览器的焦点，判断逻辑也会被自己骗到。
        状态变量记的和窗口真实状态可能跑偏（别的东西 ShowWindow 过它、被系统最小化、
        按过 Ctrl+Alt+H），所以每轮都核对一次真实可见性，跑偏了就补一刀。"""
        if show == (not self._auto_hidden):
            try:
                u = ctypes.windll.user32
                if show and not u.IsWindowVisible(self.hwnd):
                    self._show_noactivate()
                    self._apply_layer(True)
                    log("auto show (repair, was invisible)")
                elif not show and u.IsWindowVisible(self.hwnd):
                    u.ShowWindow(self.hwnd, 0)
                    log("auto hide (repair, was visible)")
            except Exception as e:
                log("auto repair failed: %r" % (e,))
            return
        try:
            if show:
                self._show_noactivate()
            else:
                ctypes.windll.user32.ShowWindow(self.hwnd, 0)   # SW_HIDE
            self._auto_hidden = not show
            log("auto %s" % ("show" if show else "hide"))
        except Exception as e:
            log("auto show failed: %r" % (e,))

    def _update_layer(self):
        try:
            mode = str(self.cfg.get("layer_mode", "auto")).lower()
            fg, cls = self._foreground_info()
            on_desktop = (fg == 0 or cls in ("Progman", "WorkerW", "Shell_TrayWnd"))
            if fg and fg == self.hwnd:
                # 前台被自己占着（刚启动/刚显示），前台判断不可用，改用枚举找全屏窗口
                full = self._any_fullscreen_window()
            else:
                full = bool(fg) and self._is_fullscreen(fg)

            if not self._layer_dbg:
                self._layer_dbg = True
                log("probe: fg=%s self=%s cls=[%s] desktop=%s full=%s"
                    % (fg, self.hwnd, cls, on_desktop, full))

            # 布局跟着「是不是在玩游戏」走：游戏里横条，其他时候竖版
            if not self._force_mode:
                self._switch_mode("bar" if full else "column")
            if full:
                self._apply_layer(True)   # 游戏里必须压在最上层，否则被画面盖住

            if mode == "always_top":
                self._auto_show(True)
                self._apply_layer(True)
            elif mode == "desktop":
                self._auto_show(True)
                self._apply_layer(True)
            else:
                if fg and fg == self.hwnd:
                    # 前台是面板自己，判断不出用户在用什么，保持现状
                    pass
                elif on_desktop:
                    self._auto_show(True)
                    # 桌面态也得置顶：按 Win+D 时资源管理器把墙纸层（WorkerW）抬到了
                    # 所有非置顶窗口之上，非置顶会被墙纸盖住——窗口 IsWindowVisible 仍为 1，
                    # 屏幕上却什么都没有。HWND_TOP 也压不过它，只有 topmost 能浮上来。
                    self._apply_layer(True)
                elif full:
                    self._auto_show(True)
                    self._apply_layer(True)
                else:
                    self._auto_show(False)
        except Exception as e:
            log("layer loop error: %r" % (e,))
        self.root.after(500, self._update_layer)

    # -------------------------------------------------- 拖动
    def _bind_drag(self):
        self._dx = 0
        self._dy = 0
        self.canvas.bind("<Button-1>", self._drag_start)
        self.canvas.bind("<B1-Motion>", self._drag_move)
        self.canvas.bind("<ButtonRelease-1>", self._drag_end)

    def _drag_start(self, e):
        if self.through or self.mode == "bar":
            return
        self._dx, self._dy = e.x_root, e.y_root

    def _drag_move(self, e):
        if self.through or self.mode == "bar":
            return
        x = self.root.winfo_x() + (e.x_root - self._dx)
        y = self.root.winfo_y() + (e.y_root - self._dy)
        self._dx, self._dy = e.x_root, e.y_root
        self.root.geometry("+%d+%d" % (x, y))

    def _drag_end(self, e):
        if self.through or self.mode == "bar":
            return
        self.cfg["window_x"] = self.root.winfo_x()
        self.cfg["window_y"] = self.root.winfo_y()
        save_config(self.cfg)

    # -------------------------------------------------- 刷新
    @staticmethod
    def _fmt_speed(v):
        if v >= 1.0:
            return "%.1f MB/s" % v
        return "%d KB/s" % int(v * 1024)

    def _color_for_temp(self, t):
        if t is None:
            return WHITE
        if t >= self.cfg.get("temp_hot", 85):
            return RED
        if t >= self.cfg.get("temp_warn", 75):
            return AMBER
        return WHITE

    def _refresh(self):
        d = self.collector.snapshot()
        try:
            if "fps" in self.items:
                st = d.get("fps_state", "off")
                fps = d.get("fps", 0)
                low_it = self.items.get("fps_low")
                hint = ""
                if st == "running" and fps >= 1:
                    self.canvas.itemconfig(self.items["fps"],
                                           text="%d" % round(fps), fill=TEAL)
                    if low_it:
                        self.canvas.itemconfig(
                            low_it, text="1%% %d" % round(d.get("fps_low", 0)))
                else:
                    self.canvas.itemconfig(self.items["fps"], text="--", fill=FAINT)
                    if low_it:
                        self.canvas.itemconfig(low_it, text="")
                    if st == "need_admin":
                        hint = "需要管理员权限"
                    elif st == "running":
                        hint = "开游戏后显示帧率"
                    else:
                        hint = "帧率采集未启动"
                if "hint" in self.items:
                    self.canvas.itemconfig(self.items["hint"], text=hint)

            if "graph" in self.items:
                ser = self.collector.fps.series(80)
                # 桌面空闲时每秒只有一两帧，画出来是一条贴底的假红线，宁可不画
                if d.get("fps", 0) >= 5 and len(ser) >= 5:
                    span = float(self.W - 2 * self.PAD)
                    step = span / float(len(ser) - 1)
                    pts = []
                    for i, ms in enumerate(ser):
                        t = min(1.0, max(0.0, ms / 33.3))
                        pts.extend([self.PAD + i * step, self.g_y0 + t * self.g_h])
                    self.canvas.coords(self.items["graph"], *pts)
                    avg = sum(ser) / len(ser)
                    col = TEAL if avg <= 20 else (AMBER if avg <= 33 else RED)
                    self.canvas.itemconfig(self.items["graph"], fill=col)
                else:
                    self.canvas.coords(self.items["graph"],
                                       self.PAD, self.g_y0 + self.g_h,
                                       self.PAD, self.g_y0 + self.g_h)

            if "cpu" in self.items:
                pct = d.get("cpu")
                t = d.get("cpu_temp")
                mhz = d.get("cpu_mhz")
                if pct is None:
                    txt = "--"
                else:
                    txt = "%2d°  %3d%%" % (round(t), round(pct)) if t else "%3d%%" % round(pct)
                    if mhz:
                        txt += "  %.1fG" % (mhz / 1000.0)
                col = self._color_for_temp(t) if t else WHITE
                self.canvas.itemconfig(self.items["cpu"], text=txt, fill=col)

            if "gpu" in self.items:
                g = d
                if g.get("util") is None:
                    self.canvas.itemconfig(self.items["gpu"], text="--", fill=FAINT)
                else:
                    txt = "%2d°  %3d%%" % (round(g["temp"]), round(g["util"]))
                    pw = g.get("gpu_power")
                    if pw:
                        txt += "  %2dW" % round(pw)
                    self.canvas.itemconfig(self.items["gpu"], text=txt,
                                           fill=self._color_for_temp(g["temp"]))

            if "vram" in self.items:
                vu, vt = d.get("vram_used"), d.get("vram_total")
                if vt:
                    txt = "%4.1f/%.1fG  %2d%%" % (vu, vt, round(vu / vt * 100))
                else:
                    txt = "--"
                self.canvas.itemconfig(self.items["vram"], text=txt, fill=WHITE)

            if "ram" in self.items:
                ru, rt = d.get("ram_used"), d.get("ram_total")
                if rt:
                    txt = "%4.1f/%.1fG  %2d%%" % (ru, rt, round(d.get("ram_pct") or 0))
                else:
                    txt = "--"
                self.canvas.itemconfig(self.items["ram"], text=txt, fill=WHITE)

            if "netd" in self.items:
                self.canvas.itemconfig(self.items["netd"],
                                       text=self._fmt_speed(d.get("net_down", 0)) if d else "--",
                                       fill=BLUE)
                self.canvas.itemconfig(self.items["netu"],
                                       text=self._fmt_speed(d.get("net_up", 0)) if d else "--",
                                       fill=BLUE)
        except Exception as e:
            log("refresh error: %r" % (e,))

        self.root.after(int(self.cfg.get("refresh_ms", 1000)), self._refresh)

    # -------------------------------------------------- 快捷键响应
    def _poll(self):
        try:
            while True:
                act = self.q.get_nowait()
                if act == "toggle":
                    self.toggle()
                elif act == "quit":
                    self.quit()
                    return
                elif act == "click":
                    self._set_click_through(not self.through)
                elif act == "layer":
                    self.toggle_layer()
        except queue.Empty:
            pass
        self.root.after(120, self._poll)

    def toggle_layer(self):
        """Ctrl+Alt+T：在「自动（桌面/游戏）」和「始终置顶」之间切换"""
        cur = str(self.cfg.get("layer_mode", "auto")).lower()
        nxt = "always_top" if cur != "always_top" else "auto"
        self.cfg["layer_mode"] = nxt
        save_config(self.cfg)
        self._apply_layer(self._want_on_top())
        log("layer mode -> %s" % nxt)

    def toggle(self):
        if self.visible:
            self.root.withdraw()
            self.visible = False
        else:
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            self.visible = True
            self._keep_top_once()

    def _keep_top_once(self):
        self._apply_layer(self._want_on_top())

    def quit(self):
        try:
            self.reporter.stop()
            self.collector.stop()
        except Exception:
            pass
        time.sleep(0.25)
        try:
            self.root.destroy()
        except Exception:
            pass
        os._exit(0)

    def run(self):
        self.root.mainloop()


def main():
    if ctypes is not None:
        try:
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateMutexW.restype = wintypes.HANDLE
            k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
            h = k32.CreateMutexW(None, False, "HudMonitor_Mutex")
            if ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS
                return
            # 兼容旧版进程占用的互斥体，避免升级后同时跑两个悬浮窗
            k32.OpenMutexW.restype = wintypes.HANDLE
            k32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            old = k32.OpenMutexW(0x00100000, False, "WorkBuddyHUD_Mutex")
            if old:
                k32.CloseHandle(old)
                return
        except Exception:
            pass
    log("start (admin=%s)" % is_admin())
    Hud().run()


if __name__ == "__main__":
    main()
