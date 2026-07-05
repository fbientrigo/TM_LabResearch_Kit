"""Shared types for profiles. A profile is a module exposing:

    synth(rng, config) -> dict[str, polars.DataFrame]
    qc_rules() -> list[tmlab.qc.Rule]
    analyze(tables, config) -> AnalysisResult

plus a defaults.yaml (profile-specific config defaults). Discovery is a plain
dict in profiles/__init__.py — no plugin system.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import polars as pl


def active_measurements(tables: dict[str, "pl.DataFrame"]) -> "pl.DataFrame":
    """Measurements with excluded rows removed. Exclusions are additive and never
    delete source rows; analysis simply filters them out here.

    A measurement is dropped if it is directly excluded, or its sample/run is.
    """
    m = tables["measurements"]
    exc = tables["exclusions"]
    if exc.height == 0 or m.height == 0:
        return m

    def ids(table: str) -> set[str]:
        return set(
            exc.filter(pl.col("target_table") == table)["target_id"].to_list()
        )

    excl_meas, excl_samp, excl_run = ids("measurements"), ids("samples"), ids("runs")
    return m.filter(
        ~pl.col("measurement_id").is_in(list(excl_meas))
        & ~pl.col("sample_id").is_in(list(excl_samp))
        & ~pl.col("run_id").is_in(list(excl_run))
    )


@dataclass
class AnalysisResult:
    """Serializable result the report renders. `summary` is free-form per profile."""
    summary: dict = field(default_factory=dict)
    figures: list[str] = field(default_factory=list)
    tables: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"summary": self.summary, "figures": self.figures, "tables": self.tables}
