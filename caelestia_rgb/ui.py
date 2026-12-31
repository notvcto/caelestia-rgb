"""Interactive, in-memory calibration. The caller owns persistence and hardware."""
import colorsys
from copy import deepcopy
from difflib import unified_diff
import os
import re

from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Footer, Input, Select, Static
from tomlkit import dumps

from . import config, palette, profiles

# key, minimum, maximum, neutral and fine step
FIELDS = {
    "brightness": (0, 2, 1, .01),
    "saturation": (0, 5, 1, .05),
    "saturation_override": (0, 1, 1, .01),
    "temperature": (1000, 12000, 6500, 50),
    "gamma": (.1, 5, 1, .01),
    "gain": (0, 4, 1, .01),
    "black_point": (0, .25, 0, .001),
    "hue": (0, 359, 60, 1),
    "width": (1, 180, 25, 1),
    "saturation_max": (0, 1, .1, .01),
}
CHANNELS = ["gain", "gamma", "black_point"]
STEPS = [
    ("Choose a target. Select a reference device or match the swatch on screen.", "brightness", "primary"),
    ("Match the intensity of white. Try grey to check the midtones.", "brightness", "White"),
    ("Match red. Reduce gain if red looks too strong.", "gain.R", "Red"),
    ("Match green. Reduce gain if green looks too strong.", "gain.G", "Green"),
    ("Match blue. Reduce gain if blue looks too strong.", "gain.B", "Blue"),
    ("Check white balance. Lower the temperature for warmer light.", "temperature", "White"),
    ("Adjust vividness. Compare primary, secondary and tertiary.", "saturation", "primary"),
    ("Try a problem hue. Add a correction to adjust only nearby colours.", "brightness", "Yellow"),
    ("Verify the real palette. Compare original and adjusted output before saving.", "brightness", "primary"),
]
SAMPLES = dict(White="ffffff", Grey="808080", Red="ff0000", Green="00ff00",
               Blue="0000ff", Yellow="ffff00", Cyan="00ffff", Magenta="ff00ff",
               Orange="ff8000", Purple="8000ff")


def resolve(data, path):
    settings = data.get("defaults", {})
    for table, key in path:
        source = settings if table == "zones" else data
        settings = config.resolve(settings, source.get(table, {}), key)
    return settings


def options(data, devices, args):
    targets = [("All devices", None, None, ())]
    seen = set()
    selected = []
    for device in devices:
        name = device.name
        variants = []
        if name not in seen:
            variants.append((name, (("devices", name),)))
            seen.add(name)
        identity = getattr(device, "identity", "")
        if identity:
            variants.append((f"{name} · {identity[:15]}", (("devices", name), ("instances", identity))))
        for label, path in variants:
            for zone in [None, *device.zones]:
                if zone is not None and device.zones.count(zone) > 1:
                    continue
                full = path + ((("zones", zone),) if zone is not None else ())
                match = (len(path) == 2 and identity.startswith(args.id)) if args.id else (
                    len(path) == 1 and name == args.device)
                if match and zone == args.zone:
                    selected.append(len(targets))
                targets.append((label + (f" / {zone}" if zone else ""), device, zone, full))
    if (args.device or args.id or args.zone) and len(selected) != 1:
        raise ValueError("Choose one known target and zone using caelestia-rgb list")
    return targets, next(iter(selected), 0)


class Slider(Static, can_focus=True):
    def on_click(self, event):
        self.focus()
        self.app.set_fraction(event.x / max(1, self.size.width - 1))

    def on_mouse_move(self, event):
        if event.button == 1:
            self.on_click(event)

    def on_key(self, event):
        if event.key.split("+")[-1] in ("left", "right"):
            self.app.adjust((10 if event.key.startswith("shift+") else 1)
                            * (1 if event.key.endswith("right") else -1))
            event.stop()


