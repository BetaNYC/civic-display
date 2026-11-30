// Civic Display layout editor: a Home Assistant sidebar page (admin only).
// Ported from x4-display's scripts/layout-editor.html. Talks to HA over its websocket
// (civic_display/screens, layout, preview, save, undo); HA's login is the auth. No secrets here.

const NAMES = {
  date: "Date", status: "As of · battery", high_label: "“High” label", high: "High temperature",
  low_label: "“Low” label", low: "Low temperature", condition: "Sky (partly cloudy…)", rain: "Rain line",
  now: "Now temperature", train_letter: "Line labels", train_status: "Line status",
  train_type: "Problem type", train_detail: "Problem details", train_notice: "Notice (when normal)",
  headway: "Trains far apart", today_label: "“Today” (moves today's row)",
  tomorrow_label: "“Tomorrow” (moves tomorrow's row)", parking: "Parking", trash: "Trash", schools: "Schools",
  "box:weather": "Weather box", "box:trains": "Transit box", "box:311": "Status grid box",
};
const FIELD = { x: "Left", y: "Top", size: "Size", style: "Style", grey: "Gray", chars: "Letters per line",
  lines: "Lines (wraps)", x0: "Left", y0: "Top", x1: "Right", y1: "Bottom" };
const STYLES = [["plain", "Plain"], ["bold", "Bold"], ["italic", "Italic"], ["bold italic", "Bold italic"]];
const styleOptions = STYLES.map(([v, l]) => `<option value="${v}">${l}</option>`).join("");
const clone = (o) => JSON.parse(JSON.stringify(o));
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const pref = (k, v) => {
  try { if (v === undefined) return localStorage.getItem("civic-display." + k); localStorage.setItem("civic-display." + k, v); }
  catch (e) { return null; }
};

const STYLE = `
  :host{display:block;min-height:100%;background:var(--primary-background-color);color:var(--primary-text-color);
    font-family:var(--paper-font-body1_-_font-family, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif);font-size:15px;line-height:1.4;
    --acc:var(--primary-color,#03a9f4);--rule:var(--divider-color,#dcdcd8);--card:var(--card-background-color,#fff);
    --muted:var(--secondary-text-color,#6b6b70);--warn:var(--warning-color,#b25b00);--ok:var(--success-color,#2d7a3a)}
  *{box-sizing:border-box}
  .top{display:flex;align-items:center;gap:4px;height:56px;padding:0 12px;background:var(--app-header-background-color,var(--card));
    color:var(--app-header-text-color,var(--primary-text-color));border-bottom:1px solid var(--rule)}
  .top h1{font-size:20px;font-weight:400;margin:0 8px}
  .bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;padding:12px 16px;border-bottom:1px solid var(--rule);background:var(--card)}
  #state{color:var(--muted);font-size:13px;margin-right:auto}
  #state.dirty{color:var(--warn);font-weight:600}
  button{font:inherit;padding:8px 14px;border-radius:9px;border:1px solid var(--rule);background:var(--card);color:var(--primary-text-color);cursor:pointer;min-height:40px}
  button.primary{background:var(--acc);border-color:var(--acc);color:var(--text-primary-color,#fff);font-weight:600}
  button:disabled{opacity:.45;cursor:default}
  main{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:16px;padding:16px;max-width:1400px;margin:0 auto}
  /* narrow: the preview gets the full width on top, the controls go below (set from the page's own
     width, not the window's, because HA's sidebar takes part of the window) */
  main.stacked{grid-template-columns:1fr}
  main.stacked .panel{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:0 24px;align-items:start}
  main.stacked .panel > *{grid-column:auto}
  .stage{position:relative;width:100%;max-width:1100px;aspect-ratio:800/480;background:#fff;border:1px solid var(--rule);
    box-shadow:0 2px 10px rgba(0,0,0,.12);touch-action:none;user-select:none;-webkit-user-select:none}
  .stage img{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
  .grid-layer{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
  .view{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;margin:0 0 10px;font-size:13px;color:var(--muted)}
  .view select{width:auto;padding:5px 8px}
  .view label{display:flex;gap:6px;align-items:center}
  .hit{position:absolute;border:1px dashed transparent;border-radius:3px;cursor:move}
  .stage:hover .hit{border-color:rgba(47,111,214,.35)}
  .hit.sel{border:2px solid var(--acc)!important;background:rgba(47,111,214,.14)}
  .hint{color:var(--muted);font-size:13px;margin:8px 0 0}
  .panel{background:var(--card);border:1px solid var(--rule);border-radius:12px;padding:14px 16px}
  .panel h2{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:16px 0 8px;font-weight:600}
  .panel h2:first-child,.panel > div > h2:first-child{margin-top:0}
  main.stacked .panel > div > h2:first-child{margin-top:16px}
  select,input[type=number]{font:inherit;padding:7px 8px;border-radius:8px;border:1px solid var(--rule);background:var(--primary-background-color);color:var(--primary-text-color);width:100%}
  .grid{display:grid;grid-template-columns:auto 1fr;gap:8px 10px;align-items:center}
  .grid label{color:var(--muted);font-size:13px}
  .nudge{display:grid;grid-template-columns:repeat(3,48px);gap:6px;justify-content:center;margin:10px 0 2px}
  .nudge button{padding:0;min-height:44px}
  .step{display:flex;gap:6px;justify-content:center;font-size:13px;color:var(--muted);align-items:center}
  .step button{min-height:32px;padding:2px 10px}
  .step button.on{background:rgba(47,111,214,.14);border-color:var(--acc)}
  input[type=range]{width:100%}
  #msg{font-size:13px;margin-top:10px;white-space:pre-wrap;color:var(--muted)}
  #msg.err{color:var(--warn)} #msg.ok{color:var(--ok)}
  .empty{padding:32px 16px;max-width:640px;margin:0 auto;color:var(--muted)}
`;

