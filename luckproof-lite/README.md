# Luckproof Lite

**Better AI prompts, and a check that they work.**

Luckproof Lite helps Claude improve your prompt, then check if the new one is really better or just got lucky.

## Why use it

Try 20 prompts and one will score highest, even if none is really better. In our simulation of 20 equal versions, an ordinary test was fooled 15% of the time. Allowing for the number of tries cut that to about 1%.

## Try it

- "Make this prompt more effective: Write a reply to an unhappy customer."
- "The new prompt got 168 of 200 right. The old one got 162. Is that real?"
- "I tried 20 prompts. The best got 90 of 100 and my old one got 80. Should I switch?"

## What's inside

| Skill | What it does |
|---|---|
| `improve-prompt` | Finds why a prompt fails, rewrites it and helps you test it |
| `check-result` | Tells you if an improvement is real, and how big it could be |

There is nothing else to set up. The plugin contains only written instructions. It runs no programs of its own, collects no data and connects to no outside service.

## Good to know

- Claude does the calculation with its own code tool. If that is turned off, it will say it can't give a verdict.
- It can't tell whether your test questions are good ones, and it can miss very small gains.
- Testing a prompt uses some of your Claude usage. Claude asks first.

## Fix a problem

If Claude doesn't use the plugin, mention it by name: "Use Luckproof to check this result."

Questions or problems? [Open an issue](https://github.com/dan4o9lex/luckproof/issues).

Luckproof Lite is an independent plugin, not made by Anthropic. License: MIT.

[Privacy](https://github.com/dan4o9lex/luckproof/blob/main/luckproof-lite/PRIVACY.md)
