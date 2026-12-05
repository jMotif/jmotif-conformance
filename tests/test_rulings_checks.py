"""Unit tests for the checks added for the 2026-12-05 rulings: NaN imputation compared bit
for bit, the discord tolerance (no discord, RRA discord count and region) and a threshold of
+Infinity."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from case_lib import case_errors, load_case  # noqa: E402
from run_all import java_args, run_cases  # noqa: E402
from verify_output import double_bits, verify, verify_consensus  # noqa: E402

SCHEMA = json.loads((ROOT / "schema" / "case.schema.json").read_text(encoding="utf-8"))
ALL = ["java", "r", "python"]


def _schema_errors(case: dict) -> list[str]:
    return [e.message for e in Draft202012Validator(SCHEMA).iter_errors(case)]


# --- interpolate_nan ----------------------------------------------------------------


def _impute_case(**fields) -> dict:
    case = {
        "id": "c",
        "operation": "interpolate_nan",
        "values": ["16.64", "NaN", "NaN", "-1.04"],
        "params": {},
        "expect": {
            "interpolated": ["16.64", "10.746666666666666", "4.8533333333333335", "-1.04"],
            "interpolated_bits_agree": True,
        },
        "aligned": list(ALL),
    }
    case.update(fields)
    return case


def _bits(*values: float) -> list[str]:
    return [double_bits(v) for v in values]


GOOD = {
    "input_bits": _bits(16.64, float("nan"), float("nan"), -1.04),
    "values_bits": _bits(16.64, 10.746666666666666, 4.8533333333333335, -1.04),
}


def test_exact_bits_pass():
    assert verify(GOOD, _impute_case(), impl="python") == []


def test_one_ulp_off_fails():
    """The mutant: another evaluation order, such as x0 * (1 - t) + x1 * t."""
    off = 10.746666666666668  # the next double up
    assert double_bits(off) != double_bits(10.746666666666666)
    out = dict(GOOD, values_bits=_bits(16.64, off, 4.8533333333333335, -1.04))
    errors = verify(out, _impute_case(), impl="java")
    assert len(errors) == 1 and errors[0].startswith("value[1] 10.746666666666668")


def test_nan_left_in_place_fails():
    out = dict(GOOD, values_bits=_bits(16.64, float("nan"), 4.8533333333333335, -1.04))
    assert verify(out, _impute_case(), impl="r")


INF_CASE = {
    "values": ["Infinity", "NaN", "3.0"],
    "expect": {"interpolated": ["Infinity", "NaN", "3.0"]},
}


def test_expected_nan_accepts_either_sign():
    case = _impute_case(**INF_CASE)
    for nan_bits in ("fff8000000000000", "7ff8000000000000"):
        out = {
            "input_bits": _bits(float("inf"), float("nan"), 3.0),
            "values_bits": [double_bits(float("inf")), nan_bits, double_bits(3.0)],
        }
        assert verify(out, case, impl="python") == []


def test_expected_nan_rejects_a_number():
    case = _impute_case(**INF_CASE)
    out = {
        "input_bits": _bits(float("inf"), float("nan"), 3.0),
        "values_bits": _bits(float("inf"), 3.0, 3.0),
    }
    assert verify(out, case, impl="python")


def test_a_misread_input_fails():
    """A driver whose parser rounds 16.64 differently must not pass."""
    out = dict(GOOD, input_bits=_bits(16.640000000000004, float("nan"), float("nan"), -1.04))
    errors = verify(out, _impute_case(), impl="r")
    assert errors and errors[0].startswith("driver read the input as")


@pytest.mark.parametrize(
    "bits", ["3ff", "0x3ff0000000000000", "3ff00000000000000", 1.0, None, "3FF0000000000000"]
)
def test_malformed_bits_fail_without_raising(bits):
    out = dict(GOOD, values_bits=[bits, *GOOD["values_bits"][1:]])
    errors = verify(out, _impute_case(), impl="java")
    assert errors and errors[0].startswith("not a 16-digit hex bit pattern")


def test_a_wrong_length_fails():
    out = dict(GOOD, values_bits=GOOD["values_bits"][:3])
    assert verify(out, _impute_case(), impl="java") == ["3 imputed values != 4"]


def test_bits_consensus_catches_a_nan_sign_difference():
    case = _impute_case()
    a = {"values_bits": ["7ff0000000000000", "fff8000000000000"]}
    b = {"values_bits": ["7ff0000000000000", "7ff8000000000000"]}
    assert verify_consensus({"java": a, "r": a, "python": a}, case, ALL) == []
    errors = verify_consensus({"java": a, "r": a, "python": b}, case, ALL)
    assert len(errors) == 2 and "1: 0xfff8000000000000 vs 0x7ff8000000000000" in errors[0]


def test_java_args_for_interpolate_nan(monkeypatch):
    monkeypatch.setenv("JMOTIF_JAVA_CLASSPATH", "cp")
    args = java_args(_impute_case(), ROOT)
    assert args[-2:] == ["--values", "16.64,NaN,NaN,-1.04"]
    assert "interpolate_nan" in args


def test_schema_accepts_impute_cases_and_rejects_bad_values():
    assert _schema_errors(_impute_case()) == []
    assert _schema_errors(_impute_case(values=["nan"]))
    assert _schema_errors(_impute_case(values=[1.5]))
    assert _schema_errors(_impute_case(expect={"interpolated": ["1"], "sax_window_count": 1}))
    raises = _impute_case(values=["NaN"], expect={"raises": {"message_contains": "NaN"}})
    assert _schema_errors(raises) == [] and case_errors(raises) == []


# --- discord tolerance ----------------------------------------------------------------


def test_no_discord_expected_and_none_found_passes():
    case = {"operation": "discord_bruteforce", "expect": {"discords": []}}
    assert verify({"discords": []}, case) == []
    assert verify({"discords": [{"position": 0, "nn_distance": 3.2e-14}]}, case) == [
        "discord count 1 != 0"
    ]


def _rra_case(**expect) -> dict:
    return {"operation": "rra_discord", "params": {"window": 50}, "expect": expect}


def test_rra_discord_count():
    case = _rra_case(rra_discord_count=1)
    one = {"rra_discords": [{"start": 272, "end": 323}]}
    three = {
        "rra_discords": [
            {"start": 302, "end": 353},
            {"start": 526, "end": 580},
            {"start": 457, "end": 508},
        ]
    }
    assert verify(one, case) == []
    assert verify(three, case) == ["3 RRA discords != 1 ([302, 353), [526, 580), [457, 508))"]
    assert verify({}, case) == ["missing rra_discords in output"]
    assert verify({"rra_discords": []}, _rra_case(rra_discord_count=0)) == []


def test_rra_discords_in_region():
    case = _rra_case(rra_discords_in_region={"start": 300, "end": 311})
    assert verify({"rra_discords": [{"start": 272, "end": 323}]}, case) == []
    # Half-open spans: [250, 300) ends where the region starts, so it misses it.
    spans = [{"start": 302, "end": 353}, {"start": 250, "end": 300}]
    errors = verify({"rra_discords": spans}, case)
    assert errors == ["RRA discord [250, 300) misses the region [300, 311)"]


def test_rra_discords_in_region_needs_a_discord():
    case = _rra_case(rra_discords_in_region={"start": 300, "end": 311})
    assert verify({"rra_discords": []}, case) == [
        "no RRA discord to check against the region [300, 311)"
    ]


def test_rra_without_discords_fails_the_region_checks():
    """A driver reports no top_discord when RRA finds none; the region checks then fail."""
    case = _rra_case(rra_overlaps_hotsax_window=True)
    assert verify({"rra_discords": [], "hotsax_top_position": 430}, case)


# --- threshold +Infinity --------------------------------------------------------------


def _sax_case(threshold, expect) -> dict:
    return {
        "id": "c",
        "series": "datasets/flat_window_18.csv",
        "operation": "sax_via_window",
        "params": {
            "window": 6,
            "paa": 3,
            "alphabet": 4,
            "threshold": threshold,
            "nr_strategy": "NONE",
        },
        "expect": expect,
        "aligned": list(ALL),
    }


@pytest.mark.parametrize("threshold", ["Infinity", "NaN"])
def test_schema_allows_infinity_and_nan_only_where_the_call_must_raise(threshold):
    raises = {"raises": {"message_contains": "finite and > 0"}}
    assert _schema_errors(_sax_case(threshold, raises)) == []
    assert _schema_errors(_sax_case(threshold, {"sax_window_count": 13}))


@pytest.mark.parametrize("threshold", ["inf", "nan", "-Infinity"])
def test_schema_rejects_other_threshold_strings(threshold):
    assert _schema_errors(_sax_case(threshold, {"raises": {"message_contains": "x"}}))


def test_schema_allows_raises_in_discord_cases():
    hotsax = {"paa": 5, "alphabet": 4, "nr_strategy": "NONE"}
    for op, extra in (("discord_bruteforce", {}), ("discord_hotsax", hotsax)):
        case = {
            "id": "c",
            "series": "datasets/sine_600_p50_bump.csv",
            "operation": op,
            "params": {"window": 50, "num_discords": 3, "threshold": "NaN", **extra},
            "expect": {"raises": {"message_contains": "finite and > 0"}},
            "aligned": list(ALL),
        }
        assert _schema_errors(case) == [], op
        case["params"]["threshold"] = 0.01
        case["expect"] = {"discords": []}
        assert _schema_errors(case) == [], op


def test_java_gets_infinity_as_parsed_by_double_parse_double(monkeypatch):
    monkeypatch.setenv("JMOTIF_JAVA_CLASSPATH", "cp")
    args = java_args(_sax_case("Infinity", {"raises": {"message_contains": "x"}}), ROOT)
    assert args[args.index("--threshold") + 1] == "Infinity"


# --- the case files -------------------------------------------------------------------


def test_nan_series_and_imputed_series_pin_the_same_words():
    nan = load_case(ROOT / "cases" / "sax_via_window_nan_runs.json")
    imputed = load_case(ROOT / "cases" / "sax_via_window_nan_runs_imputed.json")
    assert nan["params"] == imputed["params"]
    assert nan["expect"]["sax_windows"] == imputed["expect"]["sax_windows"]
    assert len(nan["expect"]["sax_windows"]) == nan["expect"]["sax_window_count"]


def test_imputed_dataset_follows_the_rule():
    def read(name):
        lines = (ROOT / "datasets" / name).read_text(encoding="utf-8").split()
        return [float(v) for v in lines]

    raw, imputed = read("nan_runs_60.csv"), read("nan_runs_60_imputed.csv")
    valid = [i for i, v in enumerate(raw) if v == v]
    want = list(raw)
    for k in range(valid[0]):
        want[k] = raw[valid[0]]
    for k in range(valid[-1] + 1, len(raw)):
        want[k] = raw[valid[-1]]
    for i0, i1 in zip(valid, valid[1:]):
        for k in range(i0 + 1, i1):
            want[k] = raw[i0] + (raw[i1] - raw[i0]) * float(k - i0) / float(i1 - i0)
    assert _bits(*imputed) == _bits(*want)
    assert sum(v != v for v in raw) == 15


def test_a_run_with_a_failing_check_in_one_language(tmp_path, capsys):
    """End to end through run_cases: a Java result one ULP off fails the run."""
    path = tmp_path / "c.json"
    path.write_text(json.dumps(_impute_case()), encoding="utf-8")
    off = dict(GOOD, values_bits=_bits(16.64, 10.746666666666668, 4.8533333333333335, -1.04))
    outputs = {"java": off, "r": GOOD, "python": GOOD}
    tally = run_cases([path], ALL, tmp_path, lambda impl, *_: outputs[impl])
    assert (tally.passed, tally.failed) == (2, 2) and not tally.ok()
    out = capsys.readouterr().out
    assert "CASE c IMPL java ... FAIL" in out and "CASE c CONSENSUS ... FAIL" in out


@pytest.mark.parametrize(
    "name", ["discord_bruteforce_nan_runs", "discord_hotsax_nan_runs", "rra_nan_runs"]
)
def test_nan_input_cases_pin_the_imputed_result(name):
    nan = load_case(ROOT / "cases" / f"{name}.json")
    imputed = load_case(ROOT / "cases" / f"{name}_imputed.json")
    assert nan["params"] == imputed["params"]
    assert nan["expect"] == imputed["expect"]
    assert nan["series"] == "datasets/ecg0606_800_nan.csv"
    assert imputed["series"] == "datasets/ecg0606_800_nan_imputed.csv"


def test_tolerance_cases_bracket_1e_9():
    """One case reports the 2.8e-9 discord, the other the none that 7e-10 gives."""
    for op in ("bruteforce", "hotsax"):
        above = load_case(ROOT / "cases" / f"discord_{op}_sine_eps2e-9.json")
        below = load_case(ROOT / "cases" / f"discord_{op}_sine_eps5e-10.json")
        (d,) = above["expect"]["discords"]
        assert 1e-9 < d["nn_distance"] < 3e-9
        assert above["expect"]["tolerance"]["nn_distance"] < 1e-12
        assert below["expect"]["discords"] == []


# --- expect.raises with one message per language ---------------------------------------


ALL_NAN = {
    "java": {
        "raised": {
            "type": "java.lang.IllegalArgumentException",
            "message": "unable to impute NaN: all 4 values of the series are NaN",
        }
    },
    "python": {
        "raised": {
            "type": "ValueError",
            "message": "Cannot interpolate NaN: the series has no valid (non-NaN) value.",
        }
    },
    "r": {
        "raised": {
            "type": "Rcpp::exception",
            "message": "'ts' holds only NaN or NA, so there is no value to impute from",
        }
    },
}


def test_per_language_messages_pass():
    case = load_case(ROOT / "cases" / "interpolate_nan_all_nan.json")
    for impl in ALL:
        assert verify(ALL_NAN[impl], case, impl=impl) == [], impl


def test_a_missing_function_in_r_fails_the_all_nan_case():
    """The mutant a single "NaN" text lets through: jmotif-R without interpolate_nan."""
    case = load_case(ROOT / "cases" / "interpolate_nan_all_nan.json")
    missing = 'could not find function "interpolate_nan"'
    out = {"raised": {"type": "simpleError", "message": missing}}
    assert verify(out, case, impl="r")
    single = _impute_case(values=["NaN"], expect={"raises": {"message_contains": "NaN"}})
    assert verify(out, single, impl="r") == []


def test_per_language_messages_must_name_the_language():
    case = _impute_case(expect={"raises": {"message_contains": {"java": "impute"}}})
    assert verify(ALL_NAN["python"], case, impl="python") == [
        "expect.raises.message_contains has no text for python"
    ]


@pytest.mark.parametrize("bad", [{}, {"pyhton": "x"}, {"java": ""}, {"java": 1}])
def test_malformed_per_language_messages_are_errors(bad):
    case = _impute_case(expect={"raises": {"message_contains": bad}})
    assert case_errors(case) and _schema_errors(case)
