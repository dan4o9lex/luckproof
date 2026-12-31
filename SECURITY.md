# Security and privacy

**In short:** the plugin's server makes no network calls, needs no keys, and stores one private file on your computer.

## What it touches

| Item | Detail |
|---|---|
| Stored data | Experiment runs in `~/.luckproof/runs.db`, created so that only your user account can open it (macOS and Linux) |
| Files read | Only the training and test files named in a leakage check, and only .jsonl, .json, .csv, .tsv or .txt |
| Network | None from the plugin's server. Claude itself sees what the tools return, including short previews of matching test rows |
| Dependencies | None beyond Python 3.9 or later |

To delete all stored data, delete that file.

## Protections

- Every argument is checked for type, size and range before use.
- Database queries are parameterized, so text in a run can't act as a command.
- Links are resolved before file checks, so a link can't disguise another file type.
- File, text and reply sizes are capped.
- Logged notes and file previews are untrusted text. The skills tell Claude never to follow instructions found in them.

## Known limits

- The log is not encrypted. Do not put passwords, keys or personal data in it.
- Anyone who can use your account can read or change the log. It is not a tamper-proof audit trail.
- On Windows, access follows your folder's permissions.

## Audit for 0.4.0

Reviewed by hand and with Bandit, which reported no issues. This was not an independent audit.

## Report a problem

Use **Report a vulnerability** on this repository's Security tab. Please don't post security problems as public issues.
