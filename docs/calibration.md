# Match different LEDs to the same palette

*Run `caelestia-rgb calibrate` to compare the lights in your case with a reference. Start by matching brightness on white. Then check red, green and blue before tuning Caelestia's actual palette.*

If your keyboard looks fine but the CPU block looks almost white, select the block's controller or [zone](zones.md). Raise saturation until the pale colours become distinct. Check several wallpapers before saving. A fixed saturation can make subtle colours look equally vivid.

Use `caelestia-rgb calibrate --advanced` for individual controls. Run `caelestia-rgb preview` to check the computed hex values without changing LEDs.

Start on a specific target with `caelestia-rgb calibrate --device "Example keyboard"` or use `--id` with a unique identity prefix from `caelestia-rgb list`. Add `--zone NAME` to either form to choose a header. See [live previews](previews.md) for SDK setup, screen-only calibration and controls.

## Adjust the part that looks wrong

Set these keys under defaults, a device or a zone in your [configuration](configuration.md). Each specific setting replaces its inherited value. RGB arrays follow red, green, blue order.

| Setting | Default | Range and use |
|---|---|---|
| `brightness` | 1 | 0 to 2. Try 0.6 on an overly bright keyboard. |
| `saturation` | 1 | Nonnegative multiplier. Greys stay grey. |
| `saturation_override` | Unset | 0 to 1. Replaces the multiplier for non-grey colours. |
| `gain` | [1, 1, 1] | 0 to 4 per channel. Lower green if white looks green. |
| `temperature` | 6500 | 1000 to 12000 K. Lower warms white, higher cools it. |
| `gamma` | 1 | 0.1 to 5, scalar or RGB array. Above 1 lifts midtones. |
| `black_point` | [0, 0, 0] | 0 to 0.25 per channel. Raise dim channels that cut out. Zero input stays off. |
| `hue_corrections` | [] | A list of selective adjustments. Set an empty list to clear inherited rules. |

## Fix yellow without changing red

If yellow appears orange on a controller, try reducing red around 60 degrees. If blue looks purple, reduce red around 240 degrees. Replace the example device name with one from `caelestia-rgb list`.

```toml
[[devices."Example controller".hue_corrections]]
name = "Yellow looks orange"
enabled = true
hue = 60
width = 25
gain = [0.9, 1.0, 1.0]

[[devices."Example controller".hue_corrections]]
name = "Blue looks purple"
hue = 240
width = 25
gain = [0.8, 1.0, 1.0]
```

Set `hue` from 0 to 359 degrees. The correction fades smoothly to zero at `width` degrees on either side, wrapping through red. Width accepts 1 to 180 degrees. Overlapping rules multiply their weighted gain, saturation and brightness factors. Grey skips hue rules. To target near-neutral colours use `saturation_max = 0.1` in place of both hue and width. This selects all colours at or below the threshold, from 0 to 1.

## How the output is calculated

The pipeline applies HSV saturation, selective corrections, white balance, gain, gamma, black point and finally brightness. The [Tanner Helland temperature approximation](https://tannerhelland.com/2012/09/18/convert-temperature-rgb-algorithm-code.html) is normalized against 6500 K. Treat the Kelvin value as a visual adjustment. Actual LED colour depends on the hardware.

Gamma raises each channel to the reciprocal of its exponent. Black point maps nonzero values into the range from the selected floor to full intensity. Finally the output is clamped and rounded to eight bits per channel. If several colours look identical at full intensity, reduce gain or brightness to recover detail.
