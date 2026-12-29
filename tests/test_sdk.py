from io import BytesIO
from struct import pack
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from caelestia_rgb import sdk


def packet(kind, body=b"", target=0):
    return pack("<4sIII", b"ORGB", target, kind, len(body)) + body


def ack(kind, target=0, status=0):
    return packet(10, pack("<II", kind, status), target)


HELLO = packet(40, pack("<I", 6)) + packet(51, b"OpenRGB\0") + ack(40) + ack(50)
DEVICE = packet(0, pack("<II", 1, 123)) + ack(0) + packet(1, b"data", 123) + ack(1, 123)


class SDK(TestCase):
    def server(self, responses):
        server = BytesIO()
        client = self.enterContext(patch("socket.create_connection")).return_value.__enter__.return_value
        stream = BytesIO(responses)
        client.recv.side_effect = lambda size: stream.read(min(size, 3))
        client.sendall.side_effect = server.write
        self.device = SimpleNamespace(id=123, name="Board", identity="abc", payload=b"mode",
                                      colour="ff0000", eligible=True)
        self.enterContext(patch.object(sdk.controller, "parse", return_value=self.device))
        return server

    def test_save_by_id(self):
        server = self.server(HELLO + DEVICE + packet(1150, b"signal", 123) + ack(1102, 123))
        with sdk.connect() as client:
            client.save(client.devices()[0])
        query = packet(0) + packet(1, target=123)
        self.assertEqual(server.getvalue(), packet(40, pack("<I", 6))
                         + packet(50, b"caelestia-rgb\0") + query + packet(1102, b"mode", 123))

    def test_bad_handshake(self):
        for response in (packet(40, pack("<I", 4)), b"ORGB", packet(40, b"12")[:-1],
                         pack("<4sIII", b"ORGB", 0, 40, 2**31), ack(40)):
            with self.subTest(response=response), self.assertRaises((OSError, ValueError)):
                self.server(response)
                with sdk.connect():
                    self.fail()

    def test_changed_device_list_prevents_save(self):
        server = self.server(HELLO + packet(100))
        with sdk.connect() as client, self.assertRaises(ValueError):
            client.save(client.devices()[0])
        self.assertNotIn(b"mode", server.getvalue())

    def test_invalid_or_missing_ack_never_retried(self):
        for response in (b"", ack(1102, 123, 1), ack(1102, 124), ack(1101, 123)):
            with self.subTest(response=response):
                server = self.server(HELLO + response)
                with sdk.connect() as client, self.assertRaises((ValueError, OSError)):
                    client.save(self.device)
                self.assertEqual(server.getvalue().count(b"mode"), 1)

    def test_invalid_inventory_never_reaches_parser(self):
        for data in (b"", pack("<I", 1), pack("<III", 2, 42, 42), pack("<I", 257)):
            with self.subTest(data=data):
                self.server(HELLO + packet(0, data) + ack(0))
                with sdk.connect() as client, self.assertRaises(ValueError):
                    client.devices()
                sdk.controller.parse.assert_not_called()

    def test_ineligible_mode_never_sent(self):
        server = self.server(HELLO)
        self.device.eligible = False
        with sdk.connect() as client, self.assertRaises(ValueError):
            client.save(self.device)
        self.assertNotIn(b"mode", server.getvalue())
