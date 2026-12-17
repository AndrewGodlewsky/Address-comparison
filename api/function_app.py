"""Azure Functions v2 HTTP entry point for a single candidate pair."""

import json

import azure.functions as func

from address_match import compare
from address_match.normalize import COUNTRIES

app = func.FunctionApp()
COUNTRY_FIELDS = {"country", "left_country", "right_country"}
FIELDS = COUNTRY_FIELDS | {"left", "right", "prior"}


def response(data, status=200):
    return func.HttpResponse(
        json.dumps(data),
        status_code=status,
        mimetype="application/json",
        headers={"Cache-Control": "no-store"},
    )


@app.function_name(name="CompareAddresses")
@app.route(route="v1/compare", methods=["POST"], auth_level=func.AuthLevel.FUNCTION)
def compare_addresses(req: func.HttpRequest) -> func.HttpResponse:
    media_type = req.headers.get("Content-Type", "").split(";")[0].strip().lower()
    if media_type != "application/json":
        return response({"error": "Use Content-Type application/json."}, 415)
    body = req.get_body()
    if len(body) > 16384:
        return response({"error": "Request exceeds 16 KiB."}, 413)
    try:
        data = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        return response({"error": "Expected valid UTF-8 JSON."}, 400)
    if not isinstance(data, dict) or data.keys() - FIELDS:
        return response({"error": "Expected an object with supported fields only."}, 400)
    for key in ("left", "right"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > 512:
            return response({"error": f"{key} must be a nonblank string of 1-512 characters."}, 400)
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            return response({"error": "Invalid Unicode in address."}, 400)
    for key in COUNTRY_FIELDS.intersection(data):
        value = data[key]
        if not isinstance(value, str) or value.upper() not in COUNTRIES:
            return response({"error": "Expected a supported two-letter country code."}, 400)
        data[key] = value.upper()
    prior = data.pop("prior", 0.5)
    if not isinstance(prior, (float, int)) or not 0 < prior < 1:
        return response({"error": "prior must be a number strictly between 0 and 1."}, 400)

    result = compare(**data)
    return response(
        {
            "score": result.score,
            "confidence": result.confidence_at(prior),
            "prior": prior,
            "street_similarity": result.street_similarity,
            "factors": result.factors,
        }
    )
