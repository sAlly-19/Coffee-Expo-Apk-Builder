from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from PySide6.QtCore import QEventLoop, QTimer, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QWidget

from coffe_expo_apk_builder.config import (
    PreferencesStore,
    StoragePaths,
    UserPreferences,
    migrate_legacy_gradle_cache,
    migrate_legacy_toolchains,
    preferred_short_gradle_cache,
    resolve_build_parallelism,
    resolve_default_gradle_cache,
)
from coffe_expo_apk_builder.domain.models import CheckStatus, EnvironmentReport, ToolCheck
from coffe_expo_apk_builder.infrastructure.diagnostic_report import export_diagnostic_report
from coffe_expo_apk_builder.infrastructure.logging_setup import configure_logging, log_event, sanitize, strip_ansi
from coffe_expo_apk_builder.infrastructure.processes import command_for
from coffe_expo_apk_builder.services.build_service import BuildWorker
from coffe_expo_apk_builder.services.environment_service import (
    WINDOWS_LONG_PATHS_POWERSHELL_CMD,
    WINDOWS_LONG_PATHS_REG_CMD,
    diagnose,
)
from coffe_expo_apk_builder.services.project_inspector import inspect_project
from coffe_expo_apk_builder.services.toolchain_provisioner import (
    ToolchainProvisionWorker,
    build_provision_plan,
    normalize_cmdline_tools_dir,
    parse_cmdline_tools_xml,
    safe_extract_zip,
    verify_checksum,
)
from coffe_expo_apk_builder.ui.components import ThemedCheckBox, ThinProgressBar
from coffe_expo_apk_builder.ui.main_window import CoffeMainWindow
from coffe_expo_apk_builder.ui.views.dashboard import DashboardPage
from coffe_expo_apk_builder.ui.views.secondary_pages import EnvironmentPage
from coffe_expo_apk_builder.ui.widgets.animated_stack import AnimatedStackedWidget
from coffe_expo_apk_builder.ui.widgets.file_browser import FileBrowserDialog
from coffe_expo_apk_builder.ui.widgets.long_paths_dialog import LongPathsDialog
from coffe_expo_apk_builder.ui.widgets.toolchain_setup_dialog import ToolchainSetupDialog


EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")


class CafeStandardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "windows")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self._orig_resolve = StoragePaths.resolve
        tmp = self.tmp_path
        StoragePaths.resolve = classmethod(
            lambda cls_: cls_(
                tmp,
                tmp / "logs",
                tmp / "APKs",
                tmp / "gradle-cache",
                tmp / "history.sqlite3",
                tmp / "preferences.json",
            )
        )

    def tearDown(self) -> None:
        logger = logging.getLogger("coffe_expo_apk_builder")
        for handler in list(logger.handlers):
            handler.flush()
            handler.close()
        logger.handlers.clear()
        StoragePaths.resolve = self._orig_resolve
        self._tmp.cleanup()

    def test_structured_logging_and_sanitization(self) -> None:
        log_dir = self.tmp_path / "logs"
        logger = configure_logging(log_dir)
        log_event(
            logger,
            logging.INFO,
            r"Opening C:\Users\alisson.santos\project token=supersecret123",
            operation="test_op",
            status="ok",
            duration_ms=12.4,
            correlation_id="cid-001",
        )
        for handler in logger.handlers:
            handler.flush()
            handler.close()
        logger.handlers.clear()

        payload = json.loads((log_dir / "application.jsonl").read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(payload["operation"], "test_op")
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["correlation_id"], "cid-001")
        self.assertEqual(payload["duration_ms"], 12.4)
        self.assertNotIn("supersecret123", payload["event"])
        self.assertNotIn("alisson.santos", payload["event"])
        self.assertIn("[usuario]", payload["event"])
        self.assertIn("[redigido]", payload["event"])

    def test_diagnostic_report_sanitized_json_and_txt(self) -> None:
        log_dir = self.tmp_path / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / "application.jsonl").write_text(
            json.dumps({
                "timestamp": "2026-11-30T15:00:00Z",
                "level": "ERROR",
                "module": "build",
                "event": r"Failed at C:\Users\alisson.santos\app password=secret_pw",
                "correlation_id": "abc123",
            }) + "\n",
            encoding="utf-8",
        )
        out_json = self.tmp_path / "diag.json"
        json_path, txt_path = export_diagnostic_report(
            out_json,
            project_name="Ciborgue",
            report=None,
            recent_runs=[],
            log_directory=log_dir,
            preferences_summary={"theme": "dark", "architecture": "arm64-v8a", "reduced_motion": False},
        )
        self.assertTrue(json_path.is_file())
        self.assertTrue(txt_path.is_file())
        raw_json = json_path.read_text(encoding="utf-8")
        raw_txt = txt_path.read_text(encoding="utf-8")
        self.assertNotIn("secret_pw", raw_json)
        self.assertNotIn("alisson.santos", raw_json)
        self.assertNotIn("secret_pw", raw_txt)
        self.assertNotIn("alisson.santos", raw_txt)
        self.assertIn("Café - Sistemas & Softwares", raw_json)

    def test_dashboard_states_report_and_themes(self) -> None:
        win = CoffeMainWindow()
        win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        win.resize(1440, 900)
        win.show()
        self.app.processEvents()

        # Regression test: EnvironmentReport uses detected_module (previously threw AttributeError on android_module)
        report = EnvironmentReport(
            project_root=self.tmp_path,
            project_name="Ciborgue",
            expo_version="57",
            package_manager="npm",
            checks=(
                ToolCheck("node", "Node.js", CheckStatus.READY, "v22.14.0", "PATH", "PATH", "Detectado no PATH", True),
                ToolCheck("jdk", "JDK", CheckStatus.READY, "17.0.12", "JAVA_HOME", "JAVA_HOME", "JAVA_HOME", True),
                ToolCheck("sdk", "Android SDK", CheckStatus.READY, "API 36", r"C:\Android\Sdk", "ANDROID_HOME", "Build Tools 36.0.0", True),
                ToolCheck("gradle", "Gradle Wrapper", CheckStatus.READY, "8.13", "android/gradlew.bat", "Projeto", "gradlew.bat", True),
                ToolCheck("adb", "Dispositivo / ADB", CheckStatus.OPTIONAL, "", "", "", "Opcional", False),
            ),
            disk_free={"C:": int(42.8 * 1024**3)},
            blockers=(),
            detected_module="app",
            application_id="com.ciborgue.app",
            signing_summary="chave de debug",
        )
        win.dashboard.set_project(self.tmp_path, "Ciborgue", "57", self.tmp_path)
        win.dashboard.set_report(report)
        self.app.processEvents()

        self.assertEqual(win.dashboard.current_state, "setup")
        self.assertEqual(win.dashboard.title.text(), "Seu próximo APK, sem complicação.")
        self.assertTrue(win.dashboard.setup_view.isVisible())
        self.assertFalse(win.dashboard.setup_view.banner.isHidden())

        # Simulated controls must be completely removed in v1.0.0
        self.assertFalse(hasattr(win.dashboard, "demo_button"))
        self.assertFalse(hasattr(win.dashboard, "state_buttons"))
        self.assertFalse(hasattr(win.dashboard, "select_preview_state"))
        self.assertFalse(hasattr(win.builds_page, "demo_btn"))

        for state in ("compiling", "failure", "success", "setup"):
            win.dashboard._apply_state(state)
            self.app.processEvents()
            self.assertEqual(win.dashboard.current_state, state)
            self.assertEqual(win.dashboard.setup_view.isVisible(), state == "setup")
            self.assertEqual(win.dashboard.new_build_button.isVisible(), state == "success")

        win.dashboard._apply_state("success")
        self.app.processEvents()
        win.dashboard.new_build_button.click()
        self.app.processEvents()
        self.assertEqual(win.dashboard.current_state, "setup")

        win.apply_theme("light")
        self.app.processEvents()
        self.assertEqual(win.preferences.theme, "light")
        win.apply_theme("dark")
        self.app.processEvents()
        win.close()

    def test_no_emojis_or_native_dialogs_in_source(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        src_root = repo_root / "src" / "coffe_expo_apk_builder"
        for py_file in src_root.rglob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            self.assertFalse(EMOJI_RE.search(content), f"Emoji found in {py_file}")
            self.assertNotIn("QMessageBox", content, f"Native QMessageBox found in {py_file}")
            self.assertNotIn("QFileDialog", content, f"Generic QFileDialog found in {py_file}")
            self.assertNotIn("QInputDialog", content, f"Generic QInputDialog found in {py_file}")
            self.assertNotIn("window.alert", content)
            self.assertNotIn("window.confirm", content)
            self.assertNotIn("window.prompt", content)
        for doc_or_pkg in (
            list((repo_root / "packaging").glob("*.py"))
            + list((repo_root / "packaging").glob("*.iss"))
            + [repo_root / "README.md", repo_root / "CHANGELOG.md"]
        ):
            self.assertFalse(EMOJI_RE.search(doc_or_pkg.read_text(encoding="utf-8")), f"Emoji found in {doc_or_pkg}")

    def test_file_browser_expo_badge_hidden_filter_and_save(self) -> None:
        workspace = self.tmp_path / "projects"
        workspace.mkdir()
        expo_dir = workspace / "ciborgue-app"
        expo_dir.mkdir()
        (expo_dir / "package.json").write_text('{"name":"ciborgue","dependencies":{"expo":"~57.0.33"}}', encoding="utf-8")
        plain_dir = workspace / "docs"
        plain_dir.mkdir()
        hidden_dir = workspace / ".cache"
        hidden_dir.mkdir()

        dlg = FileBrowserDialog("Selecionar projeto", mode="directory", initial_dir=workspace, theme="dark")
        dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dlg.show()
        self.app.processEvents()

        names_default = [e.name for e in dlg._visible_entries]
        self.assertIn("ciborgue-app", names_default)
        self.assertIn("docs", names_default)
        self.assertNotIn(".cache", names_default)
        expo_entry = next(e for e in dlg._visible_entries if e.name == "ciborgue-app")
        self.assertTrue(expo_entry.is_expo)

        dlg.hidden_btn.setChecked(True)
        self.app.processEvents()
        self.assertIn(".cache", [e.name for e in dlg._visible_entries])

        dlg.search_input.setText("cib")
        self.app.processEvents()
        self.assertEqual([e.name for e in dlg._visible_entries], ["ciborgue-app"])
        dlg.set_theme("light")
        dlg.close()

        save_dlg = FileBrowserDialog(
            "Salvar relatório",
            mode="save_file",
            initial_dir=workspace,
            extensions=(".json",),
            default_filename="diag",
            theme="dark",
        )
        save_dlg._confirm_selection()
        self.assertEqual(save_dlg.selected_path(), workspace.resolve() / "diag.json")
        save_dlg.close()

    def test_animated_stack_and_progress_bar_motion(self) -> None:
        stack = AnimatedStackedWidget(duration_ms=40)
        stack.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        p1, p2 = QLabel("A"), QLabel("B")
        stack.addWidget(p1)
        stack.addWidget(p2)
        stack.show()
        self.app.processEvents()

        stack.setCurrentIndexAnimated(1)
        self.app.processEvents()
        stack.set_reduced_motion(True)
        self.assertIsNone(p2.graphicsEffect())
        stack.setCurrentIndexAnimated(0)
        self.assertEqual(stack.currentIndex(), 0)
        stack.close()

        bar = ThinProgressBar()
        bar.set_active_motion(True)
        bar.set_progress(64.0)
        bar.set_reduced_motion(True)
        self.assertEqual(bar._display_value, 64.0)

    def test_expo_gradle_inspection_and_provisioner_security(self) -> None:
        proj = self.tmp_path / "expo_proj"
        (proj / "android" / "app").mkdir(parents=True)
        (proj / "package.json").write_text('{"name":"demo","dependencies":{"expo":"~57.0.33"}}', encoding="utf-8")
        (proj / "android" / "settings.gradle").write_text("include ':app'\n", encoding="utf-8")
        (proj / "android" / "gradle.properties").write_text(
            "android.compileSdkVersion=36\nandroid.buildToolsVersion=36.0.0\nandroid.ndkVersion=27.1.12297006\n",
            encoding="utf-8",
        )
        (proj / "android" / "build.gradle").write_text(
            "ext { compileSdkVersion = Integer.parseInt(findProperty('android.compileSdkVersion') ?: '35') }\n",
            encoding="utf-8",
        )
        (proj / "android" / "app" / "build.gradle").write_text(
            'android { namespace "com.demo.app"\nbuildTypes { release { signingConfig signingConfigs.debug } } }\n',
            encoding="utf-8",
        )
        info = inspect_project(proj)
        self.assertEqual(info.compile_sdk, "36")
        self.assertEqual(info.build_tools, "36.0.0")
        self.assertEqual(info.ndk_version, "27.1.12297006")

        xml = b"""<sdk-repository>
          <remotePackage path="cmdline-tools;latest">
            <revision><major>16</major><minor>0</minor></revision>
            <archives><archive><complete><size>1024</size><checksum type="sha1">0123456789abcdef0123456789abcdef01234567</checksum><url>commandlinetools-win-11076708_latest.zip</url></complete><host-os>windows</host-os></archive></archives>
          </remotePackage>
        </sdk-repository>"""
        url, sha, algo, size = parse_cmdline_tools_xml(xml)
        self.assertEqual(url, "https://dl.google.com/android/repository/commandlinetools-win-11076708_latest.zip")
        self.assertEqual(algo, "sha1")
        self.assertEqual(size, 1024)
        self.assertTrue(sha.startswith("0123"))

        sample_zip = self.tmp_path / "sample.zip"
        with zipfile.ZipFile(sample_zip, "w") as zf:
            zf.writestr("cmdline-tools/bin/sdkmanager.bat", "@echo off\n")
        expected_sha256 = hashlib.sha256(sample_zip.read_bytes()).hexdigest()
        verify_checksum(sample_zip, expected_sha256, "sha256")
        with self.assertRaises(ValueError):
            verify_checksum(sample_zip, "0" * 64, "sha256")

        extract_dir = self.tmp_path / "ext"
        safe_extract_zip(sample_zip, extract_dir)
        bat = normalize_cmdline_tools_dir(extract_dir, self.tmp_path / "android-sdk")
        self.assertTrue(bat.is_file())

        evil_zip = self.tmp_path / "evil.zip"
        with zipfile.ZipFile(evil_zip, "w") as zf:
            zf.writestr("../escape.txt", "boom")
        with self.assertRaises(ValueError):
            safe_extract_zip(evil_zip, self.tmp_path / "safe_target")

    def test_toolchain_setup_dialog_and_action_labels(self) -> None:
        report = EnvironmentReport(
            project_root=self.tmp_path,
            project_name="Ciborgue",
            expo_version="57.0.33",
            package_manager="npm",
            checks=(
                ToolCheck("jdk", "JDK 17 ou superior", CheckStatus.INCOMPATIBLE, "1.8.0_461", "", "PATH", "Incompatível", True, "select:jdk"),
                ToolCheck("sdk", "Android SDK", CheckStatus.MISSING, "", "", "", "Selecione ou baixe", True, "select:sdk"),
                ToolCheck("platform", "Plataforma Android", CheckStatus.ACTION, "android-36", "", "", "Aguardando SDK", True, "select:sdk"),
                ToolCheck("build-tools", "Android Build Tools", CheckStatus.ACTION, "36.0.0", "", "", "Aguardando SDK", True, "select:sdk"),
                ToolCheck("adb", "ADB / dispositivo", CheckStatus.OPTIONAL, "", "", "", "Opcional", False),
            ),
            disk_free={"C:": int(50 * 1024**3)},
            compile_sdk="36",
            build_tools="36.0.0",
        )
        plan = build_provision_plan(report, self.tmp_path / "toolchains")
        self.assertTrue(plan.has_work)
        self.assertTrue(plan.need_jdk)
        self.assertTrue(plan.need_cmdline_tools)
        self.assertIn("platforms;android-36", plan.sdk_packages)
        self.assertIn("build-tools;36.0.0", plan.sdk_packages)

        from types import SimpleNamespace
        from unittest import mock

        logger = configure_logging(self.tmp_path / "logs")
        with mock.patch(
            "coffe_expo_apk_builder.ui.widgets.toolchain_setup_dialog.shutil.disk_usage",
            return_value=SimpleNamespace(free=50 * 1024**3, total=100 * 1024**3, used=50 * 1024**3),
        ):
            dlg = ToolchainSetupDialog(plan, logger, theme="dark", reduced_motion=True)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dlg.resize(660, 560)
        dlg.show()
        self.app.processEvents()
        self.assertEqual(len(dlg._review_row_widgets), 5)
        for i in range(len(dlg._review_row_widgets) - 1):
            self.assertLess(dlg._review_row_widgets[i].geometry().bottom(), dlg._review_row_widgets[i + 1].geometry().top())

        self.assertIsInstance(dlg.license_check, ThemedCheckBox)
        self.assertFalse(dlg.start_btn.isEnabled())
        dlg.license_check.setChecked(True)
        self.app.processEvents()
        self.assertTrue(dlg.start_btn.isEnabled())
        self.assertFalse(dlg.license_check.grab().isNull())

        dlg.set_theme("light")
        self.app.processEvents()
        self.assertFalse(dlg.license_check.grab().isNull())

        dlg.enter_live_stage_preview(
            step_text="Baixando Android Command-Line Tools...",
            detail_text="Baixando Command-Line Tools: 50.9 / 147.8 MB",
            pct=52.0,
            item_states={"jdk": "done", "cmdline-tools": "running"},
            log_lines=["JDK 17 selecionado: Temurin 17.0.21+9", "Baixando Command-Line Tools..."],
        )
        self.app.processEvents()
        self.assertEqual(dlg.stage_stack.currentIndex(), 1)
        self.assertEqual(len(dlg._live_row_widgets), 5)
        for i in range(len(dlg._live_row_widgets) - 1):
            self.assertLess(dlg._live_row_widgets[i].geometry().bottom(), dlg._live_row_widgets[i + 1].geometry().top())
        self.assertGreaterEqual(dlg.log_view.height(), 120)
        self.assertEqual(dlg.checklist_counter_chip.text(), "1/5 concluídos")

        dlg._on_completed({"success": False, "cancelled": False, "error": "Falha de rede"})
        self.app.processEvents()
        self.assertTrue(dlg.error_banner.isVisible())
        self.assertTrue(dlg.back_btn.isVisible())
        self.assertEqual(dlg.back_btn.text(), "Voltar e ajustar")
        self.assertTrue(dlg.start_btn.isVisible())
        self.assertEqual(dlg.start_btn.text(), "Tentar novamente")

        dlg._go_back_to_review()
        self.app.processEvents()
        self.assertEqual(dlg.stage_stack.currentIndex(), 0)
        self.assertFalse(dlg.back_btn.isVisible())
        self.assertEqual(dlg.start_btn.text(), "Baixar e configurar")
        dlg.close()

    def test_environment_page_compact_buttons_no_clipping(self) -> None:
        env_page = EnvironmentPage()
        env_page.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        env_page.resize(840, 660)
        env_page.show()
        env_page.set_report(
            EnvironmentReport(
                project_root=Path("C:/Users/dev/OneDrive/Desktop/meu-app"),
                project_name="meu-app",
                expo_version="57",
                package_manager="npm",
                checks=(
                    ToolCheck(
                        "path-length",
                        "Cache Gradle (MAX_PATH)",
                        CheckStatus.ACTION,
                        version="275 chars",
                        path="C:/Users/dev/AppData/Local/cg",
                        source="LongPathsEnabled=0",
                        detail="Caminho longo no cache Gradle.",
                        required=False,
                        action="use_short_cache",
                    ),
                ),
                windows_long_paths_enabled=False,
            )
        )
        self.app.processEvents()
        buttons = [
            env_page.auto_setup_button,
            env_page.jdk_button,
            env_page.sdk_button,
            env_page.packages_button,
            env_page.dependencies_button,
            env_page.prebuild_button,
            env_page.report_button,
        ]
        if os.name == "nt":
            buttons.extend([env_page.long_paths_button, env_page.use_short_cache_btn, env_page.banner_long_paths_btn])
        for btn in buttons:
            self.assertGreater(btn.width(), 40)
            self.assertLessEqual(btn.mapTo(env_page, btn.rect().bottomRight()).x(), env_page.width())
        env_page.close()

    def test_sanitize_masks_posix_and_windows_paths(self) -> None:
        self.assertEqual(sanitize(r"C:\Users\Maria\Docs"), r"C:\Users\[usuario]\Docs")
        self.assertEqual(sanitize("/home/joao/repo"), "/home/[usuario]/repo")

    def test_windows_batch_command_for_spaces_and_semicolons(self) -> None:
        if os.name != "nt":
            self.skipTest("Windows-specific .bat command test")
        spaced_dir = self.tmp_path / "coffe space test"
        spaced_dir.mkdir(parents=True)
        bat = spaced_dir / "echo_args.bat"
        bat.write_text(
            "@echo off\r\necho ARG1=%~1\r\necho ARG2=%~2\r\necho ARG3=%~3\r\necho ARG4=%~4\r\n",
            encoding="ascii",
        )
        cmd = command_for(
            bat,
            [f"--sdk_root={spaced_dir}", "--install", "platforms;android-36", "build-tools;36.0.0"],
        )
        self.assertIsInstance(cmd, str)
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        self.assertIn(f"ARG1=--sdk_root={spaced_dir}", lines)
        self.assertIn("ARG2=--install", lines)
        self.assertIn("ARG3=platforms;android-36", lines)
        self.assertIn("ARG4=build-tools;36.0.0", lines)
        with self.assertRaises(ValueError):
            command_for(bat, ["--install\ncalc"])
        with self.assertRaises(ValueError):
            command_for(bat, ["--install\rcalc"])

    def test_legacy_toolchain_migration_and_sdk_completeness(self) -> None:
        legacy_app_root = self.tmp_path / "LegacyCoffe"
        legacy_tc = legacy_app_root / "toolchains"
        (legacy_tc / "jdk-17" / "jdk-17.0.21" / "bin").mkdir(parents=True)
        (legacy_tc / "jdk-17" / "jdk-17.0.21" / "bin" / "java.exe").write_text("", encoding="ascii")
        sdk_root = legacy_tc / "android-sdk"
        (sdk_root / "cmdline-tools" / "latest" / "bin").mkdir(parents=True)
        (sdk_root / "cmdline-tools" / "latest" / "bin" / "sdkmanager.bat").write_text("@echo off\r\n", encoding="ascii")

        new_tc = self.tmp_path / "CoffeApkBuilder" / "toolchains"
        storage = StoragePaths(
            legacy_app_root,
            legacy_app_root / "logs",
            legacy_app_root / "APKs",
            legacy_app_root / "gradle-cache",
            legacy_app_root / "history.sqlite3",
            legacy_app_root / "preferences.json",
            new_tc,
        )
        store = PreferencesStore(storage.preferences)
        prefs = UserPreferences(
            java_home=str(legacy_tc / "jdk-17" / "jdk-17.0.21"),
            android_sdk=str(sdk_root),
        )
        store.save(prefs)

        moved = migrate_legacy_toolchains(storage, prefs, store)
        self.assertTrue(moved)
        self.assertTrue((new_tc / "jdk-17" / "jdk-17.0.21" / "bin" / "java.exe").is_file())
        self.assertTrue((new_tc / "android-sdk" / "cmdline-tools" / "latest" / "bin" / "sdkmanager.bat").is_file())
        self.assertEqual(Path(prefs.android_sdk), new_tc / "android-sdk")
        self.assertNotIn(" ", prefs.android_sdk.replace(str(self.tmp_path), ""))

        # Empty android-sdk (only cmdline-tools, no platforms/ or build-tools/) must not pass diagnosis as ready
        proj = self.tmp_path / "expo-app"
        (proj / "android" / "app").mkdir(parents=True)
        (proj / "package.json").write_text('{"name":"demo","dependencies":{"expo":"~57.0.0"}}', encoding="utf-8")
        (proj / "android" / "settings.gradle").write_text("include ':app'\n", encoding="utf-8")
        (proj / "android" / "app" / "build.gradle").write_text(
            "android {\n    compileSdk rootProject.ext.compileSdkVersion\n}\n",
            encoding="utf-8",
        )
        (proj / "android" / "gradlew.bat").write_text("@echo off\r\n", encoding="ascii")

        report = diagnose(proj, prefs, managed_toolchains=new_tc)
        checks = {c.key: c for c in report.checks}
        self.assertEqual(checks["platform"].status, CheckStatus.MISSING)
        self.assertTrue(checks["platform"].required)
        self.assertEqual(checks["build-tools"].status, CheckStatus.MISSING)
        self.assertTrue(checks["build-tools"].required)
        self.assertFalse(report.can_build)

        plan = build_provision_plan(report, new_tc)
        self.assertTrue(any(p.startswith("platforms;android-") for p in plan.sdk_packages))
        self.assertTrue(any(p.startswith("build-tools;") for p in plan.sdk_packages))
        self.assertIn("platform-tools", plan.sdk_packages)
        self.assertFalse(plan.need_cmdline_tools)

    def test_sanitize_double_backslash_and_strip_ansi(self) -> None:
        raw = r'"C:\\Users\\alisson.santos\\AppData\\Local\\CoffeApkBuilder\\sdk\\clang++.exe"'
        self.assertNotIn("alisson.santos", sanitize(raw))
        self.assertIn(r"C:\\Users\\[usuario]\\", sanitize(raw))
        self.assertEqual(sanitize("C:/Users/Joao/repo"), "C:/Users/[usuario]/repo")
        self.assertEqual(strip_ansi("\x1b[32m[ExpoRootProject]\x1b[0m ok"), "[ExpoRootProject] ok")

    def test_clean_build_progress_caption_and_oom_diagnosis(self) -> None:
        dash = DashboardPage()
        dash.set_busy(True)
        dash.set_build_progress("Downloading https://services.gradle.org/distributions/gradle-9.3.1-bin.zip")
        self.assertEqual(dash.compiling_view.hero.footer_left.text(), "Baixando gradle-9.3.1-bin.zip...")

        dash.set_build_progress(".............10%.............20%.............30%.............40%.............50%.............60%")
        caption = dash.compiling_view.hero.footer_left.text()
        self.assertNotIn("...10%", caption)
        self.assertIn("60%", caption)
        self.assertIn("%", dash.compiling_view.hero.footer_right.text())

        dash.set_build_progress("[=========                              ] 25%")
        self.assertNotIn("[===", dash.compiling_view.hero.footer_left.text())

        dash.set_build_progress("> Task :expo-modules-core:buildCMakeRelWithDebInfo[arm64-v8a]")
        self.assertIn(":expo-modules-core:buildCMakeRelWithDebInfo", dash.compiling_view.hero.footer_left.text())
        self.assertGreaterEqual(dash._build_stage, 1)

        oom_msg = BuildWorker._classify_error(
            "LLVM ERROR: out of memory\nO arquivo de paginação é muito pequeno para que esta operação seja concluída.",
            1,
        )
        self.assertIn("Modo econômico de memória", oom_msg)
        dash.set_summary(oom_msg, "red")
        self.assertEqual(dash.current_state, "failure")
        self.assertEqual(resolve_build_parallelism("low"), (1, 1))
        self.assertEqual(resolve_build_parallelism("auto", total_ram_gb=16.0), (2, 2))
        self.assertEqual(resolve_build_parallelism("auto", total_ram_gb=32.0), (None, None))
        self.assertEqual(resolve_build_parallelism("standard", total_ram_gb=8.0), (None, None))

    def test_provision_log_persistence_dedup_and_dialog_buttons(self) -> None:
        report = EnvironmentReport(
            project_root=self.tmp_path,
            project_name="Ciborgue",
            expo_version="57.0.33",
            package_manager="npm",
            checks=(
                ToolCheck("jdk", "JDK 17", CheckStatus.MISSING, "", "", "", "Baixar", True, "select:jdk"),
            ),
            disk_free={"C:": int(50 * 1024**3)},
        )
        plan = build_provision_plan(report, self.tmp_path / "toolchains")
        logs_dir = self.tmp_path / "logs"
        logger = configure_logging(logs_dir)
        worker = ToolchainProvisionWorker(plan, self.tmp_path / "toolchains", license_accepted=True, logger=logger, log_directory=logs_dir)
        emitted: list[str] = []
        worker.output.connect(emitted.append)

        worker._emit_output("Unzipping platforms/android-36... [################........................] 43% ( 44.0 MB/ 101.3 MB)")
        worker._emit_output("Unzipping platforms/android-36... [################........................] 43% ( 44.0 MB/ 101.3 MB)")
        worker._emit_output("Unzipping platforms/android-36... [##################......................] 43% ( 44.0 MB/ 101.3 MB)")
        worker._emit_output("Install complete.")
        self.assertEqual(len(emitted), 2)
        self.assertIsNotNone(worker.log_path)
        self.assertTrue(worker.log_path.is_file())
        saved_lines = worker.log_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(saved_lines), 2)

        dlg = ToolchainSetupDialog(plan, logger, theme="dark", reduced_motion=True, log_directory=logs_dir)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dlg._log_path = worker.log_path
        dlg.enter_live_stage_preview(
            step_text="Instalando...",
            detail_text="43%",
            pct=43.0,
            log_lines=emitted,
        )
        dlg._append_log_line("Install complete.")
        self.app.processEvents()
        self.assertTrue(dlg.open_log_btn.isEnabled())
        self.assertTrue(dlg.save_log_btn.isEnabled())
        dlg.close()

    def test_short_gradle_cache_migration_and_max_path_diagnosis(self) -> None:
        if os.name == "nt":
            resolved = self._orig_resolve.__func__(StoragePaths)
            self.assertEqual(resolved.gradle_cache.name, "cg")
            self.assertNotIn(" ", str(resolved.gradle_cache))

        legacy_root = self.tmp_path / "Coffe Expo Apk Builder"
        legacy_cache = legacy_root / "gradle-cache"
        (legacy_cache / "wrapper" / "dists").mkdir(parents=True)
        (legacy_cache / "caches" / "9.3.1").mkdir(parents=True)
        (legacy_cache / "caches" / "9.3.1" / "marker.txt").write_text("cached", encoding="utf-8")

        short_cache = self.tmp_path / "cg"
        storage = StoragePaths(
            legacy_root,
            legacy_root / "logs",
            legacy_root / "APKs",
            short_cache,
            legacy_root / "history.sqlite3",
            legacy_root / "preferences.json",
            self.tmp_path / "tc",
        )
        prefs = UserPreferences()
        self.assertTrue(migrate_legacy_gradle_cache(storage, prefs))
        self.assertTrue((short_cache / "caches" / "9.3.1" / "marker.txt").is_file())
        self.assertTrue((short_cache / "wrapper" / "dists").is_dir())

        max_path_msg = BuildWorker._classify_error(
            "ninja: error: Stat(C:/Users/[usuario]/.../GCTripwireContext.h): Filename longer than 260 characters",
            1,
        )
        self.assertIn("260", max_path_msg)
        dash = DashboardPage()
        dash.set_summary(max_path_msg, "red")
        self.assertEqual(dash.current_state, "failure")

        if os.name == "nt":
            proj = self.tmp_path / "expo-app"
            (proj / "android" / "app").mkdir(parents=True)
            (proj / "package.json").write_text('{"name":"demo","dependencies":{"expo":"~57.0.0"}}', encoding="utf-8")
            (proj / "android" / "settings.gradle").write_text("include ':app'\n", encoding="utf-8")
            (proj / "android" / "app" / "build.gradle").write_text("android { compileSdk 36 }\n", encoding="utf-8")
            (proj / "android" / "gradlew.bat").write_text("@echo off\r\n", encoding="ascii")

            long_cache = self.tmp_path / ("very-long-gradle-cache-folder-name-" * 2 + "cache")
            report = diagnose(proj, prefs, managed_cache=long_cache, managed_toolchains=self.tmp_path / "tc", long_paths_enabled=False)
            path_check = next((c for c in report.checks if c.key == "path-length"), None)
            self.assertIsNotNone(path_check)
            assert path_check is not None
            self.assertFalse(path_check.required)
            self.assertEqual(path_check.status, CheckStatus.ACTION)
            self.assertEqual(path_check.action, "use_short_cache")

    def test_dashboard_responsiveness_with_long_error_summary(self) -> None:
        win = CoffeMainWindow()
        win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        win.resize(1080, 700)
        win.show()
        self.app.processEvents()

        long_err = (
            "Caminho de arquivo excedeu o limite de 260 caracteres do Windows (MAX_PATH) no CMake/Ninja. "
            "Use uma pasta curta para o cache Gradle em Configurações (ex.: %LOCALAPPDATA%\\cg ou C:\\cg) ou mova o projeto para um caminho mais curto."
        )
        win.dashboard.set_recent_runs([
            {
                "attempt_id": "7f7bd1abcdef",
                "status": "failed",
                "architecture": "arm64-v8a",
                "started_at": "2026-12-01T14:00:00",
                "error_summary": long_err,
                "simulated": False,
            },
            {
                "attempt_id": "95185efedcba",
                "status": "failed",
                "architecture": "arm64-v8a",
                "started_at": "2026-12-01T12:00:00",
                "error_summary": "A aplicação foi fechada antes desta tentativa terminar.",
                "simulated": False,
            },
        ])
        self.app.processEvents()

        setup = win.dashboard.setup_view
        right_edge = setup.disk_card.mapTo(win, setup.disk_card.rect().bottomRight()).x()
        self.assertLessEqual(setup.width(), win.dashboard.width())
        self.assertLessEqual(right_edge, win.width())
        self.assertGreater(setup.disk_card.width(), 200)
        win.close()

    def test_provision_worker_handles_unexpected_exceptions_and_safe_dialog_close(self) -> None:
        import http.client
        from unittest import mock

        report = EnvironmentReport(
            project_root=self.tmp_path,
            project_name="Ciborgue",
            expo_version="57.0.33",
            package_manager="npm",
            checks=(
                ToolCheck("jdk", "JDK 17", CheckStatus.MISSING, "", "", "", "Baixar", True, "select:jdk"),
            ),
            disk_free={"C:": int(50 * 1024**3)},
        )
        plan = build_provision_plan(report, self.tmp_path / "toolchains")
        logs_dir = self.tmp_path / "logs"
        logger = configure_logging(logs_dir)
        worker = ToolchainProvisionWorker(
            plan,
            self.tmp_path / "toolchains",
            license_accepted=True,
            logger=logger,
            log_directory=logs_dir,
        )
        results: list[dict] = []
        worker.completed.connect(results.append)
        with mock.patch(
            "coffe_expo_apk_builder.services.toolchain_provisioner.fetch_temurin_jdk17_asset",
            side_effect=KeyError("missing binary metadata"),
        ):
            worker.run()

        self.assertEqual(len(results), 1)
        self.assertFalse(results[0]["success"])
        self.assertIn("missing binary metadata", results[0]["error"])
        self.assertTrue(worker.log_path and worker.log_path.is_file())
        self.assertIn("KeyError", worker.log_path.read_text(encoding="utf-8"))

        class _TruncatedResp:
            headers = {"Content-Length": "100"}

            def __init__(self) -> None:
                self._sent = False

            def read(self, _n: int) -> bytes:
                if not self._sent:
                    self._sent = True
                    return b"abc"
                return b""

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        with mock.patch("time.sleep", return_value=None):
            with self.assertRaises(http.client.IncompleteRead):
                worker._download_file(
                    "https://api.adoptium.net/fake.zip",
                    self.tmp_path / "toolchains" / "fake.zip",
                    100,
                    0.0,
                    10.0,
                    "JDK 17",
                    opener=lambda *_a, **_kw: _TruncatedResp(),
                )

        from types import SimpleNamespace

        with mock.patch(
            "coffe_expo_apk_builder.ui.widgets.toolchain_setup_dialog.shutil.disk_usage",
            return_value=SimpleNamespace(free=50 * 1024**3, total=100 * 1024**3, used=50 * 1024**3),
        ):
            dlg = ToolchainSetupDialog(plan, logger, theme="dark", reduced_motion=True, log_directory=logs_dir)
            dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
            dlg.license_check.setChecked(True)
            dlg.show()
            dlg.stage_stack.setCurrentIndex(1)
            self.app.processEvents()
            dlg._is_running = True
            dlg.reject()
            self.assertTrue(dlg.isVisible())
            self.assertEqual(dlg._pending_close_action, "reject")

            dlg._pending_close_action = ""
            dlg._on_completed(results[0])
            self.app.processEvents()
            self.assertTrue(dlg.isVisible())
            self.assertTrue(dlg.error_banner.isVisible())
            self.assertTrue(dlg.start_btn.isEnabled())
            self.assertEqual(dlg.start_btn.text(), "Tentar novamente")
            self.assertTrue(dlg.back_btn.isVisible())
            dlg.close()

    def test_sidebar_and_animated_stack_survive_repeated_animations(self) -> None:
        from coffe_expo_apk_builder.ui.widgets.window_chrome import Sidebar

        sidebar = Sidebar("0.1.0")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        sidebar.resize(232, 640)
        sidebar.show()

        stack = AnimatedStackedWidget(duration_ms=80, slide_px=6)
        stack.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        stack.resize(400, 300)
        for _ in range(4):
            stack.addWidget(QWidget())
        stack.show()
        self.app.processEvents()

        def pump_ms(ms: int) -> None:
            loop = QEventLoop()
            QTimer.singleShot(ms, loop.quit)
            loop.exec()

        for key, idx in (("environment", 1), ("builds", 2), ("settings", 3), ("overview", 0)):
            sidebar.set_active(key)
            stack.setCurrentIndexAnimated(idx)
            pump_ms(260)

        # Rapid overlapping interrupts + reduced_motion toggle must also succeed cleanly
        sidebar.set_active("environment")
        stack.setCurrentIndexAnimated(1)
        self.app.processEvents()
        sidebar.set_active("builds")
        stack.setCurrentIndexAnimated(2)
        sidebar.set_reduced_motion(True)
        stack.set_reduced_motion(True)
        self.assertEqual(stack.currentIndex(), 2)
        self.assertEqual(sidebar._active_key, "builds")
        sidebar.close()
        stack.close()

    def test_toolchain_setup_dialog_completion_ui_and_safe_subprocess_exit(self) -> None:
        report = EnvironmentReport(
            project_root=self.tmp_path,
            project_name="Ciborgue",
            expo_version="57.0.33",
            package_manager="npm",
            checks=(
                ToolCheck("jdk", "JDK 17", CheckStatus.MISSING, "", "", "", "Baixar", True, "select:jdk"),
            ),
            disk_free={"C:": int(50 * 1024**3)},
        )
        plan = build_provision_plan(report, self.tmp_path / "toolchains")
        logs_dir = self.tmp_path / "logs"
        logger = configure_logging(logs_dir)

        dlg = ToolchainSetupDialog(plan, logger, theme="dark", reduced_motion=True, log_directory=logs_dir)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dlg.show()
        dlg.stage_stack.setCurrentIndex(1)
        dlg._append_log_line("JDK 17 selecionado e extraído com sucesso.")
        dlg._on_completed({"success": True, "java_home": "C:/fake/jdk", "android_sdk": "C:/fake/sdk"})
        self.app.processEvents()

        self.assertTrue(dlg.isVisible())
        self.assertTrue(dlg.finish_btn.isVisible())
        self.assertTrue(dlg.finish_btn.isEnabled())
        self.assertEqual(dlg.finish_btn.text(), "Concluir")
        self.assertEqual(dlg.step_label.text(), "Ferramentas configuradas com sucesso")
        self.assertFalse(dlg.start_btn.isVisible())
        self.assertFalse(dlg.cancel_btn.isVisible())
        self.assertFalse(dlg.back_btn.isVisible())
        self.assertTrue(dlg.save_log_btn.isEnabled())

        dlg.finish_btn.click()
        self.app.processEvents()
        self.assertEqual(dlg.result(), QDialog.DialogCode.Accepted)
        dlg.close()

        script = """
import gc, logging, tempfile, time
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMainWindow
from coffe_expo_apk_builder.services.toolchain_provisioner import ProvisionItem, ProvisionPlan
from coffe_expo_apk_builder.ui.widgets.toolchain_setup_dialog import ToolchainProvisionWorker, ToolchainSetupDialog

SLEEP_AFTER_EMIT = __SLEEP__
app = QApplication.instance() or QApplication([])
win = QMainWindow()
win.show()

def fake_run(self):
    self.completed.emit({'success': True, 'java_home': 'C:/fake/jdk', 'android_sdk': 'C:/fake/sdk', 'toolchains_root': 'C:/fake'})
    if SLEEP_AFTER_EMIT:
        time.sleep(SLEEP_AFTER_EMIT)

ToolchainProvisionWorker.run = fake_run

plan = ProvisionPlan(
    toolchains_root=Path(tempfile.gettempdir()) / 'fake_tc',
    need_jdk=True, need_cmdline_tools=False, sdk_packages=(),
    existing_jdk_home=None, existing_sdk_root=None,
    items=(ProvisionItem('jdk', 'JDK 17', 'desc', 100),),
    total_estimated_mb=100, free_space_bytes=10_000_000_000,
)

def open_and_return():
    dlg = ToolchainSetupDialog(plan, logging.getLogger('test'), theme='dark', reduced_motion=False, parent=win)
    dlg.license_check.setChecked(True)
    QTimer.singleShot(40, dlg._start_provision)
    poll = QTimer(dlg)
    def try_finish():
        if dlg.finish_btn.isVisible() and dlg.finish_btn.isEnabled():
            poll.stop()
            dlg.finish_btn.click()
    poll.timeout.connect(try_finish)
    poll.start(20)
    res = dlg.exec()
    assert res == ToolchainSetupDialog.DialogCode.Accepted, f'unexpected result: {res}'

QTimer.singleShot(10, lambda: (open_and_return(), gc.collect(), QTimer.singleShot(250, app.quit)))
app.exec()
print('CLEAN_EXIT')
"""
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
        for sleep_val in ("0", "0.08"):
            proc = subprocess.run(
                [sys.executable, "-c", script.replace("__SLEEP__", sleep_val)],
                capture_output=True,
                text=True,
                env=env,
                timeout=20,
            )
            self.assertEqual(proc.returncode, 0, f"sleep={sleep_val} crashed: stderr={proc.stderr!r}")
            self.assertIn("CLEAN_EXIT", proc.stdout)
            self.assertNotIn("QThread: Destroyed while thread is still running", proc.stderr)

    def test_v1_branding_icon_header_and_banner_ripple_animation(self) -> None:
        from coffe_expo_apk_builder import __version__
        from coffe_expo_apk_builder.ui.icons import BrandMark, render_brand_icon, render_brand_pixmap
        from coffe_expo_apk_builder.ui.widgets.hero_banners import ProjectActiveBanner
        from coffe_expo_apk_builder.ui.widgets.window_chrome import Sidebar

        repo_root = Path(__file__).resolve().parents[1]
        self.assertEqual(__version__, "1.0.1")
        self.assertIn('version = "1.0.1"', (repo_root / "pyproject.toml").read_text(encoding="utf-8"))

        icon = render_brand_icon()
        for sz in (16, 32, 128):
            pm = icon.pixmap(sz, sz)
            self.assertFalse(pm.isNull())
            self.assertEqual(pm.width(), sz)
        self.assertFalse(render_brand_pixmap(48).isNull())

        mark = BrandMark(32)
        mark.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        mark.show()
        self.app.processEvents()
        self.assertFalse(mark.grab().isNull())
        mark.close()

        sidebar = Sidebar(__version__)
        sidebar.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        sidebar.show()
        self.app.processEvents()
        self.assertIn("Coffee", sidebar.brand_name.text())
        self.assertNotIn("coffe.", sidebar.brand_name.text())
        sidebar.close()

        banner = ProjectActiveBanner()
        banner.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        banner.resize(760, 96)
        banner.show()
        self.app.processEvents()
        self.assertTrue(banner.is_animating)
        initial_phase = banner._phase
        loop = QEventLoop()
        QTimer.singleShot(90, loop.quit)
        loop.exec()
        self.assertNotEqual(banner._phase, initial_phase)

        banner.set_idle_motion(False)
        self.assertFalse(banner.is_animating)
        banner.set_idle_motion(True)
        self.assertTrue(banner.is_animating)
        banner.set_reduced_motion(True)
        self.assertFalse(banner.is_animating)
        banner.close()

    def test_auto_update_service_semver_checksum_and_dialog(self) -> None:
        from coffe_expo_apk_builder.services.update_service import (
            download_and_verify_update,
            is_newer_version,
            parse_github_release_payload,
            parse_semver,
            parse_sha256_sums,
        )
        from coffe_expo_apk_builder.ui.widgets.update_dialog import UpdateDialog

        self.assertEqual(parse_semver("v1.2.3"), (1, 2, 3))
        self.assertTrue(is_newer_version("v1.1.0", "1.0.0"))
        self.assertFalse(is_newer_version("v1.0.0", "1.0.0"))
        self.assertEqual(
            parse_sha256_sums(
                f"{'a' * 64}  Coffee-Expo-Apk-Builder-Setup-1.1.0.exe\n",
                "Coffee-Expo-Apk-Builder-Setup-1.1.0.exe",
            ),
            "a" * 64,
        )

        payload_bytes = b"fake-coffee-installer-binary-payload-v1.1.0"
        good_sha = hashlib.sha256(payload_bytes).hexdigest()
        sums_bytes = f"{good_sha}  Coffee-Expo-Apk-Builder-Setup-1.1.0.exe\n".encode("utf-8")

        release = parse_github_release_payload(
            {
                "tag_name": "v1.1.0",
                "name": "Coffee Expo Apk Builder v1.1.0",
                "body": "Melhorias no build local.",
                "html_url": "https://github.com/sAlly-19/Coffee-Expo-Apk-Builder/releases/tag/v1.1.0",
                "published_at": "2026-12-10T10:00:00Z",
                "assets": [
                    {
                        "name": "Coffee-Expo-Apk-Builder-Setup-1.1.0.exe",
                        "browser_download_url": "https://github.com/sAlly-19/Coffee-Expo-Apk-Builder/releases/download/v1.1.0/Coffee-Expo-Apk-Builder-Setup-1.1.0.exe",
                        "size": len(payload_bytes),
                    },
                    {
                        "name": "SHA256SUMS.txt",
                        "browser_download_url": "https://github.com/sAlly-19/Coffee-Expo-Apk-Builder/releases/download/v1.1.0/SHA256SUMS.txt",
                        "size": len(sums_bytes),
                    },
                ],
            },
            "1.0.0",
        )
        self.assertTrue(release.update_available)
        self.assertEqual(release.installer_name, "Coffee-Expo-Apk-Builder-Setup-1.1.0.exe")

        class _MockResp:
            def __init__(self, data: bytes) -> None:
                self._data = data
                self._pos = 0
                self.headers = {"Content-Length": str(len(data))}

            def read(self, n: int = -1) -> bytes:
                if self._pos >= len(self._data):
                    return b""
                chunk = self._data[self._pos :] if n < 0 else self._data[self._pos : self._pos + n]
                self._pos += len(chunk)
                return chunk

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

        def fake_opener(req, timeout=20):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            return _MockResp(sums_bytes if "SHA256SUMS" in url else payload_bytes)

        updates_dir = self.tmp_path / "updates"
        verified = download_and_verify_update(release, updates_dir, opener=fake_opener)
        self.assertTrue(verified.is_file())
        self.assertEqual(verified.read_bytes(), payload_bytes)

        bad_sums = f"{'0' * 64}  Coffee-Expo-Apk-Builder-Setup-1.1.0.exe\n".encode("utf-8")
        with self.assertRaises(ValueError):
            download_and_verify_update(
                release,
                updates_dir / "bad",
                opener=lambda req, timeout=20: _MockResp(bad_sums if "SHA256SUMS" in req.full_url else payload_bytes),
            )
        self.assertFalse((updates_dir / "bad" / "Coffee-Expo-Apk-Builder-Setup-1.1.0.exe.part").exists())

        no_sum_release = parse_github_release_payload(
            {
                "tag_name": "v1.1.0",
                "assets": [
                    {
                        "name": "Coffee-Expo-Apk-Builder-Setup-1.1.0.exe",
                        "browser_download_url": "https://github.com/sAlly-19/Coffee-Expo-Apk-Builder/releases/download/v1.1.0/Coffee-Expo-Apk-Builder-Setup-1.1.0.exe",
                    }
                ],
            },
            "1.0.0",
        )
        with self.assertRaises(RuntimeError):
            download_and_verify_update(no_sum_release, updates_dir / "nosum", opener=fake_opener)

        logger = configure_logging(self.tmp_path / "upd_logs")
        dlg_nosum = UpdateDialog(no_sum_release, updates_dir, logger, theme="light", reduced_motion=True)
        dlg_nosum.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dlg_nosum.show()
        self.app.processEvents()
        self.assertFalse(dlg_nosum.download_btn.isEnabled())
        dlg_nosum.close()

        dlg = UpdateDialog(release, updates_dir, logger, theme="dark", reduced_motion=True)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dlg.show()
        self.app.processEvents()
        self.assertTrue(dlg.download_btn.isEnabled())
        dlg._on_download_completed({"success": True, "path": str(verified), "cancelled": False, "error": ""})
        self.app.processEvents()
        self.assertTrue(dlg.install_btn.isVisible())
        self.assertTrue(dlg.install_btn.isEnabled())
        dlg.close()
        for h in list(logger.handlers):
            h.close()
            logger.removeHandler(h)

    def test_installer_assets_present_and_valid(self) -> None:
        from PIL import Image

        repo_root = Path(__file__).resolve().parents[1]
        assets_dir = repo_root / "packaging" / "assets"
        ico = assets_dir / "coffee-icon.ico"
        sidebar = assets_dir / "wizard-sidebar.bmp"
        header = assets_dir / "wizard-header.bmp"
        self.assertTrue(ico.is_file())
        self.assertTrue(sidebar.is_file())
        self.assertTrue(header.is_file())
        with Image.open(sidebar) as im_sb:
            self.assertEqual(im_sb.size, (164, 314))
        with Image.open(header) as im_hd:
            self.assertEqual(im_hd.size, (55, 58))
        with Image.open(ico) as im_ico:
            self.assertEqual(im_ico.format, "ICO")
        iss_text = (repo_root / "packaging" / "installer.iss").read_text(encoding="utf-8")
        self.assertIn('#define MyAppVersion "1.0.1"', iss_text)
        self.assertIn("BrazilianPortuguese.isl", iss_text)

    def test_max_path_c_cg_default_registry_env_banner_and_failure_retry(self) -> None:
        from unittest import mock

        local_empty = self.tmp_path / "local_empty"
        local_empty.mkdir()
        self.assertEqual(resolve_default_gradle_cache(local_empty, probe_fn=lambda _p: True), Path("C:/cg"))
        self.assertEqual(resolve_default_gradle_cache(local_empty, probe_fn=lambda _p: False), local_empty / "cg")

        local_populated = self.tmp_path / "local_pop"
        (local_populated / "cg" / "caches").mkdir(parents=True)
        with mock.patch("coffe_expo_apk_builder.config._cache_has_existing_data", side_effect=lambda p: p == local_populated / "cg"):
            self.assertEqual(resolve_default_gradle_cache(local_populated, probe_fn=lambda _p: True), local_populated / "cg")

        if os.name == "nt":
            self.assertEqual(
                preferred_short_gradle_cache(Path("D:/Projetos/app"), probe_fn=lambda p: str(p).startswith("D:")),
                Path("D:/cg"),
            )

        self.assertEqual(
            BuildWorker._detect_error_kind("ninja: error: Stat(...): Filename longer than 260 characters"),
            "max_path",
        )

        # Preventive MAX_PATH checks (cache + 230 > 255 & deep Desktop/OneDrive project)
        deep_proj = self.tmp_path / "OneDrive" / "Desktop" / "meu-app-expo"
        (deep_proj / "android" / "app").mkdir(parents=True)
        (deep_proj / "package.json").write_text('{"name":"demo","dependencies":{"expo":"~57.0.0"}}', encoding="utf-8")
        (deep_proj / "android" / "settings.gradle").write_text("include ':app'\n", encoding="utf-8")
        (deep_proj / "android" / "app" / "build.gradle").write_text("android { compileSdk 36 }\n", encoding="utf-8")
        (deep_proj / "android" / "gradlew.bat").write_text("@echo off\r\n", encoding="ascii")

        prefs = UserPreferences()
        long_cache = self.tmp_path / "Users" / "developer" / "AppData" / "Local" / "gradle-cache-long"
        rep_warn = diagnose(deep_proj, prefs, managed_cache=long_cache, long_paths_enabled=False)
        if os.name == "nt":
            keys = {c.key for c in rep_warn.checks}
            self.assertIn("path-length", keys)
            self.assertIn("project-path-length", keys)

            rep_long_enabled = diagnose(deep_proj, prefs, managed_cache=long_cache, long_paths_enabled=True)
            self.assertNotIn("path-length", {c.key for c in rep_long_enabled.checks})
            self.assertNotIn("project-path-length", {c.key for c in rep_long_enabled.checks})

            rep_short_cache = diagnose(deep_proj, prefs, managed_cache=Path("C:/cg"), long_paths_enabled=False)
            self.assertNotIn("path-length", {c.key for c in rep_short_cache.checks})

        env_page = EnvironmentPage()
        env_page.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        env_page.show()
        env_page.set_report(rep_warn)
        self.app.processEvents()
        if os.name == "nt":
            self.assertTrue(env_page.max_path_banner.isVisible())
            self.assertTrue(env_page.use_short_cache_btn.isVisible())
            env_page.set_theme("light")
            self.app.processEvents()
            self.assertTrue(env_page.max_path_banner.isVisible())
            env_page.set_report(
                EnvironmentReport(
                    project_root=Path("C:/dev/app"),
                    project_name="app",
                    expo_version="57",
                    package_manager="npm",
                    checks=(ToolCheck("node", "Node.js", CheckStatus.READY, "v22", "PATH", "Sistema", "OK", True),),
                )
            )
            self.app.processEvents()
            self.assertFalse(env_page.max_path_banner.isVisible())
        env_page.close()

        # FailureView one-click recovery CTA + MainWindow switch_gradle_cache_to_short_root
        win = CoffeMainWindow()
        win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        win.show()
        short_dest = self.tmp_path / "short_cg"
        with (
            mock.patch("coffe_expo_apk_builder.ui.main_window.preferred_short_gradle_cache", return_value=short_dest),
            mock.patch.object(win.build_controller, "start_build") as mock_retry,
        ):
            win.project_root = deep_proj
            win.dashboard.set_summary("Erro 260 caracteres", "red", error_kind="max_path", short_cache_target="C:\\cg")
            self.app.processEvents()
            self.assertTrue(win.dashboard.failure_view.max_path_fix_button.isVisible())
            self.assertIn("C:\\cg", win.dashboard.failure_view.max_path_fix_button.text())

            win.dashboard.failure_view.max_path_fix_button.click()
            self.app.processEvents()
            self.assertEqual(win.preferences.gradle_cache_directory, str(short_dest))
            mock_retry.assert_called_once()
        win.close()

    def test_long_paths_guide_dialog_and_environment_buttons(self) -> None:
        env_page = EnvironmentPage()
        env_page.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        env_page.show()

        warn_report = EnvironmentReport(
            project_root=Path("C:/Users/dev/OneDrive/Desktop/meu-app"),
            project_name="meu-app",
            expo_version="57",
            package_manager="npm",
            checks=(
                ToolCheck(
                    "path-length",
                    "Cache Gradle (MAX_PATH)",
                    CheckStatus.ACTION,
                    detail="Caminho longo no cache.",
                    required=False,
                    action="use_short_cache",
                ),
            ),
            windows_long_paths_enabled=False,
        )
        env_page.set_report(warn_report)
        self.app.processEvents()
        if os.name == "nt":
            self.assertTrue(env_page.long_paths_button.isVisible())
            self.assertTrue(env_page.banner_long_paths_btn.isVisible())

            # Without warnings while LongPathsEnabled=False: action-bar guide button stays visible, banner hidden
            env_page.set_report(
                EnvironmentReport(
                    project_root=Path("C:/dev/app"),
                    project_name="app",
                    expo_version="57",
                    package_manager="npm",
                    checks=(),
                    windows_long_paths_enabled=False,
                )
            )
            self.app.processEvents()
            self.assertTrue(env_page.long_paths_button.isVisible())
            self.assertFalse(env_page.banner_long_paths_btn.isVisible())

            # When LongPathsEnabled=True: both buttons hidden
            env_page.set_report(
                EnvironmentReport(
                    project_root=Path("C:/dev/app"),
                    project_name="app",
                    expo_version="57",
                    package_manager="npm",
                    checks=(),
                    windows_long_paths_enabled=True,
                )
            )
            self.app.processEvents()
            self.assertFalse(env_page.long_paths_button.isVisible())
            self.assertFalse(env_page.banner_long_paths_btn.isVisible())
        env_page.close()

        state = {"enabled": False}
        rechecks: list[bool] = []
        dlg = LongPathsDialog(
            theme="dark",
            check_fn=lambda: state["enabled"],
            on_recheck=lambda enabled: rechecks.append(enabled),
        )
        dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dlg.show()
        self.app.processEvents()
        self.assertEqual(dlg.status_chip.text(), "Desativado")
        self.assertIn(WINDOWS_LONG_PATHS_POWERSHELL_CMD, dlg.powershell_box.toPlainText())
        self.assertIn(WINDOWS_LONG_PATHS_REG_CMD, dlg.reg_box.toPlainText())

        dlg.copy_powershell_btn.click()
        self.app.processEvents()
        self.assertEqual(QGuiApplication.clipboard().text(), WINDOWS_LONG_PATHS_POWERSHELL_CMD)

        dlg.copy_reg_btn.click()
        self.app.processEvents()
        self.assertEqual(QGuiApplication.clipboard().text(), WINDOWS_LONG_PATHS_REG_CMD)

        dlg.set_theme("light")
        self.app.processEvents()
        state["enabled"] = True
        dlg.recheck_btn.click()
        self.app.processEvents()
        self.assertEqual(dlg.status_chip.text(), "Ativado")
        self.assertEqual(rechecks, [True])
        dlg.close()


if __name__ == "__main__":
    unittest.main()
