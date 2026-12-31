"""Appearance snapshots. Hardware policy always comes from the base file."""
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import tomllib

from . import config

SERVER_DEFAULTS = dict(server="auto", port=6742, startup_timeout=20)
POLICY = {"enabled", "persist", "persist_interval"}


def marker():
    return config.SCHEME.parent.parent / "caelestia-rgb" / "active-profile"


def folder():
    directory = config.CONFIG.parent / "profiles"
    if directory.is_symlink():
        raise ValueError("Unsafe profiles directory")
    return directory


def path(name):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
        raise ValueError("Use 1–64 letters, digits, underscores or hyphens")
    return folder() / (name + ".toml")


def read(file, optional=False):
    if file.is_symlink():
        raise ValueError(f"Refusing symlink {file}")
    try:
        return file.read_text()
    except FileNotFoundError:
        if optional:
            return ""
        raise ValueError(f"Missing {file}. Run caelestia-rgb profile base") from None


def active():
    return read(marker(), True).strip()


def write(file, text):
    if file.is_symlink():
        raise ValueError(f"Refusing symlink {file}")
    file.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=file.parent, delete=False) as tmp:
        tmp.write(text)
    temp = Path(tmp.name)
    try:
        if file.exists():
            temp.chmod(file.stat().st_mode & 0o777)
        temp.replace(file)
    finally:
        temp.unlink(missing_ok=True)


def validate(data, base=False):
    if "openrgb" in data:
        options = data["openrgb"]
        if not base:
            raise ValueError("OpenRGB settings belong in the base configuration")
        if not isinstance(options, dict) or options.keys() - SERVER_DEFAULTS.keys():
            raise ValueError("Invalid [openrgb] settings")
        if options.get("server", "auto") not in ("auto", "session", "existing", "disabled"):
            raise ValueError("openrgb.server must be auto, session, existing or disabled")
        for key, low, high in (("port", 1024, 65535), ("startup_timeout", 5, 60)):
            value = options.get(key, SERVER_DEFAULTS[key])
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"openrgb.{key} must be a whole number from {low} to {high}")
    if data.keys() - {"defaults", "devices", "instances", "openrgb"}:
        raise ValueError("Unknown configuration section")
    defaults = data.get("defaults", {})
    config.validate(defaults)
    if not base and POLICY.intersection(defaults):
        raise ValueError("Profiles cannot set hardware policy")
    for group in ("devices", "instances"):
        entries = data.get(group, {})
        if not isinstance(entries, dict):
            raise ValueError(f"Invalid {group}")
        for key, item in entries.items():
            if not isinstance(item, dict) or not key.strip():
                raise ValueError(f"Invalid {group} entry")
            settings = item.copy()
            if group == "instances":
                name = settings.pop("name", None)
                if not isinstance(name, str) or not name.strip() or not re.fullmatch(r"(serial|port|board):[0-9a-f]{64}", key):
                    raise ValueError("Invalid hardware identity or missing name")
            config.validate(settings, device=True)
            if (not base or group == "instances") and POLICY.intersection(settings):
                raise ValueError("Hardware policy belongs in base device settings")
    return data


def base_data():
    return validate(tomllib.loads(read(config.CONFIG, True)), True)


def server_settings_file():
    return marker().with_name("openrgb-settings.json")


def server_settings(*, configured=False):
    options = base_data().get("openrgb", {})
    if not configured:
        saved = read(server_settings_file(), optional=True)
        if saved:
            options = json.loads(saved)
            validate({"openrgb": options}, base=True)
    return SERVER_DEFAULTS | options


def appearance(base, name):
    if name:
        return validate(tomllib.loads(read(path(name))))
    def strip(item):
        return {k: v for k, v in item.items() if k not in POLICY}
    return dict(defaults=strip(base.get("defaults", {})),
                devices={n: strip(d) for n, d in base.get("devices", {}).items()},
                instances=base.get("instances", {}))


def resolved(name=None, data=None):
    base = base_data()
    look = data if data is not None else appearance(base, active() if name is None else name)
    def combine(item, policy):
        return item | {k: v for k, v in policy.items() if k in POLICY}
    devices = dict(look.get("devices", {}))
    for key, policy in base.get("devices", {}).items():
        devices[key] = combine(devices.get(key, {}), policy)
    return combine(look.get("defaults", {}), base.get("defaults", {})), devices, look.get("instances", {})


def save(name, data, force=False):
    import tomlkit
    target = path(name)
    if target.exists() and not force:
        raise ValueError("Profile exists. Choose another name or use --force")
    text = tomlkit.dumps(validate(data))
    if target.exists():
        write(target.with_suffix(".bak"), read(target))
    write(target, text)


def edit(file, original, data):
    import tomlkit
    def update(doc, new):
        for key in list(doc):
            if key not in new:
                del doc[key]
        for key, value in new.items():
            if isinstance(value, dict) and isinstance(doc.get(key), dict):
                update(doc[key], value)
            elif doc.get(key) != value:
                doc[key] = value
    doc = tomlkit.parse(original)
    if file == config.CONFIG:
        defaults, devices, instances = resolved(data=data)
        data = dict(defaults=defaults, devices=devices, instances=instances)
        if "openrgb" in doc:
            data["openrgb"] = doc["openrgb"].unwrap()
    validate(data, file == config.CONFIG)
    update(doc, data)
    text = tomlkit.dumps(doc)
    validate(tomllib.loads(text), file == config.CONFIG)
    if read(file, True) != original:
        raise ValueError("Configuration changed externally. Reload and retry")
    if original:
        write(file.with_suffix(".bak"), original)
    write(file, text)


def command(args):
    from . import sync, openrgb
    action = args.action
    current = active()
    if action == "list":
        print("Active:", current or "(base)")
        for file in sorted(folder().glob("*.toml")):
            print(file.stem)
        return
    name = "" if action == "base" else args.name
    if action == "preview":
        sync.plan(openrgb.discover(), resolved(name))
        return
    with sync.locked():
        sync.require_idle()
        if action == "save":
            save(name, appearance(base_data(), active()), args.force)
            return
        if action == "delete":
            if name == active():
                raise ValueError("Return to base before deleting the active profile")
            read(path(name))
            path(name).unlink()
            return
    sync.run(activate=name)
