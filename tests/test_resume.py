from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest


class Resume(unittest.TestCase):
    def test_only_post_signals_user_watcher(self):
        units = Path(__file__).resolve().parents[1] / "systemd"
        marker = "/run/caelestia-rgb-resume"
        self.assertIn("PathChanged=" + marker, (units / "caelestia-rgb.path").read_text().splitlines())
        with TemporaryDirectory() as tmp:
            signal = Path(tmp) / "resume"
            script = (units / "caelestia-rgb-resume").read_text().replace(marker, str(signal))
            for phase in ("pre", "post"):
                subprocess.run(["sh", "-c", script, "hook", phase, "suspend"], check=True)
                self.assertEqual(signal.exists(), phase == "post")
