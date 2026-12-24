import colorsys
import json
import re


def read(path):
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or not isinstance(data.get("colours"), dict):
        raise ValueError("Expected Caelestia scheme with colours")
    return data["colours"]


def colour(palette, settings):
    key = settings.get("colour", "primary")
    value = palette.get(key)
    if not isinstance(value, str) or not re.fullmatch("#?[a-fA-F0-9]{6}", value):
        raise ValueError(f"Missing or invalid palette colour: {key}")
    value = value.removeprefix("#")
    multiplier = settings.get("saturation", 1)
    if multiplier == 1 and "saturation_override" not in settings:
        return value
    h, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in bytes.fromhex(value)))
    if not s:
        return value
    s = settings.get("saturation_override", min(1, s * multiplier))
    return bytes(round(x * 255) for x in colorsys.hsv_to_rgb(h, s, v)).hex()
