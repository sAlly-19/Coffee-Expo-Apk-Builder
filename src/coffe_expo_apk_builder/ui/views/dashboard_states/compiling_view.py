from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from coffe_expo_apk_builder.ui.components import CardHeader, Hairline, Panel
from coffe_expo_apk_builder.ui.theme import PALETTES
from coffe_expo_apk_builder.ui.views.dashboard_states.shared_cards import DiskSpaceCard, ExecutionLogCard, StagesCard
from coffe_expo_apk_builder.ui.widgets.hero_banners import StateHeroBanner


class CompilingView(QWidget):
    """State 02 — Compilando: Amber StateHeroBanner + Stages, Build Details, Streaming Log, Disk."""

    open_log = Signal()
    download_log = Signal()
    cancel_build = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._theme = "dark"
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        self.hero = StateHeroBanner("amber")
        root.addWidget(self.hero)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)

        self.stages_card = StagesCard()
        self.details_card = self._build_details_card()
        self.log_card = ExecutionLogCard(
            title="Registro de execução",
            right_text="ATUALIZAÇÃO CONTÍNUA",
            right_is_link=False,
            show_footer_actions=True,
        )
        self.log_card.open_log.connect(self.open_log)
        self.log_card.download_log.connect(self.download_log)
        self.log_card.cancel_build.connect(self.cancel_build)
        self.disk_card = DiskSpaceCard("Espaço disponível", "VERIFICADO")

        grid.addWidget(self.stages_card, 0, 0)
        grid.addWidget(self.details_card, 0, 1, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(self.log_card, 1, 0)
        grid.addWidget(self.disk_card, 1, 1, Qt.AlignmentFlag.AlignTop)
        grid.setColumnStretch(0, 7)
        grid.setColumnStretch(1, 4)
        root.addLayout(grid)
        root.addStretch(1)

    def _build_details_card(self) -> Panel:
        panel = Panel()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        self.details_header = CardHeader("info", "Detalhes do build")
        layout.addWidget(self.details_header)

        self.details_rows = QVBoxLayout()
        self.details_rows.setSpacing(8)
        layout.addLayout(self.details_rows)
        return panel

    def set_details(self, rows: list[tuple[str, str, bool]]) -> None:
        self._clear_layout(self.details_rows)

        c = PALETTES.get(self._theme, PALETTES["dark"])
        for idx, (key, val, highlight) in enumerate(rows):
            if idx > 0:
                self.details_rows.addWidget(Hairline())
            row = QHBoxLayout()
            k_lbl = QLabel(key)
            k_lbl.setProperty("role", "muted")
            v_lbl = QLabel(val)
            v_lbl.setProperty("role", "mono-strong")
            if highlight:
                v_lbl.setStyleSheet(f"color: {c['amber']}; font-weight: 700;")
            row.addWidget(k_lbl, 1)
            row.addWidget(v_lbl)
            self.details_rows.addLayout(row)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.hero.set_theme(theme)
        self.stages_card.set_theme(theme)
        self.details_header.set_theme(theme)
        self.log_card.set_theme(theme)
        self.disk_card.set_theme(theme)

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
                CompilingView._clear_layout(item.layout())
                item.layout().deleteLater()
