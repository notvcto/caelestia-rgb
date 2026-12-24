"""OpenRGB 1.1 CLI adapter."""

import os
import re
import shlex
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class Device:
    index: int
    name: str
    mode: str | None


def _run(args: list[str]) -> str:
    return subprocess.run(
        ["openrgb", *args], env={**os.environ, "LC_ALL": "C"},
        check=True, timeout=15, capture_output=True, text=True,
    ).stdout


def discover() -> list[Device]:
    devices = []
    seen = set()
    current = None
    for line in _run(["--list-detailed"]).splitlines():
        if header := re.fullmatch(r"([0-9]+):\s*(.*)", line):
            index, name = int(header[1]), header[2].strip()
            if index in seen or not name:
                raise ValueError("Ambiguous OpenRGB device listing")
            seen.add(index)
            current = Device(index, name, None)
            devices.append(current)
        elif current and line.lstrip().startswith("Modes:"):
            modes = shlex.split(line.partition(":")[2].replace("[", "").replace("]", ""))
            mode = next((m for m in ("Static", "Direct") if m in modes), None)
            devices[-1] = Device(current.index, current.name, mode)
            current = None
    return devices


def apply(assignments: list[tuple[Device, str]]) -> None:
    args = []
    for device, colour in assignments:
        if device.mode not in ("Static", "Direct") or device.index < 0:
            raise ValueError("Invalid OpenRGB target")
        if not re.fullmatch(r"[0-9a-fA-F]{6}", colour):
            raise ValueError("Invalid OpenRGB colour")
        args.extend(["--device", str(device.index), "--mode", device.mode, "--color", colour])
    if args:
        _run(args)
