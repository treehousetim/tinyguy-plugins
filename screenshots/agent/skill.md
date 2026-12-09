# Screenshots of the copy's site (Tiny Guy)

`tg-shot` opens a page of a copy's own dev site in headless Chrome and saves screenshots,
so you can see the page you changed. Its files are kept outside the repository, in
`~/.local/state/tinyguy/plugins/screenshots/<copy>/`, and removed after a day: never copy
them into the repository or commit them.

## When to use it

- After you change anything that affects how a page looks or behaves in the browser:
  templates, components, CSS, front-end scripts, or a server change that changes a page.
- Before you tell the person a UI change is done. Look at the result first.
- When the person asks what a page looks like, or why it shows an error.

## How

Run it in the copy's folder or terminal, with the page's path on the site:

    tg-shot /settings/profile

It prints one file path per line: by default two screenshots, 1280 and 390 pixels wide (the
390 one as a phone: touch and the mobile viewport). Then **open every image it printed with
your tool for viewing image files and look at it** (Claude Code: Read; Codex: view_image).
Check the layout at both widths, that your change is there, and that nothing else broke
(overlapping or cut-off text, missing images or styles, an error page).

- `--console` also prints the page's console errors and failed requests for each width.
  Use it whenever the page looks wrong, or after changing front-end scripts. A dev server's
  live-reload client failing to connect its WebSocket (such as `[vite] failed to connect to
  websocket`) is expected there: tg-shot doesn't answer WebSockets.
- `--full` takes the whole page, not only the first screen.
- `--width N` takes one width (repeat it for several), e.g. `--width 768`.
- `tg-shot <copy> <path>` for another of the person's copies; `tg-shot <copy>` for its home page.
- `--wait SECONDS` (default 15) is how long it waits for the page and its requests.

The first run on a machine pulls the browser image (about 230 MB), which can take a minute;
give your shell tool a time limit of at least 3 minutes. Later runs take a few seconds.

## What to say

Describe what the screenshots show, compared with what you expected. If the page differs
from what the change should produce, fix it and take the screenshots again before you say
it is done. When tg-shot fails, say why (it prints the reason): most often the copy's site
isn't running (`dev up <copy>` or Start on the dashboard) or Docker isn't set up for the
person.

The browser is a fresh one with no sign-in: a page that needs a signed-in user shows what a
visitor who isn't signed in sees (often the sign-in page). It has only basic fonts (DejaVu),
so emoji and some scripts may show as boxes.
