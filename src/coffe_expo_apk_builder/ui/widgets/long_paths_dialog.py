from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication, QMouseEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from coffe_expo_apk_builder.services.environment_service import (
    WINDOWS_LONG_PATHS_POWERSHELL_CMD,
    WINDOWS_LONG_PATHS_REG_CMD,
    is_windows_long_paths_enabled,
)
from coffe_expo_apk_builder.ui.components import IconBadge, Panel, StatusChip
from coffe_expo_apk_builder.ui.icons import Icon, render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES, stylesheet


class _LongPathsTitleBar(QFrame):
    """Draggable frameless title bar matching the application's themed modal chrome."""

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("FileBrowserTitleBar")
        self.setFixedHeight(46)
        self._drag_origin: QPoint | None = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 10, 0)
        layout.setSpacing(10)
        self.icon = Icon("terminal", 15)
        self.title_label = QLabel(title)
        self.title_label.setProperty("role", "body-strong")
        self.close_btn = QPushButton()
        self.close_btn.setProperty("role", "win-ctrl")
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.setAccessibleName("Fechar guia de caminhos longos")
        layout.addWidget(self.icon)
        layout.addWidget(self.title_label, 1)
        layout.addWidget(self.close_btn)

    def set_theme(self, theme: str) -> None:
        c = PALETTES.get(theme, PALETTES["dark"])
        self.icon.set_color(c["amber"])
        self.close_btn.setIcon(render_icon("close", 13, c["sub"], 1.7))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if not isinstance(child, QPushButton):
                self._drag_origin = event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._drag_origin is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.window().move(event.globalPosition().toPoint() - self._drag_origin)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        self._drag_origin = None
        super().mouseReleaseEvent(event)


