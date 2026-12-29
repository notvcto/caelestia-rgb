from contextlib import contextmanager
from dataclasses import replace
import fcntl
import os
from pathlib import Path
import sys

from . import config, openrgb, palette


def zone_settings(device, settings):
    overrides = settings.get("zones")
    if not overrides:
        yield device, settings
        return
    if len(set(device.zones)) != len(device.zones):
        raise ValueError(f"{device.name}: duplicate zone names")
    unknown = overrides.keys() - set(device.zones)
    if unknown:
        raise ValueError(f"{device.name}: unknown zones {sorted(unknown)}. Check caelestia-rgb list")
    for index, name in enumerate(device.zones):
        yield replace(device, zone=index), config.resolve(settings, overrides, name)


def plan(devices):
    defaults, overrides = config.load()
    colours = palette.read(config.SCHEME)
    assignments = []
    for board in devices:
        base = config.resolve(defaults, overrides, board.name)
        if not base.get("enabled", True) or not board.mode:
            print(board.name, "disabled" if board.mode else "unsupported mode")
            continue
        for device, settings in zone_settings(board, base):
            label = device.name
            if device.zone is not None:
                label += " / " + device.zones[device.zone]
            value = palette.colour(colours, settings)
            assignments.append((device, value))
            swatch = ""
            if sys.stdout.isatty() and "NO_COLOR" not in os.environ:
                r, g, b = bytes.fromhex(value)
                swatch = f"\033[48;2;{r};{g};{b}m  \033[0m"
            adjustment = (f"{settings['saturation_override']:.0%}" if "saturation_override" in settings
                          else f"{settings.get('saturation', 1)}×")
            print(label, settings.get("colour", "primary"), adjustment, "#" + value, swatch)
    return assignments


@contextmanager
def locked():
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    with (runtime / "caelestia-rgb.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def run():
    from . import persistence

    with locked():
        devices = openrgb.discover()
        if not devices:
            print("No devices detected. Check OpenRGB permissions.")
            persistence.cancel()
            return
        for _ in range(2):
            previous = config.SCHEME.stat().st_ino
            assignments = plan(devices)
            if assignments:
                openrgb.apply(assignments)
            if config.SCHEME.stat().st_ino == previous:
                break
        try:
            persistence.evaluate()
        except ConnectionError as error:
            print(f"Lighting synced. Persistence skipped: {error}", file=sys.stderr)