const HTML = `
<div class="top"><span id="menu"></span><h1>Civic Display</h1></div>
<div class="bar">
  <select id="screen" style="width:auto" aria-label="Screen"></select>
  <span id="state">Loading…</span>
  <button id="discard" disabled>Discard changes</button>
  <button id="undo" disabled title="Put back the layout from before the last save">Undo last save</button>
  <button id="save" class="primary" disabled>Save to screen</button>
</div>
<main>
  <section>
    <div class="view">
      <label>Text <select id="sample">
        <option value="0">Live (what the screen shows now)</option>
        <option value="1">Sample 1: one line disrupted, one with a notice</option>
        <option value="2">Sample 2: both lines disrupted</option></select></label>
      <label>Grid <select id="grid">
        <option value="0">Off</option><option value="8">8 px</option><option value="10">10 px</option>
        <option value="20">20 px</option><option value="40">40 px</option></select></label>
      <label><input type="checkbox" id="snap"> Snap to grid</label>
    </div>
    <div class="stage" id="stage"><img id="pic" alt="Preview of the screen's picture"><svg class="grid-layer" id="gridlayer" viewBox="0 0 800 480" preserveAspectRatio="none" aria-hidden="true"></svg></div>
    <p class="hint">This is the real picture the screen gets. Tap a thing to pick it, drag to move it. Sample text is made up, the longest each spot is likely to get; saving never saves sample text, only positions. <span id="size"></span></p>
  </section>
  <aside class="panel">
    <div>
    <h2>Picked</h2>
    <select id="pick" aria-label="Picked item"></select>
    <div class="nudge">
      <span></span><button data-d="0,-1" aria-label="Up">↑</button><span></span>
      <button data-d="-1,0" aria-label="Left">←</button><span></span><button data-d="1,0" aria-label="Right">→</button>
      <span></span><button data-d="0,1" aria-label="Down">↓</button><span></span>
    </div>
    <div class="step">Arrows move <button data-s="1" class="on">1 px</button><button data-s="5">5 px</button><button data-s="20">20 px</button></div>
    </div>
    <div>
    <h2>Settings</h2>
    <div class="grid" id="fields"></div>
    </div>
    <div>
    <h2>Whole screen</h2>
    <div class="grid">
      <label for="font">Font</label>
      <select id="font"><option value="atkinson">Atkinson Hyperlegible</option></select>
      <label for="train_rows">Gap between lines</label><input type="number" id="train_rows">
      <label for="vs_today">Grid, today</label><select id="vs_today" class="sty"></select>
      <label for="vs_tomorrow_changed">Tomorrow, changed</label><select id="vs_tomorrow_changed" class="sty"></select>
      <label for="vs_tomorrow_same">Tomorrow, same</label><select id="vs_tomorrow_same" class="sty"></select>
    </div>
    <div id="msg"></div>
    </div>
  </aside>
</main>`;

