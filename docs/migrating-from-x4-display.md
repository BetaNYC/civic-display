# Moving from x4-display

**Last revised:** 2026-11-29

x4-display, the private Mac-based setup this project grew out of, drew the
picture on a Mac (a `launchd` job every 2 minutes), copied it into Home
Assistant's `www/` folder, and ran its own layout editor on port 8767. Civic
Display does all three inside Home Assistant. The picture is the same, because
the renderer was ported item for item and tested to give the same bytes for the
same data.

## Steps

1. **Back up Home Assistant** (Settings → System → Backups).
2. **Install Civic Display** (README → Install) and restart.
3. **Add a screen** with the same settings you published with: 800 × 480, turned
   the way your X4 hangs, PNG, 4 grays (and crisp, if you used `CRISP=1`).
4. **Bring your layout.** Paste your `render/<name>.layout.json` under Configure
   → Layout and data sources, and add a `sources` block that names the entities
   your old renderer read (README → Which entities go where).
   `examples/kitchen-nyc.layout.json` shows the shape. A layout that still says
   `"font": "helvetica"` is refused: set `"atkinson"`.
5. **Check the picture** in the screen's image entity, or open Civic Display in
   the sidebar. It should match the old one, except the battery, which appears
   after the X4's first report to the new webhook.
6. **Build and install X4 app 0.5.0** with the new picture and webhook URLs
   (README → The X4 app). It keeps the same app id, so it installs over 0.4.x.
   Check that **App version** shows 0.5.0 after the first wake.
7. **Run both for a day** if you like. The old job keeps writing its file, but
   the X4 now reads from Civic Display.
8. **Stop the Mac jobs.** Turn them off rather than deleting them, so you can go
   back:

   ```sh
   launchctl bootout gui/$(id -u)/<publisher label>
   launchctl disable gui/$(id -u)/<publisher label>
   launchctl bootout gui/$(id -u)/<layout editor label>
   launchctl disable gui/$(id -u)/<layout editor label>
   ```

9. **Later, tidy Home Assistant:** the old `www/` picture and any package that
   only fed the old telemetry webhook are no longer used. Remove them when
   you're sure.

## What changes

|               | x4-display                             | Civic Display                                                            |
| ------------- | -------------------------------------- | ------------------------------------------------------------------------ |
| Who draws     | a Mac, every 2 min                     | Home Assistant, every 2 min and soon after a change                      |
| Picture URL   | `/local/x4/<name>.jpg` (public, fixed) | `/api/civic_display/<token>/image.png` (secret token, home network only) |
| Wake report   | your own webhook + template sensors    | built in: battery, last report, overdue, lost reports, app version …     |
| Layout editor | port 8767 on the Mac                   | Civic Display in the sidebar, admin only                                 |
| Next wake     | built into the app                     | set in Home Assistant (Configure → Picture and timing)                   |
| Font          | Atkinson or Helvetica                  | Atkinson Hyperlegible (bundled)                                          |
