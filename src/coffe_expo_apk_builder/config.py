from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path

from PySide6.QtCore import QStandardPaths


@dataclass
class UserPreferences:
    java_home: str = ""
    android_sdk: str = ""
    export_directory: str = ""
    toolchains_directory: str = ""
    theme: str = "dark"
    architecture: str = "arm64-v8a"
    reduced_motion: bool = False


@dataclass(frozen=True)
class StoragePaths:
    root: Path
    logs: Path
    apk_exports: Path
    gradle_cache: Path
    database: Path
    preferences: Path
    toolchains: Path | None = None

    @property
    def toolchains_dir(self) -> Path:
        return self.toolchains or (self.root / "toolchains")

    @classmethod
    def resolve(cls) -> "StoragePaths":
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
        root = Path(base) if base else Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Coffe Expo Apk Builder"
        return cls(
            root,
            root / "logs",
            root / "APKs",
            root / "gradle-cache",
            root / "history.sqlite3",
            root / "preferences.json",
            root / "toolchains",
        )

    def ensure(self) -> None:
        self.logs.mkdir(parents=True, exist_ok=True)
        self.apk_exports.mkdir(parents=True, exist_ok=True)
        self.gradle_cache.mkdir(parents=True, exist_ok=True)
        self.toolchains_dir.mkdir(parents=True, exist_ok=True)


class PreferencesStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> UserPreferences:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            allowed = UserPreferences.__dataclass_fields__
            return UserPreferences(**{key: value for key, value in data.items() if key in allowed})
        except (OSError, ValueError, TypeError):
            return UserPreferences()

    def save(self, preferences: UserPreferences) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix="preferences-", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(asdict(preferences), stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
