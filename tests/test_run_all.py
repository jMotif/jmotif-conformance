"""Unit tests for scripts/run_all.py: counting, exit status, xfail, case paths."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from case_lib import resolve_case_path  # noqa: E402
from run_all import run_cases  # noqa: E402

GOOD = {"top_discord": {"start": 430, "end": 531}, "hotsax_top_position": 430}
BAD = {"top_discord": {"start": 1800, "end": 1901}, "hotsax_top_position": 1800}


def _case(tmp_path: Path, name: str = "c", **fields) -> Path:
    case = {
        "id": name,
        "operation": "rra_discord",
        "params": {"window": 100},
        "expect": {
            "hotsax_top_position": 430,
            "rra_overlaps_hotsax_window": True,
            "rra_consensus_min_fraction": 0.5,
        },
        "aligned": ["java", "r", "python"],
    }
    case.update(fields)
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(case), encoding="utf-8")
    return path


def _runner(outputs: dict):
    def run(impl, case_path, case, root):
        out = outputs[impl]
        if isinstance(out, Exception):
            raise out
        return out

    return run


ALL = ["java", "r", "python"]


def test_all_pass(tmp_path, capsys):
    tally = run_cases([_case(tmp_path)], ALL, tmp_path, _runner(dict.fromkeys(ALL, GOOD)))
    assert (tally.checks, tally.passed, tally.failed) == (4, 4, 0) and tally.ok()
    assert tally.summary() == "4 checks: 4 passed, 0 failed, 0 expected failures"


def test_failure_fails_the_run(tmp_path):
    outputs = {"java": BAD, "r": GOOD, "python": GOOD}
    tally = run_cases([_case(tmp_path)], ALL, tmp_path, _runner(outputs))
    assert tally.failed == 2 and not tally.ok()  # java and the consensus


def test_zero_checks_is_an_error(tmp_path, capsys):
    """--impl r on a Java-only case runs nothing; that must not exit 0."""
    path = _case(tmp_path, aligned=["java"])
    tally = run_cases([path], ["r"], tmp_path, _runner({}))
    assert tally.checks == 0 and tally.skipped == 1 and not tally.ok()
    assert "SKIP (aligned: java)" in capsys.readouterr().out


@pytest.mark.parametrize("aligned", [[], ["pyhton"], None, "java"])
def test_bad_aligned_is_an_error(tmp_path, capsys, aligned):
    path = _case(tmp_path, aligned=aligned)
    if aligned is None:
        data = json.loads(path.read_text())
        del data["aligned"]
        path.write_text(json.dumps(data))
    tally = run_cases([path], ALL, tmp_path, _runner(dict.fromkeys(ALL, GOOD)))
    assert tally.failed == 1 and tally.passed == 0 and not tally.ok()
    assert "ERROR" in capsys.readouterr().out


def test_unknown_expect_key_is_an_error(tmp_path):
    path = _case(tmp_path, expect={"rra_overlaps_hotsax_windw": True})
    tally = run_cases([path], ALL, tmp_path, _runner(dict.fromkeys(ALL, GOOD)))
    assert tally.failed == 1 and not tally.ok()


XFAIL = {"reason": "known divergence", "findings": ["X-1"]}


def test_xfail_that_fails_is_expected(tmp_path, capsys):
    outputs = {"java": BAD, "r": GOOD, "python": RuntimeError("driver crashed")}
    tally = run_cases([_case(tmp_path, xfail=XFAIL)], ALL, tmp_path, _runner(outputs))
    assert (tally.passed, tally.failed, tally.xfailed, tally.xpassed) == (1, 0, 3, 0)
    assert tally.ok()
    out = capsys.readouterr().out
    assert "CASE c XFAIL (X-1): failing java, python, consensus" in out


def test_xfail_that_passes_fails_the_run(tmp_path, capsys):
    tally = run_cases(
        [_case(tmp_path, xfail=XFAIL)], ALL, tmp_path, _runner(dict.fromkeys(ALL, GOOD))
    )
    assert tally.xpassed == 1 and not tally.ok()
    assert "XPASS" in capsys.readouterr().out
    assert "1 xfail case(s) passed unexpectedly" in tally.summary()


def test_xfail_partial_run_is_not_an_unexpected_pass(tmp_path):
    """A consensus-only failure cannot show with one language; do not call it XPASS."""
    tally = run_cases([_case(tmp_path, xfail=XFAIL)], ["java"], tmp_path, _runner({"java": GOOD}))
    assert tally.xpassed == 0 and tally.ok()


def test_malformed_xfail_is_an_error(tmp_path):
    path = _case(tmp_path, xfail={"reason": "no findings"})
    tally = run_cases([path], ALL, tmp_path, _runner(dict.fromkeys(ALL, BAD)))
    assert tally.failed == 1 and tally.xfailed == 0 and not tally.ok()


# --- CONF-32: --case paths --------------------------------------------------------------


def test_case_path_relative_to_cases_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert resolve_case_path("repair_abab.json") == ROOT / "cases" / "repair_abab.json"


def test_case_path_relative_to_cwd(monkeypatch):
    monkeypatch.chdir(ROOT / "cases")
    assert resolve_case_path("repair_abab.json") == ROOT / "cases" / "repair_abab.json"
    monkeypatch.chdir(ROOT)
    assert resolve_case_path("cases/repair_abab.json") == ROOT / "cases" / "repair_abab.json"
    assert resolve_case_path(os.path.join("..", ROOT.name, "cases", "repair_abab.json")).is_file()


def test_case_path_missing_gives_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError, match="case file not found: nope.json"):
        resolve_case_path("nope.json")
