"""OpenRGB 1.1 CLI adapter."""

import os
import re
import shlex
import subprocess
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Device:
    index: int
    name: str
    mode: str | None
    zones: tuple[str, ...] = ()
    zone: int | None = None
    identity: str = ""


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
            devices[-1] = replace(current, mode=mode)
        elif current and line.lstrip().startswith("Zones:"):
            zones = tuple(shlex.split(line.partition(":")[2]))
            devices[-1] = replace(devices[-1], zones=zones)
            current = None
    return devices


def apply(assignments: list[tuple[Device, str]]) -> None:
    bound = [(d, c) for d, c in assignments if d.identity]
    if bound:
        bound_apply(bound)
        assignments = [(d, c) for d, c in assignments if not d.identity]
    args = []
    for device, colour in assignments:
        if device.mode not in ("Static", "Direct") or device.index < 0:
            raise ValueError("Invalid OpenRGB target")
        if not re.fullmatch(r"[0-9a-fA-F]{6}", colour):
            raise ValueError("Invalid OpenRGB colour")
        args.extend(["--device", str(device.index)])
        if device.zone is not None:
            if not 0 <= device.zone < len(device.zones):
                raise ValueError("Invalid OpenRGB zone")
            args.extend(["--zone", str(device.zone)])
        args.extend(["--mode", device.mode, "--color", colour])
    if args:
        _run(args)


def unique(controllers):
    return {d.binding: d for d in controllers if d.binding and
            sum(other.binding == d.binding for other in controllers) == 1}


def identify(devices):
    """Never correlate duplicate CLI devices with SDK controllers by ordinal."""
    from . import sdk
    try:
        with sdk.connect() as client:
            inventory = client.devices()
    except (ValueError, OSError):
        return [replace(d, identity='') for d in devices]
    known = unique(inventory)
    result = []
    for device in devices:
        matches = [d for d in inventory if d.name == device.name]
        group = [d for d in devices if d.name == device.name]
        if len(matches) != len(group) or any(d.binding not in known for d in matches):
            result.append(replace(device, identity=''))
        elif device == group[0]:
            # Index is only a local list key. All bound writes go through the SDK.
            for entry, d in zip(group, matches):
                result.append(replace(entry, identity=d.binding, zones=tuple(z for z, n in d.zones)))
    return result


def bound_apply(assignments):
    from . import sdk
    with sdk.connect() as client:
        known = unique(client.devices())
        frames = {}
        for target, colour in assignments:
            d = known.get(target.identity)
            if not d or target.name != d.name or not re.fullmatch(r"[0-9a-fA-F]{6}", colour):
                raise ValueError("Unverified OpenRGB assignment")
            span = d.span(None if target.zone is None else target.zones[target.zone])
            frame = frames.setdefault(d.binding, list(d.pixels))
            frame[span] = [bytes.fromhex(colour)] * (span.stop - span.start)
        for key, frame in frames.items():
            client.paint(known[key], frame)
