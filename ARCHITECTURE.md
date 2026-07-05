# tm-lab-research-starter — Architecture Specification

**Status:** design handoff, pre-sponsor
**Audience:** a later coding agent (Sonnet/Codex) and the two maintainers
**Maintainers:** Fabian Trigo (physics/computation/pipelines), Beatriz Mena (Medical Technology/biochemistry/QC)
**Scope:** reusable starter for small TM laboratory research projects at PUCV. Not a LIMS, not clinical, not patient-facing.

This document is the contract. If a decision here conflicts with "wouldn't it be cool to add X", this document wins until a sponsor forces a change.

---

## 1. Architecture Verdict

**Build now:** a single-repo, file-based, CLI-driven analysis pipeline with (a) a small set of tabular data contracts, (b) a schema validator, (c) a synthetic data generator, (d) a minimal QC engine, (e) a templated report, and (f) a `project.yaml` that carries all project-specific knobs. Everything runs offline on synthetic data with `make synthetic && make validate && make qc && make analyze && make report`.

**Do not build now:** no database, no web app, no API, no auth, no dashboard, no plugin/entry-point machinery, no ontology, no human/patient modeling, no instrument drivers, no cloud. No abstract "framework" layer that tries to anticipate every future analyte.

**Why this abstraction level.** The named project families (microbiology method validation, biochemical assays, qPCR, aquaculture biomarkers, teaching datasets) differ enormously in the *science* but converge on the same *bookkeeping*: you have samples, you group them into runs/batches on some instrument with some reagent lot, you measure something, some controls tell you whether the run is trustworthy, and you drop bad rows for stated reasons. That bookkeeping is the only thing safe to standardize. The measured quantity, its units, its statistics, and its plots are **not** safe to standardize — they are exactly what changes per sponsor.

So the design draws one hard line: **the common core owns the traceability skeleton and the pipeline mechanics; profiles own the science.** The core knows a measurement has a `sample_id`, a `run_id`, an `analyte`, a `value`, and a `unit`. It deliberately does **not** know what a valid `value` range is — that lives in a profile/config.

**Critical caveat — where a shared base becomes a burden.** The real risk here is not too little abstraction, it is a premature "profile engine." If the coding agent builds a dynamic profile-loading system with registries, hooks, and inheritance before a second real project exists, that machinery becomes load-bearing and un-deletable. Mitigation: profiles are **plain config + a plain function**, discovered by a dict lookup, not a plugin system. Two real projects must exist before any abstraction is extracted from them. Until then, duplication is cheaper than the wrong abstraction. This is stated again as a hard rule in §11.

---

## 2. Common Core

For each candidate, the question is only: *does standardizing this constrain the science?* If yes → keep it out of core.

| Item | In core? | Rationale / what it protects |
|---|---|---|
| **Protocol metadata** (free-text + a few structured fields) | **Core (thin)** | Every project has a protocol. Core stores it as markdown + a small YAML front-matter (title, version, author, date). It does **not** try to model protocol *steps* — that would be an ontology. Protects traceability without modeling the science. |
| **Sample table** | **Core** | `sample_id` + provenance is universal. The *sample type* is a config value, not a schema change. Protects against re-inventing sample bookkeeping per project. |
| **Run/batch table** | **Core** | Grouping measurements by run/instrument/reagent-lot/operator/date is universal and is the backbone of QC and traceability. |
| **Measurement table** | **Core** | Long/tidy `(sample_id, run_id, analyte, value, unit, replicate)` is universal. The *set of analytes* and *valid ranges* are config, not core. |
| **QC table (control results)** | **Core (engine) + config (limits)** | The *mechanism* (compare control values to expected mean/SD, flag warn/reject) is universal. The *limits and rules* are config/profile. |
| **Instruments table** | **Core** | Traceability requirement. Tiny, cheap, universal. |
| **Reagent lots table** | **Core** | Lot-to-lot variation is a first-order QC concern in every wet lab. Cheap to carry, expensive to retrofit. |
| **Exclusions table** | **Core** | "Which rows did we drop and why" is a reproducibility and integrity requirement across all projects. Must be explicit, never silent. |
| **Data dictionary** | **Core (generated)** | Auto-generated from the schema definitions so it can never drift from the contracts. Not hand-maintained. |
| **Validation rules** | **Core (engine) + config (thresholds)** | Structural validation (types, required columns, referential integrity, nullability) is core. Value-range/domain rules are config/profile. |
| **Report generation** | **Core (skeleton) + profile (results section)** | The report *structure* is universal. The *main results* section is profile-supplied. |
| **Synthetic data generator** | **Core (framework) + profile (generators)** | The harness (seeded RNG, write to `data/synthetic/`, inject defects) is core. The *distributions and analytes* are per-profile generators. |
| **Statistical analysis** | **Profile only** | This is the science. Core provides no statistics beyond descriptive summaries used in validation/QC. Protects us from baking a method assumption into the base. |
| **Plots** | **Profile only** (except Levey-Jennings, which is QC and universal) | Plot choice is scientific. Core ships exactly one plot: the QC control chart. |

