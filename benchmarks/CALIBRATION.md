# Calibrating address confidence

The reference model estimates the chance that a pair carries a **same** label under the [benchmark's mix of addresses](SOURCES.md). It combines the existing component score with three separate indicators for house-number conflict, unit conflict and one missing unit. Keeping these distinctions improved both ranking and probability error on the test sample.

## What the caller receives

For `45 N Maple St Apt 4B, Boston MA 02108` with the same city, state and ZIP on both sides, the default estimates are

| Other street line | Evidence score | Confidence at 50% prior |
| --- | ---: | ---: |
| 45 North Maple Street #4B | 100 | 99.80% |
| 45 N Maple St | 82 | 64.96% |
| 45 N Maple St Apt 4C | 32 | 2.31% |
| 46 N Maple St Apt 4B | 8 | 5.60% |

The second and third rows differ because missing information and an explicit contradiction have different meanings. Unit conflicts received a particularly strong learned penalty in a sample with many deliberately selected apartment comparisons. These relative weights may change in another population.

## Experiment

With Python 3.12 or later, run `uv run --locked --group calibration python calibrate.py` to refit on development and evaluate on test. Add `--export` only to replace [the bundled coefficients](../address_match/reference.json). Normal scoring does not require scikit-learn.

The [snapshot](calibration.csv) has 4,320 development and 4,320 test rows. We fit using only the 4,274 scorable development rows. All methods below use the same 4,226 scorable test pairs (97.82% coverage). We withheld confidence for 43 French, 41 Connecticut and 10 international test pairs that the parser could not handle. This comparison measures performance conditional on parsing. The [original benchmark](../benchmark.py) also reports ranking with failed parses scored at zero.

The splits keep French municipalities, Edmonton buildings, Connecticut ZIP groups and international source IDs separate within their respective sources. The international subset was already used to evaluate the raw scorer. The comparison informed the choice of the reference model, so an independent production sample remains necessary.

### Results

The first eight rows each fit a sigmoid on one similarity measure for a common comparison. Exact and token-based formulas use uppercase text with punctuation removed. Jaccard compares sets of words. Dice compares sets of overlapping three-character strings. The digit guard sets Levenshtein similarity to zero if digit runs differ. The remaining rows evaluate different treatments of the component score.

| Formula | ROC AUC ↑ | Brier ↓ | Log loss ↓ | ECE-10 ↓ |
| --- | ---: | ---: | ---: | ---: |
| Exact + sigmoid | 56.36% | 0.23411 | 0.65410 | 0.19% |
| Levenshtein + sigmoid | 71.62% | 0.21365 | 0.61269 | 5.92% |
| Damerau–Levenshtein + sigmoid | 71.58% | 0.21386 | 0.61321 | 5.93% |
| Jaro–Winkler + sigmoid | 73.15% | 0.21021 | 0.60781 | 6.50% |
| Digit guard + Levenshtein + sigmoid | 70.59% | 0.20120 | 0.58465 | 2.21% |
| Token Jaccard + sigmoid | 82.73% | 0.17060 | 0.50529 | 12.02% |
| Trigram Dice + sigmoid | 79.25% | 0.18945 | 0.55169 | 9.67% |
| Components + sigmoid | 91.03% | 0.10459 | 0.34400 | 6.76% |
| Components divided by 100 | 91.03% | 0.10785 | 0.37836 | 8.58% |
| Components + isotonic | 92.10% | 0.09353 | 0.30800 | 2.19% |
| Components + beta | 90.99% | 0.10535 | 0.33779 | 6.63% |
| **Components + beta and conflict indicators** | **95.57%** | **0.07859** | **0.25911** | **2.83%** |

Brier loss is the mean squared difference between predicted probability and the binary label. Log loss penalizes confidently wrong predictions more severely. ROC AUC measures ranking. ECE-10 is the count-weighted absolute difference between mean prediction and observed frequency within ten equal-width bins. A nearly constant forecast can have low ECE while distinguishing very few pairs, as seen with exact comparison. We favored the lowest Brier and log losses. Isotonic calibration produced lower ECE than the reference model. Ties introduced by isotonic fitting and clipping can change AUC.

### What a cutoff would do

At the default 50% prior, 2,108 of the 4,226 scorable test pairs were labeled the same. Precision is the share of accepted pairs that were correct. Recall is the share of those 2,108 matches accepted. The 94 pairs without an estimate need separate handling.

| Accept confidence at or above | Correct matches | False matches | Precision | Recall |
| --- | ---: | ---: | ---: | ---: |
| 50% | 1,817 | 156 | 92.09% | 86.20% |
| 70% | 1,548 | 14 | 99.10% | 73.43% |
| 80% | 1,481 | 7 | 99.53% | 70.26% |
| 90% | 1,416 | 3 | 99.79% | 67.17% |
| 95% | 1,279 | 1 | 99.92% | 60.67% |

Moving from 80% to 90% prevented four false matches and missed 65 additional true matches. These are examples from the frozen sample. The API applies no cutoff. Recheck the tradeoff on your own candidate pairs before automating decisions.

### Reliability on held-out data

| Confidence band | Pairs | Mean predicted | Observed same |
| --- | ---: | ---: | ---: |
| 0–10% | 1,525 | 3.42% | 4.39% |
| 10–20% | 236 | 14.25% | 24.15% |
| 20–30% | 208 | 24.21% | 29.81% |
| 30–40% | 152 | 34.73% | 32.24% |
| 40–50% | 132 | 44.50% | 42.42% |
| 50–60% | 195 | 54.85% | 67.69% |
| 60–70% | 216 | 64.81% | 63.43% |
| 70–80% | 74 | 74.62% | 90.54% |
| 80–90% | 69 | 85.43% | 94.20% |
| 90–100% | 1,419 | 98.57% | 99.79% |

Several middle bands underestimate match frequency. Source mix also matters. French housing performs substantially worse, and the constructed Canadian suite variants are unusually regular.

| Source | Scorable pairs | ROC AUC | Brier | ECE-10 |
| --- | ---: | ---: | ---: | ---: |
| French housing | 917 | 78.61% | 0.19901 | 13.11% |
| Connecticut places | 919 | 96.65% | 0.06769 | 4.27% |
| Edmonton suites | 960 | 99.50% | 0.02748 | 2.63% |
| International places | 1,430 | 98.95% | 0.04269 | 6.07% |

## Formula and deployment

The [runtime formula](../address_match/calibration.py) extends [beta calibration](https://proceedings.mlr.press/v54/kull17a.html). Let x be the raw score divided by 100 and clipped to [0.01, 0.99]. Define N, U and M as 0/1 flags for house-number disagreement, unit disagreement and one missing unit. The fitted log odds are approximately

```text
z = 0.36162 + 0.53333 log(x) - 1.26804 log(1-x)
    - 1.94584 N - 3.98853 U - 1.81306 M
confidence = 100 × sigmoid(z + log(prior / (1-prior)))
```

The [fit](../calibrate.py) uses regularized logistic regression with equal total weight per class. By default the prior is 0.5. Setting the prior to the expected match fraction adjusts the odds under a change in class frequency, assuming similar within-class evidence. With 1,000 records on each side, 1,000 true links among all one million pairs imply a prior of 0.001. If an upstream search instead returns five candidates per query and keeps all true links, that becomes 0.20. The candidate search also changes the difficulty of negatives, so validate on pairs produced by that search.

Run `uv run --locked python benchmark.py local/pairs.csv --prior 0.2 --details local/predictions.csv` for a labeled sample from your own pipeline. Include both missed matches and realistic near misses. Keep buildings separate when creating future fitting and evaluation sets. See [scikit-learn's calibration guide](https://scikit-learn.org/stable/modules/calibration.html) for reliability curves and proper scoring rules.
