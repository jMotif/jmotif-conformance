#!/usr/bin/env python3
"""Compare a driver result JSON object against a case expectation."""

from __future__ import annotations

import math
from typing import Any

from repair_lib import decompress_r0, expand_rule_strings, r0_no_repeated_digram

# expect keys that check one implementation's output (verify()).
CHECK_KEYS = {
    "r0_rule_string",
    "rules",
    "decompress_equals_input",
    "r0_no_repeated_digram",
    "accuracy",
    "error",
    "correct",
    "total",
    "discords",
    "sax_windows",
    "sax_window_count",
    "top_discord_contains_index",
    "hotsax_top_in_top_discord",
    "hotsax_top_position",
    "rra_overlaps_hotsax_window",
    "rra_ground_truth",
    "raises",
}
# expect keys that compare implementations with each other (verify_consensus()).
CONSENSUS_KEYS = {"rra_consensus_min_fraction", "sax_windows_agree"}
# expect keys that only tune another check.
MODIFIER_KEYS = {"tolerance", "rra_min_overlap_fraction", "top_discord_index_tolerance"}
BOOLEAN_KEYS = {
    "decompress_equals_input",
    "r0_no_repeated_digram",
    "hotsax_top_in_top_discord",
    "rra_overlaps_hotsax_window",
    "sax_windows_agree",
}
_NESTED_KEYS = {
    "tolerance": {"nn_distance", "accuracy"},
    "rra_ground_truth": {"start", "end", "min_overlap_fraction"},
    "raises": {"message_contains"},
}
_ITEM_KEYS = {
    "rules": {"rule_id", "rule_string", "expanded_rule_string"},
    "discords": {"position", "nn_distance"},
    "sax_windows": {"index", "word"},
}

# TODO: saxpy (saxpy/repair.py:298 at 8aa2b4c; no finding id yet) and jmotif-R (finding
# R-4; src/repair_rule.cpp:3-5 at dd3e7e8) report each rule k >= 1 with its own name as
# rule_string ("R1" -> "R1"), so the harness cannot expand those rules from right-hand
# sides. For these implementations verify() expands R0's rule_string one level, through
# each rule's expanded_rule_string, and compares that with the input; whether each rule's
# expansion follows from its right-hand side stays unchecked. Remove an implementation
# from this set once its library exposes right-hand sides.
RULE_NAMES_AS_RHS = {"python", "r"}

# The error type expect.raises requires per implementation. R has no invalid-argument
# class, so any R error type is accepted and the message check is the guard there.
RAISES_TYPES = {"java": "java.lang.IllegalArgumentException", "python": "ValueError"}


def _close(actual: float, expected: float, tol: float) -> bool:
    return math.isclose(actual, expected, rel_tol=0.0, abs_tol=tol)


def _overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> int:
    """Length of the intersection of two half-open intervals (0 if disjoint)."""
    return max(0, min(a_end, b_end) - max(a_start, b_start))


def expect_errors(expect: Any) -> list[str]:
    """Problems with an expect block itself: unknown keys, no checks, malformed values."""
    if not isinstance(expect, dict):
        return ["expect is not an object"]
    errors: list[str] = []
    known = CHECK_KEYS | CONSENSUS_KEYS | MODIFIER_KEYS
    unknown = sorted(set(expect) - known)
    if unknown:
        errors.append(f"unknown expect key(s): {', '.join(unknown)}")
    if not set(expect) & (CHECK_KEYS | CONSENSUS_KEYS):
        errors.append("expect block has no checks")
    for key in sorted(BOOLEAN_KEYS & set(expect)):
        if expect[key] is not True:
            errors.append(f"expect.{key} must be true (omit the key to skip the check)")
    for key, allowed in _NESTED_KEYS.items():
        value = expect.get(key)
        if isinstance(value, dict):
            extra = sorted(set(value) - allowed)
            if extra:
                errors.append(f"unknown key(s) in expect.{key}: {', '.join(extra)}")
    for key, allowed in _ITEM_KEYS.items():
        items = expect.get(key)
        for item in items if isinstance(items, list) else []:
            extra = sorted(set(item) - allowed) if isinstance(item, dict) else ["<not an object>"]
            if extra:
                errors.append(f"unknown key(s) in an expect.{key} item: {', '.join(extra)}")
    if "raises" in expect:
        raises = expect["raises"]
        if not (
            isinstance(raises, dict)
            and isinstance(raises.get("message_contains"), str)
            and raises["message_contains"].strip()
        ):
            errors.append('expect.raises must be {"message_contains": "<text>"}')
        others = sorted(set(expect) - {"raises"})
        if others:
            errors.append(f"expect.raises cannot be combined with: {', '.join(others)}")
    return errors