**Core rule of thumb:** if removing a sponsor never removes the need for it, it is core. If a different analyte would change it, it is profile.

---

## 3. Project-Specific Extension Model

**Mechanism (deliberately boring):**

- A **profile** is a directory `src/tmlab/profiles/<name>/` exposing three plain callables and one config fragment:
  - `synth(rng, config) -> dict[str, DataFrame]` — produce synthetic tables for this science.
  - `qc_rules() -> list[Rule]` — extra QC rule objects (each a small dataclass, see §9).
  - `analyze(tables, config) -> AnalysisResult` — the profile's statistics + figures.
  - `defaults.yaml` — profile-specific config defaults (analytes, units, limits, plot list).
- Profiles are found by a **dict lookup** `PROFILES = {"biochemical_assay": ..., ...}`. No entry points, no dynamic import scanning.
- Adding a project = pick a profile in `project.yaml`, then edit that profile's `defaults` in config (or, if truly new, copy the nearest profile directory and specialize). **Copy-to-specialize is the intended path for a genuinely new project type.** Forking one file beats bending a generic one.
- The **core never imports a profile directly**; the CLI resolves `config.profile` → callable. This keeps core deletable and profiles independent.

What every profile inherits for free: all seven data contracts, the validator, the exclusions/traceability tables, the QC engine mechanics, the report skeleton, the synthetic harness, the CLI.

| Profile | Extra fields (on measurements/runs) | Expected plots | Expected QC checks | Expected statistics | Stays OUT of core |
|---|---|---|---|---|---|
| **microbiology_method_validation** | `method` (reference/candidate), `result_qualitative` (pos/neg), `cfu_count`, `dilution`, `incubation_h`, `atmosphere` (e.g. Campyair) | 2×2 agreement plot; CFU scatter reference vs candidate | positive/negative control growth as expected; contamination flag on blanks | sensitivity/specificity, Cohen's κ, agreement CI; optional CFU regression | the categorical result ontology; species-specific media logic |
| **biochemical_assay** | `concentration`, `abs` (absorbance), `dilution_factor`, `calibrator_level` | calibration curve; Bland–Altman vs reference; residuals | control within mean ± k·SD (Levey-Jennings); Westgard-lite hooks | linearity (R², LoD/LoQ optional), recovery %, precision (CV%), method comparison | the specific analyte panel and clinical reference ranges |
| **qpcr_validation** | `target`, `ct` (cycle threshold), `efficiency`, `standard_copies`, `ntc_flag` | standard curve (Ct vs log copies); amplification-efficiency bar; Ct replicate spread | NTC must be negative; standard curve efficiency in [90,110]%; replicate ΔCt threshold | efficiency from slope, R² of standard curve, LoD, inter/intra-run CV of Ct | assay/target chemistry; primer design |
| **aquaculture_biomarkers** | `species`, `tissue`, `biomarker`, `concentration`, `body_metric` (e.g. weight) | biomarker distribution by group; concentration vs body metric | pooled-sample control drift; matrix blank | group comparison (non-parametric default), correlation with body metric | species biology, husbandry variables |

**Note for the coding agent:** implement `biochemical_assay` and `qpcr_validation` fully as the two reference profiles (they exercise both continuous-calibration and threshold-based QC). Stub `microbiology_method_validation` and `aquaculture_biomarkers` as thin, working-but-minimal profiles so the extension seam is proven by more than one example without over-investing before a sponsor exists.

