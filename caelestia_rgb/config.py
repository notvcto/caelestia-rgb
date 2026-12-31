import math
import os
from pathlib import Path
import tomllib

HOME = Path.home()
CONFIG = Path(os.getenv("XDG_CONFIG_HOME", HOME / ".config")) / "caelestia-rgb/config.toml"
SCHEME = Path(os.getenv("XDG_STATE_HOME", HOME / ".local/state")) / "caelestia/scheme.json"
DEFAULT = '[defaults]\ncolour = "primary"\nsaturation = 1.0\n\n[openrgb]\nserver = "session"\n'


def number(key, value, low, high):
    if type(value) not in (float, int) or not low <= value <= high:
        raise ValueError(f"Invalid {key} (expected {low} to {high})")


def adjustments(table):
    if "brightness" in table:
        number("brightness", table["brightness"], 0, 2)
    for key, low, high in (("gamma", .1, 5), ("black_point", 0, .25), ("gain", 0, 4)):
        if key not in table:
            continue
        values = table[key]
        if key == "gamma" and not isinstance(values, list):
            number(key, values, low, high)
            continue
        if not isinstance(values, list) or len(values) != 3:
            raise ValueError(f"{key} needs three RGB values")
        for value in values:
            number(key, value, low, high)


def corrections(rules):
    if not isinstance(rules, list):
        raise ValueError("hue_corrections must be a list")
    keys = {"name", "enabled", "hue", "width", "saturation_max", "gain", "brightness", "saturation"}
    for rule in rules:
        if not isinstance(rule, dict) or rule.keys() - keys:
            raise ValueError("Invalid hue correction")
        if not isinstance(rule.get("name", ""), str) or type(rule.get("enabled", True)) is not bool:
            raise ValueError("Expected a correction name and boolean enabled flag")
        adjustments(rule)
        number("saturation", rule.get("saturation", 1), 0, 1e308)
        if "saturation_max" in rule:
            if "hue" in rule or "width" in rule:
                raise ValueError("Choose saturation_max or hue and width")
            number("saturation_max", rule["saturation_max"], 0, 1)
        else:
            number("hue", rule.get("hue"), 0, 359)
            number("width", rule.get("width"), 1, 180)


def validate(table, *, device=False):
    if not isinstance(table, dict):
        raise ValueError("Expected settings table")
    unknown = table.keys() - {"enabled", "colour", "saturation", "saturation_override"}
    unknown -= {"gain", "gamma", "brightness", "temperature", "black_point", "hue_corrections"}
    adjustments(table)
    number("temperature", table.get("temperature", 6500), 1000, 12000)
    corrections(table.get("hue_corrections", []))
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


def resolve(defaults, devices, name):
    settings = defaults.copy()
    local = devices.get(name, {})
    if "saturation" in local:
        settings.pop("saturation_override", None)
    if "saturation_override" in local:
        settings.pop("saturation", None)
    if "zones" in local and "zones" in settings:
        zones = dict(settings["zones"])
        for zone in local["zones"]:
            zones[zone] = resolve(zones.get(zone, {}), local["zones"], zone)
        return settings | local | {"zones": zones}
    return settings | local


def load(path=None):
    from . import profiles
    if path is not None:
        data = profiles.validate(tomllib.loads(profiles.read(path, True)), True)
        return data.get("defaults", {}), data.get("devices", {})
    return profiles.resolved()[:2]
