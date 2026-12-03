// Civic Display dashboard card: the screen's words as a live text card, in the screen's font and type.
//
//   type: custom:civic-display-card
//   entity: image.kitchen_picture      # the screen's Picture (or Upright picture) entity
//   theme: paper                       # paper (white, like the screen) or dashboard (your theme's colors)
//
// Loaded on every dashboard by the integration (no resource to add). The words come from
// civic_display/card, which sends what the renderer drew last, so the card and the screen always agree.
// Sizes, bold and grays come from the screen's layout; the card reflows (two columns, or one when narrow).
// No secrets here.

const CARD = "civic-display-card";
const FONTS_URL = "/civic_display_fonts";
const MODEL_VERSION = 1;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// @font-face does not work inside a shadow root, so the font is declared once on the page.
function loadFont() {
  if (document.getElementById("civic-display-font")) return;
  const faces = [["Regular", 400, "normal"], ["Bold", 700, "normal"], ["Italic", 400, "italic"], ["BoldItalic", 700, "italic"]];
  const css = faces.map(([f, w, s]) => `@font-face{font-family:"Civic Display Atkinson";font-weight:${w};font-style:${s};` +
    `font-display:swap;src:url("${FONTS_URL}/AtkinsonHyperlegible-${f}.ttf") format("truetype")}`).join("\n");
  const el = document.createElement("style");
  el.id = "civic-display-font";
  el.textContent = css;
  document.head.appendChild(el);
}

const STYLE = `
  :host{display:block}
  ha-card{display:block;container-type:inline-size;overflow:hidden;height:100%;box-sizing:border-box}
  ha-card.paper{background:#fff;color:#000;--cd-rule:#000;--cd-grey-mix:1}
  ha-card.dashboard{--cd-rule:var(--primary-text-color)}
  .x4{--u:calc(100cqw / var(--w));display:grid;grid-template-columns:var(--cols);gap:calc(16 * var(--u));
    padding:calc(12 * var(--u)) calc(12 * var(--u)) calc(14 * var(--u));
    font-family:"Civic Display Atkinson","Atkinson Hyperlegible",system-ui,sans-serif;line-height:1.15}
  .x4 *{box-sizing:border-box;margin:0}
  .hdr .t:last-child{white-space:pre-wrap}
  .hdr{grid-column:1/-1;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;
    gap:0 calc(16 * var(--u));padding:0 calc(8 * var(--u))}
  .box{border:3px solid var(--cd-rule);border-radius:calc(14 * var(--u));padding:calc(14 * var(--u)) calc(16 * var(--u));min-width:0}
  .t{font-size:max(11px, calc(var(--s) * var(--u)));font-weight:var(--b);font-style:var(--i);color:var(--c);overflow-wrap:anywhere}
  .hl{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:0 calc(12 * var(--u))}
  .hl .t.big{line-height:1;letter-spacing:-0.02em;white-space:nowrap}
  .wx .cond{margin-top:calc(16 * var(--u))}
  .wx .now{margin-top:calc(14 * var(--u))}
  .row{display:grid;grid-template-columns:fit-content(30%) minmax(0,1fr);gap:0 calc(16 * var(--u));align-items:start}
  .row + .row{margin-top:calc(22 * var(--u))}
  .row .letter{line-height:1;min-width:1ch}
  .row .lines > * + *{margin-top:calc(4 * var(--u))}
  .hw{margin-top:calc(14 * var(--u))}
  .grid{grid-column:1/-1;display:grid;grid-template-columns:auto repeat(var(--n),auto);justify-content:start;
    gap:calc(6 * var(--u)) calc(28 * var(--u));padding-top:calc(10 * var(--u));padding-bottom:calc(10 * var(--u))}
  .grid .cells{display:contents}
  .grid > .t{grid-column:1}
  .cell{display:flex;flex-wrap:wrap;white-space:pre-wrap}
  .msg{padding:16px;font-family:system-ui,sans-serif}
  /* narrow (a phone, or a small grid cell): one column, so every box gets the full width */
  @container (max-width: 520px){
    /* a little smaller than full width, and tighter, so a phone shows it all without much scrolling */
    .x4{--u:calc(100cqw / (var(--w) * 0.68));grid-template-columns:minmax(0,1fr);gap:calc(10 * var(--u))}
    .box{padding:calc(10 * var(--u)) calc(14 * var(--u))}
    .wx .cond{margin-top:calc(8 * var(--u))}
    .wx .now{margin-top:calc(8 * var(--u))}
    .row + .row{margin-top:calc(10 * var(--u))}
    .hw{margin-top:calc(8 * var(--u))}
    /* each row's cells run on one line and wrap, instead of one cell per line */
    .grid{grid-template-columns:auto minmax(0,1fr);row-gap:calc(8 * var(--u))}
    .grid .cells{display:flex;flex-wrap:wrap;gap:0 calc(18 * var(--u))}
  }
`;

