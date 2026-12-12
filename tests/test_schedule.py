"""Offline tests for the schedule helpers: python -m unittest discover -s tests"""
import datetime as dt
import os
import sys
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "apps", "rainbird_page"))
import rainbird_schedule as s  # noqa: E402

TZ = ZoneInfo("Australia/Adelaide")


def event(summary, start, desc, rrule=None):
    return {"summary": summary, "start": {"dateTime": start}, "description": desc, "rrule": rrule}


class Schedule(unittest.TestCase):
    NAMES = {1: "Front Lawn", 2: "Back Lawn", 3: "Pots"}
    NOW = dt.datetime(2026, 12, 14, 0, 0, tzinfo=dt.timezone.utc)      # Mon 14 Dec 10:30 in Adelaide

    def setUp(self):
        self.events = [
            event("PGM A", "2026-12-14T06:00:00+10:30", "Zone 1: 20 min\nZone 2: 1 h 10 min", "FREQ=WEEKLY;BYDAY=MO,WE,FR"),
            event("PGM B", "2026-12-15T18:00:00+10:30", "Zone 3: 5 min", "FREQ=DAILY;INTERVAL=2"),
        ]

    def test_zones_run_in_turn(self):
        runs = s.runs_from_events(self.events, self.NAMES, TZ)
        self.assertEqual([(r[0].strftime("%H:%M"), r[1], r[2]) for r in runs],
                         [("06:00", "Front Lawn", 20), ("06:20", "Back Lawn", 70), ("18:00", "Pots", 5)])

    def test_programs_table(self):
        rows = s.program_rows(self.events, self.NAMES, self.NOW, TZ)
        by_zone = {r["zone"]: r for r in rows}
        self.assertEqual(by_zone["Front Lawn"]["days"], "Mon, Wed, Fri")
        self.assertEqual(by_zone["Back Lawn"]["start"], "6:20 am")
        self.assertEqual(by_zone["Back Lawn"]["run"], "1 h 10 min")
        self.assertTrue(by_zone["Pots"]["days"].startswith("Every 2 days"))

    def test_week_view(self):
        runs = s.runs_from_events(self.events, self.NAMES, TZ)
        days = s.schedule_days(runs, self.NOW, TZ)
        self.assertEqual(len(days), 7)
        self.assertTrue(days[0]["day"].startswith("Today, Mon 14 Dec"))
        self.assertTrue(days[0]["items"][0]["done"])               # 06:00 run is over by 10:30
        self.assertEqual(s.next_run(runs, self.NOW, TZ), "Pots Tue 18:00")

    def test_zone_names_from_states(self):
        states = [{"entity_id": "switch.rain_bird_sprinkler_2",
                   "attributes": {"zone": 2, "friendly_name": "Rain Bird Back Lawn Sprinkler"}},
                  {"entity_id": "switch.other", "attributes": {}}]
        self.assertEqual(s.zone_names(states), {2: "Back Lawn"})

    def test_empty_calendar_keeps_typed_in_programs(self):
        typed = [{"zone": "Back Lawn", "days": "Daily", "start": "4:00 am", "run": "60 min", "program": ""}]
        empty = {"runs": [], "programs": [], "days": [], "next": "none"}
        out = s.overlay({"programs": typed, "upcoming": []}, empty, self.NOW, TZ)
        self.assertEqual(out["programs"], typed)
        self.assertEqual(out["upcoming"], [])
        out = s.overlay({"programs": typed, "upcoming": []}, None, self.NOW, TZ)      # calendar read failed
        self.assertEqual(out["programs"], typed)

    def test_calendar_programs_replace_typed_ones(self):
        runs = s.runs_from_events(self.events, self.NAMES, TZ)
        data = {"runs": runs, "programs": s.program_rows(self.events, self.NAMES, self.NOW, TZ)}
        out = s.overlay({"programs": [], "upcoming": []}, data, self.NOW, TZ)
        self.assertEqual(len(out["programs"]), 3)
        self.assertEqual(len(out["upcoming"]), 7)


if __name__ == "__main__":
    unittest.main()
