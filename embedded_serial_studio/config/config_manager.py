"""JSON-backed application settings and profile persistence."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import logging
from pathlib import Path
from typing import Any

from embedded_serial_studio.serial_comm.serial_config import SerialConfig
from embedded_serial_studio.sending.models import MultiSendCommand
from embedded_serial_studio.response.response_rule import AutoResponseRule
from embedded_serial_studio.protocol.binary_config import BinaryProtocolConfig

LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class AppSettings:
    serial: SerialConfig = field(default_factory=lambda: SerialConfig(port=""))
    serial_secondary: SerialConfig = field(default_factory=lambda: SerialConfig(port=""))
    # One entry per configured listener: {"serial": SerialConfig dict,
    # "auto_reconnect": bool, "number": stable display number}.
    serial_ports: list[dict[str, Any]] = field(default_factory=list)
    rx_encoding: str = "UTF-8"
    tx_encoding: str = "UTF-8"
    error_policy: str = "replace"
    display_mode: str = "Text"
    monitor_font: str = ""
    line_ending: str = "CRLF"
    timestamp: bool = True
    auto_scroll: bool = True
    log_enabled: bool = True
    theme: str = "System"
    appearance_version: int = 1
    navigation_order: list[str] = field(default_factory=list)
    timed_interval_ms: int = 1000
    send_history: list[str] = field(default_factory=list)
    multi_send: list[MultiSendCommand] = field(default_factory=list)
    terminal_local_echo: str = "Off"
    terminal_enter: str = "CRLF"
    terminal_ansi: bool = True
    terminal_auto_scroll: bool = True
    include_filter: str = ""
    exclude_filter: str = ""
    highlight_words: str = "ERROR,WARNING,FAIL,OK"
    framing: dict = field(default_factory=dict)
    log_policy: dict = field(default_factory=dict)
    auto_response_enabled: bool = False
    auto_response_rules: list[AutoResponseRule] = field(default_factory=list)
    maximum_response_rate: int = 20
    response_loop_window_ms: int = 1500
    plot_parser: str = "ASCII Line"
    plot_sample_rate: int = 1000
    plot_time_window: str = "10"
    plot_x_mode: str = "Time"
    plot_auto_scale: bool = True
    plot_signal_mode: str = "Analog"
    plot_follow_latest: bool = True
    plot_zero_line: bool = True
    plot_stack_digital: bool = True
    plot_y_min: float = -1.0
    plot_y_max: float = 1.0
    plot_capacity: int = 100000
    plot_channels: dict[str, dict[str, object]] = field(default_factory=dict)
    binary_protocol: BinaryProtocolConfig = field(default_factory=BinaryProtocolConfig)
    auto_reconnect: bool = False
    auto_reconnect_secondary: bool = False
    language: str = "en"
    ui_layout_version: int = 0
    window_geometry: str = ""
    window_state: str = ""

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        if not self.serial_ports:
            # Preserve programmatic callers and profiles created before the
            # dynamic listener list was introduced.
            legacy_ports = []
            for config, auto_reconnect in (
                (self.serial, self.auto_reconnect),
                (self.serial_secondary, self.auto_reconnect_secondary),
            ):
                if config.port:
                    legacy_ports.append({
                        "serial": asdict(config),
                        "auto_reconnect": auto_reconnect,
                        "number": len(legacy_ports) + 1,
                    })
            value["serial_ports"] = legacy_ports
        value["schema_version"] = 11
        return value

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppSettings":
        if not isinstance(data, dict):
            raise ValueError("Settings root must be a JSON object.")
        result = cls()
        for attr in ("framing","log_policy"):
            if isinstance(data.get(attr), dict):
                setattr(result, attr, data[attr])
        if isinstance(data.get("serial"), dict):
            result.serial = SerialConfig.from_dict(data["serial"])
        if isinstance(data.get("serial_secondary"), dict):
            result.serial_secondary = SerialConfig.from_dict(data["serial_secondary"])
        if isinstance(data.get("serial_ports"), list):
            seen_ports: set[str] = set()
            used_numbers: set[int] = set()
            for item in data["serial_ports"]:
                if not isinstance(item, dict) or not isinstance(item.get("serial"), dict):
                    continue
                try:
                    config = SerialConfig.from_dict(item["serial"])
                except (TypeError, ValueError):
                    continue
                port = config.port.strip()
                port_key = port.casefold()
                if not port or port_key in seen_ports:
                    continue
                seen_ports.add(port_key)
                number = item.get("number")
                if not isinstance(number, int) or isinstance(number, bool) or number < 1 or number in used_numbers:
                    number = max(used_numbers, default=0) + 1
                used_numbers.add(number)
                result.serial_ports.append({
                    "serial": config.to_dict(),
                    "auto_reconnect": bool(item.get("auto_reconnect", False)),
                    "number": number,
                })
        else:
            # Migrate configured ports from the fixed A/B schema. Empty legacy
            # placeholders are intentionally not turned into listeners.
            seen_ports: set[str] = set()
            for config_name, reconnect_name in (
                ("serial", "auto_reconnect"),
                ("serial_secondary", "auto_reconnect_secondary"),
            ):
                config = getattr(result, config_name)
                port_key = config.port.strip().casefold()
                if port_key and port_key not in seen_ports:
                    seen_ports.add(port_key)
                    result.serial_ports.append({
                        "serial": config.to_dict(),
                        "auto_reconnect": bool(data.get(reconnect_name, False)),
                        "number": len(result.serial_ports) + 1,
                    })
        if isinstance(data.get("multi_send"), list):
            result.multi_send = [MultiSendCommand.from_dict(item) for item in data["multi_send"] if isinstance(item, dict)]
        if isinstance(data.get("auto_response_rules"), list):
            result.auto_response_rules = [AutoResponseRule.from_dict(item) for item in data["auto_response_rules"] if isinstance(item, dict)]
        if isinstance(data.get("binary_protocol"), dict):
            try:
                candidate = BinaryProtocolConfig.from_dict(data["binary_protocol"])
                candidate.validate()
                result.binary_protocol = candidate
            except (ValueError,TypeError,AttributeError,KeyError) as exc:
                LOGGER.warning("Invalid binary protocol, using defaults: %s", exc)
        for name in (
            "rx_encoding", "tx_encoding", "error_policy", "display_mode", "monitor_font",
            "line_ending", "timestamp", "auto_scroll", "log_enabled", "theme",
            "window_geometry", "window_state",
            "timed_interval_ms", "send_history", "terminal_local_echo", "terminal_enter",
            "terminal_ansi", "terminal_auto_scroll", "include_filter", "exclude_filter", "highlight_words",
            "auto_response_enabled", "maximum_response_rate", "response_loop_window_ms",
            "plot_parser", "plot_sample_rate", "plot_time_window", "plot_x_mode",
            "plot_auto_scale", "plot_signal_mode", "plot_follow_latest",
            "plot_zero_line", "plot_stack_digital", "plot_y_min", "plot_y_max",
            "plot_capacity", "plot_channels",
            "auto_reconnect",
            "auto_reconnect_secondary",
            "language",
            "ui_layout_version",
        ):
            if name in data:
                setattr(result, name, data[name])
        order = data.get("navigation_order")
        if isinstance(order, list):
            result.navigation_order = [key for key in order if isinstance(key, str)]
        if data.get("appearance_version") != 1 or result.theme not in ("Light", "Dark", "System"):
            result.theme = "System"
        return result


class ConfigManager:
    def __init__(self, config_dir: Path | None = None) -> None:
        self.config_dir = config_dir or Path.home() / ".embedded_serial_studio"
        self.path = self.config_dir / ("settings.json" if config_dir else "settings-1.0-preview.json")
        self.legacy = self.config_dir / "settings.json"
        previous = self.config_dir / "settings-0.9.json"
        if not config_dir and previous.exists():
            self.legacy = previous

    def load(self) -> AppSettings:
        path = self.path if self.path.exists() else self.legacy
        if not path.exists():
            return AppSettings()
        try:
            return AppSettings.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            LOGGER.warning("Invalid settings file %s: %s", self.path, exc)
            return AppSettings()

    def save(self, settings: AppSettings) -> None:
        self._write_json(self.path, settings.to_dict())

    def save_profile(self, path: Path, settings: AppSettings) -> None:
        self._write_json(path, settings.to_dict())

    def load_profile(self, path: Path) -> AppSettings:
        try:
            return AppSettings.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid profile: {exc}") from exc

    @staticmethod
    def _write_json(path: Path, data: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)
