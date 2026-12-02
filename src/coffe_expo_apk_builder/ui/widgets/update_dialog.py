from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QPoint, QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices, QMouseEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from coffe_expo_apk_builder.services.update_service import ReleaseInfo, UpdateDownloadWorker
from coffe_expo_apk_builder.ui.components import ConfirmDialog, IconBadge, Panel, StatusChip, ThinProgressBar
from coffe_expo_apk_builder.ui.icons import Icon, render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES, stylesheet


class _UpdateTitleBar(QFrame):
    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("FileBrowserTitleBar")
        self.setFixedHeight(46)
        self._drag_origin: QPoint | None = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 10, 0)
        layout.setSpacing(10)
        self.icon = Icon("download", 15)
        self.title_label = QLabel(title)
        self.title_label.setProperty("role", "body-strong")
        self.close_btn = QPushButton()
        self.close_btn.setProperty("role", "win-ctrl")
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.setAccessibleName("Fechar janela de atualização")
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


class UpdateDialog(QDialog):
    """Custom themed dialog displaying GitHub release notes, SHA-256 download progress, and safe install trigger."""

    def __init__(
        self,
        release: ReleaseInfo,
        updates_dir: Path,
        logger: logging.Logger,
        *,
        theme: str = "dark",
        reduced_motion: bool = False,
        can_install_cb: Callable[[], bool] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.release = release
        self.updates_dir = updates_dir
        self.logger = logger
        self._theme = "light" if theme == "light" else "dark"
        self._reduced_motion = reduced_motion
        self._can_install_cb = can_install_cb or (lambda: True)
        self._worker: UpdateDownloadWorker | None = None
        self._is_running = False
        self._pending_close_action = ""
        self._verified_installer_path: Path | None = None

        self.setWindowTitle("Atualização disponível")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setModal(True)
        self.setMinimumSize(620, 500)
        self.resize(650, 540)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        root = QFrame()
        root.setObjectName("FileBrowserRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        outer.addWidget(root)

        self.titlebar = _UpdateTitleBar("Atualização disponível")
        self.titlebar.close_btn.clicked.connect(self._handle_cancel_or_close)
        root_layout.addWidget(self.titlebar)

        body = QVBoxLayout()
        body.setContentsMargins(20, 16, 20, 14)
        body.setSpacing(12)

        hero = Panel()
        h_layout = QHBoxLayout(hero)
        h_layout.setContentsMargins(14, 12, 14, 12)
        h_layout.setSpacing(12)
        self.hero_badge = IconBadge("download", "amber", 38, 18, self._theme)
        self.hero_badge.set_reduced_motion(reduced_motion)
        h_layout.addWidget(self.hero_badge)
        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self.headline = QLabel(f"Coffee Expo Apk Builder v{release.latest_version}")
        self.headline.setStyleSheet("font-size: 12pt; font-weight: 700;")
        pub = release.published_at[:10] if release.published_at else "Release oficial"
        self.meta_lbl = QLabel(f"Versão instalada: v{release.current_version} · Publicada em {pub}")
        self.meta_lbl.setProperty("role", "muted")
        text_col.addWidget(self.headline)
        text_col.addWidget(self.meta_lbl)
        h_layout.addLayout(text_col, 1)
        self.version_chip = StatusChip(f"v{release.latest_version}", "amber")
        h_layout.addWidget(self.version_chip)
        body.addWidget(hero)

        notes_panel = Panel()
        n_layout = QVBoxLayout(notes_panel)
        n_layout.setContentsMargins(14, 12, 14, 12)
        n_layout.setSpacing(8)
        notes_head = QHBoxLayout()
        notes_title = QLabel("NOVIDADES DESTA VERSÃO")
        notes_title.setProperty("role", "eyebrow")
        notes_head.addWidget(notes_title, 1)
        self.sha_chip = StatusChip(
            "SHA-256 presente" if release.checksum_url else "SHA-256 ausente",
            "green" if release.checksum_url else "red",
        )
        notes_head.addWidget(self.sha_chip)
        n_layout.addLayout(notes_head)

        self.notes_view = QPlainTextEdit()
        self.notes_view.setReadOnly(True)
        self.notes_view.setMinimumHeight(140)
        self.notes_view.setPlainText(release.notes or "Esta versão traz melhorias e correções na GitHub Release oficial.")
        n_layout.addWidget(self.notes_view, 1)
        body.addWidget(notes_panel, 1)

        prog_panel = Panel()
        p_layout = QVBoxLayout(prog_panel)
        p_layout.setContentsMargins(14, 11, 14, 11)
        p_layout.setSpacing(7)
        p_row = QHBoxLayout()
        self.status_label = QLabel(self._initial_status_text())
        self.status_label.setProperty("role", "body-strong")
        self.status_label.setWordWrap(True)
        self.pct_chip = StatusChip("Pronto", "neutral")
        p_row.addWidget(self.status_label, 1)
        p_row.addWidget(self.pct_chip)
        p_layout.addLayout(p_row)
        self.progress_bar = ThinProgressBar(tone="amber", height=4)
        self.progress_bar.set_reduced_motion(reduced_motion)
        self.progress_bar.set_progress(0.0)
        p_layout.addWidget(self.progress_bar)
        body.addWidget(prog_panel)

        root_layout.addLayout(body, 1)

        footer = QFrame()
        footer.setObjectName("FileBrowserFooter")
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(20, 10, 20, 12)
        f_layout.setSpacing(8)

        self.github_btn = QPushButton("Abrir no GitHub")
        self.github_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.release.html_url)))
        self.cancel_btn = QPushButton("Agora não")
        self.cancel_btn.clicked.connect(self._handle_cancel_or_close)
        self.download_btn = QPushButton("Baixar atualização")
        self.download_btn.setProperty("role", "primary")
        self.download_btn.clicked.connect(self._start_download)
        self.install_btn = QPushButton("Executar instalador")
        self.install_btn.setProperty("role", "primary")
        self.install_btn.setVisible(False)
        self.install_btn.clicked.connect(self._confirm_install)

        f_layout.addWidget(self.github_btn)
        f_layout.addStretch(1)
        f_layout.addWidget(self.cancel_btn)
        f_layout.addWidget(self.download_btn)
        f_layout.addWidget(self.install_btn)
        root_layout.addWidget(footer)

        self._refresh_action_states()
        self.set_theme(self._theme)

    def _initial_status_text(self) -> str:
        if not self.release.compatible:
            return "Atualização disponível no GitHub. Instalador automático é exclusivo para Windows."
        if not self.release.installer_url:
            return "Release detectada, mas sem instalador Windows anexado. Abra a página no GitHub."
        if not self.release.checksum_url:
            return "SHA256SUMS.txt não encontrado na release. Download automático bloqueado por segurança."
        mb = self.release.installer_size / (1024 * 1024) if self.release.installer_size else 0.0
        size_hint = f" (~{mb:.1f} MB)" if mb > 0 else ""
        return f"Instalador {self.release.installer_name}{size_hint} pronto para download verificado por SHA-256."

    def _refresh_action_states(self) -> None:
        can_download = (
            (not self._is_running)
            and self.release.compatible
            and bool(self.release.installer_url)
            and bool(self.release.checksum_url)
            and self._verified_installer_path is None
        )
        self.download_btn.setEnabled(can_download)
        self.download_btn.setVisible(self._verified_installer_path is None)
        self.install_btn.setVisible(self._verified_installer_path is not None)
        self.install_btn.setEnabled(self._verified_installer_path is not None and not self._is_running)

    def set_theme(self, theme: str) -> None:
        self._theme = "light" if theme == "light" else "dark"
        self.setStyleSheet(stylesheet(self._theme))
        self.titlebar.set_theme(self._theme)
        c = PALETTES.get(self._theme, PALETTES["dark"])
        self.hero_badge.set_state(theme=self._theme)
        self.progress_bar.set_theme(self._theme)
        self.github_btn.setIcon(render_icon("external", 12, c["sub"], 1.7))
        self.download_btn.setIcon(render_icon("download", 13, c["amber_text"], 1.8))
        self.install_btn.setIcon(render_icon("check", 13, c["amber_text"], 1.8))

    def _start_download(self) -> None:
        if self._is_running:
            return
        self._is_running = True
        self._pending_close_action = ""
        self.progress_bar.set_tone("amber")
        self.progress_bar.set_active_motion(True)
        self.progress_bar.set_progress(4.0)
        self.pct_chip.setText("4%")
        self.pct_chip.set_tone("amber")
        self.cancel_btn.setText("Cancelar")
        self._refresh_action_states()

        worker = UpdateDownloadWorker(self.release, self.updates_dir, self.logger)
        worker.progress.connect(self._on_progress)
        worker.completed.connect(self._on_download_completed)
        worker.finished.connect(lambda w=worker: self._on_worker_finished(w))
        self._worker = worker
        worker.start()

    def _on_progress(self, pct: float, detail: str) -> None:
        clamped = max(0.0, min(100.0, pct))
        self.progress_bar.set_progress(clamped)
        self.status_label.setText(detail)
        self.pct_chip.setText(f"{int(round(clamped))}%")

    def _on_download_completed(self, result: dict) -> None:
        self._is_running = False
        self.progress_bar.set_active_motion(False)
        if result.get("success") and result.get("path"):
            self._verified_installer_path = Path(result["path"])
            self.hero_badge.set_state("check", "green", self._theme)
            self.progress_bar.set_tone("green")
            self.progress_bar.set_progress(100.0)
            self.pct_chip.setText("Verificado")
            self.pct_chip.set_tone("green")
            self.status_label.setText(
                f"Download concluído e SHA-256 confirmado: {self._verified_installer_path.name}."
            )
            self.cancel_btn.setText("Depois")
        else:
            tone = "amber" if result.get("cancelled") else "red"
            self.progress_bar.set_tone(tone)
            self.pct_chip.setText("Cancelado" if result.get("cancelled") else "Falha")
            self.pct_chip.set_tone(tone)
            self.status_label.setText(result.get("error") or "Não foi possível concluir o download.")
            self.cancel_btn.setText("Fechar")
        self._refresh_action_states()

    def _on_worker_finished(self, worker: UpdateDownloadWorker) -> None:
        if self._worker is worker:
            self._worker = None
        if self._pending_close_action == "reject":
            self._pending_close_action = ""
            QTimer.singleShot(0, super().reject)

    def _confirm_install(self) -> None:
        if self._verified_installer_path is None:
            return
        if not self._can_install_cb():
            ConfirmDialog(
                "Operação em andamento",
                "Há um build ou operação em execução no momento. Conclua ou cancele a tarefa atual antes de instalar a atualização.",
                "Entendi",
                self,
            ).exec()
            return
        dlg = ConfirmDialog(
            "Executar instalador da atualização",
            f"O Coffee Expo Apk Builder será fechado para iniciar {self._verified_installer_path.name} com segurança. Deseja continuar?",
            "Instalar agora",
            self,
        )
        if dlg.exec() == ConfirmDialog.DialogCode.Accepted:
            super().accept()

    @property
    def verified_installer_path(self) -> Path | None:
        return self._verified_installer_path

    def _handle_cancel_or_close(self) -> None:
        if self._is_running and self._worker is not None:
            self.cancel_btn.setEnabled(False)
            self.status_label.setText("Cancelando download com segurança...")
            self._worker.cancel()
            return
        self.reject()

    def reject(self) -> None:  # noqa: N802 - Qt override
        if self._is_running or (self._worker is not None and self._worker.isRunning()):
            self._pending_close_action = "reject"
            self._handle_cancel_or_close()
            return
        super().reject()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._is_running or (self._worker is not None and self._worker.isRunning()):
            self._pending_close_action = "reject"
            self._handle_cancel_or_close()
            event.ignore()
            return
        super().closeEvent(event)
