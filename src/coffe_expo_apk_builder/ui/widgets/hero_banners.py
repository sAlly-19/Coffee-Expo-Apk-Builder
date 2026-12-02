from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from coffe_expo_apk_builder.ui.components import ElidedLabel, IconBadge, StatusChip, ThinProgressBar
from coffe_expo_apk_builder.ui.icons import Icon, render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES


class ProjectActiveBanner(QFrame):
    """State 01 highlighted project banner with organic dark gradient and subtle concentric rings."""

    change_project = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._theme = "dark"
        self._reduced_motion = False
        self._idle_motion = True
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._advance_phase)
        self.setMinimumHeight(88)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(14)

        left = QVBoxLayout()
        left.setSpacing(3)

        eyebrow_row = QHBoxLayout()
        eyebrow_row.setSpacing(6)
        self.eyebrow_icon = Icon("folder", 12, PALETTES["dark"]["green"])
        self.eyebrow = QLabel("PROJETO ATIVO")
        self.eyebrow.setProperty("role", "eyebrow")
        eyebrow_row.addWidget(self.eyebrow_icon)
        eyebrow_row.addWidget(self.eyebrow)
        eyebrow_row.addStretch(1)
        left.addLayout(eyebrow_row)

        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        self.project_name = QLabel("Selecione uma pasta de projeto Expo")
        self.project_name.setStyleSheet("font-size: 14.5pt; font-weight: 700;")
        self.status_chip = StatusChip("Aguardando projeto", "neutral")
        title_row.addWidget(self.project_name)
        title_row.addWidget(self.status_chip)
        title_row.addStretch(1)
        left.addLayout(title_row)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(14)
        self.sdk_icon = Icon("sparkle", 12, PALETTES["dark"]["amber"])
        self.sdk_label = QLabel("Expo SDK —")
        self.sdk_label.setProperty("role", "muted")

        self.pkg_icon = Icon("code", 12, PALETTES["dark"]["muted"])
        self.pkg_label = QLabel("Pacote não detectado")
        self.pkg_label.setProperty("role", "mono")

        self.path_icon = Icon("folder", 12, PALETTES["dark"]["muted"])
        self.path_label = ElidedLabel("O app verificará package.json, Expo, Android e Gradle Wrapper.", Qt.TextElideMode.ElideMiddle)
        self.path_label.setProperty("role", "mono")

        for item in (
            self.sdk_icon, self.sdk_label,
            self.pkg_icon, self.pkg_label,
            self.path_icon,
        ):
            meta_row.addWidget(item)
        meta_row.addWidget(self.path_label, 1)
        left.addLayout(meta_row)

        layout.addLayout(left, 1)

        self.change_button = QPushButton("Trocar projeto")
        self.change_button.clicked.connect(self.change_project)
        layout.addWidget(self.change_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.set_theme("dark")

    def set_project(self, name: str, expo: str, package_id: str, path_text: str, ready_text: str, tone: str) -> None:
        self.project_name.setText(name)
        self.sdk_label.setText(f"Expo SDK {expo}" if expo else "Expo SDK")
        self.pkg_label.setText(package_id or "pacote pendente")
        self.path_label.setText(path_text)
        self.status_chip.setText(ready_text)
        self.status_chip.set_tone(tone)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.eyebrow_icon.set_color(c["green"])
        self.sdk_icon.set_color(c["amber"])
        self.pkg_icon.set_color(c["muted"])
        self.path_icon.set_color(c["muted"])
        self.change_button.setIcon(render_icon("folder", 14, c["sub"], 1.7))
        self.update()

    def set_idle_motion(self, active: bool) -> None:
        """Enable or pause subtle concentric ripple motion while waiting for a build."""
        self._idle_motion = bool(active)
        self._sync_timer()
        self.update()

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduced_motion = bool(reduced)
        self._sync_timer()
        self.update()

    @property
    def is_animating(self) -> bool:
        return self._timer.isActive()

    def _sync_timer(self) -> None:
        should_run = self._idle_motion and not self._reduced_motion and self.isVisible()
        if should_run and not self._timer.isActive():
            self._timer.start()
        elif not should_run and self._timer.isActive():
            self._timer.stop()

    def _advance_phase(self) -> None:
        self._phase = (self._phase + 0.006) % 1.0
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().hideEvent(event)
        self._sync_timer()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        c = PALETTES.get(self._theme, PALETTES["dark"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)

        clip = QPainterPath()
        clip.addRoundedRect(rect, 12.0, 12.0)
        painter.setClipPath(clip)

        grad = QLinearGradient(0, 0, self.width(), self.height() * 0.4)
        grad.setColorAt(0.0, QColor(c["banner_a"]))
        grad.setColorAt(0.58, QColor(c["banner_b"]))
        grad.setColorAt(1.0, QColor(c["banner_c"]))
        painter.fillPath(clip, grad)

        # Smooth concentric radar ripples while idle; clean static rings when building or reduced motion
        center = QPointF(self.width() * 0.72, self.height() * 0.52)
        base_color = QColor(c["banner_ring"])
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self._idle_motion and not self._reduced_motion:
            anchor = QColor(base_color)
            anchor.setAlpha(60)
            painter.setPen(QPen(anchor, 1.0))
            painter.drawEllipse(center, 14.0, 14.0)
            for idx in range(4):
                t = (self._phase + idx * 0.25) % 1.0
                radius = 16.0 + t * 126.0
                alpha = int(125 * math.sin(t * math.pi))
                ring = QColor(base_color)
                ring.setAlpha(max(0, min(145, alpha)))
                painter.setPen(QPen(ring, 1.15))
                painter.drawEllipse(center, radius, radius)
        else:
            ring_color = QColor(base_color)
            ring_color.setAlpha(115)
            painter.setPen(QPen(ring_color, 1.0))
            for radius in (26.0, 56.0, 88.0, 122.0):
                painter.drawEllipse(center, radius, radius)

        painter.setClipping(False)
        painter.setPen(QPen(QColor(c["banner_border"]), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 12.0, 12.0)


class StateHeroBanner(QFrame):
    """Top status banner used across states 02 (amber), 03 (red), and 04 (green)."""

    def __init__(self, tone: str = "amber", parent=None) -> None:
        super().__init__(parent)
        self._tone = tone
        self._theme = "dark"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 12, 18, 11)
        layout.setSpacing(9)

        top = QHBoxLayout()
        top.setSpacing(14)

        self.badge = IconBadge("activity", tone, 42, 19)
        top.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)

        center = QVBoxLayout()
        center.setSpacing(2)
        self.eyebrow = QLabel("BUILD · RELEASE")
        self.eyebrow.setStyleSheet("font-size: 7.5pt; font-weight: 700; letter-spacing: 0.9px;")
        self.headline = QLabel("Transformando código em APK...")
        self.headline.setStyleSheet("font-size: 13.5pt; font-weight: 700;")
        self.subtitle = QLabel("")
        self.subtitle.setProperty("role", "subtitle")
        self.subtitle.setWordWrap(True)
        for w in (self.eyebrow, self.headline, self.subtitle):
            center.addWidget(w)
        top.addLayout(center, 1)

        timer_col = QVBoxLayout()
        timer_col.setSpacing(1)
        timer_col.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        self.timer_value = QLabel("00:00")
        self.timer_value.setProperty("role", "timer")
        self.timer_value.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.timer_caption = QLabel("TEMPO DECORRIDO")
        self.timer_caption.setProperty("role", "eyebrow")
        self.timer_caption.setAlignment(Qt.AlignmentFlag.AlignRight)
        timer_col.addWidget(self.timer_value)
        timer_col.addWidget(self.timer_caption)
        top.addLayout(timer_col)

        layout.addLayout(top)

        self.progress = ThinProgressBar(tone=tone, height=4)
        layout.addWidget(self.progress)

        bottom = QHBoxLayout()
        self.footer_left = ElidedLabel("")
        self.footer_left.setProperty("role", "muted")
        self.footer_right = QLabel("")
        self.footer_right.setStyleSheet("font-size: 8.5pt; font-weight: 600;")
        bottom.addWidget(self.footer_left, 1)
        bottom.addWidget(self.footer_right)
        layout.addLayout(bottom)

        self.set_theme("dark")

    def configure(
        self,
        *,
        tone: str,
        icon_name: str,
        eyebrow: str,
        headline: str,
        subtitle: str,
        timer_text: str,
        timer_caption: str,
        progress_value: float | None,
        footer_left: str,
        footer_right: str,
        active_motion: bool = False,
    ) -> None:
        self._tone = tone
        self.badge.set_state(icon_name, tone, self._theme)
        self.badge.set_pulsing(active_motion)
        self.eyebrow.setText(eyebrow)
        self.headline.setText(headline)
        self.subtitle.setText(subtitle)
        self.timer_value.setText(timer_text)
        self.timer_caption.setText(timer_caption)
        self.progress.set_tone(tone)
        self.progress.set_active_motion(active_motion)
        self.progress.set_progress(progress_value)
        self.footer_left.setText(footer_left)
        self.footer_right.setText(footer_right)
        self._refresh_tone_colors()
        self.update()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.badge.set_state(tone=self._tone, theme=theme)
        self.progress.set_theme(theme)
        self._refresh_tone_colors()
        self.update()

    def _refresh_tone_colors(self) -> None:
        c = PALETTES.get(self._theme, PALETTES["dark"])
        accent = c.get(self._tone, c["amber"])
        self.eyebrow.setStyleSheet(f"color: {accent}; font-size: 7.5pt; font-weight: 700; letter-spacing: 0.9px;")
        self.footer_right.setStyleSheet(
            f"color: {c['muted'] if self._tone == 'amber' else accent}; font-size: 8.5pt; font-weight: 600;"
        )

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        c = PALETTES.get(self._theme, PALETTES["dark"])
        tint_map = {"amber": c["amber_bg"], "red": c["red_bg"], "green": c["green_bg"]}
        border_map = {"amber": c["amber_border"], "red": c["red_border"], "green": c["green_border"]}

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)

        grad = QLinearGradient(0, 0, self.width(), 0)
        grad.setColorAt(0.0, QColor(tint_map.get(self._tone, c["surface2"])))
        grad.setColorAt(0.55, QColor(c["surface2"]))
        grad.setColorAt(1.0, QColor(c["surface"]))
        painter.setPen(QPen(QColor(border_map.get(self._tone, c["line2"])), 1.0))
        painter.setBrush(grad)
        painter.drawRoundedRect(rect, 12.0, 12.0)
