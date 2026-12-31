# Changelog

## 0.3.0 — Calibration (unreleased)

**Check persistence before upgrading.** Automatic server startup can activate existing onboard saves. Devices with `persist = true` and `persist_interval = "instant"` or `0` can write to flash on the next sync.

- Keep OpenRGB running at graphical login with session mode, the default for fresh setups. Existing configurations retain their server policy. To opt in, set `server = "session"` under `[openrgb]` and rerun `caelestia-rgb setup`.
- Query a running OpenRGB server directly with `list` to show active modes, zone sizes, device identities and save support. Test server discovery with `caelestia-rgb doctor --test-server`.
- Reapply the controller mode after resume and preserve a fixed calibration preview when the wallpaper changes.
- Match LEDs in the guided terminal editor or tune brightness, channel gain, gamma, black point, white balance and selective hue corrections directly.
- Save named lighting profiles while keeping hardware exclusions and persistence settings in the base configuration.
- Distinguish identical devices when OpenRGB provides a reliable identity.
- Inspect the current palette with `caelestia-rgb colours`. Existing configurations retain their previous colours.

## 0.2.0 (2026-12-30)

- Configure both persistence waits per device with `persist_interval` in seconds or `"instant"`.

- Assign palette colours and saturation to named OpenRGB zones. Zone overrides suspend onboard saves for that device.

- Check onboard save support with `persist --status` and request a manual save for one device with `persist --device NAME`. Persistence is off by default. With `persist = true`, a device can save a stable colour after 30 minutes, with at most one attempt per user and device in a rolling 24 hours.

## 0.1.1 (2026-12-25)

- Restore lighting after resume even when the palette stays unchanged.

## 0.1.0 (2026-12-24)

- Sync compatible OpenRGB devices to Caelestia's primary colour.
- Choose palette colours, saturation and exclusions per device in TOML.
- Apply saved colours at login and on file changes with systemd user units.
- Inspect device support, preview colours and diagnose setup from the CLI.
