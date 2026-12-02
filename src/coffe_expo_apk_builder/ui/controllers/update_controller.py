from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

from PySide6.QtCore import QObject, QThread

from coffe_expo_apk_builder import __version__
from coffe_expo_apk_builder.infrastructure.logging_setup import log_event, sanitize
from coffe_expo_apk_builder.services.update_service import ReleaseInfo, UpdateCheckWorker
from coffe_expo_apk_builder.ui.widgets.update_dialog import UpdateDialog


class UpdateController(QObject):
    """Checks GitHub Releases for newer versions and coordinates verified installer launch."""

    def __init__(self, window) -> None:
        super().__init__(window)
        self.win = window
        self._active_workers: set[QThread] = set()
        self._latest_release: ReleaseInfo | None = None
        self._checking = False

    def _track_worker(self, worker: QThread) -> None:
        self._active_workers.add(worker)
        worker.finished.connect(lambda w=worker: self._active_workers.discard(w))

    def check_for_updates(self, *, silent: bool = False) -> None:
        w = self.win
        if self._checking:
            if not silent:
                w.notify("Verificação de atualizações já está em andamento.", "blue")
            return
        self._checking = True
        w.settings_page.set_update_status("Verificando atualizações no GitHub...", busy=True)
        log_event(w.logger, logging.INFO, "update.check_started", operation="update_check", status="started", silent=silent, version=__version__)

        worker = UpdateCheckWorker(__version__, w.logger)
        worker.completed.connect(lambda info, s=silent: self._on_check_completed(info, silent=s))
        worker.failed.connect(lambda msg, s=silent: self._on_check_failed(msg, silent=s))
        self._track_worker(worker)
        worker.start()

    def _on_check_completed(self, info: ReleaseInfo, *, silent: bool) -> None:
        self._checking = False
        self._latest_release = info
        w = self.win
        if info.update_available:
            w.settings_page.set_update_status(
                f"Nova versão disponível: v{info.latest_version} (atual: v{info.current_version}).",
                busy=False,
                has_update=True,
            )
            w.notify(f"Atualização disponível: v{info.latest_version}. Abra Configurações ou clique para revisar.", "blue")
            if not silent:
                self.open_update_dialog(info)
            return

        w.settings_page.set_update_status(
            f"Aplicativo atualizado (v{info.current_version}). Canal oficial: GitHub Releases.",
            busy=False,
            has_update=False,
        )
        if not silent:
            w.notify(f"Você já está na versão mais recente (v{info.current_version}).", "green")

    def _on_check_failed(self, message: str, *, silent: bool) -> None:
        self._checking = False
        w = self.win
        w.settings_page.set_update_status(
            f"Última verificação: {message}",
            busy=False,
            has_update=bool(self._latest_release and self._latest_release.update_available),
        )
        if not silent:
            w.notify(message, "amber")

    def open_latest_dialog(self) -> None:
        if self._latest_release and self._latest_release.update_available:
            self.open_update_dialog(self._latest_release)
        else:
            self.check_for_updates(silent=False)

    def open_update_dialog(self, release: ReleaseInfo) -> None:
        w = self.win
        dlg = UpdateDialog(
            release,
            w.storage.updates_dir,
            w.logger,
            theme=w.preferences.theme,
            reduced_motion=bool(w.preferences.reduced_motion),
            can_install_cb=lambda: not bool(w.build_controller.active_worker),
            parent=w,
        )
        accepted = dlg.exec() == UpdateDialog.DialogCode.Accepted
        installer_path = dlg.verified_installer_path
        dlg.deleteLater()
        if accepted and installer_path and installer_path.is_file():
            self._launch_installer(installer_path)

    def _launch_installer(self, installer_path: Path) -> None:
        w = self.win
        if w.build_controller.active_worker:
            w.notify("Conclua ou cancele a operação em andamento antes de instalar a atualização.", "amber")
            return
        if os.name != "nt":
            w.notify("Execução automática de instalador disponível apenas no Windows.", "amber")
            return
        try:
            subprocess.Popen([str(installer_path)], cwd=str(installer_path.parent))
            log_event(
                w.logger,
                logging.INFO,
                "update.installer_launched",
                operation="update_install",
                status="launched",
                filename=installer_path.name,
            )
            w.close()
        except OSError as error:
            msg = sanitize(f"Não foi possível iniciar o instalador: {error}")
            log_event(w.logger, logging.ERROR, "update.installer_failed", operation="update_install", status="failed", error=msg)
            w.notify(msg, "red")
