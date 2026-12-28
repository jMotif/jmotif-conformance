"""Unit tests for the RRA tier-B checks in scripts/verify_output.py.

These exercise the interval math and the cross-language consensus rules directly,
without needing a bootstrapped Java/R/Python stack, so a regression in the harness
logic is caught fast (the full run_all suite still validates end-to-end).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_output  # noqa: E402
from verify_output import _overlap, rule_expansions_unchecked, verify, verify_consensus  # noqa: E402


def _rra_case(window: int = 100) -> dict:
    return {
        "params": {"window": window},
        "aligned": ["java", "r", "python"],
        "expect": {
            "rra_overlaps_hotsax_window": True,
            "rra_min_overlap_fraction": 0.5,
            "rra_ground_truth": {"start": 400, "end": 560},
            "rra_consensus_min_fraction": 0.5,
        },
    }


def _span(start: int, end: int) -> dict:
    return {"top_discord": {"start": start, "end": end}, "hotsax_top_position": 430}


# --- _overlap (half-open intervals) -------------------------------------------------


def test_overlap_basic():
    assert _overlap(0, 10, 5, 15) == 5
    assert _overlap(430, 531, 430, 530) == 100


def test_overlap_disjoint_and_adjacent():
    assert _overlap(0, 10, 10, 20) == 0  # adjacent, half-open -> no overlap
    assert _overlap(0, 10, 20, 30) == 0
    assert _overlap(30, 40, 0, 10) == 0


# --- verify(): per-impl RRA region checks -------------------------------------------


def test_verify_rra_pass():
    case = _rra_case()
    # span [430,531): hotsax window [430,530) overlap 100/100; GT [400,560) overlap 101/100
    assert verify(_span(430, 531), case) == []


def test_verify_rra_hotsax_below_threshold_fails():
    case = _rra_case()
    # only 40 of the window overlaps the hotsax window [430,530)
    errs = verify({"top_discord": {"start": 490, "end": 800}, "hotsax_top_position": 430}, case)
    assert any("HOT-SAX" in e for e in errs), errs


def test_verify_rra_ground_truth_miss_fails():
    case = _rra_case()
    # far away from GT [400,560) and from hotsax window
    errs = verify({"top_discord": {"start": 2000, "end": 2101}, "hotsax_top_position": 2000}, case)
    assert any("ground-truth" in e for e in errs), errs


# --- verify_consensus(): cross-language rules ---------------------------------------


def test_consensus_all_present_ok():
    case = _rra_case()
    results = {"java": _span(431, 532), "r": _span(430, 531), "python": _span(430, 531)}
    assert verify_consensus(results, case, ["java", "r", "python"]) == []


def test_consensus_missing_aligned_impl_fails():
    """A partial run must NOT silently pass on the survivors."""
    case = _rra_case()
    results = {"r": _span(430, 531), "python": _span(430, 531)}  # java missing
    errs = verify_consensus(results, case, ["java", "r", "python"])
    assert any("missing/malformed" in e and "java" in e for e in errs), errs


def test_consensus_single_impl_skipped():
    """With <2 aligned impls attempted, cross-language consensus does not apply."""
    case = _rra_case()
    assert verify_consensus({"java": _span(430, 531)}, case, ["java"]) == []


def test_consensus_malformed_span_reports_error_no_crash():
    case = _rra_case()
    results = {
        "java": {"top_discord": {"start": 430}},  # missing 'end'
        "r": _span(430, 531),
        "python": _span(430, 531),
    }
    errs = verify_consensus(results, case, ["java", "r", "python"])
    assert any("missing/malformed" in e for e in errs), errs


def test_consensus_divergent_regions_fail():
    case = _rra_case()
    results = {
        "java": _span(2000, 2100),  # different region
        "r": _span(430, 531),
        "python": _span(430, 531),
    }
    errs = verify_consensus(results, case, ["java", "r", "python"])
    assert any("overlap" in e for e in errs), errs


def test_consensus_absent_when_key_unset():
    case = _rra_case()
    del case["expect"]["rra_consensus_min_fraction"]
    results = {"java": _span(2000, 2100), "r": _span(430, 531), "python": _span(430, 531)}
    assert verify_consensus(results, case, ["java", "r", "python"]) == []


def test_consensus_case_aligned_to_two_langs_ok():
    """A case aligned to only two languages checks consensus across exactly those two."""
    case = _rra_case()
    case["aligned"] = ["r", "python"]
    results = {"r": _span(430, 531), "python": _span(431, 532)}
    assert verify_consensus(results, case, ["r", "python"]) == []


def test_consensus_window_zero_reports_error():
    """A non-positive window is a misconfiguration and must fail loudly, not skip."""
    case = _rra_case(window=0)
    results = {"java": _span(430, 531), "r": _span(430, 531), "python": _span(430, 531)}
    errs = verify_consensus(results, case, ["java", "r", "python"])
    assert any("window" in e for e in errs), errs


# --- CONF-1: the RRA span is bounded, not only the overlap ---------------------------


def test_verify_rra_whole_series_span_fails():
    """A span over the whole series overlaps everything; it must not pass."""
    case = _rra_case()
    errs = verify(_span(0, 2299), case)
    assert any("HOT-SAX" in e and "of its length" in e for e in errs), errs
    assert any("ground-truth" in e and "of its length" in e for e in errs), errs


def test_verify_rra_oversized_span_fails_even_when_it_covers_the_anchor():
    case = _rra_case()
    # [400, 640) holds the HOT-SAX window [430, 530) and the GT, but 240 points long:
    # 100/240 = 0.42 of the span lies in the HOT-SAX window.
    errs = verify(_span(400, 640), case)
    assert any("HOT-SAX" in e and "100/240" in e for e in errs), errs


def test_verify_rra_short_span_below_window_bound_fails():
    """A span wholly inside the reference (100% of its own length) still fails if its
    overlap is below min_frac of the window (catches removing or relaxing the window bound)."""
    # window=100, min_frac=0.5: ov=49 -> 49/100=0.49 < 0.5, while 49/49=1.0 >= 0.5.
    errs = verify(_span(430, 479), _rra_case(window=100))
    assert any("HOT-SAX" in e and "49/100" in e and "of the window" in e for e in errs), errs
    assert any("ground-truth" in e and "49/100" in e and "of the window" in e for e in errs), errs
    assert not any("of its length" in e for e in errs), errs
    # window=99, min_frac=0.5: ov=49 -> 49/99 < 0.5 (while 49/(99-1)=0.5 would pass).
    errs99 = verify(_span(430, 479), _rra_case(window=99))
    assert any("HOT-SAX" in e and "49/99" in e and "of the window" in e for e in errs99), errs99


def test_verify_rra_short_span_at_exact_window_bound_passes():
    """A span wholly inside the reference with overlap == min_frac * window passes
    (catches tightening the window bound by 1 or changing < to <=)."""
    # window=100, min_frac=0.5: ov=50 -> 50/100=0.50 >= 0.5 and 50/50=1.0 >= 0.5.
    assert verify(_span(430, 480), _rra_case(window=100)) == []


def test_consensus_one_whole_series_span_fails():
    case = _rra_case()
    results = {"java": _span(0, 2299), "r": _span(430, 530), "python": _span(425, 540)}
    errs = verify_consensus(results, case, ["java", "r", "python"])
    assert len(errs) == 2 and all("java [0, 2299)" in e for e in errs), errs


def test_consensus_all_whole_series_spans_fail():
    case = _rra_case()
    results = {impl: _span(0, 2299) for impl in ("java", "r", "python")}
    # they agree with each other, but each fails its own region checks
    for impl, out in results.items():
        assert verify(out, case), impl


def test_verify_rra_pinned_spans_at_the_pins_pass():
    """Spans the drivers report at the current pins (w=100) still pass."""
    case = _rra_case()
    assert verify(_span(431, 532), case) == []
    assert verify(_span(430, 531), case) == []


# --- CONF-30: the HOT-SAX anchor is pinned -------------------------------------------


def test_verify_hotsax_top_position_pinned():
    case = _rra_case()
    case["expect"]["hotsax_top_position"] = 430
    assert verify(_span(430, 531), case) == []
    moved = {"top_discord": {"start": 1800, "end": 1901}, "hotsax_top_position": 1800}
    errs = verify(moved, case)
    assert any("hotsax_top_position 1800 != 430" in e for e in errs), errs


# --- top_discord: an exact RRA span --------------------------------------------------


def _exact_case() -> dict:
    return {"params": {"window": 30}, "aligned": ["java"],
            "expect": {"top_discord": {"start": 268, "end": 300}}}


def test_verify_top_discord_exact_span_passes():
    assert verify(_span(268, 300), _exact_case()) == []


def test_verify_top_discord_other_span_fails():
    # one end moved, a span of the same length shifted, and start and end swapped
    for start, end in ((267, 300), (269, 300), (268, 299), (268, 301), (262, 300), (270, 302),
                       (238, 270), (300, 268)):
        errs = verify(_span(start, end), _exact_case())
        assert errs == [f"top discord [{start}, {end}) != [268, 300)"], (start, end, errs)


def test_verify_top_discord_missing_fails():
    assert verify({"rra_discords": []}, _exact_case()) == ["missing top_discord in output"]


def test_verify_top_discord_malformed_fails_instead_of_raising():
    for bad in ([268, 300], {"start": "268", "end": 300}, {"start": 268, "end": True},
                {"begin": 268, "end": 300}, {"start": 268.0, "end": 300},
                {"start": 268, "end": 300.0}, {"start": "268", "end": "300"}, {}):
        errs = verify({"top_discord": bad}, _exact_case())
        assert errs == [f"malformed top_discord: {bad!r}"], (bad, errs)


def test_verify_top_discord_unknown_nested_key_fails():
    # min_overlap_fraction is allowed in rra_ground_truth, not here
    for key, value in (("rule_id", 0), ("min_overlap_fraction", 0.5)):
        case = _exact_case()
        case["expect"]["top_discord"][key] = value
        errs = verify(_span(268, 300), case)
        assert errs == [f"unknown key(s) in expect.top_discord: {key}"], errs


def test_verify_top_discord_checked_with_other_keys():
    """The span is checked next to other keys, and after another check has failed."""
    case = _exact_case()
    case["expect"]["hotsax_top_position"] = 267
    errs = verify({"top_discord": {"start": 262, "end": 300}, "hotsax_top_position": 267}, case)
    assert errs == ["top discord [262, 300) != [268, 300)"], errs
    case["expect"]["rra_discord_count"] = 2
    errs = verify({"top_discord": {"start": 262, "end": 300}, "hotsax_top_position": 267,
                   "rra_discords": [{"start": 262, "end": 300}]}, case)
    assert "top discord [262, 300) != [268, 300)" in errs and len(errs) == 2, errs


def test_verify_top_discord_reads_top_discord_not_the_first_rra_discord():
    out = {"rra_discords": [{"start": 268, "end": 300}], "top_discord": {"start": 262, "end": 300}}
    assert verify(out, _exact_case()) == ["top discord [262, 300) != [268, 300)"]


# --- CONF-4: unknown or empty expect blocks ------------------------------------------


def test_verify_unknown_expect_key_fails():
    case = {"params": {}, "expect": {"discord": [{"position": 1, "nn_distance": 1.0}]}}
    errs = verify({"discords": []}, case)
    assert any("unknown expect key(s): discord" in e for e in errs), errs


def test_verify_empty_expect_fails():
    assert any("no checks" in e for e in verify({}, {"params": {}, "expect": {}}))


def test_verify_expect_with_only_modifiers_fails():
    case = {"params": {}, "expect": {"tolerance": {"nn_distance": 1e-6}}}
    assert any("no checks" in e for e in verify({}, case))


def test_verify_false_boolean_check_fails():
    case = {"params": {}, "expect": {"decompress_equals_input": False}}
    errs = verify({}, case)
    assert any("must be true" in e for e in errs), errs


def test_verify_unknown_nested_key_fails():
    case = {"params": {}, "expect": {"rules": [{"rule_id": 1, "expanded_rul_string": "a b"}]}}
    errs = verify({"rules": [{"rule_id": 1}]}, case)
    assert any("expanded_rul_string" in e for e in errs), errs


def test_verify_saxvsm_correct_total_checked_without_accuracy():
    case = {"params": {}, "expect": {"correct": 900, "total": 900}}
    errs = verify({"correct": 899, "total": 900}, case)
    assert errs == ["correct 899 != 900"], errs


# --- CONF-2: RePair round trip ---------------------------------------------------------


def _repair_case() -> dict:
    return {
        "params": {},
        "expect": {
            "r0_rule_string": "R1 R1",
            "decompress_equals_input": True,
            "r0_no_repeated_digram": True,
        },
    }


def _repair_out(r1_rhs: str, r1_expanded: str, rule_string_is_name: bool = False) -> dict:
    return {
        "input": "a b a b",
        "r0_rule_string": "R1 R1",
        "decompressed": "a b a b",
        "rules": [
            {"rule_id": 0, "rule_string": "R1 R1", "expanded_rule_string": "a b a b"},
            {
                "rule_id": 1,
                "rule_string": "R1" if rule_string_is_name else r1_rhs,
                "expanded_rule_string": r1_expanded,
            },
        ],
    }


def test_repair_java_right_grammar_passes():
    assert verify(_repair_out("a b", "a b"), _repair_case(), impl="java") == []


def test_repair_java_wrong_grammar_fails():
    """R1 = 'a c' expands to 'a c a c', although the driver reports 'a b a b'."""
    errs = verify(_repair_out("a c", "a c"), _repair_case(), impl="java")
    assert "R0 expanded through rule_string != input" in errs, errs


def test_repair_java_rule_expansion_disagreeing_with_rhs_fails():
    errs = verify(_repair_out("a b", "a c"), _repair_case(), impl="java")
    assert any("disagrees with rule_string for rule(s) [1]" in e for e in errs), errs


def test_repair_java_self_named_rule_cannot_be_expanded():
    errs = verify(_repair_out("", "a b", rule_string_is_name=True), _repair_case(), impl="java")
    assert any("refers to itself" in e for e in errs), errs


def test_repair_r_and_python_check_rule_right_hand_sides():
    """Issue #27: both jmotif-R and saxpy at the current pins return right-hand sides,
    so verify() must check per-rule expansions for them too."""
    case = _repair_case()
    for impl in ("r", "python"):
        assert not rule_expansions_unchecked(case, impl), impl
        errs_self = verify(_repair_out("", "a b", rule_string_is_name=True), case, impl=impl)
        assert any("refers to itself" in e for e in errs_self), (impl, errs_self)
        errs_rhs = verify(_repair_out("a b", "a c"), case, impl=impl)
        assert any("disagrees with rule_string for rule(s) [1]" in e for e in errs_rhs), (
            impl,
            errs_rhs,
        )


def test_repair_legacy_r0_expansion_passes(monkeypatch):
    """For an impl listed in RULE_NAMES_AS_RHS, R0 expands via expanded_rule_string."""
    monkeypatch.setattr(verify_output, "RULE_NAMES_AS_RHS", {"legacy"})
    out = _repair_out("", "a b", rule_string_is_name=True)
    assert verify(out, _repair_case(), impl="legacy") == []


def test_repair_legacy_wrong_rule_expansion_fails(monkeypatch):
    """R0 'R1 R1' with R1 expanding to 'a c' gives 'a c a c', not the input."""
    monkeypatch.setattr(verify_output, "RULE_NAMES_AS_RHS", {"legacy"})
    out = _repair_out("", "a c", rule_string_is_name=True)
    errs = verify(out, _repair_case(), impl="legacy", sax_input="a b a b")
    assert errs == ["R0 expanded through the rules' expanded_rule_string != input"], errs


def test_repair_legacy_wrong_r0_fails(monkeypatch):
    """A wrong R0 fails even though the library's own R0 expansion equals the input."""
    monkeypatch.setattr(verify_output, "RULE_NAMES_AS_RHS", {"legacy"})
    out = _repair_out("", "a b", rule_string_is_name=True)
    out["r0_rule_string"] = out["rules"][0]["rule_string"] = "R1 a b"
    case = {"params": {}, "expect": {"decompress_equals_input": True}}
    assert verify(out, case, impl="legacy") == []  # 'a b a b' again: still the input
    out["r0_rule_string"] = "R1 R2"
    errs = verify(out, case, impl="legacy")
    assert errs == ["R0 refers to rules missing from the output: R2"], errs


