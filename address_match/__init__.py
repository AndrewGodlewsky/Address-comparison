"""Symmetric address evidence score. Application thresholds belong to the caller."""

import re
import unicodedata
from dataclasses import dataclass
from math import prod

from rapidfuzz.distance import DamerauLevenshtein

from .calibration import predictors, probability, validate_prior
from .normalize import Address, parse


@dataclass(frozen=True)
class Result:
    score: float
    factors: dict[str, float]
    street_similarity: float | None

    @property
    def confidence(self) -> float | None:
        """Estimated match percentage for the balanced reference population."""
        return self.confidence_at(0.5)

    def confidence_at(self, prior: float) -> float | None:
        validate_prior(prior)
        if self.street_similarity is None or "country_conflict" in self.factors:
            return None
        values = predictors(
            self.score / 100,
            "number_conflict" in self.factors,
            "unit_conflict" in self.factors,
            "unit_missing" in self.factors,
        )
        return round(100 * probability(values, prior), 4)


def folded(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    return " ".join(re.findall(r"\w+", "".join(c for c in text if not unicodedata.combining(c))))


def compare(
    left: str, right: str, *, country: str = "", left_country: str = "", right_country: str = ""
) -> Result:
    return compare_parsed(
        parse(left, left_country or country), parse(right, right_country or country)
    )


def score(left: str, right: str, **countries: str) -> float:
    """Return 0–100 evidence points. Use compare() for factors and parse failures."""
    return compare(left, right, **countries).score


def confidence(left: str, right: str, *, prior: float = 0.5, **countries: str) -> float | None:
    """Return a calibrated percentage, or None outside the same-country parser's scope."""
    return compare(left, right, **countries).confidence_at(prior)


def range_endpoint(a: Address, b: Address) -> bool:
    if a.country != b.country or a.country in ("US", "CA", "CN"):
        return False
    for value, other in [(a.number, b.number), (b.number, a.number)]:
        if re.fullmatch(r"\d+-\d+", value) and other in value.split("-"):
            return True
    return False


def compare_parsed(a: Address | None, b: Address | None) -> Result:
    if not a or not b or not folded(a.street) or not folded(b.street):
        return Result(0.0, {"unscorable": 0.0}, None)

    if a.country == b.country == "CN":
        from .china import comparable

        a, b = comparable(a, b)

    factors = {}

    def field(key: str, conflict: float, missing: float):
        x, y = getattr(a, key), getattr(b, key)
        if x != y:
            if x and y:
                factors[key + "_conflict"] = conflict
            else:
                factors[key + "_missing"] = missing

    field("country", 0.02, 0.90)
    if range_endpoint(a, b):
        factors["number_range_endpoint"] = 0.68
    else:
        field("number", 0.08, 0.55)
    if not (a.number or b.number):
        factors["number_absent"] = 0.40
    field("unit", 0.32, 0.82)
    if a.unit and b.unit:
        field("unit_type", 0.60, 0.90)
    field("building", 0.30, 0.82)
    field("district", 0.25, 0.96)
    field("entrance", 0.32, 0.82)
    field("suffix", 0.48, 0.92)
    field("pre_type", 0.48, 0.92)
    if (
        a.pre_direction
        and a.pre_direction == b.post_direction
        and not (a.post_direction or b.pre_direction)
    ) or (
        b.pre_direction
        and b.pre_direction == a.post_direction
        and not (b.post_direction or a.pre_direction)
    ):
        factors["direction_moved"] = 0.90
    else:
        field("pre_direction", 0.30, 0.85)
        field("post_direction", 0.30, 0.85)

    x, y = folded(a.street), folded(b.street)
    similarity = DamerauLevenshtein.normalized_similarity(x, y)
    if re.findall(r"\d+", x) != re.findall(r"\d+", y):
        factors["street_number_conflict"] = 0.12
    if similarity < 1:
        factors["street_spelling"] = 0.04 + 0.96 * similarity**2

    field("state", 0.25, 0.98)
    same_post = bool(a.postcode and a.postcode == b.postcode)
    same_city = bool(a.city and b.city and folded(a.city) == folded(b.city))
    if a.postcode and b.postcode:
        if not same_post:
            factors["postcode_conflict"] = 0.80 if same_city else 0.50
    elif a.postcode or b.postcode:
        factors["postcode_missing"] = 0.94
    if a.city and b.city:
        if not same_city:
            city_similarity = DamerauLevenshtein.normalized_similarity(
                folded(a.city), folded(b.city)
            )
            floor = 0.87 if same_post else 0.45
            factors["city_difference"] = floor + (1 - floor) * city_similarity
    elif a.city or b.city:
        factors["city_missing"] = 0.96
    if not ((a.city and b.city) or (a.postcode and b.postcode)):
        factors["no_shared_locality"] = 0.55
    elif same_city and not (a.postcode or b.postcode or (a.state and b.state)):
        factors["city_only"] = 0.95
    return Result(round(100.0 * prod(factors.values()), 4), factors, similarity)
