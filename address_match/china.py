"""Numbered mainland streets in Chinese and comma-delimited English or pinyin."""

import re
import unicodedata
from dataclasses import replace

from opencc import OpenCC
from pypinyin import lazy_pinyin

from .normalize import Address

SIMPLIFY = OpenCC("t2s")
HAN = re.compile(r"[\u3400-\u9fff]")
DIRECTIONS = {"EAST": "DONG", "WEST": "XI", "SOUTH": "NAN", "NORTH": "BEI", "MIDDLE": "ZHONG"}
TYPES = {
    "路": ("ROAD", "RD", "LU"),
    "街": ("STREET", "ST", "JIE"),
    "大街": ("DAJIE",),
    "大道": ("AVENUE", "AVE", "DADAO"),
    "巷": ("LANE", "XIANG"),
    "胡同": ("HUTONG",),
}
PROVINCES = {
    "ANHUI",
    "FUJIAN",
    "GANSU",
    "GUANGDONG",
    "GUIZHOU",
    "HAINAN",
    "HEBEI",
    "HEILONGJIANG",
    "HENAN",
    "HUBEI",
    "HUNAN",
    "JIANGSU",
    "JIANGXI",
    "JILIN",
    "LIAONING",
    "QINGHAI",
    "SHAANXI",
    "SHANDONG",
    "SHANXI",
    "SICHUAN",
    "YUNNAN",
    "ZHEJIANG",
    "GUANGXI",
    "INNERMONGOLIA",
    "NINGXIA",
    "TIBET",
    "XINJIANG",
}
IDENTIFIER = r"[A-Z]?\d+[A-Z]?(?:-\d+[A-Z]?)?"
DIGITS = str.maketrans("零〇一二三四五六七八九两", "001234567892")


def compact(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.upper()) if c.isalnum())


def romanize(value):
    # Place-name pronunciations that can differ from standalone characters.
    if value == "朝阳":
        return "CHAOYANG"
    if value == "陕西":
        return "SHAANXI"
    if value == "乌鲁木齐":
        return "URUMQI"
    if value == "呼和浩特":
        return "HOHHOT"
    if value == "拉萨":
        return "LHASA"
    if value.startswith("长") and not value.startswith("长子"):
        return "CHANG" + compact("".join(lazy_pinyin(value[1:])))
    return compact("".join(lazy_pinyin(value)))


def comparable(a, b):
    """Keep Han spelling when possible, so homophones stay distinct."""
    left, right = {}, {}
    for key in ("street", "city", "state", "district"):
        x, y = getattr(a, key), getattr(b, key)
        if x and y and bool(HAN.search(x)) != bool(HAN.search(y)):
            left[key], right[key] = romanize(x), romanize(y)
    return replace(a, **left), replace(b, **right)


def numeral(match):
    value = match[0].translate(DIGITS)
    if "十" in value:
        tens, ones = value.split("十")
        return (tens or "1") + (ones or "0")
    return value


def chinese(text, post):
    text = re.sub(r"[\s,]+", "", SIMPLIFY.convert(text))
    text = re.sub(r"^(?:中华人民共和国|中国)", "", text)
    text = re.sub(
        r"(?:[一二三四五六七八九]?十[一二三四五六七八九]?|[零〇一二三四五六七八九两]+)"
        r"(?=号|栋|幢|单元|室|座)",
        numeral,
        text,
    )
    # Keep each level separate. A different entrance can contain the same room number.
    match = re.fullmatch(
        rf"(?P<place>.+?)(?P<number>{IDENTIFIER})号(?:院)?"
        rf"(?:(?P<building>{IDENTIFIER}|[A-Z])(?:号楼|栋|幢|座|楼))?"
        rf"(?:(?P<entrance>{IDENTIFIER})单元)?(?:(?P<room>{IDENTIFIER})室)?",
        text,
    )
    if not match:
        return None
    place = match["place"]
    state = city = district = ""
    if (found := re.match(r"^(.{2,8}?)省", place)) or (
        found := re.match(r"^(广西|宁夏|新疆|内蒙古|西藏)(?:壮族|回族|维吾尔)?自治区", place)
    ):
        state, place = found[1], place[found.end() :]
    if (found := re.match(r"^(.{2,10}?)市", place)) or (
        found := re.match(r"^(北京|上海|天津|重庆)(?=.{1,8}区)", place)
    ):
        city, place = found[1], place[found.end() :]
    if found := re.match(r"^(.{1,10}?)(?:新区|区|县)(?=.+)", place):
        district, place = found[1], place[found.end() :]
    place = re.sub(r"(路|街|大道)([东南西北中])段?$", r"\2\1", place)
    suffix = ""
    for kind in sorted(TYPES, key=len, reverse=True):
        if place.endswith(kind) and len(place) > len(kind):
            place, suffix = place[: -len(kind)], kind
            break
    if not HAN.search(place) or "号" in place or place.endswith(("楼", "栋", "单元")):
        return None
    return Address(
        match["number"],
        place,
        "CN",
        post,
        city,
        state,
        suffix=suffix,
        district=district,
        building=match["building"] or "",
        entrance=match["entrance"] or "",
        unit=match["room"] or "",
        unit_type="ROOM" if match["room"] else "",
    )