def test_repair_missing_fields_fail():
    """None == None must not pass the round trip."""
    errs = verify({"r0_rule_string": "R1 R1"}, _repair_case(), impl="python")
    assert "missing decompressed or input in output" in errs, errs


def test_repair_digram_check_runs_on_java_output_with_rule_names():
    out = _repair_out("a b", "a b")
    out["r0_rule_string"] = out["rules"][0]["rule_string"] = "R1 R1 R1 R1"
    case = {"params": {}, "expect": {"r0_no_repeated_digram": True}}
    assert verify(out, case, impl="java") == ["R0 contains a repeated digram"]


def test_r0_no_repeated_digram_allows_overlapping_triple_run():
    """Issue #25: 'a a a' has only overlapping pairs; distinct and non-overlapping repeats fail."""
    case = {"params": {}, "expect": {"r0_no_repeated_digram": True}}
    assert verify({"r0_rule_string": "a a a"}, case) == []
    assert verify({"r0_rule_string": "a a a a"}, case) == ["R0 contains a repeated digram"]
    assert verify({"r0_rule_string": "a a b a a"}, case) == ["R0 contains a repeated digram"]
    assert verify({"r0_rule_string": "a b a b"}, case) == ["R0 contains a repeated digram"]
    assert verify({"r0_rule_string": "a b c a b"}, case) == ["R0 contains a repeated digram"]


