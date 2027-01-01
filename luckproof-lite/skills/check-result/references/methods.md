# How to calculate the verdict

Start with a 5% error rate. Divide it by the number of versions tried, not counting the original. Call the result **the bar**. Use it for both the p-value and the interval, so 20 versions means a bar of 0.25% and a 99.75% interval.

A gain is **really better** only if the p-value is below the bar and the whole interval is above zero. It is **worse** if the p-value is below the bar and the whole interval is below zero. Otherwise it is **not proven**. For scores where lower is better, such as errors, flip the sign first.

## Right or wrong on the same questions

Count the questions only the new version got right, and the questions only the old version got right. Ignore the rest. Use the exact two-sided McNemar test, which is a binomial test at 50% on those two counts. For the interval, use a paired t interval on the differences (new minus old, each 1, 0 or -1). Warn if fewer than 10 questions differ.

**Known example:** 25 questions differ out of 75, with 20 won by the new version and 5 by the old. With one version tried, p is about 0.0041 and the gain is 20 points.

## Correct and total counts

Use this when you don't know which questions each version got right. It needs 30 or more questions per side. Use a two-sided pooled two-proportion z test. For the interval, use Newcombe's method: a Wilson interval for each side, then combined.

**Known example:** 162 of 200 against 168 of 200, with one version tried. The gain is 3 points, p is about 0.43, and the interval is about -4.5 to 10.5 points. Verdict: not proven.

## Scores from separate runs

This needs 3 or more runs per side, and 5 is better. Use a two-sided Welch t test and its interval. If the scores never vary, say that luck can't be measured.

**Known example:** 80.2, 81.4, 79.6, 80.9, 81.1 against 82.6, 81.5, 83.4, 81.9, 82.3. The gain is 1.7 and p is about 0.006. With one version tried, the interval is about 0.64 to 2.76: really better. With 20 tried, it is about -0.29 to 3.69: not proven.
