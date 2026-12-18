# jmotif-conformance — cross-language golden tests for the jMotif SAX stack

[![conformance](https://github.com/jMotif/jmotif-conformance/actions/workflows/conformance.yml/badge.svg)](https://github.com/jMotif/jmotif-conformance/actions/workflows/conformance.yml)
[![License](https://img.shields.io/github/license/jMotif/jmotif-conformance)](LICENSE)

Shared golden tests for the jMotif SAX stack in **Java**, **R**, and **Python**. Each
implementation runs the same JSON case definitions and is checked against the committed
expected outputs; [saxpy](https://github.com/seninp/saxpy) generates those expectations.
`scripts/pin_versions.env` pins every upstream project to a commit, so a green run is
reproducible. jmotif-sax, jmotif-gi, GrammarViz and jmotif-R are pinned to their releases of
2026-12-06 and 2026-12-07 (2.1.0, 2.2.0, 3.1.0 and 1.4.0); saxpy is pinned to 2.4.0, released
2026-12-18. SAX-VSM is pinned to master 9a7a577 (jMotif/sax-vsm_classic#31, jmotif-sax 2.1.0),
which is not released yet.
Released under GPL-2.0.

**Tests:** Java ([SAX](https://github.com/jMotif/SAX), [GI](https://github.com/jMotif/GI), [SAX-VSM](https://github.com/jMotif/sax-vsm_classic), [GrammarViz](https://github.com/GrammarViz2/grammarviz2_src)) · R ([jmotif](https://cran.r-project.org/package=jmotif)) · Python ([saxpy](https://pypi.org/project/saxpy/))

## Requirements

- bash, `git` and `unzip` (bootstrap reads the jmotif-sax version from each fat jar)
- JDK 21+ (`java` and `javac`)
- Maven 3.8+ (`mvn`)
- R 4.0+ (`R` and `Rscript`) with a C and C++ toolchain for Rcpp, jsonlite and jmotif
- the libcurl development headers (`libcurl4-openssl-dev` on Debian and Ubuntu; CI installs them)
- Python 3.10+ as `python3` (with the `venv` module when uv is absent)
- optional: [uv](https://github.com/astral-sh/uv) for the Python environment
- network access on the first bootstrap: GitHub, Maven Central, CRAN and PyPI
- for the harness unit tests: `pytest` and `jsonschema`

## Quick start

```bash
git clone https://github.com/jMotif/jmotif-conformance.git
cd jmotif-conformance
./scripts/bootstrap.sh      # clone, build and install the six upstream projects
./scripts/run_all.sh        # run every case on every aligned implementation
```

`bootstrap.sh` clones each upstream repository at its pinned commit into
`.build/checkouts/` and never touches your own working copies. A sibling checkout such as
`../SAX` or `../saxpy`, when present, seeds the clone so nothing is downloaded twice. To build
against a working checkout on purpose, set `<NAME>_DIR` (for example `JMOTIF_JAVA_DIR`) in
the environment or in `scripts/pin_versions.env`. The script installs jmotif-sax and
jmotif-gi into its own Maven repository, `.build/m2` (never `~/.m2`), R packages into
`.build/r-library`, and saxpy into `.build/python-venv`, and writes the resulting paths to
`scripts/.env.local`.

The Java driver runs the pinned jmotif-sax even when jmotif-gi declares another version.
GrammarViz and SAX-VSM run the jmotif-sax their fat jars bundle: the pinned build when the
declared version matches the pinned one, otherwise that version's Central release. The
bootstrap log lists which one each uses.

Run a single implementation or case:

```bash
./scripts/run_all.sh --impl python
./scripts/run_all.sh --impl java --case cases/discord_bruteforce_ecg800.json
```

`--impl` takes `java`, `r`, `python`, or `all` (the default). `--case` takes a path relative
to the current directory or to `cases/`.

The run prints one line per check (`OK`, `FAIL`, `XFAIL` for an expected failure, `XPASS`
for an expected failure that passed) and
ends with the totals, for example `88 checks: 72 passed, 0 failed, 16 expected failures`. It
exits non-zero when a check fails, when a case is malformed (an unknown `expect` key, a
missing or empty `aligned` list, an unknown language name), when an expected failure
passes in a full run, or when no check ran at all.

## Layout

```
cases/          JSON case definitions + expected outputs
datasets/       shared input series and strings
drivers/        thin per-language runners
scripts/        bootstrap, run_all, export_goldens, benchmarks
tests/          unit tests for the harness (pytest)
```

## Case tiers

Every operation runs on Java, R, and Python, except Sequitur, which has only a Java
implementation. Cases fall into two tiers by how closely the languages can agree:

- **Tier A — exact.** Deterministic outputs are compared value for value (integer
  positions and strings exactly; floats within an absolute tolerance).
- **Tier B — region-level.** RRA uses variable-length grammar-rule intervals, so exact
  spans differ between implementations by design; agreement is asserted on the anomaly
  *region* with a substantial-overlap threshold, a ground-truth anchor, and a
  cross-language consensus check.

| Operation | Tier | Checked exactly (conform) | Tolerance |
|-----------|:----:|---------------------------|-----------|
| `interpolate_nan` | A | every imputed value, bit for bit, and the same bits in all three languages | exact (bits) |
| `sax_via_window` (`NONE`) | A | every window's SAX word, the same in all three languages; the number of windows; pinned words, including the last window | exact |
| `discord_bruteforce` | A | discord `position`; `nn_distance`; the number of discords (none on a repeated pattern) | `nn_distance` 1e-6 |
| `discord_hotsax` (`NONE`) | A | discord `position` + `nn_distance`; the number of discords; HOT-SAX top ∈ brute-force top discord | `nn_distance` 1e-6 |
| `repair` | A | R0 has no repeated digram; R0 expanded by the harness == input; R0 rule string on tie-free inputs | exact |
| `sequitur` (Java only) | A | R0 rule string and rules; decompress == input; no repeated digram in R0 | exact |
| `saxvsm_classify` | A | `correct`, `total`, `accuracy`, `error` | `accuracy` 1e-12 |
| `rra_discord` | B | see the tier-B table below | ≥ 50% overlap |

Each case file in `cases/` names its dataset (under `datasets/`), its parameters, and the
implementations it applies to (`aligned`). `schema/case.schema.json` describes the format,
including the `expect` keys each operation accepts; the unit tests validate every case
against it.

RePair rule **numbering** is compared exactly only on tie-free inputs: both cases pin R0,
and the paper example also pins rule 4's expansion. Long SAX strings check the
decompression round-trip and the no-repeated-digram guarantee on R0 instead of per-rule
IDs. The harness computes the digram check from R0 itself. The Sequitur goldens are the
grammars from the Nevill-Manning & Witten paper plus the shared RePair paper string.

The harness expands each grammar itself and compares the result with the input it
loaded from the case. For Java it expands R0 recursively through each rule's right-hand
side (`rule_string`) and also checks that every rule's `expanded_rule_string` follows from
its right-hand side. saxpy and jmotif-R report each rule's own name as its `rule_string`
(jmotif-R finding R-4; saxpy has the same behaviour), so for Python and R the harness
expands R0's `rule_string` one level, through each rule's `expanded_rule_string`; it never
reads R0's own expansion. A wrong R0 or a wrong rule expansion used by R0 fails. Whether
each rule's expansion follows from its right-hand side cannot be checked for these two;
their checks print `OK (per-rule expansions unchecked)`.

SAX-VSM cases pin train/test accuracy (`correct`, `total`, `accuracy`, `error`) at fixed
parameters on CBF and Gun_Point.

### NaN imputation and the discord tolerance (rulings of 2026-12-05)

Each library replaces NaN by linear interpolation before any other work: a run between the
valid values at `i0` and `i1` gets `x[i0] + (x[i1] - x[i0]) * (k - i0) / (i1 - i0)`,
evaluated in that order in double precision; leading NaN take the first valid value and
trailing NaN the last; a series with no valid value is an error. The `interpolate_nan` cases
call `TSProcessor.interpolateNaN`, `saxpy.interpolate_nan` and `jmotif::interpolate_nan` on
values given in the case as strings (`"1.36"`, `"NaN"`, `"Infinity"`; JSON has neither NaN
nor infinity). Each driver prints the 64-bit pattern of every input and output value, and the
harness compares them with the case bit for bit, not within a tolerance. An input read
differently from Python's `float()` fails the case. An expected `"NaN"` accepts any NaN
pattern, because the sign of a NaN that arithmetic produces depends on the CPU (x86-64 sets
it, arm64 does not); `interpolated_bits_agree` requires the three languages to give the same
bits. The cases cover an interior run, two runs whose values round differently under another
evaluation order (`{1.36, NaN×4, -3.7}` gives `0.3480000000000001, -0.6639999999999999,
-1.6760000000000004, -2.6879999999999997`; `{16.64, NaN, NaN, -1.04}` gives
`10.746666666666666, 4.8533333333333335`), leading and trailing runs, a single valid value,
several runs in one series, and three errors: a series of NaN only, and a NaN next to
+Infinity before or after it. An infinite value is rejected before any NaN is filled (ruling
32), so `{+Infinity, NaN, 3}` raises `series must be finite, got Inf at index 0` (R counts from
1). `sax_via_window_nan_runs` checks that SAX on a series with
NaN gives, in every window, the word for the imputed series
(`sax_via_window_nan_runs_imputed`). `discord_bruteforce_nan_runs`, `discord_hotsax_nan_runs`
and `rra_nan_runs` do the same for the discord searches, on the first 800 points of ecg0606
with five NaN runs, one inside the top discord's window; each `_imputed` case is the control.

A best discord whose nearest-neighbour distance is below `1e-9` repeats up to rounding, so it
is not reported, and a search for several discords stops there. On the repeated sine
`sin(2*pi*k/50)`, `k = 0..599`, at window 50, brute force and HOT-SAX report no discord. With
a bump at 300..310 they report the two windows that hold the bump, 304 and 254, and stop. Two
pairs of cases pin the constant itself: with `x[300]` raised by `2e-9` the windows that hold
it have NN distance 2.8e-9, and brute force and HOT-SAX report one discord, at 264; raised by
`5e-10` the distance is 7e-10, and they report none. A tolerance outside 7e-10 to 2.8e-9
fails one of the pairs.

RRA on the repeated sine reports no discord. Before rulings 36 and 47 it reported
`[200, 449)` at distance 0.1417, an artifact of RRA's variable-length comparison: the longest
rule interval (249 points) had no candidate of its length outside its exclusion zone
`[0, 449)`, so it was compared with the 99-point interval `[500, 599)` after PAA reduction. RRA
now reports a grammar-rule interval only if an interval of its length starts outside its zone.
With the bump, all three languages report `[302, 353)` and `[250, 304)`, both overlapping the
bump. `rra_discord_count` checks the number of RRA discords;
`rra_discords_in_region` checks that there is at least one and that each overlaps a region.

### Error cases (`expect.raises`)

A case whose `expect` is `{"raises": {"message_contains": "finite and > 0"}}` passes only when
the call is rejected: Java with an `IllegalArgumentException`, Python with a `ValueError`,
R with an error, each with a message that contains the given text (case ignored). The
drivers report that error as `{"raised": {"type": ..., "message": ...}}`, and the harness
requires the type `java.lang.IllegalArgumentException` for Java and `ValueError` for
Python. A result fails the check, and so does any other exception or type. R has no
separate invalid-argument error, so for R only the message test tells a rejected argument
from another failure. `raises` cannot be combined with other checks, and only a
case that expects `raises` may set a threshold ≤ 0, `"Infinity"` or `"NaN"` (strings, since
JSON has neither; each driver converts them to a double).

`sax_via_window_threshold_zero`, `_negative`, `_inf` and `_nan` run `sax_via_window` on
`flat_window_18.csv` at thresholds 0, −1, +Infinity and NaN and expect the error, whose
message in every language reads `... must be finite and > 0, got X`.
`discord_bruteforce_threshold_nan` and `discord_hotsax_threshold_inf` check the same at the
discord entry points. `sax_via_window_threshold_small` runs the same input at
0.01 and expects all 13 windows. `interpolate_nan_all_nan` expects the error for a series of
NaN only. The libraries word that error differently, so `message_contains` there gives one
text per language (`{"java": ..., "r": ..., "python": ...}`). A single text `"NaN"` would
also pass jmotif-R master, whose error is `could not find function "interpolate_nan"`.

### RRA tier-B (`rra_discord`)

RRA (Rare Rule Anomaly) grammar-rule intervals vary in length across implementations, so
agreement is checked at the **region** level. The cases run on the bundled ecg0606 series
(windows 100 and 120, `seed = 0`). Each overlap must be **≥ 50% of the window** (not a
single-sample touch) and **≥ 50% of the RRA span's own length**, so a span much longer
than the region it should mark fails; a span over the whole series fails every check.
Each language's HOT-SAX anchor must be the exact discord, 430 at both windows.

| Checked (conform) | Not checked (de-conform) |
|-------------------|--------------------------|
| HOT-SAX top discord position is 430 | Exact `start` / `end` of the top discord |
| RRA top span overlaps the HOT-SAX discord window on ecg0606 by ≥ 50% of the window and of the span | Whether index 430 lies strictly inside the RRA span (Java NewRepair can shift by one vs saxpy/R) |
| RRA top span overlaps the ground-truth anomaly region `[400, 560)` by ≥ 50% of the window and of the span | `rule_id` of the winning interval |
| All three languages' RRA top spans mutually overlap each other by ≥ 50% of the window and of each span (consensus) | |
| Robustness across two window sizes (100, 120) | Exact `nn_distance` (early-abandon is approximate) |
| | Distance-call count / search trajectory |
| | Multi-discord ordering beyond the primary region |

The thresholds are conservative: on the pinned stack every observed share is at least
0.98, so a 0.5 floor leaves margin for the documented one-sample RePair shift and still
fails a divergent region. At window 150 all three languages miss the anomaly region
`[400, 560)`: all three report `[2042, 2199)` (Java gave `[2042, 2198)` before jmotif-gi 2.2.0). The case
`rra_ecg_top_region_w150` records this as an expected failure.

An RRA driver reports every discord it found (`rra_discords`) and no `top_discord` when it
found none; the checks that need `top_discord` then fail.

The Java driver builds its candidate intervals as GrammarViz's RePair RRA path does: rule
intervals from jmotif-gi, then `RRAIntervalBuilder.buildFromGrammarRules`, which adds every
uncovered run of at least `max(2, paa)` points, including a run that reaches the end of the
series. It differs from the GrammarViz CLI in two ways: SAX runs single-threaded (the CLI's
two-thread `ParallelSAXImplementation` gives the same four Java spans at the pins), and the
phase-2 shuffle is seeded. It does not use the pruned-RRA path. Like the CLI, it imputes NaN
first, with GrammarViz's `NaNImputation`, when the pinned GrammarViz has it.

## Expected failures

A case with an `xfail` entry records a known disagreement and names the checks that are
expected to fail, each a language or `consensus`:

```json
"xfail": {"reason": "what fails and why", "findings": ["PY-1", "R-3"],
          "checks": ["python", "r", "consensus"]}
```

A listed check that fails prints `XFAIL` and does not fail the run. A check that is not
listed is judged as in any other case, so a new failure there prints `FAIL`. A listed
check that passes prints `XPASS`, and the case line names it under "now passing". When
every listed check ran, an `XPASS` fails the run, so the list is updated when a fix lands.
In a partial run (`--impl` with one language) the consensus check cannot run, and an
`XPASS` is reported without failing the run. A malformed xfail entry is an error like any
other. `export_goldens.py` skips xfail cases. A pin bump to a release that fixes a listed
check therefore turns the run red until that check, its findings and the reason are edited
out of the xfail entry (see the comment in `scripts/pin_versions.env`).

| Case | Findings | Fails at the pins |
|------|----------|-------------------|
| `rra_ecg_top_region_w150` | CONF-33 | Java, R and Python (see the RRA section); the three spans agree, so consensus passes |

`rra_rw300_seed152_exact_tail` (PY-1, PY-2, R-3, R-7) and `sax_via_window_flat` (PY-26,
CONF-25) were expected failures in R, Python and consensus at the previous pins (saxpy 2.1.0,
jmotif-R 1.3.3) and pass at the current ones. `rra_sine_repeat` and `rra_sine_bump` fail in
Java at GrammarViz v3.0.7, which has no discord tolerance, and pass at GrammarViz 3.1.0. The
threshold cases (ZNORM-THRESHOLD) were expected failures in all three languages at jmotif-sax
2.0.3, saxpy 2.1.0 and jmotif-R 1.3.3. On `rra_rw300_seed152_exact_tail` all three languages
report `[268, 300)` since jmotif-gi 2.2.0 (GI PR jMotif/GI#35 for issue GI#33; the Java driver
gave `[262, 300)` before); the case still checks overlap, because no expect key pins an exact
span yet.

## Conventions

The cases assume the alignment rules introduced in jmotif-sax 2.0.0, saxpy 2.0.0, and
jmotif (R) 1.3.0:

- z-normalization uses the **population** standard deviation (divide by `n`)
- PAA uses fractional segment boundaries
- a value exactly on a Gaussian breakpoint maps to the symbol **above** the cut
- discord search compares **z-normalized** subsequences
- distance ties break on the **lowest index**
- trivial matches within ±(`window` − 1) are excluded

Further rules, decided by the maintainer on 2026-12-04 and 2026-12-05:

- a window whose standard deviation is below the threshold z-normalizes to **zeros**
  (`sax_via_window_flat`)
- RePair substitutes left to right and breaks ties between equally frequent digrams by
  **first occurrence**; saxpy, jmotif-R and jmotif-gi 2.2.0 do (GI-24, issue jMotif/GI#33, fixed
  by GI#35; see `rra_rw300_seed152_exact_tail`)
- the z-normalization threshold must be **finite and > 0**; 0, a negative value, NaN or
  +Infinity is an invalid argument (`sax_via_window_threshold_*`, `discord_*_threshold_*`)
- NaN is **imputed** by linear interpolation before any other work (`interpolate_nan_*`,
  `*_nan_runs`)
- a best discord with nearest-neighbour distance below **1e-9** is not reported
  (`discord_*_sine_*`, `rra_sine_*`)

Later rulings that the releases of 2026-12-07 carry:

- an **infinite** value is an error, checked before any NaN is filled (ruling 32;
  `interpolate_nan_after_inf`, `interpolate_nan_before_inf`)
- RRA reports a grammar-rule interval only if an interval of **its length** starts outside
  its exclusion zone (rulings 36 and 47; `rra_sine_repeat`, `rra_sine_bump`)

## Regenerating goldens

When all three implementations agree on an intentional behavior change, refresh the
expectations from saxpy. The script rewrites only the cases whose goldens saxpy owns
(`discord_bruteforce`, `discord_hotsax`, `sax_via_window` aligned to Python, not xfail),
and only when a value changed. After `./scripts/bootstrap.sh`, saxpy at its pinned commit is
installed in `.build/python-venv`:

```bash
.build/python-venv/bin/python scripts/export_goldens.py
git diff cases/
```

Review the diff before committing. A rewritten case records the saxpy version and commit in
`generated_by`. `export_goldens.py --check` writes nothing and exits 1 if any golden would
change; CI runs it after the suite. It compares the regenerated values exactly, not within a
case's tolerance. It has been run only on x86-64 (the GitHub ubuntu runner and one Linux
machine, NumPy 1.26 to 2.5); on arm64, such as an Apple Silicon Mac, it is untested and may
report last-digit differences.

Known limitation: `generated_by` takes the commit from the git repository that contains the
imported saxpy package. A non-editable saxpy installed in a venv inside another git checkout
(for example a `.venv` in this clone) records that checkout's commit. Bootstrap installs saxpy
editable from its pinned clone, so CI and the steps above are not affected.

## RRA vs HOT-SAX wall-clock (benchmark)

These tables measure **Java end-to-end wall time** on GrammarViz's RRA and HOT-SAX paths.
They are **not** golden conformance checks: tier-B RRA asserts **region overlap**, not
identical spans or run time. NN distances from the two algorithms are not comparable
(fixed-window z-normalization vs length-normalized grammar spans).

Regenerate after stack upgrades (run `./scripts/bootstrap.sh` first):

```bash
./scripts/bench_rra_hotsax.sh --update-readme
```

`--check-readme` instead exits 1 if the tables below would change. Case definitions live
in [`cases/bench_rra_hotsax.json`](cases/bench_rra_hotsax.json). The long tiled rows repeat
`chfdbchf15_1.csv` with a small per-cycle drift so the cycles are not exact clones
(verbatim tiling can stall HOT-SAX).

**What drives the result.** HOT-SAX prunes with SAX-word frequencies but still
traverses the full word index. RRA pays upfront for parallel SAX, RePair, and rule-interval
construction, then evaluates fewer variable-length grammar-rule candidates. jmotif-sax 2.0.3
made each HOT-SAX distance about 3× cheaper, and since then HOT-SAX has the lower wall-clock on
every row below. That includes the tiled 50k and 100k series, where RRA was faster with
jmotif-sax 2.0.2 (0.23× and 0.37× in the July 2026 tables). RRA still computes far fewer
distances (see the distance-call table in the
[GrammarViz README](https://github.com/GrammarViz2/grammarviz2_src#readme)), and the gap is
smallest at `n = 50,000`. The RRA span cache ([grammarviz2_src#74](https://github.com/GrammarViz2/grammarviz2_src/pull/74)) made no measurable difference
here: the RRA columns were the same within run-to-run noise before and after it. The outcome
still depends on `(window, PAA, alphabet)`, the hardware, and how well the SAX string
compresses. These tables were measured on an AMD Ryzen 9 5950X, one run per row, at the
commits just before the jmotif-sax 2.0.3 and GrammarViz 3.0.6 releases; the release commits
change only version numbers and docs.

<!-- bench-rra-hotsax:start -->
_Generated 2026-12-03 16:45 UTC by `./scripts/bench_rra_hotsax.sh --update-readme` (GrammarViz `grammarviz2_src`, jmotif-sax `jmotif-java`, `k=1`, `seed=0`, NR=`NONE`, z=`0.01`)._

**Short series (ecg0606, `n = 2,299`)**

| Parameters | HOT-SAX | RRA | RRA / HOT-SAX |
|------------|---------|-----|---------------|
| `w=120, p=4, a=4` | 39 ms | 146 ms | 3.74× slower |
| `w=100, p=4, a=4` | 39 ms | 135 ms | 3.46× slower |
| `w=150, p=7, a=4` | 50 ms | 142 ms | 2.84× slower |

**Longer ECG-like series (`w=100, p=4, a=4`)**

| Series | `n` | HOT-SAX | RRA | RRA / HOT-SAX |
|--------|-----|---------|-----|---------------|
| ecg0606 baseline | 2,299 | 39 ms | 136 ms | 3.49× slower |
| chfdbchf15 | 15,000 | 126 ms | 477 ms | 3.79× slower |
| chfdb tiled+drift 50k | 50,000 | 2079 ms | 2231 ms | 1.07× slower |
| chfdb tiled+drift 100k | 100,000 | 4189 ms | 8952 ms | 2.14× slower |

Ratios **below 1.0×** (shown as “faster”) mean RRA had lower wall-clock on that row.
<!-- bench-rra-hotsax:end -->

The same comparison appears in the [GrammarViz anomaly tutorial, §2.4](https://grammarviz2.github.io/grammarviz2_site/anomaly/experience-a2/#24-wall-clock-scaling-rra-vs-hot-sax).

## Sequitur vs RePair as RRA grammar backends (benchmark)

A comparison of the two grammar induction algorithms as grammar backends for RRA; it is
**not** a conformance check. Both algorithms consume the **identical single-threaded SAX
discretization** per cell, so the differences come from grammar induction alone. The
driver is [`drivers/java/SequiturVsRepairBench.java`](drivers/java/SequiturVsRepairBench.java):
compile it against a GrammarViz fat jar and the GI jar, like `RRAvsHotsaxBench`, and run it
with `--repo-root <dir> --dataset <file>` and an optional `--tile-length <n>`. It reads the
series from `<dir>/datasets/<file>`; the long real series below come from
[`grammarviz2_src/data/`](https://github.com/GrammarViz2/grammarviz2_src/tree/master/data).

<!-- bench-sequitur-repair:start -->
_Measured 2026-07-26 on Apple Silicon, JDK 21, GI master (post de-static refactor `21b8ca9`),
grid `w×p×a ∈ {100,120,160,200}×{4,6,8}×{4,6}` (6 cells), `k=3`, `seed=0`, NR=`EXACT`, z=`0.01`.
Full per-cell JSON in the bench output; the summary below is the grid trend, not a single cell._

**Grammar inference wall-clock (Sequitur is faster; the gap grows with series length)**

| Series | `n` | Sequitur infer | RePair infer | speedup |
|--------|-----|---------------|---------------|---------|
| mitdbx_108 (ECG) | 21,600 | 5–17 ms | 10–41 ms | ~2–6× |
| dutch_power_demand | 35,039 | 11–31 ms | 22–100 ms | ~2–6× |
| ap1 (smooth AP) | 100,001 | 0–3 ms | 1–4 ms | — (tiny grammars) |
| usgs_james_river | 245,839 | 24–149 ms | 127–989 ms | ~4–7× |
| 318_signal1 (physio) | 586,086 | 0.1–2.3 s | 0.4–11.4 s | ~3–5× |

**Grammar shape.** On real (non-tiled) series **RePair is consistently more compact**:
Sequitur emits ~1.2–1.5× more rules at a comparable size proxy, in a flatter hierarchy.
On drift-tiled periodic data this inverts (Sequitur captures long exact repeats with far
fewer rules), so tiled benchmarks overstate Sequitur's compactness.

**Downstream RRA.** Mixed. On the largest series RRA over RePair's more compact grammar is
often faster (318_signal1 `w=200`: 17.1 s vs 29.8 s), which can cancel Sequitur's inference
advantage end to end; on mid-size series the backends are comparable. **Top-1 discord
positions disagree between backends in nearly every cell**, although both usually land in
the same anomalous neighborhood (e.g. mitdbx ~10,050–11,160). The grammar backend therefore
acts as an RRA hyper-parameter; scoring discords against annotated ground truth is the next
step before preferring either.

**Parallel sweeps.** Since the de-static refactor (isolated `SequiturGrammar` contexts),
Sequitur inferences parallelize cleanly: a 6-thread sweep of the grid runs
**~2.4–3.5× faster** than a sequential one on every series tested.
<!-- bench-sequitur-repair:end -->

## Git hooks (optional)

To block accidental commits of Cursor/Claude/audit artifacts, run once per clone:

```bash
./scripts/install-git-hooks.sh
```

`.gitignore` already excludes these paths; the hook is a second line of defense.

## License

GPL-2.0 — see [LICENSE](LICENSE).
