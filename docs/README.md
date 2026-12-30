# caelestia-rgb wiki

*Choose what lights up, which palette colours to use and when to save them.*

Check your installed version with `caelestia-rgb --version`. Calibration, profiles and individual device identities require 0.3.0 or later. Zones and onboard saves require 0.2.0 or later. For older versions, open the README at the matching [release tag](https://github.com/notvcto/caelestia-rgb/tags).

| I want to… | Start here |
| --- | --- |
| Install or remove the package | [Getting started](../README.md) |
| Find a setting, exclude a device or tune saturation | [Configuration](configuration.md) |
| Check or configure the local SDK server | [OpenRGB server management](server.md) |
| Match LEDs or fix difficult colours | [Calibration and hue corrections](calibration.md) |
| Understand why previews are screen-only | [Live previews](previews.md) |
| Save and switch lighting looks | [Profiles](profiles.md) |
| Tell identical controllers apart | [Device identities](identities.md) |
| Assign different colours to headers | [Zones](zones.md) |
| Keep lighting through a cold boot | [Onboard persistence](persistence.md) |
| Check which hardware has been tested | [Compatibility](compatibility.md) |
| Look up commands, fix login or resume sync, or use manual hooks | [Commands and troubleshooting](operations.md) |

## Check your setup

```sh
caelestia-rgb list
caelestia-rgb preview
caelestia-rgb doctor
```

These commands leave the LEDs alone. If automatic sync is already active, saving the configuration can apply changes immediately. Use `caelestia-rgb disable` before editing if you want to preview first, then run `caelestia-rgb setup` to re-enable sync.
