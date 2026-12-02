from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, QTimer, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyleOptionButton,
    QVBoxLayout,
    QWidget,
)

from coffe_expo_apk_builder.ui.icons import Icon
from coffe_expo_apk_builder.ui.theme import PALETTES


class Panel(QFrame):
    """Standard rounded container card."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Panel")


class Hairline(QFrame):
    """1px subtle horizontal separator inside cards."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Hairline")
        self.setFixedHeight(1)


class StatusChip(QLabel):
    """Compact semantic status pill."""

    def __init__(self, text: str, tone: str = "blue", parent=None) -> None:
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(22)
        self.set_tone(tone)

    def set_tone(self, tone: str) -> None:
        self.setProperty("tone", tone)
        self.style().unpolish(self)
        self.style().polish(self)


class IconBadge(QWidget):
    """Small rounded square container with semantic tint, optional pulse glow, and centered vector icon."""

    def __init__(
        self,
        icon_name: str,
        tone: str = "neutral",
        box_size: int = 28,
        icon_size: int = 14,
        theme: str = "dark",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self._tone = tone
        self._box_size = box_size
        self._pulsing = False
        self._reduced_motion = False
        self._pulse_phase = 0.0
        self.setFixedSize(box_size, box_size)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon = Icon(icon_name, icon_size)
        layout.addWidget(self.icon)
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(32)
        self._pulse_timer.timeout.connect(self._tick_pulse)
        self.set_state(icon_name, tone, theme)

    def set_pulsing(self, active: bool) -> None:
        self._pulsing = active
        if active and not self._reduced_motion and self.isVisible():
            if not self._pulse_timer.isActive():
                self._pulse_timer.start()
        else:
            self._pulse_timer.stop()
            self._pulse_phase = 0.0
        self.update()

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduced_motion = reduced
        if reduced:
            self._pulse_timer.stop()
            self._pulse_phase = 0.0
        elif self._pulsing and self.isVisible() and not self._pulse_timer.isActive():
            self._pulse_timer.start()
        self.update()

    def _tick_pulse(self) -> None:
        self._pulse_phase = (self._pulse_phase + 0.04) % 1.0
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        if self._pulsing and not self._reduced_motion and not self._pulse_timer.isActive():
            self._pulse_timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._pulse_timer.stop()
        super().hideEvent(event)

    def set_state(self, icon_name: str | None = None, tone: str | None = None, theme: str | None = None) -> None:
        if theme is not None:
            self._theme = theme
        if tone is not None:
            self._tone = tone
        if icon_name is not None:
            self.icon.name = icon_name
        c = PALETTES.get(self._theme, PALETTES["dark"])
        if self._tone == "green":
            fg = c["green"]
        elif self._tone == "amber":
            fg = c["amber"]
        elif self._tone == "red":
            fg = c["red"]
        elif self._tone == "blue":
            fg = c["blue"]
        else:
            fg = c["sub"]
        self.icon.set_color(fg)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        c = PALETTES.get(self._theme, PALETTES["dark"])
        bg_map = {
            "green": c["green_bg"],
            "amber": c["amber_bg"],
            "red": c["red_bg"],
            "blue": c["blue_bg"],
            "neutral": c["surface2"],
        }
        border_map = {
            "green": c["green_border"],
            "amber": c["amber_border"],
            "red": c["red_border"],
            "blue": c["blue_border"],
            "neutral": c["line"],
        }
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        radius = max(6.0, self._box_size * 0.24)
        border_color = QColor(border_map.get(self._tone, c["line"]))
        if self._pulsing and not self._reduced_motion:
            wave = 0.5 + 0.5 * math.sin(self._pulse_phase * 2.0 * math.pi)
            glow = QColor(c.get(self._tone, c["amber"]))
            glow.setAlpha(int(45 + 95 * wave))
            painter.setPen(QPen(glow, 2.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0), radius, radius)
            border_color = glow

        painter.setPen(QPen(border_color, 1.0))
        painter.setBrush(QColor(bg_map.get(self._tone, c["surface2"])))
        painter.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0), radius, radius)


