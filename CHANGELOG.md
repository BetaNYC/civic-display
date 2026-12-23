# Changelog

Newest first. Integration versions are
`custom_components/civic_display/manifest.json`; app versions are
`x4-app/manifest.json`.

## Unreleased: X4 app 0.6.1 (Wi-Fi lockout note)

Not yet released. See KD-26.

- The X4's own software stops giving the lock screen any network once Wi-Fi has
  failed 3 times in a row, until someone presses the power button. The timer
  keeps waking; each wake just has no Wi-Fi. Seen overnight 2026-12-21 to 22.
- After 3 wakes in a row with no network, the app wakes hourly instead (saves
  battery: no wake can get a picture until the power button is pressed) and draws
  a note along the picture's bottom edge, turned the same way up as the picture:
  "No Wi-Fi since HH:MM. Press the power button to fix it." With the battery
  under 20% and not charging, it asks for a charger instead. Pressing the power
  button starts the count over.
- The wake log line adds `nonet=` (wakes in a row with no network). `nonet.txt`
  and `nonet_at.txt` on the X4 keep the count between wakes.
- Tested on the kitchen X4 on 2026-12-22: 3 wakes with no network (20:39,
  20:40, 20:50), then hourly wakes and the note, turned the right way. The power
  button cleared it and the next wake got the picture. Known flaw: the note's
  box is cut off at about 480 pixels, so its right edge is missing. The text
  fits. Likely cause: a layer can't be wider than the screen's 480. Fix planned:
  a narrower box.

## Unreleased: dashboards (integration 0.4.0)

Not yet released. Builds on 0.3.0 below.

- **Upright picture** entity: the same picture, not turned, so it reads the
  right way up on a dashboard and in the tap pop-up. No styling tricks needed.
- **Civic Display card** (`custom:civic-display-card`): the screen's words as a
  live text card in the screen's font. Sizes, bold and grays come from the
  layout. Two columns when wide, one on a phone. Loads by itself; no resource
  to add. Colors: `paper` (white, like the screen) or `dashboard`.
- **Weather line, Trains line, Today line** sensors: the screen's words as one
  line of text each, for phone widgets (the Home Assistant app's widgets show
  text, not pictures). Today carries tomorrow as an attribute. They replace
  hand-made template helpers.
- The renderer now builds every word first (`words()`) and draws from that, so
  the picture and the card can't disagree. The X4's picture is unchanged, byte
  for byte.

## Unreleased: integration 0.3.0 and X4 app 0.6.0

Not yet released. Found on the first night of app 0.5.0: the X4 sent its
lock-screen reports (its counter went up), but none reached Home Assistant, and
the X4's diary had no line about them.

- **Wake log.** The app sends the last 12 lines of its diary (`wakes.txt`) in
  each report. The integration merges them (each report overlaps the one before;
  a `…` line marks a gap) and keeps 60 lines in a new **Wake log** sensor: the
  newest line as its state, all lines in its `lines` attribute, which is not
  recorded. Reports from older apps are unchanged.
- **Reports leave a trace.** The app now writes `report sent seq=N`,
  `report <status> seq=N`, or `report not sent: <why>` to the diary.
- **More time for the report.** The app asks the X4 for more time before sending
  the report, as it already did before a download.
- **Last picture download** sensor: when the screen last fetched its picture, as
  Home Assistant saw it (with the reply: 200, 304, or 503). It needs no wake
  report, so it still shows whether the screen woke when reports go missing.
- **Example alert** for a screen that stops checking in:
  `docs/examples/overdue-alert.yaml`.

## Integration 0.2.0 — 2026-11-29

Phase 2 ([roadmap](docs/roadmap.md)): the layout editor moves into Home
Assistant.

- **Layout editor** as a sidebar page, **Civic Display**, for admins only. A
  port of x4-display's port-8767 editor, with drag, nudge, size, style, gray,
  wrap lines, grid and snap, Sample 1 and 2 text, Save to screen, and Undo last
  save. The preview is the real renderer's output with the screen's own options.
- **Websocket commands** `civic_display/screens`, `layout`, `preview`, `save`,
  and `undo`, all admin only.
- **The editor can only move things.** It keeps `sources` and `clock` from the
  saved layout and refuses added or removed items. Save refuses a layout that
  doesn't draw with live data.
- **Undo** keeps the layout from before the last save in the entry's options
  (`layout_prev`). Undo swaps the two, so a second Undo is a redo.
- **Narrow screens:** below 1150 px of page width the preview goes on top at
  full width.
- **Icon** shipped in the integration (`brand/`, Home Assistant 2026.3+).
- **Fixed:** Configure → Picture and timing showed an empty "Error". A number
  field had an empty unit, which Home Assistant refuses, so the whole form
  failed.
- **Fixed:** the X4's app version is written to the device without the lookup
  Home Assistant deprecates for 2027.8.
- **Checks on GitHub:** tests, the privacy check, `hassfest`, and the HACS check
  on every push.

## Integration 0.1.0 and X4 app 0.5.0 — 2026-11-29

Phase 1: Home Assistant draws the picture and serves it, so no other computer is
needed.

- **Drawing inside Home Assistant.** The x4-display kitchen renderer, ported to
  a pure function. Same picture, byte for byte, for the same data and time
  (tested against the old renderer). Draws every 2 minutes and 5 seconds after a
  shown entity changes. Keeps the last good picture on any error.
- **Picture URL** per screen with a secret token, home network only by default,
  `no-cache`, ETag, and 304.
- **Telemetry webhook** per screen, answering `{"ok": true, "next_s": N}`.
  Entities: battery, charging, voltage, temperature, last report, last download
  time, download status, bytes saved, next wake, wake reason, app version, lost
  reports, and overdue. Event `civic_display_report`.
- **Image entity** per screen.
- **One config entry per screen**, with an options menu: picture and timing,
  layout and data sources, show the X4's URLs, and make new secrets.
- **Data sources** mapped to your own entities (weather, transit status,
  headway, and today/tomorrow grid). No location in the code.
- **Header clock** optional: always, never, or only when the data is old; 12- or
  24-hour.
- **Atkinson Hyperlegible** bundled (SIL OFL). Helvetica dropped.
- **X4 app 0.5.0:** the URLs come from a local, gitignored build file; uses the
  wake time Home Assistant sends back, if any (set late, guarded); otherwise
  identical to 0.4.3.
