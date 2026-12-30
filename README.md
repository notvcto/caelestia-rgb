# caelestia-rgb

*Your wallpaper already sets the colours on your desktop. Give your keyboard, case lighting and other OpenRGB devices the same palette.*

By default, every compatible device gets Caelestia’s exact `primary` colour. Set a different palette key per device, tune washed-out LEDs or leave individual devices alone. A systemd user unit runs the sync at login, after resume and when the palette or configuration changes.

## Install on Arch Linux

Use Python 3.11+, OpenRGB 1.1+, systemd and a working Caelestia installation. Run OpenRGB as your desktop user. Start by choosing a wallpaper in Caelestia so it saves a palette.

**From this checkout**, install Arch’s `base-devel` group and run the following from the repository root.

```sh
bash packaging/aur/prepare.sh
cd packaging/aur
makepkg -si
```

For the AUR package, check [availability](https://aur.archlinux.org/packages/caelestia-rgb) and install with `paru -S caelestia-rgb`.

## First sync

```sh
caelestia-rgb setup
```

Setup enables automatic sync and applies the palette immediately. It can replace active lighting effects. To check the targets first, run `caelestia-rgb list` and `caelestia-rgb preview` before setup. Add any exclusions to your configuration first. Setup preserves existing settings.

| Command | Use it to |
| --- | --- |
| `caelestia-rgb list` | Find device names and lighting modes |
| `caelestia-rgb preview` | Inspect the colours without setting LEDs |
| `caelestia-rgb sync` | Apply the current palette now, including newly connected hardware |
| `caelestia-rgb doctor` | Check prerequisites and session integration |
| `caelestia-rgb persist --status` | Check device persistence support without saving |
| `caelestia-rgb persist --device NAME` | Request an onboard save for one device after confirmation |
| `caelestia-rgb disable` | Stop automatic sync and keep the current colours |
| `caelestia-rgb --version` | Check the installed version |

## Make the palette work on your hardware

Edit `~/.config/caelestia-rgb/config.toml`. The first three lines are enough for the default behaviour. Copy device names exactly from `caelestia-rgb list`.

```toml
[defaults]
colour = "primary"
saturation = 1.0

[devices."Razer Huntsman Mini"]
saturation = 2.65

[devices."MSI PRO B650M-A WIFI (MS-7D77)"]
saturation_override = 0.95

[devices."Example RGB Mouse"]
colour = "tertiary"

[devices."Example RGB Headset"]
enabled = false
```

| Setting | Default | Meaning |
| --- | --- | --- |
| `enabled` | `true` | Set to `false` to skip this device |
| `colour` | `"primary"` | Exact key in the scheme’s `colours` object, such as `secondary` or `tertiary`, with a six-digit RGB value |
| `saturation` | `1.0` | Nonnegative multiplier, capped at full saturation after multiplication |
| `saturation_override` | Unset | Absolute saturation from `0.0` to `1.0` |

Each device inherits the defaults. A device’s saturation setting replaces the inherited one. Pick only one saturation setting per table. Unknown settings or invalid values stop the sync before it changes lighting.

Devices with identical names share settings. To opt in only selected devices, set `enabled = false` under `[defaults]` and `enabled = true` under each device you want to control.

### Give zones different colours

Run `caelestia-rgb list` and copy the exact zone names. For example, to keep the first header on primary and change the second to secondary, add this below your device settings.

```toml
[devices."MSI PRO B650M-A WIFI (MS-7D77)".zones.JRAINBOW1]
colour = "primary"

[devices."MSI PRO B650M-A WIFI (MS-7D77)".zones.JRAINBOW2]
colour = "secondary"
```

Zones inherit the device settings. Override `colour`, `saturation` or `saturation_override` individually. Unlisted zones keep the device colour. Use quotes around names with spaces. Run `caelestia-rgb preview` to check assignments. Unknown or duplicate zone names stop the sync before any lighting commands.

Zone colours work only when the selected OpenRGB mode supports per-LED control and the zone has LEDs configured. Some controllers mirror headers. The tool never resizes zones. A device with zone overrides skips onboard saves, including manual saves, until you remove the overrides. Its previous onboard preset remains intact.

### Optional onboard saves

For lighting before login, read the [persistence guide](docs/persistence.md) first. Saving can overwrite a previous preset and wear device storage. The default is off. Add `persist = true` only under a specific device to allow an automatic save after 30 minutes of stable colour. An existing local OpenRGB SDK server is required. A manual save skips the stability delay only. By default both paths share one attempt per user and device in a rolling 24 hours. Device-level `persist_interval` sets both waits in whole seconds. `"instant"` or `0` removes both waits and can increase flash wear.

Run `caelestia-rgb persist --status` to inspect eligibility. Even an acknowledged save needs a physical cold-boot check.

### When everything looks white

A pale blue on a screen can look almost white through a CPU block diffuser. These are the RGB values sent for one real palette with the settings above.

| Target | Adjustment | Output |
| --- | --- | --- |
| Default | None | `#BCC5EE` |
| Keyboard | 2.65× saturation | `#6A81EE` |
| CPU block via motherboard | 95% saturation | `#0C35EE` |

Both adjustments preserve HSV hue and value. Neutral greys stay neutral. Use `preview` to compare the numbers and check the LEDs themselves to judge the result.

## How sync runs

```mermaid
flowchart LR
    A[Caelestia scheme.json] --> P[systemd user path]
    B[config.toml] --> P
    P --> S[caelestia-rgb sync]
    L[Graphical login] --> S
    R[System resume] --> P
    S --> O[OpenRGB CLI]
    O --> H[Compatible devices]
```

The Arch package installs a system sleep hook that touches `/run/caelestia-rgb-resume` after wake. The user watcher sees the change and reapplies the palette even when the wallpaper stayed the same. OpenRGB still runs as your desktop user. After upgrading from 0.1.0, run `systemctl --user daemon-reload` and `systemctl --user restart caelestia-rgb.path` if automatic sync was enabled.

Caelestia saves the palette in `~/.local/state/caelestia/scheme.json`. The state and configuration paths respect `XDG_STATE_HOME` and `XDG_CONFIG_HOME`. The user service runs once per activation and exits. New devices join on the next sync. No extra application daemon runs between changes.

See [tested hardware and limits](docs/compatibility.md) before assuming individual headers can be controlled separately.

## Troubleshooting

Run `caelestia-rgb doctor` first. For automatic sync failures, inspect the current boot’s user journal.

```sh
systemctl --user status caelestia-rgb.path
journalctl --user -b -u caelestia-rgb.service
```

- **Missing device.** Check `openrgb --list-detailed` as your normal user. If OpenRGB cannot access the device, check its supported hardware and distribution udev rules before retrying.
- **Missing palette.** Select a Caelestia scheme and run `caelestia-rgb sync`.
- **Device detected but unchanged.** Check the available modes, exclusions and other RGB applications that might overwrite the colour. Check your controller’s zone configuration in OpenRGB.
- **Manual sync works but login does not.** Run `systemctl --user is-active graphical-session.target`. For sessions without an active target, use the manual integration below.

### Manual integration

Run `caelestia-rgb disable` first if you enabled the units. Add `caelestia-rgb sync` to your compositor’s login commands. In Caelestia’s `cli.json`, set the theme hook as shown if you have no existing hook.

```json
{
  "theme": {
    "postHook": "caelestia-rgb sync </dev/null >/dev/null 2>&1 &"
  }
}
```

Merge this into your existing configuration. If a hook already exists, keep its commands and add the sync command on a new line in the same string using the JSON escape `\n`. Run `sync` manually after editing TOML in this mode.

## Uninstall

```sh
caelestia-rgb disable
sudo pacman -Rns caelestia-rgb
```

Remove any manual login and hook commands you added. The package leaves your personal configuration in place. Delete `~/.config/caelestia-rgb/config.toml` separately if you no longer need it.

## Contributing

[Hardware reports and test instructions](CONTRIBUTING.md) explain how to contribute without exposing serial numbers or personal paths.

Built around [Caelestia](https://github.com/caelestia-dots/cli) and [OpenRGB](https://openrgb.org/). For an alternative with interactive calibration, see [caelestia-rgb-sync](https://github.com/FoxlikeCreature/caelestia-rgb-sync).

[MIT license](LICENSE)
