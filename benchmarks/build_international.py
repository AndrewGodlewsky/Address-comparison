"""Sample original/cleaned addresses and same-city alternatives from AddressTable."""

import csv
import io
import struct
import zlib
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from urllib.request import Request, urlopen

URL = "https://zenodo.org/records/20841898/files/AddressTable.zip"
# Paired named clean.csv and dirty.csv members in the fixed 7.26 GB Zenodo release.
RANGES = {
    "hotel": (
        3941949914,
        4011700560,
        "739ba279b1143164fb8b17f6de6d145d141de29a499e95e470fae51f1fc69cf0",
    ),
    "hospital": (
        4461204625,
        4463824900,
        "66cb57b88b047180494475024ca18567b062f4a3763e1b67acd7e8d75bc4c5c4",
    ),
    "library": (
        4442111634,
        4442648100,
        "4bb99578a91f69cb93b016051880cea649603ab952768cdf9736a9b72860cf69",
    ),
    "museum": (
        5194530377,
        5195194200,
        "714c73af5374dc0ff0ca8b1afc351ced35757dcce3b804b299e85ae96d50079a",
    ),
    "school": (
        6578574998,
        6579387700,
        "de96f52b4b51ec38221e786e108b6db147c17c1ea6fe178b84e585d8fc666e49",
    ),
}
COUNTRIES = ["AU", "BR", "CA", "CH", "DE", "ES", "FR", "GB", "IT", "NL", "NZ", "US"]


def tables(name):
    start, end, digest = RANGES[name]
    cache = Path(".cache") / (name + ".bin")
    cache.parent.mkdir(exist_ok=True)
    if not cache.exists():
        request = Request(URL, headers={"Range": f"bytes={start}-{end}"})
        with urlopen(request, timeout=120) as response:
            if response.status != 206:
                raise ValueError("Zenodo did not honor the byte range")
            data = response.read(end - start + 1)
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected download for {name}")
        cache.write_bytes(data)
    data = cache.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Corrupt {cache}")
    # Start each raw DEFLATE stream after its ZIP local header, filename and extra fields.
    for side in ("clean", "dirty"):
        length, extra = struct.unpack_from("<HH", data, 26)
        if not data.startswith(b"PK\x03\x04") or not data[30 : 30 + length].endswith(
            f"/{side}.csv".encode()
        ):
            raise ValueError("Unexpected ZIP layout")
        decoder = zlib.decompressobj(-15)
        content = decoder.decompress(data[30 + length + extra :])
        if not decoder.eof:
            raise ValueError("Incomplete member")
        yield csv.DictReader(io.TextIOWrapper(io.BytesIO(content), encoding="utf8", newline=""))
        data = decoder.unused_data
        data = data[data.find(b"PK\x03\x04") :]


def render(r, country):
    number, road, city, post = (
        r[k].strip() for k in ("house_number", "road", "locality", "postcode")
    )
    if country in ("DE", "CH", "NL", "IT", "ES"):
        parts = [f"{road} {number}", f"{post} {city}"]
    elif country == "BR":
        parts = [road, number, city, post]
    elif country == "FR":
        parts = [f"{number} {road}", f"{post} {city}"]
    else:
        parts = [f"{number} {road}", city, post]
    return ", ".join(" ".join(x.split()) for x in parts if x.strip())


def sample():
    places = defaultdict(dict)
    for source in RANGES:
        clean, dirty = tables(source)
        for a, b in zip(clean, dirty, strict=True):
            if a["id"] != b["id"]:
                raise ValueError("Row IDs do not line up")
            country = a["country_code"].upper()
            if country not in COUNTRIES or not (
                a["locality"]
                and a["road"]
                and a["house_number"]
                and b["road"]
                and (b["locality"] or b["postcode"])
            ):
                continue
            left, right = render(b, country), render(a, country)
            if left.upper() == right.upper() or "\ufffd" in left + right:
                continue
            key = tuple(a[k].strip().upper() for k in ("locality", "road", "house_number"))
            places[country].setdefault(key, (a["id"], left, right, source))
    for country in COUNTRIES:
        group = places[country]
        keys = sorted(group, key=lambda k: group[k][0])
        cities = defaultdict(list)
        for k in keys:
            cities[k[0]].append(k)
        used = set()
        for split in ("dev", "test"):
            count = 0
            for kind, limit in [("same_road", 30), ("same_number", 50), ("same_city", 60)]:
                for k in keys:
                    if count >= limit:
                        break
                    if k in used:
                        continue
                    candidates = [j for j in cities[k[0]] if j not in used and j != k]
                    if kind == "same_road":
                        candidates = [j for j in candidates if j[1] == k[1]]
                    elif kind == "same_number":
                        candidates = [j for j in candidates if j[2] == k[2]]
                    else:
                        candidates = [j for j in candidates if j[1] != k[1] and j[2] != k[2]]
                    if not candidates:
                        continue
                    j = candidates[0]
                    uid, left, right, source = group[k]
                    used.update((k, j))
                    count += 1
                    yield split, country, "original_clean", "same", left, right, uid, uid, source
                    yield (
                        split,
                        country,
                        kind,
                        "different",
                        left,
                        group[j][2],
                        uid,
                        group[j][0],
                        source,
                    )
            if count != 60:
                raise ValueError(f"Insufficient queries in {split} for {country}")


if __name__ == "__main__":
    rows = list(sample())
    with (
        Path(__file__)
        .with_name("international.csv")
        .open("w", newline="", encoding="utf8") as output
    ):
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(
            [
                "split",
                "country",
                "category",
                "label",
                "left",
                "right",
                "left_id",
                "right_id",
                "source",
            ]
        )
        writer.writerows(rows)