---

## 4. Proposed Repository Structure

```
tm-lab-research-starter/
├── README.md                     # what this is, quickstart, hard scope limits
├── ARCHITECTURE.md               # this document
├── LICENSE
├── project.yaml                  # the one file a collaborator edits (see §6)
├── Makefile                      # synthetic / validate / qc / analyze / report
├── pyproject.toml                # deps, entry for `tmlab` CLI, tooling config
├── .gitignore                    # ignores data/real/**, reports/out/**
│
├── protocol/
│   └── protocol.md               # markdown + YAML front-matter, human-authored
│
├── metadata/
│   ├── data_dictionary.md        # GENERATED from schemas — do not hand-edit
│   └── codelists.yaml            # small controlled vocabularies (units, flags)
│
├── data/
│   ├── synthetic/                # generated demo data (committed, small)
│   └── real/                     # gitignored; empty placeholder + .gitkeep
│
├── src/tmlab/
│   ├── __init__.py
│   ├── cli.py                    # argparse/typer entry: the make targets map here
│   ├── config.py                 # load+validate project.yaml -> typed object
│   ├── schemas.py                # the 7 data contracts (single source of truth)
│   ├── validate.py               # structural + referential + config-range checks
│   ├── qc.py                     # QC engine + Levey-Jennings + rule protocol
│   ├── report.py                 # renders report from a context dict
│   ├── synth.py                  # synthetic harness (seeded, defect injection)
│   ├── io.py                     # csv/parquet read/write, path resolution
│   └── profiles/
│       ├── __init__.py           # PROFILES = {name: module} dict lookup
│       ├── biochemical_assay/
│       ├── qpcr_validation/
│       ├── microbiology_method_validation/   # thin stub
│       └── aquaculture_biomarkers/           # thin stub
│
├── notebooks/
│   └── 01_explore.ipynb          # optional human exploration; not in pipeline
│
├── reports/
│   ├── template.md.j2            # report skeleton (Jinja2)
│   └── out/                      # gitignored generated reports + figures
│
├── examples/
│   └── biochemical_assay/        # a fully worked run on synthetic data
│
└── tests/
    ├── test_schemas.py
    ├── test_validate.py
    ├── test_synth.py
    ├── test_qc.py
    └── test_pipeline.py          # end-to-end on synthetic data
```

**What this protects:** flat, obvious, greppable. A collaborator finds the one file they edit (`project.yaml`). `data/real/` is gitignored so real data can never be committed by accident. Generated artifacts (`reports/out/`, `data/real/`) never pollute git. `src/tmlab/` is importable and testable; profiles are visibly separable and deletable.

---

## 5. Data Contracts

Tidy/long format throughout. All tables are CSV (human-diffable) with an optional Parquet mirror for size. Schemas live only in `src/tmlab/schemas.py`; the data dictionary is generated from them. IDs are opaque strings the *project* assigns (e.g. `S0001`, `R2026-03`) — never derived from anything human.

**Universal prohibitions (apply to every table):** no name, initials, RUT/national ID, date of birth, address, contact, MRN, ficha clínica number, or any field that could re-identify a human. If a human-derived sample ever enters scope, the sample is referenced only by an opaque study-local `sample_id` and a separate, out-of-repo key map — never in this repository. The validator actively rejects columns whose names match a denylist (`rut`, `dni`, `nombre`, `name`, `dob`, `mrn`, `ficha`, `email`, `phone`, `address`).

### samples.csv
- **Required:** `sample_id` (unique), `sample_type` (from codelist), `collected_date` (ISO date, may be null if synthetic), `source_label` (opaque group/origin label, e.g. `batchA`, `lakeX`), `matrix` (e.g. serum, water, culture).
- **Optional:** `species`, `tissue`, `storage_temp_c`, `notes`.
- **Nulls allowed:** `collected_date`, all optional.
- **Validation:** `sample_id` unique & non-null; `sample_type` ∈ codelist; dates parse as ISO.
- **Never:** any human identifier; free-text that could carry PII (guard `notes` in the report by not printing it raw for human samples).

