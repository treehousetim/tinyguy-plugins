# Fixing a Tiny Guy copy's errors

This terminal is a Tiny Guy agent terminal: a copy's (or a group's) folder in
`~/projects`. A copy whose `.tinyguy.toml` has an `[errors]` table names the log files and
compose services its errors are written to; Tiny Guy reads them on demand.

## Reading the errors

- `tg-errors-brief [<copy>]`: the top 5 error groups, newest first, numbered: each one's
  level (fatal, error or warning), count, last seen time, source, message and the first
  lines of its stack trace that are the project's own code (library and vendor frames
  left out). `--top N` lists more, `--frames N` shows more lines of each, `--since-start`
  only the errors since the site last started. Without a copy it uses the copy of the
  folder it runs in (each of a group's copies in the group's folder).
- `tg-errors-brief --pick [<copy>] [<n> | <text>]`: one error in full, by its number, by
  text in its message, or by default the most frequent fatal error, else the most
  frequent error.
- `dev errors <copy>` (`--json`, `--since-start`): Tiny Guy's own full list.

The numbers are places in a list ordered by time, newest first: they move when newer
errors come in, so pick by number only from a list you have just read.

## Fixing one

1. Pick it (`tg-errors-brief --pick ...`).
2. Follow its stack trace to the project's own code. Paths may be inside a container
   (`/var/www/html/...`, `/app/...`); the copy's compose file says which folder of the
   repository is mounted there.
3. Reproduce it if you can: the request (the site's address is `SITE_URL` in
   `dev env <copy>`), a command, or a failing test; read the errors again to see it counted.
4. Fix the cause; add or change a test when the project has tests.
5. Run the copy's checks if it has any (`dev check <copy>`), reproduce it again and read
   the errors again: the error's count and last seen time stay the same when the fix works
   (`dev restart <copy>` first when the site has to load the change, then `--since-start`).
6. Report the error, its cause, what you changed, and what the checks and the second read
   showed, including what you couldn't reproduce or confirm.

## Rules

- Work only on the copy and its own development data. Never connect to, read from or
  change production data or production services.
- Don't commit, push or open a pull request unless the person asked for it.
- Don't delete or empty log files to make errors go away.
