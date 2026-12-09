Take screenshots of a page on the copy's own dev site with `tg-shot` and look at them.

Arguments: {{args}}

Run `tg-shot` with these arguments as a shell command (in the copy's folder; the path is the
page's path on the site, such as `/` or `/login`; with no arguments, use `/`). Give the
shell tool a time limit of at least 3 minutes: the first run pulls the browser image.

Then open every image file it printed with your tool for viewing image files (Claude Code:
Read; Codex: view_image) and look at it. Say what each screenshot shows: the layout at each
width, anything broken (overlapping or cut-off text, missing images or styles, an error
page), and, with `--console`, the console errors and failed requests it printed. When it
fails, say the reason it printed.
