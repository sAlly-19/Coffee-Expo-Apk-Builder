from __future__ import annotations

import logging
import time
import uuid
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer

from coffe_expo_apk_builder.domain.models import Architecture, BuildRequest, BuildRun, RunStatus, utc_now
from coffe_expo_apk_builder.infrastructure.logging_setup import log_event, sanitize
from coffe_expo_apk_builder.infrastructure.processes import child_environment
from coffe_expo_apk_builder.services.build_service import BuildWorker, DemoWorker
from coffe_expo_apk_builder.services.project_inspector import inspect_project
from coffe_expo_apk_builder.services.setup_service import CommandWorker, dependency_command, prebuild_command
from coffe_expo_apk_builder.ui.components import ConfirmDialog


class BuildController(QObject):
    """Coordinates Gradle builds, demo runs, and setup commands outside the UI thread."""

    def __init__(self, window) -> None:
        super().__init__(window)
        self.win = window
        self.active_worker: QThread | None = None
        self.active_kind = ""
        self.active_run: BuildRun | None = None
        self.correlation_id = ""
        self.started_clock = 0.0
        self.output_buffer: list[str] = []

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._update_elapsed)

        self.output_timer = QTimer(self)
        self.output_timer.setInterval(120)
        self.output_timer.timeout.connect(self._flush_output)

    def start_build(self) -> None:
        w = self.win
        if self.active_worker:
            w.notify("Já existe uma operação em andamento.", "amber")
            return
        previous_active = [run for run in w.history.list_runs() if run.get("status") == RunStatus.RUNNING.value and run.get("process_id")]
        if previous_active:
            w.notify("Uma tentativa anterior ainda pode estar executando. Confira o histórico antes de iniciar outro build.", "red")
            return
        if not w.project_root or not w.project_info:
            w.notify("Selecione um projeto Expo.", "amber")
            return
        if not w.report:
            w.env_controller.refresh_diagnosis()
            return
        blockers = [check.label for check in w.report.checks if check.required and not check.is_ready]
        if w.report.blockers or blockers:
            msg = "Build bloqueado: " + (w.report.blockers[0] if w.report.blockers else ", ".join(blockers))
            w.dashboard.set_summary(msg, "amber")
            w.notify("O diagnóstico informa o que está bloqueando a compilação.", "amber")
            return
        java_check = next((check for check in w.report.checks if check.key == "jdk"), None)
        sdk_check = next((check for check in w.report.checks if check.key == "sdk"), None)
        if not java_check or not sdk_check or not java_check.path or not sdk_check.path:
            w.notify("JDK ou SDK Android sem caminho verificável.", "red")
            return

        java_home = Path(java_check.path).parent.parent
        sdk_root = Path(sdk_check.path)
        environment = child_environment(java_home, sdk_root)
        environment["GRADLE_USER_HOME"] = str(w.storage.gradle_cache)

        attempt_id = uuid.uuid4().hex[:12]
        self.correlation_id = attempt_id
        architecture = w.dashboard.current_architecture
        log_path = w.storage.logs / f"{attempt_id}.log"
        run = BuildRun(
            attempt_id,
            w.project_root,
            w.project_info.name,
            architecture,
            RunStatus.RUNNING,
            utc_now(),
            log_path,
            simulated=False,
            command_label=f":{w.project_info.android_module}:assembleRelease",
        )
        self.active_run = run
        w.last_log_path = log_path
        w.history.save(run)
        records = w.history.list_runs()
        w.dashboard.set_recent_runs(records)
        w.sidebar.set_history_count(len(records))

        request = BuildRequest(
            attempt_id,
            w.project_root,
            w.project_info.android_module,
            architecture,
            java_home,
            sdk_root,
            w.export_directory,
            w.storage.logs,
            environment,
        )
        worker = BuildWorker(request, w.logger)
        worker.output.connect(self._process_output)
        worker.process_started.connect(self._build_process_started)
        worker.completed.connect(self._build_completed)
        worker.finished.connect(lambda: self._worker_finished(worker))
        self.active_worker = worker
        self.active_kind = "build"
        self.started_clock = time.monotonic()

        w.dashboard.console.clear()
        w.builds_page.clear_output()
        w.dashboard.log_button.setEnabled(True)
        w.dashboard.clear_artifact("Build atual em andamento; nenhum APK desta tentativa foi validado.")
        w.dashboard.set_busy(True)
        w.builds_page.set_busy(True)
        w.navigate("overview")
        self.timer.start()
        worker.start()
        log_event(
            w.logger,
            logging.INFO,
            "build.requested",
            operation="gradle_build",
            status="started",
            correlation_id=attempt_id,
            architecture=architecture.value,
        )

    def start_demo(self) -> None:
        w = self.win
        if self.active_worker:
            return
        attempt_id = uuid.uuid4().hex[:12]
        self.correlation_id = attempt_id
        root = w.project_root or Path.cwd()
        name = w.project_info.name if w.project_info else "Projeto ilustrativo"
        log_path = w.storage.logs / f"{attempt_id}-demo.log"
        run = BuildRun(
            attempt_id,
            root,
            name,
            Architecture(w.dashboard.current_architecture),
            RunStatus.RUNNING,
            utc_now(),
            log_path,
            simulated=True,
            command_label="Prévia demonstrativa (sem Gradle)",
        )
        self.active_run = run
        w.last_log_path = log_path
        w.history.save(run)
        w.dashboard.clear_artifact("Prévia demonstrativa; nenhum APK real foi criado.")
        w.dashboard.console.clear()
        w.builds_page.clear_output()
        w.dashboard.log_button.setEnabled(True)
        w.dashboard.set_busy(True, simulated=True)
        w.builds_page.set_busy(True, simulated=True)
        w.dashboard.append_output("PRÉVIA DEMONSTRATIVA — nenhum APK será criado.")
        w.builds_page.append_output("PRÉVIA DEMONSTRATIVA — nenhum APK será criado.")
        w.navigate("overview")

        worker = DemoWorker()
        worker.output.connect(self._process_output)
        worker.completed.connect(self._demo_completed)
        worker.finished.connect(lambda: self._worker_finished(worker))
        self.active_worker = worker
        self.active_kind = "demo"
        self.started_clock = time.monotonic()
        self.timer.start()
        log_event(
            w.logger,
            logging.INFO,
            "demo.requested",
            operation="demo_preview",
            status="started",
            correlation_id=attempt_id,
        )
        worker.start()

    def start_command(self, command: list[str], cwd: Path, kind: str, log_name: str, label: str) -> None:
        w = self.win
        cid = uuid.uuid4().hex[:12]
        self.correlation_id = cid
        worker = CommandWorker(command, cwd, w.storage.logs / log_name, label)
        worker.output.connect(self._process_output)
        worker.completed.connect(lambda result: self._setup_completed(kind, result))
        worker.finished.connect(lambda: self._worker_finished(worker))
        self.active_worker = worker
        self.active_kind = kind
        self.started_clock = time.monotonic()
        w.dashboard.set_busy(True)
        w.builds_page.set_busy(True)
        self.timer.start()
        log_event(
            w.logger,
            logging.INFO,
            "operation.started",
            operation=kind,
            status="started",
            correlation_id=cid,
            project=cwd.name,
        )
        worker.start()

    def prepare_dependencies(self) -> None:
        w = self.win
        if not w.project_info or self.active_worker:
            return
        command = dependency_command(w.project_info)
        message = (
            f"O app executará a preparação usando {w.project_info.package_manager} e o lockfile detectado, dentro de:\n\n"
            f"{w.project_root}\n\nA ação altera node_modules; nenhum outro arquivo de configuração será escolhido automaticamente."
        )
        if ConfirmDialog("Preparar dependências JavaScript", message, "Preparar", w).exec() != ConfirmDialog.DialogCode.Accepted:
            return
        self.start_command(
            command,
            w.project_root,
            "dependencies",
            f"dependencies-{uuid.uuid4().hex[:10]}.log",
            f"Preparando dependências com {w.project_info.package_manager}",
        )

    def prebuild_android(self) -> None:
        w = self.win
        if not w.project_info or not w.project_root or self.active_worker:
            return
        message = (
            "O Expo Prebuild criará a pasta android/ e arquivos nativos dentro do projeto. Revise as alterações depois. "
            f"O app executará apenas:\n\nnpx expo prebuild --platform android\n\nNão será usado --clean.\n\nProjeto: {w.project_root}"
        )
        if ConfirmDialog("Preparar projeto Android", message, "Executar Prebuild", w).exec() != ConfirmDialog.DialogCode.Accepted:
            return
        command = prebuild_command(w.project_info)
        self.start_command(command, w.project_root, "prebuild", f"prebuild-{uuid.uuid4().hex[:10]}.log", "Expo Prebuild Android")

    def cancel_active(self) -> None:
        worker = self.active_worker
        if not worker:
            return
        if self.active_kind == "build" and isinstance(worker, BuildWorker):
            worker.cancel()
        elif self.active_kind == "demo" and isinstance(worker, DemoWorker):
            worker.cancel()
        elif isinstance(worker, CommandWorker):
            worker.cancel()
        msg = "Cancelamento solicitado para o processo iniciado pelo aplicativo."
        self.win.dashboard.append_output(msg)
        self.win.builds_page.append_output(msg)
        log_event(
            self.win.logger,
            logging.WARNING,
            "operation.cancel_requested",
            operation=self.active_kind or "unknown",
            status="cancelling",
            correlation_id=self.correlation_id,
        )

    def retry_run(self, attempt_id: str) -> None:
        w = self.win
        if not attempt_id or self.active_worker:
            return
        record = w.history.get_run(attempt_id)
        if not record:
            w.notify("Tentativa não encontrada no histórico.", "red")
            return
        root = Path(record["project_root"])
        try:
            project = inspect_project(root)
        except (OSError, ValueError, RuntimeError) as error:
            w.notify(f"O projeto da tentativa não está disponível: {error}", "red")
            return
        w.project_root = root
        w.project_info = project
        w.sidebar.set_project(project.name, str(root))
        w.dashboard.set_project(root, project.name, project.expo_version, w.export_directory)
        w.pending_retry = record
        w.env_controller.refresh_diagnosis()
        w.navigate("overview")
        log_event(
            w.logger,
            logging.INFO,
            "interaction.retry_requested",
            operation="retry_build",
            status="pending_diagnosis",
            correlation_id=attempt_id,
        )

    def _process_output(self, line: str) -> None:
        self.output_buffer.append(line)
        if len(self.output_buffer) >= 50:
            self._flush_output()
        elif not self.output_timer.isActive():
            self.output_timer.start()
        if self.active_run and self.active_run.simulated:
            self.active_run.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.active_run.log_path.open("a", encoding="utf-8") as stream:
                stream.write(sanitize(line) + "\n")
        self.win.dashboard.set_build_progress(line)

    def _build_process_started(self, process_id: int) -> None:
        if self.active_run:
            self.active_run.process_id = process_id
            self.win.history.save(self.active_run)

    def _flush_output(self) -> None:
        self.output_timer.stop()
        if self.output_buffer:
            chunk = "\n".join(self.output_buffer[-100:])
            self.output_buffer.clear()
            self.win.dashboard.append_output(chunk)
            self.win.builds_page.append_output(chunk)

    def _update_elapsed(self) -> None:
        if self.started_clock:
            seconds = int(time.monotonic() - self.started_clock)
            self.win.dashboard.set_elapsed(f"{seconds // 60:02d}:{seconds % 60:02d}")

    def _build_completed(self, result: dict) -> None:
        w = self.win
        self.timer.stop()
        self._flush_output()
        run = self.active_run
        if not run:
            return
        duration_ms = (time.monotonic() - self.started_clock) * 1000.0 if self.started_clock else 0.0
        run.exit_code = result.get("exit_code")
        run.ended_at = utc_now()
        run.artifacts = result.get("artifacts", [])
        run.error_summary = result.get("summary", "")
        if result.get("cancelled"):
            run.status = RunStatus.CANCELLED
        elif result.get("exit_code") == 0 and run.artifacts:
            run.status = RunStatus.SUCCESS
        else:
            run.status = RunStatus.FAILED

        w.history.save(run)
        w.dashboard.set_busy(False)
        w.builds_page.set_busy(False)
        tone = "green" if run.status == RunStatus.SUCCESS else "amber" if run.status == RunStatus.CANCELLED else "red"
        summary = run.error_summary or ("Build concluído e APK validado." if run.status == RunStatus.SUCCESS else "Processo encerrado sem gerar APK validado.")
        w.dashboard.set_summary(summary, tone)
        if run.artifacts:
            w.last_artifact = run.artifacts[0]
            w.dashboard.set_artifact(w.last_artifact)
            w.devices_page.set_artifact(w.last_artifact)
        else:
            w.dashboard.clear_artifact("Nenhum APK foi validado nesta tentativa.")
        w.last_log_path = run.log_path
        log_event(
            w.logger,
            logging.INFO if run.status == RunStatus.SUCCESS else logging.ERROR,
            "build.completed",
            operation="gradle_build",
            status=run.status.value,
            duration_ms=duration_ms,
            correlation_id=run.attempt_id,
            exit_code=run.exit_code,
            artifact_count=len(run.artifacts),
        )
        w.notify(summary, tone)
        records = w.history.list_runs()
        w.history_page.set_records(records)
        w.dashboard.set_recent_runs(records)
        w.sidebar.set_history_count(len(records))
        w.finish_close_if_requested()

    def _demo_completed(self, result: dict) -> None:
        w = self.win
        self.timer.stop()
        self._flush_output()
        run = self.active_run
        if not run:
            return
        duration_ms = (time.monotonic() - self.started_clock) * 1000.0 if self.started_clock else 0.0
        run.ended_at = utc_now()
        run.status = RunStatus.CANCELLED if result.get("cancelled") else RunStatus.DEMO
        run.error_summary = result.get("summary", "")
        w.history.save(run)
        w.dashboard.set_busy(False)
        w.builds_page.set_busy(False)
        w.dashboard.set_summary(run.error_summary, "amber" if result.get("cancelled") else "blue")
        w.dashboard.set_artifact(None, simulated=True)
        w.last_log_path = run.log_path
        log_event(
            w.logger,
            logging.INFO,
            "demo.completed",
            operation="demo_preview",
            status=run.status.value,
            duration_ms=duration_ms,
            correlation_id=run.attempt_id,
        )
        w.notify(run.error_summary, "amber" if result.get("cancelled") else "blue")
        records = w.history.list_runs()
        w.history_page.set_records(records)
        w.dashboard.set_recent_runs(records)
        w.sidebar.set_history_count(len(records))
        w.finish_close_if_requested()

    def _setup_completed(self, kind: str, result: dict) -> None:
        w = self.win
        self.timer.stop()
        self._flush_output()
        duration_ms = (time.monotonic() - self.started_clock) * 1000.0 if self.started_clock else 0.0
        success = result.get("exit_code") == 0 and not result.get("cancelled") and not result.get("error")
        message = result.get("error") or (f"{kind} concluído." if success else f"{kind} encerrado com código {result.get('exit_code')}.")
        w.dashboard.set_busy(False)
        w.builds_page.set_busy(False)
        w.dashboard.set_summary(message, "green" if success else "red" if not result.get("cancelled") else "amber", build_result=False)
        w.last_log_path = Path(result["log_path"])
        if kind == "install":
            w.devices_page.set_install_succeeded(success)
        status = "success" if success else "cancelled" if result.get("cancelled") else "failed"
        log_event(
            w.logger,
            logging.INFO if success else logging.WARNING,
            "operation.completed",
            operation=kind,
            status=status,
            duration_ms=duration_ms,
            correlation_id=self.correlation_id,
        )
        w.notify(message, "green" if success else "amber" if result.get("cancelled") else "red")
        if success and kind in {"dependencies", "prebuild"}:
            w.env_controller.refresh_diagnosis()
        w.finish_close_if_requested()

    def _worker_finished(self, worker: QThread) -> None:
        if self.active_worker is worker:
            self.active_worker = None
            self.active_kind = ""
        worker.deleteLater()
        self.win.finish_close_if_requested()
