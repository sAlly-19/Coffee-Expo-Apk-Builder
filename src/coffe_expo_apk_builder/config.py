from __future__ import annotations

import ctypes
import json
import os
import shutil
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path

from PySide6.QtCore import QStandardPaths


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def detect_total_ram_gb() -> float:
    """Return physical RAM size in gigabytes on Windows, or 0.0 when unavailable."""
    if os.name != "nt":
        return 0.0
    try:
        status = _MemoryStatusEx()
        status.dwLength = ctypes.sizeof(_MemoryStatusEx)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return round(status.ullTotalPhys / (1024**3), 2)
    except (AttributeError, OSError):
        return 0.0
    return 0.0


def resolve_build_parallelism(memory_mode: str, total_ram_gb: float | None = None) -> tuple[int | None, int | None]:
    """Compute (gradle_max_workers, cmake_parallel_level) for stable native C++ compilation."""
    mode = (memory_mode or "auto").strip().lower()
    if mode == "low":
        return (1, 1)
    if mode == "standard":
        return (None, None)
    ram = detect_total_ram_gb() if total_ram_gb is None else total_ram_gb
    if 0 < ram <= 16.5:
        return (2, 2)
    return (None, None)


@dataclass
class UserPreferences:
    java_home: str = ""
    android_sdk: str = ""
    export_directory: str = ""
    toolchains_directory: str = ""
    gradle_cache_directory: str = ""
    theme: str = "dark"
    architecture: str = "arm64-v8a"
    reduced_motion: bool = False
    memory_mode: str = "auto"
    auto_check_updates: bool = True


@dataclass(frozen=True)
class StoragePaths:
    root: Path
    logs: Path
    apk_exports: Path
    gradle_cache: Path
    database: Path
    preferences: Path
    toolchains: Path | None = None
    updates: Path | None = None

    @property
    def updates_dir(self) -> Path:
        return self.updates or (self.root / "updates")

    @property
    def legacy_toolchains_dir(self) -> Path:
        return self.root / "toolchains"

    @property
    def legacy_gradle_cache_dir(self) -> Path:
        return self.root / "gradle-cache"

    @property
    def toolchains_dir(self) -> Path:
        return self.toolchains or (self.root / "toolchains")

    @classmethod
    def resolve(cls) -> "StoragePaths":
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
        root = Path(base) if base else Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Coffe Expo Apk Builder"
        if os.name == "nt":
            local_base = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
            toolchains = local_base / "CoffeApkBuilder" / "toolchains"
            gradle_cache = resolve_default_gradle_cache(local_base)
        else:
            toolchains = root / "toolchains"
            gradle_cache = root / "gradle-cache"
        return cls(
            root,
            root / "logs",
            root / "APKs",
            gradle_cache,
            root / "history.sqlite3",
            root / "preferences.json",
            toolchains,
        )

    def ensure(self) -> None:
        self.logs.mkdir(parents=True, exist_ok=True)
        self.apk_exports.mkdir(parents=True, exist_ok=True)
        self.gradle_cache.mkdir(parents=True, exist_ok=True)
        self.toolchains_dir.mkdir(parents=True, exist_ok=True)
        self.updates_dir.mkdir(parents=True, exist_ok=True)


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


def is_directory_writable(target: Path) -> bool:
    """Return True when target can be created and written without administrator privileges."""
    existed = target.exists()
    try:
        target.mkdir(parents=True, exist_ok=True)
        fd, probe_file = tempfile.mkstemp(prefix=".coffe-write-test-", dir=target)
        os.close(fd)
        os.unlink(probe_file)
        if not existed:
            try:
                target.rmdir()
            except OSError:
                pass
        return True
    except OSError:
        return False


def _cache_has_existing_data(cache_dir: Path) -> bool:
    if not cache_dir.is_dir():
        return False
    if (cache_dir / "caches").is_dir() or (cache_dir / "wrapper").is_dir():
        return True
    try:
        return any(cache_dir.iterdir())
    except OSError:
        return False


def resolve_default_gradle_cache(local_base: Path, *, probe_fn=None) -> Path:
    """Prefer C:\\cg on Windows to prevent MAX_PATH (260 chars), preserving existing %LOCALAPPDATA%\\cg or falling back if unwritable."""
    fallback = local_base / "cg"
    preferred = Path("C:/cg")
    if _cache_has_existing_data(fallback) and not _cache_has_existing_data(preferred):
        return fallback
    probe = probe_fn or is_directory_writable
    if probe(preferred):
        return preferred
    return fallback


def preferred_short_gradle_cache(project_root: Path | None = None, *, probe_fn=None) -> Path | None:
    """Return the shortest writable root cache directory (C:\\cg or <ProjectDrive>:\\cg), or None when unwritable."""
    if os.name != "nt":
        return None
    probe = probe_fn or is_directory_writable
    candidates: list[Path] = [Path("C:/cg")]
    if project_root is not None:
        drive = (project_root.drive or "").strip()
        if len(drive) >= 2 and drive.upper() != "C:":
            candidates.append(Path(f"{drive}/cg"))
    for candidate in candidates:
        if probe(candidate):
            return candidate
    return None


def migrate_legacy_toolchains(storage: StoragePaths, preferences: UserPreferences, store: PreferencesStore) -> bool:
    """Move managed toolchains out of space-containing legacy folder and update saved paths."""
    if preferences.toolchains_directory:
        return False
    legacy = storage.legacy_toolchains_dir
    target = storage.toolchains_dir
    if legacy == target or not legacy.is_dir():
        return False

    moved_or_updated = False
    target.mkdir(parents=True, exist_ok=True)
    for child_name in ("jdk-17", "android-sdk"):
        src = legacy / child_name
        dst = target / child_name
        if src.is_dir() and not dst.exists():
            try:
                shutil.move(str(src), str(dst))
                moved_or_updated = True
            except OSError:
                continue

    prefs_changed = False
    for attr in ("java_home", "android_sdk"):
        raw = getattr(preferences, attr, "")
        if not raw:
            continue
        try:
            rel = Path(raw).relative_to(legacy)
        except ValueError:
            continue
        new_path = target / rel
        if new_path.exists():
            setattr(preferences, attr, str(new_path))
            prefs_changed = True

    if prefs_changed:
        store.save(preferences)
        return True
    return moved_or_updated


def migrate_legacy_gradle_cache(storage: StoragePaths, preferences: UserPreferences) -> bool:
    """Move legacy spaced gradle-cache into the shorter default folder to avoid Windows MAX_PATH failures."""
    if preferences.gradle_cache_directory:
        return False
    legacy = storage.legacy_gradle_cache_dir
    target = storage.gradle_cache
    if legacy == target or not legacy.is_dir():
        return False

    moved_any = False
    target.mkdir(parents=True, exist_ok=True)
    for child in list(legacy.iterdir()):
        dst = target / child.name
        if dst.exists():
            continue
        try:
            shutil.move(str(child), str(dst))
            moved_any = True
        except OSError:
            continue
    try:
        if not any(legacy.iterdir()):
            legacy.rmdir()
    except OSError:
        pass
    return moved_any
