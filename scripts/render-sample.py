"""render-sample.py [1|2] [out.png] [layout.json]: draw a layout with made-up sample data, no Home Assistant.

Use it to check a layout for overlaps on a bad day (the longest likely text in every slot).
Sample 1: line A disrupted, line B good with notices. Sample 2: both disrupted. Needs only Pillow.
Options: FORMAT=png|jpeg GREYS=4|2|full ROTATE=cw|ccw|none (defaults: the X4's png, 4 greys, cw).
usage: python3 scripts/render-sample.py 1 out/sample-1.png examples/kitchen-nyc.layout.json
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
from _pkg import layout, renderer, sources  # noqa: E402  (loads the pure modules without Home Assistant)

n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
out = Path(sys.argv[2] if len(sys.argv) > 2 else f"out/sample-{n}.png")
lay = layout.validate(json.loads(Path(sys.argv[3]).read_text()) if len(sys.argv) > 3 else layout.example())
opts = {"format": os.environ.get("FORMAT", "png"), "greys": os.environ.get("GREYS", "4"), "crisp": True,
        "rotate": os.environ.get("ROTATE", "cw")}
picture, _ = renderer.render(lay, {**sources.sample(n), "battery": 15}, datetime(2026, 9, 30, 12, 59), opts)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_bytes(picture)
print(out, len(picture), "bytes")
