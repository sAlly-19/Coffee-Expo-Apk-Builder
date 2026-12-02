from __future__ import annotations

import hashlib
import http.client
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, Signal

from coffe_expo_apk_builder.domain.models import CheckStatus, EnvironmentReport
from coffe_expo_apk_builder.infrastructure.logging_setup import log_event, sanitize, strip_ansi
from coffe_expo_apk_builder.infrastructure.processes import child_environment, command_for, stop_process_tree


ADOPTIUM_JDK17_API = "https://api.adoptium.net/v3/assets/latest/17/hotspot?architecture=x64&image_type=jdk&os=windows"
GOOGLE_REPO_XML = "https://dl.google.com/android/repository/repository2-3.xml"
GOOGLE_REPO_BASE = "https://dl.google.com/android/repository/"
ALLOWED_DOWNLOAD_HOSTS = {
    "api.adoptium.net",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "dl.google.com",
}
VALID_PACKAGE_RE = re.compile(r"^(?:platform-tools|platforms;android-\d+|build-tools;[0-9.]+|ndk;[0-9.]+)$")


@dataclass(frozen=True)
class ProvisionItem:
    key: str
    label: str
    detail: str
    estimated_mb: int


@dataclass(frozen=True)
class ProvisionPlan:
    toolchains_root: Path
    need_jdk: bool
    need_cmdline_tools: bool
    sdk_packages: tuple[str, ...]
    existing_jdk_home: Path | None
    existing_sdk_root: Path | None
    items: tuple[ProvisionItem, ...]
    total_estimated_mb: int
    free_space_bytes: int

    @property
    def has_work(self) -> bool:
        return bool(self.items)

    @property
    def needs_android_license(self) -> bool:
        return self.need_cmdline_tools or bool(self.sdk_packages)

    @property
    def has_enough_space(self) -> bool:
        required_mb = max(700, int(self.total_estimated_mb * 2.2))
        return (self.free_space_bytes / (1024 * 1024)) >= required_mb


def _validate_https_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() != "https" or parsed.netloc.lower() not in ALLOWED_DOWNLOAD_HOSTS:
        raise ValueError(f"URL de download não autorizada: {parsed.scheme}://{parsed.netloc}")
    return url