### runs.csv
- **Required:** `run_id` (unique), `run_date` (ISO), `instrument_id` (FK→instruments), `operator_code` (opaque initials-free code, e.g. `OP1`), `profile` (matches config).
- **Optional:** `reagent_lot_id` (FK→reagent_lots), `batch_label`, `temperature_c`, `notes`.
- **Nulls allowed:** `reagent_lot_id` (some methods have none), optional fields.
- **Validation:** `run_id` unique; `instrument_id` must exist; `reagent_lot_id` if present must exist; `run_date` parses.
- **Never:** operator real name; only an opaque code.

### measurements.csv
- **Required:** `measurement_id` (unique), `sample_id` (FK), `run_id` (FK), `analyte` (from config analyte list), `value` (float), `unit` (from codelist), `replicate` (int ≥1).
- **Optional:** profile fields (`abs`, `ct`, `cfu_count`, `concentration`, …), `flag` (free QC note), `raw_value`.
- **Nulls allowed:** `value` may be null **only** if `flag` explains why (e.g. `below_lod`); profile columns null when not applicable.
- **Validation:** referential integrity to samples & runs; `analyte` ∈ config analytes; `unit` ∈ config expected unit for that analyte (catches unit errors); `value` numeric; `(sample_id, run_id, analyte, replicate)` unique (catches accidental duplicate rows — deliberate duplicates use distinct `measurement_id` and are surfaced, not silently merged).
- **Never:** human identifiers.

### qc_runs.csv
- **Required:** `qc_id` (unique), `run_id` (FK), `control_name` (e.g. `L1`, `NTC`, `pos_ctrl`), `analyte`, `value` (float), `unit`.
- **Optional:** `control_lot_id` (FK→reagent_lots), `expected_mean`, `expected_sd`, `replicate`.
- **Nulls allowed:** `expected_mean`/`expected_sd` may be null → then limits come from config; else row overrides config.
- **Validation:** `run_id` exists; if expected_mean/sd null, config must supply them for `(control_name, analyte)`, else validation error.
- **Never:** human identifiers.

### exclusions.csv
- **Required:** `exclusion_id` (unique), `target_table` (samples|measurements|runs), `target_id`, `reason_code` (from codelist, e.g. `qc_reject`, `unit_error`, `contamination`, `operator_error`, `below_lod`), `excluded_by` (opaque code), `excluded_date` (ISO).
- **Optional:** `notes`.
- **Nulls allowed:** `notes`.
- **Validation:** `target_id` must exist in `target_table`; `reason_code` ∈ codelist. Exclusions are **additive and never delete rows** — analysis filters them out but they remain in the data for the audit trail.
- **Never:** human identifiers; a reason that reveals PII.

### instruments.csv
- **Required:** `instrument_id` (unique), `instrument_type` (e.g. spectrophotometer, thermocycler, incubator), `model_label`.
- **Optional:** `serial_label` (opaque), `last_calibration_date`, `location_label`, `notes`.
- **Nulls allowed:** all optional.
- **Validation:** `instrument_id` unique; dates parse.
- **Never:** anything tying the instrument to a named individual.

### reagent_lots.csv
- **Required:** `reagent_lot_id` (unique), `reagent_name`, `lot_label`.
- **Optional:** `expiry_date`, `received_date`, `vendor_label`, `notes`.
- **Nulls allowed:** all optional.
- **Validation:** `reagent_lot_id` unique; dates parse; warn (not fail) if `expiry_date` < any using run's `run_date`.
- **Never:** human identifiers.

**Cross-table validation (in `validate.py`):** every FK resolves; every `analyte`/`unit` pair is consistent with config; every excluded `target_id` exists; no denylisted column present anywhere.

---

## 6. Configuration Design

One file, `project.yaml`, editable by a non-programmer. Comments explain each field. `config.py` loads it into a typed, validated object and fails loudly on unknown profiles or missing required fields.

