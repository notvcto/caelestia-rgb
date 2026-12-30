from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from caelestia_rgb import config, persistence as p, sync


class Persistence(TestCase):
    def setUp(self):
        self.session = self.enterContext(patch("caelestia_rgb.server.session"))
        self.endpoint = self.session.return_value.__enter__.return_value
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", XDG_RUNTIME_DIR=str(root)))
        self.enterContext(patch.object(config, "CONFIG", root / "config.toml"))
        self.enterContext(patch.object(config, "SCHEME", root / "scheme.json"))
        self.enterContext(patch.object(p, "STATE", root / "state.json"))
        self.clock = self.enterContext(patch("time.monotonic", return_value=100))
        self.wall = self.enterContext(patch("time.time", return_value=100000))
        self.system = self.enterContext(patch("subprocess.run"))
        self.connect = self.enterContext(patch.object(p.sdk, "connect"))
        self.client = self.connect.return_value.__enter__.return_value
        self.device = SimpleNamespace(name="Board", identity="uid", eligible=True, colour="123456")
        self.client.devices.return_value = [self.device]
        config.SCHEME.write_text('{"colours":{"primary":"123456"}}')
        config.CONFIG.write_text("[devices.Board]\npersist=true")

    def advance(self, seconds):
        self.clock.return_value += seconds
        self.wall.return_value += seconds
        p.evaluate(due=p.timer_file().read_text())

    def test_stability_and_limit(self):
        p.evaluate()
        self.advance(1799)
        self.client.save.assert_not_called()
        self.advance(1)
        self.client.save.assert_called_once_with(self.device)
        p.evaluate()
        self.assertFalse(p.timer_file().exists())
        self.device.colour = "ffffff"
        config.SCHEME.write_text('{"colours":{"primary":"ffffff"}}')
        p.evaluate()
        self.advance(86399)
        self.assertEqual(self.client.save.call_count, 1)
        self.advance(1)
        self.assertEqual(self.client.save.call_count, 2)

    def test_sync_and_disable(self):
        with patch.object(sync.openrgb, "discover", return_value=[sync.openrgb.Device(0, "Board", "Static")]), patch.object(sync.openrgb, "apply"):
            sync.run()
            self.clock.return_value += 2000
            sync.run()
        self.client.save.assert_not_called()
        token = p.timer_file().read_text()
        config.CONFIG.write_text("")
        self.connect.reset_mock()
        p.evaluate()
        p.evaluate(due=token)
        self.connect.assert_not_called()
        self.assertFalse(p.timer_file().exists())

    def test_manual(self):
        with patch("builtins.input", return_value="no"):
            p.evaluate(manual="Board")
        self.client.save.assert_not_called()
        with patch("builtins.input", return_value="SAVE"):
            p.evaluate(manual="Board")
            self.device.colour = "abcdef"
            config.SCHEME.write_text('{"colours":{"primary":"abcdef"}}')
            with self.assertRaises(ValueError):
                p.evaluate(manual="Board")
        self.client.save.assert_called_once()

    def test_lost_ack(self):
        p.evaluate()
        self.client.save.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.advance(1800)
        self.assertEqual(p.load()["uid"]["result"], "uncertain")
        self.wall.return_value += 90000
        p.evaluate()
        self.assertFalse(p.timer_file().exists())

    def test_config_and_state(self):
        p.STATE.write_text('{"version":1,"devices":{"uid":{"last_attempt":0}}}')
        with self.assertRaises(ValueError):
            p.evaluate()
        for bad in ("[defaults]\npersist=true", "[devices.Board]\npersist=1"):
            config.CONFIG.write_text(bad)
            with self.assertRaises(ValueError):
                config.load()

    def test_revalidate(self):
        p.evaluate()
        self.client.devices.side_effect = [[self.device], []]
        with self.assertRaises(ValueError):
            self.advance(1800)
        self.client.save.assert_not_called()

    def test_status_and_duplicates(self):
        p.evaluate(status=True)
        self.assertFalse(p.STATE.exists())
        self.client.devices.return_value *= 2
        p.evaluate()
        self.assertFalse(p.timer_file().exists())
        self.client.save.assert_not_called()

    def test_stale_timer_and_reboot(self):
        p.evaluate()
        old = p.timer_file().read_text()
        self.clock.return_value += 1800
        with patch.object(p, "BOOT", "new"):
            p.evaluate(due=old)
            p.evaluate(due=old)
        self.client.save.assert_not_called()
        self.assertNotEqual(old, p.timer_file().read_text())

    def test_changed_colour_and_disconnect(self):
        p.evaluate()
        self.device.colour = "abcdef"
        config.SCHEME.write_text('{"colours":{"primary":"abcdef"}}')
        self.advance(1800)
        self.client.save.assert_not_called()
        self.client.devices.return_value = []
        self.advance(1800)
        self.client.save.assert_not_called()

    def test_disable_cancels_job(self):
        from caelestia_rgb import __main__
        p.evaluate()
        token = p.timer_file().read_text()
        __main__.disable()
        p.evaluate(due=token)
        self.client.save.assert_not_called()
        self.assertFalse(p.timer_file().exists())

    def test_server_down_keeps_live_sync(self):
        self.connect.side_effect = ConnectionRefusedError("offline")
        with patch.object(sync.openrgb, "discover", return_value=[sync.openrgb.Device(0, "Board", "Static")]), patch.object(sync.openrgb, "apply") as apply:
            sync.run()
            apply.assert_called_once()
        self.assertFalse(p.STATE.exists())

    def test_device_flag_can_disable_saving(self):
        config.CONFIG.write_text("[devices.Board]\npersist=true\nenabled=false")
        p.evaluate()
        self.connect.assert_not_called()

    def test_backward_clock_does_not_unlock_cooldown(self):
        p.evaluate()
        self.advance(1800)
        self.wall.return_value = 100
        self.device.colour = "ffffff"
        config.SCHEME.write_text('{"colours":{"primary":"ffffff"}}')
        with self.assertRaises(ValueError):
            p.evaluate(manual="Board")
        self.client.save.assert_called_once()

    def test_instant_and_zero(self):
        for setting, colour in [('"instant"', "123456"), ("0", "ff8800")]:
            config.CONFIG.write_text(f"[devices.Board]\npersist=true\npersist_interval={setting}")
            self.device.colour = colour
            config.SCHEME.write_text('{"colours":{"primary":"' + colour + '"}}')
            self.client.save.reset_mock()
            p.evaluate(status=True)
            self.client.save.assert_not_called()
            p.evaluate()
            p.evaluate()
            self.client.save.assert_called_once_with(self.device)
            self.assertFalse(p.timer_file().exists())

    def test_custom_interval(self):
        config.CONFIG.write_text("[devices.Board]\npersist=true\npersist_interval=60")
        p.evaluate()
        self.advance(59)
        self.client.save.assert_not_called()
        self.advance(1)
        self.client.save.assert_called_once()
        self.device.colour = "ffffff"
        config.SCHEME.write_text('{"colours":{"primary":"ffffff"}}')
        with self.assertRaisesRegex(ValueError, "cooldown"):
            p.evaluate(manual="Board")
        p.evaluate()
        self.advance(60)
        self.assertEqual(self.client.save.call_count, 2)

    def test_interval_requires_opt_in(self):
        config.CONFIG.write_text('[devices.Board]\npersist_interval="instant"')
        p.evaluate()
        self.connect.assert_not_called()
        for bad in ("-1", "true", "1.5", '"soon"'):
            config.CONFIG.write_text(f"[devices.Board]\npersist_interval={bad}")
            with self.assertRaises(ValueError):
                config.load()
