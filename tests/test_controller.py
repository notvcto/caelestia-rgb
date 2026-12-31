from struct import pack
from unittest import TestCase

from caelestia_rgb.controller import parse


def text(string):
    return pack("<H", len(string) + 1) + string + b"\0"


def packet(flags=0x100, label=b"Static", serial=b"unique", active=0, source=1):
    body = pack("<I", 5) + b"".join(map(text, [b"Board", b"Vendor", b"", b"", serial, b""]))
    raw = text(label) + pack("<I36xIH", flags, source, 0)
    body += pack("<HI", 1, active) + raw
    body += pack("<H", 1) + text(b"Zone") + bytes(30) + text(b"")
    body += pack("<H", 1) + text(b"LED") + pack("<H4s", 1, b"\x11\x22\x33\0")
    body += bytes(6) + text(b"") + pack("<IB", 1, 0)
    return pack("<I", 4 + len(body)) + body, raw


class ControllerTests(TestCase):
    def test_static(self):
        data, raw = packet()
        device = parse(4, data)
        self.assertTrue(device.eligible)
        self.assertEqual(device.colour, "112233")
        self.assertEqual(device.payload, pack("<II", len(raw) + 8, 0) + raw)

    def test_unsupported(self):
        for args in (dict(flags=0), dict(flags=0x300), dict(label=b"Direct"),
                     dict(serial=b""), dict(source=3)):
            self.assertFalse(parse(4, packet(**args)[0]).eligible)

    def test_invalid(self):
        data, _ = packet()
        for bad in (data[:-1], packet(active=7)[0], pack("<I", len(data)-1) + data[4:-1]):
            with self.assertRaises(ValueError):
                parse(4, bad)

    def test_explain_ineligible(self):
        for options, reason in ((dict(flags=0), "does not advertise"),
                                (dict(flags=0x300), "automatically"),
                                (dict(serial=b""), "identity"),
                                (dict(label=b"Direct"), "no Static"),
                                (dict(source=3), "nonuniform")):
            self.assertIn(reason, parse(4, packet(**options)[0]).reason)

    def test_static_supported_but_not_active(self):
        data, raw = packet()
        offset = data.index(raw)
        direct = raw.replace(b"Static", b"Direct")
        body = data[4:offset-6] + pack("<HI", 2, 0) + direct + data[offset:]
        device = parse(4, pack("<I", len(body)+4) + body)
        self.assertFalse(device.eligible)
        self.assertIn("active mode is Direct", device.reason)

    def test_static_random_can_select_advertised_per_led_mode(self):
        data, _ = packet(flags=0x130, source=3)
        device = parse(4, data)
        self.assertFalse(device.eligible)
        name, count, mode, header = device.sync_modes[0]
        self.assertEqual((name, count, mode[-6:], header), ("Static", 1, pack("<IH", 1, 0), b""))
