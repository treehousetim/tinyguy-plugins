# Changelog: issues

## 1.0.0 (2026-12-09)

GitHub issues, for the coding agents, through `gh` as the person, with the token Tiny Guy
uses for the copy's repository.

- `tg-issue <n>`: the issue as a brief (state, labels, assignees, description, the last
  comments with author and date) and a suggested branch, `issue-<n>-<title>` (at most 50
  characters).
- `tg-issue list [--mine] [--label LABEL]`: the open issues.
- `tg-issue start <n>`: switches to the issue's branch, made from the default branch
  (refused when tracked files have uncommitted changes), assigns the issue to the person when
  GitHub allows it, and prints the brief.
- `tg-issue comment <n> <text>`: a comment as the person.
- When GitHub refuses, the message names the token, the permission and level GitHub asked
  for (a fine-grained token: "Issues") and where to change it.
- The `/issue` command and the `tinyguy-issues` skill: read the issue, work on its branch,
  `Refs #n` / `Fixes #n` in commits, hand over to `/pr` when it is available, comment only
  when the person asks.
