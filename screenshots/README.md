# Screenshots

A Tiny Guy plugin. `tg-shot` takes screenshots of a page on a copy's own dev site with
headless Chrome, and prints where it saved them, so the coding agents (Claude Code, Codex
CLI, Grok Build, agy) can open the images and see the pages they change. With `--console`
it also prints the page's console errors and failed requests.

Requires Tiny Guy 0.18.0 or later (plugin API 1) and each person's own rootless Docker,
which Tiny Guy sets up for everyone. An admin installs it and turns it on in **System
settings → Plugins**; it is on for everyone on the machine. It has no settings and no panels.

## The command

Linked as `/opt/tinyguy/bin/tg-shot` while the plugin is on. It runs as the person who runs it.

    tg-shot [<copy>] <path> [--width N]... [--full] [--console] [--wait SECONDS] [--out FILE.png]

- `<path>` is the page's path on the copy's site (`/`, `/settings?tab=2`), or its full
  address on the site (`https://web-alice.example.com/settings`, `http://127.0.0.1:<port>/settings`).
- `<copy>` defaults to the copy whose folder (`~/projects/<copy>`) the command runs in, else
  the copy of the terminal it runs in (`$PORT`, `$SITE_URL`). `tg-shot <copy>` alone takes
  the copy's home page.
- `--width N` (240 to 3840) takes one width; repeat it for several. The default is two
  screenshots, **1280** and **390** pixels wide. A width under 600 is a phone's: touch, the
  mobile viewport, and 844 pixels tall; wider ones are 800 pixels tall. The pixel ratio is 1.
- `--full` takes the whole page (up to 16000 pixels tall), not only the first screen.
- `--console` prints, for each width, the page's console errors (`console.error`, uncaught
  exceptions, other errors the browser logs) and its failed requests (an HTTP status of 400
  or more, or a network error), as
  `console errors (1280px):` and `failed requests (1280px):` sections.
- `--wait SECONDS` (1 to 120, default 15) is the most it waits for the page: until its load
  event, then until none of its requests has been waiting for half a second, then for its
  fonts.
- `--out FILE.png` saves there instead; with several widths, as `FILE-<width>.png`.

It prints the path of each screenshot, one per line, on stdout. When the page itself answers
400 or more, a line on stderr says so (the screenshot shows the page the site sent). Exit
status: 0 saved, 1 failed (the reason is on stderr: no such copy, the site isn't answering,
Docker isn't answering, the page didn't load), 2 a mistake in the arguments.

### Where the files go

`~/.local/state/tinyguy/plugins/screenshots/<copy>/<YYYYmmdd-HHMMSS>-<page>-<width>[-full].png`,
folders mode 700 and files mode 600: never inside a repository. Each run first removes that
person's screenshots older than 24 hours, and keeps at most the newest 60 per copy.

## How it works

- **The browser** is Chrome's headless shell in the person's own rootless Docker: the image
  `chromedp/headless-shell:159.0.8154.59`, pinned by its digest (amd64 and arm64). The first
  run pulls it (about 230 MB), into that person's Docker; later runs start it in about a second.
- **One container per run**, removed when the run ends (`docker run -i --rm`): 1 GB of memory,
  512 processes, no capabilities, `no-new-privileges`, labeled `tinyguy.plugin=screenshots`.
  Killing tg-shot ends it too: Chrome exits when its input closes.
- **No port.** Chrome speaks the DevTools protocol on a pipe (`--remote-debugging-pipe`) that
  is the container's stdin and stdout, so no one else on the machine can reach the browser.
- **The site's requests are answered from the machine.** The page is opened at the copy's
  own address (`https://<copy>-<person>.<domain><path>`), so links, cookies and scripts see
  the address people use. A container can't reach the machine's 127.0.0.1, and the address
  needs a tailnet sign-in, so tg-shot pauses every request for the site's address (and for
  the person's other served copies' addresses, and for `127.0.0.1` or `localhost` with a
  port) and sends it to that copy's `127.0.0.1:<port>` itself, as the person, the way Tiny
  Guy's edge web server does: `Host: <the site's host>` (or
  `127.0.0.1:<port>` for a repository whose `.tinyguy.toml` sets `proxy_host`, and for a dev
  server that refuses the site's host name), `X-Forwarded-Proto: https`, `X-Forwarded-Host`,
  `X-Forwarded-For`, and the edge's `Content-Security-Policy: upgrade-insecure-requests` on
  the answer. Cookies the site sets are kept for the rest of the run. Other requests (fonts
  and scripts from the internet) go out through the person's Docker network.
- **What it can't show.** The browser starts with no cookies: a page that needs a signed-in
  user shows what a visitor who isn't signed in sees. An event stream (`text/event-stream`)
  to the site isn't answered, and shows as a failed request; WebSockets to the site aren't
  answered either, so a dev server's live-reload client (Vite's, for one) logs a console
  error that it couldn't connect. The image has DejaVu fonts only, so emoji and some scripts show as boxes unless
  the site loads its own fonts.

## What each agent gets

While the plugin is on, Tiny Guy writes these files in each person's home folder, as the
person, for each turned-on agent:

| Agent | `/shot` | Skill |
|---|---|---|
| Claude Code | `/shot [copy] <path> ...` (`~/.claude/commands/shot.md`; it may run `tg-shot`) | `~/.claude/skills/tinyguy-screenshots/` |
| Codex CLI | `/prompts:shot [copy] <path> ...` (`~/.codex/prompts/shot.md`) | `~/.agents/skills/tinyguy-screenshots/` (`$tinyguy-screenshots`) |
| Grok Build | `/shot [copy] <path> ...` (`~/.grok/skills/shot/`) | `~/.agents/skills/tinyguy-screenshots/` |
| agy (Antigravity CLI) | `/shot [copy] <path> ...` (`~/.gemini/antigravity-cli/skills/shot/`) | `~/.gemini/config/skills/tinyguy-screenshots/` |

The skill (`agent/skill.md`) tells the agent to run `tg-shot` after it changes anything that
affects how a page looks or behaves in the browser and before it says a UI change is done,
to open every image it printed and look at it at both widths, and to use `--console` when a
page looks wrong. `/shot` (`agent/shot.md`) runs `tg-shot` with its arguments and describes
the screenshots.

## Tests

    python3 -m unittest discover -s screenshots/tests

against a Tiny Guy checkout (`$TINYGUY_CORE`, or `../tinyguy` beside this repository). The
tests in `test_shot.py`'s `ShotInDockerTests` take real screenshots of a stub site
(`tests/stub_site.py`) in Docker: two widths, a redirect that sets a cookie, a script that
posts, a compressed stylesheet, an error page, an event stream, a page whose requests never
finish, a dev server that refuses the site's host name, and a full page. They pull the
browser image the first time, and are skipped when Docker isn't answering or
`TG_SHOT_DOCKER=0`.
