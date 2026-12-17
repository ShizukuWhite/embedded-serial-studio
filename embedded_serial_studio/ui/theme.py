"""Shared color roles for Qt styles, custom painting and protocol views."""
import re
import sys
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette, QTextCursor
from PySide6.QtWidgets import QApplication, QWidget, QTableWidget

# Light, dark
ROLES = {
    "canvas": ("#eff3f6", "#10161d"), "surface": ("#ffffff", "#18212b"),
    "input": ("#ffffff", "#111922"), "bar": ("#f9fbfc", "#141c25"),
    "hover": ("#e6edf2", "#243140"), "text": ("#182d40", "#e2eaf1"),
    "muted": ("#506579", "#a4b6c6"), "soft": ("#748598", "#8295a8"),
    "line": ("#d8e1e7", "#2b3948"), "edge": ("#c6d2dd", "#3a4a5b"),
    "accent": ("#006e67", "#54d4c1"), "fill": ("#087d73", "#116e66"),
    "press": ("#085e59", "#19857a"), "tint": ("#d9f2ed", "#153a3b"),
    "blue": ("#225ba5", "#83b9ff"), "info": ("#e3effc", "#1d314b"),
    "red": ("#b73043", "#ff8999"), "amber": ("#945315", "#f2bb78"),
    "green": ("#17764d", "#70d8a3"), "violet": ("#6543a6", "#c7a5ff")
}


def dark():
    return bool(QApplication.instance().property("essDark"))


def tone(name):
    return ROLES[name][dark()]


def css(template):
    return re.sub(r"@(\w+)", lambda m: tone(m[1]), template)


def local(widget, template):
    widget.setProperty("essCss", template)
    widget.setStyleSheet(css(template))


def foreground(item, role):
    item.setData(Qt.UserRole + 30, role)
    item.setForeground(QColor(tone(role)))


def recolor(doc, colors):
    if doc.isEmpty():
        return
    edits = []
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            fragment = it.fragment()
            fmt = fragment.charFormat()
            color = colors.get(fmt.foreground().color().name())
            if color:
                fmt.setForeground(QColor(color))
                edits.append((fragment.position(), fragment.length(), fmt))
            it += 1
        block = block.next()
    cursor = QTextCursor(doc)
    cursor.beginEditBlock()
    for start, length, fmt in edits:
        cursor.setPosition(start)
        cursor.setPosition(start + length, QTextCursor.KeepAnchor)
        cursor.setCharFormat(fmt)
    cursor.endEditBlock()


def native_frame(widget):
    """Keep native snapping and resizing. Windows chooses the maximized frame."""
    if sys.platform != "win32" or QApplication.platformName() != "windows":
        return
    if sys.getwindowsversion().build < 22000:
        return
    import ctypes
    hwnd = ctypes.c_void_p(int(widget.winId()))
    # DWMWA_WINDOW_CORNER_PREFERENCE = DWMWCP_ROUNDSMALL, immersive dark title bar.
    for attribute, value in ((33, 3), (20, int(dark()))):
        preference = ctypes.c_int(value)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, attribute, ctypes.byref(preference), ctypes.sizeof(preference))


def apply(window, mode, force=False):
    app = QApplication.instance()
    is_dark = mode == "Dark" or (mode == "System" and app.styleHints().colorScheme() == Qt.ColorScheme.Dark)
    changed = app.property("essDark") != is_dark
    if not (changed or force):
        return
    app.setProperty("essDark", is_dark)
    if changed:
        palette = app.style().standardPalette()
        for key, role in {
            "Window":"canvas", "WindowText":"text", "Base":"input", "AlternateBase":"bar",
            "Text":"text", "Button":"surface", "ButtonText":"text", "Highlight":"fill",
            "ToolTipBase":"bar", "ToolTipText":"text", "PlaceholderText":"soft", "Link":"blue"
        }.items():
            palette.setColor(getattr(QPalette, key), QColor(tone(role)))
        palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
        app.setPalette(palette)
        app.setStyleSheet(stylesheet(is_dark))
    for widget in window.findChildren(QWidget):
        template = widget.property("essCss")
        if template:
            widget.setStyleSheet(css(template))
        if isinstance(widget, QTableWidget):
            for row in range(widget.rowCount()):
                for col in range(widget.columnCount()):
                    item = widget.item(row, col)
                    if item and (role := item.data(Qt.UserRole + 30)):
                        item.setForeground(QColor(tone(role)))
    window.terminal.refresh_colors()
    window.terminal_emulator.refresh_colors()
    for chart in (window.oscilloscope, window.replay.plot):
        chart.refresh_colors()
    window.inspector.refresh()
    window.replay.frames.refresh()
    window.nav.refresh()
    if window.isVisible():
        native_frame(window)
        for dialog in window.findChildren(QWidget):
            if dialog.isWindow() and dialog.isVisible() and dialog.objectName() == "preferences":
                native_frame(dialog)
    window.update()


