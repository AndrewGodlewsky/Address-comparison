# Mainland China benchmark

The comparison ranked the correct English address first for **1,053 of 1,092 Chinese queries**. A 90% confidence cutoff accepted 543 of the 1,092 matches. Ranking candidates and accepting a single pair have different error rates.

## Results

The test covers 165 cities. Each of the first three rows uses the same 1,092 places and one same-city alternative per place. The final row reuses a subset for a second check. Rows overlap and must not be counted as independent samples.

| Query → candidates | Scorable pairs | Correct first / tie / wrong first | Levenshtein AUC | Raw score AUC | True matches accepted at ≥90% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Chinese → Chinese, controlled variants | 2,184/2,184 | 1,092 / 0 / 0 | 95.82% | 100.00% | 1,066/1,092 (97.62%) |
| English → English, controlled variants | 2,115/2,184 | 1,057 / 21 / 14 | 86.33% | 96.84% | 1,043/1,092 (95.51%) |
| Chinese → English, bilingual directory | 2,132/2,184 | 1,053 / 4 / 35 | 50.09% | 96.42% | 543/1,092 (49.73%) |
| English → English, two publishers | 72/74 | 35 / 2 / 0 | 70.75% | 95.40% | 20/37 (54.05%) |

Ranking uses the raw score, with failed parses scored at zero. AUC compares positives against negatives across queries. The last column counts every true pair in the denominator, including unscorable ones. No sampled negative reached 90% in these tests. That result depends on the small, balanced candidate sets and the way alternatives were selected.

### Confidence and failure modes

The [existing model](CALIBRATION.md) was fitted without China. These results evaluate its estimates at a prior of 0.5 on **scorable pairs only**. No parameters were refitted. Lower Brier loss and lower calibration error (ECE-10) are better.

| Scenario | Confidence AUC | Brier | ECE-10 |
| --- | ---: | ---: | ---: |
| Chinese variants | 100.00% | 0.00515 | 3.88% |
| English variants | 100.00% | 0.00618 | 3.94% |
| Bilingual directory | 99.77% | 0.04756 | 10.68% |
| English across publishers | 98.34% | 0.06496 | 9.69% |

Of the 549 cross-language matches below the cutoff or without an estimate, 323 had a street-type disagreement. In 249 cases the Chinese name ended in 路 and the English address contained Street. The scorer distinguishes Road and Street because two streets with the same name can have different types. Spelling differences affected 174 matches and 35 could not be parsed. Factors overlap. Lowering the cutoff to 70% accepted 583 true pairs and two false ones.

Use the cross-language score to prioritize review. Validate thresholds on your own candidate pairs. Hospitals rarely exercise apartment, entrance or building conflicts. The [regression tests](../tests/test_china.py) check those fields with constructed examples.

## Reproduce

Run these commands from the repository root. The first run retrieves and verifies the fixed PDF, then extracts tables locally. The PDF and extracted rows stay in ignored `.cache/`. Subsequent runs can use the cache offline. PDF tools are optional and excluded from the deployed API.

```sh
uv run --locked --group china-data python -m benchmarks.china --download --split dev
uv run --locked --group china-data python -m benchmarks.china
```

The [benchmark code](china.py) keeps this study separate from the original 12-country benchmark and frozen calibration snapshot.

## Sources and sampling

- [FWD, Designated Hospital List in Mainland China, July 2022](https://assets.contentstack.io/v3/assets/blt6e0870f0af5ad878/blt5a2bb81114ce0a01/647410a086bda560ff5301b1/china-hospital-list-2022-july.pdf). The directory remains with its publisher. The script reads the city, facility name and bilingual address from the same table row. It adds city context when absent, normalizes Unicode and joins wrapped English lines. It keeps single numbered entries whose two versions have the same single digit sequence. This excludes many complex addresses and number transcription errors. It deduplicates by simplified city, street and number, ignoring district. No model predictions determine eligibility.
- [UK Foreign, Commonwealth & Development Office, List of medical facilities in China](https://www.gov.uk/government/publications/list-of-hospitals-in-china/list-of-medical-facilities-in-china). The [English subset](china_english.json) contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). The subset retains 62 facility names and addresses selected by matching normalized Chinese facility names and a street-number token against the directory. Only 37 have an eligible test query and alternative. Agreement on a name and number is a proxy for the same site. These directories may contain errors or share upstream data.

Of 1,479 eligible places, 298 fell in development cities and 1,181 in test cities. Development cities have a first SHA-256 byte below 64 for the simplified city name in UTF-8. Places without another eligible site in their city are skipped. Each query gets its own address and the most similar different address in its city, favoring an identical number and then the shortest Chinese edit distance. Of 1,092 test alternatives, 125 shared the number. Most negatives can therefore be distinguished by number alone.

For the controlled Chinese queries we simplify traditional characters, change spacing and punctuation, and omit a district where the pattern allows. For controlled English queries we uppercase text, abbreviate common street types, add a number prefix and omit some districts. Those tests measure formatting tolerance. The two-publisher comparison better illustrates variation between writers. The bilingual test takes both languages from the directory without generating an English translation from the scorer.
