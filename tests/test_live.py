from dataclasses import replace
from struct import pack
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from caelestia_rgb import controller, live, openrgb, sdk
from test_controller import packet


class PreviewTests(TestCase):
    def setUp(self):
        self.board = controller.parse(7, packet()[0])
        self.target = openrgb.Device(0, "Board", "Static", identity=self.board.binding)

    def test_wire_format(self):
        client = sdk.Client(None)
        client.request = Mock()
        client.paint(self.board, self.board.pixels)
        client.request.assert_called_once_with(1050, 7, pack("<IH", 10, 1) + bytes.fromhex("11223300"))
        for flags in (0x200, 0x300):
            with self.assertRaises(ValueError):
                client.paint(controller.parse(7, packet(flags)[0]), self.board.pixels)

    def test_duplicate_ids(self):
        self.assertEqual(openrgb.unique([self.board, replace(self.board, id=8)]), {})

    def test_zones(self):
        board = replace(self.board, zones=(("A", 1), ("B", 1)), pixels=self.board.pixels * 2)
        self.assertEqual(board.span("B"), slice(1, 2))
        with self.assertRaises(ValueError):
            board.span("missing")

    @patch("caelestia_rgb.live.sdk.connect")
    def test_session(self, connect):
        client = connect.return_value.__enter__.return_value
        client.devices.return_value = [self.board]
        painted = Event()
        client.paint.side_effect = lambda *_: painted.set()
        endpoint = Mock(owned=True)
        with live.Preview([self.target], endpoint) as preview:
            self.assertIn("Screen only", preview(replace(self.target, identity=""), None, "ff0011"))
            self.assertEqual(preview(self.target, None, "ff0011"), "Live SDK · Temporary server")
            self.assertTrue(painted.wait(1))
        connect.assert_called_once_with(endpoint)
        self.assertEqual(client.paint.call_count, 2)
        client.paint.assert_called_with(self.board, self.board.pixels)
        client.save.assert_not_called()

    @patch("caelestia_rgb.sdk.connect")
    def test_reordered_identical_devices_bound_by_serial(self, connect):
        second = controller.parse(55, packet(serial=b"other")[0])
        client = connect.return_value.__enter__.return_value
        client.devices.side_effect = [[self.board, second], [second, self.board]]
        a, b = openrgb.identify([openrgb.Device(i, "Board", "Static") for i in [0, 1]])
        self.assertNotEqual(a.index, b.index)
        self.assertNotEqual(a.identity, b.identity)
        openrgb.apply([(a, "010203")])
        client.paint.assert_called_once_with(self.board, [bytes.fromhex("010203")])
        client.save.assert_not_called()

    @patch("caelestia_rgb.sdk.connect")
    def test_disconnected_device_cannot_be_replaced_by_same_name(self, connect):
        client = connect.return_value.__enter__.return_value
        client.devices.return_value = [controller.parse(7, packet(serial=b"other")[0])]
        with self.assertRaises(ValueError):
            openrgb.apply([(self.target, "010203")])
        client.paint.assert_not_called()


class CalibrationSessionTests(TestCase):
    def setUp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from caelestia_rgb import calibration, config

        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", XDG_RUNTIME_DIR=str(root)))
        self.enterContext(patch.object(config, "CONFIG", root / "config.toml"))
        self.enterContext(patch.object(config, "SCHEME", root / "state/caelestia/scheme.json"))
        config.SCHEME.parent.mkdir(parents=True)
        config.SCHEME.write_text('{"colours":{"primary":"ffffff"}}')
        config.CONFIG.write_text("[devices.Board]")
        self.enterContext(patch("sys.stdin.isatty", return_value=True))
        self.enterContext(patch("sys.stdout.isatty", return_value=True))
        self.session = self.enterContext(patch.object(calibration.server, "session"))
        self.discover = self.enterContext(patch.object(openrgb, "discover"))
        self.apply = self.enterContext(patch.object(openrgb, "apply"))
        self.editor = self.enterContext(patch("caelestia_rgb.ui.run", return_value=None))
        self.connect = self.enterContext(patch.object(sdk, "connect"))
        self.args = SimpleNamespace(id=None, zone=None, device=None, offline=False)
        self.calibration = calibration

    def test_editor_exception_cleans_up_one_session(self):
        server = self.session.return_value
        endpoint = server.__enter__.return_value
        self.discover.return_value = [openrgb.Device(0, "Board", "Static")]
        self.connect.return_value.__enter__.return_value.devices.return_value = [controller.parse(7, packet()[0])]
        self.editor.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.calibration.run(self.args)
        self.session.assert_called_once()
        self.assertEqual(self.discover.call_count, 2)
        self.discover.assert_called_with(endpoint)
        self.apply.assert_called_once()
        self.assertIs(self.apply.call_args.args[1], endpoint)
        self.assertTrue(self.connect.called)
        for args, _ in self.connect.call_args_list:
            self.assertEqual(args, (endpoint,))
        server.__exit__.assert_called_once()

    def test_screen_only_on_startup_failure(self):
        self.session.return_value.__enter__.side_effect = self.calibration.server.Unavailable("busy")
        self.calibration.run(self.args)
        self.discover.assert_not_called()
        self.connect.assert_not_called()
        self.assertIn("busy", self.editor.call_args.args[-1]())

    def test_offline_never_probes(self):
        self.args.offline = True
        self.calibration.run(self.args)
        self.discover.assert_not_called()
        self.session.assert_not_called()
        self.connect.assert_not_called()
