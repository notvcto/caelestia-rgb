# Commands and troubleshooting

| Command | Use it to |
| --- | --- |
| `caelestia-rgb list` | Find device names and lighting modes |
| `caelestia-rgb colours` | Inspect available Caelestia palette keys |
| `caelestia-rgb calibrate` | [Match devices visually](calibration.md) |
| `caelestia-rgb profile list` | Check the active [profile](profiles.md) |
| `caelestia-rgb preview` | Inspect the colours without setting LEDs |
| `caelestia-rgb sync` | Apply the current palette now, including newly connected hardware |
| `caelestia-rgb doctor` | Check prerequisites and session integration |
| `caelestia-rgb persist --status` | Check device persistence support without saving |
| `caelestia-rgb persist --device NAME` | Request an onboard save for one device after confirmation |
| `caelestia-rgb doctor --test-server` | [Test SDK discovery and temporary startup](server.md) |
| `caelestia-rgb disable` | Stop automatic sync and keep the current colours |
| `caelestia-rgb --version` | Check the installed version |

## How sync runs

```mermaid
flowchart LR
    A[Caelestia scheme.json] --> P[systemd user path]
    B[config.toml] --> P
    C[Profiles and active selection] --> P
    P --> S[caelestia-rgb sync]
    L[Graphical login] --> S
    R[System resume] --> P
    S --> O[OpenRGB CLI]
    O --> H[Compatible devices]
```

The Arch package installs a system sleep hook that touches `/run/caelestia-rgb-resume` after wake. The user watcher sees the change and reapplies the palette even when the wallpaper stayed the same. OpenRGB still runs as your desktop user. After upgrading to 0.3.0, run `systemctl --user daemon-reload` and `systemctl --user restart caelestia-rgb.path` if automatic sync was enabled.

Caelestia saves the palette in `~/.local/state/caelestia/scheme.json`. The state and configuration paths respect `XDG_STATE_HOME` and `XDG_CONFIG_HOME`. The user service runs once per activation and exits. New devices join on the next sync. No extra application daemon runs between changes.

See [tested hardware and limits](compatibility.md) before assuming individual headers can be controlled separately.

## Troubleshooting

Run `caelestia-rgb doctor` first. For automatic sync failures, inspect the current boot’s user journal.

```sh
systemctl --user status caelestia-rgb.path
journalctl --user -b -u caelestia-rgb.service
```

- **Preview stays on screen.** Check the local SDK server and [preview requirements](previews.md).
- **An edit to the base colour has no effect.** Check `caelestia-rgb profile list` and return to the base look with `caelestia-rgb profile base`.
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

[Wiki home](README.md)
