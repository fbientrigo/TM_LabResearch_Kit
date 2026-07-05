import polars as pl

from tmlab.config import load_config
from tmlab.synth import run_synth
from tmlab.validate import validate
from tmlab import io


def _prep(make_project, profile="biochemical_assay"):
    paths = make_project(profile)
    cfg = load_config(paths["config"])
    run_synth(cfg, paths["data"])
    return paths, cfg, io.read_all(paths["data"])


def test_synthetic_passes_with_warnings(make_project):
    _, cfg, tables = _prep(make_project)
    result = validate(tables, cfg)
    assert result["ok"] is True
    assert result["n_errors"] == 0
    # seeded defects surface as warnings
    rules = {w["rule"] for w in result["warnings"]}
    assert "unit_error" in rules
    assert "duplicate_composite" in rules


def test_broken_fk_hard_fails(make_project):
    _, cfg, tables = _prep(make_project)
    tables["measurements"] = tables["measurements"].with_columns(
        pl.lit("R999").alias("run_id"))   # non-existent run
    result = validate(tables, cfg)
    assert result["ok"] is False
    assert any(e["rule"] == "broken_fk" for e in result["errors"])


def test_pii_column_hard_fails(make_project):
    _, cfg, tables = _prep(make_project)
    tables["samples"] = tables["samples"].with_columns(
        pl.lit("Juan Perez").alias("nombre"))
    result = validate(tables, cfg)
    assert result["ok"] is False
    assert any(e["rule"] == "pii_denylist" for e in result["errors"])


def test_missing_exclusion_target_hard_fails(make_project):
    _, cfg, tables = _prep(make_project)
    bad = tables["exclusions"].with_columns(pl.lit("NOPE").alias("target_id"))
    tables["exclusions"] = bad
    result = validate(tables, cfg)
    assert result["ok"] is False
    assert any(e["rule"] == "broken_exclusion_target" for e in result["errors"])


def test_duplicate_primary_key_hard_fails(make_project):
    _, cfg, tables = _prep(make_project)
    m = tables["measurements"]
    dup = m.head(1).with_columns(pl.col("measurement_id"))  # same id -> collision
    tables["measurements"] = pl.concat([m, dup])
    result = validate(tables, cfg)
    assert result["ok"] is False
    assert any(e["rule"] == "duplicate_key" for e in result["errors"])
