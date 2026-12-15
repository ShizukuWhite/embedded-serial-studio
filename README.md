[![简体中文](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-0969da?style=for-the-badge)](./README.zh-CN.md)

# Embedded Serial Studio

A desktop serial workstation for debugging microcontrollers, sensors, and modules. Monitor multiple ports, inspect custom binary frames, and plot live samples alongside an ANSI terminal. The interface supports English and Simplified Chinese.

[Download for Windows x64](https://github.com/ShizukuWhite/embedded-serial-studio/releases/latest) · [Version history](https://github.com/ShizukuWhite/embedded-serial-studio/releases) · [中文使用说明](./README.zh-CN.md)

![Inspecting sample ADC and temperature frames with a CRC error and changed fields](docs/frame-inspector.png)

## Try it without hardware

Extract the entire Windows archive and run **EmbeddedSerialStudio.exe**. Keep the `_internal` directory next to the executable. Python is bundled.

1. Open **Frames** and select **Example** to decode a generated frame offline. This sends no data to a device.
2. With the default protocol, paste the two frames below and click **Decode HEX**.
3. Select CH1. Its little-endian value changes from 4660 to 4661 while CH2 stays at 22136. The highlighted bytes and bit view show exactly what changed.

```text
AA 55 34 12 78 56
AA 55 35 12 78 56
```

Use **Protocol** to configure the header, byte order, optional length, numeric fields, scale, offset, enum labels, and checksum. Select **Validate & Apply** to share the layout with Frames and the Binary Custom plot parser. The screenshot uses a custom layout with a length byte and CRC16-MODBUS. This checksum option alone does not decode Modbus messages.

## Working with devices

| Workspace | Tasks |
| --- | --- |
| Monitor | Add listeners, configure independent serial settings, merge or filter traffic, search, highlight, and switch text or binary formats. |
| Terminal | Use ANSI colors, cursor controls, keyboard shortcuts, and local echo. |
| Multi Send | Store text or HEX commands, assign F1–F12 shortcuts, and configure line endings. |
| Auto Response | Match text, regular expressions, or HEX wildcards. Set delays, per-port cooldowns, echo suppression, and a shared rate limit. |
| Data Plot | Plot CSV, key-value, digital, or binary data. Inspect channel statistics and export CSV. Time is estimated from the sample rate. |
| Frames | Enable Live RX on the selected port. Inspect the latest 128 frames while the page is visible. Select a row to freeze the list and enable Follow latest to resume. |

For line-oriented devices, choose CR, LF, or CRLF framing to handle split or combined reads. Fixed size, HEX markers, and idle-gap framing are also available. Existing profiles default to raw read blocks. Set cooldown to zero if every repeated command needs a reply within the rate limit.

Each port queues up to 512 writes or 1 MiB. **Serial → Cancel queued TX** clears pending writes and replies for the selected target. Bytes already handed to the driver cannot be recalled.

## Logs and settings

Use **File → Log settings** for automatic TXT or lossless JSONL logs, date folders, and volume sizes. The default is 100 MiB. Review old session logs before confirming deletion. Logs may contain sensitive device data.

On Windows the default folder is `%USERPROFILE%\.embedded_serial_studio`. Version 0.9 reads legacy settings on first use and saves changes separately in `settings-0.9.json`. Save a profile to reproduce an instrument setup.

## Run from source

Use Python 3.12 or later. In PowerShell, run these commands from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

## Test and build

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests
python main.py --self-test
.\build.ps1
```

The Windows build appears under `dist\v0.9.0\EmbeddedSerialStudio\`. The smoke test opens a temporary configuration and decodes a sample frame. The 0.9.0 baseline passed 218 automated tests. Physical multi-device hot-plug and long-duration throughput still require hardware validation.

To reproduce this baseline, check out the `v0.9.0` tag or download its release assets.
