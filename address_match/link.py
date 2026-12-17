"""Stream every cross-list score. No match threshold or top-k selection."""

import csv
from pathlib import Path

from . import compare_parsed
from .calibration import validate_prior
from .normalize import parse


def records(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not {"id", "address"} <= set(reader.fieldnames or []):
            raise ValueError(f"{path} requires id,address columns")
        seen = set()
        for i, row in enumerate(reader, 2):
            key = (row["id"] or "").strip()
            if not key or key in seen or row["address"] is None:
                raise ValueError(f"{path} row {i} has a blank or duplicate ID or missing column")
            seen.add(key)
            yield key, parse(row["address"], row.get("country") or "")


def link(left, right, *, prior=0.5):
    validate_prior(prior)
    right = list(right)
    for left_id, a in left:
        for right_id, b in right:
            result = compare_parsed(a, b)
            yield (
                left_id,
                right_id,
                result.score,
                result.confidence_at(prior),
                result.street_similarity,
                "|".join(result.factors),
            )


def link_files(left: Path, right: Path, output: Path, *, prior=0.5):
    validate_prior(prior)
    a, b = list(records(left)), list(records(right))
    with output.open("x", encoding="utf8", newline="") as target:
        writer = csv.writer(target)
        writer.writerow(
            ["left_id", "right_id", "score", "confidence", "street_similarity", "factors"]
        )
        writer.writerows(link(a, b, prior=prior))
