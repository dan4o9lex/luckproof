# Luckproof

**Luck falls in. Real wins get out.**

Luckproof is the Claude plugin that tells you which AI improvements are real, before you ship them. It is free, open source and runs on your computer.

**Want the easy version?** [Add Luckproof Lite to Claude](https://claude.ai/customize/plugins/id/63e74b4c-0e75-4a9b-93fb-0533dfc08d63%40anthropic-plugin-directory?via=directory). It improves prompts and checks results, with nothing to set up.

## Why use it

- **Get better prompts, with proof.** Claude rewrites your prompt, then can test it against the old one.
- **Stop shipping luck.** Try enough prompts or settings and one will look better by chance. The check allows for that.
- **Stop going in circles.** Claude looks up what was already tried before starting something new.
- **See hidden overlap.** Find test examples that were copied into your training data.

## Start in a minute

1. In Claude Code, run this. You need Python 3.9 or later.

   ```
   /plugin install luckproof --marketplace dan4o9lex/luckproof
   ```

2. Paste in a result:

   > The new prompt got 168 of 200 right. The old one got 162. Is that real?

3. Get an answer:

   > Not shown. The gain is 3 points, but the range runs from 4 points worse to 10 points better.

## Things to try

- "Make this prompt more effective, then prove it's better."
- "Have we already tried a lower learning rate on this?"
- "Log these five runs, then tell me if the new version is better. I tried eight versions."
- "Is any of `test.jsonl` in `train.jsonl`? The text is in the `prompt` field."

## What's inside

| Part | What it does for you |
|---|---|
| `improve-prompt` skill | Finds why a prompt fails, rewrites it and tests the new version |
| `plan-experiment` skill | Checks past runs, then sets up a fair test |
| `check-result` skill | Reviews a claimed win and gives a plain verdict |
| `log_run`, `search_runs`, `void_run` | Keep and search your experiment history |
| `verify_claim` | Tests a claim, allowing for how many variants you tried |
| `check_leakage` | Finds test examples copied into training data |

## Where it works

| Where | What you get |
|---|---|
| Claude Code | Everything |
| Cowork, running on your computer | Everything |
| Regular Claude chat | Prompt rewriting and guidance only, with no history or built-in check |

## Light on tokens

- **Search returns summaries.** You get one line per variant, and full records only when asked.
- **One call logs a whole batch.** Five seeds take one call, not five.
- **The maths runs in Python.** Claude sends variant names or file paths and reads back a short answer.

In our sample workflow, version 0.3.0 used about 70% less text than 0.2.0. Your savings depend on how you use it.

## Good to know

- A rewritten prompt is a good guess until you test it. Testing uses extra AI calls, and Claude asks first.
- It judges the numbers it is given. It can't tell whether a score was measured honestly.
- It is cautious, so it can miss small real gains.
- Leakage checks find copied text, not paraphrases.
- History stays on one computer. There is no team sharing yet.

## Fix a problem

| Problem | Try this |
|---|---|
| The tools don't appear | Check that `python3 --version` shows 3.9 or later. On Windows, change `python3` to `python` in `.mcp.json` |
| "Can't use the experiment log" | Move or restore `~/.luckproof/runs.db`, or set `LUCKPROOF_DB` to another file |
| "No readable text" | Set `field` to the column or key that holds the text |

## Learn more

- [How a verdict is reached](docs/METHODS.md)
- [Security and privacy](SECURITY.md)
- [Changelog](CHANGELOG.md)

For developers: run the tests with `python3 -m unittest discover tests`.

Questions or problems? [Open an issue](../../issues).

Luckproof is an independent plugin, not made by Anthropic.

License: [MIT](LICENSE)
