# Rain Bird Page

A simple web page for your Rain Bird sprinklers, built as an [AppDaemon](https://appdaemon.readthedocs.io/) app for Home Assistant's
[Rain Bird integration](https://www.home-assistant.io/integrations/rainbird/).

- **Water now**: start any zone for 5, 10, 20, 30 or 60 minutes.
- **STOP ALL WATERING** button.
- Shows what is running, the rain delay and the rain sensor.
- Shows your programs and what is due in the next 7 days, with your real zone names.
- Works on a phone, tablet or kiosk with **no Home Assistant login**, so family and guests can use it.

> ## Read this first: there is no password
> Anyone who can reach the page can start and stop your sprinklers. It is meant for **your home network only**.
> **Never forward port 5050 on your router** and do not put it on the internet. If you need access away from home, use a VPN
> such as Tailscale or WireGuard.
>
> Built-in guards: only your Rain Bird zones, 1 to 60 minutes per run, and a request must carry a custom header and come from
> the same address, so another website open on your phone can't trigger it. Your Home Assistant token stays inside AppDaemon.

## Requirements

- Home Assistant with the **Rain Bird integration** set up (zone switches such as `switch.rain_bird_sprinkler_1`).
- **AppDaemon** (the Home Assistant add-on, or your own install) with its HTTP server on, which is the default on port 5050.

## Install

### With HACS
1. HACS → ⋮ → **Custom repositories** → add this repository's URL, category **AppDaemon**.
2. Install **Rain Bird Page** and restart AppDaemon.

### By hand
Copy the `apps/rainbird_page` folder into AppDaemon's `apps` folder.

### Then, either way
Add this to AppDaemon's `apps.yaml`:

```yaml
rainbird_web:
  module: rainbird_web
  class: RainbirdWeb
```

Restart AppDaemon and open `http://<your AppDaemon host>:5050/local/rainbird.html`.
Add it to your phone's Home Screen for an app-like icon.

The zones are found automatically. See [`rainbird_page.yaml.example`](apps/rainbird_page/rainbird_page.yaml.example) for every option
(rename or hide zones, change the page title, point at different entities, set the timezone).

On start-up the app copies `rainbird.html` into AppDaemon's `www` folder, which AppDaemon serves as `/local/`. If it can't, the log says
so and you copy `apps/rainbird_page/rainbird.html` into `<appdaemon config>/www/` yourself.

## Programs and schedule

The schedule comes from the Rain Bird integration's calendar entity (`calendar.rain_bird_controller`). Not every controller exposes its programs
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

Based on a page the author runs at home on two Rain Bird controllers (Home Assistant OS, AppDaemon add-on). This single-site release is new and
has been tested offline only (schedule maths and the page against a mock controller), so please open an issue if something does not work on your setup.

## Licence

MIT. Not affiliated with Rain Bird.
