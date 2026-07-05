"""biochemical_assay profile — reference implementation (continuous calibration
+ Levey-Jennings QC). Exercises unit errors, missing values, duplicates,
exclusions, and lot-to-lot shift as synthetic fixtures.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import polars as pl

from ...config import Config
from ...qc import Rule
from ..base import AnalysisResult, active_measurements

# Instrument used by this profile
_INSTRUMENT = "INS1"
_ABS_SLOPE = 0.0020   # fake absorbance-per-(mg/dL) for the "calibration"


def synth(rng: np.random.Generator, config: Config) -> dict[str, pl.DataFrame]:
    from ...synth import make_instruments, make_reagent_lots

    instruments = make_instruments().filter(pl.col("instrument_id") == _INSTRUMENT)
    reagent_lots = make_reagent_lots()

    runs = pl.DataFrame([
        {"run_id": "R1", "run_date": "2026-03-01", "instrument_id": _INSTRUMENT,
         "operator_code": "OP1", "profile": "biochemical_assay", "reagent_lot_id": "LOT-A",
         "batch_label": "b1", "temperature_c": 22.0, "notes": None},
        {"run_id": "R2", "run_date": "2026-03-02", "instrument_id": _INSTRUMENT,
         "operator_code": "OP1", "profile": "biochemical_assay", "reagent_lot_id": "LOT-A",
         "batch_label": "b2", "temperature_c": 22.0, "notes": None},
        {"run_id": "R3", "run_date": "2026-03-08", "instrument_id": _INSTRUMENT,
         "operator_code": "OP2", "profile": "biochemical_assay", "reagent_lot_id": "LOT-B",
         "batch_label": "b3", "temperature_c": 23.0, "notes": "new lot"},
        {"run_id": "R4", "run_date": "2026-03-09", "instrument_id": _INSTRUMENT,
         "operator_code": "OP2", "profile": "biochemical_assay", "reagent_lot_id": "LOT-B",
         "batch_label": "b4", "temperature_c": 23.0, "notes": None},
    ])

    # --- samples ---
    sample_ids = [f"S{ i:04d}" for i in range(1, 7)]
    samples = pl.DataFrame([
        {"sample_id": sid, "sample_type": config.sample_type, "collected_date": None,
         "source_label": f"batch{ 'A' if i % 2 else 'B'}", "matrix": "serum",
         "species": None, "tissue": None, "storage_temp_c": -20.0, "notes": None}
        for i, sid in enumerate(sample_ids)
    ])

    # --- measurements: valid bulk + deliberate defect fixtures ---
    run_ids = ["R1", "R2", "R3", "R4"]
    rows: list[dict] = []
    mid = 0

    def add(sample, run, analyte, value, unit, replicate, **extra):
        nonlocal mid
        mid += 1
        row = {"measurement_id": f"M{ mid:04d}", "sample_id": sample, "run_id": run,
               "analyte": analyte, "value": value, "unit": unit, "replicate": replicate,
               "abs": None, "ct": None, "cfu_count": None, "concentration": None,
               "flag": None, "raw_value": None}
        row.update(extra)
        rows.append(row)

    for i, sid in enumerate(sample_ids):
        run = run_ids[i % len(run_ids)]
        gluc_true = float(rng.normal(120, 25))
        alb_true = float(rng.normal(4.2, 0.4))
        for rep in (1, 2):
            g = round(gluc_true + rng.normal(0, 2.5), 1)
            add(sid, run, "glucose", g, "mg/dL", rep,
                abs=round(g * _ABS_SLOPE + rng.normal(0, 0.004), 4), concentration=g)
            a = round(alb_true + rng.normal(0, 0.08), 2)
            add(sid, run, "albumin", a, "g/dL", rep, concentration=a)

    # defect: missing value (below LoD) — value null, flag explains it
    add("S0003", "R2", "glucose", None, "mg/dL", 3, flag="below_lod")
    # defect: unit error — g/L instead of g/dL for albumin
    add("S0004", "R1", "albumin", 42.0, "g/L", 3, flag="suspected_unit_error")
    # defect: true duplicate key. S0001 is measured in R1 (round-robin), so this
    # (S0001, R1, glucose, replicate 1) collides with an existing row on purpose.
    add("S0001", "R1", "glucose", 118.0, "mg/dL", 1, abs=0.236, concentration=118.0)

    measurements = pl.DataFrame(rows)

    # --- qc controls: engineered to produce ok / warn / reject ---
    qc = pl.DataFrame([
        # L1 glucose (mean 100, sd 4); L2 glucose (mean 300, sd 9)
        {"qc_id": "Q1", "run_id": "R1", "control_name": "L1", "analyte": "glucose",
         "value": 101.0, "unit": "mg/dL"},
        {"qc_id": "Q2", "run_id": "R1", "control_name": "L2", "analyte": "glucose",
         "value": 298.0, "unit": "mg/dL"},
        {"qc_id": "Q3", "run_id": "R2", "control_name": "L1", "analyte": "glucose",
         "value": 99.0, "unit": "mg/dL"},
        {"qc_id": "Q4", "run_id": "R2", "control_name": "L2", "analyte": "glucose",
         "value": 305.0, "unit": "mg/dL"},
        {"qc_id": "Q5", "run_id": "R3", "control_name": "L1", "analyte": "glucose",
         "value": 108.6, "unit": "mg/dL"},   # z=+2.15 -> warn
        {"qc_id": "Q6", "run_id": "R3", "control_name": "L2", "analyte": "glucose",
         "value": 301.0, "unit": "mg/dL"},
        {"qc_id": "Q7", "run_id": "R4", "control_name": "L1", "analyte": "glucose",
         "value": 100.5, "unit": "mg/dL"},
        {"qc_id": "Q8", "run_id": "R4", "control_name": "L2", "analyte": "glucose",
         "value": 328.5, "unit": "mg/dL"},   # z=+3.17 -> reject
    ])

    # --- exclusions: additive audit trail ---
    exclusions = pl.DataFrame([
        {"exclusion_id": "X1", "target_table": "measurements", "target_id": "M0025",
         "reason_code": "below_lod", "excluded_by": "OP1", "excluded_date": "2026-03-03",
         "notes": "glucose below LoD"},
        {"exclusion_id": "X2", "target_table": "samples", "target_id": "S0006",
         "reason_code": "contamination", "excluded_by": "OP2", "excluded_date": "2026-03-05",
         "notes": "visible turbidity"},
        {"exclusion_id": "X3", "target_table": "runs", "target_id": "R4",
         "reason_code": "qc_reject", "excluded_by": "OP2", "excluded_date": "2026-03-09",
         "notes": "L2 control exceeded 3SD"},
    ])

    return {
        "instruments": instruments,
        "reagent_lots": reagent_lots,
        "samples": samples,
        "runs": runs,
        "measurements": measurements,
        "qc_runs": qc,
        "exclusions": exclusions,
    }


def qc_rules() -> list[Rule]:
    # Built-in Levey-Jennings already covers L1/L2; no extra rules needed here.
    return []


def analyze(tables: dict[str, pl.DataFrame], config: Config) -> AnalysisResult:
    m = active_measurements(tables).with_columns(
        pl.col("value").cast(pl.Float64, strict=False),
        pl.col("abs").cast(pl.Float64, strict=False),
    )
    summary: dict = {"n_measurements_active": m.height, "analytes": {}}

    for analyte in config.analyte_names:
        sub = m.filter((pl.col("analyte") == analyte) & pl.col("value").is_not_null())
        if sub.height == 0:
            continue
        vals = sub["value"].to_numpy()
        mean = float(np.mean(vals))
        sd = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
        cv = (sd / mean * 100.0) if mean else 0.0
        summary["analytes"][analyte] = {
            "n": int(len(vals)), "mean": round(mean, 3),
            "sd": round(sd, 3), "cv_percent": round(cv, 2),
        }

    figures = _calibration_figure(m, config)
    return AnalysisResult(summary=summary, figures=figures)


def _calibration_figure(m: pl.DataFrame, config: Config) -> list[str]:
    """Linearity of absorbance vs glucose concentration (R^2)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sub = m.filter(
        (pl.col("analyte") == "glucose")
        & pl.col("value").is_not_null() & pl.col("abs").is_not_null()
    )
    if sub.height < 3:
        return []
    x = sub["value"].to_numpy()
    y = sub["abs"].to_numpy()
    slope, intercept = np.polyfit(x, y, 1)
    yhat = slope * x + intercept
    ss_res = float(np.sum((y - yhat) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot else float("nan")

    fig_dir = Path("reports/out/figures")
    fig_dir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.scatter(x, y, s=30, color="#264653", edgecolors="white", zorder=2)
    xs = np.linspace(x.min(), x.max(), 50)
    ax.plot(xs, slope * xs + intercept, color="#e76f51",
            label=f"fit R²={r2:.4f}")
    ax.set_xlabel("glucose concentration (mg/dL)")
    ax.set_ylabel("absorbance (AU)")
    ax.set_title("Calibration linearity — glucose")
    ax.legend()
    fig.tight_layout()
    out = fig_dir / "calibration_glucose.png"
    fig.savefig(out, dpi=110)
    plt.close(fig)
    return [str(out)]
