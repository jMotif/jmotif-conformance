"""Every case in cases/ is valid against schema/case.schema.json and the harness checks."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from case_lib import case_errors  # noqa: E402
from verify_output import CHECK_KEYS, CONSENSUS_KEYS, MODIFIER_KEYS  # noqa: E402

SCHEMA = json.loads((ROOT / "schema" / "case.schema.json").read_text(encoding="utf-8"))
CASES = sorted(p for p in (ROOT / "cases").glob("*.json") if not p.name.startswith("bench_"))


def test_schema_is_valid():
    Draft202012Validator.check_schema(SCHEMA)


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_case_matches_schema(path):
    case = json.loads(path.read_text(encoding="utf-8"))
    errors = [e.message for e in Draft202012Validator(SCHEMA).iter_errors(case)]
    assert errors == []
    assert case_errors(case) == []
    assert case["id"] == path.stem


def test_schema_expect_keys_match_verify():
    """The schema and verify() must know the same expect keys."""
    keys = set()
    for name, sub in SCHEMA["$defs"].items():
        if name.startswith("expect_"):
            keys |= set(sub["properties"])
    assert keys == CHECK_KEYS | CONSENSUS_KEYS | MODIFIER_KEYS


def _validate(case: dict) -> list[str]:
    return [e.message for e in Draft202012Validator(SCHEMA).iter_errors(case)]


def _good_case() -> dict:
    return json.loads((ROOT / "cases" / "rra_ecg_top_region.json").read_text(encoding="utf-8"))


def test_schema_rejects_misspelled_expect_key():
    case = _good_case()
    case["expect"]["rra_ground_truht"] = case["expect"].pop("rra_ground_truth")
    assert _validate(case)


def test_schema_rejects_misspelled_param():
    case = _good_case()
    case["params"]["sead"] = case["params"].pop("seed")
    assert _validate(case)


def test_schema_rejects_malformed_top_discord():
    case = _good_case()
    for good in ({"start": 431, "end": 532}, {"start": 0, "end": 1}):
        case["expect"]["top_discord"] = good
        assert _validate(case) == [], good
    for bad in ({"start": 431}, {"end": 532}, {"start": 431, "end": 532, "rule_id": 0},
                {"start": -1, "end": 532}, {"start": 431, "end": 0}, {"start": 431.5, "end": 532},
                {"start": 431, "end": 532.5}, [431, 532], {"start": "431", "end": 532},
                {"start": 431, "end": True}, {"start": 431, "end": "532"}):
        case["expect"]["top_discord"] = bad
        assert _validate(case), bad


def test_schema_rejects_top_discord_outside_rra():
    path = ROOT / "cases" / "discord_bruteforce_rw300_seed30.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    assert _validate(case) == []
    case["expect"]["top_discord"] = {"start": 268, "end": 300}
    assert _validate(case)


def test_schema_rejects_bad_aligned():
    for aligned in ([], ["pyhton"], ["java", "java"]):
        case = _good_case()
        case["aligned"] = aligned
        assert _validate(case), aligned


def test_schema_rejects_xfail_without_findings():
    case = _good_case()
    case["xfail"] = {"reason": "known divergence"}
    assert _validate(case)
