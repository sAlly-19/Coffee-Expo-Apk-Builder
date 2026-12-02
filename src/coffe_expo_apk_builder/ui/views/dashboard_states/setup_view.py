from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from coffe_expo_apk_builder.domain.models import Architecture, CheckStatus, EnvironmentReport
from coffe_expo_apk_builder.ui.components import CardHeader, ElidedLabel, Hairline, IconBadge, Panel, RadioIndicator, StatusChip, ThemedCheckBox
from coffe_expo_apk_builder.ui.icons import Icon, render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES
from coffe_expo_apk_builder.ui.views.dashboard_states.shared_cards import DiskSpaceCard
from coffe_expo_apk_builder.ui.widgets.hero_banners import ProjectActiveBanner


class ArchCard(QFrame):
    """Selectable architecture option card with icon, title, radio indicator, and description."""

    clicked = Signal(Architecture)

    def __init__(self, architecture: Architecture, title: str, subtitle: str, icon_name: str, parent=None) -> None:
        super().__init__(parent)
        self.architecture = architecture
        self._selected = False
        self._theme = "dark"
        self.setObjectName("ArchCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.icon = Icon(icon_name, 15)
        self.title_label = QLabel(title)
        self.title_label.setProperty("role", "body-strong")
        self.title_label.setStyleSheet("font-size: 10pt; font-weight: 700;")
        self.radio = RadioIndicator(False)
        top.addWidget(self.icon)
        top.addWidget(self.title_label)
        top.addStretch(1)
        top.addWidget(self.radio)
        layout.addLayout(top)

        self.desc = QLabel(subtitle)
        self.desc.setProperty("role", "muted")
        self.desc.setWordWrap(True)
        layout.addWidget(self.desc)

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self.setProperty("selected", "true" if selected else "false")
        self.radio.set_checked(selected)
        self.style().unpolish(self)
        self.style().polish(self)
        self._refresh_colors()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.radio.set_theme(theme)
        self._refresh_colors()

    def _refresh_colors(self) -> None:
        c = PALETTES.get(self._theme, PALETTES["dark"])
        self.icon.set_color(c["amber"] if self._selected else c["muted"])

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.architecture)
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clicked.emit(self.architecture)
            return
        super().keyPressEvent(event)