class LongPathsDialog(QDialog):
    """Themed modal with copyable Windows LongPathsEnabled commands and live registry recheck."""

    def __init__(
        self,
        *,
        theme: str = "dark",
        check_fn: Callable[[], bool] | None = None,
        on_recheck: Callable[[bool], None] | None = None,
        on_copied: Callable[[str], None] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._theme = "light" if theme == "light" else "dark"
        self._check_fn = check_fn or is_windows_long_paths_enabled
        self._on_recheck = on_recheck
        self._on_copied = on_copied
        self._enabled = bool(self._check_fn())

        self.setWindowTitle("Ativar caminhos longos no Windows")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setModal(True)
        self.setMinimumSize(640, 500)
        self.resize(680, 540)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        root = QFrame()
        root.setObjectName("FileBrowserRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        outer.addWidget(root)

        self.titlebar = _LongPathsTitleBar("Ativar caminhos longos no Windows")
        self.titlebar.close_btn.clicked.connect(self.reject)
        root_layout.addWidget(self.titlebar)

        body = QVBoxLayout()
        body.setContentsMargins(20, 16, 20, 14)
        body.setSpacing(12)

        hero = Panel()
        h_layout = QHBoxLayout(hero)
        h_layout.setContentsMargins(14, 12, 14, 12)
        h_layout.setSpacing(12)
        self.hero_badge = IconBadge("terminal", "green" if self._enabled else "amber", 38, 18, self._theme)
        h_layout.addWidget(self.hero_badge)
        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self.headline = QLabel("Suporte nativo a caminhos longos (LongPathsEnabled)")
        self.headline.setStyleSheet("font-size: 11.5pt; font-weight: 700;")
        self.subtitle = QLabel(
            "Remove o limite clássico MAX_PATH (260 caracteres) do Windows para compilações React Native 0.86+ e Expo SDK recentes."
        )
        self.subtitle.setProperty("role", "muted")
        self.subtitle.setWordWrap(True)
        text_col.addWidget(self.headline)
        text_col.addWidget(self.subtitle)
        h_layout.addLayout(text_col, 1)
        self.status_chip = StatusChip("Ativado" if self._enabled else "Desativado", "green" if self._enabled else "amber")
        h_layout.addWidget(self.status_chip, 0, Qt.AlignmentFlag.AlignTop)
        body.addWidget(hero)

        steps_label = QLabel(
            "1. Abra o PowerShell ou o Prompt de Comando como Administrador.\n"
            "2. Execute um dos comandos abaixo para gravar LongPathsEnabled = 1 no registro do Windows.\n"
            "3. Clique em Verificar novamente (se o sistema mantiver o limite na sessão atual, reinicie o aplicativo ou o computador)."
        )
        steps_label.setProperty("role", "subtitle")
        steps_label.setWordWrap(True)
        body.addWidget(steps_label)

        ps_panel, self.powershell_box, self.copy_powershell_btn = self._build_command_section(
            "PowerShell (executar como Administrador)",
            WINDOWS_LONG_PATHS_POWERSHELL_CMD,
            "Copiar PowerShell",
            primary=True,
            command_label="PowerShell",
        )
        body.addWidget(ps_panel)

        reg_panel, self.reg_box, self.copy_reg_btn = self._build_command_section(
            "Prompt de Comando / reg.exe (executar como Administrador)",
            WINDOWS_LONG_PATHS_REG_CMD,
            "Copiar reg.exe",
            primary=False,
            command_label="reg.exe",
        )
        body.addWidget(reg_panel)

        self.feedback_label = QLabel(
            "LongPathsEnabled já está ativo neste sistema."
            if self._enabled
            else "Chave no registro: HKLM\\SYSTEM\\CurrentControlSet\\Control\\FileSystem\\LongPathsEnabled"
        )
        self.feedback_label.setProperty("tone", "green" if self._enabled else "blue")
        self.feedback_label.setWordWrap(True)
        body.addWidget(self.feedback_label)
        body.addStretch(1)

        root_layout.addLayout(body, 1)

        footer = QFrame()
        footer.setObjectName("FileBrowserFooter")
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(20, 10, 20, 12)
        f_layout.setSpacing(8)

        self.recheck_btn = QPushButton("Verificar novamente")
        self.recheck_btn.clicked.connect(self.recheck_status)
        self.close_btn = QPushButton("Fechar")
        self.close_btn.clicked.connect(self.accept)
        f_layout.addWidget(self.recheck_btn)
        f_layout.addStretch(1)
        f_layout.addWidget(self.close_btn)
        root_layout.addWidget(footer)

        self.set_theme(self._theme)

    def _build_command_section(
        self,
        title: str,
        command: str,
        button_text: str,
        *,
        primary: bool,
        command_label: str,
    ) -> tuple[Panel, QPlainTextEdit, QPushButton]:
        panel = Panel()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        heading = QLabel(title)
        heading.setProperty("role", "eyebrow")
        button = QPushButton(button_text)
        if primary:
            button.setProperty("role", "primary")
        button.clicked.connect(lambda: self._copy_command(command, command_label))
        header.addWidget(heading, 1)
        header.addWidget(button)
        layout.addLayout(header)

        box = QPlainTextEdit()
        box.setReadOnly(True)
        box.setPlainText(command)
        box.setFixedHeight(58)
        box.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        box.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        box.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        layout.addWidget(box)
        return panel, box, button

    def _set_feedback(self, message: str, tone: str) -> None:
        self.feedback_label.setText(message)
        self.feedback_label.setProperty("tone", tone)
        self.feedback_label.style().unpolish(self.feedback_label)
        self.feedback_label.style().polish(self.feedback_label)

    def _copy_command(self, command: str, label: str) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(command)
        self._set_feedback(f"Comando {label} copiado para a área de transferência.", "green")
        if self._on_copied is not None:
            self._on_copied(label)

    def recheck_status(self) -> bool:
        """Re-read the Windows LongPathsEnabled registry state and update dialog badges."""
        self._enabled = bool(self._check_fn())
        tone = "green" if self._enabled else "amber"
        self.status_chip.setText("Ativado" if self._enabled else "Desativado")
        self.status_chip.set_tone(tone)
        self.hero_badge.set_state("check" if self._enabled else "terminal", tone, self._theme)
        if self._enabled:
            self._set_feedback("LongPathsEnabled=1 confirmado no registro do Windows.", "green")
        else:
            self._set_feedback(
                "LongPathsEnabled ainda está desativado (valor diferente de 1). Execute o comando como Administrador e tente novamente.",
                "amber",
            )
        if self._on_recheck is not None:
            self._on_recheck(self._enabled)
        return self._enabled

    def set_theme(self, theme: str) -> None:
        self._theme = "light" if theme == "light" else "dark"
        self.setStyleSheet(stylesheet(self._theme))
        self.titlebar.set_theme(self._theme)
        c = PALETTES.get(self._theme, PALETTES["dark"])
        self.hero_badge.set_state(theme=self._theme)
        box_style = (
            f"QPlainTextEdit {{"
            f"background: {c['surface2']};"
            f"color: {c['text']};"
            f"border: 1px solid {c['line']};"
            f"border-radius: 7px;"
            f"padding: 6px 10px;"
            f"font-family: 'Cascadia Mono', 'Consolas', monospace;"
            f"font-size: 8.5pt;"
            f"}}"
        )
        self.powershell_box.setStyleSheet(box_style)
        self.reg_box.setStyleSheet(box_style)
        self.copy_powershell_btn.setIcon(render_icon("copy", 13, c["amber_text"], 1.8))
        self.copy_reg_btn.setIcon(render_icon("copy", 13, c["sub"], 1.7))
        self.recheck_btn.setIcon(render_icon("refresh", 13, c["sub"], 1.7))
