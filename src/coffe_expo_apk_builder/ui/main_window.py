from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QVBoxLayout, QWidget

from coffe_expo_apk_builder import __version__
from coffe_expo_apk_builder.config import PreferencesStore, StoragePaths, migrate_legacy_gradle_cache, migrate_legacy_toolchains, preferred_short_gradle_cache
from coffe_expo_apk_builder.domain.models import Architecture, EnvironmentReport
from coffe_expo_apk_builder.infrastructure.history_store import HistoryStore
from coffe_expo_apk_builder.infrastructure.logging_setup import configure_logging, log_event
from coffe_expo_apk_builder.services.project_inspector import ProjectInfo
from coffe_expo_apk_builder.ui.components import ConfirmDialog
from coffe_expo_apk_builder.ui.controllers.build_controller import BuildController
from coffe_expo_apk_builder.ui.controllers.environment_controller import EnvironmentController
from coffe_expo_apk_builder.ui.controllers.update_controller import UpdateController
from coffe_expo_apk_builder.ui.icons import render_brand_icon
from coffe_expo_apk_builder.ui.theme import stylesheet
from coffe_expo_apk_builder.ui.views.builds_page import BuildsPage
from coffe_expo_apk_builder.ui.views.dashboard import DashboardPage
from coffe_expo_apk_builder.ui.views.secondary_pages import DevicesPage, EnvironmentPage, HistoryPage, SettingsPage
from coffe_expo_apk_builder.ui.widgets.animated_stack import AnimatedStackedWidget
from coffe_expo_apk_builder.ui.widgets.file_browser import choose_directory
from coffe_expo_apk_builder.ui.widgets.toast import ToastOverlay
from coffe_expo_apk_builder.ui.widgets.window_chrome import Sidebar, TitleBar