def test_repair_driver_input_must_match_case_input():
    errs = verify(_repair_out("a b", "a b"), _repair_case(), impl="java", sax_input="a b a c")
    assert "driver input != the case's SAX string" in errs, errs


# --- CONF-3: every SAX window ----------------------------------------------------------


def _sax_case() -> dict:
    return {
        "params": {"window": 6},
        "aligned": ["java", "r", "python"],
        "expect": {
            "sax_windows": [{"index": 0, "word": "cca"}, {"index": 4, "word": "acc"}],
            "sax_window_count": 5,
            "sax_windows_agree": True,
        },
    }


def _windows(words: str) -> dict:
    return {"sax_windows": [{"index": i, "word": w} for i, w in enumerate(words.split())]}


def test_sax_all_windows_pass():
    assert verify(_windows("cca bbb bbb abc acc"), _sax_case()) == []


def test_sax_missing_last_window_fails():
    errs = verify(_windows("cca bbb bbb abc"), _sax_case())
    assert "sax index 4: None != 'acc'" in errs and "4 SAX windows != 5" in errs, errs


def test_sax_consensus_compares_unpinned_windows():
    case = _sax_case()
    results = {
        "java": _windows("cca bbb bbb abc acc"),
        "r": _windows("cca bbb ccc abc acc"),
        "python": _windows("cca bbb bbb abc acc"),
    }
    errs = verify_consensus(results, case, ["java", "r", "python"])
    assert errs == [
        "java vs r: 1 of 5 SAX windows differ (2: 'bbb' vs 'ccc')",
        "python vs r: 1 of 5 SAX windows differ (2: 'bbb' vs 'ccc')",
    ], errs


