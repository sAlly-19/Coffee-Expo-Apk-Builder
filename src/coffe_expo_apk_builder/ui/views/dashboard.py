from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from coffe_expo_apk_builder.domain.models import Architecture, EnvironmentReport
from coffe_expo_apk_builder.infrastructure.logging_setup import strip_ansi
from coffe_expo_apk_builder.ui.icons import render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES
from coffe_expo_apk_builder.ui.views.dashboard_states.compiling_view import CompilingView
from coffe_expo_apk_builder.ui.views.dashboard_states.failure_view import FailureView
from coffe_expo_apk_builder.ui.views.dashboard_states.setup_view import SetupView
from coffe_expo_apk_builder.ui.views.dashboard_states.success_view import SuccessView
from coffe_expo_apk_builder.ui.widgets.animated_stack import AnimatedStackedWidget


STATE_COPY = {
    "setup": (
        "COMPILAÇÃO / ANDROID",
        "Seu próximo APK, sem complicação.",
        "Prepare o ambiente, configure o build e exporte um APK Android diretamente do Windows.",
    ),
    "compiling": (
        "COMPILAÇÃO / EXECUÇÃO",
        "Compilação em andamento",
        "O Gradle está trabalhando em segundo plano. Você pode acompanhar as etapas e os logs em tempo real.",
    ),
    "failure": (
        "COMPILAÇÃO / DIAGNÓSTICO",
        "Build interrompido",
        "Identificamos uma causa provável e o próximo passo para tentar novamente.",
    ),
    "success": (
        "COMPILAÇÃO / RESULTADO",
        "APK gerado com sucesso",
        "O pacote foi validado. Você pode exportar o arquivo ou instalá-lo em um Android autorizado.",
    ),
}


_DOT_PROGRESS_RE = re.compile(r"^\.{2,}.*?(\d{1,3})%")
_ASCII_BAR_RE = re.compile(r"^\[[=#\.\-\s]+\]\s*(\d{1,3})%")
_TASK_RE = re.compile(r"^>\s*Task\s+(:[^\s]+)")
_GRADLE_ZIP_RE = re.compile(r"Downloading\s+https?://[^\s/]+/.*/(gradle-[^/\s]+\.zip)", re.IGNORECASE)


