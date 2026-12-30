# Hardware compatibility

*Discovery and physical colour control are separate checks. A successful command alone cannot confirm that the LEDs changed.*

These results come from testing on Arch Linux with Hyprland and OpenRGB 1.1. Support varies by controller and firmware.

| Device | Confirmed | Limits and open questions |
| --- | --- | --- |
| Razer Huntsman Mini | Static colour and saturation changes | Static mode did not advertise manual save on this unit |
| MSI PRO B650M-A WIFI (MS-7D77) | Mystic Light static colour, resume and onboard persistence | Independent header control |
| be quiet! AIO, exact model unknown | CPU block followed the MSI colour | Other wiring and controllers |

The be quiet! AIO and Fractal case fans followed the same motherboard colour. The program leaves zone sizes, fan speeds and pump controls alone.

## Check your own hardware

1. Run `openrgb --list-detailed` as your desktop user. Keep the output private because it can contain serial numbers.
2. Compare the names and modes with `caelestia-rgb list`.
3. Use `caelestia-rgb preview` to inspect assignments. Exclude devices you want to leave alone before applying anything.
4. Run `caelestia-rgb sync` and check which lights actually change. Record the software versions, device model and observed result.

Devices with identical names share settings by default. See [device identities](identities.md). The table above covers ordinary sync. [Temporary server startup](server.md), live calibration and duplicate-device handling still need physical verification. New devices inherit defaults on the next sync. Only devices detected by OpenRGB participate.

[Report a device](../CONTRIBUTING.md) even if only some of its zones responded.

[Wiki home](README.md)

## Temporary server discovery

A read-only test with OpenRGB 1.1 detected the Razer Huntsman Mini and MSI PRO B650M-A WIFI in 2.29 seconds, then stopped the owned server. The keyboard reported Direct mode with live preview support. The motherboard reported Rainbow wave, so its preview stayed on screen. Both advertised Static for ordinary sync. This check did not exercise physical colour changes or flash saves.
