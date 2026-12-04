"""Tests for scripts/bootstrap.sh that need no network or upstream build (CONF-31)."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP = (ROOT / "scripts" / "bootstrap.sh").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")


def _requirements() -> str:
    start = README.index("## Requirements")
    return README[start : README.index("\n## ", start + 1)]


def test_readme_lists_every_required_command():
    listed = _requirements()
    required = re.findall(r"^require_cmd (\S+)", BOOTSTRAP, flags=re.MULTILINE)
    assert "unzip" in required
    missing = [cmd for cmd in required if cmd not in listed]
    assert missing == [], f"README Requirements omit {missing}"


def test_readme_lists_libcurl_headers():
    assert "libcurl" in _requirements()


def test_no_javac_call_hides_errors():
    for line in BOOTSTRAP.splitlines():
        if re.search(r"\bjavac\b", line) and not line.lstrip().startswith("#"):
            assert "2>/dev/null" not in line, line
            assert not re.match(r"\s*(if|elif|while|until)\b", line), line


def _compile_driver_function() -> str:
    match = re.search(r"^compile_driver\(\) \{\n.*?^\}\n", BOOTSTRAP, flags=re.MULTILINE | re.DOTALL)
    assert match, "bootstrap.sh defines no compile_driver function"
    return match.group(0)


@pytest.mark.skipif(shutil.which("javac") is None, reason="javac not on PATH")
def test_failed_driver_compile_prints_errors_and_stops(tmp_path: Path):
    (tmp_path / "drivers" / "java").mkdir(parents=True)
    broken = tmp_path / "Broken.java"
    broken.write_text("public class Broken { int x = ; }\n", encoding="utf-8")
    script = (
        "set -euo pipefail\n"
        f"ROOT={tmp_path}\n"
        + _compile_driver_function()
        + f'compile_driver "" "{broken}"\n'
        + "echo reached-after-compile\n"
    )
    proc = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=False)
    assert proc.returncode != 0
    assert "Broken.java:1: error:" in proc.stderr
    assert f"javac failed on {broken}" in proc.stderr
    assert "reached-after-compile" not in proc.stdout
