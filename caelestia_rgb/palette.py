import colorsys
import json
import math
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
    stages = transform(value, settings)
    result = bytes(round(min(1, x) * 255) for x in stages["output"])
    return value if result == bytes.fromhex(value) and not stages["adjusted"] else result.hex()


def white(kelvin):
    """Tanner Helland's empirical Kelvin fit, in RGB channel units."""
    t = kelvin / 100
    r = 255 if t <= 66 else 329.698727446 * (t - 60) ** -.1332047592
    g = (99.4708025861 * math.log(t) - 161.1195681661 if t <= 66
         else 288.1221695283 * (t - 60) ** -.0755148492)
    b = 255 if t >= 66 else 0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307
    return tuple(min(255, max(0, x)) for x in (r, g, b))


NEUTRAL = white(6500)


def weight(rule, hue, saturation):
    if not rule.get("enabled", True):
        return 0
    if "saturation_max" in rule:
        return float(saturation <= rule["saturation_max"])
    if not saturation:
        return 0
    distance = abs((hue * 360 - rule["hue"] + 180) % 360 - 180)
    t = max(0, 1 - distance / rule["width"])
    return t * t * (3 - 2 * t)


def transform(value, settings):
    """Return normalized stages. Output above one indicates clipping."""
    raw = tuple(x / 255 for x in bytes.fromhex(value))
    h, s, v = colorsys.rgb_to_hsv(*raw)
    multiplier = settings.get("saturation", 1)
    adjusted = bool(s and (multiplier != 1 or "saturation_override" in settings))
    if adjusted:
        s = settings.get("saturation_override", min(1, s * multiplier))
    corrected = s
    factors = [1., 1., 1.]
    for rule in settings.get("hue_corrections", ()):
        w = weight(rule, h, s)
        if not w:
            continue
        corrected *= 1 + w * (rule.get("saturation", 1) - 1)
        brightness = 1 + w * (rule.get("brightness", 1) - 1)
        for i, gain in enumerate(rule.get("gain", (1, 1, 1))):
            factors[i] *= brightness * (1 + w * (gain - 1))
        if not all(map(math.isfinite, (*factors, corrected))):
            raise ValueError("Overlapping hue corrections are too strong")
    rgb = colorsys.hsv_to_rgb(h, min(1, corrected), v) if adjusted or corrected != s else raw
    temp = white(settings.get("temperature", 6500))
    gains = settings.get("gain", (1, 1, 1))
    gamma = settings.get("gamma", 1)
    if not isinstance(gamma, list):
        gamma = (gamma,) * 3
    black = settings.get("black_point", (0, 0, 0))
    levels = tuple(x * factors[i] * (temp[i] / NEUTRAL[i]) * gains[i] for i, x in enumerate(rgb))
    if max(levels) > 1e30:
        raise ValueError("Overlapping hue corrections are too strong")
    output = tuple((floor + (1 - floor) * x ** (1 / exponent)) * settings.get("brightness", 1)
                   if x else 0 for x, floor, exponent in zip(levels, black, gamma))
    return {"input": raw, "adjusted": adjusted, "balanced": levels, "output": output}
