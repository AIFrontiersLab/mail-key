"""Strict JSON parsing and validation at the inbox boundary."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Invalid(ValueError):
    pass


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise Invalid("repeated JSON key")
        obj[key] = value
    return obj


def read_object(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"),
                          object_pairs_hook=unique_object)
    except Invalid:
        raise
    except (RecursionError, ValueError) as exc:
        raise Invalid("expected valid UTF-8 JSON") from exc
    if not isinstance(data, dict):
        raise Invalid("expected a JSON object")
    return data


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value):
        raise Invalid("invalid or missing request_id")
    return value


def task_text(value):
    if (not isinstance(value, str) or not value.strip() or len(value) > 500
            or not value.isprintable()):
        raise Invalid("task must contain 1-500 printable characters with nonblank text")
    return value


def archive():
    policy = read_object(ROOT / "policy.json")
    prior = read_object(ROOT / "fixtures/prior.json")
    if (policy.get("guard") != "duplicate" or policy.get("field") != "new_request"
            or policy.get("known_requests") != list(prior)):
        raise Invalid("archive does not match duplicate policy")
    for key, receipt in prior.items():
        identifier(key)
        if not isinstance(receipt, str) or not re.fullmatch(r"archive-[0-9]+", receipt):
            raise Invalid("invalid archive receipt")
    return prior
