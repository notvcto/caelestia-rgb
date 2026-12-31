from contextlib import contextmanager, ExitStack
from dataclasses import replace
import fcntl
import os
from pathlib import Path
import sys
import time

from . import config, openrgb, palette, profiles, server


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


def plan(devices, look=None, *, quiet=False, endpoint=None):
    defaults, overrides, instances = look or profiles.resolved()
    individual = {item["name"] for item in instances.values()}
    if individual:
        devices = [d for d in devices if d.name not in individual] + [
            d for d in openrgb.identify(devices, endpoint) if d.name in individual]
    colours = palette.read(config.SCHEME)
    assignments = []
    for board in devices:
        base = config.resolve(defaults, overrides, board.name)
        if not base.get("enabled", True) or not board.mode:
            print(board.name, "disabled" if board.mode else "unsupported mode")
            continue
        if board.name in individual:
            if not board.identity or sum(d.identity == board.identity for d in devices) != 1:
                print(board.name, "cannot verify identity, skipped", file=sys.stderr)
                continue
            local = instances.get(board.identity, {})
            if local and local["name"] != board.name:
                raise ValueError("Hardware identity does not match configured name")
            base = config.resolve(base, instances, board.identity)
        for device, settings in zone_settings(board, base):
            label = device.name
            if device.zone is not None:
                label += " / " + device.zones[device.zone]
            value = palette.colour(colours, settings)
            assignments.append((device, value))
            if quiet:
                continue
            swatch = ""
            if sys.stdout.isatty() and "NO_COLOR" not in os.environ:
                r, g, b = bytes.fromhex(value)
                swatch = f"\033[48;2;{r};{g};{b}m  \033[0m"
            adjustment = (f"{settings['saturation_override']:.0%}" if "saturation_override" in settings
                          else f"{settings.get('saturation', 1)}×")
            if max(palette.transform(colours[settings.get("colour", "primary")].lstrip("#"), settings)["output"]) > 1:
                swatch += " clipping"
            print(label, settings.get("colour", "primary"), adjustment, "#" + value, swatch, "from", colours[settings.get("colour", "primary")])
    return assignments


@contextmanager
def locked():
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    with (runtime / "caelestia-rgb.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def session_file():
    return Path(os.environ["XDG_RUNTIME_DIR"]) / "caelestia-rgb.calibration"


def busy(defer=False):
    with session_file().open("a+") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if defer:
                file.write("1")
            return True
    return False


def require_idle():
    if busy():
        raise ValueError("Calibration in progress")


RESUME_MARKER = Path("/run/caelestia-rgb-resume")


def revision():
    files = [config.CONFIG, config.SCHEME, profiles.marker(), RESUME_MARKER]
    name = profiles.active()
    if name:
        files.append(profiles.path(name))
    result = []
    for path in files:
        try:
            stat = path.stat()
            result.append((stat.st_ino, stat.st_mtime_ns))
        except FileNotFoundError:
            result.append(None)
    return repr(result)


def run(*, coalesce=False, activate=None):
    from . import persistence

    with locked(), ExitStack() as stack:
        if activate is not None:
            require_idle()
        if busy(defer=True):
            print("Sync deferred during calibration")
            return
        stamp = session_file().with_suffix(".last-sync")
        if coalesce and stamp.exists() and 0 <= time.time() - stamp.stat().st_mtime < 3:
            if stamp.read_text() == revision():
                return
        settings = profiles.server_settings()
        look = profiles.resolved(activate)
        needs_sdk = settings["server"] == "session" or bool(look[2] or persistence.targets(look))
        endpoint = None
        if needs_sdk and settings["server"] != "disabled":
            try:
                endpoint = stack.enter_context(server.session(settings))
            except server.Unavailable as error:
                if settings["server"] == "session" or server.competitor():
                    raise
                print(f"SDK unavailable: {error}. Using CLI only.", file=sys.stderr)
        devices = openrgb.discover(endpoint)
        if activate is not None:
            plan(devices, look, quiet=True, endpoint=endpoint)
            profiles.write(profiles.marker(), activate)
            coalesce = True
        if not devices:
            print("No devices detected. Check OpenRGB permissions.")
            persistence.cancel()
            return
        resume_stamp = session_file().with_suffix(".resumed")
        try:
            resume = str(RESUME_MARKER.stat().st_mtime_ns)
        except FileNotFoundError:
            resume = ""
        restore_mode = bool(endpoint is not None and resume and resume != profiles.read(resume_stamp, optional=True))
        for _ in range(2):
            previous = revision()
            assignments = plan(devices, endpoint=endpoint)
            if assignments:
                if endpoint is None:
                    openrgb.apply(assignments)
                elif restore_mode:
                    openrgb.apply(assignments, endpoint, restore_mode=True)
                    profiles.write(resume_stamp, resume)
                    restore_mode = False
                else:
                    openrgb.apply(assignments, endpoint)
            if revision() == previous:
                break
        else:
            print("Configuration changed during sync. Skipping persistence.", file=sys.stderr)
            return
        try:
            if not persistence.targets() or endpoint is not None:
                persistence.evaluate(endpoint=endpoint)
            else:
                persistence.cancel()
                print("Onboard saves skipped without SDK", file=sys.stderr)
        except ConnectionError as error:
            print(f"Lighting synced. Persistence skipped: {error}", file=sys.stderr)
        if coalesce:
            profiles.write(stamp, previous)