class CivicDisplayCard extends HTMLElement {
  static getConfigForm() {
    return {
      schema: [
        { name: "entity", required: true, selector: { entity: { filter: { integration: "civic_display", domain: "image" } } } },
        { name: "theme", selector: { select: { mode: "dropdown", options: [
          { value: "paper", label: "Paper (white, like the screen)" },
          { value: "dashboard", label: "Dashboard (your theme's colors)" }] } } },
      ],
      computeLabel: (s) => ({ entity: "Screen (its Picture entity)", theme: "Colors" })[s.name],
    };
  }

  static getStubConfig(hass) {
    const mine = Object.values(hass?.entities || {}).filter((e) => e.platform === "civic_display");
    const pick = mine.find((e) => e.translation_key === "picture") || mine.find((e) => e.entity_id.startsWith("image.")) || mine[0];
    return { entity: pick ? pick.entity_id : "", theme: "paper" };
  }

  setConfig(config) {
    if (!config || !config.entity) throw new Error("Pick the screen's Picture entity.");
    const theme = config.theme || "paper";
    if (!["paper", "dashboard"].includes(theme)) throw new Error("theme must be paper or dashboard");
    const changed = !this._config || this._config.entity !== config.entity;
    this._config = { ...config, theme };
    if (changed) { this._key = null; this._data = null; this._error = null; }
    if (this._hass) this._maybeFetch(); else this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._maybeFetch();
  }

  getCardSize() { return 7; }
  getGridOptions() { return { columns: 12, min_columns: 4, rows: "auto" }; }

  connectedCallback() {
    loadFont();
    // the big temperatures shrink to fit their column (e.g. 100° next to -10°), again on every resize
    if (!this._ro && window.ResizeObserver) this._ro = new ResizeObserver(() => this._fitBig());
    this._ro?.observe(this);
    document.fonts?.ready.then(() => this._fitBig());
  }

  disconnectedCallback() { this._ro?.disconnect(); clearTimeout(this._retry); }

  _fitBig() {
    for (const el of this.shadowRoot?.querySelectorAll(".t.big") || []) {
      el.style.fontSize = "";
      const room = el.clientWidth, need = el.scrollWidth;
      if (need > room && room > 0) el.style.fontSize = `${parseFloat(getComputedStyle(el).fontSize) * room / need * 0.98}px`;
    }
  }

  // Ask again when the screen draws a new picture. A Picture entity's state is the time of its
  // last drawing; its attributes (a token HA renews every 5 minutes) don't matter here.
  _maybeFetch() {
    if (!this._config || !this._hass) return;
    const st = this._hass.states?.[this._config.entity];
    const key = st ? `${st.entity_id}|${st.state}` : `missing|${this._config.entity}`;
    if (key === this._key) return;
    this._key = key;
    this._fetch();
  }

  async _fetch() {
    const asked = this._key;
    try {
      const res = await this._hass.callWS({ type: "civic_display/card", entity_id: this._config.entity });
      if (asked !== this._key) return;   // a newer answer is on its way
      this._data = res;
      this._error = null;
    } catch (err) {
      if (asked !== this._key) return;
      this._error = err?.message || String(err);
      clearTimeout(this._retry);   // try again in 30 s (a dropped connection, a reload in progress)
      this._retry = setTimeout(() => { if (this._key === asked) { this._key = null; this._maybeFetch(); } }, 30000);
    }
    this._render();
  }

