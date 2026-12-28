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


_REPOS = (
    ("JMOTIF_JAVA", "SAX", "jmotif-java"),
    ("JMOTIF_GI", "GI", "GI"),
    ("SAX_VSM", "sax-vsm_classic", "sax-vsm_classic"),
    ("GRAMMARVIZ", "grammarviz2_src", "grammarviz2_src"),
    ("JMOTIF_R", "jmotif-R", "jmotif-R"),
    ("SAXPY", "saxpy", "saxpy"),
)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def _make_fake_bin(tmp_path: Path) -> Path:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir(exist_ok=True)
    for tool in ("java", "javac", "unzip", "R", "Rscript", "python3"):
        p = fake_bin / tool
        p.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        p.chmod(0o755)
    fake_mvn = fake_bin / "mvn"
    fake_mvn.write_text("#!/bin/sh\necho FAKE-MVN-STOP \"$@\" >&2\nexit 97\n", encoding="utf-8")
    fake_mvn.chmod(0o755)
    return fake_bin


def _make_seed_repo(root: Path, name: str) -> tuple[Path, str, str, str]:
    """Create a local seed repo with two pinned commits and a later master tip (so neither
    pin is master and offline clone/checkout work without network)."""
    seed = root / name
    seed.mkdir()
    _git(seed, "init", "-q", "-b", "master")
    _git(seed, "config", "user.name", "t")
    _git(seed, "config", "user.email", "t@example.invalid")
    (seed / "tracked.txt").write_text("orig\n", encoding="utf-8")
    _git(seed, "add", "tracked.txt")
    _git(seed, "commit", "-q", "-m", "first pinned commit")
    pin1_sha = _git(seed, "rev-parse", "HEAD")

    (seed / "second.txt").write_text("second\n", encoding="utf-8")
    _git(seed, "add", "second.txt")
    _git(seed, "commit", "-q", "-m", "second pinned commit")
    pin2_sha = _git(seed, "rev-parse", "HEAD")

    (seed / "master_only.txt").write_text("later\n", encoding="utf-8")
    _git(seed, "add", "master_only.txt")
    _git(seed, "commit", "-q", "-m", "later master commit")
    master_sha = _git(seed, "rev-parse", "HEAD")
    return seed, pin1_sha, pin2_sha, master_sha


def _write_scratch_scripts(scratch: Path, pin_shas: dict[str, str]) -> None:
    """Copy bootstrap.sh and pin_versions.env into scratch, replacing only the 40-hex default
    SHAs in pin_versions.env while preserving its exact assignment syntax."""
    (scratch / "scripts").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "scripts" / "bootstrap.sh", scratch / "scripts" / "bootstrap.sh")
    pin_text = (ROOT / "scripts" / "pin_versions.env").read_text(encoding="utf-8")
    for prefix, sha in pin_shas.items():
        var = f"{prefix}_REF"
        new_text, n = re.subn(
            rf"^({var}=.*)[0-9a-f]{{40}}(.*)$",
            rf"\g<1>{sha}\g<2>",
            pin_text,
            flags=re.MULTILINE,
        )
        assert n == 1, f"expected one {var} pin line in pin_versions.env"
        pin_text = new_text
    (scratch / "scripts" / "pin_versions.env").write_text(pin_text, encoding="utf-8")


