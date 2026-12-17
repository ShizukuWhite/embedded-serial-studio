"""Workspace navigation with original line icons."""
from PySide6.QtCore import Qt, QSize, QByteArray, QEvent
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QLabel, QFrame, QHBoxLayout, QSizePolicy, QToolButton, QToolBar
from .theme import tone

PATHS = (
    "M3 4h18v13H3z M8 21h8m-4-4v4 M6 11h3l2-4 3 7 1-3h3",
    "M3 4h18v16H3z M7 9l3 3-3 3m6 0h4",
    "M3 6h10M3 12h7M3 18h10M14 9l7 3-7 3z",
    "M3 9l5-5m-5 5 5 5M3 9h11q7 0 7 7v3",
    "M2 13h4l3-9 5 16 3-10 2 3h3",
    "M4 5h16M4 12h16M4 19h16M8 3v4m8 3v4M10 17v4",
    "M7 4H3v16h4m10-16h4v16h-4M8 9v6m4-6v6m4-6v6",
    "M3 8a9 9 0 1 1 0 8M3 3v5h5M10 8l6 4-6 4z",
    "M3 7h18v13H3zM8 7V4h8v3M3 12h18m-10-1v3h2v-3",
    "M3 4h7v6H3zM14 14h7v6h-7zM6 10v7h8m3-3V7h-7",
)
BRAND = "M1 13h5l3-10 5 18 3-11 2 3h4"
GEAR = "M10 2h4l.6 2.8 2.1 1.1 2.7-.8 2 3.5-2.1 2.1v2.6l2.1 2.1-2 3.5-2.7-.8-2.1 1.1L14 22h-4l-.6-2.8-2.1-1.1-2.7.8-2-3.5 2.1-2.1v-2.6L2.6 8.6l2-3.5 2.7.8 2.1-1.1zM15.5 12a3.5 3.5 0 1 0-7 0 3.5 3.5 0 1 0 7 0"
EXPAND = "M3 9V3h6M15 3h6v6M3 15v6h6m6 0h6v-6"
PANEL = "M3 4h18v16H3zM9 4v16"


def icon(path, color):
    data = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="{path}"/></svg>'
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(QByteArray(data.encode())).render(painter)
    painter.end()
    return QIcon(pix)


PAGE_KEYS = ("monitor", "terminal", "multi_send", "auto_response", "plot",
             "protocol", "frames", "replay", "toolbox", "modbus_rtu")


class PageButton(QToolButton):
    """Keep ordinary clicks intact until the pointer crosses the drag threshold."""
    def __init__(self, nav):
        super().__init__(nav)
        self.nav = nav
        self.origin = None
        self.cancelled = False

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.cancelled = False
            self.origin = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.cancelled:
            return
        if self.origin is not None and event.buttons() & Qt.LeftButton:
            pos = event.position().toPoint()
            if self.nav.dragged is self or abs(pos.x() - self.origin.x()) >= QApplication.startDragDistance():
                self.setDown(False)
                self.nav.preview(self, self.mapTo(self.nav, pos))
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.cancelled:
                self.cancelled = False
                return
            if self.nav.dragged is self:
                self.nav.finish(self.mapTo(self.nav, event.position().toPoint()))
                return
            self.origin = None
        super().mouseReleaseEvent(event)


