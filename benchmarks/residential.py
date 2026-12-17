"""French assessor-entered housing addresses, grouped by official BAN address ID."""

import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

API = "https://data.ademe.fr/data-fair/api/v1/datasets/meg-83tjwtg8dyz4vv7h1dqe/lines"
CITIES = {
    "dev": ("31555", "44109", "67482", "35238", "21231", "80021", "25056", "37261"),
    "test": ("33063", "59350", "34172", "38185", "49007", "86194", "63113", "72181"),
}
FIELDS = (
    "identifiant_ban",
    "adresse_brut",
    "nom_commune_brut",
    "code_postal_brut",
    "numero_voie_ban",
    "nom_rue_ban",
    "type_batiment",
    "numero_dpe",
)


def download(city):
    path = Path(f".cache/ademe-{city}.json")
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        query = urlencode(
            {
                "size": 5000,
                "select": ",".join(FIELDS),
                "qs": f'code_insee_ban:"{city}" AND date_etablissement_dpe:[2022-01-01 TO 2025-12-31]',
                "sort": "numero_dpe",
            }
        )
        with urlopen(API + "?" + query, timeout=60) as response:
            rows = json.load(response)["results"]
        if not rows:
            raise ValueError(f"No data for {city}")
        path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf8")
    return json.loads(path.read_text(encoding="utf8"))


def france():
    from collections import defaultdict
    from hashlib import sha256

    for split, codes in CITIES.items():
        for city in codes:
            variants = defaultdict(dict)
            street_no = {}
            for row in download(city):
                if not all(row.get(k) for k in FIELDS) or row["type_batiment"] not in (
                    "appartement",
                    "maison",
                ):
                    continue
                uid = row["identifiant_ban"]
                if not uid.startswith(city + "_"):
                    continue
                text = f"{row['adresse_brut']}, {int(row['code_postal_brut']):05d} {row['nom_commune_brut']}"
                variants[uid].setdefault(text.upper(), text)
                street_no[uid] = (row["nom_rue_ban"], row["numero_voie_ban"])
            keys = sorted(variants, key=lambda k: sha256(k.encode()).digest())
            by_road = defaultdict(list)
            by_number = defaultdict(list)
            for uid in keys:
                road, number = street_no[uid]
                by_road[road].append(uid)
                by_number[number].append(uid)
            used = set()
            for kind in ("other_number", "other_street"):
                count = 0
                for uid in keys:
                    if uid in used or len(variants[uid]) < 2:
                        continue
                    road, number = street_no[uid]
                    candidates = by_road[road] if kind == "other_number" else by_number[number]
                    other = next(
                        (k for k in candidates if k not in used and street_no[k] != (road, number)),
                        None,
                    )
                    if not other:
                        continue
                    left, positive = list(variants[uid].values())[:2]
                    negative = next(iter(variants[other].values()))
                    used.update((uid, other))
                    yield split, "ademe", "same_ban", 1, "FR", left, positive
                    yield split, "ademe", kind, 0, "FR", left, negative
                    count += 1
                    if count == 30:
                        break
                if count != 30:
                    raise ValueError(f"Not enough {kind} pairs in {city}")


def edmonton():
    import csv
    from collections import defaultdict
    from hashlib import sha256
    from urllib.request import urlretrieve

    path = Path(".cache/edmonton.csv")
    if not path.exists():
        query = urlencode(
            {
                "$select": "suite,house_number,street_name",
                "$where": "suite is not null and house_number is not null and mill_class_1='RESIDENTIAL'",
                "$order": "street_name,house_number,suite",
                "$limit": 50000,
            }
        )
        urlretrieve("https://data.edmonton.ca/resource/q7d6-ambg.csv?" + query, path)
    units = defaultdict(set)
    with path.open(encoding="utf8", newline="") as source:
        for row in csv.DictReader(source):
            if row["suite"].isalnum() and row["house_number"].isdigit() and row["street_name"]:
                units[row["house_number"], row["street_name"]].add(row["suite"])
    keys = sorted(
        (k for k, v in units.items() if len(v) > 1), key=lambda k: sha256(repr(k).encode()).digest()
    )
    if len(keys) < 960:
        raise ValueError("Insufficient buildings")
    for i, key in enumerate(keys[:960]):
        split = "dev" if i < 480 else "test"
        a, b = sorted(units[key])[:2]
        base = " ".join(key)
        left = f"{a}-{base}, Edmonton AB"
        for label, unit in [(1, a), (0, b)]:
            # Simulate one-sided omission in 10% of each class, on different buildings.
            omit = i % 10 == label
            variant = "" if omit else f" Unit {unit}"
            kind = "unit_omitted" if omit else ("same_unit" if label else "other_unit")
            yield split, "edmonton", kind, label, "CA", left, f"{base}{variant}, Edmonton AB"
