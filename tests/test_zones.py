from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from caelestia_rgb import config, openrgb, persistence, sync


class Zones(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(config, "CONFIG", root / "config.toml"))
        self.enterContext(patch.object(config, "SCHEME", Path("tests/fixtures/scheme.json")))
        self.run_cli = self.enterContext(patch.object(openrgb, "_run"))
        self.run_cli.return_value = "3: Board\n Modes: [Static]\n Zones: Back 'Front fans'\n"
        self.devices = openrgb.discover()
        self.run_cli.reset_mock()

    def test_batch(self):
        config.CONFIG.write_text("""[devices.Board]
saturation_override = 0.95
persist = true
[devices.Board.zones."Front fans"]
colour = "tertiary"
saturation = 1
""")
        assignments = sync.plan(self.devices)
        self.run_cli.assert_not_called()
        self.assertEqual(persistence.targets(), {})
        openrgb.apply(assignments)
        self.run_cli.assert_called_once_with([
            "--device", "3", "--zone", "0", "--mode", "Static", "--color", "0c35ee",
            "--device", "3", "--zone", "1", "--mode", "Static", "--color", "FF0000"])

    def test_invalid_zones(self):
        for setting in ('Missing.colour="primary"', 'Back.persist=true', 'Back.saturation=-1',
                        'Back.colour="invalid"', 'Back.enabled=false'):
            config.CONFIG.write_text("[devices.Board.zones]\n" + setting)
            with self.assertRaises(ValueError):
                sync.plan(self.devices)
        self.run_cli.assert_not_called()