def test_sax_consensus_missing_output_fails():
    results = {"java": _windows("cca bbb bbb abc acc"), "r": {}, "python": _windows("cca")}
    errs = verify_consensus(results, _sax_case(), ["java", "r", "python"])
    assert any("missing sax_windows" in e and "'r'" in e for e in errs), errs


# --- discord checks -------------------------------------------------------------------


def _discord_case() -> dict:
    return {
        "operation": "discord_bruteforce",
        "expect": {
            "discords": [
                {"position": 430, "nn_distance": 5.329943760961585},
                {"position": 318, "nn_distance": 4.337771594781804},
            ],
            "tolerance": {"nn_distance": 1e-6},
        },
    }


def _discords(*pairs: tuple[int, float]) -> dict:
    return {"discords": [{"position": p, "nn_distance": d} for p, d in pairs]}


def test_discords_that_match_pass():
    actual = _discords((430, 5.3299432), (318, 4.337771594781804))  # within 1e-6
    assert verify(actual, _discord_case()) == []


def test_a_discord_at_another_position_fails():
    actual = _discords((430, 5.329943760961585), (319, 4.337771594781804))
    assert verify(actual, _discord_case()) == ["discord[1] position 319 != 318"]


def test_a_discord_distance_outside_the_tolerance_fails():
    actual = _discords((430, 5.329946), (318, 4.337771594781804))
    errors = verify(actual, _discord_case())
    assert len(errors) == 1
    assert errors[0].startswith("discord[0] distance 5.329946 != 5.329943760961585")


