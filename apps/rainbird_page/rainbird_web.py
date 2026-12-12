"""
Rain Bird page: start and stop your sprinklers from any phone or tablet on your home network, with no
Home Assistant login. An AppDaemon app for the Home Assistant Rain Bird integration.

AppDaemon serves the page at  http://<appdaemon host>:5050/local/rainbird.html  and these endpoints:
  GET  /api/appdaemon/rainbird_status   zones on/off, rain delay, rain sensor, programs, runs due this week
  POST /api/appdaemon/rainbird_water    {"zone": <index>, "minutes": 1-60}   start one zone (cuts short whatever runs)
  POST /api/appdaemon/rainbird_stop     stop all watering (the integration's turn_off stops everything)

There is NO PASSWORD. Anyone who can reach port 5050 can use it, so never forward that port on your router.
Guards: only the zones the app knows about, 1-60 minutes, POSTs need the X-Rainbird-Page header and, if the browser
sends an Origin, it must be this same address (stops other websites poking it from a phone browser).
The Home Assistant token never leaves this app.
"""
import asyncio
import datetime as dt
import json
import os
import shutil
import time
import urllib.request
from zoneinfo import ZoneInfo

try:
    import hassapi as hass
except ImportError:          # offline test
    hass = None

import rainbird_schedule as sched

CACHE_SECONDS = 120
PAGE = "rainbird.html"


