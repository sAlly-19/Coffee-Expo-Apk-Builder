from __future__ import annotations

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from coffe_expo_apk_builder.ui.components import IconBadge
from coffe_expo_apk_builder.ui.icons import render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES


class ToastOverlay(QFrame):
    """Floating non-blocking notification toast replacing the legacy bottom bar."""

    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.setObjectName("ToastCard")
        self._theme = "dark"
        self._tone = "blue"
        self.setMaximumWidth(460)
        self.setMinimumWidth(260)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 10, 10)
        layout.setSpacing(10)

        self.badge = IconBadge("info", "blue", 26, 13)
        layout.addWidget(self.badge)

        self.message_label = QLabel("")
        self.message_label.setWordWrap(True)
        self.message_label.setStyleSheet("font-size: 8.8pt;")
        layout.addWidget(self.message_label, 1)

        self.close_btn = QPushButton()
        self.close_btn.setProperty("role", "win-ctrl")
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.setAccessibleName("Fechar notificação")
        self.close_btn.clicked.connect(self.hide)
        layout.addWidget(self.close_btn)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(5200)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, message: str, tone: str = "blue") -> None:
        self._tone = tone
        icon_map = {"green": "check", "red": "warning", "amber": "warning", "blue": "info"}
        self.badge.set_state(icon_map.get(tone, "info"), tone, self._theme)
        self.message_label.setText(message)
        self.setProperty("tone", tone)
        self.style().unpolish(self)
        self.style().polish(self)
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self._timer.start()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.badge.set_state(tone=self._tone, theme=theme)
        self.close_btn.setIcon(render_icon("close", 11, c["muted"], 1.7))

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.adjustSize()
        margin_x = 22
        margin_y = 20
        x = max(margin_x, parent.width() - self.width() - margin_x)
        y = max(margin_y, parent.height() - self.height() - margin_y)
        self.move(x, y)
