"""Evaluate mainland China pairs. No material from the PDF is checked into Git."""

import argparse
import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from urllib.request import urlopen

from opencc import OpenCC
from rapidfuzz.distance import Levenshtein

from benchmark import DATA, auc, component, metrics, normalize, paired

URL = (
    "https://assets.contentstack.io/v3/assets/blt6e0870f0af5ad878/blt5a2bb81114ce0a01/"
    "647410a086bda560ff5301b1/china-hospital-list-2022-july.pdf"
)
DIGEST = "e99af8d2ccfcf95b1115976b1e668df780e35a415b69c790b1679e9c85281806"
CACHE = DATA.parent / ".cache"
SIMPLIFY = OpenCC("t2s")
SCENARIOS = ("zh-zh", "en-en", "zh-en", "en-en UK")


def extract(download):
    source = CACHE / "fwd.pdf"
    if not source.exists():
        if not download:
            raise SystemExit("Use --download once to cache the source directory.")
        CACHE.mkdir(exist_ok=True)
        with urlopen(URL, timeout=90) as response:
            content = response.read()
        if sha256(content).hexdigest() != DIGEST:
            raise ValueError("Unexpected directory download")
        source.write_bytes(content)
    if sha256(source.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Unexpected directory version")
    saved = CACHE / f"china-{DIGEST[:12]}.json"
    if saved.exists():
        return json.loads(saved.read_text(encoding="utf8"))

    import pdfplumber

    rows = []
    settings = {
        "vertical_strategy": "explicit",
        "explicit_vertical_lines": [35, 108, 169, 334, 509, 580],
        "horizontal_strategy": "lines",
        "edge_min_length": 120,
    }
    with pdfplumber.open(source) as pdf:
        for page in pdf.pages:
            table = page.extract_table(settings)
            for row in table[1:]:
                # City, facility name, address. Do not save phone numbers.
                rows.append([unicodedata.normalize("NFKC", s or "") for s in row[1:4]])
            page.close()
    if len(rows) != 1780:
        raise ValueError("Unexpected table layout")
    saved.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf8")
    return rows


@dataclass(frozen=True)
class Place:
    city: str
    name: str
    number: str
    zh: str
    en: str


def places(rows):
    seen = set()
    for city, name, address in rows:
        parts = city.splitlines()
        lines = address.splitlines()
        if len(parts) != 2 or len(lines) < 2 or not name:
            continue
        cn, en = parts
        street = lines[0].replace(" ", "")
        english = " ".join(lines[1:])
        # Select single-site bilingual entries by source fields, never by model output.
        match = re.fullmatch(r"([^\d]+)(\d+)號", street)
        if not match or re.search("[一-鿿]", english) or not re.search("[A-Za-z]", en):
            continue
        number = match[2]
        if re.findall(r"\d+", english) != [number]:
            continue
        city_name = cn.removesuffix("市")
        city_prefix = city_name + "市"
        zh = street if city_prefix in street else city_prefix + street
        # Directory entries can omit province, city or district for the same site.
        road = re.split("[省市區县縣]", street)[-1]
        key = SIMPLIFY.convert(city_prefix + road)
        if key in seen:
            continue
        seen.add(key)
        facility = SIMPLIFY.convert(re.sub("[^一-鿿]", "", name.splitlines()[0]))
        if not re.search(rf"\b{re.escape(en)}\b", english.partition(",")[2], re.IGNORECASE):
            english = f"{english}, {en}"
        yield Place(SIMPLIFY.convert(city_name), facility, number, zh, english)


def split_for(city):
    return "dev" if sha256(city.encode()).digest()[0] < 64 else "test"


def variant(place, mode):
    if mode == "zh-zh":
        text = SIMPLIFY.convert(place.zh)
        text = re.sub(r"市[^市区]{1,7}区", "市", text, count=1)
        return text.replace("市", "市，", 1).replace("号", " 号")
    text = re.sub(r",\s*[^,]+ District,", ",", place.en, flags=re.IGNORECASE)
    text = re.sub(r"\bRoad\b", "Rd.", text, flags=re.IGNORECASE)
    text = re.sub(r"\bStreet\b", "St.", text, flags=re.IGNORECASE)
    return re.sub(r"^(\d+)\s+", r"No. \1 ", text).upper()


def pairs(records, split, uk):
    cities = defaultdict(list)
    for place in records:
        if split_for(place.city) == split:
            cities[place.city].append(place)

    samples = defaultdict(list)
    for group in cities.values():
        for item in group:
            others = [p for p in group if p.zh != item.zh and p.en != item.en]
            if not others:
                continue
            # Favor same-number alternatives, then the nearest Chinese spelling.
            alternative = min(
                others,
                key=lambda p: (p.number != item.number, Levenshtein.distance(item.zh, p.zh), p.zh),
            )
            inputs = {
                "zh-zh": (variant(item, "zh-zh"), "zh"),
                "en-en": (variant(item, "en-en"), "en"),
                "zh-en": (item.zh, "en"),
            }
            external = uk.get(item.name)
            if external and item.number in re.findall(r"\d+", external):
                inputs["en-en UK"] = (external, "en")
            for scenario, (left, field) in inputs.items():
                for candidate in (item, alternative):
                    samples[scenario].append(
                        {
                            "country": "CN",
                            "left_id": item.zh,
                            "right_id": candidate.zh,
                            "left": left,
                            "right": getattr(candidate, field),
                            "label": "same" if candidate == item else "different",
                        }
                    )
    return samples


def report(name, rows):
    truth = [row["label"] == "same" for row in rows]
    results = [component(row) for row in rows]
    scores = [result.score for result in results]
    baseline = [
        Levenshtein.normalized_similarity(normalize(r["left"]), normalize(r["right"])) for r in rows
    ]
    comparisons = paired(rows, scores)
    usable = [
        (y, r.confidence / 100)
        for y, r in zip(truth, results, strict=True)
        if r.confidence is not None
    ]
    area, brier, _, ece = metrics(*zip(*usable, strict=True))
    print(
        f"{name}  {len(usable)}/{len(rows)} scorable, Levenshtein AUC {auc(truth, baseline):.2%}, "
        f"raw AUC {auc(truth, scores):.2%}, wins/ties/losses "
        f"{comparisons.count(1)}/{comparisons.count(0.5)}/{comparisons.count(0)}"
    )
    print(f"  Confidence AUC {area:.2%}, Brier {brier:.5f}, ECE-10 {ece:.2%}")
    for cutoff in (70, 90):
        accepted = [y for y, p in usable if p >= cutoff / 100]
        print(
            f"  At {cutoff}: {sum(accepted)}/{sum(truth)} positives accepted "
            f"({sum(accepted) / sum(truth):.2%}), {len(accepted) - sum(accepted)} false"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Cache the pinned PDF if absent")
    parser.add_argument("--split", choices=("dev", "test"), default="test")
    args = parser.parse_args()
    uk = json.loads((DATA / "china_english.json").read_text(encoding="utf8"))
    records = list(places(extract(args.download)))
    samples = pairs(records, args.split, uk)
    print(f"{len(records)} eligible sites across both splits; {args.split} results")
    for scenario in SCENARIOS:
        if samples[scenario]:
            report(scenario, samples[scenario])


if __name__ == "__main__":
    main()
