# Fix errors

A Tiny Guy plugin. It gives coding agents a copy's errors (the ones `dev errors <copy>` lists
from the `[errors]` table of the copy's `.tinyguy.toml`) in a short form, a `/fix-errors`
command that has an agent pick one, find its code, reproduce it, fix it and check that it
stops, and a **Fix errors** panel on each copy's card that sends an error to the copy's agent.

It works with every coding agent Tiny Guy writes agent files for: Claude Code, Codex CLI, Grok
Build and agy (Antigravity CLI).

Requires Tiny Guy 0.18.25 or later (`dev errors --json`, from 0.18.24, and the levels fatal,
error and warning, from 0.18.25; plugin API 1). An admin installs it and turns it on in
**System settings → Plugins**; it is on for everyone on the machine. It has no settings.

A copy whose `.tinyguy.toml` has no `[errors]` table has nothing to read: the command, the
panel and the agent say so. Tiny Guy's
[docs/REPO-CONFIG.md](https://github.com/treehousetim/tinyguy/blob/main/docs/REPO-CONFIG.md#errors-where-errors-appear)
describes `[errors]`.

## The command: tg-errors-brief

Linked as `/opt/tinyguy/bin/tg-errors-brief` while the plugin is on. It runs as the person who
runs it and reads `dev errors <copy> --json`, which reads the copy's log files and compose
services' output as that person.

- `tg-errors-brief [<copy>] [--top N] [--frames N] [--since-start]` prints the copy's errors
  as a brief for an agent's context: the first N groups (default 5, at most 200), newest first,
  each numbered by its place in `dev errors`'s list, with its level, how many times it
  happened, when it was last seen (UTC, and how long ago), its source, its message (up to 600
  characters) and the first N lines of its stack trace that are the project's own code
  (default 4, at most 40). Library and vendor frames are left out and counted: `vendor/`,
  `node_modules/`, `site-packages/`, the language's own library, the runtime's internals,
  PHP's `[internal function]`, Java's and Kotlin's standard frames. `--since-start` counts
  only the errors since the copy's site last started.
- `tg-errors-brief --pick [<copy>] [<n> | <text>]` prints one error in full: the message up to
  4000 characters and every line of its stack trace, with each run of library frames as one
  line (`… 3 library frames`). It picks number n, or the newest error whose message contains
  the text (any case), or by default the most frequent fatal error, else the most frequent
  error, else the most frequent warning (the newest on a tie). When there is nothing to pick
  it prints the list.

Without a copy it uses the copy of the folder it runs in (`~/projects/<copy>` and the folders
in it). In a group's folder it covers each of the group's copies; `--pick` with a number then
needs the copy's name. Exit status 1 and a line on stderr when it refuses (no such copy, a
folder outside `~/projects`, no error with that number or text, `dev errors` failing).

## The agent command and skill

Tiny Guy writes them for each turned-on agent in each person's home folder:

| Agent | Command | Skill |
|---|---|---|
| Claude Code | `/fix-errors` | `tinyguy-fix-errors` |
| Codex CLI | `/prompts:fix-errors` | `tinyguy-fix-errors` |
| Grok Build | `/fix-errors` | `tinyguy-fix-errors` |
| agy | `/fix-errors` | `tinyguy-fix-errors` |

`/fix-errors [<copy>] [<n> | <text>]` tells the agent to:

1. run `tg-errors-brief --pick` with the arguments, which reads `dev errors <copy> --json` and
   picks the error (by default the most frequent fatal error, then error);
2. follow its stack trace to the project's code (paths inside a container map to the
   repository through the copy's compose file);
3. reproduce it if it can (a request to the copy's site, a command, a failing test) and see
   the error counted;
4. fix the cause, with a test where the project has tests;
5. run the copy's checks if it has any (`dev check <copy>`), reproduce it again and read the
   errors again, to confirm the error's count and last-seen time stay the same;
6. report the error, its cause, what it changed and what the checks and the second read
   showed.

It never touches production data or services, never deletes or empties log files, and never
commits, pushes or opens a pull request unless the person asked. Claude Code may run
`tg-errors-brief` for the command without asking; `dev`, the tests and everything else are
asked for as usual. The skill holds the same steps, for when the person asks in their own
words.

## The panel: Fix errors

A **Fix errors** button on each copy's and group's card opens the panel in a dialog. It lists
the copy's errors as the copy's **Errors** view does (the newest 50 groups, each message up to
1000 characters, with its first three project frames), and beside each one a **Fix with
\<agent\>** button. On a group's card, **Copy** picks one of the group's copies. With more than
one agent turned on, **Agent** picks the agent; Claude Code is first.

**Fix with \<agent\>** reads the errors again, finds that error's number in the list at that
moment (newer errors move it), and types `/fix-errors <n>` (`/fix-errors <copy> <n>` on a
group's card; `/prompts:fix-errors` for Codex CLI) and Enter into that agent's window of the
card's agent terminal, as if the person typed it there, then opens that agent's tab. The
agent has to be running in the terminal: when it isn't, the panel says so, with a button that
opens it.

The panel's handler runs as the person using it, with Tiny Guy's 20-second limit for a call;
it reads the errors with a 16-second limit. When reading them again for **Fix** takes longer,
the number the panel showed is typed.

## What it stores

Nothing. It keeps no files and no settings.
