from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import fcntl
import sys

from caelestia_rgb import config, profiles, sync, openrgb, __main__ as cli


class Profiles(TestCase):
    def setUp(self):
        self.session = self.enterContext(patch("caelestia_rgb.server.session"))
        self.endpoint = self.session.return_value.__enter__.return_value
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(sync, "RESUME_MARKER", root / "resume"))
        self.enterContext(patch.dict("os.environ", XDG_RUNTIME_DIR=str(root)))
        self.enterContext(patch.object(config, "CONFIG", root / "config.toml"))
        self.enterContext(patch.object(config, "SCHEME", root / "state/caelestia/scheme.json"))
        config.SCHEME.parent.mkdir(parents=True)
        config.SCHEME.write_text('{"colours":{"primary":"ffffff"}}')
        config.CONFIG.write_text('# custom\n[devices.A]\nbrightness = 0.5 # retain\npersist=true\n[devices.B]\nenabled=false\n')
        self.devices = [openrgb.Device(i, n, "Static") for i, n in enumerate("AB")]
        self.enterContext(patch.object(openrgb, "discover", return_value=self.devices))
        self.apply = self.enterContext(patch.object(openrgb, "apply"))
        self.persist = self.enterContext(patch("caelestia_rgb.persistence.evaluate"))

    def command(self, *args):
        with patch.object(sys, "argv", ["rgb", "profile", *args]):
            return cli.main()

    def test_switch(self):
        self.assertEqual(self.command("save", "night"), 0)
        text = profiles.path("night").read_text()
        self.assertNotIn("persist", text)
        self.assertNotIn("enabled", text)
        profiles.path("night").write_text(text.replace("0.5", "0.25"))
        self.assertEqual(self.command("preview", "night"), 0)
        self.apply.assert_not_called()
        self.assertEqual(self.command("apply", "night"), 0)
        self.apply.assert_called_once_with([(self.devices[0], "404040")], self.endpoint)
        self.assertTrue(config.load()[1]["A"]["persist"])
        self.assertEqual(self.command("delete", "night"), 1)
        profiles.path("night").write_text("[defaults]\nenabled=true")
        with self.assertRaises(ValueError):
            sync.run()
        self.assertEqual(self.command("base"), 0)
        self.assertEqual(self.command("delete", "night"), 0)

    def test_conflicts_and_comments(self):
        before = config.CONFIG.read_text()
        look = profiles.appearance(profiles.base_data(), "")
        look["devices"]["A"]["brightness"] = .2
        profiles.edit(config.CONFIG, before, look)
        self.assertIn("0.2 # retain", config.CONFIG.read_text())
        self.assertTrue(config.load()[1]["A"]["persist"])
        with self.assertRaises(ValueError):
            profiles.edit(config.CONFIG, before, look)
        with self.assertRaises(ValueError):
            profiles.save("../escape", look)
        profiles.folder().mkdir()
        profiles.path("unsafe").symlink_to(config.CONFIG)
        with self.assertRaises(ValueError):
            profiles.save("unsafe", look, True)

    def test_defer(self):
        with sync.session_file().open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            sync.run()
            self.apply.assert_not_called()
            self.persist.assert_not_called()
            self.assertTrue(sync.session_file().stat().st_size)
            with self.assertRaises(ValueError):
                sync.require_idle()

    def test_same_name(self):
        ids = ["serial:" + key*64 for key in "ab"]
        devices = [openrgb.Device(0, "A", "Static", identity=key) for key in ids]
        look = ({}, {}, {ids[0]: {"name": "A", "brightness": 0}})
        with patch.object(openrgb, "identify", return_value=devices[::-1]):
            self.assertEqual(sync.plan(devices, look), [(devices[1], "ffffff"), (devices[0], "000000")])
        with patch.object(openrgb, "identify", return_value=devices[:1]*2):
            self.assertEqual(sync.plan(devices, look), [])

    def test_coalesce_only_same_revision(self):
        sync.run(coalesce=True)
        sync.run(coalesce=True)
        self.apply.assert_called_once()
        config.CONFIG.write_text('[defaults]\nbrightness=0.3')
        sync.run(coalesce=True)
        self.assertEqual(self.apply.call_count, 2)
        sync.run()
        self.assertEqual(self.apply.call_count, 3)

    def test_offline_calibration_save_and_cancel(self):
        from caelestia_rgb import calibration
        from types import SimpleNamespace
        args = SimpleNamespace(zone=None, device=None, id=None, offline=True)
        before = config.CONFIG.read_text()
        with patch.object(sys.stdin, "isatty", return_value=True), \
             patch.object(sys.stdout, "isatty", return_value=True), \
             patch("caelestia_rgb.ui.run", return_value=None) as editor:
            calibration.run(args)
            self.assertEqual(config.CONFIG.read_text(), before)
            self.assertEqual([d.name for d in editor.call_args.args[1]], ["A"])
            editor.return_value = ({"defaults": {"brightness": .25}}, "night")
            calibration.run(args)
        self.assertEqual(profiles.active(), "night")
        self.assertEqual(config.load()[0]["brightness"], .25)
        self.assertEqual(config.CONFIG.read_text(), before)
        self.apply.assert_not_called()
        self.persist.assert_not_called()

    def test_server_policy(self):
        self.assertEqual(profiles.server_settings(), dict(server="auto", port=6742, startup_timeout=20))
        before = '[openrgb]\nserver = "existing" # preserve\nport = 7000\n'
        config.CONFIG.write_text(before)
        look = profiles.appearance(profiles.base_data(), "")
        self.assertNotIn("openrgb", look)
        look["defaults"]["brightness"] = .5
        profiles.edit(config.CONFIG, before, look)
        self.assertIn(before, config.CONFIG.read_text())
        self.assertEqual(profiles.server_settings(), dict(server="existing", port=7000, startup_timeout=20))
        with self.assertRaises(ValueError):
            profiles.validate({"openrgb": {}})
        for options in ([], {"server": "always"}, {"port": 1023}, {"port": 65536},
                        {"startup_timeout": 4}, {"startup_timeout": 61},
                        {"startup_timeout": 20.0}, {"port": True}, {"host": "localhost"}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                profiles.validate({"openrgb": options}, True)
