# Data dictionary

> Generated from `src/tmlab/schemas.py`. Do not edit by hand; run `tmlab datadict` to regenerate.

**Never included in any table** (hard-failed by the validator): `rut`, `dni`, `nombre`, `apellido`, `paciente`, `patient`, `dob`, `birth`, `birthdate`, `mrn`, `ficha`, `email`, `phone`, `telefono`, `address`, `direccion`, `passport`, `ssn`.

## `instruments.csv`

Instrument inventory for traceability.

| column | type | required | nullable | fk | codelist | unique | notes |
|---|---|---|---|---|---|---|---|
| `instrument_id` | str | yes | no |  |  | yes |  |
| `instrument_type` | str | yes | no |  | instrument_type |  |  |
| `model_label` | str | yes | no |  |  |  |  |
| `serial_label` | str | no | yes |  |  |  |  |
| `last_calibration_date` | date | no | yes |  |  |  |  |
| `location_label` | str | no | yes |  |  |  |  |
| `notes` | str | no | yes |  |  |  |  |

## `reagent_lots.csv`

Reagent lot inventory. Lot-to-lot variation is a first-order QC concern.

| column | type | required | nullable | fk | codelist | unique | notes |
|---|---|---|---|---|---|---|---|
| `reagent_lot_id` | str | yes | no |  |  | yes |  |
| `reagent_name` | str | yes | no |  |  |  |  |
| `lot_label` | str | yes | no |  |  |  |  |
| `expiry_date` | date | no | yes |  |  |  |  |
| `received_date` | date | no | yes |  |  |  |  |
| `vendor_label` | str | no | yes |  |  |  |  |
| `notes` | str | no | yes |  |  |  |  |

## `samples.csv`

One row per physical sample. Opaque IDs only; never a human identifier.

| column | type | required | nullable | fk | codelist | unique | notes |
|---|---|---|---|---|---|---|---|
| `sample_id` | str | yes | no |  |  | yes | Opaque project-assigned ID, e.g. S0001. |
| `sample_type` | str | yes | no |  | sample_type |  | From codelists.yaml. |
| `collected_date` | date | yes | yes |  |  |  | ISO date; null allowed for synthetic. |
| `source_label` | str | yes | no |  |  |  | Opaque group/origin label, e.g. batchA, lakeX. |
| `matrix` | str | yes | no |  | matrix |  | Sample matrix, e.g. serum, water. |
| `species` | str | no | yes |  |  |  |  |
| `tissue` | str | no | yes |  |  |  |  |
| `storage_temp_c` | float | no | yes |  |  |  |  |
| `notes` | str | no | yes |  |  |  | Free text; never PII. |

## `runs.csv`

One row per analytical run/batch. Groups measurements for QC.

| column | type | required | nullable | fk | codelist | unique | notes |
|---|---|---|---|---|---|---|---|
| `run_id` | str | yes | no |  |  | yes | Opaque ID, e.g. R2026-03. |
| `run_date` | date | yes | no |  |  |  | ISO date. |
| `instrument_id` | str | yes | no | instruments.instrument_id |  |  |  |
| `operator_code` | str | yes | no |  |  |  | Opaque code, e.g. OP1. Never a real name. |
| `profile` | str | yes | no |  |  |  | Must match project.yaml profile. |
| `reagent_lot_id` | str | no | yes | reagent_lots.reagent_lot_id |  |  |  |
| `batch_label` | str | no | yes |  |  |  |  |
| `temperature_c` | float | no | yes |  |  |  |  |
| `notes` | str | no | yes |  |  |  |  |

## `measurements.csv`

Tidy/long measurements. One row per (sample, run, analyte, replicate).

| column | type | required | nullable | fk | codelist | unique | notes |
|---|---|---|---|---|---|---|---|
| `measurement_id` | str | yes | no |  |  | yes |  |
| `sample_id` | str | yes | no | samples.sample_id |  |  |  |
| `run_id` | str | yes | no | runs.run_id |  |  |  |
| `analyte` | str | yes | no |  |  |  | Must be in project.yaml analytes. |
| `value` | float | yes | yes |  |  |  | Null allowed only if `flag` explains why. |
| `unit` | str | yes | no |  | unit |  | Checked against analyte's expected unit. |
| `replicate` | int | yes | no |  |  |  | Replicate index >= 1. |
| `abs` | float | no | yes |  |  |  | Absorbance (biochemical). |
| `ct` | float | no | yes |  |  |  | Cycle threshold (qPCR). |
| `cfu_count` | float | no | yes |  |  |  | Colony count (micro). |
| `concentration` | float | no | yes |  |  |  |  |
| `flag` | str | no | yes |  |  |  | QC/quality note. |
| `raw_value` | float | no | yes |  |  |  |  |

Composite unique (surfaced as warning): (sample_id, run_id, analyte, replicate).

## `qc_runs.csv`

Control-material results per run. Feeds the QC engine.

| column | type | required | nullable | fk | codelist | unique | notes |
|---|---|---|---|---|---|---|---|
| `qc_id` | str | yes | no |  |  | yes |  |
| `run_id` | str | yes | no | runs.run_id |  |  |  |
| `control_name` | str | yes | no |  |  |  | e.g. L1, L2, NTC, pos_ctrl. |
| `analyte` | str | yes | no |  |  |  |  |
| `value` | float | yes | yes |  |  |  |  |
| `unit` | str | yes | no |  | unit |  |  |
| `control_lot_id` | str | no | yes | reagent_lots.reagent_lot_id |  |  |  |
| `expected_mean` | float | no | yes |  |  |  | Overrides project.yaml qc limits if present. |
| `expected_sd` | float | no | yes |  |  |  |  |
| `replicate` | int | no | yes |  |  |  |  |

## `exclusions.csv`

Additive audit trail of dropped rows. Analysis filters these; never deletes.

| column | type | required | nullable | fk | codelist | unique | notes |
|---|---|---|---|---|---|---|---|
| `exclusion_id` | str | yes | no |  |  | yes |  |
| `target_table` | str | yes | no |  |  |  | samples | measurements | runs. |
| `target_id` | str | yes | no |  |  |  | Must exist in target_table. |
| `reason_code` | str | yes | no |  | exclusion_reason |  |  |
| `excluded_by` | str | yes | no |  |  |  | Opaque code. |
| `excluded_date` | date | yes | no |  |  |  |  |
| `notes` | str | no | yes |  |  |  |  |
