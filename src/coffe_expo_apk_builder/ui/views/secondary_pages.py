from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from coffe_expo_apk_builder import __version__
from coffe_expo_apk_builder.domain.models import EnvironmentReport
from coffe_expo_apk_builder.services.environment_service import (
    MAX_PATH_CACHE_MARGIN,
    MAX_PATH_SAFE_LIMIT,
    is_windows_long_paths_enabled,
)
from coffe_expo_apk_builder.ui.components import CardHeader, Hairline, Panel, StatusChip
from coffe_expo_apk_builder.ui.icons import Icon, render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES


def _page_header(eyebrow_text: str, title_text: str, subtitle_text: str, right_widget: QWidget | None = None) -> QHBoxLayout:
    head = QHBoxLayout()
    head.setSpacing(16)
    col = QVBoxLayout()
    col.setSpacing(3)
    eyebrow = QLabel(eyebrow_text)
    eyebrow.setProperty("role", "eyebrow")
    title = QLabel(title_text)
    title.setProperty("role", "title")
    subtitle = QLabel(subtitle_text)
    subtitle.setProperty("role", "subtitle")
    subtitle.setWordWrap(True)
    for w in (eyebrow, title, subtitle):
        col.addWidget(w)
    head.addLayout(col, 1)
    if right_widget is not None:
        head.addWidget(right_widget, 0, Qt.AlignmentFlag.AlignTop)
    return head


