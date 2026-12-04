#!/usr/bin/env python3
"""Shared RePair helpers for conformance drivers and verification."""

from __future__ import annotations

from collections import Counter
from typing import Any


def decompress_r0(r0_rule_string: str, rules_by_id: dict[int, dict[str, str]]) -> str:
    """Expand R0 using each rule's expanded_rule_string."""
    text = r0_rule_string
    while "R" in text:
        tokens = text.split(" ")
        out: list[str] = []
        changed = False
        for tok in tokens:
            if tok.startswith("R") and tok[1:].isdigit():
                rid = int(tok[1:])
                rule = rules_by_id.get(rid)
                if rule is not None and rid != 0:
                    out.append(rule["expanded_rule_string"])
                    changed = True
                    continue
            out.append(tok)
        new_text = " ".join(out)
        if new_text == text:
            break
        text = new_text
        if not changed:
            break
    return text


def expand_rule_strings(
    r0_rule_string: str, rules: list[dict[str, Any]]
) -> tuple[str, dict[int, str]]:
    """Expand R0 through each rule's right-hand side (rule_string).

    Unlike decompress_r0, this never reads a library's expanded_rule_string, so the
    result is the harness's own expansion of the grammar. Returns the expanded R0 and
    the expansion of every rule k >= 1. Raises ValueError when a rule refers to itself
    (directly or through other rules) or to a rule the output does not contain.
    """
    rhs = {int(r["rule_id"]): str(r.get("rule_string", "")).split() for r in rules}
    rhs.pop(0, None)
    done: dict[int, list[str]] = {}

    def expand(rid: int, path: tuple[int, ...]) -> list[str]:
        if rid in done:
            return done[rid]
        if rid in path:
            raise ValueError(f"rule R{rid} refers to itself")
        if rid not in rhs:
            raise ValueError(f"R{rid} is not a rule in the output")
        out: list[str] = []
        for tok in rhs[rid]:
            out.extend(expand(int(tok[1:]), path + (rid,)) if _is_rule(tok) else [tok])
        done[rid] = out
        return out

    r0: list[str] = []
    for tok in r0_rule_string.split():
        r0.extend(expand(int(tok[1:]), ()) if _is_rule(tok) else [tok])
    return " ".join(r0), {rid: " ".join(expand(rid, ())) for rid in rhs}


def _is_rule(token: str) -> bool:
    return token.startswith("R") and token[1:].isdigit()


def r0_no_repeated_digram(r0_rule_string: str) -> bool:
    tokens = r0_rule_string.split()
    if len(tokens) < 2:
        return True
    counts = Counter((tokens[i], tokens[i + 1]) for i in range(len(tokens) - 1))
    return all(count <= 1 for count in counts.values())


def normalize_repair_output(payload: dict[str, Any]) -> dict[str, Any]:
    """Ensure rules are sorted and derived fields are present."""
    rules = sorted(payload.get("rules", []), key=lambda item: item["rule_id"])
    rules_by_id = {item["rule_id"]: item for item in rules}
    r0 = rules_by_id.get(0, {})
    r0_rule_string = payload.get("r0_rule_string", r0.get("rule_string", "")).strip()
    input_text = payload["input"].strip()
    decompressed = payload.get("decompressed")
    if decompressed is None:
        decompressed = r0.get("expanded_rule_string") or decompress_r0(r0_rule_string, rules_by_id)
    decompressed = decompressed.strip()
    return {
        "input": input_text,
        "r0_rule_string": r0_rule_string,
        "rules": rules,
        "decompressed": decompressed,
        "r0_no_repeated_digram": payload.get(
            "r0_no_repeated_digram", r0_no_repeated_digram(r0_rule_string)
        ),
    }
