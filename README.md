# TM Lab Research Kit

Design work for **`tm-lab-research-starter`** — a reusable, minimal, file-based
architecture for small Medical Technology / clinical-laboratory-adjacent research
projects at PUCV.

The starter is intentionally pre-sponsor and pre-project: it standardizes the
*bookkeeping* common to lab research (samples, runs, instruments, reagent lots,
measurements, QC, exclusions, reproducible pipeline, synthetic data, report) while
keeping the *science* (analytes, statistics, plots) in swappable profiles.

It is **not** a LIMS, clinical system, patient database, API, or dashboard.
Human/patient data is out of scope for the initial version and actively guarded
against.

## Start here

- **[ARCHITECTURE.md](./ARCHITECTURE.md)** — the full architecture specification
  and implementation handoff (13 sections: verdict, common core, extension model,
  repo structure, data contracts, config, pipeline, synthetic data, QC, reporting,
  anti-overengineering rules, staged build plan, open questions).

## Intended pipeline (once built)

```
make synthetic   # generate seeded synthetic demo data
make validate    # schema + referential + PII-denylist checks
make qc          # Levey-Jennings QC engine
make analyze     # profile-specific statistics
make report      # reproducible markdown report
```

Everything runs offline on synthetic data before any real data or sponsor exists.

## Maintainers

- Fabian Trigo — physics/computation, pipelines, reproducibility, architecture
- Beatriz Mena — Medical Technology/biochemistry, laboratory workflow, QC
