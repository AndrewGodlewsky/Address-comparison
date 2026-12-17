# Working in Address Comparison

Read the [quick start](README.md) first. This is a Python library and CLI for comparing two street addresses. The caller chooses the match threshold. Keep scoring deterministic, symmetric and offline.

## Start a change

1. Run `git status --short --branch`, `git worktree list` and `git fetch origin`. Check for unrelated changes and whether another worktree owns `main`.
2. From the repository root, run `uv sync --locked`. Python 3.11+ runs the scorer, tests and ranking benchmark. Use Python 3.12+ for calibration. Ruff is in the default development group.
3. Run `uv run --locked python -m unittest` for a baseline. Add a regression case for any behavior you change.

## Where to work

| Task | Implementation | Checks and reference |
| --- | --- | --- |
| Add a country or fix parsing | [normalize.py](address_match/normalize.py) | [Country examples](address_match/README.md#country-layouts), [matching tests](tests/test_matching.py) |
| Change mainland China matching | [China parser](address_match/china.py) | [China tests](tests/test_china.py), [separate bilingual benchmark](benchmarks/CHINA.md) |
| Adjust scoring or public Python functions | [address_match/__init__.py](address_match/__init__.py) | [Factor definitions](address_match/README.md#how-the-score-works), [ranking benchmark](benchmark.py) |
| Change JSON or CSV behavior | [CLI](address_match/__main__.py), [join](address_match/link.py) | [Examples](examples/), batch tests in both test modules |
| Change the Azure API | [HTTP handler](api/function_app.py), [connector](api/openapi.json) | [API guide](api/README.md), `uv run --locked --python 3.13 --group api python -m unittest api.check_api` |
| Change confidence or fitting | [Runtime](address_match/calibration.py), [fit](calibrate.py) | [Calibration tests](tests/test_calibration.py), [study](benchmarks/CALIBRATION.md) |
| Change samples or feature extraction | [Builders and datasets](benchmarks/) | [Source rules and licenses](benchmarks/SOURCES.md) |

## Contracts to preserve

- Raw `score` and calibrated `confidence` use 0–100. Street similarity and the input prior use 0–1. The prior excludes both endpoints. Missing confidence is `None`, JSON `null` or a blank CSV field.
- Distinguish missing fields from explicit conflicts. Test house numbers, units, locality and country-specific number formats in both argument orders. Keep factor names synchronized with the model inputs.
- The CSV join preserves every cross-list pair and creates a new output file. Keep private inputs and predictions under ignored `local/`. The `--details` output contains original addresses.
- Keep runtime dependencies separate from optional fitting and data tools. Change dependencies through `pyproject.toml` and regenerate `uv.lock` with uv. Never hand-edit the lockfile.
- Keep addresses and keys out of HTTP responses and logs. Stage the Azure package with `python -m api.build` and review its file list when adding runtime modules. Publishing Git changes does not deploy Azure resources.

## Verify the affected path

Run the same basic checks as [CI](.github/workflows/checks.yml).

```sh
uv run --locked python -m unittest
uv run --locked ruff check
uv run --locked ruff format --check
git diff --check
```

- **Parsing or scoring.** Run `uv run --locked python benchmark.py --split dev` while iterating. Run the default test split and `uv run --locked python benchmark.py benchmarks/challenge.csv` for final verification. Compare ranking, coverage and errors with the baseline.
- **Calibration.** Run `uv run --locked --group calibration python calibrate.py`. Fit on development only. Report held-out coverage, Brier loss and calibration error by source. Check that training features and runtime predictors still agree.
- **Documentation.** Exercise changed examples, check relative links and keep the root README short. Put detailed rules under [scoring](address_match/README.md) and experiments under [benchmarks](benchmarks/README.md).

The ranking benchmark uses live code on checked-in address strings. Calibration uses a **frozen numeric snapshot**. Running it alone cannot validate a changed parser. Rebuild data only for an intentional refresh, following the source notes. The builders download data to `.cache/` and overwrite tracked CSVs. Keep raw housing records out of Git and preserve attribution and split boundaries. Only use `calibrate.py --export` for an intentional model update. Review the [model](address_match/reference.json), metrics and documentation together.

## Finish and publish

The repository owner wants completed changes committed and pushed to `origin/main`.

1. Inspect the diff, stage only task files, run `git diff --cached --check` and commit. Fetch again before publishing.
2. If working on a separate branch and a clean worktree owns `main`, use `git -C <main-worktree> merge --ff-only <your-commit>` there, then `git -C <main-worktree> push origin main`. On `main` directly, use `git push origin main`. When no worktree owns `main`, a fast-forward `git push origin HEAD:main` is sufficient.
3. Preserve unrelated edits and commits. Never force-push, reset someone else's work or bypass a rejected push. If histories diverge, integrate the remote changes safely and rerun checks.
4. Verify `git ls-remote origin refs/heads/main` against the published commit and check the GitHub Actions run. Report the commit, checks, and any remaining limitations.
