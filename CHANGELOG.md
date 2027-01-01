# Changelog

## 0.5.0

- New: `improve-prompt` writes more effective prompts, then tests whether they really work better.

## 0.4.0

- New name: Luckproof, formerly Result Skeptic. History saved under the old name still works.
- New icon and clearer introduction.

## 0.3.0

- Uses about 70% less text in our sample workflow.
- `search_runs` returns one line per variant. Pass `detail` for full records.
- `log_run` saves a batch in one call. **Changed:** `score` and `seed` are now the lists `scores` and `seeds`.
- Shorter tool descriptions, skills and reports.
- Added the MIT license.

History saved by earlier versions still works.

## 0.2.0

- Split the server into small modules: log, claims, statistics, leakage, validation.
- Added type, size and range checks on every argument.
- Made the experiment log private to your user account.
- Fixed: very large paired comparisons could be slow.
- Fixed: very small scores could be mistaken for scores that never vary.
- Fixed: names with accented capitals did not match their lowercase form.
- Fixed: unusual characters or `NaN` in a request could stop the server or save bad data.
- A win now also needs its interval to exclude zero.
- Added tests, a methods guide and a security guide.

## 0.1.0

- First version.
