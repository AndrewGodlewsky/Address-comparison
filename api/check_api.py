"""Run with uv run --locked --group api python -m unittest api.check_api."""

import json
import unittest
from pathlib import Path

import azure.functions as func

from address_match import compare
from api.function_app import app

PAIR = {
    "left": "45 N Maple St Apt 4B, Boston MA 02108",
    "right": "45 North Maple Street, Boston MA 02108",
    "country": "US",
}
(FUNCTION,) = app.get_functions()


class ApiTests(unittest.TestCase):
    def request(self, body, status=200, media="application/json; charset=utf-8"):
        req = func.HttpRequest(
            method="POST",
            url="https://example.org/api/v1/compare",
            headers={"Content-Type": media},
            body=body if isinstance(body, bytes) else json.dumps(body).encode(),
        )
        res = FUNCTION.get_user_function()(req)
        self.assertEqual(res.status_code, status)
        self.assertEqual(res.headers["Cache-Control"], "no-store")
        self.assertEqual(res.mimetype, "application/json")
        self.assertNotIn(PAIR["left"].encode(), res.get_body())
        data = json.loads(res.get_body())
        if status != 200:
            self.assertEqual(set(data), {"error"})
        return data

    def test_connector_matches_trigger(self):
        spec = json.loads(Path(__file__).with_name("openapi.json").read_text(encoding="utf8"))
        trigger = FUNCTION.get_trigger().get_dict_repr()
        self.assertEqual(trigger["authLevel"], func.AuthLevel.FUNCTION)
        self.assertEqual(trigger["methods"], [func.HttpMethod.POST])
        self.assertEqual(spec["basePath"], "/api")
        operation = spec["paths"]["/" + trigger["route"]]["post"]
        self.assertEqual(operation["security"], [{"functionKey": []}])
        self.assertEqual(spec["securityDefinitions"]["functionKey"]["name"], "x-functions-key")
        self.assertEqual(set(spec["definitions"]["Result"]["properties"]), set(self.request(PAIR)))

    def test_missing_unit(self):
        self.assertEqual(
            self.request(PAIR),
            {
                "score": 82.0,
                "confidence": 64.9572,
                "prior": 0.5,
                "street_similarity": 1.0,
                "factors": {"unit_missing": 0.82},
            },
        )

    def test_prior_and_number_conflict(self):
        pair = {**PAIR, "right": "46 N Maple St Apt 4B, Boston MA 02108"}
        data = self.request({**pair, "prior": 0.01})
        self.assertEqual(data["score"], 8)
        self.assertEqual(data["confidence"], compare(**pair).confidence_at(0.01))
        self.assertEqual(data["factors"], {"number_conflict": 0.08})

    def test_unicode(self):
        data = self.request(
            {
                "country": "fr",
                "left": "8 Av. de l'Opéra, 75001 Paris",
                "right": "8 Avenue de l'Opera, 75001 Paris",
            }
        )
        self.assertEqual(data["score"], 100)

    def test_mainland_china(self):
        body = {
            "country": "CN",
            "left": "北京市朝阳区建国路88号2号楼301室",
            "right": "Room 301, Building 2, 88 Jianguo Road, Chaoyang District, Beijing",
        }
        data = self.request(json.dumps(body, ensure_ascii=False).encode())
        self.assertGreater(data["confidence"], 90)
        self.assertEqual(data["confidence"], compare(**body).confidence)
        self.assertNotIn(body["left"], json.dumps(data, ensure_ascii=False))

    def test_no_estimate(self):
        data = self.request({**PAIR, "right": "PO Box 4, Miami FL 33101"})
        self.assertIsNone(data["confidence"])
        self.assertIsNone(data["street_similarity"])
        data = self.request(
            {
                "left": "15 King Street, London",
                "right": "15 King Street, London",
                "left_country": "GB",
                "right_country": "CA",
            }
        )
        self.assertIn("country_conflict", data["factors"])
        self.assertIsNone(data["confidence"])

    def test_bad_input(self):
        for value in [0, 1, True, None, -1, "0.5", float("nan"), float("inf")]:
            self.request({**PAIR, "prior": value}, 400)
        for body in [b"{", b"\xff", [], {}, {**PAIR, "extra": "unexpected"}]:
            self.request(body, 400)
        for key, value in [
            ("left", " "),
            ("right", None),
            ("left", "a" * 513),
            ("left", "\ud800"),
            ("country", 1),
            ("right_country", "XX"),
        ]:
            self.request({**PAIR, key: value}, 400)
        self.request(PAIR, 415, "text/plain")
        self.request(b" " * 16385, 413)
