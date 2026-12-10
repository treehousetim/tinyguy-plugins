# Tiny Guy plugins

Plugins for [Tiny Guy](https://github.com/treehousetim/tinyguy), the multi-user development
server console. This repository is Tiny Guy's built-in plugin source: every Tiny Guy lists
the plugins here in **System settings → Plugins**. One folder per plugin; each plugin is
released on its own.

| Plugin | What it does |
|---|---|
| [messaging](messaging/) | The coding agents in one agent terminal type messages into each other's windows, ask each other questions and wait for the answers, with a Messages panel beside the terminal. |
| [issues](issues/) | The coding agents read a GitHub issue of the copy's repository as a brief, start a branch for it, and refer to it in commits (`tg-issue`, `/issue`). |
| [fix-errors](fix-errors/) | A copy's errors (`dev errors`) as a short brief for coding agents, a `/fix-errors` command that finds, reproduces and fixes one, and a card panel that sends an error to the copy's agent. |
| [pr](pr/) | Open a pull request from a copy's branch once its required checks pass (`tg-pr`, `/pr`), with the checks' results in its description, and see its state, reviews and CI on the copy's card. |
| [screenshots](screenshots/) | `tg-shot` takes screenshots of a page on a copy's own site (1280 and 390 pixels wide) with headless Chrome in the person's own Docker, and prints its console errors; a skill and `/shot` tell the coding agents to look at the pages they change. |
| [design-system](design-system/) | A copy's design system (exported from Claude's Design System type, or Design Tokens Community Group files) in a panel on the copy's card and beside the agent terminal: colors with contrast, type, spacing, radius, shadows, component previews, assets and its guide. |

## Installing a plugin on Tiny Guy

Only admins install plugins, and a plugin that is on is on for everyone on the machine.

1. Open **System settings → Plugins** and select **Check now**. Tiny Guy fetches each source
   and lists its plugins and their versions.
2. Choose a version. The page lists what the plugin does on the machine when it is on (its
   extension points, below). Select **Install**.
3. Select **Turn on**. Tiny Guy links the plugin's commands, writes its agent files in each
   person's home folder (as the person) and shows its panels.

**Update** installs the newest version this Tiny Guy can run. **Turn off** undoes everything
turning it on did. **Remove** turns it off and deletes it. Each of these runs as a background
job; the page shows its output.

