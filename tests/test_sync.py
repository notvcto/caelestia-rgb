from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from caelestia_rgb import config, openrgb, sync, __main__ as cli


class Sync(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.enterContext(patch.dict("os.environ", XDG_RUNTIME_DIR=tmp.name))
        self.enterContext(patch.object(config, "CONFIG", root / "config.toml"))
        self.enterContext(patch("caelestia_rgb.profiles.server_settings_file", return_value=root / "openrgb-settings.json"))
        self.enterContext(patch.object(config, "SCHEME", root / "scheme.json"))
        self.resume = root / "resume"
        self.enterContext(patch.object(sync, "RESUME_MARKER", self.resume))
        config.SCHEME.write_bytes(Path("tests/fixtures/scheme.json").read_bytes())
        self.devices = [openrgb.Device(i, name, "Static") for i, name in enumerate(("a", "b"))]
        self.enterContext(patch.object(openrgb, "discover", return_value=self.devices))
        self.apply = self.enterContext(patch.object(openrgb, "apply"))
        self.system = self.enterContext(patch.object(cli, "systemctl"))

    @patch("caelestia_rgb.server.session")
    def test_setup_defaults_to_session(self, session):
        cli.setup()
        self.assertEqual(cli.profiles.server_settings()["server"], "session")
        self.system.assert_any_call("enable", "--now", sync.server.SESSION_UNIT)
        session.assert_called()

    def test_setup_preserves_existing_config(self):
        config.CONFIG.write_text("[devices.a]\nenabled=false")
        cli.setup()
        sync.run()
        self.apply.assert_called_once_with([(self.devices[1], "bcc5ee")])

    def test_preview(self):
        with patch("sys.argv", ["caelestia-rgb", "preview"]):
            self.assertEqual(cli.main(), 0)
        self.apply.assert_not_called()
        self.assertFalse(config.CONFIG.exists())

    def test_replacement(self):
        def replace(assignments):
            if self.apply.call_count == 1:
                temp = config.SCHEME.with_suffix(".tmp")
                temp.write_text('{"colours":{"primary":"123456"}}')
                temp.replace(config.SCHEME)
        self.apply.side_effect = replace
        sync.run()
        self.assertEqual(self.apply.call_count, 2)
        self.apply.assert_called_with([(d, "123456") for d in self.devices])

    def test_invalid_palette(self):
        config.CONFIG.write_text('[devices.b]\ncolour="absent"')
        with self.assertRaises(ValueError):
            sync.run()
        self.apply.assert_not_called()

    @patch("caelestia_rgb.server.session")
    def test_plain_sync_never_launches_server(self, session):
        sync.run()
        session.assert_not_called()
        self.apply.assert_called_once()

    @patch("caelestia_rgb.server.session")
    def test_disabled_does_not_launch(self, session):
        config.CONFIG.write_text('[openrgb]\nserver="disabled"\n[devices.a]\npersist=true')
        with patch("caelestia_rgb.persistence.cancel"), patch("caelestia_rgb.persistence.evaluate") as evaluate:
            sync.run()
            evaluate.assert_not_called()
        session.assert_not_called()
        self.apply.assert_called_once()

    @patch("caelestia_rgb.server.competitor", return_value=True)
    @patch("caelestia_rgb.server.session")
    def test_competitor(self, session, competitor):
        config.CONFIG.write_text('[devices.a]\npersist=true')
        session.side_effect = sync.server.Unavailable("busy")
        with self.assertRaises(sync.server.Unavailable):
            sync.run()
        self.apply.assert_not_called()

    @patch("caelestia_rgb.server.session")
    def test_stale_timer(self, session):
        with patch("sys.argv", ["caelestia-rgb", "persist", "--due", "old"]):
            self.assertEqual(cli.main(), 0)
        session.assert_not_called()

    @patch("caelestia_rgb.server.session")
    def test_session_routes_plain_sync_and_never_falls_back(self, session):
        config.CONFIG.write_text('[openrgb]\nserver="session"')
        endpoint = session.return_value.__enter__.return_value
        sync.run()
        self.apply.assert_called_once()
        self.assertIs(self.apply.call_args.args[1], endpoint)
        self.apply.reset_mock()
        session.side_effect = sync.server.Unavailable("offline")
        with self.assertRaises(sync.server.Unavailable):
            sync.run()
        self.apply.assert_not_called()

    @patch("caelestia_rgb.sdk.connect")
    def test_list_prefers_sdk(self, connect):
        from caelestia_rgb.controller import parse
        from test_controller import packet
        from unittest.mock import call
        board = parse(8, packet()[0])
        connect.return_value.__enter__.return_value.devices.return_value = [board]
        with patch("builtins.print") as output:
            cli.listing(True)
        openrgb.discover.assert_not_called()
        self.assertIn(call("  [0] Zone (0 LEDs)"), output.call_args_list)
        connect.side_effect = ConnectionRefusedError
        cli.listing(True)
        openrgb.discover.assert_called_once_with()

    @patch("caelestia_rgb.server.session")
    def test_resume_restores_mode_once(self, session):
        config.CONFIG.write_text('[openrgb]\nserver="session"')
        self.resume.touch()
        sync.run()
        self.assertEqual(self.apply.call_args.kwargs, {"restore_mode": True})
        sync.run()
        self.assertEqual(self.apply.call_args.kwargs, {})
