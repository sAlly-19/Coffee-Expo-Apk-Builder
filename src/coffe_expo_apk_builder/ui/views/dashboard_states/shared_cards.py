from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QFrame,
)

from coffe_expo_apk_builder.ui.components import CardHeader, Hairline, Panel, ThinProgressBar
from coffe_expo_apk_builder.ui.icons import Icon, draw_icon, render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES


STAGE_NAMES = (
    "Configurando o projeto",
    "Compilando bibliotecas nativas",
    "Gerando bundle JavaScript",
    "Empacotando APK",
    "Validando artefato",
)


class _TimelineNode(QWidget):
    """28x28 circular node for the vertical compilation stepper with active breathing pulse."""

    def __init__(self, index: int, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.index = index
        self.state = "pending"
        self.theme = theme
        self._reduced_motion = False
        self._pulse = 0.0
        self.setFixedSize(28, 28)
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._tick)

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduced_motion = reduced
        self._sync_timer()
        self.update()

    def set_state(self, state: str, theme: str) -> None:
        self.state = state
        self.theme = theme
        self._sync_timer()
        self.update()

    def _sync_timer(self) -> None:
        if self.state == "active" and not self._reduced_motion and self.isVisible():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self._pulse = 0.0

    def _tick(self) -> None:
        self._pulse = (self._pulse + 0.035) % 1.0
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        c = PALETTES.get(self.theme, PALETTES["dark"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(3.0, 3.0, 22.0, 22.0)

        if self.state == "done":
            painter.setPen(QPen(QColor(c["green_border"]), 1.2))
            painter.setBrush(QColor(c["green_bg"]))
            painter.drawEllipse(rect)
            painter.translate(8.0, 8.0)
            draw_icon(painter, "check", 12.0, QColor(c["green"]), 2.1)
        elif self.state == "active":
            if not self._reduced_motion:
                wave = 0.5 + 0.5 * math.sin(self._pulse * 2.0 * math.pi)
                ring_color = QColor(c["amber"])
                ring_color.setAlpha(int(65 + 115 * wave))
                expand = 1.0 + 1.5 * wave
                painter.setPen(QPen(ring_color, 1.4))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(QRectF(3.0 - expand, 3.0 - expand, 22.0 + 2 * expand, 22.0 + 2 * expand))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(c["amber"]))
            painter.drawEllipse(rect)
            painter.setPen(QColor(c["amber_text"]))
            font = painter.font()
            font.setPointSizeF(7.5)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{self.index + 1:02d}")
        elif self.state == "error":
            painter.setPen(QPen(QColor(c["red_border"]), 1.2))
            painter.setBrush(QColor(c["red_bg"]))
            painter.drawEllipse(rect)
            painter.translate(8.0, 8.0)
            draw_icon(painter, "x", 12.0, QColor(c["red"]), 2.1)
        else:
            painter.setPen(QPen(QColor(c["line2"]), 1.0))
            painter.setBrush(QColor(c["surface2"]))
            painter.drawEllipse(rect)
            painter.setPen(QColor(c["muted"]))
            font = painter.font()
            font.setPointSizeF(7.2)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{self.index + 1:02d}")


class _StageTimelineContainer(QWidget):
    """Draws vertical connector lines cleanly behind the five stage nodes."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.theme = "dark"
        self.nodes: list[_TimelineNode] = []
        self.states: list[str] = ["pending"] * len(STAGE_NAMES)

    def set_theme_and_states(self, theme: str, states: list[str]) -> None:
        self.theme = theme
        self.states = states
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        if len(self.nodes) < 2:
            return
        c = PALETTES.get(self.theme, PALETTES["dark"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i in range(len(self.nodes) - 1):
            a = self.nodes[i]
            b = self.nodes[i + 1]
            pa = a.mapTo(self, a.rect().center())
            pb = b.mapTo(self, b.rect().center())
            line_color = c["green_border"] if self.states[i] == "done" else c["line"]
            painter.setPen(QPen(QColor(line_color), 1.4))
            painter.drawLine(QPointF(pa.x(), pa.y() + 13), QPointF(pb.x(), pb.y() - 13))


class StagesCard(Panel):
    """Compilation stages stepper matching the reference vertical timeline."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._theme = "dark"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(9)

        self.header = CardHeader("layers", "Etapas da compilação", right_text="GRADLE WRAPPER")
        layout.addWidget(self.header)

        self.container = _StageTimelineContainer()
        col = QVBoxLayout(self.container)
        col.setContentsMargins(0, 2, 0, 2)
        col.setSpacing(9)

        self.rows: list[tuple[_TimelineNode, QLabel, QLabel, QLabel]] = []
        for idx, name in enumerate(STAGE_NAMES):
            row = QHBoxLayout()
            row.setSpacing(12)
            node = _TimelineNode(idx)
            self.container.nodes.append(node)
            row.addWidget(node, 0, Qt.AlignmentFlag.AlignTop)

            text_col = QVBoxLayout()
            text_col.setSpacing(1)
            title = QLabel(name)
            title.setProperty("role", "body-strong")
            subtitle = QLabel("Aguardando")
            subtitle.setProperty("role", "muted")
            text_col.addWidget(title)
            text_col.addWidget(subtitle)
            row.addLayout(text_col, 1)

            right = QLabel("—")
            right.setProperty("role", "mono")
            right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(right)

            col.addLayout(row)
            self.rows.append((node, title, subtitle, right))

        layout.addWidget(self.container)

    def set_stages(self, stage_specs: list[tuple[str, str, str]]) -> None:
        """Update all 5 stages. Each tuple is (state, subtitle, right_text)."""
        c = PALETTES.get(self._theme, PALETTES["dark"])
        states_only: list[str] = []
        for idx, (node, title, subtitle, right) in enumerate(self.rows):
            state, sub_text, right_text = stage_specs[idx] if idx < len(stage_specs) else ("pending", "Aguardando", "—")
            states_only.append(state)
            node.set_state(state, self._theme)
            subtitle.setText(sub_text)
            right.setText(right_text)
            if state == "error":
                title.setStyleSheet(f"color: {c['red']}; font-weight: 650;")
                subtitle.setStyleSheet(f"color: {c['red']}; font-size: 8pt;")
                right.setStyleSheet(f"color: {c['red']}; font-size: 7.5pt; font-weight: 700;")
            elif state == "active":
                title.setStyleSheet(f"color: {c['text']}; font-weight: 700;")
                subtitle.setStyleSheet(f"color: {c['amber']}; font-size: 8pt;")
                right.setStyleSheet(f"color: {c['amber']}; font-size: 7.5pt; font-weight: 700;")
            elif state == "done":
                title.setStyleSheet(f"color: {c['text']}; font-weight: 600;")
                subtitle.setStyleSheet(f"color: {c['muted']}; font-size: 8pt;")
                right.setStyleSheet(f"color: {c['muted']}; font-family: 'Cascadia Code', monospace; font-size: 8pt;")
            else:
                title.setStyleSheet(f"color: {c['muted']}; font-weight: 500;")
                subtitle.setStyleSheet(f"color: {c['muted']}; font-size: 8pt;")
                right.setStyleSheet(f"color: {c['muted']}; font-family: 'Cascadia Code', monospace; font-size: 8pt;")
        self.container.set_theme_and_states(self._theme, states_only)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.header.set_theme(theme)
        self.container.set_theme_and_states(theme, self.container.states)
        for node, *_ in self.rows:
            node.set_state(node.state, theme)

    def set_reduced_motion(self, reduced: bool) -> None:
        for node, *_ in self.rows:
            node.set_reduced_motion(reduced)


class ExecutionLogCard(Panel):
    """Streaming Gradle log card shared by Compiling and Failure states."""

    open_log = Signal()
    download_log = Signal()
    cancel_build = Signal()

    def __init__(
        self,
        *,
        title: str = "Registro de execução",
        right_text: str = "ATUALIZAÇÃO CONTÍNUA",
        right_is_link: bool = False,
        show_footer_actions: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._theme = "dark"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        self.right_link: QPushButton | None = None
        if right_is_link:
            self.right_link = QPushButton(right_text)
            self.right_link.setProperty("role", "link")
            self.right_link.clicked.connect(self.open_log)
            self.header = CardHeader("terminal", title, right_widget=self.right_link)
        else:
            self.header = CardHeader("terminal", title, right_text=right_text)
        layout.addWidget(self.header)

        box = QFrame()
        box.setObjectName("ConsoleBox")
        box_layout = QVBoxLayout(box)
        box_layout.setContentsMargins(0, 0, 0, 0)
        box_layout.setSpacing(0)

        console_head = QFrame()
        console_head.setObjectName("ConsoleHeader")
        ch_layout = QHBoxLayout(console_head)
        ch_layout.setContentsMargins(12, 7, 10, 7)
        ch_layout.setSpacing(8)

        self.dot = QFrame()
        self.dot.setFixedSize(7, 7)
        ch_layout.addWidget(self.dot)

        cap = QLabel("SAÍDA DO GRADLE")
        cap.setProperty("role", "eyebrow")
        stream_lbl = QLabel("streaming")
        stream_lbl.setProperty("role", "mono")
        ch_layout.addWidget(cap)
        ch_layout.addWidget(stream_lbl)
        ch_layout.addStretch(1)

        self.open_btn = QPushButton("Abrir log")
        self.open_btn.setProperty("role", "ghost")
        self.open_btn.clicked.connect(self.open_log)
        ch_layout.addWidget(self.open_btn)
        box_layout.addWidget(console_head)

        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setMaximumBlockCount(600)
        self.console.setMinimumHeight(124)
        self.console.setMaximumHeight(168)
        self.console.setPlaceholderText("As mensagens do Gradle aparecerão aqui.")
        box_layout.addWidget(self.console)
        layout.addWidget(box)

        self.footer_widget = QWidget()
        footer = QHBoxLayout(self.footer_widget)
        footer.setContentsMargins(0, 2, 0, 0)
        footer.setSpacing(10)
        self.download_btn = QPushButton("Baixar log")
        self.download_btn.clicked.connect(self.download_log)
        self.cancel_btn = QPushButton("Cancelar build")
        self.cancel_btn.setProperty("role", "danger")
        self.cancel_btn.clicked.connect(self.cancel_build)
        footer.addWidget(self.download_btn)
        footer.addStretch(1)
        footer.addWidget(self.cancel_btn)
        self.footer_widget.setVisible(show_footer_actions)
        layout.addWidget(self.footer_widget)

        self.set_theme("dark")

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.header.set_theme(theme)
        self.dot.setStyleSheet(f"background: {c['green']}; border-radius: 3px;")
        self.open_btn.setIcon(render_icon("external", 12, c["muted"], 1.7))
        self.download_btn.setIcon(render_icon("download", 13, c["sub"], 1.7))
        self.cancel_btn.setIcon(render_icon("stop", 12, c["red"], 1.8))


class DiskSpaceCard(Panel):
    """Disk availability or affected-volumes card matching the reference."""

    def __init__(self, title: str = "Espaço disponível", right_text: str = "VERIFICADO", parent=None) -> None:
        super().__init__(parent)
        self._theme = "dark"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        self.header = CardHeader("disk", title, right_text=right_text)
        layout.addWidget(self.header)

        self.rows_layout = QVBoxLayout()
        self.rows_layout.setSpacing(8)
        layout.addLayout(self.rows_layout)

        self.bar = ThinProgressBar("green", height=3)
        self.bar.set_progress(68.0)
        layout.addWidget(self.bar)

        self.note = QLabel("Os volumes exibidos refletem o armazenamento local detectado.")
        self.note.setProperty("role", "muted")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

    def set_volumes(self, rows: list[tuple[str, str, bool]], *, bar_percent: float = 68.0, bar_tone: str = "green", note: str = "") -> None:
        self._clear_layout(self.rows_layout)

        c = PALETTES.get(self._theme, PALETTES["dark"])
        for idx, (label_text, value_text, critical) in enumerate(rows):
            if idx > 0:
                self.rows_layout.addWidget(Hairline())
            row = QHBoxLayout()
            lbl = QLabel(label_text)
            lbl.setProperty("role", "muted")
            val = QLabel(value_text)
            val.setProperty("role", "mono-strong")
            if critical:
                val.setStyleSheet(f"color: {c['red']}; font-family: 'Cascadia Code', monospace; font-weight: 700;")
            row.addWidget(lbl, 1)
            row.addWidget(val)
            self.rows_layout.addLayout(row)

        self.bar.set_tone(bar_tone)
        self.bar.set_progress(bar_percent)
        if note:
            self.note.setText(note)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.header.set_theme(theme)
        self.bar.set_theme(theme)

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
            elif item.layout() is not None:
                DiskSpaceCard._clear_layout(item.layout())
                item.layout().deleteLater()
