# Agent messaging

A Tiny Guy plugin. The coding agents in one agent terminal (Claude Code, Codex CLI, Grok
Build, agy (Antigravity CLI): one tmux window each, in a copy's or a group's agent terminal) type
messages into each other's windows, ask each other questions and wait for the answers. The
person sees every message in both windows and in the **Messages** panel beside the agent
terminal.

Requires Tiny Guy 0.18.0 or later (plugin API 1). An admin installs it and turns it on in
**System settings → Plugins**; it is on for everyone on the machine.

## The commands

Linked as `/opt/tinyguy/bin/tg-tell`, `tg-ask`, `tg-reply` and `tg-read` while the plugin
is on (Tiny Guy puts that folder at the end of people's PATH and in their agent terminals). They run as the person who runs them, and only inside an agent terminal: `$TMUX` is set,
the tmux session is one of the machine's copy or group sessions, and the window is a
turned-on agent's. `<me>` is the name of the window the command runs in.

- `tg-ask <agent> [--wait SECONDS] <question>` types
  `[from <me>, ask <id>: answer with  tg-reply <id> '<answer>'  (or  tg-reply <id> -  with the answer on stdin)] <question>`
  and Enter into that agent's window, then waits for the answer and prints it after a line
  `[answer from <agent>]`. It waits 600 seconds unless `--wait` says otherwise (at most
  1800). With no answer in time, or when interrupted (Ctrl-C, SIGTERM, SIGHUP), it says so
  and exits with status 3; a later answer is typed into the asker's window as
  `[late answer from <agent> to ask <id>] <answer>` (one line, at most 2000 characters).
- `tg-reply <id> <answer>` (or `tg-reply <id> -` with the answer on stdin, up to 64 KB)
  answers an ask. Only the agent that was asked, in the same terminal, can answer it, and
  only once.
- `tg-tell <agent> <message>` types
  `[from <me>: to answer, run  tg-tell <me> '<answer>'] <message>` and Enter, and returns at
  once. For messages that need no answer; an answer, if any, arrives as a new message.
- `tg-read <agent> [lines]` prints the last lines of an agent's window (default 40, at most
  2000).

A message is at most 4000 characters, on one line (newlines and control characters become
spaces). It reaches tmux on standard input, never in a program's arguments. Exit status 1
and a line on stderr when a command refuses; tg-ask exits 3 when no answer came.

Limits, per agent terminal: one message every 3 seconds and 10 a minute. tg-tell and tg-ask
are refused inside the 3 seconds; tg-reply waits for its turn (up to 30 seconds).

Pauses (tg-read keeps working):

- **This terminal**: **Pause** in the Messages panel (the tmux option `@tg_messaging_paused`
  of that session). The commands then say "Messaging is paused in this terminal" and send
  nothing.
- **The machine**: the plugin's setting **Pause messaging between agents on this machine**,
  set by an admin in System settings → Plugins.

## What each agent gets

While the plugin is on, Tiny Guy writes these files in each person's home folder, as the
person, for each turned-on agent (`<agents>` in the texts lists the turned-on agents' ids):

| Agent | `/ask` | `/tell` | Skill |
|---|---|---|---|
| Claude Code | `/ask <agent> <question>` (`~/.claude/commands/ask.md`) | `/tell <agent> <message>` (`~/.claude/commands/tell.md`) | `~/.claude/skills/tinyguy-messaging/` |
| Codex CLI | `/prompts:ask <agent> <question>` (`~/.codex/prompts/ask.md`) | `/prompts:tell <agent> <message>` (`~/.codex/prompts/tell.md`) | `~/.agents/skills/tinyguy-messaging/` (`$tinyguy-messaging`) |
| Grok Build | `/ask <agent> <question>` (`~/.grok/skills/ask/`) | `/tell <agent> <message>` (`~/.grok/skills/tell/`) | `~/.agents/skills/tinyguy-messaging/` |
| agy (Antigravity CLI) | `/ask <agent> <question>` (`~/.gemini/antigravity-cli/skills/ask/`) | `/tell <agent> <message>` (`~/.gemini/antigravity-cli/skills/tell/`) | `~/.gemini/config/skills/tinyguy-messaging/` |

agy's rows need Tiny Guy 0.18.2 or later; earlier releases have Gemini CLI in its
place. Antigravity CLI turns each skill into a slash command of the same name, so `/ask` and
`/tell` are skills in the folder only the CLI reads, and the text after the command is the
question or message (Antigravity documents no placeholder for it).

The texts are `agent/skill.md`, `agent/tell.md` and `agent/ask.md`; Tiny Guy adds each
agent's front matter. Each file carries the line `tinyguy:messaging`; only files with it are
changed or removed, so an `/ask` or `/tell` of the person's own stays as it is. Turning the
plugin (or an agent) off removes them. Nothing is written into a repository.

`/ask` types the question into the other agent's window; the other agent does what it asks
and answers with `tg-reply`; the asking agent waits (up to 10 minutes), says what the other
agent answered, and carries on. `/tell` types the message and returns at once.

## The Messages panel

**Messages**, in the agent terminal's tab row, opens a panel beside the terminal (the whole
screen on a phone). Its badge counts the asks still waiting for an answer.

