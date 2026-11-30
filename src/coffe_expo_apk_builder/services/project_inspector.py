from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ProjectInfo:
    root: Path
    name: str
    expo_dependency: str
    expo_version: str
    package_manager: str
    has_android: bool
    gradle_wrapper: Path | None
    android_module: str
    application_id: str
    signing_summary: str
    compile_sdk: str = ""
    build_tools: str = ""
    ndk_version: str = ""
    gradle_version: str = ""
    react_native_architectures: tuple[str, ...] = ()


def _version_from_package(project: Path, dependency: str) -> str:
    package_file = project / "node_modules" / "expo" / "package.json"
    try:
        return str(json.loads(package_file.read_text(encoding="utf-8")) .get("version", dependency))
    except (OSError, ValueError, TypeError):
        return dependency


def _dependency_manager(package: dict, project: Path) -> str:
    declared = str(package.get("packageManager", "")).split("@", maxsplit=1)[0].lower()
    if declared in {"npm", "pnpm", "yarn", "bun"}:
        return declared
    for filename, manager in (("package-lock.json", "npm"), ("npm-shrinkwrap.json", "npm"), ("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lock", "bun"), ("bun.lockb", "bun")):
        if (project / filename).exists():
            return manager
    return "desconhecido"


def _find_gradle_value(root: Path, key: str) -> str:
    prop_keys = {
        "compileSdk": ("android.compileSdkVersion", "compileSdkVersion", "compileSdk"),
        "buildToolsVersion": ("android.buildToolsVersion", "buildToolsVersion"),
        "ndkVersion": ("android.ndkVersion", "ndkVersion"),
    }
    props_file = root / "gradle.properties"
    if props_file.is_file():
        try:
            props_text = props_file.read_text(encoding="utf-8", errors="replace")
            for prop_key in prop_keys[key]:
                match = re.search(rf"(?m)^\s*{re.escape(prop_key)}\s*=\s*([^\r\n#]+)", props_text)
                if match:
                    val = match.group(1).strip().strip("\"'")
                    if val:
                        return val
        except OSError:
            pass

    sources = [root / "app" / "build.gradle", root / "app" / "build.gradle.kts", root / "build.gradle"]
    patterns = {
        "compileSdk": (
            r"compileSdk(?:Version)?\s*(?:=\s*)?(?:Integer\.parseInt\s*\([^)]*\?:\s*[\"']?(\d+)[\"']?\)|(?:findProperty\([^)]*\)\s*\?:\s*)?[\"']?(\d+))",
            r"compileSdkVersion\s*=\s*(\d+)",
        ),
        "buildToolsVersion": (
            r"buildToolsVersion\s*(?:=\s*)?(?:findProperty\([^)]*\)\s*\?:\s*)?[\"']([0-9.]+)[\"']",
            r"buildToolsVersion\s*=\s*[\"']([0-9.]+)[\"']",
        ),
        "ndkVersion": (
            r"ndkVersion\s*(?:=\s*)?(?:findProperty\([^)]*\)\s*\?:\s*)?[\"']([0-9.]+)[\"']",
            r"ndkVersion\s*=\s*[\"']([0-9.]+)[\"']",
        ),
    }
    for source in sources:
        try:
            text = source.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for raw_pat in patterns[key]:
            match = re.search(raw_pat, text, re.IGNORECASE)
            if match:
                for grp in match.groups():
                    if grp:
                        return grp
    return ""


def _app_json_build_prop(root: Path, prop: str) -> str:
    app_json = root / "app.json"
    if not app_json.is_file():
        return ""
    try:
        data = json.loads(app_json.read_text(encoding="utf-8", errors="replace"))
        plugins = data.get("expo", {}).get("plugins", [])
        for entry in plugins:
            if isinstance(entry, list) and len(entry) == 2 and entry[0] == "expo-build-properties" and isinstance(entry[1], dict):
                val = entry[1].get("android", {}).get(prop)
                if val is not None:
                    return str(val)
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return ""


def inspect_project(project_root: Path) -> ProjectInfo:
    root = project_root.expanduser().resolve()
    package_path = root / "package.json"
    if not package_path.is_file():
        raise ValueError("A pasta selecionada não contém package.json.")
    try:
        package = json.loads(package_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"Não foi possível ler package.json: {error}") from error
    dependencies = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
    expo_dependency = str(dependencies.get("expo", ""))
    if not expo_dependency:
        raise ValueError("O package.json não declara a dependência Expo.")

    android = root / "android"
    wrapper = android / "gradlew.bat"
    wrapper_properties = android / "gradle" / "wrapper" / "gradle-wrapper.properties"
    gradle_version = ""
    if wrapper_properties.exists():
        wrapper_text = wrapper_properties.read_text(encoding="utf-8", errors="replace")
        wrapper_match = re.search(r"gradle-([0-9.]+)-(?:bin|all)\.zip", wrapper_text)
        gradle_version = wrapper_match.group(1) if wrapper_match else ""
    settings_file = android / "settings.gradle"
    settings_text = settings_file.read_text(encoding="utf-8", errors="replace") if settings_file.exists() else ""
    module = "app" if (android / "app" / "build.gradle").is_file() or (android / "app" / "build.gradle.kts").is_file() else ""
    if module and not re.search(r"include\s*(?:\(?\s*)[\"']?:app", settings_text):
        module = ""

    gradle_text = ""
    app_gradle = android / "app" / "build.gradle"
    if app_gradle.exists():
        gradle_text = app_gradle.read_text(encoding="utf-8", errors="replace")
    app_id_match = re.search(r"(?:applicationId|namespace)\s+[\"']([^\"']+)", gradle_text)
    release_block = re.search(r"release\s*\{(?P<body>.*?)\n\s*\}", gradle_text, re.DOTALL)
    signing = "Assinatura release não identificada"
    if release_block:
        body = release_block.group("body")
        if re.search(r"signingConfig\s+signingConfigs\.debug", body):
            signing = "Release assinada com chave de debug"
        elif "signingConfig" in body:
            signing = "Configuração de assinatura release detectada"
        else:
            signing = "Release sem configuração explícita de assinatura"

    architecture_text = ""
    properties = android / "gradle.properties"
    if properties.exists():
        architecture_text = properties.read_text(encoding="utf-8", errors="replace")
    arch_match = re.search(r"(?m)^\s*reactNativeArchitectures\s*=\s*([^\r\n#]+)", architecture_text)
    architectures = tuple(value.strip() for value in arch_match.group(1).split(",") if value.strip()) if arch_match else ()
    return ProjectInfo(
        root=root,
        name=str(package.get("name") or root.name),
        expo_dependency=expo_dependency,
        expo_version=_version_from_package(root, expo_dependency),
        package_manager=_dependency_manager(package, root),
        has_android=android.is_dir(),
        gradle_wrapper=wrapper if wrapper.is_file() else None,
        android_module=module,
        application_id=app_id_match.group(1) if app_id_match else "",
        signing_summary=signing,
        compile_sdk=(_find_gradle_value(android, "compileSdk") if android.is_dir() else "") or _app_json_build_prop(root, "compileSdkVersion"),
        build_tools=(_find_gradle_value(android, "buildToolsVersion") if android.is_dir() else "") or _app_json_build_prop(root, "buildToolsVersion"),
        ndk_version=(_find_gradle_value(android, "ndkVersion") if android.is_dir() else "") or _app_json_build_prop(root, "ndkVersion"),
        gradle_version=gradle_version,
        react_native_architectures=architectures,
    )