class Spectrum(Static, can_focus=True):
    """Move through hue while preserving the sample saturation and value."""
    def on_resize(self):
        width = max(1, self.size.width)
        bar = Text()
        for i in range(width):
            rgb = bytes(round(x*255) for x in colorsys.hsv_to_rgb(i/width, 1, 1))
            bar.append("█", style="#" + rgb.hex())
        self.update(bar if "NO_COLOR" not in os.environ else "Hue 0° – 359°")

    def on_click(self, event):
        self.focus()
        self.app.set_hue(event.x / max(1, self.size.width))

    def on_mouse_move(self, event):
        if event.button == 1:
            self.on_click(event)

    def on_key(self, event):
        if event.key in ("left", "right"):
            h = colorsys.rgb_to_hsv(*bytes.fromhex(self.app.source))[0]
            self.app.set_hue(h + (1 if event.key == "right" else -1)/360)
            event.stop()


class Calibration(App):
    CSS = """
    Screen { background: $surface; }
    VerticalScroll { padding: 0 1; }
    Horizontal { height: auto; }
    Horizontal > * { width: 1fr; min-width: 1; }
    Button { min-width: 1; }
    #slider, Spectrum { height: 1; }
    #slider:focus { background: $primary-muted; }
    #instruction, #swatches { padding: 0 1; }
    #review { border: round $warning; }
    """
    BINDINGS = [
        ("a", "advanced", "Advanced"), ("b", "compare", "Compare"),
        ("r", "reset", "Reset"), ("ctrl+s", "review", "Review"),
        ("escape", "cancel", "Back"), ("ctrl+z", "undo", "Undo"),
        ("ctrl+y", "redo", "Redo"), ("question_mark", "help", "Help"),
    ]

    def __init__(self, args, devices, data, colours, preview):
        super().__init__()
        self.targets, self.index = options(data, devices, args)
        self.original = data
        self.data = deepcopy(data)
        self.preview = preview
        self.colours = {k: v.lstrip("#") for k, v in colours.items()
                        if isinstance(v, str) and re.fullmatch("#?[a-fA-F0-9]{6}", v)}
        self.samples = SAMPLES | self.colours
        self.step = 0
        self.advanced = args.advanced
        self.before = False
        self.history, self.future = [], []
        self.rule = -1
        self.ready_ui = False

    def compose(self) -> ComposeResult:
        yield Static("  caelestia-rgb    /    Calibration", id="title")
        yield Static(id="swatches", markup=False)
        with VerticalScroll(id="editor"):
            yield Static(id="instruction")
            with Horizontal():
                yield Button("Previous", id="previous")
                yield Button("Next", id="next")
                yield Button("Advanced", id="advanced")
                yield Button("Identify", id="identify")
            with Horizontal():
                pairs = [(Text(t[0]), i) for i, t in enumerate(self.targets)]
                yield Select(pairs, value=self.index, allow_blank=False, id="target")
                yield Select([("Screen reference", 0), *pairs[1:]], value=0, allow_blank=False, id="reference")
            with Horizontal():
                yield Select([(Text(k), k) for k in self.samples], value="primary" if "primary" in self.samples else "White",
                             allow_blank=False, id="sample")
                yield Input(placeholder="Hex or hue 0–359 ↵", id="custom")
                yield Button("Assign palette key", id="assign")
            yield Spectrum()
            with Horizontal():
                fields = list(FIELDS) + [f"{key}.{c}" for key in CHANNELS for c in "RGB"]
                fields.remove("gain")
                fields.remove("black_point")
                yield Select([(f.replace("_", " ").capitalize(), f) for f in fields],
                             value="brightness", allow_blank=False, id="field")
                yield Input(id="number", type="number", placeholder="Value ↵")
                yield Button("−", id="minus")
                yield Button("+", id="plus")
            yield Slider(id="slider")
            with Horizontal():
                yield Button("Yellow looks orange", id="yellow")
                yield Button("Blue looks purple", id="blue")
            yield Static(id="value", markup=False)
            with Horizontal():
                yield Button("New hue", id="add")
                yield Button("Neutrals", id="neutral")
                yield Button("Next rule", id="cycle")
                yield Button("Toggle", id="toggle")
                yield Button("Remove", id="remove")
                yield Button("Exit rule", id="exit_rule")
            with Horizontal():
                yield Button("Compare", id="compare")
                yield Button("Reset", id="reset")
                yield Button("Review", id="review_button", variant="primary")
                yield Button("Cancel", id="cancel")
        with VerticalScroll(id="review"):
            yield Static(id="diff", markup=False)
            yield Input(placeholder="New profile name (empty to edit current look)", id="profile")
            with Horizontal():
                yield Button("Save and apply", variant="warning", id="save")
                yield Button("Back", id="back")
                yield Button("Discard", id="discard")
        yield Footer()

    def on_mount(self):
        self.query_one("#review").display = False
        if "NO_COLOR" not in os.environ:
            self.query_one("#title").styles.color = "#" + self.colours.get("primary", "abcdef")
        self.custom = ""
        self.ready_ui = True
        self.guide()
        self.scheme_version = self.scheme_stamp()
        self.set_interval(1, self.poll_scheme)

    def scheme_stamp(self):
        try:
            stat = config.SCHEME.stat()
            return stat.st_ino, stat.st_mtime_ns
        except OSError:
            return None

    def poll_scheme(self):
        version = self.scheme_stamp()
        if version is None or version == self.scheme_version:
            return
        try:
            colours = palette.read(config.SCHEME)
            palette.colour(colours, {})
        except (ValueError, OSError):
            return
        self.scheme_version = version
        self.colours = {k: v.lstrip("#") for k, v in colours.items()
                        if isinstance(v, str) and re.fullmatch("#?[a-fA-F0-9]{6}", v)}
        self.samples = SAMPLES | self.colours
        sample = self.query_one("#sample")
        old = sample.value
        # Reloading palette keys must not count as choosing a new preview sample.
        with sample.prevent(Select.Changed):
            sample.set_options([(Text(k), k) for k in self.samples])
            sample.value = old if old in self.samples else "primary"
        self.notify("Caelestia palette updated")
        self.render_values()

    def guide(self):
        hint, field, sample = STEPS[self.step]
        self.query_one("#instruction").update("Advanced · Select a field, then use arrows on the slider."
            if self.advanced else f"{self.step+1}/{len(STEPS)}  {hint}")
        self.query_one("#advanced").label = "Guided" if self.advanced else "Advanced"
        if not self.advanced:
            self.rule = -1
            self.custom = ""
            self.query_one("#field").value = field
            if sample in self.samples:
                self.query_one("#sample").value = sample
        self.render_values()

    def local(self, data, create=False):
        _, device, _, path = self.targets[self.index]
        if not path:
            return data.setdefault("defaults", {}) if create else data.get("defaults", {})
        table = data
        for section, key in path:
            if section != "zones":
                table = data
            if create:
                table = table.setdefault(section, {}).setdefault(key, {})
                if section == "instances":
                    table["name"] = device.name
            else:
                table = table.get(section, {}).get(key, {})
        return table

    def render_values(self):
        if not self.ready_ui:
            return
        _, device, zone, path = self.targets[self.index]
        settings = resolve(self.data, path)
        self.source = self.custom or self.samples[self.query_one("#sample").value]
        output = palette.colour({"test": self.source}, settings | {"colour": "test"})
        displayed = self.source if self.before else output
        ref = self.query_one("#reference").value
        status = "Screen only"
        if ref:
            _, other, other_zone, other_path = self.targets[ref]
            if device and other.name != device.name:
                reference = palette.colour({"test": self.source}, resolve(self.original, other_path) | {"colour":"test"})
                self.preview(other, other_zone, reference)
                status = self.preview(device, zone, displayed)
            else:
                status = "Pick two different devices"
        else:
            status = self.preview(device, zone, displayed)
        if max(palette.transform(self.source, settings)["output"]) > 1:
            status += " · Clipping"
        swatch = Text()
        for title, rgb in [("Before", self.source), ("After", output)]:
            swatch.append(f" {title} #{rgb} ")
            if "NO_COLOR" not in os.environ:
                swatch.append("      ", style=f"on #{rgb}")
        swatch.append(("  ORIGINAL  " if self.before else "  ") + str(status))
        self.query_one("#swatches").update(swatch)
        self.rules = settings.get("hue_corrections", [])
        if self.rule >= len(self.rules):
            self.rule = -1
        field = self.query_one("#field").value
        self.key, _, self.channel = field.partition(".")
        self.bounds = FIELDS[self.key]
        lo, hi, default, _ = self.bounds
        current = self.rules[self.rule] if self.rule >= 0 else settings
        self.value = current.get(self.key, default)
        if isinstance(self.value, list):
            self.value = self.value["RGB".index(self.channel) if self.channel else 0]
        width = max(10, self.query_one("#slider").size.width)
        n = round(min(1, (self.value-lo)/(hi-lo))*(width-1))
        self.query_one("#slider").update("━"*n+"●"+"─"*(width-n-1))
        self.query_one("#number").value = str(self.value)
        info = f"Rule {self.rule+1} {current}" if self.rule >= 0 else (
            "Local" if self.key in self.local(self.data) else "Inherited")
        self.query_one("#value").update(f"{field} {self.value} ({lo}–{hi}) · {info} · assigned {settings.get('colour','primary')}")

    def edit(self, key, value):
        proposed = deepcopy(self.data)
        local = self.local(proposed, True)
        if self.rule >= 0 and key not in ("colour","hue_corrections"):
            local = local.setdefault("hue_corrections", deepcopy(self.rules))[self.rule]
            if key not in {"gain","brightness","saturation","enabled"} | local.keys():
                return self.notify("Select a compatible hue adjustment or exit rule")
        elif key in ("hue","width","saturation_max"):
            return self.notify("Add or select a rule first")
        if value is None:
            if key in ("hue","width","saturation_max"):
                return self.notify("Remove the rule to reset its selector")
            local.pop(key, None)
        else:
            if key == "saturation":
                local.pop("saturation_override", None)
            if key == "saturation_override":
                local.pop("saturation", None)
            local[key] = value
        if not local and self.targets[self.index][2] and self.rule < 0:
            *_, device, zone, path = self.targets[self.index]
            table, name = path[-2]
            zones = proposed[table][name]["zones"]
            zones.pop(zone)
            if not zones:
                del proposed[table][name]["zones"]
        if proposed != self.data:
            self.history.append(self.data)
            self.future.clear()
            self.data = proposed
        self.before = False
        self.render_values()

    def set_number(self, value):
        lo, hi, default, step = self.bounds
        if not lo <= value <= hi:
            return self.notify(f"Choose a value between {lo} and {hi}")
        value = round(value) if step >= 1 else round(value, 5)
        if self.channel:
            current = self.rules[self.rule] if self.rule >= 0 else resolve(self.data, self.targets[self.index][3])
            old = current.get(self.key, default)
            channels = old.copy() if isinstance(old, list) else [old]*3
            channels["RGB".index(self.channel)] = value
            value = channels
        self.edit(self.key, value)

    def adjust(self, delta):
        self.set_number(self.value + delta*self.bounds[-1])

    def set_hue(self, hue):
        _, s, v = colorsys.rgb_to_hsv(*bytes.fromhex(self.source))
        rgb = colorsys.hsv_to_rgb(hue % 1, s or 1, v or 255)
        self.custom = bytes(round(x) for x in rgb).hex()
        self.render_values()

    def set_fraction(self, fraction):
        lo, hi, *_ = self.bounds
        self.set_number(lo + (hi-lo)*fraction)

    def on_input_submitted(self, event):
        try:
            value = event.value.lstrip("#")
            if event.input.id == "number":
                self.set_number(float(value))
            elif event.input.id == "custom":
                if re.fullmatch("[a-fA-F0-9]{6}", value):
                    self.custom = value
                elif value.isdigit() and 0 <= int(value) < 360:
                    self.custom = bytes(round(c*255) for c in colorsys.hsv_to_rgb(int(value)/360,1,1)).hex()
                else:
                    raise ValueError
                self.render_values()
        except ValueError:
            self.notify("Enter a valid value")

    def on_select_changed(self, event):
        if not self.ready_ui or event.value != event.select.value:
            return
        if event.select.id in ("target","reference"):
            self.preview.reset()
            self.index = self.query_one("#target").value
            self.rule = -1
        if event.select.id == "sample":
            self.custom = ""
        self.render_values()

    def check_action(self, action, parameters):
        if action in {"advanced","compare","reset","undo","redo"} and self.ready_ui:
            return self.query_one("#editor").display
        return True

    def action_advanced(self):
        self.advanced = not self.advanced
        self.guide()

    def action_compare(self):
        self.before = not self.before
        self.render_values()

    def action_reset(self):
        self.edit(self.key, None)

    def action_undo(self):
        if self.history:
            self.future.append(self.data)
            self.data = self.history.pop()
            self.render_values()

    def action_redo(self):
        if self.future:
            self.history.append(self.data)
            self.data = self.future.pop()
            self.render_values()

    def action_help(self):
        self.notify("Choose a sample, then a field. Focus slider and use arrows. Shift for larger steps. Enter confirms numeric input.")

    def action_cancel(self):
        if self.query_one("#review").display:
            self.query_one("#review").display = False
            self.query_one("#editor").display = True
            self.render_values()
        elif self.original == self.data:
            self.exit()
        else:
            self.action_review()

    def action_review(self):
        diff = unified_diff(dumps(self.original).splitlines(), dumps(self.data).splitlines(), lineterm="")
        ports = [key for key in self.data.get("instances", {}) if key.startswith("port:")]
        warning = "Review changes · Opted-in controllers may write flash immediately on apply.\n"
        try:
            for device, settings in profiles.base_data().get("devices", {}).items():
                if settings.get("persist"):
                    interval = settings.get("persist_interval", "default")
                    warning += f"Onboard save enabled · {device} · {interval}\n"
        except (ValueError, OSError) as error:
            self.notify(str(error))
        if ports:
            warning += "Saving confirms port binding. These settings follow the port, even if hardware changes.\n"
        self.query_one("#diff").update(warning + "\n".join(diff))
        self.query_one("#editor").display = False
        self.query_one("#review").display = True

    def on_button_pressed(self, event):
        key = event.button.id
        if key == "save":
            name = self.query_one("#profile").value.strip() or None
            try:
                if name and profiles.path(name).exists():
                    return self.notify("That profile exists. Choose a new name.")
                profiles.validate(self.data)
            except ValueError as error:
                return self.notify(str(error))
            self.exit((self.data, name))
        elif key == "discard":
            self.exit()
        elif key in ("cancel","back"):
            self.action_cancel()
        elif key in ("advanced","compare","reset","review_button"):
            getattr(self, "action_"+key.split("_")[0])()
        elif key in ("next","previous"):
            if key == "next" and self.step == len(STEPS)-1:
                return self.action_review()
            self.step = max(0, self.step + (1 if key == "next" else -1))
            self.advanced = False
            self.guide()
        elif key in ("plus","minus"):
            self.adjust(1 if key == "plus" else -1)
        elif key == "assign":
            sample = self.query_one("#sample").value
            if sample in self.colours and not self.custom:
                self.edit("colour", sample)
            else:
                self.notify("Choose a Caelestia palette key")
        elif key == "identify":
            _, target, zone, _ = self.targets[self.index]
            if target:
                self.preview(target, zone, "101010")
                self.set_timer(.75, self.render_values)
        elif key in ("yellow", "blue"):
            hue, gain = (60, [.85, 1., 1.]) if key == "yellow" else (240, [.65, 1., 1.])
            self.rule = len(self.rules)
            self.edit("hue_corrections", [*self.rules, {"hue": hue, "width": 30, "gain": gain}])
            self.query_one("#field").value = "gain.R"
        elif key in ("add", "neutral"):
            h = colorsys.rgb_to_hsv(*bytes.fromhex(self.source))[0]
            rule = {"hue": round(h*360)%360, "width": 25} if key == "add" else {"saturation_max": .1}
            self.rule = len(self.rules)
            self.edit("hue_corrections", [*self.rules, rule])
            self.query_one("#field").value = next(iter(rule))
        elif key == "toggle" and self.rule >= 0:
            self.edit("enabled", not self.rules[self.rule].get("enabled", True))
        elif key == "remove" and self.rule >= 0:
            rules = self.rules.copy()
            rules.pop(self.rule)
            self.rule = -1
            self.edit("hue_corrections", rules)
        elif key in ("cycle","exit_rule"):
            self.rule = (self.rule+1)%len(self.rules) if key == "cycle" and self.rules else -1
            self.render_values()


def run(args, devices, data, colours, preview):
    return Calibration(args, devices, data, colours, preview).run()
