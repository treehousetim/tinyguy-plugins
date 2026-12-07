Ask another coding agent in this Tiny Guy agent terminal a question and wait for its
answer. The first word of the arguments is the agent's id ({{agents}});
the rest is the question.

Arguments: {{args}}

Run `tg-ask <agent> '<question>'` as a shell command, with the question quoted for the
shell. Send it once, as written. tg-ask waits up to 10 minutes for the answer; if your
shell tool has a time limit, set it to more than 10 minutes, or add `--wait SECONDS`
(less than that limit) after the agent's id.

- When it prints `[answer from <agent>]` and the answer: say what the other agent
  answered, then use the answer to continue the person's task.
- When it exits with status 3 (no answer in time): say so and carry on with what you
  can. A later answer is typed into this window as
  `[late answer from <agent> to ask <id>] <answer>`.
