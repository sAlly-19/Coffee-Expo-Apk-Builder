from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, Signal

from coffe_expo_apk_builder.infrastructure.logging_setup import log_event, sanitize

GITHUB_REPO = "sAlly-19/Coffee-Expo-Apk-Builder"
GITHUB_RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
GITHUB_RELEASES_WEB = f"https://github.com/{GITHUB_REPO}/releases"

_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$", re.IGNORECASE)
_SHA256_LINE_RE = re.compile(r"^([a-fA-F0-9]{64})\s+[* ]?(.+?)\s*$")


@dataclass(frozen=True)
class ReleaseInfo:
    current_version: str
    latest_version: str
    tag_name: str
    title: str
    notes: str
    html_url: str
    published_at: str
    installer_name: str
    installer_url: str
    installer_size: int
    checksum_url: str
    update_available: bool
    compatible: bool


def parse_semver(raw: str) -> tuple[int, int, int]:
    """Parse a SemVer string such as 'v1.2.3' into (1, 2, 3)."""
    match = _SEMVER_RE.match((raw or "").strip())
    if not match:
        raise ValueError(f"Versão SemVer inválida: {raw!r}")
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def is_newer_version(latest: str, current: str) -> bool:
    """Return True when latest SemVer is strictly greater than current SemVer."""
    return parse_semver(latest) > parse_semver(current)


