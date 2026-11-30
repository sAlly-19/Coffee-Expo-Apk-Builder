from __future__ import annotations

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
from coffe_expo_apk_builder.ui.icons import Icon, render_icon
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


class DashboardPage(QWidget):
    """Overview coordinator switching cleanly between the 4 reference states."""

    select_project = Signal()
    select_export = Signal()
    start_build = Signal()
    start_demo = Signal()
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
    simulated_mode_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self._theme = "dark"
        self.project_root: Path | None = None
        self.report: EnvironmentReport | None = None
        self.current_architecture = Architecture.ARM64
        self.busy = False
        self.current_state = "setup"
        self._simulated_preview = False
        self._has_real_build_state = False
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
        head.addWidget(self.verify_button, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(head)

        rail_row = QHBoxLayout()
        rail_row.setSpacing(12)

        rail_frame = QFrame()
        rail_frame.setObjectName("SegmentedRail")
        rail_layout = QHBoxLayout(rail_frame)
        rail_layout.setContentsMargins(3, 3, 3, 3)
        rail_layout.setSpacing(3)

        self.state_buttons: dict[str, QPushButton] = {}
        for key, label in (
            ("setup", "Configuração"),
            ("compiling", "Compilando"),
            ("failure", "Falha"),
            ("success", "Concluído"),
        ):
            btn = QPushButton(label)
            btn.setProperty("role", "segment")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, s=key: self.select_preview_state(s))
            rail_layout.addWidget(btn)
            self.state_buttons[key] = btn

        rail_row.addWidget(rail_frame)

        self.demo_icon = Icon("info", 13)
        self.demo_button = QPushButton("Navegue pelos estados simulados")
        self.demo_button.setProperty("role", "ghost")
        self.demo_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.demo_button.clicked.connect(self.start_demo)
        rail_row.addWidget(self.demo_icon)
        rail_row.addWidget(self.demo_button)
        rail_row.addStretch(1)
        root.addLayout(rail_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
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

        self.compiling_view.open_log.connect(self.open_log)
        self.compiling_view.download_log.connect(self.open_log)
        self.compiling_view.cancel_build.connect(self.cancel_build)

        self.failure_view.retry_build.connect(self.start_build)
        self.failure_view.review_settings.connect(lambda: self._apply_state("setup"))
        self.failure_view.open_log.connect(self.open_log)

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

    def select_preview_state(self, state: str) -> None:
        """Allow inspecting simulated states from the segmented rail when no real build is running."""
        if self.busy:
            return
        if state == "setup":
            self._simulated_preview = False
            self.simulated_mode_changed.emit(False)
            self._apply_state("setup")
            return

        self._simulated_preview = True
        self.simulated_mode_changed.emit(True)
        self._populate_simulated_preview(state)
        self._apply_state(state)

    def _populate_simulated_preview(self, state: str) -> None:
        proj_name = self.report.project_name if self.report else "Ciborgue"
        arch = self.current_architecture.value
        module = (self.report.detected_module if self.report and self.report.detected_module else "app")
        sample_log = (
            "[09:42:17] > Task :expo-modules-core:compileReleaseKotlin\n"
            "[09:42:21] > Task :app:generateReleaseResources\n"
            "[09:42:28] > Task :react-native-reanimated:buildCMakeRelWithDebInfo\n"
            "[09:42:35] > Task :app:createBundleReleaseJsAndAssets\n"
            "[09:42:39] Bundling JavaScript and assets..."
        )
        if state == "compiling":
            self.compiling_view.hero.configure(
                tone="amber",
                icon_name="terminal",
                eyebrow=f"PRÉVIA SIMULADA · {arch.upper()} · RELEASE",
                headline="Transformando código em APK...",
                subtitle=f"{proj_name} · :{module}:assembleRelease · Gradle Wrapper",
                timer_text="01:14",
                timer_caption="TEMPO DECORRIDO",
                progress_value=56.0,
                footer_left="Gerando bundle JavaScript e recursos Android",
                footer_right="Progresso ilustrativo da prévia",
                active_motion=True,
            )
            self.compiling_view.stages_card.set_stages([
                ("done", "Concluída", "8s"),
                ("done", "Concluída", "39s"),
                ("active", "Processando...", "ATIVO"),
                ("pending", "Aguardando", "—"),
                ("pending", "Aguardando", "—"),
            ])
            self.compiling_view.set_details([
                ("Projeto", proj_name, False),
                ("Arquitetura", arch, False),
                ("Variante", "release", False),
                ("Tarefa Gradle", f":{module}:assembleRelease", False),
                ("Java", "JDK 17", False),
                ("Execução", "Simulação visual", True),
            ])
            self.compiling_view.log_card.console.setPlainText(sample_log)
            self.compiling_view.disk_card.set_volumes(
                [("Volume do projeto (C:)", "42,8 GB livres", False), ("SDK Android (D:)", "81,2 GB livres", False)],
                bar_percent=66.0,
                bar_tone="green",
                note="Os valores exibidos nesta prévia são demonstrativos.",
            )
        elif state == "failure":
            self.failure_view.hero.configure(
                tone="red",
                icon_name="warning",
                eyebrow="PRÉVIA SIMULADA · FALHA DETECTADA",
                headline="Não foi possível gerar o APK",
                subtitle="O processo retornou código de saída 1. Log preservado para diagnóstico.",
                timer_text="02:38",
                timer_caption="ATÉ A INTERRUPÇÃO",
                progress_value=54.0,
                footer_left="Compilando bibliotecas nativas",
                footer_right="Execução encerrada",
            )
            self.failure_view.set_failure_context(
                "Espaço insuficiente no volume de compilação (simulação)",
                "Esta é uma simulação de um erro diagnosticável; nenhum arquivo do seu projeto foi alterado.",
            )
            self.failure_view.stages_card.set_stages([
                ("done", "Concluída", "9s"),
                ("done", "Concluída", "51s"),
                ("error", "Interrompida por erro", "ERRO"),
                ("pending", "Aguardando", "—"),
                ("pending", "Aguardando", "—"),
            ])
            self.failure_view.log_card.console.setPlainText(
                sample_log + "\n[09:44:55] FAILURE: Simulated build failure for diagnostic layout preview."
            )
            self.failure_view.disk_card.set_volumes(
                [("Disco D: — SDK Android", "0,8 GB livres", True), ("Disco C: — Projeto / Gradle", "42,8 GB livres", False)],
                bar_percent=18.0,
                bar_tone="red",
                note="Exemplo ilustrativo de volume com pouco espaço.",
            )
        elif state == "success":
            self.success_view.hero.configure(
                tone="green",
                icon_name="check",
                eyebrow="PRÉVIA SIMULADA · FINALIZADO",
                headline="Seu APK está pronto.",
                subtitle="Exemplo de compilação concluída com pacote assinado e bundle JavaScript identificado.",
                timer_text="04:26",
                timer_caption="TEMPO TOTAL",
                progress_value=100.0,
                footer_left="Validação de artefato concluída (simulação)",
                footer_right="5 de 5 etapas concluídas",
            )
            self.success_view.set_artifact_display(
                f"app-{arch}-release.apk (simulado)",
                "41.8 MB · application/vnd.android.package-archive",
                "Íntegro",
                True,
                False,
            )
            self.success_view.set_properties([
                ("Pacote", self.report.application_id if self.report and self.report.application_id else "com.ciborgue.app", ""),
                ("Versão", "1.0.0 (1)", ""),
                ("Arquiteturas", arch, ""),
                ("Assinatura", "Válida · Debug", ""),
                ("JavaScript", "Bundle incorporado", "green"),
            ])
            self.success_view.stages_card.set_stages([
                ("done", "Concluída", "8s"),
                ("done", "Concluída", "39s"),
                ("done", "Concluída", "1m 18s"),
                ("done", "Concluída", "2m 04s"),
                ("done", "Concluída", "17s"),
            ])

    def _apply_state(self, state: str) -> None:
        self.current_state = state
        index_map = {"setup": 0, "compiling": 1, "failure": 2, "success": 3}
        self.stack.setCurrentIndexAnimated(index_map[state])
        eyebrow, title, subtitle = STATE_COPY[state]
        self.context.setText(eyebrow)
        self.title.setText(title)
        self.subtitle.setText(subtitle)
        self.verify_button.setVisible(state == "setup")

        for key, btn in self.state_buttons.items():
            btn.setProperty("active", "true" if key == state else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _state(self, state: str) -> None:
        self._apply_state(state)

    def set_project(self, root: Path, name: str, expo: str, export_directory: Path) -> None:
        self.project_root = root
        self.setup_view.set_project(root, name, expo, export_directory)
        if not self.busy:
            self._simulated_preview = False
            self.simulated_mode_changed.emit(False)
            self._apply_state("setup")

    def set_export_directory(self, directory: Path) -> None:
        self.setup_view.set_export_directory(directory)

    def set_architecture(self, architecture: Architecture) -> None:
        self.current_architecture = architecture
        self.setup_view.set_architecture(architecture)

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
        if not self.busy and not self._simulated_preview:
            self._apply_state("setup")

    def set_recent_runs(self, records: list[dict]) -> None:
        self.setup_view.set_recent_runs(records)

    def set_busy(self, active: bool, simulated: bool = False) -> None:
        self.busy = active
        self.demo_button.setEnabled(not active)
        self.setup_view.banner.change_button.setEnabled(not active)
        self.setup_view.browse_btn.setEnabled(not active)
        self.setup_view.build_button.setEnabled(not active and self.project_root is not None)
        if active:
            self._has_real_build_state = True
            self._simulated_preview = simulated
            self.simulated_mode_changed.emit(simulated)
            proj_name = self.report.project_name if self.report else "Projeto Expo"
            module = (self.report.detected_module if self.report and self.report.detected_module else "app")
            self.compiling_view.hero.configure(
                tone="amber",
                icon_name="terminal",
                eyebrow="PRÉVIA DEMONSTRATIVA" if simulated else f"BUILD · {self.current_architecture.value.upper()} · RELEASE",
                headline="Simulando etapas do build..." if simulated else "Transformando código em APK...",
                subtitle=f"{proj_name} · :{module}:assembleRelease · Gradle Wrapper",
                timer_text="00:00",
                timer_caption="TEMPO DECORRIDO",
                progress_value=14.0,
                footer_left="O Gradle está trabalhando em segundo plano.",
                footer_right="Execução em andamento",
                active_motion=True,
            )
            self.compiling_view.set_details([
                ("Projeto", proj_name, False),
                ("Arquitetura", self.current_architecture.value, False),
                ("Variante", "release", False),
                ("Tarefa Gradle", f":{module}:assembleRelease", False),
                ("Pacote", (self.report.application_id if self.report else "") or "Não identificado", False),
                ("Execução", "Simulação" if simulated else "Em andamento", True),
            ])
            self._apply_state("compiling")

    def set_build_progress(self, line: str) -> None:
        text = line.casefold()
        stage = (
            4 if any(x in text for x in ("validate", "sign"))
            else 3 if any(x in text for x in ("apk", "assemble"))
            else 2 if any(x in text for x in ("bundle", "javascript", "metro"))
            else 1 if any(x in text for x in ("compile", "kotlin", "native"))
            else 0
        )
        specs: list[tuple[str, str, str]] = []
        for idx in range(5):
            if idx < stage:
                specs.append(("done", "Concluída", "OK"))
            elif idx == stage:
                specs.append(("active", "Processando...", "ATIVO"))
            else:
                specs.append(("pending", "Aguardando", "—"))
        self.compiling_view.stages_card.set_stages(specs)
        self.failure_view.stages_card.set_stages(specs)
        stage_targets = (18.0, 40.0, 64.0, 84.0, 96.0)
        self.compiling_view.hero.progress.set_active_motion(True)
        self.compiling_view.hero.progress.set_progress(stage_targets[stage])
        self.compiling_view.hero.footer_left.setText(line[:180])

    def set_elapsed(self, value: str) -> None:
        self.compiling_view.hero.timer_value.setText(value)

    def append_output(self, line: str) -> None:
        self.compiling_view.log_card.console.appendPlainText(line)
        self.failure_view.log_card.console.appendPlainText(line)
        self.compiling_view.log_card.open_btn.setEnabled(True)
        self.failure_view.log_card.open_btn.setEnabled(True)

    def set_summary(self, text: str, tone: str = "blue", build_result: bool = True) -> None:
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
            self._apply_state("failure")
        else:
            self._apply_state("setup")

    def set_artifact(self, artifact, simulated: bool = False) -> None:
        if simulated or artifact is None:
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
        self.demo_icon.set_color(c["muted"])
        self.setup_view.set_theme(theme)
        self.compiling_view.set_theme(theme)
        self.failure_view.set_theme(theme)
        self.success_view.set_theme(theme)

    def set_reduced_motion(self, reduced: bool) -> None:
        self.stack.set_reduced_motion(reduced)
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
