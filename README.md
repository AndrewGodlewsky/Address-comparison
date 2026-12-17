# International address confidence scores

Use **`confidence()`** for an estimated match percentage and **`score()`** for the original 0–100 evidence score. Your application owns the cutoff. Both run deterministically offline after installation.

```python
from address_match import confidence, score, compare

a = "45 N Maple St Apt 4B, Boston MA 02108"
confidence(a, "45 N Maple St, Boston MA 02108", country="US")  # 64.9572
confidence(a, "45 N Maple St, Boston MA 02108", country="US", prior=0.01)  # 1.838
score(a, "45 North Maple Street #4B, Boston MA 02108", country="US")  # 100.0
score(a, "45 N Maple St, Boston MA 02108", country="US")  # 82.0
score(a, "45 N Maple St Apt 4C, Boston MA 02108", country="US")  # 32.0
score(a, "46 N Maple St Apt 4B, Boston MA 02108", country="US")  # 8.0

result = compare("Hauptstraße 12, 10115 Berlin", "Hauptstr. 13, 10115 Berlin", country="DE")
print(result.score, result.factors)  # 8.0 {'number_conflict': 0.08}
```

**Choose the prior for your candidate pool.** The default assumes half of pairs are true matches, as in the calibration sample. If one in 100 candidate pairs matches, pass `prior=0.01` or `--prior 0.01`. This is the expected fraction of true matches **before** looking at a pair. The adjustment assumes only the base rate changes. It cannot correct for a different mix of countries, unit conventions or data quality. An all-pairs join usually has a much lower match rate than the benchmark.

`compare()` exposes `result.score`, `result.confidence`, `result.confidence_at(prior)` and the factors. Missing parser output or different countries yield no calibrated estimate (`None`, JSON `null` or blank CSV). A raw score of 100 means the compared components agree. Both people could have omitted the same unit or supplied the same incorrect address.

The [calibration study](benchmarks/CALIBRATION.md) compares eight formulas and four ways to estimate probabilities on [8,640 pairs](benchmarks/SOURCES.md), including homes and suites. On 4,226 scorable test pairs the reference model reduced Brier loss from 0.10785 to 0.07859. Results vary by source.

## Run locally

