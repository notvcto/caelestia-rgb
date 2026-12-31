import os
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from caelestia_rgb import server


class Sessions(TestCase):
    def setUp(self):
        runtime = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, XDG_RUNTIME_DIR=runtime))
        self.connect = self.enterContext(patch.object(server.sdk, "connect"))
        self.launch = self.enterContext(patch.object(server, "_launch"))
        self.running = self.enterContext(patch.object(server, "competitor", return_value=False))
        self.enterContext(patch.object(server, "_port", return_value=40000))
        self.launch.return_value.poll.return_value = None

    def test_existing(self):
        with server.session({"port": 7200}) as endpoint:
            self.assertEqual(endpoint, server.Endpoint(7200))
        self.launch.assert_not_called()

    def test_passive(self):
        with self.assertRaises(server.Unavailable), server.session({"server": "disabled"}):
            self.fail()
        self.connect.assert_not_called()
        self.connect.side_effect = ConnectionRefusedError
        for settings, allow in (({}, False), ({"server":"existing"}, True)):
            with self.assertRaises(server.Unavailable), server.session(settings, allow):
                self.fail()
        self.running.return_value = True
        with self.assertRaisesRegex(server.Unavailable, "already running"), server.session({}):
            self.fail()
        self.launch.assert_not_called()

    def test_invalid_protocol(self):
        self.connect.side_effect = ValueError("invalid")
        with self.assertRaisesRegex(server.Unavailable, "invalid"), server.session({}):
            self.fail()
        self.launch.assert_not_called()

    @patch.object(server, "_ready")
    def test_owned_and_exclusive(self, ready):
        self.connect.side_effect = ConnectionRefusedError
        with self.assertRaises(KeyboardInterrupt), server.session({}) as endpoint:
            self.assertTrue(endpoint.owned)
            with self.assertRaisesRegex(server.Unavailable, "active"), server.session({}):
                self.fail()
            raise KeyboardInterrupt
        self.launch.assert_called_once_with(40000)
        self.launch.return_value.terminate.assert_called_once()
        self.launch.return_value.wait.assert_called_once()

    @patch.object(server, "_ready", side_effect=server._Collision)
    def test_collision(self, ready):
        self.connect.side_effect = ConnectionRefusedError
        with self.assertRaises(server.Unavailable), server.session({}):
            self.fail()
        self.assertEqual(self.launch.call_count, 3)
        self.assertEqual(self.launch.return_value.terminate.call_count, 3)

    @patch.object(server.Endpoint, "_listening", return_value=True)
    def test_discovery(self, listening):
        client = self.connect.return_value.__enter__.return_value
        device = Mock()
        client.devices.side_effect = [ValueError("device list changed"), [], [], [device], [device]]
        with patch.object(server.time, "sleep"), patch.object(
                server.time, "monotonic", side_effect=[0, 0, .1, .1, .1, .2, .2, .2, .3, .3, .3, 1.5, 1.5]):
            server._ready(server.Endpoint(40000, deadline=2))
        self.assertEqual(client.devices.call_count, 5)
        with self.assertRaisesRegex(server.Unavailable, "Timed out"):
            server._ready(server.Endpoint(40000, deadline=0))

    def test_owner(self):
        child = Mock(pid=os.getpid())
        child.poll.return_value = None
        endpoint = server.Endpoint(40000, True, child)
        with patch.object(server, "_listeners", return_value=["fake"]):
            with self.assertRaises(server._Collision):
                endpoint.check()
        with patch.object(server, "_listeners", return_value=[]):
            with self.assertRaises(server.Unavailable):
                endpoint.check()

    def test_empty_discovery_waits(self):
        self.connect.return_value.__enter__.return_value.devices.return_value = []
        now = [0.]
        with patch.object(server.Endpoint, "_listening", return_value=True), patch.object(
                server.time, "monotonic", side_effect=lambda: now[0]), patch.object(
                server.time, "sleep", side_effect=lambda delay: now.__setitem__(0, now[0]+delay)):
            server._ready(server.Endpoint(40000, deadline=5))
        self.assertEqual(now[0], 5)

    def test_slow_shutdown(self):
        child = self.launch.return_value
        child.wait.side_effect = [server.subprocess.TimeoutExpired("openrgb", 5), 0]
        server._stop(child)
        child.kill.assert_called_once()
        self.assertEqual(child.wait.call_count, 2)

    @patch.object(server, "_ready")
    @patch.object(server.time, "sleep")
    def test_grace_only_after_writes(self, sleep, ready):
        self.connect.side_effect = ConnectionRefusedError
        with server.session({}):
            pass
        sleep.assert_not_called()
        with server.session({}) as endpoint:
            endpoint.wrote.set()
        sleep.assert_called_once_with(2)
        self.assertEqual(self.launch.return_value.terminate.call_count, 2)

    @patch.object(server, "_notify_ready")
    def test_session_service_reuses_existing(self, notify):
        with patch.dict(os.environ, NOTIFY_SOCKET="/unused"):
            self.assertEqual(server.serve(dict(server="session", port=6742, startup_timeout=5)), 0)
        notify.assert_called_once()
        self.launch.assert_not_called()