def build_provision_plan(report: EnvironmentReport, toolchains_root: Path) -> ProvisionPlan:
    """Compute what official tools and SDK packages are missing or incompatible."""
    checks = {c.key: c for c in report.checks}
    jdk_check = checks.get("jdk")
    sdk_check = checks.get("sdk")
    sdkmanager_check = checks.get("sdkmanager")
    platform_check = checks.get("platform")
    build_tools_check = checks.get("build-tools")
    ndk_check = checks.get("ndk")

    need_jdk = jdk_check is None or jdk_check.status != CheckStatus.READY
    existing_jdk = Path(jdk_check.path).parent.parent if (jdk_check and jdk_check.status == CheckStatus.READY and jdk_check.path) else None

    sdk_ready = bool(sdk_check and sdk_check.status == CheckStatus.READY and sdk_check.path)
    target_sdk_root = Path(sdk_check.path) if sdk_ready else (toolchains_root / "android-sdk")
    cmdline_on_disk = (
        bool(list((target_sdk_root / "cmdline-tools").glob("*/bin/sdkmanager.bat")))
        if target_sdk_root.is_dir()
        else False
    )
    if not sdk_ready:
        need_cmdline_tools = not cmdline_on_disk
    elif need_jdk:
        need_cmdline_tools = not cmdline_on_disk
    else:
        need_cmdline_tools = sdkmanager_check is None or sdkmanager_check.status != CheckStatus.READY

    packages: list[str] = []
    if not sdk_ready or not (target_sdk_root / "platform-tools" / "adb.exe").is_file():
        packages.append("platform-tools")

    expo_match = re.search(r"(\d+)", report.expo_version or "")
    expo_major = int(expo_match.group(1)) if expo_match else 0
    default_sdk = "36" if expo_major >= 55 else "35"

    compile_sdk = report.compile_sdk
    if not compile_sdk and platform_check and platform_check.version.startswith("android-"):
        compile_sdk = platform_check.version.removeprefix("android-")
    if not compile_sdk:
        compile_sdk = default_sdk

    if (not sdk_ready) or (platform_check is None or platform_check.status != CheckStatus.READY):
        pkg = f"platforms;android-{compile_sdk}"
        if VALID_PACKAGE_RE.fullmatch(pkg):
            packages.append(pkg)

    build_tools_ver = report.build_tools
    if not build_tools_ver and build_tools_check and re.fullmatch(r"[0-9.]+", build_tools_check.version):
        build_tools_ver = build_tools_check.version
    if not build_tools_ver:
        build_tools_ver = "36.0.0" if int(compile_sdk) >= 36 else "35.0.0"

    if (not sdk_ready) or (build_tools_check is None or build_tools_check.status != CheckStatus.READY):
        pkg = f"build-tools;{build_tools_ver}"
        if VALID_PACKAGE_RE.fullmatch(pkg):
            packages.append(pkg)

    if report.ndk_version and (not sdk_ready or (ndk_check is not None and ndk_check.status != CheckStatus.READY)):
        pkg = f"ndk;{report.ndk_version}"
        if VALID_PACKAGE_RE.fullmatch(pkg):
            packages.append(pkg)

    dedup_packages = tuple(dict.fromkeys(packages))
    items: list[ProvisionItem] = []
    if need_jdk:
        items.append(ProvisionItem("jdk", "JDK 17 LTS (Eclipse Temurin)", "Portátil · OpenJDK oficial x64 (~195 MB)", 195))
    if need_cmdline_tools:
        items.append(ProvisionItem("cmdline-tools", "Android SDK Command-Line Tools", "Oficial Google · sdkmanager (~145 MB)", 145))
    for pkg in dedup_packages:
        if pkg == "platform-tools":
            items.append(ProvisionItem(pkg, "Android Platform-Tools (ADB)", "Ferramentas de plataforma e ADB (~18 MB)", 18))
        elif pkg.startswith("platforms;"):
            items.append(ProvisionItem(pkg, f"Plataforma {pkg.split(';', 1)[1]}", "API Android exigida pelo projeto (~75 MB)", 75))
        elif pkg.startswith("build-tools;"):
            items.append(ProvisionItem(pkg, f"Build Tools {pkg.split(';', 1)[1]}", "aapt2, apksigner e empacotamento (~65 MB)", 65))
        elif pkg.startswith("ndk;"):
            items.append(ProvisionItem(pkg, f"Android NDK {pkg.split(';', 1)[1]}", "Compilação nativa C/C++ (~850 MB)", 850))

    total_mb = sum(item.estimated_mb for item in items)
    try:
        anchor = toolchains_root if toolchains_root.exists() else toolchains_root.anchor or toolchains_root.parent
        free_bytes = shutil.disk_usage(anchor).free
    except OSError:
        free_bytes = 0

    return ProvisionPlan(
        toolchains_root=toolchains_root,
        need_jdk=need_jdk,
        need_cmdline_tools=need_cmdline_tools,
        sdk_packages=dedup_packages,
        existing_jdk_home=existing_jdk,
        existing_sdk_root=target_sdk_root,
        items=tuple(items),
        total_estimated_mb=total_mb,
        free_space_bytes=free_bytes,
    )


