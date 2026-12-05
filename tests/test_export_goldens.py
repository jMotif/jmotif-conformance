"""Unit tests for scripts/export_goldens.py: provenance and --check, without saxpy."""

from __future__ import annotations

import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import export_goldens  # noqa: E402

PINNED = [{"position": 430, "nn_distance": 5.329943760961585}]


def _write_case(tmp_path: Path, discords: list[dict], **fields) -> Path:
    case = {
        "id": "discord_bruteforce_x",
        "series": "datasets/ecg0606_1.csv",
        "operation": "discord_bruteforce",
        "params": {"window": 100, "num_discords": 1, "threshold": 0.01},
        "expect": {"discords": discords, "tolerance": {"nn_distance": 1e-6}},
        "aligned": ["java", "r", "python"],
        "generated_by": "by hand",
    }
    case.update(fields)
    (tmp_path / "cases").mkdir(exist_ok=True)
    path = tmp_path / "cases" / "discord_bruteforce_x.json"
    path.write_text(json.dumps(case, indent=2) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def saxpy_gives(monkeypatch, tmp_path):
    """Point export_goldens at tmp_path and make 'saxpy' return the given discords."""

    def setup(discords: list[dict]) -> None:
        monkeypatch.setattr(export_goldens, "repo_root", lambda: tmp_path)
        monkeypatch.setattr(export_goldens, "run_case", lambda case: {"discords": discords})
        monkeypatch.setattr(export_goldens, "saxpy_version", lambda: "saxpy 9.9.9 (abc1234)")

    return setup


def test_check_fails_and_writes_nothing_when_a_golden_would_change(tmp_path, saxpy_gives, capsys):
    path = _write_case(tmp_path, PINNED)
    before = path.read_text(encoding="utf-8")
    saxpy_gives([{"position": 430, "nn_distance": 5.0}])
    assert export_goldens.main(["--check"]) == 1
    assert path.read_text(encoding="utf-8") == before
    captured = capsys.readouterr()
    assert "would update discord_bruteforce_x.json" in captured.out
    assert "1 golden file(s) would change: discord_bruteforce_x.json" in captured.err


def test_check_passes_when_no_golden_changes(tmp_path, saxpy_gives, capsys):
    path = _write_case(tmp_path, PINNED)
    before = path.read_text(encoding="utf-8")
    saxpy_gives(PINNED)
    assert export_goldens.main(["--check"]) == 0
    assert path.read_text(encoding="utf-8") == before
    assert "unchanged discord_bruteforce_x.json" in capsys.readouterr().out


def test_an_xfail_case_is_skipped(tmp_path, monkeypatch, capsys):
    xfail = {"reason": "languages disagree", "findings": ["X-1"], "checks": ["r"]}
    path = _write_case(tmp_path, PINNED, xfail=xfail)
    before = path.read_text(encoding="utf-8")

    def must_not_run(case):
        raise AssertionError("export_goldens ran an xfail case")

    monkeypatch.setattr(export_goldens, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(export_goldens, "run_case", must_not_run)
    assert export_goldens.main([]) == 0
    assert "skipped discord_bruteforce_x.json (xfail)" in capsys.readouterr().out
    assert path.read_text(encoding="utf-8") == before


def test_an_update_records_the_saxpy_version(tmp_path, saxpy_gives):
    path = _write_case(tmp_path, PINNED)
    new = [{"position": 430, "nn_distance": 5.0}]
    saxpy_gives(new)
    assert export_goldens.main([]) == 0
    case = json.loads(path.read_text(encoding="utf-8"))
    assert case["expect"]["discords"] == new
    assert case["generated_by"] == "saxpy 9.9.9 (abc1234), export_goldens.py"


def _fake_saxpy(monkeypatch, package_dir: Path) -> None:
    package_dir.mkdir(parents=True)
    init = package_dir / "__init__.py"
    init.write_text("", encoding="utf-8")
    module = types.ModuleType("saxpy")
    module.__file__ = str(init)
    module.__version__ = "2.1.0"
    monkeypatch.setitem(sys.modules, "saxpy", module)


def test_saxpy_version_outside_a_git_checkout(tmp_path, monkeypatch):
    _fake_saxpy(monkeypatch, tmp_path / "site-packages" / "saxpy")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    assert export_goldens.saxpy_version() == "saxpy 2.1.0"


def test_saxpy_version_in_a_git_checkout(tmp_path, monkeypatch):
    checkout = tmp_path / "saxpy-checkout"
    _fake_saxpy(monkeypatch, checkout / "saxpy")

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(checkout), *args], capture_output=True, text=True, check=True
        ).stdout.strip()

    git("init", "-q")
    git("add", ".")
    git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "x")
    commit = git("rev-parse", "--short=7", "HEAD")
    assert export_goldens.saxpy_version() == f"saxpy 2.1.0 ({commit})"
