"""Main application composition root; business services stay separate."""

from __future__ import annotations

import base64
from datetime import datetime
import logging
from pathlib import Path

from PySide6.QtCore import QCoreApplication, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence, QTextCursor
from PySide6.QtWidgets import (
    QDockWidget, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QPushButton, QStackedWidget, QTabWidget, QVBoxLayout, QWidget,
)

from embedded_serial_studio.config import AppSettings, ConfigManager
from embedded_serial_studio.encoding import EncodingError, EncodingManager
from embedded_serial_studio.logging_service import LogFormat, LogManager
from embedded_serial_studio.models import Counters, MessageDirection, SerialMessage
from embedded_serial_studio.response import AutoResponseEngine
from embedded_serial_studio.sending import PayloadBuilder, SendHistory
from embedded_serial_studio.serial_comm import SerialConfig
from embedded_serial_studio.serial_comm.serial_manager import PortInfo, SerialManager
from embedded_serial_studio.utils import RateMeter
from embedded_serial_studio.i18n import Translator
from .serial_panel import SerialPanel
from .auto_response_widget import AutoResponseWidget
from .multi_send_widget import MultiSendWidget
from .oscilloscope_widget import OscilloscopeWidget
from .protocol_designer_widget import ProtocolDesignerWidget
from .terminal_emulator_widget import TerminalEmulatorWidget
from .terminal_widget import TerminalWidget
from embedded_serial_studio.response.framing import Framer
from .frame_inspector import FrameInspector
from .replay import Replay
from .capture import RecentTraffic, export_recent
from .toolbox import Toolbox
from .rtu import Rtu
from . import theme
from .preferences import Preferences
from .navigation import Navigation
from PySide6.QtWidgets import QApplication, QScrollArea, QFrame
from . import log_options
from .receive_batcher import ReceiveBatcher


class WorkspaceTabs(QTabWidget):
    """Hidden panels should never push the active controls off screen."""
    def minimumSizeHint(self):
        page = self.currentWidget()
        return page.minimumSizeHint() if page else super().minimumSizeHint()


