"""Per-operation OpenRGB SDK ownership for Linux desktop sessions."""
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from threading import Event
import fcntl
import os
from pathlib import Path
import socket
import signal
import subprocess
import sys
import time

from . import sdk


class Unavailable(ConnectionError):
    """No safe SDK endpoint available."""


class _Collision(Unavailable):
    pass


def competitor():
    for path in Path("/proc").glob("[0-9]*/comm"):
        try:
            if path.read_text(errors="replace").strip().lower() in ("openrgb", "openrgb.exe"):
                return True
        except OSError:
            continue
    return False


def _listeners(port):
    address = f"0100007F:{port:04X}"
    with open("/proc/net/tcp") as table:
        return [row[9] for line in table if (row := line.split())[1] == address and row[3] == "0A"]


@dataclass(frozen=True)
class Endpoint:
    port: int
    owned: bool = False
    child: subprocess.Popen | None = None
    deadline: float | None = None
    wrote: Event = field(default_factory=Event, compare=False, repr=False)

    def check(self):
        if self.owned and not self._listening():
            raise Unavailable("Temporary OpenRGB listener disappeared")

    def _listening(self):
        try:
            listeners = _listeners(self.port)
            if not self.child or self.child.poll() is not None:
                if listeners:
                    raise _Collision("Temporary port occupied")
                raise Unavailable("OpenRGB exited before completing the operation. Check hardware permissions")
            if not listeners:
                return False
            for fd in Path(f"/proc/{self.child.pid}/fd").iterdir():
                try:
                    if len(listeners) == 1 and os.readlink(fd) == f"socket:[{listeners[0]}]":
                        return True
                except FileNotFoundError:
                    continue
        except Unavailable:
            raise
        except OSError as exc:
            raise Unavailable(f"Cannot verify OpenRGB listener ownership: {exc}") from exc
        raise _Collision("Temporary port is owned by another process")


