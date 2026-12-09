# Pull requests from a Tiny Guy copy (tg-pr)

`tg-pr` opens a pull request from a copy's branch with `gh`, as the person, or updates the
one that is open. The person runs `/pr` to have you do the whole job; follow that
command's steps whenever you open or update a pull request.

## What tg-pr does

- It works on the copy the current folder is in (`~/projects/<copy>`), or the one named:
  `tg-pr <copy>`.
- It refuses when the copy is on the repository's default branch, has a detached HEAD,
  has uncommitted changes (untracked files included), or has no commits beyond the base
  branch, and while any **required** Tiny Guy check (`[checks]` in `.tinyguy.toml`) is
  failing, has never run, or is running. `dev check <copy>` runs the checks;
  `tg-pr --run-checks` runs them first and then goes on.
- It pushes the branch when GitHub doesn't have its last commit. It refuses when GitHub's
  branch has commits the copy doesn't (`git pull` first). It never force-pushes.
- With no open pull request it opens one: the title from `--title` (else the only commit's
  subject, or the branch's name), the description your summary (`--body '<text>'`, or on
  stdin) followed by a **Checks** section with each check's last result and time. `--draft`
  or `--ready`; without either, the machine's setting decides (drafts: {{settings.draft_default}}).
  `--base <branch>` targets another branch than the default one.
- With an open pull request it rewrites only the Checks section. It leaves the title, the
  summary and the draft state as they are, and says so when you passed them.
- `tg-pr --status` prints the pull request's state, its reviews and its CI.

It prints what it did, then the pull request's address on the last line. Exit status 1
with the reason on stderr when it refuses.

## Rules

- Never merge a pull request, never force-push, and don't open or edit one with `gh`
  directly: `tg-pr` keeps the Checks section right.
- Don't try to get around a refusal (no skipping a required check, no pushing to the
  default branch). Fix the cause or tell the person.