class EnvironmentPage(QWidget):
    select_jdk = Signal()
    select_sdk = Signal()
    install_sdk = Signal()
    setup_toolchain = Signal()
    prepare_dependencies = Signal()
    prebuild = Signal()
    generate_report = Signal()
    refresh = Signal()
    use_short_cache = Signal()
    open_long_paths_guide = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._theme = "dark"
        self._long_paths_enabled: bool | None = None
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 18, 26, 22)
        root.setSpacing(14)

        self.refresh_button = QPushButton("Atualizar diagnóstico")
        self.refresh_button.clicked.connect(self.refresh)
        root.addLayout(
            _page_header(
                "AMBIENTE / DIAGNÓSTICO",
                "Diagnóstico do ambiente",
                "Caminhos, versões e dependências detectadas para o projeto Expo selecionado.",
                self.refresh_button,
            )
        )

        project_bar = QFrame()
        project_bar.setObjectName("PathInputBar")
        pb_layout = QHBoxLayout(project_bar)
        pb_layout.setContentsMargins(14, 9, 14, 9)
        self.project_label = QLabel("Nenhum projeto selecionado.")
        self.project_label.setProperty("role", "mono")
        pb_layout.addWidget(self.project_label, 1)
        root.addWidget(project_bar)

        panel = Panel()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        self.header = CardHeader("activity", "Requisitos de compilação", right_text="ADB OPCIONAL")
        layout.addWidget(self.header)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Ferramenta", "Estado", "Versão", "Caminho / origem", "Detalhes"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(0, self.table.horizontalHeader().ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, self.table.horizontalHeader().ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setMinimumHeight(280)
        layout.addWidget(self.table, 1)

        self.blockers = QLabel("Selecione um projeto para diagnosticar o ambiente.")
        self.blockers.setWordWrap(True)
        self.blockers.setProperty("tone", "amber")
        layout.addWidget(self.blockers)

        self.max_path_banner = QFrame()
        self.max_path_banner.setObjectName("CalloutCard")
        self.max_path_banner.setProperty("tone", "amber")
        self.max_path_banner.setVisible(False)
        mp_layout = QHBoxLayout(self.max_path_banner)
        mp_layout.setContentsMargins(14, 10, 14, 10)
        mp_layout.setSpacing(10)
        self.max_path_icon = Icon("warning", 16)
        mp_layout.addWidget(self.max_path_icon, 0, Qt.AlignmentFlag.AlignTop)
        mp_text = QVBoxLayout()
        mp_text.setSpacing(2)
        self.max_path_title = QLabel("Alerta preventivo de MAX_PATH no Windows")
        self.max_path_title.setStyleSheet("font-size: 9pt; font-weight: 700;")
        self.max_path_detail = QLabel("")
        self.max_path_detail.setProperty("role", "muted")
        self.max_path_detail.setWordWrap(True)
        mp_text.addWidget(self.max_path_title)
        mp_text.addWidget(self.max_path_detail)
        mp_layout.addLayout(mp_text, 1)
        mp_actions_box = QWidget()
        mp_actions = QHBoxLayout(mp_actions_box)
        mp_actions.setContentsMargins(0, 0, 0, 0)
        mp_actions.setSpacing(8)
        self.use_short_cache_btn = QPushButton("Usar C:\\cg")
        self.use_short_cache_btn.setProperty("role", "primary")
        self.use_short_cache_btn.clicked.connect(self.use_short_cache)
        self.banner_long_paths_btn = QPushButton("Ativar LongPaths")
        self.banner_long_paths_btn.setToolTip("Abrir instruções e comandos para ativar LongPathsEnabled no Windows")
        self.banner_long_paths_btn.setVisible(False)
        self.banner_long_paths_btn.clicked.connect(self.open_long_paths_guide)
        mp_actions.addWidget(self.use_short_cache_btn)
        mp_actions.addWidget(self.banner_long_paths_btn)
        mp_layout.addWidget(mp_actions_box, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.max_path_banner)

        layout.addWidget(Hairline())

        actions_col = QVBoxLayout()
        actions_col.setContentsMargins(0, 0, 0, 0)
        actions_col.setSpacing(8)

        tools_row = QHBoxLayout()
        tools_row.setSpacing(8)
        self.auto_setup_button = QPushButton("Baixar e configurar")
        self.auto_setup_button.setProperty("role", "primary")
        self.auto_setup_button.clicked.connect(self.setup_toolchain)
        self.jdk_button = QPushButton("Selecionar JDK")
        self.jdk_button.clicked.connect(self.select_jdk)
        self.sdk_button = QPushButton("Selecionar Android SDK")
        self.sdk_button.clicked.connect(self.select_sdk)
        self.packages_button = QPushButton("Instalar pacotes SDK")
        self.packages_button.clicked.connect(self.install_sdk)
        for button in (
            self.auto_setup_button,
            self.jdk_button,
            self.sdk_button,
            self.packages_button,
        ):
            tools_row.addWidget(button)
        tools_row.addStretch(1)

        project_row = QHBoxLayout()
        project_row.setSpacing(8)
        self.dependencies_button = QPushButton("Preparar dependências")
        self.dependencies_button.clicked.connect(self.prepare_dependencies)
        self.prebuild_button = QPushButton("Expo Prebuild")
        self.prebuild_button.clicked.connect(self.prebuild)
        self.long_paths_button = QPushButton("Caminhos longos")
        self.long_paths_button.setToolTip("Ver instruções para ativar LongPathsEnabled no registro do Windows")
        self.long_paths_button.clicked.connect(self.open_long_paths_guide)
        self.report_button = QPushButton("Gerar relatório de diagnóstico")
        self.report_button.clicked.connect(self.generate_report)
        project_row.addWidget(self.dependencies_button)
        project_row.addWidget(self.prebuild_button)
        project_row.addWidget(self.long_paths_button)
        project_row.addStretch(1)
        project_row.addWidget(self.report_button)

        actions_col.addLayout(tools_row)
        actions_col.addLayout(project_row)
        layout.addLayout(actions_col)

        root.addWidget(panel, 1)
        self.set_theme("dark")
        self.set_long_paths_enabled(is_windows_long_paths_enabled() if os.name == "nt" else None)

    def set_long_paths_enabled(self, enabled: bool | None) -> None:
        self._long_paths_enabled = enabled
        show_guide = os.name == "nt" and enabled is False
        self.long_paths_button.setVisible(show_guide)
        if not self.max_path_banner.isHidden():
            self.banner_long_paths_btn.setVisible(show_guide)
        elif not show_guide:
            self.banner_long_paths_btn.setVisible(False)

    def set_report(self, report: EnvironmentReport) -> None:
        self.project_label.setText(f"{report.project_name} · Expo {report.expo_version} · {report.project_root}")
        self.table.setRowCount(len(report.checks))
        labels = {
            "ready": "Pronto",
            "missing": "Ausente",
            "incompatible": "Incompatível",
            "action": "Ação necessária",
            "optional": "Opcional",
            "unknown": "Verificar",
        }
        for row, check in enumerate(report.checks):
            values = (
                check.label,
                labels[check.status.value],
                check.version or "—",
                f"{check.path or '—'} · {check.source}".strip(" ·"),
                check.detail or ("Obrigatório" if check.required else "Opcional"),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                self.table.setItem(row, column, item)
        self.table.resizeColumnsToContents()
        self.blockers.setText(
            "\n".join(report.blockers)
            if report.blockers
            else ("Requisitos obrigatórios prontos." if report.can_build else "Há requisitos pendentes. Veja os itens marcados como ação necessária.")
        )
        self.blockers.setProperty("tone", "green" if report.can_build else "amber")
        self.blockers.style().unpolish(self.blockers)
        self.blockers.style().polish(self.blockers)
        self.packages_button.setEnabled(any(check.action == "sdkmanager" for check in report.checks))
        self.prebuild_button.setEnabled(not report.project_root.joinpath("android").exists())

        long_paths_state = (
            report.windows_long_paths_enabled
            if report.windows_long_paths_enabled is not None
            else (is_windows_long_paths_enabled() if os.name == "nt" else None)
        )
        self.set_long_paths_enabled(long_paths_state)

        cache_path_check = next((check for check in report.checks if check.key == "path-length"), None)
        proj_path_check = next((check for check in report.checks if check.key == "project-path-length"), None)
        warnings = [check.detail for check in (cache_path_check, proj_path_check) if check and check.detail]
        if warnings:
            self.max_path_detail.setText(" ".join(warnings))
            self.use_short_cache_btn.setVisible(bool(cache_path_check and cache_path_check.action == "use_short_cache"))
            self.banner_long_paths_btn.setVisible(os.name == "nt" and self._long_paths_enabled is False)
            self.max_path_banner.setVisible(True)
        else:
            self.max_path_banner.setVisible(False)
            self.use_short_cache_btn.setVisible(False)
            self.banner_long_paths_btn.setVisible(False)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.header.set_theme(theme)
        self.refresh_button.setIcon(render_icon("refresh", 13, c["sub"], 1.7))
        self.auto_setup_button.setIcon(render_icon("download", 13, c["amber_text"], 1.8))
        self.report_button.setIcon(render_icon("download", 13, c["sub"], 1.7))
        self.long_paths_button.setIcon(render_icon("terminal", 13, c["sub"], 1.7))
        self.max_path_icon.set_color(c["amber"])
        self.max_path_title.setStyleSheet(f"color: {c['amber']}; font-size: 9pt; font-weight: 700;")
        self.use_short_cache_btn.setIcon(render_icon("folder", 13, c["amber_text"], 1.8))
        self.banner_long_paths_btn.setIcon(render_icon("terminal", 13, c["amber"], 1.7))


class HistoryPage(QWidget):
    retry = Signal(str)
    open_log = Signal(str)
    open_artifact = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._theme = "dark"
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 18, 26, 22)
        root.setSpacing(14)

        self.count_chip = StatusChip("0 registros", "neutral")
        root.addLayout(
            _page_header(
                "HISTÓRICO / REGISTROS",
                "Histórico de compilações",
                "Tentativas reais e prévias demonstrativas ficam identificadas separadamente.",
                self.count_chip,
            )
        )

        panel = Panel()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        self.header = CardHeader("history", "Tentativas registradas")
        layout.addWidget(self.header)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Projeto", "Data", "Arquitetura", "Estado", "Saída", "Tipo"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        layout.addWidget(self.table, 1)

        self.detail = QLabel("Selecione uma tentativa para consultar log e artefatos.")
        self.detail.setWordWrap(True)
        self.detail.setProperty("role", "subtitle")
        layout.addWidget(self.detail)

        layout.addWidget(Hairline())

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.log_button = QPushButton("Abrir log")
        self.log_button.setEnabled(False)
        self.log_button.clicked.connect(self._open_log)
        self.retry_button = QPushButton("Tentar novamente")
        self.retry_button.setProperty("role", "primary")
        self.retry_button.setEnabled(False)
        self.retry_button.clicked.connect(self._retry)
        self.artifact_button = QPushButton("Abrir pasta do APK")
        self.artifact_button.setEnabled(False)
        self.artifact_button.clicked.connect(self._open_artifact)
        actions.addWidget(self.log_button)
        actions.addWidget(self.artifact_button)
        actions.addStretch(1)
        actions.addWidget(self.retry_button)
        layout.addLayout(actions)

        root.addWidget(panel, 1)
        self.records: list[dict] = []
        self.selected: dict | None = None
        self.set_theme("dark")

    def set_records(self, records: list[dict]) -> None:
        self.records = records
        self.count_chip.setText(f"{len(records)} registros")
        self.table.setRowCount(len(records))
        names = {
            "success": "Concluída",
            "failed": "Falhou",
            "cancelled": "Cancelada",
            "interrupted": "Interrompida",
            "running": "Em andamento",
            "demo": "Demonstração",
        }
        for row, record in enumerate(records):
            artifacts = record.get("artifacts", [])
            values = (
                record.get("project_name", "Projeto"),
                record.get("started_at", "").replace("T", " ")[:16],
                record.get("architecture", ""),
                names.get(record.get("status", ""), record.get("status", "")),
                Path(artifacts[0]["path"]).name if artifacts else "—",
                "Simulada" if record.get("simulated") else "Real",
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(str(value)))
        self.table.resizeColumnsToContents()
        self._selection_changed()

    def _selection_changed(self) -> None:
        indexes = self.table.selectionModel().selectedRows()
        self.selected = self.records[indexes[0].row()] if indexes else None
        record = self.selected or {}
        self.detail.setText(
            record.get("error_summary")
            or (f"Log: {record.get('log_path', 'não disponível')}" if record else "Selecione uma tentativa para consultar log e artefatos.")
        )
        self.log_button.setEnabled(bool(record.get("log_path")))
        self.retry_button.setEnabled(
            bool(record) and record.get("status") in {"failed", "cancelled", "interrupted"} and not record.get("simulated")
        )
        self.artifact_button.setEnabled(bool(record.get("artifacts")))

    def _open_log(self) -> None:
        if self.selected:
            self.open_log.emit(self.selected.get("log_path", ""))

    def _retry(self) -> None:
        if self.selected:
            self.retry.emit(self.selected.get("attempt_id", ""))

    def _open_artifact(self) -> None:
        if self.selected and self.selected.get("artifacts"):
            self.open_artifact.emit(self.selected["artifacts"][0].get("path", ""))

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.header.set_theme(theme)
        self.log_button.setIcon(render_icon("external", 13, c["sub"], 1.7))
        self.artifact_button.setIcon(render_icon("folder", 13, c["sub"], 1.7))
        self.retry_button.setIcon(render_icon("refresh", 13, c["amber_text"], 1.8))


