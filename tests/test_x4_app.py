"""The X4 app build: bundle.py's KD-12 check passes, build.py fills the URLs from a local config
(dry run only: nothing is packaged, nothing touches a device)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from _pkg import ROOT

APP = ROOT / "x4-app"


class X4AppTest(unittest.TestCase):
    def build(self, cfg):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "local.json")
            json.dump(cfg, open(path, "w"))
            return subprocess.run([sys.executable, str(APP / "build.py"), "kitchen", "--dry-run"],
                                  env={**os.environ, "CIVIC_X4_LOCAL": path}, capture_output=True, text=True)

    def test_manifest(self):
        m = json.loads((APP / "manifest.json").read_text())
        self.assertRegex(m["version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(m["lockscreen"]["interval_sec"], m["lockscreen"]["net_interval_sec"])   # KD-14

    def test_dry_run_with_good_urls(self):
        url = "http://ha.example:8123/api/civic_display/" + "t" * 43 + "/image.png"
        hook = "http://ha.example:8123/api/webhook/" + "a" * 64
        r = self.build({"screens": {"kitchen": {"picture_url": url, "webhook_url": hook}}})
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        version = json.loads((APP / "manifest.json").read_text())["version"]
        self.assertIn(f"dry run ok: dispkitchen {version}", r.stdout)
        lock = (APP / "lockscreen.lua").read_text()
        self.assertIn("ha_next_s", lock)
        self.assertIn("ctx:after(50, finish)", lock)
        # 0.6.0: the report carries the diary tail, and every report outcome is written to the diary
        self.assertIn("log = log_tail(12)", lock)
        self.assertIn("return out\n", lock)   # a list of lines, not one text with line breaks
        for line in ("report sent seq=", "report not sent: ", "'report ' .."):
            self.assertIn(line, lock)
        # every SCHEDULE value the app has built in must match the integration's default
        self.assertIn("{ 0, 3600 }, { 300, 600 }, { 330, 180 }, { 540, 600 }", lock)

    def test_placeholders_and_bad_urls_are_refused(self):
        example = json.loads((APP / "local.example.json").read_text())
        self.assertNotEqual(self.build(example).returncode, 0)
        bad = {"screens": {"kitchen": {"picture_url": "http://ha.example:8123/local/x4/kitchen.jpg", "webhook_url": ""}}}
        self.assertNotEqual(self.build(bad).returncode, 0)
        quote = {"screens": {"kitchen": {"picture_url": "http://ha'x/api/civic_display/" + "t" * 30 + "/image.png"}}}
        self.assertNotEqual(self.build(quote).returncode, 0)


if __name__ == "__main__":
    unittest.main()
