Send a message that needs no answer to another coding agent in this Tiny Guy agent
terminal. The first word of the arguments is the agent's id ({{agents}});
the rest is the message.

Arguments: {{args}}

Run `tg-tell <agent> '<message>'` as a shell command, with the message quoted for the
shell, and report what it printed. Send it once, as written; don't add to it. The other
agent may still answer with tg-tell; its answer is typed into this window as a new
message. To get an answer back here, use tg-ask instead.
