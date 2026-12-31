"""Volatile frame writer. Only address verified SDK identities in their current mode."""
from contextlib import ExitStack
from threading import Event, Lock, Thread
import time

from . import openrgb, sdk


class Preview:
    def __init__(self, devices, endpoint):
        self.endpoint = endpoint
        self.stack = ExitStack()
        self.devices = devices
        self.original = {}
        self.pending = {}
        self.sent = {}
        self.lock = Lock()
        self.wake = Event()
        self.closing = False
        self.error = ""
        self.worker = Thread(target=self._run)

    def __enter__(self):
        try:
            self.client = self.stack.enter_context(sdk.connect(self.endpoint))
            known = openrgb.unique(self.client.devices())
            for target in self.devices:
                device = known.get(target.identity)
                if device and device.name == target.name and target.mode and device.pixels:
                    self.original[target.identity] = device
        except (ValueError, OSError) as exc:
            self.error = str(exc)
        self.worker.start()
        return self

    def __call__(self, target, zone, colour):
        if self.error:
            return "Disconnected · " + self.error
        rgb = bytes.fromhex(colour.removeprefix("#"))
        if len(rgb) != 3:
            raise ValueError("Invalid preview colour")
        keys = [target.identity] if target else list(self.original)
        with self.lock:
            if self.closing or not keys:
                return "Screen only"
            for key in keys:
                d = self.original.get(key)
                if not d:
                    return "Screen only · No verified volatile target"
                try:
                    span = d.span(zone)
                except ValueError as exc:
                    return f"Screen only · {exc}"
                frame = list(self.pending.get(key, self.sent.get(key, d.pixels)))
                frame[span] = [rgb] * (span.stop - span.start)
                self.pending[key] = tuple(frame)
            self.wake.set()
        return "Live SDK · " + ("Temporary server" if self.endpoint.owned else "Existing server")

    def reset(self):
        with self.lock:
            self.pending = {key: self.original[key].pixels for key in self.sent}
            self.wake.set()

    def _run(self):
        while self.wake.wait():
            with self.lock:
                self.wake.clear()
                if self.closing:
                    return
                frames = {k: v for k, v in self.pending.items() if self.sent.get(k) != v}
                self.pending.clear()
                self.sent.update(frames)
            if frames:
                try:
                    try:
                        self._paint(frames)
                    except (OSError, ValueError) as exc:
                        if isinstance(exc, ValueError) and str(exc) != "Unexpected OpenRGB packet":
                            raise
                        # Volatile frames are idempotent. Revalidate inventory before retry.
                        self.stack.close()
                        self.client = self.stack.enter_context(sdk.connect(self.endpoint))
                        self._paint(frames)
                except (ValueError, OSError) as exc:
                    self.error = str(exc)
                    return
                time.sleep(.05)

    def _paint(self, frames):
        known = openrgb.unique(self.client.devices())
        changed = False
        for key, frame in frames.items():
            now = known.get(key)
            before = self.original[key]
            if not now or now.active_mode != before.active_mode or (
                    now.name, now.zones, now.mode_header, len(now.pixels)) != (
                    before.name, before.zones, before.mode_header, len(before.pixels)):
                changed = True
                continue
            self.client.paint(now, frame)
        if changed:
            raise ValueError("OpenRGB device or mode changed. Run sync after reconnecting")

    def __exit__(self, *_):
        with self.lock:
            self.closing = True
            self.wake.set()
        self.worker.join()
        with self.stack:
            if self.sent:
                if self.error:
                    self.client = self.stack.enter_context(sdk.connect(self.endpoint))
                self._paint({key: self.original[key].pixels for key in self.sent})
