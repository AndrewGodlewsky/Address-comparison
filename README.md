# Address comparison

Compare two street addresses and estimate how likely they are to describe the same place. This Python project handles common layouts in **13 countries**, runs offline after setup, and leaves the match threshold to your application.

## Try it

Install [uv](https://docs.astral.sh/uv/), then run these commands from the repository root. The scorer requires Python 3.11 or later.

```sh
uv sync --locked
uv run --locked python -m address_match compare "45 N Maple St Apt 4B, Boston MA 02108" "45 North Maple Street, Boston MA 02108" --country US
```

The JSON output shows each parsed address and the evidence behind the estimate. Here, only one address includes a unit.

```python
from address_match import compare

a = "45 N Maple St Apt 4B, Boston MA 02108"
b = "45 North Maple Street, Boston MA 02108"
result = compare(a, b, country="US")

print(result.factors)  # {'unit_missing': 0.82}
print(result.score)  # 82.0
print(result.confidence)  # 64.9572
```

## How it works

1. **Parse and normalize.** Split the address into fields such as house number, street, unit and postcode. Supported codes are `AU BR CA CH CN DE ES FR GB IT NL NZ US`. Use `CN` for [mainland Chinese and English layouts](address_match/README.md#mainland-china).
2. **Score the evidence.** Start at 100 and multiply by penalties for missing or conflicting fields. A house-number conflict caps the raw score at 8. Spelling differences use edit distance.
3. **Estimate confidence.** A fitted model uses the score, house-number conflicts and unit information to estimate a match percentage. If parsing fails or the countries differ, confidence is `None` in Python, `null` in JSON and blank in CSV.

**The prior matters.** The default assumes that half the candidate pairs match. If only 1 in 100 pairs matches before comparison, use `result.confidence_at(0.01)` or `--prior 0.01`. For the example above, that changes the estimate to 1.838%. Validate the estimates on your own data. The scorer cannot verify deliverability or recover a unit both people omitted.

## Call from an application

The optional [Azure Functions API](api/README.md) accepts one pair per `POST /api/v1/compare`. It returns the score, confidence and reasons for any penalties. Your application chooses the cutoff. A [Power Automate connector definition](api/openapi.json) is included.

## Compare two lists

```sh
uv run --locked python -m address_match link examples/left.csv examples/right.csv links.csv
```

Use UTF-8 CSVs with a unique `id`, an `address` and an optional `country`. The [left](examples/left.csv) and [right](examples/right.csv) examples produce 20 rows. The command writes **every pair** to a new file and refuses to overwrite it. For large lists, preselect candidates and call `compare()` directly.

## Develop and evaluate

```sh
uv run --locked python -m unittest
uv run --locked python benchmark.py
```

| To understand or change | Start here |
| --- | --- |
| Parsing, scoring rules and Python API | [Scoring guide](address_match/README.md) |
| Test data, formula comparisons and your own labeled CSV | [Benchmarks](benchmarks/README.md) |
| Chinese, English and cross-language results for China | [China benchmark](benchmarks/CHINA.md) |
| Confidence model, performance and limitations | [Calibration study](benchmarks/CALIBRATION.md) |
| Setup, checks and repository workflow | [Contributor and agent guide](AGENTS.md) |
