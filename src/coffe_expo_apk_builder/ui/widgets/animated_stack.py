from __future__ import annotations

import shiboken6
from PySide6.QtCore import QEasingCurve, QParallelAnimationGroup, QPoint, QPropertyAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QStackedWidget, QWidget


class AnimatedStackedWidget(QStackedWidget):
    """Stacked container with fast OutCubic fade + subtle vertical micro-slide transitions."""

    def __init__(self, duration_ms: int = 180, slide_px: int = 8, parent=None) -> None:
        super().__init__(parent)
        self._duration_ms = duration_ms
        self._slide_px = slide_px
        self._reduced_motion = False
        self._active_group: QParallelAnimationGroup | None = None
        self._anim_target: QWidget | None = None

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduced_motion = reduced
        if reduced:
            self._finish_active_immediately()

    def setCurrentIndexAnimated(self, index: int) -> None:  # noqa: N802 - Qt naming parity
        if index < 0 or index >= self.count():
            return
        if index == self.currentIndex():
            return
        if self._reduced_motion or not self.isVisible():
            self._finish_active_immediately()
            self.setCurrentIndex(index)
            return

        self._finish_active_immediately()
        self.setCurrentIndex(index)
        target = self.widget(index)
        if target is None:
            return

        effect = QGraphicsOpacityEffect(target)
        effect.setOpacity(0.25)
        target.setGraphicsEffect(effect)

        end_pos = QPoint(0, 0)
        start_pos = QPoint(0, self._slide_px)
        target.move(start_pos)

        fade = QPropertyAnimation(effect, b"opacity")
        fade.setDuration(self._duration_ms)
        fade.setStartValue(0.25)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        slide = QPropertyAnimation(target, b"pos")
        slide.setDuration(self._duration_ms)
        slide.setStartValue(start_pos)
        slide.setEndValue(end_pos)
        slide.setEasingCurve(QEasingCurve.Type.OutCubic)

        group = QParallelAnimationGroup(self)
        group.addAnimation(fade)
        group.addAnimation(slide)
        group.finished.connect(lambda t=target: self._cleanup_target(t))
        self._active_group = group
        self._anim_target = target
        group.start()

    def _finish_active_immediately(self) -> None:
        group = self._active_group
        self._active_group = None
        if group is not None and shiboken6.isValid(group):
            try:
                group.finished.disconnect()
            except RuntimeError:
                pass
            group.stop()
            group.deleteLater()
        if self._anim_target is not None:
            self._cleanup_target(self._anim_target)

    def _cleanup_target(self, target: QWidget) -> None:
        if target is not None and shiboken6.isValid(target):
            target.move(0, 0)
            target.setGraphicsEffect(None)
        if self._anim_target is target:
            self._anim_target = None
            group = self._active_group
            self._active_group = None
            if group is not None and shiboken6.isValid(group):
                group.deleteLater()