```yaml
# project.yaml — the only file most collaborators need to touch.

project:
  name: "tm-lab-research-starter demo"     # human title
  short_id: "demo"                          # used in filenames; no spaces
  description: "Placeholder project until a sponsor is chosen."
  sponsor: "TBD"                            # placeholder; fill when known
  version: "0.1.0"

profile: "biochemical_assay"                # one of: biochemical_assay |
                                            # qpcr_validation |
                                            # microbiology_method_validation |
                                            # aquaculture_biomarkers

sample_type: "synthetic_serum"             # free label from metadata/codelists.yaml

# --- data governance flags (all default to the safe value) ---
data_flags:
  human_data: false     # MUST stay false in this starter. Validator hard-fails
                        # the pipeline if true, to prevent scope creep.
  animal_data: false    # true for aquaculture etc. Enables species/tissue fields.
  pathogen_data: false  # true for microbiology. Documentation/handling reminder
                        # only — no special processing implied.

analysis:
  seed: 12345           # makes synthetic data + any randomized step reproducible

# --- analytes: THE science knob. Defines what 'value'/'unit' mean. ---
analytes:               # profile ships defaults; override here per project
  - name: "glucose"
    unit: "mg/dL"
    valid_range: [10, 800]    # values outside -> validation warning
  - name: "albumin"
    unit: "g/dL"
    valid_range: [0.5, 8]

qc:
  controls:
    - control_name: "L1"
      analyte: "glucose"
      expected_mean: 100.0
      expected_sd: 4.0
    - control_name: "L2"
      analyte: "glucose"
      expected_mean: 300.0
      expected_sd: 9.0
  warn_k: 2.0           # warn when |z| > warn_k (Levey-Jennings 2SD)
  reject_k: 3.0         # reject when |z| > reject_k (3SD)

report:
  title: "Method validation report (synthetic)"
  author: "Fabian Trigo, Beatriz Mena"
  include_sections:     # toggle report sections without code changes
    - research_question
    - dataset_summary
    - validation_summary
    - qc_summary
    - exclusions
    - results
    - figures
    - limitations
    - next_experiment

# --- free extension space; ignored by core, read by profiles ---
extensions: {}          # e.g. qpcr efficiency bounds, micro media names
```

**What this protects:** the science lives in `analytes` + `qc.controls` + `extensions`, all editable without touching code. `human_data: false` is enforced, not decorative — it is the guardrail against the whole project drifting into clinical scope. `seed` guarantees reproducibility. `include_sections` lets the report shrink for a given project without deleting template code.

---

## 7. Pipeline Design

Thin `Makefile` over one CLI (`tmlab`). Each target is idempotent and reads/writes files only — no hidden state. All targets operate on `data/synthetic/` by default; `DATA=data/real` switches the input dir once real data exists.

| Command | Inputs | Outputs | Failure modes | "Correct" means |
|---|---|---|---|---|
| `make synthetic` | `project.yaml` (profile, seed, analytes) | the 7 CSVs in `data/synthetic/` | unknown profile; unwritable dir | files exist, schema-valid, seed reproduces byte-identical output, and include the deliberate defects of §8 |
| `make validate` | 7 CSVs + `project.yaml` + `codelists.yaml` | `reports/out/validation.json` + non-zero exit on hard errors | missing file/column; FK break; bad type; denylisted (PII) column → **hard fail**; `human_data:true` → **hard fail**; out-of-range value → warning | every table conforms to §5, all FKs resolve, no PII columns, warnings itemized but exit 0 if only warnings |
| `make qc` | measurements, qc_runs, `qc.*` config | `reports/out/qc.json` + Levey-Jennings PNG(s) in `reports/out/figures/` | control referenced in config missing from data; SD ≤ 0 | each control classified ok/warn/reject vs config limits; runs with any reject flagged; chart rendered |
| `make analyze` | validated tables + profile `analyze()` | `reports/out/results.json` (+ profile figures) | profile not resolvable; empty data after exclusions | profile statistics computed on rows minus exclusions; deterministic under fixed seed; results serialized |
| `make report` | validation.json, qc.json, results.json, figures, `report.*` config, `template.md.j2` | `reports/out/report.md` (+ optional PDF/HTML) | missing upstream artifact; template var missing | a self-contained report per §10 with every enabled section populated, works on synthetic data |

`make all` = the five in order. Any hard failure stops the chain with a clear message and a non-zero exit (CI-friendly). Warnings never stop the chain but always appear in the report.

