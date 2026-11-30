from __future__ import annotations

import logging
import shutil
from pathlib import Path

from PySide6.QtCore import QPoint, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QMouseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from coffe_expo_apk_builder.services.toolchain_provisioner import ProvisionPlan, ToolchainProvisionWorker
from coffe_expo_apk_builder.ui.components import Hairline, IconBadge, Panel, StatusChip, ThinProgressBar
from coffe_expo_apk_builder.ui.icons import Icon, render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES, stylesheet
from coffe_expo_apk_builder.ui.widgets.file_browser import choose_directory


ANDROID_SDK_TERMS_URL = "https://developer.android.com/studio/terms"


class _DialogTitleBar(QFrame):
    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("FileBrowserTitleBar")
        self.setFixedHeight(46)
        self._drag_origin: QPoint | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 12, 0)
        layout.setSpacing(10)

        self.icon = Icon("download", 16)
        self.title_label = QLabel(title)
        self.title_label.setProperty("role", "body-strong")
        self.title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.icon)
        layout.addWidget(self.title_label, 1)

        self.close_btn = QPushButton()
        self.close_btn.setObjectName("WinCloseButton")
        self.close_btn.setProperty("role", "win-ctrl")
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.setAccessibleName("Fechar assistente")
        layout.addWidget(self.close_btn)

    def set_theme(self, theme: str) -> None:
        c = PALETTES.get(theme, PALETTES["dark"])
        self.icon.set_color(c["amber"])
        self.close_btn.setIcon(render_icon("close", 13, c["sub"], 1.7))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if not isinstance(child, QPushButton):
                handle = self.window().windowHandle()
                if handle is not None and handle.startSystemMove():
                    event.accept()
                    return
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