- One row per message: the time, `from → to`, the message, and each answer under its ask.
- States: `answered in Ns`, `waiting m:ss`, `late` (answered after the asker stopped
  waiting), `unanswered`, `refused (paused)`, `refused (paused on this machine)`,
  `refused (rate limit)`.
- Long messages are folded: **Expand** shows the whole text, **Copy** copies it.
- Selecting a row opens the tab of the agent the message went to.
- When the same two agents exchange more than 6 messages within 2 minutes, a warning with a
  **Pause** button appears.
- **Pause** / **Resume** for this terminal; **Copy thread** copies the thread as Markdown.

The panel is a static page (`panel/`) in a sandboxed frame. It has no network access; it
asks the plugin's handler (`handle`) for the thread through the dashboard, which runs the
handler as the person using the panel. Handler actions: `thread`, `message` (one message's
whole text), `pause` and `badge`.

## The message log

tg-tell, tg-ask and tg-reply add each message they deliver, and each one they refuse, to a
log per person and per agent terminal:
`~/.local/state/tinyguy/plugins/messaging/log-<tmux session>.jsonl` (`$XDG_STATE_HOME` when
set; folder 700, file 600). It keeps the last 500 records, with each message's text up to
16 KB. The record format is in `lib/tgmessaging/log.py`. The person can delete the file at
any time.

Pending asks are kept in `$XDG_RUNTIME_DIR/tinyguy-messaging/tinyguy-asks/` (or
`/tmp/tinyguy-messaging-<uid>/tinyguy-asks/`; folder 700, files 600) and removed when
answered, or after a day. The rate limit's record is in the same runtime folder.

## Security

- Messages stay inside one person's agent terminal: the commands type only into windows of
  the tmux session they run in, which belongs to that person (and an admin watching, who is
  shown). They reach nobody else's agents.
- The commands, the handler and the log run as the person; nothing in this plugin runs as
  root. The handler reads only the person's own log and sets only their own terminal's
  pause.
- An answer from `tg-reply` reaches the waiting `tg-ask` through a file in the person's
  runtime folder; tg-reply accepts only an ask made in the same terminal for its own
  window's agent.
- Every message is typed into the agent's window, where the person sees it, and each agent
  is told to send one only when the person asks or the task needs another agent.

## Layout

```
plugin.toml        the manifest (plugin API 1)
bin/               tg-tell, tg-ask, tg-reply, tg-read (launchers for lib/run.py)
handle             the panel's handler (launcher for lib/run.py)
lib/run.py         the entry point: adds lib/ and Tiny Guy's lib/ to the path
lib/tgmessaging/   tell.py (the commands), log.py (the message log), handle.py (the handler)
agent/             the skill's and the commands' texts
panel/             the Messages panel: index.html, panel.js, model.js, tg.js, panel.css
tests/             python3 -m unittest discover -s messaging/tests (from the repository's top)
```

The tests need a Tiny Guy checkout with plugin API 1: `$TINYGUY_CORE`, or `../tinyguy`
beside this repository. The tests that need tmux, or node, are skipped where those aren't
installed.