**What this protects:** file-in/file-out with explicit artifacts means every step is inspectable, cacheable, and diffable; no step depends on a live service; the whole thing runs on a laptop offline.

---

## 8. Synthetic Data Strategy

Purpose: prove the pipeline, exercise the validator and QC engine, and give the report something real-looking to render **before any sponsor or real data exists**. All values are fake but plausible. Generation is seeded (`analysis.seed`) so output is reproducible and defects are deterministic.

Every profile's synthetic set must contain, by construction:
- **Valid rows** — the bulk, passing all checks.
- **Missing values** — a few `value` nulls paired with an explanatory `flag`, plus some null optional fields.
- **Unit errors** — a handful of measurements with the wrong `unit` for the analyte (e.g. `g/L` instead of `mg/dL`) so `make validate` flags them.
- **QC warnings/rejections** — control values engineered to land at ~2SD (warn) and ~3SD (reject) so `make qc` produces both classes.
- **Excluded samples** — rows referenced in `exclusions.csv` with varied `reason_code`s, so the report's exclusions section is non-empty.
- **Duplicated measurements** — at least one true duplicate `(sample_id, run_id, analyte, replicate)` collision to trigger the uniqueness check, and separately a legitimate replicate set.
- **Realistic-but-fake values** — drawn from plausible distributions per analyte.

Profile specifics:
- **biochemical_assay:** a calibration series (known calibrator levels + absorbance with noise), patient-free "samples" at varied concentrations, two control levels L1/L2 across several runs and two reagent lots (introduce a small lot shift to make lot-to-lot QC visible).
- **microbiology_method_validation:** paired reference vs candidate qualitative results with a controlled number of discordances (to yield non-trivial sensitivity/specificity/κ), positive and negative controls per run, one contaminated blank.
- **qpcr_validation:** a dilution standard series (log copies vs Ct) with efficiency ≈ 100% for most runs and one run tuned to ~85% efficiency (out-of-spec), NTC rows (one accidentally positive → QC flag), triplicate Ct with realistic spread.

**What this protects:** the defects are not noise — they are fixtures. Tests assert the validator catches the unit errors, the QC engine flags the 3SD control and the low-efficiency qPCR run, and the report lists the exclusions. This makes the whole toolchain testable end-to-end with zero real data and zero external dependencies.

---

## 9. Quality Control Layer

Deliberately small. It answers one question per control: *is this run trustworthy for this analyte?* It is **not** a regulatory compliance engine.

**Model.**
- Config (or `qc_runs.csv` overrides) supplies `expected_mean` and `expected_sd` per `(control_name, analyte)`.
- For each control measurement compute `z = (value − mean) / sd`.
- Classify: `ok` if `|z| ≤ warn_k`; `warn` if `warn_k < |z| ≤ reject_k`; `reject` if `|z| > reject_k`. Defaults `warn_k=2`, `reject_k=3` (classic Levey-Jennings 2SD/3SD).
- A run inherits the worst classification among its controls; runs containing a `reject` are flagged, and `analyze()` may optionally drop their measurements (recorded in `exclusions.csv`, never deleted).

**Rule hooks (profile-specific QC).** A `Rule` is a small dataclass:
```python
@dataclass
class Rule:
    name: str
    scope: str                    # "control" | "run" | "measurement"
    check: Callable[[Context], list[Finding]]   # returns violations
```
Core runs the built-in mean/SD rule; each profile's `qc_rules()` appends its own (e.g. qPCR "NTC must be negative", "efficiency ∈ [90,110]%"; micro "positive control must grow"). No dynamic registry — just a list the engine iterates.

**Output.**
- `reports/out/qc.json`: per-control z, classification, per-run verdict, rule findings.
- `reports/out/figures/lj_<analyte>_<control>.png`: a Levey-Jennings chart — control values over runs with mean and ±1/2/3 SD bands, points colored by classification. This is the **only** plot in core; all others are profile-supplied.

**Explicitly not included:** full Westgard multi-rule ruleset (only lightweight hooks), sigma metrics, EQA/PT comparison, moving averages, audit-grade sign-off. Those arrive only if a sponsor requires them.

**What this protects:** gives real, familiar QC (a bench scientist recognizes an LJ chart instantly) without pretending to be an accredited QC system — which would be a compliance liability we cannot honor pre-sponsor.

