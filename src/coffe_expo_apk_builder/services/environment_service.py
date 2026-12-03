from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from coffe_expo_apk_builder.config import UserPreferences
from coffe_expo_apk_builder.domain.models import CheckStatus, EnvironmentReport, ToolCheck
from coffe_expo_apk_builder.services.project_inspector import ProjectInfo, inspect_project
from coffe_expo_apk_builder.infrastructure.processes import child_environment, command_for


MAX_PATH_CACHE_MARGIN = 230
MAX_PATH_SAFE_LIMIT = 255
_RISKY_PATH_SEGMENTS = {"desktop", "área de trabalho", "area de trabalho"}
WINDOWS_LONG_PATHS_POWERSHELL_CMD = (
    "Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\FileSystem' "
    "-Name 'LongPathsEnabled' -Value 1"
)
WINDOWS_LONG_PATHS_REG_CMD = (
    'reg add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\FileSystem" '
    '/v LongPathsEnabled /t REG_DWORD /d 1 /f'
)


def is_windows_long_paths_enabled() -> bool:
    """Return True outside Windows or when HKLM LongPathsEnabled equals 1."""
    if os.name != "nt":
        return True
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\FileSystem",
            0,
            winreg.KEY_READ,
        ) as key:
            value, _ = winreg.QueryValueEx(key, "LongPathsEnabled")
            return bool(value == 1)
    except OSError:
        return False


def _is_deep_or_risky_project_path(project_root: Path) -> tuple[bool, str]:
    raw = str(project_root)
    lowered_parts = [part.casefold() for part in project_root.parts]
    has_risky_segment = any(
        part in _RISKY_PATH_SEGMENTS or part.startswith("onedrive")
        for part in lowered_parts
    )
    if has_risky_segment and len(raw) > 45:
        return True, "Projeto está em Área de Trabalho/OneDrive, aumentando o risco de limite 260 caracteres."
    if len(raw) > 60:
        return True, f"Pasta do projeto longa ({len(raw)} caracteres) pode aproximar o CMake/Ninja do limite MAX_PATH."
    return False, ""


