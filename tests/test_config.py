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