class SetupView(QWidget):
    """State 01 — Configuração: ProjectActiveBanner + 7:4 grid matching reference."""

    select_project = Signal()
    select_export = Signal()
    start_build = Signal()
    architecture_changed = Signal(Architecture)
    show_environment = Signal()
    show_history = Signal()
    setup_toolchain = Signal()
    low_memory_toggled = Signal(bool)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._theme = "dark"
        self._can_build = False
        self._has_project = False
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        self.banner = ProjectActiveBanner()
        self.banner.change_project.connect(self.select_project)
        root.addWidget(self.banner)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)

        grid.addWidget(self._build_config_card(), 0, 0, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(self._build_env_card(), 0, 1, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(self._build_recent_card(), 1, 0, Qt.AlignmentFlag.AlignTop)
        self.disk_card = DiskSpaceCard("Espaço disponível", "AGUARDANDO")
        self.disk_card.setMinimumWidth(0)
        grid.addWidget(self.disk_card, 1, 1, Qt.AlignmentFlag.AlignTop)
        grid.setColumnStretch(0, 7)
        grid.setColumnStretch(1, 4)
        root.addLayout(grid)
        root.addStretch(1)

        self.set_architecture(Architecture.ARM64)
        self.set_theme("dark")

    def _build_config_card(self) -> Panel:
        panel = Panel()
        panel.setMinimumWidth(0)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(9)

        self.cfg_header = CardHeader("settings", "Configurar compilação", right_text="RELEASE · APK")
        layout.addWidget(self.cfg_header)

        arch_label = QLabel("ARQUITETURA DO APK")
        arch_label.setProperty("role", "eyebrow")
        layout.addWidget(arch_label)

        arch_row = QHBoxLayout()
        arch_row.setSpacing(12)
        self.arm64_card = ArchCard(
            Architecture.ARM64,
            "ARM64",
            "Mais leve e rápido.\nPara dispositivos arm64-v8a.",
            "cpu",
        )
        self.universal_card = ArchCard(
            Architecture.UNIVERSAL,
            "Universal",
            "Respeita as arquiteturas\nconfiguradas no projeto.",
            "layers",
        )
        self.arm64_card.clicked.connect(self._on_arch_clicked)
        self.universal_card.clicked.connect(self._on_arch_clicked)
        arch_row.addWidget(self.arm64_card, 1)
        arch_row.addWidget(self.universal_card, 1)
        layout.addLayout(arch_row)

        dest_label = QLabel("DESTINO DO APK EXPORTADO")
        dest_label.setProperty("role", "eyebrow")
        layout.addWidget(dest_label)

        path_bar = QFrame()
        path_bar.setObjectName("PathInputBar")
        path_layout = QHBoxLayout(path_bar)
        path_layout.setContentsMargins(12, 6, 8, 6)
        path_layout.setSpacing(8)
        self.path_icon = Icon("folder", 14)
        self.export_path = ElidedLabel("AppData\\Local\\Coffe Expo Apk Builder\\APKs", Qt.TextElideMode.ElideMiddle)
        self.export_path.setProperty("role", "mono")
        self.browse_btn = QPushButton()
        self.browse_btn.setProperty("role", "ghost")
        self.browse_btn.setFixedSize(26, 24)
        self.browse_btn.setToolTip("Escolher pasta de destino")
        self.browse_btn.setAccessibleName("Escolher pasta de destino do APK")
        self.browse_btn.clicked.connect(self.select_export)
        path_layout.addWidget(self.path_icon)
        path_layout.addWidget(self.export_path, 1)
        path_layout.addWidget(self.browse_btn)
        layout.addWidget(path_bar)

        self.low_memory_check = ThemedCheckBox(
            "Modo econômico de memória (evita queda de RAM no C++ / NDK)",
            theme=self._theme,
        )
        self.low_memory_check.setToolTip(
            "Limita Gradle e CMake para 1 tarefa por vez (--max-workers=1), reduzindo picos de memória RAM."
        )
        self.low_memory_check.toggled.connect(self.low_memory_toggled)
        layout.addWidget(self.low_memory_check)

        layout.addWidget(Hairline())

        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.shield_icon = Icon("shield", 16)
        sign_col = QVBoxLayout()
        sign_col.setSpacing(1)
        self.signing_label = ElidedLabel("Assinatura detectada: aguardando projeto")
        self.signing_label.setProperty("role", "muted")
        self.gradle_sublabel = ElidedLabel("Gradle Wrapper do projeto")
        self.gradle_sublabel.setProperty("role", "muted")
        self.gradle_sublabel.setStyleSheet("font-size: 7.8pt;")
        sign_col.addWidget(self.signing_label)
        sign_col.addWidget(self.gradle_sublabel)
        footer.addWidget(self.shield_icon)
        footer.addLayout(sign_col, 1)

        self.build_button = QPushButton("Gerar APK")
        self.build_button.setProperty("role", "primary")
        self.build_button.setEnabled(False)
        self.build_button.clicked.connect(self.start_build)
        footer.addWidget(self.build_button)
        layout.addLayout(footer)

        self.blocker_label = QLabel("Selecione um projeto Expo para liberar a compilação.")
        self.blocker_label.setProperty("role", "muted")
        self.blocker_label.setWordWrap(True)
        layout.addWidget(self.blocker_label)
        return panel

    def _build_env_card(self) -> Panel:
        panel = Panel()
        panel.setMinimumWidth(0)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(8)

        self.env_details_btn = QPushButton("Detalhes →")
        self.env_details_btn.setProperty("role", "link")
        self.env_details_btn.clicked.connect(self.show_environment)
        self.env_header = CardHeader("sparkle", "Ambiente de build", right_widget=self.env_details_btn)
        layout.addWidget(self.env_header)

        self.env_rows = QVBoxLayout()
        self.env_rows.setSpacing(5)
        layout.addLayout(self.env_rows)

        self.env_empty = QLabel("Selecione um projeto Expo para diagnosticar Node.js, JDK, SDK e Gradle.")
        self.env_empty.setProperty("role", "muted")
        self.env_empty.setWordWrap(True)
        layout.addWidget(self.env_empty)

        layout.addWidget(Hairline())

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.env_footer_text = QLabel("Aguardando verificação")
        self.env_footer_text.setProperty("role", "muted")
        self.setup_tools_btn = QPushButton("Baixar ferramentas")
        self.setup_tools_btn.setProperty("role", "link")
        self.setup_tools_btn.setVisible(False)
        self.setup_tools_btn.clicked.connect(self.setup_toolchain)
        self.env_footer_pill = StatusChip("PENDENTE", "neutral")
        footer.addWidget(self.env_footer_text, 1)
        footer.addWidget(self.setup_tools_btn)
        footer.addWidget(self.env_footer_pill)
        layout.addLayout(footer)
        return panel

    def _build_recent_card(self) -> Panel:
        panel = Panel()
        panel.setMinimumWidth(0)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        self.recent_btn = QPushButton("Ver histórico →")
        self.recent_btn.setProperty("role", "link")
        self.recent_btn.clicked.connect(self.show_history)
        self.recent_header = CardHeader("history", "Compilações recentes", right_widget=self.recent_btn)
        layout.addWidget(self.recent_header)

        self.recent_rows = QVBoxLayout()
        self.recent_rows.setSpacing(8)
        layout.addLayout(self.recent_rows)

        self.recent_empty = QLabel("As tentativas reais aparecerão aqui.")
        self.recent_empty.setProperty("role", "muted")
        layout.addWidget(self.recent_empty)
        return panel

    def _on_arch_clicked(self, arch: Architecture) -> None:
        self.set_architecture(arch)
        self.architecture_changed.emit(arch)

    def set_architecture(self, arch: Architecture) -> None:
        self.arm64_card.set_selected(arch == Architecture.ARM64)
        self.universal_card.set_selected(arch == Architecture.UNIVERSAL)

    def set_low_memory(self, active: bool) -> None:
        self.low_memory_check.blockSignals(True)
        self.low_memory_check.setChecked(bool(active))
        self.low_memory_check.blockSignals(False)

    def set_project(self, root: Path, name: str, expo: str, export_dir: Path, package_id: str = "", signing: str = "chave de debug") -> None:
        self._has_project = True
        self.banner.set_project(name, expo, package_id, str(root), "Analisando...", "blue")
        self.export_path.setText(str(export_dir))
        self.signing_label.setText(f"Assinatura detectada: {signing}")
        self.build_button.setEnabled(True)

    def set_export_directory(self, directory: Path) -> None:
        self.export_path.setText(str(directory))

    def set_report(self, report: EnvironmentReport) -> None:
        self._can_build = report.can_build
        self.banner.set_project(
            report.project_name,
            report.expo_version,
            report.application_id,
            str(report.project_root),
            "Pronto para compilar" if report.can_build else "Ação necessária",
            "green" if report.can_build else "amber",
        )
        self.signing_label.setText(f"Assinatura detectada: {report.signing_summary}")
        self.gradle_sublabel.setText(
            f"Tarefa :{report.detected_module}:assembleRelease" if report.detected_module else "Gradle Wrapper do projeto"
        )
        self.blocker_label.setVisible(not report.can_build)
        if not report.can_build:
            self.blocker_label.setText(report.blockers[0] if report.blockers else "Resolva os requisitos pendentes antes de compilar.")
        self.build_button.setEnabled(self._has_project)

        self._clear_layout(self.env_rows)
        self.env_empty.setVisible(False)
        c = PALETTES.get(self._theme, PALETTES["dark"])
        for idx, check in enumerate(report.checks):
            if idx > 0:
                self.env_rows.addWidget(Hairline())
            row = QHBoxLayout()
            row.setSpacing(10)
            if check.status == CheckStatus.READY:
                tone, icon_name, state_text = "green", "check", "Pronto"
            elif check.key == "adb":
                tone, icon_name, state_text = "amber", "phone", "Opcional"
            elif check.key == "path-length":
                tone, icon_name, state_text = "amber", "warning", "Aviso"
            elif check.status == CheckStatus.ACTION:
                tone, icon_name, state_text = "amber", "layers", "Aguardando SDK"
            elif check.status == CheckStatus.INCOMPATIBLE:
                tone, icon_name, state_text = "red", "warning", "Incompatível"
            elif not check.required:
                tone, icon_name, state_text = "blue", "layers", "Opcional"
            else:
                tone, icon_name, state_text = "amber", "warning", "Verificar"

            row.addWidget(IconBadge(icon_name, tone, 26, 13, self._theme))

            col = QVBoxLayout()
            col.setSpacing(0)
            name_lbl = QLabel(check.label)
            name_lbl.setProperty("role", "body-strong")
            sub_parts = [part for part in (check.version, check.source or check.detail) if part]
            sub_lbl = ElidedLabel(" · ".join(sub_parts) or check.detail or "Detectado")
            sub_lbl.setProperty("role", "muted")
            sub_lbl.setStyleSheet("font-size: 7.8pt;")
            col.addWidget(name_lbl)
            col.addWidget(sub_lbl)
            row.addLayout(col, 1)

            status_lbl = QLabel(state_text)
            status_color = c["green"] if tone == "green" else c["red"] if tone == "red" else c["amber"]
            status_lbl.setStyleSheet(f"color: {status_color}; font-size: 8.5pt; font-weight: 650;")
            row.addWidget(status_lbl)
            self.env_rows.addLayout(row)

        ready_count = sum(1 for item in report.checks if item.required and item.is_ready)
        total_req = sum(1 for item in report.checks if item.required)
        has_downloadable = any(
            item.key in {"jdk", "sdk", "sdkmanager", "platform", "build-tools", "ndk"}
            and item.status != CheckStatus.READY
            and (item.required or item.key in {"jdk", "sdk", "sdkmanager"})
            for item in report.checks
        )
        self.setup_tools_btn.setVisible(has_downloadable)
        self.env_footer_text.setText(f"{ready_count} de {total_req} requisitos essenciais verificados")
        self.env_footer_pill.setText("PRONTO" if report.can_build else "PENDENTE")
        self.env_footer_pill.set_tone("green" if report.can_build else "amber")

        vol_rows: list[tuple[str, str, bool]] = []
        for volume, free_bytes in report.disk_free.items():
            gb = free_bytes / (1024**3)
            vol_rows.append((f"Volume {volume}", f"{gb:.1f} GB livres", gb < 5.0))
        self.disk_card.header.right_label.setText("VERIFICADO")
        self.disk_card.set_volumes(
            vol_rows or [("Volume local", "Não medido", False)],
            bar_percent=78.0 if report.can_build else 38.0,
            bar_tone="green" if report.can_build else "amber",
            note="Volumes utilizados pelo projeto, Android SDK e cache Gradle.",
        )

    def set_recent_runs(self, records: list[dict]) -> None:
        self._clear_layout(self.recent_rows)
        real_records = [r for r in records if not r.get("simulated")][:2]
        self.recent_empty.setVisible(not real_records)
        for idx, rec in enumerate(real_records):
            if idx > 0:
                self.recent_rows.addWidget(Hairline())
            ok = rec.get("status") == "success"
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(IconBadge("check" if ok else "x", "green" if ok else "red", 28, 13, self._theme))

            col = QVBoxLayout()
            col.setSpacing(1)
            arch = str(rec.get("architecture", "arm64-v8a")).upper()
            title = QLabel(f"Release · {arch}")
            title.setProperty("role", "body-strong")
            detail_text = rec.get("error_summary") or ("APK validado" if ok else "Falha na compilação")
            att = str(rec.get("attempt_id", ""))[:6]
            sub = ElidedLabel(f"#{att} · {detail_text}" if att else detail_text)
            sub.setProperty("role", "muted")
            sub.setStyleSheet("font-size: 7.8pt;")
            col.addWidget(title)
            col.addWidget(sub)
            row.addLayout(col, 1)

            date_text = str(rec.get("started_at", "")).replace("T", " ")[:10]
            date_lbl = QLabel(date_text or "Recente")
            date_lbl.setProperty("role", "muted")
            row.addWidget(date_lbl)
            row.addWidget(StatusChip("Concluída" if ok else "Falhou", "green" if ok else "red"))
            self.recent_rows.addLayout(row)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.banner.set_theme(theme)
        self.cfg_header.set_theme(theme)
        self.env_header.set_theme(theme)
        self.recent_header.set_theme(theme)
        self.disk_card.set_theme(theme)
        self.arm64_card.set_theme(theme)
        self.universal_card.set_theme(theme)
        self.low_memory_check.set_theme(theme)
        self.path_icon.set_color(c["muted"])
        self.shield_icon.set_color(c["muted"])
        self.browse_btn.setIcon(render_icon("dots", 14, c["sub"], 1.8))
        self.build_button.setIcon(render_icon("play", 12, c["amber_text"], 1.8))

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
                SetupView._clear_layout(item.layout())
                item.layout().deleteLater()
