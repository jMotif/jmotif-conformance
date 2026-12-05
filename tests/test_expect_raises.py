"""Unit tests for expect.raises: a case that passes only when the call is rejected."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "drivers" / "python"))

import run_case as python_driver  # noqa: E402
from case_lib import case_errors  # noqa: E402
from run_all import run_cases  # noqa: E402
from verify_output import verify  # noqa: E402

SCHEMA = json.loads((ROOT / "schema" / "case.schema.json").read_text(encoding="utf-8"))
ALL = ["java", "r", "python"]

# What each driver prints when the library rejects the threshold.
REJECTED = {
    "java": {
        "raised": {
            "type": "java.lang.IllegalArgumentException",
            "message": "normalization threshold must be finite and > 0, got 0.0",
        }
    },
    "python": {
        "raised": {
            "type": "ValueError",
            "message": "znorm_threshold must be finite and > 0, got 0.0",
        }
    },
    "r": {
        "raised": {
            "type": "Rcpp::exception",
            "message": "'n_threshold' must be finite and > 0, got 0",
        }
    },
}
# What a library that accepts the threshold returns instead (the pinned releases).
ACCEPTED = {"sax_windows": [{"index": 0, "word": "ddd"}]}


def _case(**fields) -> dict:
    case = {
        "id": "c",
        "series": "datasets/flat_window_18.csv",
        "operation": "sax_via_window",
        "params": {"window": 6, "paa": 3, "alphabet": 4, "threshold": 0.0, "nr_strategy": "NONE"},
        "expect": {"raises": {"message_contains": "threshold"}},
        "aligned": list(ALL),
    }
    case.update(fields)
    return case


def _write(tmp_path: Path, case: dict) -> Path:
    path = tmp_path / f"{case['id']}.json"
    path.write_text(json.dumps(case), encoding="utf-8")
    return path


def _runner(outputs: dict):
    def run(impl, case_path, case, root):
        out = outputs[impl]
        if isinstance(out, Exception):
            raise out
        return out

    return run


# --- verify() -----------------------------------------------------------------------


@pytest.mark.parametrize("impl", ALL)
def test_rejection_passes(impl):
    assert verify(REJECTED[impl], _case(), impl=impl) == []


def test_message_match_ignores_case():
    out = {
        "raised": {
            "type": "java.lang.IllegalArgumentException",
            "message": "Bad normalizationThreshold",
        }
    }
    assert verify(out, _case(), impl="java") == []


@pytest.mark.parametrize(
    ("impl", "kind"),
    [
        ("java", "java.lang.IllegalStateException"),
        ("java", "java.lang.NumberFormatException"),
        ("python", "TypeError"),
        ("python", "ZeroDivisionError"),
    ],
)
def test_the_wrong_error_type_fails(impl, kind):
    """A driver that catches more than the invalid-argument error must not pass."""
    out = {"raised": dict(REJECTED[impl]["raised"], type=kind)}
    errors = verify(out, _case(), impl=impl)
    assert errors and "is not" in errors[0]


def test_any_r_error_type_with_the_message_passes():
    out = {
        "raised": {"type": "simpleError", "message": "'n_threshold' must be finite and > 0, got 0"}
    }
    assert verify(out, _case(), impl="r") == []


def test_a_result_instead_of_an_error_fails():
    """The mutant: the library returns words where it should raise."""
    errors = verify(ACCEPTED, _case(), impl="python")
    assert errors and "got a result" in errors[0]


def test_an_error_about_something_else_fails():
    out = {"raised": {"type": "simpleError", "message": "subscript out of bounds"}}
    errors = verify(out, _case(), impl="r")
    assert errors == ["simpleError: 'subscript out of bounds' does not mention 'threshold'"]


def test_an_error_in_an_ordinary_case_fails():
    case = _case(expect={"sax_window_count": 13})
    errors = verify(REJECTED["java"], case, impl="java")
    assert errors == [
        "raised java.lang.IllegalArgumentException: "
        "normalization threshold must be finite and > 0, got 0.0"
    ]


@pytest.mark.parametrize(
    "raised",
    [
        "threshold",
        ["threshold"],
        0,
        {"type": "simpleError"},
        {"message": "'n_threshold' must be finite and > 0, got 0"},
        {"type": ["simpleError"], "message": ["'n_threshold' must be finite and > 0, got 0"]},
    ],
)
@pytest.mark.parametrize(
    "expect", [{"raises": {"message_contains": "threshold"}}, {"sax_window_count": 13}]
)
def test_a_malformed_raised_fails(raised, expect):
    """A driver that prints "raised" in another shape fails the check, in a case that
    expects an error and in one that does not; verify() itself does not raise."""
    errors = verify({"raised": raised}, _case(expect=expect), impl="r")
    assert len(errors) == 1 and errors[0].startswith('"raised" is not')


@pytest.mark.parametrize("actual", [None, [], ["threshold"], "threshold", 3])
def test_output_that_is_not_an_object_fails(actual):
    errors = verify(actual, _case(), impl="java")
    assert len(errors) == 1 and errors[0].startswith("driver output is not a JSON object")


@pytest.mark.parametrize(
    "expect",
    [
        {"raises": {}},
        {"raises": {"message_contains": ""}},
        {"raises": "threshold"},
        {"raises": {"message_contains": "threshold", "type": "ValueError"}},
        {"raises": {"message_contains": "threshold"}, "sax_window_count": 13},
    ],
)
def test_malformed_raises_is_an_error(expect):
    assert case_errors(_case(expect=expect))


# --- run_cases(): the check fails unless every language raises ----------------------


def test_all_reject(tmp_path, capsys):
    tally = run_cases([_write(tmp_path, _case())], ALL, tmp_path, _runner(REJECTED))
    assert (tally.checks, tally.passed, tally.failed) == (3, 3, 0) and tally.ok()


def test_one_language_returns_instead_of_raising(tmp_path, capsys):
    outputs = dict(REJECTED, r=ACCEPTED)
    tally = run_cases([_write(tmp_path, _case())], ALL, tmp_path, _runner(outputs))
    assert (tally.passed, tally.failed) == (2, 1) and not tally.ok()
    assert "CASE c IMPL r ... FAIL" in capsys.readouterr().out


def test_a_malformed_output_fails_and_the_run_goes_on(tmp_path, capsys):
    outputs = dict(REJECTED, java={"raised": "x"}, r=[])
    tally = run_cases([_write(tmp_path, _case())], ALL, tmp_path, _runner(outputs))
    assert (tally.checks, tally.passed, tally.failed) == (3, 1, 2) and not tally.ok()
    out = capsys.readouterr().out
    assert "CASE c IMPL java ... FAIL" in out and "CASE c IMPL r ... FAIL" in out


def test_another_exception_crashes_the_driver_and_fails(tmp_path, capsys):
    """A driver catches only the invalid-argument error; run_impl raises on the rest."""
    outputs = dict(REJECTED, java=RuntimeError("java failed (1)\nArithmeticException"))
    tally = run_cases([_write(tmp_path, _case())], ALL, tmp_path, _runner(outputs))
    assert tally.failed == 1 and not tally.ok()


XFAIL = {"reason": "the pins accept 0", "findings": ["X-1"], "checks": ALL}


def test_pins_that_accept_the_threshold_are_expected_failures(tmp_path, capsys):
    path = _write(tmp_path, _case(xfail=XFAIL))
    tally = run_cases([path], ALL, tmp_path, _runner(dict.fromkeys(ALL, ACCEPTED)))
    assert (tally.xfailed, tally.failed, tally.passed) == (3, 0, 0) and tally.ok()


def test_a_fixed_language_is_an_unexpected_pass(tmp_path, capsys):
    path = _write(tmp_path, _case(xfail=XFAIL))
    outputs = dict.fromkeys(ALL, ACCEPTED) | {"python": REJECTED["python"]}
    tally = run_cases([path], ALL, tmp_path, _runner(outputs))
    assert (tally.xfailed, tally.xpass_fatal) == (2, 1) and not tally.ok()
    assert "now passing python (remove from xfail.checks)" in capsys.readouterr().out


# --- schema: a threshold <= 0 only in a case that expects the call to raise -------------


def _schema_errors(case: dict) -> list[str]:
    return [e.message for e in Draft202012Validator(SCHEMA).iter_errors(case)]


@pytest.mark.parametrize("threshold", [0.0, -1.0])
def test_schema_accepts_threshold_le_0_with_raises(threshold):
    params = dict(_case()["params"], threshold=threshold)
    assert _schema_errors(_case(params=params)) == []


@pytest.mark.parametrize("threshold", [0.0, -1.0])
def test_schema_rejects_threshold_le_0_without_raises(threshold):
    params = dict(_case()["params"], threshold=threshold)
    assert _schema_errors(_case(params=params, expect={"sax_window_count": 13}))


def test_schema_rejects_raises_with_other_checks():
    case = _case(expect={"raises": {"message_contains": "threshold"}, "sax_window_count": 13})
    assert _schema_errors(case)


# --- export_goldens.py leaves error cases alone -------------------------------------


def test_export_goldens_skips_a_raises_case(tmp_path, monkeypatch, capsys):
    import export_goldens

    (tmp_path / "cases").mkdir()
    case = _case(id="sax_via_window_threshold_zero")  # no xfail entry
    path = tmp_path / "cases" / "sax_via_window_threshold_zero.json"
    path.write_text(json.dumps(case), encoding="utf-8")
    before = path.read_text(encoding="utf-8")

    def must_not_run(case):
        raise AssertionError("export_goldens ran a raises case")

    monkeypatch.setattr(export_goldens, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(export_goldens, "run_case", must_not_run)
    assert export_goldens.main([]) == 0
    assert "skipped sax_via_window_threshold_zero.json (expects an error)" in capsys.readouterr().out
    assert path.read_text(encoding="utf-8") == before


# --- the Python driver reports ValueError and nothing else ----------------------------


def _run_driver(monkeypatch, capsys, exc: Exception) -> dict:
    def fail(case):
        raise exc

    monkeypatch.setattr(python_driver, "run_case", fail)
    monkeypatch.setattr(sys, "argv", ["run_case.py", "sax_via_window_threshold_zero.json"])
    assert python_driver.main() == 0
    return json.loads(capsys.readouterr().out)


def test_python_driver_reports_value_error(monkeypatch, capsys):
    message = "znorm_threshold must be finite and > 0, got 0.0"
    out = _run_driver(monkeypatch, capsys, ValueError(message))
    assert out == {"raised": {"type": "ValueError", "message": message}}


def test_python_driver_lets_other_errors_through(monkeypatch, capsys):
    with pytest.raises(ZeroDivisionError):
        _run_driver(monkeypatch, capsys, ZeroDivisionError("float division by zero"))
