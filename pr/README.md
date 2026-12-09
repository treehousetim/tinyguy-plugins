# Pull requests

A Tiny Guy plugin. `tg-pr` opens a pull request from a copy's branch with `gh`, or updates
the one that is open, once the copy's required Tiny Guy checks have passed; the description
gets each check's result. `/pr` has the coding agent commit the work, run the checks and
write the summary before it runs `tg-pr`. The **Pull request** panel on each copy's card
shows the branch's pull request: its state, review and CI.

Requires Tiny Guy 0.18.21 or later (plugin API 1, and the copies' `[checks]`). An admin
installs it and turns it on in **System settings → Plugins**; it is on for everyone on the
machine.

## tg-pr

```
tg-pr [<copy>] [--title TITLE] [--body TEXT] [--base BRANCH] [--draft | --ready] [--run-checks]
tg-pr [<copy>] --status
```

Linked as `/opt/tinyguy/bin/tg-pr` while the plugin is on. It runs as the person who runs it,
in a copy's terminal, its agent terminal or any other shell of theirs. Without `<copy>`, the
copy is the one the current folder is in (`~/projects/<copy>`, or a copy inside a group's
folder).

It refuses, with the reason on stderr and exit status 1, when:

- the copy's HEAD is detached, or its branch is the repository's default branch (origin's
  HEAD as the clone recorded it, else GitHub's answer);
- `git status` lists anything: changed, staged or untracked files (ignored ones don't count);
- the branch has no commits that `origin/<base>` doesn't have;
- a **required** check (`[checks]` in the copy's `.tinyguy.toml`, `required = true`) has
  failed, timed out, wasn't run, was stopped or has never run, or the copy's checks are
  running. Checks that aren't required don't stop it. The results are Tiny Guy's last ones,
  in `~/.config/tinyguy/serve/<copy>/checks.json`; `dev check <copy>` (or the dashboard's
  Run checks) records them. `--run-checks` runs every check first, the same way (the
  checks' own output goes to their logs, whose paths tg-pr prints for the ones that didn't
  pass), and then goes on.

Then it asks GitHub for the pull request from the branch (one from this repository's
branch, not a fork's branch of the same name):

1. **The push.** When GitHub's branch isn't at the copy's last commit, it pushes the branch
   to `origin` under the same name (setting it as the branch's upstream when it has none).
   It refuses when GitHub's branch has commits the copy doesn't have: bring them in first
   (`git pull`). It never force-pushes.
2. **No open pull request:** it opens one into `--base` (default: the default branch), as a
   draft with `--draft`, ready for review with `--ready`, and otherwise as the plugin's
   setting says. The title is `--title`, else the subject of the branch's only commit, else
   the branch's name in words (`feat-export` → "Feat export"). The description is the
   summary, then the Checks section.
3. **An open pull request:** it rewrites only the Checks section of the description. The
   title, the rest of the description and the draft state stay as they are; when you
   passed a summary, a title, `--draft` or `--ready`, it says it didn't use them.

**The summary** is `--body`, or stdin when stdin is a pipe or a file (a heredoc:
`tg-pr --title 'Export to CSV' <<'EOF'` ... `EOF`). It can be empty. It reaches `gh` on stdin,
never in its arguments.

**The Checks section** is between the lines `<!-- tg-pr:checks -->` and
`<!-- /tg-pr:checks -->`: a heading, one line per check with "(required)" for required ones,
its result and how long it took ("passed in 12.3 s", "failed in 4.0 s (exit 2)", "never
run"; ", before the branch's last commit" when it finished before that commit was made),
and the commit tg-pr ran at. A description without those lines (one written by hand) gets
the section at its end.

**The output** is plain lines: what it pushed (or that GitHub already had the commit), what
it opened or rewrote, what it didn't use, and the pull request's address on the last line.

**`--status`** prints the branch's pull request (the open one, else the newest closed or
merged one): its number and title, its address, its state (open, draft or ready for review,
closed, merged), its branch and base, the review decision with each reviewer's latest
review, and CI: failing, pending or passing, with the counts and each failing and pending
check (the failing ones with their addresses). With none: `No pull request for <branch> in
<owner>/<repo>.`

### GitHub access

`gh` and `git` run as the person. When Tiny Guy links a token for the repository
(`~/.config/tinyguy/github/repo/<owner>__<repo>.token`: the person's own token covering it,
else a shared one), `gh` gets it as `GH_TOKEN` in its environment; otherwise `GH_TOKEN` is
left as it is, and without one `gh` uses its own login. `git push` uses Tiny Guy's credential
helper, which reads the same link. So tg-pr works the same in the agent terminal (where Tiny
Guy already sets `GH_TOKEN`) and in the copy's own terminal (where it doesn't). With no
access, it says so and names Settings → GitHub tokens.

## /pr and the tinyguy-pr skill

`/pr [notes]` (Claude Code; `/prompts:pr` in Codex CLI; `/pr` in Grok Build and agy) tells
the agent to:

1. find the copy, and stop when its branch is the default branch;
2. commit the work (asking about files it didn't change, and never committing secrets);
3. run `dev check <copy>`, fixing what fails or stopping and saying which check fails;
4. run `tg-pr --status`, and skip the summary when a pull request is open;
5. write a title and a short summary from the branch's commits and diff;
6. run `tg-pr --title '<title>'` with the summary on stdin (`--draft` or `--ready` when the
   person asked);
7. report what tg-pr printed, and fix or report a refusal.

It never force-pushes, merges, or opens or edits a pull request with `gh` itself. Claude Code
may run `tg-pr` for `/pr` without asking. The skill `tinyguy-pr` describes tg-pr and these
rules for when the person asks for a pull request without `/pr`.

## The Pull request panel

A **Pull request** button on each copy's card opens the panel. It reads GitHub as the person
(through the plugin's handler, with the same token as tg-pr) when it opens and on
**Refresh**:

- The branch's pull request: number and title, its address with **Copy link** (the panel's
  sandboxed frame can't open other pages), its state, branch and base, its review decision
  with each reviewer's latest review, and CI (passing with the count, running, or failing
  with the failing checks' names). Only failing CI and changes requested are marked.
- With no open pull request: one line saying so, and then either why one can't be opened
  now (the same refusals as tg-pr, apart from GitHub's) or **Open draft pull request**. That
  button runs tg-pr's work as a draft with an empty summary, so the description has only
  the Checks section: the person adds the summary on GitHub, or runs `/pr` instead for one
  written from the branch's changes. It doesn't run the checks, and the handler's 20
  seconds limit it to a push GitHub takes quickly.
- On a group's card: one section per copy in the group's folder.

## Settings

**Open pull requests as drafts unless tg-pr is given --ready** (off by default): what tg-pr
and `/pr` do when neither `--draft` nor `--ready` is given. The panel's button always opens
a draft.

## What it keeps

Nothing of its own: it reads the copy, Tiny Guy's checks results and GitHub, and writes
only to GitHub (the push and the pull request).
