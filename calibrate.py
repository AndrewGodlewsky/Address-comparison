"""Fit on development pairs and measure calibration on the frozen test set."""

import argparse
import csv
import json
from collections import Counter

from address_match.calibration import MODEL_PATH, predictors, probability
from benchmark import DATA, bins, metrics

FORMULAS = (
    "exact",
    "levenshtein",
    "damerau",
    "jaro_winkler",
    "digits_lev",
    "jaccard",
    "trigram_dice",
    "components",
)


def sample(split):
    with (DATA / "calibration.csv").open(encoding="utf8", newline="") as f:
        return [row for row in csv.DictReader(f) if row["split"] == split]


def vector(row):
    return predictors(
        float(row["components"]),
        int(row["number_conflict"]),
        int(row["unit_conflict"]),
        int(row["unit_missing"]),
    )


def logistic(train_x, train_y):
    from sklearn.linear_model import LogisticRegression

    return LogisticRegression(class_weight="balanced", tol=1e-10, max_iter=1000).fit(
        train_x, train_y
    )


def fit_reference(rows):
    if any(r["split"] != "dev" for r in rows):
        raise ValueError("Reference model must be fitted on dev only")
    fit = logistic([vector(r) for r in rows], [int(r["label"]) for r in rows])
    return {
        "intercept": round(float(fit.intercept_[0]), 10),
        "weights": [round(float(x), 10) for x in fit.coef_[0]],
    }


def report(name, truth, pred):
    a, b, loss, e = metrics(truth, pred)
    print(f"{name:<25} {a:8.3%} {b:9.5f} {loss:10.5f} {e:9.3%}")


def main():
    from sklearn.isotonic import IsotonicRegression

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--export", action="store_true", help="Replace the bundled model with the fit on dev"
    )
    args = parser.parse_args()
    train = [r for r in sample("dev") if r["parsed"] == "1"]
    model = fit_reference(train)
    if args.export:
        MODEL_PATH.write_text(json.dumps(model, indent=2) + "\n", encoding="utf8")
    all_rows = sample("test")
    test = [r for r in all_rows if r["parsed"] == "1"]
    labels = [int(r["label"]) for r in train]
    truth = [int(r["label"]) for r in test]
    print(f"{len(train)} fit, {len(test)}/{len(all_rows)} test pairs scorable")
    print("Excluded by source:", dict(Counter(r["source"] for r in all_rows if r["parsed"] == "0")))
    print("Method                     ROC AUC     Brier   Log loss    ECE-10")
    for key in FORMULAS:
        x = [[float(r[key])] for r in train]
        values = [float(r[key]) for r in test]
        fit = logistic(x, labels)
        probs = fit.predict_proba([[v] for v in values])[:, 1].tolist()
        report(key + " + sigmoid", truth, probs)

    train_raw = [float(r["components"]) for r in train]
    raw = [float(r["components"]) for r in test]
    report("components uncalibrated", truth, raw)
    counts = Counter(labels)
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.001, y_max=0.999)
    iso.fit(train_raw, labels, sample_weight=[1 / counts[y] for y in labels])
    report("components + isotonic", truth, iso.predict(raw).tolist())
    beta = logistic([vector(r)[:2] for r in train], labels)
    report(
        "components + beta", truth, beta.predict_proba([vector(r)[:2] for r in test])[:, 1].tolist()
    )
    estimates = [probability(vector(r), model=model) for r in test]
    report("beta + conflict flags", truth, estimates)
    print("\nCutoff    Correct    False    Precision    Recall (scorable pairs)")
    confidence = [round(p * 100, 4) for p in estimates]
    for cutoff in (50, 70, 80, 90, 95, 99):
        selected = [y for y, c in zip(truth, confidence, strict=True) if c >= cutoff]
        correct = sum(selected)
        precision = f"{correct / len(selected):.2%}" if selected else "n/a"
        print(
            f"{cutoff:>5}% {correct:>10} {len(selected) - correct:>8} "
            f"{precision:>12} {correct / sum(truth):>9.2%}"
        )
    print("\nReference model by source")
    for source in sorted({r["source"] for r in test}):
        idx = [i for i, r in enumerate(test) if r["source"] == source]
        report(f"{source} ({len(idx)})", [truth[i] for i in idx], [estimates[i] for i in idx])
    print("\nConfidence band    Count    Predicted    Observed")
    for i, n, p, rate in bins(truth, estimates):
        print(f"{10 * i:>3}-{10 * i + 10:<3}          {n:6}     {p:8.2%}    {rate:8.2%}")


if __name__ == "__main__":
    main()