def _run_version(command: list[str], timeout: float = 5, env: dict[str, str] | None = None) -> tuple[str, int | None]:
    try:
        executable = Path(command[0])
        invocation = command_for(executable, command[1:]) if executable.suffix.casefold() in {".bat", ".cmd"} else command
        result = subprocess.run(
            invocation,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return (result.stdout + "\n" + result.stderr).strip(), result.returncode
    except (OSError, subprocess.TimeoutExpired):
        return "", None


def _tool_check(
    key: str,
    label: str,
    executable: Path | None,
    args: list[str],
    required: bool,
    source: str = "PATH",
    env: dict[str, str] | None = None,
    timeout: float = 5,
) -> ToolCheck:
    if not executable:
        return ToolCheck(key, label, CheckStatus.MISSING if required else CheckStatus.OPTIONAL, detail="Ferramenta não encontrada.", required=required, action=f"select:{key}" if key in {"jdk", "sdk", "adb"} else "")
    output, code = _run_version([str(executable), *args], timeout=timeout, env=env)
    match = re.search(r"(?:v|version\s+|java version\s+|openjdk\s+)(\d+(?:\.\d+)*(?:_[0-9]+)?)", output, re.IGNORECASE)
    version = match.group(1) if match else (output.splitlines()[0][:100] if output else "Versão indisponível")
    status = CheckStatus.READY if code == 0 else CheckStatus.INCOMPATIBLE
    return ToolCheck(key, label, status, version=version, path=str(executable), source=source, detail="" if code == 0 else "O comando não concluiu corretamente.", required=required)


def _legacy_toolchains_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Coffe" / "Coffe Expo Apk Builder" / "toolchains"


def _fallback_android_targets(expo_version: str) -> tuple[str, str]:
    match = re.search(r"(\d+)", expo_version or "")
    major = int(match.group(1)) if match else 0
    return ("36", "36.0.0") if major >= 55 else ("35", "35.0.0")


def _resolve_toolchains_root(preferences: UserPreferences, managed_cache: Path | None, managed_toolchains: Path | None) -> Path:
    if preferences.toolchains_directory:
        return Path(preferences.toolchains_directory)
    if managed_toolchains is not None:
        return managed_toolchains
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "CoffeApkBuilder" / "toolchains"
    if managed_cache is not None:
        return managed_cache.parent / "toolchains"
    return _legacy_toolchains_root()


def _java_candidates(preferences: UserPreferences, project: ProjectInfo, toolchains_root: Path) -> list[tuple[Path, str]]:
    values: list[tuple[Path, str]] = []
    if preferences.java_home:
        values.append((Path(preferences.java_home), "Preferência do aplicativo"))
    roots_to_scan: list[tuple[Path, str]] = [(toolchains_root, "Gerenciado pelo Coffe")]
    if not preferences.toolchains_directory:
        legacy = _legacy_toolchains_root()
        if legacy != toolchains_root:
            roots_to_scan.append((legacy, "Cache legado do Coffe"))
    for scan_root, label in roots_to_scan:
        if scan_root.is_dir():
            for child in sorted(scan_root.glob("*jdk*"), reverse=True):
                if (child / "bin" / "java.exe").is_file():
                    values.append((child, label))
                elif child.is_dir():
                    for nested in child.iterdir():
                        if nested.is_dir() and (nested / "bin" / "java.exe").is_file():
                            values.append((nested, label))
    gradle_properties = project.root / "android" / "gradle.properties"
    if gradle_properties.exists():
        match = re.search(r"(?m)^org\.gradle\.java\.home\s*=\s*(.+)$", gradle_properties.read_text(encoding="utf-8", errors="replace"))
        if match:
            values.append((Path(match.group(1).strip()), "Configuração do projeto"))
    if os.environ.get("JAVA_HOME"):
        values.append((Path(os.environ["JAVA_HOME"]), "JAVA_HOME"))
    local = Path(os.environ.get("LOCALAPPDATA", "C:/Users/Public"))
    prog_files = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
    conventional = [
        prog_files / "Eclipse Adoptium",
        prog_files / "Microsoft",
        prog_files / "Java",
        prog_files / "Zulu",
        prog_files / "Amazon Corretto",
        local / "Programs" / "Eclipse Adoptium",
        Path.home() / ".jdks",
    ]
    for directory in conventional:
        if directory.is_dir():
            for child in directory.iterdir():
                if child.is_dir() and (child / "bin" / "java.exe").is_file():
                    values.append((child, "Local convencional"))
    studio_jbr = prog_files / "Android" / "Android Studio" / "jbr"
    if (studio_jbr / "bin" / "java.exe").is_file():
        values.append((studio_jbr, "Android Studio JBR"))
    java_on_path = shutil.which("java")
    if java_on_path:
        values.append((Path(java_on_path), "PATH"))
    unique: list[tuple[Path, str]] = []
    seen: set[str] = set()
    for path, source in values:
        resolved = path.resolve() if path.exists() else path
        executable = resolved / "bin" / "java.exe" if resolved.is_dir() else resolved
        key = str(executable).casefold()
        if key not in seen:
            seen.add(key)
            unique.append((executable, source))
    return unique


def _sdk_candidates(preferences: UserPreferences, project: ProjectInfo, toolchains_root: Path) -> list[tuple[Path, str]]:
    values: list[tuple[Path, str]] = []
    if preferences.android_sdk:
        values.append((Path(preferences.android_sdk), "Preferência do aplicativo"))
    managed_sdk = toolchains_root / "android-sdk"
    if managed_sdk.is_dir():
        values.append((managed_sdk, "Gerenciado pelo Coffe"))
    if not preferences.toolchains_directory:
        legacy_sdk = _legacy_toolchains_root() / "android-sdk"
        if legacy_sdk != managed_sdk and legacy_sdk.is_dir():
            values.append((legacy_sdk, "Cache legado do Coffe"))
    local_properties = project.root / "android" / "local.properties"
    if local_properties.exists():
        match = re.search(r"(?m)^\s*sdk\.dir\s*=\s*(.+)$", local_properties.read_text(encoding="utf-8", errors="replace"))
        if match:
            sdk_dir = match.group(1).strip().replace("\\:", ":").replace("\\\\", "\\")
            values.append((Path(sdk_dir), "android/local.properties"))
    for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(key):
            values.append((Path(os.environ[key]), key))
    local = Path(os.environ.get("LOCALAPPDATA", "C:/Users/Public"))
    values.extend(((local / "Android" / "Sdk", "Local convencional"), (Path("C:/Android/Sdk"), "Local convencional")))
    unique: list[tuple[Path, str]] = []
    seen: set[str] = set()
    for path, source in values:
        key = str(path).casefold()
        if key not in seen:
            seen.add(key)
            unique.append((path, source))
    return unique


def diagnose(
    project_root: Path,
    preferences: UserPreferences,
    managed_cache: Path | None = None,
    export_directory: Path | None = None,
    managed_toolchains: Path | None = None,
    long_paths_enabled: bool | None = None,
) -> EnvironmentReport:
    toolchains_root = _resolve_toolchains_root(preferences, managed_cache, managed_toolchains)
    project = inspect_project(project_root)
    checks: list[ToolCheck] = [ToolCheck("project", "Projeto Expo", CheckStatus.READY, version=project.expo_version, path=str(project.root), source="Pasta selecionada", detail=f"Gerenciador: {project.package_manager}")]

    node = shutil.which("node")
    node_check = _tool_check("node", "Node.js", Path(node) if node else None, ["--version"], True)
    checks.append(node_check)

    modules_present = (project.root / "node_modules").is_dir()
    manager_ready = project.package_manager != "desconhecido"
    checks.append(ToolCheck("dependencies", "Dependências JavaScript", CheckStatus.READY if modules_present else CheckStatus.MISSING, version="node_modules presente" if modules_present else "Não instaladas", path=str(project.root / "node_modules") if modules_present else "", source="Lockfile do projeto", detail="Dependências instaladas." if modules_present else (f"Preparação reprodutível por {project.package_manager}." if manager_ready else "Lockfile/gerenciador não identificado; instalação automática indisponível."), required=True, action="dependencies" if manager_ready else ""))

    java_check: ToolCheck | None = None
    for java, source in _java_candidates(preferences, project, toolchains_root):
        if not java.exists():
            continue
        candidate = _tool_check("jdk", "JDK", java, ["-version"], True, source)
        numbers = re.findall(r"\d+", candidate.version)
        major = int(numbers[0]) if numbers else 0
        if candidate.status == CheckStatus.READY and major >= 17:
            java_check = candidate
            break
        if java_check is None:
            java_check = ToolCheck("jdk", "JDK 17 ou superior", CheckStatus.INCOMPATIBLE, candidate.version, candidate.path, source, "O Java detectado não atende ao Android Gradle Plugin deste projeto.", True, "select:jdk")
    if java_check is None:
        path = shutil.which("java")
        java_check = ToolCheck("jdk", "JDK 17 ou superior", CheckStatus.MISSING, path=path or "", source="PATH" if path else "", detail="Selecione ou baixe um JDK 17 compatível. Java 8 não é suficiente.", required=True, action="select:jdk")
    checks.append(java_check)

    detected_java_home = (
        Path(java_check.path).parent.parent
        if java_check.status == CheckStatus.READY and java_check.path
        else None
    )
    fallback_sdk, fallback_bt = _fallback_android_targets(project.expo_version)

    sdk_path, sdk_source = next(((path, source) for path, source in _sdk_candidates(preferences, project, toolchains_root) if path.is_dir()), (None, ""))
    sdk_check = ToolCheck("sdk", "Android SDK", CheckStatus.READY if sdk_path else CheckStatus.MISSING, path=str(sdk_path) if sdk_path else "", source=sdk_source, detail="" if sdk_path else "Selecione ou baixe o Android SDK automaticamente.", required=True, action="select:sdk")
    checks.append(sdk_check)

    if sdk_path:
        sdk_env = child_environment(detected_java_home, sdk_path) if detected_java_home else None
        if project.compile_sdk:
            platform = f"android-{project.compile_sdk}"
            platform_path = sdk_path / "platforms" / platform
            checks.append(ToolCheck("platform", "Plataforma Android", CheckStatus.READY if platform_path.is_dir() else CheckStatus.MISSING, version=platform, path=str(platform_path), source="Configuração Gradle do projeto", detail="Plataforma de compilação do projeto.", required=True, action="sdkmanager"))
        else:
            platforms_dir = sdk_path / "platforms"
            installed_platforms = sorted((p for p in platforms_dir.glob("android-*") if p.is_dir()), key=lambda p: p.name) if platforms_dir.is_dir() else []
            if installed_platforms:
                latest_plat = installed_platforms[-1]
                checks.append(ToolCheck("platform", "Plataforma Android", CheckStatus.READY, version=latest_plat.name, path=str(latest_plat), source="Detectada no SDK", detail="Plataforma instalada disponível para o build.", required=True))
            else:
                checks.append(ToolCheck("platform", "Plataforma Android", CheckStatus.MISSING, version=f"android-{fallback_sdk}", path="", source="Compatível com Expo", detail="Nenhuma plataforma Android instalada no SDK.", required=True, action="sdkmanager"))

        if project.build_tools:
            build_path = sdk_path / "build-tools" / project.build_tools
            checks.append(ToolCheck("build-tools", "Android Build Tools", CheckStatus.READY if build_path.is_dir() else CheckStatus.MISSING, version=project.build_tools, path=str(build_path), source="Configuração Gradle do projeto", detail="Ferramentas de build exigidas pelo projeto.", required=True, action="sdkmanager"))
        else:
            bt_dir = sdk_path / "build-tools"
            installed_bt = sorted((p for p in bt_dir.iterdir() if p.is_dir()), key=lambda p: p.name) if bt_dir.is_dir() else []
            if installed_bt:
                latest_bt = installed_bt[-1]
                checks.append(ToolCheck("build-tools", "Android Build Tools", CheckStatus.READY, version=latest_bt.name, path=str(latest_bt), source="Detectado no SDK", detail="Ferramentas de build disponíveis.", required=True))
            else:
                checks.append(ToolCheck("build-tools", "Android Build Tools", CheckStatus.MISSING, version=fallback_bt, path="", source="Compatível com Expo", detail="Nenhum Android Build Tools instalado no SDK.", required=True, action="sdkmanager"))

        ndk_path = sdk_path / "ndk" / project.ndk_version if project.ndk_version else None
        checks.append(ToolCheck("ndk", "Android NDK", CheckStatus.READY if ndk_path and ndk_path.is_dir() else CheckStatus.MISSING, version=project.ndk_version or "Não exigido", path=str(ndk_path) if ndk_path else "", source="Configuração Gradle do projeto", detail="Dependência nativa do projeto.", required=bool(project.ndk_version), action="sdkmanager" if project.ndk_version else ""))
        for key, label, path_name, args in (("sdkmanager", "SDK Manager", "cmdline-tools", ["--version"]), ("apksigner", "APK Signer", "build-tools", ["version"]), ("aapt", "AAPT", "build-tools", ["version"])):
            executable: Path | None = None
            candidates = sorted((sdk_path / path_name).glob("*/bin/sdkmanager.bat")) if key == "sdkmanager" else sorted((sdk_path / "build-tools").glob(f"*/{key}.bat"))
            if key == "sdkmanager":
                executable = candidates[-1] if candidates else None
            else:
                variants = sorted((sdk_path / "build-tools").glob(f"*/{key}.exe"))
                executable = variants[-1] if variants else None
            checks.append(_tool_check(key, label, executable, args, False, source=sdk_source or "Android SDK", env=sdk_env, timeout=15 if key == "sdkmanager" else 5))
    else:
        checks.extend((
            ToolCheck("platform", "Plataforma Android", CheckStatus.ACTION, version=f"android-{project.compile_sdk or fallback_sdk}", detail="Baixe ou selecione o Android SDK para instalar.", required=True, action="select:sdk"),
            ToolCheck("build-tools", "Android Build Tools", CheckStatus.ACTION, version=project.build_tools or fallback_bt, detail="Baixe ou selecione o Android SDK para instalar.", required=True, action="select:sdk"),
        ))
        if project.ndk_version:
            checks.append(ToolCheck("ndk", "Android NDK", CheckStatus.ACTION, version=project.ndk_version, detail="Baixe ou selecione o Android SDK para instalar.", required=True, action="select:sdk"))

    wrapper = project.gradle_wrapper
    checks.append(ToolCheck("gradle", "Gradle Wrapper", CheckStatus.READY if wrapper else CheckStatus.MISSING, version=project.gradle_version or "Definida no projeto", path=str(wrapper) if wrapper else str(project.root / "android" / "gradlew.bat"), source="Projeto", detail=f"Tarefa :{project.android_module}:assembleRelease" if project.android_module else "Módulo/tarefa padrão não foi identificado com segurança.", required=True, action="" if project.android_module else "tasks"))
    adb_path = shutil.which("adb")
    if not adb_path and sdk_path and (sdk_path / "platform-tools" / "adb.exe").is_file():
        adb_path = str(sdk_path / "platform-tools" / "adb.exe")
    adb = Path(adb_path) if adb_path else None
    checks.append(_tool_check("adb", "ADB / dispositivo", adb, ["version"], False))

    blockers: list[str] = []
    if not project.has_android:
        blockers.append("Este projeto não possui android/. O Expo Prebuild criará arquivos no projeto e exige confirmação antes de executar.")
    elif not project.gradle_wrapper:
        blockers.append("Gradle Wrapper ausente em android/gradlew.bat.")
    elif not project.android_module:
        blockers.append("Não foi possível confirmar o módulo Android padrão :app. O build foi bloqueado para evitar escolher uma tarefa arbitrária.")
    if not node:
        blockers.append("Node.js não encontrado no PATH.")

    default_cache = (
        Path("C:/cg")
        if os.name == "nt"
        else Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Coffe" / "Coffe Expo Apk Builder" / "gradle-cache"
    )
    effective_cache = managed_cache or default_cache
    long_paths_status: bool | None = None
    if os.name == "nt":
        long_paths = is_windows_long_paths_enabled() if long_paths_enabled is None else bool(long_paths_enabled)
        long_paths_status = long_paths
        cache_len = len(str(effective_cache))
        projected_len = cache_len + MAX_PATH_CACHE_MARGIN
        if projected_len > MAX_PATH_SAFE_LIMIT and not long_paths:
            checks.append(
                ToolCheck(
                    "path-length",
                    "Cache Gradle (MAX_PATH)",
                    CheckStatus.ACTION,
                    version=f"{cache_len} + {MAX_PATH_CACHE_MARGIN} = {projected_len} chars",
                    path=str(effective_cache),
                    source="LongPathsEnabled=0",
                    detail=(
                        f"O caminho de GRADLE_USER_HOME ({cache_len} chars) + headers React Native ({MAX_PATH_CACHE_MARGIN}) "
                        "ultrapassa 255 caracteres sem LongPathsEnabled=1 no Windows. Recomenda-se mudar para C:\\cg."
                    ),
                    required=False,
                    action="use_short_cache",
                )
            )
        risky_proj, proj_reason = _is_deep_or_risky_project_path(project.root)
        if risky_proj and not long_paths:
            checks.append(
                ToolCheck(
                    "project-path-length",
                    "Caminho do projeto (Windows)",
                    CheckStatus.ACTION,
                    version=f"{len(str(project.root))} chars",
                    path=str(project.root),
                    source="Limite MAX_PATH (260)",
                    detail=f"{proj_reason} Prefira uma pasta curta como C:\\dev\\{project.root.name}.",
                    required=False,
                )
            )

    disk_free: dict[str, int] = {}
    volumes = {project.root, sdk_path or toolchains_root, effective_cache, export_directory or project.root}
    for location in volumes:
        try:
            usage = shutil.disk_usage(location if location.exists() else location.anchor)
            disk_free[Path(location.anchor).drive or str(location.anchor)] = usage.free
        except OSError:
            continue

    return EnvironmentReport(
        project.root,
        project.name,
        project.expo_version,
        project.package_manager,
        tuple(checks),
        disk_free,
        tuple(blockers),
        project.android_module,
        project.application_id,
        project.signing_summary,
        project.compile_sdk,
        project.build_tools,
        project.ndk_version,
        windows_long_paths_enabled=long_paths_status,
    )
