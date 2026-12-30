# Check what will change before applying it

Use `caelestia-rgb preview` to inspect the final colours without changing any LEDs. Use `caelestia-rgb calibrate --offline` to tune settings on screen. Saving a configuration may trigger automatic synchronization.

For live calibration start the OpenRGB SDK server locally on `127.0.0.1:6742` as your desktop user. Use OpenRGB 1.1 with protocol 6. Keep other lighting editors closed. The program never starts the server for you.

## When the preview stays on screen

Successful ordinary sync does not guarantee a safe preview. The controller needs a verifiable target and a mode that can change colours temporarily without automatic onboard saves. A CLI listing of mode names alone cannot establish that.

If the controller disconnects, close the editor, reconnect the device and run `caelestia-rgb list` again. If the editor stopped unexpectedly, run `caelestia-rgb sync` to apply your saved look. Normal sync follows your existing [persistence policy](persistence.md).

## Compare the result

Press `B` to compare colours, `A` to switch editors and `Ctrl+S` to review. Check [real palette colours](calibration.md) alongside the standard reference colours. Terminal swatches are estimates. Judge the final result on the LEDs themselves.
