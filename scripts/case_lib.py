#!/usr/bin/env python3
"""Shared helpers for loading conformance cases and series."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from verify_output import expect_errors, expects_consensus

IMPLS = ("java", "r", "python")
OPERATIONS = {
    "discord_bruteforce",
    "discord_hotsax",
    "sax_via_window",
    "repair",
    "sequitur",
    "saxvsm_classify",
    "saxvsm_cosine",
    "rra_discord",
    "interpolate_nan",
}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_case(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def resolve_case_path(name: str | Path, root: Path | None = None) -> Path:
    """Absolute path of a case file given relative to the current directory or to cases/."""
    cases = (root or repo_root()) / "cases"
    path = Path(name)
    for candidate in (path, cases / path):
        if candidate.is_file():
            return candidate.resolve()
    raise FileNotFoundError(
        f"case file not found: {name} (looked in {Path.cwd()} and {cases})"
    )


def case_errors(case: Any) -> list[str]:
    """Structural problems that make a case unusable; [] when it can run."""
    if not isinstance(case, dict):
        return ["case is not a JSON object"]
    errors: list[str] = []
    if case.get("operation") not in OPERATIONS:
        errors.append(f"unknown operation {case.get('operation')!r}")
    aligned = case.get("aligned")
    if aligned is None:
        errors.append("aligned is missing")
    elif not isinstance(aligned, list) or not aligned:
        errors.append("aligned must be a non-empty list")
    else:
        unknown = [impl for impl in aligned if impl not in IMPLS]
        if unknown:
            errors.append(
                f"unknown implementation(s) in aligned: {', '.join(map(str, unknown))} "
                f"(expected {', '.join(IMPLS)})"
            )
    errors.extend(expect_errors(case.get("expect")))
    if "xfail" in case:
        errors.extend(_xfail_errors(case))
    return errors


def _xfail_errors(case: dict[str, Any]) -> list[str]:
    xfail = case["xfail"]
    shape = (
        'xfail must be {"reason": "<text>", "findings": ["<id>", ...], '
        '"checks": ["java" | "r" | "python" | "consensus", ...]}'
    )
    if (
        not isinstance(xfail, dict)
        or set(xfail) != {"reason", "findings", "checks"}
        or not isinstance(xfail["reason"], str)
        or not xfail["reason"].strip()
        or not isinstance(xfail["findings"], list)
        or not xfail["findings"]
        or not all(isinstance(f, str) and f for f in xfail["findings"])
        or not isinstance(xfail["checks"], list)
        or not xfail["checks"]
        or len(set(map(str, xfail["checks"]))) != len(xfail["checks"])
    ):
        return [shape]
    aligned = case.get("aligned") if isinstance(case.get("aligned"), list) else []
    errors = []
    for check in xfail["checks"]:
        if check == "consensus":
            if not expects_consensus(case):
                errors.append("xfail.checks lists consensus, but the case has no consensus check")
        elif check not in aligned:
            errors.append(f"xfail.checks lists {check!r}, which is not in aligned")
    return errors


def load_sax_string(case: dict[str, Any], root: Path) -> str:
    if "sax_string" in case:
        return case["sax_string"].strip()
    if "sax_string_file" not in case:
        raise KeyError("case requires sax_string or sax_string_file")
    text = (root / case["sax_string_file"]).read_text(encoding="utf-8").strip()
    return " ".join(text.split())


def load_series(case: dict[str, Any], root: Path) -> list[float]:
    series_path = root / case["series"]
    values: list[float] = []
    with series_path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            values.append(float(line.split(",")[0]))
    start, end = case.get("slice", [0, None])
    if end is None:
        end = len(values)
    return values[start:end]


def nr_strategy_python(value: str) -> str | None:
    if value.upper() == "NONE":
        return None
    return value.lower()


def nr_strategy_r(value: str) -> str:
    return value.lower()


def nr_strategy_java(value: str) -> str:
    return value.upper()


def load_ucr_data(path: Path) -> dict[str, list[list[float]]]:
    data: dict[str, list[list[float]]] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            parts = [p for p in line.replace(",", " ").split() if p]
            if not parts:
                continue
            label = parts[0]
            try:
                label = str(int(round(float(label))))
            except ValueError:
                pass
            values = [float(x) for x in parts[1:]]
            data.setdefault(label, []).append(values)
    return data
