from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
from threading import Thread
import time
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from coffe_expo_apk_builder.domain.models import Architecture, ApkArtifact, BuildRequest
from coffe_expo_apk_builder.infrastructure.logging_setup import sanitize, strip_ansi
from coffe_expo_apk_builder.infrastructure.processes import child_environment, command_for, stop_process_tree
from coffe_expo_apk_builder.services.apk_service import validate_apk


class BuildWorker(QThread):
    output = Signal(str)
    process_started = Signal(int)
    completed = Signal(object)

    def __init__(self, request: BuildRequest, logger: logging.Logger) -> None:
        super().__init__()
        self.request = request
        self.logger = logger
        self._cancel_requested = threading.Event()
        self._process: subprocess.Popen[str] | None = None
        self._output_lines: list[str] = []

    def cancel(self) -> None:
        self._cancel_requested.set()
        process = self._process
        if process is not None:
            Thread(target=stop_process_tree, args=(process,), daemon=True).start()

    def run(self) -> None:
        request = self.request
        log_path = request.log_directory / f"{request.attempt_id}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        wrapper = request.project_root / "android" / "gradlew.bat"
        args = [f":{request.module}:assembleRelease"]
        if request.architecture == Architecture.ARM64:
            args.append("-PreactNativeArchitectures=arm64-v8a")
        if request.max_workers:
            args.append(f"--max-workers={request.max_workers}")
        command = command_for(wrapper, args)
        env = dict(request.environment or child_environment(request.java_home, request.android_sdk))
        if request.cmake_parallel_level:
            env["CMAKE_BUILD_PARALLEL_LEVEL"] = str(request.cmake_parallel_level)
        before = {path: (path.stat().st_mtime_ns, path.stat().st_size) for path in (request.project_root / "android" / request.module / "build" / "outputs" / "apk").rglob("*.apk")} if (request.project_root / "android" / request.module / "build" / "outputs" / "apk").exists() else {}
        started = time.monotonic()
        exit_code: int | None = None
        summary = ""
        error_kind = ""
        artifacts: list[ApkArtifact] = []
        try:
            self.logger.info("build.start attempt=%s project=%s architecture=%s", request.attempt_id, request.project_root.name, request.architecture.value)
            self.output.emit(f"Iniciando {args[0]} com o Gradle Wrapper do projeto.")
            with log_path.open("a", encoding="utf-8", errors="replace") as log:
                self._process = subprocess.Popen(command, cwd=request.project_root / "android", env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1, creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
                self.process_started.emit(self._process.pid)
                assert self._process.stdout is not None
                for line in self._process.stdout:
                    clean = sanitize(strip_ansi(line.rstrip()))
                    self._output_lines.append(clean)
                    log.write(clean + "\n")
                    log.flush()
                    self.output.emit(clean)
                exit_code = self._process.wait()
            if self._cancel_requested.is_set():
                summary = "Build cancelado pelo usuário."
            elif exit_code != 0:
                joined_output = "\n".join(self._output_lines)
                error_kind = self._detect_error_kind(joined_output)
                summary = self._classify_error(joined_output, exit_code)
            else:
                output_directory = request.project_root / "android" / request.module / "build" / "outputs" / "apk"
                candidates = sorted(output_directory.rglob("*.apk")) if output_directory.exists() else []
                fresh = [path for path in candidates if path not in before or (path.stat().st_mtime_ns, path.stat().st_size) != before[path]]
                up_to_date = any("UP-TO-DATE" in line or "NO-SOURCE" in line for line in self._output_lines)
                selected = fresh if fresh else (candidates if up_to_date else [])
                if not selected:
                    summary = "Gradle terminou sem erro, mas não foi possível associar um APK à tentativa atual. Nenhum artefato antigo foi apresentado como resultado."
                else:
                    for path in selected:
                        try:
                            artifacts.append(validate_apk(path, request.android_sdk))
                        except (OSError, ValueError, subprocess.SubprocessError) as error:
                            self.output.emit(f"APK encontrado, validação incompleta: {sanitize(str(error))}")
                    if not artifacts:
                        summary = "O APK foi encontrado, mas não pôde ser validado. Consulte o log completo."
                    elif not any(item.installable for item in artifacts):
                        summary = "Build concluído, mas nenhum APK passou pela validação de assinatura e bundle JavaScript."
        except Exception as error:  # noqa: BLE001 - Never let an exception escape QThread.run()
            summary = f"Não foi possível iniciar ou acompanhar o Gradle: {sanitize(str(error) or type(error).__name__)}"
            self.logger.exception("build.process.error attempt=%s", request.attempt_id)
        finally:
            elapsed = round(time.monotonic() - started, 3)
            self.logger.info("build.end attempt=%s exit=%s seconds=%s cancelled=%s", request.attempt_id, exit_code, elapsed, self._cancel_requested.is_set())
            self.completed.emit({
                "exit_code": exit_code,
                "cancelled": self._cancel_requested.is_set(),
                "summary": summary,
                "error_kind": error_kind,
                "artifacts": artifacts,
                "log_path": str(log_path),
                "elapsed": elapsed,
            })

    @staticmethod
    def _detect_error_kind(output: str) -> str:
        text = output.casefold()
        if any(
            marker in text
            for marker in (
                "filename longer than 260",
                "longer than 260 characters",
                "cmake_object_path_max",
                "path too long",
            )
        ):
            return "max_path"
        if any(
            marker in text
            for marker in (
                "llvm error: out of memory",
                "allocation failed",
                "arquivo de pagina",
                "paging file",
                "0xe06d7363",
                "outofmemoryerror",
                "cannot allocate memory",
            )
        ):
            return "oom"
        if "no space left" in text or "disk full" in text or "there is not enough space" in text:
            return "disk_space"
        if "unsupported class file major version" in text or "requires jdk" in text or "jdk 17" in text:
            return "jdk"
        if "sdk location not found" in text or "failed to find target" in text or ("ndk" in text and "not found" in text):
            return "sdk"
        if "could not resolve" in text or "could not download" in text or "failed to download" in text:
            return "network"
        if "corrupt" in text and ("cache" in text or "zip" in text):
            return "corrupt_cache"
        return "generic"

    @classmethod
    def _classify_error(cls, output: str, exit_code: int) -> str:
        kind = cls._detect_error_kind(output)
        if kind == "max_path":
            return (
                "Caminho de arquivo excedeu o limite de 260 caracteres do Windows (MAX_PATH) no CMake/Ninja. "
                "Mude o cache Gradle para C:\\cg (ou %LOCALAPPDATA%\\cg) e tente novamente."
            )
        if kind == "oom":
            return (
                "Memória RAM ou arquivo de paginação do Windows insuficiente durante a compilação nativa C++ "
                "(CMake/NDK). Ative o Modo econômico de memória e feche aplicativos pesados antes de tentar novamente."
            )
        if kind == "disk_space":
            return "Espaço insuficiente no volume usado pelo build. Libere espaço no volume indicado no diagnóstico."
        if kind == "jdk":
            return "JDK incompatível com o Gradle ou Android Gradle Plugin deste projeto. Selecione a versão exigida e tente novamente."
        if kind == "sdk":
            return "Android SDK, plataforma ou NDK ausente. Confira o diagnóstico do ambiente."
        if kind == "network":
            return "Não foi possível baixar uma dependência. Verifique a conexão e tente novamente."
        if kind == "corrupt_cache":
            return "O Gradle sinalizou possível cache corrompido. A limpeza dirigida deve ser confirmada em Preferências."
        return f"Falha de compilação na etapa reportada pelo Gradle (código {exit_code}). Abra o log completo para ver o primeiro erro."