Tiny Guy needs 0.18.0 or later (plugin API 1). Its own documentation is
[docs/PLUGINS.md](https://github.com/treehousetim/tinyguy/blob/main/docs/PLUGINS.md), and the
security model is in its
[SECURITY.md](https://github.com/treehousetim/tinyguy/blob/main/SECURITY.md).

## How Tiny Guy reads this repository

- `catalog.toml` on the default branch lists every plugin: one `[[plugin]]` table each, with
  `id`, `name`, `description` and `path` (its folder; one folder name).
- A plugin's versions are this repository's tags `<path>/vX.Y.Z`, such as
  `messaging/v1.0.0`. Nothing else counts as a version.
- Tiny Guy keeps a bare clone of the repository (as root, never checked out), reads
  `<path>/plugin.toml` at each tag's commit, and installs a version by copying `<path>/` at
  that commit (`git archive`) into `/opt/tinyguy/plugins/<id>/<version>/`, owned by root.
- The first time Tiny Guy sees a tag, it records the commit the tag points to. If the tag
  later points to another commit, Tiny Guy refuses to install it. **Never move or recreate
  a tag**: publish a new version.
- Only plain files and folders are copied. A plugin that contains a link (or any other
  special file), or a file name with a `.` or `..` part, is refused.

Other repositories laid out the same way can be added as sources (https:// or file://
addresses); the same rules apply to them.

## Writing a plugin

### Layout

```
<id>/
  plugin.toml      the manifest (below)
  README.md        what it does, for people and admins
  CHANGELOG.md     a "## X.Y.Z" heading per version
  bin/             programs for [commands]
  agent/           bodies for [[agent_files]] (Markdown templates)
  panel/           pages for [[panels]] (HTML, JS, CSS, images)
  handle           the handler for panels' calls ([handle]); executable
  lib/             the plugin's own code
  tests/           its tests (python3 -m unittest discover -s <id>/tests)
```

Every executable (`bin/*`, `handle`) must have git's mode 755 (`chmod 755`, then `git add`).
Add the plugin to `catalog.toml`.

### The manifest, plugin.toml (plugin API 1)

Tiny Guy checks every key against an allow-list; an unknown key, or a value outside the
rules below, refuses the whole plugin.

```toml
id = "example"                      # [a-z][a-z0-9-]{1,40}; the same as in catalog.toml
name = "Example"                    # at most 60 characters, one line
version = "1.0.0"                   # X.Y.Z, numbers only; the same as its tag's
description = "One line about it."  # at most 300 characters
license = "MIT"                     # an SPDX identifier
homepage = "https://github.com/treehousetim/tinyguy-plugins/tree/main/example"

[requires]
tinyguy = ">=0.18.0"                # the oldest Tiny Guy it runs on (only >=X.Y.Z)
plugin_api = 1

[commands]
names = ["tg-example"]              # programs in bin/, named tg-<name>

[[agent_files]]
kind = "skill"                      # "skill" or "command"
name = "tinyguy-example"            # a skill: <id> or tinyguy-<id>, optionally -<more>
description = "When to load it."    # at most 500 characters
body = "agent/skill.md"

[[agent_files]]
kind = "command"
name = "example"                    # the slash command's name, [a-z][a-z0-9-]{0,40}
description = "What /example does"
argument_hint = "<agent> <text>"    # optional, at most 80 characters
allowed_commands = ["tg-example"]   # optional: this plugin's commands Claude Code may run for it
body = "agent/example.md"

[[panels]]
location = "agent-terminal"         # "agent-terminal", "card" or "system-tab"
label = "Example"                   # at most 30 characters
page = "panel/index.html"           # an .html file in panel/
badge_action = "badge"              # optional, agent-terminal only: a handler action answering {"count": n}

[handle]
admin_actions = ["reset"]           # actions only admins may call (Tiny Guy checks the person's role)

[files]                             # Tiny Guy 0.18.38 or later
serve = true                        # the handler's "file" action is served at /plugins/<id>/<version>/files/<copy>/<path>
google_fonts = true                 # optional: panels and served files may load Google Fonts

[settings.greeting]
type = "text"                       # "bool", "choice" or "text"
default = "hello"
label = "Greeting"                  # at most 100 characters
# choices = ["a", "b"]              # for "choice": 1 to 20 values

```

`user_services` and `hooks` are reserved names (below); a manifest that uses them is refused
by plugin API 1.

### Extension points

Tiny Guy shows the admin what each of these does before installing. Each is applied when the
plugin is turned on and undone when it is turned off.

**commands.** Each name (`tg-<name>`) is a program in `bin/`, linked as
`/opt/tinyguy/bin/<name>` → `/opt/tinyguy/plugins/<id>/current/bin/<name>`. It runs as whoever
runs it. `/opt/tinyguy/bin` is at the end of people's PATH (their login shells, terminals and
agent terminals), never on root's or the machine account's, so a plugin's command is for
people, and can't take the place of a program root runs. Turning the plugin on is refused
when a name is already in `/opt/tinyguy/bin` (unless it is this plugin's own link), when
another plugin has it, or when a program of that name is in any folder of root's PATH
(`/usr/local/sbin`, `/usr/local/bin`, `/usr/sbin`, `/usr/bin`, `/sbin`, `/bin`). The daily
check looks again: a name that has since become such a program is unlinked, and the Plugins
tab says so.

**agent_files.** A skill or a slash command, written for each turned-on coding agent in
each person's home folder, as the person. Tiny Guy writes each agent's own front matter
around the body, and a marker line (`<!-- tinyguy:<id>: written by Tiny Guy ... -->`; the
TOML command files earlier releases wrote for Gemini CLI carry `# tinyguy:<id>: ...`); turning
the plugin off removes exactly the files with that whole line. A file the person wrote at the same
path is left as it is, and links are not followed. Where each agent keeps them:

| Agent | Skill | Command |
|---|---|---|
| Claude Code | `~/.claude/skills/<name>/SKILL.md` | `~/.claude/commands/<name>.md` (`/<name>`) |
| Codex CLI | `~/.agents/skills/<name>/SKILL.md` | `~/.codex/prompts/<name>.md` (`/prompts:<name>`) |
| Grok Build | `~/.agents/skills/<name>/SKILL.md` | `~/.grok/skills/<name>/SKILL.md` (`/<name>`) |
| agy (Antigravity CLI; Tiny Guy 0.18.2 or later) | `~/.gemini/config/skills/<name>/SKILL.md` | `~/.gemini/antigravity-cli/skills/<name>/SKILL.md` (a skill: `/<name>`) |

A body is a template. Tiny Guy fills in these variables, each on one line:

| Variable | Value |
|---|---|
| `{{agents}}` | the turned-on agents' ids, comma-separated (`claude, agy`) |
| `{{person}}` | the person's login |
| `{{args}}` | where the agent puts a command's arguments (`$ARGUMENTS`; for agy the words "the text typed after the command") |
| `{{settings.<key>}}` | a setting's value (`true` / `false` for a bool) |

Any other `{{...}}` refuses the plugin. Two plugins can't write the same path.

**panels.** Static pages from `panel/`, served by the dashboard at
`/plugins/<id>/<version>/panel/...` and shown in an iframe with `sandbox="allow-scripts"` (no
`allow-same-origin`; with `allow="clipboard-write"`, so `navigator.clipboard.writeText` works
after a click):

- `agent-terminal`: a button in the agent tab row opens the panel beside the agent terminal
  (the whole screen on a phone). Its `badge_action`, when set, is called every 15 seconds
  while that terminal is on screen; a count above 0 shows on the button.
- `card`: a button under each copy's agent buttons opens the panel in a dialog.
- `system-tab`: a tab in System settings, for admins.

Every panel file is served with this Content-Security-Policy:

```
default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:;
connect-src 'none'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'; sandbox allow-scripts
```

So a panel has no inline scripts, no `fetch` or WebSocket, and an opaque origin even when its
page is opened on its own. Use relative addresses and classic `<script src>` tags (not
modules). Allowed file types: `.html`, `.js`, `.css`, `.svg`, `.png`, `.jpg`, `.webp`, `.json`.

A panel talks to the dashboard only with `window.parent.postMessage(message, "*")`, in the
messages of protocol `tg.v1`. Each has a positive integer `id`, unique among the panel's
waiting messages:

| Message | The dashboard's reply `value` |
|---|---|
| `{tg: "tg.v1", id, type: "call", request: {action, ...}}` | the plugin's handler's answer (below), run as the person |
| `{tg: "tg.v1", id, type: "context"}` | `{login, role, session: {name, label} or null, agents: [{id, label}], theme: "light" or "dark", plugin: {id, version}, location}` |
| `{tg: "tg.v1", id, type: "openAgent", agent}` | `null`; the agent terminal shows that agent's tab |
| `{tg: "tg.v1", id, type: "notify", text}` | `null`; at most 200 characters, shown under the panel |
| `{tg: "tg.v1", id, type: "resize", height}` | `null`; the frame's height in pixels (card and system-tab panels), 40 to 2000 |

The reply is `{tg: "tg.v1", id, type: "reply", ok: true, value}` or `{..., ok: false, error}`.
The dashboard also sends `{tg: "tg.v1", type: "event", name: "context", value}` when the
context changes (the theme). A message larger than 16 KB (as JSON), of another shape or from
another window is ignored. Calls: a burst of 10, then 2 a second, at most 4 waiting at once.
Notes: one every 5 seconds, shown as `<plugin name>: <text>`. A panel that navigates its frame
to another page is closed. Keys typed inside the panel stay with the panel's page (Escape
there doesn't close it). Check `event.source === window.parent` before reading a message.
[messaging/panel/tg.js](messaging/panel/tg.js) is a small client to copy.

**handle.** The program `handle` at the plugin's root answers panels' calls. The dashboard
asks Tiny Guy's root helper, which runs it:

- as the person using the panel: their uid, gid and groups, `HOME`; working folder `/`;
  umask 077; a new session; on a machine, in a transient systemd scope in their user slice
  with `MemoryMax=512M`, `TasksMax=64` and `RuntimeMaxSec=25`;
- with an environment of only `HOME`, `USER`, `LOGNAME`, `LANG`, `PATH`
  (`/usr/local/bin:/usr/bin:/bin`), `XDG_RUNTIME_DIR`, `TINYGUY_CORE` (Tiny Guy's checkout),
  `TINYGUY_PLUGIN` (its id) and `TINYGUY_PLUGIN_DIR` (its folder);
- with one call as JSON on stdin:
  `{"api": 1, "plugin": {"id", "version"}, "request": {"action", ...}, "context": {"login", "unix", "role", "session": {"name", "label", "tmux"} or null, "settings": {...}, "agents": [{"id", "label"}]}}`;
- for at most 20 seconds; its answer is one JSON object on stdout, at most 256 KB. Over time
  or over size, the panel gets an error. Whatever it leaves running (its process group, its
  scope) is killed when it ends. Its stderr is discarded.

An answer with an `"error"` string reaches the panel as a refusal (`ok: false`). A request
is at most 16 KB, and names its `action` (`[a-z][a-z0-9_-]{0,40}`). An action in
`admin_actions` is refused for anyone whose role on the machine's user list isn't admin; the
role in `context` is that role, never one the browser sent. Members may call a plugin that is
on; at most 8 handlers run at once on the machine, and 2 for one person. Each call is recorded in the root helper's
audit log (the badge action's calls are not).

**settings.** Values an admin sets in System settings → Plugins. They are stored in
`/var/lib/tinyguy/plugins.json`, which everyone on the machine can read: **never use a
setting for a secret**. The handler gets them in `context.settings`; a command reads them with
`pluginapi.settings(<id>)`; a body with `{{settings.<key>}}`. Changing one writes everyone's
agent files again.

**Reserved for a later API**: `user_services` (systemd user units shipped by the plugin,
installed as `tinyguy-plugin-<id>-<name>@.service` and enabled for each person while it is on)
and `hooks` (programs run as the person on events: `copy-added`, `copy-removed`, `agent-on`,
`agent-off`, `person-added`, with JSON on stdin and a time limit). Plugin API 1 refuses both.

### What a plugin can and can't do

It can:

- run its own programs as the people who run its commands, and its handler as the person
  using its panel, with that person's files and permissions;
- write its skills and slash commands into people's home folders (through Tiny Guy, as each
  person, at the paths above only);
- show static pages in a sandboxed frame, and talk to the dashboard with `tg.v1`;
- read its settings.

It can't:

- run anything as root, or change anything outside what is listed above: Tiny Guy installs
  its files as root, but never runs its code as root;
- read the dashboard's page, its API or another person's data from a panel (opaque origin,
  no network);
- choose which person, session or role its handler runs for: Tiny Guy sets them;
- name a command anything but `tg-*`, take a name another plugin has, or take the name of a
  program on root's PATH; its commands are never on root's or the machine account's PATH;
- install anything at a commit other than the one its tag pointed to when Tiny Guy first saw
  it (and the one the admin was shown), or from another folder of its source than the first
  one Tiny Guy saw;
- install or turn itself on: an admin does, or, for a requested plugin, the daily check on a
  machine with `[upgrade] auto = true`.

A plugin's code runs as each person who uses it and can do whatever that person can, including
reach the network from its handler and its commands. Admins install only plugins they trust.

### Rules for plugin code

- Use Tiny Guy's plugin API (below) and nothing else from Tiny Guy: other modules change
  without notice.
- Run Python with `python3 -I` and put exactly the folders you need on `sys.path` (see
  [messaging/lib/run.py](messaging/lib/run.py)).
- Pass text to other programs on stdin, not in their arguments; never put a secret in
  arguments or in a log.
- Keep a person's files in `pluginapi.state_dir()` or `pluginapi.runtime_dir()` (mode 700),
  and create files mode 600 with `O_NOFOLLOW`.
- Check everything a panel sends; the handler's input comes from the person's browser.
- In a panel, build the page with `textContent`, never `innerHTML` with data.

### The plugin API (Python), tinyguy.pluginapi

Tiny Guy 0.18.0 and later. `/opt/tinyguy/core` links to the Tiny Guy checkout; the handler
also gets `$TINYGUY_CORE`:

```python
import os, sys
sys.path.insert(0, os.path.join(os.environ.get("TINYGUY_CORE") or "/opt/tinyguy/core", "lib"))
from tinyguy import pluginapi as api
```

| Name | What it does |
|---|---|
| `API` | `1` |
| `Refused` | the exception for a refusal; its message is for the person |
| `agents()` | the turned-on coding agents, Claude Code first: `[{id, label}]` |
| `sessions()` | the machine's agent terminals, one per copy or group: `[{name, label, tmux}]` |
| `is_on(id)` | is that plugin installed and on |
| `settings(id)` | the plugin's settings (`{key: value}`; defaults where none is set) |
| `tmux(args, stdin=None, timeout=10)` | tmux as the person running it; a `CompletedProcess` |
| `Terminal.current(env=None)` | the agent terminal a program runs in, and its window's agent (`.session`, `.window`); `Refused` outside one |
| `Terminal.of(tmux_session)` | an agent terminal by its tmux session (a handler's `context.session.tmux`); `Refused` when it isn't one |
| `Terminal.agents_running()` | the turned-on agents whose windows run in it |
| `Terminal.target(agent)` | tmux's target for an agent's window; `Refused` when it isn't on or running |
| `Terminal.type_into(agent, line)` | types the line into that window (on stdin, never in arguments) and presses Enter; non-printable characters become spaces |
| `Terminal.capture(agent, lines)` | the last 1 to 2000 lines of that window |
| `Terminal.option(name)` / `set_option(name, value)` | a tmux user option (`@name`) of the session |
| `private_dir(path)` | the folder, made 700 when missing; `Refused` when it is a link, someone else's or open to others |
| `runtime_dir(id)` | the plugin's folder for this person's short-lived files (`$XDG_RUNTIME_DIR/tinyguy-<id>`, gone after a restart) |
| `state_dir(id)` | the plugin's folder for this person's lasting files (`~/.local/state/tinyguy/plugins/<id>`) |
| `handler(actions)` | answers one call: reads stdin, runs `actions[request["action"]](request, context)` (which returns a dict), writes it as JSON; a `Refused` becomes `{"error": ...}`; another exception exits non-zero (the panel gets "the handler failed") |

These stay as described for as long as Tiny Guy provides plugin API 1. A change that breaks
them is plugin API 2, and a plugin says which it needs in `[requires] plugin_api`.

### Tests

Each plugin's tests run with `python3 -m unittest discover -s <id>/tests`, against a Tiny Guy
checkout: `$TINYGUY_CORE`, or `../tinyguy` beside this repository. pluginapi reads the
machine's files from paths it takes from the environment when it is imported, so set these
before importing it (see [messaging/tests/fixture.py](messaging/tests/fixture.py)):

| Variable | Instead of |
|---|---|
| `TINYGUY_CONFIG` | `/etc/tinyguy/config.toml` |
| `TINYGUY_PLUGINS_STATE` | `/var/lib/tinyguy/plugins.json` |
| `TINYGUY_PLUGINS_DIR` | `/opt/tinyguy/plugins` |
| `TINYGUY_PROJECTS_D`, `TINYGUY_GROUPS_D` | `/etc/tinyguy/projects.d`, `groups.d` |
| `TINYGUY_LISTS_DIR` | `/var/lib/tinyguy/lists` (each person's list of copies and groups: `sessions()` and `Terminal.of()` read it) |

Tests that need tmux skip themselves when it isn't installed; CI installs it. Tiny Guy's
own container test (`tests/container/plugins.sh` in the Tiny Guy repository) installs this
working tree's plugins on a fresh Tiny Guy and runs messaging end to end.

`python3 tools/check.py` checks `catalog.toml` and every plugin's folder the way Tiny Guy
reads them. CI runs it and every plugin's tests against the newest Tiny Guy release, on every
push and pull request.

### Releasing a version

1. Set `version` in `plugin.toml`, add a `## X.Y.Z` section to `CHANGELOG.md`, and raise
   `[requires] tinyguy` if the plugin needs a newer Tiny Guy.
2. Merge to `main` with CI green.
3. Tag that commit `<path>/vX.Y.Z` and push the tag:
   `git tag messaging/v1.0.1 && git push origin messaging/v1.0.1`.
4. Publish a GitHub release for the tag, with the CHANGELOG section as its notes:
   `gh release create messaging/v1.0.1 --title "messaging 1.0.1" --notes-file <notes>`.

Tiny Guy machines see the version at their next daily check (or **Check now**), and show it as
an update, with its commit; an admin installs it from there (the install is refused if the tag
points to another commit by then). A tag is permanent: to fix a release, publish a new version.

## License

MIT, Copyright (c) 2026 Tim Gallagher. See [LICENSE](LICENSE).
