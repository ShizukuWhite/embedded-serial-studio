"""Independent preferences window. Dismissal rolls back preview changes."""
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QFrame, QHBoxLayout,
                               QLabel, QPushButton, QVBoxLayout)
from . import theme, log_options


class Preferences(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setObjectName("preferences")
        tr = owner.translator.text
        self.original = owner.settings.theme
        self.old_font = owner.terminal.monitor_font
        self.mode = self.original
        self.setWindowTitle(tr("Preferences"))
        self.resize(490, 320)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(13)
        title = QLabel(tr("Appearance"))
        title.setObjectName("heading")
        layout.addWidget(title)
        self.modes = QButtonGroup(self)
        row = QHBoxLayout()
        for key in ("System", "Light", "Dark"):
            button = QPushButton(tr(key))
            button.setProperty("choice", True)
            button.setCheckable(True)
            button.setMinimumHeight(34)
            self.modes.addButton(button)
            button.setChecked(self.mode == key)
            button.clicked.connect(lambda _, value=key: self.preview(value))
            row.addWidget(button)
        layout.addLayout(row)
        card = QFrame()
        card.setObjectName("fontPanel")
        body = QVBoxLayout(card)
        self.sample = QLabel("RX   01 03 04 00 64 00 65")
        body.addWidget(self.sample)
        row = QHBoxLayout()
        self.font_label = QLabel()
        row.addWidget(self.font_label, 1)
        for label, callback in (("Monitor font…", self.choose), ("Reset font", self.reset)):
            b = QPushButton(tr(label))
            b.clicked.connect(callback)
            row.addWidget(b)
        body.addLayout(row)
        layout.addWidget(card)
        self.update_sample()
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Language")))
        self.language = QComboBox()
        self.language.addItem("简体中文", "zh_CN")
        self.language.addItem("English", "en")
        self.language.setCurrentIndex(self.language.findData(owner.translator.language))
        row.addWidget(self.language, 1)
        layout.addLayout(row)
        layout.addStretch()
        row = QHBoxLayout()
        logs = QPushButton(tr("Log settings"))
        logs.clicked.connect(lambda: log_options.configure(owner))
        row.addWidget(logs)
        row.addStretch()
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(self.reject)
        save = QPushButton(tr("Save changes"))
        save.setProperty("accent", True)
        save.setDefault(True)
        save.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(save)
        layout.addLayout(row)

    def showEvent(self, event):
        super().showEvent(event)
        theme.native_frame(self)

    def update_sample(self):
        font = self.owner.terminal.output.font()
        self.font_label.setText(f"{font.family()}   {font.pointSizeF():g} pt")
        self.sample.setFont(font)
        theme.local(self.sample, f"color:@accent; font-size:{min(font.pointSizeF(), 17):g}pt; padding:6px")

    def choose(self):
        self.owner.terminal.choose_font()
        self.update_sample()

    def reset(self):
        self.owner.terminal.apply_font("")
        self.update_sample()

    def preview(self, mode):
        self.mode = mode
        self.owner.settings.theme = mode
        theme.apply(self.owner, mode)

    def done(self, result):
        if result == QDialog.Accepted:
            self.owner.translator.set_language(self.language.currentData())
        else:
            self.preview(self.original)
            self.owner.terminal.apply_font(self.old_font)
        super().done(result)
