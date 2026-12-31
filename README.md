# caelestia-rgb

<!-- latest-release --> **Latest release** [caelestia-rgb 0.3.0 — Calibration](https://github.com/notvcto/caelestia-rgb/releases/tag/v0.3.0)

*Your wallpaper already sets the colours on your desktop. Give your keyboard, case lighting and other OpenRGB devices the same palette.*

By default, every compatible device gets Caelestia’s exact `primary` colour. Set a different palette key per device, tune washed-out LEDs or leave individual devices alone. A systemd user unit runs the sync at login, after resume and when the palette or configuration changes.

## Install on Arch Linux

Use Python 3.11+, OpenRGB 1.1+, systemd and a working Caelestia installation. Run OpenRGB as your desktop user. Start by choosing a wallpaper in Caelestia so it saves a palette.

[Download the latest Arch package](https://github.com/notvcto/caelestia-rgb/releases/latest) and follow the release instructions.

**From this checkout**, install Arch’s `base-devel` group and run the following from the repository root.

```sh
bash packaging/aur/prepare.sh
cd packaging/aur
makepkg -si
```

**Check persistence before upgrading.** Automatic server startup can activate existing onboard saves. Devices with `persist = true` and `persist_interval = "instant"` or `0` can write to flash on the next sync. See [persistence](docs/persistence.md).

## First sync

```sh
caelestia-rgb list
caelestia-rgb preview
caelestia-rgb setup
```

Setup applies the palette immediately and enables automatic updates. It can replace active lighting effects. To exclude a device, edit `~/.config/caelestia-rgb/config.toml` before running setup. Use the exact device name from `list`.

```toml
[devices."Example RGB Headset"]
enabled = false
```

## Match your lighting

If the same colour looks different on your keyboard and case, run `caelestia-rgb calibrate` for guided matching. Use `caelestia-rgb calibrate --advanced` for individual channels and hue corrections. These commands require v0.3.0 or later.

Calibration reuses an existing [OpenRGB server](docs/server.md) or starts a temporary one automatically. [Live previews](docs/previews.md) depend on controller capabilities. Use `caelestia-rgb calibrate --offline` for screen-only adjustment. See [calibration](docs/calibration.md), [profiles](docs/profiles.md) and [identical devices](docs/identities.md).

## Documentation

Start with the [GitHub Wiki](https://github.com/notvcto/caelestia-rgb/wiki) or the [versioned guides](docs/README.md). Jump to [configuration](docs/configuration.md), [zones](docs/zones.md), [persistence](docs/persistence.md), [hardware compatibility](docs/compatibility.md) or [troubleshooting](docs/operations.md#troubleshooting).

## Uninstall

```sh
caelestia-rgb disable
sudo pacman -Rns caelestia-rgb
```

Remove any manual login and hook commands you added. The package leaves your personal configuration in place. Keep your profiles and persistence history if you plan to reinstall.

## Contributing

[Hardware reports and test instructions](CONTRIBUTING.md) explain how to contribute without exposing serial numbers or personal paths.

## Acknowledgements

Built around [Caelestia](https://github.com/caelestia-dots/cli) and [OpenRGB](https://openrgb.org/). Thanks to FoxlikeCreature for the interactive calibration work in [caelestia-rgb-sync](https://github.com/FoxlikeCreature/caelestia-rgb-sync).

[MIT license](LICENSE)
