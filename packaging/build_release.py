"""Release builder for Coffee Expo Apk Builder (assets generation + PyInstaller + Inno Setup + SHA256SUMS.txt)."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
PACKAGING_DIR = ROOT_DIR / "packaging"
DIST_RELEASE_DIR = ROOT_DIR / "dist" / "release"


def _find_iscc() -> Path | None:
    on_path = shutil.which("ISCC.exe") or shutil.which("iscc")
    if on_path:
        return Path(on_path)
    candidates = (
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Inno Setup 6" / "ISCC.exe",
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _write_sha256_sums(release_dir: Path) -> Path:
    lines: list[str] = []
    for item in sorted(release_dir.iterdir()):
        if not item.is_file() or item.name.casefold() == "sha256sums.txt":
            continue
        digest = hashlib.sha256()
        with item.open("rb") as stream:
            while True:
                chunk = stream.read(1024 * 128)
                if not chunk:
                    break
                digest.update(chunk)
        lines.append(f"{digest.hexdigest().lower()}  {item.name}")
    manifest = release_dir / "SHA256SUMS.txt"
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Coffee Expo Apk Builder installer assets and Windows release.")
    parser.add_argument(
        "--assets-only",
        action="store_true",
        help="Generate only .ico and wizard .bmp assets without compiling PyInstaller or Inno Setup.",
    )
    args = parser.parse_args()

    sys.path.insert(0, str(PACKAGING_DIR))
    from generate_installer_assets import generate_all

    generated = generate_all()
    print("Ativos gerados com sucesso:")
    for key, path in generated.items():
        print(f"  - {key}: {path}")

    if args.assets_only:
        return 0

    spec_path = PACKAGING_DIR / "coffee_expo_apk_builder.spec"
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", str(spec_path)],
        cwd=str(ROOT_DIR),
        check=True,
    )

    iscc = _find_iscc()
    if iscc is None:
        raise FileNotFoundError("Inno Setup 6 (ISCC.exe) não encontrado no sistema.")

    subprocess.run([str(iscc), str(PACKAGING_DIR / "installer.iss")], cwd=str(PACKAGING_DIR), check=True)
    DIST_RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    sums_path = _write_sha256_sums(DIST_RELEASE_DIR)
    print(f"Manifesto SHA-256 gerado: {sums_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
