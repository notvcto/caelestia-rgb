from unittest import TestCase
from tempfile import TemporaryDirectory
from pathlib import Path
from caelestia_rgb import config


class Config(TestCase):
    def test_validation(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            self.assertEqual(config.load(path), ({}, {}))
            for setting in ("saturation=-1", "enabled=2", "saturation=nan", "unknown=1",
                            "saturation_override=2", "saturation=1\nsaturation_override=1", "["):
                path.write_text("[defaults]\n" + setting)
                with self.assertRaises(ValueError):
                    config.load(path)

    def test_override(self):
        self.assertEqual(config.resolve({"saturation_override": .9}, {"x": {"saturation": 2}}, "x"),
                         {"saturation": 2})
        config.load(Path("config/config.example.toml"))

    def test_adjustment_validation(self):
        for key, value in (("gain", [1, 2]), ("gain", [1, 1, 5]), ("temperature", 999),
                           ("black_point", [0, .26, 0]), ("gamma", 0), ("gamma", [2, True, 1]),
                           ("brightness", float("inf")), ("brightness", float("nan")),
                           ("hue_corrections", [{"hue": 5, "width": 0}]),
                           ("hue_corrections", [{"hue": 1, "saturation_max": .5}]),
                           ("hue_corrections", [{"saturation_max": .5, "other": 1}])):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                config.validate({"zones": {"x": {key: value}}}, device=True)
        config.validate({"hue_corrections": [{"saturation_max": .1}, {"hue": 1, "width": 35}]})

    def test_reset_corrections(self):
        parent = {"saturation": 1.1, "hue_corrections": [{"saturation_max": .2}]}
        child = {"saturation_override": .7, "hue_corrections": []}
        self.assertEqual(config.resolve(parent, {"zone": child}, "zone"), child)
