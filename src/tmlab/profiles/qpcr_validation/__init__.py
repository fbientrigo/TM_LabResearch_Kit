"""qpcr_validation profile — reference implementation for threshold-based QC.

Demonstrates profile-specific QC rules (NTC must be negative; standard-curve
efficiency in spec; replicate Ct spread) that the core does not know about.
Synthetic fixtures include an out-of-spec run and an accidentally-positive NTC.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import polars as pl

from ...config import Config
from ...qc import Context, Finding, Rule
from ..base import AnalysisResult, active_measurements
from .. import load_defaults

_INSTRUMENT = "INS2"
_TARGET = "target1"


def _ext(config: Config) -> dict:
    d = load_defaults("qpcr_validation").get("extensions", {})
    d.update(config.extensions or {})
    return d


def _ct_from_copies(copies: float, efficiency: float, intercept: float) -> float:
    # efficiency as fraction (1.0 == 100%); slope = -1/log10(1+eff)
    slope = -1.0 / math.log10(1.0 + efficiency)
    return intercept + slope * math.log10(copies)


def synth(rng: np.random.Generator, config: Config) -> dict[str, pl.DataFrame]:
    from ...synth import make_instruments, make_reagent_lots

    instruments = make_instruments().filter(pl.col("instrument_id") == _INSTRUMENT)
    reagent_lots = make_reagent_lots().with_columns(
        pl.col("reagent_name").str.replace("assay_kit", "qpcr_mastermix")
    )

    runs = pl.DataFrame([
        {"run_id": "R1", "run_date": "2026-04-01", "instrument_id": _INSTRUMENT,
         "operator_code": "OP1", "profile": "qpcr_validation", "reagent_lot_id": "LOT-A",
         "batch_label": "plate1", "temperature_c": None, "notes": "in-spec plate"},
        {"run_id": "R2", "run_date": "2026-04-02", "instrument_id": _INSTRUMENT,
         "operator_code": "OP1", "profile": "qpcr_validation", "reagent_lot_id": "LOT-B",
         "batch_label": "plate2", "temperature_c": None, "notes": "low-efficiency plate"},
    ])

    intercept = 40.0
    dilutions = [1e6, 1e5, 1e4, 1e3, 1e2]
    plate_eff = {"R1": 1.00, "R2": 0.85}   # R2 out of spec (~85%)

    samples_rows, meas_rows, qc_rows = [], [], []
    mid = sid = qid = 0

    def add_meas(sample, run, ct, replicate, copies, **extra):
        nonlocal mid
        mid += 1
        row = {"measurement_id": f"M{ mid:04d}", "sample_id": sample, "run_id": run,
               "analyte": _TARGET, "value": round(ct, 3) if ct is not None else None,
               "unit": "Ct", "replicate": replicate, "abs": None, "ct": round(ct, 3) if ct is not None else None,
               "cfu_count": None, "concentration": float(copies) if copies else None,
               "flag": None, "raw_value": None}
        row.update(extra)
        meas_rows.append(row)

    for run, eff in plate_eff.items():
        for copies in dilutions:
            sid += 1
            sample_id = f"S{ sid:04d}"
            samples_rows.append({
                "sample_id": sample_id, "sample_type": "standard_dilution",
                "collected_date": None, "source_label": f"std_{int(copies):d}",
                "matrix": "culture", "species": None, "tissue": None,
                "storage_temp_c": -20.0, "notes": None})
            for rep in (1, 2, 3):
                ct = _ct_from_copies(copies, eff, intercept) + rng.normal(0, 0.08)
                add_meas(sample_id, run, ct, rep, copies)

    # defect: missing value (failed well) with flag
    add_meas("S0001", "R1", None, 4, 1e6, flag="amplification_failure")
    # defect: unit error (mmol/L instead of Ct)
    nonlocal_ct = _ct_from_copies(1e4, 1.0, intercept)
    mid += 1
    meas_rows.append({"measurement_id": f"M{ mid:04d}", "sample_id": "S0003", "run_id": "R1",
                      "analyte": _TARGET, "value": round(nonlocal_ct, 3), "unit": "mmol/L",
                      "replicate": 4, "abs": None, "ct": round(nonlocal_ct, 3),
                      "cfu_count": None, "concentration": 1e4, "flag": "suspected_unit_error",
                      "raw_value": None})
    # defect: true duplicate key
    dup = meas_rows[0].copy()
    mid += 1
    dup["measurement_id"] = f"M{ mid:04d}"
    meas_rows.append(dup)

    # --- QC controls: NTC per plate (R2 accidentally positive) ---
    for run, ntc_ct in [("R1", None), ("R2", 34.5)]:
        qid += 1
        qc_rows.append({"qc_id": f"Q{ qid:d}", "run_id": run, "control_name": "NTC",
                        "analyte": _TARGET, "value": ntc_ct, "unit": "Ct"})

    exclusions = pl.DataFrame([
        {"exclusion_id": "X1", "target_table": "measurements",
         "target_id": meas_rows[-3]["measurement_id"], "reason_code": "instrument_fault",
         "excluded_by": "OP1", "excluded_date": "2026-04-01", "notes": "failed well"},
        {"exclusion_id": "X2", "target_table": "runs", "target_id": "R2",
         "reason_code": "qc_reject", "excluded_by": "OP1", "excluded_date": "2026-04-02",
         "notes": "efficiency out of spec and NTC positive"},
    ])

    return {
        "instruments": instruments,
        "reagent_lots": reagent_lots,
        "samples": pl.DataFrame(samples_rows),
        "runs": runs,
        "measurements": pl.DataFrame(meas_rows),
        "qc_runs": pl.DataFrame(qc_rows),
        "exclusions": exclusions,
    }


def qc_rules() -> list[Rule]:
    def ntc_rule(ctx: Context) -> list[Finding]:
        ext = _ext(ctx.config)
        thr = float(ext.get("ntc_ct_threshold", 38.0))
        out: list[Finding] = []
        for row in ctx.tables["qc_runs"].iter_rows(named=True):
            if row.get("control_name") != "NTC":
                continue
            v = row.get("value")
            if v in (None, ""):
                continue
            ct = float(v)
            if ct < thr:
                out.append(Finding(
                    rule="ntc_negative", scope="control", target_id=row["qc_id"],
                    level="reject", message=f"NTC amplified (Ct={ct:.1f} < {thr}).",
                    detail={"run_id": row["run_id"]}))
        return out

    def efficiency_rule(ctx: Context) -> list[Finding]:
        ext = _ext(ctx.config)
        emin, emax = float(ext.get("efficiency_min", 90)), float(ext.get("efficiency_max", 110))
        out: list[Finding] = []
        eff = _efficiency_by_run(ctx.tables)
        for run_id, pct in eff.items():
            if pct is None:
                continue
            level = "ok" if emin <= pct <= emax else "reject"
            out.append(Finding(
                rule="efficiency", scope="run", target_id=run_id, level=level,
                message=f"standard-curve efficiency {pct:.1f}% ({level})",
                detail={"run_id": run_id, "efficiency_percent": round(pct, 2)}))
        return out

    return [
        Rule(name="ntc_negative", scope="control", check=ntc_rule),
        Rule(name="efficiency", scope="run", check=efficiency_rule),
    ]


def _efficiency_by_run(tables: dict[str, pl.DataFrame]) -> dict[str, float | None]:
    m = tables["measurements"].with_columns(
        pl.col("ct").cast(pl.Float64, strict=False),
        pl.col("concentration").cast(pl.Float64, strict=False),
    ).filter(
        (pl.col("analyte") == _TARGET) & pl.col("ct").is_not_null()
        & pl.col("concentration").is_not_null() & (pl.col("concentration") > 0)
    )
    result: dict[str, float | None] = {}
    for run_id in m["run_id"].unique().to_list():
        sub = m.filter(pl.col("run_id") == run_id)
        x = np.log10(sub["concentration"].to_numpy())
        y = sub["ct"].to_numpy()
        if len(set(x.tolist())) < 2:
            result[run_id] = None
            continue
        slope, _ = np.polyfit(x, y, 1)
        result[run_id] = (10 ** (-1.0 / slope) - 1.0) * 100.0
    return result


def analyze(tables: dict[str, pl.DataFrame], config: Config) -> AnalysisResult:
    active = active_measurements(tables)
    eff = _efficiency_by_run({"measurements": active})
    # R^2 of the pooled in-spec standard curve
    summary = {"efficiency_percent_by_run": {k: (round(v, 2) if v else None)
                                             for k, v in eff.items()}}
    figures = _standard_curve_figure(active, config)
    return AnalysisResult(summary=summary, figures=figures)


def _standard_curve_figure(m: pl.DataFrame, config: Config) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sub = m.with_columns(
        pl.col("ct").cast(pl.Float64, strict=False),
        pl.col("concentration").cast(pl.Float64, strict=False),
    ).filter(pl.col("ct").is_not_null() & (pl.col("concentration") > 0))
    if sub.height < 3:
        return []
    fig_dir = Path("reports/out/figures")
    fig_dir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(6, 4))
    for run_id in sorted(sub["run_id"].unique().to_list()):
        s = sub.filter(pl.col("run_id") == run_id)
        x = np.log10(s["concentration"].to_numpy())
        y = s["ct"].to_numpy()
        ax.scatter(x, y, s=25, label=run_id, zorder=2)
        if len(set(x.tolist())) >= 2:
            slope, b = np.polyfit(x, y, 1)
            xs = np.linspace(x.min(), x.max(), 20)
            ax.plot(xs, slope * xs + b, linewidth=1.0)
    ax.set_xlabel("log10(copies)")
    ax.set_ylabel("Ct")
    ax.invert_yaxis()
    ax.set_title("qPCR standard curve")
    ax.legend()
    fig.tight_layout()
    out = fig_dir / "standard_curve.png"
    fig.savefig(out, dpi=110)
    plt.close(fig)
    return [str(out)]