def fetch_temurin_jdk17_asset(opener: Callable[..., object] = urllib.request.urlopen) -> tuple[str, str, str, int]:
    """Query Adoptium API for Windows x64 Temurin JDK 17 zip + SHA-256."""
    req = urllib.request.Request(_validate_https_url(ADOPTIUM_JDK17_API), headers={"User-Agent": "CoffeExpoApkBuilder/0.1"})
    with opener(req, timeout=25) as resp:  # type: ignore[call-arg]
        data = json.loads(resp.read().decode("utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("Resposta inesperada da API Adoptium para JDK 17.")
    binary = data[0].get("binary", {})
    pkg = binary.get("package", {})
    url = _validate_https_url(str(pkg.get("link", "")))
    checksum = str(pkg.get("checksum", "")).strip().lower()
    size = int(pkg.get("size", 0) or 0)
    version = str(data[0].get("version", {}).get("semver", "17"))
    if not checksum:
        raise ValueError("Checksum SHA-256 ausente nos metadados do JDK 17.")
    return url, checksum, version, size


def parse_cmdline_tools_xml(xml_bytes: bytes) -> tuple[str, str, str, int]:
    """Parse Google's repository2-3.xml to locate latest Windows cmdline-tools archive + checksum."""
    root = ET.fromstring(xml_bytes)
    best_rev: tuple[int, ...] = ()
    best_match: tuple[str, str, str, int] | None = None

    for pkg in root.findall(".//remotePackage"):
        path_attr = pkg.attrib.get("path", "")
        if not path_attr.startswith("cmdline-tools;"):
            continue
        rev_node = pkg.find("./revision")
        if rev_node is not None:
            nums = []
            for tag in ("major", "minor", "micro"):
                node = rev_node.find(tag)
                if node is not None and node.text and node.text.isdigit():
                    nums.append(int(node.text))
            rev_tuple = tuple(nums) if nums else (0,)
        else:
            rev_tuple = (0,)
        if path_attr == "cmdline-tools;latest":
            rev_tuple = (999999,) + rev_tuple

        for archive in pkg.findall(".//archives/archive"):
            host_os = archive.findtext("host-os")
            if host_os != "windows":
                continue
            complete = archive.find("complete")
            if complete is None:
                continue
            url_part = (complete.findtext("url") or "").strip()
            checksum_node = complete.find("checksum")
            checksum = (checksum_node.text or "").strip().lower() if checksum_node is not None else ""
            algo = checksum_node.attrib.get("type", "sha1").lower() if checksum_node is not None else "sha1"
            size = int(complete.findtext("size") or 0)
            if not url_part or not checksum:
                continue
            full_url = url_part if url_part.startswith("https://") else urllib.parse.urljoin(GOOGLE_REPO_BASE, url_part)
            _validate_https_url(full_url)
            if rev_tuple >= best_rev:
                best_rev = rev_tuple
                best_match = (full_url, checksum, algo, size)

    if best_match is None:
        raise ValueError("Pacote Windows do Android Command-Line Tools não encontrado no repositório oficial.")
    return best_match


def verify_checksum(file_path: Path, expected_hex: str, algorithm: str = "sha256") -> None:
    """Verify cryptographic hash of a downloaded archive before extraction."""
    algo = algorithm.lower().strip()
    if algo not in {"sha1", "sha256", "sha512"}:
        raise ValueError(f"Algoritmo de verificação não suportado: {algorithm}")
    digest = hashlib.new(algo)
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 256), b""):
            digest.update(chunk)
    actual = digest.hexdigest().lower()
    if actual != expected_hex.lower():
        raise ValueError(f"Checksum inválido para {file_path.name}: esperado {expected_hex[:12]}..., obtido {actual[:12]}...")


def safe_extract_zip(zip_path: Path, destination: Path) -> None:
    """Extract zip archive while preventing zip-slip directory traversal."""
    destination.mkdir(parents=True, exist_ok=True)
    dest_resolved = destination.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            member_path = (dest_resolved / info.filename).resolve()
            if not member_path.is_relative_to(dest_resolved):
                raise ValueError(f"Entrada insegura detectada no arquivo zip: {info.filename}")
        zf.extractall(dest_resolved)


def locate_java_home(jdk_root: Path) -> Path:
    """Resolve the folder containing bin/java.exe inside an extracted JDK tree."""
    if (jdk_root / "bin" / "java.exe").is_file():
        return jdk_root
    if jdk_root.is_dir():
        for child in jdk_root.iterdir():
            if child.is_dir() and (child / "bin" / "java.exe").is_file():
                return child
    raise ValueError("java.exe não encontrado após extração do JDK 17.")


def normalize_cmdline_tools_dir(extract_root: Path, sdk_root: Path) -> Path:
    """Ensure extracted Google cmdline-tools reside cleanly under <sdk_root>/cmdline-tools/latest."""
    target_latest = sdk_root / "cmdline-tools" / "latest"
    if target_latest.exists():
        shutil.rmtree(target_latest)
    target_latest.parent.mkdir(parents=True, exist_ok=True)

    source_dir = extract_root / "cmdline-tools"
    if not source_dir.is_dir():
        candidates = [p for p in extract_root.iterdir() if p.is_dir() and (p / "bin" / "sdkmanager.bat").is_file()]
        if not candidates:
            raise ValueError("Estrutura esperada de cmdline-tools não encontrada após extração.")
        source_dir = candidates[0]
    shutil.move(str(source_dir), str(target_latest))
    sdkmanager_bat = target_latest / "bin" / "sdkmanager.bat"
    if not sdkmanager_bat.is_file():
        raise ValueError("sdkmanager.bat não encontrado em cmdline-tools/latest/bin.")
    return sdkmanager_bat


