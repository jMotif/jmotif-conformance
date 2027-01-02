# Changelog

All notable changes to jmotif-conformance are documented here.

Cross-language golden-test harness for the jMotif SAX stack (Java, R, Python). No versioned
releases yet — the repo tracks `master` and pins upstream implementations in CI.

## [Unreleased]

### Added
- **Two SAX-VSM tie cases on CBF** (all 900 test series; new datasets
  `cbf_train_1_6_4.txt` and `cbf_train_1_2_6_4.txt`, rows of `cbf_train.txt`;
  `316 checks: 307 passed, 0 failed, 9 expected failures`; 343 harness unit tests):
  - `saxvsm_cbf_tie` (`EXACT`, rows 1, 6 and 4; `xfail` on `python`, finding `PY-33`): Java
    and R count a tie across all classes as a miss and score 329; saxpy takes the square
    root of the product of the squared norms, and the rounding breaks 90 such ties; it
    scores 398 until saxpy 2.6.0.
  - `saxvsm_cbf_near_tie` (`NONE`, rows 1, 2, 6 and 4; `xfail` on `r`, finding `R-30`, and
    on `python`, finding `PY-33`): Java scores 368; jmotif-R leaves words outside the model
    out of the query norm and scores 375 until jmotif-R 1.5.0; saxpy's rounding changes the
    class on 74 series and it scores 376 until saxpy 2.6.0.
- **Optional `expect.rra_discords` check** in `schema/case.schema.json` and
  `scripts/verify_output.py` verifying every rank-ordered RRA span (and count) on each aligned
  port, enabled on `rra_ecg_multi_discord_repair` and `rra_ecg_exact_sequitur` in place of
  their redundant `top_discord` and `rra_discord_count` keys. 341 harness unit tests, up from
  305.
- **Three known-difference cases with `xfail` on `r`** (each passing on Java and Python,
  failing as expected on R until jmotif-R 1.5.0; `310 checks: 304 passed, 0 failed, 6 expected
  failures`; 305 harness unit tests):
  - `saxvsm_cosine_oov` (new operation `saxvsm_cosine`, `expect.cosines`, `tolerance.cosine`
    `1e-15`, finding `R-30`): pins cosine similarity when the query bag has an unseen
    word and an IDF-dismissed word; Java and saxpy use the full query bag norm (`c1 = 2/3`),
    while jmotif-R `cosine_sim` omits words outside `tfidf$words` (`c1 = 1.0`, decided
    2026-12-28 to align in jmotif-R 1.5.0).
  - `saxvsm_tfidf_numeric_labels` (operation `saxvsm_cosine`, finding `R-31`): pins
    class-label preservation (`["1", "2", "class-3"]`) and cosines; jmotif-R `bags_to_tfidf`
    renames them to `["X1", "X2", "class.3"]` until jmotif-R 1.5.0.
  - `repair_reserved_tokens` (`operation = "repair"`, `expect.raises` now allowed on `repair`
    and `IllegalArgumentException` caught in `ConformanceRunner`, finding `R-29`): pins
    rejection of the reserved token `'R1'` at position 1 in RePair; jmotif-R accepts it until
    jmotif-R 1.5.0 (`jMotif/jmotif-R#80`).
  - While these `xfail` entries stand, any failure of the R check counts as expected (a crash
    included); that ends when the pin moves to jmotif-R 1.5.0 and the entries are removed.
