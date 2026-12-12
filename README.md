# Rain Bird Page

> **There is a newer, simpler version.** [Rain Bird Page as a Home Assistant integration](https://github.com/MattAllington/ha-rainbird-page) installs from the Marketplace, needs no AppDaemon, and does the same thing. Use that one unless you specifically want an AppDaemon app (for example to keep the page on its own port).

**One simple page to water your garden from any phone, tablet or wall screen at home, with no app, no login and no digging through Home Assistant.**

## The problem

The Rain Bird app is very slow to open. Every time you open it, it first downloads and syncs the current settings to your device. That can take 90 seconds, and sometimes it fails.

**This page is instant to load.** The only thing you can't do is make changes to the programs. For that, use the Rain Bird app as usual.

## Why you'd want it

- **Anyone in the house can use it.** Partners, kids, house-sitters and guests don't need a Home Assistant account. Open the page, tap a zone, tap a time.
- **Water the garden in two taps.** Pots looking dry? Tap the zone, tap 10 min. No waiting for the next program and no opening the Rain Bird app and signing in.
- **A big red STOP button.** Sprinkler on the neighbour's car or the path? One tap stops all watering.
- **See what's happening at a glance.** What's running now, whether a rain delay is set, whether the rain sensor is wet.
- **See the plan in plain English.** Your programs and the next 7 days of watering, listed by zone name ("Back Lawn, Tue 6:00 am, 20 min") instead of "PGM A".
- **Works on anything with a browser.** Put it on the fridge tablet, a phone Home Screen, or a hallway screen.
- **Safe for your setup.** It talks to Home Assistant for you, so your Home Assistant password and token never reach the phone, and it only lets people water your sprinkler zones, for 1 to 60 minutes at a time.

## What it does

| On the page | What it does |
|---|---|
| **Water now** | One card per zone with 5, 10, 20, 30 and 60 minute buttons. Asks "are you sure?" before it starts. |
| **STOP ALL WATERING** | Stops everything that is running. |
| **Status banner** | "Watering now: Back Lawn", "Nothing watering", rain delay days, rain sensor wet. Refreshes every 10 seconds. |
| **Schedule** | Your controller's programs: zone, days, start time, run length. |
| **Coming up** | What is due each day for the next week, with finished runs crossed off. |

It never changes your programs. Do that in the Rain Bird app as usual.

> ## Read this first: there is no password
> Anyone who can reach the page can start and stop your sprinklers. It is meant for **your home network only**.
> **Never forward port 5050 on your router** and do not put it on the internet. If you want it away from home, use a VPN
> such as Tailscale or WireGuard.

## What you need

- Home Assistant with the **Rain Bird integration** already set up (you can already see switches like `switch.rain_bird_sprinkler_1`).
- The **AppDaemon** app (free, official; called an add-on in older versions of Home Assistant). Step 1 below shows how to install it if you don't have it. Apps need Home Assistant OS.

## How to install it

### Step 1. Install AppDaemon (skip if you already have it)
1. In Home Assistant go to **Settings → Apps → Install app** and search for **AppDaemon**.
2. Click **Install**, then **Start**. Turn on **Start on boot** and **Watchdog**.
3. Open the AppDaemon app's **Configuration** tab and check that **port 5050** is set under **Network** (type 5050 in the box if it is empty), then save and restart the app.

### Step 2. Copy the app into AppDaemon
1. Download this repository (green **Code** button → **Download ZIP**) and unzip it.
2. Get at AppDaemon's folder. The easiest ways are the **Samba share** or **File editor** apps. The folder is called `addon_configs`, then `a0d7b954_appdaemon`, then `apps`.
3. Copy the whole **`rainbird_page`** folder (from this repository's `apps` folder) into that `apps` folder. You should end up with `.../apps/rainbird_page/rainbird_web.py`.

### Step 3. Tell AppDaemon to run it
1. In the same `apps` folder, open **`apps.yaml`** (create it if it isn't there).
2. Add these lines at the bottom and save:

```yaml
rainbird_web:
  module: rainbird_web
  class: RainbirdWeb
```

3. Restart the AppDaemon app. Open its **Log** tab. You should see **"Rain Bird page ready"** and the number of zones it found.

### Step 4. Open the page
Go to `http://<your Home Assistant address>:5050/local/rainbird.html` on any device on your home network, for example `http://homeassistant.local:5050/local/rainbird.html`.

Bookmark it, or on an iPhone or iPad tap **Share → Add to Home Screen**, on Android **⋮ → Add to Home screen**.

### If something isn't right
| What you see | What to do |
|---|---|
| Page not found | Wait a minute after restarting. Check the AppDaemon log for "Rain Bird page ready". If it says it could not copy `rainbird.html`, copy `rainbird.html` from the `rainbird_page` folder into `addon_configs/a0d7b954_appdaemon/www/` yourself. |
| "No Rain Bird zones found" in the log | List your zones by hand, see the options below. |
| "Not available" under Coming up | Your controller doesn't share its programs with Home Assistant. Type them in, see below. |
| "Cannot reach the Rain Bird page service" | AppDaemon is stopped or restarting. Wait and try again. |
| Watering won't start | The controller is busy. Wait a few seconds and tap again. |

### Optional settings
Everything has a sensible default. To change things, add lines under `rainbird_web:` in `apps.yaml`. Every option is in [`rainbird_page.yaml.example`](apps/rainbird_page/rainbird_page.yaml.example): rename or hide zones, change the page title, point at different entities, set the timezone, or type in programs by hand.

### Not in the Marketplace
Home Assistant's Marketplace (Settings → Marketplace) installs integrations, dashboard content, themes and templates. It does not install apps, and this is an AppDaemon app, so install it by hand as above.

## Programs and schedule

The schedule comes from the Rain Bird integration's calendar entity (`calendar.rain_bird_controller`). It understands both ways controllers report
programs (ESP-Me style, and ST8x style with one entry per zone), as long as your Home Assistant is recent enough to have pyrainbird 6.9 or newer. Some controllers still don't expose their programs
there. If yours doesn't, the page says so and you can type your programs into `apps.yaml` (`static_programs`, see the example file).
The page never changes your programs. Do that in the Rain Bird app.

## Optional: a schedule sensor for a normal dashboard

Add the `rainbird_schedule` app (see the example file) and it publishes `sensor.rainbird_schedule`: the state is the next run
(for example `Back Lawn Thu 06:00`) and the attributes `programs` and `text` hold markdown tables you can show in a Markdown card.

## Things to know

- Starting a zone **cuts short whatever is already watering** (the controller only runs one zone at a time).
- **STOP** stops all watering. That is how the Rain Bird integration's turn-off works.
- If the controller is busy it may refuse a request. The page shows the message, so try again.
- The page refreshes every 10 seconds while it is open.

## Development

```
python -m unittest discover -s tests      # schedule maths, no Home Assistant needed
python tests/mock_server.py               # the page with a fake controller, http://localhost:8805/local/rainbird.html
```

## Status

Based on a page the author runs at home on two Rain Bird controllers (Home Assistant OS, AppDaemon app). This single-site release was run on
AppDaemon 4.5 against a real controller: zones found automatically, programs read from the calendar (checked on an ESP-Me and an ST8x-WiFi2), page served, and the safety checks
refuse bad requests. Starting and stopping a zone from this version has not been tried yet. Please open an issue if something does not work on your setup.

## Licence

MIT. Not affiliated with Rain Bird.
