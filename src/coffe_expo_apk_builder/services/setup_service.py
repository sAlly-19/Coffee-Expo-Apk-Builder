from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from coffe_expo_apk_builder.domain.models import EnvironmentReport
from coffe_expo_apk_builder.infrastructure.logging_setup import sanitize
from coffe_expo_apk_builder.infrastructure.processes import batch_command_line, command_for, stop_process_tree
from coffe_expo_apk_builder.services.project_inspector import ProjectInfo


class CommandWorker(QThread):
    output = Signal(str)
    completed = Signal(object)

    def __init__(self, command: str | list[str], cwd: Path, log_path: Path, label: str) -> None:
        super().__init__()
        self.command = command
        self.cwd = cwd
        self.log_path = log_path
        self.label = label
        self._cancel_requested = threading.Event()
        self._process: subprocess.Popen[str] | None = None

    def cancel(self) -> None:
        self._cancel_requested.set()
        if self._process:
            threading.Thread(target=stop_process_tree, args=(self._process,), daemon=True).start()

    def run(self) -> None:
        code: int | None = None
        error = ""
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self.log_path.open("a", encoding="utf-8") as log:
                self._process = subprocess.Popen(self.command, cwd=self.cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1, creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
                assert self._process.stdout is not None
                for line in self._process.stdout:
                    clean = sanitize(line.rstrip())
                    log.write(clean + "\n")
                    log.flush()
                    self.output.emit(clean)
                code = self._process.wait()
        except Exception as exception:  # noqa: BLE001 - Never let an exception escape QThread.run()
            error = sanitize(str(exception) or type(exception).__name__)
        self.completed.emit({"exit_code": code, "cancelled": self._cancel_requested.is_set(), "error": error, "log_path": str(self.log_path), "label": self.label})


def dependency_command(project: ProjectInfo) -> str | list[str]:
    manager = project.package_manager
    if manager == "npm":
        return command_for(Path(shutil.which("npm") or "npm.cmd"), ["ci"])
    if manager == "pnpm":
        return command_for(Path(shutil.which("pnpm") or "pnpm.cmd"), ["install", "--frozen-lockfile"])
    if manager == "yarn":
        return command_for(Path(shutil.which("yarn") or "yarn.cmd"), ["install", "--immutable"])
    if manager == "bun":
        return command_for(Path(shutil.which("bun") or "bun.exe"), ["install", "--frozen-lockfile"])
    raise ValueError("Não foi possível identificar um gerenciador e lockfile compatíveis.")


def prebuild_command(project: ProjectInfo) -> str | list[str]:
    executable = Path(shutil.which("npx") or "npx.cmd")
    return command_for(executable, ["expo", "prebuild", "--platform", "android"])


def sdk_packages_to_install(report: EnvironmentReport) -> list[str]:
    packages: list[str] = []
    for check in report.checks:
        if check.status.value == "ready" or not check.required:
            continue
        if check.key == "platform" and re.fullmatch(r"android-\d+", check.version):
            packages.append(f"platforms;{check.version}")
        elif check.key == "build-tools" and re.fullmatch(r"[0-9.]+", check.version):
            packages.append(f"build-tools;{check.version}")
        elif check.key == "ndk" and re.fullmatch(r"[0-9.]+", check.version):
            packages.append(f"ndk;{check.version}")
    return packages


def open_sdkmanager_install(sdkmanager: Path, sdk_root: Path, packages: list[str]) -> None:
    if not packages or any(not re.fullmatch(r"(?:platforms;android-\d+|build-tools;[0-9.]+|ndk;[0-9.]+)", package) for package in packages):
        raise ValueError("A lista de pacotes contém um identificador não reconhecido.")
    arguments = ["--sdk_root", str(sdk_root), "--install", *packages]
    if os.name == "nt":
        subprocess.Popen(batch_command_line(sdkmanager, arguments, keep_open=True), creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    else:
        subprocess.Popen(command_for(sdkmanager, arguments), start_new_session=True)
