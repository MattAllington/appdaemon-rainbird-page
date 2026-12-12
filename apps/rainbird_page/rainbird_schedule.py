"""
Rain Bird schedule helpers, plus an optional AppDaemon app that publishes sensor.rainbird_schedule.

Home Assistant's Rain Bird calendar names events "PGM A", "PGM B"... and keeps the zone in the description
("Zone 3: 20 min") plus the repeat rule. This reads that calendar and works out the programs and the runs due
in the next 7 days, using your zone names. Read-only: nothing is controlled.

The helpers are used by rainbird_web.py. The RainbirdSchedule app at the bottom is optional: it reads the calendar every
10 minutes and publishes sensor.rainbird_schedule (state = next run, attributes `programs` and `text` as markdown)
for use on a normal Home Assistant dashboard.
"""
import datetime as dt
import json
import re
import urllib.request
from zoneinfo import ZoneInfo

try:
    import hassapi as hass
except ImportError:          # offline test
    hass = None

ZONE_LINE = re.compile(r"Zone\s+(\d+):\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*min)?", re.I)
DAYS = 7
WEEK = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
WEEKDAY = {d: n for d, n in zip(WEEK, ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])}


def event_zones(ev):
    """(zone, minutes) for each zone run in a calendar event, in order. Two shapes exist:
    - ESP-Me style: one event per program, the zones listed in the description ("Zone 3: 20 min").
    - ST8x style: one event per zone, titled "PGM A: Zone 2", empty description, length = end - start."""
    found = [(int(z), int(h or 0) * 60 + int(m or 0)) for z, h, m in ZONE_LINE.findall(ev.get("description") or "")]
    if found:
        return found
    m = re.search(r"Zone\s+(\d+)", ev.get("summary") or "", re.I)
    try:
        start = dt.datetime.fromisoformat(ev["start"]["dateTime"])
        end = dt.datetime.fromisoformat(ev["end"]["dateTime"])
    except (KeyError, ValueError):
        return []
    return [(int(m.group(1)), int((end - start).total_seconds() // 60))] if m else []


def program_name(ev):
    """'PGM A: Zone 2' or 'PGM A' -> 'A'."""
    return (ev.get("summary") or "").split(":")[0].replace("PGM ", "").strip()


def clock(t):
    return "%d:%02d %s" % ((t.hour % 12) or 12, t.minute, "am" if t.hour < 12 else "pm")


def length(minutes):
    h, m = divmod(int(minutes), 60)
    return ("%d h %02d min" % (h, m) if m else "%d h" % h) if h else "%d min" % m


def days_text(rrule, first_day):
    """The repeat rule in words, e.g. 'Tue, Thu, Sat' or 'Every 2 days (next 11 Dec)'."""
    if not rrule:
        return "Once, " + first_day.strftime("%a ") + str(first_day.day) + first_day.strftime(" %b")
    parts = dict(p.split("=", 1) for p in rrule.split(";") if "=" in p)
    freq, interval = parts.get("FREQ", ""), int(parts.get("INTERVAL", 1))
    if freq == "WEEKLY" and "BYDAY" in parts:
        days = [d for d in WEEK if d in parts["BYDAY"].split(",")]
        base = "Every day" if len(days) == 7 else ", ".join(WEEKDAY[d] for d in days)
        return base if interval == 1 else "%s, every %d weeks" % (base, interval)
    if freq == "DAILY":
        if interval == 1:
            return "Every day"
        return "Every %d days (next %d %s)" % (interval, first_day.day, first_day.strftime("%b"))
    return rrule


def program_rows(events, names, now, tz):
    """The programs themselves: one row per zone run in a program, with its days, start time and length."""
    now = now.astimezone(tz)
    rows = {}
    for ev in sorted((e for e in events if "dateTime" in e.get("start", {})), key=lambda e: e["start"]["dateTime"]):
        start = dt.datetime.fromisoformat(ev["start"]["dateTime"]).astimezone(tz)
        offset = 0
        for z, minutes in event_zones(ev):
            at = start + dt.timedelta(minutes=offset)
            key = (program_name(ev), z, at.hour, at.minute, ev.get("rrule") or "")
            upcoming = at + dt.timedelta(minutes=minutes) > now
            have = rows.get(key)
            # keep the first occurrence, but prefer the next one still to come (for "next <date>")
            if have is None or (upcoming and have[0] + dt.timedelta(minutes=minutes) <= now):
                rows[key] = (at, names.get(z, "Zone %d" % z), minutes, program_name(ev))
            offset += minutes
    out = []
    for key, (at, zone, minutes, prog) in sorted(rows.items(), key=lambda kv: (kv[1][3], kv[1][0].time())):
        out.append({"zone": zone, "days": days_text(key[4], at.date()), "start": clock(at),
                    "run": length(minutes), "program": prog})
    return out


def programs_text(rows):
    if not rows:
        return "No programs found."
    out = ["| Zone | Days | Start | Run | Program |", "|---|---|---|---|---|"]
    for r in rows:
        out.append("| %s | %s | %s | %s | %s |" % (r["zone"], r["days"], r["start"], r["run"], r["program"]))
    return "\n".join(out)


def runs_from_events(events, names, tz):
    """One entry per zone run: (start, zone name, minutes). A program with several zones runs them in turn."""
    runs = []
    for ev in events:
        if "dateTime" not in ev.get("start", {}):
            continue                # all-day entries
        start = dt.datetime.fromisoformat(ev["start"]["dateTime"]).astimezone(tz)
        offset = 0
        for z, minutes in event_zones(ev):
            runs.append((start + dt.timedelta(minutes=offset), names.get(z, "Zone %d" % z), minutes))
            offset += minutes
    return sorted(runs)


def schedule_days(runs, now, tz):
    """The runs due in the next 7 days, grouped by day."""
    now = now.astimezone(tz)
    today = now.date()
    by_day = {}
    for start, zone, minutes in runs:
        by_day.setdefault(start.date(), []).append((start, zone, minutes))
    out = []
    for i in range(DAYS):
        day = today + dt.timedelta(days=i)
        title = day.strftime("%a ") + str(day.day) + day.strftime(" %b")
        items = [{"time": clock(s), "zone": z, "len": length(m), "done": s + dt.timedelta(minutes=m) <= now}
                 for s, z, m in by_day.get(day, [])]
        out.append({"day": ("Today, " if i == 0 else "Tomorrow, " if i == 1 else "") + title, "items": items})
    return out


def schedule_text(days):
    lines = []
    for d in days:
        lines.append("**%s**" % d["day"])
        if not d["items"]:
            lines.append("- nothing")
        for it in d["items"]:
            lines.append("- %s%s · %s · %s%s" % ("~~" if it["done"] else "", it["time"], it["zone"], it["len"],
                                                 "~~ done" if it["done"] else ""))
        lines.append("")
    return "\n".join(lines).strip()


def next_run(runs, now, tz):
    for start, zone, minutes in runs:
        if start + dt.timedelta(minutes=minutes) > now:
            return "%s %s" % (zone, start.astimezone(tz).strftime("%a %H:%M"))
    return "none in the next %d days" % DAYS


def zone_names(states):
    out = {}
    for s in states:
        a = s.get("attributes", {})
        if s["entity_id"].startswith("switch.rain_bird") and "zone" in a:
            name = re.sub(r"^Rain Bird\s+", "", a.get("friendly_name", ""))
            out[int(a["zone"])] = re.sub(r"\s+Sprinkler$", "", name) or "Zone %s" % a["zone"]
    return out


def get(base, token, path):
    req = urllib.request.Request(base.rstrip("/") + path, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def read(base, token, calendar, now, tz):
    """Everything derived from the controller's calendar, as plain data."""
    start = now.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(dt.timezone.utc)
    end = start + dt.timedelta(days=DAYS)
    stamp = "%Y-%m-%dT%H:%M:%SZ"
    events = get(base, token, "/api/calendars/%s?start=%s&end=%s" % (
        calendar, start.strftime(stamp), end.strftime(stamp)))
    names = zone_names(get(base, token, "/api/states"))
    runs = runs_from_events(events, names, tz)
    return {"runs": runs, "days": schedule_days(runs, now, tz), "next": next_run(runs, now, tz),
            "programs": program_rows(events, names, now, tz)}


def overlay(out, data, now, tz):
    """Put what the calendar says into the page data. A calendar with nothing in it (some controllers expose
    none) leaves the typed-in static_programs alone and shows no 'coming up' list instead of seven empty days."""
    if data and data["programs"]:
        out["programs"] = data["programs"]
        out["programs_note"] = ""           # a note about typed-in programs no longer applies
    if data and data["runs"]:
        out["upcoming"] = schedule_days(data["runs"], now, tz)
    return out


def build(base, token, calendar, now, tz):
    d = read(base, token, calendar, now, tz)
    return d["runs"], schedule_text(d["days"]), d["next"], programs_text(d["programs"])


def plugin_settings(app):
    """Home Assistant address and token from AppDaemon's own HASS plugin (so no token is needed in apps.yaml)."""
    objs = app.AD.plugins.plugin_objs
    name = next((n for n in ("default", "HASS") if n in objs), next(iter(objs)))
    cfg = objs[name]["object"].config

    def field(key):                 # newer AppDaemon gives an object, older ones a dict
        return cfg.get(key) if isinstance(cfg, dict) else getattr(cfg, key, None)
    token = field("token")
    token = token.get_secret_value() if hasattr(token, "get_secret_value") else str(token)
    return (str(field("ha_url") or "http://supervisor/core")), token


def resolve_tz(app):
    """`timezone:` from apps.yaml, else AppDaemon's own timezone (a name in old versions, an object in new ones)."""
    tz = app.args.get("timezone") or app.get_timezone()
    return tz if isinstance(tz, dt.tzinfo) else ZoneInfo(str(tz))


class RainbirdSchedule(hass.Hass if hass else object):

    def initialize(self):
        a = self.args
        self.calendar = a.get("calendar", "calendar.rain_bird_controller")
        self.entity = a.get("status_entity", "sensor.rainbird_schedule")
        url, token = plugin_settings(self)
        self.base = a.get("ha_url", url)
        self.token = a.get("token") or token
        self.tz = resolve_tz(self)
        self.run_every(self.tick, "now+15", 600)

    def tick(self, kwargs):
        now = dt.datetime.now(dt.timezone.utc)
        try:
            runs, text, nxt, programs = build(self.base, self.token, self.calendar, now, self.tz)
        except Exception as e:
            self.log("schedule read failed: %r" % e, level="WARNING")
            return                  # keep the last values on the sensor
        self.set_state(self.entity, state=nxt, replace=True, attributes={
            "friendly_name": "Rain Bird schedule",
            "icon": "mdi:calendar-clock",
            "text": text,
            "programs": programs,
            "runs": len(runs),
            "updated": now.astimezone(self.tz).isoformat(timespec="seconds"),
        })
