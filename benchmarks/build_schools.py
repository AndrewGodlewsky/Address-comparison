"""Rebuild the offline sample from two public-domain NCES EDGE archives."""

import csv
import re
from collections import defaultdict
from hashlib import sha256
from itertools import combinations
from math import cos, hypot, radians
from pathlib import Path
from typing import NamedTuple
from urllib.request import urlretrieve
from zipfile import ZipFile

HASHES = {
    "2324": "7542cfed5345c73b57c70afa4fed54bfb911d7259a73fc3f5440301d6db96043",
    "2425": "9dc51ecd5cdf6e38bdb679f7ac95e2bf73ee3fb48718b8612cf830800cffb288",
}


class School(NamedTuple):
    id: str
    street: str
    city: str
    state: str
    zip: str
    lat: float
    lon: float

    def address(self):
        return f"{self.street}, {self.city}, {self.state} {self.zip}"


def read(year):
    path = Path(f".cache/{year}.zip")
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        urlretrieve(
            f"https://nces.ed.gov/programs/edge/data/EDGE_GEOCODE_PUBLICSCH_{year}.zip", path
        )
    if sha256(path.read_bytes()).hexdigest() != HASHES[year]:
        raise ValueError(f"Unexpected NCES archive checksum for {year}")
    with (
        ZipFile(path) as archive,
        archive.open(next(n for n in archive.namelist() if n.endswith(".TXT"))) as data,
    ):
        for row in data:
            cols = row.decode("utf8").strip().split("|")
            if len(cols) != 23 or not cols[4][:1].isdigit() or not cols[7].isdigit():
                continue
            # Site coordinates cannot establish occupancy within a building.
            if re.search(
                r"#|\b(APT|SUITE|STE|UNIT|ROOM|RM|BLDG|BUILDING|FLOOR)\b", cols[4], re.IGNORECASE
            ):
                continue
            yield School(cols[0], *cols[4:8], float(cols[12]), float(cols[13]))


def distance(a, b):
    """Approximate separation in meters for nearby sites."""
    return 111_000 * hypot(a.lat - b.lat, (a.lon - b.lon) * cos(radians((a.lat + b.lat) / 2)))


def pairs():
    previous = {s.id: s for s in read("2324")}
    grouped = defaultdict(list)
    for b in read("2425"):
        grouped[b.zip].append(b)
        a = previous.get(b.id)
        if (
            a
            and (a.lat, a.lon) == (b.lat, b.lon)
            and a.zip == b.zip
            and a.street.upper() != b.street.upper()
            and a.street.split()[0] == b.street.split()[0]
        ):
            yield "same", "year_change", a, b

    for group in grouped.values():
        for a, b in combinations(group, 2):
            if distance(a, b) < 500:
                continue
            x, y = a.street.upper().split(), b.street.upper().split()
            if x == y or min(len(x), len(y)) < 2:
                continue
            if x[0] == y[0]:
                yield "different", "same_number", a, b
            elif x[1:] == y[1:]:
                yield "different", "same_street", a, b


def sample():
    counts = defaultdict(int)
    used = set()
    for label, category, a, b in sorted(
        pairs(), key=lambda p: sha256((p[2].id + p[3].id).encode()).digest()
    ):
        split = "dev" if int(a.zip) % 3 == 0 else "test"
        cap = (40 if split == "dev" else 80) * (2 if label == "same" else 1)
        addresses = {a.address().upper(), b.address().upper()}
        if counts[split, category] >= cap or addresses & used:
            continue
        used.update(addresses)
        counts[split, category] += 1
        yield split, category, label, a.address(), b.address(), a.id, b.id


if __name__ == "__main__":
    with Path(__file__).with_name("schools.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["split", "category", "label", "left", "right", "left_id", "right_id"])
        writer.writerows(sorted(sample()))
