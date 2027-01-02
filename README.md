# jmotif-conformance — cross-language golden tests for the jMotif SAX stack

[![conformance](https://github.com/jMotif/jmotif-conformance/actions/workflows/conformance.yml/badge.svg)](https://github.com/jMotif/jmotif-conformance/actions/workflows/conformance.yml)
[![License](https://img.shields.io/github/license/jMotif/jmotif-conformance)](LICENSE)

jmotif-conformance holds the shared golden tests for the jMotif SAX stack in Java, R and Python.
Each implementation runs the same JSON cases, and the harness compares its output with the
expected outputs (goldens) committed in `cases/`. [saxpy](https://github.com/seninp/saxpy)
generates the goldens of the SAX and discord cases; the others are set by hand or from another
implementation. The suite is for the maintainers of the three implementations and for anyone
who wants to check that they agree.

`scripts/pin_versions.env` pins every upstream project to a commit, so a green run is
reproducible. All six were pinned on 2026-12-28 to master commits: jmotif-sax `c44aaa7`
(2026-12-18, 2.1.1-SNAPSHOT), jmotif-gi `0ecbc12` (2026-12-18, 2.2.1-SNAPSHOT), SAX-VSM
`b3be950` (2026-12-18), GrammarViz `10ce2b0` (2026-12-23, after 3.2.0), jmotif-R `e30ef17`
(2026-12-22, after 1.4.0; includes Sequitur and the RRA `grammar` argument from
jMotif/jmotif-R#77) and saxpy `4a7ae0a` (2026-12-23, after 2.5.0; includes Sequitur and the
RRA `grammar` argument from seninp/saxpy#63 and RePair reserved tokens from
seninp/saxpy#73). jmotif-R is on [CRAN](https://cran.r-project.org/package=jmotif) as
`jmotif`, and saxpy on [PyPI](https://pypi.org/project/saxpy/).

**The jMotif SAX stack:** [jmotif-sax](https://github.com/jMotif/SAX) (Java: SAX, HOT-SAX, EMMA) · [jmotif-gi](https://github.com/jMotif/GI) (Java: Sequitur, RePair) · [sax-vsm](https://github.com/jMotif/sax-vsm_classic) (Java: SAX-VSM) · [GrammarViz](https://github.com/GrammarViz2/grammarviz2_src) (Java: GUI, RRA) · [jmotif-R](https://github.com/jMotif/jmotif-R) (R) · [saxpy](https://github.com/seninp/saxpy) (Python) · **jmotif-conformance** (shared tests)

**Contents:** [Requirements](#requirements) · [Quick start](#quick-start) · [Layout](#layout) · [Conventions](#conventions) · [What is checked](#what-is-checked) · [Expected failures](#expected-failures) · [Regenerating goldens](#regenerating-goldens) · [Performance](#performance) · [Development](#development) · [License](#license)

## Requirements

- bash, `git` and `unzip` (bootstrap reads the jmotif-sax version from each fat jar)
- JDK 21+ (`java` and `javac`)
- Maven 3.9.0 or newer (`mvn`)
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
GrammarViz and sax-vsm run the jmotif-sax that is bundled in their fat jars. When a project
declares the pinned version, the jar holds the pinned build; otherwise it holds the Maven
Central release of the declared version. The bootstrap log lists which one each uses.

Run a single implementation or case:

```bash
./scripts/run_all.sh --impl python
./scripts/run_all.sh --impl java --case cases/discord_bruteforce_ecg800.json
```

`--impl` takes `java`, `r`, `python`, or `all` (the default). `--case` takes a path relative
to the current directory or to `cases/`.

The run prints one line per check: `OK`, `FAIL`, `XFAIL` for an expected failure, `XPASS` for
an expected failure that passed, `SKIP` for an implementation the case is not aligned to. It
ends with the totals, which at the current pins read
`316 checks: 307 passed, 0 failed, 9 expected failures`.
The run exits non-zero when a check fails; when a case is malformed (an unknown `expect` key,
a missing or empty `aligned` list, an unknown language name); when an expected failure passes
and every check listed for it ran; or when no check ran.

## Layout

```text
cases/      JSON case definitions and expected outputs (goldens)
datasets/   shared input series and strings
drivers/    thin per-language runners
schema/     JSON schema of a case file
scripts/    bootstrap, run_all, export_goldens, the benchmarks
tests/      unit tests for the harness (pytest)
```

## Conventions

The cases assume the rules below. In the last column, **2.0** means that jmotif-sax 2.0.0,
saxpy 2.0.0 and jmotif-R 1.3.0 introduced the rule. **2026-12** means that the rule holds
across the stack since the releases of 2026-12-06 and 2026-12-07: jmotif-sax 2.1.0, jmotif-gi
2.2.0, GrammarViz 3.1.0, jmotif-R 1.4.0 and saxpy 2.2.0. **Masters** means the pinned master
commits of GrammarViz (since 3.2.0), jmotif-R (after 1.4.0) and saxpy (since 2.5.0).

| Rule, and the cases that pin it | Since |
|---------------------------------|-------|
| z-normalization uses the **population** standard deviation (divide by `n`) | 2.0 |
| PAA uses fractional segment boundaries | 2.0 |
| a value exactly on a Gaussian breakpoint maps to the symbol **above** the cut | 2.0 |
| discord search compares **z-normalized** subsequences | 2.0 |
| distance ties break on the **lowest index** | 2.0 |
| trivial matches within ±(`window` − 1) are excluded | 2.0 |
| a window whose standard deviation is below the z-normalization threshold z-normalizes to **zeros** (`sax_via_window_flat`) | 2026-12 |
| the z-normalization threshold must be **finite and > 0**; 0, a negative value, NaN or +Infinity is an invalid argument (`sax_via_window_threshold_*`, `discord_*_threshold_*`) | 2026-12 |
| NaN is **imputed** by linear interpolation before any other work (`interpolate_nan_*`, `*_nan_runs`) | 2026-12 |
| an **infinite** value is an error, checked before any NaN is filled (ruling 32; `interpolate_nan_after_inf`, `interpolate_nan_before_inf`) | 2026-12 |
| a best discord with nearest-neighbor distance below **1e-9** is not reported (`discord_*_sine_*`, `rra_sine_*`) | 2026-12 |
| RePair substitutes left to right and breaks ties between equally frequent digrams by **first occurrence** (`rra_rw300_seed152_exact_tail`) | 2026-12 ([jMotif/GI#35](https://github.com/jMotif/GI/pull/35)) |
| RRA reports a grammar-rule interval only if an interval of **its length** starts outside its exclusion zone (rulings 36 and 47; `rra_sine_repeat`, `rra_sine_bump`) | 2026-12 |
| under `EXACT` and `MINDIST`, an RRA rule occurrence over tokens `t_start..t_end` spans `[indexes[t_start], last_window + window)`, where `last_window` is the **last window of `t_end`'s run** (`indexes[t_end + 1] - 1`, or `n - window` for the last token) (ruling of 2026-12-15; `rra_ecg_exact_run_end`, `rra_rw300_seed23_w22_exact_last_token`, `rra_rw300_seed64_w27_exact_same_rule`, `rra_rw300_seed30_mindist_run_end`) | masters |
| an uncovered stretch that touches **either end** of the series is an RRA candidate only with at least `max(2, paa, window)` points; an interior one needs `max(2, paa)` (ruling of 2026-12-15; `rra_rw300_seed30_exact_short_tail`, `rra_rw300_seed152_w88_exact_short_head`, `rra_rw300_seed30_w24_exact_tail_one_window`) | masters |

A *ruling* (for example, ruling 32) is a numbered decision of the maintainer on behavior that
the three implementations must share. A *finding* (`CONF-33`, `R-4`) is a numbered issue in
one project, named by its prefix: `CONF` this suite, `PY` saxpy, `R` jmotif-R, `GI` jmotif-gi,
`GV` GrammarViz. [`CHANGELOG.md`](CHANGELOG.md) and the case files cite both; this repository
holds no list of either.

## What is checked

Every operation runs on Java, R, and Python. Cases fall into two tiers by how closely the
implementations can agree:

- **Tier A, exact.** Deterministic outputs are compared value for value (integer positions
  and strings exactly; floats within an absolute tolerance).
- **Tier B, region level.** RRA takes its candidates from grammar-rule intervals of varying
  length, so exact spans can differ between implementations; seven cases assert overlap or
  count only, ten pin the exact top span (`top_discord`), and two pin all three rank-ordered
  spans (`rra_discords`) (see [RRA region checks](#rra-region-checks)).

| Operation | Tier | Checked | Tolerance or criterion |
|-----------|:----:|---------|------------------------|
| `interpolate_nan` | A | every imputed value, bit for bit, and the same bits in all three languages | exact (bits) |
| `sax_via_window` | A | every window's SAX word (`NONE`, `EXACT`, `MINDIST`), the same in all three languages; the number of windows; pinned words, including the last window | exact |
| `discord_bruteforce` | A | discord `position`; `nn_distance`; the number of discords (none on a repeated pattern) | `nn_distance` 1e-6 (1e-15 in the `sine_eps` cases) |
| `discord_hotsax` (`NONE`) | A | discord `position` + `nn_distance`; the number of discords. On the eleven inputs the two operations share, the goldens equal the brute-force goldens. | `nn_distance` 1e-6 (1e-15 in the `sine_eps` cases) |
| `repair` | A | R0 has no repeated digram; R0 expanded by the harness == input; R0 rule string and rules on short inputs (tie-free and first-occurrence tie-breaking) | exact |
| `sequitur` | A | R0 rule string and rules; decompress == input; no repeated digram in R0 | exact |
| `saxvsm_classify` | A | `correct`, `total`, `accuracy`, `error` at fixed parameters on CBF (`NONE`, `EXACT`, `MINDIST`, all-class ties and near ties), Gun_Point and a synthetic NaN-imputation dataset | `accuracy` 1e-12 |
| `saxvsm_cosine` | A | TF-IDF cosine similarity per class on explicit training and query word bags, including class-label preservation | `cosine` 1e-15 (default 1e-12) |
| `rra_discord` | B | see [RRA region checks](#rra-region-checks) | overlap ≥ 50%; exact top span in ten cases, all spans in two |

Each case file in `cases/` names its dataset (under `datasets/`), its parameters, and the
implementations it applies to (`aligned`). `schema/case.schema.json` describes the format,
including the `expect` keys each operation accepts.

RePair rule numbers are pinned on three short inputs: the two tie-free cases, `repair_abab`
and `repair_paper` (which also pins the expansion of rule 4), and
`repair_frequency_tie_first_occ` (which pins R0 and all three rules under first-occurrence
tie-breaking). On long SAX strings the cases check the decompression round-trip and the
no-repeated-digram guarantee on R0 instead of per-rule IDs. The Sequitur goldens are the
grammars from the Nevill-Manning & Witten paper, the shared RePair paper string, and
`sequitur_ecg_sax` on `datasets/ecg_sax_string.txt`.

The harness expands each grammar itself and compares the result with the input it loaded
from the case. In all three languages it expands R0 recursively through each rule's
right-hand side (`rule_string`) and also checks that every rule's `expanded_rule_string`
follows from its right-hand side.

### NaN imputation

Each implementation replaces NaN by linear interpolation before any other work: a run between
the valid values at `i0` and `i1` gets `x[i0] + (x[i1] - x[i0]) * (k - i0) / (i1 - i0)`,
evaluated in that order in double precision; leading NaN take the first valid value and
trailing NaN the last; a series with no valid value is an error.

The thirteen `interpolate_nan` cases give their values as strings, since JSON has neither NaN nor
infinity. Each driver prints the 64-bit pattern of every input and output value, and the
harness compares them bit for bit with the case and, under the `expect` key
`interpolated_bits_agree`, across the three languages. A case fails if a driver parses an
input string to bits that differ from the result of Python's `float()`. An expected `"NaN"`
accepts any NaN pattern, because the sign of a NaN that arithmetic produces depends on the
CPU (x86-64 sets it, arm64 does not). The `*_nan_runs` cases check that SAX, the two discord
searches and RRA give, on a series with NaN, the result for the imputed series; each has an
`_imputed` case as its control.

### Discord distance cutoff

When the best remaining discord has a nearest-neighbor distance below `1e-9`, the window
repeats elsewhere in the series except for rounding; the search does not report it and stops.
The `sine` cases check this on `sin(2*pi*k/50)`, `k = 0..599`, at window 50. Brute force and
HOT-SAX report no discord on the plain series and two with a bump at 300..310. Two pairs of
cases (`*_sine_eps*`) pin the value `1e-9`: with `x[300]` raised by `2e-9` the
nearest-neighbor distance is 2.8e-9 and both searches report one discord; raised by `5e-10`
it is 7e-10 and they report none.

RRA on the repeated sine (`rra_sine_repeat`: window 50, PAA 5, alphabet 4, `NONE`) reports no
discord. With the bump (`rra_sine_bump`, same parameters) it reports two, and both overlap
the bump. Three `expect` keys check the list of spans: `rra_discord_count` checks its length,
`expect.rra_discords` checks every span in rank order (and therefore its length), and
`rra_discords_in_region` checks that there is at least one and that each overlaps a region.
The driver's output JSON uses the same field name (`rra_discords`) to report every discord
found; it is a separate key from the case's `expect.rra_discords` key, and those three checks
read it. When a driver finds none it omits `top_discord`, and the checks that need
`top_discord` fail.

### Error cases

A case whose `expect` is `{"raises": {"message_contains": "finite and > 0"}}` passes only when
the call is rejected: Java with an `IllegalArgumentException`, Python with a `ValueError`,
R with an error, each with a message that contains the given text (case ignored). The check
fails if the call returns a result or raises any other exception type. R has no separate
invalid-argument error, so for R only the message test tells a rejected argument from another
failure. `raises` cannot be combined with other checks, and only a case that expects `raises`
may set a z-normalization threshold ≤ 0, `"Infinity"` or `"NaN"` (strings, since JSON has
neither). `interpolate_nan_all_nan` gives one text per language
(`{"java": ..., "r": ..., "python": ...}`), because the implementations word that error
differently and a shared text such as `"NaN"` would also match an unrelated error such as
`could not find function "interpolate_nan"`.

### RRA region checks

RRA (Rare Rule Anomaly) is exact over its candidate set; the candidates come from the grammar,
so RRA can miss a discord that brute force finds. The suite has nineteen RRA cases, and at the
current pins Java, R and Python report the same result in all nineteen. Seven assert overlap,
not equal spans: they give `[431, 532)` and `[430, 551)` on ecg0606 at windows 100 and 120,
`[2042, 2199)` at window 150, `[283, 386)` on `rra_nan_runs` and its control, `[302, 353)` and
`[250, 304)` on `rra_sine_bump`, and no discord on `rra_sine_repeat`. Of the other twelve,
ten give the exact top span in the `expect` key `top_discord` (`{"start": ..., "end": ...}`),
and two (`k = 3`) give all three rank-ordered spans in `rra_discords`; see the table below.

The ecg0606 cases at windows 100 and 120 (PAA 4, alphabet 4, `NONE`, `seed = 0`) check, in
each language:

- that the HOT-SAX top discord is the exact discord, 430 at both windows;
- that the RRA top span overlaps the HOT-SAX discord window and the ground-truth anomaly
  region `[400, 560)`;
- that the three languages' RRA top spans overlap one another (consensus).

Each overlap must cover at least 50% of the window and at least 50% of the RRA span (of each
span, for consensus). The first condition rejects a span that only touches the region; the second
rejects a span much longer than the region, such as one over the whole series. At the current
pins every overlap in these two cases covers at least 98% of the window and of the span; on
`rra_rw300_seed152_exact_tail`, which uses the same 50% rule, the overlap with the HOT-SAX window
covers 97% of the window and 91% of the span. At window 150 all three languages miss the anomaly
region, and the case `rra_ecg_top_region_w150` records this as an expected failure.

Not checked:

- the exact `start` and `end` of the top discord, outside the twelve cases that use `top_discord` or `rra_discords`;
- whether index 430 lies strictly inside the RRA span;
- the `rule_id` of the winning interval;
- the exact `nn_distance`;
- the distance-call count and the search trajectory;
- multi-discord ordering beyond the primary region, outside the two `k = 3` cases that pin all spans in `rra_discords`.

Twelve cases pin exact spans (PAA 4 and alphabet 4 in all twelve; ten with `top_discord` and
two with `rra_discords`): eight RePair cases (seven under `EXACT` and one under `MINDIST`)
pin the ruling of 2026-12-15 (see [Conventions](#conventions); each case file gives the spans
at the pins before the ruling), `rra_ecg_multi_discord_repair` runs RePair under `NONE` with
`k = 3` (`rra_discords`), and three cases set `params.grammar` to `"sequitur"` (one each
under `NONE`, `EXACT` with `k = 3` via `rra_discords`, and `MINDIST`, each producing a top
span distinct from RePair on the same input).

| Case | Window | Checks | Span |
|------|-------:|--------|------|
| `rra_ecg_exact_run_end` | 100 | where a rule occurrence ends | `[383, 494)` |
| `rra_rw300_seed23_w22_exact_last_token` | 22 | the run end of the last token | `[21, 45)` |
| `rra_rw300_seed64_w27_exact_same_rule` | 27 | the run end in the search among a rule's own occurrences | `[209, 237)` |
| `rra_rw300_seed30_mindist_run_end` | 30 | the run end under `MINDIST` | `[102, 110)` |
| `rra_rw300_seed30_exact_short_tail` | 30 | an uncovered stretch at the end, shorter than the window, is no candidate | `[225, 234)` |
| `rra_rw300_seed152_w88_exact_short_head` | 88 | an uncovered stretch at the start, one point shorter than the window, is no candidate | `[178, 208)` |
| `rra_rw300_seed30_w24_exact_tail_one_window` | 24 | an uncovered stretch at the end, one window long, is a candidate | `[276, 300)` |
| `rra_rw300_seed152_exact_tail` | 30 | the same, 32 points long | `[268, 300)` |
| `rra_ecg_multi_discord_repair` | 100 | multi-discord (`k = 3`, `NONE`, RePair) all three spans in rank order | `[431, 532)`, `[318, 419)`, `[18, 119)` |
| `rra_ecg_exact_sequitur` | 100 | Sequitur grammar (`EXACT`, `k = 3`, all three spans; vs RePair `[383, 494)`) | `[419, 524)`, `[1715, 1874)`, `[670, 784)` |
| `rra_ecg_none_sequitur` | 60 | Sequitur grammar (`NONE`, `k = 1`, vs RePair `[357, 418)`) | `[431, 492)` |
| `rra_ecg_mindist_sequitur` | 60 | Sequitur grammar (`MINDIST`, `k = 1`, vs RePair `[410, 477)`) | `[1425, 1503)` |

The Java driver selects its grammar from optional `params.grammar` (`"repair"` by default,
or `"sequitur"`, forwarded via `--grammar`): RePair builds rule intervals with
`RePairFactory.buildGrammar` and `RePairGrammar.buildIntervals`, while Sequitur runs
`SequiturFactory.runSequitur` and `SequiturFactory.updateRuleIntervals`. Both paths then call
`RRAIntervalBuilder.buildFromGrammarRules` with the SAX window, as the GrammarViz CLI calls
it. That adds every uncovered run of at least `max(2, paa)` points,
or of at least `max(2, paa, window)` points when the run touches either end of the series. The
driver and the two benchmark drivers need a GrammarViz after 3.1.0
(GrammarViz2/grammarviz2_src#107). Like the GrammarViz CLI, the driver imputes NaN first, with
GrammarViz's `NaNImputation`, and seeds the phase-2 shuffle (the CLI with 0, the driver with the
case's `seed`). It differs from the CLI in one way: SAX runs single-threaded. With the CLI's
two-thread `ParallelSAXImplementation` the spans start at the same points on the three ecg0606
cases under `NONE` and on `rra_sine_bump`; span ends and the other cases were not compared. The
driver does not use the pruned-RRA path.

## Expected failures

A case with an `xfail` entry records a known disagreement and names the checks that are
expected to fail, each a language or `consensus`:

```json
"xfail": {"reason": "what fails and why", "findings": ["PY-1", "R-3"],
          "checks": ["python", "r", "consensus"]}
```

A listed check that fails prints `XFAIL` and does not fail the run. A check that is not
listed is judged as in any other case, so a new failure there prints `FAIL`. A listed
check that passes prints `XPASS`, and the case line names it under "now passing". When every
listed check ran, an `XPASS` fails the run until that check, its findings and the reason are
edited out of the xfail entry. When `--impl` leaves a listed check out (the consensus check
never runs with one language), an `XPASS` is reported without failing the run. A malformed
xfail entry is an error like any other.

At the current pins six cases account for nine expected failures.
`rra_ecg_top_region_w150` (CONF-33) fails in Java, R and Python; the three spans agree, so
its consensus check passes (see [RRA region checks](#rra-region-checks)). Until jmotif-R
1.5.0, R fails `saxvsm_cosine_oov` and `saxvsm_cbf_near_tie` (R-30),
`saxvsm_tfidf_numeric_labels` (R-31) and `repair_reserved_tokens` (R-29). Until saxpy
2.6.0, Python fails `saxvsm_cbf_tie` and `saxvsm_cbf_near_tie` (PY-33).

## Regenerating goldens

When all three implementations agree on an intentional behavior change, refresh the goldens
from saxpy. The script rewrites only the cases whose goldens saxpy owns (`discord_bruteforce`,
`discord_hotsax`, `sax_via_window`; aligned to Python, not xfail, not an error case), and
only when a value changed. After `./scripts/bootstrap.sh`, saxpy at its pinned commit is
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

Known limitation: `generated_by` records the commit of the git repository that contains the
imported saxpy package, so run the script from the bootstrap venv, where saxpy is installed
editable from its pinned clone.

## Performance

### RRA against HOT-SAX: wall-clock time

These tables give Java end-to-end wall-clock time on GrammarViz's RRA and HOT-SAX paths; they
are not conformance checks. Nearest-neighbor distances from the two algorithms are not
comparable (fixed-window z-normalization against length-normalized grammar spans). The tables
were generated on 2026-12-03 on an AMD Ryzen 9 5950X, one run per row, at the commits just
before the jmotif-sax 2.0.3 and GrammarViz 3.0.6 releases; those release commits change only
version numbers and docs. They have not been regenerated for the current pins. In three runs
at the pins of 2026-12-21, on two cores of the same CPU model while other jobs used
the machine, HOT-SAX was again faster on every row (RRA 1.63× to 5.84× slower).

Regenerate after stack upgrades with `./scripts/bench_rra_hotsax.sh --update-readme` (run
`./scripts/bootstrap.sh` first). Case definitions live in
[`cases/bench_rra_hotsax.json`](cases/bench_rra_hotsax.json). The long tiled rows repeat
`chfdbchf15_1.csv` with a small per-cycle drift so the cycles are not exact clones
(verbatim tiling can stall HOT-SAX).

**What drives the result.** HOT-SAX prunes with SAX-word frequencies but still traverses the full
word index. RRA pays upfront for parallel SAX, RePair, and rule-interval construction, then
evaluates fewer variable-length grammar-rule candidates. jmotif-sax 2.0.3 made each HOT-SAX
distance about 3× cheaper; before that, RRA was faster on the tiled 50k and 100k series. RRA
still makes fewer distance calls: in GrammarViz 3.1.0, on the 14 series of the table in the
[GrammarViz README](https://github.com/GrammarViz2/grammarviz2_src#readme), RRA made 68% to 97%
fewer than HOT-SAX (2026-12-18, one run of each, summed over three discords). In single runs of
GrammarViz 3.1.0 on the same 14 series that day, HOT-SAX finished first on 10 and RRA on 4;
several pairs lie within single-run noise, and the split changes between repeats. In the tables
below the gap is smallest at `n = 50,000`. The RRA span cache
([grammarviz2_src#74](https://github.com/GrammarViz2/grammarviz2_src/pull/74)) made no measurable
difference here: the RRA columns were the same within run-to-run noise before and after it. The
outcome still depends on `(window, PAA, alphabet)`, the hardware, and how well the SAX string
compresses.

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

### Sequitur against RePair as the grammar for RRA

This benchmark compares Sequitur and RePair as the source of RRA's grammar. It is not a
conformance check. Both algorithms consume the identical single-threaded SAX discretization
per cell, so the differences come from grammar induction alone. The driver is
[`drivers/java/SequiturVsRepairBench.java`](drivers/java/SequiturVsRepairBench.java):
compile it against a GrammarViz fat jar and the jmotif-gi jar, like `RRAvsHotsaxBench`, and
run it with `--repo-root <dir> --dataset <file>` and an optional `--tile-length <n>`. It reads
the series from `<dir>/datasets/<file>`; the long real series below come from
[`grammarviz2_src/data/`](https://github.com/GrammarViz2/grammarviz2_src/tree/master/data).

The block below is hand-written. It was measured on 2026-07-26 on Apple Silicon at jmotif-gi
commit `21b8ca9`, before jmotif-gi 2.1.0 and 2.2.0 and GrammarViz 3.1.0, and has not been
re-measured. One run of two of the five series at the pins of 2026-12-21 (x86-64, two
cores of a shared machine) had Sequitur inferring the grammar 1.8 to 4.7 times faster than
RePair on mitdbx_108 and 1.8 to 5.3 times faster on dutch_power_demand, with 1.01 to 1.36
times as many rules. The top discord had the same position under both algorithms in 3 of 6
cells on mitdbx_108 and in 2 of 6 on dutch_power_demand. The block below says the positions
disagree in nearly every cell.

<!-- bench-sequitur-repair:start -->
_Measured 2026-07-26 on Apple Silicon, JDK 21, jmotif-gi master (post de-static refactor
`21b8ca9`), six cells `(w,p,a)`: (100,4,4), (120,4,4), (100,6,4), (120,6,6), (160,8,4),
(200,8,6); `k=3`, `seed=0`, NR=`EXACT`, z=`0.01`. Full per-cell JSON in the bench output; the
summary below is the grid trend, not a single cell._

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

## Development

**Harness unit tests.** `python3 -m pytest tests` runs them, without a bootstrap or network
access. CI runs them first, then the bootstrap, the suite and the goldens check, on each push
and pull request to master and once a week.

**Adding a case.** Put the input under `datasets/` and write `cases/<id>.json`; `id`,
`operation`, `params`, `expect` and `aligned` are required, and `cases/repair_abab.json` is a
short example. For a discord case aligned to Python, `export_goldens.py` writes
`expect.discords` from saxpy; for a `sax_via_window` case it fills the words at the indices
listed in `expect.sax_windows`. The expected values of the other operations are set by hand
or from another implementation. Nothing else registers a case: `run_all` runs every
`cases/*.json` whose name does not start with `bench_`. Run the unit tests, which validate
every case against the schema, then `./scripts/run_all.sh --case cases/<id>.json`. Describe
the case in `CHANGELOG.md`, and update the totals in Quick start and the case counts in this
file.

**Bumping a pin.**

1. In `scripts/pin_versions.env`, set `<NAME>_REF` to the new commit and add a dated note
   above the pins. Exporting `<NAME>_REF` overrides the pin for one run without editing the
   file; setting `<NAME>_DIR` to an existing git checkout builds it as is without fetching or
   checking out.
2. Run `./scripts/bootstrap.sh`, then `./scripts/run_all.sh`. An expected failure that the
   new commit fixes fails the run with `XPASS` until its xfail entry is edited.
3. Run `.build/python-venv/bin/python scripts/export_goldens.py --check`. If a SAX or discord
   output changed, regenerate the goldens (see [Regenerating goldens](#regenerating-goldens)).
4. Update the pin-dependent text in this file: the pin sentence at the top, the totals in Quick
   start, the legend in Conventions if the release adds or changes a rule, every statement about
   the current pins (the spans and shares in RRA region checks, the case named in Expected
   failures) and the notes on the 2026-12-21 runs under Performance.
5. Record the bump, with the run's totals, in `CHANGELOG.md`.

**Git hooks.** `./scripts/install-git-hooks.sh`, run once per clone, installs a pre-commit
hook that blocks accidental commits of Cursor/Claude/audit artifacts. `.gitignore` already
excludes these paths; the hook also refuses a commit in which they were staged with
`git add -f`.

## License

[GPL-2.0-only](LICENSE).
