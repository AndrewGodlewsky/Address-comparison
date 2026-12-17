"""US statistical parser and country-specific rules for common postal layouts."""

import re
import unicodedata
from dataclasses import dataclass

import usaddress


def aliases(rows: str) -> dict[str, str]:
    return {word: group.split()[0] for group in rows.split(",") for word in group.split()}


# Common Publication 28 forms, applied only in the corresponding parser fields.
DIRECTIONS = aliases(
    "N NORTH,S SOUTH,E EAST,W WEST,NE NORTHEAST,NW NORTHWEST,SE SOUTHEAST,SW SOUTHWEST"
)
TYPES = aliases("""
    ALY ALLEY,AVE AV AVENUE AVEN,BLVD BOULEVARD,CIR CIRCLE,CT COURT,CTR CENTER,
    CV COVE,DR DRIVE,EXPY EXPRESSWAY,EXT EXTENSION,FWY FREEWAY,HWY HIGHWAY,
    HL HILL,JCT JUNCTION,LN LANE,LOOP,MT MOUNT,PKWY PARKWAY PKY,PL PLACE,
    PLZ PLAZA,PT POINT,RD ROAD,RDG RIDGE,RTE ROUTE,SQ SQUARE,ST STREET STR,
    TER TERRACE TERR,TPKE TURNPIKE,TRL TRAIL,WAY,XING CROSSING
""")
UNITS = aliases("UNIT APT APARTMENT SUITE STE,FL FLOOR,RM ROOM,BLDG BUILDING,DEPT DEPARTMENT")
STATES = aliases("""
    AL ALABAMA,AK ALASKA,AZ ARIZONA,AR ARKANSAS,CA CALIFORNIA,CO COLORADO,CT CONNECTICUT,
    DE DELAWARE,DC DISTRICTOFCOLUMBIA,FL FLORIDA,GA GEORGIA,HI HAWAII,ID IDAHO,IL ILLINOIS,
    IN INDIANA,IA IOWA,KS KANSAS,KY KENTUCKY,LA LOUISIANA,ME MAINE,MD MARYLAND,
    MA MASSACHUSETTS,MI MICHIGAN,MN MINNESOTA,MS MISSISSIPPI,MO MISSOURI,MT MONTANA,
    NE NEBRASKA,NV NEVADA,NH NEWHAMPSHIRE,NJ NEWJERSEY,NM NEWMEXICO,NY NEWYORK,
    NC NORTHCAROLINA,ND NORTHDAKOTA,OH OHIO,OK OKLAHOMA,OR OREGON,PA PENNSYLVANIA,
    RI RHODEISLAND,SC SOUTHCAROLINA,SD SOUTHDAKOTA,TN TENNESSEE,TX TEXAS,UT UTAH,
    VT VERMONT,VA VIRGINIA,WA WASHINGTON,WV WESTVIRGINIA,WI WISCONSIN,WY WYOMING
""")
ORDINALS = dict(
    zip(
        [
            "FIRST",
            "SECOND",
            "THIRD",
            "FOURTH",
            "FIFTH",
            "SIXTH",
            "SEVENTH",
            "EIGHTH",
            "NINTH",
            "TENTH",
        ],
        ["1ST", "2ND", "3RD", "4TH", "5TH", "6TH", "7TH", "8TH", "9TH", "10TH"],
        strict=True,
    )
)


COUNTRIES = {
    "US": ("USA", "UNITED STATES", "UNITED STATES OF AMERICA"),
    "GB": (
        "UK",
        "UNITED KINGDOM",
        "GREAT BRITAIN",
        "ENGLAND",
        "SCOTLAND",
        "WALES",
        "NORTHERN IRELAND",
    ),
    "CA": ("CANADA",),
    "CN": (
        "CHINA",
        "PRC",
        "PR CHINA",
        "PEOPLES REPUBLIC OF CHINA",
        "中国",
        "中國",
        "中华人民共和国",
    ),
    "AU": ("AUSTRALIA",),
    "NZ": ("NEW ZEALAND",),
    "DE": ("GERMANY", "DEUTSCHLAND"),
    "CH": ("SWITZERLAND", "SCHWEIZ", "SUISSE", "SVIZZERA"),
    "FR": ("FRANCE",),
    "NL": ("NETHERLANDS", "NEDERLAND", "THE NETHERLANDS"),
    "ES": ("SPAIN", "ESPAÑA"),
    "IT": ("ITALY", "ITALIA"),
    "BR": ("BRAZIL", "BRASIL"),
}
CODES = {value: code for code, names in COUNTRIES.items() for value in (code, *names)}
POSTCODES = {
    "GB": r"[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}",
    "CA": r"[A-Z]\d[A-Z]\s*\d[A-Z]\d",
    "NL": r"\d{4}\s*[A-Z]{2}",
    "BR": r"\d{5}[- ]?\d{3}",
    "FR": r"\d{2}\s?\d{3}",
    "AU": r"\d{4}",
    "NZ": r"\d{4}",
    "CH": r"\d{4}",
}
REGIONS = {
    "CA": ["AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"],
    "AU": ["ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA"],
    "BR": [
        "AC",
        "AL",
        "AP",
        "AM",
        "BA",
        "CE",
        "DF",
        "ES",
        "GO",
        "MA",
        "MT",
        "MS",
        "MG",
        "PA",
        "PB",
        "PR",
        "PE",
        "PI",
        "RJ",
        "RN",
        "RS",
        "RO",
        "RR",
        "SC",
        "SP",
        "SE",
        "TO",
    ],
}
NUMBER = r"\d+[A-Z]?(?:[-/]\d+[A-Z]?)*(?:\s+(?:BIS|TER))?"
UNIT_RE = re.compile(
    r"(?:^|[,\s])(?:(APT|APARTMENT|UNIT|FLAT|STE|SUITE|APP|APPARTEMENT|WOHNUNG|APTO|INT|FLOOR|ROOM)\.?\s*#?\s+|#\s*)([\w-]+)\b"
)


