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


def discover(endpoint=None) -> list[Device]:
    if endpoint is not None:
        from . import sdk
        with sdk.connect(endpoint) as client:
            inventory = client.devices()
        known = unique(inventory)
        return [Device(d.id, d.name, d.sync_modes[0][0] if d.sync_modes else None,
                       tuple(z for z, _ in d.zones), identity=d.binding if d.binding in known else "")
                for d in inventory]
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


def apply(assignments: list[tuple[Device, str]], endpoint=None, *, restore_mode=False) -> None:
    if endpoint is not None:
        return managed_apply(assignments, endpoint, restore_mode=restore_mode)
    bound = [(d, c) for d, c in assignments if d.identity]
    if bound:
        bound_apply(bound, endpoint)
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


def identify(devices, endpoint=None):
    """Never correlate duplicate CLI devices with SDK controllers by ordinal."""
    if endpoint is not None:
        return devices
    from . import sdk
    try:
        with sdk.connect(endpoint) as client:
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


def bound_apply(assignments, endpoint=None):
    from . import sdk
    with sdk.connect(endpoint) as client:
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


def managed_apply(assignments, endpoint, *, restore_mode=False):
    """Managed sessions must never fall back to local CLI detection."""
    from . import sdk
    with sdk.connect(endpoint) as client:
        inventory = client.devices()
        known = unique(inventory)
        current = {d.id: d for d in inventory}
        frames = {}
        for target, colour in assignments:
            d = current.get(target.index)
            if (not d or d.name != target.name or target.zones != tuple(z for z, _ in d.zones)
                    or (target.identity and known.get(target.identity) != d)
                    or not re.fullmatch(r"[0-9a-fA-F]{6}", colour)):
                raise ValueError("OpenRGB target changed during sync")
            if d.id not in frames:
                mode = next((m for m in d.sync_modes if target.zone is None or not m[3]), None)
                if not mode:
                    raise ValueError(f"{d.name}: no compatible volatile mode")
                label, count, packet, header = mode
                view = replace(d, pixels=(b"\0"*3,)*count, mode_header=header)
                frames[d.id] = (view, packet if not header and (restore_mode or label != d.active_mode or not d.pixels) else None, [None]*count)
            view, _, frame = frames[d.id]
            span = view.span(None if target.zone is None else target.zones[target.zone])
            frame[span] = [bytes.fromhex(colour)] * (span.stop-span.start)
        for view, switch, frame in frames.values():
            if None in frame:
                raise ValueError("Incomplete OpenRGB zone assignment")
        for view, switch, frame in frames.values():
            if switch:
                client.request(1101, view.id, switch)
            client.paint(view, frame)