def test_a_missing_discord_fails():
    actual = _discords((430, 5.329943760961585))
    assert verify(actual, _discord_case()) == ["discord count 1 != 2"]


def test_the_default_distance_tolerance_is_1e_6():
    case = _discord_case()
    del case["expect"]["tolerance"]
    # 5.6e-7 away passes, 1.24e-6 away fails, so the default is between the two.
    assert verify(_discords((430, 5.3299432), (318, 4.337771594781804)), case) == []
    errors = verify(_discords((430, 5.329945), (318, 4.337771594781804)), case)
    assert len(errors) == 1
    assert errors[0].startswith("discord[0] distance 5.329945")


def test_a_case_tolerance_replaces_the_default():
    case = _discord_case()
    case["expect"]["tolerance"] = {"nn_distance": 1e-3}
    assert verify(_discords((430, 5.3302), (318, 4.337771594781804)), case) == []
    errors = verify(_discords((430, 5.3312), (318, 4.337771594781804)), case)
    assert len(errors) == 1
    assert errors[0].endswith("(tol=0.001)")


def test_verify_malformed_rra_discords_fail_instead_of_raising():
    # a broken driver's spans: a list instead of a dict, a wrong key, a string, a bool
    for bad in ([[302, 353]], [{"begin": 302, "end": 353}], [{"start": "302", "end": 353}],
                [{"start": True, "end": 353}]):
        for expect in ({"rra_discord_count": 1}, {"rra_discords_in_region": {"start": 300, "end": 311}}):
            case = {"params": {"window": 50}, "aligned": ["java"], "expect": expect}
            errs = verify({"rra_discords": bad}, case)
            assert any("malformed rra_discords item 0" in e for e in errs), (bad, expect, errs)
    # a well-formed span still passes
    ok = {"rra_discords": [{"start": 302, "end": 353}]}
    case = {"params": {"window": 50}, "aligned": ["java"],
            "expect": {"rra_discord_count": 1, "rra_discords_in_region": {"start": 300, "end": 311}}}
    assert verify(ok, case) == []


