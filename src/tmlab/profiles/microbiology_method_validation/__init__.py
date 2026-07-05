"""microbiology_method_validation profile — thin but working stub.

Proves the extension seam for a qualitative (categorical) method comparison
without over-investing before a sponsor exists. Encodes detection as 1.0/0.0 in
`value` and reports sensitivity/specificity/agreement.
"""
from __future__ import annotations

import numpy as np
import polars as pl

from ...config import Config
from ...qc import Context, Finding, Rule
from ..base import AnalysisResult, active_measurements

_INSTRUMENT = "INS1"


def synth(rng: np.random.Generator, config: Config) -> dict[str, pl.DataFrame]:
    from ...synth import make_instruments, make_reagent_lots

    instruments = make_instruments().filter(pl.col("instrument_id") == _INSTRUMENT)
    reagent_lots = make_reagent_lots().with_columns(
        pl.col("reagent_name").str.replace("assay_kit", "selective_media"))

    runs = pl.DataFrame([
        {"run_id": "R1", "run_date": "2026-05-01", "instrument_id": _INSTRUMENT,
         "operator_code": "OP1", "profile": "microbiology_method_validation",
         "reagent_lot_id": "LOT-A", "batch_label": "b1", "temperature_c": 42.0,
         "notes": "microaerophilic"},
    ])

    n = 20
    truth = rng.integers(0, 2, size=n)          # latent true status
    samples_rows, meas_rows = [], []
    mid = 0

    def add(sid, method, val, flag=None):
        nonlocal mid
        mid += 1
        meas_rows.append({"measurement_id": f"M{ mid:04d}", "sample_id": sid, "run_id": "R1",
                          "analyte": "detection", "value": float(val) if val is not None else None,
                          "unit": "AU", "replicate": 1, "abs": None, "ct": None,
                          "cfu_count": None, "concentration": None, "flag": flag,
                          "raw_value": None})

    for i in range(n):
        sid = f"S{ i+1:04d}"
        samples_rows.append({"sample_id": sid, "sample_type": "culture",
                             "collected_date": None, "source_label": "poultry",
                             "matrix": "culture", "species": None, "tissue": None,
                             "storage_temp_c": 4.0, "notes": None})
        ref = int(truth[i])
        # candidate agrees most of the time; a few discordances for non-trivial stats
        cand = ref if rng.random() > 0.15 else 1 - ref
        add(sid, "reference", ref)
        add(sid, "candidate", cand, flag="reference=%d candidate=%d" % (ref, cand))

    # defect: unit error + missing value
    add("S0001", "candidate", 1, flag="dup_defect")   # duplicate key defect
    meas_rows[-1]["replicate"] = 1
    add("S0002", "candidate", None, flag="no_growth_recorded")

    qc = pl.DataFrame([
        {"qc_id": "Q1", "run_id": "R1", "control_name": "pos_ctrl", "analyte": "detection",
         "value": 1.0, "unit": "AU"},
        {"qc_id": "Q2", "run_id": "R1", "control_name": "neg_ctrl", "analyte": "detection",
         "value": 0.0, "unit": "AU"},
    ])
    exclusions = pl.DataFrame([
        {"exclusion_id": "X1", "target_table": "samples", "target_id": "S0002",
         "reason_code": "operator_error", "excluded_by": "OP1",
         "excluded_date": "2026-05-01", "notes": "growth not recorded"},
    ])

    return {"instruments": instruments, "reagent_lots": reagent_lots,
            "samples": pl.DataFrame(samples_rows), "runs": runs,
            "measurements": pl.DataFrame(meas_rows), "qc_runs": qc, "exclusions": exclusions}


def qc_rules() -> list[Rule]:
    def controls_rule(ctx: Context) -> list[Finding]:
        out: list[Finding] = []
        for row in ctx.tables["qc_runs"].iter_rows(named=True):
            name, v = row.get("control_name"), row.get("value")
            if v in (None, ""):
                continue
            v = float(v)
            bad = (name == "pos_ctrl" and v < 0.5) or (name == "neg_ctrl" and v >= 0.5)
            out.append(Finding(
                rule="micro_controls", scope="control", target_id=row["qc_id"],
                level="reject" if bad else "ok",
                message=f"{name}={v:.0f}", detail={"run_id": row["run_id"]}))
        return out
    return [Rule(name="micro_controls", scope="control", check=controls_rule)]


def analyze(tables: dict[str, pl.DataFrame], config: Config) -> AnalysisResult:
    m = active_measurements(tables).filter(pl.col("value").is_not_null())
    # pair reference vs candidate per sample (reference rows carry no flag)
    pivot = {}
    for r in m.iter_rows(named=True):
        method = "reference" if (r["flag"] in (None, "")) else "candidate"
        pivot.setdefault(r["sample_id"], {})[method] = int(float(r["value"]))
    tp = fp = tn = fn = 0
    for s, d in pivot.items():
        if "reference" not in d or "candidate" not in d:
            continue
        rr, cc = d["reference"], d["candidate"]
        tp += rr == 1 and cc == 1
        tn += rr == 0 and cc == 0
        fp += rr == 0 and cc == 1
        fn += rr == 1 and cc == 0
    sens = tp / (tp + fn) if (tp + fn) else None
    spec = tn / (tn + fp) if (tn + fp) else None
    summary = {"n_pairs": tp + tn + fp + fn, "tp": tp, "tn": tn, "fp": fp, "fn": fn,
               "sensitivity": round(sens, 3) if sens is not None else None,
               "specificity": round(spec, 3) if spec is not None else None}
    return AnalysisResult(summary=summary, figures=[])