def rule_expansions_unchecked(case: dict[str, Any], impl: str | None) -> bool:
    """True when the round trip for this impl cannot check rules against right-hand sides."""
    return bool(case.get("expect", {}).get("decompress_equals_input")) and (
        impl in RULE_NAMES_AS_RHS
    )


def _r0_expansion_errors(actual: dict[str, Any], text: str | None) -> list[str]:
    """Expand R0's rule_string through each rule's expanded_rule_string (never R0's own)."""
    r0 = actual.get("r0_rule_string")
    rules = actual.get("rules")
    if not isinstance(r0, str) or not isinstance(rules, list):
        return ["missing r0_rule_string or rules for the R0 expansion"]
    by_id = {int(rule["rule_id"]): rule for rule in rules}
    missing = sorted(
        {tok for tok in r0.split() if tok[:1] == "R" and tok[1:].isdigit()}
        - {f"R{rid}" for rid in by_id if rid != 0}
    )
    if missing:
        return [f"R0 refers to rules missing from the output: {', '.join(missing[:5])}"]
    if text is not None and " ".join(decompress_r0(r0, by_id).split()) != text:
        return ["R0 expanded through the rules' expanded_rule_string != input"]
    return []


def _grammar_errors(actual: dict[str, Any], text: str | None) -> list[str]:
    """Expand the grammar from right-hand sides and compare it with the input and rules."""
    r0 = actual.get("r0_rule_string")
    rules = actual.get("rules")
    if not isinstance(r0, str) or not isinstance(rules, list):
        return ["missing r0_rule_string or rules for the grammar expansion"]
    try:
        expanded, by_rule = expand_rule_strings(r0, rules)
    except ValueError as exc:
        return [f"cannot expand the grammar from rule_string: {exc}"]
    errors: list[str] = []
    if text is not None and expanded != text:
        errors.append("R0 expanded through rule_string != input")
    bad = [
        rule["rule_id"]
        for rule in rules
        if rule["rule_id"] != 0
        and by_rule[rule["rule_id"]] != (rule.get("expanded_rule_string") or "").strip()
    ]
    if bad:
        errors.append(f"expanded_rule_string disagrees with rule_string for rule(s) {bad[:5]}")
    return errors


def _span_errors(
    top: dict[str, Any], ref_start: int, ref_end: int, ref_name: str, window: int, min_frac: float
) -> list[str]:
    """Overlap of the RRA span with a reference, measured against both of them.

    The overlap must be at least ``min_frac`` of the window (the span reaches the
    reference) and at least ``min_frac`` of the span's own length (the span is not
    much larger than the reference). Without the second bound a span over the whole
    series passes every check.
    """
    start, end = int(top["start"]), int(top["end"])
    if end <= start:
        return [f"RRA span [{start}, {end}) is empty"]
    ov = _overlap(start, end, ref_start, ref_end)
    errors = []
    if ov / window < min_frac:
        errors.append(
            f"RRA span [{start}, {end}) overlaps {ref_name} [{ref_start}, {ref_end}) "
            f"by {ov}/{window}={ov / window:.2f} of the window < {min_frac}"
        )
    if ov / (end - start) < min_frac:
        errors.append(
            f"RRA span [{start}, {end}) lies in {ref_name} [{ref_start}, {ref_end}) "
            f"by {ov}/{end - start}={ov / (end - start):.2f} of its length < {min_frac}"
        )
    return errors


def _brief(value: Any, limit: int = 200) -> str:
    text = repr(value)
    return text if len(text) <= limit else text[:limit] + "..."


