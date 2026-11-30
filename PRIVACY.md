# Privacy

**Last revised:** 2026-11-29

This repo is meant to be public. Nothing in it should say where anyone lives or
how to reach their home.

## The rules

- **No location in code, examples or tests.** No home address, district,
  station, stop, route choice, or coordinates. Entity ids in examples are
  placeholders (`sensor.example_*`, `weather.example_home`). Sample text is made
  up.
- **No secrets.** Picture tokens and webhook ids live in Home Assistant's config
  entries and in `x4-app/local.json`, which is gitignored. Built apps (`dist/`,
  `*.xtapp`) carry the URLs and are gitignored too.
- **No home network details.** Use `homeassistant.local` or
  `<home-assistant-address>` in docs.
- **Pictures** in `docs/` are drawn from made-up sample data only
  (`scripts/render-sample.py`), never from a live screen.

## Check it yourself

```sh
python3 scripts/privacy-check.py            # the files as they are now
python3 scripts/privacy-check.py --history  # also every old version
```

It looks for home-network and Tailscale addresses, home-folder paths, emails,
things shaped like secrets (tokens, Home Assistant webhook ids, and Civic
Display picture tokens), and your own **private words**. Those words live in
`~/.config/x4-display/private-terms.txt`, **outside the repo**, because the list
itself is private. Add your street, neighborhood, districts, nearby stations,
and Wi-Fi name to it, one per line. Without that file the check still runs, but
it looks only for the generic patterns.

Run it before every push.

## What the integration exposes

- **The picture URL** works without a login. Anyone with it sees the picture.
  Don't put private text on the screen. Replace the token under **Configure →
  Make new secrets** if a URL leaks.
- **Home network only** (on by default) refuses callers outside private address
  ranges. It doesn't catch everything, because Tailscale IPv6 and subnet-route
  traffic count as inside. The token is what protects the picture.
- **The webhook** only accepts POSTs from the home network (`local_only`).
- **Telemetry** (battery, wake times) is stored in Home Assistant like any other
  sensor.
