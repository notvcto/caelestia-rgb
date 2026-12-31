"""OpenRGB protocol 6 controller descriptions and SaveMode payloads."""
import re
from dataclasses import dataclass
from hashlib import sha256
from struct import pack, unpack


@dataclass(frozen=True)
class Controller:
    id: int
    name: str
    identity: str
    eligible: bool
    colour: str
    payload: bytes
    reason: str
    binding: str = ""
    zones: tuple = ()
    pixels: tuple = ()
    mode_header: bytes = b""
    active_mode: str = ""
    sync_modes: tuple = ()

    def span(self, zone):
        if not self.pixels:
            raise ValueError("Need active volatile Static or Direct mode")
        if zone is None:
            return slice(0, len(self.pixels))
        names = [name for name, count in self.zones]
        if self.mode_header or names.count(zone) != 1 or sum(n for _, n in self.zones) != len(self.pixels):
            raise ValueError("No independent LED mapping")
        i = names.index(zone)
        offset = sum(n for _, n in self.zones[:i])
        size = self.zones[i][1]
        if not size:
            raise ValueError("Zone has no LEDs")
        return slice(offset, offset + size)



def parse(id: int, data: bytes) -> Controller:
    pos = 0

    def take(count):
        nonlocal pos
        pos += count
        if pos > len(data):
            raise ValueError("Truncated OpenRGB controller")
        return data[pos-count:pos]

    def number(size=2):
        return int.from_bytes(take(size), "little")

    def text(size=2):
        raw = take(number(size))
        if not raw.endswith(b"\0") or b"\0" in raw[:-1]:
            raise ValueError("Malformed OpenRGB string")
        return raw[:-1].decode()

    def colours():
        return [take(4)[:3] for _ in range(number())]

    def mode():
        start = pos
        label = text()
        flags = number(4)
        take(32)  # Speed, brightness, colour ranges and current speed/brightness
        take(4)  # Direction
        source = number(4)
        values = colours()
        return label, flags, source, values, data[start:pos]

    def matrix():
        size = number()
        if size:
            height, width = unpack("<II", take(8))
            if 8 + height * width * 4 != size:
                raise ValueError("Invalid matrix size")
            take(size - 8)

    if number(4) != len(data):
        raise ValueError("Invalid controller size")
    kind = number(4)
    name, vendor, description, _, serial, location = (text() for _ in range(6))
    count, active = number(), number(4)
    if not name or (count and active >= count):
        raise ValueError("Invalid controller name or mode")
    chosen = None
    static_flags = None
    modes = []
    for index in range(count):
        item = mode()
        if item[0] in ("Static", "Direct") and not item[1] & 0x200:
            label, flags, source, values, raw = item
            if label == "Static" and source == 3 and not values and flags & 0x20:
                # Select per-LED colour when the controller advertises it but reports random.
                source = 1
                raw = raw[:-6] + pack("<IH", source, 0)
            modes.append((label, source, len(values), pack("<II", len(raw)+8, index) + raw))
        if item[0] == "Static":
            static_flags = item[1]
        if active == index:
            chosen = item
    zones = []
    independent = False
    for _ in range(number()):
        zone = text()
        take(12)
        zones.append((zone, number(4)))
        matrix()
        for _ in range(number()):
            text()
            take(12)
            matrix()
            take(4)
        take(8)  # Zone flags and active mode
        for _ in range(number()):
            independent = True
            mode()
        text()
    leds = number()
    for _ in range(leds):
        text()
    pixels = colours()
    for _ in range(number()):
        text()
    take(4)  # Controller flags
    text()
    text(4)
    if pos != len(data):
        raise ValueError("Trailing OpenRGB data")

    identity = colour = ""
    payload = b""
    if serial.strip() or (kind == 0 and vendor and description):
        key = "\0".join((str(kind), vendor, name, serial.strip() or description))
        identity = sha256(key.encode()).hexdigest()
    if chosen and identity and not independent:
        label, flags, source, values, raw = chosen
        if source == 1 and len(pixels) == leds:
            values = pixels
        elif source != 2:
            values = []
        if values and len(set(values)) == 1:
            colour = values[0].hex()
        if label == "Static" and flags & 0x300 == 0x100 and colour:
            payload = pack("<II", len(raw) + 8, active) + raw
    if payload:
        reason = ""
    elif static_flags is None:
        reason = "no Static mode"
    elif static_flags & 0x200:
        reason = "Static saves automatically, explicit saves blocked"
    elif not static_flags & 0x100:
        reason = "Static does not advertise manual save"
    elif not identity:
        reason = "missing stable device identity"
    elif independent:
        reason = "independent zone modes are unsupported"
    elif chosen and chosen[0] != "Static":
        reason = f"Static supports manual save, active mode is {chosen[0]}"
    elif not colour:
        reason = "Static colour missing or nonuniform"
    else:
        reason = "active mode does not allow manual save"
    binding = ""
    if serial.strip().lower() not in ("", "none", "unknown", "n/a", "default string") and serial.strip("0 "):
        binding = "serial:" + identity
    elif not serial.strip() and identity:
        binding = "board:" + identity
    elif re.fullmatch(r"(?:USB: )?\d+-\d+(?:\.\d+)*|(?:PCI: )?[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.\d", location):
        binding = "port:" + sha256("\0".join((vendor, name, location)).encode()).hexdigest()

    live = ()
    header = b""
    if chosen and not independent:
        label, flags, source, _, raw = chosen
        if label in ("Static", "Direct") and not flags & 0x200:
            if source == 1 and len(pixels) == leds:
                live = tuple(pixels)
            elif source == 2 and chosen[3]:
                live = tuple(chosen[3])
                header = pack("<II", len(raw) + 8, active) + raw[:-4*len(live)]
    usable = []
    if not independent:
        for label, source, count, packet in modes:
            if source == 1 and leds and len(pixels) == leds:
                usable.append((label, leds, packet, b""))
            elif source == 2 and count:
                usable.append((label, count, packet, packet[:-4*count]))
    return Controller(id, name, identity, bool(payload), colour, payload, reason,
                      binding, tuple(zones), live, header, chosen[0] if chosen else "", tuple(sorted(usable, reverse=True)))
