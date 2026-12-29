from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import sys

from . import config, openrgb, palette


def plan(devices):
    defaults, overrides = config.load()
    colours = palette.read(config.SCHEME)
    assignments = []
    for device in devices:
        settings = config.resolve(defaults, overrides, device.name)
        if not settings.get("enabled", True) or not device.mode:
            print(device.name, "disabled" if device.mode else "unsupported mode")
            continue
        value = palette.colour(colours, settings)
        assignments.append((device, value))
        swatch = ""
        if sys.stdout.isatty() and "NO_COLOR" not in os.environ:
            r, g, b = bytes.fromhex(value)
            swatch = f"\033[48;2;{r};{g};{b}m  \033[0m"
        adjustment = (f"{settings['saturation_override']:.0%}" if "saturation_override" in settings
                      else f"{settings.get('saturation', 1)}×")
        print(device.name, settings.get("colour", "primary"), adjustment, "#" + value, swatch)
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
