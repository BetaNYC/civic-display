import copy
import io
import os
import runpy
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from PIL import Image, ImageChops

from _pkg import layout, renderer, sources

NOON = datetime(2026, 9, 30, 12, 59)
LEGACY = Path(os.environ.get("CIVIC_LEGACY_RENDERER", "~/Code/x4-display")).expanduser()


def png(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.L = layout.example()

    def render(self, data=None, now=NOON, **opts):
        data = {**sources.sample(1), "battery": 87} if data is None else data
        return renderer.render(self.L, data, now, opts)

    def test_default_is_x4_png_4_greys(self):
        for n in (1, 2):
            b, boxes = renderer.render(self.L, {**sources.sample(n), "battery": 15}, NOON, {})
            im = png(b)
            self.assertEqual((im.format, im.mode, im.size), ("PNG", "L", (480, 800)))
            self.assertLessEqual({v for _, v in im.getcolors()}, {0, 85, 170, 255})
            self.assertLess(len(b), 40_000)
            for item in ("date", "status", "box:trains", "train_detail", "parking", "headway"):
                self.assertIn(item, boxes)

    def test_greys_and_formats(self):
        two = png(self.render(greys="2")[0])
        self.assertLessEqual({v for _, v in two.getcolors()}, {0, 255})
        plain4 = png(self.render(greys="4", crisp=False)[0])
        self.assertLessEqual({v for _, v in plain4.getcolors()}, {0, 85, 170, 255})
        full = png(self.render(greys="full")[0])
        self.assertGreater(len(full.getcolors(256)), 4)
        jpg = png(self.render(format="jpeg", jpeg_quality=30)[0])
        self.assertEqual((jpg.format, jpg.mode, jpg.size), ("JPEG", "L", (480, 800)))
        self.assertEqual(renderer.content_type({"format": "jpeg"}), "image/jpeg")
        self.assertEqual(renderer.content_type({}), "image/png")

    def test_rotation(self):
        self.assertEqual(png(self.render(rotate="none")[0]).size, (800, 480))
        cw, ccw = png(self.render(rotate="cw")[0]), png(self.render(rotate="ccw")[0])
        self.assertEqual(ccw.size, (480, 800))
        self.assertIsNone(ImageChops.difference(cw.transpose(Image.Transpose.ROTATE_180), ccw).getbbox())

    def test_too_big_and_blank_are_refused(self):
        with self.assertRaises(ValueError):
            self.render(width=1100, height=480)
        with self.assertRaises(renderer.BlankPicture):
            renderer.encode(Image.new("L", (800, 480), 255), {})

    def test_missing_data_still_draws(self):
        b, boxes = self.render(data={})
        self.assertEqual(png(b).size, (480, 800))
        self.assertIn("high", boxes)
        self.assertNotIn("train_letter", boxes)

    def test_clock_options(self):
        def status(clock, data=None, now=NOON):
            L = copy.deepcopy(self.L)
            L["clock"] = clock
            img, boxes = renderer.draw(L, data or {"battery": 87}, now)
            return boxes.get("status")
        always = status({"show": "always"})
        never = status({"show": "never"})
        self.assertLess(never[2] - never[0], always[2] - always[0])     # only the battery is left
        self.assertIsNone(status({"show": "never"}, data={"battery": None}))
        h24 = status({"show": "always", "format": "24h"})
        self.assertLess(h24[2] - h24[0], always[2] - always[0])          # "12:59" is shorter than "12:59 PM"
        now = datetime(2026, 9, 30, 12, 59, tzinfo=timezone.utc)
        fresh = {"weather": sources.SourceResult(None, updated=now - timedelta(minutes=5)), "battery": 87}
        old = {"weather": sources.SourceResult(None, updated=now - timedelta(minutes=50)), "battery": 87}
        self.assertEqual(status({"show": "when_stale", "stale_after_min": 15}, fresh, now), never)
        stale = status({"show": "when_stale", "stale_after_min": 15}, old, now)
        self.assertGreater(stale[2] - stale[0], never[2] - never[0])   # the clock shows when data is old

    def test_text_helpers(self):
        self.assertEqual(renderer.clock_text(datetime(2026, 1, 1, 7, 5)), "7:05 AM")
        self.assertEqual(renderer.clock_text(datetime(2026, 1, 1, 0, 0)), "12:00 AM")
        self.assertEqual(renderer.clock_text(datetime(2026, 1, 1, 7, 5), "24h"), "07:05")
        self.assertEqual(renderer.date_text(datetime(2026, 9, 3)), "Thursday, September 3")
        self.assertEqual(renderer.pretty_types("Planned - Part Suspended · Sunday Schedule", 200),
                         "Planned: part suspended · Sunday schedule")
        w = sources.sample(1)["weather"].data
        self.assertEqual(renderer.rain_line(w, NOON), "Rain 10 AM to 12 PM")
        w.hourly = []
        self.assertEqual(renderer.rain_line(w, NOON), "No rain expected")
        w.hourly = None
        self.assertEqual(renderer.rain_line(w, NOON), "Rain: ?")
        self.assertEqual(renderer.biggest_gap(sources.sample(1)["headway"].data), 25)


@unittest.skipUnless((LEGACY / "render" / "kitchen.py").exists(), "x4-display (today's renderer) not on this machine")
class LegacyParityTest(unittest.TestCase):
    """Same states, same time: the new renderer must make the same picture as x4-display's render/kitchen.py
    run with FORMAT=png GREYS=4 CRISP=1 (today's launchd options). Nothing private is in this file: entity
    names and line labels come from the legacy script at run time."""

    TYPES = "Planned - Stops Skipped · Delays"
    DETAIL = "Trains run every 20 minutes while crews repair the signals near the end of the line. Allow extra time."

    def run_legacy(self, battery, second_good_notices):
        calls = []

        def state(e):
            calls.append(e)
            base = e[len("sensor."):]
            if base == "x4_kitchen_battery":
                return str(battery)
            if base.startswith("weather_today_high"):
                return "50"
            if base.startswith("weather_today_low"):
                return "38"
            if base == "weather_condition":
                return "partlycloudy"
            if base == "outside_temperature":
                return "41"
            if "_train_" in base:
                first = [c for c in calls if c.endswith("_train_alert")][0] == f"sensor.{base.split('_train_')[0]}_train_alert"
                kind = base.split("_train_")[1]
                if first:
                    return {"alert": self.DETAIL, "alert_type": self.TYPES, "notices": "none"}[kind]
                return {"alert": "Good service", "alert_type": "none", "notices": second_good_notices}[kind]
            if base.startswith("nyc_311_"):
                return {"parking": "In Effect", "parking_tomorrow": "Not In Effect", "collections": "Delayed",
                        "collections_tomorrow": "Delayed", "schools": "Not In Session",
                        "schools_tomorrow": "Open"}[base[len("nyc_311_"):]]
            return "?"

        real_lib = runpy.run_path(str(LEGACY / "render" / "render_lib.py"))
        fake_lib = types.ModuleType("render_lib")
        fake_lib.font, fake_lib.use_font = real_lib["font"], real_lib["use_font"]
        fake_lib.state = state
        fake_lib.rain_line = lambda: "Rain 10 AM to 12 PM"
        fake_lib.headway = lambda: 25
        import datetime as real_dt
        fake_dt = types.ModuleType("datetime")
        fake_dt.__dict__.update(real_dt.__dict__)

        class Fixed(real_dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 9, 30, 12, 59)
        fake_dt.datetime = Fixed
        with tempfile.TemporaryDirectory() as tmp:
            out, boxes = Path(tmp) / "legacy.png", Path(tmp) / "boxes.json"
            env = {"FORMAT": "png", "GREYS": "4", "CRISP": "1", "ROTATE": "cw", "SAMPLE": "",
                   "LAYOUT": str(LEGACY / "render" / "kitchen.layout.json"), "BOXES": str(boxes)}
            with mock.patch.dict(os.environ, env), mock.patch.dict(sys.modules, {"render_lib": fake_lib, "datetime": fake_dt}), \
                    mock.patch.object(sys, "argv", ["kitchen.py", str(out)]), mock.patch("builtins.print"):
                runpy.run_path(str(LEGACY / "render" / "kitchen.py"), run_name="__main__")
            letters = []
            for c in calls:
                if c.endswith("_train_alert"):
                    letters.append(c[len("sensor."):-len("_train_alert")].upper())
            return out.read_bytes(), letters

    def new_layout(self):
        import json
        L = json.loads((LEGACY / "render" / "kitchen.layout.json").read_text())
        layout.validate(L)
        return L

    def check(self, battery, notices):
        legacy, letters = self.run_legacy(battery, notices)
        hourly = [sources.HourlyPoint(datetime(2026, 10, 1, h), 1.0 if 10 <= h <= 12 else 0.0) for h in range(16)]
        rows = [sources.TransitRow(letters[0], "disrupted", self.TYPES.split(" · "), self.DETAIL)]
        rows.append(sources.TransitRow(letters[1], "good", [], None, sources._items(notices)))
        t = datetime(2026, 9, 30, 13, 0)
        data = {
            "battery": battery,
            "weather": sources.SourceResult(sources.Weather("50", "38", "partlycloudy", "41", hourly=hourly)),
            "transit": sources.SourceResult(rows),
            "headway": sources.SourceResult(sources.Headway(letters[0], [t, t + timedelta(minutes=25), t + timedelta(minutes=30)])),
            "status_grid": sources.SourceResult([
                sources.GridCell("Parking", "parking", "In Effect", "Not In Effect"),
                sources.GridCell("Trash", "trash", "Delayed", "Delayed"),
                sources.GridCell("Schools", "schools", "Not In Session", "Open")]),
        }
        new, _ = renderer.render(self.new_layout(), data, NOON, {"format": "png", "greys": "4", "crisp": True, "rotate": "cw"})
        diff = ImageChops.difference(png(legacy).convert("L"), png(new).convert("L")).getbbox()
        self.assertIsNone(diff, f"pictures differ in {diff}")
        self.assertEqual(legacy, new, "same pixels but different bytes")

    def test_parity_normal_battery_with_notice(self):
        self.check(87, "Sunday Schedule · Station Notice")

    def test_parity_low_battery_no_notice(self):
        self.check(15, "none")


if __name__ == "__main__":
    unittest.main()