class MainWindow(QMainWindow):
    def __init__(self, config_manager: ConfigManager | None = None) -> None:
        super().__init__()
        self.setWindowTitle("Embedded Serial Studio   ·   1.0.0-preview.2")
        self.resize(1220, 790)
        self.config_manager = config_manager or ConfigManager()
        self.settings = self.config_manager.load()
        self.translator = Translator(self.settings.language)
        # Slots are stable, append-only identities. Removing a listener leaves
        # a tombstone so queued signals from its worker can never be misrouted
        # to a different port after list compaction.
        self.serial_managers: list[SerialManager | None] = []
        self.serial_panels: list[SerialPanel | None] = []
        self.port_counters: list[Counters] = []
        self._opening_ports: list[str | None] = []
        self._reconnect_delays: list[int | None] = []
        self._active_slots: list[int] = []
        self._port_numbers: list[int | None] = []
        self._available_ports: list[PortInfo] = []
        self._syncing_source = False
        self.logger = LogManager()
        self.recent = RecentTraffic()
        self.counters = Counters()
        self._receive_batcher = ReceiveBatcher()
        self._decode_warning_keys: set[tuple[str, str]] = set()
        self.rate_meter = RateMeter()
        self.history = SendHistory(self.settings.send_history)
        self.terminal = TerminalWidget()
        self.terminal_emulator = TerminalEmulatorWidget()
        self.multi_send = MultiSendWidget()
        self.auto_response = AutoResponseWidget()
        self.response_engine = AutoResponseEngine()
        self._framers = {}
        self._delays = {}
        self._gaps = {}
        self.oscilloscope = OscilloscopeWidget(self.settings.plot_capacity)
        self.protocol_designer = ProtocolDesignerWidget()
        self.tabs = WorkspaceTabs(); self.tabs.addTab(self.terminal, "Monitor")
        self.tabs.addTab(self.terminal_emulator, "Terminal")
        self.tabs.addTab(self.multi_send, "Multi Send")
        self.tabs.addTab(self.auto_response, "Auto Response")
        self.tabs.addTab(self.oscilloscope, "Data Plot")
        self.tabs.addTab(self.protocol_designer, "Protocol")
        self.inspector = FrameInspector(self.translator)
        self.tabs.addTab(self.inspector, "Frames")
        self.inspector.edit_protocol.clicked.connect(lambda: self.tabs.setCurrentWidget(self.protocol_designer))
        self.replay = Replay(self.translator)
        self.tabs.addTab(self.replay,"Replay")
        self.toolbox = Toolbox()
        self.tabs.addTab(self.toolbox,"Toolbox")
        self.rtu = Rtu(self)
        self.tabs.addTab(self.rtu,"Modbus RTU")
        self.tabs.tabBar().hide()
        self.tabs.setObjectName("pages")
        self.workspace = QScrollArea()
        self.workspace.setFrameShape(QFrame.NoFrame)
        self.workspace.setWidgetResizable(True)
        self.workspace.setWidget(self.tabs)
        self.setCentralWidget(self.workspace)
        self.setMinimumSize(820, 560)
        self.connection_tabs = QTabWidget()
        self.connection_tabs.setTabsClosable(True)
        self.connection_tabs.tabCloseRequested.connect(self._remove_listener_at)
        self.connection_tabs.currentChanged.connect(self._connection_selected)
        self.add_port_button = QPushButton("+ Add Port")
        # QPushButton.clicked carries a bool; don't let it land in the optional
        # SerialConfig parameter of _add_listener.
        self.add_port_button.clicked.connect(lambda _checked=False: self._add_listener())
        self.empty_listeners_label = QLabel("No serial listeners yet. Add a port to begin.")
        self.empty_listeners_label.setAlignment(Qt.AlignCenter)
        self.empty_listeners_label.setWordWrap(True)
        self.connection_stack = QStackedWidget()
        self.connection_stack.addWidget(self.empty_listeners_label)
        self.connection_stack.addWidget(self.connection_tabs)
        connection_content = QWidget()
        connection_content.setObjectName("connections")
        connection_layout = QVBoxLayout(connection_content)
        connection_layout.setContentsMargins(6, 6, 6, 6)
        connection_layout.addWidget(self.add_port_button)
        connection_layout.addWidget(self.connection_stack, 1)
        dock = self.connection_dock = QDockWidget("Connection", self)
        dock.setObjectName("connectionDock")
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(connection_content)
        dock.setWidget(scroll)
        dock.setMinimumWidth(245); dock.setMaximumWidth(267)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)
        self.drawer = QScrollArea(self.workspace)
        self.drawer.setObjectName("drawer")
        self.drawer.setWidgetResizable(True)
        self.drawer.hide()
        self.status_connection = QLabel("Disconnected")
        self.status_counts = QLabel("RX: 0 B  TX: 0 B")
        self.status_rates = QLabel("RX Rate: 0 B/s  TX Rate: 0 B/s")
        self.statusBar().addWidget(self.status_connection); self.statusBar().addPermanentWidget(self.status_counts)
        self.statusBar().addPermanentWidget(self.status_rates)
        self.storage_status = QLabel()
        self.statusBar().addPermanentWidget(self.storage_status)
        self._rate_timer = QTimer(self); self._rate_timer.setInterval(500); self._rate_timer.timeout.connect(self._update_rates); self._rate_timer.start()
        self._receive_timer = QTimer(self); self._receive_timer.setInterval(16)
        self._receive_timer.timeout.connect(self._flush_pending_messages)
        self._ports_timer = QTimer(self); self._ports_timer.setInterval(1000)
        self._ports_timer.timeout.connect(self._poll_all_ports)
        self._plot_counters_timer = QTimer(self); self._plot_counters_timer.setInterval(250)
        self._plot_counters_timer.timeout.connect(self._update_protocol_counters)
        self._create_menu()
        self.nav = Navigation(self)
        self.was_maximized = False
        self._compact_dock = False
        QApplication.instance().styleHints().colorSchemeChanged.connect(self.system_theme_changed)
        self._connect_signals()
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.terminal.display_overflow.connect(self._monitor_display_overflow)
        self.terminal.source_history_evicted.connect(lambda: self.statusBar().showMessage(
            self.translator.text("Older port display history was removed from memory; file logs are unaffected."), 7000))
        self.terminal_emulator.display_overflow.connect(self._terminal_display_overflow)
        self.terminal_emulator.history_trimmed.connect(self._terminal_history_trimmed)
        self.oscilloscope.plot_data_overflow.connect(self._plot_data_overflow)
        self.oscilloscope.processing_error.connect(
            lambda error: self._report_receive_batch_error("oscilloscope", error))
        self.terminal.clear_requested.connect(self._flush_pending_before_monitor_clear)
        self.terminal.monitor_cleared.connect(self.recent.clear)
        self.logger.error_occurred.connect(self._on_log_error)
        self._receive_timer.start()
        self._plot_counters_timer.start()
        self._on_tab_changed(self.tabs.currentIndex())
        self._refresh_ports()
        self._apply_settings(self.settings)
        self._ports_timer.start()
        self.translator.language_changed.connect(self._language_changed)
        self._retranslate()
        self._system("Embedded Serial Studio ready.")

    def showEvent(self, event):
        super().showEvent(event)
        theme.native_frame(self)

    def system_theme_changed(self, *_):
        if self.settings.theme == "System":
            theme.apply(self, "System")

    def preferences(self):
        dialog = Preferences(self)
        dialog.exec()
        dialog.deleteLater()

    def close_drawer(self):
        if self.drawer.widget() is not None:
            self.connection_dock.widget().setWidget(self.drawer.takeWidget())
            self.drawer.hide()

    def toggle_connections(self):
        if self.drawer.widget() is not None:
            self.close_drawer()
        elif self.width() < 1080:
            self.drawer.setWidget(self.connection_dock.widget().takeWidget())
            self.drawer.setFixedHeight(self.workspace.height())
            self.drawer.setGeometry(0, 0, 282, self.workspace.height())
            self.drawer.show()
            self.drawer.raise_()
        else:
            self.connection_dock.setVisible(self.connection_dock.isHidden())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, "_compact_dock"):
            return
        if self.width() >= 1080:
            self.close_drawer()
        elif self.drawer.isVisible():
            self.drawer.setFixedHeight(self.workspace.height())
        if self.width() < 1080 and not self.connection_dock.isHidden():
            self._compact_dock = True
            self.connection_dock.hide()
        elif self.width() >= 1080 and self._compact_dock:
            self._compact_dock = False
            self.connection_dock.show()

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showMaximized() if self.was_maximized else self.showNormal()
        else:
            self.was_maximized = self.isMaximized()
            self.showFullScreen()

    def _create_menu(self) -> None:
        self.file_menu = self.menuBar().addMenu("&File")
        self.save_profile_action = QAction("Save Profile…", self); self.save_profile_action.triggered.connect(self._save_profile)
        self.load_profile_action = QAction("Load Profile…", self); self.load_profile_action.triggered.connect(self._load_profile)
        self.save_log_action = QAction("Select Log File…", self); self.save_log_action.setShortcut(QKeySequence.Save); self.save_log_action.triggered.connect(self._select_log)
        self.quit_action = QAction("Exit", self); self.quit_action.triggered.connect(self.close)
        self.file_menu.addAction("Open log folder", self._open_log_folder)
        self.file_menu.addAction("Log settings", lambda: log_options.configure(self))
        self.file_menu.addActions([self.save_profile_action, self.load_profile_action, self.save_log_action]); self.file_menu.addSeparator(); self.file_menu.addAction(self.quit_action)
        self.serial_menu = self.menuBar().addMenu("&Serial")
        self.toggle_action = QAction("Open / Close", self); self.toggle_action.setShortcut("Ctrl+O"); self.toggle_action.triggered.connect(self._toggle_selected_serial)
        self.clear_action = QAction("Clear Monitor", self); self.clear_action.setShortcut("Ctrl+L"); self.clear_action.triggered.connect(self.terminal.clear)
        self.find_action = QAction("Find", self); self.find_action.setShortcut(QKeySequence.Find); self.find_action.triggered.connect(self.terminal.show_find)
        self.serial_menu.addActions([self.toggle_action, self.clear_action, self.find_action])
        self.cancel_tx = self.serial_menu.addAction("Cancel queued TX")
        self.cancel_tx.triggered.connect(self._cancel_tx)
        self.log_menu = self.menuBar().addMenu("&Logs")
        self.log_menu.addAction("Record JSONL…", self._record_jsonl)
        self.stop_recording = self.log_menu.addAction("Stop logging", self._stop_log)
        self.log_menu.aboutToShow.connect(lambda: self.stop_recording.setEnabled(self.logger.path is not None))
        self.log_menu.addAction("Export recent RX/TX (all ports)…", lambda: export_recent(self))
        self.log_menu.addAction("Import and replay…", self._import_log)
        self.log_menu.addSeparator()
        self.log_menu.addAction("Open log folder", self._open_log_folder)
        self.log_menu.addAction("Log settings", lambda: log_options.configure(self))
        self.settings_menu = self.menuBar().addMenu("&Settings")
        self.settings_menu.addAction("Preferences", self.preferences).setShortcut("Ctrl+,")
        self.settings_menu.addAction("Reset navigation order", lambda: self.nav.restore_order([]))
        self.settings_menu.addAction("Connection", self.toggle_connections)
        self.settings_menu.addAction("Full screen (Ctrl+Shift+F)", self.toggle_fullscreen).setShortcut("Ctrl+Shift+F")
        self.settings_menu.addSeparator()
        self.language_menu = self.settings_menu.addMenu("Language")
        self.settings_menu.addAction("Monitor font…", self.terminal.choose_font)
        self.settings_menu.addAction("Reset monitor font", lambda: self.terminal.apply_font(""))
        self.english_action = QAction("English", self, checkable=True); self.chinese_action = QAction("简体中文", self, checkable=True)
        self.english_action.triggered.connect(lambda: self.translator.set_language("en")); self.chinese_action.triggered.connect(lambda: self.translator.set_language("zh_CN"))
        self.language_menu.addActions([self.english_action, self.chinese_action])
        self.help_menu = self.menuBar().addMenu("&Help")
        self.github_action = self.help_menu.addAction("View project on GitHub", self._open_github)
        for number in range(1, 13):
            action = QAction(f"Multi Send F{number}", self); action.setShortcut(f"F{number}")
            action.triggered.connect(lambda _checked=False, key=f"F{number}": self.multi_send.trigger_shortcut(key))
            self.addAction(action)

    def _connect_signals(self) -> None:
        self.terminal.send_requested.connect(self._send)
        self.terminal.input_source_combo.currentIndexChanged.connect(self._monitor_source_changed)
        self.terminal.send_target_combo.currentIndexChanged.connect(self._send_target_changed)
        self.terminal.input.history_previous.connect(self._history_previous)
        self.terminal.input.history_next.connect(self._history_next)
        self.terminal_emulator.raw_send_requested.connect(self._send_raw)
        self.terminal_emulator.input_source_combo.currentIndexChanged.connect(self._terminal_source_changed)
        self.oscilloscope.input_source_combo.currentIndexChanged.connect(self._oscilloscope_source_changed)
        self.oscilloscope.input_source_combo.currentIndexChanged.connect(self._inspect_source)
        self.multi_send.send_requested.connect(self._send)
        self.auto_response.rules_changed.connect(self._sync_response_rules)
        self.auto_response.reset_counts_requested.connect(self._reset_response_counts)
        self.protocol_designer.configuration_changed.connect(self._apply_binary_protocol)

    def _add_listener(
        self,
        config: SerialConfig | None = None,
        auto_reconnect: bool = False,
        display_number: int | None = None,
    ) -> int:
        """Create a listener panel and manager with a stable, never-reused slot."""
        slot = len(self.serial_managers)
        active_numbers = {
            self._port_numbers[index] for index in self._active_slots
            if index < len(self._port_numbers) and self._port_numbers[index] is not None
        }
        if (not isinstance(display_number, int) or isinstance(display_number, bool)
                or display_number < 1 or display_number in active_numbers):
            display_number = self._next_port_number()
        manager = SerialManager()
        manager.set_external_port_monitoring(True)
        panel = SerialPanel()
        # New listeners may be added after startup or after a language switch.
        self.translator.apply(panel)
        self.serial_managers.append(manager)
        self.serial_panels.append(panel)
        self.port_counters.append(Counters())
        self._opening_ports.append(None)
        self._reconnect_delays.append(None)
        self._active_slots.append(slot)
        self._port_numbers.append(display_number)

        panel.set_ports(self._available_ports)
        if config is not None:
            panel.apply_config(config)
        else:
            used_ports = {
                self._port_for_slot(other_slot).strip().casefold()
                for other_slot in self._active_slots if other_slot != slot
            }
            unused_port = next((
                item.device for item in self._available_ports
                if item.device.strip().casefold() not in used_ports
            ), None)
            if unused_port is None:
                panel.port_combo.setCurrentIndex(-1)
            else:
                panel.port_combo.setCurrentIndex(panel.port_combo.findData(unused_port))
        panel.auto_reconnect.setChecked(auto_reconnect)
        manager.set_auto_reconnect(auto_reconnect)

        panel.refresh_requested.connect(self._refresh_ports)
        panel.open_requested.connect(lambda value, selected_slot=slot: self._open_serial(value, selected_slot))
        panel.close_requested.connect(manager.close)
        panel.clear_counters_requested.connect(lambda selected_slot=slot: self._clear_counters(selected_slot))
        panel.auto_reconnect_changed.connect(
            lambda enabled, selected_slot=slot: self._set_auto_reconnect(selected_slot, enabled))
        panel.port_combo.currentIndexChanged.connect(self._update_source_choices)
        manager.raw_received.connect(lambda data, source=slot: self.rtu.receive(source,data))
        manager.raw_received.connect(lambda data, source=slot: self.inspector.receive(source, data))
        manager.raw_received.connect(lambda data, selected_slot=slot: self._received(data, selected_slot))
        manager.raw_transmitted.connect(lambda data, selected_slot=slot: self._transmitted(data, selected_slot))
        manager.disconnected.connect(lambda _, source=slot: self._end_session(source))
        manager.connected.connect(lambda _, source=slot: self._end_session(source))
        manager.queue_full.connect(lambda source=slot: self._tx_overflow(source))
        manager.connected.connect(lambda port, selected_slot=slot: self._connected(port, selected_slot))
        manager.disconnected.connect(lambda port, selected_slot=slot: self._disconnected(port, selected_slot))
        manager.error_occurred.connect(lambda error, selected_slot=slot: self._serial_error(error, selected_slot))
        manager.reconnect_scheduled.connect(
            lambda delay, selected_slot=slot: self._reconnect_scheduled(delay, selected_slot))

        self.connection_tabs.addTab(panel, self._port_title(slot))
        panel.retranslate()
        self.connection_tabs.setCurrentWidget(panel)
        self.connection_stack.setCurrentWidget(self.connection_tabs)
        self._update_source_choices()
        self._sync_to_listener(slot)
        self._refresh_connection_ui()
        self._update_counters()
        return slot

    def _remove_listener_at(self, tab_index: int) -> None:
        if 0 <= tab_index < len(self._active_slots):
            self._remove_listener(self._active_slots[tab_index])

    def _remove_listener(self, slot: int) -> None:
        self._cancel_responses(slot)
        if slot not in self._active_listener_slots():
            return
        manager = self._serial_for(slot)
        if manager is None:
            return
        if manager.is_connected or self._opening_ports[slot] is not None:
            QMessageBox.information(
                self, self.translator.text("Connection"),
                self.translator.text("Close the port before removing this listener."),
            )
            return

        manager.set_auto_reconnect(False)
        self._reconnect_delays[slot] = None
        self._refresh_connection_ui()
        if not manager.shutdown(timeout_ms=1000):
            QMessageBox.warning(
                self, self.translator.text("Connection"),
                self.translator.text("The listener is still stopping; try removing it again shortly."),
            )
            return
        panel = self._panel_for(slot)
        if panel is not None:
            index = self.connection_tabs.indexOf(panel)
            if index >= 0:
                self.connection_tabs.removeTab(index)
            panel.deleteLater()
        manager.deleteLater()
        self.serial_managers[slot] = None
        self.serial_panels[slot] = None
        self._active_slots.remove(slot)
        self._port_numbers[slot] = None
        self._opening_ports[slot] = None
        self._reconnect_delays[slot] = None
        self.connection_stack.setCurrentWidget(
            self.connection_tabs if self._active_slots else self.empty_listeners_label)
        self._update_source_choices()
        self.terminal.forget_source(slot)
        self._refresh_connection_ui()
        self._update_counters()

    def _active_listener_slots(self) -> tuple[int, ...]:
        if hasattr(self, "_active_slots"):
            return tuple(self._active_slots)
        return tuple(range(min(len(self.serial_managers), len(self.serial_panels))))

    def _port_title(self, slot: int) -> str:
        return self.translator.text("Port {number}", number=self._port_number(slot))

    def _next_port_number(self) -> int:
        active_numbers = [
            self._port_numbers[slot] for slot in self._active_listener_slots()
            if slot < len(self._port_numbers) and self._port_numbers[slot] is not None
        ]
        return max(active_numbers, default=0) + 1

    def _port_number(self, slot: int) -> int:
        if 0 <= slot < len(self._port_numbers):
            number = self._port_numbers[slot]
            if number is not None:
                return number
        return slot + 1

    def _toggle_selected_serial(self) -> None:
        panel = self.connection_tabs.currentWidget()
        if panel is not None and hasattr(panel, "_toggle"):
            panel._toggle()

    def _on_tab_changed(self, index: int) -> None:
        """Keep expensive view work active only while its page is visible."""
        current = self.tabs.widget(index)
        self.tabs.updateGeometry()
        self.close_drawer()
        self.terminal.set_display_active(current is self.terminal)
        self.terminal_emulator.set_display_active(current is self.terminal_emulator)
        self.oscilloscope.set_view_active(current is self.oscilloscope)
        self.inspector.active(current is self.inspector)

    def _monitor_display_overflow(self, messages: int, byte_count: int) -> None:
        self.statusBar().showMessage(self.translator.text(
            "Monitor display backlog: dropped {messages} records / {bytes} bytes; logging and counters are preserved.",
            messages=messages, bytes=byte_count,
        ), 7000)

    def _terminal_display_overflow(self, char_count: int) -> None:
        self.statusBar().showMessage(self.translator.text(
            "Terminal display backlog: discarded {chars} characters; terminal state was resynchronized.",
            chars=char_count,
        ), 7000)

    def _terminal_history_trimmed(self, char_count: int) -> None:
        self.statusBar().showMessage(self.translator.text(
            "Terminal line limit: discarded {chars:,} older display characters; received data and logs are unaffected.",
            chars=char_count,
        ), 7000)

    def _plot_data_overflow(self, byte_count: int) -> None:
        self.statusBar().showMessage(self.translator.text(
            "Oscilloscope processing backlog: skipped {bytes} bytes; monitor and logging are preserved.",
            bytes=byte_count,
        ), 7000)

    def _refresh_ports(self) -> None:
        self._poll_all_ports()

    def _poll_all_ports(self) -> None:
        # Enumerate the operating system once per second, then share the result
        # with every listener instead of making every port worker rescan USB.
        ports = SerialManager.scan_ports()
        self._available_ports = list(ports)
        for slot in self._active_listener_slots():
            manager = self._serial_for(slot)
            if manager is not None:
                manager.update_available_ports(self._available_ports)
        self._ports_changed(self._available_ports)

    def _ports_changed(self, ports) -> None:
        self._available_ports = list(ports)
        for slot in self._active_listener_slots():
            panel = self._panel_for(slot)
            if panel is None:
                continue
            selected = self._port_for_slot(slot)
            panel.set_ports(list(ports), str(selected or ""))
        self._update_source_choices()

    def _reconnect_scheduled(self, delay_ms: int, slot: int = 0) -> None:
        if slot not in self._active_listener_slots():
            return
        self._reconnect_delays[slot] = delay_ms
        self._refresh_connection_ui()

    def _set_auto_reconnect(self, slot: int, enabled: bool) -> None:
        self._serial_for(slot).set_auto_reconnect(enabled)
        if not enabled:
            self._reconnect_delays[slot] = None
            self._refresh_connection_ui()

    def _serial_for(self, slot: int = 0) -> SerialManager:
        if 0 <= slot < len(self.serial_managers):
            return self.serial_managers[slot]
        return None

    def _panel_for(self, slot: int = 0) -> SerialPanel:
        if 0 <= slot < len(self.serial_panels):
            return self.serial_panels[slot]
        return None

    def _port_for_slot(self, slot: int) -> str:
        manager = self._serial_for(slot)
        panel = self._panel_for(slot)
        if manager is None or panel is None:
            return ""
        if manager.is_connected:
            return manager.port
        return self._opening_ports[slot] or str(panel.port_combo.currentData() or "")

    def _update_source_choices(self, *_args) -> None:
        choices: list[tuple[str, int]] = []
        for slot in self._active_listener_slots():
            port = self._port_for_slot(slot) or self.translator.text("Not selected")
            name = self._port_title(slot)
            choices.append((self.translator.text("{name} — {port}", name=name, port=port), slot))
        previous_target = self.terminal.send_target_combo.currentData()
        self.terminal.set_port_choices(choices)
        if (previous_target is not None and previous_target != self.terminal.send_target_combo.currentData()
                and self.terminal.timed_check.isChecked()):
            self.terminal.stop_timed_send()
            self.statusBar().showMessage(self.translator.text("Timed send stopped because the port changed."), 5000)
        self.terminal_emulator.set_input_sources(choices)
        self.oscilloscope.set_input_sources(choices)
        self._inspect_source()

    def _inspect_source(self):
        combo = self.oscilloscope.input_source_combo
        self.inspector.source(combo.currentData(), combo.currentText())
        self.rtu.source(combo.currentData(),combo.currentText())

    def _connection_selected(self, *_args) -> None:
        if self._syncing_source:
            return
        panel = self.connection_tabs.currentWidget()
        slot = next((index for index in self._active_listener_slots()
                     if self._panel_for(index) is panel), None)
        if slot is not None:
            self._sync_to_listener(slot)

    def _select_listener(self, slot) -> None:
        if self._syncing_source or slot not in self._active_listener_slots():
            return
        panel = self._panel_for(slot)
        if panel is not None:
            self.connection_tabs.setCurrentWidget(panel)
            self._sync_to_listener(slot)

    def _sync_to_listener(self, slot: int) -> None:
        if self._syncing_source or slot not in self._active_listener_slots():
            return
        monitor = self.terminal.input_source_combo
        index = monitor.findData(slot)
        if index < 0:
            return
        self.terminal.switch_display_source(slot)
        self._syncing_source = True
        try:
            for combo in (monitor, self.terminal.send_target_combo,
                          self.terminal_emulator.input_source_combo,
                          self.oscilloscope.input_source_combo):
                index = combo.findData(slot)
                if index >= 0:
                    combo.setCurrentIndex(index)
        finally:
            self._syncing_source = False

    def _monitor_source_changed(self, *_args) -> None:
        if self._syncing_source:
            return
        slot = self.terminal.input_source_combo.currentData()
        self.terminal.switch_display_source(slot)
        if slot != TerminalWidget.ALL_PORTS:
            self._select_listener(slot)

    def _send_target_changed(self, *_args) -> None:
        if self.terminal.timed_check.isChecked():
            self.terminal.stop_timed_send()
            self.statusBar().showMessage(self.translator.text("Timed send stopped because the port changed."), 5000)
        self._select_listener(self.terminal.send_target_combo.currentData())

    def _terminal_source_changed(self, *_args) -> None:
        self.terminal_emulator.clear()
        self._select_listener(self.terminal_emulator.input_source_combo.currentData())

    def _oscilloscope_source_changed(self, *_args) -> None:
        self.oscilloscope.clear()
        self._select_listener(self.oscilloscope.input_source_combo.currentData())

    def _open_serial(self, config: object, slot: int = 0) -> None:
        if slot not in self._active_listener_slots():
            return
        if isinstance(config, Exception):
            self._error(str(config), slot); return
        assert isinstance(config, SerialConfig)
        if self._opening_ports[slot] is not None:
            return
        for other_slot in self._active_listener_slots():
            manager = self._serial_for(other_slot)
            if manager is None:
                continue
            other_port = (
                manager.port if manager.is_connected
                else self._opening_ports[other_slot]
                or (manager.reconnect_port if self._reconnect_delays[other_slot] is not None else "")
            )
            if other_slot != slot and other_port == config.port:
                self._error(self.translator.text(
                    "Port {port} is already open in {name}.", port=config.port,
                    name=self._port_title(other_slot),
                ), slot)
                return
        try:
            config.validate()
            self._opening_ports[slot] = config.port
            self._reconnect_delays[slot] = None
            manager = self._serial_for(slot)
            if manager is None:
                return
            manager.open(config)
        except ValueError as exc:
            self._opening_ports[slot] = None
            self._error(self.translator.text(str(exc)), slot)

    def _end_session(self,slot):
        if slot==self.rtu.slot:
            self.rtu.stop()
        self._cancel_responses(slot)
        if self.oscilloscope.input_source_combo.currentData()==slot:
            self.inspector.reset_stream()

    def _tx_overflow(self, slot):
        if self.terminal.send_target_combo.currentData() == slot:
            self.terminal.stop_timed_send()
        self.statusBar().showMessage(self._port_title(slot)+" · "+self.translator.text("TX full, send rejected"), 5000)

    def _cancel_tx(self):
        self.rtu.stop()
        slot = self.terminal.send_target_combo.currentData()
        if slot in self._active_listener_slots():
            self.terminal.stop_timed_send()
            self._serial_for(slot).cancel_pending()
            self._cancel_responses(slot)
            self.statusBar().showMessage(self.translator.text("Pending TX cancelled"),3000)

    def _serial_error(self, text: str, slot: int = 0) -> None:
        manager = self._serial_for(slot)
        if manager is None:
            return
        if not manager.is_connected:
            self._opening_ports[slot] = None
        self._error(text, slot)

    def _send(self, text: str, hex_mode: bool, ending: str, slot: int | None = None) -> None:
        target_slot = self.terminal.send_target_combo.currentData() if slot is None else slot
        if target_slot not in self._active_listener_slots():
            self.statusBar().showMessage(self.translator.text("Add a listener before sending."), 5000)
            return
        manager = self._serial_for(target_slot)
        if manager is None or not manager.is_connected:
            self.terminal.stop_timed_send()
            self._error(self.translator.text("{name} is not connected.", name=self.translator.text(
                "Port {number}", number=target_slot + 1)), target_slot)
            return
        try:
            encoding = self.terminal.tx_encoding.currentText()
            errors = self.terminal.error_policy.currentText()
            payload = PayloadBuilder.build(text, hex_mode, ending, encoding, errors)
            manager.write(payload)
            self.history.add(text)
        except (EncodingError, KeyError) as exc: self._error(str(exc), target_slot)

    def _send_raw(self, payload: bytes) -> None:
        if payload:
            target_slot = self.terminal.send_target_combo.currentData()
            if target_slot not in self._active_listener_slots():
                self.statusBar().showMessage(self.translator.text("Add a listener before sending."), 5000)
                return
            manager = self._serial_for(target_slot)
            if manager is not None and manager.is_connected:
                manager.write(payload)
            else:
                self._error(self.translator.text("{name} is not connected.", name=self.translator.text(
                    "Port {number}", number=target_slot + 1)), target_slot)

    def _history_previous(self) -> None:
        self.terminal.input.setPlainText(self.history.previous(self.terminal.input.toPlainText()))
        self.terminal.input.moveCursor(QTextCursor.End)

    def _history_next(self) -> None:
        self.terminal.input.setPlainText(self.history.next())
        self.terminal.input.moveCursor(QTextCursor.End)

    def _received(self, data: bytes, slot: int = 0) -> None:
        if not data:
            return
        if slot not in self._active_listener_slots():
            return
        self.counters.rx_bytes += len(data); self.counters.rx_packets += 1
        self.port_counters[slot].rx_bytes += len(data); self.port_counters[slot].rx_packets += 1
        decoded = self._decode_rx_at_arrival(data)
        if self.response_engine.enabled:
            if slot == 0:
                self._evaluate_auto_response(data, decoded)
            else:
                self._evaluate_auto_response(data, decoded, slot)
        message = SerialMessage(datetime.now(), MessageDirection.RX, data, self._serial_for(slot).port, decoded)
        if self._receive_batcher.add(message):
            self._flush_pending_messages()

    def _transmitted(self, data: bytes, slot: int = 0) -> None:
        if not data:
            return
        if slot not in self._active_listener_slots():
            return
        self.counters.tx_bytes += len(data); self.counters.tx_packets += 1
        self.port_counters[slot].tx_bytes += len(data); self.port_counters[slot].tx_packets += 1
        decoded = self._decode_tx_at_arrival(data)
        message = SerialMessage(datetime.now(), MessageDirection.TX, data, self._serial_for(slot).port, decoded)
        if self._receive_batcher.add(message):
            self._flush_pending_messages()

    def _decode_rx_at_arrival(self, data: bytes) -> str:
        return self._decode_with_raw_fallback(
            data, self.terminal.rx_encoding.currentText(), "RX")

    def _decode_tx_at_arrival(self, data: bytes) -> str:
        return self._decode_with_raw_fallback(
            data, self.terminal.tx_encoding.currentText(), "TX")

    def _decode_with_raw_fallback(self, data: bytes, encoding: str, direction: str) -> str:
        errors = self.terminal.error_policy.currentText()
        try:
            return EncodingManager.decode(data, encoding, errors)
        except EncodingError:
            # Strict text decoding must never prevent the authoritative byte
            # record from reaching the monitor, auto-response, plot, or logger.
            key = (direction, encoding)
            if key not in self._decode_warning_keys:
                self._decode_warning_keys.add(key)
                self.statusBar().showMessage(
                    self.translator.text(
                        "Could not decode {direction} data as {encoding}; raw bytes were preserved.",
                        direction=direction, encoding=encoding,
                    ),
                    5000,
                )
            return EncodingManager.decode(data, encoding, "replace")

    def _flush_pending_before_monitor_clear(self) -> None:
        self._flush_pending_messages(include_monitor=False)
        self._clear_display_backlog_status()

    def _flush_pending_messages(
        self,
        *,
        include_monitor: bool = True,
        include_secondary_views: bool = True,
    ) -> None:
        messages = self._receive_batcher.drain()
        if not messages:
            return

        if include_monitor:
            try:
                visible = self._messages_for_view_source(messages, self.terminal)
                if visible:
                    self.terminal.enqueue_many(visible)
            except Exception as exc:
                self._report_receive_batch_error("monitor", exc)

        received = [message for message in messages if message.direction is MessageDirection.RX]
        if received and include_secondary_views:
            oscilloscope_messages = self._messages_for_view_source(received, self.oscilloscope)
            try:
                if oscilloscope_messages:
                    self.oscilloscope.enqueue_data(b"".join(message.raw_data for message in oscilloscope_messages))
            except Exception as exc:
                self._report_receive_batch_error("oscilloscope", exc)
            terminal_messages = self._messages_for_view_source(received, self.terminal_emulator)
            try:
                if terminal_messages:
                    self.terminal_emulator.enqueue_text("".join(message.decoded_text or "" for message in terminal_messages))
            except Exception as exc:
                self._report_receive_batch_error("terminal", exc)

        for message in messages:
            self.recent.append(message)
            try:
                if not self.logger.write(message):
                    self._update_log_failure_status()
            except Exception as exc:
                self._report_receive_batch_error("logger", exc)

        try:
            self._update_counters()
        except Exception as exc:
            self._report_receive_batch_error("counters", exc)

    def _messages_for_view_source(self, messages: list[SerialMessage], view) -> list[SerialMessage]:
        source_combo = getattr(view, "input_source_combo", None)
        if source_combo is None:
            return messages
        slot = source_combo.currentData()
        if slot == TerminalWidget.ALL_PORTS:
            return messages
        if slot not in self._active_listener_slots():
            return []
        port = self._port_for_slot(slot)
        return [message for message in messages if message.port == port]

    def _clear_display_backlog_status(self) -> None:
        message = self.statusBar().currentMessage()
        backlog_prefixes = (
            "Monitor display backlog:", "Terminal display backlog:",
            "Oscilloscope processing backlog:",
            "监视器显示积压：", "终端显示积压：", "示波器解析积压：", "数据绘图解析积压：",
        )
        if message.startswith(backlog_prefixes):
            self.statusBar().clearMessage()

    def _report_receive_batch_error(self, component: str, error: Exception) -> None:
        logging.getLogger(__name__).error(
            "Receive batch %s consumer failed: %s", component, error,
            exc_info=(type(error), error, error.__traceback__),
        )
        self.statusBar().showMessage(f"Receive {component} error: {error}", 7000)

    def _on_log_error(self, code: str) -> None:
        detail = self.logger.last_error_detail
        if code == "queue_full":
            messages, byte_count = self.logger.rejected_counts
            source = "Logging queue full: rejected {messages} records / {bytes} bytes."
            text = self.translator.text(source, messages=messages, bytes=byte_count)
        elif code == "open_failed":
            text = self.translator.text("Could not open log: {error}", error=detail)
        elif code == "write_failed":
            text = self.translator.text("Log write failed: {error}", error=detail)
        else:
            text = self.translator.text("Log shutdown timed out: {error}", error=detail)
        self._error(text)

    def _update_log_failure_status(self) -> None:
        rejected_messages, rejected_bytes = self.logger.rejected_counts
        detail = self.logger.last_error_detail
        if rejected_messages:
            message = self.translator.text(
                "Logging queue full: rejected {messages} records / {bytes} bytes.",
                messages=rejected_messages, bytes=rejected_bytes,
            )
        else:
            message = self.translator.text("Log write failed: {error}", error=detail or "No further details.")
        self.statusBar().showMessage(message, 10_000)

    def _cancel_responses(self, slot=None):
        for timer, source in list(self._delays.items()):
            if slot is None or source == slot:
                timer.stop()
                timer.deleteLater()
                del self._delays[timer]
        for source in list(self._framers):
            if slot is None or source == slot:
                self._framers.pop(source)
                timer = self._gaps.pop(source, None)
                if timer:
                    timer.stop()
                    timer.deleteLater()
        if slot is not None:
            self.response_engine.forget(slot)

    def _sync_response_rules(self) -> None:
        self._cancel_responses()
        rules = self.auto_response.rules()
        valid_rules = []
        for index, rule in enumerate(rules):
            try:
                self.response_engine.validate_rule(rule)
                self.auto_response.set_rule_status(index, "Ready" if rule.enabled else "Disabled", True)
                valid_rules.append(rule)
            except (ValueError, EncodingError) as exc:
                rule.enabled = False
                self.auto_response.set_rule_status(index, str(exc), False)
                valid_rules.append(rule)
        previous = self.response_engine.rules
        for index, rule in enumerate(valid_rules):
            if index < len(previous) and self._same_response_rule(rule, previous[index]):
                rule.trigger_count = previous[index].trigger_count
        self.response_engine.set_rules(valid_rules)
        self.response_engine.enabled = self.auto_response.enable_engine.isChecked()
        self._frame_options = self.auto_response.framing_config()
        if self._frame_options["mode"] == "Markers":
            try:
                for key in ("head","tail"):
                    marker = bytes.fromhex(self._frame_options[key])
                    if not 1 <= len(marker) <= 128:
                        raise ValueError
                    self._frame_options[key] = marker
            except ValueError:
                self.response_engine.enabled = False
                self.auto_response.status.setText(self.translator.text("Invalid HEX"))
        if self.response_engine.enabled:
            self.auto_response.status.setText(self.translator.text("Running"))
        self.response_engine.maximum_rate = self.auto_response.maximum_rate.value()
        self.response_engine.loop_window_ms = self.auto_response.loop_window.value()
        self.auto_response.update_counts(valid_rules)

    @staticmethod
    def _same_response_rule(left, right) -> bool:
        fields = ("enabled", "name", "match_type", "match_pattern", "response",
                  "response_type", "delay_ms", "encoding", "cooldown_ms")
        return all(getattr(left, field) == getattr(right, field) for field in fields)

    def _evaluate_auto_response(self, data: bytes, decoded: str, slot: int = 0) -> None:
        options = self._frame_options
        mode = options["mode"]
        if mode == "Raw":
            self._match_frame(data, decoded, slot)
            return
        if slot not in self._framers:
            markers = mode == "Markers"
            self._framers[slot] = Framer(mode, options["size"],
                options["head"] if markers else b"", options["tail"] if markers else b"")
        for frame in self._framers[slot].feed(data):
            self._match_frame(frame, self._decode_rx_at_arrival(frame), slot)
        if mode == "Idle":
            if slot not in self._gaps:
                timer = self._gaps[slot] = QTimer(self)
                timer.setSingleShot(True)
                timer.timeout.connect(lambda: self._idle_ready(slot))
            self._gaps[slot].start(options["gap"])

    def _idle_ready(self, slot):
        if slot in self._framers:
            data = self._framers[slot].idle_frame()
            if data:
                self._match_frame(data, self._decode_rx_at_arrival(data), slot)

    def _match_frame(self, data, decoded, slot):
        try:
            decisions = self.response_engine.evaluate(data, decoded, slot=slot)
        except (ValueError, EncodingError) as exc:
            self._error(f"Auto response error: {exc}", slot); return
        for decision in decisions:
            callback = lambda payload=decision.payload, source_slot=slot: self._send_response_payload(payload, source_slot)
            if decision.delay_ms:
                if len(self._delays) >= 2048:
                    self.statusBar().showMessage(self.translator.text("Too many delayed replies"), 3000)
                    continue
                timer = QTimer(self)
                timer.setSingleShot(True)
                self._delays[timer] = slot
                timer.timeout.connect(lambda t=timer, fn=callback: self._fire_delay(t, fn))
                timer.start(decision.delay_ms)
            else:
                callback()
            self.auto_response.set_rule_status(decision.rule_index, "Triggered", True)
        if decisions:
            self.auto_response.update_counts(self.response_engine.rules)

    def _fire_delay(self, timer, callback):
        if self._delays.pop(timer, None) is not None:
            timer.deleteLater()
            if self.response_engine.enabled:
                callback()

    def _send_response_payload(self, payload: bytes, slot: int = 0) -> None:
        manager = self._serial_for(slot)
        if manager is not None and manager.is_connected:
            if manager.write(payload) is not False:
                self.response_engine.record_sent(payload, slot=slot)

    def _reset_response_counts(self) -> None:
        self.response_engine.reset_runtime()
        self.auto_response.update_counts(self.response_engine.rules)

    def _apply_binary_protocol(self, config) -> None:
        try:
            self.oscilloscope.set_binary_config(config)
            self.inspector.configure(config)
            self.replay.configure(config)
            self._system(f"Binary protocol applied: {config.payload_size} payload bytes.")
        except ValueError as exc:
            self._error(f"Binary protocol error: {exc}")

    def _update_protocol_counters(self) -> None:
        counters = self.oscilloscope.binary_counters()
        if counters is not None: self.protocol_designer.set_runtime_counters(*counters)

    def _connected(self, port: str, slot: int = 0) -> None:
        manager = self._serial_for(slot)
        panel = self._panel_for(slot)
        if manager is None or panel is None or slot not in self._active_listener_slots():
            if manager is not None:
                manager.close()
            return
        self._opening_ports[slot] = None
        self._flush_pending_messages()
        if self.terminal.discard_pending_for_port(port):
            self.statusBar().showMessage(self.translator.text(
                "Skipped queued display data from {port}; file logging is preserved.", port=port), 5000)
        if self.terminal_emulator.input_source_combo.currentData() == slot:
            self.terminal_emulator.discard_pending()
        if self.oscilloscope.input_source_combo.currentData() == slot:
            self.oscilloscope.discard_pending()
        self._reconnect_delays[slot] = None
        connected_config = getattr(manager, "last_config", None)
        if isinstance(connected_config, SerialConfig):
            panel.apply_config(connected_config)
        panel.set_connected(True)
        try:
            config = panel.config()
        except ValueError:
            config = SerialConfig(port=port)
        frame = f"{config.data_bits}{config.parity[:1]}{config.stop_bits:g}"
        panel.set_status(self.translator.text("Connected — {port} @ {baud}  {frame}", port=port, baud=config.baudrate, frame=frame))
        if self.settings.log_enabled and self.logger.path is None:
            path = log_options.session_path(self.config_manager.config_dir / "logs",self.settings)
            try: self.logger.start(path)
            except OSError as exc: self._error(f"Cannot start log: {exc}", slot)
        self._system(f"Connected to {port} @ {config.baudrate}.", slot, port)
        self._ports_changed(manager.scan_ports())
        self._refresh_connection_ui()

    def _disconnected(self, port: str, slot: int = 0) -> None:
        self._opening_ports[slot] = None
        self._flush_pending_messages()
        if self.terminal.discard_pending_for_port(port):
            self.statusBar().showMessage(self.translator.text(
                "Skipped queued display data from {port}; file logging is preserved.", port=port), 5000)
        if self.terminal_emulator.input_source_combo.currentData() == slot:
            self.terminal_emulator.discard_pending()
        if self.oscilloscope.input_source_combo.currentData() == slot:
            self.oscilloscope.discard_pending()
        panel = self._panel_for(slot)
        if panel is None:
            return
        panel.set_connected(False)
        self._reconnect_delays[slot] = None
        if not any(
            manager.is_connected for index in self._active_listener_slots()
            if (manager := self._serial_for(index)) is not None
        ):
            self.logger.stop()
        if self.terminal.send_target_combo.currentData() == slot:
            self.terminal.stop_timed_send()
        # Keep each view's explicit source selection stable across disconnects.
        # Auto-switching to the still-connected port strands the user's original
        # selection when that port reconnects alongside another active port.
        panel.set_status(self.translator.text("Disconnected"))
        self._system(f"Disconnected from {port or 'serial port'}.", slot, port)
        self._ports_changed(SerialManager.scan_ports())
        self._refresh_connection_ui()

    def _error(self, text: str, slot: int = 0) -> None:
        port = self._port_for_slot(slot)
        message = SerialMessage(datetime.now(), MessageDirection.ERROR, b"", port, text)
        if self._messages_for_view_source([message], self.terminal) or not port:
            self.terminal.enqueue(message)
        self.statusBar().showMessage(text, 7000)

    def _system(self, text: str, slot: int = 0, port: str | None = None) -> None:
        manager = self._serial_for(slot)
        message = SerialMessage(datetime.now(), MessageDirection.SYSTEM, b"", port or (manager.port if manager else ""), text)
        if not message.port or self._messages_for_view_source([message], self.terminal):
            self.terminal.enqueue(message)

    def _clear_counters(self, slot: int | None = None) -> None:
        if slot is None:
            for counters in self.port_counters:
                counters.clear()
        else:
            self.port_counters[slot].clear()
        self.counters.rx_bytes = sum(counters.rx_bytes for counters in self.port_counters)
        self.counters.tx_bytes = sum(counters.tx_bytes for counters in self.port_counters)
        self.counters.rx_packets = sum(counters.rx_packets for counters in self.port_counters)
        self.counters.tx_packets = sum(counters.tx_packets for counters in self.port_counters)
        self.rate_meter.reset(); self._update_counters(); self._update_rates()

    def _update_counters(self) -> None:
        for slot in self._active_listener_slots():
            panel = self._panel_for(slot)
            counters = self.port_counters[slot]
            if panel is not None:
                panel.set_counters(counters.rx_bytes, counters.tx_bytes, counters.rx_packets, counters.tx_packets)
        c = self.counters
        self.status_counts.setText(self.translator.text("RX: {rx:,} B  TX: {tx:,} B", rx=c.rx_bytes, tx=c.tx_bytes))

    def _refresh_connection_ui(self) -> None:
        status_parts = []
        for slot in self._active_listener_slots():
            panel = self._panel_for(slot)
            manager = self._serial_for(slot)
            if panel is None or manager is None:
                continue
            panel.set_connected(manager.is_connected)
            panel.set_reconnecting(self._reconnect_delays[slot] is not None)
            if manager.is_connected:
                config = panel.config()
                status = self.translator.text("{port} @ {baud}", port=manager.port, baud=config.baudrate)
            elif self._reconnect_delays[slot] is not None:
                status = self.translator.text("Reconnecting — {port}", port=manager.reconnect_port)
            else:
                status = self.translator.text("Disconnected")
            panel.set_status(status)
            name = self._port_title(slot)
            status_parts.append(self.translator.text("{name}: {status}", name=name, status=status))
        if not status_parts:
            self.status_connection.setText(self.translator.text("No serial listeners"))
            self.status_connection.setToolTip("")
        elif len(status_parts) <= 3:
            self.status_connection.setText("  |  ".join(status_parts))
            self.status_connection.setToolTip("  |  ".join(status_parts))
        else:
            connected_count = sum(
                1 for slot in self._active_listener_slots()
                if (manager := self._serial_for(slot)) is not None and manager.is_connected
            )
            self.status_connection.setText(self.translator.text(
                "{connected}/{total} listeners connected", connected=connected_count, total=len(status_parts)))
            self.status_connection.setToolTip("  |  ".join(status_parts))

    def _open_log_folder(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        path = self.logger.path or self.logger.volume_info[0]
        folder = path.parent if path else self.config_manager.config_dir/"logs"
        try:
            folder.mkdir(exist_ok=True,parents=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        except OSError as exc:
            self.statusBar().showMessage(str(exc),5000)

    def _update_rates(self) -> None:
        path, size, free = self.logger.volume_info
        active = self.logger.path and path
        parts = []
        sizes = (self._serial_for(s).pending_bytes for s in self._active_listener_slots())
        pending = sum(size for size in sizes if isinstance(size, int))
        if pending:
            parts.append(f"TX Q {pending} B")
        low = active and free is not None and free < 512*1048576
        if active:
            parts.append(f"LOG {path.suffix[1:].upper()} {size/1048576:.2f} MiB")
            if low:
                parts.append(self.translator.text("Low disk space"))
        self.storage_status.setText("   ".join(parts))
        self.storage_status.setToolTip(str(path) if active else "")
        self.storage_status.setStyleSheet("color:"+theme.tone("red") if low else "")
        rx_rate, tx_rate = self.rate_meter.update(self.counters.rx_bytes, self.counters.tx_bytes)
        self.status_rates.setText(self.translator.text("RX Rate: {rx}  TX Rate: {tx}", rx=self._format_rate(rx_rate), tx=self._format_rate(tx_rate)))

    def _language_changed(self, language: str) -> None:
        self.settings.language = language; self._retranslate()

    def _retranslate(self) -> None:
        self.translator.apply(self)
        self.terminal.clear_button.setToolTip(self.translator.text(
            "Clear visible monitor content and queued monitor display data; saved file logs are preserved."
        ))
        for index, key in enumerate(("Monitor", "Terminal", "Multi Send", "Auto Response", "Data Plot", "Protocol", "Frames", "Replay", "Toolbox")):
            self.tabs.setTabText(index, self.translator.text(key))
        self.nav.refresh()
        self.terminal.input.setPlaceholderText(self.translator.text("Enter text or hexadecimal bytes…"))
        self.oscilloscope.retranslate()
        self.inspector.refresh()
        self.replay.translate()
        self.rtu.translate()
        for row in range(self.auto_response.table.rowCount()):
            item = self.auto_response.table.item(row, 5)
            source = item.data(Qt.UserRole)
            if source:
                item.setText(self.translator.text(source))
                item.setToolTip(item.text())
        for index, slot in enumerate(self._active_listener_slots()):
            self.connection_tabs.setTabText(index, self._port_title(slot))
            panel = self._panel_for(slot)
            if panel is not None:
                panel.retranslate()
        self.english_action.setChecked(self.translator.language == "en"); self.chinese_action.setChecked(self.translator.language == "zh_CN")
        self._update_source_choices()
        self._update_counters(); self._update_rates(); self._refresh_connection_ui()

    @staticmethod
    def _format_rate(value: float) -> str:
        if value >= 1024 * 1024: return f"{value / (1024 * 1024):.2f} MB/s"
        if value >= 1024: return f"{value / 1024:.2f} KB/s"
        return f"{value:.0f} B/s"

    def _open_github(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        url = "https://github.com/ShizukuWhite/embedded-serial-studio"
        if not QDesktopServices.openUrl(QUrl(url)):
            QMessageBox.information(self, "GitHub", url)

    def _record_jsonl(self):
        tr = self.translator.text
        name, _ = QFileDialog.getSaveFileName(
            self, tr("Record JSONL…"), datetime.now().strftime("capture_%Y%m%d_%H%M%S.jsonl"),
            tr("Raw Bytes JSON Lines (*.jsonl)"))
        if not name:
            return
        path = Path(name)
        if not path.suffix:
            path = path.with_suffix(".jsonl")
        if path.suffix.lower() != ".jsonl" or path.exists():
            QMessageBox.warning(self, tr("Logging"), tr("Choose a new .jsonl file"))
            return
        self._flush_pending_messages()
        self.logger.start(path, LogFormat.RAW_JSONL)
        self.statusBar().showMessage(tr("Recording to {path}", path=path), 8000)

    def _stop_log(self):
        self._flush_pending_messages()
        path = self.logger.path
        if self.logger.stop(wait=True):
            self.statusBar().showMessage(self.translator.text("Log saved to {path}", path=path), 8000)
        else:
            QMessageBox.warning(self, self.translator.text("Logging"), self.logger.last_error_detail)

    def _import_log(self):
        name, _ = QFileDialog.getOpenFileName(self, self.translator.text("Import and replay…"),
                                              "", "JSON Lines (*.jsonl)")
        if name:
            self.tabs.setCurrentWidget(self.replay)
            self.replay.load(Path(name))

    def _select_log(self) -> None:
        text_filter = self.translator.text("Text Log (*.txt)")
        raw_filter = self.translator.text("Raw Bytes JSON Lines (*.jsonl)")
        filters = f"{text_filter};;{raw_filter}"
        name, selected_filter = QFileDialog.getSaveFileName(
            self, self.translator.text("Select log file"), "communication.txt", filters)
        if name:
            is_raw = selected_filter == raw_filter
            path = Path(name).with_suffix(".jsonl" if is_raw else ".txt")
            try:
                self._flush_pending_messages()
                self.logger.start(path, LogFormat.RAW_JSONL if is_raw else LogFormat.TEXT)
                self._system(f"Logging to {path}")
            except OSError as exc: self._error(f"Cannot open log: {exc}")

    def _save_profile(self) -> None:
        name, _ = QFileDialog.getSaveFileName(self, self.translator.text("Save profile"), "profile.json", "JSON (*.json)")
        if name:
            try: self.config_manager.save_profile(Path(name), self._collect_settings())
            except OSError as exc: self._error(f"Cannot save profile: {exc}")

    def _load_profile(self) -> None:
        name, _ = QFileDialog.getOpenFileName(self, self.translator.text("Load profile"), "", "JSON (*.json)")
        if name:
            try: self.settings = self.config_manager.load_profile(Path(name)); self._apply_settings(self.settings)
            except ValueError as exc: self._error(str(exc))

    def _collect_settings(self) -> AppSettings:
        self.settings.navigation_order = self.nav.order.copy()
        self.settings.monitor_font = self.terminal.monitor_font
        listener_specs = []
        seen_ports: set[str] = set()
        for slot in self._active_listener_slots():
            panel = self._panel_for(slot)
            if panel is None:
                continue
            try:
                config = panel.stored_config()
            except ValueError:
                continue
            port = config.port.strip()
            port_key = port.casefold()
            if not port or port_key in seen_ports:
                continue
            seen_ports.add(port_key)
            listener_specs.append({
                "serial": config.to_dict(),
                "auto_reconnect": panel.auto_reconnect.isChecked(),
                "number": self._port_number(slot),
            })
        self.settings.serial_ports = listener_specs
        legacy_configs = [
            (SerialConfig.from_dict(item["serial"]), bool(item["auto_reconnect"]))
            for item in listener_specs[:2]
        ]
        self.settings.serial = legacy_configs[0][0] if legacy_configs else SerialConfig(port="")
        self.settings.serial_secondary = legacy_configs[1][0] if len(legacy_configs) > 1 else SerialConfig(port="")
        self.settings.auto_reconnect = legacy_configs[0][1] if legacy_configs else False
        self.settings.auto_reconnect_secondary = legacy_configs[1][1] if len(legacy_configs) > 1 else False
        self.settings.display_mode = self.terminal.display_mode.currentText()
        self.settings.rx_encoding = self.terminal.rx_encoding.currentText()
        self.settings.tx_encoding = self.terminal.tx_encoding.currentText()
        self.settings.error_policy = self.terminal.error_policy.currentText()
        self.settings.line_ending = self.terminal.ending_combo.currentText()
        self.settings.timestamp = self.terminal.timestamp_check.isChecked()
        self.settings.auto_scroll = self.terminal.auto_scroll_check.isChecked()
        self.settings.window_geometry = base64.b64encode(self.saveGeometry().data()).decode("ascii")
        self.settings.window_state = base64.b64encode(self.saveState().data()).decode("ascii")
        self.settings.timed_interval_ms = self.terminal.interval_spin.value()
        self.settings.send_history = self.history.entries
        self.settings.multi_send = self.multi_send.commands()
        self.settings.terminal_local_echo = self.terminal_emulator.local_echo.currentText()
        self.settings.terminal_enter = self.terminal_emulator.enter_mode.currentText()
        self.settings.terminal_ansi = self.terminal_emulator.ansi_check.isChecked()
        self.settings.terminal_auto_scroll = self.terminal_emulator.auto_scroll_check.isChecked()
        self.settings.include_filter = self.terminal.filter_edit.text()
        self.settings.exclude_filter = self.terminal.hide_edit.text()
        self.settings.highlight_words = self.terminal.highlight_edit.text()
        self.settings.framing = self.auto_response.framing_config()
        self.settings.auto_response_enabled = self.auto_response.enable_engine.isChecked()
        self.settings.auto_response_rules = self.auto_response.rules()
        self.settings.maximum_response_rate = self.auto_response.maximum_rate.value()
        self.settings.response_loop_window_ms = self.auto_response.loop_window.value()
        self.settings.plot_parser = self.oscilloscope.parser_combo.currentData()
        self.settings.plot_sample_rate = self.oscilloscope.sample_rate.value()
        self.settings.plot_time_window = self.oscilloscope.time_window.currentText()
        self.settings.plot_x_mode = self.oscilloscope.x_mode.currentData()
        self.settings.plot_auto_scale = self.oscilloscope.auto_scale.isChecked()
        self.settings.plot_signal_mode = self.oscilloscope.signal_mode.currentData()
        self.settings.plot_follow_latest = self.oscilloscope.follow_latest.isChecked()
        self.settings.plot_zero_line = self.oscilloscope.zero_line_check.isChecked()
        self.settings.plot_stack_digital = self.oscilloscope.stack_digital.isChecked()
        self.settings.plot_y_min = self.oscilloscope.y_min.value()
        self.settings.plot_y_max = self.oscilloscope.y_max.value()
        self.settings.plot_channels = self.oscilloscope.channel_settings()
        draft = self.protocol_designer.config()
        try:
            draft.validate()
        except ValueError:
            draft = self.inspector.config
        self.settings.binary_protocol = draft
        self.settings.language = self.translator.language
        self.settings.ui_layout_version = 1
        return self.settings

    def _apply_settings(self, settings: AppSettings) -> None:
        self.nav.restore_order(settings.navigation_order)
        theme.apply(self, settings.theme, force=True)
        self.terminal.apply_font(settings.monitor_font)
        self.logger.volume_limit = log_options.policy(settings)["size"]*1048576
        # Profiles replace the configured listener set. Stable slot IDs mean
        # late callbacks from retired managers cannot target newly added ports.
        for slot in tuple(self._active_listener_slots()):
            manager = self._serial_for(slot)
            panel = self._panel_for(slot)
            if manager is not None:
                manager.set_auto_reconnect(False)
                manager.shutdown(timeout_ms=1000)
                manager.deleteLater()
            if panel is not None:
                index = self.connection_tabs.indexOf(panel)
                if index >= 0:
                    self.connection_tabs.removeTab(index)
                panel.deleteLater()
            self.terminal.forget_source(slot)
            self.serial_managers[slot] = None
            self.serial_panels[slot] = None
            self._port_numbers[slot] = None
        self._active_slots.clear()

        listener_specs = list(settings.serial_ports)
        if not listener_specs:
            for config, reconnect in (
                (settings.serial, settings.auto_reconnect),
                (settings.serial_secondary, settings.auto_reconnect_secondary),
            ):
                if config.port:
                    listener_specs.append({
                        "serial": config.to_dict(),
                        "auto_reconnect": reconnect,
                        "number": len(listener_specs) + 1,
                    })
        seen_ports: set[str] = set()
        for item in listener_specs:
            try:
                config = SerialConfig.from_dict(item.get("serial", {}))
                port = config.port.strip()
                port_key = port.casefold()
                if not port or port_key in seen_ports:
                    continue
                seen_ports.add(port_key)
                self._add_listener(
                    config, bool(item.get("auto_reconnect", False)), item.get("number"))
            except (AttributeError, TypeError, ValueError):
                continue
        self.connection_stack.setCurrentWidget(
            self.connection_tabs if self._active_slots else self.empty_listeners_label)
        self.terminal.display_mode.setCurrentText(settings.display_mode)
        self.terminal.rx_encoding.setCurrentText(settings.rx_encoding)
        self.terminal.tx_encoding.setCurrentText(settings.tx_encoding)
        self.terminal.error_policy.setCurrentText(settings.error_policy)
        self.terminal.ending_combo.setCurrentText(settings.line_ending); self.terminal.timestamp_check.setChecked(settings.timestamp)
        self.terminal.auto_scroll_check.setChecked(settings.auto_scroll)
        self.terminal.interval_spin.setValue(settings.timed_interval_ms)
        self.multi_send.set_commands(settings.multi_send)
        self.terminal_emulator.local_echo.setCurrentText(settings.terminal_local_echo)
        self.terminal_emulator.enter_mode.setCurrentText(settings.terminal_enter)
        self.terminal_emulator.ansi_check.setChecked(settings.terminal_ansi)
        self.terminal_emulator.auto_scroll_check.setChecked(settings.terminal_auto_scroll)
        self.terminal.filter_edit.setText(settings.include_filter)
        self.terminal.hide_edit.setText(settings.exclude_filter)
        self.terminal.highlight_edit.setText(settings.highlight_words)
        self.auto_response.restore_framing(settings.framing)
        self.auto_response.set_rules(settings.auto_response_rules)
        self.auto_response.maximum_rate.setValue(settings.maximum_response_rate)
        self.auto_response.loop_window.setValue(settings.response_loop_window_ms)
        self.auto_response.enable_engine.setChecked(settings.auto_response_enabled)
        self._sync_response_rules()
        self.protocol_designer.set_config(settings.binary_protocol)
        self.oscilloscope.set_binary_config(settings.binary_protocol)
        self.inspector.configure(settings.binary_protocol)
        self.replay.configure(settings.binary_protocol)
        parser_index = self.oscilloscope.parser_combo.findData(settings.plot_parser)
        if parser_index >= 0: self.oscilloscope.parser_combo.setCurrentIndex(parser_index)
        self.oscilloscope.sample_rate.setValue(settings.plot_sample_rate)
        self.oscilloscope.time_window.setCurrentText(settings.plot_time_window)
        axis_index = self.oscilloscope.x_mode.findData(settings.plot_x_mode)
        if axis_index >= 0: self.oscilloscope.x_mode.setCurrentIndex(axis_index)
        self.oscilloscope.auto_scale.setChecked(settings.plot_auto_scale)
        mode_index = self.oscilloscope.signal_mode.findData(settings.plot_signal_mode)
        if mode_index >= 0: self.oscilloscope.signal_mode.setCurrentIndex(mode_index)
        self.oscilloscope.follow_latest.setChecked(settings.plot_follow_latest)
        self.oscilloscope.zero_line_check.setChecked(settings.plot_zero_line)
        self.oscilloscope.stack_digital.setChecked(settings.plot_stack_digital)
        self.oscilloscope.y_min.setValue(settings.plot_y_min)
        self.oscilloscope.y_max.setValue(settings.plot_y_max)
        self.oscilloscope.apply_channel_settings(settings.plot_channels)
        self._update_source_choices()
        self.translator.language = settings.language if settings.language in ("en", "zh_CN") else "en"
        if hasattr(self, "english_action"): self._retranslate()
        try:
            if settings.window_geometry: self.restoreGeometry(base64.b64decode(settings.window_geometry))
            if settings.window_state: self.restoreState(base64.b64decode(settings.window_state))
        except (ValueError, TypeError): pass
        if settings.ui_layout_version < 1:
            if settings.window_geometry and not self.isMaximized() and self.width() > 1100:
                self.resize(1100, self.height())
            settings.ui_layout_version = 1

    def closeEvent(self, event: QCloseEvent) -> None:
        if hasattr(self,"replay"):
            self.rtu.stop()
            self.replay.rewind()
        if hasattr(self,"_delays"):
            self._cancel_responses()
        try: self.config_manager.save(self._collect_settings())
        except OSError as exc:
            QMessageBox.warning(self, "Settings", f"Could not save settings: {exc}")
        managers = getattr(self, "serial_managers", None)
        if managers is None:
            managers = [getattr(self, "serial", None)]
        for manager in managers:
            if manager is not None:
                manager.shutdown()
        if QCoreApplication.instance() is not None:
            QCoreApplication.processEvents()
        self._flush_pending_messages()
        if not self.logger.shutdown(timeout_ms=2000):
            detail = self.logger.last_error_detail or "The writer did not stop in time."
            QMessageBox.warning(
                self, self.translator.text("Logging"),
                self.translator.text("Could not finish writing log: {error}", error=detail),
            )
        event.accept()