class Navigation(QFrame):
    def __init__(self, window):
        super().__init__()
        self.setObjectName("nav")
        self.owner = window
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        bar = QToolBar(window)
        bar.setObjectName("workspaceNav")
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.toggleViewAction().setVisible(False)
        window.addToolBar(bar)
        bar.addWidget(self)
        self.setFixedHeight(59)
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 0, 8, 1)
        row.setSpacing(2)
        self.buttons = []
        self.order = list(PAGE_KEYS)
        self.dragged = None
        self.ghost = QLabel(self)
        self.indicator = QFrame(self)
        for overlay in (self.ghost, self.indicator):
            overlay.setAttribute(Qt.WA_TransparentForMouseEvents)
            overlay.hide()

        def button(width=0):
            b = QToolButton() if width else PageButton(self)
            b.setProperty("nav", True)
            b.setIconSize(QSize(20, 20))
            b.setCursor(Qt.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Fixed if width else QSizePolicy.Ignored, QSizePolicy.Expanding)
            if width:
                b.setFixedWidth(width)
            row.addWidget(b, 0 if width else 1)
            return b

        self.logo = button(96)
        self.logo.setObjectName("brand")
        self.logo.setText("ESS")
        self.logo.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.logo.clicked.connect(lambda: window.tabs.setCurrentIndex(0))
        self.panel = button(36)
        self.panel.clicked.connect(window.toggle_connections)
        for i in range(window.tabs.count()):
            b = button()
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.clicked.connect(lambda _, n=i: window.tabs.setCurrentIndex(n))
            self.buttons.append(b)
        self.full = button(36)
        self.full.clicked.connect(window.toggle_fullscreen)
        self.options = button(40)
        self.options.clicked.connect(window.preferences)
        window.tabs.currentChanged.connect(self.select)
        self.refresh()

    def restore_order(self, saved):
        self.finish()
        keys = saved if isinstance(saved, list) else []
        self.order = list(dict.fromkeys([key for key in keys if key in PAGE_KEYS] + list(PAGE_KEYS)))
        layout = self.layout()
        for i, key in enumerate(self.order):
            button = self.buttons[PAGE_KEYS.index(key)]
            layout.removeWidget(button)
            layout.insertWidget(i + 2, button, 1)
        layout.activate()
        self.fit()

    def destination(self, pos):
        if not self.rect().adjusted(0, -12, 0, 12).contains(pos):
            return None
        buttons = [self.buttons[PAGE_KEYS.index(key)] for key in self.order]
        if pos.x() < buttons[0].x() or pos.x() > buttons[-1].geometry().right():
            return None
        return min(range(len(buttons)), key=lambda i: abs(buttons[i].geometry().center().x() - pos.x()))

    def preview(self, button, pos):
        if self.dragged is None:
            self.dragged = button
            self.ghost.setStyleSheet("background:" + tone("surface") + ";border-radius:5px")
            self.ghost.setPixmap(button.grab())
            self.ghost.resize(button.size())
            self.ghost.show()
            self.ghost.raise_()
            button.setCursor(Qt.ClosedHandCursor)
            QApplication.instance().installEventFilter(self)
        index = self.destination(pos)
        self.ghost.move(max(0, min(self.width() - button.width(), pos.x() - button.origin.x())), 0)
        self.indicator.hide()
        if index is not None:
            target = self.buttons[PAGE_KEYS.index(self.order[index])]
            if target is not button:
                x = target.geometry().left() - 2 if target.x() < button.x() else target.geometry().right()
                self.indicator.setGeometry(x, 6, 3, self.height() - 12)
                self.indicator.setStyleSheet("background:" + tone("accent"))
                self.indicator.show()
                self.indicator.raise_()

    def eventFilter(self, obj, event):
        if self.dragged is not None:
            if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
                self.finish()
                return True
            if event.type() == QEvent.ApplicationDeactivate:
                self.finish()
        return super().eventFilter(obj, event)

    def finish(self, pos=None):
        button = self.dragged
        if button is None:
            return
        QApplication.instance().removeEventFilter(self)
        self.dragged = None
        button.cancelled = pos is None
        button.origin = None
        button.setDown(False)
        button.setCursor(Qt.PointingHandCursor)
        self.ghost.hide()
        self.indicator.hide()
        if pos is not None:
            index = self.destination(pos)
            if index is not None:
                key = PAGE_KEYS[self.buttons.index(button)]
                order = self.order.copy()
                order.remove(key)
                order.insert(index, key)
                self.restore_order(order)

    def select(self, index):
        for i, b in enumerate(self.buttons):
            b.setChecked(i == index)
            b.setIcon(icon(PATHS[i], tone("accent" if i == index else "muted")))

    def refresh(self):
        tr = self.owner.translator.text
        for b, path, label in ((self.logo, BRAND, "Embedded Serial Studio"), (self.panel, PANEL, "Connection"),
                               (self.full, EXPAND, "Full screen (Ctrl+Shift+F)"), (self.options, GEAR, "Preferences")):
            b.setIcon(icon(path, tone("accent" if b == self.logo else "muted")))
            b.setToolTip(tr(label))
            b.setAccessibleName(tr(label))
        for i, b in enumerate(self.buttons):
            title = self.owner.tabs.tabText(i)
            b.setToolTip(title)
            b.setAccessibleName(title)
            b.setText(title)
        self.select(self.owner.tabs.currentIndex())
        self.fit()

    def resizeEvent(self, event):
        self.finish()
        super().resizeEvent(event)
        self.fit()

    def fit(self):
        compact = self.width() < 1080
        self.logo.setFixedWidth(36 if compact else 96)
        self.logo.setToolButtonStyle(Qt.ToolButtonIconOnly if compact else Qt.ToolButtonTextBesideIcon)
        for b in self.buttons:
            title = b.toolTip()
            if b.fontMetrics().horizontalAdvance(title) > b.width() - 3:
                title = {"Auto Response":"Respond","Multi Send":"Send","Modbus RTU":"RTU",
                         "Data Plot":"Plot"}.get(title, title)
            b.setText(title)
