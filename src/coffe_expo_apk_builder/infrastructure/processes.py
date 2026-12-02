from __future__ import annotations

import os
import subprocess
from pathlib import Path


_CMD_SPECIAL_CHARS = set(" \t;=&|^()%!,\"")


def _validate_no_controls(value: str) -> None:
    if any(ch in value for ch in ("\r", "\n", "\x00")):
        raise ValueError("Argumento contém caractere de controle não permitido.")


def _quote_cmd_arg(value: str) -> str:
    _validate_no_controls(value)
    if not value or any(ch in _CMD_SPECIAL_CHARS for ch in value):
        escaped = value.replace('"', '""')
        return f'"{escaped}"'
    return value


def batch_command_line(executable: Path, arguments: list[str], *, keep_open: bool = False) -> str:
    """Build an explicit CreateProcess command line for Windows .bat/.cmd files with spaces or semicolons."""
    exe_str = str(executable)
    _validate_no_controls(exe_str)
    quoted_args = " ".join(_quote_cmd_arg(arg) for arg in arguments)
    inner = f'chcp 65001>nul & call "{exe_str}"'
    if quoted_args:
        inner += f" {quoted_args}"
    flag = "/k" if keep_open else "/c"
    comspec = os.environ.get("COMSPEC", "cmd.exe")
    return f'"{comspec}" /d /s {flag} "{inner}"'


def command_for(executable: Path, arguments: list[str]) -> str | list[str]:
    """Return a controlled invocation, preserving spaces and semicolons for Windows batch files."""
    if os.name == "nt" and executable.suffix.casefold() in {".bat", ".cmd"}:
        return batch_command_line(executable, arguments, keep_open=False)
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

