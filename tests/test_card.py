"""The dashboard pieces: the upright picture, the card's words (same as the picture's), the card file."""
import io
import json
import shutil
import subprocess
import unittest
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageChops

from _pkg import PKG_DIR, card, layout, renderer, sources

NOON = datetime(2026, 9, 30, 12, 59)
CARD_JS = PKG_DIR / "frontend" / "civic-display-card.js"


def png(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


class UprightTest(unittest.TestCase):
    def setUp(self):
        self.L = layout.example()
        self.data = {**sources.sample(1), "battery": 87}

    def test_upright_is_the_unturned_picture(self):
        for rot in ("cw", "ccw"):
            picture, upright, boxes = renderer.render_all(self.L, self.data, NOON, {"rotate": rot})
            same, same_boxes = renderer.render(self.L, self.data, NOON, {"rotate": rot})
            self.assertEqual(picture, same)   # the X4's picture does not change
            self.assertEqual(boxes, same_boxes)
            self.assertEqual(png(upright).size, (800, 480))
            back = png(picture).transpose(Image.Transpose.ROTATE_90 if rot == "cw" else Image.Transpose.ROTATE_270)
            self.assertIsNone(ImageChops.difference(back, png(upright)).getbbox())

    def test_upright_keeps_format_and_greys(self):
        _, upright, _ = renderer.render_all(self.L, self.data, NOON, {"format": "jpeg"})
        self.assertEqual(png(upright).format, "JPEG")
        _, upright, _ = renderer.render_all(self.L, self.data, NOON, {})
        self.assertLessEqual({v for _, v in png(upright).getcolors()}, {0, 85, 170, 255})

    def test_not_turned_means_one_picture(self):
        picture, upright, _ = renderer.render_all(self.L, self.data, NOON, {"rotate": "none"})
        self.assertIs(picture, upright)


class WordsTest(unittest.TestCase):
    def setUp(self):
        self.L = layout.example()

    def test_words_match_the_picture(self):
        w = renderer.words(self.L, {**sources.sample(1), "battery": 87}, NOON)
        self.assertEqual(w["date"], "Wednesday, September 30")
        self.assertEqual(w["status"], "as of 12:59 PM  ·  battery 87%")
        self.assertEqual(w["weather"]["high"], "100°")
        self.assertEqual(w["weather"]["condition"], "Lightning rainy")
        self.assertEqual(w["weather"]["rain"], "Rain 10 AM to 12 PM")
        a, b = w["trains"]
        self.assertEqual((a["status"], a["type"]), ("Not normal", "Planned: stops skipped · Planned: reroute · Delays"))
        self.assertTrue(a["detail"].startswith("Line A trains"))
        self.assertEqual((b["status"], b["notice"]), ("Good service", "Notice: Sunday schedule · Station notice · Planned: extra transfer"))
        self.assertEqual(w["headway"], "A trains 25 min apart")
        today, tomorrow = w["grid"]
        self.assertEqual([c["style"] for c in today["cells"]], ["bold"] * 3)
        # tomorrow is bold only where it changes
        self.assertEqual([(c["value"], c["style"]) for c in tomorrow["cells"]],
                         [("In Effect", "bold"), ("Not In Effect", "bold"), ("Not In Session", "plain")])

    def test_low_battery_and_missing_data(self):
        w = renderer.words(self.L, {"battery": 15}, NOON)
        self.assertEqual((w["status"], w["status_style"], w["status_grey"]), ("as of 12:59 PM  ·  battery 15% LOW", "bold", 0))
        self.assertEqual(w["weather"]["high"], "?°")
        self.assertEqual((w["trains"], w["headway"]), ([], None))
        self.assertEqual([r["cells"] for r in w["grid"]], [[], []])

    def test_every_word_is_drawn(self):
        """The picture is drawn from words(): each text appears in the boxes the renderer reports."""
        data = {**sources.sample(2), "battery": 87}
        _, boxes = renderer.render(self.L, data, NOON, {})
        for item in ("date", "status", "high", "low", "condition", "rain", "now", "train_letter", "train_status",
                     "train_type", "train_detail", "headway", "today_label", "tomorrow_label", "parking"):
            self.assertIn(item, boxes)


    def test_a_cell_with_no_tomorrow_keeps_its_column(self):
        cells = [sources.GridCell("Parking", "parking", "In Effect", None),
                 sources.GridCell("Trash", "trash", "On Schedule", "Delayed")]
        data = {"status_grid": sources.SourceResult(cells)}
        today, tomorrow = renderer.words(self.L, data, NOON)["grid"]
        self.assertEqual([c["value"] for c in tomorrow["cells"]], [None, "Delayed"])
        self.assertEqual(len(today["cells"]), len(tomorrow["cells"]))
        renderer.render(self.L, data, NOON, {})   # the picture skips it, as before

    def test_text_is_passed_through_as_text(self):
        """The card escapes it; words() must not change it (no HTML is built here)."""
        rows = [sources.TransitRow("<b>A</b>", "disrupted", ["<script>"], "Tom & Jerry <i>")]
        w = renderer.words(self.L, {"transit": sources.SourceResult(rows)}, NOON)
        self.assertEqual((w["trains"][0]["line"], w["trains"][0]["detail"]), ("<b>A</b>", "Tom & Jerry <i>"))


class CardModelTest(unittest.TestCase):
    def test_model_is_json_and_carries_the_layout_type(self):
        L = layout.example()
        m = card.model(L, renderer.words(L, {**sources.sample(1), "battery": 87}, NOON))
        self.assertEqual(json.loads(json.dumps(m)), m)
        self.assertEqual(m["version"], card.VERSION)
        self.assertEqual(m["columns"], [380, 380])   # the 50/50 split comes from the boxes
        self.assertEqual(m["styles"]["high"], {"size": 100, "style": "bold", "grey": 0})
        self.assertEqual(m["styles"]["now"]["grey"], 60)
        for item in ("parking", "trash", "schools"):
            self.assertIn(item, m["styles"])

    def test_old_bold_flag_and_missing_boxes(self):
        L = layout.example()
        L["texts"]["date"] = {"x": 0, "y": 0, "size": 30, "bold": True}
        del L["boxes"]["trains"]
        m = card.model(L, renderer.words(L, {}, NOON))
        self.assertEqual(m["styles"]["date"]["style"], "bold")
        self.assertEqual(m["columns"], [380, 1])


class CardFileTest(unittest.TestCase):
    def test_card_file_shape(self):
        js = CARD_JS.read_text()
        self.assertIn('customElements.define(CARD, CivicDisplayCard)', js)
        self.assertIn('"civic_display/card"', js)
        self.assertIn(f"const MODEL_VERSION = {card.VERSION};", js)   # card and integration agree
        # every value reaches the page through esc() or a number: no raw ${w.…} or ${r.…} in the HTML
        import re
        found = re.findall(r"\$\{(?:w|r|c|wx|this\._data)\.[a-z_]+\}", js)
        # ${c.label} sits inside esc(`...`); ${r.row} only picks a style key, it is never shown
        self.assertEqual(sorted(found), ["${c.label}", "${r.row}"])
        self.assertIn("esc(`${c.label}: `)", js)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_card_file_parses(self):
        subprocess.run(["node", "--check", str(CARD_JS)], check=True)

    def test_fonts_the_card_asks_for_exist(self):
        js = CARD_JS.read_text()
        for name in ("Regular", "Bold", "Italic", "BoldItalic"):
            self.assertIn(f'["{name}"', js)
            self.assertTrue((PKG_DIR / "fonts" / "atkinson-hyperlegible" / f"AtkinsonHyperlegible-{name}.ttf").exists())


if __name__ == "__main__":
    unittest.main()
