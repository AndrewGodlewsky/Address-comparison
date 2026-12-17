import unittest

from address_match import compare, parse
from benchmarks.china import SCENARIOS, pairs, places, split_for

ZH = "北京市朝阳区建国路88号2号楼301室"
EN = "Room 301, Building 2, No. 88 Jianguo Road, Chaoyang District, Beijing"


class ChinaTests(unittest.TestCase):
    def pair(self, left, right):
        result = compare(left, right, country="CN")
        self.assertEqual(result, compare(right, left, country="CN"))
        return result

    def test_three_scenarios(self):
        traditional = "中國北京市，朝陽區建國路八十八號２棟３０１室"
        abbreviated = "Rm 301, Bldg 2, 88 Jian Guo Rd., Chaoyang, Beijing, China"
        for a, b in [(ZH, traditional), (EN, abbreviated), (ZH, EN), (traditional, abbreviated)]:
            with self.subTest(a=a, b=b):
                result = self.pair(a, b)
                self.assertEqual(result.factors, {"city_only": 0.95})
                self.assertGreater(result.confidence, 90)
        self.assertEqual(parse(abbreviated).country, "CN")
        self.assertEqual(parse(ZH, "China").unit, "301")

    def test_distinct_numeric_levels(self):
        for old, new, factor in [
            ("88", "89", "number_conflict"),
            ("2号楼", "3号楼", "building_conflict"),
            ("301", "302", "unit_conflict"),
            ("301室", "", "unit_missing"),
            ("朝阳区", "海淀区", "district_conflict"),
            ("北京市", "天津市", "city_difference"),
        ]:
            with self.subTest(factor=factor):
                changed = ZH.replace(old, new)
                for original in (ZH, EN):
                    result = self.pair(original, changed)
                    self.assertIn(factor, result.factors)
                    self.assertLess(result.confidence, self.pair(ZH, EN).confidence)
                    if factor == "number_conflict":
                        self.assertLessEqual(result.score, 8)
        zh = ZH.replace("301室", "1单元301室")
        en = EN.replace("Building", "Unit 1, Building")
        self.assertEqual(self.pair(zh, en).factors, {"city_only": 0.95})
        self.assertIn("entrance_conflict", self.pair(zh, en.replace("Unit 1", "Unit 2")).factors)

    def test_postcode_province_and_direction(self):
        zh = "广东省广州市越秀区中山路11号 510000"
        en = "11 Zhongshan Lu, Yuexiu District, Guangzhou, Guangdong 510000"
        self.assertEqual(self.pair(zh, en).score, 100)
        self.assertIn("postcode_conflict", self.pair(zh, en.replace("510000", "510001")).factors)
        sh = "上海市黄浦区南京东路18号"
        for street in (
            "East Nanjing Rd",
            "Nanjing East Road",
            "Nanjing Road East",
            "Nanjing Dong Lu",
        ):
            self.assertEqual(self.pair(sh, f"18 {street}, Huangpu District, Shanghai").score, 95)

    def test_homophones_and_unsupported_layouts(self):
        self.assertIn("street_spelling", self.pair(ZH, ZH.replace("建国", "建郭")).factors)
        for bad in ["", "北京市朝阳区", "北京市建国路", "Building 2, Beijing", "PO Box 1", "88号"]:
            self.assertIsNone(self.pair(bad, EN).confidence)


class ChinaSampleTests(unittest.TestCase):
    def test_same_site_deduplication_and_city_split(self):
        rows = [
            ["北京\nBeijing", "甲医院", "朝陽區建國路88號\n88 Jianguo Road, Chaoyang District"],
            ["北京\nBeijing", "甲医院", "北京市建國路88號\n88 Jianguo Road, Beijing"],
            ["北京\nBeijing", "乙医院", "朝陽區建國路89號\n89 Jianguo Road, Chaoyang District"],
            ["北京\nBeijing", "丙医院", "朝陽區建國路91號\n92 Jianguo Road, Chaoyang District"],
        ]
        records = list(places(rows))
        self.assertEqual(len(records), 2)
        split = split_for("北京")
        uk = {"甲医院": "No. 88 Jianguo Road, Beijing"}
        samples = pairs(records, split, uk)
        self.assertEqual(set(samples), set(SCENARIOS))
        self.assertFalse(pairs(records, "test" if split == "dev" else "dev", uk))
        for scenario, sample in samples.items():
            self.assertEqual(len(sample), 2 if scenario == "en-en UK" else 4)
            for row in sample:
                self.assertEqual(row["label"] == "same", row["left_id"] == row["right_id"])
