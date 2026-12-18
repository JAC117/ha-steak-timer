# 🥩 Steak Timer for Home Assistant

A step-by-step steak timer and cooking guide. Pick the cut, thickness, doneness and method; it works out every step (fat edge, sear, flip, baste, oven, rest), counts each one down, pings your phone at each step, and optionally follows a meat probe so the steak comes off the heat at exactly the right temperature.

- **10 cuts** (Australian names, US names in the guide): scotch fillet, porterhouse/sirloin, eye fillet, rump, T-bone, tomahawk, rump cap/picanha, flank, skirt, hanger
- **6 donenesses**, from blue to well done, with target temperatures, carry-over, look and touch test
- **4 methods**: pan sear, BBQ/grill (with crosshatch turns), reverse sear and sous vide + sear
- **Flip once** or **flip often** (every 30–60 s)
- Thick steaks (over 40 mm) are automatically seared, then finished in the oven or on the cool side of the BBQ
- **Meat probe support**: moves on as soon as the probe hits the target, and waits if the time is up but the steak isn't there yet
- Phone notifications, events for automations (TTS, flashing lights), pause/resume, and it survives a Home Assistant restart mid-cook
- Celsius or Fahrenheit, following your Home Assistant settings
- Add several timers to cook steaks to different donenesses at the same time

Requires Home Assistant 2024.11 or newer.

## Install

**HACS:** HACS › ⋮ › Custom repositories › add this repo's URL as an *Integration* › install **Steak Timer** › restart Home Assistant.

**Manual:** copy `custom_components/steak_timer` into your `/config/custom_components/` folder and restart Home Assistant.

Then go to **Settings › Devices & services › Add integration › Steak Timer**, and give it a name.

### Options (⚙️ on the integration)

| Option | What it does |
|---|---|
| Send notifications to | A notify action such as `notify.mobile_app_your_phone`. On the companion app, notifications replace each other, use a "Steak Timer" channel on Android, and are time-sensitive on iOS. |
| Meat probe | Any temperature sensor (for example a Meater, Inkbird or ThermoPro probe). °C or °F both work. |

## Entities

Named for a timer called "Steak Timer":

| Entity | |
|---|---|
| `select.steak_timer_cut` / `_doneness` / `_method` / `_flip_style` | Your steak. Locked while cooking. |
| `number.steak_timer_thickness` | 10–80 mm, at the thickest point |
| `button.steak_timer_start` / `_next_step` / `_pause_or_resume` / `_stop` | Controls |
| `sensor.steak_timer_status` | ready · cooking · paused · resting · done |
| `sensor.steak_timer_current_step` | Step title; attributes hold the instruction, step number, next step and the full step list |
| `sensor.steak_timer_countdown` | `m:ss` for the current step (planned total before you start; `51 °C → 53 °C` while waiting on the probe) |
| `sensor.steak_timer_step_ends` / `_ready_at` | Timestamps for the step and the whole cook |
| `sensor.steak_timer_pull_temperature` | When to take it off the heat (or out of the oven, or the bath temperature) |
| `sensor.steak_timer_total_time` | Planned total in minutes |
| `sensor.steak_timer_cooking_guide` | One-line summary; the `markdown` attribute holds the full guide |

## Dashboard

Paste [`examples/dashboard_card.yaml`](examples/dashboard_card.yaml) into a manual card. You get a live step and countdown, Start / Next / Pause / Stop buttons, the steak settings, and the full cooking guide.

## Actions

| Action | Fields |
|---|---|
| `steak_timer.start` | Optional `cut`, `thickness`, `doneness`, `method`, `flip_style` (these also update the selects) |
| `steak_timer.next_step` | Skip ahead, e.g. you've already flipped |
| `steak_timer.pause_resume` | |
| `steak_timer.stop` | Stop and reset |

All of them take an optional `config_entry_id`, needed only if you have more than one timer.

## Events

Every event carries `message` (ready to read aloud), `name`, `entry_id`, `status`, `step`, `title`, `instruction`, `step_number`, `total_steps`, `duration`, `ends_at` and `probe_temperature`.

| Event | When |
|---|---|
| `steak_timer_step` | A step starts: steak in, flip, baste, into the oven, rest… |
| `steak_timer_probe_wait` | Time's up but the probe is below target |
| `steak_timer_finished` | Rest is over |
| `steak_timer_stopped` | You pressed Stop |

See [`examples/automations.yaml`](examples/automations.yaml) for announcing steps on a smart speaker, flashing a light, and starting a cook from an NFC tag.

## How the timing works

Times are a starting point, and a probe is always the final word.

- **Pan / grill:** time per side for a 25 mm steak in a smoking-hot pan (blue 1 min, rare 2½, medium rare 3½, medium 4½, medium well 5½, well done 7), scaled by `(thickness ÷ 25 mm)^1.3`, a cut factor (bone-in slower, skirt faster) and 10% longer on a grill. Flip-often cooks are ~10% shorter. Over 40 mm: 2½ min a side, then a 200 °C oven or the cool side of the BBQ.
- **Reverse sear:** 120 °C oven until the centre is 7 °C under your eating temperature, then a minute a side.
- **Sous vide:** bath at the eating temperature for at least `0.1 × mm²` minutes, then 45 s a side. Below 54 °C it warns you to keep the bath time under 2½ hours.
- **Resting:** about half the cooking time (3–10 min) for pan and grill, as carry-over adds 1–5 °C depending on thickness.

Steaks vary: heat, pan and starting temperature all change the result. Use the touch test or a probe until you've calibrated it to your kitchen.

## Tips

- The countdown sensor updates every second while cooking. To keep it out of your history database:
  ```yaml
  recorder:
    exclude:
      entity_globs:
        - sensor.steak_timer*_countdown
  ```
- If you change your options mid-cook, the timer reloads and carries on where it was.

## Development

The cooking model in `guide.py` has no Home Assistant imports:

```bash
pip install pytest
pytest tests/
```
