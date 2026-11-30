# Atkinson Hyperlegible

The font Civic Display draws with. It is bundled, so it works on any Home
Assistant install with no setup.

## What it is

Atkinson Hyperlegible is from the
[Braille Institute of America](https://www.brailleinstitute.org/freefont/). It
was made for readers with low vision. Letters that are easy to mix up, such as
`I`, `l`, and `1`, or `0` and `O`, look clearly different. On a small gray e-ink
screen read from across a room, that helps everyone.

## The files

| File                                  | Style in the layout |
| ------------------------------------- | ------------------- |
| `AtkinsonHyperlegible-Regular.ttf`    | `plain`             |
| `AtkinsonHyperlegible-Bold.ttf`       | `bold`              |
| `AtkinsonHyperlegible-Italic.ttf`     | `italic`            |
| `AtkinsonHyperlegible-BoldItalic.ttf` | `bold italic`       |
| `OFL.txt`                             | The license         |

- **Version:** 1.006 (in each file's name table).
- **Source:**
  [google/fonts, `ofl/atkinsonhyperlegible`](https://github.com/google/fonts/tree/main/ofl/atkinsonhyperlegible).
- **SHA-256**, to check a copy hasn't changed:

```
7fb917c89019896d0b52ee84b7cbb3304c18cb90b19a62f5e32712bd23e97669  AtkinsonHyperlegible-Regular.ttf
5a3b0c8cc8ca545155150b4512a1fa248298df121c50d6557e651e61fbdab92f  AtkinsonHyperlegible-Bold.ttf
021beda4d3c6edfc78872e436d74009f9a1bcb294331908fe5747c61d3dcc514  AtkinsonHyperlegible-Italic.ttf
7a46f1b0ef2f64b61065c1a6b5a11fcb9b019b44062d88ba121a083cc39e86bf  AtkinsonHyperlegible-BoldItalic.ttf
```

## License

Copyright 2020 Braille Institute of America, Inc. Licensed under the **SIL Open
Font License 1.1** (`OFL.txt`), not this repo's MIT license. The OFL lets us use
the font, bundle it, and share it with this code. The rules that matter here:

- Keep `OFL.txt` next to the font files.
- Don't sell the font files on their own.
- A changed version of the font can't use the name "Atkinson Hyperlegible". We
  don't change the files.

## How the code uses it

`renderer.py` maps each style to its file (`FONTS["atkinson"]`). The layout's
`"font": "atkinson"` picks it for the whole screen; it is also the default. The
X4 gets a finished picture, so it never needs the font.