class ToolchainSetupDialog(QDialog):
    """Frameless guided installer for missing JDK 17 and Android SDK tools."""

    provisioning_succeeded = Signal(dict)

    def __init__(
        self,
        plan: ProvisionPlan,
        logger: logging.Logger,
        *,
        theme: str = "dark",
        reduced_motion: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.plan = plan
        self.destination_root = plan.toolchains_root
        self.logger = logger
        self._theme = "light" if theme == "light" else "dark"
        self._reduced_motion = reduced_motion
        self._worker: ToolchainProvisionWorker | None = None
        self._result: dict | None = None

        self.setWindowTitle("Configurar ferramentas de compilação")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setModal(True)
        self.setMinimumSize(640, 520)
        self.resize(670, 560)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        root = QFrame()
        root.setObjectName("FileBrowserRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        outer.addWidget(root)

        self.titlebar = _DialogTitleBar("Configurar ferramentas de compilação")
        self.titlebar.close_btn.clicked.connect(self._handle_cancel_or_close)
        root_layout.addWidget(self.titlebar)

        body = QVBoxLayout()
        body.setContentsMargins(20, 16, 20, 16)
        body.setSpacing(12)

        intro = QLabel(
            "Para compilar o APK localmente, o Coffe pode baixar e auto-selecionar as ferramentas oficiais gratuitas em uma pasta isolada, sem alterar variáveis globais do Windows nem exigir permissão de administrador."
        )
        intro.setProperty("role", "subtitle")
        intro.setWordWrap(True)
        body.addWidget(intro)

        items_panel = Panel()
        items_layout = QVBoxLayout(items_panel)
        items_layout.setContentsMargins(14, 12, 14, 12)
        items_layout.setSpacing(8)

        header_row = QHBoxLayout()
        header_lbl = QLabel("ITENS NECESSÁRIOS DETECTADOS")
        header_lbl.setProperty("role", "eyebrow")
        self.total_chip = StatusChip(f"~{plan.total_estimated_mb} MB", "amber")
        header_row.addWidget(header_lbl, 1)
        header_row.addWidget(self.total_chip)
        items_layout.addLayout(header_row)

        self._item_badges: list[IconBadge] = []
        for idx, item in enumerate(plan.items):
            if idx > 0:
                items_layout.addWidget(Hairline())
            row = QHBoxLayout()
            row.setSpacing(10)
            badge = IconBadge("package" if item.key != "jdk" else "cpu", "amber", 26, 13, self._theme)
            self._item_badges.append(badge)
            col = QVBoxLayout()
            col.setSpacing(0)
            lbl = QLabel(item.label)
            lbl.setProperty("role", "body-strong")
            det = QLabel(item.detail)
            det.setProperty("role", "muted")
            det.setStyleSheet("font-size: 7.8pt;")
            col.addWidget(lbl)
            col.addWidget(det)
            size_lbl = QLabel(f"~{item.estimated_mb} MB")
            size_lbl.setProperty("role", "mono")
            row.addWidget(badge)
            row.addLayout(col, 1)
            row.addWidget(size_lbl)
            items_layout.addLayout(row)
        body.addWidget(items_panel)

        dest_lbl = QLabel("PASTA GERENCIADA DE FERRAMENTAS")
        dest_lbl.setProperty("role", "eyebrow")
        body.addWidget(dest_lbl)

        dest_bar = QFrame()
        dest_bar.setObjectName("PathInputBar")
        dest_layout = QHBoxLayout(dest_bar)
        dest_layout.setContentsMargins(12, 6, 8, 6)
        dest_layout.setSpacing(8)
        self.dest_icon = Icon("folder", 14)
        self.dest_path_lbl = QLabel(str(self.destination_root))
        self.dest_path_lbl.setProperty("role", "mono")
        self.dest_path_lbl.setWordWrap(True)
        self.space_chip = StatusChip("", "green")
        self.change_dir_btn = QPushButton("Trocar pasta")
        self.change_dir_btn.clicked.connect(self._choose_destination)
        dest_layout.addWidget(self.dest_icon)
        dest_layout.addWidget(self.dest_path_lbl, 1)
        dest_layout.addWidget(self.space_chip)
        dest_layout.addWidget(self.change_dir_btn)
        body.addWidget(dest_bar)

        self.license_row = QWidget()
        lic_layout = QHBoxLayout(self.license_row)
        lic_layout.setContentsMargins(0, 2, 0, 2)
        lic_layout.setSpacing(8)
        self.license_check = QCheckBox("Li e aceito os termos da licença oficial do Android SDK (Google)")
        self.license_check.toggled.connect(self._update_cta_state)
        self.terms_btn = QPushButton("Ler termos")
        self.terms_btn.setProperty("role", "link")
        self.terms_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(ANDROID_SDK_TERMS_URL)))
        lic_layout.addWidget(self.license_check, 1)
        lic_layout.addWidget(self.terms_btn)
        self.license_row.setVisible(plan.needs_android_license)
        body.addWidget(self.license_row)

        self.progress_panel = Panel()
        self.progress_panel.setVisible(False)
        p_layout = QVBoxLayout(self.progress_panel)
        p_layout.setContentsMargins(14, 12, 14, 12)
        p_layout.setSpacing(8)
        self.step_label = QLabel("Preparando download...")
        self.step_label.setProperty("role", "body-strong")
        self.progress_bar = ThinProgressBar("amber", height=4, theme=self._theme)
        self.progress_bar.set_reduced_motion(reduced_motion)
        self.progress_detail = QLabel("")
        self.progress_detail.setProperty("role", "muted")
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumHeight(96)
        self.log_view.setPlaceholderText("Saída da instalação...")
        p_layout.addWidget(self.step_label)
        p_layout.addWidget(self.progress_bar)
        p_layout.addWidget(self.progress_detail)
        p_layout.addWidget(self.log_view)
        body.addWidget(self.progress_panel)

        body.addStretch(1)
        root_layout.addLayout(body, 1)

        footer = QFrame()
        footer.setObjectName("FileBrowserFooter")
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(20, 10, 20, 12)
        f_layout.setSpacing(10)

        self.footer_hint = QLabel("")
        self.footer_hint.setProperty("role", "muted")
        self.cancel_btn = QPushButton("Agora não")
        self.cancel_btn.clicked.connect(self._handle_cancel_or_close)
        self.start_btn = QPushButton("Baixar e configurar")
        self.start_btn.setProperty("role", "primary")
        self.start_btn.clicked.connect(self._start_provision)

        f_layout.addWidget(self.footer_hint, 1)
        f_layout.addWidget(self.cancel_btn)
        f_layout.addWidget(self.start_btn)
        root_layout.addWidget(footer)

        self.set_theme(self._theme)
        self._refresh_space_indicator()
        self._update_cta_state()

    def set_theme(self, theme: str) -> None:
        self._theme = "light" if theme == "light" else "dark"
        self.setStyleSheet(stylesheet(self._theme))
        self.titlebar.set_theme(self._theme)
        c = PALETTES.get(self._theme, PALETTES["dark"])
        self.dest_icon.set_color(c["muted"])
        self.progress_bar.set_theme(self._theme)
        for badge in self._item_badges:
            badge.set_state(theme=self._theme)
        self.start_btn.setIcon(render_icon("download", 13, c["amber_text"], 1.8))

    def _free_space_bytes(self) -> int:
        try:
            anchor = self.destination_root if self.destination_root.exists() else (self.destination_root.anchor or self.destination_root.parent)
            return shutil.disk_usage(anchor).free
        except OSError:
            return 0

    def _refresh_space_indicator(self) -> None:
        free_bytes = self._free_space_bytes()
        free_gb = free_bytes / (1024**3)
        required_mb = max(700, int(self.plan.total_estimated_mb * 2.2))
        enough = (free_bytes / (1024 * 1024)) >= required_mb
        self.space_chip.setText(f"{free_gb:.1f} GB livres")
        self.space_chip.set_tone("green" if enough else "red")
        self._has_enough_space = enough
        self._update_cta_state()

    def _update_cta_state(self) -> None:
        running = self._worker is not None
        license_ok = (not self.plan.needs_android_license) or self.license_check.isChecked()
        can_start = (not running) and license_ok and getattr(self, "_has_enough_space", True)
        self.start_btn.setEnabled(can_start)
        if running:
            self.footer_hint.setText("Provisionamento em execução em segundo plano...")
        elif not getattr(self, "_has_enough_space", True):
            self.footer_hint.setText("Espaço livre insuficiente neste volume. Escolha outro disco como D:.")
        elif self.plan.needs_android_license and not self.license_check.isChecked():
            self.footer_hint.setText("Confirme o aceite da licença oficial do Android SDK para continuar.")
        else:
            self.footer_hint.setText("JDK 17 e Android SDK ficarão selecionados automaticamente.")

    def _choose_destination(self) -> None:
        if self._worker is not None:
            return
        chosen = choose_directory(self, "Escolher pasta para ferramentas gerenciadas", self.destination_root, theme=self._theme)
        if chosen:
            self.destination_root = chosen
            self.dest_path_lbl.setText(str(chosen))
            self._refresh_space_indicator()

    def _start_provision(self) -> None:
        if self._worker is not None:
            return
        self.progress_panel.setVisible(True)
        self.change_dir_btn.setEnabled(False)
        self.license_check.setEnabled(False)
        self.cancel_btn.setText("Cancelar")
        self.progress_bar.set_active_motion(True)
        self.progress_bar.set_progress(4.0)

        worker = ToolchainProvisionWorker(
            self.plan,
            self.destination_root,
            license_accepted=self.license_check.isChecked(),
            logger=self.logger,
        )
        worker.step_changed.connect(self.step_label.setText)
        worker.progress_changed.connect(self._on_progress)
        worker.output.connect(self.log_view.appendPlainText)
        worker.completed.connect(self._on_completed)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        self._update_cta_state()
        worker.start()

    def _on_progress(self, pct: float, detail: str) -> None:
        self.progress_bar.set_progress(pct)
        self.progress_detail.setText(detail)

    def _on_completed(self, result: dict) -> None:
        self._worker = None
        self.progress_bar.set_active_motion(False)
        self._result = result
        if result.get("success"):
            self.progress_bar.set_tone("green")
            self.progress_bar.set_progress(100.0)
            self.provisioning_succeeded.emit(result)
            self.accept()
            return
        self.change_dir_btn.setEnabled(True)
        self.license_check.setEnabled(True)
        self.cancel_btn.setText("Fechar")
        self.progress_bar.set_tone("red")
        self.step_label.setText("Cancelado" if result.get("cancelled") else "Falha ao baixar/configurar")
        self.progress_detail.setText(result.get("error", ""))
        self._update_cta_state()

    def _handle_cancel_or_close(self) -> None:
        if self._worker is not None:
            self.cancel_btn.setEnabled(False)
            self.step_label.setText("Cancelando operação com segurança...")
            self._worker.cancel()
            return
        self.reject()

    def result_payload(self) -> dict | None:
        return self._result
