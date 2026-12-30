# Hardware compatibility

*Discovery and physical colour control are separate checks. A successful command alone cannot confirm that the LEDs changed.*

The original prototype ran on Arch Linux with Hyprland, Caelestia Shell 2.6.0, Caelestia CLI 1.1.4 and OpenRGB 1.1. These are physical observations from that setup.

| Device | Confirmed | Still unverified |
| --- | --- | --- |
| Razer Huntsman Mini | Static colour and saturation changes | Other variants and layouts |
| MSI PRO B650M-A WIFI (MS-7D77) | Mystic Light motherboard-wide static colour | Independent header control |
| be quiet! AIO, exact model unknown | CPU block followed the MSI colour | Other wiring and controllers |

The AIO appeared as part of the motherboard lighting. Fans on the same controller may follow it too. The program leaves zone sizes, fan speeds and pump controls alone.

## Check your own hardware

1. Run `openrgb --list-detailed` as your desktop user. Keep the output private because it can contain serial numbers.
2. Compare the names and modes with `caelestia-rgb list`.
3. Use `caelestia-rgb preview` to inspect assignments. Exclude devices you want to leave alone before applying anything.
4. Run `caelestia-rgb sync` and check which lights actually change. Record the software versions, device model and observed result.

Devices with identical names share the same configuration. New devices inherit defaults on the next sync. Devices visible only through another backend are outside v0.1.

[Report a device](../CONTRIBUTING.md) even if only some of its zones responded.

[Wiki home](README.md)
