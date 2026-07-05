"""Synthetic-data harness.

The harness owns orchestration (seeded RNG, writing tables) and a few shared
builders for the common traceability tables. Each profile owns the *science*
(analytes, distributions) and injects the deliberate defect fixtures required by
ARCHITECTURE.md §8: valid rows, missing values, unit errors, QC warn/reject,
excluded samples, duplicated measurements, realistic-but-fake values.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import polars as pl

from .config import Config
from . import io
from .schemas import ALL_SCHEMAS


def make_rng(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


def make_instruments() -> pl.DataFrame:
    return pl.DataFrame([
        {"instrument_id": "INS1", "instrument_type": "spectrophotometer",
         "model_label": "SpecX-100", "serial_label": "SNX-0001",
         "last_calibration_date": "2026-01-15", "location_label": "labA", "notes": None},
        {"instrument_id": "INS2", "instrument_type": "thermocycler",
         "model_label": "CyclerY-200", "serial_label": "SNY-0002",
         "last_calibration_date": "2026-02-10", "location_label": "labA", "notes": None},
    ])


def make_reagent_lots() -> pl.DataFrame:
    return pl.DataFrame([
        {"reagent_lot_id": "LOT-A", "reagent_name": "assay_kit", "lot_label": "A-2026-01",
         "expiry_date": "2026-12-31", "received_date": "2026-01-05",
         "vendor_label": "VendorK", "notes": None},
        {"reagent_lot_id": "LOT-B", "reagent_name": "assay_kit", "lot_label": "B-2026-02",
         "expiry_date": "2026-12-31", "received_date": "2026-02-20",
         "vendor_label": "VendorK", "notes": "second lot; small shift expected"},
    ])


def coerce_to_schema(df: pl.DataFrame, schema_name: str) -> pl.DataFrame:
    """Ensure all schema columns exist (fill missing optional with null) and
    order columns canonically. Everything is written as string for CSV fidelity."""
    schema = next(s for s in ALL_SCHEMAS if s.name == schema_name)
    cols = [c.name for c in schema.columns]
    out = df
    for name in cols:
        if name not in out.columns:
            out = out.with_columns(pl.lit(None).alias(name))
    out = out.select([pl.col(c).cast(pl.Utf8) for c in cols])
    return out


def run_synth(config: Config, data_dir: str | Path) -> dict[str, pl.DataFrame]:
    """Generate and write all seven tables for the active profile."""
    from .profiles import get_profile

    rng = make_rng(config.seed)
    profile = get_profile(config.profile)
    tables = profile.synth(rng, config)

    # Fill any tables the profile left out with a schema-shaped empty frame,
    # coerce all to canonical column order, then persist.
    written: dict[str, pl.DataFrame] = {}
    for schema in ALL_SCHEMAS:
        df = tables.get(schema.name)
        if df is None or df.height == 0:
            df = io.empty_frame(schema)
        df = coerce_to_schema(df, schema.name)
        io.write_table(df, data_dir, schema.name)
        written[schema.name] = df
    return written