def verify(
    actual: Any,
    case: dict[str, Any],
    impl: str | None = None,
    sax_input: str | None = None,
) -> list[str]:
    """Errors for one implementation's output; [] means every check passed.

    ``impl`` selects the RePair round-trip rule (see RULE_NAMES_AS_RHS).
    ``sax_input`` is the input string the harness loaded from the case itself.
    """
    expect = case["expect"]
    errors = expect_errors(expect)
    if errors:
        return errors

    # run_all passes whatever JSON the driver printed, so a broken driver can send a
    # list, a string or a malformed "raised"; report it instead of raising here, which
    # would stop the whole run.
    if not isinstance(actual, dict):
        return [f"driver output is not a JSON object: {_brief(actual)}"]

    # A driver reports the language's invalid-argument error (Java
    # IllegalArgumentException, Python ValueError, R error) as {"raised": {"type",
    # "message"}}; any other exception should crash the driver. The type is checked
    # here too, so a driver that catches more than it should still fails.
    raised = actual.get("raised")
    if raised is not None:
        if not (
            isinstance(raised, dict)
            and isinstance(raised.get("type"), str)
            and isinstance(raised.get("message"), str)
        ):
            return [f'"raised" is not {{"type": string, "message": string}}: {_brief(raised)}']
        kind, message = raised["type"], raised["message"]
    if "raises" in expect:
        want = expect["raises"]["message_contains"]
        if raised is None:
            return [f"expected an invalid-argument error mentioning {want!r}; got a result"]
        if impl in RAISES_TYPES and kind != RAISES_TYPES[impl]:
            return [f"{kind}: {message!r} is not {RAISES_TYPES[impl]}"]
        if want.lower() not in message.lower():
            return [f"{kind}: {message!r} does not mention {want!r}"]
        return []
    if raised is not None:
        return [f"raised {kind}: {message}"]

    if sax_input is not None and actual.get("input") != sax_input:
        errors.append("driver input != the case's SAX string")

    if "r0_rule_string" in expect:
        got = actual.get("r0_rule_string")
        if got != expect["r0_rule_string"]:
            errors.append(f"r0_rule_string {got!r} != {expect['r0_rule_string']!r}")

    if "rules" in expect:
        got = {item["rule_id"]: item for item in actual.get("rules", [])}
        for want in expect["rules"]:
            rid = want["rule_id"]
            rule = got.get(rid)
            if rule is None:
                errors.append(f"missing rule_id {rid}")
                continue
            if "expanded_rule_string" in want and rule.get("expanded_rule_string") != want[
                "expanded_rule_string"
            ]:
                errors.append(
                    f"rule {rid} expanded {rule.get('expanded_rule_string')!r} "
                    f"!= {want['expanded_rule_string']!r}"
                )
            if "rule_string" in want and rule.get("rule_string") != want["rule_string"]:
                errors.append(
                    f"rule {rid} rule_string {rule.get('rule_string')!r} "
                    f"!= {want['rule_string']!r}"
                )

    if expect.get("decompress_equals_input"):
        decompressed, text = actual.get("decompressed"), actual.get("input")
        if decompressed is None or text is None:
            errors.append("missing decompressed or input in output")
        elif decompressed != text:
            errors.append("decompressed string != input")
        reference = sax_input if sax_input is not None else text
        if impl in RULE_NAMES_AS_RHS:
            errors.extend(_r0_expansion_errors(actual, reference))
        else:
            errors.extend(_grammar_errors(actual, reference))

    if expect.get("r0_no_repeated_digram"):
        # Computed here from R0, not taken from the driver's own flag.
        r0 = actual.get("r0_rule_string")
        if not isinstance(r0, str):
            errors.append("missing r0_rule_string for the digram check")
        elif not r0_no_repeated_digram(r0):
            errors.append("R0 contains a repeated digram")

    tol = expect.get("tolerance", {}).get("accuracy", 1e-12)
    for key in ("accuracy", "error"):
        if key in expect:
            got = actual.get(key)
            if got is None or not _close(float(got), float(expect[key]), tol):
                errors.append(f"{key} {got!r} != {expect[key]!r} (tol={tol})")
    for key in ("correct", "total"):
        if key in expect and actual.get(key) != expect[key]:
            errors.append(f"{key} {actual.get(key)!r} != {expect[key]!r}")

    if "discords" in expect:
        tol = expect.get("tolerance", {}).get("nn_distance", 1e-6)
        got = actual.get("discords", [])
        want = expect["discords"]
        if len(got) != len(want):
            errors.append(f"discord count {len(got)} != {len(want)}")
            return errors
        for i, (g, w) in enumerate(zip(got, want, strict=True)):
            if g["position"] != w["position"]:
                errors.append(f"discord[{i}] position {g['position']} != {w['position']}")
            if not _close(float(g["nn_distance"]), float(w["nn_distance"]), tol):
                errors.append(
                    f"discord[{i}] distance {g['nn_distance']} != {w['nn_distance']} (tol={tol})"
                )

    if "sax_windows" in expect or "sax_window_count" in expect:
        windows = actual.get("sax_windows")
        if not isinstance(windows, list):
            errors.append("missing sax_windows in output")
            windows = []
        got = {item["index"]: item["word"] for item in windows}
        if len(got) != len(windows):
            errors.append("sax_windows repeats a window index")
        for item in expect.get("sax_windows", []):
            index = item["index"]
            word = got.get(index)
            if word != item["word"]:
                errors.append(f"sax index {index}: {word!r} != {item['word']!r}")
        if "sax_window_count" in expect and len(got) != expect["sax_window_count"]:
            errors.append(f"{len(got)} SAX windows != {expect['sax_window_count']}")

    if "top_discord_contains_index" in expect:
        idx = expect["top_discord_contains_index"]
        tol = int(expect.get("top_discord_index_tolerance", 0))
        top = actual.get("top_discord")
        if not top:
            errors.append("missing top_discord in output")
        else:
            start = int(top["start"]) - tol
            end = int(top["end"])
            if not (start <= idx < end):
                errors.append(
                    f"top discord [{top['start']}, {top['end']}) "
                    f"does not contain index {idx} (tol={tol})"
                )

    if expect.get("hotsax_top_in_top_discord"):
        top = actual.get("top_discord")
        hot = actual.get("hotsax_top_position")
        if top is None or hot is None:
            errors.append("missing top_discord or hotsax_top_position for cross-check")
        elif not (int(top["start"]) <= int(hot) < int(top["end"])):
            errors.append(
                f"hotsax position {hot} not in top discord [{top['start']}, {top['end']})"
            )

    if "hotsax_top_position" in expect:
        hot = actual.get("hotsax_top_position")
        if hot != expect["hotsax_top_position"]:
            errors.append(f"hotsax_top_position {hot!r} != {expect['hotsax_top_position']!r}")

    # RRA is tier-B: variable-length grammar-rule intervals, so exact spans are
    # not cross-checked. Instead we assert the top region lands where it should,
    # with a *substantial* overlap (a fraction of the window, not a single sample)
    # that is also a substantial part of the span itself.
    window = int(case.get("params", {}).get("window", 0))
    min_frac = float(expect.get("rra_min_overlap_fraction", 0.5))

    if expect.get("rra_overlaps_hotsax_window"):
        top = actual.get("top_discord")
        hot = actual.get("hotsax_top_position")
        if top is None or hot is None or window <= 0:
            errors.append("missing top_discord, hotsax_top_position, or window for overlap check")
        else:
            errors.extend(
                _span_errors(top, int(hot), int(hot) + window, "HOT-SAX window", window, min_frac)
            )

    if "rra_ground_truth" in expect:
        gt = expect["rra_ground_truth"]
        top = actual.get("top_discord")
        gt_frac = float(gt.get("min_overlap_fraction", min_frac))
        if top is None or window <= 0:
            errors.append("missing top_discord or window for ground-truth check")
        else:
            errors.extend(
                _span_errors(
                    top, int(gt["start"]), int(gt["end"]), "ground-truth region", window, gt_frac
                )
            )

    return errors


