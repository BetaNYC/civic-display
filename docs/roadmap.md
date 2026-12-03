# Roadmap

**Last revised:** 2026-12-03

Civic Display grows in phases. A phase is a set of features that ship together.
This page says what each phase holds, so "Phase 1" in the changelog or a code
comment has a meaning you can look up. Plans can change. To ask for something,
[open an issue](https://github.com/BetaNYC/civic-display/issues).

## Done

- **Phase 1 (0.1.0): Home Assistant draws the picture.** It draws and serves the
  picture, takes the X4's wake reports, tells the X4 when to wake next, and maps
  your own entities to fixed places on the screen (weather, transit, train gaps,
  and a today/tomorrow grid).
- **Phase 2 (0.2.0): the layout editor.** A drag-and-drop editor in Home
  Assistant's sidebar, with the real picture as the preview, Save, and Undo.

## Built, not yet released

- **0.3.0 and X4 app 0.6.0: the wake log.** The X4 sends its own diary with each
  report, and a Last picture download sensor shows whether it woke even when
  reports go missing.
- **0.4.0: dashboards and phone widgets.** An Upright picture entity, the Civic
  Display card (live text in the screen's font), and three one-line text sensors
  for phone widgets.

## Next

- **Phase 3: widgets.** Today the screen has fixed places for fixed kinds of
  data. Widgets would let you add, remove, and pick the entity for each item in
  the editor, so a screen can show something other than the kitchen layout. The
  editor would then also let you add and remove items.
- **Phase 4: built-in data feeds.** Today every value comes from an entity you
  already have. Phase 4 would let Civic Display read a few public sources
  itself, so a new user needs fewer other integrations.

## Open checks on the device

- **Does the X4 accept a wake time sent late?** App 0.5.0 sets its own wake time
  first, then the one Home Assistant sends back. If the X4 ignores the late one,
  nothing breaks; the app's own time still holds. This has not been tested on a
  device yet.
- **Does the X4 show all 4 grays?** The picture uses 4 levels of gray, the most
  the panel can show. We have not yet checked on a device whether it draws all 4
  or turns some into black and white.
- **Does the X4 skip unchanged pictures?** The picture URL supports this (an
  ETag and a "304 Not Modified" reply), which would save battery. We have not
  checked whether the X4 uses it.
