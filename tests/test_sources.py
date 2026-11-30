import copy
import json
import unittest
from datetime import datetime, timedelta, timezone

from _pkg import ROOT, layout, sources

T = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


def getter(states):
    def get(e):
        v = states.get(e)
        if v is None:
            return None
        if isinstance(v, sources.StateInfo):
            return v
        return sources.StateInfo(str(v), {}, T)
    return get


class GatherTest(unittest.TestCase):
    def setUp(self):
        self.L = layout.example()
        self.S = self.L["sources"]

    def test_example_layout_is_valid_and_files_match(self):
        layout.validate(self.L)
        a = (ROOT / "examples" / "kitchen-nyc.layout.json").read_text()
        b = (ROOT / "custom_components" / "civic_display" / "examples" / "kitchen-nyc.layout.json").read_text()
        self.assertEqual(a, b, "examples/ and the bundled copy must stay identical")
        self.assertTrue(all(e.split(".", 1)[1].startswith("example_") for e in sources.watched_entities(self.S)))

    def test_watched_entities(self):
        w = sources.watched_entities(self.S)
        self.assertIn("weather.example_home", w)
        self.assertIn("sensor.example_line_2_notices", w)
        self.assertIn("sensor.example_stop_third_arrival", w)
        self.assertIn("sensor.example_schools_tomorrow", w)
        self.assertEqual(len(w), 1 + 6 + 3 + 6)

    def test_transit_rows(self):
        st = {"sensor.example_line_1_alert": "Trains are delayed", "sensor.example_line_1_alert_type": "Delays · Planned - Reroute",
              "sensor.example_line_1_notices": "none", "sensor.example_line_2_alert": "Good service",
              "sensor.example_line_2_alert_type": "none", "sensor.example_line_2_notices": "Sunday Schedule"}
        rows = sources.gather(self.S, getter(st))["transit"].data
        self.assertEqual([r.status for r in rows], ["disrupted", "good"])
        self.assertEqual(rows[0].kind, ["Delays", "Planned - Reroute"])
        self.assertEqual(rows[0].detail, "Trains are delayed")
        self.assertEqual(rows[1].notices, ["Sunday Schedule"])
        st["sensor.example_line_2_alert"] = "unavailable"
        res = sources.gather(self.S, getter(st))["transit"]
        self.assertEqual(res.data[1].status, "unknown")

    def test_weather_from_weather_entity(self):
        st = {"weather.example_home": sources.StateInfo("partlycloudy", {"temperature": 41.4, "temperature_unit": "°F"}, T)}
        fc = {"hourly": [{"datetime": (T + timedelta(hours=h)).isoformat(), "precipitation": 0.5 if h == 3 else 0}
                         for h in range(20)],
              "daily": [{"temperature": 50.2, "templow": 38}]}
        w = sources.gather(self.S, getter(st), fc)["weather"].data
        self.assertEqual((w.high, w.low, w.condition, w.now, w.unit), ("50", "38", "partlycloudy", "41", "°F"))
        self.assertEqual(len(w.hourly), 20)
        bad = sources.gather(self.S, getter(st), {"hourly": None})["weather"]
        self.assertFalse(bad.ok)
        self.assertEqual(bad.data.high, "?")

    def test_weather_from_mapped_sensors(self):
        src = {"weather": {"kind": "weather", "high": "sensor.example_high", "low": "sensor.example_low",
                           "condition": "sensor.example_condition", "now": "sensor.example_now"}}
        st = {"sensor.example_high": "50", "sensor.example_low": "unknown", "sensor.example_condition": "rainy",
              "sensor.example_now": "44"}
        w = sources.gather(src, getter(st))["weather"].data
        self.assertEqual((w.high, w.low, w.condition, w.now), ("50", "?", "rainy", "44"))

    def test_headway_and_grid(self):
        st = {"sensor.example_stop_next_arrival": (T + timedelta(minutes=2)).isoformat(),
              "sensor.example_stop_second_arrival": "unknown",
              "sensor.example_stop_third_arrival": (T + timedelta(minutes=20)).isoformat(),
              "sensor.example_parking": "In Effect"}
        out = sources.gather(self.S, getter(st))
        self.assertEqual(len(out["headway"].data.arrivals), 2)
        cells = out["status_grid"].data
        self.assertEqual((cells[0].today, cells[0].tomorrow, cells[1].today), ("In Effect", "?", "?"))
        self.assertFalse(out["status_grid"].ok)
        self.assertIn("sensor.example_trash", out["status_grid"].note)

    def test_oldest_update(self):
        old = T - timedelta(hours=3)
        st = {"sensor.example_parking": sources.StateInfo("In Effect", {}, old), "sensor.example_trash": "Delayed"}
        out = sources.gather(self.S, getter(st))
        self.assertEqual(sources.oldest_update(out), old)

    def test_sample_has_no_real_places(self):
        text = json.dumps([str(v.data) for v in sources.sample(1).values()])
        self.assertIn("Line A", text)


class ValidateTest(unittest.TestCase):
    def setUp(self):
        self.L = layout.example()

    def bad(self, change):
        L = copy.deepcopy(self.L)
        change(L)
        with self.assertRaises(layout.LayoutError):
            layout.validate(L)

    def test_refusals(self):
        self.bad(lambda L: L["sources"]["status_grid"].update(kind="weather"))       # kind guard
        self.bad(lambda L: L["sources"].update(trains=L["sources"].pop("transit")))  # unknown slot
        self.bad(lambda L: L["sources"]["weather"].update(entity="sensor.not_weather"))
        self.bad(lambda L: L["sources"]["weather"].update(method="adapter"))
        self.bad(lambda L: L["sources"]["transit"]["rows"][0].update(detail="Not an id"))
        self.bad(lambda L: L["sources"]["headway"].update(arrivals=["sensor.example_one"]))
        self.bad(lambda L: L["texts"].pop("date"))
        self.bad(lambda L: L["texts"]["date"].update(style="heavy"))
        self.bad(lambda L: L["texts"]["date"].update(grey=300))
        self.bad(lambda L: L["boxes"].pop("311"))
        self.bad(lambda L: L.update(font="helvetica"))
        self.bad(lambda L: L["clock"].update(show="sometimes"))
        self.bad(lambda L: L["clock"].update(format="ha"))

    def test_parse(self):
        with self.assertRaises(layout.LayoutError):
            layout.parse("{not json")
        self.assertEqual(layout.parse(json.dumps(self.L)), self.L)

    def test_v1_layout_without_sources_is_accepted(self):
        L = copy.deepcopy(self.L)
        del L["sources"], L["clock"]
        layout.validate(L)


if __name__ == "__main__":
    unittest.main()