def stylesheet(is_dark):
    from embedded_serial_studio.app.application import resource_path
    def icon(name):
        return resource_path("resources/" + name + ".svg").as_posix()
    colors = re.sub(r"@(\w+)", lambda m: ROLES[m[1]][is_dark], STYLE)
    return (colors.replace("__CHECK__", icon("check"))
            .replace("__CLOSE__", icon("close")).replace("__DOWN__", icon("chevron-down")).replace("__UP__", icon("chevron-up")))


STYLE = """
QWidget { background: @canvas; color: @text; font-size: 9.5pt; selection-color: white; selection-background-color: @fill; }
QLabel, QCheckBox, QRadioButton {background: transparent;}
QMenuBar, QStatusBar, QDockWidget, QToolBar, QFrame#nav, QWidget#connections { background: @surface; }
QMenuBar {padding: 1px 6px; border-bottom: 1px solid @line;}
QMenuBar::item {padding: 5px 10px; background:transparent;}
QMenuBar::item:selected, QMenu::item:selected {background:@tint; color:@accent;}
QMenu, QToolTip {background:@surface; color:@text; padding:5px; border:1px solid @edge;}
QMenu::item {padding:7px 28px 7px 18px;}
QMenu::separator {background:@line; height:1px; margin:4px;}
QToolBar {border:none; spacing:0px; padding:0px;}
QFrame#nav {border-bottom:1px solid @line;}
QToolButton[nav="true"] {background:transparent; color:@muted; border:none; border-bottom:3px solid transparent; padding:3px 0 2px;}
QToolButton[nav="true"]:hover {background:@hover; color:@text;}
QToolButton[nav="true"]:checked {background:@tint; color:@accent; border-bottom:3px solid @accent; font-weight:600;}
QToolButton[nav="true"]:focus {border-bottom:3px solid @accent;}
QToolButton#brand {font-size:14pt; font-weight:700; color:@accent; padding:0 8px;}
QMainWindow::separator, QSplitter::handle {width:3px; height:3px; background:@line;}
QMainWindow::separator:hover, QSplitter::handle:hover {background:@accent;}
QDockWidget::title {background:@bar; padding:6px 12px; font-weight:600;}
QStatusBar {border-top:1px solid @line; padding:2px 6px;}
QStatusBar::item {border:none;}
QStatusBar QLabel {color:@muted; font-size:9pt; padding:1px 6px;}
QLabel#muted {color:@muted;}
QLabel#heading {font-weight:600; font-size:12pt;}
QLabel#portStatus {color:@accent; padding:5px 0; font-weight:600;}
QLineEdit, QComboBox, QAbstractSpinBox, QPlainTextEdit, QTextEdit {
    background:@input; color:@text; border:1px solid @edge; border-radius:5px; padding:4px 8px;
}
QComboBox QLineEdit, QAbstractSpinBox QLineEdit {border:none; background:transparent; padding:0;}
QComboBox, QAbstractSpinBox, QLineEdit {min-height:21px;}
QAbstractSpinBox {max-height:21px;}
QComboBox, QAbstractSpinBox {padding-right:26px;}
QComboBox:hover, QAbstractSpinBox:hover, QLineEdit:hover {border-color:@soft;}
QComboBox:focus, QAbstractSpinBox:focus, QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {border-color:@accent;}
QComboBox:disabled, QAbstractSpinBox:disabled, QLineEdit:disabled, QPushButton:disabled {background:@canvas; color:@soft; border-color:@line;}
QComboBox::drop-down {subcontrol-origin:padding; subcontrol-position:top right; width:24px; border:none;}
QComboBox::down-arrow, QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {image:url(__DOWN__); width:12px; height:12px;}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {image:url(__UP__); width:12px; height:12px;}
QSpinBox::up-button, QDoubleSpinBox::up-button {subcontrol-origin:padding; subcontrol-position:top right; width:22px; border-left:1px solid @line;}
QSpinBox::down-button, QDoubleSpinBox::down-button {subcontrol-origin:padding; subcontrol-position:bottom right; width:22px; border-left:1px solid @line;}
QComboBox QAbstractItemView {background:@surface; color:@text; border:1px solid @edge; padding:4px; outline:0;}
QCheckBox {spacing:6px; padding:2px 0;}
QCheckBox::indicator, QTableWidget::indicator {width:15px; height:15px; border:1px solid @soft; border-radius:4px; background:@input;}
QCheckBox::indicator:checked, QTableWidget::indicator:checked {background:@fill; border-color:@fill; image:url(__CHECK__);}
QCheckBox::indicator:hover {border-color:@accent;}
QPushButton {background:@surface; border:1px solid @edge; border-radius:5px; padding:4px 10px; min-height:21px; color:@text;}
QPushButton:hover {background:@hover; border-color:@soft;}
QPushButton:focus, QPushButton:pressed {border-color:@accent;}
QPushButton[accent="true"]:enabled {background:@fill; border-color:@fill; color:white; font-weight:600;}
QPushButton[accent="true"]:hover:enabled {background:@press;}
QPushButton[choice="true"]:checked {border-color:@accent; background:@tint; color:@accent; font-weight:600;}
QTabWidget::pane {border:1px solid @line; background:@canvas;}
QTabWidget#pages::pane {border:0;}
QTabBar::tab {background:@bar; color:@muted; padding:7px 10px; border-bottom:2px solid transparent;}
QTabBar::tab:selected {color:@accent; background:@tint; border-bottom-color:@accent;}
QGroupBox, QFrame#panel {background:@surface; border:1px solid @line; border-radius:7px; }
QGroupBox {margin-top:13px; padding:10px 6px 5px; font-weight:600;}
QGroupBox::title {subcontrol-origin:margin; left:9px; padding:0 5px; color:@muted; background:@canvas;}
QLabel#responseStatus {background:@hover; color:@muted; border-radius:4px; padding:3px 9px;}
QLabel#responseStatus[running="true"] {background:@tint; color:@accent;}
QTableWidget {background:@surface; alternate-background-color:@bar; gridline-color:@line; border:1px solid @line; border-radius:5px;}
QTableWidget::item {padding:4px; border-bottom:1px solid @line;}
QTableWidget::item:selected {background:@tint; color:@text;}
QHeaderView::section, QTableCornerButton::section {background:@bar; color:@muted; border:0; border-bottom:1px solid @edge; padding:6px 5px; font-weight:600;}
QScrollBar:vertical {width:11px; background:@canvas;}
QScrollBar:horizontal {height:11px; background:@canvas;}
QScrollBar::handle {background:@edge; border-radius:3px; margin:2px; min-height:25px; min-width:25px;}
QScrollBar::handle:hover {background:@soft;}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {background:none; border:none;}
QPlainTextEdit#monitor {padding:10px; border-color:@edge; border-radius:8px;}
QPlainTextEdit#monitor:focus {border-color:@accent;}
QPlainTextEdit#composer {border-radius:7px;}
QFrame#panel, QTableWidget, QGroupBox {border-radius:7px;}
QMenu, QMenuBar::item, QMenu::item {border-radius:5px;}
QToolButton[nav="true"] {border-top-left-radius:6px; border-top-right-radius:6px;}
QTabWidget::pane {border-radius:6px;}
QTabBar::tab {border-top-left-radius:5px; border-top-right-radius:5px;}
QTabBar::tab:hover {background:@hover;}
QTabBar::tab:selected {background:@tint;}
QFrame#fontPanel {border:1px solid @line; border-radius:8px; background:@surface;}
QPushButton#send {border-radius:7px;}
QScrollArea#drawer {border:1px solid @edge; border-right:3px solid @accent; background:@surface;}
QTabBar::close-button {image:url(__CLOSE__); width:14px; height:14px; border-radius:3px;}
QTabBar::close-button:hover {background:@edge;}
"""
