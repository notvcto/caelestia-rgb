import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from caelestia_rgb.ui import Calibration
from caelestia_rgb.openrgb import Device


class TestUI(unittest.IsolatedAsyncioTestCase):
    async def test_calibrate(self):
        args = SimpleNamespace(device="Board", id=None, zone="Fans", advanced=False)
        device = Device(0, "Board", "Static", ("Fans",))
        app = Calibration(args, [device], {}, {"primary": "123456"}, Mock(return_value="Screen"))
        async with app.run_test(size=(105, 40)) as pilot:
            await pilot.click("#minus")
            await pilot.press("ctrl+z")
            self.assertEqual(app.data, {})
            await pilot.press("ctrl+y")
            await pilot.click("#next")
            await pilot.click("#advanced")
            await pilot.click("#add")
            await pilot.click("#plus")
            await pilot.press("ctrl+s")
            await pilot.click("#save")
        fans = app.return_value[0]["devices"]["Board"]["zones"]["Fans"]
        self.assertEqual(fans["brightness"], .99)
        self.assertEqual(fans["hue_corrections"][0]["hue"], 1)

    async def test_port_warning_cancel_and_palette_change(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from caelestia_rgb import config

        args = SimpleNamespace(device=None, id="port:1", zone=None, advanced=True)
        device = Device(0, "Board", "Static", identity="port:1")
        preview = Mock(return_value="Screen only")
        with TemporaryDirectory() as root, patch.object(config, "SCHEME", Path(root)/"palette"), \
                patch.object(config, "CONFIG", Path(root)/"config"):
            config.CONFIG.write_text('[devices.Board]\npersist=true\npersist_interval="instant"')
            app = Calibration(args, [device], {}, {"primary": "123456"}, preview)
            async with app.run_test(size=(100, 35)) as pilot:
                await pilot.click("#minus")
                config.SCHEME.write_text('{"colours":{"primary":"abcdef"}}')
                app.poll_scheme()
                await pilot.pause()
                self.assertEqual(app.source, "abcdef")
                app.custom = "00ffff"
                app.render_values()
                config.SCHEME.write_text('{"colours":{"primary":"fedcba","secondary":"010203"}}')
                app.poll_scheme()
                await pilot.pause()
                self.assertEqual(app.source, "00ffff")
                self.assertEqual(app.samples["primary"], "fedcba")
                await pilot.press("escape")
                warning = str(app.query_one("#diff").render())
                self.assertIn("port binding", warning)
                self.assertIn("instant", warning)
                await pilot.click("#discard")
        self.assertIsNone(app.return_value)