class DevicesPage(QWidget):
    refresh_devices = Signal()
    install = Signal()
    choose_apk = Signal()
    open_app = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._theme = "dark"
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 18, 26, 22)
        root.setSpacing(14)

        self.refresh_button = QPushButton("Atualizar dispositivos")
        self.refresh_button.clicked.connect(self.refresh_devices)
        root.addLayout(
            _page_header(
                "DISPOSITIVOS / ADB",
                "Dispositivos Android",
                "A instalação usa adb install -r e preserva os dados existentes do aplicativo.",
                self.refresh_button,
            )
        )

        panel = Panel()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        self.header = CardHeader("phone", "Dispositivos conectados via ADB", right_text="AUTORIZAÇÃO EXPLÍCITA")
        layout.addWidget(self.header)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Serial", "Estado", "Detalhes"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setMinimumHeight(210)
        self.table.selectionModel().selectionChanged.connect(lambda *_: self._update_install_state())
        layout.addWidget(self.table, 1)

        selected_bar = QFrame()
        selected_bar.setObjectName("PathInputBar")
        selected = QHBoxLayout(selected_bar)
        selected.setContentsMargins(12, 7, 10, 7)
        selected.setSpacing(10)
        lbl = QLabel("APK validado:")
        lbl.setProperty("role", "muted")
        self.apk_label = QLabel("Nenhum APK selecionado")
        self.apk_label.setProperty("role", "mono")
        self.choose_button = QPushButton("Selecionar APK")
        self.choose_button.clicked.connect(self.choose_apk)
        selected.addWidget(lbl)
        selected.addWidget(self.apk_label, 1)
        selected.addWidget(self.choose_button)
        layout.addWidget(selected_bar)

        self.message = QLabel("Nenhum dispositivo autorizado. A ausência de um celular não bloqueia a geração do APK.")
        self.message.setProperty("tone", "amber")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)

        layout.addWidget(Hairline())

        actions = QHBoxLayout()
        self.install_button = QPushButton("Instalar no dispositivo selecionado")
        self.install_button.setProperty("role", "primary")
        self.install_button.setEnabled(False)
        self.install_button.clicked.connect(self.install)
        self.open_button = QPushButton("Abrir no dispositivo")
        self.open_button.setVisible(False)
        self.open_button.clicked.connect(self.open_app)
        actions.addWidget(self.install_button)
        actions.addWidget(self.open_button)
        actions.addStretch(1)
        layout.addLayout(actions)

        root.addWidget(panel, 1)
        self.devices = []
        self.artifact = None
        self.install_succeeded = False
        self.set_theme("dark")

    def set_devices(self, devices) -> None:
        self.devices = devices
        self.table.setRowCount(len(devices))
        for row, device in enumerate(devices):
            for column, value in enumerate((device.serial, device.state, device.details)):
                self.table.setItem(row, column, QTableWidgetItem(value))
        self.table.resizeColumnsToContents()
        self._update_install_state()

    def set_artifact(self, artifact) -> None:
        self.artifact = artifact
        self.install_succeeded = False
        self.apk_label.setText(str(artifact.path) if artifact else "Nenhum APK selecionado")
        self.apk_label.setToolTip(str(artifact.path) if artifact else "")
        self._update_install_state()

    def _update_install_state(self) -> None:
        indexes = self.table.selectionModel().selectedRows()
        selected = self.devices[indexes[0].row()] if indexes else None
        known_abis = set(self.artifact.architectures) if self.artifact else set()
        compatible = not (selected and selected.abi and known_abis and selected.abi not in known_abis)
        self.install_button.setEnabled(
            bool(selected and selected.authorized and self.artifact and self.artifact.installable and compatible)
        )
        if selected and selected.abi and known_abis and not compatible:
            self.message.setText(f"ABI incompatível: aparelho {selected.abi}; APK contém {', '.join(sorted(known_abis))}.")
            self.message.setProperty("tone", "red")
        elif selected and selected.abi:
            self.message.setText(f"ABI do aparelho: {selected.abi}.")
            self.message.setProperty("tone", "green" if compatible else "amber")
        else:
            self.message.setText(
                "Nenhum dispositivo autorizado. A ausência de um celular não bloqueia a geração do APK."
                if not selected
                else f"Estado do dispositivo: {selected.state}."
            )
            self.message.setProperty("tone", "amber")
        self.message.style().unpolish(self.message)
        self.message.style().polish(self.message)

    def set_install_succeeded(self, success: bool) -> None:
        self.install_succeeded = success
        self.open_button.setVisible(success)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.header.set_theme(theme)
        self.refresh_button.setIcon(render_icon("refresh", 13, c["sub"], 1.7))
        self.choose_button.setIcon(render_icon("folder", 13, c["sub"], 1.7))
        self.install_button.setIcon(render_icon("download", 13, c["amber_text"], 1.8))


