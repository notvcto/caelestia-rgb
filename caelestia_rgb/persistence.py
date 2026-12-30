"""Only an eligible timer, instant opt-in or confirmed device may request a save."""
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import uuid

from . import config, palette, sdk

STATE = config.SCHEME.parents[1] / "caelestia-rgb/persistence.json"
BOOT = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
STABLE = 1800
LIMIT = 86400
TIMER = "caelestia-rgb-persist-"


def load():
    try:
        data = json.loads(STATE.read_text())
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("devices"), dict):
        raise ValueError("Invalid persistence state")
    for identity, row in data["devices"].items():
        if (not identity or not isinstance(row, dict)
                or not {"candidate", "since", "boot"} <= row.keys()
                or not isinstance(row["boot"], str)):
            raise ValueError("Invalid controller state")
        for key in ("candidate", "last_saved"):
            if key in row and (not isinstance(row[key], str) or not re.fullmatch("[0-9a-f]{6}", row[key])):
                raise ValueError("Invalid persisted colour")
        for key in ("since", "last_attempt"):
            value = row.get(key, 0)
            if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
                raise ValueError("Invalid persistence timestamp")
        if "result" in row and (not isinstance(row.get("attempted_colour"), str)
                                or not re.fullmatch("[0-9a-f]{6}", row["attempted_colour"])):
            raise ValueError("Invalid attempt colour")
        if ("last_attempt" in row) != ("result" in row) or (
            "last_saved" in row and "last_attempt" not in row
        ) or row.get("result") not in (None, "uncertain", "acknowledged"):
            raise ValueError("Invalid write history")
    return data["devices"]


