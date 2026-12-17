"""Timer-refreshed, multi-channel serial data oscilloscope."""

from __future__ import annotations

from collections import deque
from pathlib import Path
from time import perf_counter

import numpy as np
import pyqtgraph as pg
from . import theme
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QSpinBox, QSplitter, QStackedLayout, QVBoxLayout, QWidget,
)

from embedded_serial_studio.plot.csv_exporter import export_snapshot
from embedded_serial_studio.plot.ring_buffer import MultiChannelBuffer
from embedded_serial_studio.protocol import (
    AsciiLineParser, BinaryFrameParser, BinaryProtocolConfig, CsvParser,
    DigitalBitParser, KeyValueParser, ProtocolParser,
)


COLORS = ("#8aadf4", "#ed8796", "#a6da95", "#eed49f", "#c6a0f6", "@accent", "#f5a97f", "#91d7e3")


class OscilloscopeWidget(QWidget):
    plot_data_overflow = Signal(int)
    processing_error = Signal(object)
    MAX_PENDING_BYTES = 8 * 1024 * 1024
    MAX_PARSE_BYTES_PER_FRAME = 2048
    MAX_PARSE_TIME_MS = 4.0

    PARSERS = {
        "ASCII Line": AsciiLineParser,
        "CSV": CsvParser,
        "Key=Value": KeyValueParser,
        "Digital 0/1": DigitalBitParser,
    }

    def __init__(self, capacity: int = 100_000) -> None:
        super().__init__()
        self.buffer = MultiChannelBuffer(capacity)
        self._pending_channel_settings: dict[str, dict[str, object]] = {}
        self.parser: ProtocolParser = AsciiLineParser()
        self.binary_config = BinaryProtocolConfig()
        self._bytes_seen = 0
        self._frames_seen = 0
        self._fit_requested = False
        self._view_settings_dirty = True
        self._last_rendered_sample_index = 0
        self._last_status_bytes = -1
        self._last_status_frames = -1
        self._last_status_start_state: bool | None = None
        self._pending_data: deque[bytes] = deque()
        self._pending_bytes = 0
        self._max_pending_bytes = self.MAX_PENDING_BYTES
        self._max_parse_bytes_per_frame = self.MAX_PARSE_BYTES_PER_FRAME
        self._max_parse_time_ms = self.MAX_PARSE_TIME_MS
        self._parse_resync_pending = False

        self.start_check = QCheckBox("Start"); self.start_check.setChecked(True)
        self.pause_check = QCheckBox("Pause Plot")
        self.clear_button = QPushButton("Clear")
        self.export_button = QPushButton("Export CSV…")
        self.fit_button = QPushButton("Fit Waveform")

        self.parser_combo = QComboBox()
        for name in (*self.PARSERS, "Binary Custom"):
            self.parser_combo.addItem(name, name)
        self.parser_combo.setProperty("i18n_items", True)
        self.input_source_combo = QComboBox()
        self.parser_combo.setToolTip("Choose a data format matching the bytes sent by the MCU.")
        self.signal_mode = QComboBox()
        for name in ("Analog", "Digital"): self.signal_mode.addItem(name, name)
        self.signal_mode.setProperty("i18n_items", True)
        self.sample_rate = QSpinBox(); self.sample_rate.setRange(1, 10_000_000); self.sample_rate.setValue(1000); self.sample_rate.setSuffix(" Hz")
        self.sample_rate.setToolTip("Used only to convert sample number to the time axis.")

        self.x_mode = QComboBox()
        for name in ("Time", "Sample"): self.x_mode.addItem(name, name)
        self.x_mode.setProperty("i18n_items", True)
        self.time_window = QComboBox(); self.time_window.addItems(["1", "2", "5", "10", "30", "60"]); self.time_window.setCurrentText("10")
        self.follow_latest = QCheckBox("Follow latest"); self.follow_latest.setChecked(True)
        self.auto_scale = QCheckBox("Auto Y"); self.auto_scale.setChecked(True)
        self.zero_line_check = QCheckBox("Show zero"); self.zero_line_check.setChecked(True)
        self.stack_digital = QCheckBox("Stack digital channels"); self.stack_digital.setChecked(True); self.stack_digital.setEnabled(False)
        self.y_min = QDoubleSpinBox(); self.y_min.setRange(-1e12, 1e12); self.y_min.setDecimals(4); self.y_min.setValue(-1.0); self.y_min.setEnabled(False)
        self.y_max = QDoubleSpinBox(); self.y_max.setRange(-1e12, 1e12); self.y_max.setDecimals(4); self.y_max.setValue(1.0); self.y_max.setEnabled(False)

        actions = QHBoxLayout()
        actions.addWidget(self.start_check); actions.addWidget(self.pause_check); actions.addWidget(self.fit_button)
        actions.addStretch(); actions.addWidget(self.clear_button); actions.addWidget(self.export_button)

        acquisition_box = QGroupBox("Data source")
        acquisition = QGridLayout(acquisition_box)
        acquisition.addWidget(QLabel("Input"), 0, 0); acquisition.addWidget(self.input_source_combo, 0, 1)
        acquisition.addWidget(QLabel("Data format"), 0, 2); acquisition.addWidget(self.parser_combo, 0, 3)
        acquisition.setColumnStretch(1, 1); acquisition.setColumnStretch(3, 1)

        view_box = QGroupBox("View controls")
        view = QGridLayout(view_box)
        view.addWidget(QLabel("Display"), 0, 0); view.addWidget(self.signal_mode, 0, 1)
        view.addWidget(QLabel("Sample rate"), 0, 2); view.addWidget(self.sample_rate, 0, 3)
        view.addWidget(QLabel("X axis"), 1, 0); view.addWidget(self.x_mode, 1, 1)
        view.addWidget(QLabel("Window (s)"), 1, 2); view.addWidget(self.time_window, 1, 3)
        view.addWidget(self.follow_latest, 2, 0, 1, 2); view.addWidget(self.auto_scale, 2, 2); view.addWidget(self.zero_line_check, 2, 3)
        view.addWidget(self.stack_digital, 3, 0, 1, 2)
        view.addWidget(QLabel("Y minimum"), 4, 0); view.addWidget(self.y_min, 4, 1)
        view.addWidget(QLabel("Y maximum"), 4, 2); view.addWidget(self.y_max, 4, 3)
        view.setColumnStretch(3, 1)

        self.advanced_toggle = QPushButton("Advanced settings")
        self.advanced_toggle.setCheckable(True)
        self.advanced_panel = view_box
        self.advanced_panel.hide()
        self.advanced_toggle.toggled.connect(self.advanced_panel.setVisible)
        self.time_note = QLabel("Time axis is estimated from sample rate, not arrival time. This is not an electrical oscilloscope.")
        self.time_note.setWordWrap(True)
        theme.local(self.time_note, "QLabel { color: @muted; }")
        controls = QVBoxLayout(); controls.setSpacing(6)
        controls.addWidget(acquisition_box); controls.addWidget(self.advanced_toggle, 0, Qt.AlignLeft)
        controls.addWidget(self.advanced_panel); controls.addWidget(self.time_note)

        self.plot = pg.PlotWidget(background="#181926")
        self.plot.showGrid(x=True, y=True, alpha=0.25); self.plot.addLegend(offset=(10, 10))
        self.plot.setLabel("left", "Value"); self.plot.setLabel("bottom", "Time", units="s")
        self.plot.setMouseEnabled(x=True, y=True)
        self.zero_line = pg.InfiniteLine(pos=0, angle=0, movable=False, pen=pg.mkPen("#cad3f5", width=1, style=Qt.DashLine))
        self.zero_line.setZValue(-20); self.plot.addItem(self.zero_line)
        self.empty_label = QLabel("Waiting for serial data…")
        self.empty_label.setAlignment(Qt.AlignCenter); self.empty_label.setWordWrap(True)
        self.empty_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        theme.local(self.empty_label, "QLabel { color: @muted; font-size: 15px; padding: 24px; background: transparent; }")
        plot_container = QWidget(); plot_stack = QStackedLayout(plot_container); plot_stack.setStackingMode(QStackedLayout.StackAll)
        plot_stack.addWidget(self.plot); plot_stack.addWidget(self.empty_label)
        plot_stack.setCurrentWidget(self.empty_label)

        self.channel_panel = QGroupBox("Channels")
        self.channel_layout = QVBoxLayout(self.channel_panel); self.channel_layout.addStretch()
        channel_scroll = QScrollArea(); channel_scroll.setWidgetResizable(True); channel_scroll.setWidget(self.channel_panel); channel_scroll.setMinimumWidth(180)
        splitter = QSplitter(); splitter.addWidget(plot_container); splitter.addWidget(channel_scroll)
        splitter.setStretchFactor(0, 1); splitter.setSizes([850, 210])

        self.status_label = QLabel("Waiting for serial data…")
        theme.local(self.status_label, "QLabel { color: @muted; padding: 2px 4px; }")
        layout = QVBoxLayout(self); layout.addLayout(actions); layout.addLayout(controls); layout.addWidget(splitter, 1); layout.addWidget(self.status_label)

        self._curves: dict[str, pg.PlotDataItem] = {}
        self._controls: dict[str, tuple[QCheckBox, QLineEdit, QLabel]] = {}
        self._parse_timer = QTimer(self); self._parse_timer.setSingleShot(True)
        self._parse_timer.setTimerType(Qt.PreciseTimer)
        self._parse_timer.timeout.connect(self._drain_pending_data)
        self._timer = QTimer(self); self._timer.setInterval(33); self._timer.timeout.connect(self.refresh)
        self.parser_combo.currentIndexChanged.connect(lambda: self._select_parser(self.parser_combo.currentData()))
        self.signal_mode.currentIndexChanged.connect(lambda: self._display_mode_changed(self.signal_mode.currentData()))
        self.x_mode.currentIndexChanged.connect(lambda: self._axis_changed(self.x_mode.currentData()))
        self.auto_scale.toggled.connect(self._auto_y_changed)
        self.zero_line_check.toggled.connect(self.zero_line.setVisible)
        self.sample_rate.valueChanged.connect(self._mark_view_dirty)
        self.time_window.currentTextChanged.connect(self._mark_view_dirty)
        self.follow_latest.toggled.connect(self._mark_view_dirty)
        self.stack_digital.toggled.connect(self._mark_view_dirty)
        self.y_min.valueChanged.connect(self._mark_view_dirty)
        self.y_max.valueChanged.connect(self._mark_view_dirty)
        self.pause_check.toggled.connect(self._mark_view_dirty)
        self.fit_button.clicked.connect(self.fit_waveform)
        self.clear_button.clicked.connect(self.clear); self.export_button.clicked.connect(self.export_csv)
        self.start_check.toggled.connect(self._acquisition_toggled)

    def refresh_colors(self):
        self.plot.setBackground(theme.tone("input"))
        for side in ("left", "bottom"):
            axis = self.plot.getAxis(side)
            axis.setTextPen(theme.tone("muted"))
            axis.setPen(theme.tone("soft"))
        self.zero_line.setPen(pg.mkPen(theme.tone("muted"), width=1, style=Qt.DashLine))
        for index, curve in enumerate(self._curves.values()):
            curve.setPen(pg.mkPen(self.channel_color(index), width=1.8))

    @staticmethod
    def channel_color(index):
        colors = COLORS if theme.dark() else ("#1954ad", "#bd344f", "#087652", "#915718",
                                              "#7544ae", "#017282", "#b1420b", "#1b5d76")
        return colors[index % len(colors)]

    def set_input_sources(self, choices: list[tuple[str, int]]) -> None:
        selected = self.input_source_combo.currentData()
        self.input_source_combo.blockSignals(True)
        self.input_source_combo.clear()
        for label, slot in choices:
            self.input_source_combo.addItem(label, slot)
        index = self.input_source_combo.findData(selected)
        self.input_source_combo.setCurrentIndex(index if index >= 0 else (0 if choices else -1))
        self.input_source_combo.setEnabled(bool(choices))
        self.input_source_combo.blockSignals(False)

    def set_view_active(self, active: bool) -> None:
        """Pause periodic plot work while the oscilloscope page is hidden."""
        if active:
            if not self._timer.isActive():
                self._timer.start()
            self.refresh()
        else:
            self._timer.stop()

    def feed(self, data: bytes) -> int:
        if not self.start_check.isChecked():
            return 0
        self._bytes_seen += len(data)
        return self._process_parser_data(data)

    def enqueue_data(self, data: bytes) -> None:
        """Queue raw serial data so protocol parsing yields to the UI event loop."""
        if not data or not self.start_check.isChecked():
            return
        data = bytes(data)
        self._bytes_seen += len(data)
        dropped = 0
        if len(data) > self._max_pending_bytes:
            dropped = self._pending_bytes + len(data) - self._max_pending_bytes
            self._pending_data.clear()
            self._pending_bytes = 0
            data = data[-self._max_pending_bytes:]
            self._parse_resync_pending = True
        else:
            excess = self._pending_bytes + len(data) - self._max_pending_bytes
            while excess > 0 and self._pending_data:
                oldest = self._pending_data.popleft()
                if len(oldest) <= excess:
                    removed = len(oldest)
                    excess -= removed
                else:
                    removed = excess
                    self._pending_data.appendleft(oldest[removed:])
                    excess = 0
                self._pending_bytes -= removed
                dropped += removed
            if dropped:
                self._parse_resync_pending = True
        self._pending_data.append(data)
        self._pending_bytes += len(data)
        if dropped:
            self.plot_data_overflow.emit(dropped)
        if not self._parse_timer.isActive():
            self._parse_timer.start(0)

    def _drain_pending_data(self) -> None:
        if not self.start_check.isChecked() or not self._pending_data:
            return
        if self._parse_resync_pending:
            self.parser.reset()
            self._parse_resync_pending = False

        started = perf_counter()
        remaining = self._max_parse_bytes_per_frame
        batch = bytearray()
        while self._pending_data and remaining > 0:
            chunk = self._pending_data.popleft()
            take = min(len(chunk), remaining)
            batch.extend(chunk[:take])
            self._pending_bytes -= take
            remaining -= take
            if take < len(chunk):
                self._pending_data.appendleft(chunk[take:])
                break
            if (perf_counter() - started) * 1000 >= self._max_parse_time_ms:
                break

        if batch:
            try:
                self._process_parser_data(bytes(batch))
            except Exception as exc:
                self.parser.reset()
                self.processing_error.emit(exc)
        if self._pending_data:
            self._parse_timer.start(0)

    def _process_parser_data(self, data: bytes) -> int:
        if isinstance(self.parser, DigitalBitParser):
            values = self.parser.feed_values(data)
            if values.size and self._frames_seen == 0:
                self._fit_requested = True
            self.buffer.append_values("D0", values)
            self._frames_seen += int(values.size)
            return int(values.size)
        frames = self.parser.feed(data)
        if frames and self._frames_seen == 0:
            self._fit_requested = True
        self.buffer.append_frames(frames)
        self._frames_seen += len(frames)
        return len(frames)

    def _acquisition_toggled(self, active: bool) -> None:
        if active:
            return
        self._parse_timer.stop()
        self._pending_data.clear()
        self._pending_bytes = 0
        self._parse_resync_pending = False
        self.parser.reset()

    def refresh(self) -> None:
        if (self._bytes_seen != self._last_status_bytes
                or self._frames_seen != self._last_status_frames
                or self.start_check.isChecked() != self._last_status_start_state):
            self._update_status()
            self._last_status_bytes = self._bytes_seen
            self._last_status_frames = self._frames_seen
            self._last_status_start_state = self.start_check.isChecked()

        sample_index = self.buffer.sample_index
        if (sample_index == self._last_rendered_sample_index
                and not self._view_settings_dirty and not self._fit_requested):
            return
        if self.pause_check.isChecked():
            return
        if sample_index == 0:
            self._last_rendered_sample_index = 0
            self._view_settings_dirty = False
            self._fit_requested = False
            return
        window_samples = max(1, int(float(self.time_window.currentText()) * self.sample_rate.value()))
        end_index = sample_index - 1
        start_index = max(0, end_index - window_samples + 1)
        digital = self.signal_mode.currentData() == "Digital"
        render_point_budget = max(10, self.plot.viewport().width() * 3 // 4)
        # Invalid-gap separators can add one point per decimation bucket;
        # digital stairs can then nearly double that expanded output. Reserve
        # up to 5/4 of the sample budget for gaps and a further 2x for stairs.
        max_points = (max(4, render_point_budget * 2 // 5) if digital
                      else max(4, render_point_budget * 4 // 5))
        snapshot = self.buffer.window_snapshot(start_index, end_index, max_points)
        stack = digital and self.stack_digital.isChecked()
        visible_x: list[np.ndarray] = []
        visible_y: list[np.ndarray] = []
        visible_index = 0

        for index, (name, (indices, values)) in enumerate(snapshot.items()):
            self._ensure_channel(name, index)
            enabled, _rename, stats = self._controls[name]
            curve = self._curves[name]
            curve.setVisible(enabled.isChecked())
            rolling_stats = self.buffer.stats(name)
            if rolling_stats is not None:
                current, minimum, maximum, average = rolling_stats
                source = "Now {current:.6g}  Min {minimum:.6g}\nMax {maximum:.6g}  Avg {average:.6g}"
                stats.setText(self._tr(source, current=current, minimum=minimum, maximum=maximum, average=average))
            else:
                stats.setText(self._tr("No samples"))
            if not enabled.isChecked():
                continue
            if values.size == 0:
                curve.setData([], [])
                continue

            x = indices.astype(float)
            if self.x_mode.currentData() == "Time":
                x /= self.sample_rate.value()
            if digital:
                offset = visible_index * 2.0 if stack else 0.0
                shown = np.where(np.isfinite(values), (values >= 0.5).astype(float) + offset, np.nan)
                plot_x, plot_y = self._step_points(x, shown)
                curve.setData(plot_x, plot_y)
                visible_y.append(shown)
            else:
                curve.setData(x, values)
                finite_values = values[np.isfinite(values)]
                if finite_values.size:
                    visible_y.append(finite_values)
            visible_x.append(x); visible_index += 1

        if not visible_x:
            self._last_rendered_sample_index = sample_index
            self._view_settings_dirty = False
            self._fit_requested = False
            return
        if self.follow_latest.isChecked() or self._fit_requested:
            self._set_x_range(visible_x, fit=self._fit_requested)
        if (self.auto_scale.isChecked() or self._fit_requested) and visible_y:
            self._set_y_range(visible_y, digital, stack)
        elif not self.auto_scale.isChecked():
            low, high = sorted((self.y_min.value(), self.y_max.value()))
            if low == high: high = low + 1.0
            self.plot.setYRange(low, high, padding=0)
        self._fit_requested = False
        self._view_settings_dirty = False
        self._last_rendered_sample_index = sample_index

    @staticmethod
    def _step_points(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        if len(x) < 2:
            return x, y
        return np.repeat(x, 2)[1:], np.repeat(y, 2)[:-1]

    def _set_x_range(self, arrays: list[np.ndarray], fit: bool = False) -> None:
        first = min(float(x[0]) for x in arrays if x.size)
        last = max(float(x[-1]) for x in arrays if x.size)
        unit = 1.0 / self.sample_rate.value() if self.x_mode.currentData() == "Time" else 1.0
        configured = float(self.time_window.currentText()) if self.x_mode.currentData() == "Time" else float(self.time_window.currentText()) * self.sample_rate.value()
        observed = max(unit, last - first)
        span = observed * 1.1 if fit else min(configured, max(observed * 1.05, unit * 10))
        if self.follow_latest.isChecked() and not fit:
            low = max(0.0, last - span); high = max(low + unit, last + unit)
        else:
            padding = max(unit, observed * 0.05); low = max(0.0, first - padding); high = last + padding
        self.plot.setXRange(low, high, padding=0)

    def _set_y_range(self, arrays: list[np.ndarray], digital: bool, stack: bool) -> None:
        if digital:
            channel_count = len(arrays) if stack else 1
            self.plot.setYRange(-0.25, max(1.25, (channel_count - 1) * 2.0 + 1.25), padding=0)
            return
        low = min(0.0, min(float(np.min(values)) for values in arrays if values.size))
        high = max(0.0, max(float(np.max(values)) for values in arrays if values.size))
        span = high - low
        padding = max(span * 0.08, max(abs(low), abs(high)) * 0.02, 0.1)
        self.plot.setYRange(low - padding, high + padding, padding=0)

    def fit_waveform(self) -> None:
        self._fit_requested = True
        self.refresh()

    def clear(self) -> None:
        self.discard_pending()
        self.buffer.clear(); self.parser.reset(); self._bytes_seen = self._frames_seen = 0
        self._last_rendered_sample_index = 0
        self._last_status_bytes = -1; self._last_status_frames = -1
        self._view_settings_dirty = False; self._fit_requested = False
        for curve in self._curves.values(): curve.clear()
        self._update_status()

    def discard_pending(self) -> int:
        """Drop unparsed bytes at a stream boundary, keeping plotted history."""
        dropped = self._pending_bytes
        self._parse_timer.stop()
        self._pending_data.clear(); self._pending_bytes = 0
        self._parse_resync_pending = False
        self.parser.reset()
        return dropped

    def export_csv(self, path: Path | None = None) -> None:
        if path is None or isinstance(path, bool):
            name, _ = QFileDialog.getSaveFileName(self, self._tr("Export samples"), "samples.csv", "CSV (*.csv)")
            if not name: return
            path = Path(name)
        export_snapshot(path, self.buffer.snapshot(), float(self.sample_rate.value()))

    def channel_settings(self) -> dict[str, dict[str, object]]:
        return {name: {"enabled": control[0].isChecked(), "display_name": control[1].text()} for name, control in self._controls.items()}

    def apply_channel_settings(self, settings: dict[str, dict[str, object]]) -> None:
        self._pending_channel_settings = dict(settings)
        for name, value in settings.items():
            if name in self._controls:
                self._controls[name][0].setChecked(bool(value.get("enabled", True)))
                self._controls[name][1].setText(str(value.get("display_name", name)))

    def _select_parser(self, name: str) -> None:
        self.parser = BinaryFrameParser(self.binary_config) if name == "Binary Custom" else self.PARSERS[name]()
        if name == "Digital 0/1":
            self.signal_mode.setCurrentIndex(self.signal_mode.findData("Digital"))
        self.clear()

    def set_binary_config(self, config: BinaryProtocolConfig) -> None:
        config.validate(); self.binary_config = config
        if self.parser_combo.currentData() == "Binary Custom":
            self.parser = BinaryFrameParser(config); self.clear()

    def binary_counters(self) -> tuple[int, int, int, int] | None:
        if not isinstance(self.parser, BinaryFrameParser): return None
        return self.parser.frames_parsed, self.parser.crc_errors, self.parser.malformed_frames, self.parser.discarded_bytes

    def _ensure_channel(self, name: str, index: int) -> None:
        if name in self._curves: return
        color = self.channel_color(index)
        self._curves[name] = self.plot.plot(pen=pg.mkPen(color, width=1.8), name=name)
        box = QGroupBox(name); form = QFormLayout(box); form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        enabled = QCheckBox(); enabled.setChecked(True); rename = QLineEdit(name); stats = QLabel("No samples")
        stats.setMinimumWidth(145)
        form.addRow("Enabled", enabled); form.addRow("Name", rename); form.addRow(stats)
        self.channel_layout.insertWidget(self.channel_layout.count() - 1, box); self._controls[name] = enabled, rename, stats
        translator = getattr(self.window(), "translator", None)
        if translator: translator.apply(box)
        rename.textChanged.connect(lambda text, channel=name: self._rename_channel(channel, text))
        enabled.toggled.connect(self._mark_view_dirty)
        if name in self._pending_channel_settings:
            value = self._pending_channel_settings[name]
            enabled.setChecked(bool(value.get("enabled", True))); rename.setText(str(value.get("display_name", name)))

    def _rename_channel(self, name: str, display_name: str) -> None:
        curve = self._curves.get(name)
        if curve is None: return
        label_text = display_name or name; curve.opts["name"] = label_text
        legend = self.plot.plotItem.legend
        if legend is not None:
            for sample, label in legend.items:
                if getattr(sample, "item", None) is curve:
                    label.setText(label_text); break

    def _display_mode_changed(self, mode: str) -> None:
        digital = mode == "Digital"; self.stack_digital.setEnabled(digital)
        self.plot.setLabel("left", self._tr("Digital level" if digital else "Value"))
        self._fit_requested = True
        self._mark_view_dirty()

    def _axis_changed(self, mode: str) -> None:
        self.plot.setLabel("bottom", self._tr("Time"), units="s") if mode == "Time" else self.plot.setLabel("bottom", self._tr("Sample"))
        self._fit_requested = True
        self._mark_view_dirty()

    def retranslate(self) -> None:
        self.parser_combo.setToolTip(self._tr("Choose a data format matching the bytes sent by the MCU."))
        self.sample_rate.setToolTip(self._tr("Used only to convert sample number to the time axis."))
        self._display_mode_changed(self.signal_mode.currentData())
        self._axis_changed(self.x_mode.currentData())
        self._update_status()

    def _auto_y_changed(self, checked: bool) -> None:
        self.y_min.setEnabled(not checked); self.y_max.setEnabled(not checked)
        self._mark_view_dirty()

    def _mark_view_dirty(self, *_args) -> None:
        self._view_settings_dirty = True

    def _update_status(self) -> None:
        if not self.start_check.isChecked():
            detail = "Sampling is stopped."
        elif self._bytes_seen == 0:
            detail = "Waiting for serial data…"
        elif self._frames_seen == 0:
            detail = "Received {bytes:,} bytes, but the parser produced no samples. Check the parser and line ending."
        else:
            detail = "Receiving normally."
        message = self._tr(detail, bytes=self._bytes_seen)
        examples = {
            "ASCII Line": "Example: 12.3 followed by a newline (one value per line).",
            "CSV": "Example: 12.3,45.6 followed by a newline (one row per sample).",
            "Key=Value": "Example: CH1=12.3,CH2=45.6 followed by a newline.",
            "Digital 0/1": "Example: 0 1 1 0, or raw bytes 00 01 01 00.",
            "Binary Custom": "Configure and apply a frame in Protocol before plotting binary data.",
        }
        example = self._tr(examples.get(self.parser_combo.currentData(), ""))
        self.empty_label.setText(f"{message}\n\n{example}" if example else message)
        self.empty_label.setVisible(self._frames_seen == 0)
        summary = self._tr("Parser: {parser}   |   RX {bytes:,} B   |   Samples {samples:,}", parser=self.parser_combo.currentText(), bytes=self._bytes_seen, samples=self._frames_seen)
        self.status_label.setText(f"{summary}   —   {message}")

    def _tr(self, source: str, **values) -> str:
        translator = getattr(self.window(), "translator", None)
        return translator.text(source, **values) if translator else source.format(**values)
