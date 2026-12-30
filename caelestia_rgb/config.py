import math
import os
from pathlib import Path
import tomllib

HOME = Path.home()
CONFIG = Path(os.getenv("XDG_CONFIG_HOME", HOME / ".config")) / "caelestia-rgb/config.toml"
SCHEME = Path(os.getenv("XDG_STATE_HOME", HOME / ".local/state")) / "caelestia/scheme.json"
DEFAULT = '[defaults]\ncolour = "primary"\nsaturation = 1.0\n'


def validate(table, *, device=False):
    if not isinstance(table, dict):
        raise ValueError("Expected settings table")
    unknown = table.keys() - {"enabled", "colour", "saturation", "saturation_override"}
    if device:
        unknown -= {"persist", "persist_interval", "zones"}
        interval = table.get("persist_interval", "instant")
        if interval != "instant" and (type(interval) is not int or interval < 0):
            raise ValueError('persist_interval must be "instant" or nonnegative whole seconds')
        zones = table.get("zones", {})
        if not isinstance(zones, dict):
            raise ValueError("zones must be a table of named zones")
        for name, settings in zones.items():
            if not name.strip():
                raise ValueError("Empty zone name")
            validate(settings)
            if "enabled" in settings:
                raise ValueError("enabled applies to the whole device")
        if type(table.get("persist", False)) is not bool:
            raise ValueError("persist must be boolean")
    if unknown:
        raise ValueError(f"Unknown settings: {sorted(unknown)}")
    if type(table.get("enabled", True)) is not bool:
        raise ValueError("enabled must be boolean")
    if not isinstance(table.get("colour", ""), str):
        raise ValueError("colour must be a palette key")
    if "saturation" in table and "saturation_override" in table:
        raise ValueError("Choose only one saturation setting per table")
    for key in ("saturation", "saturation_override"):
        value = table.get(key, 0)
        if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
            raise ValueError(f"Invalid {key}")
    if table.get("saturation_override", 0) > 1:
        raise ValueError("saturation_override must be between 0 and 1")


def load(path=None):
    path = path or CONFIG
    try:
        data = tomllib.loads(path.read_text())
    except FileNotFoundError:
        data = {}
    if data.keys() - {"defaults", "devices"}:
        raise ValueError("Only defaults and devices tables are supported")
    defaults = data.get("defaults", {})
    devices = data.get("devices", {})
    validate(defaults)
    if not isinstance(devices, dict):
        raise ValueError("Expected devices table")
    for settings in devices.values():
        validate(settings, device=True)
    return defaults, devices


def resolve(defaults, devices, name):
    settings = defaults.copy()
    local = devices.get(name, {})
    if "saturation" in local:
        settings.pop("saturation_override", None)
    return settings | local
