# Benchmarks

Run commands from the repository root. The China study downloads its pinned source on first use.

| Question | Command | Inputs |
| --- | --- | --- |
| How does the current code rank address pairs? | `uv run --locked python benchmark.py` | [International address strings](international.csv) |
| How well do estimated probabilities match observed rates? | `uv run --locked --group calibration python calibrate.py` | [Frozen numeric features](calibration.csv), Python 3.12+ |
| How do Chinese and English layouts compare in mainland China? | `uv run --locked --group china-data python -m benchmarks.china --download` | [China results and sources](CHINA.md) |

The [calibration study](CALIBRATION.md) covers eight formulas on housing, suites and public places. The [source notes](SOURCES.md) describe the data splits and optional rebuilds. Running `calibrate.py` refits on development data in memory. Only `--export` replaces the bundled model. A change to the parser or scoring rules will affect `benchmark.py` immediately. The numeric snapshot remains unchanged until explicitly regenerated.

## International ranking benchmark

```powershell
uv run --locked python benchmark.py
uv run --locked python benchmark.py --details predictions.csv
uv run --locked python benchmark.py --split dev
uv run --locked python benchmark.py benchmarks/schools.csv
uv run --locked python benchmark.py benchmarks/challenge.csv
```

The international test set contains 720 original queries, 60 per country. Each query has one cleaned counterpart and one different address from the same locality. **ROC AUC** measures how often a randomly selected positive scores higher than a randomly selected negative. **Paired ranking** compares the two options for the same query. Both give half credit for ties and need no cutoff.

| Method | ROC AUC | Paired ranking | Median same | Median different |
| --- | ---: | ---: | ---: | ---: |
| Normalized exact | 51.11% | 51.11% | 0.00 | 0.00 |
| Levenshtein | 81.38% | 97.64% | 82.76 | 57.58 |
| Jaro-Winkler | 86.21% | 98.06% | 93.34 | 76.41 |
| Identical digit runs + Levenshtein | 81.69% | 82.64% | 73.53 | 0.00 |
| **Component score** | **97.39%** | **98.96%** | **89.79** | **3.70** |

Components ranked the cleaned counterpart higher 706 times, tied 13 times and ranked it lower once. Ten US pairs could not be parsed and remain in the metrics at zero. Country AUC ranged from 92.01% for the US to 99.86% for New Zealand. The smaller US school and synthetic sets gave component AUCs of 95.95% and 100% respectively.

| Component score | Same | Different |
| --- | ---: | ---: |
| 0 to below 20 | 48 | 705 |
| 20 to below 40 | 58 | 12 |
| 40 to below 60 | 58 | 3 |
| 60 to below 80 | 62 | 0 |
| 80 to 100 | 494 | 0 |

The balanced sample and deliberately selected competitors affect these counts. High scores can still be false links in production. The [benchmark](../benchmark.py) reports country breakdowns and median microseconds per pair over three passes, including parsing and excluding file I/O. Whole-string baselines uppercase and tokenize on punctuation and whitespace. The digit guard requires all digit runs in order.

### Public data and attribution

[International sample](international.csv) derived from **AddressTable** by Fatemeh Ahmadi, Tobias Bernhard, Mohamed Abdelmaksoud, Luca Zecchini, Tilmann Rabl and Ziawasch Abedjan, [Zenodo DOI 10.5281/zenodo.20841898](https://doi.org/10.5281/zenodo.20841898), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See the [authors’ project](https://github.com/D2IP-TUB/Clean-Me-If-You-Can) for how they extracted web addresses and cleaned them using geocoding. The derived CSV retains source IDs and is distributed under the same license.

The [builder](build_international.py) selects the named hotel, hospital, library, school and museum subsets. It formats house number, road, locality and postcode into country-specific strings, omits entity names and provides the cleaned country code as context on both sides. A positive links the original and cleaned fields by source ID. For negatives we selected different cleaned addresses in the same locality, favoring the same road (324 test cases) or the same house number (169). The remaining 227 share the locality. Selection uses sorted IDs and deduplicates cleaned locality, road and number within country. The 1,440 development pairs informed the range rule. The 1,440 test pairs have separate IDs.

**Limits.** Cleaned records and constructed negatives are proxy labels. The original and cleaned fields did not come from two independent people. Hotels account for 664 of 720 test queries. This dataset offers little direct evidence about apartments, private homes or arbitrary free-form parsing. The challenge file supplements it with 40 synthetic US pairs, including units and directional changes. A score calibrated to a deployment population would require labels from that population and its actual rate of true matches.

The [US school sample](schools.csv) comes from public-domain NCES EDGE [2023–24](https://catalog.data.gov/dataset/public-school-locations-2023-24) and [2024–25](https://catalog.data.gov/dataset/public-school-locations-2024-25) files. Positives share school ID, coordinates, ZIP and first street token with changed street text. Negatives share a ZIP and similar text but have coordinates at least 500 m apart. Coordinates can be stale or inconsistent.

Both CSVs are checked in. Optional rebuilds use `uv run --locked python benchmarks/build_international.py` and `uv run --locked python benchmarks/build_schools.py`. The builders download and verify fixed source files or archive byte ranges into `.cache/` when absent. No input address is sent to a service.

## Benchmark your own pairs

Try the [four-row example](../examples/pairs.csv) first. Each query has one matching address and one alternative. This small file demonstrates the format and is too small to estimate accuracy.

```sh
uv run --locked python benchmark.py examples/pairs.csv
```

Supply a UTF-8 CSV with `label,left,right` and optionally `country`, `left_country`, `right_country`, `left_id` and `split`. Use `same` or `different` for labels and include both. Rows without a split column default to test. Reuse a left ID for multiple candidates of one query. Run `uv run --locked python benchmark.py local/pairs.csv --details local/predictions.csv` to inspect scores, calibrated estimates and factors. Add `--prior 0.01` for a candidate pool with a 1% base rate. The details file includes the original strings.
