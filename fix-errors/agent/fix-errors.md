Fix one of this Tiny Guy copy's errors: the errors its logs show, which Tiny Guy lists with
`dev errors <copy>` (from the `[errors]` table of the copy's `.tinyguy.toml`).

Arguments: {{args}}

The arguments are optional: first a copy's name (when this terminal is a group's, with
several copies), then which error: a number from the list, or text from its message. With
no number or text, work on the most frequent fatal error, else the most frequent error.

1. **Pick the error.** Run `tg-errors-brief --pick` followed by the arguments, each quoted
   for the shell (`tg-errors-brief --pick` alone when there are none). It reads
   `dev errors <copy> --json` and prints the error it picked in full: its level, how many
   times it happened and when last, its source, its message and its stack trace with
   library and vendor frames folded. When it prints the list without picking one (no
   errors, or no `[errors]` table), tell the person what it says and stop. To see the
   others, run `tg-errors-brief` (the top 5) or `dev errors <copy> --json` (all of them).
2. **Find the code.** Follow the stack trace to the project's own files. Paths in it may
   be inside a container (`/var/www/html/...`, `/app/...`): the copy's compose file says
   which folder of the repository is mounted there. Read the code around each frame
   before changing anything.
3. **Reproduce it** if you can: the request that causes it (the copy's site address is
   `SITE_URL` in `dev env <copy>`), a command, or a test that fails the same way. Then run
   `tg-errors-brief <copy> --since-start` or `dev errors <copy>` and check that your
   reproduction added to the error's count or moved its last-seen time.
4. **Fix the cause**, in the copy's code. Add or change a test when the project has tests.
5. **Check it.** Run the copy's checks if it has any (`dev check <copy>`), reproduce the
   error again, then read the errors again (`tg-errors-brief <copy>` or `dev errors
   <copy>`): its count and last-seen time stay the same when the fix works. When the site
   has to restart to load the fix, `dev restart <copy>`, then use `--since-start`.
6. **Report**: which error it was, its cause, what you changed (files and why), how you
   reproduced it, and what the checks and the second read of the errors showed. Say so
   plainly when you couldn't reproduce it or couldn't confirm that it stopped.

Rules:
- Work only on this copy and its own development data. Never connect to, read from or
  change production data or production services, even when the copy's settings name them.
- Don't commit, push, or open a pull request unless the person asked for it.
- Don't delete or empty the log files to make errors go away.
