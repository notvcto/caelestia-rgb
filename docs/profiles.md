# Switch lighting looks without changing hardware policy

A profile saves the palette assignments and calibration for your devices and zones. It follows wallpaper changes because it stores palette keys. The base configuration keeps control of device exclusions, [OpenRGB server settings](server.md) and onboard saves.

## Make a night profile

```sh
caelestia-rgb profile save night
caelestia-rgb profile preview night
caelestia-rgb profile apply night
caelestia-rgb calibrate
```

Save creates an inactive snapshot of the current look. Preview calculates its output without setting LEDs. Apply selects it and runs a sync. Lower brightness in the editor and save. The active profile now contains your changes. Your original look stays in `config.toml`.

**Check persistence first.** Applying a look, returning to base or saving changes can immediately update controller flash on devices configured with `persist = true` and a zero or instant interval. See [onboard saves](persistence.md).

```sh
caelestia-rgb profile list
caelestia-rgb profile base
caelestia-rgb profile delete night
```

Return to base before deleting an active profile. Use `profile save NAME --force` only when you intend to replace an existing snapshot.

## Where your settings live

Use 1 to 64 ASCII letters, digits, underscores or hyphens for a name. Profiles live in `~/.config/caelestia-rgb/profiles/NAME.toml`. The current selection lives in `~/.local/state/caelestia-rgb/active-profile`. The XDG configuration and state directories take precedence.

Named looks replace base appearance settings. Keep `enabled`, `persist` and `persist_interval` in the base configuration. If a profile goes missing or fails validation, repair its TOML or run `caelestia-rgb profile base` to recover.
