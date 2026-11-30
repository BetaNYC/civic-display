# X4 app

The lock-screen app for the Xteink X4. Each wake it downloads the picture Civic
Display serves, shows it, and posts a wake report to the screen's webhook.
Version 0.5.0.

| File                 | What it is                                                                                                                                                                    |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `src/common.lua`     | Shared code: downloading into the slot not on screen, the wake log (`wakes.txt` on the X4), the report POST, and reading the reply from Home Assistant (HA)                   |
| `src/lock.lua`       | Lock screen: built-in wake schedule, one wake's work, then HA's `next_s` (set late, guarded)                                                                                  |
| `src/app.lua`        | The app when opened: Select = make it the lock screen, Up/Down = refresh now                                                                                                  |
| `bundle.py`          | Joins `common.lua` with each part into `index.lua` and `lockscreen.lua` (the host has no `require`). Fails the build if a local function is used above its definition (KD-12) |
| `build.py`           | Fills in the URLs from `local.json` and packages `dist/x4-<name>.xtapp`                                                                                                       |
| `local.example.json` | Copy to `local.json` (gitignored) and paste the URLs from Home Assistant                                                                                                      |

Build and install: see the main README, "The X4 app".
`python3 x4-app/build.py <name> --dry-run` checks without packaging.

It follows three rules learned on the device: one network request at a time
(KD-13), small network callbacks (KD-19), and `interval_sec` =
`net_interval_sec` (KD-14). The lessons behind them:
[What we learned on the X4](../docs/x4-device-lessons.md).
