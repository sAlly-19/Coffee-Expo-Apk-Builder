from __future__ import annotations

import re
import shutil
import subprocess
import zipfile
from pathlib import Path

from coffe_expo_apk_builder.domain.models import ApkArtifact
from coffe_expo_apk_builder.infrastructure.processes import command_for


ANDROID_ARCHES = {"arm64-v8a", "armeabi-v7a", "x86", "x86_64"}


def validate_apk(path: Path, android_sdk: Path) -> ApkArtifact:
    if not path.is_file() or path.suffix.casefold() != ".apk":
        raise ValueError("O arquivo selecionado não é um APK existente.")
    try:
        with zipfile.ZipFile(path) as package:
            names = package.namelist()
            bundle = any(name in {"assets/index.android.bundle", "assets/index.android.bundle.hbc"} for name in names)
            architectures = tuple(sorted({name.split("/")[1] for name in names if name.startswith("lib/") and len(name.split("/")) > 2 and name.split("/")[1] in ANDROID_ARCHES}))
    except (OSError, zipfile.BadZipFile) as error:
        raise ValueError(f"O APK não pôde ser lido: {error}") from error

    build_tools = android_sdk / "build-tools"
    signers = sorted(build_tools.glob("*/apksigner.bat")) + sorted(build_tools.glob("*/apksigner.exe"))
    aapt_tools = sorted(build_tools.glob("*/aapt.exe")) + sorted(build_tools.glob("*/aapt.bat"))
    valid_signature = False
    signature_summary = "Ferramenta apksigner não disponível"
    if signers:
        result = subprocess.run(command_for(signers[-1], ["verify", "--verbose", str(path)]), capture_output=True, text=True, errors="replace", timeout=30, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        valid_signature = result.returncode == 0 and "Verifies" in (result.stdout + result.stderr)
        signature_summary = "Assinatura válida" if valid_signature else "Assinatura inválida ou não verificável"

    package_name = version_name = version_code = ""
    if aapt_tools:
        result = subprocess.run(command_for(aapt_tools[-1], ["dump", "badging", str(path)]), capture_output=True, text=True, errors="replace", timeout=30, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        output = result.stdout + "\n" + result.stderr
        match = re.search(r"package: name='([^']+)' versionCode='([^']*)' versionName='([^']*)'", output)
        if match:
            package_name, version_code, version_name = match.groups()
    return ApkArtifact(path, path.stat().st_size, package_name, version_name, version_code, architectures, valid_signature, signature_summary, bundle)


def free_export_path(directory: Path, source_name: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    name = Path(source_name).name
    candidate = directory / name
    sequence = 2
    while candidate.exists():
        candidate = directory / f"{Path(name).stem} ({sequence}){Path(name).suffix}"
        sequence += 1
    return candidate


def export_apk(artifact: ApkArtifact, destination: Path) -> Path:
    if not artifact.path.is_file() or artifact.path.suffix.casefold() != ".apk":
        raise ValueError("O APK não está mais disponível no caminho validado.")
    target = free_export_path(destination, artifact.path.name)
    shutil.copy2(artifact.path, target)
    return target
