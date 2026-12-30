# caelestia-rgb wiki

*Choose what lights up, which palette colours to use and when to save them.*

These pages follow `main`. Run `caelestia-rgb --version` first. **Zones and onboard saves require the 0.2 development build.** The [0.1.1 guide](https://github.com/notvcto/caelestia-rgb/blob/v0.1.1/README.md) covers the current stable release.

| I want to… | Start here |
| --- | --- |
| Install or remove the package | [Getting started](../README.md) |
| Find a setting, exclude a device or tune saturation | [Configuration](configuration.md) |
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
