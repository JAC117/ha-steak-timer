# 🥩 Steak Timer for Home Assistant

> [!IMPORTANT]
> **Moved:** This add-on has moved to [JAC117/ha-addons](https://github.com/JAC117/ha-addons) (`steak_timer/`). Add `https://github.com/JAC117/ha-addons` to Home Assistant to get updates.

A Home Assistant app (formerly called an add-on) with its own page in your sidebar. Pick your steak and it tells you exactly what to do and when: fat edge, sear, flip, baste, oven, rest. It counts down each step with a banner, a beep and a vibration, keeps your screen on while you cook, and can follow a meat probe.

| Setting up | Cooking |
|---|---|
| <img src="images/setup.png" width="300" alt="Setup screen: cut, thickness and doneness, with a drawing of the steak"> | <img src="images/cooking.png" width="300" alt="Cooking screen: big countdown, instruction, probe reading and controls"> |

<img src="images/tablet.png" width="640" alt="Tablet layout: countdown on the left, steps on the right">

- **10 cuts** (scotch fillet, porterhouse/sirloin, eye fillet, rump, T-bone, tomahawk, rump cap/picanha, flank, skirt, hanger), **6 donenesses** from blue to well done, and **4 methods**: pan sear, BBQ, reverse sear, sous vide.
- A drawing of your steak shows the doneness inside, with fat cap and bone, and fills in as it cooks.
- A full guide for each cook: prep, steps, target temperatures, carry-over, look and touch test, and notes on the cut.
- **Meat probe:** moves on as soon as the steak hits its target, and waits if time runs out first.
- **Phone notifications** and **spoken steps** on a smart speaker, plus events for your own automations.
- The timer runs in the app, so it keeps going if you close the page, switch devices or restart Home Assistant.
- Works on the Home Assistant phone app, and as a wall-tablet display.

Requires Home Assistant OS on a 64-bit system (aarch64 or amd64). Apps aren't available on Container installs.

## Install

**From this repository** (the repository must be public):

1. In Home Assistant go to **Settings › Apps › App store**, open the **⋮** menu, choose **Repositories** and add `https://github.com/JAC117/ha-steak-timer`.
2. Find **Steak Timer**, select **Install**, then **Start**.
3. Turn on **Show in sidebar**, and set up notifications, a probe or a speaker on the **Configuration** tab if you want them.

**As a local app** (no publishing needed): copy the `steak_timer` folder into the `addons` folder on your Home Assistant (using the Samba share, SSH or the Studio Code Server app). Then open the App store's **⋮** menu, choose **Check for updates**, and Steak Timer appears under **Local apps**.

Full instructions are in [`steak_timer/DOCS.md`](steak_timer/DOCS.md), which Home Assistant also shows on the app's Documentation tab.

## How it's built

- `steak_timer/app/guide.py`: the cooking model (cuts, doneness, timings, step plans)
- `steak_timer/app/engine.py`: the timer (steps, pause, probe, saving state, restart recovery)
- `steak_timer/app/server.py`: the web page and its JSON API, served through Home Assistant ingress
- `steak_timer/app/ha.py`: notifications, spoken steps, events and probe readings via the Home Assistant API
- `steak_timer/app/web/index.html`: the page

Python standard library only, with no dependencies to install.

## Development

```bash
# Run it locally (no Home Assistant needed), then open http://localhost:8099
STEAK_TIMER_DATA=/tmp/steak STEAK_TIMER_PORT=8099 python3 steak_timer/app/server.py

# Tests: the cooking model, the timer and the web API
pip install pytest
pytest tests/
```