@pytest.mark.parametrize("prefix", [r[0] for r in _REPOS])
@pytest.mark.parametrize(
    "exported, expect_override",
    [
        (None, False),
        ("", False),
        ("0123456789abcdef0123456789abcdef01234567", True),
    ],
    ids=["unset", "empty", "override"],
)
def test_pin_versions_honours_exported_ref_and_default(
    prefix: str, exported: str | None, expect_override: bool
):
    """Issue #26: every <NAME>_REF defaults to its 40-hex pin (when unset or empty) and
    honours a non-empty exported override."""
    pin_file = ROOT / "scripts" / "pin_versions.env"
    var = f"{prefix}_REF"
    match = re.search(
        rf"^{var}=.*([0-9a-f]{{40}})",
        pin_file.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert match is not None, f"missing 40-hex pin line for {var}"
    pinned_sha = match.group(1)

    env = {"PATH": "/usr/bin:/bin"}
    if exported is not None:
        env[var] = exported
    got = subprocess.run(
        ["bash", "-c", f"source {shlex.quote(str(pin_file))}; printf '%s\\n' \"${{{var}}}\""],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert got == (exported if expect_override else pinned_sha)


def test_bootstrap_leaves_all_six_user_working_copies_untouched(tmp_path: Path):
    """Issue #26: setting any of the six <NAME>_DIR to an existing checkout builds it as-is
    without detaching HEAD or discarding local edits/untracked files, and logs that REF is not
    applied. Each repo is cloned from a local seed containing the pin so before the fix
    bootstrap fetches and detaches HEAD instead of failing with git status 128."""
    origins_dir = tmp_path / "origins"
    origins_dir.mkdir()
    work_dir = tmp_path / "work"
    work_dir.mkdir()

    pin_shas: dict[str, str] = {}
    user_dirs: dict[str, str] = {}
    local_heads: dict[str, str] = {}

    for prefix, sibling, _checkout in _REPOS:
        seed, pin_sha, _pin2_sha, _master_sha = _make_seed_repo(origins_dir, sibling)
        pin_shas[prefix] = pin_sha
        wc = work_dir / sibling
        subprocess.run(["git", "clone", "--quiet", str(seed), str(wc)], check=True)
        _git(wc, "config", "user.name", "t")
        _git(wc, "config", "user.email", "t@example.invalid")
        # Branch from pin_sha with an empty commit and a modified tracked file + untracked file.
        # Before the fix, `git checkout <pin_sha>` succeeds and detaches HEAD to pin_sha.
        _git(wc, "checkout", "-q", "-b", "mywork", pin_sha)
        _git(wc, "commit", "-q", "--allow-empty", "-m", "local work")
        local_heads[prefix] = _git(wc, "rev-parse", "HEAD")
        (wc / "tracked.txt").write_text("local-edit\n", encoding="utf-8")
        (wc / "untracked.txt").write_text("keep\n", encoding="utf-8")
        user_dirs[f"{prefix}_DIR"] = str(wc)

    scratch = tmp_path / "conformance"
    _write_scratch_scripts(scratch, pin_shas)
    fake_bin = _make_fake_bin(tmp_path)

    proc = subprocess.run(
        ["bash", str(scratch / "scripts" / "bootstrap.sh")],
        env={"PATH": f"{fake_bin}:/usr/bin:/bin", **user_dirs},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 97, f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    assert "FAKE-MVN-STOP" in proc.stderr

    for prefix, sibling, _checkout in _REPOS:
        wc = work_dir / sibling
        assert _git(wc, "rev-parse", "--abbrev-ref", "HEAD") == "mywork", prefix
        assert _git(wc, "rev-parse", "HEAD") == local_heads[prefix], prefix
        assert (wc / "tracked.txt").read_text(encoding="utf-8") == "local-edit\n", prefix
        assert (wc / "untracked.txt").read_text(encoding="utf-8") == "keep\n", prefix
        assert f"{wc}" in proc.stdout and pin_shas[prefix] in proc.stdout, (prefix, proc.stdout)


def test_bootstrap_plain_run_clones_every_pin_and_missing_user_dir_clones(tmp_path: Path):
    """Plain bootstrap (no _DIR, no _REF) clones all six repos into .build/checkouts at each
    pinned commit (not master), updates existing .build/checkouts clones when pins move to a
    second non-master commit, and clones a missing <NAME>_DIR at that pin."""
    pin1_shas: dict[str, str] = {}
    pin2_shas: dict[str, str] = {}
    for prefix, sibling, _checkout in _REPOS:
        _seed, pin1_sha, pin2_sha, master_sha = _make_seed_repo(tmp_path, sibling)
        pin1_shas[prefix] = pin1_sha
        pin2_shas[prefix] = pin2_sha
        assert len({pin1_sha, pin2_sha, master_sha}) == 3

    scratch = tmp_path / "conformance"
    _write_scratch_scripts(scratch, pin1_shas)
    fake_bin = _make_fake_bin(tmp_path)

    # 1. Plain run: all six checkouts land in .build/checkouts/<dir> at their first pins.
    proc = subprocess.run(
        ["bash", str(scratch / "scripts" / "bootstrap.sh")],
        env={"PATH": f"{fake_bin}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 97, f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    assert "FAKE-MVN-STOP" in proc.stderr
    for prefix, _sibling, checkout in _REPOS:
        dest = scratch / ".build" / "checkouts" / checkout
        assert (dest / ".git").is_dir(), prefix
        assert _git(dest, "rev-parse", "HEAD") == pin1_shas[prefix], prefix
        assert _git(dest, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD", prefix

    # 2. Second run after pins move to a second non-master commit: existing .build/checkouts
    # clones check out the new pins (already present locally, no network) and a missing
    # <NAME>_DIR clones and checks out that pin rather than staying on master.
    _write_scratch_scripts(scratch, pin2_shas)
    missing_r = tmp_path / "fresh_jmotif_R"
    proc2 = subprocess.run(
        ["bash", str(scratch / "scripts" / "bootstrap.sh")],
        env={"PATH": f"{fake_bin}:/usr/bin:/bin", "JMOTIF_R_DIR": str(missing_r)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc2.returncode == 97, f"stdout:\n{proc2.stdout}\nstderr:\n{proc2.stderr}"
    for prefix, _sibling, checkout in _REPOS:
        if prefix == "JMOTIF_R":
            continue
        dest = scratch / ".build" / "checkouts" / checkout
        assert _git(dest, "rev-parse", "HEAD") == pin2_shas[prefix], prefix
        assert _git(dest, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD", prefix
    assert (missing_r / ".git").is_dir()
    assert _git(missing_r, "rev-parse", "HEAD") == pin2_shas["JMOTIF_R"]
    assert _git(missing_r, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"