def expects_consensus(case: dict[str, Any]) -> bool:
    expect = case.get("expect")
    if not isinstance(expect, dict):
        return False
    return expect.get("rra_consensus_min_fraction") is not None or bool(
        expect.get("sax_windows_agree")
    )


def _rra_consensus(
    results: dict[str, dict[str, Any]], case: dict[str, Any], participants: list[str]
) -> list[str]:
    frac = float(case["expect"]["rra_consensus_min_fraction"])
    window = int(case.get("params", {}).get("window", 0))
    if window <= 0:
        return [f"consensus: window <= 0 ({window}), cannot compute overlap"]

    errors: list[str] = []
    spans: dict[str, dict[str, Any]] = {}
    for impl in participants:
        r = results.get(impl)
        top = r.get("top_discord") if isinstance(r, dict) else None
        if not isinstance(top, dict) or "start" not in top or "end" not in top:
            errors.append(f"consensus: missing/malformed top_discord for aligned impl '{impl}'")
            continue
        spans[impl] = top
    if errors:
        # cannot assert consensus unless every participating impl produced a span
        return errors

    impls = sorted(spans)
    for i in range(len(impls)):
        for j in range(i + 1, len(impls)):
            a, b = spans[impls[i]], spans[impls[j]]
            a_start, a_end = int(a["start"]), int(a["end"])
            b_start, b_end = int(b["start"]), int(b["end"])
            ov = _overlap(a_start, a_end, b_start, b_end)
            # Each span must also lie mostly inside the other, or one oversized span
            # agrees with everything.
            shares = [ov / window, ov / max(1, a_end - a_start), ov / max(1, b_end - b_start)]
            if min(shares) < frac:
                errors.append(
                    f"{impls[i]} [{a_start}, {a_end}) vs {impls[j]} [{b_start}, {b_end}) "
                    f"overlap {ov}: {shares[0]:.2f} of the window, {shares[1]:.2f} and "
                    f"{shares[2]:.2f} of the spans; need >= {frac}"
                )
    return errors


