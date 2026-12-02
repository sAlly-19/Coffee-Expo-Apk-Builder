from __future__ import annotations

import logging
import shutil
from pathlib import Path

from PySide6.QtCore import QPoint, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QMouseEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from coffe_expo_apk_builder.infrastructure.logging_setup import sanitize
from coffe_expo_apk_builder.services.toolchain_provisioner import ProvisionPlan, ToolchainProvisionWorker
from coffe_expo_apk_builder.ui.components import Hairline, IconBadge, Panel, StatusChip, ThemedCheckBox, ThinProgressBar
from coffe_expo_apk_builder.ui.icons import Icon, render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES, stylesheet
from coffe_expo_apk_builder.ui.widgets.animated_stack import AnimatedStackedWidget
from coffe_expo_apk_builder.ui.widgets.file_browser import choose_directory, choose_save_file


ANDROID_SDK_TERMS_URL = "https://developer.android.com/studio/terms"

_LIVE_STATUS_META = {
    "pending": ("layers", "neutral", False, "Na fila"),
    "running": ("activity", "amber", True, "Baixando..."),
    "done": ("check", "green", False, "Concluído"),
    "error": ("warning", "red", False, "Falhou"),
}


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
    """Frameless 2-stage guided installer for missing JDK 17 and Android SDK tools."""

    provisioning_succeeded = Signal(dict)

    def __init__(
        self,
        plan: ProvisionPlan,
        logger: logging.Logger,
        *,
        theme: str = "dark",
        reduced_motion: bool = False,
        log_directory: Path | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.plan = plan
        self.destination_root = plan.toolchains_root
        self.logger = logger
        self._theme = "light" if theme == "light" else "dark"
        self._reduced_motion = reduced_motion
        self._log_directory = log_directory
        self._log_path: Path | None = None
        self._worker: ToolchainProvisionWorker | None = None
        self._retired_workers: list[ToolchainProvisionWorker] = []
        self._is_running = False
        self._completed_successfully = False
        self._pending_close_action = ""
        self._result: dict | None = None
        self._review_badges: list[IconBadge] = []
        self._review_row_widgets: list[QWidget] = []
        self._live_items: dict[str, tuple[IconBadge, StatusChip]] = {}
        self._live_states: dict[str, str] = {}
        self._live_row_widgets: list[QWidget] = []

        self.setWindowTitle("Configurar ferramentas de compilação")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setModal(True)
        self.setMinimumSize(660, 560)
        self.resize(700, 600)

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

        self.stage_stack = AnimatedStackedWidget(duration_ms=180, slide_px=8)
        self.stage_stack.set_reduced_motion(reduced_motion)
        self.review_page = self._build_review_stage()
        self.progress_page = self._build_progress_stage()
        self.stage_stack.addWidget(self.review_page)
        self.stage_stack.addWidget(self.progress_page)
        root_layout.addWidget(self.stage_stack, 1)

        footer = QFrame()
        footer.setObjectName("FileBrowserFooter")
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(20, 10, 20, 12)
        f_layout.setSpacing(10)

        self.footer_hint = QLabel("")
        self.footer_hint.setProperty("role", "muted")
        self.footer_hint.setWordWrap(True)
        self.back_btn = QPushButton("Voltar e ajustar")
        self.back_btn.setVisible(False)
        self.back_btn.clicked.connect(self._go_back_to_review)

        self.cancel_btn = QPushButton("Agora não")
        self.cancel_btn.clicked.connect(self._handle_cancel_or_close)
        self.start_btn = QPushButton("Baixar e configurar")
        self.start_btn.setProperty("role", "primary")
        self.start_btn.clicked.connect(self._start_provision)

        self.finish_btn = QPushButton("Concluir")
        self.finish_btn.setProperty("role", "primary")
        self.finish_btn.setVisible(False)
        self.finish_btn.clicked.connect(self._finish_and_accept)

        f_layout.addWidget(self.footer_hint, 1)
        f_layout.addWidget(self.back_btn)
        f_layout.addWidget(self.cancel_btn)
        f_layout.addWidget(self.start_btn)
        f_layout.addWidget(self.finish_btn)
        root_layout.addWidget(footer)

        self.set_theme(self._theme)
        self._refresh_space_indicator()
        self._update_cta_state()

    def _build_review_stage(self) -> QWidget:
        page = QWidget()
        body = QVBoxLayout(page)
        body.setContentsMargins(20, 16, 20, 14)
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
        self.total_chip = StatusChip(f"~{self.plan.total_estimated_mb} MB", "amber")
        header_row.addWidget(header_lbl, 1)
        header_row.addWidget(self.total_chip)
        items_layout.addLayout(header_row)

        self.items_scroll = QScrollArea()
        self.items_scroll.setWidgetResizable(True)
        self.items_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.items_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.items_scroll.setMinimumHeight(140)

        items_container = QWidget()
        container_layout = QVBoxLayout(items_container)
        container_layout.setContentsMargins(0, 4, 4, 0)
        container_layout.setSpacing(0)

        for idx, item in enumerate(self.plan.items):
            if idx > 0:
                container_layout.addWidget(Hairline())
            row_widget = QWidget()
            row_widget.setMinimumHeight(46)
            row_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(0, 6, 0, 6)
            row_layout.setSpacing(10)

            badge = IconBadge("package" if item.key != "jdk" else "cpu", "amber", 28, 14, self._theme)
            self._review_badges.append(badge)
            col = QVBoxLayout()
            col.setSpacing(2)
            lbl = QLabel(item.label)
            lbl.setProperty("role", "body-strong")
            det = QLabel(item.detail)
            det.setProperty("role", "muted")
            det.setStyleSheet("font-size: 7.8pt;")
            col.addWidget(lbl)
            col.addWidget(det)
            size_lbl = QLabel(f"~{item.estimated_mb} MB")
            size_lbl.setProperty("role", "mono")
            row_layout.addWidget(badge)
            row_layout.addLayout(col, 1)
            row_layout.addWidget(size_lbl)
            container_layout.addWidget(row_widget)
            self._review_row_widgets.append(row_widget)

        container_layout.addStretch(1)
        self.items_scroll.setWidget(items_container)
        items_layout.addWidget(self.items_scroll, 1)
        body.addWidget(items_panel, 1)

        dest_lbl = QLabel("PASTA GERENCIADA DE FERRAMENTAS")
        dest_lbl.setProperty("role", "eyebrow")
        body.addWidget(dest_lbl)

        dest_bar = QFrame()
        dest_bar.setObjectName("PathInputBar")
        dest_layout = QHBoxLayout(dest_bar)
        dest_layout.setContentsMargins(12, 8, 8, 8)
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
        self.license_check = ThemedCheckBox(
            "Li e aceito os termos da licença oficial do Android SDK (Google)",
            theme=self._theme,
        )
        self.license_check.toggled.connect(self._update_cta_state)
        self.terms_btn = QPushButton("Ler termos")
        self.terms_btn.setProperty("role", "link")
        self.terms_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(ANDROID_SDK_TERMS_URL)))
        lic_layout.addWidget(self.license_check, 1)
        lic_layout.addWidget(self.terms_btn)
        self.license_row.setVisible(self.plan.needs_android_license)
        body.addWidget(self.license_row)
        return page

    def _build_progress_stage(self) -> QWidget:
        page = QWidget()
        body = QVBoxLayout(page)
        body.setContentsMargins(20, 16, 20, 14)
        body.setSpacing(12)

        hero_panel = Panel()
        hero_layout = QVBoxLayout(hero_panel)
        hero_layout.setContentsMargins(16, 14, 16, 14)
        hero_layout.setSpacing(10)

        hero_top = QHBoxLayout()
        hero_top.setSpacing(12)
        self.step_badge = IconBadge("download", "amber", 34, 16, self._theme)
        self.step_badge.set_reduced_motion(self._reduced_motion)
        step_col = QVBoxLayout()
        step_col.setSpacing(2)
        self.step_label = QLabel("Preparando download...")
        self.step_label.setProperty("role", "body-strong")
        self.step_label.setWordWrap(True)
        self.progress_detail = QLabel("Iniciando verificação e download das ferramentas oficiais.")
        self.progress_detail.setProperty("role", "muted")
        self.progress_detail.setWordWrap(True)
        step_col.addWidget(self.step_label)
        step_col.addWidget(self.progress_detail)

        self.percent_chip = StatusChip("0%", "amber")
        hero_top.addWidget(self.step_badge, 0, Qt.AlignmentFlag.AlignTop)
        hero_top.addLayout(step_col, 1)
        hero_top.addWidget(self.percent_chip, 0, Qt.AlignmentFlag.AlignTop)
        hero_layout.addLayout(hero_top)

        self.progress_bar = ThinProgressBar("amber", height=5, theme=self._theme)
        self.progress_bar.set_reduced_motion(self._reduced_motion)
        hero_layout.addWidget(self.progress_bar)
        body.addWidget(hero_panel)

        self.error_banner = QFrame()
        self.error_banner.setObjectName("CalloutCard")
        self.error_banner.setProperty("tone", "red")
        self.error_banner.setVisible(False)
        err_layout = QHBoxLayout(self.error_banner)
        err_layout.setContentsMargins(14, 10, 14, 10)
        err_layout.setSpacing(10)
        self.error_icon = Icon("warning", 16)
        self.error_detail_label = QLabel("")
        self.error_detail_label.setProperty("role", "subtitle")
        self.error_detail_label.setWordWrap(True)
        err_layout.addWidget(self.error_icon, 0, Qt.AlignmentFlag.AlignTop)
        err_layout.addWidget(self.error_detail_label, 1)
        body.addWidget(self.error_banner)

        checklist_panel = Panel()
        chk_layout = QVBoxLayout(checklist_panel)
        chk_layout.setContentsMargins(14, 12, 14, 12)
        chk_layout.setSpacing(8)

        chk_head = QHBoxLayout()
        chk_title = QLabel("PROGRESSO DAS FERRAMENTAS")
        chk_title.setProperty("role", "eyebrow")
        self.checklist_counter_chip = StatusChip(f"0/{len(self.plan.items)} concluídos", "neutral")
        chk_head.addWidget(chk_title, 1)
        chk_head.addWidget(self.checklist_counter_chip)
        chk_layout.addLayout(chk_head)

        self.checklist_scroll = QScrollArea()
        self.checklist_scroll.setWidgetResizable(True)
        self.checklist_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.checklist_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.checklist_scroll.setMinimumHeight(110)
        self.checklist_scroll.setMaximumHeight(185)

        chk_container = QWidget()
        chk_container_layout = QVBoxLayout(chk_container)
        chk_container_layout.setContentsMargins(0, 2, 4, 0)
        chk_container_layout.setSpacing(0)

        for idx, item in enumerate(self.plan.items):
            if idx > 0:
                chk_container_layout.addWidget(Hairline())
            row_widget = QWidget()
            row_widget.setMinimumHeight(34)
            row_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(0, 4, 0, 4)
            row_layout.setSpacing(10)

            badge = IconBadge("layers", "neutral", 22, 12, self._theme)
            badge.set_reduced_motion(self._reduced_motion)
            lbl = QLabel(item.label)
            lbl.setProperty("role", "body-strong")
            chip = StatusChip("Na fila", "neutral")

            row_layout.addWidget(badge)
            row_layout.addWidget(lbl, 1)
            row_layout.addWidget(chip)
            chk_container_layout.addWidget(row_widget)
            self._live_items[item.key] = (badge, chip)
            self._live_states[item.key] = "pending"
            self._live_row_widgets.append(row_widget)

        chk_container_layout.addStretch(1)
        self.checklist_scroll.setWidget(chk_container)
        chk_layout.addWidget(self.checklist_scroll)
        body.addWidget(checklist_panel)

        console_box = QFrame()
        console_box.setObjectName("ConsoleBox")
        console_layout = QVBoxLayout(console_box)
        console_layout.setContentsMargins(0, 0, 0, 0)
        console_layout.setSpacing(0)

        console_head = QFrame()
        console_head.setObjectName("ConsoleHeader")
        ch_layout = QHBoxLayout(console_head)
        ch_layout.setContentsMargins(12, 6, 10, 6)
        ch_layout.setSpacing(8)
        self.console_icon = Icon("terminal", 12)
        ch_label = QLabel("SAÍDA DO PROVISIONAMENTO")
        ch_label.setProperty("role", "eyebrow")
        self.open_log_btn = QPushButton("Abrir log")
        self.open_log_btn.setProperty("role", "ghost")
        self.open_log_btn.setEnabled(False)
        self.open_log_btn.clicked.connect(self._open_saved_log)
        self.save_log_btn = QPushButton("Salvar log...")
        self.save_log_btn.setProperty("role", "ghost")
        self.save_log_btn.setEnabled(False)
        self.save_log_btn.clicked.connect(self._save_log_as)
        ch_layout.addWidget(self.console_icon)
        ch_layout.addWidget(ch_label, 1)
        ch_layout.addWidget(self.open_log_btn)
        ch_layout.addWidget(self.save_log_btn)
        console_layout.addWidget(console_head)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(120)
        self.log_view.setPlaceholderText("Saída da instalação...")
        console_layout.addWidget(self.log_view, 1)
        body.addWidget(console_box, 1)
        return page

    def set_theme(self, theme: str) -> None:
        self._theme = "light" if theme == "light" else "dark"
        self.setStyleSheet(stylesheet(self._theme))
        self.titlebar.set_theme(self._theme)
        c = PALETTES.get(self._theme, PALETTES["dark"])
        self.dest_icon.set_color(c["muted"])
        self.error_icon.set_color(c["red"])
        self.console_icon.set_color(c["muted"])
        self.license_check.set_theme(self._theme)
        self.step_badge.set_state(theme=self._theme)
        self.progress_bar.set_theme(self._theme)
        for badge in self._review_badges:
            badge.set_state(theme=self._theme)
        for badge, _ in self._live_items.values():
            badge.set_state(theme=self._theme)
        self.start_btn.setIcon(render_icon("download", 13, c["amber_text"], 1.8))
        self.finish_btn.setIcon(render_icon("check", 13, c["amber_text"], 1.8))
        self.back_btn.setIcon(render_icon("chevron-left", 13, c["text"], 1.8))
        self.open_log_btn.setIcon(render_icon("external", 12, c["sub"], 1.7))
        self.save_log_btn.setIcon(render_icon("download", 12, c["sub"], 1.7))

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
        running = self._is_running
        on_live_stage = self.stage_stack.currentIndex() == 1
        license_ok = (not self.plan.needs_android_license) or self.license_check.isChecked()
        can_start = (not running) and license_ok and getattr(self, "_has_enough_space", True)
        self.start_btn.setEnabled(can_start)
        if running:
            self.footer_hint.setText("Provisionamento em execução em segundo plano...")
        elif self._completed_successfully:
            self.footer_hint.setText("Clique em Concluir para aplicar as ferramentas e atualizar o diagnóstico.")
        elif on_live_stage:
            if not self.back_btn.isVisible():
                self.footer_hint.setText("Provisionamento em execução em segundo plano...")
            else:
                self.footer_hint.setText("Ajuste os itens ou tente novamente.")
        elif not getattr(self, "_has_enough_space", True):
            self.footer_hint.setText("Espaço livre insuficiente neste volume. Escolha outro disco como D:.")
        elif self.plan.needs_android_license and not self.license_check.isChecked():
            self.footer_hint.setText("Confirme o aceite da licença oficial do Android SDK para continuar.")
        else:
            self.footer_hint.setText("JDK 17 e Android SDK ficarão selecionados automaticamente.")

    def _choose_destination(self) -> None:
        if self._is_running:
            return
        chosen = choose_directory(self, "Escolher pasta para ferramentas gerenciadas", self.destination_root, theme=self._theme)
        if chosen:
            self.destination_root = chosen
            self.dest_path_lbl.setText(str(chosen))
            self._refresh_space_indicator()

    def _reset_live_stage(self) -> None:
        self._completed_successfully = False
        self.finish_btn.setVisible(False)
        self.finish_btn.setEnabled(True)
        self.finish_btn.setText("Concluir")
        self.error_banner.setVisible(False)
        self.error_detail_label.setText("")
        self.log_view.clear()
        self.open_log_btn.setEnabled(False)
        self.save_log_btn.setEnabled(False)
        self.step_badge.set_state("download", "amber", self._theme)
        self.step_badge.set_pulsing(True)
        self.step_label.setText("Preparando download...")
        self.progress_detail.setText("Iniciando verificação e download das ferramentas oficiais.")
        self.percent_chip.setText("0%")
        self.percent_chip.set_tone("amber")
        self.progress_bar.set_tone("amber")
        self.progress_bar.set_active_motion(True)
        self.progress_bar.set_progress(4.0)
        for key in list(self._live_states):
            self._on_item_status(key, "pending")

    def _apply_completed_success_ui(self, *, worker_running: bool = False) -> None:
        """Render the green completion state and expose the Concluir CTA safely."""
        for key in list(self._live_states):
            self._on_item_status(key, "done")
        self.progress_bar.set_active_motion(False)
        self.step_badge.set_state("check", "green", self._theme)
        self.step_badge.set_pulsing(False)
        self.step_label.setText("Ferramentas configuradas com sucesso")
        self.progress_detail.setText(
            "JDK 17 e Android SDK prontos e auto-selecionados. Você pode abrir ou salvar o log antes de concluir."
        )
        self.percent_chip.setText("100%")
        self.percent_chip.set_tone("green")
        self.progress_bar.set_tone("green")
        self.progress_bar.set_progress(100.0)
        self.back_btn.setVisible(False)
        self.start_btn.setVisible(False)
        self.cancel_btn.setVisible(False)
        self.finish_btn.setVisible(True)
        if worker_running:
            self.finish_btn.setEnabled(False)
            self.finish_btn.setText("Finalizando...")
        else:
            self.finish_btn.setEnabled(True)
            self.finish_btn.setText("Concluir")

    def enter_live_stage_preview(
        self,
        *,
        step_text: str,
        detail_text: str,
        pct: float,
        item_states: dict[str, str] | None = None,
        log_lines: list[str] | None = None,
        error_text: str = "",
        completed_success: bool = False,
    ) -> None:
        """Populate Stage 1 state cleanly for deterministic testing or visual inspection."""
        self._reset_live_stage()
        self.stage_stack.setCurrentIndexAnimated(1)
        self.step_label.setText(step_text)
        self._on_progress(pct, detail_text)
        for key, status in (item_states or {}).items():
            self._on_item_status(key, status)
        if log_lines:
            self.log_view.setPlainText("\n".join(log_lines))
            self.save_log_btn.setEnabled(True)
        if completed_success:
            self._completed_successfully = True
            self._apply_completed_success_ui(worker_running=False)
        elif error_text:
            self.progress_bar.set_active_motion(False)
            self.progress_bar.set_tone("red")
            self.step_badge.set_state("warning", "red", self._theme)
            self.step_badge.set_pulsing(False)
            self.percent_chip.set_tone("red")
            self.error_detail_label.setText(error_text)
            self.error_banner.setVisible(True)
            self.back_btn.setVisible(True)
            self.start_btn.setText("Tentar novamente")
            self.start_btn.setVisible(True)
            self.cancel_btn.setVisible(True)
            self.cancel_btn.setText("Fechar")
        else:
            self.back_btn.setVisible(False)
            self.start_btn.setVisible(False)
            self.cancel_btn.setVisible(True)
            self.cancel_btn.setText("Cancelar")
        self._update_cta_state()

    def _start_provision(self) -> None:
        if self._is_running:
            return
        self._reset_live_stage()
        self.stage_stack.setCurrentIndexAnimated(1)

        self.change_dir_btn.setEnabled(False)
        self.license_check.setEnabled(False)
        self.back_btn.setVisible(False)
        self.start_btn.setVisible(False)
        self.cancel_btn.setVisible(True)
        self.cancel_btn.setEnabled(True)
        self.cancel_btn.setText("Cancelar")

        worker = ToolchainProvisionWorker(
            self.plan,
            self.destination_root,
            license_accepted=self.license_check.isChecked(),
            logger=self.logger,
            log_directory=self._log_directory,
        )
        self._log_path = worker.log_path
        self._is_running = True
        self._pending_close_action = ""
        worker.step_changed.connect(self.step_label.setText)
        worker.progress_changed.connect(self._on_progress)
        worker.item_status_changed.connect(self._on_item_status)
        worker.output.connect(self._append_log_line)
        worker.completed.connect(self._on_completed)
        worker.finished.connect(lambda w=worker: self._on_worker_finished(w))
        self._worker = worker
        self._update_cta_state()
        worker.start()

    def _any_worker_running(self) -> bool:
        return (
            self._is_running
            or (self._worker is not None and self._worker.isRunning())
            or any(w.isRunning() for w in self._retired_workers)
        )

    def _apply_pending_close(self) -> None:
        action = self._pending_close_action
        self._pending_close_action = ""
        if action == "accept":
            super().accept()
        elif action == "reject":
            super().reject()

    def _on_worker_finished(self, worker: ToolchainProvisionWorker) -> None:
        if self._worker is worker:
            self._worker = None
        if worker in self._retired_workers:
            self._retired_workers.remove(worker)
        if self._completed_successfully and not self._any_worker_running():
            self.finish_btn.setEnabled(True)
            self.finish_btn.setText("Concluir")
            self.step_label.setText("Ferramentas configuradas com sucesso")
        if self._pending_close_action in {"accept", "reject"} and not self._any_worker_running():
            QTimer.singleShot(0, self._apply_pending_close)

    def _append_log_line(self, line: str) -> None:
        self.log_view.appendPlainText(line)
        self.save_log_btn.setEnabled(True)
        if self._log_path is not None and self._log_path.is_file():
            self.open_log_btn.setEnabled(True)

    def _open_saved_log(self) -> None:
        if self._log_path is not None and self._log_path.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._log_path)))

    def _save_log_as(self) -> None:
        text = self.log_view.toPlainText()
        if not text and self._log_path is not None and self._log_path.is_file():
            try:
                text = self._log_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
        if not text:
            return
        default_dir = self._log_directory or self.destination_root
        default_name = self._log_path.name if self._log_path is not None else "provision-log.log"
        target = choose_save_file(
            self,
            "Salvar log do provisionamento",
            default_dir,
            default_name=default_name,
            extensions=(".log", ".txt"),
            theme=self._theme,
        )
        if target is None:
            return
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(sanitize(text) + "\n", encoding="utf-8")
            self.footer_hint.setText(f"Log exportado para {sanitize(str(target))}")
        except OSError as err:
            self.footer_hint.setText(f"Não foi possível salvar o log: {sanitize(str(err))}")

    def _on_progress(self, pct: float, detail: str) -> None:
        clamped = max(0.0, min(100.0, pct))
        self.progress_bar.set_progress(clamped)
        self.progress_detail.setText(detail)
        self.percent_chip.setText(f"{int(round(clamped))}%")

    def _on_item_status(self, key: str, status: str) -> None:
        pair = self._live_items.get(key)
        if pair is None:
            return
        badge, chip = pair
        icon_name, tone, pulse, label = _LIVE_STATUS_META.get(status, _LIVE_STATUS_META["pending"])
        self._live_states[key] = status
        badge.set_state(icon_name, tone, self._theme)
        badge.set_pulsing(pulse)
        chip.setText(label)
        chip.set_tone(tone)
        done_count = sum(1 for val in self._live_states.values() if val == "done")
        total = len(self._live_states)
        self.checklist_counter_chip.setText(f"{done_count}/{total} concluídos")
        self.checklist_counter_chip.set_tone("green" if done_count == total and total > 0 else "neutral")

    def _on_completed(self, result: dict) -> None:
        self._is_running = False
        worker = self._worker
        if worker is not None and worker.isRunning() and worker not in self._retired_workers:
            self._retired_workers.append(worker)
        self.progress_bar.set_active_motion(False)
        self._result = result
        raw_log = result.get("log_path")
        if raw_log:
            self._log_path = Path(raw_log)
        if self._log_path is not None and self._log_path.is_file():
            self.open_log_btn.setEnabled(True)
            self.save_log_btn.setEnabled(True)
        elif self.log_view.toPlainText():
            self.save_log_btn.setEnabled(True)
        if result.get("success"):
            self._completed_successfully = True
            worker_running = bool(worker is not None and worker.isRunning())
            self._apply_completed_success_ui(worker_running=worker_running)
            self.provisioning_succeeded.emit(result)
            self._update_cta_state()
            return

        for key, state in list(self._live_states.items()):
            if state == "running":
                self._on_item_status(key, "error")

        self.change_dir_btn.setEnabled(True)
        self.license_check.setEnabled(True)
        self.step_badge.set_state("warning", "red", self._theme)
        self.step_badge.set_pulsing(False)
        self.percent_chip.set_tone("red")
        self.progress_bar.set_tone("red")
        self.step_label.setText("Provisionamento cancelado" if result.get("cancelled") else "Falha ao baixar/configurar")
        err_msg = result.get("error", "") or "A operação foi interrompida antes de concluir."
        self.progress_detail.setText(err_msg)
        self.error_detail_label.setText(err_msg)
        self.error_banner.setVisible(True)

        self.back_btn.setVisible(True)
        self.start_btn.setText("Tentar novamente")
        self.start_btn.setVisible(True)
        self.cancel_btn.setVisible(True)
        self.cancel_btn.setEnabled(True)
        self.cancel_btn.setText("Fechar")
        self.finish_btn.setVisible(False)
        self._update_cta_state()

    def _finish_and_accept(self) -> None:
        if self._any_worker_running():
            self._pending_close_action = "accept"
            self.finish_btn.setEnabled(False)
            self.finish_btn.setText("Finalizando...")
            return
        super().accept()

    def _go_back_to_review(self) -> None:
        if self._is_running:
            return
        self._completed_successfully = False
        self.finish_btn.setVisible(False)
        self.stage_stack.setCurrentIndexAnimated(0)
        self.back_btn.setVisible(False)
        self.start_btn.setText("Baixar e configurar")
        self.start_btn.setVisible(True)
        self.cancel_btn.setVisible(True)
        self.cancel_btn.setText("Agora não")
        self._refresh_space_indicator()
        self._update_cta_state()

    def _handle_cancel_or_close(self) -> None:
        if self._completed_successfully:
            self._finish_and_accept()
            return
        if self._is_running or (self._worker is not None and self._worker.isRunning()):
            self.cancel_btn.setEnabled(False)
            self.step_label.setText("Cancelando operação com segurança...")
            if self._worker is not None:
                self._worker.cancel()
            return
        self.reject()

    def reject(self) -> None:  # noqa: N802 - Qt override
        if self._completed_successfully:
            self._finish_and_accept()
            return
        if self._any_worker_running():
            self._pending_close_action = "reject"
            self._handle_cancel_or_close()
            return
        super().reject()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._completed_successfully:
            if self._any_worker_running():
                self._pending_close_action = "accept"
                self.finish_btn.setEnabled(False)
                self.finish_btn.setText("Finalizando...")
                event.ignore()
                return
            self.setResult(QDialog.DialogCode.Accepted)
            super().closeEvent(event)
            return
        if self._any_worker_running():
            self._pending_close_action = "reject"
            self._handle_cancel_or_close()
            event.ignore()
            return
        super().closeEvent(event)

    @property
    def current_log_path(self) -> Path | None:
        return self._log_path

    def result_payload(self) -> dict | None:
        return self._result