def road_parts(road):
    road = re.sub(r"\b(DONG|XI|NAN|BEI|ZHONG)(LU|JIE)$", r"\1 \2", road)
    words = road.split()
    direction = ""
    if len(words) > 2:
        for i in (-1, -2, 0):
            if words[i] in DIRECTIONS:
                direction = DIRECTIONS[words.pop(i)]
                break
    for kind, aliases in TYPES.items():
        if len(words) > 1 and words[-1] in aliases:
            return compact("".join(words[:-1])) + direction, kind
    return compact("".join(words)) + direction, ""


def english(text, post):
    text = re.sub(r"[.'’]", "", text)
    if re.match(r"^P\s*O\s*BOX\b", text):
        return None
    parts = [p.strip() for p in text.split(",") if p.strip()]
    ids = {}
    while parts:
        match = re.fullmatch(
            rf"(ROOM|RM|APT|APARTMENT|SUITE|BUILDING|BLDG|BLOCK|UNIT)\s*#?({IDENTIFIER}|[A-Z])",
            parts[0],
        )
        if not match:
            break
        if match[1] in ("BUILDING", "BLDG", "BLOCK"):
            field = "building"
        elif match[1] == "UNIT" and "unit" in ids:
            field = "entrance"
        else:
            field = "unit"
        if field in ids:
            return None
        ids[field] = match[2]
        parts.pop(0)
    if not parts:
        return None
    street = parts.pop(0)
    if parts and re.fullmatch(rf"(?:NO\s*)?{IDENTIFIER}", street):
        street += " " + parts.pop(0)
    first = re.fullmatch(rf"(?:NO\s*|#)?({IDENTIFIER})\s+(.+)", street)
    last = re.fullmatch(rf"(.+?)\s+(?:NO\s*)?({IDENTIFIER})", street)
    if first:
        number, road = first.groups()
    elif last:
        road, number = last.groups()
    else:
        return None
    street, suffix = road_parts(road)
    if not re.search("[A-Z]", street):
        return None
    state = district = city = ""
    if parts:
        province = compact(re.sub(r"\s+(?:PROVINCE|AUTONOMOUS REGION)$", "", parts[-1]))
        if province in PROVINCES:
            state = province
            parts.pop()
    if parts and not re.search(r"\b(?:DISTRICT|DIST|COUNTY|NEW AREA|QU)$", parts[-1]):
        city = compact(re.sub(r"\s+(?:CITY|SHI)$", "", parts.pop()))
    if parts:
        district = compact(re.sub(r"\s+(?:DISTRICT|DIST|COUNTY|NEW AREA|QU)$", "", parts.pop()))
    if parts:
        return None
    return Address(
        number,
        street,
        "CN",
        post,
        city,
        state,
        suffix=suffix,
        district=district,
        unit_type="ROOM" if "unit" in ids else "",
        **ids,
    )


def parse_china(text):
    text = unicodedata.normalize("NFKC", text).upper().strip(" ,")
    text = re.sub(r"(?:^|\s)(?:P\.?R\.?\s*)?CHINA$", "", text).strip(" ,")
    code = re.search(r"(?<!\d)\d{6}(?!\d|号|號|室)", text)
    post = ""
    if code:
        post = code[0]
        text = (text[: code.start()] + " " + text[code.end() :]).strip(" ,")
    return chinese(text, post) if HAN.search(text) else english(text, post)
