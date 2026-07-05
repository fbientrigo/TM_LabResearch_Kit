"""File I/O helpers. CSV is the human-diffable canonical form; a Parquet mirror
is written alongside for scale. Polars throughout.
"""
from __future__ import annotations

import json
from pathlib import Path

import polars as pl

from .schemas import ALL_SCHEMAS, Schema

# polars dtype per schema dtype string
_DTYPE = {
    "str": pl.Utf8,
    "int": pl.Int64,
    "float": pl.Float64,
    "date": pl.Utf8,   # kept as ISO string; parsing/validation done in validate.py
}


def table_path(data_dir: str | Path, name: str, ext: str = "csv") -> Path:
    return Path(data_dir) / f"{name}.{ext}"


def write_table(df: pl.DataFrame, data_dir: str | Path, name: str) -> None:
    """Write both a CSV (canonical, diffable) and a Parquet mirror (scale)."""
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    df.write_csv(table_path(data_dir, name, "csv"))
    df.write_parquet(table_path(data_dir, name, "parquet"))


def read_table(data_dir: str | Path, name: str) -> pl.DataFrame:
    """Read a table, preferring Parquet, falling back to CSV.

    All columns are read as strings first so the validator — not the reader —
    owns type checking and can report bad values instead of throwing on load.
    """
    parquet = table_path(data_dir, name, "parquet")
    csv = table_path(data_dir, name, "csv")
    if parquet.exists():
        return pl.read_parquet(parquet)
    if csv.exists():
        return pl.read_csv(csv, infer_schema_length=0)  # everything as Utf8
    raise FileNotFoundError(f"Missing table '{name}' in {data_dir} (.parquet/.csv)")


def read_all(data_dir: str | Path) -> dict[str, pl.DataFrame]:
    return {s.name: read_table(data_dir, s.name) for s in ALL_SCHEMAS}


def empty_frame(schema: Schema) -> pl.DataFrame:
    return pl.DataFrame(schema={c.name: _DTYPE[c.dtype] for c in schema.columns})


def write_json(obj, out_dir: str | Path, name: str) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / name
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    return path


def read_json(out_dir: str | Path, name: str):
    return json.loads((Path(out_dir) / name).read_text())