@dataclass(frozen=True)
class Address:
    number: str
    street: str
    country: str
    postcode: str = ""
    city: str = ""
    state: str = ""
    pre_direction: str = ""
    post_direction: str = ""
    pre_type: str = ""
    suffix: str = ""
    building: str = ""
    unit_type: str = ""
    unit: str = ""
    district: str = ""
    entrance: str = ""


def clean(value: str) -> str:
    return " ".join(value.upper().replace(".", "").replace("'", "").replace("’", "").split())


def canonical_country(country: str) -> str:
    if not country.strip():
        return ""
    code = CODES.get(clean(country))
    if not code:
        raise ValueError(
            f"Unsupported country {country!r}. Supported codes: {', '.join(COUNTRIES)}"
        )
    return code


def parse(text: str, country: str = "") -> Address | None:
    """An explicit country hint or a final comma-separated country name selects a layout."""
    country = canonical_country(country)
    text = re.sub(r"[\r\n]+", ", ", text.strip()).strip(", ")
    head, sep, tail = text.rpartition(",")
    token = clean(tail)
    if (
        sep
        and token in CODES
        and (
            token not in ("CA", "DE")
            or token == country
            or (not country and "," in head and re.search(r"\d", head.split(",")[-1]))
        )
    ):
        country = CODES[token]
        text = head
    if country == "CN":
        from .china import parse_china

        return parse_china(text)
    if not country:
        for code in ("CA", "GB", "NL"):
            if re.search(r"\b" + POSTCODES[code] + r"$", text.upper()):
                country = code
                break
    if country in ("", "US"):
        return parse_us(text)
    return parse_international(clean(text), country)


