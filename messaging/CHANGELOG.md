# Changelog: messaging

## 1.0.0 (2026-12-07)

Agent messaging as a plugin. It was part of Tiny Guy core up to 0.17.3 (`[agents] messaging`).
On a machine that had it on, upgrading to Tiny Guy 0.18.0 offers this plugin to an admin in
System settings → Plugins (installed by itself when `[upgrade] auto = true`).

- The commands `tg-tell`, `tg-ask`, `tg-reply` and `tg-read`, the `/tell` and `/ask` commands
  and the `tinyguy-messaging` skill, with the same texts, limits and exit statuses as in Tiny
  Guy 0.17.3.
- The Messages panel beside the agent terminal: the thread of messages, their states, a loop
  warning, Pause for the terminal, Copy thread. It replaces the switch in the tab row.
- A message log per person and agent terminal
  (`~/.local/state/tinyguy/plugins/messaging/log-<session>.jsonl`, the last 500 records).
- A setting for admins: pause messaging on the whole machine.
- Pending asks and the rate limit are kept in `$XDG_RUNTIME_DIR/tinyguy-messaging/` (Tiny Guy
  0.17.3: `$XDG_RUNTIME_DIR/tinyguy-asks/`).