class ToolchainProvisionWorker(QThread):
    """Downloads, verifies, extracts, and configures JDK 17 and Android SDK tools outside the UI thread."""

    step_changed = Signal(str)
    progress_changed = Signal(float, str)
    item_status_changed = Signal(str, str)
    output = Signal(str)
    completed = Signal(dict)

    def __init__(
        self,
        plan: ProvisionPlan,
        destination_root: Path,
        license_accepted: bool,
        logger: logging.Logger,
        log_directory: Path | None = None,
    ) -> None:
        super().__init__()
        self.plan = plan
        self.destination_root = destination_root
        self.license_accepted = license_accepted
        self.logger = logger
        self._cancel = threading.Event()
        self._active_proc: subprocess.Popen[str] | None = None
        self.correlation_id = uuid.uuid4().hex[:12]
        self.log_path = (log_directory / f"provision-{self.correlation_id}.log") if log_directory else None
        self._last_output_key = ""

    def _emit_output(self, text: str) -> None:
        clean = sanitize(strip_ansi(text)).strip()
        if not clean:
            return
        dedup_key = re.sub(r"\[[#=\.\-\s]+\]", "[bar]", clean)
        if dedup_key == self._last_output_key:
            return
        self._last_output_key = dedup_key
        if self.log_path is not None:
            try:
                self.log_path.parent.mkdir(parents=True, exist_ok=True)
                with self.log_path.open("a", encoding="utf-8", errors="replace") as stream:
                    stream.write(clean + "\n")
                    stream.flush()
            except OSError:
                pass
        self.output.emit(clean)

    def cancel(self) -> None:
        self._cancel.set()
        if self._active_proc is not None:
            threading.Thread(target=stop_process_tree, args=(self._active_proc,), daemon=True).start()

    def _download_file(
        self,
        url: str,
        target_zip: Path,
        expected_size: int,
        base_pct: float,
        span_pct: float,
        label: str,
        opener: Callable[..., object] | None = None,
    ) -> None:
        _validate_https_url(url)
        target_zip.parent.mkdir(parents=True, exist_ok=True)
        part_path = target_zip.with_suffix(".zip.part")
        open_fn = opener or urllib.request.urlopen
        max_attempts = 3
        for attempt in range(1, max_attempts + 1):
            req = urllib.request.Request(url, headers={"User-Agent": "CoffeExpoApkBuilder/0.1"})
            downloaded = 0
            try:
                with open_fn(req, timeout=45) as resp, part_path.open("wb") as out:  # type: ignore[call-arg]
                    total = int(resp.headers.get("Content-Length") or expected_size or 0)
                    while not self._cancel.is_set():
                        chunk = resp.read(1024 * 128)
                        if not chunk:
                            break
                        out.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            ratio = min(1.0, downloaded / total)
                            mb_done = downloaded / (1024 * 1024)
                            mb_total = total / (1024 * 1024)
                            self.progress_changed.emit(
                                base_pct + span_pct * ratio,
                                f"Baixando {label}: {mb_done:.1f} / {mb_total:.1f} MB",
                            )
                if self._cancel.is_set():
                    part_path.unlink(missing_ok=True)
                    raise InterruptedError("Download cancelado pelo usuário.")
                if total > 0 and downloaded < total:
                    raise http.client.IncompleteRead(b"", total - downloaded)
                if downloaded == 0:
                    raise OSError(f"Download vazio recebido para {label}.")
                os.replace(part_path, target_zip)
                return
            except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as err:
                part_path.unlink(missing_ok=True)
                if self._cancel.is_set():
                    raise InterruptedError("Download cancelado pelo usuário.") from err
                if attempt >= max_attempts:
                    raise
                self._emit_output(f"Conexão oscilou ao baixar {label}; tentando novamente (tentativa {attempt + 1}/{max_attempts})...")
                time.sleep(1.5)

    def _run_sdkmanager(self, sdkmanager: Path, sdk_root: Path, java_home: Path, args: list[str], stdin_text: str | None = None) -> int:
        env = child_environment(java_home, sdk_root)
        cmd = command_for(sdkmanager, args)
        self._active_proc = subprocess.Popen(
            cmd,
            cwd=sdk_root,
            env=env,
            stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if stdin_text is not None and self._active_proc.stdin is not None:
            try:
                self._active_proc.stdin.write(stdin_text)
                self._active_proc.stdin.close()
            except OSError:
                pass
        assert self._active_proc.stdout is not None
        for line in self._active_proc.stdout:
            if self._cancel.is_set():
                break
            self._emit_output(line.rstrip())
        code = self._active_proc.wait()
        self._active_proc = None
        return code

    def run(self) -> None:
        started = time.monotonic()
        temp_dir = self.destination_root / ".tmp-downloads"
        java_home = self.plan.existing_jdk_home
        sdk_root = self.plan.existing_sdk_root if (self.plan.existing_sdk_root and self.plan.existing_sdk_root.exists() and not self.plan.need_cmdline_tools) else (self.destination_root / "android-sdk")
        if self.plan.existing_sdk_root and self.plan.existing_sdk_root.exists():
            sdk_root = self.plan.existing_sdk_root

        log_event(
            self.logger,
            logging.INFO,
            "toolchain.provision_started",
            operation="toolchain_provision",
            status="started",
            correlation_id=self.correlation_id,
            need_jdk=self.plan.need_jdk,
            need_cmdline_tools=self.plan.need_cmdline_tools,
            packages=",".join(self.plan.sdk_packages),
        )
        try:
            self.destination_root.mkdir(parents=True, exist_ok=True)
            temp_dir.mkdir(parents=True, exist_ok=True)

            if self.plan.need_jdk:
                self.item_status_changed.emit("jdk", "running")
                self.step_changed.emit("Consultando versão oficial do JDK 17 (Eclipse Temurin)...")
                self.progress_changed.emit(4.0, "Consultando Eclipse Adoptium API...")
                url, sha256_hex, version_lbl, size_bytes = fetch_temurin_jdk17_asset()
                self._emit_output(f"JDK 17 selecionado: Temurin {version_lbl}")
                jdk_zip = temp_dir / "temurin-jdk17.zip"
                self.step_changed.emit("Baixando JDK 17 portátil...")
                self._download_file(url, jdk_zip, size_bytes, 6.0, 28.0, "JDK 17")
                self.step_changed.emit("Validando checksum SHA-256 e extraindo JDK 17...")
                self.progress_changed.emit(36.0, "Verificando integridade SHA-256...")
                verify_checksum(jdk_zip, sha256_hex, "sha256")
                jdk_target = self.destination_root / "jdk-17"
                if jdk_target.exists():
                    shutil.rmtree(jdk_target)
                safe_extract_zip(jdk_zip, jdk_target)
                java_home = locate_java_home(jdk_target)
                self.item_status_changed.emit("jdk", "done")
                self._emit_output(f"JDK 17 pronto em {sanitize(str(java_home))}")

            if self._cancel.is_set():
                raise InterruptedError("Operação cancelada pelo usuário.")

            sdkmanager_bat: Path | None = None
            if self.plan.need_cmdline_tools:
                self.item_status_changed.emit("cmdline-tools", "running")
                self.step_changed.emit("Consultando Android SDK Command-Line Tools oficial...")
                self.progress_changed.emit(42.0, "Lendo manifesto oficial do Android SDK...")
                req = urllib.request.Request(_validate_https_url(GOOGLE_REPO_XML), headers={"User-Agent": "CoffeExpoApkBuilder/0.1"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    xml_bytes = resp.read()
                url, checksum, algo, size_bytes = parse_cmdline_tools_xml(xml_bytes)
                tools_zip = temp_dir / "android-cmdline-tools.zip"
                self.step_changed.emit("Baixando Android Command-Line Tools...")
                self._download_file(url, tools_zip, size_bytes, 44.0, 20.0, "Command-Line Tools")
                self.step_changed.emit("Validando checksum e instalando Command-Line Tools...")
                self.progress_changed.emit(66.0, "Verificando integridade do arquivo...")
                verify_checksum(tools_zip, checksum, algo)
                extract_tmp = temp_dir / "cmdline-extract"
                if extract_tmp.exists():
                    shutil.rmtree(extract_tmp)
                safe_extract_zip(tools_zip, extract_tmp)
                sdk_root.mkdir(parents=True, exist_ok=True)
                sdkmanager_bat = normalize_cmdline_tools_dir(extract_tmp, sdk_root)
                self.item_status_changed.emit("cmdline-tools", "done")
                self._emit_output(f"Command-Line Tools instalado em {sanitize(str(sdk_root))}")
            else:
                candidates = sorted((sdk_root / "cmdline-tools").glob("*/bin/sdkmanager.bat"))
                sdkmanager_bat = candidates[-1] if candidates else None

            if self._cancel.is_set():
                raise InterruptedError("Operação cancelada pelo usuário.")

            if self.plan.sdk_packages:
                if not self.license_accepted:
                    raise ValueError("O aceite explícito da licença do Android SDK é obrigatório.")
                if sdkmanager_bat is None or java_home is None:
                    raise ValueError("JDK ou sdkmanager não disponíveis para instalar pacotes do Android SDK.")
                self.step_changed.emit("Registrando aceite de licenças do Android SDK...")
                self.progress_changed.emit(72.0, "Confirmando licenças no sdkmanager...")
                lic_code = self._run_sdkmanager(
                    sdkmanager_bat,
                    sdk_root,
                    java_home,
                    ["--sdk_root=" + str(sdk_root), "--licenses"],
                    stdin_text="y\n" * 35,
                )
                if lic_code != 0 and not self._cancel.is_set():
                    raise RuntimeError(f"Falha ao registrar licenças do Android SDK (sdkmanager código {lic_code}).")

                if self._cancel.is_set():
                    raise InterruptedError("Operação cancelada pelo usuário.")

                for pkg in self.plan.sdk_packages:
                    self.item_status_changed.emit(pkg, "running")
                self.step_changed.emit("Instalando pacotes do Android SDK exigidos pelo projeto...")
                self.progress_changed.emit(78.0, f"Instalando {', '.join(self.plan.sdk_packages)}...")
                code = self._run_sdkmanager(
                    sdkmanager_bat,
                    sdk_root,
                    java_home,
                    ["--sdk_root=" + str(sdk_root), "--install", *self.plan.sdk_packages],
                )
                if code != 0 and not self._cancel.is_set():
                    raise RuntimeError(f"sdkmanager encerrou com código {code}.")
                if not self._cancel.is_set():
                    for pkg in self.plan.sdk_packages:
                        self.item_status_changed.emit(pkg, "done")

            if self._cancel.is_set():
                raise InterruptedError("Operação cancelada pelo usuário.")

            self.progress_changed.emit(100.0, "Configuração automática concluída.")
            duration_ms = (time.monotonic() - started) * 1000.0
            shutil.rmtree(temp_dir, ignore_errors=True)
            log_event(
                self.logger,
                logging.INFO,
                "toolchain.provision_completed",
                operation="toolchain_provision",
                status="success",
                duration_ms=duration_ms,
                correlation_id=self.correlation_id,
            )
            self.completed.emit({
                "success": True,
                "cancelled": False,
                "java_home": str(java_home) if java_home else "",
                "android_sdk": str(sdk_root) if sdk_root else "",
                "toolchains_root": str(self.destination_root),
                "log_path": str(self.log_path) if self.log_path else "",
                "error": "",
            })
        except InterruptedError as err:
            duration_ms = (time.monotonic() - started) * 1000.0
            shutil.rmtree(temp_dir, ignore_errors=True)
            self._emit_output(f"Operação cancelada: {err}")
            log_event(
                self.logger,
                logging.WARNING,
                "toolchain.provision_cancelled",
                operation="toolchain_provision",
                status="cancelled",
                duration_ms=duration_ms,
                correlation_id=self.correlation_id,
            )
            self.completed.emit({
                "success": False,
                "cancelled": True,
                "log_path": str(self.log_path) if self.log_path else "",
                "error": str(err),
            })
        except Exception as err:  # noqa: BLE001 - Never let an exception escape QThread.run()
            duration_ms = (time.monotonic() - started) * 1000.0
            shutil.rmtree(temp_dir, ignore_errors=True)
            clean_err = sanitize(str(err) or type(err).__name__)
            self._emit_output(f"Erro no provisionamento ({type(err).__name__}): {clean_err}")
            log_event(
                self.logger,
                logging.ERROR,
                "toolchain.provision_failed",
                operation="toolchain_provision",
                status="failed",
                duration_ms=duration_ms,
                correlation_id=self.correlation_id,
                exc_info=True,
                error=clean_err,
            )
            self.completed.emit({
                "success": False,
                "cancelled": False,
                "log_path": str(self.log_path) if self.log_path else "",
                "error": clean_err,
            })
        finally:
            if temp_dir.exists():
                shutil.rmtree(temp_dir, ignore_errors=True)
