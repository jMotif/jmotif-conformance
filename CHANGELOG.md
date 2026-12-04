# Changelog

All notable changes to jmotif-conformance are documented here.

Cross-language golden-test harness for the jMotif SAX stack (Java, R, Python). No versioned
releases yet — the repo tracks `master` and pins upstream implementations in CI.

## [Unreleased]

### Added
- **Last-window discord cases** (tier A, `discord_hotsax` + `discord_bruteforce` on
  `datasets/rw300_seed{23,30,64}.csv`, w=30, paa=4, a=4, k=2; saxpy goldens): the exact
  answer depends on the last window (start `n - w`) or on the `|i - j| < w` exclusion
  zone. Java and R skipped the last window; at the previous pins 8 of the 18 new checks
  fail, at the new pins all 65 checks pass.
- **Tier-A cases:** sliding-window SAX, discord brute-force / HOT-SAX, RePair (tie-free and
  round-trip checks), SAX-VSM classification (CBF, Gun_Point).
- **Tier-B case:** RRA discord on ecg0606 (windows 100, 120) with ≥50% region overlap,
  ground-truth anchor, and cross-language consensus checks.
- **Drivers** for Java, R, and Python; `bootstrap.sh` / `run_all.sh` orchestration.
- **pytest suite** for `verify_consensus` / overlap logic; fail-fast CI step before heavy
  bootstrap.

### Changed
- **Pins:** every repo -> its release commit: jmotif-sax-2.0.3, jmotif-gi-2.1.0, sax-vsm-2.1.1,
  grammarviz2 v3.0.6, jmotif-R 1.3.3 (`dd3e7e8`; accepted by CRAN on
  2026-12-04, tag v1.3.3), saxpy v2.1.0. All 65
  checks pass. Before this, jmotif-sax was pinned to master `0dc3ff9` (last-window fix +
  HOT-SAX speedup) and jmotif-R to master `526f3cb` (last-window fix).
- **RRA vs HOT-SAX tables** regenerated after the RRA span-cache PRs; the prose now says HOT-SAX
  has the lower wall-clock on every row since jmotif-sax 2.0.3.
- **Sequitur-vs-RePair RRA-backend benchmark** (`drivers/java/SequiturVsRepairBench.java`,
  README section with findings): identical SAX input to both algorithms; grammar shape,
  inference wall-clock, RRA top discord, and a parallel-sweep timing per cell; optional
  `--tile-length` (drift-tiling as in `RRAvsHotsaxBench`). Measured across five real series
  (21k–586k points) + tiled ecg0606: Sequitur infers ~2–7× faster (gap grows with length),
  RePair grammars are more compact on real data (tiling inverts this — beware), RRA top
  discords disagree between backends in nearly every cell, and de-static Sequitur sweeps
  parallelize ~3× on 6 threads.
- **Sequitur conformance cases** (`sequitur_paper`, `sequitur_nmw2`, `sequitur_nmw3`) —
  Java-only tier A (`"aligned": ["java"]`; Sequitur has no Python/R implementation).
  `ConformanceRunner` gains a `sequitur` operation reusing the RePair result emitter
  (same `GrammarRules` output type); goldens are the Nevill-Manning & Witten paper
  grammars + the shared `repair_paper` string, with round-trip and no-repeated-digram
  invariants. Pins behavior ahead of the GI Sequitur de-static refactor.
- **`bootstrap.sh` no longer touches sibling working repos.** Pinned refs are checked out
  into dedicated clones under `.build/checkouts/` (seeded from a sibling repo when present,
  so nothing re-downloads). Previously it checked out the pins *in-place* in `../SAX`,
  `../GI`, etc., leaving them on detached HEADs and failing on any uncommitted work.
  Override per repo with `<NAME>_DIR` if building against a working checkout is intended.
- **Tag fetches use `--force`** so a re-cut upstream release tag no longer aborts bootstrap
  against a stale local tag.
- **saxpy always installs into `.build/python-venv`** on both the `uv` and stock-venv paths
  (the `uv` path previously assumed a venv inside the saxpy checkout).
- **CI:** pin upstream implementations to commit SHAs instead of floating `master`;
  install `jmotif-gi` for GrammarViz dependency; run conformance on push/PR.
- **RRA tier-B docs:** expanded case-tier table and overlap thresholds in README.
- **Performance bench:** `./scripts/bench_rra_hotsax.sh` runs Java wall-clock cases from
  `cases/bench_rra_hotsax.json` and can refresh the README tables (`--update-readme`).
- **Performance note:** RRA vs HOT-SAX wall-clock tables live in README (auto-generated block);
  mirrored on GrammarViz site §2.4.

### Fixed
- **Removed the `VERSION` file.** It read 1.1.0, but the repo has no tags or versioned
  releases and nothing read the file.
- **`bootstrap.sh` no longer writes to `~/.m2`.** It ran `mvn install` on the pinned
  checkouts there, under the version each pom declares. jmotif-sax master still declared
  2.0.2, so it replaced the real 2.0.2 for every later build on the machine. Maven now uses
  `.build/m2`.
- **The Java driver runs the pinned jmotif-sax.** Its classpath was jmotif-gi's, so it ran
  the jmotif-sax jmotif-gi declares (2.0.2 for jmotif-gi 2.1.0). A polluted `~/.m2` hid
  this. In clean CI at the release pins, the rw300 last-window cases failed for Java. The
  bootstrap log now states which jmotif-sax the driver, GrammarViz and SAX-VSM run.
- **Exported `<NAME>_DIR` values now reach `bootstrap.sh`.** `scripts/pin_versions.env`
  assigned each `_DIR` an empty value, and bootstrap sources that file, so an exported
  checkout location was reset to the default. Each line is now `NAME=${NAME:-}`, and
  `run_all.py` resolves that form the same way. The file's header no longer points to
  `scripts/.env.local` as an override; bootstrap writes that file and never reads it.
- **`bootstrap.sh` picks the jmotif-gi main jar.** The filter `grep -v 'sources\\|javadoc'`
  matched only the literal text `sources\|javadoc` and removed nothing, so a `-javadoc.jar`
  or `-sources.jar` in `target/` could sort first. It is now `grep -v -E 'sources|javadoc'`.
- **RRA consensus:** require all aligned implementations to participate (not a subset).
- GrammarViz clone URL for CI/bootstrap; README badge URLs updated.