From the repository root with [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer, run

```powershell
uv sync --locked
uv run python -m address_match compare "Hauptstraße 12, 10115 Berlin" "Hauptstr. 13, 10115 Berlin" --country DE
uv run python -m address_match link examples/left.csv examples/right.csv links.csv
uv run --with scikit-learn==1.10.0 python calibrate.py
uv run python -m unittest discover -s tests
```

The pair command includes the parsed fields for debugging. Set `--left-country` and `--right-country` separately when needed. The Python equivalents are `left_country` and `right_country`.

For two lists use UTF-8 CSVs like [left.csv](examples/left.csv) and [right.csv](examples/right.csv). Each needs a unique nonblank `id` and an `address`. Supply `country` per row for reliable parsing. Quote addresses with commas. The program parses each row once and writes **every** combination of IDs, raw score, confidence percentage, street similarity and factor names to a new file. Four rows by five produce 20 scores. The output grows as N × M. For large lists, pass candidate pairs from your upstream system to `score()` directly. Keep private files under the ignored `local/` directory.

### Input coverage

The [normalizer](address_match/normalize.py) targets common numbered street layouts. Commas or line breaks between street and locality are recommended. These examples also show the preferred country codes.

| Country | Example input |
| --- | --- |
| AU Australia | 4/20 King St, Sydney NSW 2000 |
| BR Brazil | Avenida Paulista, 123, São Paulo SP, 01310-000 |
| CA Canada | 4-100 King St W, Toronto ON M5V 3L9 |
| CH Switzerland | Bahnhofstrasse 1, 8001 Zürich |
| DE Germany | Hauptstraße 12, 10115 Berlin |
| ES Spain | Avenida América 31, 28002 Madrid |
| FR France | 8 Avenue de l'Opéra, 75001 Paris |
| GB United Kingdom | Flat 4, 10 Park Street, London SW1A 2AA |
| IT Italy | Via Roma 12, 00184 Roma |
| NL Netherlands | Damrak 26G, 1012 LG Amsterdam |
| NZ New Zealand | 30 Queen Street, Auckland 1010 |
| US United States | 45 N Maple St Apt 4B, Boston MA 02108 |

An explicit country code is safest. A recognized country name at the end after a comma can select the layout. Without a hint, the parser recognizes some Canadian, British and Dutch postcodes, then defaults to US parsing. Unknown explicit codes raise a clear error. The US path uses [usaddress](https://github.com/datamade/usaddress), a fixed statistical parser. Other layouts use local rules. Neither validates deliverability. PO boxes, rural routes, transliterations, local aliases and inconsistent building or unit notation can fail. Canada uses a unit–house interpretation for hyphenated numbers. Australia and New Zealand use unit/house for slash notation.

## How the score works

The [formula](address_match/__init__.py) is `round(100 × product of applicable factors, 4)`. A factor of 1 leaves the score unchanged. A house number conflict immediately limits the score to 8, even when a long street name and locality agree. The scheme is symmetric. Multiple penalties compound.

| Evidence | Conflicting values | Only one supplied |
| --- | ---: | ---: |
| Country | 0.02 | 0.90 |
| House number | 0.08 | 0.55 |
| Building | 0.30 | 0.82 |
| Unit identifier | 0.32 | 0.82 |
| Street direction, per position | 0.30 | 0.85 |
| Street type, per position | 0.48 | 0.92 |
| State or region | 0.25 | 0.98 |
| Postcode | 0.80 if cities agree, else 0.50 | 0.94 |

- Both house numbers absent gives 0.40. A single number at an endpoint of a range such as 15 and 15–17 receives 0.68 outside the US and Canada. US hyphens stay significant, following [USPS guidance](https://pe.usps.com/text/pub28/28apd_002.htm).
- Unit conflicts carry a smaller penalty than house conflicts. A missing unit carries less penalty still. When both omit the unit, scoring is at street-address level. Apartment, suite and unit labels generally share a category. Floors and rooms are distinct.
- Street names use case and accent folding plus [Damerau–Levenshtein](https://github.com/rapidfuzz/RapidFuzz/blob/main/src/rapidfuzz/distance/DamerauLevenshtein_py.py) similarity `s = 1 − distance / max(lengths)`. The street factor is `0.04 + 0.96 × s²`. Differing sequences of digits in street names incur an additional 0.12 multiplier. Street similarity alone can be 1.0 for two different apartments.
- City disagreement uses `floor + (1 − floor) × city_similarity`, with a floor of 0.87 for agreeing postcodes and 0.45 otherwise. If neither city nor postcode can be compared, a 0.55 multiplier limits confidence. US ZIP+4 uses the first five digits.

The field choices draw on [USPS street suffixes](https://pe.usps.com/text/pub28/28apc_002.htm), [secondary units](https://pe.usps.com/text/pub28/28apc_003.htm) and [Census Bureau research on comparing address components](https://www.census.gov/content/dam/Census/library/working-papers/2015/adrm/carra-wp-2015-04.pdf). The weights are project assumptions. Local validation should include real examples of shared buildings, conflicting units and typos in house numbers.

## Original international ranking benchmark

```powershell
uv run python benchmark.py
uv run python benchmark.py --details predictions.csv
uv run python benchmark.py --split dev
uv run python benchmark.py benchmarks/schools.csv
uv run python benchmark.py benchmarks/challenge.csv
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

The balanced sample and deliberately selected competitors affect these counts. High scores can still be false links in production. The [benchmark](benchmark.py) reports country breakdowns and median microseconds per pair over three passes, including parsing and excluding file I/O. Whole-string baselines uppercase and tokenize on punctuation and whitespace. The digit guard requires all digit runs in order.

### Public data and attribution

[International sample](benchmarks/international.csv) derived from **AddressTable** by Fatemeh Ahmadi, Tobias Bernhard, Mohamed Abdelmaksoud, Luca Zecchini, Tilmann Rabl and Ziawasch Abedjan, [Zenodo DOI 10.5281/zenodo.20841898](https://doi.org/10.5281/zenodo.20841898), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See the [authors’ project](https://github.com/D2IP-TUB/Clean-Me-If-You-Can) for how they extracted web addresses and cleaned them using geocoding. The derived CSV retains source IDs and is distributed under the same license.

The [builder](benchmarks/build_international.py) selects the named hotel, hospital, library, school and museum subsets. It formats house number, road, locality and postcode into country-specific strings, omits entity names and provides the cleaned country code as context on both sides. A positive links the original and cleaned fields by source ID. For negatives we selected different cleaned addresses in the same locality, favoring the same road (324 test cases) or the same house number (169). The remaining 227 share the locality. Selection uses sorted IDs and deduplicates cleaned locality, road and number within country. The 1,440 development pairs informed the range rule. The 1,440 test pairs have separate IDs.

**Limits.** Cleaned records and constructed negatives are proxy labels. The original and cleaned fields did not come from two independent people. Hotels account for 664 of 720 test queries. This dataset offers little direct evidence about apartments, private homes or arbitrary free-form parsing. The challenge file supplements it with 40 synthetic US pairs, including units and directional changes. A score calibrated to a deployment population would require labels from that population and its actual rate of true matches.

The [US school sample](benchmarks/schools.csv) comes from public-domain NCES EDGE [2023–24](https://catalog.data.gov/dataset/public-school-locations-2023-24) and [2024–25](https://catalog.data.gov/dataset/public-school-locations-2024-25) files. Positives share school ID, coordinates, ZIP and first street token with changed street text. Negatives share a ZIP and similar text but have coordinates at least 500 m apart. Coordinates can be stale or inconsistent.

Both CSVs are checked in. Optional rebuilds use `uv run python benchmarks/build_international.py` and `uv run python benchmarks/build_schools.py`. The builders download and verify fixed source files or archive byte ranges into `.cache/` when absent. No input address is sent to a service.

### Benchmark your own pairs

Supply a UTF-8 CSV with `label,left,right` and optionally `country`, `left_country`, `right_country`, `left_id` and `split`. Use `same` or `different` for labels and include both. Rows without a split column default to test. Reuse a left ID for multiple candidates of one query. Run `uv run python benchmark.py local/pairs.csv --details local/predictions.csv` to inspect scores, calibrated estimates and factors. Add `--prior 0.01` for a candidate pool with a 1% base rate. The details file includes the original strings.
