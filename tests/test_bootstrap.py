"""Tests for scripts/bootstrap.sh that need no network or upstream build (CONF-31)."""

from __future__ import annotations

import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP = (ROOT / "scripts" / "bootstrap.sh").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")
DRIVERS = ("ConformanceRunner", "SaxVSMConformanceRunner", "RRAConformanceRunner", "RRAvsHotsaxBench")


def _requirements() -> str:
    start = README.index("## Requirements")
    return README[start : README.index("\n## ", start + 1)]


def test_readme_lists_every_required_command():
    listed = _requirements()
    required = re.findall(r"^\s*require_cmd (\S+)", BOOTSTRAP, flags=re.MULTILINE)
    assert {"git", "javac", "unzip", "python3"} <= set(required)
    # each command must appear as a backticked word, so "github.com" does not count as git
    missing = [cmd for cmd in required if f"`{cmd}`" not in listed]
    assert missing == [], f"README Requirements omit {missing}"


def test_readme_lists_libcurl_headers():
    assert "libcurl" in _requirements()


def test_readme_lists_first_run_network_access():
    line = next((ln for ln in _requirements().splitlines() if "network access" in ln), "")
    for host in ("GitHub", "Maven Central", "CRAN", "PyPI"):
        assert host in line, f"network line omits {host}: {line!r}"


def test_no_compile_hides_errors():
    for line in BOOTSTRAP.splitlines():
        if line.lstrip().startswith("#"):
            continue
        if re.search(r"\b(javac|compile_driver)\b", line):
            assert "/dev/null" not in line, line
            assert not re.match(r"\s*(if|elif|while|until)\b", line), line
            assert "|| true" not in line, line


def _compile_section() -> str:
    start = BOOTSTRAP.index("compile_driver() {")
    end = BOOTSTRAP.index('log "installing jmotif-R"')
    return BOOTSTRAP[start:end]


@pytest.mark.skipif(shutil.which("javac") is None, reason="javac not on PATH")
def test_broken_driver_stops_the_compile_section(tmp_path: Path):
    """Run bootstrap's compile section, call sites included, with a broken bench driver."""
    java_dir = tmp_path / "drivers" / "java"
    java_dir.mkdir(parents=True)
    for name in DRIVERS[:-1]:
        (java_dir / f"{name}.java").write_text(f"public class {name} {{}}\n", encoding="utf-8")
    (java_dir / "RRAvsHotsaxBench.java").write_text(
        "public class RRAvsHotsaxBench { int x = ; }\n", encoding="utf-8"
    )
    script = (
        "set -euo pipefail\n"
        "log() { printf '==> %s\\n' \"$*\"; }\n"
        f"ROOT={tmp_path}\n"
        "SAX_JAR=none GI_JAR=none GI_CP=none SAX_VSM_JAR=none GRAMMARVIZ_JAR=none\n"
        + _compile_section()
        + "echo REACHED-NEXT-STEP\n"
    )
    proc = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=False)
    assert proc.returncode != 0, proc.stdout
    assert "RRAvsHotsaxBench.java:1: error:" in proc.stderr
    assert "javac failed on" in proc.stderr
    assert "REACHED-NEXT-STEP" not in proc.stdout
    # the three good drivers compiled before the broken one stopped the section
    for name in DRIVERS[:-1]:
        assert (java_dir / f"{name}.class").exists(), name


@pytest.mark.parametrize(
    "present",
    [("jmotif-sax", "jmotif-gi", "hierarchical-clustering"), ("hierarchical-clustering",)],
    ids=["reused repository", "first bootstrap"],
)
def test_bootstrap_deletes_the_pinned_builds_before_the_first_build(present, tmp_path: Path):
    """Run bootstrap from the MVN_REPO line through the first build, with mvn replaced by a
    function that lists .build/m2/net/seninp and stops."""
    seninp = tmp_path / ".build" / "m2" / "net" / "seninp"
    for name in present:
        (seninp / name / "1.0").mkdir(parents=True)
    start = BOOTSTRAP.index('MVN_REPO="${ROOT}/.build/m2"')
    section = BOOTSTRAP[start : BOOTSTRAP.index('log "building jmotif-gi')]
    script = (
        "set -euo pipefail\n"
        "log() { :; }\n"
        f"ROOT={shlex.quote(str(tmp_path))}\nJMOTIF_JAVA_DIR=$ROOT\n"
        'mvn() { ls "${ROOT}/.build/m2/net/seninp"; exit 7; }\n' + section
    )
    proc = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=False)
    assert proc.returncode == 7, proc.stderr
    assert proc.stdout.split() == ["hierarchical-clustering"]
