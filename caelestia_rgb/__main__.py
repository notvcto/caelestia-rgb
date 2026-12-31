import argparse
import json
import os
import subprocess
import sys
import time

from . import __version__, config, openrgb, palette, persistence, sync, profiles, server

UNITS = ("caelestia-rgb.path", "caelestia-rgb.service")
ERRORS = (ValueError, OSError, subprocess.SubprocessError, KeyError, OverflowError, EOFError)


def systemctl(*args):
    subprocess.run(["systemctl", "--user", *args], check=True, timeout=160)


def listing(capabilities=False):
    if capabilities:
        from . import sdk
        endpoint = server.passive(profiles.server_settings())
        if endpoint is not None:
            try:
                with sdk.connect(endpoint) as client:
                    inventory = client.devices()
            except OSError as exc:
                if not isinstance(exc.__cause__ or exc, ConnectionRefusedError):
                    raise
            else:
                if not inventory:
                    raise ValueError("No devices reported by the OpenRGB server. Check permissions and udev rules.")
                known = openrgb.unique(inventory)
                for device in inventory:
                    print(device.id, device.name, "OpenRGB SDK", "· active",
                          device.active_mode or "unknown", "·", persistence.capability(device, inventory))
                    print("  ID", device.binding if device.binding in known else "group only")
                    for index, (name, count) in enumerate(device.zones):
                        print(f"  [{index}] {name} ({count} LEDs)")
                return
    devices = openrgb.discover()
    for device in devices:
        print(device.index, device.name, "OpenRGB", device.mode or "unsupported")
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


def doctor(test_server=False):
    settings = profiles.server_settings()
    print("Server policy", settings["server"], "· preferred endpoint", f"127.0.0.1:{settings['port']}")
    if test_server:
        from . import sdk
        with sync.locked():
            sync.require_idle()
            started = time.monotonic()
            with server.session(settings) as endpoint:
                print("Temporary" if endpoint.owned else "Existing", "OpenRGB SDK", endpoint.port)
                with sdk.connect(endpoint) as client:
                    inventory = client.devices()
                known = openrgb.unique(inventory)
                print(len(inventory), "controllers detected")
                for device in inventory:
                    mode = device.sync_modes[0][0] if device.sync_modes else "unsupported"
                    live = "live preview" if device.binding in known and device.pixels else "screen only"
                    print(device.name, "· active", device.active_mode, "· sync", mode, "·", live)
                print(f"Discovery took {time.monotonic() - started:.2f}s")
            print("Temporary server stopped" if endpoint.owned else "Existing server left running")
        return 0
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
    previous = profiles.server_settings()
    endpoint = None
    systemctl("daemon-reload")
    with sync.locked():
        sync.require_idle()
        config.CONFIG.parent.mkdir(parents=True, exist_ok=True)
        try:
            with config.CONFIG.open("x") as file:
                file.write(config.DEFAULT)
        except FileExistsError:
            pass
        settings = profiles.server_settings(configured=True)
        if previous != settings:
            systemctl("stop", server.SESSION_UNIT)
        profiles.write(profiles.server_settings_file(), json.dumps(settings))
        if settings["server"] == "session":
            try:
                with server.session(settings, allow_start=False):
                    pass
            except server.Unavailable:
                systemctl("stop", server.SESSION_UNIT)
            systemctl("enable", "--now", server.SESSION_UNIT)
            with server.session(settings, allow_start=False) as endpoint:
                devices = openrgb.discover(endpoint)
        else:
            if subprocess.run(["systemctl", "--user", "is-enabled", "--quiet", server.SESSION_UNIT],
                              check=False, timeout=10).returncode == 0:
                systemctl("disable", "--now", server.SESSION_UNIT)
            devices = listing()
    if config.SCHEME.exists():
        sync.plan(devices, endpoint=endpoint)
    else:
        print("Waiting for the first Caelestia palette")
    systemctl("enable", *UNITS)
    systemctl("start", UNITS[0])
    systemctl("start", UNITS[1])
    print("Automatic synchronization enabled. Run caelestia-rgb calibrate to fine-tune lighting.")


def disable():
    systemctl("disable", "--now", *UNITS)
    with sync.locked():
        sync.require_idle()
        systemctl("disable", "--now", server.SESSION_UNIT)
        persistence.cancel()


def main():
    parser = argparse.ArgumentParser(prog="caelestia-rgb")
    parser.add_argument("--version", action="version", version=__version__)
    actions = {"setup": setup, "sync": lambda: sync.run(coalesce="INVOCATION_ID" in os.environ), "list": lambda: listing(True),
               "preview": lambda: sync.plan(openrgb.discover()), "doctor": doctor,
               "disable": disable}
    commands = parser.add_subparsers(dest="command")
    for name in actions:
        sub = commands.add_parser(name)
        if name == "doctor":
            sub.add_argument("--test-server", action="store_true")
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
    commands.add_parser("_serve-openrgb", help=argparse.SUPPRESS)
    args = parser.parse_args()
    command = args.command
    if not command:
        parser.print_help()
        return 0
    if os.geteuid() == 0 and (command in ("setup", "sync", "disable", "persist", "calibrate", "profile", "_serve-openrgb") or getattr(args, "test_server", False)):
        parser.error("Run as your desktop user")
    try:
        if command == "_serve-openrgb":
            return server.serve(profiles.server_settings())
        if command == "doctor":
            return doctor(args.test_server)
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
                    if args.due is not None:
                        timer = persistence.timer_file()
                        if not timer.exists() or timer.read_text() != args.due:
                            return 0
                    wanted = persistence.targets()
                    if args.device is not None and args.device not in wanted:
                        raise ValueError("Persistence is not enabled for this device")
                    if wanted:
                        with server.session(profiles.server_settings()) as endpoint:
                            persistence.evaluate(manual=args.device, due=args.due, endpoint=endpoint)
            return 0
        result = actions[command]()
        return result if isinstance(result, int) else 0
    except ERRORS as error:
        print(f"caelestia-rgb: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