class RadioIndicator(QWidget):
    """Crisp circular selection indicator matching the architecture cards."""

    def __init__(self, checked: bool = False, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self._checked = checked
        self._theme = theme
        self.setFixedSize(16, 16)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_checked(self, checked: bool) -> None:
        self._checked = checked
        self.update()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        c = PALETTES.get(self._theme, PALETTES["dark"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._checked:
            painter.setPen(QPen(QColor(c["amber"]), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QRectF(1.5, 1.5, 13.0, 13.0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(c["amber"]))
            painter.drawEllipse(QRectF(4.8, 4.8, 6.4, 6.4))
        else:
            painter.setPen(QPen(QColor(c["line2"]), 1.4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QRectF(1.5, 1.5, 13.0, 13.0))


class ThinProgressBar(QWidget):
    """4px linear progress bar with smooth cubic interpolation, specular shimmer, and leading-edge glow."""

    def __init__(self, tone: str = "amber", height: int = 4, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self._tone = tone
        self._theme = theme
        self._track_height = max(3, height)
        self._target_value = 0.0  # 0..100 or <0 for indeterminate
        self._display_value = 0.0
        self._shimmer_phase = 0.0
        self._indeterminate_phase = 0.0
        self._active_motion = False
        self._reduced_motion = False
        self.setFixedHeight(self._track_height + 6)
        self._timer = QTimer(self)
        self._timer.setInterval(24)
        self._timer.timeout.connect(self._tick)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def set_tone(self, tone: str) -> None:
        self._tone = tone
        self.update()

    def set_active_motion(self, active: bool) -> None:
        self._active_motion = active
        self._sync_timer()
        self.update()

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduced_motion = reduced
        if reduced and self._target_value >= 0:
            self._display_value = self._target_value
        self._sync_timer()
        self.update()

    def set_progress(self, value: float | None) -> None:
        """Pass None for indeterminate mode, or 0..100 for determinate."""
        if value is None:
            self._target_value = -1.0
        else:
            clamped = max(0.0, min(100.0, float(value)))
            if self._reduced_motion or not self.isVisible() or abs(clamped - self._display_value) < 0.2:
                self._display_value = clamped
            self._target_value = clamped
        self._sync_timer()
        self.update()

    def _needs_timer(self) -> bool:
        if self._reduced_motion or not self.isVisible():
            return False
        if self._target_value < 0 or self._active_motion:
            return True
        return abs(self._target_value - self._display_value) > 0.2

    def _sync_timer(self) -> None:
        if self._needs_timer():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._timer.stop()
        super().hideEvent(event)

    def _tick(self) -> None:
        if self._target_value >= 0:
            diff = self._target_value - self._display_value
            if abs(diff) <= 0.2:
                self._display_value = self._target_value
            else:
                self._display_value += diff * 0.16
        else:
            self._indeterminate_phase = (self._indeterminate_phase + 0.016) % 1.0
        if self._active_motion or self._target_value < 0:
            self._shimmer_phase = (self._shimmer_phase + 0.022) % 1.0
        self._sync_timer()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        c = PALETTES.get(self._theme, PALETTES["dark"])
        fill_color = QColor(c.get(self._tone, c["amber"]))
        track_color = QColor(c["surface3"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)

        track_h = float(self._track_height)
        track_y = (self.height() - track_h) / 2.0
        radius = track_h / 2.0
        w = float(self.width())
        painter.setBrush(track_color)
        painter.drawRoundedRect(QRectF(0.0, track_y, w, track_h), radius, radius)

        if self._target_value >= 0:
            fill_w = w * (self._display_value / 100.0)
            if fill_w <= 0.5:
                return
            seg_x = 0.0
            seg_end = fill_w
        else:
            span = max(48.0, w * 0.30)
            phase = 0.38 if self._reduced_motion else self._indeterminate_phase
            eased = 0.5 - 0.5 * math.cos(phase * math.pi) if phase < 0.5 else 1.0 - (0.5 - 0.5 * math.cos((phase - 0.5) * math.pi))
            # Smooth continuous sweep across track with cubic ease
            t = phase
            eased_t = 1.0 - (1.0 - t) ** 3 if t < 1.0 else 1.0
            start = -span + (w + span) * (0.36 if self._reduced_motion else (0.5 * t + 0.5 * eased_t))
            seg_x = max(0.0, start)
            seg_end = min(w, start + span)
            if seg_end <= seg_x + 0.5:
                return

        seg_w = seg_end - seg_x
        bar_rect = QRectF(seg_x, track_y, seg_w, track_h)

        # Base gradient fill
        highlight = fill_color.lighter(124 if self._theme == "dark" else 118)
        base_grad = QLinearGradient(seg_x, 0.0, seg_end, 0.0)
        if self._target_value < 0:
            tail = QColor(fill_color)
            tail.setAlpha(90)
            base_grad.setColorAt(0.0, tail)
            base_grad.setColorAt(0.65, fill_color)
            base_grad.setColorAt(1.0, highlight)
        else:
            base_grad.setColorAt(0.0, fill_color)
            base_grad.setColorAt(0.92, fill_color)
            base_grad.setColorAt(1.0, highlight)
        painter.setBrush(base_grad)
        painter.drawRoundedRect(bar_rect, radius, radius)

        # Specular shimmer band & leading-edge halo when actively loading
        if (self._active_motion or self._target_value < 0) and not self._reduced_motion:
            shimmer_center = seg_x + (seg_w + 90.0) * self._shimmer_phase - 45.0
            shimmer = QLinearGradient(shimmer_center - 45.0, 0.0, shimmer_center + 45.0, 0.0)
            transparent = QColor(255, 255, 255, 0)
            beam = QColor(255, 250, 240, 125 if self._theme == "dark" else 155)
            shimmer.setColorAt(0.0, transparent)
            shimmer.setColorAt(0.5, beam)
            shimmer.setColorAt(1.0, transparent)
            painter.setBrush(shimmer)
            painter.drawRoundedRect(bar_rect, radius, radius)

            tip_x = min(w - 2.0, seg_end)
            tip_y = self.height() / 2.0
            halo = QRadialGradient(QPointF(tip_x, tip_y), 7.5)
            glow_core = QColor(highlight)
            glow_core.setAlpha(180)
            glow_edge = QColor(fill_color)
            glow_edge.setAlpha(0)
            halo.setColorAt(0.0, glow_core)
            halo.setColorAt(1.0, glow_edge)
            painter.setBrush(halo)
            painter.drawEllipse(QPointF(tip_x, tip_y), 7.5, 5.0)


class CardHeader(QWidget):
    """Consistent card title row with leading vector icon and optional right widget or caption."""

    def __init__(
        self,
        icon_name: str,
        title: str,
        right_widget: QWidget | None = None,
        right_text: str = "",
        right_role: str = "eyebrow",
        theme: str = "dark",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.icon = Icon(icon_name, 15, c["muted"])
        self.title_label = QLabel(title)
        self.title_label.setProperty("role", "section")
        layout.addWidget(self.icon)
        layout.addWidget(self.title_label)
        layout.addStretch(1)
        self.right_label: QLabel | None = None
        if right_widget is not None:
            layout.addWidget(right_widget)
        elif right_text:
            self.right_label = QLabel(right_text)
            self.right_label.setProperty("role", right_role)
            layout.addWidget(self.right_label)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.icon.set_color(c["muted"])


class ConfirmDialog(QDialog):
    """Application-styled modal confirmation dialog replacing native alerts."""

    def __init__(self, title: str, message: str, confirm_text: str = "Continuar", parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(Icon("warning", 18, "#e3b37e"))
        heading = QLabel(title)
        heading.setProperty("role", "section")
        header.addWidget(heading, 1)
        layout.addLayout(header)

        body = QLabel(message)
        body.setWordWrap(True)
        body.setProperty("role", "subtitle")
        layout.addWidget(body)

        layout.addWidget(Hairline())

        actions = QHBoxLayout()
        actions.addStretch(1)
        cancel = QPushButton("Voltar")
        cancel.clicked.connect(self.reject)
        confirm = QPushButton(confirm_text)
        confirm.setProperty("role", "primary")
        confirm.clicked.connect(self.accept)
        actions.addWidget(cancel)
        actions.addWidget(confirm)
        layout.addLayout(actions)


def section_heading(title: str, description: str = "") -> QWidget:
    """Reusable section title + optional subtitle stack."""
    wrapper = QWidget()
    layout = QVBoxLayout(wrapper)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(3)
    label = QLabel(title)
    label.setProperty("role", "section")
    layout.addWidget(label)
    if description:
        sub = QLabel(description)
        sub.setProperty("role", "subtitle")
        sub.setWordWrap(True)
        layout.addWidget(sub)
    return wrapper


class ThemedCheckBox(QCheckBox):
    """QCheckBox with crisp vector checkmark painted on the checked indicator."""

    def __init__(self, text: str = "", theme: str = "dark", parent=None) -> None:
        super().__init__(text, parent)
        self._theme = "light" if theme == "light" else "dark"

    def set_theme(self, theme: str) -> None:
        self._theme = "light" if theme == "light" else "dark"
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        if not self.isChecked():
            return
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        rect = QRectF(self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, opt, self))
        if rect.width() <= 0 or rect.height() <= 0:
            return
        c = PALETTES.get(self._theme, PALETTES["dark"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(c["amber_text"]), 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        w, h = rect.width(), rect.height()
        p1 = QPointF(rect.left() + w * 0.25, rect.top() + h * 0.52)
        p2 = QPointF(rect.left() + w * 0.43, rect.top() + h * 0.70)
        p3 = QPointF(rect.left() + w * 0.77, rect.top() + h * 0.32)
        painter.drawPolyline([p1, p2, p3])


class ElidedLabel(QLabel):
    """Single-line QLabel that cleanly elides overflowing text without expanding grid layouts."""

    def __init__(
        self,
        text: str = "",
        elide_mode: Qt.TextElideMode = Qt.TextElideMode.ElideRight,
        parent=None,
    ) -> None:
        super().__init__(text, parent)
        self._full_text = text
        self._elide_mode = elide_mode
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self._apply_elide()

    def full_text(self) -> str:
        return self._full_text

    def setText(self, text: str) -> None:  # noqa: N802 - Qt override
        self._full_text = text
        self._apply_elide()

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        hint = super().minimumSizeHint()
        return QSize(0, hint.height())

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._apply_elide()

    def _apply_elide(self) -> None:
        width = self.contentsRect().width()
        if width <= 8:
            super().setText(self._full_text)
            self.setToolTip("")
            return
        elided = self.fontMetrics().elidedText(self._full_text, self._elide_mode, width)
        super().setText(elided)
        self.setToolTip(self._full_text if elided != self._full_text else "")
