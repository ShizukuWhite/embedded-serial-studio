[![English](https://img.shields.io/badge/English-0969da?style=for-the-badge)](./README.md)

[下载 Windows x64 免安装版](https://github.com/ShizukuWhite/embedded-serial-studio/releases/latest)

# Embedded Serial Studio 0.9.0

## 0.9.0 快速上手

Windows x64 免安装版请保留整个 EmbeddedSerialStudio 文件夹，双击 EmbeddedSerialStudio.exe。首次运行读取旧版 settings.json，之后独立保存到 %USERPROFILE%\.embedded_serial_studio\settings-0.9.json。旧程序和旧设置可继续使用。建议分别运行，避免两个程序同时打开同一个 COM 口。

### 先试试协议帧

1. 打开「协议帧」，点击「载入示例」。按当前协议自动生成一帧，进入离线模式，不向串口发送任何字节。
2. 在默认协议下，粘贴下面两帧并点击「解析 HEX」。最新一帧的 CH1 为 4661，前一帧为 4660，CH2 均为 22136。点击 CH1 可查看对应的 35 12 和逐字节二进制。

```text
AA 55 34 12 78 56
AA 55 35 12 78 56
```

3. 在「协议」配置帧头、字节序、长度、校验和字段。枚举列可填 0=关闭,1=开启，按原始整数匹配。点击「验证并应用」后，绘图与协议帧共用这份配置。校验行依次显示接收值和计算值。错误帧可检查，但不进入有效采样。长度必须与配置的字段总宽度相符。
4. 选择左侧串口，勾选「实时接收」回到在线模式。只有协议帧页可见时才解析实时数据，切换来源或协议会清除帧列表。离线切回实时也会清空列表。点击历史帧可暂停列表跟随，再勾选「跟随最新」恢复。黄色标识相对前一帧的变化，蓝色标识所选字段，红色表示异常。
5. 列表最多保留 128 帧，预览队列上限 2 MiB。高负载时留意跳过字节数。时间是软件处理帧的时间。需要完整追溯时建议使用 JSONL 日志。

### 自动应答

旧配置默认按原始数据块匹配。AT 指令建议选择 CRLF 分帧，匹配类型选 Exact，匹配内容填 AT，回复填 OK\r\n。若希望每条连续命令都回复，设冷却为 0 ms，并检查全局限速。不要在同一串口上同时开启互相触发的自动回复。

- CR、LF、CRLF 模式保留原始分隔符，文本精确匹配会忽略结尾换行。
- 固定长度按字节计。帧头帧尾模式使用 HEX，匹配数据含头尾。遇到首个帧尾即结束，不处理转义。
- 空闲间隔按软件接收回调计时，不代表硬件总线的精确空闲时间。行、标记及空闲模式单帧上限 64 KiB。
- 冷却和回显记录按监听口隔离，总限速共享。修改规则、关闭应答、断开或重连会撤销未到期的延迟应答。

### 发送与日志

每个端口最多排队 512 条、合计 1 MiB，任一上限达到后拒绝超出的请求并提示。状态栏 TX Q 显示各端口尚未取出的总字节数。「串口 → 取消待发送数据」针对当前发送目标，停止周期发送、清除排队数据和未到期应答，无法撤回已交给驱动的数据。

「文件 → 日志设置」可选 50、100、250 MiB 分卷或不分卷，默认 100 MiB。新文件按完整记录分割，单条超大记录可超过分卷大小。原文件已存在时追加，后续分卷跳过已有编号。自动日志支持按日期归档、TXT 或 JSONL。保留天数仅用于手动筛选，点击查看待清理日志并确认后才会删除。程序不会定时清理文件。

状态栏 LOG 显示当前分卷大小，悬停可看路径。有日志写入时，若检测到磁盘剩余空间不足 512 MiB 会显示提醒。可从文件菜单直接打开日志目录。

### 验证范围

自动化测试使用模拟串口和离线数据，尚未验证多设备实物拔插与 24–72 小时连续运行。源码可用 python -m unittest discover -s tests 运行测试。Windows 版可加 --self-test 检查窗口与默认示例解析，成功退出码为 0。



Embedded Serial Studio (ESS) 是面向 MCU、模块、传感器及现场调试工作的原生 Qt 桌面串口工作站。本仓库当前已完成 Phase 1–5：核心数据源始终是原始 `bytes`，文本解码只发生在消费层。

![协议帧离线解析示例](docs/frame-inspector.png)

## Features

- 自动扫描 COM 口并显示设备描述，支持手动刷新
- 波特率（含任意自定义值）、5–8 数据位、1/1.5/2 停止位、完整奇偶校验和流控
- 独立串口 Worker 线程，安全处理打开、关闭、读取、发送和设备意外断开
- Text、HEX、HEX + ASCII、Decimal、Binary 接收显示
- ASCII、UTF-8、UTF-16 LE/BE、GBK、GB2312、GB18030、Big5、Latin-1
- 文本和 HEX 发送，No Ending / CR / LF / CRLF
- 毫秒时间戳、RX/TX 字节及包计数、自动滚动、暂停显示
- 监视器与终端采用批次渲染、2,000,000 字符历史上限和有界待显示队列；隐藏页暂停绘制，减轻长时间高吞吐接收造成的卡顿
- 显示队列过载时只丢弃最旧的界面记录并提示用户；原始日志、串口收发计数和自动应答不受显示限流影响
- 数据绘图按小块异步解析串口数据，8 MiB 解析队列有界；超载会提示跳过的绘图字节，不阻塞监视器和原始日志
- 自动通信日志、JSON 设置、Profile 保存/加载、窗口布局恢复
- USB 串口热插拔监测、拔出安全关闭和可选自动重连
- 自动重连以固定 1 秒间隔重试，并区分用户手动关闭
- 状态栏实时显示 RX/TX bytes、packets 及平滑 RX/TX Rate
- Settings → Language 可在 English 与简体中文之间即时切换
- 语言设置随全局配置和 Profile 保存，重启后自动恢复
- 专业深色仪器风格，使用中文友好字体栈和内置矢量控件图标，不依赖系统区域的箭头字形
- 10 ms 起的周期发送，关闭串口后自动停止
- Shell 风格发送历史，上下方向键浏览并恢复未发送草稿
- 动态 Multi Send 命令表，名称、内容、Text/HEX、行尾和 F1–F12 快捷键
- ANSI/VT100 增量解析终端，ANSI 颜色、粗体、清屏/清行及基础光标控制
- 终端直接按键发送：Enter、Backspace、Ctrl+C/ Ctrl+Shift+C、Ctrl+Z、方向键；Ctrl+C 在有选区时复制，无选区时发送 ETX；Ctrl+V 将剪贴板文本粘贴发送
- Local Echo Off / On / Auto；Auto 可抑制设备返回的对应回显
- Ctrl+F 普通/正则搜索、区分大小写、包含/排除过滤和可配置高亮词
- 明确的错误信息；关闭应用时可控退出串口线程

## Installation

需要 Python 3.12+。PySide6 对最新 Python 版本的支持可能滞后，生产环境推荐 Python 3.12 或 3.13。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Run

```powershell
python main.py
```

## Serial Usage

在左侧选择端口及参数，点击 **Open Port**。设备拔出或 I/O 失败会自动关闭句柄并在监视器显示错误。`Ctrl+O` 开关串口，`Ctrl+L` 清空监视器，`Ctrl+S` 选择日志文件。

端口下拉框只列出系统当前检测到的设备；没有设备时显示“未检测到串口”。之前的配置和自动重连目标单独保存，设备再次出现后可恢复选择；其他设备出现时不会自动替换原来的目标。

启用 Auto Reconnect 后，意外断开会每隔 1 秒尝试重连，不会锁定串口配置；关闭自动重连、手动关闭串口或移除监听口可停止重试。旧串口句柄暂时无法关闭时会先重试释放，成功后才重连。等待时修改配置后，点击 Open Port 会使用新配置；若原配置先重连成功，界面会恢复显示实际连接配置。

## Monitor and Sending

切换左侧监听口时，监视器接收源、发送目标及终端、数据绘图输入源同步切换；右侧选择具体来源或发送目标也会同步左侧。监视器的“接收源”还可选“全部串口”合并显示。端口重连不会改变用户的选择，切换发送目标时会停止周期发送，避免误发。

为控制内存，监视器最多保留最近 8 个来源已显示的历史；超过时会提示并移除最旧来源的显示历史。未选中期间的数据不会补入该来源的显示历史；启用文件日志时，所有串口的数据仍写入日志。切换时尚未显示的队列只从界面丢弃，文件日志不受影响。

顶部选择显示模式、时间戳、自动滚动或暂停显示。向上滚动查看历史时 Auto Scroll 会自动关闭，回到最底部时自动开启；也可以直接点击复选框控制。暂停只停止 GUI 消费，串口接收、日志和计数仍继续；显示待处理队列有上限，超载时界面会提示并丢弃最旧的待显示内容，避免内存和绘制工作无限累积。在底部输入文本，选择行尾后用 `Ctrl+Enter` 发送；HEX Send 接受空格和换行，非法输入会明确提示。

发送原始二进制数据（例如 `00 FF`）时请勾选 HEX Send。启用后软件会自动切换 Monitor 到 HEX View，并禁用行尾选项，确保真正发送 `0x00 0xFF`，不会附加 CR/LF。若之后切回 Text View，NUL、非法 UTF-8 等二进制字节会安全显示为 `\\x00\\xFF`，不会再出现空白或替代字符乱码。操作系统拆成多个单字节回调的短时间相邻数据会仅在显示层合并，原始日志、计数和协议解析不受影响。

勾选 Timed Send 并设置 10 ms–3,600,000 ms 周期即可重复发送当前内容。关闭或断开串口会停止定时器。输入框使用上/下方向键浏览发送历史。

## Terminal Usage

Terminal 标签页支持 ANSI SGR 颜色与粗体、清屏/清行、基础光标移动，并提供独立 Auto Scroll 开关；向上滚动时自动关闭，回到底部时自动开启。单击终端后可直接输入；选中文字时 Ctrl+C 复制到系统剪贴板，未选中文字时 Ctrl+C 发送 ETX，Ctrl+Shift+C 始终发送 ETX；Ctrl+V 将剪贴板文本以 UTF-8 粘贴发送。Enter 模式可选 CR/LF/CRLF，Backspace、Ctrl+Z 和方向键会发送对应控制序列。Local Echo 的 Auto 模式先本地显示，再抑制设备返回的同内容回显。

## Multi Send

Multi Send 默认创建 16 条命令，可动态增加或删除。每条包含名称、内容、HEX 开关、行尾和快捷键；默认前 12 条绑定 F1–F12。表格行高按控件和字体尺寸设置，窄窗口使用横向滚动。所有发送入口共享同一个 payload 构建器。

## Search, Filter and Highlight

`Ctrl+F` 打开查找窗口，支持大小写敏感和正则。监视器第二行可设置包含过滤、排除过滤，以及以逗号分隔的高亮关键词。过滤只影响后续 GUI 显示，不影响底层接收、日志和统计。

## Auto Response Usage

Auto Response 标签页提供动态规则编辑器，支持 Exact、Contains、Prefix、Suffix、Regex 和 `AA 55 ?? FF` HEX wildcard。响应可选择 Text 或 HEX；Text 中的 `\\r`、`\\n`、`\\t` 会转换为控制字符。

每条规则具有独立的启用状态、延迟、编码、冷却时间和触发计数。全局安全策略包含每秒最大响应数（默认 20）以及 response echo guard：只有实际发送的自动响应 payload 才会进入近期回显抑制窗口。无效 Regex、HEX pattern、编码或空响应只会禁用相应规则，并在 Status 列显示原因。

速率限制和回显保护采用纯数字输入框，单位在输入框外独立显示，避免不同系统语言和字体回退造成单位乱码。引擎状态、规则操作与规则表格分区显示，复选框、下拉框和数字步进按钮统一使用应用内置 SVG 图标。

典型 AT 模拟规则：Match Type 选择 Exact，Match 输入 `AT`，Response 输入 `OK\\r\\n`，再勾选 Enable Auto Response。

## Data Plot Usage

数据绘图将串口数值流解析为实时曲线，支持单行单值、CSV 多通道、`CH1=123,CH2=456` 键值格式、自定义二进制帧，以及数字 0/1 数据流。主界面保留输入源、数据格式和常用按钮；采样率、坐标轴和范围等选项位于默认收起的高级设置。没有采样时，绘图区显示所选格式的发送示例。

时间轴由采样序号和用户指定的采样率估算，不是实际到达时间；本功能不能测量引脚电压，也不能替代硬件示波器或逻辑分析仪。

- Start 控制采样接收；Pause Plot 只暂停绘图，不停止解析或缓冲
- 33 ms 绘图定时器只在数据绘图页面显示时运行；解析分帧让出 UI 事件循环，数值帧按通道批量写入固定容量环形缓冲，Digital 0/1 使用向量化路径
- 曲线按当前绘图区像素预算降采样；数据或视图设置未变化时跳过重复绘制
- numpy 固定容量 RingBuffer 默认每通道最多保留 100,000 个点
- `Digital 0/1` Parser 会把原始 `0x00/0x01` 或字符 `0/1` 直接转换成 D0 阶梯波形；空格、逗号和换行可作为分隔符
- 支持 Sample/Time 横轴、采样率及 1/2/5/10/30/60 秒窗口；采样率仅用于把采样序号换算为时间
- 每个动态通道可以禁用、重命名，并显示 Current、Min、Max、Average
- 首个采样自动定位；Follow latest 只滚动 X 轴，Auto Y 始终把真实 0 点包含在视区
- Show zero 提供固定零基线；数字多通道可错开显示，避免曲线相互覆盖
- 如果收到串口字节但解析器没有产出采样，图中会直接提示检查 Parser 与换行符
- 支持手动 Y 范围、鼠标缩放/平移、Fit Waveform、Clear 和 Export CSV

快速验证数字输入：选择 `Digital 0/1`，MCU 连续发送原始字节 `00 01 01 00`，应看到 `0 → 1 → 1 → 0` 阶梯波形。若 MCU 发送文本 `0\r\n1\r\n`，同一解析器也可直接识别。

CSV 导出包含 Sample、Time 和所有通道列，可继续用于 Excel、MATLAB、Python 或 Origin。

## Binary Protocol Designer

Protocol 标签页可以配置自定义二进制帧，并通过数据绘图的 Binary Custom 解析器直接绘图：

- 任意非空 HEX 帧头
- `uint8/int8/uint16/int16/uint32/int32/float32/float64` 字段
- Little/Big Endian，每个字段独立名称、Scale 和 Offset
- 固定帧或 uint8/uint16 长度字段；长度可表示 Payload、Payload + Checksum 或 Whole Frame
- None、Sum8、XOR8、CRC16-MODBUS、CRC16-CCITT
- 校验范围可选择 Payload、Length + Payload 或 Header + Length + Payload
- 流式分块解析、噪声丢弃、CRC 错误后重新同步，并显示 Frames、CRC errors、Malformed 和 Discarded 计数

设计完成后点击 Validate & Apply，然后在数据绘图选择 Binary Custom。协议定义会随 Profile 保存。

## Encoding

Phase 1 的 RX/TX 编码已在配置模型中分离，默认 UTF-8 和 `replace`。中央 `EncodingManager` 负责全部转换，串口层从不解码。

## Logging

打开串口时默认在 `%USERPROFILE%\.embedded_serial_studio\logs` 自动创建日志。日志包含毫秒时间戳、方向和数据；File → Select Log File 可切换保存位置。

## Profiles

File → Save/Load Profile 使用版本化 JSON，可保存按需添加的多个串口监听项，以及编码、显示、日志、主题、发送、自动应答、解析器和波形设置；旧版固定 A/B 配置会在加载时迁移。

## Language

通过 Settings → Language 选择 English 或简体中文。切换会立即更新菜单、标签页、串口面板、监视器、Terminal、Multi Send、Auto Response、Data Plot、Protocol Designer 和状态栏，无需重启。业务配置值仍使用稳定的内部英文标识，因此切换语言不会改变串口参数、解析器或 Profile 兼容性。

## Project Architecture

```text
Serial Port -> SerialWorker(QThread) -> raw bytes -> MainWindow dispatcher
                                                     |-> Monitor renderer
                                                     |-> LogManager
                                                     |-> AutoResponseEngine -> delayed/safe TX
                                                     `-> future parser/plot consumers
```

```text
embedded_serial_studio/
  app/                 Qt bootstrap
  config/              settings and profiles
  encoding/            centralized codecs and HEX parser
  logging_service/     communication logs
  response/            matching rules and safety engine
  sending/             shared payloads, history and commands
  terminal/            incremental ANSI tokenizer
  protocol/            incremental ASCII/CSV/key-value parsers
                       and configurable binary frames/checksums
  plot/                numpy ring buffers and CSV export
  serial_comm/         config, worker and manager
  ui/                  composable Qt widgets
  models.py            shared immutable messages and counters
tests/                  standard-library unit tests
```

## Tests

核心测试不依赖真实串口：

```powershell
python -m unittest discover -s tests -v
python -m compileall -q embedded_serial_studio main.py
```

## Packaging

```powershell
python -m pip install -r requirements-dev.txt
.\build.ps1 -Clean
```

输出位于 `dist\v0.9.0\EmbeddedSerialStudio\EmbeddedSerialStudio.exe`。

当前 Windows x64 分发版本为 0.9.0，串口监听口可按需添加和移除，不再固定为 A/B；每个监听口独立保存波特率、流控和自动重连设置，来源编号稳定，旧版 A/B 配置会自动迁移。新增编号按当前最大编号顺延，删除末尾监听口后会按剩余编号继续；空配置与重复 COM 项会在加载时清理。多个串口的数据进入共享的有界接收与显示批次，系统端口列表由主界面统一扫描，减少监听口增加时的重复扫描；日志保留端口标识，数据绘图和 ANSI 终端的输入源与当前监听口联动，断线重连期间也保持选定数据源。并发监听数量由实际串口设备和系统资源决定。其余功能包括紧凑型专业深色界面、中英文字体优化、监视器与终端智能自动滚动、二进制安全显示、有界显示缓存及分帧渲染、分帧绘图解析、数字 0/1 向量化采样、应用图标、Windows 文件版本资源，以及所需的 Python、Qt、MSVC、numpy、pyqtgraph 和 pyserial 运行时，无需目标电脑预装 Python。终端超长行会限制显示缓冲并提示已裁剪的显示字符（不影响原始接收数据和日志）；监视器以小段增量追加并限制文本块长度，降低持续接收时的界面阻塞。清空监视器只丢弃尚未显示的视图缓存，待处理记录仍写入文件日志；断开串口时会结束该端口的旧显示队列和协议解析状态，避免重连后追赶过期数据。打包时会将 Qt 所需的 MSVC 运行库统一到公共 DLL 搜索目录，在导入 PySide6 前显式注册 PySide6 与 Shiboken 目录并预加载包内 QtCore，同时排除构建环境中与 Qt 符号版本不兼容的外部 ICU DLL。首次升级时会将旧版保存的超宽非最大化窗口一次性收窄到 1100 像素，此后继续记忆用户自行调整的窗口尺寸。

## Development Roadmap

- Phase 2：已完成——多条/周期发送、历史、ANSI Terminal、Local Echo、搜索、过滤、高亮
- Phase 3：已完成——自动应答规则、六种匹配、延时、冷却、限速、回显循环保护和计数
- Phase 4：已完成——pyqtgraph 示波器、ASCII/CSV/键值解析、多通道 RingBuffer、统计及 CSV 导出
- Phase 5：已完成——协议设计器、八种字段类型、大小端、长度、校验和、CRC 及流式重同步

原始五阶段路线现已全部实现。后续可继续扩展 CAN、USB CDC、TCP/UDP、BLE、Modbus 和脚本系统。

## 0.9.0 验证范围

当前版本已通过全量 218 项自动化测试，覆盖端口检测与配置恢复、多条发送布局、多监听口的添加/移除、来源切换与隔离、旧配置迁移，以及串口收发、缓存、固定间隔重连、模拟拔插后的句柄释放、数据绘图和安全关闭逻辑。真实多串口硬件拔插、并发收发及长时间压力测试仍需连接实际设备后验证。
