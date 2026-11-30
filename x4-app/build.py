"""build.py <name> [--dry-run]: package the X4 app for one screen -> dist/x4-<name>.xtapp.

The app is the same for every screen; only its id, name, picture URL and webhook URL differ. The two
URLs come from x4-app/local.json (gitignored: they hold secrets). Start from local.example.json and
paste both URLs from Home Assistant: Settings > Devices & services > Civic Display > Configure >
Show the X4's URLs.

--dry-run   fill in the Lua and check it, but don't package (no .xtapp, no packer needed).
CIVIC_X4_LOCAL=<file> uses another config file instead of x4-app/local.json.

usage: python3 x4-app/build.py kitchen
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PICTURE = re.compile(r"^https?://[^/\s'\"\\]+/api/civic_display/[A-Za-z0-9_-]{20,}/image\.(png|jpg|jpeg)$")
HOOK = re.compile(r"^https?://[^/\s'\"\\]+/api/webhook/[A-Za-z0-9_-]{8,}$")


def fail(msg: str) -> None:
    raise SystemExit(f"build.py: {msg}")


def main(argv: list[str]) -> None:
    args = [a for a in argv if not a.startswith("--")]
    dry = "--dry-run" in argv
    if len(args) != 1:
        fail("usage: build.py <name> [--dry-run]")
    name = args[0]
    if not re.fullmatch(r"[a-z]{2,16}", name):
        fail("name: lowercase letters only, 2-16 (the firmware wants app ids of letters)")
    cfg_path = os.environ.get("CIVIC_X4_LOCAL") or os.path.join(HERE, "local.json")
    if not os.path.exists(cfg_path):
        fail(f"no {cfg_path}. Copy local.example.json to local.json and fill it in.")
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    screen = (cfg.get("screens") or {}).get(name)
    if not screen:
        fail(f"no screen '{name}' under \"screens\" in {cfg_path}")
    url, hook = screen.get("picture_url", ""), screen.get("webhook_url", "")
    if "PASTE" in url or "PASTE" in hook:
        fail("local.json still has the example placeholders. Paste the real URLs from Home Assistant.")
    if not PICTURE.match(url):
        fail("picture_url should look like http://<ha>:8123/api/civic_display/<token>/image.png")
    if hook and not HOOK.match(hook):
        fail("webhook_url should look like http://<ha>:8123/api/webhook/<id> (or \"\" to turn reports off)")
    if not hook:
        print("no webhook_url: battery and telemetry reports off")

    subprocess.run([sys.executable, "-I", os.path.join(HERE, "bundle.py")], check=True)
    m = json.load(open(os.path.join(HERE, "manifest.json"), encoding="utf-8"))   # its version goes into the telemetry too
    with tempfile.TemporaryDirectory() as tmp:
        for fn in ("index.lua", "lockscreen.lua", "icon.png"):
            shutil.copy(os.path.join(HERE, fn), tmp)
        for fn in ("index.lua", "lockscreen.lua"):
            p = os.path.join(tmp, fn)
            s = open(p, encoding="utf-8").read()
            assert "__X4_URL__" in s and "__X4_HOOK__" in s and "__X4_VERSION__" in s
            s = s.replace("__X4_URL__", url).replace("__X4_HOOK__", hook).replace("__X4_VERSION__", m["version"])
            open(p, "w", encoding="utf-8").write(s)
        m["app_id"], m["display_name"] = f"disp{name}", f"X4 {name.capitalize()}"
        json.dump(m, open(os.path.join(tmp, "manifest.json"), "w"), indent=2)
        if dry:
            print(f"dry run ok: disp{name} {m['version']} (nothing packaged)")
            return
        packer = os.path.expanduser(cfg.get("packer") or "~/Code/touch-licorice-apps/xtpack.py")
        if not os.path.exists(packer):
            fail(f"packer not found: {packer} (set \"packer\" in local.json)")
        out = os.path.join(ROOT, "dist", f"x4-{name}.xtapp")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        subprocess.run([sys.executable, packer, tmp, "-o", out], check=True)
        print(out)


if __name__ == "__main__":
    main(sys.argv[1:])
