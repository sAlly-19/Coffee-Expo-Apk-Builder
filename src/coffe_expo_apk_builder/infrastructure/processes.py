from __future__ import annotations

import os
import subprocess
from pathlib import Path


def command_for(executable: Path, arguments: list[str]) -> list[str]:
    """Return a controlled invocation, including Windows batch files with Unicode paths."""
    if os.name == "nt" and executable.suffix.casefold() in {".bat", ".cmd"}:
        command = f'call "{executable}"'
        if arguments:
            command += " " + subprocess.list2cmdline(arguments)
        return [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/s", "/c", command]
    return [str(executable), *arguments]


def child_environment(java_home: Path, android_sdk: Path, gradle_user_home: Path | None = None) -> dict[str, str]:
    environment = os.environ.copy()
    environment["JAVA_HOME"] = str(java_home)
    environment["ANDROID_HOME"] = str(android_sdk)
    environment["ANDROID_SDK_ROOT"] = str(android_sdk)
    if gradle_user_home is not None:
        environment["GRADLE_USER_HOME"] = str(gradle_user_home)
    additions = [java_home / "bin", android_sdk / "platform-tools", android_sdk / "cmdline-tools" / "latest" / "bin"]
    build_tools = sorted((android_sdk / "build-tools").glob("*"))
    if build_tools:
        additions.append(build_tools[-1])
    original = environment.get("PATH", "")
    environment["PATH"] = os.pathsep.join([str(path) for path in additions if path.is_dir()] + [original])
    return environment


def stop_process_tree(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill.exe", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        process.terminate()

