import csv
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from address_match import compare, parse, score
from address_match.link import link_files
from benchmark import DATA, auc, component, load, paired

ROOT = Path(__file__).resolve().parents[1]


class ScoreTests(unittest.TestCase):
    def test_identifiers(self):
        base = "45 N Maple St Apt 4B, Boston MA 02108"
        for street, expected, reason in [
            ("45 North Maple Street #4B", 100, None),
            ("46 N Maple St Apt 4B", 8, "number_conflict"),
            ("45 N Maple St Apt 4C", 32, "unit_conflict"),
            ("45 N Maple St", 82, "unit_missing"),
            ("45 S Maple St Apt 4B", 30, "pre_direction_conflict"),
            ("45 N Maple Ave Apt 4B", 48, "suffix_conflict"),
        ]:
            with self.subTest(street=street):
                result = compare(base, street + ", Boston MA 02108")
                self.assertEqual(result.score, expected)
                if reason:
                    self.assertIn(reason, result.factors)
                self.assertFalse(hasattr(result, "decision"))

    def test_missing_house_number(self):
        self.assertEqual(score("123 Main St, Boston MA 02108", "Main St, Boston MA 02108"), 55)
        self.assertLess(score("10 Main St", "10 Main St"), 100)

    def test_typo_and_numeric_street(self):
        typo = score("8 Lincoln St, Miami FL 33101", "8 Linclon St, Miami FL 33101")
        self.assertGreater(typo, score("8 15th St, Miami FL 33101", "8 16th St, Miami FL 33101"))
        self.assertLess(typo, 100)

    def test_country_layouts(self):
        examples = [
            ("GB", "Flat 4, 10 Park St, London SW1A 2AA", "10 Park Street Flat 4, London SW1A2AA"),
            ("AU", "4/20 King St, Sydney NSW 2000", "Unit 4, 20 King Street, Sydney NSW 2000"),
            (
                "CA",
                "4-100 King St W, Toronto ON M5V 3L9",
                "100 King Street West Apt 4, Toronto ON M5V3L9",
            ),
            (
                "BR",
                "Av. Paulista, 123, São Paulo SP, 01310-000",
                "Avenida Paulista 123, Sao Paulo SP 01310000",
            ),
            ("DE", "Hauptstraße 12, 10115 Berlin", "Hauptstr. 12, 10115 Berlin"),
            ("CH", "Bahnhofstrasse 1, 8001 Zürich", "Bahnhofstr. 1, 8001 Zurich"),
            ("FR", "8 Av. de l'Opéra, 75001 Paris", "8 Avenue de l'Opera, 75001 Paris"),
            ("ES", "Avda. América 31, 28002 Madrid", "Avenida America 31, 28002 Madrid"),
            ("IT", "Via Roma, 12, 00184 Roma", "Via Roma 12, 00184 Roma"),
            ("NL", "Damrak 26-G, 1012 LG Amsterdam", "Damrak 26G, 1012LG Amsterdam"),
            ("NZ", "30 Queen St, Auckland 1010", "30 Queen Street, Auckland, 1010"),
            ("US", "12½ Brook Rd, Miami FL 33101", "12 1/2 Brook Road, Miami FL 33101"),
        ]
        for code, a, b in examples:
            with self.subTest(code=code):
                self.assertEqual(score(a, b, country=code), 100)
                self.assertTrue(parse(a, code).number)
                self.assertTrue(parse(a, code).postcode)

    def test_range_and_hyphenated_number(self):
        self.assertEqual(
            score("Hauptstr. 12, 10115 Berlin", "Hauptstr. 12-14, 10115 Berlin", country="DE"), 68
        )
        self.assertEqual(score("12-14 Elm St, Queens NY 11101", "12 Elm St, Queens NY 11101"), 8)

    def test_country_hints_and_conflict(self):
        self.assertEqual(parse("10 King St, Toronto ON M5V 3L9").country, "CA")
        self.assertEqual(parse("Hauptstraße 5, 10115 Berlin, Germany").number, "5")
        a = "15 King Street, London"
        self.assertLessEqual(score(a, a, left_country="GB", right_country="CA"), 2)
        with self.assertRaises(ValueError):
            parse(a, "ZZ")

    def test_bad_input(self):
        for text in ["", "PO Box 4, Miami FL 33101", "Unknown", "Main & Maple, Boston MA"]:
            self.assertEqual(compare(text, text).factors, {"unscorable": 0.0})

    def test_symmetry_and_bounds(self):
        for filename in ["challenge.csv", "schools.csv", "international.csv"]:
            for row in load(DATA / filename):
                forward = component(row)
                reverse = compare(row["right"], row["left"], country=row.get("country", ""))
                self.assertEqual(forward, reverse)
                self.assertTrue(0 <= forward.score <= 100)


class LinkTests(unittest.TestCase):
    def test_all_pairs_even_if_house_numbers_or_countries_differ(self):
        left = ROOT / "examples/left.csv"
        right = ROOT / "examples/right.csv"
        with TemporaryDirectory() as directory:
            target = Path(directory) / "out.csv"
            link_files(left, right, target)
            with target.open(newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 20)
            self.assertNotIn("decision", rows[0])
            scores = {(r["left_id"], r["right_id"]): float(r["score"]) for r in rows}
            self.assertEqual(scores["A1", "B1"], 100)
            self.assertEqual(scores["A1", "B2"], 32)
            self.assertEqual(scores["A2", "B3"], 8)
            self.assertEqual(scores["A3", "B4"], 82)
            self.assertEqual(scores["A4", "B5"], 100)
            with self.assertRaises(FileExistsError):
                link_files(left, right, target)

    def test_invalid_input(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "in.csv"
            target = Path(directory) / "out.csv"
            for data in ("id,address\nx,a\nx,b", "id,address\n,a", "wrong,columns\nx,a"):
                source.write_text(data, encoding="utf8")
                with self.assertRaises(ValueError):
                    link_files(source, source, target)
                self.assertFalse(target.exists())


class BenchmarkTests(unittest.TestCase):
    def test_auc_and_ties(self):
        self.assertEqual(auc([True, False], [1, 0]), 1)
        self.assertEqual(auc([True, False], [1, 1]), 0.5)
        self.assertEqual(auc([True, False], [0, 1]), 0)
        self.assertEqual(auc([True, False, True, False], [2, 1, 1, 0]), 0.875)
        rows = [{"left": "a", "label": x} for x in ["same", "different"]]
        self.assertEqual(paired(rows, [2, 2]), [0.5])

    def test_sample_integrity(self):
        sets = []
        for split in ["dev", "test"]:
            rows = load(DATA / "international.csv", split)
            self.assertEqual(len(rows), 1440)
            self.assertEqual(len({r["country"] for r in rows}), 12)
            self.assertEqual(set(Counter(r["country"] for r in rows).values()), {120})
            self.assertEqual(len(paired(rows, [0] * len(rows))), 720)
            self.assertTrue(
                all((r["left_id"] == r["right_id"]) == (r["label"] == "same") for r in rows)
            )
            sets.append({r["right_id"] for r in rows})
        self.assertTrue(sets[0].isdisjoint(sets[1]))


if __name__ == "__main__":
    unittest.main()