def _sax_consensus(results: dict[str, dict[str, Any]], participants: list[str]) -> list[str]:
    errors: list[str] = []
    maps: dict[str, dict[int, str]] = {}
    for impl in participants:
        r = results.get(impl)
        windows = r.get("sax_windows") if isinstance(r, dict) else None
        if not isinstance(windows, list):
            errors.append(f"consensus: missing sax_windows for aligned impl '{impl}'")
            continue
        maps[impl] = {int(item["index"]): item["word"] for item in windows}
    if errors:
        return errors

    impls = sorted(maps)
    for i in range(len(impls)):
        for j in range(i + 1, len(impls)):
            a, b = maps[impls[i]], maps[impls[j]]
            indices = sorted(set(a) | set(b))
            diff = [k for k in indices if a.get(k) != b.get(k)]
            if diff:
                shown = ", ".join(f"{k}: {a.get(k)!r} vs {b.get(k)!r}" for k in diff[:3])
                more = ", ..." if len(diff) > 3 else ""
                errors.append(
                    f"{impls[i]} vs {impls[j]}: {len(diff)} of {len(indices)} SAX windows "
                    f"differ ({shown}{more})"
                )
    return errors


def verify_consensus(
    results: dict[str, dict[str, Any]],
    case: dict[str, Any],
    attempted: list[str],
) -> list[str]:
    """Cross-language checks that need every aligned implementation's output.

    For RRA (tier-B) we require the top discord regions found by each language to
    mutually overlap by a fraction of the window and of each span, so agreement is
    asserted between implementations directly, not only against each one's own
    HOT-SAX anchor. For sax_via_window (``sax_windows_agree``) every window's word
    must be the same in every language.

    ``attempted`` is the list of implementations the harness actually ran for this
    case (aligned impls, filtered by any ``--impl`` selection). Consensus only
    applies when at least two of them ran; when it applies, EVERY participant must
    contribute well-formed output -- a missing or malformed result is a consensus
    failure, not a silent pass, so a partial run can never claim cross-language
    agreement.
    """
    expect = case.get("expect", {})
    aligned = case.get("aligned", attempted)
    participants = [impl for impl in attempted if impl in aligned]
    if len(participants) < 2:
        # cross-language consensus is not meaningful with fewer than two impls
        return []
    errors: list[str] = []
    if expect.get("rra_consensus_min_fraction") is not None:
        errors.extend(_rra_consensus(results, case, participants))
    if expect.get("sax_windows_agree"):
        errors.extend(_sax_consensus(results, participants))
    return errors
