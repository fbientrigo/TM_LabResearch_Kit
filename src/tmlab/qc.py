"""Minimal QC engine.

Answers one question per control: is this run trustworthy for this analyte?
Built-in rule = Levey-Jennings mean/SD z-classification. Profiles append extra
rules via a plain list (no registry, no dynamic discovery).

This is deliberately NOT a regulatory compliance engine (see ARCHITECTURE.md §9).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import polars as pl

from .config import Config


@dataclass
class Finding:
    rule: str
    scope: str            # "control" | "run" | "measurement"
    target_id: str        # qc_id / run_id / measurement_id
    level: str            # "ok" | "warn" | "reject"
    message: str
    detail: dict = field(default_factory=dict)


@dataclass
class Context:
    """Everything a rule may need, assembled once by the engine."""
    tables: dict[str, pl.DataFrame]
    config: Config


# A rule is a plain callable returning findings. `scope` is documentation only.
@dataclass
class Rule:
    name: str
    scope: str
    check: Callable[[Context], list[Finding]]


_LEVELS = {"ok": 0, "warn": 1, "reject": 2}


def _classify(z: float, warn_k: float, reject_k: float) -> str:
    az = abs(z)
    if az > reject_k:
        return "reject"
    if az > warn_k:
        return "warn"
    return "ok"


def builtin_levey_jennings_rule() -> Rule:
    """Compare each control value to expected mean/SD (config or row override)."""

    def check(ctx: Context) -> list[Finding]:
        qc = ctx.tables["qc_runs"]
        cfg = ctx.config
        limits = {(c.control_name, c.analyte): (c.expected_mean, c.expected_sd)
                  for c in cfg.qc.controls}
        findings: list[Finding] = []
        for row in qc.iter_rows(named=True):
            value = row.get("value")
            if value in (None, ""):
                continue
            value = float(value)
            mean = row.get("expected_mean")
            sd = row.get("expected_sd")
            if mean in (None, "") or sd in (None, ""):
                key = (row["control_name"], row["analyte"])
                if key not in limits:
                    # No quantitative limits configured for this control; the
                    # Levey-Jennings rule does not apply. Profile rules (e.g.
                    # qPCR NTC/efficiency) are responsible for such controls.
                    continue
                mean, sd = limits[key]
            mean, sd = float(mean), float(sd)
            if sd <= 0:
                continue
            z = (value - mean) / sd
            level = _classify(z, cfg.qc.warn_k, cfg.qc.reject_k)
            findings.append(Finding(
                rule="levey_jennings", scope="control",
                target_id=row["qc_id"], level=level,
                message=f"{row['control_name']}/{row['analyte']} z={z:+.2f} ({level})",
                detail={"run_id": row["run_id"], "control_name": row["control_name"],
                        "analyte": row["analyte"], "value": value,
                        "mean": mean, "sd": sd, "z": z},
            ))
        return findings

    return Rule(name="levey_jennings", scope="control", check=check)


def run_qc(tables: dict[str, pl.DataFrame], config: Config,
           extra_rules: list[Rule] | None = None) -> dict:
    """Execute built-in + profile rules; roll findings up to per-run verdicts."""
    ctx = Context(tables=tables, config=config)
    rules = [builtin_levey_jennings_rule(), *(extra_rules or [])]
    findings: list[Finding] = []
    for rule in rules:
        findings.extend(rule.check(ctx))

    # per-run verdict = worst level among findings touching that run
    run_level: dict[str, str] = {}
    for f in findings:
        run_id = f.detail.get("run_id") or (f.target_id if f.scope == "run" else None)
        if run_id is None:
            continue
        if _LEVELS[f.level] > _LEVELS.get(run_level.get(run_id, "ok"), 0):
            run_level[run_id] = f.level

    rejected_runs = sorted(r for r, lv in run_level.items() if lv == "reject")
    return {
        "warn_k": config.qc.warn_k,
        "reject_k": config.qc.reject_k,
        "findings": [f.__dict__ for f in findings],
        "run_verdicts": run_level,
        "rejected_runs": rejected_runs,
        "n_findings": len(findings),
        "n_reject": sum(1 for f in findings if f.level == "reject"),
        "n_warn": sum(1 for f in findings if f.level == "warn"),
    }


def levey_jennings_figures(tables: dict[str, pl.DataFrame], config: Config,
                           fig_dir: str | Path) -> list[str]:
    """One LJ chart per (control, analyte) with mean +/- 1/2/3 SD bands.

    This is the ONLY plot the core ships; all others are profile-supplied.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_dir = Path(fig_dir)
    fig_dir.mkdir(parents=True, exist_ok=True)
    limits = {(c.control_name, c.analyte): (c.expected_mean, c.expected_sd)
              for c in config.qc.controls}
    qc = tables["qc_runs"]
    paths: list[str] = []

    for (control, analyte), (mean, sd) in limits.items():
        sub = qc.filter(
            (pl.col("control_name") == control) & (pl.col("analyte") == analyte)
        )
        if sub.height == 0:
            continue
        vals, colors, labels = [], [], []
        for row in sub.iter_rows(named=True):
            v = row.get("value")
            if v in (None, ""):
                continue
            v = float(v)
            z = (v - mean) / sd if sd else 0.0
            lvl = _classify(z, config.qc.warn_k, config.qc.reject_k)
            vals.append(v)
            colors.append({"ok": "#2a9d8f", "warn": "#e9c46a", "reject": "#e76f51"}[lvl])
            labels.append(row.get("run_id", ""))
        if not vals:
            continue

        x = list(range(1, len(vals) + 1))
        fig, ax = plt.subplots(figsize=(7, 3.5))
        for k, style in [(1, ":"), (2, "--"), (3, "-")]:
            ax.axhline(mean + k * sd, color="#adb5bd", linestyle=style, linewidth=0.8)
            ax.axhline(mean - k * sd, color="#adb5bd", linestyle=style, linewidth=0.8)
        ax.axhline(mean, color="#495057", linewidth=1.0)
        ax.plot(x, vals, color="#6c757d", linewidth=0.8, zorder=1)
        ax.scatter(x, vals, c=colors, s=40, zorder=2, edgecolors="white")
        ax.set_title(f"Levey-Jennings — {control} / {analyte}")
        ax.set_xlabel("run sequence")
        ax.set_ylabel(f"value ({config.expected_units.get(analyte, '')})")
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=7)
        fig.tight_layout()
        out = fig_dir / f"lj_{analyte}_{control}.png"
        fig.savefig(out, dpi=110)
        plt.close(fig)
        paths.append(str(out))

    return paths
