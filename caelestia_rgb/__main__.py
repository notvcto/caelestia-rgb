import argparse
import os
import subprocess
import sys

from . import __version__, config, openrgb, palette, persistence, sync

UNITS = ("caelestia-rgb.path", "caelestia-rgb.service")
ERRORS = (ValueError, OSError, subprocess.SubprocessError, KeyError, OverflowError, EOFError)


def systemctl(*args):
    subprocess.run(["systemctl", "--user", *args], check=True, timeout=85)


def listing(capabilities=False):
    devices = openrgb.discover()
    support = persistence.capabilities() if capabilities else {}
    for device in devices:
        print(device.index, device.name, "OpenRGB", device.mode or "unsupported", support.get(device.name, "unknown") if capabilities else "")
        for index, name in enumerate(device.zones):
            print(f"  [{index}] {name}")
    if not devices:
        raise ValueError("No devices found. Check OpenRGB permissions and udev rules.")
    return devices


def doctor():
    failed = False
    for name, check in (
        ("Configuration", config.load),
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
    print("Automatic synchronization enabled")


def disable():
    systemctl("disable", "--now", *UNITS)
    with sync.locked():
        persistence.cancel()


def main():
    parser = argparse.ArgumentParser(prog="caelestia-rgb")
    parser.add_argument("--version", action="version", version=__version__)
    actions = {"setup": setup, "sync": sync.run, "list": lambda: listing(True),
               "preview": lambda: sync.plan(openrgb.discover()), "doctor": doctor,
               "disable": disable}
    commands = parser.add_subparsers(dest="command")
    for name in actions:
        commands.add_parser(name)
    options = commands.add_parser("persist").add_mutually_exclusive_group(required=True)
    options.add_argument("--status", action="store_true")
    options.add_argument("--device", metavar="NAME")
    options.add_argument("--due", help=argparse.SUPPRESS)
    args = parser.parse_args()
    command = args.command
    if not command:
        parser.print_help()
        return 0
    if os.geteuid() == 0 and command in ("setup", "sync", "disable", "persist"):
        parser.error("Run as your desktop user")
    try:
        if command == "persist":
            if args.status:
                persistence.evaluate(status=True, inspect=True)
            else:
                if args.device is not None and not sys.stdin.isatty():
                    raise ValueError("Manual save requires an interactive terminal")
                with sync.locked():
                    persistence.evaluate(manual=args.device, due=args.due)
            return 0
        result = actions[command]()
        return result if isinstance(result, int) else 0
    except ERRORS as error:
        print(f"caelestia-rgb: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
