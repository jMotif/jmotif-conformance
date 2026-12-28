"""Unit tests for scripts/run_all.py: counting, exit status, xfail, case paths."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from case_lib import resolve_case_path  # noqa: E402
from run_all import java_args, load_env, run_cases, run_impl  # noqa: E402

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


XFAIL = {"reason": "known divergence", "findings": ["X-1"], "checks": ["java", "consensus"]}


def test_listed_failures_are_expected(tmp_path, capsys):
    outputs = {"java": BAD, "r": GOOD, "python": GOOD}
    tally = run_cases([_case(tmp_path, xfail=XFAIL)], ALL, tmp_path, _runner(outputs))
    assert (tally.passed, tally.failed, tally.xfailed, tally.xpassed) == (2, 0, 2, 0)
    assert tally.ok()
    assert "CASE c XFAIL (X-1): still failing java, consensus" in capsys.readouterr().out


def test_unlisted_failure_in_an_xfail_case_fails(tmp_path, capsys):
    """A new failure outside xfail.checks is a FAIL, not an expected failure."""
    outputs = {"java": BAD, "r": GOOD, "python": RuntimeError("driver crashed")}
    tally = run_cases([_case(tmp_path, xfail=XFAIL)], ALL, tmp_path, _runner(outputs))
    assert (tally.failed, tally.xfailed) == (1, 2) and not tally.ok()
    assert "CASE c IMPL python ... FAIL" in capsys.readouterr().out


def test_partial_flip_is_reported_and_fails_the_run(tmp_path, capsys):
    """Java is fixed, consensus still fails: say which, and fail (the list is stale)."""
    outputs = {"java": GOOD, "r": GOOD, "python": BAD}
    xfail = dict(XFAIL, checks=["java", "python", "consensus"])
    tally = run_cases([_case(tmp_path, xfail=xfail)], ALL, tmp_path, _runner(outputs))
    out = capsys.readouterr().out
    assert "CASE c IMPL java ... XPASS" in out
    assert "still failing python, consensus; now passing java (remove from xfail.checks)" in out
    assert (tally.xfailed, tally.xpassed, tally.xpass_fatal) == (2, 1, 1) and not tally.ok()
    assert "1 unexpected passes" in tally.summary()


def test_xpass_in_a_partial_run_is_not_a_failure(tmp_path, capsys):
    """With --impl java the consensus check cannot run; report the XPASS, do not fail."""
    tally = run_cases([_case(tmp_path, xfail=XFAIL)], ["java"], tmp_path, _runner({"java": GOOD}))
    assert (tally.xpassed, tally.xpass_fatal) == (1, 0) and tally.ok()
    assert "(partial run; not a failure)" in capsys.readouterr().out
    assert "(1 in partial runs, not failures)" in tally.summary()


@pytest.mark.parametrize(
    "xfail",
    [
        {"reason": "no findings", "checks": ["java"]},
        {"reason": "no checks", "findings": ["X-1"]},
        {"reason": "bad check", "findings": ["X-1"], "checks": ["pyhton"]},
        {"reason": "empty", "findings": ["X-1"], "checks": []},
    ],
)
def test_malformed_xfail_is_an_error(tmp_path, xfail):
    path = _case(tmp_path, xfail=xfail)
    tally = run_cases([path], ALL, tmp_path, _runner(dict.fromkeys(ALL, BAD)))
    assert tally.failed == 1 and tally.xfailed == 0 and not tally.ok()


def test_xfail_consensus_needs_a_consensus_check(tmp_path):
    path = _case(
        tmp_path,
        expect={"hotsax_top_position": 430},
        xfail={"reason": "r", "findings": ["X-1"], "checks": ["consensus"]},
    )
    tally = run_cases([path], ALL, tmp_path, _runner(dict.fromkeys(ALL, GOOD)))
    assert tally.failed == 1 and not tally.ok()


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


# --- load_env and the Java command line ------------------------------------------------


def test_load_env_resolves_a_default(tmp_path, monkeypatch):
    path = tmp_path / "pins.env"
    path.write_text(
        "# comment\nREF=abc123\nSAXPY_DIR=${SAXPY_DIR:-}\nR_DIR=${R_DIR:-/opt/r}\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("SAXPY_DIR", raising=False)
    monkeypatch.delenv("R_DIR", raising=False)
    assert load_env(path) == {"REF": "abc123", "SAXPY_DIR": "", "R_DIR": "/opt/r"}


def test_load_env_prefers_the_exported_value(tmp_path, monkeypatch):
    path = tmp_path / "pins.env"
    path.write_text("R_DIR=${R_DIR:-/opt/r}\n", encoding="utf-8")
    monkeypatch.setenv("R_DIR", "/home/me/jmotif-R")
    assert load_env(path) == {"R_DIR": "/home/me/jmotif-R"}


def test_load_env_of_a_missing_file_is_empty(tmp_path):
    assert load_env(tmp_path / "absent.env") == {}


def test_load_env_strips_quotes(tmp_path):
    path = tmp_path / "pins.env"
    path.write_text('REF="abc123"\nSAXPY_DIR = "/opt/saxpy" \n', encoding="utf-8")
    assert load_env(path) == {"REF": "abc123", "SAXPY_DIR": "/opt/saxpy"}


_PARAMS = {
    "window": 100,
    "paa": 4,
    "alphabet": 5,
    "num_discords": 2,
    "threshold": 0.01,
    "nr_strategy": "EXACT",
    "seed": 7,
    "grammar": "sequitur",
}
_LOGGING = "-Dlogback.configurationFile=/r/drivers/java/logback-drivers.xml"
_SERIES = {"--series": "datasets/x.csv", "--slice-start": "10", "--slice-end": "900"}
_SAX = {"--window": "100", "--paa": "4", "--alphabet": "5"}
_RUNNER = ["java", _LOGGING, "-cp", "cp", "ConformanceRunner"]


def _options(args: list[str]) -> dict[str, str]:
    """Option -> value; the drivers read options by name, so their order does not matter."""
    assert len(args) % 2 == 0, args
    names = args[0::2]
    assert all(name.startswith("--") for name in names), args
    assert len(set(names)) == len(names), f"repeated option in {args}"
    return dict(zip(names, args[1::2], strict=True))


# The command line for every operation the Java drivers run: the fixed prefix (java, JVM
# flags, classpath, class, operation) in order, then every option with its value.
@pytest.mark.parametrize(
    "operation, prefix, options",
    [
        (
            "discord_bruteforce",
            [*_RUNNER, "discord_bruteforce"],
            {**_SERIES, "--window": "100", "--num-discords": "2", "--threshold": "0.01"},
        ),
        (
            "discord_hotsax",
            [*_RUNNER, "discord_hotsax"],
            {**_SERIES, **_SAX, "--num-discords": "2", "--threshold": "0.01",
             "--nr-strategy": "EXACT"},
        ),
        (
            "sax_via_window",
            [*_RUNNER, "sax_via_window"],
            {**_SERIES, **_SAX, "--threshold": "0.01", "--nr-strategy": "EXACT"},
        ),
        (
            "rra_discord",
            ["java", _LOGGING, "-cp", "rra-cp", "RRAConformanceRunner"],
            {**_SERIES, **_SAX, "--num-discords": "2", "--threshold": "0.01",
             "--nr-strategy": "EXACT", "--seed": "7", "--grammar": "sequitur"},
        ),
        (
            "saxvsm_classify",
            ["java", _LOGGING, "-cp", "vsm-cp", "net.seninp.jmotif.SaxVSMConformanceRunner"],
            {"--train": "datasets/train.txt", "--test": "datasets/test.txt", **_SAX,
             "--threshold": "0.01", "--nr-strategy": "EXACT"},
        ),
        ("repair", [*_RUNNER, "repair"], {"--sax-string-file": "datasets/s.txt"}),
        ("sequitur", [*_RUNNER, "sequitur"], {"--sax-string-file": "datasets/s.txt"}),
        ("interpolate_nan", [*_RUNNER, "interpolate_nan"], {"--values": "1.0,NaN,3.0"}),
    ],
)
def test_java_args_pass_every_parameter(operation, prefix, options, monkeypatch):
    monkeypatch.setenv("JMOTIF_JAVA_CLASSPATH", "cp")
    monkeypatch.setenv("JAVA_RRA_CLASSPATH", "rra-cp")
    monkeypatch.setenv("JAVA_SAXVSM_CLASSPATH", "vsm-cp")
    case = {
        "operation": operation,
        "series": "datasets/x.csv",
        "slice": [10, 900],
        "train": "datasets/train.txt",
        "test": "datasets/test.txt",
        "sax_string_file": "datasets/s.txt",
        "values": ["1.0", "NaN", "3.0"],
        "params": dict(_PARAMS),
    }
    args = java_args(case, Path("/r"))
    assert args[: len(prefix)] == prefix
    assert _options(args[len(prefix) :]) == {"--repo-root": "/r", **options}


def test_java_rra_args_omits_grammar_when_absent(monkeypatch):
    """--grammar is omitted when params has no grammar key (driver defaults to repair)."""
    monkeypatch.setenv("JAVA_RRA_CLASSPATH", "rra-cp")
    case = {
        "operation": "rra_discord",
        "series": "datasets/x.csv",
        "slice": [0, None],
        "params": {k: v for k, v in _PARAMS.items() if k != "grammar"},
    }
    prefix = ["java", _LOGGING, "-cp", "rra-cp", "RRAConformanceRunner"]
    args = java_args(case, Path("/r"))
    assert args[: len(prefix)] == prefix
    assert "--grammar" not in _options(args[len(prefix) :])


def test_java_saxvsm_cosine_args_pass_all_bags_and_test_bag(monkeypatch):
    """saxvsm_cosine forwards --operation, every --bag, and every word in --test-bag."""
    monkeypatch.setenv("JAVA_SAXVSM_CLASSPATH", "vsm-cp")
    case = {
        "operation": "saxvsm_cosine",
        "params": {
            "train_bags": {"c1": {"a": 3, "b": 1}, "c2": {"b": 1, "c": 3}},
            "test_bag": {"a": 2, "b": 1, "unseen": 2},
        },
    }
    args = java_args(case, Path("/r"))
    prefix = ["java", _LOGGING, "-cp", "vsm-cp", "net.seninp.jmotif.SaxVSMConformanceRunner"]
    assert args[: len(prefix)] == prefix
    rest = args[len(prefix) :]
    assert len(rest) % 2 == 0
    pairs = list(zip(rest[0::2], rest[1::2], strict=True))
    assert ("--operation", "saxvsm_cosine") in pairs
    bags = [v for k, v in pairs if k == "--bag"]
    assert bags == ["c1:a=3,b=1", "c2:b=1,c=3"]
    test_bags = [v for k, v in pairs if k == "--test-bag"]
    assert test_bags == ["a=2,b=1,unseen=2"]


def test_options_reject_a_repeated_option():
    with pytest.raises(AssertionError, match="repeated option"):
        _options(["--window", "100", "--window", "100"])


def test_java_logging_file_is_one_stderr_appender_at_warn():
    """drivers/java/logback-drivers.xml holds one console appender on System.err and a root at
    WARN that uses it, and nothing else."""
    config = ElementTree.parse(ROOT / "drivers" / "java" / "logback-drivers.xml").getroot()
    assert config.attrib == {}
    assert [child.tag for child in config] == ["appender", "root"]
    appender, root = config
    assert appender.get("class") == "ch.qos.logback.core.ConsoleAppender"
    assert [child.tag for child in appender] == ["target", "encoder"]
    assert appender.findtext("target") == "System.err"
    assert root.attrib == {"level": "WARN"}
    assert [(ref.tag, ref.get("ref")) for ref in root] == [("appender-ref", appender.get("name"))]


def test_drivers_java_holds_no_other_xml_file():
    """drivers/java is on the drivers' classpath, where Logback loads a logback.xml unasked."""
    names = [path.name for path in (ROOT / "drivers" / "java").glob("*.xml")]
    assert names == ["logback-drivers.xml"]


def _run_java_driver_printing(text, tmp_path, monkeypatch):
    """run_impl on a stand-in for a Java driver that prints text."""
    command = [sys.executable, "-c", f"print({text!r})"]
    monkeypatch.setattr("run_all.java_args", lambda case, root: command)
    return run_impl("java", tmp_path / "case.json", {}, tmp_path)


def test_run_impl_returns_the_json_on_java_stdout(tmp_path, monkeypatch):
    assert _run_java_driver_printing('{"a": 1}', tmp_path, monkeypatch) == {"a": 1}


@pytest.mark.parametrize(
    "text", ['DEBUG a log line\n{"a": 1}', '{"a": 1}\nDEBUG a log line'], ids=["before", "after"]
)
def test_run_impl_rejects_a_log_line_beside_the_json(text, tmp_path, monkeypatch):
    with pytest.raises(RuntimeError, match="not one JSON document"):
        _run_java_driver_printing(text, tmp_path, monkeypatch)