def store(rows):
    STATE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=STATE.parent, delete=False) as out:
        json.dump({"version": 1, "devices": rows}, out, allow_nan=False)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, STATE)
    fd = os.open(STATE.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def timer_file():
    return Path(os.environ["XDG_RUNTIME_DIR"]) / "caelestia-rgb.timer"


def cancel():
    path = timer_file()
    if path.exists():
        token = path.read_text()
        path.unlink()
        if re.fullmatch("[a-f0-9]{32}", token):
            subprocess.run(["systemctl", "--user", "stop", TIMER + token + ".timer"],
                           timeout=10, check=False)


def schedule(delay):
    token = uuid.uuid4().hex
    subprocess.run(["systemd-run", "--user", "--collect", "--quiet",
                    "--unit=" + TIMER + token, "--timer-property=PartOf=graphical-session.target",
                    "--timer-property=AccuracySec=1s",
                    "--on-active=" + str(max(1, math.ceil(delay))),
                    "/usr/bin/caelestia-rgb", "persist", "--due", token],
                   check=True, timeout=10)
    timer_file().write_text(token)


def targets(look=None):
    from . import profiles
    defaults, overrides, instances = look or profiles.resolved()
    individual = {item["name"] for item in instances.values()}
    selected = {name: config.resolve(defaults, overrides, name)
                for name, settings in overrides.items() if settings.get("persist")}
    for name, settings in list(selected.items()):
        if name in individual:
            print(name, "persistence skipped: instance overrides are live only")
            del selected[name]
            continue
        if settings.get("zones"):
            print(name, "persistence skipped: zone overrides are live only")
            del selected[name]
    if not selected:
        return {}
    colours = palette.read(config.SCHEME)
    result = {}
    for name, settings in selected.items():
        if settings.get("enabled", True):
            interval = settings.get("persist_interval")
            if interval == "instant":
                interval = 0
            result[name] = (palette.colour(colours, settings).lower(), interval)
    return result


def supported(device, devices):
    return (device.eligible and device.identity and
            sum(d.name == device.name or d.identity == device.identity for d in devices) == 1)


def delay(row, stable, limit):
    age = time.monotonic() - row["since"]
    cooldown = limit - (time.time() - row["last_attempt"]) if "last_attempt" in row else 0
    return max(0, stable - age, cooldown)


def save(client, device, colour, interval, rows):
    # Recheck live identity and colour after confirmation, before reserving the write.
    current = client.devices()
    if (device not in current or not supported(device, current)
            or targets().get(device.name) != (colour, interval)):
        raise ValueError("Device or palette changed, save cancelled")
    row = rows[device.identity]
    row.update(last_attempt=time.time(), attempted_colour=colour, result="uncertain")
    store(rows)
    client.save(device)
    row.update(last_saved=colour, result="acknowledged")
    store(rows)
    print(device.name, "save request acknowledged, verify after cold boot")


def capability(device, devices):
    if supported(device, devices):
        return "manual save available"
    return device.reason if not device.eligible else "ambiguous device identity"


def capabilities():
    try:
        with sdk.connect() as client:
            devices = client.devices()
            return {d.name: capability(d, devices) for d in devices}
    except (OSError, ValueError):
        return {}


def evaluate(*, manual=None, due=None, status=False, inspect=False, endpoint=None):
    tracking = status or manual is not None or timer_file().exists()
    if due is not None:
        path = timer_file()
        if not path.exists() or path.read_text() != due:
            return
        path.unlink()
    wanted = targets()
    if not status and manual is None and due is None:
        cancel()
    if manual is not None and manual not in wanted:
        raise ValueError("Persistence is not enabled for this device")
    if not wanted:
        if status:
            print("Persistence disabled")
            if inspect:
                with sdk.connect() as client:
                    devices = client.devices()
                    for d in devices:
                        print(d.name, capability(d, devices))
        return
    rows = load()
    pending = []
    observed = set()
    with sdk.connect(endpoint) as client:
        devices = client.devices()
        for name, (colour, interval) in wanted.items():
            stable, limit = (STABLE, LIMIT) if interval is None else (interval, interval)
            if manual is not None and name != manual:
                continue
            matches = [d for d in devices if d.name == name]
            if len(matches) != 1 or not supported(matches[0], devices) or matches[0].colour != colour:
                if manual is not None:
                    raise ValueError("Cannot verify unique hardware, Static mode and target colour")
                if len(matches) != 1:
                    print(name, "not connected" if not matches else "duplicate device name")
                elif not supported(matches[0], devices):
                    print(name, capability(matches[0], devices))
                else:
                    print(name, f"live #{matches[0].colour} differs from target #{colour}")
                continue
            device = matches[0]
            observed.add(device.identity)
            row = rows.setdefault(device.identity, {})
            if (not tracking or row.get("candidate") != colour or row.get("boot") != BOOT
                    or not 0 <= row.get("since", -1) <= time.monotonic()):
                row.update(candidate=colour, since=time.monotonic(), boot=BOOT)
            wait = delay(row, stable, limit)
            if status:
                print(name, "#" + colour, "last saved", row.get("last_saved", "none"),
                      row.get("result", "no attempt"), "stable seconds", int(time.monotonic()-row["since"]),
                      "stability", stable, "cooldown", limit, "eligibility delay", math.ceil(wait))
                continue
            if row.get("last_saved") == colour and row.get("result") == "acknowledged":
                print(name, "already saved")
                continue
            if manual is not None:
                if "last_attempt" in row and time.time() - row["last_attempt"] < limit:
                    raise ValueError(f"{limit}-second write cooldown active")
                if input(f"Write #{colour} to {name} controller flash? Type SAVE: ") != "SAVE":
                    print("Cancelled")
                    return
            elif row.get("result") == "uncertain" and row.get("attempted_colour") == colour:
                print(name, "previous save uncertain, inspect hardware before manual retry")
                continue
            elif wait or (due is None and stable > 0):
                pending.append(wait)
                continue
            save(client, device, colour, interval, rows)
    if not status and manual is None:
        for identity in rows.keys() - observed:
            rows[identity]["boot"] = ""
        store(rows)
        if pending:
            schedule(min(pending))
