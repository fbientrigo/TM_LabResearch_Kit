# tm-lab-research-starter

A minimal, file-based, reproducible starter architecture for small **Medical
Technology / clinical-laboratory-adjacent research** projects at PUCV.

It standardizes the *bookkeeping* common to lab research (samples, runs,
instruments, reagent lots, measurements, QC controls, exclusions, a reproducible
pipeline, synthetic data, and a report) while keeping the *science* (analytes,
statistics, plots) in swappable **profiles**. It is deliberately **not** a LIMS,
clinical system, patient database, API, or dashboard. Human/patient data is out
of scope and actively guarded against (`human_data: false` is enforced; a PII
column denylist hard-fails validation).

See **[ARCHITECTURE.md](./ARCHITECTURE.md)** for the full design contract.

## Quickstart

```bash
pip install -e .           # installs the `tmlab` CLI (polars, pyyaml, jinja2, matplotlib)

tmlab synthetic            # generate seeded synthetic data     -> data/synthetic/
tmlab validate             # schema/referential/PII checks      -> reports/out/validation.json
tmlab qc                   # QC engine + Levey-Jennings charts   -> reports/out/qc.json
tmlab analyze              # profile statistics                 -> reports/out/results.json
tmlab report               # reproducible markdown report       -> reports/out/report.md

# or the whole chain:
make all
make test                  # offline test suite (pytest)
```

Everything runs offline on synthetic data before any real data or sponsor exists.
A committed worked run lives in [`examples/biochemical_assay/`](./examples/biochemical_assay/).

## How to adapt it to a project

1. Edit **`project.yaml`** — the only file most collaborators touch. Set the
   `profile`, `analytes` (name + unit + valid range), and `qc.controls`.
2. Pick a **profile**: `biochemical_assay`, `qpcr_validation`,
   `microbiology_method_validation`, or `aquaculture_biomarkers`.
   The first two are full reference implementations; the latter two are thin,
   working stubs that prove the extension seam.
3. For a genuinely new project type, copy the nearest profile directory under
   `src/tmlab/profiles/` and specialize it. Profiles are plain modules with three
   functions (`synth`, `qc_rules`, `analyze`) + a `defaults.yaml` — no plugin
   machinery.

## Layout

```
project.yaml              # the one config file (identity, profile, analytes, QC, report)
protocol/                 # human-authored protocol (markdown + YAML front matter)
metadata/                 # codelists.yaml + generated data_dictionary.md
data/synthetic/           # generated demo data (committed); data/real/ is gitignored
src/tmlab/                # config, schemas, io, synth, validate, qc, report, cli, profiles/
reports/                  # template.md.j2 + generated out/ (gitignored)
examples/                 # a committed worked run on synthetic data
tests/                    # offline end-to-end + unit tests
```

## Maintainers

- Fabian Trigo — physics/computation, pipelines, reproducibility, architecture
- Beatriz Mena — Medical Technology/biochemistry, laboratory workflow, QC
