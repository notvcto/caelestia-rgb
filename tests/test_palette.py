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

    def test_channel_adjustments(self):
        p = {"primary": "404040"}
        self.assertEqual(colour(p, {"gamma": [2, 1, 0.5]}), "804010")
        self.assertEqual(colour(p, {"gain": [4, 1, .5]}), "ff4020")
        self.assertEqual(colour(p, {"brightness": .5}), "202020")
        self.assertEqual(colour(p, {"black_point": [.25, 0, 0]}), "704040")
        self.assertEqual(colour({"primary": "000000"}, {"black_point": [.1]*3}), "000000")
        self.assertEqual(colour(p, {"temperature": 6500}), "404040")
        self.assertEqual(colour(p, {"temperature": 1000})[-2:], "00")
        self.assertLess(colour(p, {"temperature": 12000})[:2], "40")

    def test_hue_corrections(self):
        p = {"primary": "ff0000"}
        rule = {"hue": 350, "width": 20, "gain": [0, 1, 1]}
        self.assertEqual(colour(p, {"hue_corrections": [rule]}), "800000")
        self.assertEqual(colour(p, {"hue_corrections": [rule, rule]}), "400000")
        self.assertEqual(colour(p, {"hue_corrections": [dict(rule, width=10)]}), "ff0000")
        self.assertEqual(colour(p, {"hue_corrections": [dict(rule, enabled=False)]}), "ff0000")
        grey = {"primary": "888888"}
        self.assertEqual(colour(grey, {"hue_corrections": [rule]}), "888888")
        neutral = {"saturation_max": .1, "brightness": .5}
        self.assertEqual(colour(grey, {"hue_corrections": [neutral]}), "444444")
