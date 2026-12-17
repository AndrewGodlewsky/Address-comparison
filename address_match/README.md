# Scoring reference

[Quick start](../README.md) · [Calibration study](../benchmarks/CALIBRATION.md)

## Interfaces

Import the functions below from `address_match`. For a pair of strings, use `country="GB"` for both or `left_country` and `right_country` separately. The [CLI](__main__.py) equivalents are `--country`, `--left-country` and `--right-country`.

| Call | Result |
| --- | --- |
| `score(a, b)` | Raw field agreement, 0–100. An unparseable address yields zero. |
| `confidence(a, b, prior=0.5)` | Estimated match percentage, 0–100, or `None` outside the calibrated scope. |
| `compare(a, b)` | A `Result` with `score`, `factors`, `street_similarity`, `confidence` and `confidence_at(prior)`. |
| `parse(text, country)` | Normalized `Address` or `None`. Use `compare_parsed()` to reuse parsed inputs. |

`factors` contains only the applied multipliers. A parse failure yields `{"unscorable": 0.0}`. The [confidence model](calibration.py) reads [frozen parameters](reference.json) and uses the raw score plus house-number conflict, unit conflict and missing-unit flags. Country conflicts and parse failures leave confidence unavailable. A prior must be strictly between zero and one.

The [CSV join](link.py) parses each row once and emits `left_id,right_id,score,confidence,street_similarity,factors` in input order. Factor names are separated by `|`. The output has N × M rows even when a record is missing an address. Input IDs must be unique and nonblank within each file. Use a new output path for every run.

## Country layouts

The [normalizer](normalize.py) targets common numbered street layouts. Commas or line breaks between street and locality are recommended. These examples also show the preferred country codes.

| Country | Example input |
| --- | --- |
| AU Australia | 4/20 King St, Sydney NSW 2000 |
| BR Brazil | Avenida Paulista, 123, São Paulo SP, 01310-000 |
| CA Canada | 4-100 King St W, Toronto ON M5V 3L9 |
| CH Switzerland | Bahnhofstrasse 1, 8001 Zürich |
| CN Mainland China | 北京市朝阳区建国路88号2号楼301室 |
| DE Germany | Hauptstraße 12, 10115 Berlin |
| ES Spain | Avenida América 31, 28002 Madrid |
| FR France | 8 Avenue de l'Opéra, 75001 Paris |
| GB United Kingdom | Flat 4, 10 Park Street, London SW1A 2AA |
| IT Italy | Via Roma 12, 00184 Roma |
| NL Netherlands | Damrak 26G, 1012 LG Amsterdam |
| NZ New Zealand | 30 Queen Street, Auckland 1010 |
| US United States | 45 N Maple St Apt 4B, Boston MA 02108 |

An explicit country code is safest. A recognized country name at the end after a comma can select the layout. Without a hint, the parser recognizes some Canadian, British and Dutch postcodes, then defaults to US parsing. Unknown explicit codes raise a clear error. The US path uses [usaddress](https://github.com/datamade/usaddress), a fixed statistical parser. Other layouts use local rules. Neither validates deliverability. PO boxes, rural routes, transliterations, local aliases and inconsistent building or unit notation can fail. Canada uses a unit–house interpretation for hyphenated numbers. Australia and New Zealand use unit/house for slash notation.

### Mainland China

Set `country="CN"` for both languages. Use a numbered street in Chinese with a 号 marker, or separate English components with commas. For example, this pair scores 95 and returns 98.4218% confidence at the default prior.

```python
from address_match import compare

result = compare(
    "北京市朝阳区建国路88号2号楼301室",
    "Room 301, Building 2, No. 88 Jianguo Road, Chaoyang District, Beijing",
    country="CN",
)
```

The [parser](china.py) uses [OpenCC](https://pypi.org/project/opencc-python-reimplemented/) to simplify traditional characters. Chinese names retain their spelling when both sides use Chinese. For comparisons across scripts, [pypinyin](https://github.com/mozillazg/python-pinyin) produces tone-free pinyin offline. The parser separates street number, building, entrance (单元), room, district, city, province and six-digit postcode. In English, write `Room 301, Unit 1, Building 2` for `2号楼1单元301室`. A lone English Unit is treated as a room.

This layout targets mainland addresses. Villages, unnumbered compounds, multiple names, translations of street names and ambiguous pronunciations can fail. Different Chinese names can share pinyin. The [China benchmark](../benchmarks/CHINA.md) evaluates the existing confidence model separately. It has no Chinese training examples.

## How the score works

The [formula](__init__.py) is `round(100 × product of applicable factors, 4)`. A factor of 1 leaves the score unchanged. A house number conflict immediately limits the score to 8, even when a long street name and locality agree. The scheme is symmetric. Multiple penalties compound.

| Evidence | Conflicting values | Only one supplied |
| --- | ---: | ---: |
| Country | 0.02 | 0.90 |
| House number | 0.08 | 0.55 |
| Building | 0.30 | 0.82 |
| Entrance in China | 0.32 | 0.82 |
| District in China | 0.25 | 0.96 |
| Unit identifier | 0.32 | 0.82 |
| Street direction, per position | 0.30 | 0.85 |
| Street type, per position | 0.48 | 0.92 |
| State or region | 0.25 | 0.98 |
| Postcode | 0.80 if cities agree, else 0.50 | 0.94 |

- When both house numbers are absent, the factor is 0.40. A single number at an endpoint of a range such as 15 and 15–17 receives 0.68 outside the US, Canada and China. US hyphens stay significant, following [USPS guidance](https://pe.usps.com/text/pub28/28apd_002.htm).
- Unit conflicts carry a smaller penalty than house conflicts. A missing unit carries less penalty still. When both omit the unit, scoring is at street-address level. Apartment, suite and unit labels generally share a category. Floors and rooms are distinct.
- Street names use case and accent folding plus [Damerau–Levenshtein](https://github.com/rapidfuzz/RapidFuzz/blob/main/src/rapidfuzz/distance/DamerauLevenshtein_py.py) similarity `s = 1 − distance / max(lengths)`. The street factor is `0.04 + 0.96 × s²`. Differing sequences of digits in street names incur an additional 0.12 multiplier. Street similarity alone can be 1.0 for two different apartments.
- City disagreement uses `floor + (1 − floor) × city_similarity`, with a floor of 0.87 for agreeing postcodes and 0.45 otherwise. If neither city nor postcode can be compared, a 0.55 multiplier limits confidence. US ZIP+4 uses the first five digits.

The field choices draw on [USPS street suffixes](https://pe.usps.com/text/pub28/28apc_002.htm), [secondary units](https://pe.usps.com/text/pub28/28apc_003.htm) and [Census Bureau research on comparing address components](https://www.census.gov/content/dam/Census/library/working-papers/2015/adrm/carra-wp-2015-04.pdf). The weights are project assumptions. Local validation should include real examples of shared buildings, conflicting units and typos in house numbers.
