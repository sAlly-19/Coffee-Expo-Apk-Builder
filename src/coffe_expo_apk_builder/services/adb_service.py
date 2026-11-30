from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from coffe_expo_apk_builder.infrastructure.processes import command_for


@dataclass(frozen=True)
class AndroidDevice:
    serial: str
    state: str
    details: str
    abi: str = ""

    @property
    def authorized(self) -> bool:
        return self.state == "device"


def list_devices(adb: Path) -> list[AndroidDevice]:
    result = subprocess.run(command_for(adb, ["devices", "-l"]), capture_output=True, text=True, errors="replace", timeout=15, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "O ADB não conseguiu listar os dispositivos.")
    devices: list[AndroidDevice] = []
    for line in result.stdout.splitlines()[1:]:
        parts = line.split(maxsplit=1)
        if len(parts) < 2 or not parts[0]:
            continue
        state = parts[1].split(maxsplit=1)[0]
        abi = ""
        if state == "device":
            result_abi = subprocess.run(command_for(adb, ["-s", parts[0], "shell", "getprop", "ro.product.cpu.abi"]), capture_output=True, text=True, errors="replace", timeout=8, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if result_abi.returncode == 0:
                abi = result_abi.stdout.strip()
        devices.append(AndroidDevice(parts[0], state, parts[1], abi))
    return devices


def install_apk(adb: Path, serial: str, apk: Path) -> str:
    if not re.fullmatch(r"[A-Za-z0-9._:-]+", serial):
        raise ValueError("Identificador de dispositivo inválido.")
    if not apk.is_file() or apk.suffix.casefold() != ".apk":
        raise ValueError("Selecione um APK validado antes da instalação.")
    result = subprocess.run(command_for(adb, ["-s", serial, "install", "-r", str(apk)]), capture_output=True, text=True, errors="replace", timeout=180, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    output = (result.stdout + "\n" + result.stderr).strip()
    if result.returncode != 0 or "Success" not in output:
        raise RuntimeError(output or f"ADB encerrou com código {result.returncode}.")
    return output
