# What's changed

This page lists the changes to Civic Display that someone using it would notice:
new features, changes to the picture, and fixes. Newest first. The technical
record is [CHANGELOG.md](CHANGELOG.md).

- **History begins:** 2026-11-29, the first public version. It grew out of a
  private setup that drew the same picture on a Mac.
- **How a change reaches you:** update the integration (in HACS, or by copying
  the folder) and restart Home Assistant. Changes to the X4 app need a new build
  and install on the X4.

To report a bug or ask for a feature,
[open an issue on GitHub](https://github.com/BetaNYC/civic-display/issues).

## Not yet released: Version 0.4.0, the screen on your dashboards and phone

- **Tags:** New
- **What changed:** Three new ways to see the screen away from the kitchen. An
  **Upright picture** entity shows the picture the right way up on any
  dashboard. The **Civic Display card** shows the same words as live text in the
  screen's font, and stacks to one column on a phone. Three **text sensors**
  (weather, trains, today) say the same in one line each, for the Home Assistant
  app's phone widgets, which show text, not pictures.
- **Who it affects:** Anyone who wants the screen on a dashboard or a phone. The
  X4's picture does not change.

## Not yet released: Version 0.3.0 and X4 app 0.6.0, a wake log

- **Tags:** New, Fix
- **What changed:** The X4 now sends the last lines of its own diary with each
  report, and Home Assistant keeps them in a **Wake log** sensor. A **Last
  picture download** sensor shows when the screen last fetched its picture, even
  when its reports go missing. An example alert for a screen that stops checking
  in is in `docs/examples/overdue-alert.yaml`.
- **Fixed:** On app 0.5.0, wake reports could go missing with no trace. The app
  now asks for more time before it reports, and writes each try to its diary.
- **Who it affects:** Everyone. The wake log needs X4 app 0.6.0.

## 2026-11-29: Version 0.2.0, a layout editor inside Home Assistant

- **Tags:** Editor, Fix
- **What changed:** A **Civic Display** page in Home Assistant's sidebar lets an
  admin move and restyle everything on the screen by dragging, with the real
  picture as the preview. It works from the Home Assistant phone app. Save sends
  it to the screen; Undo puts the last layout back. Sample text shows the
  longest messages each spot is likely to get, so you can check nothing overlaps
  on a bad day.
- **Fixed:** Configure → Picture and timing showed an empty "Error" box and
  could not be opened.
- **Who it affects:** Everyone. Before, changing the layout meant editing JSON
  text by hand.

## 2026-11-29: Version 0.1.0, Home Assistant draws the picture

- **Tags:** New
- **What changed:** Home Assistant now draws the screen's picture itself and
  serves it to the X4: weather, two transit lines, and a today/tomorrow strip
  for parking, trash, and schools. No other computer is needed. The X4 reports
  its battery and wake times back, so Home Assistant can warn when a screen
  stops checking in.
- **Who it affects:** New users. It goes with X4 app 0.5.0.
