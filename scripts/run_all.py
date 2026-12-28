#!/usr/bin/env python3
"""Run every conformance case against every aligned implementation."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from case_lib import (  # noqa: E402
    IMPLS,
    case_errors,
    load_case,
    load_sax_string,
    repo_root,
    resolve_case_path,
)
from verify_output import (  # noqa: E402
    expects_consensus,
    rule_expansions_unchecked,
    verify,
    verify_consensus,
)


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"')
        # pin_versions.env writes NAME=${NAME:-default} so an exported value wins in
        # bash; resolve it the same way here instead of storing the literal text.
        m = re.fullmatch(r"\$\{(\w+):-(.*)\}", value)
        if m:
            value = os.environ.get(m.group(1)) or m.group(2)
        env[key.strip()] = value
    return env


def java_logging_arg(root: Path) -> str:
    """The JVM flag that points Logback at drivers/java/logback-drivers.xml (WARN, to stderr)."""
    return f"-Dlogback.configurationFile={root / 'drivers' / 'java' / 'logback-drivers.xml'}"


def java_rra_args(case: dict, root: Path) -> list[str]:
    params = case.get("params", {})
    args = [
        "java",
        java_logging_arg(root),
        "-cp",
        os.environ["JAVA_RRA_CLASSPATH"],
        "RRAConformanceRunner",
        "--repo-root",
        str(root),
        "--series",
        case["series"],
    ]
    start, end = case.get("slice", [0, None])
    args.extend(["--slice-start", str(start)])
    if end is not None:
        args.extend(["--slice-end", str(end)])
    args.extend(
        [
            "--window",
            str(params["window"]),
            "--paa",
            str(params["paa"]),
            "--alphabet",
            str(params["alphabet"]),
            "--num-discords",
            str(params["num_discords"]),
            "--threshold",
            str(params["threshold"]),
            "--nr-strategy",
            params["nr_strategy"],
            "--seed",
            str(params.get("seed", 0)),
        ]
    )
    if "grammar" in params:
        args.extend(["--grammar", params["grammar"]])
    return args


def java_saxvsm_args(case: dict, root: Path) -> list[str]:
    params = case.get("params", {})
    op = case["operation"]
    base = [
        "java",
        java_logging_arg(root),
        "-cp",
        os.environ["JAVA_SAXVSM_CLASSPATH"],
        "net.seninp.jmotif.SaxVSMConformanceRunner",
    ]
    if op == "saxvsm_cosine":
        args = [*base, "--operation", op]
        for label, bag in params["train_bags"].items():
            pairs = ",".join(f"{w}={int(c)}" for w, c in bag.items())
            args.extend(["--bag", f"{label}:{pairs}"])
        pairs = ",".join(f"{w}={int(c)}" for w, c in params["test_bag"].items())
        args.extend(["--test-bag", pairs])
        return args
    return [
        *base,
        "--repo-root",
        str(root),
        "--train",
        case["train"],
        "--test",
        case["test"],
        "--window",
        str(params["window"]),
        "--paa",
        str(params["paa"]),
        "--alphabet",
        str(params["alphabet"]),
        "--threshold",
        str(params["threshold"]),
        "--nr-strategy",
        params["nr_strategy"],
    ]


def java_args(case: dict, root: Path) -> list[str]:
    if case["operation"] in {"saxvsm_classify", "saxvsm_cosine"}:
        return java_saxvsm_args(case, root)
    if case["operation"] == "rra_discord":
        return java_rra_args(case, root)

    params = case.get("params", {})
    args = [
        "java",
        java_logging_arg(root),
        "-cp",
        os.environ["JMOTIF_JAVA_CLASSPATH"],
        "ConformanceRunner",
        case["operation"],
        "--repo-root",
        str(root),
    ]
    if case["operation"] in {"repair", "sequitur"}:
        args.extend(["--sax-string-file", case["sax_string_file"]])
        return args
    if case["operation"] == "interpolate_nan":
        # Double.parseDouble reads the same spellings as Python: NaN, Infinity, -Infinity.
        args.extend(["--values", ",".join(case["values"])])
        return args

    args.extend(["--series", case["series"]])
    start, end = case.get("slice", [0, None])
    args.extend(["--slice-start", str(start)])
    if end is not None:
        args.extend(["--slice-end", str(end)])
    if case["operation"] in {"discord_bruteforce", "discord_hotsax", "sax_via_window"}:
        args.extend(["--window", str(params["window"])])
    if case["operation"] in {"discord_hotsax", "sax_via_window"}:
        args.extend(["--paa", str(params["paa"]), "--alphabet", str(params["alphabet"])])
    if case["operation"] in {"discord_bruteforce", "discord_hotsax"}:
        args.extend(
            ["--num-discords", str(params["num_discords"]), "--threshold", str(params["threshold"])]
        )
    if case["operation"] == "sax_via_window":
        args.extend(["--threshold", str(params["threshold"]), "--nr-strategy", params["nr_strategy"]])
    if case["operation"] == "discord_hotsax":
        args.append("--nr-strategy")
        args.append(params["nr_strategy"])
    return args


def run_impl(name: str, case_path: Path, case: dict, root: Path) -> dict:
    env = os.environ.copy()
    env["JMOTIF_CONFORMANCE_ROOT"] = str(root)
    if name == "python":
        python_bin = env.get("PYTHON_BIN", sys.executable)
        cmd = [python_bin, str(root / "drivers/python/run_case.py"), str(case_path)]
    elif name == "r":
        cmd = ["Rscript", str(root / "drivers/r/run_case.R"), str(case_path)]
        if "R_LIBS_USER" in env:
            env["R_LIBS"] = env["R_LIBS_USER"]
    elif name == "java":
        cmd = java_args(case, root)
    else:
        raise ValueError(name)
    proc = subprocess.run(cmd, check=False, capture_output=True, text=True, env=env, cwd=root)
    if proc.returncode != 0:
        raise RuntimeError(
            f"{name} failed ({proc.returncode})\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"{name} stdout is not one JSON document\nstdout:\n{proc.stdout}\n"
            f"stderr:\n{proc.stderr}"
        ) from exc


@dataclass
class Tally:
    checks: int = 0
    passed: int = 0
    failed: int = 0
    xfailed: int = 0
    xpassed: int = 0  # checks listed in xfail.checks that passed
    xpass_fatal: int = 0  # of those, the ones in cases whose listed checks all ran
    skipped: int = 0  # (case, impl) pairs not run because the impl is not aligned

    def ok(self) -> bool:
        return self.checks > 0 and self.failed == 0 and self.xpass_fatal == 0

    def summary(self) -> str:
        text = (
            f"{self.checks} checks: {self.passed} passed, {self.failed} failed, "
            f"{self.xfailed} expected failures"
        )
        if self.xpassed:
            text += f", {self.xpassed} unexpected passes"
            if self.xpass_fatal < self.xpassed:
                text += f" ({self.xpassed - self.xpass_fatal} in partial runs, not failures)"
        if self.skipped:
            text += f"; {self.skipped} skipped (implementation not aligned)"
        return text


def run_cases(
    case_paths: list[Path],
    impls: list[str],
    root: Path,
    runner: Callable[[str, Path, dict, Path], dict] | None = None,
) -> Tally:
    """Run and verify every case; print one line per check and return the counts."""
    runner = runner or run_impl
    tally = Tally()
    for case_path in case_paths:
        case = load_case(case_path)
        name = case.get("id", case_path.name)
        problems = case_errors(case)
        if problems:
            # A malformed case is a failure even when it is marked xfail.
            tally.checks += 1
            tally.failed += 1
            print(f"CASE {name} ... ERROR (malformed case {case_path.name})")
            for err in problems:
                print(f"  {err}")
            continue
        xfail = case.get("xfail")
        expected = set(xfail["checks"]) if xfail else set()
        aligned = case["aligned"]
        attempted = [impl for impl in impls if impl in aligned]
        sax_input = (
            load_sax_string(case, root) if case["operation"] in {"repair", "sequitur"} else None
        )
        ran: list[str] = []
        xfailing: list[str] = []
        xpassing: list[str] = []

        def record(label: str, errors: list[str], note: str = "") -> None:
            # label is an implementation name or "consensus", as in xfail.checks
            tally.checks += 1
            ran.append(label)
            if label in expected and errors:
                tally.xfailed += 1
                xfailing.append(label)
                print("XFAIL")
            elif label in expected:
                tally.xpassed += 1
                xpassing.append(label)
                print("XPASS (listed in xfail.checks)")
            elif errors:
                tally.failed += 1
                print("FAIL")
            else:
                tally.passed += 1
                print(f"OK{note}")
            for err in errors:
                print(f"  {err}")

        results: dict[str, dict] = {}
        for impl in impls:
            if impl not in aligned:
                tally.skipped += 1
                print(f"CASE {name} IMPL {impl} ... SKIP (aligned: {', '.join(aligned)})")
                continue
            print(f"CASE {name} IMPL {impl} ... ", end="", flush=True)
            try:
                actual = runner(impl, case_path, case, root)
            except Exception as exc:  # noqa: BLE001
                record(impl, [str(exc)])
                continue
            results[impl] = actual
            note = " (per-rule expansions unchecked)" if rule_expansions_unchecked(case, impl) else ""
            record(impl, verify(actual, case, impl=impl, sax_input=sax_input), note)

        # Cross-language checks that compare implementations against each other.
        # Run whenever the case expects consensus and at least two aligned impls were
        # attempted, so a crashed/missing impl surfaces as a consensus FAIL rather than a
        # silent OK on the survivors.
        if expects_consensus(case) and len(attempted) > 1:
            print(f"CASE {name} CONSENSUS ... ", end="", flush=True)
            record("consensus", verify_consensus(results, case, attempted))

        if xfail and (xfailing or xpassing):
            line = f"CASE {name} XFAIL ({', '.join(xfail['findings'])}): "
            line += f"still failing {', '.join(xfailing) or 'nothing'}"
            if xpassing:
                line += f"; now passing {', '.join(xpassing)}"
                if expected <= set(ran):
                    # Strict: every listed check ran, so the list is out of date.
                    tally.xpass_fatal += len(xpassing)
                    line += " (remove from xfail.checks)"
                else:
                    line += " (partial run; not a failure)"
            print(line)
    return tally


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--impl",
        choices=[*IMPLS, "all"],
        default="all",
        help="implementation to run",
    )
    parser.add_argument(
        "--case", help="single case file, relative to the current directory or to cases/"
    )
    args = parser.parse_args()

    pin = load_env(ROOT / "scripts" / "pin_versions.env")
    local = load_env(ROOT / "scripts" / ".env.local")
    os.environ.update(pin)
    os.environ.update(local)
    if args.impl in {"java", "all"} and "JMOTIF_JAVA_CLASSPATH" not in os.environ:
        print("JMOTIF_JAVA_CLASSPATH is not set; run scripts/bootstrap.sh first", file=sys.stderr)
        return 2
    if args.impl in {"java", "all"} and "JAVA_SAXVSM_CLASSPATH" not in os.environ:
        print("JAVA_SAXVSM_CLASSPATH is not set; run scripts/bootstrap.sh first", file=sys.stderr)
        return 2
    if args.impl in {"java", "all"} and "JAVA_RRA_CLASSPATH" not in os.environ:
        print("JAVA_RRA_CLASSPATH is not set; run scripts/bootstrap.sh first", file=sys.stderr)
        return 2

    root = repo_root()
    if args.case:
        try:
            case_paths = [resolve_case_path(args.case, root)]
        except FileNotFoundError as exc:
            print(exc, file=sys.stderr)
            return 2
    else:
        case_paths = sorted(
            p for p in (root / "cases").glob("*.json") if not p.name.startswith("bench_")
        )
    impls = list(IMPLS) if args.impl == "all" else [args.impl]

    tally = run_cases(case_paths, impls, root)
    print(tally.summary())
    if tally.checks == 0:
        print("no checks ran: nothing was verified", file=sys.stderr)
    return 0 if tally.ok() else 1


if __name__ == "__main__":
    raise SystemExit(main())