class RainbirdWeb(hass.Hass if hass else object):

    def initialize(self):
        a = self.args
        url, token = sched.plugin_settings(self)
        self.base = a.get("ha_url", url)
        self.token = a.get("token") or token
        self.tz = ZoneInfo(a.get("timezone") or self.get_timezone())
        self.title = a.get("title", "Rain Bird")
        self.calendar = a.get("calendar", "calendar.rain_bird_controller")
        self.static_programs = [dict(zip(("zone", "days", "start", "run", "program"), row))
                                for row in a.get("static_programs", [])]
        self.programs_note = a.get("programs_note", "")
        self.rain_delay = a.get("rain_delay_entity", "number.rain_bird_controller_rain_delay")
        self.rain_sensor = a.get("rain_sensor_entity", "binary_sensor.rain_bird_controller_rainsensor")
        self.zones = [(z["entity"], z["name"]) for z in a["zones"]] if a.get("zones") else self._find_zones()
        if not self.zones:
            self.error("No Rain Bird zones found. List them under `zones:` in apps.yaml.")
            return
        self.cache = (0, None)
        self._install_page()
        self.register_endpoint(self.status_cb, "rainbird_status")
        self.register_endpoint(self.water_cb, "rainbird_water")
        self.register_endpoint(self.stop_cb, "rainbird_stop")
        self.log("Rain Bird page ready: /local/%s, %d zones" % (PAGE, len(self.zones)))

    # ---- setup ----
    def _find_zones(self):
        """Every switch the Rain Bird integration made for a zone, in zone order, named as in the Rain Bird app."""
        try:
            states = self._call("/api/states")
        except Exception as e:
            self.log("could not list zones: %r" % e, level="WARNING")
            return []
        names = sched.zone_names(states)
        found = [(int(s["attributes"]["zone"]), s["entity_id"]) for s in states
                 if s["entity_id"].startswith("switch.rain_bird") and "zone" in s.get("attributes", {})]
        return [(entity, names.get(zone, "Zone %d" % zone)) for zone, entity in sorted(found)]

    def _install_page(self):
        """Copy the page to AppDaemon's www folder (served as /local/) so no manual copying is needed."""
        src = os.path.join(os.path.dirname(os.path.abspath(__file__)), PAGE)
        try:
            config_dir = getattr(self, "config_dir", None) or self.AD.config_dir
            dest = os.path.join(config_dir, "www")
            os.makedirs(dest, exist_ok=True)
            shutil.copyfile(src, os.path.join(dest, PAGE))
        except Exception as e:
            self.log("could not copy %s to the www folder (%r). Copy it there by hand." % (PAGE, e), level="WARNING")

    # ---- talking to Home Assistant (blocking, run in a thread) ----
    def _call(self, path, data=None):
        req = urllib.request.Request(
            self.base.rstrip("/") + path,
            headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json"},
            data=None if data is None else json.dumps(data).encode())
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read()
        return json.loads(body) if body else None

    def _status(self):
        states = {s["entity_id"]: s for s in self._call("/api/states")}
        zones = [{"name": n, "on": states.get(e, {}).get("state") == "on",
                  "known": e in states and states[e]["state"] in ("on", "off")} for e, n in self.zones]

        def num(entity):
            try:
                return int(float(states[entity]["state"]))
            except (KeyError, ValueError):
                return None
        out = {"title": self.title, "zones": zones, "rain_delay": num(self.rain_delay),
               "raining": states.get(self.rain_sensor, {}).get("state") == "on",
               "programs": self.static_programs, "programs_note": self.programs_note, "upcoming": [],
               "updated": dt.datetime.now(self.tz).strftime("%H:%M:%S")}
        if self.calendar:
            now = dt.datetime.now(dt.timezone.utc)
            if time.time() - self.cache[0] > CACHE_SECONDS:
                try:
                    data = sched.read(self.base, self.token, self.calendar, now, self.tz)
                except Exception as e:
                    self.log("schedule read failed: %r" % e, level="WARNING")
                    data = None
                self.cache = (time.time(), data)      # a failure is remembered too, so we do not retry every poll
            if self.cache[1]:
                out["programs"] = self.cache[1]["programs"]
                out["upcoming"] = sched.schedule_days(self.cache[1]["runs"], now, self.tz)
        return out

    # ---- guards ----
    def _refuse(self, request):
        if request.headers.get("X-Rainbird-Page") != "1":
            return "missing header"
        origin = request.headers.get("Origin")
        if origin and origin.split("://", 1)[-1] != request.headers.get("Host"):
            return "wrong origin"
        return None

    async def _run(self, fn, *args):
        return await asyncio.get_running_loop().run_in_executor(None, fn, *args)

    # ---- endpoints ----
    async def status_cb(self, data, kwargs):
        try:
            return await self._run(self._status), 200
        except Exception as e:
            self.log("status failed: %r" % e, level="WARNING")
            return {"error": "could not read Home Assistant"}, 502

    # AppDaemon passes the parsed JSON body first and the aiohttp request in kwargs["request"].
    async def water_cb(self, data, kwargs):
        bad = self._refuse(kwargs["request"])
        if bad:
            return {"ok": False, "error": bad}, 403
        try:
            zone, minutes = int(data["zone"]), int(data["minutes"])
            if not (0 <= zone < len(self.zones) and 1 <= minutes <= 60):
                raise ValueError("out of range")
        except Exception:
            return {"ok": False, "error": "bad request"}, 400
        entity, name = self.zones[zone]
        try:
            await self._run(self._call, "/api/services/rainbird/start_irrigation",
                            {"entity_id": entity, "duration": minutes})
        except Exception as e:
            self.log("start %s failed: %r" % (name, e), level="WARNING")
            return {"ok": False, "error": "controller did not accept it (busy?). Try again."}, 502
        self.log("web page: %s for %d min" % (name, minutes))
        return {"ok": True}, 200

    async def stop_cb(self, data, kwargs):
        bad = self._refuse(kwargs["request"])
        if bad:
            return {"ok": False, "error": bad}, 403
        try:
            # The integration's turn_off calls stop_irrigation(), which stops ALL watering, whichever zone is named.
            await self._run(self._call, "/api/services/switch/turn_off", {"entity_id": self.zones[0][0]})
        except Exception as e:
            self.log("stop failed: %r" % e, level="WARNING")
            return {"ok": False, "error": "controller did not accept it (busy?). Try again."}, 502
        self.log("web page: STOP ALL")
        return {"ok": True}, 200