class SettingsPage(QWidget):
    save_preferences = Signal(str, str, str, str, str, bool)
    memory_mode_changed = Signal(str)
    auto_update_toggled = Signal(bool)
    check_updates = Signal()
    open_update = Signal()
    select_jdk = Signal()
    select_sdk = Signal()
    select_export = Signal()
    select_toolchains = Signal()
    select_gradle_cache = Signal()
    clear_managed_cache = Signal()
    generate_report = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._theme = "dark"
        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 18, 26, 18)
        outer.setSpacing(14)

        outer.addLayout(
            _page_header(
                "CONFIGURAÇÕES / PREFERÊNCIAS",
                "Preferências e ferramentas locais",
                "Caminhos explícitos valem apenas para subprocessos do aplicativo e nunca alteram variáveis globais do Windows.",
            )
        )

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 4, 8)
        body.setSpacing(14)

        panel = Panel()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        self.tools_header = CardHeader("settings", "Ferramentas e diretórios", right_text="APPDATA EM C:")
        layout.addWidget(self.tools_header)

        self.java_path = QLabel("JDK: detectar automaticamente")
        self.sdk_path = QLabel("Android SDK: detectar automaticamente")
        self.export_path = QLabel("Destino de APK: padrão do aplicativo")
        self.toolchains_path = QLabel("Ferramentas gerenciadas: padrão do aplicativo")
        for label in (self.java_path, self.sdk_path, self.export_path, self.toolchains_path):
            label.setProperty("role", "mono")
            label.setWordWrap(True)

        self.jdk_button = QPushButton("Selecionar JDK")
        self.jdk_button.clicked.connect(self.select_jdk)
        self.sdk_button = QPushButton("Selecionar Android SDK")
        self.sdk_button.clicked.connect(self.select_sdk)
        self.export_button = QPushButton("Selecionar pasta de exportação")
        self.export_button.clicked.connect(self.select_export)
        self.toolchains_button = QPushButton("Selecionar pasta de ferramentas")
        self.toolchains_button.clicked.connect(self.select_toolchains)
        for label, button in (
            (self.java_path, self.jdk_button),
            (self.sdk_path, self.sdk_button),
            (self.export_path, self.export_button),
            (self.toolchains_path, self.toolchains_button),
        ):
            bar = QFrame()
            bar.setObjectName("PathInputBar")
            row = QHBoxLayout(bar)
            row.setContentsMargins(12, 7, 8, 7)
            row.addWidget(label, 1)
            row.addWidget(button)
            layout.addWidget(bar)

        layout.addWidget(Hairline())

        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel("Tema da interface"), 1)
        self.dark_button = QPushButton("Escuro")
        self.dark_button.setCheckable(True)
        self.light_button = QPushButton("Claro")
        self.light_button.setCheckable(True)
        self.theme_group = QButtonGroup(self)
        self.theme_group.addButton(self.dark_button)
        self.theme_group.addButton(self.light_button)
        theme_row.addWidget(self.dark_button)
        theme_row.addWidget(self.light_button)
        layout.addLayout(theme_row)

        arch_row = QHBoxLayout()
        arch_row.addWidget(QLabel("Arquitetura padrão"), 1)
        self.arm64_button = QPushButton("ARM64")
        self.arm64_button.setCheckable(True)
        self.universal_button = QPushButton("Universal")
        self.universal_button.setCheckable(True)
        self.arch_group = QButtonGroup(self)
        self.arch_group.addButton(self.arm64_button)
        self.arch_group.addButton(self.universal_button)
        arch_row.addWidget(self.arm64_button)
        arch_row.addWidget(self.universal_button)
        layout.addLayout(arch_row)

        motion_row = QHBoxLayout()
        motion_col = QVBoxLayout()
        motion_col.setSpacing(1)
        motion_col.addWidget(QLabel("Reduzir animações"))
        motion_hint = QLabel("Desativa movimento contínuo nas barras de progresso para menor consumo de CPU e conforto visual.")
        motion_hint.setProperty("role", "muted")
        motion_col.addWidget(motion_hint)
        self.reduced_motion_btn = QPushButton("Desativado")
        self.reduced_motion_btn.setCheckable(True)
        self.reduced_motion_btn.toggled.connect(lambda checked: self.reduced_motion_btn.setText("Ativado" if checked else "Desativado"))
        motion_row.addLayout(motion_col, 1)
        motion_row.addWidget(self.reduced_motion_btn)
        layout.addLayout(motion_row)

        mem_row = QHBoxLayout()
        mem_col = QVBoxLayout()
        mem_col.setSpacing(1)
        mem_col.addWidget(QLabel("Modo de memória do build"))
        mem_hint = QLabel("Limita paralelismo (--max-workers e CMAKE_BUILD_PARALLEL_LEVEL) para evitar erro de RAM/pagefile.")
        mem_hint.setProperty("role", "muted")
        mem_col.addWidget(mem_hint)
        self.mem_auto_button = QPushButton("Automático")
        self.mem_low_button = QPushButton("Econômico")
        self.mem_standard_button = QPushButton("Padrão")
        self.memory_group = QButtonGroup(self)
        for btn, mode_key in (
            (self.mem_auto_button, "auto"),
            (self.mem_low_button, "low"),
            (self.mem_standard_button, "standard"),
        ):
            btn.setCheckable(True)
            self.memory_group.addButton(btn)
            btn.clicked.connect(lambda checked=False, m=mode_key: self.memory_mode_changed.emit(m))
        mem_row.addLayout(mem_col, 1)
        mem_row.addWidget(self.mem_auto_button)
        mem_row.addWidget(self.mem_low_button)
        mem_row.addWidget(self.mem_standard_button)
        layout.addLayout(mem_row)

        layout.addWidget(Hairline())

        cache_bar = QFrame()
        cache_bar.setObjectName("PathInputBar")
        cache_row = QHBoxLayout(cache_bar)
        cache_row.setContentsMargins(12, 7, 8, 7)
        self.cache_path = QLabel("Cache Gradle gerenciado: aguardando inicialização")
        self.cache_path.setProperty("role", "mono")
        self.cache_path.setWordWrap(True)
        self.select_cache_button = QPushButton("Trocar pasta do cache")
        self.select_cache_button.clicked.connect(self.select_gradle_cache)
        cache_row.addWidget(self.cache_path, 1)
        cache_row.addWidget(self.select_cache_button)
        layout.addWidget(cache_bar)

        self.cache_path_warning = QLabel(
            "Aviso Windows (MAX_PATH): o caminho do cache Gradle + 230 caracteres ultrapassa 255 sem LongPathsEnabled=1 e pode causar erro no CMake/Ninja. Prefira C:\\cg (ou %LOCALAPPDATA%\\cg)."
        )
        self.cache_path_warning.setProperty("tone", "amber")
        self.cache_path_warning.setWordWrap(True)
        self.cache_path_warning.setVisible(False)
        layout.addWidget(self.cache_path_warning)

        info = QLabel(
            "A limpeza afeta somente o cache Gradle dedicado ao Coffe Expo Apk Builder. Não remove caches compartilhados, ferramentas nem arquivos do projeto."
        )
        info.setProperty("role", "muted")
        info.setWordWrap(True)
        layout.addWidget(info)

        cache_actions = QHBoxLayout()
        cache_actions.setSpacing(10)
        self.cache_button = QPushButton("Limpar cache gerenciado")
        self.cache_button.setProperty("role", "danger")
        self.cache_button.clicked.connect(self.clear_managed_cache)
        self.report_button = QPushButton("Gerar relatório de diagnóstico")
        self.report_button.clicked.connect(self.generate_report)
        self.save_button = QPushButton("Salvar preferências")
        self.save_button.setProperty("role", "primary")
        self.save_button.clicked.connect(self._save)
        cache_actions.addWidget(self.cache_button)
        cache_actions.addWidget(self.report_button)
        cache_actions.addStretch(1)
        cache_actions.addWidget(self.save_button)
        layout.addLayout(cache_actions)

        body.addWidget(panel)

        updates_panel = Panel()
        upd_layout = QVBoxLayout(updates_panel)
        upd_layout.setContentsMargins(18, 16, 18, 16)
        upd_layout.setSpacing(10)

        self.updates_header = CardHeader("download", "Atualizações do aplicativo", right_text=f"v{__version__}")
        upd_layout.addWidget(self.updates_header)

        auto_row = QHBoxLayout()
        auto_col = QVBoxLayout()
        auto_col.setSpacing(1)
        auto_col.addWidget(QLabel("Verificar atualizações ao abrir"))
        auto_hint = QLabel(
            "Consulta releases oficiais no GitHub em segundo plano; nenhuma atualização é baixada ou instalada sem confirmação."
        )
        auto_hint.setProperty("role", "muted")
        auto_hint.setWordWrap(True)
        auto_col.addWidget(auto_hint)
        self.auto_update_btn = QPushButton("Ativado")
        self.auto_update_btn.setCheckable(True)
        self.auto_update_btn.setChecked(True)
        self.auto_update_btn.toggled.connect(self._on_auto_update_toggled)
        auto_row.addLayout(auto_col, 1)
        auto_row.addWidget(self.auto_update_btn)
        upd_layout.addLayout(auto_row)

        self.update_status_label = QLabel("Canal oficial: GitHub Releases (verificação obrigatória por SHA-256).")
        self.update_status_label.setProperty("role", "muted")
        self.update_status_label.setWordWrap(True)
        upd_layout.addWidget(self.update_status_label)

        upd_actions = QHBoxLayout()
        upd_actions.setSpacing(10)
        self.check_updates_button = QPushButton("Verificar atualizações")
        self.check_updates_button.clicked.connect(self.check_updates)
        self.open_update_button = QPushButton("Ver atualização")
        self.open_update_button.setProperty("role", "primary")
        self.open_update_button.setVisible(False)
        self.open_update_button.clicked.connect(self.open_update)
        upd_actions.addWidget(self.check_updates_button)
        upd_actions.addWidget(self.open_update_button)
        upd_actions.addStretch(1)
        upd_layout.addLayout(upd_actions)

        body.addWidget(updates_panel)

        about = Panel()
        about_layout = QHBoxLayout(about)
        about_layout.setContentsMargins(18, 14, 18, 14)
        about_col = QVBoxLayout()
        about_col.setSpacing(2)
        about_title = QLabel("Coffee Expo Apk Builder")
        about_title.setProperty("role", "body-strong")
        about_sub = QLabel(f"Versão {__version__} · Café - Sistemas & Softwares")
        about_sub.setProperty("role", "muted")
        about_col.addWidget(about_title)
        about_col.addWidget(about_sub)
        about_layout.addLayout(about_col, 1)
        about_badge = StatusChip("Open Source · Local", "neutral")
        about_layout.addWidget(about_badge)
        body.addWidget(about)
        body.addStretch(1)

        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        self.set_theme("dark")

    def _on_auto_update_toggled(self, checked: bool) -> None:
        self.auto_update_btn.setText("Ativado" if checked else "Desativado")
        self.auto_update_toggled.emit(checked)

    def set_update_status(self, message: str, *, busy: bool = False, has_update: bool = False) -> None:
        self.update_status_label.setText(message)
        self.check_updates_button.setEnabled(not busy)
        self.check_updates_button.setText("Verificando..." if busy else "Verificar atualizações")
        self.open_update_button.setVisible(has_update and not busy)

    def set_values(self, preferences, export_directory: Path, gradle_cache: Path, toolchains_directory: Path | None = None) -> None:
        self.java_path.setText(f"JDK: {preferences.java_home or 'detectar automaticamente'}")
        self.sdk_path.setText(f"Android SDK: {preferences.android_sdk or 'detectar automaticamente'}")
        self.export_path.setText(f"Destino de APK: {preferences.export_directory or export_directory}")
        resolved_toolchains = preferences.toolchains_directory or (str(toolchains_directory) if toolchains_directory else "padrão do aplicativo")
        self.toolchains_path.setText(f"Ferramentas gerenciadas: {resolved_toolchains}")
        self.cache_path.setText(f"Cache Gradle gerenciado: {gradle_cache}")
        self.cache_path_warning.setVisible(
            os.name == "nt"
            and (len(str(gradle_cache)) + MAX_PATH_CACHE_MARGIN > MAX_PATH_SAFE_LIMIT)
            and not is_windows_long_paths_enabled()
        )
        self.dark_button.setChecked(preferences.theme == "dark")
        self.light_button.setChecked(preferences.theme == "light")
        self.arm64_button.setChecked(preferences.architecture == "arm64-v8a")
        self.universal_button.setChecked(preferences.architecture == "universal")
        reduced = bool(getattr(preferences, "reduced_motion", False))
        self.reduced_motion_btn.setChecked(reduced)
        self.reduced_motion_btn.setText("Ativado" if reduced else "Desativado")
        auto_upd = bool(getattr(preferences, "auto_check_updates", True))
        prev = self.auto_update_btn.blockSignals(True)
        self.auto_update_btn.setChecked(auto_upd)
        self.auto_update_btn.setText("Ativado" if auto_upd else "Desativado")
        self.auto_update_btn.blockSignals(prev)
        mem_mode = getattr(preferences, "memory_mode", "auto")
        self.mem_auto_button.setChecked(mem_mode == "auto")
        self.mem_low_button.setChecked(mem_mode == "low")
        self.mem_standard_button.setChecked(mem_mode == "standard")

    def _save(self) -> None:
        theme = "light" if self.light_button.isChecked() else "dark"
        architecture = "universal" if self.universal_button.isChecked() else "arm64-v8a"
        java = self.java_path.text().removeprefix("JDK: ")
        sdk = self.sdk_path.text().removeprefix("Android SDK: ")
        export = self.export_path.text().removeprefix("Destino de APK: ")
        self.save_preferences.emit(java, sdk, export, theme, architecture, self.reduced_motion_btn.isChecked())

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.tools_header.set_theme(theme)
        self.updates_header.set_theme(theme)
        self.save_button.setIcon(render_icon("check", 13, c["amber_text"], 1.8))
        self.report_button.setIcon(render_icon("download", 13, c["sub"], 1.7))
        self.check_updates_button.setIcon(render_icon("refresh", 13, c["sub"], 1.7))
        self.open_update_button.setIcon(render_icon("download", 13, c["amber_text"], 1.8))
