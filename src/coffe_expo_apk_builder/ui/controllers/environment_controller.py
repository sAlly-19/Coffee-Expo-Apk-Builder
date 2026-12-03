from __future__ import annotations

import logging
import os
import time
import uuid
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices, QGuiApplication

from coffe_expo_apk_builder.domain.models import Architecture, CheckStatus, EnvironmentReport
from coffe_expo_apk_builder.infrastructure.diagnostic_report import export_diagnostic_report
from coffe_expo_apk_builder.infrastructure.logging_setup import log_event
from coffe_expo_apk_builder.infrastructure.processes import command_for
from coffe_expo_apk_builder.services.apk_service import export_apk
from coffe_expo_apk_builder.services.project_inspector import inspect_project
from coffe_expo_apk_builder.services.setup_service import open_sdkmanager_install, sdk_packages_to_install
from coffe_expo_apk_builder.services.toolchain_provisioner import build_provision_plan
from coffe_expo_apk_builder.ui.components import ConfirmDialog
from coffe_expo_apk_builder.ui.widgets.file_browser import choose_directory, choose_open_file, choose_save_file
from coffe_expo_apk_builder.ui.widgets.long_paths_dialog import LongPathsDialog
from coffe_expo_apk_builder.ui.widgets.toolchain_setup_dialog import ToolchainSetupDialog
from coffe_expo_apk_builder.ui.workers import DevicesWorker, DiagnosisWorker, ValidationWorker


