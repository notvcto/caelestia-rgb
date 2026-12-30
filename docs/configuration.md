# Configuration

Edit `~/.config/caelestia-rgb/config.toml`. With no configuration file, all supported devices use the primary colour. Copy device names exactly from `caelestia-rgb list`.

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

## Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| `enabled` | `true` | Set to `false` to skip this device |
| `colour` | `"primary"` | Exact key in the scheme’s `colours` object, such as `secondary` or `tertiary`, with a six-digit RGB value |
| `saturation` | `1.0` | Nonnegative multiplier, capped at full saturation after multiplication |
| `saturation_override` | Unset | Absolute saturation from `0.0` to `1.0` |

Set `[openrgb]` in the base file to control [server mode, port and startup timeout](server.md). See [calibration](calibration.md) for brightness, RGB gain, gamma, black point, temperature and hue corrections. [Profiles](profiles.md) can replace the active appearance.

**Device-only settings** in 0.2.0 or later

| Setting | Default | Meaning |
| --- | --- | --- |
| `zones` | Empty | [Named overrides](zones.md) for individual lighting zones. These disable onboard saves for the device. |
| `persist` | `false` | Allow [onboard writes](persistence.md) on eligible hardware. Enabling this can overwrite a saved preset. |
| `persist_interval` | Unset | Whole seconds for both stability and cooldown. Omit for 30 minutes of stability and a 24-hour cooldown. `0` or `"instant"` removes both waits and can increase flash wear. This setting alone never enables saving. |

## Inheritance

Each device inherits the defaults. A device’s saturation setting replaces the inherited one. Pick only one saturation setting per table. Unknown settings or invalid values stop the sync before it changes lighting.

Devices with identical names share settings unless you configure [individual identities](identities.md). To opt in only selected devices, set `enabled = false` under `[defaults]` and `enabled = true` under each device you want to control.

## When everything looks white

A pale blue on a screen can look almost white through a CPU block diffuser. These are the RGB values sent for one real palette with the settings above.

| Target | Adjustment | Output |
| --- | --- | --- |
| Default | None | `#BCC5EE` |
| Keyboard | 2.65× saturation | `#6A81EE` |
| CPU block via motherboard | 95% saturation | `#0C35EE` |

Both adjustments preserve HSV hue and value. Neutral greys stay neutral. Use `preview` to compare the numbers and check the LEDs themselves to judge the result.

## Find available colours

The keys depend on your current scheme. Run `caelestia-rgb colours` to list available palette keys.

The configuration path respects `XDG_CONFIG_HOME`. Use `caelestia-rgb preview` to check the resolved assignments.

[Wiki home](README.md)
