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
        with live.Preview([self.target]) as preview:
            self.assertIn("Screen only", preview(replace(self.target, identity=""), None, "ff0011"))
            self.assertEqual(preview(self.target, None, "ff0011"), "Live SDK")
            self.assertTrue(painted.wait(1))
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