def parse_sha256_sums(content: str, filename: str) -> str | None:
    """Extract the expected lowercase SHA-256 hex digest for filename from SHA256SUMS.txt."""
    target = Path(filename).name.casefold()
    for raw_line in (content or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = _SHA256_LINE_RE.match(line)
        if not match:
            continue
        digest, listed = match.group(1).lower(), Path(match.group(2).strip()).name.casefold()
        if listed == target:
            return digest
    return None


def verify_file_sha256(path: Path, expected_hex: str) -> bool:
    """Compute SHA-256 of path and compare in lowercase against expected_hex."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(1024 * 128)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest().lower() == (expected_hex or "").strip().lower()


def _require_https(url: str) -> str:
    clean = (url or "").strip()
    if clean and not clean.lower().startswith("https://"):
        raise ValueError("Apenas URLs HTTPS oficiais são permitidas para atualizações.")
    return clean


def parse_github_release_payload(payload: dict, current_version: str) -> ReleaseInfo:
    """Parse a GitHub Releases API JSON payload into ReleaseInfo with compatibility and checksum info."""
    tag_name = str(payload.get("tag_name") or "").strip()
    latest_version = tag_name.lstrip("vV") if tag_name else str(current_version)
    title = str(payload.get("name") or tag_name or f"v{latest_version}").strip()
    notes = sanitize(str(payload.get("body") or "").strip())
    html_url = str(payload.get("html_url") or GITHUB_RELEASES_WEB).strip()
    if html_url and not html_url.lower().startswith("https://"):
        html_url = GITHUB_RELEASES_WEB
    published_at = str(payload.get("published_at") or "").strip()

    assets = payload.get("assets") or []
    installer_asset: dict | None = None
    checksum_asset: dict | None = None
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        lowered = name.casefold()
        if lowered == "sha256sums.txt":
            checksum_asset = asset
        elif lowered.startswith("coffee-expo-apk-builder-setup-") and lowered.endswith(".exe"):
            installer_asset = asset
    if installer_asset is None:
        for asset in assets:
            if isinstance(asset, dict) and str(asset.get("name") or "").casefold().endswith(".exe"):
                installer_asset = asset
                break

    installer_name = str(installer_asset.get("name") or "") if installer_asset else ""
    installer_url = _require_https(str(installer_asset.get("browser_download_url") or "")) if installer_asset else ""
    installer_size = int(installer_asset.get("size") or 0) if installer_asset else 0
    checksum_url = _require_https(str(checksum_asset.get("browser_download_url") or "")) if checksum_asset else ""

    update_available = False
    try:
        update_available = is_newer_version(latest_version, current_version)
    except ValueError:
        update_available = False

    compatible = os.name == "nt"
    return ReleaseInfo(
        current_version=current_version,
        latest_version=latest_version,
        tag_name=tag_name or f"v{latest_version}",
        title=title,
        notes=notes,
        html_url=html_url,
        published_at=published_at,
        installer_name=installer_name,
        installer_url=installer_url,
        installer_size=installer_size,
        checksum_url=checksum_url,
        update_available=update_available,
        compatible=compatible,
    )


def fetch_latest_release(
    current_version: str,
    *,
    opener: Callable | None = None,
    timeout: int = 12,
    api_url: str = GITHUB_RELEASES_API,
) -> ReleaseInfo:
    """Query GitHub Releases latest endpoint over HTTPS and return ReleaseInfo."""
    _require_https(api_url)
    open_fn = opener or urllib.request.urlopen
    request = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"Coffee-Expo-Apk-Builder/{current_version}",
        },
    )
    with open_fn(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8", errors="replace"))
    return parse_github_release_payload(payload, current_version)


def download_and_verify_update(
    release: ReleaseInfo,
    updates_dir: Path,
    *,
    progress_cb: Callable[[float, str], None] | None = None,
    cancel_event: threading.Event | None = None,
    opener: Callable | None = None,
    timeout: int = 20,
) -> Path:
    """Download SHA256SUMS.txt + release installer over HTTPS and validate SHA-256 before returning path."""
    if not release.compatible:
        raise RuntimeError("Instalador de atualização disponível apenas para Windows.")
    if not release.installer_url or not release.installer_name:
        raise RuntimeError("A release selecionada não possui instalador Windows (.exe).")
    if not release.checksum_url:
        raise RuntimeError("SHA256SUMS.txt ausente na release oficial; download bloqueado por segurança.")

    _require_https(release.checksum_url)
    _require_https(release.installer_url)
    open_fn = opener or urllib.request.urlopen

    if progress_cb:
        progress_cb(4.0, "Baixando manifesto SHA256SUMS.txt...")

    sum_req = urllib.request.Request(
        release.checksum_url,
        headers={"User-Agent": f"Coffee-Expo-Apk-Builder/{release.current_version}"},
    )
    with open_fn(sum_req, timeout=timeout) as resp:
        sums_text = resp.read().decode("utf-8", errors="replace")

    expected_sha = parse_sha256_sums(sums_text, release.installer_name)
    if not expected_sha:
        raise ValueError(f"Checksum SHA-256 para {release.installer_name} não encontrado em SHA256SUMS.txt.")

    updates_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(release.installer_name).name
    target = updates_dir / safe_name
    part = updates_dir / f"{safe_name}.part"
    if part.exists():
        part.unlink()

    dl_req = urllib.request.Request(
        release.installer_url,
        headers={"User-Agent": f"Coffee-Expo-Apk-Builder/{release.current_version}"},
    )
    downloaded = 0
    try:
        with open_fn(dl_req, timeout=timeout) as resp, part.open("wb") as out:
            header_len = 0
            try:
                header_len = int(resp.headers.get("Content-Length") or 0)
            except (AttributeError, TypeError, ValueError):
                header_len = 0
            total = header_len or release.installer_size or 0
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise InterruptedError("Download cancelado pelo usuário.")
                chunk = resp.read(1024 * 64)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if progress_cb and total > 0:
                    pct = 8.0 + min(84.0, (downloaded / total) * 84.0)
                    progress_cb(
                        pct,
                        f"Baixando {safe_name}: {downloaded / (1024 * 1024):.1f} / {total / (1024 * 1024):.1f} MB",
                    )

        if progress_cb:
            progress_cb(94.0, "Validando assinatura SHA-256 do instalador...")
        if not verify_file_sha256(part, expected_sha):
            raise ValueError("Falha na verificação SHA-256: o arquivo baixado não corresponde ao checksum oficial.")

        os.replace(part, target)
        if progress_cb:
            progress_cb(100.0, f"Checksum SHA-256 validado ({expected_sha[:12]}...).")
        return target
    except Exception:
        if part.exists():
            try:
                part.unlink()
            except OSError:
                pass
        raise


class UpdateCheckWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, current_version: str, logger: logging.Logger) -> None:
        super().__init__()
        self.current_version = current_version
        self.logger = logger

    def run(self) -> None:
        try:
            info = fetch_latest_release(self.current_version)
            log_event(
                self.logger,
                logging.INFO,
                "update.check_completed",
                operation="update_check",
                status="available" if info.update_available else "up_to_date",
                current=self.current_version,
                latest=info.latest_version,
            )
            self.completed.emit(info)
        except urllib.error.HTTPError as err:
            if err.code == 404:
                msg = "Nenhuma release publicada no GitHub para comparação ainda."
            else:
                msg = sanitize(f"Falha HTTP {err.code} ao consultar releases do GitHub.")
            log_event(self.logger, logging.WARNING, "update.check_failed", operation="update_check", status="failed", error=msg)
            self.failed.emit(msg)
        except Exception as err:  # noqa: BLE001 - Never let exceptions escape QThread.run()
            msg = sanitize(str(err) or type(err).__name__)
            log_event(self.logger, logging.WARNING, "update.check_failed", operation="update_check", status="failed", error=msg)
            self.failed.emit(msg)


class UpdateDownloadWorker(QThread):
    progress = Signal(float, str)
    completed = Signal(object)

    def __init__(self, release: ReleaseInfo, updates_dir: Path, logger: logging.Logger) -> None:
        super().__init__()
        self.release = release
        self.updates_dir = updates_dir
        self.logger = logger
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            log_event(
                self.logger,
                logging.INFO,
                "update.download_started",
                operation="update_download",
                status="started",
                target_version=self.release.latest_version,
                asset=self.release.installer_name,
            )
            path = download_and_verify_update(
                self.release,
                self.updates_dir,
                progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
                cancel_event=self._cancel_event,
            )
            log_event(
                self.logger,
                logging.INFO,
                "update.checksum_verified",
                operation="update_download",
                status="verified",
                target_version=self.release.latest_version,
                filename=path.name,
            )
            self.completed.emit({"success": True, "path": str(path), "cancelled": False, "error": ""})
        except InterruptedError as err:
            log_event(self.logger, logging.WARNING, "update.download_cancelled", operation="update_download", status="cancelled")
            self.completed.emit({"success": False, "path": "", "cancelled": True, "error": sanitize(str(err))})
        except Exception as err:  # noqa: BLE001 - Never let exceptions escape QThread.run()
            msg = sanitize(str(err) or type(err).__name__)
            log_event(self.logger, logging.ERROR, "update.download_failed", operation="update_download", status="failed", error=msg)
            self.completed.emit({"success": False, "path": "", "cancelled": False, "error": msg})
