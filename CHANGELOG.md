# Changelog

All notable changes to jmotif-conformance are documented here.

## [Unreleased]

### Added
- **Sequitur conformance cases** (`sequitur_paper`, `sequitur_nmw2`, `sequitur_nmw3`) —
  Java-only tier A (`"aligned": ["java"]`; Sequitur has no Python/R implementation).
  `ConformanceRunner` gains a `sequitur` operation reusing the RePair result emitter
  (same `GrammarRules` output type); goldens are the Nevill-Manning & Witten paper
  grammars + the shared `repair_paper` string, with round-trip and no-repeated-digram
  invariants. Pins behavior ahead of the GI Sequitur de-static refactor.

### Changed
- **`bootstrap.sh` no longer touches sibling working repos.** Pinned refs are checked out
  into dedicated clones under `.build/checkouts/` (seeded from a sibling repo when present,
  so nothing re-downloads). Previously it checked out the pins *in-place* in `../SAX`,
  `../GI`, etc., leaving them on detached HEADs and failing on any uncommitted work.
  Override per repo with `<NAME>_DIR` if building against a working checkout is intended.
- **Tag fetches use `--force`** so a re-cut upstream release tag no longer aborts bootstrap
  against a stale local tag.
- **saxpy always installs into `.build/python-venv`** on both the `uv` and stock-venv paths
  (the `uv` path previously assumed a venv inside the saxpy checkout).

Cross-language golden-test harness for the jMotif SAX stack (Java, R, Python). No versioned
releases yet — the repo tracks `master` and pins upstream implementations in CI.

### Added
- **Tier-A cases:** sliding-window SAX, discord brute-force / HOT-SAX, RePair (tie-free and
  round-trip checks), SAX-VSM classification (CBF, Gun_Point).
- **Tier-B case:** RRA discord on ecg0606 (windows 100, 120) with ≥50% region overlap,
  ground-truth anchor, and cross-language consensus checks.
- **Drivers** for Java, R, and Python; `bootstrap.sh` / `run_all.sh` orchestration.
- **pytest suite** for `verify_consensus` / overlap logic; fail-fast CI step before heavy
  bootstrap.

### Changed
- **CI:** pin upstream implementations to commit SHAs instead of floating `master`;
  install `jmotif-gi` for GrammarViz dependency; run conformance on conformance on push/PR.
- **RRA tier-B docs:** expanded case-tier table and overlap thresholds in README.
- **Performance bench:** `./scripts/bench_rra_hotsax.sh` runs Java wall-clock cases from
  `cases/bench_rra_hotsax.json` and can refresh the README tables (`--update-readme`).
- **Performance note:** RRA vs HOT-SAX wall-clock tables live in README (auto-generated block);
  mirrored on GrammarViz site §2.4.

### Fixed
- **RRA consensus:** require all aligned implementations to participate (not a subset).
- GrammarViz clone URL for CI/bootstrap; README badge URLs updated.
