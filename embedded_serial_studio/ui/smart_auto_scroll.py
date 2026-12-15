"""User-aware automatic scrolling shared by monitor and terminal views."""

from __future__ import annotations

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QAbstractSlider, QCheckBox, QPlainTextEdit, QTextEdit


class SmartAutoScroll(QObject):
    """Follow output until the user scrolls away, and resume at the bottom."""

    def __init__(self, editor: QTextEdit | QPlainTextEdit, checkbox: QCheckBox, tolerance: int = 2) -> None:
        super().__init__(editor)
        self.editor = editor
        self.checkbox = checkbox
        self.tolerance = tolerance
        self._follow_timer = QTimer(self); self._follow_timer.setSingleShot(True)
        self._follow_timer.timeout.connect(self._finish_follow)
        self._sync_timer = QTimer(self); self._sync_timer.setSingleShot(True)
        self._sync_timer.timeout.connect(self.sync_from_position)
        scrollbar = editor.verticalScrollBar()
        scrollbar.actionTriggered.connect(self._user_scroll_action)
        scrollbar.sliderMoved.connect(self._user_slider_moved)
        scrollbar.rangeChanged.connect(self._range_changed)
        checkbox.toggled.connect(self._checkbox_changed)

    def follow(self, cursor: QTextCursor | None = None) -> None:
        """Coalesce a follow request until Qt has finished laying out the batch."""
        if not self.checkbox.isChecked():
            return
        if not self._follow_timer.isActive():
            self._follow_timer.start(0)

    def sync_from_position(self, position: int | None = None) -> None:
        scrollbar = self.editor.verticalScrollBar()
        value = scrollbar.value() if position is None else position
        at_bottom = value >= scrollbar.maximum() - self.tolerance
        self.checkbox.setChecked(at_bottom)

    def _finish_follow(self) -> None:
        if self.checkbox.isChecked():
            scrollbar = self.editor.verticalScrollBar()
            scrollbar.setValue(scrollbar.maximum())

    def _checkbox_changed(self, enabled: bool) -> None:
        if enabled:
            self.follow()
        else:
            self._follow_timer.stop()

    def _user_scroll_action(self, action: int) -> None:
        if action in (
            QAbstractSlider.SliderSingleStepSub.value,
            QAbstractSlider.SliderPageStepSub.value,
            QAbstractSlider.SliderToMinimum.value,
        ):
            self._follow_timer.stop()
            self.checkbox.setChecked(False)
            return
        self._sync_timer.start(0)

    def _user_slider_moved(self, position: int) -> None:
        self.sync_from_position(position)

    def _range_changed(self, _minimum: int, _maximum: int) -> None:
        # A resize or a completed document layout can change the scrollbar's
        # range without any new input. Follow only when no user-scroll
        # synchronization is pending, so layout cannot undo a manual scroll.
        if self.checkbox.isChecked() and not self._sync_timer.isActive():
            self.follow()
