from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Architecture(StrEnum):
    ARM64 = "arm64-v8a"
    UNIVERSAL = "universal"


class RunStatus(StrEnum):
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"
    DEMO = "demo"


class CheckStatus(StrEnum):
    READY = "ready"
    MISSING = "missing"
    INCOMPATIBLE = "incompatible"
    ACTION = "action"
    OPTIONAL = "optional"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ToolCheck:
    key: str
    label: str
    status: CheckStatus
    version: str = ""
    path: str = ""
    source: str = ""
    detail: str = ""
    required: bool = True
    action: str = ""

    @property
    def is_ready(self) -> bool:
        return self.status == CheckStatus.READY or not self.required


@dataclass(frozen=True)
class EnvironmentReport:
    project_root: Path
    project_name: str
    expo_version: str
    package_manager: str
    checks: tuple[ToolCheck, ...]
    disk_free: dict[str, int] = field(default_factory=dict)
    blockers: tuple[str, ...] = ()
    detected_module: str = ""
    application_id: str = ""
    signing_summary: str = "Não detectada"
    compile_sdk: str = ""
    build_tools: str = ""
    ndk_version: str = ""
    windows_long_paths_enabled: bool | None = None

    @property
    def can_build(self) -> bool:
        return not self.blockers and all(check.is_ready for check in self.checks if check.required)


@dataclass(frozen=True)
class BuildRequest:
    attempt_id: str
    project_root: Path
    module: str
    architecture: Architecture
    java_home: Path
    android_sdk: Path
    export_directory: Path
    log_directory: Path
    environment: dict[str, str]
    max_workers: int | None = None
    cmake_parallel_level: int | None = None
    started_at: str = field(default_factory=utc_now)


@dataclass(frozen=True)
class ApkArtifact:
    path: Path
    size_bytes: int
    package_name: str = ""
    version_name: str = ""
    version_code: str = ""
    architectures: tuple[str, ...] = ()
    signature_valid: bool = False
    signature_summary: str = ""
    javascript_bundle_present: bool = False
    validated_at: str = field(default_factory=utc_now)

    @property
    def installable(self) -> bool:
        return self.signature_valid and self.javascript_bundle_present


@dataclass
class BuildRun:
    attempt_id: str
    project_root: Path
    project_name: str
    architecture: Architecture
    status: RunStatus
    started_at: str
    log_path: Path
    exit_code: int | None = None
    ended_at: str = ""
    error_summary: str = ""
    artifacts: list[ApkArtifact] = field(default_factory=list)
    simulated: bool = False
    command_label: str = ""
    process_id: int | None = None

    def to_record(self) -> dict[str, Any]:
        record = asdict(self)
        record["project_root"] = str(self.project_root)
        record["log_path"] = str(self.log_path)
        record["architecture"] = self.architecture.value
        record["status"] = self.status.value
        record["artifacts"] = [
            {
                **asdict(artifact),
                "path": str(artifact.path),
                "architectures": list(artifact.architectures),
            }
            for artifact in self.artifacts
        ]
        return record
