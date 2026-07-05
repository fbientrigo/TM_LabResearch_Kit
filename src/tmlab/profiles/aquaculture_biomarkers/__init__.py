"""aquaculture_biomarkers profile — thin but working stub.

Biochemical biomarkers in non-human (animal) samples, e.g. trout. Uses the
common core unchanged; adds species/tissue and a non-parametric group summary.
"""
from __future__ import annotations

import numpy as np
import polars as pl

from ...config import Config
from ...qc import Rule
from ..base import AnalysisResult, active_measurements

_INSTRUMENT = "INS1"


def synth(rng: np.random.Generator, config: Config) -> dict[str, pl.DataFrame]:
    from ...synth import make_instruments, make_reagent_lots

    instruments = make_instruments().filter(pl.col("instrument_id") == _INSTRUMENT)
    reagent_lots = make_reagent_lots().with_columns(
        pl.col("reagent_name").str.replace("assay_kit", "elisa_kit"))

    runs = pl.DataFrame([
        {"run_id": "R1", "run_date": "2026-06-01", "instrument_id": _INSTRUMENT,
         "operator_code": "OP1", "profile": "aquaculture_biomarkers",
         "reagent_lot_id": "LOT-A", "batch_label": "b1", "temperature_c": 20.0, "notes": None},
    ])

    groups = {"control": 25.0, "stressed": 60.0}   # cortisol ng/mL means
    samples_rows, meas_rows = [], []
    mid = idx = 0
    for group, mean in groups.items():
        for _ in range(6):
            idx += 1
            sid = f"S{ idx:04d}"
            samples_rows.append({"sample_id": sid, "sample_type": "tissue_homogenate",
                                 "collected_date": None, "source_label": group,
                                 "matrix": "tissue", "species": "trout", "tissue": "plasma",
                                 "storage_temp_c": -80.0, "notes": None})
            val = max(0.0, float(rng.normal(mean, mean * 0.2)))
            mid += 1
            meas_rows.append({"measurement_id": f"M{ mid:04d}", "sample_id": sid, "run_id": "R1",
                              "analyte": "cortisol", "value": round(val, 1), "unit": "ng/mL",
                              "replicate": 1, "abs": None, "ct": None, "cfu_count": None,
                              "concentration": round(val, 1), "flag": None, "raw_value": None})

    # defects: unit error, missing, duplicate
    mid += 1
    meas_rows.append({"measurement_id": f"M{ mid:04d}", "sample_id": "S0001", "run_id": "R1",
                      "analyte": "cortisol", "value": 30.0, "unit": "mg/dL", "replicate": 2,
                      "abs": None, "ct": None, "cfu_count": None, "concentration": 30.0,
                      "flag": "suspected_unit_error", "raw_value": None})
    dup = meas_rows[0].copy(); mid += 1; dup["measurement_id"] = f"M{ mid:04d}"
    meas_rows.append(dup)

    qc = pl.DataFrame([
        {"qc_id": "Q1", "run_id": "R1", "control_name": "pooled", "analyte": "cortisol",
         "value": 40.0, "unit": "ng/mL", "expected_mean": 40.0, "expected_sd": 3.0},
        {"qc_id": "Q2", "run_id": "R1", "control_name": "pooled", "analyte": "cortisol",
         "value": 49.5, "unit": "ng/mL", "expected_mean": 40.0, "expected_sd": 3.0},  # ~3.2SD reject
    ])
    exclusions = pl.DataFrame([
        {"exclusion_id": "X1", "target_table": "measurements", "target_id": meas_rows[-2]["measurement_id"],
         "reason_code": "unit_error", "excluded_by": "OP1", "excluded_date": "2026-06-01",
         "notes": "wrong unit"},
    ])

    return {"instruments": instruments, "reagent_lots": reagent_lots,
            "samples": pl.DataFrame(samples_rows), "runs": runs,
            "measurements": pl.DataFrame(meas_rows), "qc_runs": qc, "exclusions": exclusions}


def qc_rules() -> list[Rule]:
    return []   # built-in Levey-Jennings covers the pooled control via row limits


def analyze(tables: dict[str, pl.DataFrame], config: Config) -> AnalysisResult:
    m = active_measurements(tables).filter(
        (pl.col("analyte") == "cortisol") & pl.col("value").is_not_null()
    ).with_columns(pl.col("value").cast(pl.Float64, strict=False))
    samples = tables["samples"].select(["sample_id", "source_label"])
    joined = m.join(samples, on="sample_id", how="left")
    summary = {"groups": {}}
    for grp in joined["source_label"].unique().to_list():
        vals = joined.filter(pl.col("source_label") == grp)["value"].to_numpy()
        if len(vals) == 0:
            continue
        summary["groups"][grp] = {"n": int(len(vals)),
                                  "median": round(float(np.median(vals)), 2),
                                  "mean": round(float(np.mean(vals)), 2)}
    return AnalysisResult(summary=summary, figures=[])