class CivicDisplayPanel extends HTMLElement {
  constructor() {
    super();
    this._started = false;
    this.entry = null; this.saved = null; this.layout = null; this.boxes = {};
    this.sel = "high"; this.step = 1; this.busy = false; this.again = false; this.sample = 0;
    this.gridStep = Number(pref("grid") ?? 8); this.snap = pref("snap") === "1"; this.drag = null;
  }

  set hass(hass) {
    this._hass = hass;
    if (this._menu) this._menu.hass = hass;
    if (!this._started && this.isConnected) this._start();
  }
  get hass() { return this._hass; }
  set narrow(v) { this._narrow = v; if (this._menu) this._menu.narrow = v; }

  connectedCallback() { if (this._hass && !this._started) this._start(); }

  $(id) { return this.shadowRoot.getElementById(id); }
  ws(type, extra = {}) { return this._hass.callWS({ type, ...extra }); }
  item(k) { return k.startsWith("box:") ? this.layout.boxes[k.slice(4)] : this.layout.texts[k]; }
  msg(t, c = "") { this.$("msg").textContent = t; this.$("msg").className = c; }

  async _start() {
    this._started = true;
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `<style>${STYLE}</style>${HTML}`;
    // HA's own menu button (opens the sidebar on phones); fine if it isn't defined
    this._menu = document.createElement("ha-menu-button");
    this._menu.hass = this._hass; this._menu.narrow = this._narrow;
    this.$("menu").appendChild(this._menu);
    this._wire();
    try {
      const { screens } = await this.ws("civic_display/screens");
      if (!screens.length) {
        root.querySelector("main").outerHTML = '<div class="empty">No Civic Display screen yet. Add one under Settings → Devices &amp; services.</div>';
        this.$("state").textContent = ""; return;
      }
      this.$("screen").innerHTML = screens.map((s) => `<option value="${esc(s.entry_id)}">${esc(s.name)}</option>`).join("");
      this.$("screen").style.display = screens.length > 1 ? "" : "none";
      const last = pref("screen");
      await this.load(screens.some((s) => s.entry_id === last) ? last : screens[0].entry_id);
    } catch (e) { this.msg("Can't load: " + (e.message || e.code || e), "err"); }
  }

  async load(entryId) {
    this.entry = entryId; pref("screen", entryId); this.$("screen").value = entryId;
    const r = await this.ws("civic_display/layout", { entry_id: entryId });
    this.saved = r.layout; this.layout = clone(this.saved); this.$("undo").disabled = !r.has_prev;
    const keys = [...Object.keys(this.layout.texts), ...Object.keys(this.layout.boxes).map((b) => "box:" + b)];
    if (!keys.includes(this.sel)) this.sel = keys[0];
    this.$("pick").innerHTML = keys.map((k) => `<option value="${esc(k)}">${esc(NAMES[k] || k)}</option>`).join("");
    this.wholeScreen(); this.pick(this.sel); this.dirty(); this.preview();
  }

  dirty() {
    const d = JSON.stringify(this.layout) !== JSON.stringify(this.saved);
    this.$("state").textContent = d ? "Unsaved changes" : "Same as the screen";
    this.$("state").className = d ? "dirty" : "";
    this.$("save").disabled = this.$("discard").disabled = !d;
  }

  async preview() {
    if (this.busy) { this.again = true; return; }
    this.busy = true;
    try {
      const r = await this.ws("civic_display/preview", { entry_id: this.entry, layout: this.layout, sample: this.sample });
      this.$("pic").src = r.image; this.boxes = r.boxes;
      this.$("size").textContent = `Picture size: ${Math.round(r.bytes / 1000)} KB.`;
      this.drawHits();
    } catch (e) { this.msg("Can't draw that: " + (e.message || e.code), "err"); }
    this.busy = false;
    if (this.again) { this.again = false; this.preview(); }
  }

