# Architecture

**Last revised:** 2026-11-29 · Version 0.2.0 (Phase 2: the layout editor; phases
are explained in [the roadmap](roadmap.md))

Home Assistant draws each screen's picture and serves it. The X4 wakes,
downloads the picture, shows it, posts a wake report, and sleeps. The X4 talks
only to Home Assistant (HA). It holds no password or HA token, only two long
random URLs.

## System diagram

Solid arrows show which way data moves; dashed arrows only start something.

```mermaid
flowchart LR
  subgraph ha["Home Assistant"]
    direction TB
    ents["Your entities<br/>(weather, transit, city services)"]
    disp["Civic Display<br/>one entry per screen"]
    view["Picture URL<br/>/api/civic_display/&lt;token&gt;/image.png"]
    hook["Webhook<br/>/api/webhook/&lt;id&gt;"]
    tele["Telemetry entities<br/>battery, last report, overdue …"]
  end
  subgraph x4["Xteink X4"]
    app["Lock-screen app"]
  end
  ents -- "states, hourly forecast" --> disp
  disp -- "PNG/JPEG" --> view
  view -- "download on wake" --> app
  app -- "wake report" --> hook
  hook --> tele
  hook -- "{ok, next_s}" --> app
  ents -. "state change (debounced)" .-> disp
```

_Diagram drafted with Claude Code and reviewed by a person._

## The pieces

| File                                        | Home Assistant? | What it does                                                                                                                                                                                                 |
| ------------------------------------------- | --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `renderer.py`                               | no              | `words(layout, data, now)` (every word on the screen), then `render(layout, data, now, options) -> (bytes, boxes)`; `render_all` also returns the upright copy. Draws the 800×480 landscape picture with Pillow, turns it, reduces the grays, and encodes PNG or JPEG. Ported from x4-display's `render/kitchen.py`. |
| `sources.py`                                | no              | Turns HA states into small fixed shapes per slot (`Weather`, `TransitRow`, `Headway`, `GridCell`). Also `watched_entities()` and made-up sample data.                                                        |
| `card.py`                                   | no              | The dashboard card's data: `renderer.words()` plus the layout's sizes, styles, grays, and column split. `lines()`: the same words as one line each, for the text sensors. |
| `layout.py`                                 | no              | Checks a layout before it is saved or drawn; loads the bundled example.                                                                                                                                      |
| `schedule.py`                               | no              | Parses the wake schedule and computes `next_s`.                                                                                                                                                              |
| `telemetry.py`                              | no              | Parses a wake report; keeps the last report, seq gaps (lost reports), and the overdue math.                                                                                                                  |
| `display.py`                                | yes             | One screen at run time: gathers states and forecasts on the event loop, draws in the executor, keeps the last good picture, and answers the webhook.                                                         |
| `http.py`                                   | yes             | The picture URL view.                                                                                                                                                                                        |
| `sensor.py`, `binary_sensor.py`, `image.py` | yes             | The entities, all on one HA device per screen.                                                                                                                                                               |
| `config_flow.py`                            | yes             | Add a screen; options menu (settings, layout, show URLs, and new secrets).                                                                                                                                   |
| `websocket.py`                              | yes             | The layout editor's commands (screens, layout, preview, save, undo; admin only) and the card's `card` command (any signed-in user with read access).                                                                                                                      |
| `frontend/civic-display-panel.js`           | —               | The layout editor page (a plain web component, no build step).
| `frontend/civic-display-card.js`            | —               | The dashboard card, `custom:civic-display-card` (a plain web component, no build step).                                                                                                                                               |
| `brand/`                                    | —               | The integration's icon (Home Assistant 2026.3+ reads it from here).                                                                                                                                          |
| `x4-app/`                                   | —               | The X4 Lua app and its build script.                                                                                                                                                                         |

The pure files never import Home Assistant, so
`python3 -m unittest discover -s tests` runs with only Pillow. The tests load
them without running `__init__.py` (`tests/_pkg.py`).

