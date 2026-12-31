# How a verdict is reached

**In short:** a win counts only if it is larger than noise after allowing for how many variants you tried.

## Which test is used

| You provide | Test | What it needs |
|---|---|---|
| Scores from separate runs | Welch t-test | 3 or more runs per side, ideally 5 |
| Matched scores | Paired t-test | 3 or more pairs |
| Right or wrong per question, matched | Exact McNemar test | 3 or more pairs, with a warning under 10 disagreements |
| Correct and total counts | Two-proportion test, Newcombe interval | 30 or more questions per side |

## Why trying more variants raises the bar

The best of many tries often looks good by luck. The false-positive rate (`alpha`, 5% by default) is divided by the number of variants tried. This is the Bonferroni correction. It is simple and cautious, so it can miss small real gains.

We simulated 1,500 contests where 20 variants were all identical to the baseline, with 5 runs each. The best variant passed an ordinary test 15% of the time, and the corrected test 1% of the time.

## Verdicts

| Verdict | Meaning |
|---|---|
| `supported` | The p-value is below the bar and the interval excludes zero |
| `real_but_small` | Same, but the gain is below your `min_effect` |
| `worse` | The candidate reliably lost |
| `not_supported` | The gap could be noise. This does not mean the two are equal |
| `insufficient_evidence` | Too few runs, or scores that never vary |
| `not_comparable` | The two sides used different eval sets |

## Assumptions to know about

- Runs are independent. Repeating the same seed does not add evidence.
- With under 5 runs, the t-tests lean on scores being roughly bell-shaped.
- "Runs needed" is a rough estimate at 80% power. It uses your `min_effect`, or the observed gain if you did not set one, and observed gains tend to run high.
- Leakage is measured as the share of a test example's 8-word chunks found in a single training row. The default cutoff is 60%.
