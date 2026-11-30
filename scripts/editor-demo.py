"""editor-demo.py [--port 8768]: open the layout editor outside Home Assistant, with made-up data.

Serves the real editor page (custom_components/civic_display/frontend/civic-display-panel.js) on
http://127.0.0.1:<port>/ with a stand-in for Home Assistant: the editor's websocket commands are
answered here, previews are drawn by the real renderer from sources.sample() data, and Save/Undo
only change this process's memory. Nothing touches Home Assistant. For trying the editor, for
screenshots (docs/editor.png), and for testing the page in a browser.

Needs only Pillow. Listens on 127.0.0.1 only.
"""
import base64
import copy
import json
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
from _pkg import PKG_DIR, layout, renderer, sources  # noqa: E402

PORT = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8768
NOW = datetime(2026, 3, 2, 7, 5)   # made-up "live" time
OPTIONS = {"format": "png", "greys": "4", "crisp": True, "rotate": "none"}
state = {"layout": layout.example(), "prev": None}

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Civic Display editor demo</title>
<style>
 :root{--primary-background-color:#f4f4f2;--card-background-color:#fff;--primary-text-color:#1c1c1e;
  --secondary-text-color:#6b6b70;--divider-color:#dcdcd8;--primary-color:#2f6fd6;--app-header-background-color:#fff}
 @media (prefers-color-scheme:dark){:root{--primary-background-color:#18181a;--card-background-color:#232326;
  --primary-text-color:#ececee;--secondary-text-color:#9a9aa0;--divider-color:#3a3a3e;--primary-color:#6ea0ff;--app-header-background-color:#232326}}
 body{margin:0;background:var(--primary-background-color)}
</style></head><body>
<civic-display-panel></civic-display-panel>
<script type="module">
 import "/panel.js";
 const el = document.querySelector("civic-display-panel");
 // stand-in for Home Assistant's hass object: callWS goes to this demo server
 el.hass = { callWS: async (msg) => {
   const r = await fetch("/ws", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(msg)});
   const j = await r.json(); if (!r.ok) throw j; return j; } };
 el.narrow = false;
</script></body></html>"""


def live_data() -> dict:
    """An ordinary made-up morning, for the "Live" view (Sample 1 and 2 are the long, bad-day text)."""
    S = sources
    hourly = [S.HourlyPoint(NOW.replace(hour=h), 1.5 if 15 <= h <= 17 else 0.0) for h in range(7, 23)]
    weather = S.Weather(high="48", low="39", condition="partlycloudy", now="41", unit="°F", hourly=hourly)
    rows = [S.TransitRow("A", "good"),
            S.TransitRow("B", "disrupted", ["Delays"], "Slower trips. Allow extra time.")]
    cells = [S.GridCell("Parking", "parking", "In Effect", "Not In Effect"),
             S.GridCell("Trash", "trash", "On Schedule", "On Schedule"),
             S.GridCell("Schools", "schools", "Open", "Open")]
    return {"weather": S.SourceResult(weather), "transit": S.SourceResult(rows),
            "status_grid": S.SourceResult(cells), "battery": 82}


def answer(msg: dict) -> dict:
    kind = msg.get("type", "")
    if kind == "civic_display/screens":
        return {"screens": [{"entry_id": "demo", "name": "Demo"}]}
    if kind == "civic_display/layout":
        return {"name": "Demo", "layout": state["layout"], "has_prev": state["prev"] is not None}
    if kind == "civic_display/preview":
        new = layout.apply_edit(msg["layout"], state["layout"])
        n = int(msg.get("sample") or 0)
        data = live_data() if not n else {**sources.sample(n), "battery": 15}
        now = NOW if not n else datetime(2026, 9, 30, 12, 59)
        pic, boxes = renderer.render(new, data, now, OPTIONS)
        return {"image": "data:image/png;base64," + base64.b64encode(pic).decode(), "boxes": boxes, "bytes": len(pic)}
    if kind == "civic_display/save":
        new = layout.apply_edit(msg["layout"], state["layout"])
        state["prev"], state["layout"] = state["layout"], new
        return {"layout": new, "has_prev": True}
    if kind == "civic_display/undo":
        if state["prev"] is None:
            raise layout.LayoutError("There is no earlier layout to go back to.")
        state["prev"], state["layout"] = state["layout"], state["prev"]
        return {"layout": state["layout"], "has_prev": True}
    raise layout.LayoutError(f"unknown command {kind}")


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            return self.send(200, PAGE.encode(), "text/html; charset=utf-8")
        if self.path == "/panel.js":
            return self.send(200, (PKG_DIR / "frontend" / "civic-display-panel.js").read_bytes(), "text/javascript")
        self.send(404, b"not found", "text/plain")

    def do_POST(self):
        try:
            msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            self.send(200, json.dumps(answer(copy.deepcopy(msg))).encode(), "application/json")
        except (ValueError, KeyError) as err:
            self.send(400, json.dumps({"code": "invalid_layout", "message": str(err)}).encode(), "application/json")


if __name__ == "__main__":
    print(f"editor demo: http://127.0.0.1:{PORT}/  (made-up data; Ctrl-C to stop)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
