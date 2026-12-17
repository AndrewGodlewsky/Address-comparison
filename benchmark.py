"""Evaluate ranking without deciding which score a caller should accept."""

import argparse
import csv
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from rapidfuzz.distance import JaroWinkler, Levenshtein

from address_match import compare

DATA = Path(__file__).parent / "benchmarks"


def load(path, split="test"):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not {"label", "left", "right"} <= set(reader.fieldnames or []):
            raise ValueError("Expected label,left,right CSV columns")
        rows = [r for r in reader if r.get("split", "test") == split]
    for i, row in enumerate(rows, 1):
        if row["label"] not in ("same", "different") or row["left"] is None or row["right"] is None:
            raise ValueError(f"Invalid test pair {i} in {path}")
    if {r["label"] for r in rows} != {"same", "different"}:
        raise ValueError("Test pairs must include both labels")
    return rows


def normalize(text):
    return " ".join(re.findall(r"\w+", text.upper()))


def guarded(left, right):
    if re.findall(r"\d+", left) != re.findall(r"\d+", right):
        return 0.0
    return Levenshtein.normalized_similarity(left, right)


def auc(truth, scores):
    """Mann-Whitney form of ROC AUC, including half credit for tied scores."""
    counts = defaultdict(lambda: [0, 0])
    for label, value in zip(truth, scores, strict=True):
        counts[value][int(label)] += 1
    wins = negatives = positives = 0
    for _, (n, p) in sorted(counts.items()):
        wins += p * (negatives + n / 2)
        negatives += n
        positives += p
    return wins / (negatives * positives)


def bins(truth, pred):
    buckets = [[] for _ in range(10)]
    for y, p in zip(truth, pred, strict=True):
        buckets[min(9, int(p * 10))].append((y, p))
    for i, pairs in enumerate(buckets):
        if pairs:
            yield i, len(pairs), mean(p for _, p in pairs), mean(y for y, _ in pairs)


def metrics(truth, pred):
    from math import log

    loss = mean(-log(max(1e-12, p if y else 1 - p)) for y, p in zip(truth, pred, strict=True))
    brier = mean((p - y) ** 2 for y, p in zip(truth, pred, strict=True))
    ece = sum(n * abs(p - freq) for _, n, p, freq in bins(truth, pred)) / len(truth)
    return auc(truth, pred), brier, loss, ece


def paired(rows, scores):
    """Compare scores within each query with one positive and one or more distractors."""
    groups = defaultdict(lambda: [[], []])
    for row, value in zip(rows, scores, strict=True):
        groups[row.get("country", ""), row.get("left_id") or row["left"]][
            row["label"] == "same"
        ].append(value)
    return [(a > b) + 0.5 * (a == b) for neg, pos in groups.values() for a in pos for b in neg]


def component(row):
    return compare(
        row["left"],
        row["right"],
        country=row.get("country") or "",
        left_country=row.get("left_country") or "",
        right_country=row.get("right_country") or "",
    )


def evaluate(rows, details=None, prior=0.5):
    truth = [r["label"] == "same" for r in rows]
    print(f"{len(rows)} pairs, {sum(truth)} labeled same")
    print("Method                ROC AUC    Paired    Same p50   Diff p50   us/pair")
    for name, scorer in [
        ("exact", lambda x, y: float(x == y)),
        ("levenshtein", Levenshtein.normalized_similarity),
        ("jaro_winkler", JaroWinkler.normalized_similarity),
        ("digits_lev", guarded),
        ("components", None),
    ]:
        times = []
        for _ in range(3):
            start = perf_counter()
            if scorer:
                values = [100 * scorer(normalize(r["left"]), normalize(r["right"])) for r in rows]
            else:
                results = [component(r) for r in rows]
                values = [r.score for r in results]
            times.append(1e6 * (perf_counter() - start) / len(rows))
        matched = paired(rows, values)
        rate = f"{mean(matched):.2%}" if matched else "-"
        same = median(s for s, t in zip(values, truth, strict=True) if t)
        diff = median(s for s, t in zip(values, truth, strict=True) if not t)
        print(
            f"{name:20} {auc(truth, values):8.2%} {rate:>9} {same:11.2f} {diff:10.2f} {median(times):9.1f}"
        )
        if details:
            for row, value in zip(rows, values, strict=True):
                row[name] = round(value, 4)
    if matched:
        print(
            f"Components, {len(matched)} comparisons within query: {matched.count(1)} wins, "
            f"{matched.count(0.5)} ties, losses: {matched.count(0)}"
        )
    print(
        f"Unscorable pairs (included at zero): {sum(r.street_similarity is None for r in results)}"
    )
    print("Component score bands        Same   Different")
    for lo in range(0, 100, 20):
        labels = [t for t, s in zip(truth, values, strict=True) if min(int(s) // 20, 4) == lo // 20]
        print(
            f"  {lo:2} to {'100' if lo == 80 else '<' + str(lo + 20):<5} {sum(labels):19} {len(labels) - sum(labels):11}"
        )
    regions = sorted({r.get("country") or "US" for r in rows})
    if len(regions) > 1:
        print("Component ROC AUC by country")
        for country in regions:
            indices = [i for i, r in enumerate(rows) if (r.get("country") or "US") == country]
            labels = [truth[i] for i in indices]
            if len(set(labels)) == 2:
                print(
                    f"  {country}  n={len(indices)}  {auc(labels, [values[i] for i in indices]):.2%}"
                )
    calibrated = [r.confidence_at(prior) for r in results]
    usable = [(y, p / 100) for y, p in zip(truth, calibrated, strict=True) if p is not None]
    print(f"Calibrated coverage {len(usable)}/{len(rows)} at prior {prior:g}")
    if len({y for y, _ in usable}) == 2:
        area, brier, loss, ece = metrics(*zip(*usable, strict=True))
        print(
            f"Confidence ROC AUC {area:.3%}  Brier {brier:.5f}  Log loss {loss:.5f}  ECE-10 {ece:.3%}"
        )
    if details:
        for row, value in zip(rows, calibrated, strict=True):
            row["confidence"] = value
        with details.open("x", newline="", encoding="utf8") as output:
            writer = csv.DictWriter(output, fieldnames=[*rows[0], "factors"])
            writer.writeheader()
            for row, result in zip(rows, results, strict=True):
                writer.writerow(dict(row, factors="|".join(result.factors)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pairs", type=Path, nargs="?", default=DATA / "international.csv")
    parser.add_argument("--split", choices=["dev", "test"], default="test")
    parser.add_argument("--prior", type=float, default=0.5)
    parser.add_argument("--details", type=Path, help="Write per-pair scores to a new CSV")
    args = parser.parse_args()
    try:
        print(f"{args.pairs.name} ({args.split})")
        evaluate(load(args.pairs, args.split), args.details, args.prior)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