def parse_international(text: str, country: str) -> Address | None:
    if not text or re.match(r"^(PO BOX|POSTFACH|BP)\b", text):
        return None
    text = re.sub(r"(?<=\d)\s*[-–—]+\s*(?=\d)", "-", text)
    if country == "FR":
        text = re.sub(rf"^({NUMBER}),\s*", r"\1 ", text)
    if country == "NL":
        text = re.sub(r"(?<=\d)-([A-Z])\b", r"\1", text)
    unit = unit_type = ""
    match = UNIT_RE.search(text)
    if match:
        unit = match[2]
        unit_type = match[1] if match[1] in ("ROOM", "FLOOR") else "UNIT"
        text = (text[: match.start()] + " " + text[match.end() :]).strip(" ,")
    parts = [x.strip() for x in text.split(",") if x.strip()]
    if not parts:
        return None
    street = parts.pop(0)
    if not parts:
        # Preserve postal evidence even if the city is on the street line.
        postal = re.search(r"\s+(" + POSTCODES.get(country, r"\d{5}") + r")$", street)
        if postal:
            parts.append(postal[1])
            street = street[: postal.start()]
    number = ""
    # Some layouts separate the number with a comma, e.g. Rua X, 15.
    if (
        parts
        and re.fullmatch(NUMBER, parts[0])
        and country in ("IT", "BR", "ES", "DE", "CH", "NL")
        and not re.search(r"\s" + NUMBER + r"$", street)
    ):
        number = parts.pop(0)
    if not number:
        first = re.match(rf"^({NUMBER})\s+(.+)$", street)
        last = re.fullmatch(rf"(.+?)\s+({NUMBER})", street)
        if last and (not first or country in ("DE", "CH", "NL", "ES", "IT", "BR")):
            street, number = last.groups()
        elif first:
            number, street = first.groups()
    if country in ("AU", "NZ") and "/" in number and not unit:
        unit, number = number.split("/", 1)
        unit_type = "UNIT"
    if country == "CA" and "-" in number and not unit:
        unit, number = number.split("-", 1)
        unit_type = "UNIT"
    locality = " ".join(parts)
    post = ""
    pattern = r"\b(?:" + POSTCODES.get(country, r"\d{5}") + r")\b"
    match = re.search(pattern, locality)
    if match:
        post = re.sub(r"[\s-]", "", match[0])
        locality = locality[: match.start()] + " " + locality[match.end() :]
    city = locality.strip(" -")
    state = ""
    if city and city.split()[-1] in REGIONS.get(country, ()):
        state = city.split()[-1]
        city = city[: -len(state)].strip(" -")
    if not street or not any(c.isalpha() for c in street):
        return None
    pre = postdir = suffix = ""
    if country in ("GB", "AU", "NZ", "CA"):
        words = street.split()
        if len(words) > 1 and words[-1] in DIRECTIONS:
            postdir = DIRECTIONS[words.pop()]
        if len(words) > 1 and words[-1] in TYPES:
            suffix = TYPES[words.pop()]
        if len(words) > 1 and words[0] in DIRECTIONS:
            pre = DIRECTIONS[words.pop(0)]
        street = " ".join(words)
    if country in ("DE", "CH"):
        street = re.sub(r"\s*STR(?:ASSE)?$", "STRASSE", street)
    if country in ("FR", "BR", "ES", "CH"):
        avenue = "AVENIDA" if country in ("BR", "ES") else "AVENUE"
        street = re.sub(r"^(AV|AVDA) ", avenue + " ", street)
        street = re.sub(r"^BD ", "BOULEVARD ", street)
        if country == "BR":
            street = re.sub(r"^R ", "RUA ", street)
    return Address(
        number,
        street,
        country,
        post,
        city,
        state,
        pre,
        postdir,
        suffix=suffix,
        unit_type=unit_type,
        unit=unit,
    )


def parse_us(text: str) -> Address | None:
    text = re.sub(r"(?<=\d)(?=[¼½¾])", " ", text)
    text = unicodedata.normalize("NFKC", text).replace("⁄", "/")
    try:
        raw, kind = usaddress.tag(" ".join(text.split()))
    except usaddress.RepeatedLabelError:
        return None
    if kind not in ("Street Address", "Ambiguous") or any(key.startswith("USPSBox") for key in raw):
        return None
    fields = {k: clean(v) for k, v in raw.items()}

    def get(key: str) -> str:
        return fields.get(key, "")

    if get("CountryName") not in ("", "US", "USA", "UNITED STATES", "UNITED STATES OF AMERICA"):
        return None
    if get("NotAddress") or get("IntersectionSeparator"):
        return None
    number = get("AddressNumberPrefix") + get("AddressNumber")
    number_suffix = get("AddressNumberSuffix")
    number += (" " if "/" in number_suffix else "") + number_suffix
    name = get("StreetName")
    if not name or (number and not re.search(r"\d", number)):
        return None
    if not number and not (get("StreetNamePostType") and (get("ZipCode") or get("PlaceName"))):
        return None
    state = get("StateName").replace(" ", "")
    zipcode = get("ZipCode")
    if (state and state not in STATES) or (
        zipcode and not re.fullmatch(r"\d{5}(?:-?\d{4})?", zipcode)
    ):
        return None
    unit = get("OccupancyIdentifier").lstrip("# ")
    unit_type = get("OccupancyType")
    if (unit_type or get("OccupancyIdentifier")) and not unit:
        return None
    building_type = get("SubaddressType")
    building = " ".join(
        filter(
            None,
            (
                get("BuildingName"),
                UNITS.get(building_type, building_type),
                get("SubaddressIdentifier"),
            ),
        )
    )
    pre_type = " ".join(TYPES.get(word, word) for word in get("StreetNamePreType").split())
    pre = get("StreetNamePreDirectional")
    post = get("StreetNamePostDirectional")
    suffix = get("StreetNamePostType")
    return Address(
        number=number,
        street=(get("StreetNamePreModifier") + " " + ORDINALS.get(name, name)).strip(),
        pre_direction=DIRECTIONS.get(pre, pre),
        post_direction=DIRECTIONS.get(post, post),
        pre_type=pre_type,
        suffix=TYPES.get(suffix, suffix),
        building=building,
        unit_type=UNITS.get(unit_type, unit_type or "UNIT") if unit else "",
        unit=unit,
        city=get("PlaceName"),
        state=STATES.get(state, ""),
        postcode=zipcode[:5],
        country="US",
    )
