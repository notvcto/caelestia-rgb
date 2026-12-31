"""Own the interactive session without blocking systemd between frames."""
import fcntl
import sys
from contextlib import ExitStack, nullcontext

from . import config, openrgb, palette, profiles, server, sync


class Offline:
    def __init__(self, reason):
        self.reason = reason

    def __call__(self, *args):
        return "Screen only · " + self.reason

    def reset(self):
        pass


def run(args):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("Calibration requires an interactive terminal")
    from . import live, ui
    if args.zone and not (args.device or args.id):
        raise ValueError("Choose --device or --id for a zone")
    committed = deferred = False
    with sync.session_file().open("a+") as session:
        with sync.locked():
            sync.require_idle()
            fcntl.flock(session, fcntl.LOCK_EX | fcntl.LOCK_NB)
            session.truncate(0)
        try:
            current = profiles.active()
            file = profiles.path(current) if current else config.CONFIG
            original = profiles.read(file, not current)
            policy = profiles.read(config.CONFIG, True)
            data = profiles.appearance(profiles.base_data(), current)
            defaults, groups, _ = profiles.resolved(data=data)
            colours = palette.read(config.SCHEME)
            with ExitStack() as stack:
                endpoint = None
                reason = "Offline"
                devices = []
                if not args.offline:
                    try:
                        endpoint = stack.enter_context(server.session(profiles.server_settings()))
                        devices = openrgb.identify(openrgb.discover(endpoint), endpoint)
                    except server.Unavailable as exc:
                        endpoint = None
                        reason = str(exc)

                enabled = [d for d in devices if d.mode and
                           config.resolve(defaults, groups, d.name).get("enabled", True)]
                if endpoint is None:
                    enabled = [openrgb.Device(i, name, "Static", tuple(settings.get("zones", {})))
                               for i, (name, settings) in enumerate(data.get("devices", {}).items())
                               if config.resolve(defaults, groups, name).get("enabled", True)]
                if args.id:
                    matches = [d for d in enabled if d.identity and d.identity.startswith(args.id)]
                    if len(matches) != 1:
                        raise ValueError("Unknown or ambiguous device ID")
                    args.id = matches[0].identity
                try:
                    with (nullcontext(Offline(reason)) if endpoint is None else live.Preview(enabled, endpoint)) as preview:
                        result = ui.run(args, enabled, data, colours, preview)
                finally:
                    if endpoint is not None:
                        # SDK snapshots can differ from the physical lighting at startup.
                        with sync.locked():
                            devices = openrgb.discover(endpoint)
                            openrgb.apply(sync.plan(devices, endpoint=endpoint), endpoint)
                if result:
                    edited, name = result
                    with sync.locked():
                        if current != profiles.active() or profiles.read(config.CONFIG, True) != policy:
                            raise ValueError("Configuration changed externally. Reload and retry")
                        profiles.validate(edited)
                        if endpoint is not None:
                            sync.plan(devices, profiles.resolved(data=edited), quiet=True, endpoint=endpoint)
                        if name:
                            profiles.save(name, edited)
                            profiles.write(profiles.marker(), name)
                        else:
                            profiles.edit(file, original, edited)
                        committed = True
        finally:
            with sync.locked():
                deferred = session.seek(0, 2) > 0
                fcntl.flock(session, fcntl.LOCK_UN)
            if deferred or (committed and not args.offline):
                sync.run(coalesce=True)
