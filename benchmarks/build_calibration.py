"""Build an address-free feature snapshot. Run as a module from the repository root."""

import csv
from collections import defaultdict
from hashlib import sha256
from itertools import chain
from pathlib import Path
from urllib.request import urlretrieve

from rapidfuzz.distance import DamerauLevenshtein, JaroWinkler, Levenshtein

from address_match import compare
from benchmark import DATA, guarded, load, normalize

from .residential import edmonton, france

REV = "ef95322d3a880220ec4cb2432950b908132b3561"
CT_HASHES = {
    "val": "7c7c450519e60c75104c7dbfa260901a05a5b5a0a061ece2728a3c1cbda36ba7",
    "test": "601a7d9db24c3caacfa452ef54aebd28a20032d1cadcb46b60d4cf90a7dd99cb",
}


def connecticut():
    import duckdb

    for part, checksum in CT_HASHES.items():
        path = Path(f".cache/ct-{part}.parquet")
        if not path.exists():
            urlretrieve(
                f"https://huggingface.co/datasets/zhangdav/address-matching-by-pair-type/resolve/{REV}/case2s/{part}.parquet",
                path,
            )
        if sha256(path.read_bytes()).hexdigest() != checksum:
            raise ValueError(f"Unexpected file: {path}")
        buckets = defaultdict(list)
        for aid, bid, a, b, az, bz, _, kind, label in duckdb.read_parquet(str(path)).fetchall():
            if kind == "case0":
                kind = "identical" if a == b else "variant"
            buckets[kind].append(
                (sha256(repr((aid, bid, a, b)).encode()).digest(), a, b, az, bz, label)
            )
        sizes = {
            "identical": 240,
            "variant": 240,
            "case1": 240,
            "case2s": 120,
            "case2": len(buckets["case2"]),
            "case3": 120 - len(buckets["case2"]),
        }
        for kind, n in sizes.items():
            if not 0 <= n <= len(buckets[kind]):
                raise ValueError(f"Invalid stratum size: {kind}")
            for _, a, b, az, bz, label in sorted(buckets[kind])[:n]:
                yield (
                    "dev" if part == "val" else "test",
                    "connecticut",
                    kind,
                    label,
                    "US",
                    f"{a}, {az}",
                    f"{b}, {bz}",
                )


def international():
    for split in ["dev", "test"]:
        for r in load(DATA / "international.csv", split):
            yield (
                split,
                "international",
                r["category"],
                int(r["label"] == "same"),
                r["country"],
                r["left"],
                r["right"],
            )


def features(left, right, country):
    a, b = normalize(left), normalize(right)
    tokens_a, tokens_b = set(a.split()), set(b.split())
    tri_a = {a[i : i + 3] for i in range(len(a) - 2)}
    tri_b = {b[i : i + 3] for i in range(len(b) - 2)}
    result = compare(left, right, country=country)
    return {
        "exact": int(a == b),
        "levenshtein": Levenshtein.normalized_similarity(a, b),
        "damerau": DamerauLevenshtein.normalized_similarity(a, b),
        "jaro_winkler": JaroWinkler.normalized_similarity(a, b),
        "digits_lev": guarded(a, b),
        "jaccard": len(tokens_a & tokens_b) / max(1, len(tokens_a | tokens_b)),
        "trigram_dice": 2 * len(tri_a & tri_b) / max(1, len(tri_a) + len(tri_b)),
        "components": result.score / 100,
        "parsed": int(result.street_similarity is not None),
        "number_conflict": int("number_conflict" in result.factors),
        "unit_conflict": int("unit_conflict" in result.factors),
        "unit_missing": int("unit_missing" in result.factors),
    }


def build():
    Path(".cache").mkdir(exist_ok=True)
    for split, source, kind, label, country, a, b in chain(
        france(), edmonton(), connecticut(), international()
    ):
        metrics = features(a, b, country)
        yield dict(
            split=split,
            source=source,
            kind=kind,
            country=country,
            label=label,
            **{k: round(v, 8) for k, v in metrics.items()},
        )


if __name__ == "__main__":
    rows = list(build())
    with (DATA / "calibration.csv").open("w", encoding="utf8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
