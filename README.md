<div align="center">

<img src="docs/studio.svg" width="100%" alt="Embedded Serial Studio">

[![简体中文](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-0969da?style=for-the-badge)](./README.zh-CN.md)
[![Windows x64](https://img.shields.io/badge/Download-Windows_x64-147d70?style=for-the-badge)](https://github.com/ShizukuWhite/embedded-serial-studio/releases/latest)
[![Release](https://img.shields.io/github/v/release/ShizukuWhite/embedded-serial-studio?style=for-the-badge&color=5865ad)](https://github.com/ShizukuWhite/embedded-serial-studio/releases)

[Quick start](#quick-start) · [Frame inspection](#frame-inspection) · [Serial monitor](#serial-monitor) · [Live plots](#live-plots) · [Development](#development)

</div>

**Embedded Serial Studio** is a Qt desktop application for debugging microcontrollers, sensors, and serial modules. Trace a request across two COM ports, inspect the bytes behind an unexpected reading, or plot several channels from the same stream.

![Frames view with ADC_CH1 selected, a CRC error in frame 5, and the previous frame for comparison](docs/frames-en.png)

*The screenshots use simulated traffic in the v0.9.0 application. Frame 5 fails its checksum. Frames 6 and 7 decode successfully.*

## 1.0.0 Preview 2

Use Ctrl + mouse wheel over the monitor to change the font size. Drag a workspace icon left or right to reorder it. Press Esc to cancel. The layout is saved on exit. Use **Settings → Reset navigation order** to restore the original sequence.

Open **Settings → Preferences** (Ctrl+,) or the gear button to preview Light, Dark or System. The default follows Windows. Cancel restores the previous font and theme. Use Ctrl+Shift+F for full screen. On smaller windows the panel icon beside the ESS logo opens the connections drawer.

This preview reads the 0.9 settings on first launch and saves its own settings in `%USERPROFILE%\.embedded_serial_studio\settings-1.0-preview.json`. Earlier screenshots below show 0.9.

![Light monitor preview with simulated traffic](docs/preview-light.png)
![Dark monitor preview with simulated traffic](docs/preview-dark.png)

## 0.9.7 rule editor and monitor preferences

Select an Auto Response row to edit the pattern, reply, encoding and timing. The editor moves to the right on wide windows. Press Enter or leave a text field to commit changes.

Choose **Monitor font** on the Monitor page to change the default 12 pt Consolas font. Use **Settings → Reset monitor font** to restore it.

**Modbus RTU** shares the selected port with Data Plot and live Frames. Configure standard register operations on the Modbus page. For custom binary frames, choose **Frames → Edit protocol**, edit the layout, then **Validate & Apply**. Return to Frames and choose **Example** to try the new layout offline.

## 0.9.6 recording, export and replay

1. Choose **Logs → Record JSONL** and select a new file. Recording replaces the current automatic log. Choose **Stop logging** or disconnect the last port to finish. Automatic logging resumes on the next connection according to your settings.
2. **Logs → Export recent RX/TX (all ports)** saves up to 10,000 recent events or 4 MiB of raw data, whichever limit comes first. It includes all ports regardless of monitor filters. Clearing the monitor clears this buffer and preserves saved files.
3. **Logs → Import and replay** starts offline playback of one JSONL file. Open rotated parts individually. Choose TXT for reading and JSONL for replay.

Choose **Help → View project on GitHub** to open the repository in your browser.

## 0.9.5 register calculator

Each checksum and conversion has its own copy button. For more than eight bytes, HEX, UTF-8, Bits and C array expand into independently scrollable views.

Enter `AD 42 A1 3F` as little-endian HEX to inspect `0x3FA142AD`. Click a bit to toggle it or drag from 15 to 8 to select the field. Its value is 66 and its mask is `0x0000FF00`. Enter `0x55` in the field editor and press Enter to get `0x3FA155AD`.

Use Shift + arrows to extend a selection, 0 or 1 to fill it, Space to invert, and Esc to select the word. Logical shifts zero-fill. Rotations wrap. Both operate on the entire 1–8 byte word. Editing switches the input to HEX and supports undo and redo. These operations stay local.

## 0.9.3 preview

[Download the 0.9.3 Windows x64 prerelease](https://github.com/ShizukuWhite/embedded-serial-studio/releases/tag/v0.9.3) · [Stable 0.9.0](https://github.com/ShizukuWhite/embedded-serial-studio/releases/tag/v0.9.0)

| Workspace | Try it offline |
| --- | --- |
| Replay | With the default protocol, select Example and open the nested Data Plot. The five-second sample has 251 JSONL records containing 5,001 two-channel frames. |
| Toolbox | Enter `00 00 80 3F` in little-endian mode to see float32 1.0. Toggle bits or copy a C array. |
| Modbus RTU | Select 03 and Simulate read to see registers 100 and 101. Paste a complete frame into RX and choose Decode HEX to check the CRC and fields. |

Replay streams ESS JSONL without transmitting. The monitor previews up to 128 bytes per RX/TX record across ports. Plots and frames use the selected RX source. Rewind after changing ports or formats. Playback speed changes scheduling. The plot time axis still uses the configured sample rate.

The RTU master uses the selected port and zero-based addresses. Poll reads with 03/04. Writes with 06/10 require confirmation per request. Separate decimal or 0x values with spaces or commas. Switching ports, leaving the page or disconnecting stops polling. Avoid simultaneous timed sends and automatic replies. Latency includes software queuing. Local echo can look like a valid 06 response. Simulate read generates local data only. No live slave mode or physical RS-485 validation yet.

## Quick start

1. [Download the Windows x64 ZIP](https://github.com/ShizukuWhite/embedded-serial-studio/releases/latest), extract the entire archive, and run **EmbeddedSerialStudio.exe**. Keep the `_internal` folder beside the executable. Python is bundled.
2. Open **Frames → Example** to generate a frame for the current protocol. Offline decoding sends nothing to the serial port.
3. With the default layout, paste both lines below into the HEX input and select **Decode HEX**. If you have changed the layout, use the [custom example](#frame-inspection) instead.

```text
AA 55 34 12 78 56
AA 55 35 12 78 56
```

Select **CH1** in the newest frame. The bytes change from `34 12` to `35 12`. In little-endian order, that is **4660 → 4661**. CH2 stays at **22136**.

## Frame inspection

The opening screenshot uses a custom **12-byte sensor frame**. The diagram maps each byte offset to its field and decoded value.

![Offsets 0–1 header, 2 length, 3 mode, 4–5 ADC_CH1, 6–7 ADC_CH2, 8–9 temperature, 10–11 checksum](docs/frame-map.svg)

In **Protocol**, set the header to `AA 55`, byte order to `Little`, and the length field to `uint8` counting `Payload`. Choose `CRC16-MODBUS` over `Header + Length + Payload`. Add these fields in order, leaving all offsets at zero.

| Field | Type | Scale | Labels | Decoded value |
| --- | --- | ---: | --- | --- |
| MODE | `uint8` | 1 | `1=Run,2=Idle` | Run |
| ADC_CH1 | `uint16` | 1 | — | 1904 |
| ADC_CH2 | `uint16` | 1 | — | 2965 |
| TEMP °C | `int16` | 0.1 | — | 26.1 °C |

Click **Validate & Apply**, then paste these three frames into **Frames → Decode HEX**. They reproduce rows 5–7 in the screenshot.

```text
AA 55 07 01 5E 07 9B 0B 03 01 E2 B8
AA 55 07 01 67 07 98 0B 04 01 E4 A5
AA 55 07 01 70 07 95 0B 05 01 E4 BE
```

The first frame contains a deliberate CRC error. Select **ADC_CH1** in the last frame to highlight `70 07`. The temperature bytes `05 01` represent 261 before scaling. The last two bytes `E4 BE` encode CRC `0xBEE4` in little-endian order.

> **Protocol scope** — The decoder uses the layout you define. CRC16-MODBUS selects the checksum algorithm only. It does not decode Modbus RTU addresses, functions, or registers.

For a connected device, enable **Live RX** and keep **Frames** visible. Select a row to freeze the list. **Follow latest** resumes updates. History is bounded to 128 frames and a 2 MiB data budget, with room for one oversized frame.

## Serial monitor

Add a listener for each device, set the baud rate and framing, and open the ports. Choose **All ports** to interleave RX and TX by timestamp. Check the send target separately before transmitting.

![Two simulated COM ports exchanging AT commands and sensor readings with OK highlighted](docs/monitor-en.png)

| Task | How to do it |
| --- | --- |
| Inspect binary traffic | Switch between HEX, HEX + ASCII, binary, decimal, and text. HEX Send omits line endings. |
| Repeat a command | Save commands in Multi Send and bind F1–F12. Timed Send supports intervals from 10 ms. |
| Work with a shell | Use the ANSI terminal with local echo. Ctrl+C copies selected text or sends ETX when nothing is selected. |
| Simulate an AT device | In Auto Response, choose CRLF framing, Exact match `AT`, and reply `OK\r\n`. A zero cooldown allows consecutive replies within the global rate limit. |
| Stop pending writes | **Serial → Cancel queued TX** stops timed sending and clears queued writes and delayed replies for the selected target. Data already passed to the driver cannot be recalled. |

## Live plots

Select **Data Plot → Key=Value**. Send one newline-terminated row per sample, for example `Input=0.84,Filtered=0.43,Gate=0.16`. The plot below shows 1,200 synthetic samples at a configured rate of 1 kHz.

![Three traces with a filtered signal lagging the input and a rectangular gate signal](docs/plot-en.png)

The plot also accepts single values, CSV, digital 0/1 streams, and the applied binary layout. Export CSV for further analysis. Time comes from the sample index and configured rate. Use a scope or logic analyzer to measure electrical timing.

## Data flow and logging

Each port has a dedicated worker. Raw bytes reach the frame inspector and response engine before the UI flushes a batch to the display and log writer.

```mermaid
flowchart LR
    A["Serial worker"] --> B["RX · bytes"]
    B --> C["Frame inspector"]
    B --> D["Auto response"]
    D --> E["TX queue"] --> A
    B --> F["Message batch"]
    F --> G["Monitor · Terminal · Plot"]
    F --> H["Log writer"] --> I["TXT / JSONL"]
```

- **Capture** — Choose **Logs → Log settings** for TXT or JSONL. JSONL preserves the original bytes in `raw_hex` with the port, direction, and timestamp. Files roll over at 100 MiB by default. Review old logs before confirming deletion.
- **Backpressure** — Each port accepts up to 512 queued writes or 1 MiB, whichever comes first. View queues and the log writer have separate limits. Check skipped-byte and logging warnings before relying on a capture.
- **Profiles** — Save port settings, commands, rules, and the protocol layout together. Version 0.9 imports legacy settings on first use and writes `%USERPROFILE%\.embedded_serial_studio\settings-0.9.json`. Review profiles and captures for sensitive data before sharing.

## Development

Use Python 3.12 or later. Run these commands in PowerShell from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

### Tests and Windows packaging

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests
python main.py --self-test
.\build.ps1
```

The build script writes to `dist\v1.0.0-preview.2\EmbeddedSerialStudio\`. The smoke test decodes a generated frame in a temporary configuration.

**[v0.9.0 validation](https://github.com/ShizukuWhite/embedded-serial-studio/releases/tag/v0.9.0)** — 218 automated tests passed. A simulated 10-second input at the 921600-baud 8N1 equivalent delivered 115,200 eight-byte frames. The inspector decoded all frames and the JSONL capture matched all 921,600 bytes. This test bypassed the physical USB–serial adapter. Multi-device hot-plug and long-duration throughput remain unverified.

[Binary parser](embedded_serial_studio/protocol/binary_parser.py) · [Frame inspector](embedded_serial_studio/ui/frame_inspector.py) · [Response engine](embedded_serial_studio/response/auto_response_engine.py) · [Regression tests](tests/test_release_090.py)
