import argparse
import os
import subprocess
import sys

from . import __version__, config, openrgb, palette, persistence, sync, profiles

UNITS = ("caelestia-rgb.path", "caelestia-rgb.service")
ERRORS = (ValueError, OSError, subprocess.SubprocessError, KeyError, OverflowError, EOFError)


def systemctl(*args):
    subprocess.run(["systemctl", "--user", *args], check=True, timeout=85)


def listing(capabilities=False):
    devices = openrgb.discover()
    if capabilities:
        devices = openrgb.identify(devices)
    support = persistence.capabilities() if capabilities else {}
    for device in devices:
        print(device.index, device.name, "OpenRGB", device.mode or "unsupported", support.get(device.name, "unknown") if capabilities else "")
        if capabilities:
            print("  ID", device.identity or "group only")
        for index, name in enumerate(device.zones):
            print(f"  [{index}] {name}")
    if not devices:
        raise ValueError("No devices found. Check OpenRGB permissions and udev rules.")
    return devices


def preview_support():
    from . import sdk
    try:
        with sdk.connect() as client:
            inventory = client.devices()
    except (ValueError, OSError) as exc:
        print("Screen only:", exc)
        return
    known = openrgb.unique(inventory)
    for device in inventory:
        print(device.name, "Live SDK" if device.binding in known and device.pixels
              else "Screen only · need unique identity and active volatile Static or Direct mode")


def doctor():
    failed = False
    print("Active profile", profiles.active() or "(base)")
    for name, check in (
        ("Configuration", config.load),
        ("Calibration", preview_support),
        ("Palette", lambda: palette.read(config.SCHEME)),
        ("Device assignments", lambda: sync.plan(listing())),
        ("Persistence", lambda: persistence.evaluate(status=True)),
        ("Graphical session", lambda: systemctl("is-active", "graphical-session.target")),
        ("Watcher", lambda: systemctl("is-active", UNITS[0])),
        ("Login service", lambda: systemctl("is-enabled", UNITS[1])),
    ):
        try:
            check()
            print(name, "OK")
        except ERRORS as error:
            print(name, error, file=sys.stderr)
            failed = True
    return int(failed)


def setup():
    systemctl("is-active", "graphical-session.target")
    config.load()
    devices = listing()
    if config.SCHEME.exists():
        sync.plan(devices)
    else:
        print("Waiting for the first Caelestia palette")
    config.CONFIG.parent.mkdir(parents=True, exist_ok=True)
    try:
        with config.CONFIG.open("x") as file:
            file.write(config.DEFAULT)
    except FileExistsError:
        pass
    systemctl("daemon-reload")
    systemctl("enable", *UNITS)
    systemctl("start", UNITS[0])
    systemctl("start", UNITS[1])
    print("Automatic synchronization enabled. Run caelestia-rgb calibrate to fine-tune lighting.")


def disable():
    systemctl("disable", "--now", *UNITS)
    with sync.locked():
        persistence.cancel()


def main():
    parser = argparse.ArgumentParser(prog="caelestia-rgb")
    parser.add_argument("--version", action="version", version=__version__)
    actions = {"setup": setup, "sync": lambda: sync.run(coalesce="INVOCATION_ID" in os.environ), "list": lambda: listing(True),
               "preview": lambda: sync.plan(openrgb.discover()), "doctor": doctor,
               "disable": disable}
    commands = parser.add_subparsers(dest="command")
    for name in actions:
        commands.add_parser(name)
    options = commands.add_parser("persist").add_mutually_exclusive_group(required=True)
    options.add_argument("--status", action="store_true")
    options.add_argument("--device", metavar="NAME")
    options.add_argument("--due", help=argparse.SUPPRESS)
    commands.add_parser("colours")
    wizard = commands.add_parser("calibrate")
    mode = wizard.add_mutually_exclusive_group()
    for key in ("guided", "advanced"):
        mode.add_argument("--" + key, action="store_true")
    target = wizard.add_mutually_exclusive_group()
    target.add_argument("--device")
    target.add_argument("--id")
    wizard.add_argument("--zone")
    wizard.add_argument("--offline", action="store_true")
    profiles_cli = commands.add_parser("profile").add_subparsers(dest="action", required=True)
    for key in ("list", "base", "save", "apply", "preview", "delete"):
        sub = profiles_cli.add_parser(key)
        if key not in ("list", "base"):
            sub.add_argument("name")
        if key == "save":
            sub.add_argument("--force", action="store_true")
    args = parser.parse_args()
    command = args.command
    if not command:
        parser.print_help()
        return 0
    if os.geteuid() == 0 and command in ("setup", "sync", "disable", "persist", "calibrate", "profile"):
        parser.error("Run as your desktop user")
    try:
        if command == "profile":
            profiles.command(args)
            return 0
        if command == "calibrate":
            from . import calibration
            calibration.run(args)
            return 0
        if command == "colours":
            colours = palette.read(config.SCHEME)
            for key in sorted(colours):
                try:
                    value = palette.colour(colours, {"colour": key})
                except ValueError:
                    continue
                swatch = ""
                if sys.stdout.isatty() and "NO_COLOR" not in os.environ:
                    r, g, b = bytes.fromhex(value)
                    swatch = f"\033[48;2;{r};{g};{b}m  \033[0m"
                print(key, "#" + value, swatch)
            return 0
        if command == "persist":
            print("Active profile", profiles.active() or "(base)")
            if args.status:
                persistence.evaluate(status=True, inspect=True)
            else:
                if args.device is not None and not sys.stdin.isatty():
                    raise ValueError("Manual save requires an interactive terminal")
                with sync.locked():
                    if args.due is not None and sync.busy(defer=True):
                        return 0
                    sync.require_idle()
                    persistence.evaluate(manual=args.device, due=args.due)
            return 0
        result = actions[command]()
        return result if isinstance(result, int) else 0
    except ERRORS as error:
        print(f"caelestia-rgb: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
