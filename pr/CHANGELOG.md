# Changelog: pr

## 1.0.0 (2026-12-09)

- `tg-pr`: opens a pull request from a copy's branch with `gh`, or rewrites the Checks
  section of the open one. It refuses on the default branch or a detached HEAD, with
  uncommitted changes, with no commits beyond the base, and while a required Tiny Guy check
  hasn't passed or the checks are running. It pushes the branch when GitHub doesn't have
  its last commit and never force-pushes. `--title`, `--body` or stdin for the summary,
  `--base`, `--draft`, `--ready`, `--run-checks`, and `--status` for the pull request's
  state, reviews and CI.
- `/pr` and the `tinyguy-pr` skill: commit, run the checks, write the summary, run `tg-pr`.
- The Pull request panel on each copy's card (and each group's): the branch's pull
  request with its state, review and CI, Refresh, Copy link, and Open draft pull request
  when there is none.
- A setting for admins: open pull requests as drafts unless tg-pr is given `--ready`.
