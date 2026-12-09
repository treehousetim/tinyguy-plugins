# Changelog: screenshots

## 1.0.0 (2026-12-09)

- `tg-shot [<copy>] <path>`: screenshots of a page on a copy's own site, 1280 and 390 pixels
  wide by default (`--width N`, `--full`, `--wait SECONDS`, `--out FILE.png`), saved in
  `~/.local/state/tinyguy/plugins/screenshots/<copy>/` and removed after 24 hours. It prints
  each file's path.
- `--console`: the page's console errors and failed requests, for each width.
- Headless Chrome (`chromedp/headless-shell:159.0.8154.59`, pinned by digest) in the
  person's own rootless Docker, one container per run, driven over a pipe (no port). The
  site's requests are answered from `127.0.0.1:<port>` as Tiny Guy's edge web server sends
  them.
- The `tinyguy-screenshots` skill and the `/shot` command for Claude Code, Codex CLI, Grok
  Build and agy: take screenshots after changing a page and before saying a UI change is
  done, and look at them.
