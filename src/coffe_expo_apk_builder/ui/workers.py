from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal

from coffe_expo_apk_builder.config import UserPreferences
from coffe_expo_apk_builder.infrastructure.logging_setup import sanitize
from coffe_expo_apk_builder.services.adb_service import list_devices
from coffe_expo_apk_builder.services.apk_service import validate_apk
from coffe_expo_apk_builder.services.environment_service import diagnose


class DiagnosisWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        project_root: Path,
        preferences: UserPreferences,
        managed_cache: Path,
        export_directory: Path,
        managed_toolchains: Path | None = None,
    ) -> None:
        super().__init__()
        self.project_root = project_root
        self.preferences = preferences
        self.managed_cache = managed_cache
        self.export_directory = export_directory
        self.managed_toolchains = managed_toolchains

    def run(self) -> None:
        try:
            self.completed.emit(
                diagnose(
                    self.project_root,
                    self.preferences,
                    self.managed_cache,
                    self.export_directory,
                    self.managed_toolchains,
                )
            )
        except Exception as error:  # noqa: BLE001 - Never let an exception escape QThread.run()
            self.failed.emit(sanitize(str(error) or type(error).__name__))


class DevicesWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, adb: Path) -> None:
        super().__init__()
        self.adb = adb

    def run(self) -> None:
        try:
            self.completed.emit(list_devices(self.adb))
        except Exception as error:  # noqa: BLE001 - Never let an exception escape QThread.run()
            self.failed.emit(sanitize(str(error) or type(error).__name__))


class ValidationWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, apk: Path, android_sdk: Path) -> None:
        super().__init__()
        self.apk = apk
        self.android_sdk = android_sdk

    def run(self) -> None:
        try:
            self.completed.emit(validate_apk(self.apk, self.android_sdk))
        except Exception as error:  # noqa: BLE001 - Never let an exception escape QThread.run()
            self.failed.emit(sanitize(str(error) or type(error).__name__))
