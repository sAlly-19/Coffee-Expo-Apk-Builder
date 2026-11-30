from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tempfile
import unittest
import zipfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel

from coffe_expo_apk_builder.config import StoragePaths
from coffe_expo_apk_builder.domain.models import CheckStatus, EnvironmentReport, ToolCheck
from coffe_expo_apk_builder.infrastructure.diagnostic_report import export_diagnostic_report
from coffe_expo_apk_builder.infrastructure.logging_setup import configure_logging, log_event, sanitize
from coffe_expo_apk_builder.services.project_inspector import inspect_project
from coffe_expo_apk_builder.services.toolchain_provisioner import (
    build_provision_plan,
    normalize_cmdline_tools_dir,
    parse_cmdline_tools_xml,
    safe_extract_zip,
    verify_checksum,
)
from coffe_expo_apk_builder.ui.components import ThinProgressBar
from coffe_expo_apk_builder.ui.main_window import CoffeMainWindow
from coffe_expo_apk_builder.ui.widgets.animated_stack import AnimatedStackedWidget
from coffe_expo_apk_builder.ui.widgets.file_browser import FileBrowserDialog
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

        for state in ("compiling", "failure", "success", "setup"):
            win.dashboard.select_preview_state(state)
            self.app.processEvents()
            self.assertEqual(win.dashboard.current_state, state)
            self.assertEqual(win.dashboard.setup_view.isVisible(), state == "setup")

        win.apply_theme("light")
        self.app.processEvents()
        self.assertEqual(win.preferences.theme, "light")
        win.apply_theme("dark")
        self.app.processEvents()
        win.close()

    def test_no_emojis_or_native_dialogs_in_source(self) -> None:
        src_root = Path(__file__).resolve().parents[1] / "src" / "coffe_expo_apk_builder"
        for py_file in src_root.rglob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            self.assertFalse(EMOJI_RE.search(content), f"Emoji found in {py_file}")
            self.assertNotIn("QMessageBox", content, f"Native QMessageBox found in {py_file}")
            self.assertNotIn("QFileDialog", content, f"Generic QFileDialog found in {py_file}")
            self.assertNotIn("QInputDialog", content, f"Generic QInputDialog found in {py_file}")
            self.assertNotIn("window.alert", content)
            self.assertNotIn("window.confirm", content)
            self.assertNotIn("window.prompt", content)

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

        logger = configure_logging(self.tmp_path / "logs")
        dlg = ToolchainSetupDialog(plan, logger, theme="dark")
        dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dlg.show()
        self.app.processEvents()
        self.assertFalse(dlg.start_btn.isEnabled())
        dlg.license_check.setChecked(True)
        self.app.processEvents()
        self.assertTrue(dlg.start_btn.isEnabled())
        dlg.set_theme("light")
        dlg.close()

    def test_sanitize_masks_posix_and_windows_paths(self) -> None:
        self.assertEqual(sanitize(r"C:\Users\Maria\Docs"), r"C:\Users\[usuario]\Docs")
        self.assertEqual(sanitize("/home/joao/repo"), "/home/[usuario]/repo")


if __name__ == "__main__":
    unittest.main()
