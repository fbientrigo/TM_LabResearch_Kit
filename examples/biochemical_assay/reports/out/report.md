# Method validation report (synthetic)

**Project:** tm-lab-research-starter demo (demo)
**Sponsor:** TBD
**Profile:** biochemical_assay
**Author:** Fabian Trigo, Beatriz Mena
**Generated:** 2026-07-05T17:31:06+00:00
> Data governance: human_data=false, animal_data=False, pathogen_data=False.

## Research question

Placeholder biochemical assay validation project, running on synthetic data until a sponsor and real project are chosen.

## Dataset summary

| table | rows |
|---|---|
| instruments | 1 |
| reagent_lots | 2 |
| samples | 6 |
| runs | 4 |
| measurements | 27 |
| qc_runs | 8 |
| exclusions | 3 |

Analytes: glucose, albumin.

## Validation summary

- Status: **PASS**
- Errors: 0
- Warnings: 3

Warnings:
- `duplicate_composite` (measurements): 2 row(s) share a duplicate key ('sample_id', 'run_id', 'analyte', 'replicate').
- `unit_error` (measurements): M0026: analyte 'albumin' has unit 'g/L', expected 'g/dL'.
- `out_of_range` (measurements): M0026: albumin=42.0 outside [0.5, 8].

## QC summary

- Findings: 8 (reject: 1, warn: 1)
- Rejected runs: R4

| control finding | level | message |
|---|---|---|
| Q1 | ok | L1/glucose z=+0.25 (ok) |
| Q2 | ok | L2/glucose z=-0.22 (ok) |
| Q3 | ok | L1/glucose z=-0.25 (ok) |
| Q4 | ok | L2/glucose z=+0.56 (ok) |
| Q5 | warn | L1/glucose z=+2.15 (warn) |
| Q6 | ok | L2/glucose z=+0.11 (ok) |
| Q7 | ok | L1/glucose z=+0.12 (ok) |
| Q8 | reject | L2/glucose z=+3.17 (reject) |

## Exclusions

| id | table | target | reason | by | date |
|---|---|---|---|---|---|
| X1 | measurements | M0025 | below_lod | OP1 | 2026-03-03 |
| X2 | samples | S0006 | contamination | OP2 | 2026-03-05 |
| X3 | runs | R4 | qc_reject | OP2 | 2026-03-09 |

## Main results

```json
{
  "analytes": {
    "albumin": {
      "cv_percent": 156.48,
      "mean": 8.124,
      "n": 9,
      "sd": 12.714
    },
    "glucose": {
      "cv_percent": 22.03,
      "mean": 112.9,
      "n": 9,
      "sd": 24.874
    }
  },
  "n_measurements_active": 18
}
```

## Figures

![figures/calibration_glucose.png](figures/calibration_glucose.png)

![figures/lj_glucose_L1.png](figures/lj_glucose_L1.png)

![figures/lj_glucose_L2.png](figures/lj_glucose_L2.png)


## Limitations

- Results generated on SYNTHETIC data; no real samples yet.
- QC is a lightweight Levey-Jennings layer, not an accredited/regulatory QC system.

## Next experiment

_State the next experimental step here. (Profile hint: assess linearity range and recovery on real calibrators.)_
