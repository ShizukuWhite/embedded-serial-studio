"""Runtime English/Chinese translation without changing business values."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractButton, QComboBox, QDialog, QDockWidget, QGroupBox, QLabel, QLineEdit,
    QMenu, QTableWidget, QWidget,
)


ZH = {
    "Data source": "数据源", "View controls": "视图控制", "Display": "显示方式", "Sample rate": "采样率",
    "X axis": "X 轴", "Auto Y": "Y 轴自动范围", "Follow latest": "跟随最新数据", "Show zero": "显示零基线",
    "Stack digital channels": "错开数字通道", "Y minimum": "Y 轴最小值", "Y maximum": "Y 轴最大值",
    "Fit Waveform": "定位波形", "Waiting for serial data…": "正在等待串口数据…", "Sampling is stopped.": "采样已停止。",
    "Received {bytes:,} bytes, but the parser produced no samples. Check the parser and line ending.": "已收到 {bytes:,} 字节，但解析器尚未产生采样点。请检查解析器和换行符。",
    "Receiving normally.": "数据接收与解析正常。",
    "Parser: {parser}   |   RX {bytes:,} B   |   Samples {samples:,}": "解析器：{parser}   |   接收 {bytes:,} B   |   采样 {samples:,}",
    "Value": "数值", "Digital level": "数字电平",
    "&File": "文件(&F)", "&Serial": "串口(&S)", "&Settings": "设置(&T)", "Language": "语言", "English": "英语",
    "Save Profile…": "保存配置方案…", "Load Profile…": "加载配置方案…", "Select Log File…": "选择日志文件…", "Exit": "退出",
    "Text Log (*.txt)": "文本日志 (*.txt)", "Raw Bytes JSON Lines (*.jsonl)": "原始字节 JSON Lines (*.jsonl)",
    "Logging": "日志",
    "Logging queue full: rejected {messages} records / {bytes} bytes.": "日志队列已满：拒收 {messages} 条记录 / {bytes} 字节。",
    "Could not open log: {error}": "无法打开日志：{error}",
    "Log write failed: {error}": "日志写入失败：{error}",
    "Log shutdown timed out: {error}": "日志关闭超时：{error}",
    "Could not finish writing log: {error}": "未能完成日志写入：{error}",
    "Could not decode {direction} data as {encoding}; raw bytes were preserved.": "无法按 {encoding} 解码{direction} 数据；原始字节已保留。",
    "Monitor display backlog: dropped {messages} records / {bytes} bytes; logging and counters are preserved.": "监视器显示积压：已丢弃 {messages} 条记录 / {bytes} 字节；日志和计数不受影响。",
    "Terminal display backlog: discarded {chars} characters; terminal state was resynchronized.": "终端显示积压：已丢弃 {chars} 个字符，并重新同步终端状态。",
    "Terminal line limit: discarded {chars:,} older display characters; received data and logs are unaffected.": "终端超长行已裁剪较早的 {chars:,} 个显示字符；原始接收数据和日志不受影响。",
    "Oscilloscope processing backlog: skipped {bytes} bytes; monitor and logging are preserved.": "数据绘图解析积压：已跳过 {bytes} 字节；监视器和日志数据仍保留。",
    "Clear visible monitor content and queued monitor display data; saved file logs are preserved.": "清空监视器可见内容和待显示记录；已保存的文件日志保留。",
    "Port A": "串口 A", "Port B": "串口 B", "Port {number}": "串口 {number}",
    "+ Add Port": "+ 添加串口",
    "No serial listeners yet. Add a port to begin.": "尚未添加监听串口。点击“添加串口”开始。",
    "No serial listeners": "没有监听串口", "Add a listener before sending.": "请先添加监听串口，再发送数据。",
    "{connected}/{total} listeners connected": "已连接 {connected}/{total} 个监听口",
    "Close the port and stop auto reconnect before removing this listener.": "请先关闭串口并停止自动重连，再移除此监听口。",
    "Close the port before removing this listener.": "请先关闭串口，再移除此监听口。",
    "The listener is still stopping; try removing it again shortly.": "监听口仍在停止中，请稍后再尝试移除。",
    "Input": "输入源", "Send to": "发送到", "Receive from": "接收源", "All ports": "全部串口",
    "Timed send stopped because the port changed.": "串口已切换，周期发送已停止。",
    "Older port display history was removed from memory; file logs are unaffected.": "较早串口的显示历史已从内存移除；文件日志不受影响。",
    "Not selected": "未选择", "{name} — {port}": "{name} — {port}",
    "{port} @ {baud}": "{port} @ {baud}", "{name}: {status}": "{name}：{status}",
    "Port {port} is already open in {name}.": "端口 {port} 已在{name}中打开。",
    "{name} is not connected.": "{name}尚未连接。",
    "Skipped queued display data from {port}; file logging is preserved.": "已跳过 {port} 的待显示数据；文件日志仍保留。",
    "Open / Close": "打开 / 关闭", "Clear Monitor": "清空监视器", "Find": "查找", "Multi Send F{number}": "多条发送 F{number}",
    "Monitor": "监视器", "Terminal": "终端", "Multi Send": "多条发送", "Auto Response": "自动应答", "Oscilloscope": "示波器", "Data Plot": "数据绘图", "Protocol": "协议",
    "Data format": "数据格式", "Advanced settings": "高级设置",
    "ASCII Line": "单行数值", "CSV": "CSV 多通道", "Key=Value": "键值对",
    "Digital 0/1": "数字 0/1", "Binary Custom": "自定义二进制", "Analog": "模拟", "Digital": "数字",
    "Time axis is estimated from sample rate, not arrival time. This is not an electrical oscilloscope.": "时间轴按采样率估算，并非实际到达时间；本功能不能测量引脚电压波形。",
    "Choose a data format matching the bytes sent by the MCU.": "请选择与 MCU 发送数据一致的格式。",
    "Used only to convert sample number to the time axis.": "仅用于将采样序号换算为时间轴。",
    "Example: 12.3 followed by a newline (one value per line).": "示例：发送 12.3 后换行，每行一个数值。",
    "Example: 12.3,45.6 followed by a newline (one row per sample).": "示例：发送 12.3,45.6 后换行，每行一组采样。",
    "Example: CH1=12.3,CH2=45.6 followed by a newline.": "示例：发送 CH1=12.3,CH2=45.6 后换行。",
    "Example: 0 1 1 0, or raw bytes 00 01 01 00.": "示例：发送文本 0 1 1 0，或原始字节 00 01 01 00。",
    "Configure and apply a frame in Protocol before plotting binary data.": "请先在“协议”页面配置并应用帧格式，再绘制二进制数据。",
    "Connection": "连接", "Disconnected": "未连接", "Serial Configuration": "串口配置",
    "Port": "端口", "Baud rate": "波特率", "Data bits": "数据位", "Stop bits": "停止位", "Parity": "校验位", "Flow control": "流控",
    "No ports detected": "未检测到串口", "Select an available port": "请选择可用串口",
    "Select a serial port.": "请先选择可用串口。",
    "None": "无", "Odd": "奇校验", "Even": "偶校验", "Mark": "标记", "Space": "空格",
    "RTS/CTS": "RTS/CTS 硬件流控", "XON/XOFF": "XON/XOFF 软件流控",
    "Refresh": "刷新", "Open Port": "打开串口", "Close Port": "关闭串口", "Clear Counters": "清零计数", "Auto Reconnect": "自动重连",
    "Timestamp": "时间戳", "Auto Scroll": "自动滚动", "Pause Display": "暂停显示", "Clear": "清空", "View": "视图", "Errors": "错误策略",
    "Include filter": "包含过滤", "Hide filter": "排除过滤", "Highlight words": "高亮关键词", "Enter text or hexadecimal bytes…": "输入文本或十六进制字节…",
    "HEX Send": "HEX 发送", "Send  Ctrl+Enter": "发送  Ctrl+Enter", "Timed Send": "周期发送",
    "Raw HEX bytes; line ending ignored": "原始 HEX 字节；忽略行尾设置",
    "Find Next": "查找下一个", "Case sensitive": "区分大小写", "Regex": "正则表达式",
    "ANSI": "ANSI", "Off": "关", "On": "开", "Auto": "自动",
    "Add Command": "添加命令", "Remove Selected": "删除选中", "Send": "发送",
    "Name": "名称", "Content": "内容", "Ending": "行尾", "Shortcut": "快捷键",
    "Enable Auto Response": "启用自动应答", "Maximum": "最大速率", "Add Rule": "添加规则", "Validate Rules": "验证规则", "Reset Counts": "重置计数",
    "Response engine": "应答引擎", "Rate limit": "速率限制", "requests/s": "次/秒", "Echo guard": "回显保护", "Rules": "应答规则",
    "ON": "启用", "Type": "类型", "Match": "匹配内容", "Response": "响应", "Format": "格式", "Delay": "延时", "Encoding": "编码", "Cooldown": "冷却", "Count": "次数", "Status": "状态",
    "Disabled": "已禁用", "Running": "运行中", "Ready": "就绪", "Triggered": "已触发",
    "Start": "开始", "Pause Plot": "暂停绘图", "Auto Scale": "自动缩放", "Parser": "解析器", "Rate": "采样率", "Window (s)": "窗口（秒）", "Channels": "通道", "Export CSV…": "导出 CSV…",
    "Enabled": "启用", "No samples": "暂无采样", "Time": "时间", "Sample": "采样点",
    "Frame": "帧配置", "Header (HEX)": "帧头（HEX）", "Byte order": "字节序", "Length field": "长度字段", "Length includes": "长度含义", "Checksum": "校验算法", "Checksum scope": "校验范围", "Maximum payload": "最大载荷",
    "Add Field": "添加字段", "Validate & Apply": "验证并应用", "Scale": "缩放", "Offset": "偏移", "Not applied": "尚未应用",
    "Save profile": "保存配置方案", "Load profile": "加载配置方案", "Select log file": "选择日志文件", "Export samples": "导出采样数据", "Settings": "设置",
    "Connected — {port} @ {baud}  {frame}": "已连接 — {port} @ {baud}  {frame}",
    "Reconnect in {seconds:g} s — {port}": "将在 {seconds:g} 秒后重连 — {port}",
    "Reconnecting — {port}": "正在自动重连 — {port}",
    "RX: {rx:,} B  TX: {tx:,} B": "接收: {rx:,} B  发送: {tx:,} B",
    "RX Rate: {rx}  TX Rate: {tx}": "接收速率: {rx}  发送速率: {tx}",
    "RX: {bytes:,} B / {packets:,} packets": "接收: {bytes:,} B / {packets:,} 包",
    "TX: {bytes:,} B / {packets:,} packets": "发送: {bytes:,} B / {packets:,} 包",
    "Now {current:.6g}  Min {minimum:.6g}\nMax {maximum:.6g}  Avg {average:.6g}": "当前 {current:.6g}  最小 {minimum:.6g}\n最大 {maximum:.6g}  平均 {average:.6g}",
    "Valid — payload {size} bytes": "有效 — 载荷 {size} 字节",
    "Frames {frames}  CRC errors {crc}  Malformed {malformed}  Discarded {discarded} B": "帧 {frames}  CRC 错误 {crc}  畸形 {malformed}  丢弃 {discarded} B",
}


ZH.update({
    "Header":"帧头","Length":"长度","No RX source":"未选择串口","Offline HEX":"离线解析",
    "Frames":"协议帧","Live RX":"实时接收","Compare previous":"对比上一帧","Example":"载入示例",
    "Follow latest":"跟随最新","Decode HEX":"解析 HEX","Copy HEX":"复制 HEX","Time":"时间",
    "Bytes":"字节","Field":"字段","Offset":"偏移","Value":"数值","Clear":"清空",
    "Paste RX bytes (HEX)":"粘贴接收数据（HEX），可连续输入多帧",
    "Frames {n}   Errors {e}   Discarded {d} B   Skipped {s} B":"帧数 {n}   异常 {e}   丢弃 {d} B   跳过 {s} B",
    "Waiting for a complete frame":"等待完整帧","Received / expected":"接收值 / 计算值",
    "Length error":"长度错误","Checksum error":"校验失败","Invalid HEX":"HEX 格式错误",
    "Labels (0=Off,1=On)":"枚举 (0=关,1=开)","Too many delayed replies":"延迟应答队列已满",
    "Framing":"应答分帧","Raw":"原始数据块","Markers":"帧头帧尾","Idle":"空闲间隔","Fixed":"固定长度",
    "Tail (HEX)":"帧尾 (HEX)","Cancel queued TX":"取消待发送数据","Low disk space":"磁盘空间不足",
    "Pending TX cancelled":"已取消待发送数据","TX full, send rejected":"发送队列已满，本次发送被拒绝",
    "Open log folder":"打开日志目录","Log settings":"日志设置","Group by date":"按日期建目录",
    "Next log file":"分卷大小（下次生效）","Automatic logs":"自动日志","Unlimited":"不分卷",
    "Keep days":"保留天数（手动清理）","Review old logs…":"查看待清理日志…",
    "Permanently delete {count} old session logs?":"永久删除 {count} 个过期会话日志？",
    "No expired logs":"没有过期日志"
})


ZH.update({"Replay":"日志回放","Open JSONL":"打开 JSONL","Play":"播放","Pause":"暂停","Rewind":"回到开头","Paused":"已暂停","Playing":"播放中","Finished":"已完成","Invalid record":"记录错误","Offline only":"仅离线回放"})

ZH.update({"Toolbox":"工具箱","Copy C array":"复制 C 数组","Copy Bits":"复制位串"})

ZH.update({"Unit ID":"站号","Address":"地址","Write values":"写入值","Timeout (ms)":"超时 (ms)","Interval (ms)":"间隔 (ms)","Send once":"单次发送","Poll reads":"轮询读取","Reset stats":"清除统计","Simulate read":"模拟读取","Stop":"停止","Preview":"预览","Check port and request":"请检查端口和请求","Write registers?":"确认写入寄存器？","Waiting for response":"等待响应","Send rejected":"发送被拒绝","Stopped":"已停止","Timeout":"超时","Select 03 or 04":"请选择 03 或 04","Address / +i":"地址 / 相对序号"})

ZH.update({"All bits":"全部位","Set 0":"置零","Set 1":"置一","Invert":"取反",
"Undo":"撤销","Redo":"重做","Word shift":"整字移位","<<  SHL":"<< 左移","SHR  >>":"右移 >>",
"ROL":"循环左移","ROR":"循环右移",
"Click to flip · Drag to select · 0 / 1 to set · Space to invert · Esc for all":
"单击翻转  ·  拖动选择位段  ·  方向键移动  ·  Shift 扩选  ·  0 / 1 赋值  ·  空格取反  ·  Esc 全选"})

ZH.update({"Apply value":"赋值","Copy mask":"复制掩码"})

ZH.update({
    "View project on GitHub": "在 GitHub 上查看项目",
    "&Help": "帮助(&H)", "&Logs": "日志(&L)", "Record JSONL…": "开始录制 JSONL…",
    "Stop logging": "停止录制", "Export recent RX/TX (all ports)…": "导出近期收发（全部串口）…",
    "Import and replay…": "导入并回放…", "Choose a new .jsonl file": "请选择新的 .jsonl 文件名",
    "Recording to {path}": "正在录制到 {path}", "Log saved to {path}": "日志已保存到 {path}",
    "No recent RX/TX data": "暂无可导出的收发数据", "Use .jsonl or .txt": "请使用 .jsonl 或 .txt 后缀",
    "Choose a new file name": "请选择其它文件名",
    "Export all ports · {count} records": "导出全部串口 · 最近 {count} 条收发记录",
    "Exported {count} records to {path}": "已导出 {count} 条记录到 {path}",
})

ZH.update({
    "Add a serial port first": "请先添加串口", "New Rule": "新规则",
    "Match pattern cannot be empty.": "请填写匹配内容",
    "Monitor font…": "监视器字体…", "Reset monitor font": "恢复监视器默认字体",
    "Exact": "完全匹配", "Contains": "包含", "Prefix": "开头匹配", "Suffix": "结尾匹配",
    "Regex": "正则表达式", "HEX Pattern": "HEX 匹配", "Text": "文本",
    "Add a rule to set the incoming pattern and reply.": "点击「添加规则」，设置收到什么内容时自动回复。",
    "Edit protocol": "编辑协议", "Little": "小端", "Big": "大端", "None": "无",
    "Frames follow the binary layout applied in Protocol. Use Validate & Apply after edits. Live RX shares the Data Plot port. Try Example or paste HEX offline.":
        "按「协议」页已应用的自定义二进制格式解析。修改后请点「验证并应用」。实时接收与「数据绘图」共用串口。离线可载入示例或粘贴 HEX。",
    "Replay decodes RX on the selected port using the layout applied in Protocol.": "按「协议」页已应用的格式解析回放中所选串口的接收数据。",
    "Header {header}  ·  {order}  ·  Length {length}  ·  {count} fields ({size} B)  ·  Checksum {check}":
        "帧头 {header}  ·  {order}  ·  长度字段 {length}  ·  {count} 个字段（{size} 字节）  ·  校验 {check}",
    "Select a port and function, then enter the zero-based address from the device manual. TX includes CRC. Try Simulate read without a device.":
        "选择串口、站号和功能码，按设备手册填写从 0 开始的寄存器地址。TX 自动生成并附带 CRC。未连接设备时可先试「模拟读取」。",
    "Port": "串口", "Function": "功能码", "Registers": "寄存器数量",
    "03 · Read holding": "03 · 读保持寄存器", "04 · Read input": "04 · 读输入寄存器",
    "06 · Write single": "06 · 写单个寄存器", "10 · Write multiple": "10 · 写多个寄存器",
    "Read holding registers. Start with address 0 and 2 registers.": "读保持寄存器。可先用地址 0、数量 2 模拟读取，查看两个 16 位寄存器的值。",
    "Read input registers. Set the number of 16-bit registers.": "读输入寄存器。数量表示要读取多少个 16 位寄存器。",
    "Enter one value, e.g. 123 or 0x7B. Sending requires confirmation.": "写单个寄存器。输入一个值，例如 123 或 0x7B。发送前需要确认。",
    "Separate values with spaces, e.g. 123 0x7B. The count follows the values.": "写多个寄存器。用空格分隔多个值，例如 123 0x7B。数量按输入自动计算。",
})

ZH.update({
    "Reset navigation order":"恢复默认导航顺序",
    "Preferences":"偏好设置", "Appearance":"外观与显示", "Light":"浅色", "Dark":"深色",
    "System":"跟随系统", "Save changes":"保存更改", "Reset font":"重置字体", "Cancel":"取消",
    "Full screen (Ctrl+Shift+F)":"全屏切换 (Ctrl+Shift+F)",
    "Enter text or hexadecimal bytes…":"输入文本或十六进制数据…"
})

class Translator(QObject):
    language_changed = Signal(str)

    def __init__(self, language: str = "en") -> None:
        super().__init__(); self.language = language if language in ("en", "zh_CN") else "en"

    def set_language(self, language: str) -> None:
        language = language if language in ("en", "zh_CN") else "en"
        if language != self.language:
            self.language = language; self.language_changed.emit(language)

    def text(self, source: str, **values) -> str:
        template = ZH.get(source, source) if self.language == "zh_CN" else source
        return template.format(**values) if values else template

    def apply(self, root: QObject) -> None:
        objects = [root, *root.findChildren(QObject)]
        for obj in objects:
            if isinstance(obj, QMenu): self._property(obj, "title", obj.title, obj.setTitle)
            elif isinstance(obj, QAction): self._property(obj, "text", obj.text, obj.setText)
            elif isinstance(obj, QAbstractButton): self._property(obj, "text", obj.text, obj.setText)
            elif isinstance(obj, (QLabel,)): self._property(obj, "text", obj.text, obj.setText)
            elif isinstance(obj, QGroupBox): self._property(obj, "title", obj.title, obj.setTitle)
            if isinstance(obj, QComboBox) and obj.property("i18n_items"):
                for index in range(obj.count()):
                    source = obj.itemData(index)
                    if source is not None:
                        obj.setItemText(index, self.text(str(source)))
            if isinstance(obj, QLineEdit): self._property(obj, "placeholder", obj.placeholderText, obj.setPlaceholderText)
            if isinstance(obj, (QDialog, QDockWidget)):
                self._property(obj, "window_title", obj.windowTitle, obj.setWindowTitle)
            if isinstance(obj, QTableWidget):
                for column in range(obj.columnCount()):
                    item = obj.horizontalHeaderItem(column)
                    if item is not None:
                        key = f"i18n_header_{column}"; source = obj.property(key)
                        if source is None: source = item.text(); obj.setProperty(key, source)
                        item.setText(self.text(str(source)))

    def _property(self, obj: QObject, key: str, getter, setter) -> None:
        property_name = f"i18n_{key}"; source = obj.property(property_name)
        if source is None:
            source = getter()
            if not source: return
            obj.setProperty(property_name, source)
        setter(self.text(str(source)))
