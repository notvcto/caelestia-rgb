"""OpenRGB 1.1 SDK protocol 6, local discovery, volatile updates and SaveMode."""

from contextlib import contextmanager
import socket
from struct import Struct, pack
import time

from . import controller

HEADER = Struct("<4sIII")
WORD = Struct("<I")
ACK = Struct("<II")
COUNT, DATA, ACK_ID, VERSION, CLIENT_NAME, SERVER_NAME = 0, 1, 10, 40, 50, 51
LIST_CHANGED, SAVE, SIGNAL = 100, 1102, 1150


@contextmanager
def connect(endpoint=None):
    if endpoint is None:
        from . import profiles, server
        endpoint = server.passive(profiles.server_settings())
        if endpoint is None:
            raise ConnectionError("OpenRGB SDK disabled")
    endpoint.check()
    deadline = endpoint.deadline
    timeout = 3 if deadline is None else min(3, deadline - time.monotonic())
    if timeout <= 0:
        raise TimeoutError("OpenRGB startup timed out")
    try:
        sock = socket.create_connection(("127.0.0.1", endpoint.port), timeout=timeout)
    except OSError as error:
        raise ConnectionError(f"No OpenRGB SDK server on 127.0.0.1:{endpoint.port}") from error
    with sock as connection:
        endpoint.check()
        client = Client(connection, deadline, endpoint)
        client.request(VERSION, body=WORD.pack(6))
        client.request(CLIENT_NAME, body=b"caelestia-rgb\0")
        yield client


class Client:
    def __init__(self, sock, deadline=None, endpoint=None):
        self.endpoint = endpoint
        self.deadline = deadline
        self.sock = sock

    def _read(self, size, deadline):
        data = bytearray()
        while len(data) < size:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("OpenRGB SDK response timeout")
            self.sock.settimeout(remaining)
            chunk = self.sock.recv(size - len(data))
            if not chunk:
                raise ConnectionError("OpenRGB SDK disconnected")
            data.extend(chunk)
        return bytes(data)

    def request(self, kind, target=0, body=b""):
        deadline = time.monotonic() + 3
        if self.deadline is not None:
            deadline = min(deadline, self.deadline)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("OpenRGB SDK deadline exceeded")
        self.sock.settimeout(remaining)
        if self.endpoint and kind in (1050, 1101, SAVE):
            self.endpoint.wrote.set()
        self.sock.sendall(HEADER.pack(b"ORGB", target, kind, len(body)) + body)
        reply = None
        while True:
            magic, device, packet, size = HEADER.unpack(self._read(HEADER.size, deadline))
            if magic != b"ORGB" or size > 8 * 1024 * 1024:
                raise ValueError("Invalid OpenRGB packet header")
            data = self._read(size, deadline)
            if packet == LIST_CHANGED:
                raise ValueError("OpenRGB device list changed during discovery or save")
            if packet in (SERVER_NAME, SIGNAL):
                continue  # Asynchronous updates can precede the save ACK.
            if device != target:
                raise ValueError("Unexpected OpenRGB controller ID")
            if packet == ACK_ID:
                if data != ACK.pack(kind, 0):
                    raise ValueError(f"Failed or mismatched OpenRGB ACK for packet {kind}")
                if kind in (VERSION, COUNT, DATA) and reply is None:
                    raise ValueError("Missing OpenRGB response")
                return reply
            if packet != kind or reply is not None or kind not in (VERSION, COUNT, DATA):
                raise ValueError("Unexpected OpenRGB packet")
            if kind == VERSION and (size != WORD.size or WORD.unpack(data)[0] < 6):
                raise ValueError("OpenRGB SDK protocol 6 required")
            reply = data

    def devices(self):
        data = self.request(COUNT)
        if len(data) < 4:
            raise ValueError("Missing OpenRGB controller count")
        count = WORD.unpack_from(data)[0]
        if count > 256 or len(data) != (count + 1) * 4:
            raise ValueError("Invalid OpenRGB controller count")
        ids = [ident for ident, in WORD.iter_unpack(data[4:])]
        if len(set(ids)) != count:
            raise ValueError("Duplicate OpenRGB controller ID")
        return [controller.parse(i, self.request(DATA, i)) for i in ids]

    def save(self, device):
        if not device.eligible or not device.identity or not device.payload or not device.colour:
            raise ValueError("Device cannot safely save the current mode")
        self.request(SAVE, device.id, device.payload)

    def paint(self, device, pixels):
        if not device.pixels or len(pixels) != len(device.pixels) or any(len(p) != 3 for p in pixels):
            raise ValueError("Unsafe mode or mismatched LED count")
        data = b"".join(p + b"\0" for p in pixels)
        if device.mode_header:
            self.request(1101, device.id, device.mode_header + data)
        else:
            self.request(1050, device.id, pack("<IH", len(data)+6, len(pixels)) + data)
