# Distinguish identical controllers

Run `caelestia-rgb list`. A name such as `ENE DRAM` can refer to several devices. Keep a single device table when they should all match. A device index can change when you reconnect hardware.

## Assign a different colour to one device

Use the editor to choose an individual target when an identity is available. To edit the base look manually, copy the full identity and device name from discovery. Replace the placeholder below.

```toml
[devices."ENE DRAM"]
colour = "primary"

[instances."serial:FULL_ID"]
name = "ENE DRAM"
colour = "tertiary"
```

A unique serial follows the controller. An explicit `port:` assignment follows a physical location. A replacement connected to the same port can inherit its appearance. Only choose that binding if the location stays consistent after reconnecting. A motherboard may have a `board:` identity.

If OpenRGB cannot distinguish your devices reliably, keep the shared name. Avoid posting raw OpenRGB listings because they can contain serial numbers. Keep exclusions and [persistence](persistence.md) in your base device table. Individual lighting assignments do not establish eligibility for onboard writes.