def _port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _launch(port):
    # Arm parent-death handling before exec, including death during interpreter startup.
    launcher = """import ctypes, os, signal, sys
if ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != int(sys.argv[1]):
    sys.exit(1)
os.execvp(sys.argv[2], sys.argv[2:])
"""
    try:
        return subprocess.Popen(
            [sys.executable, "-I", "-S", "-c", launcher, str(os.getpid()), "openrgb",
             "--server", "--server-host", "127.0.0.1", "--server-port", str(port), "--noautoconnect"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)
    except OSError as exc:
        raise Unavailable(f"Cannot launch OpenRGB: {exc}") from exc


def _stop(child):
    if child.poll() is not None:
        return
    try:
        child.terminate()
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        child.kill()
        try:
            child.wait(timeout=2)
        except subprocess.TimeoutExpired as exc:
            raise Unavailable(f"Cannot reap owned OpenRGB process {child.pid}") from exc


def _ready(endpoint):
    previous = None
    stable_since = None
    empty = False
    delay = .05
    while time.monotonic() < endpoint.deadline:
        if endpoint._listening():
            try:
                with sdk.connect(endpoint) as client:
                    current = sorted((d.id, d.name, d.binding, d.zones) for d in client.devices())
                now = time.monotonic()
                empty = current == previous == []
                if current != previous:
                    stable_since = now
                elif current and now - stable_since >= 1 and now < endpoint.deadline:
                    return
                previous = current
            except Unavailable:
                raise
            except (OSError, ValueError) as exc:
                if isinstance(exc, ValueError) and "device list changed" not in str(exc):
                    raise Unavailable(f"Invalid temporary OpenRGB SDK: {exc}") from exc
                previous = None
                empty = False
        time.sleep(min(delay, max(0, endpoint.deadline - time.monotonic())))
        delay = min(.5, delay * 2)
    if empty and endpoint._listening():
        endpoint.check()
        return
    raise Unavailable("Timed out waiting for OpenRGB discovery. Check permissions and startup_timeout")


def passive(settings):
    if settings.get("server") != "disabled":
        return Endpoint(settings.get("port", 6742))


@contextmanager
def session(settings, allow_start=True):
    mode = settings.get("server", "auto")
    if mode == "disabled":
        raise Unavailable("SDK disabled by configuration")
    endpoint = Endpoint(settings.get("port", 6742))
    deadline = time.monotonic() + settings.get("startup_timeout", 20)
    def probe():
        while True:
            try:
                with sdk.connect(replace(endpoint, deadline=deadline)) as client:
                    client.devices()
                return
            except OSError as exc:
                if (mode != "session" or not allow_start
                        or not isinstance(exc.__cause__ or exc, ConnectionRefusedError)
                        or time.monotonic() >= deadline):
                    raise
                time.sleep(min(.25, max(0, deadline - time.monotonic())))
    try:
        probe()
    except (OSError, ValueError) as exc:
        if not isinstance(exc, ConnectionRefusedError) and not isinstance(exc.__cause__, ConnectionRefusedError):
            raise Unavailable(f"Cannot verify existing OpenRGB server on port {endpoint.port}: {exc}") from exc
        if mode != "auto" or not allow_start:
            raise Unavailable(f"No OpenRGB SDK server on 127.0.0.1:{endpoint.port}") from exc
    else:
        yield endpoint
        return

    runtime = os.getenv("XDG_RUNTIME_DIR")
    if not runtime:
        raise Unavailable("OpenRGB startup requires XDG_RUNTIME_DIR")
    with (Path(runtime) / "caelestia-rgb.server.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Unavailable("Another temporary OpenRGB session is active") from exc
        if competitor():
            raise Unavailable("OpenRGB is already running. Enable its SDK server or close it")
        if sys.stderr.isatty():
            print("Starting temporary OpenRGB server and waiting for discovery…", file=sys.stderr)
        for attempt in range(3):
            if time.monotonic() >= deadline:
                raise Unavailable("OpenRGB startup timed out")
            port = _port()
            child = _launch(port)
            try:
                endpoint = Endpoint(port, True, child)
                try:
                    _ready(replace(endpoint, deadline=deadline))
                except _Collision:
                    if attempt == 2:
                        raise
                    continue
                try:
                    yield endpoint
                finally:
                    # shortcut: SDK readback can precede physical LED updates.
                    # Replace this MSI-tested grace period if OpenRGB adds a flush ACK.
                    if endpoint.wrote.is_set() and child.poll() is None:
                        time.sleep(2)
                return
            finally:
                _stop(child)


SESSION_UNIT = "caelestia-rgb-openrgb.service"


def _notify_ready():
    address = os.environ["NOTIFY_SOCKET"]
    if address.startswith("@"):
        address = "\0" + address[1:]
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notify:
        notify.sendto(b"READY=1", address)


def serve(settings):
    """Run under systemd, owning only the child started here."""
    if settings["server"] != "session" or not os.getenv("NOTIFY_SOCKET"):
        raise Unavailable("OpenRGB session must be started by caelestia-rgb setup and systemd")
    port = settings["port"]
    deadline = time.monotonic() + settings["startup_timeout"]
    with (Path(os.environ["XDG_RUNTIME_DIR"]) / "caelestia-rgb.server.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Unavailable("Another managed OpenRGB server is active") from exc
        try:
            with sdk.connect(Endpoint(port, deadline=deadline)) as client:
                client.devices()
        except (OSError, ValueError) as exc:
            if not isinstance(exc.__cause__ or exc, ConnectionRefusedError):
                raise Unavailable(f"Cannot verify OpenRGB endpoint on port {port}: {exc}") from exc
        else:
            _notify_ready()
            return 0
        if competitor():
            raise Unavailable("OpenRGB already running. Enable its SDK server or close it")
        child = _launch(port)
        def stop_on_signal(*_):
            raise SystemExit(0)
        previous = signal.signal(signal.SIGTERM, stop_on_signal)
        try:
            _ready(Endpoint(port, True, child, deadline))
            _notify_ready()
            child.wait()
            raise Unavailable("Owned OpenRGB server exited")
        finally:
            signal.signal(signal.SIGTERM, previous)
            _stop(child)