  changed() { this.dirty(); this.fillFields(); this.preview(); }

  drawGrid() {
    const g = this.$("gridlayer"); let h = "";
    if (this.gridStep) {
      const s = this.gridStep;
      for (let x = 0; x <= 800; x += s) { const m = (x / s) % 5 === 0;
        h += `<line x1="${x}" y1="0" x2="${x}" y2="480" stroke="rgba(47,111,214,${m ? .45 : .16})" stroke-width="${m ? 1 : .6}" vector-effect="non-scaling-stroke"/>`; }
      for (let y = 0; y <= 480; y += s) { const m = (y / s) % 5 === 0;
        h += `<line x1="0" y1="${y}" x2="800" y2="${y}" stroke="rgba(47,111,214,${m ? .45 : .16})" stroke-width="${m ? 1 : .6}" vector-effect="non-scaling-stroke"/>`; }
      h += `<line x1="400" y1="0" x2="400" y2="480" stroke="rgba(214,60,47,.55)" stroke-dasharray="4 4" vector-effect="non-scaling-stroke"/>`;
      h += `<line x1="0" y1="240" x2="800" y2="240" stroke="rgba(214,60,47,.55)" stroke-dasharray="4 4" vector-effect="non-scaling-stroke"/>`;
    }
    g.innerHTML = h;
  }

  snapTo(v) { return this.snap && this.gridStep ? Math.round(v / this.gridStep) * this.gridStep : v; }

  drawHits() {
    this.offscreenNote();
    const stage = this.$("stage");
    stage.querySelectorAll(".hit").forEach((h) => h.remove());
    const s = stage.clientWidth / 800;
    // boxes first so text sits on top and wins the tap
    const keys = Object.keys(this.boxes).sort((a, b) => b.startsWith("box:") - a.startsWith("box:"));
    for (const k of keys) {
      const [x0, y0, x1, y1] = this.boxes[k], h = document.createElement("div"), isBox = k.startsWith("box:");
      h.className = "hit" + (k === this.sel ? " sel" : ""); h.dataset.k = k;
      const pad = isBox ? 0 : 3;
      Object.assign(h.style, { left: (x0 - pad) * s + "px", top: (y0 - pad) * s + "px",
        width: (x1 - x0 + 2 * pad) * s + "px", height: (y1 - y0 + 2 * pad) * s + "px" });
      if (isBox) {
        h.style.border = "3px solid transparent"; h.style.pointerEvents = "none";
        if (k === this.sel) h.style.border = "2px solid var(--acc)";
        // only the box's edge picks it, so taps inside reach the text
        for (const side of ["top", "bottom", "left", "right"]) {
          const e = document.createElement("div"); e.className = "hit edge"; e.dataset.k = k;
          const horiz = side === "top" || side === "bottom";
          Object.assign(e.style, horiz
            ? { left: "0", right: "0", height: "12px", [side]: "-6px", position: "absolute", pointerEvents: "auto", border: "none" }
            : { top: "0", bottom: "0", width: "12px", [side]: "-6px", position: "absolute", pointerEvents: "auto", border: "none" });
          h.appendChild(e);
        }
      }
      stage.appendChild(h);
    }
  }

  move(k, dx, dy, from) {
    const it = this.item(k), f = from || clone(it);
    const cx = (v) => Math.max(0, Math.min(800, v)), cy = (v) => Math.max(0, Math.min(480, v));
    // snapping applies to drags (from given), not to the arrow buttons, so fine nudges still work
    const sn = from ? (v) => this.snapTo(v) : (v) => v;
    if ("x0" in it) {
      const nx = sn(f.x0 + dx) - f.x0, ny = sn(f.y0 + dy) - f.y0;
      it.x0 = cx(f.x0 + nx); it.x1 = cx(f.x1 + nx); it.y0 = cy(f.y0 + ny); it.y1 = cy(f.y1 + ny);
    } else { it.x = cx(sn(f.x + dx)); it.y = cy(sn(f.y + dy)); }
    this.changed();
  }

  pick(k) { this.sel = k; this.$("pick").value = k; this.fillFields(); this.drawHits(); }

