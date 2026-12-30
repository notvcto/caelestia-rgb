# Give zones different colours

Run `caelestia-rgb list` and copy the exact zone names. For example, to keep the first header on primary and change the second to secondary, add this below your device settings.

```toml
[devices."MSI PRO B650M-A WIFI (MS-7D77)".zones.JRAINBOW1]
colour = "primary"

[devices."MSI PRO B650M-A WIFI (MS-7D77)".zones.JRAINBOW2]
colour = "secondary"
```

Zones inherit the device settings. Override `colour`, `saturation`, `saturation_override` or [calibration adjustments](calibration.md) individually. Unlisted zones keep the device colour. Use quotes around names with spaces. Run `caelestia-rgb preview` to check assignments. Unknown or duplicate zone names stop the sync before any lighting commands.

Zone colours work only when the selected OpenRGB mode supports per-LED control and the zone has LEDs configured. Some controllers mirror headers. The tool never resizes zones. A device with zone overrides skips onboard saves, including manual saves, until you remove the overrides. Its previous onboard preset remains intact.

See [configuration inheritance](configuration.md#inheritance) and [tested hardware](compatibility.md).

[Wiki home](README.md)