# --- saxvsm_cosine checks -------------------------------------------------------------


def _cosine_case(tol: float | None = 1e-12) -> dict:
    expect: dict = {"cosines": {"c1": 0.6666666666666666, "c2": 0.25}}
    if tol is not None:
        expect["tolerance"] = {"cosine": tol}
    return {"operation": "saxvsm_cosine", "params": {}, "expect": expect}


def test_cosines_matching_within_tolerance_pass():
    actual = {"cosines": {"c1": 0.6666666666666667, "c2": 0.25}}
    assert verify(actual, _cosine_case(1e-15)) == []


def test_cosines_missing_key_in_output_fails():
    assert verify({}, _cosine_case()) == ["missing cosines in output"]
    assert verify({"cosines": None}, _cosine_case()) == ["missing cosines in output"]


def test_cosines_class_set_mismatch_extra_and_missing_fail():
    # renamed class set
    errs_renamed = verify({"cosines": {"X1": 0.6666666666666666, "X2": 0.25}}, _cosine_case())
    assert errs_renamed == ["cosines classes ['X1', 'X2'] != ['c1', 'c2']"]
    # extra class
    errs_extra = verify(
        {"cosines": {"c1": 0.6666666666666666, "c2": 0.25, "c3": 0.0}}, _cosine_case()
    )
    assert errs_extra == ["cosines classes ['c1', 'c2', 'c3'] != ['c1', 'c2']"]
    # missing class
    errs_missing = verify({"cosines": {"c1": 0.6666666666666666}}, _cosine_case())
    assert errs_missing == ["cosines classes ['c1'] != ['c1', 'c2']"]


def test_cosines_second_class_mismatch_fails():
    actual = {"cosines": {"c1": 0.6666666666666666, "c2": 0.26}}
    errs = verify(actual, _cosine_case())
    assert len(errs) == 1 and errs[0].startswith("cosines['c2'] 0.26 != 0.25")


def test_cosines_tolerance_is_honoured_and_just_above_fails():
    # Custom tighter tolerance catches a 1e-13 diff that default 1e-12 would accept.
    actual_tight = {"cosines": {"c1": 0.6666666666666666 + 1e-13, "c2": 0.25}}
    assert verify(actual_tight, _cosine_case(None)) == []
    errs_tight = verify(actual_tight, _cosine_case(1e-15))
    assert len(errs_tight) == 1 and errs_tight[0].endswith("(tol=1e-15)")

    # Custom wider tolerance accepts a 5e-4 diff, while 1.1e-3 (just above 1e-3) fails.
    assert verify({"cosines": {"c1": 0.6666666666666666, "c2": 0.2505}}, _cosine_case(1e-3)) == []
    errs_over = verify({"cosines": {"c1": 0.6666666666666666, "c2": 0.2511}}, _cosine_case(1e-3))
    assert len(errs_over) == 1 and errs_over[0].endswith("(tol=0.001)")


