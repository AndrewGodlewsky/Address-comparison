import csv
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from address_match import compare, confidence, score
from address_match.calibration import probability
from address_match.link import link_files
from benchmark import DATA, metrics
from benchmarks.build_calibration import features
from calibrate import fit_reference, sample, vector


class CalibrationTests(unittest.TestCase):
    def test_house_and_unit_evidence(self):
        address = "45 N Maple St Apt 4B, Boston MA 02108"
        same = "45 North Maple Street #4B, Boston MA 02108"
        changed_no = address.replace("45", "46")
        changed_unit = address.replace("4B", "4C")
        missing = address.replace(" Apt 4B", "")
        self.assertGreater(confidence(address, same), confidence(address, missing))
        self.assertGreater(confidence(address, missing), confidence(address, changed_unit))
        self.assertLess(confidence(address, changed_no), 10)
        self.assertEqual(score(address, changed_no), 8)
        self.assertEqual(confidence(address, same), compare(address, same).confidence)
        self.assertEqual(confidence(same, address), confidence(address, same))

    def test_prior_odds(self):
        result = compare("10 Pine Street, Boston MA 02108", "10 Pine St #3, Boston MA 02108")
        p = result.confidence / 100
        self.assertAlmostEqual(result.confidence_at(0.1) / 100, p / (p + 9 * (1 - p)), places=5)
        for prior in (0, -0.1, 1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                result.confidence_at(prior)

    def test_abstention(self):
        self.assertIsNone(confidence("", ""))
        self.assertIsNone(
            confidence(
                "10 Park St, London", "10 Park St, London", left_country="GB", right_country="CA"
            )
        )

    def test_french_comma(self):
        self.assertEqual(
            score(
                "5, rue Victor Hugo, 75001 Paris", "5 rue Victor Hugo, 75001 Paris", country="FR"
            ),
            100,
        )

    def test_batch(self):
        examples = DATA.parent / "examples"
        with TemporaryDirectory() as directory:
            output = Path(directory) / "batch.csv"
            link_files(examples / "left.csv", examples / "right.csv", output, prior=0.1)
            with output.open(newline="") as stream:
                pairs = {(r["left_id"], r["right_id"]): r for r in csv.DictReader(stream)}
            self.assertEqual(pairs["A1", "B3"]["confidence"], "")
            self.assertEqual(
                float(pairs["A1", "B2"]["confidence"]),
                confidence(
                    "45 North Maple Street Apt 4B, Boston, MA 02108",
                    "45 N Maple St #5B, Boston MA 02108",
                    prior=0.1,
                ),
            )
            self.assertEqual(len(pairs), 20)

    def test_no_test_data_in_fit(self):
        with self.assertRaises(ValueError):
            fit_reference([{"split": "test"}])

    def test_runtime_and_training_use_same_features(self):
        for a, b in [
            ("2 Main St", "3 Main St"),
            ("2 Main St #1", "2 Main St #2"),
            ("2 Main St", "2 Main St #1"),
        ]:
            left, right = (s + ", Boston MA 02108" for s in (a, b))
            row = features(left, right, "US")
            self.assertAlmostEqual(
                confidence(left, right) / 100, probability(vector(row)), places=5
            )

    def test_metric_calculation(self):
        area, brier, loss, ece = metrics([0, 1], [0.25, 0.75])
        self.assertEqual((area, brier, ece), (1, 0.0625, 0.25))
        self.assertAlmostEqual(loss, 0.28768207)

    def test_frozen_benchmark(self):
        for split in ("dev", "test"):
            rows = sample(split)
            self.assertEqual(Counter(r["label"] for r in rows), {"0": 2160, "1": 2160})
            self.assertEqual(
                {r["source"] for r in rows}, {"connecticut", "edmonton", "ademe", "international"}
            )
        test = [r for r in rows if r["parsed"] == "1"]
        truth = [int(r["label"]) for r in test]
        raw = metrics(truth, [float(r["components"]) for r in test])
        calibrated = metrics(truth, [probability(vector(r)) for r in test])
        self.assertEqual(len(test), 4226)
        self.assertLess(calibrated[1], raw[1])
        self.assertLess(calibrated[3], raw[3])
