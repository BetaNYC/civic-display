# What we learned on the X4

**Last revised:** 2026-12-22

These are the lessons behind the X4 app's rules. Each one cost a broken build or
a blank screen before we understood it. The numbers (KD-12 and so on) come from
the project's original lessons log. Code comments cite them, so a comment like
`-- KD-19` points here. Lessons about one household's own setup were left out,
so the numbering has gaps.

"Host" means the X4's own software that runs the app. These were seen on the X4
firmware of November 2026.

## The rules

| Lesson          | Rule                                                                |
| --------------- | ------------------------------------------------------------------- |
| [KD-12](#kd-12) | A Lua local function can't be used above the line that defines it.  |
| [KD-13](#kd-13) | Send one network request at a time.                                 |
| [KD-14](#kd-14) | Set `interval_sec` equal to `net_interval_sec` in the app manifest. |
| [KD-15](#kd-15) | Use USB mode to move builds and logs.                               |
| [KD-16](#kd-16) | A `200` status is not proof the file was saved.                     |
| [KD-17](#kd-17) | Test the screen where it will hang. Metal blocks Wi-Fi.             |
| [KD-18](#kd-18) | Give every app its own name and icon.                               |
| [KD-19](#kd-19) | Keep network callbacks tiny.                                        |
| [KD-23](#kd-23) | After every install, check that it took.                            |
| [KD-24](#kd-24) | No reports can mean no network, not no wake.                        |
| [KD-26](#kd-26) | 3 Wi-Fi failures in a row cut the network until the power button.  |

## The lessons

### KD-12

**A Lua local function can't be used above its definition.** One build crashed
with "App error, closed" because a download callback called a logging function
that was defined 19 lines lower. Lua read the name as an empty global. The lint
passed anyway. `x4-app/bundle.py` now fails the build when a local function is
called above its definition.

### KD-13

**The X4 answers one network request at a time.** Builds that sent the picture
download and the battery report together got only one answer back: sometimes the
picture, sometimes the report, never both. The app now chains them. It downloads
the picture, then sends the report.

### KD-14

**`interval_sec` and `net_interval_sec` should match.** With different values
(600 and 180) no lock-screen session ran at all. With both set the same,
sessions ran at lock and on the timer. Other X4 apps that work use equal values
too. It is the only manifest difference we found, so we can't say for sure it
was the cause, but the rule costs nothing.

### KD-15

**USB mode beats taking the card out.** In USB mode the X4 shows up as a drive,
so builds and logs move without opening the case.

### KD-16

**A 200 is not a saved file.** The host's download call often answered `200`
with `saved=false`, so the picture never changed even though the timer woke on
time. We blamed the timer first. The app now logs each step (sent, status,
saved, bytes), and when the save fails it writes the response body itself.

### KD-17

**A steel door kills the X4's Wi-Fi.** Mounted on a steel fridge door, the X4
showed "Not connected" even in Settings. Moved off the metal, it joined at once.
Test a radio device where it will live, not on a desk, and mount it off metal
with a spacer or in a different spot.

### KD-18

**Two apps with the same icon get confused.** While removing an old app, the one
that had to stay was uninstalled too, because both looked alike. The screen kept
showing its last picture, so nothing looked wrong for hours. Give each app its
own icon and name. After uninstalling anything, check that `XTApps/disp<name>/`
still exists for the app that must stay.

### KD-19

**Network callbacks have a time budget.** One build read a 57 KB picture back
and wrote it again inside the download callback, then started the next request
there too. The host killed it: "App timed out and closed." Keep callbacks tiny.
Save the download straight to a slot file, flip a pointer file, and start the
next step with `ctx:after`, outside the callback.

### KD-23

**After every install, check it.** Twice, a "bug" turned out to be an app that
was never installed, or had been removed. The code was fine both times. Check in
USB mode that `XTApps/disp<name>/` exists, and check that the first report in
Home Assistant carries the new app version.

### KD-24

**No reports can mean no network, not no wake.** Home Assistant showed no
reports for hours. The X4's own log (`wakes.txt`) showed it still woke on time
every 10 minutes, but the host had given the lock screen no network
(`lock.net=false`). When reports stop, read `wakes.txt` before blaming the
timer, the app, or Wi-Fi. The app logs `lock.net` on every wake.

### KD-26

**Three Wi-Fi failures in a row cut the lock screen off until the power
button.** This is the most likely cause of KD-24, and it is documented host behavior:
XTApp docs section 15, "`ctx.lock.net`", says it is false for every later
session once "Wi-Fi has failed to connect 3 times in a row during this lock
period", until the user leaves the lock screen with the power key. On
2026-12-21 to 22 (firmware 20261218, app 0.6.0) the X4 woke on time all night
but every wake from about 22:30 had `lock.net=false`, which fits this rule. (The
docs list other reasons for `lock.net=false` too: a wake that came early, or a
battery under 20%. Neither fits a whole night at 67%.) The router saw no address
requests. Opening the app at 06:26 brought the network back at once. App 0.6.1
notices 3 such wakes in a row, wakes hourly instead and draws a note asking for
the power button, or for a charger when the battery is under 20%. The note is
turned to read the same way up as the picture. Quick retries (0.7.x) use up the 3 tries faster.
On 2026-12-22 evening it happened again with 0.6.1 installed: the 20:29 wake
got no answer, `lock.net` was false from 20:39, and the note appeared at
20:50. The power button brought the network back. Lesson for the note: its
layer was asked for 760 pixels wide and showed only about 480, so keep layers
no wider than the screen's short side until the docs say otherwise.
