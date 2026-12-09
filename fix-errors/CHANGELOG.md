# Changelog: fix-errors

## 1.0.0 (2026-12-09)

- `tg-errors-brief [<copy>]`: a copy's errors from `dev errors <copy> --json` as a brief for a
  coding agent: the top groups (`--top`, default 5), each with its level, count, last seen
  time, source, message and first project-code stack frames (`--frames`, default 4; library
  and vendor frames left out); `--since-start`. `--pick [<copy>] [<n> | <text>]` prints one
  error in full: by number, by text, or by default the most frequent fatal error, then error.
- The `/fix-errors [<copy>] [<n> | <text>]` command (`/prompts:fix-errors` in Codex CLI) and
  the `tinyguy-fix-errors` skill: pick an error, find its code from the stack trace,
  reproduce it, fix it, run the copy's checks (`dev check`), confirm the error stops by
  reading the errors again, and report. They never touch production data and never commit
  unless the person asked.
- The **Fix errors** panel on each copy's and group's card: the copy's errors, each with
  **Fix with \<agent\>**, which types `/fix-errors <n>` into that agent's window of the card's
  agent terminal and opens its tab.
- Requires Tiny Guy 0.18.25 or later.
