#!/usr/bin/env python3
"""Regenerate expect blocks in case JSON files from saxpy."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from case_lib import load_case, repo_root  # noqa: E402

sys.path.insert(0, str(ROOT / "drivers" / "python"))
from run_case import run_case  # noqa: E402


def main() -> int:
    case_paths = [
        p for p in sorted((repo_root() / "cases").glob("*.json"))
        if not p.name.startswith("bench_")
    ]
    for case_path in case_paths:
        case = load_case(case_path)
        if "xfail" in case:
            # The languages disagree on these, so saxpy's output is not the golden.
            print(f"skipped {case_path.name} (xfail)")
            continue
        result = run_case(case)
        if "discords" in result:
            case["expect"]["discords"] = result["discords"]
        if "sax_windows" in result and "sax_windows" in case["expect"]:
            # The driver emits every window; refresh only the pinned ones.
            words = {item["index"]: item["word"] for item in result["sax_windows"]}
            for item in case["expect"]["sax_windows"]:
                item["word"] = words[item["index"]]
        case["generated_by"] = "saxpy export_goldens.py"
        case_path.write_text(json.dumps(case, indent=2) + "\n", encoding="utf-8")
        print(f"updated {case_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
