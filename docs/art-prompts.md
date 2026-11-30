# Art prompts

The cartoon (`docs/hero.jpg`) and the icon
(`custom_components/civic_display/brand/`) were made on 2026-11-29 with OpenAI's
built-in image generator, through Codex. The device was described in words; no
photo was uploaded. The icon was centered on a square transparent canvas and
resized with Pillow; the cartoon was resized to 1200 px wide.

## Exact hero prompt

```text
Create a friendly flat cartoon README hero, landscape about 1600×1000, with crisp clean vector-like linework and a soft shadow on a plain warm-white background. Center a small landscape e-ink tablet viewed nearly front-on with slight depth, filling most of the frame. Light grey plastic, rounded corners, thin raised frame around a matte paper-white screen, a slightly wider right bezel, two small unequal buttons on the top edge toward the left, two long thin buttons stacked vertically on the right edge. The reference image is for screen layout only. Use only this exact made-up screen copy. Header left “Monday, March 2”; header right “as of 7:05 AM · battery 82%”. Left outlined weather box: “High” above “48°”, “Low” above “39°”, then “Partly cloudy”, “Rain 3 PM to 6 PM”, “Now 41°”. Right outlined transit box: “A” alongside “Good service”, “B” alongside “Delays” and “Allow extra time”. Full-width slim bottom box, with two crisp rows: “Today   Parking: In Effect · Trash: On Schedule · Schools: Open” and “Tomorrow   Parking: Not In Effect · Trash: On Schedule · Schools: Open”. Keep all text black or grey. Prefer leaving out small supplementary copy if necessary for legibility. No additional text, real place names, station names, transit agency references, branding, logos, people, hands, or tablecloth.
```

## Exact icon prompt

```text
Generate a square transparent PNG icon, a friendly flat cartoon front view of a small landscape e-ink tablet. Use a light grey rounded plastic body with a thin raised matte paper-white screen frame and a slightly wider right bezel. Two small buttons on the top edge toward the left, two skinny elongated buttons vertically stacked at the right edge. On the screen use exactly three simple abstract grey strokes and one small grey outlined box. No text, characters, logos, decorative elements, or additional objects. Clean bold vector-like shapes with good contrast and comfortable even padding, legible at favicon size. The tablet should occupy about 82% of the canvas width and be vertically centered. Actual transparent background.
```

## Logo and icon (2026-11-29)

The tablet with a train, a rain cloud and a bus on its screen. Made in three
steps:

1. OpenAI's image generator drew the tablet from the earlier logo ideas, with a
   rain cloud, a train and a bus (prompt below).
2. By hand, with Pillow: the three pictures were moved so the cloud sits in the
   middle, and the two side buttons were redrawn to stick out of the right edge,
   like the top buttons and the real X4.
3. By hand: the words "Civic Display" set in Atkinson Hyperlegible Bold (the
   font the screen uses), dark grey (light grey for the dark version).

### Prompt for the tablet

Edit reference image 1 (logo-1.png). Isolate only the tablet on the left and
remove the entire wordmark. Preserve its exact straight-on landscape proportions
(about 1.47:1 including buttons), light-grey gently raised frame, rounded
corners, paper-white screen, two short charcoal horizontal buttons on the
top-left edge, and two slim charcoal vertical buttons stacked on the wide right
bezel. Reference image 2 (logo-3.png) is style guidance only. Replace every old
symbol on the screen with exactly three bold, flat, dark-charcoal pictograms
aligned in one centered row, evenly spaced: a rain cloud with two large detached
raindrops, a front-facing generic commuter train with a rounded roof, a large
windshield, two circular headlights and a short rail silhouette below, and a
front-facing generic city bus with a rectangular body, large windshield and two
visible wheels. Use distinctly different train and bus silhouettes with large
negative spaces for 64-pixel legibility. Use strictly neutral greyscale. Leave
the top-right screen corner empty. No letters, numbers, route badges, signage,
real agency branding, logos, or added details. Keep the whole tablet centered,
with narrow even margins, on a genuinely transparent background. Deliver one
isolated clean landscape raster mark.
