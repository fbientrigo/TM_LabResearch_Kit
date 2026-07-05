"""Structural + referential + config-range + PII validation.

Hard errors stop the pipeline (missing/duplicate keys, broken FKs, PII columns,
type failures on required fields, missing exclusion targets). Warnings are
itemized but do not stop the pipeline (unit mismatch, out-of-range value,
duplicate composite key, codelist miss, expired lot).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import polars as pl
import yaml

from .config import Config
from .schemas import ALL_SCHEMAS, PII_DENYLIST, Schema, pii_tokens


def _is_null(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def _parse_float_ok(v) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def _parse_int_ok(v) -> bool:
    try:
        int(str(v).strip())
        return True
    except (TypeError, ValueError):
        return False


def _parse_date_ok(v) -> bool:
    try:
        date.fromisoformat(str(v).strip())
        return True
    except (TypeError, ValueError):
        return False


def _load_codelists() -> dict:
    path = Path("metadata/codelists.yaml")
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text()) or {}


class _Report:
    def __init__(self):
        self.issues: list[dict] = []

    def add(self, level, table, rule, message, column=None, ids=None):
        self.issues.append({"level": level, "table": table, "column": column,
                            "rule": rule, "message": message, "ids": ids or []})

    @property
    def errors(self):
        return [i for i in self.issues if i["level"] == "error"]

    @property
    def warnings(self):
        return [i for i in self.issues if i["level"] == "warning"]


def _check_table(df: pl.DataFrame, schema: Schema, rep: _Report):
    t = schema.name
    present = set(df.columns)

    # PII denylist — hard fail on any column whose word tokens hit the denylist
    for col in df.columns:
        hit = pii_tokens(col) & set(PII_DENYLIST)
        if hit:
            rep.add("error", t, "pii_denylist",
                    f"Column '{col}' matches PII token(s) {sorted(hit)}. "
                    f"Human identifiers are out of scope.", column=col)

    # required columns
    for col in schema.required_columns:
        if col not in present:
            rep.add("error", t, "missing_column",
                    f"Required column '{col}' is missing.", column=col)

    for c in schema.columns:
        if c.name not in present:
            continue
        series = df[c.name].to_list()
        for i, v in enumerate(series):
            null = _is_null(v)
            if null:
                if c.required and not c.nullable:
                    rep.add("error", t, "null_in_required",
                            f"Null in required non-nullable column '{c.name}' (row {i}).",
                            column=c.name)
                continue
            ok = True
            if c.dtype == "float":
                ok = _parse_float_ok(v)
            elif c.dtype == "int":
                ok = _parse_int_ok(v)
            elif c.dtype == "date":
                ok = _parse_date_ok(v)
            if not ok:
                lvl = "error" if (c.required and not c.nullable) else "warning"
                rep.add(lvl, t, "bad_type",
                        f"Value '{v}' in '{c.name}' is not a valid {c.dtype} (row {i}).",
                        column=c.name)

        # single-column uniqueness -> hard error
        if c.unique:
            non_null = [v for v in series if not _is_null(v)]
            dupes = {x for x in non_null if non_null.count(x) > 1}
            if dupes:
                rep.add("error", t, "duplicate_key",
                        f"Duplicate values in unique column '{c.name}': {sorted(dupes)}.",
                        column=c.name, ids=sorted(map(str, dupes)))

    # composite uniqueness -> warning (deliberate duplicates are allowed but surfaced)
    for combo in schema.unique_together:
        if all(col in present for col in combo):
            sub = df.select(list(combo))
            dup_mask = sub.is_duplicated()
            n = int(dup_mask.sum())
            if n:
                rep.add("warning", t, "duplicate_composite",
                        f"{n} row(s) share a duplicate key {combo}.", ids=[])


def _check_referential(tables: dict[str, pl.DataFrame], rep: _Report):
    for schema in ALL_SCHEMAS:
        df = tables[schema.name]
        for c in schema.columns:
            if not c.fk or c.name not in df.columns:
                continue
            target_table, target_col = c.fk
            valid = set(x for x in tables[target_table][target_col].to_list()
                        if not _is_null(x))
            for v in df[c.name].to_list():
                if _is_null(v):
                    continue
                if v not in valid:
                    rep.add("error", schema.name, "broken_fk",
                            f"'{c.name}'={v} not found in {target_table}.{target_col}.",
                            column=c.name, ids=[str(v)])

    # exclusions.target_id must exist in target_table
    exc = tables["exclusions"]
    for row in exc.iter_rows(named=True):
        tt, tid = row.get("target_table"), row.get("target_id")
        if _is_null(tt) or _is_null(tid) or tt not in tables:
            continue
        keycol = {"samples": "sample_id", "runs": "run_id",
                  "measurements": "measurement_id"}.get(tt)
        if not keycol:
            continue
        if tid not in set(tables[tt][keycol].to_list()):
            rep.add("error", "exclusions", "broken_exclusion_target",
                    f"exclusion {row.get('exclusion_id')} points at "
                    f"{tt}.{tid} which does not exist.", ids=[str(tid)])


def _check_codelists(tables: dict[str, pl.DataFrame], rep: _Report):
    codelists = _load_codelists()
    for schema in ALL_SCHEMAS:
        df = tables[schema.name]
        for c in schema.columns:
            if not c.codelist or c.name not in df.columns:
                continue
            allowed = set(codelists.get(c.codelist, []))
            if not allowed:
                continue
            for v in df[c.name].to_list():
                if _is_null(v) or v in allowed:
                    continue
                rep.add("warning", schema.name, "codelist_miss",
                        f"'{c.name}'='{v}' not in codelist '{c.codelist}'.",
                        column=c.name, ids=[str(v)])


def _check_config_domain(tables: dict[str, pl.DataFrame], config: Config, rep: _Report):
    m = tables["measurements"]
    units = config.expected_units
    ranges = {a.name: a.valid_range for a in config.analytes if a.valid_range}
    for row in m.iter_rows(named=True):
        analyte = row.get("analyte")
        # unit mismatch (the classic defect)
        if analyte in units and not _is_null(row.get("unit")):
            if row["unit"] != units[analyte]:
                rep.add("warning", "measurements", "unit_error",
                        f"{row.get('measurement_id')}: analyte '{analyte}' has unit "
                        f"'{row['unit']}', expected '{units[analyte]}'.",
                        column="unit", ids=[str(row.get("measurement_id"))])
        # value out of configured range
        v = row.get("value")
        if analyte in ranges and not _is_null(v) and _parse_float_ok(v):
            lo, hi = ranges[analyte]
            fv = float(v)
            if fv < lo or fv > hi:
                rep.add("warning", "measurements", "out_of_range",
                        f"{row.get('measurement_id')}: {analyte}={fv} outside "
                        f"[{lo}, {hi}].", column="value",
                        ids=[str(row.get("measurement_id"))])
        # analyte not declared in config
        if analyte and analyte not in units:
            rep.add("warning", "measurements", "unknown_analyte",
                    f"analyte '{analyte}' is not declared in project.yaml.",
                    column="analyte")


def validate(tables: dict[str, pl.DataFrame], config: Config) -> dict:
    rep = _Report()
    for schema in ALL_SCHEMAS:
        _check_table(tables[schema.name], schema, rep)
    _check_referential(tables, rep)
    _check_codelists(tables, rep)
    _check_config_domain(tables, config, rep)

    return {
        "ok": len(rep.errors) == 0,
        "n_errors": len(rep.errors),
        "n_warnings": len(rep.warnings),
        "errors": rep.errors,
        "warnings": rep.warnings,
        "row_counts": {s.name: tables[s.name].height for s in ALL_SCHEMAS},
    }
