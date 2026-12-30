# Onboard lighting persistence

*Use ordinary sync to restore your palette at login and after resume. Consider an onboard save only if you want a controller to remember a colour before your desktop starts.*

A save can overwrite a controller’s previous lighting preset. Record the old settings before proceeding. Repeated writes can wear out nonvolatile storage. Never automate the manual confirmation command.

## Check support first

**Check persistence before upgrading.** Automatic server startup can activate existing onboard saves. Devices with `persist = true` and `persist_interval = "instant"` or `0` can write to flash on the next sync.

Run as your desktop user. The [local SDK server](server.md) starts on demand by default. The status check only inspects an existing server. Run `caelestia-rgb doctor --test-server` to test startup. A delayed save skips the write if the new server cannot verify the live colour and mode.

```sh
caelestia-rgb persist --status
```

Status checks support without requesting a save. A controller that accepts live colour changes can still lack onboard save support.

## Opt in one device

Add the following option to the existing device table in `~/.config/caelestia-rgb/config.toml`. Replace the example name with the exact reported name. Never place `persist` under `[defaults]`.

```toml
[devices."Example controller"]
persist = true
```

This enables **automatic onboard writes**. Ordinary colour sync still uses the OpenRGB CLI. A transient systemd user timer allows the colour to settle for 30 minutes before a save attempt. Set `persist = false` or remove the option to opt out.

The controller needs a unique serial number or motherboard identity. Its active mode must be Static and advertise manual saving without automatic saving. The LEDs must report one uniform colour matching the resolved palette colour after all calibration adjustments. Switching a [profile](profiles.md) can trigger a write on opted-in devices, including immediately when the interval is zero. If these checks fail, review `persist --status` and `preview` instead of forcing a write.

## Set the save interval

With `persist = true`, add one interval setting to the existing device table. The full example below replaces the previous example.

```toml
[devices."Example controller"]
persist = true
persist_interval = 600       # 10 minutes
# persist_interval = "instant"
```

A nonnegative whole number sets both the time the colour must stay stable and the minimum gap between attempts, in seconds. Changing the colour restarts the stability timer. Omit the key to keep the original 30-minute delay and 24-hour cooldown.

**Flash wear:** `"instant"` or `0` removes both waits. Each new eligible colour can trigger a write during sync, including while browsing wallpapers. Saving the configuration can trigger the first write immediately. An acknowledged, unchanged colour is skipped. An uncertain result for the same colour still blocks automatic retry.

## Request a manual save

```sh
caelestia-rgb persist --device "Example controller"
```

Check the target and type `SAVE` only if you accept the write. This skips the stability wait. Both paths share the configured cooldown. An ambiguous result still consumes the attempt. Keep `$XDG_STATE_HOME/caelestia-rgb/persistence.json` intact (normally `~/.local/state/caelestia-rgb/persistence.json`) so the cooldown survives restarts.

## Check the result on the hardware

Even an acknowledged request does not prove that firmware retained the colour. To check retention, shut down normally and observe the LEDs on the next cold boot before the desktop or another lighting tool can reapply a colour. Record the controller model, firmware, mode and observed behaviour. Treat retention as unverified until you have tested it on that device.

Disabling sync or removing the package cannot restore a previous onboard preset. Use your controller’s own settings to restore it.

[Wiki home](README.md)