class CoffeMainWindow(QMainWindow):
    """Frameless desktop shell hosting the 6-item sidebar, integrated topbar, stacked views, and toast overlay."""

    _RESIZE_MARGIN = 6

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Coffee Expo Apk Builder")
        self.setWindowIcon(render_brand_icon())
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setMinimumSize(1080, 700)
        self.resize(1440, 900)

        self.storage = StoragePaths.resolve()
        self.storage.ensure()
        self.preferences_store = PreferencesStore(self.storage.preferences)
        self.preferences = self.preferences_store.load()
        migrate_legacy_toolchains(self.storage, self.preferences, self.preferences_store)
        migrate_legacy_gradle_cache(self.storage, self.preferences)
        self.export_directory = Path(self.preferences.export_directory) if self.preferences.export_directory else self.storage.apk_exports
        self.history = HistoryStore(self.storage.database)
        self.logger = configure_logging(self.storage.logs)

        self.project_root: Path | None = None
        self.project_info: ProjectInfo | None = None
        self.report: EnvironmentReport | None = None
        self.last_artifact = None
        self.last_log_path: Path | None = None
        self.current_page = "overview"
        self.close_after_stop = False
        self.pending_retry: dict | None = None

        self.build_controller = BuildController(self)
        self.env_controller = EnvironmentController(self)
        self.update_controller = UpdateController(self)

        self._build_shell()
        self._connect_actions()
        self.apply_theme(self.preferences.theme)
        self.dashboard.set_architecture(Architecture(self.preferences.architecture))
        self.dashboard.set_low_memory(self.preferences.memory_mode == "low")
        reduced = bool(self.preferences.reduced_motion)
        self.sidebar.set_reduced_motion(reduced)
        self.pages.set_reduced_motion(reduced)
        self.dashboard.set_reduced_motion(reduced)
        self.settings_page.set_values(
            self.preferences,
            self.export_directory,
            self.effective_gradle_cache_dir(),
            self.effective_toolchains_dir(),
        )

        records = self.history.list_runs()
        self.dashboard.set_recent_runs(records)
        self.sidebar.set_history_count(len(records))
        self.navigate("overview")
        QApplication.instance().installEventFilter(self)
        QTimer.singleShot(1500, self._schedule_startup_update_check)
        log_event(self.logger, logging.INFO, "application.started", operation="startup", status="ready", version=__version__)

    def _build_shell(self) -> None:
        root = QWidget()
        root.setObjectName("AppRoot")
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        self.sidebar = Sidebar(__version__)
        shell.addWidget(self.sidebar)

        self.workspace_holder = QWidget()
        ws_layout = QVBoxLayout(self.workspace_holder)
        ws_layout.setContentsMargins(0, 0, 0, 0)
        ws_layout.setSpacing(0)

        self.titlebar = TitleBar()
        ws_layout.addWidget(self.titlebar)

        self.dashboard = DashboardPage()
        self.environment_page = EnvironmentPage()
        self.builds_page = BuildsPage()
        self.history_page = HistoryPage()
        self.devices_page = DevicesPage()
        self.settings_page = SettingsPage()

        self.pages = AnimatedStackedWidget()
        for page in (
            self.dashboard,
            self.environment_page,
            self.builds_page,
            self.history_page,
            self.devices_page,
            self.settings_page,
        ):
            self.pages.addWidget(page)
        ws_layout.addWidget(self.pages, 1)

        shell.addWidget(self.workspace_holder, 1)
        self.setCentralWidget(root)

        self.toast = ToastOverlay(self.workspace_holder)

    def _connect_actions(self) -> None:
        self.sidebar.nav_selected.connect(self.navigate)
        self.titlebar.toggle_theme.connect(self.toggle_theme)
        self.titlebar.minimize_requested.connect(self.showMinimized)
        self.titlebar.maximize_requested.connect(self._toggle_maximize)
        self.titlebar.close_requested.connect(self.close)

        self.dashboard.select_project.connect(self.env_controller.select_project)
        self.dashboard.select_export.connect(self.select_export_directory)
        self.dashboard.start_build.connect(self.build_controller.start_build)
        self.dashboard.cancel_build.connect(self.build_controller.cancel_active)
        self.dashboard.prepare_dependencies.connect(self.build_controller.prepare_dependencies)
        self.dashboard.prepare_android.connect(self.env_controller.prepare_android_packages)
        self.dashboard.prebuild_android.connect(self.build_controller.prebuild_android)
        self.dashboard.show_environment.connect(lambda: self.navigate("environment"))
        self.dashboard.show_history.connect(lambda: self.navigate("history"))
        self.dashboard.export_apk.connect(self.env_controller.export_last_apk)
        self.dashboard.open_artifact.connect(self.env_controller.open_artifact_folder)
        self.dashboard.copy_artifact.connect(self.env_controller.copy_artifact_path)
        self.dashboard.install_apk.connect(lambda: self.navigate("devices"))
        self.dashboard.open_log.connect(self.env_controller.open_current_log)
        self.dashboard.setup_toolchain.connect(lambda: self.env_controller.open_toolchain_setup(auto_triggered=False))
        self.dashboard.low_memory_toggled.connect(lambda active: self.set_memory_mode("low" if active else "auto"))
        self.dashboard.switch_cache_and_retry.connect(lambda: self.switch_gradle_cache_to_short_root(retry_build=True))

        self.builds_page.start_build.connect(self.build_controller.start_build)
        self.builds_page.cancel_build.connect(self.build_controller.cancel_active)
        self.builds_page.open_log.connect(self.env_controller.open_current_log)

        self.environment_page.select_jdk.connect(self.select_jdk)
        self.environment_page.select_sdk.connect(self.select_sdk)
        self.environment_page.install_sdk.connect(self.env_controller.prepare_android_packages)
        self.environment_page.setup_toolchain.connect(lambda: self.env_controller.open_toolchain_setup(auto_triggered=False))
        self.environment_page.prepare_dependencies.connect(self.build_controller.prepare_dependencies)
        self.environment_page.prebuild.connect(self.build_controller.prebuild_android)
        self.environment_page.generate_report.connect(self.env_controller.generate_diagnostic_report)
        self.environment_page.refresh.connect(self.env_controller.refresh_diagnosis)
        self.environment_page.use_short_cache.connect(lambda: self.switch_gradle_cache_to_short_root(retry_build=False))
        self.environment_page.open_long_paths_guide.connect(self.env_controller.open_long_paths_guide)

        self.history_page.retry.connect(self.build_controller.retry_run)
        self.history_page.open_log.connect(self.env_controller.open_log_path)
        self.history_page.open_artifact.connect(self.env_controller.open_file_parent)

        self.devices_page.refresh_devices.connect(self.env_controller.refresh_devices)
        self.devices_page.install.connect(self.env_controller.install_to_device)
        self.devices_page.choose_apk.connect(self.env_controller.choose_apk)
        self.devices_page.open_app.connect(self.env_controller.open_app_on_device)

        self.settings_page.select_jdk.connect(self.select_jdk)
        self.settings_page.select_sdk.connect(self.select_sdk)
        self.settings_page.select_export.connect(self.select_export_directory)
        self.settings_page.select_toolchains.connect(self.select_toolchains_directory)
        self.settings_page.select_gradle_cache.connect(self.select_gradle_cache_directory)
        self.settings_page.save_preferences.connect(self.save_preferences)
        self.settings_page.memory_mode_changed.connect(self.set_memory_mode)
        self.settings_page.auto_update_toggled.connect(self.set_auto_check_updates)
        self.settings_page.check_updates.connect(lambda: self.update_controller.check_for_updates(silent=False))
        self.settings_page.open_update.connect(self.update_controller.open_latest_dialog)
        self.settings_page.clear_managed_cache.connect(self.clear_managed_cache)
        self.settings_page.generate_report.connect(self.env_controller.generate_diagnostic_report)

    def navigate(self, destination: str) -> None:
        indexes = {
            "overview": (0, "Compilação Android"),
            "environment": (1, "Ambiente"),
            "builds": (2, "Compilações"),
            "history": (3, "Histórico"),
            "devices": (4, "Dispositivos"),
            "settings": (5, "Configurações"),
        }
        if destination not in indexes:
            return
        idx, breadcrumb = indexes[destination]
        self.current_page = destination
        self.pages.setCurrentIndexAnimated(idx)
        self.sidebar.set_active(destination)
        self.titlebar.set_breadcrumb(breadcrumb)
        log_event(self.logger, logging.INFO, "navigation.changed", operation="navigate", status="ok", page=destination)

        if destination == "history":
            records = self.history.list_runs()
            self.history_page.set_records(records)
            self.dashboard.set_recent_runs(records)
            self.sidebar.set_history_count(len(records))
        elif destination == "devices":
            self.devices_page.set_artifact(self.last_artifact)
            self.env_controller.refresh_devices()
        elif destination == "environment" and self.project_root:
            self.env_controller.refresh_diagnosis()

    def effective_toolchains_dir(self) -> Path:
        return Path(self.preferences.toolchains_directory) if self.preferences.toolchains_directory else self.storage.toolchains_dir

    def effective_gradle_cache_dir(self) -> Path:
        return Path(self.preferences.gradle_cache_directory) if self.preferences.gradle_cache_directory else self.storage.gradle_cache

    def select_jdk(self) -> None:
        initial = Path(self.preferences.java_home) if self.preferences.java_home else Path("C:/Program Files")
        path = self._choose_directory("Selecionar pasta raiz do JDK", initial)
        if path:
            self.preferences.java_home = str(path)
            self.preferences_store.save(self.preferences)
            self.settings_page.set_values(self.preferences, self.export_directory, self.effective_gradle_cache_dir(), self.effective_toolchains_dir())
            self.env_controller.refresh_diagnosis()

    def select_sdk(self) -> None:
        default = Path(self.preferences.android_sdk) if self.preferences.android_sdk else Path(os.environ.get("LOCALAPPDATA", "C:/Users/Public")) / "Android" / "Sdk"
        path = self._choose_directory("Selecionar pasta raiz do Android SDK", default)
        if path:
            self.preferences.android_sdk = str(path)
            self.preferences_store.save(self.preferences)
            self.settings_page.set_values(self.preferences, self.export_directory, self.effective_gradle_cache_dir(), self.effective_toolchains_dir())
            self.env_controller.refresh_diagnosis()

    def select_export_directory(self) -> None:
        path = self._choose_directory("Selecionar pasta de exportação de APKs", self.export_directory)
        if path:
            self.export_directory = path
            self.preferences.export_directory = str(path)
            self.preferences_store.save(self.preferences)
            self.dashboard.set_export_directory(path)
            self.settings_page.set_values(self.preferences, path, self.effective_gradle_cache_dir(), self.effective_toolchains_dir())

    def select_toolchains_directory(self) -> None:
        path = self._choose_directory("Selecionar pasta de ferramentas gerenciadas", self.effective_toolchains_dir())
        if path:
            self.preferences.toolchains_directory = "" if path == self.storage.toolchains_dir else str(path)
            self.preferences_store.save(self.preferences)
            self.settings_page.set_values(self.preferences, self.export_directory, self.effective_gradle_cache_dir(), self.effective_toolchains_dir())
            if self.project_root:
                self.env_controller.refresh_diagnosis()

    def select_gradle_cache_directory(self) -> None:
        path = self._choose_directory("Selecionar pasta do cache Gradle", self.effective_gradle_cache_dir())
        if path:
            self.preferences.gradle_cache_directory = "" if path == self.storage.gradle_cache else str(path)
            self.preferences_store.save(self.preferences)
            self.settings_page.set_values(self.preferences, self.export_directory, self.effective_gradle_cache_dir(), self.effective_toolchains_dir())
            if self.project_root:
                self.env_controller.refresh_diagnosis()

    def switch_gradle_cache_to_short_root(self, *, retry_build: bool = False) -> bool:
        """Switch GRADLE_USER_HOME to C:\\cg (or <ProjectDrive>:\\cg) and optionally retry the build."""
        worker = self.build_controller.active_worker
        if worker is not None and worker.isRunning():
            self.notify("Aguarde a operação atual terminar antes de alterar o cache Gradle.", "amber")
            return False
        target = preferred_short_gradle_cache(self.project_root)
        if target is None:
            self.notify(
                "Não há permissão de escrita na raiz do disco (ex.: C:\\cg). Selecione uma pasta curta em Configurações.",
                "red",
            )
            return False
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            self.notify(f"Não foi possível preparar {target}: {error}", "red")
            return False
        self.preferences.gradle_cache_directory = "" if target == self.storage.gradle_cache else str(target)
        self.preferences_store.save(self.preferences)
        self.settings_page.set_values(
            self.preferences,
            self.export_directory,
            self.effective_gradle_cache_dir(),
            self.effective_toolchains_dir(),
        )
        log_event(
            self.logger,
            logging.INFO,
            "preferences.gradle_cache_shortened",
            operation="gradle_cache",
            status="saved",
            retry_build=retry_build,
        )
        self.notify(f"Cache Gradle alterado para {target}.", "green")
        if retry_build and self.project_root:
            self.build_controller.start_build()
        elif self.project_root:
            self.env_controller.refresh_diagnosis()
        return True

    def _choose_directory(self, title: str, initial: Path) -> Path | None:
        return choose_directory(self, title, initial, theme=self.preferences.theme)

    def save_preferences(self, java: str, sdk: str, export: str, theme: str, architecture: str, reduced_motion: bool) -> None:
        self.preferences.java_home = "" if java == "detectar automaticamente" else java
        self.preferences.android_sdk = "" if sdk == "detectar automaticamente" else sdk
        self.preferences.export_directory = "" if export == str(self.storage.apk_exports) else export
        self.preferences.theme = theme
        self.preferences.architecture = architecture
        self.preferences.reduced_motion = reduced_motion
        self.export_directory = Path(export) if self.preferences.export_directory else self.storage.apk_exports
        self.preferences_store.save(self.preferences)

        self.dashboard.set_export_directory(self.export_directory)
        self.dashboard.set_architecture(Architecture(architecture))
        self.sidebar.set_reduced_motion(reduced_motion)
        self.pages.set_reduced_motion(reduced_motion)
        self.dashboard.set_reduced_motion(reduced_motion)
        self.settings_page.set_values(
            self.preferences,
            self.export_directory,
            self.effective_gradle_cache_dir(),
            self.effective_toolchains_dir(),
        )
        self.apply_theme(theme)
        log_event(self.logger, logging.INFO, "preferences.saved", operation="save_preferences", status="success", theme=theme, architecture=architecture)
        self.notify("Preferências salvas localmente.", "green")
        if self.project_root:
            self.env_controller.refresh_diagnosis()

    def set_memory_mode(self, mode: str) -> None:
        normalized = mode if mode in {"auto", "low", "standard"} else "auto"
        self.preferences.memory_mode = normalized
        self.preferences_store.save(self.preferences)
        self.dashboard.set_low_memory(normalized == "low")
        self.settings_page.set_values(
            self.preferences,
            self.export_directory,
            self.effective_gradle_cache_dir(),
            self.effective_toolchains_dir(),
        )
        log_event(self.logger, logging.INFO, "preferences.memory_mode_changed", operation="memory_mode", status="ok", memory_mode=normalized)

    def set_auto_check_updates(self, enabled: bool) -> None:
        self.preferences.auto_check_updates = bool(enabled)
        self.preferences_store.save(self.preferences)
        log_event(
            self.logger,
            logging.INFO,
            "preferences.auto_update_changed",
            operation="auto_update",
            status="ok",
            enabled=bool(enabled),
        )

    def _schedule_startup_update_check(self) -> None:
        if not self.preferences.auto_check_updates:
            return
        if self.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen):
            return
        self.update_controller.check_for_updates(silent=True)

    def apply_theme(self, theme: str) -> None:
        resolved = "light" if theme == "light" else "dark"
        self.preferences.theme = resolved
        self.setStyleSheet(stylesheet(resolved))
        self.sidebar.set_theme(resolved)
        self.titlebar.set_theme(resolved)
        self.toast.set_theme(resolved)
        self.dashboard.set_theme(resolved)
        self.environment_page.set_theme(resolved)
        self.builds_page.set_theme(resolved)
        self.history_page.set_theme(resolved)
        self.devices_page.set_theme(resolved)
        self.settings_page.set_theme(resolved)

    def toggle_theme(self) -> None:
        theme = "light" if self.preferences.theme == "dark" else "dark"
        self.apply_theme(theme)
        self.preferences_store.save(self.preferences)
        self.settings_page.set_values(
            self.preferences,
            self.export_directory,
            self.effective_gradle_cache_dir(),
            self.effective_toolchains_dir(),
        )
        log_event(self.logger, logging.INFO, "interaction.theme_changed", operation="toggle_theme", status="ok", theme=theme)

    def clear_managed_cache(self) -> None:
        if self.build_controller.active_worker:
            self.notify("Aguarde a operação atual antes de limpar o cache.", "amber")
            return
        cache_dir = self.effective_gradle_cache_dir()
        message = (
            f"Serão removidos somente os arquivos dentro do cache Gradle dedicado ao app:\n\n{cache_dir}\n\n"
            "Downloads e tarefas incrementais poderão ser refeitos no próximo build. Nenhum cache compartilhado será tocado."
        )
        if ConfirmDialog("Limpar cache Gradle do aplicativo", message, "Limpar cache", self).exec() != ConfirmDialog.DialogCode.Accepted:
            return
        try:
            if cache_dir.exists():
                shutil.rmtree(cache_dir)
            cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            self.notify(f"Não foi possível limpar o cache: {error}", "red")
            return
        log_event(self.logger, logging.WARNING, "cache.cleared", operation="clear_cache", status="success", scope="app-managed-gradle")
        self.notify("Cache Gradle gerenciado pelo app foi limpo.", "green")

    def notify(self, message: str, tone: str = "blue") -> None:
        self.toast.show_message(message, tone)

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
        self.titlebar.set_maximized(self.isMaximized())

    def _edges_at(self, global_pos) -> Qt.Edge:
        if self.isMaximized():
            return Qt.Edge(0)
        local = self.mapFromGlobal(global_pos)
        m = self._RESIZE_MARGIN
        edges = Qt.Edge(0)
        if local.x() <= m:
            edges |= Qt.Edge.LeftEdge
        elif local.x() >= self.width() - m:
            edges |= Qt.Edge.RightEdge
        if local.y() <= m:
            edges |= Qt.Edge.TopEdge
        elif local.y() >= self.height() - m:
            edges |= Qt.Edge.BottomEdge
        return edges

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt override
        if isinstance(event, QMouseEvent) and self.isVisible():
            if event.type() == QEvent.Type.MouseMove and not (event.buttons() & Qt.MouseButton.LeftButton):
                edges = self._edges_at(event.globalPosition().toPoint())
                if edges in (Qt.Edge.LeftEdge | Qt.Edge.TopEdge, Qt.Edge.RightEdge | Qt.Edge.BottomEdge):
                    self.setCursor(Qt.CursorShape.SizeFDiagCursor)
                elif edges in (Qt.Edge.RightEdge | Qt.Edge.TopEdge, Qt.Edge.LeftEdge | Qt.Edge.BottomEdge):
                    self.setCursor(Qt.CursorShape.SizeBDiagCursor)
                elif edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge):
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                elif edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge):
                    self.setCursor(Qt.CursorShape.SizeVerCursor)
                else:
                    self.unsetCursor()
            elif event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                edges = self._edges_at(event.globalPosition().toPoint())
                if edges and self.windowHandle() is not None:
                    if self.windowHandle().startSystemResize(edges):
                        return True
        return super().eventFilter(watched, event)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self.toast.reposition()

    def finish_close_if_requested(self) -> None:
        if self.close_after_stop and not self.build_controller.active_worker:
            self.close_after_stop = False
            self.close()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self.build_controller.active_worker:
            dialog = ConfirmDialog(
                "Operação em andamento",
                "Cancelar somente o processo iniciado pelo aplicativo e fechar depois que ele terminar?",
                "Cancelar e fechar",
                self,
            )
            if dialog.exec() == ConfirmDialog.DialogCode.Accepted:
                self.close_after_stop = True
                self.build_controller.cancel_active()
            event.ignore()
            return
        log_event(self.logger, logging.INFO, "application.closed", operation="shutdown", status="closed")
        event.accept()