class EnvironmentController(QObject):
    """Handles project inspection, environment diagnosis, toolchain auto-setup, ADB devices, APK validation, and diagnostic reports."""

    def __init__(self, window) -> None:
        super().__init__(window)
        self.win = window
        self._diag_started = 0.0
        self._diag_cid = ""
        self._prompted_projects: set[Path] = set()
        self._active_workers: set[QThread] = set()

    def _track_worker(self, worker: QThread) -> None:
        self._active_workers.add(worker)
        worker.finished.connect(lambda w=worker: self._active_workers.discard(w))

    def select_project(self) -> None:
        w = self.win
        root = choose_directory(
            w,
            "Selecionar pasta do projeto Expo",
            w.project_root or Path.home(),
            theme=w.preferences.theme,
        )
        if not root:
            return
        root = root.resolve()
        try:
            project = inspect_project(root)
        except (OSError, ValueError, RuntimeError) as error:
            log_event(w.logger, logging.WARNING, "project.selection_failed", operation="select_project", status="failed", error=str(error))
            w.notify(str(error), "red")
            return
        w.project_root = root
        w.project_info = project
        w.sidebar.set_project(project.name, str(root))
        w.dashboard.set_project(root, project.name, project.expo_version, w.export_directory)
        w.environment_page.project_label.setText(f"{project.name} · Expo {project.expo_version} · {root}")
        log_event(w.logger, logging.INFO, "project.selected", operation="select_project", status="success", name=project.name, expo=project.expo_version)
        self.refresh_diagnosis()

    def refresh_diagnosis(self) -> None:
        w = self.win
        if not w.project_root:
            w.notify("Selecione um projeto Expo antes de diagnosticar o ambiente.", "amber")
            return
        self._diag_started = time.monotonic()
        self._diag_cid = uuid.uuid4().hex[:12]
        worker = DiagnosisWorker(
            w.project_root,
            w.preferences,
            w.effective_gradle_cache_dir(),
            w.export_directory,
            w.effective_toolchains_dir(),
        )
        worker.completed.connect(self._diagnosis_ready)
        worker.failed.connect(self._diagnosis_failed)
        self._track_worker(worker)
        w.diagnosis_worker = worker
        worker.start()
        w.notify("Verificando Node.js, JDK, SDK Android e Gradle Wrapper.", "blue")

    def _auto_select_detected_toolchains(self, report: EnvironmentReport) -> bool:
        w = self.win
        changed = False
        jdk_check = next((c for c in report.checks if c.key == "jdk" and c.status == CheckStatus.READY and c.path), None)
        if jdk_check and not w.preferences.java_home:
            w.preferences.java_home = str(Path(jdk_check.path).parent.parent)
            changed = True
        sdk_check = next((c for c in report.checks if c.key == "sdk" and c.status == CheckStatus.READY and c.path), None)
        if sdk_check and not w.preferences.android_sdk:
            w.preferences.android_sdk = sdk_check.path
            changed = True
        if changed:
            w.preferences_store.save(w.preferences)
            w.settings_page.set_values(w.preferences, w.export_directory, w.effective_gradle_cache_dir(), w.effective_toolchains_dir())
            log_event(w.logger, logging.INFO, "toolchain.auto_selected", operation="auto_select_toolchain", status="saved")
        return changed

    def _diagnosis_ready(self, report: EnvironmentReport) -> None:
        w = self.win
        if w.project_root and w.project_root != report.project_root:
            return
        duration_ms = (time.monotonic() - self._diag_started) * 1000.0 if self._diag_started else 0.0
        w.report = report
        try:
            w.project_info = inspect_project(report.project_root)
        except (OSError, ValueError, RuntimeError) as error:
            self._diagnosis_failed(str(error))
            return

        auto_saved = self._auto_select_detected_toolchains(report)
        w.dashboard.set_project(report.project_root, w.project_info.name, w.project_info.expo_version, w.export_directory)
        w.dashboard.set_report(report)
        w.environment_page.set_report(report)
        w.builds_page.set_can_build(report.can_build)
        log_event(
            w.logger,
            logging.INFO,
            "diagnosis.completed",
            operation="environment_diagnosis",
            status="ready" if report.can_build else "blocked",
            duration_ms=duration_ms,
            correlation_id=self._diag_cid,
            can_build=report.can_build,
            auto_selected=auto_saved,
        )
        if w.pending_retry:
            pending = w.pending_retry
            w.pending_retry = None
            w.dashboard.set_architecture(Architecture(pending.get("architecture", Architecture.ARM64.value)))
            w.build_controller.start_build()
        elif report.can_build:
            w.notify("Diagnóstico concluído. Requisitos de build prontos.", "green")
        else:
            w.notify("Diagnóstico concluído. Resolva os requisitos indicados antes de compilar.", "amber")
            plan = build_provision_plan(report, w.effective_toolchains_dir())
            if (
                plan.has_work
                and report.project_root not in self._prompted_projects
                and not w.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
                and not w.build_controller.active_worker
            ):
                self._prompted_projects.add(report.project_root)
                QTimer.singleShot(140, lambda: self.open_toolchain_setup(auto_triggered=True))

    def open_toolchain_setup(self, auto_triggered: bool = False) -> None:
        w = self.win
        if not w.report:
            w.notify("Selecione um projeto Expo antes de configurar as ferramentas.", "amber")
            return
        if w.build_controller.active_worker:
            w.notify("Aguarde a operação atual terminar antes de configurar ferramentas.", "amber")
            return
        plan = build_provision_plan(w.report, w.effective_toolchains_dir())
        if not plan.has_work:
            if not auto_triggered:
                w.notify("JDK 17 e pacotes do Android SDK necessários já estão prontos.", "green")
            return

        dialog = ToolchainSetupDialog(
            plan,
            w.logger,
            theme=w.preferences.theme,
            reduced_motion=bool(w.preferences.reduced_motion),
            log_directory=w.storage.logs,
            parent=w,
        )
        accepted = dialog.exec() == ToolchainSetupDialog.DialogCode.Accepted
        payload = dialog.result_payload() or {}
        saved_log = payload.get("log_path") or (str(dialog.current_log_path) if dialog.current_log_path else "")
        dialog.deleteLater()
        if saved_log and Path(saved_log).is_file():
            w.last_log_path = Path(saved_log)
        if accepted and payload.get("success"):
                if payload.get("java_home"):
                    w.preferences.java_home = payload["java_home"]
                if payload.get("android_sdk"):
                    w.preferences.android_sdk = payload["android_sdk"]
                if payload.get("toolchains_root"):
                    default_tc = str(w.storage.toolchains_dir)
                    chosen_tc = payload["toolchains_root"]
                    w.preferences.toolchains_directory = "" if chosen_tc == default_tc else chosen_tc
                w.preferences_store.save(w.preferences)
                w.settings_page.set_values(w.preferences, w.export_directory, w.effective_gradle_cache_dir(), w.effective_toolchains_dir())
                w.notify("Ferramentas baixadas e auto-selecionadas com sucesso.", "green")
                self.refresh_diagnosis()

    def _diagnosis_failed(self, message: str) -> None:
        w = self.win
        w.report = None
        w.builds_page.set_can_build(False)
        log_event(
            w.logger,
            logging.ERROR,
            "diagnosis.failed",
            operation="environment_diagnosis",
            status="failed",
            correlation_id=self._diag_cid,
            error=message,
        )
        w.notify(message, "red")
        w.dashboard.set_summary(message, "red", build_result=False)

    def prepare_android_packages(self) -> None:
        w = self.win
        if not w.report or w.build_controller.active_worker:
            self.refresh_diagnosis()
            return
        sdk_check = next((item for item in w.report.checks if item.key == "sdk"), None)
        manager_check = next((item for item in w.report.checks if item.key == "sdkmanager"), None)
        packages = sdk_packages_to_install(w.report)
        if not sdk_check or not sdk_check.path or not packages:
            w.notify("Selecione um Android SDK e atualize o diagnóstico para identificar os pacotes necessários.", "amber")
            return
        if not manager_check or not manager_check.path:
            w.notify("SDK Command-line Tools ausentes. Instale as ferramentas oficiais do Android SDK em C: e selecione novamente o SDK.", "amber")
            return
        message = "O sdkmanager abrirá um terminal visível e instalará em C:\n\n" + "\n".join(packages) + "\n\nLeia e aceite as licenças no terminal. O app não aceita licenças automaticamente."
        if ConfirmDialog("Instalar pacotes do Android SDK", message, "Abrir instalação", w).exec() != ConfirmDialog.DialogCode.Accepted:
            return
        try:
            open_sdkmanager_install(Path(manager_check.path), Path(sdk_check.path), packages)
        except (OSError, ValueError) as error:
            w.notify(str(error), "red")
            return
        log_event(w.logger, logging.INFO, "sdk.install_requested", operation="sdkmanager", status="opened", packages=",".join(packages))
        w.notify("Terminal do sdkmanager aberto. Depois da instalação, atualize o diagnóstico.", "blue")

    def refresh_devices(self) -> None:
        w = self.win
        adb_check = next((check for check in w.report.checks if check.key == "adb"), None) if w.report else None
        if not adb_check or not adb_check.path:
            w.devices_page.set_devices([])
            w.notify("ADB não encontrado. Selecione um Android SDK com platform-tools.", "amber")
            return
        worker = DevicesWorker(Path(adb_check.path))
        worker.completed.connect(self._devices_ready)
        worker.failed.connect(lambda message: w.notify(f"Falha ao consultar ADB: {message}", "red"))
        self._track_worker(worker)
        w.devices_worker = worker
        worker.start()

    def _devices_ready(self, devices) -> None:
        w = self.win
        w.devices_page.set_devices(devices)
        authorized = sum(device.authorized for device in devices)
        w.notify(f"ADB encontrou {len(devices)} dispositivo(s), {authorized} autorizado(s).", "green" if authorized else "amber")

    def choose_apk(self) -> None:
        w = self.win
        if not w.report:
            self.refresh_diagnosis()
            w.notify("Selecione um projeto e configure o SDK para validar um APK.", "amber")
            return
        sdk_check = next((check for check in w.report.checks if check.key == "sdk"), None)
        if not sdk_check or not sdk_check.path:
            w.notify("Selecione um Android SDK para verificar assinatura e metadados.", "amber")
            return
        chosen = choose_open_file(
            w,
            "Selecionar APK para validar",
            w.export_directory,
            extensions=(".apk",),
            theme=w.preferences.theme,
        )
        if not chosen:
            return
        worker = ValidationWorker(chosen, Path(sdk_check.path))
        worker.completed.connect(self._apk_validated)
        worker.failed.connect(lambda message: w.notify(message, "red"))
        self._track_worker(worker)
        w.validation_worker = worker
        w.notify("Verificando integridade, assinatura e bundle JavaScript.", "blue")
        worker.start()

    def _apk_validated(self, artifact) -> None:
        w = self.win
        w.last_artifact = artifact
        w.dashboard.set_artifact(artifact)
        w.devices_page.set_artifact(artifact)
        w.notify("APK lido. Confira assinatura, bundle e ABI antes de instalar.", "green" if artifact.installable else "amber")

    def install_to_device(self) -> None:
        w = self.win
        if not w.last_artifact or not w.last_artifact.installable:
            w.notify("Somente APK com assinatura e bundle JavaScript validados pode ser instalado.", "amber")
            return
        indexes = w.devices_page.table.selectionModel().selectedRows()
        if len(indexes) != 1:
            w.notify("Selecione explicitamente um dispositivo autorizado.", "amber")
            return
        device = w.devices_page.devices[indexes[0].row()]
        if not device.authorized:
            w.notify("O dispositivo selecionado não está autorizado no ADB.", "amber")
            return
        adb_check = next((check for check in w.report.checks if check.key == "adb"), None) if w.report else None
        if not adb_check or not adb_check.path:
            w.notify("ADB não encontrado.", "red")
            return
        details = f"Instalar {w.last_artifact.path.name} em {device.serial}?\n\nO comando preserva dados com adb install -r. O app não será desinstalado."
        if ConfirmDialog("Confirmar instalação no Android", details, "Instalar APK", w).exec() != ConfirmDialog.DialogCode.Accepted:
            return
        command = command_for(Path(adb_check.path), ["-s", device.serial, "install", "-r", str(w.last_artifact.path)])
        w.build_controller.start_command(command, w.last_artifact.path.parent, "install", f"adb-install-{uuid.uuid4().hex[:10]}.log", f"Instalando em {device.serial}")

    def open_app_on_device(self) -> None:
        w = self.win
        if not w.last_artifact or not w.last_artifact.package_name:
            w.notify("Identificador de pacote não disponível.", "amber")
            return
        indexes = w.devices_page.table.selectionModel().selectedRows()
        if len(indexes) != 1:
            w.notify("Selecione o dispositivo autorizado onde o APK foi instalado.", "amber")
            return
        device = w.devices_page.devices[indexes[0].row()]
        adb_check = next((check for check in w.report.checks if check.key == "adb"), None) if w.report else None
        if not device.authorized or not adb_check or not adb_check.path:
            return
        command = command_for(Path(adb_check.path), ["-s", device.serial, "shell", "monkey", "-p", w.last_artifact.package_name, "1"])
        w.build_controller.start_command(command, w.last_artifact.path.parent, "open_app", f"adb-open-{uuid.uuid4().hex[:10]}.log", f"Abrindo app em {device.serial}")

    def export_last_apk(self) -> None:
        w = self.win
        if not w.last_artifact:
            w.notify("Nenhum APK validado para exportar.", "amber")
            return
        try:
            target = export_apk(w.last_artifact, w.export_directory)
        except (OSError, ValueError) as error:
            w.notify(str(error), "red")
            return
        log_event(w.logger, logging.INFO, "artifact.exported", operation="export_apk", status="success", filename=target.name)
        w.notify(f"APK exportado para {target}.", "green")

    def open_artifact_folder(self) -> None:
        if self.win.last_artifact:
            self.open_file_parent(str(self.win.last_artifact.path))

    def copy_artifact_path(self) -> None:
        w = self.win
        if w.last_artifact:
            QGuiApplication.clipboard().setText(str(w.last_artifact.path))
            w.notify("Caminho do APK copiado.", "green")

    def open_current_log(self) -> None:
        if self.win.last_log_path:
            self.open_log_path(str(self.win.last_log_path))

    def open_log_path(self, raw_path: str) -> None:
        path = Path(raw_path)
        if not path.is_file():
            self.win.notify("Arquivo de log não encontrado.", "amber")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def open_file_parent(self, raw_path: str) -> None:
        path = Path(raw_path)
        target = path.parent if path.is_file() else path
        if target.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
        else:
            self.win.notify("O caminho do artefato não está mais disponível.", "amber")

    def generate_diagnostic_report(self) -> None:
        w = self.win
        destination = choose_save_file(
            w,
            "Salvar relatório de diagnóstico",
            w.export_directory,
            default_name=f"diagnostico-coffe-expo-{datetime.now():%Y%m%d-%H%M}.json",
            extensions=(".json",),
            theme=w.preferences.theme,
        )
        if not destination:
            return
        try:
            json_path, txt_path = export_diagnostic_report(
                destination,
                project_name=w.project_root.name if w.project_root else "",
                report=w.report,
                recent_runs=w.history.list_runs(20),
                log_directory=w.storage.logs,
                preferences_summary={
                    "theme": w.preferences.theme,
                    "architecture": w.preferences.architecture,
                    "reduced_motion": w.preferences.reduced_motion,
                },
            )
        except OSError as error:
            w.notify(f"Não foi possível salvar o relatório: {error}", "red")
            return
        log_event(w.logger, logging.INFO, "diagnostic.exported", operation="diagnostic_report", status="success", filename=json_path.name)
        w.notify(f"Relatório sanitizado salvo em {json_path.name} e {txt_path.name}.", "green")

    def open_long_paths_guide(self) -> None:
        w = self.win
        log_event(
            w.logger,
            logging.INFO,
            "environment.long_paths_guide_opened",
            operation="long_paths_guide",
            status="opened",
        )
        dialog = LongPathsDialog(
            theme=w.preferences.theme,
            on_recheck=self._on_long_paths_rechecked,
            on_copied=self._on_long_paths_copied,
            parent=w,
        )
        dialog.exec()

    def _on_long_paths_copied(self, label: str) -> None:
        w = self.win
        log_event(
            w.logger,
            logging.INFO,
            "environment.long_paths_command_copied",
            operation="long_paths_guide",
            status="copied",
            command_type=label,
        )
        w.notify(f"Comando {label} copiado para a área de transferência.", "blue")

    def _on_long_paths_rechecked(self, enabled: bool) -> None:
        w = self.win
        log_event(
            w.logger,
            logging.INFO,
            "environment.long_paths_rechecked",
            operation="long_paths_guide",
            status="enabled" if enabled else "disabled",
            enabled=enabled,
        )
        w.environment_page.set_long_paths_enabled(enabled)
        w.settings_page.set_values(
            w.preferences,
            w.export_directory,
            w.effective_gradle_cache_dir(),
            w.effective_toolchains_dir(),
        )
        if w.project_root:
            self.refresh_diagnosis()
