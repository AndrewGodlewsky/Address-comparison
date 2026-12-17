"""Frozen reference calibration. No fitting, state changes or network access at inference."""

import json
from math import exp, log, log1p
from pathlib import Path

MODEL_PATH = Path(__file__).with_name("reference.json")
MODEL = json.loads(MODEL_PATH.read_text(encoding="utf8"))


def predictors(raw: float, number_conflict: bool, unit_conflict: bool, unit_missing: bool):
    """Beta calibration with explicit indicators for different types of disagreement."""
    x = max(0.01, min(0.99, raw))
    return (log(x), -log1p(-x), int(number_conflict), int(unit_conflict), int(unit_missing))


def validate_prior(prior: float):
    if not 0 < prior < 1:
        raise ValueError("prior must be strictly between 0 and 1")


def probability(values, prior=0.5, model=MODEL):
    """Estimate under prior shift only. Model fitting gives both classes equal total weight."""
    validate_prior(prior)
    z = model["intercept"] + sum(w * x for w, x in zip(model["weights"], values, strict=True))
    z += log(prior) - log1p(-prior)
    if z < 0:
        return exp(z) / (1 + exp(z))
    return 1 / (1 + exp(-z))
