# Hardware compatibility

*Discovery and physical colour control are separate checks. A successful command alone cannot confirm that the LEDs changed.*

These results come from testing on Arch Linux with Hyprland and OpenRGB 1.1. Support varies by controller and firmware.

| Device | Confirmed | Limits and open questions |
| --- | --- | --- |
| Razer Huntsman Mini | Live calibration, Static colour, saturation and named profile restoration at login | Static mode did not advertise OpenRGB manual save on this unit |
| MSI PRO B650M-A WIFI (MS-7D77) | Mystic Light Static colour, resume, onboard persistence and independent ARGB headers | Zone overrides suspend onboard saves |
| be quiet! Pure Loop 2 | CPU block independently controlled on JRAINBOW1 with 10 configured LEDs | Counts can vary with hardware and wiring |

The three stock Fractal Aspect 12 RGB fans shared JRAINBOW2 with six configured LEDs. Both headers responded independently once their LED counts were configured in OpenRGB. The program leaves zone sizes, fan speeds and pump controls alone.

## Check your own hardware

1. Run `openrgb --list-detailed` as your desktop user. Keep the output private because it can contain serial numbers.
2. Compare the names and modes with `caelestia-rgb list`.
3. Use `caelestia-rgb preview` to inspect assignments. Exclude devices you want to leave alone before applying anything.
4. Run `caelestia-rgb sync` and check which lights actually change. Record the software versions, device model and observed result.

Devices with identical names share settings by default. See [device identities](identities.md). The session server passed graphical login, suspend/resume and restart recovery on this setup. The first wallpaper change after server recovery synced both controllers without visible flicker. Duplicate-device targeting was tested in simulation. New devices inherit defaults on the next sync. Only devices detected by OpenRGB participate.

[Report a device](../CONTRIBUTING.md) even if only some of its zones responded.

[Wiki home](README.md)

## Temporary server discovery

A read-only test with OpenRGB 1.1 detected the Razer Huntsman Mini and MSI PRO B650M-A WIFI in 2.29 seconds, then stopped the owned server. The keyboard reported Direct mode with live preview support. The motherboard reported Rainbow wave, so its preview stayed on screen. Both advertised Static for ordinary sync. This check did not exercise physical colour changes or flash saves.
