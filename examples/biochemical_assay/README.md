# Example: biochemical_assay (worked run on synthetic data)

A committed snapshot of the full pipeline run on the default `biochemical_assay`
profile. It exists so a reviewer can see the shape of the deliverable without
running anything, and so tests can check reproducibility.

## Contents

- `project.yaml` — the config used (seed `12345`).
- `data/synthetic/` — the seven generated tables (CSV + Parquet mirror).
- `reports/out/` — `validation.json`, `qc.json`, `results.json`, `report.md`,
  and figures (calibration + Levey-Jennings charts).

## Reproduce

From the repository root:

```bash
pip install -e .
tmlab synthetic && tmlab validate && tmlab qc && tmlab analyze && tmlab report
```

Under the fixed seed the regenerated `data/synthetic/` is byte-identical to the
snapshot here. Validation passes with warnings only (a deliberate unit error, an
out-of-range value, and a duplicate measurement key). QC flags run `R4` (a 3 SD
control) as rejected and warns on run `R3` (a 2 SD control).
