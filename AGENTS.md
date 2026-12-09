# AGENTS.md

Writing rules for agents that edit this repo. They apply to code, comments, docstrings, Markdown and commit messages.

## Architecture

`ARCHITECTURE.md` holds the layer map, the numbered invariants, the change map and the wheel seam contract. Read it before moving a module boundary, adding a wheel model or changing `bridge.js`.

`DEBUGGING.md` documents the CDP session tool (`tools/cdp_debug.py`) and the chrome-devtools-mcp alternative. Start one at the beginning of a session when the work needs the live game's runtime.

## Characters

- Stay inside plain ASCII: `-`, `->`, `"`, `'`, `...`, `*`.
- Em dashes and en dashes are banned outright. So are curly quotes, ellipsis and arrow characters, non-breaking spaces and box-drawing rules.
- Sentence breaks belong in the punctuation: a comma, a colon, a semicolon or a full stop.

## Comments

- A clear name beats a comment. New code should read without them, so aim for none.
- Where one is unavoidable, keep it to a single line and spend it on the why: a hardware quirk, an off-by-one in a protocol, a workaround.
- Restating the next line, tracking history, or parking commented-out code is noise. Delete it.
- Comment blocks and banners are not used here; if a section needs a signpost, it needs a function or a module.

## Docstrings

- Welcome on public modules, classes and functions: one line on what it does.
- Add a second line only for what a reader cannot infer: units, ranges, ordering, protocol quirks.
- No parameter tables that repeat the signature, and no prose that repeats the module table in `README.md`.

## Keep it terse

- Short sentences, concrete nouns, no filler.
- Describe the current behaviour; leave how it got there out of it.
- Prefer deleting a sentence to trimming its words.