## When a picture is drawn

1. **Floor timer:** every `refresh_min_s` (default 120 s).
2. **On change:** when any entity in the layout's `sources` changes, after
   `debounce_s` (default 5 s) of quiet.
3. **At start-up:** once.

Each time: read states (`hass.states`), call `weather.get_forecasts` (hourly;
daily too when high/low aren't mapped to sensors) with `return_response`, then
draw in the executor. Only one drawing runs at a time. If anything fails, the
last good picture stays and one warning is logged (and one "works again" line
when it recovers). A slot whose entities are missing draws its "?" form; the
rest of the picture still draws.

## The layout editor

A sidebar page, `/civic-display`, registered with `panel_custom` and
`require_admin=True`. Its JavaScript is served from `/civic_display_static/`
(public, no secrets in it; the version in its URL changes when the file
changes). The page talks to Home Assistant only over its websocket, as the
signed-in user:

| Command                 | Sends                                    | Gets back                                   |
| ----------------------- | ---------------------------------------- | ------------------------------------------- |
| `civic_display/screens` | —                                        | every loaded screen: `entry_id`, `name`     |
| `civic_display/layout`  | `entry_id`                               | the saved layout, `has_prev`                |
| `civic_display/preview` | `entry_id`, `layout`, `sample` (0, 1, 2) | the picture as a data URL, `boxes`, `bytes` |
| `civic_display/save`    | `entry_id`, `layout`                     | the saved layout, `has_prev`                |
| `civic_display/undo`    | `entry_id`                               | the layout put back, `has_prev`             |

## The dashboard card

`frontend/civic-display-card.js` is loaded on every dashboard with
`frontend.add_extra_js_url`, so nobody adds a resource by hand. The font files
are served from `/civic_display_fonts/` (public; SIL OFL). The card asks
`civic_display/card` with the screen's Picture entity (any of its entities works) and gets back what the last
drawing said: the words from `renderer.words()` plus the layout's sizes,
styles, grays, and the weather/trains column split (`card.py`). It asks again
only when that entity's state changes, which for the Picture entity means a new
drawing (not when its access token is renewed), and 30 seconds after an error. The command is not admin only, because dashboards are for everyone in
the house. It checks read access to the entity it is given and sends only words
already on the screen.

The card is not a copy of the picture. It reflows: two columns when wide, one
when narrow (under 520 px), and the big temperatures shrink to fit their column.

Every command is `require_admin`. A non-admin can't see the page or call the
commands.

- **Preview** draws with the real renderer and the screen's own options, only
  not turned, so the preview is what the X4 shows. Sample 1 and 2 use
  `sources.sample()` (made-up longest-likely text, battery 15%, and the longest
  date). The `boxes` are where each item landed, so the page can draw tap areas
  over the picture.
- **Save** runs `layout.apply_edit()`: it takes only `texts`, `boxes`,
  `spacing`, `values_style`, and `font` from the editor, keeps everything else
  (`sources`, `clock`) from the saved layout, and refuses added or removed
  items. It then draws once with live data and refuses the save if that fails.
  It writes the entry's options (`layout`, and the old one as `layout_prev`);
  the entry reloads and draws at once.
- **Undo** swaps `layout` and `layout_prev`, so pressing it again is a redo.

## The picture URL

`GET /api/civic_display/<device_token>/image.png` (or `image.jpg`; either name
serves the screen's configured format with the matching `Content-Type`).

- `requires_auth = False`. The token is `secrets.token_urlsafe(32)`, kept in the
  config entry, and can be replaced from the options flow; the old URL then 404s
  at once.
- An unknown token, another file name, or (with **home network only** on) a
  caller that fails HA's own local test gets **404**. It is the same local test
  webhooks use. The caller must not come through Nabu Casa and must have a
  loopback, private, or link-local address. Tailscale IPv4 counts as outside;
  Tailscale IPv6 and subnet-route traffic count as inside.
- `Cache-Control: no-cache`. `ETag` = SHA-256 of the bytes; a matching
  `If-None-Match` gets **304**. With the clock on, almost every picture differs,
  so 304s are rare.
- Before the first picture is drawn, the URL answers **503**, and the X4 keeps
  its last picture.

## The wake report (webhook)

The X4 POSTs JSON after each download:
`percent, charging, voltage_mv, temperature_c, reason, seq, version, next_s, fetch_status, fetch_ms, saved_bytes, device_time`
(all optional). The webhook is registered with `local_only=True` and POST only.

Reply: `{"ok": true, "next_s": N}`. HA answers **200 with an empty body** for an
unknown webhook id, a refused caller, or a handler error, so "no `next_s` in the
reply" means "not stored; use the built-in schedule". A body that isn't a JSON
object gets 400.

Each report updates the entities, fires `civic_display_report` (the report
fields plus `entry_id`, `name`, `received`), writes the app version to the
device's `sw_version`, and saves the telemetry to HA storage
(`.storage/civic_display.<entry_id>`) so Overdue and Lost reports survive
restarts.

### Entities per screen

| Entity             | Type                            | From                                         |
| ------------------ | ------------------------------- | -------------------------------------------- |
| Battery            | sensor, battery, %              | `percent`                                    |
| Charging           | binary_sensor, battery_charging | `charging`                                   |
| Battery voltage    | sensor, mV, diagnostic          | `voltage_mv`                                 |
| Temperature        | sensor, °C, diagnostic          | `temperature_c`                              |
| Last report        | sensor, timestamp               | time received                                |
| Last download time | sensor, ms, diagnostic          | `fetch_ms`                                   |
| Download status    | sensor, diagnostic              | `fetch_status` (`-1` = no answer)            |
| Bytes saved        | sensor, bytes, diagnostic       | `saved_bytes`                                |
| Next wake          | sensor, s, diagnostic           | `next_s` the app reported                    |
| Wake reason        | sensor, diagnostic              | `reason`                                     |
| App version        | sensor, diagnostic              | `version`                                    |
| Lost reports       | sensor, total                   | gaps in `seq`                                |
| Overdue            | binary_sensor, problem          | on when now − last report > `next_s` + grace |
| Picture            | image                           | the picture being served                     |
| Upright picture    | image                           | the same picture, not turned (for dashboards) |

## The wake schedule

The X4 app has a built-in table (since 0.4.3). Home Assistant has the same table
as its default, editable in the options. Both follow the app's rule, which uses
the current part's interval but never jumps past the next switch time. Then HA
snaps the answer down to a value that divides the hour (30, 60, 120, 180, 240,
300, 600, 900, 1200, 1800, or 3600 s), because the X4 host lines wakes up on
multiples of the interval.

App 0.5.0 sets the built-in value first (as before), then, after the report,
sets HA's `next_s` in its own step. If the host ignores a late `set_interval`,
nothing is lost. This has **not yet been tested on a device** (see
[the roadmap](roadmap.md#open-checks-on-the-device)).

## Rules from the device

Each rule has a lesson behind it, with the story in
[What we learned on the X4](x4-device-lessons.md). The KD numbers match that
page.

- **One network request at a time** (KD-13): picture first, then the report,
  chained.
- **Small network callbacks** (KD-19): save the download straight to a slot
  file, flip a pointer; read the tiny webhook reply only; next step with
  `ctx:after`.
- **`interval_sec` equals `net_interval_sec`** in the manifest (KD-14).
- **A local Lua function can't be used above its definition** (KD-12):
  `x4-app/bundle.py` fails the build if it is.
- **After every install, check it** (KD-23): the first report should carry the
  new version.
- Pictures: gray only, 480×800, never over 1024 px a side; PNG at 4 grays is
  about half the size of full gray.

## Layout format

The x4-display kitchen layout format, unchanged: `font`, `boxes` (`weather`,
`trains`, `311`), `texts` (positions, `size`, `style`, `grey`, `lines`),
`spacing.train_rows`, and `values_style`. Added: `sources` (above) and `clock`
(`show`, `format`, `prefix`, `stale_after_min`, `stale_style`). See
`examples/kitchen-nyc.layout.json`. A layout without `sources` still draws;
every slot shows its "?" form.

## Decisions

We made these choices where the specs left room, and each time we picked the
simplest option.

1. **Fixed slots in Phase 1.** `sources` is keyed by slot (`weather`, `transit`,
   `headway`, `status_grid`), each with its `kind` and `method: "entities"`.
   Widgets come later ([roadmap](roadmap.md), Phase 3).
2. **Layout lives in the config entry's options**, edited as JSON in the options
   flow or with the editor. Undo keeps one earlier layout in the same options
   (`layout_prev`), not in a separate `Store` as the editor's plan first
   suggested: one place to back up, and Home Assistant's own backups cover it.
3. **Weather source** = one `weather.*` entity, plus optional
   `high`/`low`/`condition`/`now` sensor overrides, so existing template sensors
   can be used as they are (the first step in moving from the older setup).
4. **Battery in the header** comes from the screen's own telemetry, not from a
   source.
5. **Missing values draw `?`.** `unknown`/`unavailable` show `?` instead of the
   raw word. A transit line with no data shows "No data" (before: "Not normal").
   A disrupted line with no type skips the type line (before: "None"). A failed
   forecast shows "Rain: ?" (before: the whole picture failed).
6. **Headway** needs at least two readable arrivals (before: all three).
   `threshold_min` (default 12) sits in the headway source.
7. **`next_s` is snapped to divide the hour.** At 5:22 HA says 300, where the
   app's own rule says 480.
8. **Overdue grace default 120 s**, not 60: a wake can spend up to 45 s on the
   download before it reports.
9. **Either file name** (`image.png`, `image.jpg`) serves the configured format,
   so changing format doesn't break the X4's URL. The `Content-Type` always
   matches the bytes.
10. **Blank guard** is in: a picture with no dark pixels is refused and the last
    good one stays.
11. **Telemetry is saved to HA storage**; the sensors are also `RestoreSensor`s,
    used only if that storage is empty.
12. **Wake reason is a text sensor**, not an enum: the host may report words
    other than `first`, `timer`, `app`, `button`.
13. **Clock** lives in the layout's `clock` block; formats `12h` and `24h` only
    (an `ha` option would need a user's profile setting, which a server-side
    drawing can't read). `when_stale` uses the oldest `last_reported` among the
    mapped entities.
14. **Secrets**: both the device token and the webhook id can be replaced from
    the options flow. The URLs are shown after setup and under "Show the X4's
    URLs", never as entity attributes (those go to the recorder).
15. **Helvetica is gone.** A layout asking for it is refused (Atkinson is the
    only bundled family).
16. **The X4 app keeps its id** (`disp<name>`), so 0.5.0 installs over 0.4.3.
    Its picture and webhook URLs come from `x4-app/local.json`, never from git.
17. **Generated Lua** (`x4-app/index.lua`, `lockscreen.lua`) is not committed;
    `bundle.py` makes it at build time.
18. **Sample data is generic**: lines "A" and "B", made-up text, no real places.
19. **The editor is a sidebar page, not a dashboard card.** A page needs no
    dashboard setup, and `require_admin` keeps it from other household accounts.
    A card may come with widgets ([roadmap](roadmap.md), Phase 3).
20. **The editor can't change which entities feed the screen.** Mapping entities
    stays in Configure → Layout and data sources, so a slip of the finger can't
    point the screen at the wrong sensor.
21. **No build step for the editor.** One plain JavaScript file, so anyone can
    read and change it without Node tooling.
22. **The preview uses the same draw call as the screen**, with only `rotate`
    changed to `none`, so there is no separate preview renderer that could
    drift.
