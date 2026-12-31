# OpenRGB starts when a command needs it

*Run `caelestia-rgb calibrate` as your desktop user. Fresh setups keep an OpenRGB SDK server available on localhost throughout the graphical session. Existing configurations without a server setting continue to use temporary startup when needed.*

**Upgrading with persistence enabled?** Check your [onboard save settings](persistence.md) before your first sync. A controller that previously had no accessible server may now save to flash immediately if its interval is `0` or `"instant"`.

## Ordinary colour sync can run without a server

The CLI handles ordinary palette changes. Live calibration, individual device targeting and onboard saves use OpenRGB 1.1 with SDK protocol 6. A temporary server stays available during calibration so slider adjustments share the same session.

`list`, `preview`, `profile preview`, `persist --status` and plain `doctor` leave server startup to you. They may show fewer capabilities when the server is offline. Use `calibrate --offline` to skip hardware discovery in the editor.

## You control startup in the base configuration

The optional settings below show the fresh setup defaults in `~/.config/caelestia-rgb/config.toml`. Switching profiles leaves them alone.

```toml
[openrgb]
server = "session"
port = 6742
startup_timeout = 20
```

| Setting | Behaviour |
|---|---|
| `server = "auto"` | Try your existing localhost server first. Start a temporary one if needed and safe. |
| `server = "session"` | Keep a localhost SDK server available during the graphical session. Run setup to apply. |
| `server = "existing"` | Use only the server you manage. |
| `server = "disabled"` | Skip SDK features. Ordinary CLI sync remains available. |
| `port` | Port of your existing server, from 1024 to 65535. Temporary servers pick an available port on `127.0.0.1`. |
| `startup_timeout` | Allow 5 to 60 whole seconds for startup and discovery. |

## Test the connection without applying a colour

```sh
caelestia-rgb doctor --test-server
```

To exercise temporary startup, close your own OpenRGB instance first and use `auto`. The test requests neither LED changes nor onboard saves.

If OpenRGB is already running without a reachable SDK server, enable its server and check the configured port, or close OpenRGB and retry. If another service occupies the port, check your server settings. For slow detection, verify device permissions and increase `startup_timeout` if needed.

A successful connection alone cannot guarantee a safe [live preview](previews.md). Check the controller's active mode and identity before troubleshooting individual LEDs.

## Why managed sessions use the SDK directly

In a read-only check on OpenRGB 1.1, the CLI client listed two physical controllers twice. Disabling local detection returned an empty list. Managed sessions therefore discover devices and apply colours through the same SDK endpoint. A lost connection cannot silently switch a managed write to local CLI detection.

The active mode controls live preview eligibility. Ordinary sync can select a compatible volatile Static or Direct mode. A freshly started server can report a different active mode from a previous session. A delayed flash save skips the write if it cannot verify the expected active mode and colour.

After a lighting write, an owned server stays alive for two extra seconds so slow controllers can finish updating. SDK readback alone cannot confirm the physical LED colour. Read-only diagnostics skip this delay.

## Keep OpenRGB running during your desktop session

Set `server = "session"` under `[openrgb]` and rerun `caelestia-rgb setup`. This applies the configured mode and port and enables a systemd user service for graphical login. Caelestia-rgb reuses a compatible server already listening on the configured localhost port. If the endpoint becomes unavailable, sync reports the error and leaves the lighting alone.

Rerun setup after changing server settings. Switch to `auto` and rerun setup to return to temporary startup. `caelestia-rgb disable` stops the managed service and watcher.
