# 第三方组件声明

本项目在 `bin/` 和 `lhm/` 中随附了以下开源项目的未修改二进制文件，它们的许可条款适用于这些组件本身。

## Intel PresentMon

- 文件：`bin/PresentMon.exe`
- 许可：MIT License（Copyright (C) 2017-2024 Intel Corporation）
- 项目：https://github.com/GameTechDev/PresentMon
- 许可全文：见 `licenses/PresentMon-LICENSE.txt`

## LibreHardwareMonitor

- 文件：`lhm/` 目录（LibreHardwareMonitor v0.9.3 的发布文件，含 `LibreHardwareMonitorLib.dll` 等）
- 许可：Mozilla Public License 2.0（MPL-2.0）
- 项目：https://github.com/LibreHardwareMonitor/LibreHardwareMonitor
- 对应源码：https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/tree/v0.9.3
- 许可全文：见 `licenses/MPL-2.0.txt`

`lhm/` 中同时包含 LibreHardwareMonitor 发布包自带的依赖库（如 HidSharp、Aga.Controls、OxyPlot、Newtonsoft.Json 等），其许可遵循各自项目的条款，详见 LibreHardwareMonitor 上游仓库及发布包。

## Python 依赖（不随仓库分发，由用户通过 pip 安装）

- psutil（BSD-3-Clause）
- pywin32（PSF License）
- pythonnet（MIT License）
- Pillow（HPND License，仅调试截图功能使用）

以上第三方组件的许可不影响本项目自身代码的 MIT 许可。
