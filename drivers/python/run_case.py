#!/usr/bin/env python3
"""Run one conformance case with the saxpy reference implementation."""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from case_lib import (  # noqa: E402
    load_case,
    load_sax_string,
    load_series,
    load_ucr_data,
    nr_strategy_python,
    repo_root,
    resolve_case_path,
)
from repair_lib import normalize_repair_output  # noqa: E402


def _run_grammar(sax_string: str, grammar_fn) -> dict:
    grammar = grammar_fn(sax_string)
    rules = []
    for rid in sorted(grammar.keys()):
        rule = grammar[rid]
        rules.append(
            {
                "rule_id": int(rid),
                "rule_string": rule.rule_string,
                "expanded_rule_string": rule.expanded_rule_string,
            }
        )
    return normalize_repair_output(
        {
            "input": sax_string,
            "r0_rule_string": grammar[0].rule_string,
            "rules": rules,
        }
    )


def run_repair(sax_string: str) -> dict:
    from saxpy.repair import str_to_repair_grammar

    return _run_grammar(sax_string, str_to_repair_grammar)


def run_sequitur(sax_string: str) -> dict:
    from saxpy.sequitur import str_to_sequitur_grammar

    return _run_grammar(sax_string, str_to_sequitur_grammar)


def double_bits(value: float) -> str:
    """The 64-bit IEEE pattern of a double as 16 hex digits, sign and NaN payload kept."""
    return struct.pack(">d", value).hex()


def run_interpolate_nan(values: list[str]) -> dict:
    import numpy as np
    from saxpy import interpolate_nan

    series = np.array([float(v) for v in values], dtype=float)
    imputed = interpolate_nan(series)
    return {
        "input_bits": [double_bits(float(v)) for v in series],
        "values_bits": [double_bits(float(v)) for v in imputed],
    }


def run_case(case: dict) -> dict:
    import numpy as np
    from saxpy.discord import find_discords_brute_force
    from saxpy.hotsax import find_discords_hotsax
    from saxpy.sax import sax_via_window

    op = case["operation"]
    params = dict(case.get("params", {}))
    if "threshold" in params:
        # A case may give the threshold as the string "Infinity" (JSON has no infinity).
        params["threshold"] = float(params["threshold"])

    if op == "interpolate_nan":
        return run_interpolate_nan(case["values"])

    if op == "repair":
        return run_repair(load_sax_string(case, repo_root()))

    if op == "sequitur":
        return run_sequitur(load_sax_string(case, repo_root()))

    if op == "saxvsm_cosine":
        from saxpy.saxvsm import bags_to_tfidf, cosine_distance

        tfidf = bags_to_tfidf(params["train_bags"])
        dists = cosine_distance(tfidf, params["test_bag"])
        return {"cosines": {cls: 1.0 - float(dists[cls]) for cls in sorted(dists)}}

    if op == "saxvsm_classify":
        from saxpy.saxvsm import classify_series, train_tfidf

        train = {
            label: [np.asarray(series, dtype=float) for series in series_list]
            for label, series_list in load_ucr_data(repo_root() / case["train"]).items()
        }
        test = load_ucr_data(repo_root() / case["test"])
        tfidf = train_tfidf(
            train,
            params["window"],
            params["paa"],
            params["alphabet"],
            nr_strategy=nr_strategy_python(params["nr_strategy"]),
            znorm_threshold=params["threshold"],
        )
        correct = 0
        total = 0
        for true_label, series_list in test.items():
            for series in series_list:
                total += 1
                predicted = classify_series(
                    np.asarray(series, dtype=float),
                    tfidf,
                    params["window"],
                    params["paa"],
                    params["alphabet"],
                    nr_strategy=nr_strategy_python(params["nr_strategy"]),
                    znorm_threshold=params["threshold"],
                )
                if predicted == true_label:
                    correct += 1
        accuracy = correct / total if total else 0.0
        return {
            "accuracy": accuracy,
            "error": 1.0 - accuracy,
            "correct": correct,
            "total": total,
        }

    if op == "rra_discord":
        from saxpy.hotsax import find_discords_hotsax
        from saxpy.rra import find_discords_rra

        series = np.asarray(load_series(case, repo_root()), dtype=float)
        discords = find_discords_rra(
            series,
            params["window"],
            params["paa"],
            params["alphabet"],
            nr_strategy=nr_strategy_python(params["nr_strategy"]),
            znorm_threshold=params["threshold"],
            num_discords=params["num_discords"],
            random_state=params.get("seed", 0),
            grammar=params.get("grammar", "repair"),
        )
        hot = find_discords_hotsax(
            series,
            win_size=params["window"],
            num_discords=1,
            paa_size=params["paa"],
            alphabet_size=params["alphabet"],
            znorm_threshold=params["threshold"],
        )
        # No discord is a valid answer (a repeated pattern); the checks that need
        # top_discord or hotsax_top_position fail when they are missing.
        result: dict = {
            "rra_discords": [{"start": int(d.start), "end": int(d.end)} for d in discords]
        }
        if discords:
            result["top_discord"] = result["rra_discords"][0]
        if hot:
            result["hotsax_top_position"] = int(hot[0][0])
        return result

    series = np.asarray(load_series(case, repo_root()), dtype=float)

    if op == "discord_bruteforce":
        rows = find_discords_brute_force(
            series,
            params["window"],
            params["num_discords"],
            znorm_threshold=params["threshold"],
        )
        return {
            "discords": [
                {"position": int(pos), "nn_distance": float(dist)} for pos, dist in rows
            ]
        }

    if op == "discord_hotsax":
        rows = find_discords_hotsax(
            series,
            win_size=params["window"],
            num_discords=params["num_discords"],
            paa_size=params["paa"],
            alphabet_size=params["alphabet"],
            znorm_threshold=params["threshold"],
        )
        return {
            "discords": [
                {"position": int(pos), "nn_distance": float(dist)} for pos, dist in rows
            ]
        }

    if op == "sax_via_window":
        sax = sax_via_window(
            series,
            win_size=params["window"],
            paa_size=params["paa"],
            alphabet_size=params["alphabet"],
            nr_strategy=nr_strategy_python(params["nr_strategy"]),
            znorm_threshold=params["threshold"],
        )
        by_index = {int(index): word for word, indices in sax.items() for index in indices}
        return {"sax_windows": [{"index": i, "word": by_index[i]} for i in sorted(by_index)]}

    raise ValueError(f"unsupported operation: {op}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("case_file", help="case file, relative to the current directory or to cases/")
    args = parser.parse_args()
    try:
        case = load_case(resolve_case_path(args.case_file))
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 2
    try:
        result = run_case(case)
    except ValueError as exc:
        # The invalid-argument error; verify_output.py checks it against expect.raises.
        result = {"raised": {"type": type(exc).__name__, "message": str(exc)}}
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
