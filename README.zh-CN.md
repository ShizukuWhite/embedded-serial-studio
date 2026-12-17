<div align="center">

<img src="docs/studio.svg" width="100%" alt="Embedded Serial Studio 串口调试工作台">

[![English](https://img.shields.io/badge/English-0969da?style=for-the-badge)](./README.md)
[![Windows x64](https://img.shields.io/badge/%E4%B8%8B%E8%BD%BD-Windows_x64-147d70?style=for-the-badge)](https://github.com/ShizukuWhite/embedded-serial-studio/releases/latest)
[![Release](https://img.shields.io/github/v/release/ShizukuWhite/embedded-serial-studio?style=for-the-badge&color=5865ad)](https://github.com/ShizukuWhite/embedded-serial-studio/releases)

[快速上手](#快速上手) · [协议帧解析](#协议帧解析) · [多串口监视](#多串口监视) · [实时绘图](#实时绘图) · [使用手册](docs/guide.zh-CN.md) · [开发与构建](#开发与构建)

</div>

**Embedded Serial Studio** 是面向 MCU、传感器和串口模块的桌面调试工具。你可以在同一条时间线上对照两个串口的收发记录，定位异常读数对应的字节，再把连续采样画成多通道曲线。

![协议帧页面选中 ADC_CH1，列表中第 5 帧校验失败，第 6、7 帧正常](docs/frames-zh.png)

*截图来自 v0.9.0 实际界面，使用模拟串口数据。第 5 帧校验失败，后续两帧成功解析。*

## 1.0.0 预览版 2

在监视器内按住 Ctrl 滚动鼠标滚轮可调整字号。按住顶部功能图标左右拖动，松手调整顺序。按 Esc 取消。退出时会保存布局，可在 **设置 → 恢复默认导航顺序** 中重置。

点击右上角齿轮或 **设置 → 偏好设置**（Ctrl+,），可以预览浅色、深色和跟随系统三种模式。默认跟随 Windows，取消可恢复原先的字体和主题。按 Ctrl+Shift+F 切换全屏。小窗口下可点击 ESS 标识旁的侧栏图标展开连接面板。

首次启动沿用 0.9 的配置，预览版独立保存到 `%USERPROFILE%\.embedded_serial_studio\settings-1.0-preview.json`。下方旧版章节的截图保留 0.9 界面。

![浅色监视器与模拟收发](docs/preview-light.png)
![深色监视器与模拟收发](docs/preview-dark.png)

## 0.9.7 规则编辑与显示设置

选中自动应答列表中的一行，即可在下方编辑匹配、响应、编码与时间参数。宽窗口下编辑区自动移到右侧。文本框按回车或移开焦点后生效。

在监视器点击 **监视器字体** 可更换默认的 12 磅 Consolas 字体。使用 **设置 → 恢复监视器默认字体** 可还原。

**Modbus RTU** 可直接选串口，与数据绘图和实时协议帧共用。标准寄存器读写在 Modbus 页配置。自定义二进制帧请从 **协议帧 → 编辑协议** 进入，修改后点击 **验证并应用**，再回到协议帧页点 **载入示例** 检查解析结果。

## 0.9.6 日志录制、导出与回放

1. 从 **日志 → 开始录制 JSONL** 选择新文件。录制从此刻开始，替代当前自动日志。点击 **停止录制** 或断开最后一个串口即可结束。再次连接时按日志设置自动记录。
2. 忘记提前录制时，可用 **日志 → 导出近期收发（全部串口）** 保存最近 10,000 条、最多 4 MiB 原始数据。导出包含所有端口的 RX 和 TX，不受监视器筛选影响。清空监视器也会清空近期缓存，已写入的文件保留。
3. **日志 → 导入并回放** 打开一个 JSONL 文件并自动播放。分卷时逐个打开。TXT 供阅读，回放请选 JSONL。

选择 **帮助 → 在 GitHub 上查看项目**，即可在浏览器中打开项目首页。

## 0.9.5 寄存器计算器

每个校验值和转换结果都可单独复制。输入超过 8 字节时，HEX、UTF-8、位串和 C 数组会展开为可分别滚动的多行视图。

![连续位视图，高亮选中 15 到 8 位，显示掩码和移位操作](docs/toolbox-zh.png)

1. 打开工具箱，选择 HEX 和 Little Endian，输入 `AD 42 A1 3F`。原始字节按输入顺序排列，寄存器按高位在左显示为 `0x3FA142AD`。
2. 从 15 拖到 8，选区值为 66，掩码为 `0x0000FF00`。输入 `0x55` 并按 Enter，结果为 `0x3FA155AD`。超出选区范围的值会被拒绝。
3. 单击翻转一位，方向键移动，Shift 加方向键扩选，按 0、1 或空格分别清零、置一、取反。Esc 恢复整字选择。
4. 左移、右移、循环左移和循环右移始终作用于整个字。普通移位补零，超出字宽的位会丢弃。支持 1 至 8 字节，按输入长度保留字宽。位操作后输入切换为 HEX，可用撤销和重做恢复。

这些计算仅在本机进行，不会修改设备寄存器。要通过串口读设备，参见 [Modbus RTU 示例](docs/guide.zh-CN.md#modbus-rtu)。

## 0.9.3 功能预览

[下载 0.9.3 Windows x64 预发布版](https://github.com/ShizukuWhite/embedded-serial-studio/releases/tag/v0.9.3) · [稳定版 0.9.0](https://github.com/ShizukuWhite/embedded-serial-studio/releases/tag/v0.9.0)

| 模块 | 无需设备即可试用 |
| --- | --- |
| 日志回放 | 在默认协议下点击「载入示例」，切换到回放页内的「数据绘图」查看 5 秒双通道数据。示例有 251 条记录，包含 5,001 帧。 |
| 工具箱 | 输入 `00 00 80 3F`，选择小端序查看 float32 数值 1.0。点击位复选框修改字节，也可复制 C 数组。 |
| Modbus RTU | 选择 03，点击「模拟读取」，默认返回两个寄存器 100 和 101。将完整报文粘贴到 RX，点击「解析 HEX」可离线检查 CRC 和字段。 |

回放逐行读取 ESS JSONL。监视器显示多串口 RX/TX，每条预览最多 128 字节。绘图和协议帧使用数据源所选端口的 RX。选择新的数据格式或端口后可回到开头重放。回放速度影响调度，波形时间轴仍由采样率决定。回放不会操作真实串口。

Modbus 主站使用当前选中的监听口和从 0 开始的地址。03、04 支持轮询，06、10 只允许确认后单次写入。多个值用空格或逗号分隔，支持十进制和 0x 前缀。离开页面、切换端口或断开连接会停止轮询。请避免同时在该端口运行周期发送或自动应答。响应时间包含软件排队，06 回显无法区分本地回环与设备回复。模拟读取只生成本地测试数据，未实现在线从站。尚未用真实 RS-485 设备验证。

## 快速上手

1. [下载 Windows x64 免安装包](https://github.com/ShizukuWhite/embedded-serial-studio/releases/latest)，完整解压后双击 **EmbeddedSerialStudio.exe**。请保留旁边的 `_internal` 文件夹，无需另装 Python。
2. 打开 **协议帧 → 载入示例**，程序会按当前协议生成并解析一帧数据。离线解析不会向串口发送数据。
3. 使用默认协议时，把下面两行一起粘贴到 HEX 输入框，点击 **解析 HEX**。如果已更改协议，可直接使用下方的[自定义帧示例](#协议帧解析)。

```text
AA 55 34 12 78 56
AA 55 35 12 78 56
```

选中最新一帧的 **CH1**，可以看到原始字节从 `34 12` 变为 `35 12`。按小端序解析，数值从 **4660 变为 4661**，CH2 保持 **22136**。

## 协议帧解析

首页截图使用一条自定义的 **12 字节传感器数据帧**。下图从偏移 0 开始，标出了每个字段的字节范围和解析结果。

![偏移 0–1 是帧头，2 是长度，3 是工作模式，4–7 是两路 ADC，8–9 是温度，10–11 是 CRC](docs/frame-map.svg)

在 **协议** 页将帧头设为 `AA 55`，字节序选 `Little`，长度字段选 `uint8`，长度含义选 `Payload`。校验算法选 `CRC16-MODBUS`，范围选 `Header + Length + Payload`。按下表依次添加字段，偏移均设为 0。

| 字段 | 类型 | 缩放 | 枚举 | 解析结果 |
| --- | --- | ---: | --- | --- |
| MODE | `uint8` | 1 | `1=运行,2=待机` | 运行 |
| ADC_CH1 | `uint16` | 1 | — | 1904 |
| ADC_CH2 | `uint16` | 1 | — | 2965 |
| TEMP °C | `int16` | 0.1 | — | 26.1 °C |

点击 **验证并应用**，再到 **协议帧** 页粘贴以下三帧，点击 **解析 HEX**，即可复现截图中第 5 至 7 帧的内容。

```text
AA 55 07 01 5E 07 9B 0B 03 01 E2 B8
AA 55 07 01 67 07 98 0B 04 01 E4 A5
AA 55 07 01 70 07 95 0B 05 01 E4 BE
```

第一帧故意保留了一处 CRC 错误。选中最后一帧的 **ADC_CH1**，对应的 `70 07` 会高亮。温度字段的 `05 01` 按小端序得到 261，乘以 0.1 得到 26.1 ℃。末尾 `E4 BE` 对应校验值 `0xBEE4`。

> **协议支持范围**　解析器按用户定义的字段布局工作。`CRC16-MODBUS` 仅指定校验算法，当前版本不会自动解释 Modbus RTU 的设备地址、功能码和寄存器。

连接设备后勾选 **实时接收**，保持 **协议帧** 页面可见。点击历史帧可暂停列表跟随，勾选 **跟随最新** 恢复。历史记录最多保留 128 帧，数据预算为 2 MiB，单帧超出预算时保留该帧。

## 多串口监视

为每台设备添加监听口，分别设置波特率和串口参数并打开端口。接收源选择 **全部串口** 后，可按时间戳对照各端口的 RX 和 TX。发送前请单独确认目标串口。

![COM4 和 COM7 的模拟收发记录，包含 AT 指令、传感器读数和高亮的 OK](docs/monitor-zh.png)

| 调试任务 | 操作方法 |
| --- | --- |
| 检查二进制数据 | 在 HEX、HEX + ASCII、二进制、十进制和文本间切换。勾选 HEX 发送后不附加行尾。 |
| 重复发送指令 | 在多条发送中保存常用命令，绑定 F1–F12。周期发送最小间隔为 10 ms。 |
| 操作设备命令行 | 终端支持 ANSI 和本地回显。Ctrl+C 有选区时复制，无选区时发送 ETX。 |
| 模拟 AT 设备 | 在自动应答中选择 CRLF 分帧，完全匹配 `AT`，回复填 `OK\r\n`。连续应答可将冷却设为 0，仍受全局限速约束。 |
| 停止排队发送 | 选择 **串口 → 取消待发送数据**，停止周期发送，清除当前目标的排队数据和未到期应答。已交给驱动的数据无法撤回。 |

## 实时绘图

选择 **数据绘图 → 键值对**，让设备每次采样发送一行以换行符结尾的数据，例如 `Input=0.84,Filtered=0.43,Gate=0.16`。下图展示了 1,200 组模拟采样，软件设定的采样率为 1 kHz。

![蓝色输入信号、红色滤波信号和绿色门控信号，右侧显示各通道统计值](docs/plot-zh.png)

绘图还支持单行数值、CSV、数字 0/1 数据流和已应用的自定义二进制协议，可导出 CSV。时间轴由采样序号和设定采样率换算。测量引脚电平或实际串口时序时，请使用示波器或逻辑分析仪。

## 数据流与日志

每个串口由独立工作线程负责收发。原始字节可直接进入协议帧解析和自动应答，监视器、终端、绘图和日志则按批次处理。

```mermaid
flowchart LR
    A["串口工作线程"] --> B["RX · bytes"]
    B --> C["协议帧解析"]
    B --> D["自动应答"]
    D --> E["发送队列"] --> A
    B --> F["消息批次"]
    F --> G["监视器 · 终端 · 绘图"]
    F --> H["异步日志"] --> I["TXT / JSONL"]
```

- **保留原始数据**　通过 **日志 → 日志设置** 选择 TXT 或 JSONL。JSONL 将原始字节保存在 `raw_hex`，同时记录端口、方向和时间戳。默认每 100 MiB 分卷，清理旧日志前需要手动确认。
- **检查过载提示**　每个串口的发送队列上限为 512 条或 1 MiB，任一条件先达到即限制入队。显示队列和日志写入队列各有上限，排查丢包时请分别检查界面跳过字节数和日志错误提示。
- **复用调试配置**　可将端口参数、常用命令、应答规则和协议布局保存为 Profile。0.9 首次运行读取旧版设置，后续独立保存至 `%USERPROFILE%\.embedded_serial_studio\settings-0.9.json`。对外分享前请检查配置和日志中的敏感数据。

更多操作见[中文使用手册](docs/guide.zh-CN.md)。

## 开发与构建

使用 Python 3.12 或更高版本，在仓库根目录打开 PowerShell。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

### 自动化测试与 Windows 打包

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests
python main.py --self-test
.\build.ps1
```

构建产物位于 `dist\v1.0.0-preview.2\EmbeddedSerialStudio\`。`--self-test` 使用临时配置启动窗口并解析一帧示例数据。

**[v0.9.0 验证记录](https://github.com/ShizukuWhite/embedded-serial-studio/releases/tag/v0.9.0)**　218 项自动化测试通过。按 921600 波特、8N1 等效速率模拟输入 10 秒，共 115,200 个 8 字节帧，协议帧页面全部解析，JSONL 回读的 921,600 字节与输入逐字节一致。模拟数据未经过 USB 转串口硬件，多设备实物热插拔和长时间吞吐仍待验证。

[二进制解析器](embedded_serial_studio/protocol/binary_parser.py) · [协议帧界面](embedded_serial_studio/ui/frame_inspector.py) · [自动应答引擎](embedded_serial_studio/response/auto_response_engine.py) · [版本回归测试](tests/test_release_090.py)