---

## 10. Reporting Layer

One Jinja2 template `reports/template.md.j2`, rendered from a context dict assembled by `report.py` out of the pipeline's JSON artifacts. Markdown first (diffable, convertible to HTML/PDF if ever needed — no PDF dependency required to be useful). Sections are toggled by `report.include_sections`.

Sections (in order):
1. **Research question** — from `project.description` + profile default; the "what are we validating and against what" statement.
2. **Dataset summary** — counts of samples/runs/measurements, analytes, instruments, reagent lots, date range.
3. **Validation summary** — pass/fail, error count, warning list (unit errors, out-of-range, duplicates) from `validation.json`.
4. **QC summary** — per-control classification table, flagged runs, embedded Levey-Jennings figure(s).
5. **Exclusions** — table of excluded targets with reason codes and counts by reason. Never empty on synthetic data.
6. **Main results** — **profile-supplied** (e.g. calibration R²/LoD, sensitivity/specificity/κ, qPCR efficiency/R²).
7. **Figures** — profile figures + QC chart, referenced by relative path in `reports/out/figures/`.
8. **Limitations** — always includes the standing caveat "results generated on synthetic data" until real data replaces it; profile may add method caveats.
9. **Next experiment** — a short prompted section for the scientists to state the next step; seeded with a profile hint.

**What this protects:** the report exists and renders from day one on synthetic data, so the team can review the *shape* of the deliverable long before a sponsor. Because results come from a profile function and everything else from artifacts, swapping projects never rewrites the report skeleton. Markdown keeps it dependency-light and reviewable in git.

---

## 11. Anti-Overengineering Rules

These are stop signs for the coding agent. Each says what it prevents.

1. **No database.** CSV + optional Parquet only. Add SQLite *only* when a validated need appears (files exceed ~1e6 rows, or concurrent writers). Prevents: schema-migration overhead and a hard-to-delete dependency for data that fits in memory.
2. **No web app / dashboard.** Static report is the deliverable. Add interactivity only when a sponsor asks for *repeated interactive* use by non-technical users. Prevents: a maintenance surface with no scientific payoff.
3. **No API.** Add one only when a real external system must consume outputs programmatically. Prevents: designing an interface with no client.
4. **No auth / user management.** Single-user, local, offline. Prevents: security scope we cannot own for a research starter.
5. **No human/patient modeling.** `human_data: false` is enforced. No name/RUT/DOB/MRN/ficha fields; the validator hard-fails on the PII denylist. Prevents: silent drift into clinical/PII scope and its legal weight.
6. **No generic ontology / metadata framework.** Protocols are markdown; codelists are a small YAML file. Do not model protocol steps, sample lineage graphs, or a units ontology. Prevents: an abstraction that outgrows every real project.
7. **No profile plugin engine.** Profiles are a dict of modules with three functions. No entry points, no dynamic discovery, no inheritance hierarchy. Prevents: load-bearing machinery built before a second real project justifies it.
8. **No premature abstraction.** Do not extract a shared helper until it is duplicated in **two real** profiles. Copy-to-specialize is allowed and preferred. Prevents: the wrong abstraction, which is costlier than duplication.
9. **No statistics in core.** Descriptive summaries only. All inferential stats live in profiles. Prevents: baking a method assumption into the base.
10. **No instrument drivers / acquisition.** Data enters as CSV. Prevents: coupling to hardware we don't know yet.
11. **No cloud, no CI-only features, no telemetry.** Must run fully offline on a laptop. Prevents: dependence on infrastructure a student lab may not have.

If a task would violate one of these, the agent should stop and add it to Open Questions instead of building it.

---

## 12. Implementation Plan for a Coding Agent

Small, independently-reviewable commits. Each has a concrete acceptance test. A cheaper model can execute this sequentially; do not reorder (later commits depend on earlier contracts).

1. **Repo skeleton.** Directory tree of §4, `README.md` (purpose + hard scope limits + quickstart), `LICENSE`, `pyproject.toml` (deps: pandas or polars, pyyaml, jinja2, matplotlib, pytest; `tmlab` CLI entry), `.gitignore` (`data/real/**`, `reports/out/**`, caches), empty `Makefile` targets that echo TODO.
   *Accept:* `pip install -e .` succeeds; `tmlab --help` runs; `make` targets exist and no-op cleanly.