  _t(styles, item, text, cls = "") {
    const s = styles[item] || { size: 18, style: "plain", grey: 0 };
    const st = String(s.style || "plain");
    const grey = Math.max(0, Math.min(255, Number(s.grey) || 0));
    const c = this._config.theme === "paper" ? `rgb(${grey},${grey},${grey})`
      : (grey > 40 ? "var(--secondary-text-color)" : "var(--primary-text-color)");
    return `<div class="t ${cls}" style="--s:${Number(s.size) || 18};--b:${st.includes("bold") ? 700 : 400};` +
      `--i:${st.includes("italic") ? "italic" : "normal"};--c:${c}">${text}</div>`;
  }

  _render() {
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    const theme = this._config?.theme || "paper";
    const head = `<style>${STYLE}</style><ha-card class="${theme}">`;
    const card = this._data?.card;
    if (this._error || !card || card.version !== MODEL_VERSION) {
      const msg = this._error ? `Civic Display: ${esc(this._error)}`
        : card ? "Civic Display: this card and the integration are different versions. Reload the page."
        : this._data ? `Civic Display: ${esc(this._data.name)} hasn't drawn a picture yet.` : "Civic Display: loading…";
      this.shadowRoot.innerHTML = `${head}<div class="msg">${msg}</div></ha-card>`;
      return;
    }
    const S = card.styles || {};
    const w = card.words || {};
    const t = (item, text, cls) => this._t(S, item, esc(text), cls);
    const [cw, ct] = (card.columns || [1, 1]).map((v) => Math.max(1, Number(v) || 1));
    const status = w.status ? this._t({ status: { ...S.status, ...(w.status_style ? { style: w.status_style } : {}),
      ...(w.status_grey != null ? { grey: w.status_grey } : {}) } }, "status", esc(w.status)) : "";
    const wx = w.weather || {};
    const trains = (w.trains || []).map((r) => {
      const lines = [t("train_status", r.status)];
      if (r.type) lines.push(t("train_type", r.type));
      if (r.detail) lines.push(t("train_detail", r.detail));
      if (r.notice) lines.push(t("train_notice", r.notice));
      return `<div class="row">${t("train_letter", r.line, "letter")}<div class="lines">${lines.join("")}</div></div>`;
    }).join("");
    const rows = w.grid || [];
    const n = Math.max(1, ...rows.map((r) => r.cells.length));
    const grid = rows.map((r) => {
      const cells = r.cells.map((c) => {
        if (c.value == null) return `<div class="cell"></div>`;   // no entity for it: keep the column
        const base = S[c.item] || { size: 18, style: "plain", grey: 0 };
        const label = this._t(S, c.item, esc(`${c.label}: `), "lbl");
        const value = this._t({ v: { ...base, style: c.style, grey: 0 } }, "v", esc(c.value), "val");
        return `<div class="cell">${label}${value}</div>`;
      }).join("");
      return `${t(`${r.row}_label`, r.label)}<div class="cells">${cells}</div>`;
    }).join("");
    this.shadowRoot.innerHTML = `${head}
      <div class="x4" style="--w:${Number(card.width) || 800};--cols:minmax(0,${cw}fr) minmax(0,${ct}fr)">
        <div class="hdr">${t("date", w.date)}${status}</div>
        <div class="box wx">
          <div class="hl">${t("high_label", "High")}${t("low_label", "Low")}${t("high", wx.high, "big")}${t("low", wx.low, "big")}</div>
          ${t("condition", wx.condition, "cond")}${t("rain", wx.rain)}${t("now", wx.now, "now")}
        </div>
        <div class="box trains">${trains}${w.headway ? t("headway", w.headway, "hw") : ""}</div>
        ${rows.length ? `<div class="box grid" style="--n:${n}">${grid}</div>` : ""}
      </div></ha-card>`;
    this._fitBig();
  }
}

if (!customElements.get(CARD)) customElements.define(CARD, CivicDisplayCard);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === CARD)) {
  window.customCards.push({ type: CARD, name: "Civic Display", preview: false,
    description: "The screen's words as a live text card, in the screen's font.",
    documentationURL: "https://github.com/BetaNYC/civic-display#on-a-dashboard" });
}
