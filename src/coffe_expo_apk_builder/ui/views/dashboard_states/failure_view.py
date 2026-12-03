from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from coffe_expo_apk_builder.ui.components import CardHeader, Panel
from coffe_expo_apk_builder.ui.icons import Icon, render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES
from coffe_expo_apk_builder.ui.views.dashboard_states.shared_cards import DiskSpaceCard, ExecutionLogCard, StagesCard
from coffe_expo_apk_builder.ui.widgets.hero_banners import StateHeroBanner


class FailureView(QWidget):
    """State 03 — Falha: Red StateHeroBanner + Cause Callout + Stages + Recovery Steps + Log + Affected Volumes."""

    retry_build = Signal()
    review_settings = Signal()
    open_log = Signal()
    switch_cache_and_retry = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._theme = "dark"
        self._has_max_path_fix = False
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        self.hero = StateHeroBanner("red")
        root.addWidget(self.hero)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)

        left_col = QVBoxLayout()
        left_col.setSpacing(14)
        left_col.addWidget(self._build_callout())
        self.stages_card = StagesCard()
        left_col.addWidget(self.stages_card)
        self.log_card = ExecutionLogCard(
            title="Trecho do erro",
            right_text="Abrir log completo →",
            right_is_link=True,
            show_footer_actions=False,
        )
        self.log_card.open_log.connect(self.open_log)
        left_col.addWidget(self.log_card)

        right_col = QVBoxLayout()
        right_col.setSpacing(14)
        right_col.addWidget(self._build_recovery_card())
        self.disk_card = DiskSpaceCard("Volumes afetados", "")
        right_col.addWidget(self.disk_card)
        right_col.addStretch(1)

        grid.addLayout(left_col, 0, 0)
        grid.addLayout(right_col, 0, 1)
        grid.setColumnStretch(0, 7)
        grid.setColumnStretch(1, 4)
        root.addLayout(grid)
        root.addStretch(1)
        self.set_theme("dark")

    def _build_callout(self) -> QFrame:
        callout = QFrame()
        callout.setObjectName("CalloutCard")
        callout.setProperty("tone", "red")
        layout = QHBoxLayout(callout)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(12)

        self.callout_icon = Icon("warning", 18)
        layout.addWidget(self.callout_icon, 0, Qt.AlignmentFlag.AlignTop)

        text_col = QVBoxLayout()
        text_col.setSpacing(3)
        self.callout_title = QLabel("Espaço insuficiente ou falha no processo Gradle")
        self.callout_title.setStyleSheet("font-size: 10pt; font-weight: 700;")
        self.callout_body = QLabel("O processo retornou um erro. Consulte os passos recomendados e o log preservado para diagnóstico.")
        self.callout_body.setProperty("role", "subtitle")
        self.callout_body.setWordWrap(True)
        text_col.addWidget(self.callout_title)
        text_col.addWidget(self.callout_body)
        layout.addLayout(text_col, 1)
        return callout

    def _build_recovery_card(self) -> Panel:
        panel = Panel()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        self.recovery_header = CardHeader("sparkle", "Como resolver")
        layout.addWidget(self.recovery_header)

        self.steps_layout = QVBoxLayout()
        self.steps_layout.setSpacing(10)
        layout.addLayout(self.steps_layout)

        self.max_path_fix_button = QPushButton("Mudar cache Gradle para C:\\cg e tentar novamente")
        self.max_path_fix_button.setProperty("role", "primary")
        self.max_path_fix_button.setVisible(False)
        self.max_path_fix_button.clicked.connect(self.switch_cache_and_retry)
        layout.addWidget(self.max_path_fix_button)

        self.retry_button = QPushButton("Tentar novamente →")
        self.retry_button.setProperty("role", "primary")
        self.retry_button.clicked.connect(self.retry_build)
        layout.addWidget(self.retry_button)

        self.review_button = QPushButton("Revisar configurações")
        self.review_button.clicked.connect(self.review_settings)
        layout.addWidget(self.review_button)

        self.set_recovery_steps([
            ("01", "Verifique espaço livre nos volumes", "Confira o volume do Android SDK e o cache de compilação."),
            ("02", "Prefira a arquitetura ARM64", "Menos arquiteturas reduzem tempo e armazenamento necessário."),
            ("03", "Tente novamente após revisar o log", "O Gradle reutilizará tarefas incrementais quando possível."),
        ])
        return panel

    def set_max_path_action(self, visible: bool, target_path: str = "C:\\cg") -> None:
        """Show or hide the one-click MAX_PATH short-cache recovery CTA."""
        self._has_max_path_fix = bool(visible)
        self.max_path_fix_button.setText(f"Mudar cache Gradle para {target_path} e tentar novamente")
        self.max_path_fix_button.setVisible(self._has_max_path_fix)
        self.retry_button.setProperty("role", "" if self._has_max_path_fix else "primary")
        self.retry_button.style().unpolish(self.retry_button)
        self.retry_button.style().polish(self.retry_button)
        self.set_theme(self._theme)

    def set_failure_context(self, headline_cause: str, detail: str) -> None:
        self.callout_title.setText(headline_cause)
        self.callout_body.setText(detail)

    def set_recovery_steps(self, steps: list[tuple[str, str, str]]) -> None:
        self._clear_layout(self.steps_layout)

        c = PALETTES.get(self._theme, PALETTES["dark"])
        for num, title_text, desc_text in steps:
            row = QHBoxLayout()
            row.setSpacing(10)
            num_badge = QLabel(num)
            num_badge.setFixedSize(22, 22)
            num_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            num_badge.setStyleSheet(
                f"background: {c['surface2']}; color: {c['amber']}; border: 1px solid {c['line2']};"
                "border-radius: 6px; font-family: 'Cascadia Code', monospace; font-size: 7.5pt; font-weight: 700;"
            )
            row.addWidget(num_badge, 0, Qt.AlignmentFlag.AlignTop)

            col = QVBoxLayout()
            col.setSpacing(1)
            t = QLabel(title_text)
            t.setProperty("role", "body-strong")
            d = QLabel(desc_text)
            d.setProperty("role", "muted")
            d.setWordWrap(True)
            col.addWidget(t)
            col.addWidget(d)
            row.addLayout(col, 1)
            self.steps_layout.addLayout(row)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.hero.set_theme(theme)
        self.stages_card.set_theme(theme)
        self.log_card.set_theme(theme)
        self.disk_card.set_theme(theme)
        self.recovery_header.set_theme(theme)
        self.callout_icon.set_color(c["red"])
        self.callout_title.setStyleSheet(f"color: {c['red']}; font-size: 10pt; font-weight: 700;")
        self.max_path_fix_button.setIcon(render_icon("folder", 13, c["amber_text"], 1.8))
        retry_icon_color = c["sub"] if getattr(self, "_has_max_path_fix", False) else c["amber_text"]
        self.retry_button.setIcon(render_icon("refresh", 13, retry_icon_color, 1.8))
        self.review_button.setIcon(render_icon("settings", 13, c["sub"], 1.7))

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
                FailureView._clear_layout(item.layout())
                item.layout().deleteLater()