def test_cosines_non_number_fails_without_raising():
    for bad in ("NA", None, True, [0.25]):
        errs = verify({"cosines": {"c1": 0.6666666666666666, "c2": bad}}, _cosine_case())
        assert len(errs) == 1 and "cosines['c2']" in errs[0], (bad, errs)


def test_accuracy_and_error_non_number_fail_without_raising():
    case = {"params": {}, "expect": {"accuracy": 1.0, "error": 0.0}}
    for bad in ("NA", None, True, [1.0]):
        errs = verify({"accuracy": bad, "error": bad}, case)
        assert len(errs) == 2 and any("accuracy" in e for e in errs) and any("error" in e for e in errs), (
            bad,
            errs,
        )


def test_empty_discords_expectation_rejects_missing_discords_key():
    case = {
        "operation": "discord_bruteforce",
        "expect": {"discords": [], "tolerance": {"nn_distance": 1e-6}},
    }
    assert verify({"discords": []}, case) == []
    assert verify({}, case) == ["missing discords in output"]
    assert verify({"discords": None}, case) == ["missing discords in output"]


# --- rra_discords: rank-ordered RRA spans ---------------------------------------------


def _rra_multi_case() -> dict:
    return {
        "params": {"window": 100},
        "aligned": ["java", "r", "python"],
        "expect": {
            "rra_discords": [
                {"start": 431, "end": 532},
                {"start": 318, "end": 419},
                {"start": 18, "end": 119},
            ]
        },
    }


def test_verify_rra_discords_exact_rank_order_passes():
    out = {
        "rra_discords": [
            {"start": 431, "end": 532},
            {"start": 318, "end": 419},
            {"start": 18, "end": 119},
        ]
    }
    assert verify(out, _rra_multi_case()) == []


@pytest.mark.parametrize(
    "actual, expect_override, expected_errors",
    [
        (
            {
                "rra_discords": [
                    {"start": 431, "end": 532},
                    {"start": 319, "end": 419},
                    {"start": 18, "end": 119},
                ]
            },
            None,
            ["rra_discords[1] [319, 419) != [318, 419)"],
        ),
        (
            {
                "rra_discords": [
                    {"start": 431, "end": 532},
                    {"start": 318, "end": 420},
                    {"start": 18, "end": 119},
                ]
            },
            None,
            ["rra_discords[1] [318, 420) != [318, 419)"],
        ),
        (
            {
                "rra_discords": [
                    {"start": 18, "end": 119},
                    {"start": 318, "end": 419},
                    {"start": 431, "end": 532},
                ]
            },
            None,
            [
                "rra_discords[0] [18, 119) != [431, 532)",
                "rra_discords[2] [431, 532) != [18, 119)",
            ],
        ),
        (
            {
                "rra_discords": [
                    {"start": 431, "end": 532},
                    {"start": 318, "end": 419},
                ]
            },
            None,
            ["2 RRA discords != 3"],
        ),
        (
            {
                "rra_discords": [
                    {"start": 431, "end": 532},
                    {"start": 318, "end": 419},
                    {"start": 18, "end": 119},
                    {"start": 700, "end": 800},
                ]
            },
            None,
            ["4 RRA discords != 3"],
        ),
        (
            {},
            None,
            ["missing rra_discords in output"],
        ),
        (
            {"rra_discords": [{"start": "431", "end": 532}]},
            None,
            ["malformed rra_discords item 0: {'start': '431', 'end': 532}"],
        ),
        (
            {"rra_discords": [{"start": 431, "end": 532}]},
            {"rra_discords": [{"start": 431, "end": 532, "ennd": 532}]},
            ["unknown key(s) in an expect.rra_discords item: ennd"],
        ),
    ],
    ids=[
        "wrong-start-right-end",
        "right-start-wrong-end",
        "swapped-order",
        "missing-span",
        "extra-fourth-span",
        "missing-key",
        "malformed-item",
        "misspelt-expect-key",
    ],
)
def test_verify_rra_discords_failures(actual, expect_override, expected_errors):
    case = _rra_multi_case()
    if expect_override is not None:
        case["expect"] = expect_override
    assert verify(actual, case) == expected_errors
