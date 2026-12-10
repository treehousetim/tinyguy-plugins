# Design system

A Tiny Guy plugin. It shows a copy's design system in a **Design** panel on the copy's card
and beside its agent terminal, laid out like the Design System view in Claude: colors with
their contrast, type styles, spacing, corner radius, shadows, blur, container sizes,
component previews, assets, the design system's guide, and its files. Any section or
component opens full screen.

It reads two formats:

- **Claude's Design System export**: a folder with `tokens.json` (its `color.tokens` is a
  list) and `manifest.json` (with `manifestVersion`) or `design-system.json` beside it, as
  Claude writes it: `README.md`, `tokens.css`, `components/<Name>/preview.html` (with
  `<!-- @dsCard height=... -->` on the first line) and `README.md`, `assets/<Group>/...`.
- **Design Tokens Community Group files** (the 2025.10 format and the earlier drafts): a
  `*.tokens.json` file, a `tokens.json` whose tokens have `$value`, or a `tokens/` folder
  of them.

Requires Tiny Guy 0.18.38 or later (plugin API 1, with `[files]` for the files route and the
full-screen panel view). An admin installs it and turns it on in **System settings →
Plugins**; it is on for everyone on the machine. It has no settings, commands or agent files.

## What it does on the machine

- Its handler runs as the person using the panel and reads only that person's own copy
  (`~/projects/<copy>`). It writes nothing.
- `[files] serve = true`: Tiny Guy serves files of the person's own copy at
  `/plugins/design-system/<version>/files/<copy>/<path>`, read by the handler's `file`
  action, for the frames inside the panel (component previews, images, font files). Those
  documents run in a sandbox with an opaque origin and no network access.
- `[files] google_fonts = true`: the panel and those documents may load fonts from Google
  Fonts (`fonts.googleapis.com`, `fonts.gstatic.com`). The panel asks Google Fonts for the
  first family of each font stack the design system names that isn't a system font or one
  of its own font files (at most 8). The person's browser sends those requests.

## The panel

The sidebar lists the sections the design system has (Overview is always there), with
Search at the top and Files, with its count, at the bottom. Beside the agent terminal and on
a phone (a window narrower than 720 pixels) the sidebar is a menu at the top.

- **Overview**: the Cover component (`components/Cover/preview.html`) across the top, then
  `README.md` in a column 800 pixels wide. A token name in backticks (`` `bg` ``,
  `` `--bg` ``, `` `var(--bg)` ``) is a link to its row; a color's link shows a dot of the
  color. Every other Markdown file beside `README.md` follows (files whose first line is
  `<!-- @generated` are left out). Aliases that couldn't be read are listed under Problems.
- **Colors**: a table per group, a column per theme. Each value shows its swatch and hex.
  Text colors (names starting `text`, `fg`, `foreground`, `muted`, `subtle`, `heading`,
  `body`, `caption`, `placeholder`, `link`, `label` or `on-`) show their contrast with the
  background: `on-<x>` on `<x>`, the rest on `bg`, `background`, `surface`, `canvas`,
  `page` or `base`, else on the theme's lightest color. ✓ is 4.5:1 or more; ⚠ and a line
  "hard to read on …" below 4.5:1.
- **Typography**: each style's preview line at its real size, weight, line height and
  letter spacing, with its family and size.
- **Spacing**, **Corner radius**, **Blur**, **Container**: each value, drawn at its size.
- **Shadows**: each shadow on a white tile, with its offsets, blur and opacity.
- **Components**: each preview in a frame at its `@dsCard` height (scaled down when it has a
  width wider than the card), with its group and the first paragraph of its `README.md`.
  Light and Dark (the design system's themes) switch the previews: the frame's address gets
  `#theme=<id>`.
- **Assets**: each group's files with a preview, type and size.
- **Files**: every file of the design system (at most 500). A Markdown file opens rendered,
  an HTML file in a frame, an image as an image, and text files as text.

The full-screen button on a section or a component opens it over the whole dashboard (a
component at 100%, 200% or fit to the window).

### How a component preview is served

A `preview.html` whose first line is a `<!-- @dsCard ... -->` marker is a fragment that uses
the design system's CSS variables. The `file` action answers it as a page: a doctype, a link
to the nearest `tokens.css` above it, and a one-line script that sets `data-theme` on
`<html>` from `#theme=<id>` in the frame's address; then the file as it is. Every other
file is served as it is.

## How DTCG tokens are shown

- A token is an object with `$value`; `$type` is inherited from the nearest group that has
  one. `{a.b.c}` and `{"$ref": "#/a/b/c"}` are aliases, resolved inside composite values
  too. An alias to no token, or one that refers back to itself, is listed under Problems and
  the token is left out.
- In a `tokens/` folder, a file named `light`, `dark`, `dim` or `high-contrast` (or ending in
  `-light`, `.dark`, ...) holds that theme's values; the other files hold values every
  theme shares.
- `color` tokens are colors (a 2025.10 color object becomes CSS: hex for sRGB, `oklch()`,
  `color(display-p3 ...)` and so on); `dimension` tokens go to Corner radius, Blur,
  Container or Spacing by the words in their path (`radius`, `blur`, `container`, `spacing`,
  `gap`, `size`, ...); `fontFamily` and `typography` tokens to Typography; `shadow` to
  Shadows; every other type to Other tokens.

## Limits

- The handler has 20 seconds: finding looks at most 6 folders deep, skips `node_modules`,
  `vendor`, `.git`, `dist`, `build`, `.next`, `target`, `venv`, `.venv` and every folder
  whose name starts with a dot, never follows a link, and stops after 20,000 folders or 10
  seconds. It lists at most 50 design systems.
- A design system's answer is at most 240 KB: when it is larger, component READMEs, then
  extra Markdown files, the file list, the README and the token lists are shortened, and
  the panel says so.
- The `file` action reads at most 15 MiB, only inside the copy's folder: a path with a `..`,
  `.` or empty part, a part starting with a dot, a backslash, or a link that leads outside
  the copy is refused.

## Tests

```
python3 -m unittest discover -s design-system/tests
```

They use made-up design systems (in `tests/fixture.py`) and need a Tiny Guy checkout
(`$TINYGUY_CORE`, or `../tinyguy` beside this repository). The panel's tests run
`panel/model.js` in node and are skipped without it.