2. **Config.** `project.yaml` per §6; `config.py` loads → typed object, validates profile name and required fields, enforces `human_data == false`.
   *Accept:* loading the sample config returns a typed object; a bad profile name and `human_data: true` each raise a clear error; unit-tested.
3. **Schemas.** `schemas.py` = single source of truth for the 7 contracts (columns, types, required/optional, nullability, FKs, PII denylist). Generator writes `metadata/data_dictionary.md`.
   *Accept:* `test_schemas.py` asserts each contract's shape; regenerating the dictionary is deterministic and matches committed file.
4. **Synthetic data.** `synth.py` harness (seeded RNG, defect injection, writes 7 CSVs) + `biochemical_assay` and `qpcr_validation` generators; thin stubs for the other two.
   *Accept:* `make synthetic` produces schema-valid CSVs; rerun with same seed is byte-identical; each §8 defect class is present (asserted in `test_synth.py`).
5. **Validators.** `validate.py`: structural + type + nullability + referential + config-range + PII-denylist + `(sample,run,analyte,replicate)` uniqueness. Emits `validation.json`; hard-fail vs warning distinction.
   *Accept:* on synthetic data, exit 0 with warnings for the seeded unit errors/duplicates/out-of-range; a hand-injected FK break and a `rut` column each hard-fail; `test_validate.py` covers both paths.
6. **QC engine.** `qc.py`: mean/SD z-classification, run verdicts, `Rule` protocol + built-in rule, profile `qc_rules()` wiring, `qc.json`, Levey-Jennings PNG.
   *Accept:* seeded control at 3SD → `reject`, at 2SD → `warn`; qPCR low-efficiency run and positive NTC flagged by profile rules; LJ PNG written; `test_qc.py` asserts classifications.
7. **Report template.** `report.py` + `template.md.j2` per §10; section toggling; profile `analyze()` feeds the results section; `make analyze` + `make report`.
   *Accept:* `make report` on synthetic data yields `report.md` with every enabled section populated, exclusions non-empty, QC figure embedded, synthetic-data limitation present.
8. **Tests.** `test_pipeline.py` runs `synthetic→validate→qc→analyze→report` end-to-end and asserts artifacts + key numbers; wire into `make test`.
   *Accept:* `make test` green from a clean checkout with no network and no real data.
9. **Examples.** `examples/biochemical_assay/` = a committed worked run (synthetic inputs + generated report) with a short README.
   *Accept:* example reproduces from `project.yaml` via `make all`; its committed report matches a fresh run under the fixed seed.

**Global acceptance:** from a clean clone, `pip install -e . && make all && make test` succeeds offline, produces a report, and leaves `data/real/` empty.

---

## 13. Open Questions

**Blocking now (must answer before/while implementing):**
1. **Language/stack confirmation:** Python 3.11+, pandas vs polars, and whether Parquet is required now or deferred until CSV strain shows. (Affects `io.py` and deps.)
2. **CLI framework:** stdlib `argparse` vs `typer`. (Trivial but must be chosen for commit 1.)
3. **ID convention:** are project-assigned opaque string IDs (`S0001`, `R2026-03`) acceptable as the universal key format? (Locks the schemas.)

**Can wait until a sponsor:**
4. Real analyte panel, units, and valid ranges (currently config placeholders).
5. Actual QC limits and whether Westgard multi-rules are needed.
6. Whether PDF/HTML report output is required beyond markdown.
7. Whether `animal_data`/`pathogen_data` need any handling beyond documentation flags.
8. Which of the two stub profiles becomes real (depends on sponsor).
9. Real instrument/reagent metadata fields specific to the chosen method.

**Should not be asked yet (premature; would invite overengineering):**
10. Database choice / schema migrations — not until CSV demonstrably breaks.
11. Multi-user access, auth, roles — out of scope by §11.
12. Web UI / dashboard framework — not until a sponsor demands repeated interactive use.
13. Human-data / PII handling design — deliberately out of scope for v1; do not design speculatively.
14. Generic ontology or LIMS interoperability — never, for this starter.
```
