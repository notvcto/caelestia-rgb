from unittest import TestCase
from caelestia_rgb.palette import colour


class Palette(TestCase):
    def test_calibration(self):
        p = {"primary": "#bcc5ee"}
        self.assertEqual(colour(p, {}), "bcc5ee")
        self.assertEqual(colour(p, {"saturation": 2.65}), "6a81ee")
        self.assertEqual(colour(p, {"saturation_override": .95}), "0c35ee")
        self.assertEqual(colour({"primary": "aaaaaa"}, {"saturation_override": .9}), "aaaaaa")
        self.assertEqual(colour({"primary": "ff8080"}, {"saturation": 5}), "ff0000")

    def test_invalid(self):
        for value in ("##ffeeaa", "abc", None, "ff0000;", 1):
            with self.assertRaises(ValueError):
                colour({"primary": value}, {})
