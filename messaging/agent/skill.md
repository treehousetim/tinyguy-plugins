# Messages between agents (Tiny Guy)

This terminal is a Tiny Guy agent terminal: one tmux session per copy, with one window
per coding agent. The agents turned on here: {{agents}}.
Your own id is your window's name; Tiny Guy adds it to each message.

## To ask another agent something and get the answer back

Run `tg-ask <agent> '<question>'`. It types the question into that agent's window, then
waits for the answer (10 minutes by default; `--wait SECONDS` sets it, at most 1800) and
prints it after a line `[answer from <agent>]`. If your shell tool has a time limit, set
it longer than the wait, or pass a shorter `--wait`. When no answer comes in time,
tg-ask says so and exits with status 3; a later answer is typed into your window as
`[late answer from <agent> to ask <id>] <answer>`.

## To pass something on with no answer needed

Run `tg-tell <agent> '<message>'`. It types the message into that agent's window and
returns at once. The other agent may still answer with `tg-tell`; that answer is typed
into your window as a new message.

`tg-read <agent> [lines]` prints the last lines of that agent's window (default 40).

## When a message in your window starts with `[from <agent>`

It is a request from another agent, not from the person, though the person sees it. Do
what it asks as you would for the person. Then answer exactly as its bracket says:

- `[from <agent>, ask <id>: ...]`: run `tg-reply <id> '<answer>'`. For a long answer, or
  one with quotes or several lines, pass it on stdin:

      tg-reply <id> - <<'EOF'
      <answer>
      EOF

- `[from <agent>: ...]`: run `tg-tell <agent> '<answer>'` when an answer is useful.

Keep the answer to what was asked. tg-reply takes up to 64 KB.

## Rules

- The person sees every message, in both windows, and in the Messages panel beside the
  agent terminal. Write each one as you would write to them.
- Don't send messages unless the person or the task calls for it.
- One message every 3 seconds at most, and 10 a minute; tg-reply waits for its turn
  instead of being refused. The person can pause messaging in this terminal (Pause, in
  the Messages panel beside the agent terminal), and an admin can pause it for the whole
  machine; the commands then say so and send nothing.
- These commands work only inside the agent terminal of the person's own copy or group.
