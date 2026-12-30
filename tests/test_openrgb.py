from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from caelestia_rgb import openrgb
from caelestia_rgb.openrgb import Device


@patch("caelestia_rgb.openrgb.subprocess.run")
class OpenRGBTests(TestCase):
    def test_discover_and_batch(self, run):
        run.return_value.stdout = (Path(__file__).parent / "fixtures/openrgb.txt").read_text()
        board, keyboard = openrgb.discover()
        self.assertEqual(keyboard, Device(1, "Razer Huntsman Mini", "Static", ("Keyboard",)))
        self.assertEqual(run.call_args.args[0], ["openrgb", "--list-detailed"])
        self.assertEqual(run.call_args.kwargs["env"]["LC_ALL"], "C")
        openrgb.apply([(board, "ff0000"), (keyboard, "00ffff")])
        self.assertEqual(run.call_args.args[0], [
            "openrgb", "--device", "0", "--mode", "Static", "--color", "ff0000",
            "--device", "1", "--mode", "Static", "--color", "00ffff",
        ])

    def test_identical_names_different_modes(self, run):
        run.return_value.stdout = (
            "warning\n2: RAM: 'A'\n  Modes: [Direct]\n"
            "3: RAM: 'A'\n  Modes: 'Static wave' [Off]\n"
        )
        self.assertEqual(openrgb.discover(), [
            Device(2, "RAM: 'A'", "Direct"), Device(3, "RAM: 'A'", None),
        ])

    def test_duplicate_index(self, run):
        run.return_value.stdout = "0: a\n0: b\n"
        with self.assertRaises(ValueError):
            openrgb.discover()

    def test_no_untargeted_writes(self, run):
        openrgb.apply([])
        for device, colour in [(Device(2, "A", None), "000000"),
                               (Device(1, "B", "Static"), "random")]:
            with self.assertRaises(ValueError):
                openrgb.apply([(device, colour)])
        run.assert_not_called()

    @patch("caelestia_rgb.sdk.connect")
    def test_managed_endpoint(self, connect, run):
        from caelestia_rgb import controller, server
        from test_controller import packet
        endpoint = server.Endpoint(45533)
        client = connect.return_value.__enter__.return_value
        client.devices.return_value = [controller.parse(5, packet()[0])]
        device, = openrgb.discover(endpoint)
        openrgb.apply([(device, "010203")], endpoint)
        connect.assert_called_with(endpoint)
        client.paint.assert_called_once()
        client.save.assert_not_called()
        run.assert_not_called()

    @patch("caelestia_rgb.sdk.connect")
    def test_managed_switch_uses_verified_controller(self, connect, run):
        from struct import pack
        from caelestia_rgb import controller, server
        from test_controller import packet
        data, raw = packet()
        start = data.index(raw)
        body = data[4:start-6] + pack("<HI", 2, 0) + raw.replace(b"Static", b"Moving") + data[start:]
        board = controller.parse(77, pack("<I", len(body)+4) + body)
        client = connect.return_value.__enter__.return_value
        client.devices.return_value = [board]
        endpoint = server.Endpoint(42000)
        target, = openrgb.discover(endpoint)
        openrgb.apply([(target, "112233")], endpoint)
        client.request.assert_called_once_with(1101, 77, pack("<II", len(raw)+8, 1) + raw)
        client.save.assert_not_called()
        client.devices.return_value = []
        with self.assertRaises(ValueError):
            openrgb.apply([(target, "112233")], endpoint)
        run.assert_not_called()
