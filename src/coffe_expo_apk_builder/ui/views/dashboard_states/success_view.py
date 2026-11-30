from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from coffe_expo_apk_builder.ui.components import CardHeader, Hairline, IconBadge, Panel, StatusChip
from coffe_expo_apk_builder.ui.icons import Icon, render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES
from coffe_expo_apk_builder.ui.views.dashboard_states.shared_cards import StagesCard
from coffe_expo_apk_builder.ui.widgets.hero_banners import StateHeroBanner


class SuccessView(QWidget):
    """State 04 — Concluído: Green StateHeroBanner + Artifact Card + Properties + Stages + Install Card."""

    export_apk = Signal()
    open_artifact = Signal()
    copy_artifact = Signal()
    open_devices = Signal()
    install_apk = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._theme = "dark"
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        self.hero = StateHeroBanner("green")
        root.addWidget(self.hero)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)

        left_col = QVBoxLayout()
        left_col.setSpacing(12)
        left_col.addWidget(self._build_artifact_card())
        self.stages_card = StagesCard()
        left_col.addWidget(self.stages_card)

        right_col = QVBoxLayout()
        right_col.setSpacing(12)
        right_col.addWidget(self._build_properties_card())
        right_col.addWidget(self._build_install_card())
        right_col.addStretch(1)

        grid.addLayout(left_col, 0, 0)
        grid.addLayout(right_col, 0, 1)
        grid.setColumnStretch(0, 7)
        grid.setColumnStretch(1, 4)
        root.addLayout(grid)
        root.addStretch(1)
        self.set_theme("dark")

    def _build_artifact_card(self) -> Panel:
        panel = Panel()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(9)

        self.valid_chip = StatusChip("VALIDADO", "green")
        self.artifact_header = CardHeader("package", "Artefato gerado", right_widget=self.valid_chip)
        layout.addWidget(self.artifact_header)

        inner = QFrame()
        inner.setObjectName("ArtifactInnerCard")
        inner_layout = QHBoxLayout(inner)
        inner_layout.setContentsMargins(14, 12, 14, 12)
        inner_layout.setSpacing(12)

        self.apk_badge = IconBadge("android", "green", 34, 17)
        inner_layout.addWidget(self.apk_badge)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self.apk_name = QLabel("app-arm64-v8a-release.apk")
        self.apk_name.setProperty("role", "mono-strong")
        self.apk_meta = QLabel("Nenhum APK validado nesta sessão.")
        self.apk_meta.setProperty("role", "muted")
        text_col.addWidget(self.apk_name)
        text_col.addWidget(self.apk_meta)
        inner_layout.addLayout(text_col, 1)

        self.integrity_icon = Icon("check", 13)
        self.integrity_label = QLabel("Íntegro")
        self.integrity_label.setStyleSheet("font-size: 8.5pt; font-weight: 700;")
        inner_layout.addWidget(self.integrity_icon)
        inner_layout.addWidget(self.integrity_label)
        layout.addWidget(inner)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.export_btn = QPushButton("Exportar APK")
        self.export_btn.setProperty("role", "primary")
        self.export_btn.clicked.connect(self.export_apk)
        self.open_btn = QPushButton("Abrir pasta")
        self.open_btn.clicked.connect(self.open_artifact)
        self.copy_btn = QPushButton("Copiar caminho")
        self.copy_btn.clicked.connect(self.copy_artifact)
        for b in (self.export_btn, self.open_btn, self.copy_btn):
            btn_row.addWidget(b)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        strip = QFrame()
        strip.setObjectName("InfoStrip")
        strip_layout = QHBoxLayout(strip)
        strip_layout.setContentsMargins(12, 8, 12, 8)
        strip_layout.setSpacing(8)
        self.strip_icon = Icon("info", 13)
        self.strip_label = QLabel("Release assinada com chave de debug do projeto; não indicada para distribuição pública.")
        self.strip_label.setProperty("role", "muted")
        self.strip_label.setWordWrap(True)
        strip_layout.addWidget(self.strip_icon)
        strip_layout.addWidget(self.strip_label, 1)
        layout.addWidget(strip)
        return panel

    def _build_properties_card(self) -> Panel:
        panel = Panel()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        self.props_header = CardHeader("info", "Propriedades do APK")
        layout.addWidget(self.props_header)

        self.props_rows = QVBoxLayout()
        self.props_rows.setSpacing(8)
        layout.addLayout(self.props_rows)
        return panel

    def _build_install_card(self) -> Panel:
        panel = Panel()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        self.install_header = CardHeader("phone", "Instalar no Android")
        layout.addWidget(self.install_header)

        box = QFrame()
        box.setObjectName("DashedDeviceBox")
        box_layout = QVBoxLayout(box)
        box_layout.setContentsMargins(16, 18, 16, 16)
        box_layout.setSpacing(8)
        box_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.phone_icon = Icon("phone", 20)
        box_layout.addWidget(self.phone_icon, 0, Qt.AlignmentFlag.AlignHCenter)

        self.device_title = QLabel("Aguardando autorização")
        self.device_title.setProperty("role", "body-strong")
        self.device_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box_layout.addWidget(self.device_title)

        self.device_desc = QLabel("Um dispositivo precisa aparecer autorizado no ADB para instalação.")
        self.device_desc.setProperty("role", "muted")
        self.device_desc.setWordWrap(True)
        self.device_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box_layout.addWidget(self.device_desc)

        self.devices_btn = QPushButton("Ver dispositivos")
        self.devices_btn.clicked.connect(self.open_devices)
        box_layout.addWidget(self.devices_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(box)

        self.install_btn = QPushButton("Instalar no celular")
        self.install_btn.setEnabled(False)
        self.install_btn.clicked.connect(self.install_apk)
        layout.addWidget(self.install_btn)

        self.install_note = QLabel("APK validado · aguardando dispositivo autorizado")
        self.install_note.setProperty("role", "muted")
        self.install_note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.install_note)
        return panel

    def set_properties(self, rows: list[tuple[str, str, str]]) -> None:
        self._clear_layout(self.props_rows)

        c = PALETTES.get(self._theme, PALETTES["dark"])
        for idx, (key, value, tone) in enumerate(rows):
            if idx > 0:
                self.props_rows.addWidget(Hairline())
            row = QHBoxLayout()
            k_lbl = QLabel(key)
            k_lbl.setProperty("role", "muted")
            v_lbl = QLabel(value)
            v_lbl.setProperty("role", "mono-strong")
            if tone == "green":
                v_lbl.setStyleSheet(f"color: {c['green']}; font-weight: 700;")
            row.addWidget(k_lbl, 1)
            row.addWidget(v_lbl)
            self.props_rows.addLayout(row)

    def set_artifact_display(self, filename: str, meta: str, integrity_text: str, valid: bool, installable: bool) -> None:
        self.apk_name.setText(filename)
        self.apk_meta.setText(meta)
        self.integrity_label.setText(integrity_text)
        self.valid_chip.setText("VALIDADO" if valid else "PENDENTE")
        self.valid_chip.set_tone("green" if valid else "amber")
        self.install_btn.setEnabled(installable)
        self.install_note.setText(
            "APK validado · pronto para instalar via ADB" if installable else "Valide assinatura e bundle antes de instalar"
        )

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.hero.set_theme(theme)
        self.stages_card.set_theme(theme)
        self.artifact_header.set_theme(theme)
        self.props_header.set_theme(theme)
        self.install_header.set_theme(theme)
        self.apk_badge.set_state("android", "green", theme)
        self.integrity_icon.set_color(c["green"])
        self.integrity_label.setStyleSheet(f"color: {c['green']}; font-size: 8.5pt; font-weight: 700;")
        self.strip_icon.set_color(c["muted"])
        self.phone_icon.set_color(c["muted"])
        self.export_btn.setIcon(render_icon("download", 13, c["amber_text"], 1.8))
        self.open_btn.setIcon(render_icon("folder", 13, c["sub"], 1.7))
        self.copy_btn.setIcon(render_icon("copy", 13, c["sub"], 1.7))
        self.devices_btn.setIcon(render_icon("refresh", 13, c["sub"], 1.7))
        self.install_btn.setIcon(render_icon("download", 13, c["sub"], 1.7))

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
                SuccessView._clear_layout(item.layout())
                item.layout().deleteLater()
