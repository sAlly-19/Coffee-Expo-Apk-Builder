from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from coffe_expo_apk_builder.ui.components import CardHeader, Hairline, Panel, StatusChip
from coffe_expo_apk_builder.ui.icons import render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES


class BuildsPage(QWidget):
    """Dedicated Compilações view for monitoring, filtering, and exporting Gradle output."""

    start_build = Signal()
    start_demo = Signal()
    cancel_build = Signal()
    open_log = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._theme = "dark"
        self._lines: list[str] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 18, 26, 22)
        root.setSpacing(14)

        head = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(3)
        eyebrow = QLabel("EXECUÇÃO / TERMINAL GRADLE")
        eyebrow.setProperty("role", "eyebrow")
        title = QLabel("Compilações e saída ao vivo")
        title.setProperty("role", "title")
        sub = QLabel("Acompanhe o fluxo completo do Gradle Wrapper, filtre linhas de diagnóstico ou exporte o log preservado.")
        sub.setProperty("role", "subtitle")
        for w in (eyebrow, title, sub):
            title_col.addWidget(w)
        head.addLayout(title_col, 1)
        self.state_chip = StatusChip("Ocioso", "neutral")
        head.addWidget(self.state_chip, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(head)

        panel = Panel()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        self.header = CardHeader("terminal", "Console da compilação", right_text="GRADLE WRAPPER")
        layout.addWidget(self.header)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("Filtrar saída por tarefa, erro ou biblioteca...")
        self.filter_input.textChanged.connect(self._apply_filter)
        toolbar.addWidget(self.filter_input, 1)

        self.copy_btn = QPushButton("Copiar saída")
        self.copy_btn.clicked.connect(self._copy_output)
        self.open_log_btn = QPushButton("Abrir arquivo de log")
        self.open_log_btn.setEnabled(False)
        self.open_log_btn.clicked.connect(self.open_log)
        toolbar.addWidget(self.copy_btn)
        toolbar.addWidget(self.open_log_btn)
        layout.addLayout(toolbar)

        box = QFrame()
        box.setObjectName("ConsoleBox")
        box_layout = QVBoxLayout(box)
        box_layout.setContentsMargins(0, 0, 0, 0)
        box_layout.setSpacing(0)

        box_head = QFrame()
        box_head.setObjectName("ConsoleHeader")
        bh = QHBoxLayout(box_head)
        bh.setContentsMargins(12, 7, 12, 7)
        self.stream_label = QLabel("SAÍDA DO GRADLE · aguardando execução")
        self.stream_label.setProperty("role", "eyebrow")
        self.line_count_label = QLabel("0 linhas")
        self.line_count_label.setProperty("role", "mono")
        bh.addWidget(self.stream_label)
        bh.addStretch(1)
        bh.addWidget(self.line_count_label)
        box_layout.addWidget(box_head)

        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setMaximumBlockCount(1500)
        self.console.setMinimumHeight(340)
        self.console.setPlaceholderText("Inicie uma compilação ou prévia demonstrativa para acompanhar a saída completa.")
        box_layout.addWidget(self.console)
        layout.addWidget(box, 1)

        layout.addWidget(Hairline())

        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.build_btn = QPushButton("Gerar APK")
        self.build_btn.setProperty("role", "primary")
        self.build_btn.setEnabled(False)
        self.build_btn.clicked.connect(self.start_build)
        self.demo_btn = QPushButton("Executar prévia demonstrativa")
        self.demo_btn.clicked.connect(self.start_demo)
        self.cancel_btn = QPushButton("Cancelar execução")
        self.cancel_btn.setProperty("role", "danger")
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self.cancel_build)
        actions.addWidget(self.build_btn)
        actions.addWidget(self.demo_btn)
        actions.addStretch(1)
        actions.addWidget(self.cancel_btn)
        layout.addLayout(actions)

        root.addWidget(panel, 1)
        self.set_theme("dark")

    def set_can_build(self, enabled: bool) -> None:
        self.build_btn.setEnabled(enabled and not self.cancel_btn.isVisible())

    def set_busy(self, active: bool, simulated: bool = False) -> None:
        self.build_btn.setVisible(not active)
        self.demo_btn.setEnabled(not active)
        self.cancel_btn.setVisible(active)
        if active:
            self.state_chip.setText("Simulação ativa" if simulated else "Compilando")
            self.state_chip.set_tone("amber")
            self.stream_label.setText("SAÍDA DO GRADLE · streaming")
            self.open_log_btn.setEnabled(True)
        else:
            self.state_chip.setText("Finalizado")
            self.state_chip.set_tone("neutral")
            self.stream_label.setText("SAÍDA DO GRADLE · encerrado")

    def clear_output(self) -> None:
        self._lines.clear()
        self.console.clear()
        self.line_count_label.setText("0 linhas")

    def append_output(self, chunk: str) -> None:
        new_lines = chunk.splitlines()
        if not new_lines:
            return
        self._lines.extend(new_lines)
        if len(self._lines) > 1500:
            self._lines = self._lines[-1500:]
        query = self.filter_input.text().strip().casefold()
        if query:
            matching = [line for line in new_lines if query in line.casefold()]
            if matching:
                self.console.appendPlainText("\n".join(matching))
        else:
            self.console.appendPlainText("\n".join(new_lines))
        self.line_count_label.setText(f"{len(self._lines)} linhas")
        self.open_log_btn.setEnabled(True)

    def _apply_filter(self, query: str) -> None:
        needle = query.strip().casefold()
        if not needle:
            self.console.setPlainText("\n".join(self._lines))
        else:
            filtered = [line for line in self._lines if needle in line.casefold()]
            self.console.setPlainText("\n".join(filtered))

    def _copy_output(self) -> None:
        text = self.console.toPlainText()
        if text:
            QGuiApplication.clipboard().setText(text)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.header.set_theme(theme)
        self.copy_btn.setIcon(render_icon("copy", 13, c["sub"], 1.7))
        self.open_log_btn.setIcon(render_icon("external", 13, c["sub"], 1.7))
        self.build_btn.setIcon(render_icon("play", 12, c["amber_text"], 1.8))
        self.cancel_btn.setIcon(render_icon("stop", 12, c["red"], 1.8))