- **Sequitur across Java, R and Python**:
  - `drivers/python/run_case.py` (sharing the grammar helper between `run_repair` and
    `run_sequitur`) and `drivers/r/run_case.R` now handle `operation = "sequitur"` via
    `str_to_sequitur_grammar` and pass optional `params.grammar` (`"repair"` | `"sequitur"`)
    to `find_discords_rra`.
  - `drivers/java/RRAConformanceRunner.java` now accepts `--grammar` (default `"repair"`),
    running `SequiturFactory.runSequitur` and `SequiturFactory.updateRuleIntervals` when set to
    `"sequitur"`, and `scripts/run_all.py` passes `params.grammar` on when present.
  - `schema/case.schema.json` adds optional `params.grammar` (`"repair"` | `"sequitur"`) to
    `params_rra`.
  - Four new cases: `sequitur_ecg_sax` (long real SAX string, 162 rule records including R0),
    `rra_ecg_exact_sequitur` (`EXACT`, `w = 100`, `k = 3`, top span `[419, 524)` vs RePair's
    `[383, 494)`), `rra_ecg_none_sequitur` (`NONE`, `w = 60`, `k = 1`, `[431, 492)` vs
    RePair's `[357, 418)`), and `rra_ecg_mindist_sequitur` (`MINDIST`, `w = 60`, `k = 1`,
    `[1425, 1503)` vs RePair's `[410, 477)`).
- **20 cross-language conformance cases** covering behaviours where Java, R and Python already
  agree at the new pins (67 new checks, all passing; `280 checks: 277 passed, 0 failed, 3
  expected failures; 6 skipped (implementation not aligned)`; 288 harness unit tests):
  - `sax_via_window`: `EXACT` and `MINDIST` numerosity reduction on `ecg0606_1[0:300]`
    (`sax_via_window_ecg300_exact`, `sax_via_window_ecg300_mindist`), maximum alphabet size 20
    (`sax_via_window_alphabet_20`), and edge windows `window = 1, paa = 1`
    (`sax_via_window_w1_p1`) and `window = len(series)` (`sax_via_window_window_eq_len`).
  - Discord search: lowest-index tie-breaking on an exact NN distance tie in both brute-force
    and HOT-SAX (`discord_bruteforce_exact_tie`, `discord_hotsax_exact_tie`), exclusion-zone
    boundary `len = 2*w` vs `2*w - 1` (`discord_bruteforce_exclusion_boundary`,
    `discord_bruteforce_no_nonoverlap`), constant series (`discord_bruteforce_constant`), and
    `+Infinity` rejection with per-language index checks (`discord_bruteforce_inf_raises`).
  - `interpolate_nan`: `-Infinity` rejection (`interpolate_nan_neg_inf`), gap-difference and
    intermediate-product overflow (`interpolate_nan_overflow`,
    `interpolate_nan_prod_overflow`), each pinning the per-language message with sign and
    index, and bit-exact `-0.0` preservation (`interpolate_nan_neg_zero`).
  - `repair`: first-occurrence frequency-tie breaking (`repair_frequency_tie_first_occ`).
  - `rra_discord`: multi-discord (`k = 3`, `NONE`) RePair RRA on `ecg0606_1`
    (`rra_ecg_multi_discord_repair`, pinning top span `[431, 532)` and count 3).
  - `saxvsm_classify`: CBF under `NONE` and `MINDIST` numerosity reduction (`saxvsm_cbf_none`,
    `saxvsm_cbf_mindist`) and NaN imputation across 3 classes and 4 test series
    (`saxvsm_nan_imputation`, 4 of 4 correct).
- **Check `top_discord`** (`{"start", "end"}`): the top RRA span must equal the given one.
  Eight cases use it, seven under `EXACT` and one under `MINDIST`, and their spans are the
  same in Java, R and Python at the current pins. At GrammarViz 3.1.0, jmotif-R 1.4.0 and
  saxpy 2.4.0 (the earlier pins):
  - `rra_ecg_exact_run_end` (ecg0606, window 100) expects `[383, 494)`; Java gave that span
    and R and Python `[419, 525)`, because they ended a rule occurrence at the first window of
    its last token's run.
  - `rra_rw300_seed30_exact_short_tail` (window 30) expects `[225, 234)`; all three gave the
    8 uncovered points at the series end, `[292, 300)`.
  - `rra_rw300_seed152_w88_exact_short_head` expects `[178, 208)`; all three gave the 87
    uncovered points at the start, `[0, 87)`.
  - `rra_rw300_seed30_mindist_run_end` (window 30, `MINDIST`) expects `[102, 110)`; all three
    gave the 18 uncovered points at the start, `[0, 18)`.
  - `rra_rw300_seed30_w24_exact_tail_one_window` expects `[276, 300)`, an end stretch exactly
    one window long; Java gave that span and R and Python `[272, 300)`.
  - `rra_rw300_seed23_w22_exact_last_token` expects `[21, 45)`; Java gave that span and R and
    Python `[21, 44)`.
  - `rra_rw300_seed64_w27_exact_same_rule` expects `[209, 237)`, which all three gave. It
    catches an implementation that reverts the run end only in the search among a rule's own
    occurrences, not a full revert.
  - `rra_rw300_seed152_exact_tail` now pins `[268, 300)`, its span at both pin sets, which
    closes the case's TODO.

  On ecg0606 at window 100 under `MINDIST` (measured 2026-12-21, not in the suite) the three
  now report `[449, 479)`; at the earlier pins Java reported `[1455, 1595)` and R and Python
  `[2289, 2299)`. 268 harness unit tests, up from 252.
- **Cases for the maintainer's rulings of 2026-12-05**, run against the merges of the
  rulings PRs jMotif/SAX#52, seninp/saxpy#39, jMotif/jmotif-R#64 and
  GrammarViz2/grammarviz2_src#95. Every new case passes at those merges; at the release pins four
  of them follow later rulings (see Changed). Every new case
  fails on the masters before them, except the four controls (`*_imputed`).
  - *NaN imputation (ruling 1).* A new operation, `interpolate_nan`, calls
    `TSProcessor.interpolateNaN`, `saxpy.interpolate_nan` and `jmotif::interpolate_nan`.
    The drivers print every value's 64-bit pattern, and the harness compares the patterns
    with the case and across the languages, bit for bit. Nine cases: an interior run, two
    vectors whose last bits depend on the evaluation order (`{1.36, NaN×4, -3.7}` and
    `{16.64, NaN, NaN, -1.04}`), leading and trailing runs, a single valid value, several
    runs in one series, a NaN after and before +Infinity, and a series of NaN only (an
    error). At the release pins the two +Infinity cases are errors too (ruling 32): `{+Infinity,
    NaN, 3}` raises `series must be finite, got Inf at index 0` in all three (R: index 1). `sax_via_window_nan_runs` checks that SAX on a
    series with NaN gives the words of the imputed series (`sax_via_window_nan_runs_imputed`).
    `discord_bruteforce_nan_runs`, `discord_hotsax_nan_runs` and `rra_nan_runs` do the same
    for the discord searches, on the first 800 points of ecg0606 with five NaN runs, one
    inside the top discord's window.
  - *Discord tolerance (ruling 2).* On the repeated sine `sin(2*pi*k/50)`, `k = 0..599`,
    window 50, brute force and HOT-SAX report no discord. With a bump at 300..310 they
    report 304 and 254, and stop. With `x[300]` raised by `2e-9` they report one discord at
    264 (NN distance 2.8e-9); raised by `5e-10` (7e-10) they report none, so a tolerance
    outside 7e-10 to 2.8e-9 fails. At the release pins RRA reports no discord on the sine
    (rulings 36 and 47: the 249-point interval `[200, 449)`, which had no candidate of its
    length outside its exclusion zone, is no longer reported) and two on the bump series,
    `[302, 353)` and `[250, 304)`, the same in all three languages. Before those rulings RRA
    reported the 249-point interval at distance 0.1417: its exclusion zone is `[0, 449)`, so
    it was compared with the 99-point interval `[500, 599)` after PAA reduction. At the
    masters before the merges, brute force and HOT-SAX return all three requested discords,
    and RRA in Python and R returns two on the sine and three on the bump.
  - *Threshold +Infinity and NaN (rulings 10 and 19).* `sax_via_window_threshold_inf` and
    `_nan`, `discord_bruteforce_threshold_nan` and `discord_hotsax_threshold_inf` expect the
    error, and the zero and negative cases now expect the message text `finite and > 0`.
    A case may give a threshold of `"Infinity"` or `"NaN"` (strings; JSON has neither) when
    it expects an error.
- **Checks** `interpolated` and `interpolated_bits_agree`, `rra_discord_count`, and
  `rra_discords_in_region` (which fails when there is no discord); an expected
  `discords: []`; and `expect.raises.message_contains` with one text per language. The RRA
  drivers report every discord (`rra_discords`). When RRA finds none, they report no
  `top_discord` instead of failing, and the checks that need `top_discord` fail. The Java RRA
  driver imputes NaN with GrammarViz's `NaNImputation` before SAX, as the GrammarViz CLI
  does, when the pinned GrammarViz has it. 244 harness unit tests, up from 171.
- **Error cases (`expect.raises`).** A case with
  `"expect": {"raises": {"message_contains": "<text>"}}` passes only when the call is
  rejected: Java with an `IllegalArgumentException`, Python with a `ValueError`, R with an
  error, each with a message that contains the text (case ignored). The drivers report
  that error as `{"raised": {"type", "message"}}`, and the harness checks the type for
  Java and Python; a result, or any other exception, fails the check. Before, the harness
  had no way to expect an error, and the schema rejected every threshold ≤ 0; such a
  threshold is now allowed only in a case that expects `raises`.
- **Threshold > 0 cases** (maintainer's rule of 2026-12-05).
  `sax_via_window_threshold_zero` and `sax_via_window_threshold_negative` expect each
  language to reject a z-normalization threshold of 0 and of −1 on `flat_window_18.csv`;
  `sax_via_window_threshold_small` expects the same input at 0.01 to give all 13 windows.
  No release pinned then rejected the threshold; jmotif-sax 2.1.0, saxpy 2.2.0 and jmotif-R
  1.4.0 do, and the cases pass. At 0 jmotif-sax 2.0.3 returns words, saxpy
  2.1.0 raises `ZeroDivisionError` and jmotif-R 1.3.3 raises
  `'idx' is out of range [1, 26]`; at −1 jmotif-sax and saxpy return words (saxpy compares
  the variance with the threshold squared, so −1 acts as 1) and jmotif-R raises the same
  index error. The first two cases are therefore expected failures (ZNORM-THRESHOLD) in all
  three languages until jMotif/SAX#46, seninp/saxpy#33 and jMotif/jmotif-R#57 reach releases
  the pins name.
- **Expected failures.** A case may carry
  `"xfail": {"reason": ..., "findings": [...], "checks": [...]}`, where `checks` lists the
  languages or `consensus` expected to fail. A listed check that fails prints `XFAIL` and
  does not fail the run; a check not listed is judged as usual. A listed check that passes
  prints `XPASS` and fails the run once every listed check ran, so the list is updated
  when a fix lands. Three xfail cases:
  `rra_rw300_seed152_exact_tail` (RRA under `EXACT` on a random walk whose last 38 points
  no rule covers; fails in R, Python and consensus; PY-1, PY-2, R-3, R-7; Java failed too
  until the driver fix below),
  `sax_via_window_flat` (windows below the z-normalization threshold; all 13 words pinned
  under the maintainer's zeros rule; fails in Python, R and consensus; PY-26, CONF-25) and
  `rra_ecg_top_region_w150` (all three languages miss `[400, 560)`; CONF-33). New datasets
  `rw300_seed152.csv` and `flat_window_18.csv`.
- **README Conventions** record the maintainer's two rules of 2026-12-04: a window below
  the z-normalization threshold becomes zeros, and RePair breaks digram ties by first
  occurrence.
- **Harness unit tests** for the new checks, for `run_all.py` (counting, exit status,
  xfail, `aligned` errors, `--case` paths), and a test that validates every case against
  the schema (CONF-10). CI installs `jsonschema` for it. 91 tests, up from 13.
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
- **Existing Sequitur cases aligned to Java, R and Python.** `cases/sequitur_nmw2.json`,
  `cases/sequitur_nmw3.json` and `cases/sequitur_paper.json` are now aligned to
  `["java", "r", "python"]` (previously `["java"]`) with `generated_by` updated and
  `sequitur_nmw3`'s description noting that RePair and Sequitur coincide on that string; the 6
  skipped checks are gone (`301 checks: 298 passed, 0 failed, 3 expected failures`; 294
  harness unit tests).
- **All six upstream pins move to current master heads (2026-12-28):** `jmotif-sax` to
  `c44aaa7` (2.1.1-SNAPSHOT, README), `jmotif-gi` to `0ecbc12` (2.2.1-SNAPSHOT, README),
  `sax-vsm` to `b3be950` (README, surefire bump), `grammarviz2` to `10ce2b0` (after 3.2.0;
  RRA threshold/HOTSAX checks and bounded CLI/IO), `jmotif-R` to `e30ef17` (Sequitur and RRA
  `grammar` argument in #77, internal header cleanup in #79), and `saxpy` to `4a7ae0a`
  (after 2.5.0; Sequitur and RRA `grammar` argument in #63, RRA tie-break in #65, RePair
  reserved tokens and O(1) occurrence removal in #73). Conformance results are unchanged from
  the previous pins (`213 checks: 210 passed, 0 failed, 3 expected failures; 6 skipped
  (implementation not aligned)`), and no golden changed (`export_goldens.py --check`).
- **GrammarViz, jmotif-R and saxpy pins move to the master merges of the RRA ruling of
  2026-12-15**: GrammarViz2/grammarviz2_src#107 (6402ec8; pinned at 2d00ae8, which adds a
  test-plugin bump), jMotif/jmotif-R#75 (d6d02db) and seninp/saxpy#60 (6dbaa8d), none
  released yet. Under `EXACT` and `MINDIST` a rule occurrence
  ends with the last window of its last token's run, as jmotif-gi 2.2.0 already did; an
  uncovered stretch that touches either series end is a candidate only with at least
  `max(2, paa, window)` points. The 192 earlier checks give the same result, and the eight
  earlier RRA cases the same spans in all three languages. No golden changes
  (`export_goldens.py --check`), and no xfail entry is fixed or added. GrammarViz #107
  removed the `RRAIntervalBuilder` overloads without a window, so `RRAConformanceRunner`,
  `RRAvsHotsaxBench` and `SequiturVsRepairBench` now pass the SAX window, as the GrammarViz
  CLI does, and need a GrammarViz after 3.1.0. `RRAConformanceRunner` calls `NaNImputation`
  directly; the reflection fallback for GrammarViz 3.0.7 and earlier is gone. The benchmark
  notes in the README report new runs at the new pins (2026-12-21): RRA 1.63× to 5.84× slower
  than HOT-SAX; Sequitur and RePair give the same top discord in 2 of 6 cells on
  dutch_power_demand (1 of 6 on 2026-12-18) and 3 of 6 on mitdbx_108.
- **README** revised: stale statements about the pinned implementations corrected, conventions
  moved up as one table, benchmark write-ups under Performance, a Development section.
- **CI caches the bootstrap's Maven repository** (`.build/m2`, `actions/cache`). Before, every
  run downloaded every Maven plugin and dependency, and the scheduled run of 2026-12-14 failed
  on a Maven Central 429. `bootstrap.sh` now deletes jmotif-sax and jmotif-gi from `.build/m2`
  before it builds them. Otherwise, when a project's pom declares a version that an earlier pin
  built, a restored cache or an earlier bootstrap of the same tree would supply that build in
  place of the Central release.
- **The Java drivers log at WARN, to stderr** (`drivers/java/logback-drivers.xml`, passed by
  `run_all.py` with `-Dlogback.configurationFile`). Logback is the SLF4J backend on every
  driver classpath, so the slf4j-simple flag `-Dorg.slf4j.simpleLogger.defaultLogLevel=off`
  that `run_all.py` passed had no effect: the drivers logged to stdout ahead of their JSON
  result, and `run_all.py` skipped everything before the first `{`. That flag is gone, and
  `run_all.py` now reads a Java driver's stdout as JSON and nothing else, as it does for R and
  Python, so a driver that logs to stdout fails its checks. The run's checks and results are
  unchanged.
- **saxpy pin moves from 2.2.0 to 2.4.0** (178040b, tag `v2.4.0`, released 2026-12-18). saxpy
  2.3.0 speeds up the SAX conversion (seninp/saxpy#48); 2.4.0 speeds up SAX-VSM classification
  (seninp/saxpy#52) and RRA (seninp/saxpy#55). Conformance results are unchanged from the 2.2.0
  pin: 189 passed, 0 failed, 3 expected failures, 6 skipped. The `run_all` output, and the
  Python driver output for each of the 57 cases Python runs, are identical under both pins. No
  case calls `classification_accuracy`, `cv_error` or `optimize_parameters`, which
  seninp/saxpy#52 speeds up, so this run does not cover them; the SAX-VSM cases call
  `classify_series`, which uses the same changed distance code. No golden changes
  (`export_goldens.py --check`).
- **Pins move to the releases of 2026-12-06 and 2026-12-07:** jmotif-sax 2.1.0, jmotif-gi 2.2.0,
  GrammarViz 3.1.0, jmotif-R 1.4.0 and saxpy 2.2.0; SAX-VSM to master 9a7a577
  (jMotif/sax-vsm_classic#31, jmotif-sax 2.1.0, unreleased). No golden changes
  (`export_goldens.py --check`). Four cases follow later rulings in all three languages:
  `interpolate_nan_after_inf` and `_before_inf` expect the ruling-32 error for an infinite value,
  `rra_sine_repeat` expects no discord and `rra_sine_bump` two, both overlapping the bump, with
  a consensus check (rulings 36 and 47). Java now gives the ports' spans on
  `rra_rw300_seed152_exact_tail` (`[268, 300)`) and `rra_ecg_top_region_w150` (`[2042, 2199)`).
- **Pins:** jmotif-sax, saxpy, jmotif-R and GrammarViz move to the merge commits of the
  rulings PRs on master (d7e6f44, 47ab5c7, 4f3c219, 92f9ff0). These commits are not
  releases. GrammarViz 92f9ff0 has the RRA discord tolerance, so Java passes
  `rra_sine_repeat` and `rra_sine_bump`, which fail at v3.0.7. The move also picks up
  fixes already merged on the saxpy and jmotif-R
  masters. `rra_rw300_seed152_exact_tail` and `sax_via_window_flat` now pass in all three
  languages, so their xfail entries are gone. On `rra_ecg_top_region_w150`, Python and R
  report `[2042, 2199)` instead of `[1283, 1458)`, and consensus passes. The threshold-zero
  and threshold-negative cases pass in all three languages, so their xfail entries are gone.
  Five discord goldens change by one unit in the last place (for example 5.279080006171839
  to 5.2790800061718395): seninp/saxpy#29 moved the two rw300 seed-23 values and
  seninp/saxpy#34 the three ECG values; saxpy#39 did not change them.
- **Harness self-tests** use the threshold message of ruling 19,
  `... must be finite and > 0, got X`.
- **`export_goldens.py` records saxpy's version and has a `--check` mode (CONF-5).** Since the
  first version (2026-07-09) a regenerated case got `generated_by: "saxpy export_goldens.py"`,
  with no saxpy version or commit. It now gets, for example,
  `"saxpy 2.1.0 (8aa2b4c), export_goldens.py"`: the installed version, and the commit when
  saxpy is a git checkout, as bootstrap installs it. `--check` writes nothing, prints
  `would update <case>` for each golden saxpy would change, and exits 1 if there is one. CI
  runs it after the conformance suite, so a golden that drifts within its tolerance after a
  saxpy pin bump fails the run. At the current pin it changes no case and exits 0. The
  script now parses its arguments: an unknown option (`--chek`) exits 2 with argparse's usage
  message and writes nothing, and `-h` prints help. Before, it ignored every argument and
  rewrote the goldens.
- **Run summary and exit status (CONF-6).** `run_all.py` ends with the totals, e.g.
  `79 checks: 68 passed, 0 failed, 11 expected failures`, and prints `SKIP` for a language a
  case is not aligned to. Since the first version (2026-07-09) a run that executed no check
  (for example `--impl r --case cases/sequitur_paper.json`), a case with `aligned: []` or a
  misspelled language such as `pyhton` exited 0: the first two printed nothing, the last
  printed the Java and R lines and skipped Python without a word. Each is now an error and
  the run exits 1.
- **`sax_via_window` compares every window (CONF-3).** The drivers emitted words only for
  `params.pinned_indices`, so 6 of 2,325 windows were compared and never the last one,
  although the README said every window. All three drivers now emit every window; a new
  consensus check requires the same word in every language for each window, and the
  cases pin the window count and the last window's word (index 2269 on ecg0606, 54 on
  `synthetic_window_60`). `pinned_indices` is gone from the cases; `expect.sax_windows`
  lists the pinned words. All 2,325 windows agree at the pins.
- **RePair round trip (CONF-2).** For Java the harness now expands R0 through each rule's
  `rule_string` itself, compares it with the input it loaded from the case, and checks
  each rule's expansion; before, it compared the driver's `decompressed` with the
  driver's `input`, so a grammar whose rules did not expand to the input passed. saxpy
  and jmotif-R (R-4) report each rule's name as its `rule_string`, so for Python and R the
  harness expands R0's `rule_string` one level, through each rule's
  `expanded_rule_string`, and compares that with the input; a wrong R0 now fails there
  too. Whether each of their rules follows from its right-hand side stays unchecked, and
  those lines print `OK (per-rule expansions unchecked)`. The digram check now runs on R0
  in the harness instead of trusting the driver's flag, and a missing `decompressed` or
  `input` fails instead of comparing `None` with `None`.
- **RRA HOT-SAX anchor is pinned (CONF-30).** Both ecg0606 RRA cases expect
  `hotsax_top_position` 430, the brute-force discord at windows 100 and 120. Before, each
  driver's own HOT-SAX result was the anchor, so a driver whose HOT-SAX and RRA moved to
  the same wrong region passed.
- **README:** the window-150 sentence said only Java's top region moves; all three
  languages miss `[400, 560)` there (CONF-33). The observed overlap range now reads
  "at least 0.98" (was "0.84–1.0", which no current run produces).
- **Pins:** every repo -> its release commit: jmotif-sax-2.0.3, jmotif-gi-2.1.0, sax-vsm-2.1.1,
  grammarviz2 v3.0.6, jmotif-R 1.3.3 (`dd3e7e8`; accepted by CRAN on
  2026-12-04, tag v1.3.3), saxpy v2.1.0. All 65
  checks pass. Before this, jmotif-sax was pinned to master `0dc3ff9` (last-window fix +
  HOT-SAX speedup) and jmotif-R to master `526f3cb` (last-window fix).
- **RRA vs HOT-SAX tables** regenerated after the RRA span-cache PRs; the prose now says HOT-SAX
  has the lower wall-clock on every row since jmotif-sax 2.0.3. In the July 2026 tables, with
  jmotif-sax 2.0.2, RRA was faster on the tiled 50k and 100k series (0.23× and 0.37× of the
  HOT-SAX time).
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
- **Overlapping triple runs no longer fail `r0_no_repeated_digram` (issue #25).**
  `scripts/repair_lib.py` now counts only non-overlapping occurrences of a digram, so a triple
  run `x x x` (such as `a a a`, which Sequitur does not compress into a rule) passes while
  `x x x x`, `x x y x x`, `a b a b` and `a b c a b` still fail. Removed the unused
  `r0_no_repeated_digram` field and its computation from all three drivers' output (the
  verifier computes it from R0), and enabled `r0_no_repeated_digram: true` on
  `sequitur_ecg_sax`.
- **`bootstrap.sh` leaves existing user working copies untouched and honours exported `_REF`
  overrides (issue #26).** `scripts/pin_versions.env` uses `${<NAME>_REF:-<sha>}` for all six
  pins (so an unset or empty exported `_REF` falls back to the pin). When a `<NAME>_DIR`
  points at an existing git checkout outside `.build/checkouts/`, `scripts/bootstrap.sh` logs
  that the pin is not applied and builds that checkout as is; clones under `.build/checkouts/`
  still check out moved pins, and a missing or empty `<NAME>_DIR` is cloned at the pin.
- **Full right-hand-side grammar checks run in all three languages (issue #27).** Emptied
  `RULE_NAMES_AS_RHS` in `scripts/verify_output.py` (at the current pins, both `jmotif-R` and
  `saxpy` return real right-hand sides for RePair and Sequitur). All 9 non-error RePair and
  Sequitur cases now run full recursive RHS expansion checks on Java, R and Python with no
  `(per-rule expansions unchecked)` notes.
- **Missing `discords` key fails empty-list discord checks.** `verify()` in
  `scripts/verify_output.py` now requires `actual["discords"]` to be a list instead of
  defaulting a missing key to `[]`, so `{}` fails `discord_bruteforce_constant` and
  `discord_bruteforce_no_nonoverlap`.
- **Non-numeric `accuracy` and `error` values fail their check instead of crashing `verify()`.**
  `scripts/verify_output.py` checks `_is_number()` before calling `float()` in the `accuracy`
  and `error` branch (matching the `cosines` branch), so a non-number such as R jsonlite's
  `"NA"` reports a check failure rather than raising `ValueError`.
- **Harness tests for the discord, `load_env` and Java argument code (CONF-10).** The 147
  unit tests passed with the discord position check disabled, with the `nn_distance` check
  disabled, with `load_env` no longer resolving `${NAME:-default}`, and with `java_args`
  dropping `--threshold` from discord cases. New tests in `test_verify_output.py` and
  `test_run_all.py` fail on each of these four changes, and on more of the same kind: the
  discord count check off, the default `nn_distance` tolerance changed (to 1e-4 or 1e-2), a
  case's own tolerance ignored, `load_env` keeping the quotes around a value, an option
  dropped from any Java command line (`--threshold` for `sax_via_window`, RRA or SAX-VSM,
  `--nr-strategy`, `--paa`/`--alphabet` for HOT-SAX, `--sax-string-file` for RePair and
  Sequitur), and `export_goldens.py` running xfail cases. The test pins the command line of
  all seven operations the Java drivers run: the class and operation exactly, and the
  options as a name-to-value map, since the drivers read options by name in any order.
  Tests only; results do not change.
- **A malformed driver output fails its check instead of stopping the run.** `verify()` took
  the driver's output to be a JSON object and `raised` to be an object with `type` and
  `message`. Output such as `[]` or `{"raised": "x"}` raised `AttributeError` outside
  `run_cases`' `try`, which ended the whole run with a traceback. Such output now fails that
  implementation's check, with the value in the message; so does a `raised` whose `type` or
  `message` is missing or not a string. No driver prints these shapes, so results do not
  change.
- **Java RRA driver uses GrammarViz's interval builder (CONF-26, GV-28).** Since the RRA case
  was added (2026-07-09), `RRAConformanceRunner` built its own rule intervals and
  zero-coverage gaps and dropped an uncovered run that reaches the end of the series, so
  the Java check did not run GrammarViz's code and could not report an uncovered tail. It
  now calls `RRAIntervalBuilder.buildFromGrammarRules(rules, n, paa)` on the jmotif-gi
  grammar, as the GrammarViz CLI does, and keeps gaps of at least `max(2, paa)` points.
  On `rra_rw300_seed152_exact_tail` Java now reports `[262, 300)` instead of `[33, 66)`,
  and `java` is out of that case's `xfail.checks` (CONF-26 is out of its findings). The
  other Java RRA spans are unchanged: `[431, 532)`, `[430, 551)` and, at window 150,
  `[2042, 2198)`. The two benchmark drivers also pass the PAA size, so they drop gaps
  shorter than `max(2, paa)` instead of 2; the README tables were not re-measured.
- **The seed-152 TODO named the wrong span.** It said to pin `[262, 300)` once the ports
  break RePair ties by first occurrence. Under that rule saxpy#30 and jmotif-R give
  `[268, 300)`; GrammarViz gives `[262, 300)` only through jmotif-gi's hash-order tie. The
  TODO now says to pin `[268, 300)` once GI PR jMotif/GI#35 (for issue GI#33) reaches a
  GrammarViz release that the pins name. With GI#35 the Java span on
  `rra_ecg_top_region_w150` also moves, to `[2042, 2199)`.
- **Bootstrap shows driver compile errors (CONF-31).** Since 2026-07-23 the
  `RRAvsHotsaxBench` compile discarded javac's stderr and, on failure, logged a skip and
  went on. GrammarViz 3.0.7 has `RRAIntervalBuilder`, so the compile is no longer optional:
  every driver compile now prints javac's errors and stops bootstrap with
  `javac failed on <file>`.
- **README requirements (CONF-31).** The list omitted `unzip`, which bootstrap requires,
  the libcurl headers CI installs, `javac`, the C toolchain and the network access the
  first bootstrap needs. It now lists them.
- **`export_goldens.py` (CONF-5).** It ran every case through saxpy, crashed with
  `KeyError: 'series'` on the first Sequitur case after rewriting 14 case files, and set
  `generated_by` to saxpy on RePair, SAX-VSM and RRA cases it had not regenerated. It now
  regenerates only discord and `sax_via_window` cases aligned to Python, skips xfail
  cases, and writes a file only when a golden changed. A changed file is still rewritten
  with `json.dumps(indent=2)`.
- **Discord goldens at full precision (CONF-20).** Four discord cases
  (`discord_bruteforce_ecg800`, `_ecg_full`, `_ecg_slice`, `discord_hotsax_ecg_full`)
  pinned `nn_distance` values rounded or from an older saxpy, so `export_goldens.py`
  changed them in the last digits (ecg800: 5.329944 -> 5.329943760961585). They now hold
  the values saxpy gives at its pin, and a rerun of the script changes no file. Positions
  are unchanged and every language still passes within the 1e-6 tolerance.
- **RRA region checks bound the span (CONF-1).** Since 2026-07-21 every RRA overlap was
  divided by the window only, so a top span over the whole series passed the HOT-SAX,
  ground-truth and consensus checks. The overlap must now also be at least the threshold
  share of the RRA span's own length (and, for consensus, of both spans). A whole-series
  span fails; the spans the drivers report at the pins pass with shares of 0.98 or more.
- **Unknown `expect` keys are errors (CONF-4).** `verify()` ignored keys it did not know,
  so a misspelled key or an empty `expect` block passed any output, and `correct`/`total`
  were checked only next to `accuracy`. Unknown keys, a block with no checks and a check
  set to `false` now fail. `schema/case.schema.json` describes the `expect` and `params`
  keys of each operation, uses `prefixItems` for `slice` (2020-12), requires a non-empty
  `aligned`, and is checked against every case in the unit tests.
- **`--case` paths (CONF-32).** A relative `--case` path was read by `run_all.py` from the
  current directory but passed unchanged to the Python and R drivers, which run in the
  repository root, so `--case repair_abab.json` from `cases/` failed (Python
  `FileNotFoundError`, R a JSON parse error). `run_all.py` and both drivers now accept a
  path relative to the current directory or to `cases/` and name both places when the
  file is missing.
- **`bootstrap.sh` picks jars by the built version (CONF-9).** Jars were found by globbing
  `target/`, which is never cleaned, and taking the lexically last (jmotif-sax, sax-vsm,
  GrammarViz) or first (jmotif-gi) match. With `jmotif-gi-2.1.0.jar` left over next to
  `jmotif-gi-2.1.1.jar`, bootstrap chose 2.1.0. It now builds each name from the pom's
  `finalName` (maven-help-plugin 3.6.0) and stops if that jar is missing. If Maven cannot
  read the name, bootstrap prints Maven's output and the project path before it stops.
- **`bootstrap.sh` works offline and in paths with spaces (CONF-31).** It always ran
  `git fetch`, so a re-bootstrap without access to the remote failed even with the pinned
  commit present; it now skips the fetch when the pinned SHA is already in the clone
  (branch and tag refs are still fetched). The unquoted jar globs split a path that
  contained a space; the jar paths are now built and passed quoted.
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