  fillFields() {
    const it = this.item(this.sel), g = this.$("fields"); g.innerHTML = "";
    for (const [f, v] of Object.entries(it)) {
      if (typeof v === "object") continue;
      const id = "f_" + f, lab = document.createElement("label"); lab.htmlFor = id; lab.textContent = FIELD[f] || f;
      let inp;
      if (f === "style") { inp = document.createElement("select"); inp.innerHTML = styleOptions; inp.value = v; }
      else if (f === "size") {
        // a number box with - and + on either side (easy on a phone)
        const wrap = document.createElement("div"); wrap.style.cssText = "display:grid;grid-template-columns:44px 1fr 44px;gap:6px";
        const minus = document.createElement("button"), plus = document.createElement("button");
        minus.textContent = "−"; plus.textContent = "+"; minus.setAttribute("aria-label", "Smaller"); plus.setAttribute("aria-label", "Bigger");
        const num = document.createElement("input"); num.type = "number"; num.value = v; num.inputMode = "numeric"; num.id = id;
        const set = (n) => { it.size = Math.max(8, Math.min(220, n)); this.changed(); };
        minus.onclick = () => set(it.size - 1); plus.onclick = () => set(it.size + 1);
        num.addEventListener("change", () => set(Number(num.value)));
        wrap.append(minus, num, plus); g.append(lab, wrap); continue;
      }
      else if (typeof v === "boolean") { inp = document.createElement("select"); inp.innerHTML = '<option value="true">Yes</option><option value="false">No</option>'; inp.value = String(v); }
      else if (f === "grey") { inp = document.createElement("input"); inp.type = "range"; inp.min = 0; inp.max = 220; inp.value = v; lab.textContent = `Gray (${v})`; }
      else if (typeof v === "number") { inp = document.createElement("input"); inp.type = "number"; inp.value = v; inp.inputMode = "numeric"; }
      else continue;
      inp.id = id;
      inp.addEventListener("change", () => {
        it[f] = f === "style" ? inp.value : typeof v === "boolean" ? inp.value === "true" : Number(inp.value);
        this.changed();
      });
      g.append(lab, inp);
    }
    const note = (t) => g.insertAdjacentHTML("beforeend", `<span></span><span class="hint" style="margin:0">${t}</span>`);
    if (this.sel === "status") note("Left = its right edge.");
    if (["parking", "trash", "schools"].includes(this.sel)) note("Style here is the label (“Parking:”). The values follow the three grid settings under Whole screen.");
    // filled in by drawHits(), which runs again whenever a new preview (with new boxes) arrives
    g.insertAdjacentHTML("beforeend", '<span></span><span class="hint" id="offscreen" style="margin:0"></span>');
    this.offscreenNote();
  }

  offscreenNote() {
    const n = this.$("offscreen");
    if (n) n.textContent = this.boxes[this.sel] ? "" : "Not on the screen right now, so you can only move it with the arrows.";
  }

  wholeScreen() {
    const L = this.layout;
    this.$("train_rows").value = (L.spacing || {}).train_rows ?? 141;
    this.$("font").value = L.font || "atkinson";
    const vs = L.values_style || { today: "bold", tomorrow_changed: "bold", tomorrow_same: "plain" };
    for (const k of ["today", "tomorrow_changed", "tomorrow_same"]) this.$("vs_" + k).value = vs[k];
  }

