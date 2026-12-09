Open a pull request for this Tiny Guy copy's branch with `tg-pr`, or update the one that
is open. Never force-push, never merge, and never open or edit the pull request with
`gh` or `git push` yourself: `tg-pr` does both.

Notes from the person: {{args}}

1. **The copy.** In a copy's agent terminal it is the current folder (`~/projects/<copy>`).
   In a group's terminal, work in the member copy's folder, or pass its name to `tg-pr`
   and `dev check`; ask the person which copy when it isn't clear. The branch must not be
   the default branch: if it is, stop and ask the person what to name a branch.
2. **Commit the work.** Run `git status`. Commit the changes that belong to this work,
   with a message that says what changed. Ask the person about files you didn't change or
   aren't sure of. Never commit secrets (`.env` files, tokens, keys).
3. **Run the checks.** Run `dev check <copy>` (every check of the copy's `.tinyguy.toml`).
   When a required check fails, read its output, fix the cause, commit, and run the checks
   again. When you can't make it pass, stop and tell the person which check fails and why.
   A repository without checks skips this step.
4. **See if a pull request is open.** Run `tg-pr --status`. When one is open, skip step 5:
   `tg-pr` changes only the Checks section of an open pull request.
5. **Write the summary** from the branch's commits and diff against the default branch
   (`git log --oneline origin/<default>..HEAD`, `git diff origin/<default>...HEAD`):
   - a title of at most 70 characters that says what the change does;
   - 2 to 8 lines of Markdown: what changes and why, what someone reviewing it should
     look at, and how it was tested. No list of the checks: `tg-pr` adds their results.
6. **Run tg-pr**, with the summary on stdin:

   ```
   tg-pr --title '<title>' <<'EOF'
   <summary>
   EOF
   ```

   Add `--draft` when the person asked for a draft, or `--ready` for one ready for review
   (without either, the machine's setting decides; drafts: {{settings.draft_default}}). In a group's
   terminal, add the copy's name: `tg-pr <copy> --title ...`.
7. **Report** what `tg-pr` printed: what it did and the pull request's address. When it
   refuses, it says why on stderr (uncommitted changes, a required check that hasn't
   passed, commits on GitHub's branch that this copy doesn't have): fix that when it is
   part of this work, and run it again; otherwise tell the person.