class DashboardPage(QWidget):
    """Overview coordinator switching cleanly between the 4 reference states."""

    select_project = Signal()
    select_export = Signal()
    start_build = Signal()
    cancel_build = Signal()
    prepare_dependencies = Signal()
    prepare_android = Signal()
    prebuild_android = Signal()
    show_environment = Signal()
    show_history = Signal()
    export_apk = Signal()
    open_artifact = Signal()
    copy_artifact = Signal()
    install_apk = Signal()
    open_log = Signal()
    setup_toolchain = Signal()
    low_memory_toggled = Signal(bool)
    switch_cache_and_retry = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._theme = "dark"
        self.project_root: Path | None = None
        self.report: EnvironmentReport | None = None
        self.current_architecture = Architecture.ARM64
        self.busy = False
        self.current_state = "setup"
        self._has_real_build_state = False
        self._build_stage = 0
        self._build_percent = 12.0
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 14, 24, 12)
        root.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(16)
        text = QVBoxLayout()
        text.setSpacing(3)
        self.context = QLabel(STATE_COPY["setup"][0])
        self.context.setProperty("role", "eyebrow")
        self.title = QLabel(STATE_COPY["setup"][1])
        self.title.setProperty("role", "title")
        self.subtitle = QLabel(STATE_COPY["setup"][2])
        self.subtitle.setProperty("role", "subtitle")
        for w in (self.context, self.title, self.subtitle):
            text.addWidget(w)
        head.addLayout(text, 1)

        self.verify_button = QPushButton("Verificar ambiente")
        self.verify_button.clicked.connect(self.show_environment)
        self.new_build_button = QPushButton("Nova compilação")
        self.new_build_button.setVisible(False)
        self.new_build_button.clicked.connect(lambda: self._apply_state("setup"))
        head.addWidget(self.verify_button, 0, Qt.AlignmentFlag.AlignTop)
        head.addWidget(self.new_build_button, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 2, 4, 8)
        body.setSpacing(0)

        self.stack = AnimatedStackedWidget()
        self.setup_view = SetupView()
        self.compiling_view = CompilingView()
        self.failure_view = FailureView()
        self.success_view = SuccessView()
        for view in (self.setup_view, self.compiling_view, self.failure_view, self.success_view):
            self.stack.addWidget(view)

        body.addWidget(self.stack)
        body.addStretch(1)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        self._connect_views()
        self._apply_state("setup")
        self.set_theme("dark")

    def _connect_views(self) -> None:
        self.setup_view.select_project.connect(self.select_project)
        self.setup_view.select_export.connect(self.select_export)
        self.setup_view.start_build.connect(self.start_build)
        self.setup_view.architecture_changed.connect(self._on_architecture_changed)
        self.setup_view.show_environment.connect(self.show_environment)
        self.setup_view.show_history.connect(self.show_history)
        self.setup_view.setup_toolchain.connect(self.setup_toolchain)
        self.setup_view.low_memory_toggled.connect(self.low_memory_toggled)

        self.compiling_view.open_log.connect(self.open_log)
        self.compiling_view.download_log.connect(self.open_log)
        self.compiling_view.cancel_build.connect(self.cancel_build)

        self.failure_view.retry_build.connect(self.start_build)
        self.failure_view.review_settings.connect(lambda: self._apply_state("setup"))
        self.failure_view.open_log.connect(self.open_log)
        self.failure_view.switch_cache_and_retry.connect(self.switch_cache_and_retry)

        self.success_view.export_apk.connect(self.export_apk)
        self.success_view.open_artifact.connect(self.open_artifact)
        self.success_view.copy_artifact.connect(self.copy_artifact)
        self.success_view.open_devices.connect(self.install_apk)
        self.success_view.install_apk.connect(self.install_apk)

    @property
    def console(self):
        return self.compiling_view.log_card.console

    @property
    def log_button(self):
        return self.compiling_view.log_card.open_btn

    def _on_architecture_changed(self, arch: Architecture) -> None:
        self.current_architecture = arch

    def _apply_state(self, state: str) -> None:
        self.current_state = state
        index_map = {"setup": 0, "compiling": 1, "failure": 2, "success": 3}
        self.stack.setCurrentIndexAnimated(index_map[state])
        eyebrow, title, subtitle = STATE_COPY[state]
        self.context.setText(eyebrow)
        self.title.setText(title)
        self.subtitle.setText(subtitle)
        self.verify_button.setVisible(state == "setup")
        self.new_build_button.setVisible(state == "success")
        self.setup_view.banner.set_idle_motion(state == "setup" and not self.busy)

    def _state(self, state: str) -> None:
        self._apply_state(state)

    def set_project(self, root: Path, name: str, expo: str, export_directory: Path) -> None:
        self.project_root = root
        self.setup_view.set_project(root, name, expo, export_directory)
        if not self.busy:
            self._apply_state("setup")

    def set_export_directory(self, directory: Path) -> None:
        self.setup_view.set_export_directory(directory)

    def set_architecture(self, architecture: Architecture) -> None:
        self.current_architecture = architecture
        self.setup_view.set_architecture(architecture)

    def set_low_memory(self, active: bool) -> None:
        self.setup_view.set_low_memory(active)

    def set_report(self, report: EnvironmentReport) -> None:
        self.report = report
        self.setup_view.set_report(report)

        vol_rows: list[tuple[str, str, bool]] = []
        for volume, free_bytes in report.disk_free.items():
            gb = free_bytes / (1024**3)
            vol_rows.append((f"Volume {volume}", f"{gb:.1f} GB livres", gb < 5.0))
        if vol_rows:
            self.compiling_view.disk_card.set_volumes(vol_rows)
            self.failure_view.disk_card.set_volumes(vol_rows)

        module = report.detected_module or "app"
        self.compiling_view.set_details([
            ("Projeto", report.project_name, False),
            ("Arquitetura", self.current_architecture.value, False),
            ("Variante", "release", False),
            ("Tarefa Gradle", f":{module}:assembleRelease", False),
            ("Pacote", report.application_id or "Não identificado", False),
            ("Execução", "Pronto", False),
        ])
        if not self.busy:
            self._apply_state("setup")

    def set_recent_runs(self, records: list[dict]) -> None:
        self.setup_view.set_recent_runs(records)

    def set_busy(self, active: bool) -> None:
        self.busy = active
        self.setup_view.banner.set_idle_motion(not active and self.current_state == "setup")
        self.setup_view.banner.change_button.setEnabled(not active)
        self.setup_view.browse_btn.setEnabled(not active)
        self.setup_view.build_button.setEnabled(not active and self.project_root is not None)
        if active:
            self._has_real_build_state = True
            self._build_stage = 0
            self._build_percent = 12.0
            proj_name = self.report.project_name if self.report else "Projeto Expo"
            module = (self.report.detected_module if self.report and self.report.detected_module else "app")
            self.compiling_view.hero.configure(
                tone="amber",
                icon_name="terminal",
                eyebrow=f"BUILD · {self.current_architecture.value.upper()} · RELEASE",
                headline="Transformando código em APK...",
                subtitle=f"{proj_name} · :{module}:assembleRelease · Gradle Wrapper",
                timer_text="00:00",
                timer_caption="TEMPO DECORRIDO",
                progress_value=12.0,
                footer_left="O Gradle está trabalhando em segundo plano.",
                footer_right="Execução em andamento · 12%",
                active_motion=True,
            )
            self.compiling_view.set_details([
                ("Projeto", proj_name, False),
                ("Arquitetura", self.current_architecture.value, False),
                ("Variante", "release", False),
                ("Tarefa Gradle", f":{module}:assembleRelease", False),
                ("Pacote", (self.report.application_id if self.report else "") or "Não identificado", False),
                ("Execução", "Em andamento", True),
            ])
            self._apply_state("compiling")

    @staticmethod
    def _format_build_caption(line: str, current_stage: int) -> tuple[str | None, float | None, int]:
        clean = strip_ansi(line).strip()
        if not clean or set(clean) <= {"-", "=", "*"}:
            return (None, None, current_stage)
        if clean.startswith(("w: file:///", "Note:", "^", "PLEASE ATTACH", "C/C++: clang++:", "C/C++: #", "C/C++: 0.")):
            return (None, None, current_stage)

        if _DOT_PROGRESS_RE.match(clean):
            pcts = [min(100, int(val)) for val in re.findall(r"(\d{1,3})%", clean)]
            pct = max(pcts) if pcts else 0
            return (f"Baixando distribuição Gradle ({pct}%)...", round(8.0 + pct * 0.12, 1), current_stage)

        if _ASCII_BAR_RE.match(clean):
            return (None, None, current_stage)

        zip_match = _GRADLE_ZIP_RE.search(clean)
        if zip_match:
            return (f"Baixando {zip_match.group(1)}...", 8.0, 0)

        task_match = _TASK_RE.match(clean)
        if task_match:
            task = task_match.group(1)
            lowered = task.casefold()
            inferred = (
                4 if any(x in lowered for x in ("validate", "sign"))
                else 3 if any(x in lowered for x in ("assemble", "package", "apk"))
                else 2 if any(x in lowered for x in ("bundle", "javascript", "metro"))
                else 1 if any(x in lowered for x in ("compile", "kotlin", "cmake", "cxx", "native", "ndk"))
                else 0
            )
            short_task = task if len(task) <= 72 else task[:69] + "..."
            return (f"Executando {short_task}", None, max(current_stage, inferred))

        lowered = clean.casefold()
        if any(x in lowered for x in ("building cxx object", "configurecmake", "buildcmake", "ninja: entering")):
            return ("Compilando bibliotecas nativas C++...", None, max(current_stage, 1))
        if any(x in lowered for x in ('preparing "install', "installing ndk", "installing cmake", "installing android sdk")):
            return ("Instalando componentes nativos exigidos pelo Gradle...", None, current_stage)
        if clean.startswith("[SIMULAÇÃO]") or clean.startswith("Iniciando "):
            return (clean[:110], None, current_stage)
        if len(clean) <= 95 and " -i" not in lowered and " -d" not in lowered and not clean.startswith("at "):
            return (clean, None, current_stage)
        return (None, None, current_stage)

    def set_build_progress(self, line: str) -> None:
        caption, explicit_pct, inferred_stage = self._format_build_caption(line, self._build_stage)
        self._build_stage = max(self._build_stage, inferred_stage)
        specs: list[tuple[str, str, str]] = []
        for idx in range(5):
            if idx < self._build_stage:
                specs.append(("done", "Concluída", "OK"))
            elif idx == self._build_stage:
                specs.append(("active", "Processando...", "ATIVO"))
            else:
                specs.append(("pending", "Aguardando", "—"))
        self.compiling_view.stages_card.set_stages(specs)
        self.failure_view.stages_card.set_stages(specs)

        stage_targets = (18.0, 40.0, 64.0, 84.0, 96.0)
        target_pct = explicit_pct if explicit_pct is not None else stage_targets[self._build_stage]
        if explicit_pct is not None and self._build_stage == 0:
            self._build_percent = max(8.0, min(20.0, explicit_pct))
        else:
            self._build_percent = max(self._build_percent, target_pct)

        self.compiling_view.hero.progress.set_active_motion(True)
        self.compiling_view.hero.progress.set_progress(self._build_percent)
        self.compiling_view.hero.footer_right.setText(f"Execução em andamento · {int(round(self._build_percent))}%")
        if caption is not None:
            self.compiling_view.hero.footer_left.setText(caption)

    def set_elapsed(self, value: str) -> None:
        self.compiling_view.hero.timer_value.setText(value)

    def append_output(self, line: str) -> None:
        self.compiling_view.log_card.console.appendPlainText(line)
        self.failure_view.log_card.console.appendPlainText(line)
        self.compiling_view.log_card.open_btn.setEnabled(True)
        self.failure_view.log_card.open_btn.setEnabled(True)

    def set_summary(
        self,
        text: str,
        tone: str = "blue",
        build_result: bool = True,
        *,
        error_kind: str = "",
        short_cache_target: str = "C:\\cg",
    ) -> None:
        if build_result and tone == "green":
            self.success_view.hero.configure(
                tone="green",
                icon_name="check",
                eyebrow="BUILD FINALIZADO",
                headline="Seu APK está pronto.",
                subtitle=text,
                timer_text=self.compiling_view.hero.timer_value.text(),
                timer_caption="TEMPO TOTAL",
                progress_value=100.0,
                footer_left="Validação de artefato concluída",
                footer_right="5 de 5 etapas concluídas",
            )
            self.success_view.stages_card.set_stages([("done", "Concluída", "OK") for _ in range(5)])
            self._apply_state("success")
        elif tone in {"red", "amber"}:
            self.failure_view.hero.configure(
                tone="red",
                icon_name="warning",
                eyebrow="FALHA DETECTADA",
                headline="Não foi possível gerar o APK",
                subtitle=text,
                timer_text=self.compiling_view.hero.timer_value.text(),
                timer_caption="ATÉ A INTERRUPÇÃO",
                progress_value=52.0,
                footer_left="Consulte o trecho do erro e o log completo.",
                footer_right="Execução encerrada",
            )
            self.failure_view.set_failure_context("Execução interrompida", text)
            lowered_err = text.casefold()
            is_max_path = (error_kind == "max_path") or (
                "260" in lowered_err or "max_path" in lowered_err or "caminho de arquivo" in lowered_err
            )
            self.failure_view.set_max_path_action(is_max_path and bool(short_cache_target), short_cache_target or "C:\\cg")
            if is_max_path:
                target_label = short_cache_target or "C:\\cg"
                self.failure_view.set_recovery_steps([
                    ("01", f"Mudar cache Gradle para {target_label}", "Encurta o caminho das dependências C++/Ninja para evitar o limite de 260 caracteres."),
                    ("02", "Mova o projeto para uma pasta curta", "Ex.: C:\\dev\\meu-app, evitando subpastas na Área de Trabalho ou OneDrive."),
                    ("03", "Tente compilar novamente", "O CMake regenerará os caminhos curtos e reutilizará os arquivos já baixados."),
                ])
            elif error_kind == "oom" or "memória" in lowered_err or "pagina" in lowered_err:
                self.failure_view.set_recovery_steps([
                    ("01", "Ative o Modo econômico de memória", "Limita processos paralelos do Gradle e C++ para evitar pico de RAM."),
                    ("02", "Libere memória RAM ou arquivo de paginação", "Feche navegadores e IDEs pesados antes de recompilar módulos nativos."),
                    ("03", "Tente novamente aproveitando o cache", "O Gradle retomará as tarefas já concluídas sem refazer todo o processo."),
                ])
            else:
                self.failure_view.set_recovery_steps([
                    ("01", "Verifique espaço livre nos volumes", "Confira o volume do Android SDK e o cache de compilação."),
                    ("02", "Prefira a arquitetura ARM64", "Menos arquiteturas reduzem tempo e armazenamento necessário."),
                    ("03", "Tente novamente após revisar o log", "O Gradle reutilizará tarefas incrementais quando possível."),
                ])
            self._apply_state("failure")
        else:
            self._apply_state("setup")

    def set_artifact(self, artifact) -> None:
        if artifact is None:
            return
        arch = ", ".join(artifact.architectures) or "Não identificada"
        self.success_view.set_artifact_display(
            artifact.path.name,
            f"{self._format_bytes(artifact.size_bytes)} · application/vnd.android.package-archive",
            "Íntegro" if artifact.signature_valid else "Verificar",
            artifact.signature_valid,
            artifact.installable,
        )
        version_text = f"{artifact.version_name or '—'} ({artifact.version_code or '—'})"
        self.success_view.set_properties([
            ("Pacote", artifact.package_name or "Não identificado", ""),
            ("Versão", version_text, ""),
            ("Arquiteturas", arch, ""),
            ("Assinatura", artifact.signature_summary or "Não confirmada", ""),
            ("JavaScript", "Bundle incorporado" if artifact.javascript_bundle_present else "Não confirmado", "green" if artifact.javascript_bundle_present else ""),
        ])

    def clear_artifact(self, message: str = "Nenhum APK validado nesta sessão.") -> None:
        self.success_view.set_artifact_display("Nenhum APK", message, "Pendente", False, False)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.verify_button.setIcon(render_icon("refresh", 13, c["sub"], 1.7))
        self.new_build_button.setIcon(render_icon("refresh", 13, c["sub"], 1.7))
        self.setup_view.set_theme(theme)
        self.compiling_view.set_theme(theme)
        self.failure_view.set_theme(theme)
        self.success_view.set_theme(theme)

    def set_reduced_motion(self, reduced: bool) -> None:
        self.stack.set_reduced_motion(reduced)
        self.setup_view.banner.set_reduced_motion(reduced)
        self.compiling_view.hero.progress.set_reduced_motion(reduced)
        self.compiling_view.hero.badge.set_reduced_motion(reduced)
        self.compiling_view.stages_card.set_reduced_motion(reduced)
        self.failure_view.hero.progress.set_reduced_motion(reduced)
        self.failure_view.hero.badge.set_reduced_motion(reduced)
        self.failure_view.stages_card.set_reduced_motion(reduced)
        self.success_view.hero.progress.set_reduced_motion(reduced)
        self.success_view.hero.badge.set_reduced_motion(reduced)
        self.success_view.stages_card.set_reduced_motion(reduced)
        self.setup_view.disk_card.bar.set_reduced_motion(reduced)
        self.compiling_view.disk_card.bar.set_reduced_motion(reduced)
        self.failure_view.disk_card.bar.set_reduced_motion(reduced)

    @staticmethod
    def _format_bytes(number: int) -> str:
        value = float(number)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if value < 1024 or unit == "TB":
                return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
            value /= 1024
        return f"{value:.1f} GB"