  _wire() {
    const stage = this.$("stage");
    stage.addEventListener("pointerdown", (e) => {
      const h = e.target.closest("[data-k]"); if (!h) return;
      this.pick(h.dataset.k);
      const el = h.classList.contains("edge") ? h.parentElement : h;   // a box's edge moves the whole box outline
      this.drag = { k: h.dataset.k, x: e.clientX, y: e.clientY, s: stage.clientWidth / 800, start: clone(this.item(h.dataset.k)), el, moved: false };
      stage.setPointerCapture(e.pointerId); e.preventDefault();
    });
    stage.addEventListener("pointermove", (e) => {
      const d = this.drag; if (!d) return;
      const dx = Math.round((e.clientX - d.x) / d.s), dy = Math.round((e.clientY - d.y) / d.s);
      if (!dx && !dy && !d.moved) return;
      d.moved = true; d.dx = dx; d.dy = dy;
      if (d.el) d.el.style.transform = `translate(${dx * d.s}px,${dy * d.s}px)`;
    });
    const end = () => {
      const d = this.drag; if (!d) return; this.drag = null;
      if (d.moved) this.move(d.k, d.dx, d.dy, d.start); else this.drawHits();
    };
    stage.addEventListener("pointerup", end);
    stage.addEventListener("pointercancel", end);

    this.$("font").onchange = (e) => { this.layout.font = e.target.value; this.changed(); };
    this.$("train_rows").onchange = (e) => { (this.layout.spacing ||= {}).train_rows = Number(e.target.value); this.changed(); };
    this.shadowRoot.querySelectorAll("select.sty").forEach((s) => {
      s.innerHTML = styleOptions;
      s.onchange = (e) => { (this.layout.values_style ||= { today: "bold", tomorrow_changed: "bold", tomorrow_same: "plain" })[s.id.slice(3)] = e.target.value; this.changed(); };
    });
    this.$("pick").onchange = (e) => this.pick(e.target.value);
    this.$("screen").onchange = async (e) => {
      if (JSON.stringify(this.layout) !== JSON.stringify(this.saved)) { this.msg("Save or discard first.", "err"); e.target.value = this.entry; return; }
      await this.load(e.target.value);
    };
    this.shadowRoot.querySelectorAll("[data-d]").forEach((b) => b.onclick = () => {
      const [x, y] = b.dataset.d.split(",").map(Number); this.move(this.sel, x * this.step, y * this.step);
    });
    this.shadowRoot.querySelectorAll("[data-s]").forEach((b) => b.onclick = () => {
      this.step = Number(b.dataset.s);
      this.shadowRoot.querySelectorAll("[data-s]").forEach((o) => o.classList.toggle("on", o === b));
    });
    this.addEventListener("keydown", (e) => {
      const t = e.composedPath()[0];
      if (t && t.matches && t.matches("input,select")) return;
      const d = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }[e.key];
      if (d) { e.preventDefault(); const m = e.shiftKey ? 5 : this.step; this.move(this.sel, d[0] * m, d[1] * m); }
    });
    this.tabIndex = 0;
    this.$("discard").onclick = () => { this.layout = clone(this.saved); this.wholeScreen(); this.msg("Back to what the screen has."); this.changed(); };
    this.$("save").onclick = async () => {
      this.$("save").disabled = true; this.msg("Saving…");
      try {
        const r = await this.ws("civic_display/save", { entry_id: this.entry, layout: this.layout });
        this.saved = r.layout; this.layout = clone(r.layout); this.$("undo").disabled = !r.has_prev;
        this.msg("Saved. The screen shows it on its next wake.", "ok");
      } catch (e) { this.msg("Not saved: " + (e.message || e.code), "err"); }
      this.dirty();
    };
    this.$("undo").onclick = async () => {
      try {
        const r = await this.ws("civic_display/undo", { entry_id: this.entry });
        this.saved = r.layout; this.layout = clone(r.layout); this.wholeScreen();
        this.msg("Put back the layout from before the last save.", "ok"); this.changed();
      } catch (e) { this.msg("Undo failed: " + (e.message || e.code), "err"); }
    };
    // stack when the page itself is narrow; redraw the tap areas whenever the preview changes size
    const fit = () => { const m = this.shadowRoot.querySelector("main"); if (m) m.classList.toggle("stacked", this.clientWidth < 1150); };
    new ResizeObserver(fit).observe(this); fit();
    new ResizeObserver(() => this.drawHits()).observe(this.$("stage"));
    this.$("grid").value = String(this.gridStep); this.$("snap").checked = this.snap; this.drawGrid();
    this.$("grid").onchange = (e) => { this.gridStep = Number(e.target.value); pref("grid", this.gridStep); this.drawGrid(); };
    this.$("snap").onchange = (e) => { this.snap = e.target.checked; pref("snap", this.snap ? "1" : "0"); };
    this.$("sample").onchange = (e) => { this.sample = Number(e.target.value); this.preview(); };
  }
}

if (!customElements.get("civic-display-panel")) customElements.define("civic-display-panel", CivicDisplayPanel);
