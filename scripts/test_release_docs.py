"""Offline smoke test for the release workflow."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
with TemporaryDirectory() as tmp:
    folder = Path(tmp)
    readme = folder / "README.md"
    readme.write_text((root / "README.md").read_text())
    command = ["python3", str(root / "scripts/release_docs.py"), str(root / "docs"), tmp]
    data = dict(tag_name="v9.8.7", name="Test 9.8.7", draft=False, prerelease=False)
    for run in range(2):
        subprocess.run(command, cwd=tmp, input=json.dumps(data), text=True, check=True)
        snapshot = {p.name: p.read_text() for p in folder.glob("*.md")}
        if run:
            assert snapshot == previous
        previous = snapshot
    assert readme.read_text().count("/releases/tag/v9.8.7") == 1
    assert "/wiki/Configuration" in snapshot["Home.md"]
    assert "/wiki/Configuration#inheritance" in snapshot["Zones.md"]
    assert "/blob/v9.8.7/README.md" in snapshot["Home.md"]
    assert all("/wiki/" + Path(page).stem in snapshot["_Sidebar.md"]
               for page in snapshot if page not in ("README.md", "_Sidebar.md"))
    data["prerelease"] = True
    assert subprocess.run(command, cwd=tmp, input=json.dumps(data), text=True,
                          capture_output=True).returncode != 0
